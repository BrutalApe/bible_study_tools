"""
hosting.py - a program's window built into a place it's given (its host).

A program built this way runs on its own, in a window of its own
(WindowHost), or inside another program that gives it an area of its own
window (Host): IPRing, the master window, hosts the other GUIs like this.
Tk allows one Tk() per program, so a program that makes its own can't be
hosted; one that asks its host for everything to do with the window can.

The program's side (a "guest"): a class that builds itself into host.area,
and asks the host, never the window, for anything to do with the window:

    class MyGui:
        title = "My program"

        def __init__(self, host):
            self.host = host
            host.attach(self)                    # first: the host knows its guest
            host.set_title(self.title)
            host.initial_theme(settings.get("theme", themes.DEFAULT_THEME))
            host.default_size(1200, 800)         # a window of its own, the first time
            host.restore_window(settings.get("window"))
            ...build into host.area...
            host.set_min_size(900, 600)
            host.bind_key("<Control-s>", self.save)

        def close(self):
            # The user (or the host) is closing it. Ask what needs asking;
            # return False to stay open. Otherwise stop timers and threads,
            # save, and call host.closed() once finished (now or later, as
            # when a worker thread has to end first). The host then removes
            # the area: don't destroy it yourself.
            settings["window"] = self.host.window_state(settings.get("window"))
            settings["theme"] = self.host.theme_state(settings.get("theme"))
            save(settings)
            self.host.closed()

        def on_theme(self, colors):
            # The theme changed (from your Theme menu, through
            # host.set_theme(name), or the host's own): recolor what you
            # color yourself.
            ...

    def hosted_gui(host):
        # What a hosting program calls, after loading the file by its path.
        return MyGui(host)

    if __name__ == "__main__":
        gui = MyGui(WindowHost(class_name="MyGui"))
        gui.host.run()

The host's side: Host below is a guest's place in a window shared with
others (what IPRing gives each program), and WindowHost a window of its
own. A hosting program subclasses Host and overrides its hooks
(title_changed, min_size_changed, theme_changed, on_closed). GuestProgram,
at the end, loads a program from its file, refuses one whose module names
clash with another's, notices when its source changes, and unloads it again
so that it can be loaded afresh (IPRing's reload).
"""

import importlib
import os
import sys
import tkinter as tk
from pathlib import Path

from toolkit import themes
from toolkit.blocks import fit_window, restore_window, window_state


def is_inside(widget, area) -> bool:
    """Whether widget is area or anything inside it (by Tk's path names,
    which also covers a docked panel floating in a window of its own)."""
    path, top = str(widget), str(area)
    return path == top or top == "." or path.startswith(top + ".")


def keys_inside(widget, area) -> bool:
    """Whether keys typed in widget belong to area: it's inside area, and
    not in a separate window of its own (a dialog, a tool's tk.Toplevel)
    that merely has a path name inside area. A docked panel floating in a
    window of its own (dock.py) is a frame, not a Toplevel: it still counts."""
    if not is_inside(widget, area):
        return False
    try:
        w = widget if not isinstance(widget, str) else area.nametowidget(widget)
        while w is not None and str(w) != str(area):
            if isinstance(w, (tk.Toplevel, tk.Menu)):
                return False
            w = w.master
    except (KeyError, tk.TclError):     # a widget tkinter didn't make (a menu's clone)
        return False
    return True


def bind_within(area, sequence, func, when=None):
    """A keyboard shortcut for one program's area of a window: it acts
    only while the keyboard is in that area (or on the area's window itself,
    where no program's widget has it), and when() is true if given. func
    gets no arguments. Returns what unbind_within takes.

    Bound on Tk's "all" tag, not on the window: a part of the area that is
    floating in a window of its own (a movable panel, dock.py, or a whole
    program floated in IPRing) is a window of its own to Tk, so its keys
    never reach a binding on the main window."""
    window = area.winfo_toplevel()

    def handler(event):
        try:
            if not area.winfo_exists():
                return None
        except tk.TclError:              # its whole Tk is gone
            return None
        if when is not None and not when():
            return None
        if event.widget is window or keys_inside(event.widget, area):
            func()
            return "break"
        return None
    funcid = area.bind_all(sequence, handler, add="+")
    return (area, sequence, funcid)


