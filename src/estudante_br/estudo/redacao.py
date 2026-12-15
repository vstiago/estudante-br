"""Autoavaliação determinística Zero-AI e Zero-PII da Redação do ENEM (Grade INEP)."""

from __future__ import annotations

import re
import unicodedata
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import ActionStep, LegalCitation
from estudante_br.core.zero_pii import StrictZeroPIIModel

CompetenciaNivel = Literal[0, 40, 80, 120, 160, 200]

AVISO_LEGAL_REDACAO = (
    "Autoavaliação determinística Zero-AI e Zero-PII baseada na Grade Específica da Redação "
    "do ENEM (INEP) e no Edital MEC/SESu nº 86/2026 (peso da redação no SISU). O linter "
    "estrutural opcional analisa apenas métricas mecânicas em memória RAM (nunca persistidas) "
    "e não substitui correção humana oficial nem avalia argumentação ou pertinência ao tema."
)

AVISO_LIMITE_LINTER = (
    "Aviso de transparência Zero-AI: regras estáticas por RegEx medem apenas linhas, "
    "parágrafos, conectivos de abertura, marcas informais e repetição lexical próxima. "
    "Não avaliam profundidade argumentativa, repertório sociocultural produtivo, coerência "
    "semântica, fuga ao tema nem desvios sutis de norma culta."
)

_OPERADORES_C4: tuple[str, ...] = (
    "alem disso",
    "ademais",
    "outrossim",
    "sob essa otica",
    "sob esse vies",
    "nesse sentido",
    "nessa perspectiva",
    "diante disso",
    "dessa forma",
    "desse modo",
    "dessa maneira",
    "portanto",
    "logo",
    "assim",
    "em primeiro lugar",
    "em segundo plano",
    "por outro lado",
    "contudo",
    "entretanto",
    "todavia",
    "consequentemente",
    "em suma",
    "por fim",
)

_MARCAS_INFORMAIS: tuple[str, ...] = (
    "eu acho",
    "na minha opiniao",
    "eu acredito",
    "eu penso",
    "a gente",
    "tipo assim",
    "vc",
    "pq",
)

_STOPWORDS_REPETICAO: frozenset[str] = frozenset(
    {
        "sobre",
        "entre",
        "porque",
        "ainda",
        "muito",
        "todos",
        "todas",
        "forma",
        "assim",
        "desse",
        "dessa",
        "nesse",
        "nessa",
        "outro",
        "outra",
        "antes",
        "depois",
        "acima",
        "mesmo",
        "mesma",
        "sendo",
        "foram",
        "tenha",
        "podem",
        "fazem",
        "estas",
        "estes",
        "esses",
        "essas",
        "porem",
        "quando",
        "onde",
        "como",
        "pela",
        "pelas",
        "pelos",
    }
)


def _fold_lower(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch)).lower()


def _match_phrase(folded: str, phrase: str) -> bool:
    pat = re.compile(rf"(?:^|[^a-z0-9]){re.escape(phrase)}(?=$|[^a-z0-9])")
    return pat.search(folded) is not None


def _quant2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


