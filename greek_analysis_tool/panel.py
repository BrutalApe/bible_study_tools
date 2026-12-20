"""
panel.py - the Greek Analysis Tool as a tab in the Bible Study program. It
shows the Hebrew Old Testament too (the Qt version calls it Word Analysis;
here the title stays, since saved layouts are named after it).

All the screen code lives in GreekView (greek_analysis_tool.py), which the
stand-alone program and the .exe also use. This file only connects it to the
Bible Study window:
  * "Open in Greek tool" on every reference's right-click menu
  * right-click a word row for actions on the word (e.g. "Show its English
    in the Reader") and its verse (e.g. "Add to notes"), and to highlight
    the word, here or everywhere
  * highlighted rows are colored, and the Highlight filter shows only them
  * selecting rows tells the other tools (WORDS_MESSAGE), so the Reader can
    mark their English
"""

from tkinter import ttk

from bible_core import highlights as core_hl
from bible_core import words as core
from bible_core.words import STRONGS_KIND, WORD_KIND, WORDS_MESSAGE  # noqa: F401
from first_run.window import DATABASE_MESSAGE, open_setup
from shared import highlights as hl
from shared.references import KIND, make_reference, reference_menu_items
from toolkit import themes
from toolkit.app import ToolPanel
from toolkit.blocks import button_row, heading, label, popup_menu

from .greek_analysis_tool import DatabaseUnusable, GreekView, WordDB


