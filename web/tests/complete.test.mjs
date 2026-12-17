// Checks the web app's suggestions (web/js/complete.js) match the desktop
// app's (completion.py) for every lesson's code at every cursor position.
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { suggest } from "../js/complete.js";

const tool = fileURLToPath(new URL("../../tools/complete_cases.py", import.meta.url));
const python = process.env.PYTHON || "python";
const cases = JSON.parse(execFileSync(python, [tool], { encoding: "utf-8", maxBuffer: 1 << 30 }));
let different = 0;
for (const [code, pos, forced, prefix, items] of cases) {
  const [p, got] = suggest(code, pos, forced);
  const gotList = got.map((s) => [s.text, s.kind, s.detail, s.call]);
  if (p !== prefix || JSON.stringify(gotList) !== JSON.stringify(items)) {
    if (different++ < 5) {
      console.log("DIFFERENT at", JSON.stringify(code.slice(Math.max(0, pos - 40), pos)), "forced", forced);
      console.log("  python:", prefix, JSON.stringify(items.map((i) => i[0])));
      console.log("  web:   ", p, JSON.stringify(gotList.map((i) => i[0])));
    }
  }
}
const shown = cases.filter((c) => c[4].length).length;
console.log(`${cases.length} cases (${shown} with suggestions), ${different} different`);
if (different) process.exit(1);
console.log("ALL OK");
