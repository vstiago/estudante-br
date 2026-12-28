// @ts-check
/**
 * Serialização Zero-PII de parâmetros da calculadora em URL fragment (`#<slug>&s=...`).
 * Nunca usa query string (`?`) para que nenhum parâmetro chegue a servidores HTTP.
 */

import { containsPiiInInput } from "../vendor/ecobr/pii-guard.js";
import {
  MAX_SHARE_PAYLOAD_CHARS as CORE_MAX_SHARE_PAYLOAD_CHARS,
  decodeSharePayload,
  encodeSharePayload,
} from "../vendor/ecobr/share-state-core.js";
import { detectPII } from "./money.js";

/**
 * @typedef {object} EnemEditionInput
 * @property {number | string} ano
 * @property {number | string} [linguagens]
 * @property {number | string} [humanas]
 * @property {number | string} [natureza]
 * @property {number | string} [matematica]
 * @property {number | string} [redacao]
 * @property {boolean} [treineiro]
 */

/**
 * @typedef {object} CompactEnemEdition
 * @property {number} a
 * @property {string} l
 * @property {string} h
 * @property {string} n
 * @property {string} m
 * @property {string} r
 * @property {boolean} t
 */

/**
 * @typedef {object} SharePayloadV1
 * @property {number} v
 * @property {string} t
 * @property {string} [c]
 * @property {string} [m]
 * @property {Record<string, unknown>} [f]
 * @property {CompactEnemEdition[]} [e]
 */

/**
 * @typedef {object} EncodeShareFragmentOptions
 * @property {string} slug
 * @property {string | null} [competencia]
 * @property {string | null} [submode]
 * @property {Record<string, unknown>} [fields]
 * @property {readonly EnemEditionInput[] | null} [enemEditions]
 */

/**
 * @typedef {object} DecodedEnemEdition
 * @property {number} ano
 * @property {string} linguagens
 * @property {string} humanas
 * @property {string} natureza
 * @property {string} matematica
 * @property {string} redacao
 * @property {boolean} treineiro
 */

/**
 * @typedef {object} DecodedShareData
 * @property {string | null} competencia
 * @property {string | null} submode
 * @property {Record<string, unknown>} fields
 * @property {DecodedEnemEdition[] | null} enemEditions
 */

/**
 * @typedef {object} DecodedShareResult
 * @property {string} slug
 * @property {DecodedShareData | null} shared
 */

/**
 * @typedef {object} BuildShareUrlOptions
 * @property {string} [baseUrl]
 * @property {string} slug
 * @property {string | null} [competencia]
 * @property {string | null} [submode]
 * @property {Record<string, unknown>} [fields]
 * @property {readonly EnemEditionInput[] | null} [enemEditions]
 */

export const MAX_SHARE_PAYLOAD_CHARS = CORE_MAX_SHARE_PAYLOAD_CHARS;

export const SHARE_PII_DENYLIST_RE =
  /^(cpf|nis|pis|pasep|nit|cnpj|nome|name|full_name|primeiro_nome|sobrenome|nome_aluno|nome_completo|nome_estudante|nome_mae|nome_pai|mae|pai|endereco|address|logradouro|rg|telefone|celular|phone|email|cep|data_nascimento|birth_date|codigo_familiar|numero_cadunico|numero_cie|numero_dne|inscricao_enem|numero_enem|numero_inscricao_enem|nu_inscricao|nu_sequencial|co_escola|id_jovem_codigo|laudo_numero|cid|cid10|cid11|ctps|titulo_eleitor|titulo_eleitoral|matricula|numero_matricula|ra|registro_academico|chave_pix|pix|conta_bancaria|numero_conta|agencia|contrato_fies|numero_contrato|numero_tce|numero_protocolo|senha|token|redacao-rascunho|texto_rascunho|rascunho)$/i;

/**
 * @param {unknown} value
 * @param {string} [keyHint]
 * @param {Set<object>} [seen]
 * @returns {void}
 */
function assertNoPiiPayload(value, keyHint = "", seen = new Set()) {
  if (keyHint && SHARE_PII_DENYLIST_RE.test(String(keyHint))) {
    throw new Error(`Campo proibido pela política Zero-PII: ${keyHint}`);
  }
  if (value === null || value === undefined) return;
  if (typeof value === "string") {
    const hits = detectPII(value);
    if (hits.length > 0) {
      throw new Error(
        `Possível dado pessoal (${hits.join(", ")}) bloqueado pela política Zero-PII.`,
      );
    }
    const coreReason = containsPiiInInput(value);
    if (coreReason) {
      throw new Error(`Política Zero-PII: ${coreReason}`);
    }
    return;
  }
  if (typeof value !== "object") return;
  if (seen.has(value)) return;
  seen.add(value);
  if (Array.isArray(value)) {
    for (const item of value) {
      assertNoPiiPayload(item, "", seen);
    }
    return;
  }
  for (const [k, v] of Object.entries(value)) {
    assertNoPiiPayload(v, k, seen);
  }
}

/**
 * @param {Record<string, unknown> | null | undefined} fields
 * @returns {Record<string, unknown>}
 */
