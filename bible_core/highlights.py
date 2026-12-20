"""
highlights.py - colored highlights on verses and Hebrew or Greek words. No
screen code.

Five kinds of highlight, each with one of ten colors:
    a verse                         John 3:16
    one word in a verse             John 3:16, word 5 (μονογενῆ)
    an exact form everywhere        every υἱόν (spelled the same, ignoring accents)
    a word in one grammar everywhere  every G5207 parsed N-ASM
    a word everywhere               every word with Strong's number G26 (ἀγάπη),
                                    whatever its form

Strong's numbers are kept with their letter ("G26", "H430"). Files saved
before the Old Testament was added have bare Greek numbers ("26"): they're
read as "G26", and saved that way at the next change.

They are saved in highlights.json in the bible_study_tools folder. A front
end keeps one HighlightStore for every tool, changes it with apply_change()
(which saves it, or undoes the change if it couldn't be saved), and then
tells its tools to redraw.

Your highlights are your work, so the file is handled carefully:
  * it's written safely (toolkit/files.py), so a crash can't cut it short;
  * if it can't be read (damaged, or edited by hand with a mistake), a copy is
    kept as highlights.json.damaged-<date> and the store's `problem` says so,
    instead of the highlights quietly disappearing and the file being
    overwritten;
  * if a change can't be saved, it's undone (apply_change raises OSError).
"""

import json
import os
import shutil
import time

from bible_core.words import strongs_label
from toolkit.files import write_json
from verse_referencer import bible_refs

HIGHLIGHTS_FILE = os.path.join(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))), "highlights.json")
MESSAGE = "highlights changed"      # what a front end publishes after every change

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
WHOLE_NT_KINDS = ("form", "grammar", "strongs")   # not tied to one verse (the name is older
                                                   # than the Old Testament)


def background(color, dark):
    """The background for color number 0-9 on a light or dark theme."""
    _name, light, on_dark = COLORS[color]
    return on_dark if dark else light


# ---- keys: one string per highlighted thing ---------------------------------

def verse_key(book, chapter, verse):
    return f"verse:{book} {chapter}:{verse}"


def word_key(book, chapter, verse, word_num):
    return f"word:{book} {chapter}:{verse}#{word_num}"


def strongs_key(strongs):
    return f"strongs:{strongs_label(strongs)}"


def form_key(form):
    """form: the word as written, folded by words.plain() (lowercase,
    no accents, vowels or punctuation), e.g. "υιον", "אלהים"."""
    return f"form:{form}"


def grammar_key(strongs, grammar):
    return f"grammar:{strongs_label(strongs)} {grammar}"


def _upgrade(item):
    """A highlight saved before Strong's numbers had their letter ("26"),
    with it ("G26"), and its key to match."""
    if not isinstance(item, dict) or not isinstance(item.get("strongs"), str) \
            or item["strongs"] == strongs_label(item["strongs"]):
        return item
    item = dict(item, strongs=strongs_label(item["strongs"]))
    if item.get("kind") == "strongs":
        item["key"] = strongs_key(item["strongs"])
    elif item.get("kind") == "grammar" and isinstance(item.get("grammar"), str):
        item["key"] = grammar_key(item["strongs"], item["grammar"])
    return item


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
    (a front end shows it once).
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
        items = [_upgrade(i) for i in items] if isinstance(items, list) else []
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
        """Colors that apply to one word, most specific first: the word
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

    def shared_color(self, targets):
        """The color every one of these (key, info) targets has, or None if
        they don't all have the same one."""
        current = {self.color(key) for key, _info in targets}
        return current.pop() if len(current) == 1 else None

    def any_highlighted(self, targets):
        return any(self.color(key) is not None for key, _info in targets)

    # -- changing (through apply_change, which also saves)

    def set(self, key, color, **info):
        """info: kind (see KIND_NAMES), then book, chapter, verse, word (word
        number), strongs, grammar or form as that kind needs, and text (the
        Hebrew or Greek word, for showing)."""
        self.items[key] = {"key": key, "color": color, **info}

    def remove(self, key):
        self.items.pop(key, None)


def apply_change(store, apply):
    """Make a change with apply(store) and save it. If it can't be saved,
    the change is undone and the OSError raised for the front end to show."""
    old_items, old_names = dict(store.items), list(store.names)
    apply(store)
    try:
        store.save()
    except OSError:
        store.items, store.names = old_items, old_names
        raise


def color_targets(targets, color):
    """apply_change's apply for giving these (key, info) targets a color, or
    removing their highlight (color None)."""
    def apply(store):
        for key, info in targets:
            if color is None:
                store.remove(key)
            else:
                store.set(key, color, **info)
    return apply


def rename_color(color, name):
    """apply_change's apply for naming a color ("Promises")."""
    def apply(store):
        store.names[color] = name.strip()
    return apply


def save_error(error):
    return f"Couldn't save the highlights, so nothing was changed:\n{error}"


# ---- what to highlight ---------------------------------------------------------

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


