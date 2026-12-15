"""Agendador determinístico de revisão espaçada SuperMemo SM-2 (Zero-PII)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import AVISO_LEGAL_ESTUDO, ActionStep, LegalCitation
from estudante_br.core.zero_pii import StrictZeroPIIModel

_EF_MINIMO = Decimal("1.30")
_DESCRICOES_QUALIDADE: dict[int, str] = {
    0: "Apagão total — erro completo; retorna ao Caderno de Erros para amanhã (1 dia).",
    1: "Resposta incorreta, mas lembrou após ver o gabarito; reforço em 1 dia.",
    2: "Resposta incorreta, porém parecia familiar; reforço no Caderno de Erros em 1 dia.",
    3: "Acerto com dificuldade significativa; consolida sequência com revisão reforçada.",
    4: "Acerto bom após breve hesitação; avança no ciclo normal.",
    5: "Acerto imediato e seguro; maior aumento do fator de facilidade.",
}


class Sm2RevisaoInput(StrictZeroPIIModel):
    """Parâmetros anônimos do algoritmo clássico SM-2 para agendamento da próxima revisão."""

    qualidade: int = Field(
        ge=0,
        le=5,
        description="Autoavaliação de desempenho de 0 (apagão) a 5 (domínio imediato).",
    )
    repeticoes_anteriores: int = Field(
        default=0,
        ge=0,
        le=500,
        description="Número de acertos consecutivos válidos (qualidade >= 3) antes desta sessão.",
    )
    intervalo_anterior_dias: int = Field(
        default=0,
        ge=0,
        le=3650,
        description="Intervalo em dias agendado antes desta revisão (0 no primeiro contato).",
    )
    fator_facilidade_anterior: Decimal = Field(
        default=Decimal("2.50"),
        ge=_EF_MINIMO,
        le=Decimal("4.00"),
        description="Ease Factor (EF) anterior entre 1.30 e 4.00 (padrão inicial 2.50).",
    )
    data_revisao: date = Field(
        default_factory=date.today,
        description="Data base da sessão (YYYY-MM-DD) para calcular a próxima revisão.",
    )


class Sm2RevisaoResult(BaseModel):
    """Resultado determinístico do agendamento SM-2 e status no Caderno de Erros."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    qualidade: int
    descricao_qualidade: str
    repeticoes_novas: int
    intervalo_novo_dias: int
    fator_facilidade_novo: Decimal
    data_revisao: date
    proxima_revisao_data: date
    entra_caderno_erros: bool
    revisao_reforcada: bool
    recomendacao: str
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    aviso_legal: str


def calcular_revisao_sm2(entrada: Sm2RevisaoInput) -> Sm2RevisaoResult:
    """Executa uma iteração pura e determinística do algoritmo SuperMemo SM-2."""
    q = entrada.qualidade
    rep = entrada.repeticoes_anteriores
    prev_interval = entrada.intervalo_anterior_dias
    prev_ef = entrada.fator_facilidade_anterior

    gap = Decimal(5 - q)
    delta = Decimal("0.10") - gap * (Decimal("0.08") + gap * Decimal("0.02"))
    raw_ef = (prev_ef + delta).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    novo_ef = raw_ef if raw_ef >= _EF_MINIMO else _EF_MINIMO

    if q < 3:
        repeticoes_novas = 0
        intervalo_novo_dias = 1
        entra_caderno_erros = True
        revisao_reforcada = True
        recomendacao = (
            "Item encaminhado ao Caderno de Erros (nota < 3). Revise a resolução completa "
            "e refaça em 1 dia para reconstruir retenção."
        )
    else:
        if rep == 0:
            intervalo_novo_dias = 1
        elif rep == 1:
            intervalo_novo_dias = 6
        else:
            intervalo_novo_dias = max(
                1,
                int(
                    (Decimal(prev_interval) * novo_ef).quantize(
                        Decimal("1"),
                        rounding=ROUND_HALF_UP,
                    )
                ),
            )
        repeticoes_novas = rep + 1
        entra_caderno_erros = False
        revisao_reforcada = q == 3
        if q == 3:
            recomendacao = (
                f"Acerto com esforço (q=3): próxima revisão agendada para {intervalo_novo_dias} "
                "dia(s), mantendo alerta de revisão reforçada na mesma semana."
            )
        else:
            recomendacao = (
                f"Retenção sólida (q={q}): sequência avançou para {repeticoes_novas} acerto(s) e "
                f"próxima revisão em {intervalo_novo_dias} dia(s)."
            )

    proxima_data = entrada.data_revisao + timedelta(days=intervalo_novo_dias)

    return Sm2RevisaoResult(
        qualidade=q,
        descricao_qualidade=_DESCRICOES_QUALIDADE[q],
        repeticoes_novas=repeticoes_novas,
        intervalo_novo_dias=intervalo_novo_dias,
        fator_facilidade_novo=novo_ef,
        data_revisao=entrada.data_revisao,
        proxima_revisao_data=proxima_data,
        entra_caderno_erros=entra_caderno_erros,
        revisao_reforcada=revisao_reforcada,
        recomendacao=recomendacao,
        citacoes_legais=[
            LegalCitation(
                norma="Algoritmo SuperMemo SM-2 (Wozniak, 1990) — Agendamento Local Zero-PII",
                dispositivo=(
                    "Fórmula determinística EF' = max(1.30, EF + 0.1 - (5-q)*(0.08+(5-q)*0.02))"
                ),
                resumo=(
                    "Reagendamento espaçado local sem coleta em nuvem: erros (q < 3) retornam "
                    "a 1 dia no Caderno de Erros e acertos expandem o intervalo conforme o EF."
                ),
            )
        ],
        passos=[
            ActionStep(
                ordem=1,
                canal="Caderno de Erros Local (/estudo/)",
                acao=recomendacao,
            )
        ],
        aviso_legal=AVISO_LEGAL_ESTUDO,
    )


__all__ = [
    "Sm2RevisaoInput",
    "Sm2RevisaoResult",
    "calcular_revisao_sm2",
]
