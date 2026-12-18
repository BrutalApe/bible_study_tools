"""
files.py - reading and writing files safely (any program).

    text, encoding = read_text("notes.txt")   # UTF-8, or an older Windows file
    write_text("notes.txt", text)              # never leaves a half-written file
    write_json("settings.json", data)
    data = read_json("settings.json", default={})
    folder = settings_dir("my_tool")           # where per-user settings belong
    tail = FileTail("job.log"); tail.read_new() # what a log file gained since last time

Why bother:
  * Files written by older Windows programs aren't UTF-8. Reading them as
    UTF-8 (or as plain ASCII) turns letters like ’ or – into "�", and saving
    then destroys the original characters for good.
  * open(path, "w") empties the file first. If the program stops halfway
    through writing (a crash, power cut, OneDrive locking it), the file is left
    cut short. write_text() writes a temporary file next to it and swaps it in
    only when it's complete, so the file is always either old or new.
"""

import json
import os
import tempfile

# Tried in order. latin-1 can read any bytes at all, so reading never fails.
ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")


def read_text(path):
    """Read a text file whatever its encoding. Returns (text, encoding), where
    encoding is "utf-8", "cp1252" (older Windows) or "latin-1"."""
    with open(path, "rb") as f:
        raw = f.read()
    for encoding in ENCODINGS:
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    # The same line endings open(path) would give: "\n" only.
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text, "utf-8" if encoding == "utf-8-sig" else encoding


def write_text(path, text, encoding="utf-8"):
    """Write a whole text file safely (see the notes at the top)."""
    folder = os.path.dirname(os.path.abspath(path))
    handle, temp = tempfile.mkstemp(dir=folder, prefix=".~", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding=encoding, newline="\n") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)          # the swap: old file or new, never half
    except BaseException:
        try:
            os.remove(temp)
        except OSError:
            pass
        raise


def write_json(path, data, **options):
    """Save data as JSON safely. options go to json.dumps (e.g. indent=2)."""
    write_text(path, json.dumps(data, **options))


def read_json(path, default=None):
    """Load a JSON file, or return default if it's missing or unreadable."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def settings_dir(app_name):
    """The folder for this program's settings for the person using it,
    made if it's missing (returned as a pathlib.Path):

        Windows   %APPDATA%\\app_name          (C:\\Users\\you\\AppData\\Roaming)
        macOS     ~/Library/Application Support/app_name
        Linux     $XDG_CONFIG_HOME/app_name, usually ~/.config/app_name

    Keeping settings next to the program instead is fine for a tool only you
    use from your own folder, but not for one installed for others: they may
    not be allowed to write there, and would all share one file.
    """
    import sys
    from pathlib import Path
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    folder = base / app_name
    folder.mkdir(parents=True, exist_ok=True)
    return folder


class FileTail:
    """Follow a file that another program is still writing (a log), like
    `tail -f`:

        tail = FileTail("build.log")
        every(self, 500, lambda: out.write(tail.read_new()))

    read_new() returns the text added since the last call ("" if nothing,
    or if the file isn't there yet). A file that got shorter (started
    again) is read from the start. A character whose bytes haven't all
    been written yet waits for the next call instead of turning into "?".
    """

    def __init__(self, path):
        self.path = path
        self.position = 0

    def read_new(self, limit=1 << 20):
        try:
            with open(self.path, "rb") as f:
                f.seek(0, 2)
                if f.tell() < self.position:
                    self.position = 0
                f.seek(self.position)
                data = f.read(limit)
        except OSError:
            return ""
        keep = _whole_characters(data)
        self.position += keep
        return data[:keep].decode("utf-8", errors="replace")


def _whole_characters(data):
    """len(data), less a UTF-8 character cut off at its end."""
    i, trailing = len(data) - 1, 0
    while i >= 0 and trailing < 3 and (data[i] & 0xC0) == 0x80:
        i, trailing = i - 1, trailing + 1
    if i < 0:
        return len(data)
    lead = data[i]
    need = 4 if lead >= 0xF0 else 3 if lead >= 0xE0 else 2 if lead >= 0xC0 else 1
    return i if len(data) - i < need else len(data)
