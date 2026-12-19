"""
blocks.py - small building blocks for tkinter screens (any program).

Every function that makes widgets follows the same rules, so they are easy to
combine:

  * The first argument is the parent (usually `self` inside a ToolPanel).
  * The block packs itself into the parent, top to bottom, unless you pass
    pack=False (then you place it yourself with .pack() or .grid()).
  * It returns the thing you will actually use: a variable to read, or the
    main widget.

To see every block working, with the code for each, run the demo from
the demo_gui folder:
    py -m toolkit.demo
"""

import queue
import re
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from toolkit.themes import code_font, current, ui_font

PAD = 4  # standard gap between blocks, in pixels


def pixels(widget, distance) -> int:
    """A Tk screen distance as whole pixels. cget() can return one with units ("10c" is
    10 cm, a canvas's default width; Tk 9, in Python 3.14 on Windows, returns it as set),
    so int() on it fails; winfo_pixels() understands all of Tk's units."""
    return widget.winfo_pixels(str(distance) or 0)


def _keep(widget, var):
    """Attach a variable to its widget. tkinter forgets a variable's value as
    soon as Python no longer holds it, so without this a block whose return
    value you ignored would show up empty."""
    widget._block_var = var
    return var


def _place(widget, pack, **pack_options):
    """Pack a block's outer frame unless the caller wants to place it."""
    if pack:
        options = {"side": "top", "fill": "x", "pady": PAD}
        options.update(pack_options)
        widget.pack(**options)
    return widget


# --------------------------------------------------------------------------
# Text and labels
# --------------------------------------------------------------------------

def heading(parent, text, pack=True):
    """A bold label used as a section title. Returns the Label."""
    label = ttk.Label(parent, text=text, font=ui_font(11, bold=True))
    return _place(label, pack)


def label(parent, text="", pack=True, wrap=0, style=None, hide_when_empty=False):
    """A plain label. Returns a StringVar: set it to change the text.

        msg = label(self, "Ready")
        msg.set("Done")

    wrap: 0 = one line; a number = wrap at that many pixels; "fit" = wrap at
    the label's own width, so the text always fits whatever the window size.
    A fixed number wider than the space cuts the text off on the right, and
    one much narrower leaves an odd narrow column: prefer "fit".

    style: e.g. "Muted.TLabel", "Warning.TLabel", "Error.TLabel".
    hide_when_empty=True: the label takes no space while its text is empty
    (an empty label still takes a line, which shows as a gap).
    """
    var = tk.StringVar(value=text)
    widget = ttk.Label(parent, textvariable=var, justify="left",
                       **({"style": style} if style else {}))
    if wrap == "fit":
        wrap_to_fit(widget)
    else:
        widget.configure(wraplength=wrap)
    _place(widget, pack)
    if hide_when_empty and pack:
        show_when(widget, var)
    return _keep(widget, var)


def wrap_to_fit(label_widget):
    """Make a ttk.Label wrap its text at its own width (see label(wrap="fit")).
    The label must stretch across its space: pack it with fill="x" (blocks
    do) or grid it with sticky="ew"."""
    # It asks for little width (width=10 characters): it takes whatever width
    # it's given and grows taller instead. Asking for its full width would
    # stop the window from ever getting narrower than the text is now.
    label_widget.configure(wraplength=300, width=10)   # until the first layout
    label_widget.bind("<Configure>",
                      # less a little for the label's own padding
                      lambda e: label_widget.configure(wraplength=max(60, e.width - 6)),
                      add="+")
    return label_widget


def status_bar(parent, text="Ready"):
    """A one-line message area along the bottom. Returns a StringVar.

    Create it before the main content, because it packs to the bottom.
    """
    var = tk.StringVar(value=text)
    bar = ttk.Label(parent, textvariable=var, relief="sunken", anchor="w",
                    padding=(6, 2))
    bar.pack(side="bottom", fill="x")
    return _keep(bar, var)


# --------------------------------------------------------------------------
# Inputs
# --------------------------------------------------------------------------

def labeled_entry(parent, text, value="", width=30, show=None, readonly=False,
                  pack=True):
    """A label with a one-line text box beside it. Returns a StringVar.

        name = labeled_entry(self, "Name:")
        print(name.get())

    readonly=True: the user can select and copy the text but not change it
    (your code still can, with var.set()).
    """
    frame = ttk.Frame(parent)
    ttk.Label(frame, text=text).pack(side="left", padx=(0, PAD))
    var = tk.StringVar(value=value)
    entry = ttk.Entry(frame, textvariable=var, width=width, show=show,
                      state="readonly" if readonly else "normal")
    entry.pack(side="left", fill="x", expand=True)
    _place(frame, pack)
    return _keep(frame, var)


def dropdown(parent, text, choices, value=None, width=20, on_change=None,
             pack=True):
    """A label with a pick-one list. Returns a StringVar.

    on_change(new_value) is called when the user picks something.
    """
    frame = ttk.Frame(parent)
    ttk.Label(frame, text=text).pack(side="left", padx=(0, PAD))
    if value is None or (choices and value not in choices):
        value = choices[0] if choices else ""     # e.g. a remembered choice that's gone
    var = tk.StringVar(value=value)
    box = ttk.Combobox(frame, textvariable=var, values=list(choices),
                       width=width, state="readonly")
    box.pack(side="left")
    protect_dropdowns(box)
    if on_change:
        box.bind("<<ComboboxSelected>>", lambda e: on_change(var.get()))
    _place(frame, pack)
    return _keep(frame, var)


def protect_dropdowns(widget):
    """Stop the mouse wheel from changing dropdowns (every Combobox in the
    program). Tk steps a dropdown through its choices when the wheel turns
    over it, so scrolling a page past one can silently change a setting.
    dropdown() calls this for you; call it once yourself if you make your own
    ttk.Combobox."""
    for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>", "<TouchpadScroll>"):
        try:
            widget.unbind_class("TCombobox", seq)
        except tk.TclError:
            pass   # an event name this Tk version doesn't know


def number_box(parent, text, from_=0, to=100, value=None, width=5, on_change=None,
               pack=True):
    """A label with a number box that has up/down arrows (a Spinbox).
    Returns an IntVar.

        seconds = number_box(self, "Every", 2, 60, value=5)

    on_change(number) is called when the arrows are used or Enter is pressed.
    Typing can leave something that isn't a number: read it with
    number_value(var, default) rather than var.get(), which raises then.
    """
    frame = ttk.Frame(parent)
    ttk.Label(frame, text=text).pack(side="left", padx=(0, PAD))
    var = tk.IntVar(value=from_ if value is None else value)
    box = ttk.Spinbox(frame, from_=from_, to=to, width=width, textvariable=var)
    box.pack(side="left")
    if on_change:
        box.configure(command=lambda: on_change(number_value(var, from_)))
        box.bind("<Return>", lambda e: on_change(number_value(var, from_)))
    _place(frame, pack, fill="none", anchor="w")
    return _keep(frame, var)


def number_value(var, default=0):
    """An IntVar's number, or default if the box holds something else."""
    try:
        return var.get()
    except (tk.TclError, ValueError):
        return default


def checkbox(parent, text, value=False, on_change=None, pack=True):
    """A tick box. Returns a BooleanVar (var.get() is True or False)."""
    var = tk.BooleanVar(value=value)
    box = ttk.Checkbutton(parent, text=text, variable=var,
                          command=(lambda: on_change(var.get())) if on_change else None)
    _place(box, pack, fill="none", anchor="w")
    return _keep(box, var)


def radio_buttons(parent, text, choices, value=None, on_change=None, pack=True):
    """A row of pick-one buttons. Returns a StringVar holding the choice."""
    frame = ttk.Frame(parent)
    ttk.Label(frame, text=text).pack(side="left", padx=(0, PAD))
    var = tk.StringVar(value=value if value is not None else choices[0])
    for choice in choices:
        ttk.Radiobutton(frame, text=choice, value=choice, variable=var,
                        command=(lambda: on_change(var.get())) if on_change else None
                        ).pack(side="left", padx=(0, PAD))
    _place(frame, pack)
    return _keep(frame, var)


