// The code editor: a plain <textarea> (so phone keyboards, selection and undo
// all work natively) with the coloured code drawn underneath it.
//
// Like VS Code: line numbers, an outline around the current line, selected
// text keeps its colours, Enter keeps the indent (and adds one after ":"),
// Tab / Shift+Tab indent, Backspace removes a whole indent, Ctrl+/ comments lines,
// brackets and quotes close themselves with the cursor in the middle (pairs.js).
// Like the desktop app: a list of suggested words while typing (complete.js), and
// syntax mistakes underlined after a pause in typing (the check itself runs in Python).
// Like the desktop app: a list of suggested words while typing (complete.js).

import { suggest, insertion, wordBefore } from "./complete.js";
import { CONTROL, escapeHtml, highlightLines, nameKind } from "./highlight.js";
import { typePair, isEmptyPair } from "./pairs.js";

const INDENT = "    ";
const VISIBLE_ROWS = 8;
const LIVE_CHECK_DELAY_MS = 800;   // wait for a pause in typing, like the desktop app

// The syntax colour a suggested name would have in the code (as on the desktop).
function kindColour(s) {
  if (s.kind === "keyword") return CONTROL.has(s.text) ? "control" : "keyword";
  if (s.kind === "module") return "class";
  if (s.kind === "function" || s.kind === "method") return "function";
  if (s.kind === "built-in") return nameKind(s.text, 0, s.text.length, s.text);
  return "variable";
}

export class CodeEditor {
  constructor(host, { onChange = () => {}, readOnly = false, canSuggest = () => true, liveCheck = null } = {}) {
    this.onChange = onChange;
    this.canSuggest = canSuggest;
    this.liveCheck = liveCheck;   // async (code) -> {line, start, end, python_says, guide} or null
    host.classList.add("editor");
    host.innerHTML = `
      <div class="editor-scroll">
        <div class="editor-inner">
          <pre class="gutter" aria-hidden="true"></pre>
          <div class="code-area">
            <div class="line-mark error-mark" hidden></div>
            <div class="line-mark current-mark" hidden></div>
            <div class="squiggle" hidden></div>
            <textarea class="code-input" spellcheck="false" autocapitalize="off" autocomplete="off"
              autocorrect="off" wrap="off" aria-label="Code editor"></textarea>
            <pre class="code-layer" aria-hidden="true"></pre>
          </div>
        </div>
      </div>
      <div class="suggest" hidden role="listbox" aria-label="Suggestions">
        <ul class="suggest-list"></ul>
        <div class="suggest-detail"></div>
      </div>
      <div class="live-tip" hidden role="status"></div>
      <span class="measure" aria-hidden="true">0000000000</span>`;
    this.host = host;
    this.scroll = host.querySelector(".editor-scroll");
    this.gutter = host.querySelector(".gutter");
    this.input = host.querySelector(".code-input");
    this.layer = host.querySelector(".code-layer");
    this.currentMark = host.querySelector(".current-mark");
    this.errorMark = host.querySelector(".error-mark");
    this.errorLine = null;
    this.readOnly = readOnly;
    this.input.readOnly = readOnly;
    this._frame = 0;
    this.popup = host.querySelector(".suggest");
    this.popupList = host.querySelector(".suggest-list");
    this.popupDetail = host.querySelector(".suggest-detail");
    this.items = [];
    this.selected = 0;
    this.forced = false;          // opened with Ctrl+Space: keep it open while typing
    this.squiggle = host.querySelector(".squiggle");
    this.liveTip = host.querySelector(".live-tip");
    this.liveError = null;        // the underlined mistake
    this._liveTimer = 0;
    this._liveRun = 0;
    this._tipFromMouse = false;

    this.input.addEventListener("input", (e) => {
      this.clearErrorLine();
      this._schedule();
      this._revealCaret();
      this._afterInput(e);
      this._scheduleLiveCheck();
      this.onChange(this.value);
    });
    this.input.addEventListener("mousemove", (e) => this._hoverTip(e));
    this.input.addEventListener("mouseleave", () => { if (this._tipFromMouse) this._showTip(false); });
    this.input.addEventListener("blur", () => { this._showTip(false); this._scheduleLiveCheck(0); });
    // Tapping or clicking a suggestion must not take the focus from the code.
    this.popup.addEventListener("pointerdown", (e) => e.preventDefault());
    this.popupList.addEventListener("click", (e) => {
      const li = e.target.closest("li");
      if (!li) return;
      this.selected = Number(li.dataset.index);
      this.acceptSuggestion();
    });
    this.input.addEventListener("blur", () => this.hideSuggestions());
    this.input.addEventListener("pointerdown", () => this.hideSuggestions());
    this.scroll.addEventListener("scroll", () => {
      if (this.suggestionsVisible() && performance.now() - this._shownAt > 150) this.hideSuggestions();
      if (!this.liveTip.hidden) this._showTip(false);
    });
    this.input.addEventListener("beforeinput", (e) => this._beforeInput(e));
    this.input.addEventListener("keydown", (e) => this._keyDown(e));
    for (const type of ["select", "keyup", "click", "focus", "blur"]) {
      this.input.addEventListener(type, () => this._updateCurrentLine());
    }
    document.addEventListener("selectionchange", () => {
      if (document.activeElement === this.input) { this._updateCurrentLine(); this._caretTip(); }
    });
    this.setFontSize(14);
    this._render();
  }

