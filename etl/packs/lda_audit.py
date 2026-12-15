"""Matriz de auditoria LDA (Lei 9.610/1998) e licenciamento para pacotes opt-in."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


@dataclass(frozen=True)
class LdaSourceAudit:
    """Registro de conformidade legal/técnica para uma fonte de questões."""

    source_id: str
    repository_or_origin: str
    declared_license: str
    status: Literal["core_safe", "opt_in_external", "blocked"]
    allows_core_bundle: bool
    allows_external_opt_in: bool
    copyright_risk_notes: str
    technical_filter_rule: str


LDA_AUDIT_MATRIX: tuple[LdaSourceAudit, ...] = (
    LdaSourceAudit(
        source_id="demo-calibracao-mit",
        repository_or_origin="estudante-br://estudo/demo-mit-v1",
        declared_license="MIT",
        status="core_safe",
        allows_core_bundle=True,
        allows_external_opt_in=True,
        copyright_risk_notes=(
            "12 questões autorais inéditas do projeto estudante-br; zero textos, "
            "tirinhas ou fotografias de terceiros sob a Lei nº 9.610/1998."
        ),
        technical_filter_rule="Pacote de calibração embutido em web/data/ sob licença MIT.",
    ),
    LdaSourceAudit(
        source_id="maritaca-ai/enem",
        repository_or_origin="https://huggingface.co/datasets/maritaca-ai/enem",
        declared_license="Apache-2.0",
        status="opt_in_external",
        allows_core_bundle=False,
        allows_external_opt_in=True,
        copyright_risk_notes=(
            "Metadados e enunciados do ENEM podem conter trechos literários/jornalísticos de "
            "terceiros protegidos pela Lei nº 9.610/1998; manter fora do repo e do wheel PyPI."
        ),
        technical_filter_rule=(
            "Prioriza audiodescrições do Caderno Laranja INEP (alt_text WCAG) em vez de "
            "redistribuir JPGs de terceiros; exige copyright_notice e official_caderno_url."
        ),
    ),
    LdaSourceAudit(
        source_id="HenriqueGodoy/Alvorada-bench",
        repository_or_origin="https://huggingface.co/datasets/HenriqueGodoy/Alvorada-bench",
        declared_license="MIT",
        status="opt_in_external",
        allows_core_bundle=False,
        allows_external_opt_in=True,
        copyright_risk_notes=(
            "Dataset compilado sob MIT contendo provas brasileiras; textos de apoio de terceiros "
            "podem manter direitos autorais individuais -> apenas compilação opt-in externa."
        ),
        technical_filter_rule=(
            "Remove os ~8,9% de itens dependentes de imagem ausente ou fórmulas corrompidas "
            "(U+FFFD / placeholders quebrados) antes de gerar .estudante-pack.json.gz."
        ),
    ),
    LdaSourceAudit(
        source_id="Tropic-AI/BLUEX-v2",
        repository_or_origin="https://huggingface.co/datasets/Tropic-AI/BLUEX-v2",
        declared_license="CC-BY-4.0",
        status="opt_in_external",
        allows_core_bundle=False,
        allows_external_opt_in=True,
        copyright_risk_notes=(
            "Questões discursivas FUVEST/UNICAMP 2ª fase com rubricas sob CC BY 4.0; manter "
            "em pacotes opt-in externos com atribuição explícita por questão."
        ),
        technical_filter_rule=(
            "Exporta como question_kind='discursiva_rubrica' com rubric_criteria estruturado "
            "para autoavaliação determinística sem LLM."
        ),
    ),
    LdaSourceAudit(
        source_id="encceja-inep",
        repository_or_origin="https://www.gov.br/inep/pt-br/areas-de-atuacao/avaliacao-e-exames-educacionais/encceja/provas-e-gabaritos",
        declared_license="Public-Domain-BR",
        status="opt_in_external",
        allows_core_bundle=False,
        allows_external_opt_in=True,
        copyright_risk_notes=(
            "Cadernos oficiais do INEP (Fundamental/Médio); eventuais poemas/charges citados "
            "exigem cautela de redistribuição e referência ao caderno oficial."
        ),
        technical_filter_rule=(
            "Descarta itens sem gabarito oficial ou com dependência gráfica sem alt_text >= 20."
        ),
    ),
    LdaSourceAudit(
        source_id="vestibulinhos-etec-if",
        repository_or_origin="Editais públicos Centro Paula Souza (ETEC-SP) e Rede Federal (IFs)",
        declared_license="Public-Domain-BR",
        status="opt_in_external",
        allows_core_bundle=False,
        allows_external_opt_in=True,
        copyright_risk_notes=(
            "Provas abertas de seleção técnica estadual/federal; textos de terceiros citados "
            "são referenciados por source_reference sem redistribuição de mídia proprietária."
        ),
        technical_filter_rule="Aceita apenas itens com >= 4 alternativas válidas e Zero-PII.",
    ),
    LdaSourceAudit(
        source_id="yunger7/enem-api",
        repository_or_origin="https://github.com/yunger7/enem-api",
        declared_license="GPL-2.0",
        status="blocked",
        allows_core_bundle=False,
        allows_external_opt_in=False,
        copyright_risk_notes=(
            "BLOQUEADO: licença GPL-2.0 incompatível com núcleo MIT e redistribuição direta de "
            "imagens digitalizadas de provas contendo obras de terceiros."
        ),
        technical_filter_rule="Rejeitado automaticamente pelo validador BLOCKED_SOURCE_PATTERNS.",
    ),
    LdaSourceAudit(
        source_id="portuguese-benchmark-datasets/bluex",
        repository_or_origin="https://huggingface.co/datasets/portuguese-benchmark-datasets/bluex",
        declared_license="Unknown",
        status="blocked",
        allows_core_bundle=False,
        allows_external_opt_in=False,
        copyright_risk_notes=(
            "BLOQUEADO: BLUEX v1 sem licença explícita declarada; substituído por "
            "Tropic-AI/BLUEX-v2 (CC BY 4.0) em pipelines opt-in."
        ),
        technical_filter_rule="Rejeitado automaticamente pelo validador BLOCKED_SOURCE_PATTERNS.",
    ),
)


def audit_matrix_as_dicts() -> list[dict[str, object]]:
    """Serializa a matriz LDA para CLI, documentação e testes."""
    return [
        {
            "source_id": item.source_id,
            "repository_or_origin": item.repository_or_origin,
            "declared_license": item.declared_license,
            "status": item.status,
            "allows_core_bundle": item.allows_core_bundle,
            "allows_external_opt_in": item.allows_external_opt_in,
            "copyright_risk_notes": item.copyright_risk_notes,
            "technical_filter_rule": item.technical_filter_rule,
        }
        for item in LDA_AUDIT_MATRIX
    ]


__all__ = ["LDA_AUDIT_MATRIX", "LdaSourceAudit", "audit_matrix_as_dicts"]
