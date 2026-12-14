"""PNAES (Lei nº 14.914/2024), Bolsa Permanência (PBP) e matriz de acúmulo de bolsas."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import (
    AVISO_LEGAL_TRABALHO,
    ActionStep,
    CrossLink,
    LegalCitation,
)
from estudante_br.core.money import format_brl, quantize_brl
from estudante_br.core.params import load_params, teto_em_sm
from estudante_br.core.zero_pii import StrictZeroPIIModel

TipoBolsaOuVinculo = Literal[
    "pbp",
    "auxilio_pnaes",
    "pibic",
    "pibid",
    "residencia_pedagogica",
    "pe_de_meia_licenciaturas",
    "capes_pos",
    "estagio",
    "clt_geral",
    "clt_ies_ou_escola_parceira",
]

_NOMES_ITENS: dict[str, str] = {
    "pbp": "Bolsa Permanência (PBP)",
    "auxilio_pnaes": "Auxílio PNAES / PAE",
    "pibic": "PIBIC / Iniciação Científica (CNPq)",
    "pibid": "PIBID (CAPES)",
    "residencia_pedagogica": "Residência Pedagógica (CAPES)",
    "pe_de_meia_licenciaturas": "Pé-de-Meia Licenciaturas (CAPES)",
    "capes_pos": "Bolsa CAPES Pós-Graduação",
    "estagio": "Estágio (Lei nº 11.788/2008)",
    "clt_geral": "Emprego CLT / Estatutário (fora da IES/escola)",
    "clt_ies_ou_escola_parceira": "Vínculo CLT na IES ou escola parceira",
}


class PnaesBolsasInput(StrictZeroPIIModel):
    """Entrada anônima para análise PNAES/PBP e compatibilidade de bolsas."""

    renda_familiar_bruta_mensal: Decimal = Field(
        ge=Decimal("0"),
        description="Renda familiar bruta mensal total.",
    )
    pessoas_familia: int = Field(
        ge=1,
        le=50,
        description="Total de pessoas no grupo familiar.",
    )
    instituicao_federal: bool = Field(
        default=True,
        description="Estuda em IFES / Rede Federal abrangida pelo PNAES (Lei nº 14.914/2024).",
    )
    escola_publica_ou_bolsista_100: bool = Field(
        default=False,
        description="Egresso da rede pública ou bolsista integral (100%) em escola privada.",
    )
    cotista_lei_12711: bool = Field(
        default=False,
        description="Ingressante pelas reservas de vagas da Lei nº 12.711/2012.",
    )
    indigena_ou_quilombola: bool = Field(
        default=False,
        description="Estudante indígena ou quilombola.",
    )
    pcd: bool = Field(
        default=False,
        description="Estudante com deficiência (PcD).",
    )
    curso_carga_minima_5h_ou_ept: bool = Field(
        default=False,
        description="Graduação presencial (>= 5h/dia) ou curso técnico EPT da Rede Federal.",
    )
    modalidade_curso: Literal["presencial", "semipresencial", "ead"] = Field(
        default="presencial",
        description="Formato de oferta do curso.",
    )
    bolsas_e_vinculos: list[TipoBolsaOuVinculo] = Field(
        default_factory=list,
        description="Lista de bolsas, auxílios e vínculos atuais ou pretendidos.",
    )
    valor_outros_auxilios_permanencia_mensal: Decimal = Field(
        default=Decimal("0.00"),
        ge=Decimal("0"),
        description="Soma mensal de auxílios pecuniários PNAES/assistência (exceto PBP).",
    )
    familia_recebe_bolsa_familia: bool = Field(
        default=False,
        description="Família inscrita no CadÚnico / beneficiária do Bolsa Família.",
    )
    familia_recebe_bpc: bool = Field(
        default=False,
        description="Algum integrante do núcleo familiar recebe BPC/LOAS.",
    )
    competencia: str = Field(
        default="2026-12",
        description="Competência normativa de referência (YYYY-MM).",
    )


class AnaliseAcumuloItem(BaseModel):
    """Parecer determinístico para um item ou par de bolsas/vínculos."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    itens: list[str]
    status: Literal["permitido", "permitido_com_condicao", "proibido", "programa_encerrado"]
    explicacao: str
    citacao: LegalCitation


