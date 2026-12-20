"""
Automated checks for Bible Study (bible_study.py and its tools), in the
style of the sample program's tests (sample_gui/tests/test_sample_app.py).

Run from the study_tools folder:   py -m unittest discover -s tests
They open real windows briefly, so they need a screen (on Linux, DISPLAY).
Every file they write goes to a temporary folder, never next to the program
or into your own settings, and they never read your API.Bible key.
"""

import gc
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from tkinter import messagebox, ttk
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import bible_study                                                  # noqa: E402
from bible_core import highlights as core_hl                         # noqa: E402
from bible_core import verses as core_verses                        # noqa: E402
from bible_core import words as core_words                          # noqa: E402
from first_run import checks                                        # noqa: E402
from first_run.window import DATABASE_MESSAGE, KEY_MESSAGE, open_setup  # noqa: E402
from greek_analysis_tool import greek_analysis_tool as greek       # noqa: E402
from greek_analysis_tool import panel as greek_panel               # noqa: E402
from greek_analysis_tool.panel import GreekAnalysisPanel           # noqa: E402
from highlights.panel import HighlightsPanel                       # noqa: E402
from notes.panel import NotesPanel                                  # noqa: E402
from reader.panel import ReaderPanel                                # noqa: E402
from shared import highlights as hl                                 # noqa: E402
from shared.references import KIND, make_reference                  # noqa: E402
from toolkit import app as toolkit_app                               # noqa: E402
from toolkit import dock                                             # noqa: E402
from toolkit import settings as toolkit_settings                    # noqa: E402
from toolkit import testing, themes                                 # noqa: E402
from toolkit.hosting import Host                                    # noqa: E402
from verse_referencer import bible_refs                             # noqa: E402
from verse_referencer.panel import VerseReferencerPanel            # noqa: E402

# Book ids in the database (Bible order: the Old Testament first)
GENESIS, MATTHEW, JOHN = 1, 40, 43

# A few real words, enough for every column: (book_id, chapter, verse,
# word_num, greek, translit, english, strongs, gloss, lemma, grammar,
# grammar_full, in_na). The Greek ones first, so their ids are 1-8.
WORDS = [
    (MATTHEW, 1, 1, 1, "Βίβλος", "Biblos", "[The] book", "G976", "book", "βίβλος", "N-NSF",
     "Noun, Nominative, Singular, Feminine", 1),
    (MATTHEW, 1, 1, 2, "γενέσεως", "geneseōs", "of [the] genealogy", "G1078", "origin", "γένεσις",
     "N-GSF", "Noun, Genitive, Singular, Feminine", 1),
    (MATTHEW, 1, 2, 1, "Ἀβραὰμ", "Abraam", "Abraham", "G11", "Abraham", "Ἀβραάμ", "N-PRI",
     "Noun, Proper, Indeclinable", 1),
    (JOHN, 3, 16, 1, "Οὕτως", "Houtōs", "So", "G3779", "thus", "οὕτω", "ADV", "Adverb", 1),
    (JOHN, 3, 16, 2, "γὰρ", "gar", "for", "G1063", "for", "γάρ", "CONJ", "Conjunction", 1),
    (JOHN, 3, 16, 3, "ἠγάπησεν", "ēgapēsen", "loved", "G25", "to love", "ἀγαπάω", "V-AAI-3S",
     "Verb, Aorist, Active, Indicative, 3rd, Singular", 1),
    (JOHN, 3, 16, 4, "μονογενῆ", "monogenē", "only begotten", "G3439", "only", "μονογενής",
     "A-ASM", "Adjective, Accusative, Singular, Masculine", 1),
    (JOHN, 3, 16, 5, "αὐτοῦ", "autou", "of him", "G846", "he/she/it/self", "αὐτός", "P-GSM",
     "Personal pronoun, Genitive, Singular, Masculine", 0),
]
# Hebrew words (ids 9-12): Genesis 1:1, and a word of Genesis 4:8 that's only
# in the Septuagint
HEBREW_WORDS = [
    (GENESIS, 1, 1, 1, "בְּרֵאשִׁ֖ית", "be.re.Shit", "in/ beginning", "H7225", "beginning",
     "רֵאשִׁית", "HR/Ncfsa", "Preposition / Noun - Common Feminine Singular Absolute", 1),
    (GENESIS, 1, 1, 2, "בָּרָ֣א", "ba.Ra'", "he created", "H1254", "to create", "בָּרָא",
     "HVqp3ms", "Verb - Qal Perfect Third Masculine Singular", 1),
    (GENESIS, 1, 1, 3, "אֱלֹהִ֑ים", "'E.lo.Him", "God", "H430", "God", "אֱלֹהִים", "HNcmpa",
     "Noun - Common Masculine Plural Absolute", 1),
    (GENESIS, 4, 8, 5, "נֵלְכָה", "ne.le.khah", "let us go", "H1980", "to go", "הָלַךְ",
     "HVqh1cp", "Verb - Qal Cohortative First Common Plural", 0),
]
BIBLOS, GENESEOS, ABRAAM, HOUTOS, GAR, EGAPESEN, MONOGENE, AUTOU = range(1, 9)
BERESHIT, BARA, ELOHIM, NELKHAH = range(9, 13)


def make_word_db(path, old=False):
    """A small database with the real one's tables (build/build_db.py): all
    66 books, a few words in Genesis 1 and 4, Matthew 1 and John 3.
    old=True: shaped like the older, New Testament-only database (27 books,
    Strong's numbers without their G), which the program no longer uses."""
    books = list(bible_refs.BOOK_INFO.items())
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE books (id INTEGER PRIMARY KEY, code TEXT, name TEXT, chapters INTEGER,
                            testament TEXT);
        CREATE TABLE words (
            id INTEGER PRIMARY KEY, book_id INTEGER, chapter INTEGER, verse INTEGER,
            word_num INTEGER, greek TEXT, translit TEXT, english TEXT, strongs TEXT,
            dstrong TEXT, strongs_gloss TEXT, lemma TEXT, grammar TEXT,
            word_type TEXT, in_na INTEGER, editions TEXT, greek_plain TEXT,
            lemma_plain TEXT, translit_plain TEXT, search_all TEXT);
        CREATE TABLE grammars (code TEXT PRIMARY KEY, full TEXT) WITHOUT ROWID;
    """)
    if old:
        books = books[-27:]
    db.executemany("INSERT INTO books VALUES (?,?,?,?,?)",
                   [(n, code, name, chapters, "NT" if old or n > 39 else "OT")
                    for n, (name, (code, chapters)) in enumerate(books, 1)])
    for (book, ch, vs, num, gk, tr, en, st, gloss, lemma, gram, full, na) in \
            WORDS + ([] if old else HEBREW_WORDS):
        if old:
            book, st = book - 39, st.lstrip("G")
        everything = " | ".join([greek.plain(gk), greek.plain(lemma), greek.plain(tr),
                                 en.lower(), gloss.lower(), gram.lower(), st.lower()])
        db.execute("""INSERT INTO words (book_id, chapter, verse, word_num, greek, translit,
                      english, strongs, dstrong, strongs_gloss, lemma, grammar,
                      word_type, in_na, editions, greek_plain, lemma_plain, translit_plain,
                      search_all) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (book, ch, vs, num, gk, tr, en, st, st, gloss, lemma, gram,
                    "", na, "", greek.plain(gk), greek.plain(lemma), greek.plain(tr),
                    everything))
        db.execute("INSERT OR REPLACE INTO grammars VALUES (?,?)", (gram, full))
    db.executemany("INSERT INTO meta VALUES (?,?)",
                   [("attribution", "Test data"), ("changes", "None"), ("built", "2026-12-18")]
                   + ([] if old else [("contents", "OT+NT")]))
    db.commit()
    db.close()


