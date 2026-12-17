// Tests the Python side of the web app in Node: loads the built site's Pyodide
// and python.zip, then checks every lesson's own solution passes.
//   node web/tests/bridge.test.mjs        (after python tools/build_web.py)
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const site = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../site");
const { loadPyodide } = await import(path.join(site, "pyodide/pyodide.mjs").replace(/\\/g, "/").replace(/^([A-Z]):/, "file:///$1:"));
const pyodide = await loadPyodide({ indexURL: path.join(site, "pyodide") + path.sep });
pyodide.FS.mkdirTree("/tutor");
pyodide.unpackArchive(new Uint8Array(readFileSync(path.join(site, "python.zip"))), "zip", { extractDir: "/tutor" });
pyodide.registerJsModule("tutor_js", { sleep: () => {} });
pyodide.runPython(`import sys; sys.path.insert(0, "/tutor"); import web_bridge`);
const bridge = pyodide.pyimport("web_bridge");

let failures = 0;
const fail = (msg) => { failures++; console.log("FAIL", msg); };
const course = JSON.parse(bridge.load());
if (course.errors.length) fail("load errors: " + course.errors.join("; "));
let checked = 0;
for (const pack of course.packs) for (const unit of pack.units) for (const lesson of unit.lessons) {
  lesson.variants.forEach((v, i) => {
    if (lesson.kind === "quiz") return;
    if (lesson.kind === "predict") {
      const r = JSON.parse(bridge.check_guess(lesson.key, i, v.expected));
      if (!r.ok) fail(`${lesson.key} v${i}: prediction of expected output rejected`);
      checked++;
      return;
    }
    const code = lesson.kind === "order" ? v.order_lines.join("\n") + "\n" : v.solution;
    if (!code) return;
    const r = JSON.parse(bridge.check(lesson.key, i, code));
    if (!r.passed) fail(`${lesson.key} v${i}: solution failed: ${r.summary} ${JSON.stringify(r.details)}`);
    checked++;
    if (lesson.kind !== "order" && v.starter_code.trim() !== v.solution.trim()) {
      const bad = JSON.parse(bridge.check(lesson.key, i, v.starter_code));
      if (bad.passed) fail(`${lesson.key} v${i}: starter code passes`);
    }
  });
}
console.log(`checked ${checked} solutions in ${course.packs.length} pack(s), ${course.reference.length} reference entries`);

// A wrong answer gets a comparison table; an error gets a friendly tip and line.
const first = course.packs[0].units[0].lessons.find((l) => l.kind === "code");
const wrong = JSON.parse(bridge.check(first.key, 0, 'print("hello world")\n'));
console.log("wrong answer ->", wrong.summary, "| comparison parts:", (wrong.comparison_parts || []).length);
if (wrong.passed || !wrong.comparison_parts) fail("wrong answer not compared");
const err = JSON.parse(bridge.check(first.key, 0, 'print(nme)\n'));
console.log("error ->", err.summary, "|", err.error, "| line", err.error_line, "| tip:", err.tip);
if (err.error_line !== 1 || !err.tip) fail("error not explained");
const shown = (err.error_parts || []).map(([t]) => t).join("");
console.log(shown);
if (!shown.includes('File "your code", line 1') || !shown.includes("NameError: name 'nme' is not defined")
    || !(shown.indexOf("NameError: name") < shown.indexOf("How to read this"))
    || !(shown.indexOf("How to read this") < shown.indexOf("In simple English"))) fail("Python's message not shown before the explanation");

// Running with input and output.
const out = [];
const inputs = ["Ana"];
const status = bridge.run('name = input("Name? ")\nprint(f"Hi {name}!")\nprint(1/0)\n',
  (text, kind) => out.push([kind, text]), () => inputs.shift() ?? null);
console.log("run status:", status);
console.log(out.map(([k, t]) => `[${k}] ${JSON.stringify(t)}`).join("\n"));
if (status !== "error" || !out.some(([k]) => k === "explain") || !out.some(([k, t]) => k === "line:3")) fail("run output");
const sol = JSON.parse(bridge.solution_lines(first.key, 0));
console.log("solution lines:", JSON.stringify(sol));
console.log(failures ? `${failures} FAILURE(S)` : "ALL OK");
process.exit(failures ? 1 : 0);
