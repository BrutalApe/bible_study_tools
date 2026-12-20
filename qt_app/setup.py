"""
setup.py - the Setup window. It opens by itself the first time the program
starts (and whenever the word database is missing), and from Tools > Setup...
The checks and the work are first_run/checks.py's. In the window's
tabs-only mode (phones) it's a tab of its own that scrolls; otherwise it's
a window.

Three sections, each with a status line:
  1. the word database (Hebrew OT, Greek NT): download it, or build it from
     source files
  2. the API.Bible key (optional, for NASB95): paste, save, test, remove
  3. whether this folder can be written to
"""

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import (QBoxLayout, QDialog, QGroupBox, QLabel, QLineEdit,
                               QProgressBar, QScrollArea, QVBoxLayout, QWidget)

from bible_core.words import DOWNLOAD_SIZE
from first_run import checks
from qt_app.widgets import (ask_yes_no, button_row, label, run_in_background, set_style,
                            show_error)

API_SIGNUP = "https://api.bible"


def open_setup(app, first_time=False):
    """Show Setup (only one at a time). Returns its SetupPage."""
    page = getattr(app, "setup_window", None)
    if page is not None and page.is_open:
        page.bring_forward()
        return page
    page = app.setup_window = SetupPage(app, first_time)
    if app.tabs_only:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)   # the text wraps instead
        scroll.setWidget(page)
        page.container = scroll
        app.tabs.addTab(scroll, "Setup")
    else:
        page.container = _SetupDialog(app, page)
    page.bring_forward()
    return page


class _SetupDialog(QDialog):
    """Setup in a window of its own (on a computer)."""

    def __init__(self, app, page):
        super().__init__(app.window)
        self.page = page
        self.setWindowTitle("Bible Study setup")
        QVBoxLayout(self).addWidget(page)
        self.setMinimumWidth(600)

    def reject(self):
        self.close()                          # Esc closes it the same way as Done

    def closeEvent(self, event):
        if self.page.is_open and not self.page.finish():
            event.ignore()
        else:
            event.accept()


