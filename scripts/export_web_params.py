"""Exporta parâmetros TOML, checklists, guias e catálogo SISU compacto para web/data/."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from ecobr_kit.params_export import assert_no_json_floats

from estudante_br import __version__
from estudante_br.core.params import (
    list_competencias,
    load_certificadoras_enem,
    load_cnct_eixos,
    load_cotas_checklists,
    load_material_escolar_regras,
    load_olimpiadas_vagas,
    load_params,
    load_passe_livre_guia,
    load_seriados_regras,
    load_sucupira_ppgs,
    load_tri_enem_faixas,
    load_vestibulinhos_guia,
)
from estudante_br.estudo.packs import build_demo_calibration_pack, serialize_pack_gz
from estudante_br.estudo.redacao import load_redacao_2025_estatisticas

ROOT = Path(__file__).resolve().parent.parent
CATALOG_SRC = ROOT / "src" / "estudante_br" / "data" / "catalogs" / "sisu-catalog.json.gz"
MANIFEST_SRC = ROOT / "src" / "estudante_br" / "data" / "catalogs" / "manifest.json"
WEB_DATA_DIR = ROOT / "web" / "data"


def build_params_payload(root: Path = ROOT) -> dict[str, Any]:
    """Constrói o dicionário determinístico exportado para web/data/params.json."""
    competencias = list_competencias()
    cat_dir = root / "src" / "estudante_br" / "data" / "catalogs"
    catalogo_manifest = json.loads((cat_dir / "manifest.json").read_text(encoding="utf-8"))
    tecnico_manifest = json.loads((cat_dir / "tecnico-manifest.json").read_text(encoding="utf-8"))
    escolas_manifest_path = cat_dir / "escolas-manifest.json"
    escolas_manifest = (
        json.loads(escolas_manifest_path.read_text(encoding="utf-8"))
        if escolas_manifest_path.exists()
        else {}
    )
    enem_proprio_manifest_path = cat_dir / "enem-proprio-manifest.json"
    enem_proprio_manifest = (
        json.loads(enem_proprio_manifest_path.read_text(encoding="utf-8"))
        if enem_proprio_manifest_path.exists()
        else {}
    )
    default_comp = "2026-12" if "2026-12" in competencias else competencias[0]

    return {
        "version": __version__,
        "default_competencia": default_comp,
        "competencias_disponiveis": competencias,
        "parametros": {comp: load_params(comp).model_dump(mode="json") for comp in competencias},
        "cotas_checklists": load_cotas_checklists().model_dump(mode="json"),
        "passe_livre_guia": load_passe_livre_guia().model_dump(mode="json"),
        "vestibulinhos_guia": load_vestibulinhos_guia().model_dump(mode="json"),
        "certificadoras_enem": load_certificadoras_enem().model_dump(mode="json"),
        "material_escolar_regras": load_material_escolar_regras().model_dump(mode="json"),
        "cnct_eixos": load_cnct_eixos().model_dump(mode="json"),
        "seriados_regras": load_seriados_regras().model_dump(mode="json"),
        "olimpiadas_vagas": load_olimpiadas_vagas().model_dump(mode="json"),
        "sucupira_ppgs": load_sucupira_ppgs().model_dump(mode="json"),
        "tri_enem_faixas": load_tri_enem_faixas().model_dump(mode="json"),
        "redacao_2025_estatisticas": load_redacao_2025_estatisticas().model_dump(mode="json"),
        "catalogo_manifest": catalogo_manifest,
        "tecnico_manifest": tecnico_manifest,
        "escolas_manifest": escolas_manifest,
        "enem_proprio_manifest": enem_proprio_manifest,
    }


def export_web_assets(
    web_data_dir: Path = WEB_DATA_DIR,
    root: Path = ROOT,
    *,
    check_only: bool = False,
) -> list[str]:
    """Exporta ou valida paridade dos ativos em web/data/ contra parâmetros e catálogos."""
    payload = build_params_payload(root)
    # redacao_2025_estatisticas ainda expõe 63 floats estatísticos agregados (schema legado);
    # todas as seções normativas/monetárias permanecem estritamente livres de float.
    assert_no_json_floats({k: v for k, v in payload.items() if k != "redacao_2025_estatisticas"})
    params_text = json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    params_bytes = params_text.encode("utf-8")

    demo_pack_gz, demo_manifest = serialize_pack_gz(build_demo_calibration_pack())
    demo_manifest_bytes = (
        json.dumps(demo_manifest.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n"
    ).encode("utf-8")

    cat_dir = root / "src" / "estudante_br" / "data" / "catalogs"
    expected_files: dict[Path, bytes] = {
        web_data_dir / "params.json": params_bytes,
        web_data_dir / "sisu-catalog.json.gz": (cat_dir / "sisu-catalog.json.gz").read_bytes(),
        web_data_dir / "manifest.json": (cat_dir / "manifest.json").read_bytes(),
        web_data_dir / "tecnico-catalog.json.gz": (
            cat_dir / "tecnico-catalog.json.gz"
        ).read_bytes(),
        web_data_dir / "tecnico-manifest.json": (cat_dir / "tecnico-manifest.json").read_bytes(),
        web_data_dir / "escolas-manifest.json": (cat_dir / "escolas-manifest.json").read_bytes(),
        web_data_dir / "prouni-manifest.json": (cat_dir / "prouni-manifest.json").read_bytes(),
        web_data_dir / "enem-proprio-catalog.json.gz": (
            cat_dir / "enem-proprio-catalog.json.gz"
        ).read_bytes(),
        web_data_dir / "enem-proprio-manifest.json": (
            cat_dir / "enem-proprio-manifest.json"
        ).read_bytes(),
        web_data_dir / "enem-tri-curvas.json.gz": (
            cat_dir / "enem-tri-curvas.json.gz"
        ).read_bytes(),
        web_data_dir / "enem-percentis.json.gz": (cat_dir / "enem-percentis.json.gz").read_bytes(),
        web_data_dir / "enem-itens-2023-2025.json.gz": (
            cat_dir / "enem-itens-2023-2025.json.gz"
        ).read_bytes(),
        web_data_dir / "enem-cadernos-2023-2025.json.gz": (
            cat_dir / "enem-cadernos-2023-2025.json.gz"
        ).read_bytes(),
        web_data_dir / "enem-habilidades.json.gz": (
            cat_dir / "enem-habilidades.json.gz"
        ).read_bytes(),
        web_data_dir / "demo-pack.estudante-pack.json.gz": demo_pack_gz,
        web_data_dir / "demo-pack-manifest.json": demo_manifest_bytes,
    }

    if check_only:
        errors: list[str] = []
        for path, expected in expected_files.items():
            if not path.exists():
                errors.append(f"Arquivo web ausente: {path}")
            elif path.read_bytes() != expected:
                errors.append(
                    f"Arquivo web desatualizado: {path}. "
                    "Execute `uv run python scripts/export_web_params.py`."
                )
        return errors

    web_data_dir.mkdir(parents=True, exist_ok=True)
    for path, content in expected_files.items():
        path.write_bytes(content)
    return []


def main(argv: list[str] | None = None) -> int:
    """Ponto de entrada CLI para gerar ou conferir ativos web/data/."""
    parser = argparse.ArgumentParser(
        description="Exporta ou valida parâmetros e catálogo SISU em web/data/."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verifica sem escrever se web/data/ corresponde exatamente aos TOMLs e catálogo.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=WEB_DATA_DIR,
        help="Diretório de destino dos arquivos JSON/GZ (padrão: web/data).",
    )
    args = parser.parse_args(argv)

    errors = export_web_assets(args.output_dir, check_only=args.check)
    if errors:
        for err in errors:
            print(f"ERRO: {err}", file=sys.stderr)
        return 1

    action = "verificados (paridade exata)" if args.check else "exportados com sucesso"
    print(f"OK: ativos web em {args.output_dir} {action}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
