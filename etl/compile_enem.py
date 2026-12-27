"""Compilador ETL puro (Python 3.12 stdlib) dos microdados ENEM 2023-2025.

Gera artefatos determinísticos, Zero-PII e Zero-Copyright sem depender de
``duckdb``, ``numpy``, ``pandas`` ou ``openpyxl``.

- Trata a mudança de schema: ``MICRODADOS_ENEM_2023.csv`` vs.
  ``PARTICIPANTES_2024/2025.csv`` + ``RESULTADOS_2024/2025.csv`` (sem join).
- Recorta ``TX_GABARITO_LC`` (50 -> 45 chars) conforme ``TP_LINGUA``.
- Aplica filtro duplo de itens anulados (``IN_ITEM_ABAN == '1'`` ou ``'X'``).
- Valida alinhamento ``ITENS_PROVA`` <-> ``TX_GABARITO_*`` com assert explícito.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import math
import sys
import time
from array import array
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from etl.schema import (
    FORBIDDEN_PII_KEYS,
    parse_int,
    write_manifest,
)
from etl.schema import (
    assert_zero_pii as _assert_zero_pii,
)

ENEM_SCHEMA_VERSION = "1.0"
AREAS: tuple[str, ...] = ("LC", "CH", "CN", "MT")
AREA_POSITION_OFFSETS: dict[str, int] = {
    "LC": 1,
    "CH": 46,
    "CN": 91,
    "MT": 136,
}
AREA_NUM_ITEMS = 45
LC_FULL_GABARITO_LEN = 50
LC_LANG_POS_COUNT = 5

SCORE_BANDS: tuple[str, ...] = ("<500", "500-600", "600-700", "700-800", "800+")
MARK_CHARS: tuple[str, ...] = ("A", "B", "C", "D", "E", ".", "*")
MARK_CHAR_INDEX: dict[str, int] = {ch: idx for idx, ch in enumerate(MARK_CHARS)}
FATIGUE_BLOCKS: tuple[tuple[int, int], ...] = ((1, 15), (16, 30), (31, 45))
TRI_QUANTILES: tuple[tuple[str, float], ...] = (
    ("p10", 0.10),
    ("p25", 0.25),
    ("p50", 0.50),
    ("p75", 0.75),
    ("p90", 0.90),
)
DEFAULT_PERCENTILES: tuple[float, ...] = (*[float(p) for p in range(1, 100)], 99.5)
MIN_AGG_COUNT = 10
SCORE_HIST_SCALE = 10
SCORE_HIST_MAX_BIN = 10_000  # 1000.0 * 10
REDACAO_COMP_BINS = 11  # 0, 20, 40, ..., 200
DEFAULT_YEARS: tuple[int, ...] = (2023, 2024, 2025)
ONLY_CHOICES: tuple[str, ...] = (
    "curves",
    "percentiles",
    "items",
    "cadernos",
    "skills",
    "redacao",
    "manifest",
)

UFS_BR: tuple[str, ...] = (
    "AC",
    "AL",
    "AM",
    "AP",
    "BA",
    "CE",
    "DF",
    "ES",
    "GO",
    "MA",
    "MG",
    "MS",
    "MT",
    "PA",
    "PB",
    "PE",
    "PI",
    "PR",
    "RJ",
    "RN",
    "RO",
    "RR",
    "RS",
    "SC",
    "SE",
    "SP",
    "TO",
)
UFS_BR_SET: frozenset[str] = frozenset(UFS_BR)


KnownMismatchKey = tuple[int, str, int]  # (year, area, co_item)


@dataclass(frozen=True)
class YearInputFiles:
    """Arquivos de entrada localizados para uma edição do ENEM."""

    year: int
    schema: Literal["legacy_2023", "split_2024_plus"]
    itens_prova_path: Path
    results_path: Path
    participantes_path: Path | None


@dataclass(frozen=True)
class ItemMeta:
    """Metadados Zero-Copyright de um item em ``ITENS_PROVA_<ano>.csv``."""

    area: str
    co_prova: str
    co_posicao: int
    rel_index: int  # 0..44 dentro da área
    tp_lingua: str  # "0", "1" ou ""
    co_item: int
    tx_gabarito: str
    co_habilidade: int | None
    in_item_aban: bool
    tx_motivo_aban: str
    param_a: float | None
    param_b: float | None
    param_c: float | None
    tx_cor: str
    in_item_adaptado: bool

    @property
    def is_annulled(self) -> bool:
        """True quando anulado por ``IN_ITEM_ABAN == 1`` ou gabarito ``'X'``."""
        return self.in_item_aban or self.tx_gabarito == "X"


@dataclass
class AlignmentReport:
    """Resumo auditável (Zero-PII) do alinhamento ``ITENS_PROVA`` <-> ``TX_GABARITO``."""

    year: int
    checked_rows: int = 0
    checked_positions: int = 0
    abandoned_mismatches: int = 0
    known_override_mismatches: int = 0
    real_mismatches: int = 0
    missing_prova_lookups: int = 0
    samples: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "year": self.year,
            "checked_rows": self.checked_rows,
            "checked_positions": self.checked_positions,
            "abandoned_mismatches": self.abandoned_mismatches,
            "known_override_mismatches": self.known_override_mismatches,
            "real_mismatches": self.real_mismatches,
            "missing_prova_lookups": self.missing_prova_lookups,
            "samples": list(self.samples),
        }


class AlignmentMismatchError(ValueError):
    """Erro explícito quando há divergência real entre ``ITENS_PROVA`` e ``TX_GABARITO``."""

    def __init__(self, report: AlignmentReport) -> None:
        self.report = report
        preview = json.dumps(report.samples[:5], ensure_ascii=False)
        super().__init__(
            f"Alinhamento falhou em ENEM {report.year}: "
            f"real_mismatches={report.real_mismatches}, "
            f"missing_prova_lookups={report.missing_prova_lookups}, "
            f"checked_rows={report.checked_rows} "
            f"(abandoned_mismatches={report.abandoned_mismatches}, "
            f"known_overrides={report.known_override_mismatches}). "
            f"Amostras={preview}"
        )


def _parse_optional_float(raw: str) -> float | None:
    text = raw.strip()
    if not text:
        return None
    try:
        val = float(text.replace(",", "."))
    except ValueError:
        return None
    if not math.isfinite(val):
        return None
    return val


def _candidate_dados_dirs(input_dir: Path, year: int) -> list[Path]:
    return [
        input_dir / f"microdados_enem_{year}" / "DADOS",
        input_dir / f"microdados_enem_{year}",
        input_dir / "DADOS",
        input_dir,
    ]


def discover_year_files(input_dir: Path, year: int) -> YearInputFiles:
    """Localiza os CSVs oficiais de uma edição sem executar join entre tabelas.

    - Schema legado (``<= 2023``): ``MICRODADOS_ENEM_<ano>.csv`` + ``ITENS_PROVA_<ano>.csv``.
    - Schema particionado (``>= 2024``): ``RESULTADOS_<ano>.csv`` +
      ``PARTICIPANTES_<ano>.csv`` (opcional se só resultados forem necessários) +
      ``ITENS_PROVA_<ano>.csv``.
    """
    dados_dir: Path | None = None
    for cand in _candidate_dados_dirs(input_dir, year):
        if (cand / f"ITENS_PROVA_{year}.csv").exists():
            dados_dir = cand
            break
    if dados_dir is None:
        raise FileNotFoundError(
            f"ITENS_PROVA_{year}.csv não encontrado em {input_dir} "
            f"(tentado microdados_enem_{year}/DADOS, DADOS e raiz)."
        )

    itens_path = dados_dir / f"ITENS_PROVA_{year}.csv"
    legacy_path = dados_dir / f"MICRODADOS_ENEM_{year}.csv"
    resultados_path = dados_dir / f"RESULTADOS_{year}.csv"
    participantes_path = dados_dir / f"PARTICIPANTES_{year}.csv"

    if legacy_path.exists():
        return YearInputFiles(
            year=year,
            schema="legacy_2023",
            itens_prova_path=itens_path,
            results_path=legacy_path,
            participantes_path=None,
        )
    if resultados_path.exists():
        return YearInputFiles(
            year=year,
            schema="split_2024_plus",
            itens_prova_path=itens_path,
            results_path=resultados_path,
            participantes_path=participantes_path if participantes_path.exists() else None,
        )
    raise FileNotFoundError(
        f"Arquivo de resultados ENEM {year} não encontrado em {dados_dir} "
        f"(esperado MICRODADOS_ENEM_{year}.csv ou RESULTADOS_{year}.csv)."
    )


def trim_lc_gabarito(gab: str, tp_lingua: str) -> str:
    """Recorta ``TX_GABARITO_LC`` de 50 para 45 caracteres segundo ``TP_LINGUA``.

    - ``TP_LINGUA == '0'`` (Inglês): ``gab[:5] + gab[10:50]``
    - ``TP_LINGUA == '1'`` (Espanhol): ``gab[5:10] + gab[10:50]``
    """
    cleaned = gab.strip().upper()
    if len(cleaned) == AREA_NUM_ITEMS:
        return cleaned
    if len(cleaned) != LC_FULL_GABARITO_LEN:
        raise ValueError(
            f"TX_GABARITO_LC com comprimento inválido: {len(cleaned)} (esperado 50 ou 45)."
        )
    ling = tp_lingua.strip()
    if ling == "0":
        return cleaned[:5] + cleaned[10:50]
    if ling == "1":
        return cleaned[5:10] + cleaned[10:50]
    raise ValueError(f"TP_LINGUA inválido para recorte de TX_GABARITO_LC: {tp_lingua!r}.")


def is_item_annulled(
    in_item_aban: bool | str | int,
    tx_gabarito_item: str,
    tx_gabarito_row: str = "",
) -> bool:
    """Filtro duplo de anulação: ``IN_ITEM_ABAN == '1'`` OU gabarito contém ``'X'``."""
    aban = in_item_aban is True or str(in_item_aban).strip() == "1"
    return aban or tx_gabarito_item.strip().upper() == "X" or tx_gabarito_row.strip().upper() == "X"


def item_lookup_key(area: str, rel_index: int, tp_lingua: str) -> tuple[int, str]:
    """Chave interna ``(rel_index, lingua_key)`` para indexar itens de uma prova."""
    if area == "LC" and rel_index < LC_LANG_POS_COUNT:
        return (rel_index, tp_lingua.strip())
    return (rel_index, "")


ItensProvaMap = dict[tuple[str, str], dict[tuple[int, str], ItemMeta]]


def load_itens_prova(path: Path) -> ItensProvaMap:
    """Lê ``ITENS_PROVA_<ano>.csv`` (latin-1, ``;``) por ``(SG_AREA, CO_PROVA)``."""
    result: ItensProvaMap = {}
    with path.open("r", encoding="latin-1", newline="") as fh:
        reader = csv.DictReader(fh, delimiter=";")
        required = {
            "CO_POSICAO",
            "SG_AREA",
            "CO_ITEM",
            "TX_GABARITO",
            "CO_HABILIDADE",
            "IN_ITEM_ABAN",
            "TX_MOTIVO_ABAN",
            "NU_PARAM_A",
            "NU_PARAM_B",
            "NU_PARAM_C",
            "TX_COR",
            "CO_PROVA",
            "TP_LINGUA",
            "IN_ITEM_ADAPTADO",
        }
        headers = set(reader.fieldnames or ())
        missing = sorted(required - headers)
        if missing:
            raise ValueError(f"Colunas ausentes em {path.name}: {missing}")

        for row in reader:
            area = (row["SG_AREA"] or "").strip().upper()
            if area not in AREA_POSITION_OFFSETS:
                continue
            co_prova = (row["CO_PROVA"] or "").strip()
            co_posicao = parse_int(row["CO_POSICAO"])
            offset = AREA_POSITION_OFFSETS[area]
            rel_index = co_posicao - offset
            if not (0 <= rel_index < AREA_NUM_ITEMS):
                raise ValueError(
                    f"CO_POSICAO fora da faixa esperada em {path.name}: "
                    f"area={area}, co_prova={co_prova}, pos={co_posicao}."
                )
            tp_lingua = (row["TP_LINGUA"] or "").strip()
            hab_raw = (row["CO_HABILIDADE"] or "").strip()
            co_habilidade = parse_int(hab_raw) if hab_raw else None
            tx_gab = (row["TX_GABARITO"] or "").strip().upper()
            in_aban = (row["IN_ITEM_ABAN"] or "").strip() == "1"
            in_adapt = (row["IN_ITEM_ADAPTADO"] or "").strip() == "1"
            meta = ItemMeta(
                area=area,
                co_prova=co_prova,
                co_posicao=co_posicao,
                rel_index=rel_index,
                tp_lingua=tp_lingua,
                co_item=parse_int(row["CO_ITEM"]),
                tx_gabarito=tx_gab,
                co_habilidade=co_habilidade,
                in_item_aban=in_aban,
                tx_motivo_aban=(row["TX_MOTIVO_ABAN"] or "").strip(),
                param_a=_parse_optional_float(row["NU_PARAM_A"] or ""),
                param_b=_parse_optional_float(row["NU_PARAM_B"] or ""),
                param_c=_parse_optional_float(row["NU_PARAM_C"] or ""),
                tx_cor=(row["TX_COR"] or "").strip().upper(),
                in_item_adaptado=in_adapt,
            )
            prova_items = result.setdefault((area, co_prova), {})
            prova_items[item_lookup_key(area, rel_index, tp_lingua)] = meta
    return result


def extract_prova_colors(itens_map: ItensProvaMap) -> dict[str, dict[str, Any]]:
    """Extrai mapa compacto Zero-Copyright ``CO_PROVA -> {area, cor, adaptada}``."""
    out: dict[str, dict[str, Any]] = {}
    for (area, co_prova), items in sorted(itens_map.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        first = next(iter(items.values()), None)
        if first is None:
            continue
        is_adapt = any(item.in_item_adaptado for item in items.values())
        out[co_prova] = {
            "area": area,
            "cor": first.tx_cor,
            "adaptada": is_adapt,
        }
    return out


def load_known_mismatches(path: Path) -> frozenset[KnownMismatchKey]:
    """Lê allowlist JSON auditada ``[{"year": 2025, "area": "LC", "co_item": 158737}]``."""
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise ValueError("Arquivo de known-mismatches deve ser uma lista JSON.")
    keys: set[KnownMismatchKey] = set()
    for entry in raw:
        if not isinstance(entry, dict):
            raise ValueError("Cada entrada de known-mismatches deve ser um objeto JSON.")
        keys.add((int(entry["year"]), str(entry["area"]).strip().upper(), int(entry["co_item"])))
    return frozenset(keys)


def check_row_alignment(
    *,
    report: AlignmentReport,
    area: str,
    co_prova: str,
    gab45: str,
    tp_lingua: str,
    prova_items: dict[tuple[int, str], ItemMeta] | None,
    known_mismatches: frozenset[KnownMismatchKey] = frozenset(),
    max_samples: int = 20,
) -> None:
    """Confere alinhamento posição-a-posição de uma prova contra ``ITENS_PROVA``."""
    if prova_items is None:
        report.missing_prova_lookups += 1
        return
    if len(gab45) != AREA_NUM_ITEMS:
        report.real_mismatches += 1
        if len(report.samples) < max_samples:
            report.samples.append(
                {
                    "year": report.year,
                    "area": area,
                    "co_prova": co_prova,
                    "reason": f"invalid_gab_len:{len(gab45)}",
                }
            )
        return

    report.checked_rows += 1
    for rel_idx in range(AREA_NUM_ITEMS):
        key = item_lookup_key(area, rel_idx, tp_lingua)
        meta = prova_items.get(key)
        gg = gab45[rel_idx]
        if meta is None:
            report.real_mismatches += 1
            if len(report.samples) < max_samples:
                report.samples.append(
                    {
                        "year": report.year,
                        "area": area,
                        "co_prova": co_prova,
                        "rel_index": rel_idx,
                        "tp_lingua": tp_lingua if area == "LC" and rel_idx < 5 else "",
                        "reason": "missing_item_meta",
                    }
                )
            continue

        report.checked_positions += 1
        if meta.tx_gabarito == gg:
            continue

        if is_item_annulled(meta.in_item_aban, meta.tx_gabarito, gg):
            report.abandoned_mismatches += 1
            continue

        if (report.year, area, meta.co_item) in known_mismatches:
            report.known_override_mismatches += 1
            continue

        report.real_mismatches += 1
        if len(report.samples) < max_samples:
            report.samples.append(
                {
                    "year": report.year,
                    "area": area,
                    "co_prova": co_prova,
                    "co_posicao": meta.co_posicao,
                    "co_item": meta.co_item,
                    "tp_lingua": meta.tp_lingua,
                    "gab_item": meta.tx_gabarito,
                    "gab_row": gg,
                    "in_item_aban": meta.in_item_aban,
                }
            )


def assert_alignment(report: AlignmentReport, *, strict: bool = True) -> None:
    """Falha em modo estrito se houver ``real_mismatch`` ou lookup totalmente ausente."""
    if not strict:
        return
    if report.real_mismatches > 0 or (
        report.missing_prova_lookups > 0 and report.checked_rows == 0
    ):
        raise AlignmentMismatchError(report)


def score_valid_hits(
    resp45: str,
    gab45: str,
    prova_items: dict[tuple[int, str], ItemMeta],
    area: str,
    tp_lingua: str,
) -> int:
    """Conta acertos válidos ignorando posições anuladas (filtro duplo)."""
    if len(resp45) != AREA_NUM_ITEMS or len(gab45) != AREA_NUM_ITEMS:
        return 0
    hits = 0
    for rel_idx in range(AREA_NUM_ITEMS):
        meta = prova_items.get(item_lookup_key(area, rel_idx, tp_lingua))
        gg = gab45[rel_idx]
        if meta is None or is_item_annulled(meta.in_item_aban, meta.tx_gabarito, gg):
            continue
        if resp45[rel_idx] == gg:
            hits += 1
    return hits


# ---------------------------------------------------------------------------
# Histogramas inteiros exatos (array('I')) e utilitários de faixa/quantil
# ---------------------------------------------------------------------------


def _new_score_hist() -> array[int]:
    return array("I", [0] * (SCORE_HIST_MAX_BIN + 1))


def parse_enem_score_tenths(raw: str) -> int | None:
    """Converte nota ENEM (0.0..1000.0) em décimos inteiros (0..10000)."""
    text = raw.strip()
    if not text:
        return None
    try:
        val = float(text.replace(",", "."))
    except ValueError:
        return None
    if math.isnan(val) or math.isinf(val) or val < 0.0 or val > 1000.0:
        return None
    tenths = round(val * SCORE_HIST_SCALE)
    if tenths < 0 or tenths > SCORE_HIST_MAX_BIN:
        return None
    return tenths


def score_band_index(score_tenths: int) -> int:
    """Índice da faixa ``<500, 500-600, 600-700, 700-800, 800+``."""
    if score_tenths < 5000:
        return 0
    if score_tenths < 6000:
        return 1
    if score_tenths < 7000:
        return 2
    if score_tenths < 8000:
        return 3
    return 4


def score_band(score_tenths: int) -> str:
    """Rótulo textual da faixa de nota ENEM."""
    return SCORE_BANDS[score_band_index(score_tenths)]


def _hist_value_at_rank(hist: array[int], rank: int) -> int:
    """Valor do bin na ordem estatística 0-indexada ``rank``."""
    acc = 0
    for score_bin, count in enumerate(hist):
        if count:
            acc += count
            if acc > rank:
                return score_bin
    return SCORE_HIST_MAX_BIN


def histogram_min_max(
    hist: array[int],
    *,
    scale: float = float(SCORE_HIST_SCALE),
) -> tuple[float, float] | None:
    """Retorna ``(min, max)`` exatos do histograma ou ``None`` se vazio."""
    min_bin: int | None = None
    max_bin: int | None = None
    for score_bin, count in enumerate(hist):
        if count:
            if min_bin is None:
                min_bin = score_bin
            max_bin = score_bin
    if min_bin is None or max_bin is None:
        return None
    return (round(min_bin / scale, 1), round(max_bin / scale, 1))


def histogram_quantile(
    hist: array[int],
    total: int,
    q: float,
    *,
    scale: float = float(SCORE_HIST_SCALE),
) -> float | None:
    """Quantil exato por interpolação linear em histograma inteiro (0 <= q <= 1)."""
    if total <= 0:
        return None
    if q <= 0.0:
        mm = histogram_min_max(hist, scale=scale)
        return mm[0] if mm is not None else None
    if q >= 1.0:
        mm = histogram_min_max(hist, scale=scale)
        return mm[1] if mm is not None else None
    pos = q * (total - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    v_lo = _hist_value_at_rank(hist, lo)
    if lo == hi:
        return round(v_lo / scale, 1)
    v_hi = _hist_value_at_rank(hist, hi)
    interp = v_lo + (v_hi - v_lo) * (pos - lo)
    return round(interp / scale, 1)


def histogram_quantiles_batch(
    hist: array[int],
    total: int,
    quantiles: Iterable[float],
    *,
    scale: float = float(SCORE_HIST_SCALE),
) -> list[float]:
    """Calcula vários quantis em **uma única varredura** do histograma."""
    if total <= 0:
        return []
    q_list = list(quantiles)
    if not q_list:
        return []
    order = sorted(range(len(q_list)), key=lambda i: q_list[i])
    targets: list[tuple[int, int, float]] = []
    for orig_idx in order:
        q = min(1.0, max(0.0, q_list[orig_idx]))
        pos = q * (total - 1)
        targets.append((orig_idx, math.floor(pos), pos))

    # Mapeia cada rank inteiro necessário -> valor bin em uma única passagem.
    needed_ranks = sorted({r for _, lo, pos in targets for r in (lo, math.ceil(pos))})
    rank_vals: dict[int, int] = {}
    t_idx = 0
    acc = 0
    n_ranks = len(needed_ranks)
    for score_bin, count in enumerate(hist):
        if count == 0:
            continue
        acc += count
        while t_idx < n_ranks and acc > needed_ranks[t_idx]:
            rank_vals[needed_ranks[t_idx]] = score_bin
            t_idx += 1
        if t_idx >= n_ranks:
            break

    out = [0.0] * len(q_list)
    for orig_idx, lo, pos in targets:
        hi = math.ceil(pos)
        v_lo = rank_vals[lo]
        if lo == hi:
            out[orig_idx] = round(v_lo / scale, 1)
        else:
            v_hi = rank_vals[hi]
            out[orig_idx] = round((v_lo + (v_hi - v_lo) * (pos - lo)) / scale, 1)
    return out


# ---------------------------------------------------------------------------
# Acumulador em streaming (single pass, Zero-PII)
# ---------------------------------------------------------------------------


PERCENTILE_METRICS: tuple[str, ...] = ("LC", "CH", "CN", "MT", "RED", "MEDIA_5")
REDACAO_STATUS_LABELS: dict[str, str] = {
    "1": "Sem problemas",
    "2": "Anulada",
    "3": "Cópia texto motivador",
    "4": "Em branco",
    "6": "Fuga ao tema",
    "7": "Não atendimento ao tipo textual",
    "8": "Texto insuficiente",
    "9": "Parte desconectada",
    "ausente": "Ausente/sem status",
}
REDACAO_BAND_LABELS: tuple[str, ...] = ("<500", "500-600", "600-700", "700-800", "800+")


@dataclass
class _ItemBandStats:
    """Contagens exatas de marcações ``A, B, C, D, E, ., *`` por faixa de nota."""

    counts: list[list[int]] = field(default_factory=lambda: [[0] * 7 for _ in SCORE_BANDS])

    def add(self, band_idx: int, char: str) -> None:
        m_idx = MARK_CHAR_INDEX.get(char)
        if m_idx is not None:
            self.counts[band_idx][m_idx] += 1


@dataclass
class _LanguageStats:
    """Acumulador comparativo Inglês (0) vs Espanhol (1) em LC."""

    n: int = 0
    score_sum_tenths: int = 0
    hits_sum: int = 0
    score_hist: array[int] = field(default_factory=_new_score_hist)


@dataclass
class _RedacaoStats:
    """Estatísticas agregadas de Redação (C1-C5, status, AV1..AV4)."""

    has_av_columns: bool = False
    total_rows: int = 0
    status_counts: dict[str, int] = field(default_factory=dict)
    valid_n: int = 0
    total_sum: int = 0
    comp_sums: list[int] = field(default_factory=lambda: [0] * 5)
    comp_bins: list[list[int]] = field(
        default_factory=lambda: [[0] * REDACAO_COMP_BINS for _ in range(5)]
    )
    band_n: list[int] = field(default_factory=lambda: [0] * len(REDACAO_BAND_LABELS))
    band_comp_sums: list[list[int]] = field(
        default_factory=lambda: [[0] * 5 for _ in REDACAO_BAND_LABELS]
    )
    band_comp_n: list[list[int]] = field(
        default_factory=lambda: [[0] * 5 for _ in REDACAO_BAND_LABELS]
    )
    av_evaluated_n: int = 0
    av3_n: int = 0
    av3_val_n: int = 0
    av4_n: int = 0
    av4_val_n: int = 0
    av1_sum: int = 0
    av1_n: int = 0
    av2_sum: int = 0
    av2_n: int = 0
    av3_sum: int = 0
    av4_sum: int = 0
    div_total_n: int = 0
    div_total_pairs_n: int = 0
    div_status_n: int = 0
    div_status_pairs_n: int = 0
    div_comp_n: list[int] = field(default_factory=lambda: [0] * 5)
    div_comp_pairs_n: list[int] = field(default_factory=lambda: [0] * 5)


class YearAccumulator:
    """Acumula estatísticas ENEM de uma edição em memória mínima."""

    def __init__(
        self,
        year: int,
        itens_map: ItensProvaMap,
        *,
        enabled: frozenset[str],
    ) -> None:
        self.year = year
        self.itens_map = itens_map
        self.enabled = enabled
        self.alignment = AlignmentReport(year=year)
        self.rows_processed = 0

        self.want_curves = "curves" in enabled
        self.want_percentiles = "percentiles" in enabled
        self.want_items = "items" in enabled or "skills" in enabled
        self.want_skills = "skills" in enabled
        self.want_redacao = "redacao" in enabled

        # curves: (area, acertos) -> hist
        self.curve_hists: dict[tuple[str, int], array[int]] = {}
        self.curve_counts: dict[tuple[str, int], int] = {}

        # percentiles: (metric, scope) -> hist (scope = "BR" ou UF)
        self.pct_hists: dict[tuple[str, str], array[int]] = {}
        self.pct_counts: dict[tuple[str, str], int] = {}

        # items: (area, co_item) -> _ItemBandStats + metadados canônicos
        self.item_stats: dict[tuple[str, int], _ItemBandStats] = {}
        self.item_meta: dict[tuple[str, int], ItemMeta] = {}
        # Itens marcados como anulados ('X') no gabarito da linha (mesmo se IN_ITEM_ABAN == 0)
        self.row_annulled_items: set[tuple[str, int]] = set()
        # Erratas conhecidas auditadas aplicadas neste ano
        self.known_mismatches: frozenset[KnownMismatchKey] = frozenset()

        # fatigue: area -> 3 blocos [n, dot, star]
        self.fatigue: dict[str, list[list[int]]] = {
            area: [[0, 0, 0] for _ in FATIGUE_BLOCKS] for area in AREAS
        }

        # LC comparativo Inglês ("0") vs Espanhol ("1")
        self.lc_lang: dict[str, _LanguageStats] = {
            "0": _LanguageStats(),
            "1": _LanguageStats(),
        }

        # Redação
        self.redacao = _RedacaoStats()

    def _add_curve(self, area: str, hits: int, score_tenths: int) -> None:
        key = (area, hits)
        hist = self.curve_hists.get(key)
        if hist is None:
            hist = _new_score_hist()
            self.curve_hists[key] = hist
            self.curve_counts[key] = 0
        hist[score_tenths] += 1
        self.curve_counts[key] += 1

    def _add_pct(self, metric: str, scope: str, score_tenths: int) -> None:
        key = (metric, scope)
        hist = self.pct_hists.get(key)
        if hist is None:
            hist = _new_score_hist()
            self.pct_hists[key] = hist
            self.pct_counts[key] = 0
        hist[score_tenths] += 1
        self.pct_counts[key] += 1

    def _add_item_mark(self, meta: ItemMeta, band_idx: int, mark: str) -> None:
        key = (meta.area, meta.co_item)
        stats = self.item_stats.get(key)
        if stats is None:
            stats = _ItemBandStats()
            self.item_stats[key] = stats
            self.item_meta[key] = meta
        stats.add(band_idx, mark)


def _col_index(headers: list[str], name: str) -> int:
    try:
        return headers.index(name)
    except ValueError:
        return -1


def _parse_comp_bin(raw: str) -> tuple[int, int] | None:
    """Converte nota de competência (0..200, passo 20) em ``(nota_int, bin_0_10)``."""
    text = raw.strip()
    if not text:
        return None
    try:
        val = round(float(text.replace(",", ".")))
    except ValueError:
        return None
    if val < 0 or val > 200:
        return None
    b = min(REDACAO_COMP_BINS - 1, max(0, round(val / 20)))
    return (val, b)


def _parse_redacao_total_int(raw: str) -> int | None:
    text = raw.strip()
    if not text:
        return None
    try:
        val = round(float(text.replace(",", ".")))
    except ValueError:
        return None
    if val < 0 or val > 1000:
        return None
    return val


def _parse_redacao_row(
    acc: YearAccumulator,
    row: list[str],
    idx_map: dict[str, int],
    *,
    comp_cache: dict[str, tuple[int, int] | None] | None = None,
    tot_cache: dict[str, int | None] | None = None,
) -> None:
    rd = acc.redacao
    rd.total_rows += 1
    row_len = len(row)
    st_idx = idx_map["TP_STATUS_REDACAO"]
    st_raw = row[st_idx].strip() if 0 <= st_idx < row_len else ""
    st_key = st_raw if st_raw else "ausente"
    rd.status_counts[st_key] = rd.status_counts.get(st_key, 0) + 1

    def _get_comp(raw: str) -> tuple[int, int] | None:
        if comp_cache is None:
            return _parse_comp_bin(raw)
        if raw in comp_cache:
            return comp_cache[raw]
        parsed = _parse_comp_bin(raw)
        if len(comp_cache) < 256:
            comp_cache[raw] = parsed
        return parsed

    def _get_tot(raw: str) -> int | None:
        if tot_cache is None:
            return _parse_redacao_total_int(raw)
        if raw in tot_cache:
            return tot_cache[raw]
        parsed = _parse_redacao_total_int(raw)
        if len(tot_cache) < 2048:
            tot_cache[raw] = parsed
        return parsed

    if st_raw == "1":
        tot_idx = idx_map["NU_NOTA_REDACAO"]
        tot = _get_tot(row[tot_idx]) if 0 <= tot_idx < row_len else None
        if tot is not None:
            rd.valid_n += 1
            rd.total_sum += tot
            comp_vals: list[int] = []
            for c_i in range(5):
                ci_idx = idx_map[f"NU_NOTA_COMP{c_i + 1}"]
                parsed = _get_comp(row[ci_idx]) if 0 <= ci_idx < row_len else None
                if parsed is not None:
                    val, b = parsed
                    rd.comp_sums[c_i] += val
                    rd.comp_bins[c_i][b] += 1
                    comp_vals.append(val)
                else:
                    comp_vals.append(-1)
            if tot > 0:
                b_idx = score_band_index(tot * SCORE_HIST_SCALE)
                rd.band_n[b_idx] += 1
                for c_i, cv in enumerate(comp_vals):
                    if cv >= 0:
                        rd.band_comp_sums[b_idx][c_i] += cv
                        rd.band_comp_n[b_idx][c_i] += 1

    if not rd.has_av_columns:
        return

    av1_s_idx = idx_map["TP_STATUS_REDACAO_AV1"]
    av2_s_idx = idx_map["TP_STATUS_REDACAO_AV2"]
    av3_s_idx = idx_map["TP_STATUS_REDACAO_AV3"]
    av4_s_idx = idx_map["TP_STATUS_REDACAO_AV4"]
    av1_s = row[av1_s_idx].strip() if 0 <= av1_s_idx < row_len else ""
    av2_s = row[av2_s_idx].strip() if 0 <= av2_s_idx < row_len else ""
    av3_s = row[av3_s_idx].strip() if 0 <= av3_s_idx < row_len else ""
    av4_s = row[av4_s_idx].strip() if 0 <= av4_s_idx < row_len else ""

    if not av1_s and not av2_s:
        return
    rd.av_evaluated_n += 1
    if av1_s and av2_s:
        rd.div_status_pairs_n += 1
        if av1_s != av2_s:
            rd.div_status_n += 1

    av1_n_idx = idx_map["NU_NOTA_AV1"]
    av2_n_idx = idx_map["NU_NOTA_AV2"]
    av3_n_idx = idx_map["NU_NOTA_AV3"]
    av4_n_idx = idx_map["NU_NOTA_AV4"]
    av1_val = _get_tot(row[av1_n_idx]) if 0 <= av1_n_idx < row_len else None
    av2_val = _get_tot(row[av2_n_idx]) if 0 <= av2_n_idx < row_len else None
    av3_val = _get_tot(row[av3_n_idx]) if 0 <= av3_n_idx < row_len else None
    av4_val = _get_tot(row[av4_n_idx]) if 0 <= av4_n_idx < row_len else None

    if av1_val is not None:
        rd.av1_n += 1
        rd.av1_sum += av1_val
    if av2_val is not None:
        rd.av2_n += 1
        rd.av2_sum += av2_val
    if av1_val is not None and av2_val is not None:
        rd.div_total_pairs_n += 1
        if abs(av1_val - av2_val) > 100:
            rd.div_total_n += 1

    for c_i in range(5):
        c1_idx = idx_map[f"NU_NOTA_COMP{c_i + 1}_AV1"]
        c2_idx = idx_map[f"NU_NOTA_COMP{c_i + 1}_AV2"]
        c1 = _get_comp(row[c1_idx]) if 0 <= c1_idx < row_len else None
        c2 = _get_comp(row[c2_idx]) if 0 <= c2_idx < row_len else None
        if c1 is not None and c2 is not None:
            rd.div_comp_pairs_n[c_i] += 1
            if abs(c1[0] - c2[0]) > 80:
                rd.div_comp_n[c_i] += 1

    if av3_s or av3_val is not None:
        rd.av3_n += 1
        if av3_val is not None:
            rd.av3_val_n += 1
            rd.av3_sum += av3_val
    if av4_s or av4_val is not None:
        rd.av4_n += 1
        if av4_val is not None:
            rd.av4_val_n += 1
            rd.av4_sum += av4_val


def _process_redacao_row(
    acc: YearAccumulator,
    row: list[str],
    idx_map: dict[str, int],
) -> None:
    _parse_redacao_row(acc, row, idx_map)


_AlignCacheEntry = tuple[str, int, int, int, int, int, int]
_ItemBandSlot = tuple[int, list[int]]
_ActiveSlot = tuple[int, str, list[int] | None]
_PrecompEntry = tuple[tuple[tuple[_ItemBandSlot, ...], ...], tuple[_ActiveSlot, ...]]


def stream_year_results(
    year_files: YearInputFiles,
    *,
    enabled: frozenset[str],
    sample_limit: int = 0,
    strict_alignment: bool = True,
    known_mismatches: frozenset[KnownMismatchKey] = frozenset(),
    skip_data: bool = False,
) -> YearAccumulator:
    """Executa passagem única em streaming sobre ``MICRODADOS_2023`` ou ``RESULTADOS_2024+``."""
    t_start = time.monotonic()
    print(
        f"[compile_enem] {year_files.year}: carregando {year_files.itens_prova_path.name}...",
        file=sys.stderr,
        flush=True,
    )
    itens_map = load_itens_prova(year_files.itens_prova_path)
    effective_enabled = frozenset() if skip_data else enabled
    acc = YearAccumulator(year_files.year, itens_map, enabled=effective_enabled)
    acc.known_mismatches = known_mismatches

    want_curves = acc.want_curves
    want_percentiles = acc.want_percentiles
    want_items = acc.want_items
    want_skills = acc.want_skills
    want_redacao = acc.want_redacao

    mark_get = MARK_CHAR_INDEX.get
    score_cache: dict[str, int | None] = {"": None}
    comp_cache: dict[str, tuple[int, int] | None] = {"": None}
    tot_cache: dict[str, int | None] = {"": None}
    align_cache: dict[tuple[str, str, str, str], _AlignCacheEntry] = {}
    precomp_cache: dict[tuple[str, str, str, str], _PrecompEntry] = {}

    alignment = acc.alignment
    add_curve = acc._add_curve
    add_pct = acc._add_pct
    item_stats = acc.item_stats
    item_meta_map = acc.item_meta
    row_annulled_items = acc.row_annulled_items
    lc_lang = acc.lc_lang
    fatigue = acc.fatigue

    with year_files.results_path.open("r", encoding="latin-1", newline="") as fh:
        header_line = fh.readline()
        if not header_line:
            raise ValueError(f"Arquivo vazio ou sem cabeçalho: {year_files.results_path}")
        if '"' in header_line:
            raw_headers = next(csv.reader([header_line], delimiter=";"), [])
        else:
            raw_headers = header_line.rstrip("\r\n").split(";")
        headers = [h.strip() for h in raw_headers]
        if not headers:
            raise ValueError(f"Arquivo vazio ou sem cabeçalho: {year_files.results_path}")

        col_names = [
            "SG_UF_PROVA",
            "TP_LINGUA",
            "TP_STATUS_REDACAO",
            "NU_NOTA_REDACAO",
            "NU_NOTA_COMP1",
            "NU_NOTA_COMP2",
            "NU_NOTA_COMP3",
            "NU_NOTA_COMP4",
            "NU_NOTA_COMP5",
            "TP_STATUS_REDACAO_AV1",
            "TP_STATUS_REDACAO_AV2",
            "TP_STATUS_REDACAO_AV3",
            "TP_STATUS_REDACAO_AV4",
            "NU_NOTA_AV1",
            "NU_NOTA_AV2",
            "NU_NOTA_AV3",
            "NU_NOTA_AV4",
            *[f"NU_NOTA_COMP{i}_AV1" for i in range(1, 6)],
            *[f"NU_NOTA_COMP{i}_AV2" for i in range(1, 6)],
        ]
        for area in AREAS:
            col_names.extend(
                [
                    f"TP_PRESENCA_{area}",
                    f"CO_PROVA_{area}",
                    f"NU_NOTA_{area}",
                    f"TX_RESPOSTAS_{area}",
                    f"TX_GABARITO_{area}",
                ]
            )
        idx_map = {name: _col_index(headers, name) for name in col_names}
        required_av_cols = (
            "TP_STATUS_REDACAO_AV1",
            "TP_STATUS_REDACAO_AV2",
            "TP_STATUS_REDACAO_AV3",
            "TP_STATUS_REDACAO_AV4",
            "NU_NOTA_AV1",
            "NU_NOTA_AV2",
            "NU_NOTA_AV3",
            "NU_NOTA_AV4",
            *[f"NU_NOTA_COMP{i}_AV1" for i in range(1, 6)],
            *[f"NU_NOTA_COMP{i}_AV2" for i in range(1, 6)],
        )
        acc.redacao.has_av_columns = all(idx_map[c] >= 0 for c in required_av_cols)

        uf_idx = idx_map["SG_UF_PROVA"]
        ling_idx = idx_map["TP_LINGUA"]
        red_st_idx = idx_map["TP_STATUS_REDACAO"]
        red_nota_idx = idx_map["NU_NOTA_REDACAO"]
        area_idx = tuple(
            (
                area,
                area == "LC",
                idx_map[f"TP_PRESENCA_{area}"],
                idx_map[f"CO_PROVA_{area}"],
                idx_map[f"NU_NOTA_{area}"],
                idx_map[f"TX_RESPOSTAS_{area}"],
                idx_map[f"TX_GABARITO_{area}"],
                fatigue[area],
            )
            for area in AREAS
        )

        print(
            f"[compile_enem] {year_files.year}: processando {year_files.results_path.name}...",
            file=sys.stderr,
            flush=True,
        )
        rows_processed = 0
        ufs_set = UFS_BR_SET

        for line in fh:
            if not line.rstrip("\r\n"):
                continue
            if sample_limit > 0 and rows_processed >= sample_limit:
                break
            rows_processed += 1
            if rows_processed % 1_000_000 == 0:
                elapsed = time.monotonic() - t_start
                print(
                    f"[compile_enem] {year_files.year}: {rows_processed:,} linhas ({elapsed:.1f}s)",
                    file=sys.stderr,
                    flush=True,
                )

            if '"' in line:
                row = next(csv.reader([line], delimiter=";"))
            else:
                row = line.rstrip("\r\n").split(";")
            row_len = len(row)

            uf = row[uf_idx].strip().upper() if 0 <= uf_idx < row_len else ""
            has_uf = uf in ufs_set
            tp_lingua = row[ling_idx].strip() if 0 <= ling_idx < row_len else ""

            area_score_sum = 0
            area_score_count = 0

            for area, is_lc, pres_i, cp_i, nota_i, resp_i, gab_i, fat_blocks in area_idx:
                if not (0 <= pres_i < row_len) or row[pres_i].strip() != "1":
                    continue
                co_prova = row[cp_i].strip() if 0 <= cp_i < row_len else ""
                gab_raw = row[gab_i].strip().upper() if 0 <= gab_i < row_len else ""
                ling_key = tp_lingua if is_lc else ""
                a_key = (area, co_prova, ling_key, gab_raw)

                cached_align = align_cache.get(a_key)
                if cached_align is None:
                    prova_items = itens_map.get((area, co_prova)) if co_prova else None
                    if not gab_raw:
                        gab45 = ""
                        cached_align = ("", 0, 0, 0, 0, 1, 0)
                        if len(alignment.samples) < 20:
                            alignment.samples.append(
                                {
                                    "year": acc.year,
                                    "area": area,
                                    "co_prova": co_prova,
                                    "reason": "empty_tx_gabarito_for_present",
                                }
                            )
                    else:
                        try:
                            gab45 = trim_lc_gabarito(gab_raw, tp_lingua) if is_lc else gab_raw
                        except ValueError:
                            gab45 = ""
                            cached_align = ("", 0, 0, 0, 0, 1, 0)
                            if len(alignment.samples) < 20:
                                alignment.samples.append(
                                    {
                                        "year": acc.year,
                                        "area": area,
                                        "co_prova": co_prova,
                                        "reason": "trim_lc_error",
                                    }
                                )
                        else:
                            tmp_rep = AlignmentReport(year=acc.year)
                            check_row_alignment(
                                report=tmp_rep,
                                area=area,
                                co_prova=co_prova,
                                gab45=gab45,
                                tp_lingua=tp_lingua,
                                prova_items=prova_items,
                                known_mismatches=known_mismatches,
                            )
                            for samp in tmp_rep.samples:
                                if len(alignment.samples) >= 20:
                                    break
                                alignment.samples.append(samp)
                            cached_align = (
                                gab45,
                                tmp_rep.checked_rows,
                                tmp_rep.checked_positions,
                                tmp_rep.abandoned_mismatches,
                                tmp_rep.known_override_mismatches,
                                tmp_rep.real_mismatches,
                                tmp_rep.missing_prova_lookups,
                            )
                    align_cache[a_key] = cached_align

                gab45, d_rows, d_pos, d_aban, d_known, d_real, d_miss = cached_align
                alignment.checked_rows += d_rows
                alignment.checked_positions += d_pos
                alignment.abandoned_mismatches += d_aban
                alignment.known_override_mismatches += d_known
                alignment.real_mismatches += d_real
                alignment.missing_prova_lookups += d_miss

                if skip_data:
                    continue

                if 0 <= nota_i < row_len:
                    nota_raw = row[nota_i]
                    if nota_raw in score_cache:
                        score_t = score_cache[nota_raw]
                    else:
                        score_t = parse_enem_score_tenths(nota_raw)
                        if len(score_cache) < 20_000:
                            score_cache[nota_raw] = score_t
                else:
                    score_t = None

                if score_t is None:
                    continue

                area_score_sum += score_t
                area_score_count += 1

                if want_percentiles:
                    add_pct(area, "BR", score_t)
                    if has_uf:
                        add_pct(area, uf, score_t)

                if d_miss or len(gab45) != AREA_NUM_ITEMS:
                    continue
                resp = row[resp_i].strip().upper() if 0 <= resp_i < row_len else ""
                if len(resp) != AREA_NUM_ITEMS:
                    continue

                precomp = precomp_cache.get(a_key)
                if precomp is None:
                    prova_items = itens_map[(area, co_prova)]
                    item_counts_refs: list[tuple[int, list[list[int]]]] = []
                    active_list: list[_ActiveSlot] = []
                    for rel_idx in range(AREA_NUM_ITEMS):
                        meta = prova_items.get(item_lookup_key(area, rel_idx, tp_lingua))
                        if meta is None:
                            continue
                        gg = gab45[rel_idx]
                        annulled = meta.is_annulled or gg == "X"
                        if gg == "X":
                            row_annulled_items.add((area, meta.co_item))
                        if want_items:
                            ikey = (area, meta.co_item)
                            st = item_stats.get(ikey)
                            if st is None:
                                st = _ItemBandStats()
                                item_stats[ikey] = st
                                item_meta_map[ikey] = meta
                            item_counts_refs.append((rel_idx, st.counts))
                        if not annulled:
                            blk_ref = (
                                fat_blocks[0 if rel_idx < 15 else (1 if rel_idx < 30 else 2)]
                                if want_skills
                                else None
                            )
                            active_list.append((rel_idx, gg, blk_ref))
                    by_band = (
                        tuple(
                            tuple((r_i, counts[b_idx]) for r_i, counts in item_counts_refs)
                            for b_idx in range(len(SCORE_BANDS))
                        )
                        if want_items
                        else ()
                    )
                    precomp = (by_band, tuple(active_list))
                    precomp_cache[a_key] = precomp

                by_band, active_slots = precomp
                if want_items:
                    band_idx = (
                        0
                        if score_t < 5000
                        else (
                            1
                            if score_t < 6000
                            else (2 if score_t < 7000 else (3 if score_t < 8000 else 4))
                        )
                    )
                    for r_i, band_row in by_band[band_idx]:
                        m_idx = mark_get(resp[r_i])
                        if m_idx is not None:
                            band_row[m_idx] += 1

                hits = 0
                if want_skills:
                    for r_i, gg, fat_blk in active_slots:
                        mk = resp[r_i]
                        assert fat_blk is not None
                        fat_blk[0] += 1
                        if mk == ".":
                            fat_blk[1] += 1
                        elif mk == "*":
                            fat_blk[2] += 1
                        if mk == gg:
                            hits += 1
                elif want_curves:
                    for r_i, gg, _ in active_slots:
                        if resp[r_i] == gg:
                            hits += 1

                if want_curves:
                    add_curve(area, hits, score_t)

                if want_skills and is_lc and tp_lingua in lc_lang:
                    lang_st = lc_lang[tp_lingua]
                    lang_st.n += 1
                    lang_st.score_sum_tenths += score_t
                    lang_st.hits_sum += hits
                    lang_st.score_hist[score_t] += 1

            if skip_data:
                continue

            if want_redacao:
                _parse_redacao_row(
                    acc,
                    row,
                    idx_map,
                    comp_cache=comp_cache,
                    tot_cache=tot_cache,
                )

            if want_percentiles:
                red_st = row[red_st_idx].strip() if 0 <= red_st_idx < row_len else ""
                if red_st == "1" and 0 <= red_nota_idx < row_len:
                    red_raw = row[red_nota_idx]
                    if red_raw in score_cache:
                        red_t = score_cache[red_raw]
                    else:
                        red_t = parse_enem_score_tenths(red_raw)
                        if len(score_cache) < 20_000:
                            score_cache[red_raw] = red_t
                else:
                    red_t = None
                if red_t is not None:
                    add_pct("RED", "BR", red_t)
                    if has_uf:
                        add_pct("RED", uf, red_t)
                    if area_score_count == 4:
                        media_t = round((area_score_sum + red_t) / 5.0)
                        add_pct("MEDIA_5", "BR", media_t)
                        if has_uf:
                            add_pct("MEDIA_5", uf, media_t)

        acc.rows_processed = rows_processed

    elapsed = time.monotonic() - t_start
    print(
        f"[compile_enem] {year_files.year}: concluído {acc.rows_processed:,} linhas "
        f"em {elapsed:.1f}s (cache_align={len(align_cache)}, "
        f"real_mismatches={alignment.real_mismatches}, "
        f"known_overrides={alignment.known_override_mismatches}, "
        f"missing_provas={alignment.missing_prova_lookups})",
        file=sys.stderr,
        flush=True,
    )
    assert_alignment(alignment, strict=strict_alignment)
    return acc


# ---------------------------------------------------------------------------
# Construtores determinísticos de artefatos (Zero-PII & Zero-Copyright)
# ---------------------------------------------------------------------------


def _round_opt(val: float | None, digits: int = 5) -> float | None:
    return round(val, digits) if val is not None else None


def _pct(num: int, den: int, digits: int = 4) -> float | None:
    if den <= 0:
        return None
    return round((num / den) * 100.0, digits)


def build_tri_curves_payload(
    accs: list[YearAccumulator],
    *,
    min_group_n: int = MIN_AGG_COUNT,
    atualizacao: str | None = None,
) -> dict[str, Any]:
    """Constrói curvas detalhadas (JSON) e marcos ``[[pontos]]`` compatíveis com TOML."""
    faixas: list[dict[str, Any]] = []
    agg_hists: dict[tuple[str, int], array[int]] = {}
    agg_counts: dict[tuple[str, int], int] = {}

    for acc in sorted(accs, key=lambda a: a.year):
        for area in AREAS:
            for hits in range(AREA_NUM_ITEMS + 1):
                key = (area, hits)
                n = acc.curve_counts.get(key, 0)
                if n <= 0:
                    continue
                if n < min_group_n:
                    faixas.append(
                        {
                            "ano": acc.year,
                            "area": area,
                            "acertos": hits,
                            "n": None,
                            "suppressed": True,
                        }
                    )
                    continue
                hist = acc.curve_hists[key]
                mm = histogram_min_max(hist)
                assert mm is not None
                qs = histogram_quantiles_batch(hist, n, [q for _, q in TRI_QUANTILES])
                faixas.append(
                    {
                        "ano": acc.year,
                        "area": area,
                        "acertos": hits,
                        "n": n,
                        "min": mm[0],
                        "p10": qs[0],
                        "p25": qs[1],
                        "p50": qs[2],
                        "p75": qs[3],
                        "p90": qs[4],
                        "max": mm[1],
                    }
                )
                ah = agg_hists.get(key)
                if ah is None:
                    ah = _new_score_hist()
                    agg_hists[key] = ah
                    agg_counts[key] = 0
                for b, c in enumerate(hist):
                    if c:
                        ah[b] += c
                agg_counts[key] += n

    # Para compatibilidade estrita com TriEnemFaixasData (extra="forbid"):
    # - acertos == 0 usa ["0.0", "0.0", "0.0"] quando não há amostra agregada suficiente.
    # - acertos > 0 só é emitido se TODAS as 4 áreas tiverem n >= min_group_n (sem fallback "0.0").
    pontos: list[dict[str, Any]] = []
    for hits in range(AREA_NUM_ITEMS + 1):
        if hits == 0:
            entry_zero: dict[str, Any] = {"acertos": 0}
            for area in AREAS:
                key = (area, 0)
                n = agg_counts.get(key, 0)
                if n >= min_group_n:
                    ah = agg_hists[key]
                    mm = histogram_min_max(ah)
                    assert mm is not None
                    med = histogram_quantile(ah, n, 0.50)
                    assert med is not None
                    entry_zero[area.lower()] = [f"{mm[0]:.1f}", f"{med:.1f}", f"{mm[1]:.1f}"]
                else:
                    entry_zero[area.lower()] = ["0.0", "0.0", "0.0"]
            pontos.append(entry_zero)
            continue

        if not all(agg_counts.get((area, hits), 0) >= min_group_n for area in AREAS):
            continue
        entry: dict[str, Any] = {"acertos": hits}
        for area in AREAS:
            key = (area, hits)
            n = agg_counts[key]
            ah = agg_hists[key]
            mm = histogram_min_max(ah)
            assert mm is not None
            med = histogram_quantile(ah, n, 0.50)
            assert med is not None
            entry[area.lower()] = [f"{mm[0]:.1f}", f"{med:.1f}", f"{mm[1]:.1f}"]
        pontos.append(entry)

    years = sorted(a.year for a in accs)
    ed_ref = f"ENEM {years[0]}-{years[-1]} (INEP)" if len(years) > 1 else f"ENEM {years[0]} (INEP)"
    atual = atualizacao or f"{years[-1]}-12"
    return {
        "schema_version": ENEM_SCHEMA_VERSION,
        "min_group_n": min_group_n,
        "meta": {
            "atualizacao": atual,
            "edicoes_referencia": ed_ref,
            "nota": (
                "Distribuição estatística real compilada de microdados públicos INEP "
                f"(filtro duplo de anuladas, corte n >= {min_group_n}). "
                "A nota TRI oficial depende da coerência pedagógica."
            ),
        },
        "pontos": pontos,
        "faixas": faixas,
    }


def _toml_escape(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def render_tri_faixas_toml(payload: dict[str, Any]) -> str:
    """Serializa ``tri_enem_faixas.toml`` 100% compatível com ``TriEnemFaixasData``."""
    meta = payload["meta"]
    lines: list[str] = [
        "# Marcos reais Acertos -> Faixa TRI (ENEM / INEP) — compilado via etl/compile_enem.py",
        "# Compatível com TriEnemFaixasData (extra='forbid'); curvas completas em",
        "# web/data/enem-tri-curvas.json.gz.",
        "",
        "[meta]",
        f"atualizacao = {_toml_escape(str(meta['atualizacao']))}",
        f"edicoes_referencia = {_toml_escape(str(meta['edicoes_referencia']))}",
        f"nota = {_toml_escape(str(meta['nota']))}",
        "",
    ]
    for pt in payload["pontos"]:
        lines.append("[[pontos]]")
        lines.append(f"acertos = {pt['acertos']}")
        for area in ("lc", "ch", "cn", "mt"):
            vals = ", ".join(_toml_escape(str(v)) for v in pt[area])
            lines.append(f"{area} = [{vals}]")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def build_tri_curves_detail_payload(curves_payload: dict[str, Any]) -> dict[str, Any]:
    """Extrai payload JSON compacto ``web/data/enem-tri-curvas.json.gz``."""
    return {
        "schema_version": ENEM_SCHEMA_VERSION,
        "min_group_n": curves_payload["min_group_n"],
        "meta": curves_payload["meta"],
        "faixas": curves_payload["faixas"],
    }


def build_percentiles_payload(
    accs: list[YearAccumulator],
    *,
    min_group_n: int = MIN_AGG_COUNT,
) -> dict[str, Any]:
    """Constrói ECDF ``P1..P99, P99.5`` nacional (``BR``) + 27 UFs com proteção Zero-PII."""
    qs_norm = [p / 100.0 for p in DEFAULT_PERCENTILES]
    anos_out: dict[str, Any] = {}
    for acc in sorted(accs, key=lambda a: a.year):
        metrics_out: dict[str, Any] = {}
        for metric in PERCENTILE_METRICS:
            scopes_out: dict[str, Any] = {}
            suppressed_ufs = 0
            for uf in UFS_BR:
                uf_key = (metric, uf)
                uf_n = acc.pct_counts.get(uf_key, 0)
                if uf_n == 0:
                    continue
                if uf_n < min_group_n:
                    suppressed_ufs += 1
                    scopes_out[uf] = {"n": None, "suppressed": True, "q": None}
                else:
                    scopes_out[uf] = {
                        "n": uf_n,
                        "q": histogram_quantiles_batch(acc.pct_hists[uf_key], uf_n, qs_norm),
                    }

            br_key = (metric, "BR")
            br_n = acc.pct_counts.get(br_key, 0)
            if br_n > 0:
                if br_n < min_group_n:
                    br_entry: dict[str, Any] = {"n": None, "suppressed": True, "q": None}
                else:
                    # Proteção contra recuperação por subtração (differencing):
                    # se exatamente 1 UF for suprimida, omite BR.n.
                    br_entry = {
                        "n": None if suppressed_ufs == 1 else br_n,
                        "q": histogram_quantiles_batch(acc.pct_hists[br_key], br_n, qs_norm),
                    }
                    if suppressed_ufs == 1:
                        br_entry["n_omitted_differencing"] = True
                metrics_out[metric] = {"BR": br_entry, **scopes_out}
            else:
                metrics_out[metric] = scopes_out
        anos_out[str(acc.year)] = metrics_out

    return {
        "schema_version": ENEM_SCHEMA_VERSION,
        "percentis": [int(p) if p.is_integer() else p for p in DEFAULT_PERCENTILES],
        "metricas": list(PERCENTILE_METRICS),
        "min_group_n": min_group_n,
        "nota_zero_pii": (
            f"Agregados com n < {min_group_n} (BR ou UF) são suprimidos sem contagem nem quantis. "
            "Quando exatamente 1 UF é suprimida, BR.n é omitido contra inferência por subtração."
        ),
        "anos": anos_out,
    }


def build_items_payload(
    accs: list[YearAccumulator],
    *,
    min_group_n: int = MIN_AGG_COUNT,
) -> dict[str, Any]:
    """Constrói catálogo Zero-Copyright de itens, cores de caderno, TRI e marcações ``%``."""
    anos_out: dict[str, Any] = {}
    for acc in sorted(accs, key=lambda a: a.year):
        provas = extract_prova_colors(acc.itens_map)
        itens_list: list[dict[str, Any]] = []

        unique_meta: dict[tuple[str, int], ItemMeta] = dict(acc.item_meta)
        for (_, _), pos_map in acc.itens_map.items():
            for meta in pos_map.values():
                unique_meta.setdefault((meta.area, meta.co_item), meta)

        for (area, co_item), meta in sorted(unique_meta.items()):
            band_stats = acc.item_stats.get((area, co_item))
            faixas_pct: dict[str, Any] = {}
            total_resp = 0
            suppressed_bands = 0
            if band_stats is not None:
                for b_i, band_name in enumerate(SCORE_BANDS):
                    row_c = band_stats.counts[b_i]
                    band_tot = sum(row_c)
                    total_resp += band_tot
                    if band_tot == 0:
                        continue
                    if band_tot < min_group_n:
                        suppressed_bands += 1
                        faixas_pct[band_name] = {"n": None, "suppressed": True, "pct": None}
                    else:
                        faixas_pct[band_name] = {
                            "n": band_tot,
                            "pct": {
                                ch: round((row_c[m_i] / band_tot) * 100.0, 2)
                                for m_i, ch in enumerate(MARK_CHARS)
                            },
                        }

            item_suppressed = total_resp > 0 and total_resp < min_group_n
            if item_suppressed:
                n_out: int | None = None
                faixas_out: dict[str, Any] = {}
            elif suppressed_bands == 1:
                n_out = None
                faixas_out = faixas_pct
            else:
                n_out = total_resp
                faixas_out = faixas_pct

            item_entry: dict[str, Any] = {
                "area": area,
                "co_item": co_item,
                "gabarito": meta.tx_gabarito,
                "co_habilidade": meta.co_habilidade,
                "tp_lingua": meta.tp_lingua or None,
                "in_item_aban": meta.in_item_aban,
                "motivo_aban": meta.tx_motivo_aban or None,
                "a": _round_opt(meta.param_a, 5),
                "b": _round_opt(meta.param_b, 5),
                "c": _round_opt(meta.param_c, 5),
                "n_respostas": n_out,
                "faixas": faixas_out,
            }
            if item_suppressed:
                item_entry["suppressed"] = True
            elif suppressed_bands == 1:
                item_entry["n_omitted_differencing"] = True
            itens_list.append(item_entry)

        anos_out[str(acc.year)] = {
            "provas": provas,
            "itens": itens_list,
        }

    return {
        "schema_version": ENEM_SCHEMA_VERSION,
        "min_group_n": min_group_n,
        "marcas": list(MARK_CHARS),
        "faixas": list(SCORE_BANDS),
        "nota_zero_copyright": (
            "Contém exclusivamente metadados psicométricos públicos INEP "
            "(parâmetros TRI, gabarito, habilidade e distribuição % de marcações). "
            "Zero enunciados ou textos de alternativas."
        ),
        "anos": anos_out,
    }


def build_cadernos_payload(
    itens_maps_by_year: Mapping[int, ItensProvaMap],
) -> dict[str, Any]:
    """Constrói mapa compacto e deduplicado ``CO_PROVA -> posições/CO_ITEM``.

    Preserva integralmente ``enem-itens-2023-2025.json.gz`` e seus hashes;
    exporta apenas metadados públicos (``area``, ``cor``, ``adaptada``,
    ``CO_POSICAO``, ``CO_ITEM`` e ``TP_LINGUA``). Zero-PII e Zero-Copyright.
    """
    ordens: list[list[list[int | str | None]]] = []
    ordem_idx: dict[tuple[tuple[int, int, str | None], ...], int] = {}
    anos_out: dict[str, dict[str, dict[str, Any]]] = {}

    for year in sorted(itens_maps_by_year):
        itens_map = itens_maps_by_year[year]
        provas_raw: dict[str, dict[str, Any]] = {}
        for (area, co_prova), pos_map in itens_map.items():
            if co_prova in provas_raw and provas_raw[co_prova]["area"] != area:
                raise ValueError(
                    f"Conflito de CO_PROVA={co_prova} em {year}: "
                    f"áreas {provas_raw[co_prova]['area']} e {area}."
                )
            entry = provas_raw.setdefault(
                co_prova,
                {"area": area, "cor": "", "adaptada": False, "itens": []},
            )
            for meta in pos_map.values():
                if not entry["cor"] and meta.tx_cor:
                    entry["cor"] = meta.tx_cor.strip().upper()
                if meta.in_item_adaptado:
                    entry["adaptada"] = True
                entry["itens"].append((meta.co_posicao, meta.co_item, meta.tp_lingua or None))

        yr_out: dict[str, dict[str, Any]] = {}
        for co_prova in sorted(
            provas_raw,
            key=lambda cp: (0, int(cp)) if cp.isdigit() else (1, cp),
        ):
            info = provas_raw[co_prova]
            seq = sorted(info["itens"], key=lambda t: (t[0], t[2] or "", t[1]))
            sig = tuple(seq)
            idx = ordem_idx.get(sig)
            if idx is None:
                idx = len(ordens)
                ordem_idx[sig] = idx
                ordens.append([[pos, co_item, tp_l] for pos, co_item, tp_l in seq])
            yr_out[co_prova] = {
                "a": info["area"],
                "c": info["cor"],
                "ad": bool(info["adaptada"]),
                "o": idx,
            }
        anos_out[str(year)] = yr_out

    return {
        "schema_version": ENEM_SCHEMA_VERSION,
        "nota_zero_copyright": (
            "Contém exclusivamente o mapeamento público INEP de cadernos "
            "(CO_PROVA, cor, CO_POSICAO, CO_ITEM e TP_LINGUA). "
            "Zero enunciados ou textos de alternativas."
        ),
        "ordens": ordens,
        "anos": anos_out,
    }


def build_skills_payload(
    accs: list[YearAccumulator],
    *,
    min_group_n: int = MIN_AGG_COUNT,
) -> dict[str, Any]:
    """Constrói mapa de habilidades, curva de fadiga e comparativo Inglês vs. Espanhol."""
    skill_items_seen: dict[tuple[str, int], set[tuple[int, int]]] = {}
    skill_years: dict[tuple[str, int], dict[str, int]] = {}
    skill_params: dict[tuple[str, int], list[tuple[float | None, float | None, float | None]]] = {}
    skill_band_hits: dict[tuple[str, int], list[list[int]]] = {}  # [band] -> [hits, total]

    fatigue_by_year: dict[str, Any] = {}
    lc_lang_by_year: dict[str, Any] = {}

    for acc in sorted(accs, key=lambda a: a.year):
        yr_str = str(acc.year)
        # Dedup itens válidos por (year, area, co_item), ignorando anulados e 'X' da linha.
        seen_year_items: dict[tuple[str, int], ItemMeta] = {}
        for (_, _), pos_map in acc.itens_map.items():
            for meta in pos_map.values():
                if (
                    meta.is_annulled
                    or meta.co_habilidade is None
                    or (meta.area, meta.co_item) in acc.row_annulled_items
                ):
                    continue
                seen_year_items.setdefault((meta.area, meta.co_item), meta)

        for (area, co_item), meta in sorted(seen_year_items.items()):
            assert meta.co_habilidade is not None
            sk = (area, meta.co_habilidade)
            item_key = (acc.year, co_item)
            if item_key not in skill_items_seen.setdefault(sk, set()):
                skill_items_seen[sk].add(item_key)
                yr_map = skill_years.setdefault(sk, {})
                yr_map[yr_str] = yr_map.get(yr_str, 0) + 1
                skill_params.setdefault(sk, []).append((meta.param_a, meta.param_b, meta.param_c))

            if (acc.year, area, co_item) in acc.known_mismatches:
                continue
            band_stats = acc.item_stats.get((area, co_item))
            gab_idx = MARK_CHAR_INDEX.get(meta.tx_gabarito)
            if band_stats is None or gab_idx is None:
                continue
            bh = skill_band_hits.setdefault(sk, [[0, 0] for _ in SCORE_BANDS])
            for b_i in range(len(SCORE_BANDS)):
                row_c = band_stats.counts[b_i]
                tot = sum(row_c)
                if tot >= min_group_n:
                    bh[b_i][0] += row_c[gab_idx]
                    bh[b_i][1] += tot

        fat_yr: dict[str, list[dict[str, Any]]] = {}
        for area in AREAS:
            blocks_out: list[dict[str, Any]] = []
            for b_i, (start, end) in enumerate(FATIGUE_BLOCKS):
                tot, dot, star = acc.fatigue[area][b_i]
                if 0 < tot < min_group_n:
                    blocks_out.append(
                        {
                            "bloco": f"{start}-{end}",
                            "n": None,
                            "suppressed": True,
                            "pct_branco": None,
                            "pct_dupla": None,
                        }
                    )
                else:
                    blocks_out.append(
                        {
                            "bloco": f"{start}-{end}",
                            "n": tot,
                            "pct_branco": _pct(dot, tot),
                            "pct_dupla": _pct(star, tot),
                        }
                    )
            fat_yr[area] = blocks_out
        fatigue_by_year[yr_str] = fat_yr

        lang_b: dict[str, list[float]] = {"0": [], "1": []}
        seen_lang_items: set[tuple[str, int]] = set()
        for (area, _), pos_map in acc.itens_map.items():
            if area != "LC":
                continue
            for meta in pos_map.values():
                if (
                    meta.tp_lingua in lang_b
                    and not meta.is_annulled
                    and (area, meta.co_item) not in acc.row_annulled_items
                    and meta.param_b is not None
                ):
                    lk = (meta.tp_lingua, meta.co_item)
                    if lk not in seen_lang_items:
                        seen_lang_items.add(lk)
                        lang_b[meta.tp_lingua].append(meta.param_b)

        lang_out: dict[str, Any] = {}
        for code, label in (("0", "Inglês"), ("1", "Espanhol")):
            st = acc.lc_lang[code]
            b_vals = lang_b[code]
            b_med = round(sum(b_vals) / len(b_vals), 5) if b_vals else None
            if 0 < st.n < min_group_n:
                lang_out[label] = {
                    "tp_lingua": code,
                    "n": None,
                    "suppressed": True,
                    "media_nota_lc": None,
                    "p50_nota_lc": None,
                    "p90_nota_lc": None,
                    "media_acertos": None,
                    "param_b_medio_lingua": b_med,
                }
            else:
                p50_score = histogram_quantile(st.score_hist, st.n, 0.50) if st.n > 0 else None
                p90_score = histogram_quantile(st.score_hist, st.n, 0.90) if st.n > 0 else None
                lang_out[label] = {
                    "tp_lingua": code,
                    "n": st.n,
                    "media_nota_lc": (
                        round((st.score_sum_tenths / st.n) / SCORE_HIST_SCALE, 1)
                        if st.n > 0
                        else None
                    ),
                    "p50_nota_lc": p50_score,
                    "p90_nota_lc": p90_score,
                    "media_acertos": round(st.hits_sum / st.n, 2) if st.n > 0 else None,
                    "param_b_medio_lingua": b_med,
                }
        lc_lang_by_year[yr_str] = lang_out

    habilidades: list[dict[str, Any]] = []
    for area, co_hab in sorted(skill_items_seen):
        params = skill_params[(area, co_hab)]
        a_vals = [p[0] for p in params if p[0] is not None]
        b_vals = [p[1] for p in params if p[1] is not None]
        c_vals = [p[2] for p in params if p[2] is not None]
        bh = skill_band_hits.get((area, co_hab), [[0, 0] for _ in SCORE_BANDS])
        taxa_faixa: dict[str, float | None] = {}
        for b_i in range(len(SCORE_BANDS)):
            if bh[b_i][1] >= min_group_n:
                taxa_faixa[SCORE_BANDS[b_i]] = _pct(bh[b_i][0], bh[b_i][1], 2)
        habilidades.append(
            {
                "area": area,
                "co_habilidade": co_hab,
                "frequencia_total": len(skill_items_seen[(area, co_hab)]),
                "frequencia_por_ano": dict(sorted(skill_years[(area, co_hab)].items())),
                "a_medio": round(sum(a_vals) / len(a_vals), 5) if a_vals else None,
                "b_medio": round(sum(b_vals) / len(b_vals), 5) if b_vals else None,
                "c_medio": round(sum(c_vals) / len(c_vals), 5) if c_vals else None,
                "taxa_acerto_por_faixa": taxa_faixa,
            }
        )

    return {
        "schema_version": ENEM_SCHEMA_VERSION,
        "min_group_n": min_group_n,
        "anos": [a.year for a in sorted(accs, key=lambda a: a.year)],
        "habilidades": habilidades,
        "fadiga_por_ano": fatigue_by_year,
        "comparativo_lingua_lc": {
            "nota_metodologica": (
                "Diferenças de nota e acerto entre Inglês e Espanhol refletem viés de "
                "autosseleção (perfil socioeconômico e escolar), e não vantagem causal da "
                "língua na escala TRI."
            ),
            "por_ano": lc_lang_by_year,
        },
    }


def _suppress_count(count: int, min_group_n: int) -> bool:
    return 0 < count < min_group_n


def build_redacao_payload(
    accs: list[YearAccumulator],
    *,
    min_group_n: int = MIN_AGG_COUNT,
) -> dict[str, Any]:
    """Constrói estatísticas de Redação com supressão Zero-PII ``n >= min_group_n``."""
    sorted_accs = sorted(accs, key=lambda a: a.year)
    primary = next((a for a in reversed(sorted_accs) if a.redacao.has_av_columns), sorted_accs[-1])
    rd = primary.redacao

    status_out: dict[str, dict[str, Any]] = {}
    suppressed_statuses = 0
    for code, count in sorted(rd.status_counts.items()):
        if _suppress_count(count, min_group_n):
            suppressed_statuses += 1
            status_out[code] = {
                "descricao": REDACAO_STATUS_LABELS.get(code, f"Status {code}"),
                "n": None,
                "pct": None,
                "suppressed": True,
            }
        else:
            status_out[code] = {
                "descricao": REDACAO_STATUS_LABELS.get(code, f"Status {code}"),
                "n": count,
                "pct": _pct(count, rd.total_rows, 4) or 0.0,
            }

    competencias_out: dict[str, dict[str, Any]] = {}
    for c_i in range(5):
        bins = rd.comp_bins[c_i]
        tot_c = sum(bins)
        valid_comp_ok = tot_c >= min_group_n
        mean_c = round(rd.comp_sums[c_i] / tot_c, 2) if valid_comp_ok else None
        pct_200 = (
            _pct(bins[-1], tot_c, 4)
            if valid_comp_ok and not _suppress_count(bins[-1], min_group_n)
            else None
        )
        pct_0 = (
            _pct(bins[0], tot_c, 4)
            if valid_comp_ok and not _suppress_count(bins[0], min_group_n)
            else None
        )
        if valid_comp_ok and not any(_suppress_count(b, min_group_n) for b in bins):
            dist_out: list[int] | None = list(bins)
        else:
            dist_out = None

        div_c = rd.div_comp_n[c_i] if rd.has_av_columns else 0
        div_pairs = rd.div_comp_pairs_n[c_i] if rd.has_av_columns else 0
        if rd.has_av_columns and _suppress_count(div_c, min_group_n):
            div_c_out: int | None = None
            div_pct_out: float | None = None
        else:
            div_c_out = div_c
            div_pct_out = _pct(div_c, div_pairs, 4) if div_pairs > 0 else 0.0

        competencias_out[f"C{c_i + 1}"] = {
            "media": mean_c,
            "pct_200": pct_200,
            "pct_0": pct_0,
            "div_av1_av2_n": div_c_out,
            "div_av1_av2_pct": div_pct_out,
            "div_av1_av2_pairs_n": div_pairs
            if div_pairs >= min_group_n or div_pairs == 0
            else None,
            "distribuicao_0_200": dist_out,
        }

    gargalos_out: list[dict[str, Any]] = []
    for b_i, label in enumerate(REDACAO_BAND_LABELS):
        bn = rd.band_n[b_i]
        if bn < min_group_n:
            continue
        medias: dict[str, float] = {}
        for c_i in range(5):
            cn = rd.band_comp_n[b_i][c_i]
            if cn >= min_group_n:
                medias[f"C{c_i + 1}"] = round(rd.band_comp_sums[b_i][c_i] / cn, 2)
        if not medias:
            continue
        gargalo = min(medias, key=lambda k: medias[k])
        gargalos_out.append(
            {
                "faixa": label,
                "n": bn,
                "gargalo": gargalo,
                "medias": medias,
            }
        )

    def _av_metric(count: int, den: int) -> tuple[int | None, float | None]:
        if _suppress_count(count, min_group_n):
            return (None, None)
        return (count, _pct(count, den, 4) if den > 0 else 0.0)

    av3_n_out, av3_pct_out = _av_metric(rd.av3_n, rd.av_evaluated_n)
    av4_n_out, av4_pct_out = _av_metric(rd.av4_n, rd.av_evaluated_n)
    div_tot_n_out, div_tot_pct_out = _av_metric(rd.div_total_n, rd.div_total_pairs_n)
    div_st_n_out, div_st_pct_out = _av_metric(rd.div_status_n, rd.div_status_pairs_n)

    def _av_mean(total_sum: int, count: int) -> float | None:
        if count <= 0 or _suppress_count(count, min_group_n):
            return None
        return round(total_sum / count, 2)

    total_reg_out: int | None
    if rd.total_rows < min_group_n or suppressed_statuses == 1:
        total_reg_out = None
    else:
        total_reg_out = rd.total_rows

    avaliadores_out: dict[str, Any] = {
        "disponivel": rd.has_av_columns,
        "avaliadas_n": None
        if _suppress_count(rd.av_evaluated_n, min_group_n)
        else rd.av_evaluated_n,
        "av3_n": av3_n_out,
        "av3_pct": av3_pct_out,
        "av4_n": av4_n_out,
        "av4_pct": av4_pct_out,
        "div_total_gt_100_n": div_tot_n_out,
        "div_total_gt_100_pct": div_tot_pct_out,
        "div_status_n": div_st_n_out,
        "div_status_pct": div_st_pct_out,
        "media_av1": _av_mean(rd.av1_sum, rd.av1_n),
        "media_av2": _av_mean(rd.av2_sum, rd.av2_n),
        "media_av3": _av_mean(rd.av3_sum, rd.av3_val_n),
        "media_av4": _av_mean(rd.av4_sum, rd.av4_val_n),
    }

    return {
        "meta": {
            "schema_version": ENEM_SCHEMA_VERSION,
            "min_group_n": min_group_n,
            "ano_referencia": primary.year,
            "total_registros": total_reg_out,
            "redacoes_validas_n": None if _suppress_count(rd.valid_n, min_group_n) else rd.valid_n,
            "media_geral": _av_mean(rd.total_sum, rd.valid_n),
            "nota_zero_pii": (
                "Estatísticas agregadas de Redação (INEP) com supressão "
                f"n >= {min_group_n}. Zero textos ou identificadores."
            ),
        },
        "avaliadores": avaliadores_out,
        "status": status_out,
        "competencias": competencias_out,
        "gargalos_por_faixa": gargalos_out,
    }


def render_redacao_toml(payload: dict[str, Any]) -> str:
    """Serializa estatísticas de Redação em TOML determinístico UTF-8 sem BOM."""
    meta = payload["meta"]
    av = payload["avaliadores"]
    lines: list[str] = [
        "# Estatísticas agregadas de Redação ENEM (compilado via etl/compile_enem.py)",
        "",
        "[meta]",
        f"schema_version = {_toml_escape(str(meta['schema_version']))}",
        f"min_group_n = {meta['min_group_n']}",
        f"ano_referencia = {meta['ano_referencia']}",
    ]
    if meta["total_registros"] is not None:
        lines.append(f"total_registros = {meta['total_registros']}")
    if meta["redacoes_validas_n"] is not None:
        lines.append(f"redacoes_validas_n = {meta['redacoes_validas_n']}")
    if meta["media_geral"] is not None:
        lines.append(f"media_geral = {meta['media_geral']:.2f}")
    lines.append(f"nota_zero_pii = {_toml_escape(str(meta['nota_zero_pii']))}")
    lines.append("")

    lines.append("[avaliadores]")
    lines.append(f"disponivel = {'true' if av['disponivel'] else 'false'}")
    suppressed_av: list[str] = []
    for int_key in (
        "avaliadas_n",
        "av3_n",
        "av4_n",
        "div_total_gt_100_n",
        "div_status_n",
    ):
        val = av[int_key]
        if val is not None:
            lines.append(f"{int_key} = {val}")
        else:
            suppressed_av.append(int_key)
    for pct_key in ("av3_pct", "av4_pct", "div_total_gt_100_pct", "div_status_pct"):
        val = av[pct_key]
        if val is not None:
            lines.append(f"{pct_key} = {val:.4f}")
        else:
            suppressed_av.append(pct_key)
    for mean_key in ("media_av1", "media_av2", "media_av3", "media_av4"):
        val = av[mean_key]
        if val is not None:
            lines.append(f"{mean_key} = {val:.2f}")
        else:
            suppressed_av.append(mean_key)
    if suppressed_av:
        sup_str = ", ".join(_toml_escape(k) for k in suppressed_av)
        lines.append(f"suppressed_campos = [{sup_str}]")
    lines.append("")

    for code, st in payload["status"].items():
        lines.append(f"[status.{_toml_escape(code)}]")
        lines.append(f"descricao = {_toml_escape(str(st['descricao']))}")
        if st.get("suppressed"):
            lines.append("suppressed = true")
        else:
            lines.append(f"n = {st['n']}")
            lines.append(f"pct = {st['pct']:.4f}")
        lines.append("")

    for comp, cs in payload["competencias"].items():
        lines.append(f"[competencias.{comp}]")
        if cs["media"] is not None:
            lines.append(f"media = {cs['media']:.2f}")
        if cs["pct_200"] is not None:
            lines.append(f"pct_200 = {cs['pct_200']:.4f}")
        if cs["pct_0"] is not None:
            lines.append(f"pct_0 = {cs['pct_0']:.4f}")
        if cs["div_av1_av2_n"] is not None:
            lines.append(f"div_av1_av2_n = {cs['div_av1_av2_n']}")
        else:
            lines.append("div_suppressed = true")
        if cs["div_av1_av2_pct"] is not None:
            lines.append(f"div_av1_av2_pct = {cs['div_av1_av2_pct']:.4f}")
        if cs["div_av1_av2_pairs_n"] is not None:
            lines.append(f"div_av1_av2_pairs_n = {cs['div_av1_av2_pairs_n']}")
        if cs["distribuicao_0_200"] is not None:
            bins_str = ", ".join(str(x) for x in cs["distribuicao_0_200"])
            lines.append(f"distribuicao_0_200 = [{bins_str}]")
        else:
            lines.append("distribuicao_suppressed = true")
        lines.append("")

    for g in payload["gargalos_por_faixa"]:
        lines.append("[[gargalos_por_faixa]]")
        lines.append(f"faixa = {_toml_escape(str(g['faixa']))}")
        lines.append(f"n = {g['n']}")
        lines.append(f"gargalo = {_toml_escape(str(g['gargalo']))}")
        for comp in ("C1", "C2", "C3", "C4", "C5"):
            if comp in g["medias"]:
                lines.append(f"media_{comp.lower()} = {g['medias'][comp]:.2f}")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _serialize_json_gz(payload: dict[str, Any]) -> tuple[bytes, bytes]:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    gz = gzip.compress(raw, compresslevel=9, mtime=0)
    return raw, gz


def build_enem_manifest(
    *,
    years: list[int],
    artifacts_meta: dict[str, dict[str, Any]],
    accs: list[YearAccumulator],
    min_group_n: int = MIN_AGG_COUNT,
    generated_at: str | None = None,
) -> dict[str, Any]:
    """Constrói ``web/data/enem-manifest.json`` com hashes SHA-256 e auditoria Zero-PII."""
    manifest: dict[str, Any] = {
        "schema_version": ENEM_SCHEMA_VERSION,
        "edicoes": list(sorted(years)),
        "generated_at": generated_at or None,
        "min_group_n": min_group_n,
        "fonte": "INEP - Microdados ENEM (edições oficiais públicas)",
        "notas": {
            "zero_pii": (
                "Nenhuma chave de identificação individual (NU_INSCRICAO, NU_SEQUENCIAL, "
                "CO_ESCOLA, NO_ESCOLA, CO_MUNICIPIO, CO_UF_PROVA, SG_UF_ESC, NU_IDADE, "
                "TP_FAIXA_ETARIA, TP_SEXO, IN_TREINEIRO, CPF, NOME) ou questionário Q001-Q025 "
                "é exportada. Guarda de runtime ativa em todos os artefatos. Supressão global "
                f"n >= {min_group_n} em curvas, percentis (BR e UF, com proteção contra "
                "subtração quando 1 UF é suprimida), itens, habilidades e redação."
            ),
            "zero_copyright": (
                "Zero enunciados, textos-base ou alternativas de questões. Apenas metadados "
                "psicométricos públicos (TRI, gabarito, habilidade e distribuição %)."
            ),
            "schema_change": (
                "Trata MICRODADOS_ENEM_2023.csv e o schema particionado "
                "PARTICIPANTES_2024/2025.csv + RESULTADOS_2024/2025.csv sem join."
            ),
            "filtro_anuladas": (
                "Filtro duplo: exclui posições com IN_ITEM_ABAN == 1 em ITENS_PROVA e "
                "posições com 'X' em TX_GABARITO_*."
            ),
        },
        "linhas_processadas": {
            str(a.year): a.rows_processed for a in sorted(accs, key=lambda x: x.year)
        },
        "alinhamento": {
            str(a.year): a.alignment.to_dict() for a in sorted(accs, key=lambda x: x.year)
        },
        "artefatos": artifacts_meta,
    }
    return manifest


def parse_only_selection(raw: str) -> frozenset[str]:
    """Analisa ``--only`` (``all`` ou lista separada por vírgula)."""
    cleaned = raw.strip().lower()
    if not cleaned or cleaned == "all":
        return frozenset(ONLY_CHOICES)
    parts = [p.strip() for p in cleaned.split(",") if p.strip()]
    unknown = sorted(set(parts) - set(ONLY_CHOICES))
    if unknown:
        raise ValueError(f"Valores inválidos em --only: {unknown}. Opções: {list(ONLY_CHOICES)}")
    return frozenset(parts)


def parse_years_arg(raw: str) -> list[int]:
    """Analisa ``--years`` (ex.: ``2023,2024,2025``)."""
    years = sorted({int(p.strip()) for p in raw.split(",") if p.strip()})
    if not years:
        raise ValueError("Informe ao menos um ano em --years.")
    return years


def run_compile_enem(
    *,
    input_dir: Path,
    out_dir: Path,
    years: list[int] | None = None,
    only: frozenset[str] = frozenset(ONLY_CHOICES),
    skip_data: bool = False,
    sample_tri: int = 0,
    strict_alignment: bool = True,
    known_mismatches: frozenset[KnownMismatchKey] = frozenset(),
    min_group_n: int = MIN_AGG_COUNT,
    generated_at: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Executa pipeline completo ENEM 2023-2025 e retorna o manifesto/resumo."""
    if years is None:
        years = list(DEFAULT_YEARS)
    if min_group_n < 1:
        raise ValueError("min_group_n deve ser >= 1.")
    if not skip_data and only == frozenset({"manifest"}):
        raise ValueError(
            "Uso inválido: --only manifest sem artefatos de dados geraria manifesto vazio. "
            "Inclua ao menos um artefato ou use --skip-data."
        )

    year_files_list = [discover_year_files(input_dir, yr) for yr in sorted(years)]
    accs = [
        stream_year_results(
            yf,
            enabled=only,
            sample_limit=sample_tri,
            strict_alignment=strict_alignment,
            known_mismatches=known_mismatches,
            skip_data=skip_data,
        )
        for yf in year_files_list
    ]

    artifacts_meta: dict[str, dict[str, Any]] = {}
    data_dir = out_dir / "src" / "estudante_br" / "data"
    web_data_dir = out_dir / "web" / "data"

    if not skip_data:
        if "curves" in only:
            curves_payload = build_tri_curves_payload(accs, min_group_n=min_group_n)
            _assert_zero_pii(curves_payload, context="tri_enem_faixas")
            curves_bytes = render_tri_faixas_toml(curves_payload).encode("utf-8")
            rel = "src/estudante_br/data/tri_enem_faixas.toml"
            if not dry_run:
                data_dir.mkdir(parents=True, exist_ok=True)
                (data_dir / "tri_enem_faixas.toml").write_bytes(curves_bytes)
            artifacts_meta["curves"] = {
                "filename": rel,
                "sha256": _sha256_bytes(curves_bytes),
                "size_bytes_raw": len(curves_bytes),
                "size_bytes_gzip": None,
                "count": len(curves_payload["pontos"]),
            }

            detail_payload = build_tri_curves_detail_payload(curves_payload)
            _assert_zero_pii(detail_payload, context="enem-tri-curvas")
            raw_d, gz_d = _serialize_json_gz(detail_payload)
            rel_d = "web/data/enem-tri-curvas.json.gz"
            if not dry_run:
                web_data_dir.mkdir(parents=True, exist_ok=True)
                (web_data_dir / "enem-tri-curvas.json.gz").write_bytes(gz_d)
            artifacts_meta["curves_detail"] = {
                "filename": rel_d,
                "sha256": _sha256_bytes(gz_d),
                "size_bytes_raw": len(raw_d),
                "size_bytes_gzip": len(gz_d),
                "count": len(detail_payload["faixas"]),
            }

        if "percentiles" in only:
            pct_payload = build_percentiles_payload(accs, min_group_n=min_group_n)
            _assert_zero_pii(pct_payload, context="enem-percentis")
            raw_b, gz_b = _serialize_json_gz(pct_payload)
            rel = "web/data/enem-percentis.json.gz"
            if not dry_run:
                web_data_dir.mkdir(parents=True, exist_ok=True)
                (web_data_dir / "enem-percentis.json.gz").write_bytes(gz_b)
            n_series = sum(
                len(scopes)
                for metrics in pct_payload["anos"].values()
                for scopes in metrics.values()
            )
            artifacts_meta["percentiles"] = {
                "filename": rel,
                "sha256": _sha256_bytes(gz_b),
                "size_bytes_raw": len(raw_b),
                "size_bytes_gzip": len(gz_b),
                "count": n_series,
            }

        if "items" in only:
            items_payload = build_items_payload(accs, min_group_n=min_group_n)
            _assert_zero_pii(items_payload, context="enem-itens")
            raw_b, gz_b = _serialize_json_gz(items_payload)
            rel = "web/data/enem-itens-2023-2025.json.gz"
            if not dry_run:
                web_data_dir.mkdir(parents=True, exist_ok=True)
                (web_data_dir / "enem-itens-2023-2025.json.gz").write_bytes(gz_b)
            n_items = sum(len(yr["itens"]) for yr in items_payload["anos"].values())
            artifacts_meta["items"] = {
                "filename": rel,
                "sha256": _sha256_bytes(gz_b),
                "size_bytes_raw": len(raw_b),
                "size_bytes_gzip": len(gz_b),
                "count": n_items,
            }

        if "cadernos" in only:
            itens_maps_by_year = {acc.year: acc.itens_map for acc in accs}
            cadernos_payload = build_cadernos_payload(itens_maps_by_year)
            _assert_zero_pii(cadernos_payload, context="enem-cadernos")
            raw_b, gz_b = _serialize_json_gz(cadernos_payload)
            rel = "web/data/enem-cadernos-2023-2025.json.gz"
            if not dry_run:
                web_data_dir.mkdir(parents=True, exist_ok=True)
                (web_data_dir / "enem-cadernos-2023-2025.json.gz").write_bytes(gz_b)
            n_cadernos = sum(len(yr_map) for yr_map in cadernos_payload["anos"].values())
            artifacts_meta["cadernos"] = {
                "filename": rel,
                "sha256": _sha256_bytes(gz_b),
                "size_bytes_raw": len(raw_b),
                "size_bytes_gzip": len(gz_b),
                "count": n_cadernos,
            }

        if "skills" in only:
            skills_payload = build_skills_payload(accs, min_group_n=min_group_n)
            _assert_zero_pii(skills_payload, context="enem-habilidades")
            raw_b, gz_b = _serialize_json_gz(skills_payload)
            rel = "web/data/enem-habilidades.json.gz"
            if not dry_run:
                web_data_dir.mkdir(parents=True, exist_ok=True)
                (web_data_dir / "enem-habilidades.json.gz").write_bytes(gz_b)
            artifacts_meta["skills"] = {
                "filename": rel,
                "sha256": _sha256_bytes(gz_b),
                "size_bytes_raw": len(raw_b),
                "size_bytes_gzip": len(gz_b),
                "count": len(skills_payload["habilidades"]),
            }

        if "redacao" in only:
            red_payload = build_redacao_payload(accs, min_group_n=min_group_n)
            _assert_zero_pii(red_payload, context="redacao_estatisticas")
            ano_red = int(red_payload["meta"]["ano_referencia"])
            red_filename = f"redacao_{ano_red}_estatisticas.toml"
            red_bytes = render_redacao_toml(red_payload).encode("utf-8")
            rel = f"src/estudante_br/data/{red_filename}"
            if not dry_run:
                data_dir.mkdir(parents=True, exist_ok=True)
                (data_dir / red_filename).write_bytes(red_bytes)
            artifacts_meta["redacao"] = {
                "filename": rel,
                "sha256": _sha256_bytes(red_bytes),
                "size_bytes_raw": len(red_bytes),
                "size_bytes_gzip": None,
                "count": red_payload["meta"]["redacoes_validas_n"],
            }

    manifest = build_enem_manifest(
        years=years,
        artifacts_meta=artifacts_meta,
        accs=accs,
        min_group_n=min_group_n,
        generated_at=generated_at,
    )
    _assert_zero_pii(manifest, context="enem-manifest")

    if not skip_data and not dry_run and "manifest" in only:
        web_data_dir.mkdir(parents=True, exist_ok=True)
        write_manifest(web_data_dir / "enem-manifest.json", manifest)

    return manifest


