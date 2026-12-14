"""Compilador ETL de 27 shards estaduais de Escolas Básicas (Censo Escolar 2024 + IDEB 2025)."""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import sys
import zipfile
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from etl.enrich_sisu_emec import download_with_retries
from etl.schema import compute_sha256, parse_int, write_manifest
from etl.xlsx_reader import iter_xlsx_rows, normalize_col_name

CENSO_2024_URL = "https://download.inep.gov.br/dados_abertos/microdados_censo_escolar_2024.zip"
IDEB_AI_2025_URL = (
    "https://download.inep.gov.br/ideb/resultados/divulgacao_anos_iniciais_escolas_2025.zip"
)
IDEB_AF_2025_URL = (
    "https://download.inep.gov.br/ideb/resultados/divulgacao_anos_finais_escolas_2025.zip"
)
IDEB_EM_2025_URL = (
    "https://download.inep.gov.br/ideb/resultados/divulgacao_ensino_medio_escolas_2025.zip"
)

ESCOLAS_SCHEMA_VERSION = "1.0"
DEFAULT_ESCOLAS_RELEASE_TAG = "data-escolas-2025"

# Etapas / turnos bitmask
ETAPA_CRE = 1
ETAPA_PRE = 2
ETAPA_FUND_AI = 4
ETAPA_FUND_AF = 8
ETAPA_MED = 16
ETAPA_EJA = 32
ETAPA_PROF = 64
ETAPA_ESP = 128
ETAPA_NOTURNO = 256
ETAPA_INTEGRAL = 512

# Infraestrutura e inclusão bitmask
REC_AEE = 1
REC_ACESSIBILIDADE = 2
REC_BIBLIOTECA = 4
REC_INTERNET = 8
REC_QUADRA = 16
REC_ALIMENTACAO = 32
REC_PSICOLOGO = 64
REC_ASSIST_SOCIAL = 128
REC_LIBRAS = 256
REC_BRAILLE = 512

_SKIP_ACESSIBILIDADE = {"IN_ACESSIBILIDADE_INEXISTENTE"}


class _StrTable:
    def __init__(self) -> None:
        self._idx: dict[str, int] = {}
        self.items: list[str] = []

    def intern(self, raw: str) -> int:
        val = " ".join(str(raw).strip().split())
        idx = self._idx.get(val)
        if idx is None:
            idx = len(self.items)
            self._idx[val] = idx
            self.items.append(val)
        return idx


def parse_optional_ideb(raw: Any) -> float | None:
    """Converte valor de IDEB observado (ex.: '6,4' ou '6.4') ou None para ND/-."""
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text in {"-", "--", "ND", "N/D", "NA", "SC", "*"}:
        return None
    cleaned = text.replace(",", ".")
    try:
        val = float(cleaned)
    except ValueError:
        return None
    if val <= 0.0 or val > 10.0:
        return None
    return round(val, 2)


def extract_xlsx_from_zip(zip_path: Path, cache_dir: Path, target_name: str) -> Path:
    """Extrai planilha .xlsx do ZIP oficial para cache local evitando re-extração."""
    dest = cache_dir / target_name
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as zf:
        member = next(
            (name for name in zf.namelist() if name.lower().endswith(".xlsx")),
            None,
        )
        if member is None:
            raise FileNotFoundError(f"Nenhum .xlsx encontrado dentro de {zip_path}.")
        with zf.open(member) as src, dest.open("wb") as out:
            while True:
                chunk = src.read(1_048_576)
                if not chunk:
                    break
                out.write(chunk)
    return dest


