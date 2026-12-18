// Find / Replace in the web editor (the search itself; find.js).
//   node web/tests/find.test.mjs
import { findAll, pickMatch, replaceEvery, sameText } from "../js/find.js";

let failures = 0;
function same(what, got, expected) {
  if (JSON.stringify(got) !== JSON.stringify(expected)) {
    failures++;
    console.log(`FAIL ${what}: ${JSON.stringify(got)} != ${JSON.stringify(expected)}`);
  }
}

const code = 'name = "Ana"\nprint(Name)\nprint(name + "!")\n';
same("ignores case", findAll(code, "name"), [[0, 4], [19, 23], [31, 35]]);
same("match case", findAll(code, "name", true), [[0, 4], [31, 35]]);
same("nothing to find", findAll(code, ""), []);
same("not found", findAll(code, "zzz"), []);
same("special characters", findAll("a.b(c) a.b(c)", "a.b(c)"), [[0, 6], [7, 13]]);
same("[ and $", findAll("x[0] $y", "[0] $"), [[1, 6]]);

const m = findAll(code, "print");   // 13, 25
same("next from start", pickMatch(m, 0), 0);
same("next after first", pickMatch(m, 14), 1);
same("wraps to the first", pickMatch(m, 40), 0);
same("previous", pickMatch(m, 25, true), 0);
same("previous wraps to the last", pickMatch(m, 13, true), 1);
same("no matches", pickMatch([], 0), -1);

same("replace all", replaceEvery(code, "name", "who"), { text: 'who = "Ana"\nprint(who)\nprint(who + "!")\n', count: 3 });
same("replace all, match case", replaceEvery(code, "name", "who", true).count, 2);
same("$ in the replacement is kept", replaceEvery("a a", "a", "$&$1").text, "$&$1 $&$1");
same("replace nothing", replaceEvery(code, "", "x"), { text: code, count: 0 });
same("sameText", [sameText("Name", "name", false), sameText("Name", "name", true)], [true, false]);

console.log(failures ? `${failures} FAILURE(S)` : "ALL OK");
process.exit(failures ? 1 : 0);
