// Python Tutor on the web: screens and behaviour. Mirrors the desktop app
// (app/home_screen.py, app/lesson_screen.py) with a layout that also fits phones.

import { python } from "./python.js";
import { Project, cleanPath, isPython, MAX_FILE_BYTES } from "./project.js";
import { CodeEditor } from "./editor.js";
import { renderMarkdown } from "./markdown.js";
import { escapeHtml, highlightLines } from "./highlight.js";
import { THEMES, applyTheme } from "./themes.js";
import { store, today, DEFAULT_SETTINGS } from "./store.js";
import { openStepView } from "./step.js";
import { PackagesScreen } from "./packages.js";
import { TerminalScreen } from "./terminal.js";

const SOLUTION_AFTER = 3;        // failed checks (after all hints) before the solution can be seen
const KIND_ICONS = { fix: "🐞", predict: "🔮", order: "🧩", quiz: "❓" };
const RESET_LABELS = { code: "Reset", fix: "Reset", predict: "Clear", order: "Shuffle", quiz: "Clear" };
const APPLY_LABELS = { code: "Put this code in my editor", fix: "Put this code in my editor",
  order: "Put the lines in order for me", predict: "Fill in my answer", quiz: "Select the right answers" };
const DEFAULT_TASKS = {
  predict: "Read the program and type exactly what it will print.",
  order: "Put the lines in the order that makes the program work.",
  fix: "The program has a bug. Find it and fix it.",
};
const KEYBAR_KEYS = ["🔍", "⇥", "(", ")", ":", '"', "'", "=", "[", "]", "{", "}", "#", "+", "-", "*", "/",
  "<", ">", "_", ",", ".", "!", "%"];

const $ = (sel, root = document) => root.querySelector(sel);
const view = $("#view");
const titleEl = $("#title");

let course = null;               // {packs, reference, errors}
const lessons = new Map();       // key -> {lesson, pack, unit, index, seq}
let screen = null;               // the open screen object, with .leave()
let installPrompt = null;

// ----- start-up -----------------------------------------------------------------

function applySettings() {
  const s = store.settings;
  applyTheme(s.theme);
  document.documentElement.style.setProperty("--text-size", `${s.textSize}px`);
  screen?.setCodeSize?.(s.codeSize);
  screen?.editor?.runLiveCheck?.();
}

// The live underline: compile (never run) the code in Python, if the setting is on.
const liveCheck = (code) => (store.settings.liveChecks ? python.quickCall("live_check", code) : null);
const describe = (code, pos) => (store.settings.hoverHelp ? python.quickCall("describe", code, pos) : null);

function stepThrough(code, inputs, project = null) {
  return openStepView(code, inputs, { openModal, askForInputs, codeSize: store.settings.codeSize, project });
}

// While NumPy or matplotlib downloads (the first time code imports them), say so.
let loadingNote = null;
python.onLoading = (text) => {
  loadingNote?.remove();
  loadingNote = text ? el(`<div class="toast" role="status">${escapeHtml(text)}</div>`) : null;
  if (loadingNote) document.body.append(loadingNote);
};

async function main() {
  applySettings();
  const status = $("#loading-status");
  try {
    course = await python.start((text) => { status.textContent = text; });
  } catch (err) {
    status.textContent = "Python could not start: " + err.message;
    $("#loading-tip").textContent = "Check your internet connection for the first visit, then reload the page.";
    return;
  }
  setCourse(course);
  $("#loading").hidden = true;
  window.addEventListener("hashchange", route);
  route();
}

function setCourse(data) {
  course = data;
  lessons.clear();
  for (const pack of course.packs) {
    const seq = pack.units.flatMap((u) => u.lessons);
    pack.units.forEach((unit) => unit.lessons.forEach((lesson) => {
      lessons.set(lesson.key, { lesson, pack, unit, index: seq.indexOf(lesson), seq });
    }));
  }
}

function route() {
  screen?.leave?.();
  screen = null;
  window.scrollTo(0, 0);
  const hash = decodeURIComponent(location.hash.slice(1));
  const [, page, arg] = hash.match(/^\/?([^/]*)\/?(.*)$/) || [];
  $("#home-btn").hidden = !page;
  if (page === "lesson" && lessons.has(arg)) screen = new LessonScreen(arg);
  else if (page === "playground") screen = new PlaygroundScreen();
  else if (page === "reference") screen = new ReferenceScreen();
  else if (page === "terminal") {
    titleEl.textContent = "Terminal";
    document.title = "Terminal · Python Tutor";
    screen = new TerminalScreen(view, { Output, askForInputs });
  }
  else if (page === "packages") {
    titleEl.textContent = "Packages";
    document.title = "Packages · Python Tutor";
    screen = new PackagesScreen(view, { openModal, escapeHtml });
  }
  else screen = new HomeScreen();
  renderTopNav();
}

