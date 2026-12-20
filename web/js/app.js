/**
 * Orquestrador principal do PWA offline e privado no navegador do estudante-br.
 * Carrega a casca e os 16 módulos, estado compartilhado e relatório sob demanda.
 */

import { bindHubSearchShortcuts, createCommandPalette, formatShortcutLabel } from "../vendor/ecobr/eco-shell.js";
import { ECO_FONT_KEY, initEcoPrefs } from "../vendor/ecobr/prefs.js";
import { foldText, formatBRL } from "./money.js";
import { loadEngine, loadReportActions, loadShareState, loadSharedState, loadUiChunk, loadUiForSlug, loadWebMcp } from "./app/loaders.js";
import { CHECKLIST_KEY, LEGACY_FONT_SCALE_STORAGE_KEY, LEGACY_THEME_KEY, PRESETS, SHARED_CONTROL_IDS, STORAGE_KEY, TAB_SLUGS, TOOL_META, TRIAGE_GUIDES, checkTextFieldPII, esc, getBasePath, loadJsonStorage, saveJsonStorage } from "./app/meta.js";

const SHARED_STORAGE_KEY = "estudante_br_shared_v1";
const SELF_FINALIZING = new Set(["sisu", "catalogo-tecnico", "escolas", "estudo"]);
const $ = (id) => document.getElementById(id);

const SUBMODES = {
  tec: ["tecMode", ["etec", "cotas", "partiu"], "etec", "data-tec-mode", "active", "tec-group"],
  eja: ["ejaMode", ["certificacao", "rotas"], "certificacao", "data-eja-mode", "active", "eja-group"],
  freq: ["freqMode", ["faltas", "afastamento", "nem"], "faltas", "data-freq-mode", "active", "freq-group"],
  basica: ["basicaMode", ["corte", "aee", "lei15100"], "corte", "data-basica-mode", "active", "basica-group"],
  mat: ["matMode", ["lista", "privada"], "lista", "data-mat-mode", "active", "mat-group"],
  estudo: ["estudoMode", ["simulado", "sm2", "caderno", "criar", "pacotes"], "simulado", "data-estudo-mode", "is-active", null],
};

const SIMPLE_RUNNERS = {
  cotas: "runCotas",
  fies: "runFies",
  bolsas: "runBolsas",
  estagio: "runEstagio",
  aprendiz: "runAprendiz",
  "meia-entrada": "runMeiaEntrada",
  tecnico: "runTecnico",
  "catalogo-tecnico": "runCatalogoTecnico",
  eja: "runEja",
  frequencia: "runFrequencia",
  basica: "runBasica",
  "material-escolar": "runMaterialEscolar",
  redacao: "runRedacao",
};

const DEFAULT_ENEM_EDITIONS = () => [
  { ano: 2026, linguagens: "680", humanas: "690", natureza: "670", matematica: "740", redacao: "880", treineiro: false },
];

function safeDecodeSlug(raw) {
  try {
    return decodeURIComponent(raw || "").trim();
  } catch {
    return "";
  }
}

class EstudanteApp {
  constructor() {
    this.basePath = getBasePath();
    this.paramsData = null;
    this.catalogData = null;
    this.catalogError = null;
    this._catalogPromise = null;
    this.tecnicoCatalog = null;
    this.escolasShards = {};
    this.activeTab = "sisu";
    this.viewMode = "hub";
    this.includeQrOnPrint = true;
    this.activeProfile = "todos";
    this.activeHubGroup = "all";
    this.hubSearchQuery = "";
    this.activeTriage = null;
    this.tecMode = "etec";
    this.ejaMode = "certificacao";
    this.freqMode = "faltas";
    this.basicaMode = "corte";
    this.matMode = "lista";
    this.estudoMode = "simulado";
    this.estudoStore = null;
    this.lastRedacaoResult = null;
    this.lastShareSlug = "sisu";
    this.sisuPinned = { opt1: null, opt2: null };
    this.checklistState = loadJsonStorage(CHECKLIST_KEY, {});
    this.enemEditions = DEFAULT_ENEM_EDITIONS();
    this._enemRendered = false;
    this._estudoEventsBound = false;
    this._modalControlsBound = false;
    this._tabSeq = 0;
  }

  getActiveParams() {
    const comp = $("competencia-select")?.value || this.paramsData.default_competencia;
    return this.paramsData.parametros[comp];
  }

