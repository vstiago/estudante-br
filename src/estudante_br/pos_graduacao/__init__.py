"""Módulo de Pós-Graduação, Bolsas CAPES/CNPq e Catálogo Sucupira (WBS 17 / v0.11.0)."""

from __future__ import annotations

from estudante_br.pos_graduacao.bolsas_pos import (
    AgenciaPos,
    AtividadeRemuneradaPos,
    NivelBolsaPos,
    PosBolsasInput,
    PosBolsasResult,
    avaliar_pos_graduacao_bolsas,
)
from estudante_br.pos_graduacao.sucupira import (
    ModalidadePpgFiltro,
    SucupiraConsultaInput,
    SucupiraConsultaResult,
    SucupiraPpgItem,
    consultar_catalogo_sucupira,
)

__all__ = [
    "AgenciaPos",
    "AtividadeRemuneradaPos",
    "ModalidadePpgFiltro",
    "NivelBolsaPos",
    "PosBolsasInput",
    "PosBolsasResult",
    "SucupiraConsultaInput",
    "SucupiraConsultaResult",
    "SucupiraPpgItem",
    "avaliar_pos_graduacao_bolsas",
    "consultar_catalogo_sucupira",
]
