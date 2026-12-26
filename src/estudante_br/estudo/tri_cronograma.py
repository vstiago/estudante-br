"""Estimador histórico Acertos -> Faixa TRI (ENEM) e gerador de cronograma .ics (WBS 18.1)."""

from __future__ import annotations

import gzip
import json
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import AVISO_LEGAL_ESTUDO, LegalCitation
from estudante_br.core.params import load_tri_enem_faixas
from estudante_br.core.zero_pii import StrictZeroPIIModel

_TWO_DEC = Decimal("0.01")
_VALID_AREAS: tuple[str, ...] = ("LC", "CH", "CN", "MT")
_CURVAS_CATALOG_FILENAME = "enem-tri-curvas.json.gz"
_MIN_GROUP_N = 10


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_TWO_DEC, rounding=ROUND_HALF_UP)


def _dec(val: Any) -> Decimal:
    return _q2(Decimal(str(val)))


def _decode_curvas_bytes(raw_gz: bytes, source_label: str) -> dict[str, Any]:
    raw_bytes = gzip.decompress(raw_gz) if raw_gz[:2] == b"\x1f\x8b" else raw_gz
    parsed = json.loads(raw_bytes.decode("utf-8"))
    if not isinstance(parsed, dict):
        raise ValueError(f"Payload de curvas TRI inválido (esperado objeto JSON): {source_label}")
    return parsed


@lru_cache(maxsize=1)
def _load_packaged_curvas_cached() -> dict[str, Any]:
    resource = resources.files("estudante_br.data.catalogs").joinpath(_CURVAS_CATALOG_FILENAME)
    return _decode_curvas_bytes(resource.read_bytes(), f"package:{_CURVAS_CATALOG_FILENAME}")


@lru_cache(maxsize=4)
def _load_curvas_path_cached(path_str: str) -> dict[str, Any]:
    return _decode_curvas_bytes(Path(path_str).read_bytes(), path_str)


def load_enem_tri_curvas_detail(path: Path | None = None) -> dict[str, Any]:
    """Carrega ``enem-tri-curvas.json.gz`` empacotado no wheel ou a partir de ``path``."""
    if path is None:
        return _load_packaged_curvas_cached()
    target = path.resolve()
    if not target.exists():
        raise FileNotFoundError(f"Curvas empíricas ENEM não encontradas: {target}")
    return _load_curvas_path_cached(str(target))


class TriCronogramaInput(StrictZeroPIIModel):
    """Entrada anônima para estimativa de faixa TRI e grade semanal ponderada."""

    acertos_lc: int = Field(default=30, ge=0, le=45)
    acertos_ch: int = Field(default=30, ge=0, le=45)
    acertos_cn: int = Field(default=25, ge=0, le=45)
    acertos_mt: int = Field(default=30, ge=0, le=45)
    nota_redacao_estimada: Decimal = Field(
        default=Decimal("800"), ge=Decimal("0"), le=Decimal("1000")
    )
    peso_lc: Decimal = Field(default=Decimal("1"), gt=Decimal("0"), le=Decimal("10"))
    peso_ch: Decimal = Field(default=Decimal("1"), gt=Decimal("0"), le=Decimal("10"))
    peso_cn: Decimal = Field(default=Decimal("1"), gt=Decimal("0"), le=Decimal("10"))
    peso_mt: Decimal = Field(default=Decimal("1"), gt=Decimal("0"), le=Decimal("10"))
    peso_redacao: Decimal = Field(default=Decimal("1"), gt=Decimal("0"), le=Decimal("10"))
    horas_estudo_semana: Decimal = Field(default=Decimal("15"), ge=Decimal("1"), le=Decimal("70"))
    semanas_ate_prova: int = Field(default=20, ge=1, le=104)


class CurvaEmpiricaAno(BaseModel):
    """Distribuição empírica real (min, P10..P90, max) para (área, acertos, ano)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ano: int
    n: int
    min: Decimal
    p10: Decimal
    p25: Decimal
    p50: Decimal
    p75: Decimal
    p90: Decimal
    max: Decimal
    amplitude_p90_p10: Decimal


class ComparativoAreaTri(BaseModel):
    """Comparativo Multi-ENEM (2023-2025) e deriva de mediana para (área, acertos)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    area: str
    acertos: int
    por_ano: dict[str, CurvaEmpiricaAno]
    delta_25_minus_23: Decimal | None = None
    delta_25_minus_24: Decimal | None = None


