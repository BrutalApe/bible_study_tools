"""
commands.py - run other programs from a window and show what they print.

    out = console(self)                                   # where the output goes
    job = run_command(self, ["git", "status"], out.write,
                      on_done=lambda code: status.set(f"Finished ({code})"))
    job.stop()                                            # the Stop button

The window keeps responding while the program runs: the program's output is
read on other threads and handed to the window's thread a few times a second
(widgets may only be touched from that thread).
"""

import io
import logging
import os
import queue
import re
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

from toolkit.blocks import AutoScrollbar, _place
from toolkit.files import write_text
from toolkit.themes import code_font, current

WINDOWS = sys.platform == "win32"

# Color and cursor codes ("\x1b[31m" = red) that programs print for terminals.
# A text box would show them as junk, so they're taken out.
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*(\x07|\x1b\\)|\x1b[@-Z\\-_]")


class Console:
    """A read-only output area. Use console() to make one.

    write(text, kind) adds text; kind is "out" (normal), "err" (in the
    theme's error color), "info" (grey, for your own notes such as
    "$ git status") or "ok" (the theme's success color). save(path) writes
    it all to a file.
    """

    def __init__(self, parent, height=12, max_lines=5000, timestamps=False):
        self.max_lines = max_lines
        self.timestamps = timestamps
        self._overwrite = False
        self._line_start = True
        self.frame = ttk.Frame(parent)
        self.text = tk.Text(self.frame, height=height, wrap="none", font=code_font(10),
                            state="disabled", undo=False)
        down = ttk.Scrollbar(self.frame, orient="vertical", command=self.text.yview)
        across = AutoScrollbar(self.frame, orient="horizontal", command=self.text.xview)
        self.text.configure(yscrollcommand=down.set, xscrollcommand=across.set)
        self.text.grid(row=0, column=0, sticky="nsew")
        down.grid(row=0, column=1, sticky="ns")
        across.grid(row=1, column=0, sticky="ew")
        self.frame.rowconfigure(0, weight=1)
        self.frame.columnconfigure(0, weight=1)
        self._paint()
        self.text.bind("<<ThemeChanged>>", lambda e: self._paint(), add="+")

    def _paint(self):
        colors = current()
        self.text.tag_configure("err", foreground=colors["error"])
        self.text.tag_configure("ok", foreground=colors["success"])
        self.text.tag_configure("info", foreground=colors["muted"])

    def write(self, text, kind="out"):
        """Add text at the end. Keeps the view at the bottom, unless the user
        has scrolled up to read something."""
        text = ANSI_RE.sub("", text)
        follow = self.text.yview()[1] >= 0.999
        self.text.configure(state="normal")
        tags = () if kind == "out" else (kind,)
        # "\r" without "\n" (progress counters) means: the next text writes
        # over this line. (Not cleared straight away, so it doesn't blink.)
        for piece in re.split(r"(\r\n|\r|\n)", text):
            if piece == "\r":
                self._overwrite = True
            elif piece in ("\n", "\r\n"):
                self._overwrite = False
                self.text.insert("end", "\n", tags)
                self._line_start = True
            elif piece:
                if self._overwrite:
                    self.text.delete("end-1c linestart", "end-1c")
                    self._overwrite = False
                    self._line_start = True
                if self._line_start and self.timestamps:
                    self.text.insert("end", self.stamp(), ("info",))
                self._line_start = False
                self.text.insert("end", piece, tags)
        lines = int(self.text.index("end-1c").split(".")[0])
        if lines > self.max_lines:            # keep it from growing forever
            self.text.delete("1.0", f"{lines - self.max_lines + 1}.0")
        self.text.configure(state="disabled")
        if follow:
            self.text.see("end")

    def stamp(self):
        """The time put before each line when timestamps is on. Override it
        for another format, e.g. with milliseconds for serial traffic:
            datetime.datetime.now().strftime("%H:%M:%S.%f")[:-3] + " "
        """
        return time.strftime("%H:%M:%S ")

    def clear(self):
        self._overwrite = False
        self._line_start = True
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")

    def get(self):
        return self.text.get("1.0", "end-1c")

    def save(self, path):
        """Write everything shown to a text file (safely: see files.py)."""
        write_text(path, self.get() + "\n")


def console(parent, height=12, max_lines=5000, timestamps=False, pack=True):
    """An output area for a program's output (or your own log). Returns a
    Console: out.write("text\\n"), out.write("failed\\n", "err"), out.clear(),
    out.save("log.txt").

    Lines aren't wrapped (a scroll bar appears for long ones), color codes
    are removed, and only the last max_lines lines are kept. timestamps=True
    starts each line with the time it arrived ("14:03:27 ").
    """
    out = Console(parent, height, max_lines, timestamps)
    _place(out.frame, pack, fill="both", expand=True)
    return out


