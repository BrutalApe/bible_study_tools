"""
dock.py - movable panels, like the dock windows of Qt programs.

Every part of a window can be a panel you drag by its title bar (or by its
tab) and drop
- on another panel's left, right, top or bottom part: beside it;
- on its middle: stacked with it, as tabs;
- along the window's own edge: beside everything else;
- outside the window: in a window of its own ("floating"). Holding Ctrl
  while dropping floats it anywhere.
Each panel's small two-windows button pops it out into its own window, or
(when it's floating) docks it back where it came from. Its x button closes
it, as does closing its window; a Windows menu lists every panel, ticked
while it's open somewhere, and brings a closed one back where it is in the
default layout. Save state() with your settings and give it to restore()
at the next start; reset() brings back the default with every panel open.

    dock = DockManager(root, host, split("h", group("notes"), group("log")))
    p = dock.add_panel("notes", "Notes")      # build its contents in p.body
    dock.restore(settings.get("layout"))      # as it was, or the default

See toolkit/dock_demo.py for a whole example, and the guide's "Movable
panels". This file is shared with the Claude sandbox control panel
(sandbox_dock.py there), where it was written; if you change one, change
the other too.

Standard library only (tkinter). Two
parts:
- the layout as plain data (group, split, remove, insert, normalize,
  valid_state), which the tests check without a display;
- DockManager, which shows a layout with Tk and handles the dragging.

How a panel moves without being rebuilt: each panel is a frame whose parent
is the main window itself, never one of the containers that show it. Tk lets
a geometry manager (a paned window, a notebook, pack -in) show a window that
isn't its child, as long as it's inside that window's parent (Tk's
"maintainable" rule), so the containers are thrown away and built again for
every new arrangement while the panels, and everything in them (the output so
far, the file lists, half-typed fields), stay as they are. A floating panel
is that same frame made a window of its own with `wm manage`; `wm forget`
makes it an ordinary frame again.
"""

# Annotations such as `str | None` are kept as text, never evaluated: Python
# 3.9 (Rocky 9's) can't evaluate them.
from __future__ import annotations

import copy
import tkinter as tk
from tkinter import ttk

# --------------------------------------------------------------- the layout ---
# A layout is a tree of plain dicts and lists (so it's saved as JSON as it is):
# - a *group*, {"tabs": [names], "current": name}: panels in one place, shown
#   as tabs when there are two or more (current = the tab on show);
# - a *split*, {"split": "h" | "v", "children": [nodes], "weights": [ints]}:
#   its children side by side ("h") or one above the other ("v"). Weights say
#   who gets extra room when the window grows (0 = keeps its size), as in
#   ttk.PanedWindow.
# The main window holds one tree; floating panels are kept apart (their
# window positions), and so are closed ones, so every panel is in exactly one
# of the three.

ZONES = ("left", "right", "top", "bottom", "center")
# Which way a drop zone splits, and whether the new panel goes after (right,
# below) or before (left, above) the one it's dropped on.
EDGES = {"left": ("h", 0), "right": ("h", 1), "top": ("v", 0), "bottom": ("v", 1)}
LAYOUT_VERSION = 1


def group(*names: str, current: str | None = None) -> dict:
    return {"tabs": list(names), "current": current if current in names else names[0]}


def split(orient: str, *children: dict, weights: list[int] | None = None) -> dict:
    return {"split": orient, "children": list(children),
            "weights": list(weights) if weights is not None else [1] * len(children)}


def is_group(node: dict) -> bool:
    return "tabs" in node


def panels_in(node: dict | None) -> list[str]:
    """Every panel in the tree, in order."""
    if node is None:
        return []
    if is_group(node):
        return list(node["tabs"])
    return [name for child in node["children"] for name in panels_in(child)]


def groups_in(node: dict | None) -> list[dict]:
    if node is None:
        return []
    if is_group(node):
        return [node]
    return [g for child in node["children"] for g in groups_in(child)]


def group_of(node: dict | None, name: str) -> dict | None:
    return next((g for g in groups_in(node) if name in g["tabs"]), None)


def remove(node: dict | None, name: str) -> dict | None:
    """A copy of the layout without that panel; None if nothing is left."""
    return normalize(_remove(copy.deepcopy(node), name)) if node is not None else None


def _remove(node: dict, name: str) -> dict | None:
    if is_group(node):
        if name in node["tabs"]:
            node["tabs"].remove(name)
            if not node["tabs"]:
                return None
            if node["current"] == name:
                node["current"] = node["tabs"][0]
        return node
    kept = [(c, w) for c, w in ((_remove(c, name), w) for c, w in zip(node["children"], node["weights"]))
            if c is not None]
    if not kept:
        return None
    node["children"] = [c for c, _ in kept]
    node["weights"] = [w for _, w in kept]
    return node


def anchor_of(node: dict, names: list[str]) -> dict:
    """The smallest part of the layout holding all of `names`."""
    if not is_group(node):
        for child in node["children"]:
            if all(n in panels_in(child) for n in names):
                return anchor_of(child, names)
    return node


def parent_of(node: dict, part: dict) -> tuple[dict | None, int]:
    """The split holding `part` directly and its place there; (None, -1)
    for the top of the layout."""
    if not is_group(node):
        for i, child in enumerate(node["children"]):
            if child is part:
                return node, i
            found = parent_of(child, part)
            if found[0] is not None:
                return found
    return None, -1


