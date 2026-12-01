"""Neon rainbow design system for the SIMRES desktop interface."""
from __future__ import annotations

import os
from pathlib import Path

from PyQt6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PyQt6.QtWidgets import QApplication

# ── Color Tokens ───────────────────────────────────────────────────────────────
BG_CANVAS = "#090D1B"
BG_RAIL = "#101529"
BG_SURFACE = "#171D33"
BG_RAISED = "#202841"
BG_HOVER = "#293451"
BG_ACTIVE = "#303C5E"

BORDER_SUBTLE = "#354363"
BORDER_STRONG = "#60749E"
BORDER_FOCUS = "#5DEBFF"

TEXT_PRIMARY = "#F6FAFF"
TEXT_SECONDARY = "#C6D2EA"
TEXT_MUTED = "#94A6C5"
TEXT_DISABLED = "#64728F"

NEON_PINK = "#FF55D4"
NEON_CORAL = "#FF7770"
NEON_YELLOW = "#FFE86A"
NEON_LIME = "#A4FF73"
NEON_CYAN = "#5DEBFF"
NEON_VIOLET = "#B796FF"
RAINBOW_COLORS = (NEON_PINK, NEON_CORAL, NEON_YELLOW, NEON_LIME, NEON_CYAN, NEON_VIOLET)
RAINBOW_GRADIENT = (
    "qlineargradient(x1:0, y1:0, x2:1, y2:0, "
    f"stop:0 {NEON_PINK}, stop:0.2 {NEON_CORAL}, "
    f"stop:0.4 {NEON_YELLOW}, stop:0.6 {NEON_LIME}, "
    f"stop:0.8 {NEON_CYAN}, stop:1 {NEON_VIOLET})"
)
RAINBOW_SURFACE_GRADIENT = (
    "qlineargradient(x1:0, y1:0, x2:1, y2:0, "
    "stop:0 #2B193D, stop:0.2 #382532, "
    "stop:0.4 #343327, stop:0.6 #21392F, "
    "stop:0.8 #1D3547, stop:1 #2D2347)"
)
RAINBOW_CANVAS_GRADIENT = (
    "qlineargradient(x1:0, y1:0, x2:1, y2:1, "
    "stop:0 #271335, stop:0.2 #321a2b, "
    "stop:0.4 #303020, stop:0.6 #17352c, "
    "stop:0.8 #142e3c, stop:1 #261d40)"
)

ACCENT_PRIMARY = NEON_PINK
ACCENT_PRIMARY_HOVER = "#FF93E6"
ACCENT_PRIMARY_TEXT = "#240A23"

# Phase and status colors use separate parts of the rainbow.
COLOR_OIL = NEON_YELLOW
COLOR_WATER = NEON_CYAN
COLOR_GAS = NEON_PINK
COLOR_PRESSURE = NEON_VIOLET
COLOR_SUCCESS = NEON_LIME
COLOR_WARNING = NEON_YELLOW
COLOR_ERROR = NEON_CORAL
COLOR_INFO = NEON_CYAN


def pick_ui_font_family() -> str:
    """Select clean non-standard industrial sans installed on the system."""
    fams = set(QFontDatabase.families())
    for cand in ("Bahnschrift", "Albert Sans", "IBM Plex Sans", "Plus Jakarta Sans", "Roboto", "Segoe UI Variable"):
        if cand in fams:
            return cand
    return "sans-serif"


def pick_mono_font_family() -> str:
    """Select clean technical monospace installed on the system."""
    fams = set(QFontDatabase.families())
    for cand in ("Cascadia Mono", "Cascadia Code", "JetBrains Mono", "Consolas", "Courier New"):
        if cand in fams:
            return cand
    return "monospace"


UI_FONT = "Bahnschrift"
MONO_FONT = "Cascadia Mono"


