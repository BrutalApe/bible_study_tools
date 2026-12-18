"""
themes.py - color themes for tkinter programs: Light, Dark, and a
high-contrast version of each.

    from toolkit.themes import apply_theme, THEME_NAMES, current
    apply_theme(root, "Dark")          # recolors everything that's open
    current()["muted"]                 # a color from the active theme

Why it uses the "clam" ttk theme: the Windows themes ("vista") draw many
parts themselves and ignore colors you set (heading backgrounds, buttons,
scroll bars). "clam" lets every part be recolored.

Colors for your own widgets: never write a color like "#666666" into a tool.
Use a named style ("Muted.TLabel") or a palette color (current()["muted"]),
and update it in your tool's on_theme() so it changes with the theme.
"""

import ctypes
import sys
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

# Every theme has the same keys, so code can use any of them safely.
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
    """The active theme's colors (a dict, see PALETTES)."""
    return PALETTES[_current["name"]]


def current_name():
    return _current["name"]


def apply_theme(root, name):
    """Switch every widget in the program to a theme. Returns its palette."""
    p = PALETTES.get(name) or PALETTES[DEFAULT_THEME]
    _current["name"] = name if name in PALETTES else DEFAULT_THEME
    _style_ttk(root, p)
    _set_option_defaults(root, p)
    _recolor_tk_widgets(root, p)
    for window in [root] + _toplevels(root):
        style_window(window)
    return p


# --------------------------------------------------------------------------
# Fonts
# --------------------------------------------------------------------------



def ui_font(size=None, bold=False, underline=False):
    """The normal text font, optionally bigger, bold or underlined.

        ttk.Label(parent, text="Title", font=ui_font(11, bold=True))

    Why not font=("Segoe UI", 11, "bold")? A font named by family only exists
    on some systems (Segoe UI is Windows only). Elsewhere Tk quietly uses some
    other font. This uses Segoe UI where it exists and the system's own
    normal font (TkDefaultFont) everywhere else.
    """
    return _font("ui", ("Segoe UI",), "TkDefaultFont", size, bold, underline)


def code_font(size=10, bold=False):
    """A fixed-width font, for code, logs and anything in columns.

    Uses Consolas where it exists (Windows), else the system's fixed-width
    font (TkFixedFont). Never write font=("TkFixedFont", 10): Tk reads that
    as a font *family* called "TkFixedFont", finds none, and silently uses a
    proportional font instead.
    """
    return _font("code", ("Consolas",), "TkFixedFont", size, bold, False)


def _font(kind, families, fallback, size, bold, underline):
    # One set per main window, kept on the window: fonts belong to the Tk
    # that made them, and tests open and close several. (Not keyed by
    # id(root): a new window can get a closed one's id.)
    root = tk._default_root
    if root is None:
        raise RuntimeError("Make the window (tk.Tk()) before asking for a font.")
    _fonts = root.__dict__.setdefault("_toolkit_fonts", {})
    key = (kind, size, bold, underline)
    if key not in _fonts:
        available = set(tkfont.families())
        family = next((f for f in families if f in available), None)
        font = tkfont.nametofont(fallback).copy()   # a copy: changing it is safe
        if family:
            font.configure(family=family)
        if size:
            font.configure(size=size)
        font.configure(weight="bold" if bold else "normal", underline=underline)
        _fonts[key] = font
    return _fonts[key]


def style_window(window):
    """Color a window's background and (on Windows) its title bar. Called
    for you by apply_theme(); call it yourself for a new tk.Toplevel."""
    p = current()
    window.configure(background=p["bg"])
    _title_bar(window, p["dark"])


# --------------------------------------------------------------------------
# The details
# --------------------------------------------------------------------------

