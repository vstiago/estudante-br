// @ts-check
/**
 * Perfil compartilhado de sessão em sessionStorage para reaproveitar campos comuns
 * entre os módulos do estudante-br sem digitação repetida nem envio a servidores.
 */

import { createSharedStateStore } from "../vendor/ecobr/shared-state-core.js";

/**
 * @typedef {object} SharedStorageLike
 * @property {(key: string) => string | null} getItem
 * @property {(key: string, value: string) => void} setItem
 * @property {(key: string) => void} removeItem
 */

/**
 * @typedef {object} SharedFieldLink
 * @property {string} label
 * @property {"uf" | "money" | "int" | "bool" | "text"} type
 * @property {readonly string[]} controls
 */

/** @typedef {Record<string, string | boolean>} SharedProfile */

export const SHARED_STORAGE_KEY = "estudante_br_shared_v1";

/** @type {Readonly<Record<string, SharedFieldLink>>} */
export const SHARED_FIELD_LINKS = Object.freeze({
  uf: {
    label: "UF",
    type: "uf",
    controls: [
      "sisu-uf",
      "prouni-uf",
      "meia-uf",
      "tec-etec-uf",
      "eja-cert-uf",
      "eja-rotas-uf",
      "cattec-uf",
      "esc-uf",
      "tri-uf",
    ],
  },
  renda_familiar: {
    label: "Renda familiar bruta mensal",
    type: "money",
    controls: [
      "cotas-renda",
      "prouni-renda",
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
      "prouni-pessoas",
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
      "ep-escola-publica",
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
      "prouni-pcd",
      "ep-pcd",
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

/**
 * @param {SharedStorageLike | null | undefined} storage
 */
function resolveStore(storage) {
  return storage
    ? createSharedStateStore({
        storageKey: SHARED_STORAGE_KEY,
        fieldLinks: SHARED_FIELD_LINKS,
        storage,
      })
    : defaultStore;
}

/**
 * @param {string} key
 * @param {unknown} rawValue
 * @returns {string | boolean | null}
 */
export function normalizeSharedValue(key, rawValue) {
  return defaultStore.normalizeValue(key, rawValue);
}

/**
 * @param {SharedStorageLike | null} [storage]
 * @returns {SharedProfile}
 */
export function loadSharedProfile(storage = null) {
  return resolveStore(storage).load();
}

/**
 * @param {SharedProfile} profile
 * @param {SharedStorageLike | null} [storage]
 * @returns {void}
 */
export function saveSharedProfile(profile, storage = null) {
  resolveStore(storage).save(profile);
}

/**
 * @param {SharedStorageLike | null} [storage]
 * @returns {void}
 */
export function clearSharedProfile(storage = null) {
  resolveStore(storage).clear();
}

/**
 * @param {Document | null | undefined} doc
 * @param {string} controlId
 * @param {unknown} rawValue
 * @param {SharedStorageLike | null} [storage]
 * @returns {string[]}
 */
export function syncControlToShared(doc, controlId, rawValue, storage = null) {
  const store = resolveStore(storage);
  const captured = store.capture(controlId, rawValue);
  if (!captured || !doc) return [];
  return store.applyToDocument(doc, { sourceControlId: controlId });
}

/**
 * @param {Document | null | undefined} doc
 * @param {SharedProfile | null} [profile]
 * @param {SharedStorageLike | null} [storage]
 * @returns {string[]}
 */
export function applySharedProfileToDoc(doc, profile = null, storage = null) {
  if (!doc) return [];
  if (profile) {
    /** @type {string | null} */
    let raw = null;
    /** @type {SharedStorageLike} */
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

/**
 * @param {string} controlId
 * @returns {string | null}
 */
export function findSharedKeyForControl(controlId) {
  return defaultStore.findKeyForControl(controlId);
}