class RedacaoEnemInput(StrictZeroPIIModel):
    """Entrada Zero-PII para diagnóstico determinístico de Redação ENEM."""

    folha_em_branco: bool = Field(
        default=False,
        description="Marca se a folha de redação foi entregue totalmente em branco.",
    )
    linhas_escritas: int = Field(
        default=28,
        ge=0,
        le=60,
        description="Quantidade de linhas manuscritas (<= 7 linhas implica Nota Zero no INEP).",
    )
    fuga_total_tema: bool = Field(
        default=False,
        description="Houve fuga total ao recorte temático proposto.",
    )
    tipo_nao_dissertativo: bool = Field(
        default=False,
        description="Texto em gênero não dissertativo-argumentativo (poema, narrativa, bilhete).",
    )
    copia_integral_motivadores: bool = Field(
        default=False,
        description="Cópia dos textos motivadores deixando <= 7 linhas autorais.",
    )
    identificacao_ou_sinal_proibido: bool = Field(
        default=False,
        description="Assinatura, nome, rubrica, desenho ou sinal fora do campo próprio.",
    )
    desrespeito_ou_improperios_folha: bool = Field(
        default=False,
        description="Desenhos, impropérios, recados à banca ou texto desconectado proposital.",
    )

    c1_norma_culta: CompetenciaNivel = Field(
        default=160,
        description="Competência 1 (Norma padrão escrita): 0, 40, 80, 120, 160 ou 200.",
    )
    c2_compreensao_repertorio: CompetenciaNivel = Field(
        default=160,
        description="Competência 2 (Tema, tipo e repertório produtivo): 0 a 200.",
    )
    c3_projeto_argumentacao: CompetenciaNivel = Field(
        default=160,
        description="Competência 3 (Projeto de texto e argumentação): 0 a 200.",
    )
    c4_coesao_operadores: CompetenciaNivel = Field(
        default=160,
        description="Competência 4 (Mecanismos linguísticos e conectivos): 0 a 200.",
    )

    c5_agente: bool = Field(default=True, description="C5: identifica quem executa (Agente).")
    c5_acao: bool = Field(default=True, description="C5: identifica o que fazer (Ação).")
    c5_meio_modo: bool = Field(default=True, description="C5: indica como fazer (Meio/Modo).")
    c5_efeito_finalidade: bool = Field(
        default=True,
        description="C5: indica para que fazer (Efeito/Finalidade).",
    )
    c5_detalhamento: bool = Field(
        default=False,
        description="C5: detalha ou exemplifica ao menos um dos 4 elementos anteriores.",
    )

    peso_linguagens: Decimal = Field(default=Decimal("1"), gt=Decimal("0"), le=Decimal("20"))
    peso_humanas: Decimal = Field(default=Decimal("1"), gt=Decimal("0"), le=Decimal("20"))
    peso_natureza: Decimal = Field(default=Decimal("1"), gt=Decimal("0"), le=Decimal("20"))
    peso_matematica: Decimal = Field(default=Decimal("1"), gt=Decimal("0"), le=Decimal("20"))
    peso_redacao: Decimal = Field(default=Decimal("2"), gt=Decimal("0"), le=Decimal("20"))
    nota_redacao_meta: int = Field(
        default=920,
        ge=0,
        le=1000,
        description="Nota-alvo na redação para calcular impacto na média ponderada do SISU.",
    )

    texto_rascunho: str | None = Field(
        default=None,
        max_length=12000,
        description=(
            "Rascunho opcional analisado apenas em memória RAM por RegEx estrutural; "
            "nunca persistido em disco, storage ou URL. Remova qualquer PII antes de colar."
        ),
    )


class LinterEstruturalRedacao(BaseModel):
    """Métricas mecânicas e sinais estruturais por RegEx pura (Zero-AI)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    total_caracteres: int
    total_palavras: int
    total_paragrafos: int
    linhas_estimadas: int
    alerta_linhas_minimo: bool
    alerta_linhas_maximo: bool
    alerta_monobloco: bool
    paragrafos_com_operador_c4: int
    operadores_c4_encontrados: list[str]
    marcas_informais_encontradas: list[str]
    repeticoes_proximas: list[str]
    alertas_estruturais: list[str]
    aviso_limite_linter: str


class CompetenciaResumo(BaseModel):
    """Detalhamento individual de uma das 5 competências do INEP."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    codigo: Literal["C1", "C2", "C3", "C4", "C5"]
    nome_competencia: str
    pontuacao: int
    nivel_label: str
    diagnostico: str


