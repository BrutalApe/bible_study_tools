"""
reader.py - the Reader's chapter of the Berean Standard Bible (BSB), laid out
for any screen: headings and paragraphs made of pieces of English, each
piece knowing the Hebrew or Greek words it translates. No screen code.

    chapter = layout(db, "John", 3)
    for block in chapter.blocks:        # Block: a title, heading or paragraph
        for run in block.runs:          # Run: a space, a verse number or English
            ...
    chapter.pieces[piece] -> (verse, its English, word ids)

A screen draws the blocks (PARAGRAPH_LOOK says how each paragraph style is
indented), and uses describe() and detail_rows() for the list of Hebrew or
Greek words under the text (chapter.testament says which).
"""

import os
import re

from bible_core import words

TRANSLATION = "Berean Standard Bible (public domain)"
BSB_TABLES = "https://bereanbible.com/bsb_tables.tsv"
HINT = ("Click a word to see the {language} behind it; double-click it to open the {tool} "
        "there. Words in italics were supplied by the translators.")
PHONE_HINT = ("Tap a word to see the {language} behind it; double-tap it to open the {tool} "
              "there. Press and hold for more. Words in italics were supplied by the "
              "translators.")


def hint(testament, phone=False, tool="Word Analysis tool"):
    """The line under the text before a word is chosen. tool: what the
    program calls the word tool (the tkinter one: "Greek tool")."""
    return (PHONE_HINT if phone else HINT).format(
        language=words.testament_text(testament, "language"), tool=tool)


# The words' table below the text: the Word Analysis tool's columns, but only
# the full grammar, and its English column named for what it is
DETAILS = [c for c in words.COLUMNS if c[0] != "grammar"]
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


class Run:
    """A stretch of text in a paragraph.

    kind      "space" (between pieces), "verse" (a verse number), "piece",
              or "title" / "heading" (the only run of a title or heading)
    text      what to show
    piece     the BSB piece it belongs to (kind "piece"), else None
    verse     the verse it's in
    supplied  True for words the translators supplied (shown in italics)
    """
    __slots__ = ("kind", "text", "piece", "verse", "supplied")

    def __init__(self, kind, text, piece=None, verse=None, supplied=False):
        self.kind, self.text, self.piece = kind, text, piece
        self.verse, self.supplied = verse, supplied

    def __repr__(self):
        return f"Run({self.kind!r}, {self.text!r}, piece={self.piece}, verse={self.verse})"


class Block:
    """A line of its own: kind "title" (the chapter's), "heading" (a section
    heading) or "para" (a paragraph, or a line of poetry). style: the
    paragraph's PARAGRAPH_LOOK key; runs: what's in it."""
    __slots__ = ("kind", "style", "runs")

    def __init__(self, kind, style="reg", runs=None):
        self.kind, self.style, self.runs = kind, style, runs or []

    @property
    def text(self):
        return "".join(run.text for run in self.runs)


class Chapter:
    """A chapter laid out: blocks to draw, and for each piece of English
    (piece id) its verse, its English without the BSB's marks, and the
    word ids it translates. order: the pieces in reading order. testament:
    OT (its words are Hebrew or Aramaic) or NT (Greek)."""

    def __init__(self, book, book_id, number, testament=words.NT):
        self.book, self.book_id, self.number = book, book_id, number
        self.testament = testament
        self.blocks = []
        self.pieces = {}
        self.order = []

    def verse_pieces(self, verse):
        return [p for p in self.order if self.pieces[p][0] == verse]

    def has_verse(self, verse):
        return any(self.pieces[p][0] == verse for p in self.order)


def layout(db, book, chapter):
    """The chapter (clamped to the book's chapters) laid out as a Chapter."""
    bid, n = db.book_by_name[book]
    chapter = min(max(1, chapter), n)
    out = Chapter(book, bid, chapter, db.testament(bid))
    out.blocks.append(Block("title", runs=[Run("title", f"{book} {chapter}")]))
    para = None
    last_verse, last_after, supplied, style = None, "", False, "reg"
    for piece, verse, head, new_para, before, text, after, word_ids in \
            db.bsb_chapter(bid, chapter):
        if head:
            out.blocks.append(Block("heading", runs=[Run("heading", head)]))
        style = new_para or style       # how this paragraph is set (indents)
        # A new line for a heading or paragraph, else a space between
        # pieces (but none after a dash: the BSB closes them up)
        if head or new_para or para is None:
            para = Block("para", style)
            out.blocks.append(para)
        elif not last_after.endswith(("—", "–")):
            para.runs.append(Run("space", " ", verse=verse))
        last_after = after
        if verse != last_verse:
            para.runs.append(Run("verse", str(verse), verse=verse))
            last_verse = verse
        if before:
            para.runs.append(Run("piece", before, piece, verse))
        for part in SUPPLIED.split(text):
            if part in ("[", "{", "]", "}"):
                supplied = part in "[{"
            elif part:
                para.runs.append(Run("piece", part, piece, verse, supplied))
        if after:
            para.runs.append(Run("piece", after, piece, verse))
        out.pieces[piece] = (verse, SUPPLIED.sub("", text), word_ids)
        out.order.append(piece)
    return out


