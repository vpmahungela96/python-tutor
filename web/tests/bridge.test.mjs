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
pyodide.FS.mkdirTree("/packs");          // the page keeps this in IndexedDB
pyodide.registerJsModule("tutor_js", { sleep: () => {} });
pyodide.runPython(`import sys; sys.path.insert(0, "/tutor"); import web_bridge`);
const bridge = pyodide.pyimport("web_bridge");
// The libraries the site downloads on demand (worker.js loads them when code imports them).
await pyodide.loadPackage(["numpy", "matplotlib"], { messageCallback: () => {} });
pyodide.runPython(`import os; os.environ["MPLBACKEND"] = "Agg"`);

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

// 👣 Step: every line, the variables, a function call, output and an error at the end.
const tr = JSON.parse(bridge.trace('def double(n):\n    return n * 2\n\nname = input()\nx = double(3)\nprint(name, x)\nprint(1/0)\n', ["Ana"]));
console.log("trace:", tr.steps.length, "steps; lines", tr.steps.map((s) => s.line ?? s.event).join(","),
  "| output", JSON.stringify(tr.output), "| error", tr.error?.type, "line", tr.error?.line);
const lastVars = tr.steps[tr.steps.length - 1].stack[0].vars;
if (!tr.steps.some((s) => s.event === "call") || !tr.steps.some((s) => s.event === "return" && s.value === "6")) fail("trace: no call/return");
if (lastVars.x?.[0] !== "6" || lastVars.name?.[0] !== "'Ana'" || tr.output !== "Ana\nAna 6\n") fail("trace: variables/output " + JSON.stringify(lastVars));
if (tr.error?.type !== "ZeroDivisionError" || tr.error.line !== 7 || !tr.error.guide || !tr.error.tip) fail("trace: error not explained");
const endless = JSON.parse(bridge.trace("while True:\n    pass\n", []));
if (!endless.truncated || endless.steps.length !== endless.max_steps) fail("trace: endless loop not stopped");
const badTrace = JSON.parse(bridge.trace("print('hi'\n", []));
if (badTrace.steps.length || badTrace.error?.type !== "SyntaxError") fail("trace: syntax error");
if (JSON.parse(bridge.trace("x = input()\n", [])).needs_input !== true) fail("trace: missing input not noticed");
pyodide.runPython("import builtins, sys; assert builtins.input is not None and sys.gettrace() is None");

// The live underline: compiles, never runs.
if (bridge.live_check('print("hi")\nx = 1\n') !== "null") fail("live check: good code underlined");
const live = JSON.parse(bridge.live_check('x = 1\nif x > 3\n    print("big")\n'));
console.log("live check:", JSON.stringify({ ...live, guide: live.guide.slice(0, 60) + "…" }));
if (live.line !== 2 || live.end <= live.start || !live.python_says.includes("SyntaxError") || !live.guide.includes("underlined")) fail("live check: missing colon");
if (bridge.live_check('import os\nos.remove("x")\nprint(1/0)\n') !== "null") fail("live check ran the code?");

// Help for the word under the mouse (the same text as the desktop app's hover help).
const helpCode = 'name = input("Who? ")\nprint(name.upper())\n# print in a comment\n';
const helpAt = (word, nth = 0) => {
  let at = -1;
  for (let i = 0; i <= nth; i++) at = helpCode.indexOf(word, at + 1);
  return JSON.parse(bridge.describe(helpCode, at + 1));
};
console.log("describe print:", JSON.stringify(helpAt("print")));
if (!helpAt("print")?.includes("Example:")) fail("describe: print");
if (!helpAt("name", 1)?.includes("first made on line 1")) fail("describe: your variable");
if (!helpAt("upper")?.includes("upper")) fail("describe: method");
if (helpAt("print", 1) !== null) fail("describe: word in a comment");
if (helpAt("Who") !== null) fail("describe: word in a string");
// Positions count characters, as in Python: an emoji before the word mustn't shift it.
if (!JSON.parse(bridge.describe('s = "😀"; print(s)', 11))?.includes("print")) fail("describe after an emoji");

// Importing and removing a lesson pack, and a single lesson, like the desktop app.
pyodide.FS.mkdirTree("/tmp/import");
pyodide.FS.writeFile("/tmp/import/loops_extra.pypack", new Uint8Array(readFileSync(path.join(site, "../examples/loops_extra.pypack"))));
const pv = JSON.parse(bridge.preview("/tmp/import/loops_extra.pypack"));
console.log("preview:", JSON.stringify(pv));
if (!pv.ok || pv.kind !== "pack" || pv.lessons < 1) fail("pack preview");
const afterImport = JSON.parse(bridge.install_pending());
const imported = afterImport.packs.find((p) => !p.builtin);
if (!imported || afterImport.packs.length !== course.packs.length + 1) fail("pack not installed");
else {
  const l = imported.units[0].lessons[0];
  const r = JSON.parse(bridge.check(l.key, 0, l.variants[0].solution));
  if (!r.passed) fail("imported lesson's solution fails");
  console.log("imported:", imported.name, imported.units.flatMap((u) => u.lessons).length, "lesson(s); first solution passes");
}
pyodide.FS.writeFile("/tmp/import/one.toml", readFileSync(path.join(site, "../examples/loops_extra/lessons/01_count.toml")));
const one = JSON.parse(bridge.preview("/tmp/import/one.toml"));
if (!one.ok || one.kind !== "lesson") fail("single lesson preview " + JSON.stringify(one));
const withMine = JSON.parse(bridge.install_pending());
if (!withMine.packs.some((p) => p.id === "my-lessons")) fail("My lessons not created");
pyodide.FS.writeFile("/tmp/import/bad.toml", "title = 3\n");
const bad = JSON.parse(bridge.preview("/tmp/import/bad.toml"));
console.log("bad file problems:", JSON.stringify(bad.problems));
if (bad.ok || !bad.problems.length) fail("bad lesson accepted");
const afterRemove = JSON.parse(bridge.remove(imported.id));
if (afterRemove.packs.some((p) => p.id === imported.id)) fail("pack not removed");
if (JSON.parse(bridge.remove("core")).packs[0].id !== "core") fail("built-in course removed");

console.log(failures ? `${failures} FAILURE(S)` : "ALL OK");
process.exit(failures ? 1 : 0);
