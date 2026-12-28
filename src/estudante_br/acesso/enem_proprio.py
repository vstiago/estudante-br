"""Motor determinístico 'ENEM fora do SISU' (ENEM-USP, Enem-Unicamp, Unesp-Enem e guias)."""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import unicodedata
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from importlib import resources
from typing import Any, Literal, NoReturn, TypeGuard

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from estudante_br.core.citations import (
    AVISO_LEGAL_ENEM_PROPRIO,
    LegalCitation,
)
from estudante_br.core.snapshot import (
    ENEM_PROPRIO_CATALOG_FILENAME,
    ENEM_PROPRIO_MANIFEST_FILENAME,
    EnemProprioManifest,
)
from estudante_br.core.zero_pii import StrictZeroPIIModel
from estudante_br.sisu.engine import NotasEnemEdicao

EnemEdicaoInput = NotasEnemEdicao

ENEM_PROPRIO_SCHEMA = "enem-proprio-v1"
EXPECTED_INSTITUICAO_FIELDS: tuple[str, ...] = (
    "id",
    "ies_sigla",
    "titulo",
    "banca",
    "uf",
    "status_catalogo",
    "vagas_total",
    "inscricoes_inicio",
    "inscricoes_fim",
    "taxa_inscricao_centavos",
    "edicoes_aceitas",
    "max_opcoes",
    "permite_ampla_concorrencia",
    "redacao_padronizada",
    "modalidades",
    "media_minima_geral_sem_pesos",
    "exige_redacao_positiva",
    "url_oficial",
    "notas_normativas",
    "modalidades_detalhes",
)
EXPECTED_OFERTA_FIELDS: tuple[str, ...] = (
    "id",
    "inst_idx",
    "curso",
    "campus",
    "unidade",
    "turno",
    "grande_area",
    "peso_cn",
    "peso_ch",
    "peso_lc",
    "peso_mt",
    "peso_red",
    "min_cn",
    "min_ch",
    "min_lc",
    "min_mt",
    "min_red",
    "min_geral",
    "vagas_ref",
    "referencia_corte_ac",
)

_QUANT_2 = Decimal("0.01")
_ZERO = Decimal("0")
_FIVE = Decimal("5")
_OBJECTIVE_ZERO_ELIMINATES_IDS: frozenset[str] = frozenset({"enem_unicamp", "unesp_enem"})


def _is_strict_int(value: Any) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_strict_number(value: Any) -> TypeGuard[int | float]:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _reject_json_constant(token: str) -> NoReturn:
    raise ValueError(f"Constante JSON não permitida no catálogo enem-proprio: {token!r}.")


def _fold_text(value: str) -> str:
    cleaned = " ".join(value.strip().upper().split())
    nfkd = unicodedata.normalize("NFKD", cleaned)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _q2(value: Decimal) -> Decimal:
    return value.quantize(_QUANT_2, rounding=ROUND_HALF_UP)


def _dec(value: int | float | str | Decimal) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _format_brl_from_centavos(centavos: int | None) -> str | None:
    if centavos is None:
        return None
    neg = centavos < 0
    abs_val = -centavos if neg else centavos
    reais = abs_val // 100
    cents = abs_val % 100
    reais_str = f"{reais:,}".replace(",", ".")
    prefix = "-" if neg else ""
    return f"R$ {prefix}{reais_str},{cents:02d}"


def _format_decimal_plain(value: Decimal) -> str:
    """Formata Decimal preservando casas significativas acima de 2 (evita 500.00 < 500.00)."""
    raw = format(value, "f")
    if "." not in raw:
        return f"{raw}.00"
    int_part, frac_part = raw.split(".", 1)
    trimmed = frac_part.rstrip("0")
    if len(trimmed) < 2:
        trimmed = trimmed.ljust(2, "0")
    return f"{int_part}.{trimmed}"


def _resolve_str(strings: list[str], idx: Any, context: str) -> str:
    if not _is_strict_int(idx) or not (0 <= idx < len(strings)):
        raise ValueError(f"Índice de string interning inválido em {context}: {idx!r}.")
    return strings[idx]


def _resolve_str_opt(strings: list[str], idx: Any, context: str) -> str | None:
    if idx is None:
        return None
    return _resolve_str(strings, idx, context)


def _validate_score_opt_dec(value: Any, context: str) -> Decimal | None:
    if value is None:
        return None
    if not _is_strict_number(value) or not (0 <= value <= 1000):
        raise ValueError(f"Nota inválida (0..1000 ou null) em {context}: {value!r}.")
    return _dec(value)


def _validate_peso_dec(value: Any, context: str) -> Decimal:
    if not _is_strict_number(value) or value <= 0:
        raise ValueError(f"Peso inválido (> 0) em {context}: {value!r}.")
    return _dec(value)


class InstituicaoDecodificada(BaseModel):
    """Instituição decodificada do catálogo compacto enem-proprio-v1."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    ies_sigla: str
    titulo: str
    banca: str
    uf: str
    status_catalogo: Literal["ativo", "guia_extensivel"]
    vagas_total: int | None
    inscricoes_inicio: str | None
    inscricoes_fim: str | None
    taxa_inscricao_centavos: int | None
    edicoes_aceitas: list[int]
    max_opcoes: int | None
    permite_ampla_concorrencia: bool
    redacao_padronizada: bool
    modalidades: list[str]
    media_minima_geral_sem_pesos: Decimal | None
    exige_redacao_positiva: bool
    url_oficial: str
    notas_normativas: str
    modalidades_detalhes: dict[str, str]


class OfertaDecodificada(BaseModel):
    """Oferta de curso decodificada do catálogo compacto enem-proprio-v1."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    inst_idx: int
    curso: str
    campus: str
    unidade: str | None
    turno: str
    grande_area: Literal["Biológicas", "Exatas", "Humanas"]
    peso_cn: Decimal
    peso_ch: Decimal
    peso_lc: Decimal
    peso_mt: Decimal
    peso_red: Decimal
    min_cn: Decimal | None
    min_ch: Decimal | None
    min_lc: Decimal | None
    min_mt: Decimal | None
    min_red: Decimal | None
    min_geral: Decimal | None
    vagas_ref: int | None
    referencia_corte_ac: Decimal | None


