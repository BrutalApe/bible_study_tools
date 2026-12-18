"""
testing.py - drive a window from a test the way a person would, and find
things that look wrong in it.

    from toolkit import testing
    button = testing.find(root, "TButton", "Save")
    testing.click(button)
    testing.type_into(testing.entry_for(root, name_var), "Sam")
    self.assertEqual(testing.layout_problems(root), [])
    self.addCleanup(testing.close_window, root)

Clicks and key presses are real events sent to the widget, so they go
through the same bindings as a person's: a disabled button ignores them, a
field gets only what its validation allows. The window must be on screen
(not withdrawn) for that.
"""

import gc
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from toolkit.blocks import pixels, table_font

# Key names for characters that aren't their own name.
KEYSYMS = {"/": "slash", " ": "space", ".": "period", "-": "minus", "_": "underscore",
           ":": "colon", "\\": "backslash", "%": "percent", ",": "comma",
           "@": "at", "!": "exclam", "?": "question", "'": "apostrophe",
           '"': "quotedbl", "(": "parenleft", ")": "parenright", "\n": "Return"}

# Widgets whose text can be cut off.
TEXTY = {"TButton", "TLabel", "TCheckbutton", "TMenubutton", "TRadiobutton",
         "Button", "Label", "Checkbutton", "Radiobutton"}


# ---- a test's window: opening and closing -----------------------------------

def new_window():
    """A new main window (tk.Tk()) for a test. Use it instead of tk.Tk().

    It first clears away the windows of earlier tests. A closed window's
    Python objects can hold on to each other in a loop, and only Python's
    garbage collector frees those. That collector runs at any moment, on
    whichever thread happens to be running. If it runs on a background thread
    (a run_command reader, say) and frees a whole Tk, Tcl stops the program
    with "Tcl_AsyncDelete: async handler deleted by the wrong thread".
    Collecting here, on the window's thread, before anything new starts,
    leaves nothing for a background thread to free."""
    gc.collect()
    return tk.Tk()


def close_window(root):
    """Close a test's window, cancelling its waiting timers (`after`) first.

    Every window in one program shares Tk's event loop. A timer still waiting
    when its window closes (a clock that re-arms itself every second, say)
    would otherwise fire during the next test, after its command is gone,
    and Tk prints 'invalid command name "...tick"'. A window that is already
    closed is left alone.

    The timers are cancelled in Tk itself, not with root.after_cancel():
    that also deletes the Python callback, which belongs to whichever widget
    called after(), and that widget's destroy() then fails trying to delete
    it again, leaving the window half closed for the next test."""
    try:
        if not root.winfo_exists():
            return
    except tk.TclError:          # its Tk was already destroyed (app.quit(), say)
        return
    for pending in root.tk.splitlist(root.tk.call("after", "info")):
        root.tk.call("after", "cancel", pending)
    root.destroy()


# ---- finding widgets --------------------------------------------------------

def widgets(top, other_windows=True):
    """Every widget inside top, top included. other_windows=False leaves
    out the windows (Toplevels, menus) that belong to it but are separate
    on screen."""
    stack = [top]
    while stack:
        w = stack.pop()
        yield w
        stack.extend(c for c in w.winfo_children()
                     if other_windows or c.winfo_class() not in ("Toplevel", "Menu"))


def text_of(widget):
    try:
        return str(widget.cget("text"))
    except tk.TclError:
        return ""


def find(top, widget_class, text, visible_only=True):
    """The one widget of this class ("TButton", "TLabel", ...) with this
    text. Raises LookupError if there's none or more than one."""
    found = [w for w in widgets(top) if w.winfo_class() == widget_class
             and text_of(w) == text and (w.winfo_ismapped() or not visible_only)]
    if len(found) != 1:
        raise LookupError(f"{len(found)} {widget_class} widgets say {text!r}")
    return found[0]


def entry_for(top, var):
    """The field (Entry, Combobox, Spinbox) that shows this variable."""
    found = [w for w in widgets(top)
             if w.winfo_class() in ("TEntry", "TCombobox", "TSpinbox", "Entry")
             and str(w.cget("textvariable")) == str(var)]
    if len(found) != 1:
        raise LookupError(f"{len(found)} fields show {var}")
    return found[0]


