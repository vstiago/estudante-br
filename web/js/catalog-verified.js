// @ts-check
/**
 * Loader compartilhado de catálogos offline verificados por SHA-256 e tamanho exato
 * ESTRITAMENTE ANTES da descompressão gzip (`../vendor/ecobr/catalog-loader.js`).
 */

import { fetchVerifyAndCacheJson } from "../vendor/ecobr/catalog-loader.js";

export const CATALOG_RUNTIME_CACHE_NAME = "estudante-br-catalogs-runtime";

/**
 * Deriva a URL do manifesto irmão no mesmo diretório de `artifactUrl`.
 * Preserva prefixos relativos (`./data/...`), root-relative (`/app/data/...`) e absolutos.
 * @param {string} artifactUrl
 * @param {string} manifestFilename
 * @returns {string}
 */
export function deriveSiblingManifestUrl(artifactUrl, manifestFilename) {
  const cleanUrl = String(artifactUrl);
  const slashIdx = cleanUrl.lastIndexOf("/");
  if (slashIdx < 0) {
    return `./${manifestFilename}`;
  }
  return `${cleanUrl.slice(0, slashIdx + 1)}${manifestFilename}`;
}

/**
 * @param {string} manifestUrl
 * @param {typeof globalThis.fetch} doFetch
 * @param {boolean} noStore
 * @param {string} label
 * @returns {Promise<any>}
 */
async function fetchManifestJson(manifestUrl, doFetch, noStore, label) {
  const resp = noStore
    ? await doFetch(manifestUrl, { cache: "no-store" })
    : await doFetch(manifestUrl);
  if (!resp.ok) {
    throw new Error(`Falha ao carregar manifesto de ${label} (${resp.status}).`);
  }
  return await resp.json();
}

/**
 * @param {any} manifest
 * @param {(m: any) => { sha256?: string, sizeBytes?: number } | null | undefined} selectIntegrity
 * @param {string} label
 * @returns {{ sha256: string, sizeBytes: number | undefined }}
 */
function extractIntegrity(manifest, selectIntegrity, label) {
  const entry = selectIntegrity(manifest);
  if (!entry || typeof entry.sha256 !== "string" || !entry.sha256.trim()) {
    throw new Error(`Manifesto sem SHA-256 obrigatório para ${label}.`);
  }
  const sizeBytes =
    entry.sizeBytes === undefined || entry.sizeBytes === null
      ? undefined
      : Number(entry.sizeBytes);
  return { sha256: entry.sha256.trim(), sizeBytes };
}

/**
 * @param {unknown} err
 * @returns {boolean}
 */
function isIntegrityError(err) {
  if (!err || typeof err !== "object") return false;
  const typed = /** @type {{ code?: unknown, name?: unknown, message?: unknown }} */ (err);
  if (typed.code === "INTEGRITY_MISMATCH" || typed.name === "IntegrityError") {
    return true;
  }
  const msg = String(typed.message ?? "");
  return /SHA-256 divergente|Tamanho divergente/i.test(msg);
}

/**
 * Baixa (ou lê do Cache API) um artefato `.json.gz`, valida tamanho + SHA-256 contra
 * o manifesto ANTES de descomprimir, e revalida o manifesto uma vez com `no-store` caso
 * o hash do artefato tenha mudado em um deploy recente.
 * @param {string} url
 * @param {{
 *   manifestFilename: string,
 *   selectIntegrity: (manifest: any) => { sha256?: string, sizeBytes?: number } | null | undefined,
 *   label: string,
 *   expectedObject?: boolean,
 *   manifestUrl?: string,
 *   sha256?: string,
 *   sizeBytes?: number,
 *   maxDecompressedBytes?: number,
 *   fetchImpl?: typeof globalThis.fetch,
 * }} options
 * @returns {Promise<any>}
 */
export async function loadVerifiedCatalogArtifact(
  url,
  {
    manifestFilename,
    selectIntegrity,
    label,
    expectedObject = false,
    manifestUrl,
    sha256,
    sizeBytes,
    maxDecompressedBytes,
    fetchImpl,
  },
) {
  const doFetch = fetchImpl ?? globalThis.fetch;
  if (typeof doFetch !== "function") {
    throw new Error(`Fetch indisponível para carregar ${label}.`);
  }

  /** @param {any} parsed */
  const validator = expectedObject
    ? (parsed) => {
        if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
          throw new Error(`Payload JSON inválido para ${label}: esperado objeto.`);
        }
      }
    : undefined;

  if (typeof sha256 === "string" && sha256.trim()) {
    return await fetchVerifyAndCacheJson(url, {
      cacheName: CATALOG_RUNTIME_CACHE_NAME,
      expectedSha256: sha256.trim(),
      expectedSizeBytes: sizeBytes,
      maxDecompressedBytes,
      label,
      validator,
      gzip: true,
      fetchImpl: doFetch,
    });
  }

  const resolvedManifestUrl = manifestUrl || deriveSiblingManifestUrl(url, manifestFilename);
  const manifest = await fetchManifestJson(resolvedManifestUrl, doFetch, false, label);
  const firstIntegrity = extractIntegrity(manifest, selectIntegrity, label);

  try {
    return await fetchVerifyAndCacheJson(url, {
      cacheName: CATALOG_RUNTIME_CACHE_NAME,
      expectedSha256: firstIntegrity.sha256,
      expectedSizeBytes: firstIntegrity.sizeBytes,
      maxDecompressedBytes,
      label,
      validator,
      gzip: true,
      fetchImpl: doFetch,
    });
  } catch (err) {
    if (!isIntegrityError(err)) {
      throw err;
    }
    // Manifesto pode ter ficado defasado frente a um deploy novo: refaz 1 fetch com no-store.
    const freshManifest = await fetchManifestJson(resolvedManifestUrl, doFetch, true, label);
    const freshIntegrity = extractIntegrity(freshManifest, selectIntegrity, label);
    if (
      freshIntegrity.sha256.toLowerCase() === firstIntegrity.sha256.toLowerCase() &&
      freshIntegrity.sizeBytes === firstIntegrity.sizeBytes
    ) {
      throw err;
    }
    return await fetchVerifyAndCacheJson(url, {
      cacheName: CATALOG_RUNTIME_CACHE_NAME,
      expectedSha256: freshIntegrity.sha256,
      expectedSizeBytes: freshIntegrity.sizeBytes,
      maxDecompressedBytes,
      label,
      validator,
      gzip: true,
      fetchImpl: doFetch,
      initialFetchCache: "no-store",
    });
  }
}

