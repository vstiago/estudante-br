// @ts-check
/**
 * Carregadores dinâmicos memoizados sob demanda para os 28 módulos, UI por domínio e ferramentas auxiliares.
 */

/** @typedef {Record<string, unknown>} DynamicModule */

/** @type {Map<string, Promise<unknown>>} */
const cache = new Map();

/**
 * @template T
 * @param {string} key
 * @param {() => Promise<T>} loaderFn
 * @returns {Promise<T>}
 */
function memoize(key, loaderFn) {
  const existing = cache.get(key);
  if (existing) {
    return /** @type {Promise<T>} */ (existing);
  }
  const promise = Promise.resolve()
    .then(loaderFn)
    .catch((err) => {
      if (cache.get(key) === promise) cache.delete(key);
      throw err;
    });
  cache.set(key, promise);
  return promise;
}

/** @type {Record<string, () => Promise<DynamicModule>>} */
export const ENGINE_LOADERS = {
  sisu: () => import("../sisu-simulador.js"),
  cotas: () => import("../cotas.js"),
  fies: () => import("../fies.js"),
  prouni: () => import("../prouni.js"),
  "prouni-ofertas": () => import("../prouni-ofertas.js"),
  seriados: () => import("../seriados.js"),
  olimpiadas: () => import("../olimpiadas.js"),
  "enem-proprio": () => import("../enem-proprio.js"),
  "cr-ira": () => import("../cr-ira.js"),
  "extensao-acc": () => import("../extensao-acc.js"),
  "ies-privada": () => import("../ies-privada.js"),
  abnt: () => import("../abnt.js"),
  "pos-graduacao": () => import("../pos-graduacao.js"),
  bolsas: () => import("../bolsas.js"),
  tecnico: () => import("../tecnico.js"),
  "catalogo-tecnico": () => import("../tecnico-catalogo.js"),
  eja: () => import("../eja.js"),
  frequencia: () => import("../frequencia.js"),
  basica: () => import("../basica.js"),
  escolas: () => import("../escolas.js"),
  "material-escolar": () => import("../material-escolar.js"),
  estagio: () => import("../estagio.js"),
  aprendiz: () => import("../aprendiz.js"),
  "meia-entrada": () => import("../meia-entrada.js"),
  redacao: () => import("../redacao.js"),
  estudo: () => import("../estudo-sm2.js"),
  "tri-cronograma": () => import("../tri-cronograma.js"),
  "tri-3pl": () => import("../tri-3pl.js"),
  "tri-autopsia": () => import("../tri-autopsia.js"),
  "tri-habilidades": () => import("../tri-habilidades.js"),
  "enem-percentis": () => import("../enem-percentis.js"),
  "acessibilidade-provas": () => import("../acessibilidade-provas.js"),
  "creche-transporte": () => import("../creche-transporte.js"),
  "pack-builder": () => import("../pack-builder.js"),
};

/** @type {Record<string, () => Promise<DynamicModule>>} */
export const UI_LOADERS = {
  "acesso-superior": () => import("./ui-acesso-superior.js"),
  graduacao: () => import("./ui-graduacao.js"),
  "trabalho-direitos": () => import("./ui-trabalho-direitos.js"),
  "tecnico-eja": () => import("./ui-tecnico-eja.js"),
  "educacao-basica": () => import("./ui-educacao-basica.js"),
  "redacao-estudo": () => import("./ui-redacao-estudo.js"),
};

/** @type {Record<string, string>} */
export const SLUG_TO_UI_GROUP = {
  sisu: "acesso-superior",
  cotas: "acesso-superior",
  fies: "acesso-superior",
  prouni: "acesso-superior",
  seriados: "acesso-superior",
  olimpiadas: "acesso-superior",
  "enem-proprio": "acesso-superior",
  "cr-ira": "graduacao",
  "extensao-acc": "graduacao",
  "ies-privada": "graduacao",
  abnt: "graduacao",
  "pos-graduacao": "graduacao",
  bolsas: "acesso-superior",
  estagio: "trabalho-direitos",
  aprendiz: "trabalho-direitos",
  "meia-entrada": "trabalho-direitos",
  "acessibilidade-provas": "trabalho-direitos",
  tecnico: "tecnico-eja",
  "catalogo-tecnico": "tecnico-eja",
  eja: "tecnico-eja",
  frequencia: "educacao-basica",
  basica: "educacao-basica",
  escolas: "educacao-basica",
  "material-escolar": "educacao-basica",
  "creche-transporte": "educacao-basica",
  redacao: "redacao-estudo",
  estudo: "redacao-estudo",
  "tri-cronograma": "redacao-estudo",
};

