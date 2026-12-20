"""
Checks for the Berean Standard Bible part of the database build
(greek_analysis_tool/build/parse_bsb.py): reading the BSB tables, rebuilding
the English, and linking its words to the Hebrew and Greek words.

Run from the bible_study_tools folder:   py -m unittest discover -s tests
No window opens. Files go to a temporary folder. The last test also runs on
the real data, if build/source/bsb_tables.tsv and data/nt.sqlite are there.
"""

import importlib.util
import shutil
import sqlite3
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
GREEK = HERE / "greek_analysis_tool"
_spec = importlib.util.spec_from_file_location("parse_bsb", GREEK / "build" / "parse_bsb.py")
pb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pb)

HEADER = ("Heb Sort\tGreek Sort\tBSB Sort\tVerse\tLanguage\tWLC / Nestle Base TR RP WH NE NA SBL\t"
          "WLC / Nestle Base {TR} ⧼RP⧽ (WH) 〈NE〉 [NA] ‹SBL› [[ECM]]\tTranslit\tParsing\tParsing\t"
          "Str Heb\tStr Grk\tVerseId\tHdg\tCrossref\tPar\tSpace\tbegQ\t BSB version \tpnc\tendQ\t"
          "footnotes\tEnd text")


def row(greek_sort, bsb_sort, greek, strongs, english, verse_id="", heading="", par="",
        beg="", pnc="", end_quote="", end_text="", language="Greek"):
    """One line of bsb_tables.tsv, with only the columns the build reads filled
    in. A Hebrew or Aramaic word's order and Strong's number go in the Hebrew
    columns."""
    cells = [""] * 23
    hebrew = language != "Greek"
    cells[0 if hebrew else 1], cells[2], cells[4], cells[5], cells[6] = \
        str(greek_sort), str(bsb_sort), language, greek, greek
    cells[10 if hebrew else 11], cells[12], cells[13], cells[15] = strongs, verse_id, heading, par
    cells[17], cells[18], cells[19], cells[20], cells[22] = beg, f" {english} ", pnc, end_quote, end_text
    return "\t".join(cells)


# Four short verses, written like the real tables: Greek order, with BSB Sort
# giving the English order.
ROWS = [
    # "In the beginning God" (Hebrew), and the verse number the BSB prints
    # after a psalm's title, which is left out
    row(1, 1, "בְּרֵאשִׁ֖ית", "7225", "In the beginning", verse_id="Genesis 1:1", language="Hebrew",
        par="<p class=|reg|>"),
    row(3, 2, "אֱלֹהִ֑ים", "430", "God", language="Hebrew",
        beg="<span class=|reftext|><a href=|#|><b>1</b></a></span>"),
    # "For God so loved the world." ('-': ὁ isn't translated). As in the real
    # tables, the heading is on the row that comes first in English.
    row(1, 104, "Οὕτως", "3779", "so", verse_id="John 3:16"),
    row(2, 101, "γὰρ", "1063", "For", heading="<p class=|hdg|>For God So Loved"),
    row(3, 105, "ἠγάπησεν", "25", "loved"),
    row(4, 102, "ὁ", "3588", "-"),
    row(5, 103, "Θεὸς", "2316", "God"),
    row(6, 106, "τὸν", "3588", "the"),
    row(7, 107, "κόσμον", "2889", "world", pnc="."),
    row(8, 108, "", "", ""),                                # a spacer row
    # "Joseph was unwilling to disgrace her publicly." ('vvv': goes with what follows)
    row(11, 201, "μὴ", "3361", "vvv", verse_id="Matthew 1:19", par="<p class=|reg|>"),
    row(12, 202, "θέλων", "2309", "[Joseph] was unwilling"),
    row(13, 203, "αὐτὴν", "846", "vvv"),
    row(14, 204, "δειγματίσαι", "1165", "to disgrace her publicly", pnc="."),
    # 'Jesus replied, “Truly, you are [ right ].”' ('. . .': goes with what came before)
    row(21, 301, "Ἀπεκρίθη", "611", "[Jesus] replied", verse_id="John 3:3"),
    row(22, 302, "καὶ", "2532", ". . ."),
    row(23, 303, "εἶπεν", "2036", ". . ."),
    row(24, 304, "αὐτῷ", "846", ". . .", pnc=","),
    row(25, 305, "Ἀμὴν", "281", "Truly", beg="“", pnc=","),
    row(26, 306, "σὺ", "4771", "you are"),
    row(27, 307, "ὀρθῶς", "3723", "[ right ]", pnc=".", end_text="”</span>"),
    # 'Immanuel (which means, “God with us”).' A bracket inside the English
    # cell, and closing marks in the last column.
    row(31, 401, "Ἐμμανουήλ", "1694", "Immanuel", verse_id="Matthew 1:23"),
    row(32, 402, "ὅ", "3739", "( which"),
    row(33, 403, "μεθερμηνευόμενον", "3177", "means"),
    row(34, 404, "ὁ", "3588", ". . .", pnc=","),
    row(35, 405, "Θεός", "2316", "God", beg="[“] "),
    row(36, 406, "μεθ’", "3326", "with"),
    row(37, 407, "ἡμῶν", "1473", "us", pnc="”", end_text=").")]


