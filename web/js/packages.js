// The Packages screen: search for a package, install it, remove it.
// Mirrors app/packages_dialog.py.

import { python } from "./python.js";

export class PackagesScreen {
  constructor(view, { openModal, escapeHtml }) {
    this.openModal = openModal;
    this.escape = escapeHtml;
    view.innerHTML = `
      <section class="home">
        <h1>Packages</h1>
        <form class="home-actions" autocomplete="off">
          <input class="pkg-name" type="search" enterkeyhint="search" autocapitalize="off" autocorrect="off"
            spellcheck="false" placeholder="Search, or type an exact name">
          <button type="submit">Look up</button>
        </form>
        <div class="pkg-details" aria-live="polite"></div>
        <ul class="lesson-list pkg-results"></ul>
        <h2>Installed by you</h2>
        <ul class="lesson-list pkg-mine"></ul>
        <p class="muted small">Installing needs the internet. Some packages can't run in a browser.</p>
      </section>`;
    const find = (s) => view.querySelector(s);
    this.input = find(".pkg-name");
    this.details = find(".pkg-details");
    this.results = find(".pkg-results");
    this.mine = find(".pkg-mine");
    this.input.oninput = () => this.search();
    find("form").onsubmit = (e) => { e.preventDefault(); this.lookUp(this.input.value); };
    this.search();
    this.showInstalled();
  }

  say(text) {
    this.details.textContent = text;
  }

  row(list, title, note, onClick) {
    const item = document.createElement("li");
    item.innerHTML = `<button class="lesson-row"><span class="lesson-title">${this.escape(title)}</span>
      <span class="lesson-status">${this.escape(note)}</span></button>`;
    item.firstElementChild.onclick = onClick;
    list.append(item);
  }

  async search() {
    const query = this.input.value;
    const found = await python.packages("search", query);
    if (query !== this.input.value) return;
    this.results.textContent = "";
    for (const p of found || []) {
      this.row(this.results, p.name, p.summary, () => { this.input.value = p.name; this.lookUp(p.name); });
    }
  }

  async showInstalled() {
    const list = await python.packages("list");
    this.mine.textContent = "";
    for (const p of list || []) this.row(this.mine, `${p.name} ${p.version}`, "Remove", () => this.remove(p.name));
    if (!list?.length) this.mine.innerHTML = `<li class="muted">Nothing yet.</li>`;
  }

  async lookUp(name) {
    if (this.installing) return;
    this.say("Looking it up…");
    window.scrollTo(0, 0);
    let info;
    try {
      info = await python.packages("lookup", name);
    } catch (err) {
      this.say(err.message);
      return;
    }
    if (!info) return;
    this.details.innerHTML = `<p><b>${this.escape(info.name)}</b> ${this.escape(info.version)}<br>
      ${this.escape(info.summary)}</p><button class="primary">Install</button>`;
    this.details.querySelector("button").onclick = () => this.openModal("Install package",
      `<p>Install <b>${this.escape(info.name)}</b> from PyPI?</p>
       <p class="muted small">Packages run code. Check the name is spelled right and only install packages you trust.</p>`,
      [{ label: "Cancel" }, { label: "Install", primary: true, action: () => { this.install(info.name); } }]);
  }

  async install(name) {
    this.installing = true;
    this.say(`Installing ${name}…`);
    try {
      const done = await python.packages("install", name);
      this.say(done ? `✓ ${name} is installed. You can import it now.` : "The install was stopped. Try again.");
    } catch (err) {
      this.say(err.message);
    }
    this.installing = false;
    this.showInstalled();
  }

  remove(name) {
    if (this.installing) return;
    this.openModal("Remove package", `<p>Remove <b>${this.escape(name)}</b>?</p>`,
      [{ label: "Cancel" }, { label: "Remove", primary: true, action: () => { this.finishRemove(name); } }]);
  }

  async finishRemove(name) {
    await python.packages("remove", name);
    this.say("Restarting Python…");
    await python.restart();
    this.say(`${name} was removed.`);
    this.showInstalled();
  }
}
