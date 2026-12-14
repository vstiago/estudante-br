"""Calculadora Jovem Aprendiz (Lei nº 10.097/2000, CLT arts. 428-433, FGTS 2% e BPC/PBF)."""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import (
    AVISO_LEGAL_TRABALHO,
    ActionStep,
    CrossLink,
    LegalCitation,
)
from estudante_br.core.money import format_brl, quantize_brl
from estudante_br.core.params import load_params
from estudante_br.core.zero_pii import StrictZeroPIIModel


class AprendizInput(StrictZeroPIIModel):
    """Entrada anônima para cálculo de direitos de aprendizagem profissional."""

    idade: int = Field(
        ge=10,
        le=100,
        description="Idade do candidato ou aprendiz.",
    )
    pcd: bool = Field(
        default=False,
        description="Pessoa com deficiência (afasta limite superior de 24 anos e teto de 2 anos).",
    )
    concluiu_ensino_fundamental: bool = Field(
        default=True,
        description="Concluiu Ensino Fundamental (permite jornada até 8h/dia com teoria).",
    )
    horas_dia: Decimal = Field(
        gt=Decimal("0"),
        le=Decimal("24"),
        description="Jornada diária total (prática + aprendizagem teórica).",
    )
    horas_semana: Decimal = Field(
        gt=Decimal("0"),
        le=Decimal("168"),
        description="Jornada semanal total (prática + aprendizagem teórica).",
    )
    salario_hora_informado: Decimal | None = Field(
        default=None,
        gt=Decimal("0"),
        description="Salário-hora pactuado, se informado.",
    )
    salario_mensal_informado: Decimal | None = Field(
        default=None,
        gt=Decimal("0"),
        description="Salário mensal bruto pactuado, se informado.",
    )
    meses_contrato: int = Field(
        default=12,
        ge=1,
        le=120,
        description="Duração total do contrato de aprendizagem (em meses).",
    )
    familia_recebe_bpc: bool = Field(
        default=False,
        description="O jovem ou familiar do domicílio recebe BPC/LOAS.",
    )
    familia_recebe_bolsa_familia: bool = Field(
        default=False,
        description="Família é beneficiária do Programa Bolsa Família.",
    )
    competencia: str = Field(
        default="2026-12",
        description="Competência normativa de referência (YYYY-MM).",
    )


