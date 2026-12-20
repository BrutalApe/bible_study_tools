"""Read STEPBible TAHOT files into one dict per Hebrew (or Aramaic) word,
shaped like parse_tagnt's Greek words so build_db.py can store both alike.

Data: Translators Amalgamated Hebrew OT (TAHOT) and TEHMC morphology codes,
      by Tyndale House and STEPBible.org, CC BY 4.0
      https://STEPBible.github.io/STEPBible-Data/

A TAHOT word line looks like this (tab-separated; only the columns used):

  Gen.1.1#01=L   בְּ/רֵאשִׁ֖ית   be./re.Shit   in/ beginning   H9003/{H7225G}   HR/Ncfsa
  ... (column 11) H9003=ב=in/{H7225G=רֵאשִׁית=: beginning»first:1_beginning}

  * the reference is the English one; the Hebrew one follows in brackets
    when it differs ("Psa.3.1(3.2)"). Psalm titles are verse 0.
  * "/" splits a word into its prefixes, root and suffixes, and "\" sets off
    punctuation. The English and the grammar are split the same way.
  * the root's tag is in {braces}; the others are prefixes and suffixes
    (H9002 "and", H9003 "in", H9009 "the"...) and punctuation (H9014-H9018).
  * the letter after "=" says where the word comes from: L (Leningrad
    Codex), Q (the scribes' Qere reading), R (restored), X (only in the
    Septuagint, put back into Hebrew), and letters in brackets for variants.

As a script, extracts one book to CSV:
  python parse_tahot.py BOOK_CODE OUT.csv
  e.g. python parse_tahot.py Rut ruth_stepbible.csv
"""
import csv
import re
import sys
from pathlib import Path

SOURCE_DIR = Path(__file__).parent / "source"
# Saved under these short names (STEPBible's own names are long: "TAHOT Gen-Deu
# - Translators Amalgamated Hebrew OT - STEPBible.org CC BY.txt", and the same
# for TEHMC in its "Morphology codes" folder)
TAHOT_FILES = ["TAHOT_Gen-Deu.txt", "TAHOT_Jos-Est.txt", "TAHOT_Job-Sng.txt",
               "TAHOT_Isa-Mal.txt"]
TEHMC_FILE = "TEHMC.txt"

# Canonical order: (TAHOT code, display name). The names are the ones the
# rest of the program uses (verse_referencer/bible_refs.py).
BOOKS = [
    ("Gen", "Genesis"), ("Exo", "Exodus"), ("Lev", "Leviticus"), ("Num", "Numbers"),
    ("Deu", "Deuteronomy"), ("Jos", "Joshua"), ("Jdg", "Judges"), ("Rut", "Ruth"),
    ("1Sa", "1 Samuel"), ("2Sa", "2 Samuel"), ("1Ki", "1 Kings"), ("2Ki", "2 Kings"),
    ("1Ch", "1 Chronicles"), ("2Ch", "2 Chronicles"), ("Ezr", "Ezra"), ("Neh", "Nehemiah"),
    ("Est", "Esther"), ("Job", "Job"), ("Psa", "Psalms"), ("Pro", "Proverbs"),
    ("Ecc", "Ecclesiastes"), ("Sng", "Song of Solomon"), ("Isa", "Isaiah"),
    ("Jer", "Jeremiah"), ("Lam", "Lamentations"), ("Ezk", "Ezekiel"), ("Dan", "Daniel"),
    ("Hos", "Hosea"), ("Jol", "Joel"), ("Amo", "Amos"), ("Oba", "Obadiah"), ("Jon", "Jonah"),
    ("Mic", "Micah"), ("Nam", "Nahum"), ("Hab", "Habakkuk"), ("Zep", "Zephaniah"),
    ("Hag", "Haggai"), ("Zec", "Zechariah"), ("Mal", "Malachi"),
]
BOOK_NAMES = dict(BOOKS)

FIELDS = ["book", "chapter", "verse", "word_num", "strongs", "strongs_gloss",
          "translit", "greek", "english", "grammar", "grammar_full",
          "lemma", "dstrong", "word_type", "in_na", "editions"]

# "Gen.1.1#01=L", "Psa.3.1(3.2)#01=L" (bracketed part = the Hebrew verse, ignored)
REF = re.compile(r"^(\w+)\.(\d+)\.(\d+)(?:\([\d.]+\))?#(\d+)=(\S+)$")
ROOT = re.compile(r"\{([^}]*)\}")
TAG = re.compile(r"([HAG])0*(\d+)")
# Where a word comes from, when it isn't in the main text: X (only in the
# Septuagint) and V (a variant in some manuscripts)
MAIN_TEXT = ("L", "Q", "R")


def load_morph(path=SOURCE_DIR / TEHMC_FILE):
    """TEHMC: grammar code -> readable text, e.g. 'HNcfsa' -> 'Noun - Common
    Feminine Singular Absolute', 'HVqp3ms' -> 'Verb - Qal Perfect Third
    Masculine Singular'. ('(hence Action=Simple; Voice=Active)' and the like
    are left out: they only restate the stem or form.)"""
    morph = {}
    for line in open(path, encoding="utf-8"):
        parts = line.rstrip("\n").split("\t")
        if len(parts) >= 2 and parts[1].startswith("Function="):
            text = re.sub(r"\s*\(hence[^)]*\)", "", parts[1])
            attrs = [kv.partition("=") for kv in text.split(";") if "=" in kv]
            values = {k.strip(): v.strip() for k, _eq, v in attrs}
            func = values.pop("Function")
            rest = " ".join(v for v in values.values() if v)
            morph[parts[0].strip()] = func + (" - " + rest if rest else "")
    return morph


