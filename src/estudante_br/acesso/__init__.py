"""Módulo de acesso ao Ensino Superior (FIES, ProUni, Vestibulares Seriados e Vagas Olímpicas)."""

from __future__ import annotations

from estudante_br.acesso.enem_proprio import (
    ENEM_PROPRIO_SCHEMA,
    CatalogoEnemProprioDecodificado,
    EnemEdicaoInput,
    EnemProprioInput,
    EnemProprioResult,
    InstituicaoDecodificada,
    OfertaDecodificada,
    ResultadoOfertaEnemProprio,
    ResumoInstituicaoEnemProprio,
    decode_enem_proprio_catalog,
    load_enem_proprio_catalog,
    simular_enem_fora_sisu,
)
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
    "ENEM_PROPRIO_SCHEMA",
    "CalendarioOlimpiadaItem",
    "CatalogoEnemProprioDecodificado",
    "EnemEdicaoInput",
    "EnemProprioInput",
    "EnemProprioResult",
    "FiesSimulacaoInput",
    "FiesSimulacaoResult",
    "InstituicaoDecodificada",
    "InstituicaoOlimpicaItem",
    "MedalhaTipo",
    "ModalidadeBolsaProuni",
    "OfertaDecodificada",
    "OlimpiadaSigla",
    "OlimpiadasInput",
    "OlimpiadasResult",
    "PerfilEscolarProuni",
    "ProgramaSeriadoId",
    "ProuniInput",
    "ProuniResult",
    "ResultadoOfertaEnemProprio",
    "ResumoInstituicaoEnemProprio",
    "SeriadoInput",
    "SeriadoResult",
    "calcular_vestibular_seriado",
    "consultar_vagas_olimpicas",
    "decode_enem_proprio_catalog",
    "load_enem_proprio_catalog",
    "simular_enem_fora_sisu",
    "simular_fies_financeiro",
    "simular_prouni_elegibilidade",
]
