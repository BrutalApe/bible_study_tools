"""
app.py - the Qt main window (MainWindow) and the base class for its tools
(ToolWidget).

Tools sit in dockable tabs (QDockWidget): drag a tab beside another, or out
of the window to give it a window of its own, and double-click its title to
dock it back. Window > Put every tool back in one row of tabs undoes it all.
The arrangement is saved. On a small screen (Android, or --tabs) the tools
are plain tabs instead, one at a time.

The services the tools share are the tkinter window's, under the same
names, so the screen-free modules (bible_core) work with either:
    add_action(kind, label, func, when, owner, submenu) / actions_for(kind, item)
    subscribe(message, func) / publish(message, **data)
    settings, save_settings(), show_tool(tool_class), set_panel_title(panel, text)
"""

import base64

from PySide6.QtCore import QByteArray, QEvent, QObject, QPoint, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QContextMenuEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QDialog, QDockWidget, QMainWindow, QMenu, QTabWidget,
                               QToolButton, QVBoxLayout, QWidget)

from qt_app import themes
from qt_app.widgets import roomy, show_error

# On a phone, things a finger must hit are made bigger: tick boxes, round
# choices, and the arrows that scroll the row of tabs (Qt draws them 12 px wide)
TOUCH_STYLE = """
    QCheckBox::indicator, QRadioButton::indicator { width: 22px; height: 22px; }
    QCheckBox, QRadioButton { spacing: 8px; min-height: 32px; }
    QTabBar::scroller { width: 72px; }
    QTabBar QToolButton { min-width: 36px; }
"""

LAYOUT = "qt_layout"        # the settings key for the tools' arrangement


class ToolWidget(QWidget):
    """Base class for every tool. Override title and build(); the rest is
    optional. build() puts the tool's widgets in self.box (a QVBoxLayout)."""

    title = "Untitled tool"

    def __init__(self, app):
        super().__init__()
        self.app = app              # the MainWindow: settings, actions, other tools
        self._listening = []        # (message, func) to forget when the tool closes
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self._outer = outer
        self._new_body()
        self.build()
        self.on_theme(themes.current())

    def _new_body(self):
        self.body = QWidget()
        self.box = QVBoxLayout(self.body)
        self.box.setContentsMargins(8, 8, 8, 8)
        self._outer.addWidget(self.body)

    # ---- override these -------------------------------------------------

    @classmethod
    def register(cls, app):
        """Called once when the program starts, before any tool opens.
        Add right-click actions here with app.add_action(...)."""

    def build(self):
        """Create the tool's widgets in self.box."""

    def on_show(self):
        """Called when the tool's tab is selected or its window opens."""

    def save_state(self):
        """A dict of what's worth keeping when the tool is built again
        (typed text, choices, results)."""
        return {}

    def load_state(self, state):
        """Restore what save_state() returned."""

    def on_close(self):
        """Called just before the tool closes. Return False to keep it open,
        e.g. when the user cancels saving their work."""

    def on_theme(self, colors):
        """Called after build() and whenever the color theme changes. Only
        needed if the tool colors something itself."""

    # ---- helpers for tools ----------------------------------------------

    def listen(self, message, func):
        """app.subscribe() for as long as this tool is open."""
        self._listening.append((message, func))
        self.app.subscribe(message, func)

    def add_shortcut(self, keys, func):
        """A keyboard shortcut ("Ctrl+F", "Alt+Left") that works while the
        keyboard is anywhere in this tool."""
        shortcut = QShortcut(QKeySequence(keys), self)
        shortcut.setContext(Qt.WidgetWithChildrenShortcut)
        shortcut.activated.connect(func)
        return shortcut

    def rebuild(self):
        """Build the tool again (e.g. when its data arrives), showing what it
        showed."""
        state = self.save_state()
        old = self.body
        self._outer.removeWidget(old)
        old.deleteLater()
        self._new_body()
        self.build()
        self.on_theme(themes.current())
        self.load_state(state)


class _ToolDock(QDockWidget):
    """A tool's dockable tab. Closing it asks the tool first."""

    def __init__(self, window, panel):
        super().__init__(panel.title, window)
        self.panel = panel
        self.setObjectName("tool:" + type(panel).__name__)
        self.setWidget(panel)
        self.setFeatures(QDockWidget.DockWidgetClosable | QDockWidget.DockWidgetMovable
                         | QDockWidget.DockWidgetFloatable)
        self.visibilityChanged.connect(lambda shown: shown and panel.on_show())

    def closeEvent(self, event):
        window = self.parent()
        if self.panel.on_close() is False:
            event.ignore()
            return
        event.accept()
        QTimer.singleShot(0, lambda: window.forget(type(self.panel)))


