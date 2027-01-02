"""Testes unitários do compilador ETL MVP ProUni (WBS 20.2.2)."""

from __future__ import annotations

import ast
import gzip
import hashlib
import json
from pathlib import Path

import pytest
from etl.compile_prouni_uf import (
    ALL_BR_UFS,
    RawProuniOfferRow,
    compile_prouni_catalog,
    deduplicate_emec_cadastro,
    load_prouni_input_rows,
    parse_prouni_cutoff,
)
from etl.emec_quality import EmecCadastroEntry, QualityRecord

ROOT = Path(__file__).resolve().parent.parent
FIXTURES_DIR = ROOT / "tests" / "fixtures"

CSV_HEADER = (
    "ANO;SEMESTRE;CO_IES;NO_IES;SG_IES;CO_CURSO;NO_CURSO;DS_GRAU;CO_LOCAL_OFERTA;"
    "NO_LOCAL_OFERTA;CO_MUNICIPIO_IBGE;NO_MUNICIPIO;SG_UF;DS_TURNO;"
    "DS_MODALIDADE_ENSINO;TP_BOLSA;DS_MODALIDADE_CONCORRENCIA;QT_BOLSAS_OFERTADAS;"
    "QT_BOLSAS_OCUPADAS;NU_NOTA_CORTE_CHAMADA_1;NU_NOTA_CORTE_CHAMADA_2;"
    "NU_NOTA_CORTE_LISTA_ESPERA;IN_PROCESSO_SELETIVO_PROPRIO"
)


def _csv_row(
    *,
    ano: int = 2026,
    sem: int = 2,
    co_ies: int = 9001,
    co_curso: str = "90010",
    uf: str = "SP",
    ensino: str = "Presencial",
    bolsa: str = "Integral",
    c1: str = "650,50",
) -> str:
    return (
        f"{ano};{sem};{co_ies};IES Exemplo;IEX;{co_curso};Direito;Bacharelado;1;"
        f"Campus Sede;3550308;São Paulo;{uf};Noturno;{ensino};{bolsa};AC;4;3;{c1};;;0"
    )


def test_compile_27_ufs_deterministic_and_null_preserved(tmp_path: Path) -> None:
    in_dir = tmp_path / "in"
    in_dir.mkdir()
    lines = [CSV_HEADER]
    for i, uf in enumerate(ALL_BR_UFS):
        c1 = "" if i == 0 else "650,50"
        lines.append(_csv_row(co_ies=9000 + i, co_curso=str(90000 + i), uf=uf, c1=c1))
        lines.append(
            _csv_row(
                ano=2026,
                sem=1,
                co_ies=9000 + i,
                co_curso=str(90000 + i),
                uf=uf,
                c1="640,00",
            )
        )
    # Linha EaD deve ser ignorada no MVP padrão (include_ead=False)
    lines.append(_csv_row(co_ies=9999, co_curso="99999", uf="SP", ensino="EaD", c1="510,00"))
    (in_dir / "prouni.csv").write_text("\n".join(lines) + "\n", encoding="utf-8-sig")

    rows_mvp = load_prouni_input_rows(in_dir, include_ead=False)
    assert len(rows_mvp) == 54
    rows_ead = load_prouni_input_rows(in_dir, include_ead=True)
    assert len(rows_ead) == 55

    q_recs = [
        QualityRecord(kind="igc", year=2023, co_ies=9000 + i, co_curso=None, faixa=4, continuo=3.5)
        for i in range(len(ALL_BR_UFS))
    ]
    out_a = tmp_path / "out_a"
    out_b = tmp_path / "out_b"
    res_a = compile_prouni_catalog(
        rows_mvp,
        output_dir=out_a,
        quality_records=q_recs,
        generated_at="2027-01-10T12:00:00Z",
    )
    res_b = compile_prouni_catalog(
        rows_mvp,
        output_dir=out_b,
        quality_records=q_recs,
        generated_at="2027-01-10T12:00:00Z",
    )
    man_a = res_a["manifest"]
    man_b = res_b["manifest"]
    assert man_a["total_ufs"] == 27
    assert man_a["total_ofertas"] == 27
    assert man_a["regime_cotas_por_edicao"] == {
        "2026-1": "fila_exclusiva",
        "2026-2": "cascata_ac",
    }
    assert man_a["emec_cobertura_ies_pct"] == 100.0
    assert man_a["ufs"] == man_b["ufs"]

    # Corte vazio em AC 2026-2 permanece None (nunca 0)
    ac_shard = json.loads(gzip.decompress((out_a / "prouni-AC.json.gz").read_bytes()))
    c1_ac = ac_shard["ofertas"][0][11]["cortes_chamada_1"]["0"]
    assert c1_ac == [640.0, None]
    assert ac_shard["ofertas"][0][11]["semestres_ofertados"]["0"] == [0, 1]

    from etl.validate_catalogs import validate_prouni_catalog

    val_27 = validate_prouni_catalog(
        out_a / "prouni-manifest.json", prouni_dir=out_a, allow_partial_ufs=False
    )
    assert val_27["verified_shards"] == 27
    assert val_27["total_ofertas"] == 27


