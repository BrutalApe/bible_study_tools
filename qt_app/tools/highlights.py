"""
highlights.py - the Highlights tool: every highlighted verse and Greek word,
filtered by color, plus a name for each color. Highlighting itself happens
on right-click menus elsewhere ("Highlight verse", "Highlight this word").
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QGridLayout, QGroupBox, QLabel, QLineEdit,
                               QVBoxLayout)

from bible_core import highlights as core
from bible_core.references import KIND, make_reference, reference_menu_items
from bible_core.words import STRONGS_KIND
from qt_app import highlights as hl
from qt_app.app import ToolWidget
from qt_app.tools.greek import hebrew_font
from qt_app.widgets import (button_row, label, make_table, phone_columns, popup_menu, set_rows,
                            show_columns, shown_columns)

HEADINGS = ["Color", "Reference", "Highlighted", "Greek"]    # "Greek": see headings()
PHONE_COLUMNS = [0, 1, 3]       # "Highlighted" (verse or word) is in the reference too


class HighlightsPanel(ToolWidget):
    title = "Highlights"

    @classmethod
    def register(cls, app):
        app.add_action(KIND, "Highlight verse",
                       lambda ref: hl.color_menu_items(app, core.verse_targets(ref)),
                       when=lambda ref: bool(core.verse_targets(ref)),
                       owner=cls, submenu=True)

    def build(self):
        box = QGroupBox("Colors")
        lay = QVBoxLayout(box)
        lay.addWidget(label("Tick the colors to list. Type a name to say what a color means "
                            "(press Enter to save it)."))
        grid = QGridLayout()
        s = hl.store(self.app)
        self.checks, self.names, self.swatches = [], [], []
        # Two columns of colors, or one on a phone
        half = len(core.COLORS) if self.app.narrow else (len(core.COLORS) + 1) // 2
        for c, (color_name, _light, _dark) in enumerate(core.COLORS):
            row, col = c % half, (c // half) * 3
            swatch = QLabel()
            swatch.setFixedSize(24, 18)
            grid.addWidget(swatch, row, col)
            check = QCheckBox(color_name)
            check.setChecked(True)
            check.toggled.connect(lambda _on: self.refresh())
            grid.addWidget(check, row, col + 1)
            name = QLineEdit(s.names[c])
            if not self.app.narrow:
                name.setMinimumWidth(180)
            name.editingFinished.connect(lambda c=c: self.save_name(c))
            grid.addWidget(name, row, col + 2)
            self.swatches.append(swatch)
            self.checks.append(check)
            self.names.append(name)
        grid.setColumnMinimumWidth(3, 40)
        lay.addLayout(grid)
        row, _buttons = button_row([("Tick all", lambda: self.tick_all(True)),
                                    ("Untick all", lambda: self.tick_all(False))])
        lay.addWidget(row)
        self.box.addWidget(box)

        self.box.addWidget(label("Highlighted", heading=True))
        self.table = make_table(HEADINGS, rows_shown=8)
        if self.app.narrow:                 # fit the phone's width
            phone_columns(self.table, PHONE_COLUMNS, 1, self.headings)
        else:
            for c, width in enumerate((170, 170, 160)):
                self.table.setColumnWidth(c, width)
        self.table.customContextMenuRequested.connect(self.show_menu)
        self.box.addWidget(self.table, 1)
        self.status = label(f"{self.app.menu_gesture} a row for actions.",
                            wrap=self.app.narrow)
        self.box.addWidget(self.status)
        self.rows = []
        self.listen(hl.MESSAGE, self.refresh)
        self.refresh()

    def refresh(self):
        s = hl.store(self.app)
        for c, check in enumerate(self.checks):
            check.setText(f"{core.COLORS[c][0]} ({len(s.with_color({c}))})")
            entry = self.names[c]
            if not entry.hasFocus() and entry.text() != s.names[c]:
                entry.setText(s.names[c])
        wanted = {c for c, check in enumerate(self.checks) if check.isChecked()}
        self.rows = sorted(s.with_color(wanted), key=core.sort_key)
        set_rows(self.table, [core.row_values(s, item) for item in self.rows],
                 backgrounds=[hl.color_value(item["color"]) for item in self.rows])
        self.table.setHorizontalHeaderLabels(self.headings())
        big = hebrew_font(self.table.font())   # Hebrew: larger and to the right, as elsewhere
        for r, item in enumerate(self.rows):
            if core.is_hebrew(item.get("text", "")):
                cell = self.table.item(r, 3)
                cell.setFont(big)
                cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                self.table.resizeRowToContents(r)
        if self.app.narrow:                 # the others as wide as they need; Reference the rest
            for c in (0, 2, 3):
                self.table.resizeColumnToContents(c)
        self.status.setText(f"{len(self.rows)} of {len(s.items)} highlights listed. "
                            f"{self.app.menu_gesture} a row for actions.")

    def headings(self):
        """The table's headings: the word column is "Greek", "Hebrew" or
        "Hebrew / Greek", for the words listed."""
        return HEADINGS[:3] + [core.word_heading(getattr(self, "rows", []))]

    def on_theme(self, colors):
        for c, swatch in enumerate(self.swatches):
            swatch.setStyleSheet(f"background: {hl.color_value(c, colors)};"
                                 f"border: 1px solid {colors['border']};")
        if hasattr(self, "rows"):
            self.refresh()

    def save_name(self, color):
        entry = self.names[color]
        name, saved = entry.text().strip(), hl.store(self.app).names[color]
        if name == saved:
            return
        if hl.rename(self.app, color, name):
            self.status.setText(f"Saved the name for {core.COLORS[color][0]}.")
        else:
            entry.setText(saved)

    def tick_all(self, on):
        for check in self.checks:
            check.blockSignals(True)
            check.setChecked(on)
            check.blockSignals(False)
        self.refresh()

    def show_menu(self, point):
        index = self.table.indexAt(point)
        if not index.isValid():
            return
        self.table.selectRow(index.row())
        item = self.rows[index.row()]
        target = core.item_target(item)
        color_items = [("Color", hl.color_menu_items(self.app, target)),
                       ("Remove highlight",
                        lambda: hl.commit(self.app, core.color_targets(target, None)))]
        if item["kind"] in core.WHOLE_NT_KINDS:
            others = (self.app.actions_for(STRONGS_KIND, item["strongs"])
                      if item["kind"] == "strongs" else [])
            title = core.place_label(item).replace("Whole NT", item.get("text", ""))
            items = [(title, None), None, *color_items, *([None] + others if others else [])]
        else:
            ref = make_reference(item["book"], item["chapter"], item["verse"])
            items = reference_menu_items(self.app, [ref], HighlightsPanel)
            items[2:2] = color_items + [None]
        self._popup = popup_menu(self.table.viewport(), point, items)

    def save_state(self):
        return {"show": [check.isChecked() for check in self.checks],
                "columns": shown_columns(self.table)}

    def load_state(self, state):
        if self.app.narrow and state.get("columns"):
            show_columns(self.table, state["columns"])
        for check, on in zip(self.checks, state.get("show", [])):
            check.setChecked(on)
        self.refresh()
