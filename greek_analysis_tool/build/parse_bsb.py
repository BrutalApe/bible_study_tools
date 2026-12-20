"""Read the Berean Standard Bible's translation tables and link its English to the
Hebrew and Greek words.

Data: BSB translation tables (bsb_tables.tsv), https://berean.bible/downloads.htm
      Public domain: dedicated April 30, 2023 (https://berean.bible/terms.htm).

The tables have one row per Hebrew, Aramaic or Greek word, in the original
word order ("Heb Sort" / "Greek Sort"), with the BSB English that translates
it and that English's place in the BSB ("BSB Sort"). Read in English order,
the rows give the BSB text, and each piece of English knows which original
word it came from. (Below, "Greek" often stands for any original word: the
names come from when only the New Testament was read.) Some rows hold markers
instead of English:

  -        the word isn't translated (often "the")
  vvv      its meaning is part of the next word's English
           (μὴ in "shall not perish")
  . . .    its meaning is part of the English before it
           (εἶπεν αὐτῷ, "said to him", in "Jesus replied")

English the translators supplied is in [brackets]; words implied by the grammar
are in {braces}. Both marks are kept in the stored text, so a screen can show
them differently.

The original words are matched to the STEPBible words (TAHOT, TAGNT) in
nt.sqlite by spelling first, then by Strong's number. See add_bsb_tables().
Psalm titles are part of verse 1 in the BSB and verse 0 in TAHOT: the
matching looks in the verses either side, so they're linked too.

As a script, prints how well the matching went:
  python parse_bsb.py [path/to/bsb_tables.tsv] [path/to/nt.sqlite]
"""
import difflib
import hashlib
import re
import sqlite3
import sys
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

SOURCE_FILE = Path(__file__).parent / "source" / "bsb_tables.tsv"

ATTRIBUTION = ("English text and word links: Berean Standard Bible (BSB) translation tables, "
               "https://berean.bible. Public domain (dedicated April 30, 2023).")
CHANGES = ("Changes from the BSB tables: rows without English ('-', 'vvv', '. . .') were folded "
           "into the neighbouring words, with their punctuation, and the verse numbers printed "
           "after psalm titles were left out. Each Hebrew, Aramaic and Greek word was linked to "
           "the matching STEPBible word by its spelling, or else its Strong's number. No English "
           "was edited.")

# Columns of bsb_tables.tsv (its header row names them)
HEB_SORT, GREEK_SORT, BSB_SORT, LANGUAGE, GREEK = 0, 1, 2, 4, 5
STRONGS_HEB, STRONGS, VERSE_ID, HEADING, PARA = 10, 11, 12, 13, 15
# Each language: its word order column, its Strong's column, and the letter
# its Strong's numbers get
LANGUAGES = {"Hebrew": (HEB_SORT, STRONGS_HEB, "H"), "Aramaic": (HEB_SORT, STRONGS_HEB, "H"),
             "Greek": (GREEK_SORT, STRONGS, "G")}
BOOK_NAMES = {"Psalm": "Psalms"}      # the BSB's names that the database spells otherwise
BEGIN_QUOTE, ENGLISH, PUNCT, END_QUOTE, END_TEXT = 17, 18, 19, 20, 22
N_COLUMNS = 23
EDGE_OPEN = re.compile(r"^([(“]+)\s*")      # '( which' -> '(' goes before the English
EDGE_CLOSE = re.compile(r"\s*([)”]+)$")     # 'understand)' -> ')' goes after it

UNTRANSLATED, MERGED = "-", ("vvv", ". . .")
PARAGRAPH_MARK = re.compile(r"׃\s*[פס]$")
REF = re.compile(r"^(.+) (\d+):(\d+)$")
TAG = re.compile(r"<[^>]*>")
# The verse number the BSB prints after a psalm's title ('<span class=|reftext|>
# <a href=|#|><b>1</b></a></span>'): a screen shows its own verse numbers
REFTEXT = re.compile(r"<span class=\|reftext\|>.*?</span>")
OPENING = "([“‘"
DASHES = ("—", "–")        # closed up against the words on both sides, as the BSB prints them
# No English left once the markers are taken out: a marker row
MARKERS = re.compile(r"(?<!\S)(?:-|vvv|\. \. \.)(?!\S)")


