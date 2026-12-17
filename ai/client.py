"""Talks to any OpenAI-compatible chat API (Ollama, Gemini, Groq, OpenRouter, ...).

Uses only the standard library. Two calls:
    list_models(base_url, api_key)          -> ["model-a", "model-b", ...]
    chat(base_url, api_key, model, messages) -> "the reply text"

Both raise AIError with a message a learner can act on.
"""

import json
import re
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass

CHAT_TIMEOUT_S = 120     # local models on slow PCs can take a while
LIST_TIMEOUT_S = 20


@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    base_url: str          # empty for "custom": the user types it
    needs_key: bool
    key_url: str           # where to get a free key ("" if none)
    local: bool            # runs on this computer (nothing leaves the PC)
    note: str


PROVIDERS = [
    Provider("ollama", "Ollama (runs on this computer)", "http://localhost:11434/v1", False, "", True,
             "Free and private: nothing leaves your computer. Install Ollama from ollama.com, "
             "then download a model, for example:  ollama pull llama3.2"),
    Provider("gemini", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", True,
             "https://aistudio.google.com/apikey", False,
             "Has a free tier. Needs an internet connection and a free API key."),
    Provider("groq", "Groq", "https://api.groq.com/openai/v1", True,
             "https://console.groq.com/keys", False,
             "Has a free tier and is very fast. Needs an internet connection and a free API key."),
    Provider("openrouter", "OpenRouter", "https://openrouter.ai/api/v1", True,
             "https://openrouter.ai/keys", False,
             "Offers some free models (their names end in \":free\"). Needs an internet connection and an API key."),
    Provider("custom", "Other (OpenAI-compatible)", "", False, "", False,
             "Any service with an OpenAI-compatible API. Type its address (ending in /v1 or similar)."),
]
PROVIDERS_BY_ID = {p.id: p for p in PROVIDERS}


class AIError(Exception):
    pass


def _request(url: str, api_key: str, payload: dict | None, timeout: float) -> dict:
    headers = {"Content-Type": "application/json", "User-Agent": "PythonTutor"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        try:
            detail = _error_detail(e)
        finally:
            e.close()
        raise AIError(_http_message(e.code, detail)) from None
    except urllib.error.URLError as e:
        reason = e.reason
        if isinstance(reason, (socket.timeout, TimeoutError)):
            raise AIError("The AI took too long to answer. Try again, or try a smaller model.") from None
        if isinstance(reason, ConnectionRefusedError) or "refused" in str(reason).lower():
            raise AIError("Couldn't connect. If you use Ollama, make sure it is installed and running.") from None
        raise AIError(f"Couldn't reach the AI service. Check your internet connection. ({reason})") from None
    except (socket.timeout, TimeoutError):
        raise AIError("The AI took too long to answer. Try again, or try a smaller model.") from None
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        raise AIError("The AI service sent a reply this app doesn't understand. "
                      "Check the address in Settings.") from None


def _error_detail(e: urllib.error.HTTPError) -> str:
    try:
        data = json.loads(e.read().decode("utf-8", errors="replace"))
    except Exception:
        return ""
    if isinstance(data, list) and data:          # Gemini sometimes wraps errors in a list
        data = data[0]
    err = data.get("error") if isinstance(data, dict) else None
    if isinstance(err, dict):
        return str(err.get("message", ""))[:300]
    if isinstance(err, str):
        return err[:300]
    return ""


def _http_message(code: int, detail: str) -> str:
    extra = f" ({detail})" if detail else ""
    if code in (401, 403):
        return "The API key was not accepted. Check it in Settings → AI helper." + extra
    if code == 404:
        return "Not found: check the model name and the address in Settings." + extra
    if code == 429:
        return ("Too many requests: free plans only allow a few per minute or per day. "
                "Wait a little and try again." + extra)
    if code >= 500:
        return "The AI service had a problem on its side. Try again in a moment." + extra
    return f"The AI service refused the request (error {code})." + extra


def _join(base_url: str, path: str) -> str:
    if not base_url.strip():
        raise AIError("No address is set for the AI service. Fill it in under Settings → AI helper.")
    return base_url.strip().rstrip("/") + path


def list_models(base_url: str, api_key: str = "", timeout: float = LIST_TIMEOUT_S) -> list[str]:
    data = _request(_join(base_url, "/models"), api_key, None, timeout)
    items = data.get("data") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise AIError("The AI service didn't send a list of models.")
    names = []
    for item in items:
        name = item.get("id") if isinstance(item, dict) else None
        if isinstance(name, str):
            names.append(name.removeprefix("models/"))   # Gemini lists "models/gemini-..."
    return sorted(set(names))


_THINK_RE = re.compile(r"<think>.*?</think>", re.S)


def chat(base_url: str, api_key: str, model: str, messages: list[dict],
         timeout: float = CHAT_TIMEOUT_S) -> str:
    if not model.strip():
        raise AIError("No model is chosen. Pick one under Settings → AI helper (use Load models).")
    payload = {"model": model.strip(), "messages": messages, "temperature": 0.3}
    data = _request(_join(base_url, "/chat/completions"), api_key, payload, timeout)
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise AIError("The AI service sent an empty or unexpected reply.") from None
    if not isinstance(content, str) or not content.strip():
        raise AIError("The AI sent an empty answer. Try asking again.")
    # Some "thinking" models include their private reasoning; learners don't need it.
    return _THINK_RE.sub("", content).strip()
