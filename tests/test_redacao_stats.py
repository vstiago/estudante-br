"""Testes da tabela empírica redacao_2025_estatisticas.toml (Issue #94 / WBS 19.4.1)."""

from __future__ import annotations

import hashlib
import json
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest
from etl.schema import assert_zero_pii
from etl.validate_catalogs import _assert_zero_copyright, validate_enem_artifacts
from pydantic import ValidationError

from estudante_br.estudo import (
    FAIXAS_REDACAO_ORDEM,
    REDACAO_COMPETENCIAS_ORDEM,
    REDACAO_MAX_TOML_BYTES,
    RedacaoEstatisticas2025,
    comparar_gargalos_redacao,
    load_redacao_2025_estatisticas,
    obter_estatisticas_nota_zero,
)

ROOT = Path(__file__).resolve().parent.parent
REDACAO_TOML = ROOT / "src" / "estudante_br" / "data" / "redacao_2025_estatisticas.toml"
ENEM_MANIFEST = ROOT / "web" / "data" / "enem-manifest.json"


def test_redacao_toml_integridade_manifesto_zero_pii_e_k_anonymity(tmp_path: Path) -> None:
    assert REDACAO_TOML.exists()
    raw_bytes = REDACAO_TOML.read_bytes()
    assert len(raw_bytes) <= REDACAO_MAX_TOML_BYTES
    assert b"\r\n" not in raw_bytes

    manifest = json.loads(ENEM_MANIFEST.read_text(encoding="utf-8"))
    meta_entry = manifest["artefatos"]["redacao"]
    assert meta_entry["filename"] == "src/estudante_br/data/redacao_2025_estatisticas.toml"
    assert meta_entry["sha256"] == hashlib.sha256(raw_bytes).hexdigest()
    assert meta_entry["size_bytes_raw"] == len(raw_bytes)
    assert meta_entry["size_bytes_gzip"] is None

    summary = validate_enem_artifacts(ENEM_MANIFEST, root_dir=ROOT)
    assert summary["verified_artifacts"] == 7
    assert summary["total_gzip_bytes"] == 240_473
    assert summary["total_gzip_bytes"] < 409_600

    parsed = tomllib.loads(raw_bytes.decode("utf-8"))
    assert_zero_pii(parsed, context=REDACAO_TOML.name)
    _assert_zero_copyright(parsed, context=REDACAO_TOML.name)

    stats = load_redacao_2025_estatisticas()
    stats_from_path = load_redacao_2025_estatisticas(REDACAO_TOML)
    assert stats == stats_from_path
    assert stats.meta.ano_referencia == 2025
    assert stats.meta.min_group_n >= 10
    assert "INEP" in stats.meta.nota_zero_pii
    assert meta_entry["count"] == stats.meta.redacoes_validas_n

    min_n = stats.meta.min_group_n
    for st in stats.status.values():
        assert st.n == 0 or st.n >= min_n
    for cod, cs in stats.competencias.items():
        assert cod in REDACAO_COMPETENCIAS_ORDEM
        assert cs.div_av1_av2_n == 0 or cs.div_av1_av2_n >= min_n
        assert cs.div_av1_av2_pairs_n == 0 or cs.div_av1_av2_pairs_n >= min_n
        assert all(b == 0 or b >= min_n for b in cs.distribuicao_0_200)
    for g in stats.gargalos_por_faixa:
        assert g.n >= min_n

    # Arquivo acima de 15 KB deve ser rejeitado
    oversized = tmp_path / "big.toml"
    oversized.write_bytes(b" " * (REDACAO_MAX_TOML_BYTES + 1))
    with pytest.raises(ValueError, match="limite"):
        load_redacao_2025_estatisticas(oversized)

    # TOML malformado e UTF-8 inválido devem falhar explicitamente
    bad_toml = tmp_path / "bad.toml"
    bad_toml.write_text("[meta\nmin_group_n = 10", encoding="utf-8")
    with pytest.raises(tomllib.TOMLDecodeError):
        load_redacao_2025_estatisticas(bad_toml)

    bad_utf8 = tmp_path / "bad_utf8.toml"
    bad_utf8.write_bytes(b"\xff\xfe\x00\x01")
    with pytest.raises(UnicodeDecodeError):
        load_redacao_2025_estatisticas(bad_utf8)

    # Violações de schema, k-anonymity e Zero-PII devem falhar
    bad_k = json.loads(json.dumps(parsed))
    bad_k["status"]["2"]["n"] = 9
    with pytest.raises(ValidationError, match="k-anonymity"):
        RedacaoEstatisticas2025.model_validate(bad_k)

    bad_bool = json.loads(json.dumps(parsed))
    bad_bool["competencias"]["C1"]["distribuicao_0_200"][0] = True
    with pytest.raises(ValidationError, match="inteiro"):
        RedacaoEstatisticas2025.model_validate(bad_bool)

    bad_extra = json.loads(json.dumps(parsed))
    bad_extra["meta"]["campo_extra"] = "invalido"
    with pytest.raises(ValidationError):
        RedacaoEstatisticas2025.model_validate(bad_extra)

    bad_pii = json.loads(json.dumps(parsed))
    bad_pii["meta"]["cpf"] = "123.456.789-01"
    with pytest.raises(ValidationError, match=r"(?i)zero-pii") as exc_pii:
        RedacaoEstatisticas2025.model_validate(bad_pii)
    assert "<chave-omitida>" in str(exc_pii.value)

    bad_missing_comp = json.loads(json.dumps(parsed))
    del bad_missing_comp["competencias"]["C5"]
    with pytest.raises(ValidationError, match="competencias"):
        RedacaoEstatisticas2025.model_validate(bad_missing_comp)

    bad_dup_faixa = json.loads(json.dumps(parsed))
    bad_dup_faixa["gargalos_por_faixa"].append(bad_dup_faixa["gargalos_por_faixa"][0])
    with pytest.raises(ValidationError, match="duplicada"):
        RedacaoEstatisticas2025.model_validate(bad_dup_faixa)

    # Rejeição estrita de bool/float em campos inteiros escalares e bool/NaN/Inf em floats
    for section, field, bad_val in (
        ("meta", "min_group_n", True),
        ("meta", "ano_referencia", 2025.0),
        ("meta", "total_registros", False),
        ("meta", "redacoes_validas_n", 100.5),
        ("avaliadores", "avaliadas_n", True),
        ("avaliadores", "av3_n", 10.0),
        ("avaliadores", "av3_pct", True),
        ("avaliadores", "media_av1", float("nan")),
        ("avaliadores", "media_av2", float("inf")),
        ("avaliadores", "media_av3", float("-inf")),
        ("meta", "media_geral", False),
    ):
        bad_scalar = json.loads(json.dumps(parsed))
        bad_scalar[section][field] = bad_val
        with pytest.raises(ValidationError):
            RedacaoEstatisticas2025.model_validate(bad_scalar)

    bad_st = json.loads(json.dumps(parsed))
    bad_st["status"]["1"]["n"] = True
    with pytest.raises(ValidationError):
        RedacaoEstatisticas2025.model_validate(bad_st)

    bad_st_pct = json.loads(json.dumps(parsed))
    bad_st_pct["status"]["1"]["pct"] = float("nan")
    with pytest.raises(ValidationError):
        RedacaoEstatisticas2025.model_validate(bad_st_pct)

    bad_g_n = json.loads(json.dumps(parsed))
    bad_g_n["gargalos_por_faixa"][0]["n"] = 1000.0
    with pytest.raises(ValidationError):
        RedacaoEstatisticas2025.model_validate(bad_g_n)

    # int finito em campo float continua aceito (comum em literais TOML)
    int_as_float = json.loads(json.dumps(parsed))
    int_as_float["meta"]["media_geral"] = 600
    assert RedacaoEstatisticas2025.model_validate(int_as_float).meta.media_geral == 600.0


