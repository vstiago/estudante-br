"""Compilador ETL de 27 shards estaduais de Escolas Básicas (Censo Escolar 2024 + IDEB 2025)."""

from __future__ import annotations

import argparse
import csv
import gzip
import io
import json
import math
import sys
import warnings
import zipfile
from array import array
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypeGuard

from etl.enrich_sisu_emec import download_with_retries
from etl.schema import assert_zero_pii, compute_sha256, parse_int, write_manifest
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

# Agregados ENEM por escola (WBS 19.5.1 — Zero-PII, k-anonymity n >= 10)
ENEM_ESCOLAS_FORMAT = "col_delta_p50_iqr_v1"
ENEM_ESCOLAS_AREAS: tuple[str, ...] = ("CN", "CH", "LC", "MT", "RED")
ENEM_ESCOLAS_ALLOWED_YEARS: tuple[int, ...] = (2024, 2025)
MIN_ENEM_ESCOLA_N = 10
MAX_ESCOLA_SHARD_BYTES = 1_048_576
ESCOLA_SHARD_WARN_RATIO = 0.90

ScoreTriple = tuple[int, int, int]  # (p25, p50, p75)
EnemSchoolStats = tuple[
    int,  # n (presentes nas 4 provas objetivas)
    ScoreTriple,  # CN
    ScoreTriple,  # CH
    ScoreTriple,  # LC
    ScoreTriple,  # MT
    ScoreTriple | None,  # RED (None se contagem válida < min_n)
]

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


def _is_strict_int(value: Any) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _split_semicolon_line(line: str) -> list[str]:
    """Divide linha CSV ';' com fast-path sem aspas e fallback via ``csv.reader``."""
    stripped = line.rstrip("\r\n")
    if '"' in stripped:
        return next(csv.reader([stripped], delimiter=";"))
    return stripped.split(";")


def _parse_score_tenths(raw: str) -> int | None:
    """Converte nota ENEM (0..1000, premissa de 1 casa decimal) em décimos inteiros half-up."""
    text = raw.strip()
    if not text:
        return None
    try:
        val = float(text.replace(",", ".") if "," in text else text)
    except ValueError:
        return None
    if not math.isfinite(val) or val < 0.0 or val > 1000.0:
        return None
    return math.floor(val * 10.0 + 0.5)


def _is_valid_co_escola(raw: str) -> bool:
    """Valida código INEP de escola (8 dígitos ASCII em 10000000..99999999)."""
    return len(raw) == 8 and raw[0] != "0" and raw.isascii() and raw.isdigit()


def _quantile_int_exact_quarter(sorted_tenths: list[int], q4: int) -> int:
    """Calcula quartil inteiro (q4 in {1,2,3}) por interpolação linear e half-up exato.

    Usa aritmética inteira sobre décimos de ponto (escala 40 = 4 * 10) para evitar
    qualquer deriva IEEE-754 e garantir monotonicidade estrita 0 <= p25 <= p50 <= p75 <= 1000.
    """
    n = len(sorted_tenths)
    pos4 = q4 * (n - 1)
    lo = pos4 // 4
    rem = pos4 % 4
    v_lo = sorted_tenths[lo]
    if rem == 0:
        return (v_lo + 5) // 10
    v_hi = sorted_tenths[lo + 1]
    num = v_lo * (4 - rem) + v_hi * rem
    return (num + 20) // 40


def _compute_p25_p50_p75(vals: array[int]) -> ScoreTriple:
    s = sorted(vals)
    return (
        _quantile_int_exact_quarter(s, 1),
        _quantile_int_exact_quarter(s, 2),
        _quantile_int_exact_quarter(s, 3),
    )


def _enem_candidate_paths(enem_dir: Path, year: int) -> list[Path]:
    fname = f"RESULTADOS_{year}.csv"
    return [
        enem_dir / f"microdados_enem_{year}" / "DADOS" / fname,
        enem_dir / f"microdados_enem_{year}" / fname,
        enem_dir / "DADOS" / fname,
        enem_dir / fname,
    ]