def _style_ttk(root, p):
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=p["bg"], foreground=p["fg"],
                fieldbackground=p["field"], bordercolor=p["border"],
                lightcolor=p["bg"], darkcolor=p["bg"], troughcolor=p["bg"],
                selectbackground=p["select"], selectforeground=p["select_fg"],
                insertcolor=p["cursor"], focuscolor=p["accent"],
                arrowcolor=p["fg"], indicatorcolor=p["field"])
    s.map(".", foreground=[("disabled", p["disabled"])])

    s.configure("TButton", background=p["button"], bordercolor=p["border"],
                lightcolor=p["button"], darkcolor=p["button"])
    s.map("TButton",
          background=[("disabled", p["bg"]), ("pressed", p["button_active"]),
                      ("active", p["button_active"])],
          foreground=[("disabled", p["disabled"])])

    for widget in ("TEntry", "TCombobox", "TSpinbox"):
        s.configure(widget, fieldbackground=p["field"], foreground=p["field_fg"],
                    background=p["button"], insertcolor=p["cursor"])
        s.map(widget, fieldbackground=[("readonly", p["field"]), ("disabled", p["bg"])],
              foreground=[("disabled", p["disabled"])],
              selectbackground=[("!focus", p["select"])],
              selectforeground=[("!focus", p["select_fg"])])

    for widget in ("TCheckbutton", "TRadiobutton"):
        s.configure(widget, indicatorbackground=p["field"],
                    indicatorforeground=p["fg"], upperbordercolor=p["border"],
                    lowerbordercolor=p["border"])
        s.map(widget, background=[("active", p["bg"])],
              indicatorbackground=[("pressed", p["button_active"]),
                                   ("selected", p["field"])])

    # Rows as tall as the font needs. clam's fixed 20 px cuts the text off
    # on a high-DPI screen, where fonts grow with the scaling but that
    # number doesn't. (Found in mcu_test_gui.)
    try:
        # Font(name=, exists=True) is nametofont(root=) for Python 3.9 too,
        # which has no root argument there.
        line = tkfont.Font(root=root, name="TkDefaultFont", exists=True).metrics("linespace")
    except (tk.TclError, RuntimeError):
        line = 14
    s.configure("Treeview", rowheight=max(20, line + 6))
    s.configure("Treeview", background=p["field"], fieldbackground=p["field"],
                foreground=p["field_fg"], bordercolor=p["border"])
    s.map("Treeview", background=[("selected", p["select"])],
          foreground=[("selected", p["select_fg"])])
    s.configure("Treeview.Heading", background=p["heading"],
                foreground=p["heading_fg"], bordercolor=p["border"],
                lightcolor=p["heading"], darkcolor=p["heading"])
    s.map("Treeview.Heading", background=[("active", p["button_active"])],
          foreground=[("active", p["fg"])])

    s.configure("TNotebook", background=p["bg"], bordercolor=p["border"])
    s.configure("TNotebook.Tab", background=p["button"], foreground=p["fg"],
                bordercolor=p["border"], lightcolor=p["button"])
    s.map("TNotebook.Tab", background=[("selected", p["bg"]), ("active", p["button_active"])],
          lightcolor=[("selected", p["bg"])])

    s.configure("TScrollbar", background=p["button"], troughcolor=p["bg"],
                bordercolor=p["border"], arrowcolor=p["fg"],
                lightcolor=p["button"], darkcolor=p["button"])
    s.map("TScrollbar", background=[("active", p["button_active"])])
    s.configure("TProgressbar", background=p["accent"], troughcolor=p["field"],
                bordercolor=p["border"], lightcolor=p["accent"], darkcolor=p["accent"])
    s.configure("TLabelframe", background=p["bg"], bordercolor=p["border"])
    s.configure("TLabelframe.Label", background=p["bg"], foreground=p["fg"])
    s.configure("TPanedwindow", background=p["border"])
    s.configure("Sash", sashthickness=6, gripcount=10)

    # The menu bar (toolkit.blocks.menu_bar): flat buttons without arrows.
    s.configure("MenuBar.TFrame", background=p["bg"])
    s.configure("TSeparator", background=p["border"])
    s.layout("MenuBar.TMenubutton", [("Menubutton.border", {"sticky": "nswe", "children": [
        ("Menubutton.padding", {"sticky": "nswe", "children": [
            ("Menubutton.label", {"sticky": "nswe"})]})]})])
    s.configure("MenuBar.TMenubutton", padding=(10, 3), relief="flat", borderwidth=0,
                background=p["bg"], foreground=p["fg"])
    s.map("MenuBar.TMenubutton",
          background=[("pressed", p["select"]), ("active", p["button_active"])],
          foreground=[("pressed", p["select_fg"]), ("active", p["fg"])])

    # Named styles any tool can use instead of writing colors itself.
    s.configure("Muted.TLabel", foreground=p["muted"])
    s.configure("Warning.TLabel", foreground=p["warning"])
    s.configure("Error.TLabel", foreground=p["error"])
    s.configure("Success.TLabel", foreground=p["success"])


