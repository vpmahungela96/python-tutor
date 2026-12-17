// Python syntax colouring, matching VS Code. A line-by-line port of the
// desktop app's app/highlighter.py: keep the two in step.
//
//   tokenizeLine(text, state) -> [tokens [[start, length, kind], ...], nextState]
//   highlightHtml(code)       -> HTML with <span class="tk-kind"> for each token
//
// Kinds: control keyword operator function class variable string escape comment number
// (colours per theme live in themes.js as CSS variables --tk-<kind>).

export const CONTROL = new Set(("if elif else for while break continue return import from as try except " +
  "finally raise with yield pass await assert del match case").split(" "));
const KWLIST = ("False None True and as assert async await break class continue def del elif else " +
  "except finally for from global if import in is lambda nonlocal not or pass raise return try " +
  "while with yield").split(" ");
const KEYWORDS = new Set(KWLIST.filter((k) => !CONTROL.has(k)));
const BUILTIN_TYPES = new Set(("ArithmeticError AssertionError AttributeError BaseException " +
  "BaseExceptionGroup BlockingIOError BrokenPipeError BufferError BytesWarning ChildProcessError " +
  "ConnectionAbortedError ConnectionError ConnectionRefusedError ConnectionResetError " +
  "DeprecationWarning EOFError EncodingWarning EnvironmentError Exception ExceptionGroup " +
  "FileExistsError FileNotFoundError FloatingPointError FutureWarning GeneratorExit IOError " +
  "ImportError ImportWarning IndentationError IndexError InterruptedError IsADirectoryError " +
  "KeyError KeyboardInterrupt LookupError MemoryError ModuleNotFoundError NameError " +
  "NotADirectoryError NotImplementedError OSError OverflowError PendingDeprecationWarning " +
  "PermissionError ProcessLookupError PythonFinalizationError RecursionError ReferenceError " +
  "ResourceWarning RuntimeError RuntimeWarning StopAsyncIteration StopIteration SyntaxError " +
  "SyntaxWarning SystemError SystemExit TabError TimeoutError TypeError UnboundLocalError " +
  "UnicodeDecodeError UnicodeEncodeError UnicodeError UnicodeTranslateError UnicodeWarning " +
  "UserWarning ValueError Warning WindowsError ZeroDivisionError bool bytearray bytes classmethod " +
  "complex dict enumerate filter float frozenset int list map memoryview object property range " +
  "reversed set slice staticmethod str super tuple type zip").split(" "));
const BUILTIN_FUNCS = new Set(("abs aiter all anext any ascii bin breakpoint callable chr compile " +
  "copyright credits delattr dir divmod eval exec exit format getattr globals hasattr hash help hex " +
  "id input isinstance issubclass iter len license locals max min next oct open ord pow print quit " +
  "repr round setattr sorted sum vars").split(" "));

export const NORMAL = 0, IN_TRIPLE_SINGLE = 1, IN_TRIPLE_DOUBLE = 2;