def discover_enem_resultados_csv(enem_dir: Path, year: int) -> Path:
    """Localiza ``RESULTADOS_<ano>.csv`` em layout padrão INEP (sem leitura de PARTICIPANTES)."""
    for cand in _enem_candidate_paths(enem_dir, year):
        if cand.exists() and cand.is_file():
            return cand
    raise FileNotFoundError(
        f"RESULTADOS_{year}.csv não encontrado em {enem_dir} "
        f"(tentado microdados_enem_{year}/DADOS, microdados_enem_{year}, DADOS e raiz)."
    )


def parse_enem_years(raw: str | Sequence[int] | None) -> tuple[int, ...]:
    """Normaliza e valida lista de anos ENEM permitidos (2024, 2025)."""
    if raw is None:
        return ENEM_ESCOLAS_ALLOWED_YEARS
    items: list[int]
    if isinstance(raw, str):
        items = [int(part.strip()) for part in raw.split(",") if part.strip()]
    else:
        items = [int(y) for y in raw]
    if not items:
        raise ValueError("Informe ao menos um ano ENEM (2024 ou 2025).")
    unique = tuple(sorted(set(items)))
    invalid = [y for y in unique if y not in ENEM_ESCOLAS_ALLOWED_YEARS]
    if invalid:
        raise ValueError(
            f"Anos ENEM não permitidos para escolas: {invalid}. "
            f"Permitidos: {list(ENEM_ESCOLAS_ALLOWED_YEARS)}."
        )
    return unique


def compile_enem_escolas_from_csv(
    csv_path: Path,
    *,
    min_n: int = MIN_ENEM_ESCOLA_N,
) -> dict[int, EnemSchoolStats]:
    """Agrega em streaming puro ``RESULTADOS_<ano>.csv`` por ``CO_ESCOLA`` (n >= min_n).

    - **Zero-PII / LGPD:** nunca lê ``NU_INSCRICAO``, ``NU_SEQUENCIAL`` nem ``Q001-Q023``;
      não faz join com ``PARTICIPANTES_*.csv``.
    - **Corte estrito:** inclui apenas estudantes com ``CO_ESCOLA`` válido (8 dígitos),
      todas as 4 provas objetivas presentes (``TP_PRESENCA_* == '1'``) e notas finitas
      em ``[0, 1000]``.
    - **Redação:** usa ``NU_NOTA_REDACAO`` válida em ``[0, 1000]`` dos mesmos estudantes
      presentes nas 4 provas objetivas (nos microdados reais INEP 2024-2025, todos têm
      nota inteira; status ``!= '1'`` corresponde a nota ``0``). Só expõe o trio
      ``(p25, p50, p75)`` quando a contagem válida de redações também é ``>= min_n``.
    """
    if min_n < MIN_ENEM_ESCOLA_N:
        raise ValueError(f"min_n ({min_n}) não pode ser menor que {MIN_ENEM_ESCOLA_N}.")

    required_cols = (
        "CO_ESCOLA",
        "TP_PRESENCA_CN",
        "TP_PRESENCA_CH",
        "TP_PRESENCA_LC",
        "TP_PRESENCA_MT",
        "NU_NOTA_CN",
        "NU_NOTA_CH",
        "NU_NOTA_LC",
        "NU_NOTA_MT",
        "NU_NOTA_REDACAO",
    )

    acc: dict[int, tuple[array[int], array[int], array[int], array[int], array[int]]] = {}
    with csv_path.open("r", encoding="latin-1", newline="", buffering=1 << 20) as fh:
        header_line = fh.readline()
        if not header_line:
            return {}
        header = [col.strip().upper() for col in _split_semicolon_line(header_line)]
        col_idx: dict[str, int] = {}
        for col in required_cols:
            if col not in header:
                raise ValueError(f"Coluna obrigatória '{col}' ausente em {csv_path}.")
            col_idx[col] = header.index(col)

        i_esc = col_idx["CO_ESCOLA"]
        i_p_cn = col_idx["TP_PRESENCA_CN"]
        i_p_ch = col_idx["TP_PRESENCA_CH"]
        i_p_lc = col_idx["TP_PRESENCA_LC"]
        i_p_mt = col_idx["TP_PRESENCA_MT"]
        i_n_cn = col_idx["NU_NOTA_CN"]
        i_n_ch = col_idx["NU_NOTA_CH"]
        i_n_lc = col_idx["NU_NOTA_LC"]
        i_n_mt = col_idx["NU_NOTA_MT"]
        i_n_red = col_idx["NU_NOTA_REDACAO"]
        min_len = max(col_idx.values()) + 1

        for line in fh:
            parts = _split_semicolon_line(line)
            if len(parts) < min_len:
                continue
            esc_raw = parts[i_esc].strip()
            if not _is_valid_co_escola(esc_raw):
                continue
            if (
                parts[i_p_cn].strip() != "1"
                or parts[i_p_ch].strip() != "1"
                or parts[i_p_lc].strip() != "1"
                or parts[i_p_mt].strip() != "1"
            ):
                continue
            n_cn = _parse_score_tenths(parts[i_n_cn])
            if n_cn is None:
                continue
            n_ch = _parse_score_tenths(parts[i_n_ch])
            if n_ch is None:
                continue
            n_lc = _parse_score_tenths(parts[i_n_lc])
            if n_lc is None:
                continue
            n_mt = _parse_score_tenths(parts[i_n_mt])
            if n_mt is None:
                continue

            co_esc = int(esc_raw)
            bucket = acc.get(co_esc)
            if bucket is None:
                bucket = (array("H"), array("H"), array("H"), array("H"), array("H"))
                acc[co_esc] = bucket
            bucket[0].append(n_cn)
            bucket[1].append(n_ch)
            bucket[2].append(n_lc)
            bucket[3].append(n_mt)

            n_red = _parse_score_tenths(parts[i_n_red])
            if n_red is not None:
                bucket[4].append(n_red)

    out: dict[int, EnemSchoolStats] = {}
    for co_esc in sorted(acc):
        cn_arr, ch_arr, lc_arr, mt_arr, red_arr = acc[co_esc]
        n = len(cn_arr)
        if n < min_n:
            continue
        red_triple: ScoreTriple | None = (
            _compute_p25_p50_p75(red_arr) if len(red_arr) >= min_n else None
        )
        out[co_esc] = (
            n,
            _compute_p25_p50_p75(cn_arr),
            _compute_p25_p50_p75(ch_arr),
            _compute_p25_p50_p75(lc_arr),
            _compute_p25_p50_p75(mt_arr),
            red_triple,
        )
    return out


