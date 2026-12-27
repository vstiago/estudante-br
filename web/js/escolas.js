// @ts-check
/**
 * Consulta determinística offline às Escolas de Educação Básica por UF (Censo + IDEB + ENEM).
 * Baixa o shard estadual sob demanda, verifica SHA-256 antes de descomprimir e nunca armazena PII.
 * Paridade 100% com src/estudante_br/basica/escolas.py.
 */

import { AVISO_LEGAL_CATALOGOS, foldText } from "./money.js";
import { decompressCatalogBytes } from "./sisu-simulador.js";
import { divHalfUpBigInt } from "../vendor/ecobr/decimal-math.js";

/**
 * @typedef {"CN" | "CH" | "LC" | "MT" | "RED"} EnemAreaKey
 * @typedef {readonly [number, number, number]} EnemIqrTuple
 * @typedef {{ n: number, CN: EnemIqrTuple | null, CH: EnemIqrTuple | null, LC: EnemIqrTuple | null, MT: EnemIqrTuple | null, RED: EnemIqrTuple | null }} DecodedEnemSchoolRec
 * @typedef {{ p25: number, p50: number, p75: number }} EnemIqrObj
 * @typedef {{ n: number, cn: EnemIqrObj, ch: EnemIqrObj, lc: EnemIqrObj, mt: EnemIqrObj, red: EnemIqrObj | null, media_4obj: number }} EnemAnoObj
 * @typedef {{ n_2024: number, n_2025: number, media_4obj_2024: number, media_4obj_2025: number, delta_media_4obj: number, delta_cn: number, delta_ch: number, delta_lc: number, delta_mt: number, delta_red: number | null }} EnemTendenciaObj
 * @typedef {{ status: "pares_insuficientes", peer_count: number, mediana_media_4obj: null, mediana_por_area: Record<string, number | null> } | { status: "ok", peer_count: number, mediana_media_4obj: number, mediana_por_area: Record<string, number | null> }} PeerBenchmark
 * @typedef {{ filename: string, sha256: string, [key: string]: any }} EscolasManifestEntry
 * @typedef {{ urls?: string[], baseUrl?: string, allowExternalFallback?: boolean, repo?: string, releaseTag?: string }} LoadEscolasOptions
 */

/** @type {Readonly<Record<number, string>>} */
export const REDE_BY_CODE = {
  1: "federal",
  2: "estadual",
  3: "municipal",
  4: "privada",
};

/** @type {Readonly<Record<string, number>>} */
const CODE_BY_REDE = {
  federal: 1,
  estadual: 2,
  municipal: 3,
  privada: 4,
};

/** @type {Readonly<Record<number, string>>} */
const LOC_BY_CODE = {
  1: "urbana",
  2: "rural",
};

/** @type {Readonly<Record<string, number>>} */
const CODE_BY_LOC = {
  urbana: 1,
  rural: 2,
};

/** @type {ReadonlyArray<readonly [string, number, string]>} */
export const ETAPA_BIT_LABELS = [
  ["creche", 1, "Creche"],
  ["pre_escola", 2, "Pré-escola"],
  ["fund_ai", 4, "Fundamental Anos Iniciais"],
  ["fund_af", 8, "Fundamental Anos Finais"],
  ["medio", 16, "Ensino Médio"],
  ["eja", 32, "EJA"],
  ["profissional", 64, "Educação Profissional"],
  ["especial", 128, "Educação Especial"],
  ["noturno", 256, "Turno Noturno"],
  ["integral", 512, "Tempo Integral"],
];

/** @type {Record<string, number>} */
const ETAPA_MASK_BY_KEY = Object.fromEntries(ETAPA_BIT_LABELS.map(([key, bit]) => [key, bit]));

/** @type {ReadonlyArray<readonly [number, string]>} */
export const RECURSO_BIT_LABELS = [
  [1, "Sala de Atendimento Educacional Especializado (AEE)"],
  [2, "Acessibilidade física"],
  [4, "Biblioteca ou sala de leitura"],
  [8, "Internet para alunos"],
  [16, "Quadra de esportes"],
  [32, "Alimentação escolar"],
  [64, "Psicólogo escolar"],
  [128, "Assistente social escolar"],
  [256, "Tradutor e intérprete de Libras"],
  [512, "Revisor de Braille"],
];

export const BIT_MED = 16;
export const BIT_AEE = 1;
export const BIT_ACESSIBILIDADE = 2;
export const BIT_BIBLIOTECA = 4;
export const BIT_INTERNET = 8;
export const BIT_QUADRA = 16;
export const BIT_PSICOLOGO = 64;
export const BIT_ASSIST_SOCIAL = 128;

export const ENEM_ESCOLAS_FORMAT = "col_delta_p50_iqr_v1";
/** @type {EnemAreaKey[]} */
export const ENEM_ESCOLAS_AREAS = ["CN", "CH", "LC", "MT", "RED"];
export const ENEM_ESCOLAS_ALLOWED_YEARS = ["2024", "2025"];
export const MIN_ENEM_ESCOLA_N = 10;
export const MIN_PEER_GROUP_ESCOLAS = 5;

const ALLOWED_ENEM_KEYS = new Set(["format", "min_n", "areas", "red_inclui_zeros", "anos"]);
const ALLOWED_ENEM_BLOCK_KEYS = new Set(["e", "n", "c"]);
const ALLOWED_ENEM_YEARS_SET = new Set(ENEM_ESCOLAS_ALLOWED_YEARS);

/** @type {Readonly<Record<string, string>>} */
export const FAIXA_IDEB_EM_LABELS = {
  ate_3_9: "IDEB EM < 4,0",
  "4_0_a_4_9": "IDEB EM 4,0\u20134,9",
  "5_0_a_5_9": "IDEB EM 5,0\u20135,9",
  "6_0_ou_mais": "IDEB EM ≥ 6,0",
  sem_ideb_em: "Sem IDEB EM 2025",
};

/** @type {Readonly<Record<string, string>>} */
const REDE_PLURAL_LABELS = {
  federal: "federais",
  estadual: "estaduais",
  municipal: "municipais",
  privada: "privadas",
};

