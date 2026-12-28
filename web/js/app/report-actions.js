/**
 * Controlador sob demanda para barra de relatório, dossiê impresso, compartilhamento, PNG, protocolo e .ics.
 */

import { loadReportTools, loadShareCard, loadShareState } from "./loaders.js";
import { TOOL_META, esc } from "./meta.js";

function toggleDialog(dlg, open) {
  if (!dlg) return;
  if (open) {
    if (typeof dlg.showModal === "function" && !dlg.open) dlg.showModal();
    else dlg.setAttribute("open", "true");
  } else if (typeof dlg.close === "function" && dlg.open) {
    dlg.close();
  } else {
    dlg.removeAttribute("open");
  }
}

export function bindModalControls(app) {
  if (app._modalControlsBound) return;
  app._modalControlsBound = true;

  const shareModal = document.getElementById("share-modal");
  document.getElementById("btn-close-share-modal")?.addEventListener("click", () => toggleDialog(shareModal, false));
  shareModal?.addEventListener("click", (ev) => {
    if (ev.target === shareModal) toggleDialog(shareModal, false);
  });
  document.getElementById("btn-copy-share-url")?.addEventListener("click", async () => {
    const inp = document.getElementById("share-url-input");
    const btn = document.getElementById("btn-copy-share-url");
    if (!inp) return;
    const ok = await app.copyText(inp.value);
    if (ok && btn) {
      btn.textContent = "Link copiado ✓";
      window.setTimeout(() => {
        btn.textContent = "Copiar link";
      }, 2200);
    }
  });
  document.getElementById("btn-download-card-square")?.addEventListener("click", () => {
    void exportShareCard(app, "square");
  });
  document.getElementById("btn-download-card-landscape")?.addEventListener("click", () => {
    void exportShareCard(app, "landscape");
  });

  const protoModal = document.getElementById("protocol-modal");
  document.getElementById("btn-close-protocol-modal")?.addEventListener("click", () => toggleDialog(protoModal, false));
  protoModal?.addEventListener("click", (ev) => {
    if (ev.target === protoModal) toggleDialog(protoModal, false);
  });
  document.getElementById("btn-copy-protocol")?.addEventListener("click", async () => {
    const area = document.getElementById("protocol-draft-text");
    const fb = document.getElementById("protocol-feedback");
    if (!area) return;
    const ok = await app.copyText(area.value);
    if (ok && fb) {
      fb.textContent = "Texto do protocolo copiado ✓";
      fb.hidden = false;
      window.setTimeout(() => {
        fb.hidden = true;
      }, 2500);
    }
  });
}

export async function buildCurrentShareUrl(app, slug) {
  try {
    const { buildShareUrl } = await loadShareState();
    const comp = document.getElementById("competencia-select")?.value || null;
    const submode = app.getActiveSubmode(slug);
    const { fields, enemEditions } = app.collectCurrentToolFields(slug);
    const origin =
      window.location.origin && window.location.origin !== "null"
        ? `${window.location.origin}${window.location.pathname}`
        : "https://vstiago.github.io/estudante-br/";
    return buildShareUrl({
      baseUrl: origin,
      slug,
      competencia: comp,
      submode,
      fields,
      enemEditions,
    });
  } catch {
    return "";
  }
}

export async function exportStudentCalendar(_app) {
  const fb = document.getElementById("ics-export-feedback");
  try {
    const { buildEstudanteCalendarIcs, triggerIcsDownload } = await loadReportTools();
    const ics = buildEstudanteCalendarIcs({ year: 2027 });
    triggerIcsDownload("estudante-br-agenda-2027.ics", ics);
    if (fb) {
      fb.textContent = "Calendário 2027 (.ics) gerado no seu aparelho.";
      fb.hidden = false;
      window.setTimeout(() => {
        fb.hidden = true;
      }, 3500);
    }
  } catch {
    if (fb) {
      fb.textContent = "Não foi possível exportar o calendário agora.";
      fb.hidden = false;
      window.setTimeout(() => {
        fb.hidden = true;
      }, 3500);
    }
  }
}

