"""Validador de integridade, tamanho e checksum SHA-256 dos snapshots SISU."""

from __future__ import annotations

import argparse
import gzip
import json
import sys
from pathlib import Path
from typing import Any

from etl.schema import SCHEMA_VERSION, compute_sha256


def validate_catalog_files(
    catalog_path: Path,
    manifest_path: Path,
    max_size_bytes: int = 1_048_576,
    min_offers: int = 1,
) -> list[str]:
    """Retorna lista de erros de integridade do snapshot (vazia se estiver 100% válido)."""
    errors: list[str] = []
    if not catalog_path.exists():
        return [f"Arquivo de catálogo ausente: {catalog_path}"]
    if not manifest_path.exists():
        return [f"Arquivo de manifesto ausente: {manifest_path}"]

    size = catalog_path.stat().st_size
    if size > max_size_bytes:
        errors.append(f"Catálogo excede o limite de tamanho ({size} > {max_size_bytes} bytes).")

    try:
        manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [f"Falha ao ler manifesto JSON: {exc}"]

    actual_sha = compute_sha256(catalog_path)
    if manifest.get("sha256") != actual_sha:
        errors.append(f"SHA-256 divergente: manifesto={manifest.get('sha256')}, real={actual_sha}.")
    if manifest.get("size_bytes") != size:
        errors.append(
            f"size_bytes divergente: manifesto={manifest.get('size_bytes')}, real={size}."
        )

    try:
        raw = gzip.decompress(catalog_path.read_bytes()).decode("utf-8")
        catalog: dict[str, Any] = json.loads(raw)
    except Exception as exc:
        errors.append(f"Falha ao descomprimir/decodificar catálogo JSON.gz: {exc}")
        return errors

    if catalog.get("schema_version") != SCHEMA_VERSION:
        errors.append(f"schema_version inesperada: {catalog.get('schema_version')!r}.")

    tables = catalog.get("tables", {})
    required_tables = (
        "cursos",
        "ies_sigla",
        "ies_nome",
        "campi",
        "municipios",
        "ufs",
        "graus",
        "turnos",
        "mod_codigos",
    )
    for tbl in required_tables:
        if not isinstance(tables.get(tbl), list) or not tables[tbl]:
            errors.append(f"Tabela '{tbl}' ausente ou vazia.")

    if len(tables.get("ies_sigla", [])) != len(tables.get("ies_nome", [])):
        errors.append("Tabelas ies_sigla e ies_nome possuem comprimentos distintos.")

    ofertas = catalog.get("ofertas", [])
    if not isinstance(ofertas, list) or len(ofertas) < min_offers:
        errors.append(f"Número de ofertas ({len(ofertas)}) abaixo do mínimo ({min_offers}).")
        return errors

    if manifest.get("total_ofertas") != len(ofertas):
        errors.append("total_ofertas do manifesto diverge do catálogo.")

    n_cursos = len(tables.get("cursos", []))
    n_ies = len(tables.get("ies_sigla", []))
    n_campi = len(tables.get("campi", []))
    n_mun = len(tables.get("municipios", []))
    n_ufs = len(tables.get("ufs", []))
    n_graus = len(tables.get("graus", []))
    n_turnos = len(tables.get("turnos", []))
    n_mods = len(tables.get("mod_codigos", []))

    for i, row in enumerate(ofertas):
        if not isinstance(row, list) or len(row) != 13:
            errors.append(f"Oferta[{i}] não possui 13 campos.")
            break
        co_ies, co_curso, c_i, ies_i, camp_i, mun_i, uf_i, gr_i, tr_i, pesos, mins, bonus, mods = (
            row
        )
        if int(co_ies) <= 0 or int(co_curso) <= 0:
            errors.append(f"Oferta[{i}] com co_ies/co_curso inválido.")
            break
        bounds_ok = (
            0 <= c_i < n_cursos
            and 0 <= ies_i < n_ies
            and 0 <= camp_i < n_campi
            and 0 <= mun_i < n_mun
            and 0 <= uf_i < n_ufs
            and 0 <= gr_i < n_graus
            and 0 <= tr_i < n_turnos
        )
        if not bounds_ok:
            errors.append(f"Oferta[{i}] com índice fora dos limites.")
            break
        if len(pesos) != 5 or sum(float(x) for x in pesos) <= 0.0:
            errors.append(f"Oferta[{i}] com pesos inválidos.")
            break
        if len(mins) != 6:
            errors.append(f"Oferta[{i}] sem 6 notas mínimas.")
            break
        if float(bonus) < 0.0:
            errors.append(f"Oferta[{i}] com bônus negativo.")
            break
        for mod_rec in mods:
            m_idx, vagas, m_bonus, cortes = mod_rec
            if not (0 <= m_idx < n_mods) or int(vagas) < 0 or float(m_bonus) < 0.0:
                errors.append(f"Oferta[{i}] com modalidade inválida.")
                break
            for ano, nc in cortes.items():
                val = float(nc)
                if not (0.0 <= val <= 1000.0):
                    errors.append(f"Oferta[{i}] corte inválido em {ano}: {val}.")
                    break

    q_ies = catalog.get("qualidade_ies")
    if q_ies is not None:
        if not isinstance(q_ies, dict):
            errors.append("qualidade_ies precisa ser um objeto JSON.")
        else:
            for k, entry in q_ies.items():
                if not str(k).isdigit() or not isinstance(entry, list) or len(entry) != 3:
                    errors.append(f"qualidade_ies[{k!r}] inválida.")
                    break
                faixa, _, _ = entry
                if faixa is not None and faixa != "SC" and faixa not in {1, 2, 3, 4, 5}:
                    errors.append(f"qualidade_ies[{k!r}] com faixa inválida: {faixa!r}.")
                    break

    q_cur = catalog.get("qualidade_cursos")
    if q_cur is not None:
        if not isinstance(q_cur, dict):
            errors.append("qualidade_cursos precisa ser um objeto JSON.")
        else:
            for k, entry in q_cur.items():
                if not str(k).isdigit() or not isinstance(entry, list) or len(entry) != 6:
                    errors.append(f"qualidade_cursos[{k!r}] inválida.")
                    break
                en_f, _, cp_f, _, _, enamed = entry
                if en_f is not None and en_f != "SC" and en_f not in {1, 2, 3, 4, 5}:
                    errors.append(f"qualidade_cursos[{k!r}] ENADE inválido: {en_f!r}.")
                    break
                if cp_f is not None and cp_f != "SC" and cp_f not in {1, 2, 3, 4, 5}:
                    errors.append(f"qualidade_cursos[{k!r}] CPC inválido: {cp_f!r}.")
                    break
                if enamed not in {0, 1}:
                    errors.append(f"qualidade_cursos[{k!r}] flag enamed inválida: {enamed!r}.")
                    break

    ies_docs = catalog.get("ies_docs")
    if ies_docs is not None and not isinstance(ies_docs, dict):
        errors.append("ies_docs precisa ser um objeto JSON.")

    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Valida snapshot SISU e manifesto SHA-256.")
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
    parser.add_argument("--max-size-bytes", type=int, default=1_048_576)
    parser.add_argument("--min-offers", type=int, default=1)
    args = parser.parse_args(argv)

    errors = validate_catalog_files(
        args.catalog,
        args.manifest,
        max_size_bytes=args.max_size_bytes,
        min_offers=args.min_offers,
    )
    if errors:
        for err in errors:
            print(f"ERRO: {err}", file=sys.stderr)
        return 1
    print(f"Snapshot válido: {args.catalog} ({args.catalog.stat().st_size:,} bytes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
