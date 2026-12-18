"""
panel.py - the Notes tool: a plain-text notebook that understands Bible
references.

References in the notes are listed as you type and can be right-clicked for
actions from the other tools (e.g. "Open in Greek tool"). Other tools can
send references here with their own right-click "Add to notes".
"""

import os
from tkinter import filedialog

from shared.references import KIND, ReferenceList, attach_reference_menu
from toolkit.app import ToolPanel
from toolkit.blocks import (ask_yes_no_cancel, button_row, get_text, heading,
                            label, set_text, show_error, side_by_side,
                            status_bar, text_area)
from toolkit.files import read_text, write_text

FILETYPES = [("Text files", "*.txt"), ("All files", "*.*")]


class NotesPanel(ToolPanel):
    title = "Notes"

    @classmethod
    def register(cls, app):
        # Every reference anywhere gets "Add to notes" on its right-click menu.
        app.add_action(KIND, "Add to notes", lambda ref: cls.add_reference(app, ref),
                       owner=cls)

    @staticmethod
    def add_reference(app, ref):
        """Put a reference into the open Notes (opening Notes if needed),
        without taking the user away from the tool they're in."""
        notes = app.show_tool(NotesPanel, bring_forward=False)
        notes.insert_reference(ref.label())

    def build(self):
        self.path = ""            # file the notes were opened from / saved to
        self.saved_text = ""      # what's in that file, to spot unsaved changes

        self.status = status_bar(self, "New notes.")
        button_row(self, [("New", self.new), ("Open...", self.open),
                          ("Save  (Ctrl+S)", self.save), ("Save as...", self.save_as)])
        self.file_label = label(self, "Not saved yet")

        left, right = side_by_side(self, weights=(3, 1))
        heading(left, "Notes")
        self.text = text_area(left, height=10, width=40)
        heading(right, "References")
        self.refs = ReferenceList(right, self.app, NotesPanel, self.text,
                                  on_change=self.update_title)
        attach_reference_menu(self.text, self.app, NotesPanel)
        self.bind_key("<Control-s>", self.save)

    # ---- receiving references from other tools --------------------------

    def insert_reference(self, text):
        """Insert at the cursor, with a space before it if needed."""
        before = self.text.get("insert -1c", "insert")
        if before and not before.isspace():
            text = " " + text
        self.text.insert("insert", text)
        self.text.see("insert")
        self.status.set(f"Added {text.strip()}")

    # ---- files -----------------------------------------------------------

    def is_modified(self):
        return get_text(self.text) != self.saved_text

    def update_title(self):
        name = os.path.basename(self.path) if self.path else "Notes"
        star = " *" if self.is_modified() else ""
        self.app.set_panel_title(self, f"{name}{star}")
        self.file_label.set(self.path or "Not saved yet")

    def ok_to_discard(self):
        """If there are unsaved changes, offer to save them first. Returns
        False if the user chose Cancel, or chose Yes but didn't save."""
        if not self.is_modified():
            return True
        answer = ask_yes_no_cancel("Save your changes to the notes first?",
                                   "Unsaved notes")
        if answer is None:              # Cancel: keep everything as it is
            return False
        if answer:
            return self.save()
        return True                     # No: discard them

    def new(self):
        if self.ok_to_discard():
            self.path, self.saved_text = "", ""
            set_text(self.text, "")
            self.refs.refresh()
            self.status.set("New notes.")

    def open(self):
        if not self.ok_to_discard():
            return
        path = filedialog.askopenfilename(filetypes=FILETYPES)
        if not path:
            return
        try:
            content, encoding = read_text(path)
        except OSError as e:
            show_error(f"Couldn't open the file:\n{e}")
            return
        self.path, self.saved_text = path, content
        set_text(self.text, content)
        self.refs.refresh()
        note = "" if encoding == "utf-8" else " (an older Windows file; Save keeps every character, as UTF-8)"
        self.status.set(f"Opened {os.path.basename(path)}{note}")

    def save(self):
        """Save to the current file (asks for a name the first time).
        Returns True if saved."""
        if not self.path:
            return self.save_as()
        return self._write(self.path)

    def save_as(self):
        path = filedialog.asksaveasfilename(defaultextension=".txt", filetypes=FILETYPES)
        if not path:
            return False
        return self._write(path)

    def _write(self, path):
        """Save the notes to path. Only once that worked do they belong to
        it: after a failed Save as..., Save still goes to the file they came
        from. Returns True if saved."""
        content = get_text(self.text)
        try:
            write_text(path, content)
        except OSError as e:
            show_error(f"Couldn't save the file:\n{e}")
            return False
        self.path, self.saved_text = path, content
        self.update_title()
        self.status.set(f"Saved {os.path.basename(path)}")
        return True

    # ---- tool life cycle -------------------------------------------------

    def save_state(self):
        return {"path": self.path, "saved_text": self.saved_text,
                "text": get_text(self.text)}

    def load_state(self, state):
        self.path = state.get("path", "")
        self.saved_text = state.get("saved_text", "")
        set_text(self.text, state.get("text", ""))
        self.refs.refresh()

    def on_close(self):
        return self.ok_to_discard()     # False keeps the tab or window open
