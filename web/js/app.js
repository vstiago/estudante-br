/**
 * Orquestrador principal do PWA 100% Offline e Zero-PII do estudante-br.
 * Conecta as 7 calculadoras ES modules, WAI-ARIA tabs, guarda Zero-PII e armazenamento local.
 */

import { calcularDireitosAprendiz } from "./aprendiz.js";
import { verificarPnaesEAcumuloBolsas } from "./bolsas.js";
import { classificarCotasSisu } from "./cotas.js";
import { calcularDireitosEstagio } from "./estagio.js";
import { simularFiesFinanceiro } from "./fies.js";
import { consultarMeiaEntradaEPasseLivre } from "./meia-entrada.js";
import { detectPII, formatBRL } from "./money.js";
import { loadSisuCatalog, simularSisuMultiEnem } from "./sisu-simulador.js";

const STORAGE_KEY = "estudante_br_state_v1";
const CHECKLIST_KEY = "estudante_br_checklist_v1";
const THEME_KEY = "estudante_br_theme_v1";

const TAB_SLUGS = ["sisu", "cotas", "fies", "bolsas", "estagio", "aprendiz", "meia-entrada"];

const SITUACAO_LABELS = {
  acima_do_corte: ["Acima do corte", "badge-green"],
  proximo_ao_corte: ["Próximo (<= 15)", "badge-amber"],
  abaixo_do_corte: ["Abaixo do corte", "badge-red"],
  sem_corte_historico: ["Sem corte", "badge-blue"],
  inelegivel_minimo: ["Abaixo mínimo", "badge-red"],
};

const PAE_LABELS = {
  prioridade_maxima: ["Prioridade Máxima (<= 0,5 SM)", "badge-green"],
  prioridade: ["Prioridade PAE/PNAES", "badge-green"],
  sem_prioridade_renda: ["Sem prioridade por renda (> 1 SM)", "badge-amber"],
  nao_se_aplica_privada: ["IES privada (ver ProUni/IES)", "badge-blue"],
};

const ACUMULO_LABELS = {
  permitido: ["Permitido", "badge-green"],
  permitido_com_condicao: ["Permitido com condição", "badge-amber"],
  proibido: ["Proibido", "badge-red"],
  programa_encerrado: ["Programa encerrado", "badge-blue"],
};

const BOLSAS_LABELS = {
  pbp: "Bolsa Permanência (PBP MEC)",
  auxilio_pnaes: "Auxílio PNAES / PAE",
  pibic: "PIBIC / IC (CNPq)",
  pibid: "PIBID (CAPES)",
  residencia_pedagogica: "Residência Pedagógica",
  pe_de_meia_licenciaturas: "Pé-de-Meia Licenciaturas",
  capes_pos: "CAPES Pós-Graduação",
  estagio: "Estágio Remunerado",
  clt_geral: "Emprego CLT (fora da IES)",
  clt_ies_ou_escola_parceira: "CLT na IES/Escola Parceira",
};

