"""Fixtures compartilhadas do pytest para estudante-br."""

from __future__ import annotations

from pathlib import Path

import pytest
from ecobr_kit.versions import VersionCheckConfig
from scripts.build_web_pages import stage_web_data

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def version_check_config() -> VersionCheckConfig:
    """Retorna configuração canônica de paridade de versões para estudante-br."""
    return VersionCheckConfig(
        root=ROOT,
        init_file_rel="src/estudante_br/__init__.py",
        server_json_rel="server.json",
        expected_mcp_name="io.github.vstiago/estudante-br",
        sw_js_rel="web/sw.js",
        sw_cache_prefix="estudante-br-",
    )


@pytest.fixture(scope="session", autouse=True)
def _stage_web_data_files() -> None:
    """Materializa os 12 arquivos canônicos de src/estudante_br/data/catalogs/ em web/data/."""
    stage_web_data()
