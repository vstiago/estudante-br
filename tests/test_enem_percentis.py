"""Testes da tabela compacta de percentis reais ENEM (Issue #87 / WBS 19.2.2)."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from etl.schema import assert_zero_pii
from etl.validate_catalogs import validate_enem_artifacts

from estudante_br.estudo import (
    VALID_PERCENTIS_ANOS,
    VALID_PERCENTIS_PROVAS,
    VALID_PERCENTIS_UFS,
    comparar_forca_relativa_multi_enem,
    consultar_percentil_enem,
    load_enem_percentis,
)

ROOT = Path(__file__).resolve().parent.parent
ENEM_MANIFEST = ROOT / "web" / "data" / "enem-manifest.json"
ENEM_PCT_GZ = ROOT / "web" / "data" / "enem-percentis.json.gz"
ENEM_PCT_PKG_GZ = ROOT / "src" / "estudante_br" / "data" / "catalogs" / "enem-percentis.json.gz"


def _run_node_json(script: str, payload: dict[str, Any]) -> Any:
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=ROOT,
        check=False,
    )
    assert proc.returncode == 0, f"node failed:\nSTDERR: {proc.stderr}\nSTDOUT: {proc.stdout}"
    return json.loads(proc.stdout)


def test_enem_percentis_empacotado_sha256_e_k_anonymity() -> None:
    assert ENEM_PCT_GZ.exists()
    assert ENEM_PCT_PKG_GZ.exists()
    web_bytes = ENEM_PCT_GZ.read_bytes()
    pkg_bytes = ENEM_PCT_PKG_GZ.read_bytes()
    assert pkg_bytes == web_bytes

    manifest = json.loads(ENEM_MANIFEST.read_text(encoding="utf-8"))
    pct_meta = manifest["artefatos"]["percentiles"]
    assert hashlib.sha256(web_bytes).hexdigest() == pct_meta["sha256"]
    assert len(web_bytes) == pct_meta["size_bytes_gzip"]

    summary = validate_enem_artifacts(ENEM_MANIFEST, root_dir=ROOT)
    assert summary["verified_artifacts"] == 2
    assert summary["total_gzip_bytes"] < 409_600

    pkg_data = load_enem_percentis()
    web_data = load_enem_percentis(ENEM_PCT_GZ)
    assert pkg_data == web_data
    assert_zero_pii(pkg_data, context="enem-percentis.json.gz")
    assert pkg_data["min_group_n"] >= 10
    grid = pkg_data["percentis"]
    assert len(grid) == 100
    assert grid[0] == 1
    assert grid[49] == 50
    assert grid[-1] == 99.5

    for yr in ("2023", "2024", "2025"):
        assert yr in pkg_data["anos"]
        for prova in VALID_PERCENTIS_PROVAS:
            scopes = pkg_data["anos"][yr][prova]
            assert "BR" in scopes
            for uf in VALID_PERCENTIS_UFS:
                assert uf in scopes
            for cell in scopes.values():
                if cell.get("suppressed") is True:
                    assert cell.get("n") is None
                    assert cell.get("q") is None
                else:
                    if not cell.get("n_omitted_differencing"):
                        assert cell["n"] >= 10
                    q_vals = cell["q"]
                    assert len(q_vals) == 100
                    assert all(q_vals[i] <= q_vals[i + 1] for i in range(99))

    m5_25_br = pkg_data["anos"]["2025"]["MEDIA_5"]["BR"]["q"]
    assert m5_25_br[49] == pytest.approx(533.6, abs=0.1)
    assert m5_25_br[89] == pytest.approx(660.2, abs=0.1)
    assert m5_25_br[98] == pytest.approx(753.7, abs=0.1)


def test_consultar_percentil_interpolacao_e_escopos() -> None:
    # Abaixo de P1
    low = consultar_percentil_enem(300.0, "MEDIA_5", 2025)
    assert low.escopo == "BR"
    assert low.suppressed is False
    assert low.percentil == Decimal("1.00")
    assert low.top_pct == Decimal("99.00")
    assert low.posicao_faixa == "abaixo_p1"
    assert low.n is not None and low.n >= 10

    # Exato em P50
    mid = consultar_percentil_enem(533.6, "MEDIA_5", 2025, uf="BR")
    assert mid.percentil == Decimal("50.00")
    assert mid.top_pct == Decimal("50.00")
    assert mid.posicao_faixa == "exato"

    # Interpolado entre P50 (533.6) e P51 (535.8)
    between = consultar_percentil_enem(534.7, "MEDIA_5", 2025, uf="")
    assert between.escopo == "BR"
    assert between.percentil == Decimal("50.50")
    assert between.top_pct == Decimal("49.50")
    assert between.posicao_faixa == "interpolado"

    # Acima de P99.5
    high = consultar_percentil_enem(900.0, "MEDIA_5", 2025)
    assert high.percentil == Decimal("99.50")
    assert high.top_pct == Decimal("0.50")
    assert high.posicao_faixa == "acima_p99_5"

    # Platô em Redação (600.0 cobre P45..P50 -> ECDF contínua à direita dá P50)
    red_eq = consultar_percentil_enem(600, "RED", 2025)
    assert red_eq.percentil == Decimal("50.00")
    assert red_eq.posicao_faixa == "exato"

    red_mid = consultar_percentil_enem(610, "RED", 2025)
    assert red_mid.percentil == Decimal("50.50")
    assert red_mid.posicao_faixa == "interpolado"

    # Escopo UF normalizado (case-insensitive)
    sp = consultar_percentil_enem(553.4, "mt", 2025, uf=" sp ")
    assert sp.prova == "MT"
    assert sp.escopo == "SP"
    assert sp.percentil == Decimal("50.00")
    assert sp.n == 514_500


def test_consultar_percentil_supressao_e_differencing() -> None:
    synthetic: dict[str, Any] = {
        "min_group_n": 10,
        "percentis": [1, 50, 99.5],
        "anos": {
            "2025": {
                "MT": {
                    "BR": {
                        "n": None,
                        "n_omitted_differencing": True,
                        "q": [400.0, 500.0, 800.0],
                    },
                    "RR": {"suppressed": True, "n": None, "q": None},
                    "AC": {"n": 9, "q": [400.0, 500.0, 800.0]},
                    "SP": {
                        "n": None,
                        "n_omitted_differencing": True,
                        "q": [400.0, 500.0, 800.0],
                    },
                }
            }
        },
    }
    br = consultar_percentil_enem(500, "MT", 2025, "BR", data=synthetic)
    assert br.suppressed is False
    assert br.n is None
    assert br.n_omitted_differencing is True
    assert br.percentil == Decimal("50.00")
    assert br.top_pct == Decimal("50.00")

    rr = consultar_percentil_enem(500, "MT", 2025, "RR", data=synthetic)
    assert rr.suppressed is True
    assert rr.percentil is None
    assert rr.top_pct is None
    assert rr.n is None
    assert rr.posicao_faixa == "suprimido"

    ac = consultar_percentil_enem(500, "MT", 2025, "AC", data=synthetic)
    assert ac.suppressed is True
    assert ac.percentil is None

    with pytest.raises(ValueError):
        consultar_percentil_enem(500, "MT", 2025, "SP", data=synthetic)

    # n exposto junto de n_omitted_differencing=True deve falhar (fail-closed)
    bad_diff_with_n: dict[str, Any] = {
        "min_group_n": 10,
        "percentis": [1, 50, 99.5],
        "anos": {
            "2025": {
                "MT": {
                    "BR": {
                        "n": 1000,
                        "n_omitted_differencing": True,
                        "q": [400.0, 500.0, 800.0],
                    }
                }
            }
        },
    }
    with pytest.raises(ValueError):
        consultar_percentil_enem(500, "MT", 2025, "BR", data=bad_diff_with_n)

    # n_omitted_differencing não-booleano deve falhar
    bad_diff_type: dict[str, Any] = {
        "min_group_n": 10,
        "percentis": [1, 50, 99.5],
        "anos": {
            "2025": {
                "MT": {
                    "BR": {
                        "n": None,
                        "n_omitted_differencing": "true",
                        "q": [400.0, 500.0, 800.0],
                    }
                }
            }
        },
    }
    with pytest.raises(ValueError):
        consultar_percentil_enem(500, "MT", 2025, "BR", data=bad_diff_type)

    # q não monotônico deve falhar
    non_mono_q: dict[str, Any] = {
        "min_group_n": 10,
        "percentis": [1, 50, 99.5],
        "anos": {
            "2025": {
                "MT": {
                    "BR": {
                        "n": 100,
                        "q": [400.0, 520.0, 500.0],
                    }
                }
            }
        },
    }
    with pytest.raises(ValueError):
        consultar_percentil_enem(500, "MT", 2025, "BR", data=non_mono_q)

    # Payload não-dict deve falhar
    with pytest.raises(ValueError):
        consultar_percentil_enem(500, "MT", 2025, "BR", data=[])  # type: ignore[arg-type]


def test_consultar_percentil_validacoes_estritas() -> None:
    for bad_nota in (
        True,
        False,
        "533.6",
        None,
        float("nan"),
        float("inf"),
        float("-inf"),
        Decimal("NaN"),
        Decimal("Infinity"),
        -1,
        1001,
        1000.0001,
    ):
        with pytest.raises(ValueError):
            consultar_percentil_enem(bad_nota, "MEDIA_5", 2025)  # type: ignore[arg-type]

    for bad_prova in ("XX", "", 123, True):
        with pytest.raises(ValueError):
            consultar_percentil_enem(500, bad_prova, 2025)  # type: ignore[arg-type]

    for bad_ano in (2022, 2026, True, "2025"):
        with pytest.raises(ValueError):
            consultar_percentil_enem(500, "MEDIA_5", bad_ano)  # type: ignore[arg-type]

    for bad_uf in ("XX", "BRA", 123, True):
        with pytest.raises(ValueError):
            consultar_percentil_enem(500, "MEDIA_5", 2025, uf=bad_uf)  # type: ignore[arg-type]

    with pytest.raises(ValueError):
        consultar_percentil_enem(
            500,
            "MEDIA_5",
            2025,
            data={"min_group_n": True, "percentis": [1, 50, 99.5], "anos": {}},
        )


def test_comparar_forca_relativa_multi_enem() -> None:
    # Em 2024, P50 de MEDIA_5 BR = 539.8; em 2023 P50 = 543.4; em 2025 P50 = 533.6
    comp = comparar_forca_relativa_multi_enem(539.8, "MEDIA_5")
    assert comp.escopo == "BR"
    assert set(comp.por_ano.keys()) == {str(a) for a in VALID_PERCENTIS_ANOS}
    p23 = comp.por_ano["2023"].percentil
    p24 = comp.por_ano["2024"].percentil
    p25 = comp.por_ano["2025"].percentil
    assert p23 is not None and p24 is not None and p25 is not None
    assert p23 < p24 < p25
    assert p24 == Decimal("50.00")
    assert comp.melhor_ano == 2025
    assert comp.delta_percentil_25_minus_23 == p25 - p23
    assert comp.delta_percentil_25_minus_24 == p25 - p24


def test_enem_percentis_python_js_exact_parity() -> None:
    data = load_enem_percentis()
    cases = [
        (0.0, "MEDIA_5", 2025, None),
        (300.0, "MEDIA_5", 2025, None),
        (533.6, "MEDIA_5", 2025, "BR"),
        (534.7, "MEDIA_5", 2025, ""),
        (900.0, "MEDIA_5", 2025, "BR"),
        (1000.0, "MEDIA_5", 2025, "BR"),
        (600.0, "RED", 2025, "BR"),
        (610.0, "RED", 2025, "BR"),
        (553.4, "MT", 2025, "SP"),
        (1e-7, "LC", 2023, "MG"),
    ]
    synthetic: dict[str, Any] = {
        "min_group_n": 10,
        "percentis": [1, 50, 99.5],
        "anos": {
            "2025": {
                "MT": {
                    "BR": {
                        "n": None,
                        "n_omitted_differencing": True,
                        "q": [400.0, 500.0, 800.0],
                    },
                    "RR": {"suppressed": True, "n": None, "q": None},
                    "AC": {"n": 9, "q": [400.0, 500.0, 800.0]},
                    "SP": {
                        "n": None,
                        "n_omitted_differencing": True,
                        "q": [400.0, 500.0, 800.0],
                    },
                }
            }
        },
    }
    synth_cases = [
        (500.0, "MT", 2025, "BR"),
        (500.0, "MT", 2025, "RR"),
        (500.0, "MT", 2025, "AC"),
    ]
    py_results = [
        consultar_percentil_enem(n, p, a, u, data=data).model_dump(mode="json")
        for n, p, a, u in cases
    ]
    py_synth_results = [
        consultar_percentil_enem(n, p, a, u, data=synthetic).model_dump(mode="json")
        for n, p, a, u in synth_cases
    ]
    py_comp_br = comparar_forca_relativa_multi_enem(539.8, "MEDIA_5", None, data=data).model_dump(
        mode="json"
    )
    py_comp_sp = comparar_forca_relativa_multi_enem(650.0, "MT", "SP", data=data).model_dump(
        mode="json"
    )

    payload = {
        "data": data,
        "cases": cases,
        "synthetic": synthetic,
        "synth_cases": synth_cases,
    }
    js_out = _run_node_json(
        """
