"""Autópsia determinística de prova oficial ENEM (2023-2025) e detector de distratores.

Implementação em Python 3.12 puro (apenas stdlib + ``pydantic``), reutilizando o
motor EAP 3PL exato (:func:`estimar_tri_3pl`) e os catálogos compactos Zero-Copyright
empacotados em ``estudante_br.data.catalogs``:
- ``enem-itens-2023-2025.json.gz`` (parâmetros 3PL, gabarito, habilidade e ``%`` por faixa)
- ``enem-cadernos-2023-2025.json.gz`` (mapeamento ``CO_PROVA -> posições/CO_ITEM``)
- ``enem-tri-curvas.json.gz`` (P10/P50/P90 empíricos por edição, área e acertos)
"""

from __future__ import annotations

import gzip
import json
import math
import re
from collections.abc import Mapping
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any, Literal, TypeGuard, cast

from pydantic import Field

from estudante_br.core.zero_pii import StrictZeroPIIModel
from estudante_br.estudo.tri_3pl import (
    AreaTriCode,
    ItemTri3pl,
    Tri3plInput,
    estimar_tri_3pl,
)
from estudante_br.estudo.tri_cronograma import (
    consultar_curva_empirica,
    load_enem_tri_curvas_detail,
)

VALID_AUTOPSIA_ANOS: tuple[int, ...] = (2023, 2024, 2025)
VALID_AUTOPSIA_AREAS: tuple[AreaTriCode, ...] = ("LC", "CH", "CN", "MT")
FAIXA_DISTRATOR_PADRAO: str = "600-700"
MIN_GROUP_N_DEFAULT: int = 10
EXPECTED_QUESTOES_AREA: int = 45

NOTA_ZERO_COPYRIGHT_AUTOPSIA: str = (
    "Sem enunciados ou alternativas — consulte o PDF oficial do INEP pelo ano, "
    "cor do caderno e número da questão."
)

_ITENS_CATALOG_FILENAME = "enem-itens-2023-2025.json.gz"
_CADERNOS_CATALOG_FILENAME = "enem-cadernos-2023-2025.json.gz"
_VALID_AREAS_SET: frozenset[str] = frozenset(VALID_AUTOPSIA_AREAS)
_VALID_ANOS_SET: frozenset[int] = frozenset(VALID_AUTOPSIA_ANOS)
_VALID_OPCOES_MARCADAS: frozenset[str] = frozenset({"A", "B", "C", "D", "E"})
_VALID_RESP_CHARS: frozenset[str] = frozenset({"A", "B", "C", "D", "E", ".", "*"})
_VALID_GAB_CHARS: frozenset[str] = frozenset({"A", "B", "C", "D", "E", "X"})
_WHITESPACE_RE = re.compile(r"\s+")
_COLOR_ORDER: dict[str, int] = {
    "AZUL": 0,
    "AMARELA": 1,
    "BRANCA": 2,
    "ROSA": 3,
    "VERDE": 4,
    "CINZA": 5,
    "LARANJA": 6,
    "VERMELHA": 7,
    "ROXA": 8,
    "LEITOR TELA": 9,
}

PosicaoVsFaixa = Literal["abaixo_p10", "dentro_p10_p90", "acima_p90"]


def _is_strict_int(val: Any) -> TypeGuard[int]:
    return isinstance(val, int) and not isinstance(val, bool)


def _is_strict_finite_number(val: Any) -> TypeGuard[int | float]:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return False
    return math.isfinite(float(val))


def _validate_ano(ano: Any) -> int:
    if not _is_strict_int(ano) or ano not in _VALID_ANOS_SET:
        raise ValueError(f"Ano inválido: {ano!r}. Use um de {VALID_AUTOPSIA_ANOS}.")
    return int(ano)


def _validate_area(area: Any) -> AreaTriCode:
    if not isinstance(area, str):
        raise ValueError(f"Área inválida: {area!r}. Use LC, CH, CN ou MT.")
    code = area.strip().upper()
    if code not in _VALID_AREAS_SET:
        raise ValueError(f"Área inválida: {area!r}. Use LC, CH, CN ou MT.")
    return cast(AreaTriCode, code)


