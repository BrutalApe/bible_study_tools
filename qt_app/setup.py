"""
setup.py - the Setup window. It opens by itself the first time the program
starts (and whenever the Greek database is missing), and from Tools > Setup...
The checks and the work are first_run/checks.py's.

Three sections, each with a status line:
  1. the Greek word database: download it, or build it from source files
  2. the API.Bible key (optional, for NASB95): paste, save, test, remove
  3. whether this folder can be written to
"""

from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QFont
from PySide6.QtWidgets import (QDialog, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QProgressBar, QVBoxLayout)

from first_run import checks
from qt_app.widgets import (ask_yes_no, button_row, label, run_in_background, set_style,
                            show_error)

API_SIGNUP = "https://api.bible"


def open_setup(app, first_time=False):
    """Show the Setup window (only one at a time). Returns it."""
    window = getattr(app, "setup_window", None)
    if window is not None and window.isVisible():
        window.raise_()
        window.activateWindow()
        return window
    app.setup_window = SetupWindow(app, first_time)
    app.setup_window.show()
    return app.setup_window


class SetupWindow(QDialog):
    def __init__(self, app, first_time=False):
        super().__init__(app.window)
        self.app = app
        self.busy = None                # "download" or "build" while working
        self.cancel = False
        self.progress_bytes = (0, 0)
        self.setWindowTitle("Bible Study setup")
        page = QVBoxLayout(self)
        if first_time:
            page.addWidget(label("Welcome! Before you start, here are a few things to set up. "
                                 "You can come back here any time from Tools > Setup..."))

        # 1. The Greek word database
        box = QGroupBox("1. Greek word database (needed by the Greek Analysis tool)")
        lay = QVBoxLayout(box)
        self.db_status = self._status(lay)
        buttons = [("Download", self.download)]
        if checks.sources_present():
            lay.addWidget(label("Download it (about 10 MB), or build it from the STEPBible "
                                "files in this copy (under a minute, no internet)."))
            buttons.append(("Build from source files", self.build))
        else:
            lay.addWidget(label("Download it (about 10 MB, one time only)."))
        row, self.db_buttons = button_row(buttons + [("Cancel download",
                                                      self.cancel_download)])
        lay.addWidget(row)
        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        lay.addWidget(self.bar)
        page.addWidget(box)

        # 2. The API.Bible key
        box = QGroupBox("2. API.Bible key (optional, for the NASB95 translation)")
        lay = QVBoxLayout(box)
        self.key_status = self._status(lay)
        lay.addWidget(label("Without a key, the Verse Referencer uses the ASV, which works "
                            "offline. A free key comes from:"))
        link = QLabel(f'<a href="{API_SIGNUP}">{API_SIGNUP}</a>')
        link.setOpenExternalLinks(False)
        link.linkActivated.connect(lambda url: QDesktopServices.openUrl(QUrl(url)))
        lay.addWidget(link)
        row = QHBoxLayout()
        row.addWidget(QLabel("Paste your key:"))
        self.key_entry = QLineEdit()
        self.key_entry.setEchoMode(QLineEdit.Password)
        self.key_entry.setMinimumWidth(320)
        row.addWidget(self.key_entry, 1)
        lay.addLayout(row)
        row, self.key_buttons = button_row([("Save key", self.save_key),
                                            ("Test key", self.test_key),
                                            ("Remove key", self.remove_key)])
        lay.addWidget(row)
        lay.addWidget(label("The key is saved in your Windows user settings (like the setx "
                            "command), never in this folder. Testing uses one API.Bible "
                            "request."))
        lay.addWidget(label("To see the saved key, open a new PowerShell or Command Prompt "
                            "window and run one of these:"))
        code = QLabel("PowerShell:      $env:APIBIBLE_KEY\nCommand Prompt:  echo %APIBIBLE_KEY%")
        code.setFont(QFont("monospace"))
        code.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lay.addWidget(code)
        page.addWidget(box)

        # 3. The folder
        box = QGroupBox("3. This folder")
        lay = QVBoxLayout(box)
        self.folder_status = self._status(lay)
        page.addWidget(box)

        row, _done = button_row([("Done", self.close)])
        page.addWidget(row)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._show_progress)
        self.refresh()
        self.setMinimumWidth(600)

    # ---- status lines ------------------------------------------------------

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
        widget.setText(("✓ " if ok else "✗ ") + text)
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
        self._show(self.key_status, bool(key),
                   f"Saved ({checks.mask(key)}). NASB95 is available." if key else
                   "Not set. NASB95 isn't available; ASV works without a key.")
        self.key_buttons["Remove key"].setEnabled(bool(key))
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
        self.db_status.setText("Building the database... this takes up to a minute.")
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
                       + ("" if checks.api_key() else " Click Save key to keep it."))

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

    def reject(self):
        self.close()                          # Esc closes it the same way as Done

    def closeEvent(self, event):
        if self.busy == "build":
            show_error(self, "Please wait until the database is built.", "Setup")
            event.ignore()
            return
        self.cancel = True                    # stops a download that's running
        checks.finish(self.app.settings)
        try:
            self.app.save_settings()
        except OSError:
            pass                              # section 3 already explains why
        event.accept()
