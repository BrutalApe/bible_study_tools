"""
demo.py - a gallery of tkinter features and building blocks, with generic
content you can copy into any program.

Run:  py -m toolkit.demo

IPRing can host it too: File > Add program... and pick this file
(toolkit/demo.py). It's then built into an area of IPRing's window
(hosted_gui below, toolkit/hosting.py). The toolkit is shared by every
program and never reloaded, so after changing this file restart IPRing.

Each tab is one function below (demo_inputs, demo_layout, ...). Under every
example is the line of code that made it. To add a feature, write a new
function that takes (page, status) and add it to PAGES at the bottom.
"""

import random
import sys
import time
import tkinter as tk
from tkinter import ttk

from toolkit.hosting import WindowHost
from toolkit.themes import THEME_NAMES, code_font, current, current_name
from toolkit.blocks import (ask_choices, ask_password, ask_yes_no, ask_yes_no_cancel,
                            button_row, checkbox, copy_to_clipboard, debounce, drag_rows,
                            dropdown, edit_menu_items, every, file_picker, fit_columns,
                            fit_window, folder_tree, get_text, group, heading,
                            highlight_line, human_size, image_view, label, labeled_entry,
                            menu_bar, menu_button, move_selected, number_box, number_value,
                            on_right_click, popup_menu, printable, progress_bar,
                            protect_dropdowns, radio_buttons, run_in_background,
                            scroll_area, set_divider, set_rows, set_text, set_tree,
                            settings_form, share_bar, short_time, show_error, show_info,
                            show_when, side_by_side, size_key, sortable_columns, stacked,
                            status_bar, table, table_row_at, text_area, text_window,
                            tree_view, window_caller, window_state)
from toolkit.commands import console, run_command


def code(parent, text):
    """Show the code for the example above it, in small grey type.
    ("Muted.TLabel" is a style from toolkit/themes.py, so the grey follows
    the color theme.)"""
    ttk.Label(parent, text=text, style="Muted.TLabel", justify="left",
              font=code_font(9)).pack(side="top", anchor="w", pady=(0, 8))


# --------------------------------------------------------------------------
# Tabs
# --------------------------------------------------------------------------

def demo_inputs(page, status):
    heading(page, "Inputs")
    name = labeled_entry(page, "Name:", "Sam")
    code(page, 'name = labeled_entry(parent, "Name:", "Sam")      # name.get()')

    secret = labeled_entry(page, "Password:", show="*")
    code(page, 'secret = labeled_entry(parent, "Password:", show="*")')

    color = dropdown(page, "Color:", ["Red", "Green", "Blue"],
                      on_change=lambda v: status.set(f"Color changed to {v}"))
    code(page, 'color = dropdown(parent, "Color:", ["Red", "Green", "Blue"], '
               'on_change=func)')

    agree = checkbox(page, "Send me updates", True)
    code(page, 'agree = checkbox(parent, "Send me updates", True)   # True / False')

    size = radio_buttons(page, "Size:", ["Small", "Medium", "Large"], "Medium")
    code(page, 'size = radio_buttons(parent, "Size:", ["Small", "Medium", "Large"])')

    path = file_picker(page, "File:")
    code(page, 'path = file_picker(parent, "File:")   # mode="save" or "folder" too')

    def show_values():
        status.set(f"name={name.get()!r}  password={'*' * len(secret.get())}  "
                   f"color={color.get()}  updates={agree.get()}  "
                   f"size={size.get()}  file={path.get()!r}")

    button_row(page, [("Show values", show_values)])
    code(page, 'button_row(parent, [("Show values", show_values)])')


