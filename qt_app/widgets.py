"""
widgets.py - small pieces every Qt tool uses: menus from item lists, tables,
labels, dialogs, a pause-then-run timer, and work in the background.

Menus take the same item lists as the tkinter toolkit's popup_menu(), which
the screen-free modules (bible_core.references) build:
    ("Label", function)          a normal item
    ("Label", None)              a greyed-out item (e.g. a title)
    ("Label", [more items])      a sub-menu
    None                         a line between groups
and an optional third value, a dict: {"checked": True} for a ticked item,
{"swatch": "#fff59d"} for a color square in front of it, {"shortcut":
"Ctrl+W"} to show its key.
"""

import threading

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetrics, QIcon, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QHBoxLayout, QHeaderView, QLabel,
                               QMenu, QMessageBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QWidget)


# ---- menus ------------------------------------------------------------------------

def swatch_icon(color, size=14):
    pixmap = QPixmap(size, size)
    pixmap.fill(QColor(color))
    return QIcon(pixmap)


def touch_screen():
    """Is this a phone (the window's tabs-only mode, which watches for press
    and hold)? Touch needs a few things done differently."""
    return getattr(QApplication.instance(), "long_press", None) is not None


def step_texts():
    """The Prev and Next buttons' texts. Android's fonts have no plain ◀ ▶,
    so it draws them as colored emoji (even asked for text with U+FE0E):
    there, ‹ › instead."""
    if touch_screen():
        return "\u2039 Prev", "Next \u203a"
    return "\u25c0\ufe0e Prev", "Next \u25b6\ufe0e"


def fill_menu(menu, items, open_sub=None):
    """Add items (the list form above) to a QMenu. With open_sub, a submenu
    is an item that calls open_sub(its items) instead: on Android a tap on a
    cascading submenu's item never fires it."""
    for item in items:
        if item is None:
            menu.addSeparator()
            continue
        text, action, *extra = item
        options = extra[0] if extra else {}
        if isinstance(action, list):
            if open_sub is not None:
                act = menu.addAction(f"{text}...")
                act.triggered.connect(lambda _checked=False, sub=action: open_sub(sub))
            else:
                fill_menu(menu.addMenu(text), action)
            continue
        act = menu.addAction(text)
        if "swatch" in options:
            act.setIcon(swatch_icon(options["swatch"]))
        if "shortcut" in options:
            act.setShortcut(options["shortcut"])
        if "checked" in options:
            act.setCheckable(True)
            act.setChecked(options["checked"])
        if action is None:
            act.setEnabled(False)
        else:
            act.triggered.connect(lambda _checked=False, f=action: f())
    return menu


def roomy(menu, spare=24):
    """On a phone, a menu a little wider than its longest item. Qt makes it
    just wide enough, and at a phone's scale (2.625) the longest items are then
    drawn cut short ("High con...st light")."""
    def widen():
        if menu.property("natural_width") is None:     # Qt's hint then counts the minimum
            menu.setProperty("natural_width", menu.sizeHint().width())
        menu.setMinimumWidth(menu.property("natural_width") + spare)
    if touch_screen():
        menu.aboutToShow.connect(widen)
    return menu


def popup_menu(widget, pos, items):
    """Show a menu of items at pos (in widget's coordinates). Returns it."""
    open_sub = None
    if touch_screen():          # the submenu as a menu of its own, once this one closes
        def open_sub(sub):
            QTimer.singleShot(0, lambda: popup_menu(widget, pos, sub))
    menu = roomy(fill_menu(QMenu(widget), items, open_sub))
    if not menu.isEmpty():
        menu.popup(widget.mapToGlobal(pos))
    return menu


# ---- labels and buttons ------------------------------------------------------------

def label(text="", wrap=True, muted=False, warning=False, heading=False):
    """A QLabel; muted, warning and heading use the theme's styles."""
    widget = QLabel(text)
    widget.setWordWrap(wrap)
    if not touch_screen():      # on Android, selecting brings up its own handles and bar
        widget.setTextInteractionFlags(Qt.TextSelectableByMouse)
    for name, on in (("muted", muted), ("warning", warning), ("heading", heading)):
        if on:
            widget.setProperty(name, True)
    return widget


def set_style(widget, **flags):
    """Turn the theme's label styles (muted, warning...) on or off."""
    for name, on in flags.items():
        widget.setProperty(name, bool(on))
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def hbox(*items):
    """A row: each item a widget, a number (a gap of that many pixels) or
    None (a stretch that takes the spare room)."""
    row = QHBoxLayout()
    for item in items:
        if item is None:
            row.addStretch(1)
        elif isinstance(item, int):
            row.addSpacing(item)
        else:
            row.addWidget(item)
    return row


def add_rows(layout, narrow, wide, narrow_rows):
    """Controls as one row (wide), or as several shorter rows on a phone."""
    for items in (narrow_rows if narrow else [wide]):
        layout.addLayout(hbox(*items))


def button_row(buttons, stretch=True):
    """A row of buttons: [(text, function)]. Returns (the row, {text: button})."""
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    made = {}
    for text, func in buttons:
        button = QPushButton(text)
        button.clicked.connect(lambda _checked=False, f=func: f())
        layout.addWidget(button)
        made[text] = button
    if stretch:
        layout.addStretch(1)
    return row, made


# ---- tables -----------------------------------------------------------------------

