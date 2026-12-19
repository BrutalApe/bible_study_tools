"""Greek Analysis Tool: browse and search every word of the Greek New Testament.

Pick a book and chapter to see each Greek word with its transliteration, English,
Strong's number, dictionary form and grammar. Search a chapter or the whole NT.

Data: STEPBible.org / Tyndale House TAGNT, CC BY 4.0 (bundled as data/nt.sqlite,
built by build/build_db.py).
"""
import heapq
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path

APP_NAME = "Greek Analysis Tool"
MAX_RESULTS = 2000   # rows shown for a whole-NT search; the Treeview gets slow beyond this

# (column key, heading, a long value) for the word table. Each column is as
# wide as its heading, its long value and the longest text it shows, measured
# in the table's font (GreekView.fit_columns), so nothing is cut off whatever
# the font, screen or chapter.
COLUMNS = [
    ("ref", "Ref", "28:20"), ("greek", "Greek", "ἐξεπλήσσοντο"),
    ("translit", "Translit", "exeplēssonto"), ("english", "English", "they were amazed"),
    ("strongs", "Strong's", "G1537+G4012"), ("strongs_gloss", "Gloss", "to amaze, be astonished"),
    ("lemma", "Dictionary form", "ἐκπλήσσω"), ("grammar", "Grammar", "V-IPI-3P"),
    ("grammar_full", "Grammar (full)", "Verb, Imperfect, Passive, Indicative, 3rd, Plural"),
]
REF_WITH_BOOK = "2 Thessalonians 28:20"   # the Ref column's long value in a whole-NT list
STRETCH = "grammar_full"                  # the column that takes any spare width

# Search field label -> how to match it
SEARCH_FIELDS = ["Any field", "Greek", "Dictionary form", "English", "Strong's number", "Gloss", "Grammar"]


def system_font(size, bold=False):
    """The system's normal font (TkDefaultFont: Segoe UI on Windows) at this
    size. Never a font named by family, which only some systems have. (A host
    with fonts of its own, like Bible Study's toolkit, passes those instead.)"""
    from tkinter import font as tkfont
    font = tkfont.nametofont("TkDefaultFont").copy()
    font.configure(size=size, weight="bold" if bold else "normal")
    return font


def open_read_only(path):
    """Open an SQLite file read-only, whatever its name. In SQLite's "file:"
    names, #, ? and % mean something (a folder called "Study #2" would end
    the name at the #, and a different file would be opened), so they're
    written as %23, %3f and %25. The rest, backslashes and network paths
    included, is passed as it is."""
    name = str(path).replace("%", "%25").replace("?", "%3f").replace("#", "%23")
    return sqlite3.connect(f"file:{name}?mode=ro", uri=True)


class DatabaseUnusable(Exception):
    """The word database file is there but can't be used: damaged, cut
    short, or not a word database at all. reason is SQLite's own words."""

    def __init__(self, path, reason):
        super().__init__(f"The word database at {path} can't be read ({reason}). To replace "
                         "it, start Bible Study and choose Tools > Setup..., or run "
                         "build/build_db.py.")
        self.reason = reason


