"""Consultor de Meia-Entrada Estudantil (Lei nº 12.933/2013), ID Jovem e Passe Livre local."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import (
    AVISO_LEGAL_TRABALHO,
    ActionStep,
    CrossLink,
    LegalCitation,
)
from estudante_br.core.money import format_brl
from estudante_br.core.params import (
    PasseLivreEstado,
    load_params,
    load_passe_livre_guia,
    teto_em_sm,
)
from estudante_br.core.zero_pii import StrictZeroPIIModel

NivelEnsinoMeiaEntrada = Literal[
    "infantil",
    "fundamental",
    "medio",
    "tecnico",
    "graduacao",
    "pos_graduacao",
    "curso_livre_ou_idiomas",
    "pre_vestibular_isolado",
    "nao_estudante",
]

_NIVEIS_REGULARES_LDB: frozenset[str] = frozenset(
    {
        "infantil",
        "fundamental",
        "medio",
        "tecnico",
        "graduacao",
        "pos_graduacao",
    }
)


class MeiaEntradaInput(StrictZeroPIIModel):
    """Entrada anônima para consulta de meia-entrada (CIE/DNE), ID Jovem e Passe Livre."""

    nivel_ensino: NivelEnsinoMeiaEntrada = Field(
        description="Nível educacional ou tipo de curso em que está matriculado."
    )
    modalidade_ensino: Literal["presencial", "ead", "nao_aplicavel"] = Field(
        default="presencial",
        description="Modalidade do curso (EaD também garante CIE/DNE nos níveis da LDB).",
    )
    matricula_ativa: bool = Field(
        default=True,
        description="Possui vínculo/matrícula ativa no período letivo.",
    )
    idade: int = Field(
        ge=0,
        le=120,
        description="Idade para verificação complementar de elegibilidade à ID Jovem (15 a 29).",
    )
    cadunico_ativo: bool = Field(
        default=False,
        description="Inscrição ativa e atualizada no CadÚnico (<= 24 meses).",
    )
    renda_familiar_total_mensal: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        description="Renda familiar bruta MENSAL TOTAL (critério ID Jovem: <= 2 salários mínimos).",
    )
    pcd: bool = Field(
        default=False,
        description="Pessoa com Deficiência (tem direito próprio à meia-entrada + acompanhante).",
    )
    uf: str | None = Field(
        default=None,
        min_length=2,
        max_length=2,
        description="Sigla da UF (ex.: SP, RJ, DF, MG) para orientação local de Passe Livre.",
    )
    data_referencia: date | None = Field(
        default=None,
        description="Data opcional de emissão/consulta para cálculo do vencimento da CIE (31/03).",
    )
    competencia: str = Field(
        default="2026-12",
        description="Competência normativa de referência (YYYY-MM).",
    )


class MeiaEntradaResult(BaseModel):
    """Resultado determinístico sobre CIE/DNE, ID Jovem e Passe Livre local."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    parametros_provisorios: bool
    direito_meia_entrada_estudante: bool
    direito_meia_entrada_id_jovem: bool
    direito_meia_entrada_pcd: bool
    elegivel_meia_entrada_geral: bool
    cota_ingressos_percentual: Decimal
    validade_cie_dne: date | None
    direito_transporte_interestadual_id_jovem: bool
    passe_livre_local: PasseLivreEstado | None
    nota_passe_livre_competencia_local: str
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    cross_links: list[CrossLink]
    aviso_legal: str


