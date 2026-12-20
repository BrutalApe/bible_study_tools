"""
notes.py - the Notes tool: a plain-text notebook that understands Bible
references. References are listed as you type and can be right-clicked for
actions from the other tools; other tools send references here with their
own right-click "Add to notes".
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFileDialog, QSplitter, QVBoxLayout, QWidget

from bible_core.references import KIND
from qt_app.app import ToolWidget
from qt_app.files import display_name, has_extension, is_content, read_text, write_text
from qt_app.references import ReferenceList, ReferenceText
from qt_app.widgets import ask_yes_no_cancel, button_row, label, show_error

FILETYPES = "Text files (*.txt);;All files (*)"


class NotesPanel(ToolWidget):
    title = "Notes"

    @classmethod
    def register(cls, app):
        app.add_action(KIND, "Add to notes", lambda ref: cls.add_reference(app, ref),
                       owner=cls)

    @classmethod
    def add_reference(cls, app, ref):
        """Put a reference into the open Notes (opening Notes if needed),
        without taking the user away from the tool they're in."""
        notes = app.show_tool(cls, bring_forward=False)
        notes.insert_reference(ref.label())

    def build(self):
        self.path = ""            # file the notes were opened from / saved to
        self.saved_text = ""      # what's in that file, to spot unsaved changes

        # A phone has no Ctrl key, and no room for the hint
        row, _buttons = button_row([("New", self.new), ("Open...", self.open),
                                    ("Save" if self.app.narrow else "Save  (Ctrl+S)", self.save),
                                    ("Save as...", self.save_as)])
        self.box.addWidget(row)
        self.file_label = label("Not saved yet", muted=True)
        self.box.addWidget(self.file_label)

        # Side by side, or the list under the notes on a phone
        split = QSplitter(Qt.Vertical if self.app.narrow else Qt.Horizontal)
        left, right = QWidget(), QWidget()
        lay = QVBoxLayout(left)
        lay.setContentsMargins(0, 0, 4, 0)
        lay.addWidget(label("Notes", heading=True))
        self.text = ReferenceText(self.app, NotesPanel)
        lay.addWidget(self.text)
        lay = QVBoxLayout(right)
        lay.setContentsMargins(4, 0, 0, 0)
        lay.addWidget(label("References", heading=True))
        self.refs = ReferenceList(self.app, NotesPanel, self.text, on_change=self.update_title)
        lay.addWidget(self.refs.table)
        split.addWidget(left)
        split.addWidget(right)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        self.box.addWidget(split, 1)

        self.status = label("New notes.", wrap=self.app.narrow)
        self.box.addWidget(self.status)
        self.add_shortcut("Ctrl+S", self.save)

    # ---- receiving references from other tools --------------------------

    def insert_reference(self, text):
        added = self.text.insert_at_cursor(text)
        self.status.setText(f"Added {added.strip()}")

    # ---- files -----------------------------------------------------------

    def is_modified(self):
        return self.text.toPlainText() != self.saved_text

    def update_title(self):
        name = display_name(self.path) if self.path else "Notes"
        star = " *" if self.is_modified() else ""
        self.app.set_panel_title(self, f"{name}{star}")
        self.file_label.setText(display_name(self.path) if is_content(self.path)
                                else self.path or "Not saved yet")

    def ok_to_discard(self):
        """If there are unsaved changes, offer to save them first. False if
        the user chose Cancel, or chose Yes but didn't save."""
        if not self.is_modified():
            return True
        answer = ask_yes_no_cancel(self, "Save your changes to the notes first?",
                                   "Unsaved notes")
        if answer is None:
            return False
        if answer:
            return self.save()
        return True

    def new(self):
        if self.ok_to_discard():
            self.path, self.saved_text = "", ""
            self.text.setPlainText("")
            self.refs.refresh()
            self.status.setText("New notes.")

    def open(self):
        if not self.ok_to_discard():
            return
        path, _filter = QFileDialog.getOpenFileName(self, "Open notes", "", FILETYPES)
        if not path:
            return
        try:
            content, encoding = read_text(path)
        except OSError as e:
            show_error(self, f"Couldn't open the file:\n{e}")
            return
        self.path, self.saved_text = path, content
        self.text.setPlainText(content)
        self.refs.refresh()
        note = ("" if encoding == "utf-8"
                else " (an older Windows file; Save keeps every character, as UTF-8)")
        self.status.setText(f"Opened {display_name(path)}{note}")

    def save(self):
        """Save to the current file (asks for a name the first time). True if saved."""
        if not self.path:
            return self.save_as()
        return self._write(self.path)

    def save_as(self):
        path, _filter = QFileDialog.getSaveFileName(self, "Save notes", "", FILETYPES)
        if not path:
            return False
        if not has_extension(path):
            path += ".txt"
        return self._write(path)

    def _write(self, path):
        content = self.text.toPlainText()
        try:
            write_text(path, content)
        except OSError as e:
            show_error(self, f"Couldn't save the file:\n{e}")
            return False
        self.path, self.saved_text = path, content
        self.update_title()
        self.status.setText(f"Saved {display_name(path)}")
        return True

    # ---- tool life cycle -------------------------------------------------

    def save_state(self):
        return {"path": self.path, "saved_text": self.saved_text,
                "text": self.text.toPlainText()}

    def load_state(self, state):
        self.path = state.get("path", "")
        self.saved_text = state.get("saved_text", "")
        self.text.setPlainText(state.get("text", ""))
        self.refs.refresh()

    def on_close(self):
        return self.ok_to_discard()
