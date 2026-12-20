"""bible_core - everything the Bible study tools know and do, with no screen
code: no tkinter, no Qt. Each program's screens (the tkinter window today,
a Qt or Android one tomorrow) call these and only draw the results.

    words.py       the word database (WordDB): chapters, searches, the BSB
                   text's links, and the Word Analysis tool's lists and steps
    reader.py      a chapter of the BSB laid out as headings, paragraphs and
                   pieces of English, ready for any screen to draw
    highlights.py  the highlights file, its keys and colors, and the lists
                   the Highlights tool and the Word Analysis tool's filter show
    references.py  Bible references found in text, and their menu actions
    verses.py      the Verse Referencer's work: which translation, and
                   adding the verse text under each reference

Other parts with no screen code, used from here and by every front end:
    verse_referencer/bible_refs.py   finding and reading references
    first_run/checks.py              Setup: download, build, API.Bible key
    toolkit/files.py, settings.py    safe file writes, the settings file
    greek_analysis_tool/build/       building the word database

What a front end gives these modules is small and named in each one: a way
to publish a message to the other tools, to show an error, and the
actions other tools add to menus (actions_for).
"""
