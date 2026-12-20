"""Calculadora determinística de CR/IRA/CRA, conversão de escalas e risco de jubilamento."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import AVISO_LEGAL, LegalCitation
from estudante_br.core.zero_pii import StrictZeroPIIModel

EscalaNota = Literal["nota_10", "nota_100", "mencao_unb", "conceito_af"]
RiscoJubilamento = Literal["baixo", "atencao", "critico"]

_TWO_DEC = Decimal("0.01")

_MENCAO_UNB_MAP: dict[str, tuple[Decimal, Decimal, Decimal]] = {
    "SS": (Decimal("9.50"), Decimal("95.00"), Decimal("4.00")),
    "MS": (Decimal("8.00"), Decimal("80.00"), Decimal("3.50")),
    "MM": (Decimal("6.00"), Decimal("60.00"), Decimal("2.70")),
    "MI": (Decimal("4.00"), Decimal("40.00"), Decimal("1.50")),
    "II": (Decimal("2.00"), Decimal("20.00"), Decimal("0.70")),
    "SR": (Decimal("0.00"), Decimal("0.00"), Decimal("0.00")),
}

_CONCEITO_AF_MAP: dict[str, tuple[Decimal, Decimal, Decimal]] = {
    "A": (Decimal("9.50"), Decimal("95.00"), Decimal("4.00")),
    "B": (Decimal("8.00"), Decimal("80.00"), Decimal("3.30")),
    "C": (Decimal("6.50"), Decimal("65.00"), Decimal("2.50")),
    "D": (Decimal("5.00"), Decimal("50.00"), Decimal("1.70")),
    "F": (Decimal("0.00"), Decimal("0.00"), Decimal("0.00")),
}


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_TWO_DEC, rounding=ROUND_HALF_UP)


class DisciplinaNotaInput(StrictZeroPIIModel):
    """Par anônimo de créditos e nota para ponderação."""

    creditos: int = Field(ge=1, le=60, description="Quantidade de créditos da disciplina.")
    nota: Decimal = Field(ge=Decimal("0"), le=Decimal("100"), description="Nota obtida.")


class CrIraInput(StrictZeroPIIModel):
    """Entrada anônima para cálculo de CR/IRA/CRA, conversão e risco de integralização."""

    escala: EscalaNota = Field(
        default="nota_10",
        description="Escala de origem do CR/IRA informado.",
    )
    cr_atual: Decimal = Field(
        ge=Decimal("0"),
        le=Decimal("100"),
        description="Índice atual (0-10 para nota_10 ou 0-100 para nota_100).",
    )
    creditos_concluidos: int = Field(
        ge=0,
        le=1000,
        description="Total de créditos já cursados/computados no índice.",
    )
    creditos_restantes_proximos: int = Field(
        default=20,
        ge=0,
        le=500,
        description="Créditos previstos para o próximo período (ou restantes para a meta).",
    )
    cr_meta: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        le=Decimal("100"),
        description="Meta de CR/IRA desejada na mesma escala de cr_atual.",
    )
    semestres_cursados: int = Field(default=1, ge=0, le=40)
    prazo_maximo_semestres: int = Field(default=14, ge=1, le=40)
    trancamentos_usados: int = Field(default=0, ge=0, le=20)
    limite_trancamentos: int = Field(default=4, ge=0, le=20)
    mencao_ou_conceito_converter: str | None = Field(
        default=None,
        max_length=4,
        description="Opcional: menção UnB (SS/MS/MM/MI/II/SR) ou conceito (A/B/C/D/F).",
    )


class ConversaoEscalaItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    origem: str
    nota_10: Decimal
    nota_100: Decimal
    gpa_4: Decimal


class CrIraResult(BaseModel):
    """Resultado determinístico do cálculo de CR/IRA/CRA e integralização."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    escala: EscalaNota
    cr_atual: Decimal
    cr_escala_10: Decimal
    cr_escala_100: Decimal
    gpa_4_equivalente: Decimal
    cr_meta: Decimal | None
    nota_media_necessaria_proximos: Decimal | None
    meta_viavel: bool | None
    semestres_restantes: int
    trancamentos_restantes: int
    risco_jubilamento: RiscoJubilamento
    conversao_mencao: ConversaoEscalaItem | None
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    aviso_legal: str


