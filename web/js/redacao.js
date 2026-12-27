// @ts-check
/**
 * Autoavaliação determinística Zero-AI e Zero-PII da Redação do ENEM (Grade INEP).
 * Paridade 100% com src/estudante_br/estudo/redacao.py.
 */

import { detectPII, parseBigScaled } from "./money.js";

export const REDACAO_COMPETENCIAS_ORDEM = Object.freeze(["C1", "C2", "C3", "C4", "C5"]);
export const FAIXAS_REDACAO_ORDEM = Object.freeze(["<500", "500-600", "600-700", "700-800", "800+"]);

export const AVISO_LEGAL_REDACAO =
  "Autoavaliação baseada na Grade Específica da Redação do ENEM (INEP) e nas regras do SISU " +
  "(Edital MEC/SESu nº 98/2026). A verificação de estrutura opcional analisa o rascunho " +
  "apenas na tela do seu aparelho (sem salvar nem enviar seu texto) e não substitui " +
  "correção humana oficial nem avalia argumentação ou pertinência ao tema.";

export const AVISO_LIMITE_LINTER =
  "O que esta conferência mede: apenas linhas estimadas, parágrafos, conectivos de abertura, " +
  "expressões informais e palavras repetidas de perto. Ela não avalia argumentação, " +
  "repertório sociocultural, fuga ao tema nem desvios sutis de gramática.";

const OPERADORES_C4 = [
  "alem disso",
  "ademais",
  "outrossim",
  "sob essa otica",
  "sob esse vies",
  "nesse sentido",
  "nessa perspectiva",
  "diante disso",
  "dessa forma",
  "desse modo",
  "dessa maneira",
  "portanto",
  "logo",
  "assim",
  "em primeiro lugar",
  "em segundo plano",
  "por outro lado",
  "contudo",
  "entretanto",
  "todavia",
  "consequentemente",
  "em suma",
  "por fim",
];

const MARCAS_INFORMAIS = [
  "eu acho",
  "na minha opiniao",
  "eu acredito",
  "eu penso",
  "a gente",
  "tipo assim",
  "vc",
  "pq",
];

const STOPWORDS_REPETICAO = new Set([
  "sobre",
  "entre",
  "porque",
  "ainda",
  "muito",
  "todos",
  "todas",
  "forma",
  "assim",
  "desse",
  "dessa",
  "nesse",
  "nessa",
  "outro",
  "outra",
  "antes",
  "depois",
  "acima",
  "mesmo",
  "mesma",
  "sendo",
  "foram",
  "tenha",
  "podem",
  "fazem",
  "estas",
  "estes",
  "esses",
  "essas",
  "porem",
  "quando",
  "onde",
  "como",
  "pela",
  "pelas",
  "pelos",
]);

/**
 * @param {unknown} s
 * @returns {string}
 */
