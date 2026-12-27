"""Motor determinístico EAP 3PL exato (D = 1.0) para estimativa de nota TRI do ENEM.

Implementação em Python 3.12 puro (apenas stdlib ``math``/``decimal`` + ``pydantic``),
sem ``numpy``, ``scipy``, ``pandas``, ``duckdb`` ou ``openpyxl``.

Especificação validada contra os Microdados do ENEM 2023-2025:
- Modelo logístico 3PL com ``D = 1.0``:
  ``P_i(theta) = c_i + (1 - c_i) / (1 + exp(-a_i * (theta - b_i)))``
  com clip do expoente em ``[-35, 35]`` e probabilidade em ``[1e-12, 1 - 1e-12]``.
- Prior padrão ``N(0, 1)``: ``log_prior = -0.5 * theta^2``.
- Grid de quadratura BILOG-MG ``[-4.0, 4.0]`` com 40 pontos igualmente espaçados
  (passo ``8.0 / 39.0``), validado com ``MAE <= 0.01 pt`` até a cauda extrema ``MT 2025 (967.7)``.
- Regra de borda: ``acertos == 0`` (ou ``itens_validos == 0``) retorna ``nota_estimada = 0.0``.
- Constantes lineares fixas ``(alpha, beta)`` idênticas nos anos 2023-2025.
"""

from __future__ import annotations

import math
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

from pydantic import field_validator, model_validator

from estudante_br.core.zero_pii import StrictZeroPIIModel

AreaTriCode = Literal["CN", "CH", "LC", "MT"]

MODELO_D: float = 1.0
THETA_GRID_MIN: float = -4.0
THETA_GRID_MAX: float = 4.0
THETA_GRID_POINTS: int = 40
THETA_GRID_STEP: float = (THETA_GRID_MAX - THETA_GRID_MIN) / (THETA_GRID_POINTS - 1)

_LOGIT_CLIP: float = 35.0
_PROB_MIN: float = 1e-12
_PROB_MAX: float = 1.0 - 1e-12
_ONE_DEC = Decimal("0.1")
_VALID_AREAS: frozenset[str] = frozenset({"CN", "CH", "LC", "MT"})
_VALID_GAB: frozenset[str] = frozenset({"A", "B", "C", "D", "E", "X"})
_VALID_RESP: frozenset[str] = frozenset({"A", "B", "C", "D", "E", ".", "*"})

ESCALAS_TRI_INEP: dict[AreaTriCode, dict[str, float]] = {
    "CN": {"alpha": 501.15, "beta": 113.09},
    "CH": {"alpha": 501.49, "beta": 112.30},
    "LC": {"alpha": 499.98, "beta": 108.08},
    "MT": {"alpha": 500.03, "beta": 129.62},
}

_THETA_GRID: tuple[float, ...] = tuple(
    THETA_GRID_MIN + idx * THETA_GRID_STEP for idx in range(THETA_GRID_POINTS)
)
_LOG_PRIOR: tuple[float, ...] = tuple(-0.5 * theta * theta for theta in _THETA_GRID)


def _validate_strict_float(val: Any, label: str) -> float:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        raise ValueError(f"{label} deve ser número finito (recebido: {val!r}).")
    out = float(val)
    if not math.isfinite(out):
        raise ValueError(f"{label} deve ser número finito (recebido: {val!r}).")
    return out


def _round_half_up_1(val: float) -> float:
    quantized = Decimal(f"{val:.12f}").quantize(_ONE_DEC, rounding=ROUND_HALF_UP)
    out = float(quantized)
    return 0.0 if out == 0.0 else out


def _round_fixed(val: float, digits: int) -> float:
    out = round(val, digits)
    return 0.0 if out == 0.0 else out


def _compute_item_log_pq(a: float, b: float, c: float) -> tuple[list[float], list[float]]:
    log_p: list[float] = [0.0] * THETA_GRID_POINTS
    log_q: list[float] = [0.0] * THETA_GRID_POINTS
    one_minus_c = 1.0 - c
    for idx, theta in enumerate(_THETA_GRID):
        z = -a * (theta - b)
        if z > _LOGIT_CLIP:
            z = _LOGIT_CLIP
        elif z < -_LOGIT_CLIP:
            z = -_LOGIT_CLIP
        p = c + one_minus_c / (1.0 + math.exp(z))
        if p < _PROB_MIN:
            p = _PROB_MIN
        elif p > _PROB_MAX:
            p = _PROB_MAX
        log_p[idx] = math.log(p)
        log_q[idx] = math.log(1.0 - p)
    return log_p, log_q


