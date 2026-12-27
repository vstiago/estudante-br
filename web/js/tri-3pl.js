// @ts-check
/**
 * Motor determinístico EAP 3PL exato (D = 1.0) para estimativa de nota TRI do ENEM.
 * Paridade 100% com src/estudante_br/estudo/tri_3pl.py.
 *
 * Especificação validada contra os Microdados do ENEM 2023–2025:
 * - Modelo logístico 3PL com D = 1.0, clip do expoente em [-35, 35] e P em [1e-12, 1 - 1e-12].
 * - Prior padrão N(0, 1): log_prior = -0.5 * theta^2.
 * - Grid de quadratura BILOG-MG [-4.0, 4.0] com 40 pontos igualmente espaçados (passo 8/39).
 * - Regra de borda: acertos == 0 (ou itens_validos == 0) retorna nota_estimada = 0.0.
 * - Constantes lineares fixas (alpha, beta) idênticas nos anos 2023–2025.
 * - Zero WASM, zero dependências externas, validação estrita zero-PII.
 */

import { FORBIDDEN_PII_KEYS as BASE_FORBIDDEN_PII_KEYS } from "../vendor/ecobr/pii-guard.js";

export const MODELO_D = 1.0;
export const THETA_GRID_MIN = -4.0;
export const THETA_GRID_MAX = 4.0;
export const THETA_GRID_POINTS = 40;
export const THETA_GRID_STEP = (THETA_GRID_MAX - THETA_GRID_MIN) / (THETA_GRID_POINTS - 1);

const LOGIT_CLIP = 35.0;
const PROB_MIN = 1e-12;
const PROB_MAX = 1.0 - 1e-12;

/** @type {Readonly<Record<"CN" | "CH" | "LC" | "MT", Readonly<{ alpha: number, beta: number }>>>} */
export const ESCALAS_TRI_INEP = Object.freeze({
  CN: Object.freeze({ alpha: 501.15, beta: 113.09 }),
  CH: Object.freeze({ alpha: 501.49, beta: 112.3 }),
  LC: Object.freeze({ alpha: 499.98, beta: 108.08 }),
  MT: Object.freeze({ alpha: 500.03, beta: 129.62 }),
});

const MAX_POSICAO = 180;
const VALID_AREAS = new Set(["CN", "CH", "LC", "MT"]);
const VALID_GAB = new Set(["A", "B", "C", "D", "E", "X"]);
const VALID_RESP = new Set(["A", "B", "C", "D", "E", ".", "*"]);
const ALLOWED_INPUT_KEYS = new Set(["area", "respostas", "itens"]);
const ALLOWED_ITEM_KEYS = new Set(["a", "b", "c", "aban", "gab", "posicao"]);

const FORBIDDEN_PII_KEYS = new Set([
  ...BASE_FORBIDDEN_PII_KEYS,
  "nu_inscricao",
  "nu_sequencial",
  "co_escola",
]);

const THETA_GRID = new Float64Array(THETA_GRID_POINTS);
const LOG_PRIOR = new Float64Array(THETA_GRID_POINTS);
for (let k = 0; k < THETA_GRID_POINTS; k += 1) {
  const theta = THETA_GRID_MIN + k * THETA_GRID_STEP;
  THETA_GRID[k] = theta;
  LOG_PRIOR[k] = -0.5 * theta * theta;
}

/**
 * @typedef {"CN" | "CH" | "LC" | "MT"} AreaTriCode
 *
 * @typedef {{
 *   a?: number | null,
 *   b?: number | null,
 *   c?: number | null,
 *   aban?: boolean,
 *   gab: string,
 *   posicao?: number | null,
 * }} ItemTri3pl
 *
 * @typedef {{
 *   area: AreaTriCode,
 *   respostas: string,
 *   itens: ItemTri3pl[],
 * }} Tri3plInput
 *
 * @typedef {{
 *   indice: number,
 *   posicao: number,
 *   resposta: string,
 *   gabarito: string,
 *   a: number,
 *   b: number,
 *   c: number,
 *   nota_com_acerto: number,
 *   delta_se_acertar: number,
 * }} ImpactoItemTri
 *
 * @typedef {{
 *   area: AreaTriCode,
 *   alpha: number,
 *   beta: number,
 *   theta_hat: number | null,
 *   nota_estimada: number,
 *   acertos: number,
 *   itens_validos: number,
 *   itens_anulados: number,
 *   b_medio_acertos: number | null,
 *   b_medio_erros: number | null,
 *   top_erros_custo_coerencia: ImpactoItemTri[],
 * }} Tri3plResult
 */

/**
 * @param {unknown} val
 * @param {string} label
 * @returns {number}
 */
