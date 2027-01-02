"""Simulador de elegibilidade do ProUni (Leis 11.096/05 e 14.350/22; Dec. 12.917/26)."""

from __future__ import annotations

from decimal import Decimal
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

PerfilEscolarProuni = Literal[
    "escola_publica_integral",
    "publica_e_privada_integral",
    "publica_e_privada_parcial_ou_sem_bolsa",
    "bolsista_integral_privada",
    "bolsista_parcial_privada",
    "privada_sem_bolsa",
    "pcd",
    "professor_rede_publica",
]

ModalidadeBolsaProuni = Literal["integral_100", "parcial_50", "inelegivel"]


class ProuniInput(StrictZeroPIIModel):
    """Entrada anônima para verificação determinística de elegibilidade ao ProUni."""

    renda_familiar_bruta_mensal: Decimal = Field(
        ge=Decimal("0"),
        description="Renda familiar bruta mensal total declarada.",
    )
    pessoas_familia: int = Field(
        ge=1,
        le=50,
        description="Total de pessoas no grupo familiar.",
    )
    nota_media_enem: Decimal = Field(
        ge=Decimal("0"),
        le=Decimal("1000"),
        description="Média aritmética simples das 5 provas do ENEM (mínimo 450).",
    )
    nota_redacao_enem: Decimal = Field(
        ge=Decimal("0"),
        le=Decimal("1000"),
        description="Nota da redação do ENEM (deve ser maior que zero).",
    )
    perfil_escolar: PerfilEscolarProuni = Field(
        default="escola_publica_integral",
        description="Perfil de ensino médio ou condição especial (Lei 14.350/2022).",
    )
    possui_diploma_superior: bool = Field(
        default=False,
        description="Indica se já possui diploma de ensino superior.",
    )
    curso_licenciatura_ou_pedagogia: bool = Field(
        default=False,
        description="Indica se o curso pretendido é licenciatura, normal superior ou pedagogia.",
    )
    ppi: bool = Field(
        default=False,
        description="Autodeclaração preto, pardo ou indígena (cotas ProUni).",
    )
    pcd: bool = Field(
        default=False,
        description="Pessoa com deficiência (cotas e dispensa de requisito de escola pública).",
    )
    uf: str = Field(
        default="SP",
        min_length=2,
        max_length=2,
        description="UF da instituição pretendida (referência para cotas proporcionais ao IBGE).",
    )
    competencia: str = Field(
        default="2026-12",
        description="Competência normativa de referência (YYYY-MM).",
    )