def pump(app, seconds=0.0, until=None):
    """Let the window process events for a while (or until until() is True)."""
    end = time.time() + seconds
    while True:
        app.root.update()
        if until and until():
            return True
        if time.time() >= end:
            return until is None
        time.sleep(0.02)


class TempFiles(unittest.TestCase):
    """Points every file the program reads or writes at a temporary folder:
    settings, highlights, the Greek database (missing until a test makes it),
    the folder Setup checks, and the user's settings folder."""

    def setUp(self):
        gc.collect()      # earlier tests' windows, on this thread (testing.new_window)
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.db_path = os.path.join(self.dir, "nt.sqlite")
        user_settings = Path(self.dir) / "user_settings"
        for target, name, value in (
                (bible_study, "SETTINGS_FILE", os.path.join(self.dir, "settings.json")),
                (bible_study, "OLD_SETTINGS", os.path.join(self.dir, "old_settings.json")),
                (toolkit_settings, "settings_dir", lambda name: user_settings / name),
                (core_hl, "HIGHLIGHTS_FILE", os.path.join(self.dir, "highlights.json")),
                (checks, "DB_PATH", self.db_path),
                (checks, "ROOT", self.dir),
                (checks, "_saved_key", lambda: ""),            # never the real key
                (greek_panel, "WordDB", lambda: greek.WordDB(self.db_path)),
                (GreekAnalysisPanel, "_db", None),             # loaded once per test
                (GreekAnalysisPanel, "_db_problem", None)):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop(checks.KEY_NAME, None)
        self.errors = []
        for name in ("showerror", "showinfo"):
            patcher = mock.patch.object(messagebox, name,
                                        lambda title, msg, **k: self.errors.append(msg))
            patcher.start()
            self.addCleanup(patcher.stop)

    def install_database(self):
        make_word_db(self.db_path)


