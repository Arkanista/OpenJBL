"""Custom JBL-styled PyQt6 widgets for Battery gauges and ANC mode cards."""

from __future__ import annotations

from PyQt6.QtCore import QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from ..i18n import DEFAULT_LANGUAGE, tr
from ..race_protocol import AncMode
from .theme import (
    JBL_CARD,
    JBL_ORANGE,
    JBL_TEXT,
    JBL_TEXT_DIM,
    JBL_TEXT_MUTED,
    battery_color,
)


class _BatteryRingGauge(QWidget):
    """Circular arc gauge with custom hardware silhouette and percentage."""

    def __init__(self, kind: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._kind = kind  # "left", "right", "case"
        self._level: int | None = None
        self.setFixedSize(96, 96)

    def set_level(self, level: int | None) -> None:
        if self._level != level:
            self._level = level
            self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = QRectF(8, 8, self.width() - 16, self.height() - 16)

        # Background track ring
        track_pen = QPen(QColor("#2A2A35"), 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(track_pen)
        p.drawArc(rect, 0, 360 * 16)

        # Foreground progress arc
        color_hex = battery_color(self._level)
        if self._level is not None and self._level > 0:
            fg_pen = QPen(QColor(color_hex), 7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(fg_pen)
            span_angle = int(-(self._level / 100.0) * 360 * 16)
            p.drawArc(rect, 90 * 16, span_angle)

        # Subtle hardware silhouette in the upper-center
        self._draw_glyph(p, QColor(JBL_TEXT_MUTED if self._level is None else "#D8D8E2"))

        # Percentage readout
        p.setPen(QColor(JBL_TEXT if self._level is not None else JBL_TEXT_DIM))
        font = QFont("Inter", 15, QFont.Weight.Bold)
        p.setFont(font)
        text = f"{self._level}%" if self._level is not None else "--%"
        text_rect = QRectF(0, 48, self.width(), 28)
        p.drawText(text_rect, Qt.AlignmentFlag.AlignCenter, text)

    def _draw_glyph(self, p: QPainter, color: QColor) -> None:
        p.save()
        pen = QPen(color, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.BrushStyle.NoBrush)

        cx = self.width() / 2.0
        if self._kind == "case":
            # Smart Charging Case silhouette with tiny display frame
            p.drawRoundedRect(QRectF(cx - 12, 23, 24, 19), 5, 5)
            p.setPen(QPen(QColor(JBL_ORANGE if self._level is not None else "#555564"), 1.6))
            p.drawRoundedRect(QRectF(cx - 8, 27, 16, 11), 2.5, 2.5)
        elif self._kind == "left":
            # Left earbud + stem
            path = QPainterPath()
            path.addEllipse(QRectF(cx - 8, 22, 12, 11))
            p.drawPath(path)
            p.drawLine(int(cx + 2), 31, int(cx + 4), 43)
        else:
            # Right earbud + stem
            path = QPainterPath()
            path.addEllipse(QRectF(cx - 4, 22, 12, 11))
            p.drawPath(path)
            p.drawLine(int(cx - 2), 31, int(cx - 4), 43)

        p.restore()


class BatteryCard(QFrame):
    """Card displaying battery ring gauge and status for Left / Right / Case."""

    def __init__(self, title_key: str, kind: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("BatteryCard")
        self.setMinimumHeight(172)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._title_key = title_key
        self._lang = DEFAULT_LANGUAGE
        self._level: int | None = None
        self._note: str | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 12)
        layout.setSpacing(6)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.title_label = QLabel(tr(self._lang, self._title_key).upper())
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setStyleSheet(
            f"color: {JBL_TEXT_MUTED}; font-size: 11px; font-weight: 700; letter-spacing: 1.1px;"
        )

        self.gauge = _BatteryRingGauge(kind)

        self.status_label = QLabel(tr(self._lang, "batt_status_none"))
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setStyleSheet(f"color: {JBL_TEXT_DIM}; font-size: 11px;")

        layout.addWidget(self.title_label)
        layout.addWidget(self.gauge, alignment=Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.status_label)

    def set_language(self, lang: str) -> None:
        self._lang = lang
        self.title_label.setText(tr(lang, self._title_key).upper())
        self.set_battery(self._level, self._note)

    def set_battery(self, level: int | None, note: str | None = None) -> None:
        self._level = level
        self._note = note
        self.gauge.set_level(level)
        if note is not None:
            self.status_label.setText(note)
        elif level is None:
            self.status_label.setText(tr(self._lang, "batt_status_none"))
            self.status_label.setStyleSheet(f"color: {JBL_TEXT_DIM}; font-size: 11px;")
        elif level < 20:
            self.status_label.setText(tr(self._lang, "batt_status_low"))
            self.status_label.setStyleSheet("color: #F87171; font-size: 11px; font-weight: 600;")
        else:
            self.status_label.setText(tr(self._lang, "batt_status_ok"))
            self.status_label.setStyleSheet(f"color: {JBL_TEXT_MUTED}; font-size: 11px;")


class _AncGlyph(QWidget):
    """Vector icon for ANC mode cards."""

    def __init__(self, mode: AncMode, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._mode = mode
        self._active = False
        self.setFixedSize(28, 28)

    def set_language(self, lang: str) -> None:
        self._lang = lang
        self.title_lbl.setText(self.mode.label_for(lang))
        self.sub_lbl.setText(self.mode.subtitle_for(lang))

    def set_active(self, active: bool) -> None:
        if self._active != active:
            self._active = active
            self.update()

    def paintEvent(self, event) -> None:  # type: ignore[override]
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        color = QColor(JBL_ORANGE if self._active else JBL_TEXT_MUTED)
        p.setPen(QPen(color, 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.setBrush(Qt.BrushStyle.NoBrush)

        if self._mode == AncMode.ANC:
            # Sound shield / blocked waves
            p.drawArc(QRectF(5, 5, 18, 18), 45 * 16, 270 * 16)
            p.drawLine(8, 20, 20, 8)
        elif self._mode == AncMode.AMBIENT_AWARE:
            # Open concentric sound waves
            p.drawEllipse(QRectF(11, 11, 6, 6))
            p.drawArc(QRectF(6, 6, 16, 16), -50 * 16, 100 * 16)
            p.drawArc(QRectF(6, 6, 16, 16), 130 * 16, 100 * 16)
        elif self._mode == AncMode.TALK_THRU:
            # Speech bubble / voice pass
            p.drawRoundedRect(QRectF(4, 5, 20, 14), 5, 5)
            p.drawLine(9, 19, 7, 24)
            p.drawLine(7, 24, 14, 19)
        else:
            # Off: minimal circle with center dot
            p.drawEllipse(QRectF(6, 6, 16, 16))
            p.drawPoint(14, 14)


class AncModeCard(QPushButton):
    """Tactile JBL-styled mode selector card for ANC / Ambient / TalkThru / Off."""

    def __init__(self, mode: AncMode, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.mode = mode
        self._lang = DEFAULT_LANGUAGE
        self.setObjectName("AncModeCard")
        self.setAutoDefault(False)
        self.setDefault(False)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(74)
        self.setProperty("active", "false")

        root = QHBoxLayout(self)
        root.setContentsMargins(14, 10, 14, 10)
        root.setSpacing(12)

        self.glyph = _AncGlyph(mode)
        root.addWidget(self.glyph)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)

        self.title_lbl = QLabel(mode.label)
        self.title_lbl.setStyleSheet(
            f"color: {JBL_TEXT}; font-size: 14px; font-weight: 700; background: transparent;"
        )
        self.sub_lbl = QLabel(mode.subtitle)
        self.sub_lbl.setStyleSheet(
            f"color: {JBL_TEXT_MUTED}; font-size: 11px; background: transparent;"
        )
        self.sub_lbl.setWordWrap(True)

        text_col.addWidget(self.title_lbl)
        text_col.addWidget(self.sub_lbl)
        root.addLayout(text_col, stretch=1)

        self.dot = QLabel("●")
        self.dot.setStyleSheet(f"color: {JBL_ORANGE}; font-size: 13px; background: transparent;")
        self.dot.setVisible(False)
        root.addWidget(self.dot)

    def set_language(self, lang: str) -> None:
        self._lang = lang
        self.title_lbl.setText(self.mode.label_for(lang))
        self.sub_lbl.setText(self.mode.subtitle_for(lang))

    def set_active(self, active: bool) -> None:
        self.setProperty("active", "true" if active else "false")
        self.glyph.set_active(active)
        self.dot.setVisible(active)
        self.title_lbl.setStyleSheet(
            f"color: {'#FFFFFF' if active else JBL_TEXT}; font-size: 14px; font-weight: 700; background: transparent;"
        )
        self.style().unpolish(self)
        self.style().polish(self)
        self.update()