function assertStrictFiniteNumber(val, label) {
  if (typeof val !== "number" || !Number.isFinite(val)) {
    throw new Error(`${label} deve ser número finito (recebido: ${String(val)}).`);
  }
  return val;
}

/**
 * @param {Record<string, unknown>} obj
 * @param {Set<string>} allowed
 * @param {string} ctx
 * @returns {void}
 */
function assertAllowedKeys(obj, allowed, ctx) {
  for (const key of Object.keys(obj)) {
    const lower = key.trim().toLowerCase();
    if (FORBIDDEN_PII_KEYS.has(lower)) {
      throw new Error(
        `Campo de dado pessoal (PII) rejeitado pela política zero-PII em ${ctx}: '${key}'.`,
      );
    }
    if (!allowed.has(key)) {
      throw new Error(`Campo inesperado em ${ctx}: '${key}'.`);
    }
  }
}

/**
 * Arredondamento decimal ROUND_HALF_UP exato a partir de `toFixed(12)` usando BigInt.
 * Espelha `Decimal(f"{val:.12f}").quantize(..., rounding=ROUND_HALF_UP)` do Python.
 * @param {number} val
 * @param {number} digits
 * @returns {number}
 */
export function roundHalfUpDigits(val, digits) {
  if (!Number.isFinite(val)) {
    throw new Error(`Valor não finito para arredondamento: ${String(val)}.`);
  }
  if (!Number.isInteger(digits) || digits < 0 || digits > 12) {
    throw new Error(`Casas decimais inválidas para arredondamento: ${String(digits)}.`);
  }
  const neg = val < 0;
  const fixed = Math.abs(val).toFixed(12);
  const dot = fixed.indexOf(".");
  const intPart = dot >= 0 ? fixed.slice(0, dot) : fixed;
  const fracPart = dot >= 0 ? fixed.slice(dot + 1) : "";
  const scale = 10n ** BigInt(12 - digits);
  const scaled = BigInt(intPart + fracPart);
  let q = scaled / scale;
  const rem = scaled % scale;
  if (rem * 2n >= scale) {
    q += 1n;
  }
  if (q === 0n) {
    return 0.0;
  }
  const digitsStr = q.toString().padStart(digits + 1, "0");
  const outInt = digitsStr.slice(0, digitsStr.length - digits);
  const outFrac = digitsStr.slice(digitsStr.length - digits);
  const formatted =
    digits > 0 ? `${neg ? "-" : ""}${outInt}.${outFrac}` : `${neg ? "-" : ""}${outInt}`;
  const out = Number(formatted);
  return out === 0 ? 0.0 : out;
}

/**
 * Arredondamento ROUND_HALF_UP para 1 casa decimal.
 * @param {number} val
 * @returns {number}
 */
function roundHalfUp1(val) {
  return roundHalfUpDigits(val, 1);
}

/**
 * Arredonda para `digits` casas decimais com ROUND_HALF_UP evitando `-0`.
 * @param {number} val
 * @param {number} digits
 * @returns {number}
 */
function roundFixed(val, digits) {
  return roundHalfUpDigits(val, digits);
}

/**
 * Calcula `log P(theta)` e `log(1 - P(theta))` no grid BILOG-MG de 40 pontos.
 * @param {number} a
 * @param {number} b
 * @param {number} c
 * @returns {{ logP: Float64Array, logQ: Float64Array }}
 */
function computeItemLogPQ(a, b, c) {
  const logP = new Float64Array(THETA_GRID_POINTS);
  const logQ = new Float64Array(THETA_GRID_POINTS);
  const oneMinusC = 1.0 - c;
  for (let k = 0; k < THETA_GRID_POINTS; k += 1) {
    let z = -a * (THETA_GRID[k] - b);
    if (z > LOGIT_CLIP) {
      z = LOGIT_CLIP;
    } else if (z < -LOGIT_CLIP) {
      z = -LOGIT_CLIP;
    }
    let p = c + oneMinusC / (1.0 + Math.exp(z));
    if (p < PROB_MIN) {
      p = PROB_MIN;
    } else if (p > PROB_MAX) {
      p = PROB_MAX;
    }
    logP[k] = Math.log(p);
    logQ[k] = Math.log(1.0 - p);
  }
  return { logP, logQ };
}

/**
 * Calcula a média a posteriori EAP sobre o grid de quadratura.
 * @param {Float64Array} logPost
 * @returns {number}
 */
function eapTheta(logPost) {
  let maxLp = -Infinity;
  for (let k = 0; k < THETA_GRID_POINTS; k += 1) {
    if (logPost[k] > maxLp) {
      maxLp = logPost[k];
    }
  }
  let num = 0.0;
  let den = 0.0;
  for (let k = 0; k < THETA_GRID_POINTS; k += 1) {
    const weight = Math.exp(logPost[k] - maxLp);
    num += weight * THETA_GRID[k];
    den += weight;
  }
  return num / den;
}

