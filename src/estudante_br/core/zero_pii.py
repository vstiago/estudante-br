"""Política estrutural Zero-PII delegada a ``ecobr_core.zero_pii`` (``EDUCACAO_PII_PACK``)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ecobr_core.zero_pii import (
    BASE_ZERO_PII_POLICY,
    EDUCACAO_PII_PACK,
)
from ecobr_core.zero_pii import (
    detect_pii_in_string as _detect_pii_in_string,
)
from ecobr_core.zero_pii import (
    scan_payload_zero_pii as _scan_payload_zero_pii,
)
from pydantic import BaseModel, ConfigDict, model_validator

ESTUDANTE_ZERO_PII_POLICY = EDUCACAO_PII_PACK.merge(BASE_ZERO_PII_POLICY).extend(
    key_error_hint=EDUCACAO_PII_PACK.key_error_hint
)
FORBIDDEN_PII_KEYS: frozenset[str] = ESTUDANTE_ZERO_PII_POLICY.prohibited_keys


def detect_pii_in_string(value: str) -> str | None:
    """Detecta padrões estruturados de PII educacional ou geral na string."""
    return _detect_pii_in_string(value, policy=ESTUDANTE_ZERO_PII_POLICY)


def validate_no_pii_text(value: str, field_name: str = "entrada") -> str:
    """Valida que uma string não contém padrões estruturados de PII."""
    reason = detect_pii_in_string(value)
    if reason is not None:
        raise ValueError(
            f"Possível dado pessoal ({reason}) detectado no campo '{field_name}' "
            "e rejeitado pela política zero-PII. Nunca informe CPF, NIS, "
            "inscrição do ENEM, RG ou e-mail."
        )
    return value


def scan_payload_zero_pii(value: Any, path: str = "entrada") -> None:
    """Valida recursivamente ausência de chaves ou padrões de PII educacional."""
    _scan_payload_zero_pii(value, policy=ESTUDANTE_ZERO_PII_POLICY, path=path)


class StrictZeroPIIModel(BaseModel):
    """Base estrita que proíbe campos extras, chaves PII e padrões de PII em strings."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
        validate_default=True,
    )

    @model_validator(mode="before")
    @classmethod
    def _reject_pii(cls, data: Any) -> Any:
        if isinstance(data, BaseModel):
            scan_payload_zero_pii(data.model_dump())
        elif isinstance(data, Mapping):
            scan_payload_zero_pii(data)
        return data


__all__ = [
    "ESTUDANTE_ZERO_PII_POLICY",
    "FORBIDDEN_PII_KEYS",
    "StrictZeroPIIModel",
    "detect_pii_in_string",
    "scan_payload_zero_pii",
    "validate_no_pii_text",
]
