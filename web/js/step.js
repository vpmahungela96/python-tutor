// 👣 Step through: run a program one line at a time and watch the variables.
// The same as the desktop app's step view (app/step_view.py); the trace itself is
// recorded in Python by the desktop app's tracer/script.py (see web_bridge.trace).
//
//   openStepView(code, inputs, {openModal, askForInputs, codeSize})

import { python } from "./python.js";
import { escapeHtml, highlightLines } from "./highlight.js";

const PLAY_INTERVAL_MS = 800;
const $ = (sel, root) => root.querySelector(sel);

export async function openStepView(code, defaultInputs, { openModal, askForInputs, codeSize = 14, project = null }) {
  if (!code.trim() || python.isBusy()) return;
  let inputs = [];
  if (/\binput\s*\(/.test(code)) {
    inputs = await askForInputs(defaultInputs, {
      title: "Step through",
      note: "Stepping through needs the answers in advance, so the program can be replayed line by line.",
      button: "👣 Step",
    });
    if (inputs === null) return;
  }
  new StepView(code, inputs, openModal, codeSize, project);
}

class StepView {
  constructor(code, inputs, openModal, codeSize, project) {
    this.project = project;
    this.code = code;
    this.trace = null;
    this.index = 0;
    this.timer = 0;
    this.tracing = true;
    const lines = highlightLines(code.replace(/\n$/, ""));
    const { modal, close } = openModal("Step through your code", `
      <p class="step-info">Tracing your program…</p>
      <div class="step-body">
        <section class="step-code-box">
          <h3>Your code <span class="muted small"><span class="key next"></span> runs next
            · <span class="key ran"></span> just ran</span></h3>
          <div class="step-code" style="--code-size:${codeSize}px">${lines.map((html, i) =>
            `<div class="step-line" data-line="${i + 1}"><span class="no">${i + 1}</span><span class="src">${html || " "}</span></div>`).join("")}</div>
        </section>
        <section class="step-side">
          <h3>Variables</h3>
          <div class="step-vars"></div>
          <h3>Output so far</h3>
          <pre class="step-output"></pre>
        </section>
      </div>
      <div class="step-controls">
        <button data-go="first" title="Start">⏮</button>
        <button data-go="back" title="Back (←)">◀ Back</button>
        <button data-go="next" class="primary" title="Next (→)">Next ▶</button>
        <button data-go="last" title="End">⏭</button>
        <button data-go="play" title="Play (Space)">▶ Play</button>
        <input type="range" class="step-slider" min="0" max="0" value="0" aria-label="Step">
        <span class="step-count muted small"></span>
      </div>`, [{ label: "Close" }], {
      className: "step-modal",
      onClose: () => this._closed(),
    });
    this.modal = modal;
    this.close = close;
    this.info = $(".step-info", modal);
    this.codeBox = $(".step-code", modal);
    this.vars = $(".step-vars", modal);
    this.output = $(".step-output", modal);
    this.slider = $(".step-slider", modal);
    this.count = $(".step-count", modal);
    this.buttons = Object.fromEntries([...modal.querySelectorAll("[data-go]")].map((b) => [b.dataset.go, b]));
    for (const [name, b] of Object.entries(this.buttons)) b.onclick = () => this._button(name);
    this.slider.oninput = () => this.go(Number(this.slider.value));
    this._keys = (e) => {
      if (!this.trace?.steps?.length || !this.modal.isConnected) return;
      if (this.modal.contains(e.target) && e.target.closest("input:not([type=range]), textarea")) return;
      if (e.key === " " && e.target.closest?.("button")) return;      // the button itself handles Space
      if (e.key === "ArrowRight") { e.preventDefault(); this.go(this.index + 1); }
      else if (e.key === "ArrowLeft") { e.preventDefault(); this.go(this.index - 1); }
      else if (e.key === " ") { e.preventDefault(); this.togglePlay(); }
    };
    document.addEventListener("keydown", this._keys);
    document.activeElement?.blur?.();
    this._setControls(false);
    this._load(code, inputs);
  }

  async _load(code, inputs) {
    let trace;
    try {
      trace = await python.call("trace", code, inputs, this.project ? JSON.stringify(this.project) : "");
    } catch (err) {
      trace = { failed: "The program couldn't be traced. " + err.message };
    }
    this.tracing = false;
    if (!this.modal.isConnected) return;
    if (trace && trace.interrupted) {
      trace = { failed: trace.interrupted === "timeout"
        ? "The program took longer than 20 seconds (maybe an endless loop?)." : "Stopped." };
    }
    this.trace = trace;
    if (trace.failed || !trace.steps?.length) {
      let message = trace.failed || "There's nothing to step through.";
      if (trace.error) {
        message = this._errorText(trace.error);
        this._markLines(null, null, trace.error.line);
        this.output.textContent = (trace.error.traceback || "") + (trace.error.guide ? "\n" + trace.error.guide : "");
      }
      this.info.textContent = "⚠️ " + message;
      return;
    }
    this.slider.max = String(trace.steps.length - 1);
    this._setControls(true);
    this.go(0);
    this.buttons.next.focus({ preventScroll: true });      // the code editor behind keeps no keys
  }

  _setControls(enabled) {
    for (const b of Object.values(this.buttons)) b.disabled = !enabled;
    this.slider.disabled = !enabled;
  }

  _button(name) {
    const last = (this.trace?.steps?.length || 1) - 1;
    if (name === "first") this.go(0);
    else if (name === "back") this.go(this.index - 1);
    else if (name === "next") this.go(this.index + 1);
    else if (name === "last") this.go(last);
    else if (name === "play") this.togglePlay();
  }

  _errorText(error) {
    let text = `${error.type}: ${error.message}`;
    if (error.line) text += ` (line ${error.line})`;
    return text + (error.tip ? `\n💡 ${error.tip}` : "");
  }

  // ----- moving through the steps ---------------------------------------------

  go(index) {
    const steps = this.trace?.steps;
    if (!steps?.length) return;
    index = Math.max(0, Math.min(index, steps.length - 1));
    this.index = index;
    this.slider.value = String(index);
    const step = steps[index];
    const previous = index > 0 ? steps[index - 1] : null;
    const last = index === steps.length - 1;

    this.count.textContent = `Step ${index + 1} of ${steps.length}`;
    this.buttons.first.disabled = this.buttons.back.disabled = index === 0;
    this.buttons.next.disabled = this.buttons.last.disabled = last;
    if (last && this.timer) this.togglePlay();

    const error = last ? this.trace.error : null;
    this._markLines(step.line, previous?.line, error?.line);
    this._showVars(step, previous);

    let output = this.trace.output.slice(0, step.out);
    this.output.textContent = output;
    if (error && error.traceback) {
      // Python's own error message, then how to read it and what it means.
      const err = document.createElement("span");
      err.className = "out-error";
      err.textContent = "\n" + error.traceback.replace(/\n+$/, "") + "\n\n";
      const guide = document.createElement("span");
      guide.className = "out-explain";
      guide.textContent = error.guide || "";
      this.output.append(err, guide);
      this.output.scrollTop = err.offsetTop - this.output.offsetTop;
    } else {
      this.output.scrollTop = this.output.scrollHeight;
    }
    this.info.textContent = this._describe(step, last);
  }

  _describe(step, last) {
    const frame = step.stack[step.stack.length - 1];
    const where = frame ? frame.name : "";
    let text;
    if (step.event === "call") {
      const args = Object.entries(frame.vars).map(([k, v]) => `${k} = ${v[0]}`).join(", ");
      text = `📞 Calling ${where.slice(0, -2)}(${args})`;
    } else if (step.event === "return") {
      text = `↩️ ${where} is finished and gives back: ${step.value}`;
    } else if (step.event === "end") {
      text = "✅ The program has finished. These are the final values.";
    } else {
      text = `Line ${step.line} runs next` + (where !== "main program" ? ` (inside ${where})` : "") + ".";
    }
    if (last && step.event !== "end") {
      const t = this.trace;
      if (t.error) text += "\n❌ The program stopped here with an error: " + this._errorText(t.error);
      else if (t.truncated) text += `\n⏸ Stopped after ${t.max_steps} steps. That's a lot! Is there an endless loop?`;
      if (t.needs_input) text += "\n⌨️ The program wanted more input than you typed in. Close this and try again.";
    }
    return text;
  }

  _markLines(next, ran, errorLine) {
    for (const row of this.codeBox.children) {
      const n = Number(row.dataset.line);
      row.classList.toggle("ran", n === ran && n !== next);
      row.classList.toggle("next", n === next);
      row.classList.toggle("error", n === errorLine);
    }
    const target = this.codeBox.querySelector(`[data-line="${next || errorLine}"]`);
    if (target) {
      const box = this.codeBox;
      const top = target.offsetTop - box.offsetTop;
      if (top < box.scrollTop || top + target.offsetHeight > box.scrollTop + box.clientHeight) {
        box.scrollTop = Math.max(0, top - box.clientHeight / 3);
      }
    }
  }

  _showVars(step, previous) {
    const before = {};
    for (const frame of previous?.stack || []) before[frame.name] = frame.vars;
    let html = `<table><thead><tr><th>Variable</th><th>Value</th><th>Type</th></tr></thead><tbody>`;
    step.stack.forEach((frame, depth) => {
      const indent = "&nbsp;&nbsp;&nbsp;".repeat(depth);
      html += `<tr class="frame"><td colspan="3">${indent}${depth === 0 ? "📄" : "📦"} ${escapeHtml(frame.name)}</td></tr>`;
      const old = before[frame.name] || {};
      const names = Object.keys(frame.vars);
      if (!names.length) html += `<tr class="empty"><td colspan="3">${indent}&nbsp;&nbsp;&nbsp;(no variables yet)</td></tr>`;
      for (const name of names) {
        const [value, type] = frame.vars[name];
        const isNew = !(name in old);
        const changed = isNew || old[name][0] !== value;
        const title = changed ? (isNew ? "New" : `Changed (was ${old[name][0]})`) : "";
        html += `<tr class="${changed ? "changed" : ""}" title="${escapeHtml(title)}">
          <td>${indent}&nbsp;&nbsp;&nbsp;${escapeHtml(name)}</td><td>${escapeHtml(value)}</td><td>${escapeHtml(type)}</td></tr>`;
      }
    });
    this.vars.innerHTML = html + "</tbody></table>";
  }

  // ----- play ----------------------------------------------------------------------

  togglePlay() {
    const steps = this.trace?.steps;
    if (!steps?.length) return;
    if (this.timer) {
      clearInterval(this.timer);
      this.timer = 0;
      this.buttons.play.textContent = "▶ Play";
    } else {
      if (this.index >= steps.length - 1) this.go(0);
      this.timer = setInterval(() => this.go(this.index + 1), PLAY_INTERVAL_MS);
      this.buttons.play.textContent = "⏸ Pause";
    }
  }

  _closed() {
    clearInterval(this.timer);
    this.timer = 0;
    document.removeEventListener("keydown", this._keys);
    if (this.tracing) python.stop();
  }
}