def _validate_co_prova(co_prova: Any) -> str:
    if isinstance(co_prova, bool):
        raise ValueError(f"CO_PROVA inválido: {co_prova!r}.")
    if isinstance(co_prova, int):
        if co_prova <= 0:
            raise ValueError(f"CO_PROVA deve ser positivo (recebido: {co_prova!r}).")
        return str(co_prova)
    if isinstance(co_prova, str):
        cleaned = co_prova.strip()
        if not cleaned or not cleaned.isdigit() or not cleaned.isascii() or int(cleaned) <= 0:
            raise ValueError(f"CO_PROVA inválido: {co_prova!r}.")
        return cleaned.lstrip("0") or "0"
    raise ValueError(f"CO_PROVA inválido: {co_prova!r}.")


def _validate_tp_lingua(area: AreaTriCode, tp_lingua: Any) -> str | None:
    if area != "LC":
        if tp_lingua is not None:
            raise ValueError("tp_lingua só deve ser informado para a área LC.")
        return None
    if isinstance(tp_lingua, bool) or tp_lingua is None:
        raise ValueError("Para a área LC, informe tp_lingua='0' (Inglês) ou '1' (Espanhol).")
    if isinstance(tp_lingua, int):
        if tp_lingua in (0, 1):
            return str(tp_lingua)
        raise ValueError(f"tp_lingua inválido para LC: {tp_lingua!r}. Use '0' ou '1'.")
    if isinstance(tp_lingua, str):
        cleaned = tp_lingua.strip()
        if cleaned in {"0", "1"}:
            return cleaned
    raise ValueError(f"tp_lingua inválido para LC: {tp_lingua!r}. Use '0' ou '1'.")


def _normalize_respostas_45(respostas: Any) -> str:
    if not isinstance(respostas, str):
        raise ValueError(f"respostas_45 deve ser string (recebido: {respostas!r}).")
    cleaned = _WHITESPACE_RE.sub("", respostas).upper()
    if len(cleaned) != EXPECTED_QUESTOES_AREA:
        raise ValueError(
            f"respostas_45 deve conter exatamente {EXPECTED_QUESTOES_AREA} marcações "
            f"(recebido: {len(cleaned)})."
        )
    invalid = sorted({ch for ch in cleaned if ch not in _VALID_RESP_CHARS})
    if invalid:
        raise ValueError(
            f"respostas_45 contém caractere(s) inválido(s): {invalid}. "
            "Use apenas A-E, '.' (branco) ou '*' (dupla marcação)."
        )
    return cleaned


def _resolve_min_group_n(payload: Mapping[str, Any]) -> int:
    raw = payload.get("min_group_n", MIN_GROUP_N_DEFAULT)
    if not _is_strict_int(raw) or raw < MIN_GROUP_N_DEFAULT:
        raise ValueError(
            f"min_group_n inválido no catálogo de itens: {raw!r} (mínimo {MIN_GROUP_N_DEFAULT})."
        )
    return int(raw)


def _classificar_faixa_nota(nota: float) -> str:
    if nota < 500.0:
        return "<500"
    if nota < 600.0:
        return "500-600"
    if nota < 700.0:
        return "600-700"
    if nota < 800.0:
        return "700-800"
    return "800+"


def _format_habilidade(co_habilidade: Any) -> str | None:
    if _is_strict_int(co_habilidade) and 1 <= co_habilidade <= 30:
        return f"H{co_habilidade}"
    return None


