// @ts-check
/**
 * GPS de Habilidades (H1–H30), Curva de Fadiga e Comparativo Inglês vs. Espanhol.
 * Paridade 100% com src/estudante_br/estudo/tri_habilidades.py.
 *
 * - Carrega `enem-habilidades.json.gz` via DecompressionStream('gzip') com cache
 *   Map por URL (limpo em caso de erro).
 * - Validação estrita de bool, Array, NaN, Infinity e limites.
 * - Zero PII, zero enunciados/alternativas.
 */

import { loadVerifiedCatalogArtifact } from "./catalog-verified.js";

export const VALID_GPS_AREAS = Object.freeze(["LC", "CH", "CN", "MT"]);
export const FAIXAS_NOTA_GPS = Object.freeze(["<500", "500-600", "600-700", "700-800", "800+"]);
export const BLOCOS_FADIGA_ORDEM = Object.freeze(["1-15", "16-30", "31-45"]);
export const MIN_GROUP_N_DEFAULT = 10;
export const LIMITE_HABILIDADES_DEFAULT = 10;
export const LIMITE_HABILIDADES_MAX = 30;
export const NOTA_METODOLOGICA_LINGUA =
  "Diferenças de nota e acerto entre Inglês e Espanhol refletem viés de autosseleção (perfil socioeconômico e escolar), e não vantagem causal da língua na escala TRI.";

const VALID_AREAS_SET = new Set(VALID_GPS_AREAS);
/** @type {Readonly<Record<string, number>>} */
const AREA_ORDER = Object.freeze({ LC: 0, CH: 1, CN: 2, MT: 3 });
/** @type {Readonly<Record<string, number>>} */
const BLOCO_ORDER = Object.freeze({ "1-15": 0, "16-30": 1, "31-45": 2 });
/** @type {Readonly<Record<string, number>>} */
const LANG_ORDER = Object.freeze({ "Inglês": 0, Espanhol: 1 });

/** @type {Map<string, Promise<Record<string, any>>>} */
const _cachedHabilidadesByUrl = new Map();

/**
 * Descomprime bytes gzip (ou JSON UTF-8 puro) para objeto JSON.
 * @param {Uint8Array} uint8Array
 * @param {string} [label]
 * @returns {Promise<Record<string, any>>}
 */
export async function decompressHabilidadesJsonGzBytes(
  uint8Array,
  label = "catálogo de habilidades ENEM",
) {
  let text = "";
  if (uint8Array.length >= 2 && uint8Array[0] === 0x1f && uint8Array[1] === 0x8b) {
    if (typeof DecompressionStream !== "function") {
      throw new Error(
        `Seu navegador não suporta DecompressionStream('gzip') para ler o ${label} offline.`,
      );
    }
    const stream = new Blob([/** @type {BlobPart} */ (uint8Array)])
      .stream()
      .pipeThrough(new DecompressionStream("gzip"));
    text = await new Response(stream).text();
  } else {
    text = new TextDecoder("utf-8").decode(uint8Array);
  }
  const parsed = JSON.parse(text);
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error(`Payload JSON inválido para ${label}: esperado objeto.`);
  }
  return /** @type {Record<string, any>} */ (parsed);
}

/**
 * Carrega e memoriza `enem-habilidades.json.gz` verificando SHA-256 e tamanho antes do gunzip.
 * @param {string} [url]
 * @param {{ manifestUrl?: string, sha256?: string, sizeBytes?: number, fetchImpl?: typeof globalThis.fetch }} [options]
 * @returns {Promise<Record<string, any>>}
 */
export function loadEnemHabilidades(url = "./data/enem-habilidades.json.gz", options = undefined) {
  if (options) {
    return loadVerifiedCatalogArtifact(url, {
      manifestFilename: "enem-manifest.json",
      selectIntegrity: (m) => ({
        sha256: m?.artefatos?.skills?.sha256,
        sizeBytes: m?.artefatos?.skills?.size_bytes_gzip,
      }),
      label: "catálogo de habilidades ENEM",
      expectedObject: true,
      manifestUrl: options.manifestUrl,
      sha256: options.sha256,
      sizeBytes: options.sizeBytes,
      fetchImpl: options.fetchImpl,
    });
  }
  const existing = _cachedHabilidadesByUrl.get(url);
  if (existing) {
    return existing;
  }
  const promise = loadVerifiedCatalogArtifact(url, {
    manifestFilename: "enem-manifest.json",
    selectIntegrity: (m) => ({
      sha256: m?.artefatos?.skills?.sha256,
      sizeBytes: m?.artefatos?.skills?.size_bytes_gzip,
    }),
    label: "catálogo de habilidades ENEM",
    expectedObject: true,
  }).catch((err) => {
    if (_cachedHabilidadesByUrl.get(url) === promise) {
      _cachedHabilidadesByUrl.delete(url);
    }
    throw err;
  });
  _cachedHabilidadesByUrl.set(url, promise);
  return promise;
}

