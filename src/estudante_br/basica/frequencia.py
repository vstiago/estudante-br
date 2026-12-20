"""Motores determinísticos de frequência multi-regra, afastamentos legais e Novo Ensino Médio."""

from __future__ import annotations

from decimal import ROUND_FLOOR, Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import (
    AVISO_LEGAL_BASICA,
    ActionStep,
    CrossLink,
    LegalCitation,
)
from estudante_br.core.money import format_brl, quantize_brl
from estudante_br.core.params import load_params
from estudante_br.core.zero_pii import StrictZeroPIIModel

EtapaFrequencia = Literal["pre_escola", "fundamental", "medio", "eja_medio", "tecnico_integrado"]
UnidadeFrequencia = Literal["aulas", "dias", "horas"]
MotivoAfastamento = Literal["saude_exercicios_domiciliares", "gestante", "guarda_religiosa"]
ModalidadeNem = Literal["regular", "tecnico_integrado"]


class FrequenciaInput(StrictZeroPIIModel):
    """Entrada anônima para verificação cruzada dos pisos de 60%, 75% e 80%."""

    etapa: EtapaFrequencia = Field(
        default="medio",
        description="Etapa ou modalidade de ensino.",
    )
    unidade: UnidadeFrequencia = Field(
        default="aulas",
        description="Unidade de apuração informada (aulas, dias letivos ou horas).",
    )
    total_previsto: Decimal = Field(
        gt=Decimal("0"),
        description="Total de aulas, dias ou horas previstas no período analisado.",
    )
    faltas_acumuladas: Decimal = Field(
        default=Decimal("0"),
        ge=Decimal("0"),
        description="Total de faltas lançadas no período.",
    )
    faltas_amparadas_lei: Decimal = Field(
        default=Decimal("0"),
        ge=Decimal("0"),
        description="Faltas cobertas por regime especial / justificativa legal (não contam).",
    )
    recebe_pe_de_meia: bool = Field(
        default=False,
        description="Estudante beneficiário do Programa Pé-de-Meia (piso mensal 80%).",
    )
    recebe_bolsa_familia: bool = Field(
        default=False,
        description="Família acompanhada nas condicionalidades de frequência do Bolsa Família.",
    )
    idade_estudante: int | None = Field(
        default=None,
        ge=0,
        le=120,
        description="Idade em anos completos para distinguir piso Bolsa Família (4-5 vs 6-17).",
    )
    participa_partiu_if: bool = Field(
        default=False,
        description="Participa do Programa Partiu IF (piso 75% mensal).",
    )
    competencia: str = Field(default="2026-12", description="Competência TOML.")


class PisoFrequenciaItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    codigo: Literal["piso_60", "piso_75", "piso_80"]
    nome: str
    percentual_minimo: Decimal
    aplicavel_ao_perfil: bool
    atendido: bool
    max_faltas_permitidas: Decimal
    saldo_faltas_restantes: Decimal
    excedente_faltas: Decimal
    regra_legal: str


class FrequenciaResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    etapa: EtapaFrequencia
    unidade: UnidadeFrequencia
    total_previsto: Decimal
    faltas_brutas: Decimal
    faltas_amparadas_lei: Decimal
    faltas_computaveis: Decimal
    presencas_computaveis: Decimal
    frequencia_atual_pct: Decimal
    atende_60: bool
    atende_75: bool
    atende_80: bool
    zona_critica_pe_de_meia: bool
    situacao_geral: Literal[
        "regular_todos_pisos",
        "atencao_zona_critica_pe_de_meia",
        "atende_pre_escola_60",
        "risco_reprovacao_ldb",
    ]
    pisos: list[PisoFrequenciaItem]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    cross_links: list[CrossLink]
    passos: list[ActionStep]
    aviso_legal: str


class AfastamentoLegalInput(StrictZeroPIIModel):
    """Entrada anônima para análise de afastamento escolar amparado por lei."""

    motivo: MotivoAfastamento = Field(
        description="Fundamento do afastamento: saúde, gestante ou guarda religiosa.",
    )
    mes_gestacao: int | None = Field(
        default=None,
        ge=1,
        le=9,
        description="Mês gestacional aproximado quando motivo='gestante'.",
    )
    possui_atestado_ou_declaracao: bool = Field(
        default=True,
        description="Indica se há atestado médico (sem CID obrigatório) ou declaração religiosa.",
    )
    instituicao_publica: bool = Field(
        default=True,
        description="Indica se a escola pertence à rede pública.",
    )
    competencia: str = Field(default="2026-12", description="Competência TOML.")


class AfastamentoLegalResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    motivo: MotivoAfastamento
    amparado_regime_especial: bool
    exige_cid_no_atestado: bool
    duracao_padrao_meses: int | None
    direito_provas_ou_atividades_alternativas: bool
    cobrar_taxa_segunda_chamada_proibido: bool
    requisitos_documentais: list[str]
    prazos_e_procedimentos: list[str]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    aviso_legal: str


class NovoEnsinoMedioInput(StrictZeroPIIModel):
    """Entrada anônima para conferência de carga horária da Lei nº 14.945/2024."""

    modalidade: ModalidadeNem = Field(
        default="regular",
        description="Ensino Médio regular ou Técnico integrado ao Médio.",
    )
    horas_fgb_ofertadas: int = Field(
        ge=0,
        le=10000,
        description="Carga horária de Formação Geral Básica (FGB) nos 3 anos.",
    )
    horas_itinerario_ou_tecnico_ofertadas: int = Field(
        ge=0,
        le=10000,
        description="Carga horária de itinerários formativos ou formação técnica no curso.",
    )
    curso_tecnico_cnct_horas: int | None = Field(
        default=None,
        ge=0,
        le=5000,
        description="Carga mínima do curso técnico no CNCT (800h a 1.200h), se integrado.",
    )
    competencia: str = Field(default="2026-12", description="Competência TOML.")


class NovoEnsinoMedioResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    modalidade: ModalidadeNem
    regra_aplicada: str
    fgb_minima_exigida: int
    itinerario_ou_tecnico_minimo: int
    total_minimo_exigido: int
    total_ofertado: int
    atende_fgb: bool
    atende_itinerario_ou_tecnico: bool
    atende_total: bool
    conforme_lei_14945: bool
    deficit_fgb_horas: int
    deficit_total_horas: int
    regra_articulacao_300h_aplicavel: bool
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    aviso_legal: str


def _calc_max_faltas(
    total_previsto: Decimal,
    piso_pct: Decimal,
    unidade: UnidadeFrequencia,
) -> Decimal:
    bruto = (total_previsto * (Decimal("100") - piso_pct)) / Decimal("100")
    if unidade == "horas":
        return bruto.quantize(Decimal("0.01"), rounding=ROUND_FLOOR)
    inteiro = int(bruto.to_integral_value(rounding=ROUND_FLOOR))
    return Decimal(inteiro).quantize(Decimal("0.01"))


