"""Code editor widget: line numbers, current-line highlight, smart indenting,
word suggestions, mistakes underlined while typing, and help on hover."""

import html
import re

from PySide6.QtCore import QEvent, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QBrush, QFont, QPainter, QPalette, QPen, QTextCharFormat, QTextCursor, QTextFormat
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit, QToolTip, QWidget

from completion import LiveError, describe_word, find_syntax_error, insertion, suggest, word_before
from friendly_errors import ErrorInfo, guide_text, user_traceback

from .completion_popup import VISIBLE_ROWS, CompletionPopup
from .highlighter import PythonHighlighter
from .theme import theme

INDENT = "    "  # 4 spaces, the Python standard
LIVE_CHECK_DELAY_MS = 800   # wait for a pause in typing before underlining mistakes
PAIRS = {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'"}
CLOSERS = {")", "]", "}", '"', "'"}
STRING_PREFIX = re.compile(r"(?:^|\W)(?:[fFrRbBuU]|[rR][bBfF]|[bBfF][rR])$")


def code_font(size: int = 12) -> QFont:
    font = QFont("Consolas", size)
    font.setStyleHint(QFont.Monospace)
    return font


class _LineNumberArea(QWidget):
    def __init__(self, editor: "CodeEditor"):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self) -> QSize:
        return QSize(self.editor.line_number_width(), 0)

    def paintEvent(self, event) -> None:
        self.editor.paint_line_numbers(event)