class SetupPage(QWidget):
    def __init__(self, app, first_time=False):
        super().__init__()
        self.app = app
        self.container = None           # its tab's scroll area, or its window
        self.is_open = True
        self.busy = None                # "download" or "build" while working
        self.cancel = False
        self.progress_bytes = (0, 0)
        page = QVBoxLayout(self)
        if first_time:
            where = "Menu > Tools > Setup..." if app.tabs_only else "Tools > Setup..."
            page.addWidget(label("Welcome! Before you start, here are a few things to set up. "
                                 f"You can come back here any time from {where}"))

        # 1. The word database
        box, lay = self._section(page, "1. Word database (needed by the Reader and the Word Analysis tool)")
        self.db_status = self._status(lay)
        buttons = [("Download", self.download)]
        if checks.sources_present():
            lay.addWidget(label(f"Download it ({DOWNLOAD_SIZE}), or build it from the STEPBible "
                                "files in this copy (a minute or two, no internet)."))
            buttons.append(("Build from source files", self.build))
        else:
            lay.addWidget(label(f"Download it ({DOWNLOAD_SIZE}, one time only)."))
        row, self.db_buttons = button_row(buttons + [("Cancel download",
                                                      self.cancel_download)])
        lay.addWidget(row)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        lay.addWidget(self.bar)
        page.addWidget(box)

        # 2. The API.Bible key
        box, lay = self._section(page, "2. API.Bible key (optional, for the NASB95 translation)")
        self.key_status = self._status(lay)
        # On Android a key can't be kept, so there's nothing to paste or press:
        # the controls are left out and only the explanation shown
        self.key_usable = not checks.on_android()
        lay.addWidget(label("Without a key, the Verse Referencer uses the ASV, which works "
                            "offline." + (" A free key comes from:" if self.key_usable else "")))
        self.key_controls = QWidget()
        self.key_controls.setVisible(self.key_usable)
        outer = lay
        lay = QVBoxLayout(self.key_controls)
        lay.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.key_controls)
        link = QLabel(f'<a href="{API_SIGNUP}">{API_SIGNUP}</a>')
        link.setOpenExternalLinks(False)
        link.linkActivated.connect(lambda url: QDesktopServices.openUrl(QUrl(url)))
        lay.addWidget(link)
        # The box beside its name on a computer, below it on a narrow screen
        row = QBoxLayout(QBoxLayout.TopToBottom if app.tabs_only else QBoxLayout.LeftToRight)
        row.addWidget(QLabel("Paste your key:"))
        self.key_entry = QLineEdit()
        self.key_entry.setEchoMode(QLineEdit.Password)
        row.addWidget(self.key_entry, 1)
        lay.addLayout(row)
        row, self.key_buttons = button_row([("Save key", self.save_key),
                                            ("Test key", self.test_key),
                                            ("Remove key", self.remove_key)])
        lay.addWidget(row)
        lay = outer
        paragraphs, commands = checks.key_help()       # this system's own
        for text in paragraphs:
            lay.addWidget(label(text))
        if commands:
            code = QLabel(commands)
            code.setFont(QFont("monospace"))
            code.setTextInteractionFlags(Qt.TextSelectableByMouse)
            lay.addWidget(code)
        page.addWidget(box)

        # 3. The folder
        box, lay = self._section(page, "3. This folder")
        self.folder_status = self._status(lay)
        page.addWidget(box)

        row, _done = button_row([("Done", self.done)])
        page.addWidget(row)
        page.addStretch(1)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._show_progress)
        self.refresh()

    # ---- sections and status lines ----------------------------------------------

    @staticmethod
    def _section(page, title):
        """A box with its title above it. (A QGroupBox's own title doesn't wrap,
        so the long ones would make Setup wider than a phone.)"""
        page.addWidget(label(title, heading=True))
        box = QGroupBox()
        return box, QVBoxLayout(box)

    @staticmethod
    def _status(layout):
        widget = label()
        font = widget.font()
        font.setBold(True)
        widget.setFont(font)
        layout.addWidget(widget)
        return widget

    @staticmethod
    def _show(widget, ok, text):
        # "×", not "✗": Android's fonts lack the ballot X (and draw a box)
        widget.setText(("✓ " if ok else "× ") + text)
        set_style(widget, warning=not ok)

    def refresh(self):
        if not self.busy:
            ok, text = checks.database_ok()
            self._show(self.db_status, ok, text)
            self.db_buttons["Download"].setEnabled(not ok and checks.download_info() is not None)
            if "Build from source files" in self.db_buttons:
                self.db_buttons["Build from source files"].setEnabled(not ok)
            self.db_buttons["Cancel download"].setEnabled(False)
        key = checks.api_key()
        if not self.key_usable:             # nothing to fix here, so no warning
            self.key_status.setText("Not available on Android yet.")
            set_style(self.key_status, warning=False)
        else:
            self._show(self.key_status, bool(key),
                       f"Saved ({checks.mask(key)}). NASB95 is available." if key else
                       "Not set. NASB95 isn't available; ASV works without a key.")
        self.key_buttons["Save key"].setEnabled(checks.KEY_SAVED_BY_PROGRAM)
        self.key_buttons["Remove key"].setEnabled(bool(key) and checks.KEY_SAVED_BY_PROGRAM)
        self._show(self.folder_status, *checks.folder_writable())

    # ---- 1. the database ---------------------------------------------------

    def download(self):
        self.busy, self.cancel = "download", False
        self._working()
        self.db_buttons["Cancel download"].setEnabled(True)
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        run_in_background(self, lambda: checks.download_database(
            progress=self._progress, cancelled=lambda: self.cancel),
            lambda _: self._installed(), self._failed)
        self.timer.start(100)

    def _progress(self, done, total):          # background thread: no widgets here
        self.progress_bytes = (done, total)

    def _show_progress(self):
        if self.busy != "download":
            self.timer.stop()
            return
        done, total = self.progress_bytes
        if total:
            self.bar.setValue(int(100 * done / total))
            self.db_status.setText(f"Downloading... {done / 1e6:.1f} of {total / 1e6:.1f} MB")

    def cancel_download(self):
        self.cancel = True

    def build(self):
        self.busy = "build"
        self._working()
        self.db_status.setText("Building the database... this takes a minute or two.")
        self.bar.setRange(0, 0)                 # moving to and fro: no end known
        run_in_background(self, checks.build_database, lambda _: self._installed(),
                          self._failed)

    def _working(self):
        for name in ("Download", "Build from source files"):
            if name in self.db_buttons:
                self.db_buttons[name].setEnabled(False)

    def _stop(self):
        self.busy = None
        self.timer.stop()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)

    def _installed(self):
        self._stop()
        self.bar.setValue(100)
        self.refresh()
        self.app.publish(checks.DATABASE_MESSAGE)

    def _failed(self, error):
        cancelled = self.cancel
        self._stop()
        self.refresh()
        if not cancelled:
            show_error(self, str(error), "Setup")

    # ---- 2. the API.Bible key -------------------------------------------------

    def save_key(self):
        key = self.key_entry.text().strip()
        if not key:
            show_error(self, "Paste your API.Bible key into the box first.", "Setup")
            return
        try:
            checks.save_api_key(key)
        except (OSError, ImportError) as e:
            show_error(self, f"Couldn't save the key ({e}).", "Setup")
            return
        self.key_entry.setText("")
        self.refresh()
        self.app.publish(checks.KEY_MESSAGE)

    def test_key(self):
        key = self.key_entry.text().strip() or checks.api_key()
        if not key:
            show_error(self, "Paste a key to test, or save one first.", "Setup")
            return
        button = self.key_buttons["Test key"]
        button.setEnabled(False)
        self.key_status.setText("Testing the key...")

        def done(name):
            button.setEnabled(True)
            self._show(self.key_status, True,
                       f"The key works: API.Bible has {name} on your plan."
                       + ("" if checks.api_key() or not checks.KEY_SAVED_BY_PROGRAM
                          else " Click Save key to keep it."))

        def failed(error):
            button.setEnabled(True)
            self._show(self.key_status, False, str(error))

        run_in_background(self, lambda: checks.test_api_key(key), done, failed)

    def remove_key(self):
        if ask_yes_no(self, "Remove the saved API.Bible key? NASB95 will stop working "
                            "until you add one again.", "Setup"):
            try:
                checks.save_api_key("")
            except (OSError, ImportError) as e:
                show_error(self, f"Couldn't remove the key ({e}).", "Setup")
            self.refresh()
            self.app.publish(checks.KEY_MESSAGE)

    # ---- closing ---------------------------------------------------------

    def bring_forward(self):
        if self.app.tabs_only:
            self.app.tabs.setCurrentWidget(self.container)
        else:
            self.container.show()
            self.container.raise_()
            self.container.activateWindow()

    def done(self):
        """The Done button: close the tab or window, unless a build is running."""
        if self.app.tabs_only:
            if self.finish():
                self.app.tabs.removeTab(self.app.tabs.indexOf(self.container))
                self.container.deleteLater()
        else:
            self.container.close()            # which calls finish()

    def finish(self):
        """Setup is closing: say it's been seen. False if it must stay open."""
        if self.busy == "build":
            show_error(self, "Please wait until the database is built.", "Setup")
            return False
        self.cancel = True                    # stops a download that's running
        self.is_open = False
        checks.finish(self.app.settings)
        try:
            self.app.save_settings()
        except OSError:
            pass                              # section 3 already explains why
        return True