def insert(node: dict | None, name: str, target=None, zone: str = "right",
           weight: int | None = None, weigh=None, index: int | None = None) -> dict:
    """A copy of the layout with panel `name` added: stacked as a tab with
    `target` ("center"), or beside it on the given side. `target` is a panel,
    or a list of panels meaning the smallest part of the layout holding them
    all (how a floating panel finds its way back beside the file panes'
    split); None, or panels no longer there, means the whole layout, i.e.
    along its own edge.

    weight: the new part's weight in its split (None: weigh(part, "h" or "v"),
    or 1). weigh also gives the weight of a part that gets wrapped into a new
    split with it. index: where its tab goes among the others ("center";
    None = last).

    Panels side by side can end up as a run of parts in a bigger split (the
    two file panes, once the output above them and the transfers below are
    closed, become parts of the main split, beside the tabs' column). A list
    target that is such a run counts as one part: beside it across the split
    wraps just the run. A part beside one in a split going the same way becomes
    one more part of that split, rather than a split inside a split."""
    if node is None:
        return group(name)
    node = copy.deepcopy(node)
    names = [target] if isinstance(target, str) else list(target or [])
    names = [n for n in names if n in panels_in(node)]
    anchor = anchor_of(node, names) if names else node
    if zone == "center":
        if names:
            g = anchor if is_group(anchor) else group_of(anchor, names[0])
            g["tabs"].insert(len(g["tabs"]) if index is None else max(0, index), name)
            g["current"] = name
            return normalize(node)
        zone = "right"
    orient, after = EDGES[zone]
    new = group(name)

    def weight_of(part, way=orient):
        return weigh(part, way) if weigh else 1
    w_new = weight if weight is not None else weight_of(new)
    run = _run_of(anchor, names)
    if run is not None:
        a, b = run
        if anchor["split"] == orient:
            at = b if after else a
            anchor["children"].insert(at, new)
            anchor["weights"].insert(at, w_new)
            return normalize(node)
        part = split(anchor["split"], *anchor["children"][a:b], weights=anchor["weights"][a:b])
        pair, weights = ([part, new], [weight_of(part), w_new]) if after else \
                        ([new, part], [w_new, weight_of(part)])
        anchor["children"][a:b] = [split(orient, *pair, weights=weights)]
        anchor["weights"][a:b] = [weight_of(part, anchor["split"])]
        return normalize(node)
    parent, i = parent_of(node, anchor)
    if parent is None and not is_group(anchor) and anchor["split"] == orient:
        parent, i = anchor, (len(anchor["children"]) - 1 if after else 0)
    if parent is not None and parent["split"] == orient:
        at = i + after
        parent["children"].insert(at, new)
        parent["weights"].insert(at, w_new)
        return normalize(node)
    pair, weights = ([anchor, new], [weight_of(anchor), w_new]) if after else \
                    ([new, anchor], [w_new, weight_of(anchor)])
    wrapped = split(orient, *pair, weights=weights)
    if parent is None:
        return normalize(wrapped)
    parent["children"][i] = wrapped   # keeps the place's weight in its split
    return normalize(node)


def _run_of(anchor: dict, names: list[str]) -> tuple[int, int] | None:
    """(first, end) if `names` are exactly some neighbouring parts of the
    split `anchor`, not all of them; else None."""
    if not names or is_group(anchor):
        return None
    want = set(names)
    hit = [k for k, c in enumerate(anchor["children"]) if want & set(panels_in(c))]
    if (not hit or len(hit) == len(anchor["children"]) or hit != list(range(hit[0], hit[-1] + 1))
            or not all(set(panels_in(anchor["children"][k])) <= want for k in hit)):
        return None
    return hit[0], hit[-1] + 1


def default_spot(default: dict, layout: dict | None, name: str):
    """Where a panel goes back to in `layout` when it's opened again: its
    place in the `default` layout, said as insert() takes it (target, zone,
    weight, index), relative to the panels still there. Stacked with the
    panels it shares a group with by default (its tab in their default
    order), else beside the nearest part of its split that still has panels
    (on the side it's on by default, with its default weight); if none has,
    the same one level up, so a whole column closed comes back as a column."""
    present = panels_in(layout)
    g = group_of(default, name)
    if g is None:
        return [], "right", None, None
    mates = [n for n in g["tabs"] if n != name and n in present]
    if mates:
        here = group_of(layout, mates[0])
        before = g["tabs"][:g["tabs"].index(name)]
        index = max((here["tabs"].index(n) + 1 for n in before if n in here["tabs"]), default=0)
        return mates, "center", None, index
    part = g
    while True:
        parent, i = parent_of(default, part)
        if parent is None:
            return [], "right", None, None
        # The nearest neighbour first; the one before it when two are as near.
        for j in sorted(range(len(parent["children"])), key=lambda j: (abs(j - i), j)):
            names = [n for n in panels_in(parent["children"][j]) if n in present]
            if j == i or not names:
                continue
            first = j > i    # it comes before that neighbour
            side = ("left" if first else "right") if parent["split"] == "h" else \
                   ("top" if first else "bottom")
            return names, side, parent["weights"][i], None
        part = parent


def default_weight(default: dict, names: list[str], orient: str, present: list[str]) -> int | None:
    """The weight the part holding `names` has in a split going `orient` in
    the default layout, counting only the panels in `present` (so the file
    panes' row, with one pane closed, still gets its 5); None if no part
    matches."""
    want = set(names)
    stack = [default]
    while stack:
        node = stack.pop(0)
        if is_group(node):
            continue
        for child, weight in zip(node["children"], node["weights"]):
            if node["split"] == orient and {n for n in panels_in(child) if n in present} == want:
                return weight
            stack.append(child)
    return None


def reopened(default: dict, layout: dict | None, name: str, weigh=None) -> dict:
    """A copy of `layout` with panel `name` back where it is in `default`
    (default_spot). A part it's put beside that gets wrapped into a new split
    with it keeps its default weight there too (weigh, or 1, if it has none),
    so closing panels and opening them again, in any order, gives the default
    layout back."""
    present = panels_in(layout)

    def weigh_by_default(node, orient):
        w = default_weight(default, panels_in(node), orient, present)
        return w if w is not None else (weigh(node, orient) if weigh else 1)
    target, zone, weight, index = default_spot(default, layout, name)
    return insert(layout, name, target, zone, weight=weight, weigh=weigh_by_default, index=index)


