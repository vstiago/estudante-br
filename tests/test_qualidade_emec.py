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
