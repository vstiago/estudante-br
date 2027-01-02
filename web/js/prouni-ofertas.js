// @ts-check
/**
 * Motor determinístico ProUni em JavaScript (BigInt + ROUND_HALF_UP — zero float IEEE-754).
 * Paridade 1:1 com src/estudante_br/acesso/prouni_ofertas.py e core/qualidade.py.
 */

import {
  divHalfUpBigInt,
  fromScaled,
  parseDecimalParts,
  toScaled,
} from "../vendor/ecobr/decimal-math.js";
import {
  PROUNI_MANIFEST_FILENAME,
  loadVerifiedProuniUf,
} from "./catalog-verified.js";
import {
  AVISO_LEGAL_ACESSO,
  FORBIDDEN_PII_KEYS,
  checkTextFieldPII,
  foldText,
} from "./money.js";

const ALL_BR_UFS = new Set([
  "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO",
  "MA", "MT", "MS", "MG", "PA", "PB", "PR", "PE", "PI",
  "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
]);

const VALID_PERFIS = new Set([
  "escola_publica_integral",
  "publica_e_privada_integral",
  "publica_e_privada_parcial_ou_sem_bolsa",
  "bolsista_integral_privada",
  "bolsista_parcial_privada",
  "privada_sem_bolsa",
  "pcd",
  "professor_rede_publica",
]);

const VALID_TIPO_BOLSA = new Set(["todas", "integral_100", "parcial_50"]);
const VALID_MODALIDADE_ENSINO = new Set(["todas", "Presencial", "Semipresencial", "EaD"]);
const VALID_COTA_APLICAVEL = new Set(["AC", "PPI", "PCD"]);

/** @type {Readonly<Record<string, number>>} */
const SITUACAO_ORDER = {
  acima_faixa_historica: 0,
  na_faixa_historica: 1,
  proximo_ao_piso: 2,
  abaixo_faixa_historica: 3,
  sem_corte_historico: 4,
};

/** @type {Readonly<Record<string, number>>} */
const ENSINO_ORDER = {
  Presencial: 0,
  Semipresencial: 1,
  EaD: 2,
};

const CURSOS_VEDADOS_EAD_2025_RE =
  /\b(DIREITO|ENFERMAGEM|ODONTOLOGIA|PSICOLOGIA)\b|\bMEDICINA\b(?!\s+VETERINARIA\b)/;
const NOTA_QUALIDADE_EAD =
  "Atenção: os conceitos CPC e ENADE exibidos referem-se ao curso-matriz (CO_CURSO) " +
  "no INEP/e-MEC, não ao polo local.";
const ALERTA_MARCO_EAD_2025 =
  "Aviso regulatório (Decreto nº 12.456/2025 — Novo Marco EaD): este curso integra a " +
  "lista de áreas vedadas à oferta EaD (Direito, Medicina, Enfermagem, Odontologia e " +
  "Psicologia). Confirme a modalidade vigente no Portal e-MEC.";

const MARGEM_PROXIMO_PISO_CENTS = 1500n; // 15.00
const BIG_SENTINEL_CENTS = 999900n; // 9999.00
const SCALE_EXACT = 8;
const SCALE_MULT = 10n ** BigInt(SCALE_EXACT);

/** @type {Map<string, any>} */
const _prouniShardCache = new Map();

/**
 * Limpa o cache em memória de shards estaduais ProUni.
 * @returns {void}
 */
export function clearProuniShardCache() {
  _prouniShardCache.clear();
}

/**
 * Carrega e armazena em cache em memória um shard estadual ProUni verificado por SHA-256.
 * @param {string} uf
 * @param {string} shardUrl
 * @param {{
 *   manifestUrl?: string,
 *   sha256?: string,
 *   sizeBytes?: number,
 *   fetchImpl?: typeof globalThis.fetch,
 * }} [options]
 * @returns {Promise<any>}
 */
export async function loadProuniOfertasCatalog(uf, shardUrl, options = {}) {
  const ufCode = String(uf ?? "").trim().toUpperCase();
  if (!ALL_BR_UFS.has(ufCode)) {
    throw new Error(`UF inválida para consulta ProUni: '${String(uf)}'.`);
  }
  const cacheKey = `${ufCode}:${shardUrl}:${options.sha256 ?? ""}`;
  if (_prouniShardCache.has(cacheKey)) {
    return _prouniShardCache.get(cacheKey);
  }
  const shard = await loadVerifiedProuniUf(shardUrl, ufCode, {
    manifestUrl: options.manifestUrl,
    sha256: options.sha256,
    sizeBytes: options.sizeBytes,
    fetchImpl: options.fetchImpl,
  });
  _prouniShardCache.set(cacheKey, shard);
  return shard;
}

/**
 * Comparação lexicográfica por code-point (idêntica a Python str < str).
 * @param {string} a
 * @param {string} b
 * @returns {number}
 */
function cmpStr(a, b) {
  if (a < b) return -1;
  if (a > b) return 1;
  return 0;
}

/**
 * @param {bigint} value
 * @returns {bigint}
 */
function absBigInt(value) {
  return value < 0n ? -value : value;
}

/**
 * @param {unknown} raw
 * @param {string} fieldName
 * @returns {bigint}
 */
function parseScoreScaled(raw, fieldName) {
  if (typeof raw === "boolean") {
    throw new Error(`Nota ENEM não pode ser booleana (${fieldName}).`);
  }
  if (raw === null || raw === undefined || raw === "") {
    throw new Error(`Nota ENEM obrigatória ausente (${fieldName}).`);
  }
  if (typeof raw === "number" && !Number.isFinite(raw)) {
    throw new Error(`Nota ENEM inválida (${fieldName}): não finita.`);
  }
  const parts = parseDecimalParts(/** @type {string | number | bigint} */ (raw));
  const scaled =
    parts.scale === SCALE_EXACT
      ? parts.intVal
      : parts.scale < SCALE_EXACT
        ? parts.intVal * 10n ** BigInt(SCALE_EXACT - parts.scale)
        : divHalfUpBigInt(parts.intVal, 10n ** BigInt(parts.scale - SCALE_EXACT));
  if (scaled < 0n || scaled > 1000n * SCALE_MULT) {
    throw new Error(`Nota ENEM fora do intervalo [0, 1000] (${fieldName}).`);
  }
  return scaled;
}

