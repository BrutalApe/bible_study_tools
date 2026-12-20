"""qt_app - Bible Study's screens in Qt (PySide6).

The same tools as the tkinter window (bible_study.py), drawn with Qt. Qt lays
out Hebrew, Aramaic and Greek properly (right to left, with their marks), has
dockable panels built in, and runs on Android too. Everything the tools know
and do comes from bible_core/ and the other screen-free modules; this
package only draws it.

    app.py        the main window: tools as dockable tabs (or plain tabs on a
                  small screen), the menus, settings, and the services the
                  tools share (actions on right-click menus, messages)
    themes.py     the four color themes
    widgets.py    small pieces every tool uses (menus, tables, dialogs)
    tools/        one module per tool
    setup.py      the Setup window

Run it with bible_study_qt.py.
"""
