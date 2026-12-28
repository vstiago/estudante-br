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
    promote_artifacts,
)
from etl.compile_enem_proprio import main as compile_main
from etl.validate_catalogs import main as validate_main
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
                    "EP": "Escola pública.",
                    "AC": "Ampla concorrência.",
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

    # String interning round-trip e ordem canônica de modalidades_detalhes
    strings: list[str] = payload_a["strings"]
    inst0 = dict(zip(INSTITUICAO_FIELDS, payload_a["instituicoes"][0], strict=True))
    assert strings[inst0["id"]] == "inst_ativa"
    assert strings[inst0["titulo"]] == "ENEM-UEX"
    assert strings[inst0["url_oficial"]] == "https://exemplo.edu.br/enem/"
    assert [strings[m] for m in inst0["modalidades"]] == ["AC", "EP"]
    assert [strings[k] for k, _v in inst0["modalidades_detalhes"]] == ["AC", "EP"]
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


def test_real_promoted_catalog_parity_budget_and_2027_facts() -> None:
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

    # Invariantes factuais ciclo 2027
    assert by_id["enem_usp"]["vagas_total"] == 1500
    assert by_id["enem_usp"]["permite_ampla_concorrencia"] is True
    assert by_id["enem_usp"]["redacao_padronizada"] is False
    assert "FUVEST" in strings[by_id["enem_usp"]["notas_normativas"]]
    assert "isenção" in strings[by_id["enem_usp"]["notas_normativas"]]

    assert by_id["enem_unicamp"]["vagas_total"] == 431
    assert by_id["enem_unicamp"]["taxa_inscricao_centavos"] == 5000  # R$ 50,00 em 2027
    assert by_id["enem_unicamp"]["permite_ampla_concorrencia"] is False
    assert by_id["enem_unicamp"]["redacao_padronizada"] is True
    assert by_id["enem_unicamp"]["edicoes_aceitas"] == [2026]
    assert "redação maior que zero" in strings[by_id["enem_unicamp"]["notas_normativas"]]

    assert by_id["unesp_enem"]["vagas_total"] == 726
    assert by_id["unesp_enem"]["edicoes_aceitas"] == [2025, 2026]
    assert by_id["unesp_enem"]["media_minima_geral_sem_pesos"] == 400
    assert "zerar qualquer prova objetiva" in strings[by_id["unesp_enem"]["notas_normativas"]]

    assert by_id["acesso_enem_unb"]["taxa_inscricao_centavos"] == 0
    for ext_id in ("acesso_enem_unb", "ps_ufpa", "enem_uerj"):
        assert strings[by_id[ext_id]["status_catalogo"]] == "guia_extensivel"
    for active_id in ("enem_usp", "enem_unicamp", "unesp_enem"):
        ini = strings[by_id[active_id]["inscricoes_inicio"]]
        fim = strings[by_id[active_id]["inscricoes_fim"]]
        assert ini <= fim

    # Ofertas verificadas e honestidade dos campos
    ofertas_by_id = {
        strings[row[0]]: dict(zip(OFERTA_FIELDS, row, strict=True)) for row in payload["ofertas"]
    }
    assert len(ofertas_by_id) == 61
    assert all(of["referencia_corte_ac"] is None for of in ofertas_by_id.values())

    for med_id in ("usp_med_sp", "usp_med_rp", "usp_med_bauru"):
        med = ofertas_by_id[med_id]
        assert (
            med["peso_cn"],
            med["peso_ch"],
            med["peso_lc"],
            med["peso_mt"],
            med["peso_red"],
        ) == (3, 2, 2, 2, 2)
        assert (med["min_cn"], med["min_ch"], med["min_lc"], med["min_mt"], med["min_red"]) == (
            500,
            500,
            500,
            500,
            500,
        )

    for poli_id in (
        "usp_eng_civil_poli",
        "usp_eng_eletrica_poli",
        "usp_eng_prod_poli",
        "usp_eng_comp_poli",
    ):
        poli = ofertas_by_id[poli_id]
        assert (
            poli["peso_cn"],
            poli["peso_ch"],
            poli["peso_lc"],
            poli["peso_mt"],
            poli["peso_red"],
        ) == (2.5, 1.5, 2, 2.5, 1.5)
        assert (
            poli["min_cn"],
            poli["min_ch"],
            poli["min_lc"],
            poli["min_mt"],
            poli["min_red"],
        ) == (500, 500, 500, 500, 500)

    umed = ofertas_by_id["unicamp_med"]
    assert (
        umed["peso_cn"],
        umed["peso_ch"],
        umed["peso_lc"],
        umed["peso_mt"],
        umed["peso_red"],
    ) == (3, 2, 2, 2, 3)
    assert (umed["min_cn"], umed["min_ch"], umed["min_lc"], umed["min_mt"], umed["min_red"]) == (
        500,
        500,
        500,
        500,
        700,
    )

    unesp_idx = next(
        idx for idx, row in enumerate(payload["instituicoes"]) if strings[row[0]] == "unesp_enem"
    )
    unesp_ofertas = [of for of in ofertas_by_id.values() if of["inst_idx"] == unesp_idx]
    assert len(unesp_ofertas) == 19
    for of in unesp_ofertas:
        assert of["peso_cn"] + of["peso_ch"] + of["peso_lc"] + of["peso_mt"] + of["peso_red"] == 8

    # Demais cursos USP e Unicamp não confirmados devem manter pisos nulos
    verified_ids = {
        "usp_med_sp",
        "usp_med_rp",
        "usp_med_bauru",
        "usp_eng_civil_poli",
        "usp_eng_eletrica_poli",
        "usp_eng_prod_poli",
        "usp_eng_comp_poli",
        "unicamp_med",
    }
    for of_id, of in ofertas_by_id.items():
        if of_id.startswith(("usp_", "unicamp_")) and of_id not in verified_ids:
            assert (
                of["min_cn"],
                of["min_ch"],
                of["min_lc"],
                of["min_mt"],
                of["min_red"],
                of["min_geral"],
            ) == (None, None, None, None, None, None)


