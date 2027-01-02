// @ts-check
/**
 * Metadados, presets, guias de triagem e utilitários compartilhados de UI do estudante-br.
 */

/**
 * @typedef {object} ToolMetaEntry
 * @property {string} title
 * @property {string} category
 * @property {boolean} showIcs
 * @property {string[]} keywords
 */

/**
 * @typedef {object} LegalCitation
 * @property {string} norma
 * @property {string} dispositivo
 * @property {string | null} [url_oficial]
 * @property {string | null} [resumo]
 */

export const STORAGE_KEY = "estudante_br_state_v1";
export const CHECKLIST_KEY = "estudante_br_checklist_v1";
export const LEGACY_THEME_KEY = "estudante_br_theme_v1";
export const LEGACY_FONT_SCALE_STORAGE_KEY = "estudante_br_font_scale_v1";

export const TAB_SLUGS = [
  "sisu",
  "cotas",
  "prouni",
  "fies",
  "seriados",
  "olimpiadas",
  "enem-proprio",
  "cr-ira",
  "extensao-acc",
  "ies-privada",
  "abnt",
  "pos-graduacao",
  "bolsas",
  "tecnico",
  "catalogo-tecnico",
  "eja",
  "frequencia",
  "basica",
  "escolas",
  "material-escolar",
  "creche-transporte",
  "estagio",
  "aprendiz",
  "meia-entrada",
  "acessibilidade-provas",
  "redacao",
  "estudo",
  "tri-cronograma",
];

