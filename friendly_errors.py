"""Explains Python errors for beginners: Python's own message first, then how
to read it, then what it means in simple English. Learners should get used to
the way Python speaks, not only to our translation of it.

    parse_traceback(stderr_text)       -> ErrorInfo(type, message, line) or None
    explain(type, message, code)       -> a short explanation, or None
    reading_guide(info, code, tb_text) -> [(text, kind)] "how to read this" + the explanation
    user_traceback(exc, code)          -> Python's traceback, showing only the learner's code
"""

import builtins
import difflib
import keyword
import re
from dataclasses import dataclass

_EXC_LINE_RE = re.compile(r"^([A-Za-z_]\w*(?:Error|Exception|Interrupt))(?:: (.*))?$")
_USER_FRAME_RE = re.compile(r'File "(?:your code|<your code>)", line (\d+)')
_DESCRIBED_RE = re.compile(r"^([A-Za-z_]\w*): (.*?)(?: \(line (\d+)\))?$", re.S)

TYPE_NAMES = {
    "int": "a whole number", "float": "a decimal number", "str": "text (a string)",
    "list": "a list", "dict": "a dictionary", "tuple": "a tuple", "set": "a set",
    "bool": "True/False", "NoneType": "None (nothing)", "function": "a function",
}
_TYPES = {"str": str, "list": list, "dict": dict, "int": int, "float": float,
          "set": set, "tuple": tuple}


@dataclass
class ErrorInfo:
    type: str
    message: str
    line: int | None


def parse_traceback(text: str) -> ErrorInfo | None:
    """Find the error type, message and line (in the learner's code) in a traceback."""
    lines = [l.rstrip() for l in text.strip().splitlines()]
    for raw in reversed(lines):
        m = _EXC_LINE_RE.match(raw)
        if m:
            frames = _USER_FRAME_RE.findall(text)
            return ErrorInfo(m.group(1), m.group(2) or "", int(frames[-1]) if frames else None)
    return None


def parse_described(text: str) -> ErrorInfo | None:
    """Parse the checker's one-line form: 'NameError: name 'x' is not defined (line 2)'."""
    m = _DESCRIBED_RE.match(text.strip())
    if not m:
        return None
    return ErrorInfo(m.group(1), m.group(2), int(m.group(3)) if m.group(3) else None)


def _describe_type(name: str) -> str:
    return TYPE_NAMES.get(name, f"a {name}")


def _suggest(name: str, code: str) -> str | None:
    candidates = set(dir(builtins)) | set(keyword.kwlist) | set(re.findall(r"[A-Za-z_]\w*", code))
    candidates.discard(name)
    close = difflib.get_close_matches(name, candidates, n=1, cutoff=0.75)
    return close[0] if close else None


# ----- one function per error type ----------------------------------------

def _name_error(msg: str, code: str) -> str | None:
    m = re.match(r"name '(\w+)' is not defined", msg)
    if not m:
        return None
    name = m.group(1)
    python_says = re.search(r"Did you mean: '(\w+)'", msg)
    suggestion = python_says.group(1) if python_says else _suggest(name, code)
    text = f"Python doesn't know what `{name}` is."
    quotes = f' If you meant the text "{name}", put it in quotes.'
    if suggestion:
        text += f" Did you mean `{suggestion}`? Check the spelling."
        # A weak match (e.g. hello → help) may really be text missing its quotes.
        if difflib.SequenceMatcher(None, name, suggestion).ratio() < 0.8:
            text += quotes
        return text
    return text + " Check the spelling, and make sure you created the variable before this line." + quotes