class LogicTests(TempFiles):
    def test_settings_move_to_the_user_folder(self):
        """The first time, settings come from the old file next to the
        program; they're saved in the user's settings folder, and the old
        file is never changed."""
        with open(bible_study.OLD_SETTINGS, "w", encoding="utf-8") as f:
            json.dump({"theme": "Dark", "setup_done": True}, f)
        with mock.patch.object(bible_study, "SETTINGS_FILE", None):
            settings = bible_study.load_settings()
            self.assertEqual(settings["theme"], "Dark")
            self.assertEqual(settings.path,
                             Path(self.dir) / "user_settings" / "bible_study" / "settings.json")
            settings["theme"] = "Light"
            self.assertTrue(settings.save())
            self.assertEqual(bible_study.load_settings()["theme"], "Light")
        with open(bible_study.OLD_SETTINGS, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["theme"], "Dark")

    def test_word_db_search(self):
        self.install_database()
        db = greek.WordDB(self.db_path)
        self.assertEqual(len(db.books), 66)
        self.assertEqual(len(db.chapter(JOHN, 3)), 4)                  # not in NA left out
        self.assertEqual(len(db.chapter(JOHN, 3, include_non_na=True)), 5)
        rows, total = db.search("G25", "Any field")
        self.assertEqual((total, rows[0][4]), (1, "ἠγάπησεν"))
        rows, _total = db.search("ηγαπησεν", "Greek")                  # accents ignored
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][11], "Verb, Aorist, Active, Indicative, 3rd, Singular")

    def test_old_testament_words(self):
        self.install_database()
        db = greek.WordDB(self.db_path)
        self.assertEqual((db.testament("Genesis"), db.testament("John")), ("OT", "NT"))
        rows, _total = db.search("אלהים", "Greek")               # no vowels needed
        self.assertEqual([r[4] for r in rows], ["אֱלֹהִ֑ים"])
        rows, total = db.search("430", "Any field")                 # a bare number: H or G
        self.assertEqual((total, rows[0][7]), (1, "H430"))
        rows, total = db.search("Qal", "Grammar", testament="OT")     # the grammar in words
        self.assertEqual([r[4] for r in rows], ["בָּרָ֣א"])
        rows, total = db.search("H25", "Strong's number")
        self.assertEqual(total, 0)
        self.assertEqual(db.search("G25", "Strong's number", testament="OT")[1], 0)
        self.assertEqual(core_words.strongs_numbers("h0430"), ["H430"])
        self.assertEqual(core_words.strongs_numbers("26"), ["G26", "H26"])
        found = core_words.find_words(db, "Genesis", 1, "God", whole_nt=True)
        self.assertIn("in the Old Testament", found.status)
        self.assertEqual(core_words.row_values(db.chapter(GENESIS, 1)[0])[4], "H7225")
        # On screen, a word's vowels but not its accents (many fonts lack them)
        self.assertEqual(core_words.shown_word("אֱלֹהִ֑ים"), "אֱלֹהִים")
        self.assertEqual(core_words.shown_word("ἠγάπησεν"), "ἠγάπησεν")
        # A word only in the Septuagint: shown when asked for, and said so
        chapter, verse, non_na, notes = core_words.place_to_show(db, "Genesis", 4, 8, False)
        self.assertTrue(non_na)
        self.assertIn("only in the Septuagint", notes[0])

    def test_older_database_is_refused(self):
        """The database from before the Old Testament (bare Greek Strong's
        numbers) can't be used: Setup offers the new one."""
        make_word_db(self.db_path, old=True)
        self.assertEqual(checks.database_ok(),
                         (False, "It's the older database, with the New Testament only."))
        with self.assertRaises(core_words.DatabaseOutdated) as caught:
            greek.WordDB(self.db_path)
        title, text = core_words.database_problem(caught.exception)
        self.assertEqual(title, "The word database needs updating")
        self.assertIn(core_words.DOWNLOAD_SIZE, text)

    def test_highlights_saved_before_the_old_testament(self):
        """Highlights saved with bare Greek Strong's numbers read as G ones."""
        with open(core_hl.HIGHLIGHTS_FILE, "w", encoding="utf-8") as f:
            json.dump({"names": [""] * 10, "items": [
                {"key": "strongs:G26", "color": 1, "kind": "strongs", "strongs": "26",
                 "text": "ἀγάπη"},
                {"key": "grammar:G5207 N-ASM", "color": 2, "kind": "grammar", "strongs": "5207",
                 "grammar": "N-ASM", "text": "υἱός"},
                {"key": "grammar:G1473+2532 P-1NS", "color": 3, "kind": "grammar",
                 "strongs": "1473+2532", "grammar": "P-1NS", "text": "κἀγώ"},
                {"key": "word:John 3:16#3", "color": 4, "kind": "word", "book": "John",
                 "chapter": 3, "verse": 16, "word": 3, "strongs": "25", "text": "ἠγάπησεν"}]}, f)
        s = hl.HighlightStore()
        self.assertIsNone(s.problem)
        self.assertEqual(s.word_colors("John", 3, 16, 3, "G25"), [4])
        self.assertEqual(s.color(core_hl.strongs_key("G26")), 1)
        self.assertEqual(s.color(core_hl.grammar_key("G5207", "N-ASM")), 2)
        self.assertEqual(s.color(core_hl.grammar_key("G1473+G2532", "P-1NS")), 3)
        self.assertEqual(s.items["strongs:G26"]["strongs"], "G26")
        # A Hebrew word's highlight says where it applies
        s.set(core_hl.strongs_key("H430"), 0, kind="strongs", strongs="H430", text="אֱלֹהִים")
        self.assertEqual(core_hl.place_label(s.items["strongs:H430"]), "Whole OT (H430)")
        self.assertEqual(core_hl.place_label(s.items["strongs:G26"]), "Whole NT (G26)")
        self.assertEqual(core_hl.place_label({"kind": "form", "form": "אלהימ"}),
                         "Whole OT (this form)")

    def test_damaged_highlights_file_is_kept(self):
        with open(core_hl.HIGHLIGHTS_FILE, "w", encoding="utf-8") as f:
            f.write("{not json")
        s = hl.HighlightStore()
        self.assertIn("damaged", s.problem)
        self.assertEqual(s.items, {})
        self.assertEqual(len([n for n in os.listdir(self.dir) if ".damaged-" in n]), 1)

    def test_database_with_odd_characters_in_its_path(self):
        """#, % and ? mean something in SQLite's file: names. A folder named
        with them used to make the check read another file (or make one)."""
        name = "Study #2 100%" + ("" if os.name == "nt" else " ?")   # no ? on Windows
        folder = os.path.join(self.dir, name)
        os.makedirs(folder)
        path = os.path.join(folder, "nt.sqlite")
        make_word_db(path)
        ok, message = checks.database_ok(path)
        self.assertEqual((ok, message), (False, "The file is incomplete (66 books, 12 words)."))
        self.assertEqual(sorted(os.listdir(self.dir)), [name])           # no stray files
        self.assertEqual(len(greek.WordDB(path).books), 66)

    def test_damaged_database_is_reported(self):
        for content in (b"not a database at all" * 100, b""):     # junk, and no tables
            with open(self.db_path, "wb") as f:
                f.write(content)
            ok, message = checks.database_ok()
            self.assertFalse(ok)
            self.assertIn("can't be read", message)
            with self.assertRaises(greek.DatabaseUnusable) as caught:
                greek.WordDB(self.db_path)
            self.assertIn("can't be read", str(caught.exception))

    def test_setup_checks_use_the_folders_given(self):
        self.assertEqual(checks.database_ok(), (False, "Not installed."))
        self.assertTrue(checks.folder_writable()[0])
        self.assertEqual(checks.api_key(), "")


