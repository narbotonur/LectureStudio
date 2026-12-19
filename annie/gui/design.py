"""Annie's Calm Glass 2.0 visual system, 4 switchable themes, and app icon loader."""
from datetime import datetime
from pathlib import Path
import sys

from PyQt5.QtCore import Qt, QRectF, QPointF
from PyQt5.QtGui import (QColor, QPainter, QPainterPath, QLinearGradient,
                         QRadialGradient, QPen, QFont, QPalette, QPixmap, QIcon)
from PyQt5.QtWidgets import (
    QWidget, QFrame, QLabel, QPushButton, QVBoxLayout, QHBoxLayout,
    QGridLayout, QScrollArea, QTextEdit, QSizePolicy, QShortcut,
)

UI_FONT = 'Helvetica Neue' if sys.platform == 'darwin' else 'Segoe UI'
MONO_FONT = 'Menlo' if sys.platform == 'darwin' else 'Consolas'

STUDIO_THEME_LABELS = (
    ('midnight', 'Midnight Glass', '#6366F1'),
    ('emerald', 'Obsidian Emerald', '#10B981'),
    ('dusk', 'Warm Dusk', '#F97316'),
    ('paper', 'Daylight Paper', '#4F46E5'),
)

STUDIO_THEMES = {
    'midnight': {
        'subtitle': 'Indigo glass',
        'bg': '#0B0F1C',
        'bg_grad': ('#10172B', '#0B0F1C', '#0C1628'),
        'glow_tl': (99, 102, 241, 62),
        'glow_br': (14, 165, 233, 46),
        'sidebar': '#0F1629',
        'sidebar_rgba': 'rgba(15, 22, 41, 208)',
        'topbar': '#0E1526',
        'topbar_rgba': 'rgba(13, 19, 36, 195)',
        'surface': '#141C31',
        'card_rgba': 'rgba(255, 255, 255, 13)',
        'card_hover_rgba': 'rgba(255, 255, 255, 22)',
        'raised': '#1B2540',
        'input': '#0B1020',
        'input_rgba': 'rgba(7, 11, 22, 148)',
        'border': '#253252',
        'border_rgba': 'rgba(255, 255, 255, 25)',
        'border_hi': '#3B4F7A',
        'border_hi_rgba': 'rgba(255, 255, 255, 48)',
        'text': '#F8FAFC',
        'muted': '#94A3B8',
        'accent': '#818CF8',
        'accent_strong': '#6366F1',
        'accent_hover': '#8B95FA',
        'accent_ink': '#FFFFFF',
        'accent_soft_rgba': 'rgba(129, 140, 248, 46)',
        'accent_border_rgba': 'rgba(165, 180, 252, 112)',
        'selection': '#232D54',
        'lead_bg': '#172040',
        'lead_grad_start': 'rgba(129, 140, 248, 52)',
        'lead_border': '#3D4C82',
        'success': '#34D399',
        'success_bg': '#112D28',
        'success_soft_rgba': 'rgba(52, 211, 153, 42)',
        'warn': '#FBBF24',
        'warn_bg': '#2E2514',
        'warn_soft_rgba': 'rgba(251, 191, 36, 42)',
        'danger': '#FB7185',
        'danger_bg': '#341724',
        'danger_soft_rgba': 'rgba(251, 113, 133, 46)',
        'prayer': '#A78BFA',
        'prayer_bg': '#1E1B3A',
        'prayer_soft_rgba': 'rgba(167, 139, 250, 42)',
        'light': False,
    },
    'emerald': {
        'subtitle': 'Deep emerald',
        'bg': '#0B1110',
        'bg_grad': ('#101A18', '#0B1110', '#0C1615'),
        'glow_tl': (16, 185, 129, 56),
        'glow_br': (56, 189, 248, 38),
        'sidebar': '#0F1816',
        'sidebar_rgba': 'rgba(15, 24, 22, 212)',
        'topbar': '#0E1614',
        'topbar_rgba': 'rgba(13, 21, 19, 198)',
        'surface': '#14201D',
        'card_rgba': 'rgba(255, 255, 255, 12)',
        'card_hover_rgba': 'rgba(255, 255, 255, 20)',
        'raised': '#1B2B27',
        'input': '#0A1210',
        'input_rgba': 'rgba(6, 12, 11, 148)',
        'border': '#243833',
        'border_rgba': 'rgba(255, 255, 255, 24)',
        'border_hi': '#3B5E54',
        'border_hi_rgba': 'rgba(167, 243, 208, 66)',
        'text': '#F0FDF9',
        'muted': '#94A8A2',
        'accent': '#34D399',
        'accent_strong': '#10B981',
        'accent_hover': '#4ADEA8',
        'accent_ink': '#052E1E',
        'accent_soft_rgba': 'rgba(52, 211, 153, 42)',
        'accent_border_rgba': 'rgba(110, 231, 183, 110)',
        'selection': '#193A31',
        'lead_bg': '#132923',
        'lead_grad_start': 'rgba(52, 211, 153, 46)',
        'lead_border': '#2F6152',
        'success': '#34D399',
        'success_bg': '#112E26',
        'success_soft_rgba': 'rgba(52, 211, 153, 42)',
        'warn': '#FBBF24',
        'warn_bg': '#2C2414',
        'warn_soft_rgba': 'rgba(251, 191, 36, 42)',
        'danger': '#FB7185',
        'danger_bg': '#321821',
        'danger_soft_rgba': 'rgba(251, 113, 133, 46)',
        'prayer': '#A78BFA',
        'prayer_bg': '#1E1B33',
        'prayer_soft_rgba': 'rgba(167, 139, 250, 42)',
        'light': False,
    },
    'dusk': {
        'subtitle': 'Plum & amber',
        'bg': '#140F1F',
        'bg_grad': ('#1D152D', '#140F1F', '#171328'),
        'glow_tl': (244, 114, 182, 56),
        'glow_br': (251, 146, 60, 46),
        'sidebar': '#191228',
        'sidebar_rgba': 'rgba(24, 17, 38, 212)',
        'topbar': '#171124',
        'topbar_rgba': 'rgba(21, 15, 34, 198)',
        'surface': '#211833',
        'card_rgba': 'rgba(255, 255, 255, 14)',
        'card_hover_rgba': 'rgba(255, 255, 255, 24)',
        'raised': '#2B2042',
        'input': '#110C1B',
        'input_rgba': 'rgba(12, 8, 22, 148)',
        'border': '#392B54',
        'border_rgba': 'rgba(255, 255, 255, 28)',
        'border_hi': '#58437E',
        'border_hi_rgba': 'rgba(251, 182, 206, 74)',
        'text': '#FDF4F8',
        'muted': '#B0A2C2',
        'accent': '#FB923C',
        'accent_strong': '#F97316',
        'accent_hover': '#FCA45B',
        'accent_ink': '#271004',
        'accent_soft_rgba': 'rgba(251, 146, 60, 46)',
        'accent_border_rgba': 'rgba(253, 186, 116, 118)',
        'selection': '#3A2748',
        'lead_bg': '#291D3D',
        'lead_grad_start': 'rgba(251, 146, 60, 48)',
        'lead_border': '#614266',
        'success': '#34D399',
        'success_bg': '#162B2B',
        'success_soft_rgba': 'rgba(52, 211, 153, 42)',
        'warn': '#FBBF24',
        'warn_bg': '#342718',
        'warn_soft_rgba': 'rgba(251, 191, 36, 42)',
        'danger': '#FB7185',
        'danger_bg': '#3A1B2E',
        'danger_soft_rgba': 'rgba(251, 113, 133, 46)',
        'prayer': '#C084FC',
        'prayer_bg': '#2A1E45',
        'prayer_soft_rgba': 'rgba(192, 132, 252, 46)',
        'light': False,
    },
    'paper': {
        'subtitle': 'Crisp light',
        'bg': '#F3F6FB',
        'bg_grad': ('#F7F9FD', '#F3F6FB', '#EDF2FA'),
        'glow_tl': (99, 102, 241, 32),
        'glow_br': (14, 165, 233, 28),
        'sidebar': '#FFFFFF',
        'sidebar_rgba': 'rgba(255, 255, 255, 214)',
        'topbar': '#FFFFFF',
        'topbar_rgba': 'rgba(255, 255, 255, 218)',
        'surface': '#FFFFFF',
        'card_rgba': 'rgba(255, 255, 255, 228)',
        'card_hover_rgba': 'rgba(255, 255, 255, 248)',
        'raised': '#EBF0F8',
        'input': '#F1F5F9',
        'input_rgba': 'rgba(241, 245, 249, 236)',
        'border': '#D5DFEE',
        'border_rgba': 'rgba(15, 23, 42, 26)',
        'border_hi': '#A5B4FC',
        'border_hi_rgba': 'rgba(79, 70, 229, 76)',
        'text': '#0F172A',
        'muted': '#526074',
        'accent': '#4F46E5',
        'accent_strong': '#4338CA',
        'accent_hover': '#6366F1',
        'accent_ink': '#FFFFFF',
        'accent_soft_rgba': 'rgba(79, 70, 229, 30)',
        'accent_border_rgba': 'rgba(79, 70, 229, 92)',
        'selection': '#E0E7FF',
        'lead_bg': '#EEF2FF',
        'lead_grad_start': 'rgba(79, 70, 229, 32)',
        'lead_border': '#C7D2FE',
        'success': '#059669',
        'success_bg': '#DCFCE7',
        'success_soft_rgba': 'rgba(5, 150, 105, 32)',
        'warn': '#B45309',
        'warn_bg': '#FEF3C7',
        'warn_soft_rgba': 'rgba(217, 119, 6, 32)',
        'danger': '#E11D48',
        'danger_bg': '#FFE4E6',
        'danger_soft_rgba': 'rgba(225, 29, 72, 30)',
        'prayer': '#6D28D9',
        'prayer_bg': '#EDE9FE',
        'prayer_soft_rgba': 'rgba(109, 40, 217, 30)',
        'light': True,
    },
}


