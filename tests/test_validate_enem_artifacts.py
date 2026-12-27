"""Testes de validação fail-closed, Zero-PII e Zero-Copyright dos artefatos ENEM."""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import tomllib
from pathlib import Path
from typing import Any

import pytest
from etl.compile_enem import (
    AREA_NUM_ITEMS,
    AREA_POSITION_OFFSETS,
    AREAS,
    run_compile_enem,
    trim_lc_gabarito,
)
from etl.validate_catalogs import (
    MAX_ENEM_OFFLINE_GZIP_BYTES,
    EnemArtifactMeta,
    EnemManifest,
    main,
    validate_enem_artifacts,
)
from pydantic import ValidationError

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
_BASE_ANSWERS = {
    "LC": "ABCDE" * 9,
    "CH": "BCDEA" * 9,
    "CN": "CDEAB" * 9,
    "MT": "DEABC" * 9,
}
_LC_INGLES_5 = "AACDE"
_LC_ESPANHOL_5 = "EEBBA"


def _write_csv(path: Path, headers: list[str], rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="latin-1", newline="") as fh:
        writer = csv.writer(fh, delimiter=";")
        writer.writerow(headers)
        writer.writerows(rows)


def _make_resp(gab45: str, n_correct: int) -> str:
    wrong = {"A": "B", "B": "C", "C": "D", "D": "E", "E": "A", "X": "A"}
    return "".join(
        (ch if ch != "X" else "A") if i < n_correct else wrong[ch] for i, ch in enumerate(gab45)
    )


