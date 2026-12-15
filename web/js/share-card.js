/**
 * Gerador offline de Cartão Visual PNG (Zero-PII) via Canvas 2D.
 * Renderiza resumos anonimizados + QR Code ISO/IEC 18004 diretamente no navegador,
 * sem envio de rede, sem fontes externas e sem dados pessoais identificáveis.
 */

import { detectPII } from "./money.js";
import { encodeQrMatrix } from "./qrcode.js";

const DEFAULT_CANONICAL_BASE = "https://vstiago.github.io/estudante-br/";

function cleanLine(text, maxLen = 104) {
  const normalized = String(text ?? "")
    .replace(/\s+/g, " ")
    .trim();
  if (!normalized) return "";
  return normalized.length > maxLen ? `${normalized.slice(0, maxLen - 3).trimEnd()}...` : normalized;
}

function wrapCanvasLines(ctx, text, maxWidth, maxLines = 2) {
  const words = cleanLine(text, 240).split(" ").filter(Boolean);
  const lines = [];
  let cur = "";
  for (const w of words) {
    const candidate = cur ? `${cur} ${w}` : w;
    if (ctx.measureText(candidate).width <= maxWidth || !cur) {
      cur = candidate;
    } else {
      lines.push(cur);
      cur = w;
      if (lines.length >= maxLines - 1) {
        const consumed = lines.join(" ").split(" ").filter(Boolean).length;
        const rest = words.slice(consumed).join(" ");
        let tail = rest;
        while (ctx.measureText(tail).width > maxWidth && tail.length > 10) {
          tail = `${tail.slice(0, -4).trimEnd()}...`;
        }
        lines.push(tail);
        return lines;
      }
    }
  }
  if (cur) lines.push(cur);
  return lines.slice(0, maxLines);
}

function roundRect(ctx, x, y, w, h, r, fill, stroke, lineWidth = 2) {
  ctx.beginPath();
  if (typeof ctx.roundRect === "function") {
    ctx.roundRect(x, y, w, h, r);
  } else {
    ctx.moveTo(x + r, y);
    ctx.lineTo(x + w - r, y);
    ctx.quadraticCurveTo(x + w, y, x + w, y + r);
    ctx.lineTo(x + w, y + h - r);
    ctx.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
    ctx.lineTo(x + r, y + h);
    ctx.quadraticCurveTo(x, y + h, x, y + h - r);
    ctx.lineTo(x, y + r);
    ctx.quadraticCurveTo(x, y, x + r, y);
    ctx.closePath();
  }
  if (fill) {
    ctx.fillStyle = fill;
    ctx.fill();
  }
  if (stroke) {
    ctx.strokeStyle = stroke;
    ctx.lineWidth = lineWidth;
    ctx.stroke();
  }
}

export function buildSafeCardPayload({
  slug = "sisu",
  title = "estudante-br",
  category = "Simulador Cívico Offline",
  competencia = "",
  highlights = [],
  legalBasis = "",
  shareUrl = "",
} = {}) {
  const safeSlug = String(slug || "sisu").replace(/[^a-z0-9-]/gi, "") || "sisu";
  const safeTitle = cleanLine(title, 92) || "estudante-br";
  const safeCategory = cleanLine(category, 48) || "Simulador Cívico Offline";
  const safeComp = cleanLine(competencia, 32);
  const safeLegal = cleanLine(legalBasis, 110);

  if (detectPII(safeTitle).length > 0 || detectPII(safeCategory).length > 0 || detectPII(safeLegal).length > 0) {
    return {
      ok: false,
      error: "Cartão bloqueado pela política Zero-PII: remova dados pessoais antes de exportar.",
    };
  }

  let safeUrl = String(shareUrl || "").trim();
  if (safeUrl && detectPII(safeUrl).length > 0) {
    return {
      ok: false,
      error: "Link com possível dado pessoal detectado pela política Zero-PII.",
    };
  }
  if (!safeUrl || safeUrl.length > 900) {
    safeUrl = `${DEFAULT_CANONICAL_BASE}${safeSlug}/`;
  }

  const cleanHighlights = [];
  for (const rawLine of Array.isArray(highlights) ? highlights : []) {
    const line = cleanLine(rawLine, 108);
    if (!line || line.length < 4) continue;
    if (/Compartilhar|Imprimir Dossiê|Texto para Protocolo|Copiar Resumo/i.test(line)) continue;
    if (detectPII(line).length > 0) continue;
    if (!cleanHighlights.includes(line)) {
      cleanHighlights.push(line);
    }
    if (cleanHighlights.length >= 4) break;
  }

  if (cleanHighlights.length === 0) {
    cleanHighlights.push("Simulação cívica determinística executada 100% localmente no navegador.");
  }

  return {
    ok: true,
    payload: {
      slug: safeSlug,
      title: safeTitle,
      category: safeCategory,
      competencia: safeComp,
      highlights: cleanHighlights,
      legalBasis:
        safeLegal || "Base normativa oficial versionada em TOML · Consulte sempre os editais vigentes.",
      qrUrl: safeUrl,
      routeLabel: `vstiago.github.io/estudante-br/${safeSlug}/`,
    },
  };
}