FINAL_LETTERS = str.maketrans("ςךםןףץ", "σכמנפצ")


def plain(s):
    """Letters only, lowercase, no accents or Hebrew vowels; final letters
    folded. 'Ἀλλ’' -> 'αλλ', 'בְּנֽוֹ׃' -> 'בנו'."""
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c)[0] in "LN")
    return unicodedata.normalize("NFC", s).lower().translate(FINAL_LETTERS)


def _clean(s):
    return " ".join(TAG.sub(" ", REFTEXT.sub("", s).replace("|", '"')).split())


def _punct(s):
    """A punctuation cell: no HTML or brackets ('[’’]' = marks the translators
    supplied). '...' keeps a space before it if it had one; anything else is
    glued to the word (' ,' -> ','; ' —' -> '—': the BSB closes up its dashes,
    and text_of leaves out the space after one)."""
    s = REFTEXT.sub("", s)
    text = " ".join(TAG.sub("", s).split()).replace("[", "").replace("]", "")   # '’</span>?' -> '’?'
    text = re.sub(r"\s+\)", ")", text)                                          # '. )' -> '.)'
    text = re.sub(r"\s+([—–])", r"\1", text)                                    # ') —' -> ')—'
    spaced = s[:1].isspace() and text.startswith(("...", "…"))
    return (" " if spaced else "") + text


def _english(cell):
    """(opening marks, English, closing marks) of an English cell."""
    text = _clean(cell).replace("{}", "").strip()
    text = re.sub(r"([\[{])\s+", r"\1", re.sub(r"\s+([\]}])", r"\1", text))   # '[ about ]' -> '[about]'
    text = re.sub(r"([“‘])\s+", r"\1", text)                                    # '‘ I tell' -> '‘I tell'
    opening = closing = ""
    m = EDGE_OPEN.match(text)
    if m:
        opening, text = m.group(1), text[m.end():]
    m = EDGE_CLOSE.search(text)
    if m and text[:m.start()].strip():
        closing, text = m.group(1), text[:m.start()]
    return opening, text.strip(), closing


@dataclass
class BsbWord:
    """One original (Hebrew, Aramaic or Greek) word of the BSB tables."""
    greek_sort: float        # its place in the original text ("Heb Sort" or "Greek Sort")
    bsb_sort: float
    greek: str               # the word itself
    strongs: str             # "H430", "G26", or ""
    english: str             # as in the tables, markers included
    before: str = ""         # opening quote or bracket, glued to the front
    after: str = ""          # punctuation and closing quotes, glued to the end
    heading: str = ""        # a section heading that starts here
    para: bool = False       # a new paragraph starts here
    style: str = ""          # its BSB style (paragraph_style), when para
    key: str = field(init=False)

    def __post_init__(self):
        # (A Hebrew word can end with the paragraph mark after a verse: 'לָהֶֽם׃ס')
        self.key = plain(PARAGRAPH_MARK.sub("", self.greek))


@dataclass
class Chunk:
    """One piece of BSB English, in English order, with the Greek words it translates."""
    text: str
    before: str = ""
    after: str = ""
    heading: str = ""
    para: bool = False
    style: str = ""
    own: list = field(default_factory=list)       # indexes of the BsbWords it translates
    merged: list = field(default_factory=list)    # indexes of 'vvv' / '. . .' words folded in


# How a new paragraph is set, from the classes in the BSB's Par column: prose
# ("reg"), poetry lines ("indent1", and "indent2" further in, "indent1stline"
# starting a stanza), lists ("list1", "list1stline") and a first line set in
# ("tab1stline", the letters in Acts and Revelation). The red-letter versions
# ("red", "indentred1", "indent1stlinered"...) are the same styles for Jesus'
# words; the one "selah" (Hebrews 8:9, quoting) sits with indent2.
PARAGRAPH_STYLES = ("reg", "indent1", "indent1stline", "indent2", "list1", "list1stline",
                    "tab1stline")
