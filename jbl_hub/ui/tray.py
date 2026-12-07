"""KDE Plasma / Freedesktop system tray integration for JBL Tour Hub."""

from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QAction, QActionGroup, QColor, QFont, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QMenu, QSystemTrayIcon, QWidget

from ..i18n import DEFAULT_LANGUAGE, tr
from ..race_protocol import AncMode, DeviceState
from .theme import JBL_ORANGE


def build_tray_icon(anc_mode: AncMode = AncMode.UNKNOWN) -> QIcon:
    """Render a crisp 64x64 JBL badge icon with subtle ANC dot indicator."""
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)

    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(JBL_ORANGE))
    p.drawRoundedRect(QRectF(4, 4, 56, 56), 14, 14)

    p.setPen(QColor("#FFFFFF"))
    p.setFont(QFont("DejaVu Sans", 19, QFont.Weight.Black))
    p.drawText(QRectF(4, 10, 56, 44), Qt.AlignmentFlag.AlignCenter, "JBL")

    if anc_mode == AncMode.ANC:
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#22C55E"))
        p.drawEllipse(QRectF(45, 45, 13, 13))
    elif anc_mode in (AncMode.AMBIENT_AWARE, AncMode.TALK_THRU):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#38BDF8"))
        p.drawEllipse(QRectF(45, 45, 13, 13))

    p.end()
    return QIcon(pm)


