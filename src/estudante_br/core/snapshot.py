"""Gerenciador de catálogo SISU: cache local verificado por SHA-256 e fallback embutido."""

from __future__ import annotations

import gzip
import hashlib
import json
import logging
import os
import re
import tempfile
import urllib.error
import urllib.request
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

logger = logging.getLogger(__name__)

DEFAULT_GITHUB_REPO = "vstiago/estudante-br"
CATALOG_FILENAME = "sisu-catalog.json.gz"
MANIFEST_FILENAME = "manifest.json"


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
    xdg = os.environ.get("XDG_CACHE_HOME")
    base = Path(xdg) if xdg else Path.home() / ".cache"
    return base / "estudante-br"


def compute_bytes_sha256(payload: bytes) -> str:
    """Calcula SHA-256 hexadecimal de bytes em memória."""
    return hashlib.sha256(payload).hexdigest()


def verify_sha256(file_path: Path, expected_sha256: str) -> bool:
    """Verifica se o arquivo corresponde exatamente ao hash SHA-256 esperado."""
    if not file_path.exists():
        return False
    digest = hashlib.sha256()
    with file_path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest().lower() == expected_sha256.strip().lower()


@lru_cache(maxsize=1)
def _load_embedded_catalog() -> tuple[dict[str, Any], SnapshotManifest]:
    pkg = resources.files("estudante_br.data.catalogs")
    manifest_raw = pkg.joinpath(MANIFEST_FILENAME).read_text(encoding="utf-8")
    manifest = SnapshotManifest.model_validate_json(manifest_raw)
    gz_bytes = pkg.joinpath(CATALOG_FILENAME).read_bytes()
    if compute_bytes_sha256(gz_bytes) != manifest.sha256:
        raise ValueError("Catálogo SISU embutido falhou na verificação SHA-256.")
    catalog: dict[str, Any] = json.loads(gzip.decompress(gz_bytes).decode("utf-8"))
    return catalog, manifest


def load_sisu_catalog(
    catalog_path: Path | None = None,
    cache_dir: Path | None = None,
) -> tuple[dict[str, Any], SnapshotManifest, str]:
    """Carrega catálogo SISU (arquivo explícito -> cache SHA-256 válido -> embutido no wheel)."""
    env_override = os.environ.get("ESTUDANTE_BR_CATALOG_PATH")
    explicit = catalog_path or (Path(env_override) if env_override else None)
    if explicit is not None:
        gz_bytes = explicit.read_bytes()
        catalog: dict[str, Any] = json.loads(gzip.decompress(gz_bytes).decode("utf-8"))
        # Aceita manifesto irmão <nome>_manifest.json ou manifest.json ou sintetiza em memória
        cand_manifests = [
            explicit.parent / f"{explicit.name.split('.')[0]}_manifest.json",
            explicit.parent / MANIFEST_FILENAME,
        ]
        manifest: SnapshotManifest | None = None
        for cm in cand_manifests:
            if cm.exists():
                manifest = SnapshotManifest.model_validate_json(cm.read_text(encoding="utf-8"))
                break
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
        elif compute_bytes_sha256(gz_bytes) != manifest.sha256:
            raise ValueError(f"Catálogo explícito '{explicit}' diverge do SHA-256 do manifesto.")
        return catalog, manifest, f"arquivo:{explicit}"

    resolved_cache = cache_dir or get_default_cache_dir()
    cached_cat = resolved_cache / CATALOG_FILENAME
    cached_man = resolved_cache / MANIFEST_FILENAME
    if cached_cat.exists() and cached_man.exists():
        try:
            manifest = SnapshotManifest.model_validate_json(cached_man.read_text(encoding="utf-8"))
            if verify_sha256(cached_cat, manifest.sha256):
                catalog = json.loads(gzip.decompress(cached_cat.read_bytes()).decode("utf-8"))
                return catalog, manifest, f"cache:{cached_cat}"
            logger.warning("Cache local do SISU inválido/corrompido; usando catálogo embutido.")
        except Exception as exc:
            logger.warning("Falha ao ler cache local do SISU (%s); usando embutido.", exc)

    embedded_cat, embedded_man = _load_embedded_catalog()
    return embedded_cat, embedded_man, "embutido"