def file_picker(parent, text, mode="open", filetypes=(("Text files", "*.txt"),
                                                     ("All files", "*.*")),
                on_pick=None, pack=True):
    """A label, a path box and a "Browse..." button. Returns a StringVar
    holding the chosen path. mode is "open", "save" or "folder".

    on_pick(path) is called after the user chooses a file.
    """
    frame = ttk.Frame(parent)
    ttk.Label(frame, text=text).pack(side="left", padx=(0, PAD))
    var = tk.StringVar()
    ttk.Entry(frame, textvariable=var).pack(side="left", fill="x", expand=True)

    def browse():
        if mode == "save":
            path = filedialog.asksaveasfilename(filetypes=filetypes,
                                                defaultextension=".txt")
        elif mode == "folder":
            path = filedialog.askdirectory()
        else:
            path = filedialog.askopenfilename(filetypes=filetypes)
        if path:
            var.set(path)
            if on_pick:
                on_pick(path)

    ttk.Button(frame, text="Browse...", command=browse).pack(side="left",
                                                             padx=(PAD, 0))
    _place(frame, pack)
    return _keep(frame, var)


# --------------------------------------------------------------------------
# Buttons
# --------------------------------------------------------------------------

def button_row(parent, buttons, pack=True):
    """A row of buttons from a list of (text, function) pairs.

    Returns a dict {text: Button}, so you can disable one later:
        btns = button_row(self, [("Run", self.run), ("Clear", self.clear)])
        btns["Run"].state(["disabled"])     # and ["!disabled"] to enable
    """
    frame = ttk.Frame(parent)
    made = {}
    for text, command in buttons:
        made[text] = ttk.Button(frame, text=text, command=command)
        made[text].pack(side="left", padx=(0, PAD))
    _place(frame, pack)
    return made


def menu_button(parent, text, items, pack=True):
    """A button that opens a small menu (it has a ▾ arrow). Returns the
    Menubutton. items are the same as popup_menu()'s:

        menu_button(self, "Browse...", [("File...", pick_file),
                                         ("Folder...", pick_folder)])

    Use it when one button would need a choice first, such as "a file or a
    folder", instead of two buttons side by side.
    """
    button = ttk.Menubutton(parent, text=text)
    button["menu"] = _build_menu(button, items)
    _place(button, pack, fill="none", anchor="w")
    return button


# --------------------------------------------------------------------------
# Big areas: text and tables
# --------------------------------------------------------------------------

class AutoScrollbar(ttk.Scrollbar):
    """A scroll bar that shows itself only when there's something to scroll
    to. It must be placed with grid() (it hides with grid_remove())."""

    def set(self, first, last):
        if float(first) <= 0.0 and float(last) >= 1.0:
            self.grid_remove()
        else:
            self.grid()
        super().set(first, last)

def text_area(parent, height=10, readonly=False, wrap="word", width=80, pack=True):
    """A multi-line text box with a scroll bar. Returns the Text widget.

    Use get_text(widget) and set_text(widget, "...") to read and replace it.
    By default it takes up all the remaining space in the parent.

    wrap="none" keeps long lines whole (for code, logs, columns); a
    horizontal scroll bar then appears whenever a line is too long to see.
    width is the width it asks for, in characters: ask for less (say 30) when
    it shares a row with something that needs the room more.
    """
    frame = ttk.Frame(parent)
    text = tk.Text(frame, height=height, width=width, wrap=wrap, undo=True,
                   font=code_font(10))
    scroll = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
    text.configure(yscrollcommand=scroll.set)
    text.grid(row=0, column=0, sticky="nsew")
    scroll.grid(row=0, column=1, sticky="ns")
    if wrap == "none":
        across = AutoScrollbar(frame, orient="horizontal", command=text.xview)
        text.configure(xscrollcommand=across.set)
        across.grid(row=1, column=0, sticky="ew")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    if readonly:
        text.configure(state="disabled")
    _place(frame, pack, fill="both", expand=True)
    return text


def get_text(text_widget):
    """Everything in a Text widget, without the extra newline Tk adds."""
    return text_widget.get("1.0", "end-1c")


def set_text(text_widget, value):
    """Replace everything in a Text widget (works on read-only ones too)."""
    old_state = text_widget.cget("state")
    text_widget.configure(state="normal")
    text_widget.delete("1.0", "end")
    text_widget.insert("1.0", value)
    text_widget.configure(state=old_state)


def highlight_line(text_widget, line):
    """Mark one line of a Text widget (1 = the first) with the theme's
    selection color and scroll it into view, as an editor shows the line
    being run; None takes the mark away. Only one line is marked at a time."""
    colors = current()
    text_widget.tag_configure("current_line", background=colors["select"],
                              foreground=colors["select_fg"])
    text_widget.tag_remove("current_line", "1.0", "end")
    if line is not None:
        text_widget.tag_add("current_line", f"{line}.0", f"{line}.0 lineend+1c")
        text_widget.see(f"{line}.0")


def table(parent, columns, height=10, on_select=None, on_double_click=None,
          pack=True):
    """A table with headings and a scroll bar. Returns the Treeview.

    columns is a list of (heading, width) pairs:
        tbl = table(self, [("Item", 150), ("Qty", 60)])
        set_rows(tbl, [("Apples", 3), ("Bread", 1)])

    on_select(row_values) / on_double_click(row_values) get the clicked row
    as a tuple of strings.

    Columns widen to fill a wide table, but never shrink below their width:
    squeezed, the table scrolls sideways instead of cutting their text off.
    """
    frame = ttk.Frame(parent)
    ids = [f"c{i}" for i in range(len(columns))]
    tree = ttk.Treeview(frame, columns=ids, show="headings", height=height)
    for cid, (title, width) in zip(ids, columns):
        tree.heading(cid, text=title)
        tree.column(cid, width=width, minwidth=width, anchor="w")
    _scroll_bars(frame, tree)

    def current_row():
        sel = tree.selection()
        return tree.item(sel[0], "values") if sel else None

    if on_select:
        tree.bind("<<TreeviewSelect>>",
                  lambda e: current_row() and on_select(current_row()))
    if on_double_click:
        tree.bind("<Double-1>",
                  lambda e: current_row() and on_double_click(current_row()))
    _place(frame, pack, fill="both", expand=True)
    return tree


def _scroll_bars(frame, tree):
    """A table's scroll bars: up/down always, across only when the columns
    are wider than the table (otherwise the last columns are out of sight
    with no way to reach them)."""
    down = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    across = AutoScrollbar(frame, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=down.set, xscrollcommand=across.set)
    tree.grid(row=0, column=0, sticky="nsew")
    down.grid(row=0, column=1, sticky="ns")
    across.grid(row=1, column=0, sticky="ew")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)


def set_rows(tree, rows):
    """Replace all rows in a table made with table()."""
    tree.delete(*tree.get_children())
    for row in rows:
        tree.insert("", "end", values=list(row))


def table_font(tree):
    """The font a table's rows are drawn in (from its style)."""
    from tkinter import font as tkfont
    spec = str(ttk.Style(tree).lookup(tree.cget("style") or "Treeview", "font")
               or "TkDefaultFont")
    # A theme can give a named font ("TkDefaultFont") or a description
    # ("{Segoe UI} 9"); nametofont only accepts the first.
    return tkfont.nametofont(spec) if spec in tkfont.names(tree) else tkfont.Font(font=spec)


def fit_columns(tree, samples):
    """Make columns as wide as their longest expected text, measured in the
    table's own font, so nothing in them is cut off. samples is one text per
    column, in order (None leaves that column alone):

        fit_columns(tbl, [None, "1023.9 MB", "2026-12-31 23:59:59"])

    Measuring beats a fixed number of pixels: fonts differ between Windows
    and Linux, and between themes. Columns sized this way also stop
    stretching, so extra width goes to the others, and never shrink below
    that width (squeezed, the table scrolls sideways instead).
    """
    font = table_font(tree)
    columns = list(tree.cget("columns"))
    if str(tree.cget("show")).find("tree") >= 0:
        columns = ["#0"] + columns
    for column, sample in zip(columns, samples):
        if sample is not None:
            width = font.measure(sample) + 16
            tree.column(column, width=width, minwidth=width, stretch=False)