import assert from "node:assert/strict";
import fs from "node:fs";
import {
  compararForcaRelativaMultiEnem,
  consultarPercentilEnem,
} from "./web/js/enem-percentis.js";

const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const d = payload.data;
const s = payload.synthetic;

const badNotas = [
  true, false, "533.6", null, undefined,
  NaN, Infinity, -Infinity, -1, 1001, 1000.0001,
];
for (const bad of badNotas) {
  assert.throws(() => consultarPercentilEnem(bad, "MEDIA_5", 2025, "BR", d));
}
assert.throws(() => consultarPercentilEnem(500, "XX", 2025, "BR", d));
assert.throws(() => consultarPercentilEnem(500, "MEDIA_5", 2026, "BR", d));
assert.throws(() => consultarPercentilEnem(500, "MEDIA_5", true, "BR", d));
assert.throws(() => consultarPercentilEnem(500, "MEDIA_5", 2025, "XX", d));
assert.throws(() => consultarPercentilEnem(500, "MEDIA_5", 2025, true, d));
assert.throws(() => consultarPercentilEnem(500, "MT", 2025, "SP", s));
assert.throws(() => consultarPercentilEnem(500, "MEDIA_5", 2025, "BR", []));
const badMinN = { min_group_n: true, percentis: [1, 50, 99.5], anos: {} };
assert.throws(() => consultarPercentilEnem(500, "MEDIA_5", 2025, "BR", badMinN));
const badDiffN = {
  min_group_n: 10,
  percentis: [1, 50, 99.5],
  anos: { "2025": { MT: { BR: { n: 1000, n_omitted_differencing: true, q: [400, 500, 800] } } } },
};
assert.throws(() => consultarPercentilEnem(500, "MT", 2025, "BR", badDiffN));
const badDiffBool = {
  min_group_n: 10,
  percentis: [1, 50, 99.5],
  anos: { "2025": { MT: { BR: { n: null, n_omitted_differencing: "true", q: [400, 500, 800] } } } },
};
assert.throws(() => consultarPercentilEnem(500, "MT", 2025, "BR", badDiffBool));
const nonMonoQ = {
  min_group_n: 10,
  percentis: [1, 50, 99.5],
  anos: { "2025": { MT: { BR: { n: 100, q: [400, 520, 500] } } } },
};
assert.throws(() => consultarPercentilEnem(500, "MT", 2025, "BR", nonMonoQ));

