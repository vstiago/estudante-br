// @ts-check
/**
 * Consulta determinística de percentis reais ENEM (ECDF nacional e por UF, 2023-2025).
 * Paridade 100% com src/estudante_br/estudo/tri_percentis.py.
 */

import { loadVerifiedCatalogArtifact } from "./catalog-verified.js";
import { parseBigScaled } from "./money.js";

const SCALE = 8;
const SCALE_MULT = 10n ** BigInt(SCALE);
const MIN_GROUP_N = 10;

export const VALID_PROVAS = Object.freeze(["LC", "CH", "CN", "MT", "RED", "MEDIA_5"]);
export const VALID_ANOS = Object.freeze([2023, 2024, 2025]);
export const VALID_UFS = Object.freeze([
  "AC", "AL", "AM", "AP", "BA", "CE", "DF", "ES", "GO",
  "MA", "MG", "MS", "MT", "PA", "PB", "PE", "PI", "PR",
  "RJ", "RN", "RO", "RR", "RS", "SC", "SE", "SP", "TO",
]);

/** @type {Map<string, Promise<any>>} */
const _cachedPercentisByUrl = new Map();

/**
 * Descomprime bytes gzip (ou JSON UTF-8 puro) da tabela de percentis ENEM.
 * @param {Uint8Array} uint8Array
 * @returns {Promise<any>}
 */
export async function decompressEnemPercentisBytes(uint8Array) {
  if (uint8Array.length >= 2 && uint8Array[0] === 0x1f && uint8Array[1] === 0x8b) {
    if (typeof DecompressionStream !== "function") {
      throw new Error(
        "Seu navegador não suporta DecompressionStream('gzip') para ler os percentis ENEM offline.",
      );
    }
    const stream = new Blob([/** @type {BlobPart} */ (uint8Array)])
      .stream()
      .pipeThrough(new DecompressionStream("gzip"));
    const jsonText = await new Response(stream).text();
    return JSON.parse(jsonText);
  }
  const text = new TextDecoder("utf-8").decode(uint8Array);
  return JSON.parse(text);
}

/**
 * Carrega e memoriza `./data/enem-percentis.json.gz` verificando SHA-256 e tamanho antes do gunzip.
 * @param {string} [url]
 * @param {{ manifestUrl?: string, sha256?: string, sizeBytes?: number, fetchImpl?: typeof globalThis.fetch }} [options]
 * @returns {Promise<any>}
 */
export async function loadEnemPercentis(url = "./data/enem-percentis.json.gz", options = undefined) {
  if (options) {
    return loadVerifiedCatalogArtifact(url, {
      manifestFilename: "enem-manifest.json",
      selectIntegrity: (m) => ({
        sha256: m?.artefatos?.percentiles?.sha256,
        sizeBytes: m?.artefatos?.percentiles?.size_bytes_gzip,
      }),
      label: "percentis ENEM",
      manifestUrl: options.manifestUrl,
      sha256: options.sha256,
      sizeBytes: options.sizeBytes,
      fetchImpl: options.fetchImpl,
    });
  }
  let promise = _cachedPercentisByUrl.get(url);
  if (!promise) {
    promise = loadVerifiedCatalogArtifact(url, {
      manifestFilename: "enem-manifest.json",
      selectIntegrity: (m) => ({
        sha256: m?.artefatos?.percentiles?.sha256,
        sizeBytes: m?.artefatos?.percentiles?.size_bytes_gzip,
      }),
      label: "percentis ENEM",
    }).catch((err) => {
      if (_cachedPercentisByUrl.get(url) === promise) {
        _cachedPercentisByUrl.delete(url);
      }
      throw err;
    });
    _cachedPercentisByUrl.set(url, promise);
  }
  return promise;
}

/**
 * @param {bigint} val
 * @param {number} currentScale
 * @returns {{ bigQ2: bigint, num: number }}
 */
function roundScaledToQ2(val, currentScale) {
  const diff = currentScale - 2;
  const neg = val < 0n;
  const absVal = neg ? -val : val;
  let q;
  if (diff > 0) {
    const div = 10n ** BigInt(diff);
    q = absVal / div;
    if ((absVal % div) * 2n >= div) q += 1n;
  } else if (diff < 0) {
    q = absVal * 10n ** BigInt(-diff);
  } else {
    q = absVal;
  }
  const signed = neg ? -q : q;
  return { bigQ2: signed, num: Number(signed) / 100 };
}

/**
 * @param {bigint} num
 * @param {bigint} den
 * @returns {{ bigQ2: bigint, num: number }}
 */