class CatalogoEnemProprioDecodificado(BaseModel):
    """Catálogo enem-proprio-v1 decodificado com string interning validado."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_name: str
    schema_version: str
    generated_at: str
    fonte: str
    nota: str
    instituicoes: list[InstituicaoDecodificada]
    ofertas: list[OfertaDecodificada]


def decode_enem_proprio_catalog(raw_catalog: dict[str, Any]) -> CatalogoEnemProprioDecodificado:
    """Decodifica catálogo compacto enem-proprio-v1 validando limites de string interning."""
    if not isinstance(raw_catalog, dict):
        raise ValueError("Catálogo enem-proprio deve ser um objeto JSON.")
    if raw_catalog.get("schema") != ENEM_PROPRIO_SCHEMA:
        raise ValueError(
            f"Schema inválido no catálogo enem-proprio: {raw_catalog.get('schema')!r}."
        )
    inst_fields = raw_catalog.get("instituicao_fields")
    if not isinstance(inst_fields, list) or tuple(inst_fields) != EXPECTED_INSTITUICAO_FIELDS:
        raise ValueError("Campos 'instituicao_fields' divergentes do schema enem-proprio-v1.")
    of_fields = raw_catalog.get("oferta_fields")
    if not isinstance(of_fields, list) or tuple(of_fields) != EXPECTED_OFERTA_FIELDS:
        raise ValueError("Campos 'oferta_fields' divergentes do schema enem-proprio-v1.")

    strings_raw = raw_catalog.get("strings")
    if not isinstance(strings_raw, list):
        raise ValueError("Tabela 'strings' ausente ou inválida no catálogo enem-proprio.")
    strings: list[str] = []
    for pos, item in enumerate(strings_raw):
        if not isinstance(item, str) or not item or item != item.strip() or "\x00" in item:
            raise ValueError(f"String inválida em strings[{pos}]: {item!r}.")
        strings.append(item)

    raw_insts = raw_catalog.get("instituicoes")
    if not isinstance(raw_insts, list) or not raw_insts:
        raise ValueError("Lista 'instituicoes' ausente ou vazia no catálogo enem-proprio.")

    instituicoes: list[InstituicaoDecodificada] = []
    for pos, row in enumerate(raw_insts):
        ctx = f"instituicoes[{pos}]"
        if not isinstance(row, list) or len(row) != len(EXPECTED_INSTITUICAO_FIELDS):
            raise ValueError(f"Linha inválida em {ctx}.")

        status = _resolve_str(strings, row[5], f"{ctx}.status_catalogo")
        if status not in ("ativo", "guia_extensivel"):
            raise ValueError(f"status_catalogo inválido em {ctx}: {status!r}.")
        status_lit: Literal["ativo", "guia_extensivel"] = (
            "ativo" if status == "ativo" else "guia_extensivel"
        )

        vagas_total = row[6]
        if vagas_total is not None and (not _is_strict_int(vagas_total) or vagas_total < 0):
            raise ValueError(f"vagas_total inválido em {ctx}: {vagas_total!r}.")

        taxa = row[9]
        if taxa is not None and (not _is_strict_int(taxa) or taxa < 0):
            raise ValueError(f"taxa_inscricao_centavos inválida em {ctx}: {taxa!r}.")

        edicoes_raw = row[10]
        if not isinstance(edicoes_raw, list):
            raise ValueError(f"edicoes_aceitas inválida em {ctx}.")
        edicoes: list[int] = []
        for yr in edicoes_raw:
            if not _is_strict_int(yr) or not (2000 <= yr <= 2100) or yr in edicoes:
                raise ValueError(f"Ano inválido ou duplicado em {ctx}.edicoes_aceitas: {yr!r}.")
            edicoes.append(yr)

        max_opcoes = row[11]
        if max_opcoes is not None and (not _is_strict_int(max_opcoes) or max_opcoes < 1):
            raise ValueError(f"max_opcoes inválido em {ctx}: {max_opcoes!r}.")

        permite_ac = row[12]
        red_pad = row[13]
        exige_red = row[16]
        if not isinstance(permite_ac, bool):
            raise ValueError(f"permite_ampla_concorrencia deve ser bool em {ctx}.")
        if not isinstance(red_pad, bool):
            raise ValueError(f"redacao_padronizada deve ser bool em {ctx}.")
        if not isinstance(exige_red, bool):
            raise ValueError(f"exige_redacao_positiva deve ser bool em {ctx}.")

        mods_raw = row[14]
        if not isinstance(mods_raw, list):
            raise ValueError(f"modalidades inválida em {ctx}.")
        modalidades = [
            _resolve_str(strings, m_idx, f"{ctx}.modalidades[{mi}]")
            for mi, m_idx in enumerate(mods_raw)
        ]

        det_raw = row[19]
        if not isinstance(det_raw, list):
            raise ValueError(f"modalidades_detalhes inválida em {ctx}.")
        detalhes: dict[str, str] = {}
        for di, pair in enumerate(det_raw):
            if not isinstance(pair, list) or len(pair) != 2:
                raise ValueError(f"Par inválido em {ctx}.modalidades_detalhes[{di}].")
            mk = _resolve_str(strings, pair[0], f"{ctx}.modalidades_detalhes[{di}][0]")
            mv = _resolve_str(strings, pair[1], f"{ctx}.modalidades_detalhes[{di}][1]")
            if mk in detalhes:
                raise ValueError(f"Chave duplicada em {ctx}.modalidades_detalhes: {mk!r}.")
            detalhes[mk] = mv

        instituicoes.append(
            InstituicaoDecodificada(
                id=_resolve_str(strings, row[0], f"{ctx}.id"),
                ies_sigla=_resolve_str(strings, row[1], f"{ctx}.ies_sigla"),
                titulo=_resolve_str(strings, row[2], f"{ctx}.titulo"),
                banca=_resolve_str(strings, row[3], f"{ctx}.banca"),
                uf=_resolve_str(strings, row[4], f"{ctx}.uf"),
                status_catalogo=status_lit,
                vagas_total=vagas_total,
                inscricoes_inicio=_resolve_str_opt(strings, row[7], f"{ctx}.inscricoes_inicio"),
                inscricoes_fim=_resolve_str_opt(strings, row[8], f"{ctx}.inscricoes_fim"),
                taxa_inscricao_centavos=taxa,
                edicoes_aceitas=edicoes,
                max_opcoes=max_opcoes,
                permite_ampla_concorrencia=permite_ac,
                redacao_padronizada=red_pad,
                modalidades=modalidades,
                media_minima_geral_sem_pesos=_validate_score_opt_dec(
                    row[15], f"{ctx}.media_minima_geral_sem_pesos"
                ),
                exige_redacao_positiva=exige_red,
                url_oficial=_resolve_str(strings, row[17], f"{ctx}.url_oficial"),
                notas_normativas=_resolve_str(strings, row[18], f"{ctx}.notas_normativas"),
                modalidades_detalhes=detalhes,
            )
        )

    raw_ofertas = raw_catalog.get("ofertas")
    if not isinstance(raw_ofertas, list):
        raise ValueError("Lista 'ofertas' ausente ou inválida no catálogo enem-proprio.")

    ofertas: list[OfertaDecodificada] = []
    for pos, row in enumerate(raw_ofertas):
        ctx = f"ofertas[{pos}]"
        if not isinstance(row, list) or len(row) != len(EXPECTED_OFERTA_FIELDS):
            raise ValueError(f"Linha inválida em {ctx}.")
        inst_idx = row[1]
        if not _is_strict_int(inst_idx) or not (0 <= inst_idx < len(instituicoes)):
            raise ValueError(f"inst_idx fora dos limites em {ctx}: {inst_idx!r}.")
        grande_area = _resolve_str(strings, row[6], f"{ctx}.grande_area")
        if grande_area not in ("Biológicas", "Exatas", "Humanas"):
            raise ValueError(f"grande_area inválida em {ctx}: {grande_area!r}.")
        area_lit: Literal["Biológicas", "Exatas", "Humanas"]
        if grande_area == "Biológicas":
            area_lit = "Biológicas"
        elif grande_area == "Exatas":
            area_lit = "Exatas"
        else:
            area_lit = "Humanas"

        vagas_ref = row[18]
        if vagas_ref is not None and (not _is_strict_int(vagas_ref) or vagas_ref < 0):
            raise ValueError(f"vagas_ref inválido em {ctx}: {vagas_ref!r}.")

        ofertas.append(
            OfertaDecodificada(
                id=_resolve_str(strings, row[0], f"{ctx}.id"),
                inst_idx=inst_idx,
                curso=_resolve_str(strings, row[2], f"{ctx}.curso"),
                campus=_resolve_str(strings, row[3], f"{ctx}.campus"),
                unidade=_resolve_str_opt(strings, row[4], f"{ctx}.unidade"),
                turno=_resolve_str(strings, row[5], f"{ctx}.turno"),
                grande_area=area_lit,
                peso_cn=_validate_peso_dec(row[7], f"{ctx}.peso_cn"),
                peso_ch=_validate_peso_dec(row[8], f"{ctx}.peso_ch"),
                peso_lc=_validate_peso_dec(row[9], f"{ctx}.peso_lc"),
                peso_mt=_validate_peso_dec(row[10], f"{ctx}.peso_mt"),
                peso_red=_validate_peso_dec(row[11], f"{ctx}.peso_red"),
                min_cn=_validate_score_opt_dec(row[12], f"{ctx}.min_cn"),
                min_ch=_validate_score_opt_dec(row[13], f"{ctx}.min_ch"),
                min_lc=_validate_score_opt_dec(row[14], f"{ctx}.min_lc"),
                min_mt=_validate_score_opt_dec(row[15], f"{ctx}.min_mt"),
                min_red=_validate_score_opt_dec(row[16], f"{ctx}.min_red"),
                min_geral=_validate_score_opt_dec(row[17], f"{ctx}.min_geral"),
                vagas_ref=vagas_ref,
                referencia_corte_ac=_validate_score_opt_dec(row[19], f"{ctx}.referencia_corte_ac"),
            )
        )

    meta_strs: dict[str, str] = {}
    for m_key in ("schema_version", "generated_at", "fonte", "nota"):
        m_val = raw_catalog.get(m_key)
        if not isinstance(m_val, str):
            raise ValueError(f"Metadado '{m_key}' ausente ou não textual no catálogo enem-proprio.")
        meta_strs[m_key] = m_val

    return CatalogoEnemProprioDecodificado(
        schema_name=ENEM_PROPRIO_SCHEMA,
        schema_version=meta_strs["schema_version"],
        generated_at=meta_strs["generated_at"],
        fonte=meta_strs["fonte"],
        nota=meta_strs["nota"],
        instituicoes=instituicoes,
        ofertas=ofertas,
    )


@lru_cache(maxsize=1)
def load_enem_proprio_catalog() -> tuple[CatalogoEnemProprioDecodificado, EnemProprioManifest]:
    """Carrega e valida SHA-256 do catálogo offline enem-proprio-v1 embutido no pacote."""
    pkg = resources.files("estudante_br.data.catalogs")
    manifest_raw = pkg.joinpath(ENEM_PROPRIO_MANIFEST_FILENAME).read_text(encoding="utf-8")
    manifest = EnemProprioManifest.model_validate_json(manifest_raw)
    gz_bytes = pkg.joinpath(ENEM_PROPRIO_CATALOG_FILENAME).read_bytes()
    actual_sha = hashlib.sha256(gz_bytes).hexdigest()
    if actual_sha != manifest.sha256:
        raise ValueError(
            "Catálogo enem-proprio embutido falhou na verificação SHA-256 "
            f"(esperado {manifest.sha256}, obtido {actual_sha})."
        )
    raw_catalog = json.loads(
        gzip.decompress(gz_bytes).decode("utf-8"),
        parse_constant=_reject_json_constant,
    )
    return decode_enem_proprio_catalog(raw_catalog), manifest


class EnemProprioInput(StrictZeroPIIModel):
    """Entrada anônima Zero-PII para simulação de processos ENEM fora do SISU."""

    edicoes_enem: list[EnemEdicaoInput] = Field(
        min_length=1,
        max_length=3,
        description="Notas das últimas edições do ENEM (2024, 2025 e/ou 2026).",
    )
    escola_publica_integral: bool = Field(
        default=False,
        description="Cursou o Ensino Médio integralmente em escola pública.",
    )
    autodeclarado_ppi: bool = Field(
        default=False,
        description="Autodeclarado preto, pardo ou indígena.",
    )
    pessoa_com_deficiencia: bool = Field(
        default=False,
        description="Pessoa com deficiência (PcD).",
    )
    pessoa_trans: bool = Field(
        default=False,
        description="Pessoa trans, travesti ou não-binária.",
    )
    instituicao: Literal["TODAS", "USP", "UNICAMP", "UNESP"] = Field(
        default="TODAS",
        description="Filtro por instituição ativa (TODAS, USP, UNICAMP ou UNESP).",
    )
    curso_busca: str = Field(
        default="",
        max_length=120,
        description="Filtro textual no nome do curso (insensível a acentos).",
    )
    campus_busca: str = Field(
        default="",
        max_length=120,
        description="Filtro textual no nome do campus ou unidade (insensível a acentos).",
    )
    grande_area: Literal["", "Biológicas", "Exatas", "Humanas"] = Field(
        default="",
        description="Filtro opcional por grande área do conhecimento.",
    )
    somente_elegiveis: bool = Field(
        default=False,
        description="Quando True, oculta ofertas em que o perfil ou notas são inelegíveis.",
    )
    limite: int = Field(
        default=60,
        ge=1,
        le=200,
        description="Quantidade máxima de ofertas retornadas.",
    )

    @field_validator("instituicao", mode="before")
    @classmethod
    def _normalize_instituicao(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @model_validator(mode="after")
    def _validate_edicoes_unicas(self) -> EnemProprioInput:
        anos = [ed.ano for ed in self.edicoes_enem]
        if len(anos) != len(set(anos)):
            raise ValueError("Informe no máximo um conjunto de notas por ano de edição do ENEM.")
        return self


class ResumoInstituicaoEnemProprio(BaseModel):
    """Resumo institucional com prazos, taxa, regras de modalidade e guias extensíveis."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    ies_sigla: str
    titulo: str
    banca: str
    uf: str
    status_catalogo: Literal["ativo", "guia_extensivel"]
    vagas_total: int | None
    inscricoes_inicio: str | None
    inscricoes_fim: str | None
    taxa_inscricao_centavos: int | None
    taxa_inscricao_brl: str | None
    edicoes_aceitas: list[int]
    max_opcoes: int | None
    permite_ampla_concorrencia: bool
    redacao_padronizada: bool
    media_minima_geral_sem_pesos: Decimal | None
    exige_redacao_positiva: bool
    modalidades_disponiveis: list[str]
    modalidades_elegiveis: list[str]
    modalidades_detalhes: dict[str, str]
    elegivel_modalidade: bool
    motivo_modalidade: str | None
    edicoes_validas: list[int]
    edicoes_descartadas: dict[str, str]
    alertas_instituicao: list[str]
    url_oficial: str
    notas_normativas: str