/**
 * @param {bigint} scaledVal
 * @returns {bigint}
 */
function scaledToCents(scaledVal) {
  return divHalfUpBigInt(scaledVal, 10n ** BigInt(SCALE_EXACT - 2));
}

/**
 * @param {any} raw
 * @returns {bigint}
 */
function parseCentsStrict(raw) {
  if (typeof raw === "boolean") {
    throw new Error("Valor decimal não pode ser booleano.");
  }
  if (typeof raw === "number" && !Number.isFinite(raw)) {
    throw new Error("Valor decimal não finito.");
  }
  return toScaled(raw, 2);
}

/**
 * @param {bigint[]} valores
 * @returns {bigint | null}
 */
function calcularMedianaCents(valores) {
  if (valores.length === 0) return null;
  const ordered = [...valores].sort((a, b) => (a < b ? -1 : a > b ? 1 : 0));
  const n = ordered.length;
  const mid = Math.floor(n / 2);
  if (n % 2 === 1) {
    return ordered[mid];
  }
  return divHalfUpBigInt(ordered[mid - 1] + ordered[mid], 2n);
}

const PDA_PROUNI_PII_KEYS = new Set([
  "cpf_beneficiario",
  "cpf_beneficiario_bolsa",
  "nu_cpf",
  "nome_beneficiario",
  "no_beneficiario",
  "sexo_beneficiario",
  "sexo_beneficiario_bolsa",
  "raca_beneficiario",
  "raca_beneficiario_bolsa",
  "dt_nascimento_beneficiario",
  "beneficiario_deficiente_fisico",
  "deficiencia_beneficiario",
  "municipio_beneficiario",
  "municipio_beneficiario_bolsa",
  "sigla_uf_beneficiario_bolsa",
  "regiao_beneficiario_bolsa",
  "municipio_residencia",
  "uf_residencia",
  "raca_cor",
  "pessoa_com_deficiencia",
]);

/**
 * @param {unknown} obj
 * @param {string} ctx
 */
function assertNoPiiKeys(obj, ctx) {
  if (Array.isArray(obj)) {
    for (const item of obj) assertNoPiiKeys(item, ctx);
    return;
  }
  if (obj && typeof obj === "object") {
    for (const [k, v] of Object.entries(obj)) {
      const low = k.trim().toLowerCase();
      if (FORBIDDEN_PII_KEYS.has(low) || PDA_PROUNI_PII_KEYS.has(low)) {
        throw new Error(`Violação Zero-PII em ${ctx}: chave proibida '${k}'.`);
      }
      assertNoPiiKeys(v, ctx);
    }
  }
}

/**
 * @param {any} raw
 * @returns {number | "SC" | null}
 */
function parseFaixaEmec(raw) {
  if (raw === null || raw === undefined) return null;
  if (raw === "SC") return "SC";
  if (typeof raw === "boolean") return null;
  if (typeof raw === "number" && Number.isInteger(raw) && raw >= 1 && raw <= 5) return raw;
  return null;
}

/**
 * @param {number} coIes
 * @param {number} coCurso
 * @param {Record<string, any>} catalog
 */
function buildQualidadeEmec(coIes, coCurso, catalog) {
  const qMeta = catalog.qualidade_meta;
  const qIes = catalog.qualidade_ies;
  const qCursos = catalog.qualidade_cursos;
  if (!qMeta && !qIes && !qCursos) return null;

  const iesEntry = qIes && typeof qIes === "object" ? qIes[String(coIes)] : null;
  const curEntry = qCursos && typeof qCursos === "object" ? qCursos[String(coCurso)] : null;

  const igcFaixa = Array.isArray(iesEntry) ? parseFaixaEmec(iesEntry[0]) : null;
  const igcCont =
    Array.isArray(iesEntry) && iesEntry[1] !== null && iesEntry[1] !== undefined
      ? fromScaled(parseCentsStrict(iesEntry[1]), 2)
      : null;
  const igcAno =
    Array.isArray(iesEntry) && iesEntry[2] !== null && iesEntry[2] !== undefined
      ? Math.trunc(Number(iesEntry[2]))
      : null;

  const enadeFaixa = Array.isArray(curEntry) ? parseFaixaEmec(curEntry[0]) : null;
  const enadeAno =
    Array.isArray(curEntry) && curEntry[1] !== null && curEntry[1] !== undefined
      ? Math.trunc(Number(curEntry[1]))
      : null;
  const cpcFaixa = Array.isArray(curEntry) ? parseFaixaEmec(curEntry[2]) : null;
  const cpcCont =
    Array.isArray(curEntry) && curEntry[3] !== null && curEntry[3] !== undefined
      ? fromScaled(parseCentsStrict(curEntry[3]), 2)
      : null;
  const cpcAno =
    Array.isArray(curEntry) && curEntry[4] !== null && curEntry[4] !== undefined
      ? Math.trunc(Number(curEntry[4]))
      : null;
  const enamed =
    Array.isArray(curEntry) && curEntry.length >= 6 && Number(curEntry[5] ?? 0) === 1;

  /** @type {"excelencia" | "satisfatorio" | "alerta_regularidade" | "sem_conceito" | "nao_avaliado_ciclo"} */
  let statusQualidade;
  /** @type {string | null} */
  let alertaReg = null;
  let observacao;

  if (cpcFaixa === 1 || cpcFaixa === 2 || enadeFaixa === 1 || enadeFaixa === 2) {
    statusQualidade = "alerta_regularidade";
    alertaReg =
      "Conceito SINAES/INEP insatisfatório (faixa 1 ou 2): confira a situação de " +
      "regularidade e eventuais medidas cautelares no Portal e-MEC antes da matrícula.";
    observacao =
      "Conceito na faixa 1 ou 2 no último ciclo SINAES/INEP; recomenda-se consultar o " +
      "histórico completo no Portal e-MEC.";
  } else if (cpcFaixa === 4 || cpcFaixa === 5 || enadeFaixa === 4 || enadeFaixa === 5) {
    statusQualidade = "excelencia";
    observacao = "Conceito de excelência (faixa 4 ou 5) no último ciclo SINAES/INEP.";
  } else if (cpcFaixa === 3 || enadeFaixa === 3) {
    statusQualidade = "satisfatorio";
    observacao =
      "Conceito satisfatório (faixa 3) dentro dos padrões de qualidade do SINAES/INEP.";
  } else if (cpcFaixa === "SC" || enadeFaixa === "SC") {
    statusQualidade = "sem_conceito";
    observacao =
      "Registro Sem Conceito (SC) no INEP (ex.: concluintes insuficientes no ciclo). " +
      "SC não equivale a nota baixa e não penaliza o curso.";
  } else {
    statusQualidade = "nao_avaliado_ciclo";
    observacao =
      "Curso sem conceito atribuído no ciclo trienal SINAES/INEP consultado (curso novo ou " +
      "área fora do ciclo). Não indica nota baixa.";
  }

  return {
    igc_faixa: igcFaixa,
    igc_continuo: igcCont,
    igc_ano: igcAno,
    cpc_faixa: cpcFaixa,
    cpc_continuo: cpcCont,
    cpc_ano: cpcAno,
    enade_faixa: enadeFaixa,
    enade_ano: enadeAno,
    enamed,
    status_qualidade: statusQualidade,
    alerta_regularidade: alertaReg,
    observacao,
  };
}

