"""Carregador versionado dos parâmetros normativos, checklists e guias em TOML."""

from __future__ import annotations

import tomllib
from datetime import date
from decimal import Decimal
from functools import lru_cache
from importlib import resources
from typing import Literal

from ecobr_core.params import is_competencia_toml, load_toml_versions
from pydantic import BaseModel, ConfigDict

from estudante_br.core.money import quantize_brl


class MetaParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    vigencia_inicio: date
    provisional: bool
    base_legal_sm: str
    nota_provisoria: str


class SalarioMinimoParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    mensal: Decimal
    diario: Decimal
    horario: Decimal


class CotasParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    teto_baixa_renda_sm: Decimal
    idade_minima_certificacao_enem_encceja: int
    ordem_cascata: list[str]


class FiesParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    teto_renda_regular_sm: Decimal
    piso_renda_familiar_total_sm: Decimal
    teto_renda_social_sm: Decimal
    teto_fg_fies_sm: Decimal
    percentual_minimo_regular: Decimal
    percentual_maximo_social: Decimal
    teto_semestral_medicina: Decimal
    teto_semestral_demais: Decimal
    piso_semestral: Decimal
    teto_amortizacao_renda: Decimal
    nota_minima_enem_media: int
    ano_minimo_enem: int
    proibe_cobranca_excedente_teto: bool
    teto_reajuste_ipca: bool


class ProuniParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    teto_integral_sm: Decimal
    teto_parcial_sm: Decimal
    nota_minima_enem_media: int
    edicoes_enem_aceitas: int


class PeDeMeiaLicenciaturasParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    nota_minima_enem_media_simples: int
    valor_saque_mensal: Decimal
    valor_poupanca_mensal: Decimal
    prazo_ingresso_rede_publica_anos: int


class PnaesParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    teto_prioridade_pae_sm: Decimal
    teto_prioridade_absoluta_sm: Decimal
    pbp_geral_mensal: Decimal
    pbp_indigena_quilombola_mensal: Decimal
    pbp_carga_horaria_minima_dia: int
    pbp_teto_acumulo_auxilios_sm: Decimal
    pbp_tolerancia_semestres_geral: int
    pbp_tolerancia_semestres_iq: int


class BolsasParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    pibic_mensal: Decimal
    pibid_mensal: Decimal
    capes_mestrado_mensal: Decimal
    capes_doutorado_mensal: Decimal
    capes_posdoc_mensal: Decimal
    prorrogacao_parental_dias: int


class BolsaFamiliaParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    linha_pobreza_per_capita: Decimal
    regra_protecao_teto_per_capita: Decimal
    regra_protecao_fator: Decimal
    retorno_garantido_meses: int


class EstagioParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    horas_dia_especial_eja: int
    horas_semana_especial_eja: int
    horas_dia_regular: int
    horas_semana_regular: int
    horas_semana_alternancia_ppc: int
    reducao_provas_minima: Decimal
    duracao_maxima_meses: int
    recesso_anual_dias: int
    max_estagiarios_por_supervisor: int
    cota_pcd_percentual: Decimal
    cota_negros_federal_percentual: Decimal
    penalidade_reincidencia_anos: int


class AprendizParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    idade_minima: int
    idade_maxima: int
    duracao_maxima_meses: int
    horas_dia_padrao: int
    horas_dia_ef_completo: int
    fgts_aliquota: Decimal
    semanas_mes_dsr: Decimal
    bpc_acumulo_maximo_meses: int


class MeiaEntradaParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    desconto_percentual: Decimal
    cota_ingressos_percentual: Decimal
    cie_validade_mes: int
    cie_validade_dia: int
    id_jovem_idade_minima: int
    id_jovem_idade_maxima: int
    id_jovem_teto_renda_familiar_sm: Decimal


class TecnicoParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    teto_baixa_renda_sm: Decimal
    partiu_if_bolsa_mensal: Decimal
    partiu_if_duracao_meses: int
    partiu_if_carga_horaria_horas: int
    partiu_if_frequencia_minima_percentual: Decimal
    etec_bonus_afrodescendencia: Decimal
    etec_bonus_escola_publica: Decimal
    etec_questoes_padrao: int
    etec_cota_pcd_percentual_ibge: Decimal
    etec_cota_pcd_vagas_turma_ate_31: int
    etec_cota_pcd_vagas_turma_32_a_40: int


class EjaParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    encceja_idade_minima_fundamental: int
    encceja_idade_minima_medio: int
    encceja_nota_minima_area: Decimal
    encceja_nota_minima_redacao: Decimal
    encceja_nota_maxima_area: Decimal
    encceja_nota_maxima_redacao: Decimal
    enem_certificacao_idade_minima: int
    enem_certificacao_nota_minima_area: Decimal
    enem_certificacao_nota_minima_redacao: Decimal
    pe_de_meia_eja_idade_minima: int
    pe_de_meia_eja_idade_maxima: int


class BasicaParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    frequencia_minima_pre_escola_pct: Decimal
    frequencia_minima_ldb_pct: Decimal
    frequencia_minima_pe_de_meia_pct: Decimal
    pe_de_meia_parcela_frequencia_mensal: Decimal
    gestante_meses_exercicios_domiciliares: int
    gestante_mes_inicio_direito: int
    nem_regular_fgb_horas: int
    nem_regular_itinerario_horas: int
    nem_regular_total_horas: int
    nem_tecnico_fgb_padrao_horas: int
    nem_tecnico_fgb_minimo_cnct_horas: int
    nem_tecnico_cnct_horas_corte_1800: int
    nem_tecnico_total_minimo_horas: int
    corte_etario_mes: int
    corte_etario_dia: int
    corte_etario_pre_escola_idade: int
    corte_etario_fundamental_idade: int
    escola_privada_prazo_planilha_dias: int
    escola_privada_retencao_referencia_max_pct: Decimal


