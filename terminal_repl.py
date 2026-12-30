"""The web version's terminal: Python one line at a time, plus a few pip commands.

The desktop app has a real Command Prompt instead (app/terminal_panel.py).
"""

import code
import sys

HELP = """Type Python and press Enter. A block (if, for, def…) ends with an empty line.
  pip install NAME     install a package
  pip uninstall NAME   remove a package you installed
  pip list             show the packages you installed
  clear                clear the screen
This is not a Windows command prompt: cd, dir and so on don't work here.
"""


def parse_command(line: str) -> tuple[str, str]:
    """("help" | "clear" | "list" | "install" | "uninstall" | "python", package name)."""
    words = line.split()
    if words in (["help"], ["clear"]):
        return words[0], ""
    if words[:1] == ["pip"]:
        if words[1:] == ["list"]:
            return "list", ""
        if len(words) == 3 and words[1] in ("install", "uninstall"):
            return words[1], words[2]
        return "help", ""
    return "python", ""


def _leave(*_):
    # Python's own exit() also closes the input, which would end the terminal.
    raise SystemExit


class Session(code.InteractiveConsole):
    """A console that keeps its variables between lines."""

    def __init__(self, names: dict | None = None):
        super().__init__({"__name__": "__console__", "exit": _leave, "quit": _leave, **(names or {})})

    def write(self, data: str) -> None:       # tracebacks
        sys.stderr.write(data)

    def feed(self, line: str) -> bool:
        """Run one line. True: the statement isn't finished yet."""
        try:
            return self.push(line)
        except SystemExit:
            self.resetbuffer()
            sys.stdout.write("(exit() isn't needed here: just leave the terminal.)\n")
            return False

