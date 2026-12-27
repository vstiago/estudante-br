/**
 * Controladores de interface para Redação ENEM (Rubrica INEP) e Simulado/SM-2 + Criador de Pacotes.
 */

import { detectPII, divRoundHalfUp, parseBigScaled, roundHalfUp } from "../money.js";
import { loadEngine } from "./loaders.js";
import { esc, renderAlerts, renderCitations } from "./meta.js";

export function createDefaultBuilderMeta() {
  return {
    title: "Meu Simulado de Revisão",
    examType: "enem",
    sourceLicense: "CC0-1.0",
    byoTema: "Eletrodinâmica e Leis de Ohm",
    byoExame: "enem",
    byoQtd: 10,
    byoDraftText: "",
  };
}

export function ensureEstudoState(app) {
  if (!Array.isArray(app.estudoPacks)) app.estudoPacks = [];
  if (app.estudoActivePackId === undefined) app.estudoActivePackId = null;
  if (!app.estudoSession || typeof app.estudoSession !== "object") {
    app.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
  }
  if (app.estudoReviewReveal === undefined) app.estudoReviewReveal = false;
  if (!app.estudoBuilderMeta || typeof app.estudoBuilderMeta !== "object") {
    app.estudoBuilderMeta = createDefaultBuilderMeta();
  }
  if (!Array.isArray(app.estudoBuilderQuestions)) app.estudoBuilderQuestions = [];
  if (app.estudoBuilderFeedback === undefined) app.estudoBuilderFeedback = null;
}

export function resetEstudoState(app) {
  app.estudoPacks = [];
  app.estudoActivePackId = null;
  app.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
  app.estudoReviewReveal = false;
  app.estudoBuilderQuestions = [];
  app.estudoBuilderFeedback = null;
  app.estudoBuilderMeta = createDefaultBuilderMeta();
}

export async function ensureEstudoStore(app) {
  ensureEstudoState(app);
  if (!app.estudoStore) {
    const { getDefaultEstudoStore } = await loadEngine("estudo");
    app.estudoStore = getDefaultEstudoStore();
  }
  return app.estudoStore;
}

export async function wipeEstudoLocalData(app) {
  const { wipeEstudoStore } = await loadEngine("estudo");
  const store = await ensureEstudoStore(app);
  await wipeEstudoStore(store);
  resetEstudoState(app);
}

export async function exportEstudoProgress(app) {
  const { exportEstudoProgressJson } = await loadEngine("estudo");
  const store = await ensureEstudoStore(app);
  return exportEstudoProgressJson(store);
}

export async function importEstudoProgress(app, text) {
  const { importEstudoProgressJson } = await loadEngine("estudo");
  const store = await ensureEstudoStore(app);
  return importEstudoProgressJson(store, text);
}

export function triggerFileDownload(data, filename, mimeType = "application/octet-stream") {
  const payload = data instanceof Uint8Array || typeof data === "string" ? [data] : [String(data ?? "")];
  const blob = new Blob(payload, { type: mimeType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function readRedacaoInput() {
  const val = (id, fallback) => document.getElementById(id)?.value ?? fallback;
  const chk = (id) => Boolean(document.getElementById(id)?.checked);
  return {
    folha_em_branco: chk("redacao-folha-branco"),
    linhas_escritas: Number(val("redacao-linhas", "28")),
    fuga_total_tema: chk("redacao-fuga-tema"),
    tipo_nao_dissertativo: chk("redacao-nao-dissertativo"),
    copia_integral_motivadores: chk("redacao-copia-motivadores"),
    identificacao_ou_sinal_proibido: chk("redacao-identificacao"),
    desrespeito_ou_improperios_folha: chk("redacao-desrespeito"),
    c1_norma_culta: Number(val("redacao-c1", "160")),
    c2_compreensao_repertorio: Number(val("redacao-c2", "160")),
    c3_projeto_argumentacao: Number(val("redacao-c3", "160")),
    c4_coesao_operadores: Number(val("redacao-c4", "160")),
    c5_agente: chk("redacao-c5-agente"),
    c5_acao: chk("redacao-c5-acao"),
    c5_meio_modo: chk("redacao-c5-meio"),
    c5_efeito_finalidade: chk("redacao-c5-efeito"),
    c5_detalhamento: chk("redacao-c5-detalhamento"),
    peso_linguagens: val("redacao-peso-l", "1"),
    peso_humanas: val("redacao-peso-h", "1"),
    peso_natureza: val("redacao-peso-n", "1"),
    peso_matematica: val("redacao-peso-m", "1"),
    peso_redacao: val("redacao-peso-r", "2"),
    nota_redacao_meta: Number(val("redacao-meta", "920")),
    texto_rascunho: document.getElementById("redacao-rascunho")?.value || null,
  };
}

function toFiniteNumberOrNull(val) {
  if (val === null || val === undefined || val === "" || typeof val === "boolean") return null;
  const n = Number(val);
  return Number.isFinite(n) ? n : null;
}

function getAnoReferencia(stats) {
  const raw = stats?.meta?.ano_referencia;
  return typeof raw === "number" && Number.isInteger(raw) && raw >= 2009 ? raw : 2025;
}

function formatPctBr(val, decimals = 1) {
  const n = toFiniteNumberOrNull(val);
  if (n === null) return "—";
  return `${n.toFixed(decimals).replace(".", ",")}%`;
}

function formatNumBr(val, decimals = 2) {
  const n = toFiniteNumberOrNull(val);
  if (n === null) return "—";
  return n.toFixed(decimals).replace(".", ",");
}

function formatIntBr(val) {
  const n = toFiniteNumberOrNull(val);
  if (n === null || !Number.isInteger(n)) return "—";
  return n.toLocaleString("pt-BR");
}

function formatGapBr(val) {
  const n = toFiniteNumberOrNull(val);
  if (n === null) return "—";
  const abs = Math.abs(n).toFixed(2).replace(".", ",");
  if (n > 0) return `+${abs}`;
  if (n < 0) return `−${abs}`;
  return "0,00";
}

function formatFaixaBr(faixa) {
  return String(faixa || "").replace("-", "–");
}

export async function runRedacao(app) {
  const out = document.getElementById("redacao-result");
  if (!out) return;
  try {
    const {
      avaliarRubricaRedacaoEnem,
      compararGargalosRedacao,
      formatRedacaoGargaloCardLine,
      obterEstatisticasNotaZero,
    } = await loadEngine("redacao");
    const redacaoInput = readRedacaoInput();
    const res = avaliarRubricaRedacaoEnem(redacaoInput);
    const stats2025 = app.paramsData?.redacao_2025_estatisticas ?? null;

    let comparativo = null;
    let notaZeroStats = [];
    if (stats2025 && typeof stats2025 === "object") {
      try {
        notaZeroStats = obterEstatisticasNotaZero(stats2025);
        if (!res.nota_zero_ativada) {
          const scores = Object.fromEntries(res.competencias.map((c) => [c.codigo, c.pontuacao]));
          comparativo = compararGargalosRedacao(scores, stats2025);
        }
      } catch {
        comparativo = null;
        notaZeroStats = [];
      }
    }

    const cardSummary = !res.nota_zero_ativada ? formatRedacaoGargaloCardLine(comparativo) : "";
    const anoRef = getAnoReferencia(stats2025);
    app.lastRedacaoResult = {
      ...res,
      gargalo_comparativo: comparativo,
      card_summary: cardSummary,
    };

    const statusByCode = new Map(notaZeroStats.map((row) => [row.codigo, row]));
    const causasOrdem = ["4", "3", "8", "6"];
    const causasResumo = causasOrdem
      .map((cod) => statusByCode.get(cod))
      .filter((row) => row && row.pct_sobre_avaliadas !== null)
      .map((row) => `${row.descricao}: ${formatPctBr(row.pct_sobre_avaliadas, 1)}`)
      .join(" · ");

    const compCards = res.competencias
      .map(
        (c) => `
          <div class="offer-item">
            <div class="offer-top">
              <h4 class="offer-title">${esc(c.codigo)} · ${esc(c.nome_competencia)}</h4>
              <span class="badge ${c.pontuacao >= 160 ? "badge-green" : c.pontuacao >= 120 ? "badge-amber" : "badge-red"}">${c.pontuacao}/200</span>
            </div>
            <div class="offer-meta">${esc(c.nivel_label)} · ${esc(c.diagnostico)}</div>
          </div>`,
      )
      .join("");

    let linterHtml = "";
    if (res.linter_estrutural) {
      const lt = res.linter_estrutural;
      const stInsuf = statusByCode.get("8");
      const alertaCalibradoHtml =
        lt.alerta_linhas_minimo && stInsuf && stInsuf.pct_sobre_avaliadas !== null
          ? `<div class="offer-meta" style="margin-top:0.35rem"><strong>Frequência real ENEM ${esc(String(anoRef))}:</strong> ${esc(stInsuf.descricao)} ocorreu em ${esc(formatPctBr(stInsuf.pct_sobre_avaliadas, 1))} das redações avaliadas.</div>`
          : "";
      const refZeroLinterHtml = causasResumo
        ? `<div class="offer-meta" style="margin-top:0.35rem">Principais frequências reais de Nota Zero em ${esc(String(anoRef))} (sobre redações avaliadas): ${esc(causasResumo)}.</div>`
        : "";
      linterHtml = `
          <div class="sheet" data-share-skip="true" style="margin:0.85rem 0;padding:0.85rem;border:1px solid var(--border-hairline)">
            <div class="offer-top">
              <h4 class="offer-title">Verificação Estrutural (apenas na tela, sem salvar)</h4>
              <span class="badge ${lt.alertas_estruturais.length === 0 ? "badge-green" : "badge-amber"}">${lt.linhas_estimadas} linhas est. · ${lt.total_paragrafos} parágrafos</span>
            </div>
            <div class="offer-meta" style="margin-top:0.35rem">
              ${lt.total_palavras} palavras · ${lt.total_caracteres} caracteres · Conectivos C4 interparágrafos: <strong>${lt.paragrafos_com_operador_c4}</strong>${lt.operadores_c4_encontrados.length ? ` (${esc(lt.operadores_c4_encontrados.join(", "))})` : ""}
            </div>
            ${renderAlerts(lt.alertas_estruturais, "alert-amber")}
            ${alertaCalibradoHtml}
            ${refZeroLinterHtml}
            <p class="disclaimer" style="margin-top:0.45rem">${esc(lt.aviso_limite_linter)}</p>
          </div>`;
    }

    let stats2025Html = "";
    if (
      stats2025 &&
      stats2025.avaliadores &&
      stats2025.competencias &&
      (comparativo || notaZeroStats.length > 0)
    ) {
      const av = stats2025.avaliadores;
      const topDiv = Object.entries(stats2025.competencias)
        .filter(([, cs]) => typeof cs?.div_av1_av2_pct === "number" && Number.isFinite(cs.div_av1_av2_pct))
        .map(([cod, cs]) => ({ cod, pct: cs.div_av1_av2_pct }))
        .sort((a, b) => b.pct - a.pct || (a.cod < b.cod ? -1 : a.cod > b.cod ? 1 : 0))
        .slice(0, 2);
      const hasAvRates =
        typeof av.av3_pct === "number" &&
        Number.isFinite(av.av3_pct) &&
        typeof av.av4_pct === "number" &&
        Number.isFinite(av.av4_pct);
      const topDivText = topDiv
        .map((item) => `${item.cod} (${formatPctBr(item.pct, 2)} dos pares)`)
        .join(" e ");

      const subjetividadeHtml =
        topDiv.length > 0 && hasAvRates
          ? `
        <div class="alert-box alert-blue" style="margin-top:0.65rem">
          <strong>Índice de subjetividade (|AV1 − AV2| &gt; 80 pts):</strong> no ENEM ${esc(String(anoRef))}, corretores mais divergiram em <strong>${esc(topDivText)}</strong>.
          Taxas globais sobre redações avaliadas: <strong>AV3 em ${esc(formatPctBr(av.av3_pct, 1))}</strong> e <strong>AV4 em ${esc(formatPctBr(av.av4_pct, 1))}</strong> (AV4 é subconjunto de AV3, não exclusivo).
        </div>`
          : "";

      let comparadorTableHtml = "";
      if (comparativo) {
        const faixaAtualLabel = formatFaixaBr(comparativo.faixa_atual);
        const refLabel = formatFaixaBr(comparativo.proxima_faixa);
        const notaRefMsg = comparativo.teto_atingido
          ? `Nota máxima simulada (1.000/1.000) — teto atingido! Comparação exibida apenas como referência da faixa ${esc(refLabel)}.`
          : comparativo.faixa_atual === "800+"
            ? `Na faixa ${esc(faixaAtualLabel)}, não há faixa superior: a referência é a média empírica da própria faixa ${esc(refLabel)}.`
            : `Sua nota (${esc(String(comparativo.nota_total))}) está na faixa ${esc(faixaAtualLabel)}; comparação frente à média nacional da próxima faixa (${esc(refLabel)}).`;

        const principalCod = comparativo.teto_atingido ? null : comparativo.gargalo_principal?.codigo ?? null;
        const gargaloRows = comparativo.competencias
          .map((item) => {
            const isPrincipal = principalCod !== null && item.codigo === principalCod;
            const gapClass = item.gap_vs_referencia < 0 ? "badge-amber" : "badge-green";
            return `<tr>
              <th scope="row">${esc(item.codigo)}${isPrincipal ? ` <span class="badge badge-amber">Gargalo principal</span>` : ""}</th>
              <td class="num">${esc(String(item.nota_simulada))}</td>
              <td class="num">${esc(formatNumBr(item.media_referencia, 2))}</td>
              <td class="num"><span class="badge ${gapClass}">${esc(formatGapBr(item.gap_vs_referencia))}</span></td>
              <td class="num">${esc(formatNumBr(item.media_nacional, 2))}</td>
              <td class="num">${esc(formatPctBr(item.div_av1_av2_pct, 2))}</td>
            </tr>`;
          })
          .join("");

        comparadorTableHtml = `
          <div class="offer-meta" style="margin:0.35rem 0 0.55rem">${notaRefMsg}</div>
          <div class="table-scroll">
            <table class="data-table">
              <caption class="sr-only">Comparativo das notas simuladas C1 a C5 frente à média nacional da faixa de referência no ENEM ${esc(String(anoRef))}</caption>
              <thead>
                <tr>
                  <th scope="col">Competência</th>
                  <th scope="col" class="num">Sua nota</th>
                  <th scope="col" class="num">Média ref. (${esc(refLabel)})</th>
                  <th scope="col" class="num">Diferença</th>
                  <th scope="col" class="num">Média nacional</th>
                  <th scope="col" class="num">Div. |AV1 − AV2| &gt; 80</th>
                </tr>
              </thead>
              <tbody>${gargaloRows}</tbody>
            </table>
          </div>
          <p class="disclaimer" style="margin-top:0.4rem">Base estatística: médias por competência sobre redações válidas sem problemas (n = ${esc(formatIntBr(stats2025.meta?.redacoes_validas_n))}); taxas de AV3, AV4 e Nota Zero sobre redações avaliadas (n = ${esc(formatIntBr(stats2025.avaliadores?.avaliadas_n))}, excluindo ausentes).</p>`;
      } else if (res.nota_zero_ativada) {
        comparadorTableHtml = `<div class="offer-meta" style="margin:0.35rem 0">Com Nota Zero ativada, elimine primeiro as causas eliminatórias antes de comparar gargalos de competência.</div>`;
      }

      stats2025Html = `
        <section class="sheet" aria-labelledby="redacao-ref-title" style="margin:0.85rem 0;padding:0.85rem;border:1px solid var(--border-hairline)"${cardSummary ? ` data-redacao-card-summary="${esc(cardSummary)}"` : ""}>
          <div class="offer-top">
            <h3 id="redacao-ref-title" style="margin:0;font-size:1rem">Referência Nacional ENEM ${esc(String(anoRef))} · Gargalo por Faixa</h3>
            ${cardSummary ? `<span class="badge badge-blue">${esc(cardSummary)}</span>` : ""}
          </div>
          ${comparadorTableHtml}
          ${subjetividadeHtml}
          ${causasResumo ? `<div class="offer-meta" style="margin-top:0.5rem"><strong>Principais causas de Nota Zero em ${esc(String(anoRef))} (sobre redações avaliadas):</strong> ${esc(causasResumo)}.</div>` : ""}
        </section>`;
    }

    const prioHtml = res.prioridades_estudo
      .map((p) => `<li>${esc(p)}</li>`)
      .join("");

    out.innerHTML = `
        <div class="badges-row" style="margin-bottom:0.75rem">
          <span class="badge ${res.nota_zero_ativada ? "badge-red" : res.nota_total >= 800 ? "badge-green" : "badge-amber"}">
            ${res.nota_zero_ativada ? "NOTA ZERO ATIVADA" : `Nota INEP: ${res.nota_total}/1000`}
          </span>
          <span class="badge badge-blue">C5: ${res.c5_elementos_presentes}/5 (${res.c5_pontuacao} pts)</span>
          <span class="badge badge-blue">Peso SISU: ${res.peso_redacao_percentual.toFixed(2)}%</span>
        </div>
        ${res.nota_zero_ativada ? `<div class="alert-box alert-red"><strong>Motivos Nota Zero INEP:</strong> ${esc(res.motivos_nota_zero.join(" | "))}${causasResumo ? `<br /><span style="font-size:0.84rem">Principais frequências reais entre redações avaliadas em ${esc(String(anoRef))}: ${esc(causasResumo)}.</span>` : ""}</div>` : ""}
        <div class="kpi-strip">
          <div class="kpi-box"><div class="kpi-label">Nota Simulada</div><div class="kpi-val">${res.nota_total}/1000</div></div>
          <div class="kpi-box"><div class="kpi-label">C5 (5 elementos)</div><div class="kpi-val">${res.c5_elementos_presentes}/5 (${res.c5_pontuacao})</div></div>
          <div class="kpi-box"><div class="kpi-label">Ganho até Meta</div><div class="kpi-val">+${res.impacto_sisu_meta_pontos.toFixed(2)} pts SISU</div></div>
          <div class="kpi-box"><div class="kpi-label">+1 nível / +40 pts</div><div class="kpi-val">+${res.impacto_por_elemento_c5_pontos.toFixed(2)} pts SISU</div></div>
        </div>
        ${stats2025Html}
        ${linterHtml}
        <h3 style="margin:0.85rem 0 0.45rem;font-size:1rem">Detalhamento das 5 Competências INEP</h3>
        <div class="offer-list">${compCards}</div>
        <h3 style="margin:0.85rem 0 0.45rem;font-size:1rem">Plano de Ação Prioritário</h3>
        <ul class="bullet-list">${prioHtml}</ul>
        <div style="margin:0.85rem 0">
          <div style="display:flex;gap:0.5rem;align-items:center;flex-wrap:wrap;margin-bottom:0.45rem">
            <button type="button" id="btn-copy-rubrica-byoai" class="btn btn-sm btn-primary">Copiar critérios do INEP para revisar com IA</button>
            <span id="redacao-byo-feedback" class="badge badge-green" role="status" aria-live="polite" hidden></span>
          </div>
          <textarea class="rubrica-preview" rows="5" readonly aria-label="Critérios do INEP anônimos para revisão com IA">${esc(res.rubrica_byo_ai_texto)}</textarea>
        </div>
        ${renderCitations(res.citacoes_legais, res.aviso_legal)}
      `;

    out.querySelector("#btn-copy-rubrica-byoai")?.addEventListener("click", async () => {
      const ok = await app.copyText(res.rubrica_byo_ai_texto);
      const fb = out.querySelector("#redacao-byo-feedback");
      if (ok && fb) {
        fb.textContent = "Rubrica INEP copiada ✓";
        fb.hidden = false;
        setTimeout(() => {
          fb.hidden = true;
        }, 2500);
      }
    });
  } catch (err) {
    out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
  }
}

export function bindEstudoPanelEvents(app) {
  if (app._estudoEventsBound) return;
  app._estudoEventsBound = true;

  document.getElementById("form-estudo")?.addEventListener("submit", (ev) => {
    ev.preventDefault();
    void renderEstudo(app);
  });
  document.querySelectorAll("[data-estudo-mode]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const mode = btn.getAttribute("data-estudo-mode") || "simulado";
      app.setEstudoMode(mode);
      app.estudoReviewReveal = false;
      app.saveState();
      void renderEstudo(app);
    });
  });
  document.getElementById("btn-estudo-demo")?.addEventListener("click", () => {
    loadEstudoDemoPack(app).catch((err) => {
      const badge = document.getElementById("estudo-status-badge");
      if (badge) {
        badge.textContent = "Falha ao carregar Demo";
        badge.className = "badge badge-red";
      }
      const out = document.getElementById("estudo-result");
      if (out) {
        out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
      }
    });
  });
  document.getElementById("estudo-import-pack")?.addEventListener("change", async (ev) => {
    const input = ev.target;
    const file = input?.files?.[0];
    if (file) await importEstudoPackFile(app, file);
    if (input) input.value = "";
  });
  document.getElementById("estudo-pack-select")?.addEventListener("change", (ev) => {
    app.estudoActivePackId = ev.target?.value || null;
    app.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
    void renderEstudo(app);
  });
  document.getElementById("estudo-area-filtro")?.addEventListener("change", () => {
    app.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
    void renderEstudo(app);
  });
  document.getElementById("estudo-export-progresso")?.addEventListener("click", async () => {
    try {
      const json = await exportEstudoProgress(app);
      triggerFileDownload(json, "estudante-br-progresso-sm2.json", "application/json");
      const badge = document.getElementById("estudo-status-badge");
      if (badge) {
        badge.textContent = "Progresso exportado ✓";
        badge.className = "badge badge-green";
      }
    } catch (err) {
      const out = document.getElementById("estudo-result");
      if (out) {
        out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
      }
    }
  });
  document.getElementById("estudo-import-progresso")?.addEventListener("change", async (ev) => {
    const input = ev.target;
    const file = input?.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const imported = await importEstudoProgress(app, text);
      const badge = document.getElementById("estudo-status-badge");
      if (badge) {
        badge.textContent = `Progresso restaurado (${imported} cartões)`;
        badge.className = "badge badge-green";
      }
      await renderEstudo(app);
    } catch (err) {
      const out = document.getElementById("estudo-result");
      if (out) {
        out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
      }
    } finally {
      if (input) input.value = "";
    }
  });
}