def test_redacao_2025_metricas_empiricas_reais() -> None:
    stats = load_redacao_2025_estatisticas()
    av = stats.avaliadores
    assert av.disponivel is True
    assert av.avaliadas_n == 3_457_555
    assert av.av3_pct == pytest.approx(33.1047, abs=0.01)
    assert av.av4_pct == pytest.approx(5.3774, abs=0.01)
    assert av.div_total_gt_100_pct == pytest.approx(32.4496, abs=0.01)
    assert av.div_status_pct == pytest.approx(1.7827, abs=0.01)

    total_status = sum(st.n for st in stats.status.values())
    assert total_status == stats.meta.total_registros
    nao_ausentes = sum(st.n for cod, st in stats.status.items() if cod != "ausente")
    assert nao_ausentes == av.avaliadas_n

    comps = stats.competencias
    assert max(comps, key=lambda c: comps[c].pct_200) == "C5"
    assert max(comps, key=lambda c: comps[c].pct_0) == "C5"
    assert max(comps, key=lambda c: comps[c].div_av1_av2_pct) == "C5"
    assert min(comps, key=lambda c: comps[c].pct_200) == "C1"
    assert comps["C1"].pct_200 == pytest.approx(0.045, abs=0.01)

    for cs in comps.values():
        assert sum(cs.distribuicao_0_200) == stats.meta.redacoes_validas_n

    assert [g.faixa for g in stats.gargalos_por_faixa] == list(FAIXAS_REDACAO_ORDEM)


