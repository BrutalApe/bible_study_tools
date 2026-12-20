"""Greek Analysis Tool: browse and search every word of the Hebrew Old Testament
and the Greek New Testament.

Pick a book and chapter to see each word with its transliteration, English,
Strong's number, dictionary form and grammar. Search a chapter or its whole
testament.

Tk has no right-to-left layout on Linux, so there it shows Hebrew words with
their letters in the wrong order (the tool says so under an Old Testament
chapter). The Qt version of Bible Study (bible_study_qt.py) shows them right.

This file is the tkinter screen (GreekView) and the stand-alone program. What
it shows comes from bible_core/words.py (the database, searches, steps), which
every front end shares.

Data: STEPBible.org / Tyndale House TAHOT and TAGNT, CC BY 4.0 (bundled as
data/nt.sqlite, built by build/build_db.py).
"""
import heapq
import os
import sys
from pathlib import Path

try:
    import bible_core  # noqa: F401
except ImportError:     # run as a script from its own folder: add the project folder
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from bible_core import words as core  # noqa: E402
# The database and its helpers, where other code has always found them
from bible_core.words import (COLUMNS, MAX_RESULTS, REF_WITH_BOOK,  # noqa: E402,F401
                              SEARCH_FIELDS, STRETCH, DatabaseUnusable, WordDB,
                              open_read_only, plain, row_values)

APP_NAME = "Greek Analysis Tool"     # this window's name (Qt's tool is "Word Analysis")
# Tk lays out text left to right only on Linux (no bidi): Hebrew comes out backwards
NO_RIGHT_TO_LEFT = sys.platform.startswith("linux")
HEBREW_BACKWARDS = ("Tk shows Hebrew letters in the wrong order on Linux; the Qt version "
                    "of Bible Study shows them right.   ")