def make_table(headings, rows_shown=None):
    """A table of text rows: whole rows selected, nothing typed into it."""
    table = QTableWidget(0, len(headings))
    table.setHorizontalHeaderLabels(headings)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.verticalHeader().setVisible(False)
    table.setWordWrap(False)
    table.horizontalHeader().setStretchLastSection(True)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    table.setContextMenuPolicy(Qt.CustomContextMenu)
    if rows_shown:
        height = table.verticalHeader().defaultSectionSize()
        table.setMinimumHeight(table.horizontalHeader().sizeHint().height()
                               + height * rows_shown + 4)
    return table


def set_rows(table, rows, backgrounds=None, foregrounds=None):
    """Replace a table's rows. backgrounds / foregrounds: a color (or None)
    per row."""
    table.setRowCount(0)
    table.setRowCount(len(rows))
    for r, values in enumerate(rows):
        for c, value in enumerate(values):
            item = QTableWidgetItem(str(value))
            if backgrounds and backgrounds[r]:
                item.setBackground(QColor(backgrounds[r]))
            if foregrounds and foregrounds[r]:
                item.setForeground(QColor(foregrounds[r]))
            table.setItem(r, c, item)


def color_row(table, row, background=None):
    for c in range(table.columnCount()):
        item = table.item(row, c)
        if item is not None:
            item.setData(Qt.BackgroundRole, QColor(background) if background else None)


def fit_columns(table, samples, pad=24, fonts=None):
    """Make each column as wide as its heading and its sample text (the
    longest it shows), measured in the table's font, or for a column in
    fonts ({column: QFont}), in that one."""
    header = table.horizontalHeader()
    head_metrics = header.fontMetrics()
    for c, sample in enumerate(samples):
        metrics = QFontMetrics(fonts[c]) if fonts and c in fonts else table.fontMetrics()
        heading = table.horizontalHeaderItem(c).text() if table.horizontalHeaderItem(c) else ""
        width = max(metrics.horizontalAdvance(str(sample)),
                    head_metrics.horizontalAdvance(heading)) + pad
        table.setColumnWidth(c, width)


def phone_columns(table, shown, stretch, headings):
    """On a phone: show only the columns in shown (indexes), with the stretch
    column taking whatever width is left, so the table fits the screen without
    scrolling sideways. Press and hold a heading to turn the others on or off
    (they may then need the sideways scroll). headings: every column's name,
    or a function that gives them (when they change: "Hebrew" or "Greek")."""
    header = table.horizontalHeader()
    header.setStretchLastSection(False)
    header.setSectionResizeMode(stretch, QHeaderView.Stretch)
    show_columns(table, shown)

    def toggle(c):
        on = header.isSectionHidden(c)
        if not on and len(shown_columns(table)) == 1:
            return                          # keep at least one
        table.setColumnHidden(c, not on)
        if on and header.sectionResizeMode(c) != QHeaderView.Stretch:
            # at least as wide as its heading (it may have been sized, hidden, by its cells)
            table.setColumnWidth(c, max(table.columnWidth(c), header.sectionSizeHint(c)))

    def menu(pos):
        items = [("Columns", None), None]
        for c, heading in enumerate(headings() if callable(headings) else headings):
            items.append((heading, lambda c=c: toggle(c),
                          {"checked": not header.isSectionHidden(c)}))
        table._columns_menu = popup_menu(header, pos, items)

    header.setContextMenuPolicy(Qt.CustomContextMenu)
    header.customContextMenuRequested.connect(menu)


def shown_columns(table):
    header = table.horizontalHeader()
    return [c for c in range(header.count()) if not header.isSectionHidden(c)]


def show_columns(table, shown):
    for c in range(table.horizontalHeader().count()):
        table.setColumnHidden(c, c not in shown)


# ---- dialogs ----------------------------------------------------------------------

def show_error(parent, text, title="Problem"):
    QMessageBox.warning(parent, title, text)


def show_info(parent, text, title="Information"):
    QMessageBox.information(parent, title, text)


def ask_yes_no(parent, text, title="Please confirm"):
    return QMessageBox.question(parent, title, text) == QMessageBox.Yes


def ask_yes_no_cancel(parent, text, title="Please confirm"):
    """True for Yes, False for No, None for Cancel."""
    answer = QMessageBox.question(parent, title, text,
                                  QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
    return {QMessageBox.Yes: True, QMessageBox.No: False}.get(answer)


# ---- timing ----------------------------------------------------------------------

def debounce(parent, ms, func):
    """A function that runs func once things have been quiet for ms
    milliseconds (e.g. after typing pauses)."""
    timer = QTimer(parent)
    timer.setSingleShot(True)
    timer.setInterval(ms)
    timer.timeout.connect(func)
    return timer.start


class _Relay(QObject):
    finished = Signal(object, object)       # result, error


def run_in_background(parent, work, done, failed=None):
    """Run work() in a thread, then done(result) or failed(error) back in the
    window's thread. If parent is closed first, neither is called. work must
    not touch any widget."""
    relay = _Relay(parent)

    def finish(result, error):
        relay.deleteLater()
        if error is None:
            done(result)
        elif failed is not None:
            failed(error)

    relay.finished.connect(finish, Qt.QueuedConnection)

    def worker():
        try:
            result = work()
        except Exception as error:      # handed to failed()
            try:
                relay.finished.emit(None, error)
            except RuntimeError:        # the window was closed meanwhile
                pass
            return
        try:
            relay.finished.emit(result, None)
        except RuntimeError:
            pass

    threading.Thread(target=worker, daemon=True).start()
    return relay
