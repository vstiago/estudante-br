"""Módulo de regras de ingresso no Ensino Superior via SISU."""

from __future__ import annotations

from estudante_br.sisu.cotas import ChecklistGrupo, CotasInput, CotasResult, classificar_cotas_sisu

__all__ = [
    "ChecklistGrupo",
    "CotasInput",
    "CotasResult",
    "classificar_cotas_sisu",
]