def _syntax_error(msg: str, code: str) -> str:
    rules = [
        (r"expected ':'", "A line that starts a block (`if`, `elif`, `else`, `for`, `while`, `def`…) "
                          "must end with a colon `:`."),
        (r"'(.)' was never closed", "You opened a bracket `{0}` but never closed it. "
                                    "Every opening bracket needs a matching closing one."),
        (r"unmatched '(.)'", "There's a closing `{0}` without a matching opening bracket."),
        (r"closing parenthesis '(.)' does not match opening parenthesis '(.)'",
         "You opened a `{1}` bracket but closed it with `{0}`. The bracket types must match."),
        (r"unterminated (?:triple-quoted )?string", "A string is missing its closing quote. "
                                                   'Text needs a quote at the start and the end: "like this".'),
        (r"Missing parentheses in call to 'print'", 'In Python 3, print needs brackets: print("hello").'),
        (r"cannot assign to", "The left side of `=` must be a variable name, e.g. `total = 5`, not `5 = total`. "
                              "To compare, use `==`."),
        (r"Maybe you meant '==' ", "To compare two values use `==`. A single `=` stores a value in a variable."),
        (r"Perhaps you forgot a comma", "Python found two things side by side with nothing between them. "
                                        "You might be missing a comma, or a `+` to join them."),
        (r"expected an indented block", "After a line ending in `:`, the next line must be indented "
                                        "(press Tab, or type 4 spaces)."),
        (r"unexpected indent", "This line is indented, but it shouldn't be. Only lines inside a block "
                               "(after a line ending in `:`) are indented."),
        (r"unindent does not match", "This line's indentation doesn't line up with the lines above it. "
                                     "Use exactly 4 spaces for each level."),
        (r"inconsistent use of tabs and spaces", "This code mixes tabs and spaces for indentation. "
                                                 "Use only spaces (the editor's Tab key inserts 4 spaces)."),
        (r"invalid character '(.)'", "Your code contains `{0}`, a character Python doesn't understand. "
                                     "Curly quotes “ ” often sneak in when copying from a document; "
                                     'use plain quotes " instead.'),
        (r"invalid (?:decimal|imaginary) literal", "A name can't start with a digit, "
                                                   "e.g. use `place2` instead of `2place`."),
        (r"'return' outside function", "`return` can only be used inside a function (after `def`)."),
        (r"'(break|continue)' (?:outside|not properly in) loop", "`{0}` can only be used inside a loop."),
    ]
    for pattern, template in rules:
        m = re.search(pattern, msg)
        if m:
            return template.format(*m.groups())
    return ("Python couldn't understand this line. Look for a missing bracket, quote, colon or comma. "
            "Sometimes the real mistake is at the end of the line before.")


def _type_error(msg: str, code: str) -> str | None:
    m = re.search(r'can only concatenate str \(not "(\w+)"\) to str', msg)
    if m:
        return (f"You tried to join text and {_describe_type(m.group(1))} with `+`. Turn it into text "
                'with str(), or use an f-string: f"Age: {age}".')
    m = re.search(r"unsupported operand type\(s\) for (.+?): '(\w+)' and '(\w+)'", msg)
    if m:
        op, a, b = m.groups()
        text = f"You can't use `{op}` with {_describe_type(a)} and {_describe_type(b)}."
        if "str" in (a, b):
            text += " If the text came from input(), convert it first with int() or float()."
        if "NoneType" in (a, b):
            text += " A value is None: did a function forget to `return` its answer?"
        return text
    m = re.search(r"'(.+)' not supported between instances of '(\w+)' and '(\w+)'", msg)
    if m:
        return (f"You can't compare {_describe_type(m.group(2))} and {_describe_type(m.group(3))} with "
                f"`{m.group(1)}`. If one came from input(), convert it with int() first.")
    m = re.search(r"(\w+)\(\) missing (\d+) required positional arguments?: (.+)", msg)
    if m:
        return (f"`{m.group(1)}()` needs more values. You left out {m.group(3)}. "
                "Check how many parameters the function has.")
    m = re.search(r"(\w+)\(\) takes (\d+) positional arguments? but (\d+) (?:was|were) given", msg)
    if m:
        return f"`{m.group(1)}()` expects {m.group(2)} value(s), but you gave it {m.group(3)}."
    m = re.search(r"'(\w+)' object is not callable", msg)
    if m:
        return (f"You put brackets `()` after {_describe_type(m.group(1))}, but only functions can be called. "
                "Did you store a value in a variable named like a function (e.g. `print = 5`)?")
    m = re.search(r"'(\w+)' object is not subscriptable", msg)
    if m:
        extra = " Did a function forget to `return` its answer?" if m.group(1) == "NoneType" else ""
        return f"You used `[ ]` on {_describe_type(m.group(1))}, which doesn't have positions or keys.{extra}"
    m = re.search(r"'(\w+)' object cannot be interpreted as an integer", msg)
    if m:
        return (f"A whole number is needed here, but you gave {_describe_type(m.group(1))}. "
                "If it came from input(), convert it with int().")
    m = re.search(r"object of type '(\w+)' has no len\(\)", msg)
    if m:
        return f"len() works on text, lists and other collections, not on {_describe_type(m.group(1))}."
    return None


