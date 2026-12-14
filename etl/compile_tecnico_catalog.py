"""Compilador ETL de cursos técnicos públicos (Censo Escolar/INEP + CNCT + ETEC/PNP)."""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import sys
import zipfile
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from etl.enrich_sisu_emec import download_with_retries
from etl.schema import compute_sha256, fold_text, parse_int, parse_pt_float, write_manifest

CENSO_2024_URL = "https://download.inep.gov.br/dados_abertos/microdados_censo_escolar_2024.zip"
TECNICO_SCHEMA_VERSION = "1.0"

# Bitmask de modalidades em suplemento_cursos_tecnicos
MOD_INTEGRADO = 1
MOD_CONCOMITANTE = 2
MOD_SUBSEQUENTE = 4
MOD_PROEJA = 8
MOD_NORMAL = 16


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


def classify_rede_tipo(tp_dependencia: int, uf: str, nome_escola: str) -> int:
    """Mapeia dependência + ETEC SP -> 0:federal, 1:etec, 2:estadual, 3:municipal."""
    if tp_dependencia == 1:
        return 0
    if tp_dependencia == 2:
        folded = fold_text(nome_escola)
        if uf.strip().upper() == "SP" and ("ETEC" in folded or "ESCOLA TECNICA ESTADUAL" in folded):
            return 1
        return 2
    return 3


def _load_cnct_lookup() -> tuple[
    dict[str, tuple[int, str]], dict[str, tuple[int, str]], dict[str, dict[str, Any]]
]:
    from estudante_br.core.params import load_cnct_eixos

    data = load_cnct_eixos()
    by_eixo = {fold_text(e.nome): (e.carga_horaria_padrao, e.conselho_padrao) for e in data.eixos}
    by_curso = {
        fold_text(c.curso): (c.carga_horaria_minima, c.conselho_classe)
        for c in data.cursos_destaque
    }
    etec_ref: dict[str, dict[str, Any]] = {}
    for ref in data.etec_demanda_referencia:
        key = fold_text(ref.curso.split("(", 1)[0])
        if key not in etec_ref:
            etec_ref[key] = {
                "periodo": ref.periodo_ref,
                "faixa": ref.demanda_referencia,
                "unidade_ref": ref.exemplo_unidade,
            }
    return by_eixo, by_curso, etec_ref