def _eap_theta(log_post: list[float]) -> float:
    max_lp = max(log_post)
    num = 0.0
    den = 0.0
    for idx, theta in enumerate(_THETA_GRID):
        weight = math.exp(log_post[idx] - max_lp)
        num += weight * theta
        den += weight
    return num / den


class ItemTri3pl(StrictZeroPIIModel):
    """Parâmetros 3PL e gabarito de um item individual da prova objetiva ENEM."""

    a: float | None = None
    b: float | None = None
    c: float | None = None
    aban: bool = False
    gab: str
    posicao: int | None = None

    @field_validator("a", mode="before")
    @classmethod
    def _validate_a(cls, val: Any) -> float | None:
        if val is None:
            return None
        num = _validate_strict_float(val, "Parâmetro 'a'")
        if num <= 0.0:
            raise ValueError(f"Parâmetro 'a' deve ser > 0 (recebido: {val!r}).")
        return num

    @field_validator("b", mode="before")
    @classmethod
    def _validate_b(cls, val: Any) -> float | None:
        if val is None:
            return None
        return _validate_strict_float(val, "Parâmetro 'b'")

    @field_validator("c", mode="before")
    @classmethod
    def _validate_c(cls, val: Any) -> float | None:
        if val is None:
            return None
        num = _validate_strict_float(val, "Parâmetro 'c'")
        if num < 0.0 or num >= 1.0:
            raise ValueError(f"Parâmetro 'c' deve estar em [0, 1) (recebido: {val!r}).")
        return num

    @field_validator("aban", mode="before")
    @classmethod
    def _validate_aban(cls, val: Any) -> bool:
        if not isinstance(val, bool):
            raise ValueError(f"Campo 'aban' deve ser booleano (recebido: {val!r}).")
        return val

    @field_validator("gab", mode="before")
    @classmethod
    def _validate_gab(cls, val: Any) -> str:
        if not isinstance(val, str):
            raise ValueError(f"Gabarito deve ser string (recebido: {val!r}).")
        code = val.strip().upper()
        if code not in _VALID_GAB:
            raise ValueError(f"Gabarito inválido: {val!r}. Use uma letra em A-E ou 'X' (anulado).")
        return code

    @field_validator("posicao", mode="before")
    @classmethod
    def _validate_posicao(cls, val: Any) -> int | None:
        if val is None:
            return None
        if isinstance(val, bool) or not isinstance(val, int) or val < 1:
            raise ValueError(f"Posição deve ser inteiro >= 1 (recebido: {val!r}).")
        return val

    @model_validator(mode="after")
    def _check_active_params(self) -> ItemTri3pl:
        if (
            not self.aban
            and self.gab != "X"
            and (self.a is None or self.b is None or self.c is None)
        ):
            raise ValueError(
                "Itens válidos (aban=False e gab!='X') exigem parâmetros 'a', 'b' e 'c'."
            )
        return self

    @property
    def is_anulado(self) -> bool:
        return self.aban or self.gab == "X"


class Tri3plInput(StrictZeroPIIModel):
    """Entrada estritamente anônima para estimativa EAP 3PL e autópsia por item."""

    area: AreaTriCode
    respostas: str
    itens: list[ItemTri3pl]

    @field_validator("area", mode="before")
    @classmethod
    def _validate_area(cls, val: Any) -> str:
        if not isinstance(val, str):
            raise ValueError(f"Área inválida: {val!r}. Use CN, CH, LC ou MT.")
        code = val.strip().upper()
        if code not in _VALID_AREAS:
            raise ValueError(f"Área inválida: {val!r}. Use CN, CH, LC ou MT.")
        return code

    @field_validator("respostas", mode="before")
    @classmethod
    def _validate_respostas(cls, val: Any) -> str:
        if not isinstance(val, str):
            raise ValueError(f"Respostas deve ser string (recebido: {val!r}).")
        cleaned = val.strip().upper()
        if not cleaned:
            raise ValueError("Respostas não pode ser vazia.")
        invalid = sorted({ch for ch in cleaned if ch not in _VALID_RESP})
        if invalid:
            raise ValueError(
                f"Respostas contém caractere(s) inválido(s): {invalid}. Use apenas A-E, '.' ou '*'."
            )
        return cleaned

    @model_validator(mode="after")
    def _check_lengths(self) -> Tri3plInput:
        if not self.itens:
            raise ValueError("A lista de itens não pode ser vazia.")
        if len(self.respostas) != len(self.itens):
            raise ValueError(
                f"Tamanho de 'respostas' ({len(self.respostas)}) difere da quantidade "
                f"de 'itens' ({len(self.itens)})."
            )
        return self


