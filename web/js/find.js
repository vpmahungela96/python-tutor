// Find / Replace bar above the code (Ctrl+F, Ctrl+H), like the desktop app's find bar.
// Enter finds the next match, Shift+Enter the previous one, Esc closes.
// "Replace all" is a single change, so one Ctrl+Z undoes it.

const MAX_MARKS = 1000;     // matches drawn on the code at once

function pattern(query, matchCase) {
  return new RegExp(query.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), matchCase ? "g" : "gi");
}

// Every match of `query` in `text`, as [start, end] pairs.
export function findAll(text, query, matchCase = false) {
  if (!query) return [];
  return [...text.matchAll(pattern(query, matchCase))].map((m) => [m.index, m.index + m[0].length]);
}

// The match to go to from position `from`: the first starting at or after it
// (backward: the last starting before it), wrapping around the ends. -1 if none.
export function pickMatch(matches, from, backward = false) {
  if (!matches.length) return -1;
  if (backward) {
    for (let i = matches.length - 1; i >= 0; i--) if (matches[i][0] < from) return i;
    return matches.length - 1;
  }
  const i = matches.findIndex(([start]) => start >= from);
  return i >= 0 ? i : 0;
}

// The text with every match replaced (the replacement is used as it is: no $1 tricks).
export function replaceEvery(text, query, replacement, matchCase = false) {
  let count = 0;
  const result = query ? text.replace(pattern(query, matchCase), () => { count++; return replacement; }) : text;
  return { text: result, count };
}

export function sameText(a, b, matchCase) {
  return matchCase ? a === b : a.toLowerCase() === b.toLowerCase();
}