class ResultadoOfertaEnemProprio(BaseModel):
    """Resultado determinístico da avaliação de uma oferta fora do SISU."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    inst_id: str
    ies_sigla: str
    titulo_processo: str
    banca: str
    uf: str
    curso: str
    campus: str
    unidade: str | None
    turno: str
    grande_area: Literal["Biológicas", "Exatas", "Humanas"]
    pesos: dict[str, Decimal]
    minimos: dict[str, Decimal | None]
    media_minima_geral_sem_pesos: Decimal | None
    taxa_inscricao_centavos: int | None
    taxa_inscricao_brl: str | None
    inscricoes_inicio: str | None
    inscricoes_fim: str | None
    max_opcoes: int | None
    redacao_padronizada: bool
    melhor_edicao_ano: int | None
    nota_final: Decimal | None
    media_simples_sem_pesos: Decimal | None
    comparativo_por_edicao: dict[str, Decimal]
    modalidades_elegiveis: list[str]
    elegivel_modalidade: bool
    elegivel_nota: bool
    elegivel: bool
    motivos_inelegibilidade: list[str]
    alertas_oferta: list[str]
    vagas_ref: int | None
    referencia_corte_ac: Decimal | None
    url_oficial: str


class EnemProprioResult(BaseModel):
    """Resultado completo e determinístico da simulação 'ENEM fora do SISU'."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_catalogo: str
    schema_version: str
    catalogo_generated_at: str
    catalogo_sha256: str | None
    catalogo_fonte: str
    catalogo_nota: str
    edicoes_informadas: list[int]
    edicoes_treineiro_descartadas: list[int]
    instituicoes: list[ResumoInstituicaoEnemProprio]
    total_ofertas_avaliadas: int
    total_ofertas_elegiveis: int
    total_ofertas_filtradas: int
    ofertas: list[ResultadoOfertaEnemProprio]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    aviso_legal: str