export async function syncPrintDossier(app, slug, seq = app._tabSeq) {
  const headerEl = document.getElementById("print-dossier-header");
  const footerEl = document.getElementById("print-dossier-footer");
  const isStale = () => app._tabSeq !== seq || app.viewMode !== "tool" || app.activeTab !== slug;
  if (!headerEl || !footerEl || isStale()) return;
  const { collectPanelParameters, populatePrintDossier } = await loadReportTools();
  if (isStale()) return;
  const panel = document.getElementById(`panel-${slug}`);
  const meta = TOOL_META[slug] || { title: slug, category: "estudante-br" };
  const comp = document.getElementById("competencia-select")?.value || "";
  const paramsLines = collectPanelParameters(panel);
  const shareUrl = await buildCurrentShareUrl(app, slug);
  if (isStale()) return;
  const nowLabel = new Date().toLocaleString("pt-BR");

  populatePrintDossier({
    headerEl,
    footerEl,
    title: meta.title,
    category: meta.category,
    competencia: comp,
    paramsLines,
    shareUrl,
    includeQr: app.includeQrOnPrint,
    generatedAtLabel: nowLabel,
  });
}

export async function renderCompanionStrip(app, slug, seq = app._tabSeq) {
  const slot = document.getElementById("companion-links-slot");
  const isStale = () => app._tabSeq !== seq || app.viewMode !== "tool" || app.activeTab !== slug;
  if (!slot || isStale()) return;
  const { getCompanionLinks } = await loadReportTools();
  if (isStale()) return;

  const comp = getCompanionLinks(slug);
  const internalHtml = (comp.internal || [])
    .map(
      (item) => `
          <button type="button" class="companion-card" data-companion-slug="${esc(item.slug)}">
            <strong>${esc(item.label)} →</strong>
            <span>${esc(item.desc)}</span>
          </button>`,
    )
    .join("");
  const externalHtml = (comp.external || [])
    .map((item) => {
      const isSibling = String(item.url || "").startsWith("https://vstiago.github.io/");
      const attrs = isSibling ? "" : ' target="_blank" rel="noopener noreferrer"';
      const labelText = isSibling ? String(item.label || "").replace(/\s*↗$/, " →") : item.label;
      return `
          <a class="companion-card" href="${esc(item.url)}"${attrs}>
            <strong>${esc(labelText)}</strong>
            <span>${esc(item.desc)}</span>
          </a>`;
    })
    .join("");

  slot.innerHTML = `
      <div class="companion-head">Próximos passos recomendados &amp; Ecossistema Aberto BR</div>
      <div class="companion-grid">${internalHtml}${externalHtml}</div>
    `;
  slot.hidden = false;
  slot.querySelectorAll("[data-companion-slug]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const targetSlug = btn.getAttribute("data-companion-slug");
      if (targetSlug) void app.selectTab(targetSlug, true, { scrollTop: true });
    });
  });
}

export async function openShareModal(app, slug) {
  bindModalControls(app);
  app.lastShareSlug = slug || app.activeTab || "sisu";
  const modal = document.getElementById("share-modal");
  const urlInput = document.getElementById("share-url-input");
  const qrContainer = document.getElementById("share-qr-container");
  const qrNote = document.getElementById("share-qr-note");
  const cardFb = document.getElementById("share-card-feedback");
  if (cardFb) {
    cardFb.hidden = true;
    cardFb.textContent = "";
    cardFb.className = "badge badge-green";
  }
  if (!modal || !urlInput || !qrContainer) return;

  const { renderShareQrInto } = await loadReportTools();
  const shareUrl = await buildCurrentShareUrl(app, slug);
  if (!shareUrl) {
    urlInput.value = "";
    qrContainer.replaceChildren();
    if (qrNote) {
      qrNote.textContent =
        "Link bloqueado por conter dados pessoais ou configuração longa demais. Limpe nomes/CPF antes de compartilhar.";
    }
  } else {
    urlInput.value = shareUrl;
    const res = renderShareQrInto(qrContainer, shareUrl, { size: 172 });
    if (qrNote) {
      qrNote.textContent = res.ok
        ? "QR Code offline gerado no navegador usando apenas o link local sem envio a servidores."
        : res.error || "";
    }
  }
  toggleDialog(modal, true);
}

function normLine(text) {
  return String(text ?? "")
    .replace(/->/g, "→")
    .replace(/<=/g, "≤")
    .replace(/\s+/g, " ")
    .trim();
}

function capText(text, maxLen = 96) {
  const clean = normLine(text);
  if (clean.length <= maxLen) return clean;
  const sliced = clean.slice(0, maxLen - 1);
  const lastSpace = sliced.lastIndexOf(" ");
  return `${(lastSpace > maxLen * 0.6 ? sliced.slice(0, lastSpace) : sliced).trimEnd()}…`;
}

