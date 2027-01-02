"""Schema compacto do catálogo SISU, normalização de modalidades e manifesto SHA-256."""

from __future__ import annotations

import hashlib
import json
import unicodedata
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from estudante_br.core.zero_pii import PDA_PROUNI_FORBIDDEN_PII_KEYS

SCHEMA_VERSION = "1.0"

# Colunas de identificação / socioeconômico / respostas brutas proibidas em saídas ENEM e ProUni.
FORBIDDEN_PII_KEYS: frozenset[str] = frozenset(
    {
        "NU_INSCRICAO",
        "NU_SEQUENCIAL",
        "CO_ESCOLA",
        "NO_ESCOLA",
        "CO_MUNICIPIO_ESC",
        "NO_MUNICIPIO_ESC",
        "CO_UF_ESC",
        "SG_UF_ESC",
        "CO_MUNICIPIO_PROVA",
        "NO_MUNICIPIO_PROVA",
        "CO_UF_PROVA",
        "NU_IDADE",
        "TP_FAIXA_ETARIA",
        "TP_SEXO",
        "IN_TREINEIRO",
        "CPF",
        "NOME",
        "TX_RESPOSTAS_LC",
        "TX_RESPOSTAS_CH",
        "TX_RESPOSTAS_CN",
        "TX_RESPOSTAS_MT",
        *[f"Q{i:03d}" for i in range(1, 26)],
        *PDA_PROUNI_FORBIDDEN_PII_KEYS,
    }
)

# Chaves proibidas que indicam reprodução de enunciados ou alternativas (Zero-Copyright).
FORBIDDEN_COPYRIGHT_KEYS: frozenset[str] = frozenset(
    {
        "ENUNCIADO",
        "STEM",
        "ALTERNATIVAS",
        "ALTERNATIVAS_TEXTO",
        "ALTERNATIVA_A",
        "ALTERNATIVA_B",
        "ALTERNATIVA_C",
        "ALTERNATIVA_D",
        "ALTERNATIVA_E",
        "ALT_A",
        "ALT_B",
        "ALT_C",
        "ALT_D",
        "ALT_E",
        "TEXTO_BASE",
        "TEXTO_APOIO",
        "TEXTO_MOTIVADOR",
        "QUESTAO_TEXTO",
        "PROMPT",
        "BODY",
        "COMANDO",
        "DISTRATOR_TEXTO",
        "OPCOES_TEXTO",
    }
)