def _build_synthetic_2024_dataset(input_dir: Path) -> None:
    """Cria dataset sintético ENEM 2024 (12 SP + 3 AC = 15 linhas, com AV1..AV4)."""
    dados_dir = input_dir / "microdados_enem_2024" / "DADOS"
    itens_rows: list[list[str]] = []
    gabs: dict[str, str] = {}
    base_id = 2024000

    for area in AREAS:
        offset = AREA_POSITION_OFFSETS[area]
        cp = _PROVA_CODES[area]
        cor = _PROVA_COLORS[area]
        ans = _BASE_ANSWERS[area]
        gab_chars: list[str] = []
        if area == "LC":
            for i in range(5):
                itens_rows.append(
                    [
                        str(offset + i),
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
                itens_rows.append(
                    [
                        str(offset + i),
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
            gab_ch = ans[rel_idx]
            itens_rows.append(
                [
                    str(offset + rel_idx),
                    area,
                    str(base_id + (AREAS.index(area) + 1) * 1000 + rel_idx),
                    gab_ch,
                    str((rel_idx % 5) + 1),
                    "0",
                    "",
                    "1.30",
                    "0.40",
                    "0.20",
                    cor,
                    cp,
                    "",
                    "0",
                ]
            )
            gab_chars.append(gab_ch)
        gabs[area] = "".join(gab_chars)

    _write_csv(dados_dir / "ITENS_PROVA_2024.csv", _ITENS_HEADERS, itens_rows)

    headers = [
        "NU_SEQUENCIAL",
        "NU_ANO",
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
        "TP_STATUS_REDACAO_AV1",
        "TP_STATUS_REDACAO_AV2",
        "TP_STATUS_REDACAO_AV3",
        "TP_STATUS_REDACAO_AV4",
        "NU_NOTA_AV1",
        "NU_NOTA_AV2",
        "NU_NOTA_AV3",
        "NU_NOTA_AV4",
        *[f"NU_NOTA_COMP{i}_AV1" for i in range(1, 6)],
        *[f"NU_NOTA_COMP{i}_AV2" for i in range(1, 6)],
    ]
    rows: list[list[str]] = []
    # 12 estudantes em SP (n>=10) + 3 em AC (n<10, suprimidos; provoca BR.n omitido)
    # 11 estudantes com nota 640 (faixa 600-700) + 4 com nota 740 (faixa 700-800 suprimida em itens)
    for i in range(15):
        uf = "SP" if i < 12 else "AC"
        ling = "0" if i < 12 else "1"
        lc_gab45 = trim_lc_gabarito(gabs["LC"], ling)
        nota_base = 640.0 if i < 11 else 740.0
        n_hits = 25 if i < 11 else 30
        rows.append(
            [
                str(i + 1),
                "2024",
                uf,
                ling,
                "1",
                "1",
                "1",
                "1",
                "101",
                "201",
                "301",
                "401",
                f"{nota_base:.1f}",
                f"{nota_base:.1f}",
                f"{nota_base:.1f}",
                f"{nota_base:.1f}",
                _make_resp(lc_gab45, n_hits),
                _make_resp(gabs["CH"], n_hits),
                _make_resp(gabs["CN"], n_hits),
                _make_resp(gabs["MT"], n_hits),
                gabs["LC"],
                gabs["CH"],
                gabs["CN"],
                gabs["MT"],
                "1",
                "120",
                "140",
                "120",
                "140",
                "120",
                "640",
                "1",
                "1",
                "",
                "",
                "640",
                "640",
                "",
                "",
                "120",
                "140",
                "120",
                "140",
                "120",
                "120",
                "140",
                "120",
                "140",
                "120",
            ]
        )
    _write_csv(dados_dir / "RESULTADOS_2024.csv", headers, rows)


def _rewrite_gz_artifact(
    root: Path,
    manifest_path: Path,
    key: str,
    mutate_fn: Any,
) -> None:
    """Regrava um artefato .json.gz mutado e atualiza hash/tamanhos no manifesto."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    meta = manifest["artefatos"][key]
    target = root / meta["filename"]
    payload = json.loads(gzip.decompress(target.read_bytes()).decode("utf-8"))
    mutate_fn(payload)
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    gz = gzip.compress(raw, compresslevel=9, mtime=0)
    target.write_bytes(gz)
    meta["sha256"] = hashlib.sha256(gz).hexdigest()
    meta["size_bytes_raw"] = len(raw)
    meta["size_bytes_gzip"] = len(gz)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def _rewrite_text_artifact(
    root: Path,
    manifest_path: Path,
    key: str,
    content: str,
) -> None:
    """Regrava um artefato TOML e atualiza hash/tamanho no manifesto."""
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    meta = manifest["artefatos"][key]
    target = root / meta["filename"]
    raw = content.encode("utf-8")
    target.write_bytes(raw)
    meta["sha256"] = hashlib.sha256(raw).hexdigest()
    meta["size_bytes_raw"] = len(raw)
    meta["size_bytes_gzip"] = None
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


@pytest.fixture()
def compiled_enem(tmp_path: Path) -> tuple[Path, Path]:
    input_dir = tmp_path / "in"
    out_dir = tmp_path / "out"
    _build_synthetic_2024_dataset(input_dir)
    run_compile_enem(input_dir=input_dir, out_dir=out_dir, years=[2024])
    return out_dir, out_dir / "web" / "data" / "enem-manifest.json"


def test_validate_enem_artifacts_passes_compiled_fixture(
    compiled_enem: tuple[Path, Path],
) -> None:
    out_dir, manifest_path = compiled_enem
    manifest = EnemManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    assert manifest.edicoes == [2024]
    assert len(manifest.artefatos) == 6

    summary = validate_enem_artifacts(manifest_path, root_dir=out_dir)
    assert summary["verified_artifacts"] == 6
    assert summary["min_group_n"] == 10
    assert summary["total_gzip_bytes"] > 0
    assert summary["total_gzip_bytes"] < MAX_ENEM_OFFLINE_GZIP_BYTES
    assert summary["suppressed_cells"] > 0
    assert summary["tri_toml_validated"] is True


def test_build_items_payload_marks_n_omitted_differencing(
    compiled_enem: tuple[Path, Path],
) -> None:
    out_dir, _ = compiled_enem
    items_path = out_dir / "web" / "data" / "enem-itens-2023-2025.json.gz"
    items_data = json.loads(gzip.decompress(items_path.read_bytes()).decode("utf-8"))
    ch_items = [it for it in items_data["anos"]["2024"]["itens"] if it["area"] == "CH"]
    # 11 na faixa 600-700 + 4 na faixa 700-800 -> exatamente 1 faixa suprimida
    assert ch_items
    sample = ch_items[0]
    assert sample["n_respostas"] is None
    assert sample["n_omitted_differencing"] is True
    assert sample["faixas"]["700-800"]["suppressed"] is True


def test_rejects_nested_pii_in_json(compiled_enem: tuple[Path, Path]) -> None:
    out_dir, manifest_path = compiled_enem

    def inject_pii(payload: dict[str, Any]) -> None:
        payload["meta"]["debug"] = {"nu_inscricao": "123456"}

    _rewrite_gz_artifact(out_dir, manifest_path, "curves_detail", inject_pii)
    with pytest.raises(ValueError, match="Zero-PII"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


@pytest.mark.parametrize("bad_pii", ["CO_UF_ESC", "TX_RESPOSTAS_LC", "TX_RESPOSTAS_MT"])
def test_rejects_new_forbidden_pii_keys(compiled_enem: tuple[Path, Path], bad_pii: str) -> None:
    out_dir, manifest_path = compiled_enem

    def inject_pii(payload: dict[str, Any]) -> None:
        payload["meta"][bad_pii] = "ABC"

    _rewrite_gz_artifact(out_dir, manifest_path, "curves_detail", inject_pii)
    with pytest.raises(ValueError, match="Zero-PII"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


def test_rejects_pii_in_manifest(compiled_enem: tuple[Path, Path]) -> None:
    out_dir, manifest_path = compiled_enem
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw["alinhamento"]["2024"]["samples"].append({"Q001": "A"})
    manifest_path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="Zero-PII"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


def test_rejects_pii_in_redacao_toml(compiled_enem: tuple[Path, Path]) -> None:
    out_dir, manifest_path = compiled_enem
    red_path = out_dir / "src" / "estudante_br" / "data" / "redacao_2024_estatisticas.toml"
    content = red_path.read_text(encoding="utf-8") + '\n[extra]\nNO_ESCOLA = "XYZ"\n'
    _rewrite_text_artifact(out_dir, manifest_path, "redacao", content)
    with pytest.raises(ValueError, match="Zero-PII"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


def test_rejects_unsuppressed_low_n_in_curves(compiled_enem: tuple[Path, Path]) -> None:
    out_dir, manifest_path = compiled_enem

    def mutate(payload: dict[str, Any]) -> None:
        payload["faixas"].append({"ano": 2024, "area": "MT", "acertos": 1, "n": 4, "p50": 400.0})

    _rewrite_gz_artifact(out_dir, manifest_path, "curves_detail", mutate)
    with pytest.raises(ValueError, match="k-anonymity"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


def test_rejects_unsuppressed_low_n_in_percentiles_and_differencing_leak(
    compiled_enem: tuple[Path, Path],
) -> None:
    out_dir, manifest_path = compiled_enem

    def mutate_low(payload: dict[str, Any]) -> None:
        payload["anos"]["2024"]["LC"]["AC"] = {"n": 3, "q": [500.0] * 100}

    _rewrite_gz_artifact(out_dir, manifest_path, "percentiles", mutate_low)
    with pytest.raises(ValueError, match="k-anonymity"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)

    def mutate_diff(payload: dict[str, Any]) -> None:
        payload["anos"]["2024"]["LC"]["AC"] = {"n": None, "suppressed": True, "q": None}
        payload["anos"]["2024"]["LC"]["BR"]["n"] = 15
        payload["anos"]["2024"]["LC"]["BR"]["n_omitted_differencing"] = True

    _rewrite_gz_artifact(out_dir, manifest_path, "percentiles", mutate_diff)
    with pytest.raises(ValueError, match=r"BR\.n"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


def test_rejects_unsuppressed_low_n_in_items(compiled_enem: tuple[Path, Path]) -> None:
    out_dir, manifest_path = compiled_enem

    def mutate(payload: dict[str, Any]) -> None:
        item = payload["anos"]["2024"]["itens"][0]
        item["faixas"]["700-800"] = {"n": 4, "pct": {"A": 100.0}}

    _rewrite_gz_artifact(out_dir, manifest_path, "items", mutate)
    with pytest.raises(ValueError, match="k-anonymity"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


def test_rejects_unsuppressed_low_n_in_skills(compiled_enem: tuple[Path, Path]) -> None:
    out_dir, manifest_path = compiled_enem

    def mutate(payload: dict[str, Any]) -> None:
        payload["comparativo_lingua_lc"]["por_ano"]["2024"]["Espanhol"] = {
            "tp_lingua": "1",
            "n": 3,
            "media_nota_lc": 640.0,
        }

    _rewrite_gz_artifact(out_dir, manifest_path, "skills", mutate)
    with pytest.raises(ValueError, match="k-anonymity"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


def test_rejects_unsuppressed_low_n_in_redacao_toml(compiled_enem: tuple[Path, Path]) -> None:
    out_dir, manifest_path = compiled_enem
    red_path = out_dir / "src" / "estudante_br" / "data" / "redacao_2024_estatisticas.toml"
    content = red_path.read_text(encoding="utf-8") + (
        '\n[status."9"]\ndescricao = "Parte desconectada"\nn = 2\npct = 13.3333\n'
    )
    _rewrite_text_artifact(out_dir, manifest_path, "redacao", content)
    with pytest.raises(ValueError, match="k-anonymity"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


def test_rejects_suppressed_cell_leaking_values(compiled_enem: tuple[Path, Path]) -> None:
    out_dir, manifest_path = compiled_enem

    def mutate(payload: dict[str, Any]) -> None:
        payload["faixas"].append(
            {"ano": 2024, "area": "LC", "acertos": 2, "n": None, "suppressed": True, "p50": 410.0}
        )

    _rewrite_gz_artifact(out_dir, manifest_path, "curves_detail", mutate)
    with pytest.raises(ValueError, match="expõe 'p50'"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


@pytest.mark.parametrize(
    "bad_key", ["enunciado", "stem", "alternativas_texto", "body", "ALT_A", "alt_e"]
)
def test_rejects_copyright_keys(
    compiled_enem: tuple[Path, Path],
    bad_key: str,
) -> None:
    out_dir, manifest_path = compiled_enem

    def mutate(payload: dict[str, Any]) -> None:
        payload["anos"]["2024"]["itens"][0][bad_key] = "Texto protegido"

    _rewrite_gz_artifact(out_dir, manifest_path, "items", mutate)
    with pytest.raises(ValueError, match="Zero-Copyright"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


def test_rejects_gabarito_with_trailing_newline(compiled_enem: tuple[Path, Path]) -> None:
    out_dir, manifest_path = compiled_enem

    def mutate(payload: dict[str, Any]) -> None:
        payload["anos"]["2024"]["itens"][0]["gabarito"] = "A\n"

    _rewrite_gz_artifact(out_dir, manifest_path, "items", mutate)
    with pytest.raises(ValueError, match="Zero-Copyright"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


def test_rejects_long_text_inside_item(compiled_enem: tuple[Path, Path]) -> None:
    out_dir, manifest_path = compiled_enem

    def mutate(payload: dict[str, Any]) -> None:
        payload["anos"]["2024"]["itens"][0]["motivo_aban"] = "A" * 120

    _rewrite_gz_artifact(out_dir, manifest_path, "items", mutate)
    with pytest.raises(ValueError, match="Zero-Copyright"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


def test_rejects_bad_sha256_and_sizes_and_gz_mismatch(compiled_enem: tuple[Path, Path]) -> None:
    out_dir, manifest_path = compiled_enem
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw["artefatos"]["percentiles"]["sha256"] = "0" * 64
    manifest_path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256 divergente"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)

    run_compile_enem(input_dir=out_dir.parent / "in", out_dir=out_dir, years=[2024])
    raw2 = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw2["artefatos"]["percentiles"]["size_bytes_gzip"] += 1
    manifest_path.write_text(json.dumps(raw2, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="size_bytes_gzip divergente"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)

    run_compile_enem(input_dir=out_dir.parent / "in", out_dir=out_dir, years=[2024])
    raw3 = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw3["artefatos"]["percentiles"]["size_bytes_raw"] += 5
    manifest_path.write_text(json.dumps(raw3, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="size_bytes_raw divergente"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)

    run_compile_enem(input_dir=out_dir.parent / "in", out_dir=out_dir, years=[2024])
    raw4 = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw4["artefatos"]["percentiles"]["size_bytes_gzip"] = None
    manifest_path.write_text(json.dumps(raw4, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="deve declarar size_bytes_gzip"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)

    run_compile_enem(input_dir=out_dir.parent / "in", out_dir=out_dir, years=[2024])
    raw5 = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw5["artefatos"]["curves"]["size_bytes_gzip"] = 100
    manifest_path.write_text(json.dumps(raw5, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="não deve declarar size_bytes_gzip"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


@pytest.mark.parametrize(
    "bad_path",
    [
        "../secret.json.gz",
        "/etc/passwd",
        "web\\data\\a.json.gz",
        "C:rel.json.gz",
        "./web/data/a.json.gz",
        "web//data/a.json.gz",
        " web/data/a.json.gz",
    ],
)
def test_rejects_non_canonical_or_traversal_filenames(bad_path: str) -> None:
    with pytest.raises(ValidationError):
        EnemArtifactMeta(
            filename=bad_path,
            sha256="a" * 64,
            size_bytes_raw=10,
            size_bytes_gzip=10,
        )


@pytest.mark.parametrize("bad_sha", ["A" * 64, " " + "a" * 64, "a" * 63, "g" * 64])
def test_rejects_invalid_sha256_format(bad_sha: str) -> None:
    with pytest.raises(ValidationError):
        EnemArtifactMeta(
            filename="web/data/a.json.gz",
            sha256=bad_sha,
            size_bytes_raw=10,
            size_bytes_gzip=10,
        )


def test_rejects_empty_manifest_collections_and_extra_fields(
    compiled_enem: tuple[Path, Path],
) -> None:
    out_dir, manifest_path = compiled_enem
    base = json.loads(manifest_path.read_text(encoding="utf-8"))

    empty_art = {**base, "artefatos": {}}
    with pytest.raises(ValidationError):
        EnemManifest.model_validate(empty_art)

    empty_ed = {**base, "edicoes": []}
    with pytest.raises(ValidationError):
        EnemManifest.model_validate(empty_ed)

    neg_linhas = {**base, "linhas_processadas": {"2024": -1}}
    with pytest.raises(ValidationError):
        EnemManifest.model_validate(neg_linhas)

    extra_field = {**base, "campo_desconhecido": True}
    with pytest.raises(ValidationError):
        EnemManifest.model_validate(extra_field)

    manifest_path.write_text(
        json.dumps(
            {
                **base,
                "alinhamento": {
                    "2024": {**base["alinhamento"]["2024"], "real_mismatches": 1},
                },
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="real_mismatches=1"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


def test_bidirectional_differencing_invariants(compiled_enem: tuple[Path, Path]) -> None:
    out_dir, manifest_path = compiled_enem

    # Percentis: 1 UF suprimida sem flag n_omitted_differencing
    def pct_missing_flag(payload: dict[str, Any]) -> None:
        payload["anos"]["2024"]["LC"]["BR"].pop("n_omitted_differencing", None)

    _rewrite_gz_artifact(out_dir, manifest_path, "percentiles", pct_missing_flag)
    with pytest.raises(ValueError, match="n_omitted_differencing=True"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)

    # Percentis: flag forjada quando 0 UFs suprimidas
    run_compile_enem(input_dir=out_dir.parent / "in", out_dir=out_dir, years=[2024])

    def pct_forged_flag(payload: dict[str, Any]) -> None:
        payload["anos"]["2024"]["LC"].pop("AC", None)
        payload["anos"]["2024"]["LC"]["BR"]["n"] = None
        payload["anos"]["2024"]["LC"]["BR"]["n_omitted_differencing"] = True

    _rewrite_gz_artifact(out_dir, manifest_path, "percentiles", pct_forged_flag)
    with pytest.raises(ValueError, match="suppressed_ufs=0"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)

    # Percentis: n_omitted_differencing fora de BR e não-bool
    run_compile_enem(input_dir=out_dir.parent / "in", out_dir=out_dir, years=[2024])

    def pct_uf_flag(payload: dict[str, Any]) -> None:
        payload["anos"]["2024"]["LC"]["SP"]["n_omitted_differencing"] = True

    _rewrite_gz_artifact(out_dir, manifest_path, "percentiles", pct_uf_flag)
    with pytest.raises(ValueError, match="só é permitido no escopo BR"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)

    run_compile_enem(input_dir=out_dir.parent / "in", out_dir=out_dir, years=[2024])

    def pct_non_bool(payload: dict[str, Any]) -> None:
        payload["anos"]["2024"]["LC"]["BR"]["n_omitted_differencing"] = "true"

    _rewrite_gz_artifact(out_dir, manifest_path, "percentiles", pct_non_bool)
    with pytest.raises(ValueError, match="deve ser bool"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)

    # Itens: 1 faixa suprimida sem flag; flag malformada
    run_compile_enem(input_dir=out_dir.parent / "in", out_dir=out_dir, years=[2024])

    def item_missing_flag(payload: dict[str, Any]) -> None:
        ch = next(it for it in payload["anos"]["2024"]["itens"] if it["area"] == "CH")
        ch.pop("n_omitted_differencing", None)

    _rewrite_gz_artifact(out_dir, manifest_path, "items", item_missing_flag)
    with pytest.raises(ValueError, match="n_omitted_differencing=True"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)

    run_compile_enem(input_dir=out_dir.parent / "in", out_dir=out_dir, years=[2024])

    def item_bad_flag(payload: dict[str, Any]) -> None:
        ch = next(it for it in payload["anos"]["2024"]["itens"] if it["area"] == "CH")
        ch["n_omitted_differencing"] = 1

    _rewrite_gz_artifact(out_dir, manifest_path, "items", item_bad_flag)
    with pytest.raises(ValueError, match="deve ser bool"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)

    # Redação: 1 status suprimido com meta.total_registros presente
    run_compile_enem(input_dir=out_dir.parent / "in", out_dir=out_dir, years=[2024])
    red_path = out_dir / "src" / "estudante_br" / "data" / "redacao_2024_estatisticas.toml"
    red_text = red_path.read_text(encoding="utf-8") + (
        '\n[status."9"]\ndescricao = "Parte desconectada"\nsuppressed = true\n'
    )
    _rewrite_text_artifact(out_dir, manifest_path, "redacao", red_text)
    with pytest.raises(ValueError, match=r"meta\.total_registros"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


def test_rejects_leaks_in_suppressed_items_skills_redacao_and_low_header(
    compiled_enem: tuple[Path, Path],
) -> None:
    out_dir, manifest_path = compiled_enem

    def curve_low_header(payload: dict[str, Any]) -> None:
        payload["min_group_n"] = 5

    _rewrite_gz_artifact(out_dir, manifest_path, "curves_detail", curve_low_header)
    with pytest.raises(ValueError, match="min_group_n=5"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)

    run_compile_enem(input_dir=out_dir.parent / "in", out_dir=out_dir, years=[2024])

    def item_leak(payload: dict[str, Any]) -> None:
        payload["anos"]["2024"]["itens"][0]["suppressed"] = True
        payload["anos"]["2024"]["itens"][0]["n_respostas"] = 5

    _rewrite_gz_artifact(out_dir, manifest_path, "items", item_leak)
    with pytest.raises(ValueError, match="Item suprimido expõe dados"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)

    run_compile_enem(input_dir=out_dir.parent / "in", out_dir=out_dir, years=[2024])

    def skill_leak(payload: dict[str, Any]) -> None:
        payload["fadiga_por_ano"]["2024"]["LC"][0] = {
            "bloco": "1-15",
            "n": None,
            "suppressed": True,
            "pct_branco": 1.5,
            "pct_dupla": None,
        }

    _rewrite_gz_artifact(out_dir, manifest_path, "skills", skill_leak)
    with pytest.raises(ValueError, match="Bloco suprimido expõe dados"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)

    run_compile_enem(input_dir=out_dir.parent / "in", out_dir=out_dir, years=[2024])
    red_path = out_dir / "src" / "estudante_br" / "data" / "redacao_2024_estatisticas.toml"
    red_text = red_path.read_text(encoding="utf-8") + '\n[status."8"]\nsuppressed = true\nn = 1\n'
    _rewrite_text_artifact(out_dir, manifest_path, "redacao", red_text)
    with pytest.raises(ValueError, match="expõe n/pct"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)

    run_compile_enem(input_dir=out_dir.parent / "in", out_dir=out_dir, years=[2024])
    red_text2 = red_path.read_text(encoding="utf-8").replace("av3_n = 0\n", "", 1)
    _rewrite_text_artifact(out_dir, manifest_path, "redacao", red_text2)
    with pytest.raises(ValueError, match="av3_pct"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


def test_rejects_gzip_budget_overflow(compiled_enem: tuple[Path, Path]) -> None:
    out_dir, manifest_path = compiled_enem
    with pytest.raises(ValueError, match="Budget offline ENEM excedido"):
        validate_enem_artifacts(manifest_path, root_dir=out_dir, max_gzip_bytes=100)


def test_rejects_min_group_n_below_10(compiled_enem: tuple[Path, Path]) -> None:
    out_dir, manifest_path = compiled_enem
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    raw["min_group_n"] = 5
    manifest_path.write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValidationError):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


def test_rejects_invalid_tri_faixas_toml_extra_field(compiled_enem: tuple[Path, Path]) -> None:
    out_dir, manifest_path = compiled_enem
    tri_path = out_dir / "src" / "estudante_br" / "data" / "tri_enem_faixas.toml"
    content = tri_path.read_text(encoding="utf-8")
    parsed = tomllib.loads(content)
    assert "pontos" in parsed
    _rewrite_text_artifact(
        out_dir,
        manifest_path,
        "curves",
        content + '\n[campo_extra]\nfoo = "bar"\n',
    )
    with pytest.raises(ValidationError):
        validate_enem_artifacts(manifest_path, root_dir=out_dir)


def test_cli_progressive_vs_require_enem(
    tmp_path: Path,
    compiled_enem: tuple[Path, Path],
    capsys: pytest.CaptureFixture[str],
) -> None:
    catalogs_dir = Path("src/estudante_br/data/catalogs")

    # Ausente em modo default -> passa graciosamente
    rc = main(["--catalogs-dir", str(catalogs_dir), "--root-dir", str(tmp_path)])
    assert rc == 0
    captured = capsys.readouterr()
    assert "ENEM OK (manifesto ausente — aguardando compilação)" in captured.out

    # Ausente com --require-enem -> falha
    with pytest.raises(FileNotFoundError, match="Manifesto ENEM obrigatório ausente"):
        main(
            [
                "--catalogs-dir",
                str(catalogs_dir),
                "--root-dir",
                str(tmp_path),
                "--require-enem",
            ]
        )

    # Presente e válido -> passa com resumo ENEM OK (tanto com --root-dir quanto inferindo)
    out_dir, manifest_path = compiled_enem
    rc_ok = main(
        [
            "--catalogs-dir",
            str(catalogs_dir),
            "--root-dir",
            str(out_dir),
            "--require-enem",
        ]
    )
    assert rc_ok == 0
    captured_ok = capsys.readouterr()
    assert "ENEM OK (6 artefatos" in captured_ok.out

    rc_infer = main(
        [
            "--catalogs-dir",
            str(catalogs_dir),
            "--enem-manifest",
            str(manifest_path),
            "--require-enem",
        ]
    )
    assert rc_infer == 0
    captured_infer = capsys.readouterr()
    assert "ENEM OK (6 artefatos" in captured_infer.out
