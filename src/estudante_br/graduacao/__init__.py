"""Módulo de Vida Universitária, IES Privada e ABNT Offline (WBS 16 / v0.10.0)."""

from __future__ import annotations

from estudante_br.graduacao.abnt import (
    AbntReferenciaInput,
    AbntResult,
    TipoObraAbnt,
    gerar_e_validar_abnt,
)
from estudante_br.graduacao.cr_ira import (
    ConversaoEscalaItem,
    CrIraInput,
    CrIraResult,
    DisciplinaNotaInput,
    EscalaNota,
    RiscoJubilamento,
    calcular_cr_ira_e_jubilamento,
)
from estudante_br.graduacao.extensao_acc import (
    CategoriaAcc,
    ExtensaoAccInput,
    ExtensaoAccResult,
    GrupoAccInput,
    GrupoAccResumo,
    avaliar_extensao_e_acc,
)
from estudante_br.graduacao.ies_privada import (
    IesPrivadaInput,
    IesPrivadaResult,
    SituacaoIesPrivada,
    TipoIes,
    auditar_direitos_ies_privada,
)

__all__ = [
    "AbntReferenciaInput",
    "AbntResult",
    "CategoriaAcc",
    "ConversaoEscalaItem",
    "CrIraInput",
    "CrIraResult",
    "DisciplinaNotaInput",
    "EscalaNota",
    "ExtensaoAccInput",
    "ExtensaoAccResult",
    "GrupoAccInput",
    "GrupoAccResumo",
    "IesPrivadaInput",
    "IesPrivadaResult",
    "RiscoJubilamento",
    "SituacaoIesPrivada",
    "TipoIes",
    "TipoObraAbnt",
    "auditar_direitos_ies_privada",
    "avaliar_extensao_e_acc",
    "calcular_cr_ira_e_jubilamento",
    "gerar_e_validar_abnt",
]
