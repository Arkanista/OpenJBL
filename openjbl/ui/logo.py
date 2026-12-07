"""Official JBL core vector logo (without ® or 'by HARMAN') and Qt icon rendering."""

from __future__ import annotations

from PyQt6.QtCore import QByteArray, QRectF, Qt
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QWidget

from ..race_protocol import AncMode

_PATH_WHITE = "m 336.50272,682.24239 -68.666,0 0,43.332 68.666,0 0,-43.332 z"
_PATH_ORANGE = (
    "m 333.54352,687.00369 -16.776,0 0,33.72 5.536,0 0,-28.854 c 0,-1.575 1.28,-2.855 2.853,-2.855 "
    "1.576,0 2.853,1.28 2.853,2.855 l -0.003,5.871 5.537,0 0,-10.737 z m -20.804,22.48 c 0,-1.678 "
    "-1.468,-4.655 -3.647,-4.655 2.179,0 3.647,-1.886 3.647,-3.314 l 0,-10.107 c 0,-1.719 -1.383,-4.404 "
    "-5.535,-4.404 l -11.072,0 0,33.72 11.072,0 c 2.138,0 5.535,-1.762 5.535,-5.494 l 0,-5.746 z m "
    "-20.801,-16.608 c 0,-3.358 -2.18,-6.374 -8.389,-6.374 -6.207,0 -8.387,3.942 -8.387,6.374 l 0,4.865 "
    "5.535,0 0.003,-5.871 c 0,-1.575 1.279,-2.855 2.853,-2.855 1.575,0 2.85,1.32 2.85,2.895 l -0.001,28.814 "
    "5.536,0 0,-27.848 z m -14.008,14.947 c 1.768,0 3.202,-1.433 3.202,-3.205 0,-1.768 -1.434,-3.203 "
    "-3.202,-3.203 -1.77,0 -3.203,1.435 -3.203,3.203 0,1.772 1.433,3.205 3.203,3.205 m 5.117,12.901 "
    "-5.117,-11.658 -5.117,11.658 10.234,0 z m -30.365,-57.205 97.97,0 0,80.522 -97.97,0 0,-80.522 z m "
    "52.006,54.018 -3.02,0 0,-11.323 3.02,-0.01 c 2.013,0 2.516,0.345 2.516,5.628 0,5.284 -0.503,5.705 "
    "-2.516,5.705 m 0.335,-14.179 -3.355,0 0,-13.585 3.355,-0.008 c 2.181,0 2.181,1.477 2.181,6.759 "
    "0,5.286 0,6.834 -2.181,6.834"
)

JBL_LOGO_RECT_SVG = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 97.97 80.522">
  <g transform="translate(-252.68252, 744.04069) scale(1, -1)">
    <path d="{_PATH_WHITE}" fill="#ffffff"/>
    <path d="{_PATH_ORANGE}" fill="#f26522"/>
  </g>
</svg>"""

JBL_LOGO_ICON_SVG = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">
  <g transform="translate(1.015, 9.739) translate(-252.68252, 744.04069) scale(1, -1)">
    <path d="{_PATH_WHITE}" fill="#ffffff"/>
    <path d="{_PATH_ORANGE}" fill="#f26522"/>
  </g>
</svg>"""


def render_jbl_icon_pixmap(size: int = 64, anc_dot_color: str | None = None) -> QPixmap:
    """Render the official square JBL icon SVG into a QPixmap."""
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)

    renderer = QSvgRenderer(QByteArray(JBL_LOGO_ICON_SVG.encode("utf-8")))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(p, QRectF(0, 0, size, size))

    if anc_dot_color:
        dot = max(6.0, size * 0.22)
        margin = max(1.0, size * 0.04)
        p.setPen(QColor("#0D0D10"))
        p.setBrush(QColor(anc_dot_color))
        p.drawEllipse(QRectF(size - dot - margin, size - dot - margin, dot, dot))

    p.end()
    return pm


def build_app_icon(anc_mode: AncMode = AncMode.UNKNOWN) -> QIcon:
    """Build window/tray icon using the official JBL vector logo."""
    dot: str | None = None
    if anc_mode == AncMode.ANC:
        dot = "#22C55E"
    elif anc_mode in (AncMode.AMBIENT_AWARE, AncMode.TALK_THRU):
        dot = "#38BDF8"
    return QIcon(render_jbl_icon_pixmap(64, anc_dot_color=dot))


class JblLogoWidget(QWidget):
    """Header widget rendering the crisp rectangular official JBL vector logo."""

    def __init__(self, height: int = 44, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        width = round(height * (97.97 / 80.522))
        self.setFixedSize(width, height)
        self._renderer = QSvgRenderer(QByteArray(JBL_LOGO_RECT_SVG.encode("utf-8")), self)

    def paintEvent(self, event) -> None:  # type: ignore[override]
        del event
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._renderer.render(p, QRectF(0, 0, self.width(), self.height()))
        p.end()