export async function initEstudoView(app, autoLoadDemoIfRequested = false) {
  ensureEstudoState(app);
  bindEstudoPanelEvents(app);
  try {
    const store = await ensureEstudoStore(app);
    app.estudoPacks = await store.listPacks();
    if (app.estudoPacks.length > 0 && !app.estudoActivePackId) {
      app.estudoActivePackId = app.estudoPacks[0].pack_id;
    }
    if (autoLoadDemoIfRequested && app.estudoPacks.length === 0) {
      await loadEstudoDemoPack(app);
      return;
    }
    await renderEstudo(app);
  } catch (err) {
    const out = document.getElementById("estudo-result");
    if (out) {
      out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
    }
  }
}

export async function loadEstudoDemoPack(app) {
  ensureEstudoState(app);
  const badge = document.getElementById("estudo-status-badge");
  if (badge) {
    badge.textContent = "Carregando simulado de exemplo…";
    badge.className = "badge badge-blue";
  }
  const { loadSameOriginPack } = await loadEngine("estudo");
  const store = await ensureEstudoStore(app);
  const loaded = await loadSameOriginPack(
    `${app.basePath}data/demo-pack.estudante-pack.json.gz`,
    `${app.basePath}data/demo-pack-manifest.json`,
  );
  await store.savePack(loaded.pack, loaded.sha256_gzip);
  app.estudoPacks = await store.listPacks();
  app.estudoActivePackId = loaded.pack.pack_id;
  app.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
  if (badge) {
    badge.textContent = `Exemplo pronto (${loaded.pack.questions.length} questões)`;
    badge.className = "badge badge-green";
  }
  await renderEstudo(app);
}

export async function importEstudoPackFile(app, file) {
  if (!file) return;
  ensureEstudoState(app);
  const badge = document.getElementById("estudo-status-badge");
  try {
    const { decodePackArrayBuffer, validarPacoteEstudante } = await loadEngine("estudo");
    const store = await ensureEstudoStore(app);
    const ab = await file.arrayBuffer();
    const decoded = await decodePackArrayBuffer(ab);
    const val = validarPacoteEstudante(decoded.pack, {
      actualSha256: decoded.sha256_gzip,
    });
    if (!val.valido) {
      throw new Error(val.erros.join(" | "));
    }
    await store.savePack(decoded.pack, decoded.sha256_gzip);
    app.estudoPacks = await store.listPacks();
    app.estudoActivePackId = decoded.pack.pack_id;
    app.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
    if (badge) {
      badge.textContent = `Importado: ${decoded.pack.pack_id} (${decoded.pack.questions.length} questões)`;
      badge.className = "badge badge-green";
    }
    await renderEstudo(app);
  } catch (err) {
    if (badge) {
      badge.textContent = "Pacote rejeitado";
      badge.className = "badge badge-red";
    }
    const out = document.getElementById("estudo-result");
    if (out) {
      out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
    }
  }
}

export function syncEstudoPackSelectors(app) {
  const packSel = document.getElementById("estudo-pack-select");
  const areaSel = document.getElementById("estudo-area-filtro");
  if (packSel) {
    if (app.estudoPacks.length === 0) {
      packSel.innerHTML = `<option value="">Nenhum pacote carregado ainda</option>`;
    } else {
      packSel.innerHTML = app.estudoPacks
        .map(
          (p) =>
            `<option value="${esc(p.pack_id)}"${p.pack_id === app.estudoActivePackId ? " selected" : ""}>${esc(p.title)} (${p.total_questions})</option>`,
        )
        .join("");
    }
  }
  const activeEntry = app.estudoPacks.find((p) => p.pack_id === app.estudoActivePackId) || app.estudoPacks[0] || null;
  if (activeEntry) {
    app.estudoActivePackId = activeEntry.pack_id;
  }
  if (areaSel) {
    const prevArea = areaSel.value || "todas";
    const areas = activeEntry?.pack?.questions
      ? Array.from(new Set(activeEntry.pack.questions.map((q) => q.area).filter(Boolean))).sort()
      : [];
    areaSel.innerHTML =
      `<option value="todas">Todas as áreas</option>` +
      areas.map((a) => `<option value="${esc(a)}">${esc(a)}</option>`).join("");
    if (areas.includes(prevArea)) areaSel.value = prevArea;
    else areaSel.value = "todas";
  }
  return activeEntry;
}

