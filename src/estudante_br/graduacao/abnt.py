"""Gerador e validador determinístico ABNT offline (NBR 6023:2018, 10520:2023 e 14724)."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import AVISO_LEGAL, LegalCitation
from estudante_br.core.zero_pii import StrictZeroPIIModel

TipoObraAbnt = Literal["livro", "artigo", "legislacao", "tcc", "site"]

_PAREN_UPPER_RE = re.compile(r"\(([A-ZÀ-Ý]{3,}(?:[;\s]+[A-ZÀ-Ý]{2,})*),\s*(\d{4})")
_ET_AL_NO_DOT_RE = re.compile(r"\bet\s+al\b(?!\.)")
_DIRECT_QUOTE_RE = re.compile(r'["\u201c][^"\u201d]{15,}["\u201d]')
_PAGE_REF_RE = re.compile(r"\bp\.\s*\d+", re.IGNORECASE)

_CHECKLIST_NBR_14724: list[str] = [
    "Pré-textual: Capa (obrigatório)",
    "Pré-textual: Folha de rosto (obrigatório)",
    "Pré-textual: Folha de aprovação (obrigatório para TCC/dissertação/tese)",
    "Pré-textual: Resumo em língua vernácula e em língua estrangeira (obrigatório)",
    "Pré-textual: Sumário (obrigatório)",
    "Textual: Introdução, Desenvolvimento e Conclusão (obrigatórios)",
    "Pós-textual: Referências conforme NBR 6023:2018 (obrigatório)",
    "Pós-textual: Apêndices e Anexos (opcionais)",
]


def _extrair_autor_citacao_2023(autoria: str) -> str:
    raw = autoria.strip()
    if not raw:
        return "Autor"
    base = raw.split(",")[0].split(";")[0].strip()
    if not base:
        return "Autor"
    # Na NBR 10520:2023, sobrenomes entre parênteses usam inicial maiúscula apenas.
    return base[0].upper() + base[1:].lower()


def _capitalizar_autores_parenteses(grp: str) -> str:
    parts = [p.strip() for p in grp.split(";")]
    return "; ".join(p[0].upper() + p[1:].lower() if p else "" for p in parts)


class AbntReferenciaInput(StrictZeroPIIModel):
    """Entrada anônima para geração ABNT NBR 6023 e validação NBR 10520:2023."""

    tipo_obra: TipoObraAbnt = Field(default="livro")
    autoria: str = Field(
        min_length=1,
        max_length=200,
        description="Ex.: 'SILVA, Maria' ou 'BRASIL'.",
    )
    titulo_obra: str = Field(min_length=1, max_length=250)
    subtitulo: str | None = Field(default=None, max_length=250)
    local_publicacao: str | None = Field(default=None, max_length=120)
    editora: str | None = Field(default=None, max_length=160)
    ano_publicacao: str = Field(min_length=4, max_length=10)
    url_acesso: str | None = Field(default=None, max_length=300)
    data_acesso: str | None = Field(default=None, max_length=40)
    citacao_texto: str | None = Field(
        default=None,
        max_length=2000,
        description="Trecho opcional analisado apenas no navegador contra a NBR 10520:2023.",
    )


class AbntResult(BaseModel):
    """Resultado determinístico do gerador e validador ABNT offline."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tipo_obra: TipoObraAbnt
    referencia_formatada: str
    citacao_parenteses_2023: str
    citacao_valida_nbr_10520_2023: bool | None
    alertas_citacao: list[str]
    checklist_tcc_nbr_14724: list[str]
    citacoes_legais: list[LegalCitation]
    aviso_legal: str


def gerar_e_validar_abnt(inp: AbntReferenciaInput) -> AbntResult:
    """Formata referência NBR 6023:2018 e valida citação contra NBR 10520:2023."""
    autor_ref = inp.autoria.strip().upper()
    if not autor_ref.endswith("."):
        autor_ref = f"{autor_ref}."

    titulo_full = inp.titulo_obra.strip()
    if inp.subtitulo and inp.subtitulo.strip():
        titulo_full = f"{titulo_full}: {inp.subtitulo.strip()}"

    local = (inp.local_publicacao or "S. l.").strip()
    editora = (inp.editora or "s. n.").strip()
    ano = inp.ano_publicacao.strip()

    if inp.tipo_obra == "legislacao":
        ref = f"{autor_ref} {titulo_full}. {local}, {ano}."
    elif inp.tipo_obra == "site":
        ref = f"{autor_ref} {titulo_full}. {ano}."
    elif inp.tipo_obra == "artigo":
        ref = f"{autor_ref} {titulo_full}. {editora}, {ano}."
    elif inp.tipo_obra == "tcc":
        ref = (
            f"{autor_ref} {titulo_full}. {ano}. "
            f"Trabalho de Conclusão de Curso — {editora}, {local}, {ano}."
        )
    else:  # livro
        ref = f"{autor_ref} {titulo_full}. {local}: {editora}, {ano}."

    if inp.url_acesso and inp.url_acesso.strip():
        ref = f"{ref} Disponível em: {inp.url_acesso.strip()}."
        if inp.data_acesso and inp.data_acesso.strip():
            ref = f"{ref} Acesso em: {inp.data_acesso.strip()}."

    autor_cit = _extrair_autor_citacao_2023(inp.autoria)
    cit_2023 = f"({autor_cit}, {ano})"

    alertas: list[str] = []
    valida: bool | None = None
    if inp.citacao_texto and inp.citacao_texto.strip():
        txt = inp.citacao_texto.strip()
        upper_matches = _PAREN_UPPER_RE.findall(txt)
        for grp, y in upper_matches:
            sugerido = _capitalizar_autores_parenteses(grp)
            alertas.append(
                f"NBR 10520:2023: substitua ({grp}, {y}) por ({sugerido}, {y}) "
                "(fim da caixa alta obrigatória para sobrenomes entre parênteses)."
            )
        if _ET_AL_NO_DOT_RE.search(txt):
            alertas.append("Use ponto final na expressão 'et al.'.")
        if _DIRECT_QUOTE_RE.search(txt) and not _PAGE_REF_RE.search(txt):
            alertas.append(
                "Citação direta entre aspas identificada sem indicação de página (ex.: p. 15)."
            )
        valida = len(alertas) == 0

    citacoes = [
        LegalCitation(
            norma="ABNT NBR 6023:2018",
            dispositivo="Informação e documentação — Referências",
            url_oficial="https://www.abnt.org.br/",
        ),
        LegalCitation(
            norma="ABNT NBR 10520:2023",
            dispositivo="Citações em documentos (inicial maiúscula entre parênteses)",
            url_oficial="https://www.abnt.org.br/",
        ),
        LegalCitation(
            norma="ABNT NBR 14724",
            dispositivo="Trabalhos acadêmicos — Apresentação",
            url_oficial="https://www.abnt.org.br/",
        ),
    ]

    return AbntResult(
        tipo_obra=inp.tipo_obra,
        referencia_formatada=ref,
        citacao_parenteses_2023=cit_2023,
        citacao_valida_nbr_10520_2023=valida,
        alertas_citacao=alertas,
        checklist_tcc_nbr_14724=list(_CHECKLIST_NBR_14724),
        citacoes_legais=citacoes,
        aviso_legal=AVISO_LEGAL,
    )
