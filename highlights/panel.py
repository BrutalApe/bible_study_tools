"""
panel.py - the Highlights tool: every highlighted verse and Greek word,
filtered by color, plus a name for each color.

Highlighting itself happens on right-click menus elsewhere:
  * any reference (Notes, Verse Referencer, lists): "Highlight verse"
  * a Greek word row: "Highlight this word" / "...this word everywhere"
The highlights live in shared/highlights.py, so every tool sees the same ones.
"""

import tkinter as tk
from tkinter import ttk

from shared import highlights as hl
from shared.references import KIND, make_reference, reference_menu_items
from toolkit.app import ToolPanel
from toolkit.blocks import (group, heading, label, on_right_click, popup_menu,
                            status_bar, table, table_row_at)
from verse_referencer.bible_refs import BOOK_INFO

BOOK_ORDER = {name: n for n, name in enumerate(BOOK_INFO)}
STRONGS_KIND = "strongs"    # same kind the Greek tool uses for "find everywhere"


class HighlightsPanel(ToolPanel):
    title = "Highlights"

    @classmethod
    def register(cls, app):
        # Every reference anywhere gets "Highlight verse" with a color sub-menu.
        app.add_action(KIND, "Highlight verse",
                       lambda ref: hl.color_menu_items(app, hl.verse_targets(ref)),
                       when=lambda ref: bool(hl.verse_targets(ref)),
                       owner=cls, submenu=True)

    def build(self):
        self.status = status_bar(self, "Right-click a row for actions.")

        box = group(self, "Colors")
        label(box, "Tick the colors to list. Type a name to say what a color means "
                   "(press Enter to save it).", wrap="fit")
        grid = ttk.Frame(box)
        grid.pack(anchor="w", pady=(4, 0))
        s = hl.store(self.app)
        self.show = []          # one BooleanVar per color: listed or not
        self.swatches = []      # tk.Labels filled with the color
        self.checks = []
        self.names = []         # name entries
        half = (len(hl.COLORS) + 1) // 2
        for c, (color_name, _light, _dark) in enumerate(hl.COLORS):
            row, col = c % half, (c // half) * 4
            swatch = tk.Label(grid, width=3, relief="solid", borderwidth=1)
            swatch.grid(row=row, column=col, padx=(0 if col == 0 else 30, 4), pady=2)
            var = tk.BooleanVar(value=True)
            check = ttk.Checkbutton(grid, text=color_name, variable=var, width=12,
                                    command=self.refresh)
            check.grid(row=row, column=col + 1, sticky="w")
            name = ttk.Entry(grid, width=24)
            name.insert(0, s.names[c])
            name.grid(row=row, column=col + 2, sticky="w")
            name.bind("<Return>", lambda e, c=c: self.save_name(c))
            name.bind("<FocusOut>", lambda e, c=c: self.save_name(c))
            self.show.append(var)
            self.swatches.append(swatch)
            self.checks.append(check)
            self.names.append(name)
        buttons = ttk.Frame(box)
        buttons.pack(anchor="w", pady=(6, 0))
        ttk.Button(buttons, text="Tick all",
                   command=lambda: self.tick_all(True)).pack(side="left")
        ttk.Button(buttons, text="Untick all",
                   command=lambda: self.tick_all(False)).pack(side="left", padx=6)

        heading(self, "Highlighted")
        self.tree = table(self, [("Color", 170), ("Reference", 170),
                                 ("Highlighted", 140), ("Greek", 160)], height=12)
        self.rows = []          # the highlight item for each table row, same order
        on_right_click(self.tree, self.show_menu)
        self.app.subscribe(hl.MESSAGE, self.refresh)
        self.refresh()

    # ---- showing ---------------------------------------------------------------

    def refresh(self):
        s = hl.store(self.app)
        for c, check in enumerate(self.checks):
            count = len(s.with_color({c}))
            check.configure(text=f"{hl.COLORS[c][0]} ({count})")
            entry = self.names[c]
            if self.focus_get() is not entry and entry.get() != s.names[c]:
                entry.delete(0, "end")
                entry.insert(0, s.names[c])

        wanted = {c for c, var in enumerate(self.show) if var.get()}
        self.rows = sorted(s.with_color(wanted), key=self.sort_key)
        self.tree.delete(*self.tree.get_children())
        for item in self.rows:
            self.tree.insert("", "end", values=self.row_values(item),
                             tags=(f"hl{item['color']}",))
        self.status.set(f"{len(self.rows)} of {len(s.items)} highlights listed. "
                        "Right-click a row for actions.")

    @staticmethod
    def sort_key(item):
        if item["kind"] in hl.WHOLE_NT_KINDS:
            place = (len(BOOK_ORDER), 0, 0, 0)       # after every verse
        else:
            place = (BOOK_ORDER.get(item["book"], 99), item["chapter"], item["verse"],
                     item.get("word", 0))
        return (item["color"], place, item.get("text", ""))

    def row_values(self, item):
        color = hl.store(self.app).label(item["color"])
        kind = hl.KIND_NAMES[item["kind"]]
        if item["kind"] == "strongs":
            where = f"Whole NT (G{item['strongs']})"
        elif item["kind"] == "grammar":
            where = f"Whole NT (G{item['strongs']} as {item['grammar']})"
        elif item["kind"] == "form":
            where = "Whole NT (this form)"
        else:
            where = make_reference(item["book"], item["chapter"], item["verse"]).label()
            if item["kind"] == "word":
                where += f", word {item['word']}"
        return (color, where, kind, item.get("text", ""))

    def on_theme(self, colors):
        for c, swatch in enumerate(self.swatches):
            swatch.configure(background=hl.color_value(c, colors))
        for c in range(len(hl.COLORS)):
            self.tree.tag_configure(f"hl{c}", background=hl.color_value(c, colors))

    # ---- changing ----------------------------------------------------------------

    def save_name(self, color):
        entry = self.names[color]
        name, saved = entry.get().strip(), hl.store(self.app).names[color]
        if name == saved:
            return
        if hl.rename(self.app, color, name):
            self.status.set(f"Saved the name for {hl.COLORS[color][0]}.")
        else:                     # couldn't be saved: show the saved name again
            entry.delete(0, "end")
            entry.insert(0, saved)

    def tick_all(self, on):
        for var in self.show:
            var.set(on)
        self.refresh()

    def show_menu(self, event):
        if table_row_at(self.tree, event) is None:
            return
        item = self.rows[self.tree.index(self.tree.selection()[0])]
        target = [(item["key"], {k: v for k, v in item.items()
                                 if k not in ("key", "color")})]
        color_items = [("Color", hl.color_menu_items(self.app, target)),
                        ("Remove highlight",
                         lambda: hl.change(self.app, item["key"], None))]
        if item["kind"] in hl.WHOLE_NT_KINDS:
            # "Find every place" searches by Strong's number, so it's only
            # offered for the any-form kind, where that's exactly the match.
            others = (self.app.actions_for(STRONGS_KIND, item["strongs"])
                      if item["kind"] == "strongs" else [])
            title = self.row_values(item)[1].replace("Whole NT", item.get("text", ""))
            items = [(title, None), None,
                     *color_items, *([None] + others if others else [])]
        else:
            ref = make_reference(item["book"], item["chapter"], item["verse"])
            items = reference_menu_items(self.app, [ref], HighlightsPanel)
            items[2:2] = color_items + [None]
        popup_menu(event, items)

    def save_state(self):
        return {"show": [var.get() for var in self.show]}

    def load_state(self, state):
        for var, on in zip(self.show, state.get("show", [])):
            var.set(on)
        self.refresh()