/** @type {Record<string, ToolMetaEntry>} */
export const TOOL_META = {
  sisu: { title: "Simulador SISU Multi-ENEM (2024–2026) & e-MEC", category: "ENEM & Vestibular", showIcs: true, keywords: ["enem", "nota corte", "emec", "universidade", "faculdade"] },
  cotas: { title: "Nova Lei de Cotas (Lei nº 14.723/2023) & Checklist", category: "ENEM & Vestibular", showIcs: true, keywords: ["ppi", "renda", "cadunico", "pcd", "escola publica"] },
  prouni: { title: "Simulador ProUni Completo (Lei nº 11.096 & 14.350)", category: "ENEM & Vestibular", showIcs: true, keywords: ["prouni", "bolsa 100", "bolsa 50", "professor", "renda", "cotas"] },
  fies: { title: "Simulador Financeiro FIES / FIES Social & ProUni 50%", category: "ENEM & Vestibular", showIcs: true, keywords: ["bolsa", "financiamento", "mensalidade", "prouni", "medicina"] },
  seriados: { title: "Vestibulares Seriados (PAS-UnB, PISM, SSA, Provão SP, PSC)", category: "ENEM & Vestibular", showIcs: false, keywords: ["pas", "unb", "pism", "ufjf", "ssa", "upe", "provao paulista", "psc", "ufam"] },
  olimpiadas: { title: "Vagas Olímpicas & Calendário Científico (OBMEP/OBI/OBF)", category: "ENEM & Vestibular", showIcs: true, keywords: ["olimpiada", "obmep", "obi", "obf", "onhb", "oba", "medalha", "vagas olimpicas"] },
  "enem-proprio": { title: "ENEM fora do SISU (USP, Unicamp, Unesp & guias)", category: "ENEM & Vestibular", showIcs: true, keywords: ["usp", "fuvest", "unicamp", "comvest", "unesp", "vunesp", "unb", "ufpa", "uerj", "enem fora do sisu"] },
  "cr-ira": { title: "CR / IRA / CRA, Conversor de Escalas & Jubilamento", category: "Ensino Superior & Pós", showIcs: false, keywords: ["cr", "ira", "cra", "gpa", "mencao", "unb", "jubilamento", "trancamento"] },
  "extensao-acc": { title: "Horas Complementares (ACC) & Extensão 10% (Res. 7/2018)", category: "Ensino Superior & Pós", showIcs: false, keywords: ["acc", "aacc", "extensao", "curricularizacao", "horas complementares", "tcc"] },
  "ies-privada": { title: "Escudo do Ensino Superior Privado (Diploma, Retenção & Ex Officio)", category: "Ensino Superior & Pós", showIcs: false, keywords: ["faculdade privada", "diploma", "retencao", "inadimplencia", "ex officio", "reajuste"] },
  abnt: { title: "Gerador & Validador ABNT Offline (NBR 6023 / 10520:2023)", category: "Ensino Superior & Pós", showIcs: false, keywords: ["abnt", "nbr 6023", "nbr 10520", "nbr 14724", "tcc", "referencias", "citacao"] },
  "pos-graduacao": { title: "Pós-Graduação: Bolsas CAPES/CNPq, Lei 14.925 & Sucupira", category: "Ensino Superior & Pós", showIcs: false, keywords: ["mestrado", "doutorado", "capes", "cnpq", "sucupira", "ppg", "maternidade", "14925", "133"] },
  bolsas: { title: "PNAES (Lei nº 14.914/2024) & Acúmulo de Bolsas", category: "Ensino Superior & Pós", showIcs: false, keywords: ["pibic", "pibid", "permanencia", "moradia", "auxilio"] },
  tecnico: { title: "Ensino Técnico: IFs, Cotas, Partiu IF & ETEC", category: "Técnico & EJA", showIcs: true, keywords: ["instituto federal", "cefet", "etec", "vestibulinho", "partiu if"] },
  "catalogo-tecnico": { title: "Catálogo Técnico Público (Rede Federal, ETEC & CNCT)", category: "Técnico & EJA", showIcs: false, keywords: ["cursos", "cnct", "if", "etec", "catalogo"] },
  eja: { title: "EJA, ENCCEJA & Certificação ENEM (Portarias INEP 7 e 15/2026)", category: "Técnico & EJA", showIcs: true, keywords: ["encceja", "proeja", "diploma", "supletivo", "inep"] },
  frequencia: { title: "Frequência Escolar (60%/75%/80%), Afastamentos & Novo EM", category: "Educação Básica", showIcs: true, keywords: ["faltas", "pe de meia", "atestado", "gestante", "novo ensino medio"] },
  basica: { title: "Corte Etário (31/03), Vaga, AEE/Inclusão & Lei 15.100", category: "Educação Básica", showIcs: false, keywords: ["creche", "pre escola", "aee", "celular", "idade"] },
  escolas: { title: "Buscador de Escolas Básicas por UF (Censo Escolar + IDEB)", category: "Educação Básica", showIcs: false, keywords: ["ideb", "censo escolar", "aee", "municipio", "inep"] },
  "material-escolar": { title: "Auditor de Material Escolar (12.886) & Escola Privada (9.870)", category: "Educação Básica", showIcs: false, keywords: ["lista material", "mensalidade", "reajuste", "procon"] },
  "creche-transporte": { title: "Creche (Tema 548 STF), Transporte (PNATE) & Merenda (PNAE)", category: "Educação Básica", showIcs: false, keywords: ["creche", "fila", "pnate", "transporte escolar", "pnae", "merenda", "tema 548"] },
  estagio: { title: "Lei do Estágio (11.788/2008): Jornada, Recesso & Fraude CLT", category: "Estágio & Direitos", showIcs: false, keywords: ["bolsa auxilio", "recesso", "clt", "carga horaria", "tce"] },
  aprendiz: { title: "Jovem Aprendiz (CLT 428–433): Piso, FGTS 2% & BPC/PBF", category: "Estágio & Direitos", showIcs: false, keywords: ["fgts", "bpc", "bolsa familia", "salario minimo", "clt"] },
  "meia-entrada": { title: "Meia-Entrada (CIE/DNE), ID Jovem & Passe Livre por UF", category: "Estágio & Direitos", showIcs: false, keywords: ["cie", "dne", "id jovem", "transporte", "carteirinha"] },
  "acessibilidade-provas": { title: "Acessibilidade em Provas (ENEM, Vestibulares & Concursos)", category: "Estágio & Direitos", showIcs: false, keywords: ["atendimento especializado", "tempo adicional", "lactante", "sabatista", "libras", "braille", "tdah", "lbi"] },
  redacao: { title: "Redação ENEM (Grade INEP & SISU)", category: "Estudo & Redação", showIcs: true, keywords: ["competencias", "c5", "nota zero", "nota mil", "enem"] },
  estudo: { title: "Simulado Offline, Caderno de Erros & Revisão Inteligente", category: "Estudo & Redação", showIcs: true, keywords: ["questoes", "sm2", "flashcards", "pack", "simulado"] },
  "tri-cronograma": { title: "Estimador TRI (Acertos -> Faixa) & Cronograma .ics", category: "Estudo & Redação", showIcs: true, keywords: ["tri", "acertos", "enem", "cronograma", "ics", "plano de estudo", "sm2"] },
};