export async function renderEstudo(app) {
  ensureEstudoState(app);
  bindEstudoPanelEvents(app);
  const stage = document.getElementById("estudo-view-stage");
  const out = document.getElementById("estudo-result");
  if (!stage || !out) return;

  const tabSeq = app._tabSeq;
  const renderSeq = (app._estudoRenderSeq = (app._estudoRenderSeq || 0) + 1);
  const isStale = () =>
    app._estudoRenderSeq !== renderSeq ||
    app._tabSeq !== tabSeq ||
    app.viewMode !== "tool" ||
    app.activeTab !== "estudo";

  const { listDueAndErrorCards, recordStudyOutcome } = await loadEngine("estudo");
  if (isStale()) return;
  const store = await ensureEstudoStore(app);
  if (isStale()) return;

  const activeEntry = syncEstudoPackSelectors(app);
  const pack = activeEntry?.pack || null;
  const areaFilter = document.getElementById("estudo-area-filtro")?.value || "todas";
  const { due, errors, all } = await listDueAndErrorCards(store);
  if (isStale()) return;

  if (app.estudoMode === "criar") {
    await renderEstudoCriarStage(app, stage, renderSeq, tabSeq);
    if (isStale()) return;
  } else if (app.estudoMode === "pacotes") {
    renderEstudoPacotesStage(app, stage);
  } else if (!pack && app.estudoMode === "simulado") {
    stage.innerHTML = `
        <div class="alert-box alert-blue">
          Nenhum simulado carregado ainda. Clique em <strong>Carregar Simulado de Exemplo (12 questões)</strong>
          acima, importe um pacote salvo ou
          <button type="button" id="btn-empty-ir-criar" class="btn btn-sm btn-primary" style="margin-left:0.35rem">Criar suas próprias questões →</button>
        </div>`;
    stage.querySelector("#btn-empty-ir-criar")?.addEventListener("click", () => {
      app.setEstudoMode("criar");
      void renderEstudo(app);
    });
  } else if (app.estudoMode === "simulado") {
    const deck = (pack.questions || []).filter((q) => areaFilter === "todas" || q.area === areaFilter);
    if (deck.length === 0) {
      stage.innerHTML = `<div class="alert-box alert-amber">Nenhuma questão encontrada para a área selecionada.</div>`;
    } else {
      const idx = Math.min(app.estudoSession.index, deck.length - 1);
      app.estudoSession.index = idx;
      const q = deck[idx];
      const prevAnswer = app.estudoSession.answered[q.id] || null;
      const altHtml = q.question_kind === "discursiva_rubrica"
        ? `<ul class="bullet-list">${(q.rubric_criteria || []).map((c) => `<li>${esc(c)}</li>`).join("")}</ul>`
        : `<div class="estudo-option-list">${Object.entries(q.alternatives || {})
            .map(([k, text]) => {
              let cls = "estudo-option-btn";
              if (prevAnswer) {
                if (k === q.correct_option) cls += " is-correct";
                else if (k === prevAnswer.selected) cls += " is-wrong";
              }
              return `<button type="button" class="${cls}" data-estudo-opt="${esc(k)}"${prevAnswer ? " disabled" : ""}><strong>${esc(k)})</strong> ${esc(text)}</button>`;
            })
            .join("")}</div>`;

      stage.innerHTML = `
          <article class="offer-item" data-estudo-qid="${esc(q.id)}">
            <div class="offer-top">
              <h4 class="offer-title">Questão ${idx + 1} de ${deck.length} · ${esc(q.area)}</h4>
              <span class="badge badge-blue">${esc(q.discipline)} · ${esc(String(q.year))}</span>
            </div>
            <p style="margin:0.55rem 0;line-height:1.5">${esc(q.stem)}</p>
            ${q.has_image_dependency && q.alt_text ? `<div class="alert-box alert-blue"><strong>Audiodescrição WCAG:</strong> ${esc(q.alt_text)}</div>` : ""}
            ${altHtml}
            ${
              prevAnswer
                ? `<div class="alert-box ${prevAnswer.correct ? "alert-green" : "alert-red"}">
                    <strong>${prevAnswer.correct ? "Resposta correta!" : `Incorreta (Gabarito: ${esc(q.correct_option)}). Enviada ao Caderno de Erros para amanhã.`}</strong><br />
                    ${esc(q.explanation)}
                    <div class="offer-meta" style="margin-top:0.35rem">${esc(q.copyright_notice)}</div>
                  </div>`
                : ""
            }
            <div style="display:flex;gap:0.5rem;flex-wrap:wrap;margin-top:0.65rem">
              ${idx > 0 ? `<button type="button" id="btn-estudo-prev" class="btn btn-sm">← Anterior</button>` : ""}
              ${idx < deck.length - 1 ? `<button type="button" id="btn-estudo-next" class="btn btn-sm btn-primary">Próxima questão →</button>` : ""}
              <button type="button" id="btn-estudo-restart" class="btn btn-sm">Reiniciar simulado</button>
            </div>
          </article>`;

      stage.querySelectorAll("[data-estudo-opt]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const chosen = btn.getAttribute("data-estudo-opt");
          const isCorrect = chosen === q.correct_option;
          app.estudoSession.answered[q.id] = { selected: chosen, correct: isCorrect };
          if (isCorrect) app.estudoSession.correct += 1;
          else app.estudoSession.wrong += 1;
          await recordStudyOutcome(store, {
            packId: pack.pack_id,
            question: q,
            qualidade: isCorrect ? 4 : 1,
          });
          await renderEstudo(app);
        });
      });
      stage.querySelector("#btn-estudo-prev")?.addEventListener("click", () => {
        app.estudoSession.index = Math.max(0, app.estudoSession.index - 1);
        void renderEstudo(app);
      });
      stage.querySelector("#btn-estudo-next")?.addEventListener("click", () => {
        app.estudoSession.index = Math.min(deck.length - 1, app.estudoSession.index + 1);
        void renderEstudo(app);
      });
      stage.querySelector("#btn-estudo-restart")?.addEventListener("click", () => {
        app.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
        void renderEstudo(app);
      });
    }
  } else if (app.estudoMode === "sm2") {
    const packMap = new Map(app.estudoPacks.map((p) => [p.pack_id, p.pack]));
    const queue = due.length > 0 ? due : errors;
    if (queue.length === 0) {
      stage.innerHTML = `<div class="alert-box alert-green">Nenhum item pendente para revisão hoje. Resolva questões no Simulado para agendar revisões!</div>`;
    } else {
      const card = queue[0];
      const cardPack = packMap.get(card.pack_id) || pack;
      const q = (cardPack?.questions || []).find((item) => item.id === card.question_id) || null;
      const isZeroCopyrightCard = !q;
      const topicRaw = String(card.topic || card.question_id || "");
      const topicNoGab = topicRaw.replace(/\s*·\s*Gab\s+[A-EX]\b/i, "");
      const cardHeading = isZeroCopyrightCard
        ? `${topicNoGab} — consulte o PDF oficial do INEP pelo ano, cor do caderno e número da questão.`
        : q.stem;
      const revealHtml = isZeroCopyrightCard
        ? `<div class="alert-box alert-green">
            <strong>Referência oficial: ${esc(topicRaw)}</strong><br />
            Sem enunciados ou alternativas — consulte o PDF oficial do INEP pelo ano, cor do caderno e número da questão.
          </div>`
        : `<div class="alert-box alert-green">
            <strong>Gabarito: ${esc(q.correct_option || "Rubrica")}</strong> — ${esc(q.explanation)}
          </div>`;
      stage.innerHTML = `
          <article class="offer-item" data-sm2-card="${esc(card.card_key)}">
            <div class="offer-top">
              <h4 class="offer-title">Revisão Inteligente · ${esc(card.discipline || card.area)}</h4>
              <span class="badge ${card.caderno_erros ? "badge-red" : "badge-blue"}">${card.caderno_erros ? "Caderno de Erros" : `Rep: ${card.repeticoes}`} · Facilidade ${Number(card.fator_facilidade).toFixed(2)}</span>
            </div>
            <p style="margin:0.5rem 0">${esc(cardHeading)}</p>
            ${
              app.estudoReviewReveal
                ? `${revealHtml}
                  <div style="font-size:0.84rem;font-weight:600;margin-top:0.5rem">Avalie o quanto você lembrou:</div>
                  <div class="sm2-rating-row">
                    <button type="button" class="btn btn-sm" data-sm2-rate="0">0 · Errei</button>
                    <button type="button" class="btn btn-sm" data-sm2-rate="2">2 · Revisar logo</button>
                    <button type="button" class="btn btn-sm" data-sm2-rate="3">3 · Difícil</button>
                    <button type="button" class="btn btn-sm btn-primary" data-sm2-rate="4">4 · Bom</button>
                    <button type="button" class="btn btn-sm btn-primary" data-sm2-rate="5">5 · Fácil</button>
                  </div>`
                : `<button type="button" id="btn-sm2-reveal" class="btn btn-primary btn-sm">Revelar gabarito e avaliar</button>`
            }
          </article>`;

      stage.querySelector("#btn-sm2-reveal")?.addEventListener("click", () => {
        app.estudoReviewReveal = true;
        void renderEstudo(app);
      });
      stage.querySelectorAll("[data-sm2-rate]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const qual = Number(btn.getAttribute("data-sm2-rate"));
          const questionPayload = q || {
            id: card.question_id,
            area: card.area,
            discipline: card.discipline,
            topic: card.topic,
          };
          const outcome = await recordStudyOutcome(store, {
            packId: card.pack_id,
            question: questionPayload,
            qualidade: qual,
          });
          const badge = document.getElementById("estudo-status-badge");
          if (badge) {
            badge.textContent = `Próx. revisão em ${outcome.sm2.intervalo_novo_dias}d (${outcome.sm2.proxima_revisao_data})`;
            badge.className = outcome.sm2.entra_caderno_erros ? "badge badge-amber" : "badge badge-green";
          }
          app.estudoReviewReveal = false;
          await renderEstudo(app);
        });
      });
    }
  } else if (app.estudoMode === "caderno") {
    if (errors.length === 0) {
      stage.innerHTML = `<div class="alert-box alert-green">Caderno de Erros vazio! Questões que você errar no simulado aparecem aqui automaticamente.</div>`;
    } else {
      const rows = errors
        .map(
          (c) => `
            <article class="offer-item">
              <div class="offer-top">
                <h4 class="offer-title">${esc(c.discipline || c.area)} · ${esc(c.topic || c.question_id)}</h4>
                <span class="badge badge-red">Revisão: ${esc(c.proxima_revisao_data)}</span>
              </div>
              <div class="offer-meta">ID: ${esc(c.question_id)} · Revisões: ${c.total_revisoes} · Facilidade: ${Number(c.fator_facilidade).toFixed(2)}</div>
            </article>`,
        )
        .join("");
      stage.innerHTML = `
          <div style="margin-bottom:0.65rem;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.5rem">
            <strong>${errors.length} item(ns) no Caderno de Erros</strong>
            <button type="button" id="btn-caderno-ir-sm2" class="btn btn-primary btn-sm">Revisar agora</button>
          </div>
          <div class="offer-list">${rows}</div>`;
      stage.querySelector("#btn-caderno-ir-sm2")?.addEventListener("click", () => {
        app.setEstudoMode("sm2");
        app.estudoReviewReveal = false;
        void renderEstudo(app);
      });
    }
  } else {
    renderEstudoPacotesStage(app, stage);
  }

  const totalAnswered = app.estudoSession.correct + app.estudoSession.wrong;
  const pctAcerto = totalAnswered > 0 ? Math.round((app.estudoSession.correct * 100) / totalAnswered) : 0;

  out.innerHTML = `
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Pacotes locais</div><div class="kpi-val">${app.estudoPacks.length}</div></div>
        <div class="kpi-box"><div class="kpi-label">Sessão (Acertos)</div><div class="kpi-val">${app.estudoSession.correct}/${totalAnswered} (${pctAcerto}%)</div></div>
        <div class="kpi-box"><div class="kpi-label">Caderno de Erros</div><div class="kpi-val">${errors.length}</div></div>
        <div class="kpi-box"><div class="kpi-label">Cartões / Pendentes</div><div class="kpi-val">${all.length} / ${due.length}</div></div>
      </div>
      <div class="alert-box alert-blue">
        <strong>Armazenamento local e privado:</strong> seu histórico de revisão fica salvo apenas neste navegador, sem cadastro e removível a qualquer momento.
      </div>
      ${renderCitations(
        [
          {
            norma: "Revisão Espaçada & Lei nº 9.610/1998 (Direitos Autorais)",
            dispositivo: "Histórico local privado e pacotes compatíveis",
            url_oficial: "https://github.com/vstiago/estudante-br/blob/main/docs/PACK_SPEC.md",
            resumo: "Sem envio a servidores externos; dados e pacotes removíveis em 1 clique.",
          },
        ],
        "Módulo 100% offline e sem cadastro. Utilize apenas questões autorais ou com licença aberta.",
      )}
    `;
  if (!isStale()) {
    await app.finalizeResult("estudo", tabSeq);
  }
}