def current_theme_name():
    try:
        from annie import config
        name = getattr(config, 'STUDIO_THEME', 'midnight')
        return name if name in STUDIO_THEMES else 'midnight'
    except Exception:
        return 'midnight'


def current_palette(name=None):
    key = name if name in STUDIO_THEMES else current_theme_name()
    return STUDIO_THEMES[key]


def build_stylesheet(pal):
    bg = pal['bg']
    sidebar_rgba = pal['sidebar_rgba']
    topbar_rgba = pal['topbar_rgba']
    surface = pal['surface']
    card_rgba = pal['card_rgba']
    card_hover_rgba = pal['card_hover_rgba']
    raised = pal['raised']
    inp = pal['input']
    inp_rgba = pal['input_rgba']
    border = pal['border']
    border_rgba = pal['border_rgba']
    border_hi = pal['border_hi']
    border_hi_rgba = pal['border_hi_rgba']
    text = pal['text']
    muted = pal['muted']
    accent = pal['accent']
    accent_strong = pal['accent_strong']
    accent_hover = pal['accent_hover']
    accent_ink = pal['accent_ink']
    accent_soft_rgba = pal['accent_soft_rgba']
    accent_border_rgba = pal['accent_border_rgba']
    selection = pal['selection']
    lead_grad_start = pal['lead_grad_start']
    success = pal['success']
    success_soft_rgba = pal['success_soft_rgba']
    warn = pal['warn']
    warn_bg = pal['warn_bg']
    warn_soft_rgba = pal['warn_soft_rgba']
    danger = pal['danger']
    danger_bg = pal['danger_bg']
    danger_soft_rgba = pal['danger_soft_rgba']
    prayer = pal['prayer']
    prayer_soft_rgba = pal['prayer_soft_rgba']
    disabled_fg = '#94A3B8' if pal['light'] else '#64748B'

    return f'''
QWidget {{ color: {text}; font-family: '{UI_FONT}'; font-size: 13px; }}
QWidget#homeContent, QStackedWidget, QScrollArea {{ background: transparent; border: none; }}
QDialog, QMainWindow, QWidget#home, QWidget#annieSurface {{ background: {bg}; }}
QLabel {{ background: transparent; border: none; }}
QLabel[role="muted"] {{ color: {muted}; font-size: 12px; }}
QLabel[role="eyebrow"] {{ color: {accent}; font-size: 10px; font-weight: 700; letter-spacing: 1.5px; }}
QLabel[role="title"] {{ font-size: 24px; font-weight: 700; }}
QLabel[role="hero"] {{ font-size: 32px; font-weight: 700; }}
QLabel[role="section"] {{ font-size: 15px; font-weight: 650; }}
QLabel[role="lectureTitle"] {{ font-size: 22px; font-weight: 700; }}
QLabel[role="pageDescription"] {{ color: {muted}; font-size: 13px; }}
QLabel[role="studyClock"] {{ color: {accent}; font-family: '{MONO_FONT}'; font-size: 46px; font-weight: 600; padding: 12px 0; }}
QLabel[role="localBadge"] {{
    background: {success_soft_rgba}; color: {success};
    border: none; border-radius: 10px;
    padding: 3px 10px; font-size: 11px; font-weight: 600;
}}
QLabel[role="brandMark"] {{ background: transparent; border: none; }}
QLabel[role="studioTitle"] {{ color: {text}; font-size: 15px; font-weight: 700; }}
QLabel[role="studioStatus"], QLabel[role="fieldLabel"] {{ color: {muted}; font-size: 12px; }}
QLabel[role="attentionBadge"] {{
    background: {accent_soft_rgba}; color: {accent};
    border: none; border-radius: 10px; font-size: 13px; font-weight: 700;
}}
QLabel[role="attentionWarnBadge"] {{
    background: {warn_soft_rgba}; color: {warn};
    border: none; border-radius: 10px; font-size: 13px; font-weight: 700;
}}
QLabel[role="courseBadge"] {{
    background: {accent_soft_rgba}; color: {accent};
    border: none; border-radius: 7px; padding: 2px 8px; font-size: 11px; font-weight: 700;
}}
QLabel[role="kpiSuccessVal"] {{ color: {success}; font-family: '{MONO_FONT}'; font-size: 15px; font-weight: 700; }}
QLabel[role="kpiAccentVal"] {{ color: {text}; font-family: '{MONO_FONT}'; font-size: 15px; font-weight: 700; }}
QLabel[role="dateBadge"] {{
    background: {inp_rgba}; color: {text}; border: 1px solid {border_rgba};
    border-radius: 9px; font-size: 10px; font-weight: 700;
}}
QLabel[role="calendarHeading"] {{ color: {text}; font-size: 13px; font-weight: 700; }}
QLabel[role="pillAccent"] {{
    background: {accent_soft_rgba}; color: {accent};
    border: none; border-radius: 9px; padding: 2px 8px; font-size: 11px; font-weight: 600;
}}
QLabel[role="pillSuccess"] {{
    background: {success_soft_rgba}; color: {success};
    border: none; border-radius: 9px; padding: 2px 8px; font-size: 11px; font-weight: 600;
}}
QLabel[role="pillWarn"] {{
    background: {warn_soft_rgba}; color: {warn};
    border: none; border-radius: 9px; padding: 2px 8px; font-size: 11px; font-weight: 600;
}}
QLabel[role="pillDanger"] {{
    background: {danger_soft_rgba}; color: {danger};
    border: none; border-radius: 9px; padding: 2px 8px; font-size: 11px; font-weight: 600;
}}
QLabel[role="pillMuted"] {{
    background: {card_rgba}; color: {muted};
    border: none; border-radius: 9px; padding: 2px 8px; font-size: 11px; font-weight: 600;
}}
QLabel[role="flashcardText"] {{
    color: {text}; font-size: 16px; font-weight: 600; line-height: 1.45;
}}

QTableWidget {{
    background: {card_rgba}; alternate-background-color: {raised}; border: 1px solid {border_rgba};
    color: {text}; selection-color: {text}; border-radius: 12px;
    gridline-color: transparent; selection-background-color: {selection};
}}
QTableWidget::item {{ padding: 6px; border-bottom: 1px solid {border_rgba}; }}
QListWidget {{
    background: {card_rgba}; color: {text}; border: 1px solid {border_rgba};
    border-radius: 12px; selection-background-color: {selection}; selection-color: {text};
}}
QListWidget::item {{ padding: 8px; border-radius: 8px; }}
QHeaderView::section {{
    background: {inp}; color: {muted}; border: none;
    border-bottom: 1px solid {border_rgba}; padding: 7px 8px; font-size: 11px; font-weight: 600;
}}

QFrame[role="panel"], QFrame[role="notesOutput"] {{
    background: {card_rgba}; border: 1px solid {border_rgba}; border-radius: 15px;
}}
QFrame[role="homeLead"] {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 {lead_grad_start}, stop:0.65 {card_rgba}, stop:1 {card_rgba});
    border: 1px solid {border_hi_rgba}; border-radius: 16px;
}}
QFrame[role="toolGroup"], QFrame[role="attentionCard"] {{
    background: {card_rgba}; border: 1px solid {border_rgba}; border-radius: 15px;
}}
QFrame[role="attentionCard"]:hover {{
    background: {card_hover_rgba}; border-color: {border_hi_rgba};
}}
QFrame[role="notesInput"] {{ background: {card_rgba}; border: 1px solid {border_rgba}; border-radius: 15px; }}
QFrame[role="warnCallout"] {{ background: {warn_soft_rgba}; border: 1px solid {border_rgba}; border-radius: 11px; }}
QFrame[role="timelineAccent"] {{
    background: {card_rgba}; border: 1px solid {border_rgba}; border-left: 3px solid {accent}; border-radius: 11px;
}}
QFrame[role="timelinePrayer"] {{
    background: {prayer_soft_rgba}; border: 1px solid {border_rgba}; border-left: 3px solid {prayer}; border-radius: 11px;
}}
QFrame[role="timelineWarn"] {{
    background: {warn_soft_rgba}; border: 1px solid {border_rgba}; border-left: 3px solid {warn}; border-radius: 11px;
}}
QFrame[role="timelineDanger"] {{
    background: {danger_soft_rgba}; border: 1px solid {border_rgba}; border-left: 3px solid {danger}; border-radius: 11px;
}}
QFrame[role="routineCard"] {{
    background: {card_rgba}; border: 1px solid {border_rgba}; border-radius: 14px;
}}
QFrame[role="routineCard"][selected="true"] {{
    background: {accent_soft_rgba}; border: 1px solid {accent_border_rgba};
}}
QFrame[role="routineCardDone"] {{
    background: {card_rgba}; border: 1px solid {success_soft_rgba}; border-radius: 14px;
}}
QFrame[role="routineCardDone"][selected="true"] {{
    background: {accent_soft_rgba}; border: 1px solid {accent_border_rgba};
}}
QFrame[role="statusToast"] {{
    background: {inp_rgba}; border: 1px solid {border_hi_rgba}; border-radius: 11px;
}}
QFrame[role="studioHeader"] {{
    background: {topbar_rgba}; border: none; border-bottom: 1px solid {border_rgba}; border-radius: 0px;
}}
QFrame[role="navigation"] {{
    background: {sidebar_rgba}; border: none; border-right: 1px solid {border_rgba}; border-radius: 0px;
}}
QFrame[role="navigation"][compact="true"] {{
    background: {sidebar_rgba}; border: none; border-bottom: 1px solid {border_rgba}; border-radius: 0px;
}}
QFrame[role="sidebarDivider"] {{ background: {border_rgba}; border: none; max-height: 1px; }}
QFrame[role="prayerMiniCard"] {{
    background: {prayer_soft_rgba}; border: 1px solid {border_rgba}; border-radius: 12px;
}}
QLabel[role="prayerMiniTitle"] {{ color: {pal['prayer']}; font-size: 11px; font-weight: 700; }}
QLabel[role="prayerMiniTime"] {{ color: {text}; font-family: '{MONO_FONT}'; font-size: 12px; font-weight: 700; }}
QLabel[role="prayerMiniSub"] {{ color: {muted}; font-size: 11px; }}

QFrame[role="recordingBar"], QFrame[role="transport"] {{
    background: {card_rgba}; border: 1px solid {border_rgba}; border-radius: 15px;
}}
QFrame[role="insetCard"], QFrame[role="kpiSuccessCard"] {{
    background: {inp_rgba}; border: 1px solid {border_rgba}; border-radius: 12px;
}}
QFrame[role="flashcardStage"] {{
    background: {card_rgba}; border: 1px solid {border_hi_rgba}; border-radius: 18px;
}}
QFrame[role="kpiAccentCard"] {{
    background: {accent_soft_rgba}; border: 1px solid {accent_border_rgba}; border-radius: 12px;
}}
QFrame[role="recordingPill"] {{
    background: {danger_soft_rgba}; border: 1px solid {danger}; border-radius: 11px;
}}
QFrame[role="studioFooter"] {{ background: transparent; border-top: 1px solid {border_rgba}; }}
QFrame[role="lectureNavigation"] {{
    background: {inp_rgba}; border: 1px solid {border_rgba}; border-radius: 12px;
}}

QPushButton {{
    background: {card_rgba}; border: 1px solid {border_rgba}; border-radius: 10px;
    color: {text}; padding: 7px 13px; font-size: 12px; font-weight: 600;
}}
QPushButton:hover {{ background: {card_hover_rgba}; border-color: {border_hi_rgba}; }}
QPushButton:focus {{ border: 1px solid {accent}; }}
QPushButton:pressed {{ background: {selection}; }}
QPushButton[role="primary"] {{
    background: {accent_strong}; color: {accent_ink}; border: 1px solid {accent_border_rgba};
}}
QPushButton[role="primary"]:hover {{ background: {accent_hover}; border-color: {accent_hover}; }}

QPushButton[role="nav"] {{
    background: transparent; border: 1px solid transparent; border-radius: 10px;
    color: {muted}; text-align: left; padding: 8px 11px; font-size: 12px;
}}
QPushButton[role="nav"]:hover {{ background: {card_rgba}; color: {text}; border-color: transparent; }}
QPushButton[role="nav"]:checked {{
    background: {accent_soft_rgba}; color: {text}; border: 1px solid {accent_border_rgba}; font-weight: 700;
}}

QPushButton[role="lectureNav"] {{
    background: transparent; border: 1px solid transparent; border-radius: 9px;
    padding: 5px 11px; font-size: 12px; color: {muted}; font-weight: 600;
}}
QPushButton[role="lectureNav"]:hover {{ color: {text}; background: {card_rgba}; }}
QPushButton[role="lectureNav"]:checked {{
    background: {accent_strong}; color: {accent_ink}; border-color: {accent};
}}
QPushButton[role="nav"]:focus, QPushButton[role="lectureNav"]:focus {{ border-color: {accent}; }}

QPushButton[role="quiet"], QPushButton#studioUtilityButton {{
    background: transparent; border: 1px solid transparent; border-radius: 10px; color: {muted};
}}
QPushButton[role="quiet"]:hover, QPushButton#studioUtilityButton:hover {{
    background: {card_hover_rgba}; color: {text}; border-color: {border_rgba};
}}
QPushButton[role="quiet"]:focus, QPushButton#studioUtilityButton:focus {{ border-color: {accent}; }}
QPushButton[role="quiet"]:disabled {{ color: {disabled_fg}; background: transparent; border-color: transparent; }}
QPushButton#studioUtilityButton[pinned="true"] {{
    background: {accent_soft_rgba}; color: {accent}; border: 1px solid {accent_border_rgba};
}}

QPushButton#cmdTrigger {{
    background: {inp_rgba}; border: 1px solid {border_rgba}; border-radius: 10px;
    color: {muted}; text-align: left; padding: 6px 12px; font-weight: 500;
}}
QPushButton#cmdTrigger:hover {{ border-color: {border_hi_rgba}; color: {text}; }}

QPushButton[role="themePill"] {{
    background: {inp_rgba}; border: 1px solid {border_rgba}; border-radius: 12px;
    color: {muted}; padding: 8px 13px; font-size: 12px; font-weight: 600;
}}
QPushButton[role="themePill"]:hover {{ background: {card_hover_rgba}; color: {text}; border-color: {border_hi_rgba}; }}
QPushButton[role="themePill"]:checked {{
    background: {accent_soft_rgba}; color: {text}; border: 1px solid {accent_border_rgba}; font-weight: 700;
}}

QPushButton[role="commandRow"] {{
    background: transparent; border-color: transparent; text-align: left;
    padding: 7px 9px; color: {text}; border-radius: 9px;
}}
QPushButton[role="commandRow"]:hover {{ background: {card_hover_rgba}; }}
QPushButton[role="commandRow"]:focus {{ border-color: {accent}; }}
QPushButton[role="commandRow"]:disabled {{ color: {disabled_fg}; }}

QPushButton#transcriptPlay {{
    background: {accent_soft_rgba}; border: 1px solid {accent_border_rgba}; color: {text}; padding: 5px 12px;
}}
QPushButton#transcriptPlay:hover {{ background: {accent_strong}; color: {accent_ink}; }}
QPushButton#transcriptPlay:disabled {{ background: {raised}; color: {disabled_fg}; }}

QPushButton[role="circlePlay"] {{
    background: {accent_strong}; color: {accent_ink}; border: 1px solid {accent_border_rgba};
    border-radius: 18px; padding: 0px; font-size: 13px; font-weight: 700;
}}
QPushButton[role="circlePlay"]:hover {{ background: {accent_hover}; }}
QPushButton[role="circlePlay"]:disabled {{ background: {raised}; color: {disabled_fg}; border-color: {border_rgba}; }}

QPushButton[role="chip"] {{
    background: {card_rgba}; color: {muted}; border: 1px solid {border_rgba};
    border-radius: 9px; padding: 4px 10px; font-size: 11px; font-weight: 600;
}}
QPushButton[role="chip"]:hover {{ background: {card_hover_rgba}; color: {text}; border-color: {border_hi_rgba}; }}
QPushButton[role="chip"]:checked {{
    background: {accent_soft_rgba}; color: {accent}; border: 1px solid {accent_border_rgba}; font-weight: 700;
}}
QPushButton[role="pillAccent"] {{
    background: {accent_soft_rgba}; color: {accent}; border: 1px solid {accent_border_rgba};
    border-radius: 9px; padding: 4px 10px; font-size: 11px; font-weight: 700;
}}
QPushButton[role="pillAccent"]:hover {{ background: {accent_strong}; color: {accent_ink}; }}
QPushButton[role="pillSuccess"] {{
    background: {success_soft_rgba}; color: {success}; border: 1px solid {success_soft_rgba};
    border-radius: 9px; padding: 4px 10px; font-size: 11px; font-weight: 700;
}}
QPushButton[role="pillSuccess"]:hover {{ border-color: {success}; }}
QPushButton[role="pillWarn"] {{
    background: {warn_soft_rgba}; color: {warn}; border: 1px solid {warn_soft_rgba};
    border-radius: 9px; padding: 4px 10px; font-size: 11px; font-weight: 700;
}}
QPushButton[role="pillWarn"]:hover {{ border-color: {warn}; }}
QPushButton[role="pillDanger"] {{
    background: {danger_soft_rgba}; color: {danger}; border: 1px solid {danger_soft_rgba};
    border-radius: 9px; padding: 4px 10px; font-size: 11px; font-weight: 700;
}}
QPushButton[role="pillDanger"]:hover {{ border-color: {danger}; }}
QPushButton[role="quizOption"] {{
    background: {inp_rgba}; color: {text}; border: 1px solid {border_rgba};
    border-radius: 12px; padding: 11px 14px; font-size: 13px; font-weight: 600; text-align: left;
}}
QPushButton[role="quizOption"]:hover {{ background: {card_hover_rgba}; border-color: {border_hi_rgba}; }}
QPushButton[role="quizOption"][state="correct"] {{
    background: {success_soft_rgba}; color: {success}; border: 1px solid {success};
}}
QPushButton[role="quizOption"][state="wrong"] {{
    background: {danger_soft_rgba}; color: {danger}; border: 1px solid {danger};
}}

QPushButton[role="bookmarkChip"] {{
    background: {warn_soft_rgba}; color: {warn}; border: 1px solid {border_rgba};
    border-radius: 8px; padding: 4px 9px; font-size: 11px; font-weight: 600;
}}
QPushButton[role="bookmarkChip"]:hover {{ border-color: {warn}; }}

QPushButton[role="flipCard"] {{
    background: {card_rgba}; color: {text}; border: 1px solid {border_hi_rgba};
    border-radius: 16px; padding: 18px; font-size: 14px; font-weight: 600;
}}
QPushButton[role="flipCard"]:hover {{ background: {card_hover_rgba}; border-color: {accent}; }}

QSlider::groove:horizontal {{ height: 5px; background: {border_rgba}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {accent}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {accent}; width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; border: 2px solid {accent_ink}; }}
QSlider::handle:horizontal:disabled {{ background: {disabled_fg}; border: none; }}
QSlider#transcriptSeek::groove:horizontal {{ height: 4px; background: {border}; border-radius: 2px; }}
QSlider#transcriptSeek::sub-page:horizontal {{ background: {accent}; border-radius: 2px; }}
QSlider#transcriptSeek::handle:horizontal {{ background: {accent}; width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; border: none; }}
QSlider#transcriptSeek::handle:horizontal:disabled {{ background: {disabled_fg}; }}

QPushButton#recordButton {{
    min-width: 124px; border: 1px solid {accent_border_rgba}; border-radius: 11px;
    padding: 8px 16px; font-size: 12px; font-weight: 700;
}}
QPushButton#recordButton[state="idle"] {{ background: {accent_strong}; color: {accent_ink}; }}
QPushButton#recordButton[state="idle"]:hover {{ background: {accent_hover}; }}
QPushButton#recordButton[state="busy"] {{ background: {raised}; color: {muted}; border-color: {border}; }}

QPushButton#stopRecordingButton {{
    background: {danger}; color: #FFFFFF; border: 1px solid {danger}; border-radius: 10px;
    padding: 6px 14px; font-weight: 700;
}}
QPushButton#stopRecordingButton:hover {{ background: {danger_bg}; color: {danger}; }}
QPushButton#stopRecordingButton:disabled {{ background: {raised}; color: {muted}; border-color: {border}; }}

QPushButton[role="warmAction"] {{
    color: {warn}; border: 1px solid {border_hi_rgba}; background: {warn_soft_rgba}; border-radius: 10px;
}}
QPushButton[role="warmAction"]:hover {{ border-color: {warn}; background: {warn_bg}; }}
QPushButton#exportButton {{
    background: {card_rgba}; color: {text}; border: 1px solid {border_rgba}; border-radius: 10px;
}}
QPushButton#exportButton:hover {{ border-color: {accent}; color: {accent}; }}
QPushButton:disabled {{ color: {disabled_fg}; background: {card_rgba}; border-color: {border_rgba}; }}

QLineEdit, QComboBox, QTimeEdit, QDateEdit, QDateTimeEdit, QSpinBox, QDoubleSpinBox {{
    background: {inp_rgba}; color: {text}; border: 1px solid {border_rgba}; border-radius: 10px;
    padding: 8px 10px; selection-background-color: {selection};
}}
QLineEdit:focus, QComboBox:focus, QTextEdit:focus {{ border: 1px solid {accent}; }}
QAbstractSpinBox QLineEdit {{ border: none; padding: 0; background: transparent; }}
QComboBox::drop-down {{ border: none; width: 20px; }}
QComboBox[role="speakerFilter"]::down-arrow {{ width: 0; height: 0; }}
QComboBox QAbstractItemView, QMenu {{
    background: {surface}; color: {text}; border: 1px solid {border_hi};
    selection-background-color: {selection}; selection-color: {text};
}}
QMenu {{ padding: 6px; border-radius: 10px; }}
QMenu::item {{ padding: 8px 18px; border-radius: 7px; }}
QMenu::item:selected {{ background: {selection}; }}

QCalendarWidget QWidget {{ background: {raised}; color: {text}; }}
QCalendarWidget QAbstractItemView {{
    background: {surface}; color: {text}; selection-background-color: {accent_strong}; selection-color: {accent_ink};
}}

QTextEdit, QPlainTextEdit {{
    background: {inp_rgba}; color: {text}; border: 1px solid {border_rgba};
    border-radius: 12px; padding: 12px; font-size: 14px; selection-background-color: {selection};
}}
QTextEdit[role="paper"] {{
    background: transparent; border: 1px solid transparent; padding: 6px; font-size: 15px;
}}
QTextEdit[role="paper"]:focus {{ border-color: {border_hi_rgba}; }}
QTextEdit[role="quoteBox"] {{
    background: {inp_rgba}; color: {text}; border: 1px solid {border_rgba};
    border-left: 3px solid {accent}; border-radius: 12px; padding: 12px; font-size: 13px;
    selection-background-color: {selection};
}}
QTextEdit#transcriptBody {{ font-size: 14px; selection-color: {text}; selection-background-color: {selection}; }}

QTabWidget::pane {{ border: 1px solid {border_rgba}; background: {card_rgba}; border-radius: 12px; }}
QTabBar::tab {{
    background: {inp_rgba}; color: {muted}; border: 1px solid {border_rgba};
    padding: 7px 14px; border-top-left-radius: 9px; border-top-right-radius: 9px; margin-right: 3px;
}}
QTabBar::tab:selected {{ background: {surface}; color: {accent}; border-bottom-color: {surface}; font-weight: 600; }}

QProgressBar {{
    background: {inp_rgba}; border: 1px solid {border_rgba}; border-radius: 5px; text-align: center;
}}
QProgressBar::chunk {{ background: {accent}; border-radius: 4px; }}
QProgressBar[role="prayerProgress"] {{
    background: {border_rgba}; border: none; border-radius: 2px;
}}
QProgressBar[role="prayerProgress"]::chunk {{ background: {prayer}; border-radius: 2px; }}
QProgressBar[role="routineProgress"] {{
    background: {inp_rgba}; border: none; border-radius: 3px;
}}
QProgressBar[role="routineProgress"]::chunk {{ background: {accent}; border-radius: 3px; }}
QProgressBar[role="routineProgress"][met="true"]::chunk {{ background: {success}; }}

QScrollBar:vertical {{ width: 6px; background: transparent; }}
QScrollBar::handle:vertical {{ background: {border_hi_rgba}; border-radius: 3px; min-height: 28px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ height: 6px; background: transparent; }}
QScrollBar::handle:horizontal {{ background: {border_hi_rgba}; min-width: 28px; }}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical, QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: none; }}
QSplitter::handle {{ background: {border_rgba}; width: 2px; border-radius: 1px; }}
QSplitter::handle:hover {{ background: {accent}; }}
QCheckBox {{ color: {text}; spacing: 8px; }}
QCheckBox::indicator {{
    width: 16px; height: 16px; border: 1px solid {border_hi}; border-radius: 4px; background: {inp};
}}
QCheckBox::indicator:checked {{ background: {accent_strong}; border-color: {accent}; }}
QToolTip {{ background: {surface}; color: {text}; border: 1px solid {border_hi}; padding: 6px 9px; border-radius: 8px; }}
'''


