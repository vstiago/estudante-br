/**
 * Perfil compartilhado de sessão em sessionStorage para reaproveitar campos comuns
 * entre os módulos do estudante-br sem digitação repetida nem envio a servidores.
 */

import { createSharedStateStore } from "../vendor/ecobr/shared-state-core.js";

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

const defaultStore = createSharedStateStore({
  storageKey: SHARED_STORAGE_KEY,
  fieldLinks: SHARED_FIELD_LINKS,
});

function resolveStore(storage) {
  return storage
    ? createSharedStateStore({
        storageKey: SHARED_STORAGE_KEY,
        fieldLinks: SHARED_FIELD_LINKS,
        storage,
      })
    : defaultStore;
}

export function normalizeSharedValue(key, rawValue) {
  return defaultStore.normalizeValue(key, rawValue);
}

export function loadSharedProfile(storage = null) {
  return resolveStore(storage).load();
}

export function saveSharedProfile(profile, storage = null) {
  resolveStore(storage).save(profile);
}

export function clearSharedProfile(storage = null) {
  resolveStore(storage).clear();
}

export function syncControlToShared(doc, controlId, rawValue, storage = null) {
  const store = resolveStore(storage);
  const captured = store.capture(controlId, rawValue);
  if (!captured || !doc) return [];
  return store.applyToDocument(doc, { sourceControlId: controlId });
}

export function applySharedProfileToDoc(doc, profile = null, storage = null) {
  if (!doc) return [];
  if (profile) {
    let raw = null;
    const tempStorage = {
      getItem: () => raw,
      setItem: (_k, v) => {
        raw = String(v);
      },
      removeItem: () => {
        raw = null;
      },
    };
    const tempStore = resolveStore(tempStorage);
    tempStore.save(profile);
    return tempStore.applyToDocument(doc);
  }
  return resolveStore(storage).applyToDocument(doc);
}

export function findSharedKeyForControl(controlId) {
  return defaultStore.findKeyForControl(controlId);
}
