"""Consulta determinística e offline ao catálogo estadual de Escolas Básicas (Censo + IDEB)."""

from __future__ import annotations

import unicodedata
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from estudante_br.core.citations import AVISO_LEGAL_CATALOGOS, LegalCitation
from estudante_br.core.snapshot import EscolasUfEntry, load_escolas_uf
from estudante_br.core.zero_pii import StrictZeroPIIModel

RedeEscolaFiltro = Literal["todas", "federal", "estadual", "municipal", "privada"]
EtapaEscolaFiltro = Literal[
    "todas",
    "creche",
    "pre_escola",
    "fund_ai",
    "fund_af",
    "medio",
    "eja",
    "profissional",
    "especial",
    "noturno",
    "integral",
]
LocalizacaoFiltro = Literal["todas", "urbana", "rural"]
OrdenacaoEscola = Literal["relevancia", "ideb_em", "ideb_af", "ideb_ai", "matriculas", "nome"]

_REDE_BY_CODE: dict[int, Literal["federal", "estadual", "municipal", "privada"]] = {
    1: "federal",
    2: "estadual",
    3: "municipal",
    4: "privada",
}
_CODE_BY_REDE: dict[str, int] = {v: k for k, v in _REDE_BY_CODE.items()}

_LOC_BY_CODE: dict[int, Literal["urbana", "rural"]] = {
    1: "urbana",
    2: "rural",
}
_CODE_BY_LOC: dict[str, int] = {v: k for k, v in _LOC_BY_CODE.items()}

ETAPA_BIT_LABELS: tuple[tuple[str, int, str], ...] = (
    ("creche", 1, "Creche"),
    ("pre_escola", 2, "Pré-escola"),
    ("fund_ai", 4, "Fundamental Anos Iniciais"),
    ("fund_af", 8, "Fundamental Anos Finais"),
    ("medio", 16, "Ensino Médio"),
    ("eja", 32, "EJA"),
    ("profissional", 64, "Educação Profissional"),
    ("especial", 128, "Educação Especial"),
    ("noturno", 256, "Turno Noturno"),
    ("integral", 512, "Tempo Integral"),
)
_ETAPA_MASK_BY_KEY: dict[str, int] = {key: bit for key, bit, _ in ETAPA_BIT_LABELS}

RECURSO_BIT_LABELS: tuple[tuple[int, str], ...] = (
    (1, "Sala de Atendimento Educacional Especializado (AEE)"),
    (2, "Acessibilidade física"),
    (4, "Biblioteca ou sala de leitura"),
    (8, "Internet para alunos"),
    (16, "Quadra de esportes"),
    (32, "Alimentação escolar"),
    (64, "Psicólogo escolar"),
    (128, "Assistente social escolar"),
    (256, "Tradutor e intérprete de Libras"),
    (512, "Revisor de Braille"),
)

BIT_AEE = 1
BIT_ACESSIBILIDADE = 2
BIT_BIBLIOTECA = 4
BIT_INTERNET = 8
BIT_QUADRA = 16
BIT_PSICOLOGO = 64
BIT_ASSIST_SOCIAL = 128


def _fold_text(value: str) -> str:
    cleaned = " ".join(value.strip().upper().split())
    nfkd = unicodedata.normalize("NFKD", cleaned)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _decode_mask(mask: int, table: tuple[tuple[int, str], ...]) -> list[str]:
    return [label for bit, label in table if (mask & bit) != 0]


def _decode_etapas(mask: int) -> list[str]:
    return [label for _key, bit, label in ETAPA_BIT_LABELS if (mask & bit) != 0]


