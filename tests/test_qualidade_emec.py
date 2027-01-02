"""Testes offline de indicadores INEP/e-MEC (ENADE, Enamed, CPC, IGC) e leitura XLSX."""

from __future__ import annotations

import copy
import gzip
import io
import json
import zipfile
from decimal import Decimal
from pathlib import Path
from typing import Any

from etl.enrich_sisu_emec import QualityRecord, merge_triennial_quality
from etl.fetch_sisu_api import normalize_ds_documentacao
from etl.xlsx_reader import iter_xlsx_dicts_any_sheet, normalize_col_name

from estudante_br.sisu import (
    NotasEnemEdicao,
    SisuSimulacaoInput,
    simular_sisu_com_catalogo,
    simular_sisu_multi_enem,
)

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "sisu_sample.json.gz"


def _make_minimal_xlsx(sheets: list[list[list[str | int | None]]]) -> bytes:
    """Gera XLSX mínimo em memória com sharedStrings e múltiplas abas."""
    strings: list[str] = []
    str_idx: dict[str, int] = {}

    def _intern(val: str) -> int:
        if val not in str_idx:
            str_idx[val] = len(strings)
            strings.append(val)
        return str_idx[val]

    def _col_letter(idx: int) -> str:
        res = ""
        n = idx + 1
        while n > 0:
            n, rem = divmod(n - 1, 26)
            res = chr(65 + rem) + res
        return res

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for s_num, rows in enumerate(sheets, start=1):
            row_xml: list[str] = []
            for r_i, row in enumerate(rows, start=1):
                cells: list[str] = []
                for c_i, cell in enumerate(row):
                    if cell is None:
                        continue
                    ref = f"{_col_letter(c_i)}{r_i}"
                    if isinstance(cell, int):
                        cells.append(f'<c r="{ref}"><v>{cell}</v></c>')
                    else:
                        si = _intern(str(cell))
                        cells.append(f'<c r="{ref}" t="s"><v>{si}</v></c>')
                row_xml.append(f'<row r="{r_i}">{"".join(cells)}</row>')
            sheet_xml = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f"<sheetData>{''.join(row_xml)}</sheetData>"
                "</worksheet>"
            )
            zf.writestr(f"xl/worksheets/sheet{s_num}.xml", sheet_xml)

        sst_items = "".join(f"<si><t>{s}</t></si>" for s in strings)
        sst_xml = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            f"{sst_items}</sst>"
        )
        zf.writestr("xl/sharedStrings.xml", sst_xml)
    return buf.getvalue()


def test_xlsx_reader_normalizes_footnotes_and_finds_second_sheet() -> None:
    xlsx_bytes = _make_minimal_xlsx(
        [
            [["Dicionário de Variáveis"], ["Explicação preliminar"]],
            [
                ["Planilha Oficial INEP"],
                ["Código da IES*", "IGC (Faixa)¹", None, "IGC (Contínuo)²"],
                [1001, "4", None, "3,45"],
                [1002, "SC", None, "-"],
            ],
        ]
    )
    assert normalize_col_name("Código da IES*¹") == "CODIGO DA IES"
    rows = list(iter_xlsx_dicts_any_sheet(xlsx_bytes, required_col_token="CODIGO DA IES"))
    assert len(rows) == 2
    assert rows[0]["CODIGO DA IES"] == "1001"
    assert rows[0]["IGC (FAIXA)"] == "4"
    assert rows[0]["IGC (CONTINUO)"] == "3,45"
    assert rows[1]["IGC (FAIXA)"] == "SC"


def test_triennial_merge_never_overwrites_numeric_grade_with_sc() -> None:
    records = [
        QualityRecord(kind="igc", year=2021, co_ies=581, co_curso=None, faixa=4, continuo=3.62),
        QualityRecord(kind="igc", year=2023, co_ies=581, co_curso=None, faixa="SC", continuo=None),
        QualityRecord(kind="igc", year=2022, co_ies=999, co_curso=None, faixa="SC", continuo=None),
        QualityRecord(kind="igc", year=2023, co_ies=999, co_curso=None, faixa=5, continuo=4.15),
        QualityRecord(
            kind="enamed",
            year=2025,
            co_ies=581,
            co_curso=12345,
            faixa=5,
            continuo=4.5,
        ),
        QualityRecord(
            kind="enade",
            year=2022,
            co_ies=581,
            co_curso=12345,
            faixa=3,
            continuo=2.8,
        ),
    ]
    merged_ies, merged_cursos = merge_triennial_quality(
        records,
        catalog_ies_ids={581, 999},
        catalog_course_ids={12345},
    )
    assert merged_ies["581"][0] == 4
    assert merged_ies["581"][2] == 2021
    assert merged_ies["999"][0] == 5
    assert merged_cursos["12345"][0] == 5
    assert merged_cursos["12345"][5] == 1


