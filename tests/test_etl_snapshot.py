"""Testes offline de ETL, validação SHA-256 de snapshots e gerenciador de cache."""

from __future__ import annotations

import gzip
import json
import urllib.error
from http.client import HTTPMessage
from pathlib import Path
from typing import Any

import pytest
from etl import fetch_sisu_api
from etl.compile_sisu_xlsx import build_compact_catalog_from_offers, write_catalog_and_manifest
from etl.schema import compute_sha256, normalize_modality_code, parse_pt_float
from etl.validate_snapshot import validate_catalog_files

from estudante_br.core import snapshot

_REPO_ROOT = Path(__file__).resolve().parent.parent


def test_embedded_and_fixture_snapshots_are_valid_and_under_1mb() -> None:
    cat = _REPO_ROOT / "src" / "estudante_br" / "data" / "catalogs" / "sisu-catalog.json.gz"
    man = _REPO_ROOT / "src" / "estudante_br" / "data" / "catalogs" / "manifest.json"
    errors = validate_catalog_files(cat, man, max_size_bytes=1_048_576, min_offers=6000)
    assert errors == []

    fix_cat = _REPO_ROOT / "tests" / "fixtures" / "sisu_sample.json.gz"
    fix_man = _REPO_ROOT / "tests" / "fixtures" / "sisu_sample_manifest.json"
    fix_errors = validate_catalog_files(fix_cat, fix_man, max_size_bytes=200_000, min_offers=50)
    assert fix_errors == []


def test_normalize_modality_code_and_pt_float_mec_variants() -> None:
    assert normalize_modality_code(tp_mod="A") == "AC"
    assert normalize_modality_code(tp_mod="AC") == "AC"
    assert normalize_modality_code(tp_mod="LB_PPI ") == "LB_PPI"
    assert normalize_modality_code(tp_cota="LI_EP ") == "LI_EP"
    assert (
        normalize_modality_code(
            tp_mod="L",
            tp_cota="PPI",
            no_concorrencia="Renda familiar bruta per capita igual ou inferior a 1 salário mínimo",
        )
        == "LB_PPI"
    )
    assert (
        normalize_modality_code(
            tp_mod="L",
            tp_cota="EP",
            no_concorrencia="Independentemente da renda, egressos de escolas públicas",
        )
        == "LI_EP"
    )
    assert (
        normalize_modality_code(
            tp_mod="L",
            no_concorrencia="Quilombolas 1 salario minimo",
        )
        == "LB_Q"
    )
    assert normalize_modality_code(tp_mod="B", bonus_perc=10.0) == "B"
    assert parse_pt_float(".50") == 0.5
    assert parse_pt_float("1.234,56") == 1234.56
    assert parse_pt_float("-") == 0.0