export async function renderEstudoCriarStage(
  app,
  stage,
  renderSeq = app._estudoRenderSeq,
  tabSeq = app._tabSeq,
) {
  ensureEstudoState(app);
  const {
    CSV_TEMPLATE_SAMPLE,
    buildByoAiPackPrompt,
    buildCustomEstudantePack,
    encodePackToGzipBytes,
    parseAndValidatePastedPackJson,
    parseQuestionsCsv,
  } = await loadEngine("pack-builder");
  const isStale = () =>
    (renderSeq !== undefined && app._estudoRenderSeq !== renderSeq) ||
    (tabSeq !== undefined && app._tabSeq !== tabSeq) ||
    app.viewMode !== "tool" ||
    app.activeTab !== "estudo" ||
    app.estudoMode !== "criar";
  if (isStale()) return;
  const store = await ensureEstudoStore(app);
  if (isStale()) return;

  const m = app.estudoBuilderMeta;
  let previewPrompt = "";
  try {
    previewPrompt = buildByoAiPackPrompt({
      tema: m.byoTema,
      examType: m.byoExame,
      quantidade: m.byoQtd,
    });
  } catch (err) {
    previewPrompt = err instanceof Error ? err.message : String(err);
  }

  const feedbackHtml = app.estudoBuilderFeedback
    ? `<div class="alert-box ${app.estudoBuilderFeedback.kind === "red" ? "alert-red" : "alert-green"}">${esc(app.estudoBuilderFeedback.text)}</div>`
    : "";

  const draftItemsHtml =
    app.estudoBuilderQuestions.length === 0
      ? `<p class="pack-builder-sub">Nenhuma questão no rascunho ainda. Importe um <code>.csv</code> ou adicione questões no formulário abaixo.</p>`
      : `<div class="pack-draft-list">${app.estudoBuilderQuestions
          .map(
            (q, idx) => `
              <div class="pack-draft-item">
                <div>
                  <strong>#${idx + 1} · ${esc(q.discipline)}</strong> (${esc(q.correct_option)})<br />
                  <span>${esc(q.stem.slice(0, 120))}${q.stem.length > 120 ? "…" : ""}</span>
                </div>
                <button type="button" class="btn btn-sm" data-builder-rm="${idx}">Remover</button>
              </div>`,
          )
          .join("")}</div>`;

  stage.innerHTML = `
      <div class="pack-builder-stack">
        ${feedbackHtml}
        <article class="pack-builder-card">
          <h4>1. Criador Manual &amp; Planilha CSV (100% Offline)</h4>
          <p class="pack-builder-sub">
            Crie flashcards ou simulados próprios, importe de planilhas (Excel/Sheets via CSV
            <code>;</code> ou <code>,</code>) e salve para praticar ou baixar como arquivo.
          </p>
          <div class="form-grid">
            <div class="field full">
              <label for="estudo-criar-titulo">Título do pacote autoral</label>
              <input id="estudo-criar-titulo" data-no-persist="true" type="text" value="${esc(m.title)}" />
            </div>
            <div class="field">
              <label for="estudo-criar-exame">Exame / Nível</label>
              <select id="estudo-criar-exame" data-no-persist="true">
                <option value="enem"${m.examType === "enem" ? " selected" : ""}>ENEM / Vestibular</option>
                <option value="etec"${m.examType === "etec" ? " selected" : ""}>Vestibulinho ETEC</option>
                <option value="if_tecnico"${m.examType === "if_tecnico" ? " selected" : ""}>Técnico IFs</option>
                <option value="encceja_medio"${m.examType === "encceja_medio" ? " selected" : ""}>ENCCEJA Médio</option>
                <option value="encceja_fund"${m.examType === "encceja_fund" ? " selected" : ""}>ENCCEJA Fundamental</option>
              </select>
            </div>
            <div class="field">
              <label for="estudo-criar-licenca">Licença do pacote autoral</label>
              <select id="estudo-criar-licenca" data-no-persist="true">
                <option value="CC0-1.0"${m.sourceLicense === "CC0-1.0" ? " selected" : ""}>CC0-1.0 (Livre)</option>
                <option value="MIT"${m.sourceLicense === "MIT" ? " selected" : ""}>MIT</option>
                <option value="CC-BY-4.0"${m.sourceLicense === "CC-BY-4.0" ? " selected" : ""}>CC-BY-4.0 (Com atribuição)</option>
              </select>
            </div>
          </div>

          <div style="display:flex;gap:0.5rem;flex-wrap:wrap;margin:0.6rem 0">
            <button type="button" id="btn-estudo-csv-template" class="btn btn-sm">Baixar modelo <code>.csv</code></button>
            <label class="btn btn-sm" for="estudo-criar-csv-file" style="cursor:pointer">Importar CSV (<code>;</code> ou <code>,</code>)</label>
            <input id="estudo-criar-csv-file" data-no-persist="true" type="file" accept=".csv,.txt" hidden />
          </div>

          <div class="form-grid">
            <div class="field">
              <label for="estudo-criar-area">Área</label>
              <input id="estudo-criar-area" data-no-persist="true" type="text" value="Ciências da Natureza" />
            </div>
            <div class="field">
              <label for="estudo-criar-disciplina">Disciplina</label>
              <input id="estudo-criar-disciplina" data-no-persist="true" type="text" value="Física" />
            </div>
            <div class="field full">
              <label for="estudo-criar-assunto">Assunto</label>
              <input id="estudo-criar-assunto" data-no-persist="true" type="text" value="Revisão autoral" />
            </div>
            <div class="field full">
              <label for="estudo-criar-enunciado">Enunciado da questão</label>
              <textarea id="estudo-criar-enunciado" data-no-persist="true" rows="2" placeholder="Digite o enunciado sem dados pessoais..."></textarea>
            </div>
            <div class="field">
              <label for="estudo-criar-alt-a">Alternativa A</label>
              <input id="estudo-criar-alt-a" data-no-persist="true" type="text" />
            </div>
            <div class="field">
              <label for="estudo-criar-alt-b">Alternativa B</label>
              <input id="estudo-criar-alt-b" data-no-persist="true" type="text" />
            </div>
            <div class="field">
              <label for="estudo-criar-alt-c">Alternativa C</label>
              <input id="estudo-criar-alt-c" data-no-persist="true" type="text" />
            </div>
            <div class="field">
              <label for="estudo-criar-alt-d">Alternativa D</label>
              <input id="estudo-criar-alt-d" data-no-persist="true" type="text" />
            </div>
            <div class="field">
              <label for="estudo-criar-alt-e">Alternativa E (opcional)</label>
              <input id="estudo-criar-alt-e" data-no-persist="true" type="text" />
            </div>
            <div class="field">
              <label for="estudo-criar-gabarito">Gabarito</label>
              <select id="estudo-criar-gabarito" data-no-persist="true">
                <option value="A">A</option>
                <option value="B">B</option>
                <option value="C" selected>C</option>
                <option value="D">D</option>
                <option value="E">E</option>
              </select>
            </div>
            <div class="field full">
              <label for="estudo-criar-explicacao">Comentário / Resolução (opcional)</label>
              <input id="estudo-criar-explicacao" data-no-persist="true" type="text" placeholder="Passo a passo da resposta correta..." />
            </div>
          </div>

          <div style="margin-top:0.55rem">
            <button type="button" id="btn-estudo-add-q" class="btn btn-sm">+ Adicionar questão ao rascunho</button>
          </div>
          <h5 style="margin:0.75rem 0 0.35rem;font-size:0.88rem">Questões no rascunho (${app.estudoBuilderQuestions.length})</h5>
          ${draftItemsHtml}
          <div style="display:flex;gap:0.5rem;flex-wrap:wrap;margin-top:0.65rem">
            <button type="button" id="btn-estudo-save-local" class="btn btn-sm btn-primary"${app.estudoBuilderQuestions.length === 0 ? " disabled" : ""}>Salvar na Biblioteca Local &amp; Praticar</button>
            <button type="button" id="btn-estudo-download-gz" class="btn btn-sm"${app.estudoBuilderQuestions.length === 0 ? " disabled" : ""}>Baixar pacote (.json.gz)</button>
          </div>
        </article>

        <details class="advanced-details">
          <summary>Opções avançadas: gerar questões com sua IA externa e colar JSON</summary>
          <article class="pack-builder-card" style="margin-top:0.65rem">
            <h4>2. Gerar questões com sua IA favorita &amp; Colar JSON</h4>
            <p class="pack-builder-sub">
              Copie o comando pronto, peça questões inéditas ao Gemini, ChatGPT ou Claude e cole o JSON abaixo.
            </p>
            <div class="form-grid">
              <div class="field full">
                <label for="estudo-byo-tema">Tema / Assunto para estudar (sem dados pessoais)</label>
                <input id="estudo-byo-tema" data-no-persist="true" type="text" value="${esc(m.byoTema)}" />
              </div>
              <div class="field">
                <label for="estudo-byo-exame">Estilo da prova</label>
                <select id="estudo-byo-exame" data-no-persist="true">
                  <option value="enem"${m.byoExame === "enem" ? " selected" : ""}>ENEM / Vestibular</option>
                  <option value="etec"${m.byoExame === "etec" ? " selected" : ""}>Vestibulinho ETEC</option>
                  <option value="if_tecnico"${m.byoExame === "if_tecnico" ? " selected" : ""}>Técnico IFs</option>
                  <option value="encceja_medio"${m.byoExame === "encceja_medio" ? " selected" : ""}>ENCCEJA Médio</option>
                  <option value="encceja_fund"${m.byoExame === "encceja_fund" ? " selected" : ""}>ENCCEJA Fundamental</option>
                </select>
              </div>
              <div class="field">
                <label for="estudo-byo-qtd">Questões (1–30)</label>
                <input id="estudo-byo-qtd" data-no-persist="true" type="number" min="1" max="30" value="${esc(String(m.byoQtd))}" />
              </div>
            </div>
            <div style="display:flex;gap:0.5rem;align-items:center;flex-wrap:wrap;margin:0.55rem 0">
              <button type="button" id="btn-estudo-copy-byo" class="btn btn-sm btn-primary">Copiar comando para sua IA</button>
              <span id="estudo-byo-copy-fb" class="badge badge-green" hidden></span>
            </div>
            <textarea id="estudo-byo-prompt-preview" data-no-persist="true" class="rubrica-preview" rows="4" readonly aria-label="Comando para gerar pacote com IA">${esc(previewPrompt)}</textarea>
            <div class="field full" style="margin-top:0.65rem">
              <label for="estudo-byo-json">Colar JSON gerado pela IA</label>
              <textarea id="estudo-byo-json" data-no-persist="true" rows="4" placeholder='Cole aqui o JSON gerado pela IA'>${esc(m.byoDraftText || "")}</textarea>
            </div>
            <div style="display:flex;gap:0.5rem;flex-wrap:wrap;margin-top:0.5rem">
              <button type="button" id="btn-estudo-import-json" class="btn btn-sm btn-primary">Validar &amp; Importar JSON</button>
              <button type="button" id="btn-estudo-download-json-gz" class="btn btn-sm">Baixar pacote (.json.gz)</button>
            </div>
          </article>
        </details>
      </div>`;

  const refreshPrompt = () => {
    app.estudoBuilderMeta.byoTema = stage.querySelector("#estudo-byo-tema")?.value || "";
    app.estudoBuilderMeta.byoExame = stage.querySelector("#estudo-byo-exame")?.value || "enem";
    app.estudoBuilderMeta.byoQtd = Number(stage.querySelector("#estudo-byo-qtd")?.value || 10);
    const preview = stage.querySelector("#estudo-byo-prompt-preview");
    if (preview) {
      try {
        preview.value = buildByoAiPackPrompt({
          tema: app.estudoBuilderMeta.byoTema,
          examType: app.estudoBuilderMeta.byoExame,
          quantidade: app.estudoBuilderMeta.byoQtd,
        });
      } catch (err) {
        preview.value = err instanceof Error ? err.message : String(err);
      }
    }
  };
  stage.querySelector("#estudo-byo-tema")?.addEventListener("input", refreshPrompt);
  stage.querySelector("#estudo-byo-exame")?.addEventListener("change", refreshPrompt);
  stage.querySelector("#estudo-byo-qtd")?.addEventListener("input", refreshPrompt);
  stage.querySelector("#estudo-byo-json")?.addEventListener("input", (ev) => {
    app.estudoBuilderMeta.byoDraftText = ev.target?.value || "";
  });
  stage.querySelector("#estudo-criar-titulo")?.addEventListener("input", (ev) => {
    app.estudoBuilderMeta.title = ev.target?.value || "";
  });
  stage.querySelector("#estudo-criar-exame")?.addEventListener("change", (ev) => {
    app.estudoBuilderMeta.examType = ev.target?.value || "enem";
  });
  stage.querySelector("#estudo-criar-licenca")?.addEventListener("change", (ev) => {
    app.estudoBuilderMeta.sourceLicense = ev.target?.value || "CC0-1.0";
  });

  stage.querySelector("#btn-estudo-copy-byo")?.addEventListener("click", async () => {
    try {
      const promptText = buildByoAiPackPrompt({
        tema: app.estudoBuilderMeta.byoTema,
        examType: app.estudoBuilderMeta.byoExame,
        quantidade: app.estudoBuilderMeta.byoQtd,
      });
      const ok = await app.copyText(promptText);
      const fb = stage.querySelector("#estudo-byo-copy-fb");
      if (fb) {
        fb.textContent = ok ? "Comando copiado ✓" : "Copie manualmente da caixa abaixo";
        fb.hidden = false;
        setTimeout(() => {
          fb.hidden = true;
        }, 2500);
      }
    } catch (err) {
      app.estudoBuilderFeedback = {
        kind: "red",
        text: err instanceof Error ? err.message : String(err),
      };
      await renderEstudo(app);
    }
  });

  const handleByoJson = async (mode) => {
    const raw = stage.querySelector("#estudo-byo-json")?.value || "";
    app.estudoBuilderMeta.byoDraftText = raw;
    try {
      const res = await parseAndValidatePastedPackJson(raw);
      if (mode === "download") {
        triggerFileDownload(res.gzBytes, res.filename, "application/gzip");
        app.estudoBuilderFeedback = {
          kind: "green",
          text: `Arquivo ${res.filename} exportado com sucesso.`,
        };
        await renderEstudo(app);
        return;
      }
      await store.savePack(res.pack, res.sha256_gzip);
      app.estudoPacks = await store.listPacks();
      app.estudoActivePackId = res.pack.pack_id;
      app.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
      app.estudoBuilderMeta.byoDraftText = "";
      app.estudoBuilderFeedback = null;
      const badge = document.getElementById("estudo-status-badge");
      if (badge) {
        badge.textContent = `Importado (${res.pack.questions.length} questões)`;
        badge.className = "badge badge-green";
      }
      app.setEstudoMode("simulado");
      await renderEstudo(app);
    } catch (err) {
      app.estudoBuilderFeedback = {
        kind: "red",
        text: err instanceof Error ? err.message : String(err),
      };
      await renderEstudo(app);
    }
  };
  stage.querySelector("#btn-estudo-import-json")?.addEventListener("click", () => handleByoJson("import"));
  stage.querySelector("#btn-estudo-download-json-gz")?.addEventListener("click", () => handleByoJson("download"));

  stage.querySelector("#btn-estudo-csv-template")?.addEventListener("click", () => {
    triggerFileDownload(CSV_TEMPLATE_SAMPLE, "modelo-questoes-estudante-br.csv", "text/csv;charset=utf-8");
  });

  stage.querySelector("#estudo-criar-csv-file")?.addEventListener("change", async (ev) => {
    const input = ev.target;
    const file = input?.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = parseQuestionsCsv(text, { examType: app.estudoBuilderMeta.examType });
      if (parsed.questions.length > 0) {
        app.estudoBuilderQuestions.push(...parsed.questions);
      }
      const errHint = parsed.errors.length > 0 ? ` (${parsed.errors.slice(0, 3).join("; ")})` : "";
      app.estudoBuilderFeedback = {
        kind: parsed.questions.length > 0 ? "green" : "red",
        text: `${parsed.questions.length} questão(ões) importada(s) do CSV${errHint}.`,
      };
      await renderEstudo(app);
    } catch (err) {
      app.estudoBuilderFeedback = {
        kind: "red",
        text: err instanceof Error ? err.message : String(err),
      };
      await renderEstudo(app);
    } finally {
      if (input) input.value = "";
    }
  });

  stage.querySelector("#btn-estudo-add-q")?.addEventListener("click", async () => {
    const getVal = (id) => String(stage.querySelector(id)?.value || "").trim();
    const area = getVal("#estudo-criar-area") || "Geral";
    const discipline = getVal("#estudo-criar-disciplina") || "Revisão";
    const topic = getVal("#estudo-criar-assunto") || "Questão autoral";
    const stem = getVal("#estudo-criar-enunciado");
    const alts = {};
    for (const [sel, letter] of [
      ["#estudo-criar-alt-a", "A"],
      ["#estudo-criar-alt-b", "B"],
      ["#estudo-criar-alt-c", "C"],
      ["#estudo-criar-alt-d", "D"],
      ["#estudo-criar-alt-e", "E"],
    ]) {
      const v = getVal(sel);
      if (v) alts[letter] = v;
    }
    const correct = getVal("#estudo-criar-gabarito").toUpperCase();
    const explanation = getVal("#estudo-criar-explicacao") || "Revise os conceitos desta questão.";

    const joined = [area, discipline, topic, stem, explanation, ...Object.values(alts)].join(" ");
    const pii = detectPII(joined);
    if (pii.length > 0) {
      app.estudoBuilderFeedback = {
        kind: "red",
        text: `Questão bloqueada por conter possível dado pessoal (${pii.join(", ")}).`,
      };
      await renderEstudo(app);
      return;
    }
    if (!stem || Object.keys(alts).length < 4 || !(correct in alts)) {
      app.estudoBuilderFeedback = {
        kind: "red",
        text: "Preencha enunciado, alternativas A–D e selecione um gabarito válido.",
      };
      await renderEstudo(app);
      return;
    }

    app.estudoBuilderQuestions.push({
      exam_type: app.estudoBuilderMeta.examType,
      area,
      discipline,
      topic,
      stem,
      alternatives: alts,
      correct_option: correct,
      explanation,
    });
    app.estudoBuilderFeedback = {
      kind: "green",
      text: `Questão adicionada ao rascunho (${app.estudoBuilderQuestions.length} no total).`,
    };
    await renderEstudo(app);
  });

  stage.querySelectorAll("[data-builder-rm]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const idx = Number(btn.getAttribute("data-builder-rm"));
      if (Number.isInteger(idx) && idx >= 0 && idx < app.estudoBuilderQuestions.length) {
        app.estudoBuilderQuestions.splice(idx, 1);
        app.estudoBuilderFeedback = null;
        await renderEstudo(app);
      }
    });
  });

  const finalizeDraftPack = async (mode) => {
    try {
      const pack = buildCustomEstudantePack({
        title: app.estudoBuilderMeta.title,
        examType: app.estudoBuilderMeta.examType,
        sourceLicense: app.estudoBuilderMeta.sourceLicense,
        questions: app.estudoBuilderQuestions,
      });
      const enc = await encodePackToGzipBytes(pack);
      if (mode === "download") {
        triggerFileDownload(enc.gzBytes, enc.filename, "application/gzip");
        app.estudoBuilderFeedback = {
          kind: "green",
          text: `Pacote ${enc.filename} baixado (${enc.size_bytes} bytes · integridade verificada).`,
        };
        await renderEstudo(app);
        return;
      }
      await store.savePack(pack, enc.sha256_gzip);
      app.estudoPacks = await store.listPacks();
      app.estudoActivePackId = pack.pack_id;
      app.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
      app.estudoBuilderFeedback = null;
      const badge = document.getElementById("estudo-status-badge");
      if (badge) {
        badge.textContent = `Criado: ${pack.pack_id} (${pack.questions.length} itens · verificado ✓)`;
        badge.className = "badge badge-green";
      }
      app.setEstudoMode("simulado");
      await renderEstudo(app);
    } catch (err) {
      app.estudoBuilderFeedback = {
        kind: "red",
        text: err instanceof Error ? err.message : String(err),
      };
      await renderEstudo(app);
    }
  };
  stage.querySelector("#btn-estudo-save-local")?.addEventListener("click", () => finalizeDraftPack("save"));
  stage.querySelector("#btn-estudo-download-gz")?.addEventListener("click", () => finalizeDraftPack("download"));
}

