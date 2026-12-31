# Python Tutor

A Windows desktop app that teaches Python to beginners. Works fully offline;
an optional AI helper (off by default) can use a free online AI service or
Ollama running on your own computer. See [docs/ai_helper.md](docs/ai_helper.md).

## Run it

```
pip install -r requirements.txt
python main.py
```

Progress, settings and imported packs are stored in `%APPDATA%\PythonTutor`.

## Terminal (desktop)

**Ctrl+`**, the ⌨ Terminal button or Go → Terminal opens Command Prompt in a panel at the bottom of the
window, on every screen. It is the real `cmd.exe` in a Windows console (ConPTY), so `cd`, `dir`, Tab,
arrow-key history, Ctrl+C and interactive programs work as usual. `python` and `pip` are the ones ▶ Run
uses. A new terminal starts in the Playground's project folder (or the current file's folder, or your
user folder). ▲ Maximize fills the window; ✕ hides the panel and keeps it running; 🗑 stops it.
It needs `pywinpty` and `pyte` (in `requirements.txt`).

## Run the tests

```
python -m unittest discover tests -v
```

## Lessons

Lessons are TOML files; see [docs/writing_lessons.md](docs/writing_lessons.md).
Build a shareable `.pypack` from a lesson folder with:

```
python tools/make_pack.py examples/loops_extra
```

## Project layout

```
main.py              starts the app
paths.py             where app files and user data live
packages.py          installs packages into the app's own environment
package_info.py      package search and names (both apps)
settings.py          user settings (theme, font sizes, AI) in settings.json
friendly_errors.py   plain-language explanations of Python errors
completion.py        word suggestions while typing (works on half-written code)
app/                 the window and its screens
  main_window.py     switches screens, import/remove packs
  home_screen.py     progress, Continue, lesson list
  lesson_screen.py   all exercise kinds, Check / Hint / Next, practice, Ask AI tab
  playground.py      small IDE: file tabs, project folder, AI side panel
  terminal_panel.py  the Command Prompt panel at the bottom (buttons, maximize)
  terminal_view.py   draws the console screen; keys, mouse, copy and paste
  console_process.py runs cmd.exe in a real console (ConPTY)
  project_panel.py   the files of the open folder (new, rename, delete)
  workspace.py       editor + find bar + output + runner (shared)
  exercise_panels.py order list, quiz questions, prediction box
  step_view.py       step through code line by line, watching variables
  celebration.py     confetti when a unit or practice session is finished
  find_bar.py        Find / Replace (Ctrl+F, Ctrl+H)
  completion_popup.py the suggestion list under the cursor
  ai_panel.py        the Ask AI conversation panel
  background.py      runs slow work (AI requests) off the main thread
  markdown_view.py   Markdown display with shaded code blocks
  theme.py           light and dark colours
  settings_dialog.py the Settings window (Appearance, AI helper)
  editor.py          code editor (line numbers, auto-indent)
  highlighter.py     Python syntax colours
  output_panel.py    program output + input box for input()
ai/                  optional AI helper
  client.py          OpenAI-compatible API client (standard library only)
  prompts.py         tutor rules and what the AI is shown
runner/              runs code in a separate Python process
checker/             tests learner answers (output or function checks)
tracer/              records a program step by step (for the step view)
course/              lesson format, validation, library, pack import,
                     answer checking (quiz, predict), lesson verification