def build_arg_parser() -> argparse.ArgumentParser:
    """Constrói parser CLI ``argparse`` para ``etl/compile_enem.py``."""
    parser = argparse.ArgumentParser(
        description=(
            "Compilador ETL puro (Python 3.12 stdlib) dos microdados ENEM 2023-2025 "
            "(Zero-PII, Zero-Copyright, manifestos SHA-256)."
        )
    )
    parser.add_argument(
        "--input-dir",
        type=Path,
        required=True,
        help="Pasta contendo microdados_enem_2023, microdados_enem_2024 e microdados_enem_2025.",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("."),
        help="Diretório raiz de saída (default: raiz do repositório).",
    )
    parser.add_argument(
        "--years",
        type=str,
        default=",".join(str(y) for y in DEFAULT_YEARS),
        help="Anos separados por vírgula (ex.: 2023,2024,2025).",
    )
    parser.add_argument(
        "--only",
        type=str,
        default="all",
        help=(
            "Subconjunto de artefatos: all ou lista de "
            "curves,percentiles,items,cadernos,skills,redacao,manifest."
        ),
    )
    parser.add_argument(
        "--skip-data",
        action="store_true",
        help="Executa apenas descoberta de schema e validação de alinhamento, sem gravar dados.",
    )
    parser.add_argument(
        "--sample-tri",
        type=int,
        default=0,
        help="Limita linhas lidas por ano (0 = arquivo completo) para golden tests.",
    )
    parser.add_argument(
        "--allow-non-strict-alignment",
        action="store_true",
        help="Registra divergências reais sem interromper a execução (apenas auditoria).",
    )
    parser.add_argument(
        "--known-mismatches",
        type=Path,
        default=None,
        help=(
            "JSON opcional com erratas INEP auditadas "
            "[{'year': 2025, 'area': 'LC', 'co_item': ...}]."
        ),
    )
    parser.add_argument(
        "--min-group-n",
        type=int,
        default=MIN_AGG_COUNT,
        help=(
            "Corte mínimo global Zero-PII "
            "(curvas, percentis, itens, habilidades e redação; default: 10)."
        ),
    )
    parser.add_argument(
        "--generated-at",
        type=str,
        default=None,
        help="Timestamp ISO opcional no manifesto (omitir para build 100%% determinístico).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Executa o pipeline completo em memória sem gravar arquivos em disco.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    years = parse_years_arg(args.years)
    only = parse_only_selection(args.only)
    known = load_known_mismatches(args.known_mismatches) if args.known_mismatches else frozenset()
    min_group_n = int(args.min_group_n)
    if min_group_n < MIN_AGG_COUNT:
        print(
            f"AVISO Zero-PII: --min-group-n={min_group_n} abaixo do padrão recomendado "
            f"({MIN_AGG_COUNT}).",
            file=sys.stderr,
        )

    manifest = run_compile_enem(
        input_dir=args.input_dir,
        out_dir=args.out_dir,
        years=years,
        only=only,
        skip_data=bool(args.skip_data),
        sample_tri=int(args.sample_tri),
        strict_alignment=not bool(args.allow_non_strict_alignment),
        known_mismatches=known,
        min_group_n=min_group_n,
        generated_at=args.generated_at,
        dry_run=bool(args.dry_run),
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


__all__ = [
    "AREAS",
    "AREA_NUM_ITEMS",
    "AREA_POSITION_OFFSETS",
    "DEFAULT_PERCENTILES",
    "DEFAULT_YEARS",
    "ENEM_SCHEMA_VERSION",
    "FATIGUE_BLOCKS",
    "FORBIDDEN_PII_KEYS",
    "LC_FULL_GABARITO_LEN",
    "LC_LANG_POS_COUNT",
    "MARK_CHARS",
    "MARK_CHAR_INDEX",
    "MIN_AGG_COUNT",
    "ONLY_CHOICES",
    "PERCENTILE_METRICS",
    "REDACAO_BAND_LABELS",
    "REDACAO_COMP_BINS",
    "REDACAO_STATUS_LABELS",
    "SCORE_BANDS",
    "SCORE_HIST_MAX_BIN",
    "SCORE_HIST_SCALE",
    "TRI_QUANTILES",
    "UFS_BR",
    "UFS_BR_SET",
    "AlignmentMismatchError",
    "AlignmentReport",
    "ItemMeta",
    "ItensProvaMap",
    "KnownMismatchKey",
    "YearAccumulator",
    "YearInputFiles",
    "assert_alignment",
    "build_arg_parser",
    "build_cadernos_payload",
    "build_enem_manifest",
    "build_items_payload",
    "build_percentiles_payload",
    "build_redacao_payload",
    "build_skills_payload",
    "build_tri_curves_detail_payload",
    "build_tri_curves_payload",
    "check_row_alignment",
    "discover_year_files",
    "extract_prova_colors",
    "histogram_min_max",
    "histogram_quantile",
    "histogram_quantiles_batch",
    "is_item_annulled",
    "item_lookup_key",
    "load_itens_prova",
    "load_known_mismatches",
    "main",
    "parse_enem_score_tenths",
    "parse_only_selection",
    "parse_years_arg",
    "render_redacao_toml",
    "render_tri_faixas_toml",
    "run_compile_enem",
    "score_band",
    "score_band_index",
    "score_valid_hits",
    "stream_year_results",
    "trim_lc_gabarito",
]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
