"""Simulador Financeiro FIES / FIES Social (Res. CG-Fies 58/2024 e 63/2025) e ProUni+FIES."""

from __future__ import annotations

from decimal import ROUND_CEILING, Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import (
    AVISO_LEGAL_ACESSO,
    ActionStep,
    CrossLink,
    LegalCitation,
)
from estudante_br.core.money import format_brl, quantize_brl
from estudante_br.core.params import load_params, teto_em_sm
from estudante_br.core.zero_pii import StrictZeroPIIModel


class FiesSimulacaoInput(StrictZeroPIIModel):
    """Entrada anônima para simulação financeira de FIES, FIES Social e combo ProUni+FIES."""

    mensalidade_integral: Decimal = Field(
        gt=Decimal("0"),
        description="Valor mensal integral do curso (sem descontos do FIES ou ProUni).",
    )
    semestres: int = Field(
        default=8,
        ge=2,
        le=16,
        description="Quantidade total de semestres financiados (ex.: 8 graduação, 12 Medicina).",
    )
    medicina: bool = Field(
        default=False,
        description="Indica se o curso é Medicina (teto Compromisso FIES de R$ 78.000,00).",
    )
    renda_familiar_bruta_mensal: Decimal = Field(
        ge=Decimal("0"),
        description="Renda familiar bruta mensal total declarada.",
    )
    pessoas_familia: int = Field(
        ge=1,
        le=50,
        description="Total de pessoas no grupo familiar.",
    )
    cadunico_ativo: bool = Field(
        default=False,
        description="Inscrição ativa e atualizada no Cadastro Único (requisito do FIES Social).",
    )
    prouni_parcial_50: bool = Field(
        default=False,
        description="Combinação com bolsa parcial (50%) do ProUni no mesmo curso/IES.",
    )
    percentual_financiamento_desejado: Decimal | None = Field(
        default=None,
        ge=Decimal("0.50"),
        le=Decimal("1.00"),
        description="Percentual de financiamento sobre a mensalidade-base (0.50 a 1.00).",
    )
    nota_media_enem: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        le=Decimal("1000"),
        description="Média aritmética das 5 provas do ENEM utilizado (mínimo 450).",
    )
    nota_redacao_enem: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        le=Decimal("1000"),
        description="Nota da redação no ENEM utilizado (deve ser > 0).",
    )
    ano_enem: int | None = Field(
        default=None,
        ge=2009,
        le=2026,
        description="Ano da edição do ENEM utilizada (aceitas edições >= 2010).",
    )
    renda_esperada_pos_formatura: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        description="Renda mensal bruta estimada após a formatura para calcular parcela de 13%.",
    )
    competencia: str = Field(
        default="2026-12",
        description="Competência normativa de referência (YYYY-MM).",
    )


