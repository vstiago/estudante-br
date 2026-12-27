"""Testes das curvas empíricas reais TRI ENEM 2023-2025 (Issue #86 / WBS 19.2.1)."""

from __future__ import annotations

import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from etl.schema import assert_zero_pii
from etl.validate_catalogs import validate_enem_artifacts

from estudante_br.core.params import load_tri_enem_faixas
from estudante_br.estudo import (
    TriCronogramaInput,
    consultar_curva_empirica,
    estimar_tri_e_cronograma,
    load_enem_tri_curvas_detail,
)

ROOT = Path(__file__).resolve().parent.parent
ENEM_MANIFEST = ROOT / "web" / "data" / "enem-manifest.json"
ENEM_CURVAS_GZ = ROOT / "web" / "data" / "enem-tri-curvas.json.gz"
ENEM_CURVAS_PKG_GZ = ROOT / "src" / "estudante_br" / "data" / "catalogs" / "enem-tri-curvas.json.gz"
PARAMS_JSON = ROOT / "web" / "data" / "params.json"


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


def test_tri_enem_faixas_toml_cobre_0_a_45_real() -> None:
    load_tri_enem_faixas.cache_clear()
    data = load_tri_enem_faixas()
    assert data.meta.edicoes_referencia == "ENEM 2023-2025 (INEP)"
    assert len(data.pontos) == 46
    assert [p.acertos for p in data.pontos] == list(range(46))

    for area in ("lc", "ch", "cn", "mt"):
        meds: list[Decimal] = []
        for pt in data.pontos:
            lo, med, hi = getattr(pt, area)
            assert lo <= med <= hi, f"{area} {pt.acertos}: fora de ordem ({lo}, {med}, {hi})"
            meds.append(med)
        for idx in range(len(meds) - 1):
            assert meds[idx] <= meds[idx + 1], (
                f"{area}: inversão entre {idx} ({meds[idx]}) e {idx + 1} ({meds[idx + 1]})"
            )

    params_payload = json.loads(PARAMS_JSON.read_text(encoding="utf-8"))
    assert params_payload["tri_enem_faixas"] == data.model_dump(mode="json")


def test_enem_tri_curvas_empacotado_e_k_anonymity() -> None:
    assert ENEM_CURVAS_PKG_GZ.exists()
    assert ENEM_CURVAS_PKG_GZ.read_bytes() == ENEM_CURVAS_GZ.read_bytes()

    pkg_payload = load_enem_tri_curvas_detail()
    web_payload = load_enem_tri_curvas_detail(ENEM_CURVAS_GZ)
    assert pkg_payload == web_payload

    assert_zero_pii(pkg_payload, context="enem-tri-curvas.json.gz")
    assert pkg_payload["min_group_n"] >= 10
    faixas = pkg_payload["faixas"]
    assert isinstance(faixas, list)
    assert len(faixas) == 545

    suppressed_count = 0
    for cell in faixas:
        if cell.get("suppressed") is True:
            suppressed_count += 1
            assert cell.get("n") is None
            for k in ("min", "p10", "p25", "p50", "p75", "p90", "max"):
                assert cell.get(k) is None
        else:
            assert cell["n"] >= 10
            assert (
                cell["min"]
                <= cell["p10"]
                <= cell["p25"]
                <= cell["p50"]
                <= cell["p75"]
                <= cell["p90"]
                <= cell["max"]
            )
    assert suppressed_count == 2


def test_benchmarks_empiricos_2023_2025() -> None:
    mt25 = consultar_curva_empirica("MT", 25)
    assert set(mt25.por_ano.keys()) == {"2023", "2024", "2025"}
    mt_2025 = mt25.por_ano["2025"]
    assert mt_2025.n == 40_051
    assert mt_2025.p50 == Decimal("712.50")
    assert mt_2025.amplitude_p90_p10 == mt_2025.p90 - mt_2025.p10
    assert mt_2025.amplitude_p90_p10 == Decimal("33.30")
    assert mt25.delta_25_minus_23 == Decimal("-6.30")
    assert mt25.delta_25_minus_24 == Decimal("-5.60")

    ch25 = consultar_curva_empirica("CH", 25)
    assert ch25.delta_25_minus_23 == Decimal("41.20")
    assert ch25.delta_25_minus_24 == Decimal("26.70")

    cn25 = consultar_curva_empirica("CN", 25)
    assert cn25.delta_25_minus_23 == Decimal("-21.60")
    assert cn25.delta_25_minus_24 == Decimal("3.30")

    # Células suprimidas (n < 10) são omitidas sem expor dados
    lc45 = consultar_curva_empirica("LC", 45)
    assert "2023" not in lc45.por_ano
    assert "2024" in lc45.por_ano
    assert "2025" in lc45.por_ano
    assert lc45.delta_25_minus_23 is None
    assert lc45.delta_25_minus_24 is not None

    mt44 = consultar_curva_empirica("MT", 44)
    assert "2025" not in mt44.por_ano
    assert mt44.delta_25_minus_23 is None
    assert mt44.delta_25_minus_24 is None