def _value_error(msg: str, code: str) -> str | None:
    m = re.search(r"invalid literal for int\(\) with base 10: '(.*)'", msg)
    if m:
        value = m.group(1)
        if value.strip() == "":
            return "int() was given empty text, so there's no number to convert."
        if re.fullmatch(r"\s*-?\d+\.\d*\s*", value):
            return f"int() only converts whole numbers. For a decimal like `{value}`, use float() instead."
        return f"int() can only convert text that looks like a whole number, and `{value}` doesn't."
    if "could not convert string to float" in msg:
        return "float() can only convert text that looks like a number, such as `2.5`."
    if "too many values to unpack" in msg or "not enough values to unpack" in msg:
        return ("The number of variables on the left of `=` doesn't match the number of values "
                "on the right.")
    return None


def _attribute_error(msg: str, code: str) -> str | None:
    m = re.search(r"'(\w+)' object has no attribute '(\w+)'", msg)
    if not m:
        return None
    type_name, attr = m.groups()
    if type_name == "NoneType":
        return (f"You used `.{attr}` on None. This often means a function didn't `return` anything, "
                "or you stored the result of a method like `.sort()`, which returns None.")
    python_says = re.search(r"Did you mean: '(\w+)'", msg)
    suggestion = python_says.group(1) if python_says else None
    if suggestion is None and type_name in _TYPES:
        close = difflib.get_close_matches(attr, [a for a in dir(_TYPES[type_name]) if not a.startswith("_")], n=1)
        suggestion = close[0] if close else None
    text = f"{_describe_type(type_name).capitalize()} doesn't have `.{attr}`."
    return text + (f" Did you mean `.{suggestion}`?" if suggestion else "")


def explain(err_type: str, message: str, code: str = "") -> str | None:
    if err_type == "NameError":
        return _name_error(message, code)
    if err_type == "UnboundLocalError":
        m = re.search(r"local variable '(\w+)'", message)
        name = m.group(1) if m else "a variable"
        return (f"You're using `{name}` inside a function before giving it a value there. "
                "Changing a variable inside a function makes it a new, separate variable. "
                "Pass the value in as a parameter instead.")
    if err_type in ("SyntaxError", "IndentationError", "TabError"):
        return _syntax_error(message, code)
    if err_type == "TypeError":
        return _type_error(message, code)
    if err_type == "ValueError":
        return _value_error(message, code)
    if err_type == "AttributeError":
        return _attribute_error(message, code)
    if err_type == "ZeroDivisionError":
        return ("You divided by zero, which is impossible in maths too. Check the number you're dividing by; "
                "for an average, make sure the list isn't empty first.")
    if err_type == "IndexError":
        return ("You asked for a position that doesn't exist. Positions start at 0, so a list "
                "of 3 items has positions 0, 1 and 2 (and -1 is the last one).")
    if err_type == "KeyError":
        return (f"The dictionary has no key {message}. Check the spelling and capital letters, "
                "or check first with `if key in my_dict:`.")
    if err_type == "RecursionError":
        return ("A function kept calling itself and never stopped. Make sure there's a case "
                "where it returns without calling itself again.")
    if err_type == "ModuleNotFoundError":
        m = re.search(r"No module named '([\w.]+)'", message)
        name = m.group(1) if m else "that module"
        return (f"Python can't find a module called `{name}`. Check the spelling. "
                "Extra libraries that must be installed separately aren't available here.")
    if err_type == "EOFError":
        return "The program asked for input, but there wasn't any to read."
    return None


