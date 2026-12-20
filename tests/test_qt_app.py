"""
Automated checks for the Qt version of Bible Study (bible_study_qt.py and
qt_app/). Skipped when PySide6 isn't installed.

Run from the bible_study_tools folder:   py -m unittest discover -s tests
They draw off screen (Qt's "offscreen" platform) unless QT_QPA_PLATFORM is
set, so they need no display. Every file they write goes to a temporary
folder, never next to the program or into your own settings.
"""

import os
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtGui import QFont, QFontInfo
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import (QApplication, QDockWidget, QLabel, QMessageBox,
                                   QToolButton)
except ImportError:              # no PySide6: the tkinter version's tests still run
    QApplication = None

if QApplication is not None:
    import bible_study_qt                                            # noqa: E402
    from qt_app import themes as qt_themes                           # noqa: E402
    from qt_app.tools.greek import GreekPanel, hebrew_font            # noqa: E402
    from qt_app.widgets import shown_columns                         # noqa: E402

from bible_core import highlights as core_hl                          # noqa: E402
from bible_core.references import KIND, make_reference                # noqa: E402
from bible_core.words import WordDB                                   # noqa: E402
from first_run import checks                                         # noqa: E402
from test_bible_study import make_word_db                             # noqa: E402
from test_bible_study import BERESHIT, ELOHIM, NELKHAH                 # noqa: E402
from test_reader import ABRAAM, BIBLOS, EGAPESEN, add_bsb               # noqa: E402

QAPP = None


def setUpModule():
    global QAPP
    if QApplication is not None:
        QAPP = QApplication.instance() or QApplication([])


def pump(seconds=0.05, until=None):
    """Let Qt handle events for a while (or until until() is True)."""
    end = time.time() + seconds
    while True:
        QAPP.processEvents()
        if until and until():
            return True
        if time.time() >= end:
            return until is None
        time.sleep(0.01)