def init_typography(app: QApplication) -> tuple[str, str]:
    """Detect installed fonts and configure application default font."""
    global UI_FONT, MONO_FONT
    if os.name == "nt":
        font_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        available = set(QFontDatabase.families())
        for family, filename in (("Bahnschrift", "bahnschrift.ttf"), ("Cascadia Mono", "CascadiaMono.ttf"), ("Impact", "impact.ttf")):
            if family not in available:
                font_path = font_dir / filename
                if font_path.is_file():
                    QFontDatabase.addApplicationFont(str(font_path))
    UI_FONT = pick_ui_font_family()
    MONO_FONT = pick_mono_font_family()
    base = QFont(UI_FONT, 10)
    base.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    app.setFont(base)
    return UI_FONT, MONO_FONT


def mono_font(size_pt: float = 9.5, bold: bool = False) -> QFont:
    f = QFont(MONO_FONT)
    f.setPointSizeF(size_pt)
    f.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return f


def ui_font(size_pt: float = 10.0, bold: bool = False) -> QFont:
    f = QFont(UI_FONT)
    f.setPointSizeF(size_pt)
    f.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Normal)
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return f


def build_palette() -> QPalette:
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(BG_CANVAS))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.Base, QColor(BG_RAISED))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(BG_SURFACE))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(BG_RAISED))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.Text, QColor(TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.Button, QColor(BG_RAISED))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(TEXT_PRIMARY))
    pal.setColor(QPalette.ColorRole.BrightText, QColor("#FFFFFF"))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(ACCENT_PRIMARY))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(ACCENT_PRIMARY_TEXT))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(TEXT_MUTED))
    return pal


