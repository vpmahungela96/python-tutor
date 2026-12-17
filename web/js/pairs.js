// Auto-closing brackets and quotes, the same rules as the desktop app (app/editor.py):
//   typing ( [ { " '  puts the closing one in too, with the cursor in the middle
//   typing a closing ) ] } " ' just before the same character steps over it
//   with text selected, the brackets or quotes go around it
//   Backspace between an empty pair, like (|), deletes both
// A quote right after a letter (don't) or a third quote (""") is left alone, except
// after a string prefix like f" or r'. Nothing is added in front of a word.

export const PAIRS = { "(": ")", "[": "]", "{": "}", '"': '"', "'": "'" };
const CLOSERS = new Set([")", "]", "}", '"', "'"]);
const STRING_PREFIX = /(?:^|[^\w])(?:[fFrRbBuU]|[rR][bBfF]|[bBfF][rR])$/;

// What typing `ch` should do: {text, from, to, caret} (replace from..to with text,
// then put the cursor at caret), or null to let the character be typed normally.
export function typePair(value, start, end, ch) {
  if (start === end && CLOSERS.has(ch) && value[start] === ch) {
    return { text: "", from: start, to: start, caret: start + 1 };
  }
  const close = PAIRS[ch];
  if (!close) return null;
  if (start !== end) {
    const text = ch + value.slice(start, end) + close;
    return { text, from: start, to: end, caret: start + text.length };
  }
  const before = value[start - 1] ?? "";
  const after = value[start] ?? "";
  if (ch === '"' || ch === "'") {
    if (before === ch) return null;
    if (/\w/.test(before) && !STRING_PREFIX.test(value.slice(Math.max(0, start - 3), start))) return null;
  }
  if (after && !(/\s/.test(after) || CLOSERS.has(after) || ",:;".includes(after))) return null;
  return { text: ch + close, from: start, to: start, caret: start + 1 };
}

// Backspace at `pos` with nothing selected: true when it sits inside an empty pair.
export function isEmptyPair(value, pos) {
  const before = value[pos - 1];
  return pos > 0 && before in PAIRS && PAIRS[before] === value[pos];
}
