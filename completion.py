"""Word suggestions while typing (auto-complete), worked out from the code itself.

suggest(code, pos, forced=False) looks at the word being typed at position
`pos` and returns matching suggestions:

  1. names from the learner's own code (variables, functions, parameters,
     loop variables, imports), nearest definitions first
  2. Python's built-in functions, with a one-line explanation
  3. keywords
  after a dot: methods for text / lists / dicts / sets (when the type can be
  told from how the variable was made), or a few functions of math / random.

It works on half-written code (no parsing that could fail), and stays quiet
inside strings and comments. No network, no AI.
"""

import keyword
import re
from dataclasses import dataclass

MIN_LETTERS = 2          # letters typed before suggestions appear on their own
MAX_SUGGESTIONS = 50


@dataclass(frozen=True)
class Suggestion:
    text: str            # what is inserted (without the brackets)
    kind: str            # "variable", "function", "parameter", "built-in", "keyword", "method", "module"
    detail: str = ""     # one-line explanation shown under the list
    call: bool = False   # insert "()" after it and put the cursor inside


BUILTINS = {
    "print": "print(...): show values on the screen",
    "input": "input(prompt): ask the user to type something; always gives text",
    "len": "len(x): how many items (or letters) x has",
    "range": "range(start, stop, step): numbers from start up to (not including) stop",
    "int": "int(x): turn x into a whole number",
    "float": "float(x): turn x into a decimal number",
    "str": "str(x): turn x into text",
    "bool": "bool(x): True or False",
    "list": "list(x): make a list",
    "dict": "dict(): make a dictionary",
    "set": "set(x): make a set (each value once)",
    "tuple": "tuple(x): make a tuple",
    "abs": "abs(x): the value without its minus sign",
    "round": "round(x, digits): round a number",
    "min": "min(...): the smallest value",
    "max": "max(...): the biggest value",
    "sum": "sum(items): add up all the numbers",
    "sorted": "sorted(items): a new list in order",
    "reversed": "reversed(items): the items backwards",
    "enumerate": "enumerate(items): pairs of (position, item)",
    "zip": "zip(a, b): pairs items from two lists",
    "type": "type(x): what kind of value x is",
    "isinstance": "isinstance(x, kind): is x that kind of value?",
    "any": "any(items): True if at least one item is true",
    "all": "all(items): True if every item is true",
    "map": "map(function, items): apply a function to every item",
    "filter": "filter(function, items): keep the items where the function says True",
    "open": "open(filename): open a file",
    "chr": "chr(n): the character with code n",
    "ord": "ord(c): the code number of a character",
    "pow": "pow(x, y): x to the power y",
    "divmod": "divmod(a, b): (a // b, a % b)",
    "help": "help(x): show Python's help for x",
}

KEYWORD_HELP = {
    "if": "if condition:  run the block only when the condition is true",
    "elif": "elif condition:  another condition to try",
    "else": "else:  run when no condition above was true",
    "for": "for item in items:  repeat for each item",
    "while": "while condition:  repeat while the condition is true",
    "def": "def name(parameters):  make a function",
    "return": "return value:  give a value back from a function",
    "break": "break:  leave the loop now",
    "continue": "continue:  skip to the next time round the loop",
    "import": "import module:  use code from a module",
    "True": "True:  yes",
    "False": "False:  no",
    "None": "None:  no value",
    "and": "a and b:  both must be true",
    "or": "a or b:  at least one must be true",
    "not": "not x:  the opposite",
    "in": "x in items:  is x one of the items?",
    "pass": "pass:  do nothing (a placeholder)",
    "class": "class Name:  make your own kind of object",
    "try": "try:  attempt something that might fail",
    "except": "except Error:  what to do if it failed",
}
KEYWORDS = sorted(set(keyword.kwlist) - {"async", "await", "nonlocal"})

