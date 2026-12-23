// The Playground's project: several files kept in this browser (localStorage).
// Paths look like "main.py" or "shapes/circle.py". The same idea as the desktop
// app's project folder, but phones have no folder to open, so the files live here.

const KEY = "pytutor.project";
const OLD_KEY = "pytutor.playground";      // the single file of earlier versions

export const MAX_FILE_BYTES = 500_000;

const STARTER = '# Try anything here. Your code is kept on this device.\n'
  + 'name = input("What is your name? ")\nprint(f"Hello, {name}!")\n';

export const isPython = (path) => /\.pyw?$/i.test(path);

// A tidy path, or null if the name can't be used.
export function cleanPath(text) {
  const parts = String(text || "").trim().split("/").map((p) => p.trim()).filter(Boolean);
  const bad = (p) => p === "." || p === ".." || p === "__proto__" || /[\\:*?"<>|]/.test(p);
  return parts.length && !parts.some(bad) ? parts.join("/") : null;
}

const inside = (path, folder) => path === folder || path.startsWith(folder + "/");

export class Project {
  constructor(onSaveError = () => {}) {
    this.onSaveError = onSaveError;
    let data = null;
    try { data = JSON.parse(localStorage.getItem(KEY)); } catch { /* blocked or damaged */ }
    if (!data?.files) {
      let old = null;
      try { old = localStorage.getItem(OLD_KEY); } catch { /* storage blocked */ }
      data = { files: { "main.py": old ?? STARTER }, folders: [], open: ["main.py"], active: "main.py" };
    }
    this.files = data.files;
    this.folders = data.folders || [];
    this.open = (data.open || []).filter((p) => this.has(p));
    this.active = data.active;
    this._tidy();
  }

  has(path) { return Object.prototype.hasOwnProperty.call(this.files, path); }

  save() {
    try {
      localStorage.setItem(KEY, JSON.stringify(
        { files: this.files, folders: this.folders, open: this.open, active: this.active }));
    } catch {
      this.onSaveError();
    }
  }

  // Always at least one file, and one open tab.
  _tidy() {
    if (!Object.keys(this.files).length) this.files["main.py"] = "";
    if (!this.open.length) this.open = [Object.keys(this.files).sort()[0]];
    if (!this.open.includes(this.active)) this.active = this.open[0];
  }

  show(path) {
    if (!this.open.includes(path)) this.open.push(path);
    this.active = path;
    this.save();
  }

  close(path) {
    const i = this.open.indexOf(path);
    this.open.splice(i, 1);
    if (this.active === path) this.active = this.open[Math.max(0, i - 1)];
    this._tidy();
    this.save();
  }

  set(path, text) {
    this.files[path] = text;
    this.save();
  }

  // Is there already a file or folder with this name, or a file where a folder is needed?
  taken(path) {
    const parts = path.split("/");
    return this.has(path) || this.allFolders().includes(path)
      || parts.slice(1).some((_, i) => this.has(parts.slice(0, i + 1).join("/")));
  }

  addFolder(path) {
    this.folders.push(path);
    this.save();
  }

  allFolders() {
    const found = new Set(this.folders);
    for (const path of [...Object.keys(this.files), ...this.folders]) {
      const parts = path.split("/");
      for (let i = 1; i < parts.length; i++) found.add(parts.slice(0, i).join("/"));
    }
    return [...found].sort();
  }

  // Rename or move a file, or a folder with everything in it.
  rename(from, to) {
    const moved = (p) => (inside(p, from) ? to + p.slice(from.length) : p);
    this.files = Object.fromEntries(Object.entries(this.files).map(([p, t]) => [moved(p), t]));
    this.folders = this.folders.map(moved);
    this.open = this.open.map(moved);
    this.active = moved(this.active);
    this.save();
  }

  remove(path) {
    for (const p of Object.keys(this.files)) if (inside(p, path)) delete this.files[p];
    this.folders = this.folders.filter((p) => !inside(p, path));
    this.open = this.open.filter((p) => this.has(p));
    this._tidy();
    this.save();
  }

  // Rows for the file list, in tree order: folders first, then files.
  tree() {
    const rows = [];
    const folders = this.allFolders();
    const parent = (p) => p.slice(0, Math.max(0, p.lastIndexOf("/")));
    const walk = (dir, depth) => {
      for (const f of folders.filter((p) => parent(p) === dir)) {
        rows.push({ path: f, name: f.split("/").pop(), depth, folder: true });
        walk(f, depth + 1);
      }
      for (const p of Object.keys(this.files).filter((p) => parent(p) === dir).sort()) {
        rows.push({ path: p, name: p.split("/").pop(), depth, folder: false });
      }
    };
    walk("", 0);
    return rows;
  }
}