export class FindBar {
  constructor(editor) {
    this.editor = editor;
    const bar = document.createElement("div");
    bar.className = "find-bar";
    bar.hidden = true;
    bar.innerHTML = `
      <div class="find-row">
        <input class="find-text" type="text" placeholder="Find" aria-label="Find" spellcheck="false" autocapitalize="off" autocomplete="off">
        <button type="button" class="find-prev" title="Previous (Shift+Enter)" aria-label="Previous">↑</button>
        <button type="button" class="find-next" title="Next (Enter)" aria-label="Next">↓</button>
        <span class="find-status" role="status"></span>
        <button type="button" class="find-close" title="Close (Esc)" aria-label="Close">✕</button>
      </div>
      <div class="find-row replace-row">
        <input class="replace-text" type="text" placeholder="Replace with" aria-label="Replace with" spellcheck="false" autocapitalize="off" autocomplete="off">
        <button type="button" class="replace-one">Replace</button>
        <button type="button" class="replace-all">Replace all</button>
      </div>
      <label class="find-case"><input type="checkbox" class="match-case"> Match case</label>`;
    editor.host.appendChild(bar);
    this.bar = bar;
    this.findText = bar.querySelector(".find-text");
    this.replaceText = bar.querySelector(".replace-text");
    this.replaceRow = bar.querySelector(".replace-row");
    this.matchCase = bar.querySelector(".match-case");
    this.status = bar.querySelector(".find-status");
    this.marks = document.createElement("div");
    this.marks.className = "find-marks";
    editor.host.querySelector(".code-area").prepend(this.marks);
    this.matches = [];
    this.current = -1;

    this.findText.addEventListener("input", () => this.find({ fromStart: true }));
    this.matchCase.addEventListener("change", () => this.find({ fromStart: true }));
    this.findText.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); this.find({ backward: e.shiftKey }); }
    });
    this.replaceText.addEventListener("keydown", (e) => {
      if (e.key === "Enter") { e.preventDefault(); this.replaceOne(); }
    });
    bar.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); this.close(); }
      else if ((e.ctrlKey || e.metaKey) && (e.key === "f" || e.key === "h")) {
        e.preventDefault();
        this.open(e.key === "h");
      }
    });
    bar.querySelector(".find-prev").onclick = () => this.find({ backward: true });
    bar.querySelector(".find-next").onclick = () => this.find();
    bar.querySelector(".find-close").onclick = () => this.close();
    bar.querySelector(".replace-one").onclick = () => this.replaceOne();
    bar.querySelector(".replace-all").onclick = () => this.replaceAll();
  }

  get isOpen() {
    return !this.bar.hidden;
  }

  open(replace = false) {
    const ed = this.editor;
    if (!ed.host.offsetParent) return;                     // the editor isn't on screen
    if (ed.readOnly) replace = false;
    const { selectionStart: a, selectionEnd: b } = ed.input;
    const selected = ed.value.slice(a, b);
    if (selected && !selected.includes("\n")) this.findText.value = selected;   // search for the selected text
    this.replaceRow.hidden = !replace;
    this.bar.classList.toggle("with-replace", replace);
    this.bar.hidden = false;
    ed.hideSuggestions();
    this.findText.focus();
    this.findText.select();
    this.find({ fromStart: true });
  }

  close() {
    if (this.bar.hidden) return;
    this.bar.hidden = true;
    this.marks.innerHTML = "";
    this.editor.focus();
  }

  setReplaceAllowed(allowed) {
    if (!allowed) { this.replaceRow.hidden = true; this.bar.classList.remove("with-replace"); }
  }

  // Go to the next (or previous) match and select it in the code.
  find({ backward = false, fromStart = false } = {}) {
    const ed = this.editor;
    const query = this.findText.value;
    this.matches = findAll(ed.value, query, this.matchCase.checked);
    const { selectionStart: a, selectionEnd: b } = ed.input;
    this.current = pickMatch(this.matches, backward || fromStart ? a : b, backward);
    if (this.current >= 0) {
      const [start, end] = this.matches[this.current];
      ed.input.setSelectionRange(start, end);
      ed.revealRange(start, end);
    }
    this.draw();
    return this.current >= 0;
  }

  // The code changed while the bar is open: keep the marks and the count up to date.
  refresh() {
    if (!this.isOpen) return;
    this.matches = findAll(this.editor.value, this.findText.value, this.matchCase.checked);
    const a = this.editor.input.selectionStart;
    this.current = this.matches.findIndex(([start]) => start === a);
    this.draw();
  }

  draw() {
    const query = this.findText.value;
    const n = this.matches.length;
    this.status.textContent = !query ? "" : !n ? "Not found" : this.current >= 0 ? `${this.current + 1} of ${n}` : `${n} found`;
    this.status.classList.toggle("not-found", Boolean(query) && !n);
    const ed = this.editor;
    const lines = ed.value.split("\n");
    const starts = [];
    let at = 0;
    for (const line of lines) { starts.push(at); at += line.length + 1; }
    const cw = ed._charWidth();
    let line = 0;
    const html = [];
    this.matches.slice(0, MAX_MARKS).forEach(([start, end], i) => {
      while (line + 1 < starts.length && starts[line + 1] <= start) line++;
      const text = lines[line];
      const from = ed._screenColumn(text, start - starts[line]);
      const to = Math.max(from + 1, ed._screenColumn(text, end - starts[line]));
      html.push(`<div class="find-mark${i === this.current ? " current" : ""}" style="left:${4 + from * cw}px;`
        + `width:${(to - from) * cw}px;top:calc(var(--code-pad) + ${line * ed.lineHeight}px)"></div>`);
    });
    this.marks.innerHTML = html.join("");
  }

  // Replace the selected match (if it is one), then go to the next one.
  replaceOne() {
    const ed = this.editor;
    const query = this.findText.value;
    if (ed.readOnly || !query) return;
    const { selectionStart: a, selectionEnd: b } = ed.input;
    if (a !== b && sameText(ed.value.slice(a, b), query, this.matchCase.checked)) {
      ed.replaceRange(a, b, this.replaceText.value);
      this.replaceText.focus();
    }
    this.find();
  }

  replaceAll() {
    const ed = this.editor;
    const query = this.findText.value;
    if (ed.readOnly || !query) return;
    const { text, count } = replaceEvery(ed.value, query, this.replaceText.value, this.matchCase.checked);
    if (count) {
      const { scrollTop, scrollLeft } = ed.scroll;
      const caret = Math.min(ed.input.selectionStart, text.length);
      ed.replaceRange(0, ed.value.length, text);           // one change: one Ctrl+Z undoes it all
      ed.input.setSelectionRange(caret, caret);
      ed.scroll.scrollTop = scrollTop;
      ed.scroll.scrollLeft = scrollLeft;
      this.replaceText.focus();
    }
    this.refresh();
    this.status.classList.remove("not-found");
    this.status.textContent = `Replaced ${count}`;
  }
}
