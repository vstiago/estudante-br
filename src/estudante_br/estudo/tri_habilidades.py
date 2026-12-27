"""GPS de Habilidades (H1-H30), Curva de Fadiga e Comparativo Inglês vs. Espanhol.

Implementação em Python 3.12 puro (apenas stdlib + ``pydantic``), consumindo o
artefato compacto Zero-PII/Zero-Copyright ``enem-habilidades.json.gz`` empacotado
em ``estudante_br.data.catalogs``.
"""

from __future__ import annotations

import gzip
import json
import math
from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any, Literal, TypeGuard, cast

from pydantic import Field

from estudante_br.core.zero_pii import StrictZeroPIIModel

AreaGpsCode = Literal["LC", "CH", "CN", "MT"]

VALID_GPS_AREAS: tuple[AreaGpsCode, ...] = ("LC", "CH", "CN", "MT")
FAIXAS_NOTA_GPS: tuple[str, ...] = ("<500", "500-600", "600-700", "700-800", "800+")
BLOCOS_FADIGA_ORDEM: tuple[str, ...] = ("1-15", "16-30", "31-45")
MIN_GROUP_N_DEFAULT: int = 10
LIMITE_HABILIDADES_DEFAULT: int = 10
LIMITE_HABILIDADES_MAX: int = 30

NOTA_METODOLOGICA_LINGUA: str = (
    "Diferenças de nota e acerto entre Inglês e Espanhol refletem viés de "
    "autosseleção (perfil socioeconômico e escolar), e não vantagem causal da "
    "língua na escala TRI."
)

_HABILIDADES_CATALOG_FILENAME = "enem-habilidades.json.gz"
_VALID_AREAS_SET: frozenset[str] = frozenset(VALID_GPS_AREAS)
_AREA_ORDER: dict[str, int] = {code: idx for idx, code in enumerate(VALID_GPS_AREAS)}
_BLOCO_ORDER: dict[str, int] = {bloco: idx for idx, bloco in enumerate(BLOCOS_FADIGA_ORDEM)}
_LANG_ORDER: dict[str, int] = {"Inglês": 0, "Espanhol": 1}
_TWO_DEC = Decimal("0.01")


def _is_strict_int(val: Any) -> TypeGuard[int]:
    return isinstance(val, int) and not isinstance(val, bool)


def _is_strict_finite_number(val: Any) -> TypeGuard[int | float]:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return False
    return math.isfinite(float(val))


def _round_half_up_2(val: float) -> float:
    out = float(Decimal(f"{val:.12f}").quantize(_TWO_DEC, rounding=ROUND_HALF_UP))
    return 0.0 if out == 0.0 else out


def _validate_area(area: Any) -> AreaGpsCode:
    if not isinstance(area, str):
        raise ValueError(f"Área inválida: {area!r}. Use LC, CH, CN ou MT.")
    code = area.strip().upper()
    if code not in _VALID_AREAS_SET:
        raise ValueError(f"Área inválida: {area!r}. Use LC, CH, CN ou MT.")
    return cast(AreaGpsCode, code)


def _validate_nota(nota: Any, label: str) -> float:
    if not _is_strict_finite_number(nota):
        raise ValueError(f"{label} deve ser número finito entre 0 e 1000 (recebido: {nota!r}).")
    num = float(nota)
    if num < 0.0 or num > 1000.0:
        raise ValueError(f"{label} fora do intervalo permitido [0, 1000]: {num}.")
    return num


def _validate_limite(limite: Any) -> int:
    if not _is_strict_int(limite) or limite < 1 or limite > LIMITE_HABILIDADES_MAX:
        raise ValueError(
            f"limite deve ser inteiro entre 1 e {LIMITE_HABILIDADES_MAX} (recebido: {limite!r})."
        )
    return int(limite)


def _resolve_min_group_n(payload: Mapping[str, Any]) -> int:
    raw = payload.get("min_group_n", MIN_GROUP_N_DEFAULT)
    if not _is_strict_int(raw) or raw < MIN_GROUP_N_DEFAULT:
        raise ValueError(
            f"min_group_n inválido no catálogo de habilidades: {raw!r} "
            f"(mínimo {MIN_GROUP_N_DEFAULT})."
        )
    return int(raw)


def _parse_anos(payload: Mapping[str, Any]) -> list[int]:
    raw_anos = payload.get("anos", [])
    if not isinstance(raw_anos, list):
        raise ValueError("Campo 'anos' inválido no catálogo de habilidades: esperado lista.")
    out: list[int] = []
    for item in raw_anos:
        if not _is_strict_int(item):
            raise ValueError(f"Ano inválido no catálogo de habilidades: {item!r}.")
        out.append(int(item))
    return sorted(out)