METHODS = {
    "str": {
        "upper": "text in CAPITALS", "lower": "text in small letters", "strip": "remove spaces at both ends",
        "title": "Every Word Capitalised", "capitalize": "First letter capital",
        "replace": "replace(old, new): swap parts of the text", "split": "split(sep): cut into a list of words",
        "join": "sep.join(items): glue a list of texts together", "startswith": "startswith(text): does it begin with…?",
        "endswith": "endswith(text): does it end with…?", "find": "find(text): position of text, or -1",
        "count": "count(text): how many times text appears", "isdigit": "are all characters digits?",
        "isalpha": "are all characters letters?", "format": "fill in {} placeholders",
    },
    "list": {
        "append": "append(item): add an item at the end", "insert": "insert(pos, item): add an item at a position",
        "remove": "remove(item): remove the first matching item", "pop": "pop(): remove and give back the last item",
        "sort": "sort(): put the list in order", "reverse": "reverse(): turn the list around",
        "index": "index(item): position of an item", "count": "count(item): how many times it appears",
        "clear": "clear(): remove everything", "copy": "copy(): a new list with the same items",
        "extend": "extend(items): add several items at the end",
    },
    "dict": {
        "get": "get(key, default): the value, or default if the key is missing", "keys": "keys(): all the keys",
        "values": "values(): all the values", "items": "items(): (key, value) pairs",
        "pop": "pop(key): remove a key and give back its value", "update": "update(other): add or change many keys",
        "clear": "clear(): remove everything", "setdefault": "setdefault(key, value): get, or add if missing",
    },
    "set": {
        "add": "add(item): put an item in the set", "remove": "remove(item): take an item out",
        "discard": "discard(item): take out if present", "union": "union(other): items in either set",
        "intersection": "intersection(other): items in both sets", "clear": "clear(): remove everything",
    },
}
MODULES = {
    "math": {"sqrt": "sqrt(x): square root", "pi": "3.14159…", "floor": "floor(x): round down",
             "ceil": "ceil(x): round up", "pow": "pow(x, y): x to the power y"},
    "random": {"randint": "randint(a, b): a random whole number from a to b",
               "choice": "choice(items): a random item", "shuffle": "shuffle(items): mix up a list",
               "random": "random(): a random decimal from 0 to 1"},
}
NOT_CALLED = {"pi"}      # module values that aren't functions

NAME = r"[A-Za-z_]\w*"


def blank_strings_and_comments(code: str) -> tuple[str, bool]:
    """Replace string contents and comments with spaces (same length), and
    report whether the end of the code is inside a string or comment."""
    out = list(code)
    i, n = 0, len(code)
    inside = False
    while i < n:
        ch = code[i]
        if ch == "#":
            j = code.find("\n", i)
            j = n if j < 0 else j
            for k in range(i, j):
                out[k] = " "
            inside = j == n
            i = j
            continue
        if ch in "\"'":
            quote = code[i:i + 3] if code[i:i + 3] in ('"""', "'''") else ch
            j = i + len(quote)
            while j < n:
                if code[j] == "\\":
                    j += 2
                    continue
                if code.startswith(quote, j):
                    break
                if code[j] == "\n" and len(quote) == 1:
                    break                       # unclosed one-line string ends at the line end
                j += 1
            closed = j < n and code.startswith(quote, j)
            for k in range(i + len(quote), min(j, n)):
                if out[k] != "\n":
                    out[k] = " "
            if not closed and (j >= n):
                inside = True
            i = j + (len(quote) if closed else 0)
            continue
        inside = False
        i += 1
    return "".join(out), inside


