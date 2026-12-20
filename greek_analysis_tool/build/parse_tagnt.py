"""Read STEPBible TAGNT files into one dict per Greek word.

Data: Translators Amalgamated Greek NT (TAGNT) and TEGMC morphology codes,
      by Tyndale House and STEPBible.org, CC BY 4.0
      https://STEPBible.github.io/STEPBible-Data/

As a script, extracts one book to CSV:
  python parse_tagnt.py BOOK_CODE OUT.csv [--all-editions]
  e.g. python parse_tagnt.py 1Th 1th_stepbible.csv
"""
import csv
import re
import sys
from pathlib import Path

SOURCE_DIR = Path(__file__).parent / "source"
TAGNT_FILES = ["TAGNT_Mat-Jhn.txt", "TAGNT_Act-Rev.txt"]
TEGMC_FILE = "TEGMC.txt"

# Canonical order: (TAGNT code, display name)
BOOKS = [
    ("Mat", "Matthew"), ("Mrk", "Mark"), ("Luk", "Luke"), ("Jhn", "John"), ("Act", "Acts"),
    ("Rom", "Romans"), ("1Co", "1 Corinthians"), ("2Co", "2 Corinthians"), ("Gal", "Galatians"),
    ("Eph", "Ephesians"), ("Php", "Philippians"), ("Col", "Colossians"),
    ("1Th", "1 Thessalonians"), ("2Th", "2 Thessalonians"), ("1Ti", "1 Timothy"),
    ("2Ti", "2 Timothy"), ("Tit", "Titus"), ("Phm", "Philemon"), ("Heb", "Hebrews"),
    ("Jas", "James"), ("1Pe", "1 Peter"), ("2Pe", "2 Peter"), ("1Jn", "1 John"),
    ("2Jn", "2 John"), ("3Jn", "3 John"), ("Jud", "Jude"), ("Rev", "Revelation"),
]
BOOK_NAMES = dict(BOOKS)

FIELDS = ["book", "chapter", "verse", "word_num", "strongs", "strongs_gloss",
          "translit", "greek", "english", "grammar", "grammar_full",
          "lemma", "dstrong", "word_type", "in_na", "editions"]

# e.g. "1Th.1.1#01=NKO" or "Rom.16.25{14.24}#01=NKO" (bracketed part = alternative versification, ignored)
REF = re.compile(r"^(\w+)\.(\d+)\.(\d+)\S*#(\d+)=(\S+)$")


def load_morph(path=SOURCE_DIR / TEGMC_FILE):
    """TEGMC: grammar code -> readable text, e.g. 'Noun - Nominative Singular Masculine'."""
    morph = {}
    for line in open(path, encoding="utf-8"):
        parts = line.rstrip("\n").split("\t")
        if len(parts) >= 2 and parts[1].startswith("Function="):
            attrs = dict(kv.split("=", 1) for kv in parts[1].split("; ") if "=" in kv)
            func = attrs.pop("Function").strip()
            rest = " ".join(v.strip() for v in attrs.values())
            morph[parts[0].strip()] = func + (" - " + rest if rest else "")
    return morph


def iter_words(morph, files=None, book=None):
    """Yield one dict per word in TAGNT, in file order. Every edition's words are included;
    in_na is 1 for words in the Nestle-Aland text (word type contains N or n)."""
    for name in files or TAGNT_FILES:
        for line in open(SOURCE_DIR / name, encoding="utf-8"):
            cols = line.rstrip("\n").split("\t")
            m = REF.match(cols[0])
            if not m or (book and m.group(1) != book):
                continue
            code, ch, vs, num, wtype = m.groups()
            gm = re.match(r"(.+?)\s*\((.+)\)$", cols[1].strip())
            greek, translit = (gm.group(1), gm.group(2)) if gm else (cols[1].strip(), "")
            greek = re.sub(r"[¶]", "", greek).strip()
            # Compound words (crasis, e.g. κἀγώ) list several "dStrong=Grammar" parts joined by " + "
            parts = [p.partition("=") for p in cols[3].split(" + ")]
            lex = [p.partition("=") for p in cols[4].split(" + ")]
            yield {
                "book": code, "chapter": int(ch), "verse": int(vs), "word_num": int(num),
                # "G26"; a compound word "G1473+G2532"
                "strongs": "+".join(re.sub(r"G0*(\d+).*", r"G\1", p[0].strip()) for p in parts),
                "strongs_gloss": " + ".join(p[2].strip() for p in lex),
                "translit": translit,
                "greek": greek,
                "english": cols[2].strip(),
                "grammar": " + ".join(p[2].strip() for p in parts),
                "grammar_full": " + ".join(morph.get(p[2].strip(), p[2].strip()) for p in parts),
                "lemma": " + ".join(p[0].strip() for p in lex),
                "dstrong": "+".join(p[0].strip() for p in parts),
                "word_type": wtype,
                "in_na": int("n" in wtype.lower()),
                "editions": cols[5].strip() if len(cols) > 5 else "",
            }


def main():
    code, out = sys.argv[1], sys.argv[2]
    all_editions = "--all-editions" in sys.argv
    files = [f for f in TAGNT_FILES]
    rows = [w for w in iter_words(load_morph(), files, code) if all_editions or w["in_na"]]
    for r in rows:
        r["book"] = BOOK_NAMES.get(code, code)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} words -> {out}")


if __name__ == "__main__":
    main()