/**
 * @param {unknown} val
 * @returns {val is Record<string, any>}
 */
function isPlainObject(val) {
  return val !== null && typeof val === "object" && !Array.isArray(val);
}

/**
 * @param {unknown} val
 * @returns {val is number}
 */
function isStrictInt(val) {
  return typeof val === "number" && Number.isInteger(val);
}

/**
 * @param {unknown} val
 * @returns {val is number}
 */
function isStrictFiniteNumber(val) {
  return typeof val === "number" && Number.isFinite(val);
}

/**
 * Arredondamento ROUND_HALF_UP para 2 casas decimais (evitando -0).
 * @param {number} val
 * @returns {number}
 */
function roundHalfUp2(val) {
  const sign = val < 0 ? -1 : 1;
  const rounded = sign * (Math.floor(Math.abs(val) * 100 + 0.5 + 1e-12) / 100);
  return rounded === 0 ? 0 : rounded;
}

/**
 * @param {unknown} area
 * @returns {"LC" | "CH" | "CN" | "MT"}
 */
function validateArea(area) {
  if (typeof area !== "string") {
    throw new Error(`Área inválida: ${String(area)}. Use LC, CH, CN ou MT.`);
  }
  const code = area.trim().toUpperCase();
  if (!VALID_AREAS_SET.has(code)) {
    throw new Error(`Área inválida: ${String(area)}. Use LC, CH, CN ou MT.`);
  }
  return /** @type {"LC" | "CH" | "CN" | "MT"} */ (code);
}

/**
 * @param {unknown} nota
 * @param {string} label
 * @returns {number}
 */
function validateNota(nota, label) {
  if (!isStrictFiniteNumber(nota)) {
    throw new Error(`${label} deve ser número finito entre 0 e 1000 (recebido: ${String(nota)}).`);
  }
  if (nota < 0 || nota > 1000) {
    throw new Error(`${label} fora do intervalo permitido [0, 1000]: ${nota}.`);
  }
  return nota;
}

/**
 * @param {unknown} limite
 * @returns {number}
 */
function validateLimite(limite) {
  if (!isStrictInt(limite) || limite < 1 || limite > LIMITE_HABILIDADES_MAX) {
    throw new Error(
      `limite deve ser inteiro entre 1 e ${LIMITE_HABILIDADES_MAX} (recebido: ${String(limite)}).`,
    );
  }
  return limite;
}

/**
 * @param {Record<string, any>} payload
 * @returns {number}
 */
function resolveMinGroupN(payload) {
  const raw = Object.prototype.hasOwnProperty.call(payload, "min_group_n")
    ? payload.min_group_n
    : MIN_GROUP_N_DEFAULT;
  if (!isStrictInt(raw) || raw < MIN_GROUP_N_DEFAULT) {
    throw new Error(
      `min_group_n inválido no catálogo de habilidades: ${String(raw)} (mínimo ${MIN_GROUP_N_DEFAULT}).`,
    );
  }
  return raw;
}

/**
 * @param {Record<string, any>} payload
 * @returns {number[]}
 */
function parseAnos(payload) {
  const rawAnos = Object.prototype.hasOwnProperty.call(payload, "anos") ? payload.anos : [];
  if (!Array.isArray(rawAnos)) {
    throw new Error("Campo 'anos' inválido no catálogo de habilidades: esperado lista.");
  }
  /** @type {number[]} */
  const out = [];
  for (let i = 0; i < rawAnos.length; i += 1) {
    const item = rawAnos[i];
    if (!isStrictInt(item)) {
      throw new Error(`Ano inválido no catálogo de habilidades: ${String(item)}.`);
    }
    out.push(item);
  }
  out.sort((a, b) => a - b);
  return out;
}

/**
 * @param {unknown} raw
 * @param {string} context
 * @returns {number | null}
 */
