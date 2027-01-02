/**
 * Controladores de interface para Ensino Superior (SISU, Cotas, FIES/ProUni e PNAES/Bolsas).
 */

import { divHalfUpBigInt, fromScaled } from "../../vendor/ecobr/decimal-math.js";
import { assertSimpleProuniFilename, loadVerifiedCatalogArtifact } from "../catalog-verified.js";
import { checkTextFieldPII, divRoundHalfUp, formatBRL, parseBigScaled } from "../money.js";
import { loadEngine, loadProuniManifest } from "./loaders.js";
import {
  ACUMULO_LABELS,
  BOLSAS_LABELS,
  CHECKLIST_KEY,
  PAE_LABELS,
  SITUACAO_LABELS,
  esc,
  renderAlerts,
  renderCitations,
  saveJsonStorage,
} from "./meta.js";

export function renderEnemEditions(app) {
  const container = document.getElementById("enem-editions-list");
  const addBtn = document.getElementById("btn-add-enem");
  if (!container) return;

  const usedYears = new Set(app.enemEditions.map((e) => Number(e.ano)));
  const availableYears = [2026, 2025, 2024].filter((y) => !usedYears.has(y));
  if (addBtn) addBtn.disabled = app.enemEditions.length >= 3 || availableYears.length === 0;

  container.innerHTML = app.enemEditions
    .map((ed, idx) => {
      const yearOpts = [2026, 2025, 2024]
        .filter((y) => y === Number(ed.ano) || !usedYears.has(y))
        .map((y) => `<option value="${y}"${y === Number(ed.ano) ? " selected" : ""}>ENEM ${y}</option>`)
        .join("");
      const removeBtn =
        app.enemEditions.length > 1
          ? `<button type="button" class="btn btn-danger-ghost btn-sm" data-remove-enem="${idx}">Remover</button>`
          : "";
      return `
        <div class="edition-card" data-enem-index="${idx}">
          <div class="edition-head">
            <div class="field" style="min-width:140px">
              <label for="enem-ano-${idx}">Edição ENEM</label>
              <select id="enem-ano-${idx}" data-enem-field="ano" data-idx="${idx}">${yearOpts}</select>
            </div>
            <label class="check-row" style="margin-top:1.1rem">
              <input type="checkbox" data-enem-field="treineiro" data-idx="${idx}"${ed.treineiro ? " checked" : ""} />
              <span>Treineiro (descartado)</span>
            </label>
            ${removeBtn}
          </div>
          <div class="form-grid-3">
            <div class="field">
              <label for="enem-lc-${idx}">Linguagens (LC)</label>
              <input id="enem-lc-${idx}" class="num-input" type="number" min="0" max="1000" step="0.01" data-enem-field="linguagens" data-idx="${idx}" value="${esc(ed.linguagens)}" required />
            </div>
            <div class="field">
              <label for="enem-ch-${idx}">Humanas (CH)</label>
              <input id="enem-ch-${idx}" class="num-input" type="number" min="0" max="1000" step="0.01" data-enem-field="humanas" data-idx="${idx}" value="${esc(ed.humanas)}" required />
            </div>
            <div class="field">
              <label for="enem-cn-${idx}">Natureza (CN)</label>
              <input id="enem-cn-${idx}" class="num-input" type="number" min="0" max="1000" step="0.01" data-enem-field="natureza" data-idx="${idx}" value="${esc(ed.natureza)}" required />
            </div>
            <div class="field">
              <label for="enem-mt-${idx}">Matemática (MT)</label>
              <input id="enem-mt-${idx}" class="num-input" type="number" min="0" max="1000" step="0.01" data-enem-field="matematica" data-idx="${idx}" value="${esc(ed.matematica)}" required />
            </div>
            <div class="field">
              <label for="enem-red-${idx}">Redação</label>
              <input id="enem-red-${idx}" class="num-input" type="number" min="0" max="1000" step="0.01" data-enem-field="redacao" data-idx="${idx}" value="${esc(ed.redacao)}" required />
            </div>
          </div>
        </div>
      `;
    })
    .join("");

  container.querySelectorAll("[data-remove-enem]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const i = Number(btn.getAttribute("data-remove-enem"));
      if (app.enemEditions.length > 1) {
        app.enemEditions.splice(i, 1);
        renderEnemEditions(app);
        app.saveState();
        if (app.catalogData) void runSisu(app);
      }
    });
  });

  container.querySelectorAll("[data-enem-field]").forEach((el) => {
    const handler = () => {
      const i = Number(el.getAttribute("data-idx"));
      const field = el.getAttribute("data-enem-field");
      if (!app.enemEditions[i] || !field) return;
      if (field === "treineiro") {
        app.enemEditions[i].treineiro = el.checked;
      } else if (field === "ano") {
        app.enemEditions[i].ano = Number(el.value);
        renderEnemEditions(app);
      } else {
        app.enemEditions[i][field] = el.value;
      }
      app.saveState();
      if (app.catalogData) void runSisu(app);
    };
    el.addEventListener("input", handler);
    el.addEventListener("change", handler);
  });
}

export async function ensureSisuCatalog(app) {
  if (app.catalogData) return app.catalogData;
  if (app._catalogPromise) return app._catalogPromise;

  const badge = document.getElementById("catalog-status-badge");
  if (badge) {
    badge.textContent = "Carregando catálogo SISU…";
    badge.className = "sr-only";
  }
  const promise = (async () => {
    const { loadSisuCatalog } = await loadEngine("sisu");
    const data = await loadSisuCatalog(`${app.basePath}data/sisu-catalog.json.gz`);
    app.catalogData = data;
    app.catalogError = null;
    if (badge) {
      badge.textContent = `Catálogo SISU: ${data.ofertas.length.toLocaleString("pt-BR")} ofertas · Offline pronto`;
      badge.className = "sr-only";
    }
    return data;
  })().catch((err) => {
    if (app._catalogPromise === promise) app._catalogPromise = null;
    app.catalogError = err instanceof Error ? err.message : String(err);
    if (badge) {
      badge.textContent = "Falha no catálogo SISU";
      badge.className = "sr-only";
    }
    throw err;
  });

  app._catalogPromise = promise;
  return promise;
}

export function readCotasInput() {
  return {
    escola_publica_integral: document.getElementById("cotas-escola-publica")?.checked ?? true,
    escola_comunitaria_campo_conveniada: document.getElementById("cotas-campo")?.checked ?? false,
    certificacao_encceja_enem: document.getElementById("cotas-encceja")?.checked ?? false,
    idade: document.getElementById("cotas-idade")?.value || null,
    cursou_escola_privada: document.getElementById("cotas-privada")?.checked ?? false,
    renda_familiar_bruta_mensal: document.getElementById("cotas-renda")?.value || "0",
    pessoas_familia: document.getElementById("cotas-pessoas")?.value || "1",
    autodeclarado_ppi: document.getElementById("cotas-ppi")?.value || "nenhum",
    quilombola: document.getElementById("cotas-quilombola")?.checked ?? false,
    pcd: document.getElementById("cotas-pcd")?.checked ?? false,
    mora_em_republica_ou_pensao: document.getElementById("cotas-republica")?.checked ?? false,
    possui_cadunico_atualizado: document.getElementById("cotas-cadunico")?.checked ?? false,
  };
}

export function renderSisuStrategyBox(app, avaliarEstrategiaDuasOpcoes) {
  const opt1 = app.sisuPinned?.opt1 || null;
  const opt2 = app.sisuPinned?.opt2 || null;
  if (!opt1 && !opt2) {
    return `
      <div id="sisu-strategy-box" class="alert-box alert-blue">
        <strong>Estratégia 1ª × 2ª Opção + Lista de Espera:</strong> use os botões
        <em>Fixar 1ª Opção</em> e <em>Fixar 2ª Opção</em> nos cartões abaixo para simular a regra do MEC.
      </div>
    `;
  }

  const analysis = avaliarEstrategiaDuasOpcoes(opt1, opt2);
  const renderSlot = (slotNum, data) => {
    if (!data) {
      return `
        <div class="sisu-slot-card">
          <div class="sisu-slot-kicker">${slotNum}ª Opção SISU</div>
          <div class="sisu-slot-title">Nenhuma oferta fixada</div>
          <div class="sisu-slot-meta">Clique em "Fixar ${slotNum}ª Opção" em qualquer curso abaixo.</div>
        </div>
      `;
    }
    const mStr =
      data.melhor_margem_corte !== null && data.melhor_margem_corte !== undefined
        ? `${data.melhor_margem_corte >= 0 ? "+" : ""}${Number(data.melhor_margem_corte).toFixed(2)} pts vs. corte`
        : "Sem corte comparável";
    const corteStr =
      data.ultimo_corte_nota !== null && data.ultimo_corte_nota !== undefined
        ? `Corte ${data.ultimo_corte_ano}: ${Number(data.ultimo_corte_nota).toFixed(2)}`
        : "";
    return `
      <div class="sisu-slot-card">
        <div class="sisu-slot-kicker">${slotNum}ª Opção SISU</div>
        <div class="sisu-slot-title">${esc(data.ies_sigla)} (${esc(data.uf)}) · ${esc(data.curso)}</div>
        <div class="sisu-slot-meta">
          ${esc(data.campus)} · ${esc(data.turno)}<br />
          ENEM ${data.melhor_edicao_ano}: <strong>${Number(data.nota_ponderada_sem_bonus).toFixed(2)}</strong> · ${esc(mStr)}${corteStr ? ` · ${esc(corteStr)}` : ""}
        </div>
      </div>
    `;
  };

  const alertCls =
    analysis.risco_lista_espera || analysis.alerta_ordem || analysis.perfil_estrategia === "duplicada"
      ? "alert-amber"
      : "alert-green";
  const recsHtml = analysis.recomendacoes.map((r) => `<li>${esc(r)}</li>`).join("");

  return `
    <div id="sisu-strategy-box" class="sisu-strategy-box">
      <div class="sisu-strategy-head">
        <h3>Comparador 1ª × 2ª Opção &amp; Lista de Espera</h3>
        <div style="display:flex;gap:0.45rem;flex-wrap:wrap" class="no-print">
          <button type="button" id="btn-swap-sisu-opts" class="btn btn-sm">Inverter 1ª ↔ 2ª</button>
          <button type="button" id="btn-clear-sisu-opts" class="btn btn-sm">Limpar</button>
        </div>
      </div>
      <div class="sisu-strategy-grid">
        ${renderSlot(1, opt1)}
        ${renderSlot(2, opt2)}
      </div>
      <div class="alert-box ${alertCls}" style="margin-top:0.65rem;margin-bottom:0">
        <strong>${esc(analysis.resumo)}</strong>
        ${recsHtml ? `<ul style="margin:0.35rem 0 0;padding-left:1.15rem">${recsHtml}</ul>` : ""}
      </div>
    </div>
  `;
}

function calcMediaSimples5(values) {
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
}