def tree_view(parent, columns=(), first="Name", height=10, on_select=None,
              on_double_click=None, pack=True):
    """A table whose rows can contain other rows: folders you open and close.
    Returns the Treeview. columns is a list of (heading, width) for the
    columns after the first (whose heading is `first`).

        tree = tree_view(self, [("Size", 80)])
        set_tree(tree, {"docs": ("",), "docs/a.txt": ("2 KB",)})

    on_select(path) / on_double_click(path) get the clicked row's path.
    """
    frame = ttk.Frame(parent)
    ids = [f"c{i}" for i in range(len(columns))]
    tree = ttk.Treeview(frame, columns=ids, show="tree headings", height=height)
    tree.heading("#0", text=first)
    tree.column("#0", width=180, minwidth=80, stretch=True)
    for cid, (title, width) in zip(ids, columns):
        tree.heading(cid, text=title)
        tree.column(cid, width=width, anchor="w")
    _scroll_bars(frame, tree)

    def paint(*_args):                   # the "changed" highlight follows the theme
        tree.tag_configure("changed", foreground=current()["warning"])
    paint()
    tree.bind("<<ThemeChanged>>", paint, add="+")

    if on_select:
        tree.bind("<<TreeviewSelect>>",
                  lambda e: tree.selection() and on_select(tree.selection()[0]))
    if on_double_click:
        tree.bind("<Double-1>",
                  lambda e: tree.selection() and on_double_click(tree.selection()[0]))
    _place(frame, pack, fill="both", expand=True)
    return tree


def set_tree(tree, items, changed=()):
    """Bring a tree_view() up to date with items, a dict of
    {"folder/file": (column values...)}, changing only what differs.

    Rows are named by their path, "/" between levels; a row's parent must be
    in items too. Paths in `changed` are highlighted (the theme's warning
    color) until the next call.

    Why not clear it and fill it again? That resets the scroll position,
    closes every folder and loses the selection (firing a selection event
    each time). This adds, removes and edits only the rows that changed, so
    the list can be refreshed every few seconds while someone uses it.
    """
    order = sorted(items, key=lambda path: path.lower().split("/"))
    for row in sorted(_all_rows(tree), key=len, reverse=True):   # deepest first
        if row not in items and tree.exists(row):
            tree.delete(row)
    for index, path in enumerate(order):
        parent, _, name = path.rpartition("/")
        values = list(items[path])
        tags = ("changed",) if path in changed else ()
        if tree.exists(path):
            if tree.parent(path) != parent:
                tree.move(path, parent, "end")
            tree.item(path, text=name, values=values, tags=tags)
        else:
            tree.insert(parent, "end", iid=path, text=name, values=values, tags=tags)
    for parent in [""] + order:          # keep each level in name order
        children = list(tree.get_children(parent))
        wanted = sorted(children, key=lambda path: path.lower().split("/"))
        if children != wanted:
            for position, child in enumerate(wanted):
                tree.move(child, parent, position)


def _all_rows(tree, parent=""):
    rows = []
    for child in tree.get_children(parent):
        rows.append(child)
        rows.extend(_all_rows(tree, child))
    return rows


# --------------------------------------------------------------------------
# Lists you sort, put in order, and drag from
# --------------------------------------------------------------------------

def _natural_key(text):
    """Numbers as numbers ("9" before "10", "1,200" = 1200), text without
    case. Numbers sort before words."""
    try:
        return (0, float(str(text).replace(",", "")), "")
    except ValueError:
        return (1, 0.0, str(text).casefold())


def sortable_columns(tree, keys=None):
    """Click a column's heading to sort the rows by it; click it again to
    reverse. An arrow in the heading shows which column and which way.

        sortable_columns(tbl)                         # text and numbers
        sortable_columns(tbl, {1: size_key})          # column 1 needs its own

    keys maps a column's position to a function turning its text into
    something to sort by (for "2.0 KB" or a date format of your own).
    Rows inside other rows (a tree_view) are sorted within their parent.
    Returns sort(position, reverse=False), for sorting from code.
    """
    keys = keys or {}
    columns = list(tree.cget("columns"))
    titles = {c: tree.heading(c, "text") for c in columns}
    order = {"column": None, "reverse": False}

    def sort(position, reverse=False):
        column = columns[position]
        key = keys.get(position, _natural_key)

        def sort_level(parent):
            rows = list(tree.get_children(parent))
            rows.sort(key=lambda r: key(tree.set(r, column)), reverse=reverse)
            for index, row in enumerate(rows):
                tree.move(row, parent, index)
                sort_level(row)
        sort_level("")
        for c in columns:
            arrow = (" ▼" if reverse else " ▲") if c == column else ""
            tree.heading(c, text=titles[c] + arrow)
        order.update(column=column, reverse=reverse)

    def clicked(position):
        again = order["column"] == columns[position]
        sort(position, reverse=again and not order["reverse"])

    for position, column in enumerate(columns):
        tree.heading(column, command=lambda p=position: clicked(p))
    return sort


def move_selected(tree, step):
    """Move the selected rows up (step=-1) or down (step=1) among the rows
    beside them: for lists the user puts in their own order. Rows already
    at the top (or bottom) stay. Returns True if anything moved."""
    moved = False
    selected = [r for r in tree.selection()]
    by_parent = {}
    for row in selected:
        by_parent.setdefault(tree.parent(row), []).append(row)
    for parent, rows in by_parent.items():
        siblings = list(tree.get_children(parent))
        rows.sort(key=siblings.index, reverse=step > 0)   # the leading row moves first
        for row in rows:
            index = siblings.index(row)
            new = index + step
            if 0 <= new < len(siblings) and siblings[new] not in rows:
                siblings[index], siblings[new] = siblings[new], siblings[index]
                tree.move(row, parent, new)
                moved = True
    if selected:
        tree.see(selected[0])
    return moved


def drag_rows(tree, on_drop, distance=8):
    """Let the user drag the selected rows of a table or tree onto another
    widget in the same window (another list, a folder tree, a button).

        drag_rows(files, lambda rows, target, x, y: ...)

    on_drop(rows, target, x_root, y_root) runs when the button comes up
    somewhere else: rows are the selected row ids, target the widget under
    the pointer (None outside the window). For a list target, find the row
    under the pointer with target.identify_row(y_root - target.winfo_rooty()).

    Pressing on one of several selected rows keeps them all selected, so the
    drag carries all of them (Tk alone would select just that row at once);
    a click without a drag still selects only that row. Shift and Ctrl keep
    their usual meaning.
    """
    drag = {}

    def press(event):
        drag.clear()
        drag.update(x=event.x_root, y=event.y_root, active=False, keep=None)
        row, selection = tree.identify_row(event.y), tree.selection()
        if row and row in selection and len(selection) > 1 and not event.state & 0x000D:
            drag["keep"] = row
            tree.focus_set()
            tree.focus(row)
            return "break"
        return None

    def motion(event):
        if drag and not drag["active"] and \
                abs(event.x_root - drag["x"]) + abs(event.y_root - drag["y"]) > distance:
            drag["active"] = True
            tree.winfo_toplevel().configure(cursor="hand2")

    def release(event):
        if not drag:
            return
        state = dict(drag)
        drag.clear()
        if not state["active"]:
            if state["keep"]:
                tree.selection_set(state["keep"])   # a click: just that row
            return
        tree.winfo_toplevel().configure(cursor="")
        target = tree.winfo_containing(event.x_root, event.y_root)
        if target is not tree and tree.selection():
            on_drop(list(tree.selection()), target, event.x_root, event.y_root)

    tree.bind("<ButtonPress-1>", press, add="+")
    tree.bind("<B1-Motion>", motion, add="+")
    tree.bind("<ButtonRelease-1>", release, add="+")


_UNREAD = "\x01unread:"     # the hidden row that gives an unread folder its arrow


