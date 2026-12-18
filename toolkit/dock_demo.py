"""
dock_demo.py - movable panels (toolkit/dock.py) in a window of their own,
each showing the code that made it.

Run:  py -m toolkit.dock_demo        (or the demo's "Movable panels" tab)

Drag a panel by its title (or its tab) onto another panel's edge or middle,
along the window's edge, or out of the window; use its two-windows button
to float or dock it and its x to close it; the Windows menu ticks the open
panels and brings closed ones back. The "Layout as data" panel shows what
dock.state() would save, after every change.
"""

import json
import tkinter as tk
from tkinter import ttk

from toolkit import themes
from toolkit.blocks import (get_text, heading, label, menu_bar, restore_window,
                            set_rows, set_text, table, text_area, window_state)
from toolkit.dock import DockManager, group, panels_in, split

# The arrangement the window starts with, and Reset layout brings back:
# the guide on the left; on the right, the list and the layout stacked as
# tabs above the log. Weights: who gets extra room when the window grows.
DEFAULT_LAYOUT = split("h",
                       group("guide"),
                       split("v", group("list", "layout"), group("log"), weights=[2, 1]),
                       weights=[1, 2])


def code(parent, text):
    """The code for what's above it, in small grey type (as in demo.py)."""
    ttk.Label(parent, text=text, style="Muted.TLabel", justify="left",
              font=themes.code_font(9)).pack(side="top", anchor="w", pady=(0, 8))