/**
 * @param {string} grau
 * @param {bigint} mediaCents
 * @param {boolean} elegivelBase
 * @param {Record<string, any>} pmCfg
 * @param {string} modalidadeEnsino
 */
function buildPeDeMeiaBadge(grau, mediaCents, elegivelBase, pmCfg, modalidadeEnsino) {
  if (grau.trim() !== "Licenciatura") return null;
  if (modalidadeEnsino.trim().toUpperCase() !== "PRESENCIAL") return null;

  const corteNum = Math.trunc(Number(pmCfg.nota_minima_enem_media_simples));
  const corteCents = BigInt(corteNum) * 100n;
  const elegivelPm = elegivelBase && mediaCents >= corteCents;
  const saqueCents = parseCentsStrict(pmCfg.valor_saque_mensal);
  const poupCents = parseCentsStrict(pmCfg.valor_poupanca_mensal);
  const totalCents = saqueCents + poupCents;
  const mediaStr = fromScaled(mediaCents, 2);
  const obsPm = elegivelPm
    ? "Nota simples >= 650 atende o piso inicial do Pé-de-Meia Licenciaturas (Decreto nº " +
      "12.358/2025). Requer matrícula ativa em licenciatura presencial e adesão no MEC."
    : `Média simples (${mediaStr}) abaixo do piso de ${corteNum} pontos exigido para o ` +
      "Pé-de-Meia Licenciaturas.";

  return {
    elegivel_por_nota_e_grau: elegivelPm,
    nota_media_simples_melhor_edicao: mediaStr,
    nota_corte_programa: corteNum,
    valor_mensal_total: fromScaled(totalCents, 2),
    valor_saque_mensal: fromScaled(saqueCents, 2),
    valor_poupanca_mensal: fromScaled(poupCents, 2),
    observacao: obsPm,
  };
}

/**
 * @param {Record<string, any>} entrada
 * @param {bigint} notaMinCents
 */
