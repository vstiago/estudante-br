"""Calculadora da Lei do Estágio (Lei nº 11.788/2008 + 14.913/2024) e sinais de fraude CLT."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import (
    AVISO_LEGAL_TRABALHO,
    ActionStep,
    LegalCitation,
    StatutoryDeadline,
)
from estudante_br.core.money import format_brl, quantize_brl
from estudante_br.core.params import load_params
from estudante_br.core.zero_pii import StrictZeroPIIModel


class EstagioInput(StrictZeroPIIModel):
    """Entrada anônima para análise de jornada, recesso e regularidade do estágio."""

    modalidade: Literal["obrigatorio", "nao_obrigatorio"] = Field(
        description="Modalidade prevista no Projeto Pedagógico do Curso (PPC)."
    )
    nivel_ensino: Literal[
        "especial_ou_eja_ef",
        "medio_tecnico_superior",
        "alternancia_ppc_sem_aulas",
    ] = Field(
        default="medio_tecnico_superior",
        description="Nível/regime de ensino para definição do teto legal de jornada.",
    )
    horas_dia: Decimal = Field(
        gt=Decimal("0"),
        le=Decimal("24"),
        description="Carga horária diária efetiva cumprida no estágio.",
    )
    horas_semana: Decimal = Field(
        gt=Decimal("0"),
        le=Decimal("168"),
        description="Carga horária semanal efetiva cumprida no estágio.",
    )
    meses_contrato: int = Field(
        ge=1,
        le=120,
        description="Duração total ou cumprida do estágio na mesma concedente (em meses).",
    )
    bolsa_mensal: Decimal = Field(
        default=Decimal("0.00"),
        ge=Decimal("0"),
        description="Valor mensal da bolsa-auxílio ou contraprestação acordada.",
    )
    auxilio_transporte_mensal: Decimal = Field(
        default=Decimal("0.00"),
        ge=Decimal("0"),
        description="Valor mensal concedido a título de auxílio-transporte.",
    )
    pcd: bool = Field(
        default=False,
        description="Estudante com deficiência (afasta o teto máximo de 2 anos na concedente).",
    )
    possui_matricula_ativa: bool = Field(
        default=True,
        description="Estudante mantém matrícula e frequência regular na instituição de ensino.",
    )
    possui_tce_assinado_3_partes: bool = Field(
        default=True,
        description="Existe TCE assinado por estudante, IES e concedente.",
    )
    atividades_compativeis_com_curso: bool = Field(
        default=True,
        description="As tarefas reais correspondem ao plano de atividades previsto no TCE/PPC.",
    )
    possui_supervisor_na_area: bool = Field(
        default=True,
        description="Há supervisor funcionário da concedente com formação ou experiência na área.",
    )
    estagiarios_por_supervisor: int = Field(
        default=1,
        ge=1,
        le=1000,
        description="Quantidade simultânea de estagiários orientados pelo mesmo supervisor.",
    )
    relatorio_semestral_enviado: bool = Field(
        default=True,
        description="Relatório de atividades é enviado à IES com periodicidade <= 6 meses.",
    )
    possui_seguro_acidentes: bool = Field(
        default=True,
        description="Há apólice vigente de seguro contra acidentes pessoais para o estagiário.",
    )
    agente_cobrou_taxa_estudante: bool = Field(
        default=False,
        description="Agente de integração cobrou qualquer valor do estudante pelos serviços.",
    )
    ies_adota_verificacao_periodica: bool = Field(
        default=True,
        description="IES adota avaliações periódicas ou finais com direito à redução de jornada.",
    )
    competencia: str = Field(
        default="2026-12",
        description="Competência normativa de referência (YYYY-MM).",
    )


class SinalFraudeEstagio(BaseModel):
    """Indício objetivo de descumprimento da Lei nº 11.788/2008 e risco de vínculo CLT."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    codigo: str
    descricao: str
    gravidade: Literal["critica", "alta"]
    base_legal: str