def _avaliar_modalidades_inst(
    inst: InstituicaoDecodificada,
    entrada: EnemProprioInput,
) -> tuple[bool, list[str], str | None, list[str]]:
    """Retorna (elegivel_modalidade, modalidades_elegiveis, motivo_modalidade, alertas)."""
    alertas: list[str] = []
    taxa_brl = _format_brl_from_centavos(inst.taxa_inscricao_centavos)
    if inst.status_catalogo != "ativo":
        if inst.inscricoes_inicio and inst.inscricoes_fim:
            taxa_txt = (
                f"taxa de inscrição de {taxa_brl}" if taxa_brl is not None else "consulte a taxa"
            )
            alertas.append(
                f"{inst.titulo} ({inst.banca}): prazo próprio de inscrição "
                f"({inst.inscricoes_inicio} a {inst.inscricoes_fim}, {taxa_txt}) — "
                "consulte cronograma e regras no edital oficial."
            )
        elif taxa_brl is not None:
            alertas.append(
                f"{inst.titulo} ({inst.banca}): guia extensível com taxa de referência de "
                f"{taxa_brl} — consulte cronograma e regras no edital oficial."
            )
        return True, [], None, alertas

    if inst.inscricoes_inicio and inst.inscricoes_fim:
        taxa_txt = f"taxa de inscrição de {taxa_brl}" if taxa_brl is not None else "consulte a taxa"
        alertas.append(
            f"{inst.titulo} ({inst.banca}): prazo próprio de inscrição "
            f"({inst.inscricoes_inicio} a {inst.inscricoes_fim}, {taxa_txt}) — "
            "pode encerrar antes da abertura do SISU do MEC."
        )

    elegiveis: list[str] = []
    if inst.id == "enem_usp":
        if "AC" in inst.modalidades:
            elegiveis.append("AC")
        if entrada.escola_publica_integral and "EP" in inst.modalidades:
            elegiveis.append("EP")
        if (
            entrada.escola_publica_integral
            and entrada.autodeclarado_ppi
            and "PPI" in inst.modalidades
        ):
            elegiveis.append("PPI")
        alertas.append(
            "ENEM-USP: todos os candidatos concorrem primeiro em Ampla Concorrência (AC) "
            "antes de eventual migração para EP ou PPI."
        )
        alertas.append(
            "ENEM-USP: a escolha de até 3 opções de curso é travada antes da divulgação das "
            "notas do INEP e possui vínculo com o vestibular tradicional da FUVEST."
        )
    elif inst.id == "enem_unicamp" or not inst.permite_ampla_concorrencia:
        if entrada.escola_publica_integral and "EP" in inst.modalidades:
            elegiveis.append("EP")
        if (
            entrada.escola_publica_integral
            and entrada.autodeclarado_ppi
            and "PPI" in inst.modalidades
        ):
            elegiveis.append("PPI")
        if entrada.pessoa_com_deficiencia and "PCD" in inst.modalidades:
            elegiveis.append("PCD")
        if entrada.pessoa_trans and "TRANS" in inst.modalidades:
            elegiveis.append("TRANS")
    elif inst.id == "unesp_enem":
        if "SU" in inst.modalidades:
            elegiveis.append("SU")
        if entrada.escola_publica_integral and "SRVEBP" in inst.modalidades:
            elegiveis.append("SRVEBP")
        if (
            entrada.escola_publica_integral
            and entrada.autodeclarado_ppi
            and "SRVEBP_PPI" in inst.modalidades
        ):
            elegiveis.append("SRVEBP_PPI")
        alertas.append(
            "Unesp-Enem: seleciona automaticamente a maior nota final ponderada entre as edições "
            "válidas (não eliminadas) de ENEM 2025 e 2026 aceitas; zerar qualquer prova objetiva "
            "ou a Redação elimina, e exige média simples sem pesos >= 400 pontos (soma >= 2000,00)."
        )
    else:
        for mod in inst.modalidades:
            aplica_ac = mod in ("AC", "SU")
            aplica_ep = mod in ("EP", "SRVEBP") and entrada.escola_publica_integral
            aplica_ppi = (
                mod in ("PPI", "SRVEBP_PPI")
                and entrada.escola_publica_integral
                and entrada.autodeclarado_ppi
            )
            aplica_pcd = mod == "PCD" and entrada.pessoa_com_deficiencia
            aplica_trans = mod == "TRANS" and entrada.pessoa_trans
            if aplica_ac or aplica_ep or aplica_ppi or aplica_pcd or aplica_trans:
                elegiveis.append(mod)

    if inst.redacao_padronizada:
        alertas.append(
            "Atenção metodológica (Enem-Unicamp): a nota calculada usa a Redação bruta apenas "
            "como referência — a COMVEST aplica padronização estatística "
            "NR = 500 + (N - M)*100/DP sobre os inscritos com nota de redação maior que zero."
        )

    motivo_modalidade: str | None = None
    elegivel_mod = len(elegiveis) > 0
    if not elegivel_mod and not inst.permite_ampla_concorrencia:
        orientacao = (
            "Orientação: preste o Vestibular Tradicional da Unicamp."
            if inst.id == "enem_unicamp"
            else "Orientação: consulte o vestibular tradicional oficial da instituição."
        )
        motivo_modalidade = (
            f"{inst.titulo} não admite inscrição em Ampla Concorrência e nenhuma modalidade "
            f"afirmativa (EP, PPI, PcD ou Trans) se aplica ao perfil informado. {orientacao}"
        )
    elif not elegivel_mod:
        motivo_modalidade = f"Nenhuma modalidade elegível em {inst.titulo} para o perfil informado."

    return elegivel_mod, elegiveis, motivo_modalidade, alertas


