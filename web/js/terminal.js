// The Terminal screen: Python line by line, with pip install / uninstall / list.
// Mirrors app/terminal_window.py.

import { python } from "./python.js";

export class TerminalScreen {
  constructor(view, { Output, askForInputs }) {
    this.askForInputs = askForInputs;
    view.innerHTML = `
      <section class="terminal-screen">
        <div class="pane output-pane"></div>
        <form class="terminal-line" autocomplete="off">
          <span class="terminal-prompt">&gt;&gt;&gt;</span>
          <input class="terminal-input" enterkeyhint="send" autocapitalize="off" autocorrect="off" spellcheck="false"
            placeholder="Type Python, or help">
          <button type="submit">Enter</button>
          <button type="button" class="terminal-stop" hidden>Stop</button>
        </form>
      </section>`;
    const find = (s) => view.querySelector(s);
    this.output = new Output(find(".output-pane"));
    this.entry = find(".terminal-input");
    this.prompt = find(".terminal-prompt");
    this.stop = find(".terminal-stop");
    this.history = [];
    this.at = 0;
    this.busy = false;
    find("form.terminal-line").onsubmit = (e) => { e.preventDefault(); this.enter(); };
    this.stop.onclick = () => python.stop();
    this.entry.onkeydown = (e) => {
      if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
      e.preventDefault();
      this.at = Math.max(0, Math.min(this.history.length, this.at + (e.key === "ArrowUp" ? -1 : 1)));
      this.entry.value = this.history[this.at] ?? "";
    };
    this.output.write("Type help to see what works here.\n", "info");
  }

  async enter() {
    if (this.busy || python.isBusy()) return;
    const line = this.entry.value;
    this.entry.value = "";
    if (line.trim()) this.history.push(line);
    this.at = this.history.length;
    this.output.write(`${this.prompt.textContent} ${line}\n`, "input");
    this.busy = true;
    try {
      await this.run(line);
    } catch (err) {
      this.output.write(`${err.message}\n`, "error");
    }
    this.busy = false;
  }

  async run(line) {
    const top = this.prompt.textContent === ">>>";
    const { command, name, help } = top ? await python.packages("command", line) : { command: "python" };
    if (command === "help") this.output.write(help, "info");
    else if (command === "clear") this.output.clear();
    else if (command === "list") {
      const list = await python.packages("list");
      this.output.write(list.map((p) => `${p.name} ${p.version}\n`).join("") || "Nothing installed yet.\n");
    } else if (command === "install") {
      this.output.write(`Installing ${name}…\n`, "info");
      if (await python.packages("install", name)) this.output.write("Done.\n", "info");
    } else if (command === "uninstall") {
      await python.packages("remove", name);
      this.output.write("Removed. Restarting Python (variables are forgotten)…\n", "info");
      await python.restart();
      this.output.write("Ready.\n", "info");
    } else {
      await this.runPython(line);
    }
  }

  async runPython(line) {
    let inputs = [];
    if (!python.liveInput && /\binput\s*\(/.test(line)) {
      inputs = await this.askForInputs([]);
      if (inputs === null) return;
    }
    this.stop.hidden = false;
    const reply = await python.terminal(line, {
      inputs,
      onOutput: (text, kind) => this.output.write(text, kind),
      onNeedInput: () => this.output.setInputEnabled(true),
    });
    this.output.setInputEnabled(false);
    this.stop.hidden = true;
    if (reply.reason) this.output.write("\n■ Stopped.\n", "info");
    this.prompt.textContent = reply.more ? "..." : ">>>";
    this.entry.focus();
  }

  leave() {
    if (python.isBusy()) python.stop();
  }
}
