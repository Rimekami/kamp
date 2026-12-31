"""
Sınav Haftası — Ortak Mat Siyah / Grafit Koyu Tema
"""
from __future__ import annotations

from config import THEME_COLORS


def format_seconds(sec: int) -> str:
    sec = max(0, int(sec))
    hrs = sec // 3600
    mins = (sec % 3600) // 60
    rem = sec % 60
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{rem:02d}"
    return f"{mins:02d}:{rem:02d}"


def format_countdown_days(sec: int) -> str:
    sec = max(0, int(sec))
    days = sec // 86400
    hrs = (sec % 86400) // 3600
    mins = (sec % 3600) // 60
    rem = sec % 60
    return f"{days:02d} Gün  :  {hrs:02d} Saat  :  {mins:02d} Dk  :  {rem:02d} Sn"


def build_global_stylesheet() -> str:
    c = THEME_COLORS
    return f"""
    QMainWindow, QDialog, QWidget {{
        background-color: {c['bg_main']};
        color: {c['text_primary']};
        font-family: 'Segoe UI', 'Inter', sans-serif;
        font-size: 13px;
    }}
    QFrame#CardPanel {{
        background-color: {c['bg_card']};
        border: 1px solid {c['border']};
        border-radius: 10px;
    }}
    QFrame#AlertBannerCrimson {{
        background-color: #261112;
        border: 1px solid {c['crimson']};
        border-radius: 10px;
    }}
    QFrame#AlertBannerAmber {{
        background-color: #241A0B;
        border: 1px solid {c['amber']};
        border-radius: 10px;
    }}
    QFrame#PreCampCard {{
        background-color: {c['bg_card']};
        border: 1px solid {c['emerald']};
        border-radius: 10px;
    }}
    QLabel {{
        background: transparent;
        color: {c['text_primary']};
    }}
    QLabel#MutedLabel {{
        color: {c['text_secondary']};
    }}
    QPushButton {{
        background-color: #1E212B;
        color: {c['text_primary']};
        border: 1px solid {c['border']};
        border-radius: 7px;
        padding: 8px 14px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background-color: #262A36;
        border-color: #363B4A;
    }}
    QPushButton:pressed {{
        background-color: #14161D;
    }}
    QPushButton:disabled {{
        color: #555966;
        background-color: #13151B;
        border-color: #1D2028;
    }}
    QPushButton#EmeraldBtn {{
        background-color: {c['emerald']};
        color: #FFFFFF;
        border: 1px solid #39A86B;
    }}
    QPushButton#EmeraldBtn:hover {{
        background-color: #359E63;
    }}
    QPushButton#CrimsonBtn {{
        background-color: {c['crimson']};
        color: #FFFFFF;
        border: 1px solid #D94A3B;
    }}
    QPushButton#CrimsonBtn:hover {{
        background-color: #D14233;
    }}
    QPushButton#AmberBtn {{
        background-color: {c['amber']};
        color: #FFFFFF;
        border: 1px solid #E59710;
    }}
    QPushButton#AmberBtn:hover {{
        background-color: #E0920B;
    }}
    QPushButton#SubjectPill {{
        background-color: #13151B;
        color: {c['text_secondary']};
        border: 1px solid {c['border']};
        border-radius: 15px;
        padding: 6px 13px;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#SubjectPill[selected="true"] {{
        background-color: {c['emerald']};
        color: #FFFFFF;
        border: 1px solid #3CB06E;
    }}
    QLineEdit, QComboBox, QTextEdit, QSpinBox, QDateEdit, QTimeEdit {{
        background-color: {c['bg_main']};
        color: {c['text_primary']};
        border: 1px solid {c['border']};
        border-radius: 7px;
        padding: 7px 10px;
        selection-background-color: {c['emerald']};
    }}
    QLineEdit:focus, QComboBox:focus, QTextEdit:focus, QSpinBox:focus, QDateEdit:focus, QTimeEdit:focus {{
        border: 1px solid {c['emerald']};
    }}
    QProgressBar {{
        background-color: {c['bg_main']};
        border: 1px solid {c['border']};
        border-radius: 6px;
        text-align: center;
        color: {c['text_primary']};
        font-weight: 700;
    }}
    QProgressBar::chunk {{
        background-color: {c['emerald']};
        border-radius: 5px;
    }}
    QScrollArea {{
        border: none;
        background-color: transparent;
    }}
    QScrollBar:vertical, QScrollBar:horizontal {{
        background: {c['bg_main']};
        width: 9px;
        height: 9px;
    }}
    QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
        background: {c['border']};
        min-height: 24px;
        min-width: 24px;
        border-radius: 4px;
    }}
    QCheckBox {{
        color: {c['text_primary']};
        spacing: 8px;
    }}
    QCheckBox::indicator {{
        width: 16px;
        height: 16px;
        border-radius: 4px;
        border: 1px solid {c['border']};
        background-color: {c['bg_main']};
    }}
    QCheckBox::indicator:checked {{
        background-color: {c['emerald']};
        border-color: {c['emerald']};
    }}
    """
