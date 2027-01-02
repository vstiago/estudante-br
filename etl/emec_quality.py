"""Módulo compartilhado de ingestão e consolidação SINAES/INEP (IGC, CPC, ENADE/Enamed)."""

from __future__ import annotations

import os
import ssl
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import warnings
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from etl.schema import fold_text, parse_int, parse_pt_float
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

# Metadados oficiais do Enamed 2026 (Portaria INEP nº 624/2026) — sem URL inventada:
# arquivos baixados manualmente/via --enamed-2026-xlsx no pipeline ProUni/e-MEC.
ENAMED_2026_META: dict[str, Any] = {
    "kind": "enamed",
    "year": 2026,
    "norma": "Portaria INEP nº 624/2026",
    "publicado_em": "2026-12-16",
    "escopo": "Cursos de Medicina (conceito Enamed 1..5 ou SC e sinalização de supervisão)",
}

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
    supervisao: str | None = None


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


_MAX_DOWNLOAD_BYTES_DEFAULT = 100 * 1024 * 1024  # 100 MiB
_DOWNLOAD_CHUNK_BYTES = 64 * 1024


def download_with_retries(
    url: str,
    dest: Path,
    retries: int = 5,
    *,
    max_bytes: int = _MAX_DOWNLOAD_BYTES_DEFAULT,
    allow_insecure_tls: bool = False,
) -> Path:
    """Baixa arquivo INEP via HTTPS com TLS estrito por padrão, teto de bytes e escrita atômica."""
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        raise ValueError(f"URL inválida para download (exige https:// com host): {url!r}.")
    if max_bytes <= 0:
        raise ValueError(f"max_bytes deve ser positivo: {max_bytes!r}.")
    if retries < 1:
        raise ValueError(f"retries deve ser >= 1: {retries!r}.")

    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return dest

    contexts = [ssl.create_default_context()]
    if allow_insecure_tls:
        warnings.warn(
            f"allow_insecure_tls=True ativado para {url}; a verificação TLS será relaxada "
            "apenas em fallback após falha de TLS estrito.",
            UserWarning,
            stacklevel=2,
        )
        relaxed = ssl.create_default_context()
        relaxed.check_hostname = False
        relaxed.verify_mode = ssl.CERT_NONE
        contexts.append(relaxed)

    last_exc: Exception | None = None
    for attempt in range(retries):
        ctx = contexts[min(attempt // 2, len(contexts) - 1)]
        req = urllib.request.Request(url, headers=_HEADERS)
        tmp_path: Path | None = None
        try:
            with urllib.request.urlopen(req, timeout=60, context=ctx) as resp:
                raw_cl = resp.headers.get("Content-Length") if resp.headers is not None else None
                if raw_cl is not None:
                    try:
                        content_len = int(raw_cl)
                    except ValueError:
                        content_len = -1
                    if content_len > max_bytes:
                        raise ValueError(
                            f"Download excede max_bytes ({content_len:,} > {max_bytes:,}): {url}"
                        )
                with tempfile.NamedTemporaryFile(
                    mode="wb",
                    dir=dest.parent,
                    prefix=f".{dest.name}.",
                    suffix=".tmp",
                    delete=False,
                ) as tmp_file:
                    tmp_path = Path(tmp_file.name)
                    total = 0
                    while True:
                        chunk = resp.read(_DOWNLOAD_CHUNK_BYTES)
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > max_bytes:
                            raise ValueError(
                                f"Download excede max_bytes ({total:,} > {max_bytes:,}): {url}"
                            )
                        tmp_file.write(chunk)
                    tmp_file.flush()
            os.replace(tmp_path, dest)
            tmp_path = None
            return dest
        except (urllib.error.URLError, TimeoutError, ssl.SSLError, OSError) as exc:
            last_exc = exc
            time.sleep(1.5 * (attempt + 1))
        finally:
            if tmp_path is not None and tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
    raise RuntimeError(f"Falha ao baixar {url} apos {retries} tentativas: {last_exc}")


def parse_inep_xlsx_records(
    xlsx_path: Path | bytes,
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

        supervisao: str | None = None
        if kind == "cpc":
            faixa = parse_inep_conceito_faixa(_pick_col(row, ("CPC (FAIXA)",)))
            continuo = parse_inep_continuo(_pick_col(row, ("CPC (CONTINUO)",)))
        elif kind == "enamed":
            faixa = parse_inep_conceito_faixa(
                _pick_col(
                    row,
                    (
                        "CONCEITO ENAMED (FAIXA)",
                        "ENAMED (FAIXA)",
                        "FAIXA ENAMED",
                        "CONCEITO ENADE (FAIXA)",
                    ),
                )
            )
            continuo = parse_inep_continuo(
                _pick_col(
                    row,
                    (
                        "CONCEITO ENAMED (CONTINUO)",
                        "ENAMED (CONTINUO)",
                        "NOTA ENAMED",
                        "CONCEITO ENADE (CONTINUO)",
                    ),
                )
            )
            raw_sup = _pick_col(row, ("SUPERVISAO", "MEDIDA DE SUPERVISAO", "SITUACAO SUPERVISAO"))
            if raw_sup is not None:
                cleaned_sup = " ".join(str(raw_sup).strip().split())
                supervisao = cleaned_sup or None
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
                supervisao=supervisao,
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
    """Consolida série trienal (2021..2026) filtrando opcionalmente por IES e cursos.

    Nota: ``QualityRecord.supervisao`` (Enamed 2026) é omitido aqui para preservar a tupla
    de 6 elementos de ``qualidade_cursos`` (``prouni-uf-v1``), permanecendo disponível para
    consumo direto no compilador ProUni (``#150``).
    """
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
        meta["enamed_norma"] = ENAMED_2026_META["norma"]
    meta["fonte"] = "INEP/MEC Indicadores de Qualidade (ENADE/Enamed, CPC e IGC)"
    return meta


def compute_emec_coverage(
    catalog_ies_ids: set[int],
    qualidade_ies: dict[str, list[Any]],
) -> dict[str, Any]:
    """Calcula cobertura e-MEC/INEP distinguindo registros 'SC' de faixas numéricas 1..5."""
    total_ies = len(catalog_ies_ids)
    ies_cobertas = 0
    ies_numericas = 0
    ies_sc = 0
    for co_ies in catalog_ies_ids:
        entry = qualidade_ies.get(str(co_ies))
        if not entry or entry[0] is None:
            continue
        ies_cobertas += 1
        faixa = entry[0]
        if faixa == "SC":
            ies_sc += 1
        elif isinstance(faixa, int) and not isinstance(faixa, bool) and 1 <= faixa <= 5:
            ies_numericas += 1
    cobertura_pct = round((ies_cobertas / total_ies) * 100.0, 2) if total_ies > 0 else None
    cobertura_numerica_pct = (
        round((ies_numericas / total_ies) * 100.0, 2) if total_ies > 0 else None
    )
    return {
        "total_ies": total_ies,
        "ies_cobertas": ies_cobertas,
        "ies_com_conceito_numerico": ies_numericas,
        "ies_sc": ies_sc,
        "cobertura_pct": cobertura_pct,
        "cobertura_numerica_pct": cobertura_numerica_pct,
    }


@dataclass(frozen=True, slots=True)
class EmecCadastroEntry:
    """Entrada do cadastro auxiliar e-MEC para conciliação determinística de chaves."""

    co_ies: int
    co_curso: int
    no_ies: str
    no_curso: str
    municipio: str
    uf: str
    sg_ies: str = ""


@dataclass(frozen=True, slots=True)
class EmecLookupQuery:
    """Consulta de oferta a conciliar contra o cadastro auxiliar e-MEC."""

    no_ies: str
    no_curso: str
    municipio: str
    uf: str
    co_ies: int | None = None
    co_curso: int | None = None


@dataclass(frozen=True, slots=True)
class EmecMatch:
    """Correspondência auditável entre uma oferta e o cadastro e-MEC."""

    query: EmecLookupQuery
    entry: EmecCadastroEntry
    method: Literal["code", "co_ies_name", "name"]


@dataclass(frozen=True, slots=True)
class EmecReconciliationReport:
    """Relatório determinístico da conciliação de chaves IES/curso no e-MEC."""

    total: int
    matched_by_code: int
    matched_by_name: int
    unmatched: int
    coverage_pct: float | None
    matches: list[EmecMatch]
    unmatched_queries: list[EmecLookupQuery]
    ambiguous_queries: list[EmecLookupQuery]


def conciliar_chaves_emec(
    queries: Iterable[EmecLookupQuery],
    cadastro: Iterable[EmecCadastroEntry],
) -> EmecReconciliationReport:
    """Concilia ofertas com cadastro e-MEC por código ou nome normalizado sem chute."""
    by_code: dict[int, list[EmecCadastroEntry]] = {}
    by_ies_name: dict[tuple[int, str, str, str], list[EmecCadastroEntry]] = {}
    by_name: dict[tuple[str, str, str, str], list[EmecCadastroEntry]] = {}

    for entry in cadastro:
        uf_norm = entry.uf.strip().upper()
        curso_norm = fold_text(entry.no_curso)
        mun_norm = fold_text(entry.municipio)
        ies_norm = fold_text(entry.no_ies)

        by_code.setdefault(entry.co_curso, []).append(entry)
        by_ies_name.setdefault((entry.co_ies, curso_norm, mun_norm, uf_norm), []).append(entry)
        by_name.setdefault((ies_norm, curso_norm, mun_norm, uf_norm), []).append(entry)

    matches: list[EmecMatch] = []
    unmatched_queries: list[EmecLookupQuery] = []
    ambiguous_queries: list[EmecLookupQuery] = []
    matched_by_code = 0
    matched_by_name = 0

    query_list = list(queries)
    for query in query_list:
        if query.co_curso is not None and query.co_curso > 0:
            code_cands = [
                c
                for c in by_code.get(query.co_curso, [])
                if query.co_ies is None or query.co_ies <= 0 or c.co_ies == query.co_ies
            ]
            if len(code_cands) == 1:
                matches.append(EmecMatch(query=query, entry=code_cands[0], method="code"))
                matched_by_code += 1
                continue
            if len(code_cands) > 1:
                ambiguous_queries.append(query)
                unmatched_queries.append(query)
                continue

        uf_q = query.uf.strip().upper()
        curso_q = fold_text(query.no_curso)
        mun_q = fold_text(query.municipio)
        ies_q = fold_text(query.no_ies)

        if query.co_ies is not None and query.co_ies > 0:
            ies_cands = by_ies_name.get((query.co_ies, curso_q, mun_q, uf_q), [])
            if len(ies_cands) == 1:
                matches.append(EmecMatch(query=query, entry=ies_cands[0], method="co_ies_name"))
                matched_by_name += 1
                continue
            if len(ies_cands) > 1:
                ambiguous_queries.append(query)
                unmatched_queries.append(query)
                continue

        name_cands = by_name.get((ies_q, curso_q, mun_q, uf_q), [])
        if len(name_cands) == 1:
            matches.append(EmecMatch(query=query, entry=name_cands[0], method="name"))
            matched_by_name += 1
        elif len(name_cands) > 1:
            ambiguous_queries.append(query)
            unmatched_queries.append(query)
        else:
            unmatched_queries.append(query)

    total = len(query_list)
    unmatched = len(unmatched_queries)
    matched_total = matched_by_code + matched_by_name
    coverage_pct = round((matched_total / total) * 100.0, 2) if total > 0 else None

    return EmecReconciliationReport(
        total=total,
        matched_by_code=matched_by_code,
        matched_by_name=matched_by_name,
        unmatched=unmatched,
        coverage_pct=coverage_pct,
        matches=matches,
        unmatched_queries=unmatched_queries,
        ambiguous_queries=ambiguous_queries,
    )


__all__ = [
    "ENAMED_2026_META",
    "INEP_QUALIDADE_SOURCES",
    "ConceitoFaixa",
    "EmecCadastroEntry",
    "EmecLookupQuery",
    "EmecMatch",
    "EmecReconciliationReport",
    "InePIndicatorKind",
    "QualityRecord",
    "build_qualidade_meta",
    "compute_emec_coverage",
    "conciliar_chaves_emec",
    "download_with_retries",
    "merge_triennial_quality",
    "parse_inep_conceito_faixa",
    "parse_inep_continuo",
    "parse_inep_xlsx_records",
]
