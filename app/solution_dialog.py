"""Showing a lesson's solution, with every line explained in plain words."""

import html

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPushButton, QTextBrowser, QVBoxLayout

from course import Lesson
from explain_code import explain_lines

from .highlighter import code_lines_html
from .theme import theme

APPLY_LABELS = {"code": "Put this code in my editor", "fix": "Put this code in my editor",
                "order": "Put the lines in order for me", "predict": "Fill in my answer",
                "quiz": "Select the right answers"}


def solution_html(lesson: Lesson, font_size: int = 11) -> str:
    c = theme.hex
    code_style = (f"font-family: Consolas, monospace; font-size: {font_size}pt; white-space: pre;"
                  f" background: {c('code_block')}; padding: 2px 8px;")
    note_style = f"color: {c('muted')}; padding: 2px 10px;"

    def code_table(code: str) -> str:
        rows = []
        explained = explain_lines(code.strip("\n"))
        coloured = code_lines_html([line for _, line, _ in explained])
        for (_, line, note), line_html in zip(explained, coloured):
            rows.append(f"<tr><td style='{code_style}'>{line_html or '&nbsp;'}</td>"
                        f"<td style='{note_style}'>{html.escape(note)}</td></tr>")
        return "<table cellspacing='0'>" + "".join(rows) + "</table>"

    if lesson.kind == "quiz":
        parts = []
        for n, q in enumerate(lesson.questions, 1):
            parts.append(f"<p><b>Question {n}.</b> {html.escape(q.question)}<br>"
                         f"✓ <b>{html.escape(q.choices[q.answer])}</b><br>"
                         f"<span style='{note_style}'>{html.escape(q.explain)}</span></p>")
        return "".join(parts)
    if lesson.kind == "predict":
        output = lesson.tests.runs[0].expected
        return ("<p><b>The program prints:</b></p>"
                f"<pre style='{code_style}'>{html.escape(output)}</pre>"
                "<p><b>Why: what each line does</b></p>" + code_table(lesson.starter_code))
    return "<p><b>A solution, line by line:</b></p>" + code_table(lesson.solution or "")


class SolutionDialog(QDialog):
    def __init__(self, lesson: Lesson, font_size: int = 11, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Solution: {lesson.title}")
        self.resize(900, 520)
        self.applied = False

        intro = QLabel("Read it slowly and make sure you understand <b>why</b> each line is there. "
                       "This lesson will come back in 🔁 Practice soon, so you can try it on your own.")
        intro.setWordWrap(True)
        view = QTextBrowser()
        view.setHtml(solution_html(lesson, font_size))

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        apply_btn = QPushButton(APPLY_LABELS.get(lesson.kind, "Use it"))
        apply_btn.clicked.connect(self._apply)
        buttons.addButton(apply_btn, QDialogButtonBox.AcceptRole)

        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(view, 1)
        layout.addWidget(buttons)

    def _apply(self) -> None:
        self.applied = True
        self.accept()
