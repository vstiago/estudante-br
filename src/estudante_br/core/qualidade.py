"""Modelos e helpers compartilhados de qualidade e-MEC/INEP e selo Pé-de-Meia Licenciaturas."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from estudante_br.core.params import PeDeMeiaLicenciaturasParams

_SCORE_QUANT = Decimal("0.01")


def _q2(value: Decimal) -> Decimal:
    return value.quantize(_SCORE_QUANT, rounding=ROUND_HALF_UP)


def _dec(value: float | int | str) -> Decimal:
    return Decimal(str(value))


class PeDeMeiaBadge(BaseModel):
    """Elegibilidade preliminar ao Pé-de-Meia Licenciaturas para ofertas presenciais."""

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


def parse_faixa_emec(raw: Any) -> int | Literal["SC"] | None:
    """Converte valor de faixa SINAES/INEP em 1..5, 'SC' ou None."""
    if raw is None:
        return None
    if raw == "SC":
        return "SC"
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int) and 1 <= raw <= 5:
        return raw
    return None


def build_qualidade_emec(
    co_ies: int,
    co_curso: int,
    catalog: dict[str, Any],
) -> IndicadoresQualidadeEmec | None:
    """Monta IndicadoresQualidadeEmec a partir de qualidade_meta/ies/cursos do catálogo."""
    q_meta = catalog.get("qualidade_meta")
    q_ies = catalog.get("qualidade_ies")
    q_cursos = catalog.get("qualidade_cursos")
    if not q_meta and not q_ies and not q_cursos:
        return None

    ies_entry = q_ies.get(str(co_ies)) if isinstance(q_ies, dict) else None
    cur_entry = q_cursos.get(str(co_curso)) if isinstance(q_cursos, dict) else None

    igc_faixa = parse_faixa_emec(ies_entry[0]) if isinstance(ies_entry, list) else None
    igc_cont = (
        _q2(_dec(ies_entry[1]))
        if isinstance(ies_entry, list) and ies_entry[1] is not None
        else None
    )
    igc_ano = (
        int(ies_entry[2]) if isinstance(ies_entry, list) and ies_entry[2] is not None else None
    )

    enade_faixa = parse_faixa_emec(cur_entry[0]) if isinstance(cur_entry, list) else None
    enade_ano = (
        int(cur_entry[1]) if isinstance(cur_entry, list) and cur_entry[1] is not None else None
    )
    cpc_faixa = parse_faixa_emec(cur_entry[2]) if isinstance(cur_entry, list) else None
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


def build_pe_de_meia_licenciaturas_badge(
    *,
    grau: str,
    media_simples: Decimal,
    elegivel_base: bool,
    pm_cfg: PeDeMeiaLicenciaturasParams,
    modalidade_ensino: str = "Presencial",
) -> PeDeMeiaBadge | None:
    """Retorna selo Pé-de-Meia Licenciaturas apenas para Licenciatura estritamente Presencial."""
    if grau.strip() != "Licenciatura":
        return None
    if modalidade_ensino.strip().upper() != "PRESENCIAL":
        return None

    elegivel_pm = elegivel_base and media_simples >= Decimal(pm_cfg.nota_minima_enem_media_simples)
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
    return PeDeMeiaBadge(
        elegivel_por_nota_e_grau=elegivel_pm,
        nota_media_simples_melhor_edicao=media_simples,
        nota_corte_programa=pm_cfg.nota_minima_enem_media_simples,
        valor_mensal_total=total_pm,
        valor_saque_mensal=pm_cfg.valor_saque_mensal,
        valor_poupanca_mensal=pm_cfg.valor_poupanca_mensal,
        observacao=obs_pm,
    )


__all__ = [
    "IndicadoresQualidadeEmec",
    "PeDeMeiaBadge",
    "StatusQualidadeEmec",
    "build_pe_de_meia_licenciaturas_badge",
    "build_qualidade_emec",
    "parse_faixa_emec",
]