# ---- acting like a person ---------------------------------------------------

def click(widget, x=None, y=None):
    """Press and release the left mouse button on the widget (in its middle,
    or at x, y inside it)."""
    root = widget.winfo_toplevel()
    root.update()
    if not widget.winfo_ismapped():
        raise AssertionError(f"{widget} isn't on screen")
    x = widget.winfo_width() // 2 if x is None else x
    y = widget.winfo_height() // 2 if y is None else y
    widget.event_generate("<Enter>", x=x, y=y)
    widget.event_generate("<ButtonPress-1>", x=x, y=y)
    widget.event_generate("<ButtonRelease-1>", x=x, y=y)
    root.update()


def type_into(entry, text, clear=True):
    """Click into a field, empty it, then type text a key at a time.

    It empties the field with Ctrl+/ (select all) and Backspace: Ctrl+/ is
    Tk's select-all on every system, while Ctrl+A on Linux moves to the
    start of the line instead.
    """
    click(entry)
    entry.focus_force()
    entry.update()
    if clear:
        entry.event_generate("<Control-KeyPress>", keysym="slash")
        entry.event_generate("<KeyPress>", keysym="BackSpace")
    for ch in text:
        entry.event_generate("<KeyPress>", keysym=KEYSYMS.get(ch, ch))
    entry.update()


def select_tab(notebook, index):
    """Click a notebook's tab, found on screen like a person would."""
    notebook.update()
    for x in range(2, notebook.winfo_width(), 4):
        for y in (8, 12, 16):
            try:
                if notebook.index(f"@{x},{y}") == index:
                    click(notebook, x, y)
                    if notebook.index("current") != index:
                        raise AssertionError(f"clicking tab {index} didn't select it")
                    return
            except tk.TclError:
                pass
    raise AssertionError(f"tab {index} isn't on screen")


# ---- what looks wrong ------------------------------------------------------

def _rect(w):
    x, y = w.winfo_rootx(), w.winfo_rooty()
    return x, y, x + w.winfo_width(), y + w.winfo_height()


def _tabs_width(nb):
    """The width a notebook's row of tabs needs. Not its reqwidth: that also
    counts its pages, and a page that may shrink (a text area sized in
    characters) isn't cut off by being narrower; what's inside each page is
    checked on its own."""
    probe = ttk.Notebook(nb.master, style=nb.cget("style") or "TNotebook")
    try:
        for tab in nb.tabs():
            options = {k: nb.tab(tab, k) for k in ("text", "image", "compound", "padding", "underline")}
            probe.add(ttk.Frame(probe, width=1, height=1),
                      **{k: v for k, v in options.items() if v not in ("", None)})
        probe.update_idletasks()
        return probe.winfo_reqwidth()
    finally:
        probe.destroy()


def _in_scroll_area(w):
    """Inside a canvas (scroll_area()): it may be scrolled out of sight."""
    w = w.master
    while w is not None:
        if w.winfo_class() == "Canvas":
            return True
        w = w.master
    return False


def _tree_rows(tree, parent=""):
    for item in tree.get_children(parent):
        yield item
        yield from _tree_rows(tree, item)


