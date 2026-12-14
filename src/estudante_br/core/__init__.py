"""Núcleo compartilhado: citações legais, monetário, zero-PII e parâmetros TOML."""

from __future__ import annotations

from estudante_br.core.citations import (
    AVISO_LEGAL,
    AVISO_LEGAL_ACESSO,
    AVISO_LEGAL_TRABALHO,
    ActionStep,
    CrossLink,
    LegalCitation,
    StatutoryDeadline,
)
from estudante_br.core.money import CENTAVOS, format_brl, quantize_brl
from estudante_br.core.params import (
    EstudanteParams,
    PasseLivreEstado,
    list_competencias,
    load_cotas_checklists,
    load_params,
    load_passe_livre_guia,
    teto_em_sm,
)
from estudante_br.core.snapshot import (
    SnapshotManifest,
    SnapshotUpdateResult,
    load_sisu_catalog,
    update_sisu_snapshot,
)
from estudante_br.core.zero_pii import (
    FORBIDDEN_PII_KEYS,
    StrictZeroPIIModel,
    validate_no_pii_text,
)

__all__ = [
    "AVISO_LEGAL",
    "AVISO_LEGAL_ACESSO",
    "AVISO_LEGAL_TRABALHO",
    "CENTAVOS",
    "FORBIDDEN_PII_KEYS",
    "ActionStep",
    "CrossLink",
    "EstudanteParams",
    "LegalCitation",
    "PasseLivreEstado",
    "SnapshotManifest",
    "SnapshotUpdateResult",
    "StatutoryDeadline",
    "StrictZeroPIIModel",
    "format_brl",
    "list_competencias",
    "load_cotas_checklists",
    "load_params",
    "load_passe_livre_guia",
    "load_sisu_catalog",
    "quantize_brl",
    "teto_em_sm",
    "update_sisu_snapshot",
    "validate_no_pii_text",
]
