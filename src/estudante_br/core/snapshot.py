"""Gerenciador de catálogos offline (SISU, Técnico/CNCT e Escolas por UF) com SHA-256."""

from __future__ import annotations

import json
import logging
import os
import re
from functools import lru_cache
from importlib import resources
from pathlib import Path, PureWindowsPath
from typing import Any, Literal, NoReturn

from ecobr_core.snapshots import (
    GITHUB_RELEASE_ALLOWED_HOSTS,
    compute_bytes_sha256,
    decompress_gzip_bytes_bounded,
    discover_github_release_assets,
    get_cache_dir,
    http_get_bytes,
    read_regular_file_nofollow,
    verify_bytes_sha256,
    verify_file_sha256,
)
from ecobr_core.snapshots import (
    atomic_write_bytes as _atomic_write_bytes,
)
from ecobr_core.snapshots import (
    atomic_write_text as _atomic_write_text,
)
from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator, model_validator

from estudante_br.core.zero_pii import assert_no_prouni_pii_keys

logger = logging.getLogger(__name__)

_MAX_DECOMPRESSED_CATALOG_BYTES = 256 * 1024 * 1024
_MAX_DOWNLOAD_BYTES = 128 * 1024 * 1024
MAX_PROUNI_SHARD_BYTES = 1_048_576
MAX_PROUNI_RESUMO_BYTES = 65_536
MAX_PROUNI_DECOMPRESSED_SHARD_BYTES = 32 * 1024 * 1024
MAX_PROUNI_DECOMPRESSED_RESUMO_BYTES = 1024 * 1024

DEFAULT_GITHUB_REPO = "vstiago/estudante-br"
CATALOG_FILENAME = "sisu-catalog.json.gz"
MANIFEST_FILENAME = "manifest.json"
TECNICO_CATALOG_FILENAME = "tecnico-catalog.json.gz"
TECNICO_MANIFEST_FILENAME = "tecnico-manifest.json"
ESCOLAS_MANIFEST_FILENAME = "escolas-manifest.json"
ENEM_PROPRIO_CATALOG_FILENAME = "enem-proprio-catalog.json.gz"
ENEM_PROPRIO_MANIFEST_FILENAME = "enem-proprio-manifest.json"
PROUNI_MANIFEST_FILENAME = "prouni-manifest.json"
PROUNI_RESUMO_NACIONAL_FILENAME = "prouni-resumo-nacional.json.gz"


class SnapshotManifest(BaseModel):
    """Metadados e integridade SHA-256 de um snapshot compilado do catálogo SISU."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    schema_version: str
    generated_at: str
    filename: str
    sha256: str
    size_bytes: int
    total_ofertas: int
    total_ies: int
    total_ufs: int
    edicoes_oferta: list[int]
    edicoes_corte: list[int]
    fonte: str


class TecnicoManifest(BaseModel):
    """Metadados e integridade SHA-256 do catálogo Técnico/Rede Federal/CNCT."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    schema_version: str
    generated_at: str
    filename: str
    sha256: str
    size_bytes: int
    total_ofertas: int
    total_escolas: int
    total_cursos_cnct: int
    total_ufs: int
    ano_censo: int
    fonte: str


class EscolasUfEntry(BaseModel):
    """Metadados SHA-256 de um shard estadual de escolas básicas (Censo + IDEB [+ ENEM])."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    uf: str
    filename: str
    sha256: str
    size_bytes: int
    total_escolas: int
    escolas_com_ideb: int
    escolas_com_enem: StrictInt | None = Field(default=None, ge=0)
    enem_escolas_por_ano: dict[str, StrictInt] | None = None


class EscolasManifest(BaseModel):
    """Índice nacional das 27 partições estaduais de Educação Básica."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    schema_version: str
    generated_at: str
    release_tag: str
    ano_censo: int
    ano_ideb: int
    total_escolas: int
    total_ufs: int
    fonte: str
    enem_anos: list[StrictInt] | None = None
    enem_min_n: StrictInt | None = None
    enem_escolas_total: StrictInt | None = Field(default=None, ge=0)
    enem_escolas_por_ano: dict[str, StrictInt] | None = None
    ufs: dict[str, EscolasUfEntry]


class EnemProprioManifest(BaseModel):
    """Metadados e integridade SHA-256 do catálogo ENEM fora do SISU (enem-proprio-v1)."""

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)

    schema_version: str
    catalog_schema: str = Field(alias="schema")
    filename: str
    sha256: str
    size_bytes_gzip: StrictInt = Field(ge=0)
    size_bytes_raw: StrictInt = Field(ge=0)
    total_instituicoes: StrictInt = Field(ge=0)
    total_instituicoes_ativas: StrictInt = Field(ge=0)
    total_ofertas: StrictInt = Field(ge=0)
    unique_strings: StrictInt = Field(ge=0)
    fonte: str
    nota: str
    generated_at: str


_PROUNI_SHA256_RE = re.compile(r"^[0-9a-f]{64}\Z")


class ProuniSplitShardEntry(BaseModel):
    """Metadados SHA-256 de uma partição split (presencial ou ead) de shard ProUni."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    filename: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: StrictInt = Field(gt=0, lt=MAX_PROUNI_SHARD_BYTES)
    total_ofertas: StrictInt = Field(ge=0)
    ofertas_com_corte: StrictInt = Field(ge=0)
    qualidade_ies_cobertas: StrictInt = Field(ge=0)
    qualidade_cursos_cobertos: StrictInt = Field(ge=0)

    @field_validator("sha256")
    @classmethod
    def _validate_sha256_strict(cls, value: str) -> str:
        if not _PROUNI_SHA256_RE.fullmatch(value):
            raise ValueError(f"sha256 inválido em ProuniSplitShardEntry: {value!r}.")
        return value


class ProuniUfEntry(BaseModel):
    """Metadados SHA-256 de um shard estadual ProUni (prouni-uf-v1)."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    uf: str
    filename: str | None = None
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    size_bytes: StrictInt | None = Field(default=None, gt=0, lt=MAX_PROUNI_SHARD_BYTES)
    total_ofertas: StrictInt = Field(ge=0)
    total_ies: StrictInt = Field(ge=0)
    ofertas_com_corte: StrictInt = Field(ge=0)
    qualidade_ies_cobertas: StrictInt = Field(ge=0)
    qualidade_cursos_cobertos: StrictInt = Field(ge=0)
    split_shards: dict[str, ProuniSplitShardEntry] | None = None

    @field_validator("sha256")
    @classmethod
    def _validate_sha256_strict(cls, value: str | None) -> str | None:
        if value is not None and not _PROUNI_SHA256_RE.fullmatch(value):
            raise ValueError(f"sha256 inválido em ProuniUfEntry: {value!r}.")
        return value

    @model_validator(mode="after")
    def _validate_primary_or_split(self) -> ProuniUfEntry:
        has_primary = (
            self.filename is not None and self.sha256 is not None and self.size_bytes is not None
        )
        has_split = bool(self.split_shards)
        if not has_primary and not has_split:
            raise ValueError(
                "ProuniUfEntry exige filename/sha256/size_bytes ou split_shards não vazio."
            )
        return self


