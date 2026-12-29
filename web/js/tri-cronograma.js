/**
 * Estimador histórico Acertos -> Faixa TRI (ENEM) e gerador de cronograma .ics.
 * Paridade 100% com src/estudante_br/estudo/tri_cronograma.py.
 */

import { loadVerifiedCatalogArtifact } from "./catalog-verified.js";
import { AVISO_LEGAL_ESTUDO, parseBigScaled } from "./money.js";
import { buildIcsCalendar } from "../vendor/ecobr/report-core.js";

const SCALE = 8;
const SCALE_MULT = 10n ** BigInt(SCALE);
const VALID_AREAS = ["LC", "CH", "CN", "MT"];
/** @type {Record<string, number>} */
const AREA_TIE_ORDER = { MT: 0, CN: 1, CH: 2, LC: 3 };
/** @type {Record<string, string>} */
const NOMES_AREA_UPPER = {
  LC: "Linguagens (LC)",
  CH: "Humanas (CH)",
  CN: "Natureza (CN)",
  MT: "Matemática (MT)",
};
const MIN_GROUP_N = 10;
const ALERTA_ROI_SEM_GANHO =
  "ROI marginal sem ganho positivo nas áreas objetivas (ex.: todas em 45/45); " +
  "cronograma mantido com pesos do edital.";

/** @type {Map<string, Promise<any>>} */
const _cachedCurvasByUrl = new Map();

/**
 * Descomprime bytes gzip (ou JSON UTF-8 puro) das curvas empíricas ENEM.
 * @param {Uint8Array} uint8Array
 * @returns {Promise<any>}
 */
export async function decompressTriCurvasBytes(uint8Array) {
  if (uint8Array.length >= 2 && uint8Array[0] === 0x1f && uint8Array[1] === 0x8b) {
    if (typeof DecompressionStream !== "function") {
      throw new Error(
        "Seu navegador não suporta DecompressionStream('gzip') para ler as curvas ENEM offline.",
      );
    }
    const stream = new Blob([uint8Array]).stream().pipeThrough(new DecompressionStream("gzip"));
    const jsonText = await new Response(stream).text();
    return JSON.parse(jsonText);
  }
  const text = new TextDecoder("utf-8").decode(uint8Array);
  return JSON.parse(text);
}

/**
 * Carrega e memoriza `./data/enem-tri-curvas.json.gz` verificando SHA-256 e tamanho antes do gunzip.
 * @param {string} [url]
 * @param {{ manifestUrl?: string, sha256?: string, sizeBytes?: number, fetchImpl?: typeof globalThis.fetch }} [options]
 * @returns {Promise<any>}
 */
export async function loadEnemTriCurvas(url = "./data/enem-tri-curvas.json.gz", options = undefined) {
  if (options) {
    return loadVerifiedCatalogArtifact(url, {
      manifestFilename: "enem-manifest.json",
      selectIntegrity: (m) => ({
        sha256: m?.artefatos?.curves_detail?.sha256,
        sizeBytes: m?.artefatos?.curves_detail?.size_bytes_gzip,
      }),
      label: "curvas TRI ENEM",
      manifestUrl: options.manifestUrl,
      sha256: options.sha256,
      sizeBytes: options.sizeBytes,
      fetchImpl: options.fetchImpl,
    });
  }
  let promise = _cachedCurvasByUrl.get(url);
  if (!promise) {
    promise = loadVerifiedCatalogArtifact(url, {
      manifestFilename: "enem-manifest.json",
      selectIntegrity: (m) => ({
        sha256: m?.artefatos?.curves_detail?.sha256,
        sizeBytes: m?.artefatos?.curves_detail?.size_bytes_gzip,
      }),
      label: "curvas TRI ENEM",
    }).catch((err) => {
      if (_cachedCurvasByUrl.get(url) === promise) {
        _cachedCurvasByUrl.delete(url);
      }
      throw err;
    });
    _cachedCurvasByUrl.set(url, promise);
  }
  return promise;
}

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
  return { bigQ2: neg ? -q : q, num: Number(neg ? -q : q) / 100 };
}

