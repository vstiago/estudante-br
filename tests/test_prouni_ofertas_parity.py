"""Suíte golden de paridade exata Python ↔ Node (BigInt) para ofertas ProUni (WBS 20.3.2)."""

from __future__ import annotations

import gzip
import hashlib
import json
import shutil
import subprocess
from decimal import Decimal
from pathlib import Path
from typing import Any

from estudante_br.acesso import (
    ProuniEnemEdicaoInput,
    ProuniOfertasInput,
    consultar_prouni_ofertas,
    consultar_prouni_ofertas_com_shard,
)

ROOT = Path(__file__).resolve().parent.parent
FIXTURES_DIR = ROOT / "tests" / "fixtures"
DF_SHARD_PATH = FIXTURES_DIR / "prouni_DF_sample.json.gz"
DF_MANIFEST_PATH = FIXTURES_DIR / "prouni_manifest_sample.json"


def _load_df_fixture() -> tuple[dict[str, Any], dict[str, Any], bytes]:
    gz_bytes = DF_SHARD_PATH.read_bytes()
    shard: dict[str, Any] = json.loads(gzip.decompress(gz_bytes).decode("utf-8"))
    manifest: dict[str, Any] = json.loads(DF_MANIFEST_PATH.read_text(encoding="utf-8"))
    return shard, manifest, gz_bytes


def _golden_cases() -> list[tuple[str, ProuniOfertasInput]]:
    return [
        (
            "default_670_bolsista_integral_cotas",
            ProuniOfertasInput(
                uf="DF",
                nota_media_enem=Decimal("670.00"),
                nota_redacao_enem=Decimal("740.00"),
                perfil_escolar="bolsista_integral_privada",
                ppi=True,
                pcd=True,
            ),
        ),
        (
            "two_editions_treineiro_and_valid",
            ProuniOfertasInput(
                uf="DF",
                edicoes_enem=[
                    ProuniEnemEdicaoInput(
                        ano=2025,
                        linguagens=Decimal("800"),
                        humanas=Decimal("800"),
                        natureza=Decimal("800"),
                        matematica=Decimal("800"),
                        redacao=Decimal("900"),
                        treineiro=True,
                    ),
                    ProuniEnemEdicaoInput(
                        ano=2026,
                        linguagens=Decimal("620"),
                        humanas=Decimal("600"),
                        natureza=Decimal("640"),
                        matematica=Decimal("660"),
                        redacao=Decimal("780"),
                    ),
                ],
            ),
        ),
        (
            "two_editions_redacao_zero",
            ProuniOfertasInput(
                uf="DF",
                edicoes_enem=[
                    ProuniEnemEdicaoInput(
                        ano=2026,
                        linguagens=Decimal("700"),
                        humanas=Decimal("700"),
                        natureza=Decimal("700"),
                        matematica=Decimal("700"),
                        redacao=Decimal("0"),
                    )
                ],
            ),
        ),
        (
            "two_editions_exact_sum_tie",
            ProuniOfertasInput(
                uf="DF",
                edicoes_enem=[
                    ProuniEnemEdicaoInput(
                        ano=2025,
                        linguagens=Decimal("650.02"),
                        humanas=Decimal("650"),
                        natureza=Decimal("650"),
                        matematica=Decimal("650"),
                        redacao=Decimal("650"),
                    ),
                    ProuniEnemEdicaoInput(
                        ano=2026,
                        linguagens=Decimal("600"),
                        humanas=Decimal("600"),
                        natureza=Decimal("600"),
                        matematica=Decimal("600"),
                        redacao=Decimal("850"),
                    ),
                ],
            ),
        ),
        (
            "two_editions_equal_sum_redacao_tiebreak",
            ProuniOfertasInput(
                uf="DF",
                edicoes_enem=[
                    ProuniEnemEdicaoInput(
                        ano=2025,
                        linguagens=Decimal("600"),
                        humanas=Decimal("600"),
                        natureza=Decimal("600"),
                        matematica=Decimal("600"),
                        redacao=Decimal("850"),
                    ),
                    ProuniEnemEdicaoInput(
                        ano=2026,
                        linguagens=Decimal("650"),
                        humanas=Decimal("650"),
                        natureza=Decimal("650"),
                        matematica=Decimal("650"),
                        redacao=Decimal("650"),
                    ),
                ],
            ),
        ),
        ("no_score_media_none", ProuniOfertasInput(uf="DF")),
        (
            "professor_rede_publica",
            ProuniOfertasInput(
                uf="DF",
                nota_media_enem=Decimal("660.00"),
                perfil_escolar="professor_rede_publica",
            ),
        ),
        (
            "publica_e_privada_integral",
            ProuniOfertasInput(
                uf="DF",
                nota_media_enem=Decimal("610.00"),
                perfil_escolar="publica_e_privada_integral",
            ),
        ),
        (
            "below_floor_449_99",
            ProuniOfertasInput(uf="DF", nota_media_enem=Decimal("449.99")),
        ),
        (
            "filters_presencial_integral_hide_alert_only_cut",
            ProuniOfertasInput(
                uf="DF",
                nota_media_enem=Decimal("655.00"),
                tipo_bolsa="integral_100",
                modalidade_ensino="Presencial",
                ocultar_alerta_regularidade=True,
                somente_com_corte=True,
            ),
        ),
        (
            "filters_semipresencial_accent_folded",
            ProuniOfertasInput(
                uf="DF",
                nota_media_enem=Decimal("680.00"),
                curso_busca="matematica",
                modalidade_ensino="Semipresencial",
            ),
        ),
        (
            "limite_2",
            ProuniOfertasInput(uf="DF", nota_media_enem=Decimal("660.00"), limite=2),
        ),
    ]


