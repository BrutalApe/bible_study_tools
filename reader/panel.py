"""
panel.py - the Reader: a chapter of the Berean Standard Bible (BSB) to read,
with every piece of its English linked to the Greek words it translates.

  * click a word or phrase: the Greek words behind it are listed below the text
  * double-click it (or press Enter): the Greek tool opens with them selected
  * select words in the Greek tool: their English is marked here
  * right-click: actions on the verse (Add to notes, Highlight verse...)
  * Left / Right go from one piece of English to the next; Alt+Left /
    Alt+Right to the chapter before or after

The text and its links are in the Greek word database, when it was built
with the BSB's translation tables (greek_analysis_tool/build/parse_bsb.py).
Words the translators supplied to make the English read well, with no Greek
word behind them, are in italics.
"""

import os
import re
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

from first_run import checks
from first_run.window import DATABASE_MESSAGE, open_setup
from greek_analysis_tool.greek_analysis_tool import COLUMNS, DatabaseUnusable, WordDB, row_values
from greek_analysis_tool.panel import (STRONGS_KIND, WORD_KIND, WORDS_MESSAGE,
                                       GreekAnalysisPanel)
from shared.references import KIND, make_reference, reference_menu_items
from toolkit import themes
from toolkit.app import ToolPanel
from toolkit.blocks import (button_row, fit_columns, heading, label, mix_colors, popup_menu,
                            protect_dropdowns, table, table_font, text_area)

TRANSLATION = "Berean Standard Bible (public domain)"
BSB_TABLES = "https://bereanbible.com/bsb_tables.tsv"
HINT = ("Click a word to see the Greek behind it; double-click it to open the Greek "
        "tool there. Words in italics were supplied by the translators.")

# The Greek words' table below the text: the Greek tool's columns, but only
# the full grammar, and its English column named for what it is
DETAILS = [c for c in COLUMNS if c[0] != "grammar"]
HEADINGS = {"english": "Literal"}
SUPPLIED = re.compile(r"([\[\]{}])")      # the BSB's marks around supplied words


# How each BSB paragraph style looks (parse_bsb.PARAGRAPH_STYLES): its first
# line's indent and its wrapped lines' indent, in steps of three digits'
# width, and the space above it in pixels.
PARAGRAPH_LOOK = {
    "reg": (0, 0, 6),               # prose
    "tab1stline": (1, 0, 6),        # prose, its first line set in (letters)
    "indent1": (1, 2, 1),           # a poetry line
    "indent1stline": (1, 2, 8),     # a stanza's first line
    "indent2": (2, 3, 1),           # a poetry line set further in
    "list1": (1, 2, 1),
    "list1stline": (1, 2, 8),
}

