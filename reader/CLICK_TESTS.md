# Click tests: the Reader

Run these in `C:\Shared\claude_files\bible_study_tools`. Report back by number, for example `3 pass` or `5 fail: ...`.

The Reader's text and links are in the word database, but only in one built with the Berean Standard Bible's tables. Test 1 builds one; it needs the eight STEPBible files too (see `greek_analysis_tool\README.md`, "Rebuild the database").

| # | Do this | Expected |
|---|---|---|
| 1 | Download https://bereanbible.com/bsb_tables.tsv (85 MB) into `greek_analysis_tool\build\source\`, next to the eight STEPBible files. Start Bible Study, open the **Reader** tab, then choose **Tools > Setup...** and click **Build from source files** | Before the build, the Reader says "This word database has no English text" and how to add it (or, with the older database, "The word database needs updating"). The build takes a minute or two, then ✓ Installed. Without restarting, the Reader shows Genesis 1, and the **Greek Analysis** tab still shows the chapter it showed before. |
| 2 | On the Reader, pick **John** and chapter **3** | "John 3" at the top, then the heading "Jesus and Nicodemus" in bold, then the text in paragraphs. Verse numbers are small and raised. Some words are in italics (e.g. *His* in verse 16): the translators supplied them. |
| 3 | Move the mouse slowly over verse 16 | Each word or phrase under the mouse is underlined and the pointer is a hand. "shall not perish" and "one and only" underline as one piece each. Between words and over verse numbers, nothing is underlined. |
| 4 | Click **shall not perish** | It turns the selection color. Below the text: "“shall not perish” (John 3:16) translates these 2 Greek words." and a table with μὴ and ἀπόληται, each with its transliteration, literal English, Strong's number, gloss, dictionary form and grammar. |
| 5 | Click **God** in John 3:16, then **so** | God lists θεὸς, and so lists οὕτως: the BSB puts the words in a different order from the Greek. |
| 6 | Double-click **shall not perish** | The **Greek Analysis** tab opens at John 3 with the μὴ and ἀπόληται rows selected and in view. |
| 7 | Choose **Tab > Move tab to its own window** with the Reader showing, and place it beside the main window. In **Greek Analysis**, click the row for ἠγάπησεν (3:16), then press the down arrow a few times | Each time, the English for the selected Greek word is marked in a lighter selection color in the Reader: "loved", then the next words. Rows with no English of their own (often ὁ, "the") mark nothing. |
| 8 | In **Greek Analysis**, right-click the ἠγάπησεν row | The menu starts with **Show its English in the Reader**. Clicking it brings the Reader forward with "loved" chosen and its Greek listed. |
| 9 | Right-click **loved** in the Reader | The menu has **Open “loved” in the Greek tool**, then John 3:16's own actions: **Add to notes**, **Open in Greek tool**, **Highlight verse**... |
| 10 | Click a word in the Reader, then press the **Right** and **Left** arrow keys, then **Enter**. Then press **Alt+Right** and **Alt+Left** | The arrows move the choice one piece at a time, and the table below follows. Enter opens the chosen piece's Greek in the Greek tool. Alt+Right and Alt+Left go to the next and previous chapter. |
| 11 | In **Notes**, type `Rom 8:28`, right-click it and choose **Open in Reader** | The Reader opens Romans 8 with verse 28 marked, scrolled as near the top as the end of the chapter allows. |
| 12 | Drag across a few lines of the Reader's text, press **Ctrl+C**, and paste into Notes | The text is copied as it reads, with verse numbers, and without the [ ] marks. |
| 13 | Choose **Theme > Dark**, then **High contrast dark** and **High contrast light**, and repeat test 4 and 7 in each | The text, the chosen piece and the marked words are readable in every theme. |
| 14 | Make the window as small as it goes, on the Reader | Nothing is cut off. The text gets shorter first; the table below it still shows at least two rows. |

## The Old Testament (the Qt version: `Start Bible Study (Qt).bat`)

The tkinter version shows the Old Testament too, but on Linux it draws Hebrew letters in the wrong order (it says so under the table). Run these in the Qt version.

| # | Do this | Expected |
|---|---|---|
| 15 | On the Reader, pick **Psalms** and chapter **23**, and click **is my shepherd** | The psalm is set as poetry; "A Psalm of David." starts verse 1. Below: "“is my shepherd” (Psalms 23:1) translates this Hebrew word.", and a table whose second column is headed **Hebrew**: רֹעִי, set to the right and larger than the rest, with its vowel points, H7462, "to pasture", רָעָה. |
| 16 | Double-click **is my shepherd** | The **Word Analysis** tab opens at Psalms 23 with that row selected. Its word column is headed **Hebrew**; the tick box says "Include words not in the Leningrad Codex (from the Septuagint)"; the search choices say **Whole Old Testament** and **Hebrew**. The words read right to left, each letter in its place. Psalm 23's title words are listed as 23:0. |
| 17 | In **Word Analysis**, choose **Hebrew** in the "in" list and type `רעי` (no vowels). Then choose **Strong's number**, type `H7462` and choose **Whole Old Testament** | First the רֹעִי row of 23:1, found without its vowels. Then every place the word is used, in any form, from Genesis on; the status line says "... matches in the Old Testament". `7462` without the H finds the same, plus any Greek G7462 (there is none). |
| 18 | Right-click a row, choose **Highlight this word everywhere, any form**, a color; then open **Highlights** | The rows turn that color, and the Highlights list says "Whole OT (H7462)". Highlights saved before this version (Greek ones) are still there and still color their words. |
| 19 | Pick **Malachi 4** in Word Analysis and press **Next ▶** | Matthew 1, with the word column headed **Greek** and the Nestle-Aland wording back. |
| 20 | On a phone (or the window 411 px wide), repeat 15 and 16 | Nothing needs scrolling sideways; the Hebrew column shows in full. |