function escapeRegex(s) {
  return String(s).replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/**
 * @param {unknown} texto
 * @returns {string}
 */
function foldLower(texto) {
  return String(texto || "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

/**
 * @param {string} folded
 * @param {string} phrase
 * @returns {boolean}
 */
function matchPhrase(folded, phrase) {
  const rx = new RegExp(`(?:^|[^a-z0-9])${escapeRegex(phrase)}(?=$|[^a-z0-9])`);
  return rx.test(folded);
}

/**
 * @param {bigint} numScaled
 * @param {bigint} denScaled
 * @returns {number}
 */
function roundBigIntDivTo2(numScaled, denScaled) {
  if (denScaled <= 0n) return 0;
  const scaled = numScaled * 100n;
  let q = scaled / denScaled;
  const rem = scaled % denScaled;
  if (rem * 2n >= denScaled) q += 1n;
  return Number(q) / 100;
}

/**
 * @param {unknown} val
 * @param {string} label
 * @returns {number}
 */
function validateCompetenciaNivel(val, label) {
  const n = Number(val ?? 160);
  if (![0, 40, 80, 120, 160, 200].includes(n)) {
    throw new Error(`${label} deve estar entre os níveis INEP: 0, 40, 80, 120, 160 ou 200.`);
  }
  return n;
}

/**
 * @param {number} pontuacao
 * @returns {string}
 */
function nivelDesc(pontuacao) {
  /** @type {Record<number, string>} */
  const labels = {
    0: "Nível 0 (Desconhecimento / Ausência)",
    40: "Nível 1 (Precário)",
    80: "Nível 2 (Insuficiente)",
    120: "Nível 3 (Mediano)",
    160: "Nível 4 (Bom)",
    200: "Nível 5 (Excelente / Domínio pleno)",
  };
  return labels[pontuacao] || `Nível ${pontuacao}`;
}

/**
 * @param {unknown} texto
 */
export function auditarEstruturaRedacaoEmRam(texto) {
  const stripped = String(texto || "").trim();
  const totalCaracteres = stripped.length;
  const paragrafos = stripped
    ? stripped
        .split(/(?:\r?\n)+/)
        .map((p) => p.trim())
        .filter(Boolean)
    : [];
  const totalParagrafos = paragrafos.length;
  const linhasEstimadas = paragrafos.reduce(
    (acc, p) => acc + Math.max(1, Math.floor((p.length + 57) / 58)),
    0,
  );

  const foldedFull = foldLower(stripped);
  const tokens = foldedFull.match(/[a-z0-9]+(?:-[a-z0-9]+)*/g) || [];
  const totalPalavras = tokens.length;

  const alertaLinhasMinimo = linhasEstimadas <= 7;
  const alertaLinhasMaximo = linhasEstimadas > 30;
  const alertaMonobloco = totalParagrafos === 1 && linhasEstimadas >= 8;

  let paragrafosComOperadorC4 = 0;
  /** @type {string[]} */
  const operadoresEncontrados = [];
  for (let i = 1; i < paragrafos.length; i++) {
    const head = foldLower(paragrafos[i]).slice(0, 45);
    const matched = OPERADORES_C4.filter((op) => matchPhrase(head, op));
    if (matched.length > 0) {
      paragrafosComOperadorC4 += 1;
      for (const op of matched) {
        if (!operadoresEncontrados.includes(op)) operadoresEncontrados.push(op);
      }
    }
  }

  const marcasInformais = MARCAS_INFORMAIS.filter((m) => matchPhrase(foldedFull, m));

  /** @type {Map<string, number>} */
  const lastPos = new Map();
  /** @type {string[]} */
  const repeticoes = [];
  for (let idx = 0; idx < tokens.length; idx++) {
    const tok = tokens[idx];
    if (tok.length < 5 || STOPWORDS_REPETICAO.has(tok)) continue;
    const prev = lastPos.get(tok);
    if (prev !== undefined && idx - prev <= 15 && !repeticoes.includes(tok)) {
      repeticoes.push(tok);
    }
    lastPos.set(tok, idx);
  }
  const topRepeticoes = repeticoes.slice(0, 8);

  /** @type {string[]} */
  const alertasEstruturais = [];
  if (alertaLinhasMinimo) {
    alertasEstruturais.push(
      `Extensão estimada de ${linhasEstimadas} linhas (<= 7): risco crítico de Nota Zero ` +
        "por insuficiência de linhas na folha oficial.",
    );
  }
  if (alertaLinhasMaximo) {
    alertasEstruturais.push(
      `Extensão estimada de ${linhasEstimadas} linhas (> 30): risco de ultrapassar o ` +
        "limite físico de 30 linhas da folha do ENEM.",
    );
  }
  if (alertaMonobloco) {
    alertasEstruturais.push(
      "Texto estruturado em bloco único (monobloco). Estruture ao menos 4 parágrafos " +
        "(introdução, 2 desenvolvimentos e conclusão com C5).",
    );
  } else if (totalParagrafos >= 2 && totalParagrafos < 4) {
    alertasEstruturais.push(
      `Foram detectados apenas ${totalParagrafos} parágrafos. O padrão de projeto sólido ` +
        "em C3 costuma usar 4 parágrafos bem delimitados.",
    );
  }
  if (totalParagrafos >= 3 && paragrafosComOperadorC4 < 2) {
    alertasEstruturais.push(
      "Baixa presença de operadores argumentativos explícitos no início dos parágrafos " +
        "2..N. Para C4 = 200, garanta conectivos interparágrafos claros (ex.: Ademais, Portanto).",
    );
  }
  if (marcasInformais.length > 0) {
    alertasEstruturais.push(
      `Possíveis marcas de 1ª pessoa ou coloquialidade detectadas em C1: ${marcasInformais.join(", ")}.`,
    );
  }
  if (topRepeticoes.length > 0) {
    alertasEstruturais.push(
      `Vocábulos repetidos em janela curta (<= 15 palavras), avalie pronomes/sinônimos para fortalecer C4: ${topRepeticoes.join(", ")}.`,
    );
  }

  return {
    total_caracteres: totalCaracteres,
    total_palavras: totalPalavras,
    total_paragrafos: totalParagrafos,
    linhas_estimadas: linhasEstimadas,
    alerta_linhas_minimo: alertaLinhasMinimo,
    alerta_linhas_maximo: alertaLinhasMaximo,
    alerta_monobloco: alertaMonobloco,
    paragrafos_com_operador_c4: paragrafosComOperadorC4,
    operadores_c4_encontrados: operadoresEncontrados,
    marcas_informais_encontradas: marcasInformais,
    repeticoes_proximas: topRepeticoes,
    alertas_estruturais: alertasEstruturais,
    aviso_limite_linter: AVISO_LIMITE_LINTER,
  };
}

/**
 * @typedef {object} RedacaoRubricaDiagSummary
 * @property {boolean} nota_zero_ativada
 * @property {readonly string[]} motivos_nota_zero
 * @property {number} nota_total
 * @property {number} nota_redacao_meta
 * @property {ReadonlyArray<{ codigo: string, pontuacao: number }>} competencias
 * @property {number} c5_elementos_presentes
 * @property {readonly string[]} c5_elementos_faltantes
 * @property {number} peso_redacao_percentual
 * @property {number} impacto_por_elemento_c5_pontos
 */

/**
 * @param {RedacaoRubricaDiagSummary} diag
 * @returns {string}
 */
export function gerarRubricaByoAi(diag) {
  const zeroTxt = diag.nota_zero_ativada
    ? `SIM (${diag.motivos_nota_zero.join("; ")})`
    : "NÃO";
  const compVals = diag.competencias.map((c) => `${c.codigo}=${c.pontuacao}`).join(" | ");
  const faltTxt =
    diag.c5_elementos_faltantes.length > 0
      ? diag.c5_elementos_faltantes.join(", ")
      : "nenhum";
  return [
    "=== Rubrica Oficial INEP — Autoavaliação Sem Dados Pessoais (estudante-br) ===",
    `Situação Nota Zero: ${zeroTxt}`,
    `Pontuação Atual Simulada: ${diag.nota_total}/1000 (Meta: ${diag.nota_redacao_meta}/1000)`,
    compVals,
    `C5 (5 elementos INEP): ${diag.c5_elementos_presentes}/5 | Faltantes: ${faltTxt}`,
    `Peso da Redação no SISU alvo: ${diag.peso_redacao_percentual.toFixed(2)}% (+${diag.impacto_por_elemento_c5_pontos.toFixed(2)} pts SISU por +40 pts)`,
    "",
    "Instrução neutra para revisão externa (em IA de sua preferência, sem enviar dados pessoais):",
    "Avalie exclusivamente C1, C2, C3, C4 e C5 (0/40/80/120/160/200 por competência) " +
      "conforme a Grade Específica do INEP, listando desvios concretos e sugestões por " +
      "competência sem pedir nome, escola ou identificação.",
  ].join("\n");
}

/**
 * @param {Record<string, any>} [rawInput]
 */
export function avaliarRubricaRedacaoEnem(rawInput = {}) {
  const inp = rawInput || {};
  const textoRascunho =
    inp.texto_rascunho !== undefined && inp.texto_rascunho !== null
      ? String(inp.texto_rascunho).trim()
      : null;

  if (textoRascunho) {
    if (textoRascunho.length > 12000) {
      throw new Error("Rascunho excede o limite máximo de 12.000 caracteres.");
    }
    const piiHits = detectPII(textoRascunho);
    if (piiHits.length > 0) {
      throw new Error(
        `Possível dado pessoal (${piiHits.join(", ")}) detectado no rascunho. ` +
          "Remova CPF, NIS, e-mail, telefone ou inscrição antes de executar o linter.",
      );
    }
  }

  const folhaEmBranco = Boolean(inp.folha_em_branco);
  const linhasEscritas = Math.max(0, Math.min(60, Math.round(Number(inp.linhas_escritas ?? 28))));
  const fugaTema = Boolean(inp.fuga_total_tema);
  const tipoNaoDissertativo = Boolean(inp.tipo_nao_dissertativo);
  const copiaMotivadores = Boolean(inp.copia_integral_motivadores);
  const identificacao = Boolean(inp.identificacao_ou_sinal_proibido);
  const desrespeito = Boolean(inp.desrespeito_ou_improperios_folha);

  const c1 = validateCompetenciaNivel(inp.c1_norma_culta, "c1_norma_culta");
  const c2 = validateCompetenciaNivel(inp.c2_compreensao_repertorio, "c2_compreensao_repertorio");
  const c3 = validateCompetenciaNivel(inp.c3_projeto_argumentacao, "c3_projeto_argumentacao");
  const c4 = validateCompetenciaNivel(inp.c4_coesao_operadores, "c4_coesao_operadores");

  const c5Agente = inp.c5_agente !== undefined ? Boolean(inp.c5_agente) : true;
  const c5Acao = inp.c5_acao !== undefined ? Boolean(inp.c5_acao) : true;
  const c5Meio = inp.c5_meio_modo !== undefined ? Boolean(inp.c5_meio_modo) : true;
  const c5Efeito = inp.c5_efeito_finalidade !== undefined ? Boolean(inp.c5_efeito_finalidade) : true;
  const c5Det = Boolean(inp.c5_detalhamento);

  const wL = parseBigScaled(inp.peso_linguagens ?? "1", 8);
  const wH = parseBigScaled(inp.peso_humanas ?? "1", 8);
  const wN = parseBigScaled(inp.peso_natureza ?? "1", 8);
  const wM = parseBigScaled(inp.peso_matematica ?? "1", 8);
  const wR = parseBigScaled(inp.peso_redacao ?? "2", 8);
  if (wL <= 0n || wH <= 0n || wN <= 0n || wM <= 0n || wR <= 0n) {
    throw new Error("Todos os pesos do SISU devem ser positivos (> 0).");
  }
  const somaPesos = wL + wH + wN + wM + wR;
  const notaMeta = Math.max(0, Math.min(1000, Math.round(Number(inp.nota_redacao_meta ?? 920))));

  /** @type {string[]} */
  const motivosZero = [];
  if (folhaEmBranco) motivosZero.push("Folha de redação entregue totalmente em branco.");
  if (linhasEscritas <= 7 && !folhaEmBranco) {
    motivosZero.push(
      `Texto insuficiente (${linhasEscritas} linhas; mínimo INEP > 7 linhas).`,
    );
  }
  if (fugaTema) motivosZero.push("Fuga total ao tema proposto na prova.");
  if (tipoNaoDissertativo) {
    motivosZero.push("Não atendimento ao tipo textual dissertativo-argumentativo.");
  }
  if (copiaMotivadores) {
    motivosZero.push("Cópia dos textos motivadores deixando menos de 8 linhas autorais originais.");
  }
  if (identificacao) {
    motivosZero.push("Assinatura, nome, rubrica ou marca de identificação na folha.");
  }
  if (desrespeito) {
    motivosZero.push("Desenhos, impropérios, recados à banca ou trecho desconectado proposital.");
  }

  const notaZero = motivosZero.length > 0;
  /** @type {Array<[string, boolean]>} */
  const c5Flags = [
    ["Agente", c5Agente],
    ["Ação", c5Acao],
    ["Meio/Modo", c5Meio],
    ["Efeito/Finalidade", c5Efeito],
    ["Detalhamento", c5Det],
  ];
  const c5Presentes = c5Flags.filter(([, ok]) => ok).length;
  const c5Faltantes = c5Flags.filter(([, ok]) => !ok).map(([n]) => n);
  const c5Pontos = c5Presentes * 40;

  const cVals = notaZero ? [0, 0, 0, 0, 0] : [c1, c2, c3, c4, c5Pontos];
  const notaTotal = notaZero ? 0 : cVals.reduce((acc, v) => acc + v, 0);

  const c5Diag =
    `${c5Presentes}/5 elementos presentes. ` +
    (c5Faltantes.length === 0
      ? "Proposta completa com respeito aos direitos humanos."
      : `Falta incluir: ${c5Faltantes.join(", ")}.`);

  /** @type {Array<[string, string, string]>} */
  const compSpecs = [
    [
      "C1",
      "Domínio da modalidade escrita formal da língua portuguesa",
      "Meta 200: até 2 desvios gramaticais leves e estrutura sintática excelente.",
    ],
    [
      "C2",
      "Compreensão do tema e uso de repertório sociocultural",
      "Meta 200: tese clara e repertório legitimado, pertinente e produtivo.",
    ],
    [
      "C3",
      "Projeto de texto e argumentação em defesa do ponto de vista",
      "Meta 200: projeto estratégico sem lacunas entre fatos, opiniões e argumentos.",
    ],
    [
      "C4",
      "Coesão textual e articulação com operadores argumentativos",
      "Meta 200: conectivos expressivos entre parágrafos (ao menos 2) e intraparágrafos.",
    ],
    ["C5", "Proposta de intervenção respeitando os direitos humanos", c5Diag],
  ];

  const competencias = compSpecs.map(([cod, nome, diag], idx) => ({
    codigo: cod,
    nome_competencia: nome,
    pontuacao: cVals[idx],
    nivel_label: nivelDesc(cVals[idx]),
    diagnostico: diag,
  }));

  const pesoPct = roundBigIntDivTo2(wR * 100n, somaPesos);
  const diffMeta = BigInt(Math.max(0, notaMeta - notaTotal));
  const impactoMeta = roundBigIntDivTo2(diffMeta * wR, somaPesos);
  const impactoPasso40 = roundBigIntDivTo2(40n * wR, somaPesos);

  const linter = textoRascunho ? auditarEstruturaRedacaoEmRam(textoRascunho) : null;

  /** @type {string[]} */
  const prioridades = [];
  if (notaZero) {
    prioridades.push(
      "Prioridade máxima: eliminar todas as causas eliminatórias de Nota Zero; no SISU, " +
        "redação zerada desclassifica a edição do ENEM (Edital MEC nº 98/2026).",
    );
  } else {
    if (c5Faltantes.length > 0) {
      const c5GainSisu = roundBigIntDivTo2(BigInt(c5Faltantes.length * 40) * wR, somaPesos);
      prioridades.push(
        `Ganho rápido em C5 (+${c5Faltantes.length * 40} pts na redação / +${c5GainSisu.toFixed(2)} pts no SISU): completar ${c5Faltantes.join(", ")}.`,
      );
    }
    const sortedC = [...competencias.slice(0, 4)].sort((a, b) => a.pontuacao - b.pontuacao);
    for (const c of sortedC) {
      if (c.pontuacao < 200) {
        prioridades.push(
          `${c.codigo} (${c.pontuacao}/200): elevar para ${c.pontuacao + 40} soma +40 na redação (+${impactoPasso40.toFixed(2)} pts na média SISU).`,
        );
      }
    }
    if (notaTotal === 1000) {
      prioridades.push(
        "Nota máxima simulada (1.000/1.000). Mantenha revisão de C1 e C5 sob cronômetro.",
      );
    }
  }

  /** @type {string[]} */
  const alertas = [];
  if (notaZero) {
    alertas.push(
      "Nota Zero ativada: pelo Edital MEC/SESu nº 98/2026, a edição com redação zerada " +
        "não participa do cálculo multi-ENEM do SISU.",
    );
  }
  if (linter) {
    alertas.push(...linter.alertas_estruturais);
  }

  const rubricaByoAiTexto = gerarRubricaByoAi({
    nota_zero_ativada: notaZero,
    motivos_nota_zero: motivosZero,
    nota_total: notaTotal,
    nota_redacao_meta: notaMeta,
    competencias,
    c5_elementos_presentes: c5Presentes,
    c5_elementos_faltantes: c5Faltantes,
    peso_redacao_percentual: pesoPct,
    impacto_por_elemento_c5_pontos: impactoPasso40,
  });

  return {
    nota_zero_ativada: notaZero,
    motivos_nota_zero: motivosZero,
    nota_total: notaTotal,
    c5_elementos_presentes: c5Presentes,
    c5_elementos_faltantes: c5Faltantes,
    c5_pontuacao: cVals[4],
    competencias,
    peso_redacao_percentual: pesoPct,
    impacto_sisu_meta_pontos: impactoMeta,
    impacto_por_elemento_c5_pontos: impactoPasso40,
    impacto_por_nivel_competencia_pontos: impactoPasso40,
    linter_estrutural: linter,
    prioridades_estudo: prioridades,
    rubrica_byo_ai_texto: rubricaByoAiTexto,
    alertas,
    citacoes_legais: [
      {
        norma: "INEP — Cartilha do Participante & Grade Específica da Redação do ENEM",
        dispositivo: "Competências 1 a 5 (0-1000) e Causas de Anulação / Nota Zero",
        url_oficial: "https://www.gov.br/inep/pt-br/areas-de-atuacao/avaliacao-e-exames-educacionais/enem",
        resumo:
          "Define 5 competências avaliadas de 0 a 200 pontos (C5 por 5 elementos obrigatórios) e anulação por <= 7 linhas, fuga ao tema, cópia ou identificação.",
      },
      {
        norma: "Edital MEC/SESu nº 98/2026 (SISU Multi-ENEM)",
        dispositivo: "Desconsideração automática de redação zero e ponderação por curso",
        url_oficial: "https://acessounico.mec.gov.br/sisu",
        resumo:
          "Exige nota superior a zero na redação para aproveitar qualquer edição do ENEM (2024, 2025 ou 2026) no cálculo da média ponderada.",
      },
    ],
    passos: [
      {
        ordem: 1,
        canal: "Revisão manual por competência (sem IA)",
        acao:
          "Valide primeiro que não há gatilhos de Nota Zero (> 7 linhas, foco no tema e sem identificação) e marque todos os 5 elementos da Proposta de Intervenção (C5).",
        documentos_sugeridos: ["Folha rascunho 30 linhas", "Checklist 5 elementos C5"],
      },
      {
        ordem: 2,
        canal: "estudante-br (/sisu/)",
        acao: `Compare o ganho estimado de +${impactoMeta.toFixed(2)} pontos na média ponderada com os pesos e cortes históricos do curso desejado no Simulador SISU.`,
        url_oficial: "https://vstiago.github.io/estudante-br/sisu/",
      },
    ],
    aviso_legal: AVISO_LEGAL_REDACAO,
  };
}

/**
 * @param {unknown} value
 * @param {string} label
 * @returns {number}
 */
function requireStrictNonNegInt(value, label) {
  if (typeof value !== "number" || !Number.isInteger(value) || value < 0) {
    throw new Error(
      `${label} deve ser inteiro não negativo estrito (recebeu ${String(value)}).`,
    );
  }
  return value === 0 ? 0 : value;
}

/**
 * @param {unknown} value
 * @param {string} label
 * @returns {number}
 */
function requireFiniteNumber(value, label) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new Error(
      `${label} deve ser número finito estrito (recebeu ${String(value)}).`,
    );
  }
  return value === 0 ? 0 : value;
}

/**
 * @param {unknown} value
 * @returns {{ num: bigint, scale: number }}
 */
function parseDecimalToExactParts(value) {
  const numVal = requireFiniteNumber(value, "Valor decimal");
  const raw = String(numVal).trim();
  const neg = raw.startsWith("-");
  const clean = neg || raw.startsWith("+") ? raw.slice(1) : raw;
  const match = /^(\d+)(?:\.(\d+))?(?:[eE]([+-]?\d+))?$/.exec(clean);
  if (!match) {
    throw new Error(`Valor decimal inválido: '${raw}'.`);
  }
  const intPart = match[1];
  const fracPart = match[2] || "";
  const exp = match[3] ? Number.parseInt(match[3], 10) : 0;
  let digits = intPart + fracPart;
  let scale = fracPart.length - exp;
  if (scale < 0) {
    digits += "0".repeat(-scale);
    scale = 0;
  }
  let big = BigInt(digits || "0");
  if (neg && big !== 0n) big = -big;
  return { num: big, scale };
}

/**
 * @param {bigint} num
 * @param {bigint} den
 * @param {number} decimals
 * @returns {number}
 */
function roundBigIntDivToDecimals(num, den, decimals) {
  if (den <= 0n) return 0;
  const factor = 10n ** BigInt(decimals);
  const neg = (num < 0n) !== (den < 0n);
  const absNum = (num < 0n ? -num : num) * factor;
  const absDen = den < 0n ? -den : den;
  let q = absNum / absDen;
  const rem = absNum % absDen;
  if (rem * 2n >= absDen) q += 1n;
  const signed = neg ? -q : q;
  if (signed === 0n) return 0;
  return Number(signed) / Number(factor);
}

/**
 * @param {unknown} nota
 * @param {unknown} mediaRef
 * @returns {number}
 */
function roundGap2Decimals(nota, mediaRef) {
  const a = parseDecimalToExactParts(nota);
  const b = parseDecimalToExactParts(mediaRef);
  const maxScale = Math.max(a.scale, b.scale);
  const scaledA = a.num * 10n ** BigInt(maxScale - a.scale);
  const scaledB = b.num * 10n ** BigInt(maxScale - b.scale);
  return roundBigIntDivToDecimals(scaledA - scaledB, 10n ** BigInt(maxScale), 2);
}

/**
 * @param {unknown} valor
 * @param {string} codigo
 * @returns {number}
 */
function normalizarNotaCompetencia(valor, codigo) {
  if (typeof valor !== "number" || !Number.isInteger(valor)) {
    throw new Error(
      `Nota inválida para ${codigo}: esperado inteiro múltiplo de 40 em [0, 200], recebeu ${String(valor)}.`,
    );
  }
  const normalized = valor === 0 ? 0 : valor;
  if (normalized < 0 || normalized > 200 || normalized % 40 !== 0) {
    throw new Error(
      `Nota fora do domínio INEP para ${codigo}: ${normalized}. Valores permitidos: 0, 40, 80, 120, 160 ou 200.`,
    );
  }
  return normalized;
}

/**
 * @param {unknown} value
 * @returns {value is Record<string, unknown>}
 */
function isPlainObject(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  if (
    value instanceof Map ||
    value instanceof Set ||
    value instanceof Date ||
    value instanceof RegExp ||
    value instanceof Uint8Array ||
    value instanceof ArrayBuffer
  ) {
    return false;
  }
  const proto = Object.getPrototypeOf(value);
  return proto === Object.prototype || proto === null;
}

/**
 * @param {unknown} competencias
 * @returns {Record<string, number>}
 */
function normalizarCompetenciasInput(competencias) {
  if (Array.isArray(competencias)) {
    if (competencias.length !== 5) {
      throw new Error(
        `competencias em sequência deve ter exatamente 5 notas (C1-C5), recebeu ${competencias.length}.`,
      );
    }
    /** @type {Record<string, number>} */
    const normalized = {};
    for (let i = 0; i < 5; i += 1) {
      const cod = REDACAO_COMPETENCIAS_ORDEM[i];
      normalized[cod] = normalizarNotaCompetencia(competencias[i], cod);
    }
    return normalized;
  }

  if (!isPlainObject(competencias)) {
    throw new Error(
      "competencias deve ser objeto {'C1'..'C5': int} ou array de 5 inteiros.",
    );
  }

  /** @type {Record<string, number>} */
  const normalized = {};
  for (const [rawKey, rawVal] of Object.entries(competencias)) {
    const key = String(rawKey).trim().toUpperCase();
    if (!/** @type {readonly string[]} */ (REDACAO_COMPETENCIAS_ORDEM).includes(key)) {
      throw new Error(
        `Chave de competência desconhecida: '${rawKey}'. Esperado: ${REDACAO_COMPETENCIAS_ORDEM.join(", ")}.`,
      );
    }
    if (Object.prototype.hasOwnProperty.call(normalized, key)) {
      throw new Error(`Chave de competência duplicada após normalização: '${key}'.`);
    }
    normalized[key] = normalizarNotaCompetencia(rawVal, key);
  }

  const missing = REDACAO_COMPETENCIAS_ORDEM.filter(
    (cod) => !Object.prototype.hasOwnProperty.call(normalized, cod),
  );
  if (missing.length > 0) {
    throw new Error(`Competências ausentes: ${missing.join(", ")}.`);
  }
  return normalized;
}

/**
 * @param {number} notaTotal
 * @returns {"<500" | "500-600" | "600-700" | "700-800" | "800+"}
 */
function classificarFaixaRedacao(notaTotal) {
  if (notaTotal < 500) return "<500";
  if (notaTotal < 600) return "500-600";
  if (notaTotal < 700) return "600-700";
  if (notaTotal < 800) return "700-800";
  return "800+";
}

/**
 * @param {Record<string, any>} row
 * @param {string} codigo
 * @returns {number}
 */
function mediaCompetenciaFaixa(row, codigo) {
  if (codigo === "C1") return requireFiniteNumber(row.media_c1, "media_c1");
  if (codigo === "C2") return requireFiniteNumber(row.media_c2, "media_c2");
  if (codigo === "C3") return requireFiniteNumber(row.media_c3, "media_c3");
  if (codigo === "C4") return requireFiniteNumber(row.media_c4, "media_c4");
  return requireFiniteNumber(row.media_c5, "media_c5");
}

/**
 * @param {unknown} stats
 * @returns {Record<string, any>}
 */
function requireRedacaoStats(stats) {
  if (!stats || typeof stats !== "object") {
    throw new Error("Estatísticas agregadas de Redação 2025 ausentes ou inválidas.");
  }
  const data = /** @type {Record<string, any>} */ (stats);
  if (
    !data.meta ||
    typeof data.meta !== "object" ||
    !data.avaliadores ||
    typeof data.avaliadores !== "object" ||
    !data.status ||
    typeof data.status !== "object" ||
    !data.competencias ||
    typeof data.competencias !== "object" ||
    !Array.isArray(data.gargalos_por_faixa)
  ) {
    throw new Error("Estatísticas agregadas de Redação 2025 ausentes ou inválidas.");
  }
  return data;
}

/**
 * Compara notas C1-C5 simuladas frente à média empírica da faixa de referência (ENEM 2025).
 * Espelho exato de comparar_gargalos_redacao() em src/estudante_br/estudo/redacao.py.
 * @param {unknown} competencias
 * @param {unknown} stats
 */
export function compararGargalosRedacao(competencias, stats) {
  const data = requireRedacaoStats(stats);
  const anoReferencia = requireStrictNonNegInt(data.meta.ano_referencia, "meta.ano_referencia");
  const scores = normalizarCompetenciasInput(competencias);
  /** @type {Map<string, Record<string, any>>} */
  const faixasMap = new Map();
  for (const item of data.gargalos_por_faixa) {
    if (item && typeof item === "object" && typeof item.faixa === "string") {
      faixasMap.set(item.faixa, item);
    }
  }

  const notaTotal = REDACAO_COMPETENCIAS_ORDEM.reduce((acc, cod) => acc + scores[cod], 0);
  const faixaAtual = classificarFaixaRedacao(notaTotal);
  const idxAtual = FAIXAS_REDACAO_ORDEM.indexOf(faixaAtual);
  const proximaFaixa =
    idxAtual + 1 < FAIXAS_REDACAO_ORDEM.length ? FAIXAS_REDACAO_ORDEM[idxAtual + 1] : faixaAtual;
  const tetoAtingido = notaTotal === 1000;

  const rowAtual = faixasMap.get(faixaAtual);
  const rowRef = faixasMap.get(proximaFaixa);
  if (!rowAtual) {
    throw new Error(`Faixa atual '${faixaAtual}' ausente em gargalos_por_faixa.`);
  }
  if (!rowRef) {
    throw new Error(`Próxima faixa '${proximaFaixa}' ausente em gargalos_por_faixa.`);
  }

  const gaps = REDACAO_COMPETENCIAS_ORDEM.map((cod) => {
    const nota = scores[cod];
    const mediaRef = mediaCompetenciaFaixa(rowRef, cod);
    const gapVal = roundGap2Decimals(nota, mediaRef);
    const compStats = data.competencias[cod];
    if (!compStats || typeof compStats !== "object") {
      throw new Error(`Competência '${cod}' ausente ou inválida em estatísticas.`);
    }
    return {
      codigo: cod,
      nota_simulada: nota,
      media_referencia: mediaRef,
      gap_vs_referencia: gapVal,
      media_nacional: requireFiniteNumber(compStats.media, `competencias.${cod}.media`),
      div_av1_av2_pct: requireFiniteNumber(
        compStats.div_av1_av2_pct,
        `competencias.${cod}.div_av1_av2_pct`,
      ),
      pct_200_nacional: requireFiniteNumber(compStats.pct_200, `competencias.${cod}.pct_200`),
      pct_0_nacional: requireFiniteNumber(compStats.pct_0, `competencias.${cod}.pct_0`),
    };
  });

  const orderIndex = Object.fromEntries(REDACAO_COMPETENCIAS_ORDEM.map((cod, idx) => [cod, idx]));
  const ranking = [...gaps].sort((a, b) => {
    if (a.gap_vs_referencia !== b.gap_vs_referencia) {
      return a.gap_vs_referencia - b.gap_vs_referencia;
    }
    if (a.nota_simulada !== b.nota_simulada) {
      return a.nota_simulada - b.nota_simulada;
    }
    return orderIndex[a.codigo] - orderIndex[b.codigo];
  });

  return {
    ano_referencia: anoReferencia,
    nota_total: notaTotal,
    faixa_atual: faixaAtual,
    proxima_faixa: proximaFaixa,
    teto_atingido: tetoAtingido,
    gargalo_principal: tetoAtingido ? null : ranking[0],
    gargalo_empirico_faixa_atual: rowAtual.gargalo,
    competencias: gaps,
    ranking_gargalos: ranking,
  };
}

/**
 * Retorna causas reais de Nota Zero (ENEM 2025) ordenadas por pct decrescente.
 * Preserva pct sobre meta.total_registros e calcula pct_sobre_avaliadas sobre avaliadores.avaliadas_n.
 * Espelho exato de obter_estatisticas_nota_zero() em src/estudante_br/estudo/redacao.py.
 * @param {unknown} stats
 * @param {{ incluir_sem_problemas?: boolean, incluir_ausente?: boolean }} [opts]
 */
export function obterEstatisticasNotaZero(stats, opts = {}) {
  const data = requireRedacaoStats(stats);
  const incluirSemProblemas = Boolean(opts?.incluir_sem_problemas);
  const incluirAusente = Boolean(opts?.incluir_ausente);
  const avaliadasN = requireStrictNonNegInt(
    data.avaliadores.avaliadas_n,
    "avaliadores.avaliadas_n",
  );

  /** @type {Array<{ codigo: string, descricao: string, n: number, pct: number, pct_sobre_avaliadas: number | null }>} */
  const rows = [];
  for (const [codigo, st] of Object.entries(data.status)) {
    if (codigo === "1" && !incluirSemProblemas) continue;
    if (codigo === "ausente" && !incluirAusente) continue;
    if (!st || typeof st !== "object") {
      throw new Error(`Entrada de status '${codigo}' inválida.`);
    }
    if (typeof st.descricao !== "string") {
      throw new Error(`status.${codigo}.descricao deve ser string.`);
    }
    const nVal = requireStrictNonNegInt(st.n, `status.${codigo}.n`);
    const pctVal = requireFiniteNumber(st.pct, `status.${codigo}.pct`);
    /** @type {number | null} */
    let pctAvaliadas = null;
    if (codigo !== "ausente" && avaliadasN > 0) {
      pctAvaliadas = roundBigIntDivToDecimals(BigInt(nVal) * 100n, BigInt(avaliadasN), 4);
    }
    rows.push({
      codigo,
      descricao: st.descricao,
      n: nVal,
      pct: pctVal,
      pct_sobre_avaliadas: pctAvaliadas,
    });
  }

  return rows.sort((a, b) => {
    if (a.pct !== b.pct) return b.pct - a.pct;
    if (a.codigo < b.codigo) return -1;
    if (a.codigo > b.codigo) return 1;
    return 0;
  });
}

/**
 * @typedef {object} RedacaoGargaloCardInput
 * @property {number | null} [ano_referencia]
 * @property {string | null} [proxima_faixa]
 * @property {boolean | null} [teto_atingido]
 * @property {{ codigo?: string | null, gap_vs_referencia?: number | null } | null} [gargalo_principal]
 */

/** @type {Set<string>} */
const VALID_REDACAO_CODIGOS = new Set(REDACAO_COMPETENCIAS_ORDEM);
/** @type {Set<string>} */
const VALID_REDACAO_FAIXAS = new Set(FAIXAS_REDACAO_ORDEM);

/**
 * Formata uma linha curta Zero-PII (sem texto do rascunho) para o Cartão PNG de Redação.
 * @param {RedacaoGargaloCardInput | null | undefined} comparativo
 * @returns {string}
 */
export function formatRedacaoGargaloCardLine(comparativo) {
  if (!comparativo || typeof comparativo !== "object") return "";
  const anoRaw = comparativo.ano_referencia;
  const ano =
    typeof anoRaw === "number" && Number.isInteger(anoRaw) && anoRaw >= 2009 && anoRaw <= 9999
      ? anoRaw
      : 2025;
  if (comparativo.teto_atingido === true) {
    return `ENEM ${ano}: teto atingido (1000/1000)`;
  }
  const principal = comparativo.gargalo_principal;
  if (!principal || typeof principal !== "object") return "";
  const gap = principal.gap_vs_referencia;
  if (typeof gap !== "number" || !Number.isFinite(gap)) return "";
  if (gap >= 0) {
    const rawFaixa = typeof comparativo.proxima_faixa === "string" ? comparativo.proxima_faixa : "";
    const faixa = VALID_REDACAO_FAIXAS.has(rawFaixa) ? rawFaixa.replace("-", "–") : "";
    const prefix = gap === 0 ? "Na média" : "Acima da média";
    return faixa ? `${prefix} ${faixa}` : `${prefix} ENEM ${ano}`;
  }
  const codigo =
    typeof principal.codigo === "string" ? principal.codigo.trim().toUpperCase() : "";
  return VALID_REDACAO_CODIGOS.has(codigo) ? `Gargalo ENEM ${ano}: ${codigo}` : "";
}