STYLE_CLASS = re.compile(r"<p class=\|([a-z0-9]+)\|")


def paragraph_style(par):
    """The style of the paragraph a Par cell starts ("reg" if it names none we know)."""
    m = STYLE_CLASS.search(par)
    name = m.group(1).replace("red", "") if m else ""
    if name == "selah":
        return "indent2"
    return name if name in PARAGRAPH_STYLES else "reg"


def read_bsb(path=SOURCE_FILE):
    """{(book name, chapter, verse): [BsbWord in the original order]}, the whole Bible."""
    verses = defaultdict(list)
    ref = None
    with open(path, encoding="utf-8", newline="") as f:
        next(f)                                        # the header row
        for line in f:
            r = line.rstrip("\r\n").split("\t")
            r += [""] * (N_COLUMNS - len(r))
            if r[VERSE_ID].strip():
                m = REF.match(r[VERSE_ID].strip())
                ref = (BOOK_NAMES.get(m.group(1), m.group(1)), int(m.group(2)),
                       int(m.group(3))) if m else None
            if r[LANGUAGE] not in LANGUAGES or not r[GREEK].strip() or ref is None:
                continue                               # a spacer row
            sort, strongs, letter = LANGUAGES[r[LANGUAGE]]
            opening, english, closing = _english(r[ENGLISH])
            verses[ref].append(BsbWord(
                greek_sort=float(r[sort]), bsb_sort=float(r[BSB_SORT]),   # "8132.5" happens
                greek=r[GREEK].strip(),
                strongs=letter + r[strongs].strip() if r[strongs].strip() else "",
                english=english,
                before=_punct(r[BEGIN_QUOTE]).strip() + opening,
                # punctuation, then closing quotes; 'End text' holds more of them
                after=closing + _punct(r[PUNCT]) + _punct(r[END_QUOTE]) + _punct(r[END_TEXT]),
                heading=_clean(r[HEADING]),
                para="<p" in r[PARA] or bool(r[HEADING].strip()),
                style=paragraph_style(r[PARA]) if "<p" in r[PARA] or r[HEADING].strip() else ""))
    for words in verses.values():
        words.sort(key=lambda w: w.greek_sort)
    return dict(verses)


def chunks(words):
    """The verse's English, in order: one Chunk per word with English of its own.
    Marker rows ('-', 'vvv', '. . .') give their punctuation, heading and
    paragraph start to the neighbouring chunks; 'vvv' and '. . .' words are
    folded into a neighbouring chunk (see below)."""
    out = []
    before, heading, para, style = "", "", False, ""     # waiting for the next chunk
    folded = []          # ('vvv' / '. . .' word, the chunk after it, the chunk its marker points to)
    for i in sorted(range(len(words)), key=lambda i: words[i].bsb_sort):
        w = words[i]
        heading = heading or w.heading
        para = para or w.para
        style = style or w.style
        text = " ".join(MARKERS.sub(" ", w.english).split())
        if any(c.isalnum() for c in text):
            out.append(Chunk(text, before=before + w.before, after=w.after,
                             heading=heading, para=para, style=style, own=[i]))
            before, heading, para, style = "", "", False, ""
            continue
        # A marker row. What's left of it ('(' in '( -') and its punctuation stay:
        # opening marks go on the next chunk, the rest on the one before.
        opening = "".join(c for c in text if c in OPENING)
        closing = "".join(c for c in text if c not in OPENING and not c.isspace()) + w.after
        before += w.before + opening
        if out:
            out[-1].after += closing
        else:
            before += closing
        if "vvv" in w.english.split():
            folded.append((i, len(out), len(out)))          # goes with the English after it
        elif ". . ." in w.english:
            folded.append((i, len(out), len(out) - 1))      # continues the English before it
    if out and before:                        # opening marks after the last chunk
        out[-1].after += before
    # Each 'vvv' / '. . .' word joins the chunk just before it or just after it
    # in English order: whichever has a Greek word nearer to it (counting words
    # already folded in, so 'καὶ εἶπεν αὐτῷ' all join 'replied'), or if they're
    # equally near, the one its marker points to. (In the tables, 'vvv' often
    # starts a verse and never ends one; '. . .' often ends one, never starts one.)
    for i, n, preferred in folded:
        options = [k for k in (n - 1, n) if 0 <= k < len(out)]
        if options:
            best = min(options, key=lambda k: (min(abs(words[j].greek_sort - words[i].greek_sort)
                                                   for j in out[k].own + out[k].merged),
                                               k != preferred))
            out[best].merged.append(i)
    return out


