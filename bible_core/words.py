"""words.py - the word database (WordDB), and what the Greek tool shows from
it: the words of a chapter or a search, stepping from chapter to chapter,
and the notes it adds ("is only in other editions"). No screen code.

Data: STEPBible.org / Tyndale House TAGNT, CC BY 4.0, and the Berean
Standard Bible (public domain), built into greek_analysis_tool/data/nt.sqlite
by greek_analysis_tool/build/build_db.py.
"""
import re
import sqlite3
import sys
import unicodedata
from pathlib import Path

APP_NAME = "Greek Analysis Tool"
MAX_RESULTS = 2000   # rows shown for a whole-NT search; a long table gets slow beyond this

ROOT = Path(__file__).resolve().parent.parent      # the bible_study_tools folder

# (column key, heading, a long value) for the word table. A screen makes each
# column as wide as its heading, its long value and the longest text it
# shows, so nothing is cut off whatever the font, screen or chapter.
COLUMNS = [
    ("ref", "Ref", "28:20"), ("greek", "Greek", "ἐξεπλήσσοντο"),
    ("translit", "Translit", "exeplēssonto"), ("english", "English", "they were amazed"),
    ("strongs", "Strong's", "G1537+G4012"), ("strongs_gloss", "Gloss", "to amaze, be astonished"),
    ("lemma", "Dictionary form", "ἐκπλήσσω"), ("grammar", "Grammar", "V-IPI-3P"),
    ("grammar_full", "Grammar (full)", "Verb, Imperfect, Passive, Indicative, 3rd, Plural"),
]
REF_WITH_BOOK = "2 Thessalonians 28:20"   # the Ref column's long value in a whole-NT list
STRETCH = "grammar_full"                  # the column that takes any spare width

# Search field label -> how to match it (WordDB._match)
SEARCH_FIELDS = ["Any field", "Greek", "Dictionary form", "English", "Strong's number", "Gloss", "Grammar"]

# Between tools: app.add_action() kinds, and a message (app.publish)
STRONGS_KIND = "strongs"    # a Strong's number, e.g. "26"
WORD_KIND = "greek word"    # one word: its id (WordDB.words_by_id)
WORDS_MESSAGE = "greek words selected"   # app.publish(WORDS_MESSAGE, word_ids=[...])

CREDIT = "Data: STEPBible.org / Tyndale House, CC BY 4.0"
NOT_NA_NOTE = "Brown text = not in Nestle-Aland"
INCLUDE_NON_NA = "Include words not in Nestle-Aland (TR / other editions)"
WHOLE_NT = "Whole New Testament"


def default_path():
    """Where the database is: data/nt.sqlite in the Greek tool's folder, or
    inside a PyInstaller build when run from one."""
    frozen = getattr(sys, "_MEIPASS", None)
    if frozen:
        return Path(frozen) / "data" / "nt.sqlite"
    return ROOT / "greek_analysis_tool" / "data" / "nt.sqlite"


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


def plain(s):
    """Same folding as build_db.plain: lowercase, no accents or punctuation, final sigma folded."""
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c)[0] in "LN" or c == " ")
    return unicodedata.normalize("NFC", s).lower().replace("ς", "σ")


class WordDB:
    """Read-only access to the word database."""

    WORD_COLS = ("b.name, w.book_id, w.chapter, w.verse, w.greek, w.translit, w.english, w.strongs, "
                 "w.strongs_gloss, w.lemma, w.grammar, w.grammar_full, w.in_na, w.word_num, "
                 "w.greek_plain, w.id")
    ID = 15             # where w.id is in a row
    BATCH = 500         # ids per query: older SQLite allows only 999 values in one

    def __init__(self, path=None):
        path = Path(path or default_path())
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
        self.book_by_name = {name: (bid, n) for bid, name, n in self.books}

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


# ---- rows as the Greek tool shows them -----------------------------------------

def row_values(row):
    """DB row -> values in COLUMNS order."""
    name, _book_id, ch, vs, greek, translit, english, strongs, gloss, lemma, gram, gram_full = row[:12]
    return (f"{ch}:{vs}", greek, translit, english, f"G{strongs.replace('+', '+G')}" if strongs else "",
            gloss, lemma, gram, gram_full)


def shown_values(row, show_book):
    """A row's values as a table shows them: with its book name in the Ref
    column in a whole-NT list."""
    values = list(row_values(row))
    if show_book:
        values[0] = f"{row[0]} {values[0]}"
    return values


def verse_shades(rows):
    """For each row, whether it's in a shaded verse: every other verse is,
    so the eye can tell where one ends."""
    shades, shade, last = [], False, None
    for row in rows:
        verse = (row[1], row[2], row[3])
        if verse != last:
            shade, last = not shade, verse
        shades.append(shade)
    return shades


def word_info(row):
    """The word in a row, as a dict (for menus and highlights)."""
    return {"book": row[0], "chapter": row[2], "verse": row[3], "word": row[13],
            "greek": row[4], "strongs": row[7], "lemma": row[9],
            "grammar": row[10], "form": row[14], "id": row[WordDB.ID],
            "in_na": bool(row[12])}