def demo_buttons_messages(page, status):
    heading(page, "Buttons")
    buttons = button_row(page, [
        ("Enable/disable Save", lambda: toggle()),
        ("Save", lambda: status.set("Save clicked")),
    ])
    code(page, 'buttons = button_row(parent, [("Save", save), ...])')

    def toggle():
        save = buttons["Save"]
        if save.instate(["disabled"]):
            save.state(["!disabled"])
        else:
            save.state(["disabled"])
        status.set("Save is now " + ("disabled" if save.instate(["disabled"]) else "enabled"))
    code(page, 'buttons["Save"].state(["disabled"])    # ["!disabled"] to enable')

    heading(page, "Message boxes")
    button_row(page, [
        ("Information", lambda: show_info("The file was saved.")),
        ("Error", lambda: show_error("The file could not be opened.")),
        ("Yes / No", lambda: status.set(
            "You answered " + ("Yes" if ask_yes_no("Delete the file?") else "No"))),
        ("Yes / No / Cancel", lambda: status.set(
            "You answered " + {True: "Yes", False: "No", None: "Cancel"}[
                ask_yes_no_cancel("Save your changes first?")])),
    ])
    code(page, 'show_info("..."), show_error("..."), '
               'if ask_yes_no("Delete the file?"): ...')
    code(page, 'answer = ask_yes_no_cancel("Save your changes first?")\n'
               '# True = Yes, False = No, None = Cancel (stop what you were doing)')

    heading(page, "Labels you can change")
    clock = label(page, "")
    code(page, 'clock = label(parent, "")      # clock.set("new text")')

    def tick():
        if page.winfo_exists():
            clock.set(time.strftime("The time is %H:%M:%S"))
            page.after(1000, tick)
    tick()
    code(page, 'parent.after(1000, tick)       # run tick again in 1 second')


def demo_text_tables(page, status):
    left, right = side_by_side(page)

    heading(left, "Text area")
    notes = text_area(left, height=8, width=30)
    set_text(notes, "Type here.\nThe counter below updates as you type.")
    count = label(left, "")
    code(left, 'notes = text_area(parent)\n# get_text(notes), set_text(notes, "...")')

    def update_count():
        words = len(get_text(notes).split())
        count.set(f"{words} words")
    count_soon = debounce(page, 300, update_count)
    notes.bind("<<Modified>>", lambda e: (notes.edit_modified(False), count_soon()))
    update_count()
    code(left, "count_soon = debounce(parent, 300, update_count)")

    heading(right, "Table")
    rows = [("Apples", 3, "Fruit"), ("Bread", 1, "Bakery"),
            ("Carrots", 6, "Vegetables"), ("Milk", 2, "Dairy"),
            ("Oranges", 4, "Fruit")]
    tbl = table(right, [("Item", 120), ("Qty", 50), ("Aisle", 100)], height=8,
                on_select=lambda row: status.set(f"Selected {row}"),
                on_double_click=lambda row: show_info(f"You double-clicked {row[0]}"))
    set_rows(tbl, rows)
    code(right, 'tbl = table(parent, [("Item", 120), ("Qty", 50)],\n'
                '            on_double_click=func)')

    def sort_by_qty():
        set_rows(tbl, sorted(rows, key=lambda r: r[1]))
        status.set("Sorted by quantity")
    button_row(right, [("Sort by Qty", sort_by_qty),
                       ("Reset", lambda: set_rows(tbl, rows))])
    code(right, "set_rows(tbl, rows)         # replaces every row")


def demo_layout(page, status):
    heading(page, "group(): a titled box")
    box = group(page, "Settings")
    labeled_entry(box, "Server:", "example.com")
    labeled_entry(box, "Port:", "8080", width=8)
    code(page, 'box = group(parent, "Settings")   # then put blocks into box')

    heading(page, "stacked() and side_by_side(): drag the dividers")
    code(page, "top, bottom = stacked(parent)\nleft, right = side_by_side(top)\n"
               "# all the areas shrink together when the window gets small")
    top, bottom = stacked(page, weights=(1, 1))
    left, right = side_by_side(top)
    for frame, name in ((left, "Top left"), (right, "Top right"), (bottom, "Bottom")):
        set_text(text_area(frame, height=3, width=20), f"{name} area")


def demo_background(page, status):
    heading(page, "Background work")
    label(page, "A slow job blocks the window unless it runs in the background. "
                "Try dragging the window while each one runs.", wrap="fit")

    progress = ttk.Progressbar(page, mode="indeterminate", length=300)
    progress.pack(anchor="w", pady=4)
    code(page, 'progress = ttk.Progressbar(parent, mode="indeterminate")')

    def slow_job():                       # background: no widgets in here
        time.sleep(3)
        return "finished"

    def good():
        buttons["Background (3 s)"].state(["disabled"])
        progress.start(10)
        status.set("Working in the background... the window still responds.")

        def done(result):
            progress.stop()
            buttons["Background (3 s)"].state(["!disabled"])
            status.set(f"Background job {result}")
        run_in_background(page, slow_job, done)

    def bad():
        status.set("Blocking for 3 s... the window is frozen.")
        page.update_idletasks()
        time.sleep(3)
        status.set("Blocking job finished.")

    buttons = button_row(page, [("Background (3 s)", good),
                                ("Blocking (3 s)", bad)])
    code(page, "run_in_background(parent, slow_job, done)   # done(result) runs "
               "on the window's thread")