def _definitions(code: str) -> list[tuple[str, str, int]]:
    """(name, kind, position) for names the code defines."""
    found = []

    def add(names: str, kind: str, pos: int):
        for part in names.split(","):
            part = part.strip().lstrip("*").split("=")[0].split(":")[0].strip()
            if re.fullmatch(NAME, part) and not keyword.iskeyword(part):
                found.append((part, kind, pos))

    for m in re.finditer(rf"^[ \t]*({NAME}(?:[ \t]*,[ \t]*{NAME})*)[ \t]*(?:[-+*/%]|//|\*\*)?=(?!=)",
                         code, re.M):
        add(m.group(1), "variable", m.start(1))
    for m in re.finditer(rf"\bfor\s+({NAME}(?:\s*,\s*{NAME})*)\s+in\b", code):
        add(m.group(1), "variable", m.start(1))
    for m in re.finditer(rf"\bdef\s+({NAME})\s*(?:\(([^)]*)\)?)?", code):
        found.append((m.group(1), "function", m.start(1)))
        if m.group(2):
            add(m.group(2), "parameter", m.start(2))
    for m in re.finditer(rf"\bclass\s+({NAME})", code):
        found.append((m.group(1), "class", m.start(1)))
    for m in re.finditer(rf"\bas\s+({NAME})", code):
        add(m.group(1), "variable", m.start(1))
    for m in re.finditer(rf"^[ \t]*import\s+([\w., \t]+)", code, re.M):
        for part in m.group(1).split(","):
            name = part.split(" as ")[0].strip().split(".")[0]
            if re.fullmatch(NAME, name):
                found.append((name, "module", m.start(1)))
    for m in re.finditer(rf"^[ \t]*from\s+[\w.]+\s+import\s+([\w, \t]+)", code, re.M):
        add(m.group(1), "variable", m.start(1))
    return found


def _type_of(code: str, name: str, before: int) -> str | None:
    """Guess what kind of value `name` holds from its last assignment before `before`."""
    last = None
    for m in re.finditer(rf"^[ \t]*{re.escape(name)}[ \t]*=(?!=)[ \t]*(.*)$", code[:before], re.M):
        last = m.group(1).strip()
    if not last:
        return None
    if re.search(r"\.split\(\s*[^)]*\)\s*$", last):      # "a b".split() / input().split() give a list
        return "list"
    if re.match(r"""^[rRbBfF]{0,2}["']""", last) or re.match(r"^(str|input)\s*\(", last) \
            or re.search(r"\.(upper|lower|strip|title|replace|capitalize)\(", last):
        return "str"
    if last.startswith("[") or re.match(r"^(list|sorted)\s*\(", last):
        return "list"
    if last.startswith("{"):
        inner = last[1:].strip()
        return "dict" if inner.startswith("}") or ":" in last else "set"
    if re.match(r"^dict\s*\(", last):
        return "dict"
    if re.match(r"^set\s*\(", last):
        return "set"
    return None


def word_before(code: str, pos: int) -> tuple[str, int]:
    """The partly typed word ending at pos, and where it starts."""
    start = pos
    while start > 0 and (code[start - 1].isalnum() or code[start - 1] == "_"):
        start -= 1
    return code[start:pos], start