def test_golden_parity_python_vs_node_on_curated_df_fixture() -> None:
    node = shutil.which("node")
    assert node is not None, "Node.js >= 22 obrigatório."

    shard, manifest, gz_bytes = _load_df_fixture()
    params_2027 = json.loads((ROOT / "web/data/params.json").read_text(encoding="utf-8"))[
        "parametros"
    ]["2027-01"]
    sha = hashlib.sha256(gz_bytes).hexdigest()

    # Garante também mediana par .xx5 ROUND_HALF_UP (650.00 e 650.01 -> 650.01)
    half_up_shard = json.loads(json.dumps(shard))
    half_up_shard["edicoes"] = ["2026-1", "2026-2"]
    half_up_shard["ofertas"] = [
        [
            999001,
            999101,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            "I",
            {
                "vagas_ult_edicao": {"0": 4},
                "semestres_ofertados": {"0": [0, 1]},
                "cortes_chamada_1": {"0": [650.00, 650.01]},
            },
        ]
    ]

    cases_payload: list[dict[str, Any]] = []
    for label, inp in _golden_cases():
        py_res = consultar_prouni_ofertas_com_shard(
            inp,
            shard,
            catalogo_origem="fixture:DF",
            catalogo_sha256=sha,
            regime_cotas_por_edicao=manifest["regime_cotas_por_edicao"],
        )
        cases_payload.append(
            {
                "label": label,
                "input": inp.model_dump(mode="json"),
                "shard": shard,
                "meta": {
                    "catalogoOrigem": "fixture:DF",
                    "catalogoSha256": sha,
                    "regimeCotasPorEdicao": manifest["regime_cotas_por_edicao"],
                },
                "expected": py_res.model_dump(mode="json"),
            }
        )

    # Caso sintético ROUND_HALF_UP na mediana par (.xx5)
    hu_inp = ProuniOfertasInput(uf="DF", nota_media_enem=Decimal("650.01"))
    hu_py = consultar_prouni_ofertas_com_shard(
        hu_inp,
        half_up_shard,
        catalogo_origem="fixture:half_up",
        catalogo_sha256="0" * 64,
    )
    assert hu_py.ofertas[0].corte_mediana == Decimal("650.01")
    cases_payload.append(
        {
            "label": "even_median_round_half_up_xx5",
            "input": hu_inp.model_dump(mode="json"),
            "shard": half_up_shard,
            "meta": {"catalogoOrigem": "fixture:half_up", "catalogoSha256": "0" * 64},
            "expected": hu_py.model_dump(mode="json"),
        }
    )

    # Caso awaiting_snapshot
    await_inp = ProuniOfertasInput(uf="DF", nota_media_enem=Decimal("650.00"))
    await_py = consultar_prouni_ofertas(await_inp)
    cases_payload.append(
        {
            "label": "awaiting_snapshot",
            "input": await_inp.model_dump(mode="json"),
            "shard": None,
            "meta": {"status": "awaiting_snapshot"},
            "expected": await_py.model_dump(mode="json"),
        }
    )

    stdin_payload = json.dumps({"params": params_2027, "cases": cases_payload}, ensure_ascii=False)
    script = r"""
import assert from "node:assert/strict";
import fs from "node:fs";
import { consultarProuniOfertasComShard } from "./web/js/prouni-ofertas.js";

const { params, cases } = JSON.parse(fs.readFileSync(0, "utf8"));
for (const c of cases) {
  const actual = consultarProuniOfertasComShard(c.input, c.shard, params, c.meta);
  assert.deepEqual(actual, c.expected, `Divergência no caso golden '${c.label}'`);
}
console.log(`GOLDEN_OK:${cases.length}`);
"""
    proc = subprocess.run(
        [node, "--input-type=module", "-e", script],
        input=stdin_payload,
        text=True,
        capture_output=True,
        cwd=ROOT,
        encoding="utf-8",
    )
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
    assert proc.stdout.strip() == f"GOLDEN_OK:{len(cases_payload)}"