def word_targets(word):
    """The ways one word can be highlighted, from the narrowest (this
    one word) to the widest (every form of it): [(menu label, [(key, info)])].
    word: as words.word_info() gives it."""
    book, chapter, verse = word["book"], word["chapter"], word["verse"]
    here = (word_key(book, chapter, verse, word["word"]),
            {"kind": "word", "book": book, "chapter": chapter, "verse": verse,
             "word": word["word"], "strongs": word["strongs"], "text": word["greek"]})
    form = (form_key(word["form"]),
            {"kind": "form", "form": word["form"], "text": word["greek"]})
    grammar = (grammar_key(word["strongs"], word["grammar"]),
               {"kind": "grammar", "strongs": word["strongs"],
                "grammar": word["grammar"], "text": word["lemma"]})
    everywhere = (strongs_key(word["strongs"]),
                  {"kind": "strongs", "strongs": word["strongs"], "text": word["lemma"]})
    number = strongs_label(word["strongs"])
    return [
        (f"Highlight this word ({word['greek']})", [here]),
        (f"Highlight this exact form everywhere ({word['greek']})", [form]),
        (f"Highlight this word everywhere as {word['grammar']} "
         f"({word['lemma']}, {number})", [grammar]),
        (f"Highlight this word everywhere, any form ({word['lemma']}, {number})",
         [everywhere]),
    ]


# ---- the Word Analysis tool's Highlight filter ----------------------------------

def filter_choices(store):
    return ["All words", "Any highlight"] + [store.label(c) for c in range(len(COLORS))]


def filter_targets(store, index):
    """The words to keep for filter choice number index (> 0), with book names:
    {"verses": [(book, ch, v)], "words": [(book, ch, v, word_num)],
     "strongs": ["G26", ...], "forms": ["υιον", ...], "grammar": [("G5207", "N-ASM"), ...]}"""
    colors = None if index == 1 else {index - 2}
    targets = {"verses": [], "words": [], "strongs": [], "forms": [], "grammar": []}
    for item in store.with_color(colors):
        if item["kind"] == "verse":
            targets["verses"].append((item["book"], item["chapter"], item["verse"]))
        elif item["kind"] == "word":
            targets["words"].append((item["book"], item["chapter"], item["verse"],
                                     item["word"]))
        elif item["kind"] == "form":
            targets["forms"].append(item["form"])
        elif item["kind"] == "grammar":
            targets["grammar"].append((item["strongs"], item["grammar"]))
        else:
            targets["strongs"].append(item["strongs"])
    return targets


# ---- the Highlights tool's list ---------------------------------------------------

BOOK_ORDER = {name: n for n, name in enumerate(bible_refs.BOOK_INFO)}


def sort_key(item):
    """Highlights in color order, then in Bible order (whole-testament ones last)."""
    if item["kind"] in WHOLE_NT_KINDS:
        place = (len(BOOK_ORDER), 0, 0, 0)       # after every verse
    else:
        place = (BOOK_ORDER.get(item["book"], 99), item["chapter"], item["verse"],
                 item.get("word", 0))
    return (item["color"], place, item.get("text", ""))


def _whole(item):
    """ "Whole OT" or "Whole NT": where a highlight that isn't tied to a verse
    applies (a Hebrew word's are in the Old Testament)."""
    if item["kind"] == "form":
        hebrew = is_hebrew(item.get("form", ""))
    else:
        hebrew = strongs_label(item.get("strongs", "")).startswith("H")
    return "Whole OT" if hebrew else "Whole NT"


def place_label(item):
    """Where a highlight is: "John 3:16", "John 3:16, word 5", "Whole NT (G26)",
    "Whole OT (H430)"..."""
    if item["kind"] == "strongs":
        return f"{_whole(item)} ({strongs_label(item['strongs'])})"
    if item["kind"] == "grammar":
        return f"{_whole(item)} ({strongs_label(item['strongs'])} as {item['grammar']})"
    if item["kind"] == "form":
        return f"{_whole(item)} (this form)"
    where = bible_refs.Segment(item["book"], item["chapter"], item["verse"],
                               item["chapter"], item["verse"]).label()
    if item["kind"] == "word":
        where += f", word {item['word']}"
    return where


def is_hebrew(text):
    """True if text has Hebrew letters in it."""
    return any("\u0590" <= c <= "\u05ff" for c in text)


def word_heading(items):
    """The heading of the Highlights table's word column, for the items
    listed: "Greek", "Hebrew", or "Hebrew / Greek" when both are there
    ("Greek" when no word is listed, as before the Old Testament)."""
    languages = {"Hebrew" if is_hebrew(item["text"]) else "Greek"
                 for item in items if item.get("text")}
    if languages == {"Hebrew"}:
        return "Hebrew"
    return "Hebrew / Greek" if len(languages) == 2 else "Greek"


def row_values(store, item):
    """(color, where, kind, text): a row of the Highlights tool's table."""
    return (store.label(item["color"]), place_label(item), KIND_NAMES[item["kind"]],
            item.get("text", ""))


def item_target(item):
    """A listed highlight as a (key, info) target, to recolor it."""
    return [(item["key"], {k: v for k, v in item.items() if k not in ("key", "color")})]