class EscolasBuscaInput(StrictZeroPIIModel):
    """Filtros anônimos para busca em escolas de Educação Básica por UF."""

    uf: str = Field(
        min_length=2,
        max_length=2,
        description="Sigla obrigatória da UF (ex.: DF, SP, BA) para shard estadual.",
    )
    municipio_busca: str | None = Field(
        default=None,
        max_length=120,
        description="Filtro textual por município (insensível a acentos).",
    )
    termo_busca: str | None = Field(
        default=None,
        max_length=120,
        description="Busca por nome da escola, bairro ou código INEP.",
    )
    rede: RedeEscolaFiltro = Field(
        default="todas",
        description="Rede: todas, federal, estadual (inclui DF), municipal ou privada.",
    )
    etapa: EtapaEscolaFiltro = Field(
        default="todas",
        description="Etapa/modalidade ou turno/jornada integral.",
    )
    localizacao: LocalizacaoFiltro = Field(
        default="todas",
        description="Localização: todas, urbana ou rural.",
    )
    apenas_aee: bool = Field(
        default=False,
        description="Filtrar escolas com sala de Atendimento Educacional Especializado.",
    )
    apenas_acessibilidade: bool = Field(
        default=False,
        description="Filtrar escolas com recursos de acessibilidade física.",
    )
    apenas_biblioteca: bool = Field(
        default=False,
        description="Filtrar escolas com biblioteca ou sala de leitura.",
    )
    apenas_internet_alunos: bool = Field(
        default=False,
        description="Filtrar escolas com internet disponível para estudantes.",
    )
    apenas_quadra: bool = Field(
        default=False,
        description="Filtrar escolas com quadra de esportes.",
    )
    apenas_apoio_psicossocial: bool = Field(
        default=False,
        description="Filtrar escolas com psicólogo ou assistente social (Lei 13.935/2019).",
    )
    apenas_com_ideb: bool = Field(
        default=False,
        description="Retornar apenas escolas com IDEB observado divulgado.",
    )
    ordenar_por: OrdenacaoEscola = Field(
        default="relevancia",
        description="Ordenação determinística dos resultados.",
    )
    limite: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Quantidade máxima de escolas retornadas.",
    )

    @model_validator(mode="after")
    def _normalize_uf(self) -> EscolasBuscaInput:
        cleaned = self.uf.strip().upper()
        if len(cleaned) != 2 or not cleaned.isalpha():
            raise ValueError("Informe uma sigla de UF válida com 2 letras (ex.: DF, SP, MG).")
        object.__setattr__(self, "uf", cleaned)
        return self


class EscolaBasicaItem(BaseModel):
    """Resumo institucional anônimo de escola básica no Censo Escolar + IDEB."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    co_entidade: int
    escola: str
    municipio: str
    bairro: str | None
    uf: str
    rede: Literal["federal", "estadual", "municipal", "privada"]
    localizacao: Literal["urbana", "rural"]
    etapas: list[str]
    recursos: list[str]
    matriculas_basica: int
    ideb_ai_2025: float | None = None
    ideb_ai_2023: float | None = None
    ideb_af_2025: float | None = None
    ideb_af_2023: float | None = None
    ideb_em_2025: float | None = None
    ideb_em_2023: float | None = None
    ideb_melhor_2025: float | None = None
    possui_ideb: bool = False


class EscolasBuscaResult(BaseModel):
    """Resultado determinístico da consulta ao shard estadual de Educação Básica."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    uf: str
    origem_catalogo: str
    sha256_shard: str
    ano_censo: int
    ano_ideb: int
    total_escolas_uf: int
    total_escolas_filtradas: int
    total_com_ideb: int = 0
    escolas: list[EscolaBasicaItem]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    aviso_legal: str


def _citacoes_escolas() -> list[LegalCitation]:
    return [
        LegalCitation(
            norma="Lei nº 9.394/1996 (LDB)",
            dispositivo="Art. 4º e Art. 9º, V",
            resumo=(
                "Direito à educação básica obrigatória e coleta nacional oficial do Censo Escolar."
            ),
            url_oficial="https://www.planalto.gov.br/ccivil_03/leis/l9394.htm",
        ),
        LegalCitation(
            norma="Lei nº 13.146/2015 (LBI)",
            dispositivo="Art. 28",
            resumo=(
                "Sistema educacional inclusivo, AEE e acessibilidade arquitetônica e em Libras."
            ),
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2015/lei/l13146.htm",
        ),
        LegalCitation(
            norma="Lei nº 13.935/2019",
            dispositivo="Art. 1º",
            resumo=(
                "Prestação de serviços de psicologia e serviço social nas redes públicas "
                "de educação básica."
            ),
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2019/lei/l13935.htm",
        ),
        LegalCitation(
            norma="Decreto nº 6.094/2007 (Plano de Metas / IDEB)",
            dispositivo="Art. 3º",
            resumo="Cálculo oficial do IDEB pelo INEP a partir de aprovação escolar e SAEB.",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2007-2010/2007/decreto/d6094.htm",
        ),
    ]


def _extract_ideb_max_2025(ideb: list[float | None] | None) -> float | None:
    if not ideb:
        return None
    candidates: list[float] = []
    for idx in (0, 2, 4):
        if idx < len(ideb):
            val = ideb[idx]
            if val is not None:
                candidates.append(float(val))
    if not candidates:
        return None
    return max(candidates)