def suggest(code: str, pos: int, forced: bool = False) -> tuple[str, list[Suggestion]]:
    """(prefix being replaced, suggestions). Empty list when nothing fits."""
    pos = max(0, min(pos, len(code)))
    blanked, in_string = blank_strings_and_comments(code[:pos])
    if in_string:
        return "", []
    prefix, start = word_before(code, pos)
    if prefix[:1].isdigit():
        return prefix, []

    # After a dot: methods or module functions.
    if start > 0 and code[start - 1] == ".":
        owner, _ = word_before(code, start - 1)
        options = {}
        if owner in MODULES:
            options = {k: (v, "module") for k, v in MODULES[owner].items()}
        else:
            kind = _type_of(blanked, owner, start) if owner else None
            if kind:
                options = {k: (v, "method") for k, v in METHODS[kind].items()}
        matches = [Suggestion(k, kind, d, call=k not in NOT_CALLED)
                   for k, (d, kind) in sorted(options.items()) if k.lower().startswith(prefix.lower())]
        return prefix, _drop_if_complete(prefix, matches)

    if not forced and len(prefix) < MIN_LETTERS:
        return prefix, []
    if _defining_new_name(blanked[:start]):
        return prefix, []

    low = prefix.lower()
    seen, results = set(), []
    # Own names: the definition closest above the cursor first.
    # (the word being typed is left out, so "ta" never suggests itself)
    rest, _ = blank_strings_and_comments(code[pos:])
    own = _definitions(blanked[:start] + " " * len(prefix) + rest)
    own.sort(key=lambda d: (d[2] > start, abs(start - d[2])))
    for name, kind, _ in own:
        if name not in seen and name.lower().startswith(low) and name != prefix:
            seen.add(name)
            results.append(Suggestion(name, kind, call=kind in ("function", "class")))
    for name, detail in BUILTINS.items():
        if name not in seen and name.lower().startswith(low):
            seen.add(name)
            results.append(Suggestion(name, "built-in", detail, call=True))
    for name in KEYWORDS:
        if name not in seen and name.lower().startswith(low):
            seen.add(name)
            results.append(Suggestion(name, "keyword", KEYWORD_HELP.get(name, "")))
    # Exact-case matches before different-case ones, otherwise keep the order above.
    results.sort(key=lambda s: not s.text.startswith(prefix))
    return prefix, _drop_if_complete(prefix, results[:MAX_SUGGESTIONS])


def _drop_if_complete(prefix: str, matches: list[Suggestion]) -> list[Suggestion]:
    """Nothing to add if the only match is exactly what's already typed."""
    if len(matches) == 1 and matches[0].text == prefix and not matches[0].call:
        return []
    return matches


def _defining_new_name(before: str) -> bool:
    """Typing the name in `def name`, `class name`, `for name in` or `as name`:
    that's a new name, so suggestions would only get in the way."""
    line = before[before.rfind("\n") + 1:]
    return bool(re.search(r"\b(def|class|as)\s+$", line) or re.search(rf"\bfor\s+({NAME}\s*,\s*)*$", line))


# ----- hover help -----------------------------------------------------------

EXAMPLES = {
    "print": 'print("Hello", name)', "input": 'name = input("Your name? ")', "len": 'len("cat")  # 3',
    "range": "for i in range(1, 4):  # 1, 2, 3", "int": 'int("42")  # 42', "float": 'float("2.5")  # 2.5',
    "str": 'str(7) + " days"', "abs": "abs(-5)  # 5", "round": "round(3.14159, 2)  # 3.14",
    "min": "min(4, 9, 2)  # 2", "max": "max(4, 9, 2)  # 9", "sum": "sum([1, 2, 3])  # 6",
    "sorted": "sorted([3, 1, 2])  # [1, 2, 3]", "enumerate": "for i, name in enumerate(names):",
    "type": "type(3.5)  # <class 'float'>", "list": 'list("abc")  # [\'a\', \'b\', \'c\']',
    "if": "if age >= 18:\n    print(\"Adult\")", "elif": "elif age >= 13:\n    print(\"Teen\")",
    "else": "else:\n    print(\"Child\")", "for": "for fruit in fruits:\n    print(fruit)",
    "while": "while count < 3:\n    count += 1", "def": "def greet(name):\n    print(\"Hi\", name)",
    "return": "return a + b", "in": '"a" in "cat"  # True', "not": "not True  # False",
    "and": "x > 0 and x < 10", "or": 'answer == "y" or answer == "yes"',
    "break": "if answer == \"q\":\n    break",
    "upper": '"hi".upper()  # "HI"', "lower": '"Hi".lower()  # "hi"', "strip": '"  hi ".strip()  # "hi"',
    "split": '"a b c".split()  # ["a", "b", "c"]', "replace": '"cat".replace("c", "b")  # "bat"',
    "append": "items.append(\"pen\")", "sort": "numbers.sort()", "get": 'ages.get("Ben", 0)',
    "join": '", ".join(["a", "b"])  # "a, b"', "randint": "random.randint(1, 6)",
    "choice": "random.choice([\"rock\", \"paper\"])", "sqrt": "math.sqrt(16)  # 4.0",
}


