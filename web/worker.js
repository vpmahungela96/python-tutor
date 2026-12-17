// Runs Python (Pyodide) in the background so the page never freezes,
// even if the learner's program loops forever.
//
// Messages from the page:
//   {type: "init", shared}                    shared = {control, data, interrupt} SharedArrayBuffers, or null
//   {type: "call", id, fn, args}              call a function in web_bridge.py, reply {type: "result"}
//   {type: "run", id, code, inputs}           run learner code; output arrives as {type: "out"}
// While a program waits on input() the worker posts {type: "need-input"} and
// sleeps until the page writes the typed line into the shared buffer.

import { loadPyodide } from "./pyodide/pyodide.mjs";

let pyodide = null;
let bridge = null;
let shared = null;          // {control: Int32Array, data: Uint8Array, interrupt: Uint8Array}
let queuedInputs = [];      // used when the browser can't share memory (no live input)

const decoder = new TextDecoder();

function readLine() {
  if (!shared) {
    return queuedInputs.length ? queuedInputs.shift() : null;
  }
  Atomics.store(shared.control, 0, 0);
  postMessage({ type: "need-input" });
  Atomics.wait(shared.control, 0, 0);
  const state = Atomics.load(shared.control, 0);
  if (state === 2) return null;                       // stopped while waiting
  const length = Atomics.load(shared.control, 1);
  return decoder.decode(shared.data.slice(0, length));
}

function sleep(ms) {
  // time.sleep(): wait without burning the CPU, and let Stop interrupt it.
  const end = performance.now() + ms;
  const waiter = shared ? new Int32Array(new SharedArrayBuffer(4)) : null;
  while (performance.now() < end) {
    const step = Math.min(50, end - performance.now());
    if (waiter) Atomics.wait(waiter, 0, 0, step);
    else { const t = performance.now() + step; while (performance.now() < t) { /* busy wait */ } }
    pyodide.checkInterrupt();
  }
}

async function init(sharedBuffers) {
  if (sharedBuffers) {
    shared = {
      control: new Int32Array(sharedBuffers.control),
      data: new Uint8Array(sharedBuffers.data),
      interrupt: new Uint8Array(sharedBuffers.interrupt),
    };
  }
  postMessage({ type: "progress", text: "Starting Python…" });
  pyodide = await loadPyodide({ indexURL: new URL("./pyodide/", import.meta.url).href });
  if (shared) pyodide.setInterruptBuffer(shared.interrupt);

  postMessage({ type: "progress", text: "Loading lessons…" });
  const zip = await (await fetch(new URL("./python.zip", import.meta.url))).arrayBuffer();
  pyodide.FS.mkdirTree("/tutor");
  pyodide.unpackArchive(zip, "zip", { extractDir: "/tutor" });
  pyodide.registerJsModule("tutor_js", { sleep });
  pyodide.runPython(`
import sys, time
sys.path.insert(0, "/tutor")
import tutor_js
time.sleep = lambda seconds: tutor_js.sleep(max(0, seconds) * 1000)
import web_bridge
`);
  bridge = pyodide.pyimport("web_bridge");
  return JSON.parse(bridge.load());
}

function send(text, kind) {
  postMessage({ type: "out", text, kind });
}

self.onmessage = async (event) => {
  const msg = event.data;
  try {
    if (msg.type === "init") {
      const data = await init(msg.shared);
      postMessage({ type: "ready", data });
    } else if (msg.type === "call") {
      if (shared) shared.interrupt[0] = 0;
      const value = bridge[msg.fn](...msg.args);
      postMessage({ type: "result", id: msg.id, value: JSON.parse(value) });
    } else if (msg.type === "run") {
      if (shared) shared.interrupt[0] = 0;
      queuedInputs = [...(msg.inputs || [])];
      const status = bridge.run(msg.code, send, readLine);
      postMessage({ type: "result", id: msg.id, value: status });
    }
  } catch (err) {
    postMessage({ type: "failed", id: msg.id, message: String(err && err.message || err) });
  }
};