def parse_etec_demanda_csv(csv_path: Path) -> dict[str, dict[str, Any]]:
    """Lê CSV opcional de demanda ETEC (colunas: curso, demanda, periodo)."""
    out: dict[str, dict[str, Any]] = {}
    with csv_path.open("r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            curso = fold_text(str(row.get("curso") or ""))
            demanda = parse_pt_float(row.get("demanda"))
            periodo = str(row.get("periodo") or "").strip() or "ETEC"
            if not curso or demanda <= 0.0:
                continue
            cur = out.get(curso)
            if cur is None:
                out[curso] = {
                    "periodo": periodo,
                    "faixa": f"{demanda:.2f} cand/vaga",
                    "min": round(demanda, 2),
                    "max": round(demanda, 2),
                }
            else:
                cur["min"] = min(float(cur["min"]), round(demanda, 2))
                cur["max"] = max(float(cur["max"]), round(demanda, 2))
                cur["faixa"] = f"{cur['min']:.2f} a {cur['max']:.2f} cand/vaga"
    return out


def compile_tecnico_from_rows(
    rows: Iterable[dict[str, str]],
    *,
    ano_censo: int = 2024,
    fonte: str = "INEP Censo Escolar 2024 (Suplemento de Cursos Técnicos) + CNCT MEC",
    extra_etec_demanda: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compila ofertas públicas de Educação Profissional Técnica em JSON compacto."""
    by_eixo, by_curso, etec_ref = _load_cnct_lookup()
    if extra_etec_demanda:
        etec_ref.update(extra_etec_demanda)

    t_ufs = _StrTable()
    t_muns = _StrTable()
    t_escolas = _StrTable()
    t_eixos = _StrTable()
    t_cursos = _StrTable()
    t_conselhos = _StrTable()

    curso_conselho_map: dict[int, int] = {}
    packed_ofertas: list[list[Any]] = []
    escolas_set: set[int] = set()
    cursos_set: set[int] = set()

    for row in rows:
        tp_dep = parse_int(row.get("TP_DEPENDENCIA"))
        if tp_dep not in {1, 2, 3}:
            continue
        co_entidade = parse_int(row.get("CO_ENTIDADE"))
        if co_entidade <= 0:
            continue

        uf = str(row.get("SG_UF") or "").strip().upper()
        mun = str(row.get("NO_MUNICIPIO") or "")
        escola = str(row.get("NO_ENTIDADE") or "")
        eixo = str(row.get("NO_AREA_CURSO_PROFISSIONAL") or "")
        curso = str(row.get("NO_CURSO_EDUC_PROFISSIONAL") or "")
        co_curso_cnct = parse_int(row.get("CO_CURSO_EDUC_PROFISSIONAL"))
        qt_mat = parse_int(row.get("QT_MAT_CURSO_TEC"))

        mod_mask = 0
        if parse_int(row.get("QT_CURSO_TEC_CT")) > 0:
            mod_mask |= MOD_INTEGRADO
        if parse_int(row.get("QT_CURSO_TEC_CONC")) > 0:
            mod_mask |= MOD_CONCOMITANTE
        if parse_int(row.get("QT_CURSO_TEC_SUBS")) > 0:
            mod_mask |= MOD_SUBSEQUENTE
        if parse_int(row.get("QT_CURSO_TEC_EJA")) > 0:
            mod_mask |= MOD_PROEJA
        if parse_int(row.get("QT_CURSO_TEC_NM")) > 0:
            mod_mask |= MOD_NORMAL
        if mod_mask == 0:
            if parse_int(row.get("QT_MAT_CURSO_TEC_CT")) > 0:
                mod_mask |= MOD_INTEGRADO
            if parse_int(row.get("QT_MAT_CURSO_TEC_CONC")) > 0:
                mod_mask |= MOD_CONCOMITANTE
            if parse_int(row.get("QT_MAT_TEC_SUBS")) > 0:
                mod_mask |= MOD_SUBSEQUENTE
            if parse_int(row.get("QT_MAT_TEC_EJA")) > 0:
                mod_mask |= MOD_PROEJA
            if parse_int(row.get("QT_MAT_CURSO_TEC_NM")) > 0:
                mod_mask |= MOD_NORMAL

        rede_tipo = classify_rede_tipo(tp_dep, uf, escola)
        ch_def, cons_def = by_eixo.get(fold_text(eixo), (800, "Conforme edital / CNCT"))
        ch_min, conselho = by_curso.get(fold_text(curso), (ch_def, cons_def))

        uf_idx = t_ufs.intern(uf)
        mun_idx = t_muns.intern(mun)
        escola_idx = t_escolas.intern(escola)
        eixo_idx = t_eixos.intern(eixo)
        curso_idx = t_cursos.intern(curso)
        cons_idx = t_conselhos.intern(conselho)
        curso_conselho_map.setdefault(curso_idx, cons_idx)

        escolas_set.add(co_entidade)
        if co_curso_cnct > 0:
            cursos_set.add(co_curso_cnct)

        packed_ofertas.append(
            [
                co_entidade,
                escola_idx,
                rede_tipo,
                mun_idx,
                uf_idx,
                eixo_idx,
                co_curso_cnct,
                curso_idx,
                mod_mask,
                qt_mat,
                ch_min,
            ]
        )

    packed_ofertas.sort(
        key=lambda r: (r[2], -int(r[9]), t_ufs.items[r[4]], t_muns.items[r[3]], r[0])
    )
    curso_conselho = [curso_conselho_map.get(i, 0) for i in range(len(t_cursos.items))]

    return {
        "schema_version": TECNICO_SCHEMA_VERSION,
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ano_censo": ano_censo,
        "total_escolas_unicas": len(escolas_set),
        "total_cursos_cnct": len(cursos_set) or len(t_cursos.items),
        "fonte": fonte,
        "tables": {
            "ufs": t_ufs.items,
            "municipios": t_muns.items,
            "escolas": t_escolas.items,
            "eixos": t_eixos.items,
            "cursos": t_cursos.items,
            "conselhos": t_conselhos.items,
            "curso_conselho": curso_conselho,
        },
        "etec_demanda": etec_ref,
        "ofertas": packed_ofertas,
    }


def build_tecnico_manifest(catalog_path: Path, catalog: dict[str, Any]) -> dict[str, Any]:
    """Gera manifesto SHA-256 para tecnico-catalog.json.gz."""
    tables = catalog.get("tables", {})
    return {
        "schema_version": str(catalog.get("schema_version", TECNICO_SCHEMA_VERSION)),
        "generated_at": str(catalog.get("generated_at", "")),
        "filename": catalog_path.name,
        "sha256": compute_sha256(catalog_path),
        "size_bytes": catalog_path.stat().st_size,
        "total_ofertas": len(catalog.get("ofertas", [])),
        "total_escolas": int(catalog.get("total_escolas_unicas", len(tables.get("escolas", [])))),
        "total_cursos_cnct": int(catalog.get("total_cursos_cnct", len(tables.get("cursos", [])))),
        "total_ufs": len(tables.get("ufs", [])),
        "ano_censo": int(catalog.get("ano_censo", 2024)),
        "fonte": str(catalog.get("fonte", "")),
    }


def compile_tecnico_from_censo_zip(
    censo_zip: Path,
    *,
    etec_demanda_csv: Path | None = None,
) -> dict[str, Any]:
    """Lê suplemento_cursos_tecnicos_*.csv dentro do ZIP oficial do Censo Escolar."""
    extra_demanda = parse_etec_demanda_csv(etec_demanda_csv) if etec_demanda_csv else None
    with zipfile.ZipFile(censo_zip) as zf:
        member = next(
            (n for n in zf.namelist() if "suplemento_cursos_tecnicos" in n and n.endswith(".csv")),
            None,
        )
        if member is None:
            raise FileNotFoundError("suplemento_cursos_tecnicos_*.csv não encontrado no ZIP.")
        with zf.open(member) as fh:
            reader = csv.DictReader(io.TextIOWrapper(fh, encoding="latin-1"), delimiter=";")
            return compile_tecnico_from_rows(
                reader,
                ano_censo=2024,
                extra_etec_demanda=extra_demanda,
            )


def write_tecnico_catalog_and_manifest(
    catalog: dict[str, Any],
    catalog_path: Path,
    manifest_path: Path,
) -> dict[str, Any]:
    """Serializa tecnico-catalog.json.gz e grava manifesto SHA-256."""
    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(catalog, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    catalog_path.write_bytes(gzip.compress(raw, compresslevel=9))
    manifest = build_tecnico_manifest(catalog_path, catalog)
    write_manifest(manifest_path, manifest)
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compila catálogo Técnico/Rede Federal/CNCT.")
    parser.add_argument(
        "--censo-zip",
        type=Path,
        default=Path("/tmp/wave4_probe/censo_2024.zip"),
    )
    parser.add_argument("--etec-demanda-csv", type=Path, default=None)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("src/estudante_br/data/catalogs"),
    )
    args = parser.parse_args(argv)

    censo_zip = args.censo_zip
    if not censo_zip.exists():
        censo_zip = download_with_retries(CENSO_2024_URL, censo_zip)

    catalog = compile_tecnico_from_censo_zip(
        censo_zip,
        etec_demanda_csv=args.etec_demanda_csv,
    )
    if not catalog.get("ofertas"):
        print("ERRO: nenhuma oferta técnica encontrada.", file=sys.stderr)
        return 1

    cat_path = args.output_dir / "tecnico-catalog.json.gz"
    man_path = args.output_dir / "tecnico-manifest.json"
    manifest = write_tecnico_catalog_and_manifest(catalog, cat_path, man_path)
    print(
        f"Catálogo Técnico compilado: {manifest['total_ofertas']:,} ofertas públicas em "
        f"{manifest['total_escolas']:,} escolas ({manifest['total_ufs']} UFs, "
        f"{manifest['size_bytes']:,} bytes gzip, sha256={manifest['sha256'][:12]}...)"
    )
    return 0


__all__ = [
    "CENSO_2024_URL",
    "MOD_CONCOMITANTE",
    "MOD_INTEGRADO",
    "MOD_NORMAL",
    "MOD_PROEJA",
    "MOD_SUBSEQUENTE",
    "TECNICO_SCHEMA_VERSION",
    "build_tecnico_manifest",
    "classify_rede_tipo",
    "compile_tecnico_from_censo_zip",
    "compile_tecnico_from_rows",
    "parse_etec_demanda_csv",
    "write_tecnico_catalog_and_manifest",
]


if __name__ == "__main__":
    raise SystemExit(main())
