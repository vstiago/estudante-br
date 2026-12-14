"""Módulo de acesso financeiro ao Ensino Superior (FIES / FIES Social / ProUni+FIES)."""

from __future__ import annotations

from estudante_br.acesso.fies_simulador import (
    FiesSimulacaoInput,
    FiesSimulacaoResult,
    simular_fies_financeiro,
)

__all__ = [
    "FiesSimulacaoInput",
    "FiesSimulacaoResult",
    "simular_fies_financeiro",
]
