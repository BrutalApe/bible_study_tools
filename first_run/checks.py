"""
checks.py - what the Setup window checks and does. No tkinter here, so every
function can be tested on its own.

The word database (about 136 MB: the Hebrew Old Testament and the Greek New
Testament, with the Berean Standard Bible linked to them) isn't kept in git.
It can be:
  * downloaded as a zip from the project's GitHub Release (DOWNLOAD below),
    checked against its SHA-256 checksum so a broken download is never used
  * built here from the STEPBible source files, in a copy that has them
    (they aren't in git either; the maintainer uses this to make the zip)
The API.Bible key is kept in the user's Windows environment variables (the
same place "setx" writes), never in a file in this folder.
"""

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile

from bible_core.words import CONTENTS, open_read_only

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GREEK = os.path.join(ROOT, "greek_analysis_tool")
DB_PATH = os.path.join(GREEK, "data", "nt.sqlite")
BUILD_SCRIPT = os.path.join(GREEK, "build", "build_db.py")
SOURCE_FILES = [os.path.join(GREEK, "build", "source", name) for name in
                ("TAHOT_Gen-Deu.txt", "TAHOT_Jos-Est.txt", "TAHOT_Job-Sng.txt",
                 "TAHOT_Isa-Mal.txt", "TEHMC.txt",
                 "TAGNT_Mat-Jhn.txt", "TAGNT_Act-Rev.txt", "TEGMC.txt")]
BOOKS = 66              # what a complete database has
MIN_WORDS = 400_000

# Where to download the database, and what it must look like. Written by
# make_release_zip.py; upload the zip it makes to a GitHub Release.
DOWNLOAD_INFO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "database.json")

# What a front end publishes to its tools (app.publish) when Setup changes them
DATABASE_MESSAGE = "database installed"     # the database arrived (the first, or a new one)
KEY_MESSAGE = "api key changed"             # the API.Bible key was saved or removed

KEY_NAME = "APIBIBLE_KEY"
NASB95_ID = "b8ee27bcd1cae43a-01"     # API.Bible's ID for the NASB 1995
SETTING_DONE = "setup_done"
SETTING_TRANSLATION = "verse_referencer.translation"


# --------------------------------------------------------------------------
# The word database
# --------------------------------------------------------------------------

def database_ok(path=None):
    """(True, message) if the database is there and can be read, else
    (False, the reason). path: DB_PATH if None (read now: tests change it)."""
    path = path or DB_PATH
    if not os.path.exists(path):
        return False, "Not installed."
    try:
        db = open_read_only(path)            # a # or % in the folder's name is fine
        try:
            words = db.execute("SELECT COUNT(*) FROM words").fetchone()[0]
            books = db.execute("SELECT COUNT(*) FROM books").fetchone()[0]
            contents = db.execute("SELECT value FROM meta WHERE key = 'contents'").fetchone()
        finally:
            db.close()
    except sqlite3.Error as e:
        return False, f"The file is there but can't be read ({e})."
    if contents is None or contents[0] != CONTENTS:
        return False, "It's the older database, with the New Testament only."
    if books != BOOKS or words < MIN_WORDS:
        return False, f"The file is incomplete ({books} books, {words:,} words)."
    return True, f"Installed ({words:,} words)."


def download_info():
    """{"url": ..., "sha256": ..., "size": ...} or None if not set up yet."""
    try:
        with open(DOWNLOAD_INFO, encoding="utf-8") as f:
            info = json.load(f)
        return info if info.get("url") and info.get("sha256") else None
    except (OSError, ValueError):
        return None


class DownloadError(Exception):
    """Downloading or installing failed. The message is written for the user."""


