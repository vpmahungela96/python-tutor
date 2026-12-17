// Word suggestions while typing (auto-complete): a line-for-line copy of the
// desktop app's completion.py, so both suggest exactly the same words.
// (web/tests/complete.test.mjs checks the two agree.)
//
// suggest(code, pos, forced) looks at the word being typed at `pos` and returns
// matching suggestions:
//   1. names from the learner's own code (variables, functions, parameters,
//      loop variables, imports), nearest definitions first
//   2. Python's built-in functions, with a one-line explanation
//   3. keywords
//   after a dot: methods for text / lists / dicts / sets (when the type can be
//   told from how the variable was made), or a few functions of math / random.
// It works on half-written code and stays quiet inside strings and comments.

export const MIN_LETTERS = 2;      // letters typed before suggestions appear on their own
export const MAX_SUGGESTIONS = 50;

export const BUILTINS = {
  print: "print(...): show values on the screen",
  input: "input(prompt): ask the user to type something; always gives text",
  len: "len(x): how many items (or letters) x has",
  range: "range(start, stop, step): numbers from start up to (not including) stop",
  int: "int(x): turn x into a whole number",
  float: "float(x): turn x into a decimal number",
  str: "str(x): turn x into text",
  bool: "bool(x): True or False",
  list: "list(x): make a list",
  dict: "dict(): make a dictionary",
  set: "set(x): make a set (each value once)",
  tuple: "tuple(x): make a tuple",
  abs: "abs(x): the value without its minus sign",
  round: "round(x, digits): round a number",
  min: "min(...): the smallest value",
  max: "max(...): the biggest value",
  sum: "sum(items): add up all the numbers",
  sorted: "sorted(items): a new list in order",
  reversed: "reversed(items): the items backwards",
  enumerate: "enumerate(items): pairs of (position, item)",
  zip: "zip(a, b): pairs items from two lists",
  type: "type(x): what kind of value x is",
  isinstance: "isinstance(x, kind): is x that kind of value?",
  any: "any(items): True if at least one item is true",
  all: "all(items): True if every item is true",
  map: "map(function, items): apply a function to every item",
  filter: "filter(function, items): keep the items where the function says True",
  open: "open(filename): open a file",
  chr: "chr(n): the character with code n",
  ord: "ord(c): the code number of a character",
  pow: "pow(x, y): x to the power y",
  divmod: "divmod(a, b): (a // b, a % b)",
  help: "help(x): show Python's help for x",
};

const KEYWORD_HELP = {
  if: "if condition:  run the block only when the condition is true",
  elif: "elif condition:  another condition to try",
  else: "else:  run when no condition above was true",
  for: "for item in items:  repeat for each item",
  while: "while condition:  repeat while the condition is true",
  def: "def name(parameters):  make a function",
  return: "return value:  give a value back from a function",
  break: "break:  leave the loop now",
  continue: "continue:  skip to the next time round the loop",
  import: "import module:  use code from a module",
  True: "True:  yes",
  False: "False:  no",
  None: "None:  no value",
  and: "a and b:  both must be true",
  or: "a or b:  at least one must be true",
  not: "not x:  the opposite",
  in: "x in items:  is x one of the items?",
  pass: "pass:  do nothing (a placeholder)",
  class: "class Name:  make your own kind of object",
  try: "try:  attempt something that might fail",
  except: "except Error:  what to do if it failed",
};

// Python's keyword.kwlist.
const KWLIST = ("False None True and as assert async await break class continue def del elif else " +
  "except finally for from global if import in is lambda nonlocal not or pass raise return try while " +
  "with yield").split(" ");
const KWSET = new Set(KWLIST);
const KEYWORDS = KWLIST.filter((k) => !["async", "await", "nonlocal"].includes(k)).sort();

const METHODS = {
  str: {
    upper: "text in CAPITALS", lower: "text in small letters", strip: "remove spaces at both ends",
    title: "Every Word Capitalised", capitalize: "First letter capital",
    replace: "replace(old, new): swap parts of the text", split: "split(sep): cut into a list of words",
    join: "sep.join(items): glue a list of texts together", startswith: "startswith(text): does it begin with…?",
    endswith: "endswith(text): does it end with…?", find: "find(text): position of text, or -1",
    count: "count(text): how many times text appears", isdigit: "are all characters digits?",
    isalpha: "are all characters letters?", format: "fill in {} placeholders",
  },
  list: {
    append: "append(item): add an item at the end", insert: "insert(pos, item): add an item at a position",
    remove: "remove(item): remove the first matching item", pop: "pop(): remove and give back the last item",
    sort: "sort(): put the list in order", reverse: "reverse(): turn the list around",
    index: "index(item): position of an item", count: "count(item): how many times it appears",
    clear: "clear(): remove everything", copy: "copy(): a new list with the same items",
    extend: "extend(items): add several items at the end",
  },
  dict: {
    get: "get(key, default): the value, or default if the key is missing", keys: "keys(): all the keys",
    values: "values(): all the values", items: "items(): (key, value) pairs",
    pop: "pop(key): remove a key and give back its value", update: "update(other): add or change many keys",
    clear: "clear(): remove everything", setdefault: "setdefault(key, value): get, or add if missing",
  },
  set: {
    add: "add(item): put an item in the set", remove: "remove(item): take an item out",
    discard: "discard(item): take out if present", union: "union(other): items in either set",
    intersection: "intersection(other): items in both sets", clear: "clear(): remove everything",
  },
};
const MODULES = {
  math: { sqrt: "sqrt(x): square root", pi: "3.14159…", floor: "floor(x): round down",
          ceil: "ceil(x): round up", pow: "pow(x, y): x to the power y" },
  random: { randint: "randint(a, b): a random whole number from a to b",
            choice: "choice(items): a random item", shuffle: "shuffle(items): mix up a list",
            random: "random(): a random decimal from 0 to 1" },
};
const NOT_CALLED = new Set(["pi"]);   // module values that aren't functions

