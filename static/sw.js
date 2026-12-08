const CACHE_NAME = "livro-dos-fieis-v5";
const APP_SHELL = [
  "/",
  "/favicon.ico",
  "/manifest.json",
  "/static/css/styles.css?v=5",
  "/static/fonts/HoldMoney-Regular.ttf?v=3",
  "/static/fonts/FloralCapitals.ttf",
  "/static/img/eufonio.png",
  "/static/js/app.js?v=5",
  "/static/js/api.js?v=5",
  "/static/js/utils.js",
  "/static/js/diary.js?v=5",
  "/static/js/concert_form.js?v=5",
  "/static/js/analytics.js?v=5",
  "/static/js/catalog.js?v=5",
  "/static/js/fieis.js?v=5",
  "/static/icons/nav/diary.svg",
  "/static/icons/nav/new.svg",
  "/static/icons/nav/stats.png",
  "/static/icons/nav/catalog.svg",
  "/static/icons/nav/fieis.svg",
  "/static/icons/favicon.svg?v=3",
  "/static/icons/favicon-32.png?v=3",
  "/static/icons/icon.svg",
  "/static/icons/icon-192.png",
  "/static/icons/icon-512.png"
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) => cache.addAll(APP_SHELL))
      .catch(() => undefined)
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
        )
      )
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") {
    return;
  }

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) {
    return;
  }

  // Nunca cacheia rotas de API nem uploads protegidos
  if (url.pathname.startsWith("/api/") || url.pathname === "/docs" || url.pathname === "/openapi.json") {
    return;
  }

  // Estratégia network-first com fallback ao cache para o shell estático
  event.respondWith(
    fetch(request)
      .then((response) => {
        if (response && response.ok) {
          const clone = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(request, clone));
        }
        return response;
      })
      .catch(() =>
        caches.match(request).then((cached) => {
          if (cached) {
            return cached;
          }
          if (request.mode === "navigate") {
            return caches.match("/");
          }
          return new Response("Offline", { status: 503, statusText: "Offline" });
        })
      )
  );
});