function renderSisuPercentisSection(edicoes, ufRaw, percentisMod, percentisData) {
  if (!percentisMod || !percentisData || !Array.isArray(edicoes)) return "";
  const ufCode = String(ufRaw || "").trim().toUpperCase();
  const hasUf = Boolean(ufCode && ufCode !== "BR");
  const fmtTop = (val) => `${val.toFixed(1).replace(".", ",")}%`;
  const formatPosicao = (pctRes, escopoLabel) => {
    if (!pctRes || pctRes.suppressed || pctRes.top_pct === null) return "—";
    if (pctRes.posicao_faixa === "abaixo_p1") return `< P1 ${escopoLabel}`;
    if (pctRes.posicao_faixa === "acima_p99_5") return `Top ≤ 0,5% ${escopoLabel}`;
    return `Top ${fmtTop(pctRes.top_pct)} ${escopoLabel}`;
  };

  const validEditions = edicoes.filter((ed) => {
    if (!ed || ed.treineiro) return false;
    return ["linguagens", "humanas", "natureza", "matematica", "redacao"].every((k) => {
      const n = ed[k];
      return typeof n === "number" && Number.isFinite(n) && n >= 0 && n <= 1000;
    });
  });
  if (validEditions.length === 0) return "";

  const provas = [
    ["LC", "Linguagens (LC)", "linguagens"],
    ["CH", "Humanas (CH)", "humanas"],
    ["CN", "Natureza (CN)", "natureza"],
    ["MT", "Matemática (MT)", "matematica"],
    ["RED", "Redação", "redacao"],
  ];

  const blocks = validEditions
    .map((ed) => {
      try {
        const anoEd = Number(ed.ano);
        const refAno = [2023, 2024, 2025].includes(anoEd) ? anoEd : 2025;
        const refNote = refAno !== anoEd ? ` (ref. ${refAno})` : "";
        const mediaSimples = calcMediaSimples5([
          ed.linguagens,
          ed.humanas,
          ed.natureza,
          ed.matematica,
          ed.redacao,
        ]);
        if (mediaSimples === null) return "";

        const rowsData = [
          ...provas.map(([code, label, key]) => [code, label, ed[key]]),
          ["MEDIA_5", "Média simples (5 notas)", mediaSimples],
        ];

        const rowsHtml = rowsData
          .map(([code, label, nota]) => {
            const br = percentisMod.consultarPercentilEnem(
              nota,
              code,
              refAno,
              "BR",
              percentisData,
            );
            const brTxt = formatPosicao(br, "Brasil");
            let ufTd = "";
            if (hasUf) {
              const ufRes = percentisMod.consultarPercentilEnem(
                nota,
                code,
                refAno,
                ufCode,
                percentisData,
              );
              const ufTxt = formatPosicao(ufRes, ufCode);
              ufTd = `<td class="num">${esc(ufTxt)}</td>`;
            }
            const isMedia = code === "MEDIA_5";
            const labelHtml = isMedia ? `<strong>${esc(label)}</strong>` : esc(label);
            const notaHtml = isMedia ? `<strong>${nota.toFixed(2)}</strong>` : nota.toFixed(2);
            return `<tr><th scope="row">${labelHtml}</th><td class="num">${notaHtml}</td><td class="num">${esc(brTxt)}</td>${ufTd}</tr>`;
          })
          .join("");

        const comp = percentisMod.compararForcaRelativaMultiEnem(
          mediaSimples,
          "MEDIA_5",
          hasUf ? ufCode : "BR",
          percentisData,
        );
        const escopoLabel = hasUf ? ufCode : "Brasil";
        const compParts = [2023, 2024, 2025]
          .map((yr) => {
            const item = comp.por_ano?.[String(yr)];
            if (!item || item.suppressed || item.top_pct === null) return null;
            const mark = comp.melhor_ano === yr ? "★ " : "";
            if (item.posicao_faixa === "abaixo_p1") return `${mark}${yr}: < P1`;
            if (item.posicao_faixa === "acima_p99_5") return `${mark}${yr}: Top ≤ 0,5%`;
            return `${mark}${yr}: Top ${fmtTop(item.top_pct)}`;
          })
          .filter(Boolean);
        const compHint =
          compParts.length > 0
            ? `<p class="field-hint" style="margin:0.45rem 0 0">Força relativa da média ${mediaSimples.toFixed(2)} (${esc(escopoLabel)}): ${esc(compParts.join(" · "))}${comp.melhor_ano ? ` — melhor posição relativa em ${comp.melhor_ano}.` : "."}</p>`
            : "";

        return `
          <div style="margin-top:0.55rem">
            <div style="font-size:0.86rem;font-weight:600;margin-bottom:0.35rem">ENEM ${esc(String(anoEd))}${esc(refNote)}</div>
            <div class="table-scroll">
              <table class="data-table">
                <caption class="sr-only">Posição percentual real das notas do ENEM ${esc(String(anoEd))}${esc(refNote)} no Brasil${hasUf ? ` e em ${esc(ufCode)}` : ""}</caption>
                <thead><tr><th scope="col">Prova</th><th scope="col" class="num">Nota</th><th scope="col" class="num">Brasil</th>${hasUf ? `<th scope="col" class="num">${esc(ufCode)}</th>` : ""}</tr></thead>
                <tbody>${rowsHtml}</tbody>
              </table>
            </div>
            ${compHint}
          </div>`;
      } catch {
        return "";
      }
    })
    .filter(Boolean)
    .join("");

  if (!blocks) return "";
  return `
    <details class="details-box" style="margin:0.75rem 0">
      <summary>Posição relativa nas provas (percentis reais ENEM 2023–2025)</summary>
      <p class="field-hint" style="margin:0.4rem 0 0">Comparação empírica sobre os microdados públicos do INEP (n ≥ 10). Para edições sem tabela publicada (ex.: 2026), usa-se a referência mais recente (2025).</p>
      ${blocks}
    </details>`;
}

