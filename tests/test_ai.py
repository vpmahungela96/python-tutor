"""Tests for the optional AI helper, using a fake OpenAI-compatible server."""

import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ai import AIError, TutorContext, build_messages, chat, list_models
from ai.prompts import LESSON_RULES, PLAYGROUND_RULES, MAX_HISTORY_TURNS


class FakeAI(BaseHTTPRequestHandler):
    """Behaves like Ollama/Groq/OpenRouter's /v1 API."""
    requests: list = []
    reply = "Look at line 2."
    status = 200

    def log_message(self, *args):
        pass

    def _send(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        FakeAI.requests.append(("GET", self.path, self.headers.get("Authorization"), None))
        if FakeAI.status != 200:
            return self._send(FakeAI.status, {"error": {"message": "nope"}})
        if self.path == "/v1/models":
            return self._send(200, {"data": [{"id": "small-model"}, {"id": "models/gemini-x"},
                                             {"id": "free-one:free"}]})
        self._send(404, {"error": "no such page"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length))
        FakeAI.requests.append(("POST", self.path, self.headers.get("Authorization"), payload))
        if FakeAI.status != 200:
            return self._send(FakeAI.status, {"error": {"message": "Rate limit reached"}})
        self._send(200, {"choices": [{"message": {"role": "assistant", "content": FakeAI.reply}}]})


class FakeServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeAI)
        cls.url = f"http://127.0.0.1:{cls.server.server_address[1]}/v1"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        FakeAI.requests = []
        FakeAI.reply = "Look at line 2."
        FakeAI.status = 200


class AIClientTests(FakeServerTest):
    def test_list_models(self):
        self.assertEqual(list_models(self.url + "/", "k"), ["free-one:free", "gemini-x", "small-model"])
        self.assertEqual(FakeAI.requests[0][2], "Bearer k")

    def test_chat_sends_model_and_messages(self):
        messages = [{"role": "user", "content": "hi"}]
        self.assertEqual(chat(self.url, "", "small-model", messages), "Look at line 2.")
        method, path, auth, payload = FakeAI.requests[0]
        self.assertEqual((method, path, auth), ("POST", "/v1/chat/completions", None))
        self.assertEqual(payload["model"], "small-model")
        self.assertEqual(payload["messages"], messages)

    def test_thinking_is_removed(self):
        FakeAI.reply = "<think>secret reasoning</think>\nUse a colon."
        self.assertEqual(chat(self.url, "", "m", []), "Use a colon.")

    def test_friendly_errors(self):
        FakeAI.status = 429
        with self.assertRaises(AIError) as e:
            chat(self.url, "", "m", [])
        self.assertIn("Too many requests", str(e.exception))
        self.assertIn("Rate limit reached", str(e.exception))
        FakeAI.status = 401
        with self.assertRaises(AIError) as e:
            list_models(self.url, "bad")
        self.assertIn("API key", str(e.exception))

    def test_no_server(self):
        with self.assertRaises(AIError) as e:
            list_models("http://127.0.0.1:1/v1", timeout=5)
        self.assertIn("connect", str(e.exception).lower())

    def test_missing_setup(self):
        with self.assertRaises(AIError):
            chat("", "", "m", [])
        with self.assertRaises(AIError):
            chat(self.url, "", "  ", [])


