"""
app.py - the main window (ToolApp) and the base class for tools (ToolPanel).

A tool is a ToolPanel subclass. It builds its widgets in build() and never
creates its own Tk() window or calls mainloop(); ToolApp does that once, and
decides whether the tool sits in a tab or in its own window.

ToolApp is a guest of a host (hosting.py): a window of its own unless it's
given one, or an area of another program's window, such as IPRing's.
"""

import re
import tkinter as tk
from tkinter import ttk

from toolkit import themes
from toolkit.blocks import menu_bar, protect_dropdowns, show_error
from toolkit.hosting import WindowHost, bind_within, keys_inside, unbind_within
from toolkit.settings import Settings

# A program names its settings (settings=Settings("its_name"), or a path).
# Without that, they go in the user's settings folder under a name made from
# the window's title (settings_name), never next to the toolkit: there's one
# toolkit for every program. Tests set SETTINGS_FILE to a path instead.
SETTINGS_FILE = None


def settings_name(title):
    """A settings folder name from a window title: "Sample tools" -> "sample_tools"."""
    return re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_") or "toolapp"


class ToolPanel(ttk.Frame):
    """Base class for every tool. Override title and build(); the rest is
    optional."""

    title = "Untitled tool"

    def __init__(self, parent, app):
        super().__init__(parent, padding=8)
        self.app = app          # the ToolApp: settings, actions, other tools
        self.build()
        self.on_theme(themes.current())

    # ---- override these -------------------------------------------------

    @classmethod
    def register(cls, app):
        """Called once when the program starts, before any tool opens.
        Add right-click actions here with app.add_action(...)."""

    def build(self):
        """Create the tool's widgets inside self."""

    def on_show(self):
        """Called when the tool's tab is selected or its window opens."""

    def save_state(self):
        """Return a dict of anything worth keeping when the tool moves
        between a tab and a window (typed text, choices, results)."""
        return {}

    def load_state(self, state):
        """Restore what save_state() returned."""

    def on_close(self):
        """Called just before the tool is closed (not when it only moves
        between a tab and a window). Return False to keep it open, e.g. when
        the user cancels saving their work."""

    def on_theme(self, colors):
        """Called after build() and whenever the color theme changes.
        colors is the theme's palette (see toolkit/themes.py). Only needed if
        the tool colors something itself, e.g. table row tags."""

    # ---- helpers for tools ----------------------------------------------

    def bind_key(self, sequence, func):
        """Bind a keyboard shortcut (e.g. "<Control-f>") that only works while
        this tool is the one on screen. func gets no arguments."""
        def shown():
            return self.winfo_exists() and self.winfo_ismapped()
        if keys_inside(self, self.app.area):
            # A tab: through the app's host, so that in a window shared with
            # other programs (IPRing) it acts only while the keyboard is in
            # this program's area, and still does when that area floats in
            # a window of its own. Removed again when the tool closes.
            binding = bind_within(self.app.area, sequence, func, when=shown)
            self.app.host.bindings.append(binding)

            def forget(event):
                if event.widget is self and binding in self.app.host.bindings:
                    self.app.host.bindings.remove(binding)
                    unbind_within(binding)
            self.bind("<Destroy>", forget, add="+")
            return

        def handler(_event):           # a tool in a window of its own
            if shown():
                func()
                return "break"
        self.winfo_toplevel().bind(sequence, handler, add="+")


