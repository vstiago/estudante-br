"""Enriquecedor ETL e-MEC/INEP (ENADE, Enamed, CPC, IGC e ds_documentacao por IES)."""

from __future__ import annotations

import argparse
import gzip
import json
import time
from pathlib import Path
from typing import Any

from etl.compile_sisu_xlsx import write_catalog_and_manifest
from etl.emec_quality import (
    INEP_QUALIDADE_SOURCES,
    ConceitoFaixa,
    InePIndicatorKind,
    QualityRecord,
    build_qualidade_meta,
    download_with_retries,
    merge_triennial_quality,
    parse_inep_conceito_faixa,
    parse_inep_continuo,
    parse_inep_xlsx_records,
)
from etl.fetch_sisu_api import (
    SISU_API_BASE,
    _fetch_json,
    normalize_ds_documentacao,
)
from etl.schema import parse_int
from etl.validate_snapshot import validate_catalog_files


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

    catalog["qualidade_meta"] = build_qualidade_meta(include_enamed=False)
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
    "ConceitoFaixa",
    "InePIndicatorKind",
    "QualityRecord",
    "build_qualidade_meta",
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