def folder_tree(parent, start, on_select=None, height=10, show_hidden=False, pack=True):
    """A tree of the folders under `start`, read one level at a time as the
    user opens them (so a big disk shows at once). Each row's id is the
    folder's full path. Returns the Treeview.

        tree = folder_tree(self, Path.home(), on_select=self.show_folder)

    on_select(path) gets the chosen folder. Folders that can't be read just
    show nothing inside; names with odd characters are shown with
    printable(). Hidden folders (".git") are left out unless show_hidden.
    """
    import os
    tree = tree_view(parent, first="Folder", height=height, pack=pack)

    def add_unread(path):
        tree.insert(path, "end", iid=_UNREAD + path, text="…")

    def fill(path):
        kids = tree.get_children(path)
        if not (len(kids) == 1 and kids[0].startswith(_UNREAD)):
            return                          # read already
        tree.delete(kids[0])
        try:
            with os.scandir(path) as entries:
                names = sorted((e.name for e in entries if _is_folder(e)
                                and (show_hidden or not e.name.startswith("."))),
                               key=str.casefold)
        except OSError:
            return
        for name in names:
            child = os.path.join(path, name)
            if not tree.exists(child):
                tree.insert(path, "end", iid=child, text=printable(name))
                add_unread(child)

    start = os.path.abspath(str(start))
    tree.insert("", "end", iid=start, text=printable(start), open=True)
    add_unread(start)
    fill(start)
    tree.bind("<<TreeviewOpen>>", lambda e: tree.focus() and fill(tree.focus()), add="+")
    if on_select:
        def selected(_event):
            sel = tree.selection()
            if sel and not sel[0].startswith(_UNREAD):
                on_select(sel[0])
        tree.bind("<<TreeviewSelect>>", selected, add="+")
    return tree


def _is_folder(entry):
    try:
        return entry.is_dir()
    except OSError:
        return False


def human_size(n):
    """A file size as short text: 2048 -> "2.0 KB". The next unit starts at
    1000, so it's never wider than "999.9 MB" and a Size column stays
    narrow."""
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1000 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return str(n)


def short_time(mtime, now=None):
    """A file's modified time, short like `ls -l`: "12-05 13:00" this year,
    "2024-12-05" before. "" for no time."""
    import time
    if not mtime:
        return ""
    t = time.localtime(mtime)
    this_year = time.localtime(time.time() if now is None else now).tm_year
    return time.strftime("%m-%d %H:%M" if t.tm_year == this_year else "%Y-%m-%d", t)


def size_key(text):
    """A sort key for human_size() text ("2.0 KB"), for sortable_columns."""
    number, _, unit = str(text).partition(" ")
    power = {"B": 0, "KB": 1, "MB": 2, "GB": 3, "TB": 4}.get(unit, 0)
    try:
        return float(number) * 1024 ** power
    except ValueError:
        return -1.0


# --------------------------------------------------------------------------
# Forms made from data
# --------------------------------------------------------------------------

class SettingsForm:
    """The fields settings_form() made. values() reads them back."""

    def __init__(self, original):
        self.original = original
        self.fields = {}         # key -> (kind, widget or variable)

    def values(self):
        """The values as typed, each the same type as it was (an int stays
        an int). Raises ValueError("key: what's wrong") for the first field
        that can't be read."""
        import json
        out = {}
        for key, (kind, holder) in self.fields.items():
            old = self.original[key]
            if kind == "bool":
                out[key] = bool(holder.get())
            elif kind == "number":
                text = holder.get().strip()
                try:
                    number = float(text)
                except ValueError:
                    raise ValueError(f"{key}: {text!r} isn't a number") from None
                if isinstance(old, int):
                    if not number.is_integer():
                        raise ValueError(f"{key}: a whole number, please")
                    number = int(number)
                out[key] = number
            elif kind == "text":
                text = holder.get()
                out[key] = None if old is None and text == "" else text
            else:
                try:
                    out[key] = json.loads(get_text(holder))
                except ValueError as e:
                    raise ValueError(f"{key}: not valid JSON ({e})") from None
        return out

    def changed(self):
        """Whether anything differs from what the form started with (False
        if a field can't be read yet)."""
        try:
            return self.values() != self.original
        except ValueError:
            return True


def settings_form(parent, values, notes=None, pack=True):
    """A form for a dict of settings, a field per key, chosen by the value's
    type: a tick box for True/False, a box for numbers and text, and a small
    JSON text area for lists and other dicts. Returns a SettingsForm:

        form = settings_form(self, {"retries": 3, "verbose": False})
        new = form.values()          # ValueError("retries: ...") if mistyped

    notes {key: "what it does"} puts a grey line under that field. For
    settings read from a JSON file, it makes a form with no code per setting.
    """
    import json
    frame = ttk.Frame(parent)
    frame.columnconfigure(1, weight=1)
    form = SettingsForm(dict(values))
    row = 0
    for key, value in values.items():
        kind = ("bool" if isinstance(value, bool) else
                "number" if isinstance(value, (int, float)) else
                "text" if isinstance(value, str) or value is None else "json")
        ttk.Label(frame, text=f"{key}:" if kind != "json" else f"{key} (JSON):").grid(
            row=row, column=0, sticky="nw", padx=(0, PAD), pady=2)
        if kind == "bool":
            holder = tk.BooleanVar(frame, value=value)
            ttk.Checkbutton(frame, variable=holder).grid(row=row, column=1, sticky="w", pady=2)
        elif kind == "json":
            holder = text_area(frame, height=3, wrap="none", width=40, pack=False)
            set_text(holder, json.dumps(value))
            holder.master.grid(row=row, column=1, sticky="ew", pady=2)
        else:
            holder = tk.StringVar(frame, value="" if value is None else str(value))
            ttk.Entry(frame, textvariable=holder, width=12 if kind == "number" else 30).grid(
                row=row, column=1, sticky="w" if kind == "number" else "ew", pady=2)
        form.fields[key] = (kind, holder)
        _keep(frame, form)              # the variables live as long as the form's frame
        row += 1
        if notes and key in notes:
            note = ttk.Label(frame, text=notes[key], style="Muted.TLabel", justify="left")
            note.grid(row=row, column=1, sticky="ew")
            wrap_to_fit(note)
            row += 1
    _place(frame, pack)
    return form


def progress_bar(parent, maximum=100, length=300, pack=True):
    """A bar that fills up to show how far something has got. Returns a
    DoubleVar: set it between 0 and maximum.

        done = progress_bar(self)
        done.set(40)            # 40 % full

    For "busy, but I can't say how far" use ttk.Progressbar(mode=
    "indeterminate") and .start() / .stop(), as the demo's Background tab does.
    """
    var = tk.DoubleVar(value=0)
    bar = ttk.Progressbar(parent, maximum=maximum, length=length, mode="determinate",
                          variable=var)
    _place(bar, pack, fill="none", anchor="w")
    return _keep(bar, var)


def _split(parent, orient, weights, pack):
    paned = ttk.PanedWindow(parent, orient=orient)
    frames = []
    for weight in weights:
        f = ttk.Frame(paned)
        paned.add(f, weight=weight)
        frames.append(f)
    _place(paned, pack, fill="both", expand=True)
    return frames


def side_by_side(parent, weights=(1, 1), pack=True):
    """Split an area into columns you can drag to resize. Returns a list of
    Frames, one per column, to put other blocks into:

        left, right = side_by_side(self)
        text_area(left); text_area(right)
    """
    return _split(parent, "horizontal", weights, pack)


def stacked(parent, weights=(1, 1), pack=True):
    """Split an area into rows you can drag to resize. Returns a list of
    Frames, one per row.

    Use this when you have more than one big area (text areas, tables) above
    each other: every row then shrinks in proportion when the window gets
    small. Packed one after another instead, the last one gets squeezed out
    first and can disappear completely.

        top, bottom = stacked(self, weights=(2, 1))
    """
    return _split(parent, "vertical", weights, pack)


def set_divider(frames, position):
    """Move the first divider of side_by_side() or stacked() to `position`
    pixels from the left (or top), for example so a table starts wide enough
    for all its columns:

        left, right = side_by_side(self)
        ...
        set_divider([left, right], 400)

    The user can still drag it. Call it after the window has been laid out
    (it waits for that itself).
    """
    paned = frames[0].master
    paned.update_idletasks()
    paned.sashpos(0, position)


