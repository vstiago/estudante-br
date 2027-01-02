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


def _build_synthetic_prouni_fixture(
    base_dir: Path,
    *,
    uf: str = "DF",
    cut_val: float | None = 650.0,
    extra_manifest_key: str | None = None,
    extra_shard_key: str | None = None,
    filename: str | None = None,
    faixa_ies: int | str | None = 4,
    emec_pct: float = 100.0,
    regime_override: dict[str, str] | None = None,
    vagas_val: int | bool = 4,
    ocupacao_override: list[list[int | None] | None] | None = None,
    total_ies_override: int | None = None,
    pad_bytes: int = 0,
    resumo_obj: dict[str, object] | None = None,
    resumo_max_pad: int = 0,
) -> tuple[Path, Path]:
    """Cria fixture sintética curada em tmp_path (não representa cortes oficiais)."""
    import gzip
    import hashlib
    import json

    fname = filename or f"prouni-{uf}.json.gz"
    edicoes = ["2025-2", "2026-1", "2026-2"]
    serie: dict[str, object] = {
        "vagas_ult_edicao": {"0": vagas_val},
        "semestres_ofertados": {"0": [0, 1, 2]},
        "cortes_chamada_1": {"0": [640.0, None, cut_val]},
        "cortes_chamada_2": {"0": [630.0, None, 645.0]},
        "ocupacao": {
            "0": ocupacao_override if ocupacao_override is not None else [[4, 3], [4, 4], [4, 2]]
        },
        "sel_proprio": 1,
    }
    shard: dict[str, object] = {
        "schema_version": "1.0",
        "schema": "prouni-uf-v1",
        "uf": uf,
        "generated_at": "2027-01-10T12:00:00Z",
        "edicoes": edicoes,
        "modalidades_cobertas": ["AC"],
        "ensino_coberto": ["Presencial"],
        "tables": {
            "cursos": ["Direito"],
            "ies_sigla": ["IESEX"],
            "ies_nome": ["Instituição Exemplo (Sintética)"],
            "campi": ["Campus Asa Norte"],
            "municipios": ["Brasília"],
            "graus": ["Bacharelado"],
            "turnos": ["Noturno"],
            "ensino": ["Presencial"],
            "mod_codigos": ["AC"],
        },
        "ofertas": [[999001, 999101, 0, 0, 0, 0, 0, 0, 0, 0, "I", serie]],
        "qualidade_meta": {
            "ciclo_enade": [2021, 2022, 2023, 2025],
            "ciclo_cpc": [2021, 2022, 2023],
            "ciclo_igc": [2021, 2022, 2023],
            "ciclo_enamed": [2025, 2026],
            "fonte": (
                "Fixture sintética curada para testes offline (não representa cortes oficiais)"
            ),
        },
        "qualidade_ies": {"999001": [faixa_ies, 3.4 if isinstance(faixa_ies, int) else None, 2023]},
        "qualidade_cursos": {"999101": ["SC", 2022, 4, 3.5, 2022, 0]},
    }
    if extra_shard_key:
        shard[extra_shard_key] = "valor-indevido"
    raw_json = json.dumps(shard, ensure_ascii=False).encode("utf-8")
    if pad_bytes > 0:
        # Dados pseudoaleatórios determinísticos (alta entropia) para atingir >= 1 MiB gzip
        import random

        rng = random.Random(42)
        gz_bytes = rng.randbytes(pad_bytes)
    else:
        gz_bytes = gzip.compress(raw_json)

    # Se filename contiver separadores, grava nome seguro no disco mantendo valor inválido no JSON
    disk_name = fname if ("/" not in fname and "\\" not in fname and ".." not in fname) else "x.gz"
    (base_dir / disk_name).write_bytes(gz_bytes)

    resumo_meta = None
    if resumo_obj is not None:
        res_name = "prouni-resumo-nacional.json.gz"
        if resumo_max_pad > 0:
            import random

            res_gz = random.Random(7).randbytes(resumo_max_pad)
        else:
            res_gz = gzip.compress(json.dumps(resumo_obj).encode("utf-8"))
        (base_dir / res_name).write_bytes(res_gz)
        resumo_meta = {
            "filename": res_name,
            "sha256": hashlib.sha256(res_gz).hexdigest(),
            "size_bytes": len(res_gz),
            "total_cursos": 1,
            "updated_at": "2027-01-10T12:00:00Z",
        }

    manifest: dict[str, object] = {
        "schema_version": "1.0",
        "schema": "prouni-uf-v1",
        "generated_at": "2027-01-10T12:00:00Z",
        "release_tag": "data-prouni-2026-2",
        "fonte": "Fixture sintética curada para testes offline (não representa cortes oficiais)",
        "status": "ok",
        "edicoes": edicoes,
        "modalidades_cobertas": ["AC"],
        "ensino_coberto": ["Presencial"],
        "regime_cotas_por_edicao": regime_override
        if regime_override is not None
        else {
            "2025-2": "fila_exclusiva",
            "2026-1": "fila_exclusiva",
            "2026-2": "cascata_ac",
        },
        "total_ofertas": 1,
        "total_ufs": 1,
        "emec_cobertura_ies_pct": emec_pct,
        "ufs": {
            uf: {
                "uf": uf,
                "filename": fname,
                "sha256": hashlib.sha256(gz_bytes).hexdigest(),
                "size_bytes": len(gz_bytes),
                "total_ofertas": 1,
                "total_ies": total_ies_override if total_ies_override is not None else 1,
                "ofertas_com_corte": 1,
                "qualidade_ies_cobertas": 1,
                "qualidade_cursos_cobertos": 1,
            }
        },
        "resumo_nacional": resumo_meta,
    }
    if extra_manifest_key:
        manifest[extra_manifest_key] = "invalido"

    man_path = base_dir / "prouni-manifest.json"
    man_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    return man_path, base_dir / disk_name