// The top bar on wide screens: a tab for each course, then the Playground and Reference.
function renderTopNav() {
  const nav = $("#topnav");
  const page = location.hash.replace(/^#\/?/, "").split("/")[0];
  const open = page === "lesson" ? screen?.info?.pack.id : page ? null : homeTab();
  const link = (id, label) => `<a href="#/${id}" ${page === id ? 'aria-current="page"' : ""}>${label}</a>`;
  nav.innerHTML = `<div class="courses">${course.packs.map((p) =>
    `<button data-pack="${escapeHtml(p.id)}" ${p.id === open ? 'aria-current="true"' : ""}>${escapeHtml(p.name)}</button>`).join("")}</div>
    ${link("playground", "Playground")}${link("reference", "Reference")}`;
  nav.querySelectorAll("button").forEach((b) => {
    b.onclick = () => {
      setHomeTab(b.dataset.pack);
      if (location.hash.replace(/^#\/?/, "")) go("/");
      else { screen.showPack(b.dataset.pack, false); renderTopNav(); }
    };
  });
}

const go = (hash) => { location.hash = hash; };

// ----- course helpers -------------------------------------------------------------

function nextLesson(key) {
  const info = lessons.get(key);
  return info.seq[info.index + 1] || null;
}

function continueLesson(passed) {
  const last = lessons.get(store.last);
  const packs = last ? [last.pack, ...course.packs.filter((p) => p !== last.pack)] : course.packs;
  for (const pack of packs) {
    for (const lesson of pack.units.flatMap((u) => u.lessons)) {
      if (!passed.has(lesson.key)) return lesson;
    }
  }
  return last ? last.lesson : null;
}

function el(html) {
  const t = document.createElement("template");
  t.innerHTML = html.trim();
  return t.content.firstElementChild;
}

// ----- modals ---------------------------------------------------------------------

function openModal(title, bodyHtml, buttons = [{ label: "Close" }], { className = "", onClose = null } = {}) {
  const modal = el(`
    <div class="modal-backdrop">
      <div class="modal ${className}" role="dialog" aria-modal="true" aria-label="${escapeHtml(title)}">
        <div class="modal-head"><h2>${escapeHtml(title)}</h2>
          <button class="icon-btn modal-x" aria-label="Close">✕</button></div>
        <div class="modal-body">${bodyHtml}</div>
        <div class="modal-buttons"></div>
      </div>
    </div>`);
  const close = () => {
    if (!modal.isConnected) return;
    modal.remove();
    document.removeEventListener("keydown", onKey);
    onClose?.();
  };
  const onKey = (e) => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", onKey);
  modal.addEventListener("click", (e) => { if (e.target === modal) close(); });
  $(".modal-x", modal).onclick = close;
  for (const b of buttons) {
    const btn = el(`<button class="${b.primary ? "primary" : ""}">${escapeHtml(b.label)}</button>`);
    btn.onclick = () => { if (b.action?.() !== false) close(); };
    $(".modal-buttons", modal).append(btn);
  }
  $("#modal-root").append(modal);
  return { modal, close };
}

function celebrate(title, text) {
  openModal(title, `<p class="celebrate-text">${escapeHtml(text)}</p>`, [{ label: "Yay! 🎉", primary: true }]);
}

// ----- output panel ------------------------------------------------------------------

class Output {
  constructor(host) {
    host.innerHTML = `
      <div class="pane-title">Output</div>
      <pre class="output" tabindex="0" aria-live="polite"></pre>
      <form class="input-row" autocomplete="off">
        <input class="program-input" enterkeyhint="send" autocapitalize="off" autocorrect="off" spellcheck="false"
          placeholder="Type input for your program here and press Enter" disabled>
        <button type="submit" disabled>Send</button>
      </form>`;
    this.pre = $(".output", host);
    this.form = $(".input-row", host);
    this.input = $(".program-input", host);
    this.button = $("button", this.form);
    this.form.onsubmit = (e) => {
      e.preventDefault();
      if (this.input.disabled) return;
      python.sendInput(this.input.value);
      this.input.value = "";
      this.setInputEnabled(false);
    };
  }

  clear() { this.pre.textContent = ""; }

  // Scroll so the last text starting with `start` is at the top of the panel.
  showFrom(start) {
    const spans = [...this.pre.querySelectorAll("span")].reverse();
    const span = spans.find((s) => s.textContent.trimStart().startsWith(start));
    if (span) this.pre.scrollTop += span.getBoundingClientRect().top - this.pre.getBoundingClientRect().top - 8;
  }

  write(text, kind = "output") {
    if (!text) return;
    const span = document.createElement("span");
    span.className = `out-${kind}`;
    span.textContent = text;
    this.pre.append(span);
    this.pre.scrollTop = this.pre.scrollHeight;
  }

  setInputEnabled(enabled) {
    this.input.disabled = !enabled;
    this.button.disabled = !enabled;
    if (enabled) this.input.focus({ preventScroll: false });
  }
}

// Ask for a program's answers in advance (only when live input isn't possible).
function askForInputs(defaults, {
  title = "This program asks for input", button = "▶ Run",
  note = "This browser can't pause a program while you type, so the answers are given in advance.",
} = {}) {
  return new Promise((resolve) => {
    let answered = false;
    const { modal } = openModal(title,
      `<p>This program asks for input. Type the answers it should get, one per line:</p>
       <textarea class="answers" rows="5" spellcheck="false" autocapitalize="off">${escapeHtml(defaults.join("\n"))}</textarea>
       <p class="muted small">${escapeHtml(note)}</p>`,
      [{ label: "Cancel" }, { label: button, primary: true, action: () => {
        answered = true;
        const lines = $(".answers", modal).value.split("\n");
        while (lines.length && lines[lines.length - 1] === "") lines.pop();
        resolve(lines);
      } }], { onClose: () => { if (!answered) resolve(null); } });
    $(".answers", modal).focus();
  });
}

// Run code in the output panel. Shared by lessons and the playground.
async function runCode(code, output, { inputs = [], onLine = () => {}, project = null, onFiles = () => {} } = {}) {
  output.clear();
  let queued = [];
  if (!python.liveInput && /\binput\s*\(/.test(code)) {
    queued = await askForInputs(inputs);
    if (queued === null) return "cancelled";
  }
  const status = await python.run(code, {
    inputs: queued,
    project,
    onFiles,
    onOutput: (text, kind) => {
      if (kind.startsWith("line:")) {
        onLine(Number(kind.slice(5)));
        // Start the view at Python's own message, not at the end of the explanation.
        output.showFrom(/Traceback/.test(output.pre.textContent) ? "Traceback" : "File \"your code\"");
      }
      else output.write(text, kind);
    },
    onNeedInput: () => output.setInputEnabled(true),
  });
  output.setInputEnabled(false);
  if (status === "stopped") output.write("\n■ Stopped.\n", "info");
  else if (status === "timeout") output.write("\n⏱ Stopped after 30 seconds without input. Is there a loop that never ends?\n", "fail");
  else if (status === "done" && !output.pre.textContent) output.write("(The program finished without printing anything.)\n", "info");
  return status;
}

// Shows extra symbol keys above a phone keyboard while the editor is focused.
function setupKeybar(editor) {
  const bar = $("#keybar");
  bar.innerHTML = KEYBAR_KEYS.map((k) => `<button type="button" tabindex="-1"${k === "🔍" ? ' title="Find and replace" aria-label="Find and replace"' : ""}>${escapeHtml(k)}</button>`).join("");
  const press = (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    e.preventDefault();                       // keep the keyboard open
    if (b.textContent === "🔍") editor.openFind(!editor.readOnly);   // Find / Replace
    else editor.insert(b.textContent === "⇥" ? "\t" : b.textContent);
  };
  const coarse = window.matchMedia("(pointer: coarse)").matches;
  let hideTimer = 0;
  const show = (on) => {
    clearTimeout(hideTimer);
    bar.hidden = !on;
    document.body.classList.toggle("keybar-open", on);   // the screen makes room for the bar
    positionKeybar();
  };
  bar.onpointerdown = press;
  editor.input.addEventListener("focus", () => {
    bar.onpointerdown = press;
    show(coarse && !editor.readOnly);
  });
  // Hide a moment later: hiding at once would move the toolbar under the finger
  // before the tap on Run or Check lands.
  editor.input.addEventListener("blur", () => { hideTimer = setTimeout(() => show(false), 300); });
}

function positionKeybar() {
  const vv = window.visualViewport;
  if (!vv) return;
  const offset = Math.max(0, window.innerHeight - (vv.height + vv.offsetTop));
  document.documentElement.style.setProperty("--keyboard-offset", `${offset}px`);
}
window.visualViewport?.addEventListener("resize", positionKeybar);
window.visualViewport?.addEventListener("scroll", positionKeybar);

// ----- home screen --------------------------------------------------------------------------

// One tab per lesson pack, like the desktop app. The tab showing is remembered on this device.
const HOME_TAB_KEY = "pytutor.homeTab";

function homeTab() {
  let id = null;
  try { id = localStorage.getItem(HOME_TAB_KEY); } catch { /* storage blocked */ }
  if (!course.packs.some((p) => p.id === id)) id = lessons.get(store.last)?.pack.id ?? course.packs[0]?.id;
  return id;
}

function setHomeTab(id) {
  try { localStorage.setItem(HOME_TAB_KEY, id); } catch { /* storage blocked */ }
}

class HomeScreen {
  constructor() {
    titleEl.textContent = "Python Tutor";
    document.title = "Python Tutor";
    const passed = store.passedKeys();
    const streak = store.streak();
    const week = store.completedSince(today(-6));
    const stats = [];
    if (streak) stats.push(`🔥 ${streak}-day streak` + (store.solvedToday() ? "" : " (solve something today to keep it)"));
    if (week) stats.push(`✓ ${week} lesson${week !== 1 ? "s" : ""} completed this week`);
    const tabId = homeTab();
    const tabs = course.packs.length > 1 ? `<div class="pack-tabs" role="tablist">${course.packs.map((p) => {
      const n = p.units.reduce((sum, u) => sum + u.lessons.length, 0);
      const d = p.units.flatMap((u) => u.lessons).filter((l) => passed.has(l.key)).length;
      return `<button role="tab" class="pack-tab" data-pack="${escapeHtml(p.id)}" aria-selected="${p.id === tabId}"
        title="${escapeHtml(`${p.name} — by ${p.author}, version ${p.version}`)}">${escapeHtml(p.name)}
        <span class="pack-tab-count">${d}/${n}</span></button>`;
    }).join("")}</div>` : "";

    view.innerHTML = `
      <section class="home">
        <h1>Learn Python, step by step</h1>
        ${course.errors.length ? `<pre class="warning">${escapeHtml(course.errors.join("\n\n"))}</pre>` : ""}
        ${tabs}
        <div class="pack-view" role="tabpanel"></div>
        <div class="pack-lessons"></div>
        ${stats.length ? `<div class="stats">${stats.join("&nbsp;&nbsp;·&nbsp;&nbsp;")}</div>` : ""}
        <div class="home-actions">
          <button id="playground" class="narrow-only">🧪 Playground</button>
          <button id="reference" class="narrow-only">📖 Reference</button>
          <button id="packages">📦 Packages</button>
          <button id="terminal">⌨ Terminal</button>
          <button id="import" title="Add a lesson pack (.pypack) or a single lesson (.toml)">📥 Import lessons</button>
          <button id="install" ${installPrompt ? "" : "hidden"}>📲 Install app</button>
          <input type="file" id="import-file" accept=".pypack,.toml" hidden>
        </div>
      </section>`;
    $("#playground").onclick = () => go("/playground");
    $("#reference").onclick = () => go("/reference");
    $("#packages").onclick = () => go("/packages");
    $("#terminal").onclick = () => go("/terminal");
    $("#install").onclick = async () => {
      if (!installPrompt) return;
      installPrompt.prompt();
      await installPrompt.userChoice;
      installPrompt = null;
      $("#install").hidden = true;
    };
    $("#import").onclick = () => $("#import-file").click();
    $("#import-file").onchange = (e) => { const file = e.target.files[0]; e.target.value = ""; if (file) importLessons(file); };
    view.querySelectorAll(".pack-tab").forEach((b) => {
      b.onclick = () => { this.showPack(b.dataset.pack, true); renderTopNav(); };
      b.onkeydown = (e) => {                     // ← → move between tabs
        const all = [...view.querySelectorAll(".pack-tab")];
        const i = all.indexOf(b) + (e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0);
        if (i !== all.indexOf(b) && all[i]) { e.preventDefault(); all[i].focus(); all[i].click(); }
      };
    });
    this.showPack(tabId, false);
  }

  // Show one pack: its progress, its Continue button and its lessons.
  showPack(packId, remember) {
    const pack = course.packs.find((p) => p.id === packId) || course.packs[0];
    if (!pack) return;
    if (remember) setHomeTab(pack.id);
    view.querySelectorAll(".pack-tab").forEach((b) => {
      const on = b.dataset.pack === pack.id;
      b.setAttribute("aria-selected", String(on));
      b.tabIndex = on ? 0 : -1;
    });
    const passed = store.passedKeys();
    const helped = store.helpedKeys();
    const all = pack.units.flatMap((u) => u.lessons);
    const done = all.filter((l) => passed.has(l.key)).length;
    const target = all.find((l) => !passed.has(l.key));
    const remove = pack.builtin ? "" : `<button class="small remove-pack" title="Remove this lesson pack">🗑 Remove pack</button>`;
    $(".pack-view", view).innerHTML = `
      <p class="muted pack-description">${escapeHtml(pack.description || "")}</p>
      <div class="carry-card">
        <div class="carry-text">
          <h2>${target ? `${done === 0 ? "Start here" : "Carry on"}: ${escapeHtml(target.title)}`
            : `✓ All done in ${escapeHtml(pack.name)}!`}</h2>
          <div class="progress-label">${done} of ${all.length} lessons completed</div>
          <div class="progress-bar"><div style="width:${all.length ? (100 * done) / all.length : 0}%"></div></div>
        </div>
        ${target ? `<button class="check-btn big" id="continue">${done === 0 ? "Start" : "Continue"} →</button>` : ""}
        ${remove}
      </div>
      <p class="muted small">Tap a lesson to open it. You can do the lessons in any order.</p>`;
    const wide = window.matchMedia("(min-width: 900px)").matches;
    let units = "";
    for (const unit of pack.units) {
      const count = unit.lessons.filter((l) => passed.has(l.key)).length;
      const unitDone = count === unit.lessons.length;
      // Phones list unfinished units; wide screens show closed cards until you pick one.
      const openUnit = pack.units.length === 1 || (!wide && !unitDone);
      const rows = unit.lessons.map((l) => {
        const status = helped.has(l.key) ? ["✓ Done (with help)", "helped"] : passed.has(l.key) ? ["✓ Done", "done"]
          : ["Ready", "ready"];
        const icon = KIND_ICONS[l.kind] ? ` <span title="${escapeHtml(l.kind_label)}">${KIND_ICONS[l.kind]}</span>` : "";
        return `<li><button class="lesson-row ${status[1]}" data-key="${escapeHtml(l.key)}">
            <span class="lesson-title">${escapeHtml(l.title)}${icon}</span><span class="lesson-status">${status[0]}</span></button></li>`;
      }).join("");
      units += `<details class="unit" ${openUnit ? "open" : ""}>
          <summary><span>${escapeHtml(unit.name)}</span><span class="unit-status">${count} of ${unit.lessons.length} done</span>
            <span class="progress-bar"><span style="width:${(100 * count) / unit.lessons.length}%"></span></span></summary>
          <ul class="lesson-list">${rows}</ul></details>`;
    }
    $(".pack-lessons", view).innerHTML = units;
    $("#continue")?.addEventListener("click", () => go(`/lesson/${target.key}`));
    $(".remove-pack", view)?.addEventListener("click", () => removePack(pack.id));
    view.querySelectorAll(".lesson-row").forEach((b) => { b.onclick = () => go(`/lesson/${b.dataset.key}`); });
  }
}

// ----- importing and removing lesson packs (like the desktop app's Import lessons…) ----------

const MAX_PROBLEMS_SHOWN = 8;

async function importLessons(file) {
  if (!/\.(pypack|toml)$/i.test(file.name)) {
    openModal("Can't import", `<p>${escapeHtml(file.name)}: choose a .pypack lesson pack or a .toml lesson file.</p>`);
    return;
  }
  let preview;
  try {
    preview = await python.previewImport(file.name, await file.arrayBuffer());
  } catch (err) {
    openModal("Can't import", `<p>${escapeHtml(file.name)} can't be imported.</p><pre class="warning">${escapeHtml(err.message)}</pre>`);
    return;
  }
  if (!preview.ok) {
    const shown = preview.problems.slice(0, MAX_PROBLEMS_SHOWN);
    const more = preview.problems.length - shown.length;
    openModal("Can't import", `<p>${escapeHtml(file.name)} can't be imported.</p>
      <ul>${shown.map((p) => `<li>${escapeHtml(p)}</li>`).join("")}</ul>
      ${more > 0 ? `<p class="muted">…and ${more} more.</p>` : ""}`);
    return;
  }
  let body;
  if (preview.kind === "pack") {
    body = `<p>Import <b>“${escapeHtml(preview.name)}”</b> by ${escapeHtml(preview.author)} (version ${escapeHtml(preview.version)})?</p>
      <p>${preview.lessons} lesson(s) in ${preview.units} unit(s).</p>
      ${preview.description ? `<p class="muted">${escapeHtml(preview.description)}</p>` : ""}
      ${preview.installed_version ? `<p>This replaces the installed version ${escapeHtml(preview.installed_version)}. Your progress is kept.</p>` : ""}`;
  } else {
    body = `<p>Import the lesson <b>“${escapeHtml(preview.lesson_title)}”</b> into “My lessons”?</p>
      ${preview.installed_version ? "<p>This replaces a lesson with the same id.</p>" : ""}`;
  }
  body += `<p class="muted small">Lessons include test code that runs when you check an answer.
    Only import lessons from people you trust. Imported lessons are saved in this browser only.</p>`;
  const label = preview.kind === "pack" ? preview.name : preview.lesson_title;
  openModal("Import lessons", body, [
    { label: "Cancel" },
    { label: "Import", primary: true, action: () => { finishImport(label, preview); } },
  ]);
}

async function finishImport(label, preview) {
  try {
    const data = await python.call("install_pending");
    if (data.ok === false) throw new Error(data.problems.join("\n"));
    setCourse(data);
    // Open the new pack's tab (a single lesson goes to "My lessons").
    const added = preview.kind === "pack" ? course.packs.find((p) => !p.builtin && p.name === preview.name)
      : course.packs.find((p) => p.id === "my-lessons");
    if (added) setHomeTab(added.id);
    if (location.hash && location.hash !== "#/") go("/"); else route();
    toast(`Imported “${label}”.`);
  } catch (err) {
    openModal("Import lessons", `<p>Could not install the lessons:</p><pre class="warning">${escapeHtml(err.message)}</pre>`);
  }
}

async function removePack(packId) {
  const pack = course.packs.find((p) => p.id === packId);
  if (!pack || pack.builtin) return;
  if (!confirm(`Remove “${pack.name}”?\n\nIf you import it again later, your progress will still be there.`)) return;
  try {
    setCourse(await python.call("remove", packId));
    route();
  } catch (err) {
    alert(`Could not remove the pack:\n${err.message}`);
  }
}

function toast(text) {
  const t = el(`<div class="toast" role="status">${escapeHtml(text)}</div>`);
  document.body.append(t);
  setTimeout(() => t.remove(), 4000);
}

// ----- lesson screen ----------------------------------------------------------------------------

const TOOLBAR = `
  <div class="toolbar" role="toolbar">
    <button data-act="run" title="Run the code (F5)"><span class="ic">▶</span><span class="lbl">Run</span></button>
    <button data-act="stop" title="Stop the program" hidden><span class="ic">■</span><span class="lbl">Stop</span></button>
    <button data-act="check" class="primary" title="Check your answer (Ctrl+Enter)"><span class="ic">✓</span><span class="lbl">Check</span></button>
    <button data-act="step" title="Run the code one line at a time and watch the variables (F10)"><span class="ic">👣</span><span class="lbl">Step</span></button>
    <button data-act="hint"><span class="ic">💡</span><span class="lbl">Hint</span></button>
    <button data-act="solution"><span class="ic">🆘</span><span class="lbl">Solution</span></button>
    <button data-act="reset"><span class="ic">↺</span><span class="lbl">Reset</span></button>
    <button data-act="version" title="Same skill, new values"><span class="ic">🔀</span><span class="lbl">New version</span></button>
    <span class="spacer"></span>
    <button data-act="reference" title="Reference (cheat sheet)"><span class="ic">📖</span><span class="lbl">Reference</span></button>
    <button data-act="next" title="Go to the next lesson"><span class="lbl">Next</span><span class="ic">→</span></button>
  </div>`;

class LessonScreen {
  constructor(key) {
    const info = lessons.get(key);
    this.key = key;
    this.base = info.lesson;
    this.info = info;
    const saved = store.get(key);
    this.variant = saved.variant % this.base.variants.length;
    this.passed = saved.passed;
    this.solvedNow = false;
    this.predictTried = false;
    this.usedSolutionNow = false;
    this.failedAttempts = saved.passed ? 0 : saved.attempts;
    this.hintsShown = Math.min(saved.hints, this.v.hints.length);
    this.busy = null;                // "run" | "check"
    store.setLast(key);

    titleEl.textContent = `${info.unit.name} ${info.unit.lessons.indexOf(info.lesson) + 1} / ${info.unit.lessons.length}`;
    document.title = `${this.base.title} · Python Tutor`;
    const kind = this.base.kind;
    const middle = { quiz: "Quiz", order: "Lines", predict: "Program" }[kind] || "Code";
    view.innerHTML = `
      <section class="lesson-screen" data-tab="lesson" data-kind="${kind}">
        ${TOOLBAR}
        <nav class="tabs" role="tablist">
          <button role="tab" data-tab="lesson">Lesson</button>
          <button role="tab" data-tab="code">${middle}</button>
          <button role="tab" data-tab="output">Output</button>
        </nav>
        <nav class="lesson-nav" aria-label="Lessons in this unit"></nav>
        <div class="panes">
          <article class="pane lesson-pane markdown"></article>
          <div class="pane code-pane">
            <div class="editor-host"></div>
            <div class="predict-box" hidden>
              <label for="prediction"><b>What will this program print?</b> Type it exactly, one line per line. Then tap ✓ Check.</label>
              <textarea id="prediction" spellcheck="false" autocapitalize="off" autocorrect="off" placeholder="Type the output here…"></textarea>
            </div>
            <div class="order-panel" hidden></div>
            <div class="quiz-panel markdown" hidden></div>
          </div>
          <div class="pane output-pane"></div>
        </div>
      </section>`;
    this.root = $(".lesson-screen");
    this.lessonPane = $(".lesson-pane", this.root);
    this.output = new Output($(".output-pane", this.root));
    this.editor = new CodeEditor($(".editor-host", this.root), {
      onChange: () => this._changed(), canSuggest: () => store.settings.suggestions, liveCheck, describe });
    this.editor.setFontSize(store.settings.codeSize);
    setupKeybar(this.editor);
    this.prediction = $("#prediction");
    this.prediction.oninput = () => this._changed();
    this.orderPanel = $(".order-panel", this.root);
    this.quizPanel = $(".quiz-panel", this.root);

    this.root.querySelectorAll(".tabs button").forEach((b) => { b.onclick = () => this.showTab(b.dataset.tab); });
    this.root.querySelectorAll(".toolbar button").forEach((b) => { b.onclick = () => this.act(b.dataset.act); });
    this._keys = (e) => {
      if (e.key === "F5") { e.preventDefault(); this.act("run"); }
      else if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); this.act("check"); }
      else if (e.key === "F10") { e.preventDefault(); this.act("step"); }
    };
    document.addEventListener("keydown", this._keys);

    this._setupExercise(saved.code);
    this.render();
    this.updateActions();
    this.showTab("lesson");
    $('.lesson-nav [aria-current="page"]', this.root)?.scrollIntoView({ block: "nearest" });
  }

  // The unit's lessons down the left side (wide screens only).
  renderNav() {
    const passed = store.passedKeys();
    const { unit } = this.info;
    const nav = $(".lesson-nav", this.root);
    nav.innerHTML = `<h2>${escapeHtml(unit.name)}</h2><ol>${unit.lessons.map((l, i) =>
      `<li><a href="#/lesson/${escapeHtml(l.key)}" ${l.key === this.key ? 'aria-current="page"' : ""}>
        <span class="mark">${passed.has(l.key) ? "✓" : i + 1}</span><span>${escapeHtml(l.title)}</span></a></li>`).join("")}</ol>`;
  }

  get v() { return this.base.variants[this.variant]; }
  get kind() { return this.base.kind; }

  setCodeSize(px) { this.editor.setFontSize(px); }

  showTab(tab) {
    this.root.dataset.tab = tab;
    this.root.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", b.dataset.tab === tab));
  }

  leave() {
    if (this.busy) python.stop();
    this._saveAnswer();
    document.removeEventListener("keydown", this._keys);
    $("#keybar").hidden = true;
    document.body.classList.remove("keybar-open");
  }

  // ----- the exercise ------------------------------------------------------------

  _blankAnswer() {
    return ["code", "fix"].includes(this.kind) ? this.v.starter_code : "";
  }

  _setupExercise(answer) {
    const kind = this.kind;
    const editorHost = $(".editor-host", this.root);
    editorHost.hidden = !["code", "fix", "predict"].includes(kind);
    this.editor.setReadOnly(kind === "predict");
    $(".predict-box", this.root).hidden = kind !== "predict";
    this.orderPanel.hidden = kind !== "order";
    this.quizPanel.hidden = kind !== "quiz";
    $('[data-act="reset"] .lbl', this.root).textContent = RESET_LABELS[kind];

    if (kind === "code" || kind === "fix") {
      this.editor.value = answer ?? this.v.starter_code;
    } else if (kind === "predict") {
      this.editor.value = this.v.starter_code;
      this.prediction.value = answer || "";
      this.predictTried = Boolean(answer) && this.passed;
    } else if (kind === "order") {
      const lines = this.v.order_lines;
      const saved = answer ? answer.split("\n") : [];
      const same = saved.length === lines.length && [...saved].sort().join("\n") === [...lines].sort().join("\n");
      this.orderLines = same ? saved : shuffleLines(lines);
      this.orderSelected = -1;
      this._renderOrder();
    } else if (kind === "quiz") {
      let picks = [];
      try { picks = answer ? JSON.parse(answer) : []; } catch { picks = []; }
      this._renderQuiz(Array.isArray(picks) ? picks : []);
    }
    this.dirty = false;
  }

  answer() {
    if (this.kind === "predict") return this.prediction.value;
    if (this.kind === "order") return this.orderLines.join("\n");
    if (this.kind === "quiz") return JSON.stringify(this.quizPicks());
    return this.editor.value;
  }

  code() {
    return this.kind === "order" ? this.orderLines.join("\n") + "\n" : this.editor.value;
  }

  _changed() {
    this.dirty = true;
    clearTimeout(this._saveTimer);
    this._saveTimer = setTimeout(() => this._saveAnswer(), 800);     // auto-save while typing
  }

  _saveAnswer() {
    clearTimeout(this._saveTimer);
    if (this.dirty) store.saveCode(this.key, this.answer());
    this.dirty = false;
  }

  _renderOrder(errorRow = -1) {
    const lines = highlightLines(this.orderLines.join("\n"));
    this.orderPanel.innerHTML = `
      <p class="muted">Put the lines in the right order: tap a line, then move it with ↑ and ↓. Then tap ✓ Check.</p>
      <ol class="order-list">${this.orderLines.map((_, i) => `
        <li class="order-row ${i === this.orderSelected ? "selected" : ""} ${i === errorRow ? "error" : ""}" data-i="${i}">
          <code class="order-code">${lines[i] || "&nbsp;"}</code>
          <span class="order-moves">
            <button class="icon-btn" data-move="-1" aria-label="Move up" ${i === 0 ? "disabled" : ""}>↑</button>
            <button class="icon-btn" data-move="1" aria-label="Move down" ${i === this.orderLines.length - 1 ? "disabled" : ""}>↓</button>
          </span>
        </li>`).join("")}</ol>`;
    this.orderPanel.querySelectorAll(".order-row").forEach((row) => {
      row.onclick = (e) => {
        if (this.busy) return;
        const i = Number(row.dataset.i);
        const move = e.target.closest("[data-move]");
        if (move) {
          const j = i + Number(move.dataset.move);
          [this.orderLines[i], this.orderLines[j]] = [this.orderLines[j], this.orderLines[i]];
          this.orderSelected = j;
          this._changed();
        } else {
          this.orderSelected = i === this.orderSelected ? -1 : i;
        }
        this._renderOrder();
      };
    });
  }

  _renderQuiz(picks = []) {
    const qs = this.v.questions;
    this.quizPanel.innerHTML = qs.map((q, n) => `
      <fieldset class="question" data-q="${n}">
        <legend>Question ${n + 1}</legend>
        <div class="question-text">${renderMarkdown(q.question)}</div>
        ${q.choices.map((c, i) => `
          <label class="choice"><input type="radio" name="q${n}" value="${i}" ${picks[n] === i ? "checked" : ""}>
            <span>${renderMarkdown(c).replace(/^<p>|<\/p>$/g, "")}</span></label>`).join("")}
        <div class="feedback" hidden></div>
      </fieldset>`).join("");
    this.quizPanel.querySelectorAll("input").forEach((i) => { i.onchange = () => this._changed(); });
  }

  quizPicks() {
    return this.v.questions.map((_, n) => {
      const picked = this.quizPanel.querySelector(`input[name="q${n}"]:checked`);
      return picked ? Number(picked.value) : null;
    });
  }

  // ----- lesson text -------------------------------------------------------------------

  render() {
    const v = this.v;
    const parts = [`# ${this.base.title}`];
    const badges = [];
    if (this.kind !== "code") badges.push(`**${this.base.kind_label}**`);
    if (this.base.variants.length > 1) badges.push(`*Version ${this.variant + 1} of ${this.base.variants.length}*`);
    if (badges.length) parts.push(badges.join("  ·  "));
    if (this.passed) {
      const helped = store.helpedKeys().has(this.key);
      parts.push("✅ **Completed**" + (helped ? " *(with help)*" : ""));
    }
    if (v.explanation.trim()) parts.push(v.explanation.trim());
    const task = v.task.trim();
    let html = renderMarkdown(parts.splice(0).join("\n\n"));
    if (task || this.kind !== "quiz") {
      html += `<div class="task-box">${renderMarkdown(`## Your task\n\n${task || DEFAULT_TASKS[this.kind] || ""}`)}</div>`;
    }
    for (let i = 0; i < this.hintsShown; i++) parts.push(`**Hint ${i + 1}:** ${v.hints[i]}`);
    this.lessonPane.innerHTML = html + renderMarkdown(parts.join("\n\n"));
  }

  updateActions() {
    const kind = this.kind;
    const busy = Boolean(this.busy);
    const btn = (act) => $(`[data-act="${act}"]`, this.root);
    const canRun = kind !== "predict" || this.predictTried;
    btn("run").hidden = kind === "quiz" || this.busy === "run";
    btn("run").disabled = busy || !canRun;
    btn("run").title = canRun ? "Run the code (F5)" : "Make your prediction first, then you can run it";
    btn("stop").hidden = this.busy !== "run";
    btn("step").hidden = kind === "quiz";
    btn("step").disabled = busy || !canRun;
    btn("check").disabled = busy;
    btn("reset").disabled = busy;
    btn("version").hidden = this.base.variants.length < 2;
    btn("version").disabled = busy;
    const hints = this.v.hints;
    btn("hint").hidden = !hints.length;
    btn("hint").disabled = this.hintsShown >= hints.length;
    const left = hints.length - this.hintsShown;
    btn("hint").title = left ? `Show the next hint (${left} left)` : "No more hints for this lesson";
    btn("solution").hidden = !this._hasSolution();
    btn("solution").disabled = busy || !this._solutionUnlocked();
    btn("solution").title = this._solutionUnlocked() ? "See a solution, with every line explained"
      : `Available once you've used all the hints and tried ${SOLUTION_AFTER} times. Keep going: you can do it!`;
    btn("next").disabled = !(this.passed && nextLesson(this.key)) || busy;
    this.prediction.readOnly = busy;
    this.renderNav();
    this.root.classList.toggle("busy", busy);
    if (this._wasBusy && !busy) this.editor.runLiveCheck();   // skipped while Python was busy
    this._wasBusy = busy;
  }

  _hasSolution() {
    return ["predict", "quiz"].includes(this.kind) || Boolean(this.v.solution);
  }

  _solutionUnlocked() {
    if (!this._hasSolution()) return false;
    if (this.solvedNow || this.passed) return true;
    return this.hintsShown >= this.v.hints.length && this.failedAttempts >= SOLUTION_AFTER;
  }

  // ----- actions ---------------------------------------------------------------------

  act(action) {
    const handler = {
      run: () => this.run(), stop: () => python.stop(), check: () => this.check(), hint: () => this.hint(),
      step: () => { if (this.kind !== "quiz") stepThrough(this.code(), this.v.inputs); },
      solution: () => this.solution(), reset: () => this.reset(), version: () => this.newVersion(),
      reference: () => go("/reference"),
      next: () => { const n = nextLesson(this.key); if (n && this.passed) go(`/lesson/${n.key}`); },
    }[action];
    const button = $(`[data-act="${action}"]`, this.root);
    if (handler && !(button && (button.disabled || button.hidden))) handler();
  }

  async run() {
    if (this.busy || this.kind === "quiz") return;
    this.busy = "run";
    this.updateActions();
    this.showTab("output");
    this.editor.clearErrorLine();
    await runCode(this.code(), this.output, {
      inputs: this.v.inputs,
      onLine: (line) => { if (this.kind !== "order") this.editor.markErrorLine(line); },
    });
    this.busy = null;
    this.updateActions();
  }

  async check() {
    if (this.busy) return;
    const kind = this.kind;
    if (kind === "predict") return this._checkPrediction();
    if (kind === "quiz") return this._checkQuiz();
    store.saveCode(this.key, this.answer());
    this.dirty = false;
    this.busy = "check";
    this.updateActions();
    this.showTab("output");
    this.output.clear();
    this.editor.clearErrorLine();
    this.output.write("Checking your code…\n", "info");
    let result = await python.call("check", this.key, this.variant, this.code());
    if (result.interrupted === "timeout") {
      result = { passed: false, summary: "Your code took too long to finish.", details: ["Is there a loop that never ends?"] };
    } else if (result.interrupted) {
      result = { passed: false, summary: "Checking was stopped.", details: [] };
    }
    this.busy = null;
    if (screen === this) this.showResult(result);
  }

  async _checkPrediction() {
    const guess = this.prediction.value;
    this.showTab("output");
    if (!guess.trim()) {
      this.output.clear();
      this.output.write("Type what you think the program will print first.\n", "info");
      return;
    }
    const { ok, line } = await python.call("check_guess", this.key, this.variant, guess);
    const wasTried = this.predictTried;
    this.predictTried = true;
    this.showResult(ok ? { passed: true, summary: "Right! That's exactly what it prints.", details: [] } : {
      passed: false, summary: "Not quite.",
      details: [`Line ${line} of your answer is different from what the program prints.`,
        wasTried ? "Compare your answer with the output from ▶ Run." : "Tap ▶ Run to see what really happens, then work out why."],
    });
  }

  _checkQuiz() {
    const picks = this.quizPicks();
    const qs = this.v.questions;
    const results = qs.map((q, i) => picks[i] === q.answer);
    this.quizPanel.querySelectorAll(".question").forEach((field, i) => {
      const fb = $(".feedback", field);
      fb.hidden = false;
      if (picks[i] === null) fb.innerHTML = `<span class="bad">Choose an answer.</span>`;
      else if (results[i]) fb.innerHTML = `<span class="good">✓ Right!</span>` + (qs[i].explain ? renderMarkdown(qs[i].explain) : "");
      else fb.innerHTML = `<span class="bad">✗ Not quite, try another answer.</span>`;
    });
    const right = results.filter(Boolean).length, total = results.length;
    if (right === total) {
      this.showResult({ passed: true, summary: total > 1 ? `All ${total} right!` : "Right!", details: [] }, false);
    } else {
      const unanswered = picks.filter((p) => p === null).length;
      this.showResult({ passed: false, summary: `${right} of ${total} right. Look again at the ones marked ✗.`,
        details: unanswered ? [`${unanswered} question(s) not answered yet.`] : [] }, false);
    }
  }

  // Common to every exercise kind: record, report, celebrate.
  showResult(result, switchTab = true) {
    const firstPass = result.passed && !this.passed;
    const firstSolveToday = result.passed && store.solvedToday() === 0;
    store.recordCheck(this.key, result.passed, this.answer());
    this.dirty = false;
    const out = this.output;
    if (switchTab) this.showTab("output");
    out.clear();
    out.write((result.passed ? "✓ " : "✗ ") + result.summary + "\n", result.passed ? "success" : "fail");
    for (const d of result.details || []) out.write("\n" + d + "\n", "output");
    for (const [text, kind] of result.comparison_parts || []) out.write(text, kind);
    // Python's own error message, how to read it, then what it means in simple English.
    for (const [text, kind] of result.error_parts || []) out.write(text, kind);
    if (result.error_line) {
      if (this.kind === "order") this._renderOrder(result.error_line - 1);
      else this.editor.markErrorLine(result.error_line);
    }
    if (result.passed) {
      if (firstSolveToday && store.streak() >= 2) {
        out.write(`\n🔥 ${store.streak()}-day streak! Keep it going tomorrow.\n`, "success");
      }
      this._solved(firstPass);
    } else {
      const wasUnlocked = this._solutionUnlocked();
      this.failedAttempts++;
      if (this.hintsShown < this.v.hints.length) out.write("\nStuck? Tap 💡 Hint.\n", "info");
      if (this._solutionUnlocked() && !wasUnlocked) {
        out.write("\nIf you're really stuck, you can now look at a solution: tap 🆘 Solution.\n", "info");
      }
    }
    out.pre.scrollTop = 0;            // the result starts at the top
    this.updateActions();
  }

  _solved(firstPass) {
    this.passed = true;
    this.solvedNow = true;
    const out = this.output;
    const next = nextLesson(this.key);
    if (firstPass && store.helpedKeys().has(this.key)) out.write("\nDone, with help. Try it again on your own later!\n", "info");
    if (!next) out.write("\n🎉 You finished every lesson in this pack!\n", "success");
    else if (firstPass) {
      const end = /[.?!]$/.test(next.title) ? "" : ".";
      out.write(`\nNext lesson: ${next.title}${end} Tap Next → to continue.\n`, "info");
    }
    if (this.base.variants.length > 1) out.write("\nWant more practice? Tap 🔀 New version.\n", "info");
    if (firstPass) {
      this.render();
      const passed = store.passedKeys();
      const packLessons = this.info.seq;
      if (packLessons.every((l) => passed.has(l.key))) {
        celebrate(`🏆 You finished ${this.info.pack.name}!`,
          `All ${packLessons.length} lessons done. That's a real achievement.`);
      } else if (this.info.unit.lessons.every((l) => passed.has(l.key))) {
        celebrate(`🎉 Unit complete: ${this.info.unit.name}`,
          `You finished all ${this.info.unit.lessons.length} lessons in this unit. Great work!`);
      }
    }
  }

  hint() {
    if (this.hintsShown >= this.v.hints.length) return;
    this.hintsShown++;
    store.setHints(this.key, this.hintsShown);
    this.render();
    this.showTab("lesson");
    const last = this.lessonPane.lastElementChild;
    last?.scrollIntoView({ behavior: "smooth", block: "nearest" });
    last?.classList.add("flash");
    this.updateActions();
  }

  async solution() {
    if (!this._solutionUnlocked()) return;
    const solved = this.solvedNow || this.passed;
    const v = this.v;
    let body;
    if (this.kind === "quiz") {
      body = v.questions.map((q, n) => `<p><b>Question ${n + 1}.</b></p>${renderMarkdown(q.question)}
        <p>✓ <b>${escapeHtml(q.choices[q.answer])}</b></p>${q.explain ? `<div class="muted">${renderMarkdown(q.explain)}</div>` : ""}`).join("<hr>");
    } else {
      const rows = await python.call("solution_lines", this.key, this.variant);
      const coloured = highlightLines(rows.map((r) => r[0]).join("\n"));
      const table = `<div class="table-wrap"><table class="solution-table">${rows.map((r, i) =>
        `<tr><td class="sol-code"><code>${coloured[i] || "&nbsp;"}</code></td><td class="sol-note">${escapeHtml(r[1])}</td></tr>`).join("")}</table></div>`;
      body = this.kind === "predict"
        ? `<p><b>The program prints:</b></p><pre class="output-block"><code>${escapeHtml(v.expected)}</code></pre>
           <p><b>Why: what each line does</b></p>${table}`
        : `<p><b>A solution, line by line:</b></p>${table}`;
    }
    const intro = `<p>Read it slowly and make sure you understand <b>why</b> each line is there.</p>`;
    if (!solved) {
      this.usedSolutionNow = true;
      store.markHelped(this.key);
    }
    openModal(`Solution: ${this.base.title}`, intro + body, [
      { label: "Close" },
      { label: APPLY_LABELS[this.kind], primary: true, action: () => this._applySolution() },
    ]);
    this.updateActions();
  }

  _applySolution() {
    const v = this.v;
    if (this.kind === "code" || this.kind === "fix") {
      this.editor.replaceAll(v.solution.replace(/^\n+|\n+$/g, "") + "\n");
      this.output.clear();
      this.output.write("The solution is in the editor (Ctrl+Z brings your own code back).\nTap ▶ Run to watch it work.\n", "info");
      this.showTab("code");
    } else if (this.kind === "order") {
      this.orderLines = [...v.order_lines];
      this._renderOrder();
      this.showTab("code");
    } else if (this.kind === "predict") {
      this.prediction.value = v.expected;
      this.predictTried = true;
      this.showTab("code");
    } else if (this.kind === "quiz") {
      this._renderQuiz(v.questions.map((q) => q.answer));
      this.showTab("code");
    }
    this._changed();
    this.updateActions();
  }

  reset() {
    const v = this.v;
    this.output.clear();
    if (this.kind === "code" || this.kind === "fix") {
      this.editor.replaceAll(v.starter_code);
      this.output.write("Code reset to the start. Changed your mind? Press Ctrl+Z (or undo) to get your code back.\n", "info");
    } else if (this.kind === "predict") {
      this.prediction.value = "";
    } else if (this.kind === "order") {
      this.orderLines = shuffleLines(v.order_lines);
      this.orderSelected = -1;
      this._renderOrder();
    } else if (this.kind === "quiz") {
      this._renderQuiz([]);
    }
    this._changed();
  }

  newVersion() {
    if (this.base.variants.length < 2) return;
    this.variant = (this.variant + 1) % this.base.variants.length;
    store.setVariant(this.key, this.variant, this._blankAnswer());
    if (this.kind === "code" || this.kind === "fix") this.editor.replaceAll(this.v.starter_code);
    else this._setupExercise(null);
    this.predictTried = false;
    this.solvedNow = false;
    this.hintsShown = Math.min(this.hintsShown, this.v.hints.length);
    this.output.clear();
    this.output.write(`Version ${this.variant + 1} of ${this.base.variants.length}: same skill, new values.\n`, "info");
    this.render();
    this.showTab("lesson");
    this.updateActions();
  }
}

// Shuffle so the lines are never already in the right order.
function shuffleLines(lines) {
  if (new Set(lines).size < 2) return [...lines];
  for (let n = 0; n < 50; n++) {
    const mixed = [...lines];
    for (let i = mixed.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [mixed[i], mixed[j]] = [mixed[j], mixed[i]];
    }
    if (mixed.join("\n") !== lines.join("\n")) return mixed;
  }
  return [...lines.slice(1), lines[0]];
}

// ----- playground ---------------------------------------------------------------------------------

class PlaygroundScreen {
  constructor() {
    titleEl.textContent = "Playground";
    document.title = "Playground · Python Tutor";
    view.innerHTML = `
      <section class="lesson-screen playground" data-tab="code">
        <div class="toolbar" role="toolbar">
          <button data-act="files" title="Show or hide the project's files (Ctrl+B)"><span class="ic">📁</span><span class="lbl">Project</span></button>
          <button data-act="run" title="Run the code (F5)"><span class="ic">▶</span><span class="lbl">Run</span></button>
          <button data-act="stop" hidden><span class="ic">■</span><span class="lbl">Stop</span></button>
          <button data-act="step" title="Run the code one line at a time and watch the variables (F10)"><span class="ic">👣</span><span class="lbl">Step</span></button>
          <button data-act="clear"><span class="ic">🧹</span><span class="lbl">Clear output</span></button>
          <button data-act="open" title="Add files to the project (Ctrl+O)"><span class="ic">📂</span><span class="lbl">Open</span></button>
          <button data-act="save" title="Download this file (Ctrl+S)"><span class="ic">💾</span><span class="lbl">Save</span></button>
          <input type="file" class="open-file" accept=".py,.txt,.csv,.json,.md,text/*" multiple hidden>
          <span class="spacer"></span>
          <button data-act="reference"><span class="ic">📖</span><span class="lbl">Reference</span></button>
        </div>
        <nav class="tabs" role="tablist">
          <button role="tab" data-tab="files">Files</button>
          <button role="tab" data-tab="code">Code</button>
          <button role="tab" data-tab="output">Output</button>
        </nav>
        <div class="panes">
          <div class="pane files-pane">
            <div class="files-head">
              <button data-new="file">+ File</button>
              <button data-new="folder">+ Folder</button>
            </div>
            <ul class="file-list"></ul>
          </div>
          <div class="pane code-pane"><div class="file-tabs" role="tablist"></div><div class="editors"></div></div>
          <div class="pane output-pane"></div>
        </div>
      </section>`;
    this.root = $(".playground");
    this.output = new Output($(".output-pane", this.root));
    this.project = new Project(() => toast("This browser's storage is full: download your work with 💾 Save."));
    this.editors = new Map();                 // path -> {host, editor}, made when first shown
    this.output.write("Write any Python code, then tap ▶ Run.\n", "info");
    this.root.querySelectorAll(".tabs button").forEach((b) => { b.onclick = () => this.showTab(b.dataset.tab); });
    this.root.querySelector(".toolbar").onclick = (e) => {
      const act = e.target.closest("button")?.dataset.act;
      if (act === "run") this.run();
      else if (act === "stop") python.stop();
      else if (act === "step") this.step();
      else if (act === "clear") this.output.clear();
      else if (act === "reference") go("/reference");
      else if (act === "files") this.toggleFiles();
      else if (act === "open") $(".open-file", this.root).click();
      else if (act === "save") this.save();
    };
    $(".files-head", this.root).onclick = (e) => {
      const kind = e.target.closest("button")?.dataset.new;
      if (kind) this.create(kind === "folder");
    };
    $(".file-list", this.root).onclick = (e) => {
      const row = e.target.closest("li");
      if (!row) return;
      const act = e.target.closest("button")?.dataset.row;
      if (act === "rename") this.rename(row.dataset.path);
      else if (act === "delete") this.remove(row.dataset.path);
      else if (!row.classList.contains("folder")) this.show(row.dataset.path);
    };
    $(".file-tabs", this.root).onclick = (e) => {
      const tab = e.target.closest("[data-path]");
      if (!tab) return;
      if (e.target.closest(".close")) { this.project.close(tab.dataset.path); this.refresh(); }
      else this.show(tab.dataset.path);
    };
    $(".open-file", this.root).onchange = async (e) => {
      const files = [...e.target.files];
      e.target.value = "";
      for (const file of files) await this.add(file);
    };
    this._keys = (e) => {
      const ctrl = e.ctrlKey || e.metaKey;
      if (e.key === "F5") { e.preventDefault(); this.run(); }
      else if (e.key === "F10") { e.preventDefault(); this.step(); }
      else if (ctrl && e.key === "s") { e.preventDefault(); this.save(); }
      else if (ctrl && e.key === "o") { e.preventDefault(); $(".open-file", this.root).click(); }
      else if (ctrl && e.key === "b") { e.preventDefault(); this.toggleFiles(); }
    };
    document.addEventListener("keydown", this._keys);
    this.refresh();
    this.showTab("code");
  }

  get editor() { return this.editors.get(this.project.active).editor; }

  setCodeSize(px) { for (const { editor } of this.editors.values()) editor.setFontSize(px); }

  showTab(tab) {
    this.root.dataset.tab = tab;
    this.root.querySelectorAll(".tabs button").forEach((b) => b.setAttribute("aria-selected", b.dataset.tab === tab));
  }

  toggleFiles() {
    if (window.matchMedia("(max-width: 820px)").matches) {
      this.showTab(this.root.dataset.tab === "files" ? "code" : "files");
    } else this.root.classList.toggle("no-files");
  }

  _makeEditor(path) {
    const host = document.createElement("div");
    host.className = "editor-host";
    $(".editors", this.root).append(host);
    const python_ = isPython(path);
    const entry = { host, path };
    entry.editor = new CodeEditor(host, {
      canSuggest: () => python_ && store.settings.suggestions,
      onChange: (text) => this.project.set(entry.path, text),
      liveCheck: python_ ? liveCheck : null,
      describe: python_ ? describe : null,
    });
    entry.editor.setFontSize(store.settings.codeSize);
    entry.editor.value = this.project.files[path];
    setupKeybar(entry.editor);
    this.editors.set(path, entry);
  }

  // Redraw the tabs and the file list, and show the active file's editor.
  refresh() {
    const { project } = this;
    for (const [path, { host }] of this.editors) {
      if (!project.open.includes(path)) { host.remove(); this.editors.delete(path); }
    }
    if (!this.editors.has(project.active)) this._makeEditor(project.active);
    for (const [path, { host }] of this.editors) host.hidden = path !== project.active;
    $(".file-tabs", this.root).innerHTML = project.open.map((p) =>
      `<span class="file-tab" role="tab" data-path="${escapeHtml(p)}" aria-selected="${p === project.active}" title="${escapeHtml(p)}">
        <button class="name">${escapeHtml(p.split("/").pop())}</button>
        <button class="close" aria-label="Close ${escapeHtml(p)}">×</button></span>`).join("");
    $(".file-list", this.root).innerHTML = project.tree().map((r) =>
      `<li data-path="${escapeHtml(r.path)}" class="${r.folder ? "folder" : ""}${r.path === project.active ? " active" : ""}" style="--depth:${r.depth}">
        <button class="name">${r.folder ? "📁" : "📄"} ${escapeHtml(r.name)}</button>
        <button data-row="rename" title="Rename or move" aria-label="Rename ${escapeHtml(r.path)}">✏️</button>
        <button data-row="delete" title="Delete" aria-label="Delete ${escapeHtml(r.path)}">🗑</button></li>`).join("");
  }

  show(path) {
    this.project.show(path);
    this.refresh();
    this.showTab("code");
  }

  _askPath(question, suggestion, current = null) {
    const answer = prompt(question, suggestion);
    if (answer === null) return null;
    const path = cleanPath(answer);
    if (path === current) return null;
    if (!path) toast('A name can\'t contain \\ : * ? " < > |');
    else if (this.project.taken(path)) toast(`${path} already exists.`);
    else return path;
    return null;
  }

  create(folder) {
    const path = this._askPath(folder ? "New folder's name:" : "New file's name (folder/name.py puts it in a folder):",
      folder ? "" : "new_file.py");
    if (!path) return;
    if (folder) { this.project.addFolder(path); this.refresh(); }
    else { this.project.set(path, ""); this.show(path); }
  }

  rename(from) {
    const to = this._askPath("New name:", from, from);
    if (!to) return;
    if (to.startsWith(from + "/")) { toast("A folder can't go inside itself."); return; }
    this.project.rename(from, to);
    this._reload();
  }

  remove(path) {
    openModal("Delete", `<p>Delete <b>${escapeHtml(path)}</b>? This can't be undone.</p>`,
      [{ label: "Cancel" }, { label: "Delete", primary: true, action: () => { this.project.remove(path); this._reload(); } }]);
  }

  // Paths changed: start the editors again from the project's files.
  _reload() {
    for (const { host } of this.editors.values()) host.remove();
    this.editors.clear();
    this.refresh();
  }

  // A file from the device, copied into the project.
  async add(file) {
    let text;
    try {
      if (file.size > MAX_FILE_BYTES) throw new Error("too big");
      text = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer()).replace(/\r\n?/g, "\n");
    } catch {
      openModal("Open", `<p>${escapeHtml(file.name)} isn't a text file this editor can open.</p>`);
      return;
    }
    let path = cleanPath(file.name) || "file.py";
    const [, stem, ext] = path.match(/^(.*?)(\.[^.]*)?$/);
    for (let n = 2; this.project.taken(path); n++) path = `${stem}_${n}${ext || ""}`;   // never overwrite
    this.project.set(path, text);
    this.show(path);
    this.editor.runLiveCheck();
    toast(`Added ${path}`);
  }

  save() {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([this.editor.value], { type: "text/plain" }));
    link.download = this.project.active.split("/").pop();
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }

  // What Python needs to run the active file next to the others.
  _projectFiles() {
    return { files: this.project.files, folders: this.project.folders, path: this.project.active };
  }

  // Files the program wrote with open(..., "w").
  _written(files) {
    for (const [path, text] of Object.entries(files)) {
      this.project.set(path, text);
      this.editors.get(path)?.editor.replaceAll(text);
    }
    this.refresh();
  }

  step() {
    if (python.isBusy()) return;
    if (!isPython(this.project.active)) { toast("Open a .py file first."); return; }
    stepThrough(this.editor.value, [], this._projectFiles());
  }

  async run() {
    if (python.isBusy()) return;
    this.showTab("output");
    if (!isPython(this.project.active)) {
      this.output.clear();
      this.output.write(`${this.project.active} isn't a Python file. Open a .py file, then tap ▶ Run.\n`, "info");
      return;
    }
    const [run, stop, step] = ["run", "stop", "step"].map((a) => $(`[data-act="${a}"]`, this.root));
    run.hidden = true;
    stop.hidden = false;
    step.disabled = true;
    const editor = this.editor;
    editor.clearErrorLine();
    await runCode(editor.value, this.output, {
      project: this._projectFiles(),
      onFiles: (files) => this._written(files),
      onLine: (line) => editor.markErrorLine(line),
    });
    run.hidden = false;
    stop.hidden = true;
    step.disabled = false;
    editor.runLiveCheck();
  }

  leave() {
    if (python.isBusy()) python.stop();
    document.removeEventListener("keydown", this._keys);
    $("#keybar").hidden = true;
    document.body.classList.remove("keybar-open");
  }
}