export async function runSisu(app) {
  const out = document.getElementById("sisu-result");
  if (!out || !app.paramsData) return;

  const tabSeq = app._tabSeq;
  const runSeq = (app._sisuSeq = (app._sisuSeq || 0) + 1);
  const isStale = () =>
    app._sisuSeq !== runSeq ||
    app._tabSeq !== tabSeq ||
    app.viewMode !== "tool" ||
    app.activeTab !== "sisu";

  const [sisuMod, pctBundle] = await Promise.all([
    loadEngine("sisu"),
    loadEngine("enem-percentis")
      .then(async (mod) => ({
        mod,
        data: await mod.loadEnemPercentis(`${app.basePath}data/enem-percentis.json.gz`),
      }))
      .catch(() => null),
  ]);
  if (isStale()) return;

  const { avaliarEstrategiaDuasOpcoes, detectarIesForaDoSisu, simularSisuMultiEnem } = sisuMod;
  const percentisMod = pctBundle?.mod ?? null;
  const percentisData = pctBundle?.data ?? null;

  if (!app.catalogData) {
    out.innerHTML = `<div class="alert-box alert-blue">Carregando catálogo nacional SISU…</div>`;
    try {
      await ensureSisuCatalog(app);
    } catch (err) {
      if (!isStale()) {
        out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
      }
      return;
    }
    if (isStale()) return;
  }

  const curso = document.getElementById("sisu-curso")?.value || "";
  const uf = document.getElementById("sisu-uf")?.value || "";
  const municipio = document.getElementById("sisu-municipio")?.value || "";
  const ies = document.getElementById("sisu-ies")?.value || "";

  const piiErr = checkTextFieldPII([
    ["Curso", curso],
    ["Município", municipio],
    ["IES", ies],
  ]);
  if (piiErr) {
    out.innerHTML = `<div class="alert-box alert-red">${esc(piiErr)}</div>`;
    return;
  }

  const useCotasAba = document.getElementById("sisu-usar-cotas-aba")?.checked ?? false;
  const modCode = document.getElementById("sisu-modalidade")?.value || "";
  const entrada = {
    edicoes_enem: app.enemEditions.map((e) => ({
      ano: Number(e.ano),
      linguagens: Number(e.linguagens || 0),
      humanas: Number(e.humanas || 0),
      natureza: Number(e.natureza || 0),
      matematica: Number(e.matematica || 0),
      redacao: Number(e.redacao || 0),
      treineiro: Boolean(e.treineiro),
    })),
    curso_busca: curso || null,
    uf: uf || null,
    municipio_busca: municipio || null,
    ies_busca: ies || null,
    grau: document.getElementById("sisu-grau")?.value || null,
    turno: document.getElementById("sisu-turno")?.value || null,
    perfil_cotas: useCotasAba ? readCotasInput() : null,
    modalidade_codigo: useCotasAba ? null : modCode || null,
    aplicar_bonus_regional: document.getElementById("sisu-bonus")?.checked ?? false,
    somente_elegiveis: document.getElementById("sisu-somente-elegiveis")?.checked ?? false,
    ocultar_alerta_regularidade: document.getElementById("sisu-ocultar-alerta")?.checked ?? false,
    limite: Number(document.getElementById("sisu-limite")?.value || 15),
  };

  try {
    const res = simularSisuMultiEnem(
      entrada,
      app.catalogData,
      app.getActiveParams(),
      app.paramsData.cotas_checklists,
    );

    const cards = res.ofertas
      .map((item) => {
        const compStr = Object.entries(item.comparativo_por_edicao)
          .sort(([a], [b]) => Number(a) - Number(b))
          .map(([ano, val]) => `${ano}: ${val.toFixed(2)}`)
          .join(" · ");

        const pmHtml =
          item.pe_de_meia_licenciaturas?.elegivel_por_nota_e_grau
            ? `<span class="badge badge-green">Pé-de-Meia Licenciaturas (R$ 1.050/mês)</span>`
            : item.pe_de_meia_licenciaturas
              ? `<span class="badge badge-amber">Licenciatura (média ${item.media_simples_edicao.toFixed(2)} &lt; 650 p/ Pé-de-Meia)</span>`
              : "";

        const q = item.qualidade_emec;
        let emecBadgeHtml = "";
        if (q) {
          const clsMap = {
            excelencia: "badge-green",
            satisfatorio: "badge-blue",
            alerta_regularidade: "badge-red",
            sem_conceito: "badge-neutral",
            nao_avaliado_ciclo: "badge-neutral",
          };
          const qCls = clsMap[q.status_qualidade] || "badge-neutral";
          const parts = [];
          if (q.igc_faixa !== null && q.igc_faixa !== undefined) parts.push(`IGC ${q.igc_faixa}`);
          if (q.enade_faixa !== null && q.enade_faixa !== undefined) {
            parts.push(`${q.enamed ? "Enamed" : "ENADE"} ${q.enade_faixa}`);
          }
          if (q.cpc_faixa !== null && q.cpc_faixa !== undefined) parts.push(`CPC ${q.cpc_faixa}`);
          const qText =
            parts.length > 0
              ? `e-MEC: ${parts.join(" · ")}${q.alerta_regularidade ? " (Alerta regularidade)" : ""}`
              : "e-MEC: Sem conceito / novo";
          emecBadgeHtml = `<span class="badge ${qCls}" title="${esc(q.observacao || "")}">${esc(qText)}</span>`;
        }

        const minAlert = !item.elegivel_minimos
          ? `<div class="alert-box alert-red" style="margin-top:0.5rem">${item.motivos_inelegibilidade.map(esc).join("<br />")}</div>`
          : "";

        const bonusHtml = item.alerta_bonus_regional
          ? `<div class="alert-box alert-amber" style="margin-top:0.5rem">${esc(item.alerta_bonus_regional)}</div>`
          : "";

        const docItems = Array.isArray(item.documentacao_ies)
          ? item.documentacao_ies.filter((d) => typeof d === "string" && d.trim().length > 0)
          : [];
        const docsHtml =
          docItems.length > 0 || item.url_documentacao_ies
            ? `<details class="details-box"><summary>Documentação de matrícula exigida pela IES</summary>${
                docItems.length > 0
                  ? `<ul style="margin:0.45rem 0 0;padding-left:1.15rem">${docItems.map((d) => `<li>${esc(d)}</li>`).join("")}</ul>`
                  : ""
              }${
                item.url_documentacao_ies
                  ? `<p><a href="${esc(item.url_documentacao_ies)}" target="_blank" rel="noopener">Edital / Página SISU da IES ↗</a></p>`
                  : ""
              }</details>`
            : "";

        const rows = item.modalidades_avaliadas
          .map((m) => {
            const [sitLabel, sitCls] = SITUACAO_LABELS[m.situacao_referencia] || [
              m.situacao_referencia,
              "badge-blue",
            ];
            const corteStr =
              m.ultimo_corte_nota !== null
                ? `${m.ultimo_corte_nota.toFixed(2)} (${m.ultimo_corte_ano})`
                : "—";
            const margStr =
              m.margem_vs_ultimo_corte !== null
                ? `${m.margem_vs_ultimo_corte >= 0 ? "+" : ""}${m.margem_vs_ultimo_corte.toFixed(2)}`
                : "—";
            const notaEfetiva =
              m.nota_com_bonus !== null
                ? `${m.nota_com_bonus.toFixed(2)} (+${m.bonus_percentual.toFixed(0)}%)`
                : item.nota_ponderada_sem_bonus.toFixed(2);
            return `
              <tr>
                <td><strong>${esc(m.codigo)}</strong></td>
                <td class="num">${m.vagas}</td>
                <td class="num">${esc(notaEfetiva)}</td>
                <td class="num">${esc(corteStr)}</td>
                <td class="num">${esc(margStr)}</td>
                <td><span class="badge ${sitCls}">${esc(sitLabel)}</span></td>
              </tr>
            `;
          })
          .join("");

        const offerKey = `${item.co_ies}|${item.co_curso}|${item.campus}|${item.turno}`;
        const isPinned1 = app.sisuPinned?.opt1?.offerKey === offerKey;
        const isPinned2 = app.sisuPinned?.opt2?.offerKey === offerKey;

        return `
          <article class="offer-item">
            <div class="offer-top">
              <h3 class="offer-title">${esc(item.ies_sigla)} (${esc(item.uf)}) · ${esc(item.curso)}</h3>
              <div class="badges-row">
                <span class="badge badge-blue">Melhor ENEM ${item.melhor_edicao_ano}: ${item.nota_ponderada_sem_bonus.toFixed(2)}</span>
                ${pmHtml}
                ${emecBadgeHtml}
              </div>
            </div>
            <div class="offer-meta">
              ${esc(item.ies_nome)} · Campus ${esc(item.campus)} (${esc(item.municipio)}/${esc(item.uf)}) · ${esc(item.grau)} · ${esc(item.turno)}<br />
              Pesos [CN:${item.pesos.cn} CH:${item.pesos.ch} LC:${item.pesos.lc} MT:${item.pesos.mt} RED:${item.pesos.redacao}] · Comparativo: <span class="num-input">${esc(compStr)}</span>
            </div>
            ${minAlert}
            <div class="table-scroll">
              <table class="data-table">
                <thead>
                  <tr><th>Modalidade</th><th>Vagas</th><th>Sua nota</th><th>Último corte</th><th>Margem</th><th>Situação</th></tr>
                </thead>
                <tbody>${rows}</tbody>
              </table>
            </div>
            <div class="offer-pin-actions no-print">
              <button type="button" class="btn btn-sm${isPinned1 ? " btn-primary" : ""}" data-pin-slot="opt1" data-offer-index="${res.ofertas.indexOf(item)}">
                ${isPinned1 ? "1ª Opção fixada ✓" : "Fixar 1ª Opção"}
              </button>
              <button type="button" class="btn btn-sm${isPinned2 ? " btn-primary" : ""}" data-pin-slot="opt2" data-offer-index="${res.ofertas.indexOf(item)}">
                ${isPinned2 ? "2ª Opção fixada ✓" : "Fixar 2ª Opção"}
              </button>
            </div>
            ${bonusHtml}${docsHtml}
          </article>
        `;
      })
      .join("");

    const nonSisuMatches = detectarIesForaDoSisu(ies);
    const nonSisuHtml =
      nonSisuMatches.length > 0
        ? `<div class="alert-box alert-blue" id="sisu-non-sisu-guide">
            <strong>Instituição com seleção própria via ENEM (fora do SISU)</strong>
            <p style="margin:0.35rem 0 0">
              A busca “${esc(ies)}” corresponde a instituição que não participa do SISU do MEC
              (por isso ela não aparece no catálogo acima):
            </p>
            <ul style="margin:0.45rem 0 0;padding-left:1.15rem">
              ${nonSisuMatches
                .map(
                  (m) =>
                    `<li><strong>${esc(m.sigla)} — ${esc(m.nome)}</strong> (${esc(m.processo)}): ${esc(m.resumo)} <a href="${esc(m.url)}" target="_blank" rel="noopener">Edital / página oficial ↗</a></li>`,
                )
                .join("")}
            </ul>
            ${
              res.ofertas.length === 0
                ? `<div style="margin-top:0.6rem"><button type="button" class="btn btn-sm" id="btn-clear-sisu-ies">Limpar filtro IES e ver ofertas do SISU</button></div>`
                : ""
            }
          </div>`
        : "";

    const emptyMsg =
      res.ofertas.length === 0 && nonSisuMatches.length === 0
        ? `<div class="alert-box alert-amber">Nenhuma oferta exibida com os filtros atuais. Experimente ampliar o curso ou limpar a UF.</div>`
        : "";

    const strategyHtml = renderSisuStrategyBox(app, avaliarEstrategiaDuasOpcoes);
    const percentisHtml = renderSisuPercentisSection(
      entrada.edicoes_enem,
      uf,
      percentisMod,
      percentisData,
    );

    out.innerHTML = `
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Ofertas filtradas</div><div class="kpi-val">${res.total_ofertas_filtradas}</div></div>
        <div class="kpi-box"><div class="kpi-label">Edições válidas</div><div class="kpi-val">${res.edicoes_validas.join(", ") || "Nenhuma"}</div></div>
        <div class="kpi-box"><div class="kpi-label">Modalidades avaliadas</div><div class="kpi-val" style="font-size:0.95rem">${esc(res.modalidades_consideradas.join(" → "))}</div></div>
      </div>
      ${renderAlerts(res.alertas, "alert-amber")}
      ${percentisHtml}
      ${nonSisuHtml}
      ${strategyHtml}
      ${emptyMsg}
      <div class="offer-list">${cards}</div>
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;

    out.querySelector("#btn-clear-sisu-ies")?.addEventListener("click", () => {
      const iesEl = document.getElementById("sisu-ies");
      if (iesEl) iesEl.value = "";
      app.saveState();
      void runSisu(app);
    });

    out.querySelectorAll("[data-pin-slot]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const slot = btn.getAttribute("data-pin-slot");
        const idx = Number(btn.getAttribute("data-offer-index"));
        const offer = res.ofertas[idx];
        if (!offer || (slot !== "opt1" && slot !== "opt2")) return;
        const firstMod = offer.modalidades_avaliadas?.[0] || null;
        app.sisuPinned[slot] = {
          offerKey: `${offer.co_ies}|${offer.co_curso}|${offer.campus}|${offer.turno}`,
          co_ies: offer.co_ies,
          co_curso: offer.co_curso,
          ies_sigla: offer.ies_sigla,
          uf: offer.uf,
          curso: offer.curso,
          campus: offer.campus,
          turno: offer.turno,
          melhor_edicao_ano: offer.melhor_edicao_ano,
          nota_ponderada_sem_bonus: offer.nota_ponderada_sem_bonus,
          elegivel_minimos: offer.elegivel_minimos,
          melhor_margem_corte: offer.melhor_margem_corte,
          ultimo_corte_nota: firstMod?.ultimo_corte_nota ?? null,
          ultimo_corte_ano: firstMod?.ultimo_corte_ano ?? null,
        };
        app.saveState();
        void runSisu(app);
      });
    });

    out.querySelector("#btn-swap-sisu-opts")?.addEventListener("click", () => {
      const prev1 = app.sisuPinned.opt1;
      app.sisuPinned.opt1 = app.sisuPinned.opt2;
      app.sisuPinned.opt2 = prev1;
      app.saveState();
      void runSisu(app);
    });

    out.querySelector("#btn-clear-sisu-opts")?.addEventListener("click", () => {
      app.sisuPinned = { opt1: null, opt2: null };
      app.saveState();
      void runSisu(app);
    });

    if (!isStale()) {
      await app.finalizeResult("sisu", tabSeq);
    }
  } catch (err) {
    if (!isStale()) {
      out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
    }
  }
}

export async function runCotas(app) {
  const out = document.getElementById("cotas-result");
  if (!out || !app.paramsData) return;

  const { classificarCotasSisu } = await loadEngine("cotas");
  const res = classificarCotasSisu(
    readCotasInput(),
    app.getActiveParams(),
    app.paramsData.cotas_checklists,
  );

  const groupsHtml = res.checklist_documental
    .map((grp, gIdx) => {
      const itemsHtml = grp.itens
        .map((itemText, iIdx) => {
          const key = `ck_${gIdx}_${iIdx}`;
          const checked = Boolean(app.checklistState[key]);
          return `
            <label class="check-row">
              <input type="checkbox" data-ck-key="${esc(key)}"${checked ? " checked" : ""} />
              <span>${esc(itemText)}</span>
            </label>
          `;
        })
        .join("");
      return `
        <div class="checklist-group">
          <h4>${esc(grp.categoria)}</h4>
          <p class="checklist-obs">${esc(grp.observacao)}</p>
          <div class="checkbox-stack">${itemsHtml}</div>
        </div>
      `;
    })
    .join("");

  out.innerHTML = `
    <div class="kpi-strip">
      <div class="kpi-box"><div class="kpi-label">Cota mais específica</div><div class="kpi-val">${esc(res.modalidade_mais_especifica)}</div></div>
      <div class="kpi-box"><div class="kpi-label">Renda per capita</div><div class="kpi-val">${esc(formatBRL(res.renda_per_capita))}</div></div>
      <div class="kpi-box"><div class="kpi-label">Teto baixa renda (1 SM)</div><div class="kpi-val">${esc(formatBRL(res.teto_baixa_renda))}</div></div>
    </div>
    <div class="alert-box alert-blue">
      <strong>Cascata de concorrência:</strong> ${esc(res.modalidades_elegiveis_em_cascata.join(" → "))}<br />
      <span>${esc(String(res.explicacao_cascata || "").replace(/->/g, "→"))}</span>
    </div>
    ${
      res.ordem_remanejamento_sugerida.length > 0
        ? `<p style="font-size:0.85rem;color:var(--ink-secondary)"><strong>Remanejamento de ociosas (Port. 704/2025):</strong> ${esc(res.ordem_remanejamento_sugerida.join(" → "))}</p>`
        : ""
    }
    ${renderAlerts(res.alertas, "alert-amber")}
    ${groupsHtml ? `<h3 style="margin:0.8rem 0 0.5rem;font-size:1rem">Checklist documental interativo (salvo apenas neste aparelho)</h3>${groupsHtml}` : ""}
    ${renderCitations(res.citacoes_legais, res.aviso_legal)}
  `;

  out.querySelectorAll("[data-ck-key]").forEach((ck) => {
    ck.addEventListener("change", () => {
      const k = ck.getAttribute("data-ck-key");
      if (k) {
        app.checklistState[k] = ck.checked;
        saveJsonStorage(CHECKLIST_KEY, app.checklistState);
      }
    });
  });
}

function renderPassosBox(passos, title) {
  if (!Array.isArray(passos) || passos.length === 0) return "";
  const itemsHtml = passos
    .map((p) => {
      const docs =
        Array.isArray(p.documentos_sugeridos) && p.documentos_sugeridos.length > 0
          ? `<ul>${p.documentos_sugeridos.map((d) => `<li>${esc(d)}</li>`).join("")}</ul>`
          : "";
      const link =
        typeof p.url_oficial === "string" && p.url_oficial.startsWith("https://")
          ? ` <a href="${esc(p.url_oficial)}" target="_blank" rel="noopener noreferrer">Acessar canal oficial ↗</a>`
          : "";
      return `<li><strong>${esc(p.ordem)}. ${esc(p.canal)}:</strong> ${esc(p.acao)}${link}${docs}</li>`;
    })
    .join("");
  return `<details class="details-box" open><summary>${esc(title)}</summary><ol>${itemsHtml}</ol></details>`;
}

export async function runFies(app) {
  const out = document.getElementById("fies-result");
  if (!out || !app.paramsData) return;

  const { simularFiesFinanceiro } = await loadEngine("fies");
  const entrada = {
    mensalidade_integral: document.getElementById("fies-mensalidade")?.value || "0",
    semestres: document.getElementById("fies-semestres")?.value || "8",
    medicina: document.getElementById("fies-medicina")?.checked ?? false,
    renda_familiar_bruta_mensal: document.getElementById("fies-renda")?.value || "0",
    pessoas_familia: document.getElementById("fies-pessoas")?.value || "1",
    cadunico_ativo: document.getElementById("fies-cadunico")?.checked ?? false,
    prouni_parcial_50: document.getElementById("fies-prouni50")?.checked ?? false,
    nota_media_enem: document.getElementById("fies-nota-enem")?.value || null,
    nota_redacao_enem: document.getElementById("fies-redacao")?.value || null,
    ano_enem: document.getElementById("fies-ano-enem")?.value || null,
    renda_esperada_pos_formatura: document.getElementById("fies-renda-pos")?.value || null,
  };
  const res = simularFiesFinanceiro(entrada, app.getActiveParams());
  const modMap = { fies_social: "FIES Social (até 100%)", fies_regular: "FIES Regular", inelegivel: "Inelegível" };
  const modCls = res.modalidade === "inelegivel" ? "badge-red" : "badge-green";
  const posStr =
    res.parcela_pos_formatura_teto_13pct !== null
      ? `${formatBRL(res.parcela_pos_formatura_teto_13pct)}/mês`
      : "Informe renda pós";

  out.innerHTML = `
    <div class="badges-row" style="margin-bottom:0.75rem">
      <span class="badge ${modCls}">${esc(modMap[res.modalidade] || res.modalidade)}</span>
      ${res.dispensa_comprovacao_renda_cpsa ? '<span class="badge badge-blue">Dispensa renda CPSA</span>' : ""}
      ${res.dispensa_fiador_fg_fies ? '<span class="badge badge-blue">Sem fiador (FG-FIES)</span>' : ""}
    </div>
    <div class="kpi-strip">
      <div class="kpi-box"><div class="kpi-label">Renda per capita</div><div class="kpi-val">${esc(formatBRL(res.renda_per_capita))}</div></div>
      <div class="kpi-box"><div class="kpi-label">Financiado / semestre</div><div class="kpi-val">${esc(formatBRL(res.valor_financiado_semestral))}</div></div>
      <div class="kpi-box"><div class="kpi-label">Coparticipação mensal</div><div class="kpi-val">${esc(formatBRL(res.coparticipacao_mensal_estimada))}</div></div>
      <div class="kpi-box"><div class="kpi-label">Saldo projetado (s/ IPCA)</div><div class="kpi-val">${esc(formatBRL(res.saldo_devedor_total_real))}</div></div>
      <div class="kpi-box"><div class="kpi-label">Teto parcela 13%</div><div class="kpi-val">${esc(posStr)}</div></div>
    </div>
    ${renderAlerts(res.motivos_inelegibilidade, "alert-red")}
    ${renderAlerts(res.alertas, "alert-amber")}
    ${renderPassosBox(res.passos, "Próximos passos e 2ª via de boleto (Caixa)")}
    ${renderCitations(res.citacoes_legais, res.aviso_legal)}
  `;
}

export async function runBolsas(app) {
  const out = document.getElementById("bolsas-result");
  if (!out || !app.paramsData) return;

  const { verificarPnaesEAcumuloBolsas } = await loadEngine("bolsas");
  const vinculos = [...document.querySelectorAll("[data-bolsa-vinculo]:checked")].map((el) =>
    el.getAttribute("data-bolsa-vinculo"),
  );
  const entrada = {
    renda_familiar_bruta_mensal: document.getElementById("bolsas-renda")?.value || "0",
    pessoas_familia: document.getElementById("bolsas-pessoas")?.value || "1",
    instituicao_federal: document.getElementById("bolsas-federal")?.checked ?? true,
    indigena_ou_quilombola: document.getElementById("bolsas-iq")?.checked ?? false,
    pcd: document.getElementById("bolsas-pcd")?.checked ?? false,
    curso_carga_minima_5h_ou_ept: document.getElementById("bolsas-5h")?.checked ?? false,
    modalidade_curso: document.getElementById("bolsas-modalidade-curso")?.value || "presencial",
    bolsas_e_vinculos: vinculos,
    valor_outros_auxilios_permanencia_mensal:
      document.getElementById("bolsas-outros-auxilios")?.value || "0",
    familia_recebe_bolsa_familia: document.getElementById("bolsas-pbf")?.checked ?? false,
    familia_recebe_bpc: document.getElementById("bolsas-bpc")?.checked ?? false,
  };

  const res = verificarPnaesEAcumuloBolsas(entrada, app.getActiveParams());
  const [paeLabel, paeCls] = PAE_LABELS[res.faixa_prioridade_pae] || [
    res.faixa_prioridade_pae,
    "badge-blue",
  ];

  const analiseRows = res.analise_acumulo
    .map((item) => {
      const [stLabel, stCls] = ACUMULO_LABELS[item.status] || [item.status, "badge-blue"];
      const nomes = item.itens.map((k) => BOLSAS_LABELS[k] || k).join(" + ");
      return `
        <tr>
          <td><strong>${esc(nomes)}</strong><br /><small>${esc(item.explicacao)}</small></td>
          <td><span class="badge ${stCls}">${esc(stLabel)}</span></td>
        </tr>
      `;
    })
    .join("");

  out.innerHTML = `
    <div class="badges-row" style="margin-bottom:0.75rem">
      <span class="badge ${paeCls}">${esc(paeLabel)}</span>
      <span class="badge ${res.acumulo_valido ? "badge-green" : "badge-red"}">${res.acumulo_valido ? "Acúmulo compatível" : "Conflito ou teto excedido"}</span>
    </div>
    <div class="kpi-strip">
      <div class="kpi-box"><div class="kpi-label">Renda per capita</div><div class="kpi-val">${esc(formatBRL(res.renda_per_capita))}</div></div>
      <div class="kpi-box"><div class="kpi-label">Bolsa Permanência (PBP)</div><div class="kpi-val">${res.elegivel_pbp ? esc(formatBRL(res.valor_pbp_mensal)) : "Inelegível"}</div></div>
      <div class="kpi-box"><div class="kpi-label">Auxílios vs Teto 1,5 SM</div><div class="kpi-val">${esc(formatBRL(res.total_auxilios_permanencia_estimado))}</div></div>
    </div>
    ${
      analiseRows
        ? `<div class="table-scroll" style="margin-bottom:0.75rem"><table class="data-table"><thead><tr><th>Combinação / Regra</th><th>Status</th></tr></thead><tbody>${analiseRows}</tbody></table></div>`
        : ""
    }
    ${renderAlerts(res.alertas, "alert-amber")}
    ${renderAlerts(res.alertas_cadunico_pbf_bpc, "alert-blue")}
    ${renderCitations(res.citacoes_legais, res.aviso_legal)}
  `;
}

export async function runProuni(app) {
  const out = document.getElementById("prouni-result");
  if (!out || !app.paramsData) return;

  try {
    const { simularProuniElegibilidade } = await loadEngine("prouni");
    const entrada = {
      renda_familiar_bruta_mensal: document.getElementById("prouni-renda")?.value || "0",
      pessoas_familia: document.getElementById("prouni-pessoas")?.value || "1",
      nota_media_enem: document.getElementById("prouni-nota-enem")?.value || "0",
      nota_redacao_enem: document.getElementById("prouni-redacao")?.value || "0",
      perfil_escolar: document.getElementById("prouni-perfil")?.value || "escola_publica_integral",
      possui_diploma_superior: document.getElementById("prouni-diploma")?.checked ?? false,
      curso_licenciatura_ou_pedagogia:
        document.getElementById("prouni-licenciatura")?.checked ?? false,
      ppi: document.getElementById("prouni-ppi")?.checked ?? false,
      pcd: document.getElementById("prouni-pcd")?.checked ?? false,
      uf: document.getElementById("prouni-uf")?.value || "SP",
    };

    const res = simularProuniElegibilidade(entrada, app.getActiveParams());
    const modLabels = {
      integral_100: "Bolsa Integral (100%)",
      parcial_50: "Bolsa Parcial (50%)",
      inelegivel: "Inelegível",
    };
    const modCls = res.modalidade_bolsa === "inelegivel" ? "badge-red" : "badge-green";
    const prioStr = res.prioridade_legal ? `${res.prioridade_legal}ª faixa` : "—";

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${modCls}">${esc(modLabels[res.modalidade_bolsa] || res.modalidade_bolsa)}</span>
        ${res.dispensa_renda_professor ? '<span class="badge badge-blue">Dispensa de renda (Docente)</span>' : ""}
        ${res.elegivel_cota_ppi ? '<span class="badge badge-blue">Cota PPI</span>' : ""}
        ${res.elegivel_cota_pcd ? '<span class="badge badge-blue">Cota PcD</span>' : ""}
        ${res.pode_combinar_fies_50 ? '<span class="badge badge-amber">Combinável com FIES 50%</span>' : ""}
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Renda per capita</div><div class="kpi-val">${esc(formatBRL(res.renda_per_capita))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Teto 100% (1,5 SM)</div><div class="kpi-val">${esc(formatBRL(res.teto_integral_valor))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Teto 50% (3 SM)</div><div class="kpi-val">${esc(formatBRL(res.teto_parcial_valor))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Ordem de prioridade</div><div class="kpi-val">${esc(prioStr)}</div></div>
      </div>
      <div class="alert-box alert-blue"><strong>Prioridade legal:</strong> ${esc(res.descricao_prioridade)}</div>
      ${renderAlerts(res.motivos_inelegibilidade, "alert-red")}
      ${renderAlerts(res.alertas, "alert-amber")}
      ${renderPassosBox(res.passos, "Documentação e próximos passos do ProUni")}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;

    // Conecta resultado de elegibilidade (100% / 50%) ao filtro padrão caso usuário não tenha editado manualmente
    const bolsaSel = document.getElementById("prouni-ofertas-bolsa");
    if (
      bolsaSel &&
      bolsaSel.dataset.userEdited !== "true" &&
      (res.modalidade_bolsa === "integral_100" || res.modalidade_bolsa === "parcial_50")
    ) {
      bolsaSel.value = res.modalidade_bolsa;
    }

  } catch (err) {
    out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
  } finally {
    bindProuniOfertasUi(app);
  }
}

/**
 * Distingue claramente `vagas === 0` de micro-oferta `1–2 bolsas` (PR167-COR-M2).
 * Retorna `null` quando `vagas` é ausente (`null`/`undefined`).
 * @param {number | null | undefined} vagas
 * @returns {{ label: string, cls: string } | null}
 */
export function formatProuniMicroBadge(vagas) {
  if (vagas === null || vagas === undefined) {
    return null;
  }
  const n = Math.trunc(Number(vagas));
  if (!Number.isFinite(n)) {
    return null;
  }
  if (n <= 0) {
    return { label: "Sem vagas na última edição", cls: "badge-red" };
  }
  if (n <= 2) {
    return {
      label: `Micro-oferta: ${n} ${n === 1 ? "bolsa" : "bolsas"}`,
      cls: "badge-amber",
    };
  }
  return null;
}

/**
 * Renderiza estado honesto quando o catálogo oficial ProUni ainda aguarda resposta LAI.
 * @param {string} uf
 * @returns {string}
 */
export function renderProuniAwaitingSnapshotHtml(uf) {
  const cleanUf = esc(String(uf || "BR").toUpperCase());
  return `
    <div class="alert-box alert-blue" role="status">
      <strong>Catálogo oficial aguardando publicação (${cleanUf}):</strong>
      a base histórica de cortes por UF ainda está aguardando resposta do protocolo LAI
      (Fala.BR — MEC/SESu SisProuni). Nenhum corte histórico foi fabricado.
      Você já pode usar a calculadora de elegibilidade acima e o comparador de regras 2026.
    </div>
  `;
}

/**
 * Valida `entry.uf === uf` e `entry.filename` antes de montar `./data/prouni/${filename}` (SEC-B1).
 * @param {string} uf
 * @param {Record<string, any>} entry
 * @returns {string}
 */
export function validateProuniManifestEntry(uf, entry) {
  if (!entry || typeof entry !== "object") {
    throw new Error(`Entrada inválida no manifesto ProUni para UF '${uf}'.`);
  }
  const entryUf = String(entry.uf ?? "").trim().toUpperCase();
  if (entryUf !== uf) {
    throw new Error(`UF divergente no manifesto ProUni: esperado '${uf}', obtido '${entryUf}'.`);
  }
  return assertSimpleProuniFilename(entry.filename);
}

/**
 * @param {Record<string, any>} oferta
 * @returns {string}
 */
export function prouniOfferKey(oferta) {
  return [
    oferta.co_ies,
    oferta.co_curso,
    oferta.campus ?? "",
    oferta.municipio ?? "",
    oferta.tipo_bolsa,
    oferta.turno,
    oferta.modalidade_ensino,
  ].join("|");
}

/**
 * @param {Record<string, any> | null} opt1
 * @param {Record<string, any> | null} opt2
 * @returns {string}
 */
export function renderProuniComparadorHtml(opt1, opt2) {
  if (!opt1 && !opt2) return "";
  const renderSlot = (label, item) => {
    if (!item) {
      return `<div class="kpi-box"><div class="kpi-label">${esc(label)}</div><div class="meta-line">Nenhuma oferta selecionada.</div></div>`;
    }
    const faixa = item.corte_mediana
      ? `${item.corte_min} – ${item.corte_mediana} – ${item.corte_max}`
      : "Sem corte";
    return `
      <div class="kpi-box">
        <div class="kpi-label">${esc(label)}</div>
        <div><strong>${esc(item.curso)}</strong> — ${esc(item.ies_sigla || item.ies_nome)}</div>
        <div class="meta-line">${esc(item.modalidade_ensino)} · ${esc(item.turno)} · ${item.tipo_bolsa === "integral_100" ? "100%" : "50%"}</div>
        <div class="meta-line">Faixa histórica: ${esc(faixa)}</div>
      </div>
    `;
  };
  return `
    <div class="result-card" style="margin-bottom:1rem">
      <div class="badges-row" style="margin-bottom:0.5rem">
        <strong>Comparador 1ª × 2ª opção</strong>
        <button type="button" class="btn btn-sm" data-prouni-clear-comp="true">Limpar seleção</button>
      </div>
      <div class="kpi-strip">${renderSlot("1ª opção", opt1)}${renderSlot("2ª opção", opt2)}</div>
      <div class="alert-box alert-amber" style="margin-top:0.5rem">
        <strong>Regra da Lista de Espera:</strong> no ProUni, você pode manifestar interesse na
        <strong>Lista de Espera da 1ª opção</strong> (ou da 2ª caso não tenha sido pré-selecionado
        na 1ª). Confira sempre a prioridade no edital oficial do MEC.
      </div>
    </div>
  `;
}

/**
 * Renderiza cartão acessível e 100% escapado de oferta ProUni.
 * @param {Record<string, any>} oferta
 * @param {{ opt1Key?: string | null, opt2Key?: string | null }} [selection]
 * @returns {string}
 */
export function renderProuniOfertaCardHtml(oferta, selection = {}) {
  const key = prouniOfferKey(oferta);
  const sitLabels = {
    acima_faixa_historica: ["Acima da faixa histórica", "badge-green"],
    na_faixa_historica: ["Na faixa histórica", "badge-blue"],
    proximo_ao_piso: ["Próximo ao piso histórico", "badge-amber"],
    abaixo_faixa_historica: ["Abaixo da faixa histórica", "badge-red"],
    sem_corte_historico: ["Sem corte histórico", "badge-blue"],
  };
  const [sitLabel, sitCls] = sitLabels[oferta.situacao_referencia] || [
    oferta.situacao_referencia,
    "badge-blue",
  ];
  const microBadge = formatProuniMicroBadge(oferta.vagas_ult_edicao);
  const emec = oferta.qualidade_emec;
  const emecBadgeMap = {
    excelencia: ["e-MEC: Excelência (4–5)", "badge-green"],
    satisfatorio: ["e-MEC: Satisfatório (3)", "badge-blue"],
    alerta_regularidade: ["e-MEC: Alerta (1–2)", "badge-red"],
    sem_conceito: ["e-MEC: Sem Conceito (SC)", "badge-blue"],
    nao_avaliado_ciclo: ["e-MEC: Não avaliado", "badge-blue"],
  };
  const emecBadge = emec ? emecBadgeMap[emec.status_qualidade] : null;
  const pm = oferta.pe_de_meia_licenciaturas;
  const cortes = oferta.cortes_por_edicao || {};
  const sem1 = Object.entries(cortes).filter(([ed]) => ed.endsWith("-1"));
  const sem2 = Object.entries(cortes).filter(([ed]) => ed.endsWith("-2"));
  const fmtSeries = (entries) =>
    entries.length === 0
      ? "—"
      : entries.map(([ed, val]) => `${ed}: ${val === null ? "Sem corte" : val}`).join(" · ");
  const faixaTxt = oferta.corte_mediana
    ? `${oferta.corte_min} – ${oferta.corte_mediana} – ${oferta.corte_max}`
    : "Sem corte";
  const fmtMap = (m) => {
    const ents = Object.entries(m || {});
    if (ents.length === 0) return "";
    return ents.map(([ed, val]) => `${ed}: ${val === null ? "Sem corte" : val}`).join(" · ");
  };
  const c2Txt = fmtMap(oferta.cortes_chamada_2_por_edicao);
  const clTxt = fmtMap(oferta.cortes_lista_espera_por_edicao);
  const acSuffix = oferta.comparativo_cascata ? " (AC)" : "";
  const ocupPct = oferta.taxa_ocupacao_ult_edicao_pct;
  const casc = oferta.comparativo_cascata;
  const nPolos = oferta.n_polos_ead;
  const isOpt1 = selection.opt1Key === key;
  const isOpt2 = selection.opt2Key === key;

  return `
    <article class="result-card" style="margin-bottom:0.75rem">
      <div class="badges-row" style="margin-bottom:0.4rem">
        <span class="badge ${sitCls}">${esc(sitLabel)}</span>
        <span class="badge ${oferta.tipo_bolsa === "integral_100" ? "badge-green" : "badge-blue"}">${oferta.tipo_bolsa === "integral_100" ? "Bolsa 100%" : "Bolsa 50%"}</span>
        ${nPolos !== null && nPolos !== undefined ? `<span class="badge badge-blue">${esc(nPolos)} ${nPolos === 1 ? "polo EaD" : "polos EaD"}</span>` : ""}
        ${microBadge ? `<span class="badge ${microBadge.cls}">${esc(microBadge.label)}</span>` : ""}
        ${oferta.processo_seletivo_proprio ? '<span class="badge badge-amber">Processo seletivo próprio</span>' : ""}
        ${oferta.risco_nao_formacao_turma ? '<span class="badge badge-red">Risco: 0 bolsas ocupadas</span>' : ocupPct !== null && ocupPct !== undefined ? `<span class="badge badge-blue">Ocupação: ${esc(ocupPct)}%</span>` : ""}
        ${emecBadge ? `<span class="badge ${emecBadge[1]}">${esc(emecBadge[0])}</span>` : ""}
        ${emec?.enamed ? '<span class="badge badge-green">Enamed</span>' : ""}
        ${pm?.elegivel_por_nota_e_grau ? '<span class="badge badge-green">Pé-de-Meia Licenciaturas (Presencial)</span>' : ""}
      </div>
      <h4>${esc(oferta.curso)} — ${esc(oferta.ies_sigla || oferta.ies_nome)}</h4>
      <div class="meta-line">
        ${esc(oferta.ies_nome)} · ${esc(oferta.campus)} (${esc(oferta.municipio)}/${esc(oferta.uf)}) ·
        ${esc(oferta.grau)} · ${esc(oferta.modalidade_ensino)} · ${esc(oferta.turno)} ·
        Vagas última edição: ${esc(oferta.vagas_ult_edicao)}
      </div>
      <div class="meta-line" style="margin-top:0.25rem">
        <strong>Faixa histórica 1ª chamada (mín–mediana–máx):</strong> ${esc(faixaTxt)}
        (${esc(oferta.n_semestres_com_corte)}/${esc(oferta.n_semestres_ofertados)} semestres com corte)
      </div>
      <div class="meta-line"><strong>1ª chamada (1º sem):</strong> ${esc(fmtSeries(sem1))}</div>
      <div class="meta-line"><strong>1ª chamada (2º sem):</strong> ${esc(fmtSeries(sem2))}</div>
      ${c2Txt ? `<div class="meta-line"><strong>2ª chamada${esc(acSuffix)}:</strong> ${esc(c2Txt)}</div>` : ""}
      ${clTxt ? `<div class="meta-line"><strong>Lista de Espera${esc(acSuffix)}:</strong> ${esc(clTxt)}</div>` : ""}
      ${casc ? `<div class="alert-box alert-blue" style="margin-top:0.4rem"><strong>Cascata AC → ${esc(casc.via_cota)} (Decreto nº 12.917/2026):</strong> AC (${esc(casc.via_ac_mediana ?? "Sem corte")}) vs. ${esc(casc.via_cota)} (${esc(casc.via_cota_mediana ?? "Sem corte")}) — via mais acessível: <strong>${esc(casc.via_mais_acessivel)}</strong>.</div>` : ""}
      ${oferta.nota_qualidade_ead ? `<div class="alert-box alert-blue" style="margin-top:0.4rem">${esc(oferta.nota_qualidade_ead)}</div>` : ""}
      ${oferta.alerta_marco_ead_2025 ? `<div class="alert-box alert-red" style="margin-top:0.4rem">${esc(oferta.alerta_marco_ead_2025)}</div>` : ""}
      ${emec?.alerta_regularidade ? `<div class="alert-box alert-red" style="margin-top:0.4rem">${esc(emec.alerta_regularidade)}</div>` : ""}
      <div class="badges-row" style="margin-top:0.5rem">
        <button type="button" class="btn btn-sm" data-prouni-pick="1" data-prouni-key="${esc(key)}" aria-pressed="${isOpt1 ? "true" : "false"}">${isOpt1 ? "✓ 1ª opção" : "Comparar como 1ª opção"}</button>
        <button type="button" class="btn btn-sm" data-prouni-pick="2" data-prouni-key="${esc(key)}" aria-pressed="${isOpt2 ? "true" : "false"}">${isOpt2 ? "✓ 2ª opção" : "Comparar como 2ª opção"}</button>
        ${oferta.tipo_bolsa === "parcial_50" ? '<button type="button" class="btn btn-sm" data-prouni-fies="true">Simular 50% restante no FIES</button>' : ""}
      </div>
    </article>
  `;
}

export function applySisuScoresToProuniForm(app) {
  const editions = Array.isArray(app.enemEditions) ? app.enemEditions : [];
  const valid = editions
    .filter((ed) => {
      if (ed.treineiro) return false;
      try {
        return parseBigScaled(ed.redacao ?? 0, 2) > 0n;
      } catch {
        return false;
      }
    })
    .sort((a, b) => Number(b.ano) - Number(a.ano))
    .slice(0, 2);
  if (valid.length === 0) return { count: 0, bestYear: null };

  const keyOf = (ed) => {
    const lc = parseBigScaled(ed.linguagens ?? 0, 2);
    const ch = parseBigScaled(ed.humanas ?? 0, 2);
    const cn = parseBigScaled(ed.natureza ?? 0, 2);
    const mt = parseBigScaled(ed.matematica ?? 0, 2);
    const red = parseBigScaled(ed.redacao ?? 0, 2);
    const sum = lc + ch + cn + mt + red;
    return { sum, tuple: [sum, red, lc, mt, cn, ch, BigInt(Math.trunc(Number(ed.ano) || 0))] };
  };
  let best = valid[0];
  let bestInfo = keyOf(best);
  for (let i = 1; i < valid.length; i += 1) {
    const curInfo = keyOf(valid[i]);
    for (let j = 0; j < curInfo.tuple.length; j += 1) {
      if (curInfo.tuple[j] > bestInfo.tuple[j]) {
        best = valid[i];
        bestInfo = curInfo;
        break;
      }
      if (curInfo.tuple[j] < bestInfo.tuple[j]) break;
    }
  }
  const mediaCents = divHalfUpBigInt(bestInfo.sum, 5n);
  const media = fromScaled(mediaCents, 2);
  const notaEl = document.getElementById("prouni-nota-enem");
  const redEl = document.getElementById("prouni-redacao");
  if (notaEl) notaEl.value = media;
  if (redEl) redEl.value = String(best.redacao);
  app._prouniEnemEditions = valid;
  return { count: valid.length, bestYear: best.ano, media };
}

function refreshProuniComparador(app) {
  const compEl = document.getElementById("prouni-comparador");
  if (!compEl) return;
  const html = renderProuniComparadorHtml(app._prouniOpt1 || null, app._prouniOpt2 || null);
  compEl.innerHTML = html;
  compEl.hidden = !html;
}

export function bindProuniOfertasUi(app) {
  for (const scoreId of ["prouni-nota-enem", "prouni-redacao"]) {
    const scoreEl = document.getElementById(scoreId);
    if (scoreEl && scoreEl.dataset.boundClearEd !== "true") {
      scoreEl.dataset.boundClearEd = "true";
      const clearImported = () => {
        app._prouniEnemEditions = null;
      };
      scoreEl.addEventListener("input", clearImported);
      scoreEl.addEventListener("change", clearImported);
    }
  }

  const bolsaSel = document.getElementById("prouni-ofertas-bolsa");
  if (bolsaSel && bolsaSel.dataset.boundEdit !== "true") {
    bolsaSel.dataset.boundEdit = "true";
    bolsaSel.addEventListener("change", () => {
      bolsaSel.dataset.userEdited = "true";
    });
  }

  const btnReuse = document.getElementById("btn-prouni-reusar-sisu");
  if (btnReuse && btnReuse.dataset.bound !== "true") {
    btnReuse.dataset.bound = "true";
    btnReuse.addEventListener("click", () => {
      const info = applySisuScoresToProuniForm(app);
      const fb = document.getElementById("prouni-reuse-feedback");
      if (fb) {
        fb.hidden = false;
        fb.className = info.count > 0 ? "badge badge-green" : "badge badge-amber";
        fb.textContent =
          info.count > 0
            ? `${info.count} edição(ões) importada(s) — melhor: ENEM ${info.bestYear} (${info.media})`
            : "Nenhuma edição válida (não treineiro, redação > 0) no Simulador SISU.";
      }
      if (info.count > 0) void runProuni(app);
    });
  }

  const btnBuscar = document.getElementById("btn-prouni-buscar-ofertas");
  if (btnBuscar && btnBuscar.dataset.bound !== "true") {
    btnBuscar.dataset.bound = "true";
    btnBuscar.addEventListener("click", () => {
      void runProuniOfertas(app);
    });
  }

  const resEl = document.getElementById("prouni-ofertas-result");
  if (resEl && resEl.dataset.bound !== "true") {
    resEl.dataset.bound = "true";
    resEl.addEventListener("click", (ev) => {
      const target = ev.target instanceof Element ? ev.target.closest("button") : null;
      if (!target) return;
      if (target.dataset.prouniFies === "true") {
        const renda = document.getElementById("prouni-renda")?.value;
        const pessoas = document.getElementById("prouni-pessoas")?.value;
        const nota = document.getElementById("prouni-nota-enem")?.value;
        const setIf = (id, v) => {
          const el = document.getElementById(id);
          if (el && v !== undefined && v !== "") el.value = String(v);
        };
        setIf("fies-renda", renda);
        setIf("fies-pessoas", pessoas);
        setIf("fies-nota-enem", nota);
        if (typeof app.selectTab === "function") {
          void app.selectTab("fies", true, { scrollTop: true });
        }
        return;
      }
      const pick = target.dataset.prouniPick;
      const key = target.dataset.prouniKey;
      if (pick && key && Array.isArray(app._prouniLastOfertas)) {
        const found = app._prouniLastOfertas.find((o) => prouniOfferKey(o) === key);
        if (found) {
          if (pick === "1") app._prouniOpt1 = found;
          if (pick === "2") app._prouniOpt2 = found;
          refreshProuniComparador(app);
          renderProuniOfertasCards(app, app._prouniLastOfertas);
        }
      }
    });
  }

  const compEl = document.getElementById("prouni-comparador");
  if (compEl && compEl.dataset.bound !== "true") {
    compEl.dataset.bound = "true";
    compEl.addEventListener("click", (ev) => {
      const target = ev.target instanceof Element ? ev.target.closest("button") : null;
      if (target?.dataset.prouniClearComp === "true") {
        app._prouniOpt1 = null;
        app._prouniOpt2 = null;
        refreshProuniComparador(app);
        if (Array.isArray(app._prouniLastOfertas)) {
          renderProuniOfertasCards(app, app._prouniLastOfertas);
        }
      }
    });
  }
}

function renderProuniOfertasCards(app, ofertas) {
  const resEl = document.getElementById("prouni-ofertas-result");
  if (!resEl) return;
  const opt1Key = app._prouniOpt1 ? prouniOfferKey(app._prouniOpt1) : null;
  const opt2Key = app._prouniOpt2 ? prouniOfferKey(app._prouniOpt2) : null;
  if (ofertas.length === 0) {
    resEl.innerHTML =
      '<div class="alert-box alert-blue">Nenhuma oferta corresponde aos filtros selecionados.</div>';
    return;
  }
  resEl.innerHTML =
    (app._prouniLastAlertsHtml || "") +
    ofertas.map((o) => renderProuniOfertaCardHtml(o, { opt1Key, opt2Key })).join("");
}

export async function runProuniOfertas(app) {
  const out = document.getElementById("prouni-ofertas-result");
  const statusEl = document.getElementById("prouni-ofertas-status");
  if (!out) return;

  const uf = (document.getElementById("prouni-uf")?.value || "SP").trim().toUpperCase();
  if (!/^[A-Z]{2}$/.test(uf)) {
    out.innerHTML = `<div class="alert-box alert-red">UF inválida: informe uma sigla de 2 letras (ex.: DF, SP).</div>`;
    if (statusEl) {
      statusEl.hidden = false;
      statusEl.textContent = "UF inválida";
    }
    return;
  }
  if (statusEl) {
    statusEl.hidden = false;
    statusEl.textContent = "Verificando catálogo ProUni...";
  }
  try {
    const manifest = await loadProuniManifest();
    if (!manifest || manifest.status === "awaiting_snapshot") {
      out.innerHTML = renderProuniAwaitingSnapshotHtml(uf);
      if (statusEl) statusEl.textContent = "Aguardando snapshot oficial (LAI)";
      return;
    }
    const entry = manifest.ufs?.[uf];
    if (!entry) {
      out.innerHTML = renderProuniAwaitingSnapshotHtml(uf);
      if (statusEl) statusEl.textContent = `UF ${uf} indisponível`;
      return;
    }

    const safeFilename = validateProuniManifestEntry(uf, entry);
    const { consultarProuniOfertasComShard, loadProuniOfertasCatalog } =
      await loadEngine("prouni-ofertas");
    const shard = await loadProuniOfertasCatalog(uf, `./data/prouni/${safeFilename}`, {
      sha256: entry.sha256,
      sizeBytes: Number(entry.size_bytes),
    });

    const entrada = {
      uf,
      edicoes_enem: Array.isArray(app._prouniEnemEditions) ? app._prouniEnemEditions : [],
      nota_media_enem: document.getElementById("prouni-nota-enem")?.value || null,
      nota_redacao_enem: document.getElementById("prouni-redacao")?.value || null,
      perfil_escolar: document.getElementById("prouni-perfil")?.value || "escola_publica_integral",
      ppi: document.getElementById("prouni-ppi")?.checked ?? false,
      pcd: document.getElementById("prouni-pcd")?.checked ?? false,
      cota_aplicavel: document.getElementById("prouni-ofertas-cota")?.value || "AC",
      curso_busca: document.getElementById("prouni-ofertas-curso")?.value || "",
      municipio_busca: document.getElementById("prouni-ofertas-municipio")?.value || "",
      ies_busca: document.getElementById("prouni-ofertas-ies")?.value || "",
      turno: document.getElementById("prouni-ofertas-turno")?.value || "",
      tipo_bolsa: document.getElementById("prouni-ofertas-bolsa")?.value || "todas",
      modalidade_ensino: document.getElementById("prouni-ofertas-ensino")?.value || "todas",
      ocultar_alerta_regularidade:
        document.getElementById("prouni-ofertas-ocultar-alerta")?.checked ?? false,
      somente_com_corte: document.getElementById("prouni-ofertas-somente-corte")?.checked ?? false,
      limite: 30,
    };

    const res = consultarProuniOfertasComShard(entrada, shard, app.getActiveParams(), {
      catalogoOrigem: `pwa:${entry.filename}`,
      catalogoSha256: entry.sha256,
      regimeCotasPorEdicao: manifest.regime_cotas_por_edicao || null,
    });
    app._prouniLastOfertas = res.ofertas;
    app._prouniLastAlertsHtml = renderAlerts(res.alertas, "alert-amber");
    if (statusEl) {
      statusEl.textContent = `${res.total_ofertas_filtradas} oferta(s) em ${res.uf}`;
    }
    renderProuniOfertasCards(app, res.ofertas);
  } catch (err) {
    out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
    if (statusEl) statusEl.textContent = "Erro ao carregar catálogo";
  }
}

export async function runSeriados(app) {
  const out = document.getElementById("seriados-result");
  if (!out || !app.paramsData?.seriados_regras) return;

  const { calcularVestibularSeriado } = await loadEngine("seriados");
  const entrada = {
    programa: document.getElementById("seriados-programa")?.value || "pism_ufjf",
    nota_etapa_1: document.getElementById("seriados-n1")?.value || "0",
    nota_etapa_2: document.getElementById("seriados-n2")?.value || "",
    nota_etapa_3: document.getElementById("seriados-n3")?.value || "",
    nota_corte_alvo: document.getElementById("seriados-alvo")?.value || "",
  };

  try {
    const res = calcularVestibularSeriado(entrada, app.paramsData.seriados_regras);
    const metaLabel =
      res.viavel === null
        ? "Sem meta"
        : res.viavel
          ? "Meta viável"
          : "Meta inalcançável";
    const metaCls = res.viavel === null ? "badge-blue" : res.viavel ? "badge-green" : "badge-red";
    const necStr =
      res.media_minima_necessaria_restante !== null
        ? res.media_minima_necessaria_restante.toFixed(2)
        : "—";

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge badge-blue">${esc(res.sigla)} (${esc(res.uf)})</span>
        <span class="badge ${metaCls}">${esc(metaLabel)}</span>
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Escore acumulado</div><div class="kpi-val">${esc(res.escore_acumulado.toFixed(2))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Escore máximo</div><div class="kpi-val">${esc(res.escore_maximo_total.toFixed(2))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Peso concluído</div><div class="kpi-val">${esc(res.percentual_concluido_peso.toFixed(2))}%</div></div>
        <div class="kpi-box"><div class="kpi-label">Média necessária restante</div><div class="kpi-val">${esc(necStr)}</div></div>
      </div>
      ${renderAlerts(res.alertas, res.viavel === false ? "alert-red" : "alert-amber")}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  } catch (err) {
    out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
  }
}

export async function runOlimpiadas(app) {
  const out = document.getElementById("olimpiadas-result");
  if (!out || !app.paramsData?.olimpiadas_vagas) return;

  try {
    const { consultarVagasOlimpicas } = await loadEngine("olimpiadas");
    const entrada = {
      olimpiada: document.getElementById("olimpiadas-sigla")?.value || "OBMEP",
      medalha: document.getElementById("olimpiadas-medalha")?.value || "ouro",
      uf: document.getElementById("olimpiadas-uf")?.value || "",
      area: document.getElementById("olimpiadas-area")?.value || "",
    };

    const res = consultarVagasOlimpicas(entrada, app.paramsData.olimpiadas_vagas);
    const listHtml =
      res.instituicoes.length > 0
        ? `<div class="offer-list">${res.instituicoes
            .map(
              (inst) => `
      <div class="offer-item">
        <div class="offer-top">
          <div>
            <strong class="offer-title">${esc(inst.sigla)} — ${esc(inst.nome)}</strong>
            <div class="offer-meta">${esc(inst.uf)} · Áreas: ${esc(inst.areas.join(", "))}</div>
          </div>
          <a class="btn btn-sm" href="${esc(inst.url_oficial)}" target="_blank" rel="noopener noreferrer">Edital</a>
        </div>
        <p style="margin:0.4rem 0 0;font-size:0.88rem">${esc(inst.criterio)}</p>
      </div>`,
            )
            .join("")}</div>`
        : `<div class="alert-box alert-blue">Nenhuma instituição encontrada para os filtros atuais. Experimente limpar UF ou área.</div>`;

    const calHtml = res.calendario_olimpiada
      ? `<div class="alert-box alert-blue"><strong>Calendário ${esc(res.calendario_olimpiada.olimpiada)} ${res.ano_calendario}:</strong> inscrições (${esc(res.calendario_olimpiada.inscricao_mes)}) · Fase 1: ${esc(res.calendario_olimpiada.fase_1 || "A definir")}${res.calendario_olimpiada.fase_2 ? ` · Fase 2: ${esc(res.calendario_olimpiada.fase_2)}` : ""}</div>`
      : "";

    out.innerHTML = `
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Olimpíada</div><div class="kpi-val">${esc(res.olimpiada)}</div></div>
        <div class="kpi-box"><div class="kpi-label">Instituições elegíveis</div><div class="kpi-val">${res.total_elegiveis}</div></div>
        <div class="kpi-box"><div class="kpi-label">Calendário</div><div class="kpi-val">${res.ano_calendario}</div></div>
      </div>
      ${calHtml}
      ${renderAlerts(res.alertas, "alert-amber")}
      ${listHtml}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  } catch (err) {
    out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
  }
}