function drawQrOnCanvas(ctx, url, boxX, boxY, boxSize) {
  let matrix;
  try {
    matrix = encodeQrMatrix(url);
  } catch {
    matrix = encodeQrMatrix(`${DEFAULT_CANONICAL_BASE}`);
  }
  const quiet = 2;
  const totalModules = matrix.size + quiet * 2;
  const cell = Math.max(2, Math.floor(boxSize / totalModules));
  const actual = cell * totalModules;
  const offsetX = boxX + Math.floor((boxSize - actual) / 2);
  const offsetY = boxY + Math.floor((boxSize - actual) / 2);

  roundRect(ctx, boxX, boxY, boxSize, boxSize, 12, "#FFFFFF", "#C6E2D2", 2);
  ctx.fillStyle = "#103E29";
  for (let r = 0; r < matrix.size; r += 1) {
    for (let c = 0; c < matrix.size; c += 1) {
      if (matrix.modules[r][c]) {
        ctx.fillRect(offsetX + (c + quiet) * cell, offsetY + (r + quiet) * cell, cell, cell);
      }
    }
  }
}

export function renderResultCardToCanvas(canvas, payload, { format = "square" } = {}) {
  if (!canvas || typeof canvas.getContext !== "function") {
    throw new Error("Elemento Canvas indisponível para renderizar o cartão PNG.");
  }
  const isLandscape = format === "landscape";
  const width = isLandscape ? 1200 : 1080;
  const height = isLandscape ? 630 : 1080;
  canvas.width = width;
  canvas.height = height;

  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Contexto 2D indisponível.");

  const sans = 'system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif';
  const serif = 'Georgia, "Iowan Old Style", serif';

  // Background & surface card
  ctx.fillStyle = "#FAF8F3";
  ctx.fillRect(0, 0, width, height);

  const pad = isLandscape ? 32 : 44;
  roundRect(ctx, pad, pad, width - pad * 2, height - pad * 2, 22, "#FFFFFF", "#E2DACB", 2);
  roundRect(ctx, pad + 24, pad + 26, 8, height - (pad + 26) * 2, 4, "#146341", null);

  const x0 = pad + 52;
  const innerRight = width - pad - 36;
  const contentW = innerRight - x0;

  // Brand header
  ctx.textBaseline = "top";
  ctx.font = `700 ${isLandscape ? 26 : 30}px ${serif}`;
  ctx.fillStyle = "#146341";
  ctx.fillText("estudante-br", x0, pad + 28);

  // Badges on right
  const badgeText = payload.competencia
    ? `ZERO-PII · ${payload.competencia.toUpperCase()}`
    : "100% OFFLINE · ZERO-PII";
  ctx.font = `700 ${isLandscape ? 16 : 18}px ${sans}`;
  const bw = ctx.measureText(badgeText).width + 28;
  roundRect(ctx, innerRight - bw, pad + 26, bw, 36, 18, "#EAF5EF", "#C6E2D2", 2);
  ctx.fillStyle = "#103E29";
  ctx.fillText(badgeText, innerRight - bw + 14, pad + 35);

  ctx.font = `600 ${isLandscape ? 18 : 20}px ${sans}`;
  ctx.fillStyle = "#556474";
  ctx.fillText(payload.category.toUpperCase(), x0, pad + (isLandscape ? 62 : 70));

  // Title
  const titleSize = isLandscape ? 36 : 44;
  ctx.font = `700 ${titleSize}px ${serif}`;
  ctx.fillStyle = "#182430";
  const titleLines = wrapCanvasLines(ctx, payload.title, contentW, 2);
  let y = pad + (isLandscape ? 98 : 114);
  for (const line of titleLines) {
    ctx.fillText(line, x0, y);
    y += titleSize + 10;
  }

  // Highlights list (leave right column for QR in landscape, bottom strip in square)
  const qrSize = isLandscape ? 176 : 184;
  const listWidth = isLandscape ? contentW - qrSize - 28 : contentW;
  const boxHeight = isLandscape ? 64 : 112;
  const gap = isLandscape ? 12 : 16;
  y += isLandscape ? 12 : 24;

  const maxBoxes = isLandscape ? 3 : 4;
  const shown = payload.highlights.slice(0, maxBoxes);
  ctx.font = `500 ${isLandscape ? 20 : 25}px ${sans}`;
  for (const item of shown) {
    roundRect(ctx, x0, y, listWidth, boxHeight, 12, "#F3EFE6", "#E2DACB", 1.5);
    ctx.fillStyle = "#182430";
    const hLines = wrapCanvasLines(ctx, item, listWidth - 36, isLandscape ? 2 : 3);
    let ly = y + (isLandscape ? 12 : 18);
    for (const hl of hLines) {
      ctx.fillText(hl, x0 + 18, ly);
      ly += isLandscape ? 24 : 30;
    }
    y += boxHeight + gap;
  }

  // QR block + legal footer
  if (isLandscape) {
    const qrX = innerRight - qrSize;
    const qrY = pad + 190;
    drawQrOnCanvas(ctx, payload.qrUrl, qrX, qrY, qrSize);
    ctx.font = `600 14px ${sans}`;
    ctx.fillStyle = "#556474";
    ctx.fillText("Abrir simulação (#fragmento)", qrX, qrY + qrSize + 10);

    const fy = height - pad - 56;
    ctx.strokeStyle = "#E2DACB";
    ctx.lineWidth = 1.5;
    ctx.beginPath();
    ctx.moveTo(x0, fy - 12);
    ctx.lineTo(innerRight, fy - 12);
    ctx.stroke();

    ctx.font = `600 17px ${sans}`;
    ctx.fillStyle = "#146341";
    ctx.fillText(payload.routeLabel, x0, fy);
    ctx.font = `400 16px ${sans}`;
    ctx.fillStyle = "#556474";
    ctx.fillText("Sem CPF · Sem NIS · Gerado offline no navegador", x0, fy + 24);
  } else {
    const footerTop = height - pad - qrSize - 26;
    ctx.strokeStyle = "#E2DACB";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(x0, footerTop - 16);
    ctx.lineTo(innerRight, footerTop - 16);
    ctx.stroke();

    const qrX = innerRight - qrSize;
    drawQrOnCanvas(ctx, payload.qrUrl, qrX, footerTop, qrSize);

    const textW = contentW - qrSize - 24;
    ctx.font = `600 22px ${sans}`;
    ctx.fillStyle = "#103E29";
    ctx.fillText("Base normativa & privacidade", x0, footerTop + 6);

    ctx.font = `400 20px ${sans}`;
    ctx.fillStyle = "#3D4C5C";
    const legalLines = wrapCanvasLines(ctx, payload.legalBasis, textW, 3);
    let ly = footerTop + 42;
    for (const line of legalLines) {
      ctx.fillText(line, x0, ly);
      ly += 27;
    }

    ctx.font = `700 20px ${sans}`;
    ctx.fillStyle = "#146341";
    ctx.fillText(payload.routeLabel, x0, footerTop + qrSize - 46);
    ctx.font = `400 18px ${sans}`;
    ctx.fillStyle = "#556474";
    ctx.fillText("Zero-PII · Sem cadastro · Licença MIT", x0, footerTop + qrSize - 20);
  }

  return canvas;
}

export async function downloadResultCardPng(
  payload,
  { format = "square", filename = "" } = {},
) {
  const doc = typeof document !== "undefined" ? document : null;
  if (!doc) throw new Error("Documento indisponível para download de PNG.");
  const canvas = doc.createElement("canvas");
  renderResultCardToCanvas(canvas, payload, { format });

  const outName = filename || `estudante-br-${payload.slug}-${format}.png`;
  const triggerUrl = (url) => {
    const a = doc.createElement("a");
    a.href = url;
    a.download = outName;
    doc.body?.appendChild(a);
    a.click();
    a.remove();
  };

  if (typeof canvas.toBlob === "function") {
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
    if (blob) {
      const objUrl = URL.createObjectURL(blob);
      triggerUrl(objUrl);
      setTimeout(() => URL.revokeObjectURL(objUrl), 2000);
      return outName;
    }
  }
  triggerUrl(canvas.toDataURL("image/png"));
  return outName;
}