def avaliar_frequencia_multi_regra(entrada: FrequenciaInput) -> FrequenciaResult:
    """Compara simultaneamente os pisos legais de 60%, 75% e 80% de frequência escolar."""
    params = load_params(entrada.competencia)
    b = params.basica

    total = quantize_brl(entrada.total_previsto)
    faltas_brutas = quantize_brl(entrada.faltas_acumuladas)
    amparadas = quantize_brl(min(entrada.faltas_amparadas_lei, faltas_brutas))
    faltas_comp = quantize_brl(max(Decimal("0"), faltas_brutas - amparadas))
    presencas = quantize_brl(max(Decimal("0"), total - faltas_comp))
    freq_pct = quantize_brl((presencas * Decimal("100")) / total)

    specs: list[tuple[Literal["piso_60", "piso_75", "piso_80"], str, Decimal, bool, str]] = [
        (
            "piso_60",
            "60% - Educação Infantil / Pré-escola",
            b.frequencia_minima_pre_escola_pct,
            (
                entrada.etapa == "pre_escola"
                or (
                    entrada.recebe_bolsa_familia
                    and entrada.idade_estudante is not None
                    and 4 <= entrada.idade_estudante <= 5
                )
            ),
            "LDB art. 31, IV e condicionalidade Bolsa Família (4 a 5 anos).",
        ),
        (
            "piso_75",
            "75% - Aprovação LDB / Bolsa Família / Partiu IF",
            b.frequencia_minima_ldb_pct,
            (
                entrada.etapa != "pre_escola"
                or entrada.participa_partiu_if
                or (
                    entrada.recebe_bolsa_familia
                    and entrada.idade_estudante is not None
                    and 6 <= entrada.idade_estudante <= 17
                )
            ),
            "LDB art. 24, VI (Fundamental e Médio), Bolsa Família (6-17 anos) e Partiu IF.",
        ),
        (
            "piso_80",
            "80% - Parcela mensal do Programa Pé-de-Meia",
            b.frequencia_minima_pe_de_meia_pct,
            (
                entrada.etapa in ("medio", "eja_medio", "tecnico_integrado")
                or entrada.recebe_pe_de_meia
            ),
            (
                f"Lei nº 14.818/2024 e Portaria MEC nº 169/2026 "
                f"(parcela de {format_brl(b.pe_de_meia_parcela_frequencia_mensal)})."
            ),
        ),
    ]

    pisos: list[PisoFrequenciaItem] = []
    atendimentos: dict[str, bool] = {}
    for codigo, nome, piso_pct, aplicavel, regra_legal in specs:
        atendido = (presencas * Decimal("100")) >= (total * piso_pct)
        max_faltas = _calc_max_faltas(total, piso_pct, entrada.unidade)
        saldo = quantize_brl(max(Decimal("0"), max_faltas - faltas_comp))
        excedente = quantize_brl(max(Decimal("0"), faltas_comp - max_faltas))
        atendimentos[codigo] = atendido
        pisos.append(
            PisoFrequenciaItem(
                codigo=codigo,
                nome=nome,
                percentual_minimo=piso_pct,
                aplicavel_ao_perfil=aplicavel,
                atendido=atendido,
                max_faltas_permitidas=max_faltas,
                saldo_faltas_restantes=saldo,
                excedente_faltas=excedente,
                regra_legal=regra_legal,
            )
        )

    atende_60 = atendimentos["piso_60"]
    atende_75 = atendimentos["piso_75"]
    atende_80 = atendimentos["piso_80"]

    perfil_em = (
        entrada.etapa in ("medio", "eja_medio", "tecnico_integrado") or entrada.recebe_pe_de_meia
    )
    zona_critica = atende_75 and (not atende_80) and perfil_em

    if entrada.etapa == "pre_escola" and not entrada.recebe_pe_de_meia:
        situacao_geral: Literal[
            "regular_todos_pisos",
            "atencao_zona_critica_pe_de_meia",
            "atende_pre_escola_60",
            "risco_reprovacao_ldb",
        ] = "atende_pre_escola_60" if atende_60 else "risco_reprovacao_ldb"
    elif not atende_75:
        situacao_geral = "risco_reprovacao_ldb"
    elif zona_critica:
        situacao_geral = "atencao_zona_critica_pe_de_meia"
    else:
        situacao_geral = "regular_todos_pisos"

    alertas: list[str] = []
    if params.meta.provisional and params.meta.nota_provisoria:
        alertas.append(
            f"Parâmetros provisórios ({entrada.competencia}): {params.meta.nota_provisoria}"
        )

    if entrada.faltas_amparadas_lei > faltas_brutas:
        alertas.append(
            "As faltas amparadas informadas superaram as faltas acumuladas; o cálculo considerou "
            "zero faltas computáveis."
        )
    if amparadas > Decimal("0"):
        alertas.append(
            f"{amparadas} {entrada.unidade} com amparo legal (DL 1.044/1969, Lei 6.202/1975 ou "
            "Lei 13.796/2019) foram descontadas da apuração por não gerarem reprovação por falta."
        )

    if zona_critica:
        alertas.append(
            f"ZONA CRÍTICA PÉ-DE-MEIA (75%-79,9%): com {freq_pct}%, você atende ao mínimo escolar "
            f"da LDB (75%), MAS fica abaixo dos 80% exigidos e perde a parcela mensal de "
            f"{format_brl(b.pe_de_meia_parcela_frequencia_mensal)} no Pé-de-Meia do mês apurado."
        )
    if perfil_em or entrada.recebe_pe_de_meia:
        alertas.append(
            "Calendário Pé-de-Meia (Portaria MEC nº 169/2026, ensino médio regular; EJA tem "
            "cadência semestral): 9ª parcela 21-28/12/2026, 10ª parcela 25/01-01/02/2027 e "
            "Conclusão (R$ 1.000,00) + ENEM (R$ 200,00 para concluintes do 3º ano) em "
            "22/02-01/03/2027 (saque da conclusão após finalizar o 3º ano)."
        )

    if entrada.etapa != "pre_escola" and not atende_75:
        p75 = pisos[1]
        alertas.append(
            f"Abaixo do mínimo de 75% da LDB (excedeu {p75.excedente_faltas} {entrada.unidade}). "
            "Procure a coordenação imediatamente para conferir lançamentos, justificativas legais "
            "e busca ativa/compensação de ausências previstas no regimento."
        )
    elif entrada.etapa == "pre_escola" and not atende_60:
        alertas.append(
            "Na Educação Infantil (4 e 5 anos), a LDB art. 31, IV e o Bolsa Família exigem "
            "frequência mínima de 60%. Verifique imediatamente os registros junto à escola."
        )

    if entrada.participa_partiu_if and not atende_75:
        alertas.append(
            "Programa Partiu IF: é exigida frequência mensal mínima de 75% para recebimento da "
            "ajuda de custo de R$ 200,00."
        )

    if entrada.recebe_bolsa_familia:
        piso_pbf = (
            "60% (4 a 5 anos)"
            if (entrada.idade_estudante is not None and 4 <= entrada.idade_estudante <= 5)
            else "75% (6 a 17 anos)"
        )
        alertas.append(
            f"Condicionalidade Bolsa Família ({piso_pbf}): mantenha justificativas arquivadas na "
            "secretaria escolar e no CRAS quando houver faltas médicas/legais."
        )

    return FrequenciaResult(
        competencia=entrada.competencia,
        etapa=entrada.etapa,
        unidade=entrada.unidade,
        total_previsto=total,
        faltas_brutas=faltas_brutas,
        faltas_amparadas_lei=amparadas,
        faltas_computaveis=faltas_comp,
        presencas_computaveis=presencas,
        frequencia_atual_pct=freq_pct,
        atende_60=atende_60,
        atende_75=atende_75,
        atende_80=atende_80,
        zona_critica_pe_de_meia=zona_critica,
        situacao_geral=situacao_geral,
        pisos=pisos,
        alertas=alertas,
        citacoes_legais=[
            LegalCitation(
                norma="LDB - Lei nº 9.394/1996",
                dispositivo="art. 24, VI e art. 31, IV",
                url_oficial="https://www.planalto.gov.br/ccivil_03/leis/l9394.htm",
                resumo=(
                    "Fixa frequência mínima de 60% na pré-escola e 75% do total de horas letivas "
                    "para aprovação no Ensino Fundamental e Médio."
                ),
            ),
            LegalCitation(
                norma="Lei nº 14.818/2024 e Portaria MEC nº 169/2026 (Pé-de-Meia)",
                dispositivo="Condicionalidade de frequência mensal",
                url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2024/lei/l14818.htm",
                resumo=(
                    "Exige frequência mínima mensal de 80% das horas ofertadas para liberação da "
                    "parcela mensal de incentivo-frequência."
                ),
            ),
        ],
        cross_links=[
            CrossLink(
                projeto="vstiago/direitos-br",
                ferramenta="Pé-de-Meia & Bolsa Família",
                descricao=(
                    "Verifique critérios socioeconômicos (CadÚnico <= 0,5 SM) e calendário de "
                    "pagamentos do Pé-de-Meia e Bolsa Família."
                ),
                url="https://github.com/vstiago/direitos-br",
            )
        ],
        passos=[
            ActionStep(
                ordem=1,
                canal="Secretaria da escola",
                acao=(
                    "Conferir o espelho de faltas por disciplina/dia e protocolar atestados ou "
                    "declarações de afastamento legal quando aplicáveis."
                ),
            ),
            ActionStep(
                ordem=2,
                canal="App Jornada do Estudante (MEC) / Portal Cidadão",
                acao=(
                    "Acompanhar a apuração mensal de 80% consolidada pela rede de ensino antes do "
                    "fechamento mensal do Pé-de-Meia."
                ),
                url_oficial="https://www.gov.br/mec/pt-br/pe-de-meia",
            ),
        ],
        aviso_legal=AVISO_LEGAL_BASICA,
    )