class GreekAnalysisPanel(ToolPanel):
    title = "Greek Analysis"
    _db = None              # the word database, loaded once (until Setup installs another) and shared
    _db_problem = None      # why it can't be read (DatabaseUnusable), until Setup replaces it

    @classmethod
    def database(cls):
        """The word database. Raises FileNotFoundError while it isn't
        installed, and DatabaseUnusable while it can't be read. A damaged one
        isn't read again (every right-click menu asks) until Setup installs
        another."""
        if cls._db is None:
            if cls._db_problem is not None:
                raise cls._db_problem
            try:
                cls._db = WordDB()
            except DatabaseUnusable as e:
                cls._db_problem = e
                raise
        return cls._db

    @classmethod
    def chapters(cls):
        """{book name: number of chapters}, or {} while there's no usable
        database (looked up each time, so it starts working once setup
        installs it)."""
        try:
            return {name: n for _id, name, n in cls.database().books}
        except (FileNotFoundError, DatabaseUnusable):
            return {}

    @classmethod
    def register(cls, app):
        # Setup installed a database: read it next time it's asked for, even
        # if the last one was damaged. (Subscribed before any tab opens, so it
        # runs before any tool's database_arrived.)
        def forget_database():
            cls._db = cls._db_problem = None
        app.subscribe(DATABASE_MESSAGE, forget_database)
        app.add_action(KIND, "Open in Greek tool",
                       lambda ref: cls.open_reference(app, ref),
                       # only chapters that exist
                       when=lambda ref: 1 <= ref.ch1 <= cls.chapters().get(ref.book, 0),
                       owner=cls)
        app.add_action(STRONGS_KIND, "Find every place in the Greek tool",
                       lambda strongs: cls.find_strongs(app, strongs),
                       when=lambda strongs: bool(cls.chapters()), owner=cls)

    @staticmethod
    def open_reference(app, ref):
        panel = app.show_tool(GreekAnalysisPanel)
        if panel.view:
            panel.view.set_highlight_filter(0)
            panel.view.go(ref.book, ref.ch1, ref.v1)

    @staticmethod
    def show_words(app, word_ids):
        """Open the chapter of these words (WordDB ids) and select them."""
        panel = app.show_tool(GreekAnalysisPanel)
        if panel.view:
            panel.view.set_highlight_filter(0)
            panel.view.show_words(word_ids)

    @staticmethod
    def find_strongs(app, strongs):
        """Search a Strong's number's whole testament for it (H: the Old)."""
        panel = app.show_tool(GreekAnalysisPanel)
        if panel.view:
            v = panel.view
            v.set_highlight_filter(0)
            testament = core.OT if core.strongs_label(strongs).startswith("H") else core.NT
            if v.db.testament(v.v_book.get()) != testament:
                v.go(next(name for bid, name, _n in v.db.books
                          if v.db.testament(bid) == testament), 1)
            v.v_field.set("Strong's number")
            v.v_scope.set("nt")
            v.v_search.set(core.strongs_label(strongs))

    def build(self):
        self.configure(padding=0)       # GreekView has its own padding
        if not getattr(self, "_connected", False):
            # Once only: build() runs again when the database arrives, and a
            # second subscribe() would make everything happen twice.
            self._connected = True
            self.app.subscribe(DATABASE_MESSAGE, self.database_arrived)
            self.app.subscribe(hl.MESSAGE, self.highlights_changed)
        try:
            db = self.database()
        except (FileNotFoundError, DatabaseUnusable) as problem:
            # Not there yet, or damaged: say so instead of the tool (the
            # program must still start, so that Setup can put it right).
            self.view = None
            box = ttk.Frame(self, padding=30)
            box.pack(anchor="n")
            title, text = core.database_problem(problem)
            heading(box, title)
            label(box, text, wrap=520)
            button_row(box, [("Set up the database...", lambda: open_setup(self.app))])
            return
        self.view = GreekView(self, db, fonts=(themes.ui_font(11),
                                               themes.ui_font(10, bold=True)))
        self.view.on_row_menu = self.show_word_menu
        self.view.on_select = self.words_selected
        self.view.enable_highlights(self)
        if not getattr(self, "_keys_bound", False):
            # Once, for whichever view there is: a new database makes a new one
            self._keys_bound = True
            for sequence in self.view.shortcuts():
                self.bind_key(sequence,
                              lambda s=sequence: self.view and self.view.shortcuts()[s]())

    def database_arrived(self):
        """Setup just installed a database (the first, or a new one): build
        the tool again with it, showing what it showed."""
        if not self.winfo_exists():
            return
        if getattr(self, "_pending_select", None):     # the old database's words
            self.after_cancel(self._pending_select)
            self._pending_select = None
        state = self.save_state()
        for child in self.winfo_children():
            child.destroy()
        self.build()
        self.on_theme(themes.current())
        self.load_state(state)

    def words_selected(self, word_ids):
        """Tell the other tools, once the selection settles (holding down an
        arrow key moves it many times a second)."""
        if getattr(self, "_pending_select", None):
            self.after_cancel(self._pending_select)

        def send():
            self._pending_select = None
            self.app.publish(WORDS_MESSAGE, word_ids=word_ids)
        self._pending_select = self.after(80, send)

    def highlights_changed(self):
        if self.view:
            self.view.highlights_changed()

    def on_theme(self, colors):
        if self.view:
            self.view.set_colors(alt_row=colors["alt_row"], not_na=colors["warning"])
            self.view.set_highlight_colors(
                {c: hl.color_value(c, colors) for c in range(len(hl.COLORS))})

    # ---- highlights: what GreekView.enable_highlights() asks for ------------

    def word_colors(self, book, chapter, verse, word_num, strongs, form, grammar):
        return hl.store(self.app).word_colors(book, chapter, verse, word_num, strongs,
                                              form, grammar)

    def filter_choices(self):
        return core_hl.filter_choices(hl.store(self.app))

    def filter_targets(self, index):
        return core_hl.filter_targets(hl.store(self.app), index)

    # ---- right-click menu on a word row -------------------------------------

    def show_word_menu(self, event, verse):
        book, chapter, verse_no = verse
        ref = make_reference(book, chapter, verse_no)
        word = self.view.selected_word()
        items = reference_menu_items(self.app, [ref], GreekAnalysisPanel)
        # actions on the word itself (e.g. the Reader's), then highlights
        # from the narrowest (this one word) to the widest (every form of it)
        word_actions = self.app.actions_for(WORD_KIND, word["id"], exclude=GreekAnalysisPanel)
        items[2:2] = word_actions + ([None] if word_actions else []) + [
            (title, hl.color_menu_items(self.app, targets))
            for title, targets in core_hl.word_targets(word)] + [None]
        popup_menu(event, items)

    # ---- moving between a tab and a window -----------------------------------

    def save_state(self):
        if not self.view:
            return {}
        v = self.view
        return {"book": v.v_book.get(), "chapter": v.v_chapter.get(),
                "search": v.v_search.get(), "field": v.v_field.get(),
                "scope": v.v_scope.get(), "non_na": v.v_non_na.get(),
                "highlight": v.highlight_filter()}

    def load_state(self, state):
        if not self.view or not state:
            return
        v = self.view
        v.go(state["book"], int(state["chapter"]))
        v.v_non_na.set(state["non_na"])
        v.v_field.set(state["field"])
        v.v_scope.set(state["scope"])
        v.v_search.set(state["search"])
        v.set_highlight_filter(state.get("highlight", 0))
        v.refresh()