def demo_right_click(page, status):
    left, right = side_by_side(page)

    heading(left, "Right-click the text")
    notes = text_area(left, height=8, width=30)
    set_text(notes, "Select a word, then right-click.\n"
                    "The menu has the usual editing items plus your own.")
    code(left, "on_right_click(notes, show_menu)")

    def upper_selection():
        if notes.tag_ranges("sel"):
            word = notes.get("sel.first", "sel.last")
            notes.replace("sel.first", "sel.last", word.upper())

    def show_text_menu(event):
        popup_menu(event, [
            ("Text menu", None),                      # greyed-out title
            None,                                     # separator
            *edit_menu_items(notes),
            None,
            ("UPPERCASE the selection", upper_selection),
            ("Insert", [("Today's date", lambda: notes.insert("insert", time.strftime("%Y-%m-%d"))),
                        ("A line", lambda: notes.insert("insert", "\n" + "-" * 20 + "\n"))]),
        ])
    on_right_click(notes, show_text_menu)
    code(left, 'popup_menu(event, [("Title", None), None, *edit_menu_items(notes),\n'
               '                   ("Do it", func), ("More", [sub-items])])')

    heading(right, "Right-click a table row")
    rows = [("Apples", 3), ("Bread", 1), ("Carrots", 6)]
    tbl = table(right, [("Item", 140), ("Qty", 60)], height=8)
    set_rows(tbl, rows)
    code(right, "on_right_click(tbl, show_row_menu)")

    # Row colors: (tag name, color in light themes, color in dark themes)
    row_colors = [("Yellow", "#fff59d", "#6b5d00"), ("Green", "#c5e1a5", "#2e5d1f"),
                   ("Blue", "#bbdefb", "#1f4778")]

    def color_for(light, dark):
        return dark if current()["dark"] else light

    def paint_tags():                    # again whenever the theme changes
        for name, light, dark in row_colors:
            tbl.tag_configure(name, background=color_for(light, dark))
    paint_tags()
    tbl.bind("<<ThemeChanged>>", lambda e: paint_tags())

    def show_row_menu(event):
        row = table_row_at(tbl, event)       # selects the row under the mouse
        if row is None:
            return
        status.set(f"Menu for {row[0]}")    # before the menu: it waits until closed
        row_id = tbl.selection()[0]
        colors = [(name, lambda n=name: tbl.item(row_id, tags=(n,)),
                    {"swatch": color_for(light, dark), "swatch_fg": current()["field_fg"]})
                   for name, light, dark in row_colors]
        popup_menu(event, [
            (row[0], None),
            None,
            ("Show details", lambda: show_info(f"{row[0]}: quantity {row[1]}")),
            ("Color", colors + [None, ("No color", lambda: tbl.item(row_id, tags=()))]),
            ("Remove row", lambda: tbl.delete(row_id)),
            ("Reset table", lambda: set_rows(tbl, rows)),
        ])
    on_right_click(tbl, show_row_menu)
    code(right, "row = table_row_at(tbl, event)\n# the row's values, or None")
    code(right, '# color a row with a tag:\n'
                'tbl.item(row_id, tags=("Yellow",))\n'
                'tbl.tag_configure("Yellow",\n'
                '                  background="#fff59d")\n'
                '# a menu item drawn on a color:\n'
                '("Yellow", func,\n'
                ' {"swatch": "#fff59d"})')


# A small Python program for the Commands tab to run: it prints lines
# slowly, a progress counter that rewrites its own line ("\r"), a colored
# word (a terminal color code, which the console removes) and an error line.
SAMPLE_PROGRAM = r"""
import sys, time
for i in range(1, 6):
    print(f"Line {i} of 5", flush=True)
    time.sleep(0.4)
for n in range(0, 101, 20):
    print(f"\rCounting: {n} %", end="", flush=True)
    time.sleep(0.2)
print()
print("\x1b[32mgreen\x1b[0m text loses its color code", flush=True)
print("This line went to stderr", file=sys.stderr, flush=True)
"""