def test_comparar_gargalos_redacao_perfis_e_desempate() -> None:
    # 440 (<500) -> próxima faixa 500-600
    r440 = comparar_gargalos_redacao([120, 120, 80, 80, 40])
    assert r440.nota_total == 440
    assert r440.faixa_atual == "<500"
    assert r440.proxima_faixa == "500-600"
    assert r440.teto_atingido is False
    assert r440.gargalo_empirico_faixa_atual == "C5"
    assert r440.gargalo_principal is not None
    assert r440.gargalo_principal.codigo == "C5"
    assert r440.gargalo_principal.div_av1_av2_pct == pytest.approx(2.7819)

    # 560 (500-600) -> próxima faixa 600-700
    r560_dict = comparar_gargalos_redacao({"C1": 120, "C2": 120, "C3": 120, "C4": 120, "C5": 80})
    r560_seq = comparar_gargalos_redacao((120, 120, 120, 120, 80))
    assert r560_dict == r560_seq
    assert r560_dict.faixa_atual == "500-600"
    assert r560_dict.proxima_faixa == "600-700"
    assert r560_dict.gargalo_principal is not None
    assert r560_dict.gargalo_principal.codigo == "C5"
    assert r560_dict.gargalo_principal.gap_vs_referencia == pytest.approx(-49.74)

    # 720 (700-800) -> próxima faixa 800+
    r720 = comparar_gargalos_redacao([120, 160, 120, 160, 160])
    assert r720.faixa_atual == "700-800"
    assert r720.proxima_faixa == "800+"
    assert r720.gargalo_empirico_faixa_atual == "C3"
    assert r720.gargalo_principal is not None
    assert r720.gargalo_principal.codigo == "C3"
    assert r720.gargalo_principal.gap_vs_referencia == pytest.approx(-42.91)
    assert [c.codigo for c in r720.competencias] == list(REDACAO_COMPETENCIAS_ORDEM)
    assert [c.gap_vs_referencia for c in r720.ranking_gargalos] == sorted(
        c.gap_vs_referencia for c in r720.ranking_gargalos
    )

    # 920 (800+) -> compara contra média da faixa 800+, chaves minúsculas com espaço
    r920 = comparar_gargalos_redacao({" c1 ": 160, "c2": 200, "c3": 160, "c4": 200, "c5": 200})
    assert r920.faixa_atual == "800+"
    assert r920.proxima_faixa == "800+"
    assert r920.teto_atingido is False
    assert r920.gargalo_principal is not None
    assert r920.gargalo_principal.codigo == "C3"
    assert r920.gargalo_principal.gap_vs_referencia == pytest.approx(-2.91)

    # 0 (<500) -> próxima faixa 500-600
    r0 = comparar_gargalos_redacao([0, 0, 0, 0, 0])
    assert r0.nota_total == 0
    assert r0.faixa_atual == "<500"
    assert r0.proxima_faixa == "500-600"
    assert r0.teto_atingido is False
    assert r0.gargalo_principal is not None
    assert r0.gargalo_principal.codigo == "C2"  # maior média em 500-600 (122.52 -> gap -122.52)

    # 960 (800+) -> teto ainda não atingido; compara contra média da faixa 800+
    r960 = comparar_gargalos_redacao([160, 200, 200, 200, 200])
    assert r960.nota_total == 960
    assert r960.faixa_atual == "800+"
    assert r960.proxima_faixa == "800+"
    assert r960.teto_atingido is False
    assert r960.gargalo_principal is not None
    assert r960.gargalo_principal.codigo == "C1"

    # 1000 -> teto atingido
    r1000 = comparar_gargalos_redacao([200, 200, 200, 200, 200])
    assert r1000.nota_total == 1000
    assert r1000.teto_atingido is True
    assert r1000.gargalo_principal is None
    assert all(c.gap_vs_referencia > 0 for c in r1000.competencias)

    # Faixa ausente em gargalos_por_faixa deve falhar explicitamente
    missing_faixa_payload = load_redacao_2025_estatisticas().model_dump()
    missing_faixa_payload["gargalos_por_faixa"] = [
        row for row in missing_faixa_payload["gargalos_por_faixa"] if row["faixa"] != "600-700"
    ]
    missing_faixa_stats = RedacaoEstatisticas2025.model_validate(missing_faixa_payload)
    with pytest.raises(ValueError, match="ausente"):
        comparar_gargalos_redacao([120, 120, 120, 120, 80], stats=missing_faixa_stats)
    with pytest.raises(ValueError, match="ausente"):
        comparar_gargalos_redacao([120, 120, 120, 120, 120], stats=missing_faixa_stats)

    # Desempate determinístico: menor nota e depois ordem C1..C5
    base_payload = load_redacao_2025_estatisticas().model_dump()
    for row in base_payload["gargalos_por_faixa"]:
        if row["faixa"] == "600-700":
            row["media_c1"] = 120.0
            row["media_c2"] = 160.0
            row["media_c3"] = 160.0
            row["media_c4"] = 160.0
            row["media_c5"] = 160.0
    synth = RedacaoEstatisticas2025.model_validate(base_payload)
    # C1=80 (gap -40), C2=120 (gap -40), C3=120 (gap -40), C4=120, C5=120 -> soma 560
    tie = comparar_gargalos_redacao([80, 120, 120, 120, 120], stats=synth)
    assert [c.codigo for c in tie.ranking_gargalos] == ["C1", "C2", "C3", "C4", "C5"]

    # Mesmo gap com nota menor vencendo mesmo vindo depois em C1..C5
    tie2 = comparar_gargalos_redacao([120, 80, 120, 120, 120], stats=synth)
    assert tie2.ranking_gargalos[0].codigo == "C2"  # gap -80
    for row in base_payload["gargalos_por_faixa"]:
        if row["faixa"] == "600-700":
            row["media_c1"] = 160.0
            row["media_c2"] = 120.0
    synth2 = RedacaoEstatisticas2025.model_validate(base_payload)
    # C1=120 (gap -40), C2=80 (gap -40) -> C2 vence por menor nota
    tie3 = comparar_gargalos_redacao([120, 80, 120, 120, 120], stats=synth2)
    assert tie3.ranking_gargalos[0].codigo == "C2"