def test_js_engine_zero_pii_bool_rejection_and_sha256_cache() -> None:
    node = shutil.which("node")
    assert node is not None, "Node.js >= 22 obrigatório."
    params_2027 = json.loads((ROOT / "web/data/params.json").read_text(encoding="utf-8"))[
        "parametros"
    ]["2027-01"]
    stdin_payload = json.dumps({"params": params_2027}, ensure_ascii=False)
    script = r"""
import assert from "node:assert/strict";
import crypto from "node:crypto";
import fs from "node:fs";
import zlib from "node:zlib";
import {
  clearProuniShardCache,
  consultarProuniOfertasComShard,
  loadProuniOfertasCatalog,
} from "./web/js/prouni-ofertas.js";

const { params } = JSON.parse(fs.readFileSync(0, "utf8"));

// Zero-PII: chaves proibidas (base + PDA_PROUNI) e padrões em texto
for (const bad of [
  { uf: "DF", cpf: "12345678901" },
  { uf: "DF", CPF_BENEFICIARIO_BOLSA: "123" },
  { uf: "DF", curso_busca: "Direito 123.456.789-01" },
  { uf: "DF", ies_busca: "contato@ies.edu.br" },
]) {
  assert.throws(
    () => consultarProuniOfertasComShard(bad, null, params, { status: "awaiting_snapshot" }),
    /PII|dado pessoal/i,
  );
}

// Rejeição de bool e NaN em notas ENEM
assert.throws(
  () => consultarProuniOfertasComShard(
    { uf: "DF", nota_media_enem: true }, null, params, { status: "awaiting_snapshot" },
  ),
  /booleana/,
);
assert.throws(
  () => consultarProuniOfertasComShard(
    { uf: "DF", nota_media_enem: Number.NaN }, null, params, { status: "awaiting_snapshot" },
  ),
  /finita/,
);

// loadProuniOfertasCatalog valida SHA-256 antes do DecompressionStream e reutiliza cache
const origDS = globalThis.DecompressionStream;
let dsCalls = 0;
globalThis.DecompressionStream = class SpyDS extends origDS {
  constructor(format) {
    dsCalls += 1;
    super(format);
  }
};
const buf = zlib.gzipSync(Buffer.from(JSON.stringify({ schema: "prouni-uf-v1", uf: "DF" })));
const bytes = new Uint8Array(buf);
const tampered = new Uint8Array(bytes);
tampered[tampered.length - 1] ^= 0xff;
const sha = crypto.createHash("sha256").update(buf).digest("hex");
let fetches = 0;
const makeFetch = (payload) => async (url) => {
  fetches += 1;
  if (String(url).endsWith(".json")) {
    return new Response(
      JSON.stringify({
        status: "ok",
        ufs: { DF: { filename: "prouni-DF.json.gz", sha256: sha, size_bytes: buf.byteLength } },
      }),
      { status: 200 },
    );
  }
  return new Response(payload, { status: 200 });
};

const shardUrl = "https://example.test/data/prouni/prouni-DF.json.gz";
clearProuniShardCache();
await assert.rejects(
  () => loadProuniOfertasCatalog("DF", shardUrl, { fetchImpl: makeFetch(tampered) }),
  /SHA-256 divergente/,
);
assert.equal(dsCalls, 0);

fetches = 0;
dsCalls = 0;
const a = await loadProuniOfertasCatalog("DF", shardUrl, { fetchImpl: makeFetch(bytes) });
const b = await loadProuniOfertasCatalog("DF", shardUrl, { fetchImpl: makeFetch(bytes) });
assert.equal(a, b);
assert.equal(dsCalls, 1);
assert.equal(fetches, 2); // 1 manifesto + 1 shard na primeira carga; cache em memória na segunda
console.log("JS_SEC_OK");
"""
    proc = subprocess.run(
        [node, "--input-type=module", "-e", script],
        input=stdin_payload,
        text=True,
        capture_output=True,
        cwd=ROOT,
        encoding="utf-8",
    )
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
    assert proc.stdout.strip() == "JS_SEC_OK"


