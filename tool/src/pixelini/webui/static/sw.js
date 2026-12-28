// Lets the page work without a network. The network comes first, so an update is seen at once.
const CACHE = "pixelini";
const FILES = [
  "./", "style.css", "app.js", "page.js", "device-page.js", "convert.js", "clip.js", "media.js", "device.js", "tool.js", "store.js",
  "jersey-10.woff2", "icon.svg", "icon-192.png", "icon-512.png", "manifest.webmanifest",
];
self.addEventListener("install", (event) => {
  self.skipWaiting();
  event.waitUntil(caches.open(CACHE).then((cache) => cache.addAll(FILES)));
});
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));
self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET" || new URL(request.url).origin !== location.origin || request.url.includes("/firmware/")) return;
  event.respondWith(fetch(request).then((response) => {
    if (response.ok) { const copy = response.clone(); caches.open(CACHE).then((cache) => cache.put(request, copy)); }
    return response;
  }).catch(async () => (await caches.match(request, { ignoreSearch: true })) ?? Response.error()));
});