function renderSafeEditalLink(url, label = "Edital ↗") {
  if (typeof url === "string" && url.startsWith("https://")) {
    return `<a class="btn btn-sm" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(label)}</a>`;
  }
  return "";
}

export async function ensureEnemProprioCatalog(app) {
  if (app.enemProprioCatalog) return app.enemProprioCatalog;
  if (app._enemProprioPromise) return app._enemProprioPromise;

  const badge = document.getElementById("catalog-status-badge");
  if (badge) {
    badge.textContent = "Carregando catálogo ENEM fora do SISU…";
    badge.className = "sr-only";
  }

  const promise = (async () => {
    const [{ decodeEnemProprioCatalog }, rawJson] = await Promise.all([
      loadEngine("enem-proprio"),
      loadVerifiedCatalogArtifact(`${app.basePath}data/enem-proprio-catalog.json.gz`, {
        manifestFilename: "enem-proprio-manifest.json",
        selectIntegrity: (m) => ({
          sha256: m?.sha256,
          sizeBytes: m?.size_bytes_gzip,
        }),
        label: "catálogo ENEM fora do SISU",
        expectedObject: true,
        sha256: app.paramsData?.enem_proprio_manifest?.sha256,
        sizeBytes: app.paramsData?.enem_proprio_manifest?.size_bytes_gzip,
      }),
    ]);

    const decoded = decodeEnemProprioCatalog(rawJson);
    const pack = { decoded, sha256: app.paramsData?.enem_proprio_manifest?.sha256 || null };
    app.enemProprioCatalog = pack;
    if (badge) {
      badge.textContent = `Catálogo ENEM fora do SISU: ${decoded.ofertas.length} ofertas · Offline pronto`;
      badge.className = "sr-only";
    }
    return pack;
  })().catch((err) => {
    if (app._enemProprioPromise === promise) app._enemProprioPromise = null;
    if (badge) {
      badge.textContent = "Falha no catálogo ENEM fora do SISU";
      badge.className = "sr-only";
    }
    throw err;
  });

  app._enemProprioPromise = promise;
  return promise;
}