  async init() {
    this.prefs = initEcoPrefs({
      cycle: "tri",
      legacyThemeKey: LEGACY_THEME_KEY,
      legacyFontKey: LEGACY_FONT_SCALE_STORAGE_KEY,
      themeButton: $("btn-theme-toggle"),
      fontDecBtn: $("btn-font-dec"),
      fontResetBtn: $("btn-font-reset"),
      fontIncBtn: $("btn-font-inc"),
    });
    const cmdBtn = $("btn-cmd-palette");
    const sc = formatShortcutLabel();
    if (cmdBtn) {
      cmdBtn.textContent = `Buscar (${sc})`;
      cmdBtn.setAttribute("aria-label", `Buscar ferramenta (${sc})`);
      cmdBtn.setAttribute("title", `Busca rápida (${sc})`);
    }
    this.commandPalette = createCommandPalette({
      items: TAB_SLUGS.map((slug) => ({ id: slug, title: TOOL_META[slug]?.title || slug, category: TOOL_META[slug]?.category || "", keywords: [slug, ...(TOOL_META[slug]?.keywords || [])] })),
      triggerEl: cmdBtn,
      onSelect: (item) => { if (item?.id) void this.selectTab(item.id, true, { scrollTop: true }); },
    });
    this.bindHeaderControls();
    this.bindHubControls();
    this.filterHubCards();
    this.bindTabs();
    this._revealInitialRouteSync();

    try {
      const resp = await fetch(`${this.basePath}data/params.json`);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      this.paramsData = await resp.json();
      const banner = $("catalog-status-badge");
      if (banner) { banner.textContent = "16 ferramentas prontas · Offline"; banner.className = "sr-only"; }
    } catch {
      const banner = $("catalog-status-badge");
      if (banner) { banner.textContent = "Erro ao carregar parâmetros locais"; banner.className = "sr-only"; }
      return;
    }

    this.populateCompetencias();
    this.restoreSavedState();
    const decoded = await this._parseHash(window.location.hash);
    if (decoded?.shared) {
      this.applySharedFragmentState(decoded.slug, decoded.shared);
    } else {
      let hasShared = false;
      try {
        hasShared = Boolean(window.sessionStorage.getItem(SHARED_STORAGE_KEY));
      } catch {
        hasShared = false;
      }
      if (hasShared) {
        try {
          const { applySharedProfileToDoc } = await loadSharedState();
          applySharedProfileToDoc(document);
        } catch {
          // Ignora falha transitória ao restaurar sessão compartilhada.
        }
      }
    }
    this.bindFormEvents();
    await this.activateInitialTab({ runCatalogs: true, scrollTop: false }, decoded);
    this.initWebMcp();
    this.registerServiceWorker();
  }

  populateCompetencias() {
    const sel = $("competencia-select");
    if (!sel || !this.paramsData) return;
    sel.innerHTML = "";
    for (const comp of this.paramsData.competencias_disponiveis) {
      const p = this.paramsData.parametros[comp];
      const opt = document.createElement("option");
      opt.value = comp;
      const sm = formatBRL(p.salario_minimo.mensal);
      opt.textContent = p.meta.provisional ? `${comp} [Provisório · SM ${sm}]` : `${comp} (Vigente · SM ${sm})`;
      if (comp === this.paramsData.default_competencia) opt.selected = true;
      sel.appendChild(opt);
    }
    if (this.paramsData.version) sel.setAttribute("title", `Versão ${this.paramsData.version}`);
  }

  _applySubmode(kind, mode) {
    const [prop, valid, fallback, attr, activeClass, prefix] = SUBMODES[kind];
    const target = valid.includes(mode) ? mode : fallback;
    this[prop] = target;
    document.querySelectorAll(`[${attr}]`).forEach((btn) => {
      const active = btn.getAttribute(attr) === target;
      btn.classList.toggle(activeClass, active);
      btn.setAttribute("aria-pressed", active ? "true" : "false");
    });
    if (prefix) {
      for (const k of valid) {
        const g = $(`${prefix}-${k}`);
        if (g) g.hidden = k !== target;
      }
    }
  }

  setTecMode(mode) { this._applySubmode("tec", mode); }
  setEjaMode(mode) { this._applySubmode("eja", mode); }
  setFreqMode(mode) { this._applySubmode("freq", mode); }
  setBasicaMode(mode) { this._applySubmode("basica", mode); }
  setMatMode(mode) { this._applySubmode("mat", mode); }
  setEstudoMode(mode) { this._applySubmode("estudo", mode); }

  _flashEl(el, text, ms = 2500) {
    if (!el) return;
    el.textContent = text;
    el.hidden = false;
    window.setTimeout(() => { el.hidden = true; }, ms);
  }

