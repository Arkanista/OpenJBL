"""Main OpenJBL window and background USB-HID worker."""

from __future__ import annotations

import copy
import os
import platform
import queue
import re
import time

from PyQt6.QtCore import PYQT_VERSION_STR, QSettings, QThread, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QCloseEvent
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, REPO_SLUG, REPO_URL, get_display_version
from ..audio_mixer import (
    AudioState,
    get_audio_state,
    set_mic_mute,
    set_mic_volume,
    set_output_mute,
    set_output_volume,
)
from ..autostart import is_autostart_enabled, set_autostart_enabled
from ..hid_transport import JblDeviceController, SuspendDetector, build_udev_command
from ..i18n import DEFAULT_LANGUAGE, SUPPORTED_LANGUAGES, normalize_language, tr
from ..notifications import BatteryNotifier
from ..race_protocol import AncMode, BatteryState, DeviceState, RaceChipFamily
from ..status_bridge import clear_status_snapshot, write_status_snapshot
from .help_dialog import ConnectionHelpDialog
from .logo import JblLogoWidget, build_app_icon
from .theme import APP_QSS, JBL_TEXT_DIM, JBL_TEXT_MUTED
from .tray import JblSystemTray
from .widgets import AncModeCard, BatteryCard

_LEADING_JBL_RE = re.compile(r"^jbl\s+", re.IGNORECASE)


class HidWorker(QThread):
    """Background worker managing /dev/hidraw* polling and commands."""

    state_updated = pyqtSignal(object)  # DeviceState snapshot
    log_emitted = pyqtSignal(str)
    resumed = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cmd_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self._running = True
        self._controller = JblDeviceController(log_cb=self._emit_log)

    def _emit_log(self, msg: str) -> None:
        ts = time.strftime("%H:%M:%S")
        self.log_emitted.emit(f"[{ts}] {msg}")

    def request_refresh(self) -> None:
        self._cmd_queue.put(("refresh", None))

    def request_set_anc(self, mode: AncMode) -> None:
        self._cmd_queue.put(("set_anc", mode))

    def request_reprobe(self) -> None:
        self._cmd_queue.put(("reprobe", None))

    def stop(self) -> None:
        self._running = False
        self._cmd_queue.put(("stop", None))

    def _publish(self) -> None:
        self.state_updated.emit(copy.deepcopy(self._controller.state))

    def run(self) -> None:
        self._controller.connect()
        self._publish()

        last_poll = time.monotonic()
        last_reconnect = time.monotonic()
        suspend_detector = SuspendDetector(threshold_sec=2.0)

        while self._running:
            sleep_gap = suspend_detector.check_resumed()
            if sleep_gap is not None:
                self._emit_log(
                    f"System resume detected (~{sleep_gap:.1f}s suspended) — re-probing USB-HID..."
                )
                self._controller.close()
                self._controller.transport.framing = None
                self._controller.connect()
                self._publish()
                self.resumed.emit()
                last_poll = time.monotonic()
                last_reconnect = time.monotonic()

            try:
                cmd, arg = self._cmd_queue.get(timeout=0.25)
                if cmd == "stop":
                    break
                if cmd == "refresh":
                    self._controller.refresh()
                    self._publish()
                    last_poll = time.monotonic()
                elif cmd == "set_anc" and isinstance(arg, AncMode):
                    self._controller.set_anc(arg)
                    self._publish()
                    last_poll = time.monotonic()
                elif cmd == "reprobe":
                    self._controller.close()
                    self._controller.transport.framing = None
                    self._controller.connect()
                    self._publish()
                    last_poll = time.monotonic()
            except queue.Empty:
                pass

            now = time.monotonic()
            st = self._controller.state
            if st.connected and st.earbuds_connected and self._controller.transport.framing is not None:
                if self._controller.poll_unsolicited(timeout_ms=80):
                    self._publish()
                if now - last_poll >= 10.0:
                    self._controller.refresh()
                    self._publish()
                    last_poll = now
            else:
                if now - last_reconnect >= 3.0:
                    self._controller.connect()
                    self._publish()
                    last_reconnect = now

        self._controller.close()


def _demo_state() -> DeviceState:
    return DeviceState(
        connected=True,
        earbuds_connected=True,
        permission_denied=False,
        hidraw_path="/dev/hidraw15",
        device_name="JBL Tour Pro 3",
        usb_pid=0x20FD,
        framing_mode="demo",
        chip_name="AB1585_Earbuds",
        chip_family=RaceChipFamily.AB158X,
        firmware="v6.0.1",
        battery=BatteryState(left=86, right=84, case=62, agent_is_right=True, updated_at=time.time()),
        anc_mode=AncMode.ANC,
        anc_gain=0,
    )