def test_consultar_curva_empirica_validacoes() -> None:
    with pytest.raises(ValueError):
        consultar_curva_empirica("XX", 25)
    with pytest.raises(ValueError):
        consultar_curva_empirica("MT", -1)
    with pytest.raises(ValueError):
        consultar_curva_empirica("MT", 46)
    with pytest.raises(ValueError):
        consultar_curva_empirica("MT", True)
    with pytest.raises(ValueError):
        consultar_curva_empirica("MT", 25, curvas_data={"min_group_n": True, "faixas": []})


def test_estimar_tri_e_cronograma_expoe_coorte_alinhada_e_fallback() -> None:
    inp = TriCronogramaInput(acertos_lc=45, acertos_ch=25, acertos_cn=25, acertos_mt=44)
    res = estimar_tri_e_cronograma(inp)
    assert res.edicoes_referencia == "ENEM 2023-2025 (INEP)"
    assert len(res.faixas_areas) == 4
    assert len(res.comparativo_multi_enem) == 4

    for faixa, comp in zip(res.faixas_areas, res.comparativo_multi_enem, strict=True):
        assert faixa.tri_faixa_ano is not None
        assert faixa.tri_p10 is not None
        assert faixa.tri_p50_ref is not None
        assert faixa.tri_p90 is not None
        ref = comp.por_ano[str(faixa.tri_faixa_ano)]
        assert faixa.tri_p10 == ref.p10
        assert faixa.tri_p50_ref == ref.p50
        assert faixa.tri_p90 == ref.p90
        assert faixa.amplitude_p90_p10 == ref.amplitude_p90_p10
        assert faixa.tri_min <= faixa.tri_p10 <= faixa.tri_p50_ref <= faixa.tri_p90 <= faixa.tri_max

    # MT 44 está suprimido em 2025 e deve recuar para 2024 de forma coerente
    assert res.faixas_areas[3].tri_faixa_ano == 2024
    assert res.faixas_areas[1].tri_faixa_ano == 2025

    # Fallback sem células empíricas preserva funcionamento do motor principal
    res_fb = estimar_tri_e_cronograma(inp, curvas_data={"min_group_n": 10, "faixas": []})
    assert len(res_fb.faixas_areas) == 4
    assert res_fb.media_ponderada_min == res.media_ponderada_min
    assert res_fb.media_ponderada_mediana == res.media_ponderada_mediana
    assert res_fb.media_ponderada_max == res.media_ponderada_max
    assert res_fb.ics_conteudo == res.ics_conteudo
    for faixa, comp in zip(res_fb.faixas_areas, res_fb.comparativo_multi_enem, strict=True):
        assert faixa.tri_p10 is None
        assert faixa.tri_p50_ref is None
        assert faixa.tri_p90 is None
        assert faixa.tri_faixa_ano is None
        assert faixa.amplitude_p90_p10 is None
        assert comp.por_ano == {}


