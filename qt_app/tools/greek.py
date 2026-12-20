"""
greek.py - the Word Analysis tool: every word of the Hebrew Old Testament
and the Greek New Testament with its transliteration, English, Strong's
number, dictionary form and grammar. Search a chapter or its whole
testament; right-click a word to highlight it or send it to another tool.
The lists come from bible_core/words.py.

(The file and class keep their old names, from when the tool was Greek
only: saved settings know the tool as GreekPanel.) Qt lays out Hebrew right
to left by itself; its columns are set to the right, in a larger font.
"""

import heapq

from PySide6.QtCore import QAbstractTableModel, QItemSelection, QItemSelectionModel, \
    QModelIndex, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QHBoxLayout,
                               QLabel, QLineEdit, QPushButton, QRadioButton, QTableView,
                               QVBoxLayout, QWidget)

from bible_core import highlights as core_hl
from bible_core import words as core
from bible_core.references import KIND, make_reference, reference_menu_items
from bible_core.words import STRONGS_KIND, WORD_KIND, WORDS_MESSAGE
from first_run.checks import DATABASE_MESSAGE
from qt_app import highlights as hl
from qt_app import themes
from qt_app.app import ToolWidget
from qt_app.widgets import (add_rows, button_row, label, phone_columns, popup_menu, show_columns,
                            show_info, shown_columns, step_texts)

# The columns a phone shows at first (press and hold a heading for the others)
PHONE_COLUMNS = ["ref", "greek", "english", "strongs"]
# Hebrew columns: set to the right, and larger than the rest (its vowel
# points are small)
HEBREW_COLUMNS = ("greek", "lemma")
HEBREW_SCALE = 1.3


def database_problem_box(tool, title, text):
    """What a tool shows instead of itself while there's no usable database."""
    box = QWidget()
    lay = QHBoxLayout(box)
    inner = QWidget()
    col = QVBoxLayout(inner)
    col.addWidget(label(title, heading=True))
    text_label = label(text)
    text_label.setMaximumWidth(560)
    col.addWidget(text_label)
    row, _buttons = button_row([("Set up the database...", tool.app.open_setup)])
    col.addWidget(row)
    lay.addStretch(1)
    lay.addWidget(inner)
    lay.addStretch(1)
    tool.box.addWidget(box)
    tool.box.addStretch(1)


def hebrew_font(font):
    """The font for Hebrew text: font, larger. A font sized in pixels (as
    Android's are) has no point size (pointSizeF() is -1), so its pixel size
    is scaled instead."""
    big = QFont(font)
    if font.pointSizeF() > 0:
        big.setPointSizeF(font.pointSizeF() * HEBREW_SCALE)
    else:
        big.setPixelSize(round(font.pixelSize() * HEBREW_SCALE))
    return big


class WordModel(QAbstractTableModel):
    """The word table's rows, colors and fonts, for a QTableView: fast for
    the 2,000 rows a whole-testament search can show."""

    KEYS = [key for key, _h, _l in core.COLUMNS]

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.rows = []
        self.values = []
        self.shades = []
        self.colors = []            # each row's highlight color, or None
        self.show_book = False
        self.testament = core.NT
        self.hebrew_font = None     # set by the panel

    def set_rows(self, rows, show_book, testament=core.NT):
        self.beginResetModel()
        self.rows = rows
        self.show_book = show_book
        self.testament = testament
        self.values = [core.shown_values(row, show_book) for row in rows]
        self.shades = core.verse_shades(rows)
        self.recolor(reset=False)
        self.endResetModel()

    def recolor(self, reset=True):
        source = self.panel.highlight_source()
        self.colors = []
        for row in self.rows:
            found = source.word_colors(row[0], row[2], row[3], row[13], row[7], row[14],
                                       row[10]) if source else []
            self.colors.append(found[0] if found else None)
        if reset and self.rows:
            self.dataChanged.emit(self.index(0, 0),
                                  self.index(len(self.rows) - 1, len(core.COLUMNS) - 1))

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(core.COLUMNS)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal and role == Qt.DisplayRole:
            key, heading, _long = core.COLUMNS[section]
            return ("Book ch:v" if key == "ref" and self.show_book
                    else core.heading(key, heading, self.testament))
        return None

    def hebrew(self, column):
        return self.testament == core.OT and self.KEYS[column] in HEBREW_COLUMNS

    def data(self, index, role=Qt.DisplayRole):
        r = index.row()
        if role == Qt.DisplayRole:
            return self.values[r][index.column()]
        if role == Qt.TextAlignmentRole and self.hebrew(index.column()):
            return int(Qt.AlignRight | Qt.AlignVCenter)
        if role == Qt.FontRole and self.hebrew_font is not None and self.hebrew(index.column()):
            return self.hebrew_font
        if role == Qt.BackgroundRole:
            colors = themes.current()
            if self.colors[r] is not None:
                return QColor(hl.color_value(self.colors[r], colors))
            if self.shades[r]:
                return QColor(colors["alt_row"])
            return None
        if role == Qt.ForegroundRole and not self.rows[r][12]:
            return QColor(themes.current()["warning"])     # not in Nestle-Aland
        return None