def test_real_seed_recompiles_byte_identical(tmp_path: Path) -> None:
    out_cat = tmp_path / ENEM_PROPRIO_CATALOG_FILENAME
    out_man = tmp_path / ENEM_PROPRIO_MANIFEST_FILENAME
    compile_enem_proprio(REPO_ROOT / DEFAULT_SEED_PATH, out_cat, out_man)
    assert out_cat.read_bytes()[9] == 0x03
    assert out_cat.read_bytes() == (SRC_CAT_DIR / ENEM_PROPRIO_CATALOG_FILENAME).read_bytes()
    assert out_man.read_bytes() == (SRC_CAT_DIR / ENEM_PROPRIO_MANIFEST_FILENAME).read_bytes()


def test_compile_rejects_guia_extensivel_and_policy_inconsistencies(tmp_path: Path) -> None:
    seed = _minimal_seed()
    seed["instituicoes"][1]["ofertas"] = [copy.deepcopy(seed["instituicoes"][0]["ofertas"][0])]
    seed["instituicoes"][1]["ofertas"][0]["id"] = "ugx_bad"
    with pytest.raises(ValueError, match="guia_extensivel"):
        _compile_to_tmp(tmp_path, seed)

    seed_dates = _minimal_seed()
    seed_dates["instituicoes"][0]["inscricoes_inicio"] = "2026-12-10"
    seed_dates["instituicoes"][0]["inscricoes_fim"] = "2026-11-01"
    with pytest.raises(ValueError, match="Janela de inscrição inválida"):
        _compile_to_tmp(tmp_path, seed_dates)

    seed_ac = _minimal_seed()
    seed_ac["instituicoes"][0]["permite_ampla_concorrencia"] = False
    with pytest.raises(ValueError, match="permite_ampla_concorrencia=False"):
        _compile_to_tmp(tmp_path, seed_ac)

    seed_det = _minimal_seed()
    seed_det["instituicoes"][0]["modalidades_detalhes"] = {}
    with pytest.raises(ValueError, match="modalidades_detalhes"):
        _compile_to_tmp(tmp_path, seed_det)

    seed_dup_mod = _minimal_seed()
    seed_dup_mod["instituicoes"][0]["modalidades"] = ["AC", "AC"]
    with pytest.raises(ValueError, match="Modalidade duplicada"):
        _compile_to_tmp(tmp_path, seed_dup_mod)

    seed_dup_ed = _minimal_seed()
    seed_dup_ed["instituicoes"][0]["edicoes_aceitas"] = [2026, 2026]
    with pytest.raises(ValueError, match="Ano duplicado"):
        _compile_to_tmp(tmp_path, seed_dup_ed)

    seed_dup_inst = _minimal_seed()
    seed_dup_inst["instituicoes"][1]["id"] = "inst_ativa"
    with pytest.raises(ValueError, match="ID de instituição duplicado"):
        _compile_to_tmp(tmp_path, seed_dup_inst)

    seed_dup_of = _minimal_seed()
    seed_dup_of["instituicoes"][0]["ofertas"].append(
        copy.deepcopy(seed_dup_of["instituicoes"][0]["ofertas"][0])
    )
    with pytest.raises(ValueError, match="ID de oferta duplicado"):
        _compile_to_tmp(tmp_path, seed_dup_of)


