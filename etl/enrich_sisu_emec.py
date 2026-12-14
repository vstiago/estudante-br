"""Enriquecedor ETL e-MEC/INEP (ENADE, Enamed, CPC, IGC e ds_documentacao por IES)."""

from __future__ import annotations

import argparse
import gzip
import json
import ssl
import time
import urllib.error
import urllib.request
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from etl.compile_sisu_xlsx import write_catalog_and_manifest
from etl.fetch_sisu_api import (
    SISU_API_BASE,
    _fetch_json,
    normalize_ds_documentacao,
)
from etl.schema import parse_int, parse_pt_float
from etl.validate_snapshot import validate_catalog_files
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
    catalog_ies_ids: set[int],
    catalog_course_ids: set[int],
) -> tuple[dict[str, list[Any]], dict[str, list[Any]]]:
    """Consolida série trienal (2021..2025) apenas para IES e cursos do SISU."""
    ordered = sorted(records, key=lambda r: (r.year, 0 if r.kind == "enade" else 1))

    igc_state: dict[int, tuple[int | Literal["SC"], float | None, int]] = {}
    enade_state: dict[int, tuple[int | Literal["SC"], int, int]] = {}
    cpc_state: dict[int, tuple[int | Literal["SC"], float | None, int]] = {}

    for rec in ordered:
        if rec.faixa is None:
            continue

        if rec.kind == "igc":
            if rec.co_ies not in catalog_ies_ids:
                continue
            prev_igc = igc_state.get(rec.co_ies)
            old_faixa = prev_igc[0] if prev_igc is not None else None
            if _should_replace(old_faixa, rec.faixa):
                igc_state[rec.co_ies] = (rec.faixa, rec.continuo, rec.year)
            continue

        if rec.co_curso is None or rec.co_curso not in catalog_course_ids:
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


def fetch_sisu_docs_best_effort(
    catalog_ies_ids: set[int],
    *,
    delay_seconds: float = 0.08,
) -> dict[str, dict[str, Any]]:
    """Coleta e normaliza ds_documentacao da sisu-api para IES ativas (best-effort)."""
    ies_docs: dict[str, dict[str, Any]] = {}
    try:
        ies_list = _fetch_json(f"{SISU_API_BASE}/instituicoes", timeout=15)
    except Exception:
        return ies_docs
    if not isinstance(ies_list, list):
        return ies_docs

    for inst in ies_list:
        co_ies = parse_int(inst.get("co_ies"))
        if co_ies <= 0 or co_ies not in catalog_ies_ids:
            continue
        try:
            offers = _fetch_json(f"{SISU_API_BASE}/instituicao/{co_ies}", timeout=15)
        except Exception:
            continue
        if not isinstance(offers, dict):
            continue

        sample_offer = next(
            (v for k, v in offers.items() if k != "search_rule" and isinstance(v, dict)),
            None,
        )
        if sample_offer is None:
            continue
        co_oferta = str(sample_offer.get("co_oferta") or "").strip()
        if not co_oferta:
            continue

        try:
            mods_payload = _fetch_json(f"{SISU_API_BASE}/{co_oferta}/modalidades", timeout=15)
        except Exception:
            continue
        if not isinstance(mods_payload, dict):
            continue

        combined_items: list[str] = []
        seen_items: set[str] = set()
        found_url: str | None = None
        for mod in mods_payload.get("modalidades", []):
            raw_doc = str(mod.get("ds_documentacao") or "").strip()
            if not raw_doc:
                continue
            items, url = normalize_ds_documentacao(raw_doc)
            if url and not found_url:
                found_url = url
            for it in items:
                key = it.casefold()
                if key not in seen_items and len(combined_items) < 5:
                    seen_items.add(key)
                    combined_items.append(it)
            if len(combined_items) >= 5:
                break

        if combined_items or found_url:
            ies_docs[str(co_ies)] = {
                "url": found_url,
                "resumo": combined_items,
            }
        if delay_seconds > 0:
            time.sleep(delay_seconds)
    return ies_docs


