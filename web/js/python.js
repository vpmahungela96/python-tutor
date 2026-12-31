// The page's connection to Python running in worker.js.
//
//   await python.start(onProgress)    -> course data (packs, reference)
//   await python.call("check", key, variant, code)
//   await python.quickCall("live_check", code)   -> null while Python is busy; never interrupts anything
//   await python.run(code, {onOutput, onNeedInput, inputs, timeLimit})  -> "done" | "error" | "stopped" | "timeout"
//   await python.previewImport(name, bytes)  -> what's in a .pypack/.toml file (then call "install_pending")
//   await python.packages(action, name)   search / list / lookup / install / remove packages
//   await python.terminal(line, handlers)   one terminal line -> {more, reason}
//   python.restart()                  start a fresh Python (forgets removed packages)
//   python.sendInput(text)            answer an input() the program is waiting on
//   python.stop()                     stop the running program
//
// Live input() and a gentle Stop need the page to be "cross-origin isolated"
// (sw.js arranges that). Without it, input() takes answers typed in advance,
// and Stop restarts Python.

const encoder = new TextEncoder();
const RUN_TIME_LIMIT_S = 30;     // like the desktop app: restarts whenever the learner types input
const CHECK_TIME_LIMIT_S = 20;
const TRACE_TIME_LIMIT_S = 20;   // like the desktop app's 👣 Step

// The Android app (android/) runs Python natively instead of in worker.js. This
// stands in for the Worker: same messages, sent through window.AndroidPython.
const android = globalThis.window?.AndroidPython || null;

class AndroidWorker {
  constructor() {
    window.__nativeMessage = (text) => this.onmessage?.({ data: JSON.parse(text) });
  }
  postMessage(message) {
    if (message.type === "import") {
      let binary = "";
      for (const byte of new Uint8Array(message.bytes)) binary += String.fromCharCode(byte);
      message = { ...message, bytes: btoa(binary) };
    }
    android.post(JSON.stringify(message));
  }
  terminate() {
    window.__nativeMessage = null;
    android.terminate();
  }
}

// A WebView can't download blob: links, so the app writes the file itself.
if (android) {
  const click = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () {
    if (!this.download || !this.href.startsWith("blob:")) return click.call(this);
    const name = this.download;
    fetch(this.href).then((r) => r.text()).then((text) => android.save(name, text));
  };
}

class PythonWorker {
  constructor() {
    this.worker = null;
    this.ready = null;
    this.data = null;
    this.pending = new Map();
    this.nextId = 1;
    this.shared = null;
    this.busy = null;            // {id, reason, timer, timeLimit}
    this.onProgress = () => {};
    this.onLoading = () => {};   // (text) while a library downloads, then (null)
    this.handlers = {};
  }

  get liveInput() {
    return android !== null || this.shared !== null;
  }

  start(onProgress) {
    if (onProgress) this.onProgress = onProgress;
    if (this.ready) return this.ready;
    const isolated = self.crossOriginIsolated && typeof SharedArrayBuffer !== "undefined";
    this.shared = isolated ? {
      control: new SharedArrayBuffer(8),
      data: new SharedArrayBuffer(64 * 1024),
      interrupt: new SharedArrayBuffer(1),
    } : null;
    this.views = isolated ? {
      control: new Int32Array(this.shared.control),
      data: new Uint8Array(this.shared.data),
      interrupt: new Uint8Array(this.shared.interrupt),
    } : null;
    this.worker = android ? new AndroidWorker()
      : new Worker(new URL("../worker.js", import.meta.url), { type: "module" });
    this.ready = new Promise((resolve, reject) => {
      this.worker.onmessage = (e) => this._message(e.data, resolve, reject);
      this.worker.onerror = (e) => reject(new Error(e.message || "Python could not start."));
    });
    this.worker.postMessage({ type: "init", shared: this.shared });
    return this.ready;
  }

  _message(msg, resolveReady, rejectReady) {
    switch (msg.type) {
      case "progress": this.onProgress(msg.text); break;
      case "ready": this.data = msg.data; resolveReady(msg.data); break;
      case "out": this.handlers.onOutput?.(msg.text, msg.kind); break;
      case "files": this.handlers.onFiles?.(msg.files); break;      // written by the program
      case "loading":                      // downloading NumPy or matplotlib: not part of the time limit
        if (this.busy) clearTimeout(this.busy.timer);
        this.onLoading(msg.text);
        break;
      case "loaded":
        this._restartTimer();
        this.onLoading(null);
        break;
      case "need-input":
        this._restartTimer();
        this.handlers.onNeedInput?.();
        break;
      case "result":
      case "failed": {
        if (!this.pending.has(msg.id)) { if (msg.type === "failed") rejectReady(new Error(msg.message)); break; }
        const { resolve, reject, quick } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (quick) {                       // a quick call never owns the busy state
          if (msg.type === "failed") reject(new Error(msg.message));
          else resolve({ reason: null, value: msg.value });
          break;
        }
        const reason = this.busy && this.busy.id === msg.id ? this.busy.reason : null;
        this._finish();
        if (msg.type === "failed") reject(new Error(msg.message));
        else resolve(reason ? { reason, value: msg.value } : { reason: null, value: msg.value });
        break;
      }
    }
  }