def normalize(node: dict | None) -> dict | None:
    """Tidy a layout: no empty groups, no split with a single part, and no
    split directly inside a split going the same way (its parts join the outer
    one)."""
    if node is None:
        return None
    if is_group(node):
        if not node["tabs"]:
            return None
        if node.get("current") not in node["tabs"]:
            node["current"] = node["tabs"][0]
        return node
    children, weights = [], []
    for child, weight in zip(node["children"], node["weights"]):
        child = normalize(child)
        if child is None:
            continue
        if not is_group(child) and child["split"] == node["split"]:
            children += child["children"]
            weights += child["weights"]
        else:
            children.append(child)
            weights.append(weight)
    if not children:
        return None
    if len(children) == 1:
        return children[0]
    node["children"], node["weights"] = children, weights
    return node


def _valid_node(node, seen: list) -> bool:
    if not isinstance(node, dict):
        return False
    if is_group(node):
        tabs = node.get("tabs")
        if not (isinstance(tabs, list) and tabs and all(isinstance(t, str) for t in tabs)):
            return False
        seen += tabs
        return node.get("current") in tabs
    kids, weights = node.get("children"), node.get("weights")
    return (node.get("split") in ("h", "v") and isinstance(kids, list) and len(kids) >= 2
            and isinstance(weights, list) and len(weights) == len(kids)
            and all(isinstance(w, int) and not isinstance(w, bool) and 0 <= w <= 100 for w in weights)
            and all(_valid_node(k, seen) for k in kids))


def valid_state(state, names) -> bool:
    """Is this a saved arrangement we can show? Every panel exactly once (in
    the main window, floating or closed), none unknown, and the tree well
    formed.
    Anything else (an older version, a hand edit, a panel added since) means
    the default layout instead."""
    if not isinstance(state, dict) or state.get("version") != LAYOUT_VERSION:
        return False
    floating = state.get("floating", {})
    if not isinstance(floating, dict) or not all(isinstance(g, str) for g in floating.values()):
        return False
    closed = state.get("closed", [])   # not in the first saved layouts: none closed
    if not isinstance(closed, list) or not all(isinstance(n, str) for n in closed):
        return False
    seen = list(floating) + closed
    main = state.get("main")
    if main is not None and not _valid_node(main, seen):
        return False
    return sorted(seen) == sorted(names)


def saved_panels(state) -> list[str]:
    """Every panel a saved arrangement names (docked, floating or closed);
    [] for anything that isn't one."""
    if not isinstance(state, dict):
        return []
    names = []
    if isinstance(state.get("main"), dict):
        try:
            names += panels_in(state["main"])
        except (KeyError, TypeError, AttributeError):
            return []
    if isinstance(state.get("floating"), dict):
        names += [n for n in state["floating"] if isinstance(n, str)]
    if isinstance(state.get("closed"), list):
        names += [n for n in state["closed"] if isinstance(n, str)]
    return names


def without_panels(state, names) -> dict | None:
    """A saved arrangement without these panels, wherever they were (docked,
    floating or closed). Anything that isn't a saved arrangement is passed
    on as it is, for restore() to refuse."""
    if not isinstance(state, dict):
        return state
    state = copy.deepcopy(state)
    for name in names:
        if isinstance(state.get("main"), dict):
            try:
                state["main"] = remove(state["main"], name)
            except (KeyError, TypeError, ValueError, AttributeError):
                return state           # malformed: restore refuses it
        if isinstance(state.get("floating"), dict):
            state["floating"].pop(name, None)
        if isinstance(state.get("closed"), list):
            state["closed"] = [n for n in state["closed"] if n != name]
    return state


def adapt_state(state, names, default: dict) -> tuple:
    """Fit a saved arrangement to the panels a program has now, instead of
    throwing it all away when one was added or taken out since it was saved.
    Returns (state, gone, new): panels it named that no longer exist are
    dropped (gone), and panels it didn't know are put where the default
    layout has them (new). Pass the state on to restore(); tell the user
    about gone/new if that helps them.

        state, gone, new = adapt_state(settings.get("layout"), names, DEFAULT)
        dock.restore(state)
    """
    saved = saved_panels(state)
    if not saved:
        return state, [], []
    gone = [n for n in dict.fromkeys(saved) if n not in names]
    state = without_panels(state, gone)
    present = saved_panels(state)
    new = [n for n in names if n not in present]
    if new and isinstance(state, dict):
        main = state.get("main")
        if main is None or _valid_node(copy.deepcopy(main), []):
            for name in new:
                try:
                    main = reopened(default, main, name)
                except (KeyError, TypeError, ValueError):   # not in the default either:
                    state["closed"] = list(state.get("closed", [])) + [name]   # in the Windows menu
            state["main"] = main
    return state, gone, new


def drop_zone(fx: float, fy: float) -> str:
    """Where in a panel the pointer is (fx, fy: 0..1 across and down): its
    middle stacks the dropped panel with it, otherwise the nearest edge."""
    if 0.3 < fx < 0.7 and 0.3 < fy < 0.7:
        return "center"
    return min((fx, "left"), (1 - fx, "right"), (fy, "top"), (1 - fy, "bottom"))[1]