class EstagioResult(BaseModel):
    """Resultado determinístico da Lei do Estágio (jornada, recesso e auditoria CLT)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    jornada_conforme: bool
    limite_horas_dia: int
    limite_horas_semana: int
    horas_dia_periodo_provas: Decimal
    duracao_conforme: bool
    bolsa_e_transporte_obrigatorios: bool
    bolsa_e_transporte_conformes: bool
    dias_recesso_total_acumulado: int
    dias_recesso_ciclo_atual: int
    valor_recesso_estimado: Decimal
    possui_adicional_um_terco: Literal[False]
    sinais_fraude_clt: list[SinalFraudeEstagio]
    risco_vinculo_clt: Literal["baixo", "moderado", "alto"]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    prazos: list[StatutoryDeadline]
    passos: list[ActionStep]
    aviso_legal: str


def calcular_direitos_estagio(entrada: EstagioInput) -> EstagioResult:
    """Calcula jornada, redução em provas, recesso proporcional e sinais de vínculo CLT."""
    params = load_params(entrada.competencia)
    ep = params.estagio

    if entrada.nivel_ensino == "especial_ou_eja_ef":
        limite_dia = ep.horas_dia_especial_eja
        limite_sem = ep.horas_semana_especial_eja
    elif entrada.nivel_ensino == "alternancia_ppc_sem_aulas":
        limite_sem = ep.horas_semana_alternancia_ppc
        limite_dia = 8
    else:
        limite_dia = ep.horas_dia_regular
        limite_sem = ep.horas_semana_regular

    jornada_conforme = entrada.horas_dia <= Decimal(limite_dia) and entrada.horas_semana <= Decimal(
        limite_sem
    )
    base_dia_provas = min(entrada.horas_dia, Decimal(limite_dia))
    horas_dia_provas = quantize_brl(base_dia_provas * ep.reducao_provas_minima)

    duracao_conforme = entrada.pcd or (entrada.meses_contrato <= ep.duracao_maxima_meses)

    bolsa_transporte_obrigatorios = entrada.modalidade == "nao_obrigatorio"
    bolsa_transporte_conformes = (not bolsa_transporte_obrigatorios) or (
        entrada.bolsa_mensal > Decimal("0") and entrada.auxilio_transporte_mensal > Decimal("0")
    )

    dias_recesso_total = int(
        (
            (Decimal(ep.recesso_anual_dias) * Decimal(entrada.meses_contrato)) / Decimal("12")
        ).to_integral_value(rounding=ROUND_HALF_UP)
    )
    meses_ciclo = entrada.meses_contrato % 12 or 12
    dias_recesso_ciclo = int(
        ((Decimal(ep.recesso_anual_dias) * Decimal(meses_ciclo)) / Decimal("12")).to_integral_value(
            rounding=ROUND_HALF_UP
        )
    )
    valor_recesso = quantize_brl(
        (entrada.bolsa_mensal / Decimal("30")) * Decimal(dias_recesso_total)
    )

    sinais: list[SinalFraudeEstagio] = []
    if not entrada.possui_matricula_ativa:
        sinais.append(
            SinalFraudeEstagio(
                codigo="SEM_MATRICULA_ATIVA",
                descricao="Ausência de matrícula ou frequência regular na instituição de ensino.",
                gravidade="critica",
                base_legal="Lei nº 11.788/2008, art. 3º, I e § 2º",
            )
        )
    if not entrada.possui_tce_assinado_3_partes:
        sinais.append(
            SinalFraudeEstagio(
                codigo="AUSENCIA_TCE_3_PARTES",
                descricao=(
                    "Inexistência de Termo de Compromisso de Estágio (TCE) assinado pelas 3 partes "
                    "(estudante, concedente e IES)."
                ),
                gravidade="critica",
                base_legal="Lei nº 11.788/2008, art. 3º, II e § 2º",
            )
        )
    if not entrada.atividades_compativeis_com_curso:
        sinais.append(
            SinalFraudeEstagio(
                codigo="DESVIO_ATIVIDADES_PPC",
                descricao="Atividades desempenhadas incompatíveis com o plano previsto no TCE/PPC.",
                gravidade="critica",
                base_legal="Lei nº 11.788/2008, art. 3º, III e § 2º",
            )
        )
    if (
        not entrada.possui_supervisor_na_area
        or entrada.estagiarios_por_supervisor > ep.max_estagiarios_por_supervisor
    ):
        sinais.append(
            SinalFraudeEstagio(
                codigo="FALHA_SUPERVISAO_OU_EXCESSO_10",
                descricao=(
                    "Ausência de supervisor com formação/experiência na área ou limite excedido de "
                    f"{ep.max_estagiarios_por_supervisor} estagiários por supervisor."
                ),
                gravidade="critica",
                base_legal="Lei nº 11.788/2008, art. 9º, III e art. 15",
            )
        )
    if not entrada.relatorio_semestral_enviado:
        sinais.append(
            SinalFraudeEstagio(
                codigo="AUSENCIA_RELATORIO_SEMESTRAL",
                descricao="Falta de envio semestral (<= 6 meses) do relatório de atividades à IES.",
                gravidade="alta",
                base_legal="Lei nº 11.788/2008, art. 9º, VII e art. 15",
            )
        )
    if not jornada_conforme or not duracao_conforme:
        sinais.append(
            SinalFraudeEstagio(
                codigo="EXCESSO_JORNADA_OU_PRAZO",
                descricao=(
                    "Desrespeito ao limite legal de jornada ou permanência > 2 anos na mesma "
                    "concedente (sem enquadramento PcD)."
                ),
                gravidade="critica",
                base_legal="Lei nº 11.788/2008, arts. 10, 11 e 15",
            )
        )
    if not entrada.possui_seguro_acidentes:
        sinais.append(
            SinalFraudeEstagio(
                codigo="SEM_SEGURO_ACIDENTES",
                descricao="Falta de contratação de seguro obrigatório contra acidentes pessoais.",
                gravidade="critica",
                base_legal="Lei nº 11.788/2008, art. 9º, IV e art. 15",
            )
        )
    if entrada.agente_cobrou_taxa_estudante:
        sinais.append(
            SinalFraudeEstagio(
                codigo="COBRANCA_TAXA_AGENTE_INTEGRACAO",
                descricao="Cobrança ilícita de taxa do estudante por agente de integração.",
                gravidade="alta",
                base_legal="Lei nº 11.788/2008, art. 5º, § 2º",
            )
        )

    risco_clt: Literal["baixo", "moderado", "alto"]
    if any(s.gravidade == "critica" for s in sinais) or len(sinais) >= 2:
        risco_clt = "alto"
    elif len(sinais) == 1:
        risco_clt = "moderado"
    else:
        risco_clt = "baixo"

    alertas: list[str] = []
    if not bolsa_transporte_conformes:
        alertas.append(
            "No estágio NÃO OBRIGATÓRIO, tanto a bolsa/contraprestação quanto o auxílio-transporte "
            "são compulsórios (Lei nº 11.788/2008, art. 12)."
        )
    if entrada.ies_adota_verificacao_periodica:
        alertas.append(
            f"Nos dias de avaliações periódicas ou finais, a jornada deve ser reduzida em pelo "
            f"menos 50% (até {horas_dia_provas}h/dia neste contrato — art. 10, § 2º)."
        )
    if entrada.pcd and entrada.meses_contrato > ep.duracao_maxima_meses:
        alertas.append(
            "Para estudante com deficiência (PcD), o limite máximo de 2 anos na mesma concedente "
            "não se aplica (Lei nº 11.788/2008, art. 11)."
        )
    if entrada.bolsa_mensal > Decimal("0"):
        alertas.append(
            f"Recesso remunerado proporcional estimado: {dias_recesso_total} dias acumulados "
            f"({format_brl(valor_recesso)}), sem adicional de 1/3 e sem desconto de INSS/FGTS "
            "(indenizável na rescisão antecipada)."
        )
    if sinais:
        alertas.append(
            "A manutenção de estagiário em desacordo com a Lei nº 11.788/2008 caracteriza vínculo "
            "de emprego CLT para todos os fins (art. 3º, § 2º e art. 15); em caso de reincidência, "
            "a concedente fica impedida de receber estagiários por 2 anos (art. 15, § 1º)."
        )

    citacoes = [
        LegalCitation(
            norma="Lei nº 11.788/2008 (alt. Lei nº 14.913/2024)",
            dispositivo="arts. 3º, 5º § 2º, 9º, 10, 11, 12, 13, 15 e 17 § 5º",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2007-2010/2008/lei/l11788.htm",
            resumo=(
                "Define limites de jornada (4h/6h/40h), redução em provas, teto de 2 anos (exceto "
                "PcD), bolsa e transporte no não-obrigatório, recesso de 30 dias/ano, cotas PcD "
                "(10%) e caracterização de vínculo CLT por descumprimento."
            ),
        ),
        LegalCitation(
            norma="Decreto nº 9.427/2018",
            dispositivo="art. 1º",
            resumo=("Reserva 30% das vagas de estágio na Administração Pública Federal a negros."),
        ),
    ]

    prazos = [
        StatutoryDeadline(
            descricao="Periodicidade máxima para envio do relatório de atividades à IES",
            prazo_quantidade=6,
            unidade="meses",
            base_legal="Lei nº 11.788/2008, art. 9º, VII",
        ),
        StatutoryDeadline(
            descricao="Impedimento de contratar estagiários para concedente reincidente em fraude",
            prazo_quantidade=ep.penalidade_reincidencia_anos,
            unidade="anos",
            base_legal="Lei nº 11.788/2008, art. 15, § 1º",
        ),
    ]

    passos = [
        ActionStep(
            ordem=1,
            canal="Coordenação de Estágios da IES e Termo de Compromisso (TCE)",
            acao=("Conferir cláusulas de bolsa, transporte, seguro e redução em provas no TCE."),
        ),
        ActionStep(
            ordem=2,
            canal="Ministério do Trabalho e Emprego (MTE) / MPT / Defensoria",
            acao=(
                "Em caso de irregularidades graves ou fraude (horas extras, falta de TCE ou "
                "supervisor), registrar denúncia anônima no canal trabalhista do MTE."
            ),
            url_oficial="https://www.gov.br/trabalho-e-emprego/pt-br/servicos/denuncia-trabalhista",
        ),
    ]

    return EstagioResult(
        competencia=entrada.competencia,
        jornada_conforme=jornada_conforme,
        limite_horas_dia=limite_dia,
        limite_horas_semana=limite_sem,
        horas_dia_periodo_provas=horas_dia_provas,
        duracao_conforme=duracao_conforme,
        bolsa_e_transporte_obrigatorios=bolsa_transporte_obrigatorios,
        bolsa_e_transporte_conformes=bolsa_transporte_conformes,
        dias_recesso_total_acumulado=dias_recesso_total,
        dias_recesso_ciclo_atual=dias_recesso_ciclo,
        valor_recesso_estimado=valor_recesso,
        possui_adicional_um_terco=False,
        sinais_fraude_clt=sinais,
        risco_vinculo_clt=risco_clt,
        alertas=alertas,
        citacoes_legais=citacoes,
        prazos=prazos,
        passos=passos,
        aviso_legal=AVISO_LEGAL_TRABALHO,
    )


__all__ = [
    "EstagioInput",
    "EstagioResult",
    "SinalFraudeEstagio",
    "calcular_direitos_estagio",
]
