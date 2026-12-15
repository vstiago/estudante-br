/**
 * Serialização Zero-PII de parâmetros da calculadora exclusivamente em URL fragment (`#<slug>&s=...`).
 * Nunca usa query string (`?`) para que nenhum parâmetro chegue a servidores HTTP.
 */

import { detectPII } from "./money.js";

export const MAX_SHARE_PAYLOAD_CHARS = 4096;

export const SHARE_PII_DENYLIST_RE =
  /^(cpf|nis|pis|pasep|nit|cnpj|nome|name|full_name|primeiro_nome|sobrenome|nome_aluno|nome_completo|nome_estudante|nome_mae|nome_pai|mae|pai|endereco|address|logradouro|rg|telefone|celular|phone|email|cep|data_nascimento|birth_date|codigo_familiar|numero_cadunico|numero_cie|numero_dne|inscricao_enem|numero_enem|numero_inscricao_enem|id_jovem_codigo|laudo_numero|cid|cid10|cid11|ctps|titulo_eleitor|titulo_eleitoral|matricula|numero_matricula|ra|registro_academico|chave_pix|pix|conta_bancaria|numero_conta|agencia|contrato_fies|numero_contrato|numero_tce|numero_protocolo|senha|token|redacao-rascunho|texto_rascunho|rascunho)$/i;

function assertNoPiiPayload(value, keyHint = "", seen = new Set()) {
  if (keyHint && SHARE_PII_DENYLIST_RE.test(String(keyHint))) {
    throw new Error(`Campo proibido pela política Zero-PII: ${keyHint}`);
  }
  if (value === null || value === undefined) return;
  if (typeof value === "string") {
    const hits = detectPII(value);
    if (hits.length > 0) {
      throw new Error(
        `Possível dado pessoal (${hits.join(", ")}) bloqueado no link compartilhado.`,
      );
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

function bytesToBase64Url(bytes) {
  let bin = "";
  for (let i = 0; i < bytes.length; i++) {
    bin += String.fromCharCode(bytes[i]);
  }
  const b64 = btoa(bin);
  return b64.replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
}

function base64UrlToBytes(b64Url) {
  const clean = String(b64Url || "")
    .replace(/-/g, "+")
    .replace(/_/g, "/");
  const pad = clean.length % 4 === 0 ? "" : "=".repeat(4 - (clean.length % 4));
  const bin = atob(clean + pad);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    out[i] = bin.charCodeAt(i);
  }
  return out;
}

function compactFieldsObject(fields) {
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

  const jsonText = JSON.stringify(payload);
  const encodedBytes = new TextEncoder().encode(jsonText);
  const token = bytesToBase64Url(encodedBytes);
  if (token.length > MAX_SHARE_PAYLOAD_CHARS) {
    throw new Error(
      `Configuração longa demais (${token.length} > ${MAX_SHARE_PAYLOAD_CHARS} caracteres).`,
    );
  }
  return `#${cleanSlug}&s=${token}`;
}

export function decodeShareFragment(rawHash) {
  const hash = String(rawHash || "").replace(/^#/, "").trim();
  if (!hash) return null;

  const parts = hash.split("&");
  const headSlug = decodeURIComponent(parts[0] || "").trim();
  let encodedToken = null;
  for (let i = 1; i < parts.length; i++) {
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
    const bytes = base64UrlToBytes(encodedToken);
    const jsonText = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
    const payload = JSON.parse(jsonText);
    if (!payload || typeof payload !== "object" || payload.v !== 1 || typeof payload.t !== "string") {
      return null;
    }
    if (!/^[a-z0-9-]+$/.test(payload.t)) return null;
    assertNoPiiPayload(payload);

    const enemEditions = Array.isArray(payload.e)
      ? payload.e.slice(0, 3).map((ed) => ({
          ano: Number(ed.a ?? ed.ano ?? 2026),
          linguagens: String(ed.l ?? ed.linguagens ?? "0"),
          humanas: String(ed.h ?? ed.humanas ?? "0"),
          natureza: String(ed.n ?? ed.natureza ?? "0"),
          matematica: String(ed.m ?? ed.matematica ?? "0"),
          redacao: String(ed.r ?? ed.redacao ?? "0"),
          treineiro: Boolean(ed.t ?? ed.treineiro ?? false),
        }))
      : null;

    return {
      slug: payload.t,
      shared: {
        competencia: typeof payload.c === "string" ? payload.c : null,
        submode: typeof payload.m === "string" ? payload.m : null,
        fields: payload.f && typeof payload.f === "object" && !Array.isArray(payload.f) ? payload.f : {},
        enemEditions,
      },
    };
  } catch {
    return null;
  }
}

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
