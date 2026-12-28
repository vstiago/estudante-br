/**
 * Guias de triagem e cenários prontos do Hub carregados sob demanda (lazy).
 */

import { esc } from "./meta.js";

export const TRIAGE_GUIDES = {
  vestibular: {
    summary: "Para ingresso via ENEM, vestibulares seriados, olimpíadas, ProUni ou FIES:",
    tools: [
      { slug: "cotas", label: "1. Conferir Lei de Cotas & Checklist" },
      { slug: "sisu", label: "2. Simular SISU Multi-ENEM & e-MEC" },
      { slug: "enem-proprio", label: "3. ENEM fora do SISU (USP, Unicamp, Unesp)" },
      { slug: "prouni", label: "4. Checar Elegibilidade ProUni" },
      { slug: "fies", label: "5. Simular FIES / ProUni 50%" },
      { slug: "seriados", label: "6. Calcular Vestibular Seriado" },
      { slug: "olimpiadas", label: "7. Ver Vagas Olímpicas" },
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

export function renderTriagePanel(app, key) {
  const panel = document.getElementById("hub-triage-panel");
  if (!panel) return;
  const guide = key ? TRIAGE_GUIDES[key] : null;
  if (!guide) {
    panel.hidden = true;
    panel.innerHTML = "";
    return;
  }
  const btns = guide.tools
    .map((t) => `<button type="button" class="btn btn-sm btn-primary" data-open-triage="${esc(t.slug)}">${esc(t.label)}</button>`)
    .join("");
  panel.innerHTML = `<div style="font-size:0.86rem;font-weight:600;color:var(--ink-primary)">${esc(guide.summary)}</div><div class="triage-panel-actions">${btns}</div>`;
  panel.hidden = false;
  panel.querySelectorAll("[data-open-triage]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const slug = btn.getAttribute("data-open-triage");
      if (slug) void app.selectTab(slug, true, { scrollTop: true });
    });
  });
}

export async function applyPreset(app, presetId) {
  const preset = PRESETS[presetId];
  if (!preset || !app.paramsData) return;
  if (preset.submode) app._applySharedSubmode(preset.slug, preset.submode);
  if (Array.isArray(preset.enemEditions)) {
    app.enemEditions = preset.enemEditions.map((ed) => ({ ...ed }));
    app._enemRendered = false;
  }
  await app._hydrateFields(preset.fields);
  await app.saveState();
  await app.selectTab(preset.slug, true, {
    autoLoadEstudoDemo: presetId === "estudo-demo-sm2",
    scrollTop: true,
  });
}