def buscar_escolas_com_catalogo(
    entrada: EscolasBuscaInput,
    shard_data: dict[str, Any],
    *,
    uf_entry: EscolasUfEntry | None = None,
    origem_catalogo: str = "shard-local",
) -> EscolasBuscaResult:
    """Filtra e ordena escolas de Educação Básica em shard estadual Censo + IDEB."""
    shard_uf = str(shard_data.get("uf") or entrada.uf).strip().upper()
    if shard_uf != entrada.uf:
        raise ValueError(f"Shard carregado ({shard_uf}) diverge da UF solicitada ({entrada.uf}).")

    tables = shard_data.get("tables", {})
    t_muns: list[str] = list(tables.get("municipios", []))
    t_bairros: list[str] = list(tables.get("bairros", []))
    rows: list[list[Any]] = list(shard_data.get("escolas", []))

    mun_fold = _fold_text(entrada.municipio_busca) if entrada.municipio_busca else None
    mun_idx_set = (
        {idx for idx, m in enumerate(t_muns) if mun_fold in _fold_text(m)}
        if mun_fold is not None
        else None
    )
    termo_fold = _fold_text(entrada.termo_busca) if entrada.termo_busca else None
    bairro_idx_set = (
        {idx for idx, b in enumerate(t_bairros) if termo_fold in _fold_text(b)}
        if termo_fold is not None
        else None
    )

    rede_target = _CODE_BY_REDE.get(entrada.rede) if entrada.rede != "todas" else None
    etapa_bit = _ETAPA_MASK_BY_KEY.get(entrada.etapa) if entrada.etapa != "todas" else None
    loc_target = _CODE_BY_LOC.get(entrada.localizacao) if entrada.localizacao != "todas" else None

    required_rec_bits = 0
    if entrada.apenas_aee:
        required_rec_bits |= BIT_AEE
    if entrada.apenas_acessibilidade:
        required_rec_bits |= BIT_ACESSIBILIDADE
    if entrada.apenas_biblioteca:
        required_rec_bits |= BIT_BIBLIOTECA
    if entrada.apenas_internet_alunos:
        required_rec_bits |= BIT_INTERNET
    if entrada.apenas_quadra:
        required_rec_bits |= BIT_QUADRA

    matched: list[tuple[list[Any], str, str | None, float | None]] = []
    for row in rows:
        if len(row) < 10:
            continue
        if rede_target is not None and int(row[4]) != rede_target:
            continue
        if loc_target is not None and int(row[5]) != loc_target:
            continue
        mun_idx = int(row[2])
        if mun_idx_set is not None and mun_idx not in mun_idx_set:
            continue
        etapas_mask = int(row[6])
        if etapa_bit is not None and (etapas_mask & etapa_bit) == 0:
            continue
        rec_mask = int(row[7])
        if required_rec_bits and (rec_mask & required_rec_bits) != required_rec_bits:
            continue
        if (
            entrada.apenas_apoio_psicossocial
            and (rec_mask & (BIT_PSICOLOGO | BIT_ASSIST_SOCIAL)) == 0
        ):
            continue

        ideb = row[9]
        if entrada.apenas_com_ideb and ideb is None:
            continue

        co_ent = int(row[0])
        nome_escola = str(row[1])
        bairro_idx = int(row[3])
        if termo_fold is not None:
            in_nome = termo_fold in _fold_text(nome_escola)
            in_cod = termo_fold in str(co_ent)
            in_bairro = (
                bairro_idx >= 0 and bairro_idx_set is not None and bairro_idx in bairro_idx_set
            )
            if not (in_nome or in_cod or in_bairro):
                continue

        bairro_val = t_bairros[bairro_idx] if 0 <= bairro_idx < len(t_bairros) else None
        max_2025 = _extract_ideb_max_2025(ideb)
        matched.append((row, _fold_text(nome_escola), bairro_val, max_2025))

    def _sort_key(
        entry: tuple[list[Any], str, str | None, float | None],
    ) -> tuple[Any, ...]:
        row, folded_name, _bairro, max_2025 = entry
        co_ent = int(row[0])
        raw_name = str(row[1])
        qt_mat = int(row[8])
        ideb = row[9]
        if entrada.ordenar_por == "ideb_em":
            v = ideb[4] if ideb and len(ideb) > 4 and ideb[4] is not None else -1.0
            return (-float(v), -qt_mat, folded_name, raw_name, co_ent)
        if entrada.ordenar_por == "ideb_af":
            v = ideb[2] if ideb and len(ideb) > 2 and ideb[2] is not None else -1.0
            return (-float(v), -qt_mat, folded_name, raw_name, co_ent)
        if entrada.ordenar_por == "ideb_ai":
            v = ideb[0] if ideb and len(ideb) > 0 and ideb[0] is not None else -1.0
            return (-float(v), -qt_mat, folded_name, raw_name, co_ent)
        if entrada.ordenar_por == "matriculas":
            return (-qt_mat, folded_name, raw_name, co_ent)
        if entrada.ordenar_por == "nome":
            return (folded_name, raw_name, co_ent)
        best = max_2025 if max_2025 is not None else -1.0
        return (-float(best), -qt_mat, folded_name, raw_name, co_ent)

    matched.sort(key=_sort_key)

    items: list[EscolaBasicaItem] = []
    for row, _folded, bairro_val, max_2025 in matched[: entrada.limite]:
        ideb = row[9]
        items.append(
            EscolaBasicaItem(
                co_entidade=int(row[0]),
                escola=str(row[1]),
                municipio=t_muns[int(row[2])],
                bairro=bairro_val,
                uf=shard_uf,
                rede=_REDE_BY_CODE.get(int(row[4]), "privada"),
                localizacao=_LOC_BY_CODE.get(int(row[5]), "urbana"),
                etapas=_decode_etapas(int(row[6])),
                recursos=_decode_mask(int(row[7]), RECURSO_BIT_LABELS),
                matriculas_basica=int(row[8]),
                ideb_ai_2025=ideb[0] if ideb and len(ideb) > 0 else None,
                ideb_ai_2023=ideb[1] if ideb and len(ideb) > 1 else None,
                ideb_af_2025=ideb[2] if ideb and len(ideb) > 2 else None,
                ideb_af_2023=ideb[3] if ideb and len(ideb) > 3 else None,
                ideb_em_2025=ideb[4] if ideb and len(ideb) > 4 else None,
                ideb_em_2023=ideb[5] if ideb and len(ideb) > 5 else None,
                ideb_melhor_2025=max_2025,
                possui_ideb=ideb is not None,
            )
        )

    alertas: list[str] = []
    if not items:
        alertas.append(f"Nenhuma escola encontrada em {shard_uf} para os filtros informados.")

    total_com_ideb = sum(1 for row, *_ in matched if row[9] is not None)

    return EscolasBuscaResult(
        uf=shard_uf,
        origem_catalogo=origem_catalogo,
        sha256_shard=uf_entry.sha256 if uf_entry is not None else "",
        ano_censo=int(shard_data.get("ano_censo", 2024)),
        ano_ideb=int(shard_data.get("ano_ideb", 2025)),
        total_escolas_uf=len(rows),
        total_escolas_filtradas=len(matched),
        total_com_ideb=total_com_ideb,
        escolas=items,
        alertas=alertas,
        citacoes_legais=_citacoes_escolas(),
        aviso_legal=AVISO_LEGAL_CATALOGOS,
    )