  get value() {
    return this.input.value;
  }

  // Replace everything without keeping undo history (opening a lesson).
  set value(text) {
    this.input.value = text;
    this.clearErrorLine();
    this._render();
    this._scheduleLiveCheck(0);
  }

  // Replace everything, undoable with Ctrl+Z (Reset code, Solution).
  replaceAll(text) {
    const wasReadOnly = this.input.readOnly;
    this.input.readOnly = false;
    this.input.focus({ preventScroll: true });
    this.input.select();
    this._insert(text);
    this.input.setSelectionRange(0, 0);
    this.input.readOnly = wasReadOnly;
    this._render();
  }

  setReadOnly(readOnly) {
    if (readOnly) this.hideSuggestions();
    if (readOnly) this.setLiveError(null);
    else if (this.readOnly) this._scheduleLiveCheck(0);
    this.readOnly = readOnly;
    this.input.readOnly = readOnly;
    this.host.classList.toggle("read-only", readOnly);
  }

  setFontSize(px) {
    this.host.style.setProperty("--code-size", `${px}px`);
    this.host.style.setProperty("--code-line", `${Math.round(px * 1.5)}px`);
    this.lineHeight = Math.round(px * 1.5);
    this._render();
    this._placeSquiggle();
  }

  // ----- mistakes underlined while typing (like the desktop app) ----------------

  // Check again after a pause in typing (delay 0: as soon as possible).
  _scheduleLiveCheck(delay = LIVE_CHECK_DELAY_MS) {
    clearTimeout(this._liveTimer);
    if (!this.liveCheck) return;
    if (delay) this.setLiveError(null);     // typing: the old underline may no longer fit
    this._liveTimer = setTimeout(() => this.runLiveCheck(), delay);
  }

  async runLiveCheck() {
    if (!this.liveCheck || this.readOnly) { this.setLiveError(null); return; }
    const run = ++this._liveRun;
    const code = this.value;
    let error = null;
    try { error = await this.liveCheck(code); } catch { error = null; }
    if (run !== this._liveRun || code !== this.value) return;     // typed again meanwhile
    // "if x > 3" isn't wrong yet while it's being typed: the colon may be on its way.
    if (error && document.activeElement === this.input && this._caretLine() === error.line
        && !this.value.slice(this.input.selectionStart).split("\n")[0].trim()) error = null;
    this.setLiveError(error);
  }

  setLiveError(error) {
    this.liveError = error || null;
    if (!error) this._showTip(false);
    this._placeSquiggle();
    this._caretTip();
  }

  // The column on screen of a position in a line (a tab counts up to the next multiple of 4).
  _screenColumn(text, upTo) {
    let column = 0;
    for (const ch of text.slice(0, upTo)) column = ch === "\t" ? column + 4 - (column % 4) : column + 1;
    return column;
  }

