"""Módulo de acesso ao Ensino Superior (FIES, ProUni, Vestibulares Seriados e Vagas Olímpicas)."""

from __future__ import annotations

from estudante_br.acesso.fies_simulador import (
    FiesSimulacaoInput,
    FiesSimulacaoResult,
    simular_fies_financeiro,
)
from estudante_br.acesso.olimpiadas import (
    CalendarioOlimpiadaItem,
    InstituicaoOlimpicaItem,
    MedalhaTipo,
    OlimpiadaSigla,
    OlimpiadasInput,
    OlimpiadasResult,
    consultar_vagas_olimpicas,
)
from estudante_br.acesso.prouni import (
    ModalidadeBolsaProuni,
    PerfilEscolarProuni,
    ProuniInput,
    ProuniResult,
    simular_prouni_elegibilidade,
)
from estudante_br.acesso.seriados import (
    ProgramaSeriadoId,
    SeriadoInput,
    SeriadoResult,
    calcular_vestibular_seriado,
)

__all__ = [
    "CalendarioOlimpiadaItem",
    "FiesSimulacaoInput",
    "FiesSimulacaoResult",
    "InstituicaoOlimpicaItem",
    "MedalhaTipo",
    "ModalidadeBolsaProuni",
    "OlimpiadaSigla",
    "OlimpiadasInput",
    "OlimpiadasResult",
    "PerfilEscolarProuni",
    "ProgramaSeriadoId",
    "ProuniInput",
    "ProuniResult",
    "SeriadoInput",
    "SeriadoResult",
    "calcular_vestibular_seriado",
    "consultar_vagas_olimpicas",
    "simular_fies_financeiro",
    "simular_prouni_elegibilidade",
]