// ----- reference (cheat sheet) -------------------------------------------------------------------------

class ReferenceScreen {
  constructor() {
    titleEl.textContent = "Reference";
    document.title = "Reference · Python Tutor";
    this.showAll = false;
    view.innerHTML = `
      <section class="reference">
        <div class="reference-head">
          <input type="search" class="search" placeholder="Search the reference…" aria-label="Search">
          <label class="show-all"><input type="checkbox"> Show topics I haven't learned yet</label>
          <div class="muted small counter"></div>
        </div>
        <div class="reference-list markdown"></div>
      </section>`;
    this.search = $(".search", view);
    this.search.oninput = () => this.render();
    $(".show-all input", view).onchange = (e) => { this.showAll = e.target.checked; this.render(); };
    this.render();
  }

  render() {
    const passed = store.passedKeys();
    const query = this.search.value.trim().toLowerCase();
    const entries = course.reference;
    const unlocked = (e) => !e.unlocked_by || passed.has(e.unlocked_by);
    const count = entries.filter(unlocked).length;
    let html = "", section = null, shown = 0;
    for (const e of entries) {
      const open = unlocked(e);
      if ((!open && !this.showAll) || (query && !`${e.title}\n${e.text}\n${e.example}`.toLowerCase().includes(query))) continue;
      if (e.section !== section) {
        section = e.section;
        html += `<h2 class="ref-section">${escapeHtml(section)}</h2>`;
      }
      shown++;
      let md = `### ${open ? "" : "🔒 "}${e.title}\n\n`;
      if (!open) {
        const by = lessons.get(e.unlocked_by)?.lesson.title || "a later lesson";
        md += `*You'll learn this in ${by}.*\n\n`;
      }
      md += e.text.trim();
      if (e.example.trim()) md += "\n\n```python\n" + e.example.replace(/^\n+|\n+$/g, "") + "\n```";
      html += `<div class="ref-entry ${open ? "" : "locked"}">${renderMarkdown(md)}</div>`;
    }
    const locked = entries.length - count;
    $(".counter", view).textContent = `${count} of ${entries.length} topics unlocked` +
      (locked ? ` · ${locked} more unlock as you finish lessons` : "") + (shown ? "" : " · nothing matches your search");
    $(".reference-list", view).innerHTML = html;
  }
}

