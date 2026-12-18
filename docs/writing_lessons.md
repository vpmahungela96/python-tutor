# How to write lessons for Python Tutor

Lessons are plain text files in **TOML** format. You can write them in
Notepad (save as UTF-8). Each lesson is one `.toml` file.

## A complete lesson

```toml
id = "loops-03"                  # unique in its pack: lowercase, digits, - and _
title = "Counting with for loops"
unit = "Repetition"              # lessons with the same unit are grouped together
order = 3                        # position inside the unit

explanation = '''
A `for` loop repeats code once for each item.

```python
for n in range(3):
    print(n)
```
'''

[exercise]
task = "Print the numbers 1 to 5, one per line."
starter_code = '''
# write your loop here
'''
hints = [
  "range() can take a start and an end.",
  "range(1, 6) gives 1, 2, 3, 4, 5.",
]
solution = '''
for n in range(1, 6):
    print(n)
'''                              # optional, never shown; used to verify the lesson

[tests]
expected_output = "1\n2\n3\n4\n5"
```

`explanation` and `task` use **Markdown**: `**bold**`, `` `code` ``,
and code blocks with three backticks.

Text between `'''` and `'''` can span many lines and is kept exactly as
typed, which makes it ideal for code.

## Three ways to test an answer

### 1. Compare what the program prints

```toml
[tests]
expected_output = "Hello, world!"
```

Spaces at the end of lines and blank lines at the very end are ignored.

### 2. Give input, compare what it prints

`input()` is answered with the values in `inputs`. Like in a real terminal,
the prompt and the typed answer both appear in the output:

```toml
[tests]
runs = [
  { inputs = ["Ana"], expected_output = "What is your name? Ana\nHello, Ana!" },
  { inputs = ["Sam"], expected_output = "What is your name? Sam\nHello, Sam!" },
]
```

(For a single run you can also write `inputs = [...]` and
`expected_output = "..."` directly under `[tests]`.)

### 3. Call the learner's function

```toml
[tests]
function = "add"
cases = [
  { args = [2, 3], expect = 5 },
  { args = [-1, 1], expect = 0 },
]
```

`args` is always a list. To pass one list as the argument, wrap it:
`args = [[1, 2, 3]]`. Decimal numbers are compared with a tiny tolerance.

## Requiring a technique: `must_use`

Without it, a learner can pass "print 1 to 5 with a loop" by writing five
`print()` lines. `must_use` makes Check insist on the technique:

```toml
[tests]
expected_output = "1\n2\n3\n4\n5"
must_use = ["for"]
```

Allowed words:

| Word | The code must contain… |
|---|---|
| `for`, `while`, `if` | that kind of statement |
| `def`, `return` | a function definition / a return |
| `break`, `continue` | that statement |
| `fstring` | an f-string |
| `try`, `raise`, `assert` | a `try` / `except` block / a `raise` / an `assert` statement |
| `comprehension` | a list comprehension: `[n * 2 for n in numbers]` |
| any other name, e.g. `len`, `append`, `lower` | a call to it: `len(...)`, `x.append(...)` |

The code is only inspected, never changed. If the output is right but a
technique is missing, the learner sees "Almost! … this exercise asks you
to use a for loop."

## Several versions of one exercise: `[[variants]]`

Give the same exercise with different values. Learners get a
**🔀 New version** button to practise again.

Write `{{name}}` wherever a value changes, then list one `[[variants]]`
table per version. Every version must set the same names:

```toml
[exercise]
task = "Use a loop to add up the numbers from 1 to {{n}}."
starter_code = "total = 0"
solution = '''
total = 0
for i in range(1, {{n}} + 1):
    total += i
print(f"Total: {total}")
'''

[tests]
expected_output = "Total: {{total}}"
must_use = ["for"]

[[variants]]
n = 10
total = 55

[[variants]]
n = 100
total = 5050
```

- `{{name}}` works in the explanation, the whole `[exercise]` and `[tests]`
  (not in `id`, `title`, `unit` or `order`).
- Inside `cases`, a value written exactly as `"{{x}}"` keeps its type, so
  `args = ["{{x}}"]` passes a number if `x = 5`.
- Without `[[variants]]`, braces are left alone, so `{{` in ordinary
  lessons is safe.
- `tools/make_pack.py` checks **every** version.

## Other kinds of exercise: `type`

By default a lesson asks the learner to write code. Add `type = "..."` at
the top of the file (next to `id` and `title`) for a different kind:

| `type` | The learner… | You write |
|---|---|---|
| `"code"` (default) | writes code | `starter_code`, `solution`, `[tests]` |
| `"fix"` | repairs broken code | `starter_code` (the broken code, required), `solution`, `[tests]` |
| `"predict"` | reads a program and types what it prints | `code` (the program), `[tests]` with only `expected_output` |
| `"order"` | drags mixed-up lines into the right order | `solution` (2–25 lines), `[tests]` |
| `"quiz"` | answers multiple-choice questions | `[[questions]]` (no `[exercise]` code, no `[tests]`) |

**fix**: the starter code must fail the tests (the tool checks this), so the
bug is real. Say in the task how many bugs there are.

**predict**: the program is shown read-only. ▶ Run unlocks only after the
first guess, so learners think before they look. The tool checks that the
program really prints `expected_output`. Programs here can't use `input()`.

```toml
type = "predict"
[exercise]
task = "What will this program print?"
code = '''
x = 3
x = x * 2
print(x)
'''
[tests]
expected_output = "6"
```

**order**: the lines of `solution` are shuffled, with their indentation
kept. The learner's order is run against `[tests]`, so any order that works
is accepted. Blank lines are dropped.

**quiz**: `answer` is the **number** of the right choice, counting from 1.
`explain` is shown once the question is answered correctly; always write one.
Questions and explanations can use Markdown, including `` `code` ``.

```toml
type = "quiz"

[[questions]]
question = 'What does `print("5" + "5")` show?'
choices = ["10", "55", "An error"]
answer = 2
explain = "Both are text, so + joins them."
```

Variants (`[[variants]]`) work with every type.

## Making a lesson pack (.pypack)

Put your lessons in a folder like this:

```
my_pack/
  pack.toml
  lessons/
    01_first.toml
    02_second.toml
```

`pack.toml`:

```toml
id = "my-pack"                   # unique: lowercase, digits, - and _
name = "My Python Pack"
author = "Your Name"
version = "1.0"
description = "What this pack teaches."
units = ["Unit one", "Unit two"] # order of the units
```

Then build the pack:

```
python tools/make_pack.py my_pack
```

This checks every lesson, then tries each exercise: a `solution` must pass
and the starter code must not, and a predict program must really print its
expected output. Then it writes `my_pack.pypack`.
In the app, use **File → Import lessons…**.

A single lesson `.toml` can also be imported directly; it appears under
**My lessons**.
