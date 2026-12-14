"""Consulta determinística e offline ao catálogo público Técnico, Rede Federal, ETEC e CNCT."""

from __future__ import annotations

import unicodedata
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from estudante_br.core.citations import AVISO_LEGAL_CATALOGOS, LegalCitation
from estudante_br.core.snapshot import load_tecnico_catalog
from estudante_br.core.zero_pii import StrictZeroPIIModel

RedeTecnicaFiltro = Literal["todas", "federal", "etec", "estadual", "municipal"]
ModalidadeTecnicaFiltro = Literal[
    "todas",
    "integrado",
    "concomitante",
    "subsequente",
    "proeja",
    "normal",
]

_REDE_BY_CODE: dict[int, Literal["federal", "etec", "estadual", "municipal"]] = {
    0: "federal",
    1: "etec",
    2: "estadual",
    3: "municipal",
}
_CODE_BY_REDE: dict[str, int] = {v: k for k, v in _REDE_BY_CODE.items()}

_MOD_MASK_MAP: dict[str, int] = {
    "integrado": 1,
    "concomitante": 2,
    "subsequente": 4,
    "proeja": 8,
    "normal": 16,
}

_MOD_LABELS: tuple[tuple[int, str], ...] = (
    (1, "Integrado ao Médio"),
    (2, "Concomitante"),
    (4, "Subsequente"),
    (8, "PROEJA"),
    (16, "Normal/Magistério"),
)


def _fold_text(value: str) -> str:
    cleaned = " ".join(value.strip().upper().split())
    nfkd = unicodedata.normalize("NFKD", cleaned)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _decode_modalidades(mask: int) -> list[str]:
    return [label for bit, label in _MOD_LABELS if (mask & bit) != 0]


class CatalogoTecnicoInput(StrictZeroPIIModel):
    """Filtros anônimos para busca no catálogo público de Cursos Técnicos e CNCT."""

    uf: str | None = Field(
        default=None,
        min_length=2,
        max_length=2,
        description="Sigla da UF (ex.: SP, MG, BA).",
    )
    municipio_busca: str | None = Field(
        default=None,
        max_length=120,
        description="Filtro textual por nome do município (insensível a acentos).",
    )
    escola_busca: str | None = Field(
        default=None,
        max_length=120,
        description="Filtro textual por instituição, IF, CEFET ou ETEC.",
    )
    curso_busca: str | None = Field(
        default=None,
        max_length=120,
        description="Filtro textual por denominação do curso técnico no CNCT.",
    )
    eixo_busca: str | None = Field(
        default=None,
        max_length=120,
        description="Filtro textual por eixo tecnológico do CNCT.",
    )
    rede: RedeTecnicaFiltro = Field(
        default="todas",
        description="Rede ofertante: todas, federal, etec, estadual ou municipal.",
    )
    modalidade: ModalidadeTecnicaFiltro = Field(
        default="todas",
        description=(
            "Forma de oferta: todas, integrado, concomitante, subsequente, proeja ou normal."
        ),
    )
    limite: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Quantidade máxima de ofertas retornadas.",
    )

    @model_validator(mode="after")
    def _validate_uf(self) -> CatalogoTecnicoInput:
        if self.uf is not None and (not self.uf.isalpha() or not self.uf.isascii()):
            raise ValueError("A UF deve conter exatamente 2 letras ASCII (ex.: SP, RJ).")
        return self


class CatalogoTecnicoItem(BaseModel):
    """Oferta pública de curso técnico com metadados do CNCT e rede ofertante."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    co_entidade: int
    escola: str
    rede: Literal["federal", "etec", "estadual", "municipal"]
    municipio: str
    uf: str
    eixo_tecnologico: str
    co_curso_cnct: int
    curso: str
    modalidades: list[str]
    matriculas_censo: int
    carga_horaria_minima_cnct: int
    conselho_classe: str
    demanda_etec_referencia: str | None = None
    demanda_etec_periodo: str | None = None


class CatalogoTecnicoResult(BaseModel):
    """Resultado completo e determinístico da busca no catálogo Técnico/CNCT."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    origem_catalogo: str
    sha256_catalogo: str
    ano_censo: int
    total_ofertas_filtradas: int
    ofertas: list[CatalogoTecnicoItem]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    aviso_legal: str