def test_normalize_ds_documentacao_strips_html_and_extracts_url() -> None:
    raw = (
        "<p><strong>Documentos obrigatórios:</strong><br>RG, CPF e Histórico Escolar."
        '<br>Edital em <a href="https://sigaa.uf.br/sisu">Portal</a></p>'
    )
    items, url = normalize_ds_documentacao(raw)
    assert len(items) >= 1
    assert any("Documentos obrigatórios" in it for it in items)
    assert url == "https://sigaa.uf.br/sisu"


def test_emec_status_classification_and_sc_preservation() -> None:
    catalog = json.loads(gzip.decompress(FIXTURE_PATH.read_bytes()).decode("utf-8"))
    modified: dict[str, Any] = copy.deepcopy(catalog)
    ies_ids = sorted({int(row[0]) for row in modified["ofertas"]})
    course_ids = sorted({int(row[1]) for row in modified["ofertas"]})

    modified["ies_docs"] = {
        str(cid): {
            "resumo": ["Apresentar certificado de conclusão e autodeclaração."],
            "url": "https://sigaa.universidade.edu.br/sisu",
        }
        for cid in ies_ids
    }

    records: list[QualityRecord] = []
    for idx, co_curso in enumerate(course_ids):
        if idx == 0:
            records.append(
                QualityRecord(
                    kind="cpc",
                    year=2023,
                    co_ies=ies_ids[0],
                    co_curso=co_curso,
                    faixa=4,
                    continuo=3.5,
                )
            )
            records.append(
                QualityRecord(
                    kind="enade",
                    year=2023,
                    co_ies=ies_ids[0],
                    co_curso=co_curso,
                    faixa=5,
                    continuo=4.2,
                )
            )
        elif idx == 1:
            records.append(
                QualityRecord(
                    kind="cpc",
                    year=2023,
                    co_ies=ies_ids[min(1, len(ies_ids) - 1)],
                    co_curso=co_curso,
                    faixa=2,
                    continuo=1.6,
                )
            )
            records.append(
                QualityRecord(
                    kind="enade",
                    year=2023,
                    co_ies=ies_ids[min(1, len(ies_ids) - 1)],
                    co_curso=co_curso,
                    faixa=2,
                    continuo=1.7,
                )
            )
        else:
            records.append(
                QualityRecord(
                    kind="enade",
                    year=2025,
                    co_ies=ies_ids[-1],
                    co_curso=co_curso,
                    faixa="SC",
                    continuo=None,
                )
            )

    for idx, co_ies in enumerate(ies_ids):
        records.append(
            QualityRecord(
                kind="igc",
                year=2023,
                co_ies=co_ies,
                co_curso=None,
                faixa=5 if idx == 0 else (2 if idx == 1 else "SC"),
                continuo=4.1 if idx == 0 else (1.7 if idx == 1 else None),
            )
        )

    qual_ies, qual_cursos = merge_triennial_quality(
        records,
        catalog_ies_ids=set(ies_ids),
        catalog_course_ids=set(course_ids),
    )
    modified["qualidade_ies"] = qual_ies
    modified["qualidade_cursos"] = qual_cursos

    ed = [
        NotasEnemEdicao(
            ano=2026,
            linguagens=Decimal("700"),
            humanas=Decimal("700"),
            natureza=Decimal("700"),
            matematica=Decimal("700"),
            redacao=Decimal("800"),
        )
    ]
    res_all = simular_sisu_com_catalogo(
        SisuSimulacaoInput(edicoes_enem=ed, limite=50, ocultar_alerta_regularidade=False),
        modified,
        "fixture",
        "0" * 64,
    )
    statuses = {o.qualidade_emec.status_qualidade for o in res_all.ofertas if o.qualidade_emec}
    assert "excelencia" in statuses
    assert "alerta_regularidade" in statuses
    assert "sem_conceito" in statuses or "nao_avaliado_ciclo" in statuses

    res_filtered = simular_sisu_com_catalogo(
        SisuSimulacaoInput(edicoes_enem=ed, limite=50, ocultar_alerta_regularidade=True),
        modified,
        "fixture",
        "0" * 64,
    )
    assert all(
        not (o.qualidade_emec and o.qualidade_emec.status_qualidade == "alerta_regularidade")
        for o in res_filtered.ofertas
    )
    assert any(
        o.qualidade_emec
        and o.qualidade_emec.status_qualidade in ("sem_conceito", "nao_avaliado_ciclo")
        for o in res_filtered.ofertas
    )
    assert any(o.documentacao_ies for o in res_filtered.ofertas)
    assert any("10.861/2004" in c.norma for c in res_filtered.citacoes_legais)


