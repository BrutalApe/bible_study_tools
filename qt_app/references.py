"""
references.py - Bible references you can right-click, in the Qt tools.
Finding them and gathering their actions is bible_core/references.py.

    text = ReferenceText(app, owner=MyPanel)        # a text box that knows them
    refs = ReferenceList(app, MyPanel, text)        # a live list of them

Both show highlighted verses in their highlight color, and update when a
highlight changes.
"""

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextCursor, QTextFormat
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit

from bible_core import references as core
from bible_core.references import reference_menu_items
from qt_app import highlights as hl
from qt_app.widgets import (color_row, debounce, fill_menu, make_table, popup_menu,
                            set_rows)


class ReferenceText(QPlainTextEdit):
    """A plain text box: right-click a reference in it for every tool's
    actions (Cut / Copy / Paste as well), and highlighted references are
    shown in their highlight color."""

    def __init__(self, app, owner, read_only=False):
        super().__init__()
        self.app, self.owner = app, owner
        self.setReadOnly(read_only)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)
        self.paint_soon = debounce(self, 400, self.paint)
        self.textChanged.connect(self.paint_soon)
        app.subscribe(hl.MESSAGE, self.paint)

    def references_at(self, point):
        cursor = self.cursorForPosition(point)
        line = cursor.block().text()
        return core.references_at(line, cursor.positionInBlock())

    def _menu(self, point):
        menu = self.createStandardContextMenu(point)
        segs = self.references_at(point)
        if segs:
            first = menu.actions()[0] if menu.actions() else None
            extra = fill_menu(type(menu)(menu), reference_menu_items(self.app, segs, self.owner))
            for action in extra.actions():
                menu.insertAction(first, action)
            menu.insertSeparator(first)
            self._extra = extra             # kept alive while the menu is up
        menu.popup(self.viewport().mapToGlobal(point))
        self._menu_shown = menu

    def paint(self):
        """Color the highlighted references."""
        try:
            doc = self.document()
        except RuntimeError:                # closed
            return
        selections = []
        for n, start, end, color in core.span_colors(hl.store(self.app), self.toPlainText()):
            block = doc.findBlockByNumber(n - 1)
            cursor = QTextCursor(block)
            cursor.setPosition(block.position() + start)
            cursor.setPosition(block.position() + end, QTextCursor.KeepAnchor)
            sel = QTextEdit.ExtraSelection()
            sel.cursor = cursor
            sel.format.setBackground(QColor(hl.color_value(color)))
            sel.format.setProperty(QTextFormat.FullWidthSelection, False)
            selections.append(sel)
        self.setExtraSelections(selections)

    def insert_at_cursor(self, text):
        """Insert a reference at the cursor, with a space before it if needed."""
        cursor = self.textCursor()
        doc_text = self.toPlainText()
        before = doc_text[cursor.position() - 1] if cursor.position() > 0 else ""
        text = core.spaced(before, text)
        cursor.insertText(text)
        self.setTextCursor(cursor)
        self.ensureCursorVisible()
        return text


class ReferenceList:
    """A table listing the references in a ReferenceText as you type.
    Double-click a row to jump to its line; right-click it for actions.
    on_change() (optional) is called after each refresh."""

    def __init__(self, app, owner, text, on_change=None):
        self.app, self.owner, self.text = app, owner, text
        self.on_change = on_change
        self.segments = []
        self.lines = []
        self.table = make_table(["Reference", "Line"], rows_shown=6)
        self.table.setColumnWidth(0, 200)
        self.table.doubleClicked.connect(lambda index: self.go_to_line(index.row()))
        self.table.customContextMenuRequested.connect(self._menu)
        app.subscribe(hl.MESSAGE, self.color_rows)
        text.textChanged.connect(debounce(self.table, 400, self.refresh))

    def refresh(self):
        try:
            found = core.listed(self.text.toPlainText())
        except RuntimeError:            # closed
            return
        self.segments = [seg for _label, _line, seg in found]
        self.lines = [line for _label, line, _seg in found]
        set_rows(self.table, [(label, line) for label, line, _seg in found])
        self.color_rows()
        if self.on_change:
            self.on_change()

    def color_rows(self):
        try:
            store = hl.store(self.app)
            for row, seg in enumerate(self.segments):
                color = core.reference_color(store, seg)
                color_row(self.table, row, None if color is None else hl.color_value(color))
        except RuntimeError:            # closed
            pass

    def go_to_line(self, row):
        block = self.text.document().findBlockByNumber(self.lines[row] - 1)
        cursor = QTextCursor(block)
        cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
        self.text.setTextCursor(cursor)
        self.text.setFocus()

    def _menu(self, point):
        index = self.table.indexAt(point)
        if not index.isValid():
            return
        self.table.selectRow(index.row())
        self._popup = popup_menu(self.table.viewport(), point,
                                 reference_menu_items(self.app, [self.segments[index.row()]],
                                                      self.owner))
