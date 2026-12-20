"""Regras de bolsas de Pós-Graduação (Port. CAPES 133/2023) e prorrogação (Lei 14.925/2024)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import (
    AVISO_LEGAL_TRABALHO,
    ActionStep,
    CrossLink,
    LegalCitation,
)
from estudante_br.core.params import load_params
from estudante_br.core.zero_pii import StrictZeroPIIModel

NivelBolsaPos = Literal["ic", "mestrado", "doutorado", "pos_doc"]
AgenciaPos = Literal["capes_ds", "capes_proex", "capes_prosup", "cnpq", "fap_estadual"]
AtividadeRemuneradaPos = Literal[
    "nenhuma",
    "clt_ou_servidor",
    "autonomo_mei",
    "docencia_ou_pesquisa",
    "outra_bolsa_publica",
]


class PosBolsasInput(StrictZeroPIIModel):
    """Entrada anônima para regras de acúmulo e prorrogação parental na pós-graduação."""

    nivel: NivelBolsaPos = Field(default="mestrado")
    orgao_fomento: AgenciaPos = Field(default="capes_ds")
    atividade_remunerada: AtividadeRemuneradaPos = Field(default="nenhuma")
    anuencia_orientador_ppg: bool = Field(
        default=True,
        description="Indica concordância formal do orientador e da coordenação do PPG.",
    )
    maternidade_paternidade_adocao: bool = Field(
        default=False,
        description="Aplica prorrogação mínima de 180 dias (Lei nº 14.925/2024).",
    )
    data_fim_bolsa_atual: date | None = Field(
        default=None,
        description="Data prevista de término da bolsa (YYYY-MM-DD).",
    )
    data_limite_defesa_atual: date | None = Field(
        default=None,
        description="Data limite prevista de defesa/conclusão (YYYY-MM-DD).",
    )
    competencia: str = Field(default="2026-12")


class PosBolsasResult(BaseModel):
    """Resultado determinístico sobre valor da bolsa, acúmulo e prorrogação parental."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    nivel: NivelBolsaPos
    orgao_fomento: AgenciaPos
    valor_bolsa_mensal: Decimal
    acumulo_permitido: bool
    justificativa_acumulo: str
    prorrogacao_parental_dias: int
    nova_data_fim_bolsa: date | None
    nova_data_limite_defesa: date | None
    texto_protocolo_sugerido: str
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    cross_links: list[CrossLink]
    aviso_legal: str


