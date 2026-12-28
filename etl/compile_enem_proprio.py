"""Compilador ETL puro Python 3.12 para processos ENEM fora do SISU (enem-proprio-v1)."""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, NoReturn, TypeGuard
from urllib.parse import urlsplit

from estudante_br.core.snapshot import (
    ENEM_PROPRIO_CATALOG_FILENAME,
    ENEM_PROPRIO_MANIFEST_FILENAME,
)
from etl.schema import assert_zero_copyright, assert_zero_pii

ENEM_PROPRIO_SCHEMA = "enem-proprio-v1"
DEFAULT_SEED_PATH = Path("etl/seeds/enem_proprio_seed.json")
MAX_ENEM_PROPRIO_GZIP_BYTES = 15_360  # 15 KiB

ALLOWED_STATUS_CATALOGO: frozenset[str] = frozenset({"ativo", "guia_extensivel"})
ALLOWED_MODALIDADES: frozenset[str] = frozenset(
    {
        "AC",
        "EP",
        "PPI",
        "PP",
        "I",
        "Q",
        "PCD",
        "TRANS",
        "SU",
        "SRVEBP",
        "SRVEBP_PPI",
    }
)
ALLOWED_GRANDES_AREAS: frozenset[str] = frozenset({"Biológicas", "Exatas", "Humanas"})

INSTITUICAO_FIELDS: tuple[str, ...] = (
    "id",
    "ies_sigla",
    "titulo",
    "banca",
    "uf",
    "status_catalogo",
    "vagas_total",
    "inscricoes_inicio",
    "inscricoes_fim",
    "taxa_inscricao_centavos",
    "edicoes_aceitas",
    "max_opcoes",
    "permite_ampla_concorrencia",
    "redacao_padronizada",
    "modalidades",
    "media_minima_geral_sem_pesos",
    "exige_redacao_positiva",
    "url_oficial",
    "notas_normativas",
    "modalidades_detalhes",
)

OFERTA_FIELDS: tuple[str, ...] = (
    "id",
    "inst_idx",
    "curso",
    "campus",
    "unidade",
    "turno",
    "grande_area",
    "peso_cn",
    "peso_ch",
    "peso_lc",
    "peso_mt",
    "peso_red",
    "min_cn",
    "min_ch",
    "min_lc",
    "min_mt",
    "min_red",
    "min_geral",
    "vagas_ref",
    "referencia_corte_ac",
)

_SEED_TOP_KEYS: frozenset[str] = frozenset({"meta", "instituicoes"})
_SEED_META_KEYS: frozenset[str] = frozenset({"schema_version", "generated_at", "fonte", "nota"})
_SEED_INST_KEYS: frozenset[str] = frozenset(
    {
        "id",
        "ies_sigla",
        "titulo",
        "banca",
        "uf",
        "status_catalogo",
        "vagas_total",
        "inscricoes_inicio",
        "inscricoes_fim",
        "taxa_inscricao_centavos",
        "edicoes_aceitas",
        "max_opcoes",
        "permite_ampla_concorrencia",
        "redacao_padronizada",
        "modalidades",
        "modalidades_detalhes",
        "media_minima_geral_sem_pesos",
        "exige_redacao_positiva",
        "url_oficial",
        "notas_normativas",
        "ofertas",
    }
)
_SEED_OFERTA_KEYS: frozenset[str] = frozenset(
    {
        "id",
        "curso",
        "campus",
        "unidade",
        "turno",
        "grande_area",
        "pesos",
        "minimos",
        "vagas_ref",
        "referencia_corte_ac",
    }
)
_PESO_KEYS: tuple[str, ...] = ("cn", "ch", "lc", "mt", "red")
_MINIMO_KEYS: tuple[str, ...] = ("cn", "ch", "lc", "mt", "red", "geral")


def _is_strict_int(value: Any) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_strict_number(value: Any) -> TypeGuard[int | float]:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _check_keys(obj: dict[str, Any], allowed: frozenset[str], context: str) -> None:
    extra = set(obj) - allowed
    if extra:
        raise ValueError(f"Chaves não permitidas em {context}: {sorted(extra)}.")
    missing = allowed - set(obj)
    if missing:
        raise ValueError(f"Chaves obrigatórias ausentes em {context}: {sorted(missing)}.")


