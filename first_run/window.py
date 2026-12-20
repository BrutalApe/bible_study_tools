"""
window.py - the Setup window. It opens by itself the first time the program
starts (and whenever the Greek database is missing), and from Tools > Setup...

Three sections, each with a status line:
  1. the Greek word database: download it, or build it from source files
  2. the API.Bible key (optional, for NASB95): paste, save, test, remove
  3. whether this folder can be written to
"""

import tkinter as tk
import webbrowser
from tkinter import ttk

from toolkit import themes
from toolkit.blocks import (ask_yes_no, button_row, group, label, labeled_entry,
                            run_in_background, show_error)

from . import checks

DATABASE_MESSAGE = checks.DATABASE_MESSAGE    # app.publish() when the database arrives
KEY_MESSAGE = checks.KEY_MESSAGE              # app.publish() when the key is saved or removed
API_SIGNUP = "https://api.bible"


def open_setup(app, first_time=False):
    """Show the Setup window (only one at a time). Returns it."""
    window = getattr(app, "setup_window", None)
    if window and window.win.winfo_exists():
        window.win.deiconify()
        window.win.lift()
        return window
    app.setup_window = SetupWindow(app, first_time)
    return app.setup_window


class SetupWindow:
    def __init__(self, app, first_time=False):
        self.app = app
        self.busy = None                # "download" or "build" while working
        self.cancel = False
        self.progress_bytes = (0, 0)

        win = self.win = tk.Toplevel(app.root)
        win.title("Bible Study setup")
        win.transient(app.root)          # stays above the main window, but doesn't lock it
        themes.style_window(win)
        win.protocol("WM_DELETE_WINDOW", self.close)
        page = ttk.Frame(win, padding=16)
        page.pack(fill="both", expand=True)

        if first_time:
            label(page, "Welcome! Before you start, here are a few things to set up. "
                        "You can come back here any time from Tools > Setup...", wrap=540)

        # 1. The Greek word database
        box = group(page, "1. Greek word database (needed by the Greek Analysis tool)",
                    fill="x", pady=(8, 10))
        self.db_status, self.db_label = self._status(box)
        buttons = [("Download", self.download)]
        if checks.sources_present():     # only in a copy with the STEPBible files
            label(box, "Download it (about 10 MB), or build it from the STEPBible "
                       "files in this copy (under a minute, no internet).", wrap=540)
            buttons.append(("Build from source files", self.build))
        else:
            label(box, "Download it (about 10 MB, one time only).", wrap=540)
        self.db_buttons = button_row(box, buttons + [("Cancel download",
                                                      self.cancel_download)])
        self.bar = ttk.Progressbar(box, length=540, mode="determinate")
        self.bar.pack(fill="x", pady=(6, 0))

        # 2. The API.Bible key
        box = group(page, "2. API.Bible key (optional, for the NASB95 translation)",
                    fill="x", pady=(0, 10))
        self.key_status, self.key_label = self._status(box)
        label(box, "Without a key, the Verse Referencer uses the ASV, which works "
                   "offline. A free key comes from:", wrap=540)
        ttk.Style().configure("Link.TLabel", foreground=themes.current()["field_fg"],
                              font=themes.ui_font(underline=True))
        link = ttk.Label(box, text=API_SIGNUP, cursor="hand2", style="Link.TLabel")
        link.pack(anchor="w")
        link.bind("<Button-1>", lambda e: webbrowser.open(API_SIGNUP))
        self.key_entry = labeled_entry(box, "Paste your key:", show="•", width=46)
        self.key_buttons = button_row(box, [("Save key", self.save_key),
                                            ("Test key", self.test_key),
                                            ("Remove key", self.remove_key)])
        label(box, "The key is saved in your Windows user settings (like the setx "
                   "command), never in this folder. Testing uses one API.Bible request.",
              wrap=540)
        label(box, "To see the saved key, open a new PowerShell or Command Prompt "
                   "window and run one of these:", wrap=540)
        ttk.Label(box, text="PowerShell:      $env:APIBIBLE_KEY\n"
                            "Command Prompt:  echo %APIBIBLE_KEY%",
                  font=themes.code_font(), justify="left").pack(anchor="w", padx=(12, 0))

        # 3. The folder
        box = group(page, "3. This folder", fill="x", pady=(0, 10))
        self.folder_status, self.folder_label = self._status(box)

        button_row(page, [("Done", self.close)])
        self.refresh()
        win.update_idletasks()
        win.minsize(win.winfo_reqwidth(), win.winfo_reqheight())   # can grow, not shrink
        win.after(100, self._bring_forward)

    def _bring_forward(self):
        try:
            self.win.lift()
            self.win.focus_force()
        except tk.TclError:          # already closed
            pass

    # ---- status lines ------------------------------------------------------

    @staticmethod
    def _status(parent):
        var = tk.StringVar()
        widget = ttk.Label(parent, textvariable=var, wraplength=540,
                           font=themes.ui_font(bold=True))
        widget.pack(anchor="w", pady=(0, 4))
        return var, widget

    @staticmethod
    def _show(var, widget, ok, text):
        var.set(("✓ " if ok else "✗ ") + text)
        widget.configure(style="TLabel" if ok else "Warning.TLabel")

    def refresh(self):
        if not self.busy:
            ok, text = checks.database_ok()
            self._show(self.db_status, self.db_label, ok, text)
            self._enable(self.db_buttons["Download"],
                         not ok and checks.download_info() is not None)
            if "Build from source files" in self.db_buttons:
                self._enable(self.db_buttons["Build from source files"], not ok)
            self._enable(self.db_buttons["Cancel download"], False)
        key = checks.api_key()
        self._show(self.key_status, self.key_label, bool(key),
                   f"Saved ({checks.mask(key)}). NASB95 is available." if key else
                   "Not set. NASB95 isn't available; ASV works without a key.")
        self._enable(self.key_buttons["Remove key"], bool(key))
        self._show(self.folder_status, self.folder_label, *checks.folder_writable())

    @staticmethod
    def _enable(button, on):
        button.state(["!disabled"] if on else ["disabled"])

    # ---- 1. the database ---------------------------------------------------

    def download(self):
        self.busy, self.cancel = "download", False
        self._working()
        self._enable(self.db_buttons["Cancel download"], True)
        self.bar.configure(mode="determinate", value=0)
        run_in_background(self.win,
                          lambda: checks.download_database(progress=self._progress,
                                                           cancelled=lambda: self.cancel),
                          lambda _: self._installed(), self._failed)
        self._show_progress()

    def _progress(self, done, total):          # background thread: no widgets here
        self.progress_bytes = (done, total)

    def _show_progress(self):
        if self.busy != "download" or not self.win.winfo_exists():
            return
        done, total = self.progress_bytes
        if total:
            self.bar.configure(value=100 * done / total)
            self.db_status.set(f"Downloading... {done / 1e6:.1f} of {total / 1e6:.1f} MB")
        self.win.after(100, self._show_progress)

    def cancel_download(self):
        self.cancel = True

    def build(self):
        self.busy = "build"
        self._working()
        self.db_status.set("Building the database... this takes up to a minute.")
        self.bar.configure(mode="indeterminate")
        self.bar.start(15)
        run_in_background(self.win, checks.build_database,
                          lambda _: self._installed(), self._failed)

    def _working(self):
        for name in ("Download", "Build from source files"):
            if name in self.db_buttons:
                self._enable(self.db_buttons[name], False)

    def _stop(self):
        self.busy = None
        self.bar.stop()
        self.bar.configure(mode="determinate", value=0)

    def _installed(self):
        self._stop()
        self.bar.configure(value=100)
        self.refresh()
        self.app.publish(DATABASE_MESSAGE)    # the Greek tool picks it up

    def _failed(self, error):
        cancelled = self.cancel
        self._stop()
        self.refresh()
        if not cancelled:
            show_error(str(error), "Setup")

    # ---- 2. the API.Bible key -------------------------------------------------

    def save_key(self):
        key = self.key_entry.get().strip()
        if not key:
            show_error("Paste your API.Bible key into the box first.", "Setup")
            return
        try:
            checks.save_api_key(key)
        except (OSError, ImportError) as e:
            show_error(f"Couldn't save the key ({e}).", "Setup")
            return
        self.key_entry.set("")
        self.refresh()
        self.app.publish(KEY_MESSAGE)          # the Verse Referencer's note

    def test_key(self):
        key = self.key_entry.get().strip() or checks.api_key()
        if not key:
            show_error("Paste a key to test, or save one first.", "Setup")
            return
        self._enable(self.key_buttons["Test key"], False)
        self.key_status.set("Testing the key...")

        def done(name):
            self._enable(self.key_buttons["Test key"], True)
            self._show(self.key_status, self.key_label, True,
                       f"The key works: API.Bible has {name} on your plan."
                       + ("" if checks.api_key() else " Click Save key to keep it."))

        def failed(error):
            self._enable(self.key_buttons["Test key"], True)
            self._show(self.key_status, self.key_label, False, str(error))

        run_in_background(self.win, lambda: checks.test_api_key(key), done, failed)

    def remove_key(self):
        if ask_yes_no("Remove the saved API.Bible key? NASB95 will stop working "
                      "until you add one again.", "Setup"):
            try:
                checks.save_api_key("")
            except (OSError, ImportError) as e:
                show_error(f"Couldn't remove the key ({e}).", "Setup")
            self.refresh()
            self.app.publish(KEY_MESSAGE)

    # ---- closing ---------------------------------------------------------

    def close(self):
        if self.busy == "build":
            show_error("Please wait until the database is built.", "Setup")
            return
        self.cancel = True                    # stops a download that's running
        checks.finish(self.app.settings)
        try:
            self.app.save_settings()
        except OSError:
            pass                              # section 3 already explains why
        self.win.destroy()