  _charWidth() {
    return this.host.querySelector(".measure").getBoundingClientRect().width / 10;
  }

  _placeSquiggle() {
    const e = this.liveError;
    this.squiggle.hidden = !e;
    if (!e) return;
    const text = this.value.split("\n")[e.line - 1] ?? "";
    const cw = this._charWidth();
    const from = this._screenColumn(text, e.start), to = Math.max(from + 1, this._screenColumn(text, e.end));
    this.squiggle.style.left = `${4 + from * cw}px`;
    this.squiggle.style.width = `${(to - from) * cw}px`;
    this.squiggle.style.top = `calc(var(--code-pad) + ${e.line * this.lineHeight - 4}px)`;
  }

  _inError(line, column) {
    const e = this.liveError;
    return Boolean(e) && line === e.line && column >= e.start && column <= e.end;
  }

  // On a phone there's no mouse: the tip shows while the cursor is on the mistake.
  _caretTip() {
    if (this._tipFromMouse && !this.liveTip.hidden) return;
    const pos = this.input.selectionStart;
    const focused = document.activeElement === this.input;
    const on = focused && pos === this.input.selectionEnd && !this.suggestionsVisible()
      && this._inError(this._caretLine(), pos - this._lineStart(pos));
    this._showTip(on, false);
  }

  _hoverTip(event) {
    if (!this.liveError) return;
    const pad = parseFloat(getComputedStyle(this.host).getPropertyValue("--code-pad")) || 6;
    const line = Math.floor((event.offsetY - pad) / this.lineHeight) + 1;
    const text = this.value.split("\n")[line - 1] ?? "";
    const screenColumn = Math.floor((event.offsetX - 4) / this._charWidth());
    let column = 0;
    while (column < text.length && this._screenColumn(text, column + 1) <= screenColumn) column++;
    const over = this._inError(line, column) && screenColumn <= this._screenColumn(text, text.length);
    if (over) this._showTip(true, true);
    else if (this._tipFromMouse) { this._showTip(false); this._caretTip(); }
  }

  _showTip(on, fromMouse = false) {
    const e = this.liveError;
    if (!on || !e) {
      this.liveTip.hidden = true;
      this._tipFromMouse = false;
      return;
    }
    if (!this.liveTip.hidden && this._tipFromMouse === fromMouse) return;
    this._tipFromMouse = fromMouse;
    this.liveTip.innerHTML = `<b>Python says:</b><pre>${escapeHtml(e.python_says)}</pre>`
      + `<div class="live-guide">${escapeHtml(e.guide)}</div>`;
    this.liveTip.hidden = false;
    // Under the underlined line (or above it when there's no room below).
    const text = this.value.split("\n")[e.line - 1] ?? "";
    const x = this.gutter.offsetWidth + 4 + this._screenColumn(text, e.start) * this._charWidth() - this.scroll.scrollLeft;
    const pad = parseFloat(getComputedStyle(this.host).getPropertyValue("--code-pad")) || 6;
    const lineTop = pad + (e.line - 1) * this.lineHeight - this.scroll.scrollTop;
    const width = Math.min(480, this.host.clientWidth - 8);
    this.liveTip.style.width = `${width}px`;
    this.liveTip.style.left = `${Math.max(4, Math.min(x, this.host.clientWidth - width - 4))}px`;
    const below = lineTop + this.lineHeight + 4;
    const height = this.liveTip.offsetHeight;
    this.liveTip.style.top = `${below + height > this.host.clientHeight && lineTop - height - 4 > 0 ? lineTop - height - 4 : below}px`;
  }

  focus() {
    this.input.focus();
  }

  // Type text at the cursor (the phone keyboard helper bar uses this).
  insert(text) {
    if (this.readOnly) return;
    this.input.focus();
    if (text === "\t") { this._indent(false); return; }
    if (text.length === 1 && this._typePair(text)) return;
    this._insert(text);
  }