class CodeEditor(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.highlighter = PythonHighlighter(self.document())
        self._error_line: int | None = None
        self._marks: dict = {}           # line -> QColor (used by the step-through view)
        self.show_current_line = True
        self.completion_enabled = True
        self._completion_forced = False  # opened with Ctrl+Space: keep it open while typing
        self._popup: CompletionPopup | None = None
        self.live_checks_enabled = True
        self.hover_help_enabled = True
        self.live_error: LiveError | None = None   # the mistake currently underlined
        self._live_timer = QTimer(self, singleShot=True, interval=LIVE_CHECK_DELAY_MS)
        self._live_timer.timeout.connect(self.run_live_check)

        self._numbers = _LineNumberArea(self)
        self.blockCountChanged.connect(self._update_margin)
        self.updateRequest.connect(self._scroll_numbers)
        self.cursorPositionChanged.connect(self._highlight_current_line)
        self.document().contentsChange.connect(self._on_edit)
        self.verticalScrollBar().valueChanged.connect(lambda _: self.hide_completion())
        self.horizontalScrollBar().valueChanged.connect(lambda _: self.hide_completion())
        theme.changed.connect(self._apply_theme)
        self.set_font_size(12)
        self._apply_theme()

    # ----- appearance -------------------------------------------------

    def set_font_size(self, size: int) -> None:
        self.setFont(code_font(size))
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 4)
        self._update_margin()

    def _apply_theme(self) -> None:
        p = self.palette()
        p.setColor(QPalette.Base, theme.color("editor_bg"))
        p.setColor(QPalette.Text, theme.color("editor_fg"))
        for group in (QPalette.Active, QPalette.Inactive):
            p.setColor(group, QPalette.Highlight, theme.color("selection"))
            # No brush: selected text keeps its syntax colours, as in VS Code.
            p.setBrush(group, QPalette.HighlightedText, QBrush(Qt.NoBrush))
        self.setPalette(p)
        self._highlight_current_line()
        self.viewport().update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        # VS Code outlines the current line (editor.lineHighlightBorder), 2px wide.
        if not self.show_current_line or self.textCursor().hasSelection():
            return
        block = self.textCursor().block()
        rect = self.blockBoundingGeometry(block).translated(self.contentOffset()).toRect()
        if not rect.intersects(event.rect()):
            return
        painter = QPainter(self.viewport())
        painter.setPen(QPen(theme.color("line_border"), 2))
        painter.drawRect(QRect(1, rect.top() + 1, self.viewport().width() - 2, rect.height() - 2))

    # ----- error line -------------------------------------------------

    def mark_error_line(self, line: int) -> None:
        """Highlight a line (1-based) where an error happened and show it."""
        block = self.document().findBlockByNumber(line - 1)
        if not block.isValid():
            return
        self._error_line = line
        cursor = QTextCursor(block)
        self.setTextCursor(cursor)
        self.centerCursor()
        self._highlight_current_line()

    def set_marked_lines(self, marks: dict, show_line: int | None = None) -> None:
        """Colour whole lines ({line: QColor}) and scroll show_line into view."""
        self._marks = dict(marks)
        if show_line:
            block = self.document().findBlockByNumber(show_line - 1)
            if block.isValid():
                self.setTextCursor(QTextCursor(block))
                self.ensureCursorVisible()
        self._highlight_current_line()

    def clear_error_line(self) -> None:
        if self._error_line is not None:
            self._error_line = None
            self._highlight_current_line()

    def _on_edit(self, _pos: int, removed: int, added: int) -> None:
        if removed or added:
            self.clear_error_line()
            if self.live_error is not None and self._live_hidden_while_typing():
                self._set_live_error(None)
            self._live_timer.start()

    # ----- line numbers -----------------------------------------------

    def line_number_width(self) -> int:
        digits = max(3, len(str(self.blockCount())))
        return 12 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_margin(self, *_):
        self.setViewportMargins(self.line_number_width(), 0, 0, 0)

    def _scroll_numbers(self, rect, dy):
        if dy:
            self._numbers.scroll(0, dy)
        else:
            self._numbers.update(0, rect.y(), self._numbers.width(), rect.height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.hide_completion()
        cr = self.contentsRect()
        self._numbers.setGeometry(QRect(cr.left(), cr.top(), self.line_number_width(), cr.height()))

    def paint_line_numbers(self, event):
        painter = QPainter(self._numbers)
        painter.fillRect(event.rect(), theme.color("gutter_bg"))
        painter.setFont(self.font())
        block = self.firstVisibleBlock()
        number = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        current = self.textCursor().blockNumber()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                if self.live_error is not None and number + 1 == self.live_error.line:
                    painter.setPen(theme.color("out_fail"))
                else:
                    painter.setPen(theme.color("gutter_fg_current" if number == current else "gutter_fg"))
                painter.drawText(0, top, self._numbers.width() - 6, self.fontMetrics().height(),
                                 Qt.AlignRight, str(number + 1))
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            number += 1

    def _highlight_current_line(self):
        selections = []          # the current line's outline is drawn in paintEvent
        self.viewport().update()
        for line, color in self._marks.items():
            block = self.document().findBlockByNumber(line - 1)
            if block.isValid():
                mark = QTextEdit.ExtraSelection()
                mark.format.setBackground(color)
                mark.format.setProperty(QTextFormat.FullWidthSelection, True)
                mark.cursor = QTextCursor(block)
                selections.append(mark)
        if self.live_error is not None:
            block = self.document().findBlockByNumber(self.live_error.line - 1)
            if block.isValid():
                wave = QTextEdit.ExtraSelection()
                fmt = QTextCharFormat()
                fmt.setUnderlineStyle(QTextCharFormat.WaveUnderline)
                fmt.setUnderlineColor(theme.color("out_fail"))
                wave.format = fmt
                c = QTextCursor(block)
                c.setPosition(block.position() + min(self.live_error.start, block.length() - 1))
                c.setPosition(block.position() + min(self.live_error.end, block.length() - 1),
                              QTextCursor.KeepAnchor)
                wave.cursor = c
                selections.append(wave)
        if self._error_line is not None:
            block = self.document().findBlockByNumber(self._error_line - 1)
            if block.isValid():
                err = QTextEdit.ExtraSelection()
                err.format.setBackground(theme.color("error_line"))
                err.format.setProperty(QTextFormat.FullWidthSelection, True)
                err.cursor = QTextCursor(block)
                selections.append(err)   # drawn on top of the current-line colour
        self.setExtraSelections(selections)
        self._numbers.update()

    # ----- replacing all the code (undoable) ---------------------------

    def replace_all_text(self, text: str) -> None:
        """Replace everything as one edit, so Ctrl+Z brings the old code back."""
        cursor = self.textCursor()
        cursor.beginEditBlock()
        cursor.select(QTextCursor.Document)
        cursor.insertText(text)
        cursor.endEditBlock()
        cursor.movePosition(QTextCursor.Start)
        self.setTextCursor(cursor)

    # ----- typing helpers ---------------------------------------------

    def _char_at(self, offset: int) -> str:
        """The character `offset` places from the cursor (0 = just after it)."""
        pos = self.textCursor().position() + offset
        if pos < 0 or pos >= self.document().characterCount() - 1:
            return ""
        return self.document().characterAt(pos)

    def _after_string_prefix(self) -> bool:
        """True when the cursor is just after f, r, b, u, rb, fr ... starting a string."""
        cursor = self.textCursor()
        line = cursor.block().text()[:cursor.positionInBlock()]
        return STRING_PREFIX.search(line) is not None

    def _type_pair_char(self, ch: str) -> bool:
        """Auto-close brackets and quotes. Returns True if handled."""
        cursor = self.textCursor()
        after = self._char_at(0)
        if ch in CLOSERS and after == ch and not cursor.hasSelection():
            cursor.movePosition(QTextCursor.Right)      # type "over" the closing character
            self.setTextCursor(cursor)
            return True
        if ch not in PAIRS:
            return False
        close = PAIRS[ch]
        if cursor.hasSelection():                       # wrap the selection
            text = cursor.selectedText()
            cursor.insertText(ch + text + close)
            return True
        if ch in "\"'":
            before = self._char_at(-1)
            if before == ch:
                return False                            # a """triple quote"""
            if (before.isalnum() or before == "_") and not self._after_string_prefix():
                return False                            # don't, it's (but f"...", r'...' do pair)
        if after and not (after.isspace() or after in CLOSERS or after in ",:;"):
            return False                                # typing in front of a word: no pair
        cursor.insertText(ch + close)
        cursor.movePosition(QTextCursor.Left)
        self.setTextCursor(cursor)
        return True

    def toggle_comment(self) -> None:
        """Ctrl+/ : add or remove "# " at the start of the selected lines."""
        cursor = self.textCursor()
        doc = self.document()
        first = doc.findBlock(cursor.selectionStart()).blockNumber()
        last_block = doc.findBlock(cursor.selectionEnd())
        if cursor.hasSelection() and cursor.selectionEnd() == last_block.position() \
                and last_block.blockNumber() > first:
            last_block = last_block.previous()          # selection ends at the start of a line
        last = last_block.blockNumber()
        blocks = [doc.findBlockByNumber(n) for n in range(first, last + 1)]
        code_lines = [b for b in blocks if b.text().strip()]
        if not code_lines:
            return
        uncomment = all(b.text().lstrip().startswith("#") for b in code_lines)
        column = min(len(b.text()) - len(b.text().lstrip()) for b in code_lines)
        edit = QTextCursor(doc)
        edit.beginEditBlock()
        for b in code_lines:
            text = b.text()
            c = QTextCursor(b)
            if uncomment:
                at = len(text) - len(text.lstrip())
                width = 2 if text[at:at + 2] == "# " else 1
                c.setPosition(b.position() + at)
                c.setPosition(b.position() + at + width, QTextCursor.KeepAnchor)
                c.removeSelectedText()
            else:
                c.setPosition(b.position() + column)
                c.insertText("# ")
        edit.endEditBlock()

    # ----- mistakes underlined while typing ------------------------------

    def set_live_checks_enabled(self, enabled: bool) -> None:
        self.live_checks_enabled = enabled
        if enabled:
            self.run_live_check()
        else:
            self._set_live_error(None)

    def run_live_check(self) -> None:
        """Compile (never run) the code and underline the first syntax mistake."""
        if not self.live_checks_enabled or self.isReadOnly():
            self._set_live_error(None)
            return
        error = find_syntax_error(self.toPlainText())
        self._set_live_error(error)
        if error is not None and self._live_hidden_while_typing():
            self._set_live_error(None)

    def _live_hidden_while_typing(self) -> bool:
        """True when the mistake is on the line being typed, with the cursor at its end:
        "if x > 3" isn't wrong yet, the colon may be on its way."""
        e = self.live_error
        if e is None:
            return False
        cursor = self.textCursor()
        block = cursor.block()
        return (self.hasFocus() and block.blockNumber() + 1 == e.line
                and not block.text()[cursor.positionInBlock():].strip())

    def _set_live_error(self, error: LiveError | None) -> None:
        if error != self.live_error:
            self.live_error = error
            self._highlight_current_line()

    def live_error_tip(self) -> str | None:
        """The underlined mistake: Python's own message, how to read it, and what it means."""
        e = self.live_error
        if e is None:
            return None
        code = self.toPlainText()
        try:
            compile(code, "<your code>", "exec", dont_inherit=True)
            python_says = f"{e.type}: {e.message}"
        except SyntaxError as exc:
            python_says = user_traceback(exc, code).rstrip()
        except (ValueError, OverflowError, RecursionError, MemoryError):
            python_says = f"{e.type}: {e.message}"
        guide = guide_text(ErrorInfo(e.type, e.message, e.line), code, python_says)
        guide = guide.replace(" (highlighted in your code)", " (underlined in your code)")
        return ("<b>Python says:</b><pre style='margin:4px 0'>" + html.escape(python_says) + "</pre>"
                + html.escape(guide).replace("\n", "<br>").replace("  ", "&nbsp;&nbsp;"))

    # ----- help on hover --------------------------------------------------

    def help_at(self, pos) -> str | None:
        """Tooltip text for a point in the viewport, or None."""
        cursor = self.cursorForPosition(pos)
        rect = self.cursorRect(cursor)
        if abs(rect.center().y() - pos.y()) > self.fontMetrics().height():
            return None                       # below the last line
        block = cursor.block()
        column = cursor.positionInBlock()
        e = self.live_error
        if e is not None and block.blockNumber() + 1 == e.line and e.start <= column <= e.end:
            return self.live_error_tip()
        if not self.hover_help_enabled:
            return None
        text = block.text()
        # Ignore the mouse when it's past the end of the line text.
        end_x = self.cursorRect(QTextCursor(block)).left() + self.fontMetrics().horizontalAdvance(text)
        if pos.x() > end_x + 2:
            return None
        return describe_word(self.toPlainText(), cursor.position())

    def viewportEvent(self, event):
        if event.type() == QEvent.ToolTip:
            text = self.help_at(event.pos())
            if text:
                QToolTip.showText(event.globalPos(), text, self.viewport())
            else:
                QToolTip.hideText()
                event.ignore()
            return True
        return super().viewportEvent(event)

    # ----- word suggestions (auto-complete) ------------------------------

    def set_completion_enabled(self, enabled: bool) -> None:
        self.completion_enabled = enabled
        if not enabled:
            self.hide_completion()

    def completion_visible(self) -> bool:
        return self._popup is not None and self._popup.isVisible()

    def hide_completion(self) -> None:
        if self._popup is not None:
            self._popup.hide()
        self._completion_forced = False

    def update_completion(self, forced: bool = False) -> None:
        """Show, narrow or hide the suggestion list for the word at the cursor."""
        if not self.completion_enabled or self.isReadOnly() or self.textCursor().hasSelection():
            self.hide_completion()
            return
        forced = forced or self._completion_forced
        prefix, items = suggest(self.toPlainText(), self.textCursor().position(), forced)
        if not items:
            self.hide_completion()
            return
        if self._popup is None:
            self._popup = CompletionPopup(self)
            self._popup.chosen.connect(self.accept_completion)
        self._completion_forced = forced
        self._popup.show_items(items)

    def accept_completion(self) -> None:
        if not self.completion_visible():
            return
        choice = self._popup.current()
        self.hide_completion()
        if choice is None:
            return
        cursor = self.textCursor()
        pos = cursor.position()
        prefix, start = word_before(self.toPlainText(), pos)
        text, back = insertion(choice, self._char_at(0))
        cursor.beginEditBlock()
        cursor.setPosition(start)
        cursor.setPosition(pos, QTextCursor.KeepAnchor)
        cursor.insertText(text)
        cursor.endEditBlock()
        cursor.movePosition(QTextCursor.Left, n=back)
        self.setTextCursor(cursor)
        self.setFocus()

    def _completion_key(self, event) -> bool:
        """Keys the open suggestion list uses. Returns True if handled."""
        key = event.key()
        if key == Qt.Key_Space and event.modifiers() & Qt.ControlModifier:
            self.update_completion(forced=True)
            return True
        if not self.completion_visible():
            return False
        moves = {Qt.Key_Up: -1, Qt.Key_Down: 1, Qt.Key_PageUp: -VISIBLE_ROWS, Qt.Key_PageDown: VISIBLE_ROWS}
        if key in moves:
            self._popup.move_selection(moves[key])
            return True
        if key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Tab):
            self.accept_completion()
            return True
        if key == Qt.Key_Escape:
            self.hide_completion()
            return True
        return False

    def keyPressEvent(self, event):
        if self.isReadOnly():
            # Edits through QTextCursor ignore read-only, so skip every helper.
            self.hide_completion()
            super().keyPressEvent(event)
            return
        if self._completion_key(event):
            return
        was_open = self.completion_visible()
        self._handle_key(event)
        # After the key: update the list for word characters, a dot, or Backspace
        # while it's open; anything else (space, brackets, arrows…) closes it.
        text = event.text()
        typed_word = len(text) == 1 and (text.isalnum() or text in "_.") \
            and not (event.modifiers() & Qt.ControlModifier)
        if typed_word or (was_open and event.key() == Qt.Key_Backspace):
            self.update_completion()
        elif was_open and event.key() not in (Qt.Key_Shift, Qt.Key_Control, Qt.Key_Alt):
            self.hide_completion()

    def mousePressEvent(self, event):
        self.hide_completion()
        super().mousePressEvent(event)

    def focusOutEvent(self, event):
        self.hide_completion()
        super().focusOutEvent(event)
        self._live_timer.start()        # leaving the editor: show any mistake on the last line too

    def _handle_key(self, event):
        key = event.key()
        cursor = self.textCursor()

        if key == Qt.Key_Slash and event.modifiers() & Qt.ControlModifier:
            self.toggle_comment()
            return
        if event.text() and len(event.text()) == 1 and not (event.modifiers() & Qt.ControlModifier) \
                and self._type_pair_char(event.text()):
            return

        if key == Qt.Key_Backspace and not cursor.hasSelection():
            before, after = self._char_at(-1), self._char_at(0)
            if before in PAIRS and PAIRS[before] == after:   # ( | )  ->  delete both
                cursor.deletePreviousChar()
                cursor.deleteChar()
                return

        if key == Qt.Key_Tab and not cursor.hasSelection():
            cursor.insertText(INDENT)
            return
        if key == Qt.Key_Tab:
            self._shift_selection(indent=True)
            return
        if key == Qt.Key_Backtab:
            self._shift_selection(indent=False)
            return

        if key in (Qt.Key_Return, Qt.Key_Enter):
            # Keep the current indentation; indent one more level after ':'
            line = cursor.block().text()[: cursor.positionInBlock()]
            indent = line[: len(line) - len(line.lstrip())]
            if line.rstrip().endswith(":"):
                indent += INDENT
            cursor.insertText("\n" + indent)
            self.ensureCursorVisible()
            return

        if key == Qt.Key_Backspace and not cursor.hasSelection():
            # Backspace in leading spaces removes one whole indent level.
            before = cursor.block().text()[: cursor.positionInBlock()]
            if before and before.strip() == "" and len(before) % 4 == 0:
                for _ in range(4):
                    cursor.deletePreviousChar()
                return

        super().keyPressEvent(event)

    def _shift_selection(self, indent: bool):
        cursor = self.textCursor()
        doc = self.document()
        start = doc.findBlock(cursor.selectionStart())
        end = doc.findBlock(cursor.selectionEnd())
        cursor.beginEditBlock()
        block = start
        while True:
            c = QTextCursor(block)
            if indent:
                c.insertText(INDENT)
            else:
                text = block.text()
                remove = len(text) - len(text.lstrip(" "))
                for _ in range(min(4, remove)):
                    c.deleteChar()
            if block == end:
                break
            block = block.next()
        cursor.endEditBlock()
