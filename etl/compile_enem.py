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

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from etl.schema import parse_int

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

# Colunas de identificação / questionário socioeconômico proibidas em qualquer saída.
FORBIDDEN_PII_KEYS: frozenset[str] = frozenset(
    {
        "NU_INSCRICAO",
        "NU_SEQUENCIAL",
        "CO_ESCOLA",
        "CO_MUNICIPIO_ESC",
        "NO_MUNICIPIO_ESC",
        "CO_MUNICIPIO_PROVA",
        "NO_MUNICIPIO_PROVA",
        *[f"Q{i:03d}" for i in range(1, 26)],
    }
)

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
            f"real_mismatches={report.real_mismatches} "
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
    """Falha explicitamente quando houver ``real_mismatch`` em modo estrito."""
    if strict and report.real_mismatches > 0:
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
    "REDACAO_COMP_BINS",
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
    "YearInputFiles",
    "assert_alignment",
    "check_row_alignment",
    "discover_year_files",
    "extract_prova_colors",
    "is_item_annulled",
    "item_lookup_key",
    "load_itens_prova",
    "load_known_mismatches",
    "score_valid_hits",
    "trim_lc_gabarito",
]
