"""Escudo de direitos no Ensino Superior Privado (Leis 9.870/1999, 9.536/1997 e Port. 1.095)."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import AVISO_LEGAL, ActionStep, LegalCitation
from estudante_br.core.zero_pii import StrictZeroPIIModel

SituacaoIesPrivada = Literal[
    "retencao_documentos_inadimplencia",
    "taxa_emissao_diploma",
    "transferencia_ex_officio",
    "reajuste_mensalidade",
    "cancelamento_matricula",
]
TipoIes = Literal["publica", "privada"]


class IesPrivadaInput(StrictZeroPIIModel):
    """Entrada anônima para auditoria de direitos em faculdade/universidade privada."""

    situacao: SituacaoIesPrivada = Field(
        default="retencao_documentos_inadimplencia",
        description="Situação enfrentada pelo estudante junto à IES.",
    )
    servidor_publico_ou_militar: bool = Field(
        default=False,
        description="Indica se é servidor público/militar ou dependente (Lei 9.536/1997).",
    )
    ies_origem_tipo: TipoIes = Field(default="privada")
    ies_destino_tipo: TipoIes = Field(default="privada")
    valor_cobrado: Decimal | None = Field(default=None, ge=Decimal("0"))
    percentual_retido: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("100"))


class IesPrivadaResult(BaseModel):
    """Resultado determinístico da auditoria de direitos no Ensino Superior Privado."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    situacao: SituacaoIesPrivada
    irregularidade_detectada: bool
    fundamentacao: str
    texto_protocolo_sugerido: str
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    aviso_legal: str


