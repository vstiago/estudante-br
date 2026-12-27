"""Testes sintéticos do acoplamento ENEM 2024-2025 em etl/compile_escolas_uf.py (#97)."""

from __future__ import annotations

import copy
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from etl.compile_escolas_uf import (
    ENEM_ESCOLAS_AREAS,
    ENEM_ESCOLAS_FORMAT,
    MAX_ESCOLA_SHARD_BYTES,
    MIN_ENEM_ESCOLA_N,
    attach_enem_to_shards,
    compile_enem_escolas_from_csv,
    compile_enem_escolas_from_dir,
    compile_escolas_shards_from_rows,
    decode_enem_shard_payload,
    encode_enem_shard_payload,
    enrich_escolas_shards_with_enem,
    parse_enem_years,
    write_escolas_shards_and_manifest,
)
from etl.compile_escolas_uf import main as compile_escolas_main
from etl.validate_catalogs import validate_escolas_enem_payload, validate_escolas_files

_HEADER = [
    "NU_INSCRICAO",
    "NU_SEQUENCIAL",
    "CO_ESCOLA",
    "SG_UF_ESC",
    "TP_PRESENCA_CN",
    "TP_PRESENCA_CH",
    "TP_PRESENCA_LC",
    "TP_PRESENCA_MT",
    "NU_NOTA_CN",
    "NU_NOTA_CH",
    "NU_NOTA_LC",
    "NU_NOTA_MT",
    "TP_STATUS_REDACAO",
    "NU_NOTA_REDACAO",
    *[f"Q{i:03d}" for i in range(1, 24)],
]


def _make_row(
    *,
    seq: int,
    co_escola: str,
    uf: str = "DF",
    pres: tuple[str, str, str, str] = ("1", "1", "1", "1"),
    notas: tuple[str, str, str, str] = ("500.0", "520.0", "540.0", "560.0"),
    st_red: str = "1",
    nota_red: str = "600",
) -> str:
    fields = [
        f"20240000{seq:04d}",
        str(seq),
        co_escola,
        uf,
        *pres,
        *notas,
        st_red,
        nota_red,
        *["A"] * 23,
    ]
    return ";".join(fields)