def test_comparar_gargalos_redacao_validacoes_negativas() -> None:
    bad_values: tuple[Any, ...] = (True, False, 120.0, "120", None, -40, 240, 100, 150, 1)
    for bad in bad_values:
        with pytest.raises(ValueError):
            comparar_gargalos_redacao([bad, 120, 120, 120, 120])

    with pytest.raises(ValueError, match="desconhecida"):
        comparar_gargalos_redacao({"C1": 120, "C2": 120, "C3": 120, "C4": 120, "C6": 120})
    with pytest.raises(ValueError, match="duplicada"):
        comparar_gargalos_redacao(
            {"C1": 120, "c1": 120, "C2": 120, "C3": 120, "C4": 120, "C5": 120}
        )
    with pytest.raises(ValueError, match="ausentes"):
        comparar_gargalos_redacao({"C1": 120, "C2": 120, "C3": 120, "C4": 120})
    with pytest.raises(ValueError, match="inválida"):
        comparar_gargalos_redacao({1: 120, "C2": 120, "C3": 120, "C4": 120, "C5": 120})  # type: ignore[dict-item]
    with pytest.raises(ValueError, match="5 notas"):
        comparar_gargalos_redacao([120, 120, 120, 120])
    with pytest.raises(ValueError, match="5 notas"):
        comparar_gargalos_redacao([120, 120, 120, 120, 120, 120])
    with pytest.raises(ValueError):
        comparar_gargalos_redacao("12345")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        comparar_gargalos_redacao(b"12345")
    with pytest.raises(ValueError):
        comparar_gargalos_redacao(120)  # type: ignore[arg-type]


