"""Leitor XLSX streaming em biblioteca padrão Python (sem dependência de openpyxl no CI)."""

from __future__ import annotations

import io
import unicodedata
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO
from xml.etree import ElementTree as ET


def normalize_col_name(col: str | None) -> str:
    """Remove notas de rodapé INEP (*, ¹, ², ³), acentos e espaços múltiplos."""
    if not col:
        return ""
    cleaned = col.replace("*", "").replace("¹", "").replace("²", "").replace("³", "")
    cleaned = " ".join(cleaned.strip().upper().split())
    nfkd = unicodedata.normalize("NFKD", cleaned)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _col_letters_to_idx(ref: str) -> int:
    col_letters = "".join(ch for ch in ref if ch.isalpha())
    idx = 0
    for ch in col_letters:
        idx = idx * 26 + (ord(ch.upper()) - ord("A") + 1)
    return max(0, idx - 1)


def _read_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    sst: list[str] = []
    with zf.open("xl/sharedStrings.xml") as fh:
        for _event, elem in ET.iterparse(fh, events=("end",)):
            if elem.tag.endswith("}si"):
                parts = [
                    node.text or ""
                    for node in elem.iter()
                    if node.tag.endswith("}t") and node.text is not None
                ]
                sst.append("".join(parts))
                elem.clear()
    return sst


def _resolve_sheet_member(zf: zipfile.ZipFile, sheet_idx: int) -> str:
    # Ordena numericamente sheet1.xml, sheet2.xml, ...
    sheets = [
        name
        for name in zf.namelist()
        if name.startswith("xl/worksheets/sheet") and name.endswith(".xml")
    ]

    def _sheet_num(name: str) -> tuple[int, str]:
        stem = name.rsplit("/", 1)[-1].removeprefix("sheet").removesuffix(".xml")
        return (int(stem) if stem.isdigit() else 999, name)

    sheets.sort(key=_sheet_num)
    if sheet_idx >= len(sheets):
        raise IndexError(f"Aba {sheet_idx} inexistente no XLSX (total={len(sheets)}).")
    return sheets[sheet_idx]


def iter_xlsx_rows(
    source: Path | bytes | BinaryIO,
    *,
    sheet_idx: int = 0,
) -> Iterator[list[str | None]]:
    """Itera linhas de uma aba XLSX com suporte a células esparsas e sharedStrings."""
    zf_input: Path | io.BytesIO | BinaryIO = (
        io.BytesIO(source) if isinstance(source, bytes) else source
    )
    with zipfile.ZipFile(zf_input) as zf:
        sst = _read_shared_strings(zf)
        sheet_member = _resolve_sheet_member(zf, sheet_idx)
        with zf.open(sheet_member) as fh:
            for _event, elem in ET.iterparse(fh, events=("end",)):
                if elem.tag.endswith("}row"):
                    row: list[str | None] = []
                    for cell in elem:
                        ref = cell.attrib.get("r", "")
                        if ref:
                            col_idx = _col_letters_to_idx(ref)
                            while len(row) < col_idx:
                                row.append(None)
                        cell_type = cell.attrib.get("t", "")
                        val_node = next(
                            (ch for ch in cell if ch.tag.endswith("}v")),
                            None,
                        )
                        raw_val = val_node.text if val_node is not None else None
                        if cell_type == "s" and raw_val is not None:
                            idx = int(raw_val)
                            val: str | None = sst[idx] if 0 <= idx < len(sst) else None
                        elif cell_type == "inlineStr":
                            val = "".join(
                                node.text or ""
                                for node in cell.iter()
                                if node.tag.endswith("}t") and node.text is not None
                            )
                        else:
                            val = raw_val
                        row.append(val)
                    if any(cell is not None and str(cell).strip() != "" for cell in row):
                        yield row
                    elem.clear()


def iter_xlsx_dicts(
    source: Path | bytes | BinaryIO,
    *,
    sheet_idx: int = 0,
    required_col_token: str | None = None,
    max_header_scan: int = 20,
) -> Iterator[dict[str, str | None]]:
    """Lê XLSX indexado por cabeçalho normalizado (localizando linha dinamicamente)."""
    rows = iter_xlsx_rows(source, sheet_idx=sheet_idx)
    headers: list[str] | None = None
    target_tok = normalize_col_name(required_col_token) if required_col_token else None

    for idx, row in enumerate(rows):
        norm_row = [normalize_col_name(c) for c in row]
        if target_tok is None:
            headers = norm_row
            break
        if target_tok in norm_row:
            headers = norm_row
            break
        if idx >= max_header_scan:
            break

    if not headers:
        return

    for row in rows:
        record: dict[str, str | None] = {}
        for col_i, col_name in enumerate(headers):
            if not col_name:
                continue
            record[col_name] = row[col_i] if col_i < len(row) else None
        yield record


def count_xlsx_sheets(source: Path | bytes | BinaryIO) -> int:
    """Conta o número de planilhas/abas em um arquivo XLSX."""
    zf_input: Path | io.BytesIO | BinaryIO = (
        io.BytesIO(source) if isinstance(source, bytes) else source
    )
    with zipfile.ZipFile(zf_input) as zf:
        return sum(
            1
            for name in zf.namelist()
            if name.startswith("xl/worksheets/sheet") and name.endswith(".xml")
        )


def iter_xlsx_dicts_any_sheet(
    source: Path | bytes | BinaryIO,
    *,
    required_col_token: str,
    max_header_scan: int = 20,
) -> Iterator[dict[str, str | None]]:
    """Procura em todas as abas do XLSX a tabela que contém required_col_token."""
    total_sheets = count_xlsx_sheets(source)
    target_tok = normalize_col_name(required_col_token)
    for sheet_idx in range(total_sheets):
        rows = iter_xlsx_rows(source, sheet_idx=sheet_idx)
        headers: list[str] | None = None
        for idx, row in enumerate(rows):
            norm_row = [normalize_col_name(c) for c in row]
            if target_tok in norm_row:
                headers = norm_row
                break
            if idx >= max_header_scan:
                break
        if headers:
            for row in rows:
                record: dict[str, str | None] = {}
                for col_i, col_name in enumerate(headers):
                    if not col_name:
                        continue
                    record[col_name] = row[col_i] if col_i < len(row) else None
                yield record
            return


__all__ = [
    "count_xlsx_sheets",
    "iter_xlsx_dicts",
    "iter_xlsx_dicts_any_sheet",
    "iter_xlsx_rows",
    "normalize_col_name",
]