/** @type {Readonly<Record<string, string>>} */
const UF_PREP = {
  AC: "do AC",
  AL: "de AL",
  AM: "do AM",
  AP: "do AP",
  BA: "da BA",
  CE: "do CE",
  DF: "do DF",
  ES: "do ES",
  GO: "de GO",
  MA: "do MA",
  MG: "de MG",
  MS: "do MS",
  MT: "do MT",
  PA: "do PA",
  PB: "da PB",
  PE: "de PE",
  PI: "do PI",
  PR: "do PR",
  RJ: "do RJ",
  RN: "do RN",
  RO: "de RO",
  RR: "de RR",
  RS: "do RS",
  SC: "de SC",
  SE: "de SE",
  SP: "de SP",
  TO: "do TO",
};

export const NOTA_METODOLOGICA_RED_ZEROS =
  "Redação inclui notas zero e em branco dos estudantes presentes nas 4 provas objetivas " +
  "(exibida apenas quando há ao menos 10 redações válidas).";

export const AVISO_LGPD_ENEM_ESCOLAS =
  "Nos microdados do ENEM 2024\u20132025, os resultados por código INEP da escola (CO_ESCOLA) " +
  "não são vinculados ao questionário socioeconômico individual dos participantes " +
  "(desacoplamento LGPD/INEP).";

const ESCOLAS_SHARD_CACHE_NAME = "estudante-br-escolas-shards-v1";
/** @type {Map<string, Record<string, any>>} */
const _ufMemoryCache = new Map();

/**
 * @param {unknown} value
 * @returns {value is Record<string, unknown>}
 */
