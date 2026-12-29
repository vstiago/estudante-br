// @ts-check
/**
 * Autópsia determinística de prova oficial ENEM (2023–2025) e detector de distratores.
 * Paridade 100% com src/estudante_br/estudo/tri_autopsia.py.
 *
 * - Carrega `enem-itens-2023-2025.json.gz` e `enem-cadernos-2023-2025.json.gz` via
 *   DecompressionStream('gzip') com cache Map por URL (limpo em caso de erro).
 * - Reutiliza `estimarTri3pl` (motor EAP 3PL exato) e `consultarCurvaEmpirica`.
 * - Zero enunciados, zero alternativas textuais, zero PII.
 */

import { loadVerifiedCatalogArtifact } from "./catalog-verified.js";
import { estimarTri3pl } from "./tri-3pl.js";
import { consultarCurvaEmpirica } from "./tri-cronograma.js";

export const VALID_AUTOPSIA_ANOS = Object.freeze([2023, 2024, 2025]);
export const VALID_AUTOPSIA_AREAS = Object.freeze(["LC", "CH", "CN", "MT"]);
export const FAIXA_DISTRATOR_PADRAO = "600-700";
export const EXPECTED_QUESTOES_AREA = 45;
export const NOTA_ZERO_COPYRIGHT_AUTOPSIA =
  "Sem enunciados ou alternativas — consulte o PDF oficial do INEP pelo ano, cor do caderno e número da questão.";

const MIN_GROUP_N_DEFAULT = 10;
const VALID_ANOS_SET = new Set(VALID_AUTOPSIA_ANOS);
const VALID_AREAS_SET = new Set(VALID_AUTOPSIA_AREAS);
const VALID_OPCOES_MARCADAS = new Set(["A", "B", "C", "D", "E"]);
const VALID_RESP_CHARS = new Set(["A", "B", "C", "D", "E", ".", "*"]);
const VALID_GAB_CHARS = new Set(["A", "B", "C", "D", "E", "X"]);

/** @type {Readonly<Record<string, number>>} */
const COLOR_ORDER = Object.freeze({
  AZUL: 0,
  AMARELA: 1,
  BRANCA: 2,
  ROSA: 3,
  VERDE: 4,
  CINZA: 5,
  LARANJA: 6,
  VERMELHA: 7,
  ROXA: 8,
  "LEITOR TELA": 9,
});

/** @type {Map<string, Promise<any>>} */
const _cachedItensByUrl = new Map();
/** @type {Map<string, Promise<any>>} */
const _cachedCadernosByUrl = new Map();

/**
 * Descomprime bytes gzip (ou JSON UTF-8 puro) para objeto JSON.
 * @param {Uint8Array} uint8Array
 * @param {string} label
 * @returns {Promise<Record<string, any>>}
 */