# --------------------------------------------------------------- the panels ---
class DockPanel:
    """One panel: a frame (a child of the main window, see the top) with a
    title bar and a body, where the control panel builds the contents.

    A panel whose first row is its own heading (Output, the file panes, the
    transfers, the memory monitor, the workspace picker) is `own_header`: that
    row is what you drag, and it holds the panel's float/dock and close
    buttons (header_buttons). The others (the four tabs) get the thin title
    bar here when they aren't shown as tabs; as tabs, the tab is what you
    drag, and the buttons are at the right end of the tab row.

    `rigid`: the contents keep their width (the tabs, the workspace picker,
    the memory monitor). A column holding one is never narrowed below what
    it needs (see DockManager.keep_min_widths); others share what's left.
    `short`: it has a fixed height (the workspace picker, the memory
    monitor), so it doesn't grow when the window does.
    """

    def __init__(self, dock: "DockManager", name: str, title: str, own_header: bool,
                 rigid: bool, short: bool):
        self.dock, self.name, self.title = dock, name, title
        self.own_header, self.rigid, self.short = own_header, rigid, short
        self.frame = tk.Frame(dock.root, borderwidth=0, highlightthickness=0)  # colors: paint()
        self.bar = ttk.Frame(self.frame, padding=(8, 4, 4, 0))
        self.bar_label = ttk.Label(self.bar, text=title, style="DockTitle.TLabel")
        self.buttons: list[ttk.Button] = []        # its float/dock buttons
        self.close_buttons: list[ttk.Button] = []
        self.header_buttons(self.bar).pack(side=tk.RIGHT)
        self.bar_label.pack(side=tk.LEFT)
        self.body = ttk.Frame(self.frame)
        self.body.pack(fill=tk.BOTH, expand=True)
        self.floating = False
        self.home: tuple[str | None, str] | None = None   # where Dock puts it back
        # Extra width it needs beyond what it asks for (a scroll bar that
        # appears when the window gets short).
        self.min_extra = lambda: 0
        # The size for a window of its own when it isn't on screen to measure
        # (a tab behind another); the control panel sets it for the tabs, which
        # ask for less height than their contents (they scroll).
        self.size_hint = lambda: (self.frame.winfo_reqwidth(), self.frame.winfo_reqheight())
        # The narrowest a rigid panel can go without its rows being cut off:
        # what it asks for, unless the program knows better (DockToolApp
        # counts the parts that scroll at a small size).
        self.least_width = lambda: self.frame.winfo_reqwidth()
        dock.handle(self.bar, self, cursor=False)
        dock.handle(self.bar_label, self)

    def dock_button(self, parent) -> ttk.Button:
        """The float/dock button, for a title bar or a panel's own heading
        (pack it first on the right, so it ends up rightmost)."""
        b = ttk.Button(parent, style="Dock.Toolbutton", image=self.dock.icons["float"],
                       command=lambda: self.dock.toggle(self.name), takefocus=False)
        self.buttons.append(b)
        return b

    def close_button(self, parent) -> ttk.Button:
        b = ttk.Button(parent, style="Dock.Toolbutton", image=self.dock.icons["close"],
                       command=lambda: self.dock.close(self.name), takefocus=False)
        self.close_buttons.append(b)
        return b

    def header_buttons(self, parent) -> ttk.Frame:
        """The float/dock and close buttons side by side, close rightmost (as
        in Qt), for a title bar or a panel's own heading: pack it first on the
        right, so it ends up rightmost."""
        f = ttk.Frame(parent)
        self.dock_button(f).pack(side=tk.LEFT)
        self.close_button(f).pack(side=tk.LEFT, padx=(2, 0))
        return f

    def show_bar(self, on: bool) -> None:
        on = on and not self.own_header
        if on and not self.bar.winfo_manager():
            self.bar.pack(side=tk.TOP, fill=tk.X, before=self.body)
        elif not on and self.bar.winfo_manager():
            self.bar.pack_forget()

    def show_state(self) -> None:
        icon = self.dock.icons["dock" if self.floating else "float"]
        for b in self.buttons:
            b.configure(image=icon)