export function renderEstudoPacotesStage(app, stage) {
  const packsHtml =
    app.estudoPacks.length === 0
      ? `<div class="alert-box alert-blue">Nenhum simulado salvo ainda. Carregue o <strong>Simulado de Exemplo (12 questões)</strong> acima, importe um pacote salvo ou crie o seu em <strong>Criar Pacote</strong>.</div>`
      : app.estudoPacks
          .map(
            (p) => `
              <article class="offer-item">
                <div class="offer-top">
                  <h4 class="offer-title">${esc(p.title)}</h4>
                  <span class="badge badge-green">${esc(p.source_license)} · ${p.total_questions} questões</span>
                </div>
                <div class="offer-meta">${esc(p.copyright_notice)}</div>
                <div style="display:flex;gap:0.45rem;flex-wrap:wrap;margin-top:0.5rem">
                  <button type="button" class="btn btn-sm" data-pack-download="${esc(p.pack_id)}">Baixar <code>.json.gz</code></button>
                  <button type="button" class="btn btn-sm" data-pack-remove="${esc(p.pack_id)}">Remover</button>
                </div>
              </article>`,
          )
          .join("");

  stage.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.5rem;margin-bottom:0.75rem">
        <strong>Seus simulados salvos no aparelho</strong>
        <button type="button" id="btn-pacotes-ir-criar" class="btn btn-sm btn-primary">Criar suas próprias questões →</button>
      </div>
      <div class="offer-list">${packsHtml}</div>
      <details class="advanced-details">
        <summary>Opções avançadas: onde gerar mais pacotes (Colab, bancos abertos e CLI)</summary>
        <div class="pack-guide-grid">
          <article class="pack-guide-card">
            <strong>1. Criador no Navegador / Planilha CSV</strong>
            <p>Monte seu próprio simulado manualmente, importe planilha <code>.csv</code> ou gere questões inéditas com sua IA favorita.</p>
          </article>
          <article class="pack-guide-card">
            <strong>2. Google Colab (Sem Instalar Python)</strong>
            <p>Compile bancos abertos direto em <code>.estudante-pack.json.gz</code> no navegador.<br /><a href="https://colab.research.google.com/github/vstiago/estudante-br/blob/main/notebooks/gerar_pacote_estudante_br.ipynb" target="_blank" rel="noopener">Abrir notebook no Colab ↗</a></p>
          </article>
          <article class="pack-guide-card">
            <strong>3. Bancos Abertos (Hugging Face)</strong>
            <p>
              <a href="https://huggingface.co/datasets/maritaca-ai/enem" target="_blank" rel="noopener">maritaca-ai/enem</a> (Apache-2.0) ·
              <a href="https://huggingface.co/datasets/HenriqueGodoy/Alvorada-bench" target="_blank" rel="noopener">Alvorada-bench</a> (MIT) ·
              <a href="https://huggingface.co/datasets/Tropic-AI/BLUEX-v2" target="_blank" rel="noopener">BLUEX-v2</a> (CC-BY-4.0)
            </p>
          </article>
          <article class="pack-guide-card">
            <strong>4. Linha de Comando (CLI) &amp; Especificação</strong>
            <p>Rode <code>python -m etl.packs.compile_pack --source alvorada --fetch-hf</code> ou consulte a <a href="https://github.com/vstiago/estudante-br/blob/main/docs/PACK_SPEC.md" target="_blank" rel="noopener">Especificação LDA ↗</a>.</p>
          </article>
        </div>
        <div class="alert-box alert-blue">
          <strong>Direitos autorais (Lei nº 9.610/1998):</strong> somente pacotes locais ou com licença aberta compatível (MIT / Apache-2.0 / CC-BY-4.0 / CC0 / Domínio Público) são aceitos.
        </div>
      </details>`;

  stage.querySelector("#btn-pacotes-ir-criar")?.addEventListener("click", () => {
    app.setEstudoMode("criar");
    void renderEstudo(app);
  });
  stage.querySelectorAll("[data-pack-download]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        const pid = btn.getAttribute("data-pack-download");
        const entry = app.estudoPacks.find((p) => p.pack_id === pid);
        if (!entry?.pack) return;
        const { encodePackToGzipBytes } = await loadEngine("pack-builder");
        const enc = await encodePackToGzipBytes(entry.pack);
        triggerFileDownload(enc.gzBytes, enc.filename, "application/gzip");
      } catch (err) {
        const out = document.getElementById("estudo-result");
        if (out) {
          out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : "Erro ao exportar pacote.")}</div>`;
        }
      }
    });
  });
  stage.querySelectorAll("[data-pack-remove]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try {
        const pid = btn.getAttribute("data-pack-remove");
        if (!pid) return;
        const { deletePackFromStore } = await loadEngine("estudo");
        const store = await ensureEstudoStore(app);
        await deletePackFromStore(store, pid);
        app.estudoPacks = await store.listPacks();
        if (app.estudoActivePackId === pid) {
          app.estudoActivePackId = app.estudoPacks[0]?.pack_id || null;
          app.estudoSession = { index: 0, answered: {}, correct: 0, wrong: 0 };
        }
        await renderEstudo(app);
      } catch (err) {
        const out = document.getElementById("estudo-result");
        if (out) {
          out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : "Erro ao remover pacote.")}</div>`;
        }
      }
    });
  });
}

export async function runTriCronograma(app) {
  void initTriAutopsia(app);
  void initTriGps(app);
  const out = document.getElementById("tri-cronograma-result");
  if (!out || !app.paramsData?.tri_enem_faixas) return;

  const tabSeq = app._tabSeq;
  const runSeq = (app._triSeq = (app._triSeq || 0) + 1);
  const isStale = () =>
    app._triSeq !== runSeq ||
    app._tabSeq !== tabSeq ||
    app.viewMode !== "tool" ||
    app.activeTab !== "tri-cronograma";

  try {
    const [triBundle, pctBundle] = await Promise.all([
      loadEngine("tri-cronograma").then(async (mod) => ({
        mod,
        curvasDetail: await mod
          .loadEnemTriCurvas(`${app.basePath}data/enem-tri-curvas.json.gz`)
          .catch(() => null),
      })),
      loadEngine("enem-percentis")
        .then(async (mod) => ({
          mod,
          data: await mod.loadEnemPercentis(`${app.basePath}data/enem-percentis.json.gz`),
        }))
        .catch(() => null),
    ]);
    if (isStale()) return;

    const { estimarTriECronograma } = triBundle.mod;
    const curvasDetail = triBundle.curvasDetail;
    const percentisMod = pctBundle?.mod ?? null;
    const percentisData = pctBundle?.data ?? null;

    const triUf = String(document.getElementById("tri-uf")?.value || "").trim().toUpperCase();
    const fmtTopPct = (val) => `${val.toFixed(1).replace(".", ",")}%`;
    const formatPosicao = (pctRes, escopoLabel) => {
      if (!pctRes || pctRes.suppressed || pctRes.top_pct === null) return "";
      if (pctRes.posicao_faixa === "abaixo_p1") return `< P1 ${escopoLabel}`;
      if (pctRes.posicao_faixa === "acima_p99_5") return `Top ≤ 0,5% ${escopoLabel}`;
      return `Top ${fmtTopPct(pctRes.top_pct)} ${escopoLabel}`;
    };
    const calcMediaSimples5 = (values) => {
      let sum = 0n;
      for (const v of values) {
        const num = Number(v);
        if (!Number.isFinite(num) || num < 0 || num > 1000) return null;
        const raw = num === 0 ? "0" : String(num);
        sum += parseBigScaled(/[eE]/.test(raw) ? num.toFixed(8) : raw, 8);
      }
      const scale = 10n ** 8n;
      const intPart = sum / scale;
      const fracPart = String(sum % scale).padStart(8, "0");
      return divRoundHalfUp(`${intPart}.${fracPart}`, 5, 2);
    };
    const areaToCode = {
      "Linguagens (LC)": "LC",
      "Humanas (CH)": "CH",
      "Natureza (CN)": "CN",
      "Matemática (MT)": "MT",
    };
    const resolveTopHint = (nota, provaCode, anoRef, suffix = "") => {
      if (!percentisMod || !percentisData || typeof nota !== "number" || !Number.isFinite(nota)) {
        return "";
      }
      const refAno = [2023, 2024, 2025].includes(anoRef) ? anoRef : 2025;
      /** @type {string[]} */
      const parts = [];
      try {
        const br = percentisMod.consultarPercentilEnem(nota, provaCode, refAno, "BR", percentisData);
        const brLabel = formatPosicao(br, "Brasil");
        if (brLabel) parts.push(brLabel);
        if (triUf && triUf !== "BR") {
          const ufRes = percentisMod.consultarPercentilEnem(
            nota,
            provaCode,
            refAno,
            triUf,
            percentisData,
          );
          const ufLabel = formatPosicao(ufRes, triUf);
          if (ufLabel) parts.push(ufLabel);
        }
      } catch {
        return "";
      }
      if (parts.length === 0) return "";
      return `${parts.join(" · ")}${suffix}`;
    };

    const redacaoInputRaw = document.getElementById("tri-redacao")?.value || "800";
    const modoPriorizacaoRaw =
      document.getElementById("tri-modo-priorizacao")?.value || "pesos_edital";
    const modoPriorizacao =
      modoPriorizacaoRaw === "roi_marginal" ? "roi_marginal" : "pesos_edital";
    const res = estimarTriECronograma(
      {
        acertos_lc: document.getElementById("tri-acertos-lc")?.value || "30",
        acertos_ch: document.getElementById("tri-acertos-ch")?.value || "30",
        acertos_cn: document.getElementById("tri-acertos-cn")?.value || "25",
        acertos_mt: document.getElementById("tri-acertos-mt")?.value || "30",
        nota_redacao_estimada: redacaoInputRaw,
        peso_lc: document.getElementById("tri-peso-lc")?.value || "1",
        peso_ch: document.getElementById("tri-peso-ch")?.value || "1",
        peso_cn: document.getElementById("tri-peso-cn")?.value || "1",
        peso_mt: document.getElementById("tri-peso-mt")?.value || "1",
        peso_redacao: document.getElementById("tri-peso-red")?.value || "1",
        horas_estudo_semana: document.getElementById("tri-horas")?.value || "15",
        semanas_ate_prova: document.getElementById("tri-semanas")?.value || "20",
        modo_priorizacao: modoPriorizacao,
      },
      app.paramsData.tri_enem_faixas,
      curvasDetail,
    );

    const hasCurvas =
      Array.isArray(res.comparativo_multi_enem) &&
      res.comparativo_multi_enem.some(
        (c) => c && c.por_ano && Object.keys(c.por_ano).length > 0,
      );
    const fmtDelta = (v) => (v === null || v === undefined ? "—" : `${v > 0 ? "+" : ""}${v.toFixed(1)}`);
    const fmtOpt = (v) => (v === null || v === undefined ? "—" : v.toFixed(1));

    const areaRows = res.faixas_areas
      .map((a) => {
        const provaCode = areaToCode[a.area] || "";
        if (hasCurvas) {
          const hasAreaCurve =
            a.tri_p10 !== null &&
            a.tri_p50_ref !== null &&
            a.tri_p90 !== null &&
            a.amplitude_p90_p10 !== null;
          const anoSuffix =
            a.tri_faixa_ano !== null && a.tri_faixa_ano !== 2025 ? ` (${a.tri_faixa_ano})` : "";
          const p10Txt = hasAreaCurve ? a.tri_p10.toFixed(1) : "—";
          const p50Txt = hasAreaCurve ? `${a.tri_p50_ref.toFixed(1)}${anoSuffix}` : "—";
          const p90Txt = hasAreaCurve ? a.tri_p90.toFixed(1) : "—";
          const ampTxt = hasAreaCurve ? `${a.amplitude_p90_p10.toFixed(1)} pts` : "—";
          const topHint =
            hasAreaCurve && provaCode
              ? resolveTopHint(a.tri_p50_ref, provaCode, a.tri_faixa_ano ?? 2025)
              : "";
          const topHtml = topHint ? `<div class="field-hint">${esc(topHint)}</div>` : "";
          return `<tr><th scope="row">${esc(a.area)}</th><td>${a.acertos}/45</td><td>${p10Txt}</td><td><strong>${p50Txt}</strong>${topHtml}</td><td>${p90Txt}</td><td>${ampTxt}</td><td>${a.tri_min.toFixed(1)}–${a.tri_max.toFixed(1)}</td></tr>`;
        }
        const topHint = provaCode
          ? resolveTopHint(a.tri_mediana, provaCode, 2025, " (ref. 2025)")
          : "";
        const topHtml = topHint ? `<div class="field-hint">${esc(topHint)}</div>` : "";
        return `<tr><th scope="row">${esc(a.area)}</th><td>${a.acertos}/45</td><td>${a.tri_min.toFixed(2)}</td><td><strong>${a.tri_mediana.toFixed(2)}</strong>${topHtml}</td><td>${a.tri_max.toFixed(2)}</td></tr>`;
      })
      .join("");
    const notaRedVal = roundHalfUp(redacaoInputRaw, 2);
    const notas5Simples = [
      ...res.faixas_areas.map((a) => (hasCurvas && a.tri_p50_ref !== null ? a.tri_p50_ref : a.tri_mediana)),
      notaRedVal,
    ];
    const mediaSimples5 = calcMediaSimples5(notas5Simples);
    const allAreas2025 =
      hasCurvas && res.faixas_areas.every((a) => a.tri_faixa_ano === 2025 && a.tri_p50_ref !== null);
    const mediaRefLabel = allAreas2025 ? "2025" : "ref. 2025";
    const mediaTopHint =
      mediaSimples5 !== null ? resolveTopHint(mediaSimples5, "MEDIA_5", 2025) : "";

    const areaTableHead = hasCurvas
      ? `<thead><tr><th scope="col">Área</th><th scope="col">Acertos</th><th scope="col">P10</th><th scope="col">Mediana (P50)</th><th scope="col">P90</th><th scope="col">Amplitude (P90−P10)</th><th scope="col">Mín.–Máx. (2023–25)</th></tr></thead>`
      : `<thead><tr><th scope="col">Área</th><th scope="col">Acertos</th><th scope="col">Mín.</th><th scope="col">Mediana</th><th scope="col">Máx.</th></tr></thead>`;

    let multiEnemHtml = "";
    if (hasCurvas) {
      const nomesPorSigla = {
        LC: "Linguagens (LC)",
        CH: "Humanas (CH)",
        CN: "Natureza (CN)",
        MT: "Matemática (MT)",
      };
      const compRows = res.comparativo_multi_enem
        .map((c) => {
          const y23 = c.por_ano?.["2023"];
          const y24 = c.por_ano?.["2024"];
          const y25 = c.por_ano?.["2025"];
          const latestEntry = y25 ?? y24 ?? y23 ?? null;
          const latestAmpTxt = latestEntry
            ? `${latestEntry.amplitude_p90_p10.toFixed(1)} pts${latestEntry.ano !== 2025 ? ` (${latestEntry.ano})` : ""}`
            : "—";
          return `<tr><th scope="row">${esc(nomesPorSigla[c.area] || c.area)}</th><td>${c.acertos}/45</td><td>${fmtOpt(y23?.p50)}</td><td>${fmtOpt(y24?.p50)}</td><td><strong>${fmtOpt(y25?.p50)}</strong></td><td>${fmtDelta(c.delta_25_minus_23)}</td><td>${fmtDelta(c.delta_25_minus_24)}</td><td>${latestAmpTxt}</td></tr>`;
        })
        .join("");

      multiEnemHtml = `
      <section aria-labelledby="tri-multi-enem-heading" style="margin:0.85rem 0">
        <h3 id="tri-multi-enem-heading" style="margin:0 0 0.4rem;font-size:0.95rem">Comparativo Multi-ENEM (2023–2025) e deriva da mediana</h3>
        <div class="alert-box alert-blue" role="note" style="margin-bottom:0.55rem">
          <strong>Faixa de coerência pedagógica (P10–P90):</strong> 80% dos participantes reais com a mesma quantidade de acertos obtiveram nota dentro de P10–P90. Quanto maior a amplitude <strong>P90 − P10</strong>, maior a influência da coerência entre itens fáceis, médios e difíceis na nota TRI oficial.
        </div>
        <div class="table-scroll">
          <table class="data-table">
            <caption class="sr-only">Comparação das medianas (P50), deriva entre 2023, 2024 e 2025 e amplitude de coerência P90 menos P10 por área</caption>
            <thead><tr><th scope="col">Área</th><th scope="col">Acertos</th><th scope="col">2023 (P50)</th><th scope="col">2024 (P50)</th><th scope="col">2025 (P50)</th><th scope="col">Deriva 23→25</th><th scope="col">Deriva 24→25</th><th scope="col">Amplitude (P90−P10)</th></tr></thead>
            <tbody>${compRows}</tbody>
          </table>
        </div>
      </section>`;
    }

    let roiMarginalHtml = "";
    const roi = res.roi_marginal_sisu;
    if (roi && Array.isArray(roi.ranking) && roi.ranking.length > 0) {
      const fmtSigned2 = (v) => `${v > 0 ? "+" : ""}${v.toFixed(2)}`;
      const roiBadgeClass = roi.fonte_dados === "curvas_reais" ? "badge-green" : "badge-amber";
      const roiBadgeLabel =
        roi.fonte_dados === "curvas_reais"
          ? "Curvas reais (2023–2025)"
          : roi.fonte_dados === "misto"
            ? "Curvas reais + fallback"
            : "Fallback: marcos agregados";
      const roiRows = roi.ranking
        .map((item) => {
          const alvoTxt =
            item.delta_acertos === 0
              ? `${item.acertos_atuais}/45 (teto)`
              : item.delta_acertos < roi.passo
                ? `${item.acertos_atuais} → ${item.acertos_alvo} (+${item.delta_acertos})`
                : `${item.acertos_atuais} → ${item.acertos_alvo}`;
          const porAcertoHtml =
            item.delta_acertos > 0
              ? `<div class="field-hint">${fmtSigned2(item.ganho_ponderado_por_acerto)} pts/acerto</div>`
              : `<div class="field-hint">teto 45/45</div>`;
          const pesoTxt =
            Math.abs(item.peso_area * 10 - Math.round(item.peso_area * 10)) < 1e-9
              ? item.peso_area.toFixed(1)
              : item.peso_area.toFixed(2);
          const refBase =
            item.fonte === "curvas_reais" && item.ano_usado !== null
              ? `${item.ano_usado}${item.suppressed_fallback ? " (ano alternativo)" : ""}`
              : "Marcos agregados";
          const tetoBadge = item.alerta_teto
            ? ` <span class="badge badge-amber">Alerta teto</span>`
            : "";
          return `<tr><td>${item.posicao}º</td><th scope="row">${esc(item.area_nome)}</th><td>${esc(alvoTxt)}</td><td>${fmtSigned2(item.ganho_p50_bruto)} pts</td><td>${pesoTxt}</td><td><strong>${fmtSigned2(item.ganho_ponderado)} pts</strong>${porAcertoHtml}</td><td>${esc(refBase)}${tetoBadge}</td></tr>`;
        })
        .join("");

      roiMarginalHtml = `
      <section aria-labelledby="tri-roi-marginal-heading" style="margin:0.85rem 0">
        <div style="display:flex;align-items:center;gap:0.5rem;flex-wrap:wrap;margin-bottom:0.4rem">
          <h3 id="tri-roi-marginal-heading" style="margin:0;font-size:0.95rem">ROI Marginal (+${roi.passo} acertos)</h3>
          <span class="badge ${roiBadgeClass}">${esc(roiBadgeLabel)}</span>
        </div>
        <div class="table-scroll">
          <table class="data-table">
            <caption class="sr-only">Ranking de ganho marginal empírico em pontos TRI ponderado pelos pesos do curso SISU</caption>
            <thead><tr><th scope="col">#</th><th scope="col">Área</th><th scope="col">Atual → Alvo</th><th scope="col">Ganho bruto (P50)</th><th scope="col">Peso SISU</th><th scope="col">Impacto na média</th><th scope="col">Ref. / Alerta</th></tr></thead>
            <tbody>${roiRows}</tbody>
          </table>
        </div>
        ${renderAlerts(roi.alertas, "alert-amber")}
      </section>`;
    }

    const cronUsesRoi =
      res.modo_priorizacao === "roi_marginal" &&
      Boolean(roi && roi.ranking.some((item) => item.ganho_ponderado > 0));
    const cronHeading = cronUsesRoi
      ? `Cronograma semanal (ROI marginal +${roi ? roi.passo : 5} acertos × pesos)`
      : "Cronograma semanal ponderado (pesos do edital)";

    const cronRows = res.cronograma_semanal
      .map(
        (b) =>
          `<tr><th scope="row">${esc(b.dia_sugerido)}</th><td>${esc(b.disciplina)}</td><td><strong>${b.horas_semana.toFixed(2)}h</strong></td></tr>`,
      )
      .join("");

    out.innerHTML = `
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Média mínima</div><div class="kpi-val">${res.media_ponderada_min.toFixed(2)}</div></div>
        <div class="kpi-box"><div class="kpi-label">Média mediana</div><div class="kpi-val">${res.media_ponderada_mediana.toFixed(2)}</div></div>
        <div class="kpi-box"><div class="kpi-label">Média máxima</div><div class="kpi-val">${res.media_ponderada_max.toFixed(2)}</div></div>
        <div class="kpi-box"><div class="kpi-label">Revisão SM-2/sem</div><div class="kpi-val">${res.horas_revisao_sm2.toFixed(2)}h</div></div>
      </div>
      <div style="margin-bottom:0.75rem;display:flex;align-items:center;gap:0.5rem;flex-wrap:wrap">
        <button type="button" id="btn-download-tri-ics" class="btn btn-sm">Baixar cronograma (.ics)</button>
        <span class="badge ${hasCurvas ? "badge-green" : "badge-blue"}">${hasCurvas ? "Curvas reais 2023–2025 (P10–P90)" : "Fallback: marcos agregados"}</span>
        ${mediaTopHint && mediaSimples5 !== null ? `<span class="badge badge-blue">Média simples (${mediaSimples5.toFixed(2)}): ${esc(mediaTopHint)} (${esc(mediaRefLabel)})</span>` : ""}
        <span id="tri-ics-status" class="badge badge-green" role="status" aria-live="polite" hidden></span>
      </div>
      <p style="margin:0 0 0.6rem;font-size:0.82rem;color:var(--ink-muted)">${hasCurvas ? "P10/P50/P90 referem-se à edição mais recente disponível (ano indicado entre parênteses quando anterior a 2025). " : ""}Agenda recorrente gerada a partir de 01/03/2027 (editável no seu calendário).</p>
      <div class="table-scroll" style="margin-bottom:0.75rem">
        <table class="data-table">
          <caption class="sr-only">Faixa histórica TRI estimada por área para os acertos informados</caption>
          ${areaTableHead}
          <tbody>${areaRows}</tbody>
        </table>
      </div>
      ${roiMarginalHtml}
      ${multiEnemHtml}
      <h3 style="margin:0.8rem 0 0.4rem;font-size:0.95rem">${esc(cronHeading)}</h3>
      <div class="table-scroll" style="margin-bottom:0.75rem">
        <table class="data-table">
          <caption class="sr-only">Distribuição semanal sugerida de horas de estudo e revisão espaçada SM-2</caption>
          <thead><tr><th scope="col">Dia</th><th scope="col">Bloco</th><th scope="col">Horas/semana</th></tr></thead>
          <tbody>${cronRows}</tbody>
        </table>
      </div>
      ${renderAlerts(res.alertas, "alert-amber")}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;

    out.querySelector("#btn-download-tri-ics")?.addEventListener("click", () => {
      const blob = new Blob([res.ics_conteudo], { type: "text/calendar;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "cronograma-enem-estudante-br.ics";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      const status = out.querySelector("#tri-ics-status");
      if (status) {
        status.textContent = "Cronograma .ics baixado ✓";
        status.hidden = false;
      }
    });
  } catch (err) {
    if (isStale()) return;
    out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
  }
}