def _http_get_bytes(url: str) -> bytes:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "estudante-br-snapshot-updater/0.1",
            "Accept": "application/vnd.github+json, application/octet-stream, */*",
        },
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data: bytes = resp.read()
        return data


def _direct_release_assets(repo: str, tag: str) -> dict[str, str]:
    base = f"https://github.com/{repo}/releases/download/{tag}"
    return {
        MANIFEST_FILENAME: f"{base}/{MANIFEST_FILENAME}",
        CATALOG_FILENAME: f"{base}/{CATALOG_FILENAME}",
    }


def _discover_release_assets(repo: str, tag: str | None) -> tuple[str, dict[str, str]]:
    """Localiza tag e URLs dos assets via tag direta, API REST do GitHub ou fallback Atom."""
    if tag is not None:
        return tag, _direct_release_assets(repo, tag)

    try:
        releases_raw = json.loads(
            _http_get_bytes(f"https://api.github.com/repos/{repo}/releases").decode("utf-8")
        )
        if isinstance(releases_raw, list):
            for rel in releases_raw:
                rel_tag = str(rel.get("tag_name") or "")
                if rel_tag.startswith("data-sisu-") and not rel.get("draft"):
                    assets = {
                        str(a.get("name")): str(a.get("browser_download_url"))
                        for a in rel.get("assets", [])
                    }
                    if MANIFEST_FILENAME in assets and CATALOG_FILENAME in assets:
                        return rel_tag, assets
    except (urllib.error.URLError, json.JSONDecodeError, ValueError) as exc:
        logger.info("API REST de releases indisponível (%s); usando feed Atom.", exc)

    atom_text = _http_get_bytes(f"https://github.com/{repo}/releases.atom").decode("utf-8")
    for match_tag in re.findall(r"/releases/tag/([^\"'<>\s/]+)", atom_text):
        if match_tag.startswith("data-sisu-"):
            return match_tag, _direct_release_assets(repo, match_tag)

    raise LookupError("Nenhuma release de dados SISU (`data-sisu-*`) encontrada no repositório.")


def update_sisu_snapshot(
    repo: str = DEFAULT_GITHUB_REPO,
    tag: str | None = None,
    cache_dir: Path | None = None,
    check_only: bool = False,
) -> SnapshotUpdateResult:
    """Atualiza opcionalmente o catálogo SISU via GitHub Releases com checagem SHA-256."""
    resolved_cache = cache_dir or get_default_cache_dir()
    _, current_manifest, current_source = load_sisu_catalog(cache_dir=resolved_cache)

    rel_tag, assets = _discover_release_assets(repo=repo, tag=tag)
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

    # Garante JSON válido antes de gravar em disco
    json.loads(gzip.decompress(gz_bytes).decode("utf-8"))

    resolved_cache.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=resolved_cache, delete=False) as tmp_cat:
        tmp_cat.write(gz_bytes)
        tmp_cat_path = Path(tmp_cat.name)
    tmp_cat_path.replace(resolved_cache / CATALOG_FILENAME)

    with tempfile.NamedTemporaryFile(
        dir=resolved_cache, delete=False, mode="w", encoding="utf-8"
    ) as tmp_man:
        tmp_man.write(remote_manifest.model_dump_json(indent=2) + "\n")
        tmp_man_path = Path(tmp_man.name)
    tmp_man_path.replace(resolved_cache / MANIFEST_FILENAME)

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


__all__ = [
    "CATALOG_FILENAME",
    "DEFAULT_GITHUB_REPO",
    "MANIFEST_FILENAME",
    "SnapshotManifest",
    "SnapshotUpdateResult",
    "compute_bytes_sha256",
    "get_default_cache_dir",
    "load_sisu_catalog",
    "update_sisu_snapshot",
    "verify_sha256",
]
