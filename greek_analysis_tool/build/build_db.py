"""Build data/nt.sqlite (the app's word database) from the STEPBible files in
build/source/: the Hebrew Old Testament (TAHOT, parse_tahot.py) and the Greek
New Testament (TAGNT, parse_tagnt.py), in Bible order. (The file keeps its
old name, from when it held the New Testament only.)

If build/source/ also has the Berean Standard Bible's bsb_tables.tsv, the BSB
and its links from English to the Hebrew and Greek words are added too (see
parse_bsb.py). Without it, the database has the words only.

Strong's numbers are stored with their language: "H430", "G26".

Usage: python build/build_db.py
"""
import sqlite3
import sys
import unicodedata
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import parse_bsb  # noqa: E402
import parse_tahot  # noqa: E402
import parse_tagnt  # noqa: E402

# (code, name, testament) in Bible order; book ids count from 1
BOOKS = ([(code, name, "OT") for code, name in parse_tahot.BOOKS]
         + [(code, name, "NT") for code, name in parse_tagnt.BOOKS])
CONTENTS = "OT+NT"      # meta "contents": what the app checks it has

OUT = Path(__file__).parent.parent / "data" / "nt.sqlite"

ATTRIBUTION = (
    "Hebrew and Greek text, translations and grammar: STEP Bible (www.STEPBible.org). "
    "Translators Amalgamated Hebrew OT (TAHOT) with TEHMC morphology codes, and Translators "
    "Amalgamated Greek NT (TAGNT) with TEGMC morphology codes, by Tyndale House, Cambridge and "
    "STEPBible.org, licensed CC BY 4.0. Source: https://github.com/STEPBible/STEPBible-Data"
)
CHANGES = (
    "Changes from the source: reformatted into a database; grammar codes expanded into words "
    "using TEHMC and TEGMC; Strong's numbers simplified to the word's root, with H or G before "
    "it (the full tags kept in 'dstrong'); accent- and vowel-free search columns added. In the "
    "Old Testament, the '/' and '\\' that split each word into its parts were taken out of "
    "the Hebrew and its transliteration (the English and grammar keep them), the paragraph "
    "marks פ and ס were left out, and words are numbered from 1 in each English verse. No "
    "words, translations or tags were edited."
)


FINAL_LETTERS = str.maketrans("ςךםןףץ", "σכמנפצ")


def plain(s):
    """Lowercase, no accents/breathings/Hebrew vowels/punctuation, final
    letters folded (ς, and Hebrew's ך ם ן ף ץ): for forgiving search."""
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c)[0] in "LN" or c == " ")
    return unicodedata.normalize("NFC", s).lower().translate(FINAL_LETTERS)


def search_all(w):
    """Every searchable field in one lowercase string, for the app's 'Any field'
    search. (Not the grammar in words: the app looks that up in the grammars
    table, which keeps the database much smaller.)"""
    strongs = " ".join(w["strongs"].lower().split("+"))
    return " | ".join([plain(w["greek"]), plain(w["lemma"]), plain(w["translit"]), w["english"].lower(),
                       w["strongs_gloss"].lower(), w["grammar"].lower(), strongs])


SCHEMA = """
    CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
    CREATE TABLE books (id INTEGER PRIMARY KEY, code TEXT, name TEXT, chapters INTEGER,
                        testament TEXT);                -- "OT" or "NT"
    CREATE TABLE words (                                -- in Bible order
        id INTEGER PRIMARY KEY, book_id INTEGER, chapter INTEGER, verse INTEGER, word_num INTEGER,
        greek TEXT,                 -- the word as written: Hebrew, Aramaic or Greek
        translit TEXT, english TEXT,
        strongs TEXT,               -- "H430", "G26", a compound word "G1473+G2532"
        dstrong TEXT, strongs_gloss TEXT, lemma TEXT,
        grammar TEXT,               -- a code: grammars.code
        word_type TEXT,
        in_na INTEGER,              -- in the main text: Nestle-Aland (NT); Leningrad (OT)
        editions TEXT, greek_plain TEXT, lemma_plain TEXT, translit_plain TEXT, search_all TEXT
    );
    CREATE TABLE grammars (code TEXT PRIMARY KEY, full TEXT) WITHOUT ROWID;   -- a code in words
"""


def main():
    OUT.parent.mkdir(exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript(SCHEMA)
    book_id = {code: i for i, (code, _name, _t) in enumerate(BOOKS, 1)}
    chapters, grammars = {}, {}
    rows = []
    words = [w for module in (parse_tahot, parse_tagnt)
             for w in module.iter_words(module.load_morph())]
    for w in words:
        chapters[w["book"]] = max(chapters.get(w["book"], 0), w["chapter"])
        grammars[w["grammar"]] = w["grammar_full"]
        rows.append((book_id[w["book"]], w["chapter"], w["verse"], w["word_num"], w["greek"],
                     w["translit"], w["english"], w["strongs"], w["dstrong"], w["strongs_gloss"],
                     w["lemma"], w["grammar"], w["word_type"], w["in_na"],
                     w["editions"], plain(w["greek"]), plain(w["lemma"]), plain(w["translit"]),
                     search_all(w)))
    missing = [c for c, _n, _t in BOOKS if c not in chapters]
    if missing:
        sys.exit(f"No words found for: {missing}")
    db.executemany("INSERT INTO books VALUES (?,?,?,?,?)",
                   [(book_id[c], c, n, chapters[c], t) for c, n, t in BOOKS])
    db.executemany("""INSERT INTO words (book_id, chapter, verse, word_num, greek, translit, english,
                      strongs, dstrong, strongs_gloss, lemma, grammar, word_type, in_na,
                      editions, greek_plain, lemma_plain, translit_plain, search_all)
                      VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   rows)
    db.executemany("INSERT INTO grammars VALUES (?,?)", sorted(grammars.items()))
    db.executescript("""
        CREATE INDEX words_chapter ON words (book_id, chapter, verse, word_num);
        CREATE INDEX words_strongs ON words (strongs);
    """)
    db.executemany("INSERT INTO meta VALUES (?,?)", [
        ("attribution", ATTRIBUTION), ("changes", CHANGES), ("built", date.today().isoformat()),
        ("contents", CONTENTS)])
    if parse_bsb.SOURCE_FILE.exists():
        bsb_summary = parse_bsb.add_bsb_tables(db, parse_bsb.SOURCE_FILE)
    else:
        bsb_summary = (f"BSB: no {parse_bsb.SOURCE_FILE.name} in {parse_bsb.SOURCE_FILE.parent}, "
                       "so no BSB text or links from its English to the words")
    db.commit()
    db.execute("VACUUM")
    db.close()
    tmp.replace(OUT)
    ot = sum(1 for r in rows if BOOKS[r[0] - 1][2] == "OT")
    na = sum(r[13] for r in rows if BOOKS[r[0] - 1][2] == "NT")
    print(f"{len(rows)} words ({ot} Old Testament, {len(rows) - ot} New Testament, {na} of "
          f"them Nestle-Aland) in {len(BOOKS)} books -> {OUT} "
          f"({OUT.stat().st_size / 1e6:.1f} MB)")
    print(bsb_summary)


if __name__ == "__main__":
    main()