/**
 * Sincroniza visibilidade do seletor de língua (LC) e opções de cadernos (`CO_PROVA`).
 * @param {any} app
 */
export async function syncAutopsiaCadernos(app) {
  const anoEl = /** @type {HTMLSelectElement | null} */ (document.getElementById("autopsia-ano"));
  const areaEl = /** @type {HTMLSelectElement | null} */ (document.getElementById("autopsia-area"));
  const linguaWrap = document.getElementById("autopsia-lingua-wrap");
  const linguaEl = /** @type {HTMLSelectElement | null} */ (document.getElementById("autopsia-lingua"));
  const cadEl = /** @type {HTMLSelectElement | null} */ (document.getElementById("autopsia-caderno"));
  const runBtn = /** @type {HTMLButtonElement | null} */ (document.getElementById("btn-autopsia-run"));
  const statusEl = document.getElementById("autopsia-form-status");
  if (!anoEl || !areaEl || !cadEl) return;

  const ano = Number(anoEl.value || "2025");
  const area = String(areaEl.value || "MT").trim().toUpperCase();
  const isLc = area === "LC";
  if (linguaWrap) linguaWrap.hidden = !isLc;
  if (linguaEl) linguaEl.disabled = !isLc;

  const targetKey = `${ano}|${area}`;
  if (cadEl.dataset.syncedKey === targetKey && cadEl.options.length > 0 && cadEl.value !== "") {
    app._autopsiaSyncSeq = (app._autopsiaSyncSeq || 0) + 1;
    if (runBtn) runBtn.disabled = false;
    return;
  }

  const syncSeq = (app._autopsiaSyncSeq = (app._autopsiaSyncSeq || 0) + 1);
  if (runBtn) runBtn.disabled = true;
  try {
    const autopsiaMod = await loadEngine("tri-autopsia");
    const cadernosData = await autopsiaMod.loadEnemCadernos(
      `${app.basePath}data/enem-cadernos-2023-2025.json.gz`,
    );
    if (app._autopsiaSyncSeq !== syncSeq) return;
    const lista = autopsiaMod.listarCadernosDisponiveis(ano, area, cadernosData);
    if (!Array.isArray(lista) || lista.length === 0) {
      delete cadEl.dataset.syncedKey;
      cadEl.innerHTML = `<option value="">Nenhum caderno encontrado</option>`;
      if (statusEl) statusEl.textContent = "Nenhum caderno disponível para esta combinação.";
      return;
    }
    const prevVal = cadEl.value;
    cadEl.innerHTML = lista
      .map(
        (c) =>
          `<option value="${esc(c.co_prova)}"${c.co_prova === prevVal ? " selected" : ""}>${esc(c.label)}</option>`,
      )
      .join("");
    cadEl.dataset.syncedKey = targetKey;
    if (statusEl) statusEl.textContent = "";
  } catch (err) {
    if (app._autopsiaSyncSeq !== syncSeq) return;
    delete cadEl.dataset.syncedKey;
    cadEl.innerHTML = `<option value="">Erro ao carregar cadernos</option>`;
    if (statusEl) {
      statusEl.textContent = err instanceof Error ? err.message : "Falha ao carregar cadernos.";
    }
  } finally {
    if (runBtn && app._autopsiaSyncSeq === syncSeq) {
      runBtn.disabled = false;
    }
  }
}

