"""
references.py - Bible references you can right-click, in the tkinter tools.
Finding references and gathering their actions is in bible_core/references.py;
this puts them on tkinter text boxes and tables.

Tools offer actions for a reference ("Open in Greek tool", "Add to notes")
with app.add_action(KIND, ...) in their register() method. Anything built
with this module shows every action on its right-click menu, so a new
action automatically appears everywhere references do.

    attach_reference_menu(text, app, owner=MyPanel)   # right-click in a text area
    refs = ReferenceList(parent, app, MyPanel, text)  # live list of references

Both also show highlighted verses (see shared/highlights.py) in their
highlight color, and update when a highlight changes.
"""

from bible_core import references as core
# The names tools have always found here
from bible_core.references import (KIND, Segment, make_reference,  # noqa: F401
                                   reference_menu_items)
from shared import highlights as hl
from toolkit.blocks import (debounce, edit_menu_items, get_text, on_right_click,
                            popup_menu, set_rows, table, table_row_at)


def references_at(text_widget, event):
    """The references under the mouse in a Text widget, or [] if none."""
    index = text_widget.index(f"@{event.x},{event.y}")
    line_no, col = (int(n) for n in index.split("."))
    return core.references_at(text_widget.get(f"{line_no}.0", f"{line_no}.end"), col)


def attach_reference_menu(text_widget, app, owner):
    """Right-clicking a reference in this Text shows the reference actions;
    right-clicking anywhere shows Cut / Copy / Paste as well. Highlighted
    references are shown in their highlight color."""
    def show(event):
        segs = references_at(text_widget, event)
        items = reference_menu_items(app, segs, owner) + [None] if segs else []
        popup_menu(event, items + edit_menu_items(text_widget))
    on_right_click(text_widget, show)
    color_references(text_widget, app)


# ---- highlight colors -------------------------------------------------------

def reference_color(app, segment):
    """The highlight color (0-9) of a reference: that of its first
    highlighted verse. None if none of its verses is highlighted."""
    return core.reference_color(hl.store(app), segment)


def _set_tag_colors(widget):
    """Give the tags hl0..hl9 the current theme's highlight colors."""
    for c in range(len(hl.COLORS)):
        widget.tag_configure(f"hl{c}", background=hl.color_value(c))
    if hasattr(widget, "tag_raise"):           # a Text: keep the selection on top
        widget.tag_raise("sel")


def color_references(text_widget, app):
    """Color the highlighted references in a Text, now and from now on: again
    after typing pauses, when a highlight changes, and when the theme changes."""
    def paint():
        for c in range(len(hl.COLORS)):
            text_widget.tag_remove(f"hl{c}", "1.0", "end")
        for n, start, end, color in core.span_colors(hl.store(app), get_text(text_widget)):
            text_widget.tag_add(f"hl{color}", f"{n}.{start}", f"{n}.{end}")

    paint_soon = debounce(text_widget, 400, paint)

    def modified(_event):
        text_widget.edit_modified(False)       # re-arm, so the next change fires too
        paint_soon()
    _set_tag_colors(text_widget)
    text_widget.bind("<<Modified>>", modified, add="+")
    text_widget.bind("<<ThemeChanged>>", lambda e: _set_tag_colors(text_widget), add="+")
    app.subscribe(hl.MESSAGE, paint)
    paint()


class ReferenceList:
    """A table that lists the references in a Text widget as you type.

    Double-click a row to jump to its line; right-click it for actions.
    on_change() (optional) is called after each refresh, i.e. when the text
    has changed and the typing has paused.
    """

    def __init__(self, parent, app, owner, text_widget, height=6, on_change=None):
        self.app, self.owner, self.text = app, owner, text_widget
        self.on_change = on_change
        self.segments = []      # one per table row, same order
        self.tree = table(parent, [("Reference", 220), ("Line", 50)], height=height,
                          on_double_click=self.go_to_line)
        on_right_click(self.tree, self.show_menu)
        _set_tag_colors(self.tree)
        self.tree.bind("<<ThemeChanged>>", lambda e: _set_tag_colors(self.tree), add="+")
        app.subscribe(hl.MESSAGE, self.color_rows)

        refresh_soon = debounce(text_widget, 400, self.refresh)

        def modified(_event):
            text_widget.edit_modified(False)   # re-arm, so the next change fires too
            refresh_soon()
        text_widget.bind("<<Modified>>", modified, add="+")

    def refresh(self):
        found = core.listed(get_text(self.text))
        self.segments = [seg for _label, _line, seg in found]
        set_rows(self.tree, [(label, line) for label, line, _seg in found])
        self.color_rows()
        if self.on_change:
            self.on_change()

    def color_rows(self):
        """Show each highlighted reference's row in its highlight color."""
        for item, seg in zip(self.tree.get_children(), self.segments):
            color = reference_color(self.app, seg)
            self.tree.item(item, tags=() if color is None else (f"hl{color}",))

    def go_to_line(self, row):
        line = row[1]
        text = self.text
        text.mark_set("insert", f"{line}.0")
        text.see(f"{line}.0")
        text.tag_remove("sel", "1.0", "end")
        text.tag_add("sel", f"{line}.0", f"{line}.end")
        text.focus_set()

    def show_menu(self, event):
        if table_row_at(self.tree, event) is None:
            return
        index = self.tree.index(self.tree.selection()[0])
        popup_menu(event, reference_menu_items(self.app, [self.segments[index]],
                                               self.owner))
