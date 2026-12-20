"""Consultor determinístico de Vagas Olímpicas e calendário de olimpíadas científicas."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import AVISO_LEGAL_ACESSO, LegalCitation
from estudante_br.core.params import load_olimpiadas_vagas
from estudante_br.core.zero_pii import StrictZeroPIIModel

OlimpiadaSigla = Literal["OBMEP", "OBF", "OBI", "OBM", "ONHB", "OBA", "OBQ", "OBB"]
MedalhaTipo = Literal["ouro", "prata", "bronze", "mencao_honrosa"]


class OlimpiadasInput(StrictZeroPIIModel):
    """Entrada anônima para consulta de universidades que aceitam vagas olímpicas."""

    olimpiada: OlimpiadaSigla = Field(
        default="OBMEP",
        description="Sigla da olimpíada científica.",
    )
    medalha: MedalhaTipo = Field(
        default="ouro",
        description="Tipo de medalha ou menção honrosa obtida.",
    )
    uf: str | None = Field(
        default=None,
        min_length=2,
        max_length=2,
        description="Filtrar opcionalmente pela UF da universidade.",
    )
    area: str | None = Field(
        default=None,
        max_length=80,
        description="Filtrar opcionalmente por palavra-chave de área de conhecimento.",
    )


class InstituicaoOlimpicaItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    sigla: str
    nome: str
    uf: str
    areas: list[str]
    criterio: str
    url_oficial: str


class CalendarioOlimpiadaItem(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    olimpiada: str
    nome_completo: str
    inscricao_mes: str
    fase_1: str
    fase_2: str
    url_oficial: str


class OlimpiadasResult(BaseModel):
    """Resultado determinístico da consulta de Vagas Olímpicas."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    olimpiada: OlimpiadaSigla
    medalha: MedalhaTipo
    ano_calendario: int
    total_elegiveis: int
    instituicoes: list[InstituicaoOlimpicaItem]
    calendario_olimpiada: CalendarioOlimpiadaItem | None
    calendario_geral: list[CalendarioOlimpiadaItem]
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


def consultar_vagas_olimpicas(inp: OlimpiadasInput) -> OlimpiadasResult:
    """Retorna instituições elegíveis e calendário anual para a olimpíada e medalha informadas."""
    data = load_olimpiadas_vagas()
    uf_filter = inp.uf.upper() if inp.uf else None
    area_filter = _fold(inp.area) if inp.area else None

    encontradas: list[InstituicaoOlimpicaItem] = []
    for inst in data.instituicoes:
        if inp.olimpiada not in inst.olimpiadas:
            continue
        if inp.medalha not in inst.medalhas_aceitas:
            continue
        if uf_filter and inst.uf.upper() != uf_filter:
            continue
        if area_filter and not any(area_filter in _fold(a) for a in inst.areas):
            continue
        encontradas.append(
            InstituicaoOlimpicaItem(
                id=inst.id,
                sigla=inst.sigla,
                nome=inst.nome,
                uf=inst.uf,
                areas=inst.areas,
                criterio=inst.criterio,
                url_oficial=inst.url_oficial,
            )
        )

    encontradas.sort(key=lambda item: (item.uf, item.sigla))

    cal_items = [
        CalendarioOlimpiadaItem(
            olimpiada=c.olimpiada,
            nome_completo=c.nome_completo,
            inscricao_mes=c.inscricao_mes,
            fase_1=c.fase_1,
            fase_2=c.fase_2,
            url_oficial=c.url_oficial,
        )
        for c in data.calendario
    ]
    cal_sel = next((c for c in cal_items if c.olimpiada == inp.olimpiada), None)

    alertas: list[str] = []
    if not encontradas:
        alertas.append(
            "Nenhuma instituição encontrada com essa combinação exata de olimpíada, medalha e "
            "filtros. Remova o filtro de UF/área ou verifique medalhas aceitas nos editais."
        )
    if inp.medalha == "mencao_honrosa":
        alertas.append(
            "Menção honrosa é aceita por menos instituições e costuma pontuar menos que medalhas "
            "de ouro, prata ou bronze."
        )
    alertas.append(data.meta.nota)

    citacoes = [
        LegalCitation(
            norma=f"Edital {item.sigla}",
            dispositivo="Vagas Olímpicas / Competições Científicas",
            url_oficial=item.url_oficial,
        )
        for item in encontradas[:4]
    ]

    return OlimpiadasResult(
        olimpiada=inp.olimpiada,
        medalha=inp.medalha,
        ano_calendario=data.meta.ano_calendario,
        total_elegiveis=len(encontradas),
        instituicoes=encontradas,
        calendario_olimpiada=cal_sel,
        calendario_geral=cal_items,
        alertas=alertas,
        citacoes_legais=citacoes,
        aviso_legal=AVISO_LEGAL_ACESSO,
    )