const results = payload.cases.map(([n, p, a, u]) => consultarPercentilEnem(n, p, a, u, d));
const synthResults = payload.synth_cases.map(([n, p, a, u]) =>
  consultarPercentilEnem(n, p, a, u, s),
);
console.log(JSON.stringify({
  results,
  synth_results: synthResults,
  comp_br: compararForcaRelativaMultiEnem(539.8, "MEDIA_5", null, d),
  comp_sp: compararForcaRelativaMultiEnem(650.0, "MT", "SP", d),
}));
""",
        payload,
    )

    for py_r, js_r in zip(
        py_results + py_synth_results,
        js_out["results"] + js_out["synth_results"],
        strict=True,
    ):
        assert js_r["nota"] == float(Decimal(py_r["nota"]))
        assert js_r["prova"] == py_r["prova"]
        assert js_r["ano"] == py_r["ano"]
        assert js_r["escopo"] == py_r["escopo"]
        assert js_r["suppressed"] == py_r["suppressed"]
        assert js_r["n"] == py_r["n"]
        assert js_r["n_omitted_differencing"] == py_r["n_omitted_differencing"]
        assert js_r["posicao_faixa"] == py_r["posicao_faixa"]
        assert js_r["percentil"] == (
            float(Decimal(py_r["percentil"])) if py_r["percentil"] is not None else None
        )
        assert js_r["top_pct"] == (
            float(Decimal(py_r["top_pct"])) if py_r["top_pct"] is not None else None
        )

    for py_c, js_c in ((py_comp_br, js_out["comp_br"]), (py_comp_sp, js_out["comp_sp"])):
        assert js_c["nota"] == float(Decimal(py_c["nota"]))
        assert js_c["prova"] == py_c["prova"]
        assert js_c["escopo"] == py_c["escopo"]
        assert js_c["melhor_ano"] == py_c["melhor_ano"]
        assert js_c["delta_percentil_25_minus_23"] == (
            float(Decimal(py_c["delta_percentil_25_minus_23"]))
            if py_c["delta_percentil_25_minus_23"] is not None
            else None
        )
        assert js_c["delta_percentil_25_minus_24"] == (
            float(Decimal(py_c["delta_percentil_25_minus_24"]))
            if py_c["delta_percentil_25_minus_24"] is not None
            else None
        )
        for yr, py_yr in py_c["por_ano"].items():
            js_yr = js_c["por_ano"][yr]
            assert js_yr["suppressed"] == py_yr["suppressed"]
            assert js_yr["n"] == py_yr["n"]
            assert js_yr["n_omitted_differencing"] == py_yr["n_omitted_differencing"]
            assert js_yr["posicao_faixa"] == py_yr["posicao_faixa"]
            assert js_yr["percentil"] == (
                float(Decimal(py_yr["percentil"])) if py_yr["percentil"] is not None else None
            )
            assert js_yr["top_pct"] == (
                float(Decimal(py_yr["top_pct"])) if py_yr["top_pct"] is not None else None
            )


def test_tri_percentis_sem_dependencias_pesadas() -> None:
    for mod in ("numpy", "pandas", "scipy", "duckdb", "openpyxl"):
        assert mod not in sys.modules