class ProuniResult(BaseModel):
    """Resultado determinístico da elegibilidade ao ProUni."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    parametros_provisorios: bool
    elegivel: bool
    modalidade_bolsa: ModalidadeBolsaProuni
    prioridade_legal: int | None
    descricao_prioridade: str
    dispensa_renda_professor: bool
    elegivel_cota_ppi: bool
    elegivel_cota_pcd: bool
    renda_per_capita: Decimal
    teto_integral_valor: Decimal
    teto_parcial_valor: Decimal
    pode_combinar_fies_50: bool
    motivos_inelegibilidade: list[str]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    cross_links: list[CrossLink]
    aviso_legal: str


# Ordem legal das 6 faixas de prioridade (Lei nº 14.350/2022 / Edital MEC/SESu nº 2/2026,
# item 3.3.1), preservando compatibilidade retroativa com os valores legados.
_PRIORIDADE_MAP: dict[PerfilEscolarProuni, tuple[int, str]] = {
    "professor_rede_publica": (
        1,
        "Professor da rede pública em exercício (licenciatura/pedagogia — "
        "dispensa renda e diploma)",
    ),
    "escola_publica_integral": (
        2,
        "Ensino médio completo em escola pública (2ª faixa — 1ª prioridade entre estudantes)",
    ),
    "publica_e_privada_integral": (
        3,
        "Ensino médio em escola pública e privada como bolsista integral "
        "(3ª faixa — Lei nº 14.350/2022)",
    ),
    "publica_e_privada_parcial_ou_sem_bolsa": (
        4,
        "Ensino médio em escola pública e privada como bolsista parcial ou sem bolsa "
        "(4ª faixa — Lei nº 14.350/2022)",
    ),
    "bolsista_integral_privada": (
        5,
        "Ensino médio completo em escola privada com bolsa integral "
        "(5ª faixa — Lei nº 14.350/2022)",
    ),
    "bolsista_parcial_privada": (
        6,
        "Ensino médio completo em escola privada com bolsa parcial "
        "(6ª faixa — Lei nº 14.350/2022)",
    ),
    "privada_sem_bolsa": (
        6,
        "Ensino médio completo em escola privada sem bolsa (6ª faixa — Lei nº 14.350/2022)",
    ),
    "pcd": (
        6,
        "Pessoa com deficiência (PcD) — elegível independente de escola pública "
        "(padrão legado na 6ª faixa; informe o histórico escolar se cursou rede pública/bolsa)",
    ),
}


def simular_prouni_elegibilidade(inp: ProuniInput) -> ProuniResult:
    """Avalia elegibilidade, tipo de bolsa (100%/50%), prioridade legal e cotas do ProUni."""
    params = load_params(inp.competencia)
    renda_per_capita = quantize_brl(inp.renda_familiar_bruta_mensal / Decimal(inp.pessoas_familia))
    teto_integral = teto_em_sm(params, params.prouni.teto_integral_sm)
    teto_parcial = teto_em_sm(params, params.prouni.teto_parcial_sm)
    nota_min = Decimal(params.prouni.nota_minima_enem_media)

    motivos: list[str] = []
    alertas: list[str] = []

    is_prof_lic = (
        inp.perfil_escolar == "professor_rede_publica" and inp.curso_licenciatura_ou_pedagogia
    )

    if inp.nota_media_enem < nota_min:
        motivos.append(
            f"Média simples do ENEM ({inp.nota_media_enem}) inferior ao mínimo de {nota_min}."
        )
    if inp.nota_redacao_enem <= Decimal("0"):
        motivos.append("Nota da redação do ENEM zerada (exige-se redação > 0).")

    if inp.perfil_escolar == "professor_rede_publica" and not inp.curso_licenciatura_ou_pedagogia:
        motivos.append(
            "A exceção para professor da rede pública exige curso de licenciatura, normal superior "
            "ou pedagogia (Lei nº 11.096/2005, art. 2º, § 3º)."
        )

    if inp.possui_diploma_superior and not is_prof_lic:
        motivos.append(
            "Quem já possui diploma de ensino superior não é elegível ao ProUni, "
            "salvo professor efetivo da rede pública concorrendo a licenciatura/pedagogia."
        )

    modalidade: ModalidadeBolsaProuni = "inelegivel"
    if is_prof_lic:
        modalidade = "integral_100"
        alertas.append(
            "Professor efetivo da rede pública em exercício tem dispensa do limite de renda "
            "para bolsas de licenciatura/pedagogia."
        )
    elif renda_per_capita <= teto_integral:
        modalidade = "integral_100"
    elif renda_per_capita <= teto_parcial:
        modalidade = "parcial_50"
    else:
        motivos.append(
            f"Renda familiar bruta per capita ({format_brl(renda_per_capita)}) acima do teto "
            f"de bolsa parcial ({format_brl(teto_parcial)} — {params.prouni.teto_parcial_sm} SM)."
        )

    if motivos:
        modalidade = "inelegivel"

    elegivel = modalidade != "inelegivel"
    prioridade_legal: int | None = None
    descricao_prioridade = "Não elegível pelas regras informadas."
    if elegivel:
        prioridade_legal, descricao_prioridade = _PRIORIDADE_MAP[inp.perfil_escolar]

    uf_up = inp.uf.upper()
    elegivel_cota_ppi = elegivel and inp.ppi
    elegivel_cota_pcd = elegivel and (inp.pcd or inp.perfil_escolar == "pcd")
    pode_combinar_fies = elegivel and modalidade == "parcial_50"

    if pode_combinar_fies:
        alertas.append(
            "Bolsa parcial (50%) do ProUni pode ser combinada com financiamento FIES dos 50% "
            "restantes no mesmo curso e instituição."
        )
    if elegivel_cota_ppi or elegivel_cota_pcd:
        alertas.append(
            f"Percentual de cotas PPI/PcD no ProUni é proporcional à população da UF ({uf_up}) "
            "segundo o último censo do IBGE. Pelo Decreto nº 12.917/2026 (vigente a partir de "
            "2026/2, revogando a fila exclusiva de 2022–2026/1), cotistas disputam primeiro a "
            "Ampla Concorrência e, se não alcançarem nota, concorrem automaticamente às bolsas "
            "reservadas."
        )
    nota_min_pdm = params.pe_de_meia_licenciaturas.nota_minima_enem_media_simples
    if elegivel and inp.nota_media_enem >= nota_min_pdm and inp.curso_licenciatura_ou_pedagogia:
        alertas.append(
            f"Com média ≥ {nota_min_pdm} em licenciatura, avalie também o programa "
            "Pé-de-Meia Licenciaturas."
        )
    if params.meta.provisional:
        alertas.append(params.meta.nota_provisoria)
    if inp.competencia.startswith("2027"):
        alertas.append(
            "ProUni 2027/1: o edital de seleção de candidatos ainda não foi publicado "
            "(publicado apenas o Edital MEC/SESu nº 88/2026 de adesão das IES). "
            "As regras de cascata (Decreto nº 12.917/2026) e as 6 faixas de prioridade "
            "(Lei nº 14.350/2022) permanecem como referência até a publicação do edital. "
            "Acompanhe o Portal Acesso Único."
        )

    citacoes = [
        LegalCitation(
            norma="Lei nº 11.096/2005",
            dispositivo="arts. 1º e 2º",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2005/lei/l11096.htm",
        ),
        LegalCitation(
            norma="Lei nº 14.350/2022",
            dispositivo="6 faixas de prioridade escolar, cotas e comprovação",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2022/lei/l14350.htm",
        ),
        LegalCitation(
            norma="Decreto nº 12.917, de 31/03/2026",
            dispositivo="concorrência em cascata (AC → cotas PPI/PcD a partir de 2026/2)",
        ),
    ]

    passos = [
        ActionStep(
            ordem=1,
            canal="Portal INEP / Edital ProUni",
            acao=(
                f"Conferir edição do ENEM aceita: o ProUni utiliza as "
                f"{params.prouni.edicoes_enem_aceitas} edições mais recentes "
                "(média >= 450 e redação > 0)."
            ),
        ),
        ActionStep(
            ordem=2,
            canal="Instituição de Ensino (IES)",
            acao=(
                "Separar comprovação de renda e escolaridade: histórico do ensino médio, "
                "comprovantes de renda do grupo familiar e, se aplicável, laudo PcD ou "
                "declaração de vínculo docente público."
            ),
            documentos_sugeridos=[
                "Documento de identificação com foto e CPF de todos os membros do grupo familiar",
                "Comprovante de residência atualizado",
                "Histórico escolar do Ensino Médio (ou declaração de bolsista integral/parcial)",
                (
                    "Comprovantes de renda do grupo familiar "
                    "(contracheques, IRPF, extratos ou CadÚnico)"
                ),
                (
                    "Laudo médico PcD (preferencialmente com CID, se cota PcD) "
                    "ou declaração de vínculo docente público"
                ),
                "Termo de autodeclaração étnico-racial (quando concorrer a cotas PPI)",
            ],
        ),
        ActionStep(
            ordem=3,
            canal="Portal Acesso Único (MEC)",
            acao=(
                "Inscrever-se e acompanhar 1ª e 2ª chamadas, além da manifestação de "
                "interesse na Lista de Espera."
            ),
            url_oficial="https://acessounico.mec.gov.br/prouni",
        ),
    ]

    cross_links = [
        CrossLink(
            projeto="estudante-br",
            ferramenta="FIES / ProUni 50% + FIES 50%",
            descricao=(
                "Se elegível à bolsa parcial (50%), simule o financiamento do saldo restante."
            ),
            url="#fies",
        ),
        CrossLink(
            projeto="direitos-br",
            ferramenta="CadÚnico e benefícios sociais",
            descricao="Manter CadÚnico atualizado facilita comprovação socioeconômica.",
            url="https://vstiago.github.io/direitos-br/",
        ),
    ]

    return ProuniResult(
        competencia=params.meta.competencia,
        parametros_provisorios=params.meta.provisional,
        elegivel=elegivel,
        modalidade_bolsa=modalidade,
        prioridade_legal=prioridade_legal,
        descricao_prioridade=descricao_prioridade,
        dispensa_renda_professor=is_prof_lic,
        elegivel_cota_ppi=elegivel_cota_ppi,
        elegivel_cota_pcd=elegivel_cota_pcd,
        renda_per_capita=renda_per_capita,
        teto_integral_valor=teto_integral,
        teto_parcial_valor=teto_parcial,
        pode_combinar_fies_50=pode_combinar_fies,
        motivos_inelegibilidade=motivos,
        alertas=alertas,
        citacoes_legais=citacoes,
        passos=passos,
        cross_links=cross_links,
        aviso_legal=AVISO_LEGAL_ACESSO,
    )
