"""Verifica sincronia de versão entre pyproject.toml, __init__.py, server.json e web/sw.js."""

from __future__ import annotations

import sys
from pathlib import Path

from ecobr_kit.versions import VersionCheckConfig, check_project_versions

ROOT = Path(__file__).resolve().parent.parent


def check_versions(root: Path = ROOT) -> list[str]:
    """Retorna lista de divergências de versão encontradas (vazia se tudo ok)."""
    config = VersionCheckConfig(
        root=root,
        init_file_rel="src/estudante_br/__init__.py",
        server_json_rel="server.json",
        expected_mcp_name="io.github.vstiago/estudante-br",
        sw_js_rel="web/sw.js",
        sw_cache_prefix="estudante-br-",
    )
    return check_project_versions(config)


def main() -> int:
    """Executa a checagem de versões via CLI."""
    errors = check_versions()
    if errors:
        for err in errors:
            print(f"ERRO: {err}", file=sys.stderr)
        return 1
    print("Versões sincronizadas corretamente.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
