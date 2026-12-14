"""Testes offline de Wave 4: Catálogo Técnico/CNCT (#24) e Escolas Básicas por UF (#25)."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

import pytest
from etl.compile_escolas_uf import (
    compile_escolas_shards_from_rows,
    merge_ideb_maps,
    parse_optional_ideb,
    write_escolas_shards_and_manifest,
)
from etl.compile_tecnico_catalog import (
    classify_rede_tipo,
    compile_tecnico_from_rows,
)
from etl.validate_catalogs import validate_escolas_files, validate_tecnico_files
from pydantic import ValidationError

from estudante_br.basica import (
    EscolasBuscaInput,
    buscar_escolas_basica,
)
from estudante_br.core import snapshot as snap_mod
from estudante_br.core.params import load_cnct_eixos
from estudante_br.core.snapshot import (
    ESCOLAS_MANIFEST_FILENAME,
    TECNICO_CATALOG_FILENAME,
    TECNICO_MANIFEST_FILENAME,
    load_escolas_manifest,
    load_escolas_uf,
    update_escolas_uf_snapshot,
    update_tecnico_snapshot,
)
from estudante_br.tecnico import (
    CatalogoTecnicoInput,
    consultar_catalogo_tecnico,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
CATALOGS_DIR = REPO_ROOT / "src" / "estudante_br" / "data" / "catalogs"
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
DF_SAMPLE_PATH = FIXTURES_DIR / "escolas_DF_sample.json.gz"
DF_MANIFEST_PATH = FIXTURES_DIR / "escolas_manifest_sample.json"


def test_cnct_eixos_toml_has_14_eixos_and_etec_benchmarks() -> None:
    cnct = load_cnct_eixos()
    assert len(cnct.eixos) == 14
    assert len(cnct.cursos_destaque) >= 10
    assert len(cnct.etec_demanda_referencia) >= 5


def test_bundled_tecnico_catalog_valid_and_searchable() -> None:
    summary = validate_tecnico_files(
        CATALOGS_DIR / TECNICO_CATALOG_FILENAME,
        CATALOGS_DIR / TECNICO_MANIFEST_FILENAME,
    )
    assert summary["total_ofertas"] >= 15_000
    assert summary["total_ufs"] == 27
    assert summary["size_bytes"] < 350_000

    res_etec = consultar_catalogo_tecnico(
        CatalogoTecnicoInput(uf="SP", rede="etec", curso_busca="Enfermagem", limite=10)
    )
    assert res_etec.total_ofertas_filtradas >= 1
    assert all(o.uf == "SP" and o.rede == "etec" for o in res_etec.ofertas)
    assert any(o.demanda_etec_referencia for o in res_etec.ofertas)
    assert any(
        "CONSELHO" in o.conselho_classe.upper() or "COREN" in o.conselho_classe.upper()
        for o in res_etec.ofertas
    )

    res_ifb = consultar_catalogo_tecnico(
        CatalogoTecnicoInput(uf="DF", rede="federal", municipio_busca="brasilia", limite=10)
    )
    assert res_ifb.total_ofertas_filtradas >= 1
    assert all(o.rede == "federal" and o.uf == "DF" for o in res_ifb.ofertas)
    assert all(o.carga_horaria_minima_cnct >= 800 for o in res_ifb.ofertas)


def test_tecnico_and_escolas_inputs_reject_pii() -> None:
    with pytest.raises(ValidationError):
        CatalogoTecnicoInput(curso_busca="Enfermagem 123.456.789-01")
    with pytest.raises(ValidationError):
        EscolasBuscaInput(uf="DF", termo_busca="Contato (61) 99999-8888")


def test_compile_tecnico_synthetic_rows() -> None:
    assert classify_rede_tipo(1, "BA", "IFBA Campus Salvador") == 0
    assert classify_rede_tipo(2, "SP", "ETEC Albert Einstein") == 1
    assert classify_rede_tipo(2, "RJ", "FAETEC Republica") == 2
    assert classify_rede_tipo(3, "MG", "Escola Técnica Municipal") == 3

    rows = [
        {
            "SG_UF": "SP",
            "NO_MUNICIPIO": "São Paulo",
            "TP_DEPENDENCIA": "2",
            "CO_ENTIDADE": "3500001",
            "NO_ENTIDADE": "ETEC São Paulo",
            "NO_AREA_CURSO_PROF": "Ambiente e Saúde",
            "ID_TIPO_CURSO": "99",
            "NO_CURSO_EDUC_PROF": "Técnico em Enfermagem",
            "IN_MEDIOTEC_INTEGRADO": "1",
            "IN_MEDIOTEC_CONCOMITANTE": "0",
            "IN_SUBSEQUENTE": "1",
            "IN_PROEJA_MED": "0",
            "IN_MAGISTERIO": "0",
            "QT_MAT_CURSO_TEC": "320",
        },
        {
            "SG_UF": "DF",
            "NO_MUNICIPIO": "Brasília",
            "TP_DEPENDENCIA": "4",  # Privada deve ser ignorada
            "CO_ENTIDADE": "5399999",
            "NO_ENTIDADE": "Colégio Privado X",
            "NO_AREA_CURSO_PROF": "Gestão",
            "ID_TIPO_CURSO": "10",
            "NO_CURSO_EDUC_PROF": "Administração",
            "IN_SUBSEQUENTE": "1",
            "QT_MAT_CURSO_TEC": "50",
        },
    ]
    catalog = compile_tecnico_from_rows(rows, ano_censo=2024)
    assert len(catalog["ofertas"]) == 1
    assert catalog["tables"]["ufs"] == ["SP"]


def test_compile_escolas_synthetic_ideb_and_sha256_validation(tmp_path: Path) -> None:
    assert parse_optional_ideb("6,4") == 6.4
    assert parse_optional_ideb("-") is None
    assert parse_optional_ideb("ND") is None

    ideb = merge_ideb_maps(
        {53001: (6.2, 5.9)},
        {53001: (5.8, None)},
        {53002: (4.9, 4.4)},
    )
    assert ideb[53001] == [6.2, 5.9, 5.8, None, None, None]

    censo_rows = [
        {
            "TP_SITUACAO_FUNCIONAMENTO": "1",
            "SG_UF": "DF",
            "NO_MUNICIPIO": "Brasília",
            "NO_BAIRRO": "Asa Norte",
            "CO_ENTIDADE": "53001",
            "NO_ENTIDADE": "CED 02 Cruzeiro",
            "TP_DEPENDENCIA": "2",
            "TP_LOCALIZACAO": "1",
            "QT_MAT_BAS": "980",
            "IN_FUND_AF": "1",
            "IN_MED": "1",
            "IN_NOTURNO": "1",
            "QT_MAT_MED_INT": "200",
            "IN_SALA_ATENDIMENTO_ESPECIAL": "1",
            "IN_ACESSIBILIDADE_RAMPAS": "1",
            "IN_ACESSIBILIDADE_INEXISTENTE": "0",
            "IN_BIBLIOTECA": "1",
            "IN_INTERNET_ALUNOS": "1",
            "IN_QUADRA_ESPORTES": "1",
            "IN_PROF_PSICOLOGO": "1",
        },
        {
            "TP_SITUACAO_FUNCIONAMENTO": "2",  # Paralisada -> ignorada
            "SG_UF": "DF",
            "NO_MUNICIPIO": "Brasília",
            "CO_ENTIDADE": "53009",
            "NO_ENTIDADE": "Escola Fechada",
        },
        {
            "TP_SITUACAO_FUNCIONAMENTO": "1",
            "SG_UF": "AC",
            "NO_MUNICIPIO": "Rio Branco",
            "NO_BAIRRO": "",
            "CO_ENTIDADE": "12001",
            "NO_ENTIDADE": "Escola Rural Esperança",
            "TP_DEPENDENCIA": "3",
            "TP_LOCALIZACAO": "2",
            "QT_MAT_BAS": "150",
            "IN_FUND_AI": "1",
            "IN_EJA": "1",
        },
    ]
    shards, man_stub = compile_escolas_shards_from_rows(censo_rows, ideb_by_school=ideb)
    manifest = write_escolas_shards_and_manifest(shards, man_stub, output_dir=tmp_path)
    assert manifest["total_escolas"] == 2
    assert manifest["total_ufs"] == 2

    _df_shard, entry, origem = load_escolas_uf("DF", catalog_path=tmp_path / "escolas-DF.json.gz")
    assert origem.startswith("arquivo:")
    assert entry.total_escolas == 1

    res = buscar_escolas_basica(
        EscolasBuscaInput(
            uf="DF",
            etapa="integral",
            apenas_aee=True,
            apenas_acessibilidade=True,
            apenas_apoio_psicossocial=True,
            apenas_com_ideb=True,
        ),
        catalog_path=tmp_path / "escolas-DF.json.gz",
    )
    assert res.total_escolas_filtradas == 1
    assert res.escolas[0].ideb_af_2025 == 5.8
    assert res.escolas[0].ideb_melhor_2025 == 6.2

    # Corrupção proposital no gzip deve ser rejeitada por SHA-256 antes da descompressão
    tampered = tmp_path / "escolas-DF.json.gz"
    tampered.write_bytes(gzip.compress(json.dumps({"uf": "DF", "escolas": []}).encode("utf-8")))
    with pytest.raises(ValueError, match="SHA-256"):
        load_escolas_uf("DF", catalog_path=tampered)


def test_real_escolas_manifest_has_27_ufs_under_1mb() -> None:
    manifest = load_escolas_manifest()
    assert manifest.total_ufs == 27
    assert manifest.total_escolas >= 170_000
    assert all(entry.size_bytes < 1_048_576 for entry in manifest.ufs.values())
    summary = validate_escolas_files(CATALOGS_DIR / ESCOLAS_MANIFEST_FILENAME)
    assert summary["total_ufs"] == 27
    assert summary["max_shard_bytes"] < 1_048_576


def test_escolas_df_sample_fixture_filters_and_sorting(monkeypatch: pytest.MonkeyPatch) -> None:
    assert DF_SAMPLE_PATH.exists(), "Fixture escolas_DF_sample.json.gz ausente."
    assert DF_MANIFEST_PATH.exists(), "Fixture escolas_manifest_sample.json ausente."
    monkeypatch.setenv("ESTUDANTE_BR_ESCOLAS_MANIFEST_PATH", str(DF_MANIFEST_PATH))

    all_df = buscar_escolas_basica(
        EscolasBuscaInput(uf="DF", limite=50),
        catalog_path=DF_SAMPLE_PATH,
    )
    assert all_df.total_escolas_uf >= 20
    assert len(all_df.escolas) >= 20

    em_sorted = buscar_escolas_basica(
        EscolasBuscaInput(uf="DF", apenas_com_ideb=True, ordenar_por="ideb_em", limite=5),
        catalog_path=DF_SAMPLE_PATH,
    )
    vals = [e.ideb_em_2025 or -1.0 for e in em_sorted.escolas]
    assert vals == sorted(vals, reverse=True)

    aee_res = buscar_escolas_basica(
        EscolasBuscaInput(uf="DF", apenas_aee=True, limite=10),
        catalog_path=DF_SAMPLE_PATH,
    )
    assert aee_res.total_escolas_filtradas >= 1
    assert all(any("AEE" in r for r in e.recursos) for e in aee_res.escolas)

    name_sorted = buscar_escolas_basica(
        EscolasBuscaInput(uf="DF", ordenar_por="nome", limite=20),
        catalog_path=DF_SAMPLE_PATH,
    )
    assert len(name_sorted.escolas) >= 1


def test_update_tecnico_and_escolas_snapshot_sha256_verification(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    fake_tec_bytes = gzip.compress(
        json.dumps(
            {
                "schema_version": "1.0",
                "ano_censo": 2024,
                "tables": {"ufs": ["SP"] * 27},
                "ofertas": [[1, 0, 0, 0, 0, 0, 1, 0, 1, 10, 800]],
            }
        ).encode("utf-8"),
        mtime=0,
    )
    fake_tec_sha = hashlib.sha256(fake_tec_bytes).hexdigest()
    fake_tec_man = json.dumps(
        {
            "schema_version": "1.0",
            "generated_at": "2026-12-14T00:00:00Z",
            "filename": TECNICO_CATALOG_FILENAME,
            "sha256": fake_tec_sha,
            "size_bytes": len(fake_tec_bytes),
            "total_ofertas": 1,
            "total_escolas": 1,
            "total_cursos_cnct": 1,
            "total_ufs": 27,
            "ano_censo": 2024,
            "fonte": "Teste",
        }
    ).encode("utf-8")

    def _mock_http_get_tec(url: str, timeout: int = 30) -> bytes:
        if url.endswith(TECNICO_MANIFEST_FILENAME):
            return fake_tec_man
        return fake_tec_bytes

    monkeypatch.setattr(snap_mod, "_http_get_bytes", _mock_http_get_tec)
    monkeypatch.setattr(
        snap_mod,
        "_discover_release_assets",
        lambda **kwargs: (
            "data-tecnico-test",
            {
                TECNICO_MANIFEST_FILENAME: f"https://example.invalid/{TECNICO_MANIFEST_FILENAME}",
                TECNICO_CATALOG_FILENAME: f"https://example.invalid/{TECNICO_CATALOG_FILENAME}",
            },
        ),
    )

    tec_res = update_tecnico_snapshot(cache_dir=tmp_path)
    assert tec_res.atualizado is True
    assert tec_res.sha256_novo == fake_tec_sha

    # Escola UF shard opt-in download & tampering check
    df_bytes = DF_SAMPLE_PATH.read_bytes()
    df_sha = hashlib.sha256(df_bytes).hexdigest()
    fake_esc_man = json.dumps(
        {
            "schema_version": "1.0",
            "generated_at": "2026-12-14T00:00:00Z",
            "release_tag": "data-escolas-2025",
            "ano_censo": 2024,
            "ano_ideb": 2025,
            "total_escolas": 40,
            "total_ufs": 27,
            "fonte": "Teste",
            "ufs": {
                **{
                    entry.uf: entry.model_dump(mode="json")
                    for entry in load_escolas_manifest().ufs.values()
                },
                "DF": {
                    "uf": "DF",
                    "filename": "escolas-DF.json.gz",
                    "sha256": df_sha,
                    "size_bytes": len(df_bytes),
                    "total_escolas": 40,
                    "escolas_com_ideb": 10,
                },
            },
        }
    ).encode("utf-8")

    monkeypatch.setattr(
        snap_mod,
        "_discover_release_assets",
        lambda **kwargs: (
            "data-escolas-2025",
            {
                ESCOLAS_MANIFEST_FILENAME: f"https://example.invalid/{ESCOLAS_MANIFEST_FILENAME}",
                "escolas-DF.json.gz": "https://example.invalid/escolas-DF.json.gz",
            },
        ),
    )
    monkeypatch.setattr(
        snap_mod,
        "_http_get_bytes",
        lambda url, timeout=30: (
            fake_esc_man if url.endswith(ESCOLAS_MANIFEST_FILENAME) else df_bytes
        ),
    )
    esc_res = update_escolas_uf_snapshot("DF", cache_dir=tmp_path)
    assert esc_res.atualizado is True
    assert (tmp_path / "escolas" / "escolas-DF.json.gz").exists()

    # SHA-256 corrompido deve abortar sem sobrescrever cache válido
    monkeypatch.setattr(
        snap_mod,
        "_http_get_bytes",
        lambda url, timeout=30: (
            fake_esc_man if url.endswith(ESCOLAS_MANIFEST_FILENAME) else b"corrupted"
        ),
    )
    (tmp_path / "escolas" / "escolas-DF.json.gz").unlink()
    with pytest.raises(ValueError, match="SHA-256"):
        update_escolas_uf_snapshot("DF", cache_dir=tmp_path)