  _send(payload, timeLimit) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.busy = { id, reason: null, timer: null, timeLimit };
      this._restartTimer();
      this.worker.postMessage({ ...payload, id });
    });
  }

  _restartTimer() {
    if (!this.busy) return;
    clearTimeout(this.busy.timer);
    if (this.busy.timeLimit) {
      this.busy.timer = setTimeout(() => this._interrupt("timeout"), this.busy.timeLimit * 1000);
    }
  }

  _finish() {
    if (this.busy) clearTimeout(this.busy.timer);
    this.busy = null;
    this.handlers = {};
  }

  isBusy() {
    return this.busy !== null;
  }

  async call(fn, ...args) {
    await this.ready;
    const limit = fn === "check" ? CHECK_TIME_LIMIT_S : fn === "trace" ? TRACE_TIME_LIMIT_S : 0;
    const { reason, value } = await this._send({ type: "call", fn, args }, limit);
    if (reason) return { interrupted: reason };
    return value;
  }

  // For small, fast calls (the live underline): skipped while a program runs, and
  // not counted as busy, so Run and Check are never held up or confused by it.
  async quickCall(fn, ...args) {
    if (!this.data || this.busy) return null;
    await this.ready;
    if (this.busy) return null;
    const id = this.nextId++;
    const { value } = await new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject, quick: true });
      this.worker.postMessage({ type: "call", fn, args, id });
    });
    return value;
  }

  // Like quickCall, these never own the busy state: an install may take a while.
  async packages(action, name = "") {
    await this.ready;
    const id = this.nextId++;
    const { value } = await new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject, quick: true });
      this.worker.postMessage({ type: "packages", action, name, id });
    });
    return value;
  }

  restart() {
    this._restart();
    return this.ready;
  }

  async terminal(line, handlers = {}) {
    await this.ready;
    this.handlers = handlers;
    const { reason, value } = await this._send({ type: "terminal", line, inputs: handlers.inputs || [] }, 0);
    return { reason, more: Boolean(value?.more) };
  }

  async run(code, handlers = {}) {
    await this.ready;
    this.handlers = handlers;
    const { reason, value } = await this._send(
      { type: "run", code, inputs: handlers.inputs || [], project: handlers.project || null },
      handlers.timeLimit ?? RUN_TIME_LIMIT_S);
    return reason || value;
  }

  async previewImport(name, bytes) {
    await this.ready;
    const { value } = await this._send({ type: "import", name, bytes }, 0);
    return value;
  }

  sendInput(text) {
    if (android) {
      android.input(text);
      this._restartTimer();
      return;
    }
    if (!this.views) return;
    const bytes = encoder.encode(text).slice(0, this.views.data.length);
    this.views.data.set(bytes);
    Atomics.store(this.views.control, 1, bytes.length);
    Atomics.store(this.views.control, 0, 1);
    Atomics.notify(this.views.control, 0);
    this._restartTimer();
  }

  stop() {
    this._interrupt("stopped");
  }

  _interrupt(reason) {
    if (!this.busy) return;
    this.busy.reason = reason;
    if (this.views || android) {
      if (android) android.interrupt();
      else {
        this.views.interrupt[0] = 2;                      // raises KeyboardInterrupt in Python
        Atomics.store(this.views.control, 0, 2);          // wakes a program waiting on input()
        Atomics.notify(this.views.control, 0);
      }
      const id = this.busy.id;
      setTimeout(() => { if (this.busy && this.busy.id === id) this._restart(); }, 2000);
    } else {
      this._restart();
    }
  }

  _restart() {
    // Last resort: throw this Python away and start a fresh one.
    const busy = this.busy;
    this.worker.terminate();
    for (const [id, { resolve }] of this.pending) {
      resolve({ reason: (busy && busy.id === id && busy.reason) || "stopped", value: null });
    }
    this.pending.clear();
    this._finish();
    this.ready = null;
    this.start();
  }
}

export const python = new PythonWorker();