def verificar_afastamento_legal(entrada: AfastamentoLegalInput) -> AfastamentoLegalResult:
    """Analisa requisitos, prazos e blindagem de dados de afastamentos amparados por lei."""
    params = load_params(entrada.competencia)
    b = params.basica
    alertas: list[str] = []

    if entrada.motivo == "gestante":
        mes = entrada.mes_gestacao
        desde_8_mes = mes is None or mes >= b.gestante_mes_inicio_direito
        if desde_8_mes:
            requisitos = [
                "Requerimento formal à direção/secretaria da escola solicitando regime de "
                "exercícios domiciliares (Lei nº 6.202/1975).",
                "Atestado médico informando o período de afastamento (a partir do 8º mês), sem "
                "exposição desnecessária de dados clínicos sensíveis.",
            ]
            prazos = [
                f"Duração legal padrão: {b.gestante_meses_exercicios_domiciliares} meses a partir "
                f"do {b.gestante_mes_inicio_direito}º mês de gestação.",
                "Em casos excepcionais devidamente comprovados por atestado médico, o período de "
                "repouso antes e depois do parto pode ser ampliado.",
                "Assegurado o direito à prestação dos exames finais em data/formato compatível.",
            ]
            if not entrada.possui_atestado_ou_declaracao:
                alertas.append(
                    "Solicite atestado médico simples ao pré-natal para formalizar a concessão do "
                    "regime de exercícios domiciliares."
                )
        else:
            requisitos = [
                "Antes do 8º mês, o afastamento por intercorrência médica exige atestado para "
                "regime de exercícios domiciliares pelo Decreto-Lei nº 1.044/1969.",
                f"A licença automática de {b.gestante_meses_exercicios_domiciliares} meses pela "
                f"Lei nº 6.202/1975 inicia-se no {b.gestante_mes_inicio_direito}º mês.",
            ]
            prazos = [
                "Protocole imediatamente na secretaria assim que obtiver atestado médico de "
                "repouso (DL 1.044/1969) e renove/converta para a Lei 6.202/1975 no 8º mês."
            ]
            alertas.append(
                f"Gestação no {mes}º mês: antes do {b.gestante_mes_inicio_direito}º mês, utilize o "
                "Decreto-Lei nº 1.044/1969 caso haja recomendação médica de repouso."
            )

        citacoes = [
            LegalCitation(
                norma="Lei nº 6.202/1975",
                dispositivo="art. 1º e parágrafo único",
                url_oficial="https://www.planalto.gov.br/ccivil_03/leis/1970-1979/l6202.htm",
                resumo=(
                    "Assegura à estudante gestante, a partir do 8º mês e durante 3 meses, "
                    "assistência pelo regime de exercícios domiciliares e direito aos exames."
                ),
            ),
            LegalCitation(
                norma="Decreto-Lei nº 1.044/1969",
                dispositivo="arts. 1º a 4º",
                url_oficial="https://www.planalto.gov.br/ccivil_03/decreto-lei/del1044.htm",
                resumo="Regime de exercícios domiciliares para incapacidade física temporária.",
            ),
        ]
        duracao: int | None = b.gestante_meses_exercicios_domiciliares

    elif entrada.motivo == "guarda_religiosa":
        requisitos = [
            "Requerimento prévio e formal de prestação alternativa entregue à secretaria escolar "
            "por motivo de consciência ou crença religiosa (Lei nº 13.796/2019).",
            "Indicação do dia/horário protegido pela guarda religiosa (sem exigir comprovação "
            "invasiva nem cobrança de taxa adicional).",
        ]
        prazos = [
            "O requerimento deve ser protocolado com antecedência razoável em relação à prova ou "
            "ao início das aulas no turno afetado.",
            "A escola deve oferecer gratuitamente prova ou aula de reposição em data alternativa "
            "ou trabalho escrito/modalidade equivalente em substituição à ausência.",
        ]
        if not entrada.possui_atestado_ou_declaracao:
            alertas.append(
                "Entregue solicitação formal assinada (pelo responsável, se menor de 18 anos) "
                "requerendo a prestação alternativa prevista na LDB art. 7º-A."
            )
        citacoes = [
            LegalCitation(
                norma="Lei nº 13.796/2019 (inclui art. 7º-A na LDB)",
                dispositivo="art. 7º-A, caput e §§ 1º a 4º",
                url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2019/lei/l13796.htm",
                resumo=(
                    "Garante ausência justificada por escusa de consciência religiosa a aulas e "
                    "provas mediante prestação alternativa gratuita e sem ônus ao estudante."
                ),
            )
        ]
        duracao = None

    else:
        requisitos = [
            "Laudo ou atestado médico atestando incapacidade física temporária para frequência às "
            "aulas presenciais e compatibilidade com manutenção do aprendizado no domicílio.",
            "Não é obrigatório expor o código CID no protocolo escolar quando houver sigilo "
            "médico; basta a indicação clínica de afastamento e período.",
        ]
        prazos = [
            "Protocole na secretaria escolar logo no início do afastamento (ou por terceiro / "
            "canal digital da escola).",
            "A escola deve entregar roteiro de exercícios domiciliares e manter o acompanhamento "
            "sem computar faltas punitivas no período deferido.",
        ]
        if not entrada.possui_atestado_ou_declaracao:
            alertas.append(
                "Sem atestado médico indicando o período necessário, a escola pode registrar falta "
                "comum. Peça o documento sem necessidade de CID público."
            )
        citacoes = [
            LegalCitation(
                norma="Decreto-Lei nº 1.044/1969",
                dispositivo="arts. 1º, 2º e 3º",
                url_oficial="https://www.planalto.gov.br/ccivil_03/decreto-lei/del1044.htm",
                resumo=(
                    "Concede tratamento excepcional mediante exercícios domiciliares a alunos "
                    "portadores de afecções que impossibilitem a frequência física temporária."
                ),
            )
        ]
        duracao = None

    alertas.append(
        "Privacidade LGPD: escolas não podem exigir publicação ou digitação aberta de diagnóstico "
        "clínico (CID) em formulários sem tratamento médico sigiloso."
    )

    return AfastamentoLegalResult(
        competencia=entrada.competencia,
        motivo=entrada.motivo,
        amparado_regime_especial=True,
        exige_cid_no_atestado=False,
        duracao_padrao_meses=duracao,
        direito_provas_ou_atividades_alternativas=True,
        cobrar_taxa_segunda_chamada_proibido=True,
        requisitos_documentais=requisitos,
        prazos_e_procedimentos=prazos,
        alertas=alertas,
        citacoes_legais=citacoes,
        passos=[
            ActionStep(
                ordem=1,
                canal="Secretaria Escolar / Coordenação Pedagógica",
                acao="Protocolar pedido por escrito e solicitar número de protocolo sem ônus.",
                documentos_sugeridos=requisitos,
            ),
            ActionStep(
                ordem=2,
                canal="Ouvidoria da Rede de Ensino / Conselho Tutelar",
                acao=(
                    "Em caso de recusa injustificada ou cobrança de taxa de 2ª chamada, acionar a "
                    "Diretoria de Ensino/SME ou Conselho Tutelar."
                ),
            ),
        ],
        aviso_legal=AVISO_LEGAL_BASICA,
    )


