"""
highlights.py - highlights for the tkinter tools. The highlights themselves
(the file, the kinds, the colors) are in bible_core/highlights.py; this adds
what the tkinter window needs: one store per program, changes that tell
every tool, and the "pick a color" sub-menu.

    app.subscribe(MESSAGE, self.redraw)
    color = store(app).color(verse_key("John", 3, 16))   # 0-9, or None
"""

import tkinter as tk

from bible_core import highlights as core
# The names tools have always found here
from bible_core.highlights import (COLORS, KIND_NAMES, MESSAGE, WHOLE_NT_KINDS,  # noqa: F401
                                   HighlightStore, form_key, grammar_key, strongs_key,
                                   verse_key, verse_targets, word_key)
from toolkit import themes
from toolkit.blocks import show_error


def color_value(color, colors=None):
    """The background for color number 0-9 in a theme (default: the current one)."""
    colors = colors or themes.current()
    return core.background(color, colors["dark"])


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
    try:
        core.apply_change(store(app), apply)
    except OSError as e:
        show_error(core.save_error(e), "Highlights")
        return False
    app.publish(MESSAGE)
    return True


def change(app, key, color, **info):
    """Highlight something (color 0-9), or remove its highlight (color None).
    Returns True if it was saved."""
    return _commit(app, core.color_targets([(key, info)], color))


def rename(app, color, name):
    """Name a color ("Promises"). Returns True if it was saved."""
    return _commit(app, core.rename_color(color, name))


def color_menu_items(app, targets):
    """A sub-menu of the ten colors, plus "Remove highlight" if needed.

    targets is a list of (key, info) to color together, e.g. every verse of
    "John 3:16-18". The current color is checked when they all share one.
    """
    s = store(app)
    shared = s.shared_color(targets)
    # -1 (no check mark) unless they all share one color. Not None: an
    # IntVar given None quietly becomes 0, which would check Yellow.
    var = tk.IntVar(value=-1 if shared is None else shared)
    app.root._highlight_menu_var = var      # keep it alive while the menu is up

    def pick(color):
        _commit(app, core.color_targets(targets, color))

    fg = themes.current()["field_fg"]
    items = [(s.label(c), lambda c=c: pick(c),
              {"choice": (var, c), "swatch": color_value(c), "swatch_fg": fg})
             for c in range(len(COLORS))]
    if s.any_highlighted(targets):
        items += [None, ("Remove highlight", lambda: pick(None))]
    return items