class GreekPanel(ToolWidget):
    title = "Word Analysis"
    _db = None              # the word database, loaded once (until Setup installs another)
    _db_problem = None      # why it can't be read, until Setup replaces it
    WordDB = core.WordDB    # tests point it at a database of their own

    @classmethod
    def database(cls):
        """The word database. Raises FileNotFoundError while it isn't
        installed, and DatabaseUnusable while it can't be read."""
        if cls._db is None:
            if cls._db_problem is not None:
                raise cls._db_problem
            try:
                cls._db = cls.WordDB()
            except core.DatabaseUnusable as e:
                cls._db_problem = e
                raise
        return cls._db

    @classmethod
    def chapters(cls):
        """{book name: number of chapters}, or {} while there's no usable database."""
        try:
            return {name: n for _id, name, n in cls.database().books}
        except (FileNotFoundError, core.DatabaseUnusable):
            return {}

    @classmethod
    def register(cls, app):
        def forget_database():
            cls._db = cls._db_problem = None
        app.subscribe(DATABASE_MESSAGE, forget_database)
        app.add_action(KIND, "Open in Word Analysis", lambda ref: cls.open_reference(app, ref),
                       when=lambda ref: 1 <= ref.ch1 <= cls.chapters().get(ref.book, 0),
                       owner=cls)
        app.add_action(STRONGS_KIND, "Find every place in Word Analysis",
                       lambda strongs: cls.find_strongs(app, strongs),
                       when=lambda strongs: bool(cls.chapters()), owner=cls)

    @classmethod
    def open_reference(cls, app, ref):
        panel = app.show_tool(cls)
        if panel.table is not None:
            panel.set_highlight_filter(0)
            panel.go(ref.book, ref.ch1, ref.v1)

    @classmethod
    def show_words(cls, app, word_ids):
        panel = app.show_tool(cls)
        if panel.table is not None:
            panel.set_highlight_filter(0)
            panel.select_words(word_ids)

    @classmethod
    def find_strongs(cls, app, strongs):
        panel = app.show_tool(cls)
        if panel.table is not None:
            panel.set_highlight_filter(0)
            # A Hebrew number is looked for in the Old Testament, a Greek one in the New
            testament = core.OT if core.strongs_label(strongs).startswith("H") else core.NT
            if panel.db.testament(panel.book.currentText()) != testament:
                first = next(name for bid, name, _n in panel.db.books
                             if panel.db.testament(bid) == testament)
                panel.go(first, 1)
            panel.set_field("Strong's number")
            panel.whole.setChecked(True)
            panel.search.setText(core.strongs_label(strongs))
            panel.refresh()

    # ---- building ------------------------------------------------------------------

    def build(self):
        if not getattr(self, "_connected", False):
            self._connected = True
            self.listen(DATABASE_MESSAGE, self.rebuild)
            self.listen(hl.MESSAGE, self.highlights_changed)
            self.add_shortcut("Alt+Left", lambda: self.table and self.step(-1))
            self.add_shortcut("Alt+Right", lambda: self.table and self.step(1))
            self.add_shortcut("Ctrl+F", lambda: self.table and self.focus_search())
        self.table = None
        try:
            db = self.database()
        except (FileNotFoundError, core.DatabaseUnusable) as problem:
            database_problem_box(self, *core.database_problem(problem))
            return
        self.db = db
        self.pending_select = QTimer(self)
        self.pending_select.setSingleShot(True)
        self.pending_select.setInterval(80)
        self.pending_select.timeout.connect(self._send_selection)
        self.refresh_soon = QTimer(self)
        self.refresh_soon.setSingleShot(True)
        self.refresh_soon.setInterval(250)
        self.refresh_soon.timeout.connect(self.refresh)
        self._building = True

        narrow = self.app.narrow
        book_label, chapter_label = QLabel("Book:"), QLabel("Chapter:")
        self.book = QComboBox()
        self.book.addItems([name for _id, name, _n in db.books])
        self.chapter = QComboBox()
        back, on = step_texts()
        self.prev = QPushButton(back)
        self.next = QPushButton(on)
        # (A check box's text doesn't wrap: on a phone, without the brackets.
        # Its text and others follow the book's testament: set_testament.)
        self.non_na = QCheckBox()
        about = QPushButton("About")
        about.clicked.connect(lambda: show_info(self, core.about_text(db.meta),
                                                f"About {core.APP_NAME}"))
        add_rows(self.box, narrow,
                 [book_label, self.book, chapter_label, self.chapter, self.prev, self.next,
                  16, self.non_na, None, about],
                 [[book_label, self.book, chapter_label, self.chapter, None],
                  [self.prev, self.next, None, about],
                  [self.non_na, None]])

        search_label, in_label, hl_label = QLabel("Search:"), QLabel("in"), QLabel("Highlight:")
        self.search = QLineEdit()
        if not narrow:
            self.search.setMinimumWidth(200)
        self.field = QComboBox()
        self.field.addItems(core.SEARCH_FIELDS)
        self.in_chapter = QRadioButton("This chapter")
        self.in_chapter.setChecked(True)
        self.whole = QRadioButton()
        clear = QPushButton("Clear")
        clear.clicked.connect(lambda: self.search.setText(""))
        self.highlight = QComboBox()
        self.highlight.addItems(core_hl.filter_choices(hl.store(self.app)))
        add_rows(self.box, narrow,
                 [search_label, self.search, in_label, self.field, self.in_chapter,
                  self.whole, clear, 16, hl_label, self.highlight, None],
                 [[search_label, self.search, clear],
                  [in_label, self.field, None],
                  [hl_label, self.highlight, None],
                  [self.in_chapter, self.whole, None]])

        self.model = WordModel(self)
        table = self.table = QTableView()
        table.setModel(self.model)
        table.setSelectionBehavior(QAbstractItemView.SelectRows)
        table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.verticalHeader().setVisible(False)
        table.setWordWrap(False)
        table.horizontalHeader().setStretchLastSection(True)
        table.setContextMenuPolicy(Qt.CustomContextMenu)
        font = QFont(table.font())
        font.setPointSize(11)
        table.setFont(font)
        self.model.hebrew_font = hebrew_font(font)
        table.verticalHeader().setDefaultSectionSize(
            QFontMetrics(self.model.hebrew_font).height() + 6)
        if narrow:                          # fit the phone's width
            keys = [key for key, _h, _l in core.COLUMNS]
            phone_columns(table, [keys.index(k) for k in PHONE_COLUMNS], keys.index("english"),
                          lambda: [core.heading(k, heading, self.model.testament)
                                   for k, heading, _l in core.COLUMNS])
        self.box.addWidget(table, 1)

        self.status = label(wrap=narrow)
        note = self.note = label(core.NOT_NA_NOTE, wrap=narrow, warning=True)
        credit = label(core.CREDIT, wrap=narrow, muted=True)
        if narrow:                          # a line each, wrapped
            for widget in (self.status, note, credit):
                self.box.addWidget(widget)
        else:
            status = QHBoxLayout()
            status.addWidget(self.status, 1)
            status.addWidget(note)
            status.addSpacing(12)
            status.addWidget(credit)
            self.box.addLayout(status)

        self.book.currentTextChanged.connect(lambda _t: (self.set_chapters(), self.refresh()))
        self.chapter.currentTextChanged.connect(lambda _t: self._building or self.refresh())
        self.prev.clicked.connect(lambda: self.step(-1))
        self.next.clicked.connect(lambda: self.step(1))
        self.search.textChanged.connect(lambda _t: self.refresh_soon.start())
        self.field.currentTextChanged.connect(lambda _t: self.refresh_soon.start())
        self.whole.toggled.connect(lambda _on: self.refresh_soon.start())
        self.non_na.toggled.connect(lambda _on: self.refresh_soon.start())
        self.highlight.currentIndexChanged.connect(lambda _i: self.refresh())
        table.doubleClicked.connect(self.on_double_click)
        table.customContextMenuRequested.connect(self.show_word_menu)
        table.selectionModel().selectionChanged.connect(
            lambda *_: self.pending_select.start())
        self.testament = None
        self.set_chapters()
        self._building = False
        self.refresh()

    # ---- the testament: what the screen says about it ---------------------------

    def set_testament(self):
        """Word the controls for the book's testament: Hebrew or Greek, and
        which edition is the main text."""
        testament = self.db.testament(self.book.currentText())
        if testament == self.testament:
            return
        self.testament = testament
        self.non_na.setText(core.testament_text(
            testament, "include_short" if self.app.narrow else "include"))
        self.whole.setText(core.testament_text(testament, "whole"))
        self.note.setText(core.testament_text(testament, "not_main"))
        field = self.field_key()
        self.field.blockSignals(True)
        for i, key in enumerate(core.SEARCH_FIELDS):
            self.field.setItemText(i, core.field_label(key, testament))
        self.field.blockSignals(False)
        self.set_field(field)

    def field_key(self):
        """The search field chosen (core.SEARCH_FIELDS), whatever it's called."""
        return core.field_key(self.field.currentText())

    def set_field(self, key):
        key = core.field_key(key)
        self.field.setCurrentIndex(core.SEARCH_FIELDS.index(key) if key in core.SEARCH_FIELDS
                                   else 0)

    # ---- highlights ------------------------------------------------------------------

    def highlight_source(self):
        return hl.store(self.app) if self.table is not None else None

    def highlight_filter(self):
        return max(0, self.highlight.currentIndex()) if self.table is not None else 0

    def set_highlight_filter(self, index):
        if self.table is not None and self.highlight.currentIndex() != index:
            self.highlight.setCurrentIndex(index)

    def highlights_changed(self):
        if self.table is None:
            return
        index = self.highlight_filter()
        self.highlight.blockSignals(True)
        self.highlight.clear()
        self.highlight.addItems(core_hl.filter_choices(hl.store(self.app)))
        self.highlight.setCurrentIndex(index)
        self.highlight.blockSignals(False)
        if index:
            top = self.table.verticalScrollBar().value()
            self.refresh()
            self.table.verticalScrollBar().setValue(top)
        else:
            self.model.recolor()

    def _only(self):
        index = self.highlight_filter()
        if not index:
            return None
        return core.search_only(self.db, core_hl.filter_targets(hl.store(self.app), index))

    # ---- showing words ------------------------------------------------------------------

    def set_chapters(self):
        self.set_testament()
        _bid, n = self.db.book_by_name[self.book.currentText()]
        keep = self.chapter.currentText()
        self.chapter.blockSignals(True)
        self.chapter.clear()
        self.chapter.addItems([str(i) for i in range(1, n + 1)])
        self.chapter.setCurrentText(keep if keep.isdigit() and int(keep) <= n else "1")
        self.chapter.blockSignals(False)

    def refresh(self):
        self.refresh_soon.stop()
        book = self.book.currentText()
        bid, _n = self.db.book_by_name[book]
        ch = int(self.chapter.currentText() or 1)
        found = core.find_words(self.db, book, ch, self.search.text(), self.field_key(),
                                whole_nt=self.whole.isChecked(),
                                include_non_na=self.non_na.isChecked(), only=self._only())
        self.model.set_rows(found.rows, found.show_book, self.db.testament(bid))
        self.fit_columns()
        self.status.setText(found.status)
        back, on = core.can_step(self.db.books, bid, ch)
        self.prev.setEnabled(back)
        self.next.setEnabled(on)

    def fit_columns(self):
        """Each column as wide as its heading, its long value and the longest
        of what it shows (only the longest few are measured)."""
        plain_metrics = self.table.fontMetrics()
        hebrew_metrics = QFontMetrics(self.model.hebrew_font)
        head = self.table.horizontalHeader().fontMetrics()
        columns = list(zip(*self.model.values)) if self.model.values else [()] * len(core.COLUMNS)
        for c, ((key, heading, long), values) in enumerate(zip(core.COLUMNS, columns)):
            heading = core.heading(key, heading, self.model.testament)
            metrics = hebrew_metrics if self.model.hebrew(c) else plain_metrics
            if key == "ref" and self.model.show_book:
                long = core.REF_WITH_BOOK
            texts = heapq.nlargest(10, (str(v) for v in values), key=len)
            if not self.app.narrow:         # a phone fits what's shown, to keep its width
                texts.append(long)
            width = max([head.horizontalAdvance(heading) + 20]
                        + [metrics.horizontalAdvance(t) for t in texts]) + 16
            self.table.setColumnWidth(c, width)

    def go(self, book, chapter, verse=None):
        """Show a chapter, and select the verse's first word if verse is given."""
        chapter, verse, non_na, notes = core.place_to_show(self.db, book, chapter, verse,
                                                           self.non_na.isChecked())
        for widget in (self.book, self.chapter, self.search, self.whole, self.non_na):
            widget.blockSignals(True)
        self.book.setCurrentText(book)
        self.set_chapters()
        self.chapter.setCurrentText(str(chapter))
        self.search.setText("")
        self.in_chapter.setChecked(True)
        if non_na:
            self.non_na.setChecked(True)
        for widget in (self.book, self.chapter, self.search, self.whole, self.non_na):
            widget.blockSignals(False)
        self.refresh()
        if verse is not None and not self._select_verse(verse):
            notes.append(core.no_verse_note(book, chapter, verse))
        if notes:
            self.status.setText(self.status.text() + "   " + " ".join(notes))

    def _select_verse(self, verse):
        for r, row in enumerate(self.model.rows):
            if row[3] == verse:
                self._select_rows([r])
                return True
        return False

    def _select_rows(self, rows, context=0):
        selection = QItemSelection()
        last = len(core.COLUMNS) - 1
        for r in rows:
            selection.select(self.model.index(r, 0), self.model.index(r, last))
        sm = self.table.selectionModel()
        sm.select(selection, QItemSelectionModel.ClearAndSelect)
        sm.setCurrentIndex(self.model.index(rows[0], 0), QItemSelectionModel.NoUpdate)
        self.table.scrollTo(self.model.index(max(0, rows[0] - context), 0),
                            QAbstractItemView.PositionAtTop)

    def select_words(self, word_ids):
        """Open the chapter of the first of these words and select every one
        of them in it. False if none of them is in the database."""
        rows = self.db.words_by_id(word_ids)
        if not rows:
            return False
        first = rows[0]
        here = [row for row in rows if row[1:3] == first[1:3]]
        if not all(row[12] for row in here):
            self.non_na.blockSignals(True)
            self.non_na.setChecked(True)
            self.non_na.blockSignals(False)
        self.go(first[0], first[2])
        wanted = {row[core.WordDB.ID] for row in here}
        found = [r for r, row in enumerate(self.model.rows) if row[core.WordDB.ID] in wanted]
        if found:
            self._select_rows(found, context=2)
        return True

    def selected_rows(self):
        return sorted({index.row() for index in self.table.selectionModel().selectedRows()})

    def selected_word(self):
        rows = self.selected_rows()
        return core.word_info(self.model.rows[rows[0]]) if rows else None

    def _send_selection(self):
        if self.table is None:
            return
        ids = [self.model.rows[r][core.WordDB.ID] for r in self.selected_rows()]
        self.app.publish(WORDS_MESSAGE, word_ids=ids)

    def step(self, delta):
        bid, _n = self.db.book_by_name[self.book.currentText()]
        self.go(*core.step_chapter(self.db.books, bid, int(self.chapter.currentText()), delta))

    def focus_search(self):
        self.search.setFocus()
        self.search.selectAll()

    def on_double_click(self, index):
        if self.model.show_book:                # a whole-testament list: open the word's chapter
            row = self.model.rows[index.row()]
            self.set_highlight_filter(0)
            self.go(row[0], row[2], row[3])

    # ---- right-click menu on a word ---------------------------------------------------

    def show_word_menu(self, pos):
        index = self.table.indexAt(pos)
        if not index.isValid():
            return
        if index.row() not in self.selected_rows():
            self._select_rows([index.row()])
        word = core.word_info(self.model.rows[index.row()])
        ref = make_reference(word["book"], word["chapter"], word["verse"])
        items = reference_menu_items(self.app, [ref], GreekPanel)
        word_actions = self.app.actions_for(WORD_KIND, word["id"], exclude=GreekPanel)
        items[2:2] = word_actions + ([None] if word_actions else []) + [
            (title, hl.color_menu_items(self.app, targets))
            for title, targets in core_hl.word_targets(word)] + [None]
        self._menu = popup_menu(self.table.viewport(), pos, items)

    # ---- the rest of a tool -------------------------------------------------------------

    def on_theme(self, colors):
        if self.table is not None:
            self.model.recolor()

    def save_state(self):
        if self.table is None:
            return {}
        return {"book": self.book.currentText(), "chapter": self.chapter.currentText(),
                "search": self.search.text(), "field": self.field_key(),
                "whole": self.whole.isChecked(), "non_na": self.non_na.isChecked(),
                "highlight": self.highlight_filter(), "columns": shown_columns(self.table)}

    def load_state(self, state):
        if self.table is None or not state or state.get("book") not in self.db.book_by_name:
            return
        if self.app.narrow and state.get("columns"):
            show_columns(self.table, state["columns"])
        self.go(state["book"], int(state["chapter"]))
        self.non_na.setChecked(state["non_na"])
        self.set_field(state["field"])
        (self.whole if state["whole"] else self.in_chapter).setChecked(True)
        self.search.setText(state["search"])
        self.set_highlight_filter(state.get("highlight", 0))
        self.refresh()
