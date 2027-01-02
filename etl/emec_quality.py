"""Módulo compartilhado de ingestão e consolidação SINAES/INEP (IGC, CPC, ENADE/Enamed)."""

from __future__ import annotations

import ssl
import time
import urllib.error
import urllib.request
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from etl.schema import parse_int, parse_pt_float
from etl.xlsx_reader import iter_xlsx_dicts_any_sheet

InePIndicatorKind = Literal["igc", "cpc", "enade", "enamed"]
ConceitoFaixa = int | Literal["SC"] | None

INEP_QUALIDADE_SOURCES: tuple[tuple[InePIndicatorKind, int, str, str], ...] = (
    (
        "igc",
        2021,
        "IGC_2021.xlsx",
        "https://download.inep.gov.br/educacao_superior/indicadores/resultados/2021/IGC_2021.xlsx",
    ),
    (
        "cpc",
        2021,
        "CPC_2021.xlsx",
        "https://download.inep.gov.br/educacao_superior/indicadores/resultados/2021/CPC_2021.xlsx",
    ),
    (
        "enade",
        2021,
        "enade_2021.xlsx",
        "https://download.inep.gov.br/educacao_superior/indicadores/resultados/2021/conceito_enade_2021.xlsx",
    ),
    (
        "igc",
        2022,
        "IGC_2022.xlsx",
        "https://download.inep.gov.br/educacao_superior/indicadores/resultados/2022/igc_2022.xlsx",
    ),
    (
        "cpc",
        2022,
        "CPC_2022.xlsx",
        "https://download.inep.gov.br/educacao_superior/indicadores/resultados/2022/cpc_2022.xlsx",
    ),
    (
        "enade",
        2022,
        "enade_2022.xlsx",
        "https://download.inep.gov.br/educacao_superior/indicadores/resultados/2022/conceito_enade_2022.xlsx",
    ),
    (
        "igc",
        2023,
        "IGC_2023.xlsx",
        "https://download.inep.gov.br/educacao_superior/indicadores/resultados/2023/IGC_2023.xlsx",
    ),
    (
        "cpc",
        2023,
        "CPC_2023.xlsx",
        "https://download.inep.gov.br/educacao_superior/indicadores/resultados/2023/CPC_2023.xlsx",
    ),
    (
        "enade",
        2023,
        "enade_2023.xlsx",
        "https://download.inep.gov.br/educacao_superior/indicadores/resultados/2023/conceito_enade_2023.xlsx",
    ),
    (
        "enade",
        2025,
        "enade_lic_2025.xlsx",
        "https://download.inep.gov.br/educacao_superior/indicadores/resultados/2025/conceito_enade_licenciaturas.xlsx",
    ),
    (
        "enamed",
        2025,
        "enade_med_2025.xlsx",
        "https://download.inep.gov.br/educacao_superior/indicadores/resultados/2025/conceito_enade_medicina_2025.xlsx",
    ),
    (
        "enade",
        2025,
        "enade_bt_2025.xlsx",
        "https://download.inep.gov.br/educacao_superior/indicadores/resultados/2025/planilha_de_divulgacao_conceito_enade_bacharelados_e_tecnologos_2025.xlsx",
    ),
)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
}


@dataclass(frozen=True, slots=True)
class QualityRecord:
    """Registro normalizado de indicador de qualidade SINAES/INEP."""

    kind: InePIndicatorKind
    year: int
    co_ies: int
    co_curso: int | None
    faixa: ConceitoFaixa
    continuo: float | None = None


def parse_inep_conceito_faixa(raw: Any) -> ConceitoFaixa:
    """Converte célula de faixa INEP em 1..5, 'SC' ou None."""
    if raw is None:
        return None
    text = " ".join(str(raw).strip().upper().split())
    if not text or text in {"-", "--", "ND", "NA", "N/A", "NULL"}:
        return None
    if text == "SC" or "SEM CONCEITO" in text:
        return "SC"
    val = parse_pt_float(text)
    if 1.0 <= val <= 5.0 and abs(val - round(val)) < 1e-6:
        return round(val)
    return None


