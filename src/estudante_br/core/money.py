"""Helpers monetários exatos com Decimal (sem ponto flutuante)."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

CENTAVOS = Decimal("0.01")


def quantize_brl(value: Decimal) -> Decimal:
    """Arredonda um valor monetário em reais para 2 casas decimais (ROUND_HALF_UP)."""
    return value.quantize(CENTAVOS, rounding=ROUND_HALF_UP)


def format_brl(value: Decimal) -> str:
    """Formata um Decimal no padrão monetário brasileiro (ex.: R$ 1.621,00)."""
    quantized = quantize_brl(value)
    en_formatted = f"{quantized:,.2f}"
    pt_formatted = en_formatted.replace(",", "_").replace(".", ",").replace("_", ".")
    return f"R$ {pt_formatted}"


__all__ = [
    "CENTAVOS",
    "format_brl",
    "quantize_brl",
]