def next_piece(order, chosen, delta):
    """The piece delta steps from the chosen one (the first or last if none
    is chosen), staying within the chapter."""
    if not order:
        return None
    if chosen is None:
        return order[0] if delta > 0 else order[-1]
    return order[min(max(0, order.index(chosen) + delta), len(order) - 1)]


# ---- the Hebrew or Greek words of a piece -------------------------------------------

def describe(english, ref, rows, testament=words.NT):
    """The line above the list of a piece's words."""
    language = words.testament_text(testament, "language")
    if rows:
        these = (f"this {language} word" if len(rows) == 1
                 else f"these {len(rows)} {language} words")
        return f"“{english}” ({ref}) translates {these}."
    return (f"“{english}” ({ref}) isn't linked to a {language} word: the BSB "
            f"translates a word here that STEPBible's {language} text doesn't "
            "have, or has differently.")


def detail_headings(testament=words.NT):
    return [HEADINGS.get(key, words.heading(key, title, testament))
            for key, title, _long in DETAILS]


def detail_rows(rows):
    """The list's rows: (values in DETAILS order, in Nestle-Aland, word id)."""
    keys = [c[0] for c in words.COLUMNS]
    shown = []
    for row in rows:
        values = dict(zip(keys, words.row_values(row)))
        shown.append(([values[key] for key, _title, _long in DETAILS], bool(row[12]),
                      row[words.WordDB.ID]))
    return shown


def untranslated(row, testament=words.NT):
    """Why a word has no English to show."""
    book, _bid, chapter, verse = row[:4]
    if testament == words.OT:
        return (f"{words.shown_word(row[4])} ({book} {chapter}:{verse}) has no English "
                "of its own in the BSB: it's left untranslated (as the "
                "object marker אֵת often is), or the BSB's Hebrew text "
                "doesn't have it.")
    return (f"{words.shown_word(row[4])} ({book} {chapter}:{verse}) has no English "
            "of its own in the BSB: it's left untranslated (as the "
            "Greek article often is), or the BSB's Greek text "
            "doesn't have it.")


def no_verse(book, chapter, verse):
    return f"There is no verse {verse} in {book} {chapter} in the BSB."


def short(english, limit=30):
    """English for a menu: cut to limit characters."""
    return english if len(english) <= limit else english[:limit - 1] + "…"


# ---- when there's no text to show ---------------------------------------------------

def database_problem(problem, greek_folder):
    """(heading, explanation) when the database isn't installed
    (FileNotFoundError), is the older one (DatabaseOutdated), can't be read
    (DatabaseUnusable), or was built without the BSB (None)."""
    if isinstance(problem, words.DatabaseOutdated):
        return ("The word database needs updating",
                "This is the older word database, with the New Testament only. The "
                "new one has the whole Bible, each word linked to the Hebrew or Greek "
                f"word it translates. Setup can download it ({words.DOWNLOAD_SIZE}) or "
                "build it from the source files.")
    if isinstance(problem, words.DatabaseUnusable):
        return ("The word database can't be read",
                "The Reader's text and links are in it, and the file is there, but "
                f"it's damaged or incomplete ({problem.reason}). Setup can download "
                "it again or build it from the source files.")
    if problem is not None:
        return ("The word database isn't installed yet",
                "The Reader shows the Berean Standard Bible with every word linked "
                "to the Hebrew or Greek word it translates. The text and links are in "
                "the word database: Setup can download it or build it from the "
                "source files.")
    return ("This word database has no English text",
            "The Reader shows the Berean Standard Bible with every word linked "
            "to the Hebrew or Greek word it translates, and this copy of the "
            "database was built without it. To add it, save the BSB's translation tables, "
            f"{BSB_TABLES} (85 MB, public domain), in "
            f"{os.path.join(greek_folder, 'build', 'source')} with the STEPBible "
            "files, then build the database again in Setup (Build from source "
            "files).")