function compactEstudanteCompetencia(raw) {
  const s = normLine(raw);
  if (!s) return "";
  const ym = s.match(/20\d{2}-\d{2}/)?.[0] || s.match(/20\d{2}/)?.[0] || "";
  if (ym && /Provis[oó]rio/i.test(s)) return `${ym} [Provisório]`;
  return ym || s.split(" (")[0].trim().slice(0, 24);
}

function readKpiMap(resultEl) {
  const map = new Map();
  if (!resultEl || typeof resultEl.querySelectorAll !== "function") return map;
  for (const box of resultEl.querySelectorAll(".kpi-box")) {
    const lbl = normLine(box.querySelector?.(".kpi-label")?.textContent);
    const val = normLine(box.querySelector?.(".kpi-val, .kpi-value")?.textContent);
    if (lbl && val) map.set(lbl.toLowerCase(), { label: lbl, value: val });
  }
  return map;
}

const REDE_SHORT = {
  federal: "Rede Federal",
  etec: "ETEC-SP",
  estadual: "Estadual",
  municipal: "Municipal",
};

const REDACAO_CARD_SUMMARY_RE =
  /^(?:Gargalo ENEM \d{4}: C[1-5]|ENEM \d{4}: teto atingido \(1000\/1000\)|(?:Acima da|Na) média (?:<500|500–600|600–700|700–800|800\+|ENEM \d{4}))$/;
const REDACAO_NOTA_RE = /^\d{1,4}\/1000$/;
const REDACAO_C5_RE = /^[0-5]\/5 \(\d{1,3}\)$/;
const REDACAO_GANHO_RE = /^\+\d{1,4}\.\d{2} pts SISU$/;

