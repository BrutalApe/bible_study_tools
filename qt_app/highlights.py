"""
highlights.py - highlights in the Qt window: one store for every tool,
changes that tell every tool, and the "pick a color" sub-menu. The
highlights themselves are in bible_core/highlights.py.
"""

from PySide6.QtCore import QTimer

from bible_core import highlights as core
from bible_core.highlights import COLORS, MESSAGE  # noqa: F401
from qt_app import themes
from qt_app.widgets import show_error


def color_value(color, colors=None):
    """The background for color number 0-9 in a theme (default: the current one)."""
    return core.background(color, (colors or themes.current())["dark"])


def store(app):
    """The program's one HighlightStore, loaded the first time it's asked for.
    If its file had a problem, the user is told once, when the window is up."""
    if getattr(app, "highlight_store", None) is None:
        app.highlight_store = core.HighlightStore()
        problem = app.highlight_store.problem
        if problem:
            QTimer.singleShot(500, lambda: show_error(app.window, problem, "Highlights"))
    return app.highlight_store


def commit(app, apply):
    """Make a change, save it and tell every tool; if it can't be saved, it's
    undone and the user is told. Returns True if it was saved."""
    try:
        core.apply_change(store(app), apply)
    except OSError as e:
        show_error(app.window, core.save_error(e), "Highlights")
        return False
    app.publish(MESSAGE)
    return True


def rename(app, color, name):
    return commit(app, core.rename_color(color, name))


def color_menu_items(app, targets):
    """A sub-menu of the ten colors (the current one ticked when they all
    share one), plus "Remove highlight" if any of them is highlighted."""
    s = store(app)
    shared = s.shared_color(targets)

    def pick(color):
        commit(app, core.color_targets(targets, color))

    items = [(s.label(c), lambda c=c: pick(c),
              {"swatch": color_value(c), "checked": c == shared})
             for c in range(len(COLORS))]
    if s.any_highlighted(targets):
        items += [None, ("Remove highlight", lambda: pick(None))]
    return items