class EstudanteParams(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    meta: MetaParams
    salario_minimo: SalarioMinimoParams
    cotas: CotasParams
    fies: FiesParams
    prouni: ProuniParams
    pe_de_meia_licenciaturas: PeDeMeiaLicenciaturasParams
    pnaes: PnaesParams
    bolsas: BolsasParams
    bolsa_familia: BolsaFamiliaParams
    estagio: EstagioParams
    aprendiz: AprendizParams
    meia_entrada: MeiaEntradaParams
    tecnico: TecnicoParams
    eja: EjaParams
    basica: BasicaParams


class ChecklistGrupoToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    categoria: str
    observacao: str
    itens: list[str]


class CotasChecklistsData(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    modalidades: dict[str, str]
    remanejamento: dict[str, list[str]]
    checklists: dict[str, ChecklistGrupoToml]


class PasseLivreEstado(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    uf: str
    programa: str
    esfera: Literal["municipal", "estadual", "distrital", "metropolitano"]
    resumo: str
    criterio_tipico: str
    canal_oficial: str
    url_oficial: str


class PasseLivreGuiaData(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    estados: list[PasseLivreEstado]

    def por_uf(self, uf: str) -> PasseLivreEstado | None:
        sigla = uf.strip().upper()
        for item in self.estados:
            if item.uf == sigla:
                return item
        return None


class EtecConfigToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    norma_pontuacao: str
    norma_cota_pcd: str
    url_oficial: str
    criterios_desempate: list[str]


class RedeTecnicaEstadual(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    uf: str
    sigla: str
    nome: str
    forma_ingresso: str
    acoes_afirmativas: str
    url_oficial: str


class VestibulinhosData(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    etec: EtecConfigToml
    redes_estaduais: list[RedeTecnicaEstadual]

    def por_uf(self, uf: str) -> list[RedeTecnicaEstadual]:
        sigla = uf.strip().upper()
        return [item for item in self.redes_estaduais if item.uf == sigla]


class CertificadorasGeralToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    norma_enem: str
    norma_encceja: str
    portal_inep: str
    portal_certificacao_enem: str
    observacao_rede_federal: str


class CertificadoraUfToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    uf: str
    secretaria_estadual: str
    secretaria_emite_enem: bool
    secretaria_emite_encceja: bool
    instituto_federal_referencia: str
    permite_combinar_enem_encceja: bool
    observacao: str
    url_referencia: str


class CertificadorasEnemData(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    geral: CertificadorasGeralToml
    ufs: list[CertificadoraUfToml]

    def por_uf(self, uf: str) -> CertificadoraUfToml | None:
        sigla = uf.strip().upper()
        for item in self.ufs:
            if item.uf == sigla:
                return item
        return None


class MaterialGeralToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    lei_principal: str
    url_lei: str
    url_cdc: str


class ItemPermitidoToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    termo: str
    categoria: str


class ItemProibidoToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    codigo: str
    categoria: str
    termos: list[str]
    motivo: str


class ItemCondicionalCrecheToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    codigo: str
    termos: list[str]
    motivo_fora_creche: str


class PadraoAbusivoCdcToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    codigo: str
    tipo: Literal["marca_especifica", "venda_casada_ou_taxa"]
    termos: list[str]
    motivo: str


class ItemLimiteQuantidadeToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    codigo: str
    termos: list[str]
    limite_unidades: int
    limite_pacotes: int
    motivo: str


class MaterialEscolarRegrasData(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    geral: MaterialGeralToml
    itens_permitidos_explicitos: list[ItemPermitidoToml]
    itens_proibidos: list[ItemProibidoToml]
    itens_condicionais_creche: list[ItemCondicionalCrecheToml]
    padroes_abusivos_cdc: list[PadraoAbusivoCdcToml]
    itens_limite_quantidade: list[ItemLimiteQuantidadeToml]


class CnctMetaToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    edicao: str
    fonte_censo: str
    fonte_etec: str
    url_oficial: str


class CnctEixoToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id_area: int
    nome: str
    carga_horaria_padrao: int
    conselho_padrao: str
    resumo: str


class CnctCursoDestaqueToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    curso: str
    carga_horaria_minima: int
    conselho_classe: str


class EtecDemandaRefToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    curso: str
    modalidade: str
    periodo_ref: str
    demanda_referencia: str
    exemplo_unidade: str
    url_oficial: str


class CnctEixosData(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    meta: CnctMetaToml
    eixos: list[CnctEixoToml]
    cursos_destaque: list[CnctCursoDestaqueToml]
    etec_demanda_referencia: list[EtecDemandaRefToml]


@lru_cache(maxsize=1)
def _load_all_competencia_params() -> dict[str, EstudanteParams]:
    loaded = load_toml_versions(
        "estudante_br.data",
        EstudanteParams,
        get_effective_from=lambda item: item.meta.vigencia_inicio,
        filename_filter=is_competencia_toml,
    )
    return {item.meta.competencia: item for item in loaded}


def list_competencias() -> list[str]:
    """Lista em ordem crescente as competências TOML disponíveis no pacote."""
    return sorted(_load_all_competencia_params().keys())


@lru_cache(maxsize=8)
def load_params(competencia: str = "2026-12") -> EstudanteParams:
    """Carrega e valida os parâmetros normativos da competência solicitada."""
    by_comp = _load_all_competencia_params()
    if competencia not in by_comp:
        disponiveis = sorted(by_comp.keys())
        raise ValueError(
            f"Competência '{competencia}' indisponível. Opções válidas: {', '.join(disponiveis)}."
        )
    return by_comp[competencia]


def teto_em_sm(params: EstudanteParams, fator: Decimal) -> Decimal:
    """Calcula um teto monetário múltiplo do salário mínimo vigente na competência."""
    return quantize_brl(params.salario_minimo.mensal * fator)


@lru_cache(maxsize=1)
def load_cotas_checklists() -> CotasChecklistsData:
    """Carrega descrições, checklists documentais e matriz de remanejamento de cotas."""
    raw = (
        resources.files("estudante_br.data")
        .joinpath("cotas_checklists.toml")
        .read_text(encoding="utf-8")
    )
    return CotasChecklistsData.model_validate(tomllib.loads(raw))


@lru_cache(maxsize=1)
def load_passe_livre_guia() -> PasseLivreGuiaData:
    """Carrega o guia curado de Passe Livre Estudantil estadual/municipal."""
    raw = (
        resources.files("estudante_br.data")
        .joinpath("passe_livre_guia.toml")
        .read_text(encoding="utf-8")
    )
    return PasseLivreGuiaData.model_validate(tomllib.loads(raw))


@lru_cache(maxsize=1)
def load_vestibulinhos_guia() -> VestibulinhosData:
    """Carrega regras da ETEC e guia curado de redes técnicas estaduais."""
    raw = (
        resources.files("estudante_br.data")
        .joinpath("vestibulinhos.toml")
        .read_text(encoding="utf-8")
    )
    return VestibulinhosData.model_validate(tomllib.loads(raw))


@lru_cache(maxsize=1)
def load_certificadoras_enem() -> CertificadorasEnemData:
    """Carrega orientações por UF sobre instituições certificadoras para ENEM e ENCCEJA."""
    raw = (
        resources.files("estudante_br.data")
        .joinpath("certificadoras_enem.toml")
        .read_text(encoding="utf-8")
    )
    return CertificadorasEnemData.model_validate(tomllib.loads(raw))


@lru_cache(maxsize=1)
def load_material_escolar_regras() -> MaterialEscolarRegrasData:
    """Carrega regras do Auditor de Lista de Material Escolar (Lei 12.886/2013 e CDC)."""
    raw = (
        resources.files("estudante_br.data")
        .joinpath("material_escolar_regras.toml")
        .read_text(encoding="utf-8")
    )
    return MaterialEscolarRegrasData.model_validate(tomllib.loads(raw))


@lru_cache(maxsize=1)
def load_cnct_eixos() -> CnctEixosData:
    """Carrega referência do CNCT (eixos, cargas mínimas, conselhos e demanda ETEC)."""
    raw = (
        resources.files("estudante_br.data").joinpath("cnct_eixos.toml").read_text(encoding="utf-8")
    )
    return CnctEixosData.model_validate(tomllib.loads(raw))


class SeriadosMetaToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    atualizacao: str
    nota: str


class SeriadoProgramaToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    sigla: str
    nome: str
    banca: str
    uf: str
    url_oficial: str
    descricao: str
    pesos: list[Decimal]
    max_notas: list[Decimal]
    min_notas: list[Decimal]
    nota_eliminatoria_redacao: bool
    escala_tipo: Literal["pontos_etapa", "media_ponderada"]


class SeriadosRegrasData(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    meta: SeriadosMetaToml
    programas: list[SeriadoProgramaToml]


class OlimpiadasMetaToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    atualizacao: str
    ano_calendario: int
    nota: str


class OlimpiadaInstituicaoToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    sigla: str
    nome: str
    uf: str
    olimpiadas: list[str]
    medalhas_aceitas: list[str]
    areas: list[str]
    criterio: str
    url_oficial: str


class OlimpiadaCalendarioToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    olimpiada: str
    nome_completo: str
    inscricao_mes: str
    fase_1: str
    fase_2: str
    url_oficial: str


class OlimpiadasVagasData(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    meta: OlimpiadasMetaToml
    instituicoes: list[OlimpiadaInstituicaoToml]
    calendario: list[OlimpiadaCalendarioToml]


@lru_cache(maxsize=1)
def load_seriados_regras() -> SeriadosRegrasData:
    """Carrega regras de vestibulares seriados (PAS-UnB, PISM, SSA, Provão SP, PSC)."""
    raw = (
        resources.files("estudante_br.data")
        .joinpath("seriados_regras.toml")
        .read_text(encoding="utf-8")
    )
    return SeriadosRegrasData.model_validate(tomllib.loads(raw))


@lru_cache(maxsize=1)
def load_olimpiadas_vagas() -> OlimpiadasVagasData:
    """Carrega catálogo de Vagas Olímpicas e calendário de olimpíadas científicas."""
    raw = (
        resources.files("estudante_br.data")
        .joinpath("olimpiadas_vagas.toml")
        .read_text(encoding="utf-8")
    )
    return OlimpiadasVagasData.model_validate(tomllib.loads(raw))


class SucupiraMetaToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    atualizacao: str
    nota: str


class SucupiraPpgToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    codigo: str
    nome_ppg: str
    ies_sigla: str
    uf: str
    municipio: str
    grande_area: str
    area_avaliacao: str
    modalidades: list[
        Literal[
            "mestrado_academico",
            "mestrado_profissional",
            "doutorado_academico",
            "doutorado_profissional",
        ]
    ]
    conceito_capes: int
    url_oficial: str


class SucupiraPpgsData(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    meta: SucupiraMetaToml
    ppgs: list[SucupiraPpgToml]


@lru_cache(maxsize=1)
def load_sucupira_ppgs() -> SucupiraPpgsData:
    """Carrega catálogo curado de referência da Plataforma Sucupira / CAPES."""
    raw = (
        resources.files("estudante_br.data")
        .joinpath("sucupira_ppgs.toml")
        .read_text(encoding="utf-8")
    )
    return SucupiraPpgsData.model_validate(tomllib.loads(raw))


class TriMetaToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    atualizacao: str
    edicoes_referencia: str
    nota: str


class TriPontoToml(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    acertos: int
    lc: list[Decimal]
    ch: list[Decimal]
    cn: list[Decimal]
    mt: list[Decimal]


class TriEnemFaixasData(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    meta: TriMetaToml
    pontos: list[TriPontoToml]


@lru_cache(maxsize=1)
def load_tri_enem_faixas() -> TriEnemFaixasData:
    """Carrega marcos históricos de referência Acertos -> Faixa TRI (ENEM/INEP)."""
    raw = (
        resources.files("estudante_br.data")
        .joinpath("tri_enem_faixas.toml")
        .read_text(encoding="utf-8")
    )
    return TriEnemFaixasData.model_validate(tomllib.loads(raw))


__all__ = [
    "AprendizParams",
    "BasicaParams",
    "BolsaFamiliaParams",
    "BolsasParams",
    "CertificadoraUfToml",
    "CertificadorasEnemData",
    "CertificadorasGeralToml",
    "ChecklistGrupoToml",
    "CnctCursoDestaqueToml",
    "CnctEixoToml",
    "CnctEixosData",
    "CnctMetaToml",
    "CotasChecklistsData",
    "CotasParams",
    "EjaParams",
    "EstagioParams",
    "EstudanteParams",
    "EtecConfigToml",
    "EtecDemandaRefToml",
    "FiesParams",
    "ItemCondicionalCrecheToml",
    "ItemLimiteQuantidadeToml",
    "ItemPermitidoToml",
    "ItemProibidoToml",
    "MaterialEscolarRegrasData",
    "MaterialGeralToml",
    "MeiaEntradaParams",
    "MetaParams",
    "OlimpiadaCalendarioToml",
    "OlimpiadaInstituicaoToml",
    "OlimpiadasMetaToml",
    "OlimpiadasVagasData",
    "PadraoAbusivoCdcToml",
    "PasseLivreEstado",
    "PasseLivreGuiaData",
    "PeDeMeiaLicenciaturasParams",
    "PnaesParams",
    "ProuniParams",
    "RedeTecnicaEstadual",
    "SalarioMinimoParams",
    "SeriadoProgramaToml",
    "SeriadosMetaToml",
    "SeriadosRegrasData",
    "SucupiraMetaToml",
    "SucupiraPpgToml",
    "SucupiraPpgsData",
    "TecnicoParams",
    "TriEnemFaixasData",
    "TriMetaToml",
    "TriPontoToml",
    "VestibulinhosData",
    "list_competencias",
    "load_certificadoras_enem",
    "load_cnct_eixos",
    "load_cotas_checklists",
    "load_material_escolar_regras",
    "load_olimpiadas_vagas",
    "load_params",
    "load_passe_livre_guia",
    "load_seriados_regras",
    "load_sucupira_ppgs",
    "load_tri_enem_faixas",
    "load_vestibulinhos_guia",
    "teto_em_sm",
]
