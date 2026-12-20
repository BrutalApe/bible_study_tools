"""
themes.py - the color themes: Light, Dark, and a high-contrast version of
each. The colors are the tkinter toolkit's (toolkit/themes.py), copied here
because that module needs tkinter, which Android doesn't have; a test checks
they stay the same.

    apply_theme(qapp, "Dark")     # recolors every window
    current()["muted"]            # a color from the active theme
"""

from PySide6.QtGui import QColor, QPalette

PALETTES = {
    "Light": {
        "dark": False,
        "bg": "#f3f3f3", "fg": "#1e1e1e",          # window background / text
        "field": "#ffffff", "field_fg": "#1e1e1e",   # text boxes, tables, lists
        "select": "#2f6db5", "select_fg": "#ffffff", # selected text / rows
        "button": "#e4e4e4", "button_active": "#d4d4d4",
        "border": "#b0b0b0",
        "heading": "#e4e4e4", "heading_fg": "#1e1e1e",  # table headings, tabs
        "muted": "#5f5f5f",       # secondary text (captions, notes)
        "alt_row": "#eef2f7",     # every other group of table rows
        "warning": "#8a5a00",     # attention text (brown/amber)
        "error": "#b3261e",       # error lines (red)
        "success": "#2e7d32",     # "it worked" lines (green)
        "accent": "#2f6db5",      # progress bars, focus
        "disabled": "#9a9a9a",
        "cursor": "#000000",
    },
    "Dark": {
        "dark": True,
        "bg": "#202124", "fg": "#e8eaed",
        "field": "#2b2d30", "field_fg": "#e8eaed",
        "select": "#3d6fb0", "select_fg": "#ffffff",
        "button": "#35373b", "button_active": "#45484d",
        "border": "#4a4d52",
        "heading": "#2f3136", "heading_fg": "#e8eaed",
        "muted": "#a0a4aa",
        "alt_row": "#26292d",
        "warning": "#e0a84a",
        "error": "#f28b82",
        "success": "#81c995",
        "accent": "#7aa7ff",
        "disabled": "#6b6f75",
        "cursor": "#ffffff",
    },
    "High contrast light": {
        "dark": False,
        "bg": "#ffffff", "fg": "#000000",
        "field": "#ffffff", "field_fg": "#000000",
        "select": "#000080", "select_fg": "#ffffff",
        "button": "#ffffff", "button_active": "#cfd8ff",
        "border": "#000000",
        "heading": "#000000", "heading_fg": "#ffffff",
        "muted": "#000000",
        "alt_row": "#e6e6e6",
        "warning": "#7a2e00",
        "error": "#a00000",
        "success": "#005a00",
        "accent": "#000080",
        "disabled": "#595959",
        "cursor": "#000000",
    },
    "High contrast dark": {
        "dark": True,
        "bg": "#000000", "fg": "#ffffff",
        "field": "#000000", "field_fg": "#ffffff",
        "select": "#ffff00", "select_fg": "#000000",
        "button": "#000000", "button_active": "#303030",
        "border": "#ffffff",
        "heading": "#000000", "heading_fg": "#ffff00",
        "muted": "#ffffff",
        "alt_row": "#1c1c1c",
        "warning": "#ffb000",
        "error": "#ff6e6e",
        "success": "#00ff66",
        "accent": "#00ffff",
        "disabled": "#a6a6a6",
        "cursor": "#ffffff",
    },
}
THEME_NAMES = list(PALETTES)
DEFAULT_THEME = "Light"

_current = {"name": DEFAULT_THEME}


def current():
    """The active theme's colors."""
    return PALETTES[_current["name"]]


def current_name():
    return _current["name"]


def palette(p):
    """A QPalette from a theme's colors."""
    pal = QPalette()
    roles = {
        QPalette.Window: p["bg"], QPalette.WindowText: p["fg"],
        QPalette.Base: p["field"], QPalette.AlternateBase: p["alt_row"],
        QPalette.Text: p["field_fg"], QPalette.PlaceholderText: p["muted"],
        QPalette.Button: p["button"], QPalette.ButtonText: p["fg"],
        QPalette.Highlight: p["select"], QPalette.HighlightedText: p["select_fg"],
        QPalette.ToolTipBase: p["field"], QPalette.ToolTipText: p["field_fg"],
        QPalette.Link: p["accent"], QPalette.BrightText: p["error"],
        QPalette.Light: p["button_active"], QPalette.Midlight: p["button"],
        QPalette.Mid: p["border"], QPalette.Dark: p["border"], QPalette.Shadow: p["border"],
    }
    for role, color in roles.items():
        pal.setColor(role, QColor(color))
    for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, role, QColor(p["disabled"]))
    return pal


def style_sheet(p):
    """The few things a palette doesn't reach: table headings, the muted
    and warning text styles, and tabs."""
    return f"""
        QHeaderView::section {{ background: {p["heading"]}; color: {p["heading_fg"]};
                                border: 1px solid {p["border"]}; padding: 3px 6px; }}
        QLabel[muted="true"] {{ color: {p["muted"]}; }}
        QLabel[warning="true"] {{ color: {p["warning"]}; }}
        QLabel[heading="true"] {{ font-weight: bold; }}
        QTabBar::tab:selected {{ background: {p["field"]}; }}
    """


def apply_theme(qapp, name):
    """Switch every window to a theme (an unknown name means the default)."""
    _current["name"] = name if name in PALETTES else DEFAULT_THEME
    p = current()
    qapp.setStyle("Fusion")       # the one style that takes every color on every system
    qapp.setPalette(palette(p))
    qapp.setStyleSheet(style_sheet(p))
    return p