class ConsoleLogHandler(logging.Handler):
    """Python logging messages into a Console; made by log_to_console()."""

    KINDS = {logging.ERROR: "err", logging.WARNING: "err", logging.INFO: "out",
             logging.DEBUG: "info"}

    def __init__(self, out, level=logging.INFO):
        super().__init__(level)
        self.out = out
        self.target = None              # the logger it's added to
        self.messages = queue.Queue()
        self.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        out.text.after(100, self._pump)

    def emit(self, record):
        # Any thread may log: the message waits here for the window's thread.
        try:
            kind = self.KINDS.get(record.levelno, "err" if record.levelno > logging.ERROR else "out")
            self.messages.put((self.format(record) + "\n", kind))
        except Exception:     # logging must never break the program that logs
            self.handleError(record)

    def _pump(self):
        try:
            while True:
                text, kind = self.messages.get_nowait()
                self.out.write(text, kind)
        except queue.Empty:
            pass
        except tk.TclError:   # the console is gone
            self.close()
            return
        if self.out.text.winfo_exists():
            self.out.text.after(100, self._pump)
        else:
            self.close()

    def close(self):
        if self.target is not None:
            self.target.removeHandler(self)
        super().close()


def log_to_console(out, logger=None, level=logging.INFO):
    """Show messages logged with Python's logging module in a Console, from
    any thread: warnings and errors in the error color, debug in grey.

        out = console(self, timestamps=True)
        log_to_console(out, logging.getLogger("serial"), logging.DEBUG)

    logger None means every logger (the root one). The handler takes itself
    off again when the console is closed. Returns the handler.
    """
    handler = ConsoleLogHandler(out, level)
    target = logger or logging.getLogger()
    if target.level == logging.NOTSET or target.level > level:
        target.setLevel(level)
    target.addHandler(handler)
    handler.target = target
    return handler


class Job:
    """A running program, returned by run_command()."""

    def __init__(self):
        self.process = None
        self.stopped = False

    @property
    def running(self):
        return self.process is not None and self.process.poll() is None

    def stop(self):
        """Stop the program and everything it started."""
        self.stopped = True
        if self.running:
            kill_tree(self.process)


def kill_tree(process):
    """Stop a process and the processes it started. (process.kill() alone
    stops only the first one: a script's children keep running.)"""
    try:
        if WINDOWS:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)],
                           capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        else:
            os.killpg(process.pid, signal.SIGTERM)
    except (OSError, subprocess.SubprocessError):
        try:
            process.kill()
        except OSError:
            pass


def run_command(widget, commands, on_output, on_done=None, cwd=None, env=None,
                input_file=None, output_file=None):
    """Run a program without freezing the window. Returns a Job (job.stop(),
    job.running).

    commands  one command, ["git", "status"], or a list of them,
              [["git", "fetch"], ["git", "status"]], run one after another,
              stopping at the first that fails
    on_output on_output(text, kind) with kind "out" or "err" - a Console's
              write fits exactly; "info" lines show each command before it runs
    on_done   on_done(exit_code) at the end: 0 = worked, None = stopped
    input_file  a file each command reads as its input (stdin), instead of
              nothing: a program that reads its data that way
    output_file a file each command's output (stdout) goes into, byte for
              byte, instead of on_output: a program that writes its result
              that way. It's written to output_file + ".part" and renamed
              only if the command worked, so a stopped or failed run never
              leaves something that looks complete. Messages (stderr) still
              go to on_output.

    Give commands as lists, not one string: then a file name with spaces
    or quotes in it is passed as it is, never read as more of the command.
    """
    if commands and isinstance(commands[0], str):
        commands = [commands]
    job = Job()
    messages = queue.Queue()

    def reader(stream, kind):
        # newline="" keeps "\r" as it is (text mode would turn it into "\n"),
        # and hands over a progress line each time it's rewritten.
        text = io.TextIOWrapper(stream, encoding="utf-8", errors="replace", newline="")
        for line in iter(text.readline, ""):
            messages.put((kind, line))
        text.close()

    def worker():
        code = 0
        for cmd in commands:
            if job.stopped:
                code = None
                break
            messages.put(("info", "$ " + subprocess.list2cmdline(cmd) + "\n"))
            options = {}
            if WINDOWS:   # no black console window; a group taskkill can stop
                options["creationflags"] = (subprocess.CREATE_NO_WINDOW
                                            | subprocess.CREATE_NEW_PROCESS_GROUP)
            else:         # its own group, so stop() reaches its children too
                options["start_new_session"] = True
            part = output_file + ".part" if output_file else None
            try:
                stdin = subprocess.DEVNULL
                stdin = open(input_file, "rb") if input_file else stdin
                stdout = open(part, "wb") if part else subprocess.PIPE
            except OSError as e:
                if input_file and stdin is not subprocess.DEVNULL:
                    stdin.close()
                messages.put(("err", f"Couldn't open {e.filename}: {e.strerror}\n"))
                code = 126
                break
            try:
                job.process = subprocess.Popen(
                    cmd, cwd=cwd, env=env, stdin=stdin,
                    stdout=stdout, stderr=subprocess.PIPE, **options)
            except OSError as e:
                messages.put(("err", f"Couldn't start {cmd[0]}: {e}\n"))
                code = 127
                break
            finally:
                for f in (stdin, stdout):     # the program has its own copies now
                    if hasattr(f, "close"):
                        f.close()
            threads = [threading.Thread(target=reader, args=(job.process.stderr, "err"),
                                        daemon=True)]
            if not part:
                threads.append(threading.Thread(target=reader, args=(job.process.stdout, "out"),
                                                daemon=True))
            for t in threads:
                t.start()
            code = job.process.wait()
            for t in threads:
                t.join()
            if part:
                try:
                    if code == 0 and not job.stopped:
                        os.replace(part, output_file)
                        messages.put(("info", f"Saved {output_file}\n"))
                    else:
                        os.remove(part)
                except OSError as e:
                    messages.put(("err", f"Couldn't save {output_file}: {e.strerror}\n"))
                    code = code or 1
            if job.stopped:
                code = None
                break
            if code != 0:
                break
        messages.put(("done", code))

    def pump():
        try:
            while True:
                kind, data = messages.get_nowait()
                if kind == "done":
                    if on_done:
                        on_done(data)
                    return
                on_output(data, kind)
        except queue.Empty:
            pass
        except tk.TclError:          # the window was closed meanwhile
            job.stop()
            return
        if widget.winfo_exists():
            widget.after(50, pump)
        else:
            job.stop()

    threading.Thread(target=worker, daemon=True).start()
    widget.after(50, pump)
    return job