function divBigToQ2(num, den) {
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

function divScaledToQ2(num, den) {
  return divBigToQ2(num, den).num;
}

function parseBigScaledSafe(val) {
  if (typeof val === "number") {
    if (!Number.isFinite(val)) {
      throw new Error(`Valor numérico inválido: '${val}'.`);
    }
    const raw = Object.is(val, -0) ? "0" : String(val);
    return parseBigScaled(/[eE]/.test(raw) ? val.toFixed(SCALE) : raw, SCALE);
  }
  return parseBigScaled(val, SCALE);
}

function q2Num(val) {
  return roundScaledToQ2(parseBigScaled(val, SCALE), SCALE).num;
}

function subToQ2(a, b) {
  const bigA = parseBigScaled(a, SCALE);
  const bigB = parseBigScaled(b, SCALE);
  return roundScaledToQ2(bigA - bigB, SCALE).num;
}

/**
 * Consulta distribuição empírica real (0..45) e deriva Multi-ENEM (2023-2025) para uma área.
 * @param {string} area
 * @param {number} acertos
 * @param {any} curvasData
 * @returns {{
 *   area: string,
 *   acertos: number,
 *   por_ano: Record<string, {
 *     ano: number,
 *     n: number,
 *     min: number,
 *     p10: number,
 *     p25: number,
 *     p50: number,
 *     p75: number,
 *     p90: number,
 *     max: number,
 *     amplitude_p90_p10: number,
 *   }>,
 *   delta_25_minus_23: number | null,
 *   delta_25_minus_24: number | null,
 * }}
 */
export function consultarCurvaEmpirica(area, acertos, curvasData) {
  const areaCode = String(area ?? "").trim().toUpperCase();
  if (!VALID_AREAS.includes(areaCode)) {
    throw new Error(`Área inválida: '${areaCode}'. Use LC, CH, CN ou MT.`);
  }
  if (typeof acertos !== "number" || !Number.isInteger(acertos) || acertos < 0 || acertos > 45) {
    throw new Error("Acertos deve ser um número inteiro entre 0 e 45.");
  }
  const acertosInt = acertos;
  if (!curvasData || !Array.isArray(curvasData.faixas)) {
    throw new Error("Payload de curvas empíricas ENEM inválido.");
  }

  const rawMinN = curvasData.min_group_n === undefined ? MIN_GROUP_N : curvasData.min_group_n;
  if (typeof rawMinN !== "number" || !Number.isInteger(rawMinN)) {
    throw new Error("min_group_n inválido em curvas empíricas ENEM.");
  }
  const minN = Math.max(MIN_GROUP_N, rawMinN);

  /** @type {Array<{ano: number, n: number, min: number, p10: number, p25: number, p50: number, p75: number, p90: number, max: number, amplitude_p90_p10: number}>} */
  const rows = [];
  for (const entry of curvasData.faixas) {
    if (!entry || typeof entry !== "object") continue;
    if (entry.area !== areaCode || entry.acertos !== acertosInt) continue;
    if (entry.suppressed === true) continue;
    if (typeof entry.n !== "number" || !Number.isInteger(entry.n) || entry.n < minN) continue;
    if (typeof entry.ano !== "number" || !Number.isInteger(entry.ano)) continue;

    const p10 = q2Num(entry.p10);
    const p90 = q2Num(entry.p90);
    rows.push({
      ano: entry.ano,
      n: entry.n,
      min: q2Num(entry.min),
      p10,
      p25: q2Num(entry.p25),
      p50: q2Num(entry.p50),
      p75: q2Num(entry.p75),
      p90,
      max: q2Num(entry.max),
      amplitude_p90_p10: subToQ2(p90, p10),
    });
  }

  rows.sort((a, b) => a.ano - b.ano);
  /** @type {Record<string, typeof rows[number]>} */
  const porAno = {};
  for (const row of rows) {
    porAno[String(row.ano)] = row;
  }

  const y23 = porAno["2023"];
  const y24 = porAno["2024"];
  const y25 = porAno["2025"];
  const delta2523 = y25 && y23 ? subToQ2(y25.p50, y23.p50) : null;
  const delta2524 = y25 && y24 ? subToQ2(y25.p50, y24.p50) : null;

  return {
    area: areaCode,
    acertos: acertosInt,
    por_ano: porAno,
    delta_25_minus_23: delta2523,
    delta_25_minus_24: delta2524,
  };
}

function interpolar(pontos, acertos) {
  const ordered = [...pontos].sort((a, b) => a.acertos - b.acertos);
  if (acertos <= ordered[0].acertos) {
    return ordered[0].vals.map((v) => q2Num(v));
  }
  const last = ordered[ordered.length - 1];
  if (acertos >= last.acertos) {
    return last.vals.map((v) => q2Num(v));
  }
  for (let i = 0; i < ordered.length - 1; i++) {
    const p0 = ordered[i];
    const p1 = ordered[i + 1];
    if (p0.acertos <= acertos && acertos <= p1.acertos) {
      if (p1.acertos === p0.acertos) {
        return p0.vals.map((v) => q2Num(v));
      }
      const dx = BigInt(p1.acertos - p0.acertos);
      const step = BigInt(acertos - p0.acertos);
      return [0, 1, 2].map((j) => {
        const y0 = parseBigScaled(p0.vals[j], SCALE);
        const y1 = parseBigScaled(p1.vals[j], SCALE);
        const num = y0 * dx + (y1 - y0) * step;
        return divScaledToQ2(num, dx * SCALE_MULT);
      });
    }
  }
  return last.vals.map((v) => q2Num(v));
}

function gerarIcs(blocos, semanas, modoPriorizacao = "pesos_edital") {
  const diasDt = ["20270301", "20270302", "20270303", "20270304", "20270305", "20270306"];
  const diasEnd = ["20270302", "20270303", "20270304", "20270305", "20270306", "20270307"];
  const description =
    modoPriorizacao === "roi_marginal"
      ? "Bloco offline estudante-br (ROI marginal +5 x pesos + SM-2)."
      : "Bloco gerado offline pelo estudante-br (pesos do curso + SM-2).";
  return buildIcsCalendar({
    prodId: "-//estudante-br//Cronograma TRI//PT",
    includeMethod: false,
    calName: null,
    dtStamp: "20270301T000000Z",
    events: blocos.map((b, i) => ({
      uid: `estudante-br-cron-${i + 1}@local`,
      dateCompact: diasDt[i % diasDt.length],
      dateEndCompact: diasEnd[i % diasEnd.length],
      rrule: `FREQ=WEEKLY;COUNT=${semanas}`,
      summary: `Estudo ${b.disciplina} (${b.horas_semana.toFixed(2)}h/semana)`,
      description,
    })),
  });
}

function checkIntRange(raw, label, min, max) {
  if (typeof raw === "boolean") {
    throw new Error(`${label} deve ser um número inteiro entre ${min} e ${max}.`);
  }
  const n = Number(raw);
  if (!Number.isInteger(n) || n < min || n > max) {
    throw new Error(`${label} deve ser um número inteiro entre ${min} e ${max}.`);
  }
  return n;
}

function checkNumRange(raw, label, min, max, strictMin = false) {
  if (typeof raw === "boolean") {
    throw new Error(`${label} deve estar entre ${min} e ${max}.`);
  }
  const n = Number(raw);
  if (!Number.isFinite(n) || (strictMin ? n <= min : n < min) || n > max) {
    throw new Error(`${label} deve estar entre ${min} e ${max}.`);
  }
  return n;
}

function validateStrictAcertosInt(val, label) {
  if (typeof val !== "number" || !Number.isInteger(val) || val < 0 || val > 45) {
    throw new Error(`${label} deve ser inteiro entre 0 e 45.`);
  }
  return val;
}

function validateStrictPesoNum(val, label) {
  if (typeof val !== "number" || !Number.isFinite(val) || val < 0) {
    throw new Error(`${label} deve ser número finito >= 0.`);
  }
  return val;
}

function latestAnoInCurvas(curvasData) {
  if (!curvasData || !Array.isArray(curvasData.faixas)) return null;
  /** @type {number | null} */
  let best = null;
  for (const entry of curvasData.faixas) {
    if (!entry || typeof entry !== "object" || entry.suppressed === true) continue;
    if (typeof entry.ano === "number" && Number.isInteger(entry.ano)) {
      if (best === null || entry.ano > best) best = entry.ano;
    }
  }
  return best;
}

function normalizeAcertosMap(acertosPorArea) {
  if (!acertosPorArea || typeof acertosPorArea !== "object" || Array.isArray(acertosPorArea)) {
    throw new Error("acertos_por_area deve ser um objeto com chaves LC, CH, CN e MT.");
  }
  /** @type {Record<string, number>} */
  const out = {};
  for (const rawK of Object.keys(acertosPorArea)) {
    const k = rawK.trim().toUpperCase();
    if (!VALID_AREAS.includes(k)) {
      throw new Error(`Área inválida em acertos_por_area: '${rawK}'.`);
    }
    if (Object.prototype.hasOwnProperty.call(out, k)) {
      throw new Error(`Chave de área duplicada em acertos_por_area: '${rawK}'.`);
    }
    out[k] = validateStrictAcertosInt(acertosPorArea[rawK], `Acertos ${k}`);
  }
  for (const areaKey of VALID_AREAS) {
    if (!Object.prototype.hasOwnProperty.call(out, areaKey)) {
      throw new Error(`Área obrigatória ausente em acertos_por_area: '${areaKey}'.`);
    }
  }
  return out;
}

function normalizePesosMap(pesosCurso) {
  if (!pesosCurso || typeof pesosCurso !== "object" || Array.isArray(pesosCurso)) {
    throw new Error("pesos_curso deve ser um objeto com pesos do curso SISU.");
  }
  /** @type {Record<string, number>} */
  const out = {};
  for (const rawK of Object.keys(pesosCurso)) {
    let k = rawK.trim().toUpperCase();
    if (k === "REDACAO") k = "RED";
    if (!VALID_AREAS.includes(k) && k !== "RED") {
      throw new Error(`Chave inválida em pesos_curso: '${rawK}'.`);
    }
    if (Object.prototype.hasOwnProperty.call(out, k)) {
      throw new Error(`Chave de peso duplicada em pesos_curso: '${rawK}'.`);
    }
    out[k] = validateStrictPesoNum(pesosCurso[rawK], `Peso ${k}`);
  }
  for (const areaKey of VALID_AREAS) {
    if (!Object.prototype.hasOwnProperty.call(out, areaKey)) {
      throw new Error(`Peso obrigatório ausente em pesos_curso: '${areaKey}'.`);
    }
  }
  if (!Object.prototype.hasOwnProperty.call(out, "RED")) {
    out.RED = 0;
  }
  return out;
}

/**
 * Calcula o ganho marginal empírico (+passo acertos) ponderado pelos pesos do curso SISU.
 * Paridade exata com calcular_roi_marginal_sisu() em Python.
 * @param {Record<string, number>} acertosPorArea
 * @param {Record<string, number>} pesosCurso
 * @param {{ ano?: number | null, passo?: number, curvasData?: any, triFaixas?: any }} [options]
 */
export function calcularRoiMarginalSisu(acertosPorArea, pesosCurso, options = {}) {
  const opts = options && typeof options === "object" ? options : {};
  const acertosNorm = normalizeAcertosMap(acertosPorArea);
  const pesosNorm = normalizePesosMap(pesosCurso);
  const passo = opts.passo === undefined ? 5 : opts.passo;
  const ano = opts.ano === undefined ? null : opts.ano;
  const curvasData = opts.curvasData === undefined ? null : opts.curvasData;
  const triFaixas = opts.triFaixas === undefined ? null : opts.triFaixas;

  if (typeof passo !== "number" || !Number.isInteger(passo) || passo < 1 || passo > 45) {
    throw new Error("passo deve ser inteiro entre 1 e 45.");
  }
  if (ano !== null && (typeof ano !== "number" || !Number.isInteger(ano) || ano < 2000 || ano > 2100)) {
    throw new Error("ano deve ser inteiro entre 2000 e 2100.");
  }

  /** @type {Record<string, bigint>} */
  const pesosBig = {
    LC: parseBigScaledSafe(pesosNorm.LC),
    CH: parseBigScaledSafe(pesosNorm.CH),
    CN: parseBigScaledSafe(pesosNorm.CN),
    MT: parseBigScaledSafe(pesosNorm.MT),
    RED: parseBigScaledSafe(pesosNorm.RED),
  };
  const somaPesosBig = pesosBig.LC + pesosBig.CH + pesosBig.CN + pesosBig.MT + pesosBig.RED;
  const somaPesosNum = Number(somaPesosBig) / Number(SCALE_MULT);
  if (somaPesosBig <= 0n || somaPesosNum <= 0) {
    throw new Error("A soma dos pesos do curso SISU deve ser maior que zero.");
  }

  const hasCurvasList = Boolean(curvasData && Array.isArray(curvasData.faixas));
  const defaultAno = hasCurvasList ? latestAnoInCurvas(curvasData) : null;
  const targetAno = ano !== null ? ano : defaultAno;

  const pontosMap = triFaixas && Array.isArray(triFaixas.pontos) ? {
    LC: triFaixas.pontos.map((p) => ({ acertos: Number(p.acertos), vals: p.lc })),
    CH: triFaixas.pontos.map((p) => ({ acertos: Number(p.acertos), vals: p.ch })),
    CN: triFaixas.pontos.map((p) => ({ acertos: Number(p.acertos), vals: p.cn })),
    MT: triFaixas.pontos.map((p) => ({ acertos: Number(p.acertos), vals: p.mt })),
  } : null;

  /** @type {Array<any>} */
  const itensRaw = [];
  /** @type {string[]} */
  const alertas = [];
  /** @type {Set<string>} */
  const fontesUsadas = new Set();

  for (const areaCode of VALID_AREAS) {
    const atual = acertosNorm[areaCode];
    const alvo = Math.min(45, atual + passo);
    const deltaAcertos = alvo - atual;
    const alertaTeto = atual >= 40;

    /** @type {number | null} */
    let anoUsado = null;
    let suppressedFallback = false;
    /** @type {"curvas_reais" | "fallback_agregado"} */
    let fonte = "fallback_agregado";
    /** @type {number | null} */
    let p50Atual = null;
    /** @type {number | null} */
    let p50Alvo = null;

    if (hasCurvasList) {
      const compAtual = consultarCurvaEmpirica(areaCode, atual, curvasData);
      const compAlvo = consultarCurvaEmpirica(areaCode, alvo, curvasData);
      const commonYears = Object.keys(compAtual.por_ano)
        .filter((yr) => Object.prototype.hasOwnProperty.call(compAlvo.por_ano, yr))
        .sort((a, b) => Number(b) - Number(a));
      if (commonYears.length > 0) {
        let chosenAno;
        if (ano !== null && commonYears.includes(String(ano))) {
          chosenAno = ano;
          suppressedFallback = false;
        } else {
          chosenAno = Number(commonYears[0]);
          suppressedFallback = targetAno !== null && chosenAno !== targetAno;
        }
        anoUsado = chosenAno;
        const keyAno = String(chosenAno);
        p50Atual = compAtual.por_ano[keyAno].p50;
        p50Alvo = compAlvo.por_ano[keyAno].p50;
        fonte = "curvas_reais";
      }
    }

    if (p50Atual === null || p50Alvo === null) {
      if (!pontosMap || pontosMap[areaCode].length === 0) {
        throw new Error(`Curvas empíricas e fallback agregados indisponíveis para ${areaCode}.`);
      }
      p50Atual = interpolar(pontosMap[areaCode], atual)[1];
      p50Alvo = interpolar(pontosMap[areaCode], alvo)[1];
      anoUsado = null;
      suppressedFallback = true;
      fonte = "fallback_agregado";
    }

    fontesUsadas.add(fonte);
    const p50AtualQ2 = roundScaledToQ2(parseBigScaledSafe(p50Atual), SCALE).bigQ2;
    const p50AlvoQ2 = roundScaledToQ2(parseBigScaledSafe(p50Alvo), SCALE).bigQ2;
    const ganhoBrutoQ2 = p50AlvoQ2 - p50AtualQ2;
    const ganhoBrutoNum = Number(ganhoBrutoQ2) / 100;

    const pesoAreaBig = pesosBig[areaCode];
    const ganhoPonderado = divBigToQ2(ganhoBrutoQ2 * pesoAreaBig, somaPesosBig * 100n);
    const ganhoPorAcerto =
      deltaAcertos > 0
        ? divBigToQ2(ganhoPonderado.bigQ2, BigInt(deltaAcertos) * 100n)
        : { bigQ2: 0n, num: 0 };

    itensRaw.push({
      posicao: 0,
      area: areaCode,
      area_nome: NOMES_AREA_UPPER[areaCode],
      acertos_atuais: atual,
      acertos_alvo: alvo,
      delta_acertos: deltaAcertos,
      p50_atual: Number(p50AtualQ2) / 100,
      p50_alvo: Number(p50AlvoQ2) / 100,
      ganho_p50_bruto: ganhoBrutoNum,
      peso_area: pesosNorm[areaCode],
      soma_pesos: somaPesosNum,
      ganho_ponderado: ganhoPonderado.num,
      ganho_ponderado_por_acerto: ganhoPorAcerto.num,
      alerta_teto: alertaTeto,
      ano_usado: anoUsado,
      suppressed_fallback: suppressedFallback,
      fonte,
      _gpQ2: ganhoPonderado.bigQ2,
      _gbQ2: ganhoBrutoQ2,
    });
  }

  itensRaw.sort((a, b) => {
    if (b._gpQ2 !== a._gpQ2) return b._gpQ2 > a._gpQ2 ? 1 : -1;
    if (b._gbQ2 !== a._gbQ2) return b._gbQ2 > a._gbQ2 ? 1 : -1;
    return AREA_TIE_ORDER[a.area] - AREA_TIE_ORDER[b.area];
  });

  const ranking = itensRaw.map((item, idx) => ({
    posicao: idx + 1,
    area: item.area,
    area_nome: item.area_nome,
    acertos_atuais: item.acertos_atuais,
    acertos_alvo: item.acertos_alvo,
    delta_acertos: item.delta_acertos,
    p50_atual: item.p50_atual,
    p50_alvo: item.p50_alvo,
    ganho_p50_bruto: item.ganho_p50_bruto,
    peso_area: item.peso_area,
    soma_pesos: item.soma_pesos,
    ganho_ponderado: item.ganho_ponderado,
    ganho_ponderado_por_acerto: item.ganho_ponderado_por_acerto,
    alerta_teto: item.alerta_teto,
    ano_usado: item.ano_usado,
    suppressed_fallback: item.suppressed_fallback,
    fonte: item.fonte,
  }));

  /** @type {"curvas_reais" | "fallback_agregado" | "misto"} */
  let fonteDados = "curvas_reais";
  if (fontesUsadas.size === 1 && fontesUsadas.has("fallback_agregado")) {
    fonteDados = "fallback_agregado";
    alertas.push(
      "Curvas empíricas indisponíveis para os extremos informados; " +
        "ROI marginal calculado com fallback da tabela histórica agregada.",
    );
  } else if (fontesUsadas.size > 1) {
    fonteDados = "misto";
    alertas.push(
      "Parte das áreas usou fallback da tabela histórica agregada " +
        "por ausência de células não suprimidas em comum.",
    );
  }

  for (const item of ranking) {
    if (item.fonte === "curvas_reais" && item.suppressed_fallback && item.ano_usado !== null) {
      const refLbl = targetAno !== null ? String(targetAno) : "mais recente";
      alertas.push(
        `${item.area} ${item.acertos_atuais}→${item.acertos_alvo}: ` +
          `célula suprimida ou indisponível em ${refLbl}; usado ano ${item.ano_usado}.`,
      );
    }
    if (item.alerta_teto) {
      alertas.push(
        `${item.area} em ${item.acertos_atuais}/45: proximidade do teto da prova ` +
          "(ganhos marginais sujeitos a maior variância e menor espaço restante).",
      );
    }
  }

  const melhorArea =
    ranking.length > 0 && ranking[0].ganho_ponderado > 0 ? ranking[0].area : null;
  return {
    passo,
    ano_solicitado: ano,
    soma_pesos: somaPesosNum,
    fonte_dados: fonteDados,
    ranking,
    melhor_area: melhorArea,
    alertas,
  };
}

export function estimarTriECronograma(entrada, triFaixas, curvasDetail = null) {
  const acertos = {
    lc: checkIntRange(entrada.acertos_lc ?? 30, "Acertos LC", 0, 45),
    ch: checkIntRange(entrada.acertos_ch ?? 30, "Acertos CH", 0, 45),
    cn: checkIntRange(entrada.acertos_cn ?? 25, "Acertos CN", 0, 45),
    mt: checkIntRange(entrada.acertos_mt ?? 30, "Acertos MT", 0, 45),
  };
  const redNum = checkNumRange(entrada.nota_redacao_estimada ?? 800, "Nota da redação", 0, 1000);
  const redBig = roundScaledToQ2(parseBigScaledSafe(redNum), SCALE).bigQ2 * 10n ** BigInt(SCALE - 2);
  const pesos = {
    lc: checkNumRange(entrada.peso_lc ?? 1, "Peso LC", 0, 10, true),
    ch: checkNumRange(entrada.peso_ch ?? 1, "Peso CH", 0, 10, true),
    cn: checkNumRange(entrada.peso_cn ?? 1, "Peso CN", 0, 10, true),
    mt: checkNumRange(entrada.peso_mt ?? 1, "Peso MT", 0, 10, true),
    redacao: checkNumRange(entrada.peso_redacao ?? 1, "Peso Redação", 0, 10, true),
  };
  const pesosBig = {
    lc: parseBigScaledSafe(pesos.lc),
    ch: parseBigScaledSafe(pesos.ch),
    cn: parseBigScaledSafe(pesos.cn),
    mt: parseBigScaledSafe(pesos.mt),
    redacao: parseBigScaledSafe(pesos.redacao),
  };
  const horasSemanaNum = checkNumRange(entrada.horas_estudo_semana ?? 15, "Horas de estudo/semana", 1, 70);
  const horasSemanaBig = parseBigScaledSafe(horasSemanaNum);
  const semanas = checkIntRange(entrada.semanas_ate_prova ?? 20, "Semanas até a prova", 1, 104);
  const modoPriorizacao = entrada.modo_priorizacao ?? "pesos_edital";
  if (modoPriorizacao !== "pesos_edital" && modoPriorizacao !== "roi_marginal") {
    throw new Error("Modo de priorização inválido. Use 'pesos_edital' ou 'roi_marginal'.");
  }

  const nomesArea = {
    lc: "Linguagens (LC)",
    ch: "Humanas (CH)",
    cn: "Natureza (CN)",
    mt: "Matemática (MT)",
  };

  const faixas = [];
  const comparativos = [];
  const mins = {};
  const meds = {};
  const maxs = {};
  const hasCurvas = Boolean(curvasDetail && Array.isArray(curvasDetail.faixas));
  for (const code of ["lc", "ch", "cn", "mt"]) {
    const pts = (triFaixas.pontos || []).map((p) => ({
      acertos: Number(p.acertos),
      vals: p[code],
    }));
    const [lo, md, hi] = interpolar(pts, acertos[code]);
    mins[code] = parseBigScaled(lo, SCALE);
    meds[code] = parseBigScaled(md, SCALE);
    maxs[code] = parseBigScaled(hi, SCALE);
    let triP10 = null;
    let triP50Ref = null;
    let triP90 = null;
    let triFaixaAno = null;
    let ampP90P10 = null;
    if (hasCurvas) {
      const comp = consultarCurvaEmpirica(code.toUpperCase(), acertos[code], curvasDetail);
      comparativos.push(comp);
      const years = Object.keys(comp.por_ano);
      if (years.length > 0) {
        const latestKey = years.reduce((best, cur) => (Number(cur) > Number(best) ? cur : best));
        const latest = comp.por_ano[latestKey];
        if (latest) {
          triP10 = latest.p10;
          triP50Ref = latest.p50;
          triP90 = latest.p90;
          triFaixaAno = latest.ano;
          ampP90P10 = latest.amplitude_p90_p10;
        }
      }
    }
    faixas.push({
      area: nomesArea[code],
      acertos: acertos[code],
      tri_min: lo,
      tri_mediana: md,
      tri_max: hi,
      tri_p10: triP10,
      tri_p50_ref: triP50Ref,
      tri_p90: triP90,
      tri_faixa_ano: triFaixaAno,
      amplitude_p90_p10: ampP90P10,
    });
  }

  const somaPesosBig =
    pesosBig.lc + pesosBig.ch + pesosBig.cn + pesosBig.mt + pesosBig.redacao;
  const media = (valsBig) => {
    const num =
      valsBig.lc * pesosBig.lc +
      valsBig.ch * pesosBig.ch +
      valsBig.cn * pesosBig.cn +
      valsBig.mt * pesosBig.mt +
      redBig * pesosBig.redacao;
    return divScaledToQ2(num, somaPesosBig * SCALE_MULT);
  };

  const roiRes = calcularRoiMarginalSisu(
    {
      LC: acertos.lc,
      CH: acertos.ch,
      CN: acertos.cn,
      MT: acertos.mt,
    },
    {
      LC: pesos.lc,
      CH: pesos.ch,
      CN: pesos.cn,
      MT: pesos.mt,
      RED: pesos.redacao,
    },
    {
      curvasData: hasCurvas ? curvasDetail : { min_group_n: MIN_GROUP_N, faixas: [] },
      triFaixas,
    },
  );

  const horasSm2Rounded = roundScaledToQ2(horasSemanaBig * 15n, SCALE + 2);
  const horasSm2Big = horasSm2Rounded.bigQ2 * 10n ** BigInt(SCALE - 2);
  const horasConteudoBig = horasSemanaBig - horasSm2Big;

  /** @type {Record<string, bigint>} */
  const roiPorAreaBigQ2 = {};
  let somaRoiBigQ2 = 0n;
  for (const item of roiRes.ranking) {
    const q2 = roundScaledToQ2(parseBigScaledSafe(item.ganho_ponderado), SCALE).bigQ2;
    const pos = q2 > 0n ? q2 : 0n;
    roiPorAreaBigQ2[item.area.toLowerCase()] = pos;
    somaRoiBigQ2 += pos;
  }
  const usarRoi = modoPriorizacao === "roi_marginal" && somaRoiBigQ2 > 0n;
  const horasRedRoi = divBigToQ2(horasConteudoBig * pesosBig.redacao, somaPesosBig * SCALE_MULT);
  const horasRedRoiBig = horasRedRoi.bigQ2 * 10n ** BigInt(SCALE - 2);
  const horasObjRoiBig = horasConteudoBig - horasRedRoiBig;
  /** @type {Record<string, number>} */
  const objHorasNum = {};
  if (usarRoi) {
    /** @type {Record<string, bigint>} */
    const objHorasQ2 = {};
    let somaObjQ2 = 0n;
    for (const code of ["lc", "ch", "cn", "mt"]) {
      const item = divBigToQ2(horasObjRoiBig * roiPorAreaBigQ2[code], somaRoiBigQ2 * SCALE_MULT);
      objHorasQ2[code] = item.bigQ2;
      somaObjQ2 += item.bigQ2;
    }
    const horasObjQ2 = roundScaledToQ2(horasObjRoiBig, SCALE).bigQ2;
    const residuoQ2 = horasObjQ2 - somaObjQ2;
    if (residuoQ2 !== 0n && roiRes.ranking.length > 0) {
      const lider = roiRes.ranking[0].area.toLowerCase();
      objHorasQ2[lider] += residuoQ2;
    }
    for (const code of ["lc", "ch", "cn", "mt"]) {
      objHorasNum[code] = Number(objHorasQ2[code]) / 100;
    }
  }

  const dias = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado"];
  const rotulos = [
    ["lc", "Linguagens (LC)"],
    ["ch", "Humanas (CH)"],
    ["cn", "Natureza (CN)"],
    ["mt", "Matemática (MT)"],
    ["redacao", "Redação"],
  ];
  const blocos = rotulos.map(([k, label], idx) => {
    let horasSemana;
    if (usarRoi) {
      horasSemana = k === "redacao" ? horasRedRoi.num : objHorasNum[k];
    } else {
      horasSemana = divScaledToQ2(horasConteudoBig * pesosBig[k], somaPesosBig * SCALE_MULT);
    }
    return {
      disciplina: label,
      horas_semana: horasSemana,
      dia_sugerido: dias[idx],
    };
  });
  blocos.push({
    disciplina: "Revisão Espaçada SM-2",
    horas_semana: horasSm2Rounded.num,
    dia_sugerido: dias[5],
  });

  const modoEfetivoIcs = usarRoi ? "roi_marginal" : "pesos_edital";
  const ics = gerarIcs(blocos, semanas, modoEfetivoIcs);
  const alertas = triFaixas.meta?.nota ? [triFaixas.meta.nota] : [];
  if (modoPriorizacao === "roi_marginal" && !usarRoi) {
    alertas.push(ALERTA_ROI_SEM_GANHO);
  }
  return {
    edicoes_referencia: triFaixas.meta?.edicoes_referencia || "ENEM 2021-2025 (INEP)",
    faixas_areas: faixas,
    media_ponderada_min: media(mins),
    media_ponderada_mediana: media(meds),
    media_ponderada_max: media(maxs),
    horas_revisao_sm2: horasSm2Rounded.num,
    cronograma_semanal: blocos,
    ics_conteudo: ics,
    alertas,
    citacoes_legais: [
      {
        norma: "Microdados Públicos do ENEM (INEP)",
        dispositivo: `Referência histórica ${triFaixas.meta?.edicoes_referencia || "ENEM 2021-2025 (INEP)"}`,
        url_oficial:
          "https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/microdados/enem",
      },
    ],
    aviso_legal: AVISO_LEGAL_ESTUDO,
    comparativo_multi_enem: comparativos,
    modo_priorizacao: modoPriorizacao,
    roi_marginal_sisu: roiRes,
  };
}
