"""
verses.py - the Verse Referencer's work: which translation to use, what to
say about it, and adding the verse text under every reference. No screen
code; verse_referencer/bible_refs.py does the reading and finding.
"""

import os

from verse_referencer import bible_refs

SETTING = "verse_referencer.translation"


def default_translation():
    """The translation to start on when the user hasn't picked one: the
    usual one (NASB95) if there's an API.Bible key for it, otherwise one
    that works offline (ASV), so a first run without a key just works."""
    choices = bible_refs.usable_translations()
    offline = [name for name in choices if bible_refs.TRANSLATIONS[name].get("bible_file")]
    default = bible_refs.DEFAULT_TRANSLATION
    if default in choices and (default in offline or os.environ.get("APIBIBLE_KEY")):
        return default
    return offline[0] if offline else choices[0]


def start_translation(settings):
    """The translation to show first: the one picked last time, if it's
    still there."""
    start = settings.get(SETTING)
    if start not in bible_refs.usable_translations():   # none yet, or renamed or removed
        start = default_translation()
    return start


def key_note(translation):
    """Where a translation's text comes from, or what it still needs."""
    tr = bible_refs.TRANSLATIONS[translation]
    if tr.get("bible_file"):
        from first_run.checks import on_android
        device = "this device" if on_android() else "this computer"
        return f"Reads a Bible file on {device} (no internet)."
    if os.environ.get("APIBIBLE_KEY"):
        return "Uses API.Bible; chapters already fetched are reused."
    return "Needs an API.Bible key: add one in Tools > Setup..."


def add_verses(text, translation):
    """The text with every reference's verses added under it, and a status
    line: (result, message). Slow (it may fetch from API.Bible), so a front
    end runs it in the background. Raises bible_refs.SourceError and the
    like when the verses can't be had."""
    source = bible_refs.make_source(translation)
    result, n_refs, n_verses = bible_refs.annotate(text, translation, source)
    calls = getattr(source, "calls", None)
    message = f"{n_refs} references, {n_verses} verses ({translation})"
    if calls is not None:
        message += f", {calls} API.Bible calls"
    limit = bible_refs.TRANSLATIONS[translation].get("verse_limit")
    if limit and n_verses > limit:
        message += f"  WARNING: over the {limit}-verse quotation limit"
    return result, message


def result_name(source_path):
    """A name to suggest for saving the result of a file's text."""
    if not source_path:
        return ""
    return os.path.splitext(os.path.basename(source_path))[0] + "_verses.txt"
