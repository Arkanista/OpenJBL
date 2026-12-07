"""In-app connection help dialog and host-aware udev command generator."""

from __future__ import annotations

from PyQt6.QtCore import QTimer, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .. import REPO_URL
from ..hid_transport import build_udev_command
from ..i18n import DEFAULT_LANGUAGE, tr
from ..race_protocol import DeviceState
from .theme import APP_QSS, JBL_CARD, JBL_TEXT, JBL_TEXT_MUTED


class ConnectionHelpDialog(QDialog):
    """Modal troubleshooting dialog explaining how to resolve connection issues."""

    reprobe_requested = pyqtSignal()

    def __init__(
        self,
        state: DeviceState,
        lang: str = DEFAULT_LANGUAGE,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._lang = lang
        self.setWindowTitle(tr(lang, "help_dialog_title"))
        self.setMinimumWidth(560)
        self.resize(600, 610)
        self.setMaximumHeight(680)
        self.setStyleSheet(APP_QSS)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        intro_lbl = QLabel(tr(lang, "help_intro"))
        intro_lbl.setWordWrap(True)
        intro_lbl.setStyleSheet(f"color: {JBL_TEXT}; font-size: 14px; font-weight: 700;")
        root.addWidget(intro_lbl)

        status_frame, status_text = self._build_status_banner(state, lang)
        root.addWidget(status_frame)
        status_text.setWordWrap(True)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("QScrollArea, QWidget#HelpScrollBody { background: transparent; }")

        body = QWidget()
        body.setObjectName("HelpScrollBody")
        body_l = QVBoxLayout(body)
        body_l.setContentsMargins(0, 0, 6, 0)
        body_l.setSpacing(10)

        body_l.addWidget(self._make_step_card(tr(lang, "help_step1_title"), tr(lang, "help_step1_body")))
        body_l.addWidget(self._make_step_card(tr(lang, "help_step2_title"), tr(lang, "help_step2_body")))
        body_l.addWidget(self._make_udev_step_card(lang))
        body_l.addWidget(self._make_step_card(tr(lang, "help_step4_title"), tr(lang, "help_step4_body")))

        immutable_url = f"{REPO_URL}/blob/main/docs/IMMUTABLE_LINUX.md"
        issues_url = f"{REPO_URL}/issues"
        links_lbl = QLabel(tr(lang, "help_links_fmt", immutable_url=immutable_url, issues_url=issues_url))
        links_lbl.setWordWrap(True)
        links_lbl.setTextFormat(Qt.TextFormat.RichText)
        links_lbl.setOpenExternalLinks(True)
        links_lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextBrowserInteraction)
        links_lbl.setStyleSheet(f"color: {JBL_TEXT_MUTED}; font-size: 12px; padding: 2px 4px;")
        body_l.addWidget(links_lbl)
        body_l.addStretch()

        scroll.setWidget(body)
        root.addWidget(scroll, stretch=1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        reprobe_btn = QPushButton(tr(lang, "btn_reprobe"))
        reprobe_btn.setObjectName("ActionBtn")
        reprobe_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reprobe_btn.clicked.connect(self._on_reprobe)
        btn_row.addWidget(reprobe_btn)

        btn_row.addStretch()

        close_btn = QPushButton(tr(lang, "btn_close"))
        close_btn.setObjectName("PrimaryBtn")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)

        root.addLayout(btn_row)

    def _build_status_banner(self, state: DeviceState, lang: str) -> tuple[QFrame, QLabel]:
        frame = QFrame()
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(14, 10, 14, 10)

        if state.permission_denied:
            text = tr(
                lang,
                "help_state_perm",
                device=state.device_name or "JBL USB",
                path=state.hidraw_path or "/dev/hidraw*",
            )
            bg = "rgba(255, 75, 0, 0.14)"
            border = "rgba(255, 75, 0, 0.55)"
            fg = "#FFA27A"
        elif state.connected and state.earbuds_connected:
            text = tr(
                lang,
                "help_state_connected",
                device=state.device_name or "JBL USB",
                path=state.hidraw_path or "/dev/hidraw*",
            )
            bg = "rgba(34, 197, 94, 0.14)"
            border = "rgba(34, 197, 94, 0.45)"
            fg = "#4ADE80"
        elif state.connected and state.framing_mode:
            meta_parts = [p for p in (state.chip_name, state.firmware, state.hidraw_path) if p]
            text = tr(lang, "help_state_in_case", meta=" • ".join(meta_parts) or "USB-HID")
            bg = "rgba(245, 158, 11, 0.14)"
            border = "rgba(245, 158, 11, 0.50)"
            fg = "#FBBF24"
        elif state.connected:
            text = tr(lang, "help_state_no_reply", path=state.hidraw_path or "/dev/hidraw*")
            bg = "rgba(255, 75, 0, 0.14)"
            border = "rgba(255, 75, 0, 0.55)"
            fg = "#FF8A5B"
        else:
            text = tr(lang, "help_state_disconnected")
            bg = JBL_CARD
            border = "#3A3A4A"
            fg = JBL_TEXT_MUTED

        frame.setStyleSheet(
            f"QFrame {{ background-color: {bg}; border: 1px solid {border}; border-radius: 12px; }}"
        )
        lbl = QLabel(text)
        lbl.setStyleSheet(f"color: {fg}; font-size: 12px; font-weight: 700; background: transparent;")
        layout.addWidget(lbl)
        return frame, lbl

    def _make_step_card(self, title: str, body: str) -> QFrame:
        card = QFrame()
        card.setObjectName("PanelCard")
        col = QVBoxLayout(card)
        col.setContentsMargins(14, 11, 14, 11)
        col.setSpacing(4)

        t_lbl = QLabel(title)
        t_lbl.setWordWrap(True)
        t_lbl.setStyleSheet(f"color: {JBL_TEXT}; font-size: 13px; font-weight: 700; background: transparent;")
        col.addWidget(t_lbl)

        b_lbl = QLabel(body)
        b_lbl.setWordWrap(True)
        b_lbl.setStyleSheet(f"color: {JBL_TEXT_MUTED}; font-size: 12px; background: transparent;")
        col.addWidget(b_lbl)
        return card

    def _make_udev_step_card(self, lang: str) -> QFrame:
        card = self._make_step_card(tr(lang, "help_step3_title"), tr(lang, "help_step3_body"))
        col = card.layout()
        assert isinstance(col, QVBoxLayout)

        cmd_box = QPlainTextEdit()
        cmd_box.setObjectName("HidConsole")
        cmd_box.setReadOnly(True)
        cmd_box.setPlainText(build_udev_command())
        cmd_box.setFixedHeight(54)
        col.addWidget(cmd_box)

        row = QHBoxLayout()
        row.addStretch()
        copy_btn = QPushButton(tr(lang, "btn_copy_udev"))
        copy_btn.setObjectName("PrimaryBtn")
        copy_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        def _copy() -> None:
            cb = QApplication.clipboard()
            if cb is not None:
                cb.setText(cmd_box.toPlainText())
            copy_btn.setText(tr(lang, "btn_copied"))
            QTimer.singleShot(2000, lambda: copy_btn.setText(tr(lang, "btn_copy_udev")))

        copy_btn.clicked.connect(_copy)
        row.addWidget(copy_btn)
        col.addLayout(row)
        return card

    def _on_reprobe(self) -> None:
        self.reprobe_requested.emit()
        self.accept()