  // Brackets and quotes: add the closing one, step over it, or wrap the selection.
  _typePair(ch) {
    const { selectionStart: start, selectionEnd: end } = this.input;
    const action = typePair(this.value, start, end, ch);
    if (!action) return false;
    if (action.text || action.from !== action.to) {
      this.input.setSelectionRange(action.from, action.to);
      this._insert(action.text);
    }
    this.input.setSelectionRange(action.caret, action.caret);
    this._updateCurrentLine();
    return true;
  }

  markErrorLine(line) {
    const lines = this.value.split("\n").length;
    if (!line || line < 1 || line > lines) return;
    this.errorLine = line;
    this.errorMark.hidden = false;
    this.errorMark.style.top = `calc(var(--code-pad) + ${(line - 1) * this.lineHeight}px)`;
    const top = (line - 1) * this.lineHeight;
    if (top < this.scroll.scrollTop || top > this.scroll.scrollTop + this.scroll.clientHeight - 2 * this.lineHeight) {
      this.scroll.scrollTop = Math.max(0, top - this.scroll.clientHeight / 3);
    }
  }

  clearErrorLine() {
    this.errorLine = null;
    this.errorMark.hidden = true;
  }

  // ----- drawing ----------------------------------------------------------

  _schedule() {
    cancelAnimationFrame(this._frame);
    this._frame = requestAnimationFrame(() => this._render());
  }

  _render() {
    const text = this.value;
    const lines = highlightLines(text);
    // A trailing space keeps the last (possibly empty) line its full height.
    this.layer.innerHTML = lines.join("\n") + "\n ";
    this.lineCount = lines.length;
    this._updateCurrentLine(true);
  }

  _caretLine() {
    return this.value.slice(0, this.input.selectionStart).split("\n").length;
  }

  _updateCurrentLine(force = false) {
    const line = this._caretLine();
    const focused = document.activeElement === this.input;
    const hasSelection = this.input.selectionStart !== this.input.selectionEnd;
    if (force || line !== this._lastLine || this._lastCount !== this.lineCount || focused !== this._lastFocused) {
      this._lastFocused = focused;
      const numbers = [];
      for (let i = 1; i <= this.lineCount; i++) {
        numbers.push(i === line && focused ? `<span class="current">${i}</span>` : String(i));
      }
      this.gutter.innerHTML = numbers.join("\n") + "\n ";
      this._lastLine = line;
      this._lastCount = this.lineCount;
    }
    // VS Code outlines the current line (and hides it while text is selected).
    this.currentMark.hidden = !focused || hasSelection || this.readOnly;
    this.currentMark.style.top = `calc(var(--code-pad) + ${(line - 1) * this.lineHeight}px)`;
  }

  // ----- editing ------------------------------------------------------------

  _insert(text) {
    // execCommand keeps the browser's undo history (Ctrl+Z / shake to undo).
    if (!document.execCommand("insertText", false, text)) {
      this.input.setRangeText(text, this.input.selectionStart, this.input.selectionEnd, "end");
      this.input.dispatchEvent(new Event("input"));
    }
  }

  _lineStart(pos) {
    return this.value.lastIndexOf("\n", pos - 1) + 1;
  }