def test_real_bundled_sisu_catalog_has_emec_and_docs() -> None:
    res = simular_sisu_multi_enem(
        SisuSimulacaoInput(
            edicoes_enem=[
                NotasEnemEdicao(
                    ano=2026,
                    linguagens=Decimal("680"),
                    humanas=Decimal("690"),
                    natureza=Decimal("670"),
                    matematica=Decimal("740"),
                    redacao=Decimal("900"),
                )
            ],
            curso_busca="Medicina",
            limite=15,
        )
    )
    assert len(res.ofertas) > 0
    assert any(o.qualidade_emec is not None for o in res.ofertas)


def test_enrich_sisu_emec_reexports_shared_module() -> None:
    import etl.emec_quality as eq
    import etl.enrich_sisu_emec as es

    assert es.INEP_QUALIDADE_SOURCES is eq.INEP_QUALIDADE_SOURCES
    assert es.QualityRecord is eq.QualityRecord
    assert es.merge_triennial_quality is eq.merge_triennial_quality
    assert es.parse_inep_conceito_faixa is eq.parse_inep_conceito_faixa
    assert es.parse_inep_continuo is eq.parse_inep_continuo
    assert es.parse_inep_xlsx_records is eq.parse_inep_xlsx_records
    assert es.download_with_retries is eq.download_with_retries
    assert es.build_qualidade_meta is eq.build_qualidade_meta


def test_enamed_2026_synthetic_parse_merge_and_meta() -> None:
    """Fixture sintética curada para testes offline (não representa conceitos oficiais)."""
    from etl.emec_quality import ENAMED_2026_META, build_qualidade_meta, parse_inep_xlsx_records

    assert ENAMED_2026_META["norma"] == "Portaria INEP nº 624/2026"
    assert ENAMED_2026_META["year"] == 2026

    xlsx_bytes = _make_minimal_xlsx(
        [
            [
                [
                    "Código da IES",
                    "Código do Curso",
                    "Conceito Enamed (Faixa)",
                    "Conceito Enamed (Contínuo)",
                    "Medida de Supervisão",
                ],
                [999001, 999201, "4", "3,45", "Regular"],
                [999002, 999202, "SC", "-", "Em supervisão"],
            ]
        ]
    )
    recs_2026 = parse_inep_xlsx_records(xlsx_bytes, kind="enamed", year=2026)
    assert len(recs_2026) == 2
    assert recs_2026[0].faixa == 4
    assert recs_2026[0].continuo == 3.45
    assert recs_2026[0].supervisao == "Regular"
    assert recs_2026[1].faixa == "SC"
    assert recs_2026[1].supervisao == "Em supervisão"

    # Regra trienal: SC de 2026 nunca sobrescreve nota numérica anterior (2023)
    prior = [
        QualityRecord(kind="enade", year=2023, co_ies=999002, co_curso=999202, faixa=3),
        QualityRecord(kind="igc", year=2023, co_ies=999001, co_curso=None, faixa=4, continuo=3.2),
        QualityRecord(kind="igc", year=2023, co_ies=999002, co_curso=None, faixa="SC"),
    ]
    q_ies, q_cursos = merge_triennial_quality([*prior, *recs_2026])
    assert q_cursos["999201"] == [4, 2026, None, None, None, 1]
    assert q_cursos["999202"] == [3, 2023, None, None, None, 0]
    assert q_ies["999001"][0] == 4
    assert q_ies["999002"][0] == "SC"

    meta_sisu = build_qualidade_meta(include_enamed=False)
    assert "ciclo_enamed" not in meta_sisu
    meta_prouni = build_qualidade_meta(include_enamed=True)
    assert meta_prouni["ciclo_enamed"] == [2025, 2026]
    assert meta_prouni["enamed_norma"] == "Portaria INEP nº 624/2026"