function resolverNotaCandidato(entrada, notaMinCents) {
  /** @type {number[]} */
  const edicoesValidas = [];
  /** @type {string[]} */
  const edicoesDescartadas = [];
  const ordemOficial = ["redacao", "linguagens", "matematica", "natureza", "humanas"];

  const rawEdicoes = Array.isArray(entrada.edicoes_enem) ? entrada.edicoes_enem : [];
  if (rawEdicoes.length > 2) {
    throw new Error("Informe no máximo 2 edições do ENEM para o ProUni.");
  }

  if (rawEdicoes.length > 0) {
    /** @type {Set<number>} */
    const anosSeen = new Set();
    /** @type {Array<{key: bigint[], ano: number, mediaCents: bigint, red: bigint, lc: bigint, mt: bigint, cn: bigint, ch: bigint}>} */
    const candidatos = [];
    for (const ed of rawEdicoes) {
      const ano = Number(ed.ano);
      if (!Number.isInteger(ano) || ano < 2010 || ano > 2030) {
        throw new Error(`Ano de edição do ENEM inválido: '${String(ed.ano)}'.`);
      }
      if (anosSeen.has(ano)) {
        throw new Error("Informe no máximo uma entrada por ano de edição do ENEM.");
      }
      anosSeen.add(ano);
      if (Boolean(ed.treineiro)) {
        edicoesDescartadas.push(`ENEM ${ano}: descartado (edição como treineiro).`);
        continue;
      }
      const lc = parseScoreScaled(ed.linguagens, "linguagens");
      const ch = parseScoreScaled(ed.humanas, "humanas");
      const cn = parseScoreScaled(ed.natureza, "natureza");
      const mt = parseScoreScaled(ed.matematica, "matematica");
      const red = parseScoreScaled(ed.redacao, "redacao");
      if (red <= 0n) {
        edicoesDescartadas.push(`ENEM ${ano}: descartado (redação zerada — exige-se > 0).`);
        continue;
      }
      const somaExata = lc + ch + cn + mt + red;
      const mediaCents = scaledToCents(divHalfUpBigInt(somaExata, 5n));
      edicoesValidas.push(ano);
      candidatos.push({
        key: [somaExata, red, lc, mt, cn, ch, BigInt(ano)],
        ano,
        mediaCents,
        red,
        lc,
        mt,
        cn,
        ch,
      });
    }
    edicoesValidas.sort((a, b) => a - b);
    if (candidatos.length === 0) {
      return {
        melhorAno: /** @type {number | null} */ (null),
        mediaCents: /** @type {bigint | null} */ (null),
        atendePiso: false,
        vetor: {
          redacao: null,
          linguagens: null,
          matematica: null,
          natureza: null,
          humanas: null,
          ordem_oficial: ordemOficial,
        },
        edicoesValidas,
        edicoesDescartadas,
      };
    }
    let best = candidatos[0];
    for (let i = 1; i < candidatos.length; i += 1) {
      const cur = candidatos[i];
      for (let j = 0; j < cur.key.length; j += 1) {
        if (cur.key[j] > best.key[j]) {
          best = cur;
          break;
        }
        if (cur.key[j] < best.key[j]) break;
      }
    }
    return {
      melhorAno: best.ano,
      mediaCents: best.mediaCents,
      atendePiso: best.mediaCents >= notaMinCents,
      vetor: {
        redacao: fromScaled(scaledToCents(best.red), 2),
        linguagens: fromScaled(scaledToCents(best.lc), 2),
        matematica: fromScaled(scaledToCents(best.mt), 2),
        natureza: fromScaled(scaledToCents(best.cn), 2),
        humanas: fromScaled(scaledToCents(best.ch), 2),
        ordem_oficial: ordemOficial,
      },
      edicoesValidas,
      edicoesDescartadas,
    };
  }

  if (entrada.nota_media_enem !== undefined && entrada.nota_media_enem !== null) {
    const hasRed =
      entrada.nota_redacao_enem !== undefined && entrada.nota_redacao_enem !== null;
    /** @type {bigint | null} */
    let redScaled = null;
    if (hasRed) {
      redScaled = parseScoreScaled(entrada.nota_redacao_enem, "nota_redacao_enem");
      if (redScaled <= 0n) {
        edicoesDescartadas.push("Média direta descartada (redação zerada — exige-se > 0).");
        return {
          melhorAno: null,
          mediaCents: null,
          atendePiso: false,
          vetor: {
            redacao: null,
            linguagens: null,
            matematica: null,
            natureza: null,
            humanas: null,
            ordem_oficial: ordemOficial,
          },
          edicoesValidas: [],
          edicoesDescartadas,
        };
      }
    }
    const mediaCents = scaledToCents(parseScoreScaled(entrada.nota_media_enem, "nota_media_enem"));
    return {
      melhorAno: null,
      mediaCents,
      atendePiso: mediaCents >= notaMinCents,
      vetor: {
        redacao: redScaled !== null ? fromScaled(scaledToCents(redScaled), 2) : null,
        linguagens: null,
        matematica: null,
        natureza: null,
        humanas: null,
        ordem_oficial: ordemOficial,
      },
      edicoesValidas: [],
      edicoesDescartadas,
    };
  }

  return {
    melhorAno: null,
    mediaCents: null,
    atendePiso: false,
    vetor: {
      redacao: null,
      linguagens: null,
      matematica: null,
      natureza: null,
      humanas: null,
      ordem_oficial: ordemOficial,
    },
    edicoesValidas: [],
    edicoesDescartadas,
  };
}

/**
 * @param {bigint | null} mediaCents
 * @param {bigint | null} corteMinCents
 * @param {bigint | null} corteMaxCents
 * @returns {"acima_faixa_historica" | "na_faixa_historica" | "proximo_ao_piso" | "abaixo_faixa_historica" | "sem_corte_historico"}
 */
function classificarSituacao(mediaCents, corteMinCents, corteMaxCents) {
  if (mediaCents === null || corteMinCents === null) return "sem_corte_historico";
  if (mediaCents < corteMinCents) {
    if (mediaCents >= corteMinCents - MARGEM_PROXIMO_PISO_CENTS) {
      return "proximo_ao_piso";
    }
    return "abaixo_faixa_historica";
  }
  if (corteMaxCents !== null && mediaCents > corteMaxCents) {
    return "acima_faixa_historica";
  }
  return "na_faixa_historica";
}

function baseCitacoes() {
  return [
    {
      norma: "Lei nº 11.096/2005",
      dispositivo: "arts. 1º e 2º",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2005/lei/l11096.htm",
      resumo: null,
      provisional: false,
    },
    {
      norma: "Lei nº 14.350/2022",
      dispositivo: "6 faixas de prioridade escolar, cotas e comprovação",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2022/lei/l14350.htm",
      resumo: null,
      provisional: false,
    },
    {
      norma: "Decreto nº 12.917, de 31/03/2026",
      dispositivo: "concorrência em cascata (AC → cotas PPI/PcD a partir de 2026/2)",
      url_oficial: null,
      resumo: null,
      provisional: false,
    },
    {
      norma: "Portaria Normativa MEC nº 1/2015",
      dispositivo: "art. 12, § 3º (desempate Redação > LC > MT > CN > CH)",
      url_oficial: null,
      resumo: null,
      provisional: false,
    },
    {
      norma: "Lei nº 10.861/2004 (SINAES)",
      dispositivo: "indicadores de qualidade ENADE/Enamed, CPC e IGC",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l10861.htm",
      resumo: null,
      provisional: false,
    },
  ];
}

function basePassos() {
  return [
    {
      ordem: 1,
      canal: "Portal Acesso Único (MEC)",
      acao:
        "Confirmar ofertas vigentes, turno, modalidade de ensino e eventuais " +
        "requisitos adicionais de seleção própria no edital da IES.",
      documentos_sugeridos: [],
      url_oficial: "https://acessounico.mec.gov.br/prouni",
    },
    {
      ordem: 2,
      canal: "Portal e-MEC",
      acao: "Conferir regularidade institucional e conceitos IGC/CPC/ENADE antes da matrícula.",
      documentos_sugeridos: [],
      url_oficial: "https://emec.mec.gov.br",
    },
  ];
}

function baseCrossLinks() {
  return [
    {
      projeto: "estudante-br",
      ferramenta: "Elegibilidade ProUni (100%/50%)",
      descricao: "Valide teto de renda per capita, prioridade legal e cotas.",
      url: "#prouni",
    },
    {
      projeto: "estudante-br",
      ferramenta: "FIES / ProUni 50% + FIES 50%",
      descricao: "Simule financiamento dos 50% restantes para bolsas parciais.",
      url: "#fies",
    },
  ];
}