def _write_csv(path: Path, rows: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = "\n".join([";".join(_HEADER), *rows]) + "\n"
    path.write_bytes(content.encode("latin-1"))
    return path


def _make_censo_row(co_entidade: str, uf: str, nome: str) -> dict[str, Any]:
    return {
        "TP_SITUACAO_FUNCIONAMENTO": "1",
        "SG_UF": uf,
        "NO_MUNICIPIO": "Brasília" if uf == "DF" else "São Paulo",
        "NO_BAIRRO": "Centro",
        "CO_ENTIDADE": co_entidade,
        "NO_ENTIDADE": nome,
        "TP_DEPENDENCIA": "2",
        "TP_LOCALIZACAO": "1",
        "QT_MAT_BAS": "400",
        "IN_MED": "1",
    }


def _build_synthetic_enem_dir(base_dir: Path) -> Path:
    rows_2024: list[str] = []
    # Escola A (53000010): 12 estudantes validos -> incluidos
    # CN: 400, 410, ..., 510 (p25=427.5->428, p50=455, p75=482.5->483)
    for i in range(12):
        cn = 400 + i * 10
        ch = 500 + i * 5
        lc = 450 + i * 10
        mt = 600 + i * 20
        red = 0 if i == 0 else 500 + i * 20
        st_red = "4" if i == 0 else "1"
        rows_2024.append(
            _make_row(
                seq=i + 1,
                co_escola="53000010",
                uf="DF",
                notas=(f"{cn:.1f}", f"{ch:.1f}", f"{lc:.1f}", f"{mt:.1f}"),
                st_red=st_red,
                nota_red=str(red),
            )
        )
    # Adiciona 1 estudante ausente em MT -> deve ser ignorado
    rows_2024.append(
        _make_row(
            seq=99,
            co_escola="53000010",
            uf="DF",
            pres=("1", "1", "1", "0"),
            notas=("999.0", "999.0", "999.0", ""),
            nota_red="1000",
        )
    )
    # Adiciona notas invalidas / fora de faixa / CO_ESCOLA invalido -> devem ser ignoradas
    rows_2024.append(
        _make_row(
            seq=100,
            co_escola="53000010",
            uf="DF",
            notas=("1001.0", "500.0", "500.0", "500.0"),
        )
    )
    rows_2024.append(
        _make_row(
            seq=101,
            co_escola="53000010",
            uf="DF",
            notas=("-1.0", "500.0", "500.0", "500.0"),
        )
    )
    rows_2024.append(_make_row(seq=102, co_escola="5300001", uf="DF"))  # 7 digitos
    rows_2024.append(_make_row(seq=103, co_escola="", uf="DF"))
    rows_2024.append(_make_row(seq=104, co_escola="5300001A", uf="DF"))

    # Escola B (53000020): exatamente 9 estudantes validos -> EXCLUIDA (n < 10)
    for i in range(9):
        rows_2024.append(
            _make_row(
                seq=200 + i,
                co_escola="53000020",
                uf="DF",
                notas=("700.0", "700.0", "700.0", "700.0"),
                nota_red="900",
            )
        )

    # Escola C (35000030, SP): 10 estudantes nas objetivas, mas so 9 com RED valida -> RED = None
    for i in range(10):
        rows_2024.append(
            _make_row(
                seq=300 + i,
                co_escola="35000030",
                uf="SP",
                notas=("550.0", "560.0", "570.0", "580.0"),
                nota_red="" if i == 0 else "720",
            )
        )

    rows_2025: list[str] = []
    # Escola A (53000010) em 2025: 10 estudantes validos
    for i in range(10):
        score = 500 + i * 10
        rows_2025.append(
            _make_row(
                seq=1000 + i,
                co_escola="53000010",
                uf="DF",
                notas=(f"{score:.1f}", f"{score:.1f}", f"{score:.1f}", f"{score:.1f}"),
                nota_red=str(600 + i * 20),
            )
        )
    # Escola D (53000040) so em 2025: 10 estudantes validos
    for i in range(10):
        rows_2025.append(
            _make_row(
                seq=2000 + i,
                co_escola="53000040",
                uf="DF",
                notas=("620.0", "630.0", "640.0", "650.0"),
                nota_red="800",
            )
        )

    _write_csv(base_dir / "microdados_enem_2024" / "DADOS" / "RESULTADOS_2024.csv", rows_2024)
    _write_csv(base_dir / "microdados_enem_2025" / "DADOS" / "RESULTADOS_2025.csv", rows_2025)
    return base_dir


def test_compile_enem_escolas_quantiles_filtering_and_red_guard(tmp_path: Path) -> None:
    enem_dir = _build_synthetic_enem_dir(tmp_path / "enem")
    by_year = compile_enem_escolas_from_dir(enem_dir)

    assert sorted(by_year.keys()) == ["2024", "2025"]
    y24 = by_year["2024"]
    y25 = by_year["2025"]

    # Escola B (n=9) excluida; escolas A e C presentes
    assert 53000020 not in y24
    assert sorted(y24.keys()) == [35000030, 53000010]
    assert sorted(y25.keys()) == [53000010, 53000040]

    # Escola A 2024: n=12, CN = 400..510 passo 10 -> half-up exato
    # pos25 = 0.25*11 = 2.75 -> 427.5 -> 428
    # pos50 = 0.50*11 = 5.50 -> 455
    # pos75 = 0.75*11 = 8.25 -> 482.5 -> 483
    n_a, cn_a, ch_a, lc_a, mt_a, red_a = y24[53000010]
    assert n_a == 12
    assert cn_a == (428, 455, 483)
    assert ch_a == (514, 528, 541)
    assert lc_a == (478, 505, 533)
    assert mt_a == (655, 710, 765)
    # RED: [0, 520, 540, 560, 580, 600, 620, 640, 660, 680, 700, 720]
    # p25: 2.75 -> 540 + 0.75*20 = 555; p50: 5.5 -> 610; p75: 8.25 -> 665
    assert red_a == (555, 610, 665)

    # Escola C 2024: 10 nas objetivas, apenas 9 com RED preenchida -> RED suprimida (None)
    n_c, cn_c, _ch_c, _lc_c, _mt_c, red_c = y24[35000030]
    assert n_c == 10
    assert cn_c == (550, 550, 550)
    assert red_c is None


def test_compile_enem_escolas_rejects_low_min_n_and_invalid_years(tmp_path: Path) -> None:
    csv_path = _write_csv(
        tmp_path / "RESULTADOS_2024.csv",
        [_make_row(seq=i, co_escola="53000010") for i in range(10)],
    )
    with pytest.raises(ValueError, match="min_n"):
        compile_enem_escolas_from_csv(csv_path, min_n=9)
    with pytest.raises(ValueError, match="Anos ENEM não permitidos"):
        parse_enem_years("2023,2024")


def test_backwards_compatibility_and_enrich_manifest_sha256_zero_pii(tmp_path: Path) -> None:
    enem_dir = _build_synthetic_enem_dir(tmp_path / "enem")
    censo_rows = [
        _make_censo_row("53000010", "DF", "CED 01"),
        _make_censo_row("53000020", "DF", "CED 02"),
        _make_censo_row("53000040", "DF", "CED 04"),
        _make_censo_row("35000030", "SP", "EE 03"),
    ]

    # 1) Build sem ENEM deve permanecer identico ao schema legado (10 colunas, sem chave 'enem')
    base_dir = tmp_path / "base"
    base_shards, base_stub = compile_escolas_shards_from_rows(
        censo_rows,
        generated_at="2026-12-27T00:00:00Z",
    )
    base_manifest = write_escolas_shards_and_manifest(base_shards, base_stub, output_dir=base_dir)
    assert "enem_anos" not in base_manifest
    assert "enem_escolas_total" not in base_manifest
    base_df_bytes = (base_dir / "escolas-DF.json.gz").read_bytes()
    base_df = json.loads(gzip.decompress(base_df_bytes).decode("utf-8"))
    assert "enem" not in base_df
    assert all(len(row) == 10 for row in base_df["escolas"])

    # 2) Enriquecimento de shards existentes
    out_dir = tmp_path / "enriched"
    enriched_manifest = enrich_escolas_shards_with_enem(
        enrich_dir=base_dir,
        enem_dir=enem_dir,
        output_dir=out_dir,
        generated_at="2026-12-27T00:00:00Z",
    )
    assert enriched_manifest["enem_anos"] == [2024, 2025]
    assert enriched_manifest["enem_min_n"] == MIN_ENEM_ESCOLA_N
    # Distintas: DF={53000010, 53000040} (2) + SP={35000030} (1) = 3
    assert enriched_manifest["enem_escolas_total"] == 3
    assert enriched_manifest["enem_escolas_por_ano"] == {"2024": 2, "2025": 2}
    assert enriched_manifest["ufs"]["DF"]["escolas_com_enem"] == 2
    assert enriched_manifest["ufs"]["DF"]["enem_escolas_por_ano"] == {"2024": 1, "2025": 2}
    assert enriched_manifest["ufs"]["SP"]["escolas_com_enem"] == 1
    assert enriched_manifest["ufs"]["SP"]["enem_escolas_por_ano"] == {"2024": 1}

    # Determinismo: rodar de novo produz exatamente os mesmos bytes/SHA-256
    out_dir2 = tmp_path / "enriched2"
    enriched_manifest2 = enrich_escolas_shards_with_enem(
        enrich_dir=base_dir,
        enem_dir=enem_dir,
        output_dir=out_dir2,
        generated_at="2026-12-27T00:00:00Z",
    )
    assert enriched_manifest2 == enriched_manifest

    # Verifica SHA-256 real, orcamento gzip na fixture e Zero-PII
    for uf in ("DF", "SP"):
        gz_path = out_dir / f"escolas-{uf}.json.gz"
        gz_bytes = gz_path.read_bytes()
        base_size = (base_dir / f"escolas-{uf}.json.gz").stat().st_size
        # Na fixture sintetica de 3 escolas o delta gzip fica bem abaixo de 5 KB/UF;
        # nos microdados reais 2024-2025: media 34,16 KB/UF e SP ~973,1 KB (< 1 MiB).
        assert len(gz_bytes) - base_size <= 5 * 1024
        assert len(gz_bytes) < MAX_ESCOLA_SHARD_BYTES
        assert hashlib.sha256(gz_bytes).hexdigest() == enriched_manifest["ufs"][uf]["sha256"]
        assert len(gz_bytes) == enriched_manifest["ufs"][uf]["size_bytes"]

        raw_text = gzip.decompress(gz_bytes).decode("utf-8")
        for forbidden in ("NU_INSCRICAO", "NU_SEQUENCIAL", "CO_ESCOLA", "Q001", "Q023"):
            assert forbidden not in raw_text

        shard = json.loads(raw_text)
        assert all(len(row) == 10 for row in shard["escolas"])
        distinct, by_year = validate_escolas_enem_payload(shard["enem"], context=f"{uf}.enem")
        assert distinct == enriched_manifest["ufs"][uf]["escolas_com_enem"]
        assert by_year == enriched_manifest["ufs"][uf]["enem_escolas_por_ano"]

        decoded = decode_enem_shard_payload(shard["enem"])
        if uf == "DF":
            assert decoded["2024"][53000010]["n"] == 12
            assert decoded["2024"][53000010]["CN"] == (428, 455, 483)
            assert decoded["2025"][53000040]["RED"] == (800, 800, 800)
        else:
            assert decoded["2024"][35000030]["RED"] is None

    # Verifica Zero-PII no manifesto
    man_text = (out_dir / "escolas-manifest.json").read_text(encoding="utf-8")
    for forbidden in ("NU_INSCRICAO", "NU_SEQUENCIAL", "CO_ESCOLA", "Q001", "Q023"):
        assert forbidden not in man_text

    # Shard base corrompido deve abortar enriquecimento por SHA-256
    corrupt_dir = tmp_path / "corrupt"
    corrupt_dir.mkdir()
    (corrupt_dir / "escolas-manifest.json").write_bytes(
        (base_dir / "escolas-manifest.json").read_bytes()
    )
    (corrupt_dir / "escolas-DF.json.gz").write_bytes(gzip.compress(b"{}"))
    (corrupt_dir / "escolas-SP.json.gz").write_bytes((base_dir / "escolas-SP.json.gz").read_bytes())
    with pytest.raises(ValueError, match="SHA-256"):
        enrich_escolas_shards_with_enem(
            enrich_dir=corrupt_dir,
            enem_dir=enem_dir,
            output_dir=tmp_path / "corrupt_out",
        )


def test_validate_escolas_enem_payload_rejects_violations() -> None:
    enem_by_year = {
        "2024": {
            53000010: (
                12,
                (428, 455, 483),
                (500, 520, 540),
                (480, 500, 520),
                (600, 650, 700),
                (500, 600, 700),
            ),
        }
    }
    valid_payload, _, _ = encode_enem_shard_payload(enem_by_year)
    assert valid_payload is not None
    assert valid_payload["format"] == ENEM_ESCOLAS_FORMAT
    assert valid_payload["areas"] == list(ENEM_ESCOLAS_AREAS)
    assert validate_escolas_enem_payload(valid_payload) == (1, {"2024": 1})

    # n < 10
    bad_n = copy.deepcopy(valid_payload)
    bad_n["anos"]["2024"]["n"][0] = 9
    with pytest.raises(ValueError, match="k-anonymity"):
        validate_escolas_enem_payload(bad_n)

    # min_n < 10
    bad_min_n = copy.deepcopy(valid_payload)
    bad_min_n["min_n"] = 9
    with pytest.raises(ValueError, match="k-anonymity"):
        validate_escolas_enem_payload(bad_min_n)

    # p25 > p50 (delta lo negativo)
    bad_iqr_lo = copy.deepcopy(valid_payload)
    bad_iqr_lo["anos"]["2024"]["c"][1][0] = -1
    with pytest.raises(ValueError, match=r"IQR|negativos"):
        validate_escolas_enem_payload(bad_iqr_lo)

    # p75 > 1000
    bad_range = copy.deepcopy(valid_payload)
    bad_range["anos"]["2024"]["c"][2][0] = 600
    with pytest.raises(ValueError, match="IQR inválido"):
        validate_escolas_enem_payload(bad_range)

    # Nota float (nao inteiro estrito)
    bad_float = copy.deepcopy(valid_payload)
    bad_float["anos"]["2024"]["c"][0][0] = 455.5
    with pytest.raises(ValueError, match="não-inteiros"):
        validate_escolas_enem_payload(bad_float)

    # Ano nao permitido
    bad_year = copy.deepcopy(valid_payload)
    bad_year["anos"]["2023"] = bad_year["anos"].pop("2024")
    with pytest.raises(ValueError, match="Ano ENEM não permitido"):
        validate_escolas_enem_payload(bad_year)

    # Chave PII injetada
    bad_pii = copy.deepcopy(valid_payload)
    bad_pii["NU_INSCRICAO"] = "123"
    with pytest.raises(ValueError, match="Zero-PII"):
        validate_escolas_enem_payload(bad_pii)

    # Area objetiva ausente
    bad_obj_none = copy.deepcopy(valid_payload)
    bad_obj_none["anos"]["2024"]["c"][0][0] = None
    bad_obj_none["anos"]["2024"]["c"][1][0] = None
    bad_obj_none["anos"]["2024"]["c"][2][0] = None
    with pytest.raises(ValueError, match="objetiva ausente"):
        validate_escolas_enem_payload(bad_obj_none)

    # Codigo fora de 8 digitos
    bad_code = copy.deepcopy(valid_payload)
    bad_code["anos"]["2024"]["e"][0] = 12345
    with pytest.raises(ValueError, match="8 dígitos"):
        validate_escolas_enem_payload(bad_code)

    # red_inclui_zeros ausente ou False
    assert valid_payload["red_inclui_zeros"] is True
    bad_red_flag = copy.deepcopy(valid_payload)
    bad_red_flag["red_inclui_zeros"] = False
    with pytest.raises(ValueError, match="red_inclui_zeros"):
        validate_escolas_enem_payload(bad_red_flag)
    missing_red_flag = copy.deepcopy(valid_payload)
    del missing_red_flag["red_inclui_zeros"]
    with pytest.raises(ValueError, match="red_inclui_zeros"):
        validate_escolas_enem_payload(missing_red_flag)

    # Chave extra desconhecida em enem_obj e em block
    extra_top = copy.deepcopy(valid_payload)
    extra_top["extra_invalida"] = 1
    with pytest.raises(ValueError, match="Chaves não permitidas"):
        validate_escolas_enem_payload(extra_top)
    extra_block = copy.deepcopy(valid_payload)
    extra_block["anos"]["2024"]["extra"] = []
    with pytest.raises(ValueError, match="Chaves não permitidas"):
        validate_escolas_enem_payload(extra_block)

    # RED parcialmente None
    bad_red_partial = copy.deepcopy(valid_payload)
    bad_red_partial["anos"]["2024"]["c"][12][0] = None
    bad_red_partial["anos"]["2024"]["c"][13][0] = 10
    bad_red_partial["anos"]["2024"]["c"][14][0] = 10
    with pytest.raises(ValueError, match="não-inteiros"):
        validate_escolas_enem_payload(bad_red_partial)
    with pytest.raises(ValueError, match="parcialmente nula"):
        decode_enem_shard_payload(bad_red_partial)

    # bool em n e em c
    bad_bool_n = copy.deepcopy(valid_payload)
    bad_bool_n["anos"]["2024"]["n"][0] = True
    with pytest.raises(ValueError, match="k-anonymity"):
        validate_escolas_enem_payload(bad_bool_n)
    bad_bool_c = copy.deepcopy(valid_payload)
    bad_bool_c["anos"]["2024"]["c"][0][0] = True
    with pytest.raises(ValueError, match="não-inteiros"):
        validate_escolas_enem_payload(bad_bool_c)

    # delta <= 0, len(c) != 15, coluna divergente, lo > p50, hi < 0, min_n arg < 10
    bad_delta = copy.deepcopy(valid_payload)
    bad_delta["anos"]["2024"]["e"].append(0)
    bad_delta["anos"]["2024"]["n"].append(12)
    for col in bad_delta["anos"]["2024"]["c"]:
        col.append(col[0])
    with pytest.raises(ValueError, match="delta"):
        validate_escolas_enem_payload(bad_delta)

    bad_cols_count = copy.deepcopy(valid_payload)
    bad_cols_count["anos"]["2024"]["c"].pop()
    with pytest.raises(ValueError, match="Quantidade de colunas"):
        validate_escolas_enem_payload(bad_cols_count)

    bad_col_len = copy.deepcopy(valid_payload)
    bad_col_len["anos"]["2024"]["c"][0].append(500)
    with pytest.raises(ValueError, match="tamanho inválido"):
        validate_escolas_enem_payload(bad_col_len)

    bad_lo_gt_p50 = copy.deepcopy(valid_payload)
    bad_lo_gt_p50["anos"]["2024"]["c"][1][0] = 500
    with pytest.raises(ValueError, match="IQR inválido"):
        validate_escolas_enem_payload(bad_lo_gt_p50)

    bad_hi_neg = copy.deepcopy(valid_payload)
    bad_hi_neg["anos"]["2024"]["c"][2][0] = -1
    with pytest.raises(ValueError, match="negativos"):
        validate_escolas_enem_payload(bad_hi_neg)

    with pytest.raises(ValueError, match="k-anonymity"):
        validate_escolas_enem_payload(valid_payload, min_n=9)

    # encode rejeita codigo iniciado em zero e bool em n / triplas
    with pytest.raises(ValueError, match="INEP inválido"):
        encode_enem_shard_payload(
            {
                "2024": {
                    1234567: (
                        10,
                        (500, 500, 500),
                        (500, 500, 500),
                        (500, 500, 500),
                        (500, 500, 500),
                        None,
                    )
                }
            }
        )
    with pytest.raises(ValueError, match="k-anonymity"):
        encode_enem_shard_payload(
            {
                "2024": {
                    53000010: (
                        True,
                        (500, 500, 500),
                        (500, 500, 500),
                        (500, 500, 500),
                        (500, 500, 500),
                        None,
                    )
                }
            }
        )
    with pytest.raises(ValueError, match="IQR inválido"):
        encode_enem_shard_payload(
            {
                "2024": {
                    53000010: (
                        10,
                        (True, 500, 500),
                        (500, 500, 500),
                        (500, 500, 500),
                        (500, 500, 500),
                        None,
                    )
                }
            }
        )


def test_csv_quoted_fields_leading_zero_and_missing_column(tmp_path: Path) -> None:
    quoted_hdr = [f'"{col}"' if col in {"CO_ESCOLA", "TP_PRESENCA_CN"} else col for col in _HEADER]
    rows: list[str] = []
    for i in range(10):
        fields = [
            f'"2024;0000{i:02d}"',
            str(i + 1),
            '"53000010"',
            '"DF"',
            '"1"',
            " 1 ",
            '"1"',
            "1",
            "500.0",
            "510.0",
            "520.0",
            "530.0",
            "1",
            "600",
            *["A"] * 23,
        ]
        rows.append(";".join(fields))
    # CO_ESCOLA iniciando em 0 deve ser rejeitado
    rows.append(_make_row(seq=99, co_escola="00000000"))
    rows.append(_make_row(seq=100, co_escola="01234567"))

    csv_path = tmp_path / "RESULTADOS_2024.csv"
    csv_path.write_bytes(("\n".join([";".join(quoted_hdr), *rows]) + "\n").encode("latin-1"))
    out = compile_enem_escolas_from_csv(csv_path)
    assert list(out.keys()) == [53000010]
    assert out[53000010][0] == 10

    bad_csv = tmp_path / "BAD.csv"
    bad_csv.write_bytes(b"NU_INSCRICAO;CO_ESCOLA\n1;53000010\n")
    with pytest.raises(ValueError, match="Coluna obrigatória"):
        compile_enem_escolas_from_csv(bad_csv)


def test_enrich_security_lf_and_cli_enrich_dir(tmp_path: Path) -> None:
    enem_dir = _build_synthetic_enem_dir(tmp_path / "enem")
    base_dir = tmp_path / "base"
    shards, stub = compile_escolas_shards_from_rows(
        [_make_censo_row("53000010", "DF", "CED 01"), _make_censo_row("35000030", "SP", "EE 03")],
        generated_at="2026-12-27T00:00:00Z",
    )
    write_escolas_shards_and_manifest(shards, stub, output_dir=base_dir)
    man_bytes = (base_dir / "escolas-manifest.json").read_bytes()
    assert b"\r\n" not in man_bytes

    # SHA-256 base vazio deve falhar
    empty_sha_dir = tmp_path / "empty_sha"
    empty_sha_dir.mkdir()
    bad_man = json.loads(man_bytes.decode("utf-8"))
    bad_man["ufs"]["DF"]["sha256"] = ""
    (empty_sha_dir / "escolas-manifest.json").write_text(json.dumps(bad_man), encoding="utf-8")
    (empty_sha_dir / "escolas-DF.json.gz").write_bytes(
        (base_dir / "escolas-DF.json.gz").read_bytes()
    )
    (empty_sha_dir / "escolas-SP.json.gz").write_bytes(
        (base_dir / "escolas-SP.json.gz").read_bytes()
    )
    with pytest.raises(ValueError, match="SHA-256 ausente ou vazio"):
        enrich_escolas_shards_with_enem(
            enrich_dir=empty_sha_dir,
            enem_dir=enem_dir,
            output_dir=tmp_path / "empty_sha_out",
        )

    # Path traversal no manifesto base deve falhar
    trav_dir = tmp_path / "trav"
    trav_dir.mkdir()
    trav_man = json.loads(man_bytes.decode("utf-8"))
    trav_man["ufs"]["DF"]["filename"] = "../escape.json.gz"
    (trav_dir / "escolas-manifest.json").write_text(json.dumps(trav_man), encoding="utf-8")
    with pytest.raises(ValueError, match="fora de enrich_dir"):
        enrich_escolas_shards_with_enem(
            enrich_dir=trav_dir,
            enem_dir=enem_dir,
            output_dir=tmp_path / "trav_out",
        )

    # CLI --enrich-dir sem --enem-dir falha
    with pytest.raises(SystemExit):
        compile_escolas_main(["--enrich-dir", str(base_dir), "--output-dir", str(tmp_path / "x")])

    # CLI --enrich-dir com --enem-years 2024 nao altera src/.../escolas-manifest.json
    pkg_manifest = Path("src/estudante_br/data/catalogs/escolas-manifest.json")
    pkg_before = pkg_manifest.read_bytes()
    cli_out = tmp_path / "cli_out"
    rc = compile_escolas_main(
        [
            "--enrich-dir",
            str(base_dir),
            "--enem-dir",
            str(enem_dir),
            "--output-dir",
            str(cli_out),
            "--enem-years",
            "2024",
        ]
    )
    assert rc == 0
    assert pkg_manifest.read_bytes() == pkg_before
    cli_man = json.loads((cli_out / "escolas-manifest.json").read_text(encoding="utf-8"))
    assert cli_man["enem_anos"] == [2024]
    assert cli_man["enem_escolas_por_ano"] == {"2024": 2}

    # CLI --enem-years pedindo ano ausente falha com FileNotFoundError
    enem_only_2024 = tmp_path / "enem2024"
    (enem_only_2024 / "microdados_enem_2024" / "DADOS").mkdir(parents=True)
    (enem_only_2024 / "microdados_enem_2024" / "DADOS" / "RESULTADOS_2024.csv").write_bytes(
        (enem_dir / "microdados_enem_2024" / "DADOS" / "RESULTADOS_2024.csv").read_bytes()
    )
    with pytest.raises(FileNotFoundError, match=r"RESULTADOS_2025\.csv"):
        compile_escolas_main(
            [
                "--enrich-dir",
                str(base_dir),
                "--enem-dir",
                str(enem_only_2024),
                "--output-dir",
                str(tmp_path / "missing_yr"),
                "--enem-years",
                "2024,2025",
            ]
        )


def test_attach_clears_stale_enem_and_validator_cross_checks(tmp_path: Path) -> None:
    ufs = (
        "AC",
        "AL",
        "AM",
        "AP",
        "BA",
        "CE",
        "DF",
        "ES",
        "GO",
        "MA",
        "MG",
        "MS",
        "MT",
        "PA",
        "PB",
        "PE",
        "PI",
        "PR",
        "RJ",
        "RN",
        "RO",
        "RR",
        "RS",
        "SC",
        "SE",
        "SP",
        "TO",
    )
    censo_rows = [
        _make_censo_row(f"{idx + 11}000010", uf, f"Escola {uf}") for idx, uf in enumerate(ufs)
    ]
    shards, stub = compile_escolas_shards_from_rows(
        censo_rows,
        generated_at="2026-12-27T00:00:00Z",
    )
    # Pre-popula chave enem obsoleta em AC e anexa apenas escola de DF + escola inexistente
    shards["AC"]["enem"] = {"stale": True}
    attach_enem_to_shards(
        shards,
        stub,
        {
            "2024": {
                17000010: (
                    15,
                    (450, 500, 550),
                    (460, 510, 560),
                    (470, 520, 570),
                    (480, 530, 580),
                    (500, 600, 700),
                ),
                99999999: (
                    15,
                    (450, 500, 550),
                    (460, 510, 560),
                    (470, 520, 570),
                    (480, 530, 580),
                    (500, 600, 700),
                ),
            }
        },
    )
    assert "enem" not in shards["AC"]
    assert stub["enem_escolas_total"] == 1
    write_escolas_shards_and_manifest(shards, stub, output_dir=tmp_path)

    man_path = tmp_path / "escolas-manifest.json"
    base_man = json.loads(man_path.read_text(encoding="utf-8"))

    # PII no envelope do manifesto
    pii_man = copy.deepcopy(base_man)
    pii_man["NU_INSCRICAO"] = "x"
    pii_path = tmp_path / "pii_man.json"
    pii_path.write_text(json.dumps(pii_man), encoding="utf-8")
    with pytest.raises(ValueError, match="Zero-PII"):
        validate_escolas_files(pii_path, min_total_escolas=27)

    # enem_escolas_total divergente
    bad_tot = copy.deepcopy(base_man)
    bad_tot["enem_escolas_total"] = 99
    bad_tot_path = tmp_path / "bad_tot.json"
    bad_tot_path.write_text(json.dumps(bad_tot), encoding="utf-8")
    with pytest.raises(ValueError, match="enem_escolas_total"):
        validate_escolas_files(bad_tot_path, min_total_escolas=27)

    # escolas_com_enem parcial (None apenas em uma UF)
    bad_partial = copy.deepcopy(base_man)
    bad_partial["ufs"]["AC"]["escolas_com_enem"] = None
    bad_partial_path = tmp_path / "bad_partial.json"
    bad_partial_path.write_text(json.dumps(bad_partial), encoding="utf-8")
    with pytest.raises(ValueError, match="apenas para parte das UFs"):
        validate_escolas_files(bad_partial_path, min_total_escolas=27)

    # enem_anos duplicado
    bad_dup = copy.deepcopy(base_man)
    bad_dup["enem_anos"] = [2024, 2024]
    bad_dup_path = tmp_path / "bad_dup.json"
    bad_dup_path.write_text(json.dumps(bad_dup), encoding="utf-8")
    with pytest.raises(ValueError, match="duplicado"):
        validate_escolas_files(bad_dup_path, min_total_escolas=27)

    # entry.enem_escolas_por_ano fora de manifest.enem_anos mesmo sem escolas_dir/manifest map
    bad_uf_yr = copy.deepcopy(base_man)
    bad_uf_yr["enem_anos"] = [2024]
    bad_uf_yr["enem_escolas_por_ano"] = None
    bad_uf_yr["ufs"]["DF"]["enem_escolas_por_ano"] = {"2025": 10}
    bad_uf_yr_path = tmp_path / "bad_uf_yr.json"
    bad_uf_yr_path.write_text(json.dumps(bad_uf_yr), encoding="utf-8")
    with pytest.raises(ValueError, match=r"ufs\.DF\.enem_escolas_por_ano.*fora de enem_anos"):
        validate_escolas_files(bad_uf_yr_path, escolas_dir=None, min_total_escolas=27)

    # Path traversal em validate_escolas_files
    bad_trav = copy.deepcopy(base_man)
    bad_trav["ufs"]["AC"]["filename"] = "../outside.json.gz"
    bad_trav_path = tmp_path / "bad_trav.json"
    bad_trav_path.write_text(json.dumps(bad_trav), encoding="utf-8")
    with pytest.raises(ValueError, match="fora de escolas_dir"):
        validate_escolas_files(bad_trav_path, escolas_dir=tmp_path, min_total_escolas=27)

    # Escola inexistente no shard rejeitada por validate_escolas_files
    orphan_dir = tmp_path / "orphan"
    orphan_dir.mkdir()
    for p in tmp_path.glob("escolas-*.json.gz"):
        (orphan_dir / p.name).write_bytes(p.read_bytes())
    df_obj = json.loads(gzip.decompress((orphan_dir / "escolas-DF.json.gz").read_bytes()))
    df_obj["enem"]["anos"]["2024"]["e"][0] = 99999999
    orphan_bytes = gzip.compress(
        json.dumps(df_obj, separators=(",", ":")).encode("utf-8"), 9, mtime=0
    )
    (orphan_dir / "escolas-DF.json.gz").write_bytes(orphan_bytes)
    orphan_man = copy.deepcopy(base_man)
    orphan_man["ufs"]["DF"]["sha256"] = hashlib.sha256(orphan_bytes).hexdigest()
    orphan_man["ufs"]["DF"]["size_bytes"] = len(orphan_bytes)
    orphan_man_path = orphan_dir / "escolas-manifest.json"
    orphan_man_path.write_text(json.dumps(orphan_man), encoding="utf-8")
    with pytest.raises(ValueError, match="não consta na lista de escolas"):
        validate_escolas_files(orphan_man_path, escolas_dir=orphan_dir, min_total_escolas=27)


def test_validate_escolas_files_with_27_ufs_and_enem(tmp_path: Path) -> None:
    ufs = (
        "AC",
        "AL",
        "AM",
        "AP",
        "BA",
        "CE",
        "DF",
        "ES",
        "GO",
        "MA",
        "MG",
        "MS",
        "MT",
        "PA",
        "PB",
        "PE",
        "PI",
        "PR",
        "RJ",
        "RN",
        "RO",
        "RR",
        "RS",
        "SC",
        "SE",
        "SP",
        "TO",
    )
    censo_rows = [
        _make_censo_row(f"{idx + 11}000010", uf, f"Escola {uf}") for idx, uf in enumerate(ufs)
    ]
    enem_by_year = {
        "2024": {
            17000010: (
                15,
                (450, 500, 550),
                (460, 510, 560),
                (470, 520, 570),
                (480, 530, 580),
                (500, 600, 700),
            ),
        }
    }
    shards, stub = compile_escolas_shards_from_rows(
        censo_rows,
        enem_by_year=enem_by_year,
        generated_at="2026-12-27T00:00:00Z",
    )
    write_escolas_shards_and_manifest(shards, stub, output_dir=tmp_path)

    summary = validate_escolas_files(
        tmp_path / "escolas-manifest.json",
        escolas_dir=tmp_path,
        min_total_escolas=27,
    )
    assert summary["total_ufs"] == 27
    assert summary["verified_shards"] == 27
    assert summary["verified_enem_escolas"] == 1