def demo_commands(page, status):
    heading(page, "Run a program and show what it prints")
    label(page, "The window keeps responding while the program runs. Stop ends "
                "the program and anything it started.", wrap="fit")
    out = console(page, height=10, pack=False)
    jobs = []

    def run(commands, what):
        if jobs and jobs[-1].running:
            show_info("Something is already running.")
            return
        buttons["Stop"].state(["!disabled"])
        status.set(f"Running {what}...")

        def done(code):
            buttons["Stop"].state(["disabled"])
            if code == 0:
                out.write("Finished.\n", "ok")
            else:
                out.write("Stopped.\n" if code is None else f"Failed ({code}).\n", "err")
            status.set(f"{what} finished with exit code {code}")
        jobs.append(run_command(page, commands, out.write, on_done=done))

    python = sys.executable
    buttons = button_row(page, [
        ("Run a sample program", lambda: run([python, "-u", "-c", SAMPLE_PROGRAM],
                                             "the sample program")),
        ("Run two in a row", lambda: run(
            [[python, "-c", "print('first')"], [python, "-c", "print('second')"]],
            "two commands")),
        ("Run one that fails", lambda: run(
            [[python, "-c", "import sys; sys.exit('broken')"],
             [python, "-c", "print('never runs')"]], "a failing command")),
        ("Stop", lambda: jobs and jobs[-1].stop()),
        ("Clear", out.clear),
    ])
    buttons["Stop"].state(["disabled"])
    # Closing the demo stops what's running (hosted, the process goes on).
    page.bind("<Destroy>", lambda e: e.widget is page and jobs and jobs[-1].stop(), add="+")
    out.frame.pack(fill="both", expand=True, pady=4)
    code(page, 'out = console(parent)               # out.write(text, "err"), out.clear()\n'
               'job = run_command(parent, ["git", "status"], out.write, on_done=done)\n'
               'job.stop()    # done(code): 0 = worked, None = stopped')


def demo_trees_progress(page, status):
    left, right = side_by_side(page, weights=(3, 2))

    heading(left, "Tree: rows inside rows")
    tree = tree_view(left, [("Size", 80), ("Modified", 140)], first="File", height=9,
                     on_double_click=lambda path: status.set(f"Opened {path}"))
    fit_columns(tree, [None, "1023 KB", "2026-12-31 23:59"])
    files = {"docs": ("", ""), "docs/notes.txt": ("2 KB", "2026-01-04 09:12"),
             "docs/plan.txt": ("5 KB", "2026-02-11 17:40"), "photos": ("", ""),
             "photos/beach.jpg": ("812 KB", "2025-08-02 14:03"),
             "readme.txt": ("1 KB", "2025-12-30 08:00")}
    set_tree(tree, files)
    tree.item("docs", open=True)

    def refresh():
        name = random.choice([p for p in files if files[p][0]])
        files[name] = (f"{random.randint(1, 900)} KB", time.strftime("%Y-%m-%d %H:%M"))
        set_tree(tree, files, changed={name})
        status.set(f"{name} changed; open folders, scroll and selection stay as they were")
    button_row(left, [("Change a file", refresh)])
    code(left, 'tree = tree_view(parent, [("Size", 80)])\n'
               'set_tree(tree, {"docs": ("",), "docs/a.txt": ("2 KB",)},\n'
               '         changed={"docs/a.txt"})   # updates in place\n'
               'fit_columns(tree, [None, "1023 KB"])  # wide enough for this text')

    heading(right, "Progress and numbers")
    done = progress_bar(right, length=220)
    steps = number_box(right, "Steps:", from_=1, to=20, value=5)

    def fill():
        total = number_value(steps, 5)
        done.set(0)

        def step(n=1):
            if page.winfo_exists():
                done.set(100 * n / total)
                if n < total:
                    page.after(300, step, n + 1)
        step()
    button_row(right, [("Fill the bar", fill)])
    code(right, 'done = progress_bar(parent)   # done.set(40)\n'
                'steps = number_box(parent, "Steps:", 1, 20)\n'
                'number_value(steps, 5)   # 5 if the box is empty')

    heading(right, "One button, a few choices")
    menu_button(right, "Copy...", [
        ("Copy a greeting", lambda: (copy_to_clipboard(page, "Hello!"),
                                     status.set("Copied: Hello!"))),
        ("Copy a secret (cleared in 10 s)", lambda: (
            copy_to_clipboard(page, "s3cret", clear_after_ms=10_000),
            status.set("Copied; it leaves the clipboard in 10 s")))])
    code(right, 'menu_button(parent, "Copy...", [("A", a), ("B", b)])\n'
                'copy_to_clipboard(w, text, clear_after_ms=10_000)')

    heading(right, "Show and hide")
    more = checkbox(right, "Show more settings")
    extra = group(right, "More settings")
    labeled_entry(extra, "Retries:", "3", width=6)
    show_when(extra, more)
    message = label(right, "", style="Error.TLabel", hide_when_empty=True)
    button_row(right, [("Show an error", lambda: message.set("Something went wrong")),
                       ("Clear it", lambda: message.set(""))])
    code(right, 'show_when(box, more)       # box only while "more" is ticked\n'
                'label(parent, "", style="Error.TLabel",\n'
                '      hide_when_empty=True)  # takes no room when empty')