function extractTaxaFaixa(raw, context) {
  if (raw === null || raw === undefined) {
    return null;
  }
  if (isPlainObject(raw)) {
    if (raw.suppressed === true) {
      return null;
    }
    throw new Error(`Célula de taxa de acerto inválida em ${context}.`);
  }
  if (!isStrictFiniteNumber(raw)) {
    throw new Error(`Taxa de acerto inválida em ${context}: ${String(raw)}.`);
  }
  if (raw < 0 || raw > 100) {
    throw new Error(`Taxa de acerto fora de [0, 100] em ${context}: ${raw}.`);
  }
  return roundHalfUp2(raw);
}

/**
 * @param {unknown} raw
 * @param {string} context
 * @returns {number | null}
 */
function extractOptionalFinite(raw, context) {
  if (raw === null || raw === undefined) {
    return null;
  }
  if (!isStrictFiniteNumber(raw)) {
    throw new Error(`Valor numérico inválido em ${context}: ${String(raw)}.`);
  }
  return raw;
}

/**
 * Mapeia uma nota ENEM (0–1000) para uma das 5 faixas empíricas.
 * @param {number} nota
 * @returns {string}
 */
export function classificarFaixaNotaEnem(nota) {
  const val = validateNota(nota, "nota");
  if (val < 500) return "<500";
  if (val < 600) return "500-600";
  if (val < 700) return "600-700";
  if (val < 800) return "700-800";
  return "800+";
}

/**
 * Diagnostica as habilidades H1–H30 com maior salto condicional de acerto entre faixas.
 * @param {string} area
 * @param {number} notaAtual
 * @param {number} notaAlvo
 * @param {{ limite?: number, data?: Record<string, any> }} [options]
 */