def test_obter_estatisticas_nota_zero() -> None:
    causas = obter_estatisticas_nota_zero()
    assert len(causas) == 7
    codigos = [c.codigo for c in causas]
    assert "1" not in codigos
    assert "ausente" not in codigos
    assert [c.pct for c in causas] == sorted((c.pct for c in causas), reverse=True)

    por_cod = {c.codigo: c for c in causas}
    assert por_cod["4"].descricao == "Em branco"
    assert por_cod["4"].pct == pytest.approx(2.3765)
    assert por_cod["4"].pct_sobre_avaliadas == pytest.approx(3.3066, abs=0.001)
    assert por_cod["3"].descricao == "Cópia texto motivador"
    assert por_cod["3"].pct_sobre_avaliadas == pytest.approx(1.5861, abs=0.001)
    assert por_cod["8"].descricao == "Texto insuficiente"
    assert por_cod["8"].pct_sobre_avaliadas == pytest.approx(0.4910, abs=0.001)
    assert por_cod["6"].descricao == "Fuga ao tema"
    assert por_cod["6"].pct_sobre_avaliadas == pytest.approx(0.3926, abs=0.001)

    assert codigos[:4] == ["4", "3", "8", "6"]

    com_todos = obter_estatisticas_nota_zero(incluir_sem_problemas=True, incluir_ausente=True)
    assert len(com_todos) == 9
    por_cod_all = {c.codigo: c for c in com_todos}
    assert por_cod_all["1"].pct_sobre_avaliadas is not None
    assert por_cod_all["ausente"].pct_sobre_avaliadas is None

    # Quando avaliadas_n == 0, pct_sobre_avaliadas deve ser None sem divisão por zero
    zero_av_payload = load_redacao_2025_estatisticas().model_dump()
    zero_av_payload["avaliadores"]["avaliadas_n"] = 0
    zero_av_stats = RedacaoEstatisticas2025.model_validate(zero_av_payload)
    causas_zero_av = obter_estatisticas_nota_zero(stats=zero_av_stats)
    assert len(causas_zero_av) == 7
    assert all(c.pct_sobre_avaliadas is None for c in causas_zero_av)


def test_redacao_stats_sem_dependencias_pesadas() -> None:
    for mod in ("numpy", "pandas", "scipy", "duckdb", "openpyxl"):
        assert mod not in sys.modules
