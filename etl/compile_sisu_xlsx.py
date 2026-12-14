"""Compilador ETL de planilhas oficiais do MEC (SISU 2024 e 2025) para catálogo compacto."""

from __future__ import annotations

import argparse
import gzip
import importlib
import json
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from etl.schema import (
    SCHEMA_VERSION,
    build_manifest,
    fold_text,
    normalize_modality_code,
    parse_int,
    parse_pt_float,
    write_manifest,
)

MIRROR_BASE = "https://raw.githubusercontent.com/maiakanegae/sisu-data/main/data/relatorios/"
DEFAULT_FILES: dict[str, str] = {
    "vagas_2024": "Portal_Sisu 2024_Vagas ofertadas.xlsx",
    "cortes_2024": "Portal Sisu_Sisu 2024_Inscrições e notas de corte.xlsx",
    "vagas_2025": "Portal_Sisu 2025_Vagas ofertadas.xlsx",
    "cortes_2025": "Portal Sisu_Sisu 2025_Inscrições e notas de corte.xlsx",
}


class _StringTable:
    """Tabela de interning para strings repetidas no catálogo compacto."""

    def __init__(self) -> None:
        self._index: dict[str, int] = {}
        self.items: list[str] = []

    def intern(self, value: str) -> int:
        cleaned = " ".join(value.strip().split())
        idx = self._index.get(cleaned)
        if idx is None:
            idx = len(self.items)
            self._index[cleaned] = idx
            self.items.append(cleaned)
        return idx


