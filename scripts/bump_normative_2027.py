"""Helper determinístico para finalizar o parâmetro de Salário Mínimo 2027 pós-Decreto DOU."""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
for candidate in (str(SRC), str(ROOT)):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from estudante_br.core.params import EstudanteParams  # noqa: E402
from scripts.export_web_params import export_web_assets  # noqa: E402


def _replace_toml_assignment(text: str, key: str, value_literal: str) -> str:
    pattern = re.compile(rf"^({re.escape(key)}\s*=\s*)([^\n#]+)(.*)$", flags=re.MULTILINE)
    updated, count = pattern.subn(rf"\g<1>{value_literal}\g<3>", text, count=1)
    if count != 1:
        raise ValueError(f"Chave TOML '{key}' não localizada no arquivo.")
    return updated


def bump_normative_toml(
    salario_minimo: str | Decimal,
    decreto: str,
    *,
    competencia: str = "2027-01",
    divisor_horario: int = 210,
    horario_override: str | Decimal | None = None,
    data_dir: Path | None = None,
    dry_run: bool = False,
) -> dict[str, str]:
    """Atualiza <competencia>.toml com SM definitivo e base legal do DOU."""
    try:
        sm_raw = Decimal(str(salario_minimo).replace(",", "."))
    except InvalidOperation as exc:
        raise ValueError(f"Valor de salário mínimo inválido: {salario_minimo!r}") from exc

    if sm_raw <= Decimal("0"):
        raise ValueError("O salário mínimo deve ser maior que zero.")
    if divisor_horario <= 0:
        raise ValueError("O divisor horário deve ser maior que zero.")
    decreto_clean = " ".join(str(decreto).split()).strip()
    if len(decreto_clean) < 4:
        raise ValueError("Informe o número oficial e referência do Decreto no DOU.")

    mensal = sm_raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    diario = (mensal / Decimal("30")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if horario_override is not None:
        try:
            horario_raw = Decimal(str(horario_override).replace(",", "."))
        except InvalidOperation as exc:
            raise ValueError(f"Valor-hora inválido: {horario_override!r}") from exc
        if horario_raw <= Decimal("0"):
            raise ValueError("O valor-hora deve ser maior que zero.")
        horario = horario_raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    else:
        horario = (mensal / Decimal(divisor_horario)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )

    target_dir = data_dir if data_dir is not None else ROOT / "src" / "estudante_br" / "data"
    toml_path = target_dir / f"{competencia}.toml"
    if not toml_path.exists():
        raise FileNotFoundError(f"Tabela TOML não encontrada: {toml_path}")

    original = toml_path.read_text(encoding="utf-8")
    updated = _replace_toml_assignment(original, "provisional", "false")
    updated = _replace_toml_assignment(updated, "base_legal_sm", json_quote(decreto_clean))
    updated = _replace_toml_assignment(updated, "nota_provisoria", '""')
    updated = _replace_toml_assignment(updated, "mensal", f'"{mensal:.2f}"')
    updated = _replace_toml_assignment(updated, "diario", f'"{diario:.2f}"')
    updated = _replace_toml_assignment(updated, "horario", f'"{horario:.2f}"')

    parsed = tomllib.loads(updated)
    EstudanteParams.model_validate(parsed)

    if not dry_run:
        toml_path.write_text(updated, encoding="utf-8")

    return {
        "toml_path": str(toml_path),
        "competencia": competencia,
        "mensal": f"{mensal:.2f}",
        "diario": f"{diario:.2f}",
        "horario": f"{horario:.2f}",
        "base_legal_sm": decreto_clean,
        "dry_run": str(dry_run),
    }


def json_quote(text: str) -> str:
    """Escapa uma string de modo seguro para literal TOML básico entre aspas."""
    import json

    return json.dumps(text, ensure_ascii=False)


def main(argv: list[str] | None = None) -> int:
    """CLI de atualização normativa em um comando para a janela do DOU 2027."""
    parser = argparse.ArgumentParser(
        description="Finaliza salário mínimo definitivo em src/estudante_br/data/<comp>.toml."
    )
    parser.add_argument(
        "--salario-minimo",
        required=True,
        help="Valor mensal oficial do Salário Mínimo em R$ (ex.: 1750.00).",
    )
    parser.add_argument(
        "--decreto",
        required=True,
        help=(
            'Referência oficial do Decreto no DOU (ex.: "Decreto nº 12.XXX/2026 (DOU 30/12/2026)").'
        ),
    )
    parser.add_argument(
        "--competencia",
        default="2027-01",
        help="Competência TOML alvo (padrão: 2027-01).",
    )
    parser.add_argument(
        "--divisor-horario",
        type=int,
        default=210,
        help="Divisor mensal para cálculo do valor-hora (padrão: 210 pela EC nº 141/2026).",
    )
    parser.add_argument(
        "--horario",
        default=None,
        help="Valor-hora explícito em R$ (sobrescreve --divisor-horario).",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Diretório alternativo com arquivos TOML (para testes isolados).",
    )
    parser.add_argument(
        "--skip-web-export",
        action="store_true",
        help="Não reexportar web/data/params.json após atualizar o TOML.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Simula e valida os valores sem gravar arquivos em disco.",
    )
    args = parser.parse_args(argv)

    summary = bump_normative_toml(
        args.salario_minimo,
        args.decreto,
        competencia=args.competencia,
        divisor_horario=args.divisor_horario,
        horario_override=args.horario,
        data_dir=args.data_dir,
        dry_run=args.dry_run,
    )
    if not args.dry_run and not args.skip_web_export:
        export_web_assets()

    print(
        f"OK ({'DRY-RUN' if args.dry_run else 'GRAVADO'}): {summary['competencia']} -> "
        f"SM R$ {summary['mensal']} (diário R$ {summary['diario']}, hora R$ {summary['horario']}) "
        f"[{summary['base_legal_sm']}]"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
