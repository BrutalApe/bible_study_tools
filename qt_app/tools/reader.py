"""
reader.py - the Reader: a chapter of the Berean Standard Bible (BSB) to read,
with every piece of its English linked to the Hebrew or Greek words it
translates (Old or New Testament).

  * click a word or phrase: the Hebrew or Greek words behind it are listed
    below the text
  * double-click it (or press Enter): the Word Analysis tool opens with them
    selected
  * select words in Word Analysis: their English is marked here
  * right-click: actions on the verse (Add to notes, Highlight verse...)
  * Left / Right go from one piece of English to the next; Alt+Left /
    Alt+Right to the chapter before or after

The chapter's layout comes from bible_core/reader.py; this draws it.
"""

import bisect

from PySide6.QtCore import Qt
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QTextBlockFormat, QTextCharFormat,
                           QTextCursor, QTextDocument, QTextFormat)
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QPushButton, QTextEdit,
                               QVBoxLayout, QWidget)

from bible_core import reader as core
from bible_core import words
from bible_core.references import KIND, make_reference, reference_menu_items
from bible_core.words import STRONGS_KIND, WORD_KIND, WORDS_MESSAGE
from first_run import checks
from first_run.checks import DATABASE_MESSAGE
from qt_app import themes
from qt_app.app import ToolWidget
from qt_app.tools.greek import (HEBREW_COLUMNS, PHONE_COLUMNS, GreekPanel, database_problem_box,
                                hebrew_font)
from qt_app.widgets import (add_rows, button_row, fit_columns, label, make_table, phone_columns,
                            popup_menu, set_rows, show_columns, shown_columns, step_texts,
                            touch_screen)


def mix(color_a, color_b, part_a):
    """A color part_a of the way from color_b to color_a."""
    a, b = QColor(color_a), QColor(color_b)
    return QColor(round(a.red() * part_a + b.red() * (1 - part_a)),
                  round(a.green() * part_a + b.green() * (1 - part_a)),
                  round(a.blue() * part_a + b.blue() * (1 - part_a)))


GREEK_BUTTON = "Open in Word Analysis"


