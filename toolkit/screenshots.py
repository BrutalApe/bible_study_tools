"""
screenshots.py - save a picture of a window, to look at how it came out.

    from toolkit.screenshots import save_window
    save_window(root, "shots/main.png")

On Windows (and macOS) it uses Pillow's ImageGrab (py -m pip install
pillow); on Linux the `scrot` program. Only the window's own rectangle of the
screen is saved, so keep other windows off it.

To picture every tab of the demo at a few sizes:

    py -m toolkit.screenshots shots
"""

import shutil
import subprocess
import sys
import time
from pathlib import Path


def can_capture():
    """True if this computer has what save_window() needs."""
    if sys.platform.startswith("linux"):
        return shutil.which("scrot") is not None
    try:
        from PIL import ImageGrab  # noqa: F401
        return True
    except ImportError:
        return False


def save_window(window, path):
    """Save the window as it is on screen now to path (a .png)."""
    window.update()
    time.sleep(0.3)            # let the screen finish drawing
    window.update()
    x, y = window.winfo_rootx(), window.winfo_rooty()
    w, h = window.winfo_width(), window.winfo_height()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if sys.platform.startswith("linux"):
        subprocess.run(["scrot", "--overwrite", "--autoselect", f"{x},{y},{w},{h}",
                        str(path)], check=True)
    else:
        from PIL import ImageGrab
        ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True).save(path)
    return path


def demo_shots(folder, sizes=None):
    """Every tab of the demo at its smallest size, the size it opens at and
    a big one. Returns the files saved."""
    from toolkit.demo import make_demo
    root, notebook, _status = make_demo()
    root.update()
    opening = (root.winfo_width(), root.winfo_height())
    sizes = sizes or {"smallest": root.minsize(), "opening": opening, "big": (1600, 1000)}
    saved = []
    for size_name, (w, h) in sizes.items():
        root.geometry(f"{w}x{h}+10+30")
        for index, tab in enumerate(notebook.tabs()):
            notebook.select(tab)
            root.update()
            title = notebook.tab(tab, "text").lower().replace(" & ", "-").replace(" ", "-")
            saved.append(save_window(root, Path(folder) / f"{size_name}-{index}-{title}.png"))
    root.destroy()
    return saved


if __name__ == "__main__":
    if not can_capture():
        sys.exit("Needs scrot (Linux) or Pillow (py -m pip install pillow).")
    for file in demo_shots(sys.argv[1] if len(sys.argv) > 1 else "screenshots"):
        print(file)
