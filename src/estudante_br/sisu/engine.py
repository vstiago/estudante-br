"""Motor determinístico do SISU Multi-ENEM (edições 2024, 2025 e 2026) sobre catálogo offline."""

from __future__ import annotations

import unicodedata
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from estudante_br.core.citations import (
    AVISO_LEGAL_ACESSO,
    ActionStep,
    CrossLink,
    LegalCitation,
)
from estudante_br.core.params import load_params
from estudante_br.core.snapshot import load_sisu_catalog
from estudante_br.core.zero_pii import StrictZeroPIIModel
from estudante_br.sisu.cotas import CotasInput, CotasResult, classificar_cotas_sisu

_SCORE_QUANT = Decimal("0.01")
_HUNDRED = Decimal("100")
_FIVE = Decimal("5")

_CRITERIO_DESEMPATE_ORDEM: list[str] = [
    "redacao",
    "linguagens",
    "matematica",
    "natureza",
    "humanas",
]


def _fold_text(value: str) -> str:
    """Remove acentos e normaliza espaços/caixa alta para filtros textuais."""
    cleaned = " ".join(value.strip().upper().split())
    nfkd = unicodedata.normalize("NFKD", cleaned)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _q2(value: Decimal) -> Decimal:
    return value.quantize(_SCORE_QUANT, rounding=ROUND_HALF_UP)


def _dec(value: float | int | str) -> Decimal:
    return Decimal(str(value))


class NotasEnemEdicao(StrictZeroPIIModel):
    """Notas de uma edição específica do ENEM elegível para o SISU Multi-ENEM."""

    ano: Literal[2024, 2025, 2026] = Field(description="Ano de aplicação do ENEM.")
    linguagens: Decimal = Field(
        ge=Decimal("0"),
        le=Decimal("1000"),
        description="Nota de Linguagens, Códigos e suas Tecnologias.",
    )
    humanas: Decimal = Field(
        ge=Decimal("0"),
        le=Decimal("1000"),
        description="Nota de Ciências Humanas e suas Tecnologias.",
    )
    natureza: Decimal = Field(
        ge=Decimal("0"),
        le=Decimal("1000"),
        description="Nota de Ciências da Natureza e suas Tecnologias.",
    )
    matematica: Decimal = Field(
        ge=Decimal("0"),
        le=Decimal("1000"),
        description="Nota de Matemática e suas Tecnologias.",
    )
    redacao: Decimal = Field(
        ge=Decimal("0"),
        le=Decimal("1000"),
        description="Nota da Redação (nota 0 desclassifica a edição no SISU).",
    )
    treineiro: bool = Field(
        default=False,
        description="Indica se participou como treineiro (vedado pelo edital do SISU).",
    )


class SisuSimulacaoInput(StrictZeroPIIModel):
    """Entrada anônima para simulação Multi-ENEM no catálogo compacto do SISU."""

    edicoes_enem: list[NotasEnemEdicao] = Field(
        min_length=1,
        max_length=3,
        description="Notas das últimas edições do ENEM (até 3 edições: 2024, 2025 e 2026).",
    )
    curso_busca: str | None = Field(
        default=None,
        max_length=120,
        description="Filtro textual no nome do curso (insensível a acentos).",
    )
    uf: str | None = Field(
        default=None,
        min_length=2,
        max_length=2,
        description="Sigla UF do campus (ex.: SP, MG, BA).",
    )
    municipio_busca: str | None = Field(
        default=None,
        max_length=120,
        description="Filtro textual no nome do município do campus.",
    )
    ies_busca: str | None = Field(
        default=None,
        max_length=120,
        description="Filtro textual na sigla ou nome da IES.",
    )
    grau: (
        Literal[
            "Bacharelado",
            "Licenciatura",
            "Tecnológico",
            "Área Básica de Ingresso (ABI)",
        ]
        | None
    ) = Field(
        default=None,
        description="Grau acadêmico desejado.",
    )
    turno: Literal["Matutino", "Vespertino", "Noturno", "Integral", "EaD"] | None = Field(
        default=None,
        description="Turno de oferta desejado.",
    )
    perfil_cotas: CotasInput | None = Field(
        default=None,
        description="Perfil socioeconômico anônimo para classificar cotas e cascata.",
    )
    modalidade_codigo: str | None = Field(
        default=None,
        max_length=16,
        description="Código explícito de cota (ex.: LB_PPI, LI_EP, AC), se não usar perfil_cotas.",
    )
    aplicar_bonus_regional: bool = Field(
        default=False,
        description="Simula bônus regional na Ampla Concorrência quando previsto pela IES.",
    )
    somente_elegiveis: bool = Field(
        default=False,
        description="Quando True, oculta ofertas em que nenhuma edição atinge as notas mínimas.",
    )
    ocultar_alerta_regularidade: bool = Field(
        default=False,
        description=(
            "Quando True, oculta ofertas com conceito SINAES/INEP 1 ou 2 (alerta de "
            "regularidade); cursos Sem Conceito (SC) ou novos continuam visíveis."
        ),
    )
    limite: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Quantidade máxima de ofertas retornadas.",
    )
    competencia: str = Field(
        default="2026-12",
        description="Competência normativa de referência (YYYY-MM).",
    )

    @model_validator(mode="after")
    def _validate_edicoes_e_filtros(self) -> SisuSimulacaoInput:
        anos = [ed.ano for ed in self.edicoes_enem]
        if len(anos) != len(set(anos)):
            raise ValueError("Informe no máximo um conjunto de notas por ano de edição do ENEM.")
        if self.uf is not None and (not self.uf.isalpha() or not self.uf.isascii()):
            raise ValueError("A UF deve conter exatamente 2 letras ASCII (ex.: SP, BA).")
        return self