def about_text(meta):
    """The About box: where the data came from and what was changed."""
    return "\n\n".join(part for part in [
        meta.get("attribution", ""), meta.get("changes", ""),
        meta.get("bsb_attribution", ""), meta.get("bsb_changes", ""),   # if built with the BSB
        f"Database built {meta.get('built', 'unknown')}."] if part)


# ---- moving between chapters ---------------------------------------------------

def step_chapter(books, book_id, chapter, delta):
    """(book name, chapter) delta chapters from this one, going on into the
    book before or after, and stopping at the first and last chapter."""
    n = books[book_id - 1][2]
    ch = chapter + delta
    if ch < 1 and book_id > 1:
        book_id -= 1
        ch = books[book_id - 1][2]
    elif ch > n and book_id < len(books):
        book_id += 1
        ch = 1
    return books[book_id - 1][1], min(max(1, ch), books[book_id - 1][2])


def can_step(books, book_id, chapter):
    """(can go back, can go on) from this chapter."""
    first = (books[0][0], 1)
    last = (books[-1][0], books[-1][2])
    return (book_id, chapter) != first, (book_id, chapter) != last


# ---- the Greek tool's list ------------------------------------------------------

class WordList:
    """What the Greek tool shows: rows, how many matched in all, whether
    they're from the whole NT (so each shows its book), and a status line."""

    def __init__(self, rows, total, show_book, status):
        self.rows, self.total, self.show_book, self.status = rows, total, show_book, status


def find_words(db, book, chapter, text="", field=SEARCH_FIELDS[0], whole_nt=False,
               include_non_na=False, only=None):
    """The words to list: a chapter, or matches in it, or matches in the
    whole NT (whole_nt, once something is typed or filtered). only: as
    WordDB.search(only=...) wants it (search_only), or None."""
    text = text.strip()
    filtered = bool(text) or only is not None
    if whole_nt and filtered:
        rows, total = db.search(text, field, include_non_na=include_non_na, only=only)
        shown = f"showing the first {len(rows):,}" if total > len(rows) else ""
        status = (f"{total:,} matches in the New Testament {shown}".strip()
                  + ". Double-click a row to open its chapter.")
        return WordList(rows, total, True, status)
    bid, _n = db.book_by_name[book]
    rows, total = db.search(text, field, bid, chapter, include_non_na=include_non_na, only=only)
    label = f"{book} {chapter}"
    status = f"{label}: {total:,} matches" if filtered else f"{label}: {total:,} words"
    return WordList(rows, total, False, status)


def search_only(db, targets):
    """The Highlight filter's words (highlights.filter_targets, with book
    names) as WordDB.search(only=...) wants them (book ids)."""
    if targets is None:
        return None
    ids = {name: bid for bid, name, _n in db.books}
    return {"verses": [(ids[b], c, v) for b, c, v in targets.get("verses", []) if b in ids],
            "words": [(ids[b], c, v, n) for b, c, v, n in targets.get("words", []) if b in ids],
            "strongs": targets.get("strongs", []),
            "forms": targets.get("forms", []),
            "grammar": targets.get("grammar", [])}


def place_to_show(db, book, chapter, verse, include_non_na):
    """Where the Greek tool should go for a reference, and what to tell the
    user about it: (chapter, verse, include_non_na, notes). A chapter past
    the end of the book shows the last one; a verse found only in other
    editions turns on the words not in Nestle-Aland."""
    bid, n = db.book_by_name[book]
    notes = []
    if not 1 <= chapter <= n:
        notes.append(f"{book} has {n} chapter{'s' if n > 1 else ''}, "
                     f"so this is chapter {min(max(1, chapter), n)}.")
        chapter, verse = min(max(1, chapter), n), None
    if verse is not None and not include_non_na and not db.has_verse(bid, chapter, verse):
        if db.has_verse(bid, chapter, verse, include_non_na=True):
            include_non_na = True
            notes.append(f"{book} {chapter}:{verse} is only in other editions, "
                         "so words not in Nestle-Aland are now shown.")
    return chapter, verse, include_non_na, notes


def no_verse_note(book, chapter, verse):
    return f"There is no verse {verse} in {book} {chapter}."


# ---- when there's no database ---------------------------------------------------------

def database_problem(problem):
    """(heading, explanation) for the Greek tool when the database isn't
    installed (FileNotFoundError) or can't be read (DatabaseUnusable)."""
    if isinstance(problem, DatabaseUnusable):
        return ("The Greek word database can't be read",
                "The file is there, but it's damaged or incomplete "
                f"({problem.reason}). Setup can download it again (about "
                "10 MB) or build it from the source files.")
    return ("The Greek word database isn't installed yet",
            "The Greek Analysis tool needs it: every word of the Greek New "
            "Testament with its grammar and Strong's number. Setup can "
            "download it (about 10 MB) or build it from the source files.")
