# Greek Analysis Tool

Browse and search every word of the Greek New Testament. Pick a book and chapter to see each word with its transliteration, English, Strong's number, dictionary form and grammar. Search the current chapter or the whole New Testament.

## Run from source

Needs Python 3.9+ with tkinter (the python.org Windows installer includes it).

```
py greek_analysis_tool.py
```

## Getting the word database

The database (`data\nt.sqlite`, 47 MB) isn't stored in git. To get it, start Bible Study (`..\Start Bible Study.bat`). The Setup window opens the first time, or later from **Tools > Setup...**. It downloads a 10 MB zip from the project's GitHub Release and checks it against the checksum in `..\first_run\database.json`.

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

## Layout

| Path | What it is |
|---|---|
| `greek_analysis_tool.py` | The app: database access in `WordDB`, the screen in `GreekView`, and the stand-alone window in `run_gui` |
| `panel.py` | Puts `GreekView` in a tab of the Bible Study program (`..\bible_study.py`) |
| `greek_analysis_tool.spec` | PyInstaller build settings |
| `data/nt.sqlite` | Word database (downloaded by Setup, or built; not in git) |
| `build/build_db.py`, `build/parse_tagnt.py` | Database builder |
| `build/source/` | STEPBible source files (not in git) |
| `build/compare.py`, `build/parse_biblehub.py`, `data/1th_*` | BibleHub vs STEPBible comparison for 1 Thessalonians (the data files aren't in git) |
| `build/greek_analysis_tool_original.py` | The earlier BibleHub-scraping version |

## Data licence

STEPBible data is CC BY 4.0. The attribution must stay with the app. It is shown in the status bar and the About box, and is also in `NOTICE.txt`. STEPBible asks to be credited as "STEP Bible", linked to www.STEPBible.org.