def write_tsv(folder, rows=ROWS):
    path = Path(folder) / "bsb_tables.tsv"
    # \r\n as the real file has it (open(), since Path.write_text() has no
    # newline= before Python 3.10, and Rocky 9 has 3.9)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write("\r\n".join([HEADER, *rows]) + "\r\n")
    return path


def tag(ref_words):
    """TAGNT-style words: {ref: [TagWord]} from {ref: [(id, greek, strongs)]}."""
    return {ref: [pb.TagWord(i, pb.plain(g), s) for i, g, s in ws] for ref, ws in ref_words.items()}


class ReadAndRebuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.bsb = pb.read_bsb(write_tsv(cls.tmp))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def text(self, ref):
        return pb.text_of(pb.chunks(self.bsb[ref]))

    def test_both_testaments(self):
        self.assertEqual(set(self.bsb), {("Genesis", 1, 1), ("John", 3, 16), ("Matthew", 1, 19),
                                         ("John", 3, 3), ("Matthew", 1, 23)})
        self.assertEqual([w.greek for w in self.bsb[("John", 3, 16)]][:3], ["Οὕτως", "γὰρ", "ἠγάπησεν"])
        # Strong's numbers with their language's letter
        self.assertEqual([w.strongs for w in self.bsb[("Genesis", 1, 1)]], ["H7225", "H430"])
        self.assertEqual(self.bsb[("John", 3, 16)][0].strongs, "G3779")

    def test_hebrew_in_english_order(self):
        self.assertEqual(self.text(("Genesis", 1, 1)), "In the beginning God")

    def test_psalm_is_psalms(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        bsb = pb.read_bsb(write_tsv(folder, [
            row(1, 1, "מִזְמ֥וֹר", "4210", "A Psalm", verse_id="Psalm 23:1", language="Hebrew"),
            row(2, 2, "לְדָוִ֑ד", "1732", "of David", pnc=".", language="Hebrew")]))
        self.assertEqual(set(bsb), {("Psalms", 23, 1)})

    def test_paragraph_mark_after_a_verse_ignored(self):
        word = pb.BsbWord(1, 1, "לָהֶֽם׃ס", "", "them")
        self.assertEqual(word.key, pb.plain("לָהֶֽם׃"))
        self.assertEqual(pb.plain("לָהֶֽם׃"), "להמ")            # final mem folded

    def test_english_in_english_order(self):
        self.assertEqual(self.text(("John", 3, 16)), "For God so loved the world.")
        self.assertEqual(self.text(("Matthew", 1, 19)), "Joseph was unwilling to disgrace her publicly.")

    def test_quotes_brackets_and_end_text(self):
        self.assertEqual(self.text(("John", 3, 3)), "Jesus replied, “Truly, you are right.”")
        self.assertEqual(self.text(("Matthew", 1, 23)), "Immanuel (which means, “God with us”).")

    def test_dashes_closed_up(self):
        """The BSB prints 'heaven—the Son' and 'about—He', whether or not the
        tables put a space before the dash."""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        bsb = pb.read_bsb(write_tsv(folder, [
            row(1, 1, "οὐρανοῦ", "3772", "from heaven", verse_id="John 3:13", pnc="—"),
            row(2, 2, "ὁ", "3588", "the"),
            row(3, 3, "υἱὸς", "5207", "Son", pnc="."),
            row(4, 4, "ᾧ", "3739", "you testified about", verse_id="John 3:26", pnc=" —"),
            row(5, 5, "οὗτος", "3778", "He"),
            row(6, 6, "βαπτίζει", "907", "is baptizing", pnc=".")]))
        self.assertEqual(pb.text_of(pb.chunks(bsb[("John", 3, 13)])), "from heaven—the Son.")
        self.assertEqual(pb.text_of(pb.chunks(bsb[("John", 3, 26)])),
                         "you testified about—He is baptizing.")

    def test_marks_kept_in_stored_text(self):
        texts = [c.text for c in pb.chunks(self.bsb[("John", 3, 3)])]
        self.assertIn("[Jesus] replied", texts)
        self.assertIn("[right]", texts)               # '[ right ]' tidied

    def test_heading_and_paragraph(self):
        first = pb.chunks(self.bsb[("John", 3, 16)])[0]
        self.assertEqual((first.text, first.heading, first.para), ("For", "For God So Loved", True))
        self.assertTrue(pb.chunks(self.bsb[("Matthew", 1, 19)])[0].para)

    def test_paragraph_styles(self):
        self.assertEqual(pb.chunks(self.bsb[("John", 3, 16)])[0].style, "reg")
        for par, style in [("<p class=|reg|>", "reg"), ("<p class=|indent1|>", "indent1"),
                           ("<p class=|indent2|>", "indent2"),
                           ("<p class=|indent1stlinered|>", "indent1stline"),   # Jesus' words
                           ("<p class=|indentred2|>", "indent2"),
                           ("<p class=|tab1stlinered|>", "tab1stline"),
                           ("<p class=|list1|>", "list1"), ("<p class=|selah|>", "indent2"),
                           ("<p class=|hdg|>", "reg"), ("<p>", "reg"), ("", "reg")]:
            self.assertEqual(pb.paragraph_style(par), style, par)

    def greek_of(self, ref):
        words = self.bsb[ref]
        return {c.text: ([words[i].greek for i in c.own], [words[i].greek for i in c.merged])
                for c in pb.chunks(words)}

    def test_untranslated_word_has_no_english(self):
        linked = [g for own, merged in self.greek_of(("John", 3, 16)).values() for g in own + merged]
        self.assertNotIn("ὁ", linked)

    def test_vvv_joins_the_english_after(self):
        g = self.greek_of(("Matthew", 1, 19))
        self.assertEqual(g["[Joseph] was unwilling"], (["θέλων"], ["μὴ"]))
        self.assertEqual(g["to disgrace her publicly"], (["δειγματίσαι"], ["αὐτὴν"]))   # a tie: 'vvv' points on

    def test_dots_join_the_english_before(self):
        g = self.greek_of(("John", 3, 3))
        self.assertEqual(g["[Jesus] replied"], (["Ἀπεκρίθη"], ["καὶ", "εἶπεν", "αὐτῷ"]))
        self.assertEqual(g["Truly"], (["Ἀμὴν"], []))

    def test_usage_words_leave_out_supplied_ones(self):
        self.assertEqual(pb.usage_words("[Jesus] replied"), ["replied"])
        self.assertEqual(pb.usage_words("{do} not presume"), ["not", "presume"])
        self.assertEqual(pb.usage_words("Uriah’s [wife]"), ["uriah's"])


class MatchTests(unittest.TestCase):
    def bsb_words(self, *pairs):
        return [pb.BsbWord(n, n, g, s, "x") for n, (g, s) in enumerate(pairs)]

    def test_same_spelling_in_order(self):
        bsb = {("John", 1, 1): self.bsb_words(("Ἐν", "1722"), ("ἀρχῇ", "746"), ("ἦν", "1510"))}
        links, stats = pb.match_words(bsb, tag({("John", 1, 1): [
            (10, "Ἐν", "1722"), (11, "ἀρχῇ", "746"), (12, "ἦν", "1510"), (13, "ὁ", "3588")]}))
        self.assertEqual(links[("John", 1, 1)], {0: [10], 1: [11], 2: [12]})
        self.assertEqual(stats["not matched"], 0)

    def test_compound_split_in_the_bsb(self):
        bsb = {("Matthew", 4, 6): self.bsb_words(("μή‿", "3361"), ("ποτε", "4219"), ("προσκόψῃς", "4350"))}
        links, _ = pb.match_words(bsb, tag({("Matthew", 4, 6): [(1, "μήποτε", "3379"), (2, "προσκόψῃς", "4350")]}))
        self.assertEqual(links[("Matthew", 4, 6)], {0: [1], 1: [1], 2: [2]})

    def test_other_spelling_by_strongs_number(self):
        bsb = {("Romans", 8, 32): self.bsb_words(("ἀλλὰ", "235"), ("ὑπὲρ", "5228"))}
        links, stats = pb.match_words(bsb, tag({("Romans", 8, 32): [(5, "ἀλλ᾽", "235"), (6, "ὑπὲρ", "5228")]}))
        self.assertEqual(links[("Romans", 8, 32)], {0: [5], 1: [6]})
        self.assertEqual(stats["Strong's number"], 1)

    def test_other_word_order(self):
        bsb = {("Mark", 7, 21): self.bsb_words(("μοιχεῖαι", "3430"), ("πορνεῖαι", "4202"), ("φόνοι", "5408"))}
        links, _ = pb.match_words(bsb, tag({("Mark", 7, 21): [
            (1, "πορνεῖαι", "4202"), (2, "φόνοι", "5408"), (3, "μοιχεῖαι", "3430")]}))
        self.assertEqual(links[("Mark", 7, 21)], {0: [3], 1: [1], 2: [2]})

    def test_verse_numbered_differently(self):
        # BSB 2 Corinthians 13:12-14 = TAGNT 13:12-13
        bsb = {("2 Corinthians", 13, 12): self.bsb_words(("Ἀσπάσασθε", "782"), ("ἀλλήλους", "240")),
               ("2 Corinthians", 13, 13): self.bsb_words(("ἀσπάζονται", "782"), ("ὑμᾶς", "4771")),
               ("2 Corinthians", 13, 14): self.bsb_words(("Ἡ", "3588"), ("χάρις", "5485"), ("ὑμῶν", "4771"))}
        links, stats = pb.match_words(bsb, tag({
            ("2 Corinthians", 13, 12): [(1, "Ἀσπάσασθε", "782"), (2, "ἀλλήλους", "240"),
                                        (3, "ἀσπάζονται", "782"), (4, "ὑμᾶς", "4771")],
            ("2 Corinthians", 13, 13): [(5, "Ἡ", "3588"), (6, "χάρις", "5485"), (7, "ὑμῶν", "4771")]}))
        self.assertEqual(links[("2 Corinthians", 13, 13)], {0: [3], 1: [4]})
        self.assertEqual(links[("2 Corinthians", 13, 14)], {0: [5], 1: [6], 2: [7]})
        self.assertEqual(stats["not matched"], 0)

    def test_hebrew_spelled_without_its_vowels(self):
        # STEPBible splits a word into its parts with '/'; the BSB doesn't
        bsb = {("Genesis", 1, 1): self.bsb_words(("בְּרֵאשִׁ֖ית", "H7225"), ("בָּרָ֣א", "H1254"))}
        links, stats = pb.match_words(bsb, tag({("Genesis", 1, 1): [
            (1, "בְּ/רֵאשִׁ֖ית", "H7225"), (2, "בָּרָ֣א", "H1254")]}))
        self.assertEqual(links[("Genesis", 1, 1)], {0: [1], 1: [2]})
        self.assertEqual(stats["spelling"], 2)

    def test_lone_word_not_taken_from_next_verse(self):
        # A verse that found most of its words doesn't take a single 'καὶ' from next door.
        bsb = {("Luke", 1, 1): self.bsb_words(("ἐγένετο", "1096"), ("δὲ", "1161"), ("καὶ", "2532"))}
        bsb[("Luke", 1, 1)][2].english = "and"
        links, _ = pb.match_words(bsb, tag({("Luke", 1, 1): [(1, "ἐγένετο", "1096"), (2, "δὲ", "1161")],
                                             ("Luke", 1, 2): [(3, "καὶ", "2532")]}))
        self.assertNotIn(2, links[("Luke", 1, 1)])


class TablesTests(unittest.TestCase):
    """add_bsb_tables() on a small database shaped like nt.sqlite (book ids
    as in the real one: Genesis 1, Matthew 40, John 43)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.db = sqlite3.connect(":memory:")
        self.db.executescript("""
            CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
            CREATE TABLE books (id INTEGER PRIMARY KEY, code TEXT, name TEXT, chapters INTEGER);
            CREATE TABLE words (id INTEGER PRIMARY KEY, book_id INTEGER, chapter INTEGER,
                                verse INTEGER, word_num INTEGER, greek TEXT, strongs TEXT);
        """)
        self.db.executemany("INSERT INTO books VALUES (?,?,?,?)",
                            [(1, "Gen", "Genesis", 50), (40, "Mat", "Matthew", 28),
                             (43, "Jhn", "John", 21)])
        greek = [(1, 1, 1, "בְּ/רֵאשִׁ֖ית", "H7225"), (1, 1, 1, "בָּרָ֣א", "H1254"),
                 (1, 1, 1, "אֱלֹהִ֑ים", "H430"),
                 (43, 3, 16, "οὕτως", "G3779"), (43, 3, 16, "γὰρ", "G1063"),
                 (43, 3, 16, "ἠγάπησεν", "G25"), (43, 3, 16, "ὁ", "G3588"), (43, 3, 16, "θεὸς", "G2316"),
                 (43, 3, 16, "τὸν", "G3588"), (43, 3, 16, "κόσμον,", "G2889"),
                 (40, 1, 19, "μὴ", "G3361"), (40, 1, 19, "θέλων", "G2309"), (40, 1, 19, "αὐτὴν", "G846"),
                 (40, 1, 19, "δειγματίσαι,", "G1165")]
        self.db.executemany("INSERT INTO words (book_id, chapter, verse, word_num, greek, strongs) "
                            "VALUES (?,?,?,?,?,?)", [(b, c, v, n, g, s) for n, (b, c, v, g, s) in enumerate(greek, 1)])
        self.ids = {g: i for i, g in self.db.execute("SELECT id, greek FROM words")}
        path = write_tsv(self.tmp, ROWS[:14])         # Genesis, John 3:16, Matthew 1:19
        self.summary = pb.add_bsb_tables(self.db, path)

    def test_english_pieces_in_order(self):
        rows = self.db.execute("SELECT book_id, chapter, verse, text FROM bsb_words ORDER BY id").fetchall()
        self.assertEqual([r[3] for r in rows], ["In the beginning", "God",
                                                 "For", "God", "so", "loved", "the", "world",
                                                 "[Joseph] was unwilling", "to disgrace her publicly"])
        self.assertEqual(rows[0][:3], (1, 1, 1))
        self.assertEqual(rows[2][:3], (43, 3, 16))

    def test_links_both_ways(self):
        def greek_for(text):
            return self.db.execute("""SELECT w.greek, l.merged FROM bsb_words b
                                      JOIN bsb_links l ON l.bsb_id = b.id JOIN words w ON w.id = l.word_id
                                      WHERE b.text = ? ORDER BY w.id""", (text,)).fetchall()
        self.assertEqual(greek_for("God"), [("אֱלֹהִ֑ים", 0), ("θεὸς", 0)])
        self.assertEqual(greek_for("In the beginning"), [("בְּ/רֵאשִׁ֖ית", 0)])
        self.assertEqual(greek_for("[Joseph] was unwilling"), [("μὴ", 1), ("θέλων", 0)])
        english = self.db.execute("SELECT b.text FROM bsb_links l JOIN bsb_words b ON b.id = l.bsb_id "
                                  "WHERE l.word_id = ?", (self.ids["κόσμον,"],)).fetchall()
        self.assertEqual(english, [("world",)])
        untranslated = self.db.execute("SELECT count(*) FROM bsb_links WHERE word_id = ?",
                                       (self.ids["ὁ"],)).fetchone()[0]
        self.assertEqual(untranslated, 0)

    def test_usage_counts(self):
        usage = dict(self.db.execute("SELECT english, count FROM bsb_usage WHERE strongs = 'G2309'"))
        self.assertEqual(usage, {"was": 1, "unwilling": 1})     # '[Joseph]' left out
        self.assertEqual(self.db.execute("SELECT count(*) FROM bsb_usage WHERE strongs = 'G3361'")
                         .fetchone()[0], 0)                    # μὴ is folded in, not its own English
        usage = dict(self.db.execute("SELECT english, count FROM bsb_usage WHERE strongs = 'H430'"))
        self.assertEqual(usage, {"god": 1})

    def test_meta_and_summary(self):
        meta = dict(self.db.execute("SELECT key, value FROM meta"))
        self.assertIn("public domain", meta["bsb_attribution"].lower())
        self.assertTrue(meta["bsb_source"].startswith("bsb_tables.tsv, sha256 "))
        self.assertIn("13 of 13 original words linked", self.summary)

    def test_unknown_book_refused(self):
        db = sqlite3.connect(":memory:")
        db.executescript("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);"
                         "CREATE TABLE books (id INTEGER PRIMARY KEY, code TEXT, name TEXT, chapters INTEGER);"
                         "CREATE TABLE words (id INTEGER PRIMARY KEY, book_id INTEGER, chapter INTEGER,"
                         " verse INTEGER, word_num INTEGER, greek TEXT, strongs TEXT);")
        with self.assertRaises(ValueError):
            pb.add_bsb_tables(db, write_tsv(self.tmp, ROWS[:9]))


REAL_TSV = GREEK / "build" / "source" / "bsb_tables.tsv"
REAL_DB = GREEK / "data" / "nt.sqlite"


@unittest.skipUnless(REAL_TSV.exists() and REAL_DB.exists(), "needs bsb_tables.tsv and nt.sqlite")
class RealDataTests(unittest.TestCase):
    """The whole Bible (half a minute or so)."""

    @classmethod
    def setUpClass(cls):
        cls.bsb = pb.read_bsb(REAL_TSV)
        db = sqlite3.connect(f"file:{REAL_DB}?mode=ro", uri=True)
        try:
            cls.links, cls.stats = pb.match_words(cls.bsb, pb.tagnt_words(db))
        finally:
            db.close()

    def test_nearly_every_word_linked(self):
        total = sum(len(w) for w in self.bsb.values())
        self.assertGreater(total, 440000)
        # (most of the few left are spelled one way in the BSB's Hebrew and
        # the other in STEPBible's: the written text or the scribes' reading)
        self.assertLess(self.stats["not matched"] / total, 0.001)

    def test_old_testament(self):
        self.assertEqual(pb.text_of(pb.chunks(self.bsb[("Genesis", 1, 1)])),
                         "In the beginning God created the heavens and the earth.")
        # A psalm's title is in verse 1 in the BSB, without the verse number it prints
        self.assertEqual(pb.text_of(pb.chunks(self.bsb[("Psalms", 23, 1)])),
                         "A Psalm of David. The LORD is my shepherd; I shall not want.")
        # and in verse 0 in STEPBible: linked from the verse next to it
        words = self.bsb[("Psalms", 3, 1)]
        self.assertEqual(len(self.links[("Psalms", 3, 1)]), len(words))

    def test_famous_verses(self):
        self.assertEqual(pb.text_of(pb.chunks(self.bsb[("John", 3, 16)])),
                         "For God so loved the world that He gave His one and only Son, that everyone "
                         "who believes in Him shall not perish but have eternal life.")
        self.assertEqual(pb.text_of(pb.chunks(self.bsb[("John", 1, 1)])),
                         "In the beginning was the Word, and the Word was with God, and the Word was God.")
        # Dashes closed up, as the BSB prints them (checked against biblehub.com/bsb)
        self.assertIn("from heaven—the Son of Man.",
                      pb.text_of(pb.chunks(self.bsb[("John", 3, 13)])))
        self.assertIn("testified about—He is baptizing",
                      pb.text_of(pb.chunks(self.bsb[("John", 3, 26)])))

    def test_poetry_and_list_lines(self):
        def styles(ref):
            return [(c.text, c.style) for c in pb.chunks(self.bsb[ref]) if c.para]
        # The genealogy, set as lines: a stanza starts at verse 2, verse 11 is set further in
        self.assertEqual(styles(("Matthew", 1, 2))[0][1], "indent1stline")
        self.assertIn("indent2", [s for _t, s in styles(("Matthew", 1, 11))])
        # Jesus quoting Scripture (red letters in print): the same styles
        self.assertIn("indent1stline", [s for _t, s in styles(("Matthew", 4, 4))])
        self.assertEqual({s for _t, s in styles(("John", 3, 16))}, {"reg"})


if __name__ == "__main__":
    unittest.main()