// ----- settings ----------------------------------------------------------------------------------------

function openSettings() {
  const s = store.settings;
  const options = [["system", "Match my device (Dark Modern / Light Modern)"],
    ...Object.entries(THEMES).map(([id, t]) => [id, t.label])];
  const isIos = /iphone|ipad|ipod/i.test(navigator.userAgent);
  const { modal } = openModal("Settings", `
    <label class="field">Theme
      <select class="theme">${options.map(([id, label]) => `<option value="${id}" ${s.theme === id ? "selected" : ""}>${escapeHtml(label)}</option>`).join("")}</select>
    </label>
    <label class="field">Code size <span class="code-size-val">${s.codeSize}px</span>
      <input type="range" class="code-size" min="10" max="28" value="${s.codeSize}"></label>
    <label class="field">Text size <span class="text-size-val">${s.textSize}px</span>
      <input type="range" class="text-size" min="12" max="24" value="${s.textSize}"></label>
    <label class="check"><input type="checkbox" class="suggestions" ${s.suggestions ? "checked" : ""}>
      Suggest words while typing</label>
    <p class="muted small">A list of matching names (your variables and functions, Python's built-in
      functions and keywords) appears as you type. Enter or Tab (or a tap) puts it in. Ctrl+Space opens it any time.</p>
    <label class="check"><input type="checkbox" class="live-checks" ${s.liveChecks ? "checked" : ""}>
      Underline mistakes while typing</label>
    <p class="muted small">After a pause in typing, a mistake Python would stop at gets a wavy red line.
      Point at it (or put the cursor on it) to see what Python says and what it means.</p>
    <label class="check"><input type="checkbox" class="hover-help" ${s.hoverHelp ? "checked" : ""}>
      Explain words when the mouse is over them</label>
    <p class="muted small">Hold the mouse over print, range, while, .append… to see what it does and a small example.</p>
    <h3>Your progress</h3>
    <p class="muted small">Progress is saved on this device only. Download a backup to move it to another device.</p>
    <div class="row-buttons">
      <button class="export">⬇ Download backup</button>
      <button class="import">⬆ Restore backup</button>
      <button class="reset-progress danger">Start over</button>
      <input type="file" class="import-file" accept=".json,application/json" hidden>
    </div>
    <h3>Install</h3>
    <p class="muted small">${isIos ? "On iPhone or iPad: tap the Share button, then <b>Add to Home Screen</b>."
      : "Use your browser's menu and choose <b>Install app</b> or <b>Add to Home screen</b>."}
      After the first visit the app works offline. <span class="offline-status"></span></p>
    <p class="muted small">Live input() in programs: ${python.liveInput ? "✓ on" : "off in this browser (answers are typed in advance)"}.</p>`);
  const set = (key, value) => { store.settings[key] = value; store.saveSettings(); applySettings(); };
  $(".theme", modal).onchange = (e) => set("theme", e.target.value);
  $(".code-size", modal).oninput = (e) => { set("codeSize", Number(e.target.value)); $(".code-size-val", modal).textContent = `${e.target.value}px`; };
  $(".suggestions", modal).onchange = (e) => set("suggestions", e.target.checked);
  $(".live-checks", modal).onchange = (e) => set("liveChecks", e.target.checked);
  $(".hover-help", modal).onchange = (e) => set("hoverHelp", e.target.checked);
  $(".text-size", modal).oninput = (e) => { set("textSize", Number(e.target.value)); $(".text-size-val", modal).textContent = `${e.target.value}px`; };
  $(".export", modal).onclick = () => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([store.exportJson()], { type: "application/json" }));
    a.download = `python-tutor-progress-${today()}.json`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  $(".import", modal).onclick = () => $(".import-file", modal).click();
  $(".import-file", modal).onchange = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    try {
      store.importJson(await file.text());
      alert("Progress restored.");
      route();
    } catch (err) {
      alert(err.message);
    }
  };
  $(".reset-progress", modal).onclick = () => {
    if (confirm("Delete all your progress on this device and start over? This can't be undone (unless you downloaded a backup).")) {
      store.reset();
      route();
    }
  };
  navigator.serviceWorker?.controller && ($(".offline-status", modal).textContent = "✓ Ready to work offline on this device.");
}

// ----- wiring --------------------------------------------------------------------------------------------

$("#home-btn").onclick = () => go("/");
$("#settings-btn").onclick = openSettings;
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  installPrompt = e;
  const btn = $("#install");
  if (btn) btn.hidden = false;
});
window.addEventListener("pagehide", () => screen?.leave?.());
document.addEventListener("visibilitychange", () => { if (document.hidden) screen?._saveAnswer?.(); });

export { DEFAULT_SETTINGS };
main();