function applySisuScoresToEnemProprioForm(app) {
  const editions = Array.isArray(app.enemEditions) ? app.enemEditions : [];
  let applied = 0;
  const setVal = (id, value) => {
    const el = document.getElementById(id);
    if (el && value !== undefined && value !== null && String(value) !== "") {
      el.value = String(value);
    }
  };
  const setChk = (id, checked) => {
    const el = document.getElementById(id);
    if (el) el.checked = Boolean(checked);
  };

  for (const yr of [2026, 2025]) {
    const found = editions.find((ed) => Number(ed.ano) === yr);
    if (!found) {
      setChk(`ep-usar-${yr}`, false);
      continue;
    }
    setVal(`ep-lc-${yr}`, found.linguagens);
    setVal(`ep-ch-${yr}`, found.humanas);
    setVal(`ep-cn-${yr}`, found.natureza);
    setVal(`ep-mt-${yr}`, found.matematica);
    setVal(`ep-red-${yr}`, found.redacao);
    setChk(`ep-treineiro-${yr}`, found.treineiro);
    setChk(`ep-usar-${yr}`, true);
    applied += 1;
  }
  return applied;
}

function toggleEnemProprio2025Group() {
  const wrap = document.getElementById("ep-group-2025");
  const chk = document.getElementById("ep-usar-2025");
  if (wrap && chk) wrap.hidden = !chk.checked;
}

