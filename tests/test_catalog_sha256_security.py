"""Testes de segurança SHA-256 pré-gunzip em todos os 6 loaders de catálogo do estudante-br."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_all_six_catalog_loaders_verify_sha256_before_gunzip() -> None:
    node = shutil.which("node")
    assert node is not None, "Node.js >= 22 obrigatório."
    script = r"""
import assert from "node:assert/strict";
import crypto from "node:crypto";
import zlib from "node:zlib";
import { loadSisuCatalog } from "./web/js/sisu-simulador.js";
import { loadTecnicoCatalog } from "./web/js/tecnico-catalogo.js";
import { loadEnemPercentis } from "./web/js/enem-percentis.js";
import { loadEnemItens, loadEnemCadernos } from "./web/js/tri-autopsia.js";
import { loadEnemTriCurvas } from "./web/js/tri-cronograma.js";
import { loadEnemHabilidades } from "./web/js/tri-habilidades.js";

const origDS = globalThis.DecompressionStream;
let dsCalls = 0;
globalThis.DecompressionStream = class SpyDecompressionStream extends origDS {
  constructor(format) {
    dsCalls += 1;
    super(format);
  }
};

function makeGz(obj) {
  const buf = zlib.gzipSync(Buffer.from(JSON.stringify(obj), "utf-8"));
  return {
    bytes: new Uint8Array(buf),
    sha256: crypto.createHash("sha256").update(buf).digest("hex"),
    sizeBytes: buf.byteLength,
  };
}

const sample = makeGz({ ok: true });
// Byte-tampered payload of identical length to ensure SHA-256 (not just size) rejects before gunzip
const tampered = new Uint8Array(sample.bytes);
tampered[tampered.length - 1] ^= 0xff;

const sisuManifest = { sha256: sample.sha256, size_bytes: sample.sizeBytes };
const tecnicoManifest = { sha256: sample.sha256, size_bytes: sample.sizeBytes };
const enemManifest = {
  artefatos: {
    percentiles: { sha256: sample.sha256, size_bytes_gzip: sample.sizeBytes },
    items: { sha256: sample.sha256, size_bytes_gzip: sample.sizeBytes },
    cadernos: { sha256: sample.sha256, size_bytes_gzip: sample.sizeBytes },
    curves_detail: { sha256: sample.sha256, size_bytes_gzip: sample.sizeBytes },
    skills: { sha256: sample.sha256, size_bytes_gzip: sample.sizeBytes },
  },
};

function makeFetch(manifestObj, payloadBytes) {
  return async (url) => {
    if (String(url).endsWith(".json")) {
      return new Response(JSON.stringify(manifestObj), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      });
    }
    return new Response(payloadBytes, { status: 200 });
  };
}

const cases = [
  [
    "sisu",
    (f) => loadSisuCatalog("https://example.test/data/sisu-catalog.json.gz", { fetchImpl: f }),
    sisuManifest,
  ],
  [
    "tecnico",
    (f) =>
      loadTecnicoCatalog("https://example.test/data/tecnico-catalog.json.gz", { fetchImpl: f }),
    tecnicoManifest,
  ],
  [
    "percentis",
    (f) => loadEnemPercentis("https://example.test/data/enem-percentis.json.gz", { fetchImpl: f }),
    enemManifest,
  ],
  [
    "itens",
    (f) =>
      loadEnemItens("https://example.test/data/enem-itens-2023-2025.json.gz", { fetchImpl: f }),
    enemManifest,
  ],
  [
    "cadernos",
    (f) =>
      loadEnemCadernos("https://example.test/data/enem-cadernos-2023-2025.json.gz", {
        fetchImpl: f,
      }),
    enemManifest,
  ],
  [
    "curvas",
    (f) => loadEnemTriCurvas("https://example.test/data/enem-tri-curvas.json.gz", { fetchImpl: f }),
    enemManifest,
  ],
  [
    "habilidades",
    (f) =>
      loadEnemHabilidades("https://example.test/data/enem-habilidades.json.gz", { fetchImpl: f }),
    enemManifest,
  ],
];

// 1. Tampered bytes MUST reject with SHA-256 mismatch and NEVER construct DecompressionStream
for (const [name, run, manifest] of cases) {
  dsCalls = 0;
  await assert.rejects(
    () => run(makeFetch(manifest, tampered)),
    /SHA-256 divergente/,
    `loader '${name}' deveria rejeitar bytes adulterados`,
  );
  assert.equal(dsCalls, 0, `loader '${name}' chamou DecompressionStream antes de validar SHA-256`);
}

// 2. Valid bytes succeed and invoke DecompressionStream once per loader
for (const [name, run, manifest] of cases) {
  dsCalls = 0;
  const out = await run(makeFetch(manifest, sample.bytes));
  assert.deepEqual(out, { ok: true }, `loader '${name}' falhou com payload válido`);
  assert.equal(dsCalls, 1, `loader '${name}' deveria descomprimir exatamente 1 vez`);
}
"""
    proc = subprocess.run(
        [node, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