def test_fetch_sisu_api_mocked_merges_historical_cutoffs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base_offers = [
        {
            "co_ies": 55,
            "co_curso": 999,
            "curso": "Direito",
            "ies_sigla": "USP",
            "ies_nome": "Universidade de São Paulo",
            "campus": "Largo São Francisco",
            "municipio": "São Paulo",
            "uf": "SP",
            "grau": "Bacharelado",
            "turno": "Matutino",
            "pesos": [1.0, 2.0, 2.0, 1.0, 2.0],
            "minimos": [0.0, 0.0, 0.0, 0.0, 500.0, 0.0],
            "max_bonus": 0.0,
            "modalidades": {
                "AC": {"vagas": 40, "bonus": 0.0, "cortes": {"2024": 790.1, "2025": 795.4}},
                "LB_PPI": {"vagas": 10, "bonus": 0.0, "cortes": {"2025": 710.2}},
            },
        }
    ]
    base_cat = build_compact_catalog_from_offers(
        base_offers,
        edicoes_oferta=[2025],
        edicoes_corte=[2024, 2025],
        fonte="Base teste",
    )
    base_gz = tmp_path / "base.json.gz"
    write_catalog_and_manifest(base_cat, base_gz, tmp_path / "base_man.json")

    def fake_fetch_json(url: str, retries: int = 3, timeout: int = 20) -> Any:
        if url.endswith("/instituicoes"):
            return [{"co_ies": "55"}]
        if url.endswith("/instituicao/55"):
            return {
                "0": {
                    "co_oferta": "777",
                    "co_ies": "55",
                    "co_curso": "999",
                    "no_curso": "Direito",
                    "sg_ies": "USP",
                    "no_ies": "Universidade de São Paulo",
                    "no_campus": "Largo São Francisco",
                    "no_municipio_campus": "São Paulo",
                    "sg_uf_campus": "SP",
                    "no_grau": "Bacharelado",
                    "no_turno": "Matutino",
                    "nu_peso_cn": "1",
                    "nu_peso_ch": "2",
                    "nu_peso_l": "2",
                    "nu_peso_m": "1",
                    "nu_peso_r": "2",
                    "nu_nmin_r": "500",
                }
            }
        if url.endswith("/777/modalidades"):
            return {
                "modalidades": [
                    {
                        "tp_mod_concorrencia": "A",
                        "tp_cota": "AC",
                        "no_concorrencia": "Ampla Concorrência",
                        "qt_vagas": 40,
                        "qt_bonus_perc": 0,
                        "nu_nota_corte": "801.25",
                    },
                    {
                        "tp_mod_concorrencia": "L",
                        "tp_cota": "PPI",
                        "tp_salario_minimo": "I",
                        "no_concorrencia": "",
                        "qt_vagas": 10,
                        "qt_bonus_perc": 0,
                        "nu_nota_corte": "722.50",
                    },
                ]
            }
        raise AssertionError(f"URL inesperada no mock: {url}")

    monkeypatch.setattr(fetch_sisu_api, "_fetch_json", fake_fetch_json)
    live = fetch_sisu_api.fetch_live_sisu_catalog(
        edition_year=2027,
        base_catalog_path=base_gz,
        delay_seconds=0.0,
    )
    assert live["edicoes_oferta"] == [2027]
    assert live["edicoes_corte"] == [2024, 2025, 2027]
    mods = live["ofertas"][0][12]
    mod_names = live["tables"]["mod_codigos"]
    by_code = {mod_names[m[0]]: m[3] for m in mods}
    assert by_code["AC"] == {"2024": 790.1, "2025": 795.4, "2027": 801.25}
    assert by_code["LB_PPI"] == {"2025": 710.2, "2027": 722.5}


def test_snapshot_cache_corruption_falls_back_to_embedded(tmp_path: Path) -> None:
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    bad_gz = cache_dir / snapshot.CATALOG_FILENAME
    bad_gz.write_bytes(gzip.compress(b"{}"))
    (cache_dir / snapshot.MANIFEST_FILENAME).write_text(
        json.dumps(
            {
                "schema_version": "1.0",
                "generated_at": "2026-12-14T00:00:00Z",
                "filename": "sisu-catalog.json.gz",
                "sha256": "0" * 64,
                "size_bytes": bad_gz.stat().st_size,
                "total_ofertas": 0,
                "total_ies": 0,
                "total_ufs": 0,
                "edicoes_oferta": [2025],
                "edicoes_corte": [2025],
                "fonte": "corrompido",
            }
        ),
        encoding="utf-8",
    )
    _, manifest, origem = snapshot.load_sisu_catalog(cache_dir=cache_dir)
    assert origem == "embutido"
    assert manifest.total_ofertas >= 6000