function formatDateBr(iso) {
  if (!iso || typeof iso !== "string") return "A confirmar";
  const parts = iso.split("-");
  if (parts.length !== 3) return iso;
  return `${parts[2]}/${parts[1]}/${parts[0]}`;
}

export async function runEnemProprio(app) {
  const out = document.getElementById("enem-proprio-result");
  if (!out) return;

  const tabSeq = app._tabSeq;
  const runSeq = (app._epSeq = (app._epSeq || 0) + 1);
  const isStale = () => app._tabSeq !== tabSeq || app._epSeq !== runSeq;

  const btnReuse = document.getElementById("btn-ep-reusar-sisu");
  if (btnReuse && btnReuse.dataset.bound !== "true") {
    btnReuse.dataset.bound = "true";
    btnReuse.addEventListener("click", () => {
      const n = applySisuScoresToEnemProprioForm(app);
      toggleEnemProprio2025Group();
      const fb = document.getElementById("ep-reuse-feedback");
      if (fb) {
        if (app._epReuseTimer) window.clearTimeout(app._epReuseTimer);
        fb.textContent =
          n > 0
            ? `${n} edição(ões) ENEM importada(s) do simulador SISU.`
            : "Nenhuma edição 2025/2026 encontrada no simulador SISU.";
        fb.hidden = false;
        app._epReuseTimer = window.setTimeout(() => {
          fb.hidden = true;
          app._epReuseTimer = null;
        }, 3500);
      }
      app.saveState();
      void app.runModule("enem-proprio");
    });
  }

  toggleEnemProprio2025Group();

  const cursoBusca = document.getElementById("ep-curso")?.value || "";
  const campusBusca = document.getElementById("ep-campus")?.value || "";
  const piiHit = checkTextFieldPII([
    ["curso_busca", cursoBusca],
    ["campus_busca", campusBusca],
  ]);
  if (piiHit) {
    out.innerHTML = `<div class="alert-box alert-red">${esc(piiHit)}</div>`;
    return;
  }

  const readEd = (yr) => ({
    ano: yr,
    linguagens: document.getElementById(`ep-lc-${yr}`)?.value || "0",
    humanas: document.getElementById(`ep-ch-${yr}`)?.value || "0",
    natureza: document.getElementById(`ep-cn-${yr}`)?.value || "0",
    matematica: document.getElementById(`ep-mt-${yr}`)?.value || "0",
    redacao: document.getElementById(`ep-red-${yr}`)?.value || "0",
    treineiro: Boolean(document.getElementById(`ep-treineiro-${yr}`)?.checked),
  });

  const edicoes = [];
  if (document.getElementById("ep-usar-2026")?.checked !== false) edicoes.push(readEd(2026));
  if (document.getElementById("ep-usar-2025")?.checked) edicoes.push(readEd(2025));

  if (edicoes.length === 0) {
    out.innerHTML =
      '<div class="alert-box alert-amber">Selecione pelo menos uma edição do ENEM (2026 e/ou 2025) para simular.</div>';
    return;
  }

  out.innerHTML = '<div class="alert-box alert-blue">Carregando catálogo offline ENEM fora do SISU…</div>';

  try {
    const [{ simularEnemForaSisu }, pack] = await Promise.all([
      loadEngine("enem-proprio"),
      ensureEnemProprioCatalog(app),
    ]);
    if (isStale()) return;

    const res = simularEnemForaSisu(
      {
        edicoes_enem: edicoes,
        escola_publica_integral: Boolean(document.getElementById("ep-escola-publica")?.checked),
        autodeclarado_ppi: Boolean(document.getElementById("ep-ppi")?.checked),
        pessoa_com_deficiencia: Boolean(document.getElementById("ep-pcd")?.checked),
        pessoa_trans: Boolean(document.getElementById("ep-trans")?.checked),
        instituicao: document.getElementById("ep-instituicao")?.value || "TODAS",
        grande_area: document.getElementById("ep-grande-area")?.value || "",
        curso_busca: cursoBusca,
        campus_busca: campusBusca,
        somente_elegiveis: Boolean(document.getElementById("ep-somente-elegiveis")?.checked),
        limite: Number(document.getElementById("ep-limite")?.value || 40),
      },
      pack.decoded,
      { catalogoSha256: pack.sha256 },
    );

    const ativas = res.instituicoes.filter((i) => i.status_catalogo === "ativo");
    const guias = res.instituicoes.filter((i) => i.status_catalogo === "guia_extensivel");

    const instCardsHtml = ativas
      .map((inst) => {
        const badgeCls = inst.elegivel_modalidade ? "badge-green" : "badge-red";
        const badgeTxt = inst.elegivel_modalidade
          ? `Elegível: ${inst.modalidades_elegiveis.join(", ")}`
          : "Sem modalidade elegível";
        const prazo =
          inst.inscricoes_inicio && inst.inscricoes_fim
            ? `${formatDateBr(inst.inscricoes_inicio)} a ${formatDateBr(inst.inscricoes_fim)}`
            : "A confirmar no edital";
        const taxa = inst.taxa_inscricao_brl || "Consultar edital";
        const vagasTxt =
          inst.vagas_total !== null && inst.vagas_total !== undefined
            ? ` · ${inst.vagas_total.toLocaleString("pt-BR")} vagas`
            : "";
        const extraRed = inst.redacao_padronizada
          ? '<span class="badge badge-amber">Redação padronizada COMVEST</span>'
          : "";
        return `
          <div class="offer-item">
            <div class="offer-top">
              <div>
                <strong class="offer-title">${esc(inst.titulo)} (${esc(inst.banca)})</strong>
                <div class="offer-meta">Inscrições: ${esc(prazo)} · Taxa: ${esc(taxa)}${esc(vagasTxt)} · Edições: ${esc(inst.edicoes_aceitas.join("/"))}</div>
              </div>
              ${renderSafeEditalLink(inst.url_oficial)}
            </div>
            <div class="badges-row" style="margin-top:0.4rem">
              <span class="badge ${badgeCls}">${esc(badgeTxt)}</span>
              ${extraRed}
              ${inst.max_opcoes ? `<span class="badge badge-blue">Até ${inst.max_opcoes} opções</span>` : ""}
            </div>
            ${inst.motivo_modalidade ? `<p class="alert-box alert-red" style="margin-top:0.45rem">${esc(inst.motivo_modalidade)}</p>` : ""}
          </div>
        `;
      })
      .join("");

    const ofertasHtml =
      res.ofertas.length > 0
        ? `<div class="offer-list">${res.ofertas
            .map((of) => {
              const statusCls = of.elegivel ? "badge-green" : "badge-red";
              const statusTxt = of.elegivel ? "Elegível" : "Inelegível";
              const notaTxt =
                of.nota_final !== null
                  ? `${of.nota_final} (ENEM ${of.melhor_edicao_ano})`
                  : "Sem edição válida";
              const compEntries = Object.entries(of.comparativo_por_edicao || {})
                .map(([ano, val]) => `ENEM ${ano}: ${val}`)
                .join(" · ");
              const pesosTxt = `LC ${of.pesos.lc} · CH ${of.pesos.ch} · CN ${of.pesos.cn} · MT ${of.pesos.mt} · Red ${of.pesos.red}`;
              const corteBadge =
                of.referencia_corte_ac !== null
                  ? `<span class="badge badge-blue">Corte AC ref.: ${esc(of.referencia_corte_ac)}</span>`
                  : '<span class="badge badge-blue">Corte AC: não divulgado (sem estimativa)</span>';
              const motivosHtml =
                of.motivos_inelegibilidade.length > 0
                  ? `<ul class="doc-list" style="margin-top:0.35rem">${of.motivos_inelegibilidade.map((m) => `<li>${esc(m)}</li>`).join("")}</ul>`
                  : "";
              return `
                <article class="offer-item">
                  <div class="offer-top">
                    <div>
                      <strong class="offer-title">${esc(of.ies_sigla)} — ${esc(of.curso)}</strong>
                      <div class="offer-meta">${esc(of.campus)}${of.unidade ? ` (${esc(of.unidade)})` : ""} · ${esc(of.turno)} · ${esc(of.grande_area)}</div>
                    </div>
                    <span class="badge badge-blue" data-ep-nota>${esc(notaTxt)}</span>
                  </div>
                  <div class="badges-row" style="margin-top:0.35rem">
                    <span class="badge ${statusCls}" data-ep-status>${esc(statusTxt)}</span>
                    <span class="badge badge-blue">Pesos: ${esc(pesosTxt)}</span>
                    ${of.media_simples_sem_pesos !== null ? `<span class="badge badge-blue">Média simples: ${esc(of.media_simples_sem_pesos)}</span>` : ""}
                    ${of.redacao_padronizada ? '<span class="badge badge-amber">Red. bruta (referência)</span>' : ""}
                    ${corteBadge}
                  </div>
                  ${compEntries ? `<div class="offer-meta" style="margin-top:0.25rem">${esc(compEntries)}</div>` : ""}
                  ${motivosHtml}
                </article>
              `;
            })
            .join("")}</div>`
        : '<div class="alert-box alert-blue">Nenhuma oferta encontrada para os filtros selecionados. Experimente ampliar os filtros ou desmarcar "Somente elegíveis".</div>';

    const guiasHtml =
      guias.length > 0
        ? `
          <details class="details-box" style="margin-top:1rem">
            <summary>Guia extensível: outras universidades fora do SISU (${guias.map((g) => esc(g.ies_sigla)).join(", ")})</summary>
            <div class="offer-list" style="margin-top:0.6rem">
              ${guias
                .map(
                  (g) => `
                <div class="offer-item">
                  <div class="offer-top">
                    <div>
                      <strong class="offer-title">${esc(g.titulo)} (${esc(g.banca)} — ${esc(g.uf)})</strong>
                      <div class="offer-meta">${esc(g.notas_normativas)}</div>
                    </div>
                    ${renderSafeEditalLink(g.url_oficial)}
                  </div>
                </div>`,
                )
                .join("")}
            </div>
          </details>
        `
        : "";

    out.innerHTML = `
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Ofertas avaliadas</div><div class="kpi-val">${res.total_ofertas_avaliadas}</div></div>
        <div class="kpi-box"><div class="kpi-label">Elegíveis</div><div class="kpi-val">${res.total_ofertas_elegiveis}</div></div>
        <div class="kpi-box"><div class="kpi-label">Exibidas</div><div class="kpi-val">${res.ofertas.length}</div></div>
        <div class="kpi-box"><div class="kpi-label">Edições</div><div class="kpi-val">${esc(res.edicoes_informadas.join(", "))}</div></div>
      </div>
      ${renderAlerts(res.alertas, "alert-amber")}
      <h3>Panorama dos processos ativos (ciclo 2027)</h3>
      <div class="offer-list">${instCardsHtml}</div>
      <h3 style="margin-top:1rem">Ofertas simuladas</h3>
      ${ofertasHtml}
      ${guiasHtml}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
    if (!isStale()) await app.finalizeResult("enem-proprio", tabSeq);
  } catch (err) {
    if (isStale()) return;
    out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
  }
}