/**
 * Executa a autópsia da prova selecionada e exibe nota 3PL, top 5 erros e botão SM-2.
 * @param {any} app
 * @param {any} [curvasDetailOverride]
 */
export async function runTriAutopsia(app, curvasDetailOverride = undefined) {
  const out = document.getElementById("tri-autopsia-result");
  const anoEl = /** @type {HTMLSelectElement | null} */ (document.getElementById("autopsia-ano"));
  const areaEl = /** @type {HTMLSelectElement | null} */ (document.getElementById("autopsia-area"));
  const linguaEl = /** @type {HTMLSelectElement | null} */ (document.getElementById("autopsia-lingua"));
  const cadEl = /** @type {HTMLSelectElement | null} */ (document.getElementById("autopsia-caderno"));
  const respEl = /** @type {HTMLTextAreaElement | null} */ (document.getElementById("autopsia-respostas"));
  if (!out || !anoEl || !areaEl || !cadEl || !respEl) return;

  const tabSeq = app._tabSeq;
  const runSeq = (app._autopsiaSeq = (app._autopsiaSeq || 0) + 1);
  const isStale = () =>
    app._autopsiaSeq !== runSeq ||
    app._tabSeq !== tabSeq ||
    app.viewMode !== "tool" ||
    app.activeTab !== "tri-cronograma";

  try {
    const ano = Number(anoEl.value || "2025");
    const area = String(areaEl.value || "MT").trim().toUpperCase();
    const coProva = String(cadEl.value || "").trim();
    const tpLingua = area === "LC" ? String(linguaEl?.value ?? "0") : null;
    const rawResp = String(respEl.value || "");

    const [autopsiaMod, triMod] = await Promise.all([
      loadEngine("tri-autopsia"),
      loadEngine("tri-cronograma"),
    ]);
    const [itensData, cadernosData, curvasData] = await Promise.all([
      autopsiaMod.loadEnemItens(`${app.basePath}data/enem-itens-2023-2025.json.gz`),
      autopsiaMod.loadEnemCadernos(`${app.basePath}data/enem-cadernos-2023-2025.json.gz`),
      curvasDetailOverride !== undefined
        ? Promise.resolve(curvasDetailOverride)
        : triMod.loadEnemTriCurvas(`${app.basePath}data/enem-tri-curvas.json.gz`).catch(() => null),
    ]);
    if (isStale()) return;

    const res = autopsiaMod.executarAutopsiaProva(ano, area, coProva, rawResp, {
      tp_lingua: tpLingua,
      data: itensData,
      cadernos_data: cadernosData,
      curvas_data: curvasData,
    });
    app.lastAutopsiaResult = res;

    const fmt1 = (v) => (typeof v === "number" && Number.isFinite(v) ? v.toFixed(1).replace(".", ",") : "—");
    const fmt2 = (v) => (typeof v === "number" && Number.isFinite(v) ? v.toFixed(2).replace(".", ",") : "—");
    const vsFaixaLabel =
      res.posicao_vs_faixa === "abaixo_p10"
        ? "Abaixo de P10"
        : res.posicao_vs_faixa === "acima_p90"
          ? "Acima de P90"
          : res.posicao_vs_faixa === "dentro_p10_p90"
            ? "Dentro de P10–P90"
            : "Sem referência";
    const faixaTxt =
      res.curva_p10 !== null && res.curva_p90 !== null
        ? `${fmt1(res.curva_p10)}–${fmt1(res.curva_p90)}${res.curva_ano_ref !== null && res.curva_ano_ref !== res.ano ? ` (${res.curva_ano_ref})` : ""}`
        : "—";

    const topRows = res.top5_erros
      .map((item) => {
        const habTxt = item.habilidade || "—";
        const deltaTxt = `${item.delta_se_acertar >= 0 ? "+" : ""}${fmt1(item.delta_se_acertar)} pts`;
        const respLabel = item.resposta === "." ? "Branco" : item.resposta === "*" ? "Dupla" : item.resposta;
        let distTxt = "—";
        if (item.faixa_distrator && item.distrator_principal !== null && item.distrator_principal_pct !== null) {
          const nSuffix =
            typeof item.n_faixa_distrator === "number" && Number.isFinite(item.n_faixa_distrator)
              ? ` · n=${item.n_faixa_distrator.toLocaleString("pt-BR")}`
              : "";
          distTxt = `${esc(item.distrator_principal)} (${fmt1(item.distrator_principal_pct)}%${esc(nSuffix)})`;
        }
        const badgePeg = item.pegadinha_classica
          ? ` <span class="badge badge-red">Pegadinha clássica</span>`
          : "";
        return `<tr><th scope="row">Q${item.posicao}</th><td>${esc(habTxt)}</td><td>${esc(respLabel)} / <strong>${esc(item.gabarito)}</strong></td><td><strong>${esc(deltaTxt)}</strong></td><td>${esc(fmt2(item.b))}</td><td>${distTxt}${badgePeg}</td></tr>`;
      })
      .join("");

    const emptyMsg =
      res.top5_erros.length === 0
        ? `<div class="alert-box alert-green">Nenhum erro encontrado neste caderno! Parabéns pelo gabarito.</div>`
        : `<div class="table-scroll" style="margin:0.6rem 0">
            <table class="data-table">
              <caption class="sr-only">Cinco erros com maior custo de coerência TRI e detecção de pegadinhas na faixa 600 a 700</caption>
              <thead><tr><th scope="col">Questão</th><th scope="col">Habilidade</th><th scope="col">Sua / Gab.</th><th scope="col">Custo TRI</th><th scope="col">Dificuldade (b)</th><th scope="col">Distrator (600–700)</th></tr></thead>
              <tbody>${topRows}</tbody>
            </table>
          </div>`;

    const sendBtnHtml =
      res.cards_sm2.length > 0
        ? `<div style="display:flex;gap:0.5rem;align-items:center;flex-wrap:wrap;margin:0.65rem 0">
            <button type="button" id="btn-autopsia-enviar-sm2" class="btn btn-sm btn-primary">Enviar erros para o Caderno de Erros (SM-2) (${res.cards_sm2.length})</button>
            <span id="autopsia-sm2-status" class="badge badge-green" role="status" aria-live="polite" hidden></span>
          </div>`
        : "";

    out.innerHTML = `
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">TRI EAP 3PL (não oficial INEP)</div><div class="kpi-val">${esc(fmt1(res.nota_estimada))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Acertos válidos</div><div class="kpi-val">${res.acertos}/${res.itens_validos}${res.itens_anulados > 0 ? ` (${res.itens_anulados} anul.)` : ""}</div></div>
        <div class="kpi-box"><div class="kpi-label">Faixa P10–P90</div><div class="kpi-val">${esc(faixaTxt)}</div></div>
        <div class="kpi-box"><div class="kpi-label">Pegadinhas clássicas</div><div class="kpi-val">${res.total_pegadinhas}</div></div>
      </div>
      <div class="badges-row" style="margin-bottom:0.55rem">
        <span class="badge badge-blue">${esc(res.area)} ${res.ano} · ${esc(res.co_prova)} (${esc(res.cor)})</span>
        <span class="badge ${res.posicao_vs_faixa === "abaixo_p10" ? "badge-amber" : "badge-green"}">${esc(vsFaixaLabel)}</span>
        ${res.b_medio_acertos !== null ? `<span class="badge badge-blue">b médio acertos: ${esc(fmt2(res.b_medio_acertos))}</span>` : ""}
        ${res.b_medio_erros !== null ? `<span class="badge badge-blue">b médio erros: ${esc(fmt2(res.b_medio_erros))}</span>` : ""}
      </div>
      ${emptyMsg}
      ${sendBtnHtml}
      <p class="disclaimer" style="margin-top:0.35rem">Estimativa EAP 3PL não oficial do INEP — não substitui a nota oficial divulgada pelo INEP. ${esc(res.nota_zero_copyright)}</p>
    `;

    const sendBtn = /** @type {HTMLButtonElement | null} */ (
      out.querySelector("#btn-autopsia-enviar-sm2")
    );
    sendBtn?.addEventListener("click", async () => {
      const status = out.querySelector("#autopsia-sm2-status");
      sendBtn.disabled = true;
      try {
        const store = await ensureEstudoStore(app);
        const existingCards = await store.listCards("autopsia-enem");
        const existingKeys = new Set(existingCards.map((c) => c.card_key));
        const today = new Date().toISOString().slice(0, 10);
        const tomorrow = new Date(Date.now() + 86400000).toISOString().slice(0, 10);
        let added = 0;
        let skipped = 0;
        for (const card of res.cards_sm2) {
          const cardKey = `autopsia-enem::${card.id}`;
          if (existingKeys.has(cardKey)) {
            skipped += 1;
            continue;
          }
          const topicParts = [`Q${card.posicao}`];
          if (card.habilidade) topicParts.push(card.habilidade);
          if (card.pegadinha) topicParts.push("Pegadinha");
          topicParts.push(`Gab ${card.gabarito}`);
          await store.putCard({
            card_key: cardKey,
            pack_id: "autopsia-enem",
            question_id: card.id,
            area: card.area,
            discipline: `${card.area} ${card.year} (${card.co_prova})`,
            topic: topicParts.join(" · "),
            repeticoes: 0,
            intervalo_dias: 1,
            fator_facilidade: 2.5,
            proxima_revisao_data: tomorrow,
            caderno_erros: true,
            ultima_qualidade: 1,
            total_revisoes: 1,
            ultima_revisao_data: today,
          });
          existingKeys.add(cardKey);
          added += 1;
        }
        if (status) {
          if (added > 0 && skipped > 0) {
            status.textContent = `${added} novo(s) erro(s) enviados · ${skipped} já estavam no Caderno ✓`;
          } else if (added === 0) {
            status.textContent = `Todos os ${skipped} erro(s) já estavam no Caderno de Erros.`;
          } else {
            status.textContent = `${added} erro(s) enviados ao Caderno de Erros (SM-2) ✓`;
          }
          status.className = "badge badge-green";
          status.hidden = false;
        }
      } catch (err) {
        if (status) {
          status.textContent = err instanceof Error ? err.message : "Erro ao salvar no Caderno de Erros.";
          status.className = "badge badge-red";
          status.hidden = false;
        }
      } finally {
        sendBtn.disabled = false;
      }
    });
  } catch (err) {
    if (isStale()) return;
    out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
  }
}

