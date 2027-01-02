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


def test_b1_b2_b3_and_edge_cases(tmp_path: Path) -> None:
    import io
    import zipfile

    from etl.compile_prouni_uf import normalize_ensino, normalize_modalidade_concorrencia

    # B-1: NaN / inf rejeitados explicitamente
    for bad in ("NaN", "nan", "inf", "-inf", "Infinity"):
        with pytest.raises(ValueError, match="piso legal"):
            parse_prouni_cutoff(bad, context="b1")

    # B-2: variantes acentuadas PT-BR normalizadas via fold_text
    assert normalize_ensino("Educação a Distância") == "EaD"
    assert normalize_ensino("Educação à Distância") == "EaD"
    assert normalize_ensino("Curso a distância") == "EaD"
    assert normalize_ensino("Híbrido") == "Semipresencial"
    assert normalize_modalidade_concorrencia("Ampla Concorrência") == "AC"
    assert normalize_modalidade_concorrencia("Indígena") == "PPI"
    assert normalize_modalidade_concorrencia("Pessoa com Deficiência") == "PCD"
    assert normalize_modalidade_concorrencia("Deficiência") == "PCD"

    # B-3: duplicata (offer_key, modalidade, edicao) rejeitada explicitamente
    dup_row = RawProuniOfferRow(
        edicao="2026-2",
        co_ies=100,
        no_ies="Faculdade Teste",
        sg_ies="FT",
        co_curso=555,
        no_curso="Direito",
        ds_grau="Bacharelado",
        no_local_oferta="Campus 1",
        co_municipio_ibge=5300108,
        no_municipio="Brasília",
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
    with pytest.raises(ValueError, match="duplicada"):
        compile_prouni_catalog(
            [dup_row, dup_row],
            output_dir=tmp_path / "dup",
            allow_partial_ufs=True,
            generated_at="2027-01-10T12:00:00Z",
        )

    # CSV latin-1 com delimitador ',' e decimal com ponto
    lat_dir = tmp_path / "latin1"
    lat_dir.mkdir()
    hdr_comma = CSV_HEADER.replace(";", ",")
    row_comma = (
        "2026,2,9001,Instituição São José,ISJ,90010,Direito,Bacharelado,1,"
        "Campus Central,3550308,São Paulo,SP,Noturno,Presencial,Integral,"
        "Pessoa com Deficiência,4,3,652.75,,,0"
    )
    (lat_dir / "prouni_l1.csv").write_bytes(f"{hdr_comma}\n{row_comma}\n".encode("latin-1"))
    l1_rows = load_prouni_input_rows(lat_dir)
    assert len(l1_rows) == 1
    assert l1_rows[0].corte_chamada_1 == 652.75
    assert l1_rows[0].modalidade_concorrencia == "PCD"
    assert l1_rows[0].no_ies == "Instituição São José"

    # warning para co_curso=None não conciliado
    missing_row = RawProuniOfferRow(
        edicao="2026-2",
        co_ies=100,
        no_ies="Faculdade Sem Curso",
        sg_ies="FSC",
        co_curso=None,
        no_curso="Inexistente",
        ds_grau="Bacharelado",
        no_local_oferta="Campus 1",
        co_municipio_ibge=5300108,
        no_municipio="Brasília",
        sg_uf="DF",
        ds_turno="Noturno",
        ds_modalidade_ensino="Presencial",
        tipo_bolsa="I",
        modalidade_concorrencia="AC",
        bolsas_ofertadas=2,
        bolsas_ocupadas=None,
        corte_chamada_1=620.0,
        corte_chamada_2=None,
        corte_lista_espera=None,
        sel_proprio=None,
    )
    res_unm = compile_prouni_catalog(
        [dup_row, missing_row],
        output_dir=tmp_path / "unm",
        allow_partial_ufs=True,
        generated_at="2027-01-10T12:00:00Z",
    )
    assert any("co_curso ausente" in w for w in res_unm["warnings"])

    # Filename inseguro rejeitado
    with pytest.raises(ValueError, match="inseguro"):
        compile_prouni_catalog(
            [dup_row],
            output_dir=tmp_path / "bad_name",
            allow_partial_ufs=True,
            manifest_filename="../escape.json",
        )

    # XLSX com 0 linhas de dados ainda bloqueia cabeçalho PII
    xlsx_dir = tmp_path / "xlsx_pii"
    xlsx_dir.mkdir()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetData><row r="1">'
            '<c r="A1" t="s"><v>0</v></c>'
            '<c r="B1" t="s"><v>1</v></c>'
            "</row></sheetData></worksheet>",
        )
        zf.writestr(
            "xl/sharedStrings.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            "<si><t>CO_IES</t></si><si><t>CPF_BENEFICIARIO_BOLSA</t></si></sst>",
        )
    (xlsx_dir / "empty_pii.xlsx").write_bytes(buf.getvalue())
    with pytest.raises(ValueError, match="Zero-PII"):
        load_prouni_input_rows(xlsx_dir)


