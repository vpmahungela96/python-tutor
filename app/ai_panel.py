"""The "Ask AI" panel: a short conversation with the optional AI tutor."""

from typing import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextBrowser,
                               QVBoxLayout, QWidget)

from ai import PROVIDERS_BY_ID, QUICK_QUESTIONS, TutorContext, build_messages, chat
from settings import Settings

from .background import BackgroundTask
from .markdown_view import set_markdown
from .theme import theme

QUICK_BUTTONS = [("explain", "Explain my error"), ("hint", "Give me a hint"), ("review", "Review my code")]


class AIPanel(QWidget):
    open_settings = Signal()

    def __init__(self, get_context: Callable[[], TutorContext], parent=None):
        super().__init__(parent)
        self.get_context = get_context
        self.settings: Settings | None = None
        self.history: list[tuple[str, str]] = []          # (question, answer) sent to the AI
        self.transcript: list[tuple[str, str]] = []       # (kind, text) shown on screen
        self._pending_question = ""

        self.task = BackgroundTask(self)
        self.task.done.connect(self._on_answer)
        self.task.failed.connect(self._on_failed)

        title = QLabel("🤖 AI helper")
        title.setStyleSheet("font-weight: bold; font-size: 12pt;")
        self.using_label = QLabel()
        self.using_label.setWordWrap(True)

        self.setup_box = QWidget()
        setup_text = QLabel("The AI helper isn't set up yet. Choose a provider and a model in Settings.")
        setup_text.setWordWrap(True)
        setup_btn = QPushButton("Open Settings…")
        setup_btn.clicked.connect(self.open_settings)
        setup_layout = QVBoxLayout(self.setup_box)
        setup_layout.setContentsMargins(0, 4, 0, 4)
        setup_layout.addWidget(setup_text)
        setup_layout.addWidget(setup_btn, alignment=Qt.AlignLeft)

        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        self.view.document().setDefaultFont(QFont("Segoe UI", 10))

        self.quick_buttons = []
        quick_row = QHBoxLayout()
        for key, label in QUICK_BUTTONS:
            btn = QPushButton(label)
            btn.clicked.connect(lambda _=False, k=key, l=label: self.ask(QUICK_QUESTIONS[k], shown_as=l))
            quick_row.addWidget(btn)
            self.quick_buttons.append(btn)

        self.input = QLineEdit()
        self.input.setPlaceholderText("Ask a question about Python or your code…")
        self.input.returnPressed.connect(self._send_typed)
        self.send_btn = QPushButton("Send")
        self.send_btn.clicked.connect(self._send_typed)
        self.stop_btn = QPushButton("Stop")
        self.stop_btn.clicked.connect(self._cancel)
        input_row = QHBoxLayout()
        input_row.addWidget(self.input)
        input_row.addWidget(self.send_btn)
        input_row.addWidget(self.stop_btn)

        self.status = QLabel()
        clear_btn = QPushButton("New conversation")
        clear_btn.clicked.connect(self.reset)
        bottom = QHBoxLayout()
        bottom.addWidget(self.status, 1)
        bottom.addWidget(clear_btn)

        self.caution = QLabel("AI answers can be wrong. In lessons it gives hints, not answers.")
        self.caution.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.addWidget(title)
        layout.addWidget(self.using_label)
        layout.addWidget(self.setup_box)
        layout.addWidget(self.view, 1)
        layout.addLayout(quick_row)
        layout.addLayout(input_row)
        layout.addLayout(bottom)
        layout.addWidget(self.caution)

        theme.changed.connect(self._restyle)
        self._restyle()
        self._update()

    # ----- settings ---------------------------------------------------

    def set_settings(self, settings: Settings) -> None:
        self.settings = settings
        provider = PROVIDERS_BY_ID[settings.ai_provider]
        model = settings.ai_model() or "no model chosen"
        where = "on this computer" if provider.local else "online: your question and code are sent there"
        self.using_label.setText(f"Using {provider.name.split(' (')[0]} · {model} ({where})")
        self._update()

    def _restyle(self) -> None:
        muted = f"color: {theme.hex('muted')};"
        self.using_label.setStyleSheet(muted + " font-size: 9pt;")
        self.caution.setStyleSheet(muted + " font-size: 9pt; font-style: italic;")
        self.status.setStyleSheet(muted)
        self._render()

    # ----- conversation -----------------------------------------------

    def reset(self) -> None:
        """Start a new conversation (e.g. when a new lesson opens)."""
        self.task.cancel()
        self.history.clear()
        self.transcript.clear()
        self._render()
        self._update()

    def ask(self, question: str, shown_as: str | None = None) -> None:
        if self.task.is_busy() or not question.strip():
            return
        if self.settings is None or not self.settings.ai_ready():
            self.transcript.append(("error", "The AI helper isn't set up yet. Open Settings → AI helper."))
            self._render()
            return
        s = self.settings
        base_url, key, model = s.ai_base_url(), s.ai_key(), s.ai_model()
        messages = build_messages(self.get_context(), question, self.history)
        self._pending_question = question
        self.transcript.append(("you", shown_as or question))
        self.task.start(lambda: chat(base_url, key, model, messages))
        self._render()
        self._update()

    def _send_typed(self) -> None:
        text = self.input.text().strip()
        if text and not self.task.is_busy():
            self.input.clear()
            self.ask(text)

    def _cancel(self) -> None:
        if self.task.is_busy():
            self.task.cancel()
            self.transcript.append(("error", "Stopped."))
            self._render()
            self._update()

    def _on_answer(self, job: int, answer) -> None:
        if not self.task.current(job):
            return
        self.history.append((self._pending_question, answer))
        self.transcript.append(("ai", answer))
        self._render()
        self._update()

    def _on_failed(self, job: int, message: str) -> None:
        if not self.task.current(job):
            return
        self.transcript.append(("error", message))
        self._render()
        self._update()

    # ----- display ----------------------------------------------------

    def _render(self) -> None:
        if not self.transcript:
            text = ("*Ask anything about Python or your code. The quick buttons below send "
                    "your current code and output along with the question.*")
        else:
            parts = []
            for kind, body in self.transcript:
                if kind == "you":
                    parts.append(f"**You:** {body}")
                elif kind == "ai":
                    parts.append(f"**🤖 Tutor:**\n\n{body}")
                else:
                    parts.append(f"⚠️ *{body}*")
            if self.task.is_busy():
                parts.append("*🤖 Thinking…*")
            text = "\n\n---\n\n".join(parts)
        set_markdown(self.view, text, keep_scroll=False, to_bottom=True)

    def _update(self) -> None:
        busy = self.task.is_busy()
        ready = self.settings is not None and self.settings.ai_ready()
        self.setup_box.setVisible(not ready)
        for btn in self.quick_buttons:
            btn.setEnabled(ready and not busy)
        self.input.setEnabled(ready)
        self.send_btn.setEnabled(ready and not busy)
        self.stop_btn.setVisible(busy)
        self.status.setText("Thinking…" if busy else "")