def enrich_catalog_with_emec(
    catalog_path: Path,
    manifest_path: Path,
    *,
    cache_dir: Path,
    fetch_sisu_docs: bool = False,
) -> dict[str, Any]:
    """Enriquece sisu-catalog.json.gz com IGC, CPC, ENADE/Enamed e ds_documentacao."""
    catalog: dict[str, Any] = json.loads(gzip.decompress(catalog_path.read_bytes()).decode("utf-8"))
    catalog_ies_ids = {int(row[0]) for row in catalog.get("ofertas", [])}
    catalog_course_ids = {int(row[1]) for row in catalog.get("ofertas", [])}

    all_records: list[QualityRecord] = []
    for kind, year, fname, url in INEP_QUALIDADE_SOURCES:
        local_path = download_with_retries(url, cache_dir / fname)
        all_records.extend(parse_inep_xlsx_records(local_path, kind=kind, year=year))

    qualidade_ies, qualidade_cursos = merge_triennial_quality(
        all_records,
        catalog_ies_ids=catalog_ies_ids,
        catalog_course_ids=catalog_course_ids,
    )

    catalog["qualidade_meta"] = {
        "ciclo_enade": [2021, 2022, 2023, 2025],
        "ciclo_cpc": [2021, 2022, 2023],
        "ciclo_igc": [2021, 2022, 2023],
        "fonte": "INEP/MEC Indicadores de Qualidade (ENADE/Enamed, CPC e IGC)",
    }
    catalog["qualidade_ies"] = qualidade_ies
    catalog["qualidade_cursos"] = qualidade_cursos

    existing_docs = dict(catalog.get("ies_docs") or {})
    if fetch_sisu_docs:
        live_docs = fetch_sisu_docs_best_effort(catalog_ies_ids)
        existing_docs.update(live_docs)
    if existing_docs:
        catalog["ies_docs"] = {
            k: v for k, v in sorted(existing_docs.items()) if int(k) in catalog_ies_ids
        }

    manifest = write_catalog_and_manifest(catalog, catalog_path, manifest_path)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Enriquece catálogo SISU com INEP/e-MEC.")
    parser.add_argument(
        "--catalog",
        type=Path,
        default=Path("src/estudante_br/data/catalogs/sisu-catalog.json.gz"),
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("src/estudante_br/data/catalogs/manifest.json"),
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=Path("/tmp/wave4_probe/qual"),
    )
    parser.add_argument("--fetch-sisu-docs", action="store_true")
    args = parser.parse_args(argv)

    manifest = enrich_catalog_with_emec(
        args.catalog,
        args.manifest,
        cache_dir=args.cache_dir,
        fetch_sisu_docs=args.fetch_sisu_docs,
    )
    errors = validate_catalog_files(args.catalog, args.manifest, min_offers=1)
    if errors:
        for err in errors:
            print(f"ERRO: {err}")
        return 1

    print(
        f"Catálogo SISU enriquecido: {manifest['total_ofertas']} ofertas | "
        f"IES com IGC: {manifest.get('qualidade_ies_cobertas', 0)} | "
        f"Cursos com ENADE/CPC: {manifest.get('qualidade_cursos_cobertos', 0)} | "
        f"Docs IES: {manifest.get('ies_docs_cobertas', 0)} | "
        f"tamanho={manifest['size_bytes']:,} bytes"
    )
    return 0


__all__ = [
    "INEP_QUALIDADE_SOURCES",
    "QualityRecord",
    "download_with_retries",
    "enrich_catalog_with_emec",
    "fetch_sisu_docs_best_effort",
    "merge_triennial_quality",
    "parse_inep_conceito_faixa",
    "parse_inep_continuo",
    "parse_inep_xlsx_records",
]


if __name__ == "__main__":
    raise SystemExit(main())