/**
 * Inicializa eventos e cadernos da seção de autópsia em `/tri-cronograma/`.
 * @param {any} app
 */
export async function initTriAutopsia(app) {
  const form = document.getElementById("form-tri-autopsia");
  if (!form) return;
  if (!app._autopsiaEventsBound) {
    app._autopsiaEventsBound = true;
    document.getElementById("autopsia-ano")?.addEventListener("change", () => {
      void syncAutopsiaCadernos(app);
    });
    document.getElementById("autopsia-area")?.addEventListener("change", () => {
      void syncAutopsiaCadernos(app);
    });
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      void runTriAutopsia(app);
    });
  }
  await syncAutopsiaCadernos(app);
}

/**
 * Formata número com vírgula decimal ou traço em caso de ausência/supressão.
 * @param {unknown} v
 * @param {number} digits
 * @returns {string}
 */
function fmtGpsNum(v, digits) {
  return typeof v === "number" && Number.isFinite(v)
    ? v.toFixed(digits).replace(".", ",")
    : "—";
}

/**
 * Renderiza o diagnóstico GPS de Habilidades (H1–H30) em `/tri-cronograma/`.
 * @param {any} app
 */
export async function runTriGps(app) {
  const out = document.getElementById("tri-gps-result");
  const areaEl = /** @type {HTMLSelectElement | null} */ (document.getElementById("gps-area"));
  const atualEl = /** @type {HTMLInputElement | null} */ (document.getElementById("gps-nota-atual"));
  const alvoEl = /** @type {HTMLInputElement | null} */ (document.getElementById("gps-nota-alvo"));
  const limEl = /** @type {HTMLSelectElement | null} */ (document.getElementById("gps-limite"));
  const statusEl = document.getElementById("gps-form-status");
  if (!out || !areaEl || !atualEl || !alvoEl || !limEl) return;

  const tabSeq = app._tabSeq;
  const runSeq = (app._gpsSeq = (app._gpsSeq || 0) + 1);
  const isStale = () =>
    app._gpsSeq !== runSeq ||
    app._tabSeq !== tabSeq ||
    app.viewMode !== "tool" ||
    app.activeTab !== "tri-cronograma";

  if (statusEl) statusEl.textContent = "Carregando habilidades…";
  try {
    const area = String(areaEl.value || "MT").trim().toUpperCase();
    const rawAtual = atualEl.value.trim();
    const rawAlvo = alvoEl.value.trim();
    const notaAtual = rawAtual === "" ? Number.NaN : Number(rawAtual);
    const notaAlvo = rawAlvo === "" ? Number.NaN : Number(rawAlvo);
    const limite = Number(limEl.value || "10");

    const gpsMod = await loadEngine("tri-habilidades");
    const data = await gpsMod.loadEnemHabilidades(`${app.basePath}data/enem-habilidades.json.gz`);
    if (isStale()) return;

    const res = gpsMod.diagnosticarHabilidadesEnem(area, notaAtual, notaAlvo, {
      limite,
      data,
    });
    app.lastGpsResult = res;

    const rows = res.habilidades
      .map((item) => {
        const freqAnos = Object.keys(item.frequencia_por_ano)
          .sort()
          .map((yr) => `${yr}: ${item.frequencia_por_ano[yr]}`)
          .join(" · ");
        const freqTxt = freqAnos
          ? `${item.frequencia_total} itens (${freqAnos})`
          : `${item.frequencia_total} itens`;
        const deltaSign = item.delta_pp >= 0 ? "+" : "";
        return `<tr><th scope="row">${esc(item.habilidade)}</th><td>${esc(freqTxt)}</td><td>${esc(fmtGpsNum(item.b_medio, 2))}</td><td>${esc(fmtGpsNum(item.taxa_atual, 1))}%</td><td>${esc(fmtGpsNum(item.taxa_alvo, 1))}%</td><td><strong>${esc(`${deltaSign}${fmtGpsNum(item.delta_pp, 2)}`)} pp</strong></td></tr>`;
      })
      .join("");

    const avisoFaixaHtml = res.aviso_faixa
      ? `<div class="alert-box alert-amber" role="note" style="margin-bottom:0.55rem">${esc(res.aviso_faixa)}</div>`
      : "";
    const supBadge =
      res.habilidades_suprimidas > 0
        ? `<span class="badge badge-amber">${res.habilidades_suprimidas} habilidade(s) sem dado na faixa</span>`
        : "";

    const bodyHtml =
      res.habilidades.length === 0
        ? `<div class="alert-box alert-amber">Nenhuma habilidade disponível para comparar ${esc(res.faixa_atual)} → ${esc(res.faixa_alvo)} nesta área.</div>`
        : `<div class="table-scroll" style="margin:0.55rem 0">
            <table class="data-table">
              <caption class="sr-only">Habilidades de ${esc(res.area)} com maior salto condicional de acerto entre ${esc(res.faixa_atual)} e ${esc(res.faixa_alvo)}</caption>
              <thead><tr><th scope="col">Habilidade</th><th scope="col">Freq. 2023–2025</th><th scope="col">b médio</th><th scope="col">Taxa (${esc(res.faixa_atual)})</th><th scope="col">Taxa (${esc(res.faixa_alvo)})</th><th scope="col">Salto (pp)</th></tr></thead>
              <tbody>${rows}</tbody>
            </table>
          </div>`;

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.45rem">
        <span class="badge badge-blue">${esc(res.area)} · Faixa ${esc(res.faixa_atual)} → ${esc(res.faixa_alvo)}</span>
        <span class="badge badge-green">Top ${res.habilidades.length} de ${res.total_avaliadas} avaliadas</span>
        ${supBadge}
      </div>
      ${avisoFaixaHtml}
      ${bodyHtml}
      <p class="disclaimer" style="margin-top:0.35rem">Ordenado pelo maior degrau (pontos percentuais de acerto entre faixas) nos microdados oficiais INEP (${esc(res.anos.join(", "))}).</p>
    `;
    if (statusEl) statusEl.textContent = "";
  } catch (err) {
    if (isStale()) return;
    if (statusEl) statusEl.textContent = "";
    out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
  }
}

/**
 * Renderiza a curva de fadiga por terço e o comparativo Inglês vs. Espanhol (LC).
 * @param {any} app
 */
export async function renderTriEstrategia(app) {
  const out = document.getElementById("tri-estrategia-result");
  const anoEl = /** @type {HTMLSelectElement | null} */ (document.getElementById("gps-estrategia-ano"));
  if (!out) return;

  const tabSeq = app._tabSeq;
  const runSeq = (app._estrategiaSeq = (app._estrategiaSeq || 0) + 1);
  const isStale = () =>
    app._estrategiaSeq !== runSeq ||
    app._tabSeq !== tabSeq ||
    app.viewMode !== "tool" ||
    app.activeTab !== "tri-cronograma";

  try {
    const gpsMod = await loadEngine("tri-habilidades");
    const data = await gpsMod.loadEnemHabilidades(`${app.basePath}data/enem-habilidades.json.gz`);
    if (isStale()) return;

    const estrategia = gpsMod.obterEstrategiaProva(data);
    const anosDisp = Object.keys(estrategia.fadiga_por_ano).sort();
    const selectedAno =
      anoEl && anosDisp.includes(anoEl.value)
        ? anoEl.value
        : anosDisp[anosDisp.length - 1] || "2025";
    const areasFadiga = estrategia.fadiga_por_ano[selectedAno] || {};

    const fadigaRows = Object.keys(areasFadiga)
      .map((areaCode) => {
        const blocks = areasFadiga[areaCode] || [];
        /** @type {Record<string, any>} */
        const byBloco = Object.create(null);
        for (const blk of blocks) byBloco[blk.bloco] = blk;
        const fmtCell = (blocoName) => {
          const blk = byBloco[blocoName];
          if (!blk || blk.suppressed) return "Suprimido";
          return `${fmtGpsNum(blk.pct_branco, 2)}% (dupla ${fmtGpsNum(blk.pct_dupla, 2)}%)`;
        };
        const b1 = byBloco["1-15"];
        const b3 = byBloco["31-45"];
        let deltaTxt = "—";
        if (
          b1 &&
          b3 &&
          !b1.suppressed &&
          !b3.suppressed &&
          typeof b1.pct_branco === "number" &&
          typeof b3.pct_branco === "number"
        ) {
          const diff = b3.pct_branco - b1.pct_branco;
          deltaTxt = `${diff >= 0 ? "+" : ""}${fmtGpsNum(diff, 2)} pp`;
        }
        return `<tr><th scope="row">${esc(areaCode)}</th><td>${esc(fmtCell("1-15"))}</td><td>${esc(fmtCell("16-30"))}</td><td>${esc(fmtCell("31-45"))}</td><td><strong>${esc(deltaTxt)}</strong></td></tr>`;
      })
      .join("");

    const linguaRows = Object.keys(estrategia.comparativo_lingua_lc)
      .sort()
      .flatMap((yr) => {
        const langs = estrategia.comparativo_lingua_lc[yr] || {};
        return Object.keys(langs).map((langName) => {
          const entry = langs[langName];
          if (!entry || entry.suppressed) {
            return `<tr><th scope="row">${esc(yr)}</th><td>${esc(langName)}</td><td>Suprimido</td><td>—</td><td>—</td><td>—</td><td>—</td><td>—</td></tr>`;
          }
          const nTxt =
            typeof entry.n === "number" ? entry.n.toLocaleString("pt-BR") : "—";
          return `<tr><th scope="row">${esc(yr)}</th><td>${esc(langName)}</td><td>${esc(nTxt)}</td><td>${esc(fmtGpsNum(entry.media_nota_lc, 1))}</td><td>${esc(fmtGpsNum(entry.p50_nota_lc, 1))}</td><td>${esc(fmtGpsNum(entry.p90_nota_lc, 1))}</td><td>${esc(fmtGpsNum(entry.media_acertos, 2))}</td><td>${esc(fmtGpsNum(entry.param_b_medio_lingua, 2))}</td></tr>`;
        });
      })
      .join("");

    out.innerHTML = `
      <p style="margin:0 0 0.4rem;font-size:0.84rem;color:var(--ink-muted)">Percentual de respostas em branco (<code>.</code>) e dupla marcação (<code>*</code>) por terço do caderno na edição ${esc(selectedAno)}.</p>
      <div class="table-scroll" style="margin-bottom:0.85rem">
        <table class="data-table">
          <caption class="sr-only">Curva de fadiga por terço da prova na edição ${esc(selectedAno)}: percentual de respostas em branco e dupla marcação</caption>
          <thead><tr><th scope="col">Área</th><th scope="col">Itens 1–15</th><th scope="col">Itens 16–30</th><th scope="col">Itens 31–45</th><th scope="col">Δ 31–45 vs. 1–15</th></tr></thead>
          <tbody>${fadigaRows}</tbody>
        </table>
      </div>
      <h4 style="margin:0.4rem 0 0.35rem;font-size:0.93rem">Comparativo Inglês vs. Espanhol (LC, 2023–2025)</h4>
      <div class="alert-box alert-amber" role="note" style="margin-bottom:0.55rem"><strong>Nota metodológica:</strong> ${esc(estrategia.nota_metodologica)}</div>
      <div class="table-scroll">
        <table class="data-table">
          <caption class="sr-only">Comparativo descritivo entre Inglês e Espanhol em Linguagens (LC) nas edições 2023 a 2025</caption>
          <thead><tr><th scope="col">Edição</th><th scope="col">Língua</th><th scope="col">Participantes (n)</th><th scope="col">Média LC</th><th scope="col">P50</th><th scope="col">P90</th><th scope="col">Média acertos</th><th scope="col">b médio (língua)</th></tr></thead>
          <tbody>${linguaRows}</tbody>
        </table>
      </div>
    `;
  } catch (err) {
    if (isStale()) return;
    out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
  }
}

/**
 * Inicializa eventos e carregamento sob demanda da seção GPS de Habilidades.
 * @param {any} app
 */
export async function initTriGps(app) {
  const details = /** @type {HTMLDetailsElement | null} */ (
    document.getElementById("tri-gps-details")
  );
  const form = document.getElementById("form-tri-gps");
  if (!form) return;

  if (!app._gpsEventsBound) {
    app._gpsEventsBound = true;
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      void runTriGps(app);
    });
    document.getElementById("gps-estrategia-ano")?.addEventListener("change", () => {
      void renderTriEstrategia(app);
    });
    details?.addEventListener("toggle", () => {
      if (details.open) {
        void renderTriEstrategia(app);
      }
    });
  }

  if (details?.open) {
    await renderTriEstrategia(app);
  }
}
