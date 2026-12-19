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
from first_run import checks                                        # noqa: E402
from first_run.window import DATABASE_MESSAGE, KEY_MESSAGE, open_setup  # noqa: E402
from greek_analysis_tool import greek_analysis_tool as greek       # noqa: E402
from greek_analysis_tool import panel as greek_panel               # noqa: E402
from greek_analysis_tool.panel import GreekAnalysisPanel           # noqa: E402
from highlights.panel import HighlightsPanel                       # noqa: E402
from notes.panel import NotesPanel                                  # noqa: E402
from shared import highlights as hl                                 # noqa: E402
from shared.references import KIND, make_reference                  # noqa: E402
from toolkit import settings as toolkit_settings                    # noqa: E402
from toolkit import testing, themes                                 # noqa: E402
from toolkit.hosting import Host                                    # noqa: E402
from verse_referencer import bible_refs                             # noqa: E402
from verse_referencer.panel import VerseReferencerPanel            # noqa: E402

# A few real words, enough for every column: (book_id, chapter, verse,
# word_num, greek, translit, english, strongs, gloss, lemma, grammar,
# grammar_full, in_na)
WORDS = [
    (1, 1, 1, 1, "Βίβλος", "Biblos", "[The] book", "976", "book", "βίβλος", "N-NSF",
     "Noun, Nominative, Singular, Feminine", 1),
    (1, 1, 1, 2, "γενέσεως", "geneseōs", "of [the] genealogy", "1078", "origin", "γένεσις",
     "N-GSF", "Noun, Genitive, Singular, Feminine", 1),
    (1, 1, 2, 1, "Ἀβραὰμ", "Abraam", "Abraham", "11", "Abraham", "Ἀβραάμ", "N-PRI",
     "Noun, Proper, Indeclinable", 1),
    (4, 3, 16, 1, "Οὕτως", "Houtōs", "So", "3779", "thus", "οὕτω", "ADV", "Adverb", 1),
    (4, 3, 16, 2, "γὰρ", "gar", "for", "1063", "for", "γάρ", "CONJ", "Conjunction", 1),
    (4, 3, 16, 3, "ἠγάπησεν", "ēgapēsen", "loved", "25", "to love", "ἀγαπάω", "V-AAI-3S",
     "Verb, Aorist, Active, Indicative, 3rd, Singular", 1),
    (4, 3, 16, 4, "μονογενῆ", "monogenē", "only begotten", "3439", "only", "μονογενής",
     "A-ASM", "Adjective, Accusative, Singular, Masculine", 1),
    (4, 3, 16, 5, "αὐτοῦ", "autou", "of him", "846", "he/she/it/self", "αὐτός", "P-GSM",
     "Personal pronoun, Genitive, Singular, Masculine", 0),
]


