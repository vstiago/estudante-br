"""Gerenciador de catálogos offline (SISU, Técnico/CNCT e Escolas por UF) com SHA-256."""

from __future__ import annotations

import json
import logging
import os
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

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
from pydantic import BaseModel, ConfigDict, Field, StrictInt

logger = logging.getLogger(__name__)

_MAX_DECOMPRESSED_CATALOG_BYTES = 256 * 1024 * 1024
_MAX_DOWNLOAD_BYTES = 128 * 1024 * 1024

DEFAULT_GITHUB_REPO = "vstiago/estudante-br"
CATALOG_FILENAME = "sisu-catalog.json.gz"
MANIFEST_FILENAME = "manifest.json"
TECNICO_CATALOG_FILENAME = "tecnico-catalog.json.gz"
TECNICO_MANIFEST_FILENAME = "tecnico-manifest.json"
ESCOLAS_MANIFEST_FILENAME = "escolas-manifest.json"
ENEM_PROPRIO_CATALOG_FILENAME = "enem-proprio-catalog.json.gz"
ENEM_PROPRIO_MANIFEST_FILENAME = "enem-proprio-manifest.json"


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


__all__ = [
    "CATALOG_FILENAME",
    "DEFAULT_GITHUB_REPO",
    "ENEM_PROPRIO_CATALOG_FILENAME",
    "ENEM_PROPRIO_MANIFEST_FILENAME",
    "ESCOLAS_MANIFEST_FILENAME",
    "MANIFEST_FILENAME",
    "TECNICO_CATALOG_FILENAME",
    "TECNICO_MANIFEST_FILENAME",
    "EnemProprioManifest",
    "EscolasManifest",
    "EscolasUfEntry",
    "SnapshotManifest",
    "SnapshotUpdateResult",
    "TecnicoManifest",
    "compute_bytes_sha256",
    "get_default_cache_dir",
    "load_escolas_manifest",
    "load_escolas_uf",
    "load_sisu_catalog",
    "load_tecnico_catalog",
    "update_escolas_uf_snapshot",
    "update_sisu_snapshot",
    "update_tecnico_snapshot",
    "verify_sha256",
]
