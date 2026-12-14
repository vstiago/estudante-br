/**
 * Perfil compartilhado de sessão (Zero-PII) em sessionStorage para reaproveitar
 * campos comuns entre os 14 módulos sem digitação repetida nem envio a servidores.
 */

import { detectPII } from "./money.js";

export const SHARED_STORAGE_KEY = "estudante_br_shared_v1";

export const SHARED_FIELD_LINKS = Object.freeze({
  uf: {
    label: "UF",
    type: "uf",
    controls: [
      "sisu-uf",
      "meia-uf",
      "tec-etec-uf",
      "eja-cert-uf",
      "eja-rotas-uf",
      "cattec-uf",
      "esc-uf",
    ],
  },
  renda_familiar: {
    label: "Renda familiar bruta mensal",
    type: "money",
    controls: [
      "cotas-renda",
      "fies-renda",
      "bolsas-renda",
      "tec-cotas-renda",
      "tec-partiu-renda",
      "meia-renda-total",
    ],
  },
  pessoas_familia: {
    label: "Pessoas na família",
    type: "int",
    controls: [
      "cotas-pessoas",
      "fies-pessoas",
      "bolsas-pessoas",
      "tec-cotas-pessoas",
      "tec-partiu-pessoas",
    ],
  },
  cadunico: {
    label: "CadÚnico ativo",
    type: "bool",
    controls: [
      "cotas-cadunico",
      "fies-cadunico",
      "meia-cadunico",
      "tec-cotas-cadunico",
      "tec-partiu-cadunico",
      "eja-rotas-cadunico",
    ],
  },
  escola_publica: {
    label: "Escola pública",
    type: "bool",
    controls: [
      "cotas-escola-publica",
      "tec-etec-publica",
      "tec-cotas-fundamental",
      "tec-partiu-publico",
    ],
  },
  pcd: {
    label: "Pessoa com Deficiência (PcD)",
    type: "bool",
    controls: [
      "cotas-pcd",
      "bolsas-pcd",
      "estagio-pcd",
      "aprendiz-pcd",
      "meia-pcd",
      "tec-etec-pcd",
      "tec-cotas-pcd",
      "tec-partiu-pcd",
    ],
  },
  idade: {
    label: "Idade",
    type: "int",
    controls: [
      "cotas-idade",
      "meia-idade",
      "aprendiz-idade",
      "tec-cotas-idade",
      "eja-cert-idade",
      "eja-rotas-idade",
    ],
  },
});

const CONTROL_TO_SHARED_KEY = Object.freeze(
  Object.fromEntries(
    Object.entries(SHARED_FIELD_LINKS).flatMap(([key, spec]) =>
      spec.controls.map((controlId) => [controlId, key]),
    ),
  ),
);

function getSessionStore(storage = null) {
  if (storage) return storage;
  try {
    return typeof window !== "undefined" ? window.sessionStorage : null;
  } catch {
    return null;
  }
}

export function normalizeSharedValue(key, rawValue) {
  const spec = SHARED_FIELD_LINKS[key];
  if (!spec) return null;
  if (spec.type === "bool") return Boolean(rawValue);
  if (spec.type === "uf") {
    const clean = String(rawValue ?? "").trim().toUpperCase();
    return /^[A-Z]{2}$/.test(clean) ? clean : null;
  }
  if (spec.type === "int") {
    const num = Number(rawValue);
    if (!Number.isFinite(num) || num < 0) return null;
    return String(Math.round(num));
  }
  if (spec.type === "money") {
    const str = String(rawValue ?? "").trim().replace(",", ".");
    if (!str) return null;
    const hits = detectPII(str);
    if (hits.length > 0) return null;
    const num = Number(str);
    if (!Number.isFinite(num) || num < 0) return null;
    return str;
  }
  return null;
}

export function loadSharedProfile(storage = null) {
  const store = getSessionStore(storage);
  if (!store) return {};
  try {
    const raw = store.getItem(SHARED_STORAGE_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) return {};
    const clean = {};
    for (const [k, v] of Object.entries(parsed)) {
      const normalized = normalizeSharedValue(k, v);
      if (normalized !== null) clean[k] = normalized;
    }
    return clean;
  } catch {
    return {};
  }
}

export function saveSharedProfile(profile, storage = null) {
  const store = getSessionStore(storage);
  if (!store) return;
  try {
    store.setItem(SHARED_STORAGE_KEY, JSON.stringify(profile || {}));
  } catch {
    // Ignore storage quota / private mode error.
  }
}

export function clearSharedProfile(storage = null) {
  const store = getSessionStore(storage);
  if (!store) return;
  try {
    store.removeItem(SHARED_STORAGE_KEY);
  } catch {
    // Ignore
  }
}

function setControlValueSafely(el, spec, value) {
  if (!el || value === null || value === undefined) return false;
  if (spec.type === "bool") {
    const next = Boolean(value);
    if (el.checked === next) return false;
    el.checked = next;
    return true;
  }
  const strVal = String(value);
  if (el.tagName === "SELECT") {
    const hasOption = [...(el.options || [])].some((opt) => opt.value === strVal);
    if (!hasOption || el.value === strVal) return false;
    el.value = strVal;
    return true;
  }
  if (el.type === "number" && spec.type === "int") {
    const num = Number(strVal);
    if (el.min && num < Number(el.min)) return false;
    if (el.max && num > Number(el.max)) return false;
  }
  if (el.value === strVal) return false;
  el.value = strVal;
  return true;
}

export function syncControlToShared(doc, controlId, rawValue, storage = null) {
  const sharedKey = CONTROL_TO_SHARED_KEY[controlId];
  if (!sharedKey) return [];
  const spec = SHARED_FIELD_LINKS[sharedKey];
  const normalized = normalizeSharedValue(sharedKey, rawValue);
  if (normalized === null) return [];

  const profile = loadSharedProfile(storage);
  profile[sharedKey] = normalized;
  saveSharedProfile(profile, storage);

  const updatedIds = [];
  if (!doc) return updatedIds;
  for (const targetId of spec.controls) {
    if (targetId === controlId) continue;
    const targetEl = doc.getElementById(targetId);
    if (setControlValueSafely(targetEl, spec, normalized)) {
      updatedIds.push(targetId);
    }
  }
  return updatedIds;
}

export function applySharedProfileToDoc(doc, profile = null, storage = null) {
  if (!doc) return [];
  const resolved = profile || loadSharedProfile(storage);
  const updatedIds = [];
  for (const [key, value] of Object.entries(resolved)) {
    const spec = SHARED_FIELD_LINKS[key];
    if (!spec) continue;
    const normalized = normalizeSharedValue(key, value);
    if (normalized === null) continue;
    for (const targetId of spec.controls) {
      const targetEl = doc.getElementById(targetId);
      if (setControlValueSafely(targetEl, spec, normalized)) {
        updatedIds.push(targetId);
      }
    }
  }
  return updatedIds;
}

export function findSharedKeyForControl(controlId) {
  return CONTROL_TO_SHARED_KEY[controlId] || null;
}