def text_of(chunk_list):
    """The plain English of some chunks, as a reader would see it (marks
    removed): a space between chunks, except after a dash."""
    out = ""
    for c in chunk_list:
        if out and not out.endswith(DASHES):
            out += " "
        out += c.before + re.sub(r"[\[\]{}]", "", c.text) + c.after
    return re.sub(r"\s+", " ", out).strip()


# ---------------------------------------------------------------------------
# Matching the BSB's Greek words to the TAGNT words
# ---------------------------------------------------------------------------

@dataclass
class TagWord:
    id: int
    key: str            # plain() spelling
    strongs: str        # e.g. "2532" or "2532+1473"


def _align(bsb_words, tag_words, used, links, min_run=1):
    """Link BSB words to unused TAGNT words with the same spelling, in order.
    min_run: only take runs of at least this many words in a row."""
    a_idx = [i for i in range(len(bsb_words)) if i not in links]
    b_idx = [j for j in range(len(tag_words)) if tag_words[j].id not in used]
    sm = difflib.SequenceMatcher(None, [bsb_words[i].key for i in a_idx],
                                 [tag_words[j].key for j in b_idx], autojunk=False)
    found = 0
    for blk in sm.get_matching_blocks():
        if blk.size < min_run:
            continue
        for k in range(blk.size):
            i, j = a_idx[blk.a + k], b_idx[blk.b + k]
            links[i] = [tag_words[j].id]
            used.add(tag_words[j].id)
            found += 1
    return found


def _compounds(bsb_words, tag_words, used, links):
    """Words written as one in one text and two in the other: μή‿ποτε / μήποτε."""
    free = [j for j in range(len(tag_words)) if tag_words[j].id not in used]
    for i in range(len(bsb_words) - 1):
        if i in links or i + 1 in links:
            continue
        joined = bsb_words[i].key + bsb_words[i + 1].key
        for j in free:
            if tag_words[j].id not in used and tag_words[j].key == joined:
                links[i] = links[i + 1] = [tag_words[j].id]
                used.add(tag_words[j].id)
                break
    for i, w in enumerate(bsb_words):
        if i in links:
            continue
        for j in range(len(tag_words) - 1):
            a, b = tag_words[j], tag_words[j + 1]
            if a.id not in used and b.id not in used and a.key + b.key == w.key:
                links[i] = [a.id, b.id]
                used.update((a.id, b.id))
                break


def _nearest(bsb_words, tag_words, used, links, same):
    """Link each unlinked BSB word to the unused TAGNT word for which same(bsb
    word, TAGNT word) is true, nearest in position (word order may differ)."""
    for i, w in enumerate(bsb_words):
        if i in links:
            continue
        cands = [j for j, t in enumerate(tag_words) if t.id not in used and same(w, t)]
        if cands:
            pos = i / max(len(bsb_words), 1)
            j = min(cands, key=lambda j: abs(j / max(len(tag_words), 1) - pos))
            links[i] = [tag_words[j].id]
            used.add(tag_words[j].id)


