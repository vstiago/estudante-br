"""Controle de Horas Complementares (ACC) e Curricularização da Extensão (10%)."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import AVISO_LEGAL, LegalCitation
from estudante_br.core.zero_pii import StrictZeroPIIModel

CategoriaAcc = Literal["ensino", "pesquisa", "extensao", "eventos", "representacao"]

_TWO_DEC = Decimal("0.01")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_TWO_DEC, rounding=ROUND_HALF_UP)


class GrupoAccInput(StrictZeroPIIModel):
    """Horas acumuladas e teto de aproveitamento para um grupo de ACC."""

    categoria: CategoriaAcc
    horas_realizadas: Decimal = Field(ge=Decimal("0"))
    teto_categoria: Decimal = Field(ge=Decimal("0"))


class ExtensaoAccInput(StrictZeroPIIModel):
    """Entrada anônima para conferência de Extensão (10%) e ACC."""

    carga_horaria_total_curso: Decimal = Field(
        ge=Decimal("1"),
        le=Decimal("20000"),
        description="Carga horária total do curso no PPC (ex.: 3000 horas).",
    )
    horas_extensao_realizadas: Decimal = Field(
        default=Decimal("0"),
        ge=Decimal("0"),
        description="Horas já integralizadas em atividades de extensão.",
    )
    meta_acc_horas: Decimal = Field(
        default=Decimal("200"),
        ge=Decimal("0"),
        description="Meta total de atividades complementares exigida pelo PPC.",
    )
    grupos_acc: list[GrupoAccInput] = Field(default_factory=list)


class GrupoAccResumo(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    categoria: CategoriaAcc
    horas_realizadas: Decimal
    teto_categoria: Decimal
    horas_aproveitadas: Decimal
    horas_excedentes_descartadas: Decimal


class ExtensaoAccResult(BaseModel):
    """Resultado determinístico do acompanhamento de Extensão (10%) e ACC."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    carga_horaria_total_curso: Decimal
    meta_extensao_10pct: Decimal
    horas_extensao_realizadas: Decimal
    horas_extensao_faltantes: Decimal
    percentual_extensao_concluido: Decimal
    extensao_cumprida: bool
    meta_acc_horas: Decimal
    total_acc_realizadas: Decimal
    total_acc_aproveitadas: Decimal
    total_acc_excedentes: Decimal
    horas_acc_faltantes: Decimal
    acc_cumprida: bool
    grupos_resumo: list[GrupoAccResumo]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    aviso_legal: str


def avaliar_extensao_e_acc(inp: ExtensaoAccInput) -> ExtensaoAccResult:
    """Verifica cumprimento dos 10% de extensão (Res. CNE/CES 7/2018) e tetos de ACC."""
    meta_ext = _q2(inp.carga_horaria_total_curso * Decimal("0.10"))
    ext_real = _q2(inp.horas_extensao_realizadas)
    ext_falt = _q2(max(Decimal("0"), meta_ext - ext_real))
    pct_ext = (
        _q2(min(Decimal("100"), (ext_real / meta_ext) * Decimal("100")))
        if meta_ext > Decimal("0")
        else Decimal("100.00")
    )
    ext_ok = ext_real >= meta_ext

    resumos: list[GrupoAccResumo] = []
    tot_real = Decimal("0")
    tot_aprov = Decimal("0")
    tot_exc = Decimal("0")
    alertas: list[str] = []

    for g in inp.grupos_acc:
        real_q = _q2(g.horas_realizadas)
        teto_q = _q2(g.teto_categoria)
        aprov_q = min(real_q, teto_q)
        exc_q = _q2(max(Decimal("0"), real_q - teto_q))
        tot_real += real_q
        tot_aprov += aprov_q
        tot_exc += exc_q
        resumos.append(
            GrupoAccResumo(
                categoria=g.categoria,
                horas_realizadas=real_q,
                teto_categoria=teto_q,
                horas_aproveitadas=aprov_q,
                horas_excedentes_descartadas=exc_q,
            )
        )
        if exc_q > Decimal("0"):
            alertas.append(
                f"Categoria '{g.categoria}' excedeu o teto em {exc_q}h "
                "(horas excedentes não serão aproveitadas)."
            )

    meta_acc = _q2(inp.meta_acc_horas)
    tot_real_q = _q2(tot_real)
    tot_aprov_q = _q2(tot_aprov)
    tot_exc_q = _q2(tot_exc)
    acc_falt = _q2(max(Decimal("0"), meta_acc - tot_aprov_q))
    acc_ok = tot_aprov_q >= meta_acc

    if not ext_ok:
        alertas.append(
            f"Faltam {ext_falt}h para cumprir o mínimo obrigatório de 10% de extensão "
            f"({meta_ext}h)."
        )
    if not acc_ok:
        alertas.append(f"Faltam {acc_falt}h aproveitáveis de ACC para atingir {meta_acc}h.")
    if ext_ok and acc_ok:
        alertas.append(
            "Requisitos de extensão (10%) e horas complementares integralmente cumpridos."
        )

    citacoes = [
        LegalCitation(
            norma="Resolução CNE/CES nº 7/2018",
            dispositivo="art. 4º (mínimo de 10% da carga horária em atividades de extensão)",
            url_oficial=(
                "https://portal.mec.gov.br/index.php?option=com_docman&view=download"
                "&alias=104251-rces007-18&category_slug=dezembro-2018-pdf&Itemid=30192"
            ),
        ),
    ]

    return ExtensaoAccResult(
        carga_horaria_total_curso=_q2(inp.carga_horaria_total_curso),
        meta_extensao_10pct=meta_ext,
        horas_extensao_realizadas=ext_real,
        horas_extensao_faltantes=ext_falt,
        percentual_extensao_concluido=pct_ext,
        extensao_cumprida=ext_ok,
        meta_acc_horas=meta_acc,
        total_acc_realizadas=tot_real_q,
        total_acc_aproveitadas=tot_aprov_q,
        total_acc_excedentes=tot_exc_q,
        horas_acc_faltantes=acc_falt,
        acc_cumprida=acc_ok,
        grupos_resumo=resumos,
        alertas=alertas,
        citacoes_legais=citacoes,
        aviso_legal=AVISO_LEGAL,
    )