def test_compile_rejects_bad_generated_at_urls_bool_and_nan(tmp_path: Path) -> None:
    seed_ts = _minimal_seed()
    seed_ts["meta"]["generated_at"] = ""
    with pytest.raises(ValueError, match=r"meta\.generated_at"):
        _compile_to_tmp(tmp_path, seed_ts)

    seed_tz = _minimal_seed()
    seed_tz["meta"]["generated_at"] = "2026-12-28T00:00:00-03:00"
    with pytest.raises(ValueError, match="UTC"):
        _compile_to_tmp(tmp_path, seed_tz)

    for bad_url in (
        "http://exemplo.edu.br/",
        "https://user:pass@exemplo.edu.br/",
        "https:///sem-host",
        "https://exemplo.edu.br/com espaco",
        "https://exemplo.edu.br/\x01ctrl",
    ):
        seed_u = _minimal_seed()
        seed_u["instituicoes"][0]["url_oficial"] = bad_url
        with pytest.raises(ValueError, match="URL oficial"):
            _compile_to_tmp(tmp_path, seed_u)

    seed_bool = _minimal_seed()
    seed_bool["instituicoes"][0]["vagas_total"] = True
    with pytest.raises(ValueError, match="vagas_total"):
        _compile_to_tmp(tmp_path, seed_bool)

    nan_path = tmp_path / "nan.json"
    nan_path.write_text(
        json.dumps(_minimal_seed(), ensure_ascii=False).replace("450", "NaN", 1),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Constante JSON"):
        compile_enem_proprio(
            nan_path,
            tmp_path / ENEM_PROPRIO_CATALOG_FILENAME,
            tmp_path / ENEM_PROPRIO_MANIFEST_FILENAME,
        )


def test_validate_rejects_pii_copyright_meta_mismatch_and_whitespace(tmp_path: Path) -> None:
    cat, man, payload, manifest = _compile_to_tmp(tmp_path)

    # PII no payload
    bad_pii = copy.deepcopy(payload)
    bad_pii["CPF"] = "00000000000"
    _write_repacked(cat, man, bad_pii, manifest)
    with pytest.raises(ValueError, match="Zero-PII"):
        validate_enem_proprio_files(cat, man)

    # PII no raw_manifest
    bad_man_pii = dict(manifest)
    bad_man_pii["NU_INSCRICAO"] = "123"
    man.write_text(json.dumps(bad_man_pii, indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="Zero-PII"):
        validate_enem_proprio_files(cat, man)

    # PII aninhado em ofertas[0]
    bad_of_pii = copy.deepcopy(payload)
    bad_of_pii["ofertas"][0].append({"CPF": "000"})
    _write_repacked(cat, man, bad_of_pii, manifest)
    with pytest.raises(ValueError, match="Zero-PII"):
        validate_enem_proprio_files(cat, man)

    # Copyright
    bad_cp = copy.deepcopy(payload)
    bad_cp["ENUNCIADO"] = "texto de questão"
    _write_repacked(cat, man, bad_cp, manifest)
    with pytest.raises(ValueError, match="Zero-Copyright"):
        validate_enem_proprio_files(cat, man)

    # data["nota"] != manifest["nota"]
    bad_nota = copy.deepcopy(payload)
    bad_nota["nota"] = "Nota divergente."
    _write_repacked(cat, man, bad_nota, manifest)
    with pytest.raises(ValueError, match="Metadado 'nota' diverge"):
        validate_enem_proprio_files(cat, man)

    # String com espaço nas pontas
    bad_ws = copy.deepcopy(payload)
    bad_ws["strings"][0] = f" {bad_ws['strings'][0]} "
    _write_repacked(cat, man, bad_ws, manifest)
    with pytest.raises(ValueError, match="String inválida"):
        validate_enem_proprio_files(cat, man)


def test_validate_rejects_extra_key_weights_minimums_interning_url_bool(tmp_path: Path) -> None:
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

    bad_peso = copy.deepcopy(payload)
    bad_peso["ofertas"][0][7] = 0
    _write_repacked(cat, man, bad_peso, manifest)
    with pytest.raises(ValueError, match="Peso inválido"):
        validate_enem_proprio_files(cat, man)

    bad_peso_bool = copy.deepcopy(payload)
    bad_peso_bool["ofertas"][0][7] = True
    _write_repacked(cat, man, bad_peso_bool, manifest)
    with pytest.raises(ValueError, match="Peso inválido"):
        validate_enem_proprio_files(cat, man)

    for bad_score in (-1, 1001):
        bad_min = copy.deepcopy(payload)
        bad_min["ofertas"][0][12] = bad_score
        _write_repacked(cat, man, bad_min, manifest)
        with pytest.raises(ValueError, match="Nota inválida"):
            validate_enem_proprio_files(cat, man)

    bad_idx = copy.deepcopy(payload)
    bad_idx["ofertas"][0][2] = len(bad_idx["strings"])
    _write_repacked(cat, man, bad_idx, manifest)
    with pytest.raises(ValueError, match="string interning"):
        validate_enem_proprio_files(cat, man)

    bad_url = copy.deepcopy(payload)
    bad_url["strings"][bad_url["instituicoes"][0][17]] = "https://user:pass@exemplo.edu.br/"
    _write_repacked(cat, man, bad_url, manifest)
    with pytest.raises(ValueError, match="credenciais"):
        validate_enem_proprio_files(cat, man)

    bad_bool = copy.deepcopy(payload)
    bad_bool["instituicoes"][0][13] = 1
    _write_repacked(cat, man, bad_bool, manifest)
    with pytest.raises(ValueError, match="redacao_padronizada"):
        validate_enem_proprio_files(cat, man)

    # permite_ampla_concorrencia=False com AC presente
    bad_ac = copy.deepcopy(payload)
    bad_ac["instituicoes"][0][12] = False
    _write_repacked(cat, man, bad_ac, manifest)
    with pytest.raises(ValueError, match="permite_ampla_concorrencia=False"):
        validate_enem_proprio_files(cat, man)

    # Edições duplicadas
    bad_ed = copy.deepcopy(payload)
    bad_ed["instituicoes"][0][10] = [2026, 2026]
    _write_repacked(cat, man, bad_ed, manifest)
    with pytest.raises(ValueError, match="duplicatas"):
        validate_enem_proprio_files(cat, man)


def test_validate_rejects_sha256_mismatch_parity_drift_and_budget(tmp_path: Path) -> None:
    cat, man, _payload, manifest = _compile_to_tmp(tmp_path)

    bad_sha = dict(manifest)
    bad_sha["sha256"] = "0" * 64
    man.write_text(json.dumps(bad_sha, indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="SHA-256"):
        validate_enem_proprio_files(cat, man)

    man.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    web_cat = tmp_path / "web_cat.json.gz"
    web_man = tmp_path / "web_man.json"
    web_cat.write_bytes(b"corrupted")
    web_man.write_bytes(man.read_bytes())
    with pytest.raises(ValueError, match="Paridade"):
        validate_enem_proprio_files(cat, man, web_catalog_path=web_cat, web_manifest_path=web_man)

    with pytest.raises(ValueError, match="excede orçamento"):
        validate_enem_proprio_files(cat, man, max_gzip_bytes=10)


def test_promote_rejects_wrong_filename_and_promotes_atomically(tmp_path: Path) -> None:
    cat, man, _payload, _manifest = _compile_to_tmp(tmp_path)

    with pytest.raises(ValueError, match="--promote exige"):
        compile_main(
            [
                "--input-json",
                str(REPO_ROOT / DEFAULT_SEED_PATH),
                "--output-gz",
                str(tmp_path / "foo.gz"),
                "--promote",
            ]
        )

    fake_root = tmp_path / "root"
    copied_gz, copied_man = promote_artifacts(cat, man, root_dir=fake_root)
    assert len(copied_gz) == 2 and len(copied_man) == 2
    for dest_gz, dest_man in zip(copied_gz, copied_man, strict=True):
        assert dest_gz.read_bytes() == cat.read_bytes()
        assert dest_man.read_bytes() == man.read_bytes()


def test_validate_cli_missing_and_partial_enem_proprio(tmp_path: Path) -> None:
    fake_cat = tmp_path / "catalogs"
    fake_cat.mkdir()
    for fname in (
        "tecnico-catalog.json.gz",
        "tecnico-manifest.json",
        "escolas-manifest.json",
    ):
        (fake_cat / fname).write_bytes((SRC_CAT_DIR / fname).read_bytes())

    # Ausente com --require-enem-proprio
    with pytest.raises(FileNotFoundError, match="obrigatório ausente"):
        validate_main(
            [
                "--catalogs-dir",
                str(fake_cat),
                "--root-dir",
                str(tmp_path),
                "--require-enem-proprio",
            ]
        )

    # Presença parcial em catalogs/ (só catálogo, sem manifesto) deve falhar mesmo sem --require
    (fake_cat / ENEM_PROPRIO_CATALOG_FILENAME).write_bytes(
        (SRC_CAT_DIR / ENEM_PROPRIO_CATALOG_FILENAME).read_bytes()
    )
    with pytest.raises(FileNotFoundError, match="Manifesto ENEM-próprio não encontrado"):
        validate_main(["--catalogs-dir", str(fake_cat), "--root-dir", str(tmp_path)])

    # Par completo em catalogs/ + parcial em web/data/ (só web_cat) deve falhar
    (fake_cat / ENEM_PROPRIO_MANIFEST_FILENAME).write_bytes(
        (SRC_CAT_DIR / ENEM_PROPRIO_MANIFEST_FILENAME).read_bytes()
    )
    web_data = tmp_path / "web" / "data"
    web_data.mkdir(parents=True)
    (web_data / ENEM_PROPRIO_CATALOG_FILENAME).write_bytes(
        (WEB_DATA_DIR / ENEM_PROPRIO_CATALOG_FILENAME).read_bytes()
    )
    with pytest.raises(FileNotFoundError, match="Manifesto web ENEM-próprio ausente"):
        validate_main(["--catalogs-dir", str(fake_cat), "--root-dir", str(tmp_path)])


def test_enem_proprio_manifest_model_strictness() -> None:
    raw = (SRC_CAT_DIR / ENEM_PROPRIO_MANIFEST_FILENAME).read_text(encoding="utf-8")
    manifest = EnemProprioManifest.model_validate_json(raw)
    assert manifest.catalog_schema == ENEM_PROPRIO_SCHEMA
    assert manifest.total_instituicoes == 6
    assert manifest.total_ofertas == 61

    with pytest.raises(ValidationError):
        EnemProprioManifest.model_validate({**json.loads(raw), "extra_key": 1})
    with pytest.raises(ValidationError):
        EnemProprioManifest.model_validate({**json.loads(raw), "total_ofertas": True})
    with pytest.raises(ValidationError):
        EnemProprioManifest.model_validate({**json.loads(raw), "size_bytes_gzip": -1})
    with pytest.raises(ValidationError):
        setattr(manifest, "total_ofertas", 99)  # noqa: B010