def _rows_shown(tree):
    """How many whole rows a Treeview has room for, under its heading."""
    from tkinter import ttk
    style = ttk.Style(tree)
    row = int(float(style.lookup(tree.cget("style") or "Treeview", "rowheight") or 20))
    heading = row + 4 if "headings" in str(tree.cget("show")) else 0
    return max(0, (tree.winfo_height() - heading) // row)


def layout_problems(window, min_area=(100, 20)):
    """Everything that looks wrong in a window as it's shown now, as a list
    of sentences (empty if it all looks right):

      * text cut off: a label or button narrower or shorter than its text,
        or a notebook too narrow for its tabs
      * text that wraps at a fixed width much narrower than its room
      * an empty label taking up space
      * table columns wider than the table with no way to scroll to them,
        and cells whose text doesn't fit their column
      * widgets outside the window, or on top of each other
      * text areas and tables squeezed too small to use (min_area)

    Check every tab and a few window sizes: most problems only show at the
    smallest size.
    """
    window.update()
    found = []
    win = _rect(window)
    for w in widgets(window, other_windows=False):   # check those on their own
        # Only what's on screen: viewable, so the widget and everything it's
        # in are mapped. On Windows, widgets on a notebook page that isn't
        # showing still say they're mapped (winfo_ismapped) while the page
        # doesn't, and a page never shown is 1x1 px: its labels looked cut off.
        if w is window or not w.winfo_viewable():
            continue
        cls, text = w.winfo_class(), text_of(w)
        name = f"{cls} {text[:40]!r}" if text else f"{cls} {w}"
        if cls in TEXTY:
            try:
                wrap = pixels(w, w.cget("wraplength"))
            except (tk.TclError, ValueError):
                wrap = 0
            if w.winfo_width() + 1 < w.winfo_reqwidth():
                found.append(f"{name}: cut off ({w.winfo_width()} of "
                             f"{w.winfo_reqwidth()} px shown)")
            if w.winfo_height() + 1 < w.winfo_reqheight():
                found.append(f"{name}: cut off at the bottom")
            room = w.master.winfo_width()
            if wrap and room - wrap > 150:
                found.append(f"{name}: wraps at {wrap} px with {room} px of room")
            if cls == "TLabel" and not text.strip() and not str(w.cget("image")):
                found.append(f"{name}: an empty label takes up space")
        if cls == "TNotebook" and w.winfo_width() + 1 < _tabs_width(w):
            found.append(f"Notebook {w}: tabs cut off ({w.winfo_width()} of "
                         f"{_tabs_width(w)} px shown)")
        if cls == "Treeview":
            columns = list(w.cget("columns"))
            shown = ["#0"] + columns if "tree" in str(w.cget("show")) else columns
            need = sum(int(w.column(c, "width")) for c in shown)
            if need > w.winfo_width() + 1 and not str(w.cget("xscrollcommand")):
                found.append(f"Treeview {w}: columns need {need} px, {w.winfo_width()} "
                             "shown, no way to scroll to the rest")
            font = table_font(w)
            for item in _tree_rows(w):
                for column, value in zip(columns, w.item(item, "values")):
                    if font.measure(str(value)) + 8 > int(w.column(column, "width")):
                        found.append(f"Treeview {w}: {value!r} doesn't fit its column")
        if cls in ("Text", "Treeview") and (w.winfo_width() < min_area[0]
                                            or w.winfo_height() < min_area[1]):
            found.append(f"{cls} {w}: too small to use "
                         f"({w.winfo_width()}x{w.winfo_height()})")
        elif cls == "Treeview" and _rows_shown(w) < 2:
            # Its heading alone is about 20 px: a table squeezed to that
            # passes the size test above but shows no rows at all.
            found.append(f"Treeview {w}: too small to use "
                         f"(room for {_rows_shown(w)} rows)")
        x0, y0, x1, y1 = _rect(w)
        if not _in_scroll_area(w) and (x0 < win[0] - 1 or y0 < win[1] - 1
                                       or x1 > win[2] + 1 or y1 > win[3] + 1):
            found.append(f"{name}: outside the window")
        # What w lays out (pack or grid), not w's children: a widget can be
        # shown inside a container that isn't its parent (pack -in, as the
        # docked panels are), and is no one else's neighbour where it was made.
        kids = [k for k in w.pack_slaves() + w.grid_slaves()
                if k.winfo_class() != "Toplevel" and k.winfo_ismapped()]
        for i, a in enumerate(kids):
            ax0, ay0, ax1, ay1 = _rect(a)
            for b in kids[i + 1:]:
                bx0, by0, bx1, by1 = _rect(b)
                if ax0 < bx1 - 1 and bx0 < ax1 - 1 and ay0 < by1 - 1 and by0 < ay1 - 1:
                    found.append(f"{a.winfo_class()} and {b.winfo_class()} overlap in {w}")
    return found


def font_family(widget):
    """The font family a widget really draws with (after any fallback)."""
    return tkfont.Font(font=widget.cget("font")).actual("family")