def demo_scroll_size(page, status):
    left, right = side_by_side(page)

    heading(left, "Scrolling area")
    code(left, "inside = scroll_area(parent)   # put blocks into inside")
    inside = scroll_area(left)
    for n in range(1, 31):
        checkbox(inside, f"Option {n}", n % 3 == 0)
    set_divider([left, right], 260)
    code(left, "set_divider([left, right], 260)   # move the divider")

    heading(right, "Text that wraps to fit")
    label(right, "This sentence wraps to whatever width the area has. Drag the "
                 "divider or resize the window and it reflows; a fixed wrap=300 "
                 "would cut it off or leave a gap.", wrap="fit")
    code(right, 'label(parent, "long text...", wrap="fit")')

    heading(right, "Long lines scroll sideways")
    log = text_area(right, height=4, wrap="none", width=30)
    set_text(log, "short line\n" + "a long line " * 20 + "\nanother short one")
    code(right, 'text_area(parent, wrap="none")   # scroll bar only when needed')

    heading(right, "Odd characters made visible")
    raw = "Name:\x1b[8m hidden\x1b[0m\x07 done"     # as if read from a file
    labeled_entry(right, "Shown as:", printable(raw), readonly=True, width=34)
    code(right, "printable(text_from_a_file)   # control characters become \\xNN\n"
                'labeled_entry(parent, "Shown as:", text, readonly=True)')

    def ask():
        answer = ask_password("Type anything (it's thrown away):", parent=page)
        status.set("Cancelled" if answer is None else f"Got {len(answer)} characters")
    button_row(right, [("Ask for a password", ask)])
    code(right, 'password = ask_password("Server password:")\n# None = cancelled')


def demo_panels_windows(page, status):
    """Movable panels (toolkit/dock.py) open in a window of their own:
    they take over a whole window. The rest of this page: remembering a
    window, and tick boxes in menus."""
    heading(page, "Movable panels")
    label(page, "Panels you drag by their title onto another panel's edge or middle, along "
                "the window's edge or out of it, float in their own window, close, and get "
                "back from a Windows menu, like Qt's dock windows. The example opens in its "
                "own window, and each panel shows the code that made it.", wrap="fit")
    examples = []
    saved = {}             # what the example saves (a real program: its settings file)

    def open_example():
        from toolkit.dock_demo import DockDemo
        examples[:] = [e for e in examples if e.window.winfo_exists()]
        # Its window belongs to the program's main window (".": the
        # demo's own, or IPRing's when hosted), not to a floating panel.
        demo = DockDemo(page.nametowidget("."), saved)
        demo.window.bind("<Destroy>", lambda e: e.widget is demo.window and saved.update(demo.saved), add="+")
        examples.append(demo)
        theme_followers(page).append(demo.on_theme)
        status.set("Drag a panel's title; the Windows menu brings closed ones back")
    button_row(page, [("Open the movable-panels example", open_example)])
    code(page, "py -m toolkit.dock_demo                       # the same, on its own\n"
               "dock = DockManager(root, host, DEFAULT_LAYOUT, on_change=save)\n"
               'p = dock.add_panel("notes", "Notes")          # build into p.body\n'
               'dock.restore(settings.get("layout"))          # as it was, or the default')

    heading(page, "A window that opens where it was")
    shown = label(page, "", style="Muted.TLabel", wrap="fit", hide_when_empty=True)

    def show_state():
        state = window_state(page.winfo_toplevel())
        shown.set(f"window_state(root) = {state}")
        status.set("Resize or maximize the window, then press it again")
    button_row(page, [("What would be saved now?", show_state)])
    code(page, 'settings["window"] = window_state(root, settings.get("window"))   # on closing\n'
               'restore_window(root, settings.get("window"))   # at the start: fitted to the screen,\n'
               "                                               # maximized again if it was")

    heading(page, "Tick boxes in menus")
    ticked = tk.BooleanVar(value=True)

    def flip():
        status.set(f"Show the toolbar: {ticked.get()}")
    menu_button(page, "View", [("Show the toolbar", flip, {"check": ticked})])
    code(page, 'menu_button(parent, "View", [("Show the toolbar", flip, {"check": var})])\n'
               "# ticked while var (a BooleanVar) is True; Tk flips it before calling flip")


