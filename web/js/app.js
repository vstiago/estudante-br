/** Orquestrador PWA offline do estudante-br (28 módulos sob demanda). */

import { bindHubSearchShortcuts, createCommandPalette, formatShortcutLabel } from "../vendor/ecobr/eco-shell.js";
import { initEcoPrefs } from "../vendor/ecobr/prefs.js";
import { SIMPLE_RUNNERS, loadEngine, loadHubPresets, loadReportActions, loadShareState, loadSharedState, loadStateForms, loadUiChunk, loadUiForSlug, loadWebMcp } from "./app/loaders.js";
import { CHECKLIST_KEY, LEGACY_FONT_SCALE_STORAGE_KEY, LEGACY_THEME_KEY, TAB_SLUGS, TOOL_META, esc, foldText, formatBrlShort, getBasePath, loadJsonStorage, syncHubFilterCounts } from "./app/meta.js";

const SHARED_STORAGE_KEY = "estudante_br_shared_v1";
const SELF_FINALIZING = new Set(["sisu", "enem-proprio", "catalogo-tecnico", "escolas", "estudo"]);
const $ = (id) => document.getElementById(id);

const SUBMODES = {
  tec: ["tecMode", ["etec", "cotas", "partiu"], "etec", "data-tec-mode", "active", "tec-group"],
  eja: ["ejaMode", ["certificacao", "rotas"], "certificacao", "data-eja-mode", "active", "eja-group"],
  freq: ["freqMode", ["faltas", "afastamento", "nem"], "faltas", "data-freq-mode", "active", "freq-group"],
  basica: ["basicaMode", ["corte", "aee", "lei15100"], "corte", "data-basica-mode", "active", "basica-group"],
  mat: ["matMode", ["lista", "privada"], "lista", "data-mat-mode", "active", "mat-group"],
  estudo: ["estudoMode", ["simulado", "sm2", "caderno", "criar", "pacotes"], "simulado", "data-estudo-mode", "is-active", null],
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
    this.enemProprioCatalog = null;
    this._enemProprioPromise = null;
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
    this._stateForms = null;
  }

  _defaultEnemEditions() {
    return DEFAULT_ENEM_EDITIONS();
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
    syncHubFilterCounts();
    this.filterHubCards();
    this.bindTabs();
    this._revealInitialRouteSync();

    try {
      const [resp, sfMod] = await Promise.all([
        fetch(`${this.basePath}data/params.json`),
        loadStateForms(),
      ]);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      this.paramsData = await resp.json();
      this._stateForms = sfMod;
      const banner = $("catalog-status-badge");
      if (banner) { banner.textContent = "28 ferramentas prontas · Offline"; banner.className = "sr-only"; }
    } catch {
      const banner = $("catalog-status-badge");
      if (banner) { banner.textContent = "Erro ao carregar parâmetros locais"; banner.className = "sr-only"; }
      return;
    }

    this.populateCompetencias();
    this.restoreSavedState();
    const decoded = await this._parseHash(window.location.hash);
    if (decoded?.shared) {
      await this.applySharedFragmentState(decoded.slug, decoded.shared);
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
      const sm = formatBrlShort(p.salario_minimo.mensal);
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
      const sf = this._stateForms || (await loadStateForms());
      this._stateForms = sf;
      await sf.clearLocalData(this);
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

  async renderTriagePanel(key) {
    const mod = await loadHubPresets();
    mod.renderTriagePanel(this, key);
  }

  filterHubCards() {
    const rawQ = foldText(this.hubSearchQuery || "");
    const tokens = rawQ.split(/\s+/).filter(Boolean);
    const gf = this.activeHubGroup || "all";
    const clearBtn = $("btn-clear-search");
    if (clearBtn) clearBtn.hidden = rawQ.length === 0;
    const allCards = [...document.querySelectorAll(".hub-card[data-tool]")];
    const totalCount = allCards.length;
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
    const mod = await loadHubPresets();
    await mod.applyPreset(this, presetId);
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
      if (this.paramsData) await this.applySharedFragmentState(decoded.slug, decoded.shared);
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
    this._stateForms?.applySharedSubmode(this, slug, submode);
  }
  async _hydrateFields(fields) {
    const sf = this._stateForms || (await loadStateForms());
    this._stateForms = sf;
    return sf.hydrateFields(fields);
  }
  async applySharedFragmentState(slug, shared) {
    const sf = this._stateForms || (await loadStateForms());
    this._stateForms = sf;
    return sf.applySharedFragmentState(this, slug, shared);
  }
  restoreSavedState() {
    this._stateForms?.restoreSavedState(this);
  }
  saveState() {
    this._stateForms?.saveState(this);
  }
  bindFormEvents() {
    this._stateForms?.bindFormEvents(this);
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
    return this._stateForms ? this._stateForms.collectCurrentToolFields(this, slug) : { fields: {}, enemEditions: null };
  }
  async copyText(text) {
    const sf = this._stateForms || (await loadStateForms());
    this._stateForms = sf;
    return sf.copyText(text);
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
            get enemProprioCatalogData() { return appRef.enemProprioCatalog; },
            get tecnicoCatalogData() { return appRef.tecnicoCatalog; },
            ensureSisuCatalog: async () => (await loadUiChunk("acesso-superior")).ensureSisuCatalog(this),
            ensureEnemProprioCatalog: async () => (await loadUiChunk("acesso-superior")).ensureEnemProprioCatalog(this),
            ensureTecnicoCatalog: async () => (await loadUiChunk("tecnico-eja")).ensureTecnicoCatalog(this),
            ensureEnemTriCurvas: async () => (await loadEngine("tri-cronograma")).loadEnemTriCurvas(`${this.basePath}data/enem-tri-curvas.json.gz`),
            ensureEnemPercentis: async () => (await loadEngine("enem-percentis")).loadEnemPercentis(`${this.basePath}data/enem-percentis.json.gz`),
            ensureEnemItens: async () => (await loadEngine("tri-autopsia")).loadEnemItens(`${this.basePath}data/enem-itens-2023-2025.json.gz`),
            ensureEnemCadernos: async () => (await loadEngine("tri-autopsia")).loadEnemCadernos(`${this.basePath}data/enem-cadernos-2023-2025.json.gz`),
            ensureEnemHabilidades: async () => (await loadEngine("tri-habilidades")).loadEnemHabilidades(`${this.basePath}data/enem-habilidades.json.gz`),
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
