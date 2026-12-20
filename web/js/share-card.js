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

const ESTUDANTE_PALETTE = Object.freeze({
  ...CARD_PALETTES.estudante,
  accent: "#234FA8",
});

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

export function renderResultCardToCanvas(canvas, payload, { format = "square" } = {}) {
  return coreRenderResultCardToCanvas(canvas, payload, {
    format,
    palette: ESTUDANTE_PALETTE,
  });
}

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