/** @type {Record<string, readonly [string, string]>} */
export const SITUACAO_LABELS = {
  acima_do_corte: ["Acima do corte", "badge-green"],
  proximo_ao_corte: ["Próximo (<= 15)", "badge-amber"],
  abaixo_do_corte: ["Abaixo do corte", "badge-red"],
  sem_corte_historico: ["Sem corte", "badge-blue"],
  inelegivel_minimo: ["Abaixo mínimo", "badge-red"],
};

/** @type {Record<string, readonly [string, string]>} */
export const PAE_LABELS = {
  prioridade_maxima: ["Prioridade Máxima (<= 0,5 SM)", "badge-green"],
  prioridade: ["Prioridade PAE/PNAES", "badge-green"],
  sem_prioridade_renda: ["Sem prioridade por renda (> 1 SM)", "badge-amber"],
  nao_se_aplica_privada: ["IES privada (ver ProUni/IES)", "badge-blue"],
};

/** @type {Record<string, readonly [string, string]>} */
export const ACUMULO_LABELS = {
  permitido: ["Permitido", "badge-green"],
  permitido_com_condicao: ["Permitido com condição", "badge-amber"],
  proibido: ["Proibido", "badge-red"],
  programa_encerrado: ["Programa encerrado", "badge-blue"],
};

/** @type {Record<string, string>} */
export const BOLSAS_LABELS = {
  pbp: "Bolsa Permanência (PBP MEC)",
  auxilio_pnaes: "Auxílio PNAES / PAE",
  pibic: "PIBIC / IC (CNPq)",
  pibid: "PIBID (CAPES)",
  residencia_pedagogica: "Residência Pedagógica",
  pe_de_meia_licenciaturas: "Pé-de-Meia Licenciaturas",
  capes_pos: "CAPES Pós-Graduação",
  estagio: "Estágio Remunerado",
  clt_geral: "Emprego CLT (fora da IES)",
  clt_ies_ou_escola_parceira: "CLT na IES/Escola Parceira",
};

/**
 * @param {unknown} value
 * @returns {string}
 */
export function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/** @returns {string} */
export function getBasePath() {
  return document.body?.dataset?.basePath || "./";
}

/**
 * @template T
 * @param {string} key
 * @param {T} fallback
 * @returns {T}
 */
export function loadJsonStorage(key, fallback) {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? /** @type {T} */ (JSON.parse(raw)) : fallback;
  } catch {
    return fallback;
  }
}

/**
 * @param {string} key
 * @param {unknown} val
 * @returns {void}
 */
export function saveJsonStorage(key, val) {
  try {
    window.localStorage.setItem(key, JSON.stringify(val));
  } catch {
    // Ignora falha de quota/modo privado
  }
}

/**
 * @param {readonly LegalCitation[] | null | undefined} citations
 * @param {string} aviso
 * @returns {string}
 */
