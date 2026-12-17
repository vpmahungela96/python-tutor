"""What the AI tutor is told, and what it is shown.

The AI never sees a lesson's hidden solution. In lessons it is told to
guide, not to solve.
"""

from dataclasses import dataclass, field

MAX_CODE_CHARS = 6000
MAX_OUTPUT_CHARS = 3000
MAX_HISTORY_TURNS = 6      # earlier questions and answers remembered in one conversation

LESSON_RULES = """You are a patient, encouraging Python tutor inside a learning app for complete beginners.

Rules you must always follow:
- NEVER write the full solution to the exercise, and never write code that solves it, even if the learner asks or insists. If asked for the answer, kindly explain that working it out is how they learn, then give a hint.
- Give one small step at a time. A guiding question is often better than an explanation.
- When there is an error, say which line, explain it in plain words, and suggest what to look at. Do not rewrite their code.
- Tiny examples (1 to 3 lines) are fine only to show an idea, and must use different names and values from the exercise.
- Keep answers short: about 120 words at most. Use simple, friendly English and avoid jargon.
- Only discuss Python and this exercise."""

PLAYGROUND_RULES = """You are a patient, encouraging Python tutor inside a learning app for beginners.
The learner is in the Playground, writing their own programs (not a graded exercise), so you may show code.

Guidelines:
- Explain in simple, friendly English and avoid jargon.
- Prefer explaining over rewriting: show only the lines that need to change, and say why.
- Keep answers short: about 150 words unless the learner asks for more.
- Only discuss Python and programming."""

QUICK_QUESTIONS = {
    "explain": "Please explain the error or problem in my code in simple words and tell me where to look. "
               "Don't fix it for me.",
    "hint": "Give me one small hint for the next step. Don't give me the answer.",
    "review": "Please look at my code. Tell me one thing I did well and one thing to check or improve. "
              "Don't give me the full solution.",
}


@dataclass
class TutorContext:
    mode: str                                 # "lesson" or "playground"
    code: str = ""
    output: str = ""
    lesson_title: str = ""
    task: str = ""
    hints_shown: list[str] = field(default_factory=list)


def _clip(text: str, limit: int, keep: str = "end") -> str:
    if len(text) <= limit:
        return text
    return ("…" + text[-limit:]) if keep == "end" else (text[:limit] + "…")


def describe_context(ctx: TutorContext) -> str:
    parts = []
    if ctx.mode == "lesson":
        parts.append(f"Lesson: {ctx.lesson_title}")
        parts.append(f"Exercise the learner is working on:\n{ctx.task.strip()}")
        if ctx.hints_shown:
            parts.append("Hints the app has already shown them:\n" + "\n".join(f"- {h}" for h in ctx.hints_shown))
    code = _clip(ctx.code, MAX_CODE_CHARS, keep="start")
    parts.append("The learner's current code:\n```python\n" + (code if code.strip() else "# (empty)") + "\n```")
    if ctx.output.strip():
        parts.append("The latest output / error messages:\n```\n" + _clip(ctx.output.strip(), MAX_OUTPUT_CHARS) + "\n```")
    return "\n\n".join(parts)


def build_messages(ctx: TutorContext, question: str, history: list[tuple[str, str]]) -> list[dict]:
    """history: earlier (question, answer) pairs in this conversation."""
    rules = LESSON_RULES if ctx.mode == "lesson" else PLAYGROUND_RULES
    messages = [{"role": "system", "content": rules}]
    for q, a in history[-MAX_HISTORY_TURNS:]:
        messages.append({"role": "user", "content": q})
        messages.append({"role": "assistant", "content": a})
    # The current code and output go with the newest question, so they're always up to date.
    messages.append({"role": "user", "content": describe_context(ctx) + "\n\nMy question: " + question.strip()})
    return messages