def _set_option_defaults(root, p):
    """Colors for tk (not ttk) widgets created from now on."""
    for pattern, value in [
        ("*Text.background", p["field"]), ("*Text.foreground", p["field_fg"]),
        ("*Text.insertBackground", p["cursor"]),
        ("*Text.selectBackground", p["select"]), ("*Text.selectForeground", p["select_fg"]),
        ("*Text.inactiveSelectBackground", p["select"]),
        ("*Listbox.background", p["field"]), ("*Listbox.foreground", p["field_fg"]),
        ("*Listbox.selectBackground", p["select"]),
        ("*Listbox.selectForeground", p["select_fg"]),
        ("*Menu.background", p["field"]), ("*Menu.foreground", p["field_fg"]),
        ("*Menu.activeBackground", p["select"]),
        ("*Menu.activeForeground", p["select_fg"]),
        ("*Menu.disabledForeground", p["disabled"]),
        ("*Menu.selectColor", p["field_fg"]),            # the check mark
        ("*Toplevel.background", p["bg"]),
    ]:
        root.option_add(pattern, value)


def _recolor_tk_widgets(widget, p):
    """Recolor tk widgets that already exist (option defaults only reach
    new ones). The Combobox's drop-down list is a hidden Listbox."""
    try:
        if isinstance(widget, tk.Text):
            widget.configure(background=p["field"], foreground=p["field_fg"],
                             insertbackground=p["cursor"],
                             selectbackground=p["select"], selectforeground=p["select_fg"],
                             inactiveselectbackground=p["select"])
        elif isinstance(widget, tk.Listbox):
            widget.configure(background=p["field"], foreground=p["field_fg"],
                             selectbackground=p["select"], selectforeground=p["select_fg"])
        elif isinstance(widget, tk.Menu):
            widget.configure(background=p["field"], foreground=p["field_fg"],
                             activebackground=p["select"],
                             activeforeground=p["select_fg"],
                             disabledforeground=p["disabled"],
                             selectcolor=p["field_fg"])
            for index in getattr(widget, "title_lines", []):   # see blocks._add_title
                widget.entryconfigure(index, background=p["field"],
                                      activebackground=p["field"],
                                      foreground=p["disabled"],
                                      activeforeground=p["disabled"])
        elif isinstance(widget, ttk.Combobox):
            widget.tk.eval(f"{widget}.popdown.f.l configure -background {p['field']} "
                           f"-foreground {p['field_fg']} -selectbackground {p['select']} "
                           f"-selectforeground {p['select_fg']}")
    except tk.TclError:
        pass   # e.g. a Combobox whose list hasn't been created yet
    for child in widget.winfo_children():
        _recolor_tk_widgets(child, p)


def _toplevels(widget):
    found = []
    for child in widget.winfo_children():
        if isinstance(child, tk.Toplevel):
            found.append(child)
        found.extend(_toplevels(child))
    return found


def _title_bar(window, dark):
    """Ask Windows 10/11 for a dark or light title bar. Does nothing on older
    Windows or other systems."""
    if sys.platform != "win32":
        return
    try:
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        value = ctypes.c_int(1 if dark else 0)
        for attribute in (20, 19):   # DWMWA_USE_IMMERSIVE_DARK_MODE (new, old)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                break
        # Windows only repaints the title bar when the window is activated or
        # deactivated, so pretend to flip that (WM_NCACTIVATE) and flip back.
        user32 = ctypes.windll.user32
        active = user32.GetForegroundWindow() == hwnd
        user32.SendMessageW(hwnd, 0x0086, 0 if active else 1, 0)
        user32.SendMessageW(hwnd, 0x0086, 1 if active else 0, 0)
    except (AttributeError, OSError):
        pass