progress/            SQLite store: progress, practice schedule, daily activity
lessons/core/        the built-in course (103 lessons, 11 units)
lessons/sixty-day/   the 60-Day Python Plan and practice (78 lessons, 6 units), on its own Home tab
lessons/stage-2/     Stage 2: real projects (24 lessons, 6 units)
lessons/stem/        maths and science with Python (10 lessons)
examples/            an example lesson pack
docs/                guides for lesson authors and AI setup
tools/make_pack.py   validate + build .pypack files
tests/               automated tests
```

## Web version (phones, tablets, any browser)

The same lessons also run as an installable web app. Python runs inside the
browser with [Pyodide](https://pyodide.org), so there is no server: the site is
plain files, hosted free on GitHub Pages. After the first visit it works offline.

```
python tools/build_web.py --serve     # build into site/ and open http://localhost:8000
node web/tests/bridge.test.mjs        # check every lesson's solution passes in the browser's Python
node web/tests/pairs.test.mjs         # auto-closing brackets and quotes in the web editor
node web/tests/find.test.mjs          # Find / Replace in the web editor
```

- `web/` holds the page: `js/app.js` (screens), `js/editor.js`, `js/highlight.js`
  (a port of `app/highlighter.py`: keep them in step), `js/themes.js` (the six VS Code
  themes, same values as `app/theme.py`), `worker.js` + `js/python.js` (runs Python in
  the background), `sw.js` (offline + live `input()`), `py/web_bridge.py`, `js/step.js` (👣 Step),
  `js/pairs.js` (auto-closing brackets and quotes), `js/find.js` (Find / Replace: Ctrl+F,
  Ctrl+H, or the 🔍 key above a phone keyboard).
- The lesson loader, checker, friendly errors and line explanations are the desktop
  app's own modules, unchanged (`checker/evaluate.py` holds the Qt-free part of checking).
- Progress is kept in the browser on each device; Settings has backup and restore.
- Home → **Import lessons** takes a `.pypack` or `.toml`, checked by the desktop app's own
  `course/packs.py`; imported packs are kept in the browser (IndexedDB, mounted at `/packs`).
- Publishing: `.github/workflows/pages.yml` builds and publishes on every push to `main`.
  One-time setup on GitHub: Settings → Pages → Source: **GitHub Actions**.
- 👣 Step and the live mistake underline run the desktop app's own `tracer/script.py` and
  `completion.find_syntax_error` in the browser (`js/step.js`, `js/editor.js`).
- Each lesson pack has its own tab on Home, in both apps.
- NumPy and matplotlib (used by the 60-day plan) are copied into `site/pyodide/`, but a device
  only downloads them the first time code imports them (`worker.js`, `loadImports`).
- **⌨ Terminal** in the web version runs Python line by line and takes `pip install`, `pip uninstall` and
  `pip list` (`terminal_repl.py`). The desktop app has a real Command Prompt instead: see below.
- The Playground has file tabs and a project panel. The web version has no folder to open, so
  its project files are kept in the browser (`js/project.js`); Open adds files, Save downloads one.
- **📦 Packages** (both apps) searches popular packages, looks up any exact name on PyPI and installs it.
  The web version installs pure-Python packages and those built for Pyodide.
  Hover help uses `completion.describe_word`, so it says the same as the desktop app.
- Not in the web version yet: AI helper, spaced practice.

## Android app

`android/` wraps the web screens in an app and runs Python natively with
[Chaquopy](https://chaquo.com/chaquopy/), so programs can work with files on the
phone (after you allow "All files access"). `.github/workflows/android.yml`
builds the APK and puts it on the **android-latest** release.
Packages can't be installed inside the Android app yet; NumPy and matplotlib are included.

## Build stages

1. Skeleton: editor, Run/Stop, live output, input(), time limit  ✅
2. Lessons & checking: TOML lessons, Check/Hint, progress, `.pypack` import  ✅
3. Curriculum: 40 lessons in Units 1–5, exercise versions, `must_use`  ✅
4. Polish: friendly error messages, light/dark theme, font sizes  ✅
5. AI helper: optional, off by default; Ollama, Gemini, Groq, OpenRouter or any OpenAI-compatible service  ✅
   - Extras: fix / predict / order / quiz exercises, step-through view, spaced practice,
     streaks and celebrations, editor helpers (auto-close, Ctrl+/, Find/Replace, undoable reset)  ✅
6. Installer (`Setup.exe` with bundled Python)
7. More units: 6 Working with text, 7 Handling errors, 8 More tools (modules, enumerate/zip,
   comprehensions, sorting with key)  ✅. Still to come: files, objects (classes), capstone project