  bindHeaderControls() {
    $("competencia-select")?.addEventListener("change", () => {
      this.saveState();
      if (this.viewMode === "tool") void this.runActiveTool();
    });

    $("btn-clear-local")?.addEventListener("click", async () => {
      try {
        for (const k of [STORAGE_KEY, CHECKLIST_KEY, ECO_FONT_KEY, LEGACY_FONT_SCALE_STORAGE_KEY]) {
          window.localStorage.removeItem(k);
        }
      } catch {}
      try { window.sessionStorage.removeItem(SHARED_STORAGE_KEY); } catch {}
      try { const { clearSharedProfile } = await loadSharedState(); clearSharedProfile(); } catch {}
      try { const { wipeEstudoLocalData } = await loadUiChunk("redacao-estudo"); await wipeEstudoLocalData(this); } catch {}
      for (const id of ["redacao-rascunho", "estudo-byo-json"]) { const el = $(id); if (el) el.value = ""; }
      this.prefs?.setFontScale("md", { persist: false });
      this.checklistState = {};
      this.sisuPinned = { opt1: null, opt2: null };
      this.lastRedacaoResult = null;
      this.enemEditions = DEFAULT_ENEM_EDITIONS();
      this._enemRendered = false;
      document.querySelectorAll("form.calc-form").forEach((form) => form.reset());
      this.setTecMode("etec");
      this.setEjaMode("certificacao");
      this.setFreqMode("faltas");
      this.setBasicaMode("corte");
      this.setMatMode("lista");
      this.setEstudoMode("simulado");
      const badge = $("estudo-status-badge");
      if (badge) { badge.textContent = "Dados locais apagados"; badge.className = "badge badge-blue"; }
      if (window.location.hash.includes("&s=")) history.replaceState(null, "", window.location.pathname);
      if (this.viewMode === "tool" && this.paramsData) {
        await this.runActiveTool({ init: this.activeTab === "estudo", updateStatus: this.activeTab === "escolas" });
      }
      this._flashEl($("privacy-feedback"), "Dados locais e perfil de sessão apagados deste navegador.", 4000);
    });
  }