const NAME = String.raw`[A-Za-z_]\w*`;
const NAME_FULL = new RegExp(`^${NAME}$`);
const isWordChar = (c) => /[\p{L}\p{N}_]/u.test(c);
const pyStrip = (s) => s.replace(/^\s+|\s+$/g, "");

function makeSuggestion(text, kind, detail = "", call = false) {
  return { text, kind, detail, call };
}

// Replace string contents and comments with spaces (same length), and report
// whether the end of the code is inside a string or comment.
export function blankStringsAndComments(code) {
  const out = code.split("");
  let i = 0;
  const n = code.length;
  let inside = false;
  while (i < n) {
    const ch = code[i];
    if (ch === "#") {
      let j = code.indexOf("\n", i);
      j = j < 0 ? n : j;
      for (let k = i; k < j; k++) out[k] = " ";
      inside = j === n;
      i = j;
      continue;
    }
    if (ch === '"' || ch === "'") {
      const three = code.slice(i, i + 3);
      const quote = three === '"""' || three === "'''" ? three : ch;
      let j = i + quote.length;
      while (j < n) {
        if (code[j] === "\\") { j += 2; continue; }
        if (code.startsWith(quote, j)) break;
        if (code[j] === "\n" && quote.length === 1) break;   // unclosed one-line string ends at the line end
        j += 1;
      }
      const closed = j < n && code.startsWith(quote, j);
      for (let k = i + quote.length; k < Math.min(j, n); k++) {
        if (out[k] !== "\n") out[k] = " ";
      }
      if (!closed && j >= n) inside = true;
      i = j + (closed ? quote.length : 0);
      continue;
    }
    inside = false;
    i += 1;
  }
  return [out.join(""), inside];
}

// [name, kind, position] for names the code defines.
function definitions(code) {
  const found = [];
  const add = (names, kind, pos) => {
    for (let part of names.split(",")) {
      part = pyStrip(pyStrip(part).replace(/^\*+/, "").split("=")[0].split(":")[0]);
      if (NAME_FULL.test(part) && !KWSET.has(part)) found.push([part, kind, pos]);
    }
  };
  const each = (re, fn) => { for (const m of code.matchAll(re)) fn(m); };

  each(new RegExp(String.raw`^([ \t]*)(${NAME}(?:[ \t]*,[ \t]*${NAME})*)[ \t]*(?:[-+*/%]|//|\*\*)?=(?!=)`, "gm"),
    (m) => add(m[2], "variable", m.index + m[1].length));
  each(new RegExp(String.raw`\bfor(\s+)(${NAME}(?:\s*,\s*${NAME})*)\s+in\b`, "g"),
    (m) => add(m[2], "variable", m.index + 3 + m[1].length));
  each(new RegExp(String.raw`\bdef(\s+)(${NAME})(\s*)(?:\(([^)]*)\)?)?`, "g"), (m) => {
    const nameAt = m.index + 3 + m[1].length;
    found.push([m[2], "function", nameAt]);
    if (m[4]) add(m[4], "parameter", nameAt + m[2].length + m[3].length + 1);
  });
  each(new RegExp(String.raw`\bclass(\s+)(${NAME})`, "g"),
    (m) => found.push([m[2], "class", m.index + 5 + m[1].length]));
  each(new RegExp(String.raw`\bas(\s+)(${NAME})`, "g"),
    (m) => add(m[2], "variable", m.index + 2 + m[1].length));
  each(/^([ \t]*import\s+)([\w., \t]+)/gm, (m) => {
    for (const part of m[2].split(",")) {
      const name = pyStrip(part.split(" as ")[0]).split(".")[0];
      if (NAME_FULL.test(name)) found.push([name, "module", m.index + m[1].length]);
    }
  });
  each(/^([ \t]*from\s+[\w.]+\s+import\s+)([\w, \t]+)/gm,
    (m) => add(m[2], "variable", m.index + m[1].length));
  return found;
}

const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

