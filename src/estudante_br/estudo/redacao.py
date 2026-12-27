"""Autoavaliação determinística Zero-AI e Zero-PII da Redação do ENEM (Grade INEP)."""

from __future__ import annotations

import math
import re
import tomllib
import unicodedata
from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

from estudante_br.core.citations import ActionStep, LegalCitation
from estudante_br.core.zero_pii import StrictZeroPIIModel

CompetenciaCodigo = Literal["C1", "C2", "C3", "C4", "C5"]
CompetenciaNivel = Literal[0, 40, 80, 120, 160, 200]

REDACAO_COMPETENCIAS_ORDEM: tuple[CompetenciaCodigo, ...] = ("C1", "C2", "C3", "C4", "C5")
FAIXAS_REDACAO_ORDEM: tuple[str, ...] = ("<500", "500-600", "600-700", "700-800", "800+")
REDACAO_STATS_FILENAME = "redacao_2025_estatisticas.toml"
REDACAO_MAX_TOML_BYTES = 15_360

AVISO_LEGAL_REDACAO = (
    "Autoavaliação determinística Zero-AI e Zero-PII baseada na Grade Específica da Redação "
    "do ENEM (INEP) e no Edital MEC/SESu nº 98/2026 (peso da redação no SISU). O linter "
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
            "redação zerada desclassifica a edição do ENEM (Edital MEC nº 98/2026)."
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
            "Nota Zero ativada: pelo Edital MEC/SESu nº 98/2026, a edição com redação zerada "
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
            norma="Edital MEC/SESu nº 98/2026 (SISU Multi-ENEM)",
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


class _StrictFrozenZeroPIIModel(StrictZeroPIIModel):
    """Base Zero-PII imutável e estrita para estatísticas agregadas de Redação."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
        validate_default=True,
    )


def _is_strict_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _require_strict_int(value: Any) -> int:
    if not _is_strict_int(value):
        raise ValueError(f"Valor deve ser inteiro estrito (não bool/float): {value!r}.")
    return int(value)


def _require_finite_float(value: Any) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Valor deve ser número finito (não bool): {value!r}.")
    fval = float(value)
    if not math.isfinite(fval):
        raise ValueError(f"Valor numérico não finito rejeitado: {value!r}.")
    return fval


_StrictIntField = Annotated[int, BeforeValidator(_require_strict_int)]
_FiniteFloatField = Annotated[float, BeforeValidator(_require_finite_float)]


def _round_dec4_float(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP))


class RedacaoMeta2025(_StrictFrozenZeroPIIModel):
    """Metadados agregados e garantia Zero-PII da tabela de Redação ENEM."""

    schema_version: str
    min_group_n: _StrictIntField = Field(ge=10)
    ano_referencia: _StrictIntField = Field(ge=2009)
    total_registros: _StrictIntField = Field(
        ge=10,
        description="Total de inscritos no ENEM (inclui ausentes/sem status de redação).",
    )
    redacoes_validas_n: _StrictIntField = Field(
        ge=0,
        description="Total de redações válidas sem problemas (status == '1').",
    )
    media_geral: _FiniteFloatField = Field(
        ge=0.0,
        le=1000.0,
        description="Média da nota total sobre meta.redacoes_validas_n (status == '1').",
    )
    nota_zero_pii: str


class RedacaoAvaliadoresStats(_StrictFrozenZeroPIIModel):
    """Estatísticas de discrepância e acionamento de avaliadores (AV1-AV4)."""

    disponivel: bool
    avaliadas_n: _StrictIntField = Field(
        ge=0,
        description="Redações efetivamente corrigidas (exclui ausentes/sem status).",
    )
    av3_n: _StrictIntField = Field(
        ge=0,
        description="Casos que acionaram 3º avaliador (AV3); não exclusivo em relação a AV4.",
    )
    av4_n: _StrictIntField = Field(
        ge=0,
        description="Casos que acionaram 4º avaliador (AV4); subconjunto de casos com AV3.",
    )
    div_total_gt_100_n: _StrictIntField = Field(
        ge=0,
        description=(
            "Casos com divergência total > 100 pts entre AV1 e AV2; "
            "pode se sobrepor a div_status_n."
        ),
    )
    div_status_n: _StrictIntField = Field(
        ge=0,
        description=(
            "Casos com divergência de status/anulação entre AV1 e AV2; "
            "pode se sobrepor a div_total_gt_100_n."
        ),
    )
    av3_pct: _FiniteFloatField = Field(
        ge=0.0,
        le=100.0,
        description=(
            "Percentual de acionamento de AV3 sobre avaliadores.avaliadas_n (exclui ausentes); "
            "não exclusivo (AV4 incide sobre casos com AV3)."
        ),
    )
    av4_pct: _FiniteFloatField = Field(
        ge=0.0,
        le=100.0,
        description=(
            "Percentual de acionamento de AV4 sobre avaliadores.avaliadas_n (exclui ausentes); "
            "subconjunto não exclusivo dos casos com AV3."
        ),
    )
    div_total_gt_100_pct: _FiniteFloatField = Field(
        ge=0.0,
        le=100.0,
        description=(
            "Percentual com divergência total > 100 pts sobre avaliadores.avaliadas_n "
            "(exclui ausentes); sobrepõe-se de forma não exclusiva a div_status_pct."
        ),
    )
    div_status_pct: _FiniteFloatField = Field(
        ge=0.0,
        le=100.0,
        description=(
            "Percentual com divergência de status entre AV1 e AV2 sobre avaliadores.avaliadas_n "
            "(exclui ausentes); sobrepõe-se de forma não exclusiva a div_total_gt_100_pct."
        ),
    )
    media_av1: _FiniteFloatField = Field(ge=0.0, le=1000.0)
    media_av2: _FiniteFloatField = Field(ge=0.0, le=1000.0)
    media_av3: _FiniteFloatField = Field(ge=0.0, le=1000.0)
    media_av4: _FiniteFloatField = Field(ge=0.0, le=1000.0)


class RedacaoStatusStats(_StrictFrozenZeroPIIModel):
    """Contagem e percentual agregado de um status da Redação ENEM."""

    descricao: str
    n: _StrictIntField = Field(ge=0)
    pct: _FiniteFloatField = Field(
        ge=0.0,
        le=100.0,
        description="Percentual sobre meta.total_registros (inclui ausentes).",
    )


class RedacaoCompetenciaStats(_StrictFrozenZeroPIIModel):
    """Estatísticas agregadas por competência (C1-C5) e divergência AV1-AV2."""

    media: _FiniteFloatField = Field(
        ge=0.0,
        le=200.0,
        description="Média da competência sobre meta.redacoes_validas_n (status == '1').",
    )
    pct_200: _FiniteFloatField = Field(
        ge=0.0,
        le=100.0,
        description=(
            "Percentual com nota 200 na competência sobre meta.redacoes_validas_n (status == '1')."
        ),
    )
    pct_0: _FiniteFloatField = Field(
        ge=0.0,
        le=100.0,
        description=(
            "Percentual com nota 0 na competência sobre meta.redacoes_validas_n (status == '1')."
        ),
    )
    div_av1_av2_n: _StrictIntField = Field(
        ge=0,
        description=(
            "Contagem de pares com divergência crítica |AV1 - AV2| > 80 pts nesta competência."
        ),
    )
    div_av1_av2_pct: _FiniteFloatField = Field(
        ge=0.0,
        le=100.0,
        description=(
            "Percentual de pares com divergência crítica |AV1 - AV2| > 80 pts "
            "sobre div_av1_av2_pairs_n."
        ),
    )
    div_av1_av2_pairs_n: _StrictIntField = Field(
        ge=0,
        description="Total de pares AV1-AV2 avaliados e comparáveis nesta competência.",
    )
    distribuicao_0_200: list[int] = Field(
        min_length=11,
        max_length=11,
        description=(
            "Histograma de meta.redacoes_validas_n (status == '1') em 11 bins "
            "[0, 20, 40, ..., 200] (passo 20 pts)."
        ),
    )

    @field_validator("distribuicao_0_200", mode="before")
    @classmethod
    def _validate_dist_strict_ints(cls, value: Any) -> Any:
        if not isinstance(value, list):
            raise ValueError("distribuicao_0_200 deve ser uma lista de 11 inteiros.")
        for idx, item in enumerate(value):
            if not _is_strict_int(item) or item < 0:
                raise ValueError(
                    f"distribuicao_0_200[{idx}] deve ser inteiro não negativo: {item!r}."
                )
        return value


class RedacaoGargaloFaixa(_StrictFrozenZeroPIIModel):
    """Médias nacionais de C1-C5 e gargalo empírico por faixa de nota total."""

    faixa: str
    n: _StrictIntField = Field(ge=10)
    gargalo: CompetenciaCodigo
    media_c1: _FiniteFloatField = Field(ge=0.0, le=200.0)
    media_c2: _FiniteFloatField = Field(ge=0.0, le=200.0)
    media_c3: _FiniteFloatField = Field(ge=0.0, le=200.0)
    media_c4: _FiniteFloatField = Field(ge=0.0, le=200.0)
    media_c5: _FiniteFloatField = Field(ge=0.0, le=200.0)

    def media_competencia(self, codigo: CompetenciaCodigo) -> float:
        """Retorna a média empírica da competência informada nesta faixa."""
        if codigo == "C1":
            return self.media_c1
        if codigo == "C2":
            return self.media_c2
        if codigo == "C3":
            return self.media_c3
        if codigo == "C4":
            return self.media_c4
        return self.media_c5


class RedacaoEstatisticas2025(_StrictFrozenZeroPIIModel):
    """Schema completo de ``src/estudante_br/data/redacao_2025_estatisticas.toml``.

    Assume agregado nacional completo do ENEM 2025 sem células suprimidas.
    """

    meta: RedacaoMeta2025
    avaliadores: RedacaoAvaliadoresStats
    status: dict[str, RedacaoStatusStats]
    competencias: dict[CompetenciaCodigo, RedacaoCompetenciaStats]
    gargalos_por_faixa: list[RedacaoGargaloFaixa] = Field(min_length=1)

    @model_validator(mode="after")
    def _validate_k_anonymity_and_coverage(self) -> RedacaoEstatisticas2025:
        min_n = self.meta.min_group_n
        if self.meta.redacoes_validas_n != 0 and self.meta.redacoes_validas_n < min_n:
            raise ValueError(
                f"Violação k-anonymity em meta.redacoes_validas_n: {self.meta.redacoes_validas_n}."
            )
        for av_field in ("avaliadas_n", "av3_n", "av4_n", "div_total_gt_100_n", "div_status_n"):
            val = int(getattr(self.avaliadores, av_field))
            if val != 0 and val < min_n:
                raise ValueError(f"Violação k-anonymity em avaliadores.{av_field}: n={val}.")
        for code, st in self.status.items():
            if st.n != 0 and st.n < min_n:
                raise ValueError(f"Violação k-anonymity em status.{code}: n={st.n}.")
        expected_comps = set(REDACAO_COMPETENCIAS_ORDEM)
        if set(self.competencias.keys()) != expected_comps:
            raise ValueError(
                f"competencias deve conter exatamente {sorted(expected_comps)}, "
                f"recebeu {sorted(self.competencias.keys())}."
            )
        for comp_code, cs in self.competencias.items():
            if cs.div_av1_av2_n != 0 and cs.div_av1_av2_n < min_n:
                raise ValueError(
                    f"Violação k-anonymity em competencias.{comp_code}.div_av1_av2_n: "
                    f"n={cs.div_av1_av2_n}."
                )
            if cs.div_av1_av2_pairs_n != 0 and cs.div_av1_av2_pairs_n < min_n:
                raise ValueError(
                    f"Violação k-anonymity em competencias.{comp_code}.div_av1_av2_pairs_n: "
                    f"n={cs.div_av1_av2_pairs_n}."
                )
            for b_idx, b_count in enumerate(cs.distribuicao_0_200):
                if b_count != 0 and b_count < min_n:
                    raise ValueError(
                        f"Violação k-anonymity em competencias.{comp_code}"
                        f".distribuicao_0_200[{b_idx}]: n={b_count}."
                    )
        seen_faixas: set[str] = set()
        for g in self.gargalos_por_faixa:
            if g.faixa in seen_faixas:
                raise ValueError(f"Faixa duplicada em gargalos_por_faixa: {g.faixa!r}.")
            seen_faixas.add(g.faixa)
            if g.n < min_n:
                raise ValueError(f"Violação k-anonymity em gargalos_por_faixa[{g.faixa}]: n={g.n}.")
        return self


class GapCompetenciaRedacao(_StrictFrozenZeroPIIModel):
    """Gap de uma competência frente à média nacional da faixa de referência."""

    codigo: CompetenciaCodigo
    nota_simulada: _StrictIntField = Field(ge=0, le=200)
    media_referencia: _FiniteFloatField = Field(ge=0.0, le=200.0)
    gap_vs_referencia: _FiniteFloatField
    media_nacional: _FiniteFloatField = Field(
        ge=0.0,
        le=200.0,
        description="Média nacional sobre meta.redacoes_validas_n (status == '1').",
    )
    div_av1_av2_pct: _FiniteFloatField = Field(
        ge=0.0,
        le=100.0,
        description=(
            "Percentual de pares com divergência crítica |AV1 - AV2| > 80 pts "
            "sobre div_av1_av2_pairs_n."
        ),
    )
    pct_200_nacional: _FiniteFloatField = Field(
        ge=0.0,
        le=100.0,
        description=(
            "Percentual nacional com nota 200 sobre meta.redacoes_validas_n (status == '1')."
        ),
    )
    pct_0_nacional: _FiniteFloatField = Field(
        ge=0.0,
        le=100.0,
        description=(
            "Percentual nacional com nota 0 sobre meta.redacoes_validas_n (status == '1')."
        ),
    )


class ComparativoGargaloRedacao(_StrictFrozenZeroPIIModel):
    """Comparativo determinístico de gargalos C1-C5 contra a faixa de referência do ENEM 2025.

    Para notas em ``[0, 760]``, compara contra a média empírica da próxima faixa.
    Para notas dentro de ``800+`` (``[800, 960]``), a referência é a média empírica da própria
    faixa ``800+``; para ``1000``, marca ``teto_atingido=True`` e ``gargalo_principal=None``.
    """

    ano_referencia: _StrictIntField
    nota_total: _StrictIntField = Field(ge=0, le=1000)
    faixa_atual: str
    proxima_faixa: str
    teto_atingido: bool
    gargalo_principal: GapCompetenciaRedacao | None
    gargalo_empirico_faixa_atual: CompetenciaCodigo
    competencias: list[GapCompetenciaRedacao]
    ranking_gargalos: list[GapCompetenciaRedacao]


class RedacaoStatusNotaZero(_StrictFrozenZeroPIIModel):
    """Causa real de Nota Zero (ou status agregado) ordenada por frequência."""

    codigo: str
    descricao: str
    n: _StrictIntField = Field(ge=0)
    pct: _FiniteFloatField = Field(
        ge=0.0,
        le=100.0,
        description="Percentual sobre meta.total_registros (inclui ausentes).",
    )
    pct_sobre_avaliadas: _FiniteFloatField | None = Field(
        default=None,
        ge=0.0,
        le=100.0,
        description=(
            "Percentual sobre avaliadores.avaliadas_n (exclui ausentes; "
            "None para 'ausente' ou quando avaliadas_n == 0)."
        ),
    )


def _parse_redacao_toml_bytes(raw_bytes: bytes, source_label: str) -> RedacaoEstatisticas2025:
    if len(raw_bytes) > REDACAO_MAX_TOML_BYTES:
        raise ValueError(
            f"Tabela {source_label} excede o limite de {REDACAO_MAX_TOML_BYTES} bytes: "
            f"{len(raw_bytes)} bytes."
        )
    parsed = tomllib.loads(raw_bytes.decode("utf-8"))
    if not isinstance(parsed, dict):
        raise ValueError(f"Tabela {source_label} inválida: esperado objeto TOML.")
    return RedacaoEstatisticas2025.model_validate(parsed)


@lru_cache(maxsize=1)
def _load_redacao_2025_cached() -> RedacaoEstatisticas2025:
    resource = resources.files("estudante_br.data").joinpath(REDACAO_STATS_FILENAME)
    return _parse_redacao_toml_bytes(resource.read_bytes(), REDACAO_STATS_FILENAME)


def load_redacao_2025_estatisticas(
    path: Path | str | None = None,
) -> RedacaoEstatisticas2025:
    """Carrega e valida ``redacao_2025_estatisticas.toml`` (empacotado ou caminho explícito)."""
    if path is None:
        return _load_redacao_2025_cached()
    target = Path(path)
    file_size = target.stat().st_size
    if file_size > REDACAO_MAX_TOML_BYTES:
        raise ValueError(
            f"Tabela {target.name} excede o limite de {REDACAO_MAX_TOML_BYTES} bytes: "
            f"{file_size} bytes."
        )
    return _parse_redacao_toml_bytes(target.read_bytes(), target.name)


def _normalizar_nota_competencia(valor: Any, codigo: str) -> int:
    if not _is_strict_int(valor):
        raise ValueError(
            f"Nota inválida para {codigo}: esperado inteiro múltiplo de 40 em [0, 200], "
            f"recebeu {valor!r}."
        )
    if valor < 0 or valor > 200 or (valor % 40) != 0:
        raise ValueError(
            f"Nota fora do domínio INEP para {codigo}: {valor}. "
            "Valores permitidos: 0, 40, 80, 120, 160 ou 200."
        )
    return int(valor)


def _normalizar_competencias_input(
    competencias: Mapping[str, int] | Sequence[int],
) -> dict[CompetenciaCodigo, int]:
    expected_set = set(REDACAO_COMPETENCIAS_ORDEM)
    if isinstance(competencias, Mapping):
        normalized: dict[CompetenciaCodigo, int] = {}
        for raw_key, raw_val in competencias.items():
            if not isinstance(raw_key, str):
                raise ValueError(f"Chave de competência inválida: {raw_key!r}.")
            key = raw_key.strip().upper()
            if key not in expected_set:
                raise ValueError(
                    f"Chave de competência desconhecida: {raw_key!r}. "
                    f"Esperado: {list(REDACAO_COMPETENCIAS_ORDEM)}."
                )
            if key in normalized:
                raise ValueError(f"Chave de competência duplicada após normalização: {key!r}.")
            normalized[key] = _normalizar_nota_competencia(raw_val, key)
        missing = [c for c in REDACAO_COMPETENCIAS_ORDEM if c not in normalized]
        if missing:
            raise ValueError(f"Competências ausentes: {missing}.")
        return normalized

    if isinstance(competencias, (str, bytes, bytearray)):
        raise ValueError("competencias deve ser Mapping {'C1'..'C5': int} ou Sequence de 5 ints.")
    if not isinstance(competencias, Sequence):
        raise ValueError("competencias deve ser Mapping {'C1'..'C5': int} ou Sequence de 5 ints.")
    if len(competencias) != 5:
        raise ValueError(
            f"competencias em sequência deve ter exatamente 5 notas (C1-C5), "
            f"recebeu {len(competencias)}."
        )
    return {
        cod: _normalizar_nota_competencia(val, cod)
        for cod, val in zip(REDACAO_COMPETENCIAS_ORDEM, competencias, strict=True)
    }


def _classificar_faixa_redacao(nota_total: int) -> str:
    if nota_total < 500:
        return "<500"
    if nota_total < 600:
        return "500-600"
    if nota_total < 700:
        return "600-700"
    if nota_total < 800:
        return "700-800"
    return "800+"


def comparar_gargalos_redacao(
    competencias: Mapping[str, int] | Sequence[int],
    *,
    stats: RedacaoEstatisticas2025 | None = None,
) -> ComparativoGargaloRedacao:
    """Compara notas C1-C5 frente à média empírica da faixa de referência e ranqueia gargalos.

    Para notas em ``[0, 760]``, usa a média da próxima faixa; dentro de ``800+`` (``[800, 960]``),
    usa a média empírica da própria faixa ``800+``; para ``1000``, retorna ``teto_atingido=True``
    e ``gargalo_principal=None``.
    """
    scores = _normalizar_competencias_input(competencias)
    data = stats if stats is not None else load_redacao_2025_estatisticas()
    faixas_map = {item.faixa: item for item in data.gargalos_por_faixa}

    nota_total = sum(scores.values())
    faixa_atual = _classificar_faixa_redacao(nota_total)
    idx_atual = FAIXAS_REDACAO_ORDEM.index(faixa_atual)
    proxima_faixa = (
        FAIXAS_REDACAO_ORDEM[idx_atual + 1]
        if idx_atual + 1 < len(FAIXAS_REDACAO_ORDEM)
        else faixa_atual
    )
    teto_atingido = nota_total == 1000

    if faixa_atual not in faixas_map:
        raise ValueError(f"Faixa atual '{faixa_atual}' ausente em gargalos_por_faixa.")
    if proxima_faixa not in faixas_map:
        raise ValueError(f"Próxima faixa '{proxima_faixa}' ausente em gargalos_por_faixa.")

    row_atual = faixas_map[faixa_atual]
    row_ref = faixas_map[proxima_faixa]

    gaps: list[GapCompetenciaRedacao] = []
    for cod in REDACAO_COMPETENCIAS_ORDEM:
        nota = scores[cod]
        media_ref = row_ref.media_competencia(cod)
        gap_val = float(_quant2(Decimal(nota) - Decimal(str(media_ref))))
        comp_stats = data.competencias[cod]
        gaps.append(
            GapCompetenciaRedacao(
                codigo=cod,
                nota_simulada=nota,
                media_referencia=media_ref,
                gap_vs_referencia=gap_val,
                media_nacional=comp_stats.media,
                div_av1_av2_pct=comp_stats.div_av1_av2_pct,
                pct_200_nacional=comp_stats.pct_200,
                pct_0_nacional=comp_stats.pct_0,
            )
        )

    order_index = {cod: idx for idx, cod in enumerate(REDACAO_COMPETENCIAS_ORDEM)}
    ranking = sorted(
        gaps,
        key=lambda item: (item.gap_vs_referencia, item.nota_simulada, order_index[item.codigo]),
    )
    gargalo_principal = None if teto_atingido else ranking[0]

    return ComparativoGargaloRedacao(
        ano_referencia=data.meta.ano_referencia,
        nota_total=nota_total,
        faixa_atual=faixa_atual,
        proxima_faixa=proxima_faixa,
        teto_atingido=teto_atingido,
        gargalo_principal=gargalo_principal,
        gargalo_empirico_faixa_atual=row_atual.gargalo,
        competencias=gaps,
        ranking_gargalos=ranking,
    )


def obter_estatisticas_nota_zero(
    *,
    incluir_sem_problemas: bool = False,
    incluir_ausente: bool = False,
    stats: RedacaoEstatisticas2025 | None = None,
) -> list[RedacaoStatusNotaZero]:
    """Retorna causas reais de Nota Zero (ENEM 2025) ordenadas por percentual decrescente."""
    data = stats if stats is not None else load_redacao_2025_estatisticas()
    avaliadas_n = data.avaliadores.avaliadas_n

    rows: list[RedacaoStatusNotaZero] = []
    for codigo, st in data.status.items():
        if codigo == "1" and not incluir_sem_problemas:
            continue
        if codigo == "ausente" and not incluir_ausente:
            continue
        pct_avaliadas: float | None
        if codigo == "ausente" or avaliadas_n <= 0:
            pct_avaliadas = None
        else:
            pct_avaliadas = _round_dec4_float(
                (Decimal(st.n) * Decimal("100")) / Decimal(avaliadas_n)
            )
        rows.append(
            RedacaoStatusNotaZero(
                codigo=codigo,
                descricao=st.descricao,
                n=st.n,
                pct=st.pct,
                pct_sobre_avaliadas=pct_avaliadas,
            )
        )

    return sorted(rows, key=lambda item: (-item.pct, item.codigo))


__all__ = [
    "AVISO_LEGAL_REDACAO",
    "AVISO_LIMITE_LINTER",
    "FAIXAS_REDACAO_ORDEM",
    "REDACAO_COMPETENCIAS_ORDEM",
    "REDACAO_MAX_TOML_BYTES",
    "REDACAO_STATS_FILENAME",
    "ComparativoGargaloRedacao",
    "CompetenciaCodigo",
    "CompetenciaNivel",
    "CompetenciaResumo",
    "GapCompetenciaRedacao",
    "LinterEstruturalRedacao",
    "RedacaoAvaliadoresStats",
    "RedacaoCompetenciaStats",
    "RedacaoEnemInput",
    "RedacaoEnemResult",
    "RedacaoEstatisticas2025",
    "RedacaoGargaloFaixa",
    "RedacaoMeta2025",
    "RedacaoStatusNotaZero",
    "RedacaoStatusStats",
    "auditar_estrutura_redacao",
    "avaliar_rubrica_redacao_enem",
    "comparar_gargalos_redacao",
    "load_redacao_2025_estatisticas",
    "obter_estatisticas_nota_zero",
]