  bindHubControls() {
    const searchInput = $("hub-search");
    const clearSearchBtn = $("btn-clear-search");
    searchInput?.addEventListener("input", () => {
      this.hubSearchQuery = searchInput.value || "";
      this.filterHubCards();
    });
    bindHubSearchShortcuts(searchInput, {
      clearBtn: clearSearchBtn,
      onClear: () => {
        this.hubSearchQuery = "";
        this.filterHubCards();
      },
    });
    $("btn-hub-clear-search")?.addEventListener("click", () => {
      if (searchInput) searchInput.value = "";
      this.hubSearchQuery = "";
      this.activeHubGroup = "all";
      document.querySelectorAll("[data-group-filter]").forEach((btn) => {
        const isAll = btn.getAttribute("data-group-filter") === "all";
        btn.classList.toggle("is-active", isAll);
        btn.setAttribute("aria-pressed", isAll ? "true" : "false");
      });
      this.filterHubCards();
      searchInput?.focus();
    });
    document.querySelectorAll("[data-group-filter]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const group = btn.getAttribute("data-group-filter") || "all";
        this.activeHubGroup = group;
        document.querySelectorAll("[data-group-filter]").forEach((chip) => {
          const active = chip.getAttribute("data-group-filter") === group;
          chip.classList.toggle("is-active", active);
          chip.setAttribute("aria-pressed", active ? "true" : "false");
        });
        this.filterHubCards();
      });
    });
    document.querySelectorAll("[data-triage]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.getAttribute("data-triage");
        const next = this.activeTriage === key ? null : key;
        this.activeTriage = next;
        document.querySelectorAll("[data-triage]").forEach((b) => {
          b.setAttribute("aria-expanded", b.getAttribute("data-triage") === next ? "true" : "false");
        });
        this.renderTriagePanel(next);
      });
    });
    document.querySelectorAll("[data-preset]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.getAttribute("data-preset");
        if (id) void this.applyPreset(id);
      });
    });
    document.querySelectorAll(".hub-card[data-tool]").forEach((card) => {
      card.addEventListener("click", () => {
        const slug = card.getAttribute("data-tool");
        if (slug) void this.selectTab(slug, true, { scrollTop: true });
      });
    });
    $("btn-export-ics")?.addEventListener("click", () => { void this.exportStudentCalendar(); });
  }

  renderTriagePanel(key) {
    const panel = $("hub-triage-panel");
    if (!panel) return;
    const guide = key ? TRIAGE_GUIDES[key] : null;
    if (!guide) {
      panel.hidden = true;
      panel.innerHTML = "";
      return;
    }
    const btns = guide.tools
      .map((t) => `<button type="button" class="btn btn-sm btn-primary" data-open-triage="${esc(t.slug)}">${esc(t.label)}</button>`)
      .join("");
    panel.innerHTML = `<div style="font-size:0.86rem;font-weight:600;color:var(--ink-primary)">${esc(guide.summary)}</div><div class="triage-panel-actions">${btns}</div>`;
    panel.hidden = false;
    panel.querySelectorAll("[data-open-triage]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const slug = btn.getAttribute("data-open-triage");
        if (slug) void this.selectTab(slug, true, { scrollTop: true });
      });
    });
  }

  filterHubCards() {
    const rawQ = foldText(this.hubSearchQuery || "");
    const tokens = rawQ.split(/\s+/).filter(Boolean);
    const gf = this.activeHubGroup || "all";
    const clearBtn = $("btn-clear-search");
    if (clearBtn) clearBtn.hidden = rawQ.length === 0;
    const allCards = [...document.querySelectorAll(".hub-card[data-tool]")];
    const totalCount = allCards.length || 16;
    let visibleCount = 0;
    allCards.forEach((card) => {
      const groupOk = gf === "all" || (card.getAttribute("data-group") || "") === gf;
      const haystack = foldText(`${card.textContent || ""} ${card.getAttribute("data-keywords") || ""}`);
      const textOk = tokens.length === 0 || tokens.every((tok) => haystack.includes(tok));
      const visible = groupOk && textOk;
      card.hidden = !visible;
      if (visible) visibleCount += 1;
    });
    document.querySelectorAll("[data-group-section]").forEach((sec) => {
      sec.hidden = ![...sec.querySelectorAll(".hub-card")].some((c) => !c.hidden);
    });
    const countEl = $("hub-search-count");
    if (countEl) countEl.textContent = `Exibindo ${visibleCount} de ${totalCount} ferramentas`;
    if ($("hub-empty")) $("hub-empty").hidden = visibleCount > 0;
  }

  async applyPreset(presetId) {
    const preset = PRESETS[presetId];
    if (!preset || !this.paramsData) return;
    if (preset.submode) this._applySharedSubmode(preset.slug, preset.submode);
    if (Array.isArray(preset.enemEditions)) {
      this.enemEditions = preset.enemEditions.map((ed) => ({ ...ed }));
      this._enemRendered = false;
    }
    await this._hydrateFields(preset.fields);
    this.saveState();
    await this.selectTab(preset.slug, true, {
      autoLoadEstudoDemo: presetId === "estudo-demo-sm2",
      scrollTop: true,
    });
  }

  isPrunedSubpage() {
    return this.basePath !== "./" && document.querySelectorAll('[role="tabpanel"]').length < TAB_SLUGS.length;
  }

  bindTabs() {
    $("btn-brand-home")?.addEventListener("click", (ev) => {
      if (this.isPrunedSubpage() || !$("hub-view")) return;
      ev.preventDefault();
      this.showHub({ updateHash: true, scrollTop: true });
    });
    $("btn-back-hub")?.addEventListener("click", () => {
      if (this.isPrunedSubpage() || !$("hub-view")) {
        window.location.assign(this.basePath || "../");
        return;
      }
      this.showHub({ updateHash: true, scrollTop: true });
    });
    $("btn-jump-result")?.addEventListener("click", () => {
      $(`${this.activeTab}-result`)?.scrollIntoView?.({ behavior: "smooth", block: "start" });
    });
    const quickSel = $("quick-calc-select");
    quickSel?.addEventListener("change", () => {
      if (quickSel.value) void this.selectTab(quickSel.value, true);
    });
    window.addEventListener("hashchange", () => { void this._handleHashChange(); });
  }

  async _parseHash(rawHash) {
    const h = String(rawHash || "").replace(/^#/, "").trim();
    if (!h) return null;
    if (!h.includes("&s=") && !h.startsWith("s=")) {
      const slug = safeDecodeSlug(h.split("&")[0]);
      return /^[a-z0-9-]+$/.test(slug) ? { slug, shared: null } : null;
    }
    try {
      const { decodeShareFragment } = await loadShareState();
      return decodeShareFragment(rawHash);
    } catch {
      return null;
    }
  }

  async _handleHashChange() {
    for (const id of ["share-modal", "protocol-modal"]) {
      const d = $(id);
      if (d?.open && typeof d.close === "function") d.close();
      else d?.removeAttribute?.("open");
    }
    const decoded = await this._parseHash(window.location.hash);
    if (decoded?.shared) {
      if (this.paramsData) this.applySharedFragmentState(decoded.slug, decoded.shared);
      await this.selectTab(decoded.slug, false);
    } else if (decoded?.slug && TAB_SLUGS.includes(decoded.slug)) {
      await this.selectTab(decoded.slug, false);
    } else if (!window.location.hash && !document.body?.dataset?.initialTab) {
      this.showHub({ updateHash: false, scrollTop: false });
    }
  }

  _revealInitialRouteSync() {
    const h = String(window.location.hash || "").replace(/^#/, "").trim();
    const headSlug = h ? safeDecodeSlug(h.split("&")[0]) : "";
    const bodySlug = document.body?.dataset?.initialTab || "";
    const targetSlug = TAB_SLUGS.includes(headSlug) ? headSlug : TAB_SLUGS.includes(bodySlug) ? bodySlug : null;
    if (targetSlug) void this.selectTab(targetSlug, false, { runCatalogs: false, scrollTop: false });
    else this.showHub({ updateHash: false, scrollTop: false });
  }

  async activateInitialTab(options = {}, decodedOverride = undefined) {
    const decoded = decodedOverride === undefined ? await this._parseHash(window.location.hash) : decodedOverride;
    const bodySlug = document.body?.dataset?.initialTab || "";
    const targetSlug =
      decoded?.slug && TAB_SLUGS.includes(decoded.slug)
        ? decoded.slug
        : TAB_SLUGS.includes(bodySlug)
          ? bodySlug
          : null;
    if (targetSlug) await this.selectTab(targetSlug, false, options);
    else this.showHub({ updateHash: false, scrollTop: false });
  }

  showHub({ updateHash = true, scrollTop = true } = {}) {
    this._tabSeq += 1;
    this.viewMode = "hub";
    document.body?.classList?.toggle("is-tool-mode", false);
    if ($("hub-view")) $("hub-view").hidden = false;
    if ($("active-calc-bar")) $("active-calc-bar").hidden = true;
    if ($("companion-links-slot")) $("companion-links-slot").hidden = true;
    document.querySelectorAll('[role="tabpanel"]').forEach((p) => { p.hidden = true; });
    $("print-dossier-header")?.replaceChildren();
    $("print-dossier-footer")?.replaceChildren();
    if (updateHash && window.location.hash) history.replaceState(null, "", window.location.pathname);
    if (scrollTop) window.scrollTo?.({ top: 0, behavior: "smooth" });
  }

  async runModule(slug, opts = {}) {
    if (!TAB_SLUGS.includes(slug) || !this.paramsData) return;
    const seq = opts.seq ?? this._tabSeq;
    const isStale = () => this._tabSeq !== seq || this.viewMode !== "tool" || this.activeTab !== slug;
    try {
      const mod = await loadUiForSlug(slug);
      if (isStale()) return;
      if (slug === "sisu") {
        if (!this._enemRendered && $("enem-editions-list")) {
          mod.renderEnemEditions(this);
          this._enemRendered = true;
        }
        await mod.runSisu(this);
      } else if (slug === "escolas") {
        if (!opts.forceDownload && opts.updateStatus) {
          await mod.updateEscolasShardStatus(this);
          if (isStale()) return;
        }
        await mod.runEscolas(this, Boolean(opts.forceDownload));
      } else if (slug === "estudo") {
        if (opts.init || opts.autoLoadDemo) await mod.initEstudoView(this, Boolean(opts.autoLoadDemo));
        else await mod.renderEstudo(this);
      } else if (SIMPLE_RUNNERS[slug]) {
        await mod[SIMPLE_RUNNERS[slug]](this);
      }
      if (!SELF_FINALIZING.has(slug) && !isStale()) {
        await this.finalizeResult(slug, seq);
      }
    } catch (err) {
      if (isStale()) return;
      const out = $(`${slug}-result`);
      if (out) out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
    }
  }

  runActiveTool(opts = {}) {
    if (this.viewMode !== "tool" || !this.paramsData) return Promise.resolve();
    return this.runModule(this.activeTab, opts);
  }

  async selectTab(slug, updateHash, opts = {}) {
    if (!TAB_SLUGS.includes(slug)) return;
    if (!$(`panel-${slug}`)) {
      const targetHash = updateHash ? `#${slug}` : window.location.hash || "";
      if (typeof navigator !== "undefined" && navigator.onLine === false) {
        window.location.assign(`${this.basePath}${targetHash || `#${slug}`}`);
      } else {
        window.location.assign(`${this.basePath}${slug}/${targetHash}`);
      }
      return;
    }

    const seq = ++this._tabSeq;
    const runCatalogs = opts.runCatalogs !== false;
    this.viewMode = "tool";
    this.activeTab = slug;
    document.body?.classList?.toggle("is-tool-mode", true);

    if ($("hub-view")) $("hub-view").hidden = true;
    if ($("active-calc-bar")) $("active-calc-bar").hidden = false;
    const quickSel = $("quick-calc-select");
    if (quickSel) quickSel.value = slug;
    const crumb = $("active-calc-breadcrumb");
    if (crumb) {
      const meta = TOOL_META[slug];
      crumb.textContent = meta ? `${meta.category} › ${meta.title}` : slug;
    }
    document.querySelectorAll('[role="tabpanel"]').forEach((panel) => {
      panel.hidden = panel.id !== `panel-${slug}`;
    });

    if (updateHash && window.location.hash !== `#${slug}`) history.replaceState(null, "", `#${slug}`);
    if (opts.scrollTop) window.scrollTo?.({ top: 0, behavior: "smooth" });

    if (runCatalogs && this.paramsData) {
      await this.runModule(slug, {
        init: slug === "estudo",
        autoLoadDemo: Boolean(opts.autoLoadEstudoDemo),
        updateStatus: slug === "escolas",
        seq,
      });
      if (this._tabSeq !== seq || this.activeTab !== slug) return;
    }
  }

  registerServiceWorker() {
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker
        .register(`${this.basePath}sw.js`, { scope: this.basePath, updateViaCache: "none" })
        .catch(() => {});
    }
  }

  _applySharedSubmode(slug, submode) {
    if (slug === "tecnico") this.setTecMode(submode === "partiu_if" ? "partiu" : submode);
    else if (slug === "eja") this.setEjaMode(submode);
    else if (slug === "frequencia") this.setFreqMode(submode === "novo_em" ? "nem" : submode);
    else if (slug === "basica") this.setBasicaMode(submode);
    else if (slug === "material-escolar") this.setMatMode(submode === "privada" ? "privada" : "lista");
    else if (slug === "estudo") this.setEstudoMode(submode);
  }

  async _hydrateFields(fields) {
    if (!fields || typeof fields !== "object") return;
    let syncControl = null;
    try {
      ({ syncControlToShared: syncControl } = await loadSharedState());
    } catch {
      syncControl = null;
    }
    for (const [id, val] of Object.entries(fields)) {
      const el = $(id);
      if (!el) continue;
      if (el.type === "checkbox") el.checked = Boolean(val);
      else el.value = String(val);
      if (syncControl) syncControl(document, id, el.type === "checkbox" ? el.checked : el.value);
    }
  }

  applySharedFragmentState(slug, shared) {
    if (!shared || typeof shared !== "object") return;
    if (shared.competencia) {
      const compSel = $("competencia-select");
      if (compSel && this.paramsData?.parametros?.[shared.competencia]) compSel.value = shared.competencia;
    }
    if (shared.submode) this._applySharedSubmode(slug, shared.submode);
    if (Array.isArray(shared.enemEditions) && shared.enemEditions.length > 0) {
      this.enemEditions = shared.enemEditions.slice(0, 3);
      this._enemRendered = false;
    }
    if (shared.fields && typeof shared.fields === "object") {
      for (const [id, val] of Object.entries(shared.fields)) {
        const el = $(id);
        if (!el || el.getAttribute("data-no-persist") === "true" || el.dataset?.noPersist === "true") continue;
        if (el.type === "checkbox") el.checked = Boolean(val);
        else el.value = String(val);
      }
    }
  }

  restoreSavedState() {
    const saved = loadJsonStorage(STORAGE_KEY, null);
    if (!saved || typeof saved !== "object") return;
    if (saved.competencia) {
      const compSel = $("competencia-select");
      if (compSel && this.paramsData.parametros[saved.competencia]) compSel.value = saved.competencia;
    }
    if (Array.isArray(saved.enemEditions) && saved.enemEditions.length > 0) {
      this.enemEditions = saved.enemEditions.slice(0, 3);
      this._enemRendered = false;
    }
    if (saved.fields && typeof saved.fields === "object") {
      for (const [id, val] of Object.entries(saved.fields)) {
        const el = $(id);
        if (!el || el.getAttribute("data-no-persist") === "true" || el.dataset?.noPersist === "true") continue;
        if (el.type === "checkbox") el.checked = Boolean(val);
        else el.value = String(val);
      }
    }
    if (saved.tecMode) this.setTecMode(saved.tecMode);
    if (saved.ejaMode) this.setEjaMode(saved.ejaMode);
    if (saved.freqMode) this.setFreqMode(saved.freqMode);
    if (saved.basicaMode) this.setBasicaMode(saved.basicaMode);
    if (saved.matMode) this.setMatMode(saved.matMode);
    if (saved.estudoMode) this.setEstudoMode(saved.estudoMode);
    if (saved.sisuPinned && typeof saved.sisuPinned === "object") {
      this.sisuPinned = { opt1: saved.sisuPinned.opt1 || null, opt2: saved.sisuPinned.opt2 || null };
    }
  }

  saveState() {
    const prev = loadJsonStorage(STORAGE_KEY, null);
    const fields = prev?.fields && typeof prev.fields === "object" && !Array.isArray(prev.fields) ? { ...prev.fields } : {};
    const textValues = [];
    for (const el of document.querySelectorAll("form.calc-form input[id], form.calc-form select[id], form.calc-form textarea[id]")) {
      if (el.closest("#enem-editions-list")) continue;
      if (el.getAttribute("data-no-persist") === "true" || el.dataset?.noPersist === "true") continue;
      if (el.type === "checkbox") {
        fields[el.id] = el.checked;
      } else {
        fields[el.id] = el.value;
        if (el.type === "text" || el.type === "search" || el.tagName === "TEXTAREA") textValues.push([el.id, el.value]);
      }
    }
    if (checkTextFieldPII(textValues)) return;
    saveJsonStorage(STORAGE_KEY, {
      competencia: $("competencia-select")?.value,
      tecMode: this.tecMode,
      ejaMode: this.ejaMode,
      freqMode: this.freqMode,
      basicaMode: this.basicaMode,
      matMode: this.matMode,
      estudoMode: this.estudoMode,
      sisuPinned: this.sisuPinned,
      enemEditions: this.enemEditions,
      fields,
    });
  }

  bindFormEvents() {
    $("btn-add-enem")?.addEventListener("click", async () => {
      const used = new Set(this.enemEditions.map((e) => Number(e.ano)));
      const nextYear = [2026, 2025, 2024].find((y) => !used.has(y));
      if (!nextYear || this.enemEditions.length >= 3) return;
      const last = this.enemEditions[this.enemEditions.length - 1];
      this.enemEditions.push({ ...last, ano: nextYear, treineiro: false });
      const mod = await loadUiChunk("acesso-superior");
      mod.renderEnemEditions(this);
      this._enemRendered = true;
      this.saveState();
      if (this.catalogData) await mod.runSisu(this);
    });

    const syncEv = async (ev) => {
      const t = ev?.target;
      if (!t || !t.id || t.closest?.("#enem-editions-list") || !SHARED_CONTROL_IDS.has(t.id)) {
        return [];
      }
      try {
        const { syncControlToShared } = await loadSharedState();
        return syncControlToShared(document, t.id, t.type === "checkbox" ? t.checked : t.value);
      } catch {
        return [];
      }
    };

    const wireForm = (slug, extra) => {
      const form = $(`form-${slug}`);
      if (!form) return;
      const run = async (ev) => {
        if (ev.type !== "submit" && ev.target?.closest?.("#enem-editions-list")) return;
        await syncEv(ev);
        this.saveState();
        await this.runModule(slug);
        if (extra) await extra();
      };
      form.addEventListener("submit", (ev) => { ev.preventDefault(); void run(ev); });
      form.addEventListener("input", (ev) => { void run(ev); });
      form.addEventListener("change", (ev) => { void run(ev); });
    };

    wireForm("cotas", async () => {
      if ($("sisu-usar-cotas-aba")?.checked && this.catalogData) {
        const mod = await loadUiChunk("acesso-superior");
        await mod.runSisu(this);
      }
    });
    ["sisu", "fies", "bolsas", "estagio", "aprendiz", "meia-entrada", "tecnico", "eja", "frequencia", "basica", "material-escolar", "catalogo-tecnico", "redacao"].forEach((s) => wireForm(s));

    const formEscolas = $("form-escolas");
    if (formEscolas) {
      const runEsc = async (ev, forceDownload, updateStatus = false) => {
        await syncEv(ev);
        this.saveState();
        await this.runModule("escolas", { forceDownload, updateStatus });
      };
      formEscolas.addEventListener("submit", (ev) => { ev.preventDefault(); void runEsc(ev, true, false); });
      formEscolas.addEventListener("input", (ev) => { void runEsc(ev, false, false); });
      formEscolas.addEventListener("change", (ev) => {
        void runEsc(ev, false, ev?.target?.id === "esc-uf");
      });
    }
    $("btn-esc-load")?.addEventListener("click", () => { void this.runModule("escolas", { forceDownload: true }); });

    for (const [attr, fn, slug] of [
      ["data-tec-mode", "setTecMode", "tecnico"],
      ["data-eja-mode", "setEjaMode", "eja"],
      ["data-freq-mode", "setFreqMode", "frequencia"],
      ["data-basica-mode", "setBasicaMode", "basica"],
      ["data-mat-mode", "setMatMode", "material-escolar"],
    ]) {
      document.querySelectorAll(`[${attr}]`).forEach((btn) => {
        btn.addEventListener("click", () => {
          this[fn](btn.getAttribute(attr));
          this.saveState();
          void this.runModule(slug);
        });
      });
    }

    $("btn-redacao-limpar-rascunho")?.addEventListener("click", () => {
      const draft = $("redacao-rascunho");
      if (draft) draft.value = "";
      void this.runModule("redacao");
    });
  }

  getActiveSubmode(slug) {
    if (slug === "tecnico") return this.tecMode === "partiu" ? "partiu_if" : this.tecMode;
    if (slug === "eja") return this.ejaMode;
    if (slug === "frequencia") return this.freqMode === "nem" ? "novo_em" : this.freqMode;
    if (slug === "basica") return this.basicaMode;
    if (slug === "material-escolar") return this.matMode;
    if (slug === "estudo") return this.estudoMode;
    return null;
  }

  collectCurrentToolFields(slug) {
    const panel = $(`panel-${slug}`);
    const fields = {};
    if (!panel) return { fields, enemEditions: null };
    for (const el of panel.querySelectorAll("form.calc-form input[id], form.calc-form select[id], form.calc-form textarea[id]")) {
      if (el.closest("#enem-editions-list")) continue;
      if (el.getAttribute("data-no-persist") === "true" || el.dataset?.noPersist === "true") continue;
      if (el.type === "checkbox") {
        if (el.checked) fields[el.id] = true;
      } else if (el.value !== "") {
        fields[el.id] = el.value;
      }
    }
    return { fields, enemEditions: slug === "sisu" ? this.enemEditions : null };
  }

  async copyText(text) {
    const clean = String(text || "");
    if (!clean) return false;
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        await navigator.clipboard.writeText(clean);
        return true;
      }
    } catch {
      // Fallback below
    }
    try {
      const ta = document.createElement("textarea");
      ta.value = clean;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      return ok;
    } catch {
      return false;
    }
  }

  async buildCurrentShareUrl(slug) { return (await loadReportActions()).buildCurrentShareUrl(this, slug); }
  async exportStudentCalendar() { return (await loadReportActions()).exportStudentCalendar(this); }
  async finalizeResult(slug, seq = this._tabSeq) { return (await loadReportActions()).finalizeResult(this, slug, seq); }
  async syncPrintDossier(slug, seq = this._tabSeq) { return (await loadReportActions()).syncPrintDossier(this, slug, seq); }
  async renderCompanionStrip(slug, seq = this._tabSeq) { return (await loadReportActions()).renderCompanionStrip(this, slug, seq); }
  async openShareModal(slug) { return (await loadReportActions()).openShareModal(this, slug); }
  async exportShareCard(format = "square") { return (await loadReportActions()).exportShareCard(this, format); }
  async openProtocolModal(slug) { return (await loadReportActions()).openProtocolModal(this, slug); }

  initWebMcp() {
    const mc =
      (typeof document !== "undefined" && document.modelContext) ||
      (typeof navigator !== "undefined" && navigator.modelContext) ||
      null;
    if (!mc || typeof mc.registerTool !== "function") return;
    void loadWebMcp()
      .then(({ registerEstudanteWebMcp }) =>
        registerEstudanteWebMcp(
          {
            get paramsData() { return appRef.paramsData; },
            get catalogData() { return appRef.catalogData; },
            get tecnicoCatalogData() { return appRef.tecnicoCatalog; },
            ensureSisuCatalog: async () => (await loadUiChunk("acesso-superior")).ensureSisuCatalog(this),
            ensureTecnicoCatalog: async () => (await loadUiChunk("tecnico-eja")).ensureTecnicoCatalog(this),
            ensureEscolasUf: async (uf) => {
              const ufCode = String(uf || "").toUpperCase();
              if (this.escolasShards?.[ufCode]) return this.escolasShards[ufCode];
              const manifest = this.paramsData?.escolas_manifest;
              if (!manifest?.ufs?.[ufCode]) return null;
              const { loadEscolasUf } = await loadEngine("escolas");
              this.escolasShards[ufCode] = await loadEscolasUf(ufCode, manifest, { baseUrl: `${this.basePath}data/escolas` });
              return this.escolasShards[ufCode];
            },
          },
          { modelContext: mc },
        ),
      )
      .catch(() => {});
  }
}

let appRef = null;
document.addEventListener("DOMContentLoaded", () => {
  const app = new EstudanteApp();
  appRef = app;
  app.init();
});