def unbind_within(binding):
    """Remove one shortcut bind_within made, leaving any others for the same
    keys. (tkinter's unbind removes them all before Python 3.13.) The
    Python function behind it is freed too: a program unloaded and loaded
    again (IPRing's reload) leaves nothing behind."""
    area, sequence, funcid = binding
    try:
        script = area.tk.call("bind", "all", sequence)
        kept = "\n".join(line for line in str(script).split("\n") if funcid not in line)
        area.tk.call("bind", "all", sequence, kept)
    except tk.TclError:                 # Tk already gone
        return
    # The Tcl command that calls the Python function. Newer tkinters
    # (3.12.3 on) also list it on the main window, to delete when that's
    # destroyed: take it off that list too, or destroying the window fails
    # ("can't delete Tcl command") and leaves it half closed.
    for owner in (area._root(), area):
        commands = getattr(owner, "_tclCommands", None)
        if commands and funcid in commands:
            commands.remove(funcid)
    try:
        area.tk.deletecommand(funcid)
    except tk.TclError:
        pass


class Host:
    """A guest's area in a window it shares with others. Window-wide things
    (its title, size, position, the theme) are the window owner's: these
    only record what the guest asked for, and call hooks a hosting program
    overrides to act on it."""

    def __init__(self, area):
        self.area = area                    # build the program in here
        self.guest = None
        self.title = ""
        self.min_size = (0, 0)
        self.is_closed = False
        self.bindings = []                  # its shortcuts (bind_within), freed when it closes

    # ---- what a guest calls ------------------------------------------------

    def attach(self, guest):
        self.guest = guest

    def set_title(self, text):
        self.title = text
        self.title_changed(text)

    def set_min_size(self, width, height):
        """The smallest the guest's area can be without cutting things off."""
        self.min_size = (int(width), int(height))
        self.min_size_changed(self.min_size)

    def default_size(self, width, height):
        """The size for a window of its own the first time (no saved position)."""

    def restore_window(self, saved):
        """Put a window of its own back where it was (window_state's dict)."""

    def window_state(self, saved):
        """What to save as the guest's window position. A shared window's
        place isn't the guest's: keep what it saved when on its own."""
        return saved

    def initial_theme(self, name):
        """The guest's saved theme, when it starts. A shared window keeps
        its own."""

    def theme_state(self, saved):
        """What to save as the guest's theme (as window_state)."""
        return saved

    def set_theme(self, name):
        """Switch to a theme (a guest's Theme menu). Every program in the
        window changes with it: Tk's styles are shared."""
        colors = themes.apply_theme(self.area.winfo_toplevel(), name)
        self.theme_changed(colors)
        return colors

    def bind_key(self, sequence, func, when=None):
        """A shortcut that acts while the keyboard is in the guest's area
        (and when() is true, if given)."""
        self.bindings.append(bind_within(self.area, sequence, func, when))

    def release_keys(self):
        """Remove the guest's shortcuts (done for you when it has closed)."""
        for binding in self.bindings:
            unbind_within(binding)
        self.bindings = []

    def request_close(self):
        """Close the guest as if its window were closed (File > Exit, the
        window's x). Returns False if the guest stayed open."""
        if self.is_closed or self.guest is None:
            return True
        return self.guest.close() is not False

    def closed(self):
        """The guest has finished closing."""
        if not self.is_closed:
            self.is_closed = True
            self.release_keys()
            self.on_closed()

    # ---- hooks for a hosting program ----------------------------------------

    def title_changed(self, text):
        pass

    def min_size_changed(self, size):
        pass

    def theme_changed(self, colors):
        """After set_theme. A hosting program tells every guest; this one
        tells its own."""
        if self.guest is not None:
            self.guest.on_theme(colors)

    def on_closed(self):
        """Remove the guest's area (the hosting program decides how)."""
        if self.area.winfo_exists():
            self.area.destroy()


class WindowHost(Host):
    """A window of the guest's own: a new Tk() unless one is given (tests
    give theirs). Its x closes the guest (which may say no)."""

    def __init__(self, window=None, class_name="Tk"):
        super().__init__(window if window is not None else tk.Tk(className=class_name))
        self.area.protocol("WM_DELETE_WINDOW", self.request_close)

    @property
    def window(self):
        return self.area

    def title_changed(self, text):
        self.window.title(text)

    def min_size_changed(self, size):
        # Never more than the screen: then the program has to cope.
        w = self.window
        w.minsize(min(size[0], w.winfo_screenwidth() - 40),
                  min(size[1], w.winfo_screenheight() - 100))

    def default_size(self, width, height):
        fit_window(self.window, width, height)

    def restore_window(self, saved):
        restore_window(self.window, saved)

    def window_state(self, saved):
        return window_state(self.window, saved)

    def initial_theme(self, name):
        themes.apply_theme(self.window, name)

    def theme_state(self, saved):
        return themes.current_name()

    # bind_key: as Host's. The whole window is the guest's, so its keys
    # act anywhere in it, its floating panels too, but not in its dialogs
    # and other windows of their own.

    def on_closed(self):
        try:
            self.window.update_idletasks()   # pending redraws, before Tk is gone
            self.window.destroy()
        except tk.TclError:
            pass

    def run(self):
        self.window.mainloop()