def _sync_module_tokens(pal):
    global BACKGROUND, SURFACE, RAISED, BORDER, TEXT, MUTED, ACCENT, ACCENT_HOVER, SELECTION, STYLE
    BACKGROUND = pal['bg']
    SURFACE = pal['surface']
    RAISED = pal['raised']
    BORDER = pal['border']
    TEXT = pal['text']
    MUTED = pal['muted']
    ACCENT = pal['accent']
    ACCENT_HOVER = pal['accent_hover']
    SELECTION = pal['selection']
    STYLE = build_stylesheet(pal)


_sync_module_tokens(current_palette())


def set_studio_theme(name, persist=True):
    if name not in STUDIO_THEMES:
        raise ValueError(f'Unknown theme: {name}')
    try:
        from annie import config
        config.STUDIO_THEME = name
        if persist:
            config.save_settings()
    except Exception:
        if persist:
            raise
    _sync_module_tokens(STUDIO_THEMES[name])
    return STUDIO_THEMES[name]


def _asset_path(filename):
    bases = []
    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        bases.append(Path(sys._MEIPASS) / 'annie' / 'gui' / 'assets')
    bases.append(Path(__file__).resolve().parent / 'assets')
    for base in bases:
        candidate = base / filename
        if candidate.is_file():
            return candidate
    return None