def test_golden_parity_lai_cascade_calls_and_occupancy_on_df_lai_fixture() -> None:
    node = shutil.which("node")
    assert node is not None, "Node.js >= 22 obrigatório."

    lai_gz = (FIXTURES_DIR / "prouni_DF_lai_sample.json.gz").read_bytes()
    lai_shard: dict[str, Any] = json.loads(gzip.decompress(lai_gz).decode("utf-8"))
    lai_manifest: dict[str, Any] = json.loads(
        (FIXTURES_DIR / "prouni_manifest_lai_sample.json").read_text(encoding="utf-8")
    )
    params_2027 = json.loads((ROOT / "web/data/params.json").read_text(encoding="utf-8"))[
        "parametros"
    ]["2027-01"]
    sha = hashlib.sha256(lai_gz).hexdigest()

    lai_cases = [
        ("lai_ac_default", ProuniOfertasInput(uf="DF", nota_media_enem=Decimal("670.00"))),
        (
            "lai_cascata_ppi",
            ProuniOfertasInput(uf="DF", nota_media_enem=Decimal("640.00"), cota_aplicavel="PPI"),
        ),
        (
            "lai_cascata_pcd",
            ProuniOfertasInput(uf="DF", nota_media_enem=Decimal("600.00"), cota_aplicavel="PCD"),
        ),
        ("lai_no_score_media_none", ProuniOfertasInput(uf="DF")),
    ]
    payload_cases: list[dict[str, Any]] = []
    for label, inp in lai_cases:
        py_res = consultar_prouni_ofertas_com_shard(
            inp,
            lai_shard,
            catalogo_origem="fixture:DF_lai",
            catalogo_sha256=sha,
            regime_cotas_por_edicao=lai_manifest["regime_cotas_por_edicao"],
        )
        payload_cases.append(
            {
                "label": label,
                "input": inp.model_dump(mode="json"),
                "shard": lai_shard,
                "meta": {
                    "catalogoOrigem": "fixture:DF_lai",
                    "catalogoSha256": sha,
                    "regimeCotasPorEdicao": lai_manifest["regime_cotas_por_edicao"],
                },
                "expected": py_res.model_dump(mode="json"),
            }
        )

    stdin_payload = json.dumps({"params": params_2027, "cases": payload_cases}, ensure_ascii=False)
    script = r"""
import assert from "node:assert/strict";
import fs from "node:fs";
import { consultarProuniOfertasComShard } from "./web/js/prouni-ofertas.js";

const { params, cases } = JSON.parse(fs.readFileSync(0, "utf8"));
for (const c of cases) {
  const actual = consultarProuniOfertasComShard(c.input, c.shard, params, c.meta);
  assert.deepEqual(actual, c.expected, `Divergência LAI no caso '${c.label}'`);
}
console.log(`GOLDEN_LAI_OK:${cases.length}`);
"""
    proc = subprocess.run(
        [node, "--input-type=module", "-e", script],
        input=stdin_payload,
        text=True,
        capture_output=True,
        cwd=ROOT,
        encoding="utf-8",
    )
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
    assert proc.stdout.strip() == f"GOLDEN_LAI_OK:{len(payload_cases)}"


