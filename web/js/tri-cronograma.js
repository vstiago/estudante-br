/**
 * Estimador histórico Acertos -> Faixa TRI (ENEM) e gerador de cronograma .ics.
 * Paridade 100% com src/estudante_br/estudo/tri_cronograma.py.
 */

import { AVISO_LEGAL_ESTUDO, parseBigScaled } from "./money.js";

const SCALE = 8;
const SCALE_MULT = 10n ** BigInt(SCALE);
const VALID_AREAS = ["LC", "CH", "CN", "MT"];
const MIN_GROUP_N = 10;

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
 * Carrega e memoriza `./data/enem-tri-curvas.json.gz` por URL usando DecompressionStream nativo.
 * @param {string} [url]
 * @returns {Promise<any>}
 */
export async function loadEnemTriCurvas(url = "./data/enem-tri-curvas.json.gz") {
  let promise = _cachedCurvasByUrl.get(url);
  if (!promise) {
    promise = (async () => {
      const resp = await fetch(url);
      if (!resp.ok) {
        throw new Error(`Falha ao carregar curvas TRI ENEM (${resp.status}).`);
      }
      const buf = await resp.arrayBuffer();
      return decompressTriCurvasBytes(new Uint8Array(buf));
    })().catch((err) => {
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

function divScaledToQ2(num, den) {
  if (den === 0n) return 0;
  const neg = (num < 0n) !== (den < 0n);
  const absA = num < 0n ? -num : num;
  const absB = den < 0n ? -den : den;
  const scaled = absA * 100n;
  let q = scaled / absB;
  if ((scaled % absB) * 2n >= absB) q += 1n;
  return Number(neg ? -q : q) / 100;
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

function gerarIcs(blocos, semanas) {
  const linhas = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//estudante-br//Cronograma TRI//PT",
    "CALSCALE:GREGORIAN",
  ];
  const diasDt = ["20270301", "20270302", "20270303", "20270304", "20270305", "20270306"];
  const diasEnd = ["20270302", "20270303", "20270304", "20270305", "20270306", "20270307"];
  blocos.forEach((b, i) => {
    const dt = diasDt[i % diasDt.length];
    const dtEnd = diasEnd[i % diasEnd.length];
    linhas.push(
      "BEGIN:VEVENT",
      `UID:estudante-br-cron-${i + 1}@local`,
      "DTSTAMP:20270301T000000Z",
      `DTSTART;VALUE=DATE:${dt}`,
      `DTEND;VALUE=DATE:${dtEnd}`,
      `RRULE:FREQ=WEEKLY;COUNT=${semanas}`,
      `SUMMARY:Estudo ${b.disciplina} (${b.horas_semana.toFixed(2)}h/semana)`,
      "DESCRIPTION:Bloco gerado offline pelo estudante-br (pesos do curso + SM-2).",
      "END:VEVENT",
    );
  });
  linhas.push("END:VCALENDAR");
  return `${linhas.join("\r\n")}\r\n`;
}

function checkIntRange(raw, label, min, max) {
  const n = Number(raw);
  if (!Number.isInteger(n) || n < min || n > max) {
    throw new Error(`${label} deve ser um número inteiro entre ${min} e ${max}.`);
  }
  return n;
}

function checkNumRange(raw, label, min, max, strictMin = false) {
  const n = Number(raw);
  if (!Number.isFinite(n) || (strictMin ? n <= min : n < min) || n > max) {
    throw new Error(`${label} deve estar entre ${min} e ${max}.`);
  }
  return n;
}

export function estimarTriECronograma(entrada, triFaixas, curvasDetail = null) {
  const acertos = {
    lc: checkIntRange(entrada.acertos_lc ?? 30, "Acertos LC", 0, 45),
    ch: checkIntRange(entrada.acertos_ch ?? 30, "Acertos CH", 0, 45),
    cn: checkIntRange(entrada.acertos_cn ?? 25, "Acertos CN", 0, 45),
    mt: checkIntRange(entrada.acertos_mt ?? 30, "Acertos MT", 0, 45),
  };
  const redNum = checkNumRange(entrada.nota_redacao_estimada ?? 800, "Nota da redação", 0, 1000);
  const redBig = roundScaledToQ2(parseBigScaled(redNum, SCALE), SCALE).bigQ2 * 10n ** BigInt(SCALE - 2);
  const pesos = {
    lc: checkNumRange(entrada.peso_lc ?? 1, "Peso LC", 0, 10, true),
    ch: checkNumRange(entrada.peso_ch ?? 1, "Peso CH", 0, 10, true),
    cn: checkNumRange(entrada.peso_cn ?? 1, "Peso CN", 0, 10, true),
    mt: checkNumRange(entrada.peso_mt ?? 1, "Peso MT", 0, 10, true),
    redacao: checkNumRange(entrada.peso_redacao ?? 1, "Peso Redação", 0, 10, true),
  };
  const pesosBig = {
    lc: parseBigScaled(pesos.lc, SCALE),
    ch: parseBigScaled(pesos.ch, SCALE),
    cn: parseBigScaled(pesos.cn, SCALE),
    mt: parseBigScaled(pesos.mt, SCALE),
    redacao: parseBigScaled(pesos.redacao, SCALE),
  };
  const horasSemanaNum = checkNumRange(entrada.horas_estudo_semana ?? 15, "Horas de estudo/semana", 1, 70);
  const horasSemanaBig = parseBigScaled(horasSemanaNum, SCALE);
  const semanas = checkIntRange(entrada.semanas_ate_prova ?? 20, "Semanas até a prova", 1, 104);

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

  const horasSm2Rounded = roundScaledToQ2(horasSemanaBig * 15n, SCALE + 2);
  const horasSm2Big = horasSm2Rounded.bigQ2 * 10n ** BigInt(SCALE - 2);
  const horasConteudoBig = horasSemanaBig - horasSm2Big;

  const dias = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado"];
  const rotulos = [
    ["lc", "Linguagens (LC)"],
    ["ch", "Humanas (CH)"],
    ["cn", "Natureza (CN)"],
    ["mt", "Matemática (MT)"],
    ["redacao", "Redação"],
  ];
  const blocos = rotulos.map(([k, label], idx) => ({
    disciplina: label,
    horas_semana: divScaledToQ2(horasConteudoBig * pesosBig[k], somaPesosBig * SCALE_MULT),
    dia_sugerido: dias[idx],
  }));
  blocos.push({
    disciplina: "Revisão Espaçada SM-2",
    horas_semana: horasSm2Rounded.num,
    dia_sugerido: dias[5],
  });

  const ics = gerarIcs(blocos, semanas);
  return {
    edicoes_referencia: triFaixas.meta?.edicoes_referencia || "ENEM 2021-2025 (INEP)",
    faixas_areas: faixas,
    media_ponderada_min: media(mins),
    media_ponderada_mediana: media(meds),
    media_ponderada_max: media(maxs),
    horas_revisao_sm2: horasSm2Rounded.num,
    cronograma_semanal: blocos,
    ics_conteudo: ics,
    alertas: triFaixas.meta?.nota ? [triFaixas.meta.nota] : [],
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
  };
}
