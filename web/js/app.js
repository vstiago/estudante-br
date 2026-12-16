/**
 * Orquestrador principal do PWA 100% Offline e Zero-PII do estudante-br.
 * Conecta as 12 calculadoras ES modules, filtro por perfil, WAI-ARIA tabs, guarda Zero-PII e armazenamento local.
 */

import { calcularDireitosAprendiz } from "./aprendiz.js";
import {
  calcularCorteEtarioEVaga,
  verificarInclusaoAee,
  verificarLei15100Dispositivos,
} from "./basica.js";
import { verificarPnaesEAcumuloBolsas } from "./bolsas.js";
import { classificarCotasSisu } from "./cotas.js";
import { avaliarCertificacaoEja, orientarRotasEja } from "./eja.js";
import { buscarEscolasBasica, isEscolasUfCached, loadEscolasUf } from "./escolas.js";
import { calcularDireitosEstagio } from "./estagio.js";
import { simularFiesFinanceiro } from "./fies.js";
import {
  avaliarFrequenciaMultiRegra,
  conferirCargaNovoEnsinoMedio,
  verificarAfastamentoLegal,
} from "./frequencia.js";
import { auditarListaMaterial, verificarEscolaPrivada } from "./material-escolar.js";
import { consultarMeiaEntradaEPasseLivre } from "./meia-entrada.js";
import { detectPII, foldText, formatBRL } from "./money.js";
import { avaliarRubricaRedacaoEnem } from "./redacao.js";
import {
  buildEstudanteCalendarIcs,
  buildPlainTextSummary,
  buildProtocolDraft,
  collectPanelParameters,
  extractResultLines,
  getCompanionLinks,
  mountReportToolbar,
  populatePrintDossier,
  renderShareQrInto,
  triggerIcsDownload,
} from "./report-tools.js";
import {
  calcularRevisaoSm2,
  decodePackArrayBuffer,
  deletePackFromStore,
  exportEstudoProgressJson,
  getDefaultEstudoStore,
  importEstudoProgressJson,
  listDueAndErrorCards,
  loadSameOriginPack,
  recordStudyOutcome,
  validarPacoteEstudante,
  wipeEstudoStore,
} from "./estudo-sm2.js";
import {
  CSV_TEMPLATE_SAMPLE,
  buildByoAiPackPrompt,
  buildCustomEstudantePack,
  encodePackToGzipBytes,
  parseAndValidatePastedPackJson,
  parseQuestionsCsv,
} from "./pack-builder.js";
import { buildSafeCardPayload, downloadResultCardPng } from "./share-card.js";
import { buildShareUrl, decodeShareFragment } from "./share-state.js";
import {
  applySharedProfileToDoc,
  clearSharedProfile,
  syncControlToShared,
} from "./shared-state.js";
import {
  avaliarEstrategiaDuasOpcoes,
  detectarIesForaDoSisu,
  loadSisuCatalog,
  simularSisuMultiEnem,
} from "./sisu-simulador.js";
import { consultarCatalogoTecnico, loadTecnicoCatalog } from "./tecnico-catalogo.js";
import {
  calcularVestibulinhoEtec,
  classificarCotasTecnico,
  verificarPartiuIf,
} from "./tecnico.js";
import { registerEstudanteWebMcp } from "./webmcp.js";

const STORAGE_KEY = "estudante_br_state_v1";
const CHECKLIST_KEY = "estudante_br_checklist_v1";
const THEME_KEY = "ecobr:theme";
const LEGACY_THEME_KEY = "estudante_br_theme_v1";
const FONT_SCALE_STORAGE_KEY = "ecobr:font";
const LEGACY_FONT_SCALE_STORAGE_KEY = "estudante_br_font_scale_v1";
const FONT_SCALES = ["sm", "md", "lg", "xl"];

const TAB_SLUGS = [
  "sisu",
  "cotas",
  "fies",
  "bolsas",
  "tecnico",
  "catalogo-tecnico",
  "eja",
  "frequencia",
  "basica",
  "escolas",
  "material-escolar",
  "estagio",
  "aprendiz",
  "meia-entrada",
  "redacao",
  "estudo",
];

const TOOL_META = {
  sisu: { title: "Simulador SISU Multi-ENEM (2024–2026) & e-MEC", category: "Ensino Superior", showIcs: true },
  cotas: { title: "Nova Lei de Cotas (Lei nº 14.723/2023) & Checklist", category: "Ensino Superior", showIcs: true },
  fies: { title: "Simulador Financeiro FIES / FIES Social & ProUni 50%", category: "Ensino Superior", showIcs: true },
  bolsas: { title: "PNAES (Lei nº 14.914/2024) & Acúmulo de Bolsas", category: "Ensino Superior", showIcs: false },
  tecnico: { title: "Ensino Técnico: IFs, Cotas, Partiu IF & ETEC", category: "Técnico & EJA", showIcs: true },
  "catalogo-tecnico": { title: "Catálogo Técnico Público (Rede Federal, ETEC & CNCT)", category: "Técnico & EJA", showIcs: false },
  eja: { title: "EJA, ENCCEJA & Certificação ENEM (Portarias INEP 7 e 15/2026)", category: "Técnico & EJA", showIcs: true },
  frequencia: { title: "Frequência Escolar (60%/75%/80%), Afastamentos & Novo EM", category: "Educação Básica", showIcs: true },
  basica: { title: "Corte Etário (31/03), Vaga, AEE/Inclusão & Lei 15.100", category: "Educação Básica", showIcs: false },
  escolas: { title: "Buscador de Escolas Básicas por UF (Censo Escolar + IDEB)", category: "Educação Básica", showIcs: false },
  "material-escolar": { title: "Auditor de Material Escolar (12.886) & Escola Privada (9.870)", category: "Educação Básica", showIcs: false },
  estagio: { title: "Lei do Estágio (11.788/2008): Jornada, Recesso & Fraude CLT", category: "Estágio & Direitos", showIcs: false },
  aprendiz: { title: "Jovem Aprendiz (CLT 428–433): Piso, FGTS 2% & BPC/PBF", category: "Estágio & Direitos", showIcs: false },
  "meia-entrada": { title: "Meia-Entrada (CIE/DNE), ID Jovem & Passe Livre por UF", category: "Estágio & Direitos", showIcs: false },
  redacao: { title: "Redação ENEM (Grade INEP & SISU)", category: "Estudo & Redação", showIcs: true },
  estudo: { title: "Simulado Offline, Caderno de Erros & Revisão Inteligente", category: "Estudo & Redação", showIcs: true },
};

const TRIAGE_GUIDES = {
  universidade: {
    summary: "Para ingresso e permanência no Ensino Superior, siga esta ordem prática:",
    tools: [
      { slug: "cotas", label: "1. Conferir Lei de Cotas & Checklist" },
      { slug: "sisu", label: "2. Simular SISU Multi-ENEM & e-MEC" },
      { slug: "fies", label: "3. Simular FIES / ProUni 50%" },
      { slug: "bolsas", label: "4. Consultar PNAES & Bolsas" },
    ],
  },
  tecnico: {
    summary: "Para Institutos Federais, CEFETs e ETECs:",
    tools: [
      { slug: "catalogo-tecnico", label: "1. Buscar Cursos Públicos (CNCT)" },
      { slug: "tecnico", label: "2. Simular Cotas IF, Partiu IF & ETEC" },
      { slug: "aprendiz", label: "3. Ver Jovem Aprendiz" },
    ],
  },
  eja: {
    summary: "Para concluir Ensino Fundamental ou Médio de forma acelerada:",
    tools: [
      { slug: "eja", label: "1. Avaliar ENCCEJA / ENEM & Rotas EJA" },
      { slug: "catalogo-tecnico", label: "2. Ver Técnico Integrado / PROEJA" },
      { slug: "frequencia", label: "3. Conferir Frequência EJA (60%)" },
    ],
  },
  basica: {
    summary: "Para direitos na Educação Básica (Infantil, Fundamental e Médio):",
    tools: [
      { slug: "basica", label: "1. Corte 31/03, Vaga, AEE & Celular" },
      { slug: "frequencia", label: "2. Frequência 60/75/80% (Pé-de-Meia)" },
      { slug: "material-escolar", label: "3. Auditar Material & Escola Privada" },
      { slug: "escolas", label: "4. Buscar Escolas com AEE/IDEB na UF" },
    ],
  },
  trabalho: {
    summary: "Para estágio, aprendizagem e benefícios de cultura/transporte:",
    tools: [
      { slug: "estagio", label: "1. Lei do Estágio & Fraude CLT" },
      { slug: "aprendiz", label: "2. Jovem Aprendiz (FGTS 2% & BPC)" },
      { slug: "meia-entrada", label: "3. Meia-Entrada CIE, ID Jovem & Passe" },
    ],
  },
  estudo: {
    summary: "Para treino offline rumo ao ENEM, ENCCEJA ou Vestibulinho sem enviar dados:",
    tools: [
      { slug: "redacao", label: "1. Avaliar Redação ENEM (INEP + SISU)" },
      { slug: "estudo", label: "2. Fazer Simulado e Revisão Inteligente" },
      { slug: "sisu", label: "3. Projetar Nota no Simulador SISU" },
    ],
  },
};

const PRESETS = {
  "sisu-eng-multi": {
    slug: "sisu",
    enemEditions: [
      { ano: 2024, linguagens: "655", humanas: "665", natureza: "645", matematica: "730", redacao: "840", treineiro: false },
      { ano: 2026, linguagens: "695", humanas: "690", natureza: "685", matematica: "780", redacao: "920", treineiro: false },
    ],
    fields: { "sisu-curso": "Engenharia", "sisu-uf": "SP", "sisu-limite": "10", "sisu-ocultar-alerta": true },
  },
  "cotas-lb-ppi": {
    slug: "cotas",
    fields: {
      "cotas-escola-publica": true,
      "cotas-privada": false,
      "cotas-renda": "3200",
      "cotas-pessoas": "4",
      "cotas-ppi": "pardo",
      "cotas-cadunico": true,
      "cotas-pcd": false,
    },
  },
  "fies-social-med": {
    slug: "fies",
    fields: {
      "fies-mensalidade": "11500",
      "fies-semestres": "12",
      "fies-medicina": true,
      "fies-renda": "2100",
      "fies-pessoas": "3",
      "fies-cadunico": true,
      "fies-nota-enem": "710",
      "fies-redacao": "860",
    },
  },
  "etec-pontuacao": {
    slug: "tecnico",
    submode: "etec",
    fields: {
      "tec-etec-acertos": "38",
      "tec-etec-total": "50",
      "tec-etec-afro": true,
      "tec-etec-publica": true,
      "tec-etec-uf": "SP",
    },
  },
  "eja-enem-2026": {
    slug: "eja",
    submode: "certificacao",
    fields: {
      "eja-cert-exame": "enem_medio",
      "eja-cert-idade": "19",
      "eja-cert-indicou": true,
      "eja-cert-lc": "510",
      "eja-cert-ch": "520",
      "eja-cert-cn": "465",
      "eja-cert-mt": "470",
      "eja-cert-red": "560",
      "eja-cert-uf": "SP",
    },
  },
  "freq-pedemeia": {
    slug: "frequencia",
    submode: "faltas",
    fields: {
      "freq-etapa": "medio",
      "freq-total": "200",
      "freq-faltas": "45",
      "freq-amparadas": "0",
      "freq-pedemeia": true,
      "freq-bolsafam": true,
    },
  },
  "material-abusivo": {
    slug: "material-escolar",
    submode: "lista",
    fields: {
      "mat-etapa": "fundamental",
      "mat-lista-texto": "2 cadernos universitários marca Tilibra\n1 pacote papel higiênico\n2 marcadores para quadro branco\n1 álcool em gel 70%\n1 caixa de lápis de cor",
    },
  },
  "estagio-clt": {
    slug: "estagio",
    fields: {
      "estagio-horas-dia": "8",
      "estagio-horas-semana": "40",
      "estagio-meses": "12",
      "estagio-bolsa": "1400",
      "estagio-tce": false,
      "estagio-supervisor": false,
      "estagio-seguro": false,
    },
  },
  "redacao-c5-sisu": {
    slug: "redacao",
    fields: {
      "redacao-linhas": "28",
      "redacao-c1": "160",
      "redacao-c2": "160",
      "redacao-c3": "160",
      "redacao-c4": "200",
      "redacao-c5-agente": true,
      "redacao-c5-acao": true,
      "redacao-c5-meio": true,
      "redacao-c5-efeito": true,
      "redacao-c5-detalhamento": false,
      "redacao-peso-l": "2",
      "redacao-peso-h": "1",
      "redacao-peso-n": "2",
      "redacao-peso-m": "2",
      "redacao-peso-r": "3",
      "redacao-meta": "960",
    },
  },
  "estudo-demo-sm2": {
    slug: "estudo",
    submode: "simulado",
    fields: {
      "estudo-area-filtro": "todas",
    },
  },
};

const SITUACAO_LABELS = {
  acima_do_corte: ["Acima do corte", "badge-green"],
  proximo_ao_corte: ["Próximo (<= 15)", "badge-amber"],
  abaixo_do_corte: ["Abaixo do corte", "badge-red"],
  sem_corte_historico: ["Sem corte", "badge-blue"],
  inelegivel_minimo: ["Abaixo mínimo", "badge-red"],
};

const PAE_LABELS = {
  prioridade_maxima: ["Prioridade Máxima (<= 0,5 SM)", "badge-green"],
  prioridade: ["Prioridade PAE/PNAES", "badge-green"],
  sem_prioridade_renda: ["Sem prioridade por renda (> 1 SM)", "badge-amber"],
  nao_se_aplica_privada: ["IES privada (ver ProUni/IES)", "badge-blue"],
};

const ACUMULO_LABELS = {
  permitido: ["Permitido", "badge-green"],
  permitido_com_condicao: ["Permitido com condição", "badge-amber"],
  proibido: ["Proibido", "badge-red"],
  programa_encerrado: ["Programa encerrado", "badge-blue"],
};