def match_words(bsb, tagnt):
    """Link every BSB Greek word to TAGNT words.

    bsb:   {ref: [BsbWord]} from read_bsb()
    tagnt: {ref: [TagWord]} in TAGNT order, refs as (book name, chapter, verse)
    Returns {ref: {index in bsb[ref]: [TAGNT word ids]}} and a Counter of how
    each word was matched.

    1. Same verse, same spelling, in order.
    2. A verse that found under half its words may be numbered differently
       (the BSB's 2 Corinthians 13:14 is TAGNT's 13:13): try the verses
       either side too.
       A verse missing only a few words takes them from the verses either
       side only as runs of two or more (Luke 7:19 starts a few words
       earlier in the BSB), so a lone "καὶ" isn't taken from next door.
    3. Words written as one word in one text and two in the other.
    4. The same spelling where the word order differs (Mark 7:21's list).
    5. The same Strong's number.
    """
    used, out, stats = set(), {}, Counter()
    in_book = defaultdict(list)                  # book -> [(chapter, verse)] in TAGNT, in order
    for book, ch, vs in tagnt:
        in_book[book].append((ch, vs))
    homes = {}
    for ref, words in bsb.items():
        out[ref] = {}
        stats["spelling"] += _align(words, tagnt.get(ref, []), used, out[ref])
        homes[ref] = [ref] if ref in tagnt else []
    for ref, words in bsb.items():
        missing = [i for i, w in enumerate(words) if i not in out[ref]
                   and w.english not in (UNTRANSLATED, "")]
        if not missing:
            continue
        # The TAGNT verses just before and after this one, in the same book
        book, here = ref[0], ref[1:]
        earlier = [v for v in in_book[book] if v < here]
        later = [v for v in in_book[book] if v > here]
        mostly_missing = len(out[ref]) * 2 < len(words)
        for other in [(book, *v) for v in (earlier[-1:] + later[:1])]:
            found = _align(words, tagnt[other], used, out[ref], min_run=1 if mostly_missing else 2)
            if found:
                stats["spelling, next verse"] += found
                homes[ref].append(other)

    def step(name, fn, *args):
        for ref, words in bsb.items():
            pool = [t for r in homes[ref] for t in tagnt[r]]
            before = len(out[ref])
            fn(words, pool, used, out[ref], *args)
            stats[name] += len(out[ref]) - before

    step("compound", _compounds)
    step("spelling, other order", _nearest, lambda w, t: w.key == t.key)
    step("Strong's number", _nearest, lambda w, t: bool(w.strongs) and w.strongs in t.strongs.split("+"))
    for ref, words in bsb.items():
        stats["not matched"] += len(words) - len(out[ref])
        stats["not matched, translated"] += sum(
            1 for i, w in enumerate(words)
            if i not in out[ref] and w.english not in (UNTRANSLATED, "") and w.english not in MERGED)
    return out, stats


# ---------------------------------------------------------------------------
# Writing the tables
# ---------------------------------------------------------------------------

SCHEMA = """
    CREATE TABLE bsb_words (
        id INTEGER PRIMARY KEY,           -- BSB English order through the New Testament
        book_id INTEGER, chapter INTEGER, verse INTEGER,   -- the BSB's own numbering
        heading TEXT, para INTEGER,       -- a section heading / new paragraph starts here
        before TEXT, text TEXT, after TEXT,  -- text keeps [supplied] and {implied} marks
        style TEXT                        -- how that paragraph is set: PARAGRAPH_STYLES
    );
    CREATE TABLE bsb_links (
        bsb_id INTEGER, word_id INTEGER,  -- bsb_words.id -> words.id
        merged INTEGER,                   -- 1: a 'vvv' / '. . .' word folded into this English
        PRIMARY KEY (bsb_id, word_id)
    ) WITHOUT ROWID;
    CREATE TABLE bsb_usage (              -- how often the BSB gives each English word
        strongs TEXT, english TEXT, count INTEGER,   -- for each Strong's number
        PRIMARY KEY (strongs, english)
    ) WITHOUT ROWID;
"""
USAGE_WORD = re.compile(r"[a-z]+(?:'[a-z]+)*")