class ReaderPanel(ToolPanel):
    title = "Reader"

    @staticmethod
    def has_bsb():
        """True if the word database is installed and has the BSB."""
        try:
            return GreekAnalysisPanel.database().has_bsb
        except (FileNotFoundError, DatabaseUnusable):
            return False

    @classmethod
    def register(cls, app):
        app.add_action(KIND, "Open in Reader", lambda ref: cls.open_reference(app, ref),
                       # New Testament books only, and only chapters that exist
                       when=lambda ref: cls.has_bsb() and
                       1 <= ref.ch1 <= GreekAnalysisPanel.chapters().get(ref.book, 0),
                       owner=cls)
        app.add_action(WORD_KIND, "Show its English in the Reader",
                       lambda word_id: cls.show_word(app, word_id),
                       when=lambda _word_id: cls.has_bsb(), owner=cls)

    @staticmethod
    def open_reference(app, ref):
        panel = app.show_tool(ReaderPanel)
        if panel.text:
            panel.go(ref.book, ref.ch1, ref.v1)

    @staticmethod
    def show_word(app, word_id):
        panel = app.show_tool(ReaderPanel)
        if panel.text:
            panel.show_words([word_id])

    # ---- building ------------------------------------------------------------

    def build(self):
        if not getattr(self, "_connected", False):
            # Once only: build() runs again when a database arrives
            self._connected = True
            self.app.subscribe(DATABASE_MESSAGE, self.database_arrived)
            self.app.subscribe(WORDS_MESSAGE, self.greek_selected)
            self.bind_key("<Alt-Left>", lambda: self.text and self.step(-1))
            self.bind_key("<Alt-Right>", lambda: self.text and self.step(1))
        self.text = None
        try:
            db = GreekAnalysisPanel.database()
        except (FileNotFoundError, DatabaseUnusable) as problem:
            self._explain(problem)
            return
        if not db.has_bsb:
            self._explain(None)
            return
        self.db = db
        self.books = {name: (bid, n) for bid, name, n in db.books}
        self.book, self.book_id, self.chapter = None, None, None
        self.pieces = {}        # piece id -> (verse, its English, word ids)
        self.order = []         # piece ids in reading order
        self.chosen = None      # the piece whose Greek words are listed
        self.hovered = None
        self.detail_ids = []    # the word id of each row of that list
        self._fonts()
        self._build_nav()
        self._build_details()
        self._build_text()
        self.show_chapter(db.books[0][1], 1)

    def _explain(self, problem):
        """No database, a damaged one, or one without the BSB: say so, and
        how to put it right, instead of the text."""
        box = ttk.Frame(self, padding=30)
        box.pack(anchor="n")
        if isinstance(problem, DatabaseUnusable):
            heading(box, "The Greek word database can't be read")
            label(box, "The Reader's text and links are in it, and the file is there, but "
                       f"it's damaged or incomplete ({problem.reason}). Setup can download "
                       "it again or build it from the source files.", wrap=520)
        elif problem is not None:
            heading(box, "The Greek word database isn't installed yet")
            label(box, "The Reader shows the Berean Standard Bible with every word linked "
                       "to the Greek word it translates. The text and links are in the "
                       "Greek word database: Setup can download it or build it from the "
                       "source files.", wrap=520)
        else:
            heading(box, "This Greek word database has no English text")
            label(box, "The Reader shows the Berean Standard Bible with every word linked "
                       "to the Greek word it translates, and this copy of the database was "
                       "built without it. To add it, save the BSB's translation tables, "
                       f"{BSB_TABLES} (85 MB, public domain), in "
                       f"{os.path.join(checks.GREEK, 'build', 'source')} with the STEPBible "
                       "files, then build the database again in Setup (Build from source "
                       "files).", wrap=520)
        button_row(box, [("Set up the database...", lambda: open_setup(self.app))])

    def _fonts(self):
        # Kept on self: Tk forgets a font as soon as Python no longer holds it
        self.font = themes.ui_font(12)
        self.font_italic = tkfont.Font(self, **self.font.actual())
        self.font_italic.configure(slant="italic")
        self.font_heading = themes.ui_font(12, bold=True)
        self.font_title = themes.ui_font(15, bold=True)
        self.font_verse = themes.ui_font(8)
        self.font_table = themes.ui_font(11)

    def _build_nav(self):
        nav = ttk.Frame(self)
        nav.pack(fill="x", pady=(0, 6))
        self.v_book, self.v_chapter = tk.StringVar(), tk.StringVar()
        ttk.Label(nav, text="Book:").pack(side="left")
        self.cb_book = ttk.Combobox(nav, textvariable=self.v_book, values=list(self.books),
                                    state="readonly", width=16)
        self.cb_book.pack(side="left", padx=(4, 12))
        ttk.Label(nav, text="Chapter:").pack(side="left")
        self.cb_chapter = ttk.Combobox(nav, textvariable=self.v_chapter, state="readonly",
                                       width=5)
        self.cb_chapter.pack(side="left", padx=(4, 6))
        protect_dropdowns(self.cb_book)
        self.btn_prev = ttk.Button(nav, text="◀ Prev", width=8, command=lambda: self.step(-1))
        self.btn_prev.pack(side="left", padx=2)
        self.btn_next = ttk.Button(nav, text="Next ▶", width=8, command=lambda: self.step(1))
        self.btn_next.pack(side="left", padx=2)
        ttk.Label(nav, text=TRANSLATION, style="Muted.TLabel").pack(side="right")
        self.cb_book.bind("<<ComboboxSelected>>",
                          lambda e: self.show_chapter(self.v_book.get(), 1))
        self.cb_chapter.bind("<<ComboboxSelected>>",
                             lambda e: self.show_chapter(self.book, int(self.v_chapter.get())))

    def _build_details(self):
        # Packed before the text, at the bottom, so the text gives up room
        # first when the window is small
        box = ttk.Frame(self)
        box.pack(side="bottom", fill="x", pady=(6, 0))
        top = ttk.Frame(box)
        top.pack(fill="x", pady=(0, 4))
        self.btn_greek = button_row(top, [("Open in the Greek tool", self.open_in_greek)],
                                    pack=False)["Open in the Greek tool"]
        self.btn_greek.master.pack(side="right", anchor="n")
        words = ttk.Frame(top)          # its own frame: it wraps at the width left
        words.pack(side="left", fill="x", expand=True)
        self.v_detail = label(words, HINT, wrap="fit")
        style = ttk.Style(self)
        style.configure("Reader.Treeview", font=self.font_table,
                        rowheight=self.font_table.metrics("linespace") + 6)
        self.details = table(box, [(HEADINGS.get(key, title), 60) for key, title, _ in DETAILS],
                             height=4)
        self.details.configure(style="Reader.Treeview")
        self.details.bind("<Double-1>", self._detail_double_click)
        self.details.bind("<Button-3>", self._detail_menu)
        self._fit_details([])

    def _build_text(self):
        t = self.text = text_area(self, height=12, readonly=True, wrap="word", width=60)
        t.configure(font=self.font, padx=12, pady=8, spacing1=6, spacing2=2, cursor="arrow",
                    takefocus=1, undo=False)
        t.tag_configure("title", font=self.font_title, spacing3=6)
        t.tag_configure("heading", font=self.font_heading, spacing1=16, spacing3=2)
        t.tag_configure("verse", font=self.font_verse,
                        offset=max(2, self.font.metrics("ascent") // 3))
        t.tag_configure("supplied", font=self.font_italic)
        t.tag_configure("hover", underline=True)
        # How the BSB sets each paragraph (parse_bsb.PARAGRAPH_STYLES): poetry
        # and list lines indented, with the rest of a line that wraps further
        # in, and close together but for a stanza's first line, as printed.
        step = self.font.measure("0") * 3
        for style, (first, rest, above) in PARAGRAPH_LOOK.items():
            t.tag_configure(f"para_{style}", lmargin1=first * step, lmargin2=rest * step,
                            spacing1=above)
        for tag in ("marked", "chosen", "sel"):       # each drawn over the ones before
            t.tag_configure(tag)                      # (colored in on_theme)
            t.tag_raise(tag)
        t.bind("<Button-1>", self._click)
        t.bind("<Double-1>", self._double_click)
        t.bind("<Motion>", self._hover)
        t.bind("<Leave>", lambda e: self._set_hover(None))
        t.bind("<Button-3>", self._menu)
        t.bind("<Left>", lambda e: self._move(-1))
        t.bind("<Right>", lambda e: self._move(1))
        for key in ("<Return>", "<KP_Enter>"):
            t.bind(key, lambda e: self.open_in_greek() or "break")

    # ---- showing a chapter ---------------------------------------------------

    def show_chapter(self, book, chapter):
        bid, n = self.books[book]
        chapter = min(max(1, chapter), n)
        self.book, self.book_id, self.chapter = book, bid, chapter
        self.v_book.set(book)
        self.cb_chapter["values"] = [str(i) for i in range(1, n + 1)]
        self.v_chapter.set(str(chapter))
        first, last = self.db.books[0], self.db.books[-1]
        self.btn_prev.state(["!disabled"] if (bid, chapter) != (first[0], 1) else ["disabled"])
        self.btn_next.state(["!disabled"] if (bid, chapter) != (last[0], last[2])
                            else ["disabled"])
        t = self.text
        t.configure(state="normal")
        t.delete("1.0", "end")
        self.pieces.clear()
        self.order.clear()
        self.chosen = self.hovered = None
        t.insert("end", f"{book} {chapter}", "title")
        last_verse, last_after, supplied, style = None, "", False, "reg"
        for piece, verse, head, para, before, text, after, word_ids in \
                self.db.bsb_chapter(bid, chapter):
            if head:
                t.insert("end", "\n")
                t.insert("end", head, "heading")
            style = para or style       # how this paragraph is set (indents)
            line = f"para_{style}"
            # A new line for a heading or paragraph, else a space between
            # pieces (but none after a dash: the BSB closes them up)
            if head or para or last_verse is None:
                t.insert("end", "\n", line)
            elif not last_after.endswith(("—", "–")):
                t.insert("end", " ", line)
            last_after = after
            if verse != last_verse:
                t.insert("end", str(verse), ("verse", f"v{verse}", line))
                last_verse = verse
            tags = ("piece", f"bsb{piece}", line)
            t.insert("end", before, tags)
            for part in SUPPLIED.split(text):
                if part in ("[", "{", "]", "}"):
                    supplied = part in "[{"
                elif part:
                    t.insert("end", part, tags + (("supplied",) if supplied else ()))
            t.insert("end", after, tags)
            self.pieces[piece] = (verse, SUPPLIED.sub("", text), word_ids)
            self.order.append(piece)
        t.configure(state="disabled")
        t.yview_moveto(0)
        self._show_details(None)

    def step(self, delta):
        bid, chapter = self.book_id, self.chapter + delta
        books = self.db.books
        if chapter < 1 and bid > books[0][0]:
            bid -= 1
            chapter = books[bid - 1][2]
        elif chapter > books[bid - 1][2] and bid < books[-1][0]:
            bid, chapter = bid + 1, 1
        self.show_chapter(books[bid - 1][1], chapter)

    def go(self, book, chapter, verse=None):
        """Show a chapter, with a verse (if given) at the top and marked."""
        if (book, chapter) != (self.book, self.chapter):
            self.show_chapter(book, chapter)
        if verse is None:
            return
        start = self.text.tag_ranges(f"v{verse}")
        if not start:
            self.v_detail.set(f"There is no verse {verse} in {self.book} {self.chapter} "
                              "in the BSB.")
            return
        self._mark([p for p in self.order if self.pieces[p][0] == verse])
        self._to_top(start[0])

    def show_words(self, word_ids):
        """Show the English for these Greek words: its chapter, the piece
        that translates the first one chosen, and every piece marked."""
        pieces = self.db.bsb_pieces(word_ids)
        if not pieces:
            rows = self.db.words_by_id(word_ids)
            if rows:
                book, _bid, chapter, verse = rows[0][:4]
                self.go(book, chapter, verse)
                self.v_detail.set(f"{rows[0][4]} ({book} {chapter}:{verse}) has no English "
                                  "of its own in the BSB: it's left untranslated (as the "
                                  "Greek article often is), or the BSB's Greek text "
                                  "doesn't have it.")
            return
        _piece, bid, chapter, _verse = pieces[0]
        self.go(self.db.books[bid - 1][1], chapter)
        self._mark([p[0] for p in pieces if p[1:3] == (bid, chapter)])
        self.choose(pieces[0][0])

    # ---- choosing a piece of English -----------------------------------------

    def _piece_at(self, event):
        """The piece of English under the mouse, or None (between words, past
        the end of a line, a verse number...)."""
        t = self.text
        index = t.index(f"@{event.x},{event.y}")
        box = t.bbox(index)
        if not box or not (box[0] <= event.x <= box[0] + box[2]
                           and box[1] <= event.y <= box[1] + box[3]):
            return None
        return self._piece_tag(index)

    def _piece_tag(self, index):
        for tag in self.text.tag_names(index):
            if tag.startswith("bsb"):
                return int(tag[3:])
        return None

    def _verse_at(self, index):
        """The verse a place in the text belongs to: its piece's, or the one
        after it (a heading, a verse number), or before it (the end)."""
        piece = self._piece_tag(index)
        if piece is None:
            found = (self.text.tag_nextrange("piece", index)
                     or self.text.tag_prevrange("piece", index))
            piece = self._piece_tag(found[0]) if found else None
        return self.pieces[piece][0] if piece is not None else None

    def choose(self, piece, see=True):
        """Choose a piece of English (None for none): it's shown selected and
        its Greek words are listed below."""
        t = self.text
        t.tag_remove("chosen", "1.0", "end")
        self.chosen = piece
        if piece is not None:
            ranges = t.tag_ranges(f"bsb{piece}")
            t.tag_add("chosen", ranges[0], ranges[-1])
            if see:
                t.see(ranges[0])
        self._show_details(piece)

    def _show_details(self, piece):
        tree = self.details
        tree.delete(*tree.get_children())
        self.detail_ids = []
        if piece is None:
            self.v_detail.set(HINT)
            self.btn_greek.state(["disabled"])
            self._fit_details([])
            return
        verse, english, word_ids = self.pieces[piece]
        rows = self.db.words_by_id(word_ids)
        ref = f"{self.book} {self.chapter}:{verse}"
        if rows:
            these = "this Greek word" if len(rows) == 1 else f"these {len(rows)} Greek words"
            self.v_detail.set(f"“{english}” ({ref}) translates {these}.")
        else:
            self.v_detail.set(f"“{english}” ({ref}) isn't linked to a Greek word: the BSB "
                              "translates a word here that STEPBible's Greek text doesn't "
                              "have, or has differently.")
        keys = [c[0] for c in COLUMNS]
        shown = []
        for row in rows:
            values = dict(zip(keys, row_values(row)))
            shown.append([values[key] for key, _title, _long in DETAILS])
            tree.insert("", "end", values=shown[-1], tags=() if row[12] else ("nonna",))
            self.detail_ids.append(row[WordDB.ID])
        self.btn_greek.state(["!disabled"] if rows else ["disabled"])
        self._fit_details(shown)

    def _fit_details(self, shown):
        """Each column as wide as its heading, a long value and what it shows."""
        font = table_font(self.details)
        samples = []
        for i, (key, title, long) in enumerate(DETAILS):
            texts = [HEADINGS.get(key, title) + "   ", long] + [values[i] for values in shown]
            samples.append(max(texts, key=font.measure))
        fit_columns(self.details, samples)
        self.details.column(self.details.cget("columns")[-1], stretch=True)

    def _move(self, delta):
        if self.order:
            if self.chosen is None:
                index = 0 if delta > 0 else len(self.order) - 1
            else:
                index = min(max(0, self.order.index(self.chosen) + delta), len(self.order) - 1)
            self.choose(self.order[index])
        return "break"

    def open_in_greek(self, word_ids=None):
        """Open the Greek tool with the chosen piece's words (or these) selected."""
        word_ids = word_ids or self.detail_ids
        if word_ids:
            GreekAnalysisPanel.show_words(self.app, word_ids)

    # ---- marking the English of words selected in the Greek tool --------------

    def greek_selected(self, word_ids):
        if not self.winfo_exists() or self.text is None:
            return
        pieces = self.db.bsb_pieces(word_ids) if word_ids else []
        self._mark([p[0] for p in pieces if p[1:3] == (self.book_id, self.chapter)],
                   see=True)

    def _mark(self, pieces, see=False):
        t = self.text
        t.tag_remove("marked", "1.0", "end")
        for piece in pieces:
            ranges = t.tag_ranges(f"bsb{piece}")
            t.tag_add("marked", ranges[0], ranges[-1])
        if see and pieces:
            t.see(t.tag_ranges(f"bsb{pieces[0]}")[0])

    def _to_top(self, index):
        """Scroll so the line with index is at the top (where it fits)."""
        self.text.yview(index)

    # ---- mouse and menus ---------------------------------------------------------

    def _click(self, event):
        self.text.focus_set()
        piece = self._piece_at(event)
        if piece is not None:
            self.choose(piece, see=False)

    def _double_click(self, event):
        piece = self._piece_at(event)
        if piece is not None:
            self.choose(piece, see=False)
            self.open_in_greek()
        return "break"          # not Tk's own double-click (selecting a word)

    def _hover(self, event):
        self._set_hover(self._piece_at(event))

    def _set_hover(self, piece):
        if piece == self.hovered or self.text is None:
            return
        t = self.text
        t.tag_remove("hover", "1.0", "end")
        self.hovered = piece
        if piece is not None:
            ranges = t.tag_ranges(f"bsb{piece}")
            t.tag_add("hover", ranges[0], ranges[-1])
        t.configure(cursor="hand2" if piece is not None else "arrow")

    def _menu(self, event):
        t = self.text
        piece = self._piece_at(event)
        if piece is not None:
            self.choose(piece, see=False)
        items = []
        if piece is not None and self.detail_ids:
            english = self.pieces[piece][1]
            if len(english) > 30:
                english = english[:29] + "…"
            items += [(f"Open “{english}” in the Greek tool", self.open_in_greek), None]
        if t.tag_ranges("sel"):
            items += [("Copy", lambda: t.event_generate("<<Copy>>")), None]
        verse = self._verse_at(t.index(f"@{event.x},{event.y}"))
        if verse is not None:
            items += reference_menu_items(
                self.app, [make_reference(self.book, self.chapter, verse)], ReaderPanel)
        if items:
            popup_menu(event, items)

    def _detail_double_click(self, event):
        item = self.details.identify_row(event.y)
        if item:
            self.open_in_greek([self.detail_ids[self.details.index(item)]])

    def _detail_menu(self, event):
        item = self.details.identify_row(event.y)
        if not item:
            return
        self.details.selection_set(item)
        word_id = self.detail_ids[self.details.index(item)]
        row = self.db.words_by_id([word_id])[0]
        items = [(f"{row[4]} ({row[9]}, G{row[7]})", None), None,
                 ("Open in the Greek tool", lambda: self.open_in_greek([word_id]))]
        items += self.app.actions_for(STRONGS_KIND, row[7], exclude=ReaderPanel)
        popup_menu(event, items)

    # ---- the rest of a tool -----------------------------------------------------------

    def database_arrived(self):
        """Setup installed a database (the first, or a new one): build the
        Reader again with it, showing the same chapter."""
        if not self.winfo_exists():
            return
        state = self.save_state()
        for child in self.winfo_children():
            child.destroy()
        self.build()
        self.on_theme(themes.current())
        self.load_state(state)

    def on_theme(self, colors):
        if self.text is None:
            return
        t = self.text
        t.tag_configure("chosen", background=colors["select"], foreground=colors["select_fg"])
        t.tag_configure("marked", background=mix_colors(colors["select"], colors["field"], 0.65),
                        foreground=colors["field_fg"])
        t.tag_configure("verse", foreground=colors["muted"])
        self.details.tag_configure("nonna", foreground=colors["warning"])

    def save_state(self):
        if self.text is None:
            return {}
        return {"book": self.book, "chapter": self.chapter, "chosen": self.chosen,
                "top": self.text.yview()[0]}

    def load_state(self, state):
        if self.text is None or not state or state.get("book") not in self.books:
            return
        self.show_chapter(state["book"], int(state["chapter"]))
        if state.get("chosen") in self.pieces:
            self.choose(state["chosen"], see=False)
        self.text.update_idletasks()
        self.text.yview_moveto(state.get("top", 0))
