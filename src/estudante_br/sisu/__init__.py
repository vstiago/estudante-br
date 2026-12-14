"""Módulo de regras de ingresso no Ensino Superior via SISU."""

from __future__ import annotations

from estudante_br.sisu.cotas import ChecklistGrupo, CotasInput, CotasResult, classificar_cotas_sisu
from estudante_br.sisu.engine import (
    ModalidadeOfertaAvaliada,
    NotasEnemEdicao,
    PeDeMeiaBadge,
    ResultadoOfertaSisu,
    SisuSimulacaoInput,
    SisuSimulacaoResult,
    simular_sisu_com_catalogo,
    simular_sisu_multi_enem,
)

__all__ = [
    "ChecklistGrupo",
    "CotasInput",
    "CotasResult",
    "ModalidadeOfertaAvaliada",
    "NotasEnemEdicao",
    "PeDeMeiaBadge",
    "ResultadoOfertaSisu",
    "SisuSimulacaoInput",
    "SisuSimulacaoResult",
    "classificar_cotas_sisu",
    "simular_sisu_com_catalogo",
    "simular_sisu_multi_enem",
]
