"""User settings, saved as settings.json in the data folder."""

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

import paths
from ai.client import PROVIDERS_BY_ID

CODE_SIZES = (8, 28)   # allowed font size range for code
TEXT_SIZES = (8, 24)   # allowed font size range for lesson text
# The themes in app/theme.py (kept here too so settings load without Qt).
THEME_IDS = ("system", "dark_modern", "light_modern", "dark_plus", "light_plus", "dark_vs", "light_vs")
OLD_THEME_NAMES = {"dark": "dark_modern", "light": "light_modern"}   # saved by older versions


@dataclass
class Settings:
    theme: str = "system"        # "system" or a VS Code theme id, see THEME_IDS
    code_font_size: int = 12
    text_font_size: int = 11
    suggestions: bool = True     # suggest words while typing (auto-complete)
    live_checks: bool = True     # underline mistakes while typing
    hover_help: bool = True      # explain words when the mouse is over them

    # Optional AI helper. Off by default: the app never goes online unless
    # the learner turns this on.
    ai_enabled: bool = False
    ai_provider: str = "ollama"                               # an id from ai.client.PROVIDERS
    ai_custom_url: str = ""                                   # address for the "custom" provider
    ai_models: dict = field(default_factory=dict)             # provider id -> model name
    ai_keys: dict = field(default_factory=dict)               # provider id -> API key

    def clamp(self) -> "Settings":
        self.code_font_size = max(CODE_SIZES[0], min(CODE_SIZES[1], int(self.code_font_size)))
        self.text_font_size = max(TEXT_SIZES[0], min(TEXT_SIZES[1], int(self.text_font_size)))
        self.theme = OLD_THEME_NAMES.get(self.theme, self.theme)
        if self.theme not in THEME_IDS:
            self.theme = "system"
        self.suggestions = bool(self.suggestions)
        self.live_checks = bool(self.live_checks)
        self.hover_help = bool(self.hover_help)
        self.ai_enabled = bool(self.ai_enabled)
        if self.ai_provider not in PROVIDERS_BY_ID:
            self.ai_provider = "ollama"
        if not isinstance(self.ai_custom_url, str):
            self.ai_custom_url = ""
        for name in ("ai_models", "ai_keys"):
            value = getattr(self, name)
            clean = {k: v for k, v in value.items() if isinstance(k, str) and isinstance(v, str)} \
                if isinstance(value, dict) else {}
            setattr(self, name, clean)
        return self

    # ----- the active AI provider ---------------------------------------

    def ai_base_url(self) -> str:
        if self.ai_provider == "custom":
            return self.ai_custom_url
        return PROVIDERS_BY_ID[self.ai_provider].base_url

    def ai_model(self) -> str:
        return self.ai_models.get(self.ai_provider, "")

    def ai_key(self) -> str:
        return self.ai_keys.get(self.ai_provider, "")

    def ai_ready(self) -> bool:
        """Turned on and set up enough to try a request."""
        provider = PROVIDERS_BY_ID[self.ai_provider]
        return (self.ai_enabled and bool(self.ai_base_url().strip()) and bool(self.ai_model().strip())
                and (bool(self.ai_key().strip()) or not provider.needs_key))


def _file() -> Path:
    return paths.data_dir() / "settings.json"


def load() -> Settings:
    """Read settings; anything missing or broken falls back to the default."""
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Settings()
    known = {f.name for f in fields(Settings)}
    s = Settings()
    for key, value in data.items() if isinstance(data, dict) else []:
        if key in known:
            setattr(s, key, value)
    try:
        return s.clamp()
    except (TypeError, ValueError):
        return Settings()


def save(s: Settings) -> None:
    try:
        _file().write_text(json.dumps(asdict(s), indent=2), encoding="utf-8")
    except OSError:
        pass  # settings are a convenience; never crash over them
