"""Testes unitários do compilador ETL puro ``etl/compile_enem.py`` (fixtures sintéticas)."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import tomllib
from array import array
from pathlib import Path
from typing import Any

import pytest
from etl.compile_enem import (
    AREA_NUM_ITEMS,
    AREA_POSITION_OFFSETS,
    AREAS,
    DEFAULT_PERCENTILES,
    FORBIDDEN_PII_KEYS,
    AlignmentMismatchError,
    AlignmentReport,
    _parse_optional_float,
    assert_alignment,
    build_items_payload,
    build_percentiles_payload,
    build_redacao_payload,
    build_skills_payload,
    build_tri_curves_payload,
    check_row_alignment,
    discover_year_files,
    histogram_min_max,
    histogram_quantile,
    histogram_quantiles_batch,
    is_item_annulled,
    load_itens_prova,
    load_known_mismatches,
    main,
    parse_enem_score_tenths,
    parse_only_selection,
    render_redacao_toml,
    run_compile_enem,
    score_valid_hits,
    stream_year_results,
    trim_lc_gabarito,
)
from etl.schema import assert_zero_pii as _assert_zero_pii

from estudante_br.core.params import TriEnemFaixasData

_ITENS_HEADERS = [
    "CO_POSICAO",
    "SG_AREA",
    "CO_ITEM",
    "TX_GABARITO",
    "CO_HABILIDADE",
    "IN_ITEM_ABAN",
    "TX_MOTIVO_ABAN",
    "NU_PARAM_A",
    "NU_PARAM_B",
    "NU_PARAM_C",
    "TX_COR",
    "CO_PROVA",
    "TP_LINGUA",
    "IN_ITEM_ADAPTADO",
]

_PROVA_CODES = {"LC": "101", "CH": "201", "CN": "301", "MT": "401"}
_PROVA_COLORS = {"LC": "AZUL", "CH": "AMARELA", "CN": "VERDE", "MT": "CINZA"}

# 45 respostas canônicas determinísticas por área (posições 0..44)
_BASE_ANSWERS = {
    "LC": ("ABCDE" * 9),
    "CH": ("BCDEA" * 9),
    "CN": ("CDEAB" * 9),
    "MT": ("DEABC" * 9),
}
_LC_INGLES_5 = "AACDE"
_LC_ESPANHOL_5 = "EEBBA"


def _write_csv(path: Path, headers: list[str], rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="latin-1", newline="") as fh:
        writer = csv.writer(fh, delimiter=";")
        writer.writerow(headers)
        writer.writerows(rows)


def _build_itens_rows(
    *,
    year: int,
    aban_by_area: dict[str, set[int]] | None = None,
    x_by_area: dict[str, set[int]] | None = None,
    override_gab: dict[tuple[str, int], str] | None = None,
) -> tuple[list[list[str]], dict[str, str]]:
    """Cria ``ITENS_PROVA_<year>.csv`` sintético + gabaritos esperados (LC=50, demais=45)."""
    aban_map = aban_by_area or {}
    x_map = x_by_area or {}
    ov_map = override_gab or {}
    rows: list[list[str]] = []
    gabs: dict[str, str] = {}
    base_id = year * 1000

    for area in AREAS:
        offset = AREA_POSITION_OFFSETS[area]
        cp = _PROVA_CODES[area]
        cor = _PROVA_COLORS[area]
        ans = _BASE_ANSWERS[area]
        gab_chars: list[str] = []

        if area == "LC":
            for i in range(5):
                pos = offset + i
                rows.append(
                    [
                        str(pos),
                        area,
                        str(base_id + 100 + i),
                        _LC_INGLES_5[i],
                        str((i % 3) + 1),
                        "0",
                        "",
                        "1.5",
                        "0.2",
                        "0.18",
                        cor,
                        cp,
                        "0",
                        "0",
                    ]
                )
            for i in range(5):
                pos = offset + i
                rows.append(
                    [
                        str(pos),
                        area,
                        str(base_id + 200 + i),
                        _LC_ESPANHOL_5[i],
                        str((i % 3) + 4),
                        "0",
                        "",
                        "1.4",
                        "0.5",
                        "0.19",
                        cor,
                        cp,
                        "1",
                        "0",
                    ]
                )
            gab_chars.extend(list(_LC_INGLES_5))
            gab_chars.extend(list(_LC_ESPANHOL_5))
            start_idx = 5
        else:
            start_idx = 0

        for rel_idx in range(start_idx, AREA_NUM_ITEMS):
            pos = offset + rel_idx
            is_aban = rel_idx in aban_map.get(area, set())
            is_x = rel_idx in x_map.get(area, set())
            gab_ch = "X" if is_x else ov_map.get((area, rel_idx), ans[rel_idx])
            motivo = "Pedagógico" if is_x else ("Bis<0,01" if is_aban else "")
            in_aban = "1" if (is_aban or is_x) else "0"
            hab = str((rel_idx % 5) + 1)
            rows.append(
                [
                    str(pos),
                    area,
                    str(base_id + (AREAS.index(area) + 1) * 1000 + rel_idx),
                    gab_ch,
                    hab,
                    in_aban,
                    motivo,
                    f"{1.2 + (rel_idx % 4) * 0.2:.2f}",
                    f"{-0.5 + (rel_idx % 6) * 0.3:.2f}",
                    "0.20",
                    cor,
                    cp,
                    "",
                    "0",
                ]
            )
            gab_chars.append(gab_ch)

        gabs[area] = "".join(gab_chars)

    return rows, gabs


def _make_resp(
    gab45: str, n_correct: int, *, blanks: list[int] | None = None, stars: list[int] | None = None
) -> str:
    """Gera string de 45 respostas com ``n_correct`` acertos (demais erradas/branco/dupla)."""
    wrong_cycle = {"A": "B", "B": "C", "C": "D", "D": "E", "E": "A", "X": "A"}
    chars: list[str] = []
    for i, ch in enumerate(gab45):
        if blanks and i in blanks:
            chars.append(".")
        elif stars and i in stars:
            chars.append("*")
        elif i < n_correct:
            chars.append(ch if ch != "X" else "A")
        else:
            chars.append(wrong_cycle[ch])
    return "".join(chars)


def _create_synthetic_dataset(root: Path) -> Path:
    """Cria estrutura mínima ENEM 2023 (legado) e 2024/2025 (particionado)."""
    # --- 2023: MICRODADOS_ENEM_2023.csv com 2 anuladas em MT (1 por X, 1 por IN_ITEM_ABAN=1) ---
    dados_2023 = root / "microdados_enem_2023" / "DADOS"
    itens_2023, gabs_2023 = _build_itens_rows(
        year=2023,
        aban_by_area={"MT": {10}},  # IN_ITEM_ABAN=1 mantendo letra válida
        x_by_area={"MT": {2}},  # TX_GABARITO='X'
    )
    _write_csv(dados_2023 / "ITENS_PROVA_2023.csv", _ITENS_HEADERS, itens_2023)

    h_2023 = [
        "NU_INSCRICAO",
        "NU_ANO",
        "SG_UF_PROVA",
        "TP_LINGUA",
        "Q001",
        "TP_PRESENCA_LC",
        "TP_PRESENCA_CH",
        "TP_PRESENCA_CN",
        "TP_PRESENCA_MT",
        "CO_PROVA_LC",
        "CO_PROVA_CH",
        "CO_PROVA_CN",
        "CO_PROVA_MT",
        "NU_NOTA_LC",
        "NU_NOTA_CH",
        "NU_NOTA_CN",
        "NU_NOTA_MT",
        "TX_RESPOSTAS_LC",
        "TX_RESPOSTAS_CH",
        "TX_RESPOSTAS_CN",
        "TX_RESPOSTAS_MT",
        "TX_GABARITO_LC",
        "TX_GABARITO_CH",
        "TX_GABARITO_CN",
        "TX_GABARITO_MT",
        "TP_STATUS_REDACAO",
        "NU_NOTA_COMP1",
        "NU_NOTA_COMP2",
        "NU_NOTA_COMP3",
        "NU_NOTA_COMP4",
        "NU_NOTA_COMP5",
        "NU_NOTA_REDACAO",
    ]
    rows_2023: list[list[str]] = []
    # 12 estudantes em SP (acima do corte n>=10) + 3 em AC (abaixo do corte n<10)
    for i in range(15):
        uf = "SP" if i < 12 else "AC"
        ling = "0" if i % 2 == 0 else "1"
        lc_gab45 = trim_lc_gabarito(gabs_2023["LC"], ling)
        hits = 20 + (i % 5) * 5
        rows_2023.append(
            [
                f"2300000000{i:02d}",
                "2023",
                uf,
                ling,
                "E",
                "1",
                "1",
                "1",
                "1",
                _PROVA_CODES["LC"],
                _PROVA_CODES["CH"],
                _PROVA_CODES["CN"],
                _PROVA_CODES["MT"],
                f"{500 + i * 20:.1f}",
                f"{510 + i * 15:.1f}",
                f"{520 + i * 18:.1f}",
                f"{540 + i * 22:.1f}",
                _make_resp(lc_gab45, hits, blanks=[40] if i % 3 == 0 else None),
                _make_resp(gabs_2023["CH"], hits),
                _make_resp(gabs_2023["CN"], hits),
                _make_resp(gabs_2023["MT"], 45, stars=[42] if i == 0 else None),
                gabs_2023["LC"],
                gabs_2023["CH"],
                gabs_2023["CN"],
                gabs_2023["MT"],
                "1",
                "140",
                "160",
                "120",
                "140",
                "120",
                "680",
            ]
        )
    _write_csv(dados_2023 / "MICRODADOS_ENEM_2023.csv", h_2023, rows_2023)

    # --- 2024: PARTICIPANTES + RESULTADOS (sem join!) ---
    dados_2024 = root / "microdados_enem_2024" / "DADOS"
    itens_2024, gabs_2024 = _build_itens_rows(year=2024, x_by_area={"CN": {9}})
    _write_csv(dados_2024 / "ITENS_PROVA_2024.csv", _ITENS_HEADERS, itens_2024)
    # PARTICIPANTES deliberadamente com contagem diferente para garantir ausência de join.
    _write_csv(
        dados_2024 / "PARTICIPANTES_2024.csv",
        ["NU_INSCRICAO", "NU_ANO", "Q001"],
        [["2400001", "2024", "A"]],
    )
    h_2024 = [
        "NU_SEQUENCIAL",
        "NU_ANO",
        "CO_ESCOLA",
        "CO_MUNICIPIO_PROVA",
        "SG_UF_PROVA",
        "TP_LINGUA",
        "TP_PRESENCA_LC",
        "TP_PRESENCA_CH",
        "TP_PRESENCA_CN",
        "TP_PRESENCA_MT",
        "CO_PROVA_LC",
        "CO_PROVA_CH",
        "CO_PROVA_CN",
        "CO_PROVA_MT",
        "NU_NOTA_LC",
        "NU_NOTA_CH",
        "NU_NOTA_CN",
        "NU_NOTA_MT",
        "TX_RESPOSTAS_LC",
        "TX_RESPOSTAS_CH",
        "TX_RESPOSTAS_CN",
        "TX_RESPOSTAS_MT",
        "TX_GABARITO_LC",
        "TX_GABARITO_CH",
        "TX_GABARITO_CN",
        "TX_GABARITO_MT",
        "TP_STATUS_REDACAO",
        "NU_NOTA_COMP1",
        "NU_NOTA_COMP2",
        "NU_NOTA_COMP3",
        "NU_NOTA_COMP4",
        "NU_NOTA_COMP5",
        "NU_NOTA_REDACAO",
    ]
    rows_2024: list[list[str]] = []
    for i in range(10):
        ling = "0" if i < 5 else "1"
        lc_gab45 = trim_lc_gabarito(gabs_2024["LC"], ling)
        rows_2024.append(
            [
                f"SEQ24{i:03d}",
                "2024",
                "99999999",
                "3550308",
                "SP",
                ling,
                "1",
                "1",
                "1",
                "1",
                _PROVA_CODES["LC"],
                _PROVA_CODES["CH"],
                _PROVA_CODES["CN"],
                _PROVA_CODES["MT"],
                f"{550 + i * 10:.1f}",
                f"{560 + i * 10:.1f}",
                f"{570 + i * 10:.1f}",
                f"{580 + i * 10:.1f}",
                _make_resp(lc_gab45, 25 + i),
                _make_resp(gabs_2024["CH"], 25 + i),
                _make_resp(gabs_2024["CN"], 25 + i),
                _make_resp(gabs_2024["MT"], 25 + i),
                gabs_2024["LC"],
                gabs_2024["CH"],
                gabs_2024["CN"],
                gabs_2024["MT"],
                "1",
                "160",
                "160",
                "140",
                "160",
                "120",
                "740",
            ]
        )
    _write_csv(dados_2024 / "RESULTADOS_2024.csv", h_2024, rows_2024)

    # --- 2025: PARTICIPANTES + RESULTADOS com AV1..AV4 ---
    dados_2025 = root / "microdados_enem_2025" / "DADOS"
    itens_2025, gabs_2025 = _build_itens_rows(
        year=2025,
        aban_by_area={"CN": {20}, "MT": {30}},
        x_by_area={"CN": {11, 15}, "MT": {22}},
    )
    _write_csv(dados_2025 / "ITENS_PROVA_2025.csv", _ITENS_HEADERS, itens_2025)
    _write_csv(
        dados_2025 / "PARTICIPANTES_2025.csv",
        ["NU_INSCRICAO", "NU_ANO"],
        [["2500001", "2025"], ["2500002", "2025"]],
    )
    h_2025 = [
        *h_2024,
        "TP_STATUS_REDACAO_AV1",
        "NU_NOTA_AV1",
        "NU_NOTA_COMP1_AV1",
        "NU_NOTA_COMP2_AV1",
        "NU_NOTA_COMP3_AV1",
        "NU_NOTA_COMP4_AV1",
        "NU_NOTA_COMP5_AV1",
        "TP_STATUS_REDACAO_AV2",
        "NU_NOTA_AV2",
        "NU_NOTA_COMP1_AV2",
        "NU_NOTA_COMP2_AV2",
        "NU_NOTA_COMP3_AV2",
        "NU_NOTA_COMP4_AV2",
        "NU_NOTA_COMP5_AV2",
        "TP_STATUS_REDACAO_AV3",
        "NU_NOTA_AV3",
        "TP_STATUS_REDACAO_AV4",
        "NU_NOTA_AV4",
    ]
    rows_2025: list[list[str]] = []
    # 10 válidas (2 com AV3, 1 com AV4 e divergência C3 > 80 / total > 100) + 2 com status 4/ausente
    for i in range(12):
        ling = "0" if i % 2 == 0 else "1"
        lc_gab45 = trim_lc_gabarito(gabs_2025["LC"], ling)
        if i == 0:
            red_tail = [
                "1",
                "200",
                "200",
                "200",
                "200",
                "200",
                "1000",
                "1",
                "1000",
                "200",
                "200",
                "200",
                "200",
                "200",
                "1",
                "1000",
                "200",
                "200",
                "200",
                "200",
                "200",
                "",
                "",
                "",
                "",
            ]
        elif i == 1:
            # Divergência total > 100 e C3 > 80 -> aciona AV3 e AV4
            red_tail = [
                "1",
                "160",
                "160",
                "100",
                "140",
                "120",
                "680",
                "1",
                "600",
                "160",
                "140",
                "60",
                "120",
                "120",
                "1",
                "760",
                "160",
                "180",
                "160",
                "140",
                "120",
                "1",
                "700",
                "1",
                "690",
            ]
        elif i == 2:
            # Aciona AV3 sem AV4
            red_tail = [
                "1",
                "120",
                "120",
                "80",
                "120",
                "100",
                "540",
                "1",
                "540",
                "120",
                "120",
                "80",
                "120",
                "100",
                "1",
                "560",
                "120",
                "120",
                "80",
                "120",
                "120",
                "1",
                "550",
                "",
                "",
            ]
        elif i < 10:
            red_tail = [
                "1",
                "140",
                "160",
                "100",
                "140",
                "120",
                "660",
                "1",
                "660",
                "140",
                "160",
                "100",
                "140",
                "120",
                "1",
                "660",
                "140",
                "160",
                "100",
                "140",
                "120",
                "",
                "",
                "",
                "",
            ]
        elif i == 10:
            red_tail = ["4", "0", "0", "0", "0", "0", "0"] + [""] * 18
        else:
            red_tail = ["", "", "", "", "", "", ""] + [""] * 18

        rows_2025.append(
            [
                f"SEQ25{i:03d}",
                "2025",
                "88888888",
                "3550308",
                "SP",
                ling,
                "1",
                "1",
                "1",
                "1",
                _PROVA_CODES["LC"],
                _PROVA_CODES["CH"],
                _PROVA_CODES["CN"],
                _PROVA_CODES["MT"],
                f"{600 + i * 12:.1f}",
                f"{610 + i * 11:.1f}",
                f"{620 + i * 10:.1f}",
                f"{630 + i * 15:.1f}",
                _make_resp(lc_gab45, 30, blanks=[35, 36, 37] if i % 2 == 0 else None),
                _make_resp(gabs_2025["CH"], 30),
                _make_resp(gabs_2025["CN"], 45),
                _make_resp(gabs_2025["MT"], 45),
                gabs_2025["LC"],
                gabs_2025["CH"],
                gabs_2025["CN"],
                gabs_2025["MT"],
                *red_tail,
            ]
        )
    _write_csv(dados_2025 / "RESULTADOS_2025.csv", h_2025, rows_2025)
    return root


def _assert_no_forbidden_keys(obj: Any) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            assert str(k).upper() not in FORBIDDEN_PII_KEYS, f"Chave PII vazada: {k}"
            _assert_no_forbidden_keys(v)
    elif isinstance(obj, list):
        for item in obj:
            _assert_no_forbidden_keys(item)


def test_trim_lc_gabarito_ingles_and_espanhol() -> None:
    full = "AAAAA" + "BBBBB" + "C" * 40
    assert len(full) == 50
    ing = trim_lc_gabarito(full, "0")
    esp = trim_lc_gabarito(full, "1")
    assert ing == "AAAAA" + "C" * 40
    assert esp == "BBBBB" + "C" * 40
    assert len(ing) == 45
    assert len(esp) == 45
    assert trim_lc_gabarito(ing, "0") == ing
    with pytest.raises(ValueError, match="TP_LINGUA"):
        trim_lc_gabarito(full, "9")
    with pytest.raises(ValueError, match="comprimento"):
        trim_lc_gabarito("ABC", "0")


def test_double_annulled_filter_excludes_both_aban_and_x(tmp_path: Path) -> None:
    itens_rows, gabs = _build_itens_rows(
        year=2023,
        aban_by_area={"MT": {10}},
        x_by_area={"MT": {2}},
    )
    itens_path = tmp_path / "ITENS_PROVA_2023.csv"
    _write_csv(itens_path, _ITENS_HEADERS, itens_rows)
    itens_map = load_itens_prova(itens_path)
    mt_items = itens_map[("MT", _PROVA_CODES["MT"])]

    assert is_item_annulled("1", "A") is True
    assert is_item_annulled("0", "X") is True
    assert is_item_annulled("0", "A", "X") is True
    assert is_item_annulled("0", "A", "A") is False

    # Resposta idêntica ao gabarito deve somar 43 (45 - 1 X - 1 IN_ITEM_ABAN=1).
    perfect_resp = _make_resp(gabs["MT"], 45)
    assert score_valid_hits(perfect_resp, gabs["MT"], mt_items, "MT", "") == 43


def test_alignment_assertion_accepts_annulled_and_rejects_real_mismatch(tmp_path: Path) -> None:
    itens_rows, gabs = _build_itens_rows(
        year=2025,
        aban_by_area={"MT": {10}},
        x_by_area={"MT": {2}},
    )
    itens_path = tmp_path / "ITENS_PROVA_2025.csv"
    _write_csv(itens_path, _ITENS_HEADERS, itens_rows)
    mt_items = load_itens_prova(itens_path)[("MT", _PROVA_CODES["MT"])]

    # Diferença em posição anulada (pos 10: IN_ITEM_ABAN=1, item='D' vs row='E') é aceita.
    gab_annulled_diff = list(gabs["MT"])
    gab_annulled_diff[10] = "E"
    rep_ok = AlignmentReport(year=2025)
    check_row_alignment(
        report=rep_ok,
        area="MT",
        co_prova=_PROVA_CODES["MT"],
        gab45="".join(gab_annulled_diff),
        tp_lingua="",
        prova_items=mt_items,
    )
    assert rep_ok.real_mismatches == 0
    assert rep_ok.abandoned_mismatches == 1

    # Diferença em posição válida (pos 5) deve gerar real_mismatch e falhar em modo estrito.
    gab_bad = list(gabs["MT"])
    gab_bad[5] = "Z"
    rep_bad = AlignmentReport(year=2025)
    check_row_alignment(
        report=rep_bad,
        area="MT",
        co_prova=_PROVA_CODES["MT"],
        gab45="".join(gab_bad),
        tp_lingua="",
        prova_items=mt_items,
    )
    assert rep_bad.real_mismatches == 1

    # Allowlist explícita auditada deve contabilizar como known_override_mismatches.
    co_item_5 = mt_items[(5, "")].co_item
    km_path = tmp_path / "known.json"
    km_path.write_text(
        json.dumps([{"year": 2025, "area": "MT", "co_item": co_item_5}]),
        encoding="utf-8",
    )
    known = load_known_mismatches(km_path)
    rep_ov = AlignmentReport(year=2025)
    check_row_alignment(
        report=rep_ov,
        area="MT",
        co_prova=_PROVA_CODES["MT"],
        gab45="".join(gab_bad),
        tp_lingua="",
        prova_items=mt_items,
        known_mismatches=known,
    )
    assert rep_ov.real_mismatches == 0
    assert rep_ov.known_override_mismatches == 1

    # Pipeline completo deve lançar AlignmentMismatchError em real_mismatch.
    dataset = _create_synthetic_dataset(tmp_path / "ds")
    res_2025 = dataset / "microdados_enem_2025" / "DADOS" / "RESULTADOS_2025.csv"
    corrupted = res_2025.read_text(encoding="latin-1").replace(_BASE_ANSWERS["CH"], "A" * 45, 1)
    res_2025.write_text(corrupted, encoding="latin-1")
    with pytest.raises(AlignmentMismatchError, match="ENEM 2025"):
        stream_year_results(
            discover_year_files(dataset, 2025),
            enabled=frozenset({"curves"}),
            strict_alignment=True,
        )


def test_exact_histogram_quantiles_and_batch_parity() -> None:
    # Amostra [400.0, 500.0, 500.0, 600.0, 700.0] -> décimos [4000, 5000, 5000, 6000, 7000]
    hist = array("I", [0] * 10001)
    for v in (4000, 5000, 5000, 6000, 7000):
        hist[v] += 1
    assert histogram_min_max(hist) == (400.0, 700.0)
    assert histogram_quantile(hist, 5, 0.0) == 400.0
    assert histogram_quantile(hist, 5, 0.25) == 500.0
    assert histogram_quantile(hist, 5, 0.50) == 500.0
    assert histogram_quantile(hist, 5, 0.75) == 600.0
    assert histogram_quantile(hist, 5, 1.0) == 700.0
    assert histogram_quantile(hist, 5, 0.10) == 440.0

    qs = [0.10, 0.25, 0.50, 0.75, 0.90]
    batch = histogram_quantiles_batch(hist, 5, qs)
    assert batch == [histogram_quantile(hist, 5, q) for q in qs]


def test_full_pipeline_synthetic_2023_2024_2025_and_manifest(tmp_path: Path) -> None:
    input_dir = _create_synthetic_dataset(tmp_path / "inputs")
    out_dir = tmp_path / "out"

    # Descobre schemas corretos sem join.
    assert discover_year_files(input_dir, 2023).schema == "legacy_2023"
    yf24 = discover_year_files(input_dir, 2024)
    assert yf24.schema == "split_2024_plus"
    assert yf24.participantes_path is not None

    manifest = run_compile_enem(
        input_dir=input_dir,
        out_dir=out_dir,
        years=[2023, 2024, 2025],
        only=parse_only_selection("all"),
        min_group_n=10,
    )

    assert manifest["edicoes"] == [2023, 2024, 2025]
    assert manifest["generated_at"] is None
    for yr in ("2023", "2024", "2025"):
        assert manifest["alinhamento"][yr]["real_mismatches"] == 0
    _assert_no_forbidden_keys(manifest)

    # 1. Verifica hashes SHA-256 de todos os artefatos gravados.
    man_path = out_dir / "web" / "data" / "enem-manifest.json"
    assert man_path.exists()
    disk_manifest = json.loads(man_path.read_text(encoding="utf-8"))
    assert disk_manifest == manifest
    for meta in manifest["artefatos"].values():
        fp = out_dir / meta["filename"]
        assert fp.exists()
        raw = fp.read_bytes()
        assert hashlib.sha256(raw).hexdigest() == meta["sha256"]

    # 2. Determinismo: segunda execução deve gerar exatamente os mesmos hashes.
    out_dir_2 = tmp_path / "out2"
    manifest_2 = run_compile_enem(
        input_dir=input_dir,
        out_dir=out_dir_2,
        years=[2023, 2024, 2025],
    )
    assert manifest_2["artefatos"] == manifest["artefatos"]

    # 3. tri_enem_faixas.toml 100% compatível com TriEnemFaixasData (extra="forbid")
    #    e sem queda artificial ["0.0", "0.0", "0.0"] para acertos > 0.
    tri_toml = tomllib.loads(
        (out_dir / "src" / "estudante_br" / "data" / "tri_enem_faixas.toml").read_text(
            encoding="utf-8"
        )
    )
    parsed_tri = TriEnemFaixasData.model_validate(tri_toml)
    assert parsed_tri.pontos[0].acertos == 0
    for pt in parsed_tri.pontos[1:]:
        assert pt.acertos > 0
        for vec in (pt.lc, pt.ch, pt.cn, pt.mt):
            assert vec != [0, 0, 0]

    # Curvas detalhadas em web/data/enem-tri-curvas.json.gz com supressão n < 10:
    # (2023, MT, 42) tem n=1 -> suprimido; (2023, MT, 43) tem n=14 -> visível.
    tri_detail = json.loads(
        gzip.decompress((out_dir / "web" / "data" / "enem-tri-curvas.json.gz").read_bytes()).decode(
            "utf-8"
        )
    )
    mt_2023 = {
        f["acertos"]: f for f in tri_detail["faixas"] if f["ano"] == 2023 and f["area"] == "MT"
    }
    assert mt_2023[42] == {
        "ano": 2023,
        "area": "MT",
        "acertos": 42,
        "n": None,
        "suppressed": True,
    }
    assert mt_2023[43]["n"] == 14
    assert mt_2023[43]["min"] <= mt_2023[43]["p10"] <= mt_2023[43]["p50"] <= mt_2023[43]["max"]
    _assert_no_forbidden_keys(tri_detail)

    # 4. Percentis: 100 quantis, SP (n=12 >= 10) visível, AC (n=3 < 10) suprimido
    #    e proteção differencing omite BR.n porque exatamente 1 UF (AC) foi suprimida.
    pct_data = json.loads(
        gzip.decompress((out_dir / "web" / "data" / "enem-percentis.json.gz").read_bytes()).decode(
            "utf-8"
        )
    )
    assert pct_data["percentis"] == [int(p) if p.is_integer() else p for p in DEFAULT_PERCENTILES]
    assert len(pct_data["percentis"]) == 100
    lc_2023 = pct_data["anos"]["2023"]["LC"]
    assert lc_2023["BR"]["n"] is None
    assert lc_2023["BR"]["n_omitted_differencing"] is True
    assert len(lc_2023["BR"]["q"]) == 100
    assert lc_2023["SP"]["n"] == 12
    assert lc_2023["AC"] == {"n": None, "suppressed": True, "q": None}
    assert pct_data["anos"]["2023"]["MEDIA_5"]["BR"]["n"] is None
    _assert_no_forbidden_keys(pct_data)

    # 5. Itens: Zero-Copyright (sem enunciados/alternativas), cores e % por faixa.
    items_data = json.loads(
        gzip.decompress(
            (out_dir / "web" / "data" / "enem-itens-2023-2025.json.gz").read_bytes()
        ).decode("utf-8")
    )
    assert items_data["anos"]["2023"]["provas"]["101"]["cor"] == "AZUL"
    sample_item = items_data["anos"]["2023"]["itens"][0]
    for forbidden in ("enunciado", "alternativas", "texto_base"):
        assert forbidden not in sample_item
    _assert_no_forbidden_keys(items_data)

    # 6. Habilidades: fadiga por bloco + comparativo Inglês/Espanhol com nota metodológica.
    skills_data = json.loads(
        gzip.decompress(
            (out_dir / "web" / "data" / "enem-habilidades.json.gz").read_bytes()
        ).decode("utf-8")
    )
    assert len(skills_data["habilidades"]) > 0
    fat_lc_2025 = skills_data["fadiga_por_ano"]["2025"]["LC"]
    assert [b["bloco"] for b in fat_lc_2025] == ["1-15", "16-30", "31-45"]
    assert fat_lc_2025[2]["pct_branco"] > 0.0
    fat_mt_2023 = skills_data["fadiga_por_ano"]["2023"]["MT"]
    assert fat_mt_2023[2]["pct_dupla"] > 0.0
    comp_lc = skills_data["comparativo_lingua_lc"]
    assert "autosseleção" in comp_lc["nota_metodologica"]
    assert set(comp_lc["por_ano"]["2023"].keys()) == {"Inglês", "Espanhol"}
    # Em 2023 há 8 Inglês e 7 Espanhol (< 10) -> suprimidos no comparativo Zero-PII!
    assert comp_lc["por_ano"]["2023"]["Inglês"]["suppressed"] is True
    assert comp_lc["por_ano"]["2023"]["Inglês"]["n"] is None
    _assert_no_forbidden_keys(skills_data)

    # 7. Redação 2025 com supressão n >= 10: av3_n=2, av4_n=1, div_total=1, C3=1,
    #    status 4=1 e ausente=1 ficam suprimidos no TOML válido.
    red_toml = tomllib.loads(
        (out_dir / "src" / "estudante_br" / "data" / "redacao_2025_estatisticas.toml").read_text(
            encoding="utf-8"
        )
    )
    assert red_toml["meta"]["ano_referencia"] == 2025
    assert red_toml["meta"]["redacoes_validas_n"] == 10
    assert red_toml["avaliadores"]["disponivel"] is True
    assert "av3_n" not in red_toml["avaliadores"]
    assert "av3_n" in red_toml["avaliadores"]["suppressed_campos"]
    assert red_toml["competencias"]["C3"]["div_suppressed"] is True
    assert red_toml["status"]["4"]["suppressed"] is True
    assert red_toml["status"]["ausente"]["suppressed"] is True
    assert red_toml["status"]["1"]["n"] == 10
    _assert_no_forbidden_keys(red_toml)


def test_cli_skip_data_dry_run_and_sample_tri(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    input_dir = _create_synthetic_dataset(tmp_path / "inputs")
    out_dir = tmp_path / "out"

    rc = main(
        [
            "--input-dir",
            str(input_dir),
            "--out-dir",
            str(out_dir),
            "--years",
            "2023,2025",
            "--sample-tri",
            "5",
            "--skip-data",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["linhas_processadas"] == {"2023": 5, "2025": 5}
    assert payload["artefatos"] == {}
    assert not out_dir.exists()

    rc2 = main(
        [
            "--input-dir",
            str(input_dir),
            "--out-dir",
            str(out_dir),
            "--years",
            "2024",
            "--only",
            "curves,percentiles",
            "--dry-run",
        ]
    )
    assert rc2 == 0
    payload2 = json.loads(capsys.readouterr().out)
    assert set(payload2["artefatos"].keys()) == {"curves", "curves_detail", "percentiles"}
    assert not out_dir.exists()


def test_parse_score_tenths_optional_float_and_histogram_edge_cases() -> None:
    assert parse_enem_score_tenths("0.0") == 0
    assert parse_enem_score_tenths("1000.0") == 10000
    assert parse_enem_score_tenths("654,3") == 6543
    assert parse_enem_score_tenths("-0.1") is None
    assert parse_enem_score_tenths("1000.1") is None
    assert parse_enem_score_tenths("NaN") is None
    assert parse_enem_score_tenths("inf") is None
    assert _parse_optional_float("NaN") is None
    assert _parse_optional_float("inf") is None
    assert _parse_optional_float("-inf") is None
    assert _parse_optional_float("1,25") == 1.25

    empty = array("I", [0] * 10001)
    assert histogram_quantile(empty, 0, 0.5) is None
    assert histogram_quantiles_batch(empty, 0, [0.5]) == []

    single = array("I", [0] * 10001)
    single[6123] = 1
    assert histogram_quantile(single, 1, 0.1) == 612.3
    assert histogram_quantile(single, 1, 0.5) == 612.3
    assert histogram_quantile(single, 1, 0.9) == 612.3

    even = array("I", [0] * 10001)
    for v in (4000, 5000, 6000, 7000):
        even[v] = 1
    assert histogram_quantile(even, 4, 0.5) == 550.0
    assert histogram_quantiles_batch(even, 4, [0.25, 0.5, 0.75]) == [475.0, 550.0, 625.0]


def test_missing_prova_lookups_strict_failure_and_empty_gabarito(tmp_path: Path) -> None:
    rep = AlignmentReport(year=2025, missing_prova_lookups=4, checked_rows=0)
    with pytest.raises(AlignmentMismatchError, match="missing_prova_lookups=4"):
        assert_alignment(rep, strict=True)
    # Em modo não estrito não lança.
    assert_alignment(rep, strict=False)

    # TX_GABARITO vazio para presente deve contar como real_mismatch.
    dataset = _create_synthetic_dataset(tmp_path / "ds")
    res_2024 = dataset / "microdados_enem_2024" / "DADOS" / "RESULTADOS_2024.csv"
    lines = res_2024.read_text(encoding="latin-1").splitlines()
    headers = lines[0].split(";")
    gab_idx = headers.index("TX_GABARITO_LC")
    cols = lines[1].split(";")
    cols[gab_idx] = ""
    lines[1] = ";".join(cols)
    res_2024.write_text("\n".join(lines) + "\n", encoding="latin-1")
    with pytest.raises(AlignmentMismatchError, match="empty_tx_gabarito_for_present"):
        stream_year_results(
            discover_year_files(dataset, 2024),
            enabled=frozenset({"percentiles"}),
            strict_alignment=True,
        )


def test_trim_lc_error_preserves_valid_score_in_non_strict_mode(tmp_path: Path) -> None:
    dataset = _create_synthetic_dataset(tmp_path / "ds")
    res_2024 = dataset / "microdados_enem_2024" / "DADOS" / "RESULTADOS_2024.csv"
    lines = res_2024.read_text(encoding="latin-1").splitlines()
    headers = lines[0].split(";")
    ling_idx = headers.index("TP_LINGUA")
    cols = lines[1].split(";")
    cols[ling_idx] = "9"
    lines[1] = ";".join(cols)
    res_2024.write_text("\n".join(lines) + "\n", encoding="latin-1")

    acc = stream_year_results(
        discover_year_files(dataset, 2024),
        enabled=frozenset({"percentiles"}),
        strict_alignment=False,
    )
    assert acc.alignment.real_mismatches == 1
    # Mesmo com erro no recorte de LC em modo não estrito, NU_NOTA_LC válida é preservada.
    assert acc.pct_counts[("LC", "BR")] == 10


def test_multiple_booklet_colors_no_double_counting_and_fatigue_skips_annulled(
    tmp_path: Path,
) -> None:
    dados = tmp_path / "microdados_enem_2023" / "DADOS"
    rows_base, gabs = _build_itens_rows(year=2023, x_by_area={"MT": {40}})
    # Adiciona segundo caderno (CO_PROVA 102/202/302/402, ROSA) com os MESMOS CO_ITEM.
    rows_clone: list[list[str]] = []
    clone_map = {"101": "102", "201": "202", "301": "302", "401": "402"}
    for r in rows_base:
        c = list(r)
        c[10] = "ROSA"
        c[11] = clone_map[c[11]]
        rows_clone.append(c)
    _write_csv(dados / "ITENS_PROVA_2023.csv", _ITENS_HEADERS, rows_base + rows_clone)

    h = [
        "SG_UF_PROVA",
        "TP_LINGUA",
        "TP_PRESENCA_LC",
        "TP_PRESENCA_CH",
        "TP_PRESENCA_CN",
        "TP_PRESENCA_MT",
        "CO_PROVA_LC",
        "CO_PROVA_CH",
        "CO_PROVA_CN",
        "CO_PROVA_MT",
        "NU_NOTA_LC",
        "NU_NOTA_CH",
        "NU_NOTA_CN",
        "NU_NOTA_MT",
        "TX_RESPOSTAS_LC",
        "TX_RESPOSTAS_CH",
        "TX_RESPOSTAS_CN",
        "TX_RESPOSTAS_MT",
        "TX_GABARITO_LC",
        "TX_GABARITO_CH",
        "TX_GABARITO_CN",
        "TX_GABARITO_MT",
        "TP_STATUS_REDACAO",
        "NU_NOTA_REDACAO",
    ]
    res_rows: list[list[str]] = []
    for i in range(2):
        ling = "0" if i == 0 else "1"
        lc_gab45 = trim_lc_gabarito(gabs["LC"], ling)
        cp_suffix = "1" if i == 0 else "2"
        # Marca '.' na posição anulada 40 de MT -> não deve contar na fadiga.
        res_rows.append(
            [
                "SP",
                ling,
                "1",
                "1",
                "1",
                "1",
                f"10{cp_suffix}",
                f"20{cp_suffix}",
                f"30{cp_suffix}",
                f"40{cp_suffix}",
                "600.0",
                "600.0",
                "600.0",
                "600.0",
                _make_resp(lc_gab45, 30),
                _make_resp(gabs["CH"], 30),
                _make_resp(gabs["CN"], 30),
                _make_resp(gabs["MT"], 44, blanks=[40]),
                gabs["LC"],
                gabs["CH"],
                gabs["CN"],
                gabs["MT"],
                "1",
                "700",
            ]
        )
    _write_csv(dados / "MICRODADOS_ENEM_2023.csv", h, res_rows)

    acc = stream_year_results(
        discover_year_files(tmp_path, 2023),
        enabled=frozenset({"items", "skills"}),
    )
    items_payload = build_items_payload([acc], min_group_n=1)
    skills_payload = build_skills_payload([acc], min_group_n=1)

    # Mesmo com 2 cadernos (AZUL e ROSA), há exatamente 185 itens únicos (180 + 5 língua).
    assert len(items_payload["anos"]["2023"]["itens"]) == 185
    assert sum(h_entry["frequencia_total"] for h_entry in skills_payload["habilidades"]) == 184
    # Bloco 31-45 de MT tem 14 itens válidos (posição 40 anulada foi excluída da fadiga!).
    mt_b3 = skills_payload["fadiga_por_ano"]["2023"]["MT"][2]
    assert mt_b3["n"] == 28  # 2 alunos * 14 itens válidos
    assert mt_b3["pct_branco"] == 0.0
    # param_b_medio_lingua não sofre dupla contagem.
    assert (
        skills_payload["comparativo_lingua_lc"]["por_ano"]["2023"]["Inglês"]["param_b_medio_lingua"]
        == 0.2
    )
    assert (
        skills_payload["comparativo_lingua_lc"]["por_ano"]["2023"]["Espanhol"][
            "param_b_medio_lingua"
        ]
        == 0.5
    )


def test_redacao_boundaries_av3_empty_note_and_gargalo(tmp_path: Path) -> None:
    dataset = _create_synthetic_dataset(tmp_path / "inputs")
    res_2025 = dataset / "microdados_enem_2025" / "DADOS" / "RESULTADOS_2025.csv"
    lines = res_2025.read_text(encoding="latin-1").splitlines()
    headers = lines[0].split(";")
    _, gabs_2025 = _build_itens_rows(
        year=2025,
        aban_by_area={"CN": {20}, "MT": {30}},
        x_by_area={"CN": {11, 15}, "MT": {22}},
    )
    lc_gab = trim_lc_gabarito(gabs_2025["LC"], "0")
    base_prefix = [
        "SEQ_B",
        "2025",
        "88888888",
        "3550308",
        "SP",
        "0",
        "1",
        "1",
        "1",
        "1",
        "101",
        "201",
        "301",
        "401",
        "600.0",
        "600.0",
        "600.0",
        "600.0",
        _make_resp(lc_gab, 30),
        _make_resp(gabs_2025["CH"], 30),
        _make_resp(gabs_2025["CN"], 45),
        _make_resp(gabs_2025["MT"], 45),
        gabs_2025["LC"],
        gabs_2025["CH"],
        gabs_2025["CN"],
        gabs_2025["MT"],
    ]
    # Linha A: fronteira exata |total| == 100 e |C1| == 80 (NÃO diverge!), AV3 sem nota
    row_boundary_ok = [
        *base_prefix,
        "1",
        "120",
        "160",
        "120",
        "140",
        "100",
        "640",
        "1",
        "600",
        "120",
        "160",
        "120",
        "140",
        "60",
        "1",
        "700",
        "200",
        "160",
        "120",
        "140",
        "80",
        "1",
        "",
        "",
        "",
    ]
    # Linha B: |total| == 120 (>100, diverge!), |C1| == 100 (>80, diverge!), status AV1!=AV2
    row_boundary_div = [
        *base_prefix,
        "1",
        "140",
        "160",
        "120",
        "140",
        "80",
        "640",
        "1",
        "580",
        "100",
        "160",
        "120",
        "140",
        "60",
        "3",
        "700",
        "200",
        "160",
        "120",
        "140",
        "80",
        "1",
        "660",
        "1",
        "650",
    ]
    assert len(row_boundary_ok) == len(headers)
    assert len(row_boundary_div) == len(headers)
    lines.extend([";".join(row_boundary_ok), ";".join(row_boundary_div)])
    res_2025.write_text("\n".join(lines) + "\n", encoding="latin-1")

    acc = stream_year_results(
        discover_year_files(dataset, 2025),
        enabled=frozenset({"redacao"}),
    )
    red_payload = build_redacao_payload([acc], min_group_n=1)
    av = red_payload["avaliadores"]
    # 1 anterior (i=1) + 1 nova (row_boundary_div) => div_total=2, C1 div=1, C3 div=1, div_status=1
    assert av["div_total_gt_100_n"] == 2
    assert red_payload["competencias"]["C1"]["div_av1_av2_n"] == 1
    assert red_payload["competencias"]["C3"]["div_av1_av2_n"] == 1
    assert av["div_status_n"] == 1
    # AV3 tem 4 acionamentos (i=1, i=2, row_boundary_ok sem nota, row_boundary_div com 660)
    assert av["av3_n"] == 4
    # Denominador de media_av3 é 3 (700, 550, 660) — NÃO 4!
    assert av["media_av3"] == round((700 + 550 + 660) / 3, 2)
    assert av["media_av4"] == round((690 + 650) / 2, 2)
    # Faixa 600-700 deve identificar C3 como gargalo (menor média: 7 linhas com C3=100).
    g_600 = next(g for g in red_payload["gargalos_por_faixa"] if g["faixa"] == "600-700")
    assert g_600["gargalo"] == "C3"
    # TOML renderizado sem erro com supressão n=1.
    toml_ok = tomllib.loads(render_redacao_toml(red_payload))
    assert toml_ok["avaliadores"]["media_av3"] == av["media_av3"]


def test_global_min_group_n_suppression_br_items_and_skills(tmp_path: Path) -> None:
    dataset = _create_synthetic_dataset(tmp_path / "inputs")
    # Usa amostra de 5 linhas (< 10) para provar supressão em BR, curves, items e skills.
    acc = stream_year_results(
        discover_year_files(dataset, 2024),
        enabled=frozenset({"curves", "percentiles", "items", "skills"}),
        sample_limit=5,
    )
    curves = build_tri_curves_payload([acc], min_group_n=10)
    assert all(f.get("suppressed") is True and f["n"] is None for f in curves["faixas"])
    assert len(curves["pontos"]) == 1 and curves["pontos"][0]["acertos"] == 0

    pct = build_percentiles_payload([acc], min_group_n=10)
    assert pct["anos"]["2024"]["LC"]["BR"] == {"n": None, "suppressed": True, "q": None}

    items = build_items_payload([acc], min_group_n=10)
    assert items["anos"]["2024"]["itens"][0]["suppressed"] is True
    assert items["anos"]["2024"]["itens"][0]["n_respostas"] is None
    assert items["anos"]["2024"]["itens"][0]["faixas"] == {}

    skills = build_skills_payload([acc], min_group_n=10)
    assert skills["comparativo_lingua_lc"]["por_ano"]["2024"]["Inglês"]["suppressed"] is True
    assert skills["habilidades"][0]["taxa_acerto_por_faixa"] == {}


def test_runtime_pii_guard_and_cli_validations(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(ValueError, match="Violação Zero-PII"):
        _assert_zero_pii({"ok": {"NU_INSCRICAO": "123"}}, context="teste")
    with pytest.raises(ValueError, match="Violação Zero-PII"):
        _assert_zero_pii({"TP_SEXO": "F"}, context="teste")

    input_dir = _create_synthetic_dataset(tmp_path / "inputs")
    out_dir = tmp_path / "out"

    with pytest.raises(ValueError, match="--only manifest"):
        run_compile_enem(
            input_dir=input_dir,
            out_dir=out_dir,
            years=[2024],
            only=frozenset({"manifest"}),
        )

    rc = main(
        [
            "--input-dir",
            str(input_dir),
            "--out-dir",
            str(out_dir),
            "--years",
            "2024",
            "--only",
            "redacao,manifest",
            "--min-group-n",
            "5",
        ]
    )
    assert rc == 0
    captured = capsys.readouterr()
    assert "AVISO Zero-PII" in captured.err
    # Quando --years não inclui 2025, arquivo de redação usa o ano real (2024).
    assert (out_dir / "src" / "estudante_br" / "data" / "redacao_2024_estatisticas.toml").exists()
