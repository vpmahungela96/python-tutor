"""The Reference (cheat sheet): entries that unlock as lessons are passed.

The content lives in lessons/reference.toml so it can be edited without code.
"""

import tomllib
from dataclasses import dataclass
from pathlib import Path

REFERENCE_FILE = Path(__file__).resolve().parent.parent / "lessons" / "reference.toml"


@dataclass(frozen=True)
class RefEntry:
    section: str
    title: str
    text: str
    example: str = ""
    unlocked_by: str | None = None      # lesson key ("pack:lesson"); None = always available

    def is_unlocked(self, passed_keys: set[str]) -> bool:
        return self.unlocked_by is None or self.unlocked_by in passed_keys

    def markdown(self) -> str:
        parts = [f"## {self.title}", self.text.strip()]
        if self.example.strip():
            parts.append("```python\n" + self.example.strip("\n") + "\n```")
        return "\n\n".join(parts)

    def matches(self, query: str) -> bool:
        q = query.strip().lower()
        return not q or q in f"{self.title}\n{self.text}\n{self.example}".lower()


def load_reference(path: Path = REFERENCE_FILE) -> list[RefEntry]:
    with open(path, "rb") as f:
        data = tomllib.load(f)
    entries = []
    for i, raw in enumerate(data.get("entry", []), 1):
        missing = [k for k in ("section", "title", "text") if not str(raw.get(k, "")).strip()]
        if missing:
            raise ValueError(f"Reference entry {i} is missing: {', '.join(missing)}")
        entries.append(RefEntry(raw["section"], raw["title"], raw["text"],
                                raw.get("example", ""), raw.get("unlocked_by")))
    return entries