class LongPress(QObject):
    """On a phone, pressing and holding opens the right-click menu where the
    finger is (Qt on Android doesn't: a touch only ever makes left clicks).
    Watches every press in the program; moving the finger, or lifting it
    before HOLD_MS, is an ordinary press, drag or scroll."""

    HOLD_MS = 600

    def __init__(self, qapp):
        super().__init__(qapp)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(self.HOLD_MS)
        self.timer.timeout.connect(self._held)
        self.widget = self.pos = self.global_pos = None
        self.slack = max(QApplication.startDragDistance(), 12)
        qapp.installEventFilter(self)

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == QEvent.MouseButtonPress and isinstance(obj, QWidget):
            if event.button() == Qt.LeftButton and not self.timer.isActive():
                # (the first widget to see a press is the one under the finger;
                # its parents see the same press after it)
                self.widget, self.pos = obj, event.position().toPoint()
                self.global_pos = event.globalPosition().toPoint()
                self.timer.start()
        elif kind == QEvent.MouseMove and self.timer.isActive():
            if (event.globalPosition().toPoint() - self.global_pos).manhattanLength() \
                    > self.slack:
                self.timer.stop()
        elif kind == QEvent.MouseButtonRelease:
            self.timer.stop()
        return False

    def _held(self):
        widget = self.widget
        self.widget = None
        if widget is not None and widget.isVisible():
            QApplication.sendEvent(widget, QContextMenuEvent(
                QContextMenuEvent.Mouse, QPoint(self.pos), QPoint(self.global_pos)))


class BackKey(QObject):
    """On a phone, Android's Back button closes whatever is open on top: a
    menu, a list dropping down, or a dialog (as Cancel). With nothing open,
    Back isn't taken, so Android does what it always does (the app goes to
    the background, as it is). Qt's menus close on Escape, not Back."""

    def __init__(self, qapp):
        super().__init__(qapp)
        self.taken = False          # the press was used: so is its release
        qapp.installEventFilter(self)

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind not in (QEvent.KeyPress, QEvent.KeyRelease) or event.key() != Qt.Key_Back:
            return False
        if kind == QEvent.KeyRelease:
            taken, self.taken = self.taken, False
            return taken
        if event.isAutoRepeat():
            return self.taken
        self.taken = self.close_top()
        return self.taken

    @staticmethod
    def close_top():
        """Close the menu or dialog on top. True if there was one."""
        popup = QApplication.activePopupWidget()
        if popup is not None:
            popup.close()
            return True
        modal = QApplication.activeModalWidget()
        if modal is not None:
            if isinstance(modal, QDialog):
                modal.reject()
            else:
                modal.close()
            return True
        return False


