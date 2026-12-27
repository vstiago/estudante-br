// @ts-check
/**
 * Adaptador de Cartão Visual PNG offline do estudante-br sobre ecobr-kit/share-card.js.
 */

import {
  CARD_PALETTES,
  buildSafeCardPayload as coreBuildSafeCardPayload,
  downloadResultCardPng as coreDownloadResultCardPng,
  renderResultCardToCanvas as coreRenderResultCardToCanvas,
  stripOpaqueShareFragmentToken,
} from "../vendor/ecobr/share-card.js";
import { detectPII } from "./money.js";

/**
 * @typedef {object} EstudanteShareCardInput
 * @property {string} [slug]
 * @property {string} [title]
 * @property {string} [subtitle]
 * @property {string} [category]
 * @property {string} [competencia]
 * @property {readonly string[]} [highlights]
 * @property {string} [legalBasis]
 * @property {string} [shareUrl]
 */

/**
 * @typedef {object} EstudanteSafeCardPayload
 * @property {string} siteId
 * @property {string} appName
 * @property {string} slug
 * @property {string} title
 * @property {string} subtitle
 * @property {string} category
 * @property {string} competencia
 * @property {string[]} highlights
 * @property {string} legalBasis
 * @property {string} qrUrl
 * @property {string} routeLabel
 */

/**
 * @typedef {{ ok: true, payload: EstudanteSafeCardPayload } | { ok: false, error: string }} EstudanteSafeCardResult
 */

/**
 * @typedef {object} RenderCardOptions
 * @property {"square" | "landscape"} [format]
 */

/**
 * @typedef {object} DownloadCardOptions
 * @property {"square" | "landscape"} [format]
 * @property {string} [filename]
 * @property {Document | null} [doc]
 */

const ESTUDANTE_PALETTE = Object.freeze({
  ...CARD_PALETTES.estudante,
  accent: "#234FA8",
});

/**
 * @typedef {object} RedacaoGargaloCardInput
 * @property {number} [ano_referencia]
 * @property {string} [proxima_faixa]
 * @property {boolean} [teto_atingido]
 * @property {{ codigo?: string, gap_vs_referencia?: number } | null} [gargalo_principal]
 */

const VALID_REDACAO_CODIGOS = new Set(["C1", "C2", "C3", "C4", "C5"]);
const VALID_REDACAO_FAIXAS = new Set(["<500", "500-600", "600-700", "700-800", "800+"]);

/**
 * Formata uma linha curta Zero-PII (sem texto do rascunho) para o Cartão PNG de Redação.
 * @param {RedacaoGargaloCardInput | null | undefined} comparativo
 * @returns {string}
 */
export function formatRedacaoGargaloCardLine(comparativo) {
  if (!comparativo || typeof comparativo !== "object") return "";
  const anoRaw = comparativo.ano_referencia;
  const ano =
    typeof anoRaw === "number" && Number.isInteger(anoRaw) && anoRaw >= 2009 ? anoRaw : 2025;
  if (comparativo.teto_atingido === true) {
    return `ENEM ${ano}: teto atingido (1000/1000)`;
  }
  const principal = comparativo.gargalo_principal;
  if (!principal || typeof principal !== "object") return "";
  const gap = principal.gap_vs_referencia;
  if (typeof gap !== "number" || !Number.isFinite(gap)) return "";
  if (gap >= 0) {
    const rawFaixa = typeof comparativo.proxima_faixa === "string" ? comparativo.proxima_faixa : "";
    const faixa = VALID_REDACAO_FAIXAS.has(rawFaixa) ? rawFaixa.replace("-", "–") : "";
    const prefix = gap === 0 ? "Na média" : "Acima da média";
    return faixa ? `${prefix} ${faixa}` : `${prefix} ENEM ${ano}`;
  }
  const codigo =
    typeof principal.codigo === "string" ? principal.codigo.trim().toUpperCase() : "";
  return VALID_REDACAO_CODIGOS.has(codigo) ? `Gargalo ENEM ${ano}: ${codigo}` : "";
}

/**
 * @param {EstudanteShareCardInput} [options]
 * @returns {EstudanteSafeCardResult}
 */
export function buildSafeCardPayload({
  slug = "sisu",
  title = "estudante-br",
  subtitle = "",
  category = "Simulador Cívico Offline",
  competencia = "",
  highlights = [],
  legalBasis = "",
  shareUrl = "",
} = {}) {
  const safeSlug = String(slug || "sisu").replace(/[^a-z0-9-]/gi, "") || "sisu";
  if (
    detectPII(title).length > 0 ||
    detectPII(subtitle).length > 0 ||
    detectPII(category).length > 0 ||
    detectPII(legalBasis).length > 0 ||
    detectPII(stripOpaqueShareFragmentToken(shareUrl)).length > 0
  ) {
    return {
      ok: false,
      error: "Cartão bloqueado para proteger sua privacidade: remova dados pessoais antes de exportar.",
    };
  }

  const preFiltered = (Array.isArray(highlights) ? highlights : []).filter(
    (line) => detectPII(line).length === 0,
  );

  return coreBuildSafeCardPayload({
    siteId: "estudante",
    appName: "estudante-br",
    slug: safeSlug,
    title,
    subtitle,
    category,
    competencia,
    highlights: preFiltered,
    legalBasis:
      legalBasis || "Base normativa oficial atualizada · Consulte sempre os editais vigentes.",
    shareUrl,
    defaultBaseUrl: ESTUDANTE_PALETTE.defaultBaseUrl,
  });
}

/**
 * @param {HTMLCanvasElement} canvas
 * @param {EstudanteSafeCardPayload} payload
 * @param {RenderCardOptions} [options]
 * @returns {HTMLCanvasElement}
 */
export function renderResultCardToCanvas(canvas, payload, { format = "square" } = {}) {
  return coreRenderResultCardToCanvas(canvas, payload, {
    format,
    palette: ESTUDANTE_PALETTE,
  });
}

/**
 * @param {EstudanteSafeCardPayload} payload
 * @param {DownloadCardOptions} [options]
 * @returns {Promise<string>}
 */
export async function downloadResultCardPng(
  payload,
  { format = "square", filename = "", doc = null } = {},
) {
  const resolved = coreDownloadResultCardPng(payload, {
    format,
    filename: filename || `estudante-br-${payload.slug}-${format}.png`,
    palette: ESTUDANTE_PALETTE,
    doc,
  });
  if (!resolved?.ok) {
    throw new Error(resolved?.error || "Canvas indisponível para exportar PNG.");
  }
  return resolved.filename;
}
