"""Gera cartões Open Graph estáticos 1200x630 (web/og/<slug>.png) para as 14 rotas."""

from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

OG_WIDTH = 1200
OG_HEIGHT = 630

FONT_BOLD_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
)
FONT_REG_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
)

CATEGORY_PALETTE: dict[str, dict[str, str]] = {
    "Ensino Superior": {
        "accent": "#146341",
        "soft": "#EAF5EF",
        "ink": "#103E29",
        "border": "#C6E2D2",
    },
    "Técnico & EJA": {
        "accent": "#184E8C",
        "soft": "#EAF1FA",
        "ink": "#123A69",
        "border": "#BFD4EE",
    },
    "Educação Básica": {
        "accent": "#965200",
        "soft": "#FEF4E2",
        "ink": "#6A3900",
        "border": "#F0D39D",
    },
    "Estágio & Direitos": {
        "accent": "#0F5A5A",
        "soft": "#E8F4F4",
        "ink": "#0B4040",
        "border": "#B8DADA",
    },
    "Estudo & Redação": {
        "accent": "#5B328A",
        "soft": "#F3EEFA",
        "ink": "#3D1E63",
        "border": "#D5C3ED",
    },
}

CARD_SPECS: dict[str, dict[str, Any]] = {
    "sisu": {
        "category": "Ensino Superior",
        "headline": "Simulador SISU Multi-ENEM 2027",
        "subtitle": (
            "Melhor média ponderada entre ENEM 2024, 2025 e 2026 por oferta, "
            "notas de corte históricas, desempate e indicadores e-MEC/INEP."
        ),
        "pills": ["Multi-ENEM 2024\u20132026", "6.863 Ofertas Nacionais", "e-MEC & Docs por IES"],
    },
    "cotas": {
        "category": "Ensino Superior",
        "headline": "Nova Lei de Cotas (Lei nº 14.723/2023)",
        "subtitle": (
            "Classificação nas 9 modalidades, teto de 1 salário mínimo per capita, "
            "concorrência em cascata (1º Ampla) e checklist documental de matrícula."
        ),
        "pills": ["Cascata 1º AC", "Teto 1 SM Per Capita", "Checklist por Cota"],
    },
    "fies": {
        "category": "Ensino Superior",
        "headline": "Simulador FIES, FIES Social & ProUni 50%",
        "subtitle": (
            "Enquadramento no FIES Social e Regular, tetos semestrais da Res. CG-Fies "
            "nº 63/2025, coparticipação mensal e parcela travada em 13% da renda."
        ),
        "pills": ["FIES Social (0,5 SM)", "Res. 63/2025 & Tetos", "Combo ProUni 50%"],
    },
    "bolsas": {
        "category": "Ensino Superior",
        "headline": "PNAES (Lei nº 14.914) & Acúmulo de Bolsas",
        "subtitle": (
            "Prioridade de assistência estudantil, Bolsa Permanência (PBP), "
            "compatibilidade entre PIBIC, PIBID, Pé-de-Meia, estágio e CadÚnico."
        ),
        "pills": ["PNAES / PBP MEC", "Matriz de Bolsas", "Alerta CadÚnico/PBF"],
    },
    "tecnico": {
        "category": "Técnico & EJA",
        "headline": "Ensino Técnico: Cotas IF, Partiu IF & ETEC",
        "subtitle": (
            "Cotas nos Institutos Federais (Lei nº 14.723/2023), cursinho Partiu IF "
            "para o 9º ano e Pontuação Acrescida (+3%/+10%) no Vestibulinho ETEC-SP."
        ),
        "pills": ["Cotas IFs / CEFETs", "Partiu IF R$ 200/mês", "ETEC +13% Acrescida"],
    },
    "catalogo-tecnico": {
        "category": "Técnico & EJA",
        "headline": "Catálogo Técnico Público & CNCT 5ª Ed.",
        "subtitle": (
            "Consulta offline por UF, município e rede (Rede Federal, ETEC, Estadual) "
            "com carga horária CNCT, conselho profissional e demanda histórica."
        ),
        "pills": ["Rede Federal & ETEC", "14 Eixos CNCT", "Busca 100% Offline"],
    },
    "eja": {
        "category": "Técnico & EJA",
        "headline": "EJA, ENCCEJA & Certificação pelo ENEM",
        "subtitle": (
            "Verifique certificado ou declaração parcial (Portarias INEP nº 7 e "
            "15/2026), vínculo Linguagens+Redação, rotas PROEJA e Pé-de-Meia EJA."
        ),
        "pills": ["Certificação ENEM 2026", "Notas Mínimas ENCCEJA", "Rotas EJA & PROEJA"],
    },
    "frequencia": {
        "category": "Educação Básica",
        "headline": "Frequência (60%/75%/80%) & Novo Ensino Médio",
        "subtitle": (
            "Compare os pisos de pré-escola, LDB/Bolsa Família e Pé-de-Meia (zona "
            "crítica 75%\u201379,9%), afastamentos legais e carga horária da Lei 14.945."
        ),
        "pills": ["Piso 80% Pé-de-Meia", "DL 1.044 & Lei 6.202", "Carga Lei 14.945/24"],
    },
    "basica": {
        "category": "Educação Básica",
        "headline": "Corte Etário 31/03, Vaga, AEE & Lei do Celular",
        "subtitle": (
            "Regra de corte etário sem PII, exigibilidade de vaga (STF Tema 548), "
            "Inclusão/AEE sem laudo prévio nem taxa extra (LBI) e Lei nº 15.100/2025."
        ),
        "pills": ["Corte Etário 31/03", "AEE & LBI (ADI 5357)", "Lei 15.100/2025"],
    },
    "escolas": {
        "category": "Educação Básica",
        "headline": "Buscador de Escolas Básicas (Censo + IDEB)",
        "subtitle": (
            "Consulte escolas públicas e privadas por UF com shards verificados via "
            "SHA-256, notas do IDEB, oferta de AEE, acessibilidade e equipe psicossocial."
        ),
        "pills": ["27 Shards por UF", "IDEB + Censo INEP", "Filtros AEE & Lei 13.935"],
    },
    "material-escolar": {
        "category": "Educação Básica",
        "headline": "Auditor Material (12.886) & Escola Privada",
        "subtitle": (
            "Detecte itens de uso coletivo ou exigência de marca abusivos pelo CDC "
            "e confira proibições de retenção documental e reajustes pela Lei 9.870/99."
        ),
        "pills": ["Lei nº 12.886/2013", "Escudo Lei 9.870/99", "Minuta Anônima PROCON"],
    },
    "estagio": {
        "category": "Estágio & Direitos",
        "headline": "Lei do Estágio (11.788): Recesso & Fraude CLT",
        "subtitle": (
            "Confira jornada máxima (4h/6h/8h), redução de 50% em dias de prova, "
            "recesso remunerado proporcional e detector de 8 sinais de fraude trabalhista."
        ),
        "pills": ["Recesso Proporcional", "Redução 50% em Provas", "8 Sinais Fraude CLT"],
    },
    "aprendiz": {
        "category": "Estágio & Direitos",
        "headline": "Jovem Aprendiz: Salário-Hora, FGTS 2% & BPC",
        "subtitle": (
            "Calcule o piso por hora nacional, alíquota de 2% no FGTS, férias "
            "sincronizadas e impacto diferenciado no BPC/LOAS e no Bolsa Família."
        ),
        "pills": ["CLT arts. 428\u2013433", "FGTS 2% & Férias", "Proteção BPC / PBF"],
    },
    "meia-entrada": {
        "category": "Estágio & Direitos",
        "headline": "Meia-Entrada (CIE/DNE), ID Jovem & Passe Livre",
        "subtitle": (
            "Consulte direito à meia-entrada em cursos presenciais e EaD (Lei nº "
            "12.933/2013), viagens interestaduais com ID Jovem e guia estadual de Passe Livre."
        ),
        "pills": ["Lei 12.933 (40% cota)", "ID Jovem CadÚnico", "Guia Passe Livre UF"],
    },
    "redacao": {
        "category": "Estudo & Redação",
        "headline": "Redação ENEM: Grade INEP, Nota Zero & SISU",
        "subtitle": (
            "Autoavaliação determinística Zero-AI nas 5 competências (C5 por 5 elementos), "
            "linter estrutural em RAM e impacto exato na média ponderada do SISU."
        ),
        "pills": ["Zero-AI & Zero-PII", "C5 5 Elementos INEP", "Impacto Peso SISU"],
    },
    "estudo": {
        "category": "Estudo & Redação",
        "headline": "Simulado Offline, Caderno de Erros & SM-2",
        "subtitle": (
            "Pratique offline sem rastreamento com pacote demonstrativo MIT, importação "
            ".estudante-pack.json.gz (SHA-256 + LDA) e algoritmo espaçado SuperMemo SM-2."
        ),
        "pills": ["Algoritmo SM-2", "Auditoria LDA & SHA-256", "IndexedDB Zero-PII"],
    },
}