def start_program(cmd, new_console=False, cwd=None):
    """Start a program and leave it running on its own (no output is
    collected), e.g. an editor or a terminal. new_console=True gives it a
    console window of its own on Windows. Returns the Popen."""
    options = {}
    if WINDOWS:
        options["creationflags"] = (subprocess.CREATE_NEW_CONSOLE if new_console
                                    else subprocess.DETACHED_PROCESS)
    else:
        options["start_new_session"] = True
    return subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                            **options)


# Terminal programs to open an interactive command in, most common first:
# each turns a command (a list) into the command that opens it in a new window.
TERMINALS = [
    ("gnome-terminal", lambda c: ["gnome-terminal", "--", *c]),
    ("ptyxis",         lambda c: ["ptyxis", "-x", shlex.join(c)]),
    ("konsole",        lambda c: ["konsole", "-e", *c]),
    ("xfce4-terminal", lambda c: ["xfce4-terminal", "-x", *c]),
    ("mate-terminal",  lambda c: ["mate-terminal", "-x", *c]),
    ("xterm",          lambda c: ["xterm", "-e", *c]),
]


def open_terminal(cmd, title="", cwd=None):
    """Run a command that talks to the user (a shell, an ssh session, a
    program that asks questions) in a terminal window of its own. Returns
    the terminal used, or None if none was found; OSError if it couldn't
    start. A program's output pane can't do this: it has no keyboard.

    Windows: Windows Terminal if installed (a tab called title), else a
    console window. Linux: the first of TERMINALS that's installed. macOS:
    Terminal.app. The window closes when the command ends; add something
    like "read" at the end if its last lines must stay readable.
    """
    if WINDOWS:
        wt = shutil.which("wt.exe")
        if wt:
            # "--" ends Windows Terminal's own options, so the command's
            # options aren't read as its own.
            start_program([wt, "new-tab", "--title", title or cmd[0], "--", *cmd], cwd=cwd)
            return "Windows Terminal"
        start_program(cmd, new_console=True, cwd=cwd)
        return "a console window"
    if sys.platform == "darwin":
        script = f'tell application "Terminal" to do script {_applescript_text(shlex.join(cmd))}'
        start_program(["osascript", "-e", script], cwd=cwd)
        return "Terminal"
    for name, build in TERMINALS:
        if shutil.which(name):
            start_program(build(list(cmd)), cwd=cwd)
            return name
    return None


def _applescript_text(text):
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def open_path(path):
    """Open a file, folder or web address with the program the system uses
    for it (a folder in the file manager, a PDF in its viewer, a URL in the
    browser). Raises OSError if that can't be started."""
    path = str(path)
    if path.startswith(("http://", "https://", "file:")):
        import webbrowser
        if not webbrowser.open(path):
            raise OSError(f"no browser to open {path}")
    elif WINDOWS:
        os.startfile(path)                       # noqa: the Windows way
    elif sys.platform == "darwin":
        start_program(["open", "--", path])
    else:
        start_program(["xdg-open", path])


def running_elevated():
    """True when running as root (Linux, macOS) or as an administrator
    (Windows). A window that starts other programs shouldn't: everything it
    starts would have full control of the computer too.

        if running_elevated():
            sys.exit("Please start this as your normal account")
    """
    if WINDOWS:
        try:
            import ctypes
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        except (AttributeError, OSError):
            return False
    return os.geteuid() == 0