def test_parse_cutoff_and_pii_guards(tmp_path: Path) -> None:
    assert parse_prouni_cutoff("", context="t") is None
    assert parse_prouni_cutoff("null", context="t") is None
    assert parse_prouni_cutoff("450,00", context="t") == 450.0
    assert parse_prouni_cutoff("1000.00", context="t") == 1000.0
    for bad in ("0", "449.99", "1000.01"):
        with pytest.raises(ValueError, match="piso legal"):
            parse_prouni_cutoff(bad, context="t")

    in_dir = tmp_path / "pii"
    in_dir.mkdir()
    (in_dir / "bad.csv").write_text(
        f"{CSV_HEADER};CPF_BENEFICIARIO_BOLSA\n{_csv_row()};00000000000\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Zero-PII"):
        load_prouni_input_rows(in_dir)


def test_emec_deduplication_and_reconciliation(tmp_path: Path) -> None:
    cad = [
        EmecCadastroEntry(
            co_ies=100,
            co_curso=555,
            no_ies="Faculdade Teste",
            no_curso="Direito",
            municipio="Brasília",
            uf="DF",
        ),
        EmecCadastroEntry(
            co_ies=100,
            co_curso=555,
            no_ies="Faculdade Teste",
            no_curso="Direito",
            municipio="Brasília",
            uf="DF",
        ),
    ]
    dedup = deduplicate_emec_cadastro(cad)
    assert len(dedup) == 1

    row = RawProuniOfferRow(
        edicao="2026-2",
        co_ies=100,
        no_ies="Faculdade Teste",
        sg_ies="FT",
        co_curso=None,
        no_curso="direito",
        ds_grau="Bacharelado",
        no_local_oferta="Campus 1",
        co_municipio_ibge=5300108,
        no_municipio="brasilia",
        sg_uf="DF",
        ds_turno="Noturno",
        ds_modalidade_ensino="Presencial",
        tipo_bolsa="I",
        modalidade_concorrencia="AC",
        bolsas_ofertadas=2,
        bolsas_ocupadas=2,
        corte_chamada_1=650.0,
        corte_chamada_2=None,
        corte_lista_espera=None,
        sel_proprio=0,
    )
    out = tmp_path / "rec"
    res = compile_prouni_catalog(
        [row],
        output_dir=out,
        emec_cadastro=cad,
        allow_partial_ufs=True,
        generated_at="2027-01-10T12:00:00Z",
    )
    assert res["reconciliation"]["matched_by_name"] == 1
    assert res["manifest"]["total_ofertas"] == 1


def test_curated_df_fixture_covers_required_scenarios() -> None:
    man_path = FIXTURES_DIR / "prouni_manifest_sample.json"
    shard_path = FIXTURES_DIR / "prouni_DF_sample.json.gz"
    manifest = json.loads(man_path.read_text(encoding="utf-8"))
    gz_bytes = shard_path.read_bytes()

    assert "sintética" in manifest["fonte"].lower()
    assert manifest["status"] == "ok"
    assert manifest["total_ufs"] == 1
    assert manifest["emec_cobertura_ies_pct"] == 100.0
    df_entry = manifest["ufs"]["DF"]
    assert df_entry["sha256"] == hashlib.sha256(gz_bytes).hexdigest()
    assert df_entry["size_bytes"] == len(gz_bytes)
    assert df_entry["total_ofertas"] == 7
    assert df_entry["total_ies"] == 3
    assert df_entry["ofertas_com_corte"] == 6

    shard = json.loads(gzip.decompress(gz_bytes).decode("utf-8"))
    tipos = {of[10] for of in shard["ofertas"]}
    assert tipos == {"I", "P"}
    assert set(shard["tables"]["ensino"]) == {"Presencial", "Semipresencial"}
    assert any(of[11]["vagas_ult_edicao"]["0"] <= 2 for of in shard["ofertas"])
    assert any(all(c is None for c in of[11]["cortes_chamada_1"]["0"]) for of in shard["ofertas"])
    faixas_ies = {v[0] for v in shard["qualidade_ies"].values()}
    assert 2 in faixas_ies and "SC" in faixas_ies and 4 in faixas_ies
    assert any(v[5] == 1 for v in shard["qualidade_cursos"].values())

    from etl.validate_catalogs import validate_prouni_catalog

    val_df = validate_prouni_catalog(man_path, prouni_dir=FIXTURES_DIR, allow_partial_ufs=True)
    assert val_df["verified_shards"] == 1
    assert val_df["total_ofertas"] == 7


def test_compile_prouni_uf_has_no_top_level_heavy_imports() -> None:
    tree = ast.parse((ROOT / "etl/compile_prouni_uf.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".")[0] not in {"duckdb", "openpyxl"}
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert node.module.split(".")[0] not in {"duckdb", "openpyxl"}