class AppTests(TempFiles):
    def setUp(self):
        super().setUp()
        self.app = bible_study.make_app()
        self.addCleanup(self._close)
        pump(self.app, 0.1)

    def _close(self):
        testing.close_window(self.app.root)   # quietly does nothing if already closed

    def panel(self, tool):
        return next(p for p in self.app.panels if type(p) is tool and p.winfo_exists())

    def labels(self, ref):
        return [label for label, _f in self.app.actions_for(KIND, ref)]

    def test_start_tabs(self):
        titles = [self.app.tab_title(p) for p in self.app.panels]
        self.assertEqual(titles, ["Notes", "Verse Referencer", "Reader", "Greek Analysis"])
        # one row of tabs, on the first
        self.assertEqual(self.app.dock.layout, dock.group(
            "notes", "verse_referencer", "reader", "greek_analysis"))
        self.assertIs(self.app.current_panel(), self.panel(NotesPanel))

    def test_greek_tool_waits_for_database_then_rebuilds(self):
        tool = self.panel(GreekAnalysisPanel)
        john = make_reference("John", 3, 16)
        self.assertIsNone(tool.view)
        self.assertNotIn("Open in Greek tool", self.labels(john))

        self.install_database()
        self.app.publish(DATABASE_MESSAGE)                    # as Setup does
        self.assertIsNotNone(tool.view)                       # rebuilt in place
        self.assertIn("Open in Greek tool", self.labels(john))
        # The Old Testament too (its Hebrew), but not a chapter past a book's end
        self.assertIn("Open in Greek tool", self.labels(make_reference("Psalms", 23, 1)))
        self.assertNotIn("Open in Greek tool", self.labels(make_reference("Jude", 2, 1)))

        dict(self.app.actions_for(KIND, john))["Open in Greek tool"]()
        self.assertIs(self.app.current_panel(), tool)
        word = tool.view.selected_word()
        self.assertEqual((word["book"], word["chapter"], word["verse"]), ("John", 3, 16))

        # Prev at the very first chapter is disabled; Next steps through the books
        tool.view.go("Genesis", 1)
        self.assertTrue(tool.view.btn_prev.instate(["disabled"]))
        tool.view.go("Malachi", 4)
        tool.view.step(1)
        self.assertEqual((tool.view.v_book.get(), tool.view.v_chapter.get()), ("Matthew", "1"))

        # the table's rows fit the font, and its columns fit their text
        style = ttk.Style()
        self.assertEqual(int(float(style.lookup("Greek.Treeview", "rowheight"))),
                         tool.view.row_font.metrics("linespace") + 6)
        tool.view.v_scope.set("nt")
        tool.view.v_search.set("Verb")
        pump(self.app, 0.5)
        self.assertEqual(tool.view.tree.heading("ref", "text"), "Book ch:v")
        values = tool.view.tree.item(tool.view.tree.get_children()[0], "values")
        self.assertEqual(values[0], "John 3:16")
        for key, value in zip([c[0] for c in greek.COLUMNS], values):
            self.assertLessEqual(tool.view.row_font.measure(value) + 8,
                                 int(tool.view.tree.column(key, "width")), key)

    def test_greek_words_can_be_highlighted(self):
        self.install_database()
        self.app.publish(DATABASE_MESSAGE)
        tool = self.panel(GreekAnalysisPanel)
        tool.view.go("John", 3, 16)
        s = hl.store(self.app)
        word = tool.view.selected_word()
        s.set(hl.strongs_key(word["strongs"]), 2, kind="strongs", strongs=word["strongs"],
              text=word["lemma"])
        self.app.publish(hl.MESSAGE)
        item = tool.view.tree.selection()[0]
        self.assertIn("hl2", tool.view.tree.item(item, "tags"))
        tool.view.set_highlight_filter(1)                     # "Any highlight"
        self.assertEqual(len(tool.view.tree.get_children()), 1)

    def test_key_note_follows_setup(self):
        tool = self.panel(VerseReferencerPanel)
        tool.translation.set("NASB95")
        tool.update_key_note()
        self.assertIn("Setup", tool.key_note.get())
        os.environ[checks.KEY_NAME] = "test-key-1234"         # what Save key does
        self.app.publish(KEY_MESSAGE)
        self.assertIn("API.Bible", tool.key_note.get())
        self.assertNotIn("Setup", tool.key_note.get())
        # A Bible file: "on this computer", or "on this device" on a phone
        self.assertIn("this computer", core_verses.key_note("ASV"))
        with mock.patch.object(checks, "on_android", return_value=True):
            self.assertIn("this device", core_verses.key_note("ASV"))

    def test_translation_follows_the_key_until_one_is_picked(self):
        """A first run without a key starts on ASV, which works offline, and
        switches to NASB95 when Setup saves a key, until the user picks one."""
        tool = self.panel(VerseReferencerPanel)
        self.assertEqual(tool.translation.get(), "ASV")
        os.environ[checks.KEY_NAME] = "test-key-1234"         # Save key in Setup
        self.app.publish(KEY_MESSAGE)
        self.assertEqual(tool.translation.get(), "NASB95")
        tool.translation.set("ASV")                           # the user's own choice
        tool.translation_changed("ASV")
        os.environ[checks.KEY_NAME] = "another-key-5678"      # a new key in Setup
        self.app.publish(KEY_MESSAGE)
        self.assertEqual(tool.translation.get(), "ASV")       # stays as picked

    def test_a_saved_choice_is_kept_without_a_key(self):
        self.app.settings["verse_referencer.translation"] = "NASB95"
        tool = self.app.open_tab(VerseReferencerPanel)
        self.assertEqual(tool.translation.get(), "NASB95")
        self.assertIn("Setup", tool.key_note.get())           # says how to make it work

    def test_verse_referencer_adds_verses_and_remembers_translation(self):
        tool = self.panel(VerseReferencerPanel)
        tool.input.insert("1.0", "Read John 3:16 today.")
        tool.translation.set("ASV")
        tool.translation_changed("ASV")
        tool.add_verses()
        self.assertTrue(tool.buttons["Add verses  (Ctrl+Enter)"].instate(["disabled"]))
        self.assertTrue(pump(self.app, 10, until=lambda: not tool.running))
        self.assertIn("For God so loved the world", tool.output.get("1.0", "end"))
        self.assertTrue(tool.status.get().startswith("1 references, 1 verses (ASV)"))
        pump(self.app, 0.6)                                    # the list follows the typing
        self.assertEqual(len(tool.refs.segments), 1)
        self.app.quit()                                        # saves the settings
        with open(bible_study.SETTINGS_FILE, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["verse_referencer.translation"], "ASV")

    def test_save_result_says_when_it_fails(self):
        tool = self.panel(VerseReferencerPanel)
        tool.output.configure(state="normal")
        tool.output.insert("1.0", "John 3:16\n")
        missing = os.path.join(self.dir, "no such folder", "out.txt")
        with mock.patch("verse_referencer.panel.filedialog.asksaveasfilename",
                        return_value=missing):
            tool.save_result()
        self.assertTrue(any("Couldn't save" in e for e in self.errors))
        self.assertFalse(tool.status.get().startswith("Saved"))

    def test_notes_cancel_keeps_tab_open(self):
        notes = self.panel(NotesPanel)
        notes.text.insert("1.0", "unsaved John 3:16")
        with mock.patch.object(messagebox, "askyesnocancel", return_value=None):
            self.assertFalse(self.app.close_tab(notes))
        self.assertTrue(notes.winfo_exists())
        with mock.patch.object(messagebox, "askyesnocancel", return_value=False):
            self.assertTrue(self.app.close_tab(notes))

    def test_notes_save_and_open(self):
        notes = self.panel(NotesPanel)
        notes.text.insert("1.0", "café John 3:16")
        path = os.path.join(self.dir, "n.txt")
        with mock.patch("notes.panel.filedialog.asksaveasfilename", return_value=path):
            self.assertTrue(notes.save())
        self.assertEqual(self.app.tab_title(notes), "n.txt")
        with open(path, "wb") as f:
            f.write("old ’ file".encode("cp1252"))
        with mock.patch("notes.panel.filedialog.askopenfilename", return_value=path):
            notes.open()
        self.assertEqual(notes.text.get("1.0", "end-1c"), "old ’ file")
        self.assertIn("older Windows file", notes.status.get())

    def test_notes_save_as_that_fails_keeps_the_old_file(self):
        notes = self.panel(NotesPanel)
        notes.text.insert("1.0", "John 3:16")
        good = os.path.join(self.dir, "good.txt")
        with mock.patch("notes.panel.filedialog.asksaveasfilename", return_value=good):
            self.assertTrue(notes.save_as())
        notes.text.insert("end", " more")
        missing = os.path.join(self.dir, "no such folder", "bad.txt")
        with mock.patch("notes.panel.filedialog.asksaveasfilename", return_value=missing):
            self.assertFalse(notes.save_as())
        self.assertTrue(any("Couldn't save" in e for e in self.errors))
        self.assertEqual(notes.path, good)                    # not the file that failed
        pump(self.app, 0.6)                                    # the title follows the typing
        self.assertEqual(notes.file_label.get(), good)
        self.assertEqual(self.app.tab_title(notes), "good.txt *")
        self.assertTrue(notes.save())                         # Ctrl+S: back to good.txt
        with open(good, encoding="utf-8") as f:
            self.assertEqual(f.read(), "John 3:16 more")

    def test_actions_and_highlights_reach_every_tool(self):
        notes = self.panel(NotesPanel)
        ref = make_reference("John", 3, 16)
        self.assertNotIn("Add to notes", [l for l, _f in self.app.actions_for(
            KIND, ref, exclude=NotesPanel)])

        # "Add to notes" from another tool, without leaving it
        self.app.bring_to_front(self.panel(VerseReferencerPanel))
        dict(self.app.actions_for(KIND, ref))["Add to notes"]()
        self.assertIs(self.app.current_panel(), self.panel(VerseReferencerPanel))
        self.assertIn("John 3:16", notes.text.get("1.0", "end"))
        pump(self.app, 0.6)
        self.assertEqual(self.app.tab_title(notes), "Notes *")
        self.assertEqual(len(notes.refs.segments), 1)

        # "Highlight verse" is a sub-menu; picking a color reaches Highlights and Notes
        self.app.open_tab(HighlightsPanel)
        submenu = dict(self.app.actions_for(KIND, ref))["Highlight verse"]
        self.assertIsInstance(submenu, list)
        submenu[1][1]()                                        # Green
        self.assertEqual(hl.store(self.app).color(hl.verse_key("John", 3, 16)), 1)
        highlights = self.panel(HighlightsPanel)
        self.assertEqual(len(highlights.rows), 1)
        self.assertIn("(1)", highlights.checks[1].cget("text"))
        self.assertEqual(highlights.tree.heading("c3", "text"), "Greek")
        hl.store(self.app).set(core_hl.strongs_key("H430"), 0, kind="strongs",
                               strongs="H430", text="אֱלֹהִים")
        highlights.refresh()
        self.assertEqual(highlights.tree.heading("c3", "text"), "Hebrew")   # an OT word only
        self.assertIn("hl1", notes.text.tag_names("1.1"))
        self.assertTrue(os.path.exists(core_hl.HIGHLIGHTS_FILE))   # saved, in the test folder

    def test_move_between_tab_and_window_keeps_state(self):
        """A tool moves as it is: nothing is rebuilt, so nothing is lost."""
        notes = self.panel(NotesPanel)
        notes.text.insert("1.0", "keep me: Rom 8:28")
        notes.text.edit_separator()
        notes.text.insert("end", " and more")
        self.app.bring_to_front(notes)
        self.app.tab_to_window()
        self.assertTrue(self.app.is_floating(notes))
        self.assertIs(self.panel(NotesPanel), notes)
        self.app.dock_back(notes)
        self.assertFalse(self.app.is_floating(notes))
        self.assertEqual(notes.text.get("1.0", "end-1c"), "keep me: Rom 8:28 and more")
        notes.text.edit_undo()                                # its undo history too
        self.assertEqual(notes.text.get("1.0", "end-1c"), "keep me: Rom 8:28")

    # ---- movable tabs (toolkit/app.py, DockToolApp) --------------------------

    def drag_tab(self, tool, to, ctrl=False):
        """Drag a tool's tab with the mouse to a point on the screen (Ctrl
        held: dropped there, it gets a window of its own)."""
        name = self.app.dock.panel_of(tool).name
        nb = self.app.dock.notebook_of(name)
        self.app.bring_to_front(tool)
        pump(self.app, 0.05)
        want = nb.index(self.app.dock.panels[name].frame)
        x = next((x for x in range(2, nb.winfo_width(), 3)
                  if self._tab_at(nb, x) == want), None)
        self.assertIsNotNone(x, "its tab is on screen")
        x0, y0 = nb.winfo_rootx() + x, nb.winfo_rooty() + 10
        state = 0x100 | (0x4 if ctrl else 0)
        nb.event_generate("<ButtonPress-1>", x=x, y=10, rootx=x0, rooty=y0)
        for i in range(1, 6):
            px, py = x0 + (to[0] - x0) * i // 5, y0 + (to[1] - y0) * i // 5
            nb.event_generate("<B1-Motion>", x=px - nb.winfo_rootx(), y=py - nb.winfo_rooty(),
                              rootx=px, rooty=py, state=state)
            self.app.root.update()
        nb.event_generate("<ButtonRelease-1>", x=to[0] - nb.winfo_rootx(),
                          y=to[1] - nb.winfo_rooty(), rootx=to[0], rooty=to[1], state=state)
        pump(self.app, 0.15)

    @staticmethod
    def _tab_at(nb, x):
        try:
            return nb.index(f"@{x},10")
        except tk.TclError:
            return None

    def window_of(self, tool):
        """A tool's own window: its panel's frame, made a window (dock.py)."""
        return self.app.dock.panel_of(tool).frame

    def test_drag_a_tab_beside_another_or_into_a_window_of_its_own(self):
        root = self.app.root
        root.geometry("1200x700+0+0")
        pump(self.app, 0.2)
        notes, verse = self.panel(NotesPanel), self.panel(VerseReferencerPanel)
        reader = self.panel(ReaderPanel)

        # Notes' tab onto the right part of the tools: Notes beside them
        row = self.app.dock.widgets[id(dock.group_of(self.app.dock.layout, "reader"))]
        self.drag_tab(notes, (row.winfo_rootx() + row.winfo_width() * 9 // 10,
                              row.winfo_rooty() + row.winfo_height() // 2))
        layout = self.app.dock.layout
        self.assertEqual(layout["split"], "h")
        self.assertEqual(dock.panels_in(layout["children"][0]),
                         ["verse_referencer", "reader", "greek_analysis"])
        self.assertEqual(dock.panels_in(layout["children"][1]), ["notes"])
        self.assertTrue(notes.winfo_viewable())

        # Verse Referencer's tab dropped with Ctrl held: a window of its own
        self.drag_tab(verse, (root.winfo_rootx() + 100, root.winfo_rooty() + 100), ctrl=True)
        self.assertTrue(self.app.is_floating(verse))
        win = self.window_of(verse)
        self.assertEqual(self.app.root.tk.call("wm", "title", win), "Verse Referencer: Bible Study")
        self.assertTrue(verse.winfo_viewable())
        self.assertNotIn("verse_referencer", dock.panels_in(self.app.dock.layout))
        self.assertEqual(testing.layout_problems(win), [])

        # Its window's two-windows button docks it back where it was
        self.app.dock.panels["verse_referencer"].buttons[0].invoke()
        pump(self.app, 0.1)
        self.assertFalse(self.app.is_floating(verse))
        self.assertEqual(dock.panels_in(self.app.dock.layout["children"][0]),
                         ["verse_referencer", "reader", "greek_analysis"])

        # Tab > Put every tool back in one row of tabs
        self.app.tab_to_window()                       # the one last shown: Verse Referencer
        self.assertTrue(self.app.is_floating(verse))
        self.app.dock_all()
        pump(self.app, 0.1)
        self.assertEqual(self.app.dock.layout, dock.group(
            "notes", "verse_referencer", "reader", "greek_analysis"))
        self.assertFalse(any(self.app.is_floating(t) for t in self.app.panels))
        self.assertTrue(reader.winfo_exists())

    def test_a_tool_in_its_own_window(self):
        reader = self.panel(ReaderPanel)
        notes = self.panel(NotesPanel)
        self.app.bring_to_front(reader)
        self.app.tab_to_window()
        pump(self.app, 0.1)
        win = self.window_of(reader)
        self.assertTrue(reader.winfo_viewable())
        w, h = (int(n) for n in self.app.root.tk.splitlist(self.app.root.tk.call("wm", "minsize", win)))
        self.assertEqual(w, min(reader.winfo_reqwidth(), win.winfo_screenwidth() - 40),
                         "never narrower than the tool needs")
        self.assertEqual(testing.layout_problems(win), [])
        # A tool opened from the Tools menu "in window" gets one too
        second = self.app.open_window(NotesPanel)
        self.assertTrue(self.app.is_floating(second))
        self.assertEqual(self.app.tab_title(second), "Notes")
        self.assertIsNot(second, notes)

        # Its window's x closes the tool...
        self.app.dock.close("reader")                  # what the window's x does
        self.assertNotIn(reader, self.app.panels)
        self.assertFalse(reader.winfo_exists())
        # ...unless it says no: notes not saved, and Cancel
        second.text.insert("1.0", "unsaved")
        with mock.patch("notes.panel.ask_yes_no_cancel", return_value=None):
            self.app.dock.close(self.app.dock.panel_of(second).name)
        self.assertIn(second, self.app.panels)
        self.assertTrue(self.app.is_floating(second))
        # The Tools menu opens the Reader again, as a tab
        again = self.app.open_tab(ReaderPanel)
        self.assertFalse(self.app.is_floating(again))
        self.assertIs(self.app.current_panel(), again)

    def test_ctrl_w_in_a_tools_own_window_closes_that_tool(self):
        """Shortcuts work in a tool's own window too (bind_key). Skipped
        where the window can't get the keyboard focus (see test_reader)."""
        verse = self.panel(VerseReferencerPanel)
        self.app.bring_to_front(verse)
        self.app.tab_to_window()
        pump(self.app, 0.1)
        verse.focus_force()
        pump(self.app, 0.1)
        if self.app.root.focus_get() is None:
            self.skipTest("this window can't get the keyboard focus here")
        self.panel(NotesPanel).text.focus_force()         # typing in the main window,
        pump(self.app, 0.1)
        verse.focus_force()                                # then in Verse Referencer's
        pump(self.app, 0.1)
        verse.event_generate("<Control-w>")
        pump(self.app, 0.1)
        self.assertNotIn(verse, self.app.panels)
        self.assertEqual(len(self.app.panels), 3)

    def test_the_arrangement_is_kept_for_next_time(self):
        root = self.app.root
        root.geometry("1200x700+0+0")
        pump(self.app, 0.2)
        self.app.dock.dock("reader", "greek_analysis", "right")
        notes = self.panel(NotesPanel)
        self.app.bring_to_front(notes)
        self.app.tab_to_window()
        pump(self.app, 0.1)
        self.app.root.tk.call("wm", "geometry", self.window_of(notes), "700x500+30+40")
        pump(self.app, 0.1)
        layout = self.app.dock.layout
        self.app.quit()
        with open(bible_study.SETTINGS_FILE, encoding="utf-8") as f:
            saved = json.load(f)["layout"]
        self.assertEqual(saved["main"], layout)
        self.assertEqual(list(saved["floating"]), ["notes"])

        self.app = again = bible_study.make_app()
        pump(again, 0.2)
        self.assertEqual(again.dock.layout, layout)
        notes = self.panel(NotesPanel)
        self.assertTrue(again.is_floating(notes))
        geometry = str(again.root.tk.call("wm", "geometry", self.window_of(notes)))
        self.assertTrue(geometry.startswith("700x500"), geometry)
        again.quit()

        # A layout that can't be used (a hand edit): one row of tabs instead
        with open(bible_study.SETTINGS_FILE, encoding="utf-8") as f:
            settings = json.load(f)
        settings["layout"]["main"] = {"tabs": "not a list"}
        with open(bible_study.SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(settings, f)
        self.app = bible_study.make_app()
        pump(self.app, 0.1)
        self.assertEqual(self.app.dock.layout, dock.group(
            "notes", "verse_referencer", "reader", "greek_analysis"))
        self.assertFalse(any(self.app.is_floating(t) for t in self.app.panels))

    # ---- no docking where the screen has no room -------------------------------

    def room(self, w, h):
        """Pretend the screen has room for w x h (so these tests don't
        depend on the screen they run on), and catch what the user is told."""
        told = []
        for patcher in (mock.patch.object(toolkit_app._ToolDock, "room", return_value=(w, h)),
                        mock.patch.object(toolkit_app, "show_info",
                                          side_effect=lambda m, t="": told.append((t, m)))):
            patcher.start()
            self.addCleanup(patcher.stop)
        return told

    def test_no_docking_where_the_screen_has_no_room(self):
        told = self.room(1000, 700)
        self.app.root.geometry("1000x650+0+0")
        pump(self.app, 0.2)
        notes = self.panel(NotesPanel)
        before = json.loads(json.dumps(self.app.dock.layout))

        # Notes dragged beside the others: they'd need more than 1000 px
        row = self.app.dock.widgets[id(dock.group_of(self.app.dock.layout, "reader"))]
        self.drag_tab(notes, (row.winfo_rootx() + row.winfo_width() * 9 // 10,
                              row.winfo_rooty() + row.winfo_height() // 2))
        self.assertEqual(self.app.dock.layout, before, "refused")
        self.assertEqual(self.app.dock.outline[0].winfo_manager(), "", "no outline")
        self.assertEqual(len(told), 1)
        title, message = told[0]
        self.assertEqual(title, "Not enough room")
        self.assertIn("There isn't room on this screen to put Notes there", message)
        self.assertIn("this screen has room for 1,000 × 700", message)
        self.assertIn("Drop it on the middle of a tool to make them tabs", message)

        # the same asked for in code, and above / below
        self.app.dock.dock("notes", "reader", "right")
        self.app.dock.dock("notes", "reader", "bottom")
        self.assertEqual(self.app.dock.layout, before)
        self.assertEqual(len(told), 3)

        # A window of its own, and tabs, are always allowed
        self.drag_tab(notes, (self.app.root.winfo_rootx() + 80, self.app.root.winfo_rooty() + 80),
                      ctrl=True)
        self.assertTrue(self.app.is_floating(notes))
        self.app.dock.dock("notes", "reader", "center")
        self.assertIn("notes", dock.group_of(self.app.dock.layout, "reader")["tabs"])
        self.assertEqual(len(told), 3)

    def test_back_from_its_own_window_where_its_place_has_no_room(self):
        notes = self.panel(NotesPanel)
        with mock.patch.object(toolkit_app._ToolDock, "room", return_value=(9000, 9000)):
            self.app.dock.dock("notes", "reader", "right")
            self.app.bring_to_front(notes)
            self.app.tab_to_window()             # its place: right of the others
        told = self.room(1000, 700)              # now a smaller screen
        self.app.dock_back(notes)
        self.assertFalse(self.app.is_floating(notes))
        self.assertEqual(self.app.dock.layout["tabs"],
                         ["verse_referencer", "reader", "greek_analysis", "notes"], "a tab")
        self.assertIn("to put Notes back where it was", told[0][1])
        self.assertIn("It's a tab with the other tools instead.", told[0][1])

    def test_opening_a_tool_where_there_is_no_room_among_the_others(self):
        with mock.patch.object(toolkit_app._ToolDock, "room", return_value=(9000, 9000)):
            self.app.dock.dock("notes", "reader", "right")
            self.app.bring_to_front(self.panel(NotesPanel))
        self.room(1000, 700)
        highlights = self.app.open_tab(HighlightsPanel)
        self.assertTrue(self.app.is_floating(highlights), "a window of its own")
        pump(self.app, 0.2)                      # Windows shows a new window a moment later
        self.assertTrue(highlights.winfo_viewable())

    def test_reopening_a_tool_where_there_is_no_room_among_the_others(self):
        """Measured before Tk had worked out its size, a reopened tool used to
        pass the room check, be refused by the dock, and end up nowhere."""
        self.install_database()
        self.app.publish(DATABASE_MESSAGE)
        self.app.close_tab(self.panel(GreekAnalysisPanel))
        with mock.patch.object(toolkit_app._ToolDock, "room", return_value=(9000, 9000)):
            self.app.dock.dock("notes", "reader", "right")
            self.app.bring_to_front(self.panel(ReaderPanel))
        rw = self.app.dock.size_needed(self.app.dock.layout)[0] + 10   # room for these only
        told = self.room(rw, 9000)
        greek = self.app.open_tab(GreekAnalysisPanel)
        pump(self.app, 0.2)
        self.assertTrue(self.app.is_floating(greek), "a window of its own")
        self.assertTrue(greek.winfo_viewable())
        self.assertEqual(told, [])

    def test_a_layout_saved_on_a_bigger_screen(self):
        with mock.patch.object(toolkit_app._ToolDock, "room", return_value=(9000, 9000)):
            self.app.dock.dock("notes", "reader", "right")
        self.app.quit()
        told = self.room(1000, 700)
        self.app = bible_study.make_app()
        pump(self.app, 0.5)                      # the message waits for the window
        self.assertEqual(self.app.dock.layout, dock.group(
            "notes", "verse_referencer", "reader", "greek_analysis"))
        self.assertEqual(told[0][0], "Tools arranged as tabs")
        self.assertIn("for a bigger screen", told[0][1])

    def test_side_by_side_in_less_room_than_they_ask_for(self):
        """Text boxes and tables scroll, so only the rest has to fit: two
        tools side by side in less width than they ask for, nothing cut off."""
        self.install_database()
        self.app.publish(DATABASE_MESSAGE)
        for tool in (ReaderPanel, GreekAnalysisPanel):
            self.app.close_tab(self.panel(tool))
        pump(self.app, 0.2)
        dock_ = self.app.dock
        new = dock_.would_be("notes", "verse_referencer", "right")
        need_w, need_h = dock_.size_needed(new)
        asked = sum(dock_.panels[n].body.winfo_reqwidth() for n in ("notes", "verse_referencer"))
        self.assertLess(need_w, asked)
        told = self.room(need_w, need_h + 200)
        dock_.dock("notes", "verse_referencer", "right")
        self.assertEqual(told, [])
        self.assertEqual(dock.panels_in(dock_.layout), ["verse_referencer", "notes"])
        root = self.app.root
        root.geometry("%dx%d" % root.minsize())
        pump(self.app, 0.3)
        self.assertLessEqual(root.winfo_width(), need_w + 40, "the window can be that narrow")
        self.assertEqual(testing.layout_problems(root), [])

    def test_a_divider_cannot_squeeze_a_docked_tool(self):
        root = self.app.root
        new = self.app.dock.would_be("notes", "reader", "right")
        (need_w, need_h), (room_w, room_h) = self.app.dock.size_needed(new), self.app.dock.room()
        if need_w > room_w or need_h > room_h:
            self.skipTest(f"this screen is too small for two tools side by side ({room_w} px)")
        self.app.dock.dock("notes", "reader", "right")
        root.geometry(f"{room_w}x{room_h}+0+0")
        pump(self.app, 0.3)
        pane = self.app.dock.widgets[id(self.app.dock.layout)]
        pane.sashpos(0, 60)                      # the divider dragged far left
        pump(self.app, 0.3)
        left = pane.nametowidget(pane.panes()[0])
        self.assertGreaterEqual(left.winfo_width(),
                                self.app.dock.need(self.app.dock.layout["children"][0]),
                                "pushed back to what the tools need")

    def test_setup_window(self):
        setup = open_setup(self.app, first_time=True)
        self.assertIs(open_setup(self.app), setup)            # only one Setup window
        self.assertEqual(setup.db_status.get(), "✗ Not installed.")
        self.assertTrue(setup.key_status.get().startswith("✗ Not set"))
        self.assertEqual(setup.folder_status.get(), "✓ Highlights can be saved here.")
        setup.close()
        self.assertTrue(self.app.settings[checks.SETTING_DONE])
        self.assertEqual(self.app.settings[checks.SETTING_TRANSLATION], "ASV")

    def test_the_window_opens_where_it_was(self):
        """ToolApp saves the window's place with the theme (window_state) and
        opens there next time (restore_window)."""
        min_w, min_h = self.app.root.minsize()
        w, h = max(900, min_w + 20), max(600, min_h + 20)
        self.app.set_theme("Dark")
        self.app.root.geometry(f"{w}x{h}+15+25")
        pump(self.app, 0.2)
        state = self.app.root.state()
        if state != "normal":
            # e.g. a Windows test machine running the tests with no desktop
            self.skipTest(f"the window is {state!r} here, not shown normally, "
                          "so it has no place to save")
        self.app.quit()
        with open(bible_study.SETTINGS_FILE, encoding="utf-8") as f:
            saved = json.load(f)
        self.assertTrue(saved["window"]["geometry"].startswith(f"{w}x{h}"), saved)
        self.assertIs(saved["window"]["maximized"], False)
        self.assertEqual(saved["theme"], "Dark")
        again = bible_study.make_app()
        self.addCleanup(testing.close_window, again.root)
        pump(again, 0.2)
        self.assertEqual((again.root.winfo_width(), again.root.winfo_height()), (w, h))

    def test_themes(self):
        self.install_database()
        self.app.publish(DATABASE_MESSAGE)
        self.app.open_tab(HighlightsPanel)
        for name in ("Dark", "High contrast dark", "Light"):
            self.app.set_theme(name)
            pump(self.app, 0.05)
        tool = self.panel(GreekAnalysisPanel)                 # rows follow the theme
        self.assertEqual(str(tool.view.tree.tag_configure("alt", "background")),
                         themes.current()["alt_row"])

    def test_nothing_cut_off_or_squeezed(self):
        """Every tool, with the Greek database installed and not, at a big
        size and at the smallest the window allows, and the Setup window."""
        self.app.open_tab(HighlightsPanel, select=False)
        hl.store(self.app).set(hl.verse_key("John", 3, 16), 0, kind="verse", book="John",
                               chapter=3, verse=16, text="")
        self.app.publish(hl.MESSAGE)
        open_setup(self.app, first_time=True)
        root = self.app.root
        for installed in (False, True):
            if installed:
                self.install_database()
                self.app.publish(DATABASE_MESSAGE)
                self.panel(GreekAnalysisPanel).view.go("John", 3, 16)
            for size in ((1200, 800), root.minsize()):
                root.geometry("%dx%d" % size)
                for tool in self.app.panels:
                    self.app.bring_to_front(tool)
                    pump(self.app, 0.15)          # wrapped text reflows after a resize
                    with self.subTest(installed=installed, size=size,
                                      tab=self.app.tab_title(tool)):
                        self.assertEqual(testing.layout_problems(root), [])
        setup = [w for w in root.winfo_children() if isinstance(w, tk.Toplevel)]
        self.assertEqual(len(setup), 1)
        self.assertEqual(testing.layout_problems(setup[0]), [])

    def test_smallest_size_fits_the_tools(self):
        root = self.app.root
        self.app.open_tab(HighlightsPanel)
        pump(self.app, 0.1)
        root.update_idletasks()
        width, height = root.minsize()
        # What the tools need with their text boxes and tables (which scroll)
        # small: test_nothing_cut_off_or_squeezed shows that's enough
        need_w, need_h = self.app.dock.size_needed(self.app.dock.layout)
        self.assertGreaterEqual(width, min(need_w, root.winfo_screenwidth() - 40))
        self.assertGreaterEqual(height, min(need_h, root.winfo_screenheight() - 100))


class DamagedDatabaseTests(TempFiles):
    def test_program_starts_and_explains(self):
        """A damaged database used to stop the program at start-up (the Greek
        tab opens first); now the tab says so, and Setup can replace it."""
        with open(self.db_path, "wb") as f:
            f.write(b"junk" * 1000)
        app = bible_study.make_app()
        self.addCleanup(testing.close_window, app.root)
        pump(app, 0.1)
        tool = next(p for p in app.panels if type(p) is GreekAnalysisPanel)
        self.assertIsNone(tool.view)
        shown = [testing.text_of(w) for w in testing.widgets(tool)]
        self.assertIn("The word database can't be read", shown)
        self.assertTrue(checks.needs_setup(app.settings))
        john = make_reference("John", 3, 16)
        self.assertNotIn("Open in Greek tool",
                         [label for label, _f in app.actions_for(KIND, john)])

        # not read again on every right-click: only once Setup installs a new one
        with mock.patch.object(greek_panel, "WordDB", side_effect=AssertionError("read again")):
            app.actions_for(KIND, john)
        app.root.geometry("1200x800")
        app.bring_to_front(tool)
        pump(app, 0.15)
        self.assertEqual(testing.layout_problems(app.root), [])
        os.remove(self.db_path)
        self.install_database()
        app.publish(DATABASE_MESSAGE)                      # as Setup does
        self.assertIsNotNone(tool.view)
        self.assertIn("Open in Greek tool", [label for label, _f in app.actions_for(KIND, john)])


class HostedTests(TempFiles):
    def test_built_into_another_programs_window(self):
        """hosted_gui(host): the same program in an area of another window
        (toolkit/hosting.py), which it leaves when it closes."""
        root = testing.new_window()
        self.addCleanup(testing.close_window, root)
        area = ttk.Frame(root)
        area.pack(fill="both", expand=True)
        app = bible_study.hosted_gui(Host(area))
        self.assertIs(app.root, root)
        self.assertEqual(len(app.panels), 4)
        self.assertEqual(len(dock.panels_in(app.dock.layout)), 4)
        root.update()
        self.assertTrue(app.quit())
        self.assertFalse(area.winfo_exists())
        self.assertTrue(root.winfo_exists())


if __name__ == "__main__":
    unittest.main()