class DockDemo:
    """The example window. Keeps its layout in self.saved (a real program
    keeps it in its settings file: see ToolApp.save_settings)."""

    def __init__(self, master=None, saved=None):
        self.window = tk.Toplevel(master) if master is not None else tk.Tk()
        self.window.title("Movable panels")
        if master is None:
            themes.apply_theme(self.window, themes.DEFAULT_THEME)
        self.window.geometry("1000x640")
        self.saved = dict(saved or {})
        restore_window(self.window, self.saved.get("window"))

        # The menu bar first, so it's at the very top; its Windows menu is
        # filled once the panels exist.
        self.menu_holder = ttk.Frame(self.window)
        self.menu_holder.pack(fill="x")
        host = ttk.Frame(self.window)            # what the panels fill
        host.pack(fill="both", expand=True)
        self.dock = DockManager(
            self.window, host, DEFAULT_LAYOUT, title_font=themes.ui_font(10, bold=True),
            on_change=self.layout_changed, window_title="Movable panels",
            empty_text="Every panel is closed or in a window of its own.\n"
                       "Open them from the Windows menu above.")

        self._guide(self.dock.add_panel("guide", "How it works", rigid=True))
        self._list(self.dock.add_panel("list", "A list"))
        self._layout(self.dock.add_panel("layout", "Layout as data"))
        self._log(self.dock.add_panel("log", "Changes", own_header=True))

        windows = [(self.dock.panels[name].title, lambda n=name: self.toggle(n),
                    {"check": self.dock.open_vars[name]})
                   for name in panels_in(DEFAULT_LAYOUT)]
        menu_bar(self.menu_holder, [("Windows", windows + [None, ("Reset layout", self.dock.reset)])])

        self.dock.restore(self.saved.get("layout"))   # as it was, or the default
        self.show_layout()
        set_text(self.log, "Move, float or close a panel: every change is listed here.")
        self.on_theme(themes.current())
        self.window.protocol("WM_DELETE_WINDOW", self.close)

    # ---- the panels' contents ------------------------------------------

    def _guide(self, p):
        body = ttk.Frame(p.body, padding=8)
        body.pack(fill="both", expand=True)
        heading(body, "Moving panels")
        label(body, "Drag a panel's title (or its tab) and drop it:\n"
                    "  - on another panel's edge: beside it\n"
                    "  - on its middle: stacked, as tabs\n"
                    "  - along this window's edge: beside everything\n"
                    "  - outside the window, or with Ctrl held: in a window of its own\n"
                    "The two-windows button floats a panel or docks it back; x closes it. "
                    "The Windows menu brings closed panels back.", wrap="fit")
        code(body, "dock = DockManager(window, host, DEFAULT_LAYOUT,\n"
                   "                   on_change=save_layout)\n"
                   'p = dock.add_panel("guide", "How it works", rigid=True)\n'
                   "# build the panel's contents in p.body\n"
                   'dock.restore(settings.get("layout"))   # or the default')
        code(body, 'DEFAULT_LAYOUT = split("h", group("guide"),\n'
                   '    split("v", group("list", "layout"), group("log"),\n'
                   "          weights=[2, 1]),\n"
                   "    weights=[1, 2])")

    def _list(self, p):
        body = ttk.Frame(p.body, padding=8)
        body.pack(fill="both", expand=True)
        rows = [("Apples", 3), ("Pears", 5), ("Plums", 12)]
        self.table = table(body, [("Fruit", 120), ("How many", 80)], height=5)
        set_rows(self.table, rows)
        code(body, 'p = dock.add_panel("list", "A list")\n'
                   'tree = table(p.body, [("Fruit", 120), ("How many", 80)])\n'
                   "# Its rows stay as they are while the panel moves:\n"
                   "# panels are never rebuilt, only shown somewhere else.")

    def _layout(self, p):
        body = ttk.Frame(p.body, padding=8)
        body.pack(fill="both", expand=True)
        self.layout_text = text_area(body, height=8, readonly=True, wrap="none", width=30)
        code(body, "state = dock.state()        # plain dicts and lists: save as JSON\n"
                   "dock.restore(state)         # False (default shown) if unusable\n"
                   "dock.reset()                # the default, every panel open")

    def _log(self, p):
        # own_header: the panel's own first row is what you drag, and it
        # holds the float and close buttons (header_buttons).
        row = ttk.Frame(p.body, padding=(8, 6, 4, 2))
        row.pack(fill="x")
        p.header_buttons(row).pack(side="right")
        title = ttk.Label(row, text="Changes", style="DockTitle.TLabel")
        title.pack(side="left")
        self.dock.handle(row, p, cursor=False)
        self.dock.handle(title, p)
        ttk.Button(row, text="Clear", command=lambda: set_text(self.log, "")).pack(side="left", padx=8)
        body = ttk.Frame(p.body, padding=(8, 0, 8, 8))
        body.pack(fill="both", expand=True)
        self.log = text_area(body, height=4, readonly=True, width=30)
        code(body, 'p = dock.add_panel("log", "Changes", own_header=True)\n'
                   "p.header_buttons(row).pack(side=\"right\")   # float and close\n"
                   "dock.handle(row, p)                         # drag by this row")

    # ---- what the window does ------------------------------------------

    def toggle(self, name):
        """The Windows menu's tick box: Tk has already ticked or unticked it."""
        self.dock.set_open(name, self.dock.open_vars[name].get())

    def show_layout(self):
        set_text(self.layout_text, json.dumps(self.dock.state(), indent=1))

    def layout_changed(self):
        """on_change: after every move, float, dock, close and reset."""
        self.saved["layout"] = self.dock.state()
        self.show_layout()
        where = ", ".join(n for n in panels_in(DEFAULT_LAYOUT) if self.dock.is_open(n))
        old = get_text(self.log)
        set_text(self.log, (old + "\n" if old else "") + f"layout changed; open: {where}")
        self.log.see("end")

    def on_theme(self, colors):
        """The panels' own frames, the float/dock icons and the drop
        outline take their colors from the theme too."""
        self.dock.paint(colors)

    def close(self):
        self.saved["window"] = window_state(self.window, self.saved.get("window"))
        self.saved["layout"] = self.dock.state()
        self.window.destroy()


def main():
    demo = DockDemo()
    demo.window.mainloop()


if __name__ == "__main__":
    main()