def auditar_direitos_ies_privada(inp: IesPrivadaInput) -> IesPrivadaResult:
    """Avalia legalidade da conduta da IES e gera minuta Zero-PII para protocolo."""
    irregular = False
    fundamentacao = ""
    protocolo = ""
    alertas: list[str] = []
    citacoes: list[LegalCitation] = []

    if inp.situacao == "retencao_documentos_inadimplencia":
        irregular = True
        fundamentacao = (
            "A Lei nº 9.870/1999 (art. 6º) proíbe retenção de documentos escolares, histórico, "
            "diploma, suspensão de provas ou impedimento de colação de grau por inadimplência."
        )
        protocolo = (
            "Solicito a imediata liberação da documentação acadêmica/realização das avaliações, "
            "nos termos do art. 6º da Lei nº 9.870/1999, que veda penalidades pedagógicas e "
            "retenção de documentos por inadimplência."
        )
        citacoes.append(
            LegalCitation(
                norma="Lei nº 9.870/1999",
                dispositivo="art. 6º",
                url_oficial="https://www.planalto.gov.br/ccivil_03/leis/l9870.htm",
            )
        )
    elif inp.situacao == "taxa_emissao_diploma":
        if inp.valor_cobrado is None or inp.valor_cobrado > Decimal("0"):
            irregular = True
        fundamentacao = (
            "A Portaria Normativa MEC nº 1.095/2018 (art. 18, § 2º) proíbe cobrança de taxa "
            "para expedição e registro da 1ª via do diploma em modelo padrão."
        )
        protocolo = (
            "Requeiro a emissão e o registro gratuitos da 1ª via do diploma em modelo padrão, "
            "conforme previsto na Portaria Normativa MEC nº 1.095/2018 (prazo máximo de 60 dias "
            "para expedição após colação de grau)."
        )
        if not irregular:
            alertas.append("Sem valor cobrado informado acima de zero; confira prazos legais.")
        citacoes.append(
            LegalCitation(
                norma="Portaria Normativa MEC nº 1.095/2018",
                dispositivo="arts. 18 e 19",
                url_oficial="https://www.gov.br/mec/pt-br",
            )
        )
    elif inp.situacao == "transferencia_ex_officio":
        congenere = inp.ies_origem_tipo == inp.ies_destino_tipo
        if not inp.servidor_publico_ou_militar:
            irregular = False
            fundamentacao = (
                "A transferência ex officio (Lei nº 9.536/1997) aplica-se apenas a servidor "
                "público federal civil ou militar (ou dependente) removido de ofício no interesse "
                "da Administração."
            )
            alertas.append("Requisito subjetivo de servidor público/militar não assinalado.")
        elif not congenere:
            irregular = False
            fundamentacao = (
                "Pelo entendimento do STF na ADI 3324, exige-se congeneridade entre as "
                "instituições (pública → pública ou privada → privada), salvo inexistência "
                "de instituição congênere na localidade de destino."
            )
            alertas.append(
                "Origem e destino têm naturezas distintas; verifique se há IES congênere "
                "com curso equivalente na cidade de destino."
            )
        else:
            irregular = True
            fundamentacao = (
                "Atendidos os requisitos de remoção ex officio e congeneridade, a IES é obrigada "
                "a aceitar a matrícula em qualquer época do ano e independentemente de vaga "
                "(Lei nº 9.536/1997 e STF ADI 3324)."
            )
        protocolo = (
            "Com base na Lei nº 9.536/1997 e no entendimento do STF (ADI 3324), solicito a "
            "efetivação de transferência ex officio mediante comprovação da remoção de ofício "
            "e da congeneridade institucional."
        )
        citacoes.append(
            LegalCitation(
                norma="Lei nº 9.536/1997",
                dispositivo="art. 1º (c/c STF ADI 3324)",
                url_oficial="https://www.planalto.gov.br/ccivil_03/leis/l9536.htm",
            )
        )
    elif inp.situacao == "reajuste_mensalidade":
        irregular = True
        fundamentacao = (
            "A Lei nº 9.870/1999 (art. 1º) exige reajuste anual (vedados aumentos semestrais) "
            "justificado por planilha de variação de custos de pessoal e custeio."
        )
        protocolo = (
            "Nos termos do art. 1º da Lei nº 9.870/1999, solicito a apresentação da planilha "
            "de custos que fundamenta o reajuste da anuidade/semestralidade vigente."
        )
        citacoes.append(
            LegalCitation(
                norma="Lei nº 9.870/1999",
                dispositivo="art. 1º",
                url_oficial="https://www.planalto.gov.br/ccivil_03/leis/l9870.htm",
            )
        )
    else:  # cancelamento_matricula
        ret = inp.percentual_retido if inp.percentual_retido is not None else Decimal("0")
        irregular = ret > Decimal("10")
        fundamentacao = (
            "Retenção superior a 10% sobre valores pagos antes do início das aulas é "
            "amplamente considerada abusiva pela jurisprudência e pelo CDC (art. 51)."
        )
        protocolo = (
            "Solicito o cancelamento de matrícula e a devolução proporcional dos valores pagos, "
            "afastando retenção abusiva superior ao limite razoável de custos administrativos "
            "(CDC, art. 51, IV)."
        )
        if not irregular:
            alertas.append(f"Percentual retido ({ret}%) dentro da referência de até 10%.")
        citacoes.append(
            LegalCitation(
                norma="CDC (Lei nº 8.078/1990)",
                dispositivo="art. 51, IV e V",
                url_oficial="https://www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm",
            )
        )

    passos = [
        ActionStep(
            ordem=1,
            canal="Ouvidoria da IES",
            acao="Registrar solicitação formal com número de protocolo e guardar comprovante.",
        ),
        ActionStep(
            ordem=2,
            canal="Portal e-MEC / Ouvidoria MEC",
            acao="Protocolar denúncia regulatória em caso de descumprimento de portarias do MEC.",
            url_oficial="https://emec.mec.gov.br/",
        ),
        ActionStep(
            ordem=3,
            canal="Consumidor.gov.br / Procon",
            acao="Acionar órgãos de defesa do consumidor com o protocolo da IES e contrato.",
            url_oficial="https://www.consumidor.gov.br/",
        ),
    ]

    return IesPrivadaResult(
        situacao=inp.situacao,
        irregularidade_detectada=irregular,
        fundamentacao=fundamentacao,
        texto_protocolo_sugerido=protocolo,
        alertas=alertas,
        citacoes_legais=citacoes,
        passos=passos,
        aviso_legal=AVISO_LEGAL,
    )