def calcular_cr_ira_e_jubilamento(inp: CrIraInput) -> CrIraResult:
    """Calcula CR/IRA normalizado, meta para próximos créditos e risco de jubilamento."""
    max_escala = Decimal("100") if inp.escala == "nota_100" else Decimal("10")
    if inp.escala in {"nota_10", "mencao_unb", "conceito_af"} and inp.cr_atual > Decimal("10"):
        raise ValueError("Para a escala selecionada, cr_atual deve estar entre 0 e 10.")

    if inp.escala == "nota_100":
        cr_10 = _q2(inp.cr_atual / Decimal("10"))
        cr_100 = _q2(inp.cr_atual)
    else:
        cr_10 = _q2(inp.cr_atual)
        cr_100 = _q2(inp.cr_atual * Decimal("10"))

    gpa_4 = _q2((cr_10 / Decimal("10")) * Decimal("4"))
    alertas: list[str] = []

    nota_nec: Decimal | None = None
    meta_viavel: bool | None = None
    if inp.cr_meta is not None:
        if inp.cr_meta > max_escala:
            raise ValueError(f"cr_meta ({inp.cr_meta}) acima do máximo da escala ({max_escala}).")
        if inp.creditos_restantes_proximos == 0:
            meta_viavel = inp.cr_atual >= inp.cr_meta
            nota_nec = Decimal("0.00")
            alertas.append(
                "Sem créditos restantes informados: meta comparada diretamente ao CR atual."
            )
        else:
            total_cred = Decimal(inp.creditos_concluidos + inp.creditos_restantes_proximos)
            pontos_atuais = inp.cr_atual * Decimal(inp.creditos_concluidos)
            pontos_alvo = inp.cr_meta * total_cred
            falta = pontos_alvo - pontos_atuais
            if falta <= Decimal("0"):
                nota_nec = Decimal("0.00")
                meta_viavel = True
                alertas.append("Meta já garantida mesmo com nota mínima nos próximos créditos.")
            else:
                nota_nec = _q2(falta / Decimal(inp.creditos_restantes_proximos))
                meta_viavel = nota_nec <= max_escala
                if not meta_viavel:
                    alertas.append(
                        f"Meta inatingível nos próximos {inp.creditos_restantes_proximos} "
                        f"crédito(s): exigiria média {nota_nec}, acima do teto {max_escala}."
                    )
                else:
                    alertas.append(
                        f"Para atingir {inp.cr_meta}, mantenha média mínima de {nota_nec} "
                        f"nos próximos {inp.creditos_restantes_proximos} crédito(s)."
                    )

    semestres_restantes = inp.prazo_maximo_semestres - inp.semestres_cursados
    trancamentos_restantes = max(0, inp.limite_trancamentos - inp.trancamentos_usados)

    if semestres_restantes <= 1:
        risco: RiscoJubilamento = "critico"
        alertas.append(
            "Risco crítico de jubilamento/desligamento: 1 semestre ou menos até o prazo máximo "
            "de integralização. Procure a coordenação para plano de estudos ou dilação."
        )
    elif semestres_restantes <= 2:
        risco = "atencao"
        alertas.append("Atenção ao prazo máximo de integralização: restam apenas 2 semestres.")
    else:
        risco = "baixo"

    if trancamentos_restantes == 0:
        alertas.append("Limite de trancamentos informado já foi atingido.")

    conv_item: ConversaoEscalaItem | None = None
    if inp.mencao_ou_conceito_converter:
        key = inp.mencao_ou_conceito_converter.strip().upper()
        if key in _MENCAO_UNB_MAP:
            n10, n100, g4 = _MENCAO_UNB_MAP[key]
            conv_item = ConversaoEscalaItem(origem=key, nota_10=n10, nota_100=n100, gpa_4=g4)
        elif key in _CONCEITO_AF_MAP:
            n10, n100, g4 = _CONCEITO_AF_MAP[key]
            conv_item = ConversaoEscalaItem(origem=key, nota_10=n10, nota_100=n100, gpa_4=g4)
        else:
            alertas.append(
                f"Menção/conceito '{key}' não reconhecido (use SS/MS/MM/MI/II/SR ou A/B/C/D/F)."
            )

    citacoes = [
        LegalCitation(
            norma="LDB (Lei nº 9.394/1996)",
            dispositivo="arts. 47 e 53 (autonomia didático-científica e integralização)",
            url_oficial="https://www.planalto.gov.br/ccivil_03/leis/l9394.htm",
        ),
    ]

    return CrIraResult(
        escala=inp.escala,
        cr_atual=_q2(inp.cr_atual),
        cr_escala_10=cr_10,
        cr_escala_100=cr_100,
        gpa_4_equivalente=gpa_4,
        cr_meta=_q2(inp.cr_meta) if inp.cr_meta is not None else None,
        nota_media_necessaria_proximos=nota_nec,
        meta_viavel=meta_viavel,
        semestres_restantes=semestres_restantes,
        trancamentos_restantes=trancamentos_restantes,
        risco_jubilamento=risco,
        conversao_mencao=conv_item,
        alertas=alertas,
        citacoes_legais=citacoes,
        aviso_legal=AVISO_LEGAL,
    )
