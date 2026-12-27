"""Consulta determinística de percentis reais ENEM (ECDF nacional e por UF, 2023-2025)."""

from __future__ import annotations

import gzip
import json
import math
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

_TWO_DEC = Decimal("0.01")
_HUNDRED = Decimal("100")
_ZERO = Decimal("0")
_THOUSAND = Decimal("1000")
_MIN_GROUP_N = 10
_PERCENTIS_CATALOG_FILENAME = "enem-percentis.json.gz"

VALID_PROVAS: tuple[str, ...] = ("LC", "CH", "CN", "MT", "RED", "MEDIA_5")
VALID_ANOS: tuple[int, ...] = (2023, 2024, 2025)
VALID_UFS: tuple[str, ...] = (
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


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_TWO_DEC, rounding=ROUND_HALF_UP)


def _to_finite_decimal(val: Any, label: str) -> Decimal:
    if isinstance(val, bool) or not isinstance(val, (int, float, Decimal)):
        raise ValueError(f"{label} deve ser número finito (recebido: {val!r}).")
    if isinstance(val, float) and not math.isfinite(val):
        raise ValueError(f"{label} deve ser número finito (recebido: {val!r}).")
    try:
        dec = val if isinstance(val, Decimal) else Decimal(str(val))
    except InvalidOperation as exc:
        raise ValueError(f"{label} inválido: {val!r}.") from exc
    if not dec.is_finite():
        raise ValueError(f"{label} deve ser número finito (recebido: {val!r}).")
    return dec


def _validate_nota(nota: Any) -> Decimal:
    dec = _to_finite_decimal(nota, "Nota")
    if dec < _ZERO or dec > _THOUSAND:
        raise ValueError(f"Nota deve estar entre 0 e 1000 (recebido: {nota!r}).")
    return dec


def _validate_prova(prova: Any) -> str:
    if not isinstance(prova, str):
        raise ValueError(f"Prova inválida: {prova!r}. Use uma de {VALID_PROVAS}.")
    code = prova.strip().upper()
    if code not in VALID_PROVAS:
        raise ValueError(f"Prova inválida: {prova!r}. Use uma de {VALID_PROVAS}.")
    return code


def _validate_ano(ano: Any) -> int:
    if isinstance(ano, bool) or not isinstance(ano, int) or ano not in VALID_ANOS:
        raise ValueError(f"Ano inválido: {ano!r}. Use um de {VALID_ANOS}.")
    return ano


def _validate_uf(uf: Any) -> str:
    if uf is None:
        return "BR"
    if not isinstance(uf, str):
        raise ValueError(f"UF inválida: {uf!r}. Use 'BR' ou sigla de UF válida.")
    code = uf.strip().upper()
    if not code or code == "BR":
        return "BR"
    if code not in VALID_UFS:
        raise ValueError(f"UF inválida: {uf!r}. Use 'BR' ou uma das 27 UFs.")
    return code


def _decode_percentis_bytes(raw_gz: bytes, source_label: str) -> dict[str, Any]:
    raw_bytes = gzip.decompress(raw_gz) if raw_gz[:2] == b"\x1f\x8b" else raw_gz
    parsed = json.loads(raw_bytes.decode("utf-8"))
    if not isinstance(parsed, dict):
        raise ValueError(
            f"Payload de percentis ENEM inválido (esperado objeto JSON): {source_label}"
        )
    return parsed


@lru_cache(maxsize=1)
def _load_packaged_percentis_cached() -> dict[str, Any]:
    resource = resources.files("estudante_br.data.catalogs").joinpath(_PERCENTIS_CATALOG_FILENAME)
    return _decode_percentis_bytes(resource.read_bytes(), f"package:{_PERCENTIS_CATALOG_FILENAME}")


@lru_cache(maxsize=4)
def _load_percentis_path_cached(path_str: str) -> dict[str, Any]:
    return _decode_percentis_bytes(Path(path_str).read_bytes(), path_str)


def load_enem_percentis(path: Path | None = None) -> dict[str, Any]:
    """Carrega ``enem-percentis.json.gz`` empacotado no wheel ou a partir de ``path``."""
    if path is None:
        return _load_packaged_percentis_cached()
    target = path.resolve()
    if not target.exists():
        raise FileNotFoundError(f"Tabela de percentis ENEM não encontrada: {target}")
    return _load_percentis_path_cached(str(target))