def test_lai_source_format_calls_ocupacao_and_fixture(tmp_path: Path) -> None:
    from etl.validate_catalogs import validate_prouni_catalog

    lai_dir = tmp_path / "lai_in"
    lai_dir.mkdir()
    lai_csv = lai_dir / "sisprouni_lai.csv"
    lai_csv.write_text(
        "\n".join(
            [
                CSV_HEADER,
                "2026;1;9001;IES A;IA;90010;Direito;Bacharelado;1;Campus 1;5300108;"
                "Brasília;DF;Noturno;Presencial;I;AC;6;5;675,00;661,40;;0",
                "2026;2;9001;IES A;IA;90010;Direito;Bacharelado;1;Campus 1;5300108;"
                "Brasília;DF;Noturno;Presencial;I;PPI;4;3;635,50;619,00;604,40;1",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    rows = load_prouni_input_rows(lai_dir, source_format="lai")
    assert len(rows) == 2
    assert rows[0].corte_chamada_1 == 675.0
    assert rows[0].corte_chamada_2 == 661.4
    assert rows[0].corte_lista_espera is None
    assert rows[1].modalidade_concorrencia == "PPI"
    assert rows[1].sel_proprio == 1

    out = tmp_path / "lai_out"
    res = compile_prouni_catalog(
        rows,
        output_dir=out,
        allow_partial_ufs=True,
        generated_at="2027-01-10T12:00:00Z",
    )
    man = res["manifest"]
    assert man["modalidades_cobertas"] == ["AC", "PPI"]
    assert man["regime_cotas_por_edicao"] == {
        "2026-1": "fila_exclusiva",
        "2026-2": "cascata_ac",
    }
    shard = json.loads(gzip.decompress((out / "prouni-DF.json.gz").read_bytes()))
    serie = shard["ofertas"][0][11]
    assert serie["cortes_chamada_1"]["0"] == [675.0, None]
    assert serie["cortes_chamada_2"]["0"] == [661.4, None]
    assert serie["cortes_lista_espera"]["1"] == [None, 604.4]
    assert serie["ocupacao"]["0"] == [[6, 5], None]
    assert serie["ocupacao"]["1"] == [None, [4, 3]]
    assert serie["sel_proprio"] == 1

    # Rejeita ocupadas > ofertadas
    bad_oc = tmp_path / "bad_oc"
    bad_oc.mkdir()
    (bad_oc / "bad.csv").write_text(
        CSV_HEADER + "\n2026;2;9001;IES A;IA;90010;Direito;Bacharelado;1;Campus 1;5300108;"
        "Brasília;DF;Noturno;Presencial;I;AC;2;3;650,00;;;0\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="QT_BOLSAS_OCUPADAS"):
        load_prouni_input_rows(bad_oc, source_format="lai")

    # Rejeita corte < 450 em chamada_2 e lista_espera
    for col_tail in ("650,00;449,99;", "650,00;;449,00"):
        bad_c = tmp_path / f"bad_c_{abs(hash(col_tail))}"
        bad_c.mkdir()
        (bad_c / "bad.csv").write_text(
            CSV_HEADER + "\n2026;2;9001;IES A;IA;90010;Direito;Bacharelado;1;Campus 1;5300108;"
            f"Brasília;DF;Noturno;Presencial;I;AC;4;2;{col_tail};0\n",
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="piso legal"):
            load_prouni_input_rows(bad_c, source_format="lai")

    # Rejeita CO_CURSO ausente no modo --source-format lai
    no_cc = tmp_path / "no_cc"
    no_cc.mkdir()
    (no_cc / "bad.csv").write_text(
        CSV_HEADER + "\n2026;2;9001;IES A;IA;;Direito;Bacharelado;1;Campus 1;5300108;"
        "Brasília;DF;Noturno;Presencial;I;AC;4;2;650,00;;;0\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="CO_CURSO oficial obrigatório"):
        load_prouni_input_rows(no_cc, source_format="lai")

    # Rejeita symlink via read_regular_file_nofollow
    sym_dir = tmp_path / "sym_dir"
    sym_dir.mkdir()
    (sym_dir / "link.csv").symlink_to(lai_csv)
    with pytest.raises((ValueError, OSError)):
        load_prouni_input_rows(sym_dir, source_format="lai")

    # Valida fixture LAI dedicada (AC+PPI+PCD, ocupadas == 0, sel_proprio = 1)
    lai_man_path = FIXTURES_DIR / "prouni_manifest_lai_sample.json"
    summary = validate_prouni_catalog(lai_man_path, prouni_dir=FIXTURES_DIR, allow_partial_ufs=True)
    assert summary["status"] == "ok"
    assert summary["total_ofertas"] == 4
    lai_man = json.loads(lai_man_path.read_text(encoding="utf-8"))
    assert lai_man["modalidades_cobertas"] == ["AC", "PCD", "PPI"]
    assert "sintética" in lai_man["fonte"].lower()


def test_ead_sp_300_poles_compact_and_split(tmp_path: Path) -> None:
    from etl.validate_catalogs import validate_prouni_catalog

    sp_rows: list[RawProuniOfferRow] = [
        RawProuniOfferRow(
            edicao="2026-2",
            co_ies=888001,
            no_ies="Universidade Paulista Sintética",
            sg_ies="UPS",
            co_curso=888101,
            no_curso="Direito",
            ds_grau="Bacharelado",
            no_local_oferta="Campus Paulista",
            co_municipio_ibge=3550308,
            no_municipio="São Paulo",
            sg_uf="SP",
            ds_turno="Noturno",
            ds_modalidade_ensino="Presencial",
            tipo_bolsa="I",
            modalidade_concorrencia="AC",
            bolsas_ofertadas=5,
            bolsas_ocupadas=5,
            corte_chamada_1=680.0,
            corte_chamada_2=None,
            corte_lista_espera=None,
            sel_proprio=0,
        )
    ]
    for i in range(300):
        sp_rows.append(
            RawProuniOfferRow(
                edicao="2026-2",
                co_ies=888002,
                no_ies="Centro Univ. EaD Sintético",
                sg_ies="CUEAD",
                co_curso=888201,
                no_curso="Psicologia",
                ds_grau="Bacharelado",
                no_local_oferta=f"Polo {i:03d}",
                co_municipio_ibge=3500001 + i,
                no_municipio=f"Município SP {i:03d}",
                sg_uf="SP",
                ds_turno="Curso a distância",
                ds_modalidade_ensino="EaD",
                tipo_bolsa="I",
                modalidade_concorrencia="AC",
                bolsas_ofertadas=2,
                bolsas_ocupadas=1,
                corte_chamada_1=590.0 + (i % 10),
                corte_chamada_2=None,
                corte_lista_espera=None,
                sel_proprio=0,
            )
        )

    q_recs = [
        QualityRecord("igc", 2023, 888001, None, 4, 3.5),
        QualityRecord("igc", 2023, 888002, None, 3, 2.8),
    ]
    out_dir = tmp_path / "sp_ead"
    res = compile_prouni_catalog(
        sp_rows,
        output_dir=out_dir,
        quality_records=q_recs,
        allow_partial_ufs=True,
        generated_at="2027-01-10T12:00:00Z",
    )
    sp_entry = res["manifest"]["ufs"]["SP"]
    assert sp_entry["size_bytes"] < 1_048_576
    assert sp_entry["total_ofertas"] == 2  # 1 Presencial + 1 EaD agrupado (300 polos)
    shard = json.loads(gzip.decompress((out_dir / "prouni-SP.json.gz").read_bytes()))
    ead_of = next(o for o in shard["ofertas"] if shard["tables"]["ensino"][o[9]] == "EaD")
    polos = ead_of[11]["polos_ead"]
    assert len(polos) == 300
    assert polos == sorted(set(polos))
    assert ead_of[11]["vagas_ult_edicao"]["0"] == 600
    assert ead_of[11]["ocupacao"]["0"][-1] == [600, 300]
    assert ead_of[11]["cortes_chamada_1"]["0"][-1] == 590.0
    validate_prouni_catalog(
        out_dir / "prouni-manifest.json", prouni_dir=out_dir, allow_partial_ufs=True
    )

    # Split determinístico presencial/ead quando ultrapassa split_threshold_bytes
    split_dir = tmp_path / "sp_split"
    res_split = compile_prouni_catalog(
        sp_rows,
        output_dir=split_dir,
        quality_records=q_recs,
        allow_partial_ufs=True,
        generated_at="2027-01-10T12:00:00Z",
        split_threshold_bytes=500,
    )
    split_shards = res_split["manifest"]["ufs"]["SP"]["split_shards"]
    assert set(split_shards.keys()) == {"presencial", "ead"}
    assert (split_dir / "prouni-SP-presencial.json.gz").is_file()
    assert (split_dir / "prouni-SP-ead.json.gz").is_file()
    validate_prouni_catalog(
        split_dir / "prouni-manifest.json", prouni_dir=split_dir, allow_partial_ufs=True
    )

    # B-2: se qualquer polo EaD tiver bolsas_ocupadas=None na mesma edição, ocupacao vira None
    partial_rows = [
        RawProuniOfferRow(
            "2026-2",
            888002,
            "CUEAD",
            "CE",
            888201,
            "Pedagogia",
            "Licenciatura",
            "Polo 1",
            3500001,
            "SP1",
            "SP",
            "Curso a distância",
            "EaD",
            "I",
            "AC",
            4,
            2,
            600.0,
            None,
            None,
            0,
        ),
        RawProuniOfferRow(
            "2026-2",
            888002,
            "CUEAD",
            "CE",
            888201,
            "Pedagogia",
            "Licenciatura",
            "Polo 2",
            3500002,
            "SP2",
            "SP",
            "Curso a distância",
            "EaD",
            "I",
            "AC",
            3,
            None,
            580.0,
            None,
            None,
            0,
        ),
    ]
    part_dir = tmp_path / "sp_partial_oc"
    compile_prouni_catalog(
        partial_rows,
        output_dir=part_dir,
        quality_records=[QualityRecord("igc", 2023, 888002, None, 3, 2.8)],
        allow_partial_ufs=True,
        generated_at="2027-01-10T12:00:00Z",
    )
    p_shard = json.loads(gzip.decompress((part_dir / "prouni-SP.json.gz").read_bytes()))
    assert p_shard["ofertas"][0][11]["vagas_ult_edicao"]["0"] == 7
    assert p_shard["ofertas"][0][11].get("ocupacao", {}).get("0", [None])[-1] is None
    validate_prouni_catalog(
        part_dir / "prouni-manifest.json", prouni_dir=part_dir, allow_partial_ufs=True
    )
