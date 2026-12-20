"""
references.py - Bible references in text, and the actions other tools offer
for them. No screen code.

Tools offer actions for a reference ("Open in Word Analysis", "Add to notes")
with app.add_action(KIND, ...); reference_menu_items() gathers them for one
or more references, so a new action appears everywhere references do. The
menu items are in the toolkit's popup_menu() form, which a Qt or Android
front end reads too: (label, function), (label, [sub-items]), (label, None)
for a greyed-out title, and None for a line between groups.
"""

from bible_core import highlights as hl
from verse_referencer import bible_refs

KIND = "reference"   # the app.add_action() kind for Bible references
Segment = bible_refs.Segment


def make_reference(book, chapter, verse=None):
    """A reference to one verse (or a whole chapter if verse is None)."""
    return Segment(book, chapter, verse, chapter, verse)


def reference_menu_items(app, segments, owner):
    """Menu items for one or more references: a greyed-out title plus every
    action other tools offer. Several references each get a sub-menu.
    app needs actions_for(kind, item, exclude=owner)."""
    def actions(seg):
        found = app.actions_for(KIND, seg, exclude=owner)
        return found or [("(no actions for this reference)", None)]

    if len(segments) == 1:
        seg = segments[0]
        return [(seg.label(), None), None, *actions(seg)]
    return [(seg.label(), actions(seg)) for seg in segments]


def lines(text):
    """The lines of a text box's text. split("\\n"), not splitlines(): a text
    box only starts a new line at "\\n", so other line breaks (e.g. U+2028
    from web pages) mustn't count."""
    return text.split("\n")


def spans(text):
    """Every reference in a text: (line number from 1, start column, end
    column, [Segment, ...]), for coloring them or finding the one clicked."""
    found = []
    for n, line in enumerate(lines(text), start=1):
        for start, end, segs in bible_refs.find_reference_spans(line):
            found.append((n, start, end, segs))
    return found


def references_at(line, column):
    """The references at a column of a line of text, or [] if none."""
    for start, end, segs in bible_refs.find_reference_spans(line):
        if start <= column <= end:
            return segs
    return []


def listed(text):
    """The references to list for a text: [(label, line number, Segment)]."""
    rows = []
    for n, line in enumerate(lines(text), start=1):
        for seg in bible_refs.find_references(line):
            rows.append((seg.label(), n, seg))
    return rows


def reference_color(store, segment):
    """The highlight color (0-9) of a reference: that of its first
    highlighted verse. None if none of its verses is highlighted."""
    for key, _info in hl.verse_targets(segment):
        color = store.color(key)
        if color is not None:
            return color
    return None


def span_colors(store, text):
    """(line, start, end, color) for each highlighted reference in a text."""
    colored = []
    for n, start, end, segs in spans(text):
        colors = [reference_color(store, seg) for seg in segs]
        colors = [c for c in colors if c is not None]
        if colors:
            colored.append((n, start, end, colors[0]))
    return colored


def spaced(before, text):
    """A reference to insert after the character `before`, with a space in
    front unless it already follows a space or starts the text."""
    return " " + text if before and not before.isspace() else text