def _extract_taxa_faixa(raw: Any, context: str) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, Mapping):
        if raw.get("suppressed") is True:
            return None
        raise ValueError(f"Célula de taxa de acerto inválida em {context}: {raw!r}.")
    if not _is_strict_finite_number(raw):
        raise ValueError(f"Taxa de acerto inválida em {context}: {raw!r}.")
    num = float(raw)
    if num < 0.0 or num > 100.0:
        raise ValueError(f"Taxa de acerto fora de [0, 100] em {context}: {num}.")
    return _round_half_up_2(num)


def _extract_optional_finite(raw: Any, context: str) -> float | None:
    if raw is None:
        return None
    if not _is_strict_finite_number(raw):
        raise ValueError(f"Valor numérico inválido em {context}: {raw!r}.")
    return float(raw)


def classificar_faixa_nota_enem(nota: float) -> str:
    """Mapeia uma nota ENEM (0–1000) para uma das 5 faixas empíricas."""
    val = _validate_nota(nota, "nota")
    if val < 500.0:
        return "<500"
    if val < 600.0:
        return "500-600"
    if val < 700.0:
        return "600-700"
    if val < 800.0:
        return "700-800"
    return "800+"


@lru_cache(maxsize=1)
def _load_enem_habilidades_cached() -> dict[str, Any]:
    resource = resources.files("estudante_br.data.catalogs").joinpath(
        _HABILIDADES_CATALOG_FILENAME
    )
    raw = gzip.decompress(resource.read_bytes())
    payload = json.loads(raw.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(
            f"Catálogo {_HABILIDADES_CATALOG_FILENAME} inválido: esperado objeto JSON."
        )
    return payload


def load_enem_habilidades(path: Path | None = None) -> dict[str, Any]:
    """Carrega ``enem-habilidades.json.gz`` empacotado (ou de ``path`` explícito)."""
    if path is None:
        return _load_enem_habilidades_cached()
    raw = gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()
    payload = json.loads(raw.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Catálogo de habilidades inválido em {path}: esperado objeto JSON.")
    return payload


class HabilidadeDegrauItem(StrictZeroPIIModel):
    """Degrau condicional de acerto de uma habilidade (H1-H30) entre duas faixas."""

    co_habilidade: int = Field(ge=1, le=30)
    habilidade: str
    area: AreaGpsCode
    frequencia_total: int = Field(ge=0)
    frequencia_por_ano: dict[str, int]
    a_medio: float | None = None
    b_medio: float | None = None
    c_medio: float | None = None
    taxa_atual: float = Field(ge=0.0, le=100.0)
    taxa_alvo: float = Field(ge=0.0, le=100.0)
    delta_pp: float


class DiagnosticoHabilidadesResult(StrictZeroPIIModel):
    """Resultado do GPS de Habilidades (H1-H30) entre faixa atual e faixa alvo."""

    area: AreaGpsCode
    nota_atual: float = Field(ge=0.0, le=1000.0)
    nota_alvo: float = Field(ge=0.0, le=1000.0)
    faixa_atual: str
    faixa_alvo: str
    faixa_alvo_ajustada: bool = False
    aviso_faixa: str | None = None
    anos: list[int]
    limite: int = Field(ge=1, le=LIMITE_HABILIDADES_MAX)
    total_avaliadas: int = Field(ge=0)
    habilidades_suprimidas: int = Field(ge=0)
    habilidades: list[HabilidadeDegrauItem]


class BlocoFadigaItem(StrictZeroPIIModel):
    """Taxa de resposta em branco e dupla marcação por terço da prova."""

    bloco: str
    n: int | None = None
    pct_branco: float | None = None
    pct_dupla: float | None = None
    suppressed: bool = False


class ComparativoLinguaItem(StrictZeroPIIModel):
    """Estatísticas agregadas de LC para Inglês ou Espanhol em uma edição."""

    tp_lingua: str | None = None
    n: int | None = None
    media_nota_lc: float | None = None
    p50_nota_lc: float | None = None
    p90_nota_lc: float | None = None
    media_acertos: float | None = None
    param_b_medio_lingua: float | None = None
    suppressed: bool = False


class EstrategiaProvaResult(StrictZeroPIIModel):
    """Curva de fadiga por posição e comparativo Inglês vs. Espanhol (LC)."""

    anos: list[int]
    min_group_n: int = Field(ge=MIN_GROUP_N_DEFAULT)
    fadiga_por_ano: dict[str, dict[str, list[BlocoFadigaItem]]]
    nota_metodologica: str
    comparativo_lingua_lc: dict[str, dict[str, ComparativoLinguaItem]]


def diagnosticar_habilidades_enem(
    area: str,
    nota_atual: float,
    nota_alvo: float,
    *,
    limite: int = LIMITE_HABILIDADES_DEFAULT,
    data: Mapping[str, Any] | None = None,
) -> DiagnosticoHabilidadesResult:
    """Identifica as habilidades H1-H30 com maior salto condicional de acerto.

    Ordena por ``delta_pp`` decrescente, desempate por ``frequencia_total``
    decrescente e ``co_habilidade`` crescente.
    """
    area_code = _validate_area(area)
    n_atual = _validate_nota(nota_atual, "nota_atual")
    n_alvo = _validate_nota(nota_alvo, "nota_alvo")
    if n_alvo <= n_atual:
        raise ValueError("nota_alvo deve ser estritamente maior que nota_atual.")
    lim = _validate_limite(limite)

    payload: Mapping[str, Any] = load_enem_habilidades() if data is None else data
    if not isinstance(payload, Mapping):
        raise ValueError("Catálogo de habilidades inválido: esperado mapeamento JSON.")
    _resolve_min_group_n(payload)
    anos = _parse_anos(payload)

    raw_hab = payload.get("habilidades")
    if not isinstance(raw_hab, list):
        raise ValueError("Campo 'habilidades' ausente ou inválido no catálogo.")

    faixa_atual = classificar_faixa_nota_enem(n_atual)
    faixa_alvo = classificar_faixa_nota_enem(n_alvo)
    faixa_alvo_ajustada = False
    aviso_faixa: str | None = None

    if faixa_atual == faixa_alvo:
        idx_atual = FAIXAS_NOTA_GPS.index(faixa_atual)
        if idx_atual >= len(FAIXAS_NOTA_GPS) - 1:
            raise ValueError(
                "Ambas as notas já estão na faixa máxima (800+). "
                "Informe uma nota atual abaixo de 800 para diagnosticar o próximo degrau."
            )
        faixa_alvo = FAIXAS_NOTA_GPS[idx_atual + 1]
        faixa_alvo_ajustada = True
        aviso_faixa = (
            f"Nota atual e nota-alvo pertencem à faixa {faixa_atual}; "
            f"exibindo o salto para o próximo degrau ({faixa_alvo})."
        )

    avaliadas: list[HabilidadeDegrauItem] = []
    suprimidas = 0

    for idx, entry in enumerate(raw_hab):
        ctx = f"habilidades[{idx}]"
        if not isinstance(entry, Mapping):
            raise ValueError(f"Entrada inválida em {ctx}: esperado objeto.")
        entry_area = entry.get("area")
        if not isinstance(entry_area, str) or entry_area.strip().upper() not in _VALID_AREAS_SET:
            raise ValueError(f"Área inválida em {ctx}: {entry_area!r}.")
        if entry_area.strip().upper() != area_code:
            continue

        co_hab = entry.get("co_habilidade")
        if not _is_strict_int(co_hab) or co_hab < 1 or co_hab > 30:
            raise ValueError(f"co_habilidade inválido em {ctx}: {co_hab!r}.")

        taxas = entry.get("taxa_acerto_por_faixa")
        if not isinstance(taxas, Mapping):
            raise ValueError(f"Campo 'taxa_acerto_por_faixa' inválido em {ctx}.")

        taxa_atual = _extract_taxa_faixa(taxas.get(faixa_atual), f"{ctx}.{faixa_atual}")
        taxa_alvo = _extract_taxa_faixa(taxas.get(faixa_alvo), f"{ctx}.{faixa_alvo}")
        if taxa_atual is None or taxa_alvo is None:
            suprimidas += 1
            continue

        freq_total = entry.get("frequencia_total", 0)
        if not _is_strict_int(freq_total) or freq_total < 0:
            raise ValueError(f"frequencia_total inválido em {ctx}: {freq_total!r}.")

        raw_freq_ano = entry.get("frequencia_por_ano", {})
        if not isinstance(raw_freq_ano, Mapping):
            raise ValueError(f"frequencia_por_ano inválido em {ctx}.")
        freq_por_ano: dict[str, int] = {}
        for yr_k in sorted(raw_freq_ano.keys(), key=str):
            yr_val = raw_freq_ano[yr_k]
            if not _is_strict_int(yr_val) or yr_val < 0:
                raise ValueError(f"frequencia_por_ano[{yr_k!r}] inválido em {ctx}: {yr_val!r}.")
            freq_por_ano[str(yr_k)] = int(yr_val)

        delta_pp = _round_half_up_2(taxa_alvo - taxa_atual)
        avaliadas.append(
            HabilidadeDegrauItem(
                co_habilidade=int(co_hab),
                habilidade=f"H{int(co_hab)}",
                area=area_code,
                frequencia_total=int(freq_total),
                frequencia_por_ano=freq_por_ano,
                a_medio=_extract_optional_finite(entry.get("a_medio"), f"{ctx}.a_medio"),
                b_medio=_extract_optional_finite(entry.get("b_medio"), f"{ctx}.b_medio"),
                c_medio=_extract_optional_finite(entry.get("c_medio"), f"{ctx}.c_medio"),
                taxa_atual=taxa_atual,
                taxa_alvo=taxa_alvo,
                delta_pp=delta_pp,
            )
        )

    avaliadas.sort(key=lambda item: (-item.delta_pp, -item.frequencia_total, item.co_habilidade))

    return DiagnosticoHabilidadesResult(
        area=area_code,
        nota_atual=n_atual,
        nota_alvo=n_alvo,
        faixa_atual=faixa_atual,
        faixa_alvo=faixa_alvo,
        faixa_alvo_ajustada=faixa_alvo_ajustada,
        aviso_faixa=aviso_faixa,
        anos=anos,
        limite=lim,
        total_avaliadas=len(avaliadas),
        habilidades_suprimidas=suprimidas,
        habilidades=avaliadas[:lim],
    )


def obter_estrategia_prova(
    *,
    data: Mapping[str, Any] | None = None,
) -> EstrategiaProvaResult:
    """Retorna curva de fadiga por bloco/área e comparativo Inglês vs. Espanhol (LC)."""
    payload: Mapping[str, Any] = load_enem_habilidades() if data is None else data
    if not isinstance(payload, Mapping):
        raise ValueError("Catálogo de habilidades inválido: esperado mapeamento JSON.")

    min_n = _resolve_min_group_n(payload)
    anos = _parse_anos(payload)

    raw_fadiga = payload.get("fadiga_por_ano")
    if not isinstance(raw_fadiga, Mapping):
        raise ValueError("Campo 'fadiga_por_ano' ausente ou inválido no catálogo.")

    fadiga_out: dict[str, dict[str, list[BlocoFadigaItem]]] = {}
    for yr_key in sorted(raw_fadiga.keys(), key=str):
        areas_map = raw_fadiga[yr_key]
        if not isinstance(areas_map, Mapping):
            raise ValueError(f"fadiga_por_ano[{yr_key!r}] inválido: esperado objeto.")
        yr_areas: dict[str, list[BlocoFadigaItem]] = {}
        sorted_area_keys = sorted(
            areas_map.keys(),
            key=lambda k: (_AREA_ORDER.get(str(k).upper(), 99), str(k)),
        )
        for a_key in sorted_area_keys:
            blocks = areas_map[a_key]
            if not isinstance(blocks, list):
                raise ValueError(f"fadiga_por_ano.{yr_key}.{a_key} inválido: esperado lista.")
            parsed_blocks: list[BlocoFadigaItem] = []
            for idx, blk in enumerate(blocks):
                b_ctx = f"fadiga_por_ano.{yr_key}.{a_key}[{idx}]"
                if not isinstance(blk, Mapping):
                    raise ValueError(f"Bloco inválido em {b_ctx}.")
                bloco_name = blk.get("bloco")
                if not isinstance(bloco_name, str) or not bloco_name.strip():
                    raise ValueError(f"Campo 'bloco' inválido em {b_ctx}: {bloco_name!r}.")
                raw_n = blk.get("n")
                is_sup = (
                    blk.get("suppressed") is True
                    or raw_n is None
                    or (_is_strict_int(raw_n) and 0 < raw_n < min_n)
                )
                if is_sup:
                    parsed_blocks.append(
                        BlocoFadigaItem(
                            bloco=bloco_name.strip(),
                            n=None,
                            pct_branco=None,
                            pct_dupla=None,
                            suppressed=True,
                        )
                    )
                    continue
                if not _is_strict_int(raw_n) or raw_n < 0:
                    raise ValueError(f"Contagem 'n' inválida em {b_ctx}: {raw_n!r}.")
                pct_branco = _extract_optional_finite(blk.get("pct_branco"), f"{b_ctx}.pct_branco")
                pct_dupla = _extract_optional_finite(blk.get("pct_dupla"), f"{b_ctx}.pct_dupla")
                if pct_branco is not None and (pct_branco < 0.0 or pct_branco > 100.0):
                    raise ValueError(f"pct_branco fora de [0, 100] em {b_ctx}: {pct_branco}.")
                if pct_dupla is not None and (pct_dupla < 0.0 or pct_dupla > 100.0):
                    raise ValueError(f"pct_dupla fora de [0, 100] em {b_ctx}: {pct_dupla}.")
                parsed_blocks.append(
                    BlocoFadigaItem(
                        bloco=bloco_name.strip(),
                        n=int(raw_n),
                        pct_branco=pct_branco,
                        pct_dupla=pct_dupla,
                        suppressed=False,
                    )
                )
            parsed_blocks.sort(key=lambda item: (_BLOCO_ORDER.get(item.bloco, 99), item.bloco))
            yr_areas[str(a_key).upper()] = parsed_blocks
        fadiga_out[str(yr_key)] = yr_areas

    raw_comp = payload.get("comparativo_lingua_lc")
    if not isinstance(raw_comp, Mapping):
        raise ValueError("Campo 'comparativo_lingua_lc' ausente ou inválido no catálogo.")
    raw_nota = raw_comp.get("nota_metodologica")
    nota_metodologica = (
        raw_nota.strip()
        if isinstance(raw_nota, str) and raw_nota.strip()
        else NOTA_METODOLOGICA_LINGUA
    )
    if "autosseleção" not in nota_metodologica.lower():
        nota_metodologica = f"{nota_metodologica} {NOTA_METODOLOGICA_LINGUA}"

    raw_por_ano = raw_comp.get("por_ano")
    if not isinstance(raw_por_ano, Mapping):
        raise ValueError("Campo 'comparativo_lingua_lc.por_ano' ausente ou inválido no catálogo.")

    comp_out: dict[str, dict[str, ComparativoLinguaItem]] = {}
    for yr_key in sorted(raw_por_ano.keys(), key=str):
        langs = raw_por_ano[yr_key]
        if not isinstance(langs, Mapping):
            raise ValueError(f"comparativo_lingua_lc.por_ano[{yr_key!r}] inválido.")
        yr_langs: dict[str, ComparativoLinguaItem] = {}
        sorted_lang_keys = sorted(
            langs.keys(),
            key=lambda k: (_LANG_ORDER.get(str(k), 99), str(k)),
        )
        for lang_name in sorted_lang_keys:
            entry = langs[lang_name]
            l_ctx = f"comparativo_lingua_lc.por_ano.{yr_key}.{lang_name}"
            if not isinstance(entry, Mapping):
                raise ValueError(f"Entrada inválida em {l_ctx}.")
            raw_n = entry.get("n")
            is_sup = (
                entry.get("suppressed") is True
                or raw_n is None
                or (_is_strict_int(raw_n) and 0 < raw_n < min_n)
            )
            if is_sup:
                yr_langs[str(lang_name)] = ComparativoLinguaItem(
                    tp_lingua=str(entry["tp_lingua"])
                    if isinstance(entry.get("tp_lingua"), str)
                    else None,
                    suppressed=True,
                )
                continue
            if not _is_strict_int(raw_n) or raw_n < 0:
                raise ValueError(f"Contagem 'n' inválida em {l_ctx}: {raw_n!r}.")
            tp_lingua_raw = entry.get("tp_lingua")
            tp_lingua = str(tp_lingua_raw) if isinstance(tp_lingua_raw, str) else None
            yr_langs[str(lang_name)] = ComparativoLinguaItem(
                tp_lingua=tp_lingua,
                n=int(raw_n),
                media_nota_lc=_extract_optional_finite(
                    entry.get("media_nota_lc"), f"{l_ctx}.media_nota_lc"
                ),
                p50_nota_lc=_extract_optional_finite(
                    entry.get("p50_nota_lc"), f"{l_ctx}.p50_nota_lc"
                ),
                p90_nota_lc=_extract_optional_finite(
                    entry.get("p90_nota_lc"), f"{l_ctx}.p90_nota_lc"
                ),
                media_acertos=_extract_optional_finite(
                    entry.get("media_acertos"), f"{l_ctx}.media_acertos"
                ),
                param_b_medio_lingua=_extract_optional_finite(
                    entry.get("param_b_medio_lingua"), f"{l_ctx}.param_b_medio_lingua"
                ),
                suppressed=False,
            )
        comp_out[str(yr_key)] = yr_langs

    return EstrategiaProvaResult(
        anos=anos,
        min_group_n=min_n,
        fadiga_por_ano=fadiga_out,
        nota_metodologica=nota_metodologica,
        comparativo_lingua_lc=comp_out,
    )
