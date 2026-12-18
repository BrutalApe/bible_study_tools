"""
highlights.py - colored highlights on verses and Greek words, for any tool.

Five kinds of highlight, each with one of ten colors:
    a verse                         John 3:16
    one Greek word in a verse       John 3:16, word 5 (μονογενῆ)
    an exact form everywhere        every υἱόν (spelled the same, ignoring accents)
    a word in one grammar everywhere  every G5207 parsed N-ASM
    a Greek word everywhere         every word with Strong's number G26 (ἀγάπη),
                                    whatever its form

They are saved in highlights.json next to bible_study.py. Every tool shares
one store (store(app)); after a change, change() saves it and publishes the
"highlights changed" message so open tools can redraw:

    app.subscribe(MESSAGE, self.redraw)
    color = store(app).color(verse_key("John", 3, 16))   # 0-9, or None

color_menu_items() builds the "pick a color" sub-menu.

Your highlights are your work, so the file is handled carefully:
  * it's written safely (toolkit/files.py), so a crash can't cut it short;
  * if it can't be read (damaged, or edited by hand with a mistake), a copy is
    kept as highlights.json.damaged-<date> and you're told, instead of the
    highlights quietly disappearing and the file being overwritten;
  * if a change can't be saved, it's undone and you're told.
"""

import json
import os
import shutil
import time
import tkinter as tk

from toolkit import themes
from toolkit.blocks import show_error
from toolkit.files import write_json
from verse_referencer import bible_refs

HIGHLIGHTS_FILE = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "highlights.json")
MESSAGE = "highlights changed"      # published after every change

# (name, background on light themes, background on dark themes). The light
# ones suit dark text, the dark ones light text, so rows stay readable.
COLORS = [
    ("Yellow", "#fff59d", "#6b5d00"),
    ("Green", "#c5e1a5", "#2e5d1f"),
    ("Blue", "#bbdefb", "#1f4778"),
    ("Pink", "#f8bbd0", "#7a2a4f"),
    ("Orange", "#ffcc80", "#7a4300"),
    ("Purple", "#d1c4e9", "#4a3478"),
    ("Teal", "#b2dfdb", "#1d5c56"),
    ("Red", "#ef9a9a", "#7a2020"),
    ("Grey", "#d5d5d5", "#4f4f4f"),
    ("Brown", "#d7ccc8", "#5a4033"),
]

KIND_NAMES = {"verse": "Verse", "word": "Word", "form": "Form everywhere",
              "grammar": "Word + grammar everywhere", "strongs": "Word everywhere"}
WHOLE_NT_KINDS = ("form", "grammar", "strongs")   # not tied to one verse


def color_value(color, colors=None):
    """The background for color number 0-9 in a theme (default: the current one)."""
    colors = colors or themes.current()
    _name, light, dark = COLORS[color]
    return dark if colors["dark"] else light


# ---- keys: one string per highlighted thing ---------------------------------

def verse_key(book, chapter, verse):
    return f"verse:{book} {chapter}:{verse}"


def word_key(book, chapter, verse, word_num):
    return f"word:{book} {chapter}:{verse}#{word_num}"


def strongs_key(strongs):
    return f"strongs:G{strongs}"


def form_key(form):
    """form: the Greek word as written, folded by the Greek tool's plain()
    (lowercase, no accents or punctuation), e.g. "υιον"."""
    return f"form:{form}"


def grammar_key(strongs, grammar):
    return f"grammar:G{strongs} {grammar}"


# What each kind of highlight must contain: (field, type) pairs.
_FIELDS = {
    "verse": (("book", str), ("chapter", int), ("verse", int)),
    "word": (("book", str), ("chapter", int), ("verse", int), ("word", int)),
    "form": (("form", str),),
    "grammar": (("strongs", str), ("grammar", str)),
    "strongs": (("strongs", str),),
}


def _is_valid(item):
    if not isinstance(item, dict) or not isinstance(item.get("key"), str):
        return False
    color, kind = item.get("color"), item.get("kind")
    if not isinstance(color, int) or not 0 <= color < len(COLORS) or kind not in _FIELDS:
        return False
    return all(isinstance(item.get(name), kind_type) for name, kind_type in _FIELDS[kind])


# ---- the store -------------------------------------------------------------

