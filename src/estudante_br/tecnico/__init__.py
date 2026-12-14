"""Módulo de acesso ao Ensino Técnico Federal (IFs/CEFET/CPII), Partiu IF e Vestibulinhos."""

from estudante_br.tecnico.acesso import (
    CotasTecnicoInput,
    CotasTecnicoResult,
    PartiuIfInput,
    PartiuIfResult,
    VestibulinhoEtecInput,
    VestibulinhoEtecResult,
    calcular_vestibulinho_etec,
    classificar_cotas_tecnico,
    verificar_partiu_if,
)
from estudante_br.tecnico.catalogo import (
    CatalogoTecnicoInput,
    CatalogoTecnicoItem,
    CatalogoTecnicoResult,
    ModalidadeTecnicaFiltro,
    RedeTecnicaFiltro,
    consultar_catalogo_tecnico,
    consultar_catalogo_tecnico_com_catalogo,
)

__all__ = [
    "CatalogoTecnicoInput",
    "CatalogoTecnicoItem",
    "CatalogoTecnicoResult",
    "CotasTecnicoInput",
    "CotasTecnicoResult",
    "ModalidadeTecnicaFiltro",
    "PartiuIfInput",
    "PartiuIfResult",
    "RedeTecnicaFiltro",
    "VestibulinhoEtecInput",
    "VestibulinhoEtecResult",
    "calcular_vestibulinho_etec",
    "classificar_cotas_tecnico",
    "consultar_catalogo_tecnico",
    "consultar_catalogo_tecnico_com_catalogo",
    "verificar_partiu_if",
]