export function buildEstudanteCardData(
  slug,
  resultEl,
  { doc = typeof document !== "undefined" ? document : null, competencia = "", extractLines = null } = {},
) {
  const val = (id) => normLine(doc?.getElementById?.(id)?.value || "");
  const kpis = readKpiMap(resultEl);
  const firstCite = normLine(resultEl?.querySelector?.(".citation-list li strong")?.textContent || "");
  const defaultComp = compactEstudanteCompetencia(competencia);
  const offerItems =
    typeof resultEl?.querySelectorAll === "function" ? [...resultEl.querySelectorAll(".offer-item")] : [];

  let subtitle = "";
  let highlights = [];
  let legalBasis = firstCite ? capText(firstCite, 92) : "Base normativa oficial atualizada · estudante-br";

  if (slug === "catalogo-tecnico") {
    const uf = val("cattec-uf") || "Brasil";
    const rede = val("cattec-rede");
    const curso = val("cattec-curso");
    const eixo = val("cattec-eixo");
    const mun = val("cattec-municipio");
    const inst = val("cattec-instituicao");
    const filterParts = [uf];
    if (rede && rede !== "todas") filterParts.push(REDE_SHORT[rede] || rede);
    if (curso) filterParts.push(curso);
    if (mun) filterParts.push(mun);
    if (inst) filterParts.push(inst);
    if (eixo) filterParts.push(eixo);
    if (filterParts.length === 1) filterParts.push("Todas as redes");
    subtitle = capText(`Filtros: ${filterParts.join(" · ")}`, 84);

    const total = kpis.get("ofertas filtradas")?.value || String(offerItems.length);
    if (Number(String(total).replace(/\D/g, "")) > 0 || offerItems.length > 0) {
      highlights.push(
        capText(`Encontradas: ${total} ofertas públicas (${uf}${curso ? ` · ${curso}` : ""})`, 96),
      );
      for (const item of offerItems.slice(0, 3)) {
        const courseTitle = normLine(item.querySelector?.(".offer-title")?.textContent);
        const redeBadge = normLine(item.querySelector?.(".offer-top .badge")?.textContent);
        const school = normLine(item.querySelector?.(".offer-meta strong")?.textContent);
        const metaParts = normLine(item.querySelector?.(".offer-meta")?.textContent).split("·").map((p) => p.trim());
        const city = metaParts[1] || "";
        const badges = typeof item.querySelectorAll === "function" ? [...item.querySelectorAll(".badges-row .badge")] : [];
        const ch = badges.map((b) => normLine(b.textContent)).find((t) => /CNCT\s+\d/i.test(t)) || "";
        const details = [city, redeBadge, ch].filter(Boolean).join(" · ");
        highlights.push(
          capText(`${courseTitle || "Curso técnico"}: ${school || "Unidade pública"}${details ? ` (${details})` : ""}`, 96),
        );
      }
    } else {
      highlights.push("Nenhuma oferta encontrada para os filtros selecionados.");
    }
    legalBasis = "CNCT 5ª ed. (MEC/CNE) · Lei nº 11.892/2008 · Censo Escolar INEP";
  } else if (slug === "enem-proprio") {
    const inst = val("ep-instituicao") || "TODAS";
    const area = val("ep-grande-area");
    const curso = val("ep-curso");
    const parts = [inst === "TODAS" ? "USP / Unicamp / Unesp" : inst];
    if (area) parts.push(area);
    if (curso) parts.push(curso);
    subtitle = capText(`Filtros: ${parts.join(" · ")}`, 84);

    const avaliadas = kpis.get("ofertas avaliadas")?.value || "";
    const elegiveis = kpis.get("elegíveis")?.value || "";
    if (avaliadas || elegiveis) {
      highlights.push(capText(`Ofertas: ${elegiveis || "0"} elegíveis de ${avaliadas || "0"} avaliadas`, 96));
    }
    for (const item of offerItems.slice(0, 3)) {
      const title = normLine(item.querySelector?.(".offer-title")?.textContent);
      const nota = normLine(item.querySelector?.("[data-ep-nota]")?.textContent);
      const status = normLine(item.querySelector?.("[data-ep-status]")?.textContent);
      const extra = [nota, status].filter(Boolean).join(" · ");
      highlights.push(capText(`${title || "Oferta"}${extra ? `: ${extra}` : ""}`, 96));
    }
    if (highlights.length === 0) {
      highlights.push("Simulação offline sem notas de corte inventadas.");
    }
    legalBasis = "Editais próprios ciclo 2027 · FUVEST, COMVEST e VUNESP (independentes do SISU)";
  } else if (slug === "sisu") {
    const curso = val("sisu-curso");
    const uf = val("sisu-uf");
    const ies = val("sisu-ies");
    const edicoes = kpis.get("edições válidas")?.value || "";
    const parts = [];
    if (uf) parts.push(uf);
    if (curso) parts.push(curso);
    if (ies) parts.push(ies);
    if (edicoes && edicoes !== "Nenhuma") parts.push(`ENEM ${edicoes}`);
    subtitle = parts.length > 0 ? capText(`Filtros: ${parts.join(" · ")}`, 84) : "Multi-ENEM 2024–2026";

    const total = kpis.get("ofertas filtradas")?.value || "";
    if (offerItems.length > 0) {
      if (total) highlights.push(capText(`Ofertas filtradas: ${total}`, 96));
      for (const item of offerItems.slice(0, total ? 3 : 4)) {
        const title = normLine(item.querySelector?.(".offer-title")?.textContent);
        const nota = normLine(item.querySelector?.(".offer-top .badge-blue")?.textContent).replace(/^Melhor\s+/i, "");
        const firstRow = item.querySelector?.("tbody tr");
        const cells = firstRow && typeof firstRow.querySelectorAll === "function"
          ? [...firstRow.querySelectorAll("td")].map((td) => normLine(td.textContent))
          : [];
        const mod = cells[0] || "";
        const corte = cells[3] || "";
        const sit = cells[5] || "";
        const extra = [mod && corte ? `${mod} corte ${corte}` : "", sit].filter(Boolean).join(" · ");
        highlights.push(capText(`${title}: ${nota || "Simulação"}${extra ? ` (${extra})` : ""}`, 96));
      }
    }
  } else if (slug === "escolas") {
    const uf = val("esc-uf") || "UF";
    const mun = val("esc-municipio");
    const nome = val("esc-nome");
    const parts = [uf];
    if (mun) parts.push(mun);
    if (nome) parts.push(nome);
    subtitle = capText(`Filtros: ${parts.join(" · ")}`, 84);

    const total = kpis.get("encontradas")?.value || String(offerItems.length);
    const comIdeb = kpis.get("com nota ideb")?.value || "";
    highlights.push(
      capText(`Escolas filtradas: ${total} em ${uf}${comIdeb ? ` (${comIdeb} com IDEB)` : ""}`, 96),
    );
    for (const item of offerItems.slice(0, 3)) {
      const school = normLine(item.querySelector?.(".offer-title")?.textContent);
      const redeBadge = normLine(item.querySelector?.(".offer-top .badge")?.textContent);
      const metaParts = normLine(item.querySelector?.(".offer-meta")?.textContent).split("·").map((p) => p.trim());
      const city = metaParts[0] || "";
      const idebPills = typeof item.querySelectorAll === "function" ? [...item.querySelectorAll(".ideb-pill")] : [];
      const ideb = idebPills
        .map((pill) => {
          const lbl = normLine(pill.querySelector?.("span")?.textContent);
          const v = normLine(pill.querySelector?.("strong")?.textContent);
          return lbl && v && v !== "—" ? `${lbl} ${v}` : "";
        })
        .find(Boolean) || "";
      const details = [redeBadge, ideb].filter(Boolean).join(" · ");
      highlights.push(capText(`${school}: ${city}${details ? ` (${details})` : ""}`, 96));
    }
  } else if (slug === "cotas") {
    for (const key of ["cota mais específica", "renda per capita", "teto baixa renda (1 sm)"]) {
      const entry = kpis.get(key);
      if (entry) highlights.push(capText(`${entry.label}: ${entry.value}`, 96));
    }
    const alertText = normLine(resultEl?.querySelector?.(".alert-box")?.textContent || "");
    const cascataMatch = alertText.match(/Cascata de concorrência:\s*([A-Z0-9_]+(?:\s*(?:→|->)\s*[A-Z0-9_]+)*)/i);
    if (cascataMatch) {
      highlights.push(capText(`Cascata: ${cascataMatch[1].trim()}`, 96));
    } else if (alertText) {
      highlights.push(capText(alertText, 96));
    }
  } else if (slug === "material-escolar") {
    const badges =
      typeof resultEl?.querySelectorAll === "function"
        ? [...resultEl.querySelectorAll(".badges-row .badge")].map((b) => normLine(b.textContent)).filter(Boolean)
        : [];
    if (badges.length > 0) {
      highlights.push(capText(`Resumo: ${badges.slice(0, 3).join(" · ")}`, 96));
    }
    const rows =
      typeof resultEl?.querySelectorAll === "function" ? [...resultEl.querySelectorAll("tbody tr")] : [];
    for (const tr of rows) {
      if (highlights.length >= 4) break;
      const cells = typeof tr.querySelectorAll === "function" ? [...tr.querySelectorAll("td")] : [];
      if (cells.length < 3) continue;
      const status = normLine(cells[2].textContent);
      if (!/proibido|alerta/i.test(status)) continue;
      const itemName = normLine(cells[0].textContent);
      if (itemName) highlights.push(capText(`${status}: ${itemName}`, 96));
    }
  } else if (slug === "redacao") {
    subtitle = "Autoavaliação Grade INEP · Sem rascunho";
    const notaSim = kpis.get("nota simulada")?.value || "";
    const c5Val = kpis.get("c5 (5 elementos)")?.value || "";
    const ganhoMeta = kpis.get("ganho até meta")?.value || "";
    if (REDACAO_NOTA_RE.test(notaSim)) highlights.push(`Nota simulada: ${notaSim}`);
    if (REDACAO_C5_RE.test(c5Val)) highlights.push(`C5 (5 elementos): ${c5Val}`);
    if (REDACAO_GANHO_RE.test(ganhoMeta)) highlights.push(`Ganho até meta: ${ganhoMeta}`);
    const cardSummary = normLine(
      resultEl?.querySelector?.("[data-redacao-card-summary]")?.getAttribute?.("data-redacao-card-summary") || "",
    );
    if (REDACAO_CARD_SUMMARY_RE.test(cardSummary) && highlights.length < 4) {
      highlights.push(cardSummary);
    }
    legalBasis = "Grade Específica INEP · Edital MEC/SESu nº 98/2026";
  }

  if (slug !== "redacao" && highlights.length === 0 && resultEl && typeof extractLines === "function") {
    highlights = extractLines(resultEl, { maxLines: 4, skipBoilerplate: true }).map((l) => capText(l, 96));
  }

  return {
    subtitle,
    competencia: defaultComp,
    highlights: highlights.slice(0, 4),
    legalBasis,
  };
}