function isPlainObject(value) {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

/**
 * @param {unknown} value
 * @returns {value is number}
 */
function isStrictInt(value) {
  return Number.isSafeInteger(value);
}

/**
 * @param {readonly number[]} values
 * @returns {number}
 */
function medianIntHalfUp(values) {
  if (!Array.isArray(values) || values.length === 0) {
    throw new Error("Não é possível calcular mediana de lista vazia.");
  }
  const ordered = [...values].sort((a, b) => a - b);
  const count = ordered.length;
  const mid = Math.floor(count / 2);
  if (count % 2 === 1) {
    return ordered[mid];
  }
  return Number(divHalfUpBigInt(BigInt(ordered[mid - 1] + ordered[mid]), 2n));
}

/**
 * @param {number} value
 * @returns {string}
 */
function formatSignedDelta(value) {
  if (value > 0) return `+${value} pts`;
  if (value < 0) return `\u2212${Math.abs(value)} pts`;
  return "= 0 pts";
}

/**
 * @param {string} a
 * @param {string} b
 * @returns {number}
 */
function compareAscii(a, b) {
  return a < b ? -1 : a > b ? 1 : 0;
}

/**
 * Classifica o IDEB EM 2025 em faixa determinística para comparação entre pares.
 * @param {number | null | undefined} idebEm2025
 * @returns {"ate_3_9" | "4_0_a_4_9" | "5_0_a_5_9" | "6_0_ou_mais" | "sem_ideb_em"}
 */
export function classificarFaixaIdebEm(idebEm2025) {
  if (idebEm2025 === null || idebEm2025 === undefined) {
    return "sem_ideb_em";
  }
  if (
    typeof idebEm2025 !== "number" ||
    !Number.isFinite(idebEm2025) ||
    idebEm2025 <= 0 ||
    idebEm2025 > 10
  ) {
    throw new Error(`Valor de IDEB EM inválido: ${String(idebEm2025)}.`);
  }
  if (idebEm2025 < 4.0) return "ate_3_9";
  if (idebEm2025 < 5.0) return "4_0_a_4_9";
  if (idebEm2025 < 6.0) return "5_0_a_5_9";
  return "6_0_ou_mais";
}

/**
 * Calcula média simples das 4 medianas objetivas (CN, CH, LC, MT) com ROUND_HALF_UP exato.
 * @param {number} cnP50
 * @param {number} chP50
 * @param {number} lcP50
 * @param {number} mtP50
 * @returns {number}
 */
export function calcularMedia4Obj(cnP50, chP50, lcP50, mtP50) {
  const entries = [
    ["CN", cnP50],
    ["CH", chP50],
    ["LC", lcP50],
    ["MT", mtP50],
  ];
  for (const [name, val] of entries) {
    if (!isStrictInt(val) || val < 0 || val > 1000) {
      throw new Error(`Mediana inválida para ${name}: ${String(val)}.`);
    }
  }
  return Number(divHalfUpBigInt(BigInt(cnP50 + chP50 + lcP50 + mtP50), 4n));
}

/**
 * Decodifica e valida estritamente o payload `col_delta_p50_iqr_v1` de `shard.enem`.
 * @param {unknown} enemObj
 */
export function decodeEnemEscolasPayload(enemObj) {
  if (!isPlainObject(enemObj)) {
    throw new Error("Bloco 'enem' inválido: esperado objeto JSON.");
  }

  const keys = Object.keys(enemObj);
  const extraKeys = keys.filter((k) => !ALLOWED_ENEM_KEYS.has(k)).sort();
  if (extraKeys.length > 0) {
    throw new Error(`Chaves não permitidas em shard['enem']: ${extraKeys.join(", ")}.`);
  }
  const missingKeys = [...ALLOWED_ENEM_KEYS].filter((k) => !Object.prototype.hasOwnProperty.call(enemObj, k)).sort();
  if (missingKeys.length > 0) {
    throw new Error(`Chaves obrigatórias ausentes em shard['enem']: ${missingKeys.join(", ")}.`);
  }

  const fmt = enemObj.format;
  if (fmt !== ENEM_ESCOLAS_FORMAT) {
    throw new Error(`Formato ENEM inválido: ${String(fmt)} (esperado ${ENEM_ESCOLAS_FORMAT}).`);
  }

  const minN = enemObj.min_n;
  if (!isStrictInt(minN) || minN < MIN_ENEM_ESCOLA_N) {
    throw new Error(`Violação k-anonymity em shard['enem']: min_n=${String(minN)} < 10.`);
  }

  const areas = enemObj.areas;
  if (
    !Array.isArray(areas) ||
    areas.length !== ENEM_ESCOLAS_AREAS.length ||
    !ENEM_ESCOLAS_AREAS.every((area, idx) => areas[idx] === area)
  ) {
    throw new Error(
      `Áreas ENEM inválidas: ${String(areas)} (esperado ${ENEM_ESCOLAS_AREAS.join(",")}).`,
    );
  }

  if (enemObj.red_inclui_zeros !== true) {
    throw new Error(
      `Campo obrigatório 'red_inclui_zeros' deve ser true: ${String(enemObj.red_inclui_zeros)}.`,
    );
  }

  const anos = enemObj.anos;
  const yearKeys = isPlainObject(anos) ? Object.keys(anos) : [];
  if (!isPlainObject(anos) || yearKeys.length === 0) {
    throw new Error("Campo 'anos' ausente ou inválido em shard['enem'].");
  }

  const expectedCols = ENEM_ESCOLAS_AREAS.length * 3;
  /** @type {Record<string, Map<number, DecodedEnemSchoolRec>>} */
  const decodedAnos = {};

  for (const yearKey of [...yearKeys].sort()) {
    if (!ALLOWED_ENEM_YEARS_SET.has(yearKey)) {
      throw new Error(
        `Ano ENEM não permitido em shard['enem']: ${yearKey} (permitidos: ${ENEM_ESCOLAS_ALLOWED_YEARS.join(", ")}).`,
      );
    }
    const block = anos[yearKey];
    if (!isPlainObject(block)) {
      throw new Error(`Bloco ENEM inválido para o ano ${yearKey}.`);
    }
    const blockKeys = Object.keys(block);
    const blockExtra = blockKeys.filter((k) => !ALLOWED_ENEM_BLOCK_KEYS.has(k)).sort();
    if (blockExtra.length > 0) {
      throw new Error(
        `Chaves não permitidas em shard['enem'].anos['${yearKey}']: ${blockExtra.join(", ")}.`,
      );
    }
    const blockMissing = [...ALLOWED_ENEM_BLOCK_KEYS]
      .filter((k) => !Object.prototype.hasOwnProperty.call(block, k))
      .sort();
    if (blockMissing.length > 0) {
      throw new Error(
        `Chaves obrigatórias ausentes em shard['enem'].anos['${yearKey}']: ${blockMissing.join(", ")}.`,
      );
    }

    const eCol = block.e;
    const nCol = block.n;
    const cols = block.c;
    if (!Array.isArray(eCol) || !Array.isArray(nCol) || !Array.isArray(cols)) {
      throw new Error(`Colunas e/n/c inválidas em shard['enem'].anos['${yearKey}'].`);
    }
    const rowCount = eCol.length;
    if (rowCount === 0) {
      throw new Error(`Bloco vazio em shard['enem'].anos['${yearKey}'].`);
    }
    if (nCol.length !== rowCount) {
      throw new Error(
        `Tamanho divergente entre e (${rowCount}) e n (${nCol.length}) em ${yearKey}.`,
      );
    }
    if (cols.length !== expectedCols) {
      throw new Error(
        `Quantidade de colunas inválida em ${yearKey}.c: ${cols.length} (esperado ${expectedCols}).`,
      );
    }
    for (let cIdx = 0; cIdx < cols.length; cIdx += 1) {
      if (!Array.isArray(cols[cIdx]) || cols[cIdx].length !== rowCount) {
        throw new Error(`Coluna ${cIdx} com tamanho inválido em ${yearKey}.c.`);
      }
    }

    /** @type {Map<number, DecodedEnemSchoolRec>} */
    const yearRecords = new Map();
    let coAcc = 0;
    for (let idx = 0; idx < rowCount; idx += 1) {
      const delta = eCol[idx];
      if (!isStrictInt(delta) || delta <= 0) {
        throw new Error(`Delta de código escolar inválido em ${yearKey}[${idx}]: ${String(delta)}.`);
      }
      coAcc = idx === 0 ? delta : coAcc + delta;
      if (coAcc < 10_000_000 || coAcc > 99_999_999) {
        throw new Error(
          `Código INEP fora da faixa de 8 dígitos em ${yearKey}[${idx}]: ${coAcc}.`,
        );
      }

      const nVal = nCol[idx];
      if (!isStrictInt(nVal) || nVal < minN) {
        throw new Error(
          `Violação k-anonymity em ${yearKey}[${idx}] (escola ${coAcc}): n=${String(nVal)} < ${minN}.`,
        );
      }

      /** @type {DecodedEnemSchoolRec} */
      const rec = { n: nVal, CN: null, CH: null, LC: null, MT: null, RED: null };
      for (let areaIdx = 0; areaIdx < ENEM_ESCOLAS_AREAS.length; areaIdx += 1) {
        const areaName = ENEM_ESCOLAS_AREAS[areaIdx];
        const base = areaIdx * 3;
        const p50 = cols[base][idx];
        const lo = cols[base + 1][idx];
        const hi = cols[base + 2][idx];
        if (p50 === null && lo === null && hi === null) {
          if (areaIdx !== 4) {
            throw new Error(`Área objetiva ${areaName} ausente em ${yearKey}[${idx}] (escola ${coAcc}).`);
          }
          rec[areaName] = null;
          continue;
        }
        if (
          p50 === null ||
          p50 === undefined ||
          lo === null ||
          lo === undefined ||
          hi === null ||
          hi === undefined
        ) {
          throw new Error(
            `Tripla parcialmente nula em ${yearKey}[${idx}].${areaName}: p50=${String(p50)}, lo=${String(lo)}, hi=${String(hi)}.`,
          );
        }
        if (!isStrictInt(p50) || !isStrictInt(lo) || !isStrictInt(hi)) {
          throw new Error(
            `Valores não-inteiros em ${yearKey}[${idx}].${areaName}: p50=${String(p50)}, lo=${String(lo)}, hi=${String(hi)}.`,
          );
        }
        if (lo < 0 || hi < 0) {
          throw new Error(
            `Deltas IQR negativos em ${yearKey}[${idx}].${areaName}: lo=${lo}, hi=${hi}.`,
          );
        }
        const p25 = p50 - lo;
        const p75 = p50 + hi;
        if (p25 < 0 || p25 > p50 || p75 < p50 || p75 > 1000) {
          throw new Error(
            `Faixa IQR inválida em ${yearKey}[${idx}].${areaName}: p25=${p25}, p50=${p50}, p75=${p75}.`,
          );
        }
        rec[areaName] = /** @type {EnemIqrTuple} */ ([p25, p50, p75]);
      }

      yearRecords.set(coAcc, rec);
    }

    decodedAnos[yearKey] = yearRecords;
  }

  return {
    format: ENEM_ESCOLAS_FORMAT,
    min_n: minN,
    areas: [...ENEM_ESCOLAS_AREAS],
    red_inclui_zeros: true,
    anos: decodedAnos,
  };
}

/**
 * @param {string} uf
 * @param {string} rede
 * @param {string} faixaIdebEm
 * @returns {string}
 */
function formatPeerGroupLabel(uf, rede, faixaIdebEm) {
  let redePlural = REDE_PLURAL_LABELS[rede] || "privadas";
  if (uf === "DF" && rede === "estadual") {
    redePlural = "estaduais/distritais";
  }
  const prepUf = UF_PREP[uf] || `de ${uf}`;
  if (faixaIdebEm === "sem_ideb_em") {
    return `escolas ${redePlural} ${prepUf} sem IDEB EM 2025 divulgado`;
  }
  return `escolas ${redePlural} ${prepUf} na faixa ${FAIXA_IDEB_EM_LABELS[faixaIdebEm]}`;
}

/**
 * @param {DecodedEnemSchoolRec} rawRec
 * @returns {EnemAnoObj}
 */
function buildEnemAnoObj(rawRec) {
  const cnT = rawRec.CN;
  const chT = rawRec.CH;
  const lcT = rawRec.LC;
  const mtT = rawRec.MT;
  const redT = rawRec.RED;
  if (cnT === null || chT === null || lcT === null || mtT === null) {
    throw new Error("Áreas objetivas obrigatórias ausentes no registro ENEM da escola.");
  }
  return {
    n: rawRec.n,
    cn: { p25: cnT[0], p50: cnT[1], p75: cnT[2] },
    ch: { p25: chT[0], p50: chT[1], p75: chT[2] },
    lc: { p25: lcT[0], p50: lcT[1], p75: lcT[2] },
    mt: { p25: mtT[0], p50: mtT[1], p75: mtT[2] },
    red: redT !== null ? { p25: redT[0], p50: redT[1], p75: redT[2] } : null,
    media_4obj: calcularMedia4Obj(cnT[1], chT[1], lcT[1], mtT[1]),
  };
}

/**
 * @param {Record<string, EnemAnoObj>} enemAnosMap
 * @returns {EnemTendenciaObj | null}
 */
function computeTendencia(enemAnosMap) {
  const y24 = enemAnosMap["2024"];
  const y25 = enemAnosMap["2025"];
  if (!y24 || !y25) return null;
  const deltaRed = y24.red !== null && y25.red !== null ? y25.red.p50 - y24.red.p50 : null;
  return {
    n_2024: y24.n,
    n_2025: y25.n,
    media_4obj_2024: y24.media_4obj,
    media_4obj_2025: y25.media_4obj,
    delta_media_4obj: y25.media_4obj - y24.media_4obj,
    delta_cn: y25.cn.p50 - y24.cn.p50,
    delta_ch: y25.ch.p50 - y24.ch.p50,
    delta_lc: y25.lc.p50 - y24.lc.p50,
    delta_mt: y25.mt.p50 - y24.mt.p50,
    delta_red: deltaRed,
  };
}

/**
 * Agrupa todas as escolas da UF com ENEM em (ano, uf, rede, faixa_ideb_em).
 * A mediana do grupo inclui a própria escola; grupos com menos de MIN_PEER_GROUP_ESCOLAS
 * escolas ficam marcados como "pares_insuficientes".
 * @param {readonly any[]} rows
 * @param {string} shardUf
 * @param {Record<string, Map<number, DecodedEnemSchoolRec>>} decodedAnos
 * @returns {Map<string, PeerBenchmark>}
 */
function buildPeerBenchmarks(rows, shardUf, decodedAnos) {
  /** @type {Map<string, { media_4obj: number[], CN: number[], CH: number[], LC: number[], MT: number[], RED: number[] }>} */
  const groups = new Map();
  const yearKeys = Object.keys(decodedAnos);

  for (const row of rows) {
    if (!Array.isArray(row) || row.length < 10) continue;
    const coEnt = Number(row[0]);
    /** @type {Array<[string, DecodedEnemSchoolRec]>} */
    const presentRecs = [];
    for (const yearKey of yearKeys) {
      const rawRec = decodedAnos[yearKey].get(coEnt);
      if (rawRec) {
        presentRecs.push([yearKey, rawRec]);
      }
    }
    if (presentRecs.length === 0) continue;
    const rede = REDE_BY_CODE[Number(row[4])] || "privada";
    const ideb = row[9];
    const idebEm2025 = Array.isArray(ideb) && ideb.length > 4 ? ideb[4] : null;
    const faixa = classificarFaixaIdebEm(idebEm2025);

    for (const [yearKey, rawRec] of presentRecs) {
      if (rawRec.CN === null || rawRec.CH === null || rawRec.LC === null || rawRec.MT === null) {
        throw new Error("Áreas objetivas obrigatórias ausentes no registro ENEM da escola.");
      }
      const gKey = `${yearKey}|${shardUf}|${rede}|${faixa}`;
      let bucket = groups.get(gKey);
      if (!bucket) {
        bucket = { media_4obj: [], CN: [], CH: [], LC: [], MT: [], RED: [] };
        groups.set(gKey, bucket);
      }
      const cnP50 = rawRec.CN[1];
      const chP50 = rawRec.CH[1];
      const lcP50 = rawRec.LC[1];
      const mtP50 = rawRec.MT[1];
      bucket.media_4obj.push(calcularMedia4Obj(cnP50, chP50, lcP50, mtP50));
      bucket.CN.push(cnP50);
      bucket.CH.push(chP50);
      bucket.LC.push(lcP50);
      bucket.MT.push(mtP50);
      if (rawRec.RED !== null) {
        bucket.RED.push(rawRec.RED[1]);
      }
    }
  }

  /** @type {Map<string, PeerBenchmark>} */
  const benchmarks = new Map();
  for (const [gKey, bucket] of groups.entries()) {
    const peerCount = bucket.media_4obj.length;
    if (peerCount < MIN_PEER_GROUP_ESCOLAS) {
      benchmarks.set(gKey, {
        status: "pares_insuficientes",
        peer_count: peerCount,
        mediana_media_4obj: null,
        mediana_por_area: {},
      });
      continue;
    }
    const medianaPorArea = {
      CN: medianIntHalfUp(bucket.CN),
      CH: medianIntHalfUp(bucket.CH),
      LC: medianIntHalfUp(bucket.LC),
      MT: medianIntHalfUp(bucket.MT),
      RED: bucket.RED.length >= MIN_PEER_GROUP_ESCOLAS ? medianIntHalfUp(bucket.RED) : null,
    };
    benchmarks.set(gKey, {
      status: "ok",
      peer_count: peerCount,
      mediana_media_4obj: medianIntHalfUp(bucket.media_4obj),
      mediana_por_area: medianaPorArea,
    });
  }
  return benchmarks;
}

/**
 * @param {string} yearKey
 * @param {string} uf
 * @param {string} rede
 * @param {string} faixaIdebEm
 * @param {EnemAnoObj} enemAno
 * @param {PeerBenchmark | null} benchmark
 */
function buildDeltaParesObj(yearKey, uf, rede, faixaIdebEm, enemAno, benchmark) {
  const groupLabel = formatPeerGroupLabel(uf, rede, faixaIdebEm);
  const faixaLabel = FAIXA_IDEB_EM_LABELS[faixaIdebEm];
  if (!benchmark || benchmark.status !== "ok") {
    const peerCount = benchmark ? benchmark.peer_count : 0;
    const resumoInsuf =
      peerCount === 1
        ? `Grupo de pares insuficiente (apenas 1 unidade entre as ${groupLabel}; mínimo exigido: ${MIN_PEER_GROUP_ESCOLAS}, ENEM ${yearKey}).`
        : `Grupo de pares insuficiente (${peerCount} ${groupLabel}; mínimo exigido: ${MIN_PEER_GROUP_ESCOLAS}, ENEM ${yearKey}).`;
    return {
      status: "pares_insuficientes",
      ano_referencia: yearKey,
      uf,
      rede,
      faixa_ideb_em: faixaIdebEm,
      faixa_ideb_label: faixaLabel,
      peer_count: peerCount,
      min_pares_exigido: MIN_PEER_GROUP_ESCOLAS,
      escola_media_4obj: enemAno.media_4obj,
      mediana_pares_media_4obj: null,
      delta_media_4obj: null,
      direcao: null,
      mediana_pares_por_area: {},
      delta_por_area: {},
      resumo: resumoInsuf,
    };
  }

  const med4 = benchmark.mediana_media_4obj;
  const peerCount = benchmark.peer_count;
  const delta4 = enemAno.media_4obj - med4;
  const medAreas = { ...benchmark.mediana_por_area };
  /** @type {Record<EnemAreaKey, number | null>} */
  const schoolP50 = {
    CN: enemAno.cn.p50,
    CH: enemAno.ch.p50,
    LC: enemAno.lc.p50,
    MT: enemAno.mt.p50,
    RED: enemAno.red !== null ? enemAno.red.p50 : null,
  };
  /** @type {Record<string, number | null>} */
  const deltaAreas = {};
  for (const area of ENEM_ESCOLAS_AREAS) {
    const sVal = schoolP50[area];
    const bVal = Object.prototype.hasOwnProperty.call(medAreas, area) ? medAreas[area] : null;
    deltaAreas[area] = sVal !== null && bVal !== null ? sVal - bVal : null;
  }

  let direcao;
  let resumo;
  if (delta4 > 0) {
    direcao = "acima";
    resumo = `${formatSignedDelta(delta4)} acima da mediana das ${groupLabel} (grupo de ${peerCount} escolas, ENEM ${yearKey})`;
  } else if (delta4 < 0) {
    direcao = "abaixo";
    resumo = `${formatSignedDelta(delta4)} abaixo da mediana das ${groupLabel} (grupo de ${peerCount} escolas, ENEM ${yearKey})`;
  } else {
    direcao = "na_mediana";
    resumo = `= 0 pts (na mediana das ${groupLabel}; grupo de ${peerCount} escolas, ENEM ${yearKey})`;
  }

  return {
    status: "ok",
    ano_referencia: yearKey,
    uf,
    rede,
    faixa_ideb_em: faixaIdebEm,
    faixa_ideb_label: faixaLabel,
    peer_count: peerCount,
    min_pares_exigido: MIN_PEER_GROUP_ESCOLAS,
    escola_media_4obj: enemAno.media_4obj,
    mediana_pares_media_4obj: med4,
    delta_media_4obj: delta4,
    direcao,
    mediana_pares_por_area: medAreas,
    delta_por_area: deltaAreas,
    resumo,
  };
}

/**
 * @param {number} mask
 * @returns {string[]}
 */
function decodeEtapas(mask) {
  /** @type {string[]} */
  const out = [];
  for (const [, bit, label] of ETAPA_BIT_LABELS) {
    if ((mask & bit) !== 0) out.push(label);
  }
  return out;
}

/**
 * @param {number} mask
 * @returns {string[]}
 */
function decodeRecursos(mask) {
  /** @type {string[]} */
  const out = [];
  for (const [bit, label] of RECURSO_BIT_LABELS) {
    if ((mask & bit) !== 0) out.push(label);
  }
  return out;
}

/**
 * @param {unknown} ideb
 * @returns {number | null}
 */
function extractIdebMax2025(ideb) {
  if (!Array.isArray(ideb) || ideb.length === 0) return null;
  /** @type {number | null} */
  let best = null;
  for (const idx of [0, 2, 4]) {
    const val = idx < ideb.length ? ideb[idx] : null;
    if (val !== null && val !== undefined && Number.isFinite(val)) {
      if (best === null || val > best) best = val;
    }
  }
  return best;
}

/**
 * @param {Uint8Array} uint8Bytes
 * @returns {Promise<string>}
 */
export async function computeSha256Hex(uint8Bytes) {
  if (!globalThis.crypto?.subtle) {
    throw new Error("Web Crypto SubtleCrypto indisponível para verificação SHA-256.");
  }
  const digest = await globalThis.crypto.subtle.digest(
    "SHA-256",
    /** @type {BufferSource} */ (uint8Bytes),
  );
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

/**
 * @param {EscolasManifestEntry} entry
 * @param {string} releaseTag
 * @param {LoadEscolasOptions} [options]
 * @returns {string[]}
 */
function _buildShardCandidateUrls(entry, releaseTag, options = {}) {
  if (Array.isArray(options.urls) && options.urls.length > 0) {
    return options.urls;
  }
  /** @type {string[]} */
  const urls = [];
  if (options.baseUrl) {
    const base = String(options.baseUrl).replace(/\/$/, "");
    urls.push(`${base}/${entry.filename}`);
  } else {
    try {
      urls.push(new URL(`../data/escolas/${entry.filename}`, import.meta.url).href);
    } catch {
      urls.push(`./data/escolas/${entry.filename}`);
    }
  }
  if (options.allowExternalFallback) {
    const repo = options.repo || "vstiago/estudante-br";
    urls.push(`https://github.com/${repo}/releases/download/${releaseTag}/${entry.filename}`);
  }
  return urls;
}

/**
 * @param {unknown} uf
 * @param {Record<string, any> | null | undefined} manifest
 * @returns {Promise<boolean>}
 */
export async function isEscolasUfCached(uf, manifest) {
  const ufCode = String(uf || "").trim().toUpperCase();
  const entry = manifest?.ufs?.[ufCode];
  if (!entry) return false;
  if (_ufMemoryCache.has(`${ufCode}:${entry.sha256}`)) return true;
  if (typeof caches === "undefined") return false;
  try {
    const cache = await caches.open(ESCOLAS_SHARD_CACHE_NAME);
    const keyUrl = new URL(`../data/escolas/${entry.filename}?sha=${entry.sha256}`, import.meta.url).href;
    const hit = await cache.match(keyUrl);
    return Boolean(hit);
  } catch {
    return false;
  }
}

/**
 * @param {unknown} uf
 * @param {Record<string, any>} manifest
 * @param {LoadEscolasOptions} [options]
 */
export async function loadEscolasUf(uf, manifest, options = {}) {
  const ufCode = String(uf || "").trim().toUpperCase();
  if (!/^[A-Z]{2}$/.test(ufCode)) {
    throw new Error(`UF inválida para consulta de escolas: ${uf}`);
  }
  const entry = manifest?.ufs?.[ufCode];
  if (!entry) {
    throw new Error(`UF '${ufCode}' não encontrada no manifesto nacional de escolas.`);
  }

  const memKey = `${ufCode}:${entry.sha256}`;
  if (_ufMemoryCache.has(memKey)) {
    return {
      shardData: _ufMemoryCache.get(memKey),
      entry,
      origem: "memoria",
    };
  }

  const releaseTag = options.releaseTag || manifest.release_tag || "data-escolas-2025";
  /** @type {Cache | null} */
  let cacheHandle = null;
  /** @type {string | null} */
  let cacheKeyUrl = null;
  if (typeof caches !== "undefined") {
    try {
      cacheHandle = await caches.open(ESCOLAS_SHARD_CACHE_NAME);
      cacheKeyUrl = new URL(
        `../data/escolas/${entry.filename}?sha=${entry.sha256}`,
        import.meta.url,
      ).href;
      const cachedResp = await cacheHandle.match(cacheKeyUrl);
      if (cachedResp) {
        const cachedBytes = new Uint8Array(await cachedResp.arrayBuffer());
        const cachedSha = await computeSha256Hex(cachedBytes);
        if (cachedSha === entry.sha256) {
          const parsed = await decompressCatalogBytes(cachedBytes);
          _ufMemoryCache.set(memKey, parsed);
          return {
            shardData: parsed,
            entry,
            origem: "cache-offline-sha256",
          };
        }
        await cacheHandle.delete(cacheKeyUrl);
      }
    } catch {
      cacheHandle = null;
    }
  }

  const candidateUrls = _buildShardCandidateUrls(entry, releaseTag, options);
  /** @type {unknown} */
  let lastError = null;
  for (const url of candidateUrls) {
    try {
      const resp = await fetch(url);
      if (!resp.ok) {
        lastError = new Error(`HTTP ${resp.status} em ${url}`);
        continue;
      }
      const rawBuf = await resp.arrayBuffer();
      const rawBytes = new Uint8Array(rawBuf);
      const actualSha = await computeSha256Hex(rawBytes);
      if (actualSha !== entry.sha256) {
        lastError = new Error(
          `SHA-256 do shard ${ufCode} inválido (${actualSha.slice(0, 12)} != ${entry.sha256.slice(0, 12)}).`,
        );
        continue;
      }
      const shardData = await decompressCatalogBytes(rawBytes);
      _ufMemoryCache.set(memKey, shardData);
      if (cacheHandle && cacheKeyUrl) {
        try {
          await cacheHandle.put(
            cacheKeyUrl,
            new Response(/** @type {BodyInit} */ (rawBytes), {
              headers: { "Content-Type": "application/gzip" },
            }),
          );
        } catch {
          // Armazenamento persistente opcional.
        }
      }
      return {
        shardData,
        entry,
        origem: url.includes("github.com") ? `release:${releaseTag}` : "pwa-shard-sha256",
      };
    } catch (err) {
      lastError = err;
    }
  }

  throw lastError || new Error(`Não foi possível baixar o shard de escolas de ${ufCode}.`);
}

/**
 * @param {Record<string, any>} entrada
 * @param {Record<string, any>} shardData
 * @param {Record<string, any> | null} [ufEntry]
 * @param {Record<string, any>} [meta]
 */
export function buscarEscolasBasica(entrada, shardData, ufEntry = null, meta = {}) {
  const ufTarget = String(entrada.uf || "").trim().toUpperCase();
  if (!/^[A-Z]{2}$/.test(ufTarget)) {
    throw new Error("Informe uma sigla de UF válida com 2 letras (ex.: DF, SP, MG).");
  }
  const shardUf = String(shardData.uf || ufTarget).trim().toUpperCase();
  if (shardUf !== ufTarget) {
    throw new Error(`Shard carregado (${shardUf}) diverge da UF solicitada (${ufTarget}).`);
  }

  const tables = shardData.tables || {};
  const tMuns = tables.municipios || [];
  const tBairros = tables.bairros || [];
  const rows = shardData.escolas || [];

  const hasEnem = Object.prototype.hasOwnProperty.call(shardData, "enem");
  const decodedEnem = hasEnem ? decodeEnemEscolasPayload(shardData.enem) : null;
  /** @type {Record<string, Map<number, DecodedEnemSchoolRec>>} */
  const decodedAnos = decodedEnem ? decodedEnem.anos : {};
  const enemAnosDisponiveis = Object.keys(decodedAnos).sort();
  const enemMinN = decodedEnem ? decodedEnem.min_n : MIN_ENEM_ESCOLA_N;
  const enemRedZeros = decodedEnem ? decodedEnem.red_inclui_zeros : false;
  /** @type {Map<string, PeerBenchmark>} */
  const peerBenchmarks = decodedEnem ? buildPeerBenchmarks(rows, shardUf, decodedAnos) : new Map();

  const munFold = entrada.municipio_busca ? foldText(entrada.municipio_busca) : null;
  /** @type {Set<number> | null} */
  const munIdxSet = munFold !== null ? new Set() : null;
  if (munIdxSet && munFold !== null) {
    const targetMun = munFold;
    tMuns.forEach((/** @type {unknown} */ m, /** @type {number} */ idx) => {
      if (foldText(m).includes(targetMun)) munIdxSet.add(idx);
    });
  }

  const termoFold = entrada.termo_busca ? foldText(entrada.termo_busca) : null;
  /** @type {Set<number> | null} */
  const bairroIdxSet = termoFold !== null ? new Set() : null;
  if (bairroIdxSet && termoFold !== null) {
    const targetTermo = termoFold;
    tBairros.forEach((/** @type {unknown} */ b, /** @type {number} */ idx) => {
      if (foldText(b).includes(targetTermo)) bairroIdxSet.add(idx);
    });
  }

  const redeFiltro = entrada.rede || "todas";
  const redeTarget = redeFiltro !== "todas" ? (CODE_BY_REDE[redeFiltro] ?? null) : null;

  const etapaFiltro = entrada.etapa || "todas";
  const etapaBit = etapaFiltro !== "todas" ? (ETAPA_MASK_BY_KEY[etapaFiltro] ?? null) : null;

  const locFiltro = entrada.localizacao || "todas";
  const locTarget = locFiltro !== "todas" ? (CODE_BY_LOC[locFiltro] ?? null) : null;

  let requiredRecBits = 0;
  if (entrada.apenas_aee) requiredRecBits |= BIT_AEE;
  if (entrada.apenas_acessibilidade) requiredRecBits |= BIT_ACESSIBILIDADE;
  if (entrada.apenas_biblioteca) requiredRecBits |= BIT_BIBLIOTECA;
  if (entrada.apenas_internet_alunos) requiredRecBits |= BIT_INTERNET;
  if (entrada.apenas_quadra) requiredRecBits |= BIT_QUADRA;

  const apenasPsico = Boolean(entrada.apenas_apoio_psicossocial);
  const apenasComIdeb = Boolean(entrada.apenas_com_ideb);
  const ordenarPor = entrada.ordenar_por || "relevancia";
  const limite = Math.max(1, Math.min(100, Number(entrada.limite || 20)));

  /** @type {Array<{ row: any[], coEnt: number, rawName: string, foldedName: string, bairroVal: any, qtMat: number, ideb: any, max2025: number | null }>} */
  const matched = [];
  for (const row of rows) {
    if (!Array.isArray(row) || row.length < 10) continue;
    if (redeTarget !== null && Number(row[4]) !== redeTarget) continue;
    if (locTarget !== null && Number(row[5]) !== locTarget) continue;
    const munIdx = Number(row[2]);
    if (munIdxSet && !munIdxSet.has(munIdx)) continue;
    const etapasMask = Number(row[6]);
    if (etapaBit !== null && (etapasMask & etapaBit) === 0) continue;
    const recMask = Number(row[7]);
    if (requiredRecBits !== 0 && (recMask & requiredRecBits) !== requiredRecBits) continue;
    if (apenasPsico && (recMask & (BIT_PSICOLOGO | BIT_ASSIST_SOCIAL)) === 0) continue;

    const ideb = row[9];
    if (apenasComIdeb && (ideb === null || ideb === undefined)) continue;

    const coEnt = Number(row[0]);
    const nomeEscola = String(row[1]);
    const bairroIdx = Number(row[3]);
    if (termoFold !== null) {
      const inNome = foldText(nomeEscola).includes(termoFold);
      const inCod = String(coEnt).includes(termoFold);
      const inBairro = bairroIdx >= 0 && bairroIdxSet !== null && bairroIdxSet.has(bairroIdx);
      if (!inNome && !inCod && !inBairro) continue;
    }

    const bairroVal = bairroIdx >= 0 && bairroIdx < tBairros.length ? tBairros[bairroIdx] : null;
    const max2025 = extractIdebMax2025(ideb);
    matched.push({
      row,
      coEnt,
      rawName: nomeEscola,
      foldedName: foldText(nomeEscola),
      bairroVal,
      qtMat: Number(row[8]),
      ideb,
      max2025,
    });
  }

  matched.sort((a, b) => {
    if (ordenarPor === "ideb_em") {
      const va = a.ideb && a.ideb.length > 4 && a.ideb[4] !== null ? Number(a.ideb[4]) : -1;
      const vb = b.ideb && b.ideb.length > 4 && b.ideb[4] !== null ? Number(b.ideb[4]) : -1;
      if (va !== vb) return vb - va;
      if (a.qtMat !== b.qtMat) return b.qtMat - a.qtMat;
    } else if (ordenarPor === "ideb_af") {
      const va = a.ideb && a.ideb.length > 2 && a.ideb[2] !== null ? Number(a.ideb[2]) : -1;
      const vb = b.ideb && b.ideb.length > 2 && b.ideb[2] !== null ? Number(b.ideb[2]) : -1;
      if (va !== vb) return vb - va;
      if (a.qtMat !== b.qtMat) return b.qtMat - a.qtMat;
    } else if (ordenarPor === "ideb_ai") {
      const va = a.ideb && a.ideb.length > 0 && a.ideb[0] !== null ? Number(a.ideb[0]) : -1;
      const vb = b.ideb && b.ideb.length > 0 && b.ideb[0] !== null ? Number(b.ideb[0]) : -1;
      if (va !== vb) return vb - va;
      if (a.qtMat !== b.qtMat) return b.qtMat - a.qtMat;
    } else if (ordenarPor === "matriculas") {
      if (a.qtMat !== b.qtMat) return b.qtMat - a.qtMat;
    } else if (ordenarPor !== "nome") {
      const va = a.max2025 !== null ? Number(a.max2025) : -1;
      const vb = b.max2025 !== null ? Number(b.max2025) : -1;
      if (va !== vb) return vb - va;
      if (a.qtMat !== b.qtMat) return b.qtMat - a.qtMat;
    }
    const fCmp = compareAscii(a.foldedName, b.foldedName);
    if (fCmp !== 0) return fCmp;
    const rCmp = compareAscii(a.rawName, b.rawName);
    if (rCmp !== 0) return rCmp;
    return a.coEnt - b.coEnt;
  });

  const escolas = matched.slice(0, limite).map((item) => {
    const { row, bairroVal, max2025, ideb, coEnt } = item;
    const rede = REDE_BY_CODE[Number(row[4])] || "privada";
    const etapasMask = Number(row[6]);
    const idebEm2025 = Array.isArray(ideb) && ideb.length > 4 ? ideb[4] : null;
    const faixaIdebEm = classificarFaixaIdebEm(idebEm2025);

    let enemStatus = "sem_dados_enem_no_shard";
    /** @type {Record<string, EnemAnoObj>} */
    const enemAnosMap = {};
    /** @type {EnemTendenciaObj | null} */
    let enemTendencia = null;
    /** @type {Record<string, any> | null} */
    let enemDeltaPares = null;
    /** @type {Record<string, Record<string, any>>} */
    const enemDeltaPorAno = {};

    if (decodedEnem !== null) {
      /** @type {string[]} */
      const presentYears = [];
      for (const yearKey of enemAnosDisponiveis) {
        const rawRec = decodedAnos[yearKey].get(coEnt);
        if (rawRec) {
          const enemAnoObj = buildEnemAnoObj(rawRec);
          enemAnosMap[yearKey] = enemAnoObj;
          const bench = peerBenchmarks.get(`${yearKey}|${shardUf}|${rede}|${faixaIdebEm}`) || null;
          enemDeltaPorAno[yearKey] = buildDeltaParesObj(
            yearKey,
            shardUf,
            rede,
            faixaIdebEm,
            enemAnoObj,
            bench,
          );
          presentYears.push(yearKey);
        }
      }
      if (presentYears.length > 0) {
        enemStatus = "disponivel";
        enemTendencia = computeTendencia(enemAnosMap);
        const latestYear = presentYears[presentYears.length - 1];
        enemDeltaPares = enemDeltaPorAno[latestYear];
      } else if ((etapasMask & BIT_MED) === 0) {
        enemStatus = "sem_ensino_medio";
      } else {
        enemStatus = "amostra_insuficiente";
      }
    }

    return {
      co_entidade: coEnt,
      escola: String(row[1]),
      municipio: tMuns[Number(row[2])],
      bairro: bairroVal,
      uf: shardUf,
      rede,
      localizacao: LOC_BY_CODE[Number(row[5])] || "urbana",
      etapas: decodeEtapas(etapasMask),
      recursos: decodeRecursos(Number(row[7])),
      matriculas_basica: Number(row[8]),
      ideb_ai_2025: ideb && ideb.length > 0 ? ideb[0] : null,
      ideb_ai_2023: ideb && ideb.length > 1 ? ideb[1] : null,
      ideb_af_2025: ideb && ideb.length > 2 ? ideb[2] : null,
      ideb_af_2023: ideb && ideb.length > 3 ? ideb[3] : null,
      ideb_em_2025: idebEm2025,
      ideb_em_2023: ideb && ideb.length > 5 ? ideb[5] : null,
      ideb_melhor_2025: max2025,
      possui_ideb: ideb !== null && ideb !== undefined,
      faixa_ideb_em: faixaIdebEm,
      enem_status: enemStatus,
      enem_red_inclui_zeros: decodedEnem !== null ? true : null,
      enem_anos: enemAnosMap,
      enem_tendencia_2024_2025: enemTendencia,
      enem_delta_pares: enemDeltaPares,
      enem_delta_pares_por_ano: enemDeltaPorAno,
    };
  });

  const totalComIdeb = matched.filter((item) => item.ideb !== null && item.ideb !== undefined).length;
  let totalComEnem = 0;
  if (decodedEnem !== null) {
    /** @type {Set<number>} */
    const allEnemIds = new Set();
    for (const yearKey of enemAnosDisponiveis) {
      for (const coEnt of decodedAnos[yearKey].keys()) {
        allEnemIds.add(coEnt);
      }
    }
    totalComEnem = matched.filter((item) => allEnemIds.has(item.coEnt)).length;
  }

  /** @type {string[]} */
  const alertas = [];
  if (escolas.length === 0) {
    alertas.push(`Nenhuma escola encontrada em ${shardUf} para os filtros informados.`);
  }
  if (decodedEnem !== null) {
    alertas.push(AVISO_LGPD_ENEM_ESCOLAS);
    if (enemRedZeros) {
      alertas.push(NOTA_METODOLOGICA_RED_ZEROS);
    }
  }

  return {
    uf: shardUf,
    origem_catalogo: meta.origem || "shard-local",
    sha256_shard: ufEntry?.sha256 || "",
    ano_censo: Number(shardData.ano_censo || 2024),
    ano_ideb: Number(shardData.ano_ideb || 2025),
    total_escolas_uf: rows.length,
    total_escolas_filtradas: matched.length,
    total_com_ideb: totalComIdeb,
    enem_disponivel_no_shard: decodedEnem !== null,
    enem_anos_disponiveis: enemAnosDisponiveis,
    enem_min_n: enemMinN,
    enem_red_inclui_zeros: enemRedZeros,
    total_com_enem: totalComEnem,
    escolas,
    alertas,
    aviso_legal: AVISO_LEGAL_CATALOGOS,
  };
}
