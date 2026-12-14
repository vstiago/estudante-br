"""Carregador versionado dos parâmetros normativos, checklists e guias em TOML."""

from __future__ import annotations

import re
import tomllib
from datetime import date
from decimal import Decimal
from functools import lru_cache
from importlib import resources
from typing import Literal

from pydantic import BaseModel, ConfigDict

from estudante_br.core.money import quantize_brl

_COMPETENCIA_RE = re.compile(r"^\d{4}-\d{2}$")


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


def list_competencias() -> list[str]:
    """Lista em ordem crescente as competências TOML disponíveis no pacote."""
    data_dir = resources.files("estudante_br.data")
    encontradas = [
        item.name[:-5]
        for item in data_dir.iterdir()
        if item.name.endswith(".toml") and _COMPETENCIA_RE.match(item.name[:-5])
    ]
    return sorted(encontradas)


@lru_cache(maxsize=8)
def load_params(competencia: str = "2026-12") -> EstudanteParams:
    """Carrega e valida os parâmetros normativos da competência solicitada."""
    disponiveis = list_competencias()
    if competencia not in disponiveis:
        raise ValueError(
            f"Competência '{competencia}' indisponível. Opções válidas: {', '.join(disponiveis)}."
        )
    raw = (
        resources.files("estudante_br.data")
        .joinpath(f"{competencia}.toml")
        .read_text(encoding="utf-8")
    )
    return EstudanteParams.model_validate(tomllib.loads(raw))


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


__all__ = [
    "AprendizParams",
    "BolsaFamiliaParams",
    "BolsasParams",
    "ChecklistGrupoToml",
    "CotasChecklistsData",
    "CotasParams",
    "EstagioParams",
    "EstudanteParams",
    "FiesParams",
    "MeiaEntradaParams",
    "MetaParams",
    "PasseLivreEstado",
    "PasseLivreGuiaData",
    "PeDeMeiaLicenciaturasParams",
    "PnaesParams",
    "ProuniParams",
    "SalarioMinimoParams",
    "list_competencias",
    "load_cotas_checklists",
    "load_params",
    "load_passe_livre_guia",
    "teto_em_sm",
]