class ImpactoItemTri(StrictZeroPIIModel):
    """Impacto marginal na nota TRI ao acertar um item atualmente errado."""

    indice: int
    posicao: int
    resposta: str
    gabarito: str
    a: float
    b: float
    c: float
    nota_com_acerto: float
    delta_se_acertar: float


class Tri3plResult(StrictZeroPIIModel):
    """Resultado determinístico da estimativa EAP 3PL e ranking de custo de coerência."""

    area: AreaTriCode
    alpha: float
    beta: float
    theta_hat: float | None
    nota_estimada: float
    acertos: int
    itens_validos: int
    itens_anulados: int
    b_medio_acertos: float | None
    b_medio_erros: float | None
    top_erros_custo_coerencia: list[ImpactoItemTri]


def estimar_tri_3pl(data: Tri3plInput) -> Tri3plResult:
    """Executa estimativa EAP 3PL exata (D = 1.0) e calcula impacto marginal dos erros."""
    escala = ESCALAS_TRI_INEP[data.area]
    alpha = escala["alpha"]
    beta = escala["beta"]

    log_post = list(_LOG_PRIOR)
    acertos = 0
    itens_validos = 0
    itens_anulados = 0
    b_acertos: list[float] = []
    b_erros: list[float] = []
    erros_cache: list[tuple[int, int, str, str, float, float, float, list[float], list[float]]] = []

    for idx, item in enumerate(data.itens):
        resp = data.respostas[idx]
        if item.is_anulado:
            itens_anulados += 1
            continue
        assert item.a is not None and item.b is not None and item.c is not None
        itens_validos += 1
        a = item.a
        b = item.b
        c = item.c
        log_p, log_q = _compute_item_log_pq(a, b, c)
        is_correct = resp == item.gab
        if is_correct:
            acertos += 1
            b_acertos.append(b)
            for k in range(THETA_GRID_POINTS):
                log_post[k] += log_p[k]
        else:
            b_erros.append(b)
            for k in range(THETA_GRID_POINTS):
                log_post[k] += log_q[k]
            pos = item.posicao if item.posicao is not None else idx + 1
            erros_cache.append((idx, pos, resp, item.gab, a, b, c, log_p, log_q))

    if itens_validos == 0 or acertos == 0:
        theta_hat: float | None = None
        nota_estimada = 0.0
    else:
        theta_raw = _eap_theta(log_post)
        theta_hat = _round_fixed(theta_raw, 6)
        nota_estimada = _round_half_up_1(alpha + beta * theta_raw)

    b_medio_acertos = _round_fixed(sum(b_acertos) / len(b_acertos), 4) if b_acertos else None
    b_medio_erros = _round_fixed(sum(b_erros) / len(b_erros), 4) if b_erros else None

    impactos: list[ImpactoItemTri] = []
    flipped_lp = [0.0] * THETA_GRID_POINTS
    for idx, pos, resp, gab, a, b, c, log_p, log_q in erros_cache:
        for k in range(THETA_GRID_POINTS):
            flipped_lp[k] = log_post[k] - log_q[k] + log_p[k]
        theta_flip = _eap_theta(flipped_lp)
        nota_flip = _round_half_up_1(alpha + beta * theta_flip)
        delta = _round_half_up_1(nota_flip - nota_estimada)
        impactos.append(
            ImpactoItemTri(
                indice=idx,
                posicao=pos,
                resposta=resp,
                gabarito=gab,
                a=a,
                b=b,
                c=c,
                nota_com_acerto=nota_flip,
                delta_se_acertar=delta,
            )
        )

    impactos.sort(key=lambda item: (-item.delta_se_acertar, item.b, item.posicao))

    return Tri3plResult(
        area=data.area,
        alpha=alpha,
        beta=beta,
        theta_hat=theta_hat,
        nota_estimada=nota_estimada,
        acertos=acertos,
        itens_validos=itens_validos,
        itens_anulados=itens_anulados,
        b_medio_acertos=b_medio_acertos,
        b_medio_erros=b_medio_erros,
        top_erros_custo_coerencia=impactos,
    )


__all__ = [
    "ESCALAS_TRI_INEP",
    "MODELO_D",
    "THETA_GRID_MAX",
    "THETA_GRID_MIN",
    "THETA_GRID_POINTS",
    "THETA_GRID_STEP",
    "AreaTriCode",
    "ImpactoItemTri",
    "ItemTri3pl",
    "Tri3plInput",
    "Tri3plResult",
    "estimar_tri_3pl",
]
