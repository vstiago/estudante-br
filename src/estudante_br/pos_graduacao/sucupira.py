"""Consulta determinística ao catálogo curado da Plataforma Sucupira / CAPES (WBS 17.2)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import AVISO_LEGAL_CATALOGOS, LegalCitation
from estudante_br.core.params import load_sucupira_ppgs
from estudante_br.core.zero_pii import StrictZeroPIIModel

ModalidadePpgFiltro = Literal[
    "todas",
    "mestrado_academico",
    "mestrado_profissional",
    "doutorado_academico",
    "doutorado_profissional",
]


class SucupiraConsultaInput(StrictZeroPIIModel):
    """Entrada anônima para filtro de PPGs da Plataforma Sucupira / CAPES."""

    uf: str | None = Field(default=None, min_length=2, max_length=2)
    area_busca: str | None = Field(default=None, max_length=80)
    termo_busca: str | None = Field(default=None, max_length=80)
    modalidade: ModalidadePpgFiltro = Field(default="todas")
    conceito_minimo: int = Field(default=3, ge=3, le=7)


class SucupiraPpgItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    codigo: str
    nome_ppg: str
    ies_sigla: str
    uf: str
    municipio: str
    grande_area: str
    area_avaliacao: str
    modalidades: list[str]
    conceito_capes: int
    url_oficial: str


class SucupiraConsultaResult(BaseModel):
    """Resultado determinístico da busca de PPGs."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    total_encontrados: int
    ppgs: list[SucupiraPpgItem]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    aviso_legal: str


def _fold(text: str) -> str:
    import unicodedata

    return (
        unicodedata.normalize("NFKD", text.strip().upper())
        .encode("ascii", "ignore")
        .decode("ascii")
    )


def consultar_catalogo_sucupira(inp: SucupiraConsultaInput) -> SucupiraConsultaResult:
    """Filtra PPGs de referência por UF, área, termo, modalidade e conceito CAPES (3-7)."""
    data = load_sucupira_ppgs()
    uf_f = inp.uf.strip().upper() if inp.uf else None
    area_f = _fold(inp.area_busca) if inp.area_busca else None
    termo_f = _fold(inp.termo_busca) if inp.termo_busca else None

    encontrados: list[SucupiraPpgItem] = []
    for p in data.ppgs:
        if p.conceito_capes < inp.conceito_minimo:
            continue
        if uf_f and p.uf.upper() != uf_f:
            continue
        if inp.modalidade != "todas" and inp.modalidade not in p.modalidades:
            continue
        if area_f and area_f not in _fold(p.grande_area) and area_f not in _fold(p.area_avaliacao):
            continue
        if (
            termo_f
            and termo_f not in _fold(p.nome_ppg)
            and termo_f not in _fold(p.ies_sigla)
            and termo_f not in _fold(p.municipio)
        ):
            continue
        encontrados.append(
            SucupiraPpgItem(
                codigo=p.codigo,
                nome_ppg=p.nome_ppg,
                ies_sigla=p.ies_sigla,
                uf=p.uf,
                municipio=p.municipio,
                grande_area=p.grande_area,
                area_avaliacao=p.area_avaliacao,
                modalidades=list(p.modalidades),
                conceito_capes=p.conceito_capes,
                url_oficial=p.url_oficial,
            )
        )

    encontrados.sort(
        key=lambda item: (
            -item.conceito_capes,
            item.uf,
            item.ies_sigla,
            item.nome_ppg,
            item.codigo,
        )
    )

    alertas: list[str] = []
    if not encontrados:
        alertas.append("Nenhum PPG encontrado com os filtros atuais. Reduza o conceito ou área.")
    alertas.append(data.meta.nota)

    citacoes = [
        LegalCitation(
            norma="Plataforma Sucupira / CAPES",
            dispositivo="Dados abertos — Avaliação Quadrienal de PPGs",
            url_oficial="https://sucupira.capes.gov.br/",
        ),
    ]

    return SucupiraConsultaResult(
        total_encontrados=len(encontrados),
        ppgs=encontrados,
        alertas=alertas,
        citacoes_legais=citacoes,
        aviso_legal=AVISO_LEGAL_CATALOGOS,
    )