def _load_packaged_gz_json(filename: str) -> dict[str, Any]:
    resource = resources.files("estudante_br.data.catalogs").joinpath(filename)
    raw = gzip.decompress(resource.read_bytes())
    payload = json.loads(raw.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Catálogo {filename} inválido: esperado objeto JSON.")
    return payload


@lru_cache(maxsize=1)
def _load_enem_itens_cached() -> dict[str, Any]:
    return _load_packaged_gz_json(_ITENS_CATALOG_FILENAME)


def load_enem_itens(path: Path | None = None) -> dict[str, Any]:
    """Carrega ``enem-itens-2023-2025.json.gz`` empacotado (ou de ``path`` explícito)."""
    if path is None:
        return _load_enem_itens_cached()
    raw = gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()
    payload = json.loads(raw.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Catálogo de itens inválido em {path}: esperado objeto JSON.")
    return payload


@lru_cache(maxsize=1)
def _load_enem_cadernos_cached() -> dict[str, Any]:
    return _load_packaged_gz_json(_CADERNOS_CATALOG_FILENAME)


def load_enem_cadernos(path: Path | None = None) -> dict[str, Any]:
    """Carrega ``enem-cadernos-2023-2025.json.gz`` empacotado (ou de ``path`` explícito)."""
    if path is None:
        return _load_enem_cadernos_cached()
    raw = gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()
    payload = json.loads(raw.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Catálogo de cadernos inválido em {path}: esperado objeto JSON.")
    return payload


class CadernoDisponivel(StrictZeroPIIModel):
    """Metadados públicos de um caderno oficial INEP disponível para autópsia."""

    co_prova: str
    ano: int
    area: AreaTriCode
    cor: str
    adaptada: bool
    label: str


class ErroAutopsiaItem(StrictZeroPIIModel):
    """Diagnóstico psicométrico e de distratores de um item errado (Zero-Copyright)."""

    indice: int = Field(ge=0, lt=EXPECTED_QUESTOES_AREA)
    posicao: int = Field(ge=1, le=180)
    co_item: int = Field(gt=0)
    resposta: str
    gabarito: str
    a: float
    b: float
    c: float
    co_habilidade: int | None = None
    habilidade: str | None = None
    nota_com_acerto: float
    delta_se_acertar: float
    faixa_distrator: str | None = None
    n_faixa_distrator: int | None = None
    acerto_pct: float | None = None
    resposta_pct: float | None = None
    distrator_principal: str | None = None
    distrator_principal_pct: float | None = None
    pegadinha_classica: bool = False


class CardErroSm2Export(StrictZeroPIIModel):
    """Card Zero-Copyright pronto para envio ao Caderno de Erros SM-2."""

    id: str
    year: int
    area: AreaTriCode
    co_prova: str
    posicao: int = Field(ge=1, le=180)
    co_item: int = Field(gt=0)
    habilidade: str | None = None
    gabarito: str
    resposta_marcada: str
    custo_coerencia_pts: float
    b: float
    pegadinha: bool


class AutopsiaProvaResult(StrictZeroPIIModel):
    """Resultado completo da autópsia de uma prova oficial ENEM (Zero-PII/Copyright)."""

    ano: int
    area: AreaTriCode
    co_prova: str
    cor: str
    adaptada: bool
    tp_lingua: str | None = None
    alpha: float
    beta: float
    theta_hat: float | None = None
    nota_estimada: float
    acertos: int
    itens_validos: int
    itens_anulados: int
    b_medio_acertos: float | None = None
    b_medio_erros: float | None = None
    faixa_nota_estimada: str | None = None
    curva_ano_ref: int | None = None
    curva_n: int | None = None
    curva_p10: float | None = None
    curva_p50: float | None = None
    curva_p90: float | None = None
    posicao_vs_faixa: PosicaoVsFaixa | None = None
    total_pegadinhas: int = 0
    erros: list[ErroAutopsiaItem]
    top5_erros: list[ErroAutopsiaItem]
    cards_sm2: list[CardErroSm2Export]
    nota_zero_copyright: str = NOTA_ZERO_COPYRIGHT_AUTOPSIA


def listar_cadernos_disponiveis(
    ano: Any,
    area: Any,
    *,
    cadernos_data: Mapping[str, Any] | None = None,
) -> list[CadernoDisponivel]:
    """Lista todos os cadernos (``CO_PROVA`` + cor) disponíveis para ``(ano, area)``."""
    valid_ano = _validate_ano(ano)
    valid_area = _validate_area(area)
    cad_payload = cadernos_data if cadernos_data is not None else load_enem_cadernos()

    anos_map = cad_payload.get("anos")
    if not isinstance(anos_map, Mapping):
        raise ValueError("Catálogo de cadernos inválido: campo 'anos' ausente.")
    provas_ano = anos_map.get(str(valid_ano))
    if not isinstance(provas_ano, Mapping):
        return []

    found: list[CadernoDisponivel] = []
    for raw_cp, meta in provas_ano.items():
        if not isinstance(meta, Mapping):
            continue
        if str(meta.get("a", "")).upper() != valid_area:
            continue
        co_prova = str(raw_cp)
        cor = str(meta.get("c", "")).strip().upper()
        adaptada = meta.get("ad") is True
        if not isinstance(meta.get("ad"), bool):
            raise ValueError(f"Campo 'ad' inválido no caderno {valid_ano}/{co_prova}.")
        suffix = " (adaptada)" if adaptada else ""
        label = f"{co_prova} · {cor}{suffix}"
        found.append(
            CadernoDisponivel(
                co_prova=co_prova,
                ano=valid_ano,
                area=valid_area,
                cor=cor,
                adaptada=adaptada,
                label=label,
            )
        )

    found.sort(
        key=lambda c: (
            1 if c.adaptada else 0,
            _COLOR_ORDER.get(c.cor, 50),
            int(c.co_prova) if c.co_prova.isdigit() else 999_999,
            c.co_prova,
        )
    )
    return found


def _extract_distrator_info(
    raw_item: Mapping[str, Any],
    *,
    gabarito: str,
    resposta: str,
    min_group_n: int,
    faixa: str = FAIXA_DISTRATOR_PADRAO,
) -> tuple[str | None, int | None, float | None, float | None, str | None, float | None, bool]:
    """Extrai métricas da faixa ``600-700`` respeitando ``suppressed`` e ``n >= 10``."""
    if resposta not in _VALID_OPCOES_MARCADAS or raw_item.get("suppressed") is True:
        return None, None, None, None, None, None, False
    faixas_map = raw_item.get("faixas")
    if not isinstance(faixas_map, Mapping):
        return None, None, None, None, None, None, False
    band = faixas_map.get(faixa)
    if not isinstance(band, Mapping) or band.get("suppressed") is True:
        return None, None, None, None, None, None, False
    n_band = band.get("n")
    if not _is_strict_int(n_band) or n_band < min_group_n:
        return None, None, None, None, None, None, False
    pct_map = band.get("pct")
    if not isinstance(pct_map, Mapping):
        return None, None, None, None, None, None, False

    raw_acerto = pct_map.get(gabarito)
    acerto_pct = float(raw_acerto) if _is_strict_finite_number(raw_acerto) else None
    raw_resp = pct_map.get(resposta)
    resposta_pct = float(raw_resp) if _is_strict_finite_number(raw_resp) else None

    best_alt: str | None = None
    best_pct = -1.0
    for opt in ("A", "B", "C", "D", "E"):
        if opt == gabarito:
            continue
        raw_val = pct_map.get(opt)
        if not _is_strict_finite_number(raw_val):
            continue
        val = float(raw_val)
        if val > best_pct:
            best_pct = val
            best_alt = opt

    if best_alt is None or best_pct <= 0.0:
        return faixa, int(n_band), acerto_pct, resposta_pct, None, None, False

    is_pegadinha = resposta == best_alt and (resposta_pct is not None and resposta_pct > 0.0)
    return faixa, int(n_band), acerto_pct, resposta_pct, best_alt, best_pct, is_pegadinha


def _build_item_index_for_year(
    itens_data: Mapping[str, Any],
    ano: int,
    area: AreaTriCode,
) -> tuple[dict[int, Mapping[str, Any]], int]:
    min_group_n = _resolve_min_group_n(itens_data)
    anos_map = itens_data.get("anos")
    if not isinstance(anos_map, Mapping):
        raise ValueError("Catálogo de itens inválido: campo 'anos' ausente.")
    yr_data = anos_map.get(str(ano))
    if not isinstance(yr_data, Mapping):
        raise ValueError(f"Ano {ano} ausente no catálogo de itens ENEM.")
    itens_list = yr_data.get("itens")
    if not isinstance(itens_list, list):
        raise ValueError(f"Lista 'itens' ausente ou inválida para o ano {ano}.")

    index: dict[int, Mapping[str, Any]] = {}
    for entry in itens_list:
        if not isinstance(entry, Mapping):
            continue
        if str(entry.get("area", "")).upper() != area:
            continue
        co_item = entry.get("co_item")
        if _is_strict_int(co_item) and co_item > 0:
            index[int(co_item)] = entry
    return index, min_group_n


def _resolve_prova_sequence(
    cadernos_data: Mapping[str, Any],
    ano: int,
    area: AreaTriCode,
    co_prova: str,
    tp_lingua: str | None,
) -> tuple[str, bool, list[tuple[int, int]]]:
    anos_map = cadernos_data.get("anos")
    ordens = cadernos_data.get("ordens")
    if not isinstance(anos_map, Mapping) or not isinstance(ordens, list):
        raise ValueError("Catálogo de cadernos inválido: 'anos' ou 'ordens' ausentes.")
    provas_ano = anos_map.get(str(ano))
    if not isinstance(provas_ano, Mapping) or co_prova not in provas_ano:
        raise ValueError(f"Caderno CO_PROVA={co_prova} não encontrado para o ano {ano}.")
    meta = provas_ano[co_prova]
    if not isinstance(meta, Mapping):
        raise ValueError(f"Metadados inválidos para caderno {ano}/{co_prova}.")
    meta_area = str(meta.get("a", "")).upper()
    if meta_area != area:
        raise ValueError(f"Caderno CO_PROVA={co_prova} pertence à área {meta_area}, não {area}.")
    cor = str(meta.get("c", "")).strip().upper()
    adaptada = meta.get("ad")
    if not isinstance(adaptada, bool):
        raise ValueError(f"Campo 'ad' inválido para caderno {ano}/{co_prova}.")
    o_idx = meta.get("o")
    if not _is_strict_int(o_idx) or o_idx < 0 or o_idx >= len(ordens):
        raise ValueError(f"Índice de ordenação inválido para caderno {ano}/{co_prova}.")
    seq = ordens[o_idx]
    if not isinstance(seq, list):
        raise ValueError(f"Sequência de itens inválida para caderno {ano}/{co_prova}.")

    filtered: list[tuple[int, int]] = []
    for row in seq:
        if not isinstance(row, list) or len(row) != 3:
            raise ValueError(f"Tupla de item inválida no caderno {ano}/{co_prova}.")
        pos, co_item, item_tp = row
        if not _is_strict_int(pos) or pos < 1 or pos > 180:
            raise ValueError(f"Posição inválida no caderno {ano}/{co_prova}: {pos!r}.")
        if not _is_strict_int(co_item) or co_item <= 0:
            raise ValueError(f"CO_ITEM inválido no caderno {ano}/{co_prova}: {co_item!r}.")
        if item_tp is not None and item_tp not in {"0", "1"}:
            raise ValueError(f"TP_LINGUA inválido no caderno {ano}/{co_prova}: {item_tp!r}.")
        if area == "LC":
            if item_tp is None or item_tp == tp_lingua:
                filtered.append((int(pos), int(co_item)))
        else:
            filtered.append((int(pos), int(co_item)))

    filtered.sort(key=lambda pair: pair[0])
    seen_positions: set[int] = set()
    for pos, _ in filtered:
        if pos in seen_positions:
            raise ValueError(
                f"Posição duplicada {pos} no caderno {ano}/{co_prova} "
                f"({area}, tp_lingua={tp_lingua})."
            )
        seen_positions.add(pos)
    if len(filtered) != EXPECTED_QUESTOES_AREA:
        raise ValueError(
            f"Caderno {ano}/{co_prova} ({area}, tp_lingua={tp_lingua}) produziu "
            f"{len(filtered)} itens (esperado: {EXPECTED_QUESTOES_AREA})."
        )
    return cor, adaptada, filtered


def executar_autopsia_prova(
    ano: Any,
    area: Any,
    co_prova: Any,
    respostas_45: Any,
    *,
    tp_lingua: Any = None,
    data: Mapping[str, Any] | None = None,
    cadernos_data: Mapping[str, Any] | None = None,
    curvas_data: Mapping[str, Any] | None = None,
) -> AutopsiaProvaResult:
    """Executa autópsia 3PL completa de uma prova oficial ENEM com detector de pegadinhas."""
    valid_ano = _validate_ano(ano)
    valid_area = _validate_area(area)
    valid_co_prova = _validate_co_prova(co_prova)
    valid_tp = _validate_tp_lingua(valid_area, tp_lingua)
    resp_clean = _normalize_respostas_45(respostas_45)

    itens_payload = data if data is not None else load_enem_itens()
    cad_payload = cadernos_data if cadernos_data is not None else load_enem_cadernos()

    cor, adaptada, pos_items = _resolve_prova_sequence(
        cad_payload, valid_ano, valid_area, valid_co_prova, valid_tp
    )
    item_index, min_group_n = _build_item_index_for_year(itens_payload, valid_ano, valid_area)

    itens_3pl: list[ItemTri3pl] = []
    raw_items_ordered: list[Mapping[str, Any]] = []
    co_items_ordered: list[int] = []
    pos_ordered: list[int] = []
    for pos, co_item in pos_items:
        raw_it = item_index.get(co_item)
        if raw_it is None:
            raise ValueError(
                f"CO_ITEM={co_item} (pos {pos}) do caderno {valid_ano}/{valid_co_prova} "
                "ausente no catálogo de itens."
            )
        gab_raw = str(raw_it.get("gabarito", "")).strip().upper()
        if gab_raw not in _VALID_GAB_CHARS:
            raise ValueError(f"Gabarito inválido no item {co_item}: {gab_raw!r}.")
        aban_raw = raw_it.get("in_item_aban", False)
        if not isinstance(aban_raw, bool):
            raise ValueError(f"in_item_aban inválido no item {co_item}: {aban_raw!r}.")
        is_aban = aban_raw or gab_raw == "X"
        itens_3pl.append(
            ItemTri3pl(
                a=None if is_aban else raw_it.get("a"),
                b=None if is_aban else raw_it.get("b"),
                c=None if is_aban else raw_it.get("c"),
                aban=is_aban,
                gab=gab_raw,
                posicao=pos,
            )
        )
        raw_items_ordered.append(raw_it)
        co_items_ordered.append(co_item)
        pos_ordered.append(pos)

    tri_res = estimar_tri_3pl(Tri3plInput(area=valid_area, respostas=resp_clean, itens=itens_3pl))

    # Comparativo empírico P10/P50/P90
    curva_ano_ref: int | None = None
    curva_n: int | None = None
    curva_p10: float | None = None
    curva_p50: float | None = None
    curva_p90: float | None = None
    posicao_vs_faixa: PosicaoVsFaixa | None = None

    effective_curvas: dict[str, Any] = (
        dict(curvas_data) if curvas_data is not None else load_enem_tri_curvas_detail()
    )
    curva_comp = consultar_curva_empirica(valid_area, tri_res.acertos, curvas_data=effective_curvas)
    ref_yr_entry = curva_comp.por_ano.get(str(valid_ano))
    if ref_yr_entry is None and curva_comp.por_ano:
        latest_key = max(curva_comp.por_ano.keys(), key=int)
        ref_yr_entry = curva_comp.por_ano[latest_key]
    if ref_yr_entry is not None:
        curva_ano_ref = ref_yr_entry.ano
        curva_n = ref_yr_entry.n
        curva_p10 = float(ref_yr_entry.p10)
        curva_p50 = float(ref_yr_entry.p50)
        curva_p90 = float(ref_yr_entry.p90)
        if tri_res.nota_estimada < curva_p10:
            posicao_vs_faixa = "abaixo_p10"
        elif tri_res.nota_estimada > curva_p90:
            posicao_vs_faixa = "acima_p90"
        else:
            posicao_vs_faixa = "dentro_p10_p90"

    erros: list[ErroAutopsiaItem] = []
    cards_sm2: list[CardErroSm2Export] = []
    total_pegadinhas = 0

    for imp in tri_res.top_erros_custo_coerencia:
        raw_it = raw_items_ordered[imp.indice]
        co_item = co_items_ordered[imp.indice]
        raw_hab = raw_it.get("co_habilidade")
        co_hab = int(raw_hab) if _is_strict_int(raw_hab) and 1 <= raw_hab <= 30 else None
        hab_label = _format_habilidade(co_hab)

        (
            faixa_dist,
            n_faixa,
            acerto_pct,
            resp_pct,
            dist_princ,
            dist_princ_pct,
            is_pegadinha,
        ) = _extract_distrator_info(
            raw_it,
            gabarito=imp.gabarito,
            resposta=imp.resposta,
            min_group_n=min_group_n,
        )
        if is_pegadinha:
            total_pegadinhas += 1

        erros.append(
            ErroAutopsiaItem(
                indice=imp.indice,
                posicao=imp.posicao,
                co_item=co_item,
                resposta=imp.resposta,
                gabarito=imp.gabarito,
                a=imp.a,
                b=imp.b,
                c=imp.c,
                co_habilidade=co_hab,
                habilidade=hab_label,
                nota_com_acerto=imp.nota_com_acerto,
                delta_se_acertar=imp.delta_se_acertar,
                faixa_distrator=faixa_dist,
                n_faixa_distrator=n_faixa,
                acerto_pct=acerto_pct,
                resposta_pct=resp_pct,
                distrator_principal=dist_princ,
                distrator_principal_pct=dist_princ_pct,
                pegadinha_classica=is_pegadinha,
            )
        )
        card_id = (
            f"enem-{valid_ano}-lc-{valid_co_prova}-l{valid_tp}-q{imp.posicao}"
            if valid_area == "LC"
            else f"enem-{valid_ano}-{valid_area.lower()}-{valid_co_prova}-q{imp.posicao}"
        )
        cards_sm2.append(
            CardErroSm2Export(
                id=card_id,
                year=valid_ano,
                area=valid_area,
                co_prova=valid_co_prova,
                posicao=imp.posicao,
                co_item=co_item,
                habilidade=hab_label,
                gabarito=imp.gabarito,
                resposta_marcada=imp.resposta,
                custo_coerencia_pts=imp.delta_se_acertar,
                b=imp.b,
                pegadinha=is_pegadinha,
            )
        )

    faixa_nota = (
        _classificar_faixa_nota(tri_res.nota_estimada) if tri_res.theta_hat is not None else None
    )

    return AutopsiaProvaResult(
        ano=valid_ano,
        area=valid_area,
        co_prova=valid_co_prova,
        cor=cor,
        adaptada=adaptada,
        tp_lingua=valid_tp,
        alpha=tri_res.alpha,
        beta=tri_res.beta,
        theta_hat=tri_res.theta_hat,
        nota_estimada=tri_res.nota_estimada,
        acertos=tri_res.acertos,
        itens_validos=tri_res.itens_validos,
        itens_anulados=tri_res.itens_anulados,
        b_medio_acertos=tri_res.b_medio_acertos,
        b_medio_erros=tri_res.b_medio_erros,
        faixa_nota_estimada=faixa_nota,
        curva_ano_ref=curva_ano_ref,
        curva_n=curva_n,
        curva_p10=curva_p10,
        curva_p50=curva_p50,
        curva_p90=curva_p90,
        posicao_vs_faixa=posicao_vs_faixa,
        total_pegadinhas=total_pegadinhas,
        erros=erros,
        top5_erros=erros[:5],
        cards_sm2=cards_sm2,
        nota_zero_copyright=NOTA_ZERO_COPYRIGHT_AUTOPSIA,
    )


__all__ = [
    "EXPECTED_QUESTOES_AREA",
    "FAIXA_DISTRATOR_PADRAO",
    "NOTA_ZERO_COPYRIGHT_AUTOPSIA",
    "VALID_AUTOPSIA_ANOS",
    "VALID_AUTOPSIA_AREAS",
    "AutopsiaProvaResult",
    "CadernoDisponivel",
    "CardErroSm2Export",
    "ErroAutopsiaItem",
    "PosicaoVsFaixa",
    "executar_autopsia_prova",
    "listar_cadernos_disponiveis",
    "load_enem_cadernos",
    "load_enem_itens",
]