export async function exportShareCard(app, format = "square") {
  const slug = app.lastShareSlug || app.activeTab || "sisu";
  const resultEl = document.getElementById(`${slug}-result`);
  const meta = TOOL_META[slug] || { title: slug, category: "Simulador Cívico" };
  const compSel = document.getElementById("competencia-select");
  const comp = compSel?.selectedOptions?.[0]?.textContent?.trim() || compSel?.value || "";
  const cardFb = document.getElementById("share-card-feedback");

  try {
    const [{ extractResultLines }, { buildSafeCardPayload, downloadResultCardPng }] =
      await Promise.all([loadReportTools(), loadShareCard()]);
    const cardData = buildEstudanteCardData(slug, resultEl, {
      doc: document,
      competencia: comp,
      extractLines: extractResultLines,
    });
    const shareUrl = await buildCurrentShareUrl(app, slug);

    const built = buildSafeCardPayload({
      slug,
      title: meta.title,
      subtitle: cardData.subtitle,
      category: meta.category,
      competencia: cardData.competencia,
      highlights: cardData.highlights,
      legalBasis: cardData.legalBasis,
      shareUrl: shareUrl || `https://vstiago.github.io/estudante-br/${slug}/`,
    });

    if (!built.ok) {
      if (cardFb) {
        cardFb.textContent = built.error;
        cardFb.className = "badge badge-red";
        cardFb.hidden = false;
      }
      return;
    }

    const fileName = await downloadResultCardPng(built.payload, { format });
    if (cardFb) {
      cardFb.textContent = `PNG gerado: ${fileName} ✓`;
      cardFb.className = "badge badge-green";
      cardFb.hidden = false;
    }
  } catch (err) {
    if (cardFb) {
      cardFb.textContent = err instanceof Error ? err.message : String(err);
      cardFb.className = "badge badge-red";
      cardFb.hidden = false;
    }
  }
}