def resource_path(rel):
    """Path to a bundled file, both when run as a script and from a PyInstaller build."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel


def system_font(size, bold=False):
    """The system's normal font (TkDefaultFont: Segoe UI on Windows) at this
    size. Never a font named by family, which only some systems have. (A host
    with fonts of its own, like Bible Study's toolkit, passes those instead.)"""
    from tkinter import font as tkfont
    font = tkfont.nametofont("TkDefaultFont").copy()
    font.configure(size=size, weight="bold" if bold else "normal")
    return font


class GreekView:
    """The word browser as a reusable piece of screen.

    It builds everything inside `parent` (any Frame), so the same code runs in
    its own window (run_gui below) or as a tab in the Bible Study program
    (panel.py). It never creates a Tk() window or calls mainloop().

    fonts: (row font, heading font) for the table; the system's own font,
    a little bigger, if None. Colors come from the host: set_colors(), and
    the named styles "Greek.Treeview", "Greek.Treeview.Heading",
    "Muted.TLabel" and "Warning.TLabel" (run_gui sets them for its window).

    Hooks a host program can set:
      on_row_menu(event, (book, chapter, verse))  right-click on a word row
                                                  (selected_word() has the word)
      on_select(word_ids)    the selected rows changed: their words' ids
                             (WordDB.words_by_id), [] when none is selected

    Optional highlights: a host calls enable_highlights(source) to color
    rows and add a "Highlight" filter. source must have:
      word_colors(book, chapter, verse, word_num, strongs, form, grammar)
            -> [color, ...]  the colors that apply to a word; the first is shown
            (form: the word as written, folded by plain(); grammar: e.g. "N-ASM")
      filter_choices() -> ["All words", ...]   the filter's choices
      filter_targets(index) -> the words to keep for choice number index (> 0):
            {"verses": [(book, ch, v)], "words": [(book, ch, v, word_num)],
             "strongs": ["G26", ...], "forms": ["υιον", ...],
             "grammar": [("G5207", "N-ASM"), ...]}   (book = book name)
    and set_highlight_colors({color: background}) sets the row colors.
    """

    def __init__(self, parent, db, fonts=None):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk = tk, ttk
        self.parent, self.db = parent, db
        self.on_row_menu = None
        self.on_select = None
        self.highlights = None   # see enable_highlights()
        self.cb_highlight = None
        self._style(fonts)

        self.book_names = [name for _id, name, _n in db.books]
        self.book_by_name = {name: (bid, n) for bid, name, n in db.books}

        # --- state
        self.v_book = tk.StringVar(value=self.book_names[0])
        self.v_chapter = tk.StringVar(value="1")
        self.v_search = tk.StringVar()
        self.v_field = tk.StringVar(value=SEARCH_FIELDS[0])
        self.v_scope = tk.StringVar(value="chapter")
        self.v_non_na = tk.BooleanVar(value=False)
        self.v_status = tk.StringVar()
        self.row_refs = {}   # tree item id -> (book name, chapter, verse) for jump-to
        self.row_data = {}   # tree item id -> the word's database row
        self.pending = None  # id of a delayed refresh
        self.testament = None  # the book's: OT (Hebrew) or NT (Greek); see set_testament

        self._build()
        self.set_chapters()
        self.refresh()

    def _style(self, fonts):
        # Named styles ("Greek.Treeview") only change this table, not every
        # table in a program that has several tools. Kept on self: Tk forgets
        # a font as soon as Python no longer holds it.
        self.row_font, self.heading_font = fonts or (system_font(11),
                                                     system_font(10, bold=True))
        style = self.ttk.Style()
        # Rows as tall as the font needs: a fixed height cuts the text off on
        # a high-DPI screen, where fonts grow with the scaling.
        style.configure("Greek.Treeview", font=self.row_font,
                        rowheight=self.row_font.metrics("linespace") + 6)
        style.configure("Greek.Treeview.Heading", font=self.heading_font)

    def _build(self):
        ttk, parent = self.ttk, self.parent

        # --- navigation bar
        nav = ttk.Frame(parent, padding=(10, 10, 10, 4))
        nav.pack(fill="x")
        ttk.Label(nav, text="Book:").pack(side="left")
        self.cb_book = ttk.Combobox(nav, textvariable=self.v_book, values=self.book_names,
                                    state="readonly", width=18)
        self.cb_book.pack(side="left", padx=(4, 12))
        ttk.Label(nav, text="Chapter:").pack(side="left")
        self.cb_chapter = ttk.Combobox(nav, textvariable=self.v_chapter, state="readonly", width=5)
        self.cb_chapter.pack(side="left", padx=(4, 6))
        self.btn_prev = ttk.Button(nav, text="◀ Prev", width=8, command=lambda: self.step(-1))
        self.btn_prev.pack(side="left", padx=2)
        self.btn_next = ttk.Button(nav, text="Next ▶", width=8, command=lambda: self.step(1))
        self.btn_next.pack(side="left", padx=2)
        self.chk_non_na = ttk.Checkbutton(nav, text=core.INCLUDE_NON_NA, variable=self.v_non_na)
        self.chk_non_na.pack(side="left", padx=(20, 0))
        ttk.Button(nav, text="About", command=self.show_about).pack(side="right")

        # --- search bar
        sbar = self.sbar = ttk.Frame(parent, padding=(10, 4, 10, 4))
        sbar.pack(fill="x")
        ttk.Label(sbar, text="Search:").pack(side="left")
        self.entry = ttk.Entry(sbar, textvariable=self.v_search, width=28)
        self.entry.pack(side="left", padx=(4, 12))
        ttk.Label(sbar, text="in").pack(side="left")
        self.cb_field = ttk.Combobox(sbar, textvariable=self.v_field, values=SEARCH_FIELDS,
                                     state="readonly", width=16)
        self.cb_field.pack(side="left", padx=(4, 12))
        ttk.Radiobutton(sbar, text="This chapter", value="chapter",
                        variable=self.v_scope).pack(side="left")
        self.rb_whole = ttk.Radiobutton(sbar, text=core.WHOLE_NT, value="nt",
                                        variable=self.v_scope)
        self.rb_whole.pack(side="left", padx=(6, 0))
        ttk.Button(sbar, text="Clear",
                   command=lambda: self.v_search.set("")).pack(side="left", padx=(12, 0))

        # --- status bar (packed before the table so it keeps its place)
        status = ttk.Frame(parent, padding=(10, 4, 10, 8))
        status.pack(side="bottom", fill="x")
        ttk.Label(status, textvariable=self.v_status).pack(side="left")
        self.lbl_credit = ttk.Label(status, text=core.CREDIT,
                                    style="Muted.TLabel")
        self.lbl_credit.pack(side="right")
        # In the theme's warning color, like the words it explains
        self.lbl_nonna = ttk.Label(status, text=core.NOT_NA_NOTE + "   ",
                                   style="Warning.TLabel")
        self.lbl_nonna.pack(side="right")
        # Under an Old Testament chapter on Linux (set_testament)
        self.lbl_hebrew = ttk.Label(status, text=HEBREW_BACKWARDS, style="Warning.TLabel")

        # --- table
        frame = ttk.Frame(parent, padding=(10, 4, 10, 0))
        frame.pack(fill="both", expand=True)
        keys = [c[0] for c in COLUMNS]
        tree = self.tree = ttk.Treeview(frame, columns=keys, show="headings",
                                        style="Greek.Treeview")
        for key, heading, _long in COLUMNS:
            tree.heading(key, text=heading)
            tree.column(key, anchor="w", stretch=(key == STRETCH))
        ysb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        xsb = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)
        tree.grid(row=0, column=0, sticky="nsew")
        ysb.grid(row=0, column=1, sticky="ns")
        xsb.grid(row=1, column=0, sticky="ew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.fit_columns([], show_book=False)

        # --- behaviour
        self.cb_book.bind("<<ComboboxSelected>>", lambda e: (self.set_chapters(), self.refresh()))
        self.cb_chapter.bind("<<ComboboxSelected>>", self.refresh)
        for var in (self.v_search, self.v_field, self.v_scope, self.v_non_na):
            var.trace_add("write", self.refresh_soon)
        tree.bind("<Double-1>", self.on_double_click)
        tree.bind("<Button-3>", self.on_right_click)
        tree.bind("<<TreeviewSelect>>", self.on_selection)

    # ---- highlights (optional; see the class notes) ----------------------

    def enable_highlights(self, source):
        ttk = self.ttk
        self.highlights = source
        ttk.Label(self.sbar, text="Highlight:").pack(side="left", padx=(20, 4))
        self.cb_highlight = ttk.Combobox(self.sbar, state="readonly", width=24,
                                         values=source.filter_choices())
        self.cb_highlight.current(0)
        self.cb_highlight.pack(side="left")
        self.cb_highlight.bind("<<ComboboxSelected>>", self.refresh)
        self.refresh()

    def set_highlight_colors(self, backgrounds):
        for color, background in backgrounds.items():
            self.tree.tag_configure(f"hl{color}", background=background)

    def highlight_filter(self):
        """Index of the Highlight filter's choice (0 = no filter)."""
        return max(0, self.cb_highlight.current()) if self.cb_highlight else 0

    def set_highlight_filter(self, index):
        if self.cb_highlight:
            self.cb_highlight.current(index)
            self.refresh()

    def highlights_changed(self):
        """Call after highlights change: recolors the rows, keeping the scroll
        position (and re-filters if the Highlight filter is on)."""
        index = self.highlight_filter()
        self.cb_highlight["values"] = self.highlights.filter_choices()
        self.cb_highlight.current(index)
        if index:
            top = self.tree.yview()[0]
            self.refresh()
            self.tree.yview_moveto(top)
            return
        items = self.tree.get_children()
        rows = [self.row_data[item] for item in items]
        for item, row, shade in zip(items, rows, core.verse_shades(rows)):
            self.tree.item(item, tags=self._tags(row, shade))

    def selected_word(self):
        """The selected row as a dict, or None."""
        sel = self.tree.selection()
        return core.word_info(self.row_data[sel[0]]) if sel else None

    def _only(self):
        """The Highlight filter's words, as WordDB.search(only=...) wants them."""
        index = self.highlight_filter()
        if not index:
            return None
        return core.search_only(self.db, self.highlights.filter_targets(index))

    def _tags(self, row, shade):
        colors = []
        if self.highlights:
            colors = self.highlights.word_colors(row[0], row[2], row[3], row[13], row[7],
                                                 row[14], row[10])
        tags = (f"hl{colors[0]}",) if colors else (("alt",) if shade else ())
        return tags + (() if row[12] else ("nonna",))

    def set_colors(self, alt_row, not_na):
        """Color the rows: every other verse's background (alt_row), and the
        text of words not in Nestle-Aland (not_na). The host calls this, and
        again when its colors change (a theme)."""
        self.tree.tag_configure("alt", background=alt_row)
        self.tree.tag_configure("nonna", foreground=not_na)

    def fit_columns(self, rows, show_book):
        """Make each column as wide as its heading, its long value (COLUMNS)
        and the longest of its values in rows, measured in the table's fonts.
        Only the longest few values are measured, so a long list is quick."""
        columns = list(zip(*rows)) if rows else [()] * len(COLUMNS)
        for (key, heading, long), values in zip(COLUMNS, columns):
            heading = core.heading(key, heading, self.testament)
            if key == "ref" and show_book:
                long = REF_WITH_BOOK
            texts = [long] + heapq.nlargest(10, (str(v) for v in values), key=len)
            width = max([self.heading_font.measure(heading)]
                        + [self.row_font.measure(t) for t in texts]) + 16
            # The stretching column may grow, but not shrink below its text.
            self.tree.column(key, width=width, minwidth=width if key == STRETCH else 20)

    # ---- keyboard shortcuts: the host window binds these -----------------

    def shortcuts(self):
        """{key sequence: function} for the host window to bind."""
        return {
            "<Alt-Left>": lambda: self.step(-1),
            "<Alt-Right>": lambda: self.step(1),
            "<Control-f>": self.focus_search,
        }

    def focus_search(self):
        self.entry.focus_set()
        self.entry.select_range(0, "end")

    # ---- behaviour -------------------------------------------------------

    def set_testament(self):
        """Word the controls for the book's testament: Hebrew or Greek, and
        which edition is the main text."""
        testament = self.db.testament(self.v_book.get())
        if testament == self.testament:
            return
        self.testament = testament
        self.chk_non_na.configure(text=core.testament_text(testament, "include"))
        self.rb_whole.configure(text=core.testament_text(testament, "whole"))
        self.lbl_nonna.configure(text=core.testament_text(testament, "not_main") + "   ")
        self.cb_field["values"] = [core.field_label(f, testament) for f in SEARCH_FIELDS]
        field = core.field_key(self.v_field.get())
        if core.field_label(field, testament) != self.v_field.get():
            self.v_field.set(core.field_label(field, testament))
        self.tree.heading("greek", text=core.testament_text(testament, "word"))
        # Hebrew reads from the right: its columns are set to the right
        for key in ("greek", "lemma"):
            self.tree.column(key, anchor="e" if testament == core.OT else "w")
        if testament == core.OT and NO_RIGHT_TO_LEFT:
            self.lbl_hebrew.pack(side="right", before=self.lbl_nonna)
        else:
            self.lbl_hebrew.pack_forget()

    def set_chapters(self, *_):
        self.set_testament()
        _bid, n = self.book_by_name[self.v_book.get()]
        self.cb_chapter["values"] = [str(i) for i in range(1, n + 1)]
        if not self.v_chapter.get().isdigit() or int(self.v_chapter.get()) > n:
            self.v_chapter.set("1")

    def fill(self, rows, show_book):
        tree = self.tree
        tree.delete(*tree.get_children())
        self.row_refs.clear()
        self.row_data.clear()
        shown = []
        for row, shade in zip(rows, core.verse_shades(rows)):
            vals = core.shown_values(row, show_book)
            shown.append(vals)
            item = tree.insert("", "end", values=vals, tags=self._tags(row, shade))
            self.row_refs[item] = (row[0], row[2], row[3])
            self.row_data[item] = row
        self.fit_columns(shown, show_book)

    def refresh(self, *_):
        book = self.v_book.get()
        bid, _n = self.book_by_name[book]
        ch = int(self.v_chapter.get())
        found = core.find_words(self.db, book, ch, self.v_search.get(),
                                core.field_key(self.v_field.get()),
                                whole_nt=self.v_scope.get() == "nt",
                                include_non_na=self.v_non_na.get(), only=self._only())
        self.tree.heading("ref", text="Book ch:v" if found.show_book else "Ref")
        self.fill(found.rows, show_book=found.show_book)
        self.v_status.set(found.status)
        back, on = core.can_step(self.db.books, bid, ch)
        self.btn_prev.state(["!disabled"] if back else ["disabled"])
        self.btn_next.state(["!disabled"] if on else ["disabled"])

    def refresh_soon(self, *_):
        # wait for a pause in typing before querying the whole testament
        if self.pending:
            self.tree.after_cancel(self.pending)
        self.pending = self.tree.after(250, self.refresh)

    def go(self, book_name, chapter, verse=None):
        """Show a chapter, and select the verse's first word if verse is given.
        A chapter past the end of the book shows the last one; a verse found
        only in other editions ticks "Include words not in Nestle-Aland" (or
        the Leningrad Codex)."""
        chapter, verse, non_na, notes = core.place_to_show(self.db, book_name, chapter, verse,
                                                           self.v_non_na.get())
        self.v_book.set(book_name)
        self.set_chapters()
        self.v_chapter.set(str(chapter))
        self.v_scope.set("chapter")
        self.v_search.set("")
        if non_na and not self.v_non_na.get():
            self.v_non_na.set(True)
        # the variable traces above queued a delayed refresh; cancel it so it can't clear the selection
        if self.pending:
            self.tree.after_cancel(self.pending)
            self.pending = None
        self.refresh()
        if verse is not None and not self._select_verse(verse):
            notes.append(core.no_verse_note(book_name, chapter, verse))
        if notes:
            self.v_status.set(self.v_status.get() + "   " + " ".join(notes))

    def _select_verse(self, verse):
        """Select a verse's first word and scroll it to the top. False if the
        table doesn't have that verse."""
        for item, ref in self.row_refs.items():
            if ref[2] == verse:
                self._scroll_to_top(item)
                self.tree.selection_set(item)
                return True
        return False

    def _scroll_to_top(self, item, context=0):
        """Scroll so the row (less `context` rows above it) is at the top of
        the table, not at the very bottom where see() alone would leave it."""
        rows = len(self.tree.get_children())
        self.tree.yview_moveto(max(0, self.tree.index(item) - context) / max(1, rows))

    def show_words(self, word_ids):
        """Open the chapter of the first of these words and select every one
        of them in it (ticking "Include words not in Nestle-Aland" if one
        needs it). False if none of them is in the database."""
        rows = self.db.words_by_id(word_ids)
        if not rows:
            return False
        first = rows[0]
        here = [row for row in rows if row[1:3] == first[1:3]]       # same book and chapter
        if not all(row[12] for row in here):
            self.v_non_na.set(True)
        self.go(first[0], first[2])
        wanted = {row[WordDB.ID] for row in here}
        items = [item for item, row in self.row_data.items() if row[WordDB.ID] in wanted]
        if items:
            self._scroll_to_top(items[0], context=2)
            self.tree.selection_set(items)
            self.tree.focus(items[0])          # the arrow keys go on from here
        return True

    def on_selection(self, _event=None):
        if self.on_select:
            self.on_select([self.row_data[item][WordDB.ID] for item in self.tree.selection()
                            if item in self.row_data])

    def step(self, delta):
        bid, _n = self.book_by_name[self.v_book.get()]
        self.go(*core.step_chapter(self.db.books, bid, int(self.v_chapter.get()), delta))

    def on_double_click(self, event):
        item = self.tree.identify_row(event.y)
        if item and self.tree.heading("ref", "text") != "Ref":   # a whole-testament list
            if self.cb_highlight:
                self.cb_highlight.current(0)     # show the whole chapter, not just matches
            self.go(*self.row_refs[item])

    def on_right_click(self, event):
        item = self.tree.identify_row(event.y)
        if item and self.on_row_menu:
            self.tree.selection_set(item)
            self.on_row_menu(event, self.row_refs[item])

    def show_about(self):
        from tkinter import messagebox
        messagebox.showinfo(f"About {APP_NAME}", core.about_text(self.db.meta))


def run_gui(db):
    """Run the tool in its own window (the stand-alone program and the .exe)."""
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title(APP_NAME)
    root.geometry("1400x800")
    root.minsize(900, 500)
    style = ttk.Style()
    style.theme_use("clam")

    # The stand-alone window's own colors (it has no color themes; in Bible
    # Study they come from the theme instead).
    style.configure("Greek.Treeview.Heading", background="#0a1b2e", foreground="white")
    style.map("Greek.Treeview.Heading", background=[("active", "#1d3557")])
    style.map("Greek.Treeview", background=[("selected", "#306998")])
    style.configure("Muted.TLabel", foreground="#555555")
    style.configure("Warning.TLabel", foreground="#8a5a00")
    view = GreekView(root, db)
    view.set_colors(alt_row="#f1f4f8", not_na="#8a5a00")
    for sequence, func in view.shortcuts().items():
        root.bind(sequence, lambda e, f=func: f())
    root.mainloop()


def main():
    try:
        db = WordDB()
    except (FileNotFoundError, DatabaseUnusable) as e:
        try:
            import tkinter.messagebox as mb
            mb.showerror(APP_NAME, str(e))
        except Exception:
            print(e)
        sys.exit(1)
    run_gui(db)


if __name__ == "__main__":
    main()
