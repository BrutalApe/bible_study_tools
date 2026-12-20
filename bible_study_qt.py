#!/usr/bin/env python3
"""
bible_study_qt.py - Bible Study in Qt: the same tools as bible_study.py, with
Qt's dockable tabs and its proper layout of Hebrew, Aramaic and Greek.

Run:  py bible_study_qt.py          (needs PySide6: py -m pip install PySide6-Essentials)
      py bible_study_qt.py --tabs   (plain tabs, one tool at a time, as on a phone)

Tabs dock like the tkinter version's: drag one beside another, or out of the
window to give it a window of its own; double-click its title to dock it
back. Window > Put every tool back in one row of tabs undoes it all.

Settings are shared with bible_study.py (the theme, Setup, the Verse
Referencer's translation), in the user's settings folder; the Qt window's
arrangement is kept under its own name. Highlights are the same file.
"""

import os
import sys
import time
import traceback

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from first_run import checks
from qt_app.app import MainWindow
from qt_app.setup import open_setup
from qt_app.tools.greek import GreekPanel
from qt_app.tools.highlights import HighlightsPanel
from qt_app.tools.notes import NotesPanel
from qt_app.tools.reader import ReaderPanel
from qt_app.tools.verse_referencer import VerseReferencerPanel
from qt_app.widgets import show_error
from toolkit.settings import Settings

# Every tool in the Tools menu, in menu order (also the order of actions on
# right-click menus)
TOOLS = [NotesPanel, VerseReferencerPanel, ReaderPanel, GreekPanel, HighlightsPanel]

# Tools opened as tabs the first time
START_TABS = [NotesPanel, VerseReferencerPanel, ReaderPanel, GreekPanel]

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS_NAME = "bible_study"           # the same folder as bible_study.py's
SETTINGS_FILE = None                    # tests set a file of their own
ERROR_LOG = os.path.join(HERE, "error_log.txt")


def small_screen():
    """Android, where a tool fills the screen: plain tabs, no docking."""
    return hasattr(sys, "getandroidapilevel")


def load_settings():
    if SETTINGS_FILE:
        return Settings(path=SETTINGS_FILE)
    return Settings(SETTINGS_NAME, old=[os.path.join(HERE, "settings.json")])


def make_app(tabs_only=False):
    """The window with its tools, not yet shown (tests use this). A
    QApplication must exist first."""
    app = MainWindow("Bible Study", TOOLS, load_settings(),
                     menu_items=[("Setup...", lambda: open_setup(app))],
                     tabs_only=tabs_only)
    app.open_setup = lambda: open_setup(app)
    app.restore_layout(START_TABS)
    return app


def log_errors_without_console():
    """Started with pyw there's no console, so errors would vanish: send them
    to error_log.txt. Returns True if there's no console."""
    if sys.stderr is not None:
        return False
    try:
        sys.stderr = sys.stdout = open(ERROR_LOG, "a", encoding="utf-8", buffering=1)
        print(f"\n--- started {time.strftime('%Y-%m-%d %H:%M:%S')}", file=sys.stderr)
    except OSError:
        pass
    return True


def main():
    no_console = log_errors_without_console()
    qapp = QApplication(sys.argv)
    qapp.setApplicationName("Bible Study")
    app = make_app(tabs_only="--tabs" in sys.argv or small_screen())

    def report(exc_type, exc, tb):           # an error inside a button, menu...
        traceback.print_exception(exc_type, exc, tb)
        where = f"\n\nThe details were saved in {ERROR_LOG}." if no_console else ""
        show_error(app, f"Something went wrong: {exc}{where}")
    sys.excepthook = report
    app.show()
    if checks.needs_setup(app.settings):
        QTimer.singleShot(300, lambda: open_setup(app, first_time=True))
    sys.exit(qapp.exec())


if __name__ == "__main__":
    main()