/**
 * @param {string} perfilEscolar
 * @param {boolean} ppi
 * @param {boolean} pcd
 * @param {string[]} modalidadesCobertas
 * @param {boolean} atendePiso
 * @param {bigint | null} mediaCents
 * @param {bigint} notaMinCents
 * @param {Record<string, string>} regimeCotas
 * @returns {string[]}
 */
function buildAlerts(
  perfilEscolar,
  ppi,
  pcd,
  cotaAplicavel,
  modalidadesCobertas,
  atendePiso,
  mediaCents,
  notaMinCents,
  regimeCotas,
) {
  /** @type {string[]} */
  const alertas = [];
  if (mediaCents !== null && !atendePiso) {
    alertas.push(
      `Média simples (${fromScaled(mediaCents, 2)}) abaixo do piso legal de ` +
        `${fromScaled(notaMinCents, 2)} pontos do ProUni.`,
    );
  }
  if (perfilEscolar !== "escola_publica_integral" && perfilEscolar !== "professor_rede_publica") {
    alertas.push(
      "Atenção à ordem legal de prioridade (Lei nº 14.350/2022 — 6 faixas): " +
        "perfis fora de escola pública integral concorrem após faixas prioritárias " +
        "quando há disputa pela mesma bolsa.",
    );
  }
  if ((ppi || cotaAplicavel === "PPI") && !modalidadesCobertas.includes("PPI")) {
    alertas.push(
      "Escopo MVP: o snapshot carregado contém apenas cortes de Ampla Concorrência (AC); " +
        "séries históricas de cotas PPI serão incluídas após resposta oficial LAI (v0.16.0).",
    );
  }
  if ((pcd || cotaAplicavel === "PCD") && !modalidadesCobertas.includes("PCD")) {
    alertas.push(
      "Escopo MVP: o snapshot carregado contém apenas cortes de Ampla Concorrência (AC); " +
        "séries históricas de cotas PcD serão incluídas após resposta oficial LAI (v0.16.0).",
    );
  }
  const regimes = Object.values(regimeCotas);
  if (regimes.includes("fila_exclusiva") && regimes.includes("cascata_ac")) {
    alertas.push(
      "Nota metodológica: o Decreto nº 12.917/2026 mudou as cotas PPI/PcD de fila " +
        "exclusiva (até 2026-1) para cascata AC → cotas (a partir de 2026-2).",
    );
  }
  return alertas;
}

/**
 * Executa consulta determinística sobre um shard `prouni-uf-v1` (ou estado `awaiting_snapshot`).
 * @param {Record<string, any>} entrada
 * @param {Record<string, any> | null} shard
 * @param {Record<string, any>} params
 * @param {{
 *   catalogoOrigem?: string,
 *   catalogoSha256?: string,
 *   regimeCotasPorEdicao?: Record<string, string> | null,
 *   status?: "ok" | "awaiting_snapshot",
 * }} [meta]
 */