function divScaledToQ2(num, den) {
  if (den === 0n) return { bigQ2: 0n, num: 0 };
  const neg = (num < 0n) !== (den < 0n);
  const absA = num < 0n ? -num : num;
  const absB = den < 0n ? -den : den;
  const scaled = absA * 100n;
  let q = scaled / absB;
  if ((scaled % absB) * 2n >= absB) q += 1n;
  const signed = neg ? -q : q;
  return { bigQ2: signed, num: Number(signed) / 100 };
}

/**
 * Converte número finito para BigInt escalado por 10^SCALE (SCALE = 8 casas decimais).
 * Valores em notação científica são normalizados com toFixed(SCALE + 2) antes do parse.
 * @param {unknown} val
 * @param {string} label
 * @returns {bigint}
 */
function toFiniteScaled(val, label) {
  if (typeof val !== "number" || !Number.isFinite(val)) {
    throw new Error(`${label} deve ser número finito.`);
  }
  const normalized = val === 0 ? "0" : String(val);
  const strVal = /[eE]/.test(normalized) ? val.toFixed(SCALE + 2) : normalized;
  return parseBigScaled(strVal, SCALE);
}

/**
 * @param {unknown} nota
 * @returns {{ scaled: bigint, q2: number }}
 */
function validateNota(nota) {
  if (typeof nota !== "number" || !Number.isFinite(nota)) {
    throw new Error("Nota deve ser número finito.");
  }
  if (nota < 0 || nota > 1000) {
    throw new Error("Nota deve estar entre 0 e 1000.");
  }
  const scaled = toFiniteScaled(nota, "Nota");
  return { scaled, q2: roundScaledToQ2(scaled, SCALE).num };
}

/**
 * @param {unknown} prova
 * @returns {string}
 */
function validateProva(prova) {
  if (typeof prova !== "string") {
    throw new Error(`Prova inválida. Use uma de ${VALID_PROVAS.join(", ")}.`);
  }
  const code = prova.trim().toUpperCase();
  if (!VALID_PROVAS.includes(code)) {
    throw new Error(`Prova inválida: '${code}'. Use uma de ${VALID_PROVAS.join(", ")}.`);
  }
  return code;
}

/**
 * @param {unknown} ano
 * @returns {number}
 */
function validateAno(ano) {
  if (typeof ano !== "number" || !Number.isInteger(ano) || !VALID_ANOS.includes(ano)) {
    throw new Error(`Ano inválido. Use um de ${VALID_ANOS.join(", ")}.`);
  }
  return ano;
}

/**
 * @param {unknown} uf
 * @returns {string}
 */
function validateUf(uf) {
  if (uf === null || uf === undefined) return "BR";
  if (typeof uf !== "string") {
    throw new Error("UF inválida. Use 'BR' ou sigla de UF válida.");
  }
  const code = uf.trim().toUpperCase();
  if (!code || code === "BR") return "BR";
  if (!VALID_UFS.includes(code)) {
    throw new Error(`UF inválida: '${code}'. Use 'BR' ou uma das 27 UFs.`);
  }
  return code;
}

/**
 * @param {any} payload
 * @returns {{ gridScaled: bigint[], minN: number }}
 */
function extractGridAndMinN(payload) {
  if (!payload || typeof payload !== "object" || Array.isArray(payload)) {
    throw new Error("Payload de percentis ENEM inválido.");
  }
  const rawMinN = payload.min_group_n === undefined ? MIN_GROUP_N : payload.min_group_n;
  if (typeof rawMinN !== "number" || !Number.isInteger(rawMinN)) {
    throw new Error("min_group_n inválido em percentis ENEM.");
  }
  const minN = Math.max(MIN_GROUP_N, rawMinN);

  if (!Array.isArray(payload.percentis) || payload.percentis.length < 2) {
    throw new Error("Campo 'percentis' ausente ou inválido em percentis ENEM.");
  }
  /** @type {bigint[]} */
  const gridScaled = [];
  for (let i = 0; i < payload.percentis.length; i++) {
    const rawP = payload.percentis[i];
    if (typeof rawP !== "number" || !Number.isFinite(rawP)) {
      throw new Error(`percentis[${i}] deve ser número finito.`);
    }
    if (rawP < 0 || rawP > 100) {
      throw new Error(`percentis[${i}] fora de [0, 100].`);
    }
    const val = toFiniteScaled(rawP, `percentis[${i}]`);
    if (gridScaled.length > 0 && val <= gridScaled[gridScaled.length - 1]) {
      throw new Error(`Grade 'percentis' deve ser estritamente crescente no índice ${i}.`);
    }
    gridScaled.push(val);
  }
  return { gridScaled, minN };
}

/**
 * @param {bigint} notaScaled
 * @param {bigint[]} gridScaled
 * @param {bigint[]} quantisScaled
 * @returns {{ percentilQ2: { bigQ2: bigint, num: number }, posicaoFaixa: string }}
 */
