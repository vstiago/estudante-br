/**
 * Consulta determinística offline às Escolas de Educação Básica por UF (Censo + IDEB).
 * Baixa o shard estadual sob demanda, verifica SHA-256 antes de descomprimir e nunca armazena PII.
 * Paridade 100% com src/estudante_br/basica/escolas.py.
 */

import { AVISO_LEGAL_CATALOGOS, foldText } from "./money.js";
import { decompressCatalogBytes } from "./sisu-simulador.js";

export const REDE_BY_CODE = {
  1: "federal",
  2: "estadual",
  3: "municipal",
  4: "privada",
};

const CODE_BY_REDE = {
  federal: 1,
  estadual: 2,
  municipal: 3,
  privada: 4,
};

const LOC_BY_CODE = {
  1: "urbana",
  2: "rural",
};

const CODE_BY_LOC = {
  urbana: 1,
  rural: 2,
};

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

const ETAPA_MASK_BY_KEY = Object.fromEntries(ETAPA_BIT_LABELS.map(([key, bit]) => [key, bit]));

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

export const BIT_AEE = 1;
export const BIT_ACESSIBILIDADE = 2;
export const BIT_BIBLIOTECA = 4;
export const BIT_INTERNET = 8;
export const BIT_QUADRA = 16;
export const BIT_PSICOLOGO = 64;
export const BIT_ASSIST_SOCIAL = 128;

const ESCOLAS_SHARD_CACHE_NAME = "estudante-br-escolas-shards-v1";
const _ufMemoryCache = new Map();

function compareAscii(a, b) {
  return a < b ? -1 : a > b ? 1 : 0;
}

function decodeEtapas(mask) {
  const out = [];
  for (const [, bit, label] of ETAPA_BIT_LABELS) {
    if ((mask & bit) !== 0) out.push(label);
  }
  return out;
}

function decodeRecursos(mask) {
  const out = [];
  for (const [bit, label] of RECURSO_BIT_LABELS) {
    if ((mask & bit) !== 0) out.push(label);
  }
  return out;
}

function extractIdebMax2025(ideb) {
  if (!Array.isArray(ideb) || ideb.length === 0) return null;
  let best = null;
  for (const idx of [0, 2, 4]) {
    const val = idx < ideb.length ? ideb[idx] : null;
    if (val !== null && val !== undefined && Number.isFinite(val)) {
      if (best === null || val > best) best = val;
    }
  }
  return best;
}

export async function computeSha256Hex(uint8Bytes) {
  if (!globalThis.crypto?.subtle) {
    throw new Error("Web Crypto SubtleCrypto indisponível para verificação SHA-256.");
  }
  const digest = await globalThis.crypto.subtle.digest("SHA-256", uint8Bytes);
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

function _buildShardCandidateUrls(entry, releaseTag, options = {}) {
  if (Array.isArray(options.urls) && options.urls.length > 0) {
    return options.urls;
  }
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
  let cacheHandle = null;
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
            new Response(rawBytes, {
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

  const munFold = entrada.municipio_busca ? foldText(entrada.municipio_busca) : null;
  const munIdxSet = munFold !== null ? new Set() : null;
  if (munIdxSet) {
    tMuns.forEach((m, idx) => {
      if (foldText(m).includes(munFold)) munIdxSet.add(idx);
    });
  }

  const termoFold = entrada.termo_busca ? foldText(entrada.termo_busca) : null;
  const bairroIdxSet = termoFold !== null ? new Set() : null;
  if (bairroIdxSet) {
    tBairros.forEach((b, idx) => {
      if (foldText(b).includes(termoFold)) bairroIdxSet.add(idx);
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
    const { row, bairroVal, max2025, ideb } = item;
    return {
      co_entidade: Number(row[0]),
      escola: String(row[1]),
      municipio: tMuns[Number(row[2])],
      bairro: bairroVal,
      uf: shardUf,
      rede: REDE_BY_CODE[Number(row[4])] || "privada",
      localizacao: LOC_BY_CODE[Number(row[5])] || "urbana",
      etapas: decodeEtapas(Number(row[6])),
      recursos: decodeRecursos(Number(row[7])),
      matriculas_basica: Number(row[8]),
      ideb_ai_2025: ideb && ideb.length > 0 ? ideb[0] : null,
      ideb_ai_2023: ideb && ideb.length > 1 ? ideb[1] : null,
      ideb_af_2025: ideb && ideb.length > 2 ? ideb[2] : null,
      ideb_af_2023: ideb && ideb.length > 3 ? ideb[3] : null,
      ideb_em_2025: ideb && ideb.length > 4 ? ideb[4] : null,
      ideb_em_2023: ideb && ideb.length > 5 ? ideb[5] : null,
      ideb_melhor_2025: max2025,
      possui_ideb: ideb !== null && ideb !== undefined,
    };
  });

  const totalComIdeb = matched.filter((item) => item.ideb !== null && item.ideb !== undefined).length;

  const alertas = [];
  if (escolas.length === 0) {
    alertas.push(`Nenhuma escola encontrada em ${shardUf} para os filtros informados.`);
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
    escolas,
    alertas,
    aviso_legal: AVISO_LEGAL_CATALOGOS,
  };
}