class PercentilEnemResult(BaseModel):
    """Posição percentual empírica (ECDF) de uma nota no ENEM (nacional ou por UF)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    nota: Decimal
    prova: str
    ano: int
    escopo: str
    percentil: Decimal | None = None
    top_pct: Decimal | None = None
    n: int | None = None
    n_omitted_differencing: bool = False
    suppressed: bool = False
    posicao_faixa: str


class ForcaRelativaEdicao(BaseModel):
    """Força relativa (percentil e Top X%) da mesma nota em uma edição específica."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ano: int
    percentil: Decimal | None = None
    top_pct: Decimal | None = None
    n: int | None = None
    n_omitted_differencing: bool = False
    suppressed: bool = False
    posicao_faixa: str


class ComparativoPercentilMultiEnem(BaseModel):
    """Comparação da força relativa da mesma nota nas edições 2023, 2024 e 2025."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    nota: Decimal
    prova: str
    escopo: str
    por_ano: dict[str, ForcaRelativaEdicao]
    melhor_ano: int | None = None
    delta_percentil_25_minus_23: Decimal | None = None
    delta_percentil_25_minus_24: Decimal | None = None


def _suppressed_result(
    nota_q2: Decimal,
    prova_code: str,
    ano_int: int,
    escopo: str,
) -> PercentilEnemResult:
    return PercentilEnemResult(
        nota=nota_q2,
        prova=prova_code,
        ano=ano_int,
        escopo=escopo,
        percentil=None,
        top_pct=None,
        n=None,
        n_omitted_differencing=False,
        suppressed=True,
        posicao_faixa="suprimido",
    )


def _extract_grid_and_min_n(payload: dict[str, Any]) -> tuple[list[Decimal], int]:
    raw_min_n = payload.get("min_group_n", _MIN_GROUP_N)
    if isinstance(raw_min_n, bool) or not isinstance(raw_min_n, int):
        raise ValueError(f"min_group_n inválido em percentis ENEM: {raw_min_n!r}.")
    min_n = max(_MIN_GROUP_N, raw_min_n)

    raw_grid = payload.get("percentis")
    if not isinstance(raw_grid, list) or len(raw_grid) < 2:
        raise ValueError("Campo 'percentis' ausente ou inválido em percentis ENEM.")
    grid: list[Decimal] = []
    for idx, val in enumerate(raw_grid):
        dec = _to_finite_decimal(val, f"percentis[{idx}]")
        if dec < _ZERO or dec > _HUNDRED:
            raise ValueError(f"percentis[{idx}] fora de [0, 100]: {val!r}.")
        if grid and dec <= grid[-1]:
            raise ValueError(f"Grade 'percentis' deve ser estritamente crescente no índice {idx}.")
        grid.append(dec)
    return grid, min_n


def _interpolar_percentil(
    nota_dec: Decimal,
    grid: list[Decimal],
    quantis: list[Decimal],
) -> tuple[Decimal, str]:
    """Interpola percentil via ECDF contínua à direita sobre a grade P1..P99, P99.5."""
    if nota_dec < quantis[0]:
        return _q2(grid[0]), "abaixo_p1"
    if nota_dec > quantis[-1]:
        return _q2(grid[-1]), "acima_p99_5"

    # Índice mais à direita com quantis[idx] <= nota_dec (trata platôs como Redação=600).
    lo = 0
    for idx, q_val in enumerate(quantis):
        if q_val <= nota_dec:
            lo = idx
        else:
            break

    if quantis[lo] == nota_dec or lo == len(quantis) - 1:
        return _q2(grid[lo]), "exato"

    q0 = quantis[lo]
    q1 = quantis[lo + 1]
    p0 = grid[lo]
    p1 = grid[lo + 1]
    t = (nota_dec - q0) / (q1 - q0)
    return _q2(p0 + (p1 - p0) * t), "interpolado"


def consultar_percentil_enem(
    nota: int | float | Decimal,
    prova: str,
    ano: int,
    uf: str | None = None,
    *,
    data: dict[str, Any] | None = None,
    path: Path | None = None,
) -> PercentilEnemResult:
    """Consulta percentil e 'Top X%' de uma nota na ECDF real do ENEM (BR ou UF)."""
    nota_dec = _validate_nota(nota)
    nota_q2 = _q2(nota_dec)
    prova_code = _validate_prova(prova)
    ano_int = _validate_ano(ano)
    escopo = _validate_uf(uf)

    payload = data if data is not None else load_enem_percentis(path)
    if not isinstance(payload, dict):
        raise ValueError("Payload de percentis ENEM inválido.")
    grid, min_n = _extract_grid_and_min_n(payload)

    anos = payload.get("anos")
    if not isinstance(anos, dict):
        raise ValueError("Campo 'anos' ausente ou inválido em percentis ENEM.")

    year_block = anos.get(str(ano_int))
    if not isinstance(year_block, dict):
        return _suppressed_result(nota_q2, prova_code, ano_int, escopo)
    prova_block = year_block.get(prova_code)
    if not isinstance(prova_block, dict):
        return _suppressed_result(nota_q2, prova_code, ano_int, escopo)
    entry = prova_block.get(escopo)
    if not isinstance(entry, dict):
        return _suppressed_result(nota_q2, prova_code, ano_int, escopo)

    if entry.get("suppressed") is True:
        return _suppressed_result(nota_q2, prova_code, ano_int, escopo)

    raw_diff = entry.get("n_omitted_differencing", False)
    if not isinstance(raw_diff, bool):
        raise ValueError(
            f"n_omitted_differencing inválido em {ano_int}.{prova_code}.{escopo}: {raw_diff!r}."
        )
    if raw_diff and escopo != "BR":
        raise ValueError(
            f"n_omitted_differencing só é permitido no escopo BR ({ano_int}.{prova_code}.{escopo})."
        )

    n_val: int | None
    if raw_diff:
        if entry.get("n") is not None:
            raise ValueError(
                f"n deve ser None quando n_omitted_differencing=True em "
                f"{ano_int}.{prova_code}.{escopo}."
            )
        n_val = None
    else:
        raw_n = entry.get("n")
        if isinstance(raw_n, bool) or not isinstance(raw_n, int) or raw_n < min_n:
            return _suppressed_result(nota_q2, prova_code, ano_int, escopo)
        n_val = raw_n

    raw_q = entry.get("q")
    if not isinstance(raw_q, list) or len(raw_q) != len(grid):
        raise ValueError(f"Vetor 'q' inválido em {ano_int}.{prova_code}.{escopo}.")

    quantis: list[Decimal] = []
    for idx, q_item in enumerate(raw_q):
        q_dec = _to_finite_decimal(q_item, f"{ano_int}.{prova_code}.{escopo}.q[{idx}]")
        if q_dec < _ZERO or q_dec > _THOUSAND:
            raise ValueError(
                f"Quantil fora de [0, 1000] em {ano_int}.{prova_code}.{escopo}.q[{idx}]."
            )
        if quantis and q_dec < quantis[-1]:
            raise ValueError(
                f"Vetor 'q' não monotônico em {ano_int}.{prova_code}.{escopo}.q[{idx}]."
            )
        quantis.append(q_dec)

    percentil, posicao_faixa = _interpolar_percentil(nota_dec, grid, quantis)
    top_pct = _q2(_HUNDRED - percentil)

    return PercentilEnemResult(
        nota=nota_q2,
        prova=prova_code,
        ano=ano_int,
        escopo=escopo,
        percentil=percentil,
        top_pct=top_pct,
        n=n_val,
        n_omitted_differencing=raw_diff,
        suppressed=False,
        posicao_faixa=posicao_faixa,
    )


def comparar_forca_relativa_multi_enem(
    nota: int | float | Decimal,
    prova: str,
    uf: str | None = None,
    *,
    data: dict[str, Any] | None = None,
    path: Path | None = None,
) -> ComparativoPercentilMultiEnem:
    """Compara o percentil e 'Top X%' da mesma nota em 2023, 2024 e 2025."""
    nota_dec = _validate_nota(nota)
    nota_q2 = _q2(nota_dec)
    prova_code = _validate_prova(prova)
    escopo = _validate_uf(uf)
    payload = data if data is not None else load_enem_percentis(path)

    por_ano: dict[str, ForcaRelativaEdicao] = {}
    melhor_ano: int | None = None
    melhor_pct: Decimal | None = None

    for ano in VALID_ANOS:
        res = consultar_percentil_enem(nota_dec, prova_code, ano, escopo, data=payload)
        por_ano[str(ano)] = ForcaRelativaEdicao(
            ano=res.ano,
            percentil=res.percentil,
            top_pct=res.top_pct,
            n=res.n,
            n_omitted_differencing=res.n_omitted_differencing,
            suppressed=res.suppressed,
            posicao_faixa=res.posicao_faixa,
        )
        if res.percentil is not None and (melhor_pct is None or res.percentil >= melhor_pct):
            melhor_pct = res.percentil
            melhor_ano = ano

    p23 = por_ano["2023"].percentil
    p24 = por_ano["2024"].percentil
    p25 = por_ano["2025"].percentil

    delta_25_23 = _q2(p25 - p23) if (p25 is not None and p23 is not None) else None
    delta_25_24 = _q2(p25 - p24) if (p25 is not None and p24 is not None) else None

    return ComparativoPercentilMultiEnem(
        nota=nota_q2,
        prova=prova_code,
        escopo=escopo,
        por_ano=por_ano,
        melhor_ano=melhor_ano,
        delta_percentil_25_minus_23=delta_25_23,
        delta_percentil_25_minus_24=delta_25_24,
    )
