// Service worker: makes Python Tutor work offline and enables live input().
//
// 1. Offline: every file the app uses is kept in a cache on the device.
// 2. Live input(): the responses get the two headers that make the page
//    "cross-origin isolated" (GitHub Pages can't send them itself), so the
//    page and the Python worker can share memory while a program waits on input().
//
// tools/build_web.py fills in VERSION and the file lists. A new VERSION
// (new lessons or code) makes devices download the update on their next visit.

const VERSION = "__VERSION__";
const SHELL = __SHELL_FILES__;       // small files, cached at install
const LARGE = __LARGE_FILES__;       // Python itself, cached right after
const CACHE = `pytutor-${VERSION}`;
const WHEELS = "wheels-v1";          // installed packages: kept when the app updates

const isPackageFile = (url) => url.origin === "https://files.pythonhosted.org"
  || (url.origin === "https://cdn.jsdelivr.net" && url.pathname.startsWith("/pyodide/"));

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    await self.clients.claim();
    for (const name of await caches.keys()) {
      if (name.startsWith("pytutor-") && name !== CACHE) await caches.delete(name);
    }
    const cache = await caches.open(CACHE);
    for (const file of LARGE) {
      if (!(await cache.match(file))) {
        try { await cache.add(file); } catch { /* offline right now: fetched later */ }
      }
    }
  })());
});

function isolated(response) {
  if (!response || response.type === "opaque" || response.status === 0) return response;
  const headers = new Headers(response.headers);
  headers.set("Cross-Origin-Opener-Policy", "same-origin");
  headers.set("Cross-Origin-Embedder-Policy", "require-corp");
  headers.set("Cross-Origin-Resource-Policy", "same-origin");
  return new Response(response.body, { status: response.status, statusText: response.statusText, headers });
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method === "GET" && isPackageFile(url)) {
    event.respondWith((async () => {
      const wheels = await caches.open(WHEELS);
      const saved = await wheels.match(request);
      if (saved) return saved;
      const response = await fetch(request);
      if (response.ok) await wheels.put(request, response.clone());
      return response;
    })());
    return;
  }
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  event.respondWith((async () => {
    const cache = await caches.open(CACHE);
    const key = request.mode === "navigate" ? new URL("./", self.location).href : request;
    let response = await cache.match(key, { ignoreSearch: request.mode === "navigate" });
    if (!response) {
      try {
        response = await fetch(request);
        if (response.ok && request.mode !== "navigate") cache.put(request, response.clone());
      } catch {
        return new Response("You're offline, and this part of the app isn't saved on this device yet.",
          { status: 503, headers: { "Content-Type": "text/plain" } });
      }
    }
    return isolated(response);
  })());
});