/**
 * Valida entrada estritamente anônima para EAP 3PL.
 * @param {unknown} raw
 * @returns {{ area: AreaTriCode, respostas: string, itens: Array<{ a: number | null, b: number | null, c: number | null, aban: boolean, gab: string, posicao: number | null }> }}
 */
function validateInput(raw) {
  if (raw === null || typeof raw !== "object" || Array.isArray(raw)) {
    throw new Error("Entrada para estimarTri3pl deve ser um objeto.");
  }
  const obj = /** @type {Record<string, unknown>} */ (raw);
  assertAllowedKeys(obj, ALLOWED_INPUT_KEYS, "entrada");

  if (typeof obj.area !== "string") {
    throw new Error(`Área inválida: ${String(obj.area)}. Use CN, CH, LC ou MT.`);
  }
  const area = obj.area.trim().toUpperCase();
  if (!VALID_AREAS.has(area)) {
    throw new Error(`Área inválida: ${String(obj.area)}. Use CN, CH, LC ou MT.`);
  }

  if (typeof obj.respostas !== "string") {
    throw new Error(`Respostas deve ser string (recebido: ${String(obj.respostas)}).`);
  }
  const respostas = obj.respostas.trim().toUpperCase();
  if (respostas.length === 0) {
    throw new Error("Respostas não pode ser vazia.");
  }
  for (let i = 0; i < respostas.length; i += 1) {
    const ch = respostas[i];
    if (!VALID_RESP.has(ch)) {
      throw new Error(
        `Respostas contém caractere inválido: '${ch}'. Use apenas A-E, '.' ou '*'.`,
      );
    }
  }

  if (!Array.isArray(obj.itens) || obj.itens.length === 0) {
    throw new Error("A lista de itens não pode ser vazia.");
  }
  if (respostas.length !== obj.itens.length) {
    throw new Error(
      `Tamanho de 'respostas' (${respostas.length}) difere da quantidade de 'itens' (${obj.itens.length}).`,
    );
  }

  /** @type {Array<{ a: number | null, b: number | null, c: number | null, aban: boolean, gab: string, posicao: number | null }>} */
  const itens = [];
  for (let idx = 0; idx < obj.itens.length; idx += 1) {
    const rawItem = obj.itens[idx];
    if (rawItem === null || typeof rawItem !== "object" || Array.isArray(rawItem)) {
      throw new Error(`Item [${idx}] deve ser um objeto.`);
    }
    const it = /** @type {Record<string, unknown>} */ (rawItem);
    assertAllowedKeys(it, ALLOWED_ITEM_KEYS, `itens[${idx}]`);

    const aban = it.aban === undefined ? false : it.aban;
    if (typeof aban !== "boolean") {
      throw new Error(`Campo 'aban' em itens[${idx}] deve ser booleano.`);
    }

    if (typeof it.gab !== "string") {
      throw new Error(`Gabarito em itens[${idx}] deve ser string.`);
    }
    const gab = it.gab.trim().toUpperCase();
    if (!VALID_GAB.has(gab)) {
      throw new Error(
        `Gabarito inválido em itens[${idx}]: '${it.gab}'. Use uma letra em A-E ou 'X' (anulado).`,
      );
    }

    /** @type {number | null} */
    let a = null;
    if (it.a !== undefined && it.a !== null) {
      a = assertStrictFiniteNumber(it.a, `Parâmetro 'a' em itens[${idx}]`);
      if (a <= 0.0) {
        throw new Error(`Parâmetro 'a' em itens[${idx}] deve ser > 0.`);
      }
    }

    /** @type {number | null} */
    let b = null;
    if (it.b !== undefined && it.b !== null) {
      b = assertStrictFiniteNumber(it.b, `Parâmetro 'b' em itens[${idx}]`);
    }

    /** @type {number | null} */
    let c = null;
    if (it.c !== undefined && it.c !== null) {
      c = assertStrictFiniteNumber(it.c, `Parâmetro 'c' em itens[${idx}]`);
      if (c < 0.0 || c >= 1.0) {
        throw new Error(`Parâmetro 'c' em itens[${idx}] deve estar em [0, 1).`);
      }
    }

    /** @type {number | null} */
    let posicao = null;
    if (it.posicao !== undefined && it.posicao !== null) {
      if (
        typeof it.posicao !== "number" ||
        !Number.isInteger(it.posicao) ||
        it.posicao < 1 ||
        it.posicao > MAX_POSICAO
      ) {
        throw new Error(`Posição em itens[${idx}] deve ser inteiro entre 1 e ${MAX_POSICAO}.`);
      }
      posicao = it.posicao;
    }

    if (!aban && gab !== "X" && (a === null || b === null || c === null)) {
      throw new Error(
        `Item válido itens[${idx}] (aban=false e gab!='X') exige parâmetros 'a', 'b' e 'c'.`,
      );
    }

    itens.push({ a, b, c, aban, gab, posicao });
  }

  return { area: /** @type {AreaTriCode} */ (area), respostas, itens };
}