def scroll_area(parent, pack=True):
    """An area that scrolls up and down when its contents are taller than
    the space for them. Returns the Frame to put blocks into.

        inside = scroll_area(self)
        for name in many_names:
            checkbox(inside, name)

    The scroll bar appears only when it's needed, and the mouse wheel scrolls
    the area while the pointer is over it. Without this, whatever doesn't fit
    in a short window is simply cut off (or squeezed until it's unusable).

    It asks for as much width as its contents need, and when there's more
    height than they need, they're stretched to fill it: so text areas and
    tables (which expand) still fill a big window.
    """
    outer = ttk.Frame(parent)
    canvas = tk.Canvas(outer, highlightthickness=0, borderwidth=0,
                       background=current()["bg"])
    bar = AutoScrollbar(outer, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=bar.set)
    canvas.grid(row=0, column=0, sticky="nsew")
    bar.grid(row=0, column=1, sticky="ns")
    outer.rowconfigure(0, weight=1)
    outer.columnconfigure(0, weight=1)
    inside = ttk.Frame(canvas)
    window = canvas.create_window(0, 0, window=inside, anchor="nw")

    # The canvas is a plain tk widget, so it's recolored here, not by themes.py.
    canvas.bind("<<ThemeChanged>>",
                lambda e: canvas.configure(background=current()["bg"]), add="+")
    def stretch_to():
        # Contents shorter than the area are stretched to fill it, so text
        # areas and tables in them grow with the window. Taller ones get no
        # set height (0): Tk then sizes the frame to what it asks for, and
        # follows it when that changes, with a <Configure> event each time.
        # (Set to their height instead, contents that grew later, such as
        # wrapped text reflowing in a narrower window, sent no event and
        # couldn't be scrolled to: hw_runner's settings form lost its last
        # rows.)
        area = canvas.winfo_height()
        return area if inside.winfo_reqheight() < area else 0

    def fit(_event=None):
        canvas.itemconfigure(window, width=canvas.winfo_width(), height=stretch_to())
        canvas.configure(scrollregion=canvas.bbox("all"))
        watch()
        settle()

    # Contents that grow while stretched to the area's height (a message
    # shown, a box ticked open) send no event of their own: pack just squeezes
    # or hides whatever is last, and it stayed hidden, out of reach of the
    # scroll bar (on Fedora, the demo's "Clear it" button). The widgets inside
    # do get <Configure> or <Unmap> when that happens, so every one of them
    # carries a tag that makes the area look again.
    tag = f"ScrollAreaContents{id(inside)}"
    canvas.bind_class(tag, "<Configure>", lambda e: settle(), add="+")
    canvas.bind_class(tag, "<Unmap>", lambda e: settle(), add="+")

    def watch():
        todo = list(inside.winfo_children())
        while todo:
            w = todo.pop()
            tags = w.bindtags()
            if tag not in tags:
                w.bindtags(tags + (tag,))
            todo.extend(w.winfo_children())

    # Short contents that grow taller than the area while stretched still
    # send no event, so look again for a few idle rounds after each change
    # (each level of frames inside passes a new size up one idle round later).
    pending = {"id": None}

    def settle(rounds=10):
        if pending["id"] is not None:
            canvas.after_cancel(pending["id"])
        pending["id"] = canvas.after_idle(check, rounds)

    def check(rounds):
        pending["id"] = None
        if not canvas.winfo_exists():
            return
        if pixels(canvas, canvas.itemcget(window, "height")) != stretch_to():
            fit()
        elif rounds > 1:
            pending["id"] = canvas.after_idle(check, rounds - 1)

    def forget(_event):
        # A pending check would fire after the canvas is gone ("invalid command name").
        if pending["id"] is not None:
            canvas.after_cancel(pending["id"])
            pending["id"] = None
        for seq in ("<Configure>", "<Unmap>"):    # class bindings outlive their widgets
            canvas.unbind_class(tag, seq)

    def contents_changed(_event):
        if pixels(canvas, canvas.cget("width")) != inside.winfo_reqwidth():
            canvas.configure(width=inside.winfo_reqwidth())
        fit()

    inside.bind("<Configure>", contents_changed)
    canvas.bind("<Configure>", fit)
    canvas.bind("<Destroy>", forget, add="+")

    def wheel(event):
        # Areas that scroll themselves (a text box, a table) keep the wheel.
        if event.widget.winfo_class() in ("Text", "Treeview", "Listbox"):
            return
        if bar.winfo_ismapped():          # nothing to scroll otherwise
            if event.num == 4 or getattr(event, "delta", 0) > 0:
                canvas.yview_scroll(-1, "units")
            else:
                canvas.yview_scroll(1, "units")

    # The wheel goes to the widget under the pointer, which is usually
    # something inside: so catch it everywhere while the pointer is here.
    def enter(_event):
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            canvas.bind_all(seq, wheel)

    def leave(_event):
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            canvas.unbind_all(seq)

    outer.bind("<Enter>", enter)
    outer.bind("<Leave>", leave)
    _place(outer, pack, fill="both", expand=True)
    return inside


def show_when(widget, var):
    """Show a packed widget only while var holds something (True, a
    non-empty text, a number other than 0), and hide it otherwise. It comes
    back in the same place.

        box = group(self, "Advanced")
        advanced = checkbox(self, "Show advanced settings")
        show_when(box, advanced)

    Pack the widget first, as usual. (label() does this for its own text
    with hide_when_empty=True.)
    """
    place = {}

    def remember():
        if widget.winfo_manager() == "pack":
            info = widget.pack_info()
            siblings = info["in"].pack_slaves()
            at = siblings.index(widget)
            place["info"] = {k: v for k, v in info.items() if k != "in"}
            place["in"] = info["in"]
            # Its neighbours, to come back between them. (Usually the one
            # before: when it's hidden straight away, the later ones don't
            # exist yet.)
            place["after"] = siblings[at - 1] if at > 0 else None
            place["before"] = siblings[at + 1] if at + 1 < len(siblings) else None

    def packed(other):
        return other is not None and other.winfo_exists() and other.winfo_manager() == "pack"

    def update(*_args):
        try:
            value = var.get()
        except (tk.TclError, ValueError):
            value = None
        if value:
            if widget.winfo_manager() != "pack" and "info" in place:
                options = dict(place["info"], **{"in": place["in"]})
                if packed(place["after"]):
                    options["after"] = place["after"]
                elif packed(place["before"]):
                    options["before"] = place["before"]
                elif place["in"].pack_slaves():
                    options["before"] = place["in"].pack_slaves()[0]
                widget.pack(**options)
        elif widget.winfo_manager() == "pack":
            remember()
            widget.pack_forget()

    remember()
    var.trace_add("write", update)
    update()


def fit_window(window, width, height, min_size=None):
    """Open a window at width x height, but never bigger than the screen,
    centred on it. Its smallest size is min_size (width, height), or by
    default the size its contents ask for, so nothing gets squeezed.

        fit_window(root, 1200, 800)

    A fixed root.geometry("1200x800") on a small laptop screen puts the
    bottom of the window (often the buttons) off the screen.
    """
    sw, sh = window.winfo_screenwidth(), window.winfo_screenheight()
    w, h = min(width, sw - 40), min(height, sh - 100)
    window.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 2 - 30)}")
    window.update_idletasks()
    if min_size is None:
        min_size = (window.winfo_reqwidth(), window.winfo_reqheight())
    window.minsize(min(min_size[0], w), min(min_size[1], h))


def window_geometry(saved, screen_w, screen_h):
    """A saved window geometry ("1200x800+40+30") made to fit this screen:
    no bigger than it, and moved so the window is on it. None if there's
    nothing usable saved (a smaller screen, or a second monitor that's gone,
    would otherwise open the window partly or wholly out of sight)."""
    m = re.fullmatch(r"(\d{2,5})x(\d{2,5})\+(-?\d{1,5})\+(-?\d{1,5})", saved) \
        if isinstance(saved, str) else None
    if not m:
        return None
    w, h, x, y = (int(n) for n in m.groups())
    w, h = min(w, screen_w), min(h, screen_h)
    x, y = min(max(x, 0), screen_w - w), min(max(y, 0), screen_h - h)
    return f"{w}x{h}+{x}+{y}"


def is_maximized(window):
    try:
        if window.tk.call("tk", "windowingsystem") in ("win32", "aqua"):
            return window.state() == "zoomed"
        return bool(int(window.attributes("-zoomed")))
    except (tk.TclError, ValueError):
        return False


def set_maximized(window, on=True):
    """Maximize a window: "zoomed" on Windows and macOS, -zoomed on Linux."""
    try:
        if window.tk.call("tk", "windowingsystem") in ("win32", "aqua"):
            window.state("zoomed" if on else "normal")
        else:
            window.attributes("-zoomed", on)
    except tk.TclError:
        pass   # a window manager that can't: the saved size is used instead