def word_at(code: str, pos: int) -> tuple[str, int, int]:
    """The whole word touching position pos: (word, start, end)."""
    start = end = pos
    while start > 0 and (code[start - 1].isalnum() or code[start - 1] == "_"):
        start -= 1
    while end < len(code) and (code[end].isalnum() or code[end] == "_"):
        end += 1
    return code[start:end], start, end


def describe_word(code: str, pos: int) -> str | None:
    """Help text for the word under the mouse, or None."""
    word, start, end = word_at(code, pos)
    if not word or word[0].isdigit():
        return None
    blanked, _ = blank_strings_and_comments(code)
    if blanked[start:end] != word:
        return None                      # inside a string or comment

    def with_example(text: str, key: str) -> str:
        return text + (f"\n\nExample:\n{EXAMPLES[key]}" if key in EXAMPLES else "")

    if start > 0 and code[start - 1] == ".":
        owner, _ = word_before(code, start - 1)
        if owner in MODULES and word in MODULES[owner]:
            return with_example(f"{owner}.{word}: {MODULES[owner][word]}", word)
        kind = _type_of(blanked, owner, start) if owner else None
        if kind and word in METHODS[kind]:
            return with_example(f"{kind} method .{word}(): {METHODS[kind][word]}", word)
        for kind_name, methods in METHODS.items():
            if word in methods:
                return with_example(f".{word}(): {methods[word]} ({kind_name} method)", word)
        return None
    defs = [d for d in _definitions(blanked) if d[0] == word]
    if defs:
        name, kind, at = min(defs, key=lambda d: d[2])
        line = code.count("\n", 0, at) + 1
        what = {"variable": "Your variable", "function": "Your function", "parameter": "A parameter",
                "class": "Your class", "module": "A module you imported"}.get(kind, "Your name")
        return f"{what} {name}, first made on line {line}."
    if word in BUILTINS:
        return with_example(BUILTINS[word], word)
    if word in KEYWORD_HELP:
        return with_example(KEYWORD_HELP[word], word)
    if keyword.iskeyword(word):
        return f"{word}: a Python keyword"
    return None


# ----- syntax check while typing ---------------------------------------------

@dataclass(frozen=True)
class LiveError:
    line: int            # 1-based
    start: int           # 0-based column where the underline starts
    end: int             # 0-based column where it ends (exclusive)
    type: str
    message: str


def find_syntax_error(code: str) -> LiveError | None:
    """Compile (never run) the code and report the first syntax error."""
    import warnings
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            compile(code, "<your code>", "exec", dont_inherit=True)
    except SyntaxError as e:
        if not e.lineno:
            return None
        lines = code.split("\n")
        text = lines[e.lineno - 1] if e.lineno <= len(lines) else ""
        start = max(0, (e.offset or 1) - 1)
        end = (e.end_offset - 1) if (e.end_offset and e.end_lineno == e.lineno) else start + 1
        if start >= len(text):                     # error at the end of the line: underline the last character
            start = max(0, len(text.rstrip()) - 1)
            end = start + 1
        if end <= start:
            end = start + 1
        if not text.strip():                       # nothing to underline on a blank line: use the whole line
            start, end = 0, max(1, len(text))
        return LiveError(e.lineno, start, min(end, max(len(text), start + 1)), type(e).__name__, e.msg)
    except (ValueError, OverflowError, RecursionError, MemoryError):
        return None
    return None


def insertion(s: Suggestion, next_char: str) -> tuple[str, int]:
    """Text to insert for a chosen suggestion, and how far back to put the cursor."""
    if s.call and next_char != "(":
        return s.text + "()", 1      # cursor between the brackets
    return s.text, 0