def compile_enem_escolas_from_dir(
    enem_dir: Path,
    *,
    years: Sequence[int] = ENEM_ESCOLAS_ALLOWED_YEARS,
    min_n: int = MIN_ENEM_ESCOLA_N,
) -> dict[str, dict[int, EnemSchoolStats]]:
    """Compila agregados ENEM por escola para os anos informados (2024 e/ou 2025)."""
    valid_years = parse_enem_years(years)
    by_year: dict[str, dict[int, EnemSchoolStats]] = {}
    for year in valid_years:
        csv_path = discover_enem_resultados_csv(enem_dir, year)
        by_year[str(year)] = compile_enem_escolas_from_csv(csv_path, min_n=min_n)
    return by_year


def encode_enem_shard_payload(
    enem_by_year: Mapping[str, Mapping[int, EnemSchoolStats]],
    *,
    allowed_school_ids: set[int] | None = None,
    min_n: int = MIN_ENEM_ESCOLA_N,
) -> tuple[dict[str, Any] | None, dict[str, int], int]:
    """Serializa agregados ENEM de uma UF no formato compacto ``col_delta_p50_iqr_v1``.

    Retorna ``(payload_ou_none, contagem_por_ano, total_escolas_distintas)``.
    """
    if min_n < MIN_ENEM_ESCOLA_N:
        raise ValueError(f"min_n ({min_n}) não pode ser menor que {MIN_ENEM_ESCOLA_N}.")

    anos_payload: dict[str, dict[str, Any]] = {}
    counts_by_year: dict[str, int] = {}
    distinct_ids: set[int] = set()

    for year_key in sorted(enem_by_year):
        if year_key not in {str(y) for y in ENEM_ESCOLAS_ALLOWED_YEARS}:
            raise ValueError(f"Ano ENEM inválido: {year_key!r}.")
        year_map = enem_by_year[year_key]
        if allowed_school_ids is not None:
            school_ids = sorted(allowed_school_ids & set(year_map))
        else:
            school_ids = sorted(year_map)
        if not school_ids:
            continue

        e_col: list[int] = []
        n_col: list[int] = []
        cols: list[list[int | None]] = [[] for _ in range(len(ENEM_ESCOLAS_AREAS) * 3)]
        prev_co = 0

        for co_esc in school_ids:
            if not _is_strict_int(co_esc) or co_esc < 10_000_000 or co_esc > 99_999_999:
                raise ValueError(f"Código INEP inválido em {year_key}: {co_esc!r}.")
            stats = year_map[co_esc]
            n = stats[0]
            if not _is_strict_int(n) or n < min_n:
                raise ValueError(
                    f"Violação k-anonymity para escola {co_esc} ({year_key}): n={n!r} < {min_n}."
                )
            e_col.append(co_esc if prev_co == 0 else co_esc - prev_co)
            prev_co = co_esc
            n_col.append(n)
            distinct_ids.add(co_esc)

            area_triples: tuple[ScoreTriple | None, ...] = (
                stats[1],
                stats[2],
                stats[3],
                stats[4],
                stats[5],
            )
            for area_idx, triple in enumerate(area_triples):
                base = area_idx * 3
                if triple is None:
                    if area_idx != 4:
                        raise ValueError(
                            f"Área objetiva {ENEM_ESCOLAS_AREAS[area_idx]} ausente "
                            f"para escola {co_esc} ({year_key})."
                        )
                    cols[base].append(None)
                    cols[base + 1].append(None)
                    cols[base + 2].append(None)
                else:
                    p25, p50, p75 = triple
                    if not (
                        _is_strict_int(p25)
                        and _is_strict_int(p50)
                        and _is_strict_int(p75)
                        and 0 <= p25 <= p50 <= p75 <= 1000
                    ):
                        raise ValueError(
                            f"IQR inválido para escola {co_esc} ({year_key}, "
                            f"{ENEM_ESCOLAS_AREAS[area_idx]}): {(p25, p50, p75)!r}."
                        )
                    cols[base].append(p50)
                    cols[base + 1].append(p50 - p25)
                    cols[base + 2].append(p75 - p50)

        anos_payload[year_key] = {"e": e_col, "n": n_col, "c": cols}
        counts_by_year[year_key] = len(school_ids)

    if not anos_payload:
        return None, {}, 0

    payload: dict[str, Any] = {
        "format": ENEM_ESCOLAS_FORMAT,
        "min_n": min_n,
        "areas": list(ENEM_ESCOLAS_AREAS),
        "red_inclui_zeros": True,
        "anos": anos_payload,
    }
    assert_zero_pii(payload, context="enem_shard")
    return payload, counts_by_year, len(distinct_ids)


