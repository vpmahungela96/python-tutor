// Progress and settings, saved in the browser (localStorage). Mirrors the
// desktop app's progress/store.py: passed lessons, attempts, hints, saved
// answers, exercise versions, "done with help", and day-by-day activity for streaks.

const PROGRESS_KEY = "pytutor.progress.v1";
const SETTINGS_KEY = "pytutor.settings.v1";

export const DEFAULT_SETTINGS = { theme: "classroom", codeSize: 14, textSize: 16, suggestions: true, liveChecks: true, hoverHelp: true };

function load(key, fallback) {
  try {
    const value = JSON.parse(localStorage.getItem(key));
    return value && typeof value === "object" ? value : fallback;
  } catch {
    return fallback;
  }
}

export function today(offsetDays = 0) {
  const d = new Date();
  d.setDate(d.getDate() + offsetDays);
  return d.toLocaleDateString("en-CA");          // YYYY-MM-DD, local time
}

class Store {
  constructor() {
    this.data = load(PROGRESS_KEY, null) || { lessons: {}, activity: {}, last: null };
    this.data.lessons ||= {};
    this.data.activity ||= {};
    this.settings = { ...DEFAULT_SETTINGS, ...load(SETTINGS_KEY, {}) };
  }

  save() {
    try {
      localStorage.setItem(PROGRESS_KEY, JSON.stringify(this.data));
    } catch { /* storage full or blocked: keep working for this visit */ }
  }

  saveSettings() {
    localStorage.setItem(SETTINGS_KEY, JSON.stringify(this.settings));
  }

  get(key) {
    return { passed: false, attempts: 0, hints: 0, code: null, variant: 0, helped: false,
      ...(this.data.lessons[key] || {}) };
  }

  _update(key, changes) {
    this.data.lessons[key] = { ...this.get(key), ...changes, updated: new Date().toISOString() };
    this.save();
  }

  recordCheck(key, passed, code) {
    const day = today();
    const activity = this.data.activity[day] || { checks: 0, passes: 0 };
    activity.checks += 1;
    activity.passes += passed ? 1 : 0;
    this.data.activity[day] = activity;
    const old = this.get(key);
    this._update(key, {
      attempts: old.attempts + 1, code,
      passed: old.passed || passed,
      passedAt: old.passedAt || (passed ? day : null),
    });
  }

  saveCode(key, code) { this._update(key, { code }); }
  setHints(key, count) { this._update(key, { hints: Math.max(this.get(key).hints, count) }); }
  setVariant(key, variant, code) { this._update(key, { variant, code }); }
  markHelped(key) { if (!this.get(key).passed) this._update(key, { helped: true }); }

  passedKeys() {
    return new Set(Object.keys(this.data.lessons).filter((k) => this.data.lessons[k].passed));
  }

  helpedKeys() {
    return new Set(Object.keys(this.data.lessons).filter((k) => this.data.lessons[k].passed && this.data.lessons[k].helped));
  }

  setLast(key) { this.data.last = key; this.save(); }
  get last() { return this.data.last; }

  solvedToday() {
    return (this.data.activity[today()] || {}).passes || 0;
  }

  // Days in a row with something solved. Today counts once something is solved;
  // until then yesterday's streak still stands.
  streak() {
    const active = (day) => ((this.data.activity[day] || {}).passes || 0) > 0;
    let offset = active(today()) ? 0 : -1;
    let count = 0;
    while (active(today(offset))) { count++; offset--; }
    return count;
  }

  completedSince(day) {
    return Object.values(this.data.lessons).filter((l) => l.passed && l.passedAt && l.passedAt >= day).length;
  }

  exportJson() {
    return JSON.stringify({ app: "python-tutor", version: 1, progress: this.data }, null, 1);
  }

  importJson(text) {
    const parsed = JSON.parse(text);
    if (!parsed || parsed.app !== "python-tutor" || !parsed.progress || typeof parsed.progress.lessons !== "object") {
      throw new Error("This isn't a Python Tutor progress file.");
    }
    this.data = { lessons: {}, activity: {}, last: null, ...parsed.progress };
    this.save();
  }

  reset() {
    this.data = { lessons: {}, activity: {}, last: null };
    this.save();
  }
}

export const store = new Store();
