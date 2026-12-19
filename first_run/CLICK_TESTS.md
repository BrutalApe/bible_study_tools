# Click tests: launcher and Setup window

Run these in `C:\Shared\claude_files\bible_study_tools`, which has no Greek database yet, so it really is a first run. Report back by number, for example `3 pass` or `5 fail: ...`.

To run tests 1 to 4 again as a first run, close Bible Study and delete `%APPDATA%\bible_study\settings.json` (your settings live there now; an old `settings.json` next to the program is only read the first time, so delete that too) and `greek_analysis_tool\data\nt.sqlite` first. You can rebuild the database with test 4.

| # | Do this | Expected |
|---|---|---|
| 1 | Double-click **Start Bible Study.bat** in File Explorer | A black window flashes briefly and closes. Bible Study opens with the **Setup** window on top: a welcome line, then three sections. The database shows ✗ Not installed, the key shows its status, and the folder shows ✓. |
| 2 | With Setup open, use the main window: switch tabs, resize it, maximize it, minimize it and bring it back. Also resize Setup | The main window works normally, and Setup stays in front of it (minimizing the main window hides Setup too, and both come back together). Setup can be made bigger but not smaller than its contents. The **Greek Analysis** tab says the database isn't installed and has a **Set up the database...** button, which brings Setup to the front. |
| 3 | Click **Download** | Until you've uploaded the Release, this shows an error saying the server answered HTTP 404, and Setup still works. (After the Release exists: a progress bar fills, "Downloading... x of 10.4 MB", then ✓ Installed.) |
| 4 | Click **Build from source files** (shown because your copy still has the STEPBible files; a fresh clone shows only **Download**) | The bar moves for a few seconds (up to a minute if `bsb_tables.tsv` is there too: see `..\reader\CLICK_TESTS.md`), then ✓ Installed (142,095 words). Both database buttons turn grey, and the Greek tab turns into the full tool without restarting. |
| 5 | Paste a wrong key (e.g. `abc`) and click **Test key** | A ✗ line explains that API.Bible refused it (HTTP 403 for a made-up key; 401 is possible too). This uses one API.Bible request. |
| 6 | Paste your real key, click **Test key**, then **Save key** | Test: "The key works: API.Bible has ... NASB 1995 ... on your plan". Save: the box empties, and the status shows dots plus only the last 4 characters. On **Verse Referencer**, NASB95 now works without restarting, and the note under Translation no longer asks for a key. |
| 7 | Click **https://api.bible** | Your web browser opens the API.Bible site. |
| 8 | Click **Done**, then close Bible Study and start it again with the .bat | Setup doesn't open by itself any more. **Tools > Setup...** (above Exit) opens it, still showing ✓ for the database and your saved key. |
| 9 | Choose **Theme > Dark**, then **Tools > Setup...** | Everything is readable, including the ✗ lines (amber) and the underlined link. |
| 10 | Under "The key is saved..." in Setup, read the two commands. Open a new PowerShell window from the Start menu and run `$env:APIBIBLE_KEY`, then a new Command Prompt and run `echo %APIBIBLE_KEY%` | Setup shows `$env:APIBIBLE_KEY` (PowerShell) and `echo %APIBIBLE_KEY%` (Command Prompt) in a typewriter font. Both commands print your key: it was saved for new programs too. (A window that was already open before saving won't see it.) |
| 11 | Optional: in Setup click **Remove key** and confirm, then save it again | The status switches to ✗ Not set and back, and so does the note under Translation on **Verse Referencer** (with NASB95 picked). |
| 12 | Move Bible Study and make it smaller, choose **Theme > Dark**, then close it and start it again. Then maximize it, close it and start it again | It opens where you left it, the same size, still Dark. The second time it opens maximized. |