class AprendizResult(BaseModel):
    """Resultado determinístico dos direitos do Jovem Aprendiz."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    parametros_provisorios: bool
    elegivel: bool
    motivos_inelegibilidade: list[str]
    limite_horas_dia: int
    jornada_conforme: bool
    duracao_conforme: bool
    salario_hora_minimo: Decimal
    salario_mensal_piso_estimado: Decimal
    salario_conforme: bool
    fgts_aliquota: Decimal
    fgts_mensal_estimado: Decimal
    fgts_total_contrato_estimado: Decimal
    ferias_coincidentes_escolares_obrigatorio: bool
    impacto_bpc: str
    impacto_bolsa_familia: str
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    cross_links: list[CrossLink]
    aviso_legal: str


def calcular_direitos_aprendiz(entrada: AprendizInput) -> AprendizResult:
    """Calcula jornada, salário-hora mínimo, FGTS 2%, férias e impacto em BPC vs. Bolsa Família."""
    params = load_params(entrada.competencia)
    ap = params.aprendiz

    motivos: list[str] = []
    if entrada.idade < ap.idade_minima:
        motivos.append(
            f"Idade ({entrada.idade} anos) abaixo do mínimo constitucional de "
            f"{ap.idade_minima} anos (CLT art. 428)."
        )
    elif entrada.idade > ap.idade_maxima and not entrada.pcd:
        motivos.append(
            f"Idade ({entrada.idade} anos) excede o teto geral de {ap.idade_maxima} anos "
            "(teto não aplicável a aprendiz com deficiência — CLT art. 428, § 5º)."
        )

    duracao_conforme = entrada.pcd or (entrada.meses_contrato <= ap.duracao_maxima_meses)
    if not duracao_conforme:
        motivos.append(
            f"Contrato de {entrada.meses_contrato} meses ultrapassa o prazo máximo de "
            f"{ap.duracao_maxima_meses} meses (exceção para PcD — CLT art. 428, § 3º)."
        )

    limite_dia = (
        ap.horas_dia_ef_completo if entrada.concluiu_ensino_fundamental else ap.horas_dia_padrao
    )
    jornada_conforme = entrada.horas_dia <= Decimal(limite_dia) and entrada.horas_semana <= Decimal(
        limite_dia * 6
    )

    salario_hora_minimo = params.salario_minimo.horario
    salario_mensal_piso = quantize_brl(
        salario_hora_minimo * entrada.horas_semana * ap.semanas_mes_dsr
    )

    salario_conforme = True
    if (
        entrada.salario_hora_informado is not None
        and entrada.salario_hora_informado < salario_hora_minimo
    ):
        salario_conforme = False
    if (
        entrada.salario_mensal_informado is not None
        and entrada.salario_mensal_informado < salario_mensal_piso
    ):
        salario_conforme = False

    if entrada.salario_mensal_informado is not None:
        base_remuneracao = quantize_brl(entrada.salario_mensal_informado)
    elif entrada.salario_hora_informado is not None:
        base_remuneracao = quantize_brl(
            entrada.salario_hora_informado * entrada.horas_semana * ap.semanas_mes_dsr
        )
    else:
        base_remuneracao = salario_mensal_piso

    fgts_mensal = quantize_brl(base_remuneracao * ap.fgts_aliquota)
    fgts_total = quantize_brl(fgts_mensal * Decimal(entrada.meses_contrato))
    ferias_escolares = entrada.idade < 18

    impacto_bpc = (
        "No BPC/LOAS (Lei nº 8.742/1993, art. 20, § 9º e art. 21-A, § 2º), a remuneração do "
        "contrato de aprendizagem NÃO entra no cálculo da renda familiar per capita de outro "
        "beneficiário da casa, e o próprio jovem PcD titular do BPC pode acumular BPC + salário de "
        "aprendiz por até 2 anos (24 meses)."
    )
    impacto_pbf = (
        "No Programa Bolsa Família (Lei nº 14.601/2023), em dezembro de 2026 a remuneração de "
        "jovem aprendiz AINDA compõe a renda familiar per capita (o PL nº 3.175/2026 para "
        "excluí-la segue em tramitação). Caso a per capita ultrapasse R$ 218,00 (até R$ 706,00), "
        "a família entra na Regra de Proteção (mantém 50% do benefício e tem 36 meses de Retorno "
        "Garantido — Decreto nº 12.064/2024, art. 33)."
    )

    alertas: list[str] = []
    if params.meta.provisional and params.meta.nota_provisoria:
        alertas.append(
            f"Parâmetros provisórios ({entrada.competencia}): {params.meta.nota_provisoria}"
        )
    if not jornada_conforme:
        alertas.append(
            f"Jornada informada ({entrada.horas_dia}h/dia) excede o limite de {limite_dia}h/dia "
            "(CLT art. 432). São proibidas prorrogação (horas extras) e compensação de jornada."
        )
    if not salario_conforme:
        alertas.append(
            "Remuneração informada abaixo do piso mínimo nacional ("
            f"{format_brl(salario_hora_minimo)}/h ou piso mensal estimado de "
            f"{format_brl(salario_mensal_piso)} considerando DSR). Verifique também piso estadual "
            "ou CCT mais favorável."
        )
    if ferias_escolares:
        alertas.append(
            "Para aprendiz menor de 18 anos, as férias devem coincidir obrigatoriamente com as "
            "férias escolares (CLT art. 136, § 2º)."
        )
    if entrada.familia_recebe_bpc:
        alertas.append(impacto_bpc)
    if entrada.familia_recebe_bolsa_familia:
        alertas.append(impacto_pbf)

    alertas.append(
        "O contrato de aprendizagem é vínculo CLT especial com registro em CTPS digital, 13º "
        "salário, férias + 1/3, vale-transporte, INSS e FGTS reduzido para 2%."
    )

    citacoes = [
        LegalCitation(
            norma="CLT (redação Lei nº 10.097/2000)",
            dispositivo="arts. 428 a 433 e art. 136, § 2º",
            url_oficial="https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452compilado.htm",
            resumo=(
                "Define contrato de aprendizagem (14-24 anos ou PcD sem teto), salário mínimo-hora,"
                " jornada máxima de 6h/8h sem horas extras e férias escolares para menores de 18."
            ),
        ),
        LegalCitation(
            norma="Lei nº 8.036/1990 (incluído pela Lei nº 10.097/2000)",
            dispositivo="art. 15, § 7º",
            url_oficial="https://www.planalto.gov.br/ccivil_03/leis/l8036compilada.htm",
            resumo="Fixa em 2% a alíquota de depósito do FGTS para contratos de aprendizagem.",
        ),
        LegalCitation(
            norma="Lei nº 8.742/1993 (LOAS) e Lei nº 14.601/2023 (Bolsa Família)",
            dispositivo="art. 20, § 9º e art. 21-A, § 2º da LOAS; arts. 4º e 6º da Lei nº 14.601",
            url_oficial="https://www.planalto.gov.br/ccivil_03/leis/l8742.htm",
            resumo=(
                "Exclui renda de aprendizagem do BPC e permite acúmulo por 2 anos para PcD; no "
                "Bolsa Família aplica-se a Regra de Proteção caso a per capita suba."
            ),
        ),
        LegalCitation(
            norma=f"Salário Mínimo ({entrada.competencia})",
            dispositivo=params.meta.base_legal_sm,
            resumo=f"Valor mínimo-hora nacional: {format_brl(salario_hora_minimo)}/h.",
        ),
    ]

    passos = [
        ActionStep(
            ordem=1,
            canal="Carteira de Trabalho Digital (CTPS) / Entidade Formadora",
            acao=("Conferir registro do contrato de aprendizagem, carga teórica e FGTS de 2%."),
            url_oficial="https://www.gov.br/pt-br/servicos/obter-a-carteira-de-trabalho",
        ),
        ActionStep(
            ordem=2,
            canal="CRAS / INSS (se beneficiário de Bolsa Família ou BPC)",
            acao=(
                "Manter o CadÚnico atualizado no CRAS e, no BPC, assegurar que o rendimento de "
                "aprendizagem seja tratado sob a exceção legal da LOAS."
            ),
        ),
    ]

    cross_links = [
        CrossLink(
            projeto="direitos-br",
            ferramenta="evaluate_bolsa_familia_and_bpc",
            descricao="Simulação completa do impacto da renda na Regra de Proteção e BPC.",
            url="https://vstiago.github.io/direitos-br/",
        )
    ]

    return AprendizResult(
        competencia=entrada.competencia,
        parametros_provisorios=params.meta.provisional,
        elegivel=len(motivos) == 0,
        motivos_inelegibilidade=motivos,
        limite_horas_dia=limite_dia,
        jornada_conforme=jornada_conforme,
        duracao_conforme=duracao_conforme,
        salario_hora_minimo=salario_hora_minimo,
        salario_mensal_piso_estimado=salario_mensal_piso,
        salario_conforme=salario_conforme,
        fgts_aliquota=ap.fgts_aliquota,
        fgts_mensal_estimado=fgts_mensal,
        fgts_total_contrato_estimado=fgts_total,
        ferias_coincidentes_escolares_obrigatorio=ferias_escolares,
        impacto_bpc=impacto_bpc,
        impacto_bolsa_familia=impacto_pbf,
        alertas=alertas,
        citacoes_legais=citacoes,
        passos=passos,
        cross_links=cross_links,
        aviso_legal=AVISO_LEGAL_TRABALHO,
    )


__all__ = [
    "AprendizInput",
    "AprendizResult",
    "calcular_direitos_aprendiz",
]