class PnaesBolsasResult(BaseModel):
    """Resultado completo PNAES, PBP, matriz de acúmulo e alertas CadÚnico/PBF/BPC."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    parametros_provisorios: bool
    renda_per_capita: Decimal
    faixa_prioridade_pae: Literal[
        "prioridade_maxima",
        "prioridade",
        "sem_prioridade_renda",
        "nao_se_aplica_privada",
    ]
    elegivel_pbp: bool
    valor_pbp_mensal: Decimal
    pbp_isento_teto_1_5_sm: bool
    teto_auxilios_permanencia_1_5_sm: Decimal
    total_auxilios_permanencia_estimado: Decimal
    excede_teto_1_5_sm: bool
    acumulo_valido: bool
    analise_acumulo: list[AnaliseAcumuloItem]
    alertas_cadunico_pbf_bpc: list[str]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    cross_links: list[CrossLink]
    aviso_legal: str


_CIT_PNAES = LegalCitation(
    norma="Lei nº 14.914/2024 (PNAES)",
    dispositivo="arts. 4º, 6º e 8º a 10",
    url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2024/lei/l14914.htm",
    resumo=(
        "Define prioridade no PAE, valores e critérios da Bolsa Permanência (PBP) e autoriza o "
        "acúmulo com bolsas acadêmicas respeitado o teto de 1,5 SM em auxílios pecuniários "
        "(teto inaplicável a indígenas e quilombolas)."
    ),
)
_CIT_CNPQ = LegalCitation(
    norma="Portaria CNPq nº 2.539/2025 (alt. Portaria CNPq nº 2.634/2026)",
    dispositivo="arts. 10, 37 II, 44 e 45",
    resumo=(
        "Veda vínculo CLT/estatutário para PIBIC, permite estágio com declaração do orientador "
        "arquivada por 5 anos, permite acúmulo com PNAES/PBP e abre IC para cursos EaD."
    ),
)
_CIT_PIBID = LegalCitation(
    norma="Portaria CAPES nº 90/2024 (alt. Portarias 157/2024 e 59/2025)",
    dispositivo="arts. de acúmulo e revogação",
    resumo=(
        "Regulamenta o PIBID (permite vínculo trabalhista desde que não seja na IES ou escola "
        "parceira; revogou a Portaria 259/2019 da Residência Pedagógica)."
    ),
)
_CIT_PDM_LIC = LegalCitation(
    norma="Decreto nº 12.358/2025 e Portaria CAPES nº 220/2025",
    dispositivo="art. 4º, §§ 2º e 3º",
    url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/decreto/d12358.htm",
    resumo=(
        "Institui o Pé-de-Meia Licenciaturas (presencial, R$ 700 + R$ 350); proíbe acúmulo com "
        "PIBID/PIBIC/CAPES/CNPq/FNDE, mas permite acumular com PNAES/Bolsa Permanência."
    ),
)
_CIT_CAPES_POS = LegalCitation(
    norma="Portarias CAPES nº 133/2023 e nº 187/2023",
    dispositivo="regra geral de acúmulo na pós-graduação",
    resumo=(
        "Permite acumular bolsas de mestrado/doutorado/pós-doutorado CAPES com atividade "
        "remunerada ou estágio, mediante anuência/regulamento do programa de pós-graduação (PPG)."
    ),
)
_CIT_ESTAGIO_CLT = LegalCitation(
    norma="Lei nº 11.788/2008 e CLT",
    dispositivo="art. 10",
    url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2007-2010/2008/lei/l11788.htm",
    resumo="Estágio não cria vínculo CLT; exige compatibilidade de horários.",
)

_PAIR_RULES: dict[
    frozenset[str],
    tuple[
        Literal["permitido", "permitido_com_condicao", "proibido"],
        str,
        LegalCitation,
    ],
] = {
    frozenset({"pbp", "auxilio_pnaes"}): (
        "permitido_com_condicao",
        "PBP e auxílios pecuniários PNAES/PAE podem ser acumulados até o teto global de 1,5 SM "
        "(teto dispensado para indígenas e quilombolas).",
        _CIT_PNAES,
    ),
    frozenset({"pbp", "pibic"}): (
        "permitido",
        "Bolsa Permanência (PBP) é expressamente acumulável com bolsa de pesquisa PIBIC.",
        _CIT_PNAES,
    ),
    frozenset({"pbp", "pibid"}): (
        "permitido",
        "Bolsa Permanência (PBP) é expressamente acumulável com bolsa do PIBID.",
        _CIT_PNAES,
    ),
    frozenset({"pbp", "pe_de_meia_licenciaturas"}): (
        "permitido",
        "Pé-de-Meia Licenciaturas pode ser acumulado com PNAES / Bolsa Permanência (PBP).",
        _CIT_PDM_LIC,
    ),
    frozenset({"pbp", "capes_pos"}): (
        "permitido",
        "PBP atende graduação/EPT e é legalmente compatível quando previsto na transição; "
        "verifique encerramento do PBP ao colar grau.",
        _CIT_PNAES,
    ),
    frozenset({"pbp", "estagio"}): (
        "permitido_com_condicao",
        "Acúmulo permitido desde que a renda familiar per capita permaneça <= 1 SM (para não "
        "indígenas/quilombolas) e não haja choque com carga mínima de 5h/dia.",
        _CIT_PNAES,
    ),
    frozenset({"pbp", "clt_geral"}): (
        "permitido_com_condicao",
        "Acúmulo possível somente se a renda familiar per capita continuar <= 1 SM (regra geral) "
        "ou para indígenas/quilombolas (isentos do requisito de renda).",
        _CIT_PNAES,
    ),
    frozenset({"pbp", "clt_ies_ou_escola_parceira"}): (
        "permitido_com_condicao",
        "Acúmulo possível se a renda familiar per capita continuar <= 1 SM (ou indígena/"
        "quilombola) e respeitadas as regras funcionais da instituição.",
        _CIT_PNAES,
    ),
    frozenset({"auxilio_pnaes", "pibic"}): (
        "permitido",
        "Auxílios de permanência (PNAES) são acumuláveis com bolsas de iniciação científica CNPq.",
        _CIT_CNPQ,
    ),
    frozenset({"auxilio_pnaes", "pibid"}): (
        "permitido",
        "Auxílios de permanência (PNAES) são acumuláveis com bolsa PIBID.",
        _CIT_PNAES,
    ),
    frozenset({"auxilio_pnaes", "pe_de_meia_licenciaturas"}): (
        "permitido",
        "Auxílios de assistência estudantil/PNAES são exceção expressa e acumulam com "
        "Pé-de-Meia Licenciaturas.",
        _CIT_PDM_LIC,
    ),
    frozenset({"auxilio_pnaes", "estagio"}): (
        "permitido_com_condicao",
        "Permitido desde que a bolsa de estágio não faça a renda per capita superar o limite do "
        "edital PNAES da IES (em regra 1 SM).",
        _CIT_PNAES,
    ),
    frozenset({"pibic", "estagio"}): (
        "permitido_com_condicao",
        "PIBIC permite estágio (obrigatório ou não obrigatório) desde que o orientador emita "
        "declaração formal de não prejuízo à pesquisa (arquivada por 5 anos).",
        _CIT_CNPQ,
    ),
    frozenset({"pibic", "clt_geral"}): (
        "proibido",
        "É vedado acumular bolsa de iniciação científica PIBIC/CNPq com vínculo empregatício "
        "CLT ou estatutário.",
        _CIT_CNPQ,
    ),
    frozenset({"pibic", "clt_ies_ou_escola_parceira"}): (
        "proibido",
        "É vedado acumular bolsa PIBIC/CNPq com vínculo empregatício CLT/estatutário.",
        _CIT_CNPQ,
    ),
    frozenset({"pibic", "pibid"}): (
        "proibido",
        "Vedado acumular bolsas de fomento acadêmico CNPq (PIBIC) e CAPES (PIBID) simultaneamente.",
        _CIT_PIBID,
    ),
    frozenset({"pibic", "pe_de_meia_licenciaturas"}): (
        "proibido",
        "A Portaria CAPES nº 220/2025 proíbe acumular Pé-de-Meia Licenciaturas com PIBIC/CNPq.",
        _CIT_PDM_LIC,
    ),
    frozenset({"pibic", "capes_pos"}): (
        "proibido",
        "Incompatível acumular bolsa de graduação PIBIC com bolsa de pós-graduação CAPES.",
        _CIT_CNPQ,
    ),
    frozenset({"pibid", "pe_de_meia_licenciaturas"}): (
        "proibido",
        "A Portaria CAPES nº 220/2025 proíbe acumular Pé-de-Meia Licenciaturas com PIBID.",
        _CIT_PDM_LIC,
    ),
    frozenset({"pibid", "clt_geral"}): (
        "permitido_com_condicao",
        "PIBID admite emprego CLT desde que não seja na IES nem na escola parceira e garanta as "
        "horas mínimas semanais do programa (10h/sem).",
        _CIT_PIBID,
    ),
    frozenset({"pibid", "clt_ies_ou_escola_parceira"}): (
        "proibido",
        "PIBID veda vínculo trabalhista com a IES promotora do subprojeto ou escola parceira.",
        _CIT_PIBID,
    ),
    frozenset({"pibid", "estagio"}): (
        "permitido_com_condicao",
        "Compatível se não houver choque de horário e o estudante cumprir integralmente a carga "
        "do PIBID.",
        _CIT_PIBID,
    ),
    frozenset({"pibid", "capes_pos"}): (
        "proibido",
        "Vedado acumular duas bolsas CAPES de formação/pesquisa de níveis distintos.",
        _CIT_PIBID,
    ),
    frozenset({"pe_de_meia_licenciaturas", "capes_pos"}): (
        "proibido",
        "Vedado acumular Pé-de-Meia Licenciaturas com outras bolsas CAPES/CNPq/FNDE.",
        _CIT_PDM_LIC,
    ),
    frozenset({"pe_de_meia_licenciaturas", "estagio"}): (
        "permitido",
        "A vedação do art. 4º § 2º alcança outras bolsas CAPES/CNPq/FNDE, não impedindo estágio "
        "(desde que mantidos frequência e aproveitamento acadêmico).",
        _CIT_PDM_LIC,
    ),
    frozenset({"pe_de_meia_licenciaturas", "clt_geral"}): (
        "permitido",
        "A vedação normativa foca em outras bolsas acadêmicas (CAPES/CNPq/FNDE), não havendo "
        "vedação direta a trabalho CLT desde que mantida aprovação e frequência integral.",
        _CIT_PDM_LIC,
    ),
    frozenset({"pe_de_meia_licenciaturas", "clt_ies_ou_escola_parceira"}): (
        "permitido",
        "Sem vedação específica na Portaria CAPES nº 220/2025, observada compatibilidade horária "
        "e desempenho acadêmico.",
        _CIT_PDM_LIC,
    ),
    frozenset({"capes_pos", "estagio"}): (
        "permitido_com_condicao",
        "Regra geral CAPES permite acúmulo com atividade remunerada, mediante anuência do PPG.",
        _CIT_CAPES_POS,
    ),
    frozenset({"capes_pos", "clt_geral"}): (
        "permitido_com_condicao",
        "Portarias CAPES 133 e 187/2023 permitem acúmulo com CLT se autorizado pelo PPG.",
        _CIT_CAPES_POS,
    ),
    frozenset({"capes_pos", "clt_ies_ou_escola_parceira"}): (
        "permitido_com_condicao",
        "Permitido em regra pela CAPES, sujeito a aprovação do colegiado do PPG e regras de "
        "dedicação.",
        _CIT_CAPES_POS,
    ),
    frozenset({"estagio", "clt_geral"}): (
        "permitido_com_condicao",
        "Estágio e emprego CLT paralelo são juridicamente possíveis em empregadores distintos, "
        "exigindo compatibilidade integral de horários com as aulas.",
        _CIT_ESTAGIO_CLT,
    ),
    frozenset({"estagio", "clt_ies_ou_escola_parceira"}): (
        "permitido_com_condicao",
        "Possível se forem vínculos distintos e sem desvio de jornada; na mesma concedente pode "
        "configurar fraude se confundir estágio com emprego.",
        _CIT_ESTAGIO_CLT,
    ),
}


def verificar_pnaes_e_acumulo_bolsas(entrada: PnaesBolsasInput) -> PnaesBolsasResult:
    """Avalia PNAES/PBP, matriz de acúmulo de bolsas e alertas no CadÚnico/Bolsa Família/BPC."""
    params = load_params(entrada.competencia)
    renda_per_capita = quantize_brl(
        entrada.renda_familiar_bruta_mensal / Decimal(entrada.pessoas_familia)
    )

    teto_pae_absoluto = teto_em_sm(params, params.pnaes.teto_prioridade_absoluta_sm)
    teto_pae = teto_em_sm(params, params.pnaes.teto_prioridade_pae_sm)
    teto_1_5_sm = teto_em_sm(params, params.pnaes.pbp_teto_acumulo_auxilios_sm)

    faixa_pae: Literal[
        "prioridade_maxima",
        "prioridade",
        "sem_prioridade_renda",
        "nao_se_aplica_privada",
    ]
    if not entrada.instituicao_federal:
        faixa_pae = "nao_se_aplica_privada"
    elif renda_per_capita <= teto_pae_absoluto:
        faixa_pae = "prioridade_maxima"
    elif renda_per_capita <= teto_pae or entrada.pcd or entrada.indigena_ou_quilombola:
        faixa_pae = "prioridade"
    else:
        faixa_pae = "sem_prioridade_renda"

    if entrada.instituicao_federal and entrada.indigena_ou_quilombola:
        elegivel_pbp = True
        valor_pbp = params.pnaes.pbp_indigena_quilombola_mensal
    elif (
        entrada.instituicao_federal
        and renda_per_capita <= teto_pae
        and entrada.curso_carga_minima_5h_ou_ept
    ):
        elegivel_pbp = True
        valor_pbp = params.pnaes.pbp_geral_mensal
    else:
        elegivel_pbp = False
        valor_pbp = Decimal("0.00")

    itens_unicos: list[str] = list(dict.fromkeys(entrada.bolsas_e_vinculos))
    itens_set = set(itens_unicos)

    pbp_incluido = "pbp" in itens_set and elegivel_pbp
    total_auxilios = quantize_brl(
        (valor_pbp if pbp_incluido else Decimal("0.00"))
        + entrada.valor_outros_auxilios_permanencia_mensal
    )
    pbp_isento_cap = entrada.indigena_ou_quilombola
    excede_teto = (not pbp_isento_cap) and (total_auxilios > teto_1_5_sm)

    analise: list[AnaliseAcumuloItem] = []
    alertas: list[str] = []

    if params.meta.provisional and params.meta.nota_provisoria:
        alertas.append(
            f"Parâmetros provisórios ({entrada.competencia}): {params.meta.nota_provisoria}"
        )

    if "residencia_pedagogica" in itens_set:
        analise.append(
            AnaliseAcumuloItem(
                itens=["residencia_pedagogica"],
                status="programa_encerrado",
                explicacao=(
                    "A Portaria CAPES nº 259/2019 foi revogada pela Portaria CAPES nº 90/2024; "
                    "não houve novos editais da Residência Pedagógica no ciclo 2024-2026 "
                    "(substituída na prática por PIBID ampliado e Pé-de-Meia Licenciaturas)."
                ),
                citacao=_CIT_PIBID,
            )
        )

    if "pe_de_meia_licenciaturas" in itens_set and entrada.modalidade_curso != "presencial":
        analise.append(
            AnaliseAcumuloItem(
                itens=["pe_de_meia_licenciaturas"],
                status="proibido",
                explicacao=(
                    "O Pé-de-Meia Licenciaturas exige matrícula em curso de licenciatura "
                    "PRESENCIAL (além de média simples >= 650 no ENEM utilizado no ingresso)."
                ),
                citacao=_CIT_PDM_LIC,
            )
        )

    if "pibic" in itens_set and entrada.modalidade_curso == "ead":
        analise.append(
            AnaliseAcumuloItem(
                itens=["pibic"],
                status="permitido_com_condicao",
                explicacao=(
                    "A Portaria CNPq nº 2.634/2026 alterou a Portaria nº 2.539/2025 (art. 10) "
                    "para permitir PIBIC em cursos EaD e semipresenciais, conforme regras do "
                    "edital da instituição."
                ),
                citacao=_CIT_CNPQ,
            )
        )

    if "pbp" in itens_set and not elegivel_pbp:
        analise.append(
            AnaliseAcumuloItem(
                itens=["pbp"],
                status="proibido",
                explicacao=(
                    "Perfil não atende aos critérios do PBP (IFES/Rede Federal + renda <= 1 SM e "
                    "curso >= 5h/dia ou EPT, ou condição indígena/quilombola)."
                ),
                citacao=_CIT_PNAES,
            )
        )

    for idx_a in range(len(itens_unicos)):
        for idx_b in range(idx_a + 1, len(itens_unicos)):
            a, b = itens_unicos[idx_a], itens_unicos[idx_b]
            key = frozenset({a, b})
            if key in _PAIR_RULES:
                st, exp, cit = _PAIR_RULES[key]
                analise.append(
                    AnaliseAcumuloItem(
                        itens=[a, b],
                        status=st,
                        explicacao=exp,
                        citacao=cit,
                    )
                )

    if excede_teto:
        alertas.append(
            "Soma de auxílios pecuniários de assistência estudantil ("
            f"{format_brl(total_auxilios)}) ultrapassa o teto de 1,5 SM "
            f"({format_brl(teto_1_5_sm)}) previsto no art. 10, § 3º da Lei nº 14.914/2024 "
            "(teto não aplicável a indígenas e quilombolas)."
        )

    if not entrada.instituicao_federal:
        alertas.append(
            "O PNAES (Lei nº 14.914/2024) aplica-se às IFES e à Rede Federal EPT. Em "
            "instituições privadas com ProUni 100%, verifique as regras próprias de Bolsa "
            "Permanência do ProUni."
        )

    if entrada.pcd and faixa_pae == "prioridade":
        alertas.append(
            "Estudantes com deficiência (PcD) têm prioridade no PAE/PNAES independentemente de "
            "renda ou escola de origem (Lei nº 14.914/2024, art. 6º)."
        )

    alertas_cadunico: list[str] = [
        "Auxílios assistenciais de permanência estudantil (PNAES, PBP, moradia/alimentação) têm "
        "natureza assistencial e NÃO entram na renda do CadÚnico / Bolsa Família "
        "(Lei nº 14.601/2023, art. 4º, § 1º, I e III; Decreto nº 11.016/2022, art. 5º, VI).",
    ]
    if (
        entrada.familia_recebe_bolsa_familia
        or "estagio" in itens_set
        or "pibic" in itens_set
        or "clt_geral" in itens_set
        or "clt_ies_ou_escola_parceira" in itens_set
    ):
        alertas_cadunico.append(
            "No Bolsa Família, rendimentos habituais de emprego, estágio ou bolsas contínuas de "
            "pesquisa podem ser computados após atualização cadastral/CNIS. Caso a per capita "
            "ultrapasse R$ 218,00 (até R$ 706,00), aplica-se a Regra de Proteção (50% do "
            "benefício + 36 meses de Retorno Garantido — Decreto nº 12.064/2024, art. 33)."
        )
    if entrada.familia_recebe_bpc or "estagio" in itens_set:
        alertas_cadunico.append(
            "No BPC/LOAS, os valores recebidos a título de bolsa de estágio supervisionado e "
            "contrato de aprendizagem são EXPRESSAMENTE excluídos do cálculo de renda familiar "
            "(Lei nº 8.742/1993, art. 20, § 9º)."
        )

    acumulo_valido = (not excede_teto) and not any(
        item.status in {"proibido", "programa_encerrado"} for item in analise
    )

    citacoes = [_CIT_PNAES, _CIT_CNPQ, _CIT_PIBID, _CIT_PDM_LIC, _CIT_CAPES_POS]
    passos = [
        ActionStep(
            ordem=1,
            canal="Pró-Reitoria de Assistência Estudantil (PRAE/PROAE) da IES",
            acao="Consultar os editais internos do PAE/PNAES e o SISBP para inscrição no PBP.",
            documentos_sugeridos=[
                "Comprovante do CadÚnico ou documentação socioeconômica familiar",
                "Comprovante de matrícula e histórico escolar atualizado",
            ],
        ),
        ActionStep(
            ordem=2,
            canal="Coordenação de Iniciação Científica / PIBID / Orientador",
            acao=(
                "No caso de acúmulo PIBIC + estágio, protocolar declaração formal de não prejuízo "
                "assinada pelo orientador (guardar por 5 anos)."
            ),
        ),
    ]

    cross_links = [
        CrossLink(
            projeto="direitos-br",
            ferramenta="evaluate_bolsa_familia_and_bpc",
            descricao="Simulação completa de Bolsa Família, Regra de Proteção e BPC/LOAS.",
            url="https://vstiago.github.io/direitos-br/",
        )
    ]

    return PnaesBolsasResult(
        competencia=entrada.competencia,
        parametros_provisorios=params.meta.provisional,
        renda_per_capita=renda_per_capita,
        faixa_prioridade_pae=faixa_pae,
        elegivel_pbp=elegivel_pbp,
        valor_pbp_mensal=valor_pbp,
        pbp_isento_teto_1_5_sm=pbp_isento_cap,
        teto_auxilios_permanencia_1_5_sm=teto_1_5_sm,
        total_auxilios_permanencia_estimado=total_auxilios,
        excede_teto_1_5_sm=excede_teto,
        acumulo_valido=acumulo_valido,
        analise_acumulo=analise,
        alertas_cadunico_pbf_bpc=alertas_cadunico,
        alertas=alertas,
        citacoes_legais=citacoes,
        passos=passos,
        cross_links=cross_links,
        aviso_legal=AVISO_LEGAL_TRABALHO,
    )


__all__ = [
    "AnaliseAcumuloItem",
    "PnaesBolsasInput",
    "PnaesBolsasResult",
    "TipoBolsaOuVinculo",
    "verificar_pnaes_e_acumulo_bolsas",
]