def parse_inep_continuo(raw: Any) -> float | None:
    """Converte nota contínua (0..5) ou retorna None se ausente/SC."""
    if raw is None:
        return None
    text = " ".join(str(raw).strip().upper().split())
    if not text or text in {"-", "--", "SC", "SEM CONCEITO", "ND", "NA"}:
        return None
    val = parse_pt_float(text)
    if 0.0 <= val <= 5.0 and any(ch.isdigit() for ch in text):
        return round(val, 3)
    return None


def _pick_col(row: dict[str, str | None], prefixes: tuple[str, ...]) -> str | None:
    for pfx in prefixes:
        if pfx in row:
            return row[pfx]
    for key, val in row.items():
        if any(key.startswith(pfx) for pfx in prefixes):
            return val
    return None


def download_with_retries(url: str, dest: Path, retries: int = 5) -> Path:
    """Baixa arquivo INEP com retentativas e fallback para TLS estrito."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return dest

    contexts = [ssl.create_default_context()]
    relaxed = ssl.create_default_context()
    relaxed.check_hostname = False
    relaxed.verify_mode = ssl.CERT_NONE
    contexts.append(relaxed)

    last_exc: Exception | None = None
    for attempt in range(retries):
        ctx = contexts[min(attempt // 2, len(contexts) - 1)]
        req = urllib.request.Request(url, headers=_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=60, context=ctx) as resp:
                dest.write_bytes(resp.read())
            return dest
        except (urllib.error.URLError, TimeoutError, ssl.SSLError, OSError) as exc:
            last_exc = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Falha ao baixar {url} apos {retries} tentativas: {last_exc}")


def parse_inep_xlsx_records(
    xlsx_path: Path,
    *,
    kind: InePIndicatorKind,
    year: int,
) -> list[QualityRecord]:
    """Extrai registros de IGC, CPC ou ENADE/Enamed de uma planilha oficial INEP."""
    records: list[QualityRecord] = []
    for row in iter_xlsx_dicts_any_sheet(xlsx_path, required_col_token="CODIGO DA IES"):
        co_ies = parse_int(_pick_col(row, ("CODIGO DA IES",)))
        if co_ies <= 0:
            continue

        if kind == "igc":
            faixa = parse_inep_conceito_faixa(_pick_col(row, ("IGC (FAIXA)",)))
            continuo = parse_inep_continuo(_pick_col(row, ("IGC (CONTINUO)",)))
            records.append(
                QualityRecord(
                    kind="igc",
                    year=year,
                    co_ies=co_ies,
                    co_curso=None,
                    faixa=faixa,
                    continuo=continuo,
                )
            )
            continue

        co_curso = parse_int(_pick_col(row, ("CODIGO DO CURSO",)))
        if co_curso <= 0:
            continue

        if kind == "cpc":
            faixa = parse_inep_conceito_faixa(_pick_col(row, ("CPC (FAIXA)",)))
            continuo = parse_inep_continuo(_pick_col(row, ("CPC (CONTINUO)",)))
        else:
            faixa = parse_inep_conceito_faixa(_pick_col(row, ("CONCEITO ENADE (FAIXA)",)))
            continuo = parse_inep_continuo(_pick_col(row, ("CONCEITO ENADE (CONTINUO)",)))

        records.append(
            QualityRecord(
                kind=kind,
                year=year,
                co_ies=co_ies,
                co_curso=co_curso,
                faixa=faixa,
                continuo=continuo,
            )
        )
    return records


def _should_replace(old_faixa: ConceitoFaixa, new_faixa: ConceitoFaixa) -> bool:
    """Regra trienal: SC mais novo nunca sobrescreve nota numérica 1..5 anterior."""
    if new_faixa is None:
        return False
    if old_faixa is None:
        return True
    if isinstance(new_faixa, int):
        return True
    return not isinstance(old_faixa, int)


def merge_triennial_quality(
    records: Iterable[QualityRecord],
    *,
    catalog_ies_ids: set[int] | None = None,
    catalog_course_ids: set[int] | None = None,
) -> tuple[dict[str, list[Any]], dict[str, list[Any]]]:
    """Consolida série trienal (2021..2026) filtrando opcionalmente por IES e cursos."""
    ordered = sorted(records, key=lambda r: (r.year, 0 if r.kind == "enade" else 1))

    igc_state: dict[int, tuple[int | Literal["SC"], float | None, int]] = {}
    enade_state: dict[int, tuple[int | Literal["SC"], int, int]] = {}
    cpc_state: dict[int, tuple[int | Literal["SC"], float | None, int]] = {}

    for rec in ordered:
        if rec.faixa is None:
            continue

        if rec.kind == "igc":
            if catalog_ies_ids is not None and rec.co_ies not in catalog_ies_ids:
                continue
            prev_igc = igc_state.get(rec.co_ies)
            old_faixa = prev_igc[0] if prev_igc is not None else None
            if _should_replace(old_faixa, rec.faixa):
                igc_state[rec.co_ies] = (rec.faixa, rec.continuo, rec.year)
            continue

        if rec.co_curso is None:
            continue
        if catalog_course_ids is not None and rec.co_curso not in catalog_course_ids:
            continue

        if rec.kind == "cpc":
            prev_cpc = cpc_state.get(rec.co_curso)
            old_cpc = prev_cpc[0] if prev_cpc is not None else None
            if _should_replace(old_cpc, rec.faixa):
                cpc_state[rec.co_curso] = (rec.faixa, rec.continuo, rec.year)
        else:
            prev_en = enade_state.get(rec.co_curso)
            old_en = prev_en[0] if prev_en is not None else None
            if _should_replace(old_en, rec.faixa):
                is_enamed = 1 if rec.kind == "enamed" else 0
                enade_state[rec.co_curso] = (rec.faixa, rec.year, is_enamed)

    qualidade_ies: dict[str, list[Any]] = {
        str(k): [v[0], v[1], v[2]] for k, v in sorted(igc_state.items())
    }

    qualidade_cursos: dict[str, list[Any]] = {}
    all_courses = sorted(set(enade_state.keys()) | set(cpc_state.keys()))
    for cid in all_courses:
        en = enade_state.get(cid)
        cp = cpc_state.get(cid)
        en_faixa = en[0] if en is not None else None
        en_ano = en[1] if en is not None else None
        enamed = en[2] if en is not None else 0
        cp_faixa = cp[0] if cp is not None else None
        cp_cont = cp[1] if cp is not None else None
        cp_ano = cp[2] if cp is not None else None
        qualidade_cursos[str(cid)] = [en_faixa, en_ano, cp_faixa, cp_cont, cp_ano, enamed]

    return qualidade_ies, qualidade_cursos


def build_qualidade_meta(
    *,
    ciclo_enade: list[int] | None = None,
    ciclo_cpc: list[int] | None = None,
    ciclo_igc: list[int] | None = None,
    include_enamed: bool = False,
    ciclo_enamed: list[int] | None = None,
) -> dict[str, Any]:
    """Monta o bloco qualidade_meta preservando retrocompatibilidade do snapshot SISU."""
    meta: dict[str, Any] = {
        "ciclo_enade": list(ciclo_enade) if ciclo_enade is not None else [2021, 2022, 2023, 2025],
        "ciclo_cpc": list(ciclo_cpc) if ciclo_cpc is not None else [2021, 2022, 2023],
        "ciclo_igc": list(ciclo_igc) if ciclo_igc is not None else [2021, 2022, 2023],
    }
    if include_enamed:
        meta["ciclo_enamed"] = list(ciclo_enamed) if ciclo_enamed is not None else [2025, 2026]
    meta["fonte"] = "INEP/MEC Indicadores de Qualidade (ENADE/Enamed, CPC e IGC)"
    return meta


__all__ = [
    "INEP_QUALIDADE_SOURCES",
    "ConceitoFaixa",
    "InePIndicatorKind",
    "QualityRecord",
    "build_qualidade_meta",
    "download_with_retries",
    "merge_triennial_quality",
    "parse_inep_conceito_faixa",
    "parse_inep_continuo",
    "parse_inep_xlsx_records",
]