def demo_lists_files(page, status):
    import os
    from toolkit.commands import open_path, open_terminal, running_elevated
    here = os.path.dirname(os.path.abspath(__file__))
    left, right = side_by_side(page, weights=(3, 2))

    heading(left, "Sort, put in order, drag")
    files = table(left, [("Name", 150), ("Size", 70), ("Modified", 100)], height=7)
    fit_columns(files, [None, "999.9 KB", "2026-12-31"])
    entries = sorted(os.scandir(here), key=lambda e: e.name)
    set_rows(files, [(e.name, human_size(e.stat().st_size), short_time(e.stat().st_mtime))
                     for e in entries if e.is_file()])
    sortable_columns(files, {1: size_key})
    files.configure(selectmode="extended")
    button_row(left, [("Move up", lambda: move_selected(files, -1)),
                      ("Move down", lambda: move_selected(files, 1))])
    code(left, 'sortable_columns(tbl, {1: size_key})    # click a heading; again to reverse\n'
               'move_selected(tbl, -1)                  # the selected rows, one up\n'
               'human_size(2048), short_time(mtime)     # "2.0 KB", "12-05 13:00"')

    label(left, "Drag rows (Ctrl+click for several) onto this list:")
    picked = table(left, [("Picked", 200)], height=4)

    def dropped(rows, target, _x, _y):
        if target is picked:
            for row in rows:
                picked.insert("", "end", values=[files.item(row, "values")[0]])
            status.set(f"Dropped {len(rows)} row(s) on the list")
        else:
            status.set("Drop them on the Picked list")
    drag_rows(files, dropped)
    code(left, "drag_rows(tbl, on_drop)   # on_drop(rows, target_widget, x_root, y_root)")

    heading(right, "Folders, read as you open them")
    folder_tree(right, os.path.dirname(here), height=6,
                on_select=lambda path: status.set(f"Folder: {path}"))
    code(right, "folder_tree(parent, Path.home(), on_select=func)   # func(path)")

    heading(right, "Other programs")

    def open_folder():
        try:
            open_path(here)
            status.set(f"Opened {here}")
        except OSError as e:
            show_error(f"Couldn't open the folder: {e}")

    def terminal():
        shell = ["cmd.exe"] if sys.platform == "win32" else [os.environ.get("SHELL", "/bin/sh")]
        try:
            where = open_terminal(shell, title="Demo", cwd=here)
        except OSError as e:
            where, message = None, f"Couldn't start the terminal: {e}"
        else:
            message = "No terminal program found (see TERMINALS in commands.py)"
        if where:
            status.set(f"Opened a shell in {where}")
        else:
            show_error(message)
    button_row(right, [("Open this folder", open_folder), ("Open a terminal", terminal)])
    label(right, f"running_elevated() = {running_elevated()}")
    code(right, 'open_path(folder_or_file_or_url)        # the system\'s own program\n'
                'open_terminal(["ssh", "pi@board"])      # for programs that ask questions\n'
                'if running_elevated(): sys.exit("Start me as your normal account")')