function esc(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function getBasePath() {
  return document.body?.dataset?.basePath || "./";
}

function loadJsonStorage(key, fallback) {
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

function saveJsonStorage(key, val) {
  try {
    window.localStorage.setItem(key, JSON.stringify(val));
  } catch {
    // Ignora falha de quota/modo privado
  }
}

function renderCitations(citations, aviso) {
  const items = (citations || [])
    .map((c) => {
      const link = c.url_oficial
        ? ` — <a href="${esc(c.url_oficial)}" target="_blank" rel="noopener">Fonte oficial ↗</a>`
        : "";
      return `<li><strong>${esc(c.norma)}</strong> (${esc(c.dispositivo)})${link}${c.resumo ? `<br /><span>${esc(c.resumo)}</span>` : ""}</li>`;
    })
    .join("");
  return `
    <details class="legal-drawer">
      <summary>Base legal e fontes oficiais (${(citations || []).length})</summary>
      <ul class="citation-list">${items}</ul>
    </details>
    <p class="disclaimer">${esc(aviso)}</p>
  `;
}

function renderAlerts(alertas, type = "alert-amber") {
  return (alertas || [])
    .map((msg) => `<div class="alert-box ${type}">${esc(msg)}</div>`)
    .join("");
}

function checkTextFieldPII(fields) {
  for (const [label, value] of fields) {
    if (!value) continue;
    const hits = detectPII(value);
    if (hits.length > 0) {
      return `Possível dado pessoal (${hits.join(", ")}) detectado em "${label}" e bloqueado pela política Zero-PII.`;
    }
  }
  return null;
}

class EstudanteApp {
  constructor() {
    this.basePath = getBasePath();
    this.paramsData = null;
    this.catalogData = null;
    this.catalogError = null;
    this.activeTab = "sisu";
    this.checklistState = loadJsonStorage(CHECKLIST_KEY, {});
    this.enemEditions = [
      { ano: 2026, linguagens: "680", humanas: "690", natureza: "670", matematica: "740", redacao: "880", treineiro: false },
    ];
  }

  getActiveParams() {
    const sel = document.getElementById("competencia-select");
    const comp = sel?.value || this.paramsData.default_competencia;
    return this.paramsData.parametros[comp];
  }

  async init() {
    this.initTheme();
    this.bindHeaderControls();
    this.bindTabs();
    this.activateInitialTab();

    try {
      const resp = await fetch(`${this.basePath}data/params.json`);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      this.paramsData = await resp.json();
    } catch (err) {
      const banner = document.getElementById("catalog-status-badge");
      if (banner) {
        banner.textContent = "Erro ao carregar parâmetros locais";
        banner.className = "badge badge-red";
      }
      return;
    }

    this.populateCompetencias();
    this.restoreSavedState();
    this.renderEnemEditions();
    this.bindFormEvents();
    this.activateInitialTab();
    this.runAllNonCatalogCalculators();
    this.preloadCatalog();
    this.registerServiceWorker();
  }

  initTheme() {
    const saved = loadJsonStorage(THEME_KEY, "auto");
    this.applyTheme(saved);
    const btn = document.getElementById("btn-theme-toggle");
    btn?.addEventListener("click", () => {
      const cur = document.documentElement.getAttribute("data-theme") || "auto";
      const next = cur === "auto" ? "dark" : cur === "dark" ? "light" : "auto";
      this.applyTheme(next);
      saveJsonStorage(THEME_KEY, next);
    });
  }

  applyTheme(mode) {
    const btn = document.getElementById("btn-theme-toggle");
    if (mode === "light" || mode === "dark") {
      document.documentElement.setAttribute("data-theme", mode);
    } else {
      document.documentElement.removeAttribute("data-theme");
    }
    if (btn) {
      const labels = { auto: "Tema: Auto", dark: "Tema: Escuro", light: "Tema: Claro" };
      btn.textContent = labels[mode] || "Tema: Auto";
    }
  }

  populateCompetencias() {
    const sel = document.getElementById("competencia-select");
    const badge = document.getElementById("active-version-badge");
    if (!sel || !this.paramsData) return;

    sel.innerHTML = "";
    for (const comp of this.paramsData.competencias_disponiveis) {
      const p = this.paramsData.parametros[comp];
      const opt = document.createElement("option");
      opt.value = comp;
      const sm = formatBRL(p.salario_minimo.mensal);
      opt.textContent = p.meta.provisional
        ? `${comp} [Provisório · SM ${sm}]`
        : `${comp} (Vigente · SM ${sm})`;
      if (comp === this.paramsData.default_competencia) opt.selected = true;
      sel.appendChild(opt);
    }
    this.updateVersionBadge();
    if (badge && this.paramsData.version) {
      badge.setAttribute("title", `Versão ${this.paramsData.version}`);
    }
  }

  updateVersionBadge() {
    const badge = document.getElementById("active-version-badge");
    if (!badge || !this.paramsData) return;
    const p = this.getActiveParams();
    badge.textContent = p.meta.provisional
      ? `${p.meta.competencia} (Provisório · SM ${formatBRL(p.salario_minimo.mensal)})`
      : `${p.meta.competencia} · SM ${formatBRL(p.salario_minimo.mensal)}`;
    badge.className = p.meta.provisional ? "badge badge-amber" : "badge badge-blue";
  }

  bindHeaderControls() {
    document.getElementById("competencia-select")?.addEventListener("change", () => {
      this.updateVersionBadge();
      this.saveState();
      this.runAllNonCatalogCalculators();
      if (this.catalogData) this.runSisu();
    });

    document.getElementById("btn-clear-local")?.addEventListener("click", () => {
      try {
        window.localStorage.removeItem(STORAGE_KEY);
        window.localStorage.removeItem(CHECKLIST_KEY);
      } catch {
        // ignore
      }
      this.checklistState = {};
      this.enemEditions = [
        { ano: 2026, linguagens: "680", humanas: "690", natureza: "670", matematica: "740", redacao: "880", treineiro: false },
      ];
      for (const form of document.querySelectorAll("form.calc-form")) {
        form.reset();
      }
      this.renderEnemEditions();
      this.runAllNonCatalogCalculators();
      if (this.catalogData) this.runSisu();
      const status = document.getElementById("privacy-feedback");
      if (status) {
        status.textContent = "Dados locais apagados deste navegador.";
        status.hidden = false;
        window.setTimeout(() => {
          status.hidden = true;
        }, 4000);
      }
    });
  }

  bindTabs() {
    const tabBtns = [...document.querySelectorAll('[role="tab"]')];
    tabBtns.forEach((btn, idx) => {
      btn.addEventListener("click", () => {
        const slug = btn.getAttribute("data-tab");
        if (slug) this.selectTab(slug, true);
      });
      btn.addEventListener("keydown", (ev) => {
        let nextIdx = null;
        if (ev.key === "ArrowRight") nextIdx = (idx + 1) % tabBtns.length;
        else if (ev.key === "ArrowLeft") nextIdx = (idx - 1 + tabBtns.length) % tabBtns.length;
        else if (ev.key === "Home") nextIdx = 0;
        else if (ev.key === "End") nextIdx = tabBtns.length - 1;
        if (nextIdx !== null) {
          ev.preventDefault();
          const target = tabBtns[nextIdx];
          const slug = target.getAttribute("data-tab");
          target.focus();
          if (slug) this.selectTab(slug, true);
        }
      });
    });

    window.addEventListener("hashchange", () => {
      const slug = window.location.hash.replace(/^#/, "");
      if (TAB_SLUGS.includes(slug)) {
        this.selectTab(slug, false);
      }
    });
  }

  activateInitialTab() {
    const hashSlug = window.location.hash.replace(/^#/, "");
    const bodySlug = document.body?.dataset?.initialTab || "";
    const initial = TAB_SLUGS.includes(hashSlug)
      ? hashSlug
      : TAB_SLUGS.includes(bodySlug)
        ? bodySlug
        : "sisu";
    this.selectTab(initial, false);
  }

  selectTab(slug, updateHash) {
    if (!TAB_SLUGS.includes(slug)) return;
    this.activeTab = slug;
    for (const btn of document.querySelectorAll('[role="tab"]')) {
      const active = btn.getAttribute("data-tab") === slug;
      btn.setAttribute("aria-selected", active ? "true" : "false");
      btn.setAttribute("tabindex", active ? "0" : "-1");
    }
    for (const panel of document.querySelectorAll('[role="tabpanel"]')) {
      panel.hidden = panel.id !== `panel-${slug}`;
    }
    if (updateHash && window.location.hash !== `#${slug}`) {
      history.replaceState(null, "", `#${slug}`);
    }
  }

  async preloadCatalog() {
    const badge = document.getElementById("catalog-status-badge");
    try {
      this.catalogData = await loadSisuCatalog(`${this.basePath}data/sisu-catalog.json.gz`);
      if (badge) {
        badge.textContent = `Catálogo SISU: ${this.catalogData.ofertas.length.toLocaleString("pt-BR")} ofertas · Offline pronto`;
        badge.className = "badge badge-green";
      }
      this.runSisu();
    } catch (err) {
      this.catalogError = err instanceof Error ? err.message : String(err);
      if (badge) {
        badge.textContent = "Falha no catálogo SISU";
        badge.className = "badge badge-red";
      }
      const out = document.getElementById("sisu-result");
      if (out) {
        out.innerHTML = `<div class="alert-box alert-red">${esc(this.catalogError)}</div>`;
      }
    }
  }

  registerServiceWorker() {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker
        .register(`${this.basePath}sw.js`, { scope: this.basePath })
        .catch(() => {});
    }
  }

  restoreSavedState() {
    const saved = loadJsonStorage(STORAGE_KEY, null);
    if (!saved || typeof saved !== "object") return;
    if (saved.competencia) {
      const compSel = document.getElementById("competencia-select");
      if (compSel && this.paramsData.parametros[saved.competencia]) {
        compSel.value = saved.competencia;
        this.updateVersionBadge();
      }
    }
    if (Array.isArray(saved.enemEditions) && saved.enemEditions.length > 0) {
      this.enemEditions = saved.enemEditions.slice(0, 3);
    }
    if (saved.fields && typeof saved.fields === "object") {
      for (const [id, val] of Object.entries(saved.fields)) {
        const el = document.getElementById(id);
        if (!el) continue;
        if (el.type === "checkbox") {
          el.checked = Boolean(val);
        } else {
          el.value = String(val);
        }
      }
    }
  }

  saveState() {
    const fields = {};
    const textValues = [];
    for (const el of document.querySelectorAll("form.calc-form input[id], form.calc-form select[id]")) {
      if (el.closest("#enem-editions-list")) continue;
      if (el.type === "checkbox") {
        fields[el.id] = el.checked;
      } else {
        fields[el.id] = el.value;
        if (el.type === "text" || el.type === "search") {
          textValues.push([el.id, el.value]);
        }
      }
    }
    if (checkTextFieldPII(textValues)) return;
    const comp = document.getElementById("competencia-select")?.value;
    saveJsonStorage(STORAGE_KEY, {
      competencia: comp,
      enemEditions: this.enemEditions,
      fields,
    });
  }

  renderEnemEditions() {
    const container = document.getElementById("enem-editions-list");
    const addBtn = document.getElementById("btn-add-enem");
    if (!container) return;

    const usedYears = new Set(this.enemEditions.map((e) => Number(e.ano)));
    const availableYears = [2026, 2025, 2024].filter((y) => !usedYears.has(y));
    if (addBtn) addBtn.disabled = this.enemEditions.length >= 3 || availableYears.length === 0;

    container.innerHTML = this.enemEditions
      .map((ed, idx) => {
        const yearOpts = [2026, 2025, 2024]
          .filter((y) => y === Number(ed.ano) || !usedYears.has(y))
          .map((y) => `<option value="${y}"${y === Number(ed.ano) ? " selected" : ""}>ENEM ${y}</option>`)
          .join("");
        const removeBtn =
          this.enemEditions.length > 1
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
        if (this.enemEditions.length > 1) {
          this.enemEditions.splice(i, 1);
          this.renderEnemEditions();
          this.saveState();
          if (this.catalogData) this.runSisu();
        }
      });
    });

    container.querySelectorAll("[data-enem-field]").forEach((el) => {
      const handler = () => {
        const i = Number(el.getAttribute("data-idx"));
        const field = el.getAttribute("data-enem-field");
        if (!this.enemEditions[i] || !field) return;
        if (field === "treineiro") {
          this.enemEditions[i].treineiro = el.checked;
        } else if (field === "ano") {
          this.enemEditions[i].ano = Number(el.value);
          this.renderEnemEditions();
        } else {
          this.enemEditions[i][field] = el.value;
        }
        this.saveState();
        if (this.catalogData) this.runSisu();
      };
      el.addEventListener("input", handler);
      el.addEventListener("change", handler);
    });
  }

  bindFormEvents() {
    document.getElementById("btn-add-enem")?.addEventListener("click", () => {
      const used = new Set(this.enemEditions.map((e) => Number(e.ano)));
      const nextYear = [2026, 2025, 2024].find((y) => !used.has(y));
      if (nextYear && this.enemEditions.length < 3) {
        const last = this.enemEditions[this.enemEditions.length - 1];
        this.enemEditions.push({
          ano: nextYear,
          linguagens: last.linguagens,
          humanas: last.humanas,
          natureza: last.natureza,
          matematica: last.matematica,
          redacao: last.redacao,
          treineiro: false,
        });
        this.renderEnemEditions();
        this.saveState();
        if (this.catalogData) this.runSisu();
      }
    });

    const wireForm = (formId, fn) => {
      const form = document.getElementById(formId);
      if (!form) return;
      form.addEventListener("submit", (ev) => {
        ev.preventDefault();
        this.saveState();
        fn();
      });
      form.addEventListener("input", () => {
        this.saveState();
        fn();
      });
      form.addEventListener("change", () => {
        this.saveState();
        fn();
      });
    };

    wireForm("form-sisu", () => this.runSisu());
    wireForm("form-cotas", () => {
      this.runCotas();
      if (document.getElementById("sisu-usar-cotas-aba")?.checked && this.catalogData) {
        this.runSisu();
      }
    });
    wireForm("form-fies", () => this.runFies());
    wireForm("form-bolsas", () => this.runBolsas());
    wireForm("form-estagio", () => this.runEstagio());
    wireForm("form-aprendiz", () => this.runAprendiz());
    wireForm("form-meia-entrada", () => this.runMeiaEntrada());
  }

  runAllNonCatalogCalculators() {
    this.runCotas();
    this.runFies();
    this.runBolsas();
    this.runEstagio();
    this.runAprendiz();
    this.runMeiaEntrada();
  }

  readCotasInput() {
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

  runSisu() {
    const out = document.getElementById("sisu-result");
    if (!out) return;
    if (!this.catalogData) {
      out.innerHTML = `<div class="alert-box alert-blue">Carregando catálogo nacional SISU…</div>`;
      return;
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
      edicoes_enem: this.enemEditions.map((e) => ({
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
      perfil_cotas: useCotasAba ? this.readCotasInput() : null,
      modalidade_codigo: useCotasAba ? null : modCode || null,
      aplicar_bonus_regional: document.getElementById("sisu-bonus")?.checked ?? false,
      somente_elegiveis: document.getElementById("sisu-somente-elegiveis")?.checked ?? false,
      limite: Number(document.getElementById("sisu-limite")?.value || 15),
    };

    try {
      const res = simularSisuMultiEnem(
        entrada,
        this.catalogData,
        this.getActiveParams(),
        this.paramsData.cotas_checklists,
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

          const minAlert = !item.elegivel_minimos
            ? `<div class="alert-box alert-red" style="margin-top:0.5rem">${item.motivos_inelegibilidade.map(esc).join("<br />")}</div>`
            : "";

          const bonusHtml = item.alerta_bonus_regional
            ? `<div class="alert-box alert-amber" style="margin-top:0.5rem">${esc(item.alerta_bonus_regional)}</div>`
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
              const notaEfetiva = m.nota_com_bonus !== null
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

          return `
            <article class="offer-item">
              <div class="offer-top">
                <h3 class="offer-title">${esc(item.ies_sigla)} (${esc(item.uf)}) · ${esc(item.curso)}</h3>
                <div class="badges-row">
                  <span class="badge badge-blue">Melhor ENEM ${item.melhor_edicao_ano}: ${item.nota_ponderada_sem_bonus.toFixed(2)}</span>
                  ${pmHtml}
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
              ${bonusHtml}
            </article>
          `;
        })
        .join("");

      const emptyMsg =
        res.ofertas.length === 0
          ? `<div class="alert-box alert-amber">Nenhuma oferta exibida com os filtros atuais. Experimente ampliar o curso ou limpar a UF.</div>`
          : "";

      out.innerHTML = `
        <div class="kpi-strip">
          <div class="kpi-box"><div class="kpi-label">Ofertas filtradas</div><div class="kpi-val">${res.total_ofertas_filtradas}</div></div>
          <div class="kpi-box"><div class="kpi-label">Edições válidas</div><div class="kpi-val">${res.edicoes_validas.join(", ") || "Nenhuma"}</div></div>
          <div class="kpi-box"><div class="kpi-label">Modalidades avaliadas</div><div class="kpi-val" style="font-size:0.95rem">${esc(res.modalidades_consideradas.join(" -> "))}</div></div>
        </div>
        ${renderAlerts(res.alertas, "alert-amber")}
        ${emptyMsg}
        <div class="offer-list">${cards}</div>
        ${renderCitations(res.citacoes_legais, res.aviso_legal)}
      `;
    } catch (err) {
      out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
    }
  }

  runCotas() {
    const out = document.getElementById("cotas-result");
    if (!out || !this.paramsData) return;
    const res = classificarCotasSisu(
      this.readCotasInput(),
      this.getActiveParams(),
      this.paramsData.cotas_checklists,
    );

    const groupsHtml = res.checklist_documental
      .map((grp, gIdx) => {
        const itemsHtml = grp.itens
          .map((itemText, iIdx) => {
            const key = `ck_${gIdx}_${iIdx}`;
            const checked = Boolean(this.checklistState[key]);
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
        <strong>Cascata de concorrência:</strong> ${esc(res.modalidades_elegiveis_em_cascata.join(" -> "))}<br />
        <span>${esc(res.explicacao_cascata)}</span>
      </div>
      ${
        res.ordem_remanejamento_sugerida.length > 0
          ? `<p style="font-size:0.85rem;color:var(--ink-secondary)"><strong>Remanejamento de ociosas (Port. 704/2025):</strong> ${esc(res.ordem_remanejamento_sugerida.join(" -> "))}</p>`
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
          this.checklistState[k] = ck.checked;
          saveJsonStorage(CHECKLIST_KEY, this.checklistState);
        }
      });
    });
  }

  runFies() {
    const out = document.getElementById("fies-result");
    if (!out || !this.paramsData) return;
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
    const res = simularFiesFinanceiro(entrada, this.getActiveParams());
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
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  }

  runBolsas() {
    const out = document.getElementById("bolsas-result");
    if (!out || !this.paramsData) return;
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

    const res = verificarPnaesEAcumuloBolsas(entrada, this.getActiveParams());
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

  runEstagio() {
    const out = document.getElementById("estagio-result");
    if (!out || !this.paramsData) return;
    const entrada = {
      modalidade: document.getElementById("estagio-modalidade")?.value || "nao_obrigatorio",
      nivel_ensino: document.getElementById("estagio-nivel")?.value || "medio_tecnico_superior",
      horas_dia: document.getElementById("estagio-horas-dia")?.value || "6",
      horas_semana: document.getElementById("estagio-horas-semana")?.value || "30",
      meses_contrato: document.getElementById("estagio-meses")?.value || "12",
      bolsa_mensal: document.getElementById("estagio-bolsa")?.value || "0",
      auxilio_transporte_mensal: document.getElementById("estagio-transporte")?.value || "0",
      pcd: document.getElementById("estagio-pcd")?.checked ?? false,
      possui_matricula_ativa: document.getElementById("estagio-vinculo-ativo")?.checked ?? true,
      possui_tce_assinado_3_partes: document.getElementById("estagio-tce")?.checked ?? true,
      atividades_compativeis_com_curso: document.getElementById("estagio-ppc")?.checked ?? true,
      possui_supervisor_na_area: document.getElementById("estagio-supervisor")?.checked ?? true,
      estagiarios_por_supervisor: document.getElementById("estagio-por-sup")?.value || "1",
      relatorio_semestral_enviado: document.getElementById("estagio-relatorio")?.checked ?? true,
      possui_seguro_acidentes: document.getElementById("estagio-seguro")?.checked ?? true,
      agente_cobrou_taxa_estudante: document.getElementById("estagio-taxa")?.checked ?? false,
    };
    const res = calcularDireitosEstagio(entrada, this.getActiveParams());
    const riscoCls =
      res.risco_vinculo_clt === "alto"
        ? "badge-red"
        : res.risco_vinculo_clt === "moderado"
          ? "badge-amber"
          : "badge-green";
    const sinaisHtml = res.sinais_fraude_clt
      .map(
        (s) =>
          `<div class="alert-box alert-red"><strong>[${esc(s.gravidade.toUpperCase())}] ${esc(s.codigo)}:</strong> ${esc(s.descricao)} <em>(${esc(s.base_legal)})</em></div>`,
      )
      .join("");

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${res.jornada_conforme ? "badge-green" : "badge-red"}">${res.jornada_conforme ? `Jornada regular (até ${res.limite_horas_dia}h/${res.limite_horas_semana}h)` : "Jornada acima do teto"}</span>
        <span class="badge ${riscoCls}">Risco vínculo CLT: ${esc(res.risco_vinculo_clt.toUpperCase())}</span>
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Recesso devido</div><div class="kpi-val">${res.dias_recesso_total_acumulado} dias</div></div>
        <div class="kpi-box"><div class="kpi-label">Valor do recesso (s/ 1/3)</div><div class="kpi-val">${esc(formatBRL(res.valor_recesso_estimado))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Jornada máx. em provas</div><div class="kpi-val">${res.horas_dia_periodo_provas.toFixed(2)}h/dia</div></div>
      </div>
      ${sinaisHtml}
      ${renderAlerts(res.alertas, "alert-blue")}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  }

  runAprendiz() {
    const out = document.getElementById("aprendiz-result");
    if (!out || !this.paramsData) return;
    const entrada = {
      idade: document.getElementById("aprendiz-idade")?.value || "17",
      pcd: document.getElementById("aprendiz-pcd")?.checked ?? false,
      concluiu_ensino_fundamental: document.getElementById("aprendiz-ef")?.checked ?? true,
      horas_dia: document.getElementById("aprendiz-horas-dia")?.value || "6",
      horas_semana: document.getElementById("aprendiz-horas-semana")?.value || "30",
      salario_hora_informado: document.getElementById("aprendiz-sal-hora")?.value || null,
      salario_mensal_informado: document.getElementById("aprendiz-sal-mensal")?.value || null,
      meses_contrato: document.getElementById("aprendiz-meses")?.value || "12",
      familia_recebe_bpc: document.getElementById("aprendiz-bpc")?.checked ?? false,
      familia_recebe_bolsa_familia: document.getElementById("aprendiz-pbf")?.checked ?? false,
    };
    const res = calcularDireitosAprendiz(entrada, this.getActiveParams());

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${res.elegivel ? "badge-green" : "badge-red"}">${res.elegivel ? "Elegível" : "Inelegível"}</span>
        <span class="badge ${res.jornada_conforme ? "badge-green" : "badge-red"}">${res.jornada_conforme ? `Jornada até ${res.limite_horas_dia}h/dia` : "Acima do limite"}</span>
        <span class="badge ${res.salario_conforme ? "badge-green" : "badge-red"}">${res.salario_conforme ? "Piso respeitado" : "Abaixo do piso mínimo"}</span>
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Salário-hora mínimo</div><div class="kpi-val">${esc(formatBRL(res.salario_hora_minimo))}/h</div></div>
        <div class="kpi-box"><div class="kpi-label">Piso mensal (c/ DSR)</div><div class="kpi-val">${esc(formatBRL(res.salario_mensal_piso_estimado))}</div></div>
        <div class="kpi-box"><div class="kpi-label">FGTS 2% / mês</div><div class="kpi-val">${esc(formatBRL(res.fgts_mensal_estimado))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Férias escolares (&lt;18)</div><div class="kpi-val">${res.ferias_coincidentes_escolares_obrigatorio ? "Obrigatório" : "Regra geral"}</div></div>
      </div>
      ${renderAlerts(res.motivos_inelegibilidade, "alert-red")}
      <div class="alert-box alert-green"><strong>BPC/LOAS:</strong> ${esc(res.impacto_bpc)}</div>
      <div class="alert-box alert-amber"><strong>Bolsa Família:</strong> ${esc(res.impacto_bolsa_familia)}</div>
      ${renderAlerts(res.alertas, "alert-blue")}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  }

  runMeiaEntrada() {
    const out = document.getElementById("meia-entrada-result");
    if (!out || !this.paramsData) return;
    const entrada = {
      nivel_ensino: document.getElementById("meia-nivel")?.value || "graduacao",
      modalidade_ensino: document.getElementById("meia-modalidade")?.value || "presencial",
      matricula_ativa: document.getElementById("meia-vinculo-ativo")?.checked ?? true,
      idade: document.getElementById("meia-idade")?.value || "20",
      cadunico_ativo: document.getElementById("meia-cadunico")?.checked ?? false,
      renda_familiar_total_mensal: document.getElementById("meia-renda-total")?.value || null,
      pcd: document.getElementById("meia-pcd")?.checked ?? false,
      uf: document.getElementById("meia-uf")?.value || null,
    };
    const res = consultarMeiaEntradaEPasseLivre(
      entrada,
      this.getActiveParams(),
      this.paramsData.passe_livre_guia,
    );

    const plHtml = res.passe_livre_local
      ? `
        <div class="alert-box alert-green">
          <strong>${esc(res.passe_livre_local.uf)} — ${esc(res.passe_livre_local.programa)}</strong> (${esc(res.passe_livre_local.esfera)})<br />
          <span>${esc(res.passe_livre_local.resumo)}</span><br />
          <small>Critério típico: ${esc(res.passe_livre_local.criterio_tipico)} · <a href="${esc(res.passe_livre_local.url_oficial)}" target="_blank" rel="noopener">${esc(res.passe_livre_local.canal_oficial)} ↗</a></small>
        </div>
      `
      : `<div class="alert-box alert-blue">${esc(res.nota_passe_livre_competencia_local)}</div>`;

    out.innerHTML = `
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">CIE/DNE Estudantil</div><div class="kpi-val">${res.direito_meia_entrada_estudante ? "Elegível" : "Não elegível"}</div></div>
        <div class="kpi-box"><div class="kpi-label">ID Jovem (15–29)</div><div class="kpi-val">${res.direito_meia_entrada_id_jovem ? "Elegível" : "Não elegível"}</div></div>
        <div class="kpi-box"><div class="kpi-label">Validade CIE/DNE</div><div class="kpi-val">${esc(res.validade_cie_dne || "—")}</div></div>
      </div>
      ${plHtml}
      ${renderAlerts(res.alertas, "alert-amber")}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  }
}

document.addEventListener("DOMContentLoaded", () => {
  const app = new EstudanteApp();
  app.init();
});