const BOLSAS_LABELS = {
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

function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function getBasePath() {
  return document.body?.dataset?.basePath || "./";
}

function loadJsonStorage(key, fallback) {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function saveJsonStorage(key, val) {
  try {
    window.localStorage.setItem(key, JSON.stringify(val));
  } catch {
    // Ignora falha de quota/modo privado
  }
}

function renderCitations(citations, aviso) {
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

function renderAlerts(alertas, type = "alert-amber") {
  return (alertas || [])
    .map((msg) => `<div class="alert-box ${type}">${esc(msg)}</div>`)
    .join("");
}

function checkTextFieldPII(fields) {
  for (const [label, value] of fields) {
    if (!value) continue;
    const hits = detectPII(value);
    if (hits.length > 0) {
      return `Possível dado pessoal (${hits.join(", ")}) detectado em "${label}". Remova dados pessoais para continuar.`;
    }
  }
  return null;
}

class EstudanteApp {
  constructor() {
    this.basePath = getBasePath();
    this.paramsData = null;
    this.catalogData = null;
    this.catalogError = null;
    this.tecnicoCatalog = null;
    this.escolasShards = {};
    this.activeTab = "sisu";
    this.viewMode = "hub";
    this.includeQrOnPrint = true;
    this.activeProfile = "todos";
    this.activeHubGroup = "all";
    this.hubSearchQuery = "";
    this.activeTriage = null;
    this.tecMode = "etec";
    this.ejaMode = "certificacao";
    this.freqMode = "faltas";
    this.basicaMode = "corte";
    this.matMode = "lista";
    this.estudoMode = "simulado";
    this.estudoStore = getDefaultEstudoStore();
    this.estudoPacks = [];
    this.estudoActivePackId = null;
    this.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
    this.estudoReviewReveal = false;
    this.estudoBuilderMeta = {
      title: "Meu Simulado de Revisão",
      examType: "enem",
      sourceLicense: "CC0-1.0",
      byoTema: "Eletrodinâmica e Leis de Ohm",
      byoExame: "enem",
      byoQtd: 10,
      byoDraftText: "",
    };
    this.estudoBuilderQuestions = [];
    this.estudoBuilderFeedback = null;
    this.lastRedacaoResult = null;
    this.lastShareSlug = "sisu";
    this.sisuPinned = { opt1: null, opt2: null };
    this.checklistState = loadJsonStorage(CHECKLIST_KEY, {});
    this.enemEditions = [
      { ano: 2026, linguagens: "680", humanas: "690", natureza: "670", matematica: "740", redacao: "880", treineiro: false },
    ];
  }

  getActiveParams() {
    const sel = document.getElementById("competencia-select");
    const comp = sel?.value || this.paramsData.default_competencia;
    return this.paramsData.parametros[comp];
  }

  async init() {
    this.initTheme();
    this.initFontScale();
    this.bindHeaderControls();
    this.bindHubControls();
    this.bindModalControls();
    this.bindTabs();
    this.activateInitialTab({ runCatalogs: false, scrollTop: false });

    try {
      const resp = await fetch(`${this.basePath}data/params.json`);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      this.paramsData = await resp.json();
    } catch (err) {
      const banner = document.getElementById("catalog-status-badge");
      if (banner) {
        banner.textContent = "Erro ao carregar parâmetros locais";
        banner.className = "badge badge-red";
      }
      return;
    }

    this.populateCompetencias();
    this.restoreSavedState();
    const decoded = decodeShareFragment(window.location.hash);
    if (decoded?.shared) {
      this.applySharedFragmentState(decoded.slug, decoded.shared);
    } else {
      applySharedProfileToDoc(document);
    }
    this.renderEnemEditions();
    this.bindFormEvents();
    this.activateInitialTab({ runCatalogs: true, scrollTop: false });
    this.runAllNonCatalogCalculators();
    if (this.viewMode === "tool") {
      this.finalizeResult(this.activeTab);
    }
    this.preloadCatalog();
    this.initWebMcp();
    this.registerServiceWorker();
  }

  readStoredThemeMode() {
    try {
      const raw = window.localStorage.getItem(THEME_KEY);
      if (raw === "light" || raw === "dark") return raw;
    } catch {
      // ignore
    }
    const legacy = loadJsonStorage(LEGACY_THEME_KEY, "auto");
    return legacy === "light" || legacy === "dark" ? legacy : "auto";
  }

  initTheme() {
    this.applyTheme(this.readStoredThemeMode(), false);
    const btn = document.getElementById("btn-theme-toggle");
    btn?.addEventListener("click", () => {
      const cur = document.documentElement.getAttribute("data-theme") || "auto";
      const next = cur === "auto" ? "dark" : cur === "dark" ? "light" : "auto";
      this.applyTheme(next, true);
    });
    window.addEventListener("storage", (ev) => {
      if (ev.key === THEME_KEY || ev.key === null) {
        this.applyTheme(this.readStoredThemeMode(), false);
      }
      if (ev.key === FONT_SCALE_STORAGE_KEY || ev.key === null) {
        this.applyFontScale(this.readStoredFontScale(), false);
      }
    });
    window.addEventListener("pageshow", () => {
      this.applyTheme(this.readStoredThemeMode(), false);
      this.applyFontScale(this.readStoredFontScale(), false);
    });
  }

  applyTheme(mode, persist = true) {
    const valid = mode === "light" || mode === "dark" ? mode : "auto";
    const btn = document.getElementById("btn-theme-toggle");
    if (valid === "light" || valid === "dark") {
      document.documentElement.setAttribute("data-theme", valid);
    } else {
      document.documentElement.removeAttribute("data-theme");
    }
    if (btn) {
      const labels = { auto: "Tema: Auto", dark: "Tema: Escuro", light: "Tema: Claro" };
      const label = labels[valid] || "Tema: Auto";
      btn.textContent = label;
      btn.setAttribute("aria-label", `${label} — clique para alternar`);
    }
    if (persist) {
      try {
        if (valid === "auto") {
          window.localStorage.removeItem(THEME_KEY);
        } else {
          window.localStorage.setItem(THEME_KEY, valid);
        }
        window.localStorage.removeItem(LEGACY_THEME_KEY);
      } catch {
        // ignore
      }
    }
  }

  readStoredFontScale() {
    try {
      const raw = window.localStorage.getItem(FONT_SCALE_STORAGE_KEY);
      if (raw && FONT_SCALES.includes(raw)) return raw;
      const legacyRaw = window.localStorage.getItem(LEGACY_FONT_SCALE_STORAGE_KEY);
      if (legacyRaw && FONT_SCALES.includes(legacyRaw)) return legacyRaw;
    } catch {
      // ignore
    }
    return "md";
  }

  initFontScale() {
    this.applyFontScale(this.readStoredFontScale(), false);
  }

  applyFontScale(scale, persist = true) {
    const valid = FONT_SCALES.includes(scale) ? scale : "md";
    document.documentElement.dataset.fontScale = valid;
    const decBtn = document.getElementById("btn-font-dec");
    const resetBtn = document.getElementById("btn-font-reset");
    const incBtn = document.getElementById("btn-font-inc");
    if (decBtn) decBtn.disabled = valid === "sm";
    if (incBtn) incBtn.disabled = valid === "xl";
    [
      [decBtn, valid === "sm"],
      [resetBtn, valid === "md"],
      [incBtn, valid === "lg" || valid === "xl"],
    ].forEach(([btn, active]) => {
      if (!btn) return;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });
    if (persist) {
      try {
        window.localStorage.setItem(FONT_SCALE_STORAGE_KEY, valid);
      } catch {
        // ignore
      }
    }
  }

  populateCompetencias() {
    const sel = document.getElementById("competencia-select");
    const badge = document.getElementById("active-version-badge");
    if (!sel || !this.paramsData) return;

    sel.innerHTML = "";
    for (const comp of this.paramsData.competencias_disponiveis) {
      const p = this.paramsData.parametros[comp];
      const opt = document.createElement("option");
      opt.value = comp;
      const sm = formatBRL(p.salario_minimo.mensal);
      opt.textContent = p.meta.provisional
        ? `${comp} [Provisório · SM ${sm}]`
        : `${comp} (Vigente · SM ${sm})`;
      if (comp === this.paramsData.default_competencia) opt.selected = true;
      sel.appendChild(opt);
    }
    this.updateVersionBadge();
    if (badge && this.paramsData.version) {
      badge.setAttribute("title", `Versão ${this.paramsData.version}`);
    }
  }

  updateVersionBadge() {
    const badge = document.getElementById("active-version-badge");
    if (!badge || !this.paramsData) return;
    const p = this.getActiveParams();
    badge.textContent = p.meta.provisional
      ? `${p.meta.competencia} (Provisório · SM ${formatBRL(p.salario_minimo.mensal)})`
      : `${p.meta.competencia} · SM ${formatBRL(p.salario_minimo.mensal)}`;
    badge.className = p.meta.provisional ? "badge badge-amber" : "badge badge-blue";
  }

  bindHeaderControls() {
    const privacyPopover = document.getElementById("privacy-popover");
    if (privacyPopover) {
      document.addEventListener("click", (ev) => {
        if (privacyPopover.open && !privacyPopover.contains(ev.target)) {
          privacyPopover.open = false;
        }
      });
      document.addEventListener("keydown", (ev) => {
        if (ev.key === "Escape" && privacyPopover.open) {
          privacyPopover.open = false;
        }
      });
    }

    document.getElementById("btn-font-dec")?.addEventListener("click", () => {
      const cur = document.documentElement.dataset.fontScale || "md";
      const idx = FONT_SCALES.indexOf(cur);
      this.applyFontScale(FONT_SCALES[Math.max(0, (idx === -1 ? 1 : idx) - 1)]);
    });
    document.getElementById("btn-font-reset")?.addEventListener("click", () => {
      this.applyFontScale("md");
    });
    document.getElementById("btn-font-inc")?.addEventListener("click", () => {
      const cur = document.documentElement.dataset.fontScale || "md";
      const idx = FONT_SCALES.indexOf(cur);
      this.applyFontScale(FONT_SCALES[Math.min(FONT_SCALES.length - 1, (idx === -1 ? 1 : idx) + 1)]);
    });

    document.getElementById("competencia-select")?.addEventListener("change", () => {
      this.updateVersionBadge();
      this.saveState();
      this.runAllNonCatalogCalculators();
      if (this.catalogData) this.runSisu();
      if (this.viewMode === "tool") this.finalizeResult(this.activeTab);
    });

    document.getElementById("btn-clear-local")?.addEventListener("click", async () => {
      try {
        window.localStorage.removeItem(STORAGE_KEY);
        window.localStorage.removeItem(CHECKLIST_KEY);
        window.localStorage.removeItem(FONT_SCALE_STORAGE_KEY);
        window.localStorage.removeItem(LEGACY_FONT_SCALE_STORAGE_KEY);
      } catch {
        // ignore
      }
      clearSharedProfile();
      await wipeEstudoStore(this.estudoStore);
      const draftEl = document.getElementById("redacao-rascunho");
      if (draftEl) draftEl.value = "";
      this.applyFontScale("md", false);
      this.checklistState = {};
      this.sisuPinned = { opt1: null, opt2: null };
      this.estudoPacks = [];
      this.estudoActivePackId = null;
      this.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
      this.estudoReviewReveal = false;
      this.estudoBuilderQuestions = [];
      this.estudoBuilderFeedback = null;
      this.estudoBuilderMeta.byoDraftText = "";
      this.lastRedacaoResult = null;
      const byoJsonEl = document.getElementById("estudo-byo-json");
      if (byoJsonEl) byoJsonEl.value = "";
      this.enemEditions = [
        { ano: 2026, linguagens: "680", humanas: "690", natureza: "670", matematica: "740", redacao: "880", treineiro: false },
      ];
      for (const form of document.querySelectorAll("form.calc-form")) {
        form.reset();
      }
      this.setTecMode("etec");
      this.setEjaMode("certificacao");
      this.setFreqMode("faltas");
      this.setBasicaMode("corte");
      this.setMatMode("lista");
      this.setEstudoMode("simulado");
      const estudoBadge = document.getElementById("estudo-status-badge");
      if (estudoBadge) {
        estudoBadge.textContent = "Dados locais apagados";
        estudoBadge.className = "badge badge-blue";
      }
      this.renderEnemEditions();
      this.runAllNonCatalogCalculators();
      await this.renderEstudo();
      if (this.catalogData) this.runSisu();
      if (window.location.hash.includes("&s=")) {
        history.replaceState(null, "", window.location.pathname);
      }
      if (this.viewMode === "tool") {
        this.finalizeResult(this.activeTab);
      }
      const status = document.getElementById("privacy-feedback");
      if (status) {
        status.textContent = "Dados locais e perfil de sessão apagados deste navegador.";
        status.hidden = false;
        window.setTimeout(() => {
          status.hidden = true;
        }, 4000);
      }
    });
  }

  bindHubControls() {
    const searchInput = document.getElementById("hub-search");
    searchInput?.addEventListener("input", () => {
      this.hubSearchQuery = searchInput.value || "";
      this.filterHubCards();
    });

    document.getElementById("btn-hub-clear-search")?.addEventListener("click", () => {
      if (searchInput) searchInput.value = "";
      this.hubSearchQuery = "";
      this.activeHubGroup = "all";
      document.querySelectorAll("[data-group-filter]").forEach((btn) => {
        const isAll = btn.getAttribute("data-group-filter") === "all";
        btn.classList.toggle("is-active", isAll);
        btn.setAttribute("aria-pressed", isAll ? "true" : "false");
      });
      this.filterHubCards();
      searchInput?.focus();
    });

    document.querySelectorAll("[data-group-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const group = btn.getAttribute("data-group-filter") || "all";
        this.activeHubGroup = group;
        document.querySelectorAll("[data-group-filter]").forEach((chip) => {
          const active = chip.getAttribute("data-group-filter") === group;
          chip.classList.toggle("is-active", active);
          chip.setAttribute("aria-pressed", active ? "true" : "false");
        });
        this.filterHubCards();
      });
    });

    document.querySelectorAll("[data-triage]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-triage");
        const next = this.activeTriage === key ? null : key;
        this.activeTriage = next;
        document.querySelectorAll("[data-triage]").forEach((b) => {
          b.setAttribute("aria-expanded", b.getAttribute("data-triage") === next ? "true" : "false");
        });
        this.renderTriagePanel(next);
      });
    });

    document.querySelectorAll("[data-preset]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const presetId = btn.getAttribute("data-preset");
        if (presetId) this.applyPreset(presetId);
      });
    });

    document.querySelectorAll(".hub-card[data-tool]").forEach((card) => {
      card.addEventListener("click", () => {
        const slug = card.getAttribute("data-tool");
        if (slug) this.selectTab(slug, true);
      });
    });

    document.getElementById("btn-export-ics")?.addEventListener("click", () => {
      this.exportStudentCalendar();
    });
  }

  renderTriagePanel(key) {
    const panel = document.getElementById("hub-triage-panel");
    if (!panel) return;
    const guide = key ? TRIAGE_GUIDES[key] : null;
    if (!guide) {
      panel.hidden = true;
      panel.innerHTML = "";
      return;
    }
    const btns = guide.tools
      .map(
        (t) =>
          `<button type="button" class="btn btn-sm btn-primary" data-open-triage="${esc(t.slug)}">${esc(t.label)}</button>`,
      )
      .join("");
    panel.innerHTML = `
      <div style="font-size:0.86rem;font-weight:600;color:var(--ink-primary)">${esc(guide.summary)}</div>
      <div class="triage-panel-actions">${btns}</div>
    `;
    panel.hidden = false;
    panel.querySelectorAll("[data-open-triage]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const slug = btn.getAttribute("data-open-triage");
        if (slug) this.selectTab(slug, true);
      });
    });
  }

  filterHubCards() {
    const q = foldText(this.hubSearchQuery || "");
    const groupFilter = this.activeHubGroup || "all";
    let visibleCount = 0;

    document.querySelectorAll(".hub-card[data-tool]").forEach((card) => {
      const cardGroup = card.getAttribute("data-group") || "";
      const groupOk = groupFilter === "all" || cardGroup === groupFilter;
      let textOk = true;
      if (q) {
        const hay = foldText(`${card.textContent || ""} ${card.getAttribute("data-keywords") || ""}`);
        textOk = hay.includes(q);
      }
      const visible = groupOk && textOk;
      card.hidden = !visible;
      if (visible) visibleCount += 1;
    });

    document.querySelectorAll("[data-group-section]").forEach((sec) => {
      const hasVisible = [...sec.querySelectorAll(".hub-card")].some((c) => !c.hidden);
      sec.hidden = !hasVisible;
    });

    const countEl = document.getElementById("hub-search-count");
    if (countEl) {
      countEl.textContent =
        visibleCount === 1 ? "1 módulo encontrado" : `${visibleCount} módulos disponíveis`;
    }
    const emptyEl = document.getElementById("hub-empty");
    if (emptyEl) emptyEl.hidden = visibleCount > 0;
  }

  applyPreset(presetId) {
    const preset = PRESETS[presetId];
    if (!preset || !this.paramsData) return;

    if (preset.submode) {
      if (preset.slug === "tecnico") this.setTecMode(preset.submode);
      else if (preset.slug === "eja") this.setEjaMode(preset.submode);
      else if (preset.slug === "frequencia") this.setFreqMode(preset.submode);
      else if (preset.slug === "basica") this.setBasicaMode(preset.submode);
      else if (preset.slug === "material-escolar") this.setMatMode(preset.submode);
      else if (preset.slug === "estudo") this.setEstudoMode(preset.submode);
    }

    if (Array.isArray(preset.enemEditions)) {
      this.enemEditions = preset.enemEditions.map((ed) => ({ ...ed }));
      this.renderEnemEditions();
    }

    if (preset.fields) {
      for (const [id, val] of Object.entries(preset.fields)) {
        const el = document.getElementById(id);
        if (!el) continue;
        if (el.type === "checkbox") {
          el.checked = Boolean(val);
        } else {
          el.value = String(val);
        }
        syncControlToShared(document, id, el.type === "checkbox" ? el.checked : el.value);
      }
    }

    this.saveState();
    this.runAllNonCatalogCalculators();
    if (this.catalogData) this.runSisu();
    this.selectTab(preset.slug, true, {
      autoLoadEstudoDemo: presetId === "estudo-demo-sm2",
    });
  }

  bindModalControls() {
    const closeModal = (dlg) => {
      if (!dlg) return;
      if (typeof dlg.close === "function" && dlg.open) {
        dlg.close();
      } else {
        dlg.removeAttribute("open");
      }
    };

    const shareModal = document.getElementById("share-modal");
    document.getElementById("btn-close-share-modal")?.addEventListener("click", () => closeModal(shareModal));
    shareModal?.addEventListener("click", (ev) => {
      if (ev.target === shareModal) closeModal(shareModal);
    });
    document.getElementById("btn-copy-share-url")?.addEventListener("click", async () => {
      const inp = document.getElementById("share-url-input");
      const btn = document.getElementById("btn-copy-share-url");
      if (!inp) return;
      const ok = await this.copyText(inp.value);
      if (ok && btn) {
        btn.textContent = "Link copiado ✓";
        setTimeout(() => {
          btn.textContent = "Copiar link";
        }, 2200);
      }
    });
    document.getElementById("btn-download-card-square")?.addEventListener("click", () => {
      this.exportShareCard("square");
    });
    document.getElementById("btn-download-card-landscape")?.addEventListener("click", () => {
      this.exportShareCard("landscape");
    });

    const protoModal = document.getElementById("protocol-modal");
    document.getElementById("btn-close-protocol-modal")?.addEventListener("click", () => closeModal(protoModal));
    protoModal?.addEventListener("click", (ev) => {
      if (ev.target === protoModal) closeModal(protoModal);
    });
    document.getElementById("btn-copy-protocol")?.addEventListener("click", async () => {
      const area = document.getElementById("protocol-draft-text");
      const fb = document.getElementById("protocol-feedback");
      if (!area) return;
      const ok = await this.copyText(area.value);
      if (ok && fb) {
        fb.textContent = "Texto do protocolo copiado ✓";
        fb.hidden = false;
        setTimeout(() => {
          fb.hidden = true;
        }, 2500);
      }
    });
  }

  bindTabs() {
    document.getElementById("btn-brand-home")?.addEventListener("click", (ev) => {
      ev.preventDefault();
      this.showHub({ updateHash: true, scrollTop: true });
    });

    document.getElementById("btn-back-hub")?.addEventListener("click", () => {
      this.showHub({ updateHash: true, scrollTop: true });
    });

    document.getElementById("btn-jump-result")?.addEventListener("click", () => {
      const resEl = document.getElementById(`${this.activeTab}-result`);
      resEl?.scrollIntoView?.({ behavior: "smooth", block: "start" });
    });

    const quickSel = document.getElementById("quick-calc-select");
    quickSel?.addEventListener("change", () => {
      if (quickSel.value) this.selectTab(quickSel.value, true);
    });

    window.addEventListener("hashchange", () => {
      const decoded = decodeShareFragment(window.location.hash);
      if (decoded?.shared) {
        if (this.paramsData) this.applySharedFragmentState(decoded.slug, decoded.shared);
        this.selectTab(decoded.slug, false);
        if (this.paramsData) this.runAllNonCatalogCalculators();
        if (this.catalogData) this.runSisu();
        this.finalizeResult(decoded.slug);
      } else if (decoded?.slug && TAB_SLUGS.includes(decoded.slug)) {
        this.selectTab(decoded.slug, false);
      } else if (!window.location.hash && !document.body?.dataset?.initialTab) {
        this.showHub({ updateHash: false, scrollTop: false });
      }
    });
  }

  activateInitialTab(options = {}) {
    const decoded = decodeShareFragment(window.location.hash);
    const bodySlug = document.body?.dataset?.initialTab || "";
    const targetSlug =
      decoded?.slug && TAB_SLUGS.includes(decoded.slug)
        ? decoded.slug
        : TAB_SLUGS.includes(bodySlug)
          ? bodySlug
          : null;
    if (targetSlug) {
      this.selectTab(targetSlug, false, options);
    } else {
      this.showHub({ updateHash: false, scrollTop: false });
    }
  }

  showHub({ updateHash = true, scrollTop = true } = {}) {
    this.viewMode = "hub";
    const hub = document.getElementById("hub-view");
    const activeBar = document.getElementById("active-calc-bar");
    const companion = document.getElementById("companion-links-slot");
    if (hub) hub.hidden = false;
    if (activeBar) activeBar.hidden = true;
    if (companion) companion.hidden = true;
    for (const panel of document.querySelectorAll('[role="tabpanel"]')) {
      panel.hidden = true;
    }
    const ph = document.getElementById("print-dossier-header");
    const pf = document.getElementById("print-dossier-footer");
    if (ph) ph.replaceChildren();
    if (pf) pf.replaceChildren();
    if (updateHash && window.location.hash) {
      history.replaceState(null, "", window.location.pathname);
    }
    if (scrollTop) {
      window.scrollTo?.({ top: 0, behavior: "smooth" });
    }
  }

  selectTab(slug, updateHash, opts = {}) {
    if (!TAB_SLUGS.includes(slug)) return;
    const runCatalogs = opts.runCatalogs !== false;
    this.viewMode = "tool";
    this.activeTab = slug;

    const hub = document.getElementById("hub-view");
    const activeBar = document.getElementById("active-calc-bar");
    if (hub) hub.hidden = true;
    if (activeBar) activeBar.hidden = false;

    const quickSel = document.getElementById("quick-calc-select");
    if (quickSel) quickSel.value = slug;
    const crumb = document.getElementById("active-calc-breadcrumb");
    if (crumb) {
      const meta = TOOL_META[slug];
      crumb.textContent = meta ? `${meta.category} › ${meta.title}` : slug;
    }

    for (const panel of document.querySelectorAll('[role="tabpanel"]')) {
      panel.hidden = panel.id !== `panel-${slug}`;
    }

    if (runCatalogs) {
      if (slug === "catalogo-tecnico") {
        this.runCatalogoTecnico();
      } else if (slug === "escolas") {
        this.updateEscolasShardStatus();
        this.runEscolas(false);
      } else if (slug === "estudo") {
        this.initEstudoView(Boolean(opts.autoLoadEstudoDemo));
      } else {
        this.finalizeResult(slug);
      }
    }

    if (updateHash && window.location.hash !== `#${slug}`) {
      history.replaceState(null, "", `#${slug}`);
    }
    if (opts.scrollTop) {
      window.scrollTo?.({ top: 0, behavior: "smooth" });
    }
  }

  async preloadCatalog() {
    const badge = document.getElementById("catalog-status-badge");
    try {
      this.catalogData = await loadSisuCatalog(`${this.basePath}data/sisu-catalog.json.gz`);
      if (badge) {
        badge.textContent = `Catálogo SISU: ${this.catalogData.ofertas.length.toLocaleString("pt-BR")} ofertas · Offline pronto`;
        badge.className = "badge badge-green";
      }
      this.runSisu();
    } catch (err) {
      this.catalogError = err instanceof Error ? err.message : String(err);
      if (badge) {
        badge.textContent = "Falha no catálogo SISU";
        badge.className = "badge badge-red";
      }
      const out = document.getElementById("sisu-result");
      if (out) {
        out.innerHTML = `<div class="alert-box alert-red">${esc(this.catalogError)}</div>`;
      }
    }
  }

  registerServiceWorker() {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker
        .register(`${this.basePath}sw.js`, { scope: this.basePath, updateViaCache: "none" })
        .catch(() => {});
    }
  }

  applySharedFragmentState(slug, shared) {
    if (!shared || typeof shared !== "object") return;
    if (shared.competencia) {
      const compSel = document.getElementById("competencia-select");
      if (compSel && this.paramsData?.parametros?.[shared.competencia]) {
        compSel.value = shared.competencia;
        this.updateVersionBadge();
      }
    }
    if (shared.submode) {
      if (slug === "tecnico") this.setTecMode(shared.submode === "partiu_if" ? "partiu" : shared.submode);
      else if (slug === "eja") this.setEjaMode(shared.submode);
      else if (slug === "frequencia") {
        const mapped = shared.submode === "novo_em" ? "nem" : shared.submode;
        this.setFreqMode(mapped);
      } else if (slug === "basica") this.setBasicaMode(shared.submode);
      else if (slug === "material-escolar") this.setMatMode(shared.submode === "privada" ? "privada" : "lista");
      else if (slug === "estudo") this.setEstudoMode(shared.submode);
    }
    if (Array.isArray(shared.enemEditions) && shared.enemEditions.length > 0) {
      this.enemEditions = shared.enemEditions.slice(0, 3);
    }
    if (shared.fields && typeof shared.fields === "object") {
      for (const [id, val] of Object.entries(shared.fields)) {
        const el = document.getElementById(id);
        if (!el) continue;
        if (el.getAttribute("data-no-persist") === "true" || el.dataset?.noPersist === "true") continue;
        if (el.type === "checkbox") el.checked = Boolean(val);
        else el.value = String(val);
      }
    }
  }

  restoreSavedState() {
    const saved = loadJsonStorage(STORAGE_KEY, null);
    if (!saved || typeof saved !== "object") return;
    if (saved.competencia) {
      const compSel = document.getElementById("competencia-select");
      if (compSel && this.paramsData.parametros[saved.competencia]) {
        compSel.value = saved.competencia;
        this.updateVersionBadge();
      }
    }
    if (Array.isArray(saved.enemEditions) && saved.enemEditions.length > 0) {
      this.enemEditions = saved.enemEditions.slice(0, 3);
    }
    if (saved.fields && typeof saved.fields === "object") {
      for (const [id, val] of Object.entries(saved.fields)) {
        const el = document.getElementById(id);
        if (!el) continue;
        if (el.getAttribute("data-no-persist") === "true" || el.dataset?.noPersist === "true") continue;
        if (el.type === "checkbox") {
          el.checked = Boolean(val);
        } else {
          el.value = String(val);
        }
      }
    }
    if (saved.tecMode) this.setTecMode(saved.tecMode);
    if (saved.ejaMode) this.setEjaMode(saved.ejaMode);
    if (saved.freqMode) this.setFreqMode(saved.freqMode);
    if (saved.basicaMode) this.setBasicaMode(saved.basicaMode);
    if (saved.matMode) this.setMatMode(saved.matMode);
    if (saved.estudoMode) this.setEstudoMode(saved.estudoMode);
    if (saved.sisuPinned && typeof saved.sisuPinned === "object") {
      this.sisuPinned = {
        opt1: saved.sisuPinned.opt1 || null,
        opt2: saved.sisuPinned.opt2 || null,
      };
    }
  }

  saveState() {
    const fields = {};
    const textValues = [];
    for (const el of document.querySelectorAll(
      "form.calc-form input[id], form.calc-form select[id], form.calc-form textarea[id]",
    )) {
      if (el.closest("#enem-editions-list")) continue;
      if (el.getAttribute("data-no-persist") === "true" || el.dataset?.noPersist === "true") continue;
      if (el.type === "checkbox") {
        fields[el.id] = el.checked;
      } else {
        fields[el.id] = el.value;
        if (el.type === "text" || el.type === "search" || el.tagName === "TEXTAREA") {
          textValues.push([el.id, el.value]);
        }
      }
    }
    if (checkTextFieldPII(textValues)) return;
    const comp = document.getElementById("competencia-select")?.value;
    saveJsonStorage(STORAGE_KEY, {
      competencia: comp,
      tecMode: this.tecMode,
      ejaMode: this.ejaMode,
      freqMode: this.freqMode,
      basicaMode: this.basicaMode,
      matMode: this.matMode,
      estudoMode: this.estudoMode,
      sisuPinned: this.sisuPinned,
      enemEditions: this.enemEditions,
      fields,
    });
  }

  renderEnemEditions() {
    const container = document.getElementById("enem-editions-list");
    const addBtn = document.getElementById("btn-add-enem");
    if (!container) return;

    const usedYears = new Set(this.enemEditions.map((e) => Number(e.ano)));
    const availableYears = [2026, 2025, 2024].filter((y) => !usedYears.has(y));
    if (addBtn) addBtn.disabled = this.enemEditions.length >= 3 || availableYears.length === 0;

    container.innerHTML = this.enemEditions
      .map((ed, idx) => {
        const yearOpts = [2026, 2025, 2024]
          .filter((y) => y === Number(ed.ano) || !usedYears.has(y))
          .map((y) => `<option value="${y}"${y === Number(ed.ano) ? " selected" : ""}>ENEM ${y}</option>`)
          .join("");
        const removeBtn =
          this.enemEditions.length > 1
            ? `<button type="button" class="btn btn-danger-ghost btn-sm" data-remove-enem="${idx}">Remover</button>`
            : "";
        return `
          <div class="edition-card" data-enem-index="${idx}">
            <div class="edition-head">
              <div class="field" style="min-width:140px">
                <label for="enem-ano-${idx}">Edição ENEM</label>
                <select id="enem-ano-${idx}" data-enem-field="ano" data-idx="${idx}">${yearOpts}</select>
              </div>
              <label class="check-row" style="margin-top:1.1rem">
                <input type="checkbox" data-enem-field="treineiro" data-idx="${idx}"${ed.treineiro ? " checked" : ""} />
                <span>Treineiro (descartado)</span>
              </label>
              ${removeBtn}
            </div>
            <div class="form-grid-3">
              <div class="field">
                <label for="enem-lc-${idx}">Linguagens (LC)</label>
                <input id="enem-lc-${idx}" class="num-input" type="number" min="0" max="1000" step="0.01" data-enem-field="linguagens" data-idx="${idx}" value="${esc(ed.linguagens)}" required />
              </div>
              <div class="field">
                <label for="enem-ch-${idx}">Humanas (CH)</label>
                <input id="enem-ch-${idx}" class="num-input" type="number" min="0" max="1000" step="0.01" data-enem-field="humanas" data-idx="${idx}" value="${esc(ed.humanas)}" required />
              </div>
              <div class="field">
                <label for="enem-cn-${idx}">Natureza (CN)</label>
                <input id="enem-cn-${idx}" class="num-input" type="number" min="0" max="1000" step="0.01" data-enem-field="natureza" data-idx="${idx}" value="${esc(ed.natureza)}" required />
              </div>
              <div class="field">
                <label for="enem-mt-${idx}">Matemática (MT)</label>
                <input id="enem-mt-${idx}" class="num-input" type="number" min="0" max="1000" step="0.01" data-enem-field="matematica" data-idx="${idx}" value="${esc(ed.matematica)}" required />
              </div>
              <div class="field">
                <label for="enem-red-${idx}">Redação</label>
                <input id="enem-red-${idx}" class="num-input" type="number" min="0" max="1000" step="0.01" data-enem-field="redacao" data-idx="${idx}" value="${esc(ed.redacao)}" required />
              </div>
            </div>
          </div>
        `;
      })
      .join("");

    container.querySelectorAll("[data-remove-enem]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const i = Number(btn.getAttribute("data-remove-enem"));
        if (this.enemEditions.length > 1) {
          this.enemEditions.splice(i, 1);
          this.renderEnemEditions();
          this.saveState();
          if (this.catalogData) this.runSisu();
        }
      });
    });

    container.querySelectorAll("[data-enem-field]").forEach((el) => {
      const handler = () => {
        const i = Number(el.getAttribute("data-idx"));
        const field = el.getAttribute("data-enem-field");
        if (!this.enemEditions[i] || !field) return;
        if (field === "treineiro") {
          this.enemEditions[i].treineiro = el.checked;
        } else if (field === "ano") {
          this.enemEditions[i].ano = Number(el.value);
          this.renderEnemEditions();
        } else {
          this.enemEditions[i][field] = el.value;
        }
        this.saveState();
        if (this.catalogData) this.runSisu();
      };
      el.addEventListener("input", handler);
      el.addEventListener("change", handler);
    });
  }

  bindFormEvents() {
    document.getElementById("btn-add-enem")?.addEventListener("click", () => {
      const used = new Set(this.enemEditions.map((e) => Number(e.ano)));
      const nextYear = [2026, 2025, 2024].find((y) => !used.has(y));
      if (nextYear && this.enemEditions.length < 3) {
        const last = this.enemEditions[this.enemEditions.length - 1];
        this.enemEditions.push({
          ano: nextYear,
          linguagens: last.linguagens,
          humanas: last.humanas,
          natureza: last.natureza,
          matematica: last.matematica,
          redacao: last.redacao,
          treineiro: false,
        });
        this.renderEnemEditions();
        this.saveState();
        if (this.catalogData) this.runSisu();
      }
    });

    const handleSharedSync = (ev) => {
      const target = ev?.target;
      if (!target || !target.id || target.closest?.("#enem-editions-list")) return [];
      const val = target.type === "checkbox" ? target.checked : target.value;
      return syncControlToShared(document, target.id, val);
    };

    const wireForm = (formId, slug, fn) => {
      const form = document.getElementById(formId);
      if (!form) return;
      const runUpdate = (ev) => {
        const synced = handleSharedSync(ev);
        this.saveState();
        fn();
        if (synced.length > 0) {
          this.runAllNonCatalogCalculators();
          if (synced.includes("sisu-uf") && this.catalogData) {
            this.runSisu();
          }
        }
        this.finalizeResult(slug);
      };
      form.addEventListener("submit", (ev) => {
        ev.preventDefault();
        runUpdate(ev);
      });
      form.addEventListener("input", runUpdate);
      form.addEventListener("change", runUpdate);
    };

    wireForm("form-sisu", "sisu", () => this.runSisu());
    wireForm("form-cotas", "cotas", () => {
      this.runCotas();
      if (document.getElementById("sisu-usar-cotas-aba")?.checked && this.catalogData) {
        this.runSisu();
      }
    });
    wireForm("form-fies", "fies", () => this.runFies());
    wireForm("form-bolsas", "bolsas", () => this.runBolsas());
    wireForm("form-estagio", "estagio", () => this.runEstagio());
    wireForm("form-aprendiz", "aprendiz", () => this.runAprendiz());
    wireForm("form-meia-entrada", "meia-entrada", () => this.runMeiaEntrada());
    wireForm("form-tecnico", "tecnico", () => this.runTecnico());
    wireForm("form-eja", "eja", () => this.runEja());
    wireForm("form-frequencia", "frequencia", () => this.runFrequencia());
    wireForm("form-basica", "basica", () => this.runBasica());
    wireForm("form-material-escolar", "material-escolar", () => this.runMaterialEscolar());
    wireForm("form-catalogo-tecnico", "catalogo-tecnico", () => this.runCatalogoTecnico());

    const formEscolas = document.getElementById("form-escolas");
    if (formEscolas) {
      formEscolas.addEventListener("submit", (ev) => {
        ev.preventDefault();
        handleSharedSync(ev);
        this.saveState();
        this.runEscolas(true);
      });
      formEscolas.addEventListener("input", (ev) => {
        handleSharedSync(ev);
        this.saveState();
        this.runEscolas(false);
      });
      formEscolas.addEventListener("change", (ev) => {
        const synced = handleSharedSync(ev);
        this.saveState();
        if (ev.target && ev.target.id === "esc-uf") {
          this.updateEscolasShardStatus();
        }
        if (synced.length > 0) {
          this.runAllNonCatalogCalculators();
        }
        this.runEscolas(false);
      });
    }
    document.getElementById("btn-esc-load")?.addEventListener("click", () => {
      this.runEscolas(true);
    });

    document.querySelectorAll("[data-tec-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mode = btn.getAttribute("data-tec-mode") || "etec";
        this.setTecMode(mode);
        this.saveState();
        this.runTecnico();
        this.finalizeResult("tecnico");
      });
    });

    document.querySelectorAll("[data-eja-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mode = btn.getAttribute("data-eja-mode") || "certificacao";
        this.setEjaMode(mode);
        this.saveState();
        this.runEja();
        this.finalizeResult("eja");
      });
    });

    document.querySelectorAll("[data-freq-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mode = btn.getAttribute("data-freq-mode") || "faltas";
        this.setFreqMode(mode);
        this.saveState();
        this.runFrequencia();
        this.finalizeResult("frequencia");
      });
    });

    document.querySelectorAll("[data-basica-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mode = btn.getAttribute("data-basica-mode") || "corte";
        this.setBasicaMode(mode);
        this.saveState();
        this.runBasica();
        this.finalizeResult("basica");
      });
    });

    document.querySelectorAll("[data-mat-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mode = btn.getAttribute("data-mat-mode") || "lista";
        this.setMatMode(mode);
        this.saveState();
        this.runMaterialEscolar();
        this.finalizeResult("material-escolar");
      });
    });

    wireForm("form-redacao", "redacao", () => this.runRedacao());
    document.getElementById("btn-redacao-limpar-rascunho")?.addEventListener("click", () => {
      const draftEl = document.getElementById("redacao-rascunho");
      if (draftEl) draftEl.value = "";
      this.runRedacao();
      this.finalizeResult("redacao");
    });

    document.getElementById("form-estudo")?.addEventListener("submit", (ev) => {
      ev.preventDefault();
      this.renderEstudo();
    });
    document.querySelectorAll("[data-estudo-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const mode = btn.getAttribute("data-estudo-mode") || "simulado";
        this.setEstudoMode(mode);
        this.estudoReviewReveal = false;
        this.saveState();
        this.renderEstudo();
      });
    });
    document.getElementById("btn-estudo-demo")?.addEventListener("click", () => {
      this.loadEstudoDemoPack().catch((err) => {
        const badge = document.getElementById("estudo-status-badge");
        if (badge) {
          badge.textContent = "Falha ao carregar Demo";
          badge.className = "badge badge-red";
        }
        const out = document.getElementById("estudo-result");
        if (out) {
          out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
        }
      });
    });
    document.getElementById("estudo-import-pack")?.addEventListener("change", async (ev) => {
      const input = ev.target;
      const file = input?.files?.[0];
      if (file) {
        await this.importEstudoPackFile(file);
      }
      if (input) input.value = "";
    });
    document.getElementById("estudo-pack-select")?.addEventListener("change", (ev) => {
      this.estudoActivePackId = ev.target?.value || null;
      this.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
      this.renderEstudo();
    });
    document.getElementById("estudo-area-filtro")?.addEventListener("change", () => {
      this.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
      this.renderEstudo();
    });
    document.getElementById("estudo-export-progresso")?.addEventListener("click", async () => {
      try {
        const json = await exportEstudoProgressJson(this.estudoStore);
        this.triggerFileDownload(
          json,
          "estudante-br-progresso-sm2.json",
          "application/json",
        );
        const badge = document.getElementById("estudo-status-badge");
        if (badge) {
          badge.textContent = "Progresso exportado ✓";
          badge.className = "badge badge-green";
        }
      } catch (err) {
        const out = document.getElementById("estudo-result");
        if (out) {
          out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
        }
      }
    });
    document.getElementById("estudo-import-progresso")?.addEventListener("change", async (ev) => {
      const input = ev.target;
      const file = input?.files?.[0];
      if (!file) return;
      try {
        const text = await file.text();
        const imported = await importEstudoProgressJson(this.estudoStore, text);
        const badge = document.getElementById("estudo-status-badge");
        if (badge) {
          badge.textContent = `Progresso restaurado (${imported} cartões)`;
          badge.className = "badge badge-green";
        }
        await this.renderEstudo();
      } catch (err) {
        const out = document.getElementById("estudo-result");
        if (out) {
          out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
        }
      } finally {
        if (input) input.value = "";
      }
    });
  }

  runAllNonCatalogCalculators() {
    this.runCotas();
    this.runFies();
    this.runBolsas();
    this.runEstagio();
    this.runAprendiz();
    this.runMeiaEntrada();
    this.runTecnico();
    this.runEja();
    this.runFrequencia();
    this.runBasica();
    this.runMaterialEscolar();
    this.runRedacao();
    if (this.viewMode === "tool") {
      this.finalizeResult(this.activeTab);
    }
  }

  readCotasInput() {
    return {
      escola_publica_integral: document.getElementById("cotas-escola-publica")?.checked ?? true,
      escola_comunitaria_campo_conveniada: document.getElementById("cotas-campo")?.checked ?? false,
      certificacao_encceja_enem: document.getElementById("cotas-encceja")?.checked ?? false,
      idade: document.getElementById("cotas-idade")?.value || null,
      cursou_escola_privada: document.getElementById("cotas-privada")?.checked ?? false,
      renda_familiar_bruta_mensal: document.getElementById("cotas-renda")?.value || "0",
      pessoas_familia: document.getElementById("cotas-pessoas")?.value || "1",
      autodeclarado_ppi: document.getElementById("cotas-ppi")?.value || "nenhum",
      quilombola: document.getElementById("cotas-quilombola")?.checked ?? false,
      pcd: document.getElementById("cotas-pcd")?.checked ?? false,
      mora_em_republica_ou_pensao: document.getElementById("cotas-republica")?.checked ?? false,
      possui_cadunico_atualizado: document.getElementById("cotas-cadunico")?.checked ?? false,
    };
  }

  runSisu() {
    const out = document.getElementById("sisu-result");
    if (!out) return;
    if (!this.catalogData) {
      out.innerHTML = `<div class="alert-box alert-blue">Carregando catálogo nacional SISU…</div>`;
      return;
    }

    const curso = document.getElementById("sisu-curso")?.value || "";
    const uf = document.getElementById("sisu-uf")?.value || "";
    const municipio = document.getElementById("sisu-municipio")?.value || "";
    const ies = document.getElementById("sisu-ies")?.value || "";

    const piiErr = checkTextFieldPII([
      ["Curso", curso],
      ["Município", municipio],
      ["IES", ies],
    ]);
    if (piiErr) {
      out.innerHTML = `<div class="alert-box alert-red">${esc(piiErr)}</div>`;
      return;
    }

    const useCotasAba = document.getElementById("sisu-usar-cotas-aba")?.checked ?? false;
    const modCode = document.getElementById("sisu-modalidade")?.value || "";
    const entrada = {
      edicoes_enem: this.enemEditions.map((e) => ({
        ano: Number(e.ano),
        linguagens: Number(e.linguagens || 0),
        humanas: Number(e.humanas || 0),
        natureza: Number(e.natureza || 0),
        matematica: Number(e.matematica || 0),
        redacao: Number(e.redacao || 0),
        treineiro: Boolean(e.treineiro),
      })),
      curso_busca: curso || null,
      uf: uf || null,
      municipio_busca: municipio || null,
      ies_busca: ies || null,
      grau: document.getElementById("sisu-grau")?.value || null,
      turno: document.getElementById("sisu-turno")?.value || null,
      perfil_cotas: useCotasAba ? this.readCotasInput() : null,
      modalidade_codigo: useCotasAba ? null : modCode || null,
      aplicar_bonus_regional: document.getElementById("sisu-bonus")?.checked ?? false,
      somente_elegiveis: document.getElementById("sisu-somente-elegiveis")?.checked ?? false,
      ocultar_alerta_regularidade: document.getElementById("sisu-ocultar-alerta")?.checked ?? false,
      limite: Number(document.getElementById("sisu-limite")?.value || 15),
    };

    try {
      const res = simularSisuMultiEnem(
        entrada,
        this.catalogData,
        this.getActiveParams(),
        this.paramsData.cotas_checklists,
      );

      const cards = res.ofertas
        .map((item) => {
          const compStr = Object.entries(item.comparativo_por_edicao)
            .sort(([a], [b]) => Number(a) - Number(b))
            .map(([ano, val]) => `${ano}: ${val.toFixed(2)}`)
            .join(" · ");

          const pmHtml =
            item.pe_de_meia_licenciaturas?.elegivel_por_nota_e_grau
              ? `<span class="badge badge-green">Pé-de-Meia Licenciaturas (R$ 1.050/mês)</span>`
              : item.pe_de_meia_licenciaturas
                ? `<span class="badge badge-amber">Licenciatura (média ${item.media_simples_edicao.toFixed(2)} &lt; 650 p/ Pé-de-Meia)</span>`
                : "";

          const q = item.qualidade_emec;
          let emecBadgeHtml = "";
          if (q) {
            const clsMap = {
              excelencia: "badge-green",
              satisfatorio: "badge-blue",
              alerta_regularidade: "badge-red",
              sem_conceito: "badge-neutral",
              nao_avaliado_ciclo: "badge-neutral",
            };
            const qCls = clsMap[q.status_qualidade] || "badge-neutral";
            const parts = [];
            if (q.igc_faixa !== null && q.igc_faixa !== undefined) parts.push(`IGC ${q.igc_faixa}`);
            if (q.enade_faixa !== null && q.enade_faixa !== undefined) {
              parts.push(`${q.enamed ? "Enamed" : "ENADE"} ${q.enade_faixa}`);
            }
            if (q.cpc_faixa !== null && q.cpc_faixa !== undefined) parts.push(`CPC ${q.cpc_faixa}`);
            const qText =
              parts.length > 0
                ? `e-MEC: ${parts.join(" · ")}${q.alerta_regularidade ? " (Alerta regularidade)" : ""}`
                : "e-MEC: Sem conceito / novo";
            emecBadgeHtml = `<span class="badge ${qCls}" title="${esc(q.observacao || "")}">${esc(qText)}</span>`;
          }

          const minAlert = !item.elegivel_minimos
            ? `<div class="alert-box alert-red" style="margin-top:0.5rem">${item.motivos_inelegibilidade.map(esc).join("<br />")}</div>`
            : "";

          const bonusHtml = item.alerta_bonus_regional
            ? `<div class="alert-box alert-amber" style="margin-top:0.5rem">${esc(item.alerta_bonus_regional)}</div>`
            : "";

          const docItems = Array.isArray(item.documentacao_ies)
            ? item.documentacao_ies.filter((d) => typeof d === "string" && d.trim().length > 0)
            : [];
          const docsHtml =
            docItems.length > 0 || item.url_documentacao_ies
              ? `<details class="details-box"><summary>Documentação de matrícula exigida pela IES</summary>${
                  docItems.length > 0
                    ? `<ul style="margin:0.45rem 0 0;padding-left:1.15rem">${docItems.map((d) => `<li>${esc(d)}</li>`).join("")}</ul>`
                    : ""
                }${
                  item.url_documentacao_ies
                    ? `<p><a href="${esc(item.url_documentacao_ies)}" target="_blank" rel="noopener">Edital / Página SISU da IES ↗</a></p>`
                    : ""
                }</details>`
              : "";

          const rows = item.modalidades_avaliadas
            .map((m) => {
              const [sitLabel, sitCls] = SITUACAO_LABELS[m.situacao_referencia] || [
                m.situacao_referencia,
                "badge-blue",
              ];
              const corteStr =
                m.ultimo_corte_nota !== null
                  ? `${m.ultimo_corte_nota.toFixed(2)} (${m.ultimo_corte_ano})`
                  : "—";
              const margStr =
                m.margem_vs_ultimo_corte !== null
                  ? `${m.margem_vs_ultimo_corte >= 0 ? "+" : ""}${m.margem_vs_ultimo_corte.toFixed(2)}`
                  : "—";
              const notaEfetiva = m.nota_com_bonus !== null
                ? `${m.nota_com_bonus.toFixed(2)} (+${m.bonus_percentual.toFixed(0)}%)`
                : item.nota_ponderada_sem_bonus.toFixed(2);
              return `
                <tr>
                  <td><strong>${esc(m.codigo)}</strong></td>
                  <td class="num">${m.vagas}</td>
                  <td class="num">${esc(notaEfetiva)}</td>
                  <td class="num">${esc(corteStr)}</td>
                  <td class="num">${esc(margStr)}</td>
                  <td><span class="badge ${sitCls}">${esc(sitLabel)}</span></td>
                </tr>
              `;
            })
            .join("");

          const offerKey = `${item.co_ies}|${item.co_curso}|${item.campus}|${item.turno}`;
          const isPinned1 = this.sisuPinned?.opt1?.offerKey === offerKey;
          const isPinned2 = this.sisuPinned?.opt2?.offerKey === offerKey;

          return `
            <article class="offer-item">
              <div class="offer-top">
                <h3 class="offer-title">${esc(item.ies_sigla)} (${esc(item.uf)}) · ${esc(item.curso)}</h3>
                <div class="badges-row">
                  <span class="badge badge-blue">Melhor ENEM ${item.melhor_edicao_ano}: ${item.nota_ponderada_sem_bonus.toFixed(2)}</span>
                  ${pmHtml}
                  ${emecBadgeHtml}
                </div>
              </div>
              <div class="offer-meta">
                ${esc(item.ies_nome)} · Campus ${esc(item.campus)} (${esc(item.municipio)}/${esc(item.uf)}) · ${esc(item.grau)} · ${esc(item.turno)}<br />
                Pesos [CN:${item.pesos.cn} CH:${item.pesos.ch} LC:${item.pesos.lc} MT:${item.pesos.mt} RED:${item.pesos.redacao}] · Comparativo: <span class="num-input">${esc(compStr)}</span>
              </div>
              ${minAlert}
              <div class="table-scroll">
                <table class="data-table">
                  <thead>
                    <tr><th>Modalidade</th><th>Vagas</th><th>Sua nota</th><th>Último corte</th><th>Margem</th><th>Situação</th></tr>
                  </thead>
                  <tbody>${rows}</tbody>
                </table>
              </div>
              <div class="offer-pin-actions no-print">
                <button type="button" class="btn btn-sm${isPinned1 ? " btn-primary" : ""}" data-pin-slot="opt1" data-offer-index="${res.ofertas.indexOf(item)}">
                  ${isPinned1 ? "1ª Opção fixada ✓" : "Fixar 1ª Opção"}
                </button>
                <button type="button" class="btn btn-sm${isPinned2 ? " btn-primary" : ""}" data-pin-slot="opt2" data-offer-index="${res.ofertas.indexOf(item)}">
                  ${isPinned2 ? "2ª Opção fixada ✓" : "Fixar 2ª Opção"}
                </button>
              </div>
              ${bonusHtml}${docsHtml}
            </article>
          `;
        })
        .join("");

      const nonSisuMatches = detectarIesForaDoSisu(ies);
      const nonSisuHtml =
        nonSisuMatches.length > 0
          ? `<div class="alert-box alert-blue" id="sisu-non-sisu-guide">
              <strong>Instituição com seleção própria via ENEM (fora do SISU)</strong>
              <p style="margin:0.35rem 0 0">
                A busca “${esc(ies)}” corresponde a instituição que não participa do SISU do MEC
                (por isso ela não aparece no catálogo acima):
              </p>
              <ul style="margin:0.45rem 0 0;padding-left:1.15rem">
                ${nonSisuMatches
                  .map(
                    (m) =>
                      `<li><strong>${esc(m.sigla)} — ${esc(m.nome)}</strong> (${esc(m.processo)}): ${esc(m.resumo)} <a href="${esc(m.url)}" target="_blank" rel="noopener">Edital / página oficial ↗</a></li>`,
                  )
                  .join("")}
              </ul>
              ${
                res.ofertas.length === 0
                  ? `<div style="margin-top:0.6rem"><button type="button" class="btn btn-sm" id="btn-clear-sisu-ies">Limpar filtro IES e ver ofertas do SISU</button></div>`
                  : ""
              }
            </div>`
          : "";

      const emptyMsg =
        res.ofertas.length === 0 && nonSisuMatches.length === 0
          ? `<div class="alert-box alert-amber">Nenhuma oferta exibida com os filtros atuais. Experimente ampliar o curso ou limpar a UF.</div>`
          : "";

      const strategyHtml = this.renderSisuStrategyBox();

      out.innerHTML = `
        <div class="kpi-strip">
          <div class="kpi-box"><div class="kpi-label">Ofertas filtradas</div><div class="kpi-val">${res.total_ofertas_filtradas}</div></div>
          <div class="kpi-box"><div class="kpi-label">Edições válidas</div><div class="kpi-val">${res.edicoes_validas.join(", ") || "Nenhuma"}</div></div>
          <div class="kpi-box"><div class="kpi-label">Modalidades avaliadas</div><div class="kpi-val" style="font-size:0.95rem">${esc(res.modalidades_consideradas.join(" -> "))}</div></div>
        </div>
        ${renderAlerts(res.alertas, "alert-amber")}
        ${nonSisuHtml}
        ${strategyHtml}
        ${emptyMsg}
        <div class="offer-list">${cards}</div>
        ${renderCitations(res.citacoes_legais, res.aviso_legal)}
      `;

      out.querySelector("#btn-clear-sisu-ies")?.addEventListener("click", () => {
        const iesEl = document.getElementById("sisu-ies");
        if (iesEl) iesEl.value = "";
        this.saveState();
        this.runSisu();
      });

      out.querySelectorAll("[data-pin-slot]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const slot = btn.getAttribute("data-pin-slot");
          const idx = Number(btn.getAttribute("data-offer-index"));
          const offer = res.ofertas[idx];
          if (!offer || (slot !== "opt1" && slot !== "opt2")) return;
          const firstMod = offer.modalidades_avaliadas?.[0] || null;
          this.sisuPinned[slot] = {
            offerKey: `${offer.co_ies}|${offer.co_curso}|${offer.campus}|${offer.turno}`,
            co_ies: offer.co_ies,
            co_curso: offer.co_curso,
            ies_sigla: offer.ies_sigla,
            uf: offer.uf,
            curso: offer.curso,
            campus: offer.campus,
            turno: offer.turno,
            melhor_edicao_ano: offer.melhor_edicao_ano,
            nota_ponderada_sem_bonus: offer.nota_ponderada_sem_bonus,
            elegivel_minimos: offer.elegivel_minimos,
            melhor_margem_corte: offer.melhor_margem_corte,
            ultimo_corte_nota: firstMod?.ultimo_corte_nota ?? null,
            ultimo_corte_ano: firstMod?.ultimo_corte_ano ?? null,
          };
          this.saveState();
          this.runSisu();
        });
      });

      out.querySelector("#btn-swap-sisu-opts")?.addEventListener("click", () => {
        const prev1 = this.sisuPinned.opt1;
        this.sisuPinned.opt1 = this.sisuPinned.opt2;
        this.sisuPinned.opt2 = prev1;
        this.saveState();
        this.runSisu();
      });

      out.querySelector("#btn-clear-sisu-opts")?.addEventListener("click", () => {
        this.sisuPinned = { opt1: null, opt2: null };
        this.saveState();
        this.runSisu();
      });

      this.finalizeResult("sisu");
    } catch (err) {
      out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
    }
  }

  renderSisuStrategyBox() {
    const opt1 = this.sisuPinned?.opt1 || null;
    const opt2 = this.sisuPinned?.opt2 || null;
    if (!opt1 && !opt2) {
      return `
        <div id="sisu-strategy-box" class="alert-box alert-blue">
          <strong>Estratégia 1ª × 2ª Opção + Lista de Espera:</strong> use os botões
          <em>Fixar 1ª Opção</em> e <em>Fixar 2ª Opção</em> nos cartões abaixo para simular a regra do MEC.
        </div>
      `;
    }

    const analysis = avaliarEstrategiaDuasOpcoes(opt1, opt2);
    const renderSlot = (slotNum, data) => {
      if (!data) {
        return `
          <div class="sisu-slot-card">
            <div class="sisu-slot-kicker">${slotNum}ª Opção SISU</div>
            <div class="sisu-slot-title">Nenhuma oferta fixada</div>
            <div class="sisu-slot-meta">Clique em "Fixar ${slotNum}ª Opção" em qualquer curso abaixo.</div>
          </div>
        `;
      }
      const mStr =
        data.melhor_margem_corte !== null && data.melhor_margem_corte !== undefined
          ? `${data.melhor_margem_corte >= 0 ? "+" : ""}${Number(data.melhor_margem_corte).toFixed(2)} pts vs. corte`
          : "Sem corte comparável";
      const corteStr =
        data.ultimo_corte_nota !== null && data.ultimo_corte_nota !== undefined
          ? `Corte ${data.ultimo_corte_ano}: ${Number(data.ultimo_corte_nota).toFixed(2)}`
          : "";
      return `
        <div class="sisu-slot-card">
          <div class="sisu-slot-kicker">${slotNum}ª Opção SISU</div>
          <div class="sisu-slot-title">${esc(data.ies_sigla)} (${esc(data.uf)}) · ${esc(data.curso)}</div>
          <div class="sisu-slot-meta">
            ${esc(data.campus)} · ${esc(data.turno)}<br />
            ENEM ${data.melhor_edicao_ano}: <strong>${Number(data.nota_ponderada_sem_bonus).toFixed(2)}</strong> · ${esc(mStr)}${corteStr ? ` · ${esc(corteStr)}` : ""}
          </div>
        </div>
      `;
    };

    const alertCls = analysis.risco_lista_espera || analysis.alerta_ordem || analysis.perfil_estrategia === "duplicada"
      ? "alert-amber"
      : "alert-green";
    const recsHtml = analysis.recomendacoes.map((r) => `<li>${esc(r)}</li>`).join("");

    return `
      <div id="sisu-strategy-box" class="sisu-strategy-box">
        <div class="sisu-strategy-head">
          <h3>Comparador 1ª × 2ª Opção &amp; Lista de Espera</h3>
          <div style="display:flex;gap:0.45rem;flex-wrap:wrap" class="no-print">
            <button type="button" id="btn-swap-sisu-opts" class="btn btn-sm">Inverter 1ª ↔ 2ª</button>
            <button type="button" id="btn-clear-sisu-opts" class="btn btn-sm">Limpar</button>
          </div>
        </div>
        <div class="sisu-strategy-grid">
          ${renderSlot(1, opt1)}
          ${renderSlot(2, opt2)}
        </div>
        <div class="alert-box ${alertCls}" style="margin-top:0.65rem;margin-bottom:0">
          <strong>${esc(analysis.resumo)}</strong>
          ${recsHtml ? `<ul style="margin:0.35rem 0 0;padding-left:1.15rem">${recsHtml}</ul>` : ""}
        </div>
      </div>
    `;
  }

  runCotas() {
    const out = document.getElementById("cotas-result");
    if (!out || !this.paramsData) return;
    const res = classificarCotasSisu(
      this.readCotasInput(),
      this.getActiveParams(),
      this.paramsData.cotas_checklists,
    );

    const groupsHtml = res.checklist_documental
      .map((grp, gIdx) => {
        const itemsHtml = grp.itens
          .map((itemText, iIdx) => {
            const key = `ck_${gIdx}_${iIdx}`;
            const checked = Boolean(this.checklistState[key]);
            return `
              <label class="check-row">
                <input type="checkbox" data-ck-key="${esc(key)}"${checked ? " checked" : ""} />
                <span>${esc(itemText)}</span>
              </label>
            `;
          })
          .join("");
        return `
          <div class="checklist-group">
            <h4>${esc(grp.categoria)}</h4>
            <p class="checklist-obs">${esc(grp.observacao)}</p>
            <div class="checkbox-stack">${itemsHtml}</div>
          </div>
        `;
      })
      .join("");

    out.innerHTML = `
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Cota mais específica</div><div class="kpi-val">${esc(res.modalidade_mais_especifica)}</div></div>
        <div class="kpi-box"><div class="kpi-label">Renda per capita</div><div class="kpi-val">${esc(formatBRL(res.renda_per_capita))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Teto baixa renda (1 SM)</div><div class="kpi-val">${esc(formatBRL(res.teto_baixa_renda))}</div></div>
      </div>
      <div class="alert-box alert-blue">
        <strong>Cascata de concorrência:</strong> ${esc(res.modalidades_elegiveis_em_cascata.join(" -> "))}<br />
        <span>${esc(res.explicacao_cascata)}</span>
      </div>
      ${
        res.ordem_remanejamento_sugerida.length > 0
          ? `<p style="font-size:0.85rem;color:var(--ink-secondary)"><strong>Remanejamento de ociosas (Port. 704/2025):</strong> ${esc(res.ordem_remanejamento_sugerida.join(" -> "))}</p>`
          : ""
      }
      ${renderAlerts(res.alertas, "alert-amber")}
      ${groupsHtml ? `<h3 style="margin:0.8rem 0 0.5rem;font-size:1rem">Checklist documental interativo (salvo apenas neste aparelho)</h3>${groupsHtml}` : ""}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;

    out.querySelectorAll("[data-ck-key]").forEach((ck) => {
      ck.addEventListener("change", () => {
        const k = ck.getAttribute("data-ck-key");
        if (k) {
          this.checklistState[k] = ck.checked;
          saveJsonStorage(CHECKLIST_KEY, this.checklistState);
        }
      });
    });
  }

  runFies() {
    const out = document.getElementById("fies-result");
    if (!out || !this.paramsData) return;
    const entrada = {
      mensalidade_integral: document.getElementById("fies-mensalidade")?.value || "0",
      semestres: document.getElementById("fies-semestres")?.value || "8",
      medicina: document.getElementById("fies-medicina")?.checked ?? false,
      renda_familiar_bruta_mensal: document.getElementById("fies-renda")?.value || "0",
      pessoas_familia: document.getElementById("fies-pessoas")?.value || "1",
      cadunico_ativo: document.getElementById("fies-cadunico")?.checked ?? false,
      prouni_parcial_50: document.getElementById("fies-prouni50")?.checked ?? false,
      nota_media_enem: document.getElementById("fies-nota-enem")?.value || null,
      nota_redacao_enem: document.getElementById("fies-redacao")?.value || null,
      ano_enem: document.getElementById("fies-ano-enem")?.value || null,
      renda_esperada_pos_formatura: document.getElementById("fies-renda-pos")?.value || null,
    };
    const res = simularFiesFinanceiro(entrada, this.getActiveParams());
    const modMap = { fies_social: "FIES Social (até 100%)", fies_regular: "FIES Regular", inelegivel: "Inelegível" };
    const modCls = res.modalidade === "inelegivel" ? "badge-red" : "badge-green";
    const posStr =
      res.parcela_pos_formatura_teto_13pct !== null
        ? `${formatBRL(res.parcela_pos_formatura_teto_13pct)}/mês`
        : "Informe renda pós";

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${modCls}">${esc(modMap[res.modalidade] || res.modalidade)}</span>
        ${res.dispensa_comprovacao_renda_cpsa ? '<span class="badge badge-blue">Dispensa renda CPSA</span>' : ""}
        ${res.dispensa_fiador_fg_fies ? '<span class="badge badge-blue">Sem fiador (FG-FIES)</span>' : ""}
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Renda per capita</div><div class="kpi-val">${esc(formatBRL(res.renda_per_capita))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Financiado / semestre</div><div class="kpi-val">${esc(formatBRL(res.valor_financiado_semestral))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Coparticipação mensal</div><div class="kpi-val">${esc(formatBRL(res.coparticipacao_mensal_estimada))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Saldo projetado (s/ IPCA)</div><div class="kpi-val">${esc(formatBRL(res.saldo_devedor_total_real))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Teto parcela 13%</div><div class="kpi-val">${esc(posStr)}</div></div>
      </div>
      ${renderAlerts(res.motivos_inelegibilidade, "alert-red")}
      ${renderAlerts(res.alertas, "alert-amber")}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  }

  runBolsas() {
    const out = document.getElementById("bolsas-result");
    if (!out || !this.paramsData) return;
    const vinculos = [...document.querySelectorAll("[data-bolsa-vinculo]:checked")].map((el) =>
      el.getAttribute("data-bolsa-vinculo"),
    );
    const entrada = {
      renda_familiar_bruta_mensal: document.getElementById("bolsas-renda")?.value || "0",
      pessoas_familia: document.getElementById("bolsas-pessoas")?.value || "1",
      instituicao_federal: document.getElementById("bolsas-federal")?.checked ?? true,
      indigena_ou_quilombola: document.getElementById("bolsas-iq")?.checked ?? false,
      pcd: document.getElementById("bolsas-pcd")?.checked ?? false,
      curso_carga_minima_5h_ou_ept: document.getElementById("bolsas-5h")?.checked ?? false,
      modalidade_curso: document.getElementById("bolsas-modalidade-curso")?.value || "presencial",
      bolsas_e_vinculos: vinculos,
      valor_outros_auxilios_permanencia_mensal:
        document.getElementById("bolsas-outros-auxilios")?.value || "0",
      familia_recebe_bolsa_familia: document.getElementById("bolsas-pbf")?.checked ?? false,
      familia_recebe_bpc: document.getElementById("bolsas-bpc")?.checked ?? false,
    };

    const res = verificarPnaesEAcumuloBolsas(entrada, this.getActiveParams());
    const [paeLabel, paeCls] = PAE_LABELS[res.faixa_prioridade_pae] || [
      res.faixa_prioridade_pae,
      "badge-blue",
    ];

    const analiseRows = res.analise_acumulo
      .map((item) => {
        const [stLabel, stCls] = ACUMULO_LABELS[item.status] || [item.status, "badge-blue"];
        const nomes = item.itens.map((k) => BOLSAS_LABELS[k] || k).join(" + ");
        return `
          <tr>
            <td><strong>${esc(nomes)}</strong><br /><small>${esc(item.explicacao)}</small></td>
            <td><span class="badge ${stCls}">${esc(stLabel)}</span></td>
          </tr>
        `;
      })
      .join("");

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${paeCls}">${esc(paeLabel)}</span>
        <span class="badge ${res.acumulo_valido ? "badge-green" : "badge-red"}">${res.acumulo_valido ? "Acúmulo compatível" : "Conflito ou teto excedido"}</span>
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Renda per capita</div><div class="kpi-val">${esc(formatBRL(res.renda_per_capita))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Bolsa Permanência (PBP)</div><div class="kpi-val">${res.elegivel_pbp ? esc(formatBRL(res.valor_pbp_mensal)) : "Inelegível"}</div></div>
        <div class="kpi-box"><div class="kpi-label">Auxílios vs Teto 1,5 SM</div><div class="kpi-val">${esc(formatBRL(res.total_auxilios_permanencia_estimado))}</div></div>
      </div>
      ${
        analiseRows
          ? `<div class="table-scroll" style="margin-bottom:0.75rem"><table class="data-table"><thead><tr><th>Combinação / Regra</th><th>Status</th></tr></thead><tbody>${analiseRows}</tbody></table></div>`
          : ""
      }
      ${renderAlerts(res.alertas, "alert-amber")}
      ${renderAlerts(res.alertas_cadunico_pbf_bpc, "alert-blue")}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  }

  runEstagio() {
    const out = document.getElementById("estagio-result");
    if (!out || !this.paramsData) return;
    const entrada = {
      modalidade: document.getElementById("estagio-modalidade")?.value || "nao_obrigatorio",
      nivel_ensino: document.getElementById("estagio-nivel")?.value || "medio_tecnico_superior",
      horas_dia: document.getElementById("estagio-horas-dia")?.value || "6",
      horas_semana: document.getElementById("estagio-horas-semana")?.value || "30",
      meses_contrato: document.getElementById("estagio-meses")?.value || "12",
      bolsa_mensal: document.getElementById("estagio-bolsa")?.value || "0",
      auxilio_transporte_mensal: document.getElementById("estagio-transporte")?.value || "0",
      pcd: document.getElementById("estagio-pcd")?.checked ?? false,
      possui_matricula_ativa: document.getElementById("estagio-vinculo-ativo")?.checked ?? true,
      possui_tce_assinado_3_partes: document.getElementById("estagio-tce")?.checked ?? true,
      atividades_compativeis_com_curso: document.getElementById("estagio-ppc")?.checked ?? true,
      possui_supervisor_na_area: document.getElementById("estagio-supervisor")?.checked ?? true,
      estagiarios_por_supervisor: document.getElementById("estagio-por-sup")?.value || "1",
      relatorio_semestral_enviado: document.getElementById("estagio-relatorio")?.checked ?? true,
      possui_seguro_acidentes: document.getElementById("estagio-seguro")?.checked ?? true,
      agente_cobrou_taxa_estudante: document.getElementById("estagio-taxa")?.checked ?? false,
    };
    const res = calcularDireitosEstagio(entrada, this.getActiveParams());
    const riscoCls =
      res.risco_vinculo_clt === "alto"
        ? "badge-red"
        : res.risco_vinculo_clt === "moderado"
          ? "badge-amber"
          : "badge-green";
    const sinaisHtml = res.sinais_fraude_clt
      .map(
        (s) =>
          `<div class="alert-box alert-red"><strong>[${esc(s.gravidade.toUpperCase())}] ${esc(s.codigo)}:</strong> ${esc(s.descricao)} <em>(${esc(s.base_legal)})</em></div>`,
      )
      .join("");

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${res.jornada_conforme ? "badge-green" : "badge-red"}">${res.jornada_conforme ? `Jornada regular (até ${res.limite_horas_dia}h/${res.limite_horas_semana}h)` : "Jornada acima do teto"}</span>
        <span class="badge ${riscoCls}">Risco vínculo CLT: ${esc(res.risco_vinculo_clt.toUpperCase())}</span>
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Recesso devido</div><div class="kpi-val">${res.dias_recesso_total_acumulado} dias</div></div>
        <div class="kpi-box"><div class="kpi-label">Valor do recesso (s/ 1/3)</div><div class="kpi-val">${esc(formatBRL(res.valor_recesso_estimado))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Jornada máx. em provas</div><div class="kpi-val">${res.horas_dia_periodo_provas.toFixed(2)}h/dia</div></div>
      </div>
      ${sinaisHtml}
      ${renderAlerts(res.alertas, "alert-blue")}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  }

  runAprendiz() {
    const out = document.getElementById("aprendiz-result");
    if (!out || !this.paramsData) return;
    const entrada = {
      idade: document.getElementById("aprendiz-idade")?.value || "17",
      pcd: document.getElementById("aprendiz-pcd")?.checked ?? false,
      concluiu_ensino_fundamental: document.getElementById("aprendiz-ef")?.checked ?? true,
      horas_dia: document.getElementById("aprendiz-horas-dia")?.value || "6",
      horas_semana: document.getElementById("aprendiz-horas-semana")?.value || "30",
      salario_hora_informado: document.getElementById("aprendiz-sal-hora")?.value || null,
      salario_mensal_informado: document.getElementById("aprendiz-sal-mensal")?.value || null,
      meses_contrato: document.getElementById("aprendiz-meses")?.value || "12",
      familia_recebe_bpc: document.getElementById("aprendiz-bpc")?.checked ?? false,
      familia_recebe_bolsa_familia: document.getElementById("aprendiz-pbf")?.checked ?? false,
    };
    const res = calcularDireitosAprendiz(entrada, this.getActiveParams());

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${res.elegivel ? "badge-green" : "badge-red"}">${res.elegivel ? "Elegível" : "Inelegível"}</span>
        <span class="badge ${res.jornada_conforme ? "badge-green" : "badge-red"}">${res.jornada_conforme ? `Jornada até ${res.limite_horas_dia}h/dia` : "Acima do limite"}</span>
        <span class="badge ${res.salario_conforme ? "badge-green" : "badge-red"}">${res.salario_conforme ? "Piso respeitado" : "Abaixo do piso mínimo"}</span>
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Salário-hora mínimo</div><div class="kpi-val">${esc(formatBRL(res.salario_hora_minimo))}/h</div></div>
        <div class="kpi-box"><div class="kpi-label">Piso mensal (c/ DSR)</div><div class="kpi-val">${esc(formatBRL(res.salario_mensal_piso_estimado))}</div></div>
        <div class="kpi-box"><div class="kpi-label">FGTS 2% / mês</div><div class="kpi-val">${esc(formatBRL(res.fgts_mensal_estimado))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Férias escolares (&lt;18)</div><div class="kpi-val">${res.ferias_coincidentes_escolares_obrigatorio ? "Obrigatório" : "Regra geral"}</div></div>
      </div>
      ${renderAlerts(res.motivos_inelegibilidade, "alert-red")}
      <div class="alert-box alert-green"><strong>BPC/LOAS:</strong> ${esc(res.impacto_bpc)}</div>
      <div class="alert-box alert-amber"><strong>Bolsa Família:</strong> ${esc(res.impacto_bolsa_familia)}</div>
      ${renderAlerts(res.alertas, "alert-blue")}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  }

  runMeiaEntrada() {
    const out = document.getElementById("meia-entrada-result");
    if (!out || !this.paramsData) return;
    const entrada = {
      nivel_ensino: document.getElementById("meia-nivel")?.value || "graduacao",
      modalidade_ensino: document.getElementById("meia-modalidade")?.value || "presencial",
      matricula_ativa: document.getElementById("meia-vinculo-ativo")?.checked ?? true,
      idade: document.getElementById("meia-idade")?.value || "20",
      cadunico_ativo: document.getElementById("meia-cadunico")?.checked ?? false,
      renda_familiar_total_mensal: document.getElementById("meia-renda-total")?.value || null,
      pcd: document.getElementById("meia-pcd")?.checked ?? false,
      uf: document.getElementById("meia-uf")?.value || null,
    };
    const res = consultarMeiaEntradaEPasseLivre(
      entrada,
      this.getActiveParams(),
      this.paramsData.passe_livre_guia,
    );

    const plHtml = res.passe_livre_local
      ? `
        <div class="alert-box alert-green">
          <strong>${esc(res.passe_livre_local.uf)} — ${esc(res.passe_livre_local.programa)}</strong> (${esc(res.passe_livre_local.esfera)})<br />
          <span>${esc(res.passe_livre_local.resumo)}</span><br />
          <small>Critério típico: ${esc(res.passe_livre_local.criterio_tipico)} · <a href="${esc(res.passe_livre_local.url_oficial)}" target="_blank" rel="noopener">${esc(res.passe_livre_local.canal_oficial)} ↗</a></small>
        </div>
      `
      : `<div class="alert-box alert-blue">${esc(res.nota_passe_livre_competencia_local)}</div>`;

    out.innerHTML = `
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">CIE/DNE Estudantil</div><div class="kpi-val">${res.direito_meia_entrada_estudante ? "Elegível" : "Não elegível"}</div></div>
        <div class="kpi-box"><div class="kpi-label">ID Jovem (15–29)</div><div class="kpi-val">${res.direito_meia_entrada_id_jovem ? "Elegível" : "Não elegível"}</div></div>
        <div class="kpi-box"><div class="kpi-label">Validade CIE/DNE</div><div class="kpi-val">${esc(res.validade_cie_dne || "—")}</div></div>
      </div>
      ${plHtml}
      ${renderAlerts(res.alertas, "alert-amber")}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  }

  setTecMode(mode) {
    const valid = new Set(["etec", "cotas", "partiu"]);
    const target = valid.has(mode) ? mode : "etec";
    this.tecMode = target;

    document.querySelectorAll("[data-tec-mode]").forEach((btn) => {
      const active = btn.getAttribute("data-tec-mode") === target;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });

    ["etec", "cotas", "partiu"].forEach((key) => {
      const group = document.getElementById(`tec-group-${key}`);
      if (group) group.hidden = key !== target;
    });
  }

  setEjaMode(mode) {
    const valid = new Set(["certificacao", "rotas"]);
    const target = valid.has(mode) ? mode : "certificacao";
    this.ejaMode = target;

    document.querySelectorAll("[data-eja-mode]").forEach((btn) => {
      const active = btn.getAttribute("data-eja-mode") === target;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });

    ["certificacao", "rotas"].forEach((key) => {
      const group = document.getElementById(`eja-group-${key}`);
      if (group) group.hidden = key !== target;
    });
  }

  runTecnico() {
    const out = document.getElementById("tecnico-result");
    if (!out || !this.paramsData) return;
    const params = this.getActiveParams();
    const val = (id) => document.getElementById(id)?.value ?? "";
    const chk = (id) => Boolean(document.getElementById(id)?.checked);

    if (this.tecMode === "cotas") {
      const res = classificarCotasTecnico(
        {
          fundamental_publico_integral: chk("tec-cotas-fundamental") && !chk("tec-cotas-privado"),
          escola_comunitaria_campo_conveniada: chk("tec-cotas-comunitaria"),
          certificacao_encceja_fundamental: chk("tec-cotas-encceja"),
          idade: val("tec-cotas-idade") || null,
          estudante_menor_de_18: chk("tec-cotas-menor18"),
          cursou_fundamental_privado: chk("tec-cotas-privado"),
          renda_familiar_bruta_mensal: val("tec-cotas-renda") || "0",
          pessoas_familia: val("tec-cotas-pessoas") || "1",
          autodeclarado_ppi: val("tec-cotas-ppi") || "nenhum",
          quilombola: chk("tec-cotas-quilombola"),
          pcd: chk("tec-cotas-pcd"),
          possui_cadunico_atualizado: chk("tec-cotas-cadunico"),
          modalidade_tecnico: val("tec-cotas-modalidade") || "integrado",
        },
        params,
        this.paramsData.cotas_checklists,
      );

      const checklistHtml = (res.checklist_documental || [])
        .map(
          (blk) => `
          <div class="checklist-group">
            <h4>${esc(blk.categoria)}</h4>
            <p class="checklist-obs">${esc(blk.observacao || "")}</p>
            <ul>${(blk.itens || []).map((i) => `<li>${esc(i)}</li>`).join("")}</ul>
          </div>`,
        )
        .join("");

      out.innerHTML = `
        <div class="badges-row" style="margin-bottom:0.75rem">
          <span class="badge ${res.atende_criterio_escola ? "badge-green" : "badge-red"}">
            ${esc(res.modalidade_mais_especifica)}
          </span>
          <span class="badge ${res.atende_baixa_renda ? "badge-blue" : "badge-amber"}">
            ${res.atende_baixa_renda ? "Baixa renda <= 1 SM" : "Acima de 1 SM (LI_*)"}
          </span>
        </div>
        <div class="kpi-strip">
          <div class="kpi-box"><div class="kpi-label">Modalidade alvo</div><div class="kpi-val">${esc(res.modalidade_mais_especifica)}</div></div>
          <div class="kpi-box"><div class="kpi-label">Renda per capita</div><div class="kpi-val">${esc(formatBRL(res.renda_per_capita))}</div></div>
          <div class="kpi-box"><div class="kpi-label">Teto Lei 14.723</div><div class="kpi-val">${esc(formatBRL(res.teto_baixa_renda))}</div></div>
          <div class="kpi-box"><div class="kpi-label">Cascata</div><div class="kpi-val" style="font-size:0.9rem">${esc((res.modalidades_elegiveis_em_cascata || []).join(" → "))}</div></div>
        </div>
        <div class="alert-box alert-blue">${esc(res.explicacao_cascata)}</div>
        ${renderAlerts(res.alertas, "alert-amber")}
        <h3 style="margin:1rem 0 0.5rem;font-size:0.98rem">Checklist documental para matrícula no IF</h3>
        ${checklistHtml}
        ${renderCitations(res.citacoes_legais, res.aviso_legal)}
      `;
      return;
    }

    if (this.tecMode === "partiu") {
      const res = verificarPartiuIf(
        {
          matriculado_9_ano_publica: chk("tec-partiu-9ano"),
          fundamental_integral_escola_publica: chk("tec-partiu-publico"),
          renda_familiar_bruta_mensal: val("tec-partiu-renda") || "0",
          pessoas_familia: val("tec-partiu-pessoas") || "1",
          autodeclarado_ppi: val("tec-partiu-ppi") || "nenhum",
          quilombola: chk("tec-partiu-quilombola"),
          pcd: chk("tec-partiu-pcd"),
          possui_cadunico_atualizado: chk("tec-partiu-cadunico"),
        },
        params,
      );

      const sitMap = {
        prioritario_partiu_if: ["Prioritário Partiu IF", "badge-green"],
        escola_publica_sem_criterio_prioritario: ["Pública (sem critério prioritário)", "badge-amber"],
        inelegivel: ["Inelegível ao Partiu IF", "badge-red"],
      };
      const [sitLabel, sitCls] = sitMap[res.situacao] || [res.situacao, "badge-blue"];

      out.innerHTML = `
        <div class="badges-row" style="margin-bottom:0.75rem">
          <span class="badge ${sitCls}">${esc(sitLabel)}</span>
          ${(res.grupos_prioritarios || []).map((g) => `<span class="badge badge-blue">${esc(g)}</span>`).join("")}
        </div>
        <div class="kpi-strip">
          <div class="kpi-box"><div class="kpi-label">Ajuda de custo</div><div class="kpi-val">${esc(formatBRL(res.ajuda_custo_mensal))}/mês</div></div>
          <div class="kpi-box"><div class="kpi-label">Duração</div><div class="kpi-val">${esc(String(res.duracao_meses))} meses</div></div>
          <div class="kpi-box"><div class="kpi-label">Total estimado</div><div class="kpi-val">${esc(formatBRL(res.valor_total_estimado))}</div></div>
          <div class="kpi-box"><div class="kpi-label">Carga / Freq. mín.</div><div class="kpi-val">${esc(String(res.carga_horaria_horas))}h · ${esc(String(res.frequencia_minima_percentual))}%</div></div>
          <div class="kpi-box"><div class="kpi-label">Renda per capita</div><div class="kpi-val">${esc(formatBRL(res.renda_per_capita))}</div></div>
        </div>
        ${renderAlerts(res.alertas, "alert-amber")}
        ${
          res.checklist_documental?.length
            ? `<div class="checklist-group"><h4>Documentos típicos nos editais dos IFs</h4><ul>${res.checklist_documental
                .map((i) => `<li>${esc(i)}</li>`)
                .join("")}</ul></div>`
            : ""
        }
        ${renderCitations(res.citacoes_legais, res.aviso_legal)}
      `;
      return;
    }

    // Submodo padrão: Vestibulinho ETEC & Redes Estaduais
    const res = calcularVestibulinhoEtec(
      {
        acertos: val("tec-etec-acertos") || 0,
        total_questoes: val("tec-etec-total") || 50,
        modalidade_curso: val("tec-etec-modalidade") || "ensino_medio_integrado",
        afrodescendente: chk("tec-etec-afro"),
        escolaridade_publica_fundamental_6_ao_9: chk("tec-etec-publica"),
        nota_prova_aptidao: val("tec-etec-aptidao") || null,
        pcd: chk("tec-etec-pcd"),
        vagas_turma: val("tec-etec-vagas") || 40,
        uf_referencia: val("tec-etec-uf") || null,
      },
      params,
      this.paramsData.vestibulinhos_guia,
    );

    const bonusPct = Math.round(Number(res.percentual_bonus_total || 0) * 100);
    const redesHtml = (res.redes_estaduais_uf || [])
      .map(
        (r) => `
        <div class="offer-item">
          <div class="offer-top">
            <h4 class="offer-title">${esc(r.sigla)} — ${esc(r.nome)}</h4>
            <span class="badge badge-blue">${esc(r.uf)}</span>
          </div>
          <div class="offer-meta">${esc(r.forma_ingresso)}</div>
          <p style="margin:0 0 0.4rem;font-size:0.84rem">${esc(r.acoes_afirmativas)}</p>
          ${r.url_oficial ? `<a href="${esc(r.url_oficial)}" target="_blank" rel="noopener">Portal oficial ↗</a>` : ""}
        </div>`,
      )
      .join("");

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${res.pontuacao_acrescida_aplicavel ? "badge-green" : "badge-blue"}">
          ${res.pontuacao_acrescida_aplicavel ? `Bônus +${bonusPct}% (${res.fator_multiplicador}x)` : "Sem pontuação acrescida nesta modalidade"}
        </span>
        <span class="badge badge-blue">${esc(res.formula_aplicada)}</span>
        ${res.supera_maximo_prova ? '<span class="badge badge-amber">Nota supera máximo bruto (regra válida!)</span>' : ""}
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Nota base</div><div class="kpi-val">${esc(String(res.nota_base))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Fator bônus</div><div class="kpi-val">${esc(String(res.fator_multiplicador))}x</div></div>
        <div class="kpi-box"><div class="kpi-label">Nota final ETEC</div><div class="kpi-val">${esc(String(res.nota_final))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Ganho (+%)</div><div class="kpi-val">+${esc(String(res.ganho_pontuacao_acrescida))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Vagas PcD turma</div><div class="kpi-val">${esc(String(res.vagas_reservadas_pcd_turma))}</div></div>
      </div>
      ${renderAlerts(res.alertas, "alert-amber")}
      ${redesHtml ? `<h3 style="margin:1rem 0 0.5rem;font-size:0.98rem">Redes técnicas públicas de referência</h3><div class="offers-list">${redesHtml}</div>` : ""}
      ${
        res.criterios_desempate?.length
          ? `<div class="checklist-group" style="margin-top:0.75rem"><h4>Critérios de desempate</h4><ul>${res.criterios_desempate
              .map((c) => `<li>${esc(c)}</li>`)
              .join("")}</ul></div>`
          : ""
      }
      ${
        this.paramsData.cnct_eixos?.etec_demanda_referencia?.length
          ? `<div class="checklist-group" style="margin-top:0.75rem">
               <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:0.5rem;margin-bottom:0.45rem">
                 <h4 style="margin:0">Referências de concorrência ETEC-SP (candidatos/vaga)</h4>
                 <button type="button" class="btn btn-sm" id="btn-go-catalogo-tecnico">Explorar Catálogo Técnico CNCT ↗</button>
               </div>
               <div class="badges-row">
                 ${this.paramsData.cnct_eixos.etec_demanda_referencia
                   .slice(0, 6)
                   .map(
                     (ref) =>
                       `<span class="badge badge-neutral">${esc(ref.curso)}: ${esc(ref.demanda_referencia)}</span>`,
                   )
                   .join("")}
               </div>
             </div>`
          : ""
      }
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
    document.getElementById("btn-go-catalogo-tecnico")?.addEventListener("click", () => {
      this.selectTab("catalogo-tecnico", true);
    });
  }

  runEja() {
    const out = document.getElementById("eja-result");
    if (!out || !this.paramsData) return;
    const params = this.getActiveParams();
    const val = (id) => document.getElementById(id)?.value ?? "";
    const chk = (id) => Boolean(document.getElementById(id)?.checked);

    const renderUfBox = (ufInfo) => {
      if (!ufInfo) return "";
      const cls = ufInfo.secretaria_emite_enem === false ? "alert-red" : "alert-blue";
      return `
        <div class="alert-box ${cls}">
          <strong>${esc(ufInfo.uf)} — ${esc(ufInfo.secretaria_estadual)}</strong> ·
          Canal recomendado: <strong>${esc(ufInfo.canal_recomendado)}</strong><br />
          <span>${esc(ufInfo.observacao)}</span>
          ${ufInfo.url_referencia ? `<br /><small><a href="${esc(ufInfo.url_referencia)}" target="_blank" rel="noopener">Norma / orientação oficial ↗</a></small>` : ""}
        </div>`;
    };

    const renderCrossLinks = (links) =>
      (links || [])
        .map(
          (lk) => `
          <div class="alert-box alert-green">
            <strong>${esc(lk.projeto)} · ${esc(lk.ferramenta)}</strong><br />
            <span>${esc(lk.descricao)}</span>
            ${lk.url ? ` <a href="${esc(lk.url)}" target="_blank" rel="noopener">Acessar ↗</a>` : ""}
          </div>`,
        )
        .join("");

    if (this.ejaMode === "rotas") {
      const res = orientarRotasEja(
        {
          idade: Number(val("eja-rotas-idade") || 18),
          escolaridade_atual: val("eja-rotas-esc") || "fundamental_completo",
          deseja_curso_tecnico: chk("eja-rotas-tecnico"),
          trabalha_ou_sem_tempo_diurno: chk("eja-rotas-trabalha"),
          cadunico_ativo: chk("eja-rotas-cadunico"),
          uf: val("eja-rotas-uf") || null,
        },
        params,
        this.paramsData.certificadoras_enem,
      );

      const rotasHtml = (res.rotas_recomendadas || [])
        .map(
          (rt) => `
          <div class="offer-item">
            <div class="offer-top">
              <h4 class="offer-title">${esc(rt.nome)}</h4>
              <span class="badge ${rt.elegivel_agora ? "badge-green" : "badge-amber"}">
                ${rt.elegivel_agora ? "Disponível agora" : `Falta(m) ${esc(String(rt.anos_faltantes))} ano(s) (mín. ${esc(String(rt.idade_minima_exigida))}+)`}
              </span>
            </div>
            <p style="margin:0 0 0.35rem;font-size:0.86rem">${esc(rt.resumo)}</p>
            <div class="offer-meta">
              Base: ${esc(rt.base_legal)}
              ${rt.url_oficial ? ` · <a href="${esc(rt.url_oficial)}" target="_blank" rel="noopener">Portal oficial ↗</a>` : ""}
            </div>
          </div>`,
        )
        .join("");

      out.innerHTML = `
        <div class="badges-row" style="margin-bottom:0.75rem">
          <span class="badge badge-blue">${esc(res.nivel_objetivo)}</span>
          ${res.pode_certificar_direto_medio_18_mais ? '<span class="badge badge-green">Certificação direta 18+ liberada</span>' : ""}
          ${res.potencial_pe_de_meia_eja ? '<span class="badge badge-green">Potencial Pé-de-Meia EJA (19–24)</span>' : ""}
        </div>
        ${renderUfBox(res.orientacao_certificadora_uf)}
        ${renderAlerts(res.alertas, "alert-amber")}
        <div class="offers-list">${rotasHtml}</div>
        ${renderCrossLinks(res.cross_links)}
        ${renderCitations(res.citacoes_legais, res.aviso_legal)}
      `;
      return;
    }

    // Submodo padrão: Certificação ENCCEJA & ENEM
    const elim = [];
    if (chk("eja-cert-elim-lc")) elim.push("linguagens");
    if (chk("eja-cert-elim-ch")) elim.push("humanas");
    if (chk("eja-cert-elim-cn")) elim.push("natureza");
    if (chk("eja-cert-elim-mt")) elim.push("matematica");

    const res = avaliarCertificacaoEja(
      {
        exame: val("eja-cert-exame") || "enem_medio",
        idade_data_primeira_prova: Number(val("eja-cert-idade") || 18),
        indicou_certificacao_inscricao: chk("eja-cert-indicou"),
        nota_linguagens: val("eja-cert-lc") || null,
        nota_humanas: val("eja-cert-ch") || null,
        nota_natureza: val("eja-cert-cn") || null,
        nota_matematica: val("eja-cert-mt") || null,
        nota_redacao: val("eja-cert-red") || null,
        areas_ja_eliminadas: elim,
        uf: val("eja-cert-uf") || null,
      },
      params,
      this.paramsData.certificadoras_enem,
    );

    const stMap = {
      certificado_completo: ["Certificação completa atingida", "badge-green"],
      declaracao_parcial: ["Declaração parcial de proficiência", "badge-amber"],
      sem_eliminacao_nesta_edicao: ["Sem área eliminada nesta edição", "badge-red"],
      inelegivel_requisitos: ["Requisitos mínimos não atendidos", "badge-red"],
    };
    const [stLabel, stCls] = stMap[res.status_geral] || [res.status_geral, "badge-blue"];
    const areaBadge = {
      aprovada_nesta_edicao: ["Aprovada", "badge-green"],
      eliminada_anteriormente: ["Eliminada", "badge-blue"],
      pendente: ["Pendente", "badge-red"],
      nao_informada: ["Sem nota", "badge-amber"],
    };

    const rowsHtml = (res.areas_detalhadas || [])
      .map((a) => {
        const [lbl, cls] = areaBadge[a.status] || [a.status, "badge-blue"];
        const notaTxt = a.nota !== null && a.nota !== undefined ? String(a.nota) : "—";
        return `
          <tr>
            <td><strong>${esc(a.nome_exibicao)}</strong><br /><small style="color:var(--ink-muted)">${esc(a.observacao)}</small></td>
            <td class="num"><strong>${esc(notaTxt)}</strong><br /><small style="color:var(--ink-muted)">mín. ${esc(String(a.nota_minima_exigida))}</small></td>
            <td><span class="badge ${cls}">${esc(lbl)}</span></td>
          </tr>`;
      })
      .join("");

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${stCls}">${esc(stLabel)}</span>
        <span class="badge ${res.habilita_cotas_lei_14723 ? "badge-green" : "badge-blue"}">
          ${res.habilita_cotas_lei_14723 ? "Habilita cotas Lei 14.723 (se s/ privada)" : "Conferir etapa/escola privada"}
        </span>
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Etapa</div><div class="kpi-val">${res.etapa_certificada === "ensino_medio" ? "Médio" : "Fundamental"}</div></div>
        <div class="kpi-box"><div class="kpi-label">Idade mín.</div><div class="kpi-val">${esc(String(res.idade_minima_exigida))}+ (${res.atende_idade ? "OK" : "Abaixo"})</div></div>
        <div class="kpi-box"><div class="kpi-label">Piso / área</div><div class="kpi-val">${esc(String(res.nota_minima_area))} pts</div></div>
        <div class="kpi-box"><div class="kpi-label">Redação</div><div class="kpi-val">${res.redacao_nota !== null ? esc(String(res.redacao_nota)) : "—"} / ${esc(String(res.nota_minima_redacao))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Parciais</div><div class="kpi-val">${esc(String((res.areas_para_declaracao_parcial || []).length))} área(s)</div></div>
      </div>
      ${renderUfBox(res.orientacao_certificadora_uf)}
      ${renderAlerts(res.alertas, "alert-amber")}
      <div class="table-scroll" style="margin:0.75rem 0">
        <table class="data-table">
          <thead><tr><th>Área do conhecimento</th><th>Nota / Mín.</th><th>Situação</th></tr></thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
      ${renderCrossLinks(res.cross_links)}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  }

  setFreqMode(mode) {
    const valid = new Set(["faltas", "afastamento", "nem"]);
    const target = valid.has(mode) ? mode : "faltas";
    this.freqMode = target;

    document.querySelectorAll("[data-freq-mode]").forEach((btn) => {
      const active = btn.getAttribute("data-freq-mode") === target;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });

    ["faltas", "afastamento", "nem"].forEach((key) => {
      const group = document.getElementById(`freq-group-${key}`);
      if (group) group.hidden = key !== target;
    });
  }

  setBasicaMode(mode) {
    const valid = new Set(["corte", "aee", "lei15100"]);
    const target = valid.has(mode) ? mode : "corte";
    this.basicaMode = target;

    document.querySelectorAll("[data-basica-mode]").forEach((btn) => {
      const active = btn.getAttribute("data-basica-mode") === target;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });

    ["corte", "aee", "lei15100"].forEach((key) => {
      const group = document.getElementById(`basica-group-${key}`);
      if (group) group.hidden = key !== target;
    });
  }

  setMatMode(mode) {
    const valid = new Set(["lista", "privada"]);
    const target = valid.has(mode) ? mode : "lista";
    this.matMode = target;

    document.querySelectorAll("[data-mat-mode]").forEach((btn) => {
      const active = btn.getAttribute("data-mat-mode") === target;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });

    ["lista", "privada"].forEach((key) => {
      const group = document.getElementById(`mat-group-${key}`);
      if (group) group.hidden = key !== target;
    });
  }

  runFrequencia() {
    const out = document.getElementById("frequencia-result");
    if (!out || !this.paramsData) return;
    const params = this.getActiveParams();
    const val = (id) => document.getElementById(id)?.value ?? "";
    const chk = (id) => Boolean(document.getElementById(id)?.checked);

    if (this.freqMode === "afastamento") {
      const res = verificarAfastamentoLegal(
        {
          motivo: val("freq-afast-motivo") || "saude_exercicios_domiciliares",
          mes_gestacao: val("freq-afast-mes-gestacao") || null,
          possui_atestado_ou_declaracao: chk("freq-afast-doc"),
          instituicao_publica: chk("freq-afast-publica"),
        },
        params,
      );

      out.innerHTML = `
        <div class="badges-row" style="margin-bottom:0.75rem">
          <span class="badge badge-green">Amparado por regime legal especial</span>
          <span class="badge badge-blue">CID não obrigatório</span>
          ${res.cobrar_taxa_segunda_chamada_proibido ? '<span class="badge badge-blue">Taxa 2ª chamada proibida</span>' : ""}
        </div>
        <div class="kpi-strip">
          <div class="kpi-box"><div class="kpi-label">CID no atestado</div><div class="kpi-val">Dispensado</div></div>
          <div class="kpi-box"><div class="kpi-label">Ativ. alternativas</div><div class="kpi-val">${res.direito_provas_ou_atividades_alternativas ? "Garantido" : "Não"}</div></div>
          ${res.duracao_padrao_meses ? `<div class="kpi-box"><div class="kpi-label">Duração padrão</div><div class="kpi-val">${esc(String(res.duracao_padrao_meses))} meses</div></div>` : ""}
        </div>
        ${renderAlerts(res.alertas, "alert-amber")}
        <div class="checklist-group">
          <h4>Requisitos documentais</h4>
          <ul>${res.requisitos_documentais.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
        </div>
        <div class="checklist-group">
          <h4>Prazos e procedimentos</h4>
          <ul>${res.prazos_e_procedimentos.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>
        </div>
        ${renderCitations(res.citacoes_legais, res.aviso_legal)}
      `;
      return;
    }

    if (this.freqMode === "nem") {
      const res = conferirCargaNovoEnsinoMedio(
        {
          modalidade: val("freq-nem-modalidade") || "regular",
          horas_fgb_ofertadas: val("freq-nem-fgb") || 0,
          horas_itinerario_ou_tecnico_ofertadas: val("freq-nem-itinerario") || 0,
          curso_tecnico_cnct_horas: val("freq-nem-cnct") || null,
        },
        params,
      );

      out.innerHTML = `
        <div class="badges-row" style="margin-bottom:0.75rem">
          <span class="badge ${res.conforme_lei_14945 ? "badge-green" : "badge-red"}">
            ${res.conforme_lei_14945 ? "Conforme Lei nº 14.945/2024" : "Abaixo do mínimo da Lei 14.945"}
          </span>
          ${res.regra_articulacao_300h_aplicavel ? '<span class="badge badge-blue">Articulação CNCT (1.800h FGB)</span>' : ""}
        </div>
        <div class="kpi-strip">
          <div class="kpi-box"><div class="kpi-label">FGB mínima</div><div class="kpi-val">${esc(String(res.fgb_minima_exigida))}h</div></div>
          <div class="kpi-box"><div class="kpi-label">Itinerário / Téc. mín.</div><div class="kpi-val">${esc(String(res.itinerario_ou_tecnico_minimo))}h</div></div>
          <div class="kpi-box"><div class="kpi-label">Total ofertado</div><div class="kpi-val">${esc(String(res.total_ofertado))}h / ${esc(String(res.total_minimo_exigido))}h</div></div>
        </div>
        <div class="alert-box alert-blue">${esc(res.regra_aplicada)}</div>
        ${renderAlerts(res.alertas, "alert-amber")}
        ${renderCitations(res.citacoes_legais, res.aviso_legal)}
      `;
      return;
    }

    // Submodo padrão: Frequência 60/75/80%
    const res = avaliarFrequenciaMultiRegra(
      {
        etapa: val("freq-etapa") || "medio",
        unidade: val("freq-unidade") || "aulas",
        total_previsto: val("freq-total") || "1",
        faltas_acumuladas: val("freq-faltas") || "0",
        faltas_amparadas_lei: val("freq-amparadas") || "0",
        idade_estudante: val("freq-idade") || null,
        recebe_pe_de_meia: chk("freq-pedemeia"),
        recebe_bolsa_familia: chk("freq-bolsafam"),
        participa_partiu_if: chk("freq-partiuif"),
      },
      params,
    );

    const sitMap = {
      regular_todos_pisos: ["Regular em todos os pisos", "badge-green"],
      atencao_zona_critica_pe_de_meia: ["Zona crítica Pé-de-Meia (75%–79,9%)", "badge-amber"],
      atende_pre_escola_60: ["Regular Pré-escola (60%+)", "badge-green"],
      risco_reprovacao_ldb: ["Abaixo do mínimo LDB", "badge-red"],
    };
    const [sitLabel, sitCls] = sitMap[res.situacao_geral] || [res.situacao_geral, "badge-blue"];

    const rowsHtml = (res.pisos || [])
      .map((p) => {
        const badgeCls = p.atendido ? "badge-green" : p.aplicavel_ao_perfil ? "badge-red" : "badge-amber";
        const badgeLbl = p.atendido ? "Atendido" : "Abaixo";
        const subMeta = p.atendido
          ? `saldo: ${p.saldo_faltas_restantes}`
          : `excesso: ${p.excedente_faltas}`;
        return `
          <tr>
            <td><strong>${esc(p.nome)}</strong><br /><small style="color:var(--ink-muted)">${esc(p.regra_legal)}</small></td>
            <td class="num"><strong>${esc(String(p.max_faltas_permitidas))}</strong><br /><small style="color:var(--ink-muted)">${esc(subMeta)}</small></td>
            <td><span class="badge ${badgeCls}">${esc(badgeLbl)}</span></td>
          </tr>`;
      })
      .join("");

    const crossHtml = (res.cross_links || [])
      .map(
        (lk) => `
        <div class="alert-box alert-green">
          <strong>${esc(lk.projeto)} · ${esc(lk.ferramenta)}</strong><br />
          <span>${esc(lk.descricao)}</span>
          ${lk.url ? ` <a href="${esc(lk.url)}" target="_blank" rel="noopener">Acessar ↗</a>` : ""}
        </div>`,
      )
      .join("");

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${sitCls}">${esc(sitLabel)}</span>
        ${res.zona_critica_pe_de_meia ? '<span class="badge badge-red">Perde parcela R$ 200 Pé-de-Meia</span>' : ""}
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Frequência apurada</div><div class="kpi-val">${esc(String(res.frequencia_atual_pct))}%</div></div>
        <div class="kpi-box"><div class="kpi-label">Faltas computáveis</div><div class="kpi-val">${esc(String(res.faltas_computaveis))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Presenças</div><div class="kpi-val">${esc(String(res.presencas_computaveis))} / ${esc(String(res.total_previsto))}</div></div>
      </div>
      ${renderAlerts(res.alertas, res.zona_critica_pe_de_meia || !res.atende_75 ? "alert-red" : "alert-amber")}
      <div class="table-scroll" style="margin:0.75rem 0">
        <table class="data-table">
          <thead><tr><th>Piso legal</th><th>Máx. / Saldo</th><th>Status</th></tr></thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
      ${crossHtml}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  }

  runBasica() {
    const out = document.getElementById("basica-result");
    if (!out || !this.paramsData) return;
    const params = this.getActiveParams();
    const val = (id) => document.getElementById(id)?.value ?? "";
    const chk = (id) => Boolean(document.getElementById(id)?.checked);

    if (this.basicaMode === "aee") {
      const res = verificarInclusaoAee(
        {
          tipo_escola: val("basica-aee-escola") || "publica",
          publico_alvo_aee: val("basica-aee-publico") || "tea",
          necessita_profissional_apoio: chk("basica-aee-apoio"),
          escola_recusou_vaga: chk("basica-aee-recusa"),
          escola_cobrou_taxa_extra: chk("basica-aee-taxa"),
        },
        params,
      );

      out.innerHTML = `
        <div class="badges-row" style="margin-bottom:0.75rem">
          <span class="badge badge-green">Vaga garantida em classe comum</span>
          <span class="badge badge-blue">Laudo não exigido p/ iniciar AEE</span>
          <span class="badge ${res.tem_violacao_grave ? "badge-red" : "badge-green"}">
            ${res.tem_violacao_grave ? "Violação grave apontada" : "Taxa extra proibida (ADI 5357)"}
          </span>
        </div>
        ${renderAlerts(res.alertas, res.tem_violacao_grave ? "alert-red" : "alert-amber")}
        <div class="checklist-group">
          <h4>Direitos exigíveis</h4>
          <ul>${res.direitos_exigiveis.map((d) => `<li>${esc(d)}</li>`).join("")}</ul>
        </div>
        <div class="checklist-group">
          <h4>Plano Educacional Individualizado (PEI) e documentos</h4>
          <ul>${res.checklist_pei_e_documentos.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>
        </div>
        <div class="checklist-group">
          <h4>Canais de denúncia</h4>
          <ul>${res.canais_denuncia.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>
        </div>
        ${renderCitations(res.citacoes_legais, res.aviso_legal)}
      `;
      return;
    }

    if (this.basicaMode === "lei15100") {
      const res = verificarLei15100Dispositivos(
        {
          momento_escolar: val("basica-disp-momento") || "recreio_intervalo",
          autorizacao_docente_pedagogica: chk("basica-disp-pedagogico"),
          uso_acessibilidade_ou_inclusao: chk("basica-disp-acessibilidade"),
          uso_condicao_saude: chk("basica-disp-saude"),
          situacao_perigo_ou_forca_maior: chk("basica-disp-perigo"),
        },
        params,
      );

      out.innerHTML = `
        <div class="badges-row" style="margin-bottom:0.75rem">
          <span class="badge ${res.uso_permitido ? "badge-green" : "badge-red"}">
            ${res.uso_permitido ? "Uso PERMITIDO neste contexto" : "Uso RESTRITO (Lei 15.100/2025)"}
          </span>
        </div>
        <div class="alert-box ${res.uso_permitido ? "alert-green" : "alert-blue"}">${esc(res.resumo_regra)}</div>
        ${renderAlerts(res.alertas, "alert-amber")}
        ${
          res.excecoes_aplicaveis.length
            ? `<div class="checklist-group"><h4>Exceções legais aplicáveis</h4><ul>${res.excecoes_aplicaveis
                .map((e) => `<li>${esc(e)}</li>`)
                .join("")}</ul></div>`
            : ""
        }
        <div class="checklist-group">
          <h4>Orientações escola e família</h4>
          <ul>${res.orientacoes_escola_familia.map((o) => `<li>${esc(o)}</li>`).join("")}</ul>
        </div>
        ${renderCitations(res.citacoes_legais, res.aviso_legal)}
      `;
      return;
    }

    // Submodo padrão: Corte Etário 31/03 & Direito à Vaga
    const res = calcularCorteEtarioEVaga(
      {
        ano_nascimento: val("basica-ano-nasc") || 2021,
        aniversario_ate_31_marco: chk("basica-ate-31-marco"),
        ano_letivo_alvo: val("basica-ano-alvo") || 2027,
        ja_cursava_etapa_anterior_em_transferencia: chk("basica-transferencia"),
        precisa_transporte_escolar: chk("basica-transporte"),
        vaga_negada_ou_fila_espera: chk("basica-vaga-negada"),
      },
      params,
    );

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge badge-green">${esc(res.etapa_indicada)}</span>
        ${res.dever_estado_vaga_imediato ? '<span class="badge badge-blue">Dever imediato de vaga (Tema 548)</span>' : ""}
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Data-corte</div><div class="kpi-val">${esc(res.data_corte)}</div></div>
        <div class="kpi-box"><div class="kpi-label">Idade no corte</div><div class="kpi-val">${esc(String(res.idade_em_31_marco))} anos</div></div>
        <div class="kpi-box"><div class="kpi-label">Obrigatório (4–17)</div><div class="kpi-val">${res.ensino_obrigatorio_para_familia ? "Sim" : "Facultativo"}</div></div>
      </div>
      ${renderAlerts(res.alertas, "alert-amber")}
      <div class="checklist-group">
        <h4>Roteiro de exigibilidade da vaga e continuidade</h4>
        <ul>${res.roteiro_exigibilidade_vaga.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
      </div>
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  }

  runMaterialEscolar() {
    const out = document.getElementById("material-escolar-result");
    if (!out || !this.paramsData) return;
    const params = this.getActiveParams();
    const val = (id) => document.getElementById(id)?.value ?? "";
    const chk = (id) => Boolean(document.getElementById(id)?.checked);

    if (this.matMode === "privada") {
      const res = verificarEscolaPrivada(
        {
          situacao: val("mat-priv-situacao") || "desistencia_antes_aulas",
          dias_antecedencia_planilha: val("mat-priv-dias") || null,
          valor_pago_antecipado: val("mat-priv-valor") || null,
          percentual_retencao_exigido: val("mat-priv-pct") || null,
          inadimplencia_no_ano_anterior: chk("mat-priv-inadimplente"),
        },
        params,
      );

      const kpisHtml =
        res.valor_pago_antecipado !== null
          ? `
        <div class="kpi-strip">
          <div class="kpi-box"><div class="kpi-label">Valor pago</div><div class="kpi-val">${esc(formatBRL(res.valor_pago_antecipado))}</div></div>
          <div class="kpi-box"><div class="kpi-label">Teto ref. 10%</div><div class="kpi-val">${esc(formatBRL(res.valor_referencia_max_10pct || 0))}</div></div>
          <div class="kpi-box"><div class="kpi-label">Restituição mín.</div><div class="kpi-val">${esc(formatBRL(res.valor_restituicao_minima_referencia || 0))}</div></div>
        </div>`
          : "";

      out.innerHTML = `
        <div class="badges-row" style="margin-bottom:0.75rem">
          <span class="badge ${res.pratica_ilegal_ou_abusiva ? "badge-red" : "badge-blue"}">
            ${res.pratica_ilegal_ou_abusiva ? "Prática ilegal / abusiva apontada" : "Orientação legal aplicável"}
          </span>
          <span class="badge badge-blue">Planilha 45 dias (Lei 9.870)</span>
        </div>
        <div class="alert-box ${res.pratica_ilegal_ou_abusiva ? "alert-red" : "alert-blue"}">
          <strong>${esc(res.enquadramento_legal)}</strong><br />
          <span>${esc(res.explicacao_detalhada)}</span>
        </div>
        ${kpisHtml}
        ${renderAlerts(res.alertas, "alert-amber")}
        <div class="checklist-group">
          <h4>Direitos garantidos</h4>
          <ul>${res.direitos_garantidos.map((d) => `<li>${esc(d)}</li>`).join("")}</ul>
        </div>
        ${renderCitations(res.citacoes_legais, res.aviso_legal)}
      `;
      return;
    }

    // Submodo padrão: Auditor de Lista de Material Escolar
    const texto = val("mat-lista-texto");
    const piiErr = checkTextFieldPII([["Lista de material", texto]]);
    if (piiErr) {
      out.innerHTML = `<div class="alert-box alert-red">${esc(piiErr)}</div>`;
      return;
    }

    const linhas = String(texto || "")
      .split(/[\r\n;]+/)
      .map((s) => s.trim())
      .filter(Boolean);
    if (linhas.length === 0) {
      out.innerHTML = `<div class="alert-box alert-blue">Cole ao menos um item na caixa ao lado para auditar pela Lei nº 12.886/2013 e pelo CDC.</div>`;
      return;
    }

    const res = auditarListaMaterial(
      {
        itens_texto: texto,
        etapa: val("mat-etapa") || "fundamental",
      },
      params,
      this.paramsData.material_escolar_regras,
    );

    const statusBadge = {
      proibido: ["Proibido", "badge-red"],
      alerta: ["Alerta CDC", "badge-amber"],
      permitido: ["OK", "badge-green"],
    };

    const rowsHtml = (res.itens_auditados || [])
      .map((item) => {
        const [lbl, cls] = statusBadge[item.status] || [item.status, "badge-blue"];
        return `
          <tr>
            <td><strong>${esc(item.item_original)}</strong></td>
            <td><small style="color:var(--ink-muted)">${esc(item.motivo)}</small></td>
            <td><span class="badge ${cls}">${esc(lbl)}</span></td>
          </tr>`;
      })
      .join("");

    const letterHtml = res.modelo_solicitacao_anonima
      ? `
      <div class="checklist-group" style="margin-top:0.85rem">
        <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:0.5rem">
          <h4 style="margin:0">Texto-modelo anônimo para escola / Procon</h4>
          <button type="button" class="btn btn-sm" id="btn-copy-letter">Copiar modelo</button>
        </div>
        <span id="copy-letter-status" class="badge badge-green" hidden style="margin-top:0.4rem"></span>
        <pre class="letter-box">${esc(res.modelo_solicitacao_anonima)}</pre>
      </div>`
      : "";

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${res.total_proibidos > 0 ? "badge-red" : "badge-green"}">
          ${res.total_proibidos} proibido(s) (Lei 12.886)
        </span>
        <span class="badge ${res.total_alertas > 0 ? "badge-amber" : "badge-blue"}">
          ${res.total_alertas} alerta(s) CDC
        </span>
        <span class="badge badge-green">${res.total_permitidos} permitido(s)</span>
      </div>
      ${renderAlerts(res.alertas, "alert-amber")}
      <div class="table-scroll" style="margin:0.75rem 0">
        <table class="data-table">
          <thead><tr><th>Item da lista</th><th>Análise legal</th><th>Status</th></tr></thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
      ${letterHtml}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;

    document.getElementById("btn-copy-letter")?.addEventListener("click", () => {
      const txt = res.modelo_solicitacao_anonima || "";
      const st = document.getElementById("copy-letter-status");
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard
          .writeText(txt)
          .then(() => {
            if (st) {
              st.textContent = "Modelo anônimo copiado para a área de transferência.";
              st.hidden = false;
            }
          })
          .catch(() => {});
      }
    });
  }

  async runCatalogoTecnico() {
    const out = document.getElementById("catalogo-tecnico-result");
    const statusBadge = document.getElementById("cattec-status-badge");
    if (!out) return;

    const val = (id) => document.getElementById(id)?.value ?? "";
    const uf = val("cattec-uf") || null;
    const municipio = val("cattec-municipio") || null;
    const escola = val("cattec-instituicao") || null;
    const curso = val("cattec-curso") || null;
    const eixo = val("cattec-eixo") || null;

    const piiErr = checkTextFieldPII([
      ["Município", municipio || ""],
      ["Instituição", escola || ""],
      ["Curso", curso || ""],
      ["Eixo CNCT", eixo || ""],
    ]);
    if (piiErr) {
      out.innerHTML = `<div class="alert-box alert-red">${esc(piiErr)}</div>`;
      return;
    }

    try {
      if (!this.tecnicoCatalog) {
        if (statusBadge) {
          statusBadge.textContent = "Carregando catálogo…";
          statusBadge.className = "badge badge-amber";
        }
        out.innerHTML = `<div class="alert-box alert-blue">Carregando catálogo Técnico/CNCT offline…</div>`;
        this.tecnicoCatalog = await loadTecnicoCatalog(
          `${this.basePath}data/tecnico-catalog.json.gz`,
        );
      }
      if (statusBadge) {
        const total = (this.tecnicoCatalog.ofertas || []).length.toLocaleString("pt-BR");
        statusBadge.textContent = `${total} ofertas públicas · Offline pronto`;
        statusBadge.className = "badge badge-green";
      }

      const res = consultarCatalogoTecnico(
        {
          uf,
          municipio_busca: municipio,
          escola_busca: escola,
          curso_busca: curso,
          eixo_busca: eixo,
          rede: val("cattec-rede") || "todas",
          modalidade: val("cattec-modalidade") || "todas",
          limite: Number(val("cattec-limite") || 20),
        },
        this.tecnicoCatalog,
      );

      const redeStyle = {
        federal: ["REDE FEDERAL", "badge-green"],
        etec: ["ETEC-SP", "badge-blue"],
        estadual: ["ESTADUAL", "badge-neutral"],
        municipal: ["MUNICIPAL", "badge-neutral"],
      };

      const cards = res.ofertas
        .map((item) => {
          const [rLbl, rCls] = redeStyle[item.rede] || [item.rede.toUpperCase(), "badge-neutral"];
          const modsHtml = (item.modalidades || [])
            .map((m) => `<span class="badge badge-neutral">${esc(m)}</span>`)
            .join("");
          const demHtml = item.demanda_etec_referencia
            ? `<span class="badge badge-amber">Demanda ETEC ref.: ${esc(item.demanda_etec_referencia)} (${esc(item.demanda_etec_periodo || "ref.")})</span>`
            : "";
          return `
            <article class="offer-item">
              <div class="offer-top">
                <h4 class="offer-title">${esc(item.curso)}</h4>
                <span class="badge ${rCls}">${esc(rLbl)}</span>
              </div>
              <div class="offer-meta">
                <strong>${esc(item.escola)}</strong> · ${esc(item.municipio)}/${esc(item.uf)} · Código INEP ${esc(String(item.co_entidade))}
              </div>
              <div class="badges-row" style="margin-bottom:0.45rem">
                <span class="badge badge-blue">${esc(item.eixo_tecnologico)}</span>
                <span class="badge badge-neutral">CNCT ${esc(String(item.carga_horaria_minima_cnct))}h</span>
                <span class="badge badge-neutral">${esc(item.conselho_classe)}</span>
                ${modsHtml}
                ${demHtml}
              </div>
              <div style="font-size:0.79rem;color:var(--ink-muted)">
                Matrículas no Censo ${esc(String(res.ano_censo))}: <strong>${esc(item.matriculas_censo.toLocaleString("pt-BR"))}</strong>
              </div>
            </article>`;
        })
        .join("");

      const cnctCitacoes = [
        {
          norma: "Catálogo Nacional de Cursos Técnicos (CNCT / MEC-CNE)",
          dispositivo: "Cargas mínimas 800h/1.000h/1.200h",
          url_oficial:
            "https://www.gov.br/mec/pt-br/acesso-a-informacao/institucional/estrutura-organizacional/orgaos-especificos-singulares/secretaria-de-educacao-profissional/catalogos-nacionais-de-cursos/catalogo-nacional-de-cursos-tecnicos-cntc",
          resumo: "Define os 14 eixos tecnológicos, denominações oficiais e referenciais de classe.",
        },
        {
          norma: "Lei nº 11.892/2008 + Censo Escolar INEP",
          dispositivo: "Rede Federal, ETECs e redes públicas",
          url_oficial: "https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/microdados/censo-escolar",
          resumo: "Ofertas técnicas integradas, concomitantes, subsequentes e PROEJA por escola.",
        },
      ];

      out.innerHTML = `
        <div class="kpi-strip">
          <div class="kpi-box"><div class="kpi-label">Ofertas filtradas</div><div class="kpi-val">${esc(res.total_ofertas_filtradas.toLocaleString("pt-BR"))}</div></div>
          <div class="kpi-box"><div class="kpi-label">Exibidas</div><div class="kpi-val">${esc(String(res.ofertas.length))}</div></div>
          <div class="kpi-box"><div class="kpi-label">Censo INEP</div><div class="kpi-val">${esc(String(res.ano_censo))}</div></div>
          <div class="kpi-box"><div class="kpi-label">Privacidade</div><div class="kpi-val">Sem cadastro</div></div>
        </div>
        ${renderAlerts(res.alertas, "alert-amber")}
        <div class="offer-list">${cards}</div>
        ${renderCitations(cnctCitacoes, res.aviso_legal)}
      `;
      this.finalizeResult("catalogo-tecnico");
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      if (statusBadge) {
        statusBadge.textContent = "Falha no catálogo Técnico";
        statusBadge.className = "badge badge-red";
      }
      out.innerHTML = `<div class="alert-box alert-red">${esc(msg)}</div>`;
    }
  }

  async updateEscolasShardStatus() {
    const infoBar = document.getElementById("esc-shard-info");
    const badge = document.getElementById("esc-download-status");
    const manifest = this.paramsData?.escolas_manifest;
    const uf = (document.getElementById("esc-uf")?.value || "DF").toUpperCase();
    const entry = manifest?.ufs?.[uf];
    if (!entry) return;

    const kb = Math.max(1, Math.round(Number(entry.size_bytes || 0) / 1024));
    const cached = Boolean(this.escolasShards?.[uf]) || (await isEscolasUfCached(uf, manifest));
    if (infoBar) {
      const span = infoBar.querySelector("span");
      if (span) {
        span.textContent =
          `${uf}: ${Number(entry.total_escolas).toLocaleString("pt-BR")} escolas ` +
          `(${Number(entry.escolas_com_ideb).toLocaleString("pt-BR")} com IDEB) · ${kb} KB`;
      }
    }
    if (badge) {
      badge.textContent = cached ? `${uf} salvo offline` : `${uf} sob demanda (${kb} KB)`;
      badge.className = cached ? "badge badge-green" : "badge badge-blue";
    }
  }

  async runEscolas(forceDownload = false) {
    const out = document.getElementById("escolas-result");
    const badge = document.getElementById("esc-download-status");
    if (!out || !this.paramsData) return;

    const val = (id) => document.getElementById(id)?.value ?? "";
    const chk = (id) => Boolean(document.getElementById(id)?.checked);

    const uf = (val("esc-uf") || "DF").toUpperCase();
    const municipio = val("esc-municipio") || null;
    const termo = val("esc-termo") || null;

    const piiErr = checkTextFieldPII([
      ["Município", municipio || ""],
      ["Termo de busca", termo || ""],
    ]);
    if (piiErr) {
      out.innerHTML = `<div class="alert-box alert-red">${esc(piiErr)}</div>`;
      return;
    }

    const manifest = this.paramsData.escolas_manifest;
    const entry = manifest?.ufs?.[uf];
    if (!manifest || !entry) {
      out.innerHTML = `<div class="alert-box alert-red">Lista nacional de escolas indisponível.</div>`;
      return;
    }

    const kb = Math.max(1, Math.round(Number(entry.size_bytes || 0) / 1024));
    this.escolasShards = this.escolasShards || {};
    const alreadyReady =
      Boolean(this.escolasShards[uf]) || (await isEscolasUfCached(uf, manifest));

    if (!alreadyReady && !forceDownload) {
      await this.updateEscolasShardStatus();
      out.innerHTML = `
        <div class="alert-box alert-blue">
          Os dados estaduais de <strong>${esc(uf)}</strong> (${Number(entry.total_escolas).toLocaleString("pt-BR")} escolas,
          <strong>${kb} KB</strong>) são carregados apenas quando você pedir.
          Clique em <strong>Carregar UF</strong> ou <strong>Buscar Escolas na UF</strong> para consultar.
        </div>`;
      return;
    }

    try {
      let loaded = this.escolasShards[uf];
      if (!loaded) {
        if (badge) {
          badge.textContent = `Carregando ${uf} (${kb} KB)…`;
          badge.className = "badge badge-amber";
        }
        out.innerHTML = `<div class="alert-box alert-blue">Carregando lista de escolas de ${esc(uf)}…</div>`;
        loaded = await loadEscolasUf(uf, manifest, {
          baseUrl: `${this.basePath}data/escolas`,
        });
        this.escolasShards[uf] = loaded;
      }

      if (badge) {
        badge.textContent = `${uf} pronto · ${loaded.origem}`;
        badge.className = "badge badge-green";
      }

      const res = buscarEscolasBasica(
        {
          uf,
          municipio_busca: municipio,
          termo_busca: termo,
          rede: val("esc-rede") || "todas",
          etapa: val("esc-etapa") || "todas",
          localizacao: val("esc-localizacao") || "todas",
          apenas_aee: chk("esc-aee"),
          apenas_acessibilidade: chk("esc-acessibilidade"),
          apenas_biblioteca: chk("esc-biblioteca"),
          apenas_internet_alunos: chk("esc-internet"),
          apenas_quadra: chk("esc-quadra"),
          apenas_apoio_psicossocial: chk("esc-psicossocial"),
          apenas_com_ideb: chk("esc-com-ideb"),
          ordenar_por: val("esc-ordenar") || "relevancia",
          limite: Number(val("esc-limite") || 15),
        },
        loaded.shardData,
        entry,
        { origem: loaded.origem },
      );

      const redeStyle = {
        federal: ["FEDERAL", "badge-green"],
        estadual: ["ESTADUAL / DF", "badge-blue"],
        municipal: ["MUNICIPAL", "badge-blue"],
        privada: ["PRIVADA", "badge-neutral"],
      };

      const cards = res.escolas
        .map((e) => {
          const [rLbl, rCls] = redeStyle[e.rede] || [e.rede.toUpperCase(), "badge-neutral"];
          const bairroTxt = e.bairro ? ` · ${esc(e.bairro)}` : "";
          const etapasHtml = (e.etapas || [])
            .map((et) => `<span class="badge badge-neutral">${esc(et)}</span>`)
            .join("");
          const recHtml = (e.recursos || [])
            .map((rec) => {
              const cls =
                rec.includes("AEE") || rec.includes("Psicólogo") || rec.includes("Assistente social")
                  ? "badge-green"
                  : "badge-blue";
              return `<span class="badge ${cls}">${esc(rec)}</span>`;
            })
            .join("");

          const fmtIdeb = (v25, v23) =>
            v25 !== null && v25 !== undefined
              ? `${v25.toFixed(1)}${v23 !== null && v23 !== undefined ? ` <small>(2023: ${v23.toFixed(1)})</small>` : ""}`
              : "—";

          const idebHtml = e.possui_ideb
            ? `
              <div class="ideb-grid">
                <div class="ideb-pill"><span>IDEB AI 2025</span><strong>${fmtIdeb(e.ideb_ai_2025, e.ideb_ai_2023)}</strong></div>
                <div class="ideb-pill"><span>IDEB AF 2025</span><strong>${fmtIdeb(e.ideb_af_2025, e.ideb_af_2023)}</strong></div>
                <div class="ideb-pill"><span>IDEB EM 2025</span><strong>${fmtIdeb(e.ideb_em_2025, e.ideb_em_2023)}</strong></div>
              </div>`
            : `<div class="badges-row" style="margin-top:0.4rem"><span class="badge badge-neutral">Sem IDEB observado divulgado neste ciclo</span></div>`;

          return `
            <article class="offer-item">
              <div class="offer-top">
                <h4 class="offer-title">${esc(e.escola)}</h4>
                <span class="badge ${rCls}">${esc(rLbl)}</span>
              </div>
              <div class="offer-meta">
                ${esc(e.municipio)}${bairroTxt}/${esc(e.uf)} · ${esc(e.localizacao)} · INEP ${esc(String(e.co_entidade))} · <strong>${esc(e.matriculas_basica.toLocaleString("pt-BR"))}</strong> matrículas
              </div>
              ${etapasHtml ? `<div class="badges-row" style="margin-bottom:0.4rem">${etapasHtml}</div>` : ""}
              ${idebHtml}
              ${recHtml ? `<div class="badges-row" style="margin-top:0.45rem">${recHtml}</div>` : ""}
            </article>`;
        })
        .join("");

      const escCitacoes = [
        {
          norma: "Lei nº 9.394/1996 (LDB) e Decreto nº 6.094/2007",
          dispositivo: "Censo Escolar + IDEB INEP",
          url_oficial: "https://www.gov.br/inep/pt-br/areas-de-atuacao/pesquisas-estatisticas-e-indicadores/ideb",
          resumo: "Indicadores oficiais de aprovação, SAEB e matrícula escolar por unidade.",
        },
        {
          norma: "Lei nº 13.146/2015 (LBI) e Lei nº 13.935/2019",
          dispositivo: "AEE, Acessibilidade e Equipe Psicossocial",
          url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2019/lei/l13935.htm",
          resumo: "Registra recursos de inclusão, Libras/Braille, psicólogo e assistente social.",
        },
      ];

      const totalComIdeb = Number(
        res.total_com_ideb ?? res.escolas.filter((e) => e.possui_ideb).length,
      );

      out.innerHTML = `
        <div class="kpi-strip">
          <div class="kpi-box"><div class="kpi-label">Encontradas</div><div class="kpi-val">${esc(res.total_escolas_filtradas.toLocaleString("pt-BR"))}</div></div>
          <div class="kpi-box"><div class="kpi-label">Total em ${esc(res.uf)}</div><div class="kpi-val">${esc(res.total_escolas_uf.toLocaleString("pt-BR"))}</div></div>
          <div class="kpi-box"><div class="kpi-label">Censo / IDEB</div><div class="kpi-val">${esc(String(res.ano_censo))} / ${esc(String(res.ano_ideb))}</div></div>
          <div class="kpi-box"><div class="kpi-label">Com nota IDEB</div><div class="kpi-val">${esc(totalComIdeb.toLocaleString("pt-BR"))}</div></div>
        </div>
        ${renderAlerts(res.alertas, "alert-amber")}
        <div class="offer-list">${cards}</div>
        ${renderCitations(escCitacoes, res.aviso_legal)}
      `;
      this.finalizeResult("escolas");
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      if (badge) {
        badge.textContent = `Erro ao carregar ${uf}`;
        badge.className = "badge badge-red";
      }
      out.innerHTML = `<div class="alert-box alert-red">${esc(msg)}</div>`;
    }
  }

  readRedacaoInput() {
    const val = (id, fallback) => document.getElementById(id)?.value ?? fallback;
    const chk = (id) => Boolean(document.getElementById(id)?.checked);
    return {
      folha_em_branco: chk("redacao-folha-branco"),
      linhas_escritas: Number(val("redacao-linhas", "28")),
      fuga_total_tema: chk("redacao-fuga-tema"),
      tipo_nao_dissertativo: chk("redacao-nao-dissertativo"),
      copia_integral_motivadores: chk("redacao-copia-motivadores"),
      identificacao_ou_sinal_proibido: chk("redacao-identificacao"),
      desrespeito_ou_improperios_folha: chk("redacao-desrespeito"),
      c1_norma_culta: Number(val("redacao-c1", "160")),
      c2_compreensao_repertorio: Number(val("redacao-c2", "160")),
      c3_projeto_argumentacao: Number(val("redacao-c3", "160")),
      c4_coesao_operadores: Number(val("redacao-c4", "160")),
      c5_agente: chk("redacao-c5-agente"),
      c5_acao: chk("redacao-c5-acao"),
      c5_meio_modo: chk("redacao-c5-meio"),
      c5_efeito_finalidade: chk("redacao-c5-efeito"),
      c5_detalhamento: chk("redacao-c5-detalhamento"),
      peso_linguagens: val("redacao-peso-l", "1"),
      peso_humanas: val("redacao-peso-h", "1"),
      peso_natureza: val("redacao-peso-n", "1"),
      peso_matematica: val("redacao-peso-m", "1"),
      peso_redacao: val("redacao-peso-r", "2"),
      nota_redacao_meta: Number(val("redacao-meta", "920")),
      texto_rascunho: document.getElementById("redacao-rascunho")?.value || null,
    };
  }

  runRedacao() {
    const out = document.getElementById("redacao-result");
    if (!out) return;
    try {
      const res = avaliarRubricaRedacaoEnem(this.readRedacaoInput());
      this.lastRedacaoResult = res;

      const compCards = res.competencias
        .map(
          (c) => `
          <div class="offer-item">
            <div class="offer-top">
              <h4 class="offer-title">${esc(c.codigo)} · ${esc(c.nome_competencia)}</h4>
              <span class="badge ${c.pontuacao >= 160 ? "badge-green" : c.pontuacao >= 120 ? "badge-amber" : "badge-red"}">${c.pontuacao}/200</span>
            </div>
            <div class="offer-meta">${esc(c.nivel_label)} · ${esc(c.diagnostico)}</div>
          </div>`,
        )
        .join("");

      let linterHtml = "";
      if (res.linter_estrutural) {
        const lt = res.linter_estrutural;
        linterHtml = `
          <div class="sheet" style="margin:0.85rem 0;padding:0.85rem;border:1px solid var(--border-hairline)">
            <div class="offer-top">
              <h4 class="offer-title">Verificação Estrutural (apenas na tela, sem salvar)</h4>
              <span class="badge ${lt.alertas_estruturais.length === 0 ? "badge-green" : "badge-amber"}">${lt.linhas_estimadas} linhas est. · ${lt.total_paragrafos} parágrafos</span>
            </div>
            <div class="offer-meta" style="margin-top:0.35rem">
              ${lt.total_palavras} palavras · ${lt.total_caracteres} caracteres · Conectivos C4 interparágrafos: <strong>${lt.paragrafos_com_operador_c4}</strong>${lt.operadores_c4_encontrados.length ? ` (${esc(lt.operadores_c4_encontrados.join(", "))})` : ""}
            </div>
            ${renderAlerts(lt.alertas_estruturais, "alert-amber")}
            <p class="disclaimer" style="margin-top:0.45rem">${esc(lt.aviso_limite_linter)}</p>
          </div>`;
      }

      const prioHtml = res.prioridades_estudo
        .map((p) => `<li>${esc(p)}</li>`)
        .join("");

      out.innerHTML = `
        <div class="badges-row" style="margin-bottom:0.75rem">
          <span class="badge ${res.nota_zero_ativada ? "badge-red" : res.nota_total >= 800 ? "badge-green" : "badge-amber"}">
            ${res.nota_zero_ativada ? "NOTA ZERO ATIVADA" : `Nota INEP: ${res.nota_total}/1000`}
          </span>
          <span class="badge badge-blue">C5: ${res.c5_elementos_presentes}/5 (${res.c5_pontuacao} pts)</span>
          <span class="badge badge-blue">Peso SISU: ${res.peso_redacao_percentual.toFixed(2)}%</span>
        </div>
        ${res.nota_zero_ativada ? `<div class="alert-box alert-red"><strong>Motivos Nota Zero INEP:</strong> ${esc(res.motivos_nota_zero.join(" | "))}</div>` : ""}
        <div class="kpi-strip">
          <div class="kpi-box"><div class="kpi-label">Nota Simulada</div><div class="kpi-val">${res.nota_total}/1000</div></div>
          <div class="kpi-box"><div class="kpi-label">C5 (5 elementos)</div><div class="kpi-val">${res.c5_elementos_presentes}/5 (${res.c5_pontuacao})</div></div>
          <div class="kpi-box"><div class="kpi-label">Ganho até Meta</div><div class="kpi-val">+${res.impacto_sisu_meta_pontos.toFixed(2)} pts SISU</div></div>
          <div class="kpi-box"><div class="kpi-label">+1 nível / +40 pts</div><div class="kpi-val">+${res.impacto_por_elemento_c5_pontos.toFixed(2)} pts SISU</div></div>
        </div>
        ${linterHtml}
        <h3 style="margin:0.85rem 0 0.45rem;font-size:1rem">Detalhamento das 5 Competências INEP</h3>
        <div class="offer-list">${compCards}</div>
        <h3 style="margin:0.85rem 0 0.45rem;font-size:1rem">Plano de Ação Prioritário</h3>
        <ul class="bullet-list">${prioHtml}</ul>
        <div style="margin:0.85rem 0">
          <div style="display:flex;gap:0.5rem;align-items:center;flex-wrap:wrap;margin-bottom:0.45rem">
            <button type="button" id="btn-copy-rubrica-byoai" class="btn btn-sm btn-primary">Copiar critérios do INEP para revisar com IA</button>
            <span id="redacao-byo-feedback" class="badge badge-green" hidden></span>
          </div>
          <textarea class="rubrica-preview" rows="5" readonly aria-label="Critérios do INEP anônimos para revisão com IA">${esc(res.rubrica_byo_ai_texto)}</textarea>
        </div>
        ${renderCitations(res.citacoes_legais, res.aviso_legal)}
      `;

      out.querySelector("#btn-copy-rubrica-byoai")?.addEventListener("click", async () => {
        const ok = await this.copyText(res.rubrica_byo_ai_texto);
        const fb = out.querySelector("#redacao-byo-feedback");
        if (ok && fb) {
          fb.textContent = "Rubrica INEP copiada ✓";
          fb.hidden = false;
          setTimeout(() => {
            fb.hidden = true;
          }, 2500);
        }
      });
    } catch (err) {
      out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
    }
  }

  setEstudoMode(mode) {
    const valid = new Set(["simulado", "sm2", "caderno", "criar", "pacotes"]);
    const target = valid.has(mode) ? mode : "simulado";
    this.estudoMode = target;
    document.querySelectorAll("[data-estudo-mode]").forEach((btn) => {
      const active = btn.getAttribute("data-estudo-mode") === target;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });
  }

  async initEstudoView(autoLoadDemoIfRequested = false) {
    try {
      this.estudoPacks = await this.estudoStore.listPacks();
      if (this.estudoPacks.length > 0 && !this.estudoActivePackId) {
        this.estudoActivePackId = this.estudoPacks[0].pack_id;
      }
      if (autoLoadDemoIfRequested && this.estudoPacks.length === 0) {
        await this.loadEstudoDemoPack();
        return;
      }
      await this.renderEstudo();
    } catch (err) {
      const out = document.getElementById("estudo-result");
      if (out) {
        out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
      }
    }
  }

  async loadEstudoDemoPack() {
    const badge = document.getElementById("estudo-status-badge");
    if (badge) {
      badge.textContent = "Carregando simulado de exemplo…";
      badge.className = "badge badge-blue";
    }
    const loaded = await loadSameOriginPack(
      `${this.basePath}data/demo-pack.estudante-pack.json.gz`,
      `${this.basePath}data/demo-pack-manifest.json`,
    );
    await this.estudoStore.savePack(loaded.pack, loaded.sha256_gzip);
    this.estudoPacks = await this.estudoStore.listPacks();
    this.estudoActivePackId = loaded.pack.pack_id;
    this.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
    if (badge) {
      badge.textContent = `Exemplo pronto (${loaded.pack.questions.length} questões)`;
      badge.className = "badge badge-green";
    }
    await this.renderEstudo();
  }

  async importEstudoPackFile(file) {
    if (!file) return;
    const badge = document.getElementById("estudo-status-badge");
    try {
      const ab = await file.arrayBuffer();
      const decoded = await decodePackArrayBuffer(ab);
      const val = validarPacoteEstudante(decoded.pack, {
        actualSha256: decoded.sha256_gzip,
      });
      if (!val.valido) {
        throw new Error(val.erros.join(" | "));
      }
      await this.estudoStore.savePack(decoded.pack, decoded.sha256_gzip);
      this.estudoPacks = await this.estudoStore.listPacks();
      this.estudoActivePackId = decoded.pack.pack_id;
      this.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
      if (badge) {
        badge.textContent = `Importado: ${decoded.pack.pack_id} (${decoded.pack.questions.length} questões)`;
        badge.className = "badge badge-green";
      }
      await this.renderEstudo();
    } catch (err) {
      if (badge) {
        badge.textContent = "Pacote rejeitado";
        badge.className = "badge badge-red";
      }
      const out = document.getElementById("estudo-result");
      if (out) {
        out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
      }
    }
  }

  syncEstudoPackSelectors() {
    const packSel = document.getElementById("estudo-pack-select");
    const areaSel = document.getElementById("estudo-area-filtro");
    if (packSel) {
      if (this.estudoPacks.length === 0) {
        packSel.innerHTML = `<option value="">Nenhum pacote carregado ainda</option>`;
      } else {
        packSel.innerHTML = this.estudoPacks
          .map(
            (p) =>
              `<option value="${esc(p.pack_id)}"${p.pack_id === this.estudoActivePackId ? " selected" : ""}>${esc(p.title)} (${p.total_questions})</option>`,
          )
          .join("");
      }
    }
    const activeEntry = this.estudoPacks.find((p) => p.pack_id === this.estudoActivePackId) || this.estudoPacks[0] || null;
    if (activeEntry) {
      this.estudoActivePackId = activeEntry.pack_id;
    }
    if (areaSel) {
      const prevArea = areaSel.value || "todas";
      const areas = activeEntry?.pack?.questions
        ? Array.from(new Set(activeEntry.pack.questions.map((q) => q.area).filter(Boolean))).sort()
        : [];
      areaSel.innerHTML =
        `<option value="todas">Todas as áreas</option>` +
        areas.map((a) => `<option value="${esc(a)}">${esc(a)}</option>`).join("");
      if (areas.includes(prevArea)) areaSel.value = prevArea;
      else areaSel.value = "todas";
    }
    return activeEntry;
  }

  async renderEstudo() {
    const stage = document.getElementById("estudo-view-stage");
    const out = document.getElementById("estudo-result");
    if (!stage || !out) return;

    const activeEntry = this.syncEstudoPackSelectors();
    const pack = activeEntry?.pack || null;
    const areaFilter = document.getElementById("estudo-area-filtro")?.value || "todas";
    const { due, errors, all } = await listDueAndErrorCards(this.estudoStore);

    if (this.estudoMode === "criar") {
      this.renderEstudoCriarStage(stage);
    } else if (this.estudoMode === "pacotes") {
      this.renderEstudoPacotesStage(stage);
    } else if (!pack) {
      stage.innerHTML = `
        <div class="alert-box alert-blue">
          Nenhum simulado carregado ainda. Clique em <strong>Carregar Simulado de Exemplo (12 questões)</strong>
          acima, importe um pacote salvo ou
          <button type="button" id="btn-empty-ir-criar" class="btn btn-sm btn-primary" style="margin-left:0.35rem">Criar suas próprias questões →</button>
        </div>`;
      stage.querySelector("#btn-empty-ir-criar")?.addEventListener("click", () => {
        this.setEstudoMode("criar");
        this.renderEstudo();
      });
    } else if (this.estudoMode === "simulado") {
      const deck = (pack.questions || []).filter((q) => areaFilter === "todas" || q.area === areaFilter);
      if (deck.length === 0) {
        stage.innerHTML = `<div class="alert-box alert-amber">Nenhuma questão encontrada para a área selecionada.</div>`;
      } else {
        const idx = Math.min(this.estudoSession.index, deck.length - 1);
        this.estudoSession.index = idx;
        const q = deck[idx];
        const prevAnswer = this.estudoSession.answered[q.id] || null;
        const altHtml = q.question_kind === "discursiva_rubrica"
          ? `<ul class="bullet-list">${(q.rubric_criteria || []).map((c) => `<li>${esc(c)}</li>`).join("")}</ul>`
          : `<div class="estudo-option-list">${Object.entries(q.alternatives || {})
              .map(([k, text]) => {
                let cls = "estudo-option-btn";
                if (prevAnswer) {
                  if (k === q.correct_option) cls += " is-correct";
                  else if (k === prevAnswer.selected) cls += " is-wrong";
                }
                return `<button type="button" class="${cls}" data-estudo-opt="${esc(k)}"${prevAnswer ? " disabled" : ""}><strong>${esc(k)})</strong> ${esc(text)}</button>`;
              })
              .join("")}</div>`;

        stage.innerHTML = `
          <article class="offer-item" data-estudo-qid="${esc(q.id)}">
            <div class="offer-top">
              <h4 class="offer-title">Questão ${idx + 1} de ${deck.length} · ${esc(q.area)}</h4>
              <span class="badge badge-blue">${esc(q.discipline)} · ${esc(String(q.year))}</span>
            </div>
            <p style="margin:0.55rem 0;line-height:1.5">${esc(q.stem)}</p>
            ${q.has_image_dependency && q.alt_text ? `<div class="alert-box alert-blue"><strong>Audiodescrição WCAG:</strong> ${esc(q.alt_text)}</div>` : ""}
            ${altHtml}
            ${
              prevAnswer
                ? `<div class="alert-box ${prevAnswer.correct ? "alert-green" : "alert-red"}">
                    <strong>${prevAnswer.correct ? "Resposta correta!" : `Incorreta (Gabarito: ${esc(q.correct_option)}). Enviada ao Caderno de Erros para amanhã.`}</strong><br />
                    ${esc(q.explanation)}
                    <div class="offer-meta" style="margin-top:0.35rem">${esc(q.copyright_notice)}</div>
                  </div>`
                : ""
            }
            <div style="display:flex;gap:0.5rem;flex-wrap:wrap;margin-top:0.65rem">
              ${idx > 0 ? `<button type="button" id="btn-estudo-prev" class="btn btn-sm">← Anterior</button>` : ""}
              ${idx < deck.length - 1 ? `<button type="button" id="btn-estudo-next" class="btn btn-sm btn-primary">Próxima questão →</button>` : ""}
              <button type="button" id="btn-estudo-restart" class="btn btn-sm">Reiniciar simulado</button>
            </div>
          </article>`;

        stage.querySelectorAll("[data-estudo-opt]").forEach((btn) => {
          btn.addEventListener("click", async () => {
            const chosen = btn.getAttribute("data-estudo-opt");
            const isCorrect = chosen === q.correct_option;
            this.estudoSession.answered[q.id] = { selected: chosen, correct: isCorrect };
            if (isCorrect) this.estudoSession.correct += 1;
            else this.estudoSession.wrong += 1;
            await recordStudyOutcome(this.estudoStore, {
              packId: pack.pack_id,
              question: q,
              qualidade: isCorrect ? 4 : 1,
            });
            await this.renderEstudo();
          });
        });
        stage.querySelector("#btn-estudo-prev")?.addEventListener("click", () => {
          this.estudoSession.index = Math.max(0, this.estudoSession.index - 1);
          this.renderEstudo();
        });
        stage.querySelector("#btn-estudo-next")?.addEventListener("click", () => {
          this.estudoSession.index = Math.min(deck.length - 1, this.estudoSession.index + 1);
          this.renderEstudo();
        });
        stage.querySelector("#btn-estudo-restart")?.addEventListener("click", () => {
          this.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
          this.renderEstudo();
        });
      }
    } else if (this.estudoMode === "sm2") {
      const packMap = new Map(this.estudoPacks.map((p) => [p.pack_id, p.pack]));
      const queue = due.length > 0 ? due : errors;
      if (queue.length === 0) {
        stage.innerHTML = `<div class="alert-box alert-green">Nenhum item pendente para revisão hoje. Resolva questões no Simulado para agendar revisões!</div>`;
      } else {
        const card = queue[0];
        const cardPack = packMap.get(card.pack_id) || pack;
        const q = (cardPack?.questions || []).find((item) => item.id === card.question_id);
        stage.innerHTML = `
          <article class="offer-item" data-sm2-card="${esc(card.card_key)}">
            <div class="offer-top">
              <h4 class="offer-title">Revisão Inteligente · ${esc(card.discipline || card.area)}</h4>
              <span class="badge ${card.caderno_erros ? "badge-red" : "badge-blue"}">${card.caderno_erros ? "Caderno de Erros" : `Rep: ${card.repeticoes}`} · Facilidade ${Number(card.fator_facilidade).toFixed(2)}</span>
            </div>
            <p style="margin:0.5rem 0">${esc(q ? q.stem : `Questão ${card.question_id}`)}</p>
            ${
              this.estudoReviewReveal && q
                ? `<div class="alert-box alert-green">
                    <strong>Gabarito: ${esc(q.correct_option || "Rubrica")}</strong> — ${esc(q.explanation)}
                  </div>
                  <div style="font-size:0.84rem;font-weight:600;margin-top:0.5rem">Avalie o quanto você lembrou:</div>
                  <div class="sm2-rating-row">
                    <button type="button" class="btn btn-sm" data-sm2-rate="0">0 · Errei</button>
                    <button type="button" class="btn btn-sm" data-sm2-rate="2">2 · Revisar logo</button>
                    <button type="button" class="btn btn-sm" data-sm2-rate="3">3 · Difícil</button>
                    <button type="button" class="btn btn-sm btn-primary" data-sm2-rate="4">4 · Bom</button>
                    <button type="button" class="btn btn-sm btn-primary" data-sm2-rate="5">5 · Fácil</button>
                  </div>`
                : `<button type="button" id="btn-sm2-reveal" class="btn btn-primary btn-sm">Revelar gabarito e avaliar</button>`
            }
          </article>`;

        stage.querySelector("#btn-sm2-reveal")?.addEventListener("click", () => {
          this.estudoReviewReveal = true;
          this.renderEstudo();
        });
        stage.querySelectorAll("[data-sm2-rate]").forEach((btn) => {
          btn.addEventListener("click", async () => {
            const qual = Number(btn.getAttribute("data-sm2-rate"));
            if (q) {
              const outcome = await recordStudyOutcome(this.estudoStore, {
                packId: card.pack_id,
                question: q,
                qualidade: qual,
              });
              const badge = document.getElementById("estudo-status-badge");
              if (badge) {
                badge.textContent = `Próx. revisão em ${outcome.sm2.intervalo_novo_dias}d (${outcome.sm2.proxima_revisao_data})`;
                badge.className = outcome.sm2.entra_caderno_erros ? "badge badge-amber" : "badge badge-green";
              }
            }
            this.estudoReviewReveal = false;
            await this.renderEstudo();
          });
        });
      }
    } else if (this.estudoMode === "caderno") {
      if (errors.length === 0) {
        stage.innerHTML = `<div class="alert-box alert-green">Caderno de Erros vazio! Questões que você errar no simulado aparecem aqui automaticamente.</div>`;
      } else {
        const rows = errors
          .map(
            (c) => `
            <article class="offer-item">
              <div class="offer-top">
                <h4 class="offer-title">${esc(c.discipline || c.area)} · ${esc(c.topic || c.question_id)}</h4>
                <span class="badge badge-red">Revisão: ${esc(c.proxima_revisao_data)}</span>
              </div>
              <div class="offer-meta">ID: ${esc(c.question_id)} · Revisões: ${c.total_revisoes} · Facilidade: ${Number(c.fator_facilidade).toFixed(2)}</div>
            </article>`,
          )
          .join("");
        stage.innerHTML = `
          <div style="margin-bottom:0.65rem;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.5rem">
            <strong>${errors.length} item(ns) no Caderno de Erros</strong>
            <button type="button" id="btn-caderno-ir-sm2" class="btn btn-primary btn-sm">Revisar agora</button>
          </div>
          <div class="offer-list">${rows}</div>`;
        stage.querySelector("#btn-caderno-ir-sm2")?.addEventListener("click", () => {
          this.setEstudoMode("sm2");
          this.estudoReviewReveal = false;
          this.renderEstudo();
        });
      }
    } else {
      this.renderEstudoPacotesStage(stage);
    }

    const totalAnswered = this.estudoSession.correct + this.estudoSession.wrong;
    const pctAcerto = totalAnswered > 0 ? Math.round((this.estudoSession.correct * 100) / totalAnswered) : 0;

    out.innerHTML = `
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Pacotes locais</div><div class="kpi-val">${this.estudoPacks.length}</div></div>
        <div class="kpi-box"><div class="kpi-label">Sessão (Acertos)</div><div class="kpi-val">${this.estudoSession.correct}/${totalAnswered} (${pctAcerto}%)</div></div>
        <div class="kpi-box"><div class="kpi-label">Caderno de Erros</div><div class="kpi-val">${errors.length}</div></div>
        <div class="kpi-box"><div class="kpi-label">Cartões / Pendentes</div><div class="kpi-val">${all.length} / ${due.length}</div></div>
      </div>
      <div class="alert-box alert-blue">
        <strong>Armazenamento local e privado:</strong> seu histórico de revisão fica salvo apenas neste navegador, sem cadastro e removível a qualquer momento.
      </div>
      ${renderCitations(
        [
          {
            norma: "Revisão Espaçada & Lei nº 9.610/1998 (Direitos Autorais)",
            dispositivo: "Histórico local privado e pacotes compatíveis",
            url_oficial: "https://github.com/vstiago/estudante-br/blob/main/docs/PACK_SPEC.md",
            resumo: "Sem envio a servidores externos; dados e pacotes removíveis em 1 clique.",
          },
        ],
        "Módulo 100% offline e sem cadastro. Utilize apenas questões autorais ou com licença aberta.",
      )}
    `;
    if (this.activeTab === "estudo") {
      this.finalizeResult("estudo");
    }
  }

  triggerFileDownload(data, filename, mimeType = "application/octet-stream") {
    const payload = data instanceof Uint8Array || typeof data === "string" ? [data] : [String(data ?? "")];
    const blob = new Blob(payload, { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  renderEstudoCriarStage(stage) {
    const m = this.estudoBuilderMeta;
    let previewPrompt = "";
    try {
      previewPrompt = buildByoAiPackPrompt({
        tema: m.byoTema,
        examType: m.byoExame,
        quantidade: m.byoQtd,
      });
    } catch (err) {
      previewPrompt = err instanceof Error ? err.message : String(err);
    }

    const feedbackHtml = this.estudoBuilderFeedback
      ? `<div class="alert-box ${this.estudoBuilderFeedback.kind === "red" ? "alert-red" : "alert-green"}">${esc(this.estudoBuilderFeedback.text)}</div>`
      : "";

    const draftItemsHtml =
      this.estudoBuilderQuestions.length === 0
        ? `<p class="pack-builder-sub">Nenhuma questão no rascunho ainda. Importe um <code>.csv</code> ou adicione questões no formulário abaixo.</p>`
        : `<div class="pack-draft-list">${this.estudoBuilderQuestions
            .map(
              (q, idx) => `
              <div class="pack-draft-item">
                <div>
                  <strong>#${idx + 1} · ${esc(q.discipline)}</strong> (${esc(q.correct_option)})<br />
                  <span>${esc(q.stem.slice(0, 120))}${q.stem.length > 120 ? "…" : ""}</span>
                </div>
                <button type="button" class="btn btn-sm" data-builder-rm="${idx}">Remover</button>
              </div>`,
            )
            .join("")}</div>`;

    stage.innerHTML = `
      <div class="pack-builder-stack">
        ${feedbackHtml}
        <article class="pack-builder-card">
          <h4>1. Criador Manual &amp; Planilha CSV (100% Offline)</h4>
          <p class="pack-builder-sub">
            Crie flashcards ou simulados próprios, importe de planilhas (Excel/Sheets via CSV
            <code>;</code> ou <code>,</code>) e salve para praticar ou baixar como arquivo.
          </p>
          <div class="form-grid">
            <div class="field full">
              <label for="estudo-criar-titulo">Título do pacote autoral</label>
              <input id="estudo-criar-titulo" data-no-persist="true" type="text" value="${esc(m.title)}" />
            </div>
            <div class="field">
              <label for="estudo-criar-exame">Exame / Nível</label>
              <select id="estudo-criar-exame" data-no-persist="true">
                <option value="enem"${m.examType === "enem" ? " selected" : ""}>ENEM / Vestibular</option>
                <option value="etec"${m.examType === "etec" ? " selected" : ""}>Vestibulinho ETEC</option>
                <option value="if_tecnico"${m.examType === "if_tecnico" ? " selected" : ""}>Técnico IFs</option>
                <option value="encceja_medio"${m.examType === "encceja_medio" ? " selected" : ""}>ENCCEJA Médio</option>
                <option value="encceja_fund"${m.examType === "encceja_fund" ? " selected" : ""}>ENCCEJA Fundamental</option>
              </select>
            </div>
            <div class="field">
              <label for="estudo-criar-licenca">Licença do pacote autoral</label>
              <select id="estudo-criar-licenca" data-no-persist="true">
                <option value="CC0-1.0"${m.sourceLicense === "CC0-1.0" ? " selected" : ""}>CC0-1.0 (Livre)</option>
                <option value="MIT"${m.sourceLicense === "MIT" ? " selected" : ""}>MIT</option>
                <option value="CC-BY-4.0"${m.sourceLicense === "CC-BY-4.0" ? " selected" : ""}>CC-BY-4.0 (Com atribuição)</option>
              </select>
            </div>
          </div>

          <div style="display:flex;gap:0.5rem;flex-wrap:wrap;margin:0.6rem 0">
            <button type="button" id="btn-estudo-csv-template" class="btn btn-sm">Baixar modelo <code>.csv</code></button>
            <label class="btn btn-sm" for="estudo-criar-csv-file" style="cursor:pointer">Importar CSV (<code>;</code> ou <code>,</code>)</label>
            <input id="estudo-criar-csv-file" data-no-persist="true" type="file" accept=".csv,.txt" hidden />
          </div>

          <div class="form-grid">
            <div class="field">
              <label for="estudo-criar-area">Área</label>
              <input id="estudo-criar-area" data-no-persist="true" type="text" value="Ciências da Natureza" />
            </div>
            <div class="field">
              <label for="estudo-criar-disciplina">Disciplina</label>
              <input id="estudo-criar-disciplina" data-no-persist="true" type="text" value="Física" />
            </div>
            <div class="field full">
              <label for="estudo-criar-assunto">Assunto</label>
              <input id="estudo-criar-assunto" data-no-persist="true" type="text" value="Revisão autoral" />
            </div>
            <div class="field full">
              <label for="estudo-criar-enunciado">Enunciado da questão</label>
              <textarea id="estudo-criar-enunciado" data-no-persist="true" rows="2" placeholder="Digite o enunciado sem dados pessoais..."></textarea>
            </div>
            <div class="field">
              <label for="estudo-criar-alt-a">Alternativa A</label>
              <input id="estudo-criar-alt-a" data-no-persist="true" type="text" />
            </div>
            <div class="field">
              <label for="estudo-criar-alt-b">Alternativa B</label>
              <input id="estudo-criar-alt-b" data-no-persist="true" type="text" />
            </div>
            <div class="field">
              <label for="estudo-criar-alt-c">Alternativa C</label>
              <input id="estudo-criar-alt-c" data-no-persist="true" type="text" />
            </div>
            <div class="field">
              <label for="estudo-criar-alt-d">Alternativa D</label>
              <input id="estudo-criar-alt-d" data-no-persist="true" type="text" />
            </div>
            <div class="field">
              <label for="estudo-criar-alt-e">Alternativa E (opcional)</label>
              <input id="estudo-criar-alt-e" data-no-persist="true" type="text" />
            </div>
            <div class="field">
              <label for="estudo-criar-gabarito">Gabarito</label>
              <select id="estudo-criar-gabarito" data-no-persist="true">
                <option value="A">A</option>
                <option value="B">B</option>
                <option value="C" selected>C</option>
                <option value="D">D</option>
                <option value="E">E</option>
              </select>
            </div>
            <div class="field full">
              <label for="estudo-criar-explicacao">Comentário / Resolução (opcional)</label>
              <input id="estudo-criar-explicacao" data-no-persist="true" type="text" placeholder="Passo a passo da resposta correta..." />
            </div>
          </div>

          <div style="margin-top:0.55rem">
            <button type="button" id="btn-estudo-add-q" class="btn btn-sm">+ Adicionar questão ao rascunho</button>
          </div>
          <h5 style="margin:0.75rem 0 0.35rem;font-size:0.88rem">Questões no rascunho (${this.estudoBuilderQuestions.length})</h5>
          ${draftItemsHtml}
          <div style="display:flex;gap:0.5rem;flex-wrap:wrap;margin-top:0.65rem">
            <button type="button" id="btn-estudo-save-local" class="btn btn-sm btn-primary"${this.estudoBuilderQuestions.length === 0 ? " disabled" : ""}>Salvar na Biblioteca Local &amp; Praticar</button>
            <button type="button" id="btn-estudo-download-gz" class="btn btn-sm"${this.estudoBuilderQuestions.length === 0 ? " disabled" : ""}>Baixar pacote (.json.gz)</button>
          </div>
        </article>

        <details class="advanced-details">
          <summary>Opções avançadas: gerar questões com sua IA externa e colar JSON</summary>
          <article class="pack-builder-card" style="margin-top:0.65rem">
            <h4>2. Gerar questões com sua IA favorita &amp; Colar JSON</h4>
            <p class="pack-builder-sub">
              Copie o comando pronto, peça questões inéditas ao Gemini, ChatGPT ou Claude e cole o JSON abaixo.
            </p>
            <div class="form-grid">
              <div class="field full">
                <label for="estudo-byo-tema">Tema / Assunto para estudar (sem dados pessoais)</label>
                <input id="estudo-byo-tema" data-no-persist="true" type="text" value="${esc(m.byoTema)}" />
              </div>
              <div class="field">
                <label for="estudo-byo-exame">Estilo da prova</label>
                <select id="estudo-byo-exame" data-no-persist="true">
                  <option value="enem"${m.byoExame === "enem" ? " selected" : ""}>ENEM / Vestibular</option>
                  <option value="etec"${m.byoExame === "etec" ? " selected" : ""}>Vestibulinho ETEC</option>
                  <option value="if_tecnico"${m.byoExame === "if_tecnico" ? " selected" : ""}>Técnico IFs</option>
                  <option value="encceja_medio"${m.byoExame === "encceja_medio" ? " selected" : ""}>ENCCEJA Médio</option>
                  <option value="encceja_fund"${m.byoExame === "encceja_fund" ? " selected" : ""}>ENCCEJA Fundamental</option>
                </select>
              </div>
              <div class="field">
                <label for="estudo-byo-qtd">Questões (1–30)</label>
                <input id="estudo-byo-qtd" data-no-persist="true" type="number" min="1" max="30" value="${esc(String(m.byoQtd))}" />
              </div>
            </div>
            <div style="display:flex;gap:0.5rem;align-items:center;flex-wrap:wrap;margin:0.55rem 0">
              <button type="button" id="btn-estudo-copy-byo" class="btn btn-sm btn-primary">Copiar comando para sua IA</button>
              <span id="estudo-byo-copy-fb" class="badge badge-green" hidden></span>
            </div>
            <textarea id="estudo-byo-prompt-preview" data-no-persist="true" class="rubrica-preview" rows="4" readonly aria-label="Comando para gerar pacote com IA">${esc(previewPrompt)}</textarea>
            <div class="field full" style="margin-top:0.65rem">
              <label for="estudo-byo-json">Colar JSON gerado pela IA</label>
              <textarea id="estudo-byo-json" data-no-persist="true" rows="4" placeholder='Cole aqui o JSON gerado pela IA'>${esc(m.byoDraftText || "")}</textarea>
            </div>
            <div style="display:flex;gap:0.5rem;flex-wrap:wrap;margin-top:0.5rem">
              <button type="button" id="btn-estudo-import-json" class="btn btn-sm btn-primary">Validar &amp; Importar JSON</button>
              <button type="button" id="btn-estudo-download-json-gz" class="btn btn-sm">Baixar pacote (.json.gz)</button>
            </div>
          </article>
        </details>
      </div>`;

    const refreshPrompt = () => {
      this.estudoBuilderMeta.byoTema = stage.querySelector("#estudo-byo-tema")?.value || "";
      this.estudoBuilderMeta.byoExame = stage.querySelector("#estudo-byo-exame")?.value || "enem";
      this.estudoBuilderMeta.byoQtd = Number(stage.querySelector("#estudo-byo-qtd")?.value || 10);
      const preview = stage.querySelector("#estudo-byo-prompt-preview");
      if (preview) {
        try {
          preview.value = buildByoAiPackPrompt({
            tema: this.estudoBuilderMeta.byoTema,
            examType: this.estudoBuilderMeta.byoExame,
            quantidade: this.estudoBuilderMeta.byoQtd,
          });
        } catch (err) {
          preview.value = err instanceof Error ? err.message : String(err);
        }
      }
    };
    stage.querySelector("#estudo-byo-tema")?.addEventListener("input", refreshPrompt);
    stage.querySelector("#estudo-byo-exame")?.addEventListener("change", refreshPrompt);
    stage.querySelector("#estudo-byo-qtd")?.addEventListener("input", refreshPrompt);
    stage.querySelector("#estudo-byo-json")?.addEventListener("input", (ev) => {
      this.estudoBuilderMeta.byoDraftText = ev.target?.value || "";
    });
    stage.querySelector("#estudo-criar-titulo")?.addEventListener("input", (ev) => {
      this.estudoBuilderMeta.title = ev.target?.value || "";
    });
    stage.querySelector("#estudo-criar-exame")?.addEventListener("change", (ev) => {
      this.estudoBuilderMeta.examType = ev.target?.value || "enem";
    });
    stage.querySelector("#estudo-criar-licenca")?.addEventListener("change", (ev) => {
      this.estudoBuilderMeta.sourceLicense = ev.target?.value || "CC0-1.0";
    });

    stage.querySelector("#btn-estudo-copy-byo")?.addEventListener("click", async () => {
      try {
        const promptText = buildByoAiPackPrompt({
          tema: this.estudoBuilderMeta.byoTema,
          examType: this.estudoBuilderMeta.byoExame,
          quantidade: this.estudoBuilderMeta.byoQtd,
        });
        const ok = await this.copyText(promptText);
        const fb = stage.querySelector("#estudo-byo-copy-fb");
        if (fb) {
          fb.textContent = ok ? "Comando copiado ✓" : "Copie manualmente da caixa abaixo";
          fb.hidden = false;
          setTimeout(() => {
            fb.hidden = true;
          }, 2500);
        }
      } catch (err) {
        this.estudoBuilderFeedback = {
          kind: "red",
          text: err instanceof Error ? err.message : String(err),
        };
        await this.renderEstudo();
      }
    });

    const handleByoJson = async (mode) => {
      const raw = stage.querySelector("#estudo-byo-json")?.value || "";
      this.estudoBuilderMeta.byoDraftText = raw;
      try {
        const res = await parseAndValidatePastedPackJson(raw);
        if (mode === "download") {
          this.triggerFileDownload(res.gzBytes, res.filename, "application/gzip");
          this.estudoBuilderFeedback = {
            kind: "green",
            text: `Arquivo ${res.filename} exportado com sucesso.`,
          };
          await this.renderEstudo();
          return;
        }
        await this.estudoStore.savePack(res.pack, res.sha256_gzip);
        this.estudoPacks = await this.estudoStore.listPacks();
        this.estudoActivePackId = res.pack.pack_id;
        this.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
        this.estudoBuilderMeta.byoDraftText = "";
        this.estudoBuilderFeedback = null;
        const badge = document.getElementById("estudo-status-badge");
        if (badge) {
          badge.textContent = `Importado (${res.pack.questions.length} questões)`;
          badge.className = "badge badge-green";
        }
        this.setEstudoMode("simulado");
        await this.renderEstudo();
      } catch (err) {
        this.estudoBuilderFeedback = {
          kind: "red",
          text: err instanceof Error ? err.message : String(err),
        };
        await this.renderEstudo();
      }
    };
    stage.querySelector("#btn-estudo-import-json")?.addEventListener("click", () => handleByoJson("import"));
    stage.querySelector("#btn-estudo-download-json-gz")?.addEventListener("click", () => handleByoJson("download"));

    stage.querySelector("#btn-estudo-csv-template")?.addEventListener("click", () => {
      this.triggerFileDownload(CSV_TEMPLATE_SAMPLE, "modelo-questoes-estudante-br.csv", "text/csv;charset=utf-8");
    });

    stage.querySelector("#estudo-criar-csv-file")?.addEventListener("change", async (ev) => {
      const input = ev.target;
      const file = input?.files?.[0];
      if (!file) return;
      try {
        const text = await file.text();
        const parsed = parseQuestionsCsv(text, { examType: this.estudoBuilderMeta.examType });
        if (parsed.questions.length > 0) {
          this.estudoBuilderQuestions.push(...parsed.questions);
        }
        const errHint = parsed.errors.length > 0 ? ` (${parsed.errors.slice(0, 3).join("; ")})` : "";
        this.estudoBuilderFeedback = {
          kind: parsed.questions.length > 0 ? "green" : "red",
          text: `${parsed.questions.length} questão(ões) importada(s) do CSV${errHint}.`,
        };
        await this.renderEstudo();
      } catch (err) {
        this.estudoBuilderFeedback = {
          kind: "red",
          text: err instanceof Error ? err.message : String(err),
        };
        await this.renderEstudo();
      } finally {
        if (input) input.value = "";
      }
    });

    stage.querySelector("#btn-estudo-add-q")?.addEventListener("click", async () => {
      const getVal = (id) => String(stage.querySelector(id)?.value || "").trim();
      const area = getVal("#estudo-criar-area") || "Geral";
      const discipline = getVal("#estudo-criar-disciplina") || "Revisão";
      const topic = getVal("#estudo-criar-assunto") || "Questão autoral";
      const stem = getVal("#estudo-criar-enunciado");
      const alts = {};
      for (const [sel, letter] of [
        ["#estudo-criar-alt-a", "A"],
        ["#estudo-criar-alt-b", "B"],
        ["#estudo-criar-alt-c", "C"],
        ["#estudo-criar-alt-d", "D"],
        ["#estudo-criar-alt-e", "E"],
      ]) {
        const v = getVal(sel);
        if (v) alts[letter] = v;
      }
      const correct = getVal("#estudo-criar-gabarito").toUpperCase();
      const explanation = getVal("#estudo-criar-explicacao") || "Revise os conceitos desta questão.";

      const joined = [area, discipline, topic, stem, explanation, ...Object.values(alts)].join(" ");
      const pii = detectPII(joined);
      if (pii.length > 0) {
        this.estudoBuilderFeedback = {
          kind: "red",
          text: `Questão bloqueada por conter possível dado pessoal (${pii.join(", ")}).`,
        };
        await this.renderEstudo();
        return;
      }
      if (!stem || Object.keys(alts).length < 4 || !(correct in alts)) {
        this.estudoBuilderFeedback = {
          kind: "red",
          text: "Preencha enunciado, alternativas A–D e selecione um gabarito válido.",
        };
        await this.renderEstudo();
        return;
      }

      this.estudoBuilderQuestions.push({
        exam_type: this.estudoBuilderMeta.examType,
        area,
        discipline,
        topic,
        stem,
        alternatives: alts,
        correct_option: correct,
        explanation,
      });
      this.estudoBuilderFeedback = {
        kind: "green",
        text: `Questão adicionada ao rascunho (${this.estudoBuilderQuestions.length} no total).`,
      };
      await this.renderEstudo();
    });

    stage.querySelectorAll("[data-builder-rm]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const idx = Number(btn.getAttribute("data-builder-rm"));
        if (Number.isInteger(idx) && idx >= 0 && idx < this.estudoBuilderQuestions.length) {
          this.estudoBuilderQuestions.splice(idx, 1);
          this.estudoBuilderFeedback = null;
          await this.renderEstudo();
        }
      });
    });

    const finalizeDraftPack = async (mode) => {
      try {
        const pack = buildCustomEstudantePack({
          title: this.estudoBuilderMeta.title,
          examType: this.estudoBuilderMeta.examType,
          sourceLicense: this.estudoBuilderMeta.sourceLicense,
          questions: this.estudoBuilderQuestions,
        });
        const enc = await encodePackToGzipBytes(pack);
        if (mode === "download") {
          this.triggerFileDownload(enc.gzBytes, enc.filename, "application/gzip");
          this.estudoBuilderFeedback = {
            kind: "green",
            text: `Pacote ${enc.filename} baixado (${enc.size_bytes} bytes · integridade verificada).`,
          };
          await this.renderEstudo();
          return;
        }
        await this.estudoStore.savePack(pack, enc.sha256_gzip);
        this.estudoPacks = await this.estudoStore.listPacks();
        this.estudoActivePackId = pack.pack_id;
        this.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
        this.estudoBuilderFeedback = null;
        const badge = document.getElementById("estudo-status-badge");
        if (badge) {
          badge.textContent = `Criado: ${pack.pack_id} (${pack.questions.length} itens · verificado ✓)`;
          badge.className = "badge badge-green";
        }
        this.setEstudoMode("simulado");
        await this.renderEstudo();
      } catch (err) {
        this.estudoBuilderFeedback = {
          kind: "red",
          text: err instanceof Error ? err.message : String(err),
        };
        await this.renderEstudo();
      }
    };
    stage.querySelector("#btn-estudo-save-local")?.addEventListener("click", () => finalizeDraftPack("save"));
    stage.querySelector("#btn-estudo-download-gz")?.addEventListener("click", () => finalizeDraftPack("download"));
  }

  renderEstudoPacotesStage(stage) {
    const packsHtml =
      this.estudoPacks.length === 0
        ? `<div class="alert-box alert-blue">Nenhum simulado salvo ainda. Carregue o <strong>Simulado de Exemplo (12 questões)</strong> acima, importe um pacote salvo ou crie o seu em <strong>Criar Pacote</strong>.</div>`
        : this.estudoPacks
            .map(
              (p) => `
              <article class="offer-item">
                <div class="offer-top">
                  <h4 class="offer-title">${esc(p.title)}</h4>
                  <span class="badge badge-green">${esc(p.source_license)} · ${p.total_questions} questões</span>
                </div>
                <div class="offer-meta">${esc(p.copyright_notice)}</div>
                <div style="display:flex;gap:0.45rem;flex-wrap:wrap;margin-top:0.5rem">
                  <button type="button" class="btn btn-sm" data-pack-download="${esc(p.pack_id)}">Baixar <code>.json.gz</code></button>
                  <button type="button" class="btn btn-sm" data-pack-remove="${esc(p.pack_id)}">Remover</button>
                </div>
              </article>`,
            )
            .join("");

    stage.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.5rem;margin-bottom:0.75rem">
        <strong>Seus simulados salvos no aparelho</strong>
        <button type="button" id="btn-pacotes-ir-criar" class="btn btn-sm btn-primary">Criar suas próprias questões →</button>
      </div>
      <div class="offer-list">${packsHtml}</div>
      <details class="advanced-details">
        <summary>Opções avançadas: onde gerar mais pacotes (Colab, bancos abertos e CLI)</summary>
        <div class="pack-guide-grid">
          <article class="pack-guide-card">
            <strong>1. Criador no Navegador / Planilha CSV</strong>
            <p>Monte seu próprio simulado manualmente, importe planilha <code>.csv</code> ou gere questões inéditas com sua IA favorita.</p>
          </article>
          <article class="pack-guide-card">
            <strong>2. Google Colab (Sem Instalar Python)</strong>
            <p>Compile bancos abertos direto em <code>.estudante-pack.json.gz</code> no navegador.<br /><a href="https://colab.research.google.com/github/vstiago/estudante-br/blob/main/notebooks/gerar_pacote_estudante_br.ipynb" target="_blank" rel="noopener">Abrir notebook no Colab ↗</a></p>
          </article>
          <article class="pack-guide-card">
            <strong>3. Bancos Abertos (Hugging Face)</strong>
            <p>
              <a href="https://huggingface.co/datasets/maritaca-ai/enem" target="_blank" rel="noopener">maritaca-ai/enem</a> (Apache-2.0) ·
              <a href="https://huggingface.co/datasets/HenriqueGodoy/Alvorada-bench" target="_blank" rel="noopener">Alvorada-bench</a> (MIT) ·
              <a href="https://huggingface.co/datasets/Tropic-AI/BLUEX-v2" target="_blank" rel="noopener">BLUEX-v2</a> (CC-BY-4.0)
            </p>
          </article>
          <article class="pack-guide-card">
            <strong>4. Linha de Comando (CLI) &amp; Especificação</strong>
            <p>Rode <code>python -m etl.packs.compile_pack --source alvorada --fetch-hf</code> ou consulte a <a href="https://github.com/vstiago/estudante-br/blob/main/docs/PACK_SPEC.md" target="_blank" rel="noopener">Especificação LDA ↗</a>.</p>
          </article>
        </div>
        <div class="alert-box alert-blue">
          <strong>Direitos autorais (Lei nº 9.610/1998):</strong> somente pacotes locais ou com licença aberta compatível (MIT / Apache-2.0 / CC-BY-4.0 / CC0 / Domínio Público) são aceitos.
        </div>
      </details>`;

    stage.querySelector("#btn-pacotes-ir-criar")?.addEventListener("click", () => {
      this.setEstudoMode("criar");
      this.renderEstudo();
    });
    stage.querySelectorAll("[data-pack-download]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const pid = btn.getAttribute("data-pack-download");
        const entry = this.estudoPacks.find((p) => p.pack_id === pid);
        if (!entry?.pack) return;
        const enc = await encodePackToGzipBytes(entry.pack);
        this.triggerFileDownload(enc.gzBytes, enc.filename, "application/gzip");
      });
    });
    stage.querySelectorAll("[data-pack-remove]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const pid = btn.getAttribute("data-pack-remove");
        if (!pid) return;
        await deletePackFromStore(this.estudoStore, pid);
        this.estudoPacks = await this.estudoStore.listPacks();
        if (this.estudoActivePackId === pid) {
          this.estudoActivePackId = this.estudoPacks[0]?.pack_id || null;
          this.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
        }
        await this.renderEstudo();
      });
    });
  }

  getActiveSubmode(slug) {
    if (slug === "tecnico") return this.tecMode === "partiu" ? "partiu_if" : this.tecMode;
    if (slug === "eja") return this.ejaMode;
    if (slug === "frequencia") return this.freqMode === "nem" ? "novo_em" : this.freqMode;
    if (slug === "basica") return this.basicaMode;
    if (slug === "material-escolar") return this.matMode;
    if (slug === "estudo") return this.estudoMode;
    return null;
  }

  collectCurrentToolFields(slug) {
    const panel = document.getElementById(`panel-${slug}`);
    const fields = {};
    if (!panel) return { fields, enemEditions: null };
    for (const el of panel.querySelectorAll("form.calc-form input[id], form.calc-form select[id], form.calc-form textarea[id]")) {
      if (el.closest("#enem-editions-list")) continue;
      if (el.getAttribute("data-no-persist") === "true" || el.dataset?.noPersist === "true") continue;
      if (el.type === "checkbox") {
        if (el.checked) fields[el.id] = true;
      } else if (el.value !== "") {
        fields[el.id] = el.value;
      }
    }
    const enemEditions = slug === "sisu" ? this.enemEditions : null;
    return { fields, enemEditions };
  }

  buildCurrentShareUrl(slug) {
    try {
      const comp = document.getElementById("competencia-select")?.value || null;
      const submode = this.getActiveSubmode(slug);
      const { fields, enemEditions } = this.collectCurrentToolFields(slug);
      const origin =
        window.location.origin && window.location.origin !== "null"
          ? `${window.location.origin}${window.location.pathname}`
          : "https://vstiago.github.io/estudante-br/";
      return buildShareUrl({
        baseUrl: origin,
        slug,
        competencia: comp,
        submode,
        fields,
        enemEditions,
      });
    } catch {
      return "";
    }
  }

  async copyText(text) {
    const clean = String(text || "");
    if (!clean) return false;
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        await navigator.clipboard.writeText(clean);
        return true;
      }
    } catch {
      // Fallback below
    }
    try {
      const ta = document.createElement("textarea");
      ta.value = clean;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      return ok;
    } catch {
      return false;
    }
  }

  exportStudentCalendar() {
    const ics = buildEstudanteCalendarIcs({ year: 2027 });
    triggerIcsDownload("estudante-br-agenda-2027.ics", ics);
    const fb = document.getElementById("privacy-feedback");
    if (fb) {
      fb.textContent = "Calendário 2027 (.ics) gerado localmente sem PII.";
      fb.hidden = false;
      window.setTimeout(() => {
        fb.hidden = true;
      }, 3500);
    }
  }

  finalizeResult(slug) {
    if (!slug || this.viewMode !== "tool" || slug !== this.activeTab) return;
    const resultEl = document.getElementById(`${slug}-result`);
    if (!resultEl || !resultEl.innerHTML.trim()) return;

    document.querySelectorAll("[data-report-toolbar]").forEach((tb) => {
      if (tb.parentElement !== resultEl) tb.remove();
    });

    const meta = TOOL_META[slug] || { title: slug, category: "estudante-br", showIcs: false };
    mountReportToolbar(resultEl, {
      includeQrOnPrint: this.includeQrOnPrint,
      showIcs: Boolean(meta.showIcs),
      onPrint: () => {
        this.syncPrintDossier(slug);
        window.print?.();
      },
      onCopySummary: async () => {
        const panel = document.getElementById(`panel-${slug}`);
        const comp = document.getElementById("competencia-select")?.value || "";
        const paramsLines = collectPanelParameters(panel);
        const resultLines = extractResultLines(resultEl);
        const txt = buildPlainTextSummary({
          title: meta.title,
          competencia: comp,
          paramsLines,
          resultLines,
          legalNotice:
            "Simulação informativa sem dados pessoais (https://vstiago.github.io/estudante-br/). Confirme editais oficiais.",
        });
        return this.copyText(txt);
      },
      onOpenProtocol: () => this.openProtocolModal(slug),
      onOpenShare: () => this.openShareModal(slug),
      onExportIcs: () => this.exportStudentCalendar(),
      onTogglePrintQr: (checked) => {
        this.includeQrOnPrint = Boolean(checked);
        this.syncPrintDossier(slug);
      },
    });

    this.renderCompanionStrip(slug);
    this.syncPrintDossier(slug);
  }

  syncPrintDossier(slug) {
    const headerEl = document.getElementById("print-dossier-header");
    const footerEl = document.getElementById("print-dossier-footer");
    if (!headerEl || !footerEl) return;
    const panel = document.getElementById(`panel-${slug}`);
    const meta = TOOL_META[slug] || { title: slug, category: "estudante-br" };
    const comp = document.getElementById("competencia-select")?.value || "";
    const paramsLines = collectPanelParameters(panel);
    const shareUrl = this.buildCurrentShareUrl(slug);
    const nowLabel = new Date().toLocaleString("pt-BR");

    populatePrintDossier({
      headerEl,
      footerEl,
      title: meta.title,
      category: meta.category,
      competencia: comp,
      paramsLines,
      shareUrl,
      includeQr: this.includeQrOnPrint,
      generatedAtLabel: nowLabel,
    });
  }

  renderCompanionStrip(slug) {
    const slot = document.getElementById("companion-links-slot");
    if (!slot) return;
    const comp = getCompanionLinks(slug);
    const internalHtml = (comp.internal || [])
      .map(
        (item) => `
          <button type="button" class="companion-card" data-companion-slug="${esc(item.slug)}">
            <strong>${esc(item.label)} →</strong>
            <span>${esc(item.desc)}</span>
          </button>`,
      )
      .join("");
    const externalHtml = (comp.external || [])
      .map((item) => {
        const isSibling = String(item.url || "").startsWith("https://vstiago.github.io/");
        const attrs = isSibling ? "" : ' target="_blank" rel="noopener noreferrer"';
        const labelText = isSibling ? String(item.label || "").replace(/\s*↗$/, " →") : item.label;
        return `
          <a class="companion-card" href="${esc(item.url)}"${attrs}>
            <strong>${esc(labelText)}</strong>
            <span>${esc(item.desc)}</span>
          </a>`;
      })
      .join("");

    slot.innerHTML = `
      <div class="companion-head">Próximos passos recomendados &amp; Ecossistema Aberto BR</div>
      <div class="companion-grid">${internalHtml}${externalHtml}</div>
    `;
    slot.hidden = false;
    slot.querySelectorAll("[data-companion-slug]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const targetSlug = btn.getAttribute("data-companion-slug");
        if (targetSlug) this.selectTab(targetSlug, true, { scrollTop: true });
      });
    });
  }

  openShareModal(slug) {
    this.lastShareSlug = slug || this.activeTab || "sisu";
    const modal = document.getElementById("share-modal");
    const urlInput = document.getElementById("share-url-input");
    const qrContainer = document.getElementById("share-qr-container");
    const qrNote = document.getElementById("share-qr-note");
    const cardFb = document.getElementById("share-card-feedback");
    if (cardFb) {
      cardFb.hidden = true;
      cardFb.textContent = "";
      cardFb.className = "badge badge-green";
    }
    if (!modal || !urlInput || !qrContainer) return;

    const shareUrl = this.buildCurrentShareUrl(slug);
    if (!shareUrl) {
      urlInput.value = "";
      qrContainer.replaceChildren();
      if (qrNote) {
        qrNote.textContent =
          "Link bloqueado por conter dados pessoais ou configuração longa demais. Limpe nomes/CPF antes de compartilhar.";
      }
    } else {
      urlInput.value = shareUrl;
      const res = renderShareQrInto(qrContainer, shareUrl, { size: 172 });
      if (qrNote) {
        qrNote.textContent = res.ok
          ? "QR Code offline gerado no navegador usando apenas o link local sem envio a servidores."
          : res.error || "";
      }
    }

    if (typeof modal.showModal === "function" && !modal.open) {
      modal.showModal();
    } else {
      modal.setAttribute("open", "true");
    }
  }

  async exportShareCard(format = "square") {
    const slug = this.lastShareSlug || this.activeTab || "sisu";
    const resultEl = document.getElementById(`${slug}-result`);
    const meta = TOOL_META[slug] || { title: slug, category: "Simulador Cívico" };
    const comp = document.getElementById("competencia-select")?.value || "";
    const highlights = resultEl ? extractResultLines(resultEl) : [];
    const firstCite = resultEl?.querySelector(".citation-list li strong")?.textContent || "";
    const shareUrl = this.buildCurrentShareUrl(slug);
    const cardFb = document.getElementById("share-card-feedback");

    const built = buildSafeCardPayload({
      slug,
      title: meta.title,
      category: meta.category,
      competencia: comp,
      highlights,
      legalBasis: firstCite,
      shareUrl: shareUrl || `https://vstiago.github.io/estudante-br/${slug}/`,
    });

    if (!built.ok) {
      if (cardFb) {
        cardFb.textContent = built.error;
        cardFb.className = "badge badge-red";
        cardFb.hidden = false;
      }
      return;
    }

    try {
      const fileName = await downloadResultCardPng(built.payload, { format });
      if (cardFb) {
        cardFb.textContent = `PNG gerado: ${fileName} ✓`;
        cardFb.className = "badge badge-green";
        cardFb.hidden = false;
      }
    } catch (err) {
      if (cardFb) {
        cardFb.textContent = err instanceof Error ? err.message : String(err);
        cardFb.className = "badge badge-red";
        cardFb.hidden = false;
      }
    }
  }

  openProtocolModal(slug) {
    const modal = document.getElementById("protocol-modal");
    const textarea = document.getElementById("protocol-draft-text");
    if (!modal || !textarea) return;

    const panel = document.getElementById(`panel-${slug}`);
    const resultEl = document.getElementById(`${slug}-result`);
    const meta = TOOL_META[slug] || { title: slug };
    const comp = document.getElementById("competencia-select")?.value || "";
    const paramsLines = collectPanelParameters(panel);
    const resultLines = extractResultLines(resultEl);
    const legalLines = resultEl
      ? [...resultEl.querySelectorAll(".citation-list li")].map((li) => li.textContent || "").filter(Boolean)
      : [];

    textarea.value = buildProtocolDraft({
      slug,
      submode: this.getActiveSubmode(slug),
      title: meta.title,
      competencia: comp,
      paramsLines,
      resultLines,
      legalLines,
    });

    const fb = document.getElementById("protocol-feedback");
    if (fb) fb.hidden = true;

    if (typeof modal.showModal === "function" && !modal.open) {
      modal.showModal();
    } else {
      modal.setAttribute("open", "true");
    }
  }

  initWebMcp() {
    registerEstudanteWebMcp({
      get paramsData() {
        return appRef.paramsData;
      },
      get catalogData() {
        return appRef.catalogData;
      },
      get tecnicoCatalogData() {
        return appRef.tecnicoCatalog;
      },
      ensureSisuCatalog: async () => {
        if (!this.catalogData) {
          this.catalogData = await loadSisuCatalog(`${this.basePath}data/sisu-catalog.json.gz`);
        }
        return this.catalogData;
      },
      ensureTecnicoCatalog: async () => {
        if (!this.tecnicoCatalog) {
          this.tecnicoCatalog = await loadTecnicoCatalog(
            `${this.basePath}data/tecnico-catalog.json.gz`,
          );
        }
        return this.tecnicoCatalog;
      },
      ensureEscolasUf: async (uf) => {
        const ufCode = String(uf || "").toUpperCase();
        if (this.escolasShards?.[ufCode]) return this.escolasShards[ufCode];
        const manifest = this.paramsData?.escolas_manifest;
        const entry = manifest?.ufs?.[ufCode];
        if (!manifest || !entry) return null;
        const loaded = await loadEscolasUf(ufCode, manifest, {
          baseUrl: `${this.basePath}data/escolas`,
        });
        this.escolasShards[ufCode] = loaded;
        return loaded;
      },
    }).catch(() => {});
  }
}

let appRef = null;
document.addEventListener("DOMContentLoaded", () => {
  const app = new EstudanteApp();
  appRef = app;
  app.init();
});
