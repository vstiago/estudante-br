"""Testes das curvas empíricas reais TRI ENEM 2023-2025 (Issue #86 / WBS 19.2.1)."""

from __future__ import annotations

import json
import sys
from decimal import Decimal
from pathlib import Path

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


def test_tri_enem_faixas_toml_cobre_0_a_45_real() -> None:
    load_tri_enem_faixas.cache_clear()
    data = load_tri_enem_faixas()
    assert data.meta.edicoes_referencia == "ENEM 2023-2025 (INEP)"
    assert len(data.pontos) == 46
    assert [p.acertos for p in data.pontos] == list(range(46))

    for area in ("lc", "ch", "cn", "mt"):
        for pt in data.pontos:
            lo, med, hi = getattr(pt, area)
            assert lo <= med <= hi, f"{area} {pt.acertos}: fora de ordem ({lo}, {med}, {hi})"
        # Mediana deve crescer entre 5 e 40 acertos
        med_5 = getattr(data.pontos[5], area)[1]
        med_25 = getattr(data.pontos[25], area)[1]
        med_40 = getattr(data.pontos[40], area)[1]
        assert med_5 < med_25 < med_40


def test_enem_tri_curvas_k_anonymity_e_ordenacao() -> None:
    payload = load_enem_tri_curvas_detail(ENEM_CURVAS_GZ)
    assert_zero_pii(payload, context="enem-tri-curvas.json.gz")
    assert payload["min_group_n"] >= 10
    faixas = payload["faixas"]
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


def test_estimar_tri_e_cronograma_expoe_p10_p90_e_fallback() -> None:
    inp = TriCronogramaInput(acertos_lc=25, acertos_ch=25, acertos_cn=25, acertos_mt=25)
    res = estimar_tri_e_cronograma(inp)
    assert res.edicoes_referencia == "ENEM 2023-2025 (INEP)"
    assert len(res.faixas_areas) == 4
    assert len(res.comparativo_multi_enem) == 4
    for faixa in res.faixas_areas:
        assert faixa.tri_p10 is not None
        assert faixa.tri_p90 is not None
        assert faixa.amplitude_p90_p10 == faixa.tri_p90 - faixa.tri_p10
        assert faixa.tri_min <= faixa.tri_p10 <= faixa.tri_p90 <= faixa.tri_max

    # Fallback sem células empíricas preserva funcionamento do motor principal
    res_fb = estimar_tri_e_cronograma(inp, curvas_data={"min_group_n": 10, "faixas": []})
    assert len(res_fb.faixas_areas) == 4
    assert res_fb.media_ponderada_min == res.media_ponderada_min
    assert res_fb.media_ponderada_mediana == res.media_ponderada_mediana
    assert res_fb.media_ponderada_max == res.media_ponderada_max
    assert res_fb.ics_conteudo == res.ics_conteudo
    for faixa, comp in zip(res_fb.faixas_areas, res_fb.comparativo_multi_enem, strict=True):
        assert faixa.tri_p10 is None
        assert faixa.tri_p90 is None
        assert faixa.amplitude_p90_p10 is None
        assert comp.por_ano == {}


def test_enem_manifest_somente_curves_detail_e_valido() -> None:
    manifest = json.loads(ENEM_MANIFEST.read_text(encoding="utf-8"))
    assert list(manifest["artefatos"].keys()) == ["curves_detail"]
    summary = validate_enem_artifacts(ENEM_MANIFEST, root_dir=ROOT)
    assert summary["verified_artifacts"] == 1
    assert summary["total_gzip_bytes"] < 409_600
    assert summary["suppressed_cells"] == 2
    assert summary["tri_toml_validated"] is True


def test_tri_cronograma_sem_dependencias_pesadas() -> None:
    for mod in ("numpy", "pandas", "scipy", "duckdb", "openpyxl"):
        assert mod not in sys.modules
