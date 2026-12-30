"""The web version's terminal: command parsing and the Python session."""

import io
import unittest
from contextlib import redirect_stderr, redirect_stdout

import terminal_repl


class TerminalTests(unittest.TestCase):
    def test_commands(self):
        parse = terminal_repl.parse_command
        self.assertEqual(parse("pip install requests"), ("install", "requests"))
        self.assertEqual(parse("pip uninstall requests"), ("uninstall", "requests"))
        self.assertEqual(parse("pip list"), ("list", ""))
        self.assertEqual(parse("pip freeze"), ("help", ""))
        self.assertEqual(parse("help(print)"), ("python", ""))

    def test_session_keeps_variables_and_survives_errors(self):
        session = terminal_repl.Session()
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            more = [session.feed(line) for line in
                    ("x = 6", "if x:", "    print(x * 7)", "", "1/0", "exit()", "x")]
        self.assertEqual(more, [False, True, True, False, False, False, False])
        for wanted in ("42", "ZeroDivisionError", "exit() isn't needed"):
            self.assertIn(wanted, out.getvalue())


if __name__ == "__main__":
    unittest.main()