def window_state(window, saved=None):
    """Where a window is and whether it's maximized, to save with your
    settings when it closes; restore_window() puts it back. When it's
    maximized (or minimized), the last normal size in `saved` is kept, so
    un-maximizing next time goes back to it.

        settings["window"] = window_state(root, settings.get("window"))
    """
    maximized = is_maximized(window)
    geometry = saved.get("geometry") if isinstance(saved, dict) else None
    if not maximized and window.state() == "normal":
        geometry = window.geometry()
    return {"geometry": geometry, "maximized": maximized}


def restore_window(window, state):
    """Open a window as window_state() saved it, made to fit this screen
    (window_geometry). Returns False, changing nothing, if state is missing
    or unusable: keep the size you gave fit_window() then.

        fit_window(root, 1200, 800)                # the first time
        restore_window(root, settings.get("window"))
    """
    if not isinstance(state, dict):
        return False
    geometry = window_geometry(state.get("geometry"), window.winfo_screenwidth() - 40,
                               window.winfo_screenheight() - 100)
    if geometry is None:
        return False
    window.geometry(geometry)
    if state.get("maximized") is True:
        set_maximized(window, True)
    return True


def group(parent, title="", pack=True, **pack_options):
    """A box (with an optional title) to group related blocks. Returns the
    Frame to put blocks into."""
    frame = (ttk.LabelFrame(parent, text=title, padding=6) if title
             else ttk.Frame(parent))
    _place(frame, pack, **pack_options)
    return frame


# --------------------------------------------------------------------------
# Right-click menus
# --------------------------------------------------------------------------

def popup_menu(event, items):
    """Show a menu where the mouse is. Call it from a right-click handler.

    On Windows this waits until the menu closes, so update labels or the
    status bar *before* calling it.

    items is a list of:
        ("Label", function)          a normal item
        ("Label", None)              a greyed-out item (e.g. a title)
        ("Label", [more items])      a sub-menu
        None                         a separator line
    plus the optional third value described in menu_bar() ("shortcut",
    "choice", "check", "swatch").
    """
    menu = _build_menu(event.widget, items)
    try:
        menu.tk_popup(event.x_root, event.y_root)
    finally:
        menu.grab_release()


def _build_menu(widget, items):
    menu = tk.Menu(widget, tearoff=False)
    for item in items:
        if item is None:
            menu.add_separator()
            continue
        text, action, *extra = item
        options = extra[0] if extra else {}
        color = {}
        if "swatch" in options:            # the item drawn on a background color
            color = {"background": options["swatch"]}
            if "swatch_fg" in options:
                color["foreground"] = options["swatch_fg"]
        if isinstance(action, list):
            menu.add_cascade(label=text, menu=_build_menu(menu, action), **color)
        elif action is None:
            _add_title(menu, text, color)
        elif "choice" in options:          # one of a pick-one group
            var, value = options["choice"]
            menu.add_radiobutton(label=text, command=action, variable=var, value=value,
                                 **color)
        elif "check" in options:           # ticked while the BooleanVar is True
            # Tk ticks or unticks it before calling action.
            menu.add_checkbutton(label=text, command=action, variable=options["check"], **color)
        else:
            menu.add_command(label=text, command=action,
                             accelerator=options.get("shortcut", ""), **color)
    return menu


def _add_title(menu, text, color):
    """A greyed-out line that does nothing, such as a title.

    On Windows it isn't made state="disabled": Tk draws disabled menu text
    with a white copy one pixel down and to the right (the old Windows 95
    look), which looks blurry on a dark menu. So it's a normal line in the
    muted color that doesn't light up under the mouse. Its index goes in
    menu.title_lines so themes.py can recolor it when the theme changes."""
    if menu.tk.call("tk", "windowingsystem") != "win32":
        menu.add_command(label=text, state="disabled", **color)
        return
    background = color.get("background", menu.cget("background"))
    foreground = color.get("foreground", menu.cget("disabledforeground"))
    menu.add_command(label=text, background=background, activebackground=background,
                     foreground=foreground, activeforeground=foreground)
    if not color:   # a swatch keeps its own colors
        menu.title_lines = getattr(menu, "title_lines", []) + [menu.index("end")]


# --------------------------------------------------------------------------
# Menu bar
# --------------------------------------------------------------------------

def menu_bar(window, menus, before=None):
    """A menu bar along the top of a window, drawn with the color theme
    (Windows' own menu bar, window.configure(menu=...), stays light).

    menus is a list of (title, items); items are the same as popup_menu()'s,
    plus two extras given as a third value:
        ("Close", close, {"shortcut": "Ctrl+W"})    shows the shortcut text
        ("Dark", pick, {"choice": (var, "Dark")})   one of a pick-one group:
                                                    a check marks var's value
        ("Notes", toggle, {"check": notes_open})    a tick box: ticked while the
                                                    BooleanVar is True
        ("Red", pick, {"swatch": "#ffcdd2"})        drawn on that background
                                                    ("swatch_fg" sets its text color)

        menu_bar(root, [("File", [("Open...", open_file), None, ("Exit", root.destroy)]),
                        ("Help", [("About", show_about)])])

    It packs itself at the top of the window (before= another widget that is
    already packed, if it must go above it). Returns the bar's Frame.
    """
    bar = ttk.Frame(window, style="MenuBar.TFrame")
    for title, items in menus:
        button = ttk.Menubutton(bar, text=title, style="MenuBar.TMenubutton", width=0)
        button["menu"] = _build_menu(button, items)
        button.pack(side="left")
    line = ttk.Separator(window, orient="horizontal")   # a thin line under the bar
    options = {"side": "top", "fill": "x"}
    if before is not None:
        options["before"] = before
    bar.pack(**options)
    line.pack(after=bar, side="top", fill="x")
    return bar


def on_right_click(widget, func):
    """Call func(event) when the widget is right-clicked."""
    widget.bind("<Button-3>", func, add="+")


def table_row_at(tree, event):
    """For a right-click on a table: select the row under the mouse and
    return its values (or None if the click wasn't on a row)."""
    row = tree.identify_row(event.y)
    if not row:
        return None
    tree.selection_set(row)
    tree.focus(row)
    return tree.item(row, "values")


def edit_menu_items(text_widget):
    """Cut / Copy / Paste / Select all items for a text area's menu."""
    def send(event_name):
        return lambda: text_widget.event_generate(event_name)
    return [("Cut", send("<<Cut>>")), ("Copy", send("<<Copy>>")),
            ("Paste", send("<<Paste>>")), None,
            ("Select all", lambda: text_widget.tag_add("sel", "1.0", "end"))]


# --------------------------------------------------------------------------
# Pictures and bars
# --------------------------------------------------------------------------

def mix_colors(a, b, part):
    """A color part of the way from a to b ("#rrggbb"; part 0 = a, 1 = b).
    For a lighter or darker shade of a theme color that still follows the
    theme: mix_colors(current()["accent"], current()["bg"], 0.5)."""
    ca = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    cb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * part):02x}" for x, y in zip(ca, cb))


class ShareBar:
    """A bar split into colored parts, made by share_bar()."""
    HEIGHT = 14

    def __init__(self, parent, parts, legend):
        self.parts = parts
        self.values, self.total = {}, 0
        self.frame = ttk.Frame(parent)
        self.canvas = tk.Canvas(self.frame, height=self.HEIGHT, width=120,
                                highlightthickness=0, borderwidth=0)
        self.canvas.pack(fill="x")
        self.legend = None
        if legend:
            self.legend = tk.Canvas(self.frame, height=18, width=120,
                                    highlightthickness=0, borderwidth=0)
            self.legend.pack(fill="x", pady=(2, 0))
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.canvas.bind("<<ThemeChanged>>", lambda e: self.draw(), add="+")
        self.draw()

    def color(self, spec):
        colors = current()
        if isinstance(spec, tuple):          # ("accent", "bg", 0.5): a mix of two
            return mix_colors(colors[spec[0]], colors[spec[1]], spec[2])
        return colors.get(spec, spec)

    def set(self, values, total):
        """values {key: amount}; total = the whole bar. Parts are drawn in
        the order share_bar() was given; whatever's left is drawn as free
        space. Parts that don't fit are cut at the bar's end."""
        self.values, self.total = dict(values), total
        self.draw()

    def segments(self, width):
        """(key, x0, x1) for each part, in pixels."""
        if self.total <= 0:
            return []
        out, x = [], 0
        for key, _text, _color in self.parts:
            n = self.values.get(key, 0)
            w = min(round(width * min(n, self.total) / self.total) if n > 0 else 0, width - x)
            if w > 0:
                out.append((key, x, x + w))
                x += w
        return out

    def draw(self):
        c, colors = self.canvas, current()
        c.configure(background=colors["bg"])
        c.delete("all")
        w = max(1, c.winfo_width())
        c.create_rectangle(0, 0, w - 1, self.HEIGHT - 1, fill=colors["field"], width=0)
        fills = {key: self.color(spec) for key, _text, spec in self.parts}
        for key, x0, x1 in self.segments(w - 1):
            c.create_rectangle(x0, 0, x1, self.HEIGHT - 1, fill=fills[key], width=0)
        c.create_rectangle(0, 0, w - 1, self.HEIGHT - 1, outline=colors["border"])
        if self.legend is not None:
            g = self.legend
            g.configure(background=colors["bg"])
            g.delete("all")
            x = 0
            for key, text, _spec in self.parts:
                g.create_rectangle(x, 4, x + 10, 14, fill=fills[key], outline=colors["border"])
                t = g.create_text(x + 14, 9, text=text, anchor="w", fill=colors["muted"],
                                  font=ui_font(9))
                x = g.bbox(t)[2] + 12
            g.configure(width=x)            # asks for room for the whole legend


