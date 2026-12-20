"""
verse_referencer.py - the Verse Referencer: paste text (or open a file), see
the references it finds as you type, then press "Add verses" to get a copy
with every verse written out. Right-click a reference for actions from the
other tools. The work is bible_core/verses.py's.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QFileDialog, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QSplitter, QVBoxLayout, QWidget)

from bible_core import verses
from first_run.checks import KEY_MESSAGE
from qt_app.app import ToolWidget
from qt_app.files import display_name, has_extension, is_content, read_text, write_text
from qt_app.references import ReferenceList, ReferenceText
from qt_app.widgets import button_row, label, run_in_background, show_error
from verse_referencer import bible_refs

RUN = "Add verses  (Ctrl+Enter)"


class VerseReferencerPanel(ToolWidget):
    title = "Verse Referencer"

    def build(self):
        self.running = False

        top = QGroupBox("Input")
        lay = QVBoxLayout(top)
        row = QHBoxLayout()
        row.addWidget(QLabel("Text file:"))
        self.source = ""          # the file's path, or its content:// address on Android
        self.path = QLineEdit()   # shows the path, or the document's name
        self.path.setReadOnly(True)
        row.addWidget(self.path, 1)
        browse = QPushButton("Browse...")
        browse.clicked.connect(self.pick_file)
        row.addWidget(browse)
        lay.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("Translation:"))
        self.translation = QComboBox()
        self.translation.addItems(bible_refs.usable_translations())
        self.translation.setCurrentText(verses.start_translation(self.app.settings))
        self.translation.currentTextChanged.connect(self.translation_changed)
        row.addWidget(self.translation)
        row.addStretch(1)
        lay.addLayout(row)
        self.key_note = label(muted=True)
        lay.addWidget(self.key_note)
        self.update_key_note()
        self.listen(KEY_MESSAGE, self.key_changed)
        self.box.addWidget(top)

        # A phone has no Ctrl key, and no room for the hint
        self.run_text = "Add verses" if self.app.narrow else RUN
        row, self.buttons = button_row([(self.run_text, self.add_verses),
                                        ("Save result...", self.save_result),
                                        ("Clear", self.clear)])
        self.box.addWidget(row)

        rows = QSplitter(Qt.Vertical)
        upper = QSplitter(Qt.Vertical if self.app.narrow else Qt.Horizontal)   # stacked on a phone
        left, right = QWidget(), QWidget()
        lay = QVBoxLayout(left)
        lay.setContentsMargins(0, 0, 4, 0)
        lay.addWidget(label("Your text", heading=True))
        self.input = ReferenceText(self.app, VerseReferencerPanel)
        lay.addWidget(self.input)
        lay = QVBoxLayout(right)
        lay.setContentsMargins(4, 0, 0, 0)
        lay.addWidget(label("References found", heading=True))
        self.refs = ReferenceList(self.app, VerseReferencerPanel, self.input)
        lay.addWidget(self.refs.table)
        upper.addWidget(left)
        upper.addWidget(right)
        upper.setStretchFactor(0, 3)
        upper.setStretchFactor(1, 2)
        lower = QWidget()
        lay = QVBoxLayout(lower)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.addWidget(label("Result", heading=True))
        self.output = ReferenceText(self.app, VerseReferencerPanel, read_only=True)
        lay.addWidget(self.output)
        rows.addWidget(upper)
        rows.addWidget(lower)
        self.box.addWidget(rows, 1)

        self.status = label("Paste text or open a file.", wrap=self.app.narrow)
        self.box.addWidget(self.status)
        self.add_shortcut("Ctrl+Return", self.add_verses)
        self.add_shortcut("Ctrl+Enter", self.add_verses)

    # ---- actions ---------------------------------------------------------

    def pick_file(self):
        path, _filter = QFileDialog.getOpenFileName(self, "Open a text file", "",
                                                    "Text files (*.txt);;All files (*)")
        if path:
            self.load_file(path)

    def load_file(self, path):
        try:
            text, _encoding = read_text(path)
        except OSError as e:
            show_error(self, f"Couldn't open the file:\n{e}")
            return
        self.show_source(path)
        self.input.setPlainText(text)
        self.status.setText(f"Loaded {display_name(path)}")

    def show_source(self, path):
        """Remember the file text came from. On Android it's a content://
        address, so the box shows the document's name instead."""
        self.source = path
        self.path.setText(display_name(path) if is_content(path) else path)
        self.path.setToolTip(path)

    def translation_changed(self, value):
        self.app.settings[verses.SETTING] = value
        self.update_key_note()

    def key_changed(self):
        """Setup saved or removed the key. Until the user picks a translation
        themselves, follow it: NASB95 with a key, ASV without."""
        if verses.SETTING not in self.app.settings:
            self.translation.blockSignals(True)
            self.translation.setCurrentText(verses.default_translation())
            self.translation.blockSignals(False)
        self.update_key_note()

    def update_key_note(self):
        self.key_note.setText(verses.key_note(self.translation.currentText()))

    def add_verses(self):
        text = self.input.toPlainText()
        if not text.strip():
            self.status.setText("Nothing to do: the text box is empty.")
            return
        if self.running:
            return
        translation = self.translation.currentText()
        run = self.buttons[self.run_text]
        run.setEnabled(False)
        self.running = True
        self.status.setText(f"Adding {translation} verses...")

        def done(answer):
            result, message = answer
            self.output.setPlainText(result)
            self.status.setText(message)
            run.setEnabled(True)
            self.running = False

        def failed(error):
            run.setEnabled(True)
            self.running = False
            self.status.setText("Failed.")
            show_error(self, str(error))

        run_in_background(self, lambda: verses.add_verses(text, translation), done, failed)

    def save_result(self):
        result = self.output.toPlainText()
        if not result.strip():
            self.status.setText("Nothing to save yet: press Add verses first.")
            return
        path, _filter = QFileDialog.getSaveFileName(
            self, "Save the result", verses.result_name(display_name(self.source)),
            "Text files (*.txt)")
        if not path:
            return
        if not has_extension(path):
            path += ".txt"
        try:
            write_text(path, result)
        except OSError as e:
            show_error(self, f"Couldn't save the file:\n{e}")
            return
        self.status.setText(f"Saved {display_name(path)}")

    def clear(self):
        self.input.setPlainText("")
        self.output.setPlainText("")
        self.show_source("")
        self.status.setText("Cleared.")

    def save_state(self):
        return {"path": self.source, "input": self.input.toPlainText(),
                "output": self.output.toPlainText(), "status": self.status.text()}

    def load_state(self, state):
        self.show_source(state.get("path", ""))
        self.input.setPlainText(state.get("input", ""))
        self.output.setPlainText(state.get("output", ""))
        self.status.setText(state.get("status", ""))