def test_prouni_js_loader_verifies_sha256_size_and_filename_before_gunzip() -> None:
    node = shutil.which("node")
    assert node is not None, "Node.js >= 22 obrigatório."
    script = r"""
import assert from "node:assert/strict";
import crypto from "node:crypto";
import zlib from "node:zlib";
import { loadVerifiedProuniUf, MAX_PROUNI_SHARD_BYTES } from "./web/js/catalog-verified.js";

const origDS = globalThis.DecompressionStream;
let dsCalls = 0;
globalThis.DecompressionStream = class SpyDS extends origDS {
  constructor(format) {
    dsCalls += 1;
    super(format);
  }
};

const payloadJson = JSON.stringify({ schema: "prouni-uf-v1", uf: "DF" });
const buf = zlib.gzipSync(Buffer.from(payloadJson, "utf-8"));
const bytes = new Uint8Array(buf);
const tampered = new Uint8Array(bytes);
tampered[tampered.length - 1] ^= 0xff;
const sha = crypto.createHash("sha256").update(buf).digest("hex");

function makeFetch(manifestObj, payloadBytes) {
  return async (url) => {
    if (String(url).endsWith(".json")) {
      return new Response(JSON.stringify(manifestObj), { status: 200 });
    }
    return new Response(payloadBytes, { status: 200 });
  };
}

const okMan = {
  status: "ok",
  ufs: { DF: { filename: "prouni-DF.json.gz", sha256: sha, size_bytes: buf.byteLength } },
};

// 1. SHA-256 divergente rejeitado antes de DecompressionStream
dsCalls = 0;
await assert.rejects(
  () => loadVerifiedProuniUf("https://example.test/data/prouni/prouni-DF.json.gz", "DF", {
    fetchImpl: makeFetch(okMan, tampered),
  }),
  /SHA-256 divergente/,
);
assert.equal(dsCalls, 0);

// 2. Tamanho divergente rejeitado antes de DecompressionStream
dsCalls = 0;
const badSizeEntry = { filename: "prouni-DF.json.gz", sha256: sha, size_bytes: buf.byteLength + 1 };
await assert.rejects(
  () => loadVerifiedProuniUf("https://example.test/data/prouni/prouni-DF.json.gz", "DF", {
    fetchImpl: makeFetch({ status: "ok", ufs: { DF: badSizeEntry } }, bytes),
  }),
  /Tamanho divergente/,
);
assert.equal(dsCalls, 0);

// 3. Filename inseguro com '../' ou '/' rejeitado
for (const badName of ["../prouni-DF.json.gz", "sub/prouni-DF.json.gz"]) {
  dsCalls = 0;
  const badNameEntry = { filename: badName, sha256: sha, size_bytes: buf.byteLength };
  await assert.rejects(
    () => loadVerifiedProuniUf("https://example.test/data/prouni/prouni-DF.json.gz", "DF", {
      fetchImpl: makeFetch({ status: "ok", ufs: { DF: badNameEntry } }, bytes),
    }),
    /inseguro/,
  );
  assert.equal(dsCalls, 0);
}

// 4. Budget >= 1 MiB rejeitado
const bigEntry = { filename: "prouni-DF.json.gz", sha256: sha, size_bytes: MAX_PROUNI_SHARD_BYTES };
await assert.rejects(
  () => loadVerifiedProuniUf("https://example.test/data/prouni/prouni-DF.json.gz", "DF", {
    fetchImpl: makeFetch({ status: "ok", ufs: { DF: bigEntry } }, bytes),
  }),
  /Tamanho inválido/,
);

// 5. awaiting_snapshot rejeitado claramente
await assert.rejects(
  () => loadVerifiedProuniUf("https://example.test/data/prouni/prouni-DF.json.gz", "DF", {
    fetchImpl: makeFetch({ status: "awaiting_snapshot", ufs: {} }, bytes),
  }),
  /aguarda/,
);

// 6. B1: sha256 direto sem sizeBytes, sizeBytes inválido sem sha256, UF inválida e drive C:
await assert.rejects(
  () => loadVerifiedProuniUf("https://example.test/data/prouni/prouni-DF.json.gz", "DF", {
    sha256: sha,
  }),
  /sizeBytes obrigatório/,
);
await assert.rejects(
  () => loadVerifiedProuniUf("https://example.test/data/prouni/prouni-DF.json.gz", "DF", {
    sizeBytes: MAX_PROUNI_SHARD_BYTES,
  }),
  /Tamanho inválido/,
);
await assert.rejects(
  () => loadVerifiedProuniUf("https://example.test/data/prouni/prouni-ZZ.json.gz", "ZZ", {
    fetchImpl: makeFetch(okMan, bytes),
  }),
  /UF inválida/,
);
const driveEntry = { filename: "C:prouni-DF.json.gz", sha256: sha, size_bytes: buf.byteLength };
await assert.rejects(
  () => loadVerifiedProuniUf("https://example.test/data/prouni/prouni-DF.json.gz", "DF", {
    fetchImpl: makeFetch({ status: "ok", ufs: { DF: driveEntry } }, bytes),
  }),
  /inseguro/,
);

// 7. Payload válido descomprime exatamente 1 vez
dsCalls = 0;
const out = await loadVerifiedProuniUf("https://example.test/data/prouni/prouni-DF.json.gz", "DF", {
  fetchImpl: makeFetch(okMan, bytes),
});
assert.equal(out.uf, "DF");
assert.equal(dsCalls, 1);
"""
    proc = subprocess.run(
        [node, "--input-type=module", "-e", script],
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"


def test_prouni_validator_and_python_loader_security(tmp_path: Path) -> None:
    import json

    import pytest
    from etl.validate_catalogs import MAX_PROUNI_SHARD_BYTES, validate_prouni_catalog

    from estudante_br.core.snapshot import load_prouni_manifest, load_prouni_uf

    # 1. Manifesto inicial embutido awaiting_snapshot passa sem falhas
    bundled_man = ROOT / "src" / "estudante_br" / "data" / "catalogs" / "prouni-manifest.json"
    summary_await = validate_prouni_catalog(bundled_man)
    assert summary_await["status"] == "awaiting_snapshot"
    assert summary_await["total_ufs"] == 0
    assert load_prouni_manifest().status == "awaiting_snapshot"

    # 2. Fixture parcial DF válida com "SC" e resumo_nacional
    ok_dir = tmp_path / "ok"
    ok_dir.mkdir()
    man_ok, shard_ok = _build_synthetic_prouni_fixture(
        ok_dir, faixa_ies="SC", resumo_obj={"cursos": ["Direito"]}
    )
    with pytest.raises(ValueError, match="27 UFs"):
        validate_prouni_catalog(man_ok, prouni_dir=ok_dir, allow_partial_ufs=False)
    summary_ok = validate_prouni_catalog(man_ok, prouni_dir=ok_dir, allow_partial_ufs=True)
    assert summary_ok["verified_shards"] == 1
    data_df, entry_df, origin = load_prouni_uf("DF", catalog_path=shard_ok)
    assert data_df["uf"] == "DF"
    assert entry_df.total_ies == 1
    assert origin.startswith("arquivo:")

    # 3. Rejeições obrigatórias: corte < 450, 0, > 1000, bool, extra key, PII, filename, budget
    for label, kwargs, err_re in [
        ("cut_low", {"cut_val": 449.99}, "piso legal"),
        ("cut_zero", {"cut_val": 0.0}, "piso legal"),
        ("cut_high", {"cut_val": 1000.01}, "piso legal"),
        ("bool_vagas", {"vagas_val": True}, "vagas"),
        ("extra_man", {"extra_manifest_key": "x"}, "extras"),
        ("extra_shard", {"extra_shard_key": "x"}, "extras"),
        ("pii_man", {"extra_manifest_key": "CPF_BENEFICIARIO_BOLSA"}, "Zero-PII"),
        ("pii_shard", {"extra_shard_key": "MUNICIPIO_BENEFICIARIO_BOLSA"}, "Zero-PII"),
        ("pii_email", {"extra_shard_key": "EMAIL"}, "Zero-PII"),
        ("bad_fname_dotdot", {"filename": "../prouni-DF.json.gz"}, "inseguro"),
        ("bad_fname_slash", {"filename": "sub/prouni-DF.json.gz"}, "inseguro"),
        ("bad_ies_count", {"total_ies_override": 2}, "total_ies"),
        ("bad_emec_pct", {"emec_pct": 84.9}, "gate"),
        (
            "bad_regime",
            {
                "regime_override": {
                    "2025-2": "fila_exclusiva",
                    "2026-1": "fila_exclusiva",
                    "2026-2": "fila_exclusiva",
                }
            },
            "regime_cotas_por_edicao",
        ),
        (
            "bad_ocup_gt",
            {"ocupacao_override": [[4, 5], [4, 4], [4, 2]]},
            "bolsas_ocupadas",
        ),
        (
            "bad_ocup_last",
            {"ocupacao_override": [[4, 3], [4, 4], [3, 2]]},
            "vagas_ult_edicao",
        ),
        ("shard_ge_1mib", {"pad_bytes": MAX_PROUNI_SHARD_BYTES + 10}, r"1 MiB|1048576"),
    ]:
        sub = tmp_path / label
        sub.mkdir()
        mp, _ = _build_synthetic_prouni_fixture(sub, **kwargs)  # type: ignore[arg-type]
        with pytest.raises(ValueError, match=err_re):
            validate_prouni_catalog(mp, prouni_dir=sub, allow_partial_ufs=True)

    # 4. SHA-256 adulterado e size_bytes divergente rejeitados tanto no validador quanto no loader
    tamp_dir = tmp_path / "tamper"
    tamp_dir.mkdir()
    man_t, shard_t = _build_synthetic_prouni_fixture(tamp_dir)
    raw_b = bytearray(shard_t.read_bytes())
    raw_b[-1] ^= 0xFF
    shard_t.write_bytes(bytes(raw_b))
    with pytest.raises(ValueError, match="SHA-256 divergente"):
        validate_prouni_catalog(man_t, prouni_dir=tamp_dir, allow_partial_ufs=True)
    with pytest.raises(ValueError, match="SHA-256 divergente"):
        load_prouni_uf("DF", catalog_path=shard_t)

    # 5. NaN / Infinity rejeitados no manifesto
    nan_dir = tmp_path / "nan"
    nan_dir.mkdir()
    man_nan, _ = _build_synthetic_prouni_fixture(nan_dir)
    man_nan.write_text(
        man_nan.read_text(encoding="utf-8").replace("100.0", "NaN"),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="NaN/Infinity"):
        validate_prouni_catalog(man_nan, prouni_dir=nan_dir, allow_partial_ufs=True)

    # 6. resumo_nacional > 64 KiB rejeitado
    res_dir = tmp_path / "res_big"
    res_dir.mkdir()
    man_rb, _ = _build_synthetic_prouni_fixture(res_dir, resumo_obj={"x": 1}, resumo_max_pad=70_000)
    with pytest.raises(ValueError, match=r"65536|less than or equal"):
        validate_prouni_catalog(man_rb, prouni_dir=res_dir, allow_partial_ufs=True)

    # 7. Zip-bomb (comprimido < 1 MiB, descomprimido > 32 MiB) bloqueado antes de carregar JSON
    import gzip
    import hashlib

    zb_dir = tmp_path / "zipbomb"
    zb_dir.mkdir()
    zb_gz = gzip.compress(b" " * (33 * 1024 * 1024))
    assert len(zb_gz) < MAX_PROUNI_SHARD_BYTES
    man_zb, shard_zb = _build_synthetic_prouni_fixture(zb_dir)
    shard_zb.write_bytes(zb_gz)
    m_obj = json.loads(man_zb.read_text(encoding="utf-8"))
    m_obj["ufs"]["DF"]["sha256"] = hashlib.sha256(zb_gz).hexdigest()
    m_obj["ufs"]["DF"]["size_bytes"] = len(zb_gz)
    man_zb.write_text(json.dumps(m_obj), encoding="utf-8")
    with pytest.raises(ValueError, match=r"excede|descompress|limite"):
        load_prouni_uf("DF", catalog_path=shard_zb)
    with pytest.raises(ValueError, match=r"excede|descompress|limite"):
        validate_prouni_catalog(man_zb, prouni_dir=zb_dir, allow_partial_ufs=True)

    # 8. B2: resumo_nacional declarado no manifesto porém ausente no disco -> FileNotFoundError
    res_miss_dir = tmp_path / "res_miss"
    res_miss_dir.mkdir()
    man_rm, _ = _build_synthetic_prouni_fixture(res_miss_dir, resumo_obj={"cursos": ["Direito"]})
    (res_miss_dir / "prouni-resumo-nacional.json.gz").unlink()
    with pytest.raises(FileNotFoundError, match="Resumo nacional ProUni ausente"):
        validate_prouni_catalog(man_rm, prouni_dir=res_miss_dir, allow_partial_ufs=True)

    # 9. Warning >= 90% de MAX_PROUNI_SHARD_BYTES sem falhar validação
    warn_dir = tmp_path / "warn_90"
    warn_dir.mkdir()
    man_w, _ = _build_synthetic_prouni_fixture(warn_dir, pad_bytes=960_000)
    # Atualiza apenas aviso sem validar payload aleatório (prouni_dir=None)
    warn_summary = validate_prouni_catalog(man_w, prouni_dir=None, allow_partial_ufs=True)
    assert len(warn_summary["warnings"]) == 1
    assert "90%" in warn_summary["warnings"][0]

    # 10. emec_cobertura_ies_pct como bool rejeitado
    bool_dir = tmp_path / "emec_bool"
    bool_dir.mkdir()
    man_b, _ = _build_synthetic_prouni_fixture(bool_dir)
    man_b_obj = json.loads(man_b.read_text(encoding="utf-8"))
    man_b_obj["emec_cobertura_ies_pct"] = True
    man_b.write_text(json.dumps(man_b_obj), encoding="utf-8")
    with pytest.raises(ValueError, match="emec_cobertura_ies_pct"):
        validate_prouni_catalog(man_b, prouni_dir=bool_dir, allow_partial_ufs=True)

    # 11. sha256 inválido em load_prouni_manifest (pattern Pydantic)
    bad_sha_dir = tmp_path / "bad_sha"
    bad_sha_dir.mkdir()
    man_bs, _ = _build_synthetic_prouni_fixture(bad_sha_dir)
    bs_obj = json.loads(man_bs.read_text(encoding="utf-8"))
    bs_obj["ufs"]["DF"]["sha256"] = "not-a-sha256"
    man_bs.write_text(json.dumps(bs_obj), encoding="utf-8")
    with pytest.raises(ValueError, match=r"sha256|pattern"):
        from estudante_br.core.snapshot import _parse_prouni_manifest_json

        _parse_prouni_manifest_json(man_bs.read_text(encoding="utf-8"))

    # 12. update_prouni_uf_snapshot recupera de shard em cache corrompido/oversized
    from unittest.mock import patch

    from estudante_br.core.snapshot import update_prouni_uf_snapshot

    rec_cache = tmp_path / "rec_cache"
    prouni_sub = rec_cache / "prouni"
    prouni_sub.mkdir(parents=True)
    rem_dir = tmp_path / "rem"
    rem_dir.mkdir()
    man_rem, shard_rem = _build_synthetic_prouni_fixture(rem_dir)
    rem_man_bytes = man_rem.read_bytes()
    rem_gz_bytes = shard_rem.read_bytes()
    # Escreve shard em cache acima de 1 MiB (oversized/corrompido)
    (prouni_sub / "prouni-DF.json.gz").write_bytes(b"x" * (MAX_PROUNI_SHARD_BYTES + 5))
    (prouni_sub / "prouni-manifest.json").write_bytes(rem_man_bytes)

    def _fake_discover(**kwargs: object) -> tuple[str, dict[str, str]]:
        return (
            "data-prouni-2026-2",
            {
                "prouni-manifest.json": "https://example.test/prouni-manifest.json",
                "prouni-DF.json.gz": "https://example.test/prouni-DF.json.gz",
            },
        )

    def _fake_http(url: str) -> bytes:
        return rem_man_bytes if url.endswith(".json") else rem_gz_bytes

    with (
        patch("estudante_br.core.snapshot._discover_release_assets", side_effect=_fake_discover),
        patch("estudante_br.core.snapshot._http_get_bytes", side_effect=_fake_http),
    ):
        upd = update_prouni_uf_snapshot("DF", cache_dir=rec_cache)
    assert upd.atualizado is True
    assert upd.sha256_anterior == ""
    assert (prouni_sub / "prouni-DF.json.gz").read_bytes() == rem_gz_bytes

    # 13. Pós-LAI: min_group_n < 10, sel_proprio inválido e chamada_2 fora de semestres_ofertados
    import gzip as _gz
    import hashlib as _hl

    lai_dir = tmp_path / "lai_val"
    lai_dir.mkdir()
    man_l, shard_l = _build_synthetic_prouni_fixture(lai_dir)
    base_shard = json.loads(_gz.decompress(shard_l.read_bytes()).decode("utf-8"))

    def _write_tampered(name: str, obj: dict[str, object]) -> Path:
        sub = lai_dir / name
        sub.mkdir()
        gz = _gz.compress(json.dumps(obj).encode("utf-8"), mtime=0)
        (sub / "prouni-DF.json.gz").write_bytes(gz)
        m_obj = json.loads(man_l.read_text(encoding="utf-8"))
        m_obj["ufs"]["DF"]["sha256"] = _hl.sha256(gz).hexdigest()
        m_obj["ufs"]["DF"]["size_bytes"] = len(gz)
        mp = sub / "prouni-manifest.json"
        mp.write_text(json.dumps(m_obj), encoding="utf-8")
        return mp

    bad_grp = json.loads(json.dumps(base_shard))
    bad_grp["qualidade_meta"]["n_grupo"] = 9
    mp_grp = _write_tampered("bad_grp", bad_grp)
    with pytest.raises(ValueError, match="min_group_n"):
        validate_prouni_catalog(mp_grp, prouni_dir=mp_grp.parent, allow_partial_ufs=True)

    bad_sp = json.loads(json.dumps(base_shard))
    bad_sp["ofertas"][0][11]["sel_proprio"] = "1"
    mp_sp = _write_tampered("bad_sp", bad_sp)
    with pytest.raises(ValueError, match="sel_proprio"):
        validate_prouni_catalog(mp_sp, prouni_dir=mp_sp.parent, allow_partial_ufs=True)

    bad_c2 = json.loads(json.dumps(base_shard))
    bad_c2["edicoes"] = ["2026-1", "2026-2"]
    bad_c2["ofertas"][0][11]["semestres_ofertados"] = {"0": [0]}
    bad_c2["ofertas"][0][11]["cortes_chamada_1"] = {"0": [650.0, None]}
    bad_c2["ofertas"][0][11]["cortes_chamada_2"] = {"0": [None, 640.0]}
    mp_c2 = _write_tampered("bad_c2", bad_c2)
    m_c2 = json.loads(mp_c2.read_text(encoding="utf-8"))
    m_c2["edicoes"] = ["2026-1", "2026-2"]
    m_c2["regime_cotas_por_edicao"] = {"2026-1": "fila_exclusiva", "2026-2": "cascata_ac"}
    mp_c2.write_text(json.dumps(m_c2), encoding="utf-8")
    with pytest.raises(ValueError, match="cortes_chamada_2"):
        validate_prouni_catalog(mp_c2, prouni_dir=mp_c2.parent, allow_partial_ufs=True)

    for bad_label, bad_polos in (
        ("polos_null", None),
        ("polos_dup", [0, 0]),
        ("polos_bool", [True]),
        ("polos_oob", [99]),
        ("polos_unsorted", [1, 0]),
    ):
        b_shard = json.loads(json.dumps(base_shard))
        if len(b_shard["tables"]["municipios"]) < 2:
            b_shard["tables"]["municipios"].append("Taguatinga")
        b_shard["ofertas"][0][11]["polos_ead"] = bad_polos
        mp_p = _write_tampered(bad_label, b_shard)
        with pytest.raises(ValueError, match="polos_ead"):
            validate_prouni_catalog(mp_p, prouni_dir=mp_p.parent, allow_partial_ufs=True)

    # B-4: split_shards vazio, chave extra, ausente, SHA-256 adulterado e PII em disco
    s_dir = lai_dir / "split_sec"
    s_dir.mkdir()
    s_gz = _gz.compress(json.dumps(base_shard).encode("utf-8"), mtime=0)
    (s_dir / "prouni-DF-presencial.json.gz").write_bytes(s_gz)
    s_sha = _hl.sha256(s_gz).hexdigest()
    valid_split_entry = {
        "filename": "prouni-DF-presencial.json.gz",
        "sha256": s_sha,
        "size_bytes": len(s_gz),
        "total_ofertas": 1,
        "ofertas_com_corte": 1,
        "qualidade_ies_cobertas": 0,
        "qualidade_cursos_cobertos": 0,
    }
    base_man_obj = json.loads(man_l.read_text(encoding="utf-8"))
    base_man_obj["ufs"]["DF"]["filename"] = None
    base_man_obj["ufs"]["DF"]["sha256"] = None
    base_man_obj["ufs"]["DF"]["size_bytes"] = None
    mp_s = s_dir / "prouni-manifest.json"

    for mut_val, err_cls, err_pat in (
        ({}, ValueError, "split_shards"),
        (
            {"presencial": {**valid_split_entry, "extra": 1}},
            ValueError,
            r"Chaves inválidas|extra_forbidden",
        ),
        (
            {"presencial": {**valid_split_entry, "filename": "missing.json.gz"}},
            FileNotFoundError,
            "ausente",
        ),
        ({"presencial": {**valid_split_entry, "sha256": "0" * 64}}, ValueError, "SHA-256"),
    ):
        m_mut = json.loads(json.dumps(base_man_obj))
        m_mut["ufs"]["DF"]["split_shards"] = mut_val
        mp_s.write_text(json.dumps(m_mut), encoding="utf-8")
        with pytest.raises(err_cls, match=err_pat):
            validate_prouni_catalog(mp_s, prouni_dir=s_dir, allow_partial_ufs=True)

    # Split shard com PII em disco é bloqueado
    pii_shard = json.loads(json.dumps(base_shard))
    pii_shard["cpf"] = "12345678901"
    pii_gz = _gz.compress(json.dumps(pii_shard).encode("utf-8"), mtime=0)
    (s_dir / "prouni-DF-pii.json.gz").write_bytes(pii_gz)
    m_pii = json.loads(json.dumps(base_man_obj))
    m_pii["ufs"]["DF"]["split_shards"] = {
        "presencial": {
            **valid_split_entry,
            "filename": "prouni-DF-pii.json.gz",
            "sha256": _hl.sha256(pii_gz).hexdigest(),
            "size_bytes": len(pii_gz),
        }
    }
    mp_s.write_text(json.dumps(m_pii), encoding="utf-8")
    with pytest.raises(ValueError, match="PII"):
        validate_prouni_catalog(mp_s, prouni_dir=s_dir, allow_partial_ufs=True)