def parse_ideb_xlsx(xlsx_path: Path) -> dict[int, tuple[float | None, float | None]]:
    """Extrai mapa co_entidade -> (VL_OBSERVADO_2025, VL_OBSERVADO_2023) via streaming XML."""
    out: dict[int, tuple[float | None, float | None]] = {}
    rows = iter_xlsx_rows(xlsx_path, sheet_idx=0)
    col_id = -1
    col_2025 = -1
    col_2023 = -1
    headers: list[str] | None = None

    for idx, row in enumerate(rows):
        norm_row = [normalize_col_name(c) for c in row]
        if "ID_ESCOLA" in norm_row:
            headers = norm_row
            col_id = norm_row.index("ID_ESCOLA")
            col_2025 = (
                norm_row.index("VL_OBSERVADO_2025") if "VL_OBSERVADO_2025" in norm_row else -1
            )
            col_2023 = (
                norm_row.index("VL_OBSERVADO_2023") if "VL_OBSERVADO_2023" in norm_row else -1
            )
            break
        if idx >= 25:
            break

    if headers is None or col_id < 0:
        raise ValueError(f"Cabeçalho com ID_ESCOLA não localizado em {xlsx_path}.")

    for row in rows:
        if col_id >= len(row):
            continue
        co_ent = parse_int(row[col_id])
        if co_ent <= 0:
            continue
        v25 = parse_optional_ideb(row[col_2025]) if 0 <= col_2025 < len(row) else None
        v23 = parse_optional_ideb(row[col_2023]) if 0 <= col_2023 < len(row) else None
        if v25 is None and v23 is None:
            continue
        prev = out.get(co_ent)
        if prev is None:
            out[co_ent] = (v25, v23)
        else:
            out[co_ent] = (
                v25 if v25 is not None else prev[0],
                v23 if v23 is not None else prev[1],
            )
    return out


def merge_ideb_maps(
    ai_map: dict[int, tuple[float | None, float | None]],
    af_map: dict[int, tuple[float | None, float | None]],
    em_map: dict[int, tuple[float | None, float | None]],
) -> dict[int, list[float | None]]:
    """Combina AI, AF e EM em vetor compacto [ai25, ai23, af25, af23, em25, em23]."""
    all_ids = set(ai_map) | set(af_map) | set(em_map)
    merged: dict[int, list[float | None]] = {}
    for co_ent in all_ids:
        ai = ai_map.get(co_ent, (None, None))
        af = af_map.get(co_ent, (None, None))
        em = em_map.get(co_ent, (None, None))
        vec = [ai[0], ai[1], af[0], af[1], em[0], em[1]]
        if any(v is not None for v in vec):
            merged[co_ent] = vec
    return merged


def encode_etapas_mask(row: dict[str, Any]) -> int:
    """Codifica bitmask de etapas, noturno e tempo integral idêntico ao Python/JS."""
    mask = 0
    if parse_int(row.get("IN_CRE")) == 1:
        mask |= ETAPA_CRE
    if parse_int(row.get("IN_PRE")) == 1:
        mask |= ETAPA_PRE
    if parse_int(row.get("IN_FUND_AI")) == 1:
        mask |= ETAPA_FUND_AI
    if parse_int(row.get("IN_FUND_AF")) == 1:
        mask |= ETAPA_FUND_AF
    if parse_int(row.get("IN_MED")) == 1:
        mask |= ETAPA_MED
    if parse_int(row.get("IN_EJA")) == 1:
        mask |= ETAPA_EJA
    if parse_int(row.get("IN_PROF")) == 1:
        mask |= ETAPA_PROF
    if parse_int(row.get("IN_ESP")) == 1:
        mask |= ETAPA_ESP
    if parse_int(row.get("IN_NOTURNO")) == 1 or parse_int(row.get("QT_MAT_BAS_N")) > 0:
        mask |= ETAPA_NOTURNO
    if (
        parse_int(row.get("QT_MAT_INF_INT")) > 0
        or parse_int(row.get("QT_MAT_FUND_INT")) > 0
        or parse_int(row.get("QT_MAT_MED_INT")) > 0
    ):
        mask |= ETAPA_INTEGRAL
    return mask


