"""JBL-branded dark visual theme and QSS stylesheet."""

JBL_BG = "#0D0D10"
JBL_PANEL = "#16161B"
JBL_CARD = "#1D1D24"
JBL_CARD_HOVER = "#25252F"
JBL_BORDER = "#2C2C38"

JBL_ORANGE = "#FF4B00"
JBL_ORANGE_HOVER = "#FF6524"
JBL_ORANGE_DIM = "#381A10"

JBL_TEXT = "#F5F5F7"
JBL_TEXT_MUTED = "#9A9AA8"
JBL_TEXT_DIM = "#6A6A78"

BATT_HIGH = "#22C55E"
BATT_MID = "#F59E0B"
BATT_LOW = "#EF4444"
BATT_NONE = "#464654"


def battery_color(level: int | None) -> str:
    if level is None:
        return BATT_NONE
    if level > 50:
        return BATT_HIGH
    if level >= 20:
        return BATT_MID
    return BATT_LOW


APP_QSS = f"""
QMainWindow, QWidget#RootWidget {{
    background-color: {JBL_BG};
    color: {JBL_TEXT};
    font-family: "Inter", "Noto Sans", "DejaVu Sans", sans-serif;
    font-size: 13px;
}}

QLabel#SectionTitle {{
    color: {JBL_TEXT_MUTED};
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1.4px;
}}

QFrame#HeaderBar {{
    background-color: {JBL_PANEL};
    border: 1px solid {JBL_BORDER};
    border-radius: 16px;
}}

QLabel#JblLogoBadge {{
    background-color: {JBL_ORANGE};
    color: #FFFFFF;
    font-size: 20px;
    font-weight: 900;
    border-radius: 10px;
    padding: 4px 12px;
    letter-spacing: -0.5px;
}}

QLabel#ProductTitle {{
    color: {JBL_TEXT};
    font-size: 18px;
    font-weight: 800;
    letter-spacing: 0.4px;
}}

QLabel#ProductSub {{
    color: {JBL_TEXT_MUTED};
    font-size: 12px;
}}

QLabel#StatusPill {{
    background-color: {JBL_CARD};
    border: 1px solid {JBL_BORDER};
    border-radius: 12px;
    padding: 5px 12px;
    font-size: 12px;
    font-weight: 600;
    color: {JBL_TEXT_MUTED};
}}

QLabel#StatusPill[state="connected"] {{
    background-color: rgba(34, 197, 94, 0.14);
    border-color: rgba(34, 197, 94, 0.45);
    color: #4ADE80;
}}

QLabel#StatusPill[state="warn"] {{
    background-color: rgba(255, 75, 0, 0.16);
    border-color: rgba(255, 75, 0, 0.55);
    color: #FF8A5B;
}}

QLabel#StatusPill[state="demo"] {{
    background-color: rgba(245, 158, 11, 0.16);
    border-color: rgba(245, 158, 11, 0.50);
    color: #FBBF24;
}}

QFrame#PanelCard {{
    background-color: {JBL_PANEL};
    border: 1px solid {JBL_BORDER};
    border-radius: 16px;
}}

QFrame#PermissionBanner {{
    background-color: rgba(255, 75, 0, 0.10);
    border: 1px solid rgba(255, 75, 0, 0.48);
    border-radius: 14px;
}}

QFrame#BatteryCard {{
    background-color: {JBL_CARD};
    border: 1px solid {JBL_BORDER};
    border-radius: 14px;
}}

QPushButton#AncModeCard {{
    background-color: {JBL_CARD};
    border: 1px solid {JBL_BORDER};
    border-radius: 14px;
    text-align: left;
    padding: 12px 14px;
    color: {JBL_TEXT};
}}

QPushButton#AncModeCard:hover {{
    background-color: {JBL_CARD_HOVER};
    border-color: #424254;
}}

QPushButton#AncModeCard[active="true"] {{
    background-color: {JBL_ORANGE_DIM};
    border: 2px solid {JBL_ORANGE};
}}

QPushButton#AncModeCard:disabled {{
    background-color: #15151B;
    border-color: #22222C;
    color: {JBL_TEXT_DIM};
}}

QPushButton#ActionBtn {{
    background-color: {JBL_CARD};
    border: 1px solid {JBL_BORDER};
    border-radius: 10px;
    padding: 7px 14px;
    color: {JBL_TEXT};
    font-weight: 600;
}}

QPushButton#ActionBtn:hover {{
    background-color: {JBL_CARD_HOVER};
    border-color: #464658;
}}

QPushButton#PrimaryBtn {{
    background-color: {JBL_ORANGE};
    border: none;
    border-radius: 10px;
    padding: 8px 16px;
    color: #FFFFFF;
    font-weight: 700;
}}

QPushButton#PrimaryBtn:hover {{
    background-color: {JBL_ORANGE_HOVER};
}}

QPushButton#MuteBtn {{
    background-color: {JBL_CARD};
    border: 1px solid {JBL_BORDER};
    border-radius: 8px;
    padding: 5px 10px;
    color: {JBL_TEXT};
    font-weight: 600;
    min-width: 78px;
}}

QPushButton#MuteBtn:hover {{
    background-color: {JBL_CARD_HOVER};
}}

QPushButton#MuteBtn:checked {{
    background-color: rgba(239, 68, 68, 0.18);
    border-color: rgba(239, 68, 68, 0.65);
    color: #FCA5A5;
}}

QSlider::groove:horizontal {{
    height: 6px;
    background: #2B2B36;
    border-radius: 3px;
}}

QSlider::sub-page:horizontal {{
    background: {JBL_ORANGE};
    border-radius: 3px;
}}

QSlider::handle:horizontal {{
    background: #FFFFFF;
    border: 2px solid {JBL_ORANGE};
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 9px;
}}

QPlainTextEdit#HidConsole {{
    background-color: #09090C;
    border: 1px solid {JBL_BORDER};
    border-radius: 10px;
    color: #C7C7D4;
    font-family: "JetBrains Mono", "DejaVu Sans Mono", monospace;
    font-size: 11px;
    padding: 8px;
}}

QLabel#VersionLabel {{
    color: {JBL_TEXT_DIM};
    font-size: 11px;
    font-weight: 600;
    padding: 0 4px;
}}

QLabel#RepoLinkLabel {{
    color: {JBL_TEXT_MUTED};
    font-size: 11px;
    font-weight: 600;
    padding: 0 2px;
}}

QCheckBox {{
    color: {JBL_TEXT};
    spacing: 8px;
    font-size: 12px;
    font-weight: 600;
    background: transparent;
}}

QCheckBox::indicator {{
    width: 17px;
    height: 17px;
    border-radius: 5px;
    border: 1px solid #3A3A4A;
    background-color: {JBL_CARD};
}}

QCheckBox::indicator:hover {{
    border-color: {JBL_ORANGE_HOVER};
}}

QCheckBox::indicator:checked {{
    background-color: {JBL_ORANGE};
    border-color: {JBL_ORANGE};
}}

QComboBox#LangSelector {{
    background-color: {JBL_CARD};
    border: 1px solid {JBL_BORDER};
    border-radius: 10px;
    padding: 5px 10px;
    color: {JBL_TEXT};
    font-size: 12px;
    font-weight: 700;
    min-width: 58px;
}}

QComboBox#LangSelector:hover {{
    background-color: {JBL_CARD_HOVER};
    border-color: #464658;
}}

QComboBox#LangSelector::drop-down {{
    border: none;
    width: 18px;
}}

QComboBox#LangSelector QAbstractItemView {{
    background-color: {JBL_PANEL};
    border: 1px solid {JBL_BORDER};
    color: {JBL_TEXT};
    selection-background-color: {JBL_ORANGE};
    selection-color: #FFFFFF;
    outline: 0;
}}
"""