def studio_icon():
    """Return Lecture Studio's multi-resolution squircle icon, with programmatic fallback."""
    for name in ('lecture_studio.ico', 'lecture_studio.png'):
        path = _asset_path(name)
        if path is not None:
            icon = QIcon(str(path))
            if not icon.isNull():
                return icon
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    rect = QRectF(4, 4, 56, 56)
    bg = QLinearGradient(rect.topLeft(), rect.bottomRight())
    bg.setColorAt(0.0, QColor('#1E1B4B'))
    bg.setColorAt(1.0, QColor('#0E7490'))
    p.setPen(Qt.NoPen)
    p.setBrush(bg)
    p.drawRoundedRect(rect, 14, 14)
    p.setPen(QPen(QColor('#F8FAFC'), 5.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawLine(QPointF(32, 16), QPointF(18, 46))
    p.drawLine(QPointF(32, 16), QPointF(46, 46))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#A7F3D0'))
    p.drawRoundedRect(QRectF(30, 31, 4, 11), 2, 2)
    p.end()
    return QIcon(pm)


def vector_icon(name: str, color: str, size: int = 18) -> QIcon:
    """Render crisp monochrome Calm Glass stroke icons for navigation and toolbars."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 24.0
    p.scale(s, s)
    pen = QPen(QColor(color), 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    if name == 'home':
        p.drawPolyline(QPointF(3, 10.5), QPointF(12, 3), QPointF(21, 10.5))
        p.drawPolyline(QPointF(5.5, 9.5), QPointF(5.5, 20), QPointF(18.5, 20), QPointF(18.5, 9.5))
    elif name == 'mic':
        p.drawRoundedRect(QRectF(9, 2.5, 6, 11), 3, 3)
        p.drawArc(QRectF(5, 5, 14, 12), 180 * 16, 180 * 16)
        p.drawLine(QPointF(12, 17), QPointF(12, 21.5))
        p.drawLine(QPointF(8.5, 21.5), QPointF(15.5, 21.5))
    elif name == 'review':
        p.drawPolyline(QPointF(8.5, 11.5), QPointF(11.5, 14.5), QPointF(21, 5))
        p.drawRoundedRect(QRectF(3.5, 4.5, 16, 16), 3, 3)
    elif name == 'calendar':
        p.drawRoundedRect(QRectF(3, 5, 18, 16), 3, 3)
        p.drawLine(QPointF(8, 2.5), QPointF(8, 6.5))
        p.drawLine(QPointF(16, 2.5), QPointF(16, 6.5))
        p.drawLine(QPointF(3, 10), QPointF(21, 10))
    elif name == 'study':
        p.drawPolyline(QPointF(2, 10), QPointF(12, 5), QPointF(22, 10), QPointF(12, 15), QPointF(2, 10))
        p.drawPolyline(QPointF(6.5, 12.5), QPointF(6.5, 18), QPointF(12, 20.5), QPointF(17.5, 18), QPointF(17.5, 12.5))
    elif name == 'settings':
        p.drawEllipse(QPointF(12, 12), 3.2, 3.2)
        p.drawEllipse(QPointF(12, 12), 7.8, 7.8)
    elif name == 'sidebar':
        p.drawRoundedRect(QRectF(3, 4.5, 18, 15), 2.8, 2.8)
        p.drawLine(QPointF(9, 4.5), QPointF(9, 19.5))
    elif name == 'search':
        p.drawEllipse(QPointF(10.5, 10.5), 6.2, 6.2)
        p.drawLine(QPointF(15.2, 15.2), QPointF(20.5, 20.5))
    elif name == 'phone':
        p.drawRoundedRect(QRectF(7, 2.5, 10, 19), 2.2, 2.2)
        p.drawLine(QPointF(11, 18.2), QPointF(13, 18.2))
    elif name == 'pin':
        p.drawLine(QPointF(12, 16.5), QPointF(12, 21.5))
        p.drawRoundedRect(QRectF(7, 4, 10, 8), 2, 2)
        p.drawLine(QPointF(5.5, 15.5), QPointF(18.5, 15.5))
    elif name == 'library':
        p.drawRoundedRect(QRectF(4.5, 3, 15, 18), 2, 2)
        p.drawLine(QPointF(8.5, 3), QPointF(8.5, 21))
    elif name == 'play':
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        path = QPainterPath()
        path.moveTo(8, 5.5)
        path.lineTo(19, 12)
        path.lineTo(8, 18.5)
        path.closeSubpath()
        p.drawPath(path)
    elif name == 'pause':
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(color))
        p.drawRoundedRect(QRectF(6.5, 5.5, 3.8, 13), 1.2, 1.2)
        p.drawRoundedRect(QRectF(13.7, 5.5, 3.8, 13), 1.2, 1.2)
    elif name == 'ink':
        p.drawPolyline(QPointF(15.5, 4.5), QPointF(19.5, 8.5), QPointF(8, 20), QPointF(4, 20), QPointF(4, 16), QPointF(15.5, 4.5))
    elif name == 'crescent':
        path = QPainterPath()
        path.moveTo(15.5, 3.8)
        path.arcTo(QRectF(4.2, 3.8, 15.6, 16.4), 62, 236)
        path.arcTo(QRectF(9.0, 5.2, 12.2, 13.6), 275, -180)
        path.closeSubpath()
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawPath(path)
        p.drawEllipse(QPointF(17.5, 7.2), 1.3, 1.3)
    elif name == 'bell':
        p.drawArc(QRectF(6.5, 4.0, 11.0, 11.5), 0, 180 * 16)
        p.drawLine(QPointF(6.5, 9.8), QPointF(5.0, 16.0))
        p.drawLine(QPointF(17.5, 9.8), QPointF(19.0, 16.0))
        p.drawLine(QPointF(4.2, 16.0), QPointF(19.8, 16.0))
        p.drawArc(QRectF(9.8, 16.0, 4.4, 3.4), 180 * 16, 180 * 16)
    elif name == 'clock':
        p.drawEllipse(QPointF(12, 12), 8.2, 8.2)
        p.drawLine(QPointF(12, 7.5), QPointF(12, 12.2))
        p.drawLine(QPointF(12, 12.2), QPointF(15.6, 14.0))
    elif name == 'sparkles':
        p.drawPolyline(QPointF(12, 3), QPointF(13.8, 9.2), QPointF(20, 11), QPointF(13.8, 12.8), QPointF(12, 19), QPointF(10.2, 12.8), QPointF(4, 11), QPointF(10.2, 9.2), QPointF(12, 3))
    elif name == 'arrow_up_right':
        p.drawLine(QPointF(7, 17), QPointF(17, 7))
        p.drawPolyline(QPointF(9, 7), QPointF(17, 7), QPointF(17, 15))
    elif name == 'check':
        p.drawPolyline(QPointF(5, 12.5), QPointF(10, 17.5), QPointF(19.5, 6.5))
    elif name == 'chevron_down':
        p.drawPolyline(QPointF(6, 9), QPointF(12, 15), QPointF(18, 9))
    elif name == 'chevron_up':
        p.drawPolyline(QPointF(6, 15), QPointF(12, 9), QPointF(18, 15))
    elif name == 'expand':
        p.drawPolyline(QPointF(15, 4), QPointF(20, 4), QPointF(20, 9))
        p.drawLine(QPointF(20, 4), QPointF(14, 10))
        p.drawPolyline(QPointF(9, 20), QPointF(4, 20), QPointF(4, 15))
        p.drawLine(QPointF(4, 20), QPointF(10, 14))
    elif name == 'refresh':
        p.drawArc(QRectF(4.5, 4.5, 15, 15), 35 * 16, 285 * 16)
        p.drawPolyline(QPointF(16.5, 3.5), QPointF(19.5, 7.2), QPointF(15.2, 8.2))
    elif name == 'plus':
        p.drawLine(QPointF(12, 5), QPointF(12, 19))
        p.drawLine(QPointF(5, 12), QPointF(19, 12))
    elif name == 'cards':
        p.drawRoundedRect(QRectF(4, 6.5, 13, 13), 2.5, 2.5)
        p.drawPolyline(QPointF(7.5, 6.5), QPointF(7.5, 4), QPointF(20, 4), QPointF(20, 16), QPointF(17, 16))
    elif name == 'flame':
        path = QPainterPath()
        path.moveTo(12, 3)
        path.cubicTo(16, 7.5, 18.5, 11.2, 17.5, 15.2)
        path.cubicTo(16.8, 18.4, 14.5, 20.5, 12, 20.5)
        path.cubicTo(9.2, 20.5, 6.8, 18.2, 6.5, 15.0)
        path.cubicTo(6.2, 11.8, 8.8, 8.8, 10.5, 6.5)
        path.closeSubpath()
        p.drawPath(path)
    p.end()
    return QIcon(pm)


class StudioShellSurface(QWidget):
    """Paints the subtle Calm Glass atmospheric background behind the workspace."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('homeContent')

    def paintEvent(self, event):
        pal = current_palette()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect())
        c0, c1, c2 = pal['bg_grad']
        bg = QLinearGradient(rect.topLeft(), rect.bottomRight())
        bg.setColorAt(0.0, QColor(c0))
        bg.setColorAt(0.55, QColor(c1))
        bg.setColorAt(1.0, QColor(c2))
        p.fillRect(rect, bg)

        tl = pal['glow_tl']
        g1 = QRadialGradient(QPointF(rect.width() * 0.14, rect.height() * 0.12), max(rect.width() * 0.45, 260.0))
        g1.setColorAt(0.0, QColor(*tl))
        g1.setColorAt(1.0, QColor(tl[0], tl[1], tl[2], 0))
        p.fillRect(rect, g1)

        br = pal['glow_br']
        g2 = QRadialGradient(QPointF(rect.width() * 0.86, rect.height() * 0.86), max(rect.width() * 0.46, 260.0))
        g2.setColorAt(0.0, QColor(*br))
        g2.setColorAt(1.0, QColor(br[0], br[1], br[2], 0))
        p.fillRect(rect, g2)


def role(widget, value):
    widget.setProperty('role', value)
    return widget


def label(text, kind='muted'):
    return role(QLabel(text), kind)


def button(text, slot, kind=None):
    result = QPushButton(text)
    result.setCursor(Qt.PointingHandCursor)
    result.setMinimumHeight(36)
    result.clicked.connect(slot)
    if kind:
        role(result, kind)
    return result


def apply_theme(window, theme_name=None):
    """Apply the active Calm Glass palette consistently across windows and dialogs."""
    pal = current_palette(theme_name)
    _sync_module_tokens(pal)
    qss = build_stylesheet(pal)
    if not window.objectName():
        window.setObjectName('annieSurface')
    palette = window.palette()
    for key, color in ((QPalette.Window, pal['bg']), (QPalette.Base, pal['input']),
                       (QPalette.Button, pal['raised']), (QPalette.Text, pal['text']),
                       (QPalette.WindowText, pal['text']), (QPalette.ButtonText, pal['text']),
                       (QPalette.Highlight, pal['selection']), (QPalette.HighlightedText, pal['text']),
                       (QPalette.PlaceholderText, pal['muted'])):
        palette.setColor(key, QColor(color))
    window.setPalette(palette)
    if window.styleSheet():
        window.setStyleSheet('')
    window.setStyleSheet(qss)
    for btn in window.findChildren(QPushButton):
        btn.setCursor(Qt.PointingHandCursor)
    window.update()


class Signature(QWidget):
    """A quiet orbital mark; state changes are explicit, with no idle animation."""
    def __init__(self):
        super().__init__()
        self.setFixedSize(106, 106)
        self._state = 'idle'
        self.setAccessibleName('Annie voice status')

    def set_state(self, state):
        self._state = state
        self.update()

    def paintEvent(self, event):
        pal = current_palette()
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.translate(53, 53)
        color = pal['warn'] if self._state == 'thinking' else pal['accent']
        for angle in (-35, 25, 85):
            painter.save()
            painter.rotate(angle)
            painter.setPen(QPen(QColor(color), 1.2))
            painter.drawEllipse(QRectF(-44, -19, 88, 38))
            painter.restore()
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(color))
        painter.drawEllipse(QRectF(-6, -6, 12, 12))