def consultar_meia_entrada_e_passe_livre(entrada: MeiaEntradaInput) -> MeiaEntradaResult:
    """Verifica meia-entrada estudantil (CIE/DNE), ID Jovem e orientação estadual/municipal."""
    params = load_params(entrada.competencia)
    guia = load_passe_livre_guia()
    me = params.meia_entrada

    direito_estudante = entrada.matricula_ativa and entrada.nivel_ensino in _NIVEIS_REGULARES_LDB

    teto_id_jovem = teto_em_sm(params, me.id_jovem_teto_renda_familiar_sm)
    elegivel_id_jovem = (
        me.id_jovem_idade_minima <= entrada.idade <= me.id_jovem_idade_maxima
        and entrada.cadunico_ativo
        and entrada.renda_familiar_total_mensal is not None
        and entrada.renda_familiar_total_mensal <= teto_id_jovem
    )

    direito_pcd = entrada.pcd
    elegivel_geral = direito_estudante or elegivel_id_jovem or direito_pcd

    validade_cie: date | None = None
    if direito_estudante:
        ref_year = (
            entrada.data_referencia.year
            if entrada.data_referencia is not None
            else params.meta.vigencia_inicio.year
        )
        validade_cie = date(ref_year + 1, me.cie_validade_mes, me.cie_validade_dia)

    passe_livre_local = guia.por_uf(entrada.uf) if entrada.uf is not None else None
    nota_passe_livre = (
        "Não existe lei federal unificada de Passe Livre Estudantil no transporte coletivo urbano "
        "ou intermunicipal metropolitano; cada Estado, Distrito Federal e Município define regras, "
        "faixas de renda e cotas próprias."
    )

    alertas: list[str] = []
    if params.meta.provisional and params.meta.nota_provisoria:
        alertas.append(
            f"Parâmetros provisórios ({entrada.competencia}): {params.meta.nota_provisoria}"
        )

    if entrada.nivel_ensino in {"curso_livre_ou_idiomas", "pre_vestibular_isolado"}:
        alertas.append(
            "Cursos livres, idiomas e pré-vestibulares isolados NÃO dão direito à Carteira de "
            "Identificação Estudantil (CIE/DNE) nem à meia-entrada da Lei nº 12.933/2013."
        )
    if direito_estudante and entrada.modalidade_ensino == "ead":
        alertas.append(
            "Estudantes de cursos regulares na modalidade EaD (técnico, graduação ou "
            "pós-graduação) têm o mesmo direito à CIE/DNE e meia-entrada em eventos presenciais "
            "que os de ensino presencial."
        )
    if elegivel_id_jovem:
        alertas.append(
            "Com a ID Jovem, você também tem isenção da taxa de emissão da CIE/DNE e direito a "
            "2 vagas gratuitas + 2 vagas com 50% de desconto no transporte interestadual "
            "convencional (Decreto nº 8.537/2015; taxas de embarque/pedágio cobradas à parte)."
        )
    elif (
        me.id_jovem_idade_minima <= entrada.idade <= me.id_jovem_idade_maxima
        and not entrada.cadunico_ativo
    ):
        alertas.append(
            "Jovens de 15 a 29 anos com renda familiar total <= 2 SM ("
            f"{format_brl(teto_id_jovem)}) podem obter a ID Jovem gratuita ao cadastrar ou "
            "atualizar a família no CadÚnico."
        )
    if entrada.uf is not None and passe_livre_local is None:
        alertas.append(
            f"A UF '{entrada.uf.upper()}' não está detalhada no guia resumido; consulte a "
            "secretaria municipal de transportes ou órgão estadual de mobilidade local."
        )

    citacoes = [
        LegalCitation(
            norma="Lei nº 12.933/2013",
            dispositivo="art. 1º, caput e §§ 2º, 6º, 8º, 9º e 10",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2013/lei/l12933.htm",
            resumo=(
                "Garante meia-entrada (50%) em 40% dos ingressos para estudantes do ensino regular "
                "(Título V da LDB) com CIE/DNE válida até 31/03 do ano subsequente, PcD e "
                "acompanhante, e jovens de baixa renda."
            ),
        ),
        LegalCitation(
            norma="Decreto nº 8.537/2015 e Resolução ANTT nº 5.063/2016",
            dispositivo="arts. 5º e 13 a 21 do Decreto; Estatuto da Juventude (Lei 12.852/2013)",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2015/decreto/d8537.htm",
            resumo=(
                "Regulamenta a ID Jovem (15-29 anos, CadÚnico, renda familiar total <= 2 SM) para "
                "meia-entrada e passagens interestaduais gratuitas/com desconto."
            ),
        ),
    ]

    passos = [
        ActionStep(
            ordem=1,
            canal="Entidade Estudantil Credenciada (CIE / DNE) ou App ID Jovem",
            acao=(
                "Solicitar a CIE/DNE (com comprovante de matrícula) ou emitir a ID Jovem gratuita "
                "pelo aplicativo oficial caso atenda aos requisitos do CadÚnico."
            ),
            url_oficial="https://idjovem.juventude.gov.br/",
        ),
    ]
    if passe_livre_local is not None:
        passos.append(
            ActionStep(
                ordem=2,
                canal=passe_livre_local.canal_oficial,
                acao=f"Verificar inscrição no programa local: {passe_livre_local.programa}.",
                url_oficial=passe_livre_local.url_oficial,
            )
        )

    cross_links = [
        CrossLink(
            projeto="direitos-br",
            ferramenta="evaluate_id_jovem / evaluate_onibus_antt",
            descricao="Regras detalhadas de ID Jovem, passagens interestaduais ANTT e prioridades.",
            url="https://vstiago.github.io/direitos-br/",
        )
    ]

    return MeiaEntradaResult(
        competencia=entrada.competencia,
        parametros_provisorios=params.meta.provisional,
        direito_meia_entrada_estudante=direito_estudante,
        direito_meia_entrada_id_jovem=elegivel_id_jovem,
        direito_meia_entrada_pcd=direito_pcd,
        elegivel_meia_entrada_geral=elegivel_geral,
        cota_ingressos_percentual=me.cota_ingressos_percentual,
        validade_cie_dne=validade_cie,
        direito_transporte_interestadual_id_jovem=elegivel_id_jovem,
        passe_livre_local=passe_livre_local,
        nota_passe_livre_competencia_local=nota_passe_livre,
        alertas=alertas,
        citacoes_legais=citacoes,
        passos=passos,
        cross_links=cross_links,
        aviso_legal=AVISO_LEGAL_TRABALHO,
    )


__all__ = [
    "MeiaEntradaInput",
    "MeiaEntradaResult",
    "NivelEnsinoMeiaEntrada",
    "consultar_meia_entrada_e_passe_livre",
]
