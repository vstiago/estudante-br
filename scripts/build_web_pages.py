"""Constrói páginas estáticas SEO por ferramenta, valida Zero-CDN/CSP/precache e sitemap.xml."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Final

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
BASE_URL: Final[str] = "https://vstiago.github.io/estudante-br"

_FORBIDDEN_DOMAINS: Final[tuple[str, ...]] = (
    "fonts.googleapis.com",
    "fonts.gstatic.com",
    "cdn.jsdelivr.net",
    "unpkg.com",
    "cdnjs.cloudflare.com",
    "googletagmanager.com",
    "google-analytics.com",
    "plausible.io",
    "sentry.io",
)


@dataclass(frozen=True, slots=True)
class ToolPageSpec:
    """Metadados SEO e slug de cada calculadora para rotas dedicadas no GitHub Pages."""

    slug: str
    title: str
    description: str


TOOL_PAGES: Final[tuple[ToolPageSpec, ...]] = (
    ToolPageSpec(
        slug="sisu",
        title="Simulador SISU Multi-ENEM 2027 (2024-2026) — estudante-br",
        description=(
            "Simule gratuitamente e 100% offline sua melhor média ponderada entre ENEM 2024, "
            "2025 e 2026 por curso, turno, UF, cotas e cortes históricos do SISU."
        ),
    ),
    ToolPageSpec(
        slug="cotas",
        title="Nova Lei de Cotas (Lei nº 14.723/2023) e Checklist — estudante-br",
        description=(
            "Verifique sua elegibilidade nas 9 modalidades da Lei de Cotas, teto de 1 salário "
            "mínimo per capita, ordem em cascata e checklist documental de matrícula."
        ),
    ),
    ToolPageSpec(
        slug="fies",
        title="Simulador Financeiro FIES, FIES Social e ProUni 50% — estudante-br",
        description=(
            "Calcule enquadramento no FIES Social ou Regular, tetos semestrais do Compromisso "
            "FIES (Res. 63/2025), coparticipação mensal e parcela travada em 13% da renda."
        ),
    ),
    ToolPageSpec(
        slug="bolsas",
        title="PNAES (Lei nº 14.914/2024) e Acúmulo de Bolsas — estudante-br",
        description=(
            "Consulte elegibilidade ao PAE e Bolsa Permanência (PBP), compatibilidade entre "
            "PIBIC, PIBID, Pé-de-Meia Licenciaturas, estágio, CLT e impacto no CadÚnico."
        ),
    ),
    ToolPageSpec(
        slug="estagio",
        title="Lei do Estágio (Lei nº 11.788/2008): Recesso e Fraude CLT — estudante-br",
        description=(
            "Calcule limite de jornada (4h/6h/8h), redução de 50% em provas, recesso remunerado "
            "proporcional e checklist de 8 sinais de fraude trabalhista no estágio."
        ),
    ),
    ToolPageSpec(
        slug="aprendiz",
        title="Jovem Aprendiz: Salário-Hora, FGTS 2% e BPC/Bolsa Família — estudante-br",
        description=(
            "Confira salário-hora mínimo nacional, FGTS de 2%, férias escolares e impacto "
            "diferenciado da renda de aprendiz no BPC/LOAS e no Programa Bolsa Família."
        ),
    ),
    ToolPageSpec(
        slug="meia-entrada",
        title="Meia-Entrada (CIE/DNE), ID Jovem e Passe Livre por UF — estudante-br",
        description=(
            "Verifique direito à Carteira de Identificação Estudantil presencial ou EaD, ID Jovem "
            "(CadÚnico e transporte interestadual) e guia estadual/municipal de Passe Livre."
        ),
    ),
    ToolPageSpec(
        slug="tecnico",
        title="Ensino Técnico, Institutos Federais, ETEC e Partiu IF — estudante-br",
        description=(
            "Calcule Pontuação Acrescida ETEC-SP (+3%/+10%), cotas da Lei nº 14.723/2023 nos "
            "Institutos Federais, Programa Partiu IF (9º ano) e guia de redes técnicas estaduais."
        ),
    ),
    ToolPageSpec(
        slug="eja",
        title="EJA, ENCCEJA e Certificação pelo ENEM — estudante-br",
        description=(
            "Verifique certificação completa ou declaração parcial no ENCCEJA e retorno do ENEM "
            "(Portarias INEP nº 7 e nº 15/2026), rotas EJA/PROEJA e Pé-de-Meia EJA."
        ),
    ),
    ToolPageSpec(
        slug="frequencia",
        title="Frequência Escolar (60%/75%/80%), Afastamentos e Novo Ensino Médio — estudante-br",
        description=(
            "Compare os pisos de frequência escolar (60%, 75% LDB e 80% Pé-de-Meia), confira "
            "afastamentos amparados por lei e valide carga horária da Lei nº 14.945/2024."
        ),
    ),
    ToolPageSpec(
        slug="basica",
        title="Corte Etário (31/03), Vaga, Inclusão/AEE (LBI) e Lei do Celular — estudante-br",
        description=(
            "Consulte corte etário de 31/03 sem PII, exigibilidade de vaga (STF Tema 548), "
            "direitos de Educação Inclusiva/AEE (ADI 5357) e exceções da Lei nº 15.100/2025."
        ),
    ),
    ToolPageSpec(
        slug="material-escolar",
        title="Auditor de Lista de Material (Lei 12.886) e Escudo Escola Privada — estudante-br",
        description=(
            "Audite offline listas de material escolar contra itens de uso coletivo e práticas "
            "abusivas do CDC, e consulte direitos em escolas privadas pela Lei nº 9.870/1999."
        ),
    ),
    ToolPageSpec(
        slug="catalogo-tecnico",
        title="Catálogo Técnico Público, Rede Federal, ETEC e CNCT — estudante-br",
        description=(
            "Busque offline cursos técnicos da Rede Federal (IFs, CEFETs), ETECs e redes "
            "públicas com carga horária CNCT, conselho profissional e demanda ETEC."
        ),
    ),
    ToolPageSpec(
        slug="escolas",
        title="Buscador de Escolas Básicas (Censo Escolar + IDEB) — estudante-br",
        description=(
            "Consulte escolas públicas e privadas por UF com dados oficiais do Censo Escolar, "
            "IDEB, AEE, acessibilidade e equipe psicossocial."
        ),
    ),
)


def extract_precache_urls(sw_text: str) -> list[str]:
    """Extrai a lista literal PRECACHE_URLS de web/sw.js."""
    match = re.search(r"const\s+PRECACHE_URLS\s*=\s*(\[[^\]]*\]);", sw_text, flags=re.DOTALL)
    if match is None:
        raise ValueError("PRECACHE_URLS não localizado em web/sw.js.")
    # Permite vírgula final (trailing comma) em array JS antes de converter via json.loads
    array_json = re.sub(r",\s*\]", "]", match.group(1))
    parsed = json.loads(array_json)
    if not isinstance(parsed, list) or not all(isinstance(item, str) for item in parsed):
        raise ValueError("PRECACHE_URLS deve ser uma lista de strings.")
    return parsed


def validate_web_integrity(web_dir: Path = WEB_DIR) -> list[str]:
    """Audita integridade offline, CSP estrita, manifest e ausência de CDNs externos."""
    errors: list[str] = []
    index_path = web_dir / "index.html"
    sw_path = web_dir / "sw.js"
    manifest_path = web_dir / "manifest.webmanifest"

    for required in (index_path, sw_path, manifest_path):
        if not required.exists():
            errors.append(f"Arquivo obrigatório ausente em web/: {required}")
    if errors:
        return errors

    index_html = index_path.read_text(encoding="utf-8")
    if 'http-equiv="Content-Security-Policy"' not in index_html:
        errors.append("web/index.html não contém meta Content-Security-Policy.")
    if "default-src 'self'" not in index_html or "connect-src 'self'" not in index_html:
        errors.append(
            "CSP em web/index.html precisa restringir default-src e connect-src a 'self'."
        )

    try:
        precache_urls = extract_precache_urls(sw_path.read_text(encoding="utf-8"))
        for raw_url in precache_urls:
            rel = "index.html" if raw_url in {"./", "."} else raw_url.lstrip("./")
            target = web_dir / rel
            if not target.exists():
                errors.append(f"Item de PRECACHE_URLS ausente em web/: {raw_url} ({target})")
    except Exception as exc:
        errors.append(f"Falha ao validar web/sw.js PRECACHE_URLS: {exc}")

    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for icon in manifest.get("icons", []):
            src = str(icon.get("src", "")).lstrip("./")
            if not src or not (web_dir / src).exists():
                errors.append(f"Ícone listado em manifest.webmanifest não existe: {src!r}")
    except Exception as exc:
        errors.append(f"Falha ao validar manifest.webmanifest: {exc}")

    text_exts = {".html", ".css", ".js", ".webmanifest", ".txt", ".xml"}
    for path in sorted(web_dir.rglob("*")):
        if not path.is_file() or path.suffix not in text_exts:
            continue
        content_lower = path.read_text(encoding="utf-8").lower()
        for domain in _FORBIDDEN_DOMAINS:
            if domain in content_lower:
                errors.append(f"Referência externa/CDN proibida ({domain}) em {path}")

    return errors


def render_sitemap_xml(pages: tuple[ToolPageSpec, ...] = TOOL_PAGES) -> str:
    """Gera sitemap.xml determinístico com URL raiz + 7 rotas de ferramentas."""
    urls = [f"{BASE_URL}/", *(f"{BASE_URL}/{page.slug}/" for page in pages)]
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for idx, loc in enumerate(urls):
        priority = "1.0" if idx == 0 else "0.9"
        lines.extend(
            [
                "  <url>",
                f"    <loc>{loc}</loc>",
                "    <changefreq>monthly</changefreq>",
                f"    <priority>{priority}</priority>",
                "  </url>",
            ]
        )
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def render_subpage_html(base_html: str, page: ToolPageSpec) -> str:
    """Gera HTML completo para /<slug>/index.html mantendo 100% do app funcional offline."""
    canonical = f"{BASE_URL}/{page.slug}/"
    out = base_html
    out = re.sub(
        r"<title>.*?</title>",
        f"<title>{page.title}</title>",
        out,
        count=1,
        flags=re.DOTALL,
    )
    out = re.sub(
        r'<meta\s+name="description"\s+content="[^"]*"\s*/?>',
        f'<meta name="description" content="{page.description}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<meta\s+property="og:title"\s+content="[^"]*"\s*/?>',
        f'<meta property="og:title" content="{page.title}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<meta\s+property="og:description"\s+content="[^"]*"\s*/?>',
        f'<meta property="og:description" content="{page.description}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<meta\s+property="og:url"\s+content="[^"]*"\s*/?>',
        f'<meta property="og:url" content="{canonical}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<meta\s+name="twitter:title"\s+content="[^"]*"\s*/?>',
        f'<meta name="twitter:title" content="{page.title}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<meta\s+name="twitter:description"\s+content="[^"]*"\s*/?>',
        f'<meta name="twitter:description" content="{page.description}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<link\s+rel="canonical"\s+href="[^"]*"\s*/?>',
        f'<link rel="canonical" href="{canonical}" />',
        out,
        count=1,
    )
    # Ajusta referências locais relativas './' na raiz para '../' na subpasta /<slug>/
    out = re.sub(r'(href|src)="\./', r'\1="../', out)
    out = re.sub(r'href="llms\.txt"', 'href="../llms.txt"', out)

    def _rewrite_body(match: re.Match[str]) -> str:
        attrs = re.sub(r'\s*data-(?:base-path|initial-tab)="[^"]*"', "", match.group(1))
        return f'<body{attrs} data-initial-tab="{page.slug}" data-base-path="../">'

    out = re.sub(r"<body([^>]*)>", _rewrite_body, out, count=1)
    return out


def _copy_escolas_shards(output_dir: Path, escolas_dir: Path) -> None:
    """Copia e valida via SHA-256 todos os shards UF de escolas para output_dir/data/escolas."""
    import hashlib

    man_src = (
        escolas_dir / "escolas-manifest.json"
        if (escolas_dir / "escolas-manifest.json").exists()
        else output_dir / "data" / "escolas-manifest.json"
    )
    manifest = json.loads(man_src.read_text(encoding="utf-8"))
    dest_dir = output_dir / "data" / "escolas"
    dest_dir.mkdir(parents=True, exist_ok=True)
    for uf, entry in sorted(manifest.get("ufs", {}).items()):
        fname = str(entry["filename"])
        src = escolas_dir / fname
        if not src.exists():
            raise FileNotFoundError(f"Shard de escolas ausente para {uf}: {src}")
        raw = src.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != str(entry["sha256"]):
            raise ValueError(
                f"SHA-256 divergente no shard {uf}: esperado={entry['sha256']}, atual={digest}"
            )
        (dest_dir / fname).write_bytes(raw)
    (output_dir / "data" / "escolas-manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    params_out = output_dir / "data" / "params.json"
    if params_out.exists():
        params_obj = json.loads(params_out.read_text(encoding="utf-8"))
        params_obj["escolas_manifest"] = manifest
        params_out.write_text(
            json.dumps(params_obj, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )


def build_site(
    web_dir: Path = WEB_DIR,
    output_dir: Path | None = None,
    *,
    escolas_dir: Path | None = None,
) -> tuple[int, list[str]]:
    """Valida web/ e, se output_dir for fornecido, compila _site completo com subpáginas."""
    errors = validate_web_integrity(web_dir)
    if errors:
        return 0, errors

    if output_dir is None:
        return len(TOOL_PAGES), []

    if output_dir.exists():
        shutil.rmtree(output_dir)
    shutil.copytree(web_dir, output_dir)

    base_html = (web_dir / "index.html").read_text(encoding="utf-8")
    for page in TOOL_PAGES:
        sub_dir = output_dir / page.slug
        sub_dir.mkdir(parents=True, exist_ok=True)
        (sub_dir / "index.html").write_text(
            render_subpage_html(base_html, page),
            encoding="utf-8",
        )
    (output_dir / "sitemap.xml").write_text(render_sitemap_xml(), encoding="utf-8")
    if escolas_dir is not None:
        _copy_escolas_shards(output_dir, escolas_dir)
    return len(TOOL_PAGES), []


def main(argv: list[str] | None = None) -> int:
    """CLI de validação, sincronia de sitemap e build do pacote estático."""
    parser = argparse.ArgumentParser(
        description="Constrói subpáginas estáticas e valida integridade Zero-PII/offline da web/."
    )
    parser.add_argument(
        "--sync-sitemap",
        action="store_true",
        help="Atualiza web/sitemap.xml com a raiz e as rotas das ferramentas.",
    )
    parser.add_argument(
        "--check-sitemap",
        action="store_true",
        help="Verifica se web/sitemap.xml e a integridade estática de web/ estão válidos.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Diretório de saída do site estático compilado (ex.: _site).",
    )
    parser.add_argument(
        "--escolas-dir",
        type=Path,
        default=None,
        help="Diretório com shards escolas-{UF}.json.gz para embutir em output-dir/data/escolas/.",
    )
    args = parser.parse_args(argv)

    expected_sitemap = render_sitemap_xml()
    sitemap_path = WEB_DIR / "sitemap.xml"

    if args.sync_sitemap:
        sitemap_path.write_text(expected_sitemap, encoding="utf-8")
        print(f"OK: {sitemap_path} atualizado com {len(TOOL_PAGES) + 1} URLs.")

    errors = validate_web_integrity(WEB_DIR)
    if args.check_sitemap:
        if not sitemap_path.exists():
            errors.append(f"Sitemap ausente: {sitemap_path}")
        elif sitemap_path.read_text(encoding="utf-8") != expected_sitemap:
            errors.append(
                f"{sitemap_path} desatualizado. Execute "
                "`uv run python scripts/build_web_pages.py --sync-sitemap`."
            )

    if errors:
        for err in errors:
            print(f"ERRO: {err}", file=sys.stderr)
        return 1

    if args.output_dir is not None:
        count, build_errors = build_site(
            WEB_DIR,
            args.output_dir,
            escolas_dir=args.escolas_dir,
        )
        if build_errors:
            for err in build_errors:
                print(f"ERRO: {err}", file=sys.stderr)
            return 1
        print(f"OK: site compilado em {args.output_dir} (raiz + {count} rotas + sitemap.xml).")
    elif args.check_sitemap:
        print(f"OK: {sitemap_path} e ativos offline validados ({len(TOOL_PAGES) + 1} URLs).")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