def grammar_codes(grammar):
    """'HR/Ncfsa' -> ['HR', 'HNcfsa']: each part with the language letter (H
    Hebrew, A Aramaic) that only the first part carries."""
    parts = [p for p in grammar.split("/") if p]
    if not parts:
        return []
    lang = parts[0][0]
    return [parts[0]] + [lang + p for p in parts[1:]]


def strong_number(tag):
    """'H0430G' -> 'H430', 'H7225G+' -> 'H7225'."""
    m = TAG.match(tag.strip())
    return f"{'H' if m.group(1) == 'A' else m.group(1)}{m.group(2)}" if m else ""


def roots(dstrong):
    """The root tags of a dStrongs cell: those in {braces}, or failing that,
    every tag that isn't a prefix, suffix or punctuation (H9001-H9049)."""
    found = ROOT.findall(dstrong)
    if not found:
        found = [t for t in re.split(r"[/\\]", dstrong)
                 if t.strip() and not re.match(r"H90[0-4]\d", t.strip())]
    return [t.strip().rstrip("+") for t in found if t.strip()]


def gloss(meaning):
    """'God»LORD@Gen.1.1-Heb' -> 'God'; ': beginning»first:1_beginning' -> 'beginning'."""
    main = meaning.split("»")[0].split("@")[0]
    main = main.replace("_", " ").strip().lstrip(":").strip()
    return main or meaning.split("@")[0].replace("_", " ").strip()


def lexicon(expanded):
    """{root tag: (dictionary form, gloss)} from the Expanded Strong tags cell:
    '{H7225G=רֵאשִׁית=: beginning»first:1_beginning}'."""
    out = {}
    for entry in ROOT.findall(expanded):
        tag, _eq, rest = entry.partition("=")
        lemma, _eq, meaning = rest.partition("=")
        out[tag.strip().rstrip("+")] = (lemma.strip(), gloss(meaning))
    return out


def hebrew_text(cell):
    """The word as printed: 'מִ/פְּנֵ֤י\\׀' -> 'מִפְּנֵ֤י׀'. Punctuation (sof pasuq,
    maqaf, paseq) stays; the paragraph marks פ and ס after a verse don't."""
    word, *punct = cell.strip().split("\\")
    return (word + "".join(p for p in punct if p.strip() not in ("", "פ", "ס"))).replace("/", "")


def iter_words(morph, files=None, book=None):
    """Yield one dict per word in TAHOT, in file order. in_na is 1 for words
    in the main text (Leningrad, with its Qere and restorations: the text
    translators use), 0 for the few only in the Septuagint or a variant.
    word_num counts the words of each English verse from 1."""
    last, num = None, 0
    for name in files or TAHOT_FILES:
        for line in open(SOURCE_DIR / name, encoding="utf-8"):
            cols = line.rstrip("\n").split("\t")
            m = REF.match(cols[0])
            if not m or (book and m.group(1) != book):
                continue
            cols += [""] * (12 - len(cols))
            code, ch, vs, _hebrew_num, wtype = m.groups()
            # TAHOT numbers the words of the Hebrew verse, and an English verse
            # can take words from two of them (Num 26:1): numbered here 1, 2...
            # in each English verse instead, so each word has its own number
            num = num + 1 if (code, ch, vs) == last else 1
            last = (code, ch, vs)
            dstrong = cols[4].strip()
            tags = roots(dstrong)
            lex = lexicon(cols[11])
            codes = grammar_codes(cols[5].strip())
            yield {
                "book": code, "chapter": int(ch), "verse": int(vs), "word_num": int(num),
                "strongs": "+".join(dict.fromkeys(n for n in map(strong_number, tags) if n)),
                "strongs_gloss": " + ".join(lex.get(t, ("", ""))[1] for t in tags),
                "translit": cols[2].strip().replace("/", ""),
                "greek": hebrew_text(cols[1]),          # the Hebrew word
                "english": cols[3].strip(),
                "grammar": cols[5].strip(),
                "grammar_full": " / ".join(morph.get(c, c) for c in codes),
                "lemma": " + ".join(lex.get(t, ("", ""))[0] for t in tags),
                "dstrong": dstrong,
                "word_type": wtype,
                # (a few Qere readings leave a written word unread: no Hebrew)
                "in_na": int(wtype.startswith(MAIN_TEXT) and bool(cols[1].strip())),
                "editions": cols[6].strip(),            # its meaning variants, if any
            }


def main():
    code, out = sys.argv[1], sys.argv[2]
    rows = list(iter_words(load_morph(), book=code))
    for r in rows:
        r["book"] = BOOK_NAMES.get(code, code)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} words -> {out}")


if __name__ == "__main__":
    main()
