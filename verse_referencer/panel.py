"""
panel.py - the Verse Referencer tool for the Bible study window.

Paste text (or open a file), see the references it finds as you type, then
press "Add verses" to get a copy with every verse written out. Right-click a
reference (in the text, the list or the result) for actions from other tools.
The work itself is done by bible_refs.py; this file is only the screen.
"""

import os
from tkinter import filedialog

from first_run.window import KEY_MESSAGE
from shared.references import ReferenceList, attach_reference_menu
from toolkit.app import ToolPanel
from toolkit.blocks import (button_row, dropdown, file_picker, get_text,
                            group, heading, label, run_in_background,
                            set_text, show_error, side_by_side,
                            stacked, status_bar, text_area)
from toolkit.files import read_text, write_text

from . import bible_refs

SETTING = "verse_referencer.translation"
RUN = "Add verses  (Ctrl+Enter)"


def default_translation():
    """The translation to start on when the user hasn't picked one: the
    usual one (NASB95) if there's an API.Bible key for it, otherwise one
    that works offline (ASV), so a first run without a key just works."""
    choices = bible_refs.usable_translations()
    offline = [name for name in choices if bible_refs.TRANSLATIONS[name].get("bible_file")]
    default = bible_refs.DEFAULT_TRANSLATION
    if default in choices and (default in offline or os.environ.get("APIBIBLE_KEY")):
        return default
    return offline[0] if offline else choices[0]


class VerseReferencerPanel(ToolPanel):
    title = "Verse Referencer"

    def build(self):
        self.status = status_bar(self, "Paste text or open a file.")

        top = group(self, "Input")
        self.path = file_picker(top, "Text file:", on_pick=self.load_file)
        self.running = False      # True while Add verses works in the background
        choices = bible_refs.usable_translations()
        start = self.app.settings.get(SETTING)
        if start not in choices:  # none picked yet, or one that was renamed or removed
            start = default_translation()
        self.translation = dropdown(top, "Translation:", choices, value=start,
                                    on_change=self.translation_changed)
        self.key_note = label(top, "", wrap="fit", hide_when_empty=True)
        self.update_key_note()
        self.app.subscribe(KEY_MESSAGE, self.key_changed)       # Setup saved or removed it

        self.buttons = button_row(self, [(RUN, self.add_verses),
                                         ("Save result...", self.save_result),
                                         ("Clear", self.clear)])

        # Two big rows: stacked() makes both shrink together when the window
        # gets small, instead of the Result area being squeezed out.
        top, bottom = stacked(self, weights=(1, 1))
        left, right = side_by_side(top, weights=(3, 2))
        heading(left, "Your text")
        self.input = text_area(left, height=6, width=40)
        heading(right, "References found")
        self.refs = ReferenceList(right, self.app, VerseReferencerPanel, self.input)

        heading(bottom, "Result")
        self.output = text_area(bottom, height=6, readonly=True, width=40)

        attach_reference_menu(self.input, self.app, VerseReferencerPanel)
        attach_reference_menu(self.output, self.app, VerseReferencerPanel)
        self.bind_key("<Control-Return>", self.add_verses)
        # The text box would otherwise add a new line before the shortcut runs.
        self.input.bind("<Control-Return>", lambda e: (self.add_verses(), "break")[1])

    # ---- actions ---------------------------------------------------------

    def load_file(self, path):
        try:
            text, _encoding = read_text(path)    # UTF-8 or an older Windows file
        except OSError as e:
            show_error(f"Couldn't open the file:\n{e}")
            return
        set_text(self.input, text)
        self.status.set(f"Loaded {os.path.basename(path)}")

    def translation_changed(self, value):
        self.app.settings[SETTING] = value
        self.update_key_note()

    def key_changed(self):
        """Setup saved or removed the key. Until the user picks a translation
        themselves, follow it: NASB95 with a key, ASV without."""
        if SETTING not in self.app.settings:
            self.translation.set(default_translation())
        self.update_key_note()

    def update_key_note(self):
        tr = bible_refs.TRANSLATIONS[self.translation.get()]
        if tr.get("bible_file"):
            self.key_note.set("Reads a Bible file on this computer (no internet).")
        elif os.environ.get("APIBIBLE_KEY"):
            self.key_note.set("Uses API.Bible; chapters already fetched are reused.")
        else:
            self.key_note.set("Needs an API.Bible key: add one in Tools > Setup...")

    def add_verses(self):
        text = get_text(self.input)
        if not text.strip():
            self.status.set("Nothing to do: the text box is empty.")
            return
        translation = self.translation.get()
        run_button = self.buttons[RUN]
        run_button.state(["disabled"])
        self.running = True
        self.status.set(f"Adding {translation} verses...")

        def work():                      # runs in the background: no widgets here
            source = bible_refs.make_source(translation)
            result, n_refs, n_verses = bible_refs.annotate(text, translation, source)
            return result, n_refs, n_verses, getattr(source, "calls", None)

        def done(answer):
            result, n_refs, n_verses, calls = answer
            set_text(self.output, result)
            msg = f"{n_refs} references, {n_verses} verses ({translation})"
            if calls is not None:
                msg += f", {calls} API.Bible calls"
            limit = bible_refs.TRANSLATIONS[translation].get("verse_limit")
            if limit and n_verses > limit:
                msg += f"  WARNING: over the {limit}-verse quotation limit"
            self.status.set(msg)
            run_button.state(["!disabled"])
            self.running = False

        def failed(error):
            run_button.state(["!disabled"])
            self.running = False
            self.status.set("Failed.")
            show_error(str(error))

        run_in_background(self, work, done, failed)

    def save_result(self):
        result = get_text(self.output)
        if not result.strip():
            self.status.set("Nothing to save yet: press Add verses first.")
            return
        suggested = ""
        if self.path.get():
            suggested = os.path.splitext(os.path.basename(self.path.get()))[0] + "_verses.txt"
        path = filedialog.asksaveasfilename(defaultextension=".txt",
                                            initialfile=suggested,
                                            filetypes=[("Text files", "*.txt")])
        if path:
            try:
                write_text(path, result)
            except OSError as e:
                show_error(f"Couldn't save the file:\n{e}")
                return
            self.status.set(f"Saved {path}")

    def clear(self):
        set_text(self.input, "")
        set_text(self.output, "")
        self.path.set("")
        self.status.set("Cleared.")

    # ---- moving between tab and window -----------------------------------

    def save_state(self):
        status = self.status.get()
        if self.running:          # the result would arrive at the old, closed tool
            status = "Moved while adding verses, so that run was stopped. Press Add verses again."
        return {"path": self.path.get(), "input": get_text(self.input),
                "output": get_text(self.output), "status": status}

    def load_state(self, state):
        self.path.set(state.get("path", ""))
        set_text(self.input, state.get("input", ""))
        set_text(self.output, state.get("output", ""))
        self.status.set(state.get("status", ""))
