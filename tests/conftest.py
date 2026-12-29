"""Fixtures compartilhadas do pytest para estudante-br."""

from __future__ import annotations

import pytest
from scripts.build_web_pages import stage_web_data


@pytest.fixture(scope="session", autouse=True)
def _stage_web_data_files() -> None:
    """Materializa os 12 arquivos canônicos de src/estudante_br/data/catalogs/ em web/data/."""
    stage_web_data()