# ----- reading Python's message ------------------------------------------------
#
# Under Python's real error, a short guide takes the message apart, so learners
# learn to read it themselves:
#
#   📖 How to read this:
#     • line 3: where Python found the problem.
#     • NameError: the kind of error. Python met a name it doesn't know.
#     • name 'price' is not defined: the details.
#       Python's words: "defined" = created (given a value).
#   💡 In simple English: ...

ERROR_MEANINGS = {
    "SyntaxError": "Python couldn't understand how the code is written (its grammar), "
                   "so it didn't run any of it.",
    "IndentationError": "the spaces at the start of a line are wrong. Python uses them to know "
                        "which lines belong together.",
    "TabError": "tabs and spaces are mixed in the indentation.",
    "NameError": "Python met a name (a variable or a function) that it doesn't know.",
    "UnboundLocalError": "a variable inside a function was used before it got a value there.",
    "TypeError": "something was done with the wrong type of value: like adding text to a number, "
                 "or giving a function the wrong number of values.",
    "ValueError": "the type of value is right, but this particular value can't be used, "
                  'like int("hello").',
    "AttributeError": "you used a dot (.something) that this type of value doesn't have.",
    "IndexError": "you asked for a position that isn't in the list or text.",
    "KeyError": "you asked a dictionary for a key it doesn't have.",
    "ZeroDivisionError": "you divided by zero.",
    "RecursionError": "a function called itself too many times without stopping.",
    "ModuleNotFoundError": "import couldn't find a module with that name.",
    "ImportError": "import found the module, but not the name you asked for.",
    "EOFError": "input() wanted a line to read, but there was none.",
    "AssertionError": "an assert statement found that its condition was False.",
    "OverflowError": "a number got too big for Python to handle.",
    "FileNotFoundError": "the file you tried to open doesn't exist.",
    "KeyboardInterrupt": "the program was stopped before it finished.",
    "StopIteration": "next() was asked for another item, but there were no more.",
    "RuntimeError": "something went wrong while the program was running.",
}

# Words Python uses in its messages, and what they mean (regex, checked in this order).
PYTHON_WORDS = [
    (r"not defined", '"defined" = created (given a value)'),
    (r"concatenate", '"concatenate" = join pieces of text together with +'),
    (r"operand", '"operand" = a value on either side of an operator such as + or *'),
    (r"unsupported", '"unsupported" = Python has no rule for doing this'),
    (r"subscriptable", '"subscriptable" = can be used with [ ] to get one item'),
    (r"not callable", '"callable" = can be called with ( ) like a function'),
    (r"positional argument", '"positional argument" = a value put inside the ( ) when calling a '
                             "function, matched by its position"),
    (r"keyword argument", '"keyword argument" = a value given by name, like end=""'),
    (r"\bliteral\b", '"literal" = a value written out directly (here, the text being converted)'),
    (r"base 10", '"base 10" = ordinary numbers made of the digits 0 to 9'),
    (r"attribute", '"attribute" = something reached with a dot, like .upper or .append'),
    (r"iterable", '"iterable" = something a for loop can go through, like a list or text'),
    (r"instances of", '"instances of" = values of the type'),
    (r"out of range", '"out of range" = past the end (or before the start)'),
    (r"\bindex\b", '"index" = a position number, counting from 0'),
    (r"unpack", '"unpack" = share a group of values out into several variables (a, b = ...)'),
    (r"indented block", '"indented block" = lines moved in with spaces, after a line ending in :'),
    (r"\b(un)?indent\b", '"indent" = the spaces at the start of a line'),
    (r"never closed", '"never closed" = no matching closing bracket'),
    (r"unterminated string", '"unterminated string literal" = text with no closing quote'),
    (r"invalid syntax", '"invalid syntax" = not written in a way Python understands'),
    (r"expected", '"expected" = what Python was waiting to see next'),
    (r"integer", '"integer" = a whole number'),
    (r"recursion", '"recursion" = a function calling itself'),
    (r"\bstr\b", "str = text (a string)"),
    (r"\bint\b", "int = a whole number"),
    (r"\bfloat\b", "float = a decimal number"),
    (r"\bdict\b", "dict = a dictionary"),
    (r"\btuple\b", "tuple = a fixed group of values"),
    (r"NoneType", 'NoneType = the type of None, Python\'s "nothing" value'),
    (r"\bobject\b", '"object" = a value (in Python, every value is an object)'),
]
MAX_WORDS = 5