def usage_words(text):
    """The English words a Greek word was translated with: not the [supplied] or {implied} ones."""
    text = re.sub(r"\[[^\]]*\]|\{[^}]*\}", " ", text).lower().replace("’", "'")
    return USAGE_WORD.findall(text)


def tagnt_words(db):
    """{(book name, chapter, verse): [TagWord]} from nt.sqlite's words table."""
    names = dict(db.execute("SELECT id, name FROM books"))
    out = defaultdict(list)
    for wid, book, ch, vs, greek, strongs in db.execute(
            "SELECT id, book_id, chapter, verse, greek, strongs FROM words ORDER BY id"):
        out[(names[book], ch, vs)].append(TagWord(wid, plain(greek), strongs))
    return dict(out)


def add_bsb_tables(db, path=SOURCE_FILE):
    """Add the bsb_words, bsb_links and bsb_usage tables to nt.sqlite (its books
    and words tables must be filled). Returns a summary line."""
    bsb = read_bsb(path)
    book_ids = {name: bid for bid, name in db.execute("SELECT id, name FROM books")}
    unknown = sorted({ref[0] for ref in bsb} - set(book_ids))
    if unknown:
        raise ValueError(f"BSB books not in the database: {unknown}")
    tagnt = tagnt_words(db)
    links, stats = match_words(bsb, tagnt)
    strongs_of = dict(db.execute("SELECT id, strongs FROM words"))

    db.executescript(SCHEMA)
    rows, link_rows, usage = [], [], Counter()
    for ref in sorted(bsb, key=lambda r: min(w.bsb_sort for w in bsb[r])):
        words = bsb[ref]
        for c in chunks(words):
            rows.append((book_ids[ref[0]], ref[1], ref[2], c.heading, int(c.para),
                         c.before, c.text, c.after, c.style if c.para else ""))
            bsb_id = len(rows)
            seen = set()
            for i, merged in [(i, 0) for i in c.own] + [(i, 1) for i in c.merged]:
                for wid in links[ref].get(i, []):
                    if wid in seen:
                        continue
                    seen.add(wid)
                    link_rows.append((bsb_id, wid, merged))
                    if not merged:          # the English is this Greek word's own
                        for e in usage_words(c.text):
                            usage[(strongs_of[wid], e)] += 1
    db.executemany("INSERT INTO bsb_words (id, book_id, chapter, verse, heading, para, before, "
                   "text, after, style) VALUES (?,?,?,?,?,?,?,?,?,?)",
                   [(n, *r) for n, r in enumerate(rows, 1)])
    db.executemany("INSERT INTO bsb_links VALUES (?,?,?)", link_rows)
    db.executemany("INSERT INTO bsb_usage VALUES (?,?,?)", [(s, e, n) for (s, e), n in usage.items()])
    db.executescript("""
        CREATE INDEX bsb_words_chapter ON bsb_words (book_id, chapter, verse);
        CREATE INDEX bsb_links_word ON bsb_links (word_id);
    """)
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    db.executemany("INSERT OR REPLACE INTO meta VALUES (?,?)", [
        ("bsb_attribution", ATTRIBUTION), ("bsb_changes", CHANGES),
        ("bsb_source", f"bsb_tables.tsv, sha256 {digest}")])
    total = sum(len(w) for w in bsb.values())
    matched = total - stats["not matched"]
    return (f"BSB: {len(rows)} pieces of English in {len(bsb)} verses; {matched} of {total} original "
            f"words linked ({matched / total:.2%}), {stats['not matched, translated']} translated "
            f"ones not")


def main():
    tsv = Path(sys.argv[1]) if len(sys.argv) > 1 else SOURCE_FILE
    db_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).parent.parent / "data" / "nt.sqlite"
    db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    bsb = read_bsb(tsv)
    _links, stats = match_words(bsb, tagnt_words(db))
    total = sum(len(w) for w in bsb.values())
    for k, v in stats.items():
        print(f"{k:>26}: {v}")
    print(f"{'linked':>26}: {total - stats['not matched']} of {total}")


if __name__ == "__main__":
    main()