def test_update_sisu_snapshot_sha256_verification_and_check_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache_dir = tmp_path / "cache"
    payload_cat = _REPO_ROOT / "tests" / "fixtures" / "sisu_sample.json.gz"
    gz_bytes = payload_cat.read_bytes()
    good_sha = compute_sha256(payload_cat)

    remote_manifest = {
        "schema_version": "1.0",
        "generated_at": "2027-01-20T00:00:00Z",
        "filename": "sisu-catalog.json.gz",
        "sha256": good_sha,
        "size_bytes": len(gz_bytes),
        "total_ofertas": 50,
        "total_ies": 10,
        "total_ufs": 5,
        "edicoes_oferta": [2027],
        "edicoes_corte": [2024, 2025, 2027],
        "fonte": "Mock Release",
    }

    base_dl = "https://github.com/vstiago/estudante-br/releases/download/data-sisu-2027-01"
    releases_json = [
        {
            "tag_name": "data-sisu-2027-01",
            "draft": False,
            "assets": [
                {"name": "manifest.json", "browser_download_url": f"{base_dl}/manifest.json"},
                {
                    "name": "sisu-catalog.json.gz",
                    "browser_download_url": f"{base_dl}/sisu-catalog.json.gz",
                },
            ],
        }
    ]

    responses = {
        "https://api.github.com/repos/vstiago/estudante-br/releases": json.dumps(
            releases_json
        ).encode("utf-8"),
        f"{base_dl}/manifest.json": json.dumps(remote_manifest).encode("utf-8"),
        f"{base_dl}/sisu-catalog.json.gz": gz_bytes,
    }
    monkeypatch.setattr(
        "ecobr_core.snapshots.http_get_bytes",
        lambda url, **_kwargs: (200, responses[url]),
    )
    monkeypatch.setattr(snapshot, "_http_get_bytes", lambda url: responses[url])

    check_res = snapshot.update_sisu_snapshot(cache_dir=cache_dir, check_only=True)
    assert check_res.atualizado is False
    assert check_res.tag_release == "data-sisu-2027-01"
    assert not (cache_dir / snapshot.CATALOG_FILENAME).exists()

    dl_res = snapshot.update_sisu_snapshot(cache_dir=cache_dir, check_only=False)
    assert dl_res.atualizado is True
    assert dl_res.sha256_novo == good_sha
    assert (cache_dir / snapshot.CATALOG_FILENAME).exists()

    # Re-executar com o mesmo SHA-256 local detecta que já está sincronizado
    synced_res = snapshot.update_sisu_snapshot(cache_dir=cache_dir)
    assert synced_res.atualizado is False

    # Download adulterado não sobrescreve o cache válido existente
    remote_manifest_bad = dict(remote_manifest, sha256="f" * 64)
    responses[f"{base_dl}/manifest.json"] = json.dumps(remote_manifest_bad).encode("utf-8")
    with pytest.raises(ValueError, match="SHA-256"):
        snapshot.update_sisu_snapshot(cache_dir=cache_dir)
    assert compute_sha256(cache_dir / snapshot.CATALOG_FILENAME) == good_sha


