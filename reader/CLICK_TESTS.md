# Click tests: the Reader

Run these in `C:\Shared\claude_files\bible_study_tools`. Report back by number, for example `3 pass` or `5 fail: ...`.

The Reader's text and links are in the Greek word database, but only in one built with the Berean Standard Bible's tables. The database you can download doesn't have them yet, so test 1 builds one.

| # | Do this | Expected |
|---|---|---|
| 1 | Download https://bereanbible.com/bsb_tables.tsv (85 MB) into `greek_analysis_tool\build\source\`, next to the three STEPBible files. Start Bible Study, open the **Reader** tab, then choose **Tools > Setup...** and click **Build from source files** | Before the build, the Reader says "This Greek word database has no English text" and how to add it. The build takes up to a minute, then ✓ Installed. Without restarting, the Reader shows Matthew 1, and the **Greek Analysis** tab still shows the chapter it showed before. |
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