def decode_enem_shard_payload(enem_obj: Mapping[str, Any]) -> dict[str, dict[int, dict[str, Any]]]:
    """Decodifica payload ``col_delta_p50_iqr_v1`` para dicionário legível por ano/escola."""
    if enem_obj.get("format") != ENEM_ESCOLAS_FORMAT:
        raise ValueError(f"Formato ENEM não suportado: {enem_obj.get('format')!r}.")
    areas: list[str] = list(enem_obj.get("areas", ENEM_ESCOLAS_AREAS))
    expected_cols = len(areas) * 3
    anos = enem_obj.get("anos", {})
    decoded: dict[str, dict[int, dict[str, Any]]] = {}
    for year_key, block in anos.items():
        e_col: list[int] = block["e"]
        n_col: list[int] = block["n"]
        cols: list[list[int | None]] = block["c"]
        if len(cols) != expected_cols:
            raise ValueError(
                f"Quantidade de colunas inválida em {year_key}: {len(cols)} "
                f"(esperado {expected_cols})."
            )
        row_count = len(e_col)
        if len(n_col) != row_count:
            raise ValueError(
                f"Tamanho divergente entre e ({row_count}) e n ({len(n_col)}) em {year_key}."
            )
        for c_idx, col in enumerate(cols):
            if len(col) != row_count:
                raise ValueError(
                    f"Coluna {c_idx} com tamanho {len(col)} (esperado {row_count}) em {year_key}."
                )
        year_out: dict[int, dict[str, Any]] = {}
        co_acc = 0
        for idx, delta in enumerate(e_col):
            co_acc = delta if idx == 0 else co_acc + delta
            rec: dict[str, Any] = {"n": n_col[idx]}
            for area_idx, area_name in enumerate(areas):
                base = area_idx * 3
                p50 = cols[base][idx]
                lo = cols[base + 1][idx]
                hi = cols[base + 2][idx]
                if p50 is None and lo is None and hi is None:
                    rec[area_name] = None
                elif p50 is None or lo is None or hi is None:
                    raise ValueError(
                        f"Tripla parcialmente nula em {year_key}[{idx}].{area_name}: "
                        f"p50={p50!r}, lo={lo!r}, hi={hi!r}."
                    )
                else:
                    rec[area_name] = (p50 - lo, p50, p50 + hi)
            year_out[co_acc] = rec
        decoded[str(year_key)] = year_out
    return decoded