def demo_live_dialogs(page, status):
    import logging
    import os
    import tempfile
    import threading
    from tkinter import filedialog
    from toolkit.commands import console, log_to_console
    from toolkit.files import FileTail
    left, right = side_by_side(page)

    heading(left, "Repeating, only while it's on screen")
    ticks = label(left, "Not started")
    bar = share_bar(left, [("mine", "this program", "accent"),
                           ("guess", "estimate", ("accent", "bg", 0.55)),
                           ("others", "other programs", "border")])
    count = [0]

    def tick():
        count[0] += 1
        ticks.set(f"Ticks: {count[0]} (none while this tab is hidden)")
        mine, guess = random.uniform(1, 4), random.uniform(0, 3)
        bar.set({"mine": mine, "guess": guess, "others": random.uniform(2, 6)}, total=16)
    refresh = every(left, 1000, tick, start=False)
    auto = checkbox(left, "Auto-refresh", on_change=lambda on: refresh.start() if on
                    else refresh.stop())
    seconds = number_box(left, "Every (s):", from_=1, to=60, value=1,
                         on_change=lambda _v: setattr(refresh, "ms",
                                                      1000 * number_value(seconds, 1)))
    auto.set(True)
    refresh.start()
    code(left, 'refresh = every(parent, 1000, tick)     # .stop(), .start(), .ms = 5000\n'
               'bar = share_bar(parent, [("mine", "this program", "accent"), ...])\n'
               'bar.set({"mine": 2.1, "others": 5.3}, total=16)')

    heading(left, "A picture that fits its space")
    view = image_view(left, width=240, height=120, pack=False)
    view.frame.pack(anchor="w", pady=4)          # its own size here; panels let it fill
    picture = tk.PhotoImage(master=page, width=480, height=240)
    for i, color in enumerate(("#2f6db5", "#2e7d32", "#e0a84a", "#b3261e")):
        picture.put(color, to=(i * 120, 0, i * 120 + 120, 240))
    view.show(picture)
    code(left, 'view = image_view(parent, 240, 120)\n'
               'view.show("screenshot.png")   # shrunk to fit (never enlarged)')

    heading(right, "Questions")
    caller = window_caller(page)

    def choose():
        got = ask_choices(page, "Which should be installed?",
                          [("git", "Git"), ("vim", "Vim"), ("curl", "curl")], ticked=["git"])
        status.set("Cancelled" if got is None else f"Picked: {', '.join(got) or 'nothing'}")

    def from_thread():
        def work():                      # a background thread: no widgets here...
            time.sleep(0.5)
            yes = caller.call(ask_yes_no, "Asked from a background thread. Go on?")
            caller.call(status.set, f"The thread got the answer: {'Yes' if yes else 'No'}")
        threading.Thread(target=work, daemon=True).start()
        status.set("A background thread will ask in a moment")
    button_row(right, [("Choose some...", choose), ("Ask from a thread", from_thread),
                       ("Show in a window", lambda: text_window(
                           page, "Some text", "Line one\nLine two\n" + "a long line " * 20))])
    code(right, 'ask_choices(parent, "Install:", [("git", "Git"), ...])  # keys, or None\n'
                'caller = window_caller(parent)   # then, in a thread:\n'
                'caller.call(ask_yes_no, "Go on?")  # waits for the answer\n'
                'text_window(parent, "Title", text)')

    heading(right, "The line being run")
    script = text_area(right, height=4, width=30)
    set_text(script, "connect\nsend 0x01\nread status\ndisconnect")
    line = [0]

    def next_line():
        line[0] = line[0] % 4 + 1
        highlight_line(script, line[0])
    button_row(right, [("Next line", next_line), ("No line", lambda: highlight_line(script, None))])
    code(right, "highlight_line(text, 3)   # None takes the mark away")

    heading(right, "A form made from data")
    form = settings_form(right, {"name": "board-1", "retries": 3, "timeout_s": 2.5,
                                 "verbose": False, "ports": [8080, 8081]},
                         notes={"retries": "How often to try again."})

    def read_form():
        try:
            status.set(f"form.values() = {form.values()}")
        except ValueError as e:
            show_error(str(e))
    button_row(right, [("Read the form", read_form)])
    code(right, 'form = settings_form(parent, {"retries": 3, "verbose": False})\n'
                "form.values()   # the same types back; ValueError if mistyped")

    heading(right, "Following a log file, and logging")
    out = console(right, height=5, timestamps=True)
    handle, log_path = tempfile.mkstemp(prefix="demo-", suffix=".log")
    os.close(handle)
    page.bind("<Destroy>", lambda e: e.widget is page and os.path.exists(log_path)
              and os.remove(log_path), add="+")
    tail = FileTail(log_path)
    every(out.frame, 500, lambda: out.write(tail.read_new()))
    log_to_console(out, logging.getLogger("demo"))

    def append():
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(f"another line written to {os.path.basename(log_path)}\n")

    def save():
        path = filedialog.asksaveasfilename(parent=page, defaultextension=".txt")
        if path:
            out.save(path)
            status.set(f"Saved {path}")
    button_row(right, [("Write to the file", append),
                       ("Log a warning", lambda: logging.getLogger("demo").warning("careful")),
                       ("Save...", save)])
    code(right, 'out = console(parent, timestamps=True)    # out.save("log.txt")\n'
                'tail = FileTail("job.log"); every(out.frame, 500, lambda: out.write(tail.read_new()))\n'
                'log_to_console(out, logging.getLogger("serial"))')


