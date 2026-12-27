"""Política estrutural zero-PII (LGPD-by-design) compartilhada em todos os módulos."""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator

FORBIDDEN_PII_KEYS: frozenset[str] = frozenset(
    {
        "cpf",
        "nis",
        "pis",
        "pasep",
        "nit",
        "nome",
        "nome_completo",
        "nome_estudante",
        "nome_aluno",
        "name",
        "full_name",
        "primeiro_nome",
        "sobrenome",
        "endereco",
        "address",
        "logradouro",
        "cep",
        "rg",
        "telefone",
        "celular",
        "phone",
        "email",
        "data_nascimento",
        "birth_date",
        "ctps",
        "titulo_eleitor",
        "titulo_eleitoral",
        "numero_inscricao_enem",
        "inscricao_enem",
        "numero_enem",
        "nu_inscricao",
        "nu_sequencial",
        "co_escola",
        "matricula",
        "numero_matricula",
        "ra",
        "registro_academico",
        "numero_tce",
        "numero_cie",
        "numero_dne",
        "id_jovem_codigo",
        "numero_cadunico",
        "codigo_familiar",
        "contrato_fies",
        "numero_contrato",
        "numero_protocolo",
        "cid",
        "cid10",
        "cid11",
        "laudo_numero",
        "conta_bancaria",
        "numero_conta",
        "agencia",
        "chave_pix",
        "pix",
        "mae",
        "nome_mae",
        "pai",
        "nome_pai",
        "senha",
        "token",
    }
)

_PII_VALUE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("CPF formatado", re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")),
    ("CPF numérico (11 dígitos)", re.compile(r"\b\d{11}\b")),
    ("NIS/PIS formatado", re.compile(r"\b\d{3}\.\d{5}\.\d{2}-\d\b")),
    ("Inscrição ENEM (12 dígitos)", re.compile(r"\b2\d{11}\b")),
    ("RG formatado", re.compile(r"\b\d{1,2}\.\d{3}\.\d{3}-[\dxX]\b")),
    ("e-mail", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    (
        "telefone/celular",
        re.compile(r"\b(?:\+?55\s?)?\(?\d{2}\)?\s?9?\d{4}-\d{4}\b"),
    ),
    (
        "código CID",
        re.compile(r"\bCID[-\s]?(?:10|11)?\s*:?\s*[A-Z]\d{2}(?:\.\d)?\b", re.IGNORECASE),
    ),
)


def validate_no_pii_text(value: str, field_name: str = "entrada") -> str:
    """Valida que uma string não contém padrões estruturados de PII."""
    for label, pattern in _PII_VALUE_PATTERNS:
        if pattern.search(value):
            raise ValueError(
                f"Possível dado pessoal ({label}) detectado no campo '{field_name}' "
                "e rejeitado pela política zero-PII. Nunca informe CPF, NIS, "
                "inscrição do ENEM, RG ou e-mail."
            )
    return value


def _scan_payload(value: Any, path: str = "entrada") -> None:
    if isinstance(value, str):
        validate_no_pii_text(value, field_name=path)
        return
    if isinstance(value, dict):
        for raw_key, item in value.items():
            normalized = str(raw_key).strip().lower()
            if normalized in FORBIDDEN_PII_KEYS:
                raise ValueError(
                    f"Campo de dado pessoal (PII) rejeitado pela política zero-PII: "
                    f"'{raw_key}'. Nunca informe CPF, NIS, inscrição do ENEM, nome, RG ou "
                    f"endereço."
                )
            _scan_payload(item, path=str(raw_key))
        return
    if isinstance(value, (list, tuple)):
        for idx, item in enumerate(value):
            _scan_payload(item, path=f"{path}[{idx}]")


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
        if isinstance(data, dict):
            _scan_payload(data)
        return data


__all__ = [
    "FORBIDDEN_PII_KEYS",
    "StrictZeroPIIModel",
    "validate_no_pii_text",
]