function compactFieldsObject(fields) {
  /** @type {Record<string, unknown>} */
  const out = {};
  if (!fields || typeof fields !== "object") return out;
  for (const [k, v] of Object.entries(fields)) {
    if (SHARE_PII_DENYLIST_RE.test(k)) {
      throw new Error(`Campo proibido pela política Zero-PII: ${k}`);
    }
    if (v === undefined || v === null || v === "" || v === false) continue;
    out[k] = v;
  }
  return out;
}

/**
 * @param {EncodeShareFragmentOptions} options
 * @returns {string}
 */
export function encodeShareFragment({
  slug,
  competencia = null,
  submode = null,
  fields = {},
  enemEditions = null,
}) {
  const cleanSlug = String(slug || "").trim();
  if (!/^[a-z0-9-]+$/.test(cleanSlug)) {
    throw new Error(`Slug inválido para compartilhamento: ${slug}`);
  }
  /** @type {SharePayloadV1} */
  const payload = {
    v: 1,
    t: cleanSlug,
  };
  if (competencia) payload.c = String(competencia);
  if (submode) payload.m = String(submode);
  const compactFields = compactFieldsObject(fields);
  if (Object.keys(compactFields).length > 0) payload.f = compactFields;
  if (cleanSlug === "sisu" && Array.isArray(enemEditions) && enemEditions.length > 0) {
    payload.e = enemEditions.slice(0, 3).map((ed) => ({
      a: Number(ed.ano),
      l: String(ed.linguagens ?? ""),
      h: String(ed.humanas ?? ""),
      n: String(ed.natureza ?? ""),
      m: String(ed.matematica ?? ""),
      r: String(ed.redacao ?? ""),
      t: Boolean(ed.treineiro),
    }));
  }

  assertNoPiiPayload(payload);
  const token = encodeSharePayload(payload, { maxChars: MAX_SHARE_PAYLOAD_CHARS });
  if (token.length > MAX_SHARE_PAYLOAD_CHARS) {
    throw new Error(
      `Configuração longa demais (${token.length} > ${MAX_SHARE_PAYLOAD_CHARS} caracteres).`,
    );
  }
  return `#${cleanSlug}&s=${token}`;
}

/**
 * @param {string | null | undefined} rawHash
 * @returns {DecodedShareResult | null}
 */
export function decodeShareFragment(rawHash) {
  const hash = String(rawHash || "").replace(/^#/, "").trim();
  if (!hash) return null;

  const parts = hash.split("&");
  const headSlug = decodeURIComponent(parts[0] || "").trim();
  let encodedToken = null;
  for (let i = 1; i < parts.length; i += 1) {
    const [k, ...rest] = parts[i].split("=");
    if (k === "s" && rest.length > 0) {
      encodedToken = rest.join("=");
      break;
    }
  }

  if (!encodedToken) {
    return /^[a-z0-9-]+$/.test(headSlug) ? { slug: headSlug, shared: null } : null;
  }

  if (encodedToken.length > MAX_SHARE_PAYLOAD_CHARS) {
    return null;
  }

  try {
    const payload = decodeSharePayload(encodedToken, { maxChars: MAX_SHARE_PAYLOAD_CHARS });
    if (!payload || payload.v !== 1 || typeof payload.t !== "string") {
      return null;
    }
    if (!/^[a-z0-9-]+$/.test(payload.t)) return null;
    assertNoPiiPayload(payload);

    const enemEditions = Array.isArray(payload.e)
      ? payload.e.slice(0, 3).map((rawEd) => {
          const ed = /** @type {Record<string, unknown>} */ (rawEd);
          return {
            ano: Number(ed.a ?? ed.ano ?? 2026),
            linguagens: String(ed.l ?? ed.linguagens ?? "0"),
            humanas: String(ed.h ?? ed.humanas ?? "0"),
            natureza: String(ed.n ?? ed.natureza ?? "0"),
            matematica: String(ed.m ?? ed.matematica ?? "0"),
            redacao: String(ed.r ?? ed.redacao ?? "0"),
            treineiro: Boolean(ed.t ?? ed.treineiro ?? false),
          };
        })
      : null;

    return {
      slug: payload.t,
      shared: {
        competencia: typeof payload.c === "string" ? payload.c : null,
        submode: typeof payload.m === "string" ? payload.m : null,
        fields:
          payload.f && typeof payload.f === "object" && !Array.isArray(payload.f)
            ? /** @type {Record<string, unknown>} */ (payload.f)
            : {},
        enemEditions,
      },
    };
  } catch {
    return null;
  }
}

/**
 * @param {BuildShareUrlOptions} options
 * @returns {string}
 */
export function buildShareUrl({
  baseUrl = "https://vstiago.github.io/estudante-br/",
  slug,
  competencia = null,
  submode = null,
  fields = {},
  enemEditions = null,
}) {
  const cleanBase = String(baseUrl || "").split("#")[0].split("?")[0];
  const fragment = encodeShareFragment({ slug, competencia, submode, fields, enemEditions });
  return `${cleanBase}${fragment}`;
}