@unittest.skipIf(QApplication is None, "PySide6 isn't installed")
class QtTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.db_path = os.path.join(self.dir, "nt.sqlite")
        for target, name, value in (
                (bible_study_qt, "SETTINGS_FILE", os.path.join(self.dir, "settings.json")),
                (core_hl, "HIGHLIGHTS_FILE", os.path.join(self.dir, "highlights.json")),
                (checks, "DB_PATH", self.db_path),
                (checks, "ROOT", self.dir),
                (checks, "_saved_key", lambda: ""),            # never the real key
                (GreekPanel, "WordDB", lambda: WordDB(self.db_path)),
                (GreekPanel, "_db", None),
                (GreekPanel, "_db_problem", None)):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        os.environ.pop(checks.KEY_NAME, None)
        self.messages = []
        for name in ("warning", "information"):
            patcher = mock.patch.object(QMessageBox, name,
                                        lambda parent, title, text, *a, **k:
                                        self.messages.append(text))
            patcher.start()
            self.addCleanup(patcher.stop)

    def start(self, database=True, bsb=True, tabs_only=False):
        if database:
            make_word_db(self.db_path)
            if bsb:
                add_bsb(self.db_path)
        app = bible_study_qt.make_app(tabs_only=tabs_only)
        app.resize(1300, 850)
        app.show()
        self.addCleanup(self.close, app)
        pump(0.1)
        return app

    def close(self, app):
        for panel in app.panels.values():
            panel.on_close = lambda: True           # no "save your notes?" questions
        app.close()
        app.deleteLater()
        pump()

    # ---- the window ----------------------------------------------------------------

    def test_start_tools_open_as_one_row_of_tabs(self):
        app = self.start()
        self.assertEqual(list(app.panels), bible_study_qt.START_TABS)
        first = app.docks[bible_study_qt.START_TABS[0]]
        self.assertEqual(set(app.tabifiedDockWidgets(first)),
                         {app.docks[t] for t in bible_study_qt.START_TABS[1:]})

    def test_the_arrangement_is_saved_and_restored(self):
        app = self.start()
        app.show_tool(bible_study_qt.HighlightsPanel)
        app.float_tool(app.panels[bible_study_qt.ReaderPanel])
        pump(0.1)
        self.assertTrue(app.docks[bible_study_qt.ReaderPanel].isFloating())
        app.close()
        pump(0.1)
        again = bible_study_qt.make_app()
        self.addCleanup(self.close, again)
        again.show()
        pump(0.1)
        self.assertIn(bible_study_qt.HighlightsPanel, again.panels)
        self.assertTrue(again.docks[bible_study_qt.ReaderPanel].isFloating())
        again.dock_all()
        pump(0.1)
        self.assertFalse(any(d.isFloating() for d in again.docks.values()))

    def test_tabs_only_for_a_small_screen(self):
        app = self.start(tabs_only=True)
        self.assertEqual(app.tabs.count(), len(bible_study_qt.START_TABS))
        self.assertEqual(app.findChildren(QDockWidget), [])
        app.show_tool(bible_study_qt.ReaderPanel)
        self.assertIs(app.tabs.currentWidget(), app.panels[bible_study_qt.ReaderPanel])

    def test_theme_changes_and_is_remembered(self):
        app = self.start()
        app.set_theme("Dark")
        self.assertEqual(QAPP.palette().window().color().name(),
                         qt_themes.PALETTES["Dark"]["bg"])
        self.assertEqual(app.settings["theme"], "Dark")
        app.set_theme("Light")

    def test_themes_are_the_tkinter_ones(self):
        from toolkit import themes as tk_themes
        self.assertEqual(qt_themes.PALETTES, tk_themes.PALETTES)

    def test_closing_a_tool_and_opening_it_again(self):
        app = self.start()
        notes = app.panels[bible_study_qt.NotesPanel]
        self.assertTrue(app.close_tool(notes))
        pump()
        self.assertNotIn(bible_study_qt.NotesPanel, app.panels)
        self.assertIsNot(app.show_tool(bible_study_qt.NotesPanel), notes)

    # ---- without a database -------------------------------------------------------

    def test_without_a_database_setup_is_offered_then_the_tools_appear(self):
        app = self.start(database=False)
        greek = app.panels[GreekPanel]
        reader = app.panels[bible_study_qt.ReaderPanel]
        self.assertIsNone(greek.table)
        self.assertIsNone(reader.text)
        make_word_db(self.db_path)
        add_bsb(self.db_path)
        app.publish(checks.DATABASE_MESSAGE)             # as Setup does
        pump()
        self.assertIsNotNone(app.panels[GreekPanel].table)
        self.assertIsNotNone(app.panels[bible_study_qt.ReaderPanel].text)

    def test_setup_window_opens(self):
        app = self.start(database=False)
        window = app.open_setup()
        pump()
        self.assertTrue(window.isVisible())
        self.assertIn("Not installed", window.db_status.text())
        self.assertTrue(window.db_status.text().startswith("× "))   # a sign every font has
        window.done()
        pump()
        self.assertFalse(window.container.isVisible())
        self.assertTrue(app.settings.get(checks.SETTING_DONE))

    def test_on_a_phone_setup_is_a_tab_that_fits_the_screen(self):
        app = self.start(database=False, tabs_only=True)
        app.resize(411, 860)                            # a phone's width
        page = bible_study_qt.open_setup(app, first_time=True)
        pump(0.1)
        self.assertIs(app.tabs.currentWidget(), page.container)
        self.assertEqual(app.tabs.tabText(app.tabs.currentIndex()), "Setup")
        self.assertIn("Menu > Tools > Setup...", page.findChild(type(page.db_status)).text())
        self.assertLessEqual(page.width(), page.container.viewport().width())
        self.assertLessEqual(page.minimumSizeHint().width(), 411)
        self.assertIsNone(app.current_panel())          # Ctrl+W leaves it alone
        self.assertIs(bible_study_qt.open_setup(app), page)         # only one
        page.done()
        pump()
        self.assertEqual(app.tabs.indexOf(page.container), -1)
        self.assertTrue(app.settings.get(checks.SETTING_DONE))

    def test_on_a_phone_the_menus_are_on_a_menu_button(self):
        app = self.start(tabs_only=True)
        self.assertFalse(app.menuBar().isVisible())
        # One flat menu (Android can't tap a submenu's items), in sections
        actions = app.menu_button.menu().actions()
        self.assertEqual([a.text() for a in actions if a.isSeparator() and a.text()],
                         ["Tools", "Window", "Theme"])
        self.assertFalse(any(a.menu() for a in actions))
        # No key shortcuts shown (nothing to press on a phone), and room to
        # spare, so the longest names aren't cut short
        self.assertFalse(any(a.shortcut().toString() for a in actions))
        menu = app.menu_button.menu()
        for _twice in range(2):                         # and no wider the second time
            menu.popup(app.menu_button.mapToGlobal(app.menu_button.rect().bottomLeft()))
            pump(0.1)
            self.assertEqual(menu.width(), menu.property("natural_width") + 24)
            menu.close()
        dict((a.text(), a) for a in actions)["Highlights"].trigger()
        self.assertIs(app.tabs.currentWidget(), app.panels[bible_study_qt.HighlightsPanel])

    def test_on_a_phone_back_closes_the_menu_or_dialog_on_top(self):
        from PySide6.QtCore import QEvent
        from PySide6.QtGui import QKeyEvent
        from PySide6.QtWidgets import QDialog
        app = self.start(tabs_only=True)
        back_key = QAPP.back_key

        def back(widget):
            """Press and release Back on widget: True if each was taken."""
            taken = []
            for kind in (QEvent.KeyPress, QEvent.KeyRelease):
                event = QKeyEvent(kind, Qt.Key_Back, Qt.NoModifier)
                taken.append(back_key.eventFilter(widget, event))
            return taken

        menu = app.menu_button.menu()                   # the Menu button's menu
        menu.popup(app.menu_button.mapToGlobal(app.menu_button.rect().bottomLeft()))
        self.assertTrue(pump(1, until=lambda: QApplication.activePopupWidget() is menu))
        self.assertEqual(back(menu), [True, True])
        self.assertFalse(menu.isVisible())
        dialog = QDialog(app)                           # a dialog: Back is Cancel
        dialog.setModal(True)
        dialog.show()
        self.assertTrue(pump(1, until=lambda: QApplication.activeModalWidget() is dialog))
        self.assertEqual(back(dialog), [True, True])
        self.assertEqual(dialog.result(), QDialog.Rejected)
        self.assertFalse(dialog.isVisible())
        # Nothing open: Back is left to Android (the app goes to the background)
        pump(0.1)
        self.assertEqual(back(app), [False, False])
        self.assertTrue(app.isVisible())

    def test_on_a_phone_every_tool_fits_the_width(self):
        app = self.start(tabs_only=True)
        for tool in bible_study_qt.TOOLS:
            panel = app.show_tool(tool)
            with self.subTest(tool=tool.__name__):
                self.assertLessEqual(panel.minimumSizeHint().width(), 400)
        # Big enough for a finger: tick boxes and the tab row's arrows
        highlights = app.show_tool(bible_study_qt.HighlightsPanel)
        self.assertGreaterEqual(highlights.checks[0].sizeHint().height(), 32)
        arrows = app.tabs.tabBar().findChildren(QToolButton)
        self.assertEqual(len(arrows), 2)
        self.assertTrue(all(arrow.width() >= 36 for arrow in arrows))

    def test_on_a_phone_the_tables_fit_without_scrolling_sideways(self):
        app = self.start(tabs_only=True)
        app.resize(411, 860)
        ref = make_reference("Matthew", 1, 2)
        highlight = dict(app.actions_for(KIND, ref))["Highlight verse"]
        dict((label, f) for label, f, *_rest in highlight)["Yellow"]()
        greek = app.show_tool(GreekPanel)
        greek.go("Matthew", 1)
        reader = app.show_tool(bible_study_qt.ReaderPanel)
        reader.go("Matthew", 1)
        reader.choose(2)
        highlights = app.show_tool(bible_study_qt.HighlightsPanel)
        tables = {"Greek": (greek, greek.table), "Reader": (reader, reader.details),
                  "Highlights": (highlights, highlights.table)}
        for name, (panel, table) in tables.items():
            with self.subTest(table=name):
                app.show_tool(type(panel))
                pump(0.1)
                self.assertTrue(table.model().rowCount() > 0)
                self.assertEqual(table.horizontalScrollBar().maximum(), 0)
                shown = [table.horizontalHeader().model().headerData(c, Qt.Horizontal)
                         for c in shown_columns(table)]
                self.assertIn("Greek", shown)
        self.assertEqual(shown_columns(greek.table), [0, 1, 3, 4])   # Ref Greek English Strong's
        # Press and hold a heading: the other columns, to turn on
        app.show_tool(GreekPanel)
        pump(0.1)
        header = greek.table.horizontalHeader()
        header.customContextMenuRequested.emit(QPoint(10, 5))
        self.assertTrue(pump(1, until=lambda: QApplication.activePopupWidget() is not None))
        menu = QApplication.activePopupWidget()
        translit = dict((a.text(), a) for a in menu.actions())["Translit"]
        self.assertFalse(translit.isChecked())
        translit.trigger()
        menu.close()
        self.assertIn(2, shown_columns(greek.table))
        # Kept for next time
        self.assertIn(2, greek.save_state()["columns"])
        # A column turned on later is as wide as its heading
        app.show_tool(bible_study_qt.HighlightsPanel)
        pump(0.1)
        table = highlights.table
        table.horizontalHeader().customContextMenuRequested.emit(QPoint(10, 5))
        self.assertTrue(pump(1, until=lambda: QApplication.activePopupWidget() is not None))
        menu = QApplication.activePopupWidget()
        dict((a.text(), a) for a in menu.actions())["Highlighted"].trigger()
        menu.close()
        pump(0.1)
        self.assertIn(2, shown_columns(table))
        self.assertGreaterEqual(table.columnWidth(2),
                                table.horizontalHeader().sectionSizeHint(2))

    def test_on_a_phone_press_and_hold_opens_the_menu(self):
        app = self.start(tabs_only=True)
        self.assertLess(app.minimumSize().width(), 411)     # the phone sizes the window
        greek = app.show_tool(GreekPanel)
        pump(0.1)
        viewport = greek.table.viewport()
        where = greek.table.visualRect(greek.model.index(0, 1)).center()
        # A tap is only a tap
        QTest.mousePress(viewport, Qt.LeftButton, Qt.NoModifier, where)
        QTest.mouseRelease(viewport, Qt.LeftButton, Qt.NoModifier, where)
        pump(0.8)
        self.assertIsNone(QApplication.activePopupWidget())
        # Held: the row's menu, as a right-click gives
        QTest.mousePress(viewport, Qt.LeftButton, Qt.NoModifier, where)
        self.assertTrue(pump(2, until=lambda: QApplication.activePopupWidget() is not None))
        menu = QApplication.activePopupWidget()
        self.assertTrue(any(a.text().startswith("Highlight this word")
                            for a in menu.actions()))
        # A submenu is an item that opens its own menu once this one closes
        self.assertFalse(any(a.menu() for a in menu.actions()))
        colors = next(a for a in menu.actions() if a.text().startswith("Highlight this word ("))
        self.assertTrue(colors.text().endswith("..."))
        colors.trigger()
        menu.close()
        self.assertTrue(pump(1, until=lambda: QApplication.activePopupWidget() is not None))
        submenu = QApplication.activePopupWidget()
        dict((a.text(), a) for a in submenu.actions())["Green"].trigger()
        submenu.close()
        self.assertEqual(set(greek.model.colors), {1, None})    # that word, green
        QTest.mouseRelease(viewport, Qt.LeftButton, Qt.NoModifier, where)
        # Held but moved (a scroll): no menu
        QTest.mousePress(viewport, Qt.LeftButton, Qt.NoModifier, where)
        QTest.mouseMove(viewport, where + QPoint(0, 60))
        pump(0.8)
        self.assertIsNone(QApplication.activePopupWidget())
        QTest.mouseRelease(viewport, Qt.LeftButton, Qt.NoModifier, where + QPoint(0, 60))
        # Plain arrows: Android draws ◀ ▶ as emoji
        self.assertEqual((greek.prev.text(), greek.next.text()), ("\u2039 Prev", "Next \u203a"))
        # The hints say how
        self.assertIn("Press and hold", app.show_tool(bible_study_qt.ReaderPanel).detail.text())
        self.assertIn("Press and hold",
                      app.show_tool(bible_study_qt.HighlightsPanel).status.text())

    def test_the_key_text_suits_the_system(self):
        for windows, android, says, saves in (
                (True, False, "PowerShell", True),
                (False, True, "On Android", False),
                (False, False, "~/.profile", False)):
            with self.subTest(windows=windows, android=android), \
                    mock.patch.object(checks, "KEY_SAVED_BY_PROGRAM", windows), \
                    mock.patch.object(checks, "on_android", lambda: android):
                paragraphs, commands = checks.key_help()
                self.assertIn(says, " ".join(paragraphs) + (commands or ""))
                if not windows:
                    self.assertNotIn("Windows", " ".join(paragraphs))
                app = self.start(database=False)
                page = app.open_setup()
                self.assertEqual(page.key_buttons["Save key"].isEnabled(), saves)
                # On Android nothing to paste or press, and no warning
                self.assertEqual(page.key_controls.isHidden(), android)
                self.assertEqual(page.key_status.text().startswith("\u00d7"), not android)
                page.done()

    # ---- the Reader --------------------------------------------------------------------

    def test_reader_lays_out_the_chapter(self):
        app = self.start()
        reader = app.show_tool(bible_study_qt.ReaderPanel)
        reader.go("Matthew", 1)
        text = reader.text.toPlainText()
        self.assertTrue(text.startswith("Matthew 1\nThe Genealogy of Jesus\n"))
        self.assertIn("This is the record of the genealogy.", text)
        # Abraham's line is set in, as the BSB prints the genealogy
        doc = reader.text.document()
        block = doc.findBlock(reader.piece_span[3][0])
        self.assertEqual(block.text(), "2Abraham—and.")
        fmt = block.blockFormat()
        step = reader.text.fontMetrics().horizontalAdvance("0") * 3
        self.assertAlmostEqual(fmt.leftMargin(), 2 * step, delta=2)
        self.assertAlmostEqual(fmt.leftMargin() + fmt.textIndent(), step, delta=2)
        # supplied words in italics
        cursor = reader.text.textCursor()
        cursor.setPosition(reader.piece_span[1][0] + 1)
        self.assertTrue(cursor.charFormat().fontItalic())

    def test_clicking_a_word_lists_its_greek(self):
        app = self.start()
        reader = app.show_tool(bible_study_qt.ReaderPanel)
        reader.go("Matthew", 1)
        pump(0.1)
        start, _end = reader.piece_span[2]          # "of the genealogy"
        cursor = reader.text.textCursor()
        cursor.setPosition(start + 1)
        rect = reader.text.cursorRect(cursor)
        QTest.mouseClick(reader.text.viewport(), Qt.LeftButton, Qt.NoModifier,
                         QPoint(rect.left() + 2, rect.center().y()))
        pump()
        self.assertEqual(reader.chosen, 2)
        self.assertIn("translates this Greek word", reader.detail.text())
        self.assertEqual(reader.details.item(0, 1).text(), "γενέσεως")
        self.assertTrue(reader.btn_greek.isEnabled())
        # Between pieces (the margin left of the text) is no piece
        self.assertIsNone(reader.piece_at(QPoint(1, rect.center().y())))

    def test_reader_and_greek_tool_follow_each_other(self):
        app = self.start()
        reader = app.show_tool(bible_study_qt.ReaderPanel)
        reader.go("Matthew", 1)
        reader.choose(1)
        reader.open_in_greek()
        greek = app.panels[GreekPanel]
        pump(0.2)
        self.assertEqual([greek.model.rows[r][WordDB.ID] for r in greek.selected_rows()],
                         [BIBLOS])
        # Words selected in the Greek tool are marked in the chapter the Reader shows
        reader.go("John", 3)
        GreekPanel.show_words(app, [EGAPESEN])
        pump(0.2)                                       # the selection settles, then is sent
        self.assertEqual(reader.marked, [8])

    def test_a_word_with_no_english_says_so(self):
        app = self.start()
        reader = app.show_tool(bible_study_qt.ReaderPanel)
        reader.show_words([ABRAAM])
        self.assertIn("has no English of its own", reader.detail.text())

    # ---- the Greek tool ---------------------------------------------------------------

    def test_greek_search_whole_nt(self):
        app = self.start()
        greek = app.show_tool(GreekPanel)
        greek.go("John", 3)
        greek.whole.setChecked(True)
        greek.search.setText("G25")
        greek.refresh()
        self.assertEqual(greek.model.rowCount(), 1)
        self.assertTrue(greek.model.show_book)
        self.assertIn("1 matches in the New Testament", greek.status.text())
        self.assertEqual(greek.model.headerData(0, Qt.Horizontal), "Book ch:v")

    def test_greek_steps_through_chapters(self):
        app = self.start()
        greek = app.show_tool(GreekPanel)
        self.assertFalse(greek.prev.isEnabled())
        greek.step(1)
        self.assertEqual((greek.book.currentText(), greek.chapter.currentText()),
                         ("Genesis", "2"))
        greek.go("Malachi", 4)                  # on from the Old Testament into the New
        greek.step(1)
        self.assertEqual((greek.book.currentText(), greek.chapter.currentText()),
                         ("Matthew", "1"))
        self.assertEqual(greek.model.headerData(1, Qt.Horizontal), "Greek")
        greek.go("John", 3, 16)
        self.assertEqual(greek.model.rows[greek.selected_rows()[0]][3], 16)

    # ---- the Old Testament ----------------------------------------------------------------

    def test_reader_shows_the_hebrew_of_an_old_testament_word(self):
        app = self.start()
        reader = app.show_tool(bible_study_qt.ReaderPanel)
        self.assertTrue(reader.text.toPlainText().startswith("Genesis 1\nThe Creation\n"))
        self.assertIn("see the Hebrew behind it", reader.detail.text())
        reader.choose(10)                               # "In the beginning"
        self.assertIn("translates this Hebrew word", reader.detail.text())
        self.assertEqual(reader.details.horizontalHeaderItem(1).text(), "Hebrew")
        item = reader.details.item(0, 1)
        self.assertEqual(item.text(), "בְּרֵאשִׁית")          # its vowels, but not its accent
        self.assertTrue(item.textAlignment() & Qt.AlignRight)     # Hebrew: to the right
        # Larger, compared as drawn: Android's fonts have pixel sizes, no point size
        self.assertGreater(QFontInfo(item.font()).pixelSize(),
                           QFontInfo(reader.details.font()).pixelSize())
        android_font = QFont(reader.details.font())
        android_font.setPixelSize(40)
        self.assertEqual(android_font.pointSizeF(), -1)
        self.assertEqual(hebrew_font(android_font).pixelSize(), 52)
        self.assertEqual(reader.details.item(0, 4).text(), "H7225")
        # Into the Word Analysis tool, which speaks of Hebrew here
        reader.open_in_greek()
        greek = app.panels[GreekPanel]
        pump(0.2)
        self.assertEqual(greek.title, "Word Analysis")
        self.assertEqual((greek.book.currentText(), greek.chapter.currentText()), ("Genesis", "1"))
        self.assertEqual([greek.model.rows[r][WordDB.ID] for r in greek.selected_rows()],
                         [BERESHIT])
        self.assertEqual(greek.model.headerData(1, Qt.Horizontal), "Hebrew")
        self.assertIn("Leningrad Codex", greek.non_na.text())
        self.assertIn("Leningrad Codex", greek.note.text())
        self.assertEqual(greek.whole.text(), "Whole Old Testament")
        self.assertEqual(greek.field.itemText(1), "Hebrew")
        index = greek.model.index(0, 1)
        self.assertTrue(greek.model.data(index, Qt.TextAlignmentRole) & Qt.AlignRight)
        # Back in the New Testament, Greek again
        greek.go("John", 3)
        self.assertEqual(greek.model.headerData(1, Qt.Horizontal), "Greek")
        self.assertEqual(greek.field.itemText(1), "Greek")
        self.assertIn("Nestle-Aland", greek.non_na.text())
        self.assertIsNone(greek.model.data(greek.model.index(0, 1), Qt.TextAlignmentRole))

    def test_word_tool_searches_the_old_testament(self):
        app = self.start()
        greek = app.show_tool(GreekPanel)
        greek.set_field("Greek")                        # the word itself: "Hebrew" here
        greek.search.setText("אלהים")                   # no vowels needed
        greek.refresh()
        self.assertEqual([row[WordDB.ID] for row in greek.model.rows], [ELOHIM])
        greek.set_field("Strong's number")
        greek.whole.setChecked(True)
        greek.search.setText("H430")
        greek.refresh()
        self.assertEqual(greek.model.rowCount(), 1)
        self.assertIn("1 matches in the Old Testament", greek.status.text())
        # A word only in the Septuagint is left out until asked for
        greek.set_field("English")
        greek.search.setText("let us go")
        greek.refresh()
        self.assertEqual(greek.model.rowCount(), 0)
        greek.non_na.setChecked(True)
        greek.refresh()
        self.assertEqual([row[WordDB.ID] for row in greek.model.rows], [NELKHAH])
        self.assertEqual(greek.save_state()["field"], "English")

    def test_finding_a_hebrew_number_goes_to_the_old_testament(self):
        app = self.start()
        greek = app.show_tool(GreekPanel)
        greek.go("John", 3)
        GreekPanel.find_strongs(app, "H430")
        self.assertEqual(greek.book.currentText(), "Genesis")
        self.assertEqual([row[WordDB.ID] for row in greek.model.rows], [ELOHIM])
        GreekPanel.find_strongs(app, "G25")
        self.assertEqual(greek.model.rows[0][0], "John")

    def test_reading_an_old_testament_word_from_the_word_tool(self):
        app = self.start()
        reader = app.show_tool(bible_study_qt.ReaderPanel)
        reader.go("John", 3)
        bible_study_qt.ReaderPanel.show_word(app, NELKHAH)
        self.assertEqual((reader.chapter.book, reader.chapter.number), ("Genesis", 4))
        self.assertEqual(reader.chosen, 14)
        self.assertEqual(reader.details.horizontalHeaderItem(1).text(), "Hebrew")

    def test_on_a_phone_old_testament_tables_fit(self):
        app = self.start(tabs_only=True)
        app.resize(411, 860)
        greek = app.show_tool(GreekPanel)
        reader = app.show_tool(bible_study_qt.ReaderPanel)
        reader.choose(10)
        for panel, table in ((greek, greek.table), (reader, reader.details)):
            with self.subTest(panel=panel.title):
                app.show_tool(type(panel))
                pump(0.1)
                self.assertEqual(table.horizontalScrollBar().maximum(), 0)
                self.assertLessEqual(panel.minimumSizeHint().width(), 400)

    def test_older_database_asks_for_the_new_one(self):
        make_word_db(self.db_path, old=True)
        app = self.start(database=False)
        greek = app.panels[GreekPanel]
        self.assertIsNone(greek.table)
        labels = [w.text() for w in greek.findChildren(QLabel)]
        self.assertIn("The word database needs updating", labels)
        self.assertFalse(checks.database_ok()[0])

    # ---- highlights, references and notes ---------------------------------------------------

    def test_highlighting_a_verse_colors_it_everywhere(self):
        app = self.start()
        ref = make_reference("John", 3, 16)
        highlight = dict(app.actions_for(KIND, ref))["Highlight verse"]
        dict((label, f) for label, f, *_rest in highlight)["Green"]()
        store = app.highlight_store
        self.assertEqual(store.color(core_hl.verse_key("John", 3, 16)), 1)
        self.assertTrue(os.path.exists(core_hl.HIGHLIGHTS_FILE))
        greek = app.show_tool(GreekPanel)
        greek.go("John", 3)
        self.assertEqual(set(greek.model.colors), {1})
        panel = app.show_tool(bible_study_qt.HighlightsPanel)
        self.assertEqual(panel.table.rowCount(), 1)
        self.assertEqual(panel.table.item(0, 1).text(), "John 3:16")
        # The word column is headed for the words listed: Hebrew, Greek or both
        heading = lambda: panel.table.horizontalHeaderItem(3).text()
        self.assertEqual(heading(), "Greek")
        store.set(core_hl.word_key("Genesis", 1, 1, 1), 2, kind="word", book="Genesis",
                  chapter=1, verse=1, word=1, strongs="H7225", text="בְּרֵאשִׁית")
        panel.refresh()
        self.assertEqual(heading(), "Hebrew")
        word = panel.table.item(1, 3)                   # the Hebrew word: larger, to the right
        self.assertEqual(word.text(), "בְּרֵאשִׁית")
        self.assertGreater(QFontInfo(word.font()).pixelSize(),
                           QFontInfo(panel.table.font()).pixelSize())
        self.assertTrue(word.textAlignment() & Qt.AlignRight)
        store.set(core_hl.strongs_key("G26"), 3, kind="strongs", strongs="G26", text="ἀγάπη")
        panel.refresh()
        self.assertEqual(heading(), "Hebrew / Greek")
        self.assertEqual(panel.headings()[3], "Hebrew / Greek")    # the Columns menu's too

    def test_add_to_notes_from_another_tool(self):
        app = self.start()
        ref = make_reference("John", 3, 16)
        dict(app.actions_for(KIND, ref))["Add to notes"]()
        notes = app.panels[bible_study_qt.NotesPanel]
        self.assertEqual(notes.text.toPlainText(), "John 3:16")
        dict(app.actions_for(KIND, make_reference("Romans", 8, 28)))["Add to notes"]()
        self.assertEqual(notes.text.toPlainText(), "John 3:16 Romans 8:28")
        pump(0.6)                                       # the list follows the typing
        self.assertEqual(notes.refs.table.rowCount(), 2)
        self.assertTrue(notes.is_modified())

    def test_unsaved_notes_are_asked_about(self):
        app = self.start()
        notes = app.panels[bible_study_qt.NotesPanel]
        notes.text.setPlainText("keep me")
        with mock.patch.object(QMessageBox, "question", return_value=QMessageBox.Cancel):
            self.assertFalse(app.close_tool(notes))
        self.assertIn(bible_study_qt.NotesPanel, app.panels)
        path = os.path.join(self.dir, "notes.txt")
        self.assertTrue(notes._write(path))
        with open(path, encoding="utf-8") as f:
            self.assertEqual(f.read(), "keep me")
        self.assertFalse(notes.is_modified())

    def test_android_content_addresses_are_saved_and_opened_through_qfile(self):
        """Android's picker gives content:// addresses, not paths: they must
        go through QFile, written in place, with no ".txt" added."""
        from PySide6.QtCore import QByteArray
        from PySide6.QtWidgets import QFileDialog
        from qt_app import files as qt_files
        documents = {}

        class FakeQFile:
            """Stands in for Android's document provider. Like the emulator's,
            it ignores Truncate: writing starts over the old bytes."""
            def __init__(self, path):
                self.path = path

            def open(self, mode):
                self.writing = bool(mode & qt_files.QIODevice.OpenModeFlag.WriteOnly)
                self.data, self.at = bytearray(documents.get(self.path, b"")), 0
                return self.writing or self.path in documents

            def write(self, data):
                data = bytes(data)
                self.data[self.at:self.at + len(data)] = data
                self.at += len(data)
                return len(data)

            def flush(self):
                return True

            def resize(self, size):
                del self.data[size:]
                return True

            def size(self):                 # stale, as on the emulator: not to be trusted
                return len(documents.get(self.path, b""))

            def handle(self):               # no file descriptor to check
                return -1

            def readAll(self):
                return QByteArray(documents[self.path])

            def close(self):
                if self.writing:
                    documents[self.path] = self.data

            def errorString(self):
                return "no such document"

        uri = "content://com.android.providers.downloads.documents/document/1"
        app = self.start()
        notes = app.panels[bible_study_qt.NotesPanel]
        notes.text.setPlainText("Psalm 23 – the shepherd")
        with mock.patch.object(qt_files, "QFile", FakeQFile), \
                mock.patch.object(QFileDialog, "getSaveFileName", return_value=(uri, "")), \
                mock.patch("toolkit.files.tempfile.mkstemp") as temp:
            self.assertTrue(notes.save_as())
            self.assertFalse(temp.called)               # no temporary file "beside" it
        self.assertEqual(notes.path, uri)               # no ".txt" added to the address
        self.assertEqual(documents, {uri: "Psalm 23 – the shepherd".encode("utf-8")})
        self.assertFalse(notes.is_modified())
        self.assertNotIn("content:", notes.file_label.text())
        notes.text.setPlainText("Short.")               # shorter: no old end left over
        with mock.patch.object(qt_files, "QFile", FakeQFile):
            self.assertTrue(notes.save())
        self.assertEqual(documents[uri], b"Short.")

        documents[uri] = "Psalm 23 – the shepherd".encode("utf-8")
        notes.text.setPlainText("")
        notes.saved_text = ""
        with mock.patch.object(qt_files, "QFile", FakeQFile), \
                mock.patch.object(QFileDialog, "getOpenFileName", return_value=(uri, "")):
            notes.open()
        self.assertEqual(notes.text.toPlainText(), "Psalm 23 – the shepherd")

        panel = app.show_tool(bible_study_qt.VerseReferencerPanel)
        panel.output.setPlainText("John 3:16 For God so loved the world")
        with mock.patch.object(qt_files, "QFile", FakeQFile), \
                mock.patch.object(QFileDialog, "getSaveFileName",
                                  return_value=(uri + "0", "")):
            panel.save_result()
        self.assertEqual(documents[uri + "0"], b"John 3:16 For God so loved the world")
        self.assertTrue(panel.status.text().startswith("Saved"))
        # Browse: the box shows the document's name; the address is kept to read and save
        with mock.patch.object(qt_files, "QFile", FakeQFile), \
                mock.patch.object(QFileDialog, "getOpenFileName", return_value=(uri, "")):
            panel.pick_file()
        self.assertEqual(panel.input.toPlainText(), "Psalm 23 – the shepherd")
        self.assertNotIn("content:", panel.path.text())
        self.assertEqual(panel.save_state()["path"], uri)
        panel.load_state(panel.save_state())
        self.assertEqual((panel.source, panel.path.text()), (uri, qt_files.display_name(uri)))
        # A provider that refuses the document: an error, not a crash
        with mock.patch.object(qt_files, "QFile", FakeQFile), \
                mock.patch.object(QFileDialog, "getOpenFileName",
                                  return_value=("content://gone/9", "")), \
                mock.patch.object(QMessageBox, "warning") as warning:
            panel.pick_file()
        self.assertTrue(warning.called)

    def test_verse_referencer_adds_asv_verses(self):
        app = self.start()
        panel = app.show_tool(bible_study_qt.VerseReferencerPanel)
        self.assertEqual(panel.translation.currentText(), "ASV")    # no key: the offline one
        panel.input.setPlainText("As John 3:16 says")
        panel.add_verses()
        self.assertTrue(pump(10, until=lambda: not panel.running))
        self.assertIn("For God so loved the world", panel.output.toPlainText())
        self.assertIn("1 references, 1 verses (ASV)", panel.status.text())
        # Not picked by the user, so not kept: it follows the key until they pick one
        self.assertNotIn("verse_referencer.translation", app.settings)


if __name__ == "__main__":
    unittest.main()