def build_stylesheet() -> str:
    return f"""
    QMainWindow, QWidget {{
        background: {RAINBOW_CANVAS_GRADIENT};
        color: {TEXT_PRIMARY};
        font-family: "{UI_FONT}", "Roboto", sans-serif;
        font-size: 10pt;
    }}

    /* ── Top Chrome Bar ── */
    #topBar {{
        background: {RAINBOW_SURFACE_GRADIENT};
        border-bottom: 1px solid {BORDER_SUBTLE};
    }}
    #rainbowStripe {{
        background: {RAINBOW_GRADIENT};
    }}
    #brandTitle {{
        color: {ACCENT_PRIMARY};
        font-size: 11pt;
        font-weight: 600;
        letter-spacing: 1.4px;
        background: transparent;
    }}
    #brandMeta {{
        color: {TEXT_MUTED};
        font-family: "{MONO_FONT}", monospace;
        font-size: 8.5pt;
        background: transparent;
    }}
    #adTicker {{
        background: {RAINBOW_SURFACE_GRADIENT};
        border-bottom: 1px solid {NEON_YELLOW};
    }}
    #adTickerBadge {{
        color: {BG_CANVAS};
        background: {NEON_YELLOW};
        border-radius: 3px;
        padding: 3px 7px;
        font-size: 7.5pt;
        font-weight: 700;
    }}
    #adTickerCopy {{
        color: {TEXT_PRIMARY};
        background: transparent;
        font-size: 8.5pt;
    }}
    QPushButton#adTickerButton {{
        color: {BG_CANVAS};
        background: {RAINBOW_GRADIENT};
        border: 1px solid {NEON_YELLOW};
        border-radius: 5px;
        padding: 3px 10px;
        font-family: "Impact";
        font-size: 9pt;
    }}

    /* ── Left Navigation Rail ── */
    #navRail {{
        background: {RAINBOW_CANVAS_GRADIENT};
        border-right: 1px solid {BORDER_STRONG};
    }}
    #railGroupLabel {{
        color: {TEXT_MUTED};
        font-family: "{MONO_FONT}", monospace;
        font-size: 7.5pt;
        font-weight: 600;
        letter-spacing: 1.2px;
        padding: 12px 12px 4px 14px;
        background: transparent;
    }}
    QPushButton#railItem {{
        background-color: transparent;
        color: {TEXT_SECONDARY};
        border: 1px solid transparent;
        border-radius: 8px;
        text-align: left;
        padding: 7px 10px;
        margin: 1px 8px;
        font-size: 9.5pt;
        font-weight: 500;
    }}
    QPushButton#railItem:hover {{
        background-color: {BG_HOVER};
        color: {NEON_CYAN};
    }}
    QPushButton#railItem:checked {{
        background-color: {BG_ACTIVE};
        color: {NEON_CYAN};
        border: 1px solid {NEON_CYAN};
        font-weight: 600;
    }}
    QPushButton#railToggle {{
        background-color: transparent;
        color: {TEXT_SECONDARY};
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 4px;
        padding: 4px 8px;
        font-family: "{MONO_FONT}", monospace;
        font-size: 8.5pt;
    }}
    QPushButton#railToggle:hover {{
        background-color: {BG_HOVER};
        color: {TEXT_PRIMARY};
        border-color: {BORDER_STRONG};
    }}

    /* ── Page Headers & Plain Panels ── */
    #pageHeader {{
        background: {RAINBOW_SURFACE_GRADIENT};
        border-bottom: 1px solid {BORDER_SUBTLE};
    }}
    #pageTitle {{
        color: {NEON_CYAN};
        font-size: 16pt;
        font-weight: 600;
        background: transparent;
    }}
    #pageSubtitle {{
        color: {TEXT_SECONDARY};
        font-size: 9.5pt;
        background: transparent;
    }}
    #sectionPanel {{
        background: {RAINBOW_SURFACE_GRADIENT};
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 10px;
    }}
    #sectionTitle {{
        color: {TEXT_PRIMARY};
        font-size: 10.5pt;
        font-weight: 600;
        background: transparent;
    }}
    #sectionSub {{
        color: {TEXT_MUTED};
        font-size: 8.5pt;
        background: transparent;
    }}
    #metricStrip {{
        background: {RAINBOW_SURFACE_GRADIENT};
        border: 1px solid {BORDER_STRONG};
        border-radius: 10px;
    }}
    #metricLabel {{
        color: {TEXT_MUTED};
        font-family: "{MONO_FONT}", monospace;
        font-size: 7.8pt;
        letter-spacing: 0.6px;
        background: transparent;
    }}
    #metricValue {{
        color: {NEON_LIME};
        font-family: "{MONO_FONT}", monospace;
        font-size: 13.5pt;
        font-weight: 600;
        background: transparent;
    }}
    #metricNote {{
        color: {TEXT_SECONDARY};
        font-size: 8.2pt;
        background: transparent;
    }}
    #vDivider {{
        background-color: {BORDER_SUBTLE};
        max-width: 1px;
        min-width: 1px;
    }}
    #hDivider {{
        background-color: {BORDER_SUBTLE};
        max-height: 1px;
        min-height: 1px;
    }}

    /* Buttons */
    QPushButton {{
        background-color: {BG_RAISED};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER_STRONG};
        border-radius: 7px;
        padding: 6px 14px;
        font-size: 9.2pt;
        font-weight: 500;
    }}
    QPushButton:hover {{
        background-color: {BG_HOVER};
        border-color: {NEON_CYAN};
    }}
    QPushButton:pressed {{
        background-color: {BG_ACTIVE};
    }}
    QPushButton:disabled {{
        background-color: {BG_SURFACE};
        color: {TEXT_DISABLED};
        border-color: {BORDER_SUBTLE};
    }}
    QPushButton[variant="primary"] {{
        background: {RAINBOW_GRADIENT};
        color: {ACCENT_PRIMARY_TEXT};
        border: 1px solid {NEON_PINK};
        font-weight: 600;
    }}
    QPushButton[variant="primary"]:hover {{
        background: {RAINBOW_GRADIENT};
        border-color: {NEON_CYAN};
    }}
    QPushButton[variant="primary"]:disabled {{
        background-color: {BG_ACTIVE};
        color: {TEXT_MUTED};
        border-color: {BORDER_SUBTLE};
    }}
    QPushButton[variant="danger"] {{
        background-color: transparent;
        color: {COLOR_ERROR};
        border: 1px solid {COLOR_ERROR};
    }}
    QPushButton[variant="danger"]:hover {{
        background-color: {BG_ACTIVE};
        border-color: {COLOR_ERROR};
    }}
    QPushButton[variant="ghost"] {{
        background-color: transparent;
        color: {TEXT_SECONDARY};
        border: 1px solid transparent;
        padding: 5px 10px;
    }}
    QPushButton[variant="ghost"]:hover {{
        background-color: {BG_HOVER};
        color: {TEXT_PRIMARY};
        border-color: {BORDER_SUBTLE};
    }}
    QPushButton[variant="segment"] {{
        background-color: {BG_RAISED};
        color: {TEXT_SECONDARY};
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 7px;
        padding: 5px 11px;
        font-size: 8.8pt;
    }}
    QPushButton[variant="segment"]:hover {{
        color: {TEXT_PRIMARY};
        border-color: {BORDER_STRONG};
    }}
    QPushButton[variant="segment"]:checked {{
        background-color: {NEON_VIOLET};
        color: {BG_CANVAS};
        border-color: {NEON_VIOLET};
        font-weight: 600;
    }}

    /* ── Inputs ── */
    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{
        background-color: {BG_CANVAS};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 7px;
        padding: 5px 8px;
        font-family: "{MONO_FONT}", monospace;
        font-size: 9.2pt;
        selection-background-color: {ACCENT_PRIMARY};
        selection-color: {ACCENT_PRIMARY_TEXT};
    }}
    QLineEdit:hover, QSpinBox:hover, QDoubleSpinBox:hover, QComboBox:hover {{
        border-color: {BORDER_STRONG};
    }}
    QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{
        border-color: {BORDER_FOCUS};
        background-color: {BG_RAIL};
    }}
    QSpinBox::up-button, QSpinBox::down-button,
    QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{
        width: 16px;
        background-color: {BG_RAISED};
        border-left: 1px solid {BORDER_SUBTLE};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 22px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {BG_RAISED};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER_STRONG};
        selection-background-color: {BG_ACTIVE};
        outline: none;
    }}

    QCheckBox {{
        color: {TEXT_PRIMARY};
        spacing: 7px;
        background: transparent;
    }}
    QCheckBox::indicator {{
        width: 15px;
        height: 15px;
        border: 1px solid {BORDER_STRONG};
        border-radius: 3px;
        background-color: {BG_CANVAS};
    }}
    QCheckBox::indicator:checked {{
        background-color: {ACCENT_PRIMARY};
        border-color: {ACCENT_PRIMARY};
    }}

    /* ── Tabs ── */
    QTabWidget::pane {{
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 8px;
        background: {RAINBOW_SURFACE_GRADIENT};
        top: -1px;
    }}
    QTabBar::tab {{
        background-color: transparent;
        color: {TEXT_SECONDARY};
        border: 1px solid transparent;
        border-bottom: 2px solid transparent;
        padding: 8px 16px;
        margin-right: 2px;
        font-size: 9.3pt;
        font-weight: 500;
    }}
    QTabBar::tab:hover {{
        color: {TEXT_PRIMARY};
        background-color: {BG_SURFACE};
    }}
    QTabBar::tab:selected {{
        color: {NEON_VIOLET};
        border-bottom: 2px solid {NEON_VIOLET};
        font-weight: 600;
    }}

    /* ── Tables ── */
    QTableWidget, QTableView {{
        background-color: {BG_CANVAS};
        alternate-background-color: {BG_SURFACE};
        color: {TEXT_PRIMARY};
        gridline-color: {BORDER_SUBTLE};
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 8px;
        font-family: "{MONO_FONT}", monospace;
        font-size: 8.8pt;
        selection-background-color: {BG_ACTIVE};
        selection-color: {TEXT_PRIMARY};
    }}
    QHeaderView::section {{
        background-color: {BG_RAISED};
        color: {TEXT_SECONDARY};
        border: none;
        border-right: 1px solid {BORDER_SUBTLE};
        border-bottom: 1px solid {BORDER_SUBTLE};
        padding: 6px 8px;
        font-family: "{MONO_FONT}", monospace;
        font-size: 8.2pt;
        font-weight: 600;
    }}
    QTableCornerButton::section {{
        background-color: {BG_RAISED};
        border: none;
        border-right: 1px solid {BORDER_SUBTLE};
        border-bottom: 1px solid {BORDER_SUBTLE};
    }}

    /* ── Sliders & Progress Bar ── */
    QSlider::groove:horizontal {{
        height: 4px;
        background: {BORDER_SUBTLE};
        border-radius: 2px;
    }}
    QSlider::sub-page:horizontal {{
        background: {NEON_CYAN};
        border-radius: 2px;
    }}
    QSlider::handle:horizontal {{
        background: {NEON_CYAN};
        border: 1px solid {BG_CANVAS};
        width: 14px;
        height: 14px;
        margin: -5px 0;
        border-radius: 7px;
    }}
    QProgressBar {{
        background-color: {BG_CANVAS};
        border: 1px solid {BORDER_SUBTLE};
        border-radius: 3px;
        text-align: center;
        color: {TEXT_PRIMARY};
        font-family: "{MONO_FONT}", monospace;
        font-size: 8.5pt;
        height: 18px;
    }}
    QProgressBar::chunk {{
        background: {RAINBOW_GRADIENT};
        border-radius: 2px;
    }}

    /* Scrollbars */
    QScrollArea {{
        border: none;
        background: transparent;
    }}
    QScrollBar:vertical {{
        background: {BG_CANVAS};
        width: 10px;
        margin: 0px;
    }}
    QScrollBar::handle:vertical {{
        background: {BORDER_STRONG};
        min-height: 28px;
        border-radius: 4px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {NEON_CYAN};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
        height: 0px;
    }}
    QScrollBar:horizontal {{
        background: {BG_CANVAS};
        height: 10px;
        margin: 0px;
    }}
    QScrollBar::handle:horizontal {{
        background: {BORDER_STRONG};
        min-width: 28px;
        border-radius: 4px;
        margin: 2px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background: {NEON_CYAN};
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
        width: 0px;
    }}

    /* ── Splitter, Menu, Status Bar ── */
    QSplitter::handle {{
        background-color: {BORDER_SUBTLE};
    }}
    QSplitter::handle:horizontal {{
        width: 1px;
    }}
    QSplitter::handle:vertical {{
        height: 1px;
    }}
    QStatusBar {{
        background: {RAINBOW_SURFACE_GRADIENT};
        color: {TEXT_SECONDARY};
        border-top: 1px solid {BORDER_SUBTLE};
        font-family: "{MONO_FONT}", monospace;
        font-size: 8.4pt;
    }}
    QMenuBar {{
        background-color: {BG_RAIL};
        color: {TEXT_SECONDARY};
        border-bottom: 1px solid {BORDER_SUBTLE};
    }}
    QMenuBar::item:selected {{
        background-color: {BG_HOVER};
        color: {TEXT_PRIMARY};
    }}
    QMenu {{
        background-color: {BG_RAISED};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER_STRONG};
    }}
    QMenu::item:selected {{
        background-color: {BG_ACTIVE};
    }}
    QToolTip {{
        background-color: {BG_RAISED};
        color: {TEXT_PRIMARY};
        border: 1px solid {BORDER_STRONG};
        padding: 4px 8px;
        font-family: "{MONO_FONT}", monospace;
        font-size: 8.5pt;
    }}
    """