def _avaliar_edicao_oferta(
    ed: EnemEdicaoInput,
    inst: InstituicaoDecodificada,
    of: OfertaDecodificada,
) -> tuple[Decimal, Decimal, bool, list[str]]:
    soma_pesos = of.peso_cn + of.peso_ch + of.peso_lc + of.peso_mt + of.peso_red
    weighted_sum = (
        ed.natureza * of.peso_cn
        + ed.humanas * of.peso_ch
        + ed.linguagens * of.peso_lc
        + ed.matematica * of.peso_mt
        + ed.redacao * of.peso_red
    )
    nota_ponderada = _q2(weighted_sum / soma_pesos)
    soma_5 = ed.natureza + ed.humanas + ed.linguagens + ed.matematica + ed.redacao
    media_simples = _q2(soma_5 / _FIVE)

    motivos: list[str] = []
    zerou_obj = inst.id in _OBJECTIVE_ZERO_ELIMINATES_IDS
    areas_check: list[tuple[str, Decimal, Decimal | None, bool]] = [
        ("Ciências da Natureza", ed.natureza, of.min_cn, zerou_obj),
        ("Ciências Humanas", ed.humanas, of.min_ch, zerou_obj),
        ("Linguagens", ed.linguagens, of.min_lc, zerou_obj),
        ("Matemática", ed.matematica, of.min_mt, zerou_obj),
        ("Redação", ed.redacao, of.min_red, inst.exige_redacao_positiva),
    ]
    for label, obtida, minimo, elimina_zero in areas_check:
        if elimina_zero and obtida <= _ZERO:
            motivos.append(f"Nota zero em {label} elimina o candidato na edição {ed.ano}.")
            continue
        if minimo is not None and minimo > _ZERO and obtida < minimo:
            motivos.append(
                f"{label} abaixo do mínimo ({_format_decimal_plain(obtida)} < "
                f"{_format_decimal_plain(minimo)})."
            )

    if inst.media_minima_geral_sem_pesos is not None:
        piso_soma = inst.media_minima_geral_sem_pesos * _FIVE
        if soma_5 < piso_soma:
            motivos.append(
                "Média simples sem pesos abaixo do mínimo exigido "
                f"(soma exata {_format_decimal_plain(soma_5)} < "
                f"{_format_decimal_plain(piso_soma)}; "
                f"mínimo {_format_decimal_plain(inst.media_minima_geral_sem_pesos)})."
            )

    if of.min_geral is not None and (
        inst.media_minima_geral_sem_pesos is None
        or of.min_geral != inst.media_minima_geral_sem_pesos
    ):
        piso_pond = of.min_geral * soma_pesos
        if weighted_sum < piso_pond:
            motivos.append(
                "Média ponderada abaixo do mínimo geral exigido "
                f"({_format_decimal_plain(nota_ponderada)} < "
                f"{_format_decimal_plain(of.min_geral)})."
            )

    return nota_ponderada, media_simples, len(motivos) == 0, motivos