class ProuniResumoNacionalMeta(BaseModel):
    """Metadados opcionais do índice nacional leve ProUni (<= 64 KiB gzip)."""

    model_config = ConfigDict(frozen=True, extra="ignore")

    filename: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: StrictInt = Field(gt=0, le=MAX_PROUNI_RESUMO_BYTES)
    total_cursos: StrictInt = Field(ge=0)
    updated_at: str

    @field_validator("sha256")
    @classmethod
    def _validate_sha256_strict(cls, value: str) -> str:
        if not _PROUNI_SHA256_RE.fullmatch(value):
            raise ValueError(f"sha256 inválido em ProuniResumoNacionalMeta: {value!r}.")
        return value


class ProuniManifest(BaseModel):
    """Índice nacional dos 27 shards estaduais ProUni (prouni-uf-v1)."""

    model_config = ConfigDict(frozen=True, extra="ignore", populate_by_name=True)

    schema_version: str
    catalog_schema: str = Field(alias="schema")
    generated_at: str
    release_tag: str
    fonte: str
    status: Literal["ok", "awaiting_snapshot"]
    edicoes: list[str]
    modalidades_cobertas: list[str]
    ensino_coberto: list[str]
    regime_cotas_por_edicao: dict[str, Literal["fila_exclusiva", "cascata_ac"]]
    total_ofertas: StrictInt = Field(ge=0)
    total_ufs: StrictInt = Field(ge=0, le=27)
    emec_cobertura_ies_pct: float | None = None
    ufs: dict[str, ProuniUfEntry]
    resumo_nacional: ProuniResumoNacionalMeta | None = None


