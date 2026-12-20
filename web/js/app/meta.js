/**
 * Metadados, presets, guias de triagem e utilitários compartilhados de UI do estudante-br.
 */

import { detectPII } from "../money.js";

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

export const TOOL_META = {
  sisu: { title: "Simulador SISU Multi-ENEM (2024–2026) & e-MEC", category: "ENEM & Vestibular", showIcs: true, keywords: ["enem", "nota corte", "emec", "universidade", "faculdade"] },
  cotas: { title: "Nova Lei de Cotas (Lei nº 14.723/2023) & Checklist", category: "ENEM & Vestibular", showIcs: true, keywords: ["ppi", "renda", "cadunico", "pcd", "escola publica"] },
  prouni: { title: "Simulador ProUni Completo (Lei nº 11.096 & 14.350)", category: "ENEM & Vestibular", showIcs: true, keywords: ["prouni", "bolsa 100", "bolsa 50", "professor", "renda", "cotas"] },
  fies: { title: "Simulador Financeiro FIES / FIES Social & ProUni 50%", category: "ENEM & Vestibular", showIcs: true, keywords: ["bolsa", "financiamento", "mensalidade", "prouni", "medicina"] },
  seriados: { title: "Vestibulares Seriados (PAS-UnB, PISM, SSA, Provão SP, PSC)", category: "ENEM & Vestibular", showIcs: false, keywords: ["pas", "unb", "pism", "ufjf", "ssa", "upe", "provao paulista", "psc", "ufam"] },
  olimpiadas: { title: "Vagas Olímpicas & Calendário Científico (OBMEP/OBI/OBF)", category: "ENEM & Vestibular", showIcs: true, keywords: ["olimpiada", "obmep", "obi", "obf", "onhb", "oba", "medalha", "vagas olimpicas"] },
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

export const TRIAGE_GUIDES = {
  vestibular: {
    summary: "Para ingresso via ENEM, vestibulares seriados, olimpíadas, ProUni ou FIES:",
    tools: [
      { slug: "cotas", label: "1. Conferir Lei de Cotas & Checklist" },
      { slug: "sisu", label: "2. Simular SISU Multi-ENEM & e-MEC" },
      { slug: "prouni", label: "3. Checar Elegibilidade ProUni" },
      { slug: "fies", label: "4. Simular FIES / ProUni 50%" },
      { slug: "seriados", label: "5. Calcular Vestibular Seriado" },
      { slug: "olimpiadas", label: "6. Ver Vagas Olímpicas" },
    ],
  },
  universidade: {
    summary: "Para permanência, vida acadêmica e direitos na graduação ou pós-graduação:",
    tools: [
      { slug: "bolsas", label: "1. Consultar PNAES & Bolsas" },
      { slug: "cr-ira", label: "2. Calcular CR/IRA & Jubilamento" },
      { slug: "extensao-acc", label: "3. Controlar Extensão (10%) & ACC" },
      { slug: "ies-privada", label: "4. Escudo IES Privada" },
      { slug: "abnt", label: "5. Formatar/Validar ABNT" },
      { slug: "pos-graduacao", label: "6. Pós-Graduação & Sucupira" },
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
      { slug: "creche-transporte", label: "2. Creche (Tema 548), PNATE & Merenda" },
      { slug: "frequencia", label: "3. Frequência 60/75/80% (Pé-de-Meia)" },
      { slug: "material-escolar", label: "4. Auditar Material & Escola Privada" },
      { slug: "escolas", label: "5. Buscar Escolas com AEE/IDEB na UF" },
    ],
  },
  trabalho: {
    summary: "Para estágio, aprendizagem e benefícios de cultura/transporte:",
    tools: [
      { slug: "estagio", label: "1. Lei do Estágio & Fraude CLT" },
      { slug: "aprendiz", label: "2. Jovem Aprendiz (FGTS 2% & BPC)" },
      { slug: "meia-entrada", label: "3. Meia-Entrada CIE, ID Jovem & Passe" },
      { slug: "acessibilidade-provas", label: "4. Acessibilidade em Provas (ENEM/Concursos)" },
    ],
  },
  estudo: {
    summary: "Para treino offline rumo ao ENEM, ENCCEJA ou Vestibulinho sem enviar dados:",
    tools: [
      { slug: "tri-cronograma", label: "1. Estimar Faixa TRI & Cronograma .ics" },
      { slug: "redacao", label: "2. Avaliar Redação ENEM (INEP + SISU)" },
      { slug: "estudo", label: "3. Fazer Simulado e Revisão Inteligente" },
      { slug: "sisu", label: "4. Projetar Nota no Simulador SISU" },
    ],
  },
};

export const PRESETS = {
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

export const SITUACAO_LABELS = {
  acima_do_corte: ["Acima do corte", "badge-green"],
  proximo_ao_corte: ["Próximo (<= 15)", "badge-amber"],
  abaixo_do_corte: ["Abaixo do corte", "badge-red"],
  sem_corte_historico: ["Sem corte", "badge-blue"],
  inelegivel_minimo: ["Abaixo mínimo", "badge-red"],
};

export const PAE_LABELS = {
  prioridade_maxima: ["Prioridade Máxima (<= 0,5 SM)", "badge-green"],
  prioridade: ["Prioridade PAE/PNAES", "badge-green"],
  sem_prioridade_renda: ["Sem prioridade por renda (> 1 SM)", "badge-amber"],
  nao_se_aplica_privada: ["IES privada (ver ProUni/IES)", "badge-blue"],
};

export const ACUMULO_LABELS = {
  permitido: ["Permitido", "badge-green"],
  permitido_com_condicao: ["Permitido com condição", "badge-amber"],
  proibido: ["Proibido", "badge-red"],
  programa_encerrado: ["Programa encerrado", "badge-blue"],
};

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

export function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

export function getBasePath() {
  return document.body?.dataset?.basePath || "./";
}

export function loadJsonStorage(key, fallback) {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

export function saveJsonStorage(key, val) {
  try {
    window.localStorage.setItem(key, JSON.stringify(val));
  } catch {
    // Ignora falha de quota/modo privado
  }
}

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

export function renderAlerts(alertas, type = "alert-amber") {
  return (alertas || [])
    .map((msg) => `<div class="alert-box ${type}">${esc(msg)}</div>`)
    .join("");
}

export function checkTextFieldPII(fields) {
  for (const [label, value] of fields) {
    if (!value) continue;
    const hits = detectPII(value);
    if (hits.length > 0) {
      return `Possível dado pessoal (${hits.join(", ")}) detectado em "${label}". Remova dados pessoais para continuar.`;
    }
  }
  return null;
}

export const SHARED_CONTROL_IDS = new Set([
  "sisu-uf",
  "meia-uf",
  "tec-etec-uf",
  "eja-cert-uf",
  "eja-rotas-uf",
  "cattec-uf",
  "esc-uf",
  "cotas-renda",
  "fies-renda",
  "bolsas-renda",
  "tec-cotas-renda",
  "tec-partiu-renda",
  "meia-renda-total",
  "cotas-pessoas",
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
  "tec-etec-publica",
  "tec-cotas-fundamental",
  "tec-partiu-publico",
  "cotas-pcd",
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

export function syncHubFilterCounts(doc = document) {
  const allCards = [...doc.querySelectorAll(".hub-card[data-tool]")];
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