def resource_path(rel):
    """Path to a bundled file, both when run as a script and from a PyInstaller build."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel


def plain(s):
    """Same folding as build_db.plain: lowercase, no accents or punctuation, final sigma folded."""
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c)[0] in "LN" or c == " ")
    return unicodedata.normalize("NFC", s).lower().replace("ς", "σ")


class WordDB:
    """Read-only access to the bundled word database. No GUI code, so it can be tested alone."""

    WORD_COLS = ("b.name, w.book_id, w.chapter, w.verse, w.greek, w.translit, w.english, w.strongs, "
                 "w.strongs_gloss, w.lemma, w.grammar, w.grammar_full, w.in_na, w.word_num, "
                 "w.greek_plain, w.id")
    ID = 15             # where w.id is in a row
    BATCH = 500         # ids per query: older SQLite allows only 999 values in one

    def __init__(self, path=None):
        path = Path(path or resource_path("data/nt.sqlite"))
        if not path.exists():
            raise FileNotFoundError(
                f"Word database not found at {path}. To get it, start Bible Study "
                "(Start Bible Study.bat) and choose Tools > Setup..., or run build/build_db.py.")
        # Copy the whole database into memory: searches scan every word, and memory is much faster
        # than disk (especially a PyInstaller one-file build, which runs from a temp folder).
        try:
            disk = open_read_only(path)
            try:
                self.db = sqlite3.connect(":memory:")
                disk.backup(self.db)
            finally:
                disk.close()
            self.books = self.db.execute("SELECT id, name, chapters FROM books ORDER BY id").fetchall()
            self.meta = dict(self.db.execute("SELECT key, value FROM meta"))
            # The Berean Standard Bible and its links to the words, if the
            # database was built with them (build/parse_bsb.py)
            self.has_bsb = self.db.execute(
                "SELECT count(*) FROM sqlite_master WHERE type = 'table' "
                "AND name IN ('bsb_words', 'bsb_links')").fetchone()[0] == 2
            # How each paragraph is set (poetry, lists): databases built
            # before it was kept have every paragraph as prose
            self.bsb_styles = self.has_bsb and "style" in [
                row[1] for row in self.db.execute("PRAGMA table_info(bsb_words)")]
            # Every column the screen shows is there (a word, if any, can be read).
            self.db.execute(f"SELECT {self.WORD_COLS} FROM words w JOIN books b "
                            "ON b.id = w.book_id LIMIT 1").fetchall()
        except sqlite3.Error as e:          # damaged, cut short, or another kind of file
            raise DatabaseUnusable(path, e) from e
        if not self.books:
            raise DatabaseUnusable(path, "it has no books")

    def has_verse(self, book_id, chapter, verse, include_non_na=False):
        """True if the verse has any words (only Nestle-Aland ones unless
        include_non_na)."""
        sql = "SELECT 1 FROM words WHERE book_id = ? AND chapter = ? AND verse = ?"
        if not include_non_na:
            sql += " AND in_na = 1"
        return self.db.execute(sql + " LIMIT 1", (book_id, chapter, verse)).fetchone() is not None

    def chapter(self, book_id, chapter, include_non_na=False):
        sql = (f"SELECT {self.WORD_COLS} FROM words w JOIN books b ON b.id = w.book_id "
               "WHERE w.book_id = ? AND w.chapter = ?")
        if not include_non_na:
            sql += " AND w.in_na = 1"
        return self.db.execute(sql + " ORDER BY w.verse, w.word_num", (book_id, chapter)).fetchall()

    def words_by_id(self, ids):
        """The words with these ids (rows as chapter() gives them), in text order."""
        rows = []
        for chunk in self._batches(ids):
            rows += self.db.execute(
                f"SELECT {self.WORD_COLS} FROM words w JOIN books b ON b.id = w.book_id "
                f"WHERE w.id IN ({', '.join('?' * len(chunk))})", chunk).fetchall()
        return sorted(rows, key=lambda row: row[self.ID])

    def _batches(self, ids):
        ids = sorted(set(ids))
        return [ids[i:i + self.BATCH] for i in range(0, len(ids), self.BATCH)]

    # ---- the Berean Standard Bible (only when has_bsb) --------------------

    def bsb_chapter(self, book_id, chapter):
        """A chapter of the BSB in reading order, one row per piece of English:
        (piece id, verse, heading, paragraph, before, text, after, word ids).
        A heading or new paragraph starts before the piece: paragraph is how
        it's set (parse_bsb.PARAGRAPH_STYLES: "reg" for prose, "indent1" for
        a poetry line...), "" if the piece doesn't start one. Text keeps the
        BSB's [supplied] and {implied} marks; word ids are the words it
        translates, in text order (none for the few the build couldn't link)."""
        links = {}
        for bsb_id, word_id in self.db.execute(
                "SELECT l.bsb_id, l.word_id FROM bsb_links l JOIN bsb_words p ON p.id = l.bsb_id "
                "WHERE p.book_id = ? AND p.chapter = ? ORDER BY l.word_id", (book_id, chapter)):
            links.setdefault(bsb_id, []).append(word_id)
        return [row + (links.get(row[0], []),) for row in self.db.execute(
            "SELECT id, verse, heading, CASE WHEN para THEN "
            + ("COALESCE(NULLIF(style, ''), 'reg')" if self.bsb_styles else "'reg'")
            + " ELSE '' END, before, text, after FROM bsb_words "
            "WHERE book_id = ? AND chapter = ? ORDER BY id", (book_id, chapter))]

    def bsb_pieces(self, word_ids):
        """The BSB pieces that translate these words: (piece id, book_id,
        chapter, verse), in reading order, but the one that translates the
        first word itself (not just with its neighbour's English) first."""
        found = {}
        for chunk in self._batches(word_ids):
            for row in self.db.execute(
                    "SELECT p.id, p.book_id, p.chapter, p.verse, l.merged, l.word_id "
                    "FROM bsb_links l JOIN bsb_words p ON p.id = l.bsb_id "
                    f"WHERE l.word_id IN ({', '.join('?' * len(chunk))})", chunk):
                key = (row[5], row[4], row[0])      # first word, its own English, reading order
                if row[0] not in found or key < found[row[0]][0]:
                    found[row[0]] = (key, row[:4])
        ranked = sorted(found.values())
        return [piece for _key, piece in ranked[:1]] + sorted(piece for _k, piece in ranked[1:])

    def search(self, text, field, book_id=None, chapter=None, include_non_na=False,
               limit=MAX_RESULTS, only=None):
        """Return (rows, total_matches). With book_id/chapter, searches only that chapter.

        only (optional) keeps just these words, e.g. highlighted ones:
            {"verses": [(book_id, ch, v)], "words": [(book_id, ch, v, word_num)],
             "strongs": ["26", ...], "forms": ["υιον", ...],
             "grammar": [("5207", "N-ASM"), ...]}
        """
        text = text.strip()
        where, args = [], []
        if book_id is not None:
            where.append("w.book_id = ? AND w.chapter = ?")
            args += [book_id, chapter]
        if not include_non_na:
            where.append("w.in_na = 1")
        if only is not None:
            cond, oargs = self._only(only)
            where.append(cond)
            args += oargs
        if text:
            cond, cargs = self._match(text, field)
            where.append(cond)
            args += cargs
        clause = " WHERE " + " AND ".join(where) if where else ""
        base = f"FROM words w JOIN books b ON b.id = w.book_id{clause}"
        # w.id is already in canonical book/chapter/verse/word order, so no sort is needed
        rows = self.db.execute(f"SELECT {self.WORD_COLS} {base} ORDER BY w.id LIMIT ?",
                               args + [limit + 1]).fetchall()
        if len(rows) <= limit:
            return rows, len(rows)
        total = self.db.execute(f"SELECT COUNT(*) {base}", args).fetchone()[0]
        return rows[:limit], total

    @staticmethod
    def _only(only):
        """SQL condition for search(only=...). Uses IN (VALUES ...) rather than
        a long chain of ORs, which SQLite limits to about 1000 terms."""
        conds, args = [], []
        for key, columns in (("verses", "w.book_id, w.chapter, w.verse"),
                             ("words", "w.book_id, w.chapter, w.verse, w.word_num"),
                             ("grammar", "w.strongs, w.grammar")):
            groups = only.get(key) or []
            if groups:
                marks = "(" + ", ".join("?" * len(groups[0])) + ")"
                conds.append(f"({columns}) IN (VALUES {', '.join([marks] * len(groups))})")
                args += [value for group in groups for value in group]
        for key, column in (("strongs", "w.strongs"), ("forms", "w.greek_plain")):
            values = only.get(key) or []
            if values:
                conds.append(f"{column} IN ({', '.join('?' * len(values))})")
                args += list(values)
        return ("(" + " OR ".join(conds) + ")" if conds else "0"), args

    @staticmethod
    def _match(text, field):
        # SQLite's LIKE already ignores case for ASCII letters. In LIKE, % and _
        # are wildcards, so typed ones are escaped to mean themselves ("\%").
        def contains(s):
            return "%" + s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        like = contains(text.lower())
        folded = plain(text).strip()        # Greek/transliteration form: letters only
        pl = contains(folded) if folded else None
        num = text.upper().lstrip("G").lstrip("0")
        if field == "Any field" and re.fullmatch(r"[gG]?\d+", text):
            field = "Strong's number"   # a bare number means a Strong's number, matched exactly
        if field in ("Greek", "Dictionary form") and pl is None:
            return "0", []              # no letters to look for (e.g. only "%"): no match
        if field == "Greek":
            return ("(w.greek_plain LIKE ? ESCAPE '\\' OR w.translit_plain LIKE ? ESCAPE '\\')",
                    [pl, pl])
        if field == "Dictionary form":
            return "w.lemma_plain LIKE ? ESCAPE '\\'", [pl]
        if field == "English":
            return "w.english LIKE ? ESCAPE '\\'", [like]
        if field == "Strong's number":
            # exact number; compound words store e.g. "1473+2532"
            if not re.fullmatch(r"\d+(\+\d+)*", num):
                return "0", []
            return ("(w.strongs = ? OR w.strongs LIKE ? OR w.strongs LIKE ? OR w.strongs LIKE ?)",
                    [num, f"{num}+%", f"%+{num}", f"%+{num}+%"])
        if field == "Gloss":
            return "w.strongs_gloss LIKE ? ESCAPE '\\'", [like]
        if field == "Grammar":
            return ("(w.grammar LIKE ? ESCAPE '\\' OR w.grammar_full LIKE ? ESCAPE '\\')",
                    [like, like])
        # Any field: one pre-joined column holding every field (see build_db.search_all)
        if pl is None:
            return "w.search_all LIKE ? ESCAPE '\\'", [like]
        return ("(w.search_all LIKE ? ESCAPE '\\' OR w.search_all LIKE ? ESCAPE '\\')",
                [like, pl])


def row_values(row):
    """DB row -> values in COLUMNS order."""
    name, _book_id, ch, vs, greek, translit, english, strongs, gloss, lemma, gram, gram_full = row[:12]
    return (f"{ch}:{vs}", greek, translit, english, f"G{strongs.replace('+', '+G')}" if strongs else "",
            gloss, lemma, gram, gram_full)


class GreekView:
    """The word browser as a reusable piece of screen.

    It builds everything inside `parent` (any Frame), so the same code runs in
    its own window (run_gui below) or as a tab in the Bible Study program
    (panel.py). It never creates a Tk() window or calls mainloop().

    fonts: (row font, heading font) for the table; the system's own font,
    a little bigger, if None. Colors come from the host: set_colors(), and
    the named styles "Greek.Treeview", "Greek.Treeview.Heading",
    "Muted.TLabel" and "Warning.TLabel" (run_gui sets them for its window).

    Hooks a host program can set:
      on_row_menu(event, (book, chapter, verse))  right-click on a word row
                                                  (selected_word() has the word)
      on_select(word_ids)    the selected rows changed: their words' ids
                             (WordDB.words_by_id), [] when none is selected

    Optional highlights: a host calls enable_highlights(source) to color
    rows and add a "Highlight" filter. source must have:
      word_colors(book, chapter, verse, word_num, strongs, form, grammar)
            -> [color, ...]  the colors that apply to a word; the first is shown
            (form: the word as written, folded by plain(); grammar: e.g. "N-ASM")
      filter_choices() -> ["All words", ...]   the filter's choices
      filter_targets(index) -> the words to keep for choice number index (> 0):
            {"verses": [(book, ch, v)], "words": [(book, ch, v, word_num)],
             "strongs": ["26", ...], "forms": ["υιον", ...],
             "grammar": [("5207", "N-ASM"), ...]}   (book = book name)
    and set_highlight_colors({color: background}) sets the row colors.
    """

    def __init__(self, parent, db, fonts=None):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk = tk, ttk
        self.parent, self.db = parent, db
        self.on_row_menu = None
        self.on_select = None
        self.highlights = None   # see enable_highlights()
        self.cb_highlight = None
        self._style(fonts)

        self.book_names = [name for _id, name, _n in db.books]
        self.book_by_name = {name: (bid, n) for bid, name, n in db.books}

        # --- state
        self.v_book = tk.StringVar(value=self.book_names[0])
        self.v_chapter = tk.StringVar(value="1")
        self.v_search = tk.StringVar()
        self.v_field = tk.StringVar(value=SEARCH_FIELDS[0])
        self.v_scope = tk.StringVar(value="chapter")
        self.v_non_na = tk.BooleanVar(value=False)
        self.v_status = tk.StringVar()
        self.row_refs = {}   # tree item id -> (book name, chapter, verse) for jump-to
        self.row_data = {}   # tree item id -> the word's database row
        self.pending = None  # id of a delayed refresh

        self._build()
        self.set_chapters()
        self.refresh()

    def _style(self, fonts):
        # Named styles ("Greek.Treeview") only change this table, not every
        # table in a program that has several tools. Kept on self: Tk forgets
        # a font as soon as Python no longer holds it.
        self.row_font, self.heading_font = fonts or (system_font(11),
                                                     system_font(10, bold=True))
        style = self.ttk.Style()
        # Rows as tall as the font needs: a fixed height cuts the text off on
        # a high-DPI screen, where fonts grow with the scaling.
        style.configure("Greek.Treeview", font=self.row_font,
                        rowheight=self.row_font.metrics("linespace") + 6)
        style.configure("Greek.Treeview.Heading", font=self.heading_font)

    def _build(self):
        ttk, parent = self.ttk, self.parent

        # --- navigation bar
        nav = ttk.Frame(parent, padding=(10, 10, 10, 4))
        nav.pack(fill="x")
        ttk.Label(nav, text="Book:").pack(side="left")
        self.cb_book = ttk.Combobox(nav, textvariable=self.v_book, values=self.book_names,
                                    state="readonly", width=18)
        self.cb_book.pack(side="left", padx=(4, 12))
        ttk.Label(nav, text="Chapter:").pack(side="left")
        self.cb_chapter = ttk.Combobox(nav, textvariable=self.v_chapter, state="readonly", width=5)
        self.cb_chapter.pack(side="left", padx=(4, 6))
        self.btn_prev = ttk.Button(nav, text="◀ Prev", width=8, command=lambda: self.step(-1))
        self.btn_prev.pack(side="left", padx=2)
        self.btn_next = ttk.Button(nav, text="Next ▶", width=8, command=lambda: self.step(1))
        self.btn_next.pack(side="left", padx=2)
        ttk.Checkbutton(nav, text="Include words not in Nestle-Aland (TR / other editions)",
                        variable=self.v_non_na).pack(side="left", padx=(20, 0))
        ttk.Button(nav, text="About", command=self.show_about).pack(side="right")

        # --- search bar
        sbar = self.sbar = ttk.Frame(parent, padding=(10, 4, 10, 4))
        sbar.pack(fill="x")
        ttk.Label(sbar, text="Search:").pack(side="left")
        self.entry = ttk.Entry(sbar, textvariable=self.v_search, width=28)
        self.entry.pack(side="left", padx=(4, 12))
        ttk.Label(sbar, text="in").pack(side="left")
        ttk.Combobox(sbar, textvariable=self.v_field, values=SEARCH_FIELDS, state="readonly",
                     width=16).pack(side="left", padx=(4, 12))
        ttk.Radiobutton(sbar, text="This chapter", value="chapter",
                        variable=self.v_scope).pack(side="left")
        ttk.Radiobutton(sbar, text="Whole New Testament", value="nt",
                        variable=self.v_scope).pack(side="left", padx=(6, 0))
        ttk.Button(sbar, text="Clear",
                   command=lambda: self.v_search.set("")).pack(side="left", padx=(12, 0))

        # --- status bar (packed before the table so it keeps its place)
        status = ttk.Frame(parent, padding=(10, 4, 10, 8))
        status.pack(side="bottom", fill="x")
        ttk.Label(status, textvariable=self.v_status).pack(side="left")
        self.lbl_credit = ttk.Label(status, text="Data: STEPBible.org / Tyndale House, CC BY 4.0",
                                    style="Muted.TLabel")
        self.lbl_credit.pack(side="right")
        # In the theme's warning color, like the words it explains
        self.lbl_nonna = ttk.Label(status, text="Brown text = not in Nestle-Aland   ",
                                   style="Warning.TLabel")
        self.lbl_nonna.pack(side="right")

        # --- table
        frame = ttk.Frame(parent, padding=(10, 4, 10, 0))
        frame.pack(fill="both", expand=True)
        keys = [c[0] for c in COLUMNS]
        tree = self.tree = ttk.Treeview(frame, columns=keys, show="headings",
                                        style="Greek.Treeview")
        for key, heading, _long in COLUMNS:
            tree.heading(key, text=heading)
            tree.column(key, anchor="w", stretch=(key == STRETCH))
        ysb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        xsb = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)
        tree.grid(row=0, column=0, sticky="nsew")
        ysb.grid(row=0, column=1, sticky="ns")
        xsb.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.fit_columns([], show_book=False)

        # --- behaviour
        self.cb_book.bind("<<ComboboxSelected>>", lambda e: (self.set_chapters(), self.refresh()))
        self.cb_chapter.bind("<<ComboboxSelected>>", self.refresh)
        for var in (self.v_search, self.v_field, self.v_scope, self.v_non_na):
            var.trace_add("write", self.refresh_soon)
        tree.bind("<Double-1>", self.on_double_click)
        tree.bind("<Button-3>", self.on_right_click)
        tree.bind("<<TreeviewSelect>>", self.on_selection)

    # ---- highlights (optional; see the class notes) ----------------------

    def enable_highlights(self, source):
        ttk = self.ttk
        self.highlights = source
        ttk.Label(self.sbar, text="Highlight:").pack(side="left", padx=(20, 4))
        self.cb_highlight = ttk.Combobox(self.sbar, state="readonly", width=24,
                                         values=source.filter_choices())
        self.cb_highlight.current(0)
        self.cb_highlight.pack(side="left")
        self.cb_highlight.bind("<<ComboboxSelected>>", self.refresh)
        self.refresh()

    def set_highlight_colors(self, backgrounds):
        for color, background in backgrounds.items():
            self.tree.tag_configure(f"hl{color}", background=background)

    def highlight_filter(self):
        """Index of the Highlight filter's choice (0 = no filter)."""
        return max(0, self.cb_highlight.current()) if self.cb_highlight else 0

    def set_highlight_filter(self, index):
        if self.cb_highlight:
            self.cb_highlight.current(index)
            self.refresh()

    def highlights_changed(self):
        """Call after highlights change: recolors the rows, keeping the scroll
        position (and re-filters if the Highlight filter is on)."""
        index = self.highlight_filter()
        self.cb_highlight["values"] = self.highlights.filter_choices()
        self.cb_highlight.current(index)
        if index:
            top = self.tree.yview()[0]
            self.refresh()
            self.tree.yview_moveto(top)
            return
        shade, last_verse = False, None
        for item in self.tree.get_children():
            row = self.row_data[item]
            verse = (row[1], row[2], row[3])
            if verse != last_verse:
                shade, last_verse = not shade, verse
            self.tree.item(item, tags=self._tags(row, shade))

    def selected_word(self):
        """The selected row as a dict, or None."""
        sel = self.tree.selection()
        if not sel:
            return None
        row = self.row_data[sel[0]]
        return {"book": row[0], "chapter": row[2], "verse": row[3], "word": row[13],
                "greek": row[4], "strongs": row[7], "lemma": row[9],
                "grammar": row[10], "form": row[14], "id": row[WordDB.ID]}

    def _only(self):
        """The Highlight filter's words, as WordDB.search(only=...) wants them."""
        index = self.highlight_filter()
        if not index:
            return None
        targets = self.highlights.filter_targets(index)
        ids = {name: bid for bid, name, _n in self.db.books}
        return {"verses": [(ids[b], c, v) for b, c, v in targets.get("verses", []) if b in ids],
                "words": [(ids[b], c, v, n) for b, c, v, n in targets.get("words", []) if b in ids],
                "strongs": targets.get("strongs", []),
                "forms": targets.get("forms", []),
                "grammar": targets.get("grammar", [])}

    def _tags(self, row, shade):
        colors = []
        if self.highlights:
            colors = self.highlights.word_colors(row[0], row[2], row[3], row[13], row[7],
                                                 row[14], row[10])
        tags = (f"hl{colors[0]}",) if colors else (("alt",) if shade else ())
        return tags + (() if row[12] else ("nonna",))

    def set_colors(self, alt_row, not_na):
        """Color the rows: every other verse's background (alt_row), and the
        text of words not in Nestle-Aland (not_na). The host calls this, and
        again when its colors change (a theme)."""
        self.tree.tag_configure("alt", background=alt_row)
        self.tree.tag_configure("nonna", foreground=not_na)

    def fit_columns(self, rows, show_book):
        """Make each column as wide as its heading, its long value (COLUMNS)
        and the longest of its values in rows, measured in the table's fonts.
        Only the longest few values are measured, so a long list is quick."""
        columns = list(zip(*rows)) if rows else [()] * len(COLUMNS)
        for (key, heading, long), values in zip(COLUMNS, columns):
            if key == "ref" and show_book:
                long = REF_WITH_BOOK
            texts = [long] + heapq.nlargest(10, (str(v) for v in values), key=len)
            width = max([self.heading_font.measure(heading)]
                        + [self.row_font.measure(t) for t in texts]) + 16
            # The stretching column may grow, but not shrink below its text.
            self.tree.column(key, width=width, minwidth=width if key == STRETCH else 20)

    # ---- keyboard shortcuts: the host window binds these -----------------

    def shortcuts(self):
        """{key sequence: function} for the host window to bind."""
        return {
            "<Alt-Left>": lambda: self.step(-1),
            "<Alt-Right>": lambda: self.step(1),
            "<Control-f>": self.focus_search,
        }

    def focus_search(self):
        self.entry.focus_set()
        self.entry.select_range(0, "end")

    # ---- behaviour -------------------------------------------------------

    def set_chapters(self, *_):
        _bid, n = self.book_by_name[self.v_book.get()]
        self.cb_chapter["values"] = [str(i) for i in range(1, n + 1)]
        if not self.v_chapter.get().isdigit() or int(self.v_chapter.get()) > n:
            self.v_chapter.set("1")

    def fill(self, rows, show_book):
        tree = self.tree
        tree.delete(*tree.get_children())
        self.row_refs.clear()
        self.row_data.clear()
        last_verse, shade = None, False
        shown = []
        for row in rows:
            vals = list(row_values(row))
            if show_book:
                vals[0] = f"{row[0]} {vals[0]}"
            shown.append(vals)
            verse = (row[1], row[2], row[3])
            if verse != last_verse:
                shade, last_verse = not shade, verse
            item = tree.insert("", "end", values=vals, tags=self._tags(row, shade))
            self.row_refs[item] = (row[0], row[2], row[3])
            self.row_data[item] = row
        self.fit_columns(shown, show_book)

    def refresh(self, *_):
        db, tree = self.db, self.tree
        bid, _n = self.book_by_name[self.v_book.get()]
        ch = int(self.v_chapter.get())
        text = self.v_search.get().strip()
        only = self._only()
        filtered = bool(text) or only is not None
        nt = self.v_scope.get() == "nt" and filtered
        tree.heading("ref", text="Book ch:v" if nt else "Ref")
        if nt:
            rows, total = db.search(text, self.v_field.get(), include_non_na=self.v_non_na.get(),
                                    only=only)
            self.fill(rows, show_book=True)
            shown = f"showing the first {len(rows):,}" if total > len(rows) else ""
            self.v_status.set(f"{total:,} matches in the New Testament {shown}".strip()
                              + ". Double-click a row to open its chapter.")
        else:
            rows, total = db.search(text, self.v_field.get(), bid, ch,
                                    include_non_na=self.v_non_na.get(), only=only)
            self.fill(rows, show_book=False)
            label = f"{self.v_book.get()} {ch}"
            self.v_status.set(f"{label}: {total:,} matches" if filtered
                              else f"{label}: {total:,} words")
        self.btn_prev.state(["!disabled"] if (bid, ch) != (1, 1) else ["disabled"])
        last_bid, last_n = db.books[-1][0], db.books[-1][2]
        self.btn_next.state(["!disabled"] if (bid, ch) != (last_bid, last_n) else ["disabled"])

    def refresh_soon(self, *_):
        # wait for a pause in typing before querying the whole NT
        if self.pending:
            self.tree.after_cancel(self.pending)
        self.pending = self.tree.after(250, self.refresh)

    def go(self, book_name, chapter, verse=None):
        """Show a chapter, and select the verse's first word if verse is given.
        A chapter past the end of the book shows the last one; a verse found
        only in other editions ticks "Include words not in Nestle-Aland"."""
        bid, n = self.book_by_name[book_name]
        notes = []
        if not 1 <= chapter <= n:
            notes.append(f"{book_name} has {n} chapter{'s' if n > 1 else ''}, "
                         f"so this is chapter {min(max(1, chapter), n)}.")
            chapter, verse = min(max(1, chapter), n), None
        self.v_book.set(book_name)
        self.set_chapters()
        self.v_chapter.set(str(chapter))
        self.v_scope.set("chapter")
        self.v_search.set("")
        if verse is not None and not self.v_non_na.get() and \
                not self.db.has_verse(bid, chapter, verse):
            if self.db.has_verse(bid, chapter, verse, include_non_na=True):
                self.v_non_na.set(True)
                notes.append(f"{book_name} {chapter}:{verse} is only in other editions, "
                             "so words not in Nestle-Aland are now shown.")
        # the variable traces above queued a delayed refresh; cancel it so it can't clear the selection
        if self.pending:
            self.tree.after_cancel(self.pending)
            self.pending = None
        self.refresh()
        if verse is not None and not self._select_verse(verse):
            notes.append(f"There is no verse {verse} in {book_name} {chapter}.")
        if notes:
            self.v_status.set(self.v_status.get() + "   " + " ".join(notes))

    def _select_verse(self, verse):
        """Select a verse's first word and scroll it to the top. False if the
        table doesn't have that verse."""
        for item, ref in self.row_refs.items():
            if ref[2] == verse:
                self._scroll_to_top(item)
                self.tree.selection_set(item)
                return True
        return False

    def _scroll_to_top(self, item, context=0):
        """Scroll so the row (less `context` rows above it) is at the top of
        the table, not at the very bottom where see() alone would leave it."""
        rows = len(self.tree.get_children())
        self.tree.yview_moveto(max(0, self.tree.index(item) - context) / max(1, rows))

    def show_words(self, word_ids):
        """Open the chapter of the first of these words and select every one
        of them in it (ticking "Include words not in Nestle-Aland" if one
        needs it). False if none of them is in the database."""
        rows = self.db.words_by_id(word_ids)
        if not rows:
            return False
        first = rows[0]
        here = [row for row in rows if row[1:3] == first[1:3]]       # same book and chapter
        if not all(row[12] for row in here):
            self.v_non_na.set(True)
        self.go(first[0], first[2])
        wanted = {row[WordDB.ID] for row in here}
        items = [item for item, row in self.row_data.items() if row[WordDB.ID] in wanted]
        if items:
            self._scroll_to_top(items[0], context=2)
            self.tree.selection_set(items)
            self.tree.focus(items[0])          # the arrow keys go on from here
        return True

    def on_selection(self, _event=None):
        if self.on_select:
            self.on_select([self.row_data[item][WordDB.ID] for item in self.tree.selection()
                            if item in self.row_data])

    def step(self, delta):
        db = self.db
        bid, n = self.book_by_name[self.v_book.get()]
        ch = int(self.v_chapter.get()) + delta
        if ch < 1 and bid > 1:
            bid -= 1
            ch = db.books[bid - 1][2]
        elif ch > n and bid < len(db.books):
            bid += 1
            ch = 1
        self.go(db.books[bid - 1][1], min(max(1, ch), db.books[bid - 1][2]))

    def on_double_click(self, event):
        item = self.tree.identify_row(event.y)
        if item and self.tree.heading("ref", "text") != "Ref":   # a whole-NT list
            if self.cb_highlight:
                self.cb_highlight.current(0)     # show the whole chapter, not just matches
            self.go(*self.row_refs[item])

    def on_right_click(self, event):
        item = self.tree.identify_row(event.y)
        if item and self.on_row_menu:
            self.tree.selection_set(item)
            self.on_row_menu(event, self.row_refs[item])

    def show_about(self):
        from tkinter import messagebox
        db = self.db
        messagebox.showinfo(f"About {APP_NAME}", "\n\n".join(part for part in [
            db.meta.get("attribution", ""), db.meta.get("changes", ""),
            db.meta.get("bsb_attribution", ""), db.meta.get("bsb_changes", ""),   # if built with the BSB
            f"Database built {db.meta.get('built', 'unknown')}."] if part))


def run_gui(db):
    """Run the tool in its own window (the stand-alone program and the .exe)."""
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title(APP_NAME)
    root.geometry("1400x800")
    root.minsize(900, 500)
    style = ttk.Style()
    style.theme_use("clam")

    # The stand-alone window's own colors (it has no color themes; in Bible
    # Study they come from the theme instead).
    style.configure("Greek.Treeview.Heading", background="#0a1b2e", foreground="white")
    style.map("Greek.Treeview.Heading", background=[("active", "#1d3557")])
    style.map("Greek.Treeview", background=[("selected", "#306998")])
    style.configure("Muted.TLabel", foreground="#555555")
    style.configure("Warning.TLabel", foreground="#8a5a00")
    view = GreekView(root, db)
    view.set_colors(alt_row="#f1f4f8", not_na="#8a5a00")
    for sequence, func in view.shortcuts().items():
        root.bind(sequence, lambda e, f=func: f())
    root.mainloop()


def main():
    try:
        db = WordDB()
    except (FileNotFoundError, DatabaseUnusable) as e:
        try:
            import tkinter.messagebox as mb
            mb.showerror(APP_NAME, str(e))
        except Exception:
            print(e)
        sys.exit(1)
    run_gui(db)


if __name__ == "__main__":
    main()
