"""Draws a console's screen and sends it what you type (the inside of the terminal panel)."""

import re
from collections import deque

import pyte
from PySide6.QtCore import QEvent, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter
from PySide6.QtWidgets import QAbstractScrollArea, QApplication, QMenu

from .theme import theme

HISTORY_LINES = 5000
PADDING = 6

# VS Code's terminal colours, in the usual ANSI order (black ... white, then the bright ones).
_NAMES = ("black", "red", "green", "brown", "blue", "magenta", "cyan", "white")
_DARK = ("#000000", "#cd3131", "#0dbc79", "#e5e510", "#2472c8", "#bc3fbc", "#11a8cd", "#e5e5e5",
         "#666666", "#f14c4c", "#23d18b", "#f5f543", "#3b8eea", "#d670d6", "#29b8db", "#ffffff")
_LIGHT = ("#000000", "#cd3131", "#107c10", "#949800", "#0451a5", "#bc05bc", "#0598bc", "#555555",
          "#666666", "#cd3131", "#14ce14", "#b5ba00", "#0451a5", "#bc05bc", "#0598bc", "#a5a5a5")
_BRIGHT_NAMES = ("brightblack", "brightred", "brightgreen", "brightbrown",
                 "brightblue", "brightmagenta", "brightcyan", "brightwhite")

# Sequences pyte would misread (keyboard-protocol and device queries), and ones split between reads.
_UNSUPPORTED = re.compile(r"\x1b\[[<>=][0-9;:]*[ -/]*[@-~]")
_UNFINISHED = re.compile(r"\x1b(\[[0-?]*[ -/]*|\][^\x07\x1b]*\x1b?)?\Z")

_DECCKM = 1 << 5          # "arrow keys send application codes"
_BRACKETED_PASTE = 2004 << 5
_ALTERNATE = (47 << 5, 1047 << 5, 1049 << 5)     # full-screen programs


class Screen(pyte.Screen):
    """pyte's screen, plus scroll-back and the separate screen full-screen programs use."""

    def __init__(self, columns: int, lines: int, reply):
        self.history: deque = deque(maxlen=HISTORY_LINES)
        self.scrolled = 0                 # lines ever added to the history
        self._saved = None
        self._reply = reply
        super().__init__(columns, lines)

    def shrink(self, lines: int) -> None:
        """Fewer lines: only the ones that no longer fit above the cursor scroll away."""
        scroll = max(0, self.cursor.y - lines + 1)
        for y in range(scroll):
            self.history.append(dict(self.buffer[y]))
            self.scrolled += 1
        kept = {y: self.buffer[y + scroll] for y in range(lines) if y + scroll in self.buffer}
        self.buffer.clear()
        self.buffer.update(kept)
        self.cursor.y -= scroll
        self.lines = lines
        self.margins = None
        self.dirty.clear()
        self.dirty.update(range(lines))

    def write_process_input(self, data: str) -> None:       # answers to "where is the cursor?"
        self._reply(data)

    def index(self):
        bottom = self.margins.bottom if self.margins else self.lines - 1
        top = self.margins.top if self.margins else 0
        if self.cursor.y == bottom and top == 0 and self._saved is None:
            self.history.append(dict(self.buffer[0]))
            self.scrolled += 1
        super().index()

    def erase_in_display(self, how=0, *args, **kwargs):
        if how == 3:                      # `cls` also clears the scroll-back
            self.history.clear()
        else:
            super().erase_in_display(how, *args, **kwargs)

    def set_mode(self, *modes, **kwargs):
        if kwargs.get("private") and self._saved is None and any(m << 5 in _ALTERNATE for m in modes):
            self._saved = ({y: dict(row) for y, row in self.buffer.items()}, self.cursor.x, self.cursor.y)
            super().erase_in_display(2)
        super().set_mode(*modes, **kwargs)

    def reset_mode(self, *modes, **kwargs):
        if kwargs.get("private") and self._saved is not None and any(m << 5 in _ALTERNATE for m in modes):
            rows, x, y = self._saved
            self._saved = None
            super().erase_in_display(2)
            for number, row in rows.items():
                self.buffer[number].update(row)
            self.cursor.x, self.cursor.y = x, y
        super().reset_mode(*modes, **kwargs)


