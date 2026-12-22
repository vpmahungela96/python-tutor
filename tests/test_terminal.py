"""The terminal: command parsing, and the desktop program it runs."""

import subprocess
import sys
import unittest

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
        lines = "x = 6\nif x:\n    print(x * 7)\n\n1/0\nexit()\nname = input()\nZed\nname\n"
        done = subprocess.run([sys.executable, "-I", "-u", terminal_repl.__file__], input=lines,
                              capture_output=True, text=True, timeout=60)
        out = done.stdout
        for wanted in ("42", "ZeroDivisionError", "exit() isn't needed", "'Zed'", terminal_repl.MORE):
            self.assertIn(wanted, out)


if __name__ == "__main__":
    unittest.main()
