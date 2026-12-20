"""
files.py - reading and saving the text files the user picks.

On Android, the file picker doesn't give a path: it gives a content:// address
for a file the system's document provider owns. Python's open() can't use
one, and toolkit.files.write_text (which writes a temporary file beside the
target, then swaps it in) can't make a file "beside" it either. Qt's QFile
can open these addresses, so they go through QFile; ordinary paths still go
through toolkit.files, which never leaves a half-written file.
"""

import os

from PySide6.QtCore import QFile, QFileInfo, QIODevice

from toolkit import files

CONTENT = "content:"


def is_content(path):
    """True for an Android content:// address rather than a file path."""
    return path.startswith(CONTENT)


def display_name(path):
    """The file's name, to show the user. For a content:// address QFileInfo
    asks Android for the document's own name ("notes.txt", not "1")."""
    if is_content(path):
        return QFileInfo(path).fileName() or path
    return os.path.basename(path)


def has_extension(path):
    """True if the name already ends in an extension like .txt. A content://
    address names a document the picker already made, so it never gets one
    added (that would point to a different, missing document)."""
    return is_content(path) or bool(os.path.splitext(path)[1])


def read_text(path):
    """Like toolkit.files.read_text, for a path or a content:// address."""
    if not is_content(path):
        return files.read_text(path)
    f = QFile(path)
    if not f.open(QIODevice.OpenModeFlag.ReadOnly):
        raise OSError(f"Couldn't open {display_name(path)}: {f.errorString()}")
    try:
        raw = bytes(f.readAll().data())
    finally:
        f.close()
    for encoding in files.ENCODINGS:
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return text, "utf-8" if encoding == "utf-8-sig" else encoding


def write_text(path, text):
    """Like toolkit.files.write_text (UTF-8, "\\n" line endings), for a path
    or a content:// address. A content:// document is written in place:
    there is nowhere to put a temporary copy."""
    if not is_content(path):
        files.write_text(path, text)
        return
    data = text.encode("utf-8")
    f = QFile(path)
    # Asks for Truncate ("wt"), and falls back to plain "w" for a provider
    # that refuses it. Either way the file is cut to length after writing.
    write = QIODevice.OpenModeFlag.WriteOnly
    if not (f.open(write | QIODevice.OpenModeFlag.Truncate) or f.open(write)):
        raise OSError(f"Couldn't save to {display_name(path)}: {f.errorString()}")
    try:
        written = f.write(data)
        if written != len(data) or not f.flush():
            raise OSError(f"Couldn't save all of {display_name(path)}: {f.errorString()}")
        # Truncate alone isn't enough: on the Android 15 emulator a shorter
        # save still kept the old file's end. So cut it to the new length.
        # The check asks the file itself (fstat), not QFile.size(), which for
        # a content:// document still gave the old length after the cut.
        handle = f.handle()
        if not f.resize(len(data)) and handle >= 0:
            os.ftruncate(handle, len(data))
        if handle >= 0 and os.fstat(handle).st_size > len(data):
            raise OSError(f"Couldn't shorten {display_name(path)}: the end of the "
                          "older text is still in it")
    finally:
        f.close()