class RedacaoEnemResult(BaseModel):
    """Resultado completo da autoavaliação Zero-AI e impacto no SISU."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    nota_zero_ativada: bool
    motivos_nota_zero: list[str]
    nota_total: int
    c5_elementos_presentes: int
    c5_elementos_faltantes: list[str]
    c5_pontuacao: int
    competencias: list[CompetenciaResumo]
    peso_redacao_percentual: Decimal
    impacto_sisu_meta_pontos: Decimal
    impacto_por_elemento_c5_pontos: Decimal
    impacto_por_nivel_competencia_pontos: Decimal
    linter_estrutural: LinterEstruturalRedacao | None
    prioridades_estudo: list[str]
    rubrica_byo_ai_texto: str
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    aviso_legal: str


def auditar_estrutura_redacao(texto: str) -> LinterEstruturalRedacao:
    """Executa linter estrutural determinístico por RegEx sem chamadas externas ou IA."""
    stripped = str(texto or "").strip()
    total_caracteres = len(stripped)
    paragrafos = [p.strip() for p in re.split(r"(?:\r?\n)+", stripped) if p.strip()]
    total_paragrafos = len(paragrafos)
    linhas_estimadas = sum(max(1, (len(p) + 57) // 58) for p in paragrafos)

    folded_full = _fold_lower(stripped)
    tokens = re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", folded_full)
    total_palavras = len(tokens)

    alerta_linhas_minimo = linhas_estimadas <= 7
    alerta_linhas_maximo = linhas_estimadas > 30
    alerta_monobloco = total_paragrafos == 1 and linhas_estimadas >= 8

    paragrafos_com_operador_c4 = 0
    operadores_encontrados: list[str] = []
    for paragrafo in paragrafos[1:]:
        head = _fold_lower(paragrafo)[:45]
        matched_in_para = [op for op in _OPERADORES_C4 if _match_phrase(head, op)]
        if matched_in_para:
            paragrafos_com_operador_c4 += 1
            for op in matched_in_para:
                if op not in operadores_encontrados:
                    operadores_encontrados.append(op)

    marcas_informais = [m for m in _MARCAS_INFORMAIS if _match_phrase(folded_full, m)]

    last_pos: dict[str, int] = {}
    repeticoes: list[str] = []
    for idx, tok in enumerate(tokens):
        if len(tok) < 5 or tok in _STOPWORDS_REPETICAO:
            continue
        prev = last_pos.get(tok)
        if prev is not None and (idx - prev) <= 15 and tok not in repeticoes:
            repeticoes.append(tok)
        last_pos[tok] = idx
    repeticoes = repeticoes[:8]

    alertas: list[str] = []
    if alerta_linhas_minimo:
        alertas.append(
            f"Extensão estimada de {linhas_estimadas} linhas (<= 7): risco crítico de Nota Zero "
            "por insuficiência de linhas na folha oficial."
        )
    if alerta_linhas_maximo:
        alertas.append(
            f"Extensão estimada de {linhas_estimadas} linhas (> 30): risco de ultrapassar o "
            "limite físico de 30 linhas da folha do ENEM."
        )
    if alerta_monobloco:
        alertas.append(
            "Texto estruturado em bloco único (monobloco). Estruture ao menos 4 parágrafos "
            "(introdução, 2 desenvolvimentos e conclusão com C5)."
        )
    elif total_paragrafos >= 2 and total_paragrafos < 4:
        alertas.append(
            f"Foram detectados apenas {total_paragrafos} parágrafos. O padrão de projeto sólido "
            "em C3 costuma usar 4 parágrafos bem delimitados."
        )
    if total_paragrafos >= 3 and paragrafos_com_operador_c4 < 2:
        alertas.append(
            "Baixa presença de operadores argumentativos explícitos no início dos parágrafos "
            "2..N. Para C4 = 200, garanta conectivos interparágrafos claros "
            "(ex.: Ademais, Portanto)."
        )
    if marcas_informais:
        alertas.append(
            "Possíveis marcas de 1ª pessoa ou coloquialidade detectadas em C1: "
            + ", ".join(marcas_informais)
            + "."
        )
    if repeticoes:
        alertas.append(
            "Vocábulos repetidos em janela curta (<= 15 palavras), avalie pronomes/sinônimos "
            "para fortalecer C4: " + ", ".join(repeticoes) + "."
        )

    return LinterEstruturalRedacao(
        total_caracteres=total_caracteres,
        total_palavras=total_palavras,
        total_paragrafos=total_paragrafos,
        linhas_estimadas=linhas_estimadas,
        alerta_linhas_minimo=alerta_linhas_minimo,
        alerta_linhas_maximo=alerta_linhas_maximo,
        alerta_monobloco=alerta_monobloco,
        paragrafos_com_operador_c4=paragrafos_com_operador_c4,
        operadores_c4_encontrados=operadores_encontrados,
        marcas_informais_encontradas=marcas_informais,
        repeticoes_proximas=repeticoes,
        alertas_estruturais=alertas,
        aviso_limite_linter=AVISO_LIMITE_LINTER,
    )


def _nivel_desc(pontuacao: int) -> str:
    labels = {
        0: "Nível 0 (Desconhecimento / Ausência)",
        40: "Nível 1 (Precário)",
        80: "Nível 2 (Insuficiente)",
        120: "Nível 3 (Mediano)",
        160: "Nível 4 (Bom)",
        200: "Nível 5 (Excelente / Domínio pleno)",
    }
    return labels.get(pontuacao, f"Nível {pontuacao}")


def avaliar_rubrica_redacao_enem(entrada: RedacaoEnemInput) -> RedacaoEnemResult:
    """Calcula Nota Zero, 5 competências INEP, impacto no SISU e checklist sem usar IA."""
    motivos_zero: list[str] = []
    if entrada.folha_em_branco:
        motivos_zero.append("Folha de redação entregue totalmente em branco.")
    if entrada.linhas_escritas <= 7 and not entrada.folha_em_branco:
        motivos_zero.append(
            f"Texto insuficiente ({entrada.linhas_escritas} linhas; mínimo INEP > 7 linhas)."
        )
    if entrada.fuga_total_tema:
        motivos_zero.append("Fuga total ao tema proposto na prova.")
    if entrada.tipo_nao_dissertativo:
        motivos_zero.append("Não atendimento ao tipo textual dissertativo-argumentativo.")
    if entrada.copia_integral_motivadores:
        motivos_zero.append(
            "Cópia dos textos motivadores deixando menos de 8 linhas autorais originais."
        )
    if entrada.identificacao_ou_sinal_proibido:
        motivos_zero.append("Assinatura, nome, rubrica ou marca de identificação na folha.")
    if entrada.desrespeito_ou_improperios_folha:
        motivos_zero.append(
            "Desenhos, impropérios, recados à banca ou trecho desconectado proposital."
        )

    nota_zero = len(motivos_zero) > 0

    c5_flags = [
        ("Agente", entrada.c5_agente),
        ("Ação", entrada.c5_acao),
        ("Meio/Modo", entrada.c5_meio_modo),
        ("Efeito/Finalidade", entrada.c5_efeito_finalidade),
        ("Detalhamento", entrada.c5_detalhamento),
    ]
    c5_presentes = sum(1 for _, ok in c5_flags if ok)
    c5_faltantes = [nome for nome, ok in c5_flags if not ok]
    c5_pontos = c5_presentes * 40

    if nota_zero:
        nota_total = 0
        c_vals = [0, 0, 0, 0, 0]
    else:
        c_vals = [
            entrada.c1_norma_culta,
            entrada.c2_compreensao_repertorio,
            entrada.c3_projeto_argumentacao,
            entrada.c4_coesao_operadores,
            c5_pontos,
        ]
        nota_total = sum(c_vals)

    c5_diag = f"{c5_presentes}/5 elementos presentes. " + (
        "Proposta completa com respeito aos direitos humanos."
        if not c5_faltantes
        else "Falta incluir: " + ", ".join(c5_faltantes) + "."
    )
    comp_specs: list[tuple[Literal["C1", "C2", "C3", "C4", "C5"], str, str]] = [
        (
            "C1",
            "Domínio da modalidade escrita formal da língua portuguesa",
            "Meta 200: até 2 desvios gramaticais leves e estrutura sintática excelente.",
        ),
        (
            "C2",
            "Compreensão do tema e uso de repertório sociocultural",
            "Meta 200: tese clara e repertório legitimado, pertinente e produtivo.",
        ),
        (
            "C3",
            "Projeto de texto e argumentação em defesa do ponto de vista",
            "Meta 200: projeto estratégico sem lacunas entre fatos, opiniões e argumentos.",
        ),
        (
            "C4",
            "Coesão textual e articulação com operadores argumentativos",
            "Meta 200: conectivos expressivos entre parágrafos (ao menos 2) e intraparágrafos.",
        ),
        (
            "C5",
            "Proposta de intervenção respeitando os direitos humanos",
            c5_diag,
        ),
    ]
    competencias = [
        CompetenciaResumo(
            codigo=cod,
            nome_competencia=nome,
            pontuacao=pts,
            nivel_label=_nivel_desc(pts),
            diagnostico=diag,
        )
        for (cod, nome, diag), pts in zip(comp_specs, c_vals, strict=True)
    ]

    soma_pesos = (
        entrada.peso_linguagens
        + entrada.peso_humanas
        + entrada.peso_natureza
        + entrada.peso_matematica
        + entrada.peso_redacao
    )
    peso_pct = _quant2((entrada.peso_redacao * Decimal("100")) / soma_pesos)
    diff_meta = Decimal(max(0, entrada.nota_redacao_meta - nota_total))
    impacto_meta = _quant2((diff_meta * entrada.peso_redacao) / soma_pesos)
    impacto_passo_40 = _quant2((Decimal("40") * entrada.peso_redacao) / soma_pesos)

    linter = (
        auditar_estrutura_redacao(entrada.texto_rascunho)
        if entrada.texto_rascunho is not None and entrada.texto_rascunho.strip()
        else None
    )

    prioridades: list[str] = []
    if nota_zero:
        prioridades.append(
            "Prioridade máxima: eliminar todas as causas eliminatórias de Nota Zero; no SISU, "
            "redação zerada desclassifica a edição do ENEM (Edital MEC nº 86/2026)."
        )
    else:
        if c5_faltantes:
            prioridades.append(
                f"Ganho rápido em C5 (+{len(c5_faltantes) * 40} pts na redação / "
                f"+{_quant2((Decimal(len(c5_faltantes) * 40) * entrada.peso_redacao) / soma_pesos)}"
                f" pts no SISU): completar {', '.join(c5_faltantes)}."
            )
        for comp in sorted(competencias[:-1], key=lambda item: item.pontuacao):
            if comp.pontuacao < 200:
                prioridades.append(
                    f"{comp.codigo} ({comp.pontuacao}/200): elevar para {comp.pontuacao + 40} "
                    f"soma +40 na redação (+{impacto_passo_40} pts na média SISU)."
                )
        if nota_total == 1000:
            prioridades.append(
                "Nota máxima simulada (1.000/1.000). Mantenha revisão de C1 e C5 sob cronômetro."
            )

    alertas: list[str] = []
    if nota_zero:
        alertas.append(
            "Nota Zero ativada: pelo Edital MEC/SESu nº 86/2026, a edição com redação zerada "
            "não participa do cálculo multi-ENEM do SISU."
        )
    if linter is not None:
        alertas.extend(linter.alertas_estruturais)

    zero_desc = f"SIM ({'; '.join(motivos_zero)})" if nota_zero else "NÃO"
    rubrica_byo_ai = "\n".join(
        [
            "=== Rubrica Oficial INEP — Autoavaliação Zero-PII (estudante-br) ===",
            f"Situação Nota Zero: {zero_desc}",
            f"Pontuação Atual Simulada: {nota_total}/1000 (Meta: {entrada.nota_redacao_meta}/1000)",
            f"C1={c_vals[0]} | C2={c_vals[1]} | C3={c_vals[2]} | C4={c_vals[3]} | C5={c_vals[4]}",
            f"C5 (5 elementos INEP): {c5_presentes}/5 | Faltantes: "
            + (", ".join(c5_faltantes) if c5_faltantes else "nenhum"),
            f"Peso da Redação no SISU alvo: {peso_pct}% (+{impacto_passo_40} pts SISU por +40 pts)",
            "",
            "Instrução neutra para revisão externa (BYO-AI, sem enviar dados pessoais):",
            "Avalie exclusivamente C1, C2, C3, C4 e C5 (0/40/80/120/160/200 por competência) "
            "conforme a Grade Específica do INEP, listando desvios concretos e sugestões por "
            "competência sem pedir nome, escola ou identificação.",
        ]
    )

    citacoes = [
        LegalCitation(
            norma="INEP — Cartilha do Participante & Grade Específica da Redação do ENEM",
            dispositivo="Competências 1 a 5 (0-1000) e Causas de Anulação / Nota Zero",
            url_oficial="https://www.gov.br/inep/pt-br/areas-de-atuacao/avaliacao-e-exames-educacionais/enem",
            resumo=(
                "Define 5 competências avaliadas de 0 a 200 pontos (C5 por 5 elementos "
                "obrigatórios) e anulação por <= 7 linhas, fuga ao tema, cópia ou identificação."
            ),
        ),
        LegalCitation(
            norma="Edital MEC/SESu nº 86/2026 (SISU Multi-ENEM)",
            dispositivo="Desconsideração automática de redação zero e ponderação por curso",
            url_oficial="https://acessounico.mec.gov.br/sisu",
            resumo=(
                "Exige nota superior a zero na redação para aproveitar qualquer edição do ENEM "
                "(2024, 2025 ou 2026) no cálculo da média ponderada."
            ),
        ),
    ]

    passos = [
        ActionStep(
            ordem=1,
            canal="Revisão manual por competência (sem IA)",
            acao=(
                "Valide primeiro que não há gatilhos de Nota Zero (> 7 linhas, foco no tema e sem "
                "identificação) e marque todos os 5 elementos da Proposta de Intervenção (C5)."
            ),
            documentos_sugeridos=["Folha rascunho 30 linhas", "Checklist 5 elementos C5"],
        ),
        ActionStep(
            ordem=2,
            canal="estudante-br (/sisu/)",
            acao=(
                f"Compare o ganho estimado de +{impacto_meta} pontos na média ponderada com os "
                "pesos e cortes históricos do curso desejado no Simulador SISU."
            ),
            url_oficial="https://vstiago.github.io/estudante-br/sisu/",
        ),
    ]

    return RedacaoEnemResult(
        nota_zero_ativada=nota_zero,
        motivos_nota_zero=motivos_zero,
        nota_total=nota_total,
        c5_elementos_presentes=c5_presentes,
        c5_elementos_faltantes=c5_faltantes,
        c5_pontuacao=c_vals[4],
        competencias=competencias,
        peso_redacao_percentual=peso_pct,
        impacto_sisu_meta_pontos=impacto_meta,
        impacto_por_elemento_c5_pontos=impacto_passo_40,
        impacto_por_nivel_competencia_pontos=impacto_passo_40,
        linter_estrutural=linter,
        prioridades_estudo=prioridades,
        rubrica_byo_ai_texto=rubrica_byo_ai,
        alertas=alertas,
        citacoes_legais=citacoes,
        passos=passos,
        aviso_legal=AVISO_LEGAL_REDACAO,
    )


__all__ = [
    "AVISO_LEGAL_REDACAO",
    "AVISO_LIMITE_LINTER",
    "CompetenciaNivel",
    "CompetenciaResumo",
    "LinterEstruturalRedacao",
    "RedacaoEnemInput",
    "RedacaoEnemResult",
    "auditar_estrutura_redacao",
    "avaliar_rubrica_redacao_enem",
]