export async function openProtocolModal(app, slug) {
  bindModalControls(app);
  const modal = document.getElementById("protocol-modal");
  const textarea = document.getElementById("protocol-draft-text");
  if (!modal || !textarea) return;

  const { buildProtocolDraft, collectPanelParameters, extractResultLines } = await loadReportTools();
  const panel = document.getElementById(`panel-${slug}`);
  const resultEl = document.getElementById(`${slug}-result`);
  const meta = TOOL_META[slug] || { title: slug };
  const comp = document.getElementById("competencia-select")?.value || "";
  const paramsLines = collectPanelParameters(panel);
  const resultLines = extractResultLines(resultEl);
  const legalLines = resultEl
    ? [...resultEl.querySelectorAll(".citation-list li")].map((li) => li.textContent || "").filter(Boolean)
    : [];

  textarea.value = buildProtocolDraft({
    slug,
    submode: app.getActiveSubmode(slug),
    title: meta.title,
    competencia: comp,
    paramsLines,
    resultLines,
    legalLines,
  });

  const fb = document.getElementById("protocol-feedback");
  if (fb) fb.hidden = true;
  toggleDialog(modal, true);
}

export async function finalizeResult(app, slug, seq = app._tabSeq) {
  const isStale = () => !slug || app._tabSeq !== seq || app.viewMode !== "tool" || slug !== app.activeTab;
  if (isStale()) return;
  const resultEl = document.getElementById(`${slug}-result`);
  if (!resultEl || !resultEl.innerHTML.trim()) return;

  const { buildPlainTextSummary, collectPanelParameters, extractResultLines, mountReportToolbar } =
    await loadReportTools();
  if (isStale()) return;

  document.querySelectorAll("[data-report-toolbar]").forEach((tb) => {
    if (tb.parentElement !== resultEl) tb.remove();
  });

  const meta = TOOL_META[slug] || { title: slug, category: "estudante-br", showIcs: false };
  mountReportToolbar(resultEl, {
    includeQrOnPrint: app.includeQrOnPrint,
    showIcs: Boolean(meta.showIcs),
    onPrint: async () => {
      await syncPrintDossier(app, slug, app._tabSeq);
      window.print?.();
    },
    onCopySummary: async () => {
      const panel = document.getElementById(`panel-${slug}`);
      const comp = document.getElementById("competencia-select")?.value || "";
      const paramsLines = collectPanelParameters(panel);
      const resultLines = extractResultLines(resultEl);
      const txt = buildPlainTextSummary({
        title: meta.title,
        competencia: comp,
        paramsLines,
        resultLines,
        legalNotice:
          "Simulação informativa sem dados pessoais (https://vstiago.github.io/estudante-br/). Confirme editais oficiais.",
      });
      return app.copyText(txt);
    },
    onOpenProtocol: () => {
      void openProtocolModal(app, slug);
    },
    onOpenShare: () => {
      void openShareModal(app, slug);
    },
    onExportIcs: () => {
      void exportStudentCalendar(app);
    },
    onTogglePrintQr: (checked) => {
      app.includeQrOnPrint = Boolean(checked);
      void syncPrintDossier(app, slug, app._tabSeq);
    },
  });

  await renderCompanionStrip(app, slug, seq);
  if (isStale()) return;
  await syncPrintDossier(app, slug, seq);
}
