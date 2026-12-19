"""Build data/nt.sqlite (the app's bundled database) from the STEPBible files in build/source/.

If build/source/ also has the Berean Standard Bible's bsb_tables.tsv, the BSB
New Testament and its links from English to Greek words are added too (see
parse_bsb.py). Without it, the database has the Greek words only.

Usage: python build/build_db.py
"""
import sqlite3
import sys
import unicodedata
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import parse_bsb  # noqa: E402
from parse_tagnt import BOOKS, iter_words, load_morph  # noqa: E402

OUT = Path(__file__).parent.parent / "data" / "nt.sqlite"

ATTRIBUTION = (
    "Greek text, translations and grammar: STEP Bible (www.STEPBible.org). Translators "
    "Amalgamated Greek NT (TAGNT) and TEGMC morphology codes, by Tyndale House, Cambridge and "
    "STEPBible.org, licensed CC BY 4.0. Source: https://github.com/STEPBible/STEPBible-Data"
)
CHANGES = (
    "Changes from the source: reformatted into a database; grammar codes expanded into words "
    "using TEGMC; Strong's numbers simplified (disambiguation letters kept in 'dstrong'); "
    "accent-free search columns added. No words, translations or tags were edited."
)


def plain(s):
    """Lowercase, no accents/breathings/punctuation, final sigma folded: for forgiving search."""
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c)[0] in "LN" or c == " ")
    return unicodedata.normalize("NFC", s).lower().replace("ς", "σ")


def search_all(w):
    """Every searchable field in one lowercase string, for the app's 'Any field' search."""
    strongs = " ".join("g" + n for n in w["strongs"].split("+"))
    return " | ".join([plain(w["greek"]), plain(w["lemma"]), plain(w["translit"]), w["english"].lower(),
                       w["strongs_gloss"].lower(), w["grammar"].lower(), w["grammar_full"].lower(), strongs])


def main():
    OUT.parent.mkdir(exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript("""
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE books (id INTEGER PRIMARY KEY, code TEXT, name TEXT, chapters INTEGER);
        CREATE TABLE words (
            id INTEGER PRIMARY KEY, book_id INTEGER, chapter INTEGER, verse INTEGER, word_num INTEGER,
            greek TEXT, translit TEXT, english TEXT, strongs TEXT, dstrong TEXT, strongs_gloss TEXT,
            lemma TEXT, grammar TEXT, grammar_full TEXT, word_type TEXT, in_na INTEGER, editions TEXT,
            greek_plain TEXT, lemma_plain TEXT, translit_plain TEXT, search_all TEXT
        );
    """)
    book_id = {code: i for i, (code, _) in enumerate(BOOKS, 1)}
    chapters = {}
    rows = []
    for w in iter_words(load_morph()):
        chapters[w["book"]] = max(chapters.get(w["book"], 0), w["chapter"])
        rows.append((book_id[w["book"]], w["chapter"], w["verse"], w["word_num"], w["greek"],
                     w["translit"], w["english"], w["strongs"], w["dstrong"], w["strongs_gloss"],
                     w["lemma"], w["grammar"], w["grammar_full"], w["word_type"], w["in_na"],
                     w["editions"], plain(w["greek"]), plain(w["lemma"]), plain(w["translit"]),
                     search_all(w)))
    missing = [c for c, _ in BOOKS if c not in chapters]
    if missing:
        sys.exit(f"No words found for: {missing}")
    db.executemany("INSERT INTO books VALUES (?,?,?,?)",
                   [(book_id[c], c, n, chapters[c]) for c, n in BOOKS])
    db.executemany("""INSERT INTO words (book_id, chapter, verse, word_num, greek, translit, english,
                      strongs, dstrong, strongs_gloss, lemma, grammar, grammar_full, word_type, in_na,
                      editions, greek_plain, lemma_plain, translit_plain, search_all)
                      VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   rows)
    db.executescript("""
        CREATE INDEX words_chapter ON words (book_id, chapter, verse, word_num);
        CREATE INDEX words_strongs ON words (strongs);
    """)
    db.executemany("INSERT INTO meta VALUES (?,?)", [
        ("attribution", ATTRIBUTION), ("changes", CHANGES), ("built", date.today().isoformat())])
    if parse_bsb.SOURCE_FILE.exists():
        bsb_summary = parse_bsb.add_bsb_tables(db, parse_bsb.SOURCE_FILE)
    else:
        bsb_summary = (f"BSB: no {parse_bsb.SOURCE_FILE.name} in {parse_bsb.SOURCE_FILE.parent}, "
                       "so no BSB text or English-to-Greek links")
    db.commit()
    db.execute("VACUUM")
    db.close()
    tmp.replace(OUT)
    na = sum(r[14] for r in rows)
    print(f"{len(rows)} words ({na} Nestle-Aland) in {len(BOOKS)} books -> {OUT} "
          f"({OUT.stat().st_size / 1e6:.1f} MB)")
    print(bsb_summary)


if __name__ == "__main__":
    main()