def share_bar(parent, parts, legend=True, pack=True):
    """A bar showing how a whole is shared: memory used by this program,
    by others, and free, say. Returns a ShareBar; bar.set(values, total).

        bar = share_bar(self, [("mine", "this program", "accent"),
                               ("others", "other programs", "border")])
        bar.set({"mine": 2.1, "others": 5.3}, total=16)

    Each part's color is a theme color's name, or (name, name, part) for a
    mix of two (mix_colors), so the bar follows the theme. legend=True
    draws what each color means underneath.
    """
    bar = ShareBar(parent, parts, legend)
    _place(bar.frame, pack)
    return bar


def fit_scale(width, height, max_width, max_height):
    """(zoom, subsample) for showing a picture in a space: the biggest it can
    be without being larger than the space or than itself. Tk scales
    pictures only by whole numbers, so this also offers 2/3, 2/5 ... as well
    as 1/2, 1/3 ... (shrunk by subsample, then doubled by zoom)."""
    import math
    if width <= 0 or height <= 0:
        return 1, 1
    fits = min(1.0, max(1, max_width) / width, max(1, max_height) / height)
    best = (1, max(1, math.ceil(1 / fits)))
    for sub in range(2, 2 * best[1] + 1):
        if 2 / sub <= fits and 2 / sub > best[0] / best[1]:
            best = (2, sub)
    return best


class ImageView:
    """A picture shrunk to fit its space, made by image_view()."""

    def __init__(self, parent, width, height):
        self.frame = ttk.Frame(parent, width=width, height=height)
        self.frame.pack_propagate(False)     # its size comes from the layout, not the picture
        self.label = ttk.Label(self.frame, anchor="center", justify="center")
        self.label.place(relx=0.5, rely=0.5, anchor="center")
        self.original = None                 # the picture as given
        self.photo = None                    # as shown (scaled)
        self.scale = (1, 1)
        self._fitted_to = None
        self.frame.bind("<Configure>", lambda e: self._refit(), add="+")

    def _space(self):
        """The room it has: its real size once it's on screen, before that
        the size it asked for."""
        w, h = self.frame.winfo_width(), self.frame.winfo_height()
        if w <= 1 or h <= 1:
            w, h = self.frame.winfo_reqwidth(), self.frame.winfo_reqheight()
        return w, h

    def show(self, picture):
        """Show a picture: a PNG or GIF file's path, or a tk.PhotoImage.
        Returns (zoom, subsample) as used. Raises tk.TclError for a file Tk
        can't read. It's fitted again whenever the area changes size."""
        if not isinstance(picture, tk.PhotoImage):
            picture = tk.PhotoImage(master=self.frame, file=str(picture))
        self.original = picture
        self._fitted_to = None
        return self._refit()

    def _refit(self):
        if self.original is None:
            return self.scale
        space = self._space()
        if space == self._fitted_to:
            return self.scale
        self._fitted_to = space
        picture = self.original
        zoom, sub = fit_scale(picture.width(), picture.height(), *space)
        if sub > 1:
            picture = picture.subsample(sub)     # shrunk first: zooming the small one is cheap
        if zoom > 1:
            picture = picture.zoom(zoom)
        self.photo = picture                     # Tk shows it only while Python holds it
        self.label.configure(image=picture, text="")
        self.scale = (zoom, sub)
        return zoom, sub

    def clear(self, message=""):
        """No picture; a line of text in its place instead."""
        self.original = self.photo = None
        self.label.configure(image="", text=message)


def image_view(parent, width=320, height=240, pack=True):
    """An area that shows a picture shrunk to fit it (never enlarged): a
    screenshot, a camera frame, a chart saved as PNG. Returns an ImageView:
    view.show("shot.png"), view.clear("No picture yet"). It asks for
    width x height and fills whatever room its place gives it."""
    view = ImageView(parent, width, height)
    _place(view.frame, pack, fill="both", expand=True)
    return view


# --------------------------------------------------------------------------
# Messages
# --------------------------------------------------------------------------

def show_info(message, title="Information"):
    messagebox.showinfo(title, message)


def show_error(message, title="Error"):
    messagebox.showerror(title, message)


def ask_yes_no(message, title="Please confirm"):
    """Returns True for Yes, False for No."""
    return messagebox.askyesno(title, message)


def ask_yes_no_cancel(message, title="Please confirm"):
    """Returns True for Yes, False for No, None for Cancel (or the X)."""
    return messagebox.askyesnocancel(title, message)


def ask_password(message, title="Password", parent=None):
    """Ask for a password, shown as *****. Returns it, or None if the user
    cancelled. Use it straight away and don't keep it."""
    return simpledialog.askstring(title, message, show="*", parent=parent)


def _dialog(parent, title):
    """A window for a question: over its parent, colored like the theme."""
    top = parent.winfo_toplevel()
    window = tk.Toplevel(top)
    window.title(title)
    window.transient(top)
    window.configure(background=current()["bg"])
    return window


def _place_over(window, parent):
    """Put a new window a little in from its parent's corner, all of it on
    the screen."""
    window.update_idletasks()
    top = parent.winfo_toplevel()
    x = max(0, min(top.winfo_rootx() + 60, window.winfo_screenwidth() - window.winfo_reqwidth()))
    y = max(0, min(top.winfo_rooty() + 60, window.winfo_screenheight() - window.winfo_reqheight()))
    window.geometry(f"+{x}+{y}")


def ask_choices(parent, message, choices, ticked=(), title="Choose"):
    """A window of tick boxes, one per choice, with OK and Cancel. Returns
    the keys ticked when OK was pressed, in the order given, or None for
    Cancel (Escape, the window's X). The rest of the program waits for it.

        picked = ask_choices(self, "Install these:", [("git", "Git"), ("vim", "Vim")],
                             ticked=["git"])

    choices are (key, text) pairs, or plain strings used as both. The boxes
    work on copies, so Cancel changes nothing.
    """
    choices = [(c, c) if isinstance(c, str) else c for c in choices]
    window = _dialog(parent, title)
    frame = ttk.Frame(window, padding=12)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=message, justify="left").pack(anchor="w", pady=(0, 6))
    boxes = {key: tk.BooleanVar(window, value=key in ticked) for key, _ in choices}
    for key, text in choices:
        ttk.Checkbutton(frame, text=text, variable=boxes[key]).pack(anchor="w", padx=(8, 0))
    answer = []

    def ok():
        answer.append([key for key, _ in choices if boxes[key].get()])
        window.destroy()
    row = ttk.Frame(frame)
    row.pack(anchor="e", pady=(10, 0))
    ttk.Button(row, text="OK", command=ok).pack(side="left")
    ttk.Button(row, text="Cancel", command=window.destroy).pack(side="left", padx=(6, 0))
    window.bind("<Return>", lambda e: ok())
    window.bind("<Escape>", lambda e: window.destroy())
    _place_over(window, parent)
    window.grab_set()            # the rest of the program waits for an answer
    window.wait_window()
    return answer[0] if answer else None