export async function decompressEnemJsonGzBytes(uint8Array, label = "catálogo ENEM") {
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
 * @param {Map<string, Promise<any>>} cacheMap
 * @param {string} url
 * @param {string} artifactKey
 * @param {string} label
 * @param {{ manifestUrl?: string, sha256?: string, sizeBytes?: number, fetchImpl?: typeof globalThis.fetch }} [options]
 * @returns {Promise<any>}
 */
function loadCachedJsonGz(cacheMap, url, artifactKey, label, options = undefined) {
  if (options) {
    return loadVerifiedCatalogArtifact(url, {
      manifestFilename: "enem-manifest.json",
      selectIntegrity: (m) => ({
        sha256: m?.artefatos?.[artifactKey]?.sha256,
        sizeBytes: m?.artefatos?.[artifactKey]?.size_bytes_gzip,
      }),
      label,
      expectedObject: true,
      manifestUrl: options.manifestUrl,
      sha256: options.sha256,
      sizeBytes: options.sizeBytes,
      fetchImpl: options.fetchImpl,
    });
  }
  const existing = cacheMap.get(url);
  if (existing) {
    return existing;
  }
  const promise = loadVerifiedCatalogArtifact(url, {
    manifestFilename: "enem-manifest.json",
    selectIntegrity: (m) => ({
      sha256: m?.artefatos?.[artifactKey]?.sha256,
      sizeBytes: m?.artefatos?.[artifactKey]?.size_bytes_gzip,
    }),
    label,
    expectedObject: true,
  }).catch((err) => {
    if (cacheMap.get(url) === promise) {
      cacheMap.delete(url);
    }
    throw err;
  });
  cacheMap.set(url, promise);
  return promise;
}

/**
 * Carrega e memoriza `enem-itens-2023-2025.json.gz` verificando SHA-256 antes do gunzip.
 * @param {string} [url]
 * @param {{ manifestUrl?: string, sha256?: string, sizeBytes?: number, fetchImpl?: typeof globalThis.fetch }} [options]
 * @returns {Promise<any>}
 */
export function loadEnemItens(url = "./data/enem-itens-2023-2025.json.gz", options = undefined) {
  return loadCachedJsonGz(_cachedItensByUrl, url, "items", "catálogo de itens ENEM", options);
}

/**
 * Carrega e memoriza `enem-cadernos-2023-2025.json.gz` verificando SHA-256 antes do gunzip.
 * @param {string} [url]
 * @param {{ manifestUrl?: string, sha256?: string, sizeBytes?: number, fetchImpl?: typeof globalThis.fetch }} [options]
 * @returns {Promise<any>}
 */
export function loadEnemCadernos(
  url = "./data/enem-cadernos-2023-2025.json.gz",
  options = undefined,
) {
  return loadCachedJsonGz(_cachedCadernosByUrl, url, "cadernos", "mapa de cadernos ENEM", options);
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
 * @param {unknown} ano
 * @returns {number}
 */
function validateAno(ano) {
  if (!isStrictInt(ano) || !VALID_ANOS_SET.has(ano)) {
    throw new Error(
      `Ano inválido: ${String(ano)}. Use um de ${VALID_AUTOPSIA_ANOS.join(", ")}.`,
    );
  }
  return ano;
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
 * @param {unknown} coProva
 * @returns {string}
 */
function validateCoProva(coProva) {
  if (typeof coProva === "boolean" || coProva === null || coProva === undefined) {
    throw new Error(`CO_PROVA inválido: ${String(coProva)}.`);
  }
  if (typeof coProva === "number") {
    if (!Number.isInteger(coProva) || coProva <= 0) {
      throw new Error(`CO_PROVA deve ser positivo (recebido: ${String(coProva)}).`);
    }
    return String(coProva);
  }
  if (typeof coProva === "string") {
    const cleaned = coProva.trim();
    if (!/^\d+$/.test(cleaned) || /^0+$/.test(cleaned)) {
      throw new Error(`CO_PROVA inválido: ${coProva}.`);
    }
    return cleaned.replace(/^0+/, "") || "0";
  }
  throw new Error(`CO_PROVA inválido: ${String(coProva)}.`);
}

/**
 * @param {"LC" | "CH" | "CN" | "MT"} area
 * @param {unknown} tpLingua
 * @returns {string | null}
 */
function validateTpLingua(area, tpLingua) {
  if (area !== "LC") {
    if (tpLingua !== null && tpLingua !== undefined) {
      throw new Error("tp_lingua só deve ser informado para a área LC.");
    }
    return null;
  }
  if (typeof tpLingua === "boolean" || tpLingua === null || tpLingua === undefined) {
    throw new Error("Para a área LC, informe tp_lingua='0' (Inglês) ou '1' (Espanhol).");
  }
  if (typeof tpLingua === "number") {
    if (tpLingua === 0 || tpLingua === 1) {
      return String(tpLingua);
    }
    throw new Error(`tp_lingua inválido para LC: ${String(tpLingua)}. Use '0' ou '1'.`);
  }
  if (typeof tpLingua === "string") {
    const cleaned = tpLingua.trim();
    if (cleaned === "0" || cleaned === "1") {
      return cleaned;
    }
  }
  throw new Error(`tp_lingua inválido para LC: ${String(tpLingua)}. Use '0' ou '1'.`);
}

/**
 * @param {unknown} respostas
 * @returns {string}
 */
function normalizeRespostas45(respostas) {
  if (typeof respostas !== "string") {
    throw new Error(`respostas_45 deve ser string (recebido: ${String(respostas)}).`);
  }
  const cleaned = respostas.replace(/\s+/g, "").toUpperCase();
  if (cleaned.length !== EXPECTED_QUESTOES_AREA) {
    throw new Error(
      `respostas_45 deve conter exatamente ${EXPECTED_QUESTOES_AREA} marcações (recebido: ${cleaned.length}).`,
    );
  }
  /** @type {Set<string>} */
  const invalid = new Set();
  for (let i = 0; i < cleaned.length; i += 1) {
    const ch = cleaned[i];
    if (!VALID_RESP_CHARS.has(ch)) {
      invalid.add(ch);
    }
  }
  if (invalid.size > 0) {
    const sorted = Array.from(invalid).sort().join(", ");
    throw new Error(
      `respostas_45 contém caractere(s) inválido(s): [${sorted}]. Use apenas A-E, '.' (branco) ou '*' (dupla marcação).`,
    );
  }
  return cleaned;
}

/**
 * @param {Record<string, any>} itensData
 * @returns {number}
 */
function resolveMinGroupN(itensData) {
  const raw = itensData.min_group_n === undefined ? MIN_GROUP_N_DEFAULT : itensData.min_group_n;
  if (!isStrictInt(raw) || raw < MIN_GROUP_N_DEFAULT) {
    throw new Error(
      `min_group_n inválido no catálogo de itens: ${String(raw)} (mínimo ${MIN_GROUP_N_DEFAULT}).`,
    );
  }
  return raw;
}

/**
 * @param {number} nota
 * @returns {string}
 */
function classificarFaixaNota(nota) {
  if (nota < 500.0) return "<500";
  if (nota < 600.0) return "500-600";
  if (nota < 700.0) return "600-700";
  if (nota < 800.0) return "700-800";
  return "800+";
}

/**
 * @param {unknown} coHabilidade
 * @returns {string | null}
 */
function formatHabilidade(coHabilidade) {
  if (isStrictInt(coHabilidade) && coHabilidade >= 1 && coHabilidade <= 30) {
    return `H${coHabilidade}`;
  }
  return null;
}

/**
 * @typedef {{
 *   co_prova: string,
 *   ano: number,
 *   area: "LC" | "CH" | "CN" | "MT",
 *   cor: string,
 *   adaptada: boolean,
 *   label: string,
 * }} CadernoDisponivel
 *
 * @typedef {{
 *   indice: number,
 *   posicao: number,
 *   co_item: number,
 *   resposta: string,
 *   gabarito: string,
 *   a: number,
 *   b: number,
 *   c: number,
 *   co_habilidade: number | null,
 *   habilidade: string | null,
 *   nota_com_acerto: number,
 *   delta_se_acertar: number,
 *   faixa_distrator: string | null,
 *   n_faixa_distrator: number | null,
 *   acerto_pct: number | null,
 *   resposta_pct: number | null,
 *   distrator_principal: string | null,
 *   distrator_principal_pct: number | null,
 *   pegadinha_classica: boolean,
 * }} ErroAutopsiaItem
 *
 * @typedef {{
 *   id: string,
 *   year: number,
 *   area: "LC" | "CH" | "CN" | "MT",
 *   co_prova: string,
 *   posicao: number,
 *   co_item: number,
 *   habilidade: string | null,
 *   gabarito: string,
 *   resposta_marcada: string,
 *   custo_coerencia_pts: number,
 *   b: number,
 *   pegadinha: boolean,
 * }} CardErroSm2Export
 */

/**
 * Lista todos os cadernos (`CO_PROVA` + cor) disponíveis para `(ano, area)`.
 * @param {number} ano
 * @param {string} area
 * @param {Record<string, any>} cadernosData
 * @returns {CadernoDisponivel[]}
 */
export function listarCadernosDisponiveis(ano, area, cadernosData) {
  const validAno = validateAno(ano);
  const validArea = validateArea(area);
  if (!cadernosData || typeof cadernosData !== "object" || Array.isArray(cadernosData)) {
    throw new Error("Catálogo de cadernos inválido.");
  }
  const anosMap = cadernosData.anos;
  if (!anosMap || typeof anosMap !== "object" || Array.isArray(anosMap)) {
    throw new Error("Catálogo de cadernos inválido: campo 'anos' ausente.");
  }
  const provasAno = anosMap[String(validAno)];
  if (!provasAno || typeof provasAno !== "object" || Array.isArray(provasAno)) {
    return [];
  }

  /** @type {CadernoDisponivel[]} */
  const found = [];
  for (const [rawCp, meta] of Object.entries(provasAno)) {
    if (!meta || typeof meta !== "object" || Array.isArray(meta)) continue;
    if (String(meta.a || "").toUpperCase() !== validArea) continue;
    if (typeof meta.ad !== "boolean") {
      throw new Error(`Campo 'ad' inválido no caderno ${validAno}/${rawCp}.`);
    }
    const cor = String(meta.c || "").trim().toUpperCase();
    const adaptada = meta.ad;
    const suffix = adaptada ? " (adaptada)" : "";
    found.push({
      co_prova: String(rawCp),
      ano: validAno,
      area: validArea,
      cor,
      adaptada,
      label: `${rawCp} · ${cor}${suffix}`,
    });
  }

  found.sort((x, y) => {
    const adDiff = (x.adaptada ? 1 : 0) - (y.adaptada ? 1 : 0);
    if (adDiff !== 0) return adDiff;
    const cx = Object.hasOwn(COLOR_ORDER, x.cor) ? COLOR_ORDER[x.cor] : 50;
    const cy = Object.hasOwn(COLOR_ORDER, y.cor) ? COLOR_ORDER[y.cor] : 50;
    if (cx !== cy) return cx - cy;
    const nx = /^\d+$/.test(x.co_prova) ? Number(x.co_prova) : 999999;
    const ny = /^\d+$/.test(y.co_prova) ? Number(y.co_prova) : 999999;
    if (nx !== ny) return nx - ny;
    return x.co_prova < y.co_prova ? -1 : x.co_prova > y.co_prova ? 1 : 0;
  });

  return found;
}

/**
 * @param {Record<string, any>} rawItem
 * @param {string} gabarito
 * @param {string} resposta
 * @param {number} minGroupN
 * @param {string} [faixa]
 */
function extractDistratorInfo(rawItem, gabarito, resposta, minGroupN, faixa = FAIXA_DISTRATOR_PADRAO) {
  const empty = {
    faixa_distrator: /** @type {string | null} */ (null),
    n_faixa_distrator: /** @type {number | null} */ (null),
    acerto_pct: /** @type {number | null} */ (null),
    resposta_pct: /** @type {number | null} */ (null),
    distrator_principal: /** @type {string | null} */ (null),
    distrator_principal_pct: /** @type {number | null} */ (null),
    pegadinha_classica: false,
  };
  if (!VALID_OPCOES_MARCADAS.has(resposta) || rawItem.suppressed === true) {
    return empty;
  }
  const faixasMap = rawItem.faixas;
  if (!faixasMap || typeof faixasMap !== "object" || Array.isArray(faixasMap)) {
    return empty;
  }
  const band = faixasMap[faixa];
  if (!band || typeof band !== "object" || Array.isArray(band) || band.suppressed === true) {
    return empty;
  }
  if (!isStrictInt(band.n) || band.n < minGroupN) {
    return empty;
  }
  const pctMap = band.pct;
  if (!pctMap || typeof pctMap !== "object" || Array.isArray(pctMap)) {
    return empty;
  }

  const acertoPct = isStrictFiniteNumber(pctMap[gabarito]) ? pctMap[gabarito] : null;
  const respostaPct = isStrictFiniteNumber(pctMap[resposta]) ? pctMap[resposta] : null;

  /** @type {string | null} */
  let bestAlt = null;
  let bestPct = -1.0;
  for (const opt of ["A", "B", "C", "D", "E"]) {
    if (opt === gabarito) continue;
    const val = pctMap[opt];
    if (!isStrictFiniteNumber(val)) continue;
    if (val > bestPct) {
      bestPct = val;
      bestAlt = opt;
    }
  }

  if (bestAlt === null || bestPct <= 0.0) {
    return {
      faixa_distrator: faixa,
      n_faixa_distrator: band.n,
      acerto_pct: acertoPct,
      resposta_pct: respostaPct,
      distrator_principal: null,
      distrator_principal_pct: null,
      pegadinha_classica: false,
    };
  }

  const isPegadinha = resposta === bestAlt && respostaPct !== null && respostaPct > 0.0;
  return {
    faixa_distrator: faixa,
    n_faixa_distrator: band.n,
    acerto_pct: acertoPct,
    resposta_pct: respostaPct,
    distrator_principal: bestAlt,
    distrator_principal_pct: bestPct,
    pegadinha_classica: isPegadinha,
  };
}

/**
 * Executa autópsia 3PL completa de uma prova oficial ENEM com detector de pegadinhas.
 * @param {number} ano
 * @param {string} area
 * @param {string | number} coProva
 * @param {string} respostas45
 * @param {{
 *   tp_lingua?: string | number | null,
 *   data: Record<string, any>,
 *   cadernos_data: Record<string, any>,
 *   curvas_data?: Record<string, any> | null,
 * }} options
 */
export function executarAutopsiaProva(ano, area, coProva, respostas45, options) {
  const validAno = validateAno(ano);
  const validArea = validateArea(area);
  const validCoProva = validateCoProva(coProva);
  const validTp = validateTpLingua(validArea, options?.tp_lingua ?? null);
  const respClean = normalizeRespostas45(respostas45);

  const itensPayload = options?.data;
  const cadPayload = options?.cadernos_data;
  const curvasData = options?.curvas_data ?? null;

  if (!itensPayload || typeof itensPayload !== "object" || Array.isArray(itensPayload)) {
    throw new Error("Catálogo de itens ENEM inválido.");
  }
  if (!cadPayload || typeof cadPayload !== "object" || Array.isArray(cadPayload)) {
    throw new Error("Catálogo de cadernos ENEM inválido.");
  }

  const minGroupN = resolveMinGroupN(itensPayload);
  const cadAnos = cadPayload.anos;
  const ordens = cadPayload.ordens;
  if (
    !cadAnos ||
    typeof cadAnos !== "object" ||
    Array.isArray(cadAnos) ||
    !Array.isArray(ordens)
  ) {
    throw new Error("Catálogo de cadernos inválido: 'anos' ou 'ordens' ausentes.");
  }
  const provasAno = cadAnos[String(validAno)];
  if (!provasAno || typeof provasAno !== "object" || !(validCoProva in provasAno)) {
    throw new Error(`Caderno CO_PROVA=${validCoProva} não encontrado para o ano ${validAno}.`);
  }
  const meta = provasAno[validCoProva];
  if (!meta || typeof meta !== "object" || Array.isArray(meta)) {
    throw new Error(`Metadados inválidos para caderno ${validAno}/${validCoProva}.`);
  }
  const metaArea = String(meta.a || "").toUpperCase();
  if (metaArea !== validArea) {
    throw new Error(
      `Caderno CO_PROVA=${validCoProva} pertence à área ${metaArea}, não ${validArea}.`,
    );
  }
  if (typeof meta.ad !== "boolean") {
    throw new Error(`Campo 'ad' inválido para caderno ${validAno}/${validCoProva}.`);
  }
  if (!isStrictInt(meta.o) || meta.o < 0 || meta.o >= ordens.length) {
    throw new Error(`Índice de ordenação inválido para caderno ${validAno}/${validCoProva}.`);
  }
  const seq = ordens[meta.o];
  if (!Array.isArray(seq)) {
    throw new Error(`Sequência de itens inválida para caderno ${validAno}/${validCoProva}.`);
  }

  const cor = String(meta.c || "").trim().toUpperCase();
  const adaptada = meta.ad;

  /** @type {Array<[number, number]>} */
  const posItems = [];
  for (const row of seq) {
    if (!Array.isArray(row) || row.length !== 3) {
      throw new Error(`Tupla de item inválida no caderno ${validAno}/${validCoProva}.`);
    }
    const [pos, coItem, itemTp] = row;
    if (!isStrictInt(pos) || pos < 1 || pos > 180) {
      throw new Error(`Posição inválida no caderno ${validAno}/${validCoProva}: ${String(pos)}.`);
    }
    if (!isStrictInt(coItem) || coItem <= 0) {
      throw new Error(`CO_ITEM inválido no caderno ${validAno}/${validCoProva}: ${String(coItem)}.`);
    }
    if (itemTp !== null && itemTp !== "0" && itemTp !== "1") {
      throw new Error(`TP_LINGUA inválido no caderno ${validAno}/${validCoProva}: ${String(itemTp)}.`);
    }
    if (validArea === "LC") {
      if (itemTp === null || itemTp === validTp) {
        posItems.push([pos, coItem]);
      }
    } else {
      posItems.push([pos, coItem]);
    }
  }

  posItems.sort((x, y) => x[0] - y[0]);
  /** @type {Set<number>} */
  const seenPositions = new Set();
  for (const [pos] of posItems) {
    if (seenPositions.has(pos)) {
      throw new Error(
        `Posição duplicada ${pos} no caderno ${validAno}/${validCoProva} (${validArea}, tp_lingua=${String(validTp)}).`,
      );
    }
    seenPositions.add(pos);
  }
  if (posItems.length !== EXPECTED_QUESTOES_AREA) {
    throw new Error(
      `Caderno ${validAno}/${validCoProva} (${validArea}, tp_lingua=${String(validTp)}) produziu ${posItems.length} itens (esperado: ${EXPECTED_QUESTOES_AREA}).`,
    );
  }

  const itAnos = itensPayload.anos;
  if (!itAnos || typeof itAnos !== "object" || Array.isArray(itAnos)) {
    throw new Error("Catálogo de itens inválido: campo 'anos' ausente.");
  }
  const yrData = itAnos[String(validAno)];
  if (!yrData || typeof yrData !== "object" || !Array.isArray(yrData.itens)) {
    throw new Error(`Ano ${validAno} ausente ou inválido no catálogo de itens ENEM.`);
  }

  /** @type {Map<number, Record<string, any>>} */
  const itemIndex = new Map();
  for (const entry of yrData.itens) {
    if (!entry || typeof entry !== "object" || Array.isArray(entry)) continue;
    if (String(entry.area || "").toUpperCase() !== validArea) continue;
    if (isStrictInt(entry.co_item) && entry.co_item > 0) {
      itemIndex.set(entry.co_item, entry);
    }
  }

  /** @type {Array<import("./tri-3pl.js").ItemTri3pl>} */
  const itens3pl = [];
  /** @type {Array<Record<string, any>>} */
  const rawItemsOrdered = [];
  /** @type {number[]} */
  const coItemsOrdered = [];

  for (const [pos, coItem] of posItems) {
    const rawIt = itemIndex.get(coItem);
    if (!rawIt) {
      throw new Error(
        `CO_ITEM=${coItem} (pos ${pos}) do caderno ${validAno}/${validCoProva} ausente no catálogo de itens.`,
      );
    }
    const gabRaw = String(rawIt.gabarito || "").trim().toUpperCase();
    if (!VALID_GAB_CHARS.has(gabRaw)) {
      throw new Error(`Gabarito inválido no item ${coItem}: ${gabRaw}.`);
    }
    const abanRaw = rawIt.in_item_aban === undefined ? false : rawIt.in_item_aban;
    if (typeof abanRaw !== "boolean") {
      throw new Error(`in_item_aban inválido no item ${coItem}: ${String(abanRaw)}.`);
    }
    const isAban = abanRaw || gabRaw === "X";
    itens3pl.push({
      a: isAban ? null : rawIt.a,
      b: isAban ? null : rawIt.b,
      c: isAban ? null : rawIt.c,
      aban: isAban,
      gab: gabRaw,
      posicao: pos,
    });
    rawItemsOrdered.push(rawIt);
    coItemsOrdered.push(coItem);
  }

  const triRes = estimarTri3pl({
    area: validArea,
    respostas: respClean,
    itens: itens3pl,
  });

  /** @type {number | null} */
  let curvaAnoRef = null;
  /** @type {number | null} */
  let curvaN = null;
  /** @type {number | null} */
  let curvaP10 = null;
  /** @type {number | null} */
  let curvaP50 = null;
  /** @type {number | null} */
  let curvaP90 = null;
  /** @type {"abaixo_p10" | "dentro_p10_p90" | "acima_p90" | null} */
  let posicaoVsFaixa = null;

  if (curvasData !== null && curvasData !== undefined) {
    if (!curvasData || typeof curvasData !== "object" || !Array.isArray(curvasData.faixas)) {
      throw new Error("Payload de curvas empíricas ENEM inválido.");
    }
    const curvaComp = consultarCurvaEmpirica(validArea, triRes.acertos, curvasData);
    let refYrEntry = curvaComp.por_ano[String(validAno)] ?? null;
    if (!refYrEntry) {
      const keys = Object.keys(curvaComp.por_ano).sort((x, y) => Number(x) - Number(y));
      if (keys.length > 0) {
        refYrEntry = curvaComp.por_ano[keys[keys.length - 1]];
      }
    }
    if (refYrEntry) {
      curvaAnoRef = refYrEntry.ano;
      curvaN = refYrEntry.n;
      curvaP10 = refYrEntry.p10;
      curvaP50 = refYrEntry.p50;
      curvaP90 = refYrEntry.p90;
      if (triRes.nota_estimada < curvaP10) {
        posicaoVsFaixa = "abaixo_p10";
      } else if (triRes.nota_estimada > curvaP90) {
        posicaoVsFaixa = "acima_p90";
      } else {
        posicaoVsFaixa = "dentro_p10_p90";
      }
    }
  }

  /** @type {ErroAutopsiaItem[]} */
  const erros = [];
  /** @type {CardErroSm2Export[]} */
  const cardsSm2 = [];
  let totalPegadinhas = 0;

  for (const imp of triRes.top_erros_custo_coerencia) {
    const rawIt = rawItemsOrdered[imp.indice];
    const coItem = coItemsOrdered[imp.indice];
    const rawHab = rawIt.co_habilidade;
    const coHab = isStrictInt(rawHab) && rawHab >= 1 && rawHab <= 30 ? rawHab : null;
    const habLabel = formatHabilidade(coHab);

    const dist = extractDistratorInfo(rawIt, imp.gabarito, imp.resposta, minGroupN);
    if (dist.pegadinha_classica) {
      totalPegadinhas += 1;
    }

    erros.push({
      indice: imp.indice,
      posicao: imp.posicao,
      co_item: coItem,
      resposta: imp.resposta,
      gabarito: imp.gabarito,
      a: imp.a,
      b: imp.b,
      c: imp.c,
      co_habilidade: coHab,
      habilidade: habLabel,
      nota_com_acerto: imp.nota_com_acerto,
      delta_se_acertar: imp.delta_se_acertar,
      faixa_distrator: dist.faixa_distrator,
      n_faixa_distrator: dist.n_faixa_distrator,
      acerto_pct: dist.acerto_pct,
      resposta_pct: dist.resposta_pct,
      distrator_principal: dist.distrator_principal,
      distrator_principal_pct: dist.distrator_principal_pct,
      pegadinha_classica: dist.pegadinha_classica,
    });

    const cardId =
      validArea === "LC"
        ? `enem-${validAno}-lc-${validCoProva}-l${validTp}-q${imp.posicao}`
        : `enem-${validAno}-${validArea.toLowerCase()}-${validCoProva}-q${imp.posicao}`;
    cardsSm2.push({
      id: cardId,
      year: validAno,
      area: validArea,
      co_prova: validCoProva,
      posicao: imp.posicao,
      co_item: coItem,
      habilidade: habLabel,
      gabarito: imp.gabarito,
      resposta_marcada: imp.resposta,
      custo_coerencia_pts: imp.delta_se_acertar,
      b: imp.b,
      pegadinha: dist.pegadinha_classica,
    });
  }

  return {
    ano: validAno,
    area: validArea,
    co_prova: validCoProva,
    cor,
    adaptada,
    tp_lingua: validTp,
    alpha: triRes.alpha,
    beta: triRes.beta,
    theta_hat: triRes.theta_hat,
    nota_estimada: triRes.nota_estimada,
    acertos: triRes.acertos,
    itens_validos: triRes.itens_validos,
    itens_anulados: triRes.itens_anulados,
    b_medio_acertos: triRes.b_medio_acertos,
    b_medio_erros: triRes.b_medio_erros,
    faixa_nota_estimada: triRes.theta_hat !== null ? classificarFaixaNota(triRes.nota_estimada) : null,
    curva_ano_ref: curvaAnoRef,
    curva_n: curvaN,
    curva_p10: curvaP10,
    curva_p50: curvaP50,
    curva_p90: curvaP90,
    posicao_vs_faixa: posicaoVsFaixa,
    total_pegadinhas: totalPegadinhas,
    erros,
    top5_erros: erros.slice(0, 5),
    cards_sm2: cardsSm2,
    nota_zero_copyright: NOTA_ZERO_COPYRIGHT_AUTOPSIA,
  };
}
