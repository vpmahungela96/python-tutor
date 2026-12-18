// Runs Python (Pyodide) in the background so the page never freezes,
// even if the learner's program loops forever.
//
// Messages from the page:
//   {type: "init", shared}                    shared = {control, data, interrupt} SharedArrayBuffers, or null
//   {type: "call", id, fn, args}              call a function in web_bridge.py, reply {type: "result"}
//   {type: "run", id, code, inputs}           run learner code; output arrives as {type: "out"}
//   {type: "import", id, name, bytes}         check a .pypack/.toml file, reply with what's in it
// Code that imports NumPy or matplotlib gets them first ({type: "loading"} / {type: "loaded"}
// tell the page, so the download doesn't count towards the time limit).
// Imported packs live in /packs, saved in IndexedDB so they survive reloads.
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
import os
os.environ["MPLBACKEND"] = "Agg"      # no screen in here: graphs are saved to files
import web_bridge
`);
  await mountPacks();
  bridge = pyodide.pyimport("web_bridge");
  return JSON.parse(bridge.load());
}

// ----- imported packs: /packs, kept in IndexedDB ---------------------------------

let packsSaved = false;     // false: IndexedDB not available, imports last for this visit only

function syncPacks(populate) {
  if (!packsSaved) return Promise.resolve();
  return new Promise((resolve) => pyodide.FS.syncfs(populate, (err) => {
    if (err) console.warn("Could not sync imported lessons:", err);
    resolve();
  }));
}

async function mountPacks() {
  pyodide.FS.mkdirTree("/packs");
  try {
    pyodide.FS.mount(pyodide.FS.filesystems.IDBFS, {}, "/packs");
    packsSaved = true;
    await syncPacks(true);
  } catch (err) {
    console.warn("Imported lessons can't be saved in this browser:", err);
  }
}

function previewFile(name, bytes) {
  const dir = "/tmp/import";
  pyodide.FS.mkdirTree(dir);
  for (const old of pyodide.FS.readdir(dir)) {
    if (old !== "." && old !== "..") pyodide.FS.unlink(`${dir}/${old}`);
  }
  const safe = String(name).replace(/[^\w.\- ]/g, "_").slice(-100) || "lessons";
  const path = `${dir}/${safe}`;
  pyodide.FS.writeFile(path, new Uint8Array(bytes));
  return bridge.preview(path);
}

// The libraries that are downloaded only when code needs them, by the name code imports.
const ON_DEMAND = { numpy: "numpy", matplotlib: "matplotlib", mpl_toolkits: "matplotlib" };

async function loadImports(code) {
  if (typeof code !== "string" || !/\b(numpy|matplotlib|mpl_toolkits)\b/.test(code)) return;
  let names = [];
  try {
    const found = pyodide.pyimport("pyodide.code").find_imports(code);
    names = found.toJs();
    found.destroy();
  } catch { return; }      // not valid Python: running it will show the error
  const wanted = [...new Set(names.map((n) => ON_DEMAND[n]).filter((p) => p && !pyodide.loadedPackages[p]))];
  if (!wanted.length) return;
  postMessage({ type: "loading", text: `Getting ${wanted.join(" and ")} ready… The first time, this downloads it.` });
  try {
    await pyodide.loadPackage(wanted, { messageCallback: () => {}, errorCallback: (m) => console.warn(m) });
    // The first import is slow (matplotlib sets up its fonts): do it now, outside the time limit.
    pyodide.runPython(wanted.map((p) => (p === "matplotlib" ? "import matplotlib.pyplot" : `import ${p}`)).join("\n"));
  } finally {
    postMessage({ type: "loaded" });
  }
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
      if (msg.fn === "check") await loadImports(msg.args[2]);
      else if (msg.fn === "trace") await loadImports(msg.args[0]);
      const value = bridge[msg.fn](...msg.args);
      if (msg.fn === "install_pending" || msg.fn === "remove") await syncPacks(false);
      postMessage({ type: "result", id: msg.id, value: JSON.parse(value) });
    } else if (msg.type === "import") {
      postMessage({ type: "result", id: msg.id, value: JSON.parse(previewFile(msg.name, msg.bytes)) });
    } else if (msg.type === "run") {
      if (shared) shared.interrupt[0] = 0;
      queuedInputs = [...(msg.inputs || [])];
      await loadImports(msg.code);
      const status = bridge.run(msg.code, send, readLine);
      postMessage({ type: "result", id: msg.id, value: status });
    }
  } catch (err) {
    postMessage({ type: "failed", id: msg.id, message: String(err && err.message || err) });
  }
};