const STRING_START = /(rb|br|fr|rf|[rbfu])?('''|"""|'|")/iy;
const IDENT = /[A-Za-z_]\w*/y;
const OPERATOR = /[-+*/%=<>!&|^~]+/y;
const NUMBER = /0[xXoObB][\da-fA-F_]+|(\d[\d_]*\.?[\d_]*|\.\d[\d_]*)([eE][+-]?\d+)?[jJ]?/y;
const DEF_BEFORE = /(?:^|\W)(def|class)\s+$/;
const MODULE_BEFORE = /^\s*import\s+[\w.\s,]*$|(?:^|\W)from\s+[\w.]*$/;

function matchAt(re, text, i) {
  re.lastIndex = i;
  return re.exec(text);
}

const isIdentChar = (ch) => /\w/.test(ch);
const isUpper = (s) => s === s.toUpperCase() && s !== s.toLowerCase();

export function nameKind(text, start, end, name) {
  if (CONTROL.has(name)) return "control";
  if (KEYWORDS.has(name)) return "keyword";
  const before = text.slice(0, start);
  const m = DEF_BEFORE.exec(before);
  if (m) return m[1] === "def" ? "function" : "class";
  if (MODULE_BEFORE.test(before)) return "class";
  if (before.trimEnd().endsWith("@")) return "function";
  const after = text.slice(end).trimStart();
  const attribute = before.endsWith(".");
  if (after.startsWith("(")) {
    return BUILTIN_TYPES.has(name) || isUpper(name[0]) ? "class" : "function";
  }
  if (!attribute && BUILTIN_TYPES.has(name)) return "class";
  if (!attribute && BUILTIN_FUNCS.has(name)) return "function";
  if (isUpper(name[0]) && !isUpper(name.replace(/[^A-Za-z]/g, "") || "a")) return "class";
  return "variable";
}

// For the f-string field whose "{" is at j: [end of the expression, index of the "}"].
function fieldBounds(text, j, n) {
  let depth = 0, k = j + 1, exprEnd = null;
  while (k < n) {
    const c = text[k];
    if (c === "'" || c === '"') {
      const close = text.indexOf(c, k + 1);
      k = close === -1 || close >= n ? n : close + 1;
      continue;
    }
    if ("([{".includes(c)) depth++;
    else if (")]".includes(c)) depth--;
    else if (c === "}") {
      if (depth === 0) break;
      depth--;
    } else if ((c === ":" || c === "!") && depth === 0 && exprEnd === null && !text.startsWith("!=", k)) {
      exprEnd = k;
    }
    k++;
  }
  return [exprEnd === null ? k : exprEnd, k];
}

function skipField(text, j) {
  return Math.min(fieldBounds(text, j, text.length)[1] + 1, text.length);
}

function stringBody(toks, text, start, end, raw, fstring) {
  let j = start, run = start;
  const flush = (upto) => { if (upto > run) toks.push([run, upto - run, "string"]); };
  while (j < end) {
    const ch = text[j];
    if (ch === "\\" && !raw && j + 1 < end) {
      flush(j);
      toks.push([j, 2, "escape"]);
      j += 2;
      run = j;
      continue;
    }
    if (fstring && (ch === "{" || ch === "}")) {
      if (text.startsWith(ch + ch, j)) { j += 2; continue; }
      if (ch === "}") { j++; continue; }
      const [exprEnd, k] = fieldBounds(text, j, end);
      flush(j);
      toks.push([j, 1, "keyword"]);
      const [inner] = tokenizeLine(text.slice(j + 1, exprEnd));
      for (const [s, n, kind] of inner) toks.push([j + 1 + s, n, kind]);
      if (exprEnd < k) toks.push([exprEnd, k - exprEnd, "string"]);
      if (k < end) toks.push([k, 1, "keyword"]);
      j = k + 1;
      run = j;
      continue;
    }
    j++;
  }
  flush(end);
}

export function tokenizeLine(text, state = NORMAL) {
  const toks = [];
  const n = text.length;
  let i = 0;
  if (state === IN_TRIPLE_SINGLE || state === IN_TRIPLE_DOUBLE) {
    const quote = state === IN_TRIPLE_SINGLE ? "'''" : '"""';
    const end = text.indexOf(quote);
    if (end === -1) {
      stringBody(toks, text, 0, n, false, false);
      return [toks, state];
    }
    stringBody(toks, text, 0, end, false, false);
    toks.push([end, 3, "string"]);
    i = end + 3;
  }
  while (i < n) {
    const ch = text[i];
    if (ch === "#") {
      toks.push([i, n - i, "comment"]);
      break;
    }
    let m = matchAt(STRING_START, text, i);
    if (m && (i === 0 || !isIdentChar(text[i - 1]))) {
      const prefix = m[1] || "", quote = m[2];
      if (prefix) toks.push([i, prefix.length, "keyword"]);
      const qStart = i + prefix.length, body = i + m[0].length;
      toks.push([qStart, quote.length, "string"]);
      const raw = /r/i.test(prefix), fstr = /f/i.test(prefix);
      let end;
      if (quote.length === 3) {
        end = text.indexOf(quote, body);
      } else {
        let j = body;
        while (j < n && text[j] !== quote) {
          if (text[j] === "\\") j += 2;
          else if (fstr && text[j] === "{" && !text.startsWith("{{", j)) j = skipField(text, j);
          else j += 1 + (fstr && text.startsWith("{{", j) ? 1 : 0);
        }
        end = j < n ? j : -1;
      }
      stringBody(toks, text, body, end === -1 ? n : end, raw, fstr);
      if (end === -1) {
        if (quote.length === 3) return [toks, quote === "'''" ? IN_TRIPLE_SINGLE : IN_TRIPLE_DOUBLE];
        break;
      }
      toks.push([end, quote.length, "string"]);
      i = end + quote.length;
      continue;
    }
    if (/\d/.test(ch) || (ch === "." && i + 1 < n && /\d/.test(text[i + 1]))) {
      m = matchAt(NUMBER, text, i);
      toks.push([i, m[0].length, "number"]);
      i += m[0].length;
      continue;
    }
    m = matchAt(OPERATOR, text, i);
    if (m) {
      toks.push([i, m[0].length, "operator"]);
      i += m[0].length;
      continue;
    }
    m = matchAt(IDENT, text, i);
    if (m) {
      toks.push([i, m[0].length, nameKind(text, i, i + m[0].length, m[0])]);
      i += m[0].length;
      continue;
    }
    i++;
  }
  return [toks, NORMAL];
}

export function escapeHtml(s) {
  return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

// Each line of the code as coloured HTML (a string per line).
export function highlightLines(code) {
  let state = NORMAL;
  return code.split("\n").map((line) => {
    const [toks, next] = tokenizeLine(line, state);
    state = next;
    let html = "", pos = 0;
    for (const [start, length, kind] of toks) {
      if (start < pos) continue;
      html += escapeHtml(line.slice(pos, start));
      html += `<span class="tk-${kind}">${escapeHtml(line.slice(start, start + length))}</span>`;
      pos = start + length;
    }
    return html + escapeHtml(line.slice(pos));
  });
}

export function highlightHtml(code) {
  return highlightLines(code).join("\n");
}
