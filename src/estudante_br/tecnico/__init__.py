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

__all__ = [
    "CotasTecnicoInput",
    "CotasTecnicoResult",
    "PartiuIfInput",
    "PartiuIfResult",
    "VestibulinhoEtecInput",
    "VestibulinhoEtecResult",
    "calcular_vestibulinho_etec",
    "classificar_cotas_tecnico",
    "verificar_partiu_if",
]