_FRAME_RE = re.compile(r'File "(?:your code|<your code>)", line (\d+)(?:, in (\S+))?')


def _python_words(message: str) -> list[str]:
    found = []
    for pattern, meaning in PYTHON_WORDS:
        if re.search(pattern, message) and meaning not in found:
            if pattern.startswith(r"\b(un)?indent") and "indented block" in message:
                continue                        # already explained
            found.append(meaning)
        if len(found) >= MAX_WORDS:
            break
    return found


def reading_guide(info: ErrorInfo | None, code: str = "", traceback_text: str = "") -> list[tuple[str, str]]:
    """How to read Python's error, piece by piece, then the plain-English explanation.

    (text, kind) pieces for an output panel. Kinds: "explain" and "info".
    """
    if info is None:
        return []
    lines = ["\n📖 How to read this:\n"]
    frames = _FRAME_RE.findall(traceback_text)
    if len(frames) > 1:
        steps = []
        for line, where in frames:
            place = "your main program" if where in ("", "<module>") else f"{where}()"
            steps.append(f"line {line} ({place})")
        lines.append(f"  • Traceback: the steps Python took, oldest first: {' → '.join(steps)}. "
                     "The last one is where it went wrong.\n")
    if info.line:
        where = ""
        if frames and frames[-1][1] not in ("", "<module>"):
            where = f", inside your function {frames[-1][1]}()"
        lines.append(f"  • line {info.line}: where Python found the problem{where} (highlighted in your code).\n")
    if re.search(r"^\s*[~^]*\^[~^]*\s*$", traceback_text, re.M):
        lines.append("  • ^ and ~ under the code: they point at the exact part of the line Python means.\n")
    meaning = ERROR_MEANINGS.get(info.type)
    if meaning:
        lines.append(f"  • {info.type}: the kind of error. {meaning[0].upper() + meaning[1:]}\n")
    else:
        lines.append(f"  • {info.type}: the kind of error.\n")
    if info.message:
        lines.append(f"  • {info.message}: the details.\n")
        words = _python_words(info.message)
        if words:
            lines.append("    Python's words: " + "; ".join(words) + ".\n")
    parts = [("".join(lines), "explain")]
    tip = explain(info.type, info.message, code)
    if tip:
        parts.append((f"\n💡 In simple English: {tip}\n", "explain"))
    return parts


def guide_text(info: ErrorInfo | None, code: str = "", traceback_text: str = "") -> str:
    """reading_guide() as one plain string."""
    return "".join(text for text, _ in reading_guide(info, code, traceback_text)).strip("\n")


def user_traceback(exc: BaseException, code: str, filename: str = "<your code>") -> str:
    """Python's own traceback for an error in the learner's code, exactly as Python
    words it, but showing only the learner's lines, with the file called "your code"."""
    import linecache
    import traceback
    linecache.cache[filename] = (len(code), None, code.splitlines(True), filename)
    te = traceback.TracebackException.from_exception(exc)
    te.__cause__ = te.__context__ = None
    te.stack = traceback.StackSummary.from_list([f for f in te.stack if f.filename == filename])
    text = "".join(te.format())
    if not te.stack:
        text = text.replace("Traceback (most recent call last):\n", "")
    return text.replace(filename, "your code")