class JblSystemTray(QSystemTrayIcon):
    """System tray icon with battery tooltip and quick ANC mode switcher."""

    show_requested = pyqtSignal()
    anc_requested = pyqtSignal(object)  # AncMode
    notifications_toggled = pyqtSignal(bool)
    close_to_tray_toggled = pyqtSignal(bool)
    autostart_toggled = pyqtSignal(bool)
    test_notification_requested = pyqtSignal()
    refresh_requested = pyqtSignal()
    quit_requested = pyqtSignal()

    def __init__(self, lang: str = DEFAULT_LANGUAGE, parent: QWidget | None = None) -> None:
        super().__init__(build_tray_icon(), parent)
        self._lang = lang
        self._last_state = DeviceState()
        self._last_demo = False

        self.setToolTip(tr(self._lang, "tray_waiting"))

        self._menu = QMenu(parent)

        self._batt_action = QAction("", self._menu)
        self._batt_action.setEnabled(False)
        self._menu.addAction(self._batt_action)

        self._menu.addSeparator()

        self._anc_header = QAction("", self._menu)
        self._anc_header.setEnabled(False)
        self._menu.addAction(self._anc_header)

        self._anc_group = QActionGroup(self._menu)
        self._anc_group.setExclusive(True)
        self._anc_actions: dict[AncMode, QAction] = {}

        for mode in (AncMode.ANC, AncMode.AMBIENT_AWARE, AncMode.TALK_THRU, AncMode.OFF):
            act = QAction(mode.label_for(self._lang), self._menu)
            act.setCheckable(True)
            act.triggered.connect(lambda checked, m=mode: checked and self.anc_requested.emit(m))
            self._anc_group.addAction(act)
            self._menu.addAction(act)
            self._anc_actions[mode] = act

        self._menu.addSeparator()

        self._notify_act = QAction("", self._menu)
        self._notify_act.setCheckable(True)
        self._notify_act.setChecked(True)
        self._notify_act.toggled.connect(self.notifications_toggled.emit)
        self._menu.addAction(self._notify_act)

        self._close_to_tray_act = QAction("", self._menu)
        self._close_to_tray_act.setCheckable(True)
        self._close_to_tray_act.setChecked(True)
        self._close_to_tray_act.toggled.connect(self.close_to_tray_toggled.emit)
        self._menu.addAction(self._close_to_tray_act)

        self._autostart_act = QAction("", self._menu)
        self._autostart_act.setCheckable(True)
        self._autostart_act.setChecked(False)
        self._autostart_act.toggled.connect(self.autostart_toggled.emit)
        self._menu.addAction(self._autostart_act)

        self._test_notify_act = QAction("", self._menu)
        self._test_notify_act.triggered.connect(self.test_notification_requested.emit)
        self._menu.addAction(self._test_notify_act)

        self._menu.addSeparator()

        self._refresh_act = QAction("", self._menu)
        self._refresh_act.triggered.connect(self.refresh_requested.emit)
        self._menu.addAction(self._refresh_act)

        self._open_act = QAction("", self._menu)
        self._open_act.triggered.connect(self.show_requested.emit)
        self._menu.addAction(self._open_act)

        self._quit_act = QAction("", self._menu)
        self._quit_act.triggered.connect(self.quit_requested.emit)
        self._menu.addAction(self._quit_act)

        self.setContextMenu(self._menu)
        self.activated.connect(self._on_activated)
        self.set_language(self._lang)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_requested.emit()

    def set_language(self, lang: str) -> None:
        self._lang = lang
        self._anc_header.setText(tr(lang, "tray_anc_header"))
        for mode, act in self._anc_actions.items():
            act.setText(mode.label_for(lang))
        self._notify_act.setText(tr(lang, "tray_notify"))
        self._close_to_tray_act.setText(tr(lang, "tray_close_to_tray"))
        self._autostart_act.setText(tr(lang, "tray_autostart"))
        self._test_notify_act.setText(tr(lang, "tray_test_notify"))
        self._refresh_act.setText(tr(lang, "tray_refresh"))
        self._open_act.setText(tr(lang, "tray_open"))
        self._quit_act.setText(tr(lang, "tray_quit"))
        self.update_state(self._last_state, demo=self._last_demo)

    def set_notifications_enabled(self, enabled: bool) -> None:
        self._notify_act.blockSignals(True)
        self._notify_act.setChecked(enabled)
        self._notify_act.blockSignals(False)

    def set_close_to_tray(self, enabled: bool) -> None:
        self._close_to_tray_act.blockSignals(True)
        self._close_to_tray_act.setChecked(enabled)
        self._close_to_tray_act.blockSignals(False)

    def set_autostart_enabled(self, enabled: bool) -> None:
        self._autostart_act.blockSignals(True)
        self._autostart_act.setChecked(enabled)
        self._autostart_act.blockSignals(False)

    def show_fallback_message(self, title: str, body: str, timeout_ms: int) -> None:
        if self.isVisible():
            self.showMessage(title, body, QSystemTrayIcon.MessageIcon.Warning, timeout_ms)

    def update_state(self, state: DeviceState, demo: bool = False) -> None:
        self._last_state = state
        self._last_demo = demo
        b = state.battery
        l_txt = f"{b.left}%" if b.left is not None else "--%"
        r_txt = f"{b.right}%" if b.right is not None else "--%"
        c_txt = f"{b.case}%" if b.case is not None else "--%"

        prefix = "[DEMO] " if demo else ""
        self._batt_action.setText(
            tr(self._lang, "tray_batt_fmt", prefix=prefix, left=l_txt, right=r_txt, case=c_txt)
        )

        if state.connected or demo:
            self.setToolTip(
                tr(
                    self._lang,
                    "tray_tooltip_connected",
                    prefix=prefix,
                    left=l_txt,
                    right=r_txt,
                    case=c_txt,
                    anc=state.anc_mode.label_for(self._lang),
                )
            )
        elif state.permission_denied:
            self.setToolTip(tr(self._lang, "tray_tooltip_perm"))
        else:
            self.setToolTip(tr(self._lang, "tray_tooltip_disc"))

        for mode, act in self._anc_actions.items():
            act.blockSignals(True)
            act.setChecked(state.anc_mode == mode)
            act.blockSignals(False)

        self.setIcon(build_tray_icon(state.anc_mode if (state.connected or demo) else AncMode.UNKNOWN))