/** @type {Record<string, string>} */
export const SIMPLE_RUNNERS = {
  cotas: "runCotas",
  fies: "runFies",
  prouni: "runProuni",
  seriados: "runSeriados",
  olimpiadas: "runOlimpiadas",
  "enem-proprio": "runEnemProprio",
  "cr-ira": "runCrIra",
  "extensao-acc": "runExtensaoAcc",
  "ies-privada": "runIesPrivada",
  abnt: "runAbnt",
  "pos-graduacao": "runPosGraduacao",
  bolsas: "runBolsas",
  estagio: "runEstagio",
  aprendiz: "runAprendiz",
  "meia-entrada": "runMeiaEntrada",
  "acessibilidade-provas": "runAcessibilidadeProvas",
  tecnico: "runTecnico",
  "catalogo-tecnico": "runCatalogoTecnico",
  eja: "runEja",
  frequencia: "runFrequencia",
  basica: "runBasica",
  "material-escolar": "runMaterialEscolar",
  "creche-transporte": "runCrecheTransporte",
  redacao: "runRedacao",
  "tri-cronograma": "runTriCronograma",
};

/**
 * @param {string} key
 * @returns {Promise<DynamicModule>}
 */
export async function loadEngine(key) {
  const loader = ENGINE_LOADERS[key];
  if (!loader) {
    throw new Error(`Motor desconhecido para carregamento dinâmico: '${key}'.`);
  }
  return memoize(`engine:${key}`, loader);
}

/**
 * @param {string} groupKey
 * @returns {Promise<DynamicModule>}
 */
export async function loadUiChunk(groupKey) {
  const loader = UI_LOADERS[groupKey];
  if (!loader) {
    throw new Error(`Grupo de interface desconhecido: '${groupKey}'.`);
  }
  return memoize(`ui:${groupKey}`, loader);
}

/**
 * @param {string} slug
 * @returns {Promise<DynamicModule>}
 */
export async function loadUiForSlug(slug) {
  const groupKey = SLUG_TO_UI_GROUP[slug];
  if (!groupKey) {
    throw new Error(`Módulo desconhecido: '${slug}'.`);
  }
  return loadUiChunk(groupKey);
}

/** @returns {Promise<DynamicModule>} */
export function loadReportTools() {
  return memoize("mod:report-tools", () => import("../report-tools.js"));
}

/** @returns {Promise<typeof import("../share-card.js")>} */
export function loadShareCard() {
  return memoize("mod:share-card", () => import("../share-card.js"));
}

/** @returns {Promise<typeof import("../share-state.js")>} */
export function loadShareState() {
  return memoize("mod:share-state", () => import("../share-state.js"));
}

/** @returns {Promise<typeof import("../shared-state.js")>} */
export function loadSharedState() {
  return memoize("mod:shared-state", () => import("../shared-state.js"));
}

/** @returns {Promise<DynamicModule>} */
export function loadReportActions() {
  return memoize("app:report-actions", () => import("./report-actions.js"));
}

/** @returns {Promise<DynamicModule>} */
export function loadHubPresets() {
  return memoize("app:hub-presets", () => import("./hub-presets.js"));
}

/** @returns {Promise<DynamicModule>} */
export function loadStateForms() {
  return memoize("app:state-forms", () => import("./state-forms.js"));
}

/** @returns {Promise<DynamicModule>} */
export function loadWebMcp() {
  return memoize("mod:webmcp", () => import("../webmcp.js"));
}

/**
 * Carrega `./data/prouni-manifest.json` sob demanda com fallback gracioso `awaiting_snapshot`.
 * @param {typeof globalThis.fetch} [fetchImpl]
 * @returns {Promise<Record<string, any>>}
 */
export function loadProuniManifest(fetchImpl) {
  const doFetch = fetchImpl ?? globalThis.fetch;
  const loader = async () => {
    if (typeof doFetch !== "function") {
      return { status: "awaiting_snapshot", ufs: {}, edicoes: [] };
    }
    try {
      const resp = await doFetch("./data/prouni-manifest.json");
      if (!resp.ok) {
        return { status: "awaiting_snapshot", ufs: {}, edicoes: [] };
      }
      const parsed = await resp.json();
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        return { status: "awaiting_snapshot", ufs: {}, edicoes: [] };
      }
      return parsed;
    } catch {
      return { status: "awaiting_snapshot", ufs: {}, edicoes: [] };
    }
  };
  return fetchImpl ? loader() : memoize("data:prouni-manifest", loader);
}

/** @returns {void} */
export function clearLoaderCacheForTests() {
  cache.clear();
}