def _format_header_product(device_name: str | None) -> str:
    if not device_name:
        return "OPENJBL"
    stripped = _LEADING_JBL_RE.sub("", device_name.strip()).strip()
    return (stripped or device_name).upper()


class MainWindow(QMainWindow):
    """OpenJBL main window."""

    def __init__(self, demo: bool = False) -> None:
        super().__init__()
        self._demo_mode = demo
        self._live_state = DeviceState()
        self._demo_state = _demo_state()
        self._force_quit = False
        self._slider_guard = False
        self._audio_state = AudioState()

        self._settings = QSettings(APP_NAME, APP_NAME)
        self._lang = normalize_language(self._settings.value("language", DEFAULT_LANGUAGE, type=str))
        self._close_to_tray = self._settings.value("close_to_tray", True, type=bool)
        self._notifications_enabled = self._settings.value("notifications_enabled", True, type=bool)
        self._autostart_enabled = is_autostart_enabled()

        self.setWindowIcon(build_app_icon(AncMode.ANC))
        self.setMinimumWidth(660)

        self.setStyleSheet(APP_QSS)

        self._build_ui()
        self._apply_language()
        self._append_log(
            f"[{time.strftime('%H:%M:%S')}] "
            f"{tr(self._lang, 'log_app_started', app=APP_NAME, version=get_display_version())}"
        )
        self.resize(700, max(680, self.minimumSizeHint().height()))
        self._setup_tray()

        self._notifier = BatteryNotifier(
            enabled=self._notifications_enabled,
            language=self._lang,
            log_cb=self._append_log,
            tray_fallback=self._tray.show_fallback_message if self._tray is not None else None,
        )

        self._worker = HidWorker(self)
        self._worker.state_updated.connect(self._on_hid_state)
        self._worker.log_emitted.connect(self._append_log)
        self._worker.resumed.connect(self._refresh_audio)
        if not demo:
            self._worker.start()

        self._audio_timer = QTimer(self)
        self._audio_timer.setInterval(2500)
        self._audio_timer.timeout.connect(self._refresh_audio)
        self._audio_timer.start()

        self._out_vol_timer = QTimer(self)
        self._out_vol_timer.setSingleShot(True)
        self._out_vol_timer.setInterval(45)
        self._out_vol_timer.timeout.connect(self._apply_out_volume)

        self._mic_vol_timer = QTimer(self)
        self._mic_vol_timer.setSingleShot(True)
        self._mic_vol_timer.setInterval(45)
        self._mic_vol_timer.timeout.connect(self._apply_mic_volume)

        self._refresh_audio()
        self._render_state()

    def _build_ui(self) -> None:
        root = QWidget()
        root.setObjectName("RootWidget")
        self.setCentralWidget(root)

        main_layout = QVBoxLayout(root)
        main_layout.setContentsMargins(18, 18, 18, 16)
        main_layout.setSpacing(12)

        # --- Header bar ---
        header = QFrame()
        header.setObjectName("HeaderBar")
        header.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        header_l = QHBoxLayout(header)
        header_l.setContentsMargins(16, 12, 16, 12)
        header_l.setSpacing(12)

        self._logo_widget = JblLogoWidget(height=42)
        header_l.addWidget(self._logo_widget)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self._product_lbl = QLabel("OPENJBL")
        self._product_lbl.setObjectName("ProductTitle")
        self._sub_lbl = QLabel()
        self._sub_lbl.setObjectName("ProductSub")
        title_col.addWidget(self._product_lbl)
        title_col.addWidget(self._sub_lbl)
        header_l.addLayout(title_col, stretch=1)

        self._status_pill = QLabel()
        self._status_pill.setObjectName("StatusPill")
        header_l.addWidget(self._status_pill)

        self._lang_combo = QComboBox()
        self._lang_combo.setObjectName("LangSelector")
        self._lang_combo.setCursor(Qt.CursorShape.PointingHandCursor)
        for code, label in SUPPORTED_LANGUAGES:
            self._lang_combo.addItem(label, code)
        idx = max(0, self._lang_combo.findData(self._lang))
        self._lang_combo.setCurrentIndex(idx)
        self._lang_combo.currentIndexChanged.connect(self._on_language_changed)
        header_l.addWidget(self._lang_combo)

        self._refresh_btn = QPushButton()
        self._refresh_btn.setObjectName("ActionBtn")
        self._refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._refresh_btn.clicked.connect(self._on_refresh_clicked)
        header_l.addWidget(self._refresh_btn)

        main_layout.addWidget(header)

        # --- Permission / Udev Banner ---
        self._perm_banner = QFrame()
        self._perm_banner.setObjectName("PermissionBanner")
        self._perm_banner.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        perm_l = QHBoxLayout(self._perm_banner)
        perm_l.setContentsMargins(14, 12, 14, 12)
        perm_l.setSpacing(12)

        perm_text_col = QVBoxLayout()
        perm_text_col.setSpacing(3)
        self._perm_title = QLabel()
        self._perm_title.setStyleSheet("font-weight: 700; color: #FFA27A; background: transparent;")
        self._perm_desc = QLabel()
        self._perm_desc.setWordWrap(True)
        self._perm_desc.setStyleSheet(f"color: {JBL_TEXT_MUTED}; font-size: 12px; background: transparent;")
        perm_text_col.addWidget(self._perm_title)
        perm_text_col.addWidget(self._perm_desc)
        perm_l.addLayout(perm_text_col, stretch=1)

        self._copy_udev_btn = QPushButton()
        self._copy_udev_btn.setObjectName("PrimaryBtn")
        self._copy_udev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._copy_udev_btn.clicked.connect(self._copy_udev_command)
        perm_l.addWidget(self._copy_udev_btn)

        self._perm_banner.setVisible(False)
        main_layout.addWidget(self._perm_banner)

        # --- Section 1: Battery ---
        batt_panel = QFrame()
        batt_panel.setObjectName("PanelCard")
        batt_panel.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self._batt_panel = batt_panel
        batt_panel_l = QVBoxLayout(batt_panel)
        batt_panel_l.setContentsMargins(16, 14, 16, 14)
        batt_panel_l.setSpacing(10)

        batt_hdr = QHBoxLayout()
        self._batt_title = QLabel()
        self._batt_title.setObjectName("SectionTitle")
        self._batt_updated_lbl = QLabel()
        self._batt_updated_lbl.setStyleSheet(f"color: {JBL_TEXT_DIM}; font-size: 11px;")
        batt_hdr.addWidget(self._batt_title)
        batt_hdr.addStretch()
        batt_hdr.addWidget(self._batt_updated_lbl)
        batt_panel_l.addLayout(batt_hdr)

        batt_row = QHBoxLayout()
        batt_row.setSpacing(12)
        self._batt_left = BatteryCard("batt_left", "left")
        self._batt_right = BatteryCard("batt_right", "right")
        self._batt_case = BatteryCard("batt_case", "case")
        batt_row.addWidget(self._batt_left)
        batt_row.addWidget(self._batt_right)
        batt_row.addWidget(self._batt_case)
        batt_panel_l.addLayout(batt_row)

        main_layout.addWidget(batt_panel)

        # --- Section 2: ANC Control ---
        anc_panel = QFrame()
        anc_panel.setObjectName("PanelCard")
        anc_panel.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        anc_panel_l = QVBoxLayout(anc_panel)
        anc_panel_l.setContentsMargins(16, 14, 16, 14)
        anc_panel_l.setSpacing(10)

        anc_hdr = QHBoxLayout()
        self._anc_title = QLabel()
        self._anc_title.setObjectName("SectionTitle")
        self._anc_active_lbl = QLabel()
        self._anc_active_lbl.setStyleSheet("color: #FF8A5B; font-size: 12px; font-weight: 700;")
        anc_hdr.addWidget(self._anc_title)
        anc_hdr.addStretch()
        anc_hdr.addWidget(self._anc_active_lbl)
        anc_panel_l.addLayout(anc_hdr)

        anc_grid = QGridLayout()
        anc_grid.setSpacing(10)
        self._anc_cards: dict[AncMode, AncModeCard] = {}
        modes = [
            (AncMode.ANC, 0, 0),
            (AncMode.AMBIENT_AWARE, 0, 1),
            (AncMode.TALK_THRU, 1, 0),
            (AncMode.OFF, 1, 1),
        ]
        for mode, row, col in modes:
            card = AncModeCard(mode)
            card.clicked.connect(lambda _checked=False, m=mode: self._on_anc_selected(m))
            anc_grid.addWidget(card, row, col)
            self._anc_cards[mode] = card
        anc_panel_l.addLayout(anc_grid)

        main_layout.addWidget(anc_panel)

        # --- Section 3: USB Audio Card (ALSA) ---
        audio_panel = QFrame()
        audio_panel.setObjectName("PanelCard")
        audio_panel.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        audio_l = QVBoxLayout(audio_panel)
        audio_l.setContentsMargins(16, 12, 16, 12)
        audio_l.setSpacing(8)

        audio_hdr = QHBoxLayout()
        self._audio_title = QLabel()
        self._audio_title.setObjectName("SectionTitle")
        self._audio_card_lbl = QLabel()
        self._audio_card_lbl.setStyleSheet(f"color: {JBL_TEXT_DIM}; font-size: 11px;")
        audio_hdr.addWidget(self._audio_title)
        audio_hdr.addStretch()
        audio_hdr.addWidget(self._audio_card_lbl)
        audio_l.addLayout(audio_hdr)

        out_row = QHBoxLayout()
        out_row.setSpacing(10)
        self._out_lbl = QLabel()
        self._out_lbl.setFixedWidth(148)
        self._out_slider = QSlider(Qt.Orientation.Horizontal)
        self._out_slider.setRange(0, 100)
        self._out_slider.valueChanged.connect(self._on_out_slider_changed)
        self._out_pct = QLabel("100%")
        self._out_pct.setFixedWidth(38)
        self._out_pct.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._out_mute_btn = QPushButton()
        self._out_mute_btn.setObjectName("MuteBtn")
        self._out_mute_btn.setCheckable(True)
        self._out_mute_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._out_mute_btn.clicked.connect(self._on_out_mute_toggled)
        out_row.addWidget(self._out_lbl)
        out_row.addWidget(self._out_slider, stretch=1)
        out_row.addWidget(self._out_pct)
        out_row.addWidget(self._out_mute_btn)
        audio_l.addLayout(out_row)

        mic_row = QHBoxLayout()
        mic_row.setSpacing(10)
        self._mic_lbl = QLabel()
        self._mic_lbl.setFixedWidth(148)
        self._mic_slider = QSlider(Qt.Orientation.Horizontal)
        self._mic_slider.setRange(0, 100)
        self._mic_slider.valueChanged.connect(self._on_mic_slider_changed)
        self._mic_pct = QLabel("100%")
        self._mic_pct.setFixedWidth(38)
        self._mic_pct.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._mic_mute_btn = QPushButton()
        self._mic_mute_btn.setObjectName("MuteBtn")
        self._mic_mute_btn.setCheckable(True)
        self._mic_mute_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._mic_mute_btn.clicked.connect(self._on_mic_mute_toggled)
        mic_row.addWidget(self._mic_lbl)
        mic_row.addWidget(self._mic_slider, stretch=1)
        mic_row.addWidget(self._mic_pct)
        mic_row.addWidget(self._mic_mute_btn)
        audio_l.addLayout(mic_row)

        main_layout.addWidget(audio_panel)

        # --- Section 4: Preferences / Options bar ---
        opts_panel = QFrame()
        opts_panel.setObjectName("PanelCard")
        opts_panel.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        opts_l = QVBoxLayout(opts_panel)
        opts_l.setContentsMargins(16, 10, 16, 10)
        opts_l.setSpacing(8)

        opts_row1 = QHBoxLayout()
        opts_row1.setSpacing(18)
        self._close_to_tray_cb = QCheckBox()
        self._close_to_tray_cb.setChecked(self._close_to_tray)
        self._close_to_tray_cb.setCursor(Qt.CursorShape.PointingHandCursor)
        self._close_to_tray_cb.toggled.connect(self._set_close_to_tray)
        opts_row1.addWidget(self._close_to_tray_cb)

        self._autostart_cb = QCheckBox()
        self._autostart_cb.setChecked(self._autostart_enabled)
        self._autostart_cb.setCursor(Qt.CursorShape.PointingHandCursor)
        self._autostart_cb.toggled.connect(self._set_autostart_enabled)
        opts_row1.addWidget(self._autostart_cb)
        opts_row1.addStretch()
        opts_l.addLayout(opts_row1)

        opts_row2 = QHBoxLayout()
        opts_row2.setSpacing(12)
        self._notify_cb = QCheckBox()
        self._notify_cb.setChecked(self._notifications_enabled)
        self._notify_cb.setCursor(Qt.CursorShape.PointingHandCursor)
        self._notify_cb.toggled.connect(self._set_notifications_enabled)
        opts_row2.addWidget(self._notify_cb, stretch=1)

        self._test_notify_btn = QPushButton()
        self._test_notify_btn.setObjectName("ActionBtn")
        self._test_notify_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._test_notify_btn.clicked.connect(self._on_test_notification)
        opts_row2.addWidget(self._test_notify_btn)
        opts_l.addLayout(opts_row2)

        main_layout.addWidget(opts_panel)

        # --- Footer toolbar + collapsible HID diagnostics drawer ---
        footer = QHBoxLayout()
        footer.setSpacing(8)

        self._demo_btn = QPushButton()
        self._demo_btn.setObjectName("ActionBtn")
        self._demo_btn.setCheckable(True)
        self._demo_btn.setChecked(self._demo_mode)
        self._demo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._demo_btn.clicked.connect(self._toggle_demo)
        footer.addWidget(self._demo_btn)

        self._console_btn = QPushButton()
        self._console_btn.setObjectName("ActionBtn")
        self._console_btn.setCheckable(True)
        self._console_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._console_btn.clicked.connect(self._toggle_console)
        footer.addWidget(self._console_btn)

        footer.addStretch()

        self._reprobe_btn = QPushButton()
        self._reprobe_btn.setObjectName("ActionBtn")
        self._reprobe_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._reprobe_btn.clicked.connect(self._on_reprobe_clicked)
        footer.addWidget(self._reprobe_btn)

        self._help_btn = QPushButton()
        self._help_btn.setObjectName("ActionBtn")
        self._help_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._help_btn.clicked.connect(self._open_help_dialog)
        footer.addWidget(self._help_btn)

        main_layout.addLayout(footer)

        self._console = QPlainTextEdit()
        self._console.setObjectName("HidConsole")
        self._console.setReadOnly(True)
        self._console.setFixedHeight(135)
        self._console.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._console.setVisible(False)
        main_layout.addWidget(self._console)

        meta_footer = QHBoxLayout()
        meta_footer.setContentsMargins(2, 0, 2, 0)
        meta_footer.setSpacing(6)

        self._version_lbl = QLabel(f"{APP_NAME} {get_display_version()}")
        self._version_lbl.setObjectName("VersionLabel")
        meta_footer.addWidget(self._version_lbl)

        meta_sep = QLabel("•")
        meta_sep.setObjectName("VersionLabel")
        meta_footer.addWidget(meta_sep)

        self._repo_lbl = QLabel()
        self._repo_lbl.setObjectName("RepoLinkLabel")
        self._repo_lbl.setTextFormat(Qt.TextFormat.RichText)
        self._repo_lbl.setOpenExternalLinks(True)
        self._repo_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        self._repo_lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        meta_footer.addWidget(self._repo_lbl)

        meta_footer.addStretch()
        main_layout.addLayout(meta_footer)

    def _setup_tray(self) -> None:
        self._tray: JblSystemTray | None = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            tray = JblSystemTray(lang=self._lang, parent=self)
            tray.show_requested.connect(self._restore_from_tray)
            tray.anc_requested.connect(self._on_anc_selected)
            tray.notifications_toggled.connect(self._set_notifications_enabled)
            tray.close_to_tray_toggled.connect(self._set_close_to_tray)
            tray.autostart_toggled.connect(self._set_autostart_enabled)
            tray.test_notification_requested.connect(self._on_test_notification)
            tray.refresh_requested.connect(self._on_refresh_clicked)
            tray.help_requested.connect(self._open_help_dialog)
            tray.quit_requested.connect(self._quit_app)
            tray.set_notifications_enabled(self._notifications_enabled)
            tray.set_close_to_tray(self._close_to_tray)
            tray.set_autostart_enabled(self._autostart_enabled)
            tray.show()
            self._tray = tray

    def _on_language_changed(self) -> None:
        code = self._lang_combo.currentData()
        lang = normalize_language(str(code) if code else DEFAULT_LANGUAGE)
        if lang == self._lang:
            return
        self._lang = lang
        self._settings.setValue("language", self._lang)
        self._notifier.language = self._lang
        self._apply_language()
        self._render_audio_labels()
        self._render_state()

    def _apply_language(self) -> None:
        lang = self._lang
        self._refresh_btn.setText(tr(lang, "btn_refresh"))
        self._perm_title.setText(tr(lang, "perm_title"))
        self._perm_desc.setText(tr(lang, "perm_desc"))
        self._copy_udev_btn.setText(tr(lang, "btn_copy_udev"))
        self._batt_title.setText(tr(lang, "section_battery"))
        self._anc_title.setText(tr(lang, "section_anc"))
        self._audio_title.setText(tr(lang, "section_audio"))
        self._out_lbl.setText(tr(lang, "audio_out_label"))
        self._mic_lbl.setText(tr(lang, "audio_mic_label"))
        self._close_to_tray_cb.setText(tr(lang, "chk_close_to_tray"))
        self._autostart_cb.setText(tr(lang, "chk_autostart"))
        self._notify_cb.setText(tr(lang, "chk_notifications"))
        self._test_notify_btn.setText(tr(lang, "btn_test"))
        self._demo_btn.setText(tr(lang, "btn_demo"))
        self._console_btn.setText(
            tr(lang, "btn_console_open" if self._console.isVisible() else "btn_console_closed")
        )
        self._reprobe_btn.setText(tr(lang, "btn_reprobe"))
        self._help_btn.setText(tr(lang, "btn_help"))
        self._help_btn.setToolTip(tr(lang, "btn_help_tooltip"))
        self._version_lbl.setToolTip(
            tr(
                lang,
                "version_tooltip",
                app=APP_NAME,
                version=get_display_version(),
                python=platform.python_version(),
                qt=PYQT_VERSION_STR,
            )
        )
        self._repo_lbl.setText(
            f'<a href="{REPO_URL}" style="color: #FF8A5B; text-decoration: none;">'
            f'{tr(lang, "repo_link_text", slug=REPO_SLUG)}</a>'
        )
        self._repo_lbl.setToolTip(tr(lang, "repo_tooltip", url=REPO_URL))

        self._batt_left.set_language(lang)
        self._batt_right.set_language(lang)
        self._batt_case.set_language(lang)
        for card in self._anc_cards.values():
            card.set_language(lang)
        if getattr(self, "_tray", None) is not None:
            assert self._tray is not None
            self._tray.set_language(lang)

    def _set_close_to_tray(self, enabled: bool) -> None:
        self._close_to_tray = bool(enabled)
        self._settings.setValue("close_to_tray", self._close_to_tray)
        self._close_to_tray_cb.blockSignals(True)
        self._close_to_tray_cb.setChecked(self._close_to_tray)
        self._close_to_tray_cb.blockSignals(False)
        if self._tray is not None:
            self._tray.set_close_to_tray(self._close_to_tray)

    def _set_autostart_enabled(self, enabled: bool) -> None:
        self._autostart_enabled = set_autostart_enabled(bool(enabled))
        self._autostart_cb.blockSignals(True)
        self._autostart_cb.setChecked(self._autostart_enabled)
        self._autostart_cb.blockSignals(False)
        if self._tray is not None:
            self._tray.set_autostart_enabled(self._autostart_enabled)

    def _set_notifications_enabled(self, enabled: bool) -> None:
        self._notifications_enabled = bool(enabled)
        self._settings.setValue("notifications_enabled", self._notifications_enabled)
        if hasattr(self, "_notifier"):
            self._notifier.enabled = self._notifications_enabled
        self._notify_cb.blockSignals(True)
        self._notify_cb.setChecked(self._notifications_enabled)
        self._notify_cb.blockSignals(False)
        if self._tray is not None:
            self._tray.set_notifications_enabled(self._notifications_enabled)

    def _on_test_notification(self) -> None:
        self._notifier.send_test()

    def _restore_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _quit_app(self) -> None:
        self._force_quit = True
        self.close()

    def closeEvent(self, event: QCloseEvent) -> None:
        if (
            self._close_to_tray
            and self._tray is not None
            and self._tray.isVisible()
            and not self._force_quit
        ):
            self.hide()
            event.ignore()
            return
        self._audio_timer.stop()
        self._out_vol_timer.stop()
        self._mic_vol_timer.stop()
        if self._worker.isRunning():
            self._worker.stop()
            self._worker.wait(5000)
        if self._tray is not None:
            self._tray.hide()
        if os.environ.get("OPENJBL_SELF_TEST") != "1":
            clear_status_snapshot()
        event.accept()
        app = QApplication.instance()
        if app is not None:
            app.quit()

    def _active_state(self) -> DeviceState:
        return self._demo_state if self._demo_mode else self._live_state

    def _on_hid_state(self, state: DeviceState) -> None:
        self._live_state = state
        if not (state.connected and state.earbuds_connected):
            self._notifier.reset()
        elif not self._demo_mode:
            self._notifier.process_battery(state.battery, device_name=state.device_name)
        if not self._demo_mode:
            self._render_state()

    def _render_state(self) -> None:
        state = self._active_state()
        lang = self._lang

        self._product_lbl.setText(_format_header_product(state.device_name))
        if state.device_name:
            self.setWindowTitle(tr(lang, "window_title_device", device=state.device_name))
        else:
            self.setWindowTitle(tr(lang, "window_title"))

        if self._demo_mode:
            self._status_pill.setText(tr(lang, "status_demo"))
            self._status_pill.setProperty("state", "demo")
            self._sub_lbl.setText(tr(lang, "subtitle_demo"))
            self._perm_banner.setVisible(False)
        elif state.permission_denied:
            self._status_pill.setText(tr(lang, "status_perm_denied"))
            self._status_pill.setProperty("state", "warn")
            self._sub_lbl.setText(
                tr(
                    lang,
                    "subtitle_perm_denied",
                    path=state.hidraw_path or "/dev/hidraw*",
                    device=state.device_name or "JBL USB",
                )
            )
            self._perm_banner.setVisible(True)
        elif state.connected and state.earbuds_connected and state.framing_mode:
            self._status_pill.setText(tr(lang, "status_connected", path=state.hidraw_path))
            self._status_pill.setProperty("state", "connected")
            meta = []
            if state.chip_name:
                meta.append(state.chip_name)
            if state.firmware:
                fw = state.firmware if state.firmware.lower().startswith("v") else f"v{state.firmware}"
                meta.append(f"FW {fw}")
            meta.append(f"RACE ({state.framing_mode})")
            self._sub_lbl.setText(" • ".join(meta))
            self._perm_banner.setVisible(False)
        elif state.connected and state.framing_mode:
            self._status_pill.setText(tr(lang, "status_in_case"))
            self._status_pill.setProperty("state", "warn")
            meta = []
            if state.chip_name:
                meta.append(state.chip_name)
            if state.firmware:
                fw = state.firmware if state.firmware.lower().startswith("v") else f"v{state.firmware}"
                meta.append(f"FW {fw}")
            self._sub_lbl.setText(
                tr(lang, "subtitle_in_case", meta=" • ".join(meta) or state.hidraw_path)
            )
            self._perm_banner.setVisible(False)
        elif state.connected:
            self._status_pill.setText(tr(lang, "status_hid_open", path=state.hidraw_path))
            self._status_pill.setProperty("state", "warn")
            self._sub_lbl.setText(state.raw_error or tr(lang, "subtitle_hid_no_reply"))
            self._perm_banner.setVisible(False)
        else:
            self._status_pill.setText(tr(lang, "status_disconnected"))
            self._status_pill.setProperty("state", "default")
            self._sub_lbl.setText(state.raw_error or tr(lang, "subtitle_disconnected"))
            self._perm_banner.setVisible(False)

        self._status_pill.style().unpolish(self._status_pill)
        self._status_pill.style().polish(self._status_pill)

        b = state.battery
        in_case_note = (
            tr(lang, "batt_status_in_case")
            if (not self._demo_mode and state.connected and not state.earbuds_connected and state.framing_mode)
            else None
        )
        self._batt_left.set_battery(b.left, note=in_case_note if b.left is None else None)
        self._batt_right.set_battery(b.right, note=in_case_note if b.right is None else None)
        self._batt_case.set_battery(b.case)
        if b.updated_at > 0:
            self._batt_updated_lbl.setText(
                tr(lang, "last_updated", ts=time.strftime("%H:%M:%S", time.localtime(b.updated_at)))
            )
        else:
            self._batt_updated_lbl.setText(tr(lang, "last_updated_none"))

        anc_interactive = self._demo_mode or (state.connected and state.earbuds_connected)
        self._anc_active_lbl.setText(
            tr(lang, "anc_active_fmt", mode=state.anc_mode.label_for(lang))
        )
        for mode, card in self._anc_cards.items():
            card.setEnabled(anc_interactive)
            card.set_active(state.anc_mode == mode)

        if self._tray is not None:
            self._tray.update_state(state, demo=self._demo_mode)

        self._export_status_snapshot()

    def _export_status_snapshot(self) -> None:
        if os.environ.get("OPENJBL_SELF_TEST") == "1":
            return
        try:
            write_status_snapshot(
                self._active_state(),
                self._audio_state,
                demo=self._demo_mode,
            )
        except OSError:
            pass

    def _on_anc_selected(self, mode: AncMode) -> None:
        if self._demo_mode:
            self._demo_state.anc_mode = mode
            self._render_state()
            return
        if self._live_state.connected and self._live_state.earbuds_connected:
            # Highlight selected card immediately on the first click while DSP transitions
            self._live_state.anc_mode = mode
            self._render_state()
        self._append_log(tr(self._lang, "log_anc_request", mode=mode.label_for(self._lang)))
        if not self._worker.isRunning():
            self._worker.start()
        self._worker.request_set_anc(mode)

    def _on_refresh_clicked(self) -> None:
        self._refresh_audio()
        if self._demo_mode:
            self._demo_state.battery.updated_at = time.time()
            self._render_state()
            return
        if not self._worker.isRunning():
            self._worker.start()
        self._worker.request_refresh()

    def _on_reprobe_clicked(self) -> None:
        if self._demo_mode:
            self._demo_btn.setChecked(False)
            self._demo_mode = False
        if not self._console.isVisible():
            self._console_btn.setChecked(True)
            self._toggle_console(True)
        if not self._worker.isRunning():
            self._worker.start()
        self._worker.request_reprobe()

    def _toggle_demo(self, checked: bool) -> None:
        self._demo_mode = checked
        if not checked and not self._worker.isRunning():
            self._worker.start()
        self._render_state()

    def _toggle_console(self, checked: bool) -> None:
        self._console.setVisible(checked)
        self._console_btn.setText(
            tr(self._lang, "btn_console_open" if checked else "btn_console_closed")
        )
        if self.centralWidget() and self.centralWidget().layout():
            self.centralWidget().layout().activate()
        QTimer.singleShot(
            0,
            lambda: self.resize(self.width(), self.minimumSizeHint().height()),
        )

    def _append_log(self, line: str) -> None:
        self._console.appendPlainText(line)
        if self._console.document().blockCount() > 300:
            cursor = self._console.textCursor()
            cursor.movePosition(cursor.MoveOperation.Start)
            cursor.select(cursor.SelectionType.BlockUnderCursor)
            cursor.removeSelectedText()
            cursor.deleteChar()

    def _open_help_dialog(self) -> None:
        dlg = ConnectionHelpDialog(state=self._active_state(), lang=self._lang, parent=self)
        dlg.reprobe_requested.connect(self._on_reprobe_clicked)
        dlg.exec()

    def _copy_udev_command(self) -> None:
        cmd = build_udev_command()
        cb = QApplication.clipboard()
        if cb is not None:
            cb.setText(cmd)
        self._copy_udev_btn.setText(tr(self._lang, "btn_copied"))
        QTimer.singleShot(2000, lambda: self._copy_udev_btn.setText(tr(self._lang, "btn_copy_udev")))

    def _preferred_audio_name(self) -> str | None:
        return self._active_state().device_name

    def _render_audio_labels(self) -> None:
        st = self._audio_state
        lang = self._lang
        if not st.available:
            self._audio_card_lbl.setText(tr(lang, "audio_unavailable"))
            self._out_mute_btn.setText(tr(lang, "btn_mute"))
            self._mic_mute_btn.setText(tr(lang, "btn_mute"))
            return
        self._audio_card_lbl.setText(tr(lang, "audio_card_fmt", card=st.card_name))
        self._out_mute_btn.setText(tr(lang, "btn_muted" if st.output_muted else "btn_mute"))
        self._mic_mute_btn.setText(tr(lang, "btn_muted" if st.mic_muted else "btn_mute"))

    def _refresh_audio(self) -> None:
        st: AudioState = get_audio_state(self._preferred_audio_name())
        self._audio_state = st
        self._slider_guard = True
        try:
            self._out_slider.setEnabled(st.available)
            self._out_mute_btn.setEnabled(st.available)
            self._mic_slider.setEnabled(st.available)
            self._mic_mute_btn.setEnabled(st.available)

            if not st.available:
                self._render_audio_labels()
                return

            if not self._out_slider.isSliderDown():
                self._out_slider.setValue(st.output_volume)
            self._out_pct.setText(f"{st.output_volume}%")
            self._out_mute_btn.setChecked(st.output_muted)

            if not self._mic_slider.isSliderDown():
                self._mic_slider.setValue(st.mic_volume)
            self._mic_pct.setText(f"{st.mic_volume}%")
            self._mic_mute_btn.setChecked(st.mic_muted)
            self._render_audio_labels()
        finally:
            self._slider_guard = False
            self._export_status_snapshot()

    def _on_out_slider_changed(self, value: int) -> None:
        self._out_pct.setText(f"{value}%")
        if not self._slider_guard:
            self._out_vol_timer.start()

    def _apply_out_volume(self) -> None:
        set_output_volume(self._out_slider.value(), self._preferred_audio_name())

    def _on_out_mute_toggled(self, checked: bool) -> None:
        if not self._slider_guard:
            set_output_mute(checked, self._preferred_audio_name())
            self._refresh_audio()

    def _on_mic_slider_changed(self, value: int) -> None:
        self._mic_pct.setText(f"{value}%")
        if not self._slider_guard:
            self._mic_vol_timer.start()

    def _apply_mic_volume(self) -> None:
        set_mic_volume(self._mic_slider.value(), self._preferred_audio_name())

    def _on_mic_mute_toggled(self, checked: bool) -> None:
        if not self._slider_guard:
            set_mic_mute(checked, self._preferred_audio_name())
            self._refresh_audio()
