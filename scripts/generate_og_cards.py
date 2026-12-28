"""Gera cartões Open Graph estáticos 1200x630 (web/og-image.png e web/og/<slug>.png)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from ecobr_kit.og_cards import OG_HEIGHT, OG_WIDTH

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

__all__ = [
    "CARD_SPECS",
    "CATEGORY_PALETTE",
    "OG_HEIGHT",
    "OG_WIDTH",
    "build_root_og_spec",
    "generate_all_og_cards",
    "render_og_card_png",
    "render_root_og_card_png",
]

CATEGORY_PALETTE: dict[str, dict[str, str]] = {
    "Ensino Superior": {
        "accent": "#234FA8",
        "soft": "#EAF0FB",
        "ink": "#15336E",
        "border": "#C2D3F4",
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
    "prouni": {
        "category": "Ensino Superior",
        "headline": "Simulador ProUni (100% e 50%)",
        "subtitle": (
            "Elegibilidade por renda (1,5 SM e 3 SM), ordem legal de prioridade, "
            "cotas PPI/PcD e dispensa de renda para professores da rede pública."
        ),
        "pills": ["Bolsa 100% / 50%", "Lei nº 14.350/2022", "Cotas PPI & PcD"],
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
    "seriados": {
        "category": "Ensino Superior",
        "headline": "Calculadoras de Vestibulares Seriados",
        "subtitle": (
            "Escore ponderado acumulado e nota necessária nas etapas restantes para "
            "PAS-UnB, PISM-UFJF, SSA-UPE, Provão Paulista e PSC-UFAM."
        ),
        "pills": ["PAS-UnB & PISM", "SSA-UPE & PSC", "Provão Paulista"],
    },
    "olimpiadas": {
        "category": "Ensino Superior",
        "headline": "Vagas Olímpicas & Calendário 2027",
        "subtitle": (
            "Consulte universidades que aceitam medalhas científicas (USP, Unicamp, "
            "Unesp, UNIFEI, UFMS e UFABC) e acompanhe as datas das fases 2027."
        ),
        "pills": ["OBMEP / OBI / OBF", "6+ Universidades", "Calendário 2027"],
    },
    "enem-proprio": {
        "category": "Ensino Superior",
        "headline": "ENEM fora do SISU: USP, Unicamp & Unesp",
        "subtitle": (
            "Calcule médias ponderadas com pesos oficiais, confira prazos e taxas próprios "
            "(FUVEST, COMVEST e VUNESP), modalidades elegíveis e guias UnB, UFPA e UERJ."
        ),
        "pills": ["ENEM-USP & Unesp", "Enem-Unicamp (Afirmativas)", "Sem Cortes Inventados"],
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
    "cr-ira": {
        "category": "Ensino Superior",
        "headline": "CR / IRA / CRA, Escalas & Jubilamento",
        "subtitle": (
            "Conversão entre 0-10, 0-100, UnB (SS-SR), conceitos A-F e GPA 4.0, "
            "simulação de meta e alerta de prazo máximo de integralização."
        ),
        "pills": ["Conversor GPA 4.0", "Simulador de Meta", "Risco de Jubilamento"],
    },
    "extensao-acc": {
        "category": "Ensino Superior",
        "headline": "Extensão (10%) & Horas Complementares (ACC)",
        "subtitle": (
            "Controle offline da curricularização da extensão (Res. CNE/CES nº 7/2018) "
            "e validação de tetos por categoria de horas complementares."
        ),
        "pills": ["Res. CNE/CES 7/2018", "Tetos por Grupo", "Pronto p/ Colação"],
    },
    "ies-privada": {
        "category": "Ensino Superior",
        "headline": "Escudo do Ensino Superior Privado",
        "subtitle": (
            "Retenção de documentos (Lei nº 9.870/1999), taxa de 1ª via de diploma "
            "(Port. MEC nº 1.095/2018), transferência ex officio e texto p/ protocolo."
        ),
        "pills": ["Diploma Gratuito", "Lei nº 9.870/1999", "Transferência Ex Officio"],
    },
    "abnt": {
        "category": "Ensino Superior",
        "headline": "Gerador & Validador ABNT Offline",
        "subtitle": (
            "Referências NBR 6023:2018, checagem de citações NBR 10520:2023 no navegador "
            "e checklist estrutural de TCC NBR 14724."
        ),
        "pills": ["NBR 6023:2018", "NBR 10520:2023", "100% no seu aparelho"],
    },
    "pos-graduacao": {
        "category": "Ensino Superior",
        "headline": "Pós-Graduação: CAPES, CNPq e Sucupira",
        "subtitle": (
            "Acúmulo de bolsas (Port. CAPES 133/2023), prorrogação parental de "
            "180 dias (Lei 14.925/2024) e catálogo Sucupira de PPGs (conceitos 3-7)."
        ),
        "pills": ["Port. CAPES 133/2023", "Lei 14.925 (180d)", "Catálogo Sucupira"],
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
            "Regra de corte etário sem dados pessoais, exigibilidade de vaga (STF Tema 548), "
            "Inclusão/AEE sem laudo prévio nem taxa extra (LBI) e Lei nº 15.100/2025."
        ),
        "pills": ["Corte Etário 31/03", "AEE & LBI (ADI 5357)", "Lei 15.100/2025"],
    },
    "escolas": {
        "category": "Educação Básica",
        "headline": "Buscador de Escolas Básicas (Censo + IDEB)",
        "subtitle": (
            "Consulte escolas públicas e privadas por estado com verificação de integridade, "
            "notas do IDEB, oferta de AEE, acessibilidade e equipe psicossocial."
        ),
        "pills": ["27 UFs Offline", "IDEB + Censo INEP", "Filtros AEE & Lei 13.935"],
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
            "Autoavaliação oficial nas 5 competências (C5 por 5 elementos), "
            "revisor estrutural no aparelho e impacto exato na média ponderada do SISU."
        ),
        "pills": ["100% Privado", "C5 5 Elementos INEP", "Impacto Peso SISU"],
    },
    "estudo": {
        "category": "Estudo & Redação",
        "headline": "Simulado Offline, Caderno de Erros & SM-2",
        "subtitle": (
            "Pratique offline sem rastreamento com pacote demonstrativo MIT, importação "
            "de simulados compatíveis e algoritmo de revisão espaçada SuperMemo SM-2."
        ),
        "pills": ["Algoritmo SM-2", "Caderno de Erros", "Salvo no Aparelho"],
    },
    "creche-transporte": {
        "category": "Educação Básica",
        "headline": "Creche, Transporte PNATE e Merenda PNAE",
        "subtitle": (
            "Direito imediato a vaga em creche/pré-escola (Tema 548 STF), transporte "
            "escolar gratuito (PNATE) e alimentação adaptada (PNAE) com protocolo pronto."
        ),
        "pills": ["STF Tema 548", "PNATE (≥ 2 km/Rural)", "PNAE Adaptado"],
    },
    "acessibilidade-provas": {
        "category": "Estágio & Direitos",
        "headline": "Acessibilidade em Provas & Atendimento Especial",
        "subtitle": (
            "Consulte recursos garantidos (LBI, lactantes Lei 13.872 e sabatistas Lei "
            "13.796), checklist documental e minuta de recurso para ENEM e concursos."
        ),
        "pills": ["LBI / Tempo +60 min", "Lactante & Sabatista", "Minuta de Recurso"],
    },
    "tri-cronograma": {
        "category": "Estudo & Redação",
        "headline": "Estimador TRI & Agenda Semanal .ics",
        "subtitle": (
            "Estime sua faixa histórica de nota TRI por acertos, calcule a média "
            "ponderada do curso e baixe seu cronograma semanal com revisão SM-2 em .ics."
        ),
        "pills": ["Faixa Mín/Med/Máx", "Pesos do Curso", "Exportação .ics"],
    },
}


def _build_og_spec(slug: str) -> Any:
    from ecobr_kit.og_cards import OgCardSpec

    spec = CARD_SPECS[slug]
    palette = CATEGORY_PALETTE[spec["category"]]
    return OgCardSpec(
        slug=slug,
        title=spec["headline"],
        subtitle=spec["subtitle"],
        category=spec["category"],
        pills=tuple(spec["pills"]),
        brand_name="estudante-br",
        accent_hex=palette["accent"],
        accent_soft_hex=palette["soft"],
        accent_ink_hex=palette["ink"],
        badge_text="100% offline · Privado",
        emblem_letter="E",
    )


_WINDOWS_FONTS_BOLD = (
    r"C:\Windows\Fonts\segoeuib.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\calibrib.ttf",
)
_WINDOWS_FONTS_REGULAR = (
    r"C:\Windows\Fonts\segoeui.ttf",
    r"C:\Windows\Fonts\arial.ttf",
    r"C:\Windows\Fonts\calibri.ttf",
)


def _with_windows_font_fallback(oc_module: Any) -> Any:
    """Retorna gerenciador de contexto com fallback TrueType no Windows se Linux fonts faltarem."""
    from contextlib import contextmanager

    @contextmanager
    def _ctx() -> Any:
        orig_bold = oc_module._FONT_CANDIDATES_BOLD
        orig_reg = oc_module._FONT_CANDIDATES_REGULAR
        has_linux_bold = any(Path(p).exists() for p in orig_bold)
        has_linux_reg = any(Path(p).exists() for p in orig_reg)
        if not has_linux_bold:
            oc_module._FONT_CANDIDATES_BOLD = (*orig_bold, *_WINDOWS_FONTS_BOLD)
        if not has_linux_reg:
            oc_module._FONT_CANDIDATES_REGULAR = (*orig_reg, *_WINDOWS_FONTS_REGULAR)
        try:
            yield
        finally:
            oc_module._FONT_CANDIDATES_BOLD = orig_bold
            oc_module._FONT_CANDIDATES_REGULAR = orig_reg

    return _ctx()


def build_root_og_spec() -> Any:
    """Constrói a especificação do cartão OG principal sincronizada com len(CARD_SPECS)."""
    from ecobr_kit.og_cards import OgCardSpec

    total = len(CARD_SPECS)
    palette = CATEGORY_PALETTE["Ensino Superior"]
    return OgCardSpec(
        slug="og-image",
        title=f"{total} Ferramentas Gratuitas para Estudantes e Famílias",
        subtitle=(
            "SISU Multi-ENEM, Cotas 14.723, ProUni, FIES, Seriados, Técnico/ETEC, EJA, "
            "Educação Básica (181 mil escolas), Graduação/Pós, Estágio, Redação INEP e TRI 3PL."
        ),
        category="Ecossistema Aberto BR · Educação",
        pills=(
            f"{total} Módulos · 2026\u20132027",
            "181 mil Escolas · SISU · CNCT",
            "Sem CPF/NIS · MIT",
        ),
        brand_name="estudante-br",
        accent_hex=palette["accent"],
        accent_soft_hex=palette["soft"],
        accent_ink_hex=palette["ink"],
        badge_text="100% offline · Privado",
        emblem_letter="E",
    )


def render_root_og_card_png(dest_path: Path = ROOT / "web" / "og-image.png") -> Path:
    """Renderiza e salva o cartão OG principal 1200x630 em web/og-image.png."""
    import ecobr_kit.og_cards as oc_module

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with _with_windows_font_fallback(oc_module):
        dest_path.write_bytes(
            oc_module.render_og_card_png(build_root_og_spec(), quantize_colors=64)
        )
    return dest_path


def render_og_card_png(slug: str, dest_path: Path) -> Path:
    """Renderiza e salva um cartão PNG 1200x630 determinístico para o slug informado."""
    import ecobr_kit.og_cards as oc_module

    if slug not in CARD_SPECS:
        raise KeyError(f"Slug sem especificação de OG Card: {slug!r}")
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with _with_windows_font_fallback(oc_module):
        dest_path.write_bytes(
            oc_module.render_og_card_png(_build_og_spec(slug), quantize_colors=64)
        )
    return dest_path


def generate_all_og_cards(
    output_dir: Path = ROOT / "web" / "og",
    *,
    root_output: Path | None = None,
) -> list[Path]:
    """Gera todos os cartões OG PNG por rota em web/og/<slug>.png (e opcionalmente o raiz)."""
    import ecobr_kit.og_cards as oc_module

    with _with_windows_font_fallback(oc_module):
        written = oc_module.generate_og_cards(
            output_dir,
            [_build_og_spec(slug) for slug in CARD_SPECS],
            quantize_colors=64,
        )
    if root_output is not None:
        written = [render_root_og_card_png(root_output), *written]
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Gera cartões Open Graph PNG 1200x630 (raiz e rotas)."
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / "web" / "og",
        help="Diretório de saída dos PNGs por rota (padrão: web/og).",
    )
    parser.add_argument(
        "--root-output",
        type=Path,
        default=ROOT / "web" / "og-image.png",
        help="Caminho do cartão OG principal (padrão: web/og-image.png).",
    )
    parser.add_argument(
        "--root-only",
        action="store_true",
        help="Regenera apenas o cartão principal web/og-image.png.",
    )
    args = parser.parse_args(argv)
    if args.root_only:
        path = render_root_og_card_png(args.root_output)
        print(f"OK: cartão OG raiz 1200x630 gerado em {path} ({path.stat().st_size:,} bytes).")
        return 0
    paths = generate_all_og_cards(args.output_dir, root_output=args.root_output)
    max_bytes = max(p.stat().st_size for p in paths)
    print(
        f"OK: {len(paths)} cartões OG 1200x630 gerados "
        f"(raiz: {args.root_output}, rotas: {args.output_dir}, máx: {max_bytes:,} bytes)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