def encode_recursos_mask(row: dict[str, Any], acess_cols: tuple[str, ...]) -> int:
    """Codifica bitmask de infraestrutura, acessibilidade e equipe multiprofissional."""
    mask = 0
    if parse_int(row.get("IN_SALA_ATENDIMENTO_ESPECIAL")) == 1:
        mask |= REC_AEE
    if any(parse_int(row.get(col)) == 1 for col in acess_cols):
        mask |= REC_ACESSIBILIDADE
    if (
        parse_int(row.get("IN_BIBLIOTECA")) == 1
        or parse_int(row.get("IN_BIBLIOTECA_SALA_LEITURA")) == 1
    ):
        mask |= REC_BIBLIOTECA
    if parse_int(row.get("IN_INTERNET_ALUNOS")) == 1:
        mask |= REC_INTERNET
    if parse_int(row.get("IN_QUADRA_ESPORTES")) == 1:
        mask |= REC_QUADRA
    if parse_int(row.get("IN_ALIMENTACAO")) == 1:
        mask |= REC_ALIMENTACAO
    if parse_int(row.get("IN_PROF_PSICOLOGO")) == 1:
        mask |= REC_PSICOLOGO
    if parse_int(row.get("IN_PROF_ASSIST_SOCIAL")) == 1:
        mask |= REC_ASSIST_SOCIAL
    if parse_int(row.get("IN_PROF_TRAD_LIBRAS")) == 1:
        mask |= REC_LIBRAS
    if parse_int(row.get("IN_PROF_REVISOR_BRAILLE")) == 1:
        mask |= REC_BRAILLE
    return mask


