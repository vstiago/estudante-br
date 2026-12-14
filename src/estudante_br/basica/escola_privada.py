"""Escudo determinístico de direitos na rede privada de ensino (Lei nº 9.870/1999 e CDC)."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import AVISO_LEGAL_BASICA, ActionStep, LegalCitation
from estudante_br.core.money import format_brl, quantize_brl
from estudante_br.core.params import load_params
from estudante_br.core.zero_pii import StrictZeroPIIModel

SituacaoEscolaPrivada = Literal[
    "retencao_documentos",
    "sancao_pedagogica_inadimplencia",
    "reajuste_anuidade",
    "desistencia_antes_aulas",
    "rematricula_inadimplente",
]


class EscolaPrivadaInput(StrictZeroPIIModel):
    """Entrada anônima para consulta de direitos contratuais em escola privada."""

    situacao: SituacaoEscolaPrivada = Field(
        description="Conflito analisado na relação com instituição privada de ensino.",
    )
    dias_antecedencia_planilha: int | None = Field(
        default=None,
        ge=0,
        le=365,
        description="Dias entre divulgação do reajuste/planilha e o término das inscrições.",
    )
    valor_pago_antecipado: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        description="Valor pago na reserva/primeira parcela em caso de desistência prévia.",
    )
    percentual_retencao_exigido: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        le=Decimal("100"),
        description="Percentual de retenção cobrado pela escola sobre valor pago antecipadamente.",
    )
    inadimplencia_no_ano_anterior: bool = Field(
        default=False,
        description="Indica existência de parcelas em atraso do período letivo anterior.",
    )
    competencia: str = Field(default="2026-12", description="Competência TOML.")


class EscolaPrivadaResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    situacao: SituacaoEscolaPrivada
    pratica_ilegal_ou_abusiva: bool
    enquadramento_legal: str
    explicacao_detalhada: str
    valor_pago_antecipado: Decimal | None
    valor_referencia_max_10pct: Decimal | None
    valor_retencao_exigido: Decimal | None
    valor_restituicao_minima_referencia: Decimal | None
    prazo_legal_planilha_dias: int
    direitos_garantidos: list[str]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    aviso_legal: str


def verificar_escola_privada(entrada: EscolaPrivadaInput) -> EscolaPrivadaResult:
    """Avalia retenção de documentos, sanções, reajuste, desistência e renovação (Lei 9.870)."""
    params = load_params(entrada.competencia)
    b = params.basica
    prazo_dias = b.escola_privada_prazo_planilha_dias
    teto_ret_pct = b.escola_privada_retencao_referencia_max_pct

    pago = (
        quantize_brl(entrada.valor_pago_antecipado)
        if entrada.valor_pago_antecipado is not None
        else None
    )
    max_10 = quantize_brl((pago * teto_ret_pct) / Decimal("100")) if pago is not None else None
    ret_exigida = (
        quantize_brl((pago * entrada.percentual_retencao_exigido) / Decimal("100"))
        if (pago is not None and entrada.percentual_retencao_exigido is not None)
        else None
    )
    restituicao_min = (
        quantize_brl(pago - max_10) if (pago is not None and max_10 is not None) else None
    )

    alertas: list[str] = []
    direitos: list[str] = [
        "Durante o ano ou semestre letivo contratado, são vedadas sanções pedagógicas e retenção "
        "de histórico ou transferência por inadimplência (Lei nº 9.870/1999, art. 6º)."
    ]

    if entrada.situacao == "retencao_documentos":
        pratica_ilegal = True
        enquadramento = (
            "PROIBIDA POR LEI - Retenção de documentos escolares (Lei 9.870/1999, art. 6º)"
        )
        explicacao = (
            "A instituição de ensino não pode reter histórico escolar, guia de transferência, "
            "certificados ou boletins por atraso em mensalidades em nenhum mês do ano."
        )
        direitos.append(
            "Obrigação imediata de expedição dos documentos de transferência quando solicitados."
        )
        alertas.append(
            "A dívida civil deve ser cobrada pelos meios regulares sem constrangimento, não "
            "podendo impedir o estudante de mudar de escola (ECA art. 53)."
        )

    elif entrada.situacao == "sancao_pedagogica_inadimplencia":
        pratica_ilegal = True
        enquadramento = (
            "PROIBIDA POR LEI - Sanção pedagógica por inadimplência (Lei 9.870/1999, art. 6º)"
        )
        explicacao = (
            "São expressamente proibidos a suspensão de provas escolares, a retenção de documentos "
            "escolares ou a aplicação de quaisquer penalidades pedagógicas ou exposição "
            "constrangedora do aluno em razão de atraso no pagamento."
        )
        direitos.append(
            "Participação normal em aulas, avaliações, atividades e acesso ao boletim até o "
            "encerramento do período letivo contratado."
        )
        alertas.append(
            "Cobranças não podem expor o estudante em sala de aula nem bloquear notas no portal "
            "durante o ano letivo vigente (Lei nº 9.870/1999, art. 6º e CDC art. 42)."
        )

    elif entrada.situacao == "reajuste_anuidade":
        antecedencia = entrada.dias_antecedencia_planilha
        if antecedencia is not None and antecedencia < prazo_dias:
            pratica_ilegal = True
            enquadramento = (
                f"IRREGULAR - Divulgação fora do prazo legal mínimo de {prazo_dias} dias "
                "(Lei 9.870/1999, art. 2º)"
            )
            explicacao = (
                f"O texto da proposta contratual, o valor apurado e a planilha de custos devem ser "
                f"divulgados em local de fácil acesso com pelo menos {prazo_dias} dias de "
                f"antecedência ao encerramento das rematrículas (informado: {antecedencia} dias)."
            )
            alertas.append(
                "Qualquer aumento na anuidade só é legítimo quando acompanhado de variação de "
                "custos de pessoal e custeio demonstrada em planilha (Lei nº 9.870/1999, art. 1º, "
                "§ 3º e § 4º)."
            )
        else:
            pratica_ilegal = False
            enquadramento = (
                f"EXIGE PLANILHA E ANTECEDÊNCIA DE {prazo_dias} DIAS (Lei 9.870/1999, art. 2º)"
            )
            explicacao = (
                f"Além da antecedência mínima de {prazo_dias} dias antes do fim da matrícula, a "
                "escola deve justificar o reajuste em planilha de variação de custos (sem "
                "reajuste extra no mesmo ano antes de 12 meses)."
            )
        direitos.append(
            "Acesso público ao contrato, valor anual/semestral e planilha de custos antes do prazo "
            "final de renovação."
        )

    elif entrada.situacao == "desistencia_antes_aulas":
        pct_req = entrada.percentual_retencao_exigido
        if pct_req is not None and pct_req > teto_ret_pct:
            pratica_ilegal = True
            enquadramento = (
                "CLÁUSULA POTENCIALMENTE ABUSIVA - Retenção acima de 10% antes das aulas "
                "(CDC art. 51)"
            )
            explicacao = (
                f"Retenção informada de {pct_req}% supera a referência usual de {teto_ret_pct}% "
                "admitida pelos Procons para despesas administrativas quando o cancelamento "
                "ocorre antes do início das aulas e sem prejuízo efetivo de vaga."
            )
        else:
            pratica_ilegal = False
            enquadramento = "RESTITUIÇÃO INTEGRAL OU RETENÇÃO ADMINISTRATIVA LIMITADA (CDC art. 51)"
            explicacao = (
                "Antes do início das aulas, não houve prestação do serviço educacional. A "
                "jurisprudência e os Procons consideram nula a perda total do valor pago, "
                f"admitindo no máximo pequena retenção comprovada de despesas administrativas "
                f"(referência de até {teto_ret_pct}%)."
            )
        if pago is not None and max_10 is not None and restituicao_min is not None:
            direitos.append(
                f"Referência para valor pago de {format_brl(pago)}: retenção máxima usual de "
                f"{format_brl(max_10)} (10%) e restituição mínima esperada de "
                f"{format_brl(restituicao_min)}."
            )
            if ret_exigida is not None and ret_exigida > max_10:
                excesso = quantize_brl(ret_exigida - max_10)
                alertas.append(
                    f"A retenção cobrada ({format_brl(ret_exigida)}) excede em "
                    f"{format_brl(excesso)} o teto de referência de 10%."
                )
        alertas.append(
            "Se a inscrição ocorreu fora do estabelecimento (internet/telefone), o CDC art. 49 "
            "assegura arrependimento em 7 dias com devolução de 100% do valor pago."
        )

    else:
        pratica_ilegal = False
        if entrada.inadimplencia_no_ano_anterior:
            enquadramento = "RECUSA DE RENOVAÇÃO PERMITIDA APÓS O PERÍODO (Lei 9.870/1999, art. 5º)"
            explicacao = (
                "Pelo art. 5º da Lei nº 9.870/1999, a escola particular não é obrigada a renovar o "
                "contrato para o novo ano/semestre se houver inadimplência pendente ao fim do "
                "período anterior, mas deve entregar documentos de transferência sem bloqueios."
            )
            alertas.append(
                "Mesmo havendo recusa de renovação para o próximo ano, a escola é proibida de "
                "reter histórico escolar ou desligar o estudante antes do fim do ano em curso."
            )
        else:
            enquadramento = "DIREITO À RENOVAÇÃO NO PRAZO ESCOLAR (Lei 9.870/1999, art. 5º)"
            explicacao = (
                "Alunos já matriculados adimplentes têm direito à renovação da matrícula no prazo "
                "fixado no calendário escolar, salvo desligamento disciplinar regimental."
            )
        direitos.append(
            "Garantia de transferência sem retenção documental mesmo quando não houver renovação "
            "(Lei nº 9.870/1999, art. 6º)."
        )

    return EscolaPrivadaResult(
        competencia=entrada.competencia,
        situacao=entrada.situacao,
        pratica_ilegal_ou_abusiva=pratica_ilegal,
        enquadramento_legal=enquadramento,
        explicacao_detalhada=explicacao,
        valor_pago_antecipado=pago,
        valor_referencia_max_10pct=max_10,
        valor_retencao_exigido=ret_exigida,
        valor_restituicao_minima_referencia=restituicao_min,
        prazo_legal_planilha_dias=prazo_dias,
        direitos_garantidos=direitos,
        alertas=alertas,
        citacoes_legais=[
            LegalCitation(
                norma="Lei nº 9.870/1999 (Mensalidades Escolares)",
                dispositivo="arts. 1º, 2º, 5º e 6º",
                url_oficial="https://www.planalto.gov.br/ccivil_03/leis/l9870.htm",
                resumo=(
                    "Proíbe suspensão de provas, retenção de documentos e penalidades pedagógicas "
                    "por inadimplência, regula planilha de 45 dias e renovação de matrícula."
                ),
            ),
            LegalCitation(
                norma="Código de Defesa do Consumidor (Lei nº 8.078/1990)",
                dispositivo="arts. 39, 42, 49 e 51",
                url_oficial="https://www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm",
                resumo=(
                    "Veda cláusulas abusivas de perda integral de valores pagos e cobrança "
                    "vexatória do consumidor."
                ),
            ),
        ],
        passos=[
            ActionStep(
                ordem=1,
                canal="Secretaria / Tesouraria da Instituição",
                acao=(
                    "Formalizar a solicitação por escrito (e-mail ou protocolo) citando o art. 6º "
                    "da Lei nº 9.870/1999 ou o art. 51 do CDC e guardar comprovante de resposta."
                ),
            ),
            ActionStep(
                ordem=2,
                canal="Procon / Consumidor.gov.br / Secretaria de Educação",
                acao=(
                    "Registrar reclamação com cópia do contrato, boleto/comprovante e negativa "
                    "escrita caso a irregularidade persista."
                ),
                url_oficial="https://www.consumidor.gov.br/",
            ),
        ],
        aviso_legal=AVISO_LEGAL_BASICA,
    )


__all__ = [
    "EscolaPrivadaInput",
    "EscolaPrivadaResult",
    "SituacaoEscolaPrivada",
    "verificar_escola_privada",
]
