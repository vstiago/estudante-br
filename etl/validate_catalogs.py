"""Validador determinístico dos catálogos Técnico/CNCT e Escolas Básicas por UF."""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path
from typing import Any

from estudante_br.core.snapshot import (
    ESCOLAS_MANIFEST_FILENAME,
    TECNICO_CATALOG_FILENAME,
    TECNICO_MANIFEST_FILENAME,
    EscolasManifest,
    TecnicoManifest,
    compute_bytes_sha256,
)

MAX_TECNICO_GZIP_BYTES = 350_000
MAX_ESCOLA_SHARD_BYTES = 1_048_576


def validate_tecnico_files(
    catalog_path: Path,
    manifest_path: Path,
    *,
    min_offers: int = 15_000,
) -> dict[str, Any]:
    """Valida integridade, SHA-256, tamanho (< 350 KB) e cobertura do catálogo Técnico."""
    if not catalog_path.exists():
        raise FileNotFoundError(f"Catálogo Técnico não encontrado: {catalog_path}")
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifesto Técnico não encontrado: {manifest_path}")

    manifest = TecnicoManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    gz_bytes = catalog_path.read_bytes()
    actual_sha = compute_bytes_sha256(gz_bytes)
    if actual_sha != manifest.sha256:
        raise ValueError(
            f"SHA-256 Técnico divergente: esperado={manifest.sha256}, atual={actual_sha}."
        )
    if len(gz_bytes) != manifest.size_bytes:
        raise ValueError(
            f"Tamanho Técnico divergente: manifesto={manifest.size_bytes}, real={len(gz_bytes)}."
        )
    if len(gz_bytes) >= MAX_TECNICO_GZIP_BYTES:
        raise ValueError(
            f"Catálogo Técnico excede limite de {MAX_TECNICO_GZIP_BYTES:,} bytes "
            f"({len(gz_bytes):,})."
        )

    data: dict[str, Any] = json.loads(gzip.decompress(gz_bytes).decode("utf-8"))
    ofertas = data.get("ofertas", [])
    tables = data.get("tables", {})
    ufs = tables.get("ufs", [])
    if len(ofertas) != manifest.total_ofertas:
        raise ValueError(
            f"total_ofertas divergente: manifesto={manifest.total_ofertas}, real={len(ofertas)}."
        )
    if len(ofertas) < min_offers:
        raise ValueError(f"Ofertas técnicas ({len(ofertas)}) abaixo do mínimo ({min_offers}).")
    if len(ufs) != 27 or manifest.total_ufs != 27:
        raise ValueError(f"Cobertura nacional incompleta no Técnico: ufs={len(ufs)}.")

    for idx, row in enumerate(ofertas[:500]):
        if not isinstance(row, list) or len(row) != 11:
            raise ValueError(f"Registro Técnico inválido no índice {idx}: esperado 11 campos.")

    return {
        "total_ofertas": manifest.total_ofertas,
        "total_escolas": manifest.total_escolas,
        "total_ufs": manifest.total_ufs,
        "size_bytes": len(gz_bytes),
        "sha256": actual_sha,
    }