def download_database(progress=None, cancelled=None, info=None, dest=None):
    """Download the database zip, check it, and install it at dest (DB_PATH
    if None).

    progress(done_bytes, total_bytes) is called as it goes, and cancelled()
    is asked between chunks (return True to stop). Runs in a background
    thread, so neither may touch widgets. Raises DownloadError."""
    dest = dest or DB_PATH
    info = info or download_info()
    if not info:
        raise DownloadError("This copy of the program doesn't say where to download "
                            "the database from (first_run/database.json is missing).")
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    folder = os.path.dirname(dest)
    zip_fd, zip_path = tempfile.mkstemp(suffix=".zip", dir=folder)
    db_fd, db_path = tempfile.mkstemp(suffix=".sqlite", dir=folder)
    os.close(db_fd)
    try:
        digest = hashlib.sha256()
        try:
            with os.fdopen(zip_fd, "wb") as out, \
                    urllib.request.urlopen(info["url"], timeout=30) as resp:
                total = int(resp.headers.get("Content-Length") or info.get("size") or 0)
                done = 0
                while True:
                    if cancelled and cancelled():
                        raise DownloadError("Download cancelled.")
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
                    digest.update(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total)
        except urllib.error.HTTPError as e:
            raise DownloadError(f"The download server said HTTP {e.code}. "
                                "Please try again later.") from None
        except OSError as e:
            reason = getattr(e, "reason", e)
            raise DownloadError(f"Couldn't download the database ({reason}). "
                                "Check the internet connection and try again.") from None
        if digest.hexdigest() != info["sha256"].lower():
            raise DownloadError("The downloaded file doesn't match its checksum, so it "
                                "wasn't installed (it may be damaged). Please try again.")
        try:
            with zipfile.ZipFile(zip_path) as z, z.open("nt.sqlite") as src, \
                    open(db_path, "wb") as out:
                while chunk := src.read(1024 * 1024):
                    out.write(chunk)
        except (zipfile.BadZipFile, KeyError, OSError) as e:
            raise DownloadError(f"The downloaded zip couldn't be unpacked ({e}).") from None
        ok, message = database_ok(db_path)
        if not ok:
            raise DownloadError(f"The downloaded database isn't usable: {message}")
        os.replace(db_path, dest)           # only now replace anything already there
    finally:
        for path in (zip_path, db_path):
            if os.path.exists(path):
                os.remove(path)


def sources_present():
    return all(os.path.exists(p) for p in SOURCE_FILES)


def build_database():
    """Build the database from the STEPBible source files (takes about a
    minute). Returns build_db.py's output. Raises DownloadError on failure."""
    if not sources_present():
        raise DownloadError("The STEPBible source files (TAHOT, TEHMC, TAGNT, TEGMC) "
                            "aren't all in greek_analysis_tool\\build\\source.")
    python = sys.executable
    if python.lower().endswith("pythonw.exe"):          # started with pyw
        python = python[:-len("pythonw.exe")] + "python.exe"
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # no console flashing up
    result = subprocess.run([python, BUILD_SCRIPT], cwd=GREEK, capture_output=True,
                            text=True, encoding="utf-8", errors="replace",
                            creationflags=flags)
    output = (result.stdout + result.stderr).strip()
    if result.returncode != 0:
        raise DownloadError("Building the database failed:\n" + output[-1500:])
    ok, message = database_ok()
    if not ok:
        raise DownloadError(f"The database was built but isn't usable: {message}")
    return output


# --------------------------------------------------------------------------
# The API.Bible key
# --------------------------------------------------------------------------

# Only Windows has a place this program can save the key for later (the
# user's environment variables); elsewhere it comes from APIBIBLE_KEY.
KEY_SAVED_BY_PROGRAM = sys.platform == "win32"


def on_android():
    """Python 3.13+ says "android"; older builds (Pydroid 3, Termux) say
    "linux" but have this function."""
    return sys.platform == "android" or hasattr(sys, "getandroidapilevel")


