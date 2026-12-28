"""Testes do ETL, catálogo compacto enem-proprio-v1, manifesto e validador estrito."""

from __future__ import annotations

import copy
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from etl.compile_enem_proprio import (
    DEFAULT_SEED_PATH,
    ENEM_PROPRIO_CATALOG_FILENAME,
    ENEM_PROPRIO_MANIFEST_FILENAME,
    ENEM_PROPRIO_SCHEMA,
    INSTITUICAO_FIELDS,
    MAX_ENEM_PROPRIO_GZIP_BYTES,
    OFERTA_FIELDS,
    compile_enem_proprio,
)
from etl.validate_catalogs import validate_enem_proprio_files
from pydantic import ValidationError

from estudante_br.core.snapshot import EnemProprioManifest

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_CAT_DIR = REPO_ROOT / "src" / "estudante_br" / "data" / "catalogs"
WEB_DATA_DIR = REPO_ROOT / "web" / "data"


def _minimal_seed() -> dict[str, Any]:
    return {
        "meta": {
            "schema_version": "1.0",
            "generated_at": "2026-12-28T00:00:00Z",
            "fonte": "Seed sintético de teste.",
            "nota": "Somente para testes automatizados.",
        },
        "instituicoes": [
            {
                "id": "inst_ativa",
                "ies_sigla": "UEX",
                "titulo": "ENEM-UEX",
                "banca": "BANCA",
                "uf": "SP",
                "status_catalogo": "ativo",
                "vagas_total": 100,
                "inscricoes_inicio": "2026-11-01",
                "inscricoes_fim": "2026-11-30",
                "taxa_inscricao_centavos": 3000,
                "edicoes_aceitas": [2025, 2026],
                "max_opcoes": 2,
                "permite_ampla_concorrencia": True,
                "redacao_padronizada": False,
                "modalidades": ["AC", "EP"],
                "modalidades_detalhes": {
                    "AC": "Ampla concorrência.",
                    "EP": "Escola pública.",
                },
                "media_minima_geral_sem_pesos": 400,
                "exige_redacao_positiva": True,
                "url_oficial": "https://exemplo.edu.br/enem/",
                "notas_normativas": "Regra de teste.",
                "ofertas": [
                    {
                        "id": "uex_cc",
                        "curso": "Ciência da Computação",
                        "campus": "Campinas",
                        "unidade": "IC",
                        "turno": "Integral",
                        "grande_area": "Exatas",
                        "pesos": {"cn": 1, "ch": 1, "lc": 2, "mt": 3, "red": 2},
                        "minimos": {
                            "cn": 400,
                            "ch": None,
                            "lc": 400,
                            "mt": 450,
                            "red": 400,
                            "geral": 400,
                        },
                        "vagas_ref": 40,
                        "referencia_corte_ac": None,
                    }
                ],
            },
            {
                "id": "inst_guia",
                "ies_sigla": "UGX",
                "titulo": "Guia UGX",
                "banca": "CEPS",
                "uf": "PA",
                "status_catalogo": "guia_extensivel",
                "vagas_total": None,
                "inscricoes_inicio": None,
                "inscricoes_fim": None,
                "taxa_inscricao_centavos": 0,
                "edicoes_aceitas": [],
                "max_opcoes": None,
                "permite_ampla_concorrencia": True,
                "redacao_padronizada": False,
                "modalidades": [],
                "modalidades_detalhes": {},
                "media_minima_geral_sem_pesos": None,
                "exige_redacao_positiva": True,
                "url_oficial": "https://ugx.edu.br/",
                "notas_normativas": "Entrada extensível de teste.",
                "ofertas": [],
            },
        ],
    }


