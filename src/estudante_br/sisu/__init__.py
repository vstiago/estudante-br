"""Módulo de regras de ingresso no Ensino Superior via SISU."""

from __future__ import annotations

from estudante_br.sisu.cotas import ChecklistGrupo, CotasInput, CotasResult, classificar_cotas_sisu
from estudante_br.sisu.engine import (
    IndicadoresQualidadeEmec,
    ModalidadeOfertaAvaliada,
    NotasEnemEdicao,
    PeDeMeiaBadge,
    ResultadoOfertaSisu,
    SisuSimulacaoInput,
    SisuSimulacaoResult,
    StatusQualidadeEmec,
    simular_sisu_com_catalogo,
    simular_sisu_multi_enem,
)

__all__ = [
    "ChecklistGrupo",
    "CotasInput",
    "CotasResult",
    "IndicadoresQualidadeEmec",
    "ModalidadeOfertaAvaliada",
    "NotasEnemEdicao",
    "PeDeMeiaBadge",
    "ResultadoOfertaSisu",
    "SisuSimulacaoInput",
    "SisuSimulacaoResult",
    "StatusQualidadeEmec",
    "classificar_cotas_sisu",
    "simular_sisu_com_catalogo",
    "simular_sisu_multi_enem",
]