/**
 * Executa estimativa EAP 3PL exata (D = 1.0) e calcula impacto marginal dos erros.
 * @param {Tri3plInput} rawInput
 * @returns {Tri3plResult}
 */
export function estimarTri3pl(rawInput) {
  const data = validateInput(rawInput);
  const escala = ESCALAS_TRI_INEP[data.area];
  const alpha = escala.alpha;
  const beta = escala.beta;

  const logPost = new Float64Array(LOG_PRIOR);
  let acertos = 0;
  let itensValidos = 0;
  let itensAnulados = 0;
  let sumBAcertos = 0.0;
  let sumBErros = 0.0;
  let countBErros = 0;

  /** @type {Array<{ indice: number, posicao: number, resposta: string, gabarito: string, a: number, b: number, c: number, logP: Float64Array, logQ: Float64Array }>} */
  const errosCache = [];

  for (let idx = 0; idx < data.itens.length; idx += 1) {
    const item = data.itens[idx];
    const resp = data.respostas[idx];
    if (item.aban || item.gab === "X") {
      itensAnulados += 1;
      continue;
    }
    const a = /** @type {number} */ (item.a);
    const b = /** @type {number} */ (item.b);
    const c = /** @type {number} */ (item.c);
    itensValidos += 1;
    const { logP, logQ } = computeItemLogPQ(a, b, c);
    if (resp === item.gab) {
      acertos += 1;
      sumBAcertos += b;
      for (let k = 0; k < THETA_GRID_POINTS; k += 1) {
        logPost[k] += logP[k];
      }
    } else {
      sumBErros += b;
      countBErros += 1;
      for (let k = 0; k < THETA_GRID_POINTS; k += 1) {
        logPost[k] += logQ[k];
      }
      const posicao = item.posicao !== null ? item.posicao : idx + 1;
      errosCache.push({
        indice: idx,
        posicao,
        resposta: resp,
        gabarito: item.gab,
        a,
        b,
        c,
        logP,
        logQ,
      });
    }
  }

  /** @type {number | null} */
  let thetaHat = null;
  let notaEstimada = 0.0;
  if (itensValidos > 0 && acertos > 0) {
    const thetaRaw = eapTheta(logPost);
    thetaHat = roundFixed(thetaRaw, 6);
    notaEstimada = roundHalfUp1(alpha + beta * thetaRaw);
  }

  const bMedioAcertos = acertos > 0 ? roundFixed(sumBAcertos / acertos, 4) : null;
  const bMedioErros = countBErros > 0 ? roundFixed(sumBErros / countBErros, 4) : null;

  /** @type {ImpactoItemTri[]} */
  const impactos = [];
  const flippedLp = new Float64Array(THETA_GRID_POINTS);
  for (let i = 0; i < errosCache.length; i += 1) {
    const er = errosCache[i];
    for (let k = 0; k < THETA_GRID_POINTS; k += 1) {
      flippedLp[k] = logPost[k] - er.logQ[k] + er.logP[k];
    }
    const thetaFlip = eapTheta(flippedLp);
    const notaComAcerto = roundHalfUp1(alpha + beta * thetaFlip);
    const deltaSeAcertar = roundHalfUp1(notaComAcerto - notaEstimada);
    impactos.push({
      indice: er.indice,
      posicao: er.posicao,
      resposta: er.resposta,
      gabarito: er.gabarito,
      a: er.a,
      b: er.b,
      c: er.c,
      nota_com_acerto: notaComAcerto,
      delta_se_acertar: deltaSeAcertar,
    });
  }

  impactos.sort((x, y) => {
    if (y.delta_se_acertar !== x.delta_se_acertar) {
      return y.delta_se_acertar - x.delta_se_acertar;
    }
    if (x.b !== y.b) {
      return x.b - y.b;
    }
    return x.posicao - y.posicao;
  });

  return {
    area: data.area,
    alpha,
    beta,
    theta_hat: thetaHat,
    nota_estimada: notaEstimada,
    acertos,
    itens_validos: itensValidos,
    itens_anulados: itensAnulados,
    b_medio_acertos: bMedioAcertos,
    b_medio_erros: bMedioErros,
    top_erros_custo_coerencia: impactos,
  };
}
