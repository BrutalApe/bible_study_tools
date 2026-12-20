"""
Automated checks for the Reader (reader/panel.py) and its links with the
Greek tool, on a small database like the real one with the Berean Standard
Bible tables added (greek_analysis_tool/build/parse_bsb.py).

Run from the bible_study_tools folder:   py -m unittest discover -s tests
They open real windows briefly, so they need a screen (on Linux, DISPLAY).
Files go to a temporary folder (see test_bible_study.TempFiles).
"""

import importlib.util
import os
import re
import sqlite3
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import test_bible_study as base                                    # noqa: E402
from test_bible_study import bible_study, pump                     # noqa: E402

from first_run.window import DATABASE_MESSAGE                       # noqa: E402
from greek_analysis_tool.panel import WORD_KIND, GreekAnalysisPanel  # noqa: E402
from reader.panel import HINT, ReaderPanel                          # noqa: E402
from shared.references import KIND, make_reference                  # noqa: E402
from toolkit import testing, themes                                 # noqa: E402

_spec = importlib.util.spec_from_file_location(
    "parse_bsb", Path(base.__file__).resolve().parent.parent / "greek_analysis_tool" / "build"
    / "parse_bsb.py")
parse_bsb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(parse_bsb)

from test_bible_study import (ABRAAM, AUTOU, BARA, BERESHIT, BIBLOS, EGAPESEN,  # noqa: E402,F401
                              ELOHIM, GAR, GENESEOS, GENESIS, HOUTOS, JOHN, MATTHEW,
                              MONOGENE, NELKHAH)

# BSB pieces: (id, book_id, chapter, verse, heading, para, before, text, after, style)
PIECES = [
    (1, MATTHEW, 1, 1, "The Genealogy of Jesus", 1, "", "[This is the] record", "", "reg"),
    (2, MATTHEW, 1, 1, "", 0, "", "of the genealogy", ".", ""),
    (3, MATTHEW, 1, 2, "", 1, "", "Abraham", "—", "indent1stline"),   # not linked; a dash; the
    (4, MATTHEW, 1, 2, "", 0, "", "and", ".", ""),                     # genealogy's lines set in
    (5, JOHN, 3, 16, "For God So Loved the World", 1, "“", "For", "", "reg"),
    (6, JOHN, 3, 16, "", 0, "", "God", "", ""),                     # not linked
    (7, JOHN, 3, 16, "", 0, "", "so", "", ""),
    (8, JOHN, 3, 16, "", 0, "", "loved", "", ""),
    (9, JOHN, 3, 16, "", 0, "", "[His] one and only Son", ".”", ""),
    (10, GENESIS, 1, 1, "The Creation", 1, "", "In the beginning", "", "reg"),
    (11, GENESIS, 1, 1, "", 0, "", "God", "", ""),
    (12, GENESIS, 1, 1, "", 0, "", "created", "", ""),
    (13, GENESIS, 1, 1, "", 0, "", "the heavens and the earth", ".", ""),  # not linked
    (14, GENESIS, 4, 8, "", 1, "", "Let us go out to the field", ".", "reg"),
]
# (piece id, word id, merged): αὐτοῦ (not in Nestle-Aland) is folded into "Son"
LINKS = [(1, BIBLOS, 0), (2, GENESEOS, 0), (5, GAR, 0), (7, HOUTOS, 0), (8, EGAPESEN, 0),
         (9, MONOGENE, 0), (9, AUTOU, 1)]
LINKS += [(10, BERESHIT, 0), (11, ELOHIM, 0), (12, BARA, 0), (14, NELKHAH, 0)]


