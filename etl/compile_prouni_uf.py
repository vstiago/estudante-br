"""Compilador ETL MVP do ProUni (prouni-uf-v1): 27 shards por UF + manifesto SHA-256."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import math
import os
import sys
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ecobr_core.snapshots import read_regular_file_nofollow

from estudante_br.core.snapshot import _validate_prouni_simple_filename
from etl.emec_quality import (
    EmecCadastroEntry,
    EmecLookupQuery,
    QualityRecord,
    build_qualidade_meta,
    compute_emec_coverage,
    conciliar_chaves_emec,
    merge_triennial_quality,
)
from etl.schema import FORBIDDEN_PII_KEYS, fold_text, parse_int, parse_pt_float
from etl.xlsx_reader import count_xlsx_sheets, iter_xlsx_dicts_any_sheet, iter_xlsx_rows

PROUNI_SCHEMA_ID = "prouni-uf-v1"
PROUNI_SCHEMA_VERSION = "1.0"
PROUNI_MANIFEST_FILENAME = "prouni-manifest.json"
MAX_PROUNI_SHARD_BYTES = 1_048_576
PROUNI_SHARD_WARN_RATIO = 0.90
PROUNI_EAD_SPLIT_THRESHOLD_BYTES = 921_600  # 900 KiB
MIN_PROUNI_CUTOFF = 450.0
MAX_PROUNI_CUTOFF = 1000.0
MAX_PROUNI_INPUT_CSV_BYTES = 256 * 1024 * 1024
MAX_PROUNI_CSV_FIELD_SIZE = 1_048_576

LAI_REQUIRED_COLUMNS: frozenset[str] = frozenset(
    {
        "ANO",
        "SEMESTRE",
        "CO_IES",
        "NO_IES",
        "SG_IES",
        "CO_CURSO",
        "NO_CURSO",
        "DS_GRAU",
        "CO_LOCAL_OFERTA",
        "NO_LOCAL_OFERTA",
        "CO_MUNICIPIO_IBGE",
        "NO_MUNICIPIO",
        "SG_UF",
        "DS_TURNO",
        "DS_MODALIDADE_ENSINO",
        "TP_BOLSA",
        "DS_MODALIDADE_CONCORRENCIA",
        "QT_BOLSAS_OFERTADAS",
        "NU_NOTA_CORTE_CHAMADA_1",
    }
)
LAI_OPTIONAL_COLUMNS: frozenset[str] = frozenset(
    {
        "QT_BOLSAS_OCUPADAS",
        "NU_NOTA_CORTE_CHAMADA_2",
        "NU_NOTA_CORTE_LISTA_ESPERA",
        "IN_PROCESSO_SELETIVO_PROPRIO",
    }
)

ALL_BR_UFS: tuple[str, ...] = (
    "AC",
    "AL",
    "AP",
    "AM",
    "BA",
    "CE",
    "DF",
    "ES",
    "GO",
    "MA",
    "MT",
    "MS",
    "MG",
    "PA",
    "PB",
    "PR",
    "PE",
    "PI",
    "RJ",
    "RN",
    "RS",
    "RO",
    "RR",
    "SC",
    "SP",
    "SE",
    "TO",
)

# Reutiliza diretamente FORBIDDEN_PII_KEYS de etl/schema.py (inclui PDA_PROUNI após #151).
_PROUNI_BLOCKED_PII_HEADERS: frozenset[str] = frozenset(
    k.strip().upper() for k in FORBIDDEN_PII_KEYS
)


class _StringInterner:
    def __init__(self) -> None:
        self._items: list[str] = []
        self._index: dict[str, int] = {}

    def intern(self, value: str) -> int:
        if value not in self._index:
            self._index[value] = len(self._items)
            self._items.append(value)
        return self._index[value]

    @property
    def values(self) -> list[str]:
        return list(self._items)


@dataclass(frozen=True, slots=True)
class RawProuniOfferRow:
    """Linha agregada normalizada de uma oferta ProUni (Zero-PII na origem)."""

    edicao: str
    co_ies: int
    no_ies: str
    sg_ies: str
    co_curso: int | None
    no_curso: str
    ds_grau: str
    no_local_oferta: str
    co_municipio_ibge: int | None
    no_municipio: str
    sg_uf: str
    ds_turno: str
    ds_modalidade_ensino: str
    tipo_bolsa: str
    modalidade_concorrencia: str
    bolsas_ofertadas: int
    bolsas_ocupadas: int | None
    corte_chamada_1: float | None
    corte_chamada_2: float | None
    corte_lista_espera: float | None
    sel_proprio: int | None


def _assert_headers_zero_pii(headers: Iterable[str], context: str) -> None:
    for h in headers:
        norm = str(h).strip().upper()
        if norm in _PROUNI_BLOCKED_PII_HEADERS:
            raise ValueError(f"Violação Zero-PII em {context}: coluna proibida {h!r}.")


def _atomic_write_bytes(dest: Path, data: bytes) -> None:
    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=dest.parent,
            prefix=f".{dest.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_path = Path(tmp_file.name)
            tmp_file.write(data)
            tmp_file.flush()
        os.replace(tmp_path, dest)
        tmp_path = None
    finally:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)


def normalize_tipo_bolsa(raw: str | None) -> str:
    text = (raw or "").strip().upper()
    if text in {"I", "INTEGRAL", "100", "100%"}:
        return "I"
    if text in {"P", "PARCIAL", "50", "50%"}:
        return "P"
    raise ValueError(f"TP_BOLSA inválido: {raw!r}.")


def normalize_ensino(raw: str | None) -> str:
    text = fold_text(raw or "")
    if text == "PRESENCIAL":
        return "Presencial"
    if text in {"SEMIPRESENCIAL", "SEMI-PRESENCIAL", "SEMI PRESENCIAL", "HIBRIDO"}:
        return "Semipresencial"
    if text in {"EAD", "A DISTANCIA", "EDUCACAO A DISTANCIA", "CURSO A DISTANCIA"}:
        return "EaD"
    raise ValueError(f"DS_MODALIDADE_ENSINO inválida: {raw!r}.")


def normalize_modalidade_concorrencia(raw: str | None) -> str:
    text = fold_text(raw or "")
    if text in {"AC", "AMPLA", "AMPLA CONCORRENCIA"}:
        return "AC"
    if text in {"PPI", "PRETO", "PARDO", "INDIGENA", "COTAS PPI"}:
        return "PPI"
    if text in {"PCD", "DEFICIENCIA", "PESSOA COM DEFICIENCIA", "COTAS PCD"}:
        return "PCD"
    raise ValueError(f"DS_MODALIDADE_CONCORRENCIA inválida: {raw!r}.")


def parse_prouni_cutoff(raw: str | None, *, context: str) -> float | None:
    """Converte corte ENEM em float [450.00, 1000.00] ou None (nunca converte vazio em 0)."""
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text.upper() in {"-", "--", "NULL", "NONE", "NA", "N/A", "SC"}:
        return None
    val = parse_pt_float(text)
    if not math.isfinite(val) or not (MIN_PROUNI_CUTOFF <= val <= MAX_PROUNI_CUTOFF):
        raise ValueError(
            f"Corte fora do piso legal [{MIN_PROUNI_CUTOFF:.2f}, {MAX_PROUNI_CUTOFF:.2f}] "
            f"em {context}: {raw!r} -> {val}."
        )
    return round(val, 2)


def _parse_optional_int(raw: str | None) -> int | None:
    if raw is None:
        return None
    text = str(raw).strip()
    if not text or text.upper() in {"-", "--", "NULL", "NONE", "NA", "N/A"}:
        return None
    return parse_int(text)


def _parse_optional_bool01(raw: str | None) -> int | None:
    if raw is None:
        return None
    text = str(raw).strip().upper()
    if not text or text in {"-", "NULL", "NONE", "NA", "N/A"}:
        return None
    if text in {"1", "S", "SIM", "TRUE", "Y"}:
        return 1
    if text in {"0", "N", "NAO", "NÃO", "FALSE"}:
        return 0
    raise ValueError(f"IN_PROCESSO_SELETIVO_PROPRIO inválido: {raw!r}.")


def _row_to_offer(row: dict[str, str | None], *, context: str) -> RawProuniOfferRow | None:
    norm = {str(k).strip().upper(): v for k, v in row.items() if k is not None}
    _assert_headers_zero_pii(norm.keys(), context)

    ano = parse_int(norm.get("ANO"))
    sem = parse_int(norm.get("SEMESTRE"))
    if ano < 2005 or sem not in {1, 2}:
        raise ValueError(f"ANO/SEMESTRE inválidos em {context}: ano={ano!r}, semestre={sem!r}.")
    edicao = f"{ano}-{sem}"

    uf = str(norm.get("SG_UF") or "").strip().upper()
    if uf not in ALL_BR_UFS:
        raise ValueError(f"SG_UF inválida em {context}: {uf!r}.")

    co_ies = parse_int(norm.get("CO_IES"))
    if co_ies <= 0:
        raise ValueError(f"CO_IES inválido em {context}: {norm.get('CO_IES')!r}.")
    co_curso_raw = _parse_optional_int(norm.get("CO_CURSO"))
    co_curso = co_curso_raw if (co_curso_raw is not None and co_curso_raw > 0) else None

    ofertadas = parse_int(norm.get("QT_BOLSAS_OFERTADAS"))
    if ofertadas < 0:
        raise ValueError(f"QT_BOLSAS_OFERTADAS negativa em {context}: {ofertadas}.")
    ocupadas = _parse_optional_int(norm.get("QT_BOLSAS_OCUPADAS"))
    if ocupadas is not None and not (0 <= ocupadas <= ofertadas):
        raise ValueError(
            f"QT_BOLSAS_OCUPADAS inválida em {context}: {ocupadas} (ofertadas={ofertadas})."
        )

    c1_raw = norm.get("NU_NOTA_CORTE_CHAMADA_1")
    c2_raw = norm.get("NU_NOTA_CORTE_CHAMADA_2")
    cl_raw = norm.get("NU_NOTA_CORTE_LISTA_ESPERA")
    ibge_raw = _parse_optional_int(norm.get("CO_MUNICIPIO_IBGE"))

    return RawProuniOfferRow(
        edicao=edicao,
        co_ies=co_ies,
        no_ies=" ".join(str(norm.get("NO_IES") or "").split()),
        sg_ies=" ".join(str(norm.get("SG_IES") or "").split()),
        co_curso=co_curso,
        no_curso=" ".join(str(norm.get("NO_CURSO") or "").split()),
        ds_grau=" ".join(str(norm.get("DS_GRAU") or "").split()),
        no_local_oferta=" ".join(str(norm.get("NO_LOCAL_OFERTA") or "").split()),
        co_municipio_ibge=ibge_raw if (ibge_raw is not None and ibge_raw > 0) else None,
        no_municipio=" ".join(str(norm.get("NO_MUNICIPIO") or "").split()),
        sg_uf=uf,
        ds_turno=" ".join(str(norm.get("DS_TURNO") or "").split()),
        ds_modalidade_ensino=normalize_ensino(norm.get("DS_MODALIDADE_ENSINO")),
        tipo_bolsa=normalize_tipo_bolsa(norm.get("TP_BOLSA")),
        modalidade_concorrencia=normalize_modalidade_concorrencia(
            norm.get("DS_MODALIDADE_CONCORRENCIA")
        ),
        bolsas_ofertadas=ofertadas,
        bolsas_ocupadas=ocupadas,
        corte_chamada_1=parse_prouni_cutoff(c1_raw, context=f"{context}.chamada_1"),
        corte_chamada_2=parse_prouni_cutoff(c2_raw, context=f"{context}.chamada_2"),
        corte_lista_espera=parse_prouni_cutoff(cl_raw, context=f"{context}.lista_espera"),
        sel_proprio=_parse_optional_bool01(norm.get("IN_PROCESSO_SELETIVO_PROPRIO")),
    )


def _detect_source_format(headers_upper: set[str], source_format: str) -> str:
    if source_format in {"mvp", "lai"}:
        return source_format
    if headers_upper & LAI_OPTIONAL_COLUMNS and headers_upper >= LAI_REQUIRED_COLUMNS:
        return "lai"
    return "mvp"


def load_prouni_input_rows(
    input_dir: Path,
    *,
    include_ead: bool = False,
    source_format: str = "auto",
) -> list[RawProuniOfferRow]:
    """Lê arquivos CSV/XLSX de --input-dir aplicando Zero-PII, nofollow e modo mvp/lai."""
    if source_format not in {"auto", "mvp", "lai"}:
        raise ValueError(f"source_format inválido: {source_format!r} (esperado auto|mvp|lai).")
    if not input_dir.exists() or not input_dir.is_dir():
        raise FileNotFoundError(f"Diretório de entrada ProUni inválido: {input_dir}")

    rows: list[RawProuniOfferRow] = []
    files = sorted(
        p for p in input_dir.iterdir() if p.is_file() and p.suffix.lower() in {".csv", ".xlsx"}
    )
    if not files:
        raise FileNotFoundError(f"Nenhum arquivo CSV/XLSX encontrado em {input_dir}")

    prev_limit = csv.field_size_limit()
    csv.field_size_limit(MAX_PROUNI_CSV_FIELD_SIZE)
    try:
        for path in files:
            if path.suffix.lower() == ".csv":
                raw_bytes = read_regular_file_nofollow(path, MAX_PROUNI_INPUT_CSV_BYTES)
                try:
                    text = raw_bytes.decode("utf-8-sig")
                except UnicodeDecodeError:
                    text = raw_bytes.decode("latin-1")
                first_line = text.splitlines()[0] if text else ""
                delim = ";" if first_line.count(";") >= first_line.count(",") else ","
                reader = csv.DictReader(io.StringIO(text), delimiter=delim)
                if reader.fieldnames is None:
                    continue
                _assert_headers_zero_pii(reader.fieldnames, path.name)
                headers_upper = {str(h).strip().upper() for h in reader.fieldnames}
                resolved_fmt = _detect_source_format(headers_upper, source_format)
                if resolved_fmt == "lai":
                    missing_lai = sorted(LAI_REQUIRED_COLUMNS - headers_upper)
                    if missing_lai:
                        raise ValueError(
                            f"Colunas obrigatórias LAI ausentes em {path.name}: {missing_lai}."
                        )
                for idx, rec in enumerate(reader, start=2):
                    parsed = _row_to_offer(rec, context=f"{path.name}:{idx}")
                    if parsed is None:
                        continue
                    if resolved_fmt == "lai" and parsed.co_curso is None:
                        raise ValueError(
                            f"CO_CURSO oficial obrigatório no formato LAI ({path.name}:{idx})."
                        )
                    if not include_ead and parsed.ds_modalidade_ensino == "EaD":
                        continue
                    rows.append(parsed)
            else:
                # Verifica cabeçalhos PII mesmo quando a aba XLSX possui 0 linhas de dados.
                resolved_fmt = source_format
                for sheet_idx in range(count_xlsx_sheets(path)):
                    for row_vals in iter_xlsx_rows(path, sheet_idx=sheet_idx):
                        hdrs = [v for v in row_vals if v is not None]
                        _assert_headers_zero_pii(hdrs, f"{path.name}#sheet{sheet_idx + 1}")
                        if any("CO_IES" in fold_text(v) for v in hdrs):
                            hdr_up = {str(v).strip().upper() for v in hdrs}
                            resolved_fmt = _detect_source_format(hdr_up, source_format)
                            if resolved_fmt == "lai":
                                missing_lai = sorted(LAI_REQUIRED_COLUMNS - hdr_up)
                                if missing_lai:
                                    raise ValueError(
                                        f"Colunas obrigatórias LAI ausentes em {path.name}: "
                                        f"{missing_lai}."
                                    )
                            break
                for idx, rec in enumerate(
                    iter_xlsx_dicts_any_sheet(path, required_col_token="CO_IES"), start=2
                ):
                    parsed = _row_to_offer(rec, context=f"{path.name}:{idx}")
                    if parsed is None:
                        continue
                    if resolved_fmt == "lai" and parsed.co_curso is None:
                        raise ValueError(
                            f"CO_CURSO oficial obrigatório no formato LAI ({path.name}:{idx})."
                        )
                    if not include_ead and parsed.ds_modalidade_ensino == "EaD":
                        continue
                    rows.append(parsed)
    finally:
        csv.field_size_limit(prev_limit)
    return rows


def deduplicate_emec_cadastro(entries: Iterable[EmecCadastroEntry]) -> list[EmecCadastroEntry]:
    """Deduplica cadastro e-MEC por (co_ies, co_curso) para evitar ambiguidade por campus."""
    seen: dict[tuple[int, int], EmecCadastroEntry] = {}
    for entry in entries:
        key = (entry.co_ies, entry.co_curso)
        if key not in seen:
            seen[key] = entry
    return [seen[k] for k in sorted(seen.keys())]


def _compress_prouni_shard(shard_obj: dict[str, Any]) -> bytes:
    raw_json = json.dumps(
        shard_obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")
    return gzip.compress(raw_json, compresslevel=9, mtime=0)


def _build_uf_shard_payload(
    *,
    uf: str,
    uf_rows: list[RawProuniOfferRow],
    edicoes: list[str],
    ed_to_idx: dict[str, int],
    q_meta: dict[str, Any],
    q_ies_all: dict[str, list[Any]],
    q_cursos_all: dict[str, list[Any]],
    ts: str,
) -> tuple[dict[str, Any], int, int, int, int, int]:
    """Constrói payload prouni-uf-v1 agrupando polos EaD por (co_ies, co_curso, turno)."""
    n_ed = len(edicoes)
    t_cursos = _StringInterner()
    t_sigla = _StringInterner()
    t_nome = _StringInterner()
    t_campi = _StringInterner()
    t_mun = _StringInterner()
    t_graus = _StringInterner()
    t_turnos = _StringInterner()
    t_ensino = _StringInterner()
    t_mods = _StringInterner()
    mun_ibge_map: dict[str, int | None] = {}

    for val in sorted({r.no_curso for r in uf_rows}):
        t_cursos.intern(val)
    for val in sorted({r.sg_ies for r in uf_rows}):
        t_sigla.intern(val)
    for val in sorted({r.no_ies for r in uf_rows}):
        t_nome.intern(val)
    campi_vals = {
        (f"Polos EaD ({uf})" if r.ds_modalidade_ensino == "EaD" else r.no_local_oferta)
        for r in uf_rows
    }
    for val in sorted(campi_vals):
        t_campi.intern(val)
    for val in sorted({r.no_municipio for r in uf_rows}):
        t_mun.intern(val)
    for val in sorted({r.ds_grau for r in uf_rows}):
        t_graus.intern(val)
    for val in sorted({r.ds_turno for r in uf_rows}):
        t_turnos.intern(val)
    uf_ensino = sorted({r.ds_modalidade_ensino for r in uf_rows})
    for val in uf_ensino:
        t_ensino.intern(val)
    uf_mods = sorted({r.modalidade_concorrencia for r in uf_rows})
    for val in uf_mods:
        t_mods.intern(val)
    for r in uf_rows:
        if r.no_municipio not in mun_ibge_map and r.co_municipio_ibge is not None:
            mun_ibge_map[r.no_municipio] = r.co_municipio_ibge

    grouped: dict[tuple[Any, ...], list[RawProuniOfferRow]] = {}
    for r in uf_rows:
        assert r.co_curso is not None
        if r.ds_modalidade_ensino == "EaD":
            key: tuple[Any, ...] = (
                "EAD",
                r.co_ies,
                r.co_curso,
                r.no_curso,
                r.sg_ies,
                r.no_ies,
                r.ds_grau,
                r.ds_turno,
                r.ds_modalidade_ensino,
                r.tipo_bolsa,
            )
        else:
            key = (
                "PRES",
                r.co_ies,
                r.co_curso,
                r.no_curso,
                r.sg_ies,
                r.no_ies,
                r.no_local_oferta,
                r.no_municipio,
                r.ds_grau,
                r.ds_turno,
                r.ds_modalidade_ensino,
                r.tipo_bolsa,
            )
        grouped.setdefault(key, []).append(r)

    ofertas: list[list[Any]] = []
    uf_ies_ids: set[int] = set()
    uf_course_ids: set[int] = set()
    ofertas_com_corte = 0

    for key in sorted(grouped.keys()):
        grp = grouped[key]
        is_ead_grp = key[0] == "EAD"
        if is_ead_grp:
            (
                _kind,
                co_ies,
                co_curso,
                no_curso,
                sg_ies,
                no_ies,
                ds_grau,
                ds_turno,
                ds_ensino,
                tipo_bolsa,
            ) = key
            no_local = f"Polos EaD ({uf})"
            polo_muns = sorted({item.no_municipio for item in grp})
            no_mun = polo_muns[0]
            polos_ead_idxs: list[int] | None = sorted({t_mun.intern(m) for m in polo_muns})
        else:
            (
                _kind,
                co_ies,
                co_curso,
                no_curso,
                sg_ies,
                no_ies,
                no_local,
                no_mun,
                ds_grau,
                ds_turno,
                ds_ensino,
                tipo_bolsa,
            ) = key
            polos_ead_idxs = None

        uf_ies_ids.add(co_ies)
        uf_course_ids.add(co_curso)

        vagas_ult: dict[str, int] = {}
        sem_of: dict[str, list[int]] = {}
        c1_map: dict[str, list[float | None]] = {}
        c2_map: dict[str, list[float | None]] = {}
        cl_map: dict[str, list[float | None]] = {}
        oc_map: dict[str, list[list[int | None] | None]] = {}
        has_c2 = False
        has_cl = False
        has_oc = False
        oc_missing_eds: dict[str, set[int]] = {}
        sel_proprio: int | None = None
        has_corte_oferta = False

        # Regra de agregação EaD por (co_ies, co_curso, turno):
        # - Cortes (1ª, 2ª, Lista de Espera): menor corte não nulo entre os polos.
        # - Bolsas ofertadas/ocupadas: soma entre polos; se QUALQUER polo na mesma edição
        #   tiver bolsas_ocupadas=None, marca oc_vec[ed_idx]=None (evita soma parcial e
        #   preserva o invariante ocupacao[m][-1][0] == vagas_ult_edicao[m]).
        # - Municípios-polo: serie.polos_ead é a fonte autoritativa (ordenado/deduplicado).
        seen_mod_ed: set[tuple[str, int]] = set()
        for item in sorted(grp, key=lambda x: (x.modalidade_concorrencia, x.edicao)):
            mk = str(t_mods.intern(item.modalidade_concorrencia))
            ed_idx = ed_to_idx[item.edicao]
            if (mk, ed_idx) in seen_mod_ed:
                if not is_ead_grp:
                    raise ValueError(
                        f"Linha duplicada detectada para oferta (co_ies={co_ies}, "
                        f"co_curso={co_curso}, modalidade={item.modalidade_concorrencia}, "
                        f"edicao={item.edicao})."
                    )
                c1_vec = c1_map[mk]
                if item.corte_chamada_1 is not None:
                    cur_c1 = c1_vec[ed_idx]
                    c1_vec[ed_idx] = (
                        item.corte_chamada_1
                        if cur_c1 is None
                        else min(cur_c1, item.corte_chamada_1)
                    )
                    has_corte_oferta = True
                if item.corte_chamada_2 is not None:
                    has_c2 = True
                    c2_vec = c2_map.setdefault(mk, [None] * n_ed)
                    cur_c2 = c2_vec[ed_idx]
                    c2_vec[ed_idx] = (
                        item.corte_chamada_2
                        if cur_c2 is None
                        else min(cur_c2, item.corte_chamada_2)
                    )
                if item.corte_lista_espera is not None:
                    has_cl = True
                    cl_vec = cl_map.setdefault(mk, [None] * n_ed)
                    cur_cl = cl_vec[ed_idx]
                    cl_vec[ed_idx] = (
                        item.corte_lista_espera
                        if cur_cl is None
                        else min(cur_cl, item.corte_lista_espera)
                    )
                if item.bolsas_ocupadas is None:
                    oc_missing_eds.setdefault(mk, set()).add(ed_idx)
                    if mk in oc_map:
                        oc_map[mk][ed_idx] = None
                elif ed_idx not in oc_missing_eds.get(mk, set()):
                    has_oc = True
                    oc_vec = oc_map.setdefault(mk, [None] * n_ed)
                    cur_oc = oc_vec[ed_idx]
                    if cur_oc is None:
                        oc_vec[ed_idx] = [item.bolsas_ofertadas, item.bolsas_ocupadas]
                    else:
                        oc_vec[ed_idx] = [
                            int(cur_oc[0] or 0) + item.bolsas_ofertadas,
                            int(cur_oc[1] or 0) + item.bolsas_ocupadas,
                        ]
                if ed_idx == n_ed - 1:
                    vagas_ult[mk] = vagas_ult.get(mk, 0) + item.bolsas_ofertadas
                if item.sel_proprio is not None:
                    sel_proprio = max(sel_proprio or 0, item.sel_proprio)
                continue

            seen_mod_ed.add((mk, ed_idx))
            sem_of.setdefault(mk, []).append(ed_idx)
            c1_vec = c1_map.setdefault(mk, [None] * n_ed)
            c1_vec[ed_idx] = item.corte_chamada_1
            if item.corte_chamada_1 is not None:
                has_corte_oferta = True
            if item.corte_chamada_2 is not None:
                has_c2 = True
                c2_map.setdefault(mk, [None] * n_ed)[ed_idx] = item.corte_chamada_2
            if item.corte_lista_espera is not None:
                has_cl = True
                cl_map.setdefault(mk, [None] * n_ed)[ed_idx] = item.corte_lista_espera
            if item.bolsas_ocupadas is None:
                oc_missing_eds.setdefault(mk, set()).add(ed_idx)
            else:
                has_oc = True
                oc_map.setdefault(mk, [None] * n_ed)[ed_idx] = [
                    item.bolsas_ofertadas,
                    item.bolsas_ocupadas,
                ]
            if ed_idx == n_ed - 1:
                vagas_ult[mk] = item.bolsas_ofertadas
            else:
                vagas_ult.setdefault(mk, 0)
            if item.sel_proprio is not None:
                sel_proprio = max(sel_proprio or 0, item.sel_proprio)

        for mk in list(sem_of.keys()):
            sem_of[mk] = sorted(sem_of[mk])
        if has_corte_oferta:
            ofertas_com_corte += 1

        serie: dict[str, Any] = {
            "vagas_ult_edicao": vagas_ult,
            "semestres_ofertados": sem_of,
            "cortes_chamada_1": c1_map,
        }
        if has_c2:
            for mk in sem_of:
                c2_map.setdefault(mk, [None] * n_ed)
            serie["cortes_chamada_2"] = c2_map
        if has_cl:
            for mk in sem_of:
                cl_map.setdefault(mk, [None] * n_ed)
            serie["cortes_lista_espera"] = cl_map
        if has_oc:
            for mk in sem_of:
                oc_map.setdefault(mk, [None] * n_ed)
            serie["ocupacao"] = oc_map
        if sel_proprio is not None:
            serie["sel_proprio"] = sel_proprio
        if polos_ead_idxs is not None:
            serie["polos_ead"] = polos_ead_idxs

        ofertas.append(
            [
                co_ies,
                co_curso,
                t_cursos.intern(no_curso),
                t_sigla.intern(sg_ies),
                t_nome.intern(no_ies),
                t_campi.intern(no_local),
                t_mun.intern(no_mun),
                t_graus.intern(ds_grau),
                t_turnos.intern(ds_turno),
                t_ensino.intern(ds_ensino),
                tipo_bolsa,
                serie,
            ]
        )

    tables_dict: dict[str, Any] = {
        "cursos": t_cursos.values,
        "ies_sigla": t_sigla.values,
        "ies_nome": t_nome.values,
        "campi": t_campi.values,
        "municipios": t_mun.values,
        "graus": t_graus.values,
        "turnos": t_turnos.values,
        "ensino": t_ensino.values,
        "mod_codigos": t_mods.values,
    }
    if t_mun.values and all(mun_ibge_map.get(m) is not None for m in t_mun.values):
        tables_dict["municipios_ibge"] = [int(mun_ibge_map[m] or 0) for m in t_mun.values]

    uf_q_ies = {str(i): q_ies_all[str(i)] for i in sorted(uf_ies_ids) if str(i) in q_ies_all}
    uf_q_cursos = {
        str(c): q_cursos_all[str(c)] for c in sorted(uf_course_ids) if str(c) in q_cursos_all
    }

    shard_obj: dict[str, Any] = {
        "schema_version": PROUNI_SCHEMA_VERSION,
        "schema": PROUNI_SCHEMA_ID,
        "uf": uf,
        "generated_at": ts,
        "edicoes": edicoes,
        "modalidades_cobertas": uf_mods,
        "ensino_coberto": uf_ensino,
        "tables": tables_dict,
        "ofertas": ofertas,
        "qualidade_meta": q_meta,
        "qualidade_ies": uf_q_ies,
        "qualidade_cursos": uf_q_cursos,
    }
    return (
        shard_obj,
        len(ofertas),
        len(uf_ies_ids),
        ofertas_com_corte,
        len(uf_q_ies),
        len(uf_q_cursos),
    )


def compile_prouni_catalog(
    rows: Iterable[RawProuniOfferRow],
    *,
    output_dir: Path,
    quality_records: Iterable[QualityRecord] = (),
    emec_cadastro: Iterable[EmecCadastroEntry] = (),
    release_tag: str = "data-prouni-2026-2",
    fonte: str = "MEC/SESu SisProuni (LAI) + INEP/e-MEC",
    generated_at: str | None = None,
    allow_partial_ufs: bool = False,
    include_enamed_meta: bool = True,
    manifest_filename: str = PROUNI_MANIFEST_FILENAME,
    shard_filename_template: str = "prouni-{uf}.json.gz",
    split_threshold_bytes: int = PROUNI_EAD_SPLIT_THRESHOLD_BYTES,
) -> dict[str, Any]:
    """Compila ofertas ProUni em shards gzip determinísticos (mtime=0) + manifesto SHA-256."""
    all_rows = list(rows)
    if not all_rows:
        raise ValueError("Nenhuma oferta ProUni válida encontrada para compilação.")

    warnings: list[str] = []
    # Conciliação opcional de co_curso ausente via cadastro e-MEC deduplicado.
    dedup_cad = deduplicate_emec_cadastro(emec_cadastro)
    resolved_rows: list[RawProuniOfferRow] = []
    reconciliation_summary: dict[str, Any] | None = None
    unmatched_missing_curso = 0
    if dedup_cad:
        missing_idx = [i for i, r in enumerate(all_rows) if r.co_curso is None]
        if missing_idx:
            queries = [
                EmecLookupQuery(
                    no_ies=all_rows[i].no_ies,
                    no_curso=all_rows[i].no_curso,
                    municipio=all_rows[i].no_municipio,
                    uf=all_rows[i].sg_uf,
                    co_ies=all_rows[i].co_ies,
                    co_curso=None,
                )
                for i in missing_idx
            ]
            rep = conciliar_chaves_emec(queries, dedup_cad)
            reconciliation_summary = {
                "total": rep.total,
                "matched_by_code": rep.matched_by_code,
                "matched_by_name": rep.matched_by_name,
                "unmatched": rep.unmatched,
                "coverage_pct": rep.coverage_pct,
            }
            match_map = {
                (
                    m.query.co_ies,
                    m.query.no_ies,
                    m.query.no_curso,
                    m.query.municipio,
                    m.query.uf,
                ): m.entry.co_curso
                for m in rep.matches
            }
            for r in all_rows:
                if r.co_curso is not None:
                    resolved_rows.append(r)
                    continue
                matched_cc = match_map.get(
                    (r.co_ies, r.no_ies, r.no_curso, r.no_municipio, r.sg_uf)
                )
                if matched_cc is None:
                    unmatched_missing_curso += 1
                    continue
                resolved_rows.append(
                    RawProuniOfferRow(
                        edicao=r.edicao,
                        co_ies=r.co_ies,
                        no_ies=r.no_ies,
                        sg_ies=r.sg_ies,
                        co_curso=matched_cc,
                        no_curso=r.no_curso,
                        ds_grau=r.ds_grau,
                        no_local_oferta=r.no_local_oferta,
                        co_municipio_ibge=r.co_municipio_ibge,
                        no_municipio=r.no_municipio,
                        sg_uf=r.sg_uf,
                        ds_turno=r.ds_turno,
                        ds_modalidade_ensino=r.ds_modalidade_ensino,
                        tipo_bolsa=r.tipo_bolsa,
                        modalidade_concorrencia=r.modalidade_concorrencia,
                        bolsas_ofertadas=r.bolsas_ofertadas,
                        bolsas_ocupadas=r.bolsas_ocupadas,
                        corte_chamada_1=r.corte_chamada_1,
                        corte_chamada_2=r.corte_chamada_2,
                        corte_lista_espera=r.corte_lista_espera,
                        sel_proprio=r.sel_proprio,
                    )
                )
        else:
            resolved_rows = all_rows
    else:
        for r in all_rows:
            if r.co_curso is not None:
                resolved_rows.append(r)
            else:
                unmatched_missing_curso += 1

    if unmatched_missing_curso > 0:
        warnings.append(
            f"{unmatched_missing_curso} linha(s) com co_curso ausente não conciliada(s) "
            "e descartada(s) da compilação."
        )

    if not resolved_rows:
        raise ValueError("Nenhuma oferta com co_curso conciliado disponível para compilação.")

    edicoes = sorted({r.edicao for r in resolved_rows})
    ed_to_idx = {ed: idx for idx, ed in enumerate(edicoes)}
    modalidades_global = sorted({r.modalidade_concorrencia for r in resolved_rows})
    ensino_global = sorted({r.ds_modalidade_ensino for r in resolved_rows})
    regime_cotas = {ed: ("fila_exclusiva" if ed <= "2026-1" else "cascata_ac") for ed in edicoes}
    ts = generated_at or datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")

    all_ies_ids = {r.co_ies for r in resolved_rows}
    all_course_ids = {int(r.co_curso) for r in resolved_rows if r.co_curso is not None}
    q_ies_all, q_cursos_all = merge_triennial_quality(
        quality_records,
        catalog_ies_ids=all_ies_ids,
        catalog_course_ids=all_course_ids,
    )
    q_meta = build_qualidade_meta(include_enamed=include_enamed_meta)
    cov_global = compute_emec_coverage(all_ies_ids, q_ies_all)

    rows_by_uf: dict[str, list[RawProuniOfferRow]] = {}
    for r in resolved_rows:
        rows_by_uf.setdefault(r.sg_uf, []).append(r)

    target_ufs = sorted(rows_by_uf.keys()) if allow_partial_ufs else list(ALL_BR_UFS)
    output_dir.mkdir(parents=True, exist_ok=True)
    safe_manifest_name = _validate_prouni_simple_filename(manifest_filename)
    manifest_ufs: dict[str, dict[str, Any]] = {}
    total_ofertas_global = 0

    for uf in target_ufs:
        uf_rows = rows_by_uf.get(uf, [])
        shard_obj, n_ofertas, n_ies, n_com_corte, n_q_ies, n_q_cur = _build_uf_shard_payload(
            uf=uf,
            uf_rows=uf_rows,
            edicoes=edicoes,
            ed_to_idx=ed_to_idx,
            q_meta=q_meta,
            q_ies_all=q_ies_all,
            q_cursos_all=q_cursos_all,
            ts=ts,
        )
        gz_bytes = _compress_prouni_shard(shard_obj)

        has_ead = any(r.ds_modalidade_ensino == "EaD" for r in uf_rows)
        has_pres = any(r.ds_modalidade_ensino != "EaD" for r in uf_rows)
        split_meta: dict[str, dict[str, Any]] | None = None
        if len(gz_bytes) > split_threshold_bytes and has_ead and has_pres:
            pres_rows = [r for r in uf_rows if r.ds_modalidade_ensino != "EaD"]
            ead_rows = [r for r in uf_rows if r.ds_modalidade_ensino == "EaD"]
            split_meta = {}
            for kind, part_rows in (("presencial", pres_rows), ("ead", ead_rows)):
                p_obj, p_of, _p_ies, p_corte, p_qi, p_qc = _build_uf_shard_payload(
                    uf=uf,
                    uf_rows=part_rows,
                    edicoes=edicoes,
                    ed_to_idx=ed_to_idx,
                    q_meta=q_meta,
                    q_ies_all=q_ies_all,
                    q_cursos_all=q_cursos_all,
                    ts=ts,
                )
                p_gz = _compress_prouni_shard(p_obj)
                if len(p_gz) >= MAX_PROUNI_SHARD_BYTES:
                    raise ValueError(
                        f"Shard split prouni-{uf}-{kind}.json.gz excede 1 MiB "
                        f"({len(p_gz):,} bytes)."
                    )
                p_fname = _validate_prouni_simple_filename(f"prouni-{uf}-{kind}.json.gz")
                _atomic_write_bytes(output_dir / p_fname, p_gz)
                split_meta[kind] = {
                    "filename": p_fname,
                    "sha256": hashlib.sha256(p_gz).hexdigest(),
                    "size_bytes": len(p_gz),
                    "total_ofertas": p_of,
                    "ofertas_com_corte": p_corte,
                    "qualidade_ies_cobertas": p_qi,
                    "qualidade_cursos_cobertos": p_qc,
                }
            warnings.append(
                f"Shard prouni-{uf}.json.gz excedeu {split_threshold_bytes:,} B "
                f"({len(gz_bytes):,} B); gerados shards split presencial/ead."
            )

        if len(gz_bytes) >= MAX_PROUNI_SHARD_BYTES and split_meta is None:
            raise ValueError(
                f"Shard prouni-{uf}.json.gz excede o teto de 1 MiB ({len(gz_bytes):,} bytes)."
            )
        if len(gz_bytes) >= int(MAX_PROUNI_SHARD_BYTES * PROUNI_SHARD_WARN_RATIO):
            warnings.append(f"Shard prouni-{uf}.json.gz acima de 90% ({len(gz_bytes):,} bytes).")

        fname = _validate_prouni_simple_filename(shard_filename_template.format(uf=uf))
        if len(gz_bytes) < MAX_PROUNI_SHARD_BYTES:
            _atomic_write_bytes(output_dir / fname, gz_bytes)
            entry_uf: dict[str, Any] = {
                "uf": uf,
                "filename": fname,
                "sha256": hashlib.sha256(gz_bytes).hexdigest(),
                "size_bytes": len(gz_bytes),
                "total_ofertas": n_ofertas,
                "total_ies": n_ies,
                "ofertas_com_corte": n_com_corte,
                "qualidade_ies_cobertas": n_q_ies,
                "qualidade_cursos_cobertos": n_q_cur,
            }
        else:
            # Combinado >= 1 MiB e split gerado: não referencia arquivo inexistente nem size>=1MiB.
            entry_uf = {
                "uf": uf,
                "filename": None,
                "sha256": None,
                "size_bytes": None,
                "total_ofertas": n_ofertas,
                "total_ies": n_ies,
                "ofertas_com_corte": n_com_corte,
                "qualidade_ies_cobertas": n_q_ies,
                "qualidade_cursos_cobertos": n_q_cur,
            }
        if split_meta is not None:
            entry_uf["split_shards"] = split_meta
        manifest_ufs[uf] = entry_uf
        total_ofertas_global += n_ofertas

    manifest: dict[str, Any] = {
        "schema_version": PROUNI_SCHEMA_VERSION,
        "schema": PROUNI_SCHEMA_ID,
        "generated_at": ts,
        "release_tag": release_tag,
        "fonte": fonte,
        "status": "ok",
        "edicoes": edicoes,
        "modalidades_cobertas": modalidades_global,
        "ensino_coberto": ensino_global,
        "regime_cotas_por_edicao": regime_cotas,
        "total_ofertas": total_ofertas_global,
        "total_ufs": len(manifest_ufs),
        "emec_cobertura_ies_pct": cov_global["cobertura_pct"],
        "ufs": manifest_ufs,
        "resumo_nacional": None,
    }
    _atomic_write_bytes(
        output_dir / safe_manifest_name,
        (json.dumps(manifest, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode(
            "utf-8"
        ),
    )
    return {
        "manifest": manifest,
        "warnings": warnings,
        "reconciliation": reconciliation_summary,
        "emec_coverage": cov_global,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compila ofertas ProUni (Presencial/Semipresencial) em 27 shards UF."
    )
    parser.add_argument("--input-dir", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--release-tag", default="data-prouni-2026-2")
    parser.add_argument("--fonte", default="MEC/SESu SisProuni (LAI) + INEP/e-MEC")
    parser.add_argument("--generated-at", default=None)
    parser.add_argument(
        "--source-format",
        choices=("auto", "mvp", "lai"),
        default="auto",
        help="Formato de entrada: auto (padrão), mvp ou lai (23 colunas SisProuni).",
    )
    parser.add_argument("--include-ead", action="store_true")
    parser.add_argument("--allow-partial-ufs", action="store_true")
    args = parser.parse_args(argv)

    rows = load_prouni_input_rows(
        args.input_dir,
        include_ead=args.include_ead,
        source_format=args.source_format,
    )
    result = compile_prouni_catalog(
        rows,
        output_dir=args.output_dir,
        release_tag=args.release_tag,
        fonte=args.fonte,
        generated_at=args.generated_at,
        allow_partial_ufs=args.allow_partial_ufs,
    )
    man = result["manifest"]
    rec_note = ""
    if result["reconciliation"] is not None:
        r = result["reconciliation"]
        rec_note = (
            f" | conciliação={r['matched_by_code'] + r['matched_by_name']}/{r['total']} "
            f"(nao_conciliados={r['unmatched']})"
        )
    print(
        f"ProUni compilado: {man['total_ofertas']} ofertas em {man['total_ufs']} UFs "
        f"(emec={man['emec_cobertura_ies_pct']}%){rec_note}."
    )
    for w in result["warnings"]:
        print(f"AVISO: {w}")
    return 0


__all__ = [
    "ALL_BR_UFS",
    "LAI_OPTIONAL_COLUMNS",
    "LAI_REQUIRED_COLUMNS",
    "MAX_PROUNI_CUTOFF",
    "MAX_PROUNI_SHARD_BYTES",
    "MIN_PROUNI_CUTOFF",
    "PROUNI_MANIFEST_FILENAME",
    "PROUNI_SCHEMA_ID",
    "PROUNI_SCHEMA_VERSION",
    "RawProuniOfferRow",
    "compile_prouni_catalog",
    "deduplicate_emec_cadastro",
    "load_prouni_input_rows",
    "normalize_ensino",
    "normalize_modalidade_concorrencia",
    "normalize_tipo_bolsa",
    "parse_prouni_cutoff",
]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
