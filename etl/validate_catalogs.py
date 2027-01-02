"""Validador determinístico dos catálogos Técnico/CNCT, Escolas por UF e ENEM."""

from __future__ import annotations

import argparse
import gzip
import json
import math
import re
import sys
import tomllib
from datetime import date
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any, NoReturn, TypeGuard

from ecobr_core.snapshots import (
    decompress_gzip_bytes_bounded,
    read_regular_file_nofollow,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator

from estudante_br.core.params import TriEnemFaixasData
from estudante_br.core.snapshot import (
    ENEM_PROPRIO_CATALOG_FILENAME,
    ENEM_PROPRIO_MANIFEST_FILENAME,
    ESCOLAS_MANIFEST_FILENAME,
    MAX_PROUNI_DECOMPRESSED_RESUMO_BYTES,
    MAX_PROUNI_DECOMPRESSED_SHARD_BYTES,
    MAX_PROUNI_RESUMO_BYTES,
    MAX_PROUNI_SHARD_BYTES,
    PROUNI_MANIFEST_FILENAME,
    PROUNI_RESUMO_NACIONAL_FILENAME,
    TECNICO_CATALOG_FILENAME,
    TECNICO_MANIFEST_FILENAME,
    EnemProprioManifest,
    EscolasManifest,
    ProuniManifest,
    TecnicoManifest,
    _validate_prouni_simple_filename,
    compute_bytes_sha256,
)
from etl.compile_enem_proprio import (
    ALLOWED_GRANDES_AREAS,
    ALLOWED_MODALIDADES,
    ALLOWED_STATUS_CATALOGO,
    ENEM_PROPRIO_SCHEMA,
    INSTITUICAO_FIELDS,
    MAX_ENEM_PROPRIO_GZIP_BYTES,
    OFERTA_FIELDS,
    validate_url_https,
)
from etl.compile_escolas_uf import (
    ENEM_ESCOLAS_ALLOWED_YEARS,
    ENEM_ESCOLAS_AREAS,
    ENEM_ESCOLAS_FORMAT,
    MAX_ESCOLA_SHARD_BYTES,
)
from etl.schema import (
    FORBIDDEN_COPYRIGHT_KEYS,
)
from etl.schema import (
    assert_zero_copyright as _assert_zero_copyright,
)
from etl.schema import (
    assert_zero_pii as _assert_zero_pii,
)

MAX_TECNICO_GZIP_BYTES = 350_000
ENEM_MANIFEST_FILENAME = "enem-manifest.json"
MIN_ENEM_GROUP_N = 10
MAX_ENEM_OFFLINE_GZIP_BYTES = 409_600  # 400 KB (estritamente menor)
_ALLOWED_ENEM_ESCOLAS_KEYS: frozenset[str] = frozenset(
    {"format", "min_n", "areas", "anos", "red_inclui_zeros"}
)
_ALLOWED_ENEM_ESCOLAS_BLOCK_KEYS: frozenset[str] = frozenset({"e", "n", "c"})
_ALLOWED_ENEM_PROPRIO_MANIFEST_KEYS: frozenset[str] = frozenset(
    {
        "schema_version",
        "schema",
        "filename",
        "sha256",
        "size_bytes_gzip",
        "size_bytes_raw",
        "total_instituicoes",
        "total_instituicoes_ativas",
        "total_ofertas",
        "unique_strings",
        "fonte",
        "nota",
        "generated_at",
    }
)
_ALLOWED_ENEM_PROPRIO_TOP_KEYS: frozenset[str] = frozenset(
    {
        "schema",
        "schema_version",
        "generated_at",
        "fonte",
        "nota",
        "instituicao_fields",
        "oferta_fields",
        "strings",
        "instituicoes",
        "ofertas",
    }
)

_SHA256_RE = re.compile(r"^[0-9a-f]{64}\Z")
_GABARITO_CODE_RE = re.compile(r"^[A-EX]?\Z")
_VALID_ENEM_AREAS: frozenset[str] = frozenset({"LC", "CH", "CN", "MT"})
_TRI_QUANTILE_KEYS: tuple[str, ...] = ("min", "p10", "p25", "p50", "p75", "p90", "max")
# Nos CSVs reais INEP 2023-2025 há 7 valores distintos de TX_MOTIVO_ABAN; o maior tem 36 chars
# ('Bis<0,01 e Problemas na convergência'). Margem de 64 chars mantém rótulos curtos e barra textos.
_MAX_SHORT_LABEL_LEN = 64
_MAX_COR_LEN = 32
_MAX_ITEM_STR_LEN = 80
PROUNI_MIN_EMEC_COVERAGE_PCT = 85.0
PROUNI_SHARD_WARN_RATIO = 0.90
_PROUNI_SCHEMA_ID = "prouni-uf-v1"
_PROUNI_EDITION_RE = re.compile(r"^[0-9]{4}-[12]\Z")
_PROUNI_ALLOWED_UFS: frozenset[str] = frozenset(
    {
        "AC",
        "AL",
        "AP",
        "AM",
        "BA",
        "CE",
        "DF",
        "ES",
        "GO",
        "MA",
        "MT",
        "MS",
        "MG",
        "PA",
        "PB",
        "PR",
        "PE",
        "PI",
        "RJ",
        "RN",
        "RS",
        "RO",
        "RR",
        "SC",
        "SP",
        "SE",
        "TO",
    }
)
_PROUNI_ALLOWED_ENSINO: frozenset[str] = frozenset({"Presencial", "Semipresencial", "EaD"})
_PROUNI_ALLOWED_MODALIDADES: frozenset[str] = frozenset({"AC", "PPI", "PCD"})
_ALLOWED_PROUNI_MANIFEST_KEYS: frozenset[str] = frozenset(
    {
        "schema_version",
        "schema",
        "generated_at",
        "release_tag",
        "fonte",
        "status",
        "edicoes",
        "modalidades_cobertas",
        "ensino_coberto",
        "regime_cotas_por_edicao",
        "total_ofertas",
        "total_ufs",
        "emec_cobertura_ies_pct",
        "ufs",
        "resumo_nacional",
    }
)
_ALLOWED_PROUNI_UF_ENTRY_KEYS: frozenset[str] = frozenset(
    {
        "uf",
        "filename",
        "sha256",
        "size_bytes",
        "total_ofertas",
        "total_ies",
        "ofertas_com_corte",
        "qualidade_ies_cobertas",
        "qualidade_cursos_cobertos",
    }
)
_ALLOWED_PROUNI_SPLIT_ENTRY_KEYS: frozenset[str] = frozenset(
    {
        "filename",
        "sha256",
        "size_bytes",
        "total_ofertas",
        "ofertas_com_corte",
        "qualidade_ies_cobertas",
        "qualidade_cursos_cobertos",
    }
)
_ALLOWED_PROUNI_RESUMO_KEYS: frozenset[str] = frozenset(
    {"filename", "sha256", "size_bytes", "total_cursos", "updated_at"}
)
_ALLOWED_PROUNI_SHARD_KEYS: frozenset[str] = frozenset(
    {
        "schema_version",
        "schema",
        "uf",
        "generated_at",
        "edicoes",
        "modalidades_cobertas",
        "ensino_coberto",
        "tables",
        "ofertas",
        "qualidade_meta",
        "qualidade_ies",
        "qualidade_cursos",
        "polos_ead_meta",
    }
)
_REQUIRED_PROUNI_TABLES_KEYS: frozenset[str] = frozenset(
    {
        "cursos",
        "ies_sigla",
        "ies_nome",
        "campi",
        "municipios",
        "graus",
        "turnos",
        "ensino",
        "mod_codigos",
    }
)
_ALLOWED_PROUNI_TABLES_KEYS: frozenset[str] = _REQUIRED_PROUNI_TABLES_KEYS | {"municipios_ibge"}
_REQUIRED_PROUNI_SERIE_KEYS: frozenset[str] = frozenset(
    {"vagas_ult_edicao", "semestres_ofertados", "cortes_chamada_1"}
)
_ALLOWED_PROUNI_SERIE_KEYS: frozenset[str] = _REQUIRED_PROUNI_SERIE_KEYS | {
    "cortes_chamada_2",
    "cortes_lista_espera",
    "ocupacao",
    "sel_proprio",
    "polos_ead",
}
_ALLOWED_PROUNI_QUALIDADE_META_KEYS: frozenset[str] = frozenset(
    {"ciclo_enade", "ciclo_cpc", "ciclo_igc", "ciclo_enamed", "enamed_norma", "fonte"}
)


class EnemArtifactMeta(BaseModel):
    """Metadados SHA-256 e tamanhos de um artefato compilado ENEM."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    filename: str
    sha256: str
    size_bytes_raw: int = Field(ge=0)
    size_bytes_gzip: int | None = Field(default=None, ge=0)
    count: int | None = Field(default=None, ge=0)

    @field_validator("filename")
    @classmethod
    def _validate_filename(cls, value: str) -> str:
        if not value or value != value.strip():
            raise ValueError(f"filename inválido ou vazio no manifesto ENEM: {value!r}.")
        if "\x00" in value or "\\" in value:
            raise ValueError(f"filename inseguro no manifesto ENEM: {value!r}.")
        win_path = PureWindowsPath(value)
        if win_path.drive or win_path.is_absolute():
            raise ValueError(f"filename absoluto/drive proibido no manifesto ENEM: {value!r}.")
        posix_path = PurePosixPath(value)
        if posix_path.is_absolute():
            raise ValueError(f"filename absoluto proibido no manifesto ENEM: {value!r}.")
        raw_parts = value.split("/")
        if any(part in {"", ".", ".."} for part in raw_parts):
            raise ValueError(f"filename não-canônico/inseguro no manifesto ENEM: {value!r}.")
        return value

    @field_validator("sha256")
    @classmethod
    def _validate_sha256(cls, value: str) -> str:
        if not _SHA256_RE.fullmatch(value):
            raise ValueError(f"SHA-256 inválido no manifesto ENEM: {value!r}.")
        return value


class EnemAlignmentSummary(BaseModel):
    """Resumo auditável de alinhamento ITENS_PROVA <-> TX_GABARITO."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    year: int
    checked_rows: int = Field(ge=0)
    checked_positions: int = Field(ge=0)
    abandoned_mismatches: int = Field(ge=0)
    known_override_mismatches: int = Field(ge=0)
    real_mismatches: int = Field(ge=0)
    missing_prova_lookups: int = Field(ge=0)
    samples: list[dict[str, Any]] = Field(default_factory=list)


class EnemNotas(BaseModel):
    """Notas obrigatórias de conformidade do manifesto ENEM."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    zero_pii: str
    zero_copyright: str
    schema_change: str
    filtro_anuladas: str


class EnemManifest(BaseModel):
    """Schema Pydantic estrito para ``web/data/enem-manifest.json``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: str
    edicoes: list[int] = Field(min_length=1)
    generated_at: str | None = None
    min_group_n: int = Field(ge=MIN_ENEM_GROUP_N)
    fonte: str
    notas: EnemNotas
    linhas_processadas: dict[str, int]
    alinhamento: dict[str, EnemAlignmentSummary]
    artefatos: dict[str, EnemArtifactMeta] = Field(min_length=1)

    @field_validator("linhas_processadas")
    @classmethod
    def _validate_linhas_processadas(cls, value: dict[str, int]) -> dict[str, int]:
        for year, count in value.items():
            if count < 0:
                raise ValueError(f"linhas_processadas[{year!r}] não pode ser negativo: {count}.")
        return value


def _is_strict_int(value: Any) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_strict_number(value: Any) -> TypeGuard[int | float]:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _check_interned_str(
    strings: list[str],
    idx: Any,
    context: str,
    *,
    allow_none: bool = False,
) -> str | None:
    if idx is None and allow_none:
        return None
    if not _is_strict_int(idx) or idx < 0 or idx >= len(strings):
        raise ValueError(
            f"Índice de string interning fora dos limites em {context}: "
            f"{idx!r} (total={len(strings)})."
        )
    return strings[idx]


def _reject_json_constant(token: str) -> NoReturn:
    raise ValueError(f"Constante JSON não permitida (NaN/Infinity): {token!r}.")


def _check_optional_score(value: Any, context: str) -> None:
    if value is None:
        return
    if not _is_strict_number(value) or not (0 <= value <= 1000):
        raise ValueError(f"Nota inválida (esperado 0..1000 ou None) em {context}: {value!r}.")


def validate_enem_proprio_files(
    catalog_path: Path,
    manifest_path: Path,
    *,
    web_catalog_path: Path | None = None,
    web_manifest_path: Path | None = None,
    max_gzip_bytes: int = MAX_ENEM_PROPRIO_GZIP_BYTES,
) -> dict[str, Any]:
    """Valida integridade, SHA-256, Zero-PII/Copyright, allowlist e schema enem-proprio-v1."""
    if not catalog_path.exists():
        raise FileNotFoundError(f"Catálogo ENEM-próprio não encontrado: {catalog_path}")
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifesto ENEM-próprio não encontrado: {manifest_path}")

    raw_manifest = json.loads(
        manifest_path.read_text(encoding="utf-8"),
        parse_constant=_reject_json_constant,
    )
    if not isinstance(raw_manifest, dict):
        raise ValueError(f"Manifesto ENEM-próprio inválido (esperado objeto): {manifest_path}")
    _assert_zero_pii(raw_manifest, context=manifest_path.name)
    _assert_zero_copyright(raw_manifest, context=manifest_path.name)

    extra_man_keys = set(raw_manifest) - _ALLOWED_ENEM_PROPRIO_MANIFEST_KEYS
    if extra_man_keys:
        raise ValueError(
            f"Chaves não permitidas em {manifest_path.name}: {sorted(extra_man_keys)}."
        )
    missing_man_keys = _ALLOWED_ENEM_PROPRIO_MANIFEST_KEYS - set(raw_manifest)
    if missing_man_keys:
        raise ValueError(
            f"Chaves obrigatórias ausentes em {manifest_path.name}: {sorted(missing_man_keys)}."
        )

    manifest = EnemProprioManifest.model_validate(raw_manifest)
    if manifest.catalog_schema != ENEM_PROPRIO_SCHEMA:
        raise ValueError(
            f"Schema inválido em {manifest_path.name}: {manifest.catalog_schema!r} "
            f"(esperado {ENEM_PROPRIO_SCHEMA!r})."
        )
    if manifest.filename != ENEM_PROPRIO_CATALOG_FILENAME:
        raise ValueError(
            f"filename inválido em {manifest_path.name}: {manifest.filename!r} "
            f"(esperado {ENEM_PROPRIO_CATALOG_FILENAME!r})."
        )
    if not _SHA256_RE.fullmatch(manifest.sha256):
        raise ValueError(f"SHA-256 inválido em {manifest_path.name}: {manifest.sha256!r}.")

    gz_bytes = catalog_path.read_bytes()
    if len(gz_bytes) >= max_gzip_bytes:
        raise ValueError(
            f"Catálogo ENEM-próprio excede orçamento de {max_gzip_bytes:,} bytes "
            f"({len(gz_bytes):,} bytes)."
        )
    if len(gz_bytes) != manifest.size_bytes_gzip:
        raise ValueError(
            f"size_bytes_gzip divergente: manifesto={manifest.size_bytes_gzip}, "
            f"real={len(gz_bytes)}."
        )
    actual_sha = compute_bytes_sha256(gz_bytes)
    if actual_sha != manifest.sha256:
        raise ValueError(
            f"SHA-256 ENEM-próprio divergente: manifesto={manifest.sha256}, atual={actual_sha}."
        )

    raw_bytes = gzip.decompress(gz_bytes)
    if len(raw_bytes) != manifest.size_bytes_raw:
        raise ValueError(
            f"size_bytes_raw divergente: manifesto={manifest.size_bytes_raw}, "
            f"real={len(raw_bytes)}."
        )

    data = json.loads(
        raw_bytes.decode("utf-8"),
        parse_constant=_reject_json_constant,
    )
    if not isinstance(data, dict):
        raise ValueError(f"Payload inválido em {catalog_path.name}: esperado objeto JSON.")
    _assert_zero_pii(data, context=catalog_path.name)
    _assert_zero_copyright(data, context=catalog_path.name)

    extra_top = set(data) - _ALLOWED_ENEM_PROPRIO_TOP_KEYS
    if extra_top:
        raise ValueError(f"Chaves não permitidas em {catalog_path.name}: {sorted(extra_top)}.")
    missing_top = _ALLOWED_ENEM_PROPRIO_TOP_KEYS - set(data)
    if missing_top:
        raise ValueError(
            f"Chaves obrigatórias ausentes em {catalog_path.name}: {sorted(missing_top)}."
        )

    if data["schema"] != ENEM_PROPRIO_SCHEMA:
        raise ValueError(f"Schema interno inválido: {data['schema']!r}.")
    for meta_key in ("schema_version", "generated_at", "fonte", "nota"):
        if data[meta_key] != getattr(manifest, meta_key):
            raise ValueError(
                f"Metadado '{meta_key}' diverge entre catálogo e manifesto: "
                f"catalogo={data[meta_key]!r}, manifesto={getattr(manifest, meta_key)!r}."
            )
    if data["instituicao_fields"] != list(INSTITUICAO_FIELDS):
        raise ValueError(f"instituicao_fields divergente em {catalog_path.name}.")
    if data["oferta_fields"] != list(OFERTA_FIELDS):
        raise ValueError(f"oferta_fields divergente em {catalog_path.name}.")

    strings = data["strings"]
    if not isinstance(strings, list) or not all(isinstance(s, str) for s in strings):
        raise ValueError(f"Tabela 'strings' inválida em {catalog_path.name}.")
    for s_idx, s_val in enumerate(strings):
        if not s_val or s_val != s_val.strip() or "\x00" in s_val:
            raise ValueError(f"String inválida em {catalog_path.name}.strings[{s_idx}]: {s_val!r}.")
    if len(strings) != manifest.unique_strings:
        raise ValueError(
            f"unique_strings divergente: manifesto={manifest.unique_strings}, real={len(strings)}."
        )

    instituicoes = data["instituicoes"]
    ofertas = data["ofertas"]
    if not isinstance(instituicoes, list) or not instituicoes:
        raise ValueError(f"Campo 'instituicoes' vazio ou inválido em {catalog_path.name}.")
    if not isinstance(ofertas, list):
        raise ValueError(f"Campo 'ofertas' inválido em {catalog_path.name}.")

    seen_inst_ids: set[str] = set()
    inst_statuses: list[str] = []
    active_count = 0

    for idx, row in enumerate(instituicoes):
        i_ctx = f"{catalog_path.name}.instituicoes[{idx}]"
        if not isinstance(row, list) or len(row) != len(INSTITUICAO_FIELDS):
            raise ValueError(
                f"Linha de instituição inválida em {i_ctx}: esperado {len(INSTITUICAO_FIELDS)}."
            )
        inst_id = _check_interned_str(strings, row[0], f"{i_ctx}.id")
        assert inst_id is not None
        if inst_id in seen_inst_ids:
            raise ValueError(f"ID de instituição duplicado em {i_ctx}: {inst_id!r}.")
        seen_inst_ids.add(inst_id)

        _check_interned_str(strings, row[1], f"{i_ctx}.ies_sigla")
        _check_interned_str(strings, row[2], f"{i_ctx}.titulo")
        _check_interned_str(strings, row[3], f"{i_ctx}.banca")
        uf = _check_interned_str(strings, row[4], f"{i_ctx}.uf")
        assert uf is not None
        if len(uf) != 2 or not uf.isascii() or not uf.isalpha() or uf != uf.upper():
            raise ValueError(f"UF inválida em {i_ctx}.uf: {uf!r}.")

        status = _check_interned_str(strings, row[5], f"{i_ctx}.status_catalogo")
        assert status is not None
        if status not in ALLOWED_STATUS_CATALOGO:
            raise ValueError(f"status_catalogo inválido em {i_ctx}: {status!r}.")
        is_active = status == "ativo"
        if is_active:
            active_count += 1
        inst_statuses.append(status)

        vagas_total = row[6]
        if vagas_total is None:
            if is_active:
                raise ValueError(f"vagas_total obrigatório em {i_ctx}.")
        elif not _is_strict_int(vagas_total) or vagas_total < 0:
            raise ValueError(f"vagas_total inválido em {i_ctx}: {vagas_total!r}.")

        inicio_s = _check_interned_str(
            strings, row[7], f"{i_ctx}.inscricoes_inicio", allow_none=True
        )
        fim_s = _check_interned_str(strings, row[8], f"{i_ctx}.inscricoes_fim", allow_none=True)
        d_ini: date | None = None
        d_fim: date | None = None
        if inicio_s is not None:
            d_ini = date.fromisoformat(inicio_s)
        elif is_active:
            raise ValueError(f"Data inscricoes_inicio obrigatória em {i_ctx}.")
        if fim_s is not None:
            d_fim = date.fromisoformat(fim_s)
        elif is_active:
            raise ValueError(f"Data inscricoes_fim obrigatória em {i_ctx}.")
        if d_ini is not None and d_fim is not None and d_ini > d_fim:
            raise ValueError(f"Janela de inscrição inválida em {i_ctx}: {inicio_s} > {fim_s}.")

        taxa = row[9]
        if taxa is None:
            if is_active:
                raise ValueError(f"taxa_inscricao_centavos obrigatório em {i_ctx}.")
        elif not _is_strict_int(taxa) or taxa < 0:
            raise ValueError(f"taxa_inscricao_centavos inválido em {i_ctx}: {taxa!r}.")

        edicoes = row[10]
        if not isinstance(edicoes, list) or not all(
            _is_strict_int(y) and 2000 <= y <= 2100 for y in edicoes
        ):
            raise ValueError(f"edicoes_aceitas inválido em {i_ctx}: {edicoes!r}.")
        if len(edicoes) != len(set(edicoes)):
            raise ValueError(f"edicoes_aceitas contém duplicatas em {i_ctx}: {edicoes!r}.")
        if is_active and not edicoes:
            raise ValueError(f"edicoes_aceitas vazio em {i_ctx}.")

        max_opcoes = row[11]
        if max_opcoes is None:
            if is_active:
                raise ValueError(f"max_opcoes obrigatório em {i_ctx}.")
        elif not _is_strict_int(max_opcoes) or max_opcoes < 1:
            raise ValueError(f"max_opcoes inválido em {i_ctx}: {max_opcoes!r}.")

        permite_ac = row[12]
        if not isinstance(permite_ac, bool):
            raise ValueError(f"permite_ampla_concorrencia deve ser bool em {i_ctx}.")
        if not isinstance(row[13], bool):
            raise ValueError(f"redacao_padronizada deve ser bool em {i_ctx}.")

        mods = row[14]
        if not isinstance(mods, list):
            raise ValueError(f"modalidades deve ser lista em {i_ctx}.")
        if is_active and not mods:
            raise ValueError(f"modalidades vazio em {i_ctx}.")
        mod_values: list[str] = []
        for m_idx in mods:
            m_val = _check_interned_str(strings, m_idx, f"{i_ctx}.modalidades")
            assert m_val is not None
            if m_val not in ALLOWED_MODALIDADES:
                raise ValueError(f"Modalidade inválida em {i_ctx}: {m_val!r}.")
            if m_val in mod_values:
                raise ValueError(f"Modalidade duplicada em {i_ctx}: {m_val!r}.")
            mod_values.append(m_val)
        if not permite_ac and any(m in {"AC", "SU"} for m in mod_values):
            raise ValueError(
                f"{i_ctx}: permite_ampla_concorrencia=False incompatível com {mod_values!r}."
            )

        _check_optional_score(row[15], f"{i_ctx}.media_minima_geral_sem_pesos")
        if not isinstance(row[16], bool):
            raise ValueError(f"exige_redacao_positiva deve ser bool em {i_ctx}.")

        url = _check_interned_str(strings, row[17], f"{i_ctx}.url_oficial")
        validate_url_https(url, f"{i_ctx}.url_oficial")

        _check_interned_str(strings, row[18], f"{i_ctx}.notas_normativas")

        detalhes = row[19]
        if not isinstance(detalhes, list):
            raise ValueError(f"modalidades_detalhes deve ser lista em {i_ctx}.")
        if is_active and not detalhes:
            raise ValueError(f"modalidades_detalhes vazio em {i_ctx}.")
        seen_det_keys: set[str] = set()
        for pair in detalhes:
            if not isinstance(pair, list) or len(pair) != 2:
                raise ValueError(f"Par inválido em {i_ctx}.modalidades_detalhes: {pair!r}.")
            det_key = _check_interned_str(strings, pair[0], f"{i_ctx}.modalidades_detalhes.chave")
            assert det_key is not None
            if det_key not in mod_values:
                raise ValueError(
                    f"modalidades_detalhes contém modalidade ausente em {i_ctx}: {det_key!r}."
                )
            if det_key in seen_det_keys:
                raise ValueError(f"modalidades_detalhes duplicado em {i_ctx}: {det_key!r}.")
            seen_det_keys.add(det_key)
            _check_interned_str(strings, pair[1], f"{i_ctx}.modalidades_detalhes.descricao")

    seen_oferta_ids: set[str] = set()
    for idx, row in enumerate(ofertas):
        o_ctx = f"{catalog_path.name}.ofertas[{idx}]"
        if not isinstance(row, list) or len(row) != len(OFERTA_FIELDS):
            raise ValueError(f"Oferta inválida em {o_ctx}: esperado {len(OFERTA_FIELDS)} campos.")
        of_id = _check_interned_str(strings, row[0], f"{o_ctx}.id")
        assert of_id is not None
        if of_id in seen_oferta_ids:
            raise ValueError(f"ID de oferta duplicado em {o_ctx}: {of_id!r}.")
        seen_oferta_ids.add(of_id)

        inst_idx = row[1]
        if not _is_strict_int(inst_idx) or inst_idx < 0 or inst_idx >= len(instituicoes):
            raise ValueError(f"inst_idx fora dos limites em {o_ctx}: {inst_idx!r}.")
        if inst_statuses[inst_idx] != "ativo":
            raise ValueError(
                f"Oferta '{of_id}' referencia instituição não-ativa (idx={inst_idx}) em {o_ctx}."
            )

        _check_interned_str(strings, row[2], f"{o_ctx}.curso")
        _check_interned_str(strings, row[3], f"{o_ctx}.campus")
        _check_interned_str(strings, row[4], f"{o_ctx}.unidade", allow_none=True)
        _check_interned_str(strings, row[5], f"{o_ctx}.turno")
        grande_area = _check_interned_str(strings, row[6], f"{o_ctx}.grande_area")
        if grande_area not in ALLOWED_GRANDES_AREAS:
            raise ValueError(f"grande_area inválida em {o_ctx}: {grande_area!r}.")

        for p_pos in range(7, 12):
            pv = row[p_pos]
            if not _is_strict_number(pv) or pv <= 0:
                raise ValueError(f"Peso inválido (deve ser > 0) em {o_ctx}[{p_pos}]: {pv!r}.")

        for m_pos in range(12, 18):
            _check_optional_score(row[m_pos], f"{o_ctx}[{m_pos}]")

        vagas_ref = row[18]
        if vagas_ref is not None and (not _is_strict_int(vagas_ref) or vagas_ref < 0):
            raise ValueError(f"vagas_ref inválido em {o_ctx}: {vagas_ref!r}.")

        _check_optional_score(row[19], f"{o_ctx}.referencia_corte_ac")

    if len(instituicoes) != manifest.total_instituicoes:
        raise ValueError(
            f"total_instituicoes divergente: manifesto={manifest.total_instituicoes}, "
            f"real={len(instituicoes)}."
        )
    if active_count != manifest.total_instituicoes_ativas:
        raise ValueError(
            f"total_instituicoes_ativas divergente: "
            f"manifesto={manifest.total_instituicoes_ativas}, real={active_count}."
        )
    if len(ofertas) != manifest.total_ofertas:
        raise ValueError(
            f"total_ofertas divergente: manifesto={manifest.total_ofertas}, real={len(ofertas)}."
        )

    parity_checked = False
    if web_catalog_path is not None:
        if not web_catalog_path.exists():
            raise FileNotFoundError(f"Cópia web ENEM-próprio ausente: {web_catalog_path}")
        if web_catalog_path.read_bytes() != gz_bytes:
            raise ValueError(f"Paridade src/ ↔ web/ violada para {ENEM_PROPRIO_CATALOG_FILENAME}.")
        parity_checked = True
    if web_manifest_path is not None:
        if not web_manifest_path.exists():
            raise FileNotFoundError(f"Manifesto web ENEM-próprio ausente: {web_manifest_path}")
        if web_manifest_path.read_bytes() != manifest_path.read_bytes():
            raise ValueError(f"Paridade src/ ↔ web/ violada para {ENEM_PROPRIO_MANIFEST_FILENAME}.")
        parity_checked = True

    return {
        "schema": ENEM_PROPRIO_SCHEMA,
        "total_instituicoes": len(instituicoes),
        "total_instituicoes_ativas": active_count,
        "total_ofertas": len(ofertas),
        "unique_strings": len(strings),
        "size_bytes_gzip": len(gz_bytes),
        "size_bytes_raw": len(raw_bytes),
        "sha256": actual_sha,
        "parity_checked": parity_checked,
    }


def _check_min_group_header(data: dict[str, Any], min_n: int, context: str) -> None:
    if "min_group_n" in data:
        declared = data["min_group_n"]
        if not _is_strict_int(declared) or declared < min_n:
            raise ValueError(
                f"Violação k-anonymity em {context}: min_group_n={declared!r} < {min_n}."
            )


def _check_count(value: Any, min_n: int, context: str, *, allow_zero: bool = False) -> None:
    if not _is_strict_int(value):
        raise ValueError(f"Contagem inválida em {context}: {value!r}.")
    if allow_zero and value == 0:
        return
    if value < min_n:
        raise ValueError(
            f"Violação k-anonymity em {context}: n={value} abaixo do mínimo ({min_n})."
        )


def _validate_tri_curves_detail(data: dict[str, Any], min_n: int, context: str) -> int:
    """Valida k-anonymity em ``enem-tri-curvas.json.gz``."""
    _check_min_group_header(data, min_n, context)
    faixas = data.get("faixas")
    if not isinstance(faixas, list):
        raise ValueError(f"Campo 'faixas' ausente ou inválido em {context}.")
    suppressed = 0
    for idx, entry in enumerate(faixas):
        cell_ctx = f"{context}.faixas[{idx}]"
        if not isinstance(entry, dict):
            raise ValueError(f"Entrada inválida em {cell_ctx}.")
        if entry.get("suppressed") is True:
            if entry.get("n") is not None:
                raise ValueError(f"Célula suprimida expõe n em {cell_ctx}: {entry.get('n')!r}.")
            for q_key in _TRI_QUANTILE_KEYS:
                if entry.get(q_key) is not None:
                    raise ValueError(f"Célula suprimida expõe '{q_key}' em {cell_ctx}.")
            suppressed += 1
        else:
            _check_count(entry.get("n"), min_n, cell_ctx)
    return suppressed


def _validate_percentiles(data: dict[str, Any], min_n: int, context: str) -> int:
    """Valida k-anonymity e proteção contra subtração em ``enem-percentis.json.gz``."""
    _check_min_group_header(data, min_n, context)
    anos = data.get("anos")
    if not isinstance(anos, dict):
        raise ValueError(f"Campo 'anos' ausente ou inválido em {context}.")
    suppressed = 0
    for year, metrics in anos.items():
        if not isinstance(metrics, dict):
            raise ValueError(f"Métricas inválidas em {context}.anos[{year!r}].")
        for metric, scopes in metrics.items():
            if not isinstance(scopes, dict):
                raise ValueError(f"Escopos inválidos em {context}.anos[{year!r}].{metric}.")

            suppressed_ufs = 0
            for scope, entry in scopes.items():
                cell_ctx = f"{context}.anos.{year}.{metric}.{scope}"
                if not isinstance(entry, dict):
                    raise ValueError(f"Célula inválida em {cell_ctx}.")
                if scope == "BR":
                    continue
                if "n_omitted_differencing" in entry:
                    raise ValueError(
                        f"n_omitted_differencing só é permitido no escopo BR em {cell_ctx}."
                    )
                if entry.get("suppressed") is True:
                    if entry.get("n") is not None or entry.get("q") is not None:
                        raise ValueError(f"Célula suprimida expõe dados em {cell_ctx}.")
                    suppressed_ufs += 1
                    suppressed += 1
                else:
                    _check_count(entry.get("n"), min_n, cell_ctx)

            if "BR" in scopes:
                br_ctx = f"{context}.anos.{year}.{metric}.BR"
                br_entry = scopes["BR"]
                has_diff_flag = "n_omitted_differencing" in br_entry
                if has_diff_flag and not isinstance(br_entry["n_omitted_differencing"], bool):
                    raise ValueError(
                        f"n_omitted_differencing deve ser bool em {br_ctx}: "
                        f"{br_entry['n_omitted_differencing']!r}."
                    )
                diff_flag = br_entry.get("n_omitted_differencing") is True
                if br_entry.get("suppressed") is True:
                    if br_entry.get("n") is not None or br_entry.get("q") is not None or diff_flag:
                        raise ValueError(f"Célula suprimida expõe dados em {br_ctx}.")
                    suppressed += 1
                elif suppressed_ufs == 1:
                    if br_entry.get("n") is not None or not diff_flag:
                        raise ValueError(
                            f"Com 1 UF suprimida, BR.n deve ser None e "
                            f"n_omitted_differencing=True em {br_ctx}."
                        )
                elif diff_flag:
                    raise ValueError(
                        f"n_omitted_differencing=True inconsistente com "
                        f"suppressed_ufs={suppressed_ufs} em {br_ctx}."
                    )
                else:
                    _check_count(br_entry.get("n"), min_n, br_ctx)
    return suppressed


def _validate_item_strings(item: dict[str, Any], ctx: str) -> None:
    area = item.get("area")
    if area not in _VALID_ENEM_AREAS:
        raise ValueError(f"Área inválida em {ctx}: {area!r}.")

    gab = item.get("gabarito")
    if not isinstance(gab, str) or not _GABARITO_CODE_RE.fullmatch(gab.upper()):
        raise ValueError(f"Violação Zero-Copyright em {ctx}.gabarito: {gab!r}.")

    tp_lingua = item.get("tp_lingua")
    if tp_lingua is not None and tp_lingua not in {"0", "1"}:
        raise ValueError(f"tp_lingua inválido em {ctx}: {tp_lingua!r}.")

    motivo = item.get("motivo_aban")
    if motivo is not None and (
        not isinstance(motivo, str)
        or len(motivo) > _MAX_SHORT_LABEL_LEN
        or "\n" in motivo
        or "\r" in motivo
    ):
        raise ValueError(f"Violação Zero-Copyright em {ctx}.motivo_aban: texto longo/inválido.")

    for key, val in item.items():
        if key in {"area", "gabarito", "tp_lingua", "motivo_aban"}:
            continue
        if isinstance(val, str) and (len(val) > _MAX_ITEM_STR_LEN or "\n" in val or "\r" in val):
            raise ValueError(
                f"Violação Zero-Copyright em {ctx}.{key}: texto longo ou multilinha não permitido."
            )


def _validate_items(data: dict[str, Any], min_n: int, context: str) -> int:
    """Valida k-anonymity e Zero-Copyright em ``enem-itens-2023-2025.json.gz``."""
    _check_min_group_header(data, min_n, context)
    anos = data.get("anos")
    if not isinstance(anos, dict):
        raise ValueError(f"Campo 'anos' ausente ou inválido em {context}.")
    suppressed = 0
    for year, yr_data in anos.items():
        if not isinstance(yr_data, dict):
            raise ValueError(f"Dados inválidos em {context}.anos[{year!r}].")
        provas = yr_data.get("provas", {})
        if not isinstance(provas, dict):
            raise ValueError(f"Campo 'provas' inválido em {context}.anos[{year!r}].")
        for co_prova, p_meta in provas.items():
            p_ctx = f"{context}.anos.{year}.provas.{co_prova}"
            if not isinstance(p_meta, dict):
                raise ValueError(f"Prova inválida em {p_ctx}.")
            if p_meta.get("area") not in _VALID_ENEM_AREAS:
                raise ValueError(f"Área inválida em {p_ctx}: {p_meta.get('area')!r}.")
            cor = p_meta.get("cor")
            if not isinstance(cor, str) or len(cor) > _MAX_COR_LEN or "\n" in cor or "\r" in cor:
                raise ValueError(f"Cor de caderno inválida em {p_ctx}: {cor!r}.")

        itens = yr_data.get("itens")
        if not isinstance(itens, list):
            raise ValueError(f"Campo 'itens' ausente ou inválido em {context}.anos[{year!r}].")
        for idx, item in enumerate(itens):
            i_ctx = f"{context}.anos.{year}.itens[{idx}]"
            if not isinstance(item, dict):
                raise ValueError(f"Item inválido em {i_ctx}.")
            _validate_item_strings(item, i_ctx)

            faixas = item.get("faixas", {})
            if not isinstance(faixas, dict):
                raise ValueError(f"Campo 'faixas' inválido em {i_ctx}.")

            suppressed_bands = 0
            for band_name, band_entry in faixas.items():
                b_ctx = f"{i_ctx}.faixas[{band_name!r}]"
                if not isinstance(band_entry, dict):
                    raise ValueError(f"Faixa inválida em {b_ctx}.")
                if band_entry.get("suppressed") is True:
                    if band_entry.get("n") is not None or band_entry.get("pct") is not None:
                        raise ValueError(f"Faixa suprimida expõe dados em {b_ctx}.")
                    suppressed_bands += 1
                    suppressed += 1
                else:
                    _check_count(band_entry.get("n"), min_n, b_ctx)

            if "n_omitted_differencing" in item and not isinstance(
                item["n_omitted_differencing"], bool
            ):
                raise ValueError(
                    f"n_omitted_differencing deve ser bool em {i_ctx}: "
                    f"{item['n_omitted_differencing']!r}."
                )
            diff_flag = item.get("n_omitted_differencing") is True

            if item.get("suppressed") is True:
                if item.get("n_respostas") is not None or faixas or diff_flag:
                    raise ValueError(f"Item suprimido expõe dados em {i_ctx}.")
                suppressed += 1
            elif suppressed_bands == 1:
                if item.get("n_respostas") is not None or not diff_flag:
                    raise ValueError(
                        f"Com 1 faixa suprimida, n_respostas deve ser None e "
                        f"n_omitted_differencing=True em {i_ctx}."
                    )
            elif diff_flag:
                raise ValueError(
                    f"n_omitted_differencing=True inconsistente com "
                    f"suppressed_bands={suppressed_bands} em {i_ctx}."
                )
            else:
                _check_count(
                    item.get("n_respostas"), min_n, f"{i_ctx}.n_respostas", allow_zero=True
                )
    return suppressed


def _validate_cadernos(data: dict[str, Any], context: str) -> None:
    """Valida Zero-Copyright e integridade estrutural de ``enem-cadernos-*.json.gz``."""
    ordens = data.get("ordens")
    if not isinstance(ordens, list) or not ordens:
        raise ValueError(f"Campo 'ordens' ausente ou inválido em {context}.")
    for o_idx, seq in enumerate(ordens):
        o_ctx = f"{context}.ordens[{o_idx}]"
        if not isinstance(seq, list) or not seq:
            raise ValueError(f"Ordenação inválida ou vazia em {o_ctx}.")
        seen_pos_tp: set[tuple[int, str | None]] = set()
        for r_idx, row in enumerate(seq):
            r_ctx = f"{o_ctx}[{r_idx}]"
            if not isinstance(row, list) or len(row) != 3:
                raise ValueError(f"Tupla de item inválida em {r_ctx}: esperado [pos, co_item, tp].")
            pos, co_item, tp_lingua = row
            if not _is_strict_int(pos) or pos < 1 or pos > 180:
                raise ValueError(f"CO_POSICAO inválido em {r_ctx}: {pos!r}.")
            if not _is_strict_int(co_item) or co_item <= 0:
                raise ValueError(f"CO_ITEM inválido em {r_ctx}: {co_item!r}.")
            if tp_lingua is not None and tp_lingua not in {"0", "1"}:
                raise ValueError(f"TP_LINGUA inválido em {r_ctx}: {tp_lingua!r}.")
            pair = (pos, tp_lingua)
            if pair in seen_pos_tp:
                raise ValueError(f"Duplicata (pos, tp_lingua)={pair!r} em {r_ctx}.")
            seen_pos_tp.add(pair)

    anos = data.get("anos")
    if not isinstance(anos, dict) or not anos:
        raise ValueError(f"Campo 'anos' ausente ou inválido em {context}.")
    for year, provas in anos.items():
        if not isinstance(provas, dict):
            raise ValueError(f"Provas inválidas em {context}.anos[{year!r}].")
        for co_prova, meta in provas.items():
            p_ctx = f"{context}.anos.{year}.{co_prova}"
            if not isinstance(meta, dict):
                raise ValueError(f"Caderno inválido em {p_ctx}.")
            area = meta.get("a")
            if area not in _VALID_ENEM_AREAS:
                raise ValueError(f"Área inválida em {p_ctx}: {area!r}.")
            cor = meta.get("c")
            if (
                not isinstance(cor, str)
                or not cor.strip()
                or len(cor) > _MAX_COR_LEN
                or "\n" in cor
                or "\r" in cor
            ):
                raise ValueError(f"Cor inválida em {p_ctx}: {cor!r}.")
            if not isinstance(meta.get("ad"), bool):
                raise ValueError(f"Campo 'ad' deve ser bool em {p_ctx}: {meta.get('ad')!r}.")
            o_ref = meta.get("o")
            if not _is_strict_int(o_ref) or o_ref < 0 or o_ref >= len(ordens):
                raise ValueError(f"Índice de ordem inválido em {p_ctx}: {o_ref!r}.")
            expected_len = 50 if area == "LC" else 45
            if len(ordens[o_ref]) != expected_len:
                raise ValueError(
                    f"Tamanho inválido em {p_ctx} ({area}): "
                    f"{len(ordens[o_ref])} itens (esperado: {expected_len})."
                )


def _validate_skills(data: dict[str, Any], min_n: int, context: str) -> int:
    """Valida k-anonymity e ausência de textos longos em ``enem-habilidades.json.gz``."""
    _check_min_group_header(data, min_n, context)
    suppressed = 0

    if "fadiga_por_ano" not in data or not isinstance(data["fadiga_por_ano"], dict):
        raise ValueError(f"Campo 'fadiga_por_ano' ausente ou inválido em {context}.")
    fadiga = data["fadiga_por_ano"]
    for year, areas_map in fadiga.items():
        if not isinstance(areas_map, dict):
            raise ValueError(f"Fadiga inválida em {context}.fadiga_por_ano[{year!r}].")
        for area, blocks in areas_map.items():
            if not isinstance(blocks, list):
                raise ValueError(f"Blocos inválidos em {context}.fadiga_por_ano.{year}.{area}.")
            for idx, blk in enumerate(blocks):
                b_ctx = f"{context}.fadiga_por_ano.{year}.{area}[{idx}]"
                if not isinstance(blk, dict):
                    raise ValueError(f"Bloco inválido em {b_ctx}.")
                if blk.get("suppressed") is True:
                    if (
                        blk.get("n") is not None
                        or blk.get("pct_branco") is not None
                        or blk.get("pct_dupla") is not None
                    ):
                        raise ValueError(f"Bloco suprimido expõe dados em {b_ctx}.")
                    suppressed += 1
                else:
                    _check_count(blk.get("n"), min_n, b_ctx, allow_zero=True)

    comp_lc = data.get("comparativo_lingua_lc")
    if not isinstance(comp_lc, dict) or "por_ano" not in comp_lc:
        raise ValueError(f"Campo 'comparativo_lingua_lc.por_ano' ausente em {context}.")
    por_ano = comp_lc["por_ano"]
    if not isinstance(por_ano, dict):
        raise ValueError(f"Campo 'comparativo_lingua_lc.por_ano' inválido em {context}.")
    for year, langs in por_ano.items():
        if not isinstance(langs, dict):
            raise ValueError(f"Comparativo inválido em {context}.comparativo_lingua_lc.{year}.")
        for label, entry in langs.items():
            l_ctx = f"{context}.comparativo_lingua_lc.{year}.{label}"
            if not isinstance(entry, dict):
                raise ValueError(f"Entrada inválida em {l_ctx}.")
            if entry.get("suppressed") is True:
                for hidden_key in (
                    "n",
                    "media_nota_lc",
                    "p50_nota_lc",
                    "p90_nota_lc",
                    "media_acertos",
                ):
                    if entry.get(hidden_key) is not None:
                        raise ValueError(f"Língua suprimida expõe '{hidden_key}' em {l_ctx}.")
                suppressed += 1
            else:
                _check_count(entry.get("n"), min_n, l_ctx, allow_zero=True)

    if "habilidades" not in data or not isinstance(data["habilidades"], list):
        raise ValueError(f"Campo 'habilidades' ausente ou inválido em {context}.")
    habilidades = data["habilidades"]
    for idx, hab in enumerate(habilidades):
        h_ctx = f"{context}.habilidades[{idx}]"
        if not isinstance(hab, dict):
            raise ValueError(f"Habilidade inválida em {h_ctx}.")
        if hab.get("area") not in _VALID_ENEM_AREAS:
            raise ValueError(f"Área inválida em {h_ctx}: {hab.get('area')!r}.")
        for key, val in hab.items():
            if isinstance(val, str) and (
                len(val) > _MAX_ITEM_STR_LEN or "\n" in val or "\r" in val
            ):
                raise ValueError(f"Violação Zero-Copyright em {h_ctx}.{key}: texto longo.")
    return suppressed


def _validate_redacao_toml(data: dict[str, Any], min_n: int, context: str) -> int:
    """Valida k-anonymity em ``redacao_*_estatisticas.toml``."""
    meta = data.get("meta")
    if not isinstance(meta, dict):
        raise ValueError(f"Seção [meta] ausente ou inválida em {context}.")
    _check_min_group_header(meta, min_n, f"{context}.meta")
    if "total_registros" in meta:
        _check_count(meta["total_registros"], min_n, f"{context}.meta.total_registros")
    if "redacoes_validas_n" in meta:
        _check_count(
            meta["redacoes_validas_n"], min_n, f"{context}.meta.redacoes_validas_n", allow_zero=True
        )

    suppressed = 0
    if "avaliadores" in data:
        avaliadores = data["avaliadores"]
        if not isinstance(avaliadores, dict):
            raise ValueError(f"Seção [avaliadores] inválida em {context}.")
        for av_key in ("avaliadas_n", "av3_n", "av4_n", "div_total_gt_100_n", "div_status_n"):
            if av_key in avaliadores:
                _check_count(
                    avaliadores[av_key], min_n, f"{context}.avaliadores.{av_key}", allow_zero=True
                )
        for n_key, pct_key in (
            ("av3_n", "av3_pct"),
            ("av4_n", "av4_pct"),
            ("div_total_gt_100_n", "div_total_gt_100_pct"),
            ("div_status_n", "div_status_pct"),
        ):
            if pct_key in avaliadores and n_key not in avaliadores:
                raise ValueError(
                    f"Campo '{pct_key}' exposto sem '{n_key}' em {context}.avaliadores."
                )

    status = data.get("status", {})
    if not isinstance(status, dict):
        raise ValueError(f"Seção [status] inválida em {context}.")
    suppressed_statuses = 0
    for code, st in status.items():
        s_ctx = f"{context}.status.{code}"
        if not isinstance(st, dict):
            raise ValueError(f"Status inválido em {s_ctx}.")
        if st.get("suppressed") is True:
            if "n" in st or "pct" in st:
                raise ValueError(f"Status suprimido expõe n/pct em {s_ctx}.")
            suppressed_statuses += 1
            suppressed += 1
        else:
            _check_count(st.get("n"), min_n, s_ctx, allow_zero=True)

    if suppressed_statuses == 1 and "total_registros" in meta:
        raise ValueError(
            f"Com 1 status suprimido, meta.total_registros deve ser omitido "
            f"contra inferência por subtração em {context}."
        )

    competencias = data.get("competencias", {})
    if not isinstance(competencias, dict):
        raise ValueError(f"Seção [competencias] inválida em {context}.")
    for comp, cs in competencias.items():
        c_ctx = f"{context}.competencias.{comp}"
        if not isinstance(cs, dict):
            raise ValueError(f"Competência inválida em {c_ctx}.")
        if cs.get("div_suppressed") is True and ("div_av1_av2_n" in cs or "div_av1_av2_pct" in cs):
            raise ValueError(f"Competência com div_suppressed=True expõe divergência em {c_ctx}.")
        for c_key in ("div_av1_av2_n", "div_av1_av2_pairs_n"):
            if c_key in cs:
                _check_count(cs[c_key], min_n, f"{c_ctx}.{c_key}", allow_zero=True)
        if cs.get("distribuicao_suppressed") is True and "distribuicao_0_200" in cs:
            raise ValueError(
                f"Competência com distribuicao_suppressed=True expõe histograma em {c_ctx}."
            )
        dist = cs.get("distribuicao_0_200")
        if dist is not None:
            if not isinstance(dist, list):
                raise ValueError(f"distribuicao_0_200 inválida em {c_ctx}.")
            for b_idx, b_count in enumerate(dist):
                _check_count(
                    b_count, min_n, f"{c_ctx}.distribuicao_0_200[{b_idx}]", allow_zero=True
                )

    gargalos = data.get("gargalos_por_faixa", [])
    if not isinstance(gargalos, list):
        raise ValueError(f"Seção [[gargalos_por_faixa]] inválida em {context}.")
    for idx, g in enumerate(gargalos):
        g_ctx = f"{context}.gargalos_por_faixa[{idx}]"
        if not isinstance(g, dict):
            raise ValueError(f"Gargalo inválido em {g_ctx}.")
        _check_count(g.get("n"), min_n, g_ctx)
    return suppressed


def _validate_tri_faixas_toml(data: dict[str, Any], context: str) -> None:
    """Valida compatibilidade estrita de ``tri_enem_faixas.toml`` contra ``TriEnemFaixasData``."""
    TriEnemFaixasData.model_validate(data)
    _assert_zero_pii(data, context=context)
    _assert_zero_copyright(data, context=context)


def _infer_root_dir(manifest_path: Path) -> Path:
    parts = manifest_path.resolve().parts
    if len(parts) >= 3 and parts[-2] == "data" and parts[-3] == "web":
        return manifest_path.resolve().parent.parent.parent
    return manifest_path.resolve().parent


def validate_enem_artifacts(
    manifest_path: Path,
    *,
    root_dir: Path | None = None,
    min_group_n: int = MIN_ENEM_GROUP_N,
    max_gzip_bytes: int = MAX_ENEM_OFFLINE_GZIP_BYTES,
) -> dict[str, Any]:
    """Audita manifesto e artefatos ENEM (SHA-256, budget, Zero-PII, Zero-Copyright, n>=10)."""
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifesto ENEM não encontrado: {manifest_path}")
    if min_group_n < MIN_ENEM_GROUP_N:
        raise ValueError(f"min_group_n ({min_group_n}) não pode ser menor que {MIN_ENEM_GROUP_N}.")

    raw_manifest = json.loads(
        manifest_path.read_text(encoding="utf-8"),
        parse_constant=_reject_json_constant,
    )
    if not isinstance(raw_manifest, dict):
        raise ValueError(f"Manifesto ENEM inválido (esperado objeto JSON): {manifest_path}")
    _assert_zero_pii(raw_manifest, context=manifest_path.name)
    _assert_zero_copyright(raw_manifest, context=manifest_path.name)
    manifest = EnemManifest.model_validate(raw_manifest)

    effective_min_n = max(min_group_n, manifest.min_group_n)
    resolved_root = (root_dir or _infer_root_dir(manifest_path)).resolve()

    for year_key, summary in sorted(manifest.alinhamento.items()):
        if summary.real_mismatches > 0:
            raise ValueError(
                f"Alinhamento com divergências reais em {year_key}: "
                f"real_mismatches={summary.real_mismatches}."
            )

    total_gzip_bytes = 0
    suppressed_cells = 0
    verified_artifacts = 0
    validated_tri_toml = False

    for key, meta in sorted(manifest.artefatos.items()):
        artifact_path = (resolved_root / meta.filename).resolve()
        if not artifact_path.is_relative_to(resolved_root):
            raise ValueError(f"Caminho fora de root_dir no manifesto ENEM: {meta.filename!r}.")
        if not artifact_path.exists():
            raise FileNotFoundError(f"Artefato ENEM ausente ({key}): {artifact_path}")

        canonical_rel = artifact_path.relative_to(resolved_root).as_posix()
        canonical_lower = canonical_rel.lower()

        disk_bytes = artifact_path.read_bytes()
        actual_sha = compute_bytes_sha256(disk_bytes)
        if actual_sha != meta.sha256:
            raise ValueError(
                f"SHA-256 divergente em {key} ({meta.filename}): "
                f"manifesto={meta.sha256}, atual={actual_sha}."
            )

        is_gz = canonical_lower.endswith(".gz")
        if is_gz and meta.size_bytes_gzip is None:
            raise ValueError(
                f"Artefato gzipado {key} ({meta.filename}) deve declarar size_bytes_gzip."
            )
        if not is_gz and meta.size_bytes_gzip is not None:
            raise ValueError(
                f"Artefato não-gzipado {key} ({meta.filename}) não deve declarar size_bytes_gzip."
            )

        if is_gz:
            assert meta.size_bytes_gzip is not None
            if len(disk_bytes) != meta.size_bytes_gzip:
                raise ValueError(
                    f"size_bytes_gzip divergente em {key} ({meta.filename}): "
                    f"manifesto={meta.size_bytes_gzip}, real={len(disk_bytes)}."
                )
            raw_bytes = gzip.decompress(disk_bytes)
            if len(raw_bytes) != meta.size_bytes_raw:
                raise ValueError(
                    f"size_bytes_raw divergente em {key} ({meta.filename}): "
                    f"manifesto={meta.size_bytes_raw}, real={len(raw_bytes)}."
                )
            if canonical_lower.startswith("web/data/"):
                total_gzip_bytes += len(disk_bytes)
        else:
            raw_bytes = disk_bytes
            if len(raw_bytes) != meta.size_bytes_raw:
                raise ValueError(
                    f"size_bytes_raw divergente em {key} ({meta.filename}): "
                    f"manifesto={meta.size_bytes_raw}, real={len(raw_bytes)}."
                )

        if canonical_lower.endswith(".toml"):
            parsed_toml = tomllib.loads(raw_bytes.decode("utf-8"))
            _assert_zero_pii(parsed_toml, context=meta.filename)
            _assert_zero_copyright(parsed_toml, context=meta.filename)
            if key == "curves" or artifact_path.name == "tri_enem_faixas.toml":
                _validate_tri_faixas_toml(parsed_toml, meta.filename)
                validated_tri_toml = True
            elif key == "redacao" or artifact_path.name.startswith("redacao_"):
                suppressed_cells += _validate_redacao_toml(
                    parsed_toml, effective_min_n, meta.filename
                )
        elif canonical_lower.endswith(".json.gz") or canonical_lower.endswith(".json"):
            parsed_json = json.loads(raw_bytes.decode("utf-8"))
            if not isinstance(parsed_json, dict):
                raise ValueError(f"Payload JSON inválido em {meta.filename}: esperado objeto.")
            _assert_zero_pii(parsed_json, context=meta.filename)
            _assert_zero_copyright(parsed_json, context=meta.filename)
            if key == "curves_detail" or artifact_path.name == "enem-tri-curvas.json.gz":
                suppressed_cells += _validate_tri_curves_detail(
                    parsed_json, effective_min_n, meta.filename
                )
            elif key == "percentiles" or artifact_path.name == "enem-percentis.json.gz":
                suppressed_cells += _validate_percentiles(
                    parsed_json, effective_min_n, meta.filename
                )
            elif key == "items" or artifact_path.name.startswith("enem-itens-"):
                suppressed_cells += _validate_items(parsed_json, effective_min_n, meta.filename)
            elif key == "cadernos" or artifact_path.name.startswith("enem-cadernos-"):
                _validate_cadernos(parsed_json, meta.filename)
            elif key == "skills" or artifact_path.name == "enem-habilidades.json.gz":
                suppressed_cells += _validate_skills(parsed_json, effective_min_n, meta.filename)
        else:
            raise ValueError(f"Extensão não suportada para artefato ENEM: {meta.filename!r}.")

        verified_artifacts += 1

    if total_gzip_bytes >= max_gzip_bytes:
        raise ValueError(
            f"Budget offline ENEM excedido: {total_gzip_bytes:,} bytes >= "
            f"{max_gzip_bytes:,} bytes ({max_gzip_bytes // 1024} KB)."
        )

    tri_toml_path = resolved_root / "src" / "estudante_br" / "data" / "tri_enem_faixas.toml"
    if not validated_tri_toml and tri_toml_path.exists():
        _validate_tri_faixas_toml(
            tomllib.loads(tri_toml_path.read_text(encoding="utf-8")),
            "src/estudante_br/data/tri_enem_faixas.toml",
        )
        validated_tri_toml = True

    return {
        "edicoes": list(manifest.edicoes),
        "min_group_n": effective_min_n,
        "verified_artifacts": verified_artifacts,
        "total_gzip_bytes": total_gzip_bytes,
        "max_gzip_bytes": max_gzip_bytes,
        "suppressed_cells": suppressed_cells,
        "tri_toml_validated": validated_tri_toml,
    }


def validate_tecnico_files(
    catalog_path: Path,
    manifest_path: Path,
    *,
    min_offers: int = 15_000,
) -> dict[str, Any]:
    """Valida integridade, SHA-256, tamanho (< 350 KB) e cobertura do catálogo Técnico."""
    if not catalog_path.exists():
        raise FileNotFoundError(f"Catálogo Técnico não encontrado: {catalog_path}")
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifesto Técnico não encontrado: {manifest_path}")

    manifest = TecnicoManifest.model_validate_json(manifest_path.read_text(encoding="utf-8"))
    gz_bytes = catalog_path.read_bytes()
    actual_sha = compute_bytes_sha256(gz_bytes)
    if actual_sha != manifest.sha256:
        raise ValueError(
            f"SHA-256 Técnico divergente: esperado={manifest.sha256}, atual={actual_sha}."
        )
    if len(gz_bytes) != manifest.size_bytes:
        raise ValueError(
            f"Tamanho Técnico divergente: manifesto={manifest.size_bytes}, real={len(gz_bytes)}."
        )
    if len(gz_bytes) >= MAX_TECNICO_GZIP_BYTES:
        raise ValueError(
            f"Catálogo Técnico excede limite de {MAX_TECNICO_GZIP_BYTES:,} bytes "
            f"({len(gz_bytes):,})."
        )

    data: dict[str, Any] = json.loads(gzip.decompress(gz_bytes).decode("utf-8"))
    ofertas = data.get("ofertas", [])
    tables = data.get("tables", {})
    ufs = tables.get("ufs", [])
    if len(ofertas) != manifest.total_ofertas:
        raise ValueError(
            f"total_ofertas divergente: manifesto={manifest.total_ofertas}, real={len(ofertas)}."
        )
    if len(ofertas) < min_offers:
        raise ValueError(f"Ofertas técnicas ({len(ofertas)}) abaixo do mínimo ({min_offers}).")
    if len(ufs) != 27 or manifest.total_ufs != 27:
        raise ValueError(f"Cobertura nacional incompleta no Técnico: ufs={len(ufs)}.")

    for idx, row in enumerate(ofertas[:500]):
        if not isinstance(row, list) or len(row) != 11:
            raise ValueError(f"Registro Técnico inválido no índice {idx}: esperado 11 campos.")

    return {
        "total_ofertas": manifest.total_ofertas,
        "total_escolas": manifest.total_escolas,
        "total_ufs": manifest.total_ufs,
        "size_bytes": len(gz_bytes),
        "sha256": actual_sha,
    }


def _validate_enem_year_counts_map(
    counts: dict[str, int],
    *,
    allowed_year_keys: set[str],
    context: str,
) -> None:
    for yk, cnt in counts.items():
        if yk not in allowed_year_keys:
            raise ValueError(
                f"Ano ENEM não permitido em {context}: {yk!r} "
                f"(permitidos: {sorted(allowed_year_keys)})."
            )
        if not _is_strict_int(cnt) or cnt < 0:
            raise ValueError(f"Contagem ENEM inválida em {context}[{yk!r}]: {cnt!r}.")


def validate_escolas_enem_payload(
    enem_obj: Any,
    *,
    min_n: int = MIN_ENEM_GROUP_N,
    allowed_school_ids: set[int] | None = None,
    context: str = "escolas.enem",
) -> tuple[int, dict[str, int]]:
    """Valida schema ``col_delta_p50_iqr_v1``, allowlist, k-anonymity (n>=10), IQR e Zero-PII."""
    if min_n < MIN_ENEM_GROUP_N:
        raise ValueError(f"Violação k-anonymity em {context}: min_n={min_n} < {MIN_ENEM_GROUP_N}.")
    if not isinstance(enem_obj, dict):
        raise ValueError(f"Campo 'enem' inválido em {context}: esperado objeto JSON.")
    _assert_zero_pii(enem_obj, context=context)
    _assert_zero_copyright(enem_obj, context=context)

    extra_keys = set(enem_obj) - _ALLOWED_ENEM_ESCOLAS_KEYS
    if extra_keys:
        raise ValueError(f"Chaves não permitidas em {context}: {sorted(extra_keys)}.")

    if enem_obj.get("format") != ENEM_ESCOLAS_FORMAT:
        raise ValueError(
            f"Formato ENEM inválido em {context}: {enem_obj.get('format')!r} "
            f"(esperado {ENEM_ESCOLAS_FORMAT!r})."
        )
    if enem_obj.get("red_inclui_zeros") is not True:
        raise ValueError(
            f"Campo obrigatório 'red_inclui_zeros' deve ser True em {context}: "
            f"{enem_obj.get('red_inclui_zeros')!r}."
        )
    declared_min_n = enem_obj.get("min_n")
    if not _is_strict_int(declared_min_n) or declared_min_n < min_n:
        raise ValueError(f"Violação k-anonymity em {context}: min_n={declared_min_n!r} < {min_n}.")
    effective_min_n = max(min_n, declared_min_n)

    areas = enem_obj.get("areas")
    if areas != list(ENEM_ESCOLAS_AREAS):
        raise ValueError(
            f"Áreas ENEM inválidas em {context}: {areas!r} (esperado {list(ENEM_ESCOLAS_AREAS)!r})."
        )

    anos = enem_obj.get("anos")
    if not isinstance(anos, dict) or not anos:
        raise ValueError(f"Campo 'anos' ausente ou inválido em {context}.")

    allowed_year_keys = {str(y) for y in ENEM_ESCOLAS_ALLOWED_YEARS}
    expected_cols = len(ENEM_ESCOLAS_AREAS) * 3
    counts_by_year: dict[str, int] = {}
    distinct_ids: set[int] = set()

    for year_key, block in anos.items():
        if year_key not in allowed_year_keys:
            raise ValueError(
                f"Ano ENEM não permitido em {context}: {year_key!r} "
                f"(permitidos: {sorted(allowed_year_keys)})."
            )
        y_ctx = f"{context}.anos.{year_key}"
        if not isinstance(block, dict):
            raise ValueError(f"Bloco inválido em {y_ctx}.")
        block_extra = set(block) - _ALLOWED_ENEM_ESCOLAS_BLOCK_KEYS
        if block_extra:
            raise ValueError(f"Chaves não permitidas em {y_ctx}: {sorted(block_extra)}.")
        e_col = block.get("e")
        n_col = block.get("n")
        cols = block.get("c")
        if not isinstance(e_col, list) or not isinstance(n_col, list) or not isinstance(cols, list):
            raise ValueError(f"Colunas e/n/c ausentes ou inválidas em {y_ctx}.")
        if len(cols) != expected_cols:
            raise ValueError(
                f"Quantidade de colunas inválida em {y_ctx}.c: {len(cols)} "
                f"(esperado {expected_cols})."
            )
        row_count = len(e_col)
        if row_count == 0:
            raise ValueError(f"Bloco vazio em {y_ctx}.")
        if len(n_col) != row_count:
            raise ValueError(
                f"Tamanho divergente entre e ({row_count}) e n ({len(n_col)}) em {y_ctx}."
            )
        for c_idx, col in enumerate(cols):
            if not isinstance(col, list) or len(col) != row_count:
                raise ValueError(f"Coluna {c_idx} com tamanho inválido em {y_ctx}.c.")

        co_acc = 0
        for idx in range(row_count):
            r_ctx = f"{y_ctx}[{idx}]"
            delta = e_col[idx]
            if not _is_strict_int(delta) or delta <= 0:
                raise ValueError(f"Código/delta escolar inválido em {r_ctx}: {delta!r}.")
            co_acc = delta if idx == 0 else co_acc + delta
            if co_acc < 10_000_000 or co_acc > 99_999_999:
                raise ValueError(f"Código INEP fora de 8 dígitos em {r_ctx}: {co_acc}.")
            if allowed_school_ids is not None and co_acc not in allowed_school_ids:
                raise ValueError(
                    f"Escola {co_acc} em {r_ctx} não consta na lista de escolas do shard."
                )
            distinct_ids.add(co_acc)

            n_val = n_col[idx]
            if not _is_strict_int(n_val) or n_val < effective_min_n:
                raise ValueError(
                    f"Violação k-anonymity em {r_ctx} (escola {co_acc}): "
                    f"n={n_val!r} < {effective_min_n}."
                )

            for area_idx, area_name in enumerate(ENEM_ESCOLAS_AREAS):
                base = area_idx * 3
                p50 = cols[base][idx]
                lo = cols[base + 1][idx]
                hi = cols[base + 2][idx]
                a_ctx = f"{r_ctx}.{area_name}"
                if p50 is None and lo is None and hi is None:
                    if area_idx != 4:
                        raise ValueError(f"Área objetiva ausente em {a_ctx}.")
                    continue
                if not (_is_strict_int(p50) and _is_strict_int(lo) and _is_strict_int(hi)):
                    raise ValueError(
                        f"Valores não-inteiros em {a_ctx}: p50={p50!r}, lo={lo!r}, hi={hi!r}."
                    )
                if lo < 0 or hi < 0:
                    raise ValueError(f"Deltas IQR negativos em {a_ctx}: lo={lo}, hi={hi}.")
                p25 = p50 - lo
                p75 = p50 + hi
                if not (0 <= p25 <= p50 <= p75 <= 1000):
                    raise ValueError(f"IQR inválido em {a_ctx}: p25={p25}, p50={p50}, p75={p75}.")

        counts_by_year[str(year_key)] = row_count

    return len(distinct_ids), dict(sorted(counts_by_year.items()))


def validate_escolas_files(
    manifest_path: Path,
    *,
    escolas_dir: Path | None = None,
    min_total_escolas: int = 170_000,
) -> dict[str, Any]:
    """Valida manifesto nacional das 27 UFs e, se --escolas-dir dado, todos os shards."""
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifesto de Escolas não encontrado: {manifest_path}")

    raw_manifest = json.loads(
        manifest_path.read_text(encoding="utf-8"),
        parse_constant=_reject_json_constant,
    )
    if not isinstance(raw_manifest, dict):
        raise ValueError(f"Manifesto de Escolas inválido (esperado objeto JSON): {manifest_path}")
    _assert_zero_pii(raw_manifest, context=manifest_path.name)
    _assert_zero_copyright(raw_manifest, context=manifest_path.name)
    manifest = EscolasManifest.model_validate(raw_manifest)
    if manifest.total_ufs != 27 or len(manifest.ufs) != 27:
        raise ValueError(f"Manifesto de Escolas deve conter 27 UFs (atual: {len(manifest.ufs)}).")

    sum_escolas = sum(entry.total_escolas for entry in manifest.ufs.values())
    if sum_escolas != manifest.total_escolas:
        raise ValueError(
            f"Soma das UFs ({sum_escolas}) difere de total_escolas ({manifest.total_escolas})."
        )
    if manifest.total_escolas < min_total_escolas:
        raise ValueError(
            f"Total de escolas ({manifest.total_escolas}) abaixo de {min_total_escolas}."
        )

    allowed_year_keys = {str(y) for y in ENEM_ESCOLAS_ALLOWED_YEARS}
    if manifest.enem_min_n is not None and manifest.enem_min_n < MIN_ENEM_GROUP_N:
        raise ValueError(
            f"Manifesto de Escolas viola k-anonymity: enem_min_n={manifest.enem_min_n} "
            f"< {MIN_ENEM_GROUP_N}."
        )
    if manifest.enem_anos is not None:
        if not manifest.enem_anos:
            raise ValueError("Manifesto de Escolas contém enem_anos vazio.")
        if len(manifest.enem_anos) != len(set(manifest.enem_anos)):
            raise ValueError(
                f"Manifesto de Escolas contém enem_anos duplicado: {manifest.enem_anos}."
            )
        invalid_years = [y for y in manifest.enem_anos if y not in ENEM_ESCOLAS_ALLOWED_YEARS]
        if invalid_years:
            raise ValueError(f"Manifesto de Escolas contém anos ENEM inválidos: {invalid_years}.")
    if manifest.enem_escolas_por_ano is not None:
        _validate_enem_year_counts_map(
            manifest.enem_escolas_por_ano,
            allowed_year_keys=allowed_year_keys,
            context=f"{manifest_path.name}.enem_escolas_por_ano",
        )
        if manifest.enem_anos is not None:
            extra_yr = set(manifest.enem_escolas_por_ano) - {str(y) for y in manifest.enem_anos}
            if extra_yr:
                raise ValueError(
                    f"manifest.enem_escolas_por_ano contém anos fora de enem_anos: "
                    f"{sorted(extra_yr)}."
                )

    uf_enem_flags = [entry.escolas_com_enem is not None for entry in manifest.ufs.values()]
    if any(uf_enem_flags) and not all(uf_enem_flags):
        raise ValueError(
            "Manifesto inconsistente: escolas_com_enem declarado apenas para parte das UFs."
        )
    uf_enem_year_flags = [entry.enem_escolas_por_ano is not None for entry in manifest.ufs.values()]
    if any(uf_enem_year_flags) and not all(uf_enem_year_flags):
        raise ValueError(
            "Manifesto inconsistente: enem_escolas_por_ano declarado apenas para parte das UFs."
        )

    declared_year_keys = (
        {str(y) for y in manifest.enem_anos} if manifest.enem_anos is not None else None
    )
    for uf, entry in sorted(manifest.ufs.items()):
        if entry.enem_escolas_por_ano is not None:
            _validate_enem_year_counts_map(
                entry.enem_escolas_por_ano,
                allowed_year_keys=allowed_year_keys,
                context=f"{manifest_path.name}.ufs.{uf}.enem_escolas_por_ano",
            )
            if declared_year_keys is not None:
                extra_uf_yr = set(entry.enem_escolas_por_ano) - declared_year_keys
                if extra_uf_yr:
                    raise ValueError(
                        f"ufs.{uf}.enem_escolas_por_ano contém anos fora de enem_anos: "
                        f"{sorted(extra_uf_yr)}."
                    )

    if manifest.enem_escolas_total is not None and all(uf_enem_flags):
        sum_enem = sum(int(entry.escolas_com_enem or 0) for entry in manifest.ufs.values())
        if sum_enem != manifest.enem_escolas_total:
            raise ValueError(
                f"Soma de escolas_com_enem ({sum_enem}) difere de "
                f"enem_escolas_total ({manifest.enem_escolas_total})."
            )
    if manifest.enem_escolas_por_ano is not None and all(uf_enem_year_flags):
        sum_by_year: dict[str, int] = {}
        for entry in manifest.ufs.values():
            assert entry.enem_escolas_por_ano is not None
            for yk, cnt in entry.enem_escolas_por_ano.items():
                sum_by_year[yk] = sum_by_year.get(yk, 0) + cnt
        if dict(sorted(sum_by_year.items())) != dict(sorted(manifest.enem_escolas_por_ano.items())):
            raise ValueError(
                f"Soma de enem_escolas_por_ano ({dict(sorted(sum_by_year.items()))}) difere de "
                f"manifest.enem_escolas_por_ano ({manifest.enem_escolas_por_ano})."
            )

    max_shard_bytes = max(entry.size_bytes for entry in manifest.ufs.values())
    if max_shard_bytes >= MAX_ESCOLA_SHARD_BYTES:
        raise ValueError(f"Shard estadual excede limite de 1 MB ({max_shard_bytes:,} bytes).")

    verified_shards = 0
    verified_enem_escolas = 0
    verified_enem_by_year: dict[str, int] = {}
    verified_enem_years_seen: set[int] = set()
    if escolas_dir is not None:
        escolas_root = escolas_dir.resolve()
        for uf, entry in sorted(manifest.ufs.items()):
            shard_path = (escolas_root / entry.filename).resolve()
            if not shard_path.is_relative_to(escolas_root):
                raise ValueError(
                    f"Caminho fora de escolas_dir no manifesto ({uf}): {entry.filename!r}."
                )
            if not shard_path.exists():
                raise FileNotFoundError(f"Shard ausente em {escolas_dir}: {entry.filename}")
            gz_bytes = shard_path.read_bytes()
            if len(gz_bytes) != entry.size_bytes:
                raise ValueError(
                    f"Tamanho do shard {uf} divergente: manifesto={entry.size_bytes}, "
                    f"real={len(gz_bytes)}."
                )
            if len(gz_bytes) >= MAX_ESCOLA_SHARD_BYTES:
                raise ValueError(f"Shard {uf} excede 1 MB: {len(gz_bytes):,} bytes.")
            actual_sha = compute_bytes_sha256(gz_bytes)
            if actual_sha != entry.sha256:
                raise ValueError(
                    f"SHA-256 do shard {uf} divergente: manifesto={entry.sha256}, "
                    f"atual={actual_sha}."
                )
            data = json.loads(gzip.decompress(gz_bytes).decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError(f"Payload inválido em {entry.filename}: esperado objeto JSON.")
            _assert_zero_pii(data, context=entry.filename)
            _assert_zero_copyright(data, context=entry.filename)
            if str(data.get("uf", "")).upper() != uf:
                raise ValueError(f"UF interna divergente em {entry.filename}: {data.get('uf')}.")
            rows = data.get("escolas", [])
            if len(rows) != entry.total_escolas:
                raise ValueError(
                    f"Contagem de escolas em {uf} divergente: manifesto={entry.total_escolas}, "
                    f"real={len(rows)}."
                )
            ideb_count = sum(1 for row in rows if len(row) >= 10 and row[9] is not None)
            if ideb_count != entry.escolas_com_ideb:
                raise ValueError(
                    f"escolas_com_ideb em {uf} divergente: manifesto={entry.escolas_com_ideb}, "
                    f"real={ideb_count}."
                )
            municipios = data.get("tables", {}).get("municipios", [])
            for r_idx, row in enumerate(rows[:200]):
                if len(row) != 10:
                    raise ValueError(f"Linha inválida em {uf}[{r_idx}]: {len(row)} colunas.")
                if not (0 <= int(row[2]) < len(municipios)):
                    raise ValueError(f"mun_idx inválido em {uf}[{r_idx}]: {row[2]}.")

            school_ids = {int(row[0]) for row in rows if len(row) >= 1}
            if "enem" in data:
                uf_enem_distinct, uf_enem_by_year = validate_escolas_enem_payload(
                    data["enem"],
                    min_n=manifest.enem_min_n or MIN_ENEM_GROUP_N,
                    allowed_school_ids=school_ids,
                    context=f"{entry.filename}.enem",
                )
                if (
                    entry.escolas_com_enem is not None
                    and entry.escolas_com_enem != uf_enem_distinct
                ):
                    raise ValueError(
                        f"escolas_com_enem em {uf} divergente: manifesto={entry.escolas_com_enem}, "
                        f"real={uf_enem_distinct}."
                    )
                if (
                    entry.enem_escolas_por_ano is not None
                    and dict(sorted(entry.enem_escolas_por_ano.items())) != uf_enem_by_year
                ):
                    raise ValueError(
                        f"enem_escolas_por_ano em {uf} divergente: "
                        f"manifesto={entry.enem_escolas_por_ano}, real={uf_enem_by_year}."
                    )
                verified_enem_escolas += uf_enem_distinct
                for yk, cnt in uf_enem_by_year.items():
                    verified_enem_by_year[yk] = verified_enem_by_year.get(yk, 0) + cnt
                    verified_enem_years_seen.add(int(yk))
            else:
                if entry.escolas_com_enem is not None and entry.escolas_com_enem > 0:
                    raise ValueError(
                        f"Manifesto declara escolas_com_enem={entry.escolas_com_enem} em {uf}, "
                        f"mas chave 'enem' está ausente em {entry.filename}."
                    )
                if entry.enem_escolas_por_ano:
                    raise ValueError(
                        f"Manifesto declara enem_escolas_por_ano={entry.enem_escolas_por_ano} "
                        f"em {uf}, mas chave 'enem' está ausente em {entry.filename}."
                    )
            verified_shards += 1

        if (
            manifest.enem_escolas_total is not None
            and verified_enem_escolas != manifest.enem_escolas_total
        ):
            raise ValueError(
                f"Total ENEM verificado nos shards ({verified_enem_escolas}) difere de "
                f"manifest.enem_escolas_total ({manifest.enem_escolas_total})."
            )
        if manifest.enem_escolas_por_ano is not None and dict(
            sorted(verified_enem_by_year.items())
        ) != dict(sorted(manifest.enem_escolas_por_ano.items())):
            raise ValueError(
                f"Contagem ENEM por ano verificada nos shards "
                f"({dict(sorted(verified_enem_by_year.items()))}) difere de "
                f"manifest.enem_escolas_por_ano ({manifest.enem_escolas_por_ano})."
            )
        if manifest.enem_anos is not None and verified_enem_years_seen:
            unexpected_years = verified_enem_years_seen - set(manifest.enem_anos)
            if unexpected_years:
                raise ValueError(
                    f"Shards contêm anos ENEM não declarados em manifest.enem_anos: "
                    f"{sorted(unexpected_years)}."
                )

    return {
        "total_escolas": manifest.total_escolas,
        "total_ufs": manifest.total_ufs,
        "max_shard_bytes": max_shard_bytes,
        "verified_shards": verified_shards,
        "verified_enem_escolas": verified_enem_escolas,
        "release_tag": manifest.release_tag,
    }


def _validate_prouni_faixa(value: Any, context: str) -> None:
    if value is None or value == "SC":
        return
    if not _is_strict_int(value) or value not in {1, 2, 3, 4, 5}:
        raise ValueError(f"Faixa e-MEC inválida em {context}: {value!r}.")


PROUNI_MIN_GROUP_N = 10


def _assert_prouni_min_group_n(obj: Any, *, context: str) -> None:
    """Exige supressão/piso n >= 10 em qualquer bloco agregado com chave n_grupo/grupo_n."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            if str(key).strip().lower() in {"n_grupo", "grupo_n"}:
                if not _is_strict_int(value) or value < PROUNI_MIN_GROUP_N:
                    raise ValueError(
                        f"Violação de supressão (min_group_n={PROUNI_MIN_GROUP_N}) em "
                        f"{context}.{key}: {value!r}."
                    )
            else:
                _assert_prouni_min_group_n(value, context=f"{context}.{key}")
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _assert_prouni_min_group_n(item, context=f"{context}[{idx}]")


def _validate_prouni_shard_payload(
    shard: dict[str, Any],
    *,
    uf: str,
    entry: dict[str, Any],
    context: str,
) -> None:
    extra_top = set(shard.keys()) - _ALLOWED_PROUNI_SHARD_KEYS
    if extra_top:
        raise ValueError(f"Chaves extras não permitidas em {context}: {sorted(extra_top)}.")
    required_top = _ALLOWED_PROUNI_SHARD_KEYS - {"polos_ead_meta"}
    missing_top = required_top - set(shard.keys())
    if missing_top:
        raise ValueError(f"Chaves obrigatórias ausentes em {context}: {sorted(missing_top)}.")
    if shard["schema"] != _PROUNI_SCHEMA_ID:
        raise ValueError(f"schema inválido em {context}: {shard['schema']!r}.")
    if shard["uf"] != uf:
        raise ValueError(f"uf divergente em {context}: {shard['uf']!r} != {uf!r}.")

    edicoes = shard["edicoes"]
    if not isinstance(edicoes, list) or not all(
        isinstance(e, str) and _PROUNI_EDITION_RE.fullmatch(e) for e in edicoes
    ):
        raise ValueError(f"edicoes inválidas em {context}: {edicoes!r}.")
    if edicoes != sorted(set(edicoes)):
        raise ValueError(f"edicoes devem ser ordenadas e únicas em {context}.")
    n_ed = len(edicoes)

    tables = shard["tables"]
    if not isinstance(tables, dict):
        raise ValueError(f"tables deve ser objeto em {context}.")
    extra_t = set(tables.keys()) - _ALLOWED_PROUNI_TABLES_KEYS
    missing_t = _REQUIRED_PROUNI_TABLES_KEYS - set(tables.keys())
    if extra_t or missing_t:
        raise ValueError(
            f"tables inválido em {context}: extras={sorted(extra_t)}, ausentes={sorted(missing_t)}."
        )
    for t_key in _REQUIRED_PROUNI_TABLES_KEYS:
        if not isinstance(tables[t_key], list) or not all(
            isinstance(x, str) for x in tables[t_key]
        ):
            raise ValueError(f"tables.{t_key} deve ser lista de strings em {context}.")
    if "municipios_ibge" in tables and (
        not isinstance(tables["municipios_ibge"], list)
        or len(tables["municipios_ibge"]) != len(tables["municipios"])
        or not all(_is_strict_int(x) for x in tables["municipios_ibge"])
    ):
        raise ValueError(f"tables.municipios_ibge inválido em {context}.")

    ensino_list = tables["ensino"]
    mod_list = tables["mod_codigos"]
    if not set(ensino_list) <= _PROUNI_ALLOWED_ENSINO:
        raise ValueError(f"tables.ensino fora do domínio fechado em {context}: {ensino_list!r}.")
    if not set(mod_list) <= _PROUNI_ALLOWED_MODALIDADES:
        raise ValueError(f"tables.mod_codigos fora do domínio fechado em {context}: {mod_list!r}.")
    if set(shard["ensino_coberto"]) != set(ensino_list):
        raise ValueError(f"ensino_coberto diverge de tables.ensino em {context}.")
    if set(shard["modalidades_cobertas"]) != set(mod_list):
        raise ValueError(f"modalidades_cobertas diverge de tables.mod_codigos em {context}.")

    ofertas = shard["ofertas"]
    if not isinstance(ofertas, list):
        raise ValueError(f"ofertas deve ser lista em {context}.")
    ies_ids_seen: set[int] = set()
    ofertas_com_corte = 0
    for idx, of in enumerate(ofertas):
        of_ctx = f"{context}.ofertas[{idx}]"
        if not isinstance(of, list) or len(of) != 12:
            raise ValueError(f"Tupla de oferta inválida em {of_ctx} (esperado 12 elementos).")
        co_ies, co_curso, ci, si, ni, cpi, mi, gi, ti, ei, tp_bolsa, serie = of
        if not _is_strict_int(co_ies) or co_ies <= 0:
            raise ValueError(f"co_ies inválido em {of_ctx}: {co_ies!r}.")
        if not _is_strict_int(co_curso) or co_curso <= 0:
            raise ValueError(f"co_curso inválido em {of_ctx}: {co_curso!r}.")
        ies_ids_seen.add(co_ies)
        _check_interned_str(tables["cursos"], ci, f"{of_ctx}.curso_idx")
        _check_interned_str(tables["ies_sigla"], si, f"{of_ctx}.ies_sigla_idx")
        _check_interned_str(tables["ies_nome"], ni, f"{of_ctx}.ies_nome_idx")
        _check_interned_str(tables["campi"], cpi, f"{of_ctx}.campus_idx")
        _check_interned_str(tables["municipios"], mi, f"{of_ctx}.municipio_idx")
        _check_interned_str(tables["graus"], gi, f"{of_ctx}.grau_idx")
        _check_interned_str(tables["turnos"], ti, f"{of_ctx}.turno_idx")
        _check_interned_str(ensino_list, ei, f"{of_ctx}.ensino_idx")
        if tp_bolsa not in {"I", "P"}:
            raise ValueError(f"tipo_bolsa inválido em {of_ctx}: {tp_bolsa!r}.")
        if not isinstance(serie, dict):
            raise ValueError(f"serie deve ser objeto em {of_ctx}.")
        extra_s = set(serie.keys()) - _ALLOWED_PROUNI_SERIE_KEYS
        missing_s = _REQUIRED_PROUNI_SERIE_KEYS - set(serie.keys())
        if extra_s or missing_s:
            raise ValueError(
                f"serie inválida em {of_ctx}: extras={sorted(extra_s)}, "
                f"ausentes={sorted(missing_s)}."
            )
        vagas_ult = serie["vagas_ult_edicao"]
        if not isinstance(vagas_ult, dict):
            raise ValueError(f"vagas_ult_edicao inválido em {of_ctx}.")
        for mk, v in vagas_ult.items():
            if not str(mk).isdigit() or not (0 <= int(mk) < len(mod_list)):
                raise ValueError(f"mod_idx inválido em {of_ctx}.vagas_ult_edicao: {mk!r}.")
            if not _is_strict_int(v) or v < 0:
                raise ValueError(f"vagas inválidas em {of_ctx}.vagas_ult_edicao[{mk!r}]: {v!r}.")

        sem_of = serie["semestres_ofertados"]
        if not isinstance(sem_of, dict):
            raise ValueError(f"semestres_ofertados inválido em {of_ctx}.")
        for mk, idxs in sem_of.items():
            if not str(mk).isdigit() or not (0 <= int(mk) < len(mod_list)):
                raise ValueError(f"mod_idx inválido em {of_ctx}.semestres_ofertados: {mk!r}.")
            if not isinstance(idxs, list) or not all(
                _is_strict_int(k) and 0 <= k < n_ed for k in idxs
            ):
                raise ValueError(f"índices inválidos em {of_ctx}.semestres_ofertados[{mk!r}].")

        has_corte = False
        for ck in ("cortes_chamada_1", "cortes_chamada_2", "cortes_lista_espera"):
            if ck not in serie:
                continue
            cmap = serie[ck]
            if not isinstance(cmap, dict):
                raise ValueError(f"{ck} deve ser objeto em {of_ctx}.")
            for mk, vec in cmap.items():
                if not str(mk).isdigit() or not (0 <= int(mk) < len(mod_list)):
                    raise ValueError(f"mod_idx inválido em {of_ctx}.{ck}: {mk!r}.")
                if not isinstance(vec, list) or len(vec) != n_ed:
                    raise ValueError(f"{of_ctx}.{ck}[{mk!r}] deve ter {n_ed} elementos.")
                sem_set = set(sem_of.get(mk, []))
                for k, val in enumerate(vec):
                    if val is None:
                        continue
                    if not _is_strict_number(val) or not (450.0 <= val <= 1000.0):
                        raise ValueError(
                            f"Corte fora do piso legal [450.00, 1000.00] em "
                            f"{of_ctx}.{ck}[{mk!r}]: {val!r}."
                        )
                    if k not in sem_set:
                        raise ValueError(
                            f"{ck}[{mk!r}][{k}] presente fora de semestres_ofertados em {of_ctx}."
                        )
                    if ck == "cortes_chamada_1":
                        has_corte = True
        if has_corte:
            ofertas_com_corte += 1

        if "ocupacao" in serie:
            oc_map = serie["ocupacao"]
            if not isinstance(oc_map, dict):
                raise ValueError(f"ocupacao deve ser objeto em {of_ctx}.")
            for mk, vec in oc_map.items():
                if not str(mk).isdigit() or not (0 <= int(mk) < len(mod_list)):
                    raise ValueError(f"mod_idx inválido em {of_ctx}.ocupacao: {mk!r}.")
                if not isinstance(vec, list) or len(vec) != n_ed:
                    raise ValueError(f"{of_ctx}.ocupacao[{mk!r}] deve ter {n_ed} elementos.")
                sem_set = set(sem_of.get(mk, []))
                for k, pair in enumerate(vec):
                    if pair is None:
                        continue
                    if k not in sem_set:
                        raise ValueError(
                            f"ocupacao[{mk!r}][{k}] presente fora de semestres_ofertados em "
                            f"{of_ctx}."
                        )
                    if not isinstance(pair, list) or len(pair) != 2:
                        raise ValueError(f"Par de ocupacao inválido em {of_ctx}.ocupacao[{mk!r}].")
                    oft, ocp = pair
                    if not _is_strict_int(oft) or oft < 0:
                        raise ValueError(f"bolsas_ofertadas inválido em {of_ctx}: {oft!r}.")
                    if ocp is not None and (not _is_strict_int(ocp) or not (0 <= ocp <= oft)):
                        raise ValueError(
                            f"bolsas_ocupadas inválido em {of_ctx}: {ocp!r} (ofertadas={oft})."
                        )
                if vec and vec[-1] is not None and mk in vagas_ult and vec[-1][0] != vagas_ult[mk]:
                    raise ValueError(
                        f"ocupacao[{mk!r}][-1][0] ({vec[-1][0]}) diverge de "
                        f"vagas_ult_edicao ({vagas_ult[mk]}) em {of_ctx}."
                    )

        if "sel_proprio" in serie and serie["sel_proprio"] is not None:
            sp = serie["sel_proprio"]
            if not _is_strict_int(sp) or sp not in {0, 1}:
                raise ValueError(f"sel_proprio inválido em {of_ctx}: {sp!r}.")

        if "polos_ead" in serie:
            polos = serie["polos_ead"]
            if not isinstance(polos, list) or not all(
                _is_strict_int(p) and 0 <= p < len(tables["municipios"]) for p in polos
            ):
                raise ValueError(f"polos_ead inválido em {of_ctx}: {polos!r}.")
            if len(set(polos)) != len(polos):
                raise ValueError(f"polos_ead contém índices duplicados em {of_ctx}: {polos!r}.")
            if polos != sorted(polos):
                raise ValueError(f"polos_ead deve estar ordenado em {of_ctx}: {polos!r}.")

    _assert_prouni_min_group_n(shard, context=context)

    q_meta = shard["qualidade_meta"]
    if not isinstance(q_meta, dict) or not (
        set(q_meta.keys()) <= _ALLOWED_PROUNI_QUALIDADE_META_KEYS
    ):
        raise ValueError(f"qualidade_meta inválida em {context}.")

    q_ies = shard["qualidade_ies"]
    if not isinstance(q_ies, dict):
        raise ValueError(f"qualidade_ies deve ser objeto em {context}.")
    for k, qv in q_ies.items():
        if not str(k).isdigit() or not isinstance(qv, list) or len(qv) != 3:
            raise ValueError(f"qualidade_ies[{k!r}] inválida em {context}.")
        _validate_prouni_faixa(qv[0], f"{context}.qualidade_ies[{k!r}]")
        if qv[1] is not None and (not _is_strict_number(qv[1]) or not (0.0 <= qv[1] <= 5.0)):
            raise ValueError(f"igc_continuo inválido em {context}.qualidade_ies[{k!r}].")
        if qv[2] is not None and not _is_strict_int(qv[2]):
            raise ValueError(f"igc_ano inválido em {context}.qualidade_ies[{k!r}]: {qv[2]!r}.")

    q_cur = shard["qualidade_cursos"]
    if not isinstance(q_cur, dict):
        raise ValueError(f"qualidade_cursos deve ser objeto em {context}.")
    for k, qv in q_cur.items():
        if not str(k).isdigit() or not isinstance(qv, list) or len(qv) != 6:
            raise ValueError(f"qualidade_cursos[{k!r}] inválida em {context}.")
        _validate_prouni_faixa(qv[0], f"{context}.qualidade_cursos[{k!r}].enade")
        if qv[1] is not None and not _is_strict_int(qv[1]):
            raise ValueError(f"enade_ano inválido em {context}.qualidade_cursos[{k!r}]: {qv[1]!r}.")
        _validate_prouni_faixa(qv[2], f"{context}.qualidade_cursos[{k!r}].cpc")
        if qv[3] is not None and (not _is_strict_number(qv[3]) or not (0.0 <= qv[3] <= 5.0)):
            raise ValueError(f"cpc_continuo inválido em {context}.qualidade_cursos[{k!r}].")
        if qv[4] is not None and not _is_strict_int(qv[4]):
            raise ValueError(f"cpc_ano inválido em {context}.qualidade_cursos[{k!r}]: {qv[4]!r}.")
        if not _is_strict_int(qv[5]) or qv[5] not in {0, 1}:
            raise ValueError(f"is_enamed inválido em {context}.qualidade_cursos[{k!r}]: {qv[5]!r}.")

    if entry["total_ofertas"] != len(ofertas):
        raise ValueError(
            f"total_ofertas divergente em {context}: manifesto={entry['total_ofertas']}, "
            f"shard={len(ofertas)}."
        )
    if entry["total_ies"] != len(ies_ids_seen):
        raise ValueError(
            f"total_ies divergente em {context}: manifesto={entry['total_ies']}, "
            f"distinct co_ies={len(ies_ids_seen)}."
        )
    if entry["ofertas_com_corte"] != ofertas_com_corte:
        raise ValueError(
            f"ofertas_com_corte divergente em {context}: manifesto={entry['ofertas_com_corte']}, "
            f"shard={ofertas_com_corte}."
        )
    if entry["qualidade_ies_cobertas"] != len(q_ies):
        raise ValueError(f"qualidade_ies_cobertas divergente em {context}.")
    if entry["qualidade_cursos_cobertos"] != len(q_cur):
        raise ValueError(f"qualidade_cursos_cobertos divergente em {context}.")


def validate_prouni_catalog(
    manifest_path: Path,
    *,
    prouni_dir: Path | None = None,
    allow_partial_ufs: bool = False,
    min_emec_coverage_pct: float = PROUNI_MIN_EMEC_COVERAGE_PCT,
) -> dict[str, Any]:
    """Valida manifesto e shards ProUni (prouni-uf-v1), Zero-PII, SHA-256 e piso legal >= 450."""
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifesto ProUni não encontrado: {manifest_path}")

    raw_manifest_bytes = read_regular_file_nofollow(manifest_path, 16 * 1024 * 1024)
    raw_manifest = json.loads(
        raw_manifest_bytes.decode("utf-8"),
        parse_constant=_reject_json_constant,
    )
    if not isinstance(raw_manifest, dict):
        raise ValueError(f"Manifesto ProUni inválido (esperado objeto): {manifest_path}")
    # Zero-PII sempre no dict bruto ANTES de Pydantic/allowlist.
    _assert_zero_pii(raw_manifest, context=manifest_path.name)

    extra_m = set(raw_manifest.keys()) - _ALLOWED_PROUNI_MANIFEST_KEYS
    if extra_m:
        raise ValueError(
            f"Chaves extras não permitidas em {manifest_path.name}: {sorted(extra_m)}."
        )
    required_m = _ALLOWED_PROUNI_MANIFEST_KEYS - {"resumo_nacional"}
    missing_m = required_m - set(raw_manifest.keys())
    if missing_m:
        raise ValueError(
            f"Chaves obrigatórias ausentes em {manifest_path.name}: {sorted(missing_m)}."
        )

    raw_pct = raw_manifest["emec_cobertura_ies_pct"]
    if raw_pct is not None and not _is_strict_number(raw_pct):
        raise ValueError(f"emec_cobertura_ies_pct inválido (esperado número/null): {raw_pct!r}.")

    manifest = ProuniManifest.model_validate(raw_manifest)
    if manifest.catalog_schema != _PROUNI_SCHEMA_ID:
        raise ValueError(f"schema inválido em {manifest_path.name}: {manifest.catalog_schema!r}.")

    if manifest.status == "awaiting_snapshot":
        if manifest.total_ufs != 0 or manifest.total_ofertas != 0 or manifest.ufs:
            raise ValueError(
                "Manifesto ProUni com status='awaiting_snapshot' deve ter 0 UFs e 0 ofertas."
            )
        return {
            "status": "awaiting_snapshot",
            "total_ufs": 0,
            "total_ofertas": 0,
            "verified_shards": 0,
            "max_shard_bytes": 0,
            "warnings": [],
        }

    if len(manifest.ufs) != manifest.total_ufs:
        raise ValueError(
            f"total_ufs ({manifest.total_ufs}) diverge de len(ufs) ({len(manifest.ufs)})."
        )
    if not allow_partial_ufs and manifest.total_ufs != 27:
        raise ValueError(
            f"Manifesto ProUni em produção exige 27 UFs (recebido {manifest.total_ufs}). "
            "Use allow_partial_ufs=True apenas para fixtures de teste."
        )
    if manifest.total_ufs == 0:
        raise ValueError("Manifesto ProUni com status='ok' exige ao menos 1 UF.")

    if not manifest.edicoes or not all(_PROUNI_EDITION_RE.fullmatch(e) for e in manifest.edicoes):
        raise ValueError(f"edicoes inválidas no manifesto ProUni: {manifest.edicoes!r}.")
    if manifest.edicoes != sorted(set(manifest.edicoes)):
        raise ValueError("edicoes no manifesto ProUni devem ser ordenadas e sem duplicatas.")

    if set(manifest.regime_cotas_por_edicao.keys()) != set(manifest.edicoes):
        raise ValueError("regime_cotas_por_edicao deve conter exatamente as chaves de edicoes.")
    for ed, reg in manifest.regime_cotas_por_edicao.items():
        expected_reg = "fila_exclusiva" if ed <= "2026-1" else "cascata_ac"
        if reg != expected_reg:
            raise ValueError(
                f"regime_cotas_por_edicao[{ed!r}]={reg!r} inválido (esperado {expected_reg!r})."
            )

    if not set(manifest.modalidades_cobertas) <= _PROUNI_ALLOWED_MODALIDADES:
        raise ValueError(f"modalidades_cobertas inválidas: {manifest.modalidades_cobertas!r}.")
    if not set(manifest.ensino_coberto) <= _PROUNI_ALLOWED_ENSINO:
        raise ValueError(f"ensino_coberto inválido: {manifest.ensino_coberto!r}.")

    if (
        manifest.emec_cobertura_ies_pct is None
        or not _is_strict_number(manifest.emec_cobertura_ies_pct)
        or not (min_emec_coverage_pct <= manifest.emec_cobertura_ies_pct <= 100.0)
    ):
        raise ValueError(
            f"emec_cobertura_ies_pct ({manifest.emec_cobertura_ies_pct!r}) abaixo do gate "
            f"mínimo de {min_emec_coverage_pct}%."
        )

    warnings: list[str] = []
    if manifest.resumo_nacional is not None:
        raw_res = raw_manifest["resumo_nacional"]
        if not isinstance(raw_res, dict) or set(raw_res.keys()) != _ALLOWED_PROUNI_RESUMO_KEYS:
            raise ValueError("resumo_nacional com chaves inválidas no manifesto ProUni.")
        safe_res = _validate_prouni_simple_filename(manifest.resumo_nacional.filename)
        if not _SHA256_RE.fullmatch(manifest.resumo_nacional.sha256):
            raise ValueError("sha256 inválido em resumo_nacional.")
        if prouni_dir is not None:
            res_path = prouni_dir / safe_res
            if not res_path.exists():
                raise FileNotFoundError(f"Resumo nacional ProUni ausente: {res_path}")
            gz_res = read_regular_file_nofollow(res_path, MAX_PROUNI_RESUMO_BYTES + 1)
            if len(gz_res) > MAX_PROUNI_RESUMO_BYTES:
                raise ValueError(f"resumo_nacional excede {MAX_PROUNI_RESUMO_BYTES} bytes.")
            if len(gz_res) != manifest.resumo_nacional.size_bytes:
                raise ValueError("size_bytes divergente em resumo_nacional.")
            if compute_bytes_sha256(gz_res) != manifest.resumo_nacional.sha256:
                raise ValueError("SHA-256 divergente em resumo_nacional.")
            raw_res_json = decompress_gzip_bytes_bounded(
                gz_res, max_bytes=MAX_PROUNI_DECOMPRESSED_RESUMO_BYTES
            )
            res_obj = json.loads(raw_res_json.decode("utf-8"), parse_constant=_reject_json_constant)
            _assert_zero_pii(res_obj, context=safe_res)

    verified_shards = 0
    max_shard_bytes = 0
    sum_ofertas = 0
    for uf_key, entry_obj in manifest.ufs.items():
        raw_entry = raw_manifest["ufs"][uf_key]
        raw_keys = set(raw_entry.keys())
        if not (
            raw_keys == _ALLOWED_PROUNI_UF_ENTRY_KEYS
            or raw_keys == (_ALLOWED_PROUNI_UF_ENTRY_KEYS | {"split_shards"})
        ):
            raise ValueError(f"Chaves inválidas em ufs[{uf_key!r}]: {sorted(raw_entry.keys())}.")
        split_entries: dict[str, dict[str, Any]] = {}
        if "split_shards" in raw_entry:
            ss = raw_entry["split_shards"]
            if not isinstance(ss, dict) or not ss or not set(ss.keys()) <= {"presencial", "ead"}:
                raise ValueError(f"split_shards inválido em ufs[{uf_key!r}].")
            for sk, sv in ss.items():
                if not isinstance(sv, dict) or set(sv.keys()) != _ALLOWED_PROUNI_SPLIT_ENTRY_KEYS:
                    raise ValueError(
                        f"Chaves inválidas em split_shards[{sk!r}] de ufs[{uf_key!r}]."
                    )
                _validate_prouni_simple_filename(str(sv["filename"]))
                if not _SHA256_RE.fullmatch(str(sv["sha256"])):
                    raise ValueError(f"sha256 inválido em split_shards[{sk!r}].")
                sb = sv["size_bytes"]
                if not _is_strict_int(sb) or not (1 <= sb < MAX_PROUNI_SHARD_BYTES):
                    raise ValueError(
                        f"size_bytes inválido em split_shards[{sk!r}] de ufs[{uf_key!r}]: {sb!r}."
                    )
                split_entries[sk] = sv
        if uf_key not in _PROUNI_ALLOWED_UFS or entry_obj.uf != uf_key:
            raise ValueError(f"UF inválida ou divergente em ufs[{uf_key!r}].")

        sum_ofertas += entry_obj.total_ofertas
        has_primary = (
            entry_obj.filename is not None
            and entry_obj.sha256 is not None
            and entry_obj.size_bytes is not None
        )
        if not has_primary and not split_entries:
            raise ValueError(
                f"ufs[{uf_key!r}] deve informar shard principal ou split_shards válido."
            )

        if has_primary:
            assert entry_obj.filename is not None
            assert entry_obj.sha256 is not None
            assert entry_obj.size_bytes is not None
            safe_fname = _validate_prouni_simple_filename(entry_obj.filename)
            if not _SHA256_RE.fullmatch(entry_obj.sha256):
                raise ValueError(f"sha256 inválido em ufs[{uf_key!r}].")
            if entry_obj.size_bytes >= MAX_PROUNI_SHARD_BYTES:
                raise ValueError(
                    f"Shard {safe_fname} excede o teto de 1 MiB ({MAX_PROUNI_SHARD_BYTES:,} bytes)."
                )
            if entry_obj.size_bytes >= int(MAX_PROUNI_SHARD_BYTES * PROUNI_SHARD_WARN_RATIO):
                warnings.append(
                    f"Shard {safe_fname} acima de 90% do teto "
                    f"({entry_obj.size_bytes:,}/{MAX_PROUNI_SHARD_BYTES:,} bytes)."
                )
            max_shard_bytes = max(max_shard_bytes, entry_obj.size_bytes)

            if prouni_dir is not None:
                shard_path = prouni_dir / safe_fname
                if not shard_path.exists():
                    raise FileNotFoundError(f"Shard ProUni ausente: {shard_path}")
                gz_bytes = read_regular_file_nofollow(shard_path, MAX_PROUNI_SHARD_BYTES + 1)
                if len(gz_bytes) >= MAX_PROUNI_SHARD_BYTES:
                    raise ValueError(
                        f"Shard {safe_fname} excede o teto de 1 MiB ({len(gz_bytes):,} bytes)."
                    )
                if len(gz_bytes) != entry_obj.size_bytes:
                    raise ValueError(
                        f"size_bytes divergente em {safe_fname}: manifesto={entry_obj.size_bytes}, "
                        f"arquivo={len(gz_bytes)}."
                    )
                if compute_bytes_sha256(gz_bytes) != entry_obj.sha256:
                    raise ValueError(f"SHA-256 divergente em {safe_fname}.")
                raw_shard_bytes = decompress_gzip_bytes_bounded(
                    gz_bytes, max_bytes=MAX_PROUNI_DECOMPRESSED_SHARD_BYTES
                )
                shard_obj = json.loads(
                    raw_shard_bytes.decode("utf-8"), parse_constant=_reject_json_constant
                )
                if not isinstance(shard_obj, dict):
                    raise ValueError(f"Shard {safe_fname} inválido (esperado objeto JSON).")
                _assert_zero_pii(shard_obj, context=safe_fname)
                _validate_prouni_shard_payload(
                    shard_obj, uf=uf_key, entry=raw_entry, context=safe_fname
                )
                if not (set(shard_obj["edicoes"]) <= set(manifest.edicoes)):
                    raise ValueError(f"edicoes de {safe_fname} contém itens ausentes no manifesto.")
                if not (set(shard_obj["ensino_coberto"]) <= set(manifest.ensino_coberto)):
                    raise ValueError(
                        f"ensino_coberto de {safe_fname} contém itens ausentes no manifesto."
                    )
                if not (
                    set(shard_obj["modalidades_cobertas"]) <= set(manifest.modalidades_cobertas)
                ):
                    raise ValueError(
                        f"modalidades_cobertas de {safe_fname} contém itens ausentes no manifesto."
                    )
                verified_shards += 1

        for _sk, sv in split_entries.items():
            s_fname = _validate_prouni_simple_filename(str(sv["filename"]))
            s_sha = str(sv["sha256"])
            s_size = int(sv["size_bytes"])
            max_shard_bytes = max(max_shard_bytes, s_size)
            if prouni_dir is not None:
                s_path = prouni_dir / s_fname
                if not s_path.exists():
                    raise FileNotFoundError(f"Shard split ProUni ausente: {s_path}")
                s_gz = read_regular_file_nofollow(s_path, MAX_PROUNI_SHARD_BYTES + 1)
                if len(s_gz) >= MAX_PROUNI_SHARD_BYTES:
                    raise ValueError(
                        f"Shard split {s_fname} excede o teto de 1 MiB ({len(s_gz):,} bytes)."
                    )
                if len(s_gz) != s_size:
                    raise ValueError(
                        f"size_bytes divergente em {s_fname}: manifesto={s_size}, "
                        f"arquivo={len(s_gz)}."
                    )
                if compute_bytes_sha256(s_gz) != s_sha:
                    raise ValueError(f"SHA-256 divergente em {s_fname}.")
                s_raw = decompress_gzip_bytes_bounded(
                    s_gz, max_bytes=MAX_PROUNI_DECOMPRESSED_SHARD_BYTES
                )
                s_obj = json.loads(s_raw.decode("utf-8"), parse_constant=_reject_json_constant)
                if not isinstance(s_obj, dict):
                    raise ValueError(f"Shard split {s_fname} inválido (esperado objeto JSON).")
                _assert_zero_pii(s_obj, context=s_fname)
                s_ies_count = len(
                    {int(o[0]) for o in s_obj.get("ofertas", []) if isinstance(o, list)}
                )
                s_entry_dict: dict[str, Any] = {
                    **sv,
                    "uf": uf_key,
                    "total_ies": s_ies_count,
                }
                _validate_prouni_shard_payload(
                    s_obj, uf=uf_key, entry=s_entry_dict, context=s_fname
                )
                if not (set(s_obj["edicoes"]) <= set(manifest.edicoes)):
                    raise ValueError(f"edicoes de {s_fname} contém itens ausentes no manifesto.")
                if not (set(s_obj["ensino_coberto"]) <= set(manifest.ensino_coberto)):
                    raise ValueError(
                        f"ensino_coberto de {s_fname} contém itens ausentes no manifesto."
                    )
                if not (set(s_obj["modalidades_cobertas"]) <= set(manifest.modalidades_cobertas)):
                    raise ValueError(
                        f"modalidades_cobertas de {s_fname} contém itens ausentes no manifesto."
                    )
                verified_shards += 1

    if sum_ofertas != manifest.total_ofertas:
        raise ValueError(
            f"total_ofertas ({manifest.total_ofertas}) diverge da soma das UFs ({sum_ofertas})."
        )

    return {
        "status": "ok",
        "total_ufs": manifest.total_ufs,
        "total_ofertas": manifest.total_ofertas,
        "verified_shards": verified_shards,
        "max_shard_bytes": max_shard_bytes,
        "warnings": warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Valida catálogos Técnico/CNCT, Escolas Básicas por UF, ENEM e ProUni."
    )
    parser.add_argument(
        "--catalogs-dir",
        type=Path,
        default=Path("src/estudante_br/data/catalogs"),
    )
    parser.add_argument(
        "--escolas-dir",
        type=Path,
        default=None,
        help="Diretório opcional contendo todos os 27 arquivos escolas-{UF}.json.gz.",
    )
    parser.add_argument(
        "--root-dir",
        type=Path,
        default=None,
        help="Diretório raiz opcional para resolução dos artefatos ENEM.",
    )
    parser.add_argument(
        "--enem-manifest",
        type=Path,
        default=None,
        help=(
            "Caminho opcional para enem-manifest.json "
            "(default: <root>/web/data/enem-manifest.json)."
        ),
    )
    parser.add_argument(
        "--require-enem",
        action="store_true",
        help="Falha se enem-manifest.json estiver ausente (default: modo progressivo).",
    )
    parser.add_argument(
        "--require-enem-proprio",
        action="store_true",
        help="Falha se enem-proprio-manifest.json/catalog estiver ausente.",
    )
    parser.add_argument(
        "--prouni-dir",
        type=Path,
        default=None,
        help="Diretório opcional contendo prouni-manifest.json e shards prouni-{UF}.json.gz.",
    )
    parser.add_argument(
        "--require-prouni",
        action="store_true",
        help="Falha se prouni-manifest.json estiver ausente.",
    )
    args = parser.parse_args(argv)

    tec_summary = validate_tecnico_files(
        args.catalogs_dir / TECNICO_CATALOG_FILENAME,
        args.catalogs_dir / TECNICO_MANIFEST_FILENAME,
    )
    esc_man = (
        args.escolas_dir / ESCOLAS_MANIFEST_FILENAME
        if args.escolas_dir and (args.escolas_dir / ESCOLAS_MANIFEST_FILENAME).exists()
        else args.catalogs_dir / ESCOLAS_MANIFEST_FILENAME
    )
    esc_summary = validate_escolas_files(esc_man, escolas_dir=args.escolas_dir)

    if args.enem_manifest is not None:
        enem_manifest_path = args.enem_manifest
        enem_root_dir: Path | None = args.root_dir
    else:
        enem_root_dir = args.root_dir if args.root_dir is not None else Path(".")
        enem_manifest_path = enem_root_dir / "web" / "data" / ENEM_MANIFEST_FILENAME
    if enem_manifest_path.exists():
        enem_summary = validate_enem_artifacts(enem_manifest_path, root_dir=enem_root_dir)
        enem_status = (
            f"ENEM OK ({enem_summary['verified_artifacts']} artefatos, "
            f"{enem_summary['total_gzip_bytes']:,}/{enem_summary['max_gzip_bytes']:,} B gzip, "
            f"min_n={enem_summary['min_group_n']}, "
            f"suprimidas={enem_summary['suppressed_cells']})"
        )
    elif args.require_enem:
        raise FileNotFoundError(f"Manifesto ENEM obrigatório ausente: {enem_manifest_path}")
    else:
        tri_root = enem_root_dir if enem_root_dir is not None else Path(".")
        tri_toml_path = tri_root / "src" / "estudante_br" / "data" / "tri_enem_faixas.toml"
        if tri_toml_path.exists():
            _validate_tri_faixas_toml(
                tomllib.loads(tri_toml_path.read_text(encoding="utf-8")),
                "src/estudante_br/data/tri_enem_faixas.toml",
            )
        enem_status = "ENEM OK (manifesto ausente — aguardando compilação)"

    ep_cat_path = args.catalogs_dir / ENEM_PROPRIO_CATALOG_FILENAME
    ep_man_path = args.catalogs_dir / ENEM_PROPRIO_MANIFEST_FILENAME
    ep_root = enem_root_dir if enem_root_dir is not None else Path(".")
    ep_web_cat = ep_root / "web" / "data" / ENEM_PROPRIO_CATALOG_FILENAME
    ep_web_man = ep_root / "web" / "data" / ENEM_PROPRIO_MANIFEST_FILENAME
    ep_status = ""
    if ep_cat_path.exists() or ep_man_path.exists():
        ep_web_present = ep_web_cat.exists() or ep_web_man.exists()
        ep_summary = validate_enem_proprio_files(
            ep_cat_path,
            ep_man_path,
            web_catalog_path=(
                ep_web_cat if (ep_web_present or args.require_enem_proprio) else None
            ),
            web_manifest_path=(
                ep_web_man if (ep_web_present or args.require_enem_proprio) else None
            ),
        )
        ep_status = (
            f" | ENEM-próprio OK ({ep_summary['total_instituicoes']} IES, "
            f"{ep_summary['total_ofertas']} ofertas, "
            f"{ep_summary['size_bytes_gzip']:,} B gzip)"
        )
    elif args.require_enem_proprio:
        raise FileNotFoundError(
            f"Catálogo/manifesto ENEM-próprio obrigatório ausente: {ep_cat_path} / {ep_man_path}"
        )

    prouni_man = (
        args.prouni_dir / PROUNI_MANIFEST_FILENAME
        if args.prouni_dir and (args.prouni_dir / PROUNI_MANIFEST_FILENAME).exists()
        else args.catalogs_dir / PROUNI_MANIFEST_FILENAME
    )
    prouni_status = ""
    if prouni_man.exists():
        prouni_summary = validate_prouni_catalog(prouni_man, prouni_dir=args.prouni_dir)
        prouni_status = (
            f" | ProUni OK ({prouni_summary['status']}, "
            f"{prouni_summary['total_ufs']} UFs, "
            f"{prouni_summary['total_ofertas']} ofertas)"
        )
    elif args.require_prouni:
        raise FileNotFoundError(f"Manifesto ProUni obrigatório ausente: {prouni_man}")

    enem_escolas_note = (
        f", enem_escolas={esc_summary['verified_enem_escolas']:,}"
        if esc_summary["verified_enem_escolas"] > 0
        else ""
    )
    print(
        f"Técnico OK ({tec_summary['total_ofertas']:,} ofertas, "
        f"{tec_summary['size_bytes']:,} bytes) | Escolas OK "
        f"({esc_summary['total_escolas']:,} escolas em {esc_summary['total_ufs']} UFs, "
        f"maior shard={esc_summary['max_shard_bytes']:,} bytes, "
        f"shards verificados={esc_summary['verified_shards']}{enem_escolas_note}) | "
        f"{enem_status}{ep_status}{prouni_status}"
    )
    return 0


__all__ = [
    "ENEM_MANIFEST_FILENAME",
    "ENEM_PROPRIO_CATALOG_FILENAME",
    "ENEM_PROPRIO_MANIFEST_FILENAME",
    "FORBIDDEN_COPYRIGHT_KEYS",
    "MAX_ENEM_OFFLINE_GZIP_BYTES",
    "MAX_ENEM_PROPRIO_GZIP_BYTES",
    "MAX_ESCOLA_SHARD_BYTES",
    "MAX_PROUNI_RESUMO_BYTES",
    "MAX_PROUNI_SHARD_BYTES",
    "MAX_TECNICO_GZIP_BYTES",
    "MIN_ENEM_GROUP_N",
    "PROUNI_MANIFEST_FILENAME",
    "PROUNI_MIN_EMEC_COVERAGE_PCT",
    "PROUNI_RESUMO_NACIONAL_FILENAME",
    "PROUNI_SHARD_WARN_RATIO",
    "EnemAlignmentSummary",
    "EnemArtifactMeta",
    "EnemManifest",
    "EnemNotas",
    "_assert_zero_copyright",
    "validate_enem_artifacts",
    "validate_enem_proprio_files",
    "validate_escolas_enem_payload",
    "validate_escolas_files",
    "validate_prouni_catalog",
    "validate_tecnico_files",
]


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