def add_bsb(path, styles=True):
    """Add the BSB tables to a database made by make_word_db (styles=False:
    as databases built before the paragraph styles were kept)."""
    db = sqlite3.connect(path)
    schema = parse_bsb.SCHEMA
    if not styles:
        schema = re.sub(r"after TEXT,(.*)\n\s*style TEXT[^\n]*", r"after TEXT \1", schema)
        assert "style TEXT" not in schema, schema
    db.executescript(schema)
    columns = "id, book_id, chapter, verse, heading, para, before, text, after"
    db.executemany(f"INSERT INTO bsb_words ({columns}{', style' if styles else ''}) "
                   f"VALUES ({', '.join('?' * (10 if styles else 9))})",
                   PIECES if styles else [p[:9] for p in PIECES])
    db.executemany("INSERT INTO bsb_links VALUES (?,?,?)", LINKS)
    db.commit()
    db.close()


class ReaderTests(base.TempFiles):
    def setUp(self):
        super().setUp()
        self.app = bible_study.make_app()
        self.addCleanup(testing.close_window, self.app.root)
        self.app.root.geometry("1200x800")
        pump(self.app, 0.1)

    def panel(self, tool):
        return next(p for p in self.app.panels if type(p) is tool and p.winfo_exists())

    def labels(self, kind, item):
        return [label for label, _f in self.app.actions_for(kind, item)]

    def shown(self, panel):
        return [testing.text_of(w) for w in testing.widgets(panel)]

    def install(self, bsb=True, styles=True):
        if os.path.exists(self.db_path):
            os.remove(self.db_path)
        self.install_database()
        if bsb:
            add_bsb(self.db_path, styles)
        self.app.publish(DATABASE_MESSAGE)            # as Setup does
        return self.panel(ReaderPanel)

    def click(self, reader, piece, double=False):
        """Click the middle of a piece of English's first letter, as the mouse
        would. (Tk can't make a double-click, so that's handed straight to
        the Reader.)"""
        self.app.bring_to_front(reader)
        t = reader.text
        t.see(t.tag_ranges(f"bsb{piece}")[0])
        pump(self.app, 0.05)
        x, y, w, h = t.bbox(t.tag_ranges(f"bsb{piece}")[0])
        x, y = x + w // 2, y + h // 2
        t.event_generate("<Button-1>", x=x, y=y)
        t.event_generate("<ButtonRelease-1>", x=x, y=y)
        if double:
            reader._double_click(SimpleNamespace(x=x, y=y))
        pump(self.app, 0.15)       # past the Greek tool's pause before it tells the others

    def marked(self, reader):
        t = reader.text
        ranges = t.tag_ranges("marked")
        return [t.get(a, b) for a, b in zip(ranges[::2], ranges[1::2])]

    # ---- the database -------------------------------------------------------------

    def test_waits_for_a_database_with_the_bsb(self):
        reader = self.panel(ReaderPanel)
        john = make_reference("John", 3, 16)
        self.assertIsNone(reader.text)
        self.assertIn("The word database isn't installed yet", self.shown(reader))

        self.install(bsb=False)                       # an older database: Greek only
        self.assertIsNone(reader.text)
        self.assertIn("This word database has no English text", self.shown(reader))
        self.assertNotIn("Open in Reader", self.labels(KIND, john))
        greek = self.panel(GreekAnalysisPanel)
        greek.view.go("John", 3, 16)
        self.assertNotIn("Show its English in the Reader",
                         self.labels(WORD_KIND, greek.view.selected_word()["id"]))

        self.install()                                # built again with the BSB
        self.assertIsNotNone(reader.text)
        self.assertIn("Open in Reader", self.labels(KIND, john))
        self.assertIn("Open in Reader", self.labels(KIND, make_reference("Psalms", 23, 1)))
        self.assertNotIn("Open in Reader", self.labels(KIND, make_reference("Jude", 2, 1)))
        # the Greek tool reads the new database too, and stays where it was
        greek = self.panel(GreekAnalysisPanel)
        self.assertTrue(greek.view.db.has_bsb)
        self.assertEqual((greek.view.v_book.get(), greek.view.v_chapter.get()), ("John", "3"))

    # ---- the text --------------------------------------------------------------------

    def test_chapter_text(self):
        reader = self.install()
        dict(self.app.actions_for(KIND, make_reference("John", 3, 16)))["Open in Reader"]()
        self.assertIs(self.app.current_panel(), reader)
        t = reader.text
        self.assertEqual(t.get("1.0", "end-1c"),
                         "John 3\nFor God So Loved the World\n"
                         "16“For God so loved His one and only Son.”")
        self.assertEqual(self.marked(reader),                  # the verse asked for
                         ["“For", "God", "so", "loved", "His one and only Son.”"])
        start = t.search("16", "1.0")
        self.assertIn("verse", t.tag_names(start))
        self.assertIn("heading", t.tag_names(t.search("For God So", "1.0")))
        self.assertIn("supplied", t.tag_names(t.search("His", "1.0")))     # [His]
        self.assertNotIn("supplied", t.tag_names(t.search("one and", "1.0")))

        reader.show_chapter("Matthew", 1)
        self.assertEqual(t.get("1.0", "end-1c"),
                         "Matthew 1\nThe Genealogy of Jesus\n"
                         "1This is the record of the genealogy.\n2Abraham—and.")
        # The genealogy's lines are set in, as the BSB prints them: a stanza's
        # first line, wrapping further in
        step = reader.font.measure("0") * 3
        prose, poetry = t.search("1This", "1.0"), t.search("2Abraham", "1.0")
        self.assertIn("para_reg", t.tag_names(prose))
        self.assertIn("para_indent1stline", t.tag_names(poetry))
        self.assertIn("para_indent1stline", t.tag_names(t.search("and.", "1.0")))
        self.assertEqual([int(t.tag_cget("para_indent1stline", m)) for m in ("lmargin1", "lmargin2")],
                         [step, 2 * step])
        self.assertEqual(int(t.tag_cget("para_reg", "lmargin1")), 0)
        self.assertGreater(t.bbox(poetry)[0], t.bbox(prose)[0] + step // 2, "set in on screen")
        self.assertFalse(reader.btn_prev.instate(["disabled"]))     # Malachi 4 is before it
        reader.step(1)                                # Matthew 2: no text in this database
        self.assertEqual((reader.book, reader.chapter), ("Matthew", 2))
        self.assertFalse(reader.btn_prev.instate(["disabled"]))

    def test_a_database_built_before_the_paragraph_styles(self):
        """Older databases have no style column: every paragraph is prose."""
        reader = self.install(styles=False)
        reader.show_chapter("Matthew", 1)
        t = reader.text
        self.assertEqual(t.get("1.0", "end-1c"),
                         "Matthew 1\nThe Genealogy of Jesus\n"
                         "1This is the record of the genealogy.\n2Abraham—and.")
        self.assertIn("para_reg", t.tag_names(t.search("2Abraham", "1.0")))

    # ---- from the English to the Greek -------------------------------------------------

    def test_click_lists_the_greek_and_double_click_opens_it(self):
        reader = self.install()
        reader.go("John", 3)
        self.assertEqual(reader.v_detail.get(), HINT)
        self.assertTrue(reader.btn_greek.instate(["disabled"]))

        son = 9
        self.click(reader, son)
        self.assertEqual(reader.chosen, son)
        self.assertEqual(reader.v_detail.get(),
                         "“His one and only Son” (John 3:16) translates these 2 Greek words.")
        rows = reader.details.get_children()
        self.assertEqual([reader.details.item(r, "values")[1] for r in rows], ["μονογενῆ", "αὐτοῦ"])
        self.assertEqual(list(reader.details.item(rows[1], "tags")), ["nonna"])   # not in Nestle-Aland
        self.assertFalse(reader.btn_greek.instate(["disabled"]))

        self.click(reader, son, double=True)          # opens the Greek tool there
        greek = self.panel(GreekAnalysisPanel)
        self.assertIs(self.app.current_panel(), greek)
        self.assertTrue(greek.view.v_non_na.get())    # αὐτοῦ needs it
        selected = [greek.view.tree.item(i, "values")[1] for i in greek.view.tree.selection()]
        self.assertEqual(selected, ["μονογενῆ", "αὐτοῦ"])
        self.assertEqual(self.marked(reader), ["His one and only Son.”"])   # told back

    def test_english_without_a_greek_word(self):
        reader = self.install()
        reader.go("John", 3)
        self.click(reader, 6)                          # "God"
        self.assertIn("isn't linked to a Greek word", reader.v_detail.get())
        self.assertEqual(reader.details.get_children(), ())
        self.assertTrue(reader.btn_greek.instate(["disabled"]))
        reader.open_in_greek()                         # nothing to open
        self.assertIs(self.app.current_panel(), self.panel(ReaderPanel))

    def test_moving_between_pieces(self):
        """What Left, Right and Enter do (the keys themselves: the next test)."""
        reader = self.install()
        reader.go("John", 3)
        self.app.bring_to_front(reader)
        reader._move(1)
        self.assertEqual(reader.chosen, 5)            # the first piece
        reader._move(1)
        reader._move(1)
        self.assertEqual(reader.chosen, 7)
        reader._move(-1)
        self.assertEqual(reader.chosen, 6)
        reader.open_in_greek()                        # "God" has no Greek word: stays here
        self.assertIs(self.app.current_panel(), reader)
        reader._move(1)
        reader.open_in_greek()
        greek = self.panel(GreekAnalysisPanel)
        self.assertIs(self.app.current_panel(), greek)
        self.assertEqual(greek.view.selected_word()["greek"], "Οὕτως")
        reader.choose(9)                              # never past either end
        reader._move(1)
        self.assertEqual(reader.chosen, 9)
        reader.choose(5)
        reader._move(-1)
        self.assertEqual(reader.chosen, 5)

    def test_keys_reach_the_reader(self):
        """Left, Right and Enter, pressed. Tk sends keys to the window with
        the keyboard focus, and Windows gives it only to the program in
        front, so this is skipped where the window can't get it (a test
        machine with no one at it)."""
        reader = self.install()
        reader.go("John", 3)
        self.app.bring_to_front(reader)
        pump(self.app, 0.05)
        reader.text.focus_force()
        pump(self.app, 0.1)
        if reader.focus_get() is not reader.text:
            self.skipTest("this window can't get the keyboard focus here")
        reader.text.event_generate("<Right>")
        self.assertEqual(reader.chosen, 5)            # the first piece
        reader.text.event_generate("<Right>")
        reader.text.event_generate("<Right>")
        self.assertEqual(reader.chosen, 7)
        reader.text.event_generate("<Left>")
        self.assertEqual(reader.chosen, 6)
        reader.text.event_generate("<Return>")        # "God" has no Greek word: stays here
        self.assertIs(self.app.current_panel(), reader)
        reader.text.event_generate("<Right>")
        reader.text.event_generate("<Return>")
        greek = self.panel(GreekAnalysisPanel)
        self.assertIs(self.app.current_panel(), greek)
        self.assertEqual(greek.view.selected_word()["greek"], "Οὕτως")

    def test_old_testament_lists_its_hebrew(self):
        reader = self.install()
        self.assertEqual((reader.book, reader.chapter), ("Genesis", 1))   # the Bible's start
        self.assertIn("see the Hebrew behind it", reader.v_detail.get())
        self.click(reader, 10)                                         # "In the beginning"
        self.assertEqual(reader.v_detail.get(),
                         "“In the beginning” (Genesis 1:1) translates this Hebrew word.")
        columns = reader.details.cget("columns")
        self.assertEqual(reader.details.heading(columns[1], "text"), "Hebrew")
        values = reader.details.item(reader.details.get_children()[0], "values")
        self.assertEqual((values[1], values[4]), ("בְּרֵאשִׁית", "H7225"))   # no accent shown
        reader.go("John", 3)
        self.assertEqual(reader.details.heading(columns[1], "text"), "Greek")
        self.assertEqual(reader.v_detail.get(), HINT)

    def test_word_tool_speaks_of_the_old_testament(self):
        self.install()
        tool = self.panel(GreekAnalysisPanel)
        view = tool.view
        view.go("Genesis", 1)
        self.assertEqual(view.tree.heading("greek", "text"), "Hebrew")
        self.assertIn("Leningrad Codex", view.chk_non_na.cget("text"))
        self.assertEqual(view.rb_whole.cget("text"), "Whole Old Testament")
        self.assertEqual(str(view.tree.column("greek", "anchor")), "e")
        # Tk lays Hebrew out backwards on Linux, and says so there
        self.assertEqual(view.lbl_hebrew.winfo_manager() == "pack",
                         sys.platform.startswith("linux"))
        GreekAnalysisPanel.find_strongs(self.app, "H430")
        pump(self.app, 0.4)
        self.assertEqual([view.row_data[i][3:5] for i in view.tree.get_children()],
                         [(1, "אֱלֹהִ֑ים")])
        self.assertIn("in the Old Testament", view.v_status.get())
        view.go("John", 3)
        self.assertEqual(view.tree.heading("greek", "text"), "Greek")
        self.assertEqual(view.lbl_hebrew.winfo_manager(), "")

    # ---- from the Greek to the English -------------------------------------------------

    def test_greek_selection_marks_the_english(self):
        reader = self.install()
        reader.go("John", 3)
        greek = self.panel(GreekAnalysisPanel)
        greek.view.show_words([EGAPESEN])
        pump(self.app, 0.15)
        self.assertEqual(self.marked(reader), ["loved"])
        greek.view.tree.selection_remove(greek.view.tree.selection())
        pump(self.app, 0.15)
        self.assertEqual(self.marked(reader), [])
        greek.view.go("Matthew", 1, 1)                # another chapter: nothing to mark here
        pump(self.app, 0.15)
        self.assertEqual(self.marked(reader), [])

        # "Show its English in the Reader" on a Greek word's menu
        greek.view.show_words([HOUTOS])
        dict(self.app.actions_for(WORD_KIND, HOUTOS))["Show its English in the Reader"]()
        self.assertIs(self.app.current_panel(), reader)
        self.assertEqual(reader.pieces[reader.chosen][1], "so")
        # a word with no English of its own (Ἀβραὰμ isn't linked here)
        dict(self.app.actions_for(WORD_KIND, ABRAAM))["Show its English in the Reader"]()
        self.assertEqual((reader.book, reader.chapter), ("Matthew", 1))
        self.assertIn("has no English of its own", reader.v_detail.get())

    # ---- the rest of a tool --------------------------------------------------------------

    def test_move_to_a_window_keeps_the_place(self):
        reader = self.install()
        reader.go("John", 3)
        self.click(reader, 8)
        self.app.bring_to_front(reader)
        self.app.tab_to_window()
        self.assertTrue(self.app.is_floating(reader))
        self.assertIs(self.panel(ReaderPanel), reader)        # moved, not rebuilt
        self.assertEqual((reader.book, reader.chapter, reader.chosen), ("John", 3, 8))
        self.assertIn("“loved”", reader.v_detail.get())
        self.click(reader, 9)                                 # still works out there
        self.assertIn("“His one and only Son”", reader.v_detail.get())

    def test_themes_and_layout(self):
        reader = self.install()
        reader.go("John", 3)
        self.click(reader, 9)
        self.app.bring_to_front(reader)
        for name in ("Dark", "High contrast dark", "Light"):
            self.app.set_theme(name)
            pump(self.app, 0.05)
            self.assertEqual(str(reader.text.tag_cget("chosen", "background")),
                             themes.current()["select"])
        root = self.app.root
        for size in ((1200, 800), root.minsize()):
            root.geometry("%dx%d" % size)
            pump(self.app, 0.15)
            with self.subTest(size=size):
                self.assertEqual(testing.layout_problems(root), [])


if __name__ == "__main__":
    unittest.main()
