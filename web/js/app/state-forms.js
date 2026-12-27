/**
 * Persistência local Zero-PII, hidratação de campos, ligação dos formulários e limpeza de dados.
 * Carregado sob demanda após o boot inicial do Hub.
 */

import { ECO_FONT_KEY } from "../../vendor/ecobr/prefs.js";
import { checkTextFieldPII } from "../money.js";
import { loadSharedState, loadUiChunk } from "./loaders.js";
import {
  CHECKLIST_KEY,
  LEGACY_FONT_SCALE_STORAGE_KEY,
  SHARED_CONTROL_IDS,
  STORAGE_KEY,
  TAB_SLUGS,
  loadJsonStorage,
  saveJsonStorage,
} from "./meta.js";

const SHARED_STORAGE_KEY = "estudante_br_shared_v1";
const SPECIAL_FORMS = new Set(["cotas", "escolas", "estudo"]);
const $ = (id) => document.getElementById(id);

export function applySharedSubmode(app, slug, submode) {
  if (slug === "tecnico") app.setTecMode(submode === "partiu_if" ? "partiu" : submode);
  else if (slug === "eja") app.setEjaMode(submode);
  else if (slug === "frequencia") app.setFreqMode(submode === "novo_em" ? "nem" : submode);
  else if (slug === "basica") app.setBasicaMode(submode);
  else if (slug === "material-escolar") app.setMatMode(submode === "privada" ? "privada" : "lista");
  else if (slug === "estudo") app.setEstudoMode(submode);
}

