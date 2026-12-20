"""Módulo de permanência estudantil, bolsas, estágio, jovem aprendiz e meia-entrada."""

from __future__ import annotations

from estudante_br.direitos.acessibilidade_provas import (
    AcessibilidadeProvasInput,
    AcessibilidadeProvasResult,
    CondicaoAtendimento,
    ExameTipo,
    consultar_acessibilidade_provas,
)
from estudante_br.direitos.aprendiz import (
    AprendizInput,
    AprendizResult,
    calcular_direitos_aprendiz,
)
from estudante_br.direitos.estagio import (
    EstagioInput,
    EstagioResult,
    SinalFraudeEstagio,
    calcular_direitos_estagio,
)
from estudante_br.direitos.meia_entrada import (
    MeiaEntradaInput,
    MeiaEntradaResult,
    NivelEnsinoMeiaEntrada,
    consultar_meia_entrada_e_passe_livre,
)
from estudante_br.direitos.pnaes_bolsas import (
    AnaliseAcumuloItem,
    PnaesBolsasInput,
    PnaesBolsasResult,
    TipoBolsaOuVinculo,
    verificar_pnaes_e_acumulo_bolsas,
)

__all__ = [
    "AcessibilidadeProvasInput",
    "AcessibilidadeProvasResult",
    "AnaliseAcumuloItem",
    "AprendizInput",
    "AprendizResult",
    "CondicaoAtendimento",
    "EstagioInput",
    "EstagioResult",
    "ExameTipo",
    "MeiaEntradaInput",
    "MeiaEntradaResult",
    "NivelEnsinoMeiaEntrada",
    "PnaesBolsasInput",
    "PnaesBolsasResult",
    "SinalFraudeEstagio",
    "TipoBolsaOuVinculo",
    "calcular_direitos_aprendiz",
    "calcular_direitos_estagio",
    "consultar_acessibilidade_provas",
    "consultar_meia_entrada_e_passe_livre",
    "verificar_pnaes_e_acumulo_bolsas",
]