class ToolApp:
    """The main window: a tab per open tool, a Tools menu to open more, and
    shared services (settings, right-click actions, messages between tools)."""

    def __init__(self, title, tools, size="1200x800", menu_items=(), host=None,
                 settings=None):
        """tools: the ToolPanel classes for the Tools menu. menu_items: extra
        Tools menu items, in popup_menu() form, e.g. [("Setup...", open_setup)].
        host: where to build it (hosting.py); a window of its own if None.
        settings: its settings (toolkit.settings.Settings); if None, the user's
        settings folder, named from the title (settings_name)."""
        self.tools = list(tools)
        self.menu_items = list(menu_items)
        self.title = title
        self.host = host if host is not None else WindowHost()
        self.host.attach(self)
        self.area = self.host.area              # everything is built in here
        self.root = self.area.winfo_toplevel()  # the window it's in (its own, or shared)
        self.host.set_title(title)
        width, height = (int(n) for n in size.lower().split("x"))
        self.host.default_size(width, height)
        self.host.set_min_size(700, 450)
        protect_dropdowns(self.root)   # the mouse wheel scrolls, not changes choices

        # (SETTINGS_FILE read now, not when the module loaded: tests point it elsewhere)
        if settings is None:
            settings = Settings(path=SETTINGS_FILE) if SETTINGS_FILE else Settings(settings_name(title))
        self.settings = settings
        # Where the window was last time, and whether it was maximized
        # (fitted to this screen; default_size the first time).
        self.host.restore_window(self.settings.get("window"))
        self.host.initial_theme(self.settings.get("theme", themes.DEFAULT_THEME))
        self._subscribers = {}
        self._actions = {}                      # kind -> [action dicts]
        self.panels = []                        # every open tool, tab or window

        self.notebook = ttk.Notebook(self.area)
        self.notebook.pack(fill="both", expand=True)
        self.notebook.bind("<<NotebookTabChanged>>", self._tab_changed)
        self._build_menu()

        for tool in self.tools:
            tool.register(self)

    # ---- opening and moving tools ----------------------------------------

    def open_tab(self, tool_class, state=None, select=True):
        panel = tool_class(self.notebook, self)
        if state:
            panel.load_state(state)
        self.notebook.add(panel, text=tool_class.title)
        if select:
            self.notebook.select(panel)
        self.panels.append(panel)
        self._fit_area()
        return panel

    def set_panel_title(self, panel, text):
        """Change the text on a tool's tab, or its window title."""
        if panel.master is self.notebook:
            if str(panel) in self.notebook.tabs():   # not yet added while opening
                self.notebook.tab(panel, text=text)
        else:
            panel.winfo_toplevel().title(text)

    def open_window(self, tool_class, state=None):
        win = tk.Toplevel(self.root)
        win.title(tool_class.title)
        win.geometry("1000x700")
        themes.style_window(win)
        panel = tool_class(win, self)
        if state:
            panel.load_state(state)
        panel.pack(fill="both", expand=True)
        self.panels.append(panel)
        self._fit_min_size(win)

        menu_bar(win, [("Window", [
            ("Move into main window", lambda: self._window_to_tab(win, panel)),
            ("Close", lambda: self._close_window(win, panel))])], before=panel)
        win.protocol("WM_DELETE_WINDOW", lambda: self._close_window(win, panel))
        panel.on_show()
        return panel

    def _fit_area(self):
        """As _fit_min_size, for the main area: the host sets the window's
        smallest size (a shared window's is its owner's to decide)."""
        if not self.area.winfo_exists():
            return
        self.area.update_idletasks()
        old_w, old_h = self.host.min_size
        self.host.set_min_size(max(old_w, self.area.winfo_reqwidth()),
                               max(old_h, self.area.winfo_reqheight()))

    @staticmethod
    def _fit_min_size(window):
        """Don't let the window get smaller than its tools need, or they get
        squeezed until parts vanish or are cut off. (Never more than the
        screen, though: then the tools have to cope.)"""
        window.update_idletasks()
        old_w, old_h = window.minsize()
        need_w = min(window.winfo_reqwidth(), window.winfo_screenwidth() - 40)
        need_h = min(window.winfo_reqheight(), window.winfo_screenheight() - 100)
        window.minsize(max(old_w, need_w), max(old_h, need_h))

    def show_tool(self, tool_class, bring_forward=True):
        """Return the most recently opened copy of a tool, opening it as a tab
        if none is open. With bring_forward=False the user stays where they
        are (a new tab opens in the background)."""
        for panel in reversed(self.panels):
            if type(panel) is tool_class and panel.winfo_exists():
                if bring_forward:
                    self.bring_to_front(panel)
                return panel
        return self.open_tab(tool_class, select=bring_forward)

    def bring_to_front(self, panel):
        if panel.master is self.notebook:
            self.notebook.select(panel)
            self.root.lift()
        else:
            win = panel.winfo_toplevel()
            win.deiconify()
            win.lift()
            win.focus_force()

    def current_panel(self):
        tab = self.notebook.select()
        return self.notebook.nametowidget(tab) if tab else None

    def tab_to_window(self):
        """Move the selected tab into its own window."""
        panel = self.current_panel()
        if panel:
            state = panel.save_state()
            self.close_tab(panel, moving=True)
            self.open_window(type(panel), state)

    def close_tab(self, panel=None, moving=False):
        """Close a tab (the selected one if panel is None). Returns False if
        the tool asked to stay open. moving=True: it's only moving to a
        window, so the tool isn't asked (nothing is lost)."""
        panel = panel or self.current_panel()
        if not panel:
            return False
        if not moving and panel.on_close() is False:
            return False
        self.notebook.forget(panel)
        self._forget(panel)
        panel.destroy()
        return True

    def _window_to_tab(self, win, panel):
        state = panel.save_state()
        self._close_window(win, panel, moving=True)
        self.open_tab(type(panel), state)

    def _close_window(self, win, panel, moving=False):
        if not moving and panel.on_close() is False:
            return False
        self._forget(panel)
        win.destroy()
        return True

    def _forget(self, panel):
        if panel in self.panels:
            self.panels.remove(panel)

    # ---- color theme ----------------------------------------------------

    def set_theme(self, name):
        """Switch every window and tool to a theme, and remember it. (The
        host switches it: in a shared window, every program changes.)"""
        self.host.set_theme(name)

    def on_theme(self, colors):
        """The theme changed (here, or by the host)."""
        self.settings["theme"] = self.host.theme_state(self.settings.get("theme"))
        self._theme_var.set(themes.current_name())
        for panel in list(self.panels):
            if panel.winfo_exists():
                panel.on_theme(colors)

    # ---- right-click actions shared between tools -------------------------

    def add_action(self, kind, label, func, when=None, owner=None, submenu=False):
        """Offer an action on every right-click menu for things of this kind.

        kind     a name for the kind of thing, e.g. "tag" or "order"
        func     func(item) does the action; item is whatever the menu was for
        when     optional when(item) -> True/False: only offer it when True
        owner    the tool class that added it; that tool's own menus skip it
        submenu  True if func(item) instead returns menu items, shown as a
                 sub-menu (e.g. "Color" with a list of colors)

            app.add_action("order", "Open in Invoices", open_invoice,
                           when=has_invoice, owner=InvoicesPanel)
        """
        self._actions.setdefault(kind, []).append(
            {"label": label, "func": func, "when": when, "owner": owner,
             "submenu": submenu})

    def actions_for(self, kind, item, exclude=None):
        """Menu items [(label, function), ...] for one item, ready for
        toolkit.blocks.popup_menu(). exclude is the tool class asking, so it
        doesn't list its own actions."""
        items = []
        for action in self._actions.get(kind, []):
            if exclude is not None and action["owner"] is exclude:
                continue
            if action["when"] and not action["when"](item):
                continue
            if action["submenu"]:
                items.append((action["label"], action["func"](item)))
            else:
                items.append((action["label"], lambda a=action: a["func"](item)))
        return items

    # ---- messages between tools ----------------------------------------

    def subscribe(self, message, func):
        """Call func(**data) whenever any tool publishes this message."""
        self._subscribers.setdefault(message, []).append(func)

    def publish(self, message, **data):
        """Send a message to every tool that subscribed to it."""
        for func in list(self._subscribers.get(message, [])):
            try:
                func(**data)
            except tk.TclError:          # subscriber's widgets were closed
                self._subscribers[message].remove(func)
        # A tool may have rebuilt itself bigger (e.g. once its data arrived).
        self._fit_area()

    # ---- settings (saved to settings.json) ------------------------------

    def save_settings(self):
        """Save the settings now. Raises OSError if they couldn't be."""
        if not self.settings.save():
            raise OSError(f"couldn't write {self.settings.path}")

    # ---- menu and events -------------------------------------------------

    def _build_menu(self):
        tools = [(tool.title, [("Open as tab", lambda t=tool: self.open_tab(t)),
                               ("Open in window", lambda t=tool: self.open_window(t))])
                 for tool in self.tools]
        self._theme_var = tk.StringVar(value=themes.current_name())
        menu_bar(self.area, [
            ("Tools", tools + [None, *self.menu_items,
                               *([None] if self.menu_items else []), ("Exit", self.quit)]),
            ("Tab", [("Move tab to its own window", self.tab_to_window),
                     ("Close tab", self.close_tab, {"shortcut": "Ctrl+W"})]),
            ("Theme", [(name, lambda n=name: self.set_theme(n),
                        {"choice": (self._theme_var, name)})
                       for name in themes.THEME_NAMES]),
        ], before=self.notebook)
        self.host.bind_key("<Control-w>", self.close_tab)

    def _tab_changed(self, _event):
        panel = self.current_panel()
        if panel:
            panel.on_show()
            self._fit_area()

    def quit(self):
        """Tools > Exit: close as if the window were closed. Returns False
        if a tool kept it open."""
        return self.host.request_close()

    def close(self):
        """The host's question: close? Each tool may say no (e.g. the user
        cancelled saving notes)."""
        for panel in list(self.panels):
            if panel.on_close() is False:
                return False
        self.settings["window"] = self.host.window_state(self.settings.get("window"))
        self.settings["theme"] = self.host.theme_state(self.settings.get("theme"))
        try:
            self.save_settings()
        except OSError as e:              # still close: settings are only preferences
            show_error(f"Couldn't save your settings (theme, tool choices):\n{e}")
        self.host.closed()
        return True

    def run(self):
        self.root.mainloop()
