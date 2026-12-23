// Classroom (the web app's own default), then VS Code's six default themes, the same
// values as the desktop app's app/theme.py.
// Each colour becomes a CSS variable on <html>: --editor-bg, --tk-keyword, ...

const DARK_PLUS_SYNTAX = {
  control: "#c586c0", keyword: "#569cd6", operator: "#d4d4d4", function: "#dcdcaa",
  class: "#4ec9b0", variable: "#9cdcfe", string: "#ce9178", escape: "#d7ba7d",
  comment: "#6a9955", number: "#b5cea8",
};
const DARK_VS_SYNTAX = { ...DARK_PLUS_SYNTAX, control: "#569cd6", function: "#d4d4d4", class: "#d4d4d4", variable: "#d4d4d4" };
const LIGHT_PLUS_SYNTAX = {
  control: "#af00db", keyword: "#0000ff", operator: "#000000", function: "#795e26",
  class: "#267f99", variable: "#001080", string: "#a31515", escape: "#ee0000",
  comment: "#008000", number: "#098658",
};
const LIGHT_VS_SYNTAX = { ...LIGHT_PLUS_SYNTAX, control: "#0000ff", function: "#000000", class: "#000000", variable: "#000000" };

const DARK_PLUS_UI = {
  window: "#252526", "window-fg": "#cccccc", "editor-bg": "#1e1e1e", "editor-fg": "#d4d4d4",
  "line-border": "#282828", selection: "#264f78", "gutter-fg": "#858585", "gutter-fg-current": "#c6c6c6",
  "input-bg": "#3c3c3c", "input-border": "#3c3c3c", "input-fg": "#cccccc", accent: "#0e639c",
  "accent-hover": "#1177bb", link: "#3794ff", placeholder: "#a6a6a6", "tooltip-bg": "#252526",
  "tooltip-border": "#454545", muted: "#9d9d9d", "code-block": "#161616", "output-block": "#2d2d2d",
  "title-bar": "#3c3c3c", "panel-border": "#454545", "tab-inactive": "#2d2d2d",
};
const DARK_MODERN_UI = {
  window: "#181818", "window-fg": "#cccccc", "editor-bg": "#1f1f1f", "editor-fg": "#cccccc",
  "line-border": "#282828", selection: "#264f78", "gutter-fg": "#6e7681", "gutter-fg-current": "#cccccc",
  "input-bg": "#313131", "input-border": "#3c3c3c", "input-fg": "#cccccc", accent: "#0078d4",
  "accent-hover": "#026ec1", link: "#4daafc", placeholder: "#989898", "tooltip-bg": "#202020",
  "tooltip-border": "#454545", muted: "#9d9d9d", "code-block": "#2b2b2b", "output-block": "#3c3c3c",
  "title-bar": "#181818", "panel-border": "#2b2b2b", "tab-inactive": "#181818",
};
const LIGHT_PLUS_UI = {
  window: "#f3f3f3", "window-fg": "#616161", "editor-bg": "#ffffff", "editor-fg": "#000000",
  "line-border": "#eeeeee", selection: "#add6ff", "gutter-fg": "#237893", "gutter-fg-current": "#0b216f",
  "input-bg": "#ffffff", "input-border": "#cecece", "input-fg": "#616161", accent: "#007acc",
  "accent-hover": "#0062a3", link: "#006ab1", placeholder: "#767676", "tooltip-bg": "#f3f3f3",
  "tooltip-border": "#c8c8c8", muted: "#717171", "code-block": "#f1f1f1", "output-block": "#e8e8e8",
  "title-bar": "#dddddd", "panel-border": "#e5e5e5", "tab-inactive": "#ececec",
};
const LIGHT_MODERN_UI = {
  window: "#f8f8f8", "window-fg": "#3b3b3b", "editor-bg": "#ffffff", "editor-fg": "#3b3b3b",
  "line-border": "#eeeeee", selection: "#add6ff", "gutter-fg": "#6e7681", "gutter-fg-current": "#171184",
  "input-bg": "#ffffff", "input-border": "#cecece", "input-fg": "#3b3b3b", accent: "#005fb8",
  "accent-hover": "#0258a8", link: "#005fb8", placeholder: "#767676", "tooltip-bg": "#f8f8f8",
  "tooltip-border": "#e5e5e5", muted: "#6e7681", "code-block": "#f8f8f8", "output-block": "#e5e5e5",
  "title-bar": "#f8f8f8", "panel-border": "#e5e5e5", "tab-inactive": "#f8f8f8",
};