function interpolarPercentil(notaScaled, gridScaled, quantisScaled) {
  const lastIdx = quantisScaled.length - 1;
  if (notaScaled < quantisScaled[0]) {
    return {
      percentilQ2: roundScaledToQ2(gridScaled[0], SCALE),
      posicaoFaixa: "abaixo_p1",
    };
  }
  if (notaScaled > quantisScaled[lastIdx]) {
    return {
      percentilQ2: roundScaledToQ2(gridScaled[lastIdx], SCALE),
      posicaoFaixa: "acima_p99_5",
    };
  }

  let lo = 0;
  for (let i = 0; i < quantisScaled.length; i++) {
    if (quantisScaled[i] <= notaScaled) {
      lo = i;
    } else {
      break;
    }
  }

  if (quantisScaled[lo] === notaScaled || lo === lastIdx) {
    return {
      percentilQ2: roundScaledToQ2(gridScaled[lo], SCALE),
      posicaoFaixa: "exato",
    };
  }

  const q0 = quantisScaled[lo];
  const q1 = quantisScaled[lo + 1];
  const p0 = gridScaled[lo];
  const p1 = gridScaled[lo + 1];
  const den = q1 - q0;
  const num = p0 * den + (p1 - p0) * (notaScaled - q0);
  return {
    percentilQ2: divScaledToQ2(num, den * SCALE_MULT),
    posicaoFaixa: "interpolado",
  };
}

/**
 * @typedef {{
 *   nota: number,
 *   prova: string,
 *   ano: number,
 *   escopo: string,
 *   percentil: number | null,
 *   top_pct: number | null,
 *   n: number | null,
 *   n_omitted_differencing: boolean,
 *   suppressed: boolean,
 *   posicao_faixa: string,
 * }} PercentilEnemResult
 */

/**
 * @param {number} notaQ2
 * @param {string} provaCode
 * @param {number} anoInt
 * @param {string} escopo
 * @returns {PercentilEnemResult}
 */
function suppressedResult(notaQ2, provaCode, anoInt, escopo) {
  return {
    nota: notaQ2,
    prova: provaCode,
    ano: anoInt,
    escopo,
    percentil: null,
    top_pct: null,
    n: null,
    n_omitted_differencing: false,
    suppressed: true,
    posicao_faixa: "suprimido",
  };
}

/**
 * Consulta percentil e 'Top X%' de uma nota na ECDF real do ENEM (BR ou UF).
 * @param {number} nota
 * @param {string} prova
 * @param {number} ano
 * @param {string | null | undefined} uf
 * @param {any} data
 * @returns {PercentilEnemResult}
 */
export function consultarPercentilEnem(nota, prova, ano, uf, data) {
  const { scaled: notaScaled, q2: notaQ2 } = validateNota(nota);
  const provaCode = validateProva(prova);
  const anoInt = validateAno(ano);
  const escopo = validateUf(uf);

  const { gridScaled, minN } = extractGridAndMinN(data);
  if (!data.anos || typeof data.anos !== "object" || Array.isArray(data.anos)) {
    throw new Error("Campo 'anos' ausente ou inválido em percentis ENEM.");
  }

  const yearBlock = data.anos[String(anoInt)];
  if (!yearBlock || typeof yearBlock !== "object" || Array.isArray(yearBlock)) {
    return suppressedResult(notaQ2, provaCode, anoInt, escopo);
  }
  const provaBlock = yearBlock[provaCode];
  if (!provaBlock || typeof provaBlock !== "object" || Array.isArray(provaBlock)) {
    return suppressedResult(notaQ2, provaCode, anoInt, escopo);
  }
  const entry = provaBlock[escopo];
  if (!entry || typeof entry !== "object" || Array.isArray(entry)) {
    return suppressedResult(notaQ2, provaCode, anoInt, escopo);
  }

  if (entry.suppressed === true) {
    return suppressedResult(notaQ2, provaCode, anoInt, escopo);
  }

  const rawDiff = entry.n_omitted_differencing === undefined ? false : entry.n_omitted_differencing;
  if (typeof rawDiff !== "boolean") {
    throw new Error(`n_omitted_differencing inválido em ${anoInt}.${provaCode}.${escopo}.`);
  }
  if (rawDiff && escopo !== "BR") {
    throw new Error(
      `n_omitted_differencing só é permitido no escopo BR (${anoInt}.${provaCode}.${escopo}).`,
    );
  }

  /** @type {number | null} */
  let nVal;
  if (rawDiff) {
    if (entry.n !== null && entry.n !== undefined) {
      throw new Error(
        `n deve ser null quando n_omitted_differencing=true em ${anoInt}.${provaCode}.${escopo}.`,
      );
    }
    nVal = null;
  } else {
    if (typeof entry.n !== "number" || !Number.isInteger(entry.n) || entry.n < minN) {
      return suppressedResult(notaQ2, provaCode, anoInt, escopo);
    }
    nVal = entry.n;
  }

  if (!Array.isArray(entry.q) || entry.q.length !== gridScaled.length) {
    throw new Error(`Vetor 'q' inválido em ${anoInt}.${provaCode}.${escopo}.`);
  }

  /** @type {bigint[]} */
  const quantisScaled = [];
  for (let i = 0; i < entry.q.length; i++) {
    const rawQ = entry.q[i];
    if (typeof rawQ !== "number" || !Number.isFinite(rawQ)) {
      throw new Error(`${anoInt}.${provaCode}.${escopo}.q[${i}] deve ser número finito.`);
    }
    if (rawQ < 0 || rawQ > 1000) {
      throw new Error(`Quantil fora de [0, 1000] em ${anoInt}.${provaCode}.${escopo}.q[${i}].`);
    }
    const qScaled = toFiniteScaled(rawQ, `${anoInt}.${provaCode}.${escopo}.q[${i}]`);
    if (quantisScaled.length > 0 && qScaled < quantisScaled[quantisScaled.length - 1]) {
      throw new Error(`Vetor 'q' não monotônico em ${anoInt}.${provaCode}.${escopo}.q[${i}].`);
    }
    quantisScaled.push(qScaled);
  }

  const { percentilQ2, posicaoFaixa } = interpolarPercentil(notaScaled, gridScaled, quantisScaled);
  const topPctNum = Number(10000n - percentilQ2.bigQ2) / 100;

  return {
    nota: notaQ2,
    prova: provaCode,
    ano: anoInt,
    escopo,
    percentil: percentilQ2.num,
    top_pct: topPctNum,
    n: nVal,
    n_omitted_differencing: rawDiff,
    suppressed: false,
    posicao_faixa: posicaoFaixa,
  };
}