def make_word_db(path):
    """A small database with the real one's tables (build/build_db.py): all
    27 books, a few words in Matthew 1 and John 3."""
    nt = list(bible_refs.BOOK_INFO.items())[-27:]
    db = sqlite3.connect(path)
    db.executescript("""
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE books (id INTEGER PRIMARY KEY, code TEXT, name TEXT, chapters INTEGER);
        CREATE TABLE words (
            id INTEGER PRIMARY KEY, book_id INTEGER, chapter INTEGER, verse INTEGER,
            word_num INTEGER, greek TEXT, translit TEXT, english TEXT, strongs TEXT,
            dstrong TEXT, strongs_gloss TEXT, lemma TEXT, grammar TEXT, grammar_full TEXT,
            word_type TEXT, in_na INTEGER, editions TEXT, greek_plain TEXT,
            lemma_plain TEXT, translit_plain TEXT, search_all TEXT);
    """)
    db.executemany("INSERT INTO books VALUES (?,?,?,?)",
                   [(n, code, name, chapters) for n, (name, (code, chapters)) in
                    enumerate(nt, 1)])
    for (book, ch, vs, num, gk, tr, en, st, gloss, lemma, gram, full, na) in WORDS:
        everything = " | ".join([greek.plain(gk), greek.plain(lemma), greek.plain(tr),
                                 en.lower(), gloss.lower(), gram.lower(), full.lower(),
                                 "g" + st])
        db.execute("""INSERT INTO words (book_id, chapter, verse, word_num, greek, translit,
                      english, strongs, dstrong, strongs_gloss, lemma, grammar, grammar_full,
                      word_type, in_na, editions, greek_plain, lemma_plain, translit_plain,
                      search_all) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                   (book, ch, vs, num, gk, tr, en, st, "G" + st, gloss, lemma, gram, full,
                    "", na, "", greek.plain(gk), greek.plain(lemma), greek.plain(tr),
                    everything))
    db.executemany("INSERT INTO meta VALUES (?,?)",
                   [("attribution", "Test data"), ("changes", "None"), ("built", "2026-12-18")])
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
                (hl, "HIGHLIGHTS_FILE", os.path.join(self.dir, "highlights.json")),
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
        self.assertEqual(len(db.books), 27)
        self.assertEqual(len(db.chapter(4, 3)), 4)                     # not in NA left out
        self.assertEqual(len(db.chapter(4, 3, include_non_na=True)), 5)
        rows, total = db.search("G25", "Any field")
        self.assertEqual((total, rows[0][4]), (1, "ἠγάπησεν"))
        rows, _total = db.search("ηγαπησεν", "Greek")                  # accents ignored
        self.assertEqual(len(rows), 1)

    def test_damaged_highlights_file_is_kept(self):
        with open(hl.HIGHLIGHTS_FILE, "w", encoding="utf-8") as f:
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
        self.assertEqual((ok, message), (False, "The file is incomplete (27 books, 8 words)."))
        self.assertEqual(sorted(os.listdir(self.dir)), [name])           # no stray files
        self.assertEqual(len(greek.WordDB(path).books), 27)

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
        titles = [self.app.notebook.tab(t, "text") for t in self.app.notebook.tabs()]
        self.assertEqual(titles, ["Notes", "Verse Referencer", "Reader", "Greek Analysis"])

    def test_greek_tool_waits_for_database_then_rebuilds(self):
        tool = self.panel(GreekAnalysisPanel)
        john = make_reference("John", 3, 16)
        self.assertIsNone(tool.view)
        self.assertNotIn("Open in Greek tool", self.labels(john))

        self.install_database()
        self.app.publish(DATABASE_MESSAGE)                    # as Setup does
        self.assertIsNotNone(tool.view)                       # rebuilt in place
        self.assertIn("Open in Greek tool", self.labels(john))
        self.assertNotIn("Open in Greek tool", self.labels(make_reference("Psalms", 23, 1)))

        dict(self.app.actions_for(KIND, john))["Open in Greek tool"]()
        self.assertIs(self.app.current_panel(), tool)
        word = tool.view.selected_word()
        self.assertEqual((word["book"], word["chapter"], word["verse"]), ("John", 3, 16))

        # Prev at the very first chapter is disabled; Next steps through the books
        tool.view.go("Matthew", 1)
        self.assertTrue(tool.view.btn_prev.instate(["disabled"]))
        tool.view.step(1)
        self.assertEqual((tool.view.v_book.get(), tool.view.v_chapter.get()), ("Matthew", "2"))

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
        self.assertEqual(self.app.notebook.tab(notes, "text"), "n.txt")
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
        self.assertEqual(self.app.notebook.tab(notes, "text"), "good.txt *")
        self.assertTrue(notes.save())                         # Ctrl+S: back to good.txt
        with open(good, encoding="utf-8") as f:
            self.assertEqual(f.read(), "John 3:16 more")

    def test_actions_and_highlights_reach_every_tool(self):
        notes = self.panel(NotesPanel)
        ref = make_reference("John", 3, 16)
        self.assertNotIn("Add to notes", [l for l, _f in self.app.actions_for(
            KIND, ref, exclude=NotesPanel)])

        # "Add to notes" from another tool, without leaving it
        self.app.notebook.select(1)
        dict(self.app.actions_for(KIND, ref))["Add to notes"]()
        self.assertIs(self.app.current_panel(), self.panel(VerseReferencerPanel))
        self.assertIn("John 3:16", notes.text.get("1.0", "end"))
        pump(self.app, 0.6)
        self.assertEqual(self.app.notebook.tab(notes, "text"), "Notes *")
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
        self.assertIn("hl1", notes.text.tag_names("1.1"))
        self.assertTrue(os.path.exists(hl.HIGHLIGHTS_FILE))   # saved, in the test folder

    def test_move_between_tab_and_window_keeps_state(self):
        notes = self.panel(NotesPanel)
        notes.text.insert("1.0", "keep me: Rom 8:28")
        self.app.notebook.select(notes)
        self.app.tab_to_window()
        moved = self.panel(NotesPanel)
        self.assertIsNot(moved, notes)
        self.assertNotEqual(moved.master, self.app.notebook)
        self.assertEqual(moved.text.get("1.0", "end-1c"), "keep me: Rom 8:28")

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
                for index in range(len(self.app.notebook.tabs())):
                    self.app.notebook.select(index)
                    pump(self.app, 0.15)          # wrapped text reflows after a resize
                    with self.subTest(installed=installed, size=size,
                                      tab=self.app.notebook.tab(index, "text")):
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
        self.assertGreaterEqual(width, min(root.winfo_reqwidth(), root.winfo_screenwidth() - 40))
        self.assertGreaterEqual(height, min(root.winfo_reqheight(),
                                            root.winfo_screenheight() - 100))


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
        self.assertIn("The Greek word database can't be read", shown)
        self.assertTrue(checks.needs_setup(app.settings))
        john = make_reference("John", 3, 16)
        self.assertNotIn("Open in Greek tool",
                         [label for label, _f in app.actions_for(KIND, john)])

        # not read again on every right-click: only once Setup installs a new one
        with mock.patch.object(greek_panel, "WordDB", side_effect=AssertionError("read again")):
            app.actions_for(KIND, john)
        app.root.geometry("1200x800")
        app.notebook.select(tool)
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
        self.assertEqual(len(app.notebook.tabs()), 4)
        root.update()
        self.assertTrue(app.quit())
        self.assertFalse(area.winfo_exists())
        self.assertTrue(root.winfo_exists())


if __name__ == "__main__":
    unittest.main()
