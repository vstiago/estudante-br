const CACHE_NAME = "estudante-br-v0.7.1";
const PRECACHE_URLS = [
  "./",
  "./index.html",
  "./styles.css",
  "./js/theme-init.js",
  "./js/app.js",
  "./js/money.js",
  "./js/sisu-simulador.js",
  "./js/cotas.js",
  "./js/fies.js",
  "./js/bolsas.js",
  "./js/estagio.js",
  "./js/aprendiz.js",
  "./js/meia-entrada.js",
  "./js/tecnico.js",
  "./js/eja.js",
  "./js/frequencia.js",
  "./js/basica.js",
  "./js/escolas.js",
  "./js/material-escolar.js",
  "./js/tecnico-catalogo.js",
  "./js/redacao.js",
  "./js/estudo-sm2.js",
  "./js/pack-builder.js",
  "./js/qrcode.js",
  "./js/share-card.js",
  "./js/share-state.js",
  "./js/shared-state.js",
  "./js/report-tools.js",
  "./js/webmcp.js",
  "./data/params.json",
  "./data/manifest.json",
  "./data/sisu-catalog.json.gz",
  "./data/tecnico-catalog.json.gz",
  "./data/tecnico-manifest.json",
  "./data/escolas-manifest.json",
  "./data/demo-pack.estudante-pack.json.gz",
  "./data/demo-pack-manifest.json",
  "./manifest.webmanifest",
  "./llms.txt",
  "./llms-full.txt",
  "./og-image.png",
  "./icons/icon.svg",
  "./icons/icon-192.png",
  "./icons/icon-512.png",
  "./icons/icon-maskable-512.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches
      .open(CACHE_NAME)
      .then((cache) =>
        Promise.all(
          PRECACHE_URLS.map((assetUrl) =>
            fetch(new Request(assetUrl, { cache: "reload" })).then((response) => {
              if (!response.ok) {
                throw new Error(`Precache falhou para ${assetUrl}: ${response.status}`);
              }
              return cache.put(assetUrl, response);
            }),
          ),
        ),
      )
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) =>
        Promise.all(
          keys
            .filter((key) => key.startsWith("estudante-br-") && key !== CACHE_NAME)
            .map((staleKey) => caches.delete(staleKey)),
        ),
      )
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) {
    // Política Zero-PII: nunca intercepta nem encaminha requisições para terceiros.
    return;
  }

  const p = url.pathname;
  if (p.includes("/data/escolas/")) {
    // Shards estaduais são baixados sob demanda e verificados via SHA-256 em js/escolas.js.
    return;
  }
  const isNetworkFirst =
    request.mode === "navigate" ||
    p.endsWith("/") ||
    p.endsWith("/index.html") ||
    p.endsWith("/styles.css") ||
    p.includes("/js/") ||
    p.endsWith("/data/params.json") ||
    p.endsWith("/data/manifest.json") ||
    p.endsWith("/data/tecnico-manifest.json") ||
    p.endsWith("/data/escolas-manifest.json");

  if (isNetworkFirst) {
    const canonicalKey = new URL(url.pathname, url.origin).href;
    event.respondWith(
      fetch(request, { cache: "no-cache" })
        .then((response) => {
          if (response.ok) {
            const copy = response.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(canonicalKey, copy));
          }
          return response;
        })
        .catch(() =>
          caches
            .match(canonicalKey, { ignoreSearch: true })
            .then((cached) => cached || caches.match(request, { ignoreSearch: true }))
            .then((cached) => {
              if (cached) return cached;
              if (request.mode === "navigate") {
                return caches.match("./index.html");
              }
              return Response.error();
            }),
        ),
    );
    return;
  }

  event.respondWith(
    caches.match(request).then((cached) => {
      if (cached) {
        fetch(request)
          .then((response) => {
            if (response.ok) {
              caches.open(CACHE_NAME).then((cache) => cache.put(request, response));
            }
          })
          .catch(() => {});
        return cached;
      }
      return fetch(request).then((response) => {
        if (response.ok) {
          const copy = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(request, copy));
        }
        return response;
      });
    }),
  );
});
