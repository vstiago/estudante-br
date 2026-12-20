"""Compilador ETL de dados abertos da Plataforma Sucupira / CAPES para .json.gz compacto."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
from typing import Any


def _intern(table: list[str], index: dict[str, int], value: str) -> int:
    clean = value.strip()
    existing = index.get(clean)
    if existing is not None:
        return existing
    idx = len(table)
    table.append(clean)
    index[clean] = idx
    return idx


def compile_sucupira_csv(
    csv_path: Path,
    out_gz: Path,
    out_manifest: Path,
) -> dict[str, Any]:
    """Compila CSV aberto da CAPES (separador ';' ou ',') em .json.gz com string interning."""
    strings: list[str] = []
    str_idx: dict[str, int] = {}
    records: list[list[int]] = []

    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        header = fh.readline()
        if not header.strip():
            raise ValueError(f"Arquivo CSV vazio ou sem cabeçalho: {csv_path}")
        delimiter = ";" if header.count(";") >= header.count(",") else ","
        fh.seek(0)
        reader = csv.DictReader(fh, delimiter=delimiter)

        for row in reader:
            norm = {k.strip().upper(): (v or "").strip() for k, v in row.items() if k}
            codigo = norm.get("CD_PROGRAMA_IES") or norm.get("CODIGO") or ""
            nome = norm.get("NM_PROGRAMA_IES") or norm.get("NOME_PPG") or ""
            ies = norm.get("SG_ENTIDADE_ENSINO") or norm.get("IES_SIGLA") or ""
            uf = norm.get("SG_UF_PROGRAMA") or norm.get("UF") or ""
            municipio = norm.get("NM_MUNICIPIO_PROGRAMA_IES") or norm.get("MUNICIPIO") or ""
            grande_area = norm.get("NM_GRANDE_AREA_CONHECIMENTO") or norm.get("GRANDE_AREA") or ""
            area = norm.get("NM_AREA_AVALIACAO") or norm.get("AREA_AVALIACAO") or ""
            conceito_raw = norm.get("CD_CONCEITO_PROGRAMA") or norm.get("CONCEITO_CAPES") or ""
            try:
                conceito = int(conceito_raw)
            except ValueError:
                continue
            if not (3 <= conceito <= 7):
                continue
            if not codigo or not nome:
                continue
            records.append(
                [
                    _intern(strings, str_idx, codigo),
                    _intern(strings, str_idx, nome),
                    _intern(strings, str_idx, ies),
                    _intern(strings, str_idx, uf.upper()),
                    _intern(strings, str_idx, municipio),
                    _intern(strings, str_idx, grande_area),
                    _intern(strings, str_idx, area),
                    conceito,
                ]
            )

    payload = {
        "schema": "sucupira-ppg-v1",
        "fields": [
            "codigo",
            "nome_ppg",
            "ies_sigla",
            "uf",
            "municipio",
            "grande_area",
            "area_avaliacao",
            "conceito_capes",
        ],
        "strings": strings,
        "records": records,
    }
    raw_bytes = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    gz_bytes = gzip.compress(raw_bytes, compresslevel=9, mtime=0)

    out_gz.parent.mkdir(parents=True, exist_ok=True)
    out_gz.write_bytes(gz_bytes)

    sha256_hex = hashlib.sha256(gz_bytes).hexdigest()
    manifest: dict[str, Any] = {
        "catalog": "sucupira",
        "schema": "sucupira-ppg-v1",
        "total_ppgs": len(records),
        "unique_strings": len(strings),
        "gzip_bytes": len(gz_bytes),
        "sha256": sha256_hex,
        "file": out_gz.name,
    }
    out_manifest.parent.mkdir(parents=True, exist_ok=True)
    out_manifest.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return manifest


def main(argv: list[str] | None = None) -> int:
    """CLI do compilador ETL da Plataforma Sucupira / CAPES."""
    parser = argparse.ArgumentParser(
        description="Compila CSV aberto da CAPES (Sucupira) em .json.gz + manifesto SHA-256."
    )
    parser.add_argument("--input-csv", type=Path, required=True)
    parser.add_argument("--out-gz", type=Path, required=True)
    parser.add_argument("--out-manifest", type=Path, required=True)
    args = parser.parse_args(argv)
    manifest = compile_sucupira_csv(args.input_csv, args.out_gz, args.out_manifest)
    print(
        f"OK: {manifest['total_ppgs']} PPGs compilados em {args.out_gz} "
        f"({manifest['gzip_bytes']} bytes)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