def _require_non_empty_str(value: Any, context: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Texto obrigatório inválido ou vazio em {context}: {value!r}.")
    return value.strip()


def _validate_iso_date(value: Any, context: str) -> date:
    text = _require_non_empty_str(value, context)
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"Data ISO inválida em {context}: {value!r}.") from exc


def _reject_json_constant(token: str) -> NoReturn:
    raise ValueError(f"Constante JSON não permitida (NaN/Infinity): {token!r}.")


def _validate_iso_utc(value: Any, context: str) -> str:
    text = _require_non_empty_str(value, context)
    normalized = f"{text[:-1]}+00:00" if text.endswith("Z") else text
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError(f"Timestamp ISO-8601 inválido em {context}: {value!r}.") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"Timestamp em {context} deve incluir fuso UTC (ex.: 'Z'): {value!r}.")
    if parsed.utcoffset() != timedelta(0):
        raise ValueError(f"Timestamp em {context} deve estar em UTC (+00:00 ou Z): {value!r}.")
    return text


def _validate_score_opt(value: Any, context: str) -> int | float | None:
    if value is None:
        return None
    if not _is_strict_number(value) or not (0 <= value <= 1000):
        raise ValueError(f"Nota inválida (esperado 0..1000 ou null) em {context}: {value!r}.")
    return value


def validate_url_https(value: Any, context: str) -> str:
    """Valida URL oficial HTTPS estrita (sem credenciais, espaços ou caracteres de controle)."""
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"URL oficial inválida ou com espaços nas pontas em {context}: {value!r}.")
    if any(ord(ch) <= 0x20 or ord(ch) == 0x7F for ch in value):
        raise ValueError(f"URL oficial contém espaço ou caractere de controle em {context}.")
    parts = urlsplit(value)
    if parts.scheme != "https":
        raise ValueError(f"URL oficial deve usar https:// em {context}: {value!r}.")
    if not parts.hostname:
        raise ValueError(f"URL oficial sem hostname válido em {context}: {value!r}.")
    if parts.username is not None or parts.password is not None:
        raise ValueError(f"URL oficial não pode conter credenciais em {context}.")
    return value


def _intern(table: list[str], index: dict[str, int], value: str) -> int:
    clean = value.strip()
    if not clean or "\x00" in clean:
        raise ValueError(f"String inválida para interning: {value!r}.")
    existing = index.get(clean)
    if existing is not None:
        return existing
    idx = len(table)
    table.append(clean)
    index[clean] = idx
    return idx