/**
 * Compara o percentil e 'Top X%' da mesma nota em 2023, 2024 e 2025.
 * @param {number} nota
 * @param {string} prova
 * @param {string | null | undefined} uf
 * @param {any} data
 * @returns {{
 *   nota: number,
 *   prova: string,
 *   escopo: string,
 *   por_ano: Record<string, {
 *     ano: number,
 *     percentil: number | null,
 *     top_pct: number | null,
 *     n: number | null,
 *     n_omitted_differencing: boolean,
 *     suppressed: boolean,
 *     posicao_faixa: string,
 *   }>,
 *   melhor_ano: number | null,
 *   delta_percentil_25_minus_23: number | null,
 *   delta_percentil_25_minus_24: number | null,
 * }}
 */
export function compararForcaRelativaMultiEnem(nota, prova, uf, data) {
  const { q2: notaQ2 } = validateNota(nota);
  const provaCode = validateProva(prova);
  const escopo = validateUf(uf);

  /** @type {Record<string, { ano: number, percentil: number | null, top_pct: number | null, n: number | null, n_omitted_differencing: boolean, suppressed: boolean, posicao_faixa: string }>} */
  const porAno = {};
  /** @type {number | null} */
  let melhorAno = null;
  /** @type {bigint | null} */
  let melhorPctBig = null;

  for (const ano of VALID_ANOS) {
    const res = consultarPercentilEnem(nota, provaCode, ano, escopo, data);
    porAno[String(ano)] = {
      ano: res.ano,
      percentil: res.percentil,
      top_pct: res.top_pct,
      n: res.n,
      n_omitted_differencing: res.n_omitted_differencing,
      suppressed: res.suppressed,
      posicao_faixa: res.posicao_faixa,
    };
    if (res.percentil !== null) {
      const pctBig = parseBigScaled(res.percentil, 2);
      if (melhorPctBig === null || pctBig >= melhorPctBig) {
        melhorPctBig = pctBig;
        melhorAno = ano;
      }
    }
  }

  const p23 = porAno["2023"]?.percentil ?? null;
  const p24 = porAno["2024"]?.percentil ?? null;
  const p25 = porAno["2025"]?.percentil ?? null;

  const delta2523 =
    p25 !== null && p23 !== null
      ? Number(parseBigScaled(p25, 2) - parseBigScaled(p23, 2)) / 100
      : null;
  const delta2524 =
    p25 !== null && p24 !== null
      ? Number(parseBigScaled(p25, 2) - parseBigScaled(p24, 2)) / 100
      : null;

  return {
    nota: notaQ2,
    prova: provaCode,
    escopo,
    por_ano: porAno,
    melhor_ano: melhorAno,
    delta_percentil_25_minus_23: delta2523,
    delta_percentil_25_minus_24: delta2524,
  };
}