def compile_escolas_shards_from_rows(
    censo_rows: Iterable[dict[str, Any]],
    *,
    ideb_by_school: dict[int, list[float | None]] | None = None,
    ano_censo: int = 2024,
    ano_ideb: int = 2025,
    release_tag: str = DEFAULT_ESCOLAS_RELEASE_TAG,
    generated_at: str | None = None,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Particiona escolas ativas por UF a partir de linhas do Censo Escolar + IDEB."""
    ideb_lookup = ideb_by_school or {}
    ts = generated_at or datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    per_uf_raw: dict[str, list[dict[str, Any]]] = defaultdict(list)
    acess_cols: tuple[str, ...] | None = None

    for row in censo_rows:
        if acess_cols is None:
            acess_cols = tuple(
                k
                for k in row
                if k.startswith("IN_ACESSIBILIDADE_") and k not in _SKIP_ACESSIBILIDADE
            )
        if str(row.get("TP_SITUACAO_FUNCIONAMENTO") or "").strip() != "1":
            continue
        uf = str(row.get("SG_UF") or "").strip().upper()
        if len(uf) != 2 or not uf.isalpha():
            continue
        co_ent = parse_int(row.get("CO_ENTIDADE"))
        if co_ent <= 0:
            continue
        nome = " ".join(str(row.get("NO_ENTIDADE") or "").strip().split())
        if not nome:
            continue
        mun = " ".join(str(row.get("NO_MUNICIPIO") or "").strip().split()) or uf
        bairro = " ".join(str(row.get("NO_BAIRRO") or "").strip().split())
        tp_dep = parse_int(row.get("TP_DEPENDENCIA")) or 4
        tp_loc = parse_int(row.get("TP_LOCALIZACAO")) or 1
        qt_mat_bas = max(0, parse_int(row.get("QT_MAT_BAS")))
        etapas_mask = encode_etapas_mask(row)
        rec_mask = encode_recursos_mask(row, acess_cols)

        per_uf_raw[uf].append(
            {
                "co_entidade": co_ent,
                "nome": nome,
                "mun": mun,
                "bairro": bairro,
                "tp_dep": tp_dep,
                "tp_loc": tp_loc,
                "etapas": etapas_mask,
                "recursos": rec_mask,
                "qt_mat_bas": qt_mat_bas,
                "ideb": ideb_lookup.get(co_ent),
            }
        )

    shards: dict[str, dict[str, Any]] = {}
    uf_meta_entries: dict[str, dict[str, Any]] = {}
    total_escolas_all = 0

    for uf in sorted(per_uf_raw):
        mun_tbl = _StrTable()
        bairro_tbl = _StrTable()
        records: list[list[Any]] = []
        com_ideb = 0

        for item in per_uf_raw[uf]:
            mun_idx = mun_tbl.intern(item["mun"])
            bairro_idx = bairro_tbl.intern(item["bairro"]) if item["bairro"] else -1
            ideb_vec = item["ideb"]
            if ideb_vec is not None:
                com_ideb += 1
            records.append(
                [
                    item["co_entidade"],
                    item["nome"],
                    mun_idx,
                    bairro_idx,
                    item["tp_dep"],
                    item["tp_loc"],
                    item["etapas"],
                    item["recursos"],
                    item["qt_mat_bas"],
                    ideb_vec,
                ]
            )

        records.sort(key=lambda r: (r[2], r[1], r[0]))
        shard_obj: dict[str, Any] = {
            "schema_version": ESCOLAS_SCHEMA_VERSION,
            "uf": uf,
            "ano_censo": ano_censo,
            "ano_ideb": ano_ideb,
            "generated_at": ts,
            "fonte": f"INEP - Censo Escolar {ano_censo} e IDEB {ano_ideb} (Escolas)",
            "tables": {
                "municipios": mun_tbl.items,
                "bairros": bairro_tbl.items,
            },
            "escolas": records,
        }
        shards[uf] = shard_obj
        total_escolas_all += len(records)
        uf_meta_entries[uf] = {
            "uf": uf,
            "filename": f"escolas-{uf}.json.gz",
            "total_escolas": len(records),
            "escolas_com_ideb": com_ideb,
        }

    manifest_stub: dict[str, Any] = {
        "schema_version": ESCOLAS_SCHEMA_VERSION,
        "generated_at": ts,
        "release_tag": release_tag,
        "ano_censo": ano_censo,
        "ano_ideb": ano_ideb,
        "total_escolas": total_escolas_all,
        "total_ufs": len(shards),
        "fonte": (
            f"INEP - Microdados do Censo Escolar {ano_censo} e "
            f"Resultados IDEB {ano_ideb} por Escola"
        ),
        "ufs": uf_meta_entries,
    }
    return shards, manifest_stub


def write_escolas_shards_and_manifest(
    shards: dict[str, dict[str, Any]],
    manifest_stub: dict[str, Any],
    *,
    output_dir: Path,
    package_manifest_path: Path | None = None,
) -> dict[str, Any]:
    """Serializa shards gzip-9 determinísticos (mtime=0) e grava manifestos com SHA-256."""
    output_dir.mkdir(parents=True, exist_ok=True)
    final_ufs: dict[str, dict[str, Any]] = {}

    for uf, shard_obj in sorted(shards.items()):
        filename = f"escolas-{uf}.json.gz"
        out_path = output_dir / filename
        raw_json = json.dumps(shard_obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        gz_bytes = gzip.compress(raw_json, compresslevel=9, mtime=0)
        out_path.write_bytes(gz_bytes)
        entry_meta = dict(manifest_stub["ufs"][uf])
        entry_meta["filename"] = filename
        entry_meta["sha256"] = compute_sha256(out_path)
        entry_meta["size_bytes"] = len(gz_bytes)
        final_ufs[uf] = entry_meta

    final_manifest = dict(manifest_stub)
    final_manifest["ufs"] = final_ufs
    write_manifest(output_dir / "escolas-manifest.json", final_manifest)
    if package_manifest_path is not None:
        write_manifest(package_manifest_path, final_manifest)
    return final_manifest


def compile_escolas_from_cache(
    *,
    cache_dir: Path,
    output_dir: Path,
    package_manifest_path: Path | None = Path(
        "src/estudante_br/data/catalogs/escolas-manifest.json"
    ),
    release_tag: str = DEFAULT_ESCOLAS_RELEASE_TAG,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Baixa/reaproveita Censo 2024 + IDEB 2025 e compila todos os 27 shards estaduais."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    sources = {
        "censo_2024.zip": CENSO_2024_URL,
        "ideb_ai_2025.zip": IDEB_AI_2025_URL,
        "ideb_af_2025.zip": IDEB_AF_2025_URL,
        "ideb_em_2025.zip": IDEB_EM_2025_URL,
    }
    paths: dict[str, Path] = {}
    for fname, url in sources.items():
        p = cache_dir / fname
        if not p.exists() or p.stat().st_size == 0:
            download_with_retries(url, p)
        paths[fname] = p

    ai_xlsx = extract_xlsx_from_zip(paths["ideb_ai_2025.zip"], cache_dir, "ideb_ai_2025.xlsx")
    af_xlsx = extract_xlsx_from_zip(paths["ideb_af_2025.zip"], cache_dir, "ideb_af_2025.xlsx")
    em_xlsx = extract_xlsx_from_zip(paths["ideb_em_2025.zip"], cache_dir, "ideb_em_2025.xlsx")

    ai_map = parse_ideb_xlsx(ai_xlsx)
    af_map = parse_ideb_xlsx(af_xlsx)
    em_map = parse_ideb_xlsx(em_xlsx)
    ideb_merged = merge_ideb_maps(ai_map, af_map, em_map)

    with zipfile.ZipFile(paths["censo_2024.zip"]) as zf:
        member = next(
            (n for n in zf.namelist() if "microdados_ed_basica" in n and n.endswith(".csv")),
            None,
        )
        if member is None:
            raise FileNotFoundError("microdados_ed_basica_*.csv não encontrado no ZIP.")
        with zf.open(member) as fh:
            reader = csv.DictReader(io.TextIOWrapper(fh, encoding="latin-1"), delimiter=";")
            shards, manifest_stub = compile_escolas_shards_from_rows(
                reader,
                ideb_by_school=ideb_merged,
                ano_censo=2024,
                ano_ideb=2025,
                release_tag=release_tag,
                generated_at=generated_at,
            )

    return write_escolas_shards_and_manifest(
        shards,
        manifest_stub,
        output_dir=output_dir,
        package_manifest_path=package_manifest_path,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compila os 27 shards UF de Escolas Básicas (Censo 2024 + IDEB 2025)."
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=Path("/tmp/wave4_probe"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("/tmp/escolas_dist_v04"),
    )
    parser.add_argument(
        "--package-manifest",
        type=Path,
        default=Path("src/estudante_br/data/catalogs/escolas-manifest.json"),
    )
    parser.add_argument(
        "--release-tag",
        type=str,
        default=DEFAULT_ESCOLAS_RELEASE_TAG,
    )
    parser.add_argument(
        "--generated-at",
        type=str,
        default=None,
    )
    args = parser.parse_args(argv)

    manifest = compile_escolas_from_cache(
        cache_dir=args.cache_dir,
        output_dir=args.output_dir,
        package_manifest_path=args.package_manifest,
        release_tag=args.release_tag,
        generated_at=args.generated_at,
    )
    max_uf = max(manifest["ufs"].values(), key=lambda u: int(u["size_bytes"]))
    print(
        f"Escolas compiladas: {manifest['total_escolas']:,} escolas ativas em "
        f"{manifest['total_ufs']} UFs | maior shard: {max_uf['filename']} "
        f"({max_uf['size_bytes']:,} bytes)"
    )
    return 0


__all__ = [
    "CENSO_2024_URL",
    "DEFAULT_ESCOLAS_RELEASE_TAG",
    "ESCOLAS_SCHEMA_VERSION",
    "IDEB_AF_2025_URL",
    "IDEB_AI_2025_URL",
    "IDEB_EM_2025_URL",
    "compile_escolas_from_cache",
    "compile_escolas_shards_from_rows",
    "encode_etapas_mask",
    "encode_recursos_mask",
    "extract_xlsx_from_zip",
    "merge_ideb_maps",
    "parse_ideb_xlsx",
    "parse_optional_ideb",
    "write_escolas_shards_and_manifest",
]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