def _write_repacked(
    cat_path: Path,
    man_path: Path,
    payload: dict[str, Any],
    manifest: dict[str, Any],
) -> None:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    gz = gzip.compress(raw, compresslevel=9, mtime=0)
    cat_path.write_bytes(gz)
    updated = dict(manifest)
    updated["sha256"] = hashlib.sha256(gz).hexdigest()
    updated["size_bytes_gzip"] = len(gz)
    updated["size_bytes_raw"] = len(raw)
    if isinstance(payload.get("strings"), list):
        updated["unique_strings"] = len(payload["strings"])
    man_path.write_text(json.dumps(updated, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _compile_to_tmp(
    tmp_path: Path, seed: dict[str, Any] | None = None
) -> tuple[Path, Path, dict[str, Any], dict[str, Any]]:
    seed_path = tmp_path / "seed.json"
    seed_path.write_text(
        json.dumps(seed if seed is not None else _minimal_seed(), ensure_ascii=False),
        encoding="utf-8",
    )
    cat_path = tmp_path / ENEM_PROPRIO_CATALOG_FILENAME
    man_path = tmp_path / ENEM_PROPRIO_MANIFEST_FILENAME
    manifest = compile_enem_proprio(seed_path, cat_path, man_path)
    payload = json.loads(gzip.decompress(cat_path.read_bytes()).decode("utf-8"))
    return cat_path, man_path, payload, manifest


def test_compile_deterministic_sha256_and_roundtrip(tmp_path: Path) -> None:
    seed = _minimal_seed()
    dir_a = tmp_path / "a"
    dir_b = tmp_path / "b"
    dir_a.mkdir()
    dir_b.mkdir()
    cat_a, man_a, payload_a, meta_a = _compile_to_tmp(dir_a, seed)
    cat_b, _man_b, _payload_b, meta_b = _compile_to_tmp(dir_b, seed)

    assert meta_a["sha256"] == meta_b["sha256"]
    assert cat_a.read_bytes() == cat_b.read_bytes()
    assert meta_a["schema"] == ENEM_PROPRIO_SCHEMA
    assert meta_a["total_instituicoes"] == 2
    assert meta_a["total_instituicoes_ativas"] == 1
    assert meta_a["total_ofertas"] == 1

    # String interning round-trip
    strings: list[str] = payload_a["strings"]
    inst0 = dict(zip(INSTITUICAO_FIELDS, payload_a["instituicoes"][0], strict=True))
    assert strings[inst0["id"]] == "inst_ativa"
    assert strings[inst0["titulo"]] == "ENEM-UEX"
    assert strings[inst0["url_oficial"]] == "https://exemplo.edu.br/enem/"
    assert [strings[m] for m in inst0["modalidades"]] == ["AC", "EP"]
    assert {strings[k]: strings[v] for k, v in inst0["modalidades_detalhes"]} == {
        "AC": "Ampla concorrência.",
        "EP": "Escola pública.",
    }

    of0 = dict(zip(OFERTA_FIELDS, payload_a["ofertas"][0], strict=True))
    assert strings[of0["id"]] == "uex_cc"
    assert strings[of0["curso"]] == "Ciência da Computação"
    assert strings[of0["unidade"]] == "IC"
    assert of0["peso_mt"] == 3
    assert of0["min_ch"] is None
    assert of0["min_mt"] == 450

    summary = validate_enem_proprio_files(cat_a, man_a)
    assert summary["total_ofertas"] == 1
    assert summary["unique_strings"] == len(strings)


def test_real_promoted_catalog_parity_and_budget() -> None:
    src_cat = SRC_CAT_DIR / ENEM_PROPRIO_CATALOG_FILENAME
    src_man = SRC_CAT_DIR / ENEM_PROPRIO_MANIFEST_FILENAME
    web_cat = WEB_DATA_DIR / ENEM_PROPRIO_CATALOG_FILENAME
    web_man = WEB_DATA_DIR / ENEM_PROPRIO_MANIFEST_FILENAME

    summary = validate_enem_proprio_files(
        src_cat,
        src_man,
        web_catalog_path=web_cat,
        web_manifest_path=web_man,
    )
    assert summary["parity_checked"] is True
    assert summary["size_bytes_gzip"] < MAX_ENEM_PROPRIO_GZIP_BYTES
    assert summary["total_instituicoes"] == 6
    assert summary["total_instituicoes_ativas"] == 3
    assert summary["total_ofertas"] == 61

    payload = json.loads(gzip.decompress(src_cat.read_bytes()).decode("utf-8"))
    strings: list[str] = payload["strings"]
    by_id = {
        strings[row[0]]: dict(zip(INSTITUICAO_FIELDS, row, strict=True))
        for row in payload["instituicoes"]
    }
    assert set(by_id) == {
        "enem_usp",
        "enem_unicamp",
        "unesp_enem",
        "acesso_enem_unb",
        "ps_ufpa",
        "enem_uerj",
    }
    assert by_id["enem_usp"]["vagas_total"] == 1500
    assert by_id["enem_usp"]["permite_ampla_concorrencia"] is True
    assert by_id["enem_usp"]["redacao_padronizada"] is False
    assert by_id["enem_unicamp"]["permite_ampla_concorrencia"] is False
    assert by_id["enem_unicamp"]["redacao_padronizada"] is True
    assert by_id["enem_unicamp"]["edicoes_aceitas"] == [2026]
    assert by_id["unesp_enem"]["edicoes_aceitas"] == [2025, 2026]
    assert by_id["unesp_enem"]["media_minima_geral_sem_pesos"] == 400
    assert by_id["acesso_enem_unb"]["taxa_inscricao_centavos"] == 0
    for ext_id in ("acesso_enem_unb", "ps_ufpa", "enem_uerj"):
        assert strings[by_id[ext_id]["status_catalogo"]] == "guia_extensivel"

    # Re-compilar seed oficial deve produzir SHA-256 idêntico ao promovido
    assert DEFAULT_SEED_PATH.exists()


def test_real_seed_recompiles_byte_identical(tmp_path: Path) -> None:
    out_cat = tmp_path / ENEM_PROPRIO_CATALOG_FILENAME
    out_man = tmp_path / ENEM_PROPRIO_MANIFEST_FILENAME
    compile_enem_proprio(REPO_ROOT / DEFAULT_SEED_PATH, out_cat, out_man)
    assert out_cat.read_bytes() == (SRC_CAT_DIR / ENEM_PROPRIO_CATALOG_FILENAME).read_bytes()
    assert out_man.read_bytes() == (SRC_CAT_DIR / ENEM_PROPRIO_MANIFEST_FILENAME).read_bytes()


def test_compile_rejects_guia_extensivel_with_ofertas(tmp_path: Path) -> None:
    seed = _minimal_seed()
    seed["instituicoes"][1]["ofertas"] = [copy.deepcopy(seed["instituicoes"][0]["ofertas"][0])]
    seed["instituicoes"][1]["ofertas"][0]["id"] = "ugx_bad"
    with pytest.raises(ValueError, match="guia_extensivel"):
        _compile_to_tmp(tmp_path, seed)


def test_compile_rejects_inverted_dates(tmp_path: Path) -> None:
    seed = _minimal_seed()
    seed["instituicoes"][0]["inscricoes_inicio"] = "2026-12-10"
    seed["instituicoes"][0]["inscricoes_fim"] = "2026-11-01"
    with pytest.raises(ValueError, match="Janela de inscrição inválida"):
        _compile_to_tmp(tmp_path, seed)


def test_validate_rejects_pii_and_copyright(tmp_path: Path) -> None:
    cat, man, payload, manifest = _compile_to_tmp(tmp_path)

    bad_pii = copy.deepcopy(payload)
    bad_pii["CPF"] = "00000000000"
    _write_repacked(cat, man, bad_pii, manifest)
    with pytest.raises(ValueError, match="Zero-PII"):
        validate_enem_proprio_files(cat, man)

    bad_cp = copy.deepcopy(payload)
    bad_cp["ENUNCIADO"] = "texto de questão"
    _write_repacked(cat, man, bad_cp, manifest)
    with pytest.raises(ValueError, match="Zero-Copyright"):
        validate_enem_proprio_files(cat, man)


def test_validate_rejects_extra_key_manifest_and_payload(tmp_path: Path) -> None:
    cat, man, payload, manifest = _compile_to_tmp(tmp_path)

    bad_man = dict(manifest)
    bad_man["extra_field"] = "nope"
    man.write_text(json.dumps(bad_man, indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="Chaves não permitidas"):
        validate_enem_proprio_files(cat, man)

    bad_payload = copy.deepcopy(payload)
    bad_payload["extra"] = 123
    _write_repacked(cat, man, bad_payload, manifest)
    with pytest.raises(ValueError, match="Chaves não permitidas"):
        validate_enem_proprio_files(cat, man)


def test_validate_rejects_bad_weights_minimums_interning_url_bool(tmp_path: Path) -> None:
    cat, man, payload, manifest = _compile_to_tmp(tmp_path)

    # peso <= 0
    bad_peso = copy.deepcopy(payload)
    bad_peso["ofertas"][0][7] = 0
    _write_repacked(cat, man, bad_peso, manifest)
    with pytest.raises(ValueError, match="Peso inválido"):
        validate_enem_proprio_files(cat, man)

    # peso bool
    bad_peso_bool = copy.deepcopy(payload)
    bad_peso_bool["ofertas"][0][7] = True
    _write_repacked(cat, man, bad_peso_bool, manifest)
    with pytest.raises(ValueError, match="Peso inválido"):
        validate_enem_proprio_files(cat, man)

    # nota mínima > 1000
    bad_min = copy.deepcopy(payload)
    bad_min["ofertas"][0][12] = 1001
    _write_repacked(cat, man, bad_min, manifest)
    with pytest.raises(ValueError, match="Nota inválida"):
        validate_enem_proprio_files(cat, man)

    # índice interning fora do limite
    bad_idx = copy.deepcopy(payload)
    bad_idx["ofertas"][0][2] = len(bad_idx["strings"])
    _write_repacked(cat, man, bad_idx, manifest)
    with pytest.raises(ValueError, match="string interning"):
        validate_enem_proprio_files(cat, man)

    # URL não-https
    bad_url = copy.deepcopy(payload)
    url_idx = bad_url["instituicoes"][0][17]
    bad_url["strings"][url_idx] = "http://exemplo.edu.br/"
    _write_repacked(cat, man, bad_url, manifest)
    with pytest.raises(ValueError, match="https://"):
        validate_enem_proprio_files(cat, man)

    # redacao_padronizada não-bool
    bad_bool = copy.deepcopy(payload)
    bad_bool["instituicoes"][0][13] = 1
    _write_repacked(cat, man, bad_bool, manifest)
    with pytest.raises(ValueError, match="redacao_padronizada"):
        validate_enem_proprio_files(cat, man)


def test_validate_rejects_sha256_mismatch_and_web_parity_drift(tmp_path: Path) -> None:
    cat, man, _payload, manifest = _compile_to_tmp(tmp_path)

    bad_sha = dict(manifest)
    bad_sha["sha256"] = "0" * 64
    man.write_text(json.dumps(bad_sha, indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256"):
        validate_enem_proprio_files(cat, man)

    # Restaura manifesto válido e simula drift em web/
    man.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    web_cat = tmp_path / "web_cat.json.gz"
    web_man = tmp_path / "web_man.json"
    web_cat.write_bytes(b"corrupted")
    web_man.write_bytes(man.read_bytes())
    with pytest.raises(ValueError, match="Paridade"):
        validate_enem_proprio_files(cat, man, web_catalog_path=web_cat, web_manifest_path=web_man)

    # Orçamento gzip excedido
    with pytest.raises(ValueError, match="excede orçamento"):
        validate_enem_proprio_files(cat, man, max_gzip_bytes=10)


def test_enem_proprio_manifest_model_strictness() -> None:
    raw = (SRC_CAT_DIR / ENEM_PROPRIO_MANIFEST_FILENAME).read_text(encoding="utf-8")
    manifest = EnemProprioManifest.model_validate_json(raw)
    assert manifest.catalog_schema == ENEM_PROPRIO_SCHEMA
    assert manifest.total_instituicoes == 6
    assert manifest.total_ofertas == 61

    with pytest.raises(ValidationError):
        EnemProprioManifest.model_validate(
            {**json.loads(raw), "total_ofertas": True}  # bool não é StrictInt
        )
    with pytest.raises(ValidationError):
        EnemProprioManifest.model_validate({**json.loads(raw), "size_bytes_gzip": -1})
    with pytest.raises(ValidationError):
        manifest.total_ofertas = 99