def validate_escolas_files(
    manifest_path: Path,
    *,
    escolas_dir: Path | None = None,
    min_total_escolas: int = 170_000,
) -> dict[str, Any]:
    """Valida manifesto nacional das 27 UFs e, se --escolas-dir dado, todos os shards."""
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifesto de Escolas não encontrado: {manifest_path}")

    manifest = EscolasManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    if manifest.total_ufs != 27 or len(manifest.ufs) != 27:
        raise ValueError(f"Manifesto de Escolas deve conter 27 UFs (atual: {len(manifest.ufs)}).")

    sum_escolas = sum(entry.total_escolas for entry in manifest.ufs.values())
    if sum_escolas != manifest.total_escolas:
        raise ValueError(
            f"Soma das UFs ({sum_escolas}) difere de total_escolas ({manifest.total_escolas})."
        )
    if manifest.total_escolas < min_total_escolas:
        raise ValueError(
            f"Total de escolas ({manifest.total_escolas}) abaixo de {min_total_escolas}."
        )

    max_shard_bytes = max(entry.size_bytes for entry in manifest.ufs.values())
    if max_shard_bytes >= MAX_ESCOLA_SHARD_BYTES:
        raise ValueError(f"Shard estadual excede limite de 1 MB ({max_shard_bytes:,} bytes).")

    verified_shards = 0
    if escolas_dir is not None:
        for uf, entry in sorted(manifest.ufs.items()):
            shard_path = escolas_dir / entry.filename
            if not shard_path.exists():
                raise FileNotFoundError(f"Shard ausente em {escolas_dir}: {entry.filename}")
            gz_bytes = shard_path.read_bytes()
            if len(gz_bytes) != entry.size_bytes:
                raise ValueError(
                    f"Tamanho do shard {uf} divergente: manifesto={entry.size_bytes}, "
                    f"real={len(gz_bytes)}."
                )
            if len(gz_bytes) >= MAX_ESCOLA_SHARD_BYTES:
                raise ValueError(f"Shard {uf} excede 1 MB: {len(gz_bytes):,} bytes.")
            actual_sha = compute_bytes_sha256(gz_bytes)
            if actual_sha != entry.sha256:
                raise ValueError(
                    f"SHA-256 do shard {uf} divergente: manifesto={entry.sha256}, "
                    f"atual={actual_sha}."
                )
            data = json.loads(gzip.decompress(gz_bytes).decode("utf-8"))
            if str(data.get("uf", "")).upper() != uf:
                raise ValueError(f"UF interna divergente em {entry.filename}: {data.get('uf')}.")
            rows = data.get("escolas", [])
            if len(rows) != entry.total_escolas:
                raise ValueError(
                    f"Contagem de escolas em {uf} divergente: manifesto={entry.total_escolas}, "
                    f"real={len(rows)}."
                )
            ideb_count = sum(1 for row in rows if len(row) >= 10 and row[9] is not None)
            if ideb_count != entry.escolas_com_ideb:
                raise ValueError(
                    f"escolas_com_ideb em {uf} divergente: manifesto={entry.escolas_com_ideb}, "
                    f"real={ideb_count}."
                )
            municipios = data.get("tables", {}).get("municipios", [])
            for r_idx, row in enumerate(rows[:200]):
                if len(row) != 10:
                    raise ValueError(f"Linha inválida em {uf}[{r_idx}]: {len(row)} colunas.")
                if not (0 <= int(row[2]) < len(municipios)):
                    raise ValueError(f"mun_idx inválido em {uf}[{r_idx}]: {row[2]}.")
            verified_shards += 1

    return {
        "total_escolas": manifest.total_escolas,
        "total_ufs": manifest.total_ufs,
        "max_shard_bytes": max_shard_bytes,
        "verified_shards": verified_shards,
        "release_tag": manifest.release_tag,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Valida catálogos Técnico/CNCT e Escolas Básicas por UF."
    )
    parser.add_argument(
        "--catalogs-dir",
        type=Path,
        default=Path("src/estudante_br/data/catalogs"),
    )
    parser.add_argument(
        "--escolas-dir",
        type=Path,
        default=None,
        help="Diretório opcional contendo todos os 27 arquivos escolas-{UF}.json.gz.",
    )
    args = parser.parse_args(argv)

    tec_summary = validate_tecnico_files(
        args.catalogs_dir / TECNICO_CATALOG_FILENAME,
        args.catalogs_dir / TECNICO_MANIFEST_FILENAME,
    )
    esc_man = (
        args.escolas_dir / ESCOLAS_MANIFEST_FILENAME
        if args.escolas_dir and (args.escolas_dir / ESCOLAS_MANIFEST_FILENAME).exists()
        else args.catalogs_dir / ESCOLAS_MANIFEST_FILENAME
    )
    esc_summary = validate_escolas_files(esc_man, escolas_dir=args.escolas_dir)
    print(
        f"Técnico OK ({tec_summary['total_ofertas']:,} ofertas, "
        f"{tec_summary['size_bytes']:,} bytes) | Escolas OK "
        f"({esc_summary['total_escolas']:,} escolas em {esc_summary['total_ufs']} UFs, "
        f"maior shard={esc_summary['max_shard_bytes']:,} bytes, "
        f"shards verificados={esc_summary['verified_shards']})"
    )
    return 0


__all__ = [
    "MAX_ESCOLA_SHARD_BYTES",
    "MAX_TECNICO_GZIP_BYTES",
    "validate_escolas_files",
    "validate_tecnico_files",
]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
