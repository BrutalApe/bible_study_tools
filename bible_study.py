#!/usr/bin/env python3
"""
bible_study.py - the Bible study window that holds all the tools.

Run:  py bible_study.py   (or double-click Start Bible Study.bat)

The first time, a Setup window helps install the Greek word database and,
optionally, an API.Bible key (see first_run/). Tools > Setup... reopens it.

Tabs move like the demo's movable panels: drag one beside another, or out
of the window (or click the two-windows button at the end of its tab row)
to give it a window of its own, whose same button docks it back. Tab > Put
every tool back in one row of tabs undoes it all. The arrangement is saved.

To add a tool: write a ToolPanel subclass (copy toolkit/template_tool.py),
import it below and add it to TOOLS. TKINTER_GUIDE.md, in the sample_gui
folder the toolkit comes from, explains the pieces.

Settings (theme, window position, the tabs' arrangement, tool choices) are kept in the user's
settings folder: %APPDATA%\\bible_study\\settings.json on Windows. The first
time, an older settings.json next to this file is read from (never changed).
Highlights and error_log.txt stay next to this file.
"""

import os
import sys
import time
import traceback

from first_run import checks
from first_run.window import open_setup
from greek_analysis_tool.panel import GreekAnalysisPanel
from highlights.panel import HighlightsPanel
from notes.panel import NotesPanel
from reader.panel import ReaderPanel
from toolkit.app import DockToolApp
from toolkit.blocks import show_error
from toolkit.settings import Settings
from verse_referencer.panel import VerseReferencerPanel

# Every tool in the Tools menu, in menu order. The order also sets the order
# of actions on right-click menus.
TOOLS = [
    NotesPanel,
    VerseReferencerPanel,
    ReaderPanel,
    GreekAnalysisPanel,
    HighlightsPanel,
]

# Tools opened as tabs when the program starts.
START_TABS = [
    NotesPanel,
    VerseReferencerPanel,
    ReaderPanel,
    GreekAnalysisPanel,
]

HERE = os.path.dirname(os.path.abspath(__file__))
SETTINGS_NAME = "bible_study"                       # its folder in the user's settings
OLD_SETTINGS = os.path.join(HERE, "settings.json")  # where older versions kept them
SETTINGS_FILE = None                                # tests set a file of their own
ERROR_LOG = os.path.join(HERE, "error_log.txt")


def load_settings():
    """The program's settings (toolkit/settings.py), read from the user's
    settings folder, or the first time from the old file next to this one."""
    if SETTINGS_FILE:
        return Settings(path=SETTINGS_FILE)
    return Settings(SETTINGS_NAME, old=[OLD_SETTINGS])


def log_errors_without_console():
    """Started with pyw (e.g. from Start Bible Study.bat) there's no console,
    so error messages would vanish. Send them to error_log.txt instead.
    Returns True if there's no console."""
    if sys.stderr is not None:
        return False
    try:
        sys.stderr = sys.stdout = open(ERROR_LOG, "a", encoding="utf-8", buffering=1)
        print(f"\n--- started {time.strftime('%Y-%m-%d %H:%M:%S')}", file=sys.stderr)
    except OSError:
        pass                        # a read-only folder: setup explains that
    return True


def make_app(host=None):
    """The window with its start-up tabs, not yet running (tests use this).
    host: where to build it (toolkit/hosting.py); a window of its own if None."""
    app = DockToolApp("Bible Study", TOOLS, host=host, settings=load_settings(),
                      menu_items=[("Setup...", lambda: open_setup(app))])
    for tool in START_TABS:
        app.open_tab(tool, select=False)
    # Tabs beside each other or in windows of their own, as they were left
    # (toolkit/app.py, DockToolApp); the first time, one row of tabs.
    app.restore_layout()
    return app


def hosted_gui(host):
    """For a program that hosts others (IPRing): Bible Study in the area the
    host gives it. Setup isn't offered at the start here; it's in the Tools
    menu."""
    return make_app(host=host)


def main():
    no_console = log_errors_without_console()
    app = make_app()
    if no_console:
        def report(exc_type, exc, tb):       # an error inside a button, menu...
            traceback.print_exception(exc_type, exc, tb)
            show_error(f"Something went wrong: {exc}\n\nThe details were saved in "
                       f"{ERROR_LOG}.")
        app.root.report_callback_exception = report
    if checks.needs_setup(app.settings):
        app.root.after(300, lambda: open_setup(app, first_time=True))
    app.run()


if __name__ == "__main__":
    main()