export function consultarProuniOfertasComShard(entrada, shard, params, meta = {}) {
  assertNoPiiKeys(entrada, "entrada");
  const uf = String(entrada.uf ?? "").trim().toUpperCase();
  if (!ALL_BR_UFS.has(uf)) {
    throw new Error(`UF inválida para consulta ProUni: '${String(entrada.uf)}'.`);
  }
  const perfilEscolar = String(entrada.perfil_escolar ?? "escola_publica_integral");
  if (!VALID_PERFIS.has(perfilEscolar)) {
    throw new Error(`perfil_escolar inválido para o ProUni: '${perfilEscolar}'.`);
  }
  const tipoBolsaFiltro = String(entrada.tipo_bolsa ?? "todas");
  if (!VALID_TIPO_BOLSA.has(tipoBolsaFiltro)) {
    throw new Error(`tipo_bolsa inválido: '${tipoBolsaFiltro}'.`);
  }
  const ensinoFiltro = String(entrada.modalidade_ensino ?? "todas");
  if (!VALID_MODALIDADE_ENSINO.has(ensinoFiltro)) {
    throw new Error(`modalidade_ensino inválida: '${ensinoFiltro}'.`);
  }
  const limite = entrada.limite === undefined ? 30 : Number(entrada.limite);
  if (!Number.isInteger(limite) || limite < 1 || limite > 200) {
    throw new Error(`limite inválido: '${String(entrada.limite)}' (esperado 1..200).`);
  }
  const cursoBusca = String(entrada.curso_busca ?? "");
  const municipioBusca = String(entrada.municipio_busca ?? "");
  const iesBusca = String(entrada.ies_busca ?? "");
  const turnoBusca = String(entrada.turno ?? "");
  const piiMsg = checkTextFieldPII([
    ["curso_busca", cursoBusca],
    ["municipio_busca", municipioBusca],
    ["ies_busca", iesBusca],
    ["turno", turnoBusca],
  ]);
  if (piiMsg) {
    throw new Error(piiMsg);
  }

  const ppi = Boolean(entrada.ppi);
  const pcd = Boolean(entrada.pcd);
  const cotaAplicavel = String(entrada.cota_aplicavel ?? "AC").trim().toUpperCase();
  if (!VALID_COTA_APLICAVEL.has(cotaAplicavel)) {
    throw new Error(`cota_aplicavel inválida: '${String(entrada.cota_aplicavel)}'.`);
  }
  const ocultarAlerta = Boolean(entrada.ocultar_alerta_regularidade);
  const somenteComCorte = Boolean(entrada.somente_com_corte);

  const competencia = String(params?.meta?.competencia ?? "2027-01");
  const notaMinCents = parseCentsStrict(params?.prouni?.nota_minima_enem_media ?? 450);
  const pmCfg = params?.pe_de_meia_licenciaturas ?? {
    nota_minima_enem_media_simples: 650,
    valor_saque_mensal: "700.00",
    valor_poupanca_mensal: "350.00",
  };

  const nota = resolverNotaCandidato(entrada, notaMinCents);

  if (meta.status === "awaiting_snapshot" || !shard) {
    const alertas = [
      "Catálogo empírico ProUni ainda aguarda primeira compilação oficial " +
        "(status=awaiting_snapshot). Nenhum corte histórico foi inventado; " +
        "use a calculadora de elegibilidade em /prouni/ ou aguarde o snapshot LAI.",
      ...buildAlerts(
        perfilEscolar,
        ppi,
        pcd,
        cotaAplicavel,
        [],
        nota.atendePiso,
        nota.mediaCents,
        notaMinCents,
        {},
      ),
    ];
    return {
      status: "awaiting_snapshot",
      competencia,
      uf,
      catalogo_origem: meta.catalogoOrigem ?? "embutido:awaiting_snapshot",
      catalogo_sha256: meta.catalogoSha256 ?? "",
      edicoes_catalogo: [],
      modalidades_cobertas: [],
      regime_cotas_por_edicao: {},
      melhor_edicao_ano: nota.melhorAno,
      media_simples_selecionada: nota.mediaCents !== null ? fromScaled(nota.mediaCents, 2) : null,
      atende_piso_enem: nota.atendePiso,
      vetor_desempate: nota.vetor,
      edicoes_validas: nota.edicoesValidas,
      edicoes_descartadas: nota.edicoesDescartadas,
      total_ofertas_filtradas: 0,
      ofertas: [],
      alertas,
      citacoes_legais: baseCitacoes(),
      passos: basePassos(),
      cross_links: baseCrossLinks(),
      aviso_legal: AVISO_LEGAL_ACESSO,
    };
  }

  /** @type {string[]} */
  const edicoesCat = (shard.edicoes ?? []).map((/** @type {any} */ e) => String(e));
  /** @type {string[]} */
  const modCobertas = (shard.modalidades_cobertas ?? []).map((/** @type {any} */ m) => String(m));
  /** @type {Record<string, string>} */
  const regimeCotas = meta.regimeCotasPorEdicao
    ? { ...meta.regimeCotasPorEdicao }
    : Object.fromEntries(edicoesCat.map((ed) => [ed, ed <= "2026-1" ? "fila_exclusiva" : "cascata_ac"]));

  const alertas = buildAlerts(
    perfilEscolar,
    ppi,
    pcd,
    cotaAplicavel,
    modCobertas,
    nota.atendePiso,
    nota.mediaCents,
    notaMinCents,
    regimeCotas,
  );
  if (params?.meta?.provisional && params?.meta?.nota_provisoria) {
    alertas.push(String(params.meta.nota_provisoria));
  }

  const tables = shard.tables ?? {};
  /** @type {string[]} */
  const tCursos = tables.cursos ?? [];
  /** @type {string[]} */
  const tSigla = tables.ies_sigla ?? [];
  /** @type {string[]} */
  const tNome = tables.ies_nome ?? [];
  /** @type {string[]} */
  const tCampi = tables.campi ?? [];
  /** @type {string[]} */
  const tMun = tables.municipios ?? [];
  /** @type {string[]} */
  const tGraus = tables.graus ?? [];
  /** @type {string[]} */
  const tTurnos = tables.turnos ?? [];
  /** @type {string[]} */
  const tEnsino = tables.ensino ?? [];
  /** @type {string[]} */
  const tMods = tables.mod_codigos ?? ["AC"];

  const cursoF = foldText(cursoBusca);
  const munF = foldText(municipioBusca);
  const iesF = foldText(iesBusca);
  const turnoF = foldText(turnoBusca);

  let targetMod = "AC";
  let modIdxStr = "0";
  const acIdx = tMods.indexOf("AC");
  if (acIdx >= 0) {
    modIdxStr = String(acIdx);
  } else if (tMods.length > 0) {
    targetMod = tMods[0];
  }

  const ufShard = String(shard.uf ?? uf).toUpperCase();
  /** @type {Array<{item: Record<string, any>, margemAbs: bigint}>} */
  const avaliadas = [];

  for (const row of shard.ofertas ?? []) {
    const [coIes, coCurso, ci, si, ni, cpi, mi, gi, ti, ei, tpRaw, serie] = row;
    const tipoBolsa = tpRaw === "I" ? "integral_100" : "parcial_50";
    if (tipoBolsaFiltro !== "todas" && tipoBolsaFiltro !== tipoBolsa) continue;

    const ensinoStr = tEnsino[ei];
    if (ensinoFiltro !== "todas" && ensinoStr !== ensinoFiltro) continue;

    const cursoStr = tCursos[ci];
    if (cursoF && !foldText(cursoStr).includes(cursoF)) continue;

    const munStr = tMun[mi];
    if (munF && !foldText(munStr).includes(munF)) continue;

    const siglaStr = tSigla[si];
    const nomeStr = tNome[ni];
    if (iesF && !foldText(`${siglaStr} ${nomeStr}`).includes(iesF)) continue;

    const turnoStr = tTurnos[ti];
    if (turnoF && !foldText(turnoStr).includes(turnoF)) continue;

    const qualEmec = buildQualidadeEmec(Number(coIes), Number(coCurso), shard);
    if (ocultarAlerta && qualEmec && qualEmec.status_qualidade === "alerta_regularidade") {
      continue;
    }

    const c1Vec = serie?.cortes_chamada_1?.[modIdxStr] ?? [];
    const semIdxs = serie?.semestres_ofertados?.[modIdxStr] ?? [];
    const vagasUlt = Math.trunc(Number(serie?.vagas_ult_edicao?.[modIdxStr] ?? 0));

    /** @type {Record<string, string | null>} */
    const cortesPorEdicao = {};
    /** @type {bigint[]} */
    const cortesValidos = [];
    for (let idxEd = 0; idxEd < edicoesCat.length; idxEd += 1) {
      const edLabel = edicoesCat[idxEd];
      const rawC = idxEd < c1Vec.length ? c1Vec[idxEd] : null;
      if (rawC === null || rawC === undefined) {
        cortesPorEdicao[edLabel] = null;
      } else {
        const centsC = parseCentsStrict(rawC);
        cortesPorEdicao[edLabel] = fromScaled(centsC, 2);
        cortesValidos.push(centsC);
      }
    }

    if (somenteComCorte && cortesValidos.length === 0) continue;

    /** @type {bigint | null} */
    let corteMinCents = null;
    /** @type {bigint | null} */
    let corteMaxCents = null;
    if (cortesValidos.length > 0) {
      corteMinCents = cortesValidos[0];
      corteMaxCents = cortesValidos[0];
      for (let i = 1; i < cortesValidos.length; i += 1) {
        if (cortesValidos[i] < corteMinCents) corteMinCents = cortesValidos[i];
        if (cortesValidos[i] > corteMaxCents) corteMaxCents = cortesValidos[i];
      }
    }
    const corteMedianaCents = calcularMedianaCents(cortesValidos);
    const margemMedCents =
      nota.mediaCents !== null && corteMedianaCents !== null
        ? nota.mediaCents - corteMedianaCents
        : null;
    const situacao = classificarSituacao(nota.mediaCents, corteMinCents, corteMaxCents);

    /** @type {Record<string, string | null>} */
    const cortesC2PorEdicao = {};
    const c2MapRaw = serie?.cortes_chamada_2;
    if (c2MapRaw && typeof c2MapRaw === "object" && Object.prototype.hasOwnProperty.call(c2MapRaw, modIdxStr)) {
      const c2Vec = c2MapRaw[modIdxStr];
      for (let idxEd = 0; idxEd < edicoesCat.length; idxEd += 1) {
        const edLabel = edicoesCat[idxEd];
        const rawC2 = Array.isArray(c2Vec) && idxEd < c2Vec.length ? c2Vec[idxEd] : null;
        cortesC2PorEdicao[edLabel] =
          rawC2 === null || rawC2 === undefined ? null : fromScaled(parseCentsStrict(rawC2), 2);
      }
    }

    /** @type {Record<string, string | null>} */
    const cortesClPorEdicao = {};
    const clMapRaw = serie?.cortes_lista_espera;
    if (clMapRaw && typeof clMapRaw === "object" && Object.prototype.hasOwnProperty.call(clMapRaw, modIdxStr)) {
      const clVec = clMapRaw[modIdxStr];
      for (let idxEd = 0; idxEd < edicoesCat.length; idxEd += 1) {
        const edLabel = edicoesCat[idxEd];
        const rawCl = Array.isArray(clVec) && idxEd < clVec.length ? clVec[idxEd] : null;
        cortesClPorEdicao[edLabel] =
          rawCl === null || rawCl === undefined ? null : fromScaled(parseCentsStrict(rawCl), 2);
      }
    }

    /** @type {string | null} */
    let taxaOcupPct = null;
    let riscoNaoForm = false;
    const ocMapRaw = serie?.ocupacao;
    if (ocMapRaw && typeof ocMapRaw === "object" && Object.prototype.hasOwnProperty.call(ocMapRaw, modIdxStr)) {
      const ocVec = ocMapRaw[modIdxStr];
      if (Array.isArray(ocVec) && ocVec.length === edicoesCat.length && ocVec.length > 0) {
        const lastPair = ocVec[ocVec.length - 1];
        if (Array.isArray(lastPair) && lastPair.length === 2) {
          const [oftVal, ocpVal] = lastPair;
          if (oftVal !== null && oftVal !== undefined && ocpVal !== null && ocpVal !== undefined) {
            const oftI = BigInt(Math.trunc(Number(oftVal)));
            const ocpI = BigInt(Math.trunc(Number(ocpVal)));
            if (oftI > 0n) {
              taxaOcupPct = fromScaled(divHalfUpBigInt(ocpI * 10000n, oftI), 2);
            }
            if (ocpI === 0n) {
              riscoNaoForm = true;
            }
          }
        }
      }
    }

    const selProprio = Number(serie?.sel_proprio ?? 0) === 1;

    /** @type {Record<string, any> | null} */
    let comparativoCascata = null;
    let modalidadeAvaliada = targetMod;
    if ((cotaAplicavel === "PPI" || cotaAplicavel === "PCD") && tMods.includes(cotaAplicavel)) {
      const cotaIdxStr = String(tMods.indexOf(cotaAplicavel));
      const c1All = serie?.cortes_chamada_1;
      if (c1All && typeof c1All === "object" && Object.prototype.hasOwnProperty.call(c1All, cotaIdxStr)) {
        const cotaVec = c1All[cotaIdxStr];
        /** @type {bigint[]} */
        const cotaValidos = [];
        for (let idxEd = 0; idxEd < edicoesCat.length; idxEd += 1) {
          const rawV = Array.isArray(cotaVec) && idxEd < cotaVec.length ? cotaVec[idxEd] : null;
          if (rawV !== null && rawV !== undefined) {
            cotaValidos.push(parseCentsStrict(rawV));
          }
        }
        /** @type {bigint | null} */
        let cotaMinC = null;
        /** @type {bigint | null} */
        let cotaMaxC = null;
        if (cotaValidos.length > 0) {
          cotaMinC = cotaValidos[0];
          cotaMaxC = cotaValidos[0];
          for (let i = 1; i < cotaValidos.length; i += 1) {
            if (cotaValidos[i] < cotaMinC) cotaMinC = cotaValidos[i];
            if (cotaValidos[i] > cotaMaxC) cotaMaxC = cotaValidos[i];
          }
        }
        const cotaMedC = calcularMedianaCents(cotaValidos);
        const cotaSit = classificarSituacao(nota.mediaCents, cotaMinC, cotaMaxC);
        /** @type {"AC" | "PPI" | "PCD" | "sem_corte"} */
        let viaMais = "AC";
        if (corteMedianaCents === null && cotaMedC === null) {
          viaMais = "sem_corte";
        } else if (corteMedianaCents === null) {
          viaMais = /** @type {"PPI" | "PCD"} */ (cotaAplicavel);
        } else if (cotaMedC === null) {
          viaMais = "AC";
        } else if (cotaMedC < corteMedianaCents) {
          viaMais = /** @type {"PPI" | "PCD"} */ (cotaAplicavel);
        }
        comparativoCascata = {
          via_ac_situacao: situacao,
          via_ac_mediana: corteMedianaCents !== null ? fromScaled(corteMedianaCents, 2) : null,
          via_cota: cotaAplicavel,
          via_cota_situacao: cotaSit,
          via_cota_mediana: cotaMedC !== null ? fromScaled(cotaMedC, 2) : null,
          via_mais_acessivel: viaMais,
        };
        if (viaMais === "PPI" || viaMais === "PCD") {
          modalidadeAvaliada = viaMais;
        }
      }
    }

    /** @type {number | null} */
    let nPolosEad = null;
    /** @type {string | null} */
    let notaQualidadeEad = null;
    /** @type {string | null} */
    let alertaMarcoEad2025 = null;
    if (ensinoStr === "EaD") {
      if (Array.isArray(serie?.polos_ead)) {
        nPolosEad = serie.polos_ead.length;
      }
      notaQualidadeEad = NOTA_QUALIDADE_EAD;
      if (CURSOS_VEDADOS_EAD_2025_RE.test(foldText(cursoStr))) {
        alertaMarcoEad2025 = ALERTA_MARCO_EAD_2025;
      }
    }

    const grauStr = tGraus[gi];
    const peDeMeia =
      nota.mediaCents !== null
        ? buildPeDeMeiaBadge(grauStr, nota.mediaCents, nota.atendePiso, pmCfg, ensinoStr)
        : null;

    avaliadas.push({
      margemAbs: margemMedCents !== null ? absBigInt(margemMedCents) : BIG_SENTINEL_CENTS,
      item: {
        co_ies: Number(coIes),
        co_curso: Number(coCurso),
        ies_sigla: siglaStr,
        ies_nome: nomeStr,
        curso: cursoStr,
        campus: tCampi[cpi],
        municipio: munStr,
        uf: ufShard,
        grau: grauStr,
        turno: turnoStr,
        modalidade_ensino: ensinoStr,
        tipo_bolsa: tipoBolsa,
        modalidade_concorrencia: targetMod,
        modalidade_avaliada: modalidadeAvaliada,
        vagas_ult_edicao: vagasUlt,
        oferta_micro: vagasUlt <= 2,
        n_semestres_ofertados: semIdxs.length,
        n_semestres_com_corte: cortesValidos.length,
        cortes_por_edicao: cortesPorEdicao,
        cortes_chamada_2_por_edicao: cortesC2PorEdicao,
        cortes_lista_espera_por_edicao: cortesClPorEdicao,
        corte_min: corteMinCents !== null ? fromScaled(corteMinCents, 2) : null,
        corte_mediana: corteMedianaCents !== null ? fromScaled(corteMedianaCents, 2) : null,
        corte_max: corteMaxCents !== null ? fromScaled(corteMaxCents, 2) : null,
        margem_vs_mediana: margemMedCents !== null ? fromScaled(margemMedCents, 2) : null,
        situacao_referencia: situacao,
        taxa_ocupacao_ult_edicao_pct: taxaOcupPct,
        risco_nao_formacao_turma: riscoNaoForm,
        processo_seletivo_proprio: selProprio,
        comparativo_cascata: comparativoCascata,
        n_polos_ead: nPolosEad,
        nota_qualidade_ead: notaQualidadeEad,
        alerta_marco_ead_2025: alertaMarcoEad2025,
        qualidade_emec: qualEmec,
        pe_de_meia_licenciaturas: peDeMeia,
      },
    });
  }

  avaliadas.sort((a, b) => {
    const oa = a.item;
    const ob = b.item;
    const ha = oa.n_semestres_com_corte > 0 ? 0 : 1;
    const hb = ob.n_semestres_com_corte > 0 ? 0 : 1;
    if (ha !== hb) return ha - hb;
    const ea = ENSINO_ORDER[oa.modalidade_ensino] ?? 9;
    const eb = ENSINO_ORDER[ob.modalidade_ensino] ?? 9;
    if (ea !== eb) return ea - eb;
    const sa = SITUACAO_ORDER[oa.situacao_referencia];
    const sb = SITUACAO_ORDER[ob.situacao_referencia];
    if (sa !== sb) return sa - sb;
    if (a.margemAbs !== b.margemAbs) return a.margemAbs < b.margemAbs ? -1 : 1;
    const ma = oa.oferta_micro ? 1 : 0;
    const mb = ob.oferta_micro ? 1 : 0;
    if (ma !== mb) return ma - mb;
    return (
      cmpStr(oa.curso, ob.curso) ||
      cmpStr(oa.ies_sigla, ob.ies_sigla) ||
      cmpStr(oa.campus, ob.campus) ||
      cmpStr(oa.turno, ob.turno) ||
      cmpStr(oa.tipo_bolsa, ob.tipo_bolsa) ||
      oa.co_ies - ob.co_ies ||
      oa.co_curso - ob.co_curso
    );
  });

  const totalFiltradas = avaliadas.length;
  const recorte = avaliadas.slice(0, limite).map((e) => e.item);

  return {
    status: "ok",
    competencia,
    uf: ufShard,
    catalogo_origem: meta.catalogoOrigem ?? "",
    catalogo_sha256: meta.catalogoSha256 ?? "",
    edicoes_catalogo: edicoesCat,
    modalidades_cobertas: modCobertas,
    regime_cotas_por_edicao: regimeCotas,
    melhor_edicao_ano: nota.melhorAno,
    media_simples_selecionada: nota.mediaCents !== null ? fromScaled(nota.mediaCents, 2) : null,
    atende_piso_enem: nota.atendePiso,
    vetor_desempate: nota.vetor,
    edicoes_validas: nota.edicoesValidas,
    edicoes_descartadas: nota.edicoesDescartadas,
    total_ofertas_filtradas: totalFiltradas,
    ofertas: recorte,
    alertas,
    citacoes_legais: baseCitacoes(),
    passos: basePassos(),
    cross_links: baseCrossLinks(),
    aviso_legal: AVISO_LEGAL_ACESSO,
  };
}

export { PROUNI_MANIFEST_FILENAME };