class LaunchCard(QPushButton):
    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.click()
        else:
            super().keyPressEvent(event)

    def __init__(self, number, title, subtitle, parent=None):
        super().__init__(parent)
        self.setAccessibleName(title)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(80)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        index = label(number, 'eyebrow')
        index.setFixedWidth(24)
        layout.addWidget(index)
        copy = QVBoxLayout()
        copy.setSpacing(4)
        copy.addWidget(label(title, 'section'))
        description = label(subtitle)
        description.setWordWrap(True)
        copy.addWidget(description)
        layout.addLayout(copy, 1)
        layout.addWidget(label('↗', 'section'))
        for child in self.findChildren(QLabel):
            child.setAttribute(Qt.WA_TransparentForMouseEvents)


def build_home(window):
    window.setWindowTitle('Annie · Your study space')
    window.resize(500, 820)
    central = QWidget()
    central.setObjectName('home')
    window.setCentralWidget(central)
    layout = QVBoxLayout(central)
    layout.setContentsMargins(20, 20, 20, 18)
    layout.setSpacing(16)
    header = QHBoxLayout()
    header.addWidget(label('annie /', 'title'))
    header.addStretch()
    window.clock_lbl = label(datetime.now().strftime('%H:%M'))
    header.addWidget(window.clock_lbl)
    window.pin_btn = button('Pin', window._toggle_pin)
    window.pin_btn.setToolTip('Keep Annie on top of other windows')
    header.addWidget(window.pin_btn)
    layout.addLayout(header)

    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    content = StudioShellSurface()
    body = QVBoxLayout(content)
    body.setContentsMargins(0, 0, 6, 0)
    body.setSpacing(10)
    hero = role(QFrame(), 'panel')
    hero_layout = QVBoxLayout(hero)
    hero_layout.setContentsMargins(20, 14, 20, 14)
    hero_layout.addWidget(label('YOUR STUDY COMPANION', 'eyebrow'))
    hero_row = QHBoxLayout()
    headline = label('Your day.\nIn focus.', 'hero')
    hero_row.addWidget(headline, 1)
    window.orb = Signature()
    hero_row.addWidget(window.orb)
    hero_layout.addLayout(hero_row)
    window.subtitle_lbl = label('Ask a question. Capture an idea.')
    window.subtitle_lbl.setWordWrap(True)
    hero_layout.addWidget(window.subtitle_lbl)
    window.status_badge = label('● Ready', 'eyebrow')
    window.status_lbl = window.status_badge
    hero_layout.addWidget(window.status_badge)
    body.addWidget(hero)

    body.addWidget(label('MAKE IT A PRODUCTIVE SESSION', 'eyebrow'))
    for attr, number, title, subtitle, slot in (
        ('card_meeting', '01', 'Lecture studio', 'Audio → notes → understanding', window._open_meeting),
        ('card_schedule', '02', 'Your week', 'Classes, plans, and what comes next', window._open_schedule),
        ('card_vision', '03', 'Visual thinking', 'Bring a slide or a formula into focus', window._open_camera),
    ):
        card = LaunchCard(number, title, subtitle)
        card.clicked.connect(slot)
        setattr(window, attr, card)
        body.addWidget(card)

    window.activity = QTextEdit()
    window.activity.setReadOnly(True)
    window.activity.setAccessibleName('Conversation')
    window.activity.document().setMaximumBlockCount(100)
    window.activity.setFixedHeight(120)
    window.activity.hide()
    body.addWidget(window.activity)

    body.addWidget(label('CAMPUS SHORTCUTS', 'eyebrow'))
    links = QGridLayout()
    from annie.utils.nu_links import open_moodle, open_registrar, open_my_nu, open_libcal
    for i, (title, slot) in enumerate((('Moodle ↗', open_moodle), ('Registrar ↗', open_registrar),
                                      ('My.NU ↗', open_my_nu), ('Library ↗', open_libcal))):
        links.addWidget(button(title, slot), i // 2, i % 2)
    body.addLayout(links)
    body.addStretch()
    scroll.setWidget(content)
    layout.addWidget(scroll, 1)

    dock = QGridLayout()
    window.workstation_btn = button('Open lecture studio  ↗', window._open_meeting, 'primary')
    dock.addWidget(window.workstation_btn, 0, 0, 1, 3)
    window.mute_btn = button('Mic on', window._toggle_mute)
    window.mute_btn.setToolTip('Mute or enable Annie’s microphone and voice')
    window.set_btn = button('Settings', window._open_settings)
    window.exit_btn = button('Quit', window.close)
    for col, widget in enumerate((window.mute_btn, window.set_btn, window.exit_btn)):
        dock.addWidget(widget, 1, col)
    layout.addLayout(dock)
    apply_theme(window)
    window._shortcuts = [QShortcut('Ctrl+M', window, activated=window._toggle_mute),
                         QShortcut('Ctrl+L', window, activated=window._open_meeting)]