# ---- loading a program by its file (the hosting program's side) ------------
#
# IPRing loads each program it hosts from the file the user picked: the file
# is imported as a module and its hosted_gui(host) called. All of them share
# one Python, and Python loads each module name once per process, so two
# programs with a module of the same name (both had a transport.py) would
# share whichever was loaded first, and one of them would run the other's
# code. GuestProgram finds such clashes before anything is loaded, and can
# unload a program's modules again so that it's loaded afresh (a reload
# after its source changed).

# Folders a program has that it never imports: its tests (IPRing's own
# tests, and every other program's, are folders called tests too).
NOT_IMPORTED = {"tests", "test", "__pycache__"}
SHARED = "toolkit"           # one copy for every program: never a clash, never unloaded


class ProgramError(Exception):
    """A program that can't be hosted; the message is for the user."""


class ModuleClash(ProgramError):
    """A program has a module with the same name as one already loaded."""


def program_module(path):
    """(folder, module name) to import a program's file by: its own folder
    and file name, or, for a file in a package (a folder with __init__.py,
    like sample_gui/sample_app/main.py), the folder above the package and
    the dotted name (sample_app.main), so its relative imports work."""
    path = Path(path).resolve()
    folder, parts = path.parent, [path.stem]
    while (folder / "__init__.py").is_file() and folder.parent != folder:
        parts.insert(0, folder.name)
        folder = folder.parent
    return folder, ".".join(parts)


def importable_names(folder):
    """{name: path} of what `import name` finds in folder: each .py file
    and each package (a folder with __init__.py), but not its tests."""
    names = {}
    try:
        entries = sorted(Path(folder).iterdir())
    except OSError:
        return names
    for entry in entries:
        if entry.name in NOT_IMPORTED or entry.name.startswith("."):
            continue
        if entry.is_dir() and (entry / "__init__.py").is_file():
            names[entry.name] = entry.resolve()      # a package wins over a .py file
        elif entry.suffix == ".py" and entry.is_file() and entry.stem.isidentifier():
            names.setdefault(entry.stem, entry.resolve())
    return names


def module_location(module):
    """Where a loaded module came from, as importable_names says it: its
    file, or its package's folder. None for one built into Python."""
    file = getattr(module, "__file__", None)
    if file is None:
        paths = list(getattr(module, "__path__", []) or [])
        return Path(paths[0]).resolve() if paths else None
    file = Path(file).resolve()
    return file.parent if file.name == "__init__.py" else file


def _same(a, b):
    try:
        return a is not None and b is not None and os.path.samefile(a, b)
    except OSError:
        return a == b


