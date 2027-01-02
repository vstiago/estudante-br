importScripts("./vendor/ecobr/sw-runtime.js");

const CACHE_NAME = "estudante-br-v0.14.0-eco2";
const CATALOG_CACHE_NAME = "estudante-br-catalogs-runtime";

// Impede o SW de gravar shards/catálogos verificados antes da checagem SHA-256 em catalog-verified.js.
const VERIFIED_DATA_BYPASS_PATHS = [
  "/data/escolas/",
  "/data/prouni/",
  "./data/sisu-catalog.json.gz",
  "./data/tecnico-catalog.json.gz",
  "./data/enem-tri-curvas.json.gz",
  "./data/enem-percentis.json.gz",
  "./data/enem-itens-2023-2025.json.gz",
  "./data/enem-cadernos-2023-2025.json.gz",
  "./data/enem-habilidades.json.gz",
  "./data/enem-proprio-catalog.json.gz",
];

const PRECACHE_URLS = [
  "./",
  "./index.html",
  "./styles.css",
  "./vendor/ecobr/tokens.css",
  "./vendor/ecobr/components.css",
  "./vendor/ecobr/theme-init.js",
  "./vendor/ecobr/prefs.js",
  "./vendor/ecobr/eco-shell.js",
  "./vendor/ecobr/qrcode.js",
  "./vendor/ecobr/pii-guard.js",
  "./vendor/ecobr/decimal-math.js",
  "./vendor/ecobr/share-state-core.js",
  "./vendor/ecobr/share-card.js",
  "./vendor/ecobr/report-core.js",
  "./vendor/ecobr/shared-state-core.js",
  "./vendor/ecobr/compare-core.js",
  "./vendor/ecobr/webmcp-core.js",
  "./vendor/ecobr/sw-runtime.js",
  "./vendor/ecobr/catalog-loader.js",
  "./vendor/ecobr/text-params.js",
  "./vendor/ecobr/ecosystem.json",
  "./js/app.js",
  "./js/app/meta.js",
  "./js/app/loaders.js",
  "./js/app/hub-presets.js",
  "./js/app/state-forms.js",
  "./js/app/report-actions.js",
  "./js/app/ui-acesso-superior.js",
  "./js/app/ui-graduacao.js",
  "./js/app/ui-trabalho-direitos.js",
  "./js/app/ui-tecnico-eja.js",
  "./js/app/ui-educacao-basica.js",
  "./js/app/ui-redacao-estudo.js",
  "./js/money.js",
  "./js/catalog-verified.js",
  "./js/sisu-simulador.js",
  "./js/cotas.js",
  "./js/fies.js",
  "./js/prouni.js",
  "./js/prouni-ofertas.js",
  "./js/seriados.js",
  "./js/olimpiadas.js",
  "./js/cr-ira.js",
  "./js/extensao-acc.js",
  "./js/ies-privada.js",
  "./js/abnt.js",
  "./js/pos-graduacao.js",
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
  "./js/tri-cronograma.js",
  "./js/tri-3pl.js",
  "./js/tri-autopsia.js",
  "./js/tri-habilidades.js",
  "./js/enem-percentis.js",
  "./js/enem-proprio.js",
  "./js/acessibilidade-provas.js",
  "./js/creche-transporte.js",
  "./js/pack-builder.js",
  "./js/qrcode.js",
  "./js/share-card.js",
  "./js/share-state.js",
  "./js/shared-state.js",
  "./js/report-tools.js",
  "./js/webmcp.js",
  "./data/params.json",
  "./data/manifest.json",
  "./data/tecnico-manifest.json",
  "./data/escolas-manifest.json",
  "./data/prouni-manifest.json",
  "./data/enem-manifest.json",
  "./data/enem-proprio-manifest.json",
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

self.EcoBrSw.registerServiceWorker(self, {
  cachePrefix: "estudante-br-",
  cacheName: CACHE_NAME,
  extraKeepCaches: [CATALOG_CACHE_NAME],
  precacheUrls: PRECACHE_URLS,
  bypassPathPrefixes: VERIFIED_DATA_BYPASS_PATHS,
  offlineRedirectSingleSlug: true,
  networkFirstMatcher: (url) => {
    const p = url.pathname;
    return (
      p.endsWith("/") ||
      p.endsWith("/index.html") ||
      p.endsWith("/styles.css") ||
      p.includes("/js/") ||
      p.includes("/vendor/ecobr/") ||
      p.endsWith("/data/params.json") ||
      p.endsWith("/data/manifest.json") ||
      p.endsWith("/data/tecnico-manifest.json") ||
      p.endsWith("/data/escolas-manifest.json") ||
      p.endsWith("/data/prouni-manifest.json") ||
      p.endsWith("/data/enem-manifest.json") ||
      p.endsWith("/data/enem-proprio-manifest.json")
    );
  },
});