def test_golden_parity_ead_sorting_poles_and_decree_12456() -> None:
    node = shutil.which("node")
    assert node is not None
    cursos = [
        "Direito",
        "Medicina",
        "Enfermagem",
        "Odontologia",
        "Psicologia",
        "Pedagogia",
        "Medicina Veterinária",
    ]
    ofertas: list[Any] = [
        [
            888001,
            888000 + i,
            i,
            0,
            0,
            0,
            0,
            1 if c == "Pedagogia" else 0,
            1,
            2,
            "I",
            {
                "vagas_ult_edicao": {"0": 100},
                "semestres_ofertados": {"0": [0]},
                "cortes_chamada_1": {"0": [600.0]},
                "polos_ead": [0, 1, 2],
            },
        ]
        for i, c in enumerate(cursos)
    ]
    ofertas.append(
        [
            888002,
            888100,
            5,
            1,
            1,
            1,
            0,
            1,
            0,
            0,
            "I",
            {
                "vagas_ult_edicao": {"0": 4},
                "semestres_ofertados": {"0": [0]},
                "cortes_chamada_1": {"0": [690.0]},
            },
        ]
    )
    ofertas.append(
        [
            888002,
            888101,
            5,
            1,
            1,
            1,
            0,
            1,
            0,
            1,
            "I",
            {
                "vagas_ult_edicao": {"0": 4},
                "semestres_ofertados": {"0": [0]},
                "cortes_chamada_1": {"0": [640.0]},
            },
        ]
    )
    shard: dict[str, Any] = {
        "schema_version": "1.0",
        "schema": "prouni-uf-v1",
        "uf": "SP",
        "generated_at": "2027-01-10T12:00:00Z",
        "edicoes": ["2026-2"],
        "modalidades_cobertas": ["AC"],
        "ensino_coberto": ["Presencial", "Semipresencial", "EaD"],
        "tables": {
            "cursos": cursos,
            "ies_sigla": ["EADX", "PRESX"],
            "ies_nome": ["IES EaD Sintética", "IES Presencial Sintética"],
            "campi": ["Polos EaD (SP)", "Campus Sede"],
            "municipios": ["São Paulo", "Campinas", "Santos"],
            "graus": ["Bacharelado", "Licenciatura"],
            "turnos": ["Noturno", "Curso a distância"],
            "ensino": ["Presencial", "Semipresencial", "EaD"],
            "mod_codigos": ["AC"],
        },
        "ofertas": ofertas,
        "qualidade_meta": {"igc_ano": 2023, "enade_ano_max": 2025, "cpc_ano_max": 2023},
        "qualidade_ies": {},
        "qualidade_cursos": {},
    }
    params_2027 = json.loads((ROOT / "web/data/params.json").read_text(encoding="utf-8"))[
        "parametros"
    ]["2027-01"]
    inp = ProuniOfertasInput(uf="SP", nota_media_enem=Decimal("700.00"))
    py_res = consultar_prouni_ofertas_com_shard(
        inp, shard, catalogo_origem="sintetico:ead", catalogo_sha256="0" * 64
    )
    payload = json.dumps(
        {
            "params": params_2027,
            "input": inp.model_dump(mode="json"),
            "shard": shard,
            "expected": py_res.model_dump(mode="json"),
        },
        ensure_ascii=False,
    )
    script = r"""
import assert from "node:assert/strict";
import fs from "node:fs";
import { consultarProuniOfertasComShard } from "./web/js/prouni-ofertas.js";

const { params, input, shard, expected } = JSON.parse(fs.readFileSync(0, "utf8"));
const actual = consultarProuniOfertasComShard(input, shard, params, {
  catalogoOrigem: "sintetico:ead",
  catalogoSha256: "0".repeat(64),
});
assert.deepEqual(actual, expected);
console.log("GOLDEN_EAD_OK");
"""
    proc = subprocess.run(
        [node, "--input-type=module", "-e", script],
        input=payload,
        text=True,
        capture_output=True,
        cwd=ROOT,
        encoding="utf-8",
    )
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
    assert proc.stdout.strip() == "GOLDEN_EAD_OK"
