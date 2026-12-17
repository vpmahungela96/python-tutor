"""Lesson screen: explanation and task on the left, the exercise on the right.

Exercise kinds (see course.models.KINDS):
  code / fix  write or repair code in the editor; checked by running tests
  predict     read a program (read-only) and type what it will print
  order       drag lines into the right order; the result is run against tests
  quiz        multiple-choice questions

A practice session (start_practice) goes through several finished lessons
again, each with fresh values when the lesson has versions.
"""

import json

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QFont, QKeySequence
from PySide6.QtWidgets import (QLabel, QSizePolicy, QSplitter, QTabWidget,
                               QTextBrowser, QToolBar, QVBoxLayout, QWidget)

from ai import TutorContext
from checker import CheckResult, Checker
from course import Lesson, Library
from course.answers import check_prediction, check_quiz, shuffle_lines
from course.compare import render as render_comparison
from progress import ProgressStore

from .ai_panel import AIPanel
from .exercise_panels import OrderPanel, PredictBox, QuizPanel
from .markdown_view import set_markdown
from .solution_dialog import SolutionDialog
from .step_view import open_step_view
from .theme import theme
from .workspace import CodeWorkspace

SOLUTION_AFTER = 3        # failed checks (after all hints) before the solution can be seen
RESET_LABELS = {"code": "↺ Reset code", "fix": "↺ Reset code", "predict": "↺ Clear answer",
                "order": "↺ Shuffle again", "quiz": "↺ Clear answers"}