def buscar_escolas_basica(
    entrada: EscolasBuscaInput,
    *,
    catalog_path: Path | None = None,
    cache_dir: Path | None = None,
) -> EscolasBuscaResult:
    """Carrega o shard estadual verificado via SHA-256 e executa a busca offline."""
    shard_data, uf_entry, origem = load_escolas_uf(
        entrada.uf,
        catalog_path=catalog_path,
        cache_dir=cache_dir,
    )
    return buscar_escolas_com_catalogo(
        entrada,
        shard_data,
        uf_entry=uf_entry,
        origem_catalogo=origem,
    )


__all__ = [
    "BIT_ACESSIBILIDADE",
    "BIT_AEE",
    "BIT_ASSIST_SOCIAL",
    "BIT_BIBLIOTECA",
    "BIT_INTERNET",
    "BIT_PSICOLOGO",
    "BIT_QUADRA",
    "ETAPA_BIT_LABELS",
    "RECURSO_BIT_LABELS",
    "EscolaBasicaItem",
    "EscolasBuscaInput",
    "EscolasBuscaResult",
    "EtapaEscolaFiltro",
    "LocalizacaoFiltro",
    "OrdenacaoEscola",
    "RedeEscolaFiltro",
    "buscar_escolas_basica",
    "buscar_escolas_com_catalogo",
]