// Guess what kind of value `name` holds from its last assignment before `before`.
function typeOf(code, name, before) {
  let last = null;
  for (const m of code.slice(0, before).matchAll(new RegExp(String.raw`^[ \t]*${escapeRe(name)}[ \t]*=(?!=)[ \t]*(.*)$`, "gm"))) {
    last = pyStrip(m[1]);
  }
  if (!last) return null;
  if (/\.split\(\s*[^)]*\)\s*$/.test(last)) return "list";   // "a b".split() / input().split() give a list
  if (/^[rRbBfF]{0,2}["']/.test(last) || /^(str|input)\s*\(/.test(last)
      || /\.(upper|lower|strip|title|replace|capitalize)\(/.test(last)) return "str";
  if (last.startsWith("[") || /^(list|sorted)\s*\(/.test(last)) return "list";
  if (last.startsWith("{")) {
    const inner = pyStrip(last.slice(1));
    return inner.startsWith("}") || last.includes(":") ? "dict" : "set";
  }
  if (/^dict\s*\(/.test(last)) return "dict";
  if (/^set\s*\(/.test(last)) return "set";
  return null;
}

// The partly typed word ending at pos, and where it starts.
export function wordBefore(code, pos) {
  let start = pos;
  while (start > 0 && isWordChar(code[start - 1])) start -= 1;
  return [code.slice(start, pos), start];
}

// [prefix being replaced, suggestions]. Empty list when nothing fits.
export function suggest(code, pos, forced = false) {
  pos = Math.max(0, Math.min(pos, code.length));
  const [blanked, inString] = blankStringsAndComments(code.slice(0, pos));
  if (inString) return ["", []];
  const [prefix, start] = wordBefore(code, pos);
  if (/^\p{Nd}/u.test(prefix)) return [prefix, []];

  // After a dot: methods or module functions.
  if (start > 0 && code[start - 1] === ".") {
    const [owner] = wordBefore(code, start - 1);
    let options = {};
    if (Object.hasOwn(MODULES, owner)) {
      for (const [k, v] of Object.entries(MODULES[owner])) options[k] = [v, "module"];
    } else {
      const kind = owner ? typeOf(blanked, owner, start) : null;
      if (kind) for (const [k, v] of Object.entries(METHODS[kind])) options[k] = [v, "method"];
    }
    const matches = Object.keys(options).sort()
      .filter((k) => k.toLowerCase().startsWith(prefix.toLowerCase()))
      .map((k) => makeSuggestion(k, options[k][1], options[k][0], !NOT_CALLED.has(k)));
    return [prefix, dropIfComplete(prefix, matches)];
  }

  if (!forced && prefix.length < MIN_LETTERS) return [prefix, []];
  if (definingNewName(blanked.slice(0, start))) return [prefix, []];

  const low = prefix.toLowerCase();
  const seen = new Set();
  let results = [];
  // Own names: the definition closest above the cursor first.
  // (the word being typed is left out, so "ta" never suggests itself)
  const [rest] = blankStringsAndComments(code.slice(pos));
  const own = definitions(blanked.slice(0, start) + " ".repeat(prefix.length) + rest);
  own.sort((a, b) => (Number(a[2] > start) - Number(b[2] > start)) || (Math.abs(start - a[2]) - Math.abs(start - b[2])));
  for (const [name, kind] of own) {
    if (!seen.has(name) && name.toLowerCase().startsWith(low) && name !== prefix) {
      seen.add(name);
      results.push(makeSuggestion(name, kind, "", kind === "function" || kind === "class"));
    }
  }
  for (const [name, detail] of Object.entries(BUILTINS)) {
    if (!seen.has(name) && name.toLowerCase().startsWith(low)) {
      seen.add(name);
      results.push(makeSuggestion(name, "built-in", detail, true));
    }
  }
  for (const name of KEYWORDS) {
    if (!seen.has(name) && name.toLowerCase().startsWith(low)) {
      seen.add(name);
      results.push(makeSuggestion(name, "keyword", KEYWORD_HELP[name] || ""));
    }
  }
  // Exact-case matches before different-case ones, otherwise keep the order above.
  results.sort((a, b) => Number(!a.text.startsWith(prefix)) - Number(!b.text.startsWith(prefix)));
  return [prefix, dropIfComplete(prefix, results.slice(0, MAX_SUGGESTIONS))];
}

// Nothing to add if the only match is exactly what's already typed.
function dropIfComplete(prefix, matches) {
  if (matches.length === 1 && matches[0].text === prefix && !matches[0].call) return [];
  return matches;
}

// Typing the name in `def name`, `class name`, `for name in` or `as name`:
// that's a new name, so suggestions would only get in the way.
function definingNewName(before) {
  const line = before.slice(before.lastIndexOf("\n") + 1);
  return /\b(def|class|as)\s+$/.test(line) || new RegExp(String.raw`\bfor\s+(${NAME}\s*,\s*)*$`).test(line);
}

// Text to insert for a chosen suggestion, and how far back to put the cursor.
export function insertion(s, nextChar) {
  if (s.call && nextChar !== "(") return [s.text + "()", 1];   // cursor between the brackets
  return [s.text, 0];
}
