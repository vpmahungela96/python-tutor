// Auto-closing brackets and quotes in the web editor (same rules as app/editor.py).
//   node web/tests/pairs.test.mjs
import { typePair, isEmptyPair } from "../js/pairs.js";

let failures = 0;
// Type each character of `keys` into `start` (| marks the cursor, [..] a selection) and compare.
function typed(start, keys, expected) {
  let value = start.replace(/[|[\]]/g, "");
  let a = start.indexOf("[") >= 0 ? start.indexOf("[") : start.indexOf("|");
  let b = start.indexOf("]") >= 0 ? start.indexOf("]") - 1 : a;
  for (const ch of keys) {
    const act = typePair(value, a, b, ch);
    if (act) { value = value.slice(0, act.from) + act.text + value.slice(act.to); a = b = act.caret; }
    else { value = value.slice(0, a) + ch + value.slice(b); a = b = a + 1; }
  }
  const got = value.slice(0, a) + "|" + value.slice(a);
  if (got !== expected) { failures++; console.log(`FAIL ${JSON.stringify(start)} + ${JSON.stringify(keys)}: ${JSON.stringify(got)} != ${JSON.stringify(expected)}`); }
}

for (const [o, c] of [["(", ")"], ["[", "]"], ["{", "}"], ['"', '"'], ["'", "'"]]) typed("|", o, `${o}|${c}`);
typed("|", 'print("hi")', 'print("hi")|');          // typing the closers steps over them
typed("|", "x = [1, 2]", "x = [1, 2]|");
typed("|", 'print(f"', 'print(f"|")');               // f-strings and other prefixes
typed("|", "x = r'", "x = r'|'");
typed("|", 'rb"', 'rb"|"');
typed("|", "don't", "don't|");                       // an apostrophe in a word
typed("|", 'if"', 'if"|');                           // "if" is a word, not a prefix
typed("|", '"""', '"""|');                           // triple quotes
typed("|word", "(", "(|word");                       // nothing added in front of a word
typed("print|)", "(", "print(|))");                  // before a closer: pairs
typed("[hello]", '"', '"hello"|');                   // wraps a selection
if (!isEmptyPair("()", 1) || isEmptyPair("(x)", 1) || isEmptyPair("", 0)) { failures++; console.log("FAIL isEmptyPair"); }

console.log(failures ? `${failures} FAILURE(S)` : "ALL OK");
process.exit(failures ? 1 : 0);