def _find_font(candidates: tuple[str, ...]) -> str:
    for path in candidates:
        if Path(path).exists():
            return path
    raise FileNotFoundError(f"Nenhuma fonte TrueType encontrada em: {candidates}")


def _wrap_text(
    draw: Any,
    text: str,
    font: Any,
    max_width: int,
    max_lines: int = 2,
) -> list[str]:
    words = text.split()
    lines: list[str] = []
    cur = ""
    for word in words:
        candidate = f"{cur} {word}".strip()
        bbox = draw.textbbox((0, 0), candidate, font=font)
        if bbox[2] - bbox[0] <= max_width or not cur:
            cur = candidate
        else:
            lines.append(cur)
            cur = word
            if len(lines) >= max_lines - 1:
                break
    consumed = sum(len(line.split()) for line in lines)
    if cur:
        rem = [cur, *words[consumed + len(cur.split()) :]]
        tail = " ".join(rem).strip()
        bbox_tail = draw.textbbox((0, 0), tail, font=font)
        while bbox_tail[2] - bbox_tail[0] > max_width and len(tail) > 12:
            tail = tail[:-4].rstrip() + "..."
            bbox_tail = draw.textbbox((0, 0), tail, font=font)
        lines.append(tail)
    return lines[:max_lines]


def render_og_card_png(slug: str, dest_path: Path) -> Path:
    """Renderiza e salva um cartão PNG 1200x630 determinístico para o slug informado."""
    if slug not in CARD_SPECS:
        raise KeyError(f"Slug sem especificação de OG Card: {slug!r}")

    pil_image = importlib.import_module("PIL.Image")
    pil_draw = importlib.import_module("PIL.ImageDraw")
    pil_font = importlib.import_module("PIL.ImageFont")

    spec = CARD_SPECS[slug]
    palette = CATEGORY_PALETTE[spec["category"]]
    font_bold_path = _find_font(FONT_BOLD_CANDIDATES)
    font_reg_path = _find_font(FONT_REG_CANDIDATES)

    img = pil_image.new("RGB", (OG_WIDTH, OG_HEIGHT), "#FAF8F3")
    draw = pil_draw.Draw(img)

    # Outer civic sheet
    draw.rounded_rectangle(
        [36, 30, OG_WIDTH - 36, OG_HEIGHT - 30],
        radius=22,
        fill="#FFFFFF",
        outline="#E2DACB",
        width=2,
    )
    # Left category stripe inside card padding
    draw.rounded_rectangle([62, 62, 72, OG_HEIGHT - 62], radius=5, fill=palette["accent"])

    # Header emblem + brand name
    draw.rounded_rectangle([94, 62, 136, 104], radius=10, fill="#146341")
    f_emblem = pil_font.truetype(font_bold_path, 24)
    draw.text((106, 68), "E", font=f_emblem, fill="#FFFFFF")

    f_brand = pil_font.truetype(font_bold_path, 28)
    f_brand_sub = pil_font.truetype(font_reg_path, 16)
    draw.text((150, 62), "estudante-br", font=f_brand, fill="#146341")
    draw.text((150, 94), "FERRAMENTA CÍVICA BRASILEIRA", font=f_brand_sub, fill="#556474")

    # Right header badges (category + Zero-PII)
    f_badge = pil_font.truetype(font_bold_path, 17)
    pills_top = [
        (spec["category"].upper(), palette["soft"], palette["border"], palette["ink"]),
        ("100% OFFLINE · ZERO-PII", "#EAF5EF", "#C6E2D2", "#103E29"),
    ]
    right_cursor = OG_WIDTH - 72
    for label, bg, border, fg in reversed(pills_top):
        tb = draw.textbbox((0, 0), label, font=f_badge)
        pw = (tb[2] - tb[0]) + 28
        px0 = right_cursor - pw
        draw.rounded_rectangle(
            [px0, 66, right_cursor, 102], radius=18, fill=bg, outline=border, width=2
        )
        draw.text((px0 + 14, 74), label, font=f_badge, fill=fg)
        right_cursor = px0 - 12

    draw.line([(94, 130), (OG_WIDTH - 72, 130)], fill="#E2DACB", width=2)

    # Headline (auto-fit between 48px and 40px)
    max_text_w = OG_WIDTH - 166
    headline_lines: list[str] = []
    f_headline: Any = None
    for size in (48, 44, 40):
        candidate_font = pil_font.truetype(font_bold_path, size)
        wrapped = _wrap_text(draw, spec["headline"], candidate_font, max_text_w, max_lines=2)
        if len(wrapped) <= 2 and all(
            draw.textbbox((0, 0), ln, font=candidate_font)[2] <= max_text_w for ln in wrapped
        ):
            f_headline = candidate_font
            headline_lines = wrapped
            break
    if f_headline is None:
        f_headline = pil_font.truetype(font_bold_path, 38)
        headline_lines = _wrap_text(draw, spec["headline"], f_headline, max_text_w, max_lines=2)

    y_cursor = 154
    for ln in headline_lines:
        draw.text((94, y_cursor), ln, font=f_headline, fill="#182430")
        y_cursor += 58

    # Subtitle
    f_sub = pil_font.truetype(font_reg_path, 25)
    sub_lines = _wrap_text(draw, spec["subtitle"], f_sub, max_text_w, max_lines=3)
    y_sub = max(y_cursor + 14, 240)
    for ln in sub_lines:
        draw.text((94, y_sub), ln, font=f_sub, fill="#3D4C5C")
        y_sub += 35

    # 3 Feature pills
    f_pill = pil_font.truetype(font_bold_path, 19)
    px = 94
    py = 446
    for feat in spec["pills"]:
        tb = draw.textbbox((0, 0), feat, font=f_pill)
        pw = (tb[2] - tb[0]) + 32
        if px + pw > OG_WIDTH - 72:
            break
        draw.rounded_rectangle(
            [px, py, px + pw, py + 42],
            radius=10,
            fill="#F3EFE6",
            outline="#C9BEAB",
            width=2,
        )
        draw.text((px + 16, py + 10), feat, font=f_pill, fill="#182430")
        px += pw + 14

    # Footer
    draw.line([(94, 514), (OG_WIDTH - 72, 514)], fill="#E2DACB", width=2)
    f_url = pil_font.truetype(font_bold_path, 21)
    f_foot = pil_font.truetype(font_reg_path, 20)
    draw.text(
        (94, 536), f"vstiago.github.io/estudante-br/{slug}/", font=f_url, fill=palette["accent"]
    )
    foot_right = "Gratuito · Sem CPF/NIS · Licença MIT"
    fr_box = draw.textbbox((0, 0), foot_right, font=f_foot)
    draw.text(
        (OG_WIDTH - 72 - (fr_box[2] - fr_box[0]), 536), foot_right, font=f_foot, fill="#556474"
    )

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest_path, format="PNG", optimize=True)
    return dest_path


def generate_all_og_cards(output_dir: Path = ROOT / "web" / "og") -> list[Path]:
    """Gera todos os cartões OG PNG por rota em web/og/<slug>.png."""
    written: list[Path] = []
    for slug in CARD_SPECS:
        written.append(render_og_card_png(slug, output_dir / f"{slug}.png"))
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Gera cartões Open Graph PNG 1200x630 por rota.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "web" / "og",
        help="Diretório de saída dos PNGs (padrão: web/og).",
    )
    args = parser.parse_args(argv)
    paths = generate_all_og_cards(args.output_dir)
    max_bytes = max(p.stat().st_size for p in paths)
    print(
        f"OK: {len(paths)} cartões OG 1200x630 gerados em {args.output_dir} "
        f"(máx: {max_bytes:,} bytes)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