def attach_enem_to_shards(
    shards: dict[str, dict[str, Any]],
    manifest_stub: dict[str, Any],
    enem_by_year: Mapping[str, Mapping[int, EnemSchoolStats]],
    *,
    min_n: int = MIN_ENEM_ESCOLA_N,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """Acopla agregados ENEM (chave top-level ``enem``) aos shards e atualiza manifest_stub."""
    total_by_year: dict[str, int] = defaultdict(int)
    total_distinct = 0
    enem_years_present = sorted(int(y) for y in enem_by_year)

    for uf, shard_obj in sorted(shards.items()):
        school_ids = {int(row[0]) for row in shard_obj.get("escolas", []) if len(row) >= 1}
        payload, uf_counts, uf_distinct = encode_enem_shard_payload(
            enem_by_year,
            allowed_school_ids=school_ids,
            min_n=min_n,
        )
        uf_meta = manifest_stub["ufs"][uf]
        if payload is not None:
            shard_obj["enem"] = payload
            uf_meta["escolas_com_enem"] = uf_distinct
            uf_meta["enem_escolas_por_ano"] = uf_counts
            total_distinct += uf_distinct
            for yk, cnt in uf_counts.items():
                total_by_year[yk] += cnt
        else:
            shard_obj.pop("enem", None)
            uf_meta["escolas_com_enem"] = 0
            uf_meta["enem_escolas_por_ano"] = {}

    manifest_stub["enem_anos"] = enem_years_present
    manifest_stub["enem_min_n"] = min_n
    manifest_stub["enem_escolas_total"] = total_distinct
    manifest_stub["enem_escolas_por_ano"] = dict(sorted(total_by_year.items()))
    return shards, manifest_stub


def compile_escolas_shards_from_rows(
    censo_rows: Iterable[dict[str, Any]],
    *,
    ideb_by_school: dict[int, list[float | None]] | None = None,
    enem_by_year: Mapping[str, Mapping[int, EnemSchoolStats]] | None = None,
    enem_min_n: int = MIN_ENEM_ESCOLA_N,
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
    if enem_by_year is not None:
        attach_enem_to_shards(shards, manifest_stub, enem_by_year, min_n=enem_min_n)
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
        if len(gz_bytes) >= MAX_ESCOLA_SHARD_BYTES:
            raise ValueError(
                f"Shard {filename} excede o teto de 1 MiB ({MAX_ESCOLA_SHARD_BYTES:,} bytes): "
                f"{len(gz_bytes):,} bytes."
            )
        if len(gz_bytes) > int(MAX_ESCOLA_SHARD_BYTES * ESCOLA_SHARD_WARN_RATIO):
            pct = (len(gz_bytes) / MAX_ESCOLA_SHARD_BYTES) * 100.0
            warnings.warn(
                f"Shard {filename} atingiu {pct:.1f}% do teto de 1 MiB "
                f"({len(gz_bytes):,}/{MAX_ESCOLA_SHARD_BYTES:,} bytes).",
                stacklevel=2,
            )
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


def enrich_escolas_shards_with_enem(
    *,
    enrich_dir: Path,
    enem_dir: Path,
    output_dir: Path,
    package_manifest_path: Path | None = None,
    years: Sequence[int] = ENEM_ESCOLAS_ALLOWED_YEARS,
    min_n: int = MIN_ENEM_ESCOLA_N,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Enriquece shards ``escolas-{UF}.json.gz`` existentes com agregados ENEM 2024-2025."""
    manifest_path = enrich_dir / "escolas-manifest.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifesto base não encontrado em {enrich_dir}: {manifest_path}")
    base_manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
    ufs_meta: dict[str, dict[str, Any]] = base_manifest.get("ufs", {})
    if not ufs_meta:
        raise ValueError(f"Manifesto em {manifest_path} não contém entradas de UFs.")

    enrich_root = enrich_dir.resolve()
    shards: dict[str, dict[str, Any]] = {}
    for uf, entry in sorted(ufs_meta.items()):
        filename = str(entry["filename"])
        shard_path = (enrich_root / filename).resolve()
        if not shard_path.is_relative_to(enrich_root):
            raise ValueError(
                f"Caminho fora de enrich_dir detectado no manifesto ({uf}): {filename!r}."
            )
        if not shard_path.is_file():
            raise FileNotFoundError(
                f"Shard base ausente ou inválido para enriquecimento ({uf}): {filename!r}."
            )
        expected_sha = str(entry.get("sha256") or "").strip().lower()
        if not expected_sha:
            raise ValueError(
                f"SHA-256 ausente ou vazio no manifesto base para {uf} ({shard_path.name})."
            )
        actual_sha = compute_sha256(shard_path)
        if actual_sha != expected_sha:
            raise ValueError(
                f"SHA-256 divergente no shard base {uf} ({shard_path.name}): "
                f"manifesto={expected_sha}, atual={actual_sha}."
            )
        shards[uf] = json.loads(gzip.decompress(shard_path.read_bytes()).decode("utf-8"))

    manifest_stub = dict(base_manifest)
    manifest_stub["ufs"] = {uf: dict(meta) for uf, meta in ufs_meta.items()}
    if generated_at is not None:
        manifest_stub["generated_at"] = generated_at

    enem_by_year = compile_enem_escolas_from_dir(enem_dir, years=years, min_n=min_n)
    attach_enem_to_shards(shards, manifest_stub, enem_by_year, min_n=min_n)
    return write_escolas_shards_and_manifest(
        shards,
        manifest_stub,
        output_dir=output_dir,
        package_manifest_path=package_manifest_path,
    )


def compile_escolas_from_cache(
    *,
    cache_dir: Path,
    output_dir: Path,
    package_manifest_path: Path | None = Path(
        "src/estudante_br/data/catalogs/escolas-manifest.json"
    ),
    enem_dir: Path | None = None,
    enem_years: Sequence[int] = ENEM_ESCOLAS_ALLOWED_YEARS,
    enem_min_n: int = MIN_ENEM_ESCOLA_N,
    release_tag: str = DEFAULT_ESCOLAS_RELEASE_TAG,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Baixa/reaproveita Censo 2024 + IDEB 2025 (+ ENEM opcional) e compila os 27 shards UF."""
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

    enem_by_year: dict[str, dict[int, EnemSchoolStats]] | None = None
    if enem_dir is not None:
        enem_by_year = compile_enem_escolas_from_dir(
            enem_dir,
            years=enem_years,
            min_n=enem_min_n,
        )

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
                enem_by_year=enem_by_year,
                enem_min_n=enem_min_n,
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
        description=(
            "Compila os 27 shards UF de Escolas Básicas (Censo 2024 + IDEB 2025) "
            "ou enriquece shards existentes com agregados ENEM 2024-2025 (n >= 10)."
        )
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
        default=None,
        help=(
            "Caminho opcional do manifesto do pacote a atualizar "
            "(default: src/estudante_br/data/catalogs/escolas-manifest.json em build completo; "
            "nenhum em modo --enrich-dir)."
        ),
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
    parser.add_argument(
        "--enem-dir",
        type=Path,
        default=None,
        help=(
            "Diretório opcional contendo microdados_enem_2024/ e/ou 2025/ "
            "(somente RESULTADOS_*.csv é lido, em streaming puro Zero-PII)."
        ),
    )
    parser.add_argument(
        "--enrich-dir",
        type=Path,
        default=None,
        help=(
            "Diretório contendo shards escolas-{UF}.json.gz e escolas-manifest.json "
            "existentes para enriquecer com --enem-dir sem recompilar Censo/IDEB."
        ),
    )
    parser.add_argument(
        "--enem-years",
        type=str,
        default="2024,2025",
        help="Anos ENEM a acoplar separados por vírgula (padrão: 2024,2025).",
    )
    args = parser.parse_args(argv)

    if args.enrich_dir is not None:
        if args.enem_dir is None:
            parser.error("--enrich-dir exige --enem-dir.")
        manifest = enrich_escolas_shards_with_enem(
            enrich_dir=args.enrich_dir,
            enem_dir=args.enem_dir,
            output_dir=args.output_dir,
            package_manifest_path=args.package_manifest,
            years=parse_enem_years(args.enem_years),
            generated_at=args.generated_at,
        )
    else:
        default_pkg_manifest = (
            args.package_manifest
            if args.package_manifest is not None
            else Path("src/estudante_br/data/catalogs/escolas-manifest.json")
        )
        manifest = compile_escolas_from_cache(
            cache_dir=args.cache_dir,
            output_dir=args.output_dir,
            package_manifest_path=default_pkg_manifest,
            enem_dir=args.enem_dir,
            enem_years=parse_enem_years(args.enem_years),
            release_tag=args.release_tag,
            generated_at=args.generated_at,
        )
    max_uf = max(manifest["ufs"].values(), key=lambda u: int(u["size_bytes"]))
    enem_note = ""
    if "enem_escolas_total" in manifest:
        enem_note = (
            f" | ENEM {manifest.get('enem_anos')}: "
            f"{manifest['enem_escolas_total']:,} escolas (n >= {manifest.get('enem_min_n', 10)})"
        )
    print(
        f"Escolas compiladas: {manifest['total_escolas']:,} escolas ativas em "
        f"{manifest['total_ufs']} UFs | maior shard: {max_uf['filename']} "
        f"({max_uf['size_bytes']:,} bytes){enem_note}"
    )
    return 0


__all__ = [
    "CENSO_2024_URL",
    "DEFAULT_ESCOLAS_RELEASE_TAG",
    "ENEM_ESCOLAS_ALLOWED_YEARS",
    "ENEM_ESCOLAS_AREAS",
    "ENEM_ESCOLAS_FORMAT",
    "ESCOLAS_SCHEMA_VERSION",
    "ESCOLA_SHARD_WARN_RATIO",
    "IDEB_AF_2025_URL",
    "IDEB_AI_2025_URL",
    "IDEB_EM_2025_URL",
    "MAX_ESCOLA_SHARD_BYTES",
    "MIN_ENEM_ESCOLA_N",
    "EnemSchoolStats",
    "ScoreTriple",
    "attach_enem_to_shards",
    "compile_enem_escolas_from_csv",
    "compile_enem_escolas_from_dir",
    "compile_escolas_from_cache",
    "compile_escolas_shards_from_rows",
    "decode_enem_shard_payload",
    "discover_enem_resultados_csv",
    "encode_enem_shard_payload",
    "encode_etapas_mask",
    "encode_recursos_mask",
    "enrich_escolas_shards_with_enem",
    "extract_xlsx_from_zip",
    "merge_ideb_maps",
    "parse_enem_years",
    "parse_ideb_xlsx",
    "parse_optional_ideb",
    "write_escolas_shards_and_manifest",
]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