class LessonScreen(QWidget):
    go_home = Signal()
    open_lesson = Signal(str)            # lesson key (Next button)
    progress_changed = Signal()
    celebrate = Signal(str, str)         # title, message
    practice_finished = Signal(int, int)  # right first time, total
    reference_requested = Signal()

    def __init__(self, library: Library, progress: ProgressStore, parent=None):
        super().__init__(parent)
        self.library = library
        self.progress = progress
        self.lesson: Lesson | None = None
        self.passed = False              # ever passed
        self.solved_now = False          # passed during this visit (practice needs this)
        self.checks_this_visit = 0
        self.predict_tried = False       # predict: Run unlocks after the first guess
        self.hints_shown = 0
        self.checking = False
        self._dirty = False              # unsaved answer in a non-editor exercise
        self.practice: list[str] | None = None
        self.practice_pos = 0
        self.practice_right = 0
        self._code_size = 12
        self.failed_attempts = 0         # failed checks so far (unlocks the solution)
        self.used_solution_now = False   # looked at the solution during this visit

        # ----- toolbar -----
        toolbar = QToolBar()
        toolbar.setMovable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonTextOnly)
        home = QAction("← Home", self)
        home.triggered.connect(self._home)
        toolbar.addAction(home)
        toolbar.addSeparator()

        self.title_label = QLabel()
        self.title_label.setStyleSheet("font-weight: bold; font-size: 11pt; padding: 0 8px;")
        toolbar.addWidget(self.title_label)
        spacer = QWidget()
        spacer.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        toolbar.addWidget(spacer)

        self.run_act = QAction("▶ Run", self, shortcut=QKeySequence("F5"), toolTip="Run your code (F5)")
        self.run_act.triggered.connect(self._run)
        self.stop_act = QAction("■ Stop", self, shortcut=QKeySequence("Shift+F5"), toolTip="Stop (Shift+F5)")
        self.stop_act.triggered.connect(self._stop)
        self.check_act = QAction("✓ Check", self, shortcut=QKeySequence("Ctrl+Return"),
                                 toolTip="Check your answer (Ctrl+Enter)")
        self.check_act.triggered.connect(self._check)
        self.step_act = QAction("👣 Step", self, shortcut=QKeySequence("F10"),
                                toolTip="Run the code one line at a time and watch the variables (F10)")
        self.step_act.triggered.connect(self._step)
        self.hint_act = QAction("💡 Hint", self, toolTip="Show the next hint")
        self.hint_act.triggered.connect(self._hint)
        self.solution_act = QAction("🆘 Solution", self)
        self.solution_act.triggered.connect(self._show_solution)
        self.reset_act = QAction("↺ Reset code", self)
        self.reset_act.triggered.connect(self._reset)
        self.version_act = QAction("🔀 New version", self,
                                   toolTip="Practise the same skill with different values")
        self.version_act.triggered.connect(self._new_version)
        self.next_act = QAction("Next →", self)
        self.next_act.triggered.connect(self._next)
        self.ref_act = QAction("📖 Reference", self, toolTip="Cheat sheet of everything you've learned (F1)")
        self.ref_act.triggered.connect(lambda: self.reference_requested.emit())
        self.ai_act = QAction("🤖 Ask AI", self, toolTip="Ask the AI helper about your code")
        self.ai_act.triggered.connect(self.show_ai)
        self.ai_act.setVisible(False)
        for act in (self.run_act, self.stop_act, self.check_act, self.step_act, self.hint_act,
                    self.solution_act, self.reset_act,
                    self.version_act, self.ref_act, self.ai_act):
            toolbar.addAction(act)
        self._toolbar = toolbar
        toolbar.addSeparator()
        toolbar.addAction(self.next_act)

        # ----- body -----
        self.text = QTextBrowser()
        self.text.setOpenExternalLinks(True)
        self.text.document().setDefaultFont(QFont("Segoe UI", 11))
        self.text.setStyleSheet("QTextBrowser { padding: 8px; }")

        self.ai_panel = AIPanel(self._tutor_context)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.text, "📖 Lesson")
        self.tabs.addTab(self.ai_panel, "🤖 Ask AI")
        self.tabs.setTabVisible(1, False)
        self.ai_enabled = False

        self.workspace = CodeWorkspace()
        self.workspace.running_changed.connect(lambda _: self._update_actions())
        self.predict_box = PredictBox()
        self.order_panel = OrderPanel()
        self.quiz_panel = QuizPanel()
        self.workspace.add_panel(self.predict_box, 2)
        self.workspace.add_panel(self.order_panel, 5)
        self.workspace.add_panel(self.quiz_panel, 5)
        for panel in (self.predict_box, self.order_panel, self.quiz_panel):
            panel.changed.connect(self._answer_changed)

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(self.tabs)
        splitter.addWidget(self.workspace)
        splitter.setSizes([400, 600])

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(toolbar)
        layout.addWidget(splitter)

        self.checker = Checker(self)
        self.checker.checked.connect(self._on_checked)
        theme.changed.connect(self._rerender)

    # ----- AI helper --------------------------------------------------

    def set_ai(self, settings) -> None:
        self.ai_enabled = settings.ai_enabled
        self.ai_panel.set_settings(settings)
        self.tabs.setTabVisible(1, self.ai_enabled)
        self.ai_act.setVisible(self.ai_enabled)
        if not self.ai_enabled:
            self.tabs.setCurrentIndex(0)

    def show_ai(self) -> None:
        if self.ai_enabled:
            self.tabs.setCurrentWidget(self.ai_panel)
            self.ai_panel.input.setFocus()

    def _tutor_context(self) -> TutorContext:
        lesson = self.lesson
        if lesson is None:
            return TutorContext(mode="lesson")
        code = self.workspace.code()
        task = lesson.task
        if lesson.kind == "order":
            code = self.order_panel.code()
            task += "\n\n(The learner is putting given lines in order. Don't tell them the order.)"
        elif lesson.kind == "predict":
            task += ("\n\n(The learner must predict what this program prints. Their guess so far:\n"
                     + (self.predict_box.text() or "(none)") + "\nDon't tell them the output.)")
        elif lesson.kind == "quiz":
            code = ""
            task += "\n\nQuiz questions (don't reveal the answers):\n" + "\n".join(
                f"{i}. {q.question} Choices: {'; '.join(q.choices)}"
                for i, q in enumerate(lesson.questions, 1))
        return TutorContext(mode="lesson", code=code, output=self.workspace.output.text(),
                            lesson_title=lesson.title, task=task,
                            hints_shown=lesson.hints[: self.hints_shown])

    def set_text_size(self, size: int) -> None:
        self.text.document().setDefaultFont(QFont("Segoe UI", size))
        self.quiz_panel.set_font_size(size)
        self._rerender()

    def set_code_size(self, size: int) -> None:
        self._code_size = size
        self.workspace.set_font_size(size)
        self.order_panel.set_font_size(size)
        self.predict_box.set_font_size(size)

    def _rerender(self) -> None:
        if self.lesson is not None:
            self._render()

    # ----- opening and leaving ----------------------------------------

    def show_lesson(self, lesson: Lesson, fresh: bool = False) -> None:
        """Open a lesson. fresh=True (practice) starts over with new values."""
        self.leave()
        saved = self.progress.get(lesson.key)
        if fresh:
            lesson = lesson.variant(saved.variant + 1)
            self.progress.set_variant(lesson.key, lesson.variant_index, self._blank_answer(lesson))
            answer = None
        else:
            lesson = lesson.variant(saved.variant)
            answer = saved.saved_code
        self.lesson = lesson
        self.passed = saved.passed
        self.solved_now = False
        self.checks_this_visit = 0
        self.predict_tried = False
        self.used_solution_now = False
        self.failed_attempts = 0 if (fresh or saved.passed) else saved.attempts
        self.hints_shown = 0 if fresh else min(saved.hints_used, len(lesson.hints))
        self._setup_exercise(lesson, answer)
        self.workspace.output.clear()
        self._update_title()
        self.ai_panel.reset()             # each lesson starts a fresh AI conversation
        self.tabs.setCurrentIndex(0)
        self._render()
        self._update_actions()
        if fresh:
            self.workspace.output.write("🔁 Practice: solve it again"
                                        + (" (new values!)" if lesson.variant_count > 1 else "")
                                        + ".\n", "info")

    def _blank_answer(self, lesson: Lesson) -> str:
        return lesson.starter_code if lesson.kind in ("code", "fix") else ""

    def _setup_exercise(self, lesson: Lesson, answer: str | None) -> None:
        kind = lesson.kind
        ws = self.workspace
        ws.show_editor(kind in ("code", "fix", "predict"))
        ws.set_read_only(kind == "predict")
        self.predict_box.setVisible(kind == "predict")
        self.order_panel.setVisible(kind == "order")
        self.quiz_panel.setVisible(kind == "quiz")
        self.reset_act.setText(RESET_LABELS[kind])
        self.reset_act.setToolTip({"code": "Go back to the starter code (Ctrl+Z undoes it)",
                                   "fix": "Go back to the broken code (Ctrl+Z undoes it)",
                                   "order": "Mix the lines up again"}.get(kind, ""))
        self.next_act.setToolTip("Go to the next lesson")

        if kind in ("code", "fix"):
            ws.set_code(answer if answer is not None else lesson.starter_code)
            ws.editor.setFocus()
        elif kind == "predict":
            ws.set_code(lesson.starter_code)
            self.predict_box.set_text(answer or "")
            self.predict_tried = bool(answer) and self.passed
            self.predict_box.edit.setFocus()
        elif kind == "order":
            lines = lesson.order_lines()
            saved = answer.splitlines() if answer else []
            self.order_panel.set_lines(saved if sorted(saved) == sorted(lines) else shuffle_lines(lines))
            ws.set_code(self.order_panel.code())
        elif kind == "quiz":
            ws.set_code("")
            self.quiz_panel.set_questions(lesson.questions)
            try:
                self.quiz_panel.set_picks(json.loads(answer) if answer else [])
            except (ValueError, TypeError):
                pass
        self._dirty = False

    def _answer(self) -> str:
        """The learner's current answer, as saved in the progress database."""
        kind = self.lesson.kind
        if kind == "predict":
            return self.predict_box.text()
        if kind == "order":
            return "\n".join(self.order_panel.lines())
        if kind == "quiz":
            return json.dumps(self.quiz_panel.picks())
        return self.workspace.code()

    def _answer_changed(self) -> None:
        self._dirty = True
        if self.lesson is not None and self.lesson.kind == "order":
            self.workspace.set_code(self.order_panel.code())

    def leave(self) -> None:
        """Save the learner's answer and stop anything running."""
        if self.lesson is None:
            return
        self.workspace.stop()
        self.checker.stop()
        if self.checking:
            self.checking = False
        editor_changed = self.lesson.kind in ("code", "fix") and self.workspace.editor.document().isModified()
        if editor_changed or self._dirty:
            self.progress.save_code(self.lesson.key, self._answer())
            self.workspace.editor.document().setModified(False)
            self._dirty = False

    def _home(self) -> None:
        if self.practice is not None:
            self.practice = None
        self.go_home.emit()

    # ----- display ----------------------------------------------------

    def _update_title(self) -> None:
        lesson = self.lesson
        if self.practice is not None:
            where = f"🔁 Practice {self.practice_pos + 1} of {len(self.practice)}"
        else:
            n, total = self.library.position(lesson)
            where = f"{n} of {total}"
        self.title_label.setText(f"{lesson.unit}  ·  {lesson.title}   ({where})")

    def _render(self) -> None:
        lesson = self.lesson
        parts = [f"# {lesson.title}"]
        badges = []
        if lesson.kind != "code":
            badges.append(f"**{lesson.kind_label}**")
        if lesson.variant_count > 1:
            badges.append(f"*Version {lesson.variant_index + 1} of {lesson.variant_count}*")
        if badges:
            parts.append("  ·  ".join(badges))
        if self.practice is not None:
            parts.append("🔁 **Practice**: " + ("✅ solved!" if self.solved_now else "solve it again"))
        elif self.passed:
            helped = lesson.key in self.progress.helped_keys()
            parts.append("✅ **Completed**" + (" *(with help: try it again in 🔁 Practice)*" if helped else ""))
        if lesson.explanation.strip():
            parts.append(lesson.explanation.strip())
        task = lesson.task.strip()
        if task or lesson.kind != "quiz":
            parts += ["---", "## Your task", task or self._default_task(lesson)]
        for i in range(self.hints_shown):
            parts.append(f"**Hint {i + 1}:** {lesson.hints[i]}")
        set_markdown(self.text, "\n\n".join(parts))

    @staticmethod
    def _default_task(lesson: Lesson) -> str:
        return {"predict": "Read the program on the right and type exactly what it will print.",
                "order": "Put the lines on the right in the order that makes the program work.",
                "fix": "The program on the right has a bug. Find it and fix it."}.get(lesson.kind, "")

    def _update_actions(self) -> None:
        lesson = self.lesson
        kind = lesson.kind if lesson else "code"
        running = self.workspace.is_running()
        busy = running or self.checking
        self.run_act.setVisible(kind != "quiz")
        self.stop_act.setVisible(kind != "quiz")
        can_run = kind != "predict" or self.predict_tried
        self.run_act.setEnabled(not busy and can_run)
        self.run_act.setToolTip("Run the code (F5)" if can_run
                                else "Make your prediction first, then you can run it")
        self.stop_act.setEnabled(running)
        self.step_act.setVisible(kind != "quiz")
        self.step_act.setEnabled(not busy and can_run)
        self.check_act.setEnabled(not busy)
        self.reset_act.setEnabled(not busy)
        self.version_act.setVisible(lesson is not None and lesson.variant_count > 1)
        self.version_act.setEnabled(not busy)
        hints = lesson.hints if lesson else []
        self.hint_act.setVisible(bool(hints))
        self.hint_act.setEnabled(self.hints_shown < len(hints))
        remaining = len(hints) - self.hints_shown
        self.hint_act.setToolTip(f"Show the next hint ({remaining} left)" if remaining
                                 else "No more hints for this lesson")
        self.solution_act.setVisible(self._has_solution())
        unlocked = self._solution_unlocked()
        self.solution_act.setEnabled(not busy and unlocked)
        self.solution_act.setToolTip(
            "See a solution, with every line explained" if unlocked else
            f"Available once you've used all the hints and tried {SOLUTION_AFTER} times. "
            "Keep going: you can do it!")

        if self.practice is not None:
            last = self.practice_pos + 1 >= len(self.practice)
            self.next_act.setText(("Finish ✓" if last else "Next →") if self.solved_now
                                  else ("Skip and finish" if last else "Skip →"))
            self.next_act.setEnabled(not busy)
        else:
            has_next = lesson is not None and self.library.next_lesson(lesson) is not None
            self.next_act.setText("Next →")
            self.next_act.setEnabled(self.passed and has_next and not busy)
        self.workspace.set_locked(busy)
        for panel in (self.order_panel, self.quiz_panel, self.predict_box):
            panel.set_locked(busy)

    # ----- actions ----------------------------------------------------

    def _run(self) -> None:
        if self.checking or self.lesson is None:
            return
        if self.lesson.kind == "order":
            self.workspace.set_code(self.order_panel.code())
        self.workspace.run()

    def _stop(self) -> None:
        self.workspace.stop()

    def _step(self) -> None:
        lesson = self.lesson
        if lesson is None or lesson.kind == "quiz" or not self.step_act.isEnabled():
            return
        code = self.order_panel.code() if lesson.kind == "order" else self.workspace.code()
        inputs = []
        if lesson.tests is not None and lesson.tests.mode == "output" and lesson.tests.runs:
            inputs = list(lesson.tests.runs[0].inputs)
        open_step_view(self, code, inputs, self._code_size)

    def _check(self) -> None:
        if self.lesson is None or self.checking or self.workspace.is_running():
            return
        kind = self.lesson.kind
        if kind == "predict":
            self._check_prediction()
            return
        if kind == "quiz":
            self._check_quiz()
            return
        if kind == "order":
            code = self.order_panel.code()
            self.workspace.set_code(code)
        else:
            code = self.workspace.code()
        self.progress.save_code(self.lesson.key, self._answer())
        self.workspace.editor.document().setModified(False)
        self._dirty = False
        self.checking = True
        self._update_actions()
        out = self.workspace.output
        out.clear()
        self.workspace.editor.clear_error_line()
        out.write("Checking your code…\n", "info")
        self.checker.check(code, self.lesson.tests)

    def _check_prediction(self) -> None:
        guess = self.predict_box.text()
        if not guess.strip():
            self.workspace.output.clear()
            self.workspace.output.write("Type what you think the program will print first.\n", "info")
            return
        ok, line = check_prediction(guess, self.lesson.tests.runs[0].expected)
        was_tried = self.predict_tried
        self.predict_tried = True
        if ok:
            result = CheckResult(True, "Right! That's exactly what it prints.", [])
        else:
            details = [f"Line {line} of your answer is different from what the program prints."]
            details.append("Click ▶ Run to see what really happens, then work out why."
                           if not was_tried else "Compare your answer with the output from ▶ Run.")
            result = CheckResult(False, "Not quite.", details)
        self._show_result(result)

    def _check_quiz(self) -> None:
        picks = self.quiz_panel.picks()
        results = check_quiz(self.lesson.questions, picks)
        self.quiz_panel.show_results(results)
        right, total = sum(results), len(results)
        if right == total:
            result = CheckResult(True, f"All {total} right!" if total > 1 else "Right!", [])
        else:
            unanswered = sum(p is None for p in picks)
            details = [f"{unanswered} question(s) not answered yet."] if unanswered else []
            result = CheckResult(False, f"{right} of {total} right. Look again at the ones marked ✗.",
                                 details)
        self._show_result(result)

    def _on_checked(self, result: CheckResult) -> None:
        if not self.checking:
            return                         # the learner left while it was checking
        self.checking = False
        self._show_result(result)

    def _show_result(self, result: CheckResult) -> None:
        """Common to every exercise kind: record, report, celebrate."""
        lesson = self.lesson
        first_pass = result.passed and not self.passed
        first_solve_today = result.passed and self.progress.solved_today() == 0
        self.checks_this_visit += 1
        self.progress.record_check(lesson.key, result.passed, self._answer())
        self._dirty = False

        out = self.workspace.output
        out.clear()
        out.write(("✓ " if result.passed else "✗ ") + result.summary + "\n",
                  "success" if result.passed else "fail")
        # With a comparison, its last detail is a plain-text version: show the table instead.
        details = result.details[:-1] if result.comparison else result.details
        for detail in details:
            out.write("\n" + detail + "\n", "output")
        if result.comparison:
            for text, kind in render_comparison(result.comparison):
                out.write(text, kind)
        # Python's own error message, how to read it, then what it means in simple English.
        for text, kind in result.error_parts:
            out.write(text, kind)
        out.show_from()                         # the result starts at the top
        if result.error_line:
            if lesson.kind == "order":
                self.order_panel.list.setCurrentRow(result.error_line - 1)
            else:
                self.workspace.editor.mark_error_line(result.error_line)

        if result.passed:
            if first_solve_today:
                streak = self.progress.streak()
                if streak >= 2:
                    out.write(f"\n🔥 {streak}-day streak! Keep it going tomorrow.\n", "success")
            if self.practice is not None:
                self._practice_solved(out)
            else:
                self._lesson_solved(out, first_pass)
        else:
            was_unlocked = self._solution_unlocked()
            self.failed_attempts += 1
            if self.hints_shown < len(lesson.hints):
                out.write("\nStuck? Click 💡 Hint.\n", "info")
            elif self.ai_enabled:
                out.write("\nStill stuck? Click 🤖 Ask AI for help.\n", "info")
            if self._solution_unlocked() and not was_unlocked:
                out.write("\nIf you're really stuck, you can now look at a solution: click 🆘 Solution.\n",
                          "info")
        self._update_actions()

    def _lesson_solved(self, out, first_pass: bool) -> None:
        lesson = self.lesson
        self.passed = True
        self.solved_now = True
        nxt = self.library.next_lesson(lesson)
        if first_pass and lesson.key in self.progress.helped_keys():
            out.write("\nDone, with help. It will come back in 🔁 Practice tomorrow, "
                      "so you can try it on your own.\n", "info")
        if first_pass:
            self._celebrate_milestones(lesson)
        if nxt is None:
            out.write("\n🎉 You finished every lesson in this pack!\n", "success")
        elif first_pass:
            end = "" if nxt.title[-1:] in ".?!" else "."
            out.write(f"\nNext lesson unlocked: {nxt.title}{end} Click Next → to continue.\n", "info")
        if lesson.variant_count > 1:
            out.write("\nWant more practice? Click 🔀 New version.\n", "info")
        if first_pass:
            self._render()
            self.progress_changed.emit()

    def _celebrate_milestones(self, lesson: Lesson) -> None:
        pack = self.library.pack(lesson.pack_id)
        if pack is None:
            return
        passed = self.progress.passed_keys()
        if all(l.key in passed for l in pack.lessons):
            self.celebrate.emit(f"🏆 You finished {pack.name}!",
                                f"All {len(pack.lessons)} lessons done. That's a real achievement. "
                                "Keep your skills sharp with 🔁 Practice on the Home screen.")
            return
        unit = next((u for u in pack.units if any(l.key == lesson.key for l in u.lessons)), None)
        if unit and all(l.key in passed for l in unit.lessons):
            self.celebrate.emit(f"🎉 Unit complete: {unit.name}",
                                f"You finished all {len(unit.lessons)} lessons in this unit. Great work!")

    # ----- solution (a way out when stuck) ----------------------------

    def _has_solution(self) -> bool:
        lesson = self.lesson
        return lesson is not None and (lesson.kind in ("predict", "quiz") or bool(lesson.solution))

    def _solution_unlocked(self) -> bool:
        if not self._has_solution():
            return False
        if self.solved_now or (self.passed and self.practice is None):
            return True                      # already solved: free to compare with a model answer
        hints_done = self.hints_shown >= len(self.lesson.hints)
        return hints_done and self.failed_attempts >= SOLUTION_AFTER

    def _show_solution(self) -> None:
        lesson = self.lesson
        if lesson is None or not self._solution_unlocked():
            return
        solved = self.solved_now or (self.passed and self.practice is None)
        dialog = SolutionDialog(lesson, self._code_size - 1, self)
        dialog.exec()
        if not solved:
            self.used_solution_now = True
            self.progress.mark_helped(lesson.key)
        if not dialog.applied:
            return
        if lesson.kind in ("code", "fix"):
            self.workspace.replace_code(lesson.solution.strip("\n") + "\n")
            self.workspace.output.clear()
            self.workspace.output.write("The solution is in the editor (Ctrl+Z brings your own code back).\n"
                                        "Click ▶ Run to watch it work, or 👣 Step to follow it line by line.\n",
                                        "info")
        elif lesson.kind == "order":
            self.order_panel.set_lines(lesson.order_lines())
            self._answer_changed()
        elif lesson.kind == "predict":
            self.predict_box.set_text(lesson.tests.runs[0].expected)
            self.predict_tried = True
        elif lesson.kind == "quiz":
            self.quiz_panel.set_picks([q.answer for q in lesson.questions])
            self._answer_changed()
        self._update_actions()

    def _hint(self) -> None:
        if self.lesson and self.hints_shown < len(self.lesson.hints):
            self.hints_shown += 1
            if self.practice is None:
                self.progress.set_hints_used(self.lesson.key, self.hints_shown)
            self._render()
            self.text.verticalScrollBar().setValue(self.text.verticalScrollBar().maximum())
            self._update_actions()

    def _reset(self) -> None:
        lesson = self.lesson
        if lesson is None:
            return
        out = self.workspace.output
        out.clear()
        if lesson.kind in ("code", "fix"):
            self.workspace.replace_code(lesson.starter_code)
            out.write("Code reset to the start. Changed your mind? Press Ctrl+Z to get your code back.\n",
                      "info")
            self.workspace.editor.setFocus()
        elif lesson.kind == "predict":
            self.predict_box.set_text("")
        elif lesson.kind == "order":
            self.order_panel.set_lines(shuffle_lines(lesson.order_lines()))
            self._answer_changed()
        elif lesson.kind == "quiz":
            self.quiz_panel.clear()
            self._answer_changed()

    def _new_version(self) -> None:
        lesson = self.lesson
        if lesson is None or lesson.variant_count < 2:
            return
        self.lesson = lesson.variant(lesson.variant_index + 1)
        self.progress.set_variant(self.lesson.key, self.lesson.variant_index, self._blank_answer(self.lesson))
        if self.lesson.kind in ("code", "fix"):
            self.workspace.replace_code(self.lesson.starter_code)   # Ctrl+Z still brings old code back
        else:
            self._setup_exercise(self.lesson, None)
        self.predict_tried = False
        self.solved_now = False
        out = self.workspace.output
        out.clear()
        out.write(f"Version {self.lesson.variant_index + 1} of {self.lesson.variant_count}: "
                  "same skill, new values.\n", "info")
        self._render()
        self._update_actions()

    def _next(self) -> None:
        if self.practice is not None:
            self._practice_next()
            return
        nxt = self.library.next_lesson(self.lesson) if self.lesson else None
        if nxt is not None:
            self.open_lesson.emit(nxt.key)

    # ----- practice ---------------------------------------------------

    def start_practice(self, keys: list[str]) -> bool:
        lessons = [k for k in keys if self.library.find(k) is not None]
        if not lessons:
            return False
        self.practice = lessons
        self.practice_pos = 0
        self.practice_right = 0
        self._open_practice_item()
        return True

    def _open_practice_item(self) -> None:
        lesson = self.library.find(self.practice[self.practice_pos])
        self.show_lesson(lesson, fresh=True)

    def _practice_solved(self, out) -> None:
        first_time = self.checks_this_visit == 1 and not self.solved_now and not self.used_solution_now
        if not self.solved_now:
            self.solved_now = True
            days = self.progress.record_practice(self.lesson.key, first_time)
            if first_time:
                self.practice_right += 1
            when = "tomorrow" if days == 1 else f"in {days} days"
            out.write(("\n⭐ Right first time!" if first_time else "\n✓ Solved.")
                      + f" This one will come back {when}.\n", "info")
            self._render()
        last = self.practice_pos + 1 >= len(self.practice)
        out.write("\nClick Finish ✓ to end the practice.\n" if last else "\nClick Next → for the next one.\n",
                  "info")

    def _practice_next(self) -> None:
        if not self.solved_now and self.lesson is not None:
            self.progress.record_practice(self.lesson.key, False)   # skipped: back to box 1
        self.practice_pos += 1
        if self.practice_pos >= len(self.practice):
            right, total = self.practice_right, len(self.practice)
            self.leave()
            self.practice = None
            self.practice_finished.emit(right, total)
            return
        self._open_practice_item()