export const PROUNI_MANIFEST_FILENAME = "prouni-manifest.json";
export const MAX_PROUNI_SHARD_BYTES = 1_048_576;
export const MAX_PROUNI_DECOMPRESSED_SHARD_BYTES = 32 * 1024 * 1024;
const PROUNI_SHA256_RE = /^[0-9a-f]{64}$/;
const PROUNI_WIN_DRIVE_RE = /^[A-Za-z]:/;
const PROUNI_ALLOWED_UFS = new Set([
  "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO",
  "MA", "MT", "MS", "MG", "PA", "PB", "PR", "PE", "PI",
  "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
]);

/**
 * Valida que o nome de arquivo do shard ProUni não contém separadores de diretório, '..' ou drive.
 * @param {string} filename
 * @returns {string}
 */
export function assertSimpleProuniFilename(filename) {
  if (
    typeof filename !== "string" ||
    !filename ||
    filename !== filename.trim() ||
    filename.includes("\0") ||
    filename.includes("/") ||
    filename.includes("\\") ||
    filename === "." ||
    filename.includes("..") ||
    PROUNI_WIN_DRIVE_RE.test(filename)
  ) {
    throw new Error(`Nome de arquivo inseguro no manifesto ProUni: '${String(filename)}'.`);
  }
  return filename;
}

/**
 * Carrega um shard estadual ProUni (`prouni-{UF}.json.gz`) validando `filename` sem `/`,
 * `size_bytes < 1 MiB` e `sha256` estritamente ANTES da descompressão gzip.
 * @param {string} url
 * @param {string} uf
 * @param {{
 *   manifestUrl?: string,
 *   sha256?: string,
 *   sizeBytes?: number,
 *   fetchImpl?: typeof globalThis.fetch,
 * }} [options]
 * @returns {Promise<any>}
 */
export async function loadVerifiedProuniUf(url, uf, options = {}) {
  const ufCode = String(uf ?? "").trim().toUpperCase();
  if (!PROUNI_ALLOWED_UFS.has(ufCode)) {
    throw new Error(`UF inválida para carregamento ProUni: '${String(uf)}'.`);
  }
  if (
    options.sizeBytes !== undefined &&
    (!Number.isInteger(options.sizeBytes) ||
      options.sizeBytes <= 0 ||
      options.sizeBytes >= MAX_PROUNI_SHARD_BYTES)
  ) {
    throw new Error(`Tamanho inválido para shard ProUni ${ufCode} (deve ser 1..1048575).`);
  }
  /** @type {string | undefined} */
  let cleanSha;
  if (options.sha256 !== undefined) {
    cleanSha = String(options.sha256).trim();
    if (!PROUNI_SHA256_RE.test(cleanSha)) {
      throw new Error(`SHA-256 inválido para shard ProUni ${ufCode}.`);
    }
    if (options.sizeBytes === undefined) {
      throw new Error(
        `sizeBytes obrigatório ao informar sha256 direto para shard ProUni ${ufCode}.`,
      );
    }
  }
  return await loadVerifiedCatalogArtifact(url, {
    manifestFilename: PROUNI_MANIFEST_FILENAME,
    manifestUrl: options.manifestUrl,
    sha256: cleanSha,
    sizeBytes: options.sizeBytes,
    maxDecompressedBytes: MAX_PROUNI_DECOMPRESSED_SHARD_BYTES,
    expectedObject: true,
    label: `ProUni ${ufCode}`,
    fetchImpl: options.fetchImpl,
    selectIntegrity: (manifest) => {
      if (manifest?.status === "awaiting_snapshot") {
        throw new Error("Catálogo ProUni ainda aguarda primeira compilação oficial.");
      }
      const entry = manifest?.ufs?.[ufCode];
      if (!entry || typeof entry !== "object") {
        throw new Error(`UF '${ufCode}' ausente no manifesto ProUni.`);
      }
      assertSimpleProuniFilename(entry.filename);
      const sizeBytes = Number(entry.size_bytes);
      if (
        !Number.isInteger(sizeBytes) ||
        sizeBytes <= 0 ||
        sizeBytes >= MAX_PROUNI_SHARD_BYTES
      ) {
        throw new Error(
          `Tamanho inválido no manifesto ProUni para ${ufCode}: ${String(entry.size_bytes)}.`,
        );
      }
      const sha256 = typeof entry.sha256 === "string" ? entry.sha256.trim() : "";
      if (!PROUNI_SHA256_RE.test(sha256)) {
        throw new Error(`SHA-256 inválido no manifesto ProUni para ${ufCode}.`);
      }
      return { sha256, sizeBytes };
    },
  });
}