class TerminalView(QAbstractScrollArea):
    typed = Signal(str)               # to send to the console
    size_changed = Signal(int, int)   # rows, columns

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAttribute(Qt.WA_InputMethodEnabled)
        self.viewport().setCursor(Qt.IBeamCursor)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self._anchor = self._head = None          # selection ends: (line, column)
        self.set_font_size(11)
        self.reset()
        theme.changed.connect(self.viewport().update)
        self.verticalScrollBar().valueChanged.connect(self.viewport().update)

    # ----- screen ------------------------------------------------------

    def reset(self) -> None:
        columns, rows = self.grid_size()
        self.term = Screen(columns, rows, self.typed.emit)
        self.stream = pyte.Stream(self.term)
        self._pending = ""
        self._anchor = self._head = None
        self._update_scrollbar(follow=True)
        self.viewport().update()

    def set_font_size(self, size: int) -> None:
        font = QFont()
        font.setFamilies(["Cascadia Mono", "Consolas", "DejaVu Sans Mono"])
        font.setStyleHint(QFont.Monospace)
        font.setFixedPitch(True)
        font.setPointSize(size)
        self.setFont(font)
        metrics = QFontMetricsF(font)
        self._cw = metrics.horizontalAdvance("M")
        self._ch = int(metrics.height()) + 1
        self._ascent = metrics.ascent()
        if hasattr(self, "term"):
            self._resize_screen()

    def grid_size(self) -> tuple[int, int]:
        size = self.viewport().size()
        return (max(20, int((size.width() - 2 * PADDING) / self._cw)),
                max(2, (size.height() - PADDING) // self._ch))

    def _resize_screen(self) -> None:
        columns, rows = self.grid_size()
        screen = self.term
        if (columns, rows) == (screen.columns, screen.lines):
            return
        # Keep the cursor's line in view: push the lines above it into the scroll-back.
        if rows < screen.lines:          # (pyte's own resize would throw away the top lines)
            screen.shrink(rows)
        screen.resize(rows, columns)
        screen.cursor.y = min(screen.cursor.y, rows - 1)
        screen.cursor.x = min(screen.cursor.x, columns - 1)
        self._update_scrollbar(follow=True)
        self.viewport().update()
        self.size_changed.emit(rows, columns)

    def feed(self, text: str) -> None:
        text = self._pending + text
        unfinished = _UNFINISHED.search(text)
        cut = unfinished.start() if unfinished else len(text)
        text, self._pending = text[:cut], text[cut:]
        follow = self.verticalScrollBar().value() == self.verticalScrollBar().maximum()
        before = self.term.scrolled
        self.stream.feed(_UNSUPPORTED.sub("", text))
        self._update_scrollbar(follow, self.term.scrolled - before)
        self.viewport().update()

    def _update_scrollbar(self, follow: bool, added: int = 0) -> None:
        bar = self.verticalScrollBar()
        value = bar.value()
        # Old lines that fell off the far end of the scroll-back.
        dropped = max(0, bar.maximum() + added - len(self.term.history))
        bar.setPageStep(self.term.lines)
        bar.setRange(0, len(self.term.history))
        # Reading older lines: stay on them while new output arrives.
        bar.setValue(bar.maximum() if follow else max(0, value - dropped))

    def _line(self, number: int):
        history = self.term.history
        if number < len(history):
            return history[number]
        return self.term.buffer[number - len(history)]

    def _line_count(self) -> int:
        return len(self.term.history) + self.term.lines

    def line_text(self, number: int) -> str:
        row = self._line(number)
        return "".join(row[x].data if x in row else " " for x in range(self.term.columns))

    def text(self) -> str:
        return "\n".join(self.line_text(n).rstrip() for n in range(self._line_count())).rstrip()

    # ----- drawing -----------------------------------------------------

    def _color(self, name: str, default: QColor, bold: bool = False) -> QColor:
        if name == "default":
            return default
        palette = _DARK if theme.is_dark else _LIGHT
        if name in _NAMES:
            return QColor(palette[_NAMES.index(name) + (8 if bold else 0)])
        if name in _BRIGHT_NAMES:
            return QColor(palette[_BRIGHT_NAMES.index(name) + 8])
        if name == "bfightmagenta":                    # pyte's own spelling
            return QColor(palette[13])
        color = QColor("#" + name)
        return color if color.isValid() else default

    def paintEvent(self, _event) -> None:
        painter = QPainter(self.viewport())
        background, foreground = theme.color("editor_bg"), theme.color("editor_fg")
        painter.fillRect(self.viewport().rect(), background)
        first = self.verticalScrollBar().value()
        selection = self._selection()
        cursor = self.term.cursor
        cursor_line = len(self.term.history) + cursor.y
        font = self.font()
        for row_number in range(self.term.lines):
            number = first + row_number
            if number >= self._line_count():
                break
            row = self._line(number)
            top = PADDING // 2 + row_number * self._ch
            for x in range(self.term.columns):
                char = row[x] if x in row else self.term.default_char
                fg = self._color(char.fg, foreground, char.bold)
                bg = self._color(char.bg, background)
                if char.reverse:
                    fg, bg = bg, fg
                if selection and selection[0] <= (number, x) <= selection[1]:
                    bg, fg = theme.color("selection"), theme.color("selection_fg")
                left = int(PADDING + x * self._cw)
                width = int(PADDING + (x + 1) * self._cw) - left
                if bg != background:
                    painter.fillRect(left, top, width, self._ch, bg)
                if char.data.strip():
                    font.setBold(char.bold)
                    font.setUnderline(char.underscore)
                    painter.setFont(font)
                    painter.setPen(fg)
                    painter.drawText(QPoint(left, int(top + self._ascent)), char.data)
            if number == cursor_line and not cursor.hidden:
                left = int(PADDING + cursor.x * self._cw)
                if self.hasFocus():
                    painter.fillRect(left, top + self._ch - 3, int(self._cw), 3, foreground)
                else:
                    painter.setPen(foreground)
                    painter.drawRect(left, top, int(self._cw), self._ch - 1)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.isVisible():
            self._resize_screen()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self._resize_screen)

    def focusInEvent(self, event) -> None:
        super().focusInEvent(event)
        self.viewport().update()

    def focusOutEvent(self, event) -> None:
        super().focusOutEvent(event)
        self.viewport().update()

    # ----- selecting, copying, pasting ---------------------------------

    def _position(self, event) -> tuple[int, int]:
        point = event.position()
        row = max(0, min(self.term.lines - 1, int((point.y() - PADDING // 2) // self._ch)))
        column = max(0, min(self.term.columns - 1, int((point.x() - PADDING) // self._cw)))
        return self.verticalScrollBar().value() + row, column

    def _selection(self):
        if self._anchor is None or self._head is None:
            return None
        return tuple(sorted((self._anchor, self._head)))

    def selected_text(self) -> str:
        selection = self._selection()
        if not selection:
            return ""
        (first, start), (last, end) = selection
        lines = []
        for number in range(first, min(last + 1, self._line_count())):
            text = self.line_text(number)[start if number == first else 0:
                                          end + 1 if number == last else None]
            lines.append(text.rstrip())
        return "\n".join(lines)

    def copy(self) -> None:
        if self.selected_text():
            QApplication.clipboard().setText(self.selected_text())
        self._anchor = self._head = None
        self.viewport().update()

    def paste(self) -> None:
        text = QApplication.clipboard().text().replace("\r\n", "\r").replace("\n", "\r")
        if text and _BRACKETED_PASTE in self.term.mode:
            text = f"\x1b[200~{text}\x1b[201~"
        self._send(text)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._anchor, self._head = self._position(event), None
            self.viewport().update()

    def mouseMoveEvent(self, event) -> None:
        if event.buttons() & Qt.LeftButton and self._anchor is not None:
            self._head = self._position(event)
            self.viewport().update()

    def mouseDoubleClickEvent(self, event) -> None:
        line, column = self._position(event)
        for word in re.finditer(r"\S+", self.line_text(line)):
            if word.start() <= column < word.end():
                self._anchor, self._head = (line, word.start()), (line, word.end() - 1)
                self.viewport().update()

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        copy = menu.addAction("Copy\tCtrl+C", self.copy)
        copy.setEnabled(bool(self.selected_text()))
        menu.addAction("Paste\tCtrl+V", self.paste)
        menu.exec(event.globalPos())

    # ----- keyboard ----------------------------------------------------

    def event(self, event) -> bool:
        # While the terminal has the keyboard, F5, Ctrl+W, Ctrl+S and so on belong to it,
        # not to the Playground. Ctrl+` (show/hide the terminal) still works.
        if event.type() == QEvent.ShortcutOverride:
            toggle = event.modifiers() & Qt.ControlModifier and event.key() == Qt.Key_QuoteLeft
            menu = event.modifiers() == Qt.AltModifier
            if not toggle and not menu:
                event.accept()
                return True
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Tab, Qt.Key_Backtab):
            self.keyPressEvent(event)          # Tab completes names; don't move the focus
            return True
        return super().event(event)

    def _send(self, text: str) -> None:
        if not text:
            return
        self._anchor = self._head = None
        self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())
        self.viewport().update()
        self.typed.emit(text)

    def inputMethodEvent(self, event) -> None:
        self._send(event.commitString())

    def keyPressEvent(self, event) -> None:
        key, mods, text = event.key(), event.modifiers(), event.text()
        ctrl = bool(mods & Qt.ControlModifier)
        shift = bool(mods & Qt.ShiftModifier)
        alt = bool(mods & Qt.AltModifier)
        if ctrl and not alt:
            if key == Qt.Key_C and (shift or self.selected_text()):
                return self.copy()
            if key == Qt.Key_V:
                return self.paste()
        if shift and key == Qt.Key_Insert:
            return self.paste()
        if shift and key in (Qt.Key_PageUp, Qt.Key_PageDown):
            bar = self.verticalScrollBar()
            step = -bar.pageStep() if key == Qt.Key_PageUp else bar.pageStep()
            return bar.setValue(bar.value() + step)
        self._send(self.key_sequence(key, mods, text))

    def key_sequence(self, key, mods, text: str) -> str:
        """What a console expects for one key press."""
        ctrl = bool(mods & Qt.ControlModifier)
        shift = bool(mods & Qt.ShiftModifier)
        alt = bool(mods & Qt.AltModifier)
        modifier = 1 + shift + 2 * alt + 4 * ctrl
        cursor_keys = {Qt.Key_Up: "A", Qt.Key_Down: "B", Qt.Key_Right: "C", Qt.Key_Left: "D",
                       Qt.Key_Home: "H", Qt.Key_End: "F"}
        if key in cursor_keys:
            if modifier > 1:
                return f"\x1b[1;{modifier}{cursor_keys[key]}"
            return ("\x1bO" if _DECCKM in self.term.mode else "\x1b[") + cursor_keys[key]
        tilde = {Qt.Key_Insert: 2, Qt.Key_Delete: 3, Qt.Key_PageUp: 5, Qt.Key_PageDown: 6,
                 Qt.Key_F5: 15, Qt.Key_F6: 17, Qt.Key_F7: 18, Qt.Key_F8: 19, Qt.Key_F9: 20,
                 Qt.Key_F10: 21, Qt.Key_F11: 23, Qt.Key_F12: 24}
        if key in tilde:
            return f"\x1b[{tilde[key]};{modifier}~" if modifier > 1 else f"\x1b[{tilde[key]}~"
        function = {Qt.Key_F1: "P", Qt.Key_F2: "Q", Qt.Key_F3: "R", Qt.Key_F4: "S"}
        if key in function:
            return f"\x1b[1;{modifier}{function[key]}" if modifier > 1 else "\x1bO" + function[key]
        if key in (Qt.Key_Return, Qt.Key_Enter):
            return "\r"
        if key == Qt.Key_Backspace:
            return "\x08" if ctrl else "\x7f"           # Ctrl+Backspace deletes a word
        if key == Qt.Key_Backtab or (key == Qt.Key_Tab and shift):
            return "\x1b[Z"
        if key == Qt.Key_Tab:
            return "\t"
        if key == Qt.Key_Escape:
            return "\x1b"
        if ctrl and not alt:
            if Qt.Key_A <= key <= Qt.Key_Z:
                return chr(key - Qt.Key_A + 1)
            if key == Qt.Key_Space:
                return "\x00"
        if alt and not ctrl and text:
            return "\x1b" + text
        return text                                    # includes AltGr characters