const CLASSROOM_UI = {
  window: "#f3f5f8", "window-fg": "#17212b", "editor-bg": "#ffffff", "editor-fg": "#17212b",
  "line-border": "#eeeeee", selection: "#c9ddfb", "gutter-fg": "#7a8794", "gutter-fg-current": "#17325c",
  "input-bg": "#ffffff", "input-border": "#c5ced8", "input-fg": "#17212b", accent: "#17325c",
  "accent-hover": "#21477f", link: "#1f5fbf", placeholder: "#6b7682", "tooltip-bg": "#ffffff",
  "tooltip-border": "#c5ced8", muted: "#5d6975", "code-block": "#e9edf3", "output-block": "#e3e8ee",
  "title-bar": "#17325c", "title-fg": "#ffffff", "panel-border": "#dbe1e8", "tab-inactive": "#ffffff",
  "check-bg": "#1e7a46", "check-hover": "#186339", "nav-active": "#e6eefb",
  "task-bg": "#fff7df", "task-border": "#ecd48a",
};

// The app's own colours (output panel, progress), from VS Code's terminal and test colours.
const DARK_APP = {
  "out-output": "#cccccc", "out-error": "#f14c4c", "out-input": "#3b8eea", "out-info": "#9d9d9d",
  "out-success": "#73c991", "out-fail": "#f14c4c", "out-explain": "#d670d6",
  done: "#73c991", locked: "#6e6e6e", "warning-fg": "#f48771", "warning-bg": "#5a1d1d", "error-line": "#5a1d1d",
};
const LIGHT_APP = {
  "out-output": "#333333", "out-error": "#cd3131", "out-input": "#0451a5", "out-info": "#717171",
  "out-success": "#388a34", "out-fail": "#e51400", "out-explain": "#bc05bc",
  done: "#388a34", locked: "#a0a0a0", "warning-fg": "#a1260d", "warning-bg": "#f2dede", "error-line": "#f2dede",
};

function build(ui, syntax, app, dark) {
  // Every theme sets every name, so nothing is left over when you switch themes.
  const vars = { ...app, "title-fg": ui["window-fg"], "check-bg": ui.accent, "check-hover": ui["accent-hover"],
    "nav-active": ui["input-bg"], "task-bg": ui["code-block"], "task-border": ui["panel-border"], ...ui };
  for (const [kind, color] of Object.entries(syntax)) vars[`tk-${kind}`] = color;
  return { vars, dark };
}

export const THEMES = {
  classroom: { label: "Classroom", ...build(CLASSROOM_UI, LIGHT_PLUS_SYNTAX, LIGHT_APP, false) },
  dark_modern: { label: "Dark Modern", ...build(DARK_MODERN_UI, DARK_PLUS_SYNTAX, DARK_APP, true) },
  light_modern: { label: "Light Modern", ...build(LIGHT_MODERN_UI, LIGHT_PLUS_SYNTAX, LIGHT_APP, false) },
  dark_plus: { label: "Dark+", ...build(DARK_PLUS_UI, DARK_PLUS_SYNTAX, DARK_APP, true) },
  light_plus: { label: "Light+", ...build(LIGHT_PLUS_UI, LIGHT_PLUS_SYNTAX, LIGHT_APP, false) },
  dark_vs: { label: "Dark (Visual Studio)", ...build(DARK_PLUS_UI, DARK_VS_SYNTAX, DARK_APP, true) },
  light_vs: { label: "Light (Visual Studio)", ...build(LIGHT_PLUS_UI, LIGHT_VS_SYNTAX, LIGHT_APP, false) },
};

const media = window.matchMedia("(prefers-color-scheme: dark)");
let current = "system";

export function themeName(mode = current) {
  if (mode in THEMES) return mode;
  return media.matches ? "dark_modern" : "light_modern";   // "system", like VS Code
}

export function applyTheme(mode) {
  current = mode in THEMES ? mode : "system";
  const theme = THEMES[themeName()];
  const root = document.documentElement;
  for (const [name, value] of Object.entries(theme.vars)) root.style.setProperty(`--${name}`, value);
  root.style.colorScheme = theme.dark ? "dark" : "light";
  document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme.vars["title-bar"]);
}

media.addEventListener("change", () => { if (current === "system") applyTheme("system"); });