export async function hydrateFields(fields) {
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

export function applySharedFragmentState(app, slug, shared) {
  if (!shared || typeof shared !== "object") return;
  if (shared.competencia) {
    const compSel = $("competencia-select");
    if (compSel && app.paramsData?.parametros?.[shared.competencia]) compSel.value = shared.competencia;
  }
  if (shared.submode) applySharedSubmode(app, slug, shared.submode);
  if (Array.isArray(shared.enemEditions) && shared.enemEditions.length > 0) {
    app.enemEditions = shared.enemEditions.slice(0, 3);
    app._enemRendered = false;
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

export function restoreSavedState(app) {
  const saved = loadJsonStorage(STORAGE_KEY, null);
  if (!saved || typeof saved !== "object") return;
  if (saved.competencia) {
    const compSel = $("competencia-select");
    if (compSel && app.paramsData?.parametros?.[saved.competencia]) compSel.value = saved.competencia;
  }
  if (Array.isArray(saved.enemEditions) && saved.enemEditions.length > 0) {
    app.enemEditions = saved.enemEditions.slice(0, 3);
    app._enemRendered = false;
  }
  if (saved.fields && typeof saved.fields === "object") {
    for (const [id, val] of Object.entries(saved.fields)) {
      const el = $(id);
      if (!el || el.getAttribute("data-no-persist") === "true" || el.dataset?.noPersist === "true") continue;
      if (el.type === "checkbox") el.checked = Boolean(val);
      else el.value = String(val);
    }
  }
  if (saved.tecMode) app.setTecMode(saved.tecMode);
  if (saved.ejaMode) app.setEjaMode(saved.ejaMode);
  if (saved.freqMode) app.setFreqMode(saved.freqMode);
  if (saved.basicaMode) app.setBasicaMode(saved.basicaMode);
  if (saved.matMode) app.setMatMode(saved.matMode);
  if (saved.estudoMode) app.setEstudoMode(saved.estudoMode);
  if (saved.sisuPinned && typeof saved.sisuPinned === "object") {
    app.sisuPinned = { opt1: saved.sisuPinned.opt1 || null, opt2: saved.sisuPinned.opt2 || null };
  }
}

export function saveState(app) {
  const prev = loadJsonStorage(STORAGE_KEY, null);
  const fields =
    prev?.fields && typeof prev.fields === "object" && !Array.isArray(prev.fields) ? { ...prev.fields } : {};
  const textValues = [];
  for (const el of document.querySelectorAll(
    "form.calc-form input[id], form.calc-form select[id], form.calc-form textarea[id]",
  )) {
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
    tecMode: app.tecMode,
    ejaMode: app.ejaMode,
    freqMode: app.freqMode,
    basicaMode: app.basicaMode,
    matMode: app.matMode,
    estudoMode: app.estudoMode,
    sisuPinned: app.sisuPinned,
    enemEditions: app.enemEditions,
    fields,
  });
}

export function bindFormEvents(app) {
  $("btn-add-enem")?.addEventListener("click", async () => {
    const used = new Set(app.enemEditions.map((e) => Number(e.ano)));
    const nextYear = [2026, 2025, 2024].find((y) => !used.has(y));
    if (!nextYear || app.enemEditions.length >= 3) return;
    const last = app.enemEditions[app.enemEditions.length - 1];
    app.enemEditions.push({ ...last, ano: nextYear, treineiro: false });
    const mod = await loadUiChunk("acesso-superior");
    mod.renderEnemEditions(app);
    app._enemRendered = true;
    saveState(app);
    if (app.catalogData) await mod.runSisu(app);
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
      saveState(app);
      await app.runModule(slug);
      if (extra) await extra();
    };
    form.addEventListener("submit", (ev) => { ev.preventDefault(); void run(ev); });
    form.addEventListener("input", (ev) => { void run(ev); });
    form.addEventListener("change", (ev) => { void run(ev); });
  };

  wireForm("cotas", async () => {
    if ($("sisu-usar-cotas-aba")?.checked && app.catalogData) {
      const mod = await loadUiChunk("acesso-superior");
      await mod.runSisu(app);
    }
  });
  TAB_SLUGS.filter((s) => !SPECIAL_FORMS.has(s)).forEach((s) => wireForm(s));

  const formEscolas = $("form-escolas");
  if (formEscolas) {
    const runEsc = async (ev, forceDownload, updateStatus = false) => {
      await syncEv(ev);
      saveState(app);
      await app.runModule("escolas", { forceDownload, updateStatus });
    };
    formEscolas.addEventListener("submit", (ev) => { ev.preventDefault(); void runEsc(ev, true, false); });
    formEscolas.addEventListener("input", (ev) => { void runEsc(ev, false, false); });
    formEscolas.addEventListener("change", (ev) => {
      void runEsc(ev, false, ev?.target?.id === "esc-uf");
    });
  }
  $("btn-esc-load")?.addEventListener("click", () => { void app.runModule("escolas", { forceDownload: true }); });

  for (const [attr, fn, slug] of [
    ["data-tec-mode", "setTecMode", "tecnico"],
    ["data-eja-mode", "setEjaMode", "eja"],
    ["data-freq-mode", "setFreqMode", "frequencia"],
    ["data-basica-mode", "setBasicaMode", "basica"],
    ["data-mat-mode", "setMatMode", "material-escolar"],
  ]) {
    document.querySelectorAll(`[${attr}]`).forEach((btn) => {
      btn.addEventListener("click", () => {
        app[fn](btn.getAttribute(attr));
        saveState(app);
        void app.runModule(slug);
      });
    });
  }

  $("btn-redacao-limpar-rascunho")?.addEventListener("click", () => {
    const draft = $("redacao-rascunho");
    if (draft) draft.value = "";
    void app.runModule("redacao");
  });
}

export function collectCurrentToolFields(app, slug) {
  const panel = $(`panel-${slug}`);
  const fields = {};
  if (!panel) return { fields, enemEditions: null };
  for (const el of panel.querySelectorAll(
    "form.calc-form input[id], form.calc-form select[id], form.calc-form textarea[id]",
  )) {
    if (el.closest("#enem-editions-list")) continue;
    if (el.getAttribute("data-no-persist") === "true" || el.dataset?.noPersist === "true") continue;
    if (el.type === "checkbox") {
      if (el.checked) fields[el.id] = true;
    } else if (el.value !== "") {
      fields[el.id] = el.value;
    }
  }
  return { fields, enemEditions: slug === "sisu" ? app.enemEditions : null };
}

export async function clearLocalData(app) {
  try {
    for (const k of [STORAGE_KEY, CHECKLIST_KEY, ECO_FONT_KEY, LEGACY_FONT_SCALE_STORAGE_KEY]) {
      window.localStorage.removeItem(k);
    }
  } catch {}
  try { window.sessionStorage.removeItem(SHARED_STORAGE_KEY); } catch {}
  try { const { clearSharedProfile } = await loadSharedState(); clearSharedProfile(); } catch {}
  try { const { wipeEstudoLocalData } = await loadUiChunk("redacao-estudo"); await wipeEstudoLocalData(app); } catch {}
  for (const id of ["redacao-rascunho", "estudo-byo-json"]) {
    const el = $(id);
    if (el) el.value = "";
  }
  app.prefs?.setFontScale("md", { persist: false });
  app.checklistState = {};
  app.sisuPinned = { opt1: null, opt2: null };
  app.lastRedacaoResult = null;
  app.lastAutopsiaResult = null;
  app.lastGpsResult = null;
  app._autopsiaSeq = (app._autopsiaSeq || 0) + 1;
  app._autopsiaSyncSeq = (app._autopsiaSyncSeq || 0) + 1;
  app._gpsSeq = (app._gpsSeq || 0) + 1;
  app._estrategiaSeq = (app._estrategiaSeq || 0) + 1;
  const autopsiaOut = $("tri-autopsia-result");
  if (autopsiaOut) autopsiaOut.innerHTML = "";
  const gpsOut = $("tri-gps-result");
  if (gpsOut) gpsOut.innerHTML = "";
  const gpsFormStatus = $("gps-form-status");
  if (gpsFormStatus) gpsFormStatus.textContent = "";
  const estrategiaOut = $("tri-estrategia-result");
  if (estrategiaOut) estrategiaOut.innerHTML = "";
  const estrategiaAnoEl = $("gps-estrategia-ano");
  if (estrategiaAnoEl) estrategiaAnoEl.value = "2025";
  const autopsiaSm2Status = $("autopsia-sm2-status");
  if (autopsiaSm2Status) {
    autopsiaSm2Status.textContent = "";
    autopsiaSm2Status.hidden = true;
  }
  const autopsiaFormStatus = $("autopsia-form-status");
  if (autopsiaFormStatus) autopsiaFormStatus.textContent = "";
  const autopsiaLinguaWrap = $("autopsia-lingua-wrap");
  if (autopsiaLinguaWrap) autopsiaLinguaWrap.hidden = true;
  const autopsiaLinguaEl = $("autopsia-lingua");
  if (autopsiaLinguaEl) autopsiaLinguaEl.disabled = true;
  const autopsiaCadEl = $("autopsia-caderno");
  if (autopsiaCadEl?.dataset) delete autopsiaCadEl.dataset.syncedKey;
  app.enemEditions = app._defaultEnemEditions();
  app._enemRendered = false;
  document.querySelectorAll("form.calc-form").forEach((form) => form.reset());
  app.setTecMode("etec");
  app.setEjaMode("certificacao");
  app.setFreqMode("faltas");
  app.setBasicaMode("corte");
  app.setMatMode("lista");
  app.setEstudoMode("simulado");
  const badge = $("estudo-status-badge");
  if (badge) { badge.textContent = "Dados locais apagados"; badge.className = "badge badge-blue"; }
  if (window.location.hash.includes("&s=")) history.replaceState(null, "", window.location.pathname);
  if (app.viewMode === "tool" && app.paramsData) {
    await app.runActiveTool({ init: app.activeTab === "estudo", updateStatus: app.activeTab === "escolas" });
  }
  app._flashEl($("privacy-feedback"), "Dados locais e perfil de sessão apagados deste navegador.", 4000);
}

export async function copyText(text) {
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