class HighlightStore:
    """Every highlight, plus an optional name for each color.

    problem: None, or a message about a file that couldn't be read properly
    (store() shows it once).
    """

    def __init__(self, path=None):
        self.path = path or HIGHLIGHTS_FILE   # read now, not at import: tests change it
        self.items = {}                  # key -> dict (see set())
        self.names = [""] * len(COLORS)
        self.problem = None
        self._can_save = True
        if os.path.exists(self.path):
            self._load()

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
        except OSError as e:
            # Exists but can't be read (locked, no permission): never overwrite it.
            self._can_save = False
            self.problem = (f"Couldn't read your highlights file, so highlights "
                            f"can't be changed this time:\n{e}")
            return
        except ValueError as e:
            self.problem = self._set_aside(f"it is damaged ({e})")
            return
        if not isinstance(data, dict):
            data = {}
        names = data.get("names", [])
        items = data.get("items", [])
        good_names = isinstance(names, list) and all(isinstance(n, str) for n in names)
        if good_names:
            self.names = (names + [""] * len(COLORS))[:len(COLORS)]
        items = items if isinstance(items, list) else []
        valid = [i for i in items if _is_valid(i)]
        self.items = {i["key"]: i for i in valid}
        bad = len(items) - len(valid)
        if bad or not good_names or not data:
            what = (f"{bad} of its highlights couldn't be read" if bad
                    else "part of it couldn't be read")
            self.problem = self._set_aside(what)

    def _set_aside(self, what):
        """Keep a copy of a file that couldn't be read properly, and return a
        message saying so."""
        copy = f"{self.path}.damaged-{time.strftime('%Y%m%d-%H%M%S')}"
        try:
            shutil.copy2(self.path, copy)
            kept = f"A copy of the file was kept as:\n{copy}"
        except OSError as e:
            self._can_save = False
            return (f"Your highlights file couldn't be read properly ({what}), "
                    f"and a copy couldn't be kept ({e}), so it won't be "
                    "changed this time.")
        return (f"Your highlights file couldn't be read properly: {what}. "
                f"The highlights that could be read are shown.\n\n{kept}")

    def save(self):
        if not self._can_save:
            raise OSError("the highlights file couldn't be read when the program "
                          "started, so it isn't overwritten")
        data = {"names": self.names,
                "items": sorted(self.items.values(), key=lambda i: i["key"])}
        write_json(self.path, data, indent=1, ensure_ascii=False)

    # -- reading

    def color(self, key):
        item = self.items.get(key)
        return item["color"] if item else None

    def word_colors(self, book, chapter, verse, word_num, strongs, form="", grammar=""):
        """Colors that apply to one Greek word, most specific first: the word
        itself, its exact form, its word + grammar, its word everywhere, and
        last its verse."""
        keys = [word_key(book, chapter, verse, word_num), form_key(form),
                grammar_key(strongs, grammar), strongs_key(strongs),
                verse_key(book, chapter, verse)]
        return [self.items[k]["color"] for k in keys if k in self.items]

    def with_color(self, colors=None):
        """Highlights whose color is in colors (all of them if None)."""
        return [i for i in self.items.values()
                if colors is None or i["color"] in colors]

    def label(self, color):
        """ "Yellow", or "Yellow: Promises" once the color has a name."""
        name = self.names[color]
        return f"{COLORS[color][0]}: {name}" if name else COLORS[color][0]

    # -- changing (use change() / rename() below, which also save and tell the tools)

    def set(self, key, color, **info):
        """info: kind (see KIND_NAMES), then book, chapter, verse, word (word
        number), strongs, grammar or form as that kind needs, and text (the
        Greek word, for showing)."""
        self.items[key] = {"key": key, "color": color, **info}

    def remove(self, key):
        self.items.pop(key, None)


def store(app):
    """The program's one HighlightStore, loaded the first time it's asked for.
    If its file had a problem, the user is told once, when the window is up."""
    if getattr(app, "highlight_store", None) is None:
        app.highlight_store = HighlightStore()
        problem = app.highlight_store.problem
        if problem:
            app.root.after(500, lambda: show_error(problem, "Highlights"))
    return app.highlight_store


def _commit(app, apply):
    """Make a change with apply(store), save it, and tell every tool. If it
    can't be saved, the change is undone and the user is told. Returns True
    if it was saved."""
    s = store(app)
    old_items, old_names = dict(s.items), list(s.names)
    apply(s)
    try:
        s.save()
    except OSError as e:
        s.items, s.names = old_items, old_names
        show_error(f"Couldn't save the highlights, so nothing was changed:\n{e}",
                   "Highlights")
        return False
    app.publish(MESSAGE)
    return True


def change(app, key, color, **info):
    """Highlight something (color 0-9), or remove its highlight (color None).
    Returns True if it was saved."""
    def apply(s):
        if color is None:
            s.remove(key)
        else:
            s.set(key, color, **info)
    return _commit(app, apply)


def rename(app, color, name):
    """Name a color ("Promises"). Returns True if it was saved."""
    def apply(s):
        s.names[color] = name.strip()
    return _commit(app, apply)


# ---- menus -------------------------------------------------------------------

def color_menu_items(app, targets):
    """A sub-menu of the ten colors, plus "Remove highlight" if needed.

    targets is a list of (key, info) to color together, e.g. every verse of
    "John 3:16-18". The current color is checked when they all share one.
    """
    s = store(app)
    current = {s.color(key) for key, _info in targets}
    # -1 (no check mark) unless they all share one color. Not None: an
    # IntVar given None quietly becomes 0, which would check Yellow.
    shared = current.pop() if len(current) == 1 else None
    var = tk.IntVar(value=-1 if shared is None else shared)
    app.root._highlight_menu_var = var      # keep it alive while the menu is up

    def pick(color):
        def apply(store_):
            for key, info in targets:
                if color is None:
                    store_.remove(key)
                else:
                    store_.set(key, color, **info)
        _commit(app, apply)

    fg = themes.current()["field_fg"]
    items = [(s.label(c), lambda c=c: pick(c),
              {"choice": (var, c), "swatch": color_value(c), "swatch_fg": fg})
             for c in range(len(COLORS))]
    if any(s.color(key) is not None for key, _info in targets):
        items += [None, ("Remove highlight", lambda: pick(None))]
    return items


def verse_targets(segment):
    """(key, info) for each verse of a reference, or [] if it can't be
    highlighted verse by verse (a whole chapter, a range across chapters, or
    a verse that doesn't exist). A range is cut off at the chapter's last
    verse, so "Ps 1:1-999" means Psalm 1:1-6."""
    if segment.v1 is None or segment.ch1 != segment.ch2:
        return []
    last = segment.v2 if segment.v2 is not None else segment.v1
    count = bible_refs.verse_count(segment.book, segment.ch1)
    if count is not None:
        last = min(last, count)
    if segment.v1 < 1 or last < segment.v1:
        return []
    return [(verse_key(segment.book, segment.ch1, v),
             {"kind": "verse", "book": segment.book, "chapter": segment.ch1, "verse": v})
            for v in range(segment.v1, last + 1)]
