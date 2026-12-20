"""Direito à vaga em creche (Tema 548 STF), transporte escolar (PNATE) e merenda (PNAE)."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import AVISO_LEGAL_BASICA, ActionStep, LegalCitation
from estudante_br.core.zero_pii import StrictZeroPIIModel

ZonaResidencia = Literal["urbana", "rural"]


class CrecheTransporteInput(StrictZeroPIIModel):
    """Entrada anônima para análise de vaga em creche, transporte e merenda escolar."""

    idade_anos: int = Field(default=3, ge=0, le=18)
    zona_residencia: ZonaResidencia = Field(default="urbana")
    distancia_escola_km: Decimal = Field(default=Decimal("0"), ge=Decimal("0"), le=Decimal("200"))
    negativa_ou_fila_creche: bool = Field(default=False)
    necessidade_alimentar_especial: bool = Field(default=False)
    rede_publica: bool = Field(default=True)


class CrecheTransporteResult(BaseModel):
    """Resultado determinístico sobre creche, PNATE e PNAE."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    etapa_faixa: str
    direito_vaga_imediata: bool
    direito_transporte_gratuito: bool
    direito_alimentacao_adaptada: bool
    texto_protocolo_sugerido: str
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    aviso_legal: str


def avaliar_creche_transporte_merenda(
    inp: CrecheTransporteInput,
) -> CrecheTransporteResult:
    """Avalia direitos de acesso (Tema 548 STF), transporte (PNATE) e alimentação (PNAE)."""
    if inp.idade_anos <= 3:
        etapa = "Creche (0 a 3 anos)"
    elif inp.idade_anos <= 5:
        etapa = "Pré-escola (4 a 5 anos - obrigatória)"
    elif inp.idade_anos <= 14:
        etapa = "Ensino Fundamental (obrigatório)"
    elif inp.idade_anos <= 17:
        etapa = "Ensino Médio (obrigatório)"
    else:
        etapa = "EJA / Educação de Jovens e Adultos"

    # Tema 548 do STF (RE 1.008.166) trata especificamente de Educação Infantil (0 a 5 anos).
    vaga_imediata = inp.rede_publica and inp.idade_anos <= 5
    transporte_ok = inp.rede_publica and (
        inp.zona_residencia == "rural" or inp.distancia_escola_km >= Decimal("2")
    )
    alimentacao_ok = inp.rede_publica and inp.necessidade_alimentar_especial

    alertas: list[str] = []
    if vaga_imediata:
        alertas.append(
            "Tema 548 do STF (RE 1.008.166): o poder público tem dever constitucional imediato "
            "de assegurar vaga em creche e pré-escola, sem alegação genérica de fila de espera."
        )
    if inp.negativa_ou_fila_creche:
        alertas.append(
            "Em caso de negativa ou fila indefinida, solicite certidão/protocolo por escrito e "
            "procure Conselho Tutelar, Defensoria Pública ou Ministério Público Estadual."
        )
    if transporte_ok:
        alertas.append(
            "Transporte escolar público gratuito garantido (LDB art. 4º, VIII / PNATE) em "
            "virtude da zona rural ou distância igual ou superior a 2 km."
        )
    if alimentacao_ok:
        alertas.append(
            "PNAE (Lei nº 11.947/2009 e Lei nº 12.982/2014): direito a cardápio escolar "
            "adaptado mediante laudo ou prescrição nutricional."
        )
    if not inp.rede_publica:
        alertas.append(
            "PNATE e PNAE aplicam-se à rede pública; na rede privada aplicam-se o contrato "
            "educacional e o Código de Defesa do Consumidor."
        )

    base_legal = (
        "Constituição Federal (art. 208), LDB (art. 4º, VIII) e Tema 548 do STF"
        if inp.idade_anos <= 5
        else "Constituição Federal (art. 208) e LDB (art. 4º, VIII)"
    )
    protocolo = (
        f"Com fundamento na {base_legal}, solicito providências referentes à faixa '{etapa}', "
        "incluindo garantia de vaga em unidade próxima à residência, transporte escolar "
        "gratuito (quando aplicável) e alimentação adaptada às necessidades nutricionais."
    )

    citacoes = [
        LegalCitation(
            norma="STF Tema 548 (RE 1.008.166)",
            dispositivo="autoaplicabilidade do direito à vaga em creche e pré-escola",
            url_oficial="https://portal.stf.jus.br/",
        ),
        LegalCitation(
            norma="LDB (Lei nº 9.394/1996)",
            dispositivo="art. 4º, VIII (transporte escolar gratuito)",
            url_oficial="https://www.planalto.gov.br/ccivil_03/leis/l9394.htm",
        ),
        LegalCitation(
            norma="PNAE (Lei nº 11.947/2009 e Lei nº 12.982/2014)",
            dispositivo="alimentação escolar e cardápio adaptado",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2007-2010/2009/lei/l11947.htm",
        ),
    ]

    passos = [
        ActionStep(
            ordem=1,
            canal="Secretaria Municipal/Estadual de Educação",
            acao=(
                "Formalizar requerimento de vaga/transporte/cardápio e guardar número de protocolo."
            ),
        ),
        ActionStep(
            ordem=2,
            canal="Conselho Tutelar / Defensoria Pública / MPE",
            acao="Acionar órgãos de proteção em caso de recusa ou omissão após o protocolo.",
        ),
    ]

    return CrecheTransporteResult(
        etapa_faixa=etapa,
        direito_vaga_imediata=vaga_imediata,
        direito_transporte_gratuito=transporte_ok,
        direito_alimentacao_adaptada=alimentacao_ok,
        texto_protocolo_sugerido=protocolo,
        alertas=alertas,
        citacoes_legais=citacoes,
        passos=passos,
        aviso_legal=AVISO_LEGAL_BASICA,
    )