# ----------------------------------------------------------------- showing ---
class DockManager:
    EDGE = 24        # px along the window's own edge where a drop goes beside everything
    THRESHOLD = 6    # px the pointer moves before a press on a title bar becomes a drag

    def __init__(self, root: tk.Tk, host: ttk.Frame, default: dict, *, title_font=None,
                 flex_min: int = 290, on_change=None, on_layout=None, fit_geometry=None,
                 window_title: str = "", empty_text: str = ""):
        self.root, self.host = root, host
        self.default = copy.deepcopy(default)
        self.flex_min = flex_min                 # the narrowest a non-rigid panel is counted at
        self.on_change = on_change or (lambda: None)    # the arrangement changed (save it)
        self.on_layout = on_layout or (lambda: None)    # after every rebuild (minimum size)
        # A saved geometry made to fit this screen; None if it can't be used.
        self.fit_geometry = fit_geometry or (lambda g: g)
        self.window_title = window_title
        self.empty_text = empty_text   # shown when every panel is closed or floating
        self.panels: dict[str, DockPanel] = {}
        # Per panel: is it open (docked or floating)? For the control panel's
        # Windows menu, whose ticks show these (kept current by _sync_open).
        self.open_vars: dict[str, tk.BooleanVar] = {}
        self.layout: dict | None = None
        self.top = None             # the widget showing the whole tree
        self.widgets: dict[int, tk.Widget] = {}   # id(node) -> the widget showing it
        self.notebooks: dict[int, ttk.Notebook] = {}   # id(group) -> its notebook (2+ tabs)
        self.corners: dict[int, tuple] = {}   # id(group) -> its tab row's (float, close) buttons
        self.drag: dict | None = None
        self._keep_pending = None
        style = ttk.Style(root)
        style.configure("Dock.Toolbutton", padding=2)
        if title_font is not None:
            style.configure("DockTitle.TLabel", font=title_font)
        self.icons = {name: tk.PhotoImage(master=root, width=14, height=14)
                      for name in ("float", "dock", "close")}
        # The drop preview: four thin bars around where the panel would land
        # (Tk can't draw see-through boxes over other widgets).
        self.outline = [tk.Frame(root, borderwidth=0, highlightthickness=0) for _ in range(4)]

    # --- panels ------------------------------------------------------------
    def add_panel(self, name: str, title: str, *, own_header: bool = False,
                  rigid: bool = False, short: bool = False) -> DockPanel:
        self.open_vars[name] = tk.BooleanVar(master=self.root, value=False)
        panel = DockPanel(self, name, title, own_header, rigid, short)
        self.panels[name] = panel
        return panel

    def remove_panel(self, name: str) -> None:
        """Take a panel out for good, with everything in it (a program that
        hosts others removing one: IPRing). Unlike close(), it isn't kept for
        the Windows menu, and it leaves the default layout too."""
        p = self.panels[name]
        if p.floating:
            self._unfloat(p)
        if name in panels_in(self.layout):
            self.layout = remove(self.layout, name)
            self.show()            # rebuilt without it first: its frame is still shown
        self.default = remove(self.default, name)
        del self.panels[name]
        self.open_vars.pop(name, None)
        p.frame.destroy()
        self._sync_open()
        self.on_change()

    def set_title(self, name: str, title: str) -> None:
        """A panel's new title: on its title bar, its tab and its own window
        (IPRing learns a program's title only once the program has started)."""
        p = self.panels[name]
        p.title = title
        p.bar_label.configure(text=title)
        nb = self.notebook_of(name)
        if nb is not None and not p.floating:
            nb.tab(p.frame, text=title)
        if p.floating:
            self.root.tk.call("wm", "title", p.frame,
                              f"{title}: {self.window_title}" if self.window_title else title)

    def handle(self, widget, panel: DockPanel, cursor: bool = True) -> None:
        """Make a widget something to drag the panel by (its title bar, or the
        heading row and title of a panel with its own). cursor: show the
        four-way arrow over it (the title; not a whole row, whose buttons
        would show it too)."""
        if cursor:
            widget.configure(cursor="fleur")
        widget.bind("<ButtonPress-1>", lambda e: self._press(e, panel), add="+")
        widget.bind("<B1-Motion>", self._motion, add="+")
        widget.bind("<ButtonRelease-1>", self._release, add="+")

    def panel_of(self, widget) -> DockPanel | None:
        path = str(widget)
        return next((p for p in self.panels.values()
                     if path == str(p.frame) or path.startswith(str(p.frame) + ".")), None)

    def notebook_of(self, name: str) -> ttk.Notebook | None:
        g = group_of(self.layout, name)
        return self.notebooks.get(id(g)) if g is not None else None

    def corner_of(self, name: str) -> tuple | None:
        """The (float, close) buttons at the end of the tab row `name` is in."""
        g = group_of(self.layout, name)
        return self.corners.get(id(g)) if g is not None else None

    def widget_of_split_holding(self, name: str):
        """The paned window whose parts include `name`'s group (the file panes'
        row, in the default layout), else that group's own widget."""
        g = group_of(self.layout, name)
        if g is None:
            return None

        def find(node):
            if is_group(node):
                return None
            for child in node["children"]:
                if child is g:
                    return self.widgets.get(id(node))
                hit = find(child)
                if hit is not None:
                    return hit
            return None
        return find(self.layout) or self.widgets.get(id(g))

    # --- the arrangement -----------------------------------------------------
    def state(self) -> dict:
        floating = {}
        for name, p in self.panels.items():
            if p.floating:
                floating[name] = str(self.root.tk.call("wm", "geometry", p.frame))
        return {"version": LAYOUT_VERSION, "main": copy.deepcopy(self.layout), "floating": floating,
                "closed": [n for n in self.panels if not self.is_open(n)]}

    def restore(self, state) -> bool:
        """Show a saved arrangement (if it's one we can show; True if so),
        otherwise the default one."""
        ok = valid_state(state, list(self.panels))
        for p in self.panels.values():   # all in the main window first
            if p.floating:
                self._unfloat(p)
        self.layout = copy.deepcopy(state["main"]) if ok else copy.deepcopy(self.default)
        self.show()
        if ok:
            for name, geometry in state.get("floating", {}).items():
                fitted = self.fit_geometry(geometry)
                if not fitted or not self._make_floating(self.panels[name], fitted):
                    # A position this window can't take (a hand edit, a
                    # damaged settings file): docked where it is by default,
                    # instead of the control panel failing to start.
                    self.layout = reopened(self.default, self.layout, name, self.weigh)
                    self.show()
        self._sync_open()
        return ok

    def reset(self) -> None:
        """Back to the default arrangement: floating panels come home too, and
        closed ones open again."""
        for p in self.panels.values():
            if p.floating:
                self._unfloat(p)
        self.layout = copy.deepcopy(self.default)
        self.show()
        self.on_change()

    def weigh(self, node: dict, orient: str) -> int:
        """A new part's weight: 0 (keeps its size when the window grows) for
        panels that keep their width side by side ("h"), or their height one
        above the other ("v"); 1 for the rest."""
        panels = [self.panels[n] for n in panels_in(node)]
        keeps = all(p.rigid for p in panels) if orient == "h" else all(p.short for p in panels)
        return 0 if keeps else 1

    def toggle(self, name: str) -> None:
        if self.panels[name].floating:
            self.dock(name)
        else:
            self.float(name)

    def is_open(self, name: str) -> bool:
        """On screen somewhere: docked (as a tab too) or in a window of its own."""
        return self.panels[name].floating or name in panels_in(self.layout)

    def close(self, name: str) -> None:
        """Take a panel off the screen. It's kept, as it is (half-typed fields,
        output), for when it's opened again; meanwhile no container shows its
        frame, so it isn't mapped (the memory monitor stops asking)."""
        p = self.panels[name]
        if p.floating:
            self._unfloat(p)   # wm forget unmaps it, and nothing shows it again
        elif name in panels_in(self.layout):
            self.layout = remove(self.layout, name)
            self.show()
        else:
            return
        p.home = None   # it comes back where it is by default
        self._sync_open()
        self.on_change()

    def reopen(self, name: str) -> None:
        """Show a closed panel again, where it is in the default layout
        (default_spot), with its tab on show."""
        if self.is_open(name):
            return
        self.layout = reopened(self.default, self.layout, name, self.weigh)
        self.show()
        self.on_change()

    def set_open(self, name: str, on: bool) -> None:
        """For a menu's check box: open or close the panel."""
        self.reopen(name) if on else self.close(name)

    def _sync_open(self) -> None:
        for name, var in self.open_vars.items():
            if var.get() != self.is_open(name):
                var.set(self.is_open(name))

    def float(self, name: str, at: tuple[int, int] | None = None) -> None:
        """Pop a panel out into a window of its own, the size it had: where it
        was on screen, or with its top left corner at `at`."""
        p = self.panels[name]
        if p.floating or name not in panels_in(self.layout):
            return
        # The size it has on screen, or for a tab not on show, its size_hint.
        w, h = p.frame.winfo_width(), p.frame.winfo_height()
        if not p.frame.winfo_ismapped() or w < 50 or h < 50:
            w, h = p.size_hint()
        w, h = max(w, 200), max(h, 120)
        x, y = at if at is not None else (p.frame.winfo_rootx(), p.frame.winfo_rooty())
        p.home = self._spot_of(name)
        self.layout = remove(self.layout, name)
        self.show()
        geometry = f"{w}x{h}+{max(0, x)}+{max(0, y)}"
        if not self._make_floating(p, self.fit_geometry(geometry) or geometry):
            self.dock(name)
            return
        self.on_change()

    def dock(self, name: str, target=None, zone: str | None = None) -> None:
        """Put a panel into the main window: beside or with `target` (a panel,
        or a list as insert takes it; None = along the window's edge), or, with
        no zone given, back where it was before it floated."""
        p = self.panels[name]
        layout = remove(self.layout, name)
        if zone is None and not (p.home and any(n in panels_in(layout) for n in p.home[0])):
            # Back where it was, but those panels have moved or closed: where
            # it is by default instead.
            new = reopened(self.default, layout, name, self.weigh)
        else:
            weight = index = None
            if zone is None:
                target, zone, weight, index = p.home
            new = insert(layout, name, target, zone, weight=weight, weigh=self.weigh, index=index)
        if p.floating:
            self._unfloat(p)
        self.layout = new
        self.show()
        self.on_change()

    def _spot_of(self, name: str) -> tuple[list[str], str, int | None, int | None]:
        """Where a panel is now, said the way insert() takes it: the panels
        it's stacked with ("center") and its tab's place among them, or those
        of the part next to it and which side of them it's on, with its weight
        there."""
        g = group_of(self.layout, name)
        others = [n for n in g["tabs"] if n != name] if g else []
        if others:
            return others, "center", None, g["tabs"].index(name)
        parent, i = parent_of(self.layout, g) if g else (None, -1)
        if parent is None:
            return [], "right", None, None
        j = i + 1 if i + 1 < len(parent["children"]) else i - 1
        before = j > i
        side = ("left" if before else "right") if parent["split"] == "h" else ("top" if before else "bottom")
        return panels_in(parent["children"][j]), side, parent["weights"][i], None

    # --- floating windows ------------------------------------------------------
    def _make_floating(self, p: DockPanel, geometry: str) -> bool:
        f, call = p.frame, self.root.tk.call
        try:
            if f.winfo_manager() == "pack":
                f.pack_forget()
            call("wm", "manage", f)
        except tk.TclError:
            return False  # a Tk that can't (macOS's has had trouble): stays docked
        try:
            # Hidden while it's set up: a window manager places a window where
            # it likes when it first appears (openbox put the output at the
            # screen's left edge), and takes the position asked for only if
            # it's set before.
            call("wm", "withdraw", f)
            call("wm", "title", f, f"{p.title}: {self.window_title}" if self.window_title else p.title)
            # stays above the main window, closes with it (root may be a
            # frame: a program's area of a shared window, hosting.py)
            call("wm", "transient", f, self.root.winfo_toplevel())
            # Its window's own close button closes the panel, as in Qt (the
            # Windows menu opens it again); its dock button puts it back.
            call("wm", "protocol", f, "WM_DELETE_WINDOW", self.root.register(lambda n=p.name: self.close(n)))
            call("wm", "geometry", f, geometry)
            if p.rigid:   # its rows don't shrink sideways: neither does its window
                call("wm", "minsize", f, p.least_width() + p.min_extra(), 100)
            call("wm", "deiconify", f)
        except tk.TclError:
            call("wm", "forget", f)   # an ordinary frame again; the caller docks it
            return False
        p.floating = True
        p.show_bar(True)
        p.show_state()
        self._sync_open()
        return True

    def _unfloat(self, p: DockPanel) -> None:
        self.root.tk.call("wm", "forget", p.frame)
        p.floating = False
        p.show_state()

    # --- building the containers -----------------------------------------------
    def show(self) -> None:
        """(Re)build the containers for self.layout and put the docked panels
        in them."""
        if self.top is not None:
            self.top.destroy()   # its panels are let go, not destroyed (not its children)
        self.widgets, self.notebooks, self.corners = {}, {}, {}
        if self.layout is None:
            self.top = ttk.Frame(self.host, padding=20)
            if self.empty_text:
                ttk.Label(self.top, text=self.empty_text, justify=tk.LEFT).pack(anchor=tk.NW)
        else:
            self.top = self._build(self.host, self.layout)
        self.top.pack(fill=tk.BOTH, expand=True)
        for p in self.panels.values():
            if not p.floating:
                p.frame.lift()   # above the containers that show it
        self._sync_open()
        self.root.update_idletasks()
        self.on_layout()
        self.keep_min_widths()

    def _build(self, parent, node: dict):
        if not is_group(node):
            pw = ttk.PanedWindow(parent, orient=tk.HORIZONTAL if node["split"] == "h" else tk.VERTICAL)
            for child, weight in zip(node["children"], node["weights"]):
                w = self._build(pw, child)
                pw.add(w, weight=weight)
                if node["split"] == "h":
                    w.bind("<Configure>", self._schedule_keep, add="+")
            self.widgets[id(node)] = pw
            return pw
        holder = ttk.Frame(parent)
        self.widgets[id(node)] = holder
        names = node["tabs"]
        if len(names) == 1:
            p = self.panels[names[0]]
            p.show_bar(True)
            p.frame.pack(in_=holder, fill=tk.BOTH, expand=True)
            return holder
        holder.configure(padding=(6, 6, 6, 4))
        nb = ttk.Notebook(holder)
        nb.pack(fill=tk.BOTH, expand=True)
        for name in names:
            p = self.panels[name]
            p.show_bar(False)
            nb.add(p.frame, text=p.title)
        nb.select(self.panels[node["current"]].frame)
        nb.bind("<<NotebookTabChanged>>", lambda e, nb=nb, g=node: self._tab_changed(nb, g), add="+")
        nb.bind("<ButtonPress-1>", lambda e, nb=nb: self._tab_press(e, nb), add="+")
        nb.bind("<B1-Motion>", self._motion, add="+")
        nb.bind("<ButtonRelease-1>", self._release, add="+")
        nb.bind("<ButtonRelease-2>", lambda e, nb=nb: self._tab_middle_click(e, nb), add="+")
        # The tab row's float and close buttons (Qt puts them there too): for
        # the tab on show.
        corner = ttk.Frame(holder)
        buttons = (ttk.Button(corner, style="Dock.Toolbutton", image=self.icons["float"], takefocus=False,
                              command=lambda nb=nb: self._float_current(nb)),
                   ttk.Button(corner, style="Dock.Toolbutton", image=self.icons["close"], takefocus=False,
                              command=lambda nb=nb: self._close_current(nb)))
        buttons[0].pack(side=tk.LEFT)
        buttons[1].pack(side=tk.LEFT, padx=(2, 0))
        corner.place(relx=1.0, x=-6, y=6, anchor="ne")
        self.corners[id(node)] = buttons
        self.notebooks[id(node)] = nb
        return holder

    def _tab_changed(self, nb: ttk.Notebook, g: dict) -> None:
        p = self.panel_of(nb.select()) if nb.select() else None
        if p is not None and g["current"] != p.name:
            g["current"] = p.name
            self.on_change()   # the tab on show is saved too

    def _float_current(self, nb: ttk.Notebook) -> None:
        p = self.panel_of(nb.select())
        if p is not None:
            self.float(p.name)

    def _close_current(self, nb: ttk.Notebook) -> None:
        p = self.panel_of(nb.select())
        if p is not None:
            self.close(p.name)

    def _tab_middle_click(self, event, nb: ttk.Notebook) -> None:
        """A middle click on a tab closes it, as in web browsers."""
        try:
            p = self.panel_of(nb.tabs()[nb.index(f"@{event.x},{event.y}")])
        except (tk.TclError, IndexError):
            return   # not on a tab
        if p is not None:
            self.root.after_idle(lambda: self.close(p.name))   # its notebook is rebuilt

    # --- widths ---------------------------------------------------------------
    def need(self, node: dict, minimum: bool = False) -> int:
        """The width a part of the layout needs: what its rigid panels ask for
        (their scroll bar included even while hidden), or with minimum=True,
        for the window's smallest size, flex_min for the others too."""
        if is_group(node):
            panels = [self.panels[n] for n in node["tabs"]]
            rigid = [p.least_width() + p.min_extra() for p in panels if p.rigid]
            width = max(rigid, default=0)
            holder = self.widgets.get(id(node))
            if width and holder is not None:   # a notebook's borders and padding
                width += max(0, holder.winfo_reqwidth() - max(p.frame.winfo_reqwidth() for p in panels))
            # A panel alone shows its own title bar: never narrower than that,
            # or its title is cut off. (A window opened at its smallest size
            # gives the last part of a row only what's left.)
            bars = [p.bar.winfo_reqwidth() for p in panels if p.bar.winfo_manager()]
            width = max([width] + bars)
            if minimum and any(not p.rigid for p in panels):
                width = max(width, self.flex_min)
            return width
        parts = [self.need(c, minimum) for c in node["children"]]
        if node["split"] == "v":
            return max(parts)
        return sum(parts) + self._sash() * (len(parts) - 1)

    def min_width(self) -> int:
        return self.need(self.layout, minimum=True) if self.layout else self.flex_min

    def _sash(self) -> int:
        try:
            return int(ttk.Style(self.root).lookup("Sash", "sashthickness") or 5)
        except (tk.TclError, ValueError):
            return 5

    def _schedule_keep(self, _event=None) -> None:
        if self._keep_pending is None:
            self._keep_pending = self.root.after_idle(self.keep_min_widths)

    def keep_min_widths(self) -> None:
        """In every side-by-side split, give each part holding a rigid panel at
        least the width it needs, from the others' room. (Dragging a divider
        onto the tabs used to hide the right end of their rows, the installer's
        Browse… button first; README issue 38's neighbour.) Nothing moves when
        the window is too narrow for all of them."""
        self._keep_pending = None
        if self.layout is None:
            return
        for node in self._splits(self.layout):
            if node["split"] != "h":
                continue
            pw = self.widgets.get(id(node))
            try:
                kids = [pw.nametowidget(w) for w in pw.panes()]
                widths = [k.winfo_width() for k in kids]
                needs = [self.need(c) for c in node["children"]]
                room = sum(widths)
                if room <= len(kids) or sum(needs) > room:
                    continue
                gap = kids[1].winfo_x() - kids[0].winfo_x() - widths[0]   # the sash
                short = sum(max(0, n - w) for n, w in zip(needs, widths))
                if not short:
                    continue
                spare = [max(0, w - n) for n, w in zip(needs, widths)]
                total_spare = sum(spare)
                new = [max(n, w - (short * s // total_spare if total_spare else 0))
                       for n, w, s in zip(needs, widths, spare)]
                new[-1] += room - sum(new)   # rounding
                pos = 0
                for i in range(len(new) - 1):
                    pos += new[i]
                    pw.sashpos(i, pos)
                    pos += gap
            except tk.TclError:
                continue

    def _splits(self, node: dict):
        if not is_group(node):
            yield node
            for child in node["children"]:
                yield from self._splits(child)

    # --- dragging ----------------------------------------------------------------
    def _press(self, event, panel: DockPanel) -> None:
        self.drag = {"panel": panel, "x": event.x_root, "y": event.y_root, "moving": False}

    def _tab_press(self, event, nb: ttk.Notebook) -> None:
        try:
            index = nb.index(f"@{event.x},{event.y}")
        except tk.TclError:
            return   # not on a tab
        p = self.panel_of(nb.tabs()[index])
        if p is not None:
            self.drag = {"panel": p, "x": event.x_root, "y": event.y_root, "moving": False}

    def _motion(self, event) -> None:
        d = self.drag
        if not d:
            return
        p = d["panel"]
        if not d["moving"]:
            if abs(event.x_root - d["x"]) + abs(event.y_root - d["y"]) < self.THRESHOLD:
                return
            d["moving"] = True
            if p.floating:
                d["offset"] = (d["x"] - p.frame.winfo_rootx(), d["y"] - p.frame.winfo_rooty())
        if p.floating:   # a floating panel follows the pointer
            ox, oy = d["offset"]
            self.root.tk.call("wm", "geometry", p.frame, f"+{event.x_root - ox}+{event.y_root - oy}")
        d["target"] = self.target_at(event.x_root, event.y_root, p, float_only=bool(event.state & 0x4))
        self._show_outline(d["target"])

    def _release(self, event) -> None:
        d, self.drag = self.drag, None
        self._hide_outline()
        if not d or not d["moving"]:
            return
        target = self.target_at(event.x_root, event.y_root, d["panel"], float_only=bool(event.state & 0x4))
        # After this event: a drop rebuilds the containers, and the notebook
        # whose tab was dragged may be one of them.
        self.root.after_idle(lambda: self.drop(d["panel"].name, target, (event.x_root, event.y_root)))

    def drop(self, name: str, target, at: tuple[int, int]) -> None:
        """Carry out a drop (target as target_at gives it)."""
        p = self.panels[name]
        if target is None:
            return
        if target[0] == "float":
            if not p.floating:
                self.float(name, at=(at[0] - 40, at[1] - 10))
            else:
                self.on_change()   # moved: its new position is saved
            return
        _, anchor, zone, _rect = target
        self.dock(name, anchor, zone)

    def target_at(self, x: int, y: int, panel: DockPanel, float_only: bool = False):
        """What dropping `panel` at screen point (x, y) would do:
        ("float",), ("dock", anchor panel or None, zone, (x, y, w, h) to
        outline), or None (nothing: it's already there)."""
        if float_only:
            return ("float",)
        h = self.host
        hx, hy, hw, hh = h.winfo_rootx(), h.winfo_rooty(), h.winfo_width(), h.winfo_height()
        if not (self.root.winfo_viewable() and hx <= x < hx + hw and hy <= y < hy + hh):
            return ("float",)
        docked = panels_in(self.layout)
        alone = docked == [panel.name]
        edges = sorted(((x - hx, "left"), (hx + hw - 1 - x, "right"),
                        (y - hy, "top"), (hy + hh - 1 - y, "bottom")))
        if edges[0][0] < self.EDGE and docked and not alone:
            zone = edges[0][1]
            rect = {"left": (hx, hy, hw // 4, hh), "right": (hx + hw - hw // 4, hy, hw // 4, hh),
                    "top": (hx, hy, hw, hh // 4), "bottom": (hx, hy + hh - hh // 4, hw, hh // 4)}[zone]
            return ("dock", None, zone, rect)
        for g in groups_in(self.layout):
            w = self.widgets.get(id(g))
            gx, gy, gw, gh = w.winfo_rootx(), w.winfo_rooty(), w.winfo_width(), w.winfo_height()
            if not (gx <= x < gx + gw and gy <= y < gy + gh):
                continue
            zone = drop_zone((x - gx) / max(gw, 1), (y - gy) / max(gh, 1))
            others = [n for n in g["tabs"] if n != panel.name]
            if not others or (zone == "center" and panel.name in g["tabs"]):
                return None   # where it already is
            rect = {"center": (gx, gy, gw, gh), "left": (gx, gy, gw // 2, gh),
                    "right": (gx + gw - gw // 2, gy, gw // 2, gh), "top": (gx, gy, gw, gh // 2),
                    "bottom": (gx, gy + gh - gh // 2, gw, gh // 2)}[zone]
            return ("dock", others[0], zone, rect)
        return None

    def _show_outline(self, target) -> None:
        if not target or target[0] != "dock":
            self._hide_outline()
            return
        x, y, w, h = target[3]
        x -= self.root.winfo_rootx()
        y -= self.root.winfo_rooty()
        t = 3
        for bar, (bx, by, bw, bh) in zip(self.outline, ((x, y, w, t), (x, y + h - t, w, t),
                                                       (x, y, t, h), (x + w - t, y, t, h))):
            bar.place(x=bx, y=by, width=bw, height=bh)
            bar.lift()

    def _hide_outline(self) -> None:
        for bar in self.outline:
            bar.place_forget()

    # --- colors --------------------------------------------------------------------
    def paint(self, palette: dict) -> None:
        """Colors from the control panel's theme (it never writes its own)."""
        fg, bg = palette["fg"], palette["bg"]
        for p in self.panels.values():
            p.frame.configure(background=bg)
        for bar in self.outline:
            bar.configure(background=palette.get("accent", fg))
        # The float button: two windows, one over the other. The dock button: a
        # window with a block in its lower part, where the panel goes back to.
        # The close button: an x.
        f, d, c = self.icons["float"], self.icons["dock"], self.icons["close"]
        for img in (f, d, c):
            img.blank()

        def box(img, x0, y0, x1, y1):   # an outline, x1/y1 inclusive
            img.put(fg, to=(x0, y0, x1 + 1, y0 + 1))
            img.put(fg, to=(x0, y1, x1 + 1, y1 + 1))
            img.put(fg, to=(x0, y0, x0 + 1, y1 + 1))
            img.put(fg, to=(x1, y0, x1 + 1, y1 + 1))
        # The back window's edges where the front one doesn't cover them (no
        # background-colored pixels: they'd show on a highlighted button).
        f.put(fg, to=(4, 1, 14, 3))      # its title bar
        f.put(fg, to=(13, 1, 14, 10))    # right edge
        f.put(fg, to=(10, 9, 14, 10))    # the visible end of its bottom edge
        f.put(fg, to=(4, 1, 5, 4))       # the visible top of its left edge
        box(f, 0, 4, 9, 13)
        f.put(fg, to=(0, 4, 10, 6))
        box(d, 0, 1, 13, 13)
        d.put(fg, to=(0, 1, 14, 3))
        d.put(fg, to=(3, 8, 11, 12))
        for i in range(9):   # two strokes, 2 px wide, corner to corner
            c.put(fg, to=(2 + i, 2 + i, 4 + i, 3 + i))
            c.put(fg, to=(10 - i, 2 + i, 12 - i, 3 + i))