class MainWindow(QMainWindow):
    """The main window: a tab per open tool, a Tools menu to open more, and
    the services the tools share."""

    def __init__(self, title, tools, settings, menu_items=(), tabs_only=False):
        super().__init__()
        self.window = self          # where dialogs go (the tkinter app's root)
        self.setWindowTitle(title)
        self.tools = list(tools)
        self.settings = settings
        self.menu_items = list(menu_items)
        self.tabs_only = tabs_only
        self.narrow = tabs_only     # tools lay out their controls for a phone
        # What opens a menu, for the tools' hints
        self.menu_gesture = "Press and hold" if tabs_only else "Right-click"
        self.panels = {}            # tool class -> its open ToolWidget
        self.docks = {}             # tool class -> its _ToolDock (dock mode)
        self._actions = {}          # kind -> [action dicts]
        self._subscribers = {}
        self._last_panel = None
        self.resize(1200, 800)
        if not tabs_only:               # a phone sizes the window to its screen
            self.setMinimumSize(700, 450)
        themes.apply_theme(QApplication.instance(), settings.get("theme", themes.DEFAULT_THEME))

        if tabs_only:
            qapp = QApplication.instance()
            if not hasattr(qapp, "long_press"):
                qapp.long_press = LongPress(qapp)
            if not hasattr(qapp, "back_key"):
                qapp.back_key = BackKey(qapp)
            self.setStyleSheet(TOUCH_STYLE)
            self.tabs = QTabWidget()
            self.tabs.setDocumentMode(True)
            self.tabs.currentChanged.connect(self._tab_changed)
            self.setCentralWidget(self.tabs)
        else:
            self.setDockOptions(QMainWindow.AllowNestedDocks | QMainWindow.AllowTabbedDocks
                                | QMainWindow.AnimatedDocks)
            self.setTabPosition(Qt.AllDockWidgetAreas, QTabWidget.North)
        QApplication.instance().focusChanged.connect(self._focus_changed)
        self._build_menu()
        for tool in self.tools:
            tool.register(self)

    # ---- opening and moving tools ----------------------------------------

    def show_tool(self, tool_class, bring_forward=True):
        """The tool's panel, opening it if needed; brought to the front
        unless bring_forward is False."""
        panel = self.panels.get(tool_class)
        if panel is None:
            panel = self.open_tool(tool_class, select=bring_forward)
        elif bring_forward:
            self.bring_to_front(panel)
        return panel

    def open_tool(self, tool_class, select=True):
        """Open a tool as a tab beside the others (or bring it forward if
        it's open)."""
        if tool_class in self.panels:
            if select:
                self.bring_to_front(self.panels[tool_class])
            return self.panels[tool_class]
        panel = tool_class(self)
        self.panels[tool_class] = panel
        if self.tabs_only:
            self.tabs.addTab(panel, panel.title)
        else:
            dock = _ToolDock(self, panel)
            # A tab beside the docked tools (shown or not: the window may not be yet)
            others = [d for d in self.docks.values() if not d.isFloating()]
            self.addDockWidget(Qt.TopDockWidgetArea, dock)
            if others:
                self.tabifyDockWidget(others[-1], dock)
            self.docks[tool_class] = dock
        if select:
            self.bring_to_front(panel)
        return panel

    def bring_to_front(self, panel):
        if self.tabs_only:
            self.tabs.setCurrentWidget(panel)
            return
        dock = self.docks[type(panel)]
        dock.show()
        dock.raise_()
        if dock.isFloating():
            dock.activateWindow()
        self._last_panel = panel

    def forget(self, tool_class):
        """A tool was closed: take it out of the window and its messages."""
        panel = self.panels.pop(tool_class, None)
        if panel is None:
            return
        for message, func in panel._listening:
            if func in self._subscribers.get(message, []):
                self._subscribers[message].remove(func)
        if self._last_panel is panel:
            self._last_panel = None
        if self.tabs_only:
            self.tabs.removeTab(self.tabs.indexOf(panel))
        else:
            dock = self.docks.pop(tool_class)
            self.removeDockWidget(dock)
            dock.deleteLater()
        panel.deleteLater()

    def close_tool(self, panel=None):
        """Close a tool (the current one if None), unless it says no."""
        panel = panel or self.current_panel()
        if panel is None:
            return False
        if panel.on_close() is False:
            return False
        self.forget(type(panel))
        return True

    def float_tool(self, panel=None):
        """Give a tool (the current one if None) a window of its own."""
        panel = panel or self.current_panel()
        if panel is not None and not self.tabs_only:
            dock = self.docks[type(panel)]
            dock.setFloating(True)
            dock.activateWindow()

    def dock_all(self):
        """Put every tool back in one row of tabs, in the Tools menu's order."""
        if self.tabs_only:
            return
        docks = [self.docks[t] for t in self.tools if t in self.docks]
        for dock in docks:
            dock.setFloating(False)
            self.removeDockWidget(dock)
        for n, dock in enumerate(docks):
            self.addDockWidget(Qt.TopDockWidgetArea, dock)
            dock.show()
            if n:
                self.tabifyDockWidget(docks[0], dock)
        if docks:
            docks[0].raise_()

    def set_panel_title(self, panel, text):
        if self.tabs_only:
            self.tabs.setTabText(self.tabs.indexOf(panel), text)
        elif type(panel) in self.docks:
            self.docks[type(panel)].setWindowTitle(text)

    def current_panel(self):
        """The tool the keyboard is in, else the one last used."""
        if self.tabs_only:
            panel = self.tabs.currentWidget()
            return panel if isinstance(panel, ToolWidget) else None
        widget = QApplication.focusWidget()
        while widget is not None:
            if isinstance(widget, ToolWidget):
                return widget
            widget = widget.parentWidget()
        return self._last_panel if self._last_panel in self.panels.values() else None

    def _focus_changed(self, _old, new):
        while new is not None:
            if isinstance(new, ToolWidget):
                self._last_panel = new
                return
            new = new.parentWidget()

    def _tab_changed(self, index):
        panel = self.tabs.widget(index)
        if isinstance(panel, ToolWidget):          # not Setup's tab
            panel.on_show()

    # ---- saving and restoring the arrangement ------------------------------

    def save_layout(self):
        self.settings[LAYOUT] = {
            "open": [t.__name__ for t in self.tools if t in self.panels],
            "state": base64.b64encode(bytes(self.saveState())).decode("ascii"),
            "geometry": base64.b64encode(bytes(self.saveGeometry())).decode("ascii"),
        }

    def restore_layout(self, start_tools):
        """Open the tools that were open last time (start_tools the first
        time) and put them back where they were."""
        saved = self.settings.get(LAYOUT)
        if not isinstance(saved, dict):
            saved = {}
        names = saved.get("open")
        by_name = {t.__name__: t for t in self.tools}
        wanted = [by_name[n] for n in names if n in by_name] if isinstance(names, list) \
            else list(start_tools)
        for tool in wanted:
            self.open_tool(tool, select=False)
        try:
            if saved.get("geometry"):
                self.restoreGeometry(QByteArray(base64.b64decode(saved["geometry"])))
            if saved.get("state") and not self.tabs_only:
                self.restoreState(QByteArray(base64.b64decode(saved["state"])))
        except (ValueError, TypeError):
            pass                        # a damaged setting: the default arrangement
        first = next((self.panels[t] for t in wanted if t in self.panels), None)
        if first is not None:
            self.bring_to_front(first)

    # ---- color theme ----------------------------------------------------

    def set_theme(self, name):
        colors = themes.apply_theme(QApplication.instance(), name)
        self.settings["theme"] = themes.current_name()
        for action in self._theme_actions.actions():
            action.setChecked(action.text() == themes.current_name())
        for panel in list(self.panels.values()):
            panel.on_theme(colors)

    # ---- right-click actions shared between tools -------------------------

    def add_action(self, kind, label, func, when=None, owner=None, submenu=False):
        """Offer an action on every right-click menu for things of this kind
        (see the tkinter toolkit's ToolApp.add_action: the same)."""
        self._actions.setdefault(kind, []).append(
            {"label": label, "func": func, "when": when, "owner": owner,
             "submenu": submenu})

    def actions_for(self, kind, item, exclude=None):
        """Menu items [(label, function), ...] for one item. exclude is the
        tool class asking, so it doesn't list its own actions."""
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
        for func in list(self._subscribers.get(message, [])):
            try:
                func(**data)
            except RuntimeError as e:       # its widgets were deleted
                if "already deleted" not in str(e):
                    raise
                self._subscribers[message].remove(func)

    # ---- settings ----------------------------------------------------------

    def save_settings(self):
        """Save the settings now. Raises OSError if they couldn't be."""
        if not self.settings.save():
            raise OSError(f"couldn't write {self.settings.path}")

    # ---- menus ---------------------------------------------------------------

    def _build_menu(self):
        tools = QMenu("&Tools", self)
        for tool in self.tools:
            act = tools.addAction(tool.title)
            act.triggered.connect(lambda _c=False, t=tool: self.show_tool(t))
        tools.addSeparator()
        for text, func in self.menu_items:
            act = tools.addAction(text)
            act.triggered.connect(lambda _c=False, f=func: f())
        if self.menu_items:
            tools.addSeparator()
        tools.addAction("Exit").triggered.connect(self.close)

        window = QMenu("&Window", self)
        if not self.tabs_only:
            window.addAction("Move this tool to its own window").triggered.connect(
                lambda: self.float_tool())
            window.addAction("Put every tool back in one row of tabs").triggered.connect(
                self.dock_all)
        close = QAction("Close this tool", self)
        close.triggered.connect(lambda: self.close_tool())
        window.addAction(close)
        if self.tabs_only:                  # not shown on the Menu, where it means nothing
            QShortcut(QKeySequence("Ctrl+W"), self).activated.connect(close.trigger)
        else:
            close.setShortcut(QKeySequence("Ctrl+W"))
            self.addAction(close)           # its shortcut works with the menus hidden too

        theme = QMenu("T&heme", self)
        self._theme_actions = QActionGroup(self)
        for name in themes.THEME_NAMES:
            act = theme.addAction(name)
            act.setCheckable(True)
            act.setChecked(name == themes.current_name())
            act.triggered.connect(lambda _c=False, n=name: self.set_theme(n))
            self._theme_actions.addAction(act)

        if self.tabs_only:
            # A phone shows no menu bar: the menus are on a Menu button at the
            # end of the row of tabs instead
            self.menuBar().hide()
            # One flat menu: on Android a tap on a cascading submenu's item
            # never fires it
            menu = roomy(QMenu(self))
            for sub in (tools, window, theme):
                menu.addSection(sub.title().replace("&", ""))
                menu.addActions(sub.actions())
            self.menu_button = QToolButton()
            self.menu_button.setText("Menu")
            self.menu_button.setMenu(menu)
            self.menu_button.setPopupMode(QToolButton.InstantPopup)
            self.tabs.setCornerWidget(self.menu_button, Qt.TopRightCorner)
        else:
            for sub in (tools, window, theme):
                self.menuBar().addMenu(sub)

    # ---- closing ---------------------------------------------------------------

    def closeEvent(self, event):
        for panel in list(self.panels.values()):
            if panel.on_close() is False:
                event.ignore()
                return
        self.save_layout()
        self.settings["theme"] = themes.current_name()
        try:
            self.save_settings()
        except OSError as e:              # still close: settings are only preferences
            show_error(self, f"Couldn't save your settings (theme, tool choices):\n{e}")
        event.accept()