def test_compute_emec_coverage_accounts_for_sc() -> None:
    from etl.emec_quality import compute_emec_coverage

    cov = compute_emec_coverage(
        {1, 2, 3, 4},
        {
            "1": [4, 3.5, 2023],
            "2": ["SC", None, 2023],
            "3": [2, 1.8, 2023],
        },
    )
    assert cov["total_ies"] == 4
    assert cov["ies_cobertas"] == 3
    assert cov["ies_com_conceito_numerico"] == 2
    assert cov["ies_sc"] == 1
    assert cov["cobertura_pct"] == 75.0
    assert cov["cobertura_numerica_pct"] == 50.0

    empty = compute_emec_coverage(set(), {})
    assert empty["cobertura_pct"] is None
    assert empty["cobertura_numerica_pct"] is None


def test_conciliar_chaves_emec_deterministic_and_auditable() -> None:
    from etl.emec_quality import (
        EmecCadastroEntry,
        EmecLookupQuery,
        conciliar_chaves_emec,
    )

    cadastro = [
        EmecCadastroEntry(
            co_ies=10,
            co_curso=101,
            no_ies="Universidade Exemplo",
            no_curso="Direito",
            municipio="São Paulo",
            uf="SP",
        ),
        EmecCadastroEntry(
            co_ies=20,
            co_curso=201,
            no_ies="Centro Universitário Alfa",
            no_curso="Administração",
            municipio="Brasília",
            uf="DF",
        ),
        EmecCadastroEntry(
            co_ies=30,
            co_curso=301,
            no_ies="Faculdade Beta",
            no_curso="Pedagogia",
            municipio="Recife",
            uf="PE",
        ),
        # Duas entradas ambíguas para mesmo (IES, curso, município, UF)
        EmecCadastroEntry(
            co_ies=40,
            co_curso=401,
            no_ies="Faculdade Gama",
            no_curso="Enfermagem",
            municipio="Curitiba",
            uf="PR",
        ),
        EmecCadastroEntry(
            co_ies=40,
            co_curso=402,
            no_ies="Faculdade Gama",
            no_curso="Enfermagem",
            municipio="Curitiba",
            uf="PR",
        ),
    ]
    queries = [
        EmecLookupQuery(no_ies="X", no_curso="Y", municipio="Z", uf="SP", co_ies=10, co_curso=101),
        EmecLookupQuery(
            no_ies="Outro nome",
            no_curso="ADMINISTRACAO",
            municipio="brasilia",
            uf="df",
            co_ies=20,
        ),
        EmecLookupQuery(
            no_ies="faculdade beta",
            no_curso="pedagogia",
            municipio="recife",
            uf="PE",
        ),
        EmecLookupQuery(
            no_ies="Faculdade Gama",
            no_curso="Enfermagem",
            municipio="Curitiba",
            uf="PR",
        ),
        EmecLookupQuery(
            no_ies="Inexistente",
            no_curso="Astronomia",
            municipio="Manaus",
            uf="AM",
        ),
    ]
    rep = conciliar_chaves_emec(queries, cadastro)
    assert rep.total == 5
    assert rep.matched_by_code == 1
    assert rep.matched_by_name == 2
    assert rep.unmatched == 2
    assert len(rep.ambiguous_queries) == 1
    assert rep.coverage_pct == 60.0
    assert [m.method for m in rep.matches] == ["code", "co_ies_name", "name"]