def text_window(parent, title, text, width=80, height=24):
    """Show text in a window of its own, read-only, with Copy and Close
    (a file's contents, a long report). Returns the Text widget, so it can
    be filled again later with set_text(). Use printable(text) for text
    from outside the program."""
    window = _dialog(parent, title)
    row = ttk.Frame(window, padding=(8, 0, 8, 8))
    row.pack(side="bottom", fill="x")    # first, so a small window keeps the buttons
    area = text_area(window, height=height, width=width, wrap="none", readonly=True)
    set_text(area, text)
    on_right_click(area, lambda e: popup_menu(e, edit_menu_items(area)))
    ttk.Button(row, text="Close", command=window.destroy).pack(side="right")
    ttk.Button(row, text="Copy all", command=lambda: copy_to_clipboard(
        area, get_text(area))).pack(side="right", padx=(0, 6))
    window.bind("<Escape>", lambda e: window.destroy())
    _place_over(window, parent)
    return area


# --------------------------------------------------------------------------
# Clipboard and text from outside
# --------------------------------------------------------------------------

def copy_to_clipboard(widget, text, clear_after_ms=None):
    """Put text on the clipboard. With clear_after_ms, take it off again
    after that long, unless something else has been copied since.

        copy_to_clipboard(self, password, clear_after_ms=45_000)

    Use the clearing for secrets: clipboard managers and phone sync keep
    whatever is on the clipboard.
    """
    widget.clipboard_clear()
    widget.clipboard_append(text)

    def clear_if_unchanged():
        try:
            if widget.clipboard_get() == text:
                widget.clipboard_clear()
        except tk.TclError:
            pass   # the clipboard is empty, or the widget is gone

    if clear_after_ms:
        widget.after(clear_after_ms, clear_if_unchanged)


def printable(text):
    """Text from outside the program (a file, a program's output) made safe
    to show: control characters become \\xNN (tabs and line breaks stay).

    A file can contain characters that move the cursor, change colors in a
    terminal or hide text. Shown as they are, they can make the screen lie
    about what the file holds.
    """
    return "".join(ch if ch in "\n\t" or ch.isprintable() else f"\\x{ord(ch):02x}"
                   for ch in text)


# --------------------------------------------------------------------------
# Timing and slow work
# --------------------------------------------------------------------------

def debounce(widget, delay_ms, func):
    """Return a function that runs func only after calls stop for delay_ms.

    Useful for "search as you type" without running on every key press:
        refresh_soon = debounce(self, 300, self.refresh)
        my_var.trace_add("write", lambda *a: refresh_soon())

    If the widget is destroyed (its tool closed) before func has run, func
    is dropped, so it never runs on widgets that are gone.
    """
    pending = [None]

    def run():
        pending[0] = None
        func()

    def call_later(*_args):
        if pending[0] is not None:
            widget.after_cancel(pending[0])
        pending[0] = widget.after(delay_ms, run)

    def cancel(event):
        if event.widget is widget and pending[0] is not None:
            widget.after_cancel(pending[0])
            pending[0] = None

    widget.bind("<Destroy>", cancel, add="+")
    return call_later


def run_in_background(widget, work, on_done, on_error=None):
    """Run work() in a background thread so the window doesn't freeze, then
    call on_done(result) back on the window's thread.

    work must NOT touch any widgets; on_done and on_error can.
    If work raises, on_error(exception) is called (default: an error box).
    """
    results = queue.Queue()

    def worker():
        try:
            results.put((True, work()))
        except Exception as exc:  # report any failure back to the window
            results.put((False, exc))

    def check():
        try:
            ok, value = results.get_nowait()
        except queue.Empty:
            if widget.winfo_exists():
                widget.after(100, check)
            return
        if not widget.winfo_exists():
            return
        if ok:
            on_done(value)
        elif on_error:
            on_error(value)
        else:
            show_error(str(value))

    threading.Thread(target=worker, daemon=True).start()
    widget.after(100, check)


class Repeater:
    """func run every few seconds; made by every()."""

    def __init__(self, widget, ms, func, only_when_shown):
        self.widget, self.ms, self.func = widget, ms, func
        self.only_when_shown = only_when_shown
        self._id = None
        self.skipped = False          # a turn was missed while hidden
        widget.bind("<Destroy>", lambda e: e.widget is widget and self.stop(), add="+")
        widget.bind("<Map>", lambda e: e.widget is widget and self._shown(), add="+")

    @property
    def running(self):
        return self._id is not None

    def shown(self):
        """On screen: not closed, not a tab behind another, not minimized."""
        try:
            return bool(self.widget.winfo_viewable()) and \
                self.widget.winfo_toplevel().state() != "iconic"
        except tk.TclError:
            return False

    def start(self, now=True):
        """Start (again). now=True runs func straight away, too."""
        self.stop()
        if now:
            self._tick()
        else:
            self._id = self.widget.after(self.ms, self._tick)

    def stop(self):
        if self._id is not None:
            try:
                self.widget.after_cancel(self._id)
            except tk.TclError:
                pass
            self._id = None

    def _tick(self):
        self._id = self.widget.after(self.ms, self._tick)   # first, so func may stop() it
        if self.only_when_shown and not self.shown():
            self.skipped = True
            return
        self.skipped = False
        self.func()

    def _shown(self):
        # Back on screen after missing a turn: catch up now, not up to ms later.
        if self.running and self.skipped:
            self.start(now=True)


def every(widget, ms, func, only_when_shown=True, start=True):
    """Run func every ms milliseconds, on the window's thread, until the
    widget is destroyed. Returns a Repeater: .stop(), .start(), .ms (change
    it to change the interval), .running.

        clock = every(self, 1000, self.update_clock)
        refresh = every(panel, 5000, self.refresh, start=False)  # an Auto-refresh box
        refresh.start()

    only_when_shown skips func while the widget isn't on screen (its panel
    closed or behind another tab, the window minimized), so a live view costs
    nothing while nobody sees it; it runs again as soon as it's shown. Slow
    work in func belongs in run_in_background, so the window doesn't stutter.
    """
    repeater = Repeater(widget, ms, func, only_when_shown)
    if start:
        repeater.start()
    return repeater


class WindowCaller:
    """Lets a background thread run something on the window's thread and
    wait for the answer; made by window_caller()."""

    def __init__(self, widget, poll_ms=50):
        self.widget = widget
        self.requests = queue.Queue()
        self.closed = False
        self.poll_ms = poll_ms
        widget.bind("<Destroy>", lambda e: e.widget is widget and self._close(), add="+")
        widget.after(poll_ms, self._poll)

    def call(self, func, *args):
        """From a background thread: run func(*args) on the window's thread
        and return what it returns (raising what it raises). If the window
        closes first, raises RuntimeError. Never call it on the window's own
        thread: it would wait for itself forever."""
        if threading.current_thread() is threading.main_thread():
            raise RuntimeError("call() is for background threads; on the window's "
                               "thread, call the function directly")
        done = threading.Event()
        box = {}
        if self.closed:
            raise RuntimeError("the window is closed")
        self.requests.put((func, args, box, done))
        while not done.wait(0.2):
            if self.closed:
                raise RuntimeError("the window was closed before it answered")
        if "error" in box:
            raise box["error"]
        return box.get("result")

    def _poll(self):
        try:
            while True:
                func, args, box, done = self.requests.get_nowait()
                try:
                    box["result"] = func(*args)
                except Exception as e:   # handed to the thread that asked
                    box["error"] = e
                done.set()
        except queue.Empty:
            pass
        if not self.closed:
            try:
                self.widget.after(self.poll_ms, self._poll)
            except tk.TclError:
                self._close()

    def _close(self):
        self.closed = True


def window_caller(widget):
    """Make this on the window's thread, then give it to a background
    thread that sometimes needs the window: to ask the user something and
    wait for the answer, say.

        caller = window_caller(self)
        def work():                                  # in a background thread
            if caller.call(ask_yes_no, "Overwrite the old copy?"):
                ...
        threading.Thread(target=work, daemon=True).start()

    The thread waits; the window keeps working and shows the question.
    """
    return WindowCaller(widget)


if __name__ == "__main__":
    try:
        from toolkit.demo import main   # the demo lives in demo_gui/toolkit/demo.py
    except ImportError:
        print("The demo is in the demo_gui folder: run  py -m toolkit.demo  there.")
    else:
        main()