def test_update_sisu_snapshot_atom_fallback_on_api_403_and_direct_tag(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache_dir = tmp_path / "cache"
    payload_cat = _REPO_ROOT / "tests" / "fixtures" / "sisu_sample.json.gz"
    gz_bytes = payload_cat.read_bytes()
    good_sha = compute_sha256(payload_cat)

    remote_manifest = {
        "schema_version": "1.0",
        "generated_at": "2026-12-14T08:14:27Z",
        "filename": "sisu-catalog.json.gz",
        "sha256": good_sha,
        "size_bytes": len(gz_bytes),
        "total_ofertas": 50,
        "total_ies": 10,
        "total_ufs": 5,
        "edicoes_oferta": [2025],
        "edicoes_corte": [2024, 2025],
        "fonte": "Mock Atom Fallback",
    }
    atom_xml = (
        b'<?xml version="1.0" encoding="UTF-8"?>'
        b'<feed xmlns="http://www.w3.org/2005/Atom">'
        b"<entry>"
        b'<link rel="alternate" type="text/html" '
        b'href="https://github.com/vstiago/estudante-br/releases/tag/data-sisu-2026.12"/>'
        b"</entry>"
        b"</feed>"
    )

    base_dl = "https://github.com/vstiago/estudante-br/releases/download/data-sisu-2026.12"
    seen_urls: list[str] = []

    def fake_get(url: str) -> bytes:
        seen_urls.append(url)
        if url.endswith("/releases"):
            raise urllib.error.HTTPError(url, 403, "Forbidden", hdrs=HTTPMessage(), fp=None)
        if url.endswith("/releases.atom"):
            return atom_xml
        if url == f"{base_dl}/manifest.json":
            return json.dumps(remote_manifest).encode("utf-8")
        if url == f"{base_dl}/sisu-catalog.json.gz":
            return gz_bytes
        raise AssertionError(f"URL inesperada: {url}")

    monkeypatch.setattr(
        "ecobr_core.snapshots.http_get_bytes",
        lambda url, **_kwargs: (200, fake_get(url)),
    )
    monkeypatch.setattr(snapshot, "_http_get_bytes", fake_get)

    res_atom = snapshot.update_sisu_snapshot(cache_dir=cache_dir, check_only=True)
    assert res_atom.tag_release == "data-sisu-2026.12"
    assert res_atom.sha256_novo == good_sha

    seen_urls.clear()
    res_direct = snapshot.update_sisu_snapshot(
        tag="data-sisu-2026.12",
        cache_dir=cache_dir,
        check_only=False,
    )
    assert res_direct.atualizado is True
    assert all("/api.github.com/" not in u for u in seen_urls)
    assert compute_sha256(cache_dir / snapshot.CATALOG_FILENAME) == good_sha


def test_fetch_sisu_api_allow_closed_exit_and_github_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gh_out = tmp_path / "github_output.txt"

    import urllib.request

    def fake_urlopen(*args: Any, **kwargs: Any) -> Any:
        url = str(args[0].full_url) if hasattr(args[0], "full_url") else str(args[0])
        raise urllib.error.HTTPError(url, 403, "Forbidden", hdrs=HTTPMessage(), fp=None)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)

    with pytest.raises(fetch_sisu_api.SisuApiClosedError):
        fetch_sisu_api._fetch_json("https://sisu-api.sisu.mec.gov.br/api/v1/oferta/instituicoes")

    code = fetch_sisu_api.main(
        [
            "--output-dir",
            str(tmp_path / "dist"),
            "--allow-closed-exit",
            "--github-output",
            str(gh_out),
        ]
    )
    assert code == 0
    out_text = gh_out.read_text(encoding="utf-8")
    assert "sisu_available=false" in out_text
    assert "sisu_changed=false" in out_text


def test_bump_normative_2027_helper_isolated(tmp_path: Path) -> None:
    import shutil
    import tomllib
    from decimal import Decimal

    from scripts.bump_normative_2027 import bump_normative_toml

    from estudante_br.core.params import EstudanteParams

    src_toml = _REPO_ROOT / "src" / "estudante_br" / "data" / "2027-01.toml"
    tmp_toml = tmp_path / "2027-01.toml"
    shutil.copy2(src_toml, tmp_toml)
    tmp_toml.write_text(
        tmp_toml.read_text(encoding="utf-8").replace("provisional = false", "provisional = true"),
        encoding="utf-8",
    )

    dry = bump_normative_toml(
        "1750.00",
        "Decreto nº 12.999/2026 (DOU 30/12/2026)",
        data_dir=tmp_path,
        dry_run=True,
    )
    assert dry["dry_run"] == "True"
    assert dry["horario"] == "8.33"
    assert tomllib.loads(tmp_toml.read_text(encoding="utf-8"))["meta"]["provisional"] is True

    applied_220 = bump_normative_toml(
        "1750.00",
        "Decreto nº 12.999/2026 (DOU 30/12/2026)",
        divisor_horario=220,
        data_dir=tmp_path,
        dry_run=False,
    )
    assert applied_220["mensal"] == "1750.00"
    assert applied_220["diario"] == "58.33"
    assert applied_220["horario"] == "7.95"

    parsed = EstudanteParams.model_validate(tomllib.loads(tmp_toml.read_text(encoding="utf-8")))
    assert parsed.meta.provisional is False
    assert parsed.salario_minimo.mensal == Decimal("1750.00")
    assert parsed.salario_minimo.diario == Decimal("58.33")
    assert parsed.salario_minimo.horario == Decimal("7.95")
    assert "12.999/2026" in parsed.meta.base_legal_sm

    overridden = bump_normative_toml(
        "1743.00",
        "Decreto nº 13.219/2026",
        horario_override="8.72",
        data_dir=tmp_path,
        dry_run=True,
    )
    assert overridden["horario"] == "8.72"
