# Click tests: the main window's movable tabs

Things the automatic tests can't do for you: real mouse drags, and how it
looks on your own screen. Start the program with `py bible_study.py` (or
Start Bible Study.bat). The tabs move like the toolkit demo's movable panels
(toolkit/app.py, DockToolApp).

| # | Do this | You should see |
|---|---------|----------------|
| 1 | Start the program the first time after this change | One row of tabs: Notes, Verse Referencer, Reader, Greek Analysis, on Notes. At the right end of the tab row, two small buttons: two windows (pop out) and an x (close). |
| 2 | Go to **Reader**, and click the two-windows button at the end of the tab row | The Reader moves into a window of its own, titled "Reader: Bible Study", the size it was. The tab row no longer has it. Whatever you had chosen in it is still chosen. |
| 3 | In the Reader's window, click a word, use ◀ Prev and Next ▶, and press Alt+Right | All work as in the tab. The ◀ and ▶ are solid triangles. |
| 4 | Click the Reader window's own two-windows button (top right of the window, under its title) | It goes back into the tab row where it was, between Verse Referencer and Greek Analysis. |
| 5 | Drag the **Notes** tab (hold the mouse button down on it) onto the right-hand part of the tools below the tabs, and let go | While dragging, an outline shows where it will go. Notes ends up to the right of the other tools, with its own title bar; there's a divider to drag between them. |
| 6 | Drag the **Verse Referencer** tab out of the main window, onto the desktop, and let go | It gets a window of its own where you dropped it. |
| 7 | Type something in Notes, then close Notes' part with its x | It asks whether to save the notes first. Cancel: Notes stays. |
| 8 | Close the program with tools beside each other and in windows of their own, then start it again | Everything is where you left it, the windows the size and place they were. |
| 9 | Choose **Tab > Put every tool back in one row of tabs** | One row of tabs again, in the order they opened, and no windows of their own. |
| 10 | Pop out a tool, click into its window and press **Ctrl+W** | That tool closes (not the tab on show in the main window). **Tools > (a tool) > Open as tab** brings it back. |
| 11 | Switch themes (**Theme** menu) with a tool in a window of its own | The window, its buttons and the drag outline follow the theme. |
