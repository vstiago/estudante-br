"""Verifica sincronia de versão entre pyproject.toml, __init__.py e server.json."""

from __future__ import annotations

import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def check_versions(root: Path = ROOT) -> list[str]:
    """Retorna lista de divergências de versão encontradas (vazia se tudo ok)."""
    errors: list[str] = []

    pyproject_data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    pyproject_version = str(pyproject_data["project"]["version"])

    init_text = (root / "src" / "estudante_br" / "__init__.py").read_text(encoding="utf-8")
    match = re.search(r'^__version__\s*=\s*"([^"]+)"', init_text, flags=re.MULTILINE)
    if match is None:
        errors.append("Não foi possível localizar __version__ em src/estudante_br/__init__.py.")
        init_version = ""
    else:
        init_version = match.group(1)

    if init_version and init_version != pyproject_version:
        errors.append(
            f"Versão divergente em __init__.py ({init_version}) vs pyproject.toml "
            f"({pyproject_version})."
        )

    server_data = json.loads((root / "server.json").read_text(encoding="utf-8"))
    server_desc = str(server_data.get("description", ""))
    if not 1 <= len(server_desc) <= 100:
        errors.append(
            "Campo description de server.json deve ter 1..100 caracteres "
            f"(atual: {len(server_desc)})."
        )

    server_version = str(server_data.get("version", ""))
    if server_version != pyproject_version:
        errors.append(
            f"Versão divergente em server.json ({server_version}) vs pyproject.toml "
            f"({pyproject_version})."
        )

    packages = server_data.get("packages", [])
    if not isinstance(packages, list) or not packages:
        errors.append("server.json não possui entrada em 'packages'.")
    else:
        pkg_version = str(packages[0].get("version", ""))
        if pkg_version != pyproject_version:
            errors.append(
                f"Versão divergente em server.json packages[0] ({pkg_version}) vs "
                f"pyproject.toml ({pyproject_version})."
            )

    sw_path = root / "web" / "sw.js"
    if sw_path.exists():
        sw_text = sw_path.read_text(encoding="utf-8")
        sw_match = re.search(r'const\s+CACHE_NAME\s*=\s*"estudante-br-v([^"]+)";', sw_text)
        if sw_match is None:
            errors.append("Não foi possível localizar CACHE_NAME em web/sw.js.")
        elif sw_match.group(1) != pyproject_version:
            errors.append(
                f"Versão divergente em web/sw.js ({sw_match.group(1)}) vs "
                f"pyproject.toml ({pyproject_version})."
            )

    return errors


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