def assert_zero_pii(obj: Any, *, context: str = "payload") -> None:
    """Guarda de runtime que bloqueia recursivamente qualquer chave PII proibida."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            if str(key).upper() in FORBIDDEN_PII_KEYS:
                raise ValueError(f"Violação Zero-PII em {context}: chave proibida {key!r}.")
            assert_zero_pii(value, context=context)
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            assert_zero_pii(item, context=context)


def assert_zero_copyright(obj: Any, *, context: str = "payload") -> None:
    """Guarda de runtime que bloqueia recursivamente chaves de enunciado/alternativas textuais."""
    if isinstance(obj, dict):
        for key, value in obj.items():
            if str(key).upper() in FORBIDDEN_COPYRIGHT_KEYS:
                raise ValueError(f"Violação Zero-Copyright em {context}: chave proibida {key!r}.")
            assert_zero_copyright(value, context=context)
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            assert_zero_copyright(item, context=context)


_KNOWN_FEDERAL_MODS: frozenset[str] = frozenset(
    {
        "AC",
        "B",
        "V",
        "LB_EP",
        "LB_PCD",
        "LB_Q",
        "LB_PPI",
        "LB_PP",
        "LB_I",
        "LI_EP",
        "LI_PCD",
        "LI_Q",
        "LI_PPI",
        "LI_PP",
        "LI_I",
    }
)


def fold_text(value: str) -> str:
    """Remove acentos e normaliza espaços/caixa alta para chaves de comparação."""
    cleaned = " ".join(value.strip().upper().split())
    nfkd = unicodedata.normalize("NFKD", cleaned)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def normalize_modality_code(
    tp_mod: str = "",
    tp_cota: str = "",
    bonus_perc: float = 0.0,
    no_concorrencia: str = "",
) -> str:
    """Normaliza código de modalidade do XLSX do MEC ou da sisu-api para código canônico."""
    mod = tp_mod.strip().upper()
    cota = tp_cota.strip().upper()
    desc = fold_text(no_concorrencia)

    if cota in _KNOWN_FEDERAL_MODS:
        return cota
    if mod in _KNOWN_FEDERAL_MODS:
        return mod
    if mod in {"A", "AC"} or cota == "A" or "AMPLA CONCORRENCIA" in desc:
        return "AC"
    if mod == "B" or bonus_perc > 0.0:
        return "B"

    # Mapeamento da API JSON (sisu-api): tp_mod_concorrencia="L", tp_cota="PPI"|"Q"|"PCD"|"EP"|""
    # combinados com descrição textual ou tp_salario_minimo.
    if mod == "L" or "LEI N" in desc or "ESCOLA PUBLICA" in desc or "ESCOLAS PUBLICAS" in desc:
        is_lb = (
            "1 SALARIO MINIMO" in desc
            or "IGUAL OU INFERIOR A 1 SALARIO" in desc
            or ("RENDA FAMILIAR BRUTA PER CAPITA" in desc and "INDEPENDENTEMENTE" not in desc)
        )
        prefix = "LB" if is_lb else "LI"
        if cota in {"PPI", "PP", "I", "Q", "PCD", "EP"}:
            return f"{prefix}_{cota}"
        if "PRETOS, PARDOS E INDIGENAS" in desc or "PRETOS, PARDOS OU INDIGENAS" in desc:
            return f"{prefix}_PPI"
        if "QUILOMBOLA" in desc:
            return f"{prefix}_Q"
        if "DEFICIENCIA" in desc:
            return f"{prefix}_PCD"
        return f"{prefix}_EP"

    if mod == "V" or cota == "V":
        return "V"

    return cota or mod or "V"


def parse_pt_float(raw: Any) -> float:
    """Converte células numéricas ou strings '.00' / '654,32' em float."""
    if raw is None:
        return 0.0
    if isinstance(raw, (int, float)):
        return float(raw)
    text = str(raw).strip()
    if not text or text == "-":
        return 0.0
    if text.startswith("."):
        text = f"0{text}"
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return 0.0


def parse_int(raw: Any) -> int:
    """Converte célula numérica ou string em inteiro (0 se vazio)."""
    if raw is None:
        return 0
    if isinstance(raw, bool):
        return int(raw)
    if isinstance(raw, (int, float)):
        return int(raw)
    text = str(raw).strip()
    if not text or text == "-":
        return 0
    return round(parse_pt_float(text))


def compute_sha256(path: Path) -> str:
    """Calcula SHA-256 hexadecimal de um arquivo."""
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_manifest(catalog_path: Path, catalog: dict[str, Any]) -> dict[str, Any]:
    """Constrói o manifesto SHA-256 e metadados de contagem para um catálogo compilado."""
    tables = catalog.get("tables", {})
    manifest: dict[str, Any] = {
        "schema_version": str(catalog.get("schema_version", SCHEMA_VERSION)),
        "generated_at": str(
            catalog.get("generated_at", datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"))
        ),
        "filename": catalog_path.name,
        "sha256": compute_sha256(catalog_path),
        "size_bytes": catalog_path.stat().st_size,
        "total_ofertas": len(catalog.get("ofertas", [])),
        "total_ies": len(tables.get("ies_sigla", [])),
        "total_ufs": len(tables.get("ufs", [])),
        "edicoes_oferta": list(catalog.get("edicoes_oferta", [])),
        "edicoes_corte": list(catalog.get("edicoes_corte", [])),
        "fonte": str(catalog.get("fonte", "")),
    }
    if "qualidade_ies" in catalog:
        manifest["qualidade_ies_cobertas"] = len(catalog["qualidade_ies"])
    if "qualidade_cursos" in catalog:
        manifest["qualidade_cursos_cobertos"] = len(catalog["qualidade_cursos"])
    if "ies_docs" in catalog:
        manifest["ies_docs_cobertas"] = len(catalog["ies_docs"])
    return manifest


def write_manifest(manifest_path: Path, manifest: dict[str, Any]) -> None:
    """Grava manifesto JSON formatado com UTF-8 e fim de linha LF puro."""
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


__all__ = [
    "FORBIDDEN_COPYRIGHT_KEYS",
    "FORBIDDEN_PII_KEYS",
    "SCHEMA_VERSION",
    "assert_zero_copyright",
    "assert_zero_pii",
    "build_manifest",
    "compute_sha256",
    "fold_text",
    "normalize_modality_code",
    "parse_int",
    "parse_pt_float",
    "write_manifest",
]
