/**
 * Carregadores dinâmicos memoizados sob demanda para os 27 módulos, UI por domínio e ferramentas auxiliares.
 */

const cache = new Map();

function memoize(key, loaderFn) {
  if (!cache.has(key)) {
    const promise = Promise.resolve()
      .then(loaderFn)
      .catch((err) => {
        if (cache.get(key) === promise) cache.delete(key);
        throw err;
      });
    cache.set(key, promise);
  }
  return cache.get(key);
}

export const ENGINE_LOADERS = {
  sisu: () => import("../sisu-simulador.js"),
  cotas: () => import("../cotas.js"),
  fies: () => import("../fies.js"),
  prouni: () => import("../prouni.js"),
  seriados: () => import("../seriados.js"),
  olimpiadas: () => import("../olimpiadas.js"),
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
  "acessibilidade-provas": () => import("../acessibilidade-provas.js"),
  "creche-transporte": () => import("../creche-transporte.js"),
  "pack-builder": () => import("../pack-builder.js"),
};

export const UI_LOADERS = {
  "acesso-superior": () => import("./ui-acesso-superior.js"),
  graduacao: () => import("./ui-graduacao.js"),
  "trabalho-direitos": () => import("./ui-trabalho-direitos.js"),
  "tecnico-eja": () => import("./ui-tecnico-eja.js"),
  "educacao-basica": () => import("./ui-educacao-basica.js"),
  "redacao-estudo": () => import("./ui-redacao-estudo.js"),
};

export const SLUG_TO_UI_GROUP = {
  sisu: "acesso-superior",
  cotas: "acesso-superior",
  fies: "acesso-superior",
  prouni: "acesso-superior",
  seriados: "acesso-superior",
  olimpiadas: "acesso-superior",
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

export const SIMPLE_RUNNERS = {
  cotas: "runCotas",
  fies: "runFies",
  prouni: "runProuni",
  seriados: "runSeriados",
  olimpiadas: "runOlimpiadas",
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

export async function loadEngine(key) {
  const loader = ENGINE_LOADERS[key];
  if (!loader) {
    throw new Error(`Motor desconhecido para carregamento dinâmico: '${key}'.`);
  }
  return memoize(`engine:${key}`, loader);
}

export async function loadUiChunk(groupKey) {
  const loader = UI_LOADERS[groupKey];
  if (!loader) {
    throw new Error(`Grupo de interface desconhecido: '${groupKey}'.`);
  }
  return memoize(`ui:${groupKey}`, loader);
}

export async function loadUiForSlug(slug) {
  const groupKey = SLUG_TO_UI_GROUP[slug];
  if (!groupKey) {
    throw new Error(`Módulo desconhecido: '${slug}'.`);
  }
  return loadUiChunk(groupKey);
}

export function loadReportTools() {
  return memoize("mod:report-tools", () => import("../report-tools.js"));
}

export function loadShareCard() {
  return memoize("mod:share-card", () => import("../share-card.js"));
}

export function loadShareState() {
  return memoize("mod:share-state", () => import("../share-state.js"));
}

export function loadSharedState() {
  return memoize("mod:shared-state", () => import("../shared-state.js"));
}

export function loadReportActions() {
  return memoize("app:report-actions", () => import("./report-actions.js"));
}

export function loadHubPresets() {
  return memoize("app:hub-presets", () => import("./hub-presets.js"));
}

export function loadStateForms() {
  return memoize("app:state-forms", () => import("./state-forms.js"));
}

export function loadWebMcp() {
  return memoize("mod:webmcp", () => import("../webmcp.js"));
}

export function clearLoaderCacheForTests() {
  cache.clear();
}