class FiesSimulacaoResult(BaseModel):
    """Resultado determinístico da simulação financeira do FIES / FIES Social."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    parametros_provisorios: bool
    elegivel: bool
    modalidade: Literal["fies_social", "fies_regular", "inelegivel"]
    motivos_inelegibilidade: list[str]
    renda_per_capita: Decimal
    dispensa_comprovacao_renda_cpsa: bool
    dispensa_fiador_fg_fies: bool
    teto_semestral_compromisso_fies: Decimal
    mensalidade_base_apos_prouni: Decimal
    valor_semestral_curso: Decimal
    excedente_semestral_acima_teto: Decimal
    alerta_excedente_proibido_res_63: bool
    percentual_financiado: Decimal
    valor_financiado_semestral: Decimal
    coparticipacao_mensal_estimada: Decimal
    saldo_devedor_total_real: Decimal
    parcela_pos_formatura_teto_13pct: Decimal | None
    meses_estimados_quitacao_sem_ipca: int | None
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    cross_links: list[CrossLink]
    aviso_legal: str


def simular_fies_financeiro(entrada: FiesSimulacaoInput) -> FiesSimulacaoResult:
    """Simula enquadramento (FIES Social vs Regular), teto 78k/42,98k, coparticipação e 13%."""
    params = load_params(entrada.competencia)
    renda_per_capita = quantize_brl(
        entrada.renda_familiar_bruta_mensal / Decimal(entrada.pessoas_familia)
    )

    teto_social = teto_em_sm(params, params.fies.teto_renda_social_sm)
    teto_regular = teto_em_sm(params, params.fies.teto_renda_regular_sm)
    piso_fam_total = teto_em_sm(params, params.fies.piso_renda_familiar_total_sm)
    teto_fg_fies = teto_em_sm(params, params.fies.teto_fg_fies_sm)

    teto_semestral = (
        params.fies.teto_semestral_medicina
        if entrada.medicina
        else params.fies.teto_semestral_demais
    )

    mensalidade_base = (
        quantize_brl(entrada.mensalidade_integral * Decimal("0.50"))
        if entrada.prouni_parcial_50
        else quantize_brl(entrada.mensalidade_integral)
    )
    valor_semestral_curso = quantize_brl(mensalidade_base * Decimal("6"))
    excedente_semestral = max(Decimal("0.00"), quantize_brl(valor_semestral_curso - teto_semestral))
    alerta_excedente = excedente_semestral > Decimal("0.00")

    motivos_inelegibilidade: list[str] = []
    alertas: list[str] = []

    if params.meta.provisional and params.meta.nota_provisoria:
        alertas.append(
            f"Parâmetros provisórios ({entrada.competencia}): {params.meta.nota_provisoria}"
        )
    if entrada.competencia.startswith("2027"):
        alertas.append(
            "FIES 2027/1: o edital de seleção de candidatos ainda não foi publicado "
            "(publicado apenas o Edital MEC/SESu nº 92/2026 de adesão das IES). "
            "Acompanhe o Portal Acesso Único."
        )

    if entrada.nota_media_enem is not None and entrada.nota_media_enem < Decimal(
        params.fies.nota_minima_enem_media
    ):
        motivos_inelegibilidade.append(
            f"Média simples no ENEM ({entrada.nota_media_enem}) inferior ao mínimo de "
            f"{params.fies.nota_minima_enem_media} pontos."
        )
    if entrada.nota_redacao_enem is not None and entrada.nota_redacao_enem <= Decimal("0"):
        motivos_inelegibilidade.append("Nota da redação no ENEM precisa ser superior a zero.")
    if entrada.ano_enem is not None and entrada.ano_enem < params.fies.ano_minimo_enem:
        motivos_inelegibilidade.append(
            f"Edição do ENEM ({entrada.ano_enem}) anterior ao mínimo aceito "
            f"({params.fies.ano_minimo_enem})."
        )
    if valor_semestral_curso < params.fies.piso_semestral:
        motivos_inelegibilidade.append(
            f"Valor semestral ({format_brl(valor_semestral_curso)}) abaixo do piso financiável "
            f"do FIES ({format_brl(params.fies.piso_semestral)})."
        )

    atende_fies_social = renda_per_capita <= teto_social and entrada.cadunico_ativo

    if renda_per_capita > teto_regular:
        motivos_inelegibilidade.append(
            f"Renda familiar per capita ({format_brl(renda_per_capita)}) excede o teto de 3 "
            f"salários mínimos do FIES ({format_brl(teto_regular)})."
        )
    elif not atende_fies_social and entrada.renda_familiar_bruta_mensal < piso_fam_total:
        motivos_inelegibilidade.append(
            f"Sem enquadramento no FIES Social (CadÚnico ativo), a regra financeira regular "
            f"exige renda familiar bruta total >= 1 salário mínimo ({format_brl(piso_fam_total)})."
        )

    if renda_per_capita <= teto_social and not entrada.cadunico_ativo:
        alertas.append(
            "Sua renda per capita é <= 0,5 SM ("
            f"{format_brl(teto_social)}). Com inscrição ativa no CadÚnico, você se enquadra no "
            "FIES Social (até 100% de financiamento, dispensa de comprovação de renda na CPSA e "
            "sem necessidade de fiador)."
        )

    elegivel = len(motivos_inelegibilidade) == 0
    modalidade: Literal["fies_social", "fies_regular", "inelegivel"]
    if not elegivel:
        modalidade = "inelegivel"
    elif atende_fies_social:
        modalidade = "fies_social"
    else:
        modalidade = "fies_regular"

    dispensa_cpsa = elegivel and modalidade == "fies_social"
    dispensa_fiador = elegivel and (
        modalidade == "fies_social" or entrada.cadunico_ativo or renda_per_capita <= teto_fg_fies
    )

    if alerta_excedente:
        alertas.append(
            f"ATENÇÃO (Compromisso FIES — Res. MEC/CG-Fies nº 63/2025): o valor semestral "
            f"informado ({format_brl(valor_semestral_curso)}) ultrapassa o teto de "
            f"{format_brl(teto_semestral)} em {format_brl(excedente_semestral)}. Para contratos "
            "novos firmados a partir de 2026/1, a IES é PROIBIDA de cobrar essa diferença do "
            "estudante e fica limitada a reajuste de até 100% do IPCA."
        )

    if entrada.prouni_parcial_50:
        alertas.append(
            "Combo ProUni 50% + FIES 50%: o financiamento incide sobre a metade restante da "
            "mensalidade (base simulada: "
            f"{format_brl(mensalidade_base)}/mês). É exigido vínculo no mesmo curso e IES."
        )

    if modalidade == "inelegivel":
        percentual_financiado = Decimal("0.00")
    elif entrada.percentual_financiamento_desejado is not None:
        percentual_financiado = entrada.percentual_financiamento_desejado
    elif modalidade == "fies_social" or entrada.prouni_parcial_50:
        percentual_financiado = params.fies.percentual_maximo_social
    else:
        percentual_financiado = params.fies.percentual_minimo_regular
        alertas.append(
            "Percentual simulado pelo piso mínimo garantido de 50% do FIES Regular; o "
            "percentual final (50% a 100%) depende do comprometimento da renda familiar calculado "
            "no FiesSeleção."
        )

    base_financiavel_semestral = min(valor_semestral_curso, teto_semestral)
    if elegivel:
        valor_financiado_semestral = quantize_brl(
            base_financiavel_semestral * percentual_financiado
        )
        coparticipacao_mensal = quantize_brl(
            (base_financiavel_semestral - valor_financiado_semestral) / Decimal("6")
        )
        saldo_devedor_total = quantize_brl(valor_financiado_semestral * Decimal(entrada.semestres))
    else:
        valor_financiado_semestral = Decimal("0.00")
        coparticipacao_mensal = Decimal("0.00")
        saldo_devedor_total = Decimal("0.00")

    if elegivel:
        alertas.append(
            "Além da eventual coparticipação mensal, incidem durante o curso despesas operacionais "
            "bancárias e seguro prestamista (Portaria MEC nº 209/2018, art. 105). O financiamento "
            "tem juro real zero (correção monetária vinculada ao IPCA, conforme contrato)."
        )

    parcela_teto_13: Decimal | None = None
    meses_quitacao: int | None = None
    if elegivel and entrada.renda_esperada_pos_formatura is not None:
        parcela_teto_13 = quantize_brl(
            entrada.renda_esperada_pos_formatura * params.fies.teto_amortizacao_renda
        )
        if parcela_teto_13 > Decimal("0") and saldo_devedor_total > Decimal("0"):
            meses_quitacao = int(
                (saldo_devedor_total / parcela_teto_13).to_integral_value(rounding=ROUND_CEILING)
            )
        elif entrada.renda_esperada_pos_formatura == Decimal("0"):
            alertas.append(
                "Sem renda formal apurada após a formatura, aplica-se a parcela mínima prevista em "
                "contrato até nova vinculação remunerada."
            )

    citacoes = [
        LegalCitation(
            norma="Lei nº 10.260/2001",
            dispositivo="arts. 1º, 4º e 5º-C",
            url_oficial="https://www.planalto.gov.br/ccivil_03/leis/leis_2001/l10260.htm",
            resumo=(
                "Institui o FIES, o teto de renda familiar per capita de 3 salários mínimos e a "
                "amortização vinculada à renda após a conclusão do curso."
            ),
        ),
        LegalCitation(
            norma="Resolução MEC/CG-Fies nº 63/2025 (Compromisso FIES)",
            dispositivo="vigência 2026/1+",
            resumo=(
                "Eleva teto semestral de Medicina para R$ 78.000,00 (demais cursos R$ 42.983,70), "
                "proíbe cobrança de excedente acima do teto em contratos novos e limita reajustes "
                "a 100% do IPCA."
            ),
        ),
        LegalCitation(
            norma="Resolução CG-Fies nº 58/2024 (FIES Social) e Res. nº 8/2017 (FG-Fies)",
            dispositivo="critérios de renda e garantia",
            resumo=(
                "Assegura até 100% de financiamento para renda <= 0,5 SM com CadÚnico ativo, "
                "reserva >= 50% das vagas, dispensa renda na CPSA e garante cobertura pelo FG-Fies "
                "(sem fiador) até 1,5 SM ou CadÚnico."
            ),
        ),
        LegalCitation(
            norma="Resolução CG-Fies nº 5/2017 e Portaria MEC nº 209/2018",
            dispositivo="amortização em 13% da renda e art. 105",
            resumo=(
                "Limita a parcela pós-formatura a 13% da renda bruta auferida e disciplina "
                "encargos operacionais e seguro prestamista durante o curso."
            ),
        ),
    ]

    passos = [
        ActionStep(
            ordem=1,
            canal="Portal Acesso Único / FiesSeleção",
            acao="Conferir o Grupo de Preferência e os parâmetros de teto do curso na inscrição.",
            url_oficial="https://acessounico.mec.gov.br/fies",
        ),
        ActionStep(
            ordem=2,
            canal="CPSA da IES e Agente Financeiro (Caixa/BB)",
            acao=(
                "Validar a inscrição na CPSA dentro do prazo do edital e formalizar o contrato no "
                "banco."
            ),
            documentos_sugeridos=[
                "Documento de identificação e CPF",
                "Comprovante de residência e notas do ENEM",
                "Comprovante do CadÚnico (FIES Social) ou comprovação de renda familiar",
            ],
        ),
        ActionStep(
            ordem=3,
            canal="Agente Financeiro Caixa Econômica Federal (SIFESWeb)",
            acao=(
                "Para 2ª via de boleto FIES (contratos Caixa), extrato ou renegociação "
                "(Desenrola FIES), acesse o Portal SIFESWeb, o App FIES Caixa ou ligue "
                "Alô Caixa (4004-0104 capitais / 0800-104-0104 demais localidades)."
            ),
            url_oficial="https://sifesweb.caixa.gov.br/",
        ),
    ]

    cross_links = [
        CrossLink(
            projeto="direitos-br",
            ferramenta="evaluate_prouni_fies",
            descricao="Triagem rápida combinada de elegibilidade básica para ProUni e FIES.",
            url="https://vstiago.github.io/direitos-br/",
        )
    ]

    return FiesSimulacaoResult(
        competencia=entrada.competencia,
        parametros_provisorios=params.meta.provisional,
        elegivel=elegivel,
        modalidade=modalidade,
        motivos_inelegibilidade=motivos_inelegibilidade,
        renda_per_capita=renda_per_capita,
        dispensa_comprovacao_renda_cpsa=dispensa_cpsa,
        dispensa_fiador_fg_fies=dispensa_fiador,
        teto_semestral_compromisso_fies=teto_semestral,
        mensalidade_base_apos_prouni=mensalidade_base,
        valor_semestral_curso=valor_semestral_curso,
        excedente_semestral_acima_teto=excedente_semestral,
        alerta_excedente_proibido_res_63=alerta_excedente,
        percentual_financiado=percentual_financiado,
        valor_financiado_semestral=valor_financiado_semestral,
        coparticipacao_mensal_estimada=coparticipacao_mensal,
        saldo_devedor_total_real=saldo_devedor_total,
        parcela_pos_formatura_teto_13pct=parcela_teto_13,
        meses_estimados_quitacao_sem_ipca=meses_quitacao,
        alertas=alertas,
        citacoes_legais=citacoes,
        passos=passos,
        cross_links=cross_links,
        aviso_legal=AVISO_LEGAL_ACESSO,
    )


__all__ = [
    "FiesSimulacaoInput",
    "FiesSimulacaoResult",
    "simular_fies_financeiro",
]