class FaixaAreaTri(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    area: str
    acertos: int
    tri_min: Decimal
    tri_mediana: Decimal
    tri_max: Decimal
    tri_p10: Decimal | None = None
    tri_p50_ref: Decimal | None = None
    tri_p90: Decimal | None = None
    tri_faixa_ano: int | None = None
    amplitude_p90_p10: Decimal | None = None


class BlocoCronograma(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    disciplina: str
    horas_semana: Decimal
    dia_sugerido: str


class TriCronogramaResult(BaseModel):
    """Resultado determinístico da estimativa TRI e cronograma semanal .ics."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    edicoes_referencia: str
    faixas_areas: list[FaixaAreaTri]
    media_ponderada_min: Decimal
    media_ponderada_mediana: Decimal
    media_ponderada_max: Decimal
    horas_revisao_sm2: Decimal
    cronograma_semanal: list[BlocoCronograma]
    ics_conteudo: str
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    aviso_legal: str
    comparativo_multi_enem: list[ComparativoAreaTri] = Field(default_factory=list)


def _interpolar(
    pontos: list[tuple[int, list[Decimal]]], acertos: int
) -> tuple[Decimal, Decimal, Decimal]:
    ordered = sorted(pontos, key=lambda x: x[0])
    if acertos <= ordered[0][0]:
        vals = ordered[0][1]
        return (_q2(vals[0]), _q2(vals[1]), _q2(vals[2]))
    if acertos >= ordered[-1][0]:
        vals = ordered[-1][1]
        return (_q2(vals[0]), _q2(vals[1]), _q2(vals[2]))
    for idx in range(len(ordered) - 1):
        x0, y0 = ordered[idx]
        x1, y1 = ordered[idx + 1]
        if x0 <= acertos <= x1:
            if x1 == x0:
                return (_q2(y0[0]), _q2(y0[1]), _q2(y0[2]))
            t = Decimal(acertos - x0) / Decimal(x1 - x0)
            return (
                _q2(y0[0] + (y1[0] - y0[0]) * t),
                _q2(y0[1] + (y1[1] - y0[1]) * t),
                _q2(y0[2] + (y1[2] - y0[2]) * t),
            )
    vals = ordered[-1][1]
    return (_q2(vals[0]), _q2(vals[1]), _q2(vals[2]))


def _gerar_ics(blocos: list[BlocoCronograma], semanas: int) -> str:
    linhas = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//estudante-br//Cronograma TRI//PT",
        "CALSCALE:GREGORIAN",
    ]
    dias_dt = ["20270301", "20270302", "20270303", "20270304", "20270305", "20270306"]
    dias_end = ["20270302", "20270303", "20270304", "20270305", "20270306", "20270307"]
    for i, b in enumerate(blocos):
        dt = dias_dt[i % len(dias_dt)]
        dt_end = dias_end[i % len(dias_end)]
        linhas.extend(
            [
                "BEGIN:VEVENT",
                f"UID:estudante-br-cron-{i + 1}@local",
                "DTSTAMP:20270301T000000Z",
                f"DTSTART;VALUE=DATE:{dt}",
                f"DTEND;VALUE=DATE:{dt_end}",
                f"RRULE:FREQ=WEEKLY;COUNT={semanas}",
                f"SUMMARY:Estudo {b.disciplina} ({b.horas_semana}h/semana)",
                "DESCRIPTION:Bloco gerado offline pelo estudante-br (pesos do curso + SM-2).",
                "END:VEVENT",
            ]
        )
    linhas.append("END:VCALENDAR")
    return "\r\n".join(linhas) + "\r\n"


def consultar_curva_empirica(
    area: str,
    acertos: int,
    *,
    curvas_data: dict[str, Any] | None = None,
    path: Path | None = None,
) -> ComparativoAreaTri:
    """Consulta distribuição empírica real (0..45) e deriva Multi-ENEM para uma área."""
    area_code = area.strip().upper()
    if area_code not in _VALID_AREAS:
        raise ValueError(f"Área inválida: {area!r}. Use uma de {_VALID_AREAS}.")
    if isinstance(acertos, bool) or not isinstance(acertos, int) or not (0 <= acertos <= 45):
        raise ValueError(f"Acertos deve ser inteiro entre 0 e 45 (recebido: {acertos!r}).")

    payload = curvas_data if curvas_data is not None else load_enem_tri_curvas_detail(path)
    raw_min_n = payload.get("min_group_n", _MIN_GROUP_N)
    if isinstance(raw_min_n, bool) or not isinstance(raw_min_n, int):
        raise ValueError(f"min_group_n inválido em curvas empíricas ENEM: {raw_min_n!r}.")
    min_n = max(_MIN_GROUP_N, raw_min_n)
    faixas = payload.get("faixas", [])
    if not isinstance(faixas, list):
        raise ValueError("Campo 'faixas' inválido em curvas empíricas ENEM.")

    por_ano_raw: list[CurvaEmpiricaAno] = []
    for entry in faixas:
        if not isinstance(entry, dict):
            continue
        entry_acertos = entry.get("acertos")
        if (
            entry.get("area") != area_code
            or isinstance(entry_acertos, bool)
            or not isinstance(entry_acertos, int)
            or entry_acertos != acertos
        ):
            continue
        if entry.get("suppressed") is True:
            continue
        n_val = entry.get("n")
        if isinstance(n_val, bool) or not isinstance(n_val, int) or n_val < min_n:
            continue
        ano_val = entry.get("ano")
        if isinstance(ano_val, bool) or not isinstance(ano_val, int):
            continue
        p10 = _dec(entry["p10"])
        p90 = _dec(entry["p90"])
        por_ano_raw.append(
            CurvaEmpiricaAno(
                ano=ano_val,
                n=n_val,
                min=_dec(entry["min"]),
                p10=p10,
                p25=_dec(entry["p25"]),
                p50=_dec(entry["p50"]),
                p75=_dec(entry["p75"]),
                p90=p90,
                max=_dec(entry["max"]),
                amplitude_p90_p10=_q2(p90 - p10),
            )
        )

    por_ano_raw.sort(key=lambda c: c.ano)
    por_ano = {str(c.ano): c for c in por_ano_raw}

    delta_25_23: Decimal | None = None
    delta_25_24: Decimal | None = None
    if "2025" in por_ano and "2023" in por_ano:
        delta_25_23 = _q2(por_ano["2025"].p50 - por_ano["2023"].p50)
    if "2025" in por_ano and "2024" in por_ano:
        delta_25_24 = _q2(por_ano["2025"].p50 - por_ano["2024"].p50)

    return ComparativoAreaTri(
        area=area_code,
        acertos=acertos,
        por_ano=por_ano,
        delta_25_minus_23=delta_25_23,
        delta_25_minus_24=delta_25_24,
    )


def estimar_tri_e_cronograma(
    inp: TriCronogramaInput,
    *,
    curvas_data: dict[str, Any] | None = None,
) -> TriCronogramaResult:
    """Estima faixas históricas TRI por área e distribui horas semanais pelos pesos."""
    data = load_tri_enem_faixas()
    curvas_payload: dict[str, Any] | None = curvas_data
    if curvas_payload is None:
        try:
            curvas_payload = load_enem_tri_curvas_detail()
        except FileNotFoundError:
            curvas_payload = None

    mapa_pontos = {
        "lc": [(p.acertos, p.lc) for p in data.pontos],
        "ch": [(p.acertos, p.ch) for p in data.pontos],
        "cn": [(p.acertos, p.cn) for p in data.pontos],
        "mt": [(p.acertos, p.mt) for p in data.pontos],
    }
    acertos_map = {
        "lc": inp.acertos_lc,
        "ch": inp.acertos_ch,
        "cn": inp.acertos_cn,
        "mt": inp.acertos_mt,
    }
    nomes_area = {
        "lc": "Linguagens (LC)",
        "ch": "Humanas (CH)",
        "cn": "Natureza (CN)",
        "mt": "Matemática (MT)",
    }

    faixas: list[FaixaAreaTri] = []
    comparativos: list[ComparativoAreaTri] = []
    min_vals: dict[str, Decimal] = {}
    med_vals: dict[str, Decimal] = {}
    max_vals: dict[str, Decimal] = {}
    for code in ("lc", "ch", "cn", "mt"):
        lo, md, hi = _interpolar(mapa_pontos[code], acertos_map[code])
        min_vals[code] = lo
        med_vals[code] = md
        max_vals[code] = hi
        tri_p10: Decimal | None = None
        tri_p50_ref: Decimal | None = None
        tri_p90: Decimal | None = None
        tri_faixa_ano: int | None = None
        amp_p90_p10: Decimal | None = None
        if curvas_payload is not None:
            comp = consultar_curva_empirica(
                code.upper(), acertos_map[code], curvas_data=curvas_payload
            )
            comparativos.append(comp)
            if comp.por_ano:
                latest_key = max(comp.por_ano, key=lambda y: int(y))
                latest = comp.por_ano[latest_key]
                tri_p10 = latest.p10
                tri_p50_ref = latest.p50
                tri_p90 = latest.p90
                tri_faixa_ano = latest.ano
                amp_p90_p10 = latest.amplitude_p90_p10
        faixas.append(
            FaixaAreaTri(
                area=nomes_area[code],
                acertos=acertos_map[code],
                tri_min=lo,
                tri_mediana=md,
                tri_max=hi,
                tri_p10=tri_p10,
                tri_p50_ref=tri_p50_ref,
                tri_p90=tri_p90,
                tri_faixa_ano=tri_faixa_ano,
                amplitude_p90_p10=amp_p90_p10,
            )
        )

    red = _q2(inp.nota_redacao_estimada)
    pesos = {
        "lc": inp.peso_lc,
        "ch": inp.peso_ch,
        "cn": inp.peso_cn,
        "mt": inp.peso_mt,
        "redacao": inp.peso_redacao,
    }
    soma_pesos = sum(pesos.values(), Decimal("0"))

    def _media(vals: dict[str, Decimal]) -> Decimal:
        num = (
            vals["lc"] * pesos["lc"]
            + vals["ch"] * pesos["ch"]
            + vals["cn"] * pesos["cn"]
            + vals["mt"] * pesos["mt"]
            + red * pesos["redacao"]
        )
        return _q2(num / soma_pesos)

    media_min = _media(min_vals)
    media_med = _media(med_vals)
    media_max = _media(max_vals)

    horas_sm2 = _q2(inp.horas_estudo_semana * Decimal("0.15"))
    horas_conteudo = inp.horas_estudo_semana - horas_sm2
    dias = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado"]
    rotulos = [
        ("lc", "Linguagens (LC)"),
        ("ch", "Humanas (CH)"),
        ("cn", "Natureza (CN)"),
        ("mt", "Matemática (MT)"),
        ("redacao", "Redação"),
    ]
    blocos: list[BlocoCronograma] = []
    for idx, (k, label) in enumerate(rotulos):
        h = _q2((horas_conteudo * pesos[k]) / soma_pesos)
        blocos.append(BlocoCronograma(disciplina=label, horas_semana=h, dia_sugerido=dias[idx]))
    blocos.append(
        BlocoCronograma(
            disciplina="Revisão Espaçada SM-2", horas_semana=horas_sm2, dia_sugerido=dias[5]
        )
    )

    ics = _gerar_ics(blocos, inp.semanas_ate_prova)
    alertas = [data.meta.nota]
    citacoes = [
        LegalCitation(
            norma="Microdados Públicos do ENEM (INEP)",
            dispositivo=f"Referência histórica {data.meta.edicoes_referencia}",
            url_oficial="https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/microdados/enem",
        ),
    ]

    return TriCronogramaResult(
        edicoes_referencia=data.meta.edicoes_referencia,
        faixas_areas=faixas,
        media_ponderada_min=media_min,
        media_ponderada_mediana=media_med,
        media_ponderada_max=media_max,
        horas_revisao_sm2=horas_sm2,
        cronograma_semanal=blocos,
        ics_conteudo=ics,
        alertas=alertas,
        citacoes_legais=citacoes,
        aviso_legal=AVISO_LEGAL_ESTUDO,
        comparativo_multi_enem=comparativos,
    )