def _lookup_etec_demanda(
    curso: str,
    etec_demanda: dict[str, dict[str, Any]],
) -> tuple[str | None, str | None]:
    if not etec_demanda:
        return None, None
    c_fold = _fold_text(curso)
    exact = etec_demanda.get(c_fold)
    if isinstance(exact, dict):
        return (
            str(exact.get("faixa") or "") or None,
            str(exact.get("periodo") or "") or None,
        )
    for k in sorted(etec_demanda.keys()):
        if k in c_fold or c_fold in k:
            info = etec_demanda[k]
            return (
                str(info.get("faixa") or "") or None,
                str(info.get("periodo") or "") or None,
            )
    return None, None


def consultar_catalogo_tecnico_com_catalogo(
    entrada: CatalogoTecnicoInput,
    catalog: dict[str, Any],
    *,
    origem_catalogo: str,
    sha256_catalogo: str,
) -> CatalogoTecnicoResult:
    """Filtra e ordena de forma determinística ofertas técnicas públicas do catálogo."""
    t = catalog["tables"]
    t_ufs: list[str] = t["ufs"]
    t_muns: list[str] = t["municipios"]
    t_escolas: list[str] = t["escolas"]
    t_eixos: list[str] = t["eixos"]
    t_cursos: list[str] = t["cursos"]
    t_conselhos: list[str] = t["conselhos"]
    curso_conselho: list[int] = t["curso_conselho"]
    etec_demanda: dict[str, dict[str, Any]] = catalog.get("etec_demanda") or {}

    uf_target = entrada.uf.strip().upper() if entrada.uf else None
    mun_fold = _fold_text(entrada.municipio_busca) if entrada.municipio_busca else None
    esc_fold = _fold_text(entrada.escola_busca) if entrada.escola_busca else None
    cur_fold = _fold_text(entrada.curso_busca) if entrada.curso_busca else None
    eixo_fold = _fold_text(entrada.eixo_busca) if entrada.eixo_busca else None
    rede_target = _CODE_BY_REDE.get(entrada.rede)
    mod_bit_target = _MOD_MASK_MAP.get(entrada.modalidade)

    uf_idx_set = {i for i, val in enumerate(t_ufs) if uf_target and val.upper() == uf_target}
    mun_idx_set = {i for i, val in enumerate(t_muns) if mun_fold and mun_fold in _fold_text(val)}
    esc_idx_set = {i for i, val in enumerate(t_escolas) if esc_fold and esc_fold in _fold_text(val)}
    cur_idx_set = {i for i, val in enumerate(t_cursos) if cur_fold and cur_fold in _fold_text(val)}
    eixo_idx_set = {
        i for i, val in enumerate(t_eixos) if eixo_fold and eixo_fold in _fold_text(val)
    }

    citacoes = [
        LegalCitation(
            norma="Catálogo Nacional de Cursos Técnicos (CNCT / MEC-CNE)",
            dispositivo="Resolução CNE/CEB vigente (4ª ed. e atualização para 5ª ed.)",
            url_oficial=(
                "https://www.gov.br/mec/pt-br/acesso-a-informacao/institucional/"
                "estrutura-organizacional/orgaos-especificos-singulares/"
                "secretaria-de-educacao-profissional/catalogos-nacionais-de-cursos/"
                "catalogo-nacional-de-cursos-tecnicos-cntc"
            ),
            resumo=(
                "Define eixos tecnológicos, denominações oficiais, cargas horárias mínimas "
                "(800h, 1.000h e 1.200h) e referências de conselhos de classe."
            ),
        ),
        LegalCitation(
            norma="Lei nº 11.892/2008 e Plataforma Nilo Peçanha / Censo Escolar INEP",
            dispositivo="Rede Federal de Educação Profissional, Científica e Tecnológica",
            url_oficial="https://www.gov.br/mec/pt-br/pnp",
            resumo=(
                "Regula Institutos Federais, CEFETs e Colégio Pedro II e sistematiza ofertas nas "
                "formas Integrada, Concomitante, Subsequente e PROEJA."
            ),
        ),
        LegalCitation(
            norma="Centro Paula Souza - Vestibulinho ETEC/SP",
            dispositivo="Tabelas públicas de demanda por curso e unidade",
            url_oficial="https://vestibulinho.etec.sp.gov.br/demanda/",
            resumo=(
                "Referências históricas públicas de concorrência (candidatos por vaga) no "
                "Vestibulinho das Escolas Técnicas Estaduais de SP."
            ),
        ),
    ]

    no_match = (
        (uf_target is not None and not uf_idx_set)
        or (mun_fold is not None and not mun_idx_set)
        or (esc_fold is not None and not esc_idx_set)
        or (cur_fold is not None and not cur_idx_set)
        or (eixo_fold is not None and not eixo_idx_set)
    )
    if no_match:
        return CatalogoTecnicoResult(
            origem_catalogo=origem_catalogo,
            sha256_catalogo=sha256_catalogo,
            ano_censo=int(catalog.get("ano_censo", 2024)),
            total_ofertas_filtradas=0,
            ofertas=[],
            alertas=["Nenhuma oferta técnica encontrada para os filtros informados."],
            citacoes_legais=citacoes,
            aviso_legal=AVISO_LEGAL_CATALOGOS,
        )

    matched_rows: list[tuple[int, list[Any]]] = []
    for row in catalog.get("ofertas", []):
        rede_code = int(row[2])
        if rede_target is not None and rede_code != rede_target:
            continue
        uf_idx = int(row[4])
        if uf_target is not None and uf_idx not in uf_idx_set:
            continue
        mun_idx = int(row[3])
        if mun_fold is not None and mun_idx not in mun_idx_set:
            continue
        esc_idx = int(row[1])
        if esc_fold is not None and esc_idx not in esc_idx_set:
            continue
        cur_idx = int(row[7])
        if cur_fold is not None and cur_idx not in cur_idx_set:
            continue
        eixo_idx = int(row[5])
        if eixo_fold is not None and eixo_idx not in eixo_idx_set:
            continue
        mod_mask = int(row[8])
        if mod_bit_target is not None and (mod_mask & mod_bit_target) == 0:
            continue
        matched_rows.append((rede_code, row))

    matched_rows.sort(
        key=lambda pair: (
            pair[0],
            -int(pair[1][9]),
            t_ufs[int(pair[1][4])],
            t_muns[int(pair[1][3])],
            t_escolas[int(pair[1][1])],
            t_cursos[int(pair[1][7])],
            int(pair[1][0]),
        )
    )

    items: list[CatalogoTecnicoItem] = []
    for rede_code, row in matched_rows[: entrada.limite]:
        rede_str = _REDE_BY_CODE[rede_code]
        cur_idx = int(row[7])
        curso_nome = t_cursos[cur_idx]
        cons_idx = int(curso_conselho[cur_idx]) if cur_idx < len(curso_conselho) else 0
        conselho = t_conselhos[cons_idx] if cons_idx < len(t_conselhos) else "Conforme edital"
        dem_faixa, dem_per = (
            _lookup_etec_demanda(curso_nome, etec_demanda) if rede_str == "etec" else (None, None)
        )
        items.append(
            CatalogoTecnicoItem(
                co_entidade=int(row[0]),
                escola=t_escolas[int(row[1])],
                rede=rede_str,
                municipio=t_muns[int(row[3])],
                uf=t_ufs[int(row[4])],
                eixo_tecnologico=t_eixos[int(row[5])],
                co_curso_cnct=int(row[6]),
                curso=curso_nome,
                modalidades=_decode_modalidades(int(row[8])),
                matriculas_censo=int(row[9]),
                carga_horaria_minima_cnct=int(row[10]),
                conselho_classe=conselho,
                demanda_etec_referencia=dem_faixa,
                demanda_etec_periodo=dem_per,
            )
        )

    alertas: list[str] = []
    if not items:
        alertas.append("Nenhuma oferta técnica encontrada para os filtros informados.")

    return CatalogoTecnicoResult(
        origem_catalogo=origem_catalogo,
        sha256_catalogo=sha256_catalogo,
        ano_censo=int(catalog.get("ano_censo", 2024)),
        total_ofertas_filtradas=len(matched_rows),
        ofertas=items,
        alertas=alertas,
        citacoes_legais=citacoes,
        aviso_legal=AVISO_LEGAL_CATALOGOS,
    )


def consultar_catalogo_tecnico(
    entrada: CatalogoTecnicoInput,
    *,
    catalog_path: Path | None = None,
    cache_dir: Path | None = None,
) -> CatalogoTecnicoResult:
    """Carrega catálogo Técnico/CNCT (cache SHA-256 ou embutido) e executa a busca."""
    catalog, manifest, origem = load_tecnico_catalog(
        catalog_path=catalog_path,
        cache_dir=cache_dir,
    )
    return consultar_catalogo_tecnico_com_catalogo(
        entrada,
        catalog,
        origem_catalogo=origem,
        sha256_catalogo=manifest.sha256,
    )


__all__ = [
    "CatalogoTecnicoInput",
    "CatalogoTecnicoItem",
    "CatalogoTecnicoResult",
    "ModalidadeTecnicaFiltro",
    "RedeTecnicaFiltro",
    "consultar_catalogo_tecnico",
    "consultar_catalogo_tecnico_com_catalogo",
]