def key_help():
    """What Setup says about where the key is kept on this system: a list of
    paragraphs, and lines of commands to show (or None)."""
    if KEY_SAVED_BY_PROGRAM:
        return (["The key is saved in your Windows user settings (like the setx command), "
                 "never in this folder. Testing uses one API.Bible request.",
                 "To see the saved key, open a new PowerShell or Command Prompt window "
                 "and run one of these:"],
                "PowerShell:      $env:APIBIBLE_KEY\nCommand Prompt:  echo %APIBIBLE_KEY%")
    if on_android():
        return (["On Android the key can't be saved yet, so the NASB95 translation isn't "
                 "available here."], None)
    return (["On this system Setup can't save the key. To use NASB95, set the "
             f"{KEY_NAME} environment variable before starting the program, for "
             "example with this line in ~/.profile (then log out and in again). "
             "Test key checks a pasted key with one API.Bible request."],
            f"export {KEY_NAME}=your-key")


def _saved_key():
    """The key saved in the user's Windows environment variables, which this
    program doesn't see in os.environ until it's restarted."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            return winreg.QueryValueEx(k, KEY_NAME)[0]
    except (ImportError, OSError):
        return ""


def api_key():
    return os.environ.get(KEY_NAME) or _saved_key()


def save_api_key(key):
    """Save the key for this program and every program started from now on.
    An empty key removes it."""
    import ctypes
    import winreg
    key = key.strip()
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0,
                        winreg.KEY_SET_VALUE) as k:
        if key:
            winreg.SetValueEx(k, KEY_NAME, 0, winreg.REG_SZ, key)
        else:
            try:
                winreg.DeleteValue(k, KEY_NAME)
            except FileNotFoundError:
                pass
    # Tell Windows (Explorer, new terminals) that the variables changed.
    HWND_BROADCAST, WM_SETTINGCHANGE, SMTO_ABORTIFHUNG = 0xFFFF, 0x001A, 0x0002
    ctypes.windll.user32.SendMessageTimeoutW(HWND_BROADCAST, WM_SETTINGCHANGE, 0,
                                             "Environment", SMTO_ABORTIFHUNG, 2000, None)
    if key:
        os.environ[KEY_NAME] = key        # this program can use it straight away
    else:
        os.environ.pop(KEY_NAME, None)


def test_api_key(key):
    """Ask API.Bible about the NASB95 (one API call). Returns its name, or
    raises bible_refs.SourceError with a message for the user."""
    from verse_referencer import bible_refs
    source = bible_refs.ApiBibleSource(key.strip(), NASB95_ID)
    data = source._get(f"/bibles/{NASB95_ID}")["data"]
    return data.get("nameLocal") or data.get("name") or NASB95_ID


def mask(key):
    """A key shown safely: only its last 4 characters."""
    return "•" * 8 + key[-4:] if len(key) > 8 else "•" * len(key)


# --------------------------------------------------------------------------
# The program's folder
# --------------------------------------------------------------------------

def folder_writable(folder=None):
    """(True, message) if highlights can be saved here. (Settings are kept
    in the user's settings folder: toolkit/settings.py.)"""
    folder = folder or ROOT
    try:
        fd, path = tempfile.mkstemp(dir=folder, prefix=".write_test_")
        os.close(fd)
        os.remove(path)
        return True, "Highlights can be saved here."
    except OSError as e:
        return False, (f"This folder can't be written to ({e.strerror}), so highlights "
                       "won't be saved. Move the program to a folder of your own, such "
                       "as Documents.")


# --------------------------------------------------------------------------
# When to show the Setup window
# --------------------------------------------------------------------------

def needs_setup(settings):
    """True the first time, and whenever the database is missing."""
    return not settings.get(SETTING_DONE) or not database_ok()[0]


def finish(settings):
    """Remember that setup was done. Without a key, start the Verse
    Referencer on ASV (offline) instead of NASB95."""
    settings[SETTING_DONE] = True
    if not api_key() and SETTING_TRANSLATION not in settings:
        settings[SETTING_TRANSLATION] = "ASV"