def avaliar_pos_graduacao_bolsas(inp: PosBolsasInput) -> PosBolsasResult:
    """Avalia acúmulo de bolsa CAPES/CNPq e prorrogação da Lei nº 14.925/2024."""
    params = load_params(inp.competencia)
    valores: dict[NivelBolsaPos, Decimal] = {
        "ic": params.bolsas.pibic_mensal,
        "mestrado": params.bolsas.capes_mestrado_mensal,
        "doutorado": params.bolsas.capes_doutorado_mensal,
        "pos_doc": params.bolsas.capes_posdoc_mensal,
    }
    valor = valores[inp.nivel]
    alertas: list[str] = []

    if inp.atividade_remunerada == "nenhuma":
        acumulo_ok = True
        just = "Sem atividade remunerada paralela: bolsa mantida integralmente conforme edital."
    elif inp.atividade_remunerada == "outra_bolsa_publica":
        acumulo_ok = False
        just = (
            "Vedado o acúmulo de bolsa CAPES/CNPq com outra bolsa de agência pública "
            "federal de mesma natureza."
        )
    elif inp.orgao_fomento == "fap_estadual":
        acumulo_ok = inp.anuencia_orientador_ppg
        just = (
            "Bolsas de FAPs estaduais seguem editais próprios; confirme no termo de outorga "
            "se há permissão de acúmulo com atividade remunerada."
        )
        alertas.append(
            "Algumas fundações estaduais mantêm vedação ou teto específico para vínculo externo."
        )
    elif inp.anuencia_orientador_ppg:
        acumulo_ok = True
        just = (
            "Permitido pela Portaria CAPES nº 133/2023 e normas vigentes do CNPq, desde que "
            "registrada a anuência formal do orientador e da comissão do PPG."
        )
    else:
        acumulo_ok = False
        just = (
            "Sem anuência formal do orientador e do PPG, o acúmulo com atividade remunerada "
            "não atende aos requisitos da Portaria CAPES nº 133/2023."
        )

    dias_prorrog = 0
    nova_fim_bolsa: date | None = None
    nova_defesa: date | None = None
    if inp.maternidade_paternidade_adocao:
        dias_prorrog = params.bolsas.prorrogacao_parental_dias
        delta = timedelta(days=dias_prorrog)
        if inp.data_fim_bolsa_atual is not None:
            nova_fim_bolsa = inp.data_fim_bolsa_atual + delta
        if inp.data_limite_defesa_atual is not None:
            nova_defesa = inp.data_limite_defesa_atual + delta
        alertas.append(
            f"Lei nº 14.925/2024 garante prorrogação mínima de {dias_prorrog} dias para "
            "conclusão e vigência da bolsa em caso de parto, nascimento ou adoção."
        )

    if inp.maternidade_paternidade_adocao:
        protocolo = (
            f"Solicito a prorrogação mínima de {dias_prorrog} dias no prazo de conclusão/defesa "
            "e na vigência da bolsa de pesquisa, com fundamento na Lei nº 14.925/2024."
        )
    elif inp.atividade_remunerada == "nenhuma":
        protocolo = (
            "Solicito a manutenção regular da bolsa de pesquisa e confirmação dos prazos de "
            "vigência/defesa junto à secretaria do PPG."
        )
    else:
        protocolo = (
            "Solicito o registro formal da anuência do orientador e da coordenação do PPG "
            "para acúmulo de bolsa com atividade remunerada, nos termos da Portaria CAPES "
            "nº 133/2023."
        )

    if params.meta.provisional and params.meta.nota_provisoria:
        alertas.append(params.meta.nota_provisoria)

    citacoes = [
        LegalCitation(
            norma="Portaria CAPES nº 133/2023",
            dispositivo="arts. 1º a 4º (acúmulo de bolsas com atividade remunerada)",
            url_oficial="https://www.gov.br/capes/pt-br",
        ),
        LegalCitation(
            norma="Lei nº 14.925/2024",
            dispositivo="prorrogação mínima de 180 dias (maternidade, paternidade e adoção)",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2024/lei/l14925.htm",
        ),
    ]

    passos = [
        ActionStep(
            ordem=1,
            canal="Orientador(a) e Coordenação do PPG",
            acao="Registrar solicitação formal no sistema acadêmico com anuência documentada.",
        ),
        ActionStep(
            ordem=2,
            canal="Pró-Reitoria de Pós-Graduação (PRPG)",
            acao="Acompanhar atualização da vigência no sistema da agência (SCBA/CAPES ou CNPq).",
            url_oficial="https://www.gov.br/capes/pt-br",
        ),
    ]

    cross_links = [
        CrossLink(
            projeto="estudante-br",
            ferramenta="PNAES & Matriz de Acúmulo (Graduação)",
            descricao="Para bolsas de graduação, estágio e impacto no CadÚnico/Bolsa Família.",
            url="#bolsas",
        ),
    ]

    return PosBolsasResult(
        competencia=params.meta.competencia,
        nivel=inp.nivel,
        orgao_fomento=inp.orgao_fomento,
        valor_bolsa_mensal=valor,
        acumulo_permitido=acumulo_ok,
        justificativa_acumulo=just,
        prorrogacao_parental_dias=dias_prorrog,
        nova_data_fim_bolsa=nova_fim_bolsa,
        nova_data_limite_defesa=nova_defesa,
        texto_protocolo_sugerido=protocolo,
        alertas=alertas,
        citacoes_legais=citacoes,
        passos=passos,
        cross_links=cross_links,
        aviso_legal=AVISO_LEGAL_TRABALHO,
    )