  _beforeInput(e) {
    if (this.readOnly) return;
    const { selectionStart: start, selectionEnd: end } = this.input;
    if (e.inputType === "insertLineBreak" || e.inputType === "insertParagraph") {
      e.preventDefault();
      const lineStart = this._lineStart(start);
      const before = this.value.slice(lineStart, start);
      let indent = before.match(/^[ \t]*/)[0];
      if (/:\s*(#.*)?$/.test(before)) indent += INDENT;
      this._insert("\n" + indent);
    } else if (e.inputType === "insertText" && e.data && e.data.length === 1) {
      if (this._typePair(e.data)) e.preventDefault();
    } else if (e.inputType === "deleteContentBackward" && start === end && isEmptyPair(this.value, start)) {
      e.preventDefault();
      this.input.setSelectionRange(start - 1, start + 1);         // ( | )  ->  delete both
      this._insert("");
    } else if (e.inputType === "deleteContentBackward" && start === end && start > 0) {
      const before = this.value.slice(this._lineStart(start), start);
      if (before.length >= 1 && /^ +$/.test(before)) {
        e.preventDefault();
        const remove = before.length % 4 || 4;
        this.input.setSelectionRange(start - remove, start);
        this._insert("");
      }
    }
  }

  _keyDown(e) {
    if (this.readOnly) return;
    if (this._suggestionKey(e)) return;
    if (e.key === "Tab") {
      e.preventDefault();
      this._indent(e.shiftKey);
    } else if ((e.ctrlKey || e.metaKey) && (e.key === "/" || e.code === "Slash")) {
      e.preventDefault();
      this._toggleComment();
    }
  }

  // Select whole lines around the selection; returns [start, end, lines].
  _selectLines() {
    const { selectionStart: start, selectionEnd: end } = this.input;
    const from = this._lineStart(start);
    let to = this.value.indexOf("\n", end > start && this.value[end - 1] === "\n" ? end - 1 : end);
    if (to === -1) to = this.value.length;
    return [from, to, this.value.slice(from, to).split("\n")];
  }

  _replaceLines(from, to, lines) {
    const text = lines.join("\n");
    this.input.setSelectionRange(from, to);
    this._insert(text);
    this.input.setSelectionRange(from, from + text.length);
  }

  _indent(outdent) {
    const { selectionStart: start, selectionEnd: end } = this.input;
    const multi = this.value.slice(start, end).includes("\n");
    if (!multi && !outdent) {
      const column = start - this._lineStart(start);
      this._insert(" ".repeat(4 - (column % 4)));
      return;
    }
    const [from, to, lines] = this._selectLines();
    const changed = lines.map((l) => (outdent ? l.replace(/^( {1,4}|\t)/, "") : (l.trim() ? INDENT + l : l)));
    this._replaceLines(from, to, changed);
  }

  _toggleComment() {
    const [from, to, lines] = this._selectLines();
    const code = lines.filter((l) => l.trim());
    const allCommented = code.length && code.every((l) => /^\s*#/.test(l));
    const indent = Math.min(...code.map((l) => l.match(/^ */)[0].length), 1e9);
    const changed = lines.map((l) => {
      if (!l.trim()) return l;
      if (allCommented) return l.replace(/^(\s*)# ?/, "$1");
      return l.slice(0, indent) + "# " + l.slice(indent);
    });
    this._replaceLines(from, to, changed);
  }

  // ----- word suggestions (auto-complete) ------------------------------------

  suggestionsVisible() {
    return !this.popup.hidden;
  }

  hideSuggestions() {
    this.popup.hidden = true;
    this.items = [];
    this.forced = false;
  }

  // Show, narrow or hide the list for the word at the cursor.
  updateSuggestions(forced = false) {
    const { selectionStart: start, selectionEnd: end } = this.input;
    if (this.readOnly || !this.canSuggest() || start !== end) { this.hideSuggestions(); return; }
    forced = forced || this.forced;
    const [, items] = suggest(this.value, start, forced);
    if (!items.length) { this.hideSuggestions(); return; }
    this.forced = forced;
    this.items = items;
    this.selected = 0;
    this.popupList.innerHTML = items.map((s, i) => `
      <li data-index="${i}" role="option"><span class="tk-${kindColour(s)}">${escapeHtml(s.text)}${s.call ? "()" : ""}</span>
        <span class="suggest-kind">${s.kind}</span></li>`).join("");
    this.popup.hidden = false;
    this._showTip(false);
    this._shownAt = performance.now();
    this._select(0);
    this._placePopup();
  }

  acceptSuggestion() {
    const choice = this.items[this.selected];
    this.hideSuggestions();
    if (!choice) return;
    const pos = this.input.selectionStart;
    const [, start] = wordBefore(this.value, pos);
    const [text, back] = insertion(choice, this.value[pos] ?? "");
    this.input.focus({ preventScroll: true });
    this.input.setSelectionRange(start, pos);
    this._accepting = true;        // the inserted word mustn't reopen the list
    try { this._insert(text); } finally { this._accepting = false; }
    const caret = this.input.selectionStart - back;
    this.input.setSelectionRange(caret, caret);
    this.hideSuggestions();
    this._updateCurrentLine();
  }

  // After each change: update the list for letters, digits, "_" and ".",
  // or Backspace while it's open; anything else (space, brackets...) closes it.
  _afterInput(e) {
    if (this._accepting) return;
    const wasOpen = this.suggestionsVisible();
    const type = e.inputType || "";
    const last = (e.data || "").slice(-1);
    const typedWord = type.startsWith("insert") && last && /[\p{L}\p{N}_.]/u.test(last);
    if (typedWord || (wasOpen && type.startsWith("delete"))) this.updateSuggestions();
    else if (wasOpen) this.hideSuggestions();
  }

  // Keys the open list uses. Returns true if handled.
  _suggestionKey(e) {
    if (e.ctrlKey && (e.key === " " || e.code === "Space")) {
      e.preventDefault();
      this.updateSuggestions(true);
      return true;
    }
    if (!this.suggestionsVisible()) return false;
    const moves = { ArrowUp: -1, ArrowDown: 1, PageUp: -VISIBLE_ROWS, PageDown: VISIBLE_ROWS };
    if (e.key in moves) {
      e.preventDefault();
      this._select(Math.max(0, Math.min(this.items.length - 1, this.selected + moves[e.key])));
      return true;
    }
    if (e.key === "Enter" || e.key === "Tab") {
      e.preventDefault();
      this.acceptSuggestion();
      return true;
    }
    if (e.key === "Escape") {
      e.preventDefault();
      this.hideSuggestions();
      return true;
    }
    if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) this.hideSuggestions();
    return false;
  }

  _select(index) {
    this.selected = index;
    const rows = this.popupList.children;
    for (let i = 0; i < rows.length; i++) rows[i].classList.toggle("selected", i === index);
    rows[index]?.scrollIntoView({ block: "nearest" });
    const detail = this.items[index]?.detail || "";
    this.popupDetail.textContent = detail;
    this.popupDetail.hidden = !detail;
  }

  // Where the cursor is, in pixels, inside the scrolling area's content.
  _caretPosition() {
    const pos = this.input.selectionEnd;
    const lineStart = this._lineStart(pos);
    const line = this.value.slice(0, pos).split("\n").length - 1;
    let column = 0;
    for (const ch of this.value.slice(lineStart, pos)) column = ch === "\t" ? column + 4 - (column % 4) : column + 1;
    const charWidth = this.host.querySelector(".measure").getBoundingClientRect().width / 10;
    const pad = parseFloat(getComputedStyle(this.host).getPropertyValue("--code-pad")) || 6;
    return { x: this.gutter.offsetWidth + 4 + column * charWidth, y: pad + line * this.lineHeight, charWidth };
  }

  // Scroll sideways so the cursor isn't hidden (after Enter at the end of a long line).
  _revealCaret() {
    if (document.activeElement !== this.input) return;
    const { x, charWidth } = this._caretPosition();
    const left = this.scroll.scrollLeft, width = this.scroll.clientWidth;
    const gutter = this.gutter.offsetWidth;
    if (x < left + gutter + 4 * charWidth) this.scroll.scrollLeft = Math.max(0, x - gutter - 4 * charWidth);
    else if (x > left + width - 2 * charWidth) this.scroll.scrollLeft = x - width + 4 * charWidth;
  }

  // Under the cursor (or above it when there's no room below).
  _placePopup() {
    const { x: caretX, y } = this._caretPosition();
    const hostWidth = this.host.clientWidth;
    const width = Math.min(360, Math.max(200, hostWidth - 12));
    const x = Math.max(4, Math.min(caretX - this.scroll.scrollLeft, hostWidth - width - 4));
    const lineTop = y - this.scroll.scrollTop;
    this.popup.style.width = `${width}px`;
    this.popup.style.left = `${x}px`;
    this.popup.style.top = `${lineTop + this.lineHeight + 2}px`;
    const height = this.popup.offsetHeight;
    if (lineTop + this.lineHeight + 2 + height > this.host.clientHeight && lineTop - height - 2 > 0) {
      this.popup.style.top = `${lineTop - height - 2}px`;
    }
  }
}