def _build_citacoes_legais(instituicoes: list[InstituicaoDecodificada]) -> list[LegalCitation]:
    resumos: dict[str, tuple[str, str]] = {
        "enem_usp": (
            "FUVEST — Edital ENEM-USP (ciclo 2027)",
            "Regras de inscrição própria, trava de até 3 opções, concorrência em AC/EP/PPI e "
            "vínculo com o vestibular tradicional da FUVEST.",
        ),
        "enem_unicamp": (
            "COMVEST — Edital Enem-Unicamp (ciclo 2027)",
            "Modalidade exclusiva para políticas afirmativas (EP, PPI, PcD e Trans) e "
            "padronização estatística da redação NR = 500 + (N - M)*100/DP sobre inscritos "
            "com nota de redação maior que zero.",
        ),
        "unesp_enem": (
            "VUNESP — Edital Unesp-Enem (ciclo 2027)",
            "Aproveitamento automático da maior nota ponderada entre ENEM 2025 e 2026, média "
            "simples mínima de 400 pontos e eliminação por nota zero em qualquer prova.",
        ),
    }
    citacoes: list[LegalCitation] = []
    for inst in instituicoes:
        if inst.id in resumos:
            norma, resumo = resumos[inst.id]
            citacoes.append(
                LegalCitation(
                    norma=norma,
                    dispositivo="Editais e manuais oficiais do ciclo 2027",
                    url_oficial=inst.url_oficial,
                    resumo=resumo,
                )
            )
    return citacoes


