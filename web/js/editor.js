// The code editor: a plain <textarea> (so phone keyboards, selection and undo
// all work natively) with the coloured code drawn underneath it.
//
// Like VS Code: line numbers, an outline around the current line, selected
// text keeps its colours, Enter keeps the indent (and adds one after ":"),
// Tab / Shift+Tab indent, Backspace removes a whole indent, Ctrl+/ comments lines.

import { highlightLines } from "./highlight.js";

const INDENT = "    ";

export class CodeEditor {
  constructor(host, { onChange = () => {}, readOnly = false } = {}) {
    this.onChange = onChange;
    host.classList.add("editor");
    host.innerHTML = `
      <div class="editor-scroll">
        <div class="editor-inner">
          <pre class="gutter" aria-hidden="true"></pre>
          <div class="code-area">
            <div class="line-mark error-mark" hidden></div>
            <div class="line-mark current-mark" hidden></div>
            <textarea class="code-input" spellcheck="false" autocapitalize="off" autocomplete="off"
              autocorrect="off" wrap="off" aria-label="Code editor"></textarea>
            <pre class="code-layer" aria-hidden="true"></pre>
          </div>
        </div>
      </div>`;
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

    this.input.addEventListener("input", () => {
      this.clearErrorLine();
      this._schedule();
      this.onChange(this.value);
    });
    this.input.addEventListener("beforeinput", (e) => this._beforeInput(e));
    this.input.addEventListener("keydown", (e) => this._keyDown(e));
    for (const type of ["select", "keyup", "click", "focus", "blur"]) {
      this.input.addEventListener(type, () => this._updateCurrentLine());
    }
    document.addEventListener("selectionchange", () => {
      if (document.activeElement === this.input) this._updateCurrentLine();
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
    this.readOnly = readOnly;
    this.input.readOnly = readOnly;
    this.host.classList.toggle("read-only", readOnly);
  }

  setFontSize(px) {
    this.host.style.setProperty("--code-size", `${px}px`);
    this.host.style.setProperty("--code-line", `${Math.round(px * 1.5)}px`);
    this.lineHeight = Math.round(px * 1.5);
    this._render();
  }

  focus() {
    this.input.focus();
  }

  // Type text at the cursor (the phone keyboard helper bar uses this).
  insert(text) {
    if (this.readOnly) return;
    this.input.focus();
    if (text === "\t") { this._indent(false); return; }
    this._insert(text);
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
}
