"""Settings window: appearance and the optional AI helper. Changes apply immediately."""

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QTabWidget,
                               QVBoxLayout, QWidget)

import paths
from ai import PROVIDERS, PROVIDERS_BY_ID, chat, list_models
from settings import CODE_SIZES, TEXT_SIZES, Settings

from .background import BackgroundTask
from .theme import THEMES as VSCODE_THEMES, theme

THEMES = [("Match Windows (Dark Modern / Light Modern)", "system")] + \
         [(label, theme_id) for theme_id, (label, _, _) in VSCODE_THEMES.items()]
TABS = {"appearance": 0, "ai": 1}


class SettingsDialog(QDialog):
    def __init__(self, settings: Settings, on_change: Callable[[], None], parent=None,
                 tab: str = "appearance"):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setMinimumSize(580, 520)
        self.settings = settings
        self.on_change = on_change
        self._loading = True    # don't save while filling in the fields

        tabs = QTabWidget()
        tabs.addTab(self._appearance_tab(), "Appearance")
        tabs.addTab(self._ai_tab(), "AI helper")
        tabs.setCurrentIndex(TABS.get(tab, 0))

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.accept)
        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addWidget(buttons)

        self.task = BackgroundTask(self)
        self.task.done.connect(self._task_done)
        self.task.failed.connect(self._task_failed)
        self._task_kind = ""

        self._show_provider()
        self._loading = False

    # ----- appearance -------------------------------------------------

    def _appearance_tab(self) -> QWidget:
        s = self.settings
        self.theme_box = QComboBox()
        for label, value in THEMES:
            self.theme_box.addItem(label, value)
        self.theme_box.setCurrentIndex([v for _, v in THEMES].index(s.theme))
        self.theme_box.currentIndexChanged.connect(self._changed)

        self.code_size = QSpinBox()
        self.code_size.setRange(*CODE_SIZES)
        self.code_size.setValue(s.code_font_size)
        self.code_size.setSuffix(" pt")
        self.code_size.valueChanged.connect(self._changed)

        self.text_size = QSpinBox()
        self.text_size.setRange(*TEXT_SIZES)
        self.text_size.setValue(s.text_font_size)
        self.text_size.setSuffix(" pt")
        self.text_size.valueChanged.connect(self._changed)

        self.suggest_box = QCheckBox("Suggest words while typing")
        self.suggest_box.setToolTip("Shows a list of matching names (your variables, functions, "
                                    "print, len…) after you type 2 letters. Ctrl+Space shows it any time.")
        self.suggest_box.setChecked(s.suggestions)
        self.suggest_box.toggled.connect(self._changed)
        self.live_box = QCheckBox("Underline mistakes while typing")
        self.live_box.setToolTip("Puts a red wavy line under mistakes like a missing colon or bracket, "
                                 "before you run. Hold the mouse over it to see what's wrong.")
        self.live_box.setChecked(s.live_checks)
        self.live_box.toggled.connect(self._changed)
        self.hover_box = QCheckBox("Explain words when the mouse is over them")
        self.hover_box.setToolTip("Hold the mouse over print, range, while, .append… "
                                  "to see what it does and a small example.")
        self.hover_box.setChecked(s.hover_help)
        self.hover_box.toggled.connect(self._changed)

        page = QWidget()
        form = QFormLayout(page)
        form.addRow("Theme:", self.theme_box)
        form.addRow("Code font size:", self.code_size)
        form.addRow("Lesson text size:", self.text_size)
        form.addRow("", self.suggest_box)
        form.addRow("", self.live_box)
        form.addRow("", self.hover_box)
        tip = QLabel("Tip: Ctrl + and Ctrl − change the code size at any time; Ctrl 0 resets it.")
        tip.setWordWrap(True)
        form.addRow(tip)
        return page

    # ----- AI helper --------------------------------------------------

    def _ai_tab(self) -> QWidget:
        s = self.settings
        self.ai_on = QCheckBox("Turn on the AI helper")
        self.ai_on.setChecked(s.ai_enabled)
        self.ai_on.toggled.connect(self._changed)
        intro = QLabel("Optional. Python Tutor works fully offline without it. When it's on, the "
                       "questions you ask, together with your code and its output, are sent to the "
                       "service you choose below. Lesson solutions are never sent.")
        intro.setWordWrap(True)

        self.provider_box = QComboBox()
        for p in PROVIDERS:
            self.provider_box.addItem(p.name, p.id)
        self.provider_box.setCurrentIndex([p.id for p in PROVIDERS].index(s.ai_provider))
        self.provider_box.currentIndexChanged.connect(self._provider_changed)

        self.provider_note = QLabel()
        self.provider_note.setWordWrap(True)
        self.provider_note.setOpenExternalLinks(True)
        self.provider_note.setTextInteractionFlags(Qt.TextBrowserInteraction)

        self.url_edit = QLineEdit()
        self.url_edit.textEdited.connect(self._changed)

        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.Password)
        self.key_edit.setPlaceholderText("Paste your API key here")
        self.key_edit.textEdited.connect(self._changed)
        show_key = QCheckBox("Show")
        show_key.toggled.connect(lambda on: self.key_edit.setEchoMode(
            QLineEdit.Normal if on else QLineEdit.Password))
        self.key_row = QWidget()
        key_layout = QHBoxLayout(self.key_row)
        key_layout.setContentsMargins(0, 0, 0, 0)
        key_layout.addWidget(self.key_edit)
        key_layout.addWidget(show_key)

        self.model_box = QComboBox()
        self.model_box.setEditable(True)
        self.model_box.setInsertPolicy(QComboBox.NoInsert)
        self.model_box.lineEdit().setPlaceholderText("Click Load models, or type a model name")
        self.model_box.editTextChanged.connect(self._changed)
        self.load_btn = QPushButton("Load models")
        self.load_btn.clicked.connect(self._load_models)
        model_row = QWidget()
        model_layout = QHBoxLayout(model_row)
        model_layout.setContentsMargins(0, 0, 0, 0)
        model_layout.addWidget(self.model_box, 1)
        model_layout.addWidget(self.load_btn)

        self.test_btn = QPushButton("Test the connection")
        self.test_btn.clicked.connect(self._test)
        self.status = QLabel()
        self.status.setWordWrap(True)

        storage = QLabel(f"API keys are saved only on this computer, in {paths.data_dir() / 'settings.json'}.")
        storage.setWordWrap(True)
        storage.setStyleSheet(f"color: {theme.hex('muted')}; font-size: 9pt;")

        # Wrapped text goes in a plain column: in a form layout Qt can clip it.
        self.ai_form = QFormLayout()
        self.ai_form.addRow("Provider:", self.provider_box)
        self.ai_form.addRow("Address:", self.url_edit)
        self.ai_form.addRow("API key:", self.key_row)
        self.ai_form.addRow("Model:", model_row)

        page = QWidget()
        column = QVBoxLayout(page)
        column.addWidget(self.ai_on)
        column.addWidget(intro)
        column.addSpacing(6)
        column.addLayout(self.ai_form)
        column.addWidget(self.provider_note)
        column.addWidget(self.test_btn)
        column.addWidget(self.status)
        column.addStretch(1)
        column.addWidget(storage)
        return page

    def _provider(self):
        return PROVIDERS_BY_ID[self.provider_box.currentData()]

    def _show_provider(self) -> None:
        """Fill the fields for the chosen provider."""
        was_loading, self._loading = self._loading, True
        p, s = self._provider(), self.settings
        note = p.note
        if p.key_url:
            note += f' <a href="{p.key_url}">Get a key</a>'
        self.provider_note.setText(note)
        self.url_edit.setText(s.ai_custom_url if p.id == "custom" else p.base_url)
        self.url_edit.setReadOnly(p.id != "custom")
        self.url_edit.setPlaceholderText("e.g. http://localhost:1234/v1" if p.id == "custom" else "")
        self.key_edit.setText(s.ai_keys.get(p.id, ""))
        self.ai_form.setRowVisible(self.key_row, p.needs_key or p.id == "custom")
        self.model_box.clear()
        self.model_box.setEditText(s.ai_models.get(p.id, ""))
        self.status.clear()
        self._loading = was_loading

    def _provider_changed(self, *_):
        self.settings.ai_provider = self._provider().id
        self._show_provider()
        self._save()

    def _changed(self, *_):
        if self._loading:
            return
        s, p = self.settings, self._provider()
        s.theme = self.theme_box.currentData()
        s.code_font_size = self.code_size.value()
        s.text_font_size = self.text_size.value()
        s.suggestions = self.suggest_box.isChecked()
        s.live_checks = self.live_box.isChecked()
        s.hover_help = self.hover_box.isChecked()
        s.ai_enabled = self.ai_on.isChecked()
        s.ai_provider = p.id
        if p.id == "custom":
            s.ai_custom_url = self.url_edit.text().strip()
        s.ai_keys[p.id] = self.key_edit.text().strip()
        s.ai_models[p.id] = self.model_box.currentText().strip()
        self._save()

    def _save(self) -> None:
        if not self._loading:
            self.on_change()

    # ----- Load models / Test (in the background) ----------------------

    def _connection(self):
        s = self.settings
        return s.ai_base_url(), s.ai_key()

    def _load_models(self) -> None:
        base_url, key = self._connection()
        self._start("models", "Loading models…", lambda: list_models(base_url, key))

    def _test(self) -> None:
        base_url, key = self._connection()
        model = self.settings.ai_model()
        messages = [{"role": "user", "content": "Reply with just the word: ready"}]
        self._start("test", "Testing…", lambda: chat(base_url, key, model, messages, timeout=60))

    def _start(self, kind: str, message: str, fn) -> None:
        if self.task.is_busy():
            return
        self._task_kind = kind
        self.status.setText(message)
        self.load_btn.setEnabled(False)
        self.test_btn.setEnabled(False)
        self.task.start(fn)

    def _task_done(self, _job: int, result) -> None:
        self.load_btn.setEnabled(True)
        self.test_btn.setEnabled(True)
        if self._task_kind == "models":
            current = self.model_box.currentText()
            # OpenRouter's free models end in ":free"; list them first.
            names = sorted(result, key=lambda n: (not n.endswith(":free"), n))
            self._loading = True
            self.model_box.clear()
            self.model_box.addItems(names)
            self.model_box.setEditText(current)
            self._loading = False
            if names:
                hint = "" if current else " Choose one from the list."
                self.status.setText(f"✓ Found {len(names)} models.{hint}")
                if not current:
                    self.model_box.showPopup()
            else:
                self.status.setText("The service has no models available. "
                                    "For Ollama, download one first, e.g.  ollama pull llama3.2")
        else:
            reply = " ".join(str(result).split())
            if len(reply) > 60:
                reply = reply[:60] + "…"
            self.status.setText(f"✓ It works! The AI replied: “{reply}”")

    def _task_failed(self, _job: int, message: str) -> None:
        self.load_btn.setEnabled(True)
        self.test_btn.setEnabled(True)
        self.status.setText("✗ " + message)
