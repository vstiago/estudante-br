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

export async function exportShareCard(app, format = "square") {
  const slug = app.lastShareSlug || app.activeTab || "sisu";
  const resultEl = document.getElementById(`${slug}-result`);
  const meta = TOOL_META[slug] || { title: slug, category: "Simulador Cívico" };
  const comp = document.getElementById("competencia-select")?.value || "";
  const cardFb = document.getElementById("share-card-feedback");

  try {
    const [{ extractResultLines }, { buildSafeCardPayload, downloadResultCardPng }] =
      await Promise.all([loadReportTools(), loadShareCard()]);
    const highlights = resultEl ? extractResultLines(resultEl) : [];
    const firstCite = resultEl?.querySelector(".citation-list li strong")?.textContent || "";
    const shareUrl = await buildCurrentShareUrl(app, slug);

    const built = buildSafeCardPayload({
      slug,
      title: meta.title,
      category: meta.category,
      competencia: comp,
      highlights,
      legalBasis: firstCite,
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