export function diagnosticarHabilidadesEnem(area, notaAtual, notaAlvo, options = {}) {
  const areaCode = validateArea(area);
  const nAtual = validateNota(notaAtual, "nota_atual");
  const nAlvo = validateNota(notaAlvo, "nota_alvo");
  if (nAlvo <= nAtual) {
    throw new Error("nota_alvo deve ser estritamente maior que nota_atual.");
  }
  const lim = validateLimite(
    options && Object.prototype.hasOwnProperty.call(options, "limite") && options.limite !== undefined
      ? options.limite
      : LIMITE_HABILIDADES_DEFAULT,
  );
  const payload = options && options.data !== undefined ? options.data : null;
  if (!isPlainObject(payload)) {
    throw new Error("Catálogo de habilidades inválido: esperado objeto JSON.");
  }
  resolveMinGroupN(payload);
  const anos = parseAnos(payload);

  const rawHab = payload.habilidades;
  if (!Array.isArray(rawHab)) {
    throw new Error("Campo 'habilidades' ausente ou inválido no catálogo.");
  }

  const faixaAtual = classificarFaixaNotaEnem(nAtual);
  let faixaAlvo = classificarFaixaNotaEnem(nAlvo);
  let faixaAlvoAjustada = false;
  /** @type {string | null} */
  let avisoFaixa = null;

  if (faixaAtual === faixaAlvo) {
    const idxAtual = FAIXAS_NOTA_GPS.indexOf(faixaAtual);
    if (idxAtual >= FAIXAS_NOTA_GPS.length - 1) {
      throw new Error(
        "Ambas as notas já estão na faixa máxima (800+). Informe uma nota atual abaixo de 800 para diagnosticar o próximo degrau.",
      );
    }
    faixaAlvo = FAIXAS_NOTA_GPS[idxAtual + 1];
    faixaAlvoAjustada = true;
    avisoFaixa = `Nota atual e nota-alvo pertencem à faixa ${faixaAtual}; exibindo o salto para o próximo degrau (${faixaAlvo}).`;
  }

  /** @type {Array<{
   *   co_habilidade: number,
   *   habilidade: string,
   *   area: "LC" | "CH" | "CN" | "MT",
   *   frequencia_total: number,
   *   frequencia_por_ano: Record<string, number>,
   *   a_medio: number | null,
   *   b_medio: number | null,
   *   c_medio: number | null,
   *   taxa_atual: number,
   *   taxa_alvo: number,
   *   delta_pp: number,
   * }>} */
  const avaliadas = [];
  let suprimidas = 0;

  for (let idx = 0; idx < rawHab.length; idx += 1) {
    const entry = rawHab[idx];
    const ctx = `habilidades[${idx}]`;
    if (!isPlainObject(entry)) {
      throw new Error(`Entrada inválida em ${ctx}: esperado objeto.`);
    }
    const entryAreaRaw = entry.area;
    if (typeof entryAreaRaw !== "string" || !VALID_AREAS_SET.has(entryAreaRaw.trim().toUpperCase())) {
      throw new Error(`Área inválida em ${ctx}: ${String(entryAreaRaw)}.`);
    }
    if (entryAreaRaw.trim().toUpperCase() !== areaCode) {
      continue;
    }

    const coHab = entry.co_habilidade;
    if (!isStrictInt(coHab) || coHab < 1 || coHab > 30) {
      throw new Error(`co_habilidade inválido em ${ctx}: ${String(coHab)}.`);
    }

    const taxas = entry.taxa_acerto_por_faixa;
    if (!isPlainObject(taxas)) {
      throw new Error(`Campo 'taxa_acerto_por_faixa' inválido em ${ctx}.`);
    }

    const taxaAtual = extractTaxaFaixa(taxas[faixaAtual], `${ctx}.${faixaAtual}`);
    const taxaAlvo = extractTaxaFaixa(taxas[faixaAlvo], `${ctx}.${faixaAlvo}`);
    if (taxaAtual === null || taxaAlvo === null) {
      suprimidas += 1;
      continue;
    }

    const freqTotal = Object.prototype.hasOwnProperty.call(entry, "frequencia_total")
      ? entry.frequencia_total
      : 0;
    if (!isStrictInt(freqTotal) || freqTotal < 0) {
      throw new Error(`frequencia_total inválido em ${ctx}: ${String(freqTotal)}.`);
    }

    const rawFreqAno = Object.prototype.hasOwnProperty.call(entry, "frequencia_por_ano")
      ? entry.frequencia_por_ano
      : {};
    if (!isPlainObject(rawFreqAno)) {
      throw new Error(`frequencia_por_ano inválido em ${ctx}.`);
    }
    /** @type {Record<string, number>} */
    const freqPorAno = {};
    const yrKeys = Object.keys(rawFreqAno).sort();
    for (let j = 0; j < yrKeys.length; j += 1) {
      const yrK = yrKeys[j];
      const yrVal = rawFreqAno[yrK];
      if (!isStrictInt(yrVal) || yrVal < 0) {
        throw new Error(`frequencia_por_ano[${yrK}] inválido em ${ctx}: ${String(yrVal)}.`);
      }
      freqPorAno[yrK] = yrVal;
    }

    const deltaPp = roundHalfUp2(taxaAlvo - taxaAtual);
    avaliadas.push({
      co_habilidade: coHab,
      habilidade: `H${coHab}`,
      area: areaCode,
      frequencia_total: freqTotal,
      frequencia_por_ano: freqPorAno,
      a_medio: extractOptionalFinite(entry.a_medio, `${ctx}.a_medio`),
      b_medio: extractOptionalFinite(entry.b_medio, `${ctx}.b_medio`),
      c_medio: extractOptionalFinite(entry.c_medio, `${ctx}.c_medio`),
      taxa_atual: taxaAtual,
      taxa_alvo: taxaAlvo,
      delta_pp: deltaPp,
    });
  }

  avaliadas.sort((a, b) => {
    if (b.delta_pp !== a.delta_pp) return b.delta_pp - a.delta_pp;
    if (b.frequencia_total !== a.frequencia_total) return b.frequencia_total - a.frequencia_total;
    return a.co_habilidade - b.co_habilidade;
  });

  return {
    area: areaCode,
    nota_atual: nAtual,
    nota_alvo: nAlvo,
    faixa_atual: faixaAtual,
    faixa_alvo: faixaAlvo,
    faixa_alvo_ajustada: faixaAlvoAjustada,
    aviso_faixa: avisoFaixa,
    anos,
    limite: lim,
    total_avaliadas: avaliadas.length,
    habilidades_suprimidas: suprimidas,
    habilidades: avaliadas.slice(0, lim),
  };
}

/**
 * Retorna a curva de fadiga por bloco/área e o comparativo Inglês vs. Espanhol (LC).
 * @param {Record<string, any>} data
 */
