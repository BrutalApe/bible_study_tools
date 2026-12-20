# Greek Analysis Tool

Browse and search every word of the Greek New Testament. Pick a book and chapter to see each word with its transliteration, English, Strong's number, dictionary form and grammar. Search the current chapter or the whole New Testament.

## Run from source

Needs Python 3.9+ with tkinter (the python.org Windows installer includes it).

```
py greek_analysis_tool.py
```

## Getting the word database

The database (`data\nt.sqlite`, 47 MB, or 55 MB with the Berean Standard Bible tables described below) isn't stored in git. To get it, start Bible Study (`..\Start Bible Study.bat`). The Setup window opens the first time, or later from **Tools > Setup...**. It downloads a 10 MB zip from the project's GitHub Release and checks it against the checksum in `..\first_run\database.json`.

The STEPBible source files it's built from aren't in git either. To rebuild the database yourself, see "Rebuild the database" below. To publish a new database for downloading, run `py ..\first_run\make_release_zip.py`, commit the updated `database.json`, and attach `dist\nt.sqlite.zip` to a new GitHub Release.

## Build the Windows .exe

```
build_windows.bat
```

This builds `data\nt.sqlite` if it is missing, installs PyInstaller, and writes `dist\Greek Analysis Tool.exe`. The database is bundled inside the .exe, so that one file is all you need to share.

## Rebuild the database

```
py build\build_db.py
```

This reads the STEPBible files in `build\source\` and writes `data\nt.sqlite` (a few seconds). Those files aren't in git, so first download them from https://github.com/STEPBible/STEPBible-Data (folders "Translators Amalgamated OT+NT" and "Morphology codes") and save them in `build\source\` as `TAGNT_Mat-Jhn.txt`, `TAGNT_Act-Rev.txt` and `TEGMC.txt`. With those files in place, the Setup window also offers **Build from source files**.

### English-to-Greek word links (optional)

Also save the Berean Standard Bible's translation tables, https://bereanbible.com/bsb_tables.tsv (85 MB, public domain), in `build\source\` as `bsb_tables.tsv`. The build then adds the BSB New Testament, with every piece of its English linked to the Greek words it translates (about 15 seconds in all). It prints how many Greek words it linked: 99.9% of them; the few left over are where the BSB's Greek text differs from STEPBible's. Bible Study's **Reader** tab shows the text and its links: click a word to see its Greek, double-click to open it in the Greek tool (`..\reader\`).

The tables have one row per Greek word, with its BSB English and that English's place in the BSB. `build\parse_bsb.py` puts the English back in order, links each word to the STEPBible word with the same spelling (or else the same Strong's number), and adds three tables:

| Table | What it holds |
|---|---|
| `bsb_words` | The BSB text in pieces, one per Greek word it translates, in English order: `before` + `text` + `after`, with a space between pieces except after a dash (the BSB closes up its dashes: "heaven—the Son"). `text` keeps the BSB's `[supplied]` and `{implied}` marks. Section headings and paragraph starts are on the piece they come before. Verse numbers are the BSB's own. |
| `bsb_links` | Which `words` row(s) each piece translates. `merged` is 1 for a Greek word whose meaning is folded into a neighbour's English (μὴ in "shall not perish"). Untranslated words (often "the") have no link. |
| `bsb_usage` | How often the BSB translates each Strong's number with each English word: the starting point for linking other translations' words. |

To check the matching without building: `py build\parse_bsb.py`.

## Layout

| Path | What it is |
|---|---|
| `..\bible_core\words.py` | The database (`WordDB`), searches and chapter steps, with no screen code: shared by this tool and the Qt version (`..\qt_app\tools\greek.py`) |
| `greek_analysis_tool.py` | The tkinter screen in `GreekView`, and the stand-alone window in `run_gui` |
| `panel.py` | Puts `GreekView` in a tab of the Bible Study program (`..\bible_study.py`) |
| `greek_analysis_tool.spec` | PyInstaller build settings |
| `data/nt.sqlite` | Word database (downloaded by Setup, or built; not in git) |
| `build/build_db.py`, `build/parse_tagnt.py` | Database builder |
| `build/parse_bsb.py` | Adds the BSB text and its English-to-Greek links to the database |
| `build/source/` | STEPBible source files, and `bsb_tables.tsv` if you have it (not in git) |
| `build/compare.py`, `build/parse_biblehub.py`, `data/1th_*` | BibleHub vs STEPBible comparison for 1 Thessalonians (the data files aren't in git) |
| `build/greek_analysis_tool_original.py` | The earlier BibleHub-scraping version |

## Data licence

STEPBible data is CC BY 4.0. The attribution must stay with the app. It is shown in the status bar and the About box, and is also in `NOTICE.txt`. STEPBible asks to be credited as "STEP Bible", linked to www.STEPBible.org.

The Berean Standard Bible and its translation tables are public domain (dedicated April 30, 2023; https://berean.bible/terms.htm). No credit is required, but the About box and `NOTICE.txt` name it.