class SnapshotUpdateResult(BaseModel):
    """Resultado da verificação ou download opt-in de snapshot no GitHub Releases."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    atualizado: bool
    origem: str
    tag_release: str
    sha256_anterior: str
    sha256_novo: str
    total_ofertas: int
    cache_path: str
    mensagem: str


def get_default_cache_dir() -> Path:
    """Retorna o diretório padrão de cache do usuário (XDG_CACHE_HOME ou ~/.cache)."""
    return get_cache_dir("estudante-br")


def verify_sha256(file_path: Path, expected_sha256: str) -> bool:
    """Verifica se o arquivo corresponde exatamente ao hash SHA-256 esperado."""
    return verify_file_sha256(file_path, expected_sha256)


def _decompress_json_gz(gz_bytes: bytes) -> dict[str, Any]:
    raw = decompress_gzip_bytes_bounded(gz_bytes, max_bytes=_MAX_DECOMPRESSED_CATALOG_BYTES)
    data: dict[str, Any] = json.loads(raw.decode("utf-8"))
    return data


@lru_cache(maxsize=1)
def _load_embedded_catalog() -> tuple[dict[str, Any], SnapshotManifest]:
    pkg = resources.files("estudante_br.data.catalogs")
    manifest_raw = pkg.joinpath(MANIFEST_FILENAME).read_text(encoding="utf-8")
    manifest = SnapshotManifest.model_validate_json(manifest_raw)
    gz_bytes = pkg.joinpath(CATALOG_FILENAME).read_bytes()
    if compute_bytes_sha256(gz_bytes) != manifest.sha256:
        raise ValueError("Catálogo SISU embutido falhou na verificação SHA-256.")
    return _decompress_json_gz(gz_bytes), manifest


def load_sisu_catalog(
    catalog_path: Path | None = None,
    cache_dir: Path | None = None,
) -> tuple[dict[str, Any], SnapshotManifest, str]:
    """Carrega catálogo SISU (arquivo explícito -> cache SHA-256 válido -> embutido no wheel)."""
    env_override = os.environ.get("ESTUDANTE_BR_CATALOG_PATH")
    explicit = catalog_path or (Path(env_override) if env_override else None)
    if explicit is not None:
        gz_bytes = read_regular_file_nofollow(explicit, _MAX_DOWNLOAD_BYTES)
        cand_manifests = [
            explicit.parent / f"{explicit.name.split('.')[0]}_manifest.json",
            explicit.parent / MANIFEST_FILENAME,
        ]
        manifest: SnapshotManifest | None = None
        for cm in cand_manifests:
            if cm.exists():
                raw_man = read_regular_file_nofollow(cm, _MAX_DOWNLOAD_BYTES).decode("utf-8")
                manifest = SnapshotManifest.model_validate_json(raw_man)
                break
        if manifest is not None and not verify_bytes_sha256(gz_bytes, manifest.sha256):
            raise ValueError(f"Catálogo explícito '{explicit}' diverge do SHA-256 do manifesto.")
        catalog: dict[str, Any] = _decompress_json_gz(gz_bytes)
        if manifest is None:
            manifest = SnapshotManifest(
                schema_version=str(catalog.get("schema_version", "1.0")),
                generated_at=str(catalog.get("generated_at", "")),
                filename=explicit.name,
                sha256=compute_bytes_sha256(gz_bytes),
                size_bytes=len(gz_bytes),
                total_ofertas=len(catalog.get("ofertas", [])),
                total_ies=len(catalog.get("tables", {}).get("ies_sigla", [])),
                total_ufs=len(catalog.get("tables", {}).get("ufs", [])),
                edicoes_oferta=[int(y) for y in catalog.get("edicoes_oferta", [])],
                edicoes_corte=[int(y) for y in catalog.get("edicoes_corte", [])],
                fonte=str(catalog.get("fonte", "arquivo explícito")),
            )
        return catalog, manifest, f"arquivo:{explicit}"

    resolved_cache = cache_dir or get_default_cache_dir()
    cached_cat = resolved_cache / CATALOG_FILENAME
    cached_man = resolved_cache / MANIFEST_FILENAME
    if cached_cat.exists() and cached_man.exists():
        try:
            raw_man = read_regular_file_nofollow(cached_man, _MAX_DOWNLOAD_BYTES).decode("utf-8")
            manifest = SnapshotManifest.model_validate_json(raw_man)
            gz_bytes = read_regular_file_nofollow(cached_cat, _MAX_DOWNLOAD_BYTES)
            if verify_bytes_sha256(gz_bytes, manifest.sha256):
                catalog = _decompress_json_gz(gz_bytes)
                return catalog, manifest, f"cache:{cached_cat}"
            logger.warning("Cache local do SISU inválido/corrompido; usando catálogo embutido.")
        except Exception as exc:
            logger.warning("Falha ao ler cache local do SISU (%s); usando embutido.", exc)

    embedded_cat, embedded_man = _load_embedded_catalog()
    return embedded_cat, embedded_man, "embutido"


@lru_cache(maxsize=1)
def _load_embedded_tecnico_catalog() -> tuple[dict[str, Any], TecnicoManifest]:
    pkg = resources.files("estudante_br.data.catalogs")
    manifest_raw = pkg.joinpath(TECNICO_MANIFEST_FILENAME).read_text(encoding="utf-8")
    manifest = TecnicoManifest.model_validate_json(manifest_raw)
    gz_bytes = pkg.joinpath(TECNICO_CATALOG_FILENAME).read_bytes()
    if compute_bytes_sha256(gz_bytes) != manifest.sha256:
        raise ValueError("Catálogo Técnico embutido falhou na verificação SHA-256.")
    catalog: dict[str, Any] = _decompress_json_gz(gz_bytes)
    return catalog, manifest


def load_tecnico_catalog(
    catalog_path: Path | None = None,
    cache_dir: Path | None = None,
) -> tuple[dict[str, Any], TecnicoManifest, str]:
    """Carrega catálogo Técnico/CNCT (explícito -> cache SHA-256 -> embutido no wheel)."""
    env_override = os.environ.get("ESTUDANTE_BR_TECNICO_CATALOG_PATH")
    explicit = catalog_path or (Path(env_override) if env_override else None)
    if explicit is not None:
        gz_bytes = read_regular_file_nofollow(explicit, _MAX_DOWNLOAD_BYTES)
        cand_manifests = [
            explicit.parent / f"{explicit.name.split('.')[0]}_manifest.json",
            explicit.parent / TECNICO_MANIFEST_FILENAME,
        ]
        manifest: TecnicoManifest | None = None
        for cm in cand_manifests:
            if cm.exists():
                raw_man = read_regular_file_nofollow(cm, _MAX_DOWNLOAD_BYTES).decode("utf-8")
                manifest = TecnicoManifest.model_validate_json(raw_man)
                break
        if manifest is not None and not verify_bytes_sha256(gz_bytes, manifest.sha256):
            raise ValueError(
                f"Catálogo Técnico explícito '{explicit}' diverge do SHA-256 do manifesto."
            )
        catalog: dict[str, Any] = _decompress_json_gz(gz_bytes)
        if manifest is None:
            manifest = TecnicoManifest(
                schema_version=str(catalog.get("schema_version", "1.0")),
                generated_at=str(catalog.get("generated_at", "")),
                filename=explicit.name,
                sha256=compute_bytes_sha256(gz_bytes),
                size_bytes=len(gz_bytes),
                total_ofertas=len(catalog.get("ofertas", [])),
                total_escolas=int(
                    catalog.get(
                        "total_escolas_unicas",
                        len(catalog.get("tables", {}).get("escolas", [])),
                    )
                ),
                total_cursos_cnct=int(
                    catalog.get(
                        "total_cursos_cnct",
                        len(catalog.get("tables", {}).get("cursos", [])),
                    )
                ),
                total_ufs=len(catalog.get("tables", {}).get("ufs", [])),
                ano_censo=int(catalog.get("ano_censo", 2024)),
                fonte=str(catalog.get("fonte", "arquivo explícito")),
            )
        return catalog, manifest, f"arquivo:{explicit}"

    resolved_cache = cache_dir or get_default_cache_dir()
    cached_cat = resolved_cache / TECNICO_CATALOG_FILENAME
    cached_man = resolved_cache / TECNICO_MANIFEST_FILENAME
    if cached_cat.exists() and cached_man.exists():
        try:
            raw_man = read_regular_file_nofollow(cached_man, _MAX_DOWNLOAD_BYTES).decode("utf-8")
            manifest = TecnicoManifest.model_validate_json(raw_man)
            gz_bytes = read_regular_file_nofollow(cached_cat, _MAX_DOWNLOAD_BYTES)
            if verify_bytes_sha256(gz_bytes, manifest.sha256):
                catalog = _decompress_json_gz(gz_bytes)
                return catalog, manifest, f"cache:{cached_cat}"
            logger.warning("Cache local Técnico inválido/corrompido; usando embutido.")
        except Exception as exc:
            logger.warning("Falha ao ler cache Técnico (%s); usando embutido.", exc)

    embedded_cat, embedded_man = _load_embedded_tecnico_catalog()
    return embedded_cat, embedded_man, "embutido"


@lru_cache(maxsize=1)
def _load_embedded_escolas_manifest() -> EscolasManifest:
    pkg = resources.files("estudante_br.data.catalogs")
    raw = pkg.joinpath(ESCOLAS_MANIFEST_FILENAME).read_text(encoding="utf-8")
    return EscolasManifest.model_validate_json(raw)


def load_escolas_manifest(cache_dir: Path | None = None) -> EscolasManifest:
    """Carrega manifesto nacional das 27 UFs (cache local se atualizado ou embutido)."""
    env_man = os.environ.get("ESTUDANTE_BR_ESCOLAS_MANIFEST_PATH")
    if env_man and Path(env_man).exists():
        raw_env = read_regular_file_nofollow(Path(env_man), _MAX_DOWNLOAD_BYTES).decode("utf-8")
        return EscolasManifest.model_validate_json(raw_env)

    env_dir = os.environ.get("ESTUDANTE_BR_ESCOLAS_DIR")
    if env_dir and (Path(env_dir) / ESCOLAS_MANIFEST_FILENAME).exists():
        raw_dir = read_regular_file_nofollow(
            Path(env_dir) / ESCOLAS_MANIFEST_FILENAME, _MAX_DOWNLOAD_BYTES
        ).decode("utf-8")
        return EscolasManifest.model_validate_json(raw_dir)

    resolved_cache = cache_dir or get_default_cache_dir()
    cached_man = resolved_cache / "escolas" / ESCOLAS_MANIFEST_FILENAME
    if cached_man.exists():
        try:
            raw_cache = read_regular_file_nofollow(cached_man, _MAX_DOWNLOAD_BYTES).decode("utf-8")
            return EscolasManifest.model_validate_json(raw_cache)
        except Exception as exc:
            logger.warning("Falha ao ler cache de escolas-manifest (%s); usando embutido.", exc)

    return _load_embedded_escolas_manifest()


def load_escolas_uf(
    uf: str,
    catalog_path: Path | None = None,
    cache_dir: Path | None = None,
) -> tuple[dict[str, Any], EscolasUfEntry, str]:
    """Carrega shard estadual de escolas básicas verificando SHA-256 contra manifesto."""
    uf_code = uf.strip().upper()
    if len(uf_code) != 2 or not uf_code.isalpha():
        raise ValueError(f"UF inválida para consulta de escolas: {uf!r}.")

    if catalog_path is not None:
        gz_bytes = read_regular_file_nofollow(catalog_path, _MAX_DOWNLOAD_BYTES)
        actual_sha = compute_bytes_sha256(gz_bytes)
        sib_manifest_candidates = [
            catalog_path.parent / ESCOLAS_MANIFEST_FILENAME,
            catalog_path.parent / "escolas_manifest_sample.json",
        ]
        matched_entry: EscolasUfEntry | None = None
        for cand in sib_manifest_candidates:
            if cand.exists():
                raw_cand = read_regular_file_nofollow(cand, _MAX_DOWNLOAD_BYTES).decode("utf-8")
                sib_man = EscolasManifest.model_validate_json(raw_cand)
                matched_entry = sib_man.ufs.get(uf_code)
                if matched_entry is not None and not verify_bytes_sha256(
                    gz_bytes, matched_entry.sha256
                ):
                    raise ValueError(f"Shard '{catalog_path}' diverge do SHA-256 em '{cand.name}'.")
                break
        data: dict[str, Any] = _decompress_json_gz(gz_bytes)
        if matched_entry is None:
            escolas_rows = data.get("escolas", [])
            matched_entry = EscolasUfEntry(
                uf=uf_code,
                filename=catalog_path.name,
                sha256=actual_sha,
                size_bytes=len(gz_bytes),
                total_escolas=len(escolas_rows),
                escolas_com_ideb=sum(1 for row in escolas_rows if row[9] is not None),
            )
        return data, matched_entry, f"arquivo:{catalog_path}"

    env_dir = os.environ.get("ESTUDANTE_BR_ESCOLAS_DIR")
    if env_dir:
        manifest = load_escolas_manifest(cache_dir=cache_dir)
        entry = manifest.ufs.get(uf_code)
        if entry is None:
            raise ValueError(f"UF '{uf_code}' não encontrada no manifesto de escolas.")
        target = Path(env_dir) / entry.filename
        if target.exists():
            gz_bytes = read_regular_file_nofollow(target, _MAX_DOWNLOAD_BYTES)
            if not verify_bytes_sha256(gz_bytes, entry.sha256):
                raise ValueError(f"Arquivo '{target}' falhou na verificação SHA-256.")
            data = _decompress_json_gz(gz_bytes)
            return data, entry, f"dir:{target}"

    manifest = load_escolas_manifest(cache_dir=cache_dir)
    entry = manifest.ufs.get(uf_code)
    if entry is None:
        raise ValueError(f"UF '{uf_code}' não encontrada no manifesto de escolas.")

    resolved_cache = cache_dir or get_default_cache_dir()
    cached_uf = resolved_cache / "escolas" / entry.filename
    if cached_uf.exists():
        gz_bytes = read_regular_file_nofollow(cached_uf, _MAX_DOWNLOAD_BYTES)
        if verify_bytes_sha256(gz_bytes, entry.sha256):
            data = _decompress_json_gz(gz_bytes)
            return data, entry, f"cache:{cached_uf}"

    raise FileNotFoundError(
        f"Snapshot da UF {uf_code} ({entry.filename}) não encontrado no cache local. "
        f"Execute `estudante-br update-data --catalog escolas --uf {uf_code}` para baixar da "
        f"release {manifest.release_tag}."
    )


def _http_get_bytes(url: str) -> bytes:
    _, data = http_get_bytes(
        url,
        headers={
            "User-Agent": "estudante-br-snapshot-updater/0.4",
            "Accept": "application/vnd.github+json, application/octet-stream, */*",
        },
        timeout=30.0,
        max_bytes=_MAX_DOWNLOAD_BYTES,
        allowed_hosts=GITHUB_RELEASE_ALLOWED_HOSTS,
        redirect_policy="https_allowlisted_redirects",
    )
    return data


def _discover_release_assets(
    repo: str,
    tag: str | None,
    *,
    tag_prefix: str = "data-sisu-",
    filenames: list[str] | None = None,
) -> tuple[str, dict[str, str]]:
    """Localiza tag e URLs dos assets via tag direta, API REST do GitHub ou fallback Atom."""
    expected = filenames or [MANIFEST_FILENAME, CATALOG_FILENAME]
    return discover_github_release_assets(
        repo,
        tag,
        tag_prefix=tag_prefix,
        filenames=expected,
        timeout=30.0,
    )


def update_sisu_snapshot(
    repo: str = DEFAULT_GITHUB_REPO,
    tag: str | None = None,
    cache_dir: Path | None = None,
    check_only: bool = False,
) -> SnapshotUpdateResult:
    """Atualiza opcionalmente o catálogo SISU via GitHub Releases com checagem SHA-256."""
    resolved_cache = cache_dir or get_default_cache_dir()
    _, current_manifest, current_source = load_sisu_catalog(cache_dir=resolved_cache)

    rel_tag, assets = _discover_release_assets(
        repo=repo,
        tag=tag,
        tag_prefix="data-sisu-",
        filenames=[MANIFEST_FILENAME, CATALOG_FILENAME],
    )
    if MANIFEST_FILENAME not in assets or CATALOG_FILENAME not in assets:
        raise LookupError(f"Release {rel_tag} não contém {CATALOG_FILENAME} e {MANIFEST_FILENAME}.")

    remote_manifest = SnapshotManifest.model_validate_json(
        _http_get_bytes(assets[MANIFEST_FILENAME]).decode("utf-8")
    )

    if remote_manifest.sha256 == current_manifest.sha256:
        return SnapshotUpdateResult(
            atualizado=False,
            origem=current_source,
            tag_release=rel_tag,
            sha256_anterior=current_manifest.sha256,
            sha256_novo=remote_manifest.sha256,
            total_ofertas=current_manifest.total_ofertas,
            cache_path=str(resolved_cache / CATALOG_FILENAME),
            mensagem="Catálogo local já está sincronizado com a release mais recente.",
        )

    if check_only:
        return SnapshotUpdateResult(
            atualizado=False,
            origem=current_source,
            tag_release=rel_tag,
            sha256_anterior=current_manifest.sha256,
            sha256_novo=remote_manifest.sha256,
            total_ofertas=remote_manifest.total_ofertas,
            cache_path=str(resolved_cache / CATALOG_FILENAME),
            mensagem=f"Nova versão disponível na release {rel_tag}. Execute sem --check-only.",
        )

    gz_bytes = _http_get_bytes(assets[CATALOG_FILENAME])
    downloaded_sha = compute_bytes_sha256(gz_bytes)
    if downloaded_sha != remote_manifest.sha256:
        raise ValueError(
            f"SHA-256 do arquivo baixado ({downloaded_sha}) difere do manifesto "
            f"({remote_manifest.sha256}). Cache local não foi alterado."
        )

    _decompress_json_gz(gz_bytes)
    _atomic_write_bytes(resolved_cache / CATALOG_FILENAME, gz_bytes)
    _atomic_write_text(
        resolved_cache / MANIFEST_FILENAME, remote_manifest.model_dump_json(indent=2) + "\n"
    )

    return SnapshotUpdateResult(
        atualizado=True,
        origem=f"cache:{resolved_cache / CATALOG_FILENAME}",
        tag_release=rel_tag,
        sha256_anterior=current_manifest.sha256,
        sha256_novo=remote_manifest.sha256,
        total_ofertas=remote_manifest.total_ofertas,
        cache_path=str(resolved_cache / CATALOG_FILENAME),
        mensagem=f"Snapshot atualizado com sucesso para {rel_tag} (SHA-256 verificado).",
    )


def update_tecnico_snapshot(
    repo: str = DEFAULT_GITHUB_REPO,
    tag: str | None = None,
    cache_dir: Path | None = None,
    check_only: bool = False,
) -> SnapshotUpdateResult:
    """Atualiza opcionalmente o catálogo Técnico/CNCT via GitHub Releases (SHA-256)."""
    resolved_cache = cache_dir or get_default_cache_dir()
    _, current_manifest, current_source = load_tecnico_catalog(cache_dir=resolved_cache)

    rel_tag, assets = _discover_release_assets(
        repo=repo,
        tag=tag,
        tag_prefix="data-tecnico-",
        filenames=[TECNICO_MANIFEST_FILENAME, TECNICO_CATALOG_FILENAME],
    )
    remote_manifest = TecnicoManifest.model_validate_json(
        _http_get_bytes(assets[TECNICO_MANIFEST_FILENAME]).decode("utf-8")
    )

    if remote_manifest.sha256 == current_manifest.sha256:
        return SnapshotUpdateResult(
            atualizado=False,
            origem=current_source,
            tag_release=rel_tag,
            sha256_anterior=current_manifest.sha256,
            sha256_novo=remote_manifest.sha256,
            total_ofertas=current_manifest.total_ofertas,
            cache_path=str(resolved_cache / TECNICO_CATALOG_FILENAME),
            mensagem="Catálogo Técnico local já está sincronizado com a release mais recente.",
        )

    if check_only:
        return SnapshotUpdateResult(
            atualizado=False,
            origem=current_source,
            tag_release=rel_tag,
            sha256_anterior=current_manifest.sha256,
            sha256_novo=remote_manifest.sha256,
            total_ofertas=remote_manifest.total_ofertas,
            cache_path=str(resolved_cache / TECNICO_CATALOG_FILENAME),
            mensagem=f"Nova versão disponível na release {rel_tag}. Execute sem --check-only.",
        )

    gz_bytes = _http_get_bytes(assets[TECNICO_CATALOG_FILENAME])
    downloaded_sha = compute_bytes_sha256(gz_bytes)
    if downloaded_sha != remote_manifest.sha256:
        raise ValueError(
            f"SHA-256 do catálogo Técnico baixado ({downloaded_sha}) difere do manifesto "
            f"({remote_manifest.sha256})."
        )

    _decompress_json_gz(gz_bytes)
    _atomic_write_bytes(resolved_cache / TECNICO_CATALOG_FILENAME, gz_bytes)
    _atomic_write_text(
        resolved_cache / TECNICO_MANIFEST_FILENAME,
        remote_manifest.model_dump_json(indent=2) + "\n",
    )

    return SnapshotUpdateResult(
        atualizado=True,
        origem=f"cache:{resolved_cache / TECNICO_CATALOG_FILENAME}",
        tag_release=rel_tag,
        sha256_anterior=current_manifest.sha256,
        sha256_novo=remote_manifest.sha256,
        total_ofertas=remote_manifest.total_ofertas,
        cache_path=str(resolved_cache / TECNICO_CATALOG_FILENAME),
        mensagem=f"Catálogo Técnico atualizado para {rel_tag} (SHA-256 verificado).",
    )


def update_escolas_uf_snapshot(
    uf: str,
    repo: str = DEFAULT_GITHUB_REPO,
    tag: str | None = None,
    cache_dir: Path | None = None,
    check_only: bool = False,
) -> SnapshotUpdateResult:
    """Baixa sob demanda um shard UF de Educação Básica (Censo+IDEB) com SHA-256."""
    uf_code = uf.strip().upper()
    if len(uf_code) != 2 or not uf_code.isalpha():
        raise ValueError(f"UF inválida para download: {uf!r}.")

    resolved_cache = cache_dir or get_default_cache_dir()
    escolas_cache = resolved_cache / "escolas"
    local_manifest = load_escolas_manifest(cache_dir=resolved_cache)
    local_entry = local_manifest.ufs.get(uf_code)
    if local_entry is None:
        raise ValueError(f"UF '{uf_code}' inexistente no manifesto nacional de escolas.")

    shard_filename = local_entry.filename
    cached_uf = escolas_cache / shard_filename
    prev_sha = (
        compute_bytes_sha256(read_regular_file_nofollow(cached_uf, _MAX_DOWNLOAD_BYTES))
        if cached_uf.exists()
        else ""
    )

    target_tag = tag or local_manifest.release_tag
    rel_tag, assets = _discover_release_assets(
        repo=repo,
        tag=target_tag,
        tag_prefix="data-escolas-",
        filenames=[ESCOLAS_MANIFEST_FILENAME, shard_filename],
    )
    remote_manifest = EscolasManifest.model_validate_json(
        _http_get_bytes(assets[ESCOLAS_MANIFEST_FILENAME]).decode("utf-8")
    )
    remote_entry = remote_manifest.ufs.get(uf_code)
    if remote_entry is None:
        raise LookupError(f"UF '{uf_code}' ausente no manifesto remoto de {rel_tag}.")

    if prev_sha == remote_entry.sha256:
        return SnapshotUpdateResult(
            atualizado=False,
            origem=f"cache:{cached_uf}",
            tag_release=rel_tag,
            sha256_anterior=prev_sha,
            sha256_novo=remote_entry.sha256,
            total_ofertas=remote_entry.total_escolas,
            cache_path=str(cached_uf),
            mensagem=f"Escolas de {uf_code} já estão sincronizadas ({rel_tag}).",
        )

    if check_only:
        return SnapshotUpdateResult(
            atualizado=False,
            origem="ausente" if not prev_sha else f"cache:{cached_uf}",
            tag_release=rel_tag,
            sha256_anterior=prev_sha,
            sha256_novo=remote_entry.sha256,
            total_ofertas=remote_entry.total_escolas,
            cache_path=str(cached_uf),
            mensagem=(
                f"Shard {uf_code} disponível na release {rel_tag} "
                f"({remote_entry.size_bytes:,} bytes). Execute sem --check-only."
            ),
        )

    gz_bytes = _http_get_bytes(assets[shard_filename])
    downloaded_sha = compute_bytes_sha256(gz_bytes)
    if downloaded_sha != remote_entry.sha256:
        raise ValueError(
            f"SHA-256 do shard {uf_code} ({downloaded_sha}) difere do manifesto "
            f"({remote_entry.sha256})."
        )

    _decompress_json_gz(gz_bytes)
    _atomic_write_bytes(cached_uf, gz_bytes)
    _atomic_write_text(
        escolas_cache / ESCOLAS_MANIFEST_FILENAME,
        remote_manifest.model_dump_json(indent=2) + "\n",
    )

    return SnapshotUpdateResult(
        atualizado=True,
        origem=f"cache:{cached_uf}",
        tag_release=rel_tag,
        sha256_anterior=prev_sha,
        sha256_novo=remote_entry.sha256,
        total_ofertas=remote_entry.total_escolas,
        cache_path=str(cached_uf),
        mensagem=f"Escolas de {uf_code} baixadas e verificadas via SHA-256 ({rel_tag}).",
    )


def _reject_json_constant(token: str) -> NoReturn:
    raise ValueError(f"Constante JSON não permitida (NaN/Infinity): {token!r}.")


def _validate_prouni_simple_filename(value: str) -> str:
    if not value or value != value.strip():
        raise ValueError(f"filename ProUni vazio ou inválido: {value!r}.")
    if "\x00" in value or "/" in value or "\\" in value or value == "." or ".." in value:
        raise ValueError(f"filename ProUni inseguro (não pode conter separadores): {value!r}.")
    win_path = PureWindowsPath(value)
    if win_path.drive or win_path.is_absolute():
        raise ValueError(f"filename ProUni absoluto/drive proibido: {value!r}.")
    return value


def _parse_prouni_manifest_json(
    raw_text: str, *, context: str = PROUNI_MANIFEST_FILENAME
) -> ProuniManifest:
    raw_obj: Any = json.loads(raw_text, parse_constant=_reject_json_constant)
    if not isinstance(raw_obj, dict):
        raise ValueError(f"Manifesto ProUni inválido em {context}: esperado objeto JSON.")
    assert_no_prouni_pii_keys(raw_obj, context=context)
    return ProuniManifest.model_validate(raw_obj)


def _require_primary_prouni_entry(entry: ProuniUfEntry, *, context: str) -> tuple[str, str, int]:
    if entry.filename is None or entry.sha256 is None or entry.size_bytes is None:
        raise ValueError(
            f"Entrada ProUni '{context}' utiliza apenas split_shards (sem shard combinado < 1 MiB)."
        )
    return _validate_prouni_simple_filename(entry.filename), entry.sha256, entry.size_bytes


def _decompress_and_verify_prouni_shard(
    gz_bytes: bytes,
    entry: ProuniUfEntry,
    *,
    context: str,
) -> dict[str, Any]:
    _safe_name, expected_sha, expected_size = _require_primary_prouni_entry(entry, context=context)
    if len(gz_bytes) >= MAX_PROUNI_SHARD_BYTES:
        raise ValueError(
            f"Shard ProUni '{context}' excede o teto de 1 MiB "
            f"({len(gz_bytes):,} >= {MAX_PROUNI_SHARD_BYTES:,} bytes)."
        )
    if len(gz_bytes) != expected_size:
        raise ValueError(
            f"Tamanho divergente no shard ProUni '{context}': "
            f"esperado {expected_size}, recebido {len(gz_bytes)}."
        )
    if not verify_bytes_sha256(gz_bytes, expected_sha):
        raise ValueError(f"SHA-256 divergente no shard ProUni '{context}'.")
    raw = decompress_gzip_bytes_bounded(gz_bytes, max_bytes=MAX_PROUNI_DECOMPRESSED_SHARD_BYTES)
    data: Any = json.loads(raw.decode("utf-8"), parse_constant=_reject_json_constant)
    if not isinstance(data, dict):
        raise ValueError(f"Payload JSON inválido no shard ProUni '{context}': esperado objeto.")
    assert_no_prouni_pii_keys(data, context=context)
    return data


@lru_cache(maxsize=1)
def _load_embedded_prouni_manifest() -> ProuniManifest:
    pkg = resources.files("estudante_br.data.catalogs")
    raw = pkg.joinpath(PROUNI_MANIFEST_FILENAME).read_text(encoding="utf-8")
    return _parse_prouni_manifest_json(raw, context=f"embutido:{PROUNI_MANIFEST_FILENAME}")


def load_prouni_manifest(cache_dir: Path | None = None) -> ProuniManifest:
    """Carrega manifesto nacional ProUni (env -> cache local -> embutido awaiting_snapshot)."""
    env_man = os.environ.get("ESTUDANTE_BR_PROUNI_MANIFEST_PATH")
    if env_man and Path(env_man).exists():
        raw_env = read_regular_file_nofollow(Path(env_man), _MAX_DOWNLOAD_BYTES).decode("utf-8")
        return _parse_prouni_manifest_json(raw_env, context=env_man)

    env_dir = os.environ.get("ESTUDANTE_BR_PROUNI_DIR")
    if env_dir and (Path(env_dir) / PROUNI_MANIFEST_FILENAME).exists():
        man_path = Path(env_dir) / PROUNI_MANIFEST_FILENAME
        raw_dir = read_regular_file_nofollow(man_path, _MAX_DOWNLOAD_BYTES).decode("utf-8")
        return _parse_prouni_manifest_json(raw_dir, context=str(man_path))

    resolved_cache = cache_dir or get_default_cache_dir()
    cached_man = resolved_cache / "prouni" / PROUNI_MANIFEST_FILENAME
    if cached_man.exists():
        try:
            raw_cache = read_regular_file_nofollow(cached_man, _MAX_DOWNLOAD_BYTES).decode("utf-8")
            return _parse_prouni_manifest_json(raw_cache, context=str(cached_man))
        except Exception as exc:
            logger.warning("Falha ao ler cache de prouni-manifest (%s); usando embutido.", exc)

    return _load_embedded_prouni_manifest()


def load_prouni_uf(
    uf: str,
    catalog_path: Path | None = None,
    cache_dir: Path | None = None,
) -> tuple[dict[str, Any], ProuniUfEntry, str]:
    """Carrega shard estadual ProUni validando filename, size_bytes, SHA-256 e Zero-PII."""
    uf_code = uf.strip().upper()
    if len(uf_code) != 2 or not uf_code.isalpha() or not uf_code.isascii():
        raise ValueError(f"UF inválida para consulta ProUni: {uf!r}.")

    if catalog_path is not None:
        man_path = catalog_path.parent / PROUNI_MANIFEST_FILENAME
        if not man_path.exists():
            raise FileNotFoundError(
                f"Manifesto irmão '{PROUNI_MANIFEST_FILENAME}' obrigatório ao carregar "
                f"'{catalog_path}'."
            )
        raw_man = read_regular_file_nofollow(man_path, _MAX_DOWNLOAD_BYTES).decode("utf-8")
        sib_man = _parse_prouni_manifest_json(raw_man, context=str(man_path))
        entry = sib_man.ufs.get(uf_code)
        if entry is None:
            raise LookupError(f"UF '{uf_code}' ausente no manifesto '{man_path}'.")
        _require_primary_prouni_entry(entry, context=str(man_path))
        gz_bytes = read_regular_file_nofollow(catalog_path, MAX_PROUNI_SHARD_BYTES)
        data = _decompress_and_verify_prouni_shard(gz_bytes, entry, context=str(catalog_path))
        return data, entry, f"arquivo:{catalog_path}"

    env_dir = os.environ.get("ESTUDANTE_BR_PROUNI_DIR")
    if env_dir:
        base_dir = Path(env_dir)
        man_path = base_dir / PROUNI_MANIFEST_FILENAME
        if man_path.exists():
            raw_man = read_regular_file_nofollow(man_path, _MAX_DOWNLOAD_BYTES).decode("utf-8")
            env_man = _parse_prouni_manifest_json(raw_man, context=str(man_path))
            entry = env_man.ufs.get(uf_code)
            if entry is not None:
                safe_name, _s, _sz = _require_primary_prouni_entry(entry, context=str(man_path))
                shard_path = base_dir / safe_name
                if shard_path.exists():
                    gz_bytes = read_regular_file_nofollow(shard_path, MAX_PROUNI_SHARD_BYTES)
                    data = _decompress_and_verify_prouni_shard(
                        gz_bytes, entry, context=str(shard_path)
                    )
                    return data, entry, f"env:{shard_path}"

    resolved_cache = cache_dir or get_default_cache_dir()
    prouni_cache = resolved_cache / "prouni"
    manifest = load_prouni_manifest(cache_dir=resolved_cache)
    if manifest.status == "awaiting_snapshot":
        raise FileNotFoundError(
            "Catálogo ProUni ainda aguarda primeira compilação oficial (status=awaiting_snapshot)."
        )
    entry = manifest.ufs.get(uf_code)
    if entry is None:
        raise LookupError(f"UF '{uf_code}' não encontrada no manifesto ProUni.")
    safe_name, _s, _sz = _require_primary_prouni_entry(entry, context=uf_code)
    cached_uf = prouni_cache / safe_name
    if not cached_uf.exists():
        raise FileNotFoundError(
            f"Shard ProUni de '{uf_code}' não encontrado no cache ({cached_uf}). "
            f"Execute 'estudante-br update-data --catalog prouni --uf {uf_code}'."
        )
    gz_bytes = read_regular_file_nofollow(cached_uf, MAX_PROUNI_SHARD_BYTES)
    data = _decompress_and_verify_prouni_shard(gz_bytes, entry, context=str(cached_uf))
    return data, entry, f"cache:{cached_uf}"


def update_prouni_uf_snapshot(
    uf: str,
    repo: str = DEFAULT_GITHUB_REPO,
    tag: str | None = None,
    cache_dir: Path | None = None,
    check_only: bool = False,
) -> SnapshotUpdateResult:
    """Baixa sob demanda um shard UF ProUni verificando size_bytes, SHA-256 e Zero-PII."""
    uf_code = uf.strip().upper()
    if len(uf_code) != 2 or not uf_code.isalpha() or not uf_code.isascii():
        raise ValueError(f"UF inválida para download ProUni: {uf!r}.")

    resolved_cache = cache_dir or get_default_cache_dir()
    prouni_cache = resolved_cache / "prouni"
    local_manifest = load_prouni_manifest(cache_dir=resolved_cache)
    local_entry = local_manifest.ufs.get(uf_code)
    target_tag = tag or (local_manifest.release_tag or None)
    hint_filename = (
        _validate_prouni_simple_filename(local_entry.filename)
        if local_entry is not None and local_entry.filename is not None
        else f"prouni-{uf_code}.json.gz"
    )
    cached_uf = prouni_cache / hint_filename
    prev_sha = ""
    if cached_uf.exists():
        try:
            prev_sha = compute_bytes_sha256(
                read_regular_file_nofollow(cached_uf, MAX_PROUNI_SHARD_BYTES)
            )
        except (ValueError, OSError):
            prev_sha = ""

    rel_tag, assets = _discover_release_assets(
        repo=repo,
        tag=target_tag,
        tag_prefix="data-prouni-",
        filenames=[PROUNI_MANIFEST_FILENAME, hint_filename],
    )
    remote_manifest = _parse_prouni_manifest_json(
        _http_get_bytes(assets[PROUNI_MANIFEST_FILENAME]).decode("utf-8"),
        context=f"{rel_tag}/{PROUNI_MANIFEST_FILENAME}",
    )
    remote_entry = remote_manifest.ufs.get(uf_code)
    if remote_entry is None:
        raise LookupError(f"UF '{uf_code}' ausente no manifesto remoto de {rel_tag}.")
    safe_name, remote_sha, remote_size = _require_primary_prouni_entry(
        remote_entry, context=f"{rel_tag}/{uf_code}"
    )
    cached_uf = prouni_cache / safe_name

    if prev_sha == remote_sha:
        return SnapshotUpdateResult(
            atualizado=False,
            origem=f"cache:{cached_uf}",
            tag_release=rel_tag,
            sha256_anterior=prev_sha,
            sha256_novo=remote_sha,
            total_ofertas=remote_entry.total_ofertas,
            cache_path=str(cached_uf),
            mensagem=f"Ofertas ProUni de {uf_code} já estão sincronizadas ({rel_tag}).",
        )

    if check_only:
        return SnapshotUpdateResult(
            atualizado=False,
            origem="ausente" if not prev_sha else f"cache:{cached_uf}",
            tag_release=rel_tag,
            sha256_anterior=prev_sha,
            sha256_novo=remote_sha,
            total_ofertas=remote_entry.total_ofertas,
            cache_path=str(cached_uf),
            mensagem=(
                f"Shard ProUni {uf_code} disponível na release {rel_tag} "
                f"({remote_size:,} bytes). Execute sem --check-only."
            ),
        )

    gz_bytes = _http_get_bytes(assets[safe_name])
    _decompress_and_verify_prouni_shard(gz_bytes, remote_entry, context=f"{rel_tag}/{safe_name}")
    _atomic_write_bytes(cached_uf, gz_bytes)
    _atomic_write_text(
        prouni_cache / PROUNI_MANIFEST_FILENAME,
        remote_manifest.model_dump_json(indent=2) + "\n",
    )

    return SnapshotUpdateResult(
        atualizado=True,
        origem=f"cache:{cached_uf}",
        tag_release=rel_tag,
        sha256_anterior=prev_sha,
        sha256_novo=remote_sha,
        total_ofertas=remote_entry.total_ofertas,
        cache_path=str(cached_uf),
        mensagem=f"Ofertas ProUni de {uf_code} baixadas e verificadas via SHA-256 ({rel_tag}).",
    )


__all__ = [
    "CATALOG_FILENAME",
    "DEFAULT_GITHUB_REPO",
    "ENEM_PROPRIO_CATALOG_FILENAME",
    "ENEM_PROPRIO_MANIFEST_FILENAME",
    "ESCOLAS_MANIFEST_FILENAME",
    "MANIFEST_FILENAME",
    "MAX_PROUNI_DECOMPRESSED_RESUMO_BYTES",
    "MAX_PROUNI_DECOMPRESSED_SHARD_BYTES",
    "MAX_PROUNI_RESUMO_BYTES",
    "MAX_PROUNI_SHARD_BYTES",
    "PROUNI_MANIFEST_FILENAME",
    "PROUNI_RESUMO_NACIONAL_FILENAME",
    "TECNICO_CATALOG_FILENAME",
    "TECNICO_MANIFEST_FILENAME",
    "EnemProprioManifest",
    "EscolasManifest",
    "EscolasUfEntry",
    "ProuniManifest",
    "ProuniResumoNacionalMeta",
    "ProuniUfEntry",
    "SnapshotManifest",
    "SnapshotUpdateResult",
    "TecnicoManifest",
    "compute_bytes_sha256",
    "get_default_cache_dir",
    "load_escolas_manifest",
    "load_escolas_uf",
    "load_prouni_manifest",
    "load_prouni_uf",
    "load_sisu_catalog",
    "load_tecnico_catalog",
    "update_escolas_uf_snapshot",
    "update_prouni_uf_snapshot",
    "update_sisu_snapshot",
    "update_tecnico_snapshot",
    "verify_sha256",
]