# Tabs shown in the demo, in order: (tab title, function).
PAGES = [
    ("Inputs", demo_inputs),
    ("Buttons & messages", demo_buttons_messages),
    ("Text & tables", demo_text_tables),
    ("Layout", demo_layout),
    ("Right-click menus", demo_right_click),
    ("Background work", demo_background),
    ("Commands & output", demo_commands),
    ("Trees & progress", demo_trees_progress),
    ("Scrolling & sizing", demo_scroll_size),
    ("Panels & windows", demo_panels_windows),
    ("Lists & files", demo_lists_files),
    ("Live views & dialogs", demo_live_dialogs),
]


def theme_followers(widget):
    """The demo's list of functions that get the new palette after every
    theme change: windows that color something themselves (the
    movable-panels example) add theirs. Kept on the demo's area."""
    w = widget
    while w is not None:
        if hasattr(w, "theme_followers"):
            return w.theme_followers
        w = w.master
    raise LookupError("not inside the demo")


class DemoGui:
    """The demo, built into the area its host gives it: a window of its
    own (WindowHost), or an area of IPRing's window (hosted_gui)."""

    title = "tkinter building blocks demo"

    def __init__(self, host):
        self.host = host
        host.attach(self)
        host.set_title(self.title)
        host.initial_theme("Light")          # its own window starts Light; a shared one keeps its theme
        area = self.area = host.area
        protect_dropdowns(area)
        self.theme = tk.StringVar(master=area, value=current_name())
        self.theme_followers = area.theme_followers = []

        # The menu bar goes first so it sits at the very top.
        menu_bar(area, [
            ("File", [("Say hello", lambda: show_info("Hello!")), None,
                      ("Exit", host.request_close, {"shortcut": "Alt+F4"})]),
            ("Theme", [(name, lambda n=name: self.pick_theme(n), {"choice": (self.theme, name)})
                       for name in THEME_NAMES]),
            ("Help", [("About", lambda: show_info(self.title))]),
        ])

        self.status = status = status_bar(area, "Each tab shows a group of features.")
        top = ttk.Frame(area, padding=(10, 6, 10, 0))
        top.pack(fill="x")
        code(top, 'menu_bar(root, [("File", [("Exit", root.destroy)]), ("Help", [...])])\n'
                  '# the bar above: menus that follow the color theme')
        dropdown_var = dropdown(top, "Theme:", THEME_NAMES, value=self.theme.get(),
                                on_change=self.pick_theme)
        self.theme.trace_add("write", lambda *a: dropdown_var.set(self.theme.get()))
        code(top, 'apply_theme(root, "Dark")   # every window and widget changes; '
                  'see toolkit/themes.py')
        self.notebook = notebook = ttk.Notebook(area)
        notebook.pack(fill="both", expand=True)
        for title, build in PAGES:
            tab = ttk.Frame(notebook)
            notebook.add(tab, text=title)
            # A scroll area, so a tall page scrolls instead of being squeezed
            # when the window is short.
            page = scroll_area(tab, pack=False)
            page.master.master.pack(fill="both", expand=True, padx=10, pady=10)
            build(page, status)
        area.update_idletasks()
        # As wide as the widest page needs (nothing cut off), but short is fine.
        width = area.winfo_reqwidth()
        host.default_size(max(1100, width), 720)
        host.set_min_size(width, 480)

    def pick_theme(self, name):
        """The Theme menu or dropdown: the host switches it (in IPRing, the
        whole window), then calls on_theme."""
        self.host.set_theme(name)

    def on_theme(self, colors):
        if self.theme.get() != current_name():
            self.theme.set(current_name())
        for follow in list(self.theme_followers):
            try:
                follow(colors)
            except tk.TclError:          # its window was closed
                self.theme_followers.remove(follow)

    def close(self):
        """Nothing to ask or save: timers stop with their widgets, and a
        running command is stopped as its page goes."""
        self.host.closed()


def hosted_gui(host):
    """For a program that hosts others (IPRing): the demo in the area host
    gives it."""
    return DemoGui(host)


def make_demo(root=None):
    """Build the demo in a window of its own and return (root, notebook,
    status). Tests use this to drive the demo (giving their own window);
    main() shows it."""
    gui = DemoGui(WindowHost(root))
    return gui.host.window, gui.notebook, gui.status


def main():
    root, _notebook, _status = make_demo()
    root.mainloop()


if __name__ == "__main__":
    main()