def download_official_xlsx_mirror(dest_dir: Path) -> dict[str, Path]:
    """Baixa as planilhas oficiais do MEC (espelho sem modificações) para dest_dir."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    ua = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36"
    )
    paths: dict[str, Path] = {}
    for key, fname in DEFAULT_FILES.items():
        target = dest_dir / fname
        if not target.exists() or target.stat().st_size == 0:
            url = MIRROR_BASE + quote(fname)
            req = urllib.request.Request(url, headers={"User-Agent": ua})
            with urllib.request.urlopen(req, timeout=120) as resp:
                target.write_bytes(resp.read())
        paths[key] = target
    return paths


def _iter_xlsx_rows(xlsx_path: Path) -> list[dict[str, Any]]:
    """Lê a segunda aba (dados) do XLSX indexada pelos nomes exatos das colunas."""
    openpyxl = importlib.import_module("openpyxl")
    wb = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    try:
        sheet = wb.worksheets[1]
        iterator = sheet.iter_rows(values_only=True)
        raw_header = next(iterator, None)
        if raw_header is None:
            return []
        headers = [str(col).strip() if col is not None else "" for col in raw_header]
        rows: list[dict[str, Any]] = []
        for raw_row in iterator:
            if not any(cell is not None for cell in raw_row):
                continue
            row_dict = dict(zip(headers, raw_row, strict=False))
            rows.append(row_dict)
        return rows
    finally:
        wb.close()


def _offer_key(row: dict[str, Any]) -> tuple[int, int, str, str, str]:
    return (
        parse_int(row.get("CO_IES")),
        parse_int(row.get("CO_IES_CURSO")),
        fold_text(str(row.get("NO_CAMPUS") or "")),
        fold_text(str(row.get("DS_GRAU") or "")),
        fold_text(str(row.get("DS_TURNO") or "")),
    )


def _offer_fallback_key(row: dict[str, Any]) -> tuple[int, int, str, str]:
    return (
        parse_int(row.get("CO_IES")),
        parse_int(row.get("CO_IES_CURSO")),
        fold_text(str(row.get("DS_GRAU") or "")),
        fold_text(str(row.get("DS_TURNO") or "")),
    )


def _extract_cutoffs(
    xlsx_path: Path,
    year_str: str,
) -> tuple[
    dict[tuple[int, int, str, str, str], dict[str, float]],
    dict[tuple[int, int, str, str], dict[str, float]],
    dict[tuple[int, int, str, str, str], float],
]:
    """Extrai mapa de notas de corte (por código de modalidade) e maior bônus por oferta."""
    exact_map: dict[tuple[int, int, str, str, str], dict[str, float]] = {}
    fallback_map: dict[tuple[int, int, str, str], dict[str, float]] = {}
    bonus_map: dict[tuple[int, int, str, str, str], float] = {}

    for row in _iter_xlsx_rows(xlsx_path):
        co_ies = parse_int(row.get("CO_IES"))
        co_curso = parse_int(row.get("CO_IES_CURSO"))
        if co_ies <= 0 or co_curso <= 0:
            continue

        tp_mod = str(row.get("TP_MOD_CONCORRENCIA") or "")
        tp_cota = str(row.get("TIPO_CONCORRENCIA") or row.get("TP_COTA") or "")
        bonus = parse_pt_float(row.get("NU_PERCENTUAL_BONUS"))
        corte = parse_pt_float(row.get("NU_NOTACORTE"))
        mod_code = normalize_modality_code(
            tp_mod=tp_mod,
            tp_cota=tp_cota,
            bonus_perc=bonus,
            no_concorrencia=str(row.get("DS_MOD_CONCORRENCIA") or ""),
        )
        # Bônus regional oficial incide na Ampla Concorrência; unifica "B" -> "AC" para série
        corte_key = "AC" if mod_code == "B" else mod_code

        key = _offer_key(row)
        fb_key = _offer_fallback_key(row)
        if corte > 0.0:
            exact_map.setdefault(key, {})
            prev = exact_map[key].get(corte_key)
            if prev is None or corte > prev:
                exact_map[key][corte_key] = round(corte, 2)

            fallback_map.setdefault(fb_key, {})
            fb_prev = fallback_map[fb_key].get(corte_key)
            if fb_prev is None or corte > fb_prev:
                fallback_map[fb_key][corte_key] = round(corte, 2)

        if bonus > 0.0:
            bonus_map[key] = max(bonus_map.get(key, 0.0), round(bonus, 2))

    _ = year_str
    return exact_map, fallback_map, bonus_map


def build_compact_catalog_from_offers(
    offers_list: list[dict[str, Any]],
    edicoes_oferta: list[int],
    edicoes_corte: list[int],
    fonte: str,
) -> dict[str, Any]:
    """Empacota lista normalizada de ofertas no formato JSON compacto com string interning."""
    t_cursos = _StringTable()
    t_ies_sigla = _StringTable()
    t_ies_nome = _StringTable()
    t_campi = _StringTable()
    t_municipios = _StringTable()
    t_ufs = _StringTable()
    t_graus = _StringTable()
    t_turnos = _StringTable()
    t_mods = _StringTable()

    packed_ofertas: list[list[Any]] = []
    for item in offers_list:
        sigla_raw = str(item.get("ies_sigla") or "").strip()
        nome_raw = str(item.get("ies_nome") or "").strip()
        if not sigla_raw:
            sigla_raw = nome_raw[:24]
        ies_idx = t_ies_sigla.intern(sigla_raw)
        nome_idx = t_ies_nome.intern(nome_raw)
        # Garante sincronia 1:1 entre ies_sigla e ies_nome apenas guardando ambos nas tabelas;
        # caso siglas empatem, fallback simples preserva índice único de ies_sigla.
        _ = nome_idx

        curso_idx = t_cursos.intern(str(item["curso"]))
        campus_idx = t_campi.intern(str(item["campus"]))
        mun_idx = t_municipios.intern(str(item["municipio"]))
        uf_idx = t_ufs.intern(str(item["uf"]).upper())
        grau_idx = t_graus.intern(str(item["grau"]))
        turno_idx = t_turnos.intern(str(item["turno"]))

        packed_mods: list[list[Any]] = []
        for mod_code, mod_info in sorted(item["modalidades"].items()):
            mod_idx = t_mods.intern(mod_code)
            packed_mods.append(
                [
                    mod_idx,
                    int(mod_info["vagas"]),
                    round(float(mod_info["bonus"]), 2),
                    mod_info["cortes"],
                ]
            )

        packed_ofertas.append(
            [
                int(item["co_ies"]),
                int(item["co_curso"]),
                curso_idx,
                ies_idx,
                campus_idx,
                mun_idx,
                uf_idx,
                grau_idx,
                turno_idx,
                [round(float(x), 2) for x in item["pesos"]],
                [round(float(x), 2) for x in item["minimos"]],
                round(float(item["max_bonus"]), 2),
                packed_mods,
            ]
        )

    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "edicoes_oferta": edicoes_oferta,
        "edicoes_corte": edicoes_corte,
        "fonte": fonte,
        "tables": {
            "cursos": t_cursos.items,
            "ies_sigla": t_ies_sigla.items,
            "ies_nome": t_ies_nome.items,
            "campi": t_campi.items,
            "municipios": t_municipios.items,
            "ufs": t_ufs.items,
            "graus": t_graus.items,
            "turnos": t_turnos.items,
            "mod_codigos": t_mods.items,
        },
        "ofertas": packed_ofertas,
    }


def compile_mec_xlsx(
    vagas_2025: Path,
    cortes_2025: Path,
    cortes_2024: Path | None = None,
) -> dict[str, Any]:
    """Compila ofertas do SISU 2025 enriquecidas com cortes históricos 2024 e 2025."""
    cortes_25_exact, cortes_25_fb, bonus_25 = _extract_cutoffs(cortes_2025, "2025")
    if cortes_2024 is not None and cortes_2024.exists():
        cortes_24_exact, cortes_24_fb, _ = _extract_cutoffs(cortes_2024, "2024")
        edicoes_corte = [2024, 2025]
    else:
        cortes_24_exact, cortes_24_fb = {}, {}
        edicoes_corte = [2025]

    offers: dict[tuple[int, int, str, str, str], dict[str, Any]] = {}
    for row in _iter_xlsx_rows(vagas_2025):
        co_ies = parse_int(row.get("CO_IES"))
        co_curso = parse_int(row.get("CO_IES_CURSO"))
        if co_ies <= 0 or co_curso <= 0:
            continue

        key = _offer_key(row)
        fb_key = _offer_fallback_key(row)

        if key not in offers:
            pesos = [
                parse_pt_float(row.get("PESO_CIENCIAS_NATUREZA")),
                parse_pt_float(row.get("PESO_CIENCIAS_HUMANAS")),
                parse_pt_float(row.get("PESO_LINGUAGENS")),
                parse_pt_float(row.get("PESO_MATEMATICA")),
                parse_pt_float(row.get("PESO_REDACAO")),
            ]
            if sum(pesos) <= 0.0:
                pesos = [1.0, 1.0, 1.0, 1.0, 1.0]
            minimos = [
                parse_pt_float(row.get("NOTA_MINIMA_CIENCIAS_NATUREZA")),
                parse_pt_float(row.get("NOTA_MINIMA_CIENCIAS_HUMANAS")),
                parse_pt_float(row.get("NOTA_MINIMA_LINGUAGENS")),
                parse_pt_float(row.get("NOTA_MINIMA_MATEMATICA")),
                parse_pt_float(row.get("NOTA_MINIMA_REDACAO")),
                parse_pt_float(row.get("NU_MEDIA_MINIMA_ENEM")),
            ]
            offers[key] = {
                "co_ies": co_ies,
                "co_curso": co_curso,
                "curso": str(row.get("NO_CURSO") or ""),
                "ies_sigla": str(row.get("SG_IES") or ""),
                "ies_nome": str(row.get("NO_IES") or ""),
                "campus": str(row.get("NO_CAMPUS") or ""),
                "municipio": str(row.get("NO_MUNICIPIO_CAMPUS") or ""),
                "uf": str(row.get("SG_UF_CAMPUS") or ""),
                "grau": str(row.get("DS_GRAU") or ""),
                "turno": str(row.get("DS_TURNO") or ""),
                "pesos": pesos,
                "minimos": minimos,
                "max_bonus": bonus_25.get(key, 0.0),
                "fb_key": fb_key,
                "modalidades": {},
            }

        offer = offers[key]
        bonus = parse_pt_float(row.get("NU_PERCENTUAL_BONUS"))
        mod_code = normalize_modality_code(
            tp_mod=str(row.get("TP_MOD_CONCORRENCIA") or ""),
            tp_cota=str(row.get("TP_COTA") or ""),
            bonus_perc=bonus,
            no_concorrencia=str(row.get("DS_MOD_CONCORRENCIA") or ""),
        )
        vagas = parse_int(row.get("QT_VAGAS_OFERTADAS"))

        # Resolve corte de 2025 e 2024 para esta modalidade
        cortes_dict: dict[str, float] = {}
        corte_lookup = "AC" if mod_code == "B" else mod_code
        c25 = cortes_25_exact.get(key, {}).get(corte_lookup) or cortes_25_fb.get(fb_key, {}).get(
            corte_lookup
        )
        if c25 and c25 > 0.0:
            cortes_dict["2025"] = c25
        c24 = cortes_24_exact.get(key, {}).get(corte_lookup) or cortes_24_fb.get(fb_key, {}).get(
            corte_lookup
        )
        if c24 and c24 > 0.0:
            cortes_dict["2024"] = c24

        existing = offer["modalidades"].get(mod_code)
        if existing is None:
            offer["modalidades"][mod_code] = {
                "vagas": vagas,
                "bonus": max(bonus, offer["max_bonus"] if mod_code == "AC" else 0.0),
                "cortes": cortes_dict,
            }
        else:
            existing["vagas"] += vagas
            existing["bonus"] = max(existing["bonus"], bonus)
            existing["cortes"].update(cortes_dict)

        if bonus > offer["max_bonus"]:
            offer["max_bonus"] = round(bonus, 2)

    # Garante consistência da lista ies_nome mapeada pelo índice de ies_sigla
    sigla_to_nome: dict[str, str] = {}
    ordered_offers = sorted(
        offers.values(),
        key=lambda o: (str(o["uf"]), str(o["ies_sigla"]), str(o["curso"]), str(o["campus"])),
    )
    for o in ordered_offers:
        sig = str(o["ies_sigla"] or "").strip() or str(o["ies_nome"])[:24]
        sigla_to_nome.setdefault(sig, str(o["ies_nome"]).strip())

    catalog = build_compact_catalog_from_offers(
        ordered_offers,
        edicoes_oferta=[2025],
        edicoes_corte=edicoes_corte,
        fonte="MEC/SISU Planilhas Oficiais (Oferta 2025 + Cortes Historicos 2024/2025)",
    )
    # Alinha exatamente tables["ies_nome"] ao mesmo tamanho/ordem de tables["ies_sigla"]
    catalog["tables"]["ies_nome"] = [sigla_to_nome[s] for s in catalog["tables"]["ies_sigla"]]
    return catalog


def _extract_fixture_subset(full_catalog: dict[str, Any], limit: int = 50) -> dict[str, Any]:
    """Seleciona ~50 ofertas representativas do catálogo nacional para testes offline rápidos."""
    t = full_catalog["tables"]
    sigla_to_nome = dict(zip(t["ies_sigla"], t["ies_nome"], strict=True))

    selected: list[dict[str, Any]] = []
    seen_ids: set[tuple[int, int, int, int]] = set()

    def _unpack_and_add(row: list[Any]) -> None:
        ident = (int(row[0]), int(row[1]), int(row[4]), int(row[8]))
        if ident in seen_ids:
            return
        seen_ids.add(ident)
        mods_map: dict[str, dict[str, Any]] = {}
        for m_idx, vagas, bonus, cortes in row[12]:
            mods_map[t["mod_codigos"][m_idx]] = {
                "vagas": vagas,
                "bonus": bonus,
                "cortes": cortes,
            }
        sig = t["ies_sigla"][row[3]]
        selected.append(
            {
                "co_ies": row[0],
                "co_curso": row[1],
                "curso": t["cursos"][row[2]],
                "ies_sigla": sig,
                "ies_nome": sigla_to_nome[sig],
                "campus": t["campi"][row[4]],
                "municipio": t["municipios"][row[5]],
                "uf": t["ufs"][row[6]],
                "grau": t["graus"][row[7]],
                "turno": t["turnos"][row[8]],
                "pesos": row[9],
                "minimos": row[10],
                "max_bonus": row[11],
                "modalidades": mods_map,
            }
        )

    # Prioriza diversidade: bônus regional, licenciaturas, Medicina, Computação, Direito, Engenharia
    buckets: list[Callable[[list[Any]], bool]] = [
        lambda r: float(r[11]) > 0.0,
        lambda r: t["graus"][r[7]] == "Licenciatura" and max(r[10]) > 0.0,
        lambda r: "MEDICINA" in t["cursos"][r[2]],
        lambda r: "COMPUTACAO" in fold_text(t["cursos"][r[2]]) and len(set(r[9])) > 1,
        lambda r: "DIREITO" in t["cursos"][r[2]],
        lambda r: "ENGENHARIA" in t["cursos"][r[2]],
        lambda r: True,
    ]
    quotas_per_bucket = [6, 10, 8, 8, 6, 6, limit]

    for pred, cap in zip(buckets, quotas_per_bucket, strict=True):
        taken = 0
        for row in full_catalog["ofertas"]:
            if len(selected) >= limit:
                break
            if taken >= cap:
                break
            if pred(row):
                _unpack_and_add(row)
                taken += 1

    fixture = build_compact_catalog_from_offers(
        selected,
        edicoes_oferta=list(full_catalog["edicoes_oferta"]),
        edicoes_corte=list(full_catalog["edicoes_corte"]),
        fonte="Fixture amostral curada a partir do catalogo MEC SISU 2024-2025",
    )
    fixture["tables"]["ies_nome"] = [sigla_to_nome[s] for s in fixture["tables"]["ies_sigla"]]
    return fixture


def write_catalog_and_manifest(
    catalog: dict[str, Any],
    catalog_path: Path,
    manifest_path: Path,
) -> dict[str, Any]:
    """Serializa catálogo JSON compactado com gzip e grava manifesto SHA-256."""
    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(catalog, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    catalog_path.write_bytes(gzip.compress(raw, compresslevel=9))
    manifest = build_manifest(catalog_path, catalog)
    write_manifest(manifest_path, manifest)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compila planilhas XLSX do MEC/SISU.")
    parser.add_argument("--input-dir", type=Path, default=Path("etl/raw"))
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("src/estudante_br/data/catalogs"),
    )
    parser.add_argument("--download-mirror", action="store_true")
    parser.add_argument("--write-fixture", type=Path, default=None)
    args = parser.parse_args(argv)

    if args.download_mirror:
        paths = download_official_xlsx_mirror(args.input_dir)
    else:
        paths = {k: args.input_dir / v for k, v in DEFAULT_FILES.items()}

    catalog = compile_mec_xlsx(
        vagas_2025=paths["vagas_2025"],
        cortes_2025=paths["cortes_2025"],
        cortes_2024=paths.get("cortes_2024"),
    )
    cat_path = args.output_dir / "sisu-catalog.json.gz"
    man_path = args.output_dir / "manifest.json"
    manifest = write_catalog_and_manifest(catalog, cat_path, man_path)
    print(
        f"Catálogo compilado: {manifest['total_ofertas']} ofertas em {manifest['total_ufs']} UFs "
        f"({manifest['size_bytes']:,} bytes gzip, sha256={manifest['sha256'][:12]}...)"
    )

    if args.write_fixture is not None:
        fixture = _extract_fixture_subset(catalog, limit=50)
        fix_man = (
            args.write_fixture.parent / f"{args.write_fixture.name.split('.')[0]}_manifest.json"
        )
        if args.write_fixture.name == "sisu_sample.json.gz":
            fix_man = args.write_fixture.parent / "sisu_sample_manifest.json"
        fix_manifest = write_catalog_and_manifest(fixture, args.write_fixture, fix_man)
        print(
            f"Fixture gravada: {fix_manifest['total_ofertas']} ofertas "
            f"({fix_manifest['size_bytes']:,} bytes)"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