export function obterEstrategiaProva(data) {
  if (!isPlainObject(data)) {
    throw new Error("Catálogo de habilidades inválido: esperado objeto JSON.");
  }
  const minN = resolveMinGroupN(data);
  const anos = parseAnos(data);

  const rawFadiga = data.fadiga_por_ano;
  if (!isPlainObject(rawFadiga)) {
    throw new Error("Campo 'fadiga_por_ano' ausente ou inválido no catálogo.");
  }

  /** @type {Record<string, Record<string, Array<{ bloco: string, n: number | null, pct_branco: number | null, pct_dupla: number | null, suppressed: boolean }>>>} */
  const fadigaOut = {};
  const fadigaYears = Object.keys(rawFadiga).sort();
  for (let i = 0; i < fadigaYears.length; i += 1) {
    const yrKey = fadigaYears[i];
    const areasMap = rawFadiga[yrKey];
    if (!isPlainObject(areasMap)) {
      throw new Error(`fadiga_por_ano[${yrKey}] inválido: esperado objeto.`);
    }
    /** @type {Record<string, Array<{ bloco: string, n: number | null, pct_branco: number | null, pct_dupla: number | null, suppressed: boolean }>>} */
    const yrAreas = {};
    const areaKeys = Object.keys(areasMap).sort((a, b) => {
      const oa = Object.prototype.hasOwnProperty.call(AREA_ORDER, a.toUpperCase())
        ? AREA_ORDER[a.toUpperCase()]
        : 99;
      const ob = Object.prototype.hasOwnProperty.call(AREA_ORDER, b.toUpperCase())
        ? AREA_ORDER[b.toUpperCase()]
        : 99;
      if (oa !== ob) return oa - ob;
      return a.localeCompare(b);
    });
    for (let j = 0; j < areaKeys.length; j += 1) {
      const aKey = areaKeys[j];
      const blocks = areasMap[aKey];
      if (!Array.isArray(blocks)) {
        throw new Error(`fadiga_por_ano.${yrKey}.${aKey} inválido: esperado lista.`);
      }
      /** @type {Array<{ bloco: string, n: number | null, pct_branco: number | null, pct_dupla: number | null, suppressed: boolean }>} */
      const parsedBlocks = [];
      for (let k = 0; k < blocks.length; k += 1) {
        const blk = blocks[k];
        const bCtx = `fadiga_por_ano.${yrKey}.${aKey}[${k}]`;
        if (!isPlainObject(blk)) {
          throw new Error(`Bloco inválido em ${bCtx}.`);
        }
        const blocoName = blk.bloco;
        if (typeof blocoName !== "string" || !blocoName.trim()) {
          throw new Error(`Campo 'bloco' inválido em ${bCtx}: ${String(blocoName)}.`);
        }
        const rawN = blk.n;
        const isSup =
          blk.suppressed === true ||
          rawN === null ||
          rawN === undefined ||
          (isStrictInt(rawN) && rawN > 0 && rawN < minN);
        if (isSup) {
          parsedBlocks.push({
            bloco: blocoName.trim(),
            n: null,
            pct_branco: null,
            pct_dupla: null,
            suppressed: true,
          });
          continue;
        }
        if (!isStrictInt(rawN) || rawN < 0) {
          throw new Error(`Contagem 'n' inválida em ${bCtx}: ${String(rawN)}.`);
        }
        const pctBranco = extractOptionalFinite(blk.pct_branco, `${bCtx}.pct_branco`);
        const pctDupla = extractOptionalFinite(blk.pct_dupla, `${bCtx}.pct_dupla`);
        if (pctBranco !== null && (pctBranco < 0 || pctBranco > 100)) {
          throw new Error(`pct_branco fora de [0, 100] em ${bCtx}: ${pctBranco}.`);
        }
        if (pctDupla !== null && (pctDupla < 0 || pctDupla > 100)) {
          throw new Error(`pct_dupla fora de [0, 100] em ${bCtx}: ${pctDupla}.`);
        }
        parsedBlocks.push({
          bloco: blocoName.trim(),
          n: rawN,
          pct_branco: pctBranco,
          pct_dupla: pctDupla,
          suppressed: false,
        });
      }
      parsedBlocks.sort((a, b) => {
        const oa = Object.prototype.hasOwnProperty.call(BLOCO_ORDER, a.bloco)
          ? BLOCO_ORDER[a.bloco]
          : 99;
        const ob = Object.prototype.hasOwnProperty.call(BLOCO_ORDER, b.bloco)
          ? BLOCO_ORDER[b.bloco]
          : 99;
        if (oa !== ob) return oa - ob;
        return a.bloco.localeCompare(b.bloco);
      });
      yrAreas[aKey.toUpperCase()] = parsedBlocks;
    }
    fadigaOut[yrKey] = yrAreas;
  }

  const rawComp = data.comparativo_lingua_lc;
  if (!isPlainObject(rawComp)) {
    throw new Error("Campo 'comparativo_lingua_lc' ausente ou inválido no catálogo.");
  }
  const rawNota = rawComp.nota_metodologica;
  let notaMetodologica =
    typeof rawNota === "string" && rawNota.trim() ? rawNota.trim() : NOTA_METODOLOGICA_LINGUA;
  if (!notaMetodologica.toLowerCase().includes("autosseleção")) {
    notaMetodologica = `${notaMetodologica} ${NOTA_METODOLOGICA_LINGUA}`;
  }

  const rawPorAno = rawComp.por_ano;
  if (!isPlainObject(rawPorAno)) {
    throw new Error("Campo 'comparativo_lingua_lc.por_ano' ausente ou inválido no catálogo.");
  }

  /** @type {Record<string, Record<string, { tp_lingua: string | null, n: number | null, media_nota_lc: number | null, p50_nota_lc: number | null, p90_nota_lc: number | null, media_acertos: number | null, param_b_medio_lingua: number | null, suppressed: boolean }>>} */
  const compOut = {};
  const compYears = Object.keys(rawPorAno).sort();
  for (let i = 0; i < compYears.length; i += 1) {
    const yrKey = compYears[i];
    const langs = rawPorAno[yrKey];
    if (!isPlainObject(langs)) {
      throw new Error(`comparativo_lingua_lc.por_ano[${yrKey}] inválido.`);
    }
    /** @type {Record<string, { tp_lingua: string | null, n: number | null, media_nota_lc: number | null, p50_nota_lc: number | null, p90_nota_lc: number | null, media_acertos: number | null, param_b_medio_lingua: number | null, suppressed: boolean }>} */
    const yrLangs = {};
    const langKeys = Object.keys(langs).sort((a, b) => {
      const oa = Object.prototype.hasOwnProperty.call(LANG_ORDER, a) ? LANG_ORDER[a] : 99;
      const ob = Object.prototype.hasOwnProperty.call(LANG_ORDER, b) ? LANG_ORDER[b] : 99;
      if (oa !== ob) return oa - ob;
      return a.localeCompare(b);
    });
    for (let j = 0; j < langKeys.length; j += 1) {
      const langName = langKeys[j];
      const entry = langs[langName];
      const lCtx = `comparativo_lingua_lc.por_ano.${yrKey}.${langName}`;
      if (!isPlainObject(entry)) {
        throw new Error(`Entrada inválida em ${lCtx}.`);
      }
      const rawN = entry.n;
      const isSup =
        entry.suppressed === true ||
        rawN === null ||
        rawN === undefined ||
        (isStrictInt(rawN) && rawN > 0 && rawN < minN);
      if (isSup) {
        yrLangs[langName] = {
          tp_lingua: typeof entry.tp_lingua === "string" ? entry.tp_lingua : null,
          n: null,
          media_nota_lc: null,
          p50_nota_lc: null,
          p90_nota_lc: null,
          media_acertos: null,
          param_b_medio_lingua: null,
          suppressed: true,
        };
        continue;
      }
      if (!isStrictInt(rawN) || rawN < 0) {
        throw new Error(`Contagem 'n' inválida em ${lCtx}: ${String(rawN)}.`);
      }
      yrLangs[langName] = {
        tp_lingua: typeof entry.tp_lingua === "string" ? entry.tp_lingua : null,
        n: rawN,
        media_nota_lc: extractOptionalFinite(entry.media_nota_lc, `${lCtx}.media_nota_lc`),
        p50_nota_lc: extractOptionalFinite(entry.p50_nota_lc, `${lCtx}.p50_nota_lc`),
        p90_nota_lc: extractOptionalFinite(entry.p90_nota_lc, `${lCtx}.p90_nota_lc`),
        media_acertos: extractOptionalFinite(entry.media_acertos, `${lCtx}.media_acertos`),
        param_b_medio_lingua: extractOptionalFinite(
          entry.param_b_medio_lingua,
          `${lCtx}.param_b_medio_lingua`,
        ),
        suppressed: false,
      };
    }
    compOut[yrKey] = yrLangs;
  }

  return {
    anos,
    min_group_n: minN,
    fadiga_por_ano: fadigaOut,
    nota_metodologica: notaMetodologica,
    comparativo_lingua_lc: compOut,
  };
}
