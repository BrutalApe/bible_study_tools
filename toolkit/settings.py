"""
settings.py - a program's settings: one JSON file in the program's own
folder in the user's settings (files.settings_dir):

    Linux     ~/.config/<name>/settings.json
    Windows   %APPDATA%\\<name>\\settings.json
    macOS     ~/Library/Application Support/<name>/settings.json

    settings = Settings("my_program", old=[HERE / "settings.json"])
    theme = settings.get("theme", themes.DEFAULT_THEME)
    settings["layout"] = dock.state()
    settings.save()

Every program keeps the same things under the same names, so a program
that hosts others (IPRing) finds them where it expects:

    "window"   where its window was (blocks.window_state; host.window_state)
    "theme"    its theme's name (host.theme_state)
    "layout"   its movable panels (DockManager.state())

Anything else is the program's own. A program that kept its settings
somewhere else before names that file in old=: it's read once, while the
new file doesn't exist yet, and never changed or removed (so going back to
an older version still finds it).
"""

from pathlib import Path

from toolkit.files import read_json, settings_dir, write_json

WINDOW, THEME, LAYOUT = "window", "theme", "layout"
FILE_NAME = "settings.json"


def settings_file(name) -> Path:
    """Where the program called name keeps its settings."""
    return settings_dir(name) / FILE_NAME


class Settings(dict):
    """A dict of the program's settings that knows its file.

    Settings(name, old=[...])  its file in the user's settings folder,
                               starting from the first old file found if
                               that file doesn't exist yet
    Settings(path=...)         exactly that file (tests use this)

    `path` is where save() writes; `read_from` is the file the settings came
    from (an old one, the first time), or None if there was none.
    """

    def __init__(self, name=None, path=None, old=()):
        super().__init__()
        if path is None and name is None:
            raise ValueError("Settings needs a program name or a path")
        self.path = Path(path) if path is not None else settings_file(name)
        self.read_from = None
        candidates = [self.path] + ([] if path is not None else
                                    [Path(p) for p in old if p])
        for candidate in candidates:
            if not candidate.is_file():
                continue
            data = read_json(candidate, None)
            if isinstance(data, dict):
                self.update(data)
                self.read_from = candidate
            break                    # the newest file there is, even if unreadable

    def set(self, key, value):
        self[key] = value

    def section(self, key) -> dict:
        """A dict inside the settings (made if it's missing or not a dict)."""
        value = self.get(key)
        if not isinstance(value, dict):
            value = self[key] = {}
        return value

    def save(self) -> bool:
        """Write the file safely (a crash mid-save never leaves half a file).
        False if it couldn't be written: settings are only preferences, so
        the caller tells the user and carries on."""
        try:
            # The folder too: it may have been removed since the program started.
            self.path.parent.mkdir(parents=True, exist_ok=True)
            write_json(self.path, dict(self), indent=2)
            return True
        except (OSError, TypeError, ValueError):
            return False