def simular_enem_fora_sisu(
    entrada: EnemProprioInput,
    catalog: CatalogoEnemProprioDecodificado | dict[str, Any] | None = None,
    *,
    catalogo_sha256: str | None = None,
) -> EnemProprioResult:
    """Executa simulação determinística 'ENEM fora do SISU' com aritmética Decimal exata."""
    if catalog is None:
        decoded, manifest = load_enem_proprio_catalog()
        sha_out: str | None = catalogo_sha256 if catalogo_sha256 is not None else manifest.sha256
    elif isinstance(catalog, dict):
        decoded = decode_enem_proprio_catalog(catalog)
        sha_out = catalogo_sha256
    else:
        decoded = catalog
        sha_out = catalogo_sha256

    edicoes_ordenadas = sorted(entrada.edicoes_enem, key=lambda ed: ed.ano)
    edicoes_informadas: list[int] = [int(ed.ano) for ed in edicoes_ordenadas]
    treineiro_anos: list[int] = [int(ed.ano) for ed in edicoes_ordenadas if ed.treineiro]

    inst_resumos: list[ResumoInstituicaoEnemProprio] = []
    inst_edicoes_validas: list[list[EnemEdicaoInput]] = []
    alertas_globais: list[str] = [
        "Processos próprios fora do SISU possuem calendários independentes e podem cobrar taxa "
        "de inscrição própria, encerrando antes da abertura do SISU do MEC."
    ]
    if treineiro_anos:
        alertas_globais.append(
            "Edição(ões) marcada(s) como treineiro ignorada(s): "
            + ", ".join(str(y) for y in treineiro_anos)
            + "."
        )

    for inst in decoded.instituicoes:
        elegivel_mod, mods_eleg, motivo_mod, alertas_inst = _avaliar_modalidades_inst(inst, entrada)
        validas_inst: list[EnemEdicaoInput] = []
        descartadas_inst: dict[str, str] = {}
        if inst.status_catalogo == "ativo":
            aceitas_set = set(inst.edicoes_aceitas)
            for ed in edicoes_ordenadas:
                if ed.treineiro:
                    descartadas_inst[str(ed.ano)] = (
                        "Edição desconsiderada: participante como treineiro não concorre."
                    )
                    continue
                if ed.ano not in aceitas_set:
                    aceitas_txt = "/".join(str(y) for y in inst.edicoes_aceitas)
                    descartadas_inst[str(ed.ano)] = (
                        f"Edição {ed.ano} não aceita por {inst.titulo} (aceita: {aceitas_txt})."
                    )
                    continue
                validas_inst.append(ed)

            if not validas_inst:
                aceitas_txt = "/".join(str(y) for y in inst.edicoes_aceitas)
                alertas_inst.append(
                    f"Nenhuma edição válida do ENEM para {inst.titulo} (exige: {aceitas_txt})."
                )
            for alerta in alertas_inst:
                if alerta not in alertas_globais:
                    alertas_globais.append(alerta)

        inst_edicoes_validas.append(validas_inst)
        inst_resumos.append(
            ResumoInstituicaoEnemProprio(
                id=inst.id,
                ies_sigla=inst.ies_sigla,
                titulo=inst.titulo,
                banca=inst.banca,
                uf=inst.uf,
                status_catalogo=inst.status_catalogo,
                vagas_total=inst.vagas_total,
                inscricoes_inicio=inst.inscricoes_inicio,
                inscricoes_fim=inst.inscricoes_fim,
                taxa_inscricao_centavos=inst.taxa_inscricao_centavos,
                taxa_inscricao_brl=_format_brl_from_centavos(inst.taxa_inscricao_centavos),
                edicoes_aceitas=list(inst.edicoes_aceitas),
                max_opcoes=inst.max_opcoes,
                permite_ampla_concorrencia=inst.permite_ampla_concorrencia,
                redacao_padronizada=inst.redacao_padronizada,
                media_minima_geral_sem_pesos=inst.media_minima_geral_sem_pesos,
                exige_redacao_positiva=inst.exige_redacao_positiva,
                modalidades_disponiveis=list(inst.modalidades),
                modalidades_elegiveis=mods_eleg,
                modalidades_detalhes=dict(inst.modalidades_detalhes),
                elegivel_modalidade=elegivel_mod,
                motivo_modalidade=motivo_mod,
                edicoes_validas=[ed.ano for ed in validas_inst],
                edicoes_descartadas=descartadas_inst,
                alertas_instituicao=alertas_inst,
                url_oficial=inst.url_oficial,
                notas_normativas=inst.notas_normativas,
            )
        )

    curso_fold = _fold_text(entrada.curso_busca) if entrada.curso_busca.strip() else ""
    campus_fold = _fold_text(entrada.campus_busca) if entrada.campus_busca.strip() else ""

    resultados_avaliados: list[ResultadoOfertaEnemProprio] = []
    total_elegiveis = 0

    for of in decoded.ofertas:
        inst = decoded.instituicoes[of.inst_idx]
        if inst.status_catalogo != "ativo":
            continue
        if entrada.instituicao != "TODAS" and inst.ies_sigla.upper() != entrada.instituicao:
            continue
        if entrada.grande_area and of.grande_area != entrada.grande_area:
            continue
        if curso_fold and curso_fold not in _fold_text(of.curso):
            continue
        if campus_fold:
            campus_match = campus_fold in _fold_text(of.campus)
            unidade_match = of.unidade is not None and campus_fold in _fold_text(of.unidade)
            if not campus_match and not unidade_match:
                continue

        resumo_inst = inst_resumos[of.inst_idx]
        validas_inst = inst_edicoes_validas[of.inst_idx]

        motivos: list[str] = []
        if not resumo_inst.elegivel_modalidade and resumo_inst.motivo_modalidade:
            motivos.append(resumo_inst.motivo_modalidade)

        comparativo: dict[str, Decimal] = {}
        melhor_edicao_ano: int | None = None
        melhor_nota: Decimal | None = None
        melhor_media_simples: Decimal | None = None
        elegivel_nota = False

        if not validas_inst:
            aceitas_txt = "/".join(str(y) for y in inst.edicoes_aceitas)
            motivos.append(
                f"Nenhuma edição válida informada para {inst.titulo} (aceita: {aceitas_txt})."
            )
        else:
            best_key: tuple[int, Decimal, int] | None = None
            best_motivos: list[str] = []
            for ed in validas_inst:
                nota_pond, media_simp, ok_nota, mot_nota = _avaliar_edicao_oferta(ed, inst, of)
                comparativo[str(ed.ano)] = nota_pond
                key = (1 if ok_nota else 0, nota_pond, ed.ano)
                if best_key is None or key > best_key:
                    best_key = key
                    melhor_edicao_ano = ed.ano
                    melhor_nota = nota_pond
                    melhor_media_simples = media_simp
                    elegivel_nota = ok_nota
                    best_motivos = mot_nota
            if not elegivel_nota:
                motivos.extend(best_motivos)

        elegivel = resumo_inst.elegivel_modalidade and elegivel_nota
        if elegivel:
            total_elegiveis += 1

        alertas_of: list[str] = []
        if inst.redacao_padronizada:
            alertas_of.append(
                "Redação bruta usada apenas como referência: a COMVEST padroniza via "
                "NR = 500 + (N - M)*100/DP (inscritos com nota de redação > 0)."
            )
        if inst.id == "enem_usp":
            alertas_of.append(
                "Trava de até 3 opções antes da nota INEP; concorre em AC primeiro; "
                "vínculo com a FUVEST tradicional."
            )

        resultados_avaliados.append(
            ResultadoOfertaEnemProprio(
                id=of.id,
                inst_id=inst.id,
                ies_sigla=inst.ies_sigla,
                titulo_processo=inst.titulo,
                banca=inst.banca,
                uf=inst.uf,
                curso=of.curso,
                campus=of.campus,
                unidade=of.unidade,
                turno=of.turno,
                grande_area=of.grande_area,
                pesos={
                    "cn": of.peso_cn,
                    "ch": of.peso_ch,
                    "lc": of.peso_lc,
                    "mt": of.peso_mt,
                    "red": of.peso_red,
                },
                minimos={
                    "cn": of.min_cn,
                    "ch": of.min_ch,
                    "lc": of.min_lc,
                    "mt": of.min_mt,
                    "red": of.min_red,
                    "geral": of.min_geral,
                },
                media_minima_geral_sem_pesos=inst.media_minima_geral_sem_pesos,
                taxa_inscricao_centavos=inst.taxa_inscricao_centavos,
                taxa_inscricao_brl=resumo_inst.taxa_inscricao_brl,
                inscricoes_inicio=inst.inscricoes_inicio,
                inscricoes_fim=inst.inscricoes_fim,
                max_opcoes=inst.max_opcoes,
                redacao_padronizada=inst.redacao_padronizada,
                melhor_edicao_ano=melhor_edicao_ano,
                nota_final=melhor_nota,
                media_simples_sem_pesos=melhor_media_simples,
                comparativo_por_edicao=comparativo,
                modalidades_elegiveis=list(resumo_inst.modalidades_elegiveis),
                elegivel_modalidade=resumo_inst.elegivel_modalidade,
                elegivel_nota=elegivel_nota,
                elegivel=elegivel,
                motivos_inelegibilidade=motivos,
                alertas_oferta=alertas_of,
                vagas_ref=of.vagas_ref,
                referencia_corte_ac=of.referencia_corte_ac,
                url_oficial=inst.url_oficial,
            )
        )

    filtradas = (
        [r for r in resultados_avaliados if r.elegivel]
        if entrada.somente_elegiveis
        else resultados_avaliados
    )
    filtradas.sort(
        key=lambda r: (
            0 if r.elegivel else 1,
            -(r.nota_final if r.nota_final is not None else Decimal("-1")),
            r.ies_sigla,
            r.curso,
            r.campus,
            r.id,
        )
    )

    return EnemProprioResult(
        schema_catalogo=decoded.schema_name,
        schema_version=decoded.schema_version,
        catalogo_generated_at=decoded.generated_at,
        catalogo_sha256=sha_out,
        catalogo_fonte=decoded.fonte,
        catalogo_nota=decoded.nota,
        edicoes_informadas=edicoes_informadas,
        edicoes_treineiro_descartadas=treineiro_anos,
        instituicoes=inst_resumos,
        total_ofertas_avaliadas=len(resultados_avaliados),
        total_ofertas_elegiveis=total_elegiveis,
        total_ofertas_filtradas=len(filtradas),
        ofertas=filtradas[: entrada.limite],
        alertas=alertas_globais,
        citacoes_legais=_build_citacoes_legais(decoded.instituicoes),
        aviso_legal=AVISO_LEGAL_ENEM_PROPRIO,
    )


__all__ = [
    "ENEM_PROPRIO_SCHEMA",
    "EXPECTED_INSTITUICAO_FIELDS",
    "EXPECTED_OFERTA_FIELDS",
    "CatalogoEnemProprioDecodificado",
    "EnemEdicaoInput",
    "EnemProprioInput",
    "EnemProprioResult",
    "InstituicaoDecodificada",
    "OfertaDecodificada",
    "ResultadoOfertaEnemProprio",
    "ResumoInstituicaoEnemProprio",
    "decode_enem_proprio_catalog",
    "load_enem_proprio_catalog",
    "simular_enem_fora_sisu",
]