export function renderCitations(citations, aviso) {
  const items = (citations || [])
    .map((c) => {
      const link = c.url_oficial
        ? ` — <a href="${esc(c.url_oficial)}" target="_blank" rel="noopener">Fonte oficial ↗</a>`
        : "";
      return `<li><strong>${esc(c.norma)}</strong> (${esc(c.dispositivo)})${link}${c.resumo ? `<br /><span>${esc(c.resumo)}</span>` : ""}</li>`;
    })
    .join("");
  return `
    <details class="legal-drawer">
      <summary>Base legal e fontes oficiais (${(citations || []).length})</summary>
      <ul class="citation-list">${items}</ul>
    </details>
    <p class="disclaimer">${esc(aviso)}</p>
  `;
}

/**
 * @param {readonly string[] | null | undefined} alertas
 * @param {string} [type]
 * @returns {string}
 */
export function renderAlerts(alertas, type = "alert-amber") {
  return (alertas || [])
    .map((msg) => `<div class="alert-box ${type}">${esc(msg)}</div>`)
    .join("");
}

/**
 * @param {unknown} value
 * @returns {string}
 */
export function foldText(value) {
  return String(value || "")
    .trim()
    .toUpperCase()
    .replace(/\s+/g, " ")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "");
}

/**
 * @param {number | string | null | undefined} value
 * @returns {string}
 */
export function formatBrlShort(value) {
  const num = Number(value || 0);
  const [intPart, decPart] = num.toFixed(2).split(".");
  const sign = intPart.startsWith("-") ? "-" : "";
  const digits = sign ? intPart.slice(1) : intPart;
  const grouped = digits.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `R$ ${sign}${grouped},${decPart}`;
}

export const SHARED_CONTROL_IDS = new Set([
  "sisu-uf",
  "prouni-uf",
  "meia-uf",
  "tec-etec-uf",
  "eja-cert-uf",
  "eja-rotas-uf",
  "cattec-uf",
  "esc-uf",
  "tri-uf",
  "cotas-renda",
  "prouni-renda",
  "fies-renda",
  "bolsas-renda",
  "tec-cotas-renda",
  "tec-partiu-renda",
  "meia-renda-total",
  "cotas-pessoas",
  "prouni-pessoas",
  "fies-pessoas",
  "bolsas-pessoas",
  "tec-cotas-pessoas",
  "tec-partiu-pessoas",
  "cotas-cadunico",
  "fies-cadunico",
  "meia-cadunico",
  "tec-cotas-cadunico",
  "tec-partiu-cadunico",
  "eja-rotas-cadunico",
  "cotas-escola-publica",
  "ep-escola-publica",
  "tec-etec-publica",
  "tec-cotas-fundamental",
  "tec-partiu-publico",
  "cotas-pcd",
  "prouni-pcd",
  "ep-pcd",
  "bolsas-pcd",
  "estagio-pcd",
  "aprendiz-pcd",
  "meia-pcd",
  "tec-etec-pcd",
  "tec-cotas-pcd",
  "tec-partiu-pcd",
  "cotas-idade",
  "meia-idade",
  "aprendiz-idade",
  "tec-cotas-idade",
  "eja-cert-idade",
  "eja-rotas-idade",
]);

/**
 * @param {Document} [doc]
 * @returns {void}
 */
export function syncHubFilterCounts(doc = document) {
  const allCards = [...doc.querySelectorAll(".hub-card[data-tool]")];
  /** @type {Record<string, number>} */
  const counts = { all: allCards.length };
  allCards.forEach((card) => {
    const g = card.getAttribute("data-group") || "";
    if (g) counts[g] = (counts[g] || 0) + 1;
  });
  doc.querySelectorAll("[data-group-filter]").forEach((btn) => {
    const g = btn.getAttribute("data-group-filter") || "all";
    const n = counts[g] ?? 0;
    const baseLabel = (btn.textContent || "").replace(/\s*\(\d+\)\s*$/, "").trim();
    if (baseLabel) btn.textContent = `${baseLabel} (${n})`;
  });
}