class ModalidadeOfertaAvaliada(BaseModel):
    """Avaliação da nota do estudante em uma modalidade específica da oferta."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    codigo: str
    vagas: int
    bonus_percentual: Decimal
    nota_com_bonus: Decimal | None
    cortes_historicos: dict[str, Decimal]
    ultimo_corte_ano: int | None
    ultimo_corte_nota: Decimal | None
    margem_vs_ultimo_corte: Decimal | None
    situacao_referencia: Literal[
        "acima_do_corte",
        "proximo_ao_corte",
        "abaixo_do_corte",
        "sem_corte_historico",
        "inelegivel_minimo",
    ]


class PeDeMeiaBadge(BaseModel):
    """Elegibilidade preliminar ao Pé-de-Meia Licenciaturas para ofertas de Licenciatura."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    elegivel_por_nota_e_grau: bool
    nota_media_simples_melhor_edicao: Decimal
    nota_corte_programa: int
    valor_mensal_total: Decimal
    valor_saque_mensal: Decimal
    valor_poupanca_mensal: Decimal
    observacao: str


StatusQualidadeEmec = Literal[
    "excelencia",
    "satisfatorio",
    "alerta_regularidade",
    "sem_conceito",
    "nao_avaliado_ciclo",
]


class IndicadoresQualidadeEmec(BaseModel):
    """Indicadores oficiais INEP/e-MEC (ENADE/Enamed, CPC e IGC) sem penalizar SC/novos."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    igc_faixa: int | Literal["SC"] | None = None
    igc_continuo: Decimal | None = None
    igc_ano: int | None = None
    cpc_faixa: int | Literal["SC"] | None = None
    cpc_continuo: Decimal | None = None
    cpc_ano: int | None = None
    enade_faixa: int | Literal["SC"] | None = None
    enade_ano: int | None = None
    enamed: bool = False
    status_qualidade: StatusQualidadeEmec
    alerta_regularidade: str | None = None
    observacao: str


class ResultadoOfertaSisu(BaseModel):
    """Resultado detalhado de uma oferta de curso para as notas Multi-ENEM informadas."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    co_ies: int
    co_curso: int
    ies_sigla: str
    ies_nome: str
    curso: str
    campus: str
    municipio: str
    uf: str
    grau: str
    turno: str
    pesos: dict[str, Decimal]
    minimos: dict[str, Decimal]
    melhor_edicao_ano: int
    nota_ponderada_sem_bonus: Decimal
    media_simples_edicao: Decimal
    comparativo_por_edicao: dict[str, Decimal]
    elegivel_minimos: bool
    motivos_inelegibilidade: list[str]
    vetor_desempate_oficial: list[Decimal]
    criterio_desempate_ordem: list[str]
    modalidades_avaliadas: list[ModalidadeOfertaAvaliada]
    melhor_margem_corte: Decimal | None
    bonus_regional_disponivel_percentual: Decimal
    alerta_bonus_regional: str | None
    pe_de_meia_licenciaturas: PeDeMeiaBadge | None
    qualidade_emec: IndicadoresQualidadeEmec | None = None
    documentacao_ies: list[str] = Field(default_factory=list)
    url_documentacao_ies: str | None = None