def test_emec_quality_has_no_top_level_heavy_imports() -> None:
    import ast

    root = Path(__file__).resolve().parent.parent
    for rel in ("etl/emec_quality.py", "etl/enrich_sisu_emec.py"):
        tree = ast.parse((root / rel).read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in {"duckdb", "openpyxl"}
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in {"duckdb", "openpyxl"}


def test_download_with_retries_security_and_atomic_write(tmp_path: Path) -> None:
    import io
    import ssl
    import urllib.request
    import warnings
    from unittest.mock import patch

    import pytest
    from etl.emec_quality import download_with_retries

    dest = tmp_path / "inep.xlsx"
    # 1. Rejeita esquemas inseguros ou URL sem host
    for bad_url in ("http://download.inep.gov.br/a.xlsx", "file:///etc/passwd", "https://"):
        with pytest.raises(ValueError, match="https"):
            download_with_retries(bad_url, dest)

    class _FakeResp:
        def __init__(self, data: bytes, content_length: str | None = None) -> None:
            self._buf = io.BytesIO(data)
            self.headers: dict[str, str] = (
                {"Content-Length": content_length} if content_length is not None else {}
            )

        def read(self, n: int = -1) -> bytes:
            return self._buf.read(n)

        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: object) -> None:
            pass

    seen_verify_modes: list[ssl.VerifyMode] = []

    def _fake_urlopen(
        req: urllib.request.Request,
        timeout: int = 60,
        context: ssl.SSLContext | None = None,
    ) -> _FakeResp:
        assert context is not None
        seen_verify_modes.append(context.verify_mode)
        return _FakeResp(b"0123456789")

    # 2. TLS estrito por padrão + escrita atômica sem sobras .tmp
    with patch("urllib.request.urlopen", side_effect=_fake_urlopen):
        out = download_with_retries(
            "https://download.inep.gov.br/sample.xlsx", dest, retries=2, max_bytes=100
        )
    assert out == dest
    assert dest.read_bytes() == b"0123456789"
    assert seen_verify_modes == [ssl.CERT_REQUIRED]
    assert list(tmp_path.glob("*.tmp")) == []

    # 3. Estouro de max_bytes (streaming) e Content-Length limpam arquivo temporário
    dest_big = tmp_path / "big.xlsx"
    with (
        patch("urllib.request.urlopen", side_effect=_fake_urlopen),
        pytest.raises(ValueError, match="max_bytes"),
    ):
        download_with_retries("https://download.inep.gov.br/big.xlsx", dest_big, max_bytes=5)
    assert not dest_big.exists()
    assert list(tmp_path.glob("*.tmp")) == []

    def _fake_cl_big(
        req: urllib.request.Request,
        timeout: int = 60,
        context: ssl.SSLContext | None = None,
    ) -> _FakeResp:
        return _FakeResp(b"ok", content_length="999")

    dest_cl = tmp_path / "cl.xlsx"
    with (
        patch("urllib.request.urlopen", side_effect=_fake_cl_big),
        pytest.raises(ValueError, match="max_bytes"),
    ):
        download_with_retries("https://download.inep.gov.br/cl.xlsx", dest_cl, max_bytes=100)
    assert not dest_cl.exists()

    # 4. allow_insecure_tls=True emite UserWarning explícito
    dest_warn = tmp_path / "warn.xlsx"
    with (
        patch("urllib.request.urlopen", side_effect=_fake_urlopen),
        warnings.catch_warnings(record=True) as caught,
    ):
        warnings.simplefilter("always")
        download_with_retries(
            "https://download.inep.gov.br/warn.xlsx",
            dest_warn,
            retries=1,
            allow_insecure_tls=True,
        )
    assert any(issubclass(w.category, UserWarning) for w in caught)

    # 5. Sem opt-in, falha TLS nunca desativa verificação (sem CERT_NONE)
    ssl_modes: list[ssl.VerifyMode] = []

    def _fake_ssl_fail(
        req: urllib.request.Request,
        timeout: int = 60,
        context: ssl.SSLContext | None = None,
    ) -> _FakeResp:
        assert context is not None
        ssl_modes.append(context.verify_mode)
        raise ssl.SSLError("cert invalid")

    dest_ssl = tmp_path / "ssl_fail.xlsx"
    with (
        patch("urllib.request.urlopen", side_effect=_fake_ssl_fail),
        patch("time.sleep"),
        pytest.raises(RuntimeError, match="Falha ao baixar"),
    ):
        download_with_retries("https://download.inep.gov.br/ssl.xlsx", dest_ssl, retries=4)
    assert ssl_modes == [ssl.CERT_REQUIRED] * 4
    assert not dest_ssl.exists()


def test_emec_coverage_ignores_none_and_reconcile_zero_co_ies() -> None:
    from etl.emec_quality import (
        EmecCadastroEntry,
        EmecLookupQuery,
        compute_emec_coverage,
        conciliar_chaves_emec,
    )

    cov = compute_emec_coverage({1, 2}, {"1": [None, None, 2023], "2": [4, 3.5, 2023]})
    assert cov["ies_cobertas"] == 1
    assert cov["cobertura_pct"] == 50.0

    rep = conciliar_chaves_emec(
        [EmecLookupQuery(no_ies="X", no_curso="Y", municipio="Z", uf="DF", co_ies=0, co_curso=101)],
        [
            EmecCadastroEntry(
                co_ies=10,
                co_curso=101,
                no_ies="IES",
                no_curso="Direito",
                municipio="Brasília",
                uf="DF",
            )
        ],
    )
    assert rep.matched_by_code == 1