class AIPanelTests(FakeServerTest):
    """The lesson screen's AI tab, talking to the fake server (no window shown)."""

    def test_lesson_panel(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PySide6.QtWidgets import QApplication
        self.app = QApplication.instance() or QApplication([])
        from course import Library
        from progress import ProgressStore
        import paths

        with tempfile.TemporaryDirectory() as tmp:
            library = Library(paths.builtin_lessons_dir(), Path(tmp) / "packs")
            library.reload()
            store = ProgressStore(Path(tmp) / "p.db")
            try:
                self._check_panel(library, store)
            finally:
                store.close()       # before the folder is deleted

    def _check_panel(self, library, store):
        import time
        import settings
        from app.lesson_screen import LessonScreen

        screen = LessonScreen(library, store)
        s = settings.Settings()
        screen.set_ai(s)
        self.assertFalse(screen.tabs.isTabVisible(1))           # off by default
        s.ai_enabled, s.ai_provider, s.ai_custom_url = True, "custom", self.url
        s.ai_models["custom"] = "m"
        screen.set_ai(s)
        self.assertTrue(screen.tabs.isTabVisible(1))
        lesson = library.packs[0].lessons[0]
        screen.show_lesson(lesson)
        screen.ai_panel.quick_buttons[1].click()                 # "Give me a hint"
        end = time.time() + 15
        while screen.ai_panel.task.is_busy() and time.time() < end:
            self.app.processEvents()
            time.sleep(0.02)
        self.assertEqual(screen.ai_panel.transcript[-1], ("ai", "Look at line 2."))
        sent = FakeAI.requests[-1][3]["messages"][-1]["content"]
        self.assertIn(lesson.task.strip()[:30], sent)
        self.assertNotIn(lesson.solution.strip(), sent)
        screen.show_lesson(lesson)                                # reopening starts a fresh conversation
        self.assertEqual(screen.ai_panel.transcript, [])
        screen.leave()


class PromptTests(unittest.TestCase):
    def test_lesson_prompt_has_task_code_and_no_solution_rule(self):
        ctx = TutorContext(mode="lesson", code="print(x)", output="NameError: name 'x' is not defined",
                           lesson_title="Variables", task="Print your age.", hints_shown=["Use print()"])
        msgs = build_messages(ctx, "Why?", [])
        self.assertEqual(msgs[0]["content"], LESSON_RULES)
        self.assertIn("NEVER write the full solution", LESSON_RULES)
        last = msgs[-1]["content"]
        for part in ("Print your age.", "print(x)", "NameError", "Use print()", "My question: Why?"):
            self.assertIn(part, last)

    def test_playground_prompt_and_history_limit(self):
        ctx = TutorContext(mode="playground", code="")
        history = [(f"q{i}", f"a{i}") for i in range(10)]
        msgs = build_messages(ctx, "Next?", history)
        self.assertEqual(msgs[0]["content"], PLAYGROUND_RULES)
        self.assertEqual(len(msgs), 1 + 2 * MAX_HISTORY_TURNS + 1)
        self.assertEqual(msgs[1]["content"], f"q{10 - MAX_HISTORY_TURNS}")
        self.assertIn("# (empty)", msgs[-1]["content"])

    def test_long_code_is_clipped(self):
        ctx = TutorContext(mode="playground", code="x = 1\n" * 5000, output="y" * 10000)
        self.assertLess(len(build_messages(ctx, "?", [])[-1]["content"]), 10000)


class AISettingsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        os.environ["PYTUTOR_DATA_DIR"] = self.tmp.name

    def tearDown(self):
        del os.environ["PYTUTOR_DATA_DIR"]
        self.tmp.cleanup()

    def test_off_by_default_and_per_provider_values(self):
        import settings
        s = settings.load()
        self.assertFalse(s.ai_enabled)
        self.assertFalse(s.ai_ready())
        s.ai_enabled = True
        s.ai_models["ollama"] = "llama3.2"
        self.assertTrue(s.ai_ready())            # Ollama needs no key
        s.ai_provider = "groq"
        s.ai_models["groq"] = "some-model"
        self.assertFalse(s.ai_ready())           # Groq needs a key
        s.ai_keys["groq"] = "gsk_123"
        self.assertTrue(s.ai_ready())
        self.assertEqual(s.ai_base_url(), "https://api.groq.com/openai/v1")
        settings.save(s)
        again = settings.load()
        self.assertEqual((again.ai_provider, again.ai_key(), again.ai_model()),
                         ("groq", "gsk_123", "some-model"))
        self.assertEqual(again.ai_models["ollama"], "llama3.2")

    def test_broken_ai_values_are_repaired(self):
        import settings
        Path(self.tmp.name, "settings.json").write_text(json.dumps(
            {"ai_enabled": 1, "ai_provider": "skynet", "ai_keys": ["x"], "ai_models": {"ollama": 5}}))
        s = settings.load()
        self.assertEqual((s.ai_enabled, s.ai_provider, s.ai_keys, s.ai_models), (True, "ollama", {}, {}))


if __name__ == "__main__":
    unittest.main()