class SisuSimulacaoResult(BaseModel):
    """Resultado completo e determinístico da simulação Multi-ENEM no SISU."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    parametros_provisorios: bool
    catalogo_origem: str
    catalogo_sha256: str
    catalogo_edicoes_corte: list[int]
    edicoes_validas: list[int]
    edicoes_descartadas: dict[str, str]
    classificacao_cotas: CotasResult | None
    modalidades_consideradas: list[str]
    total_ofertas_filtradas: int
    ofertas: list[ResultadoOfertaSisu]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    cross_links: list[CrossLink]
    aviso_legal: str


def _avaliar_minimos_edicao(
    ed: NotasEnemEdicao,
    nota_ponderada: Decimal,
    minimos: list[Decimal],
) -> tuple[bool, list[str]]:
    motivos: list[str] = []
    checks = [
        ("Ciências da Natureza", ed.natureza, minimos[0]),
        ("Ciências Humanas", ed.humanas, minimos[1]),
        ("Linguagens", ed.linguagens, minimos[2]),
        ("Matemática", ed.matematica, minimos[3]),
        ("Redação", ed.redacao, minimos[4]),
        ("Média Geral Mínima", nota_ponderada, minimos[5]),
    ]
    for label, obtida, minimo in checks:
        if minimo > Decimal("0") and obtida < minimo:
            motivos.append(f"{label} abaixo do mínimo ({obtida:.2f} < {minimo:.2f}).")
    return len(motivos) == 0, motivos


def _resolve_candidate_modalities(
    entrada: SisuSimulacaoInput,
) -> tuple[CotasResult | None, list[str], str | None]:
    if entrada.perfil_cotas is not None:
        cotas_res = classificar_cotas_sisu(entrada.perfil_cotas)
        mods = list(cotas_res.modalidades_elegiveis_em_cascata)
        ppi = entrada.perfil_cotas.autodeclarado_ppi
        return cotas_res, mods, ppi

    if entrada.modalidade_codigo is not None:
        norm = entrada.modalidade_codigo.strip().upper()
        if not norm:
            return None, ["AC"], None
        mods = ["AC"] if norm == "AC" else ["AC", norm]
        return None, mods, None

    return None, ["AC"], None


def _matches_candidate_modality(
    offer_mod: str,
    candidate_mods: list[str],
    ppi_decl: str | None,
    aplicar_bonus_regional: bool,
) -> bool:
    if offer_mod in candidate_mods:
        return True
    if aplicar_bonus_regional and offer_mod == "B" and "AC" in candidate_mods:
        return True
    # Algumas IES no SISU 2025 desdobraram LB_PPI / LI_PPI em PP e I separados.
    if "LB_PPI" in candidate_mods:
        if offer_mod == "LB_PP" and ppi_decl in {None, "preto", "pardo"}:
            return True
        if offer_mod == "LB_I" and ppi_decl in {None, "indigena"}:
            return True
    if "LI_PPI" in candidate_mods:
        if offer_mod == "LI_PP" and ppi_decl in {None, "preto", "pardo"}:
            return True
        if offer_mod == "LI_I" and ppi_decl in {None, "indigena"}:
            return True
    return False


def _parse_faixa_val(raw: Any) -> int | Literal["SC"] | None:
    if raw is None:
        return None
    if raw == "SC":
        return "SC"
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int) and 1 <= raw <= 5:
        return raw
    return None


def _build_qualidade_emec(
    co_ies: int,
    co_curso: int,
    catalog: dict[str, Any],
) -> IndicadoresQualidadeEmec | None:
    q_meta = catalog.get("qualidade_meta")
    q_ies = catalog.get("qualidade_ies")
    q_cursos = catalog.get("qualidade_cursos")
    if not q_meta and not q_ies and not q_cursos:
        return None

    ies_entry = q_ies.get(str(co_ies)) if isinstance(q_ies, dict) else None
    cur_entry = q_cursos.get(str(co_curso)) if isinstance(q_cursos, dict) else None

    igc_faixa = _parse_faixa_val(ies_entry[0]) if isinstance(ies_entry, list) else None
    igc_cont = (
        _q2(_dec(ies_entry[1]))
        if isinstance(ies_entry, list) and ies_entry[1] is not None
        else None
    )
    igc_ano = (
        int(ies_entry[2]) if isinstance(ies_entry, list) and ies_entry[2] is not None else None
    )

    enade_faixa = _parse_faixa_val(cur_entry[0]) if isinstance(cur_entry, list) else None
    enade_ano = (
        int(cur_entry[1]) if isinstance(cur_entry, list) and cur_entry[1] is not None else None
    )
    cpc_faixa = _parse_faixa_val(cur_entry[2]) if isinstance(cur_entry, list) else None
    cpc_cont = (
        _q2(_dec(cur_entry[3]))
        if isinstance(cur_entry, list) and cur_entry[3] is not None
        else None
    )
    cpc_ano = (
        int(cur_entry[4]) if isinstance(cur_entry, list) and cur_entry[4] is not None else None
    )
    enamed = bool(
        isinstance(cur_entry, list) and len(cur_entry) >= 6 and int(cur_entry[5] or 0) == 1
    )

    status_qualidade: StatusQualidadeEmec
    alerta_reg: str | None = None
    observacao: str

    if (cpc_faixa in (1, 2)) or (enade_faixa in (1, 2)):
        status_qualidade = "alerta_regularidade"
        alerta_reg = (
            "Conceito SINAES/INEP insatisfatório (faixa 1 ou 2): confira a situação de "
            "regularidade e eventuais medidas cautelares no Portal e-MEC antes da matrícula."
        )
        observacao = (
            "Conceito na faixa 1 ou 2 no último ciclo SINAES/INEP; recomenda-se consultar o "
            "histórico completo no Portal e-MEC."
        )
    elif (cpc_faixa in (4, 5)) or (enade_faixa in (4, 5)):
        status_qualidade = "excelencia"
        observacao = "Conceito de excelência (faixa 4 ou 5) no último ciclo SINAES/INEP."
    elif cpc_faixa == 3 or enade_faixa == 3:
        status_qualidade = "satisfatorio"
        observacao = (
            "Conceito satisfatório (faixa 3) dentro dos padrões de qualidade do SINAES/INEP."
        )
    elif cpc_faixa == "SC" or enade_faixa == "SC":
        status_qualidade = "sem_conceito"
        observacao = (
            "Registro Sem Conceito (SC) no INEP (ex.: concluintes insuficientes no ciclo). "
            "SC não equivale a nota baixa e não penaliza o curso."
        )
    else:
        status_qualidade = "nao_avaliado_ciclo"
        observacao = (
            "Curso sem conceito atribuído no ciclo trienal SINAES/INEP consultado (curso novo ou "
            "área fora do ciclo). Não indica nota baixa."
        )

    return IndicadoresQualidadeEmec(
        igc_faixa=igc_faixa,
        igc_continuo=igc_cont,
        igc_ano=igc_ano,
        cpc_faixa=cpc_faixa,
        cpc_continuo=cpc_cont,
        cpc_ano=cpc_ano,
        enade_faixa=enade_faixa,
        enade_ano=enade_ano,
        enamed=enamed,
        status_qualidade=status_qualidade,
        alerta_regularidade=alerta_reg,
        observacao=observacao,
    )


def simular_sisu_com_catalogo(
    entrada: SisuSimulacaoInput,
    catalog: dict[str, Any],
    catalogo_origem: str,
    catalogo_sha256: str,
) -> SisuSimulacaoResult:
    """Executa a simulação Multi-ENEM determinística sobre um dicionário de catálogo carregado."""
    params = load_params(entrada.competencia)
    cotas_res, candidate_mods, ppi_decl = _resolve_candidate_modalities(entrada)

    alertas: list[str] = []
    if params.meta.provisional and params.meta.nota_provisoria:
        alertas.append(
            f"Parâmetros provisórios ({entrada.competencia}): {params.meta.nota_provisoria}"
        )

    edicoes_validas_list: list[NotasEnemEdicao] = []
    edicoes_descartadas: dict[str, str] = {}
    for ed in sorted(entrada.edicoes_enem, key=lambda item: item.ano):
        if ed.treineiro:
            edicoes_descartadas[str(ed.ano)] = (
                "Edição desconsiderada: participante como treineiro não concorre no SISU."
            )
            continue
        if ed.redacao <= Decimal("0"):
            edicoes_descartadas[str(ed.ano)] = (
                "Edição desconsiderada: nota zero na redação elimina a participação na edição."
            )
            continue
        edicoes_validas_list.append(ed)

    if edicoes_descartadas:
        alertas.append(
            "Edições descartadas pelas regras oficiais do MEC: "
            + ", ".join(sorted(edicoes_descartadas.keys()))
            + "."
        )

    edicoes_corte = [int(y) for y in catalog.get("edicoes_corte", [])]
    citacoes = [
        LegalCitation(
            norma="Portaria Normativa MEC nº 21/2012",
            dispositivo="arts. 2º, 19, 20 e 22",
            url_oficial="https://sisu.mec.gov.br/",
            resumo=(
                "Regulamenta o SISU, notas mínimas exigidas pelas IES, ordem de desempate "
                "(Redação, Linguagens, Matemática, Natureza, Humanas) e concorrência."
            ),
        ),
        LegalCitation(
            norma="Editais MEC/SESu nº 86/2026 (adesão IES) e nº 98/2026 (seleção SISU 2027)",
            dispositivo="aproveitamento das 3 últimas edições",
            url_oficial="https://www.gov.br/mec/pt-br/sisu",
            resumo=(
                "Considera automaticamente a melhor média ponderada por opção de curso entre as "
                "três últimas edições do ENEM, excluindo treineiro e redação zerada."
            ),
        ),
        LegalCitation(
            norma="Lei nº 14.723/2023 (Nova Lei de Cotas)",
            dispositivo="arts. 1º e 3º",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14723.htm",
            resumo=(
                "Determina concorrência prioritária na Ampla Concorrência e teto de renda familiar "
                "bruta per capita de 1 salário mínimo para reservas de baixa renda."
            ),
        ),
        LegalCitation(
            norma="Lei nº 10.861/2004 (SINAES / Indicadores INEP-e-MEC)",
            dispositivo="arts. 1º, 5º e 8º",
            url_oficial=(
                "https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/"
                "indicadores-educacionais/indicadores-de-qualidade-da-educacao-superior"
            ),
            resumo=(
                "Regula o Conceito ENADE/Enamed, CPC e IGC em escala de 1 a 5 (ciclos trienais); "
                "SC ou curso novo não equivalem a nota baixa."
            ),
        ),
    ]

    passos = [
        ActionStep(
            ordem=1,
            canal="Portal Único de Acesso ao Ensino Superior (SISU)",
            acao=(
                "Conferir o Termo de Adesão da IES escolhida para validar pesos, notas mínimas e "
                "eventual vigência judicial de bônus regional na edição corrente."
            ),
            documentos_sugeridos=["Conta gov.br", "Boletins individuais do ENEM 2024/2025/2026"],
            url_oficial="https://acessounico.mec.gov.br/sisu",
        ),
        ActionStep(
            ordem=2,
            canal="Sistema de Seleção Unificada (Inscrição)",
            acao=(
                "Escolher até 2 opções de curso (o sistema seleciona automaticamente sua melhor "
                "edição válida do ENEM para cada opção de forma independente)."
            ),
            url_oficial="https://acessounico.mec.gov.br/sisu",
        ),
    ]

    cross_links = [
        CrossLink(
            projeto="estudante-br",
            ferramenta="simular_fies_financeiro / verificar_pnaes_e_acumulo_bolsas",
            descricao=(
                "Compare custos e bolsas de permanência (PNAES, Pé-de-Meia Licenciaturas) ou "
                "financiamento estudantil (FIES / ProUni) antes de fechar sua escolha."
            ),
            url="https://github.com/vstiago/estudante-br",
        ),
        CrossLink(
            projeto="direitos-br",
            ferramenta="calcular_cadunico_elegibilidade",
            descricao=(
                "Se pretende concorrer em cotas de baixa renda ou auxílios de permanência, confira "
                "a elegibilidade completa no CadÚnico."
            ),
            url="https://github.com/vstiago/direitos-br",
        ),
    ]

    if not edicoes_validas_list:
        return SisuSimulacaoResult(
            competencia=entrada.competencia,
            parametros_provisorios=params.meta.provisional,
            catalogo_origem=catalogo_origem,
            catalogo_sha256=catalogo_sha256,
            catalogo_edicoes_corte=edicoes_corte,
            edicoes_validas=[],
            edicoes_descartadas=edicoes_descartadas,
            classificacao_cotas=cotas_res,
            modalidades_consideradas=candidate_mods,
            total_ofertas_filtradas=0,
            ofertas=[],
            alertas=[
                *alertas,
                "Nenhuma edição válida do ENEM restou após aplicar os critérios eliminatórios.",
            ],
            citacoes_legais=citacoes,
            passos=passos,
            cross_links=cross_links,
            aviso_legal=AVISO_LEGAL_ACESSO,
        )

    tables = catalog["tables"]
    t_cursos: list[str] = tables["cursos"]
    t_ies_sigla: list[str] = tables["ies_sigla"]
    t_ies_nome: list[str] = tables["ies_nome"]
    t_campi: list[str] = tables["campi"]
    t_municipios: list[str] = tables["municipios"]
    t_ufs: list[str] = tables["ufs"]
    t_graus: list[str] = tables["graus"]
    t_turnos: list[str] = tables["turnos"]
    t_mods: list[str] = tables["mod_codigos"]

    curso_fold = _fold_text(entrada.curso_busca) if entrada.curso_busca else None
    uf_fold = entrada.uf.strip().upper() if entrada.uf else None
    mun_fold = _fold_text(entrada.municipio_busca) if entrada.municipio_busca else None
    ies_fold = _fold_text(entrada.ies_busca) if entrada.ies_busca else None

    uf_match_indices = {i for i, val in enumerate(t_ufs) if uf_fold and val.upper() == uf_fold}
    curso_match_indices = {
        i for i, val in enumerate(t_cursos) if curso_fold and curso_fold in _fold_text(val)
    }
    mun_match_indices = {
        i for i, val in enumerate(t_municipios) if mun_fold and mun_fold in _fold_text(val)
    }
    ies_match_indices = {
        i
        for i, (sg, nm) in enumerate(zip(t_ies_sigla, t_ies_nome, strict=True))
        if ies_fold and (ies_fold in _fold_text(sg) or ies_fold in _fold_text(nm))
    }
    grau_idx_target = t_graus.index(entrada.grau) if entrada.grau in t_graus else None
    turno_idx_target = t_turnos.index(entrada.turno) if entrada.turno in t_turnos else None

    if (
        (uf_fold is not None and not uf_match_indices)
        or (curso_fold is not None and not curso_match_indices)
        or (mun_fold is not None and not mun_match_indices)
        or (ies_fold is not None and not ies_match_indices)
        or (entrada.grau is not None and grau_idx_target is None)
        or (entrada.turno is not None and turno_idx_target is None)
    ):
        return SisuSimulacaoResult(
            competencia=entrada.competencia,
            parametros_provisorios=params.meta.provisional,
            catalogo_origem=catalogo_origem,
            catalogo_sha256=catalogo_sha256,
            catalogo_edicoes_corte=edicoes_corte,
            edicoes_validas=[ed.ano for ed in edicoes_validas_list],
            edicoes_descartadas=edicoes_descartadas,
            classificacao_cotas=cotas_res,
            modalidades_consideradas=candidate_mods,
            total_ofertas_filtradas=0,
            ofertas=[],
            alertas=[*alertas, "Nenhuma oferta encontrada para os filtros informados."],
            citacoes_legais=citacoes,
            passos=passos,
            cross_links=cross_links,
            aviso_legal=AVISO_LEGAL_ACESSO,
        )

    evaluated: list[ResultadoOfertaSisu] = []
    pm_cfg = params.pe_de_meia_licenciaturas

    for row in catalog["ofertas"]:
        uf_idx = int(row[6])
        if uf_fold is not None and uf_idx not in uf_match_indices:
            continue
        curso_idx = int(row[2])
        if curso_fold is not None and curso_idx not in curso_match_indices:
            continue
        mun_idx = int(row[5])
        if mun_fold is not None and mun_idx not in mun_match_indices:
            continue
        ies_idx = int(row[3])
        if ies_fold is not None and ies_idx not in ies_match_indices:
            continue
        grau_idx = int(row[7])
        if grau_idx_target is not None and grau_idx != grau_idx_target:
            continue
        turno_idx = int(row[8])
        if turno_idx_target is not None and turno_idx != turno_idx_target:
            continue

        co_ies_num = int(row[0])
        co_curso_num = int(row[1])
        qual_emec = _build_qualidade_emec(co_ies_num, co_curso_num, catalog)
        if (
            entrada.ocultar_alerta_regularidade
            and qual_emec is not None
            and qual_emec.status_qualidade == "alerta_regularidade"
        ):
            continue

        pesos_raw = [_dec(x) for x in row[9]]
        minimos_raw = [_dec(x) for x in row[10]]
        soma_pesos = sum(pesos_raw, Decimal("0"))
        if soma_pesos <= Decimal("0"):
            pesos_raw = [Decimal("1")] * 5
            soma_pesos = Decimal("5")

        # Calcula TODAS as edições válidas para escolher a melhor específica para ESTA oferta
        best_tuple: (
            tuple[bool, Decimal, Decimal, Decimal, Decimal, Decimal, Decimal, int] | None
        ) = None
        best_ed: NotasEnemEdicao = edicoes_validas_list[0]
        best_score = Decimal("0.00")
        best_ok = False
        best_motivos: list[str] = []
        comparativo: dict[str, Decimal] = {}

        for ed in edicoes_validas_list:
            weighted_sum = (
                ed.natureza * pesos_raw[0]
                + ed.humanas * pesos_raw[1]
                + ed.linguagens * pesos_raw[2]
                + ed.matematica * pesos_raw[3]
                + ed.redacao * pesos_raw[4]
            )
            nota_ponderada = _q2(weighted_sum / soma_pesos)
            comparativo[str(ed.ano)] = nota_ponderada

            ok_mins, motivos = _avaliar_minimos_edicao(ed, nota_ponderada, minimos_raw)
            tie_tuple = (
                ok_mins,
                nota_ponderada,
                ed.redacao,
                ed.linguagens,
                ed.matematica,
                ed.natureza,
                ed.humanas,
                ed.ano,
            )
            if best_tuple is None or tie_tuple > best_tuple:
                best_tuple = tie_tuple
                best_ed = ed
                best_score = nota_ponderada
                best_ok = ok_mins
                best_motivos = motivos

        if entrada.somente_elegiveis and not best_ok:
            continue

        media_simples = _q2(
            (
                best_ed.natureza
                + best_ed.humanas
                + best_ed.linguagens
                + best_ed.matematica
                + best_ed.redacao
            )
            / _FIVE
        )

        max_bonus = _dec(row[11])
        alerta_bonus: str | None = None
        if max_bonus > Decimal("0"):
            alerta_bonus = (
                f"Esta oferta registrou bônus regional de até {max_bonus:.2f}% na Ampla "
                "Concorrência. Atenção: bônus regional NÃO se acumula com cotas da Lei nº "
                "12.711/2012 e diversas IES tiveram o benefício suspenso por decisão "
                "judicial/STF (ADI 7486)."
            )

        mods_avaliadas: list[ModalidadeOfertaAvaliada] = []
        melhor_margem: Decimal | None = None
        raw_mods: list[list[Any]] = row[12]

        for m_item in raw_mods:
            m_code = t_mods[int(m_item[0])]
            if not _matches_candidate_modality(
                m_code, candidate_mods, ppi_decl, entrada.aplicar_bonus_regional
            ):
                continue

            vagas = int(m_item[1])
            bonus_perc = _dec(m_item[2])
            aplica_bonus_aqui = (
                best_ok
                and entrada.aplicar_bonus_regional
                and m_code in {"AC", "B"}
                and bonus_perc > Decimal("0")
            )
            nota_aplicada = (
                _q2(best_score * (Decimal("1") + bonus_perc / _HUNDRED))
                if aplica_bonus_aqui
                else best_score
            )
            nota_com_bonus_out = nota_aplicada if aplica_bonus_aqui else None

            cortes_raw: dict[str, float] = m_item[3]
            cortes_dec = {str(yr): _q2(_dec(val)) for yr, val in sorted(cortes_raw.items())}
            ultimo_ano: int | None = None
            ultimo_nota: Decimal | None = None
            margem: Decimal | None = None

            if cortes_dec:
                ultimo_ano_str = max(cortes_dec.keys(), key=int)
                ultimo_ano = int(ultimo_ano_str)
                ultimo_nota = cortes_dec[ultimo_ano_str]
                if best_ok:
                    margem = _q2(nota_aplicada - ultimo_nota)
                    if melhor_margem is None or margem > melhor_margem:
                        melhor_margem = margem

            if not best_ok:
                situacao: Literal[
                    "acima_do_corte",
                    "proximo_ao_corte",
                    "abaixo_do_corte",
                    "sem_corte_historico",
                    "inelegivel_minimo",
                ] = "inelegivel_minimo"
            elif margem is None:
                situacao = "sem_corte_historico"
            elif margem >= Decimal("0"):
                situacao = "acima_do_corte"
            elif margem >= Decimal("-15.00"):
                situacao = "proximo_ao_corte"
            else:
                situacao = "abaixo_do_corte"

            mods_avaliadas.append(
                ModalidadeOfertaAvaliada(
                    codigo=m_code,
                    vagas=vagas,
                    bonus_percentual=bonus_perc,
                    nota_com_bonus=nota_com_bonus_out,
                    cortes_historicos=cortes_dec,
                    ultimo_corte_ano=ultimo_ano,
                    ultimo_corte_nota=ultimo_nota,
                    margem_vs_ultimo_corte=margem,
                    situacao_referencia=situacao,
                )
            )

        grau_str = t_graus[grau_idx]
        pe_de_meia: PeDeMeiaBadge | None = None
        if grau_str == "Licenciatura":
            elegivel_pm = best_ok and media_simples >= Decimal(
                pm_cfg.nota_minima_enem_media_simples
            )
            total_pm = pm_cfg.valor_saque_mensal + pm_cfg.valor_poupanca_mensal
            obs_pm = (
                "Nota simples >= 650 atende o piso inicial do Pé-de-Meia Licenciaturas (Decreto nº "
                "12.358/2025). Requer matrícula ativa em licenciatura presencial e adesão no MEC."
                if elegivel_pm
                else (
                    f"Média simples ({media_simples:.2f}) abaixo do piso de "
                    f"{pm_cfg.nota_minima_enem_media_simples} pontos exigido para o Pé-de-Meia "
                    "Licenciaturas."
                )
            )
            pe_de_meia = PeDeMeiaBadge(
                elegivel_por_nota_e_grau=elegivel_pm,
                nota_media_simples_melhor_edicao=media_simples,
                nota_corte_programa=pm_cfg.nota_minima_enem_media_simples,
                valor_mensal_total=total_pm,
                valor_saque_mensal=pm_cfg.valor_saque_mensal,
                valor_poupanca_mensal=pm_cfg.valor_poupanca_mensal,
                observacao=obs_pm,
            )

        ies_docs_map = catalog.get("ies_docs")
        ies_doc_entry = (
            ies_docs_map.get(str(co_ies_num)) if isinstance(ies_docs_map, dict) else None
        )
        doc_ies = (
            [str(x) for x in ies_doc_entry.get("resumo", [])]
            if isinstance(ies_doc_entry, dict)
            else []
        )
        doc_url = (
            str(ies_doc_entry["url"])
            if isinstance(ies_doc_entry, dict) and ies_doc_entry.get("url")
            else None
        )

        evaluated.append(
            ResultadoOfertaSisu(
                co_ies=co_ies_num,
                co_curso=co_curso_num,
                ies_sigla=t_ies_sigla[ies_idx],
                ies_nome=t_ies_nome[ies_idx],
                curso=t_cursos[curso_idx],
                campus=t_campi[int(row[4])],
                municipio=t_municipios[mun_idx],
                uf=t_ufs[uf_idx],
                grau=grau_str,
                turno=t_turnos[turno_idx],
                pesos={
                    "cn": pesos_raw[0],
                    "ch": pesos_raw[1],
                    "lc": pesos_raw[2],
                    "mt": pesos_raw[3],
                    "redacao": pesos_raw[4],
                },
                minimos={
                    "cn": minimos_raw[0],
                    "ch": minimos_raw[1],
                    "lc": minimos_raw[2],
                    "mt": minimos_raw[3],
                    "redacao": minimos_raw[4],
                    "media_geral": minimos_raw[5],
                },
                melhor_edicao_ano=best_ed.ano,
                nota_ponderada_sem_bonus=best_score,
                media_simples_edicao=media_simples,
                comparativo_por_edicao=comparativo,
                elegivel_minimos=best_ok,
                motivos_inelegibilidade=best_motivos,
                vetor_desempate_oficial=[
                    best_ed.redacao,
                    best_ed.linguagens,
                    best_ed.matematica,
                    best_ed.natureza,
                    best_ed.humanas,
                ],
                criterio_desempate_ordem=list(_CRITERIO_DESEMPATE_ORDEM),
                modalidades_avaliadas=mods_avaliadas,
                melhor_margem_corte=melhor_margem,
                bonus_regional_disponivel_percentual=max_bonus,
                alerta_bonus_regional=alerta_bonus,
                pe_de_meia_licenciaturas=pe_de_meia,
                qualidade_emec=qual_emec,
                documentacao_ies=doc_ies,
                url_documentacao_ies=doc_url,
            )
        )

    evaluated.sort(
        key=lambda item: (
            0 if item.elegivel_minimos else 1,
            0 if item.melhor_margem_corte is not None else 1,
            -(item.melhor_margem_corte if item.melhor_margem_corte is not None else Decimal("0")),
            -item.nota_ponderada_sem_bonus,
            item.ies_sigla,
            item.curso,
            item.turno,
        )
    )

    total_filtradas = len(evaluated)
    recorte = evaluated[: entrada.limite]
    if any(item.alerta_bonus_regional is not None for item in recorte):
        alertas.append(
            "Há ofertas com registro histórico de bônus regional. Confirme no Termo de Adesão "
            "atual da IES se o bônus permanece válido após decisões do STF (ADI 7486)."
        )

    return SisuSimulacaoResult(
        competencia=entrada.competencia,
        parametros_provisorios=params.meta.provisional,
        catalogo_origem=catalogo_origem,
        catalogo_sha256=catalogo_sha256,
        catalogo_edicoes_corte=edicoes_corte,
        edicoes_validas=[ed.ano for ed in edicoes_validas_list],
        edicoes_descartadas=edicoes_descartadas,
        classificacao_cotas=cotas_res,
        modalidades_consideradas=candidate_mods,
        total_ofertas_filtradas=total_filtradas,
        ofertas=recorte,
        alertas=alertas,
        citacoes_legais=citacoes,
        passos=passos,
        cross_links=cross_links,
        aviso_legal=AVISO_LEGAL_ACESSO,
    )


def simular_sisu_multi_enem(
    entrada: SisuSimulacaoInput,
    *,
    catalog_path: Path | None = None,
    cache_dir: Path | None = None,
) -> SisuSimulacaoResult:
    """Carrega o catálogo SISU (cache SHA-256 ou embutido) e executa a simulação Multi-ENEM."""
    catalog, manifest, origem = load_sisu_catalog(catalog_path=catalog_path, cache_dir=cache_dir)
    return simular_sisu_com_catalogo(
        entrada=entrada,
        catalog=catalog,
        catalogo_origem=origem,
        catalogo_sha256=manifest.sha256,
    )


__all__ = [
    "IndicadoresQualidadeEmec",
    "ModalidadeOfertaAvaliada",
    "NotasEnemEdicao",
    "PeDeMeiaBadge",
    "ResultadoOfertaSisu",
    "SisuSimulacaoInput",
    "SisuSimulacaoResult",
    "StatusQualidadeEmec",
    "simular_sisu_com_catalogo",
    "simular_sisu_multi_enem",
]