def _compile_seed_dict(seed: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Valida seed de entrada e constrói payload compacto enem-proprio-v1 + sumário."""
    assert_zero_pii(seed, context="enem_proprio_seed")
    assert_zero_copyright(seed, context="enem_proprio_seed")
    _check_keys(seed, _SEED_TOP_KEYS, "enem_proprio_seed")

    meta = seed["meta"]
    if not isinstance(meta, dict):
        raise ValueError("Campo 'meta' deve ser um objeto JSON.")
    _check_keys(meta, _SEED_META_KEYS, "enem_proprio_seed.meta")
    schema_version = _require_non_empty_str(meta["schema_version"], "meta.schema_version")
    generated_at = _validate_iso_utc(meta["generated_at"], "meta.generated_at")
    fonte = _require_non_empty_str(meta["fonte"], "meta.fonte")
    nota = _require_non_empty_str(meta["nota"], "meta.nota")

    raw_insts = seed["instituicoes"]
    if not isinstance(raw_insts, list) or not raw_insts:
        raise ValueError("Campo 'instituicoes' deve ser uma lista não vazia.")

    strings: list[str] = []
    str_idx: dict[str, int] = {}
    instituicoes_rows: list[list[Any]] = []
    ofertas_rows: list[list[Any]] = []
    seen_inst_ids: set[str] = set()
    seen_oferta_ids: set[str] = set()
    total_ativas = 0

    for inst_pos, raw_inst in enumerate(raw_insts):
        ctx = f"instituicoes[{inst_pos}]"
        if not isinstance(raw_inst, dict):
            raise ValueError(f"{ctx} deve ser um objeto JSON.")
        _check_keys(raw_inst, _SEED_INST_KEYS, ctx)

        inst_id = _require_non_empty_str(raw_inst["id"], f"{ctx}.id")
        if inst_id in seen_inst_ids:
            raise ValueError(f"ID de instituição duplicado em {ctx}: {inst_id!r}.")
        seen_inst_ids.add(inst_id)

        ies_sigla = _require_non_empty_str(raw_inst["ies_sigla"], f"{ctx}.ies_sigla")
        titulo = _require_non_empty_str(raw_inst["titulo"], f"{ctx}.titulo")
        banca = _require_non_empty_str(raw_inst["banca"], f"{ctx}.banca")
        uf = _require_non_empty_str(raw_inst["uf"], f"{ctx}.uf").upper()
        if len(uf) != 2 or not uf.isascii() or not uf.isalpha():
            raise ValueError(f"UF inválida em {ctx}.uf: {raw_inst['uf']!r}.")

        status = _require_non_empty_str(raw_inst["status_catalogo"], f"{ctx}.status_catalogo")
        if status not in ALLOWED_STATUS_CATALOGO:
            raise ValueError(
                f"status_catalogo inválido em {ctx}: {status!r} "
                f"(permitidos: {sorted(ALLOWED_STATUS_CATALOGO)})."
            )
        is_active = status == "ativo"
        if is_active:
            total_ativas += 1

        vagas_total = raw_inst["vagas_total"]
        if vagas_total is None:
            if is_active:
                raise ValueError(f"{ctx}.vagas_total é obrigatório para instituição ativa.")
        elif not _is_strict_int(vagas_total) or vagas_total < 0:
            raise ValueError(f"{ctx}.vagas_total inválido: {vagas_total!r}.")

        inicio_raw = raw_inst["inscricoes_inicio"]
        fim_raw = raw_inst["inscricoes_fim"]
        inicio_date: date | None = None
        fim_date: date | None = None
        inicio_str: str | None = None
        fim_str: str | None = None
        if inicio_raw is not None:
            inicio_date = _validate_iso_date(inicio_raw, f"{ctx}.inscricoes_inicio")
            inicio_str = inicio_date.isoformat()
        elif is_active:
            raise ValueError(f"{ctx}.inscricoes_inicio é obrigatório para instituição ativa.")
        if fim_raw is not None:
            fim_date = _validate_iso_date(fim_raw, f"{ctx}.inscricoes_fim")
            fim_str = fim_date.isoformat()
        elif is_active:
            raise ValueError(f"{ctx}.inscricoes_fim é obrigatório para instituição ativa.")
        if inicio_date is not None and fim_date is not None and inicio_date > fim_date:
            raise ValueError(f"Janela de inscrição inválida em {ctx}: {inicio_str} > {fim_str}.")

        taxa = raw_inst["taxa_inscricao_centavos"]
        if taxa is None:
            if is_active:
                raise ValueError(
                    f"{ctx}.taxa_inscricao_centavos é obrigatório para instituição ativa."
                )
        elif not _is_strict_int(taxa) or taxa < 0:
            raise ValueError(f"{ctx}.taxa_inscricao_centavos inválido: {taxa!r}.")

        edicoes = raw_inst["edicoes_aceitas"]
        if not isinstance(edicoes, list):
            raise ValueError(f"{ctx}.edicoes_aceitas deve ser uma lista.")
        if is_active and not edicoes:
            raise ValueError(f"{ctx}.edicoes_aceitas não pode ser vazia para instituição ativa.")
        edicoes_clean: list[int] = []
        for yr in edicoes:
            if not _is_strict_int(yr) or not (2000 <= yr <= 2100):
                raise ValueError(f"Ano inválido em {ctx}.edicoes_aceitas: {yr!r}.")
            if yr in edicoes_clean:
                raise ValueError(f"Ano duplicado em {ctx}.edicoes_aceitas: {yr}.")
            edicoes_clean.append(yr)

        max_opcoes = raw_inst["max_opcoes"]
        if max_opcoes is None:
            if is_active:
                raise ValueError(f"{ctx}.max_opcoes é obrigatório para instituição ativa.")
        elif not _is_strict_int(max_opcoes) or max_opcoes < 1:
            raise ValueError(f"{ctx}.max_opcoes inválido: {max_opcoes!r}.")

        permite_ac = raw_inst["permite_ampla_concorrencia"]
        if not isinstance(permite_ac, bool):
            raise ValueError(f"{ctx}.permite_ampla_concorrencia deve ser bool.")
        red_pad = raw_inst["redacao_padronizada"]
        if not isinstance(red_pad, bool):
            raise ValueError(f"{ctx}.redacao_padronizada deve ser bool.")
        exige_red_pos = raw_inst["exige_redacao_positiva"]
        if not isinstance(exige_red_pos, bool):
            raise ValueError(f"{ctx}.exige_redacao_positiva deve ser bool.")

        modalidades_raw = raw_inst["modalidades"]
        if not isinstance(modalidades_raw, list):
            raise ValueError(f"{ctx}.modalidades deve ser uma lista.")
        if is_active and not modalidades_raw:
            raise ValueError(f"{ctx}.modalidades não pode ser vazia para instituição ativa.")
        modalidades_clean: list[str] = []
        for mod in modalidades_raw:
            mod_str = _require_non_empty_str(mod, f"{ctx}.modalidades")
            if mod_str not in ALLOWED_MODALIDADES:
                raise ValueError(
                    f"Modalidade inválida em {ctx}: {mod_str!r} "
                    f"(permitidas: {sorted(ALLOWED_MODALIDADES)})."
                )
            if mod_str in modalidades_clean:
                raise ValueError(f"Modalidade duplicada em {ctx}: {mod_str!r}.")
            modalidades_clean.append(mod_str)

        if not permite_ac and any(m in {"AC", "SU"} for m in modalidades_clean):
            raise ValueError(
                f"{ctx}: permite_ampla_concorrencia=False incompatível com "
                f"modalidades {modalidades_clean!r}."
            )

        mod_detalhes_raw = raw_inst["modalidades_detalhes"]
        if not isinstance(mod_detalhes_raw, dict):
            raise ValueError(f"{ctx}.modalidades_detalhes deve ser um objeto JSON.")
        if is_active and not mod_detalhes_raw:
            raise ValueError(
                f"{ctx}.modalidades_detalhes não pode ser vazio para instituição ativa."
            )
        for m_key in mod_detalhes_raw:
            if m_key not in modalidades_clean:
                raise ValueError(
                    f"{ctx}.modalidades_detalhes contém modalidade ausente em modalidades: "
                    f"{m_key!r}."
                )
        mod_detalhes_pairs: list[list[int]] = []
        for m_key in [m for m in modalidades_clean if m in mod_detalhes_raw]:
            desc_str = _require_non_empty_str(
                mod_detalhes_raw[m_key], f"{ctx}.modalidades_detalhes[{m_key!r}]"
            )
            mod_detalhes_pairs.append(
                [_intern(strings, str_idx, m_key), _intern(strings, str_idx, desc_str)]
            )

        media_min = _validate_score_opt(
            raw_inst["media_minima_geral_sem_pesos"],
            f"{ctx}.media_minima_geral_sem_pesos",
        )
        url_oficial = validate_url_https(raw_inst["url_oficial"], f"{ctx}.url_oficial")
        notas_norm = _require_non_empty_str(raw_inst["notas_normativas"], f"{ctx}.notas_normativas")

        instituicoes_rows.append(
            [
                _intern(strings, str_idx, inst_id),
                _intern(strings, str_idx, ies_sigla),
                _intern(strings, str_idx, titulo),
                _intern(strings, str_idx, banca),
                _intern(strings, str_idx, uf),
                _intern(strings, str_idx, status),
                vagas_total,
                _intern(strings, str_idx, inicio_str) if inicio_str is not None else None,
                _intern(strings, str_idx, fim_str) if fim_str is not None else None,
                taxa,
                edicoes_clean,
                max_opcoes,
                permite_ac,
                red_pad,
                [_intern(strings, str_idx, m) for m in modalidades_clean],
                media_min,
                exige_red_pos,
                _intern(strings, str_idx, url_oficial),
                _intern(strings, str_idx, notas_norm),
                mod_detalhes_pairs,
            ]
        )

        raw_ofertas = raw_inst["ofertas"]
        if not isinstance(raw_ofertas, list):
            raise ValueError(f"{ctx}.ofertas deve ser uma lista.")
        if status == "guia_extensivel" and raw_ofertas:
            raise ValueError(
                f"Instituição '{inst_id}' com status 'guia_extensivel' não pode ter ofertas "
                f"(encontradas: {len(raw_ofertas)})."
            )

        for o_pos, raw_of in enumerate(raw_ofertas):
            o_ctx = f"{ctx}.ofertas[{o_pos}]"
            if not isinstance(raw_of, dict):
                raise ValueError(f"{o_ctx} deve ser um objeto JSON.")
            _check_keys(raw_of, _SEED_OFERTA_KEYS, o_ctx)

            of_id = _require_non_empty_str(raw_of["id"], f"{o_ctx}.id")
            if of_id in seen_oferta_ids:
                raise ValueError(f"ID de oferta duplicado em {o_ctx}: {of_id!r}.")
            seen_oferta_ids.add(of_id)

            curso = _require_non_empty_str(raw_of["curso"], f"{o_ctx}.curso")
            campus = _require_non_empty_str(raw_of["campus"], f"{o_ctx}.campus")
            unidade_raw = raw_of["unidade"]
            unidade_idx = (
                _intern(strings, str_idx, _require_non_empty_str(unidade_raw, f"{o_ctx}.unidade"))
                if unidade_raw is not None
                else None
            )
            turno = _require_non_empty_str(raw_of["turno"], f"{o_ctx}.turno")
            grande_area = _require_non_empty_str(raw_of["grande_area"], f"{o_ctx}.grande_area")
            if grande_area not in ALLOWED_GRANDES_AREAS:
                raise ValueError(
                    f"grande_area inválida em {o_ctx}: {grande_area!r} "
                    f"(permitidas: {sorted(ALLOWED_GRANDES_AREAS)})."
                )

            pesos = raw_of["pesos"]
            if not isinstance(pesos, dict):
                raise ValueError(f"{o_ctx}.pesos deve ser um objeto JSON.")
            _check_keys(pesos, frozenset(_PESO_KEYS), f"{o_ctx}.pesos")
            pesos_vals: list[int | float] = []
            for pk in _PESO_KEYS:
                pv = pesos[pk]
                if not _is_strict_number(pv) or pv <= 0:
                    raise ValueError(f"Peso inválido (deve ser > 0) em {o_ctx}.pesos.{pk}: {pv!r}.")
                pesos_vals.append(pv)

            minimos = raw_of["minimos"]
            if not isinstance(minimos, dict):
                raise ValueError(f"{o_ctx}.minimos deve ser um objeto JSON.")
            _check_keys(minimos, frozenset(_MINIMO_KEYS), f"{o_ctx}.minimos")
            min_vals = [
                _validate_score_opt(minimos[mk], f"{o_ctx}.minimos.{mk}") for mk in _MINIMO_KEYS
            ]

            vagas_ref = raw_of["vagas_ref"]
            if vagas_ref is not None and (not _is_strict_int(vagas_ref) or vagas_ref < 0):
                raise ValueError(f"{o_ctx}.vagas_ref inválido: {vagas_ref!r}.")

            ref_corte = _validate_score_opt(
                raw_of["referencia_corte_ac"], f"{o_ctx}.referencia_corte_ac"
            )

            ofertas_rows.append(
                [
                    _intern(strings, str_idx, of_id),
                    inst_pos,
                    _intern(strings, str_idx, curso),
                    _intern(strings, str_idx, campus),
                    unidade_idx,
                    _intern(strings, str_idx, turno),
                    _intern(strings, str_idx, grande_area),
                    *pesos_vals,
                    *min_vals,
                    vagas_ref,
                    ref_corte,
                ]
            )

    payload: dict[str, Any] = {
        "schema": ENEM_PROPRIO_SCHEMA,
        "schema_version": schema_version,
        "generated_at": generated_at,
        "fonte": fonte,
        "nota": nota,
        "instituicao_fields": list(INSTITUICAO_FIELDS),
        "oferta_fields": list(OFERTA_FIELDS),
        "strings": strings,
        "instituicoes": instituicoes_rows,
        "ofertas": ofertas_rows,
    }
    assert_zero_pii(payload, context=ENEM_PROPRIO_CATALOG_FILENAME)
    assert_zero_copyright(payload, context=ENEM_PROPRIO_CATALOG_FILENAME)

    meta_summary: dict[str, Any] = {
        "schema_version": schema_version,
        "schema": ENEM_PROPRIO_SCHEMA,
        "total_instituicoes": len(instituicoes_rows),
        "total_instituicoes_ativas": total_ativas,
        "total_ofertas": len(ofertas_rows),
        "unique_strings": len(strings),
        "fonte": fonte,
        "nota": nota,
        "generated_at": generated_at,
    }
    return payload, meta_summary


def compile_enem_proprio(
    input_json: Path,
    output_gz: Path,
    output_manifest: Path,
) -> dict[str, Any]:
    """Compila seed JSON curado em catálogo compacto enem-proprio-v1 (.json.gz) + manifesto."""
    raw_seed = json.loads(
        input_json.read_text(encoding="utf-8"),
        parse_constant=_reject_json_constant,
    )
    if not isinstance(raw_seed, dict):
        raise ValueError(f"Seed inválido (esperado objeto JSON): {input_json}")

    payload, meta_summary = _compile_seed_dict(raw_seed)
    raw_bytes = json.dumps(
        payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    gz_bytes = gzip.compress(raw_bytes, compresslevel=9, mtime=0)
    # Normaliza byte OS (RFC 1952, índice 9) para Unix (0x03) visando reprodutibilidade cross-OS.
    gz_bytes = gz_bytes[:9] + b"\x03" + gz_bytes[10:]
    if len(gz_bytes) >= MAX_ENEM_PROPRIO_GZIP_BYTES:
        raise ValueError(
            f"Catálogo enem-proprio excede orçamento de {MAX_ENEM_PROPRIO_GZIP_BYTES:,} bytes: "
            f"{len(gz_bytes):,} bytes."
        )

    output_gz.parent.mkdir(parents=True, exist_ok=True)
    output_gz.write_bytes(gz_bytes)

    manifest: dict[str, Any] = {
        "schema_version": meta_summary["schema_version"],
        "schema": meta_summary["schema"],
        "filename": output_gz.name,
        "sha256": hashlib.sha256(gz_bytes).hexdigest(),
        "size_bytes_gzip": len(gz_bytes),
        "size_bytes_raw": len(raw_bytes),
        "total_instituicoes": meta_summary["total_instituicoes"],
        "total_instituicoes_ativas": meta_summary["total_instituicoes_ativas"],
        "total_ofertas": meta_summary["total_ofertas"],
        "unique_strings": meta_summary["unique_strings"],
        "fonte": meta_summary["fonte"],
        "nota": meta_summary["nota"],
        "generated_at": meta_summary["generated_at"],
    }
    assert_zero_pii(manifest, context=ENEM_PROPRIO_MANIFEST_FILENAME)
    assert_zero_copyright(manifest, context=ENEM_PROPRIO_MANIFEST_FILENAME)
    output_manifest.parent.mkdir(parents=True, exist_ok=True)
    output_manifest.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return manifest


def _atomic_copy_bytes(src_path: Path, dst_path: Path) -> None:
    dst_path.parent.mkdir(parents=True, exist_ok=True)
    data = src_path.read_bytes()
    with tempfile.NamedTemporaryFile(dir=dst_path.parent, delete=False) as tmp_fh:
        tmp_fh.write(data)
        tmp_path = Path(tmp_fh.name)
    os.replace(tmp_path, dst_path)


def promote_artifacts(
    catalog_gz: Path,
    manifest_json: Path,
    *,
    root_dir: Path | None = None,
) -> tuple[list[Path], list[Path]]:
    """Copia catálogo e manifesto atomicamente para src/estudante_br/data/catalogs/ e web/data/."""
    if catalog_gz.name != ENEM_PROPRIO_CATALOG_FILENAME:
        raise ValueError(
            f"--promote exige nome canônico {ENEM_PROPRIO_CATALOG_FILENAME!r}, "
            f"recebido {catalog_gz.name!r}."
        )
    if manifest_json.name != ENEM_PROPRIO_MANIFEST_FILENAME:
        raise ValueError(
            f"--promote exige nome canônico {ENEM_PROPRIO_MANIFEST_FILENAME!r}, "
            f"recebido {manifest_json.name!r}."
        )
    root = root_dir or Path(__file__).resolve().parent.parent
    destinations = [
        root / "src" / "estudante_br" / "data" / "catalogs",
        root / "web" / "data",
    ]
    copied_gz: list[Path] = []
    copied_man: list[Path] = []
    for dest_dir in destinations:
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_gz = dest_dir / ENEM_PROPRIO_CATALOG_FILENAME
        dest_man = dest_dir / ENEM_PROPRIO_MANIFEST_FILENAME
        if catalog_gz.resolve() != dest_gz.resolve():
            _atomic_copy_bytes(catalog_gz, dest_gz)
        if manifest_json.resolve() != dest_man.resolve():
            _atomic_copy_bytes(manifest_json, dest_man)
        copied_gz.append(dest_gz)
        copied_man.append(dest_man)
    return copied_gz, copied_man


def main(argv: list[str] | None = None) -> int:
    """CLI do compilador ETL ENEM fora do SISU (enem-proprio-v1)."""
    parser = argparse.ArgumentParser(
        description="Compila seed JSON ENEM fora do SISU em enem-proprio-catalog.json.gz."
    )
    parser.add_argument("--input-json", type=Path, default=DEFAULT_SEED_PATH)
    parser.add_argument("--output-gz", type=Path, default=None)
    parser.add_argument("--output-manifest", type=Path, default=None)
    parser.add_argument(
        "--promote",
        action="store_true",
        help="Copia artefatos byte-a-byte para src/estudante_br/data/catalogs/ e web/data/.",
    )
    args = parser.parse_args(argv)

    if (
        args.promote
        and args.output_gz is not None
        and args.output_gz.name != ENEM_PROPRIO_CATALOG_FILENAME
    ):
        raise ValueError(
            f"--promote exige --output-gz com nome {ENEM_PROPRIO_CATALOG_FILENAME!r}, "
            f"recebido {args.output_gz.name!r}."
        )
    if (
        args.promote
        and args.output_manifest is not None
        and args.output_manifest.name != ENEM_PROPRIO_MANIFEST_FILENAME
    ):
        raise ValueError(
            f"--promote exige --output-manifest com nome {ENEM_PROPRIO_MANIFEST_FILENAME!r}, "
            f"recebido {args.output_manifest.name!r}."
        )

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        out_gz = args.output_gz or (
            tmp_dir / ENEM_PROPRIO_CATALOG_FILENAME
            if args.promote
            else Path("src/estudante_br/data/catalogs") / ENEM_PROPRIO_CATALOG_FILENAME
        )
        out_man = args.output_manifest or (
            tmp_dir / ENEM_PROPRIO_MANIFEST_FILENAME
            if args.promote
            else Path("src/estudante_br/data/catalogs") / ENEM_PROPRIO_MANIFEST_FILENAME
        )
        manifest = compile_enem_proprio(args.input_json, out_gz, out_man)
        if args.promote:
            promote_artifacts(out_gz, out_man)

    print(
        f"OK: {manifest['total_instituicoes']} instituições "
        f"({manifest['total_instituicoes_ativas']} ativas), "
        f"{manifest['total_ofertas']} ofertas, "
        f"{manifest['unique_strings']} strings únicas | "
        f"{manifest['size_bytes_gzip']:,} B gzip / {manifest['size_bytes_raw']:,} B raw | "
        f"sha256={manifest['sha256'][:12]}..."
    )
    return 0


__all__ = [
    "ALLOWED_GRANDES_AREAS",
    "ALLOWED_MODALIDADES",
    "ALLOWED_STATUS_CATALOGO",
    "DEFAULT_SEED_PATH",
    "ENEM_PROPRIO_CATALOG_FILENAME",
    "ENEM_PROPRIO_MANIFEST_FILENAME",
    "ENEM_PROPRIO_SCHEMA",
    "INSTITUICAO_FIELDS",
    "MAX_ENEM_PROPRIO_GZIP_BYTES",
    "OFERTA_FIELDS",
    "compile_enem_proprio",
    "main",
    "promote_artifacts",
    "validate_url_https",
]


if __name__ == "__main__":
    raise SystemExit(main())