class ChapterText(QTextEdit):
    """The chapter's text: read-only, and it tells the Reader about clicks,
    the mouse moving over words, and the arrow keys."""

    def __init__(self, reader):
        super().__init__()
        self.reader = reader
        self.setReadOnly(True)
        # On a phone a long press would also start Android's own text selection
        # (handles and a Copy bar over the menu, left on screen afterwards)
        self.setTextInteractionFlags(
            Qt.NoTextInteraction if touch_screen()
            else Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setContextMenuPolicy(Qt.CustomContextMenu)

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        if event.button() == Qt.LeftButton:
            piece = self.reader.piece_at(event.position().toPoint())
            if piece is not None:
                self.reader.choose(piece, see=False)

    def mouseDoubleClickEvent(self, event):
        piece = self.reader.piece_at(event.position().toPoint())
        if piece is not None:
            self.reader.choose(piece, see=False)
            self.reader.open_in_greek()
            return                      # not Qt's own double-click (selecting a word)
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        self.reader.set_hover(self.reader.piece_at(event.position().toPoint()))

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.reader.set_hover(None)

    def keyPressEvent(self, event):
        key = event.key()
        if event.modifiers() in (Qt.NoModifier, Qt.KeypadModifier):
            if key == Qt.Key_Left:
                self.reader.move(-1)
                return
            if key == Qt.Key_Right:
                self.reader.move(1)
                return
            if key in (Qt.Key_Return, Qt.Key_Enter):
                self.reader.open_in_greek()
                return
        super().keyPressEvent(event)


class ReaderPanel(ToolWidget):
    title = "Reader"

    @staticmethod
    def has_bsb():
        try:
            return GreekPanel.database().has_bsb
        except (FileNotFoundError, words.DatabaseUnusable):
            return False

    @classmethod
    def register(cls, app):
        app.add_action(KIND, "Open in Reader", lambda ref: cls.open_reference(app, ref),
                       when=lambda ref: cls.has_bsb() and
                       1 <= ref.ch1 <= GreekPanel.chapters().get(ref.book, 0),
                       owner=cls)
        app.add_action(WORD_KIND, "Show its English in the Reader",
                       lambda word_id: cls.show_word(app, word_id),
                       when=lambda _word_id: cls.has_bsb(), owner=cls)

    @classmethod
    def open_reference(cls, app, ref):
        panel = app.show_tool(cls)
        if panel.text is not None:
            panel.go(ref.book, ref.ch1, ref.v1)

    @classmethod
    def show_word(cls, app, word_id):
        panel = app.show_tool(cls)
        if panel.text is not None:
            panel.show_words([word_id])

    # ---- building ------------------------------------------------------------

    def build(self):
        if not getattr(self, "_connected", False):
            self._connected = True
            # After Word Analysis has forgotten the old database (it
            # subscribed when the program started)
            self.listen(DATABASE_MESSAGE, self.rebuild)
            self.listen(WORDS_MESSAGE, self.greek_selected)
            self.add_shortcut("Alt+Left", lambda: self.text and self.step(-1))
            self.add_shortcut("Alt+Right", lambda: self.text and self.step(1))
        self.text = None
        try:
            db = GreekPanel.database()
        except (FileNotFoundError, words.DatabaseUnusable) as problem:
            database_problem_box(self, *core.database_problem(problem, checks.GREEK))
            return
        if not db.has_bsb:
            database_problem_box(self, *core.database_problem(None, checks.GREEK))
            return
        self.db = db
        self.chapter = None         # the core.Chapter shown
        self.ranges = []            # (start, end, piece) in the text, in order
        self.starts = []            # each range's start, for bisect
        self.piece_span = {}        # piece -> (start, end)
        self.verse_start = {}       # verse -> where its number starts
        self.chosen = None
        self.hovered = None
        self.marked = []
        self.detail_ids = []
        self._building = True

        book_label, chapter_label = QLabel("Book:"), QLabel("Chapter:")
        self.book = QComboBox()
        self.book.addItems([name for _id, name, _n in db.books])
        self.chapter_box = QComboBox()
        back, on = step_texts()
        self.prev = QPushButton(back)
        self.next = QPushButton(on)
        translation = label(core.TRANSLATION, wrap=self.app.narrow, muted=True)
        translation.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        add_rows(self.box, self.app.narrow,
                 [book_label, self.book, chapter_label, self.chapter_box, self.prev,
                  self.next, None, translation],
                 [[book_label, self.book, chapter_label, self.chapter_box, None],
                  [self.prev, self.next, 12, translation]])

        self.text = ChapterText(self)
        self.text.document().setDocumentMargin(12)
        self.box.addWidget(self.text, 1)

        details = QWidget()
        lay = QVBoxLayout(details)
        lay.setContentsMargins(0, 6, 0, 0)
        top = QHBoxLayout()
        self.testament = db.testament(db.books[0][0])
        self.hint = core.hint(self.testament, self.app.narrow)
        self.detail = label(self.hint)
        top.addWidget(self.detail, 1)
        row, buttons = button_row([(GREEK_BUTTON, lambda: self.open_in_greek())],
                                  stretch=False)
        self.btn_greek = buttons[GREEK_BUTTON]
        top.addWidget(row, 0, Qt.AlignTop)
        lay.addLayout(top)
        self.details = make_table(core.detail_headings(self.testament), rows_shown=4)
        self.details.setMaximumHeight(self.details.minimumHeight())
        if self.app.narrow:                 # the Word Analysis tool's phone columns
            keys = [key for key, _t, _l in core.DETAILS]
            phone_columns(self.details, [keys.index(k) for k in PHONE_COLUMNS],
                          keys.index("english"), lambda: core.detail_headings(self.testament))
        lay.addWidget(self.details)
        self.box.addWidget(details)

        self.book.currentTextChanged.connect(
            lambda book: self._building or self.show_chapter(book, 1))
        self.chapter_box.currentTextChanged.connect(
            lambda ch: self._building or not ch or
            self.show_chapter(self.book.currentText(), int(ch)))
        self.prev.clicked.connect(lambda: self.step(-1))
        self.next.clicked.connect(lambda: self.step(1))
        self.text.customContextMenuRequested.connect(self._menu)
        self.details.doubleClicked.connect(
            lambda index: self.open_in_greek([self.detail_ids[index.row()]]))
        self.details.customContextMenuRequested.connect(self._detail_menu)
        self._building = False
        self.show_chapter(db.books[0][1], 1)

    # ---- showing a chapter ---------------------------------------------------

    def _formats(self):
        base = QFont(self.text.font())
        base.setPointSize(12)
        colors = themes.current()
        plain = QTextCharFormat()
        plain.setFont(base)
        supplied = QTextCharFormat(plain)
        supplied.setFontItalic(True)
        verse = QTextCharFormat(plain)
        verse.setFontPointSize(8)
        verse.setVerticalAlignment(QTextCharFormat.AlignSuperScript)
        verse.setForeground(QColor(colors["muted"]))
        title = QTextCharFormat(plain)
        title.setFontPointSize(15)
        title.setFontWeight(QFont.Bold)
        heading = QTextCharFormat(plain)
        heading.setFontWeight(QFont.Bold)
        return {"plain": plain, "supplied": supplied, "verse": verse, "title": title,
                "heading": heading}, base

    def show_chapter(self, book, chapter):
        laid = core.layout(self.db, book, chapter)
        self.chapter = laid
        n = self.db.book_by_name[book][1]
        self._building = True
        self.book.setCurrentText(book)
        self.chapter_box.clear()
        self.chapter_box.addItems([str(i) for i in range(1, n + 1)])
        self.chapter_box.setCurrentText(str(laid.number))
        self._building = False
        back, on = words.can_step(self.db.books, laid.book_id, laid.number)
        self.prev.setEnabled(back)
        self.next.setEnabled(on)
        if laid.testament != self.testament:        # Hebrew words below, or Greek
            self.testament = laid.testament
            self.hint = core.hint(self.testament, self.app.narrow)
            self.details.setHorizontalHeaderLabels(core.detail_headings(self.testament))

        formats, base = self._formats()
        self.text.setFont(base)
        doc = QTextDocument()
        doc.setDefaultFont(base)
        doc.setDocumentMargin(12)
        indent = QFontMetricsF(base).horizontalAdvance("0") * 3
        cursor = QTextCursor(doc)
        self.ranges, self.piece_span, self.verse_start = [], {}, {}
        first = True
        for block in laid.blocks:
            fmt = QTextBlockFormat()
            if block.kind == "title":
                fmt.setBottomMargin(6)
                char = formats["title"]
            elif block.kind == "heading":
                fmt.setTopMargin(16)
                fmt.setBottomMargin(2)
                char = formats["heading"]
            else:
                lead, rest, above = core.PARAGRAPH_LOOK.get(block.style, (0, 0, 6))
                fmt.setLeftMargin(rest * indent)
                fmt.setTextIndent((lead - rest) * indent)
                fmt.setTopMargin(above)
                fmt.setProperty(QTextFormat.UserProperty, block.style)
                char = formats["plain"]
            if first:
                cursor.setBlockFormat(fmt)
                cursor.setBlockCharFormat(char)
                first = False
            else:
                cursor.insertBlock(fmt, char)
            for run in block.runs:
                start = cursor.position()
                if run.kind in ("title", "heading"):
                    cursor.insertText(run.text, char)
                elif run.kind == "verse":
                    self.verse_start.setdefault(run.verse, start)
                    cursor.insertText(run.text, formats["verse"])
                elif run.kind == "space":
                    cursor.insertText(run.text, formats["plain"])
                else:
                    cursor.insertText(run.text,
                                      formats["supplied" if run.supplied else "plain"])
                    end = cursor.position()
                    self.ranges.append((start, end, run.piece))
                    old = self.piece_span.get(run.piece, (start, end))
                    self.piece_span[run.piece] = (min(old[0], start), max(old[1], end))
        self.starts = [r[0] for r in self.ranges]
        self.text.setDocument(doc)
        self.chosen = self.hovered = None
        self.marked = []
        self._paint()
        self.text.verticalScrollBar().setValue(0)
        self._show_details(None)

    def step(self, delta):
        self.show_chapter(*words.step_chapter(self.db.books, self.chapter.book_id,
                                              self.chapter.number, delta))

    def go(self, book, chapter, verse=None):
        """Show a chapter, with a verse (if given) at the top and marked."""
        if self.chapter is None or (book, chapter) != (self.chapter.book, self.chapter.number):
            self.show_chapter(book, chapter)
        if verse is None:
            return
        if verse not in self.verse_start:
            self.detail.setText(core.no_verse(self.chapter.book, self.chapter.number, verse))
            return
        self._mark(self.chapter.verse_pieces(verse))
        self._to_top(self.verse_start[verse])

    def show_words(self, word_ids):
        """Show the English for these Greek words: its chapter, the piece
        that translates the first one, and every piece marked."""
        pieces = self.db.bsb_pieces(word_ids)
        if not pieces:
            rows = self.db.words_by_id(word_ids)
            if rows:
                book, _bid, chapter, verse = rows[0][:4]
                self.go(book, chapter, verse)
                self.detail.setText(core.untranslated(rows[0], self.db.testament(rows[0][1])))
            return
        _piece, bid, chapter, _verse = pieces[0]
        self.go(self.db.books[bid - 1][1], chapter)
        self._mark([p[0] for p in pieces if p[1:3] == (bid, chapter)])
        self.choose(pieces[0][0])

    # ---- where things are ---------------------------------------------------------

    def piece_at(self, point):
        """The piece of English under a point of the text's viewport, or None
        (between words, past the end of a line, a verse number...)."""
        cursor = self.text.cursorForPosition(point)
        pos = cursor.position()
        for candidate in (pos, pos - 1):
            piece = self._piece_of(candidate)
            if piece is None:
                continue
            c = QTextCursor(self.text.document())
            c.setPosition(candidate)
            left = self.text.cursorRect(c)
            c.setPosition(candidate + 1)
            right = self.text.cursorRect(c)
            if right.top() != left.top():          # the line wraps after it
                right = left.translated(self.text.fontMetrics().averageCharWidth(), 0)
            if left.left() <= point.x() <= right.left() and \
                    left.top() <= point.y() <= left.bottom():
                return piece
        return None

    def _piece_of(self, pos):
        i = bisect.bisect_right(self.starts, pos) - 1
        if i >= 0 and self.ranges[i][0] <= pos < self.ranges[i][1]:
            return self.ranges[i][2]
        return None

    def _verse_at(self, point):
        pos = self.text.cursorForPosition(point).position()
        i = bisect.bisect_right(self.starts, pos) - 1
        if not self.ranges:
            return None
        piece = self.ranges[max(0, min(i, len(self.ranges) - 1))][2]
        if i < 0 or pos >= self.ranges[i][1]:     # a heading or verse number: the next piece's
            later = [r for r in self.ranges if r[0] >= pos]
            if later:
                piece = later[0][2]
        return self.chapter.pieces[piece][0]

    def _to_top(self, pos):
        c = QTextCursor(self.text.document())
        c.setPosition(pos)
        bar = self.text.verticalScrollBar()
        bar.setValue(bar.value() + self.text.cursorRect(c).top() - 8)

    def _see(self, pos):
        c = QTextCursor(self.text.document())
        c.setPosition(pos)
        rect = self.text.cursorRect(c)
        height = self.text.viewport().height()
        if rect.top() < 0 or rect.bottom() > height:
            bar = self.text.verticalScrollBar()
            bar.setValue(bar.value() + rect.top() - height // 3)

    # ---- choosing and marking ------------------------------------------------------

    def choose(self, piece, see=True):
        """Choose a piece of English (None for none): it's shown selected and
        its Greek words are listed below."""
        self.chosen = piece
        self._paint()
        if piece is not None and see:
            self._see(self.piece_span[piece][0])
        self._show_details(piece)

    def _mark(self, pieces, see=False):
        self.marked = list(pieces)
        self._paint()
        if see and pieces:
            self._see(self.piece_span[pieces[0]][0])

    def set_hover(self, piece):
        if self.text is None or piece == self.hovered:
            return
        self.hovered = piece
        self.text.viewport().setCursor(Qt.PointingHandCursor if piece is not None
                                       else Qt.IBeamCursor)
        self._paint()

    def _paint(self):
        """Draw the marks over the text: marked pieces, the chosen one, and
        the one under the mouse."""
        colors = themes.current()
        selections = []

        def add(piece, background=None, foreground=None, underline=False):
            span = self.piece_span.get(piece)
            if span is None:
                return
            sel = QTextEdit.ExtraSelection()
            c = QTextCursor(self.text.document())
            c.setPosition(span[0])
            c.setPosition(span[1], QTextCursor.KeepAnchor)
            sel.cursor = c
            if background is not None:
                sel.format.setBackground(background)
            if foreground is not None:
                sel.format.setForeground(foreground)
            if underline:
                sel.format.setFontUnderline(True)
            selections.append(sel)

        for piece in self.marked:
            add(piece, mix(colors["select"], colors["field"], 0.65), QColor(colors["field_fg"]))
        if self.chosen is not None:
            add(self.chosen, QColor(colors["select"]), QColor(colors["select_fg"]))
        if self.hovered is not None:
            add(self.hovered, underline=True)
        self.text.setExtraSelections(selections)

    def move(self, delta):
        if self.chapter and self.chapter.order:
            self.choose(core.next_piece(self.chapter.order, self.chosen, delta))

    def greek_selected(self, word_ids):
        if self.text is None:
            return
        pieces = self.db.bsb_pieces(word_ids) if word_ids else []
        self._mark([p[0] for p in pieces if p[1:3] == (self.chapter.book_id, self.chapter.number)],
                   see=True)

    # ---- the Hebrew or Greek words of the chosen piece --------------------------------

    def _show_details(self, piece):
        self.detail_ids = []
        if piece is None:
            self.detail.setText(self.hint)
            set_rows(self.details, [])
            self.btn_greek.setEnabled(False)
            self._fit_details([])
            return
        verse, english, word_ids = self.chapter.pieces[piece]
        rows = self.db.words_by_id(word_ids)
        self.detail.setText(core.describe(
            english, f"{self.chapter.book} {self.chapter.number}:{verse}", rows,
            self.chapter.testament))
        shown = core.detail_rows(rows)
        warning = themes.current()["warning"]
        set_rows(self.details, [values for values, _na, _id in shown],
                 foregrounds=[None if na else warning for _v, na, _id in shown])
        if self.chapter.testament == words.OT:      # Hebrew: to the right, larger
            big = hebrew_font(self.details.font())
            for c, (key, _t, _l) in enumerate(core.DETAILS):
                if key in HEBREW_COLUMNS:
                    for r in range(len(shown)):
                        item = self.details.item(r, c)
                        item.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                        item.setFont(big)
        self.detail_ids = [word_id for _v, _na, word_id in shown]
        self.btn_greek.setEnabled(bool(rows))
        self._fit_details([values for values, _na, _id in shown])

    def _fit_details(self, shown):
        fonts = {}                          # Hebrew columns: measured in their larger font
        if self.testament == words.OT:
            fonts = {i: hebrew_font(self.details.font()) for i, (key, _t, _l)
                     in enumerate(core.DETAILS) if key in HEBREW_COLUMNS}
        samples = []
        for i, (key, title, long) in enumerate(core.DETAILS):
            metrics = QFontMetricsF(fonts.get(i, self.details.font()))
            heading = core.HEADINGS.get(key, words.heading(key, title, self.testament))
            texts = [heading + "   "] + [v[i] for v in shown]
            if not self.app.narrow:         # a phone fits what's shown, to keep its width
                texts.append(long)
            samples.append(max(texts, key=metrics.horizontalAdvance))
        fit_columns(self.details, samples, fonts=fonts)

    def open_in_greek(self, word_ids=None):
        word_ids = word_ids or self.detail_ids
        if word_ids:
            GreekPanel.show_words(self.app, word_ids)

    # ---- menus ---------------------------------------------------------------------

    def _menu(self, point):
        piece = self.piece_at(point)
        if piece is not None:
            self.choose(piece, see=False)
        items = []
        if piece is not None and self.detail_ids:
            english = core.short(self.chapter.pieces[piece][1])
            items += [(f"Open “{english}” in Word Analysis", lambda: self.open_in_greek()),
                      None]
        if self.text.textCursor().hasSelection():
            items += [("Copy", self.text.copy), None]
        verse = self._verse_at(point)
        if verse is not None:
            items += reference_menu_items(
                self.app, [make_reference(self.chapter.book, self.chapter.number, verse)],
                ReaderPanel)
        if items:
            self._popup = popup_menu(self.text.viewport(), point, items)

    def _detail_menu(self, point):
        index = self.details.indexAt(point)
        if not index.isValid():
            return
        self.details.selectRow(index.row())
        word_id = self.detail_ids[index.row()]
        row = self.db.words_by_id([word_id])[0]
        items = [(f"{words.shown_word(row[4])} ({words.shown_word(row[9])}, "
                  f"{words.strongs_label(row[7])})", None), None,
                 (GREEK_BUTTON, lambda: self.open_in_greek([word_id]))]
        items += self.app.actions_for(STRONGS_KIND, row[7], exclude=ReaderPanel)
        self._popup = popup_menu(self.details.viewport(), point, items)

    # ---- the rest of a tool -----------------------------------------------------------

    def on_theme(self, colors):
        if self.text is not None and self.chapter is not None:
            state = self.save_state()
            self.load_state(state)

    def save_state(self):
        if self.text is None or self.chapter is None:
            return {}
        return {"book": self.chapter.book, "chapter": self.chapter.number,
                "chosen": self.chosen, "marked": list(self.marked),
                "top": self.text.verticalScrollBar().value(),
                "columns": shown_columns(self.details)}

    def load_state(self, state):
        if self.text is None or not state or state.get("book") not in self.db.book_by_name:
            return
        if self.app.narrow and state.get("columns"):
            show_columns(self.details, state["columns"])
        self.show_chapter(state["book"], int(state["chapter"]))
        self._mark([p for p in state.get("marked", []) if p in self.chapter.pieces])
        if state.get("chosen") in self.chapter.pieces:
            self.choose(state["chosen"], see=False)
        self.text.verticalScrollBar().setValue(state.get("top", 0))