class GuestProgram:
    """One program a hosting program loads from its file.

        program = GuestProgram(path)
        program.load(others)           # raises ProgramError (ModuleClash too)
        guest = program.module.hosted_gui(host)
        ...
        program.changed_files()        # its source changed since it loaded?
        program.unload(others)         # its modules forgotten: load() again reads them afresh

    `others` are the other GuestPrograms loaded: their modules' names must
    differ from this one's (the same file shared is fine)."""

    def __init__(self, path):
        self.path = Path(path).resolve()
        self.root, self.module_name = program_module(self.path)
        self.module = None
        self.folders = [self.root]       # where its modules come from
        self.added_paths = []            # sys.path entries it needed (ours and its own)
        self.files = {}                  # Path -> modification time when loaded

    # ---- what it imports ---------------------------------------------------

    def names(self):
        """{name: path} of every module the program can import from its
        folders (more once loaded: folders it adds to sys.path itself)."""
        names = {}
        for folder in self.folders:
            for name, where in importable_names(folder).items():
                names.setdefault(name, where)
        return names

    def clashes(self, others=(), loaded=None):
        """What would go wrong loading it now: a list of sentences, [] if
        nothing. loaded: the module names to check against (default: all
        loaded now)."""
        problems = []
        for name, where in sorted(self.names().items()):
            if name == SHARED:
                problem = self._toolkit_problem(where)
                if problem:
                    problems.append(problem)
                continue
            for other in others:
                if other is self:
                    continue
                theirs = other.names().get(name)
                if theirs is not None and not _same(theirs, where):
                    problems.append(f"{name} ({where}) has the same name as {theirs}, "
                                    f"which {other.path.name} uses")
                    break
            else:
                module = sys.modules.get(name) if loaded is None or name in loaded else None
                if module is not None:
                    there = module_location(module)
                    if not _same(there, where):
                        problems.append(f"{name} ({where}) has the same name as a module already "
                                        f"loaded from {there or 'Python itself'}")
        return problems

    @staticmethod
    def _toolkit_problem(where):
        """A toolkit/ folder of the program's own is fine if it's only the
        stand-in (it finds the shared one); a copy of the toolkit's files is
        a clash: the program would get the shared toolkit, not its copy."""
        if not (Path(where) / "blocks.py").is_file():
            return ""
        loaded = sys.modules.get(SHARED)
        paths = [Path(p) for p in getattr(loaded, "__path__", [])] if loaded else []
        if not paths or any(_same(p, where) for p in paths):
            return ""
        return (f"it has its own copy of the toolkit ({where}); every program here uses the shared "
                f"one ({paths[0]}). Replace its toolkit folder with the stand-in "
                "(sample_gui/toolkit/__init__.py)")

    # ---- loading and unloading ----------------------------------------------

    def load(self, others=()):
        """Import the program's file. Raises ProgramError, with nothing
        left loaded, if it can't be: a missing file, a module name clash,
        or an error while importing it (its message says which)."""
        if not self.path.is_file():
            raise ProgramError(f"{self.path} doesn't exist (any more)")
        problems = self.clashes(others)
        if problems:
            raise ModuleClash(self._clash_message(problems))
        before_paths = list(sys.path)
        before_modules = set(sys.modules)
        if str(self.root) not in sys.path:
            sys.path.insert(0, str(self.root))
        importlib.invalidate_caches()        # files added since the last import
        try:
            self.module = importlib.import_module(self.module_name)
        except BaseException as e:           # SystemExit from a script too
            self._forget(before_modules, before_paths)
            raise ProgramError(f"{self.path.name} couldn't be loaded: {type(e).__name__}: {e}") from e
        # Folders the program put on sys.path itself (ostest_runner adds its
        # parent folder) hold its modules too: check those names as well.
        # (Its own folder is one of them, unless it was there already.)
        self.added_paths = [p for p in dict.fromkeys(sys.path) if p not in before_paths]
        for p in self.added_paths:
            folder = Path(p).resolve()
            if folder.is_dir() and not any(_same(folder, f) for f in self.folders):
                self.folders.append(folder)
        problems = self.clashes(others, loaded=before_modules)
        if problems:
            self._forget(before_modules, before_paths)
            raise ModuleClash(self._clash_message(problems))
        self.mark_seen()
        if not callable(getattr(self.module, "hosted_gui", None)):
            self._forget(before_modules, before_paths)
            raise ProgramError(f"{self.path.name} has no hosted_gui(host) function, so it can't be "
                               "built into another program's window (see the toolkit's hosting.py)")
        return self.module

    def _clash_message(self, problems):
        return (f"{self.path.name} can't be added: Python loads each module name once, so it would "
                "run another program's module instead of its own.\n\n" + "\n".join(
                    f"- {p}" for p in problems) +
                "\n\nRename the module in one of the programs (as ostest_runner's transport.py "
                "became ostest_transport.py).")

    def _forget(self, before_modules, before_paths):
        for name in [n for n in sys.modules if n not in before_modules]:
            if name.split(".")[0] != SHARED:
                del sys.modules[name]
        sys.path[:] = [p for p in sys.path if p in before_paths]
        self.module = None
        self.folders = [self.root]
        self.added_paths = []

    def own_modules(self):
        """The names in sys.modules that are this program's (from its folders)."""
        names = self.names()
        own = []
        for name, module in list(sys.modules.items()):
            top = name.split(".")[0]
            if top == SHARED or top not in names:
                continue
            there = module_location(sys.modules.get(top)) if top in sys.modules else None
            if there is None or _same(there, names[top]):
                own.append(name)
        return own

    def unload(self, others=()):
        """Forget the program's modules, and the sys.path entries no other
        program needs, so that load() reads its files afresh. Its window
        must be closed first: what it built keeps using the old code."""
        for name in self.own_modules():
            sys.modules.pop(name, None)
        # Only the entries load() added, and only if no other program's
        # modules are found through them.
        needed = [f for other in others if other is not self for f in other.folders]
        sys.path[:] = [p for p in sys.path if p not in self.added_paths
                       or any(_same(p, f) for f in needed)]
        importlib.invalidate_caches()
        self.module = None
        self.folders = [self.root]
        self.added_paths = []

    # ---- noticing a change --------------------------------------------------

    def source_files(self):
        """Its file and every file of its modules loaded now."""
        files = {self.path}
        for name in self.own_modules():
            file = getattr(sys.modules.get(name), "__file__", None)
            if file and file.endswith(".py"):
                files.add(Path(file).resolve())
        return files

    def mark_seen(self):
        """Remember the files as they are now: changed_files() reports changes after this."""
        self.files = {f: _mtime(f) for f in self.source_files()}

    def changed_files(self):
        """Files changed (or removed) since it was loaded, or since mark_seen()."""
        return sorted(f for f, seen in self.files.items() if _mtime(f) != seen)


def _mtime(path):
    try:
        return os.stat(path).st_mtime_ns
    except OSError:
        return None