def conferir_carga_novo_ensino_medio(entrada: NovoEnsinoMedioInput) -> NovoEnsinoMedioResult:
    """Confere conformidade de carga horária do Novo Ensino Médio (Lei nº 14.945/2024)."""
    params = load_params(entrada.competencia)
    b = params.basica

    total_ofertado = entrada.horas_fgb_ofertadas + entrada.horas_itinerario_ou_tecnico_ofertadas
    alertas: list[str] = []

    if entrada.modalidade == "regular":
        fgb_min = b.nem_regular_fgb_horas
        itinerario_min = b.nem_regular_itinerario_horas
        total_min = b.nem_regular_total_horas
        regra_aplicada = (
            f"Ensino Médio Regular: mínimo de {fgb_min}h de Formação Geral Básica + "
            f"{itinerario_min}h de Itinerários Formativos (total mínimo {total_min}h)."
        )
        articulacao_300h = False
    else:
        cnct = entrada.curso_tecnico_cnct_horas
        if cnct is not None and cnct >= b.nem_tecnico_cnct_horas_corte_1800:
            fgb_min = b.nem_tecnico_fgb_minimo_cnct_horas
            articulacao_300h = True
            tec_min = cnct
            total_min = max(b.nem_tecnico_total_minimo_horas, fgb_min + tec_min)
            itinerario_min = max(tec_min, total_min - fgb_min)
            regra_aplicada = (
                f"Técnico Integrado ao Médio com curso CNCT de {cnct}h: FGB admitida a partir de "
                f"{fgb_min}h (com 300h articuladas à formação técnica) e total mínimo de "
                f"{total_min}h nos 3 anos."
            )
        else:
            fgb_min = b.nem_tecnico_fgb_padrao_horas
            articulacao_300h = False
            tec_min = cnct if cnct is not None else 900
            total_min = max(b.nem_tecnico_total_minimo_horas, fgb_min + tec_min)
            itinerario_min = max(tec_min, total_min - fgb_min)
            regra_aplicada = (
                f"Técnico Integrado / Concomitante (regra padrão): mínimo de {fgb_min}h de FGB "
                f"+ formação técnica/itinerários totalizando ao menos {total_min}h."
            )

    atende_fgb = entrada.horas_fgb_ofertadas >= fgb_min
    atende_it = entrada.horas_itinerario_ou_tecnico_ofertadas >= itinerario_min
    atende_total = total_ofertado >= total_min
    conforme = atende_fgb and atende_it and atende_total

    deficit_fgb = max(0, fgb_min - entrada.horas_fgb_ofertadas)
    deficit_total = max(0, total_min - total_ofertado)

    if not atende_fgb:
        alertas.append(
            f"Déficit de {deficit_fgb}h na Formação Geral Básica em relação ao piso legal de "
            f"{fgb_min}h da Lei nº 14.945/2024."
        )
    if not atende_it:
        falta_it = itinerario_min - entrada.horas_itinerario_ou_tecnico_ofertadas
        alertas.append(
            f"Faltam {falta_it}h na carga de itinerários formativos / habilitação técnica "
            f"(mínimo de referência: {itinerario_min}h)."
        )
    if not atende_total:
        alertas.append(
            f"Carga horária total ofertada ({total_ofertado}h) está {deficit_total}h abaixo do "
            f"mínimo legal de {total_min}h nos 3 anos."
        )
    if entrada.modalidade == "tecnico_integrado" and not articulacao_300h:
        alertas.append(
            "Para reduzir a FGB para 1.800h no Técnico Integrado, a Lei nº 14.945/2024 exige "
            "articulação com curso técnico do CNCT >= 800h (com até 300h integradas)."
        )

    return NovoEnsinoMedioResult(
        competencia=entrada.competencia,
        modalidade=entrada.modalidade,
        regra_aplicada=regra_aplicada,
        fgb_minima_exigida=fgb_min,
        itinerario_ou_tecnico_minimo=itinerario_min,
        total_minimo_exigido=total_min,
        total_ofertado=total_ofertado,
        atende_fgb=atende_fgb,
        atende_itinerario_ou_tecnico=atende_it,
        atende_total=atende_total,
        conforme_lei_14945=conforme,
        deficit_fgb_horas=deficit_fgb,
        deficit_total_horas=deficit_total,
        regra_articulacao_300h_aplicavel=articulacao_300h,
        alertas=alertas,
        citacoes_legais=[
            LegalCitation(
                norma="Lei nº 14.945/2024 (Novo Ensino Médio, altera LDB)",
                dispositivo="LDB arts. 24, 35-A e 36-B",
                url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2024/lei/l14945.htm",
                resumo=(
                    "Recomposição da FGB para 2.400h + 600h de itinerários no EM regular e regra "
                    "de 2.100h ou 1.800h (com técnico CNCT >= 800h) na formação técnica."
                ),
            )
        ],
        passos=[
            ActionStep(
                ordem=1,
                canal="Secretaria Escolar / Coordenação Pedagógica",
                acao=(
                    "Solicitar a matriz curricular completa com separação entre horas de FGB e "
                    "horas de itinerário/técnico em caso de transferência ou aproveitamento."
                ),
            )
        ],
        aviso_legal=AVISO_LEGAL_BASICA,
    )


__all__ = [
    "AfastamentoLegalInput",
    "AfastamentoLegalResult",
    "EtapaFrequencia",
    "FrequenciaInput",
    "FrequenciaResult",
    "ModalidadeNem",
    "MotivoAfastamento",
    "NovoEnsinoMedioInput",
    "NovoEnsinoMedioResult",
    "PisoFrequenciaItem",
    "avaliar_frequencia_multi_regra",
    "conferir_carga_novo_ensino_medio",
    "verificar_afastamento_legal",
]