def test_tri_curvas_python_js_exact_parity() -> None:
    tri_inp = TriCronogramaInput(acertos_lc=45, acertos_ch=25, acertos_cn=25, acertos_mt=44)
    tri_data = load_tri_enem_faixas().model_dump(mode="json")
    curvas_data = load_enem_tri_curvas_detail()
    py_res = estimar_tri_e_cronograma(tri_inp, curvas_data=curvas_data)
    py_mt25 = consultar_curva_empirica("MT", 25, curvas_data=curvas_data)
    py_ch25 = consultar_curva_empirica("CH", 25, curvas_data=curvas_data)
    py_cn25 = consultar_curva_empirica("CN", 25, curvas_data=curvas_data)
    py_lc45 = consultar_curva_empirica("LC", 45, curvas_data=curvas_data)
    py_mt44 = consultar_curva_empirica("MT", 44, curvas_data=curvas_data)

    payload = {
        "inp": tri_inp.model_dump(mode="json"),
        "tri_data": tri_data,
        "curvas_data": curvas_data,
    }
    js_out = _run_node_json(
        """
import assert from "node:assert/strict";
import fs from "node:fs";
import { consultarCurvaEmpirica, estimarTriECronograma } from "./web/js/tri-cronograma.js";

const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const emptyCurvas = { min_group_n: 10, faixas: [] };

assert.throws(() => consultarCurvaEmpirica("MT", "", payload.curvas_data));
assert.throws(() => consultarCurvaEmpirica("MT", null, payload.curvas_data));
assert.throws(() => consultarCurvaEmpirica("MT", true, payload.curvas_data));
assert.throws(() => consultarCurvaEmpirica("MT", "25", payload.curvas_data));
assert.throws(() => consultarCurvaEmpirica("MT", -1, payload.curvas_data));
assert.throws(() => consultarCurvaEmpirica("MT", 46, payload.curvas_data));
assert.throws(() => consultarCurvaEmpirica("XX", 25, payload.curvas_data));
assert.throws(() => consultarCurvaEmpirica("MT", 25, { min_group_n: true, faixas: [] }));

console.log(JSON.stringify({
  res: estimarTriECronograma(payload.inp, payload.tri_data, payload.curvas_data),
  res_empty: estimarTriECronograma(payload.inp, payload.tri_data, emptyCurvas),
  mt25: consultarCurvaEmpirica("MT", 25, payload.curvas_data),
  ch25: consultarCurvaEmpirica("CH", 25, payload.curvas_data),
  cn25: consultarCurvaEmpirica("CN", 25, payload.curvas_data),
  lc45: consultarCurvaEmpirica("LC", 45, payload.curvas_data),
  mt44: consultarCurvaEmpirica("MT", 44, payload.curvas_data),
}));
""",
        payload,
    )

    for py_f, js_f in zip(py_res.faixas_areas, js_out["res"]["faixas_areas"], strict=True):
        assert js_f["tri_faixa_ano"] == py_f.tri_faixa_ano
        assert js_f["tri_p10"] == (float(py_f.tri_p10) if py_f.tri_p10 is not None else None)
        assert js_f["tri_p50_ref"] == (
            float(py_f.tri_p50_ref) if py_f.tri_p50_ref is not None else None
        )
        assert js_f["tri_p90"] == (float(py_f.tri_p90) if py_f.tri_p90 is not None else None)
        assert js_f["amplitude_p90_p10"] == (
            float(py_f.amplitude_p90_p10) if py_f.amplitude_p90_p10 is not None else None
        )

    for py_c, js_c in (
        (py_mt25, js_out["mt25"]),
        (py_ch25, js_out["ch25"]),
        (py_cn25, js_out["cn25"]),
        (py_lc45, js_out["lc45"]),
        (py_mt44, js_out["mt44"]),
    ):
        assert list(js_c["por_ano"].keys()) == list(py_c.por_ano.keys())
        assert js_c["delta_25_minus_23"] == (
            float(py_c.delta_25_minus_23) if py_c.delta_25_minus_23 is not None else None
        )
        assert js_c["delta_25_minus_24"] == (
            float(py_c.delta_25_minus_24) if py_c.delta_25_minus_24 is not None else None
        )
        for yr, py_yr in py_c.por_ano.items():
            js_yr = js_c["por_ano"][yr]
            assert js_yr["n"] == py_yr.n
            assert js_yr["p10"] == float(py_yr.p10)
            assert js_yr["p50"] == float(py_yr.p50)
            assert js_yr["p90"] == float(py_yr.p90)
            assert js_yr["amplitude_p90_p10"] == float(py_yr.amplitude_p90_p10)

    for js_f in js_out["res_empty"]["faixas_areas"]:
        assert js_f["tri_p10"] is None
        assert js_f["tri_p50_ref"] is None
        assert js_f["tri_p90"] is None
        assert js_f["tri_faixa_ano"] is None
        assert js_f["amplitude_p90_p10"] is None


def test_enem_manifest_artefatos_promovidos_e_validos() -> None:
    manifest = json.loads(ENEM_MANIFEST.read_text(encoding="utf-8"))
    assert sorted(manifest["artefatos"].keys()) == [
        "cadernos",
        "curves",
        "curves_detail",
        "items",
        "percentiles",
        "redacao",
        "skills",
    ]
    summary = validate_enem_artifacts(ENEM_MANIFEST, root_dir=ROOT)
    assert summary["verified_artifacts"] == 7
    assert summary["total_gzip_bytes"] == 240_473
    assert summary["total_gzip_bytes"] < 409_600
    assert summary["suppressed_cells"] == 300
    assert summary["tri_toml_validated"] is True


def test_tri_cronograma_sem_dependencias_pesadas() -> None:
    for mod in ("numpy", "pandas", "scipy", "duckdb", "openpyxl"):
        assert mod not in sys.modules
