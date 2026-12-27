"""Estimador histórico Acertos -> Faixa TRI (ENEM) e gerador de cronograma .ics (WBS 18.1)."""

from __future__ import annotations

import gzip
import json
from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from functools import lru_cache
from importlib import resources
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from estudante_br.core.citations import AVISO_LEGAL_ESTUDO, LegalCitation
from estudante_br.core.params import TriEnemFaixasData, load_tri_enem_faixas
from estudante_br.core.zero_pii import StrictZeroPIIModel

AreaCode = Literal["LC", "CH", "CN", "MT"]
ModoPriorizacao = Literal["pesos_edital", "roi_marginal"]
FonteRoiArea = Literal["curvas_reais", "fallback_agregado"]
FonteRoiDados = Literal["curvas_reais", "fallback_agregado", "misto"]

_TWO_DEC = Decimal("0.01")
_VALID_AREAS: tuple[AreaCode, ...] = ("LC", "CH", "CN", "MT")
_AREA_TIE_ORDER: dict[str, int] = {"MT": 0, "CN": 1, "CH": 2, "LC": 3}
_NOMES_AREA_UPPER: dict[AreaCode, str] = {
    "LC": "Linguagens (LC)",
    "CH": "Humanas (CH)",
    "CN": "Natureza (CN)",
    "MT": "Matemática (MT)",
}
_CURVAS_CATALOG_FILENAME = "enem-tri-curvas.json.gz"
_MIN_GROUP_N = 10
_ALERTA_ROI_SEM_GANHO = (
    "ROI marginal sem ganho positivo nas áreas objetivas (ex.: todas em 45/45); "
    "cronograma mantido com pesos do edital."
)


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
    modo_priorizacao: ModoPriorizacao = "pesos_edital"


class PesosCursoSisu(StrictZeroPIIModel):
    """Pesos oficiais do curso no SISU para cálculo de ROI marginal."""

    LC: Decimal = Field(default=Decimal("1"), ge=Decimal("0"), le=Decimal("10"))
    CH: Decimal = Field(default=Decimal("1"), ge=Decimal("0"), le=Decimal("10"))
    CN: Decimal = Field(default=Decimal("1"), ge=Decimal("0"), le=Decimal("10"))
    MT: Decimal = Field(default=Decimal("1"), ge=Decimal("0"), le=Decimal("10"))
    RED: Decimal = Field(default=Decimal("1"), ge=Decimal("0"), le=Decimal("10"))

    @field_validator("LC", "CH", "CN", "MT", "RED", mode="before")
    @classmethod
    def _reject_invalid_peso_types(cls, val: Any) -> Decimal:
        return _validate_peso_decimal(val, "Peso")

    @model_validator(mode="after")
    def _check_soma_positiva(self) -> PesosCursoSisu:
        total = self.LC + self.CH + self.CN + self.MT + self.RED
        if total <= Decimal("0"):
            raise ValueError("A soma dos pesos do curso SISU deve ser maior que zero.")
        return self


class RoiMarginalArea(BaseModel):
    """Retorno marginal empírico (+passo acertos) ponderado pelos pesos do curso SISU."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    posicao: int
    area: AreaCode
    area_nome: str
    acertos_atuais: int
    acertos_alvo: int
    delta_acertos: int
    p50_atual: Decimal
    p50_alvo: Decimal
    ganho_p50_bruto: Decimal
    peso_area: Decimal
    soma_pesos: Decimal
    ganho_ponderado: Decimal
    ganho_ponderado_por_acerto: Decimal
    alerta_teto: bool
    ano_usado: int | None = None
    suppressed_fallback: bool = False
    fonte: FonteRoiArea


class RoiMarginalResult(BaseModel):
    """Ranking de ROI marginal por área do ENEM para o curso SISU informado."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    passo: int
    ano_solicitado: int | None = None
    soma_pesos: Decimal
    fonte_dados: FonteRoiDados
    ranking: list[RoiMarginalArea]
    melhor_area: AreaCode | None = None
    alertas: list[str] = Field(default_factory=list)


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
    modo_priorizacao: ModoPriorizacao = "pesos_edital"
    roi_marginal_sisu: RoiMarginalResult | None = None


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


def _gerar_ics(
    blocos: list[BlocoCronograma],
    semanas: int,
    *,
    modo_priorizacao: ModoPriorizacao = "pesos_edital",
) -> str:
    linhas = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//estudante-br//Cronograma TRI//PT",
        "CALSCALE:GREGORIAN",
    ]
    dias_dt = ["20270301", "20270302", "20270303", "20270304", "20270305", "20270306"]
    dias_end = ["20270302", "20270303", "20270304", "20270305", "20270306", "20270307"]
    desc = (
        "DESCRIPTION:Bloco offline estudante-br (ROI marginal +5 x pesos + SM-2)."
        if modo_priorizacao == "roi_marginal"
        else "DESCRIPTION:Bloco gerado offline pelo estudante-br (pesos do curso + SM-2)."
    )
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
                desc,
                "END:VEVENT",
            ]
        )
    linhas.append("END:VCALENDAR")
    return "\r\n".join(linhas) + "\r\n"


def _validate_acertos_int(val: Any, label: str) -> int:
    if isinstance(val, bool) or not isinstance(val, int) or not (0 <= val <= 45):
        raise ValueError(f"{label} deve ser inteiro entre 0 e 45 (recebido: {val!r}).")
    return val


def _validate_peso_decimal(val: Any, label: str) -> Decimal:
    if isinstance(val, (bool, str)) or not isinstance(val, (int, float, Decimal)):
        raise ValueError(f"{label} deve ser número finito >= 0 (recebido: {val!r}).")
    try:
        dec = val if isinstance(val, Decimal) else Decimal(str(val))
    except InvalidOperation as exc:
        raise ValueError(f"{label} inválido: {val!r}.") from exc
    if not dec.is_finite() or dec < Decimal("0"):
        raise ValueError(f"{label} deve ser número finito >= 0 (recebido: {val!r}).")
    return dec


def _latest_ano_in_curvas(curvas_payload: dict[str, Any] | None) -> int | None:
    if not curvas_payload:
        return None
    faixas = curvas_payload.get("faixas")
    if not isinstance(faixas, list):
        return None
    anos: list[int] = []
    for entry in faixas:
        if not isinstance(entry, dict) or entry.get("suppressed") is True:
            continue
        ano_val = entry.get("ano")
        if not isinstance(ano_val, bool) and isinstance(ano_val, int):
            anos.append(ano_val)
    return max(anos) if anos else None


def _normalize_acertos_map(acertos_por_area: Mapping[str, int]) -> dict[AreaCode, int]:
    if not isinstance(acertos_por_area, Mapping):
        raise ValueError("acertos_por_area deve ser um mapeamento com chaves LC, CH, CN e MT.")
    out: dict[AreaCode, int] = {}
    for raw_k, raw_v in acertos_por_area.items():
        if not isinstance(raw_k, str):
            raise ValueError(f"Chave de área inválida: {raw_k!r}.")
        k = raw_k.strip().upper()
        if k == "LC":
            area_key: AreaCode = "LC"
        elif k == "CH":
            area_key = "CH"
        elif k == "CN":
            area_key = "CN"
        elif k == "MT":
            area_key = "MT"
        else:
            raise ValueError(f"Área inválida em acertos_por_area: {raw_k!r}.")
        if area_key in out:
            raise ValueError(f"Chave de área duplicada em acertos_por_area: {raw_k!r}.")
        out[area_key] = _validate_acertos_int(raw_v, f"Acertos {area_key}")
    for area_key in _VALID_AREAS:
        if area_key not in out:
            raise ValueError(f"Área obrigatória ausente em acertos_por_area: {area_key}.")
    return out


def _normalize_pesos_map(
    pesos_curso: Mapping[str, Decimal | int | float] | PesosCursoSisu,
) -> dict[str, Decimal]:
    if isinstance(pesos_curso, PesosCursoSisu):
        raw_map: Mapping[str, Any] = {
            "LC": pesos_curso.LC,
            "CH": pesos_curso.CH,
            "CN": pesos_curso.CN,
            "MT": pesos_curso.MT,
            "RED": pesos_curso.RED,
        }
    elif isinstance(pesos_curso, Mapping):
        raw_map = pesos_curso
    else:
        raise ValueError("pesos_curso deve ser um mapeamento ou PesosCursoSisu.")

    out: dict[str, Decimal] = {}
    for raw_k, raw_v in raw_map.items():
        if not isinstance(raw_k, str):
            raise ValueError(f"Chave de peso inválida: {raw_k!r}.")
        k = raw_k.strip().upper()
        if k == "REDACAO":
            k = "RED"
        if k not in (*_VALID_AREAS, "RED"):
            raise ValueError(f"Chave inválida em pesos_curso: {raw_k!r}.")
        if k in out:
            raise ValueError(f"Chave de peso duplicada em pesos_curso: {raw_k!r}.")
        out[k] = _validate_peso_decimal(raw_v, f"Peso {k}")

    for area_key in _VALID_AREAS:
        if area_key not in out:
            raise ValueError(f"Peso obrigatório ausente em pesos_curso: {area_key}.")
    out.setdefault("RED", Decimal("0"))
    return out


def calcular_roi_marginal_sisu(
    acertos_por_area: Mapping[str, int],
    pesos_curso: Mapping[str, Decimal | int | float] | PesosCursoSisu,
    *,
    ano: int | None = None,
    passo: int = 5,
    curvas_data: dict[str, Any] | None = None,
    tri_faixas_data: TriEnemFaixasData | None = None,
) -> RoiMarginalResult:
    """Calcula o ganho marginal empírico (+passo acertos) ponderado pelos pesos do curso SISU."""
    acertos_norm = _normalize_acertos_map(acertos_por_area)
    pesos_norm = _normalize_pesos_map(pesos_curso)

    if isinstance(passo, bool) or not isinstance(passo, int) or not (1 <= passo <= 45):
        raise ValueError(f"passo deve ser inteiro entre 1 e 45 (recebido: {passo!r}).")
    if ano is not None and (
        isinstance(ano, bool) or not isinstance(ano, int) or not (2000 <= ano <= 2100)
    ):
        raise ValueError(f"ano deve ser inteiro entre 2000 e 2100 (recebido: {ano!r}).")

    soma_pesos = sum(pesos_norm.values(), Decimal("0"))
    if soma_pesos <= Decimal("0"):
        raise ValueError("A soma dos pesos do curso SISU deve ser maior que zero.")

    curvas_payload: dict[str, Any] | None = curvas_data
    if curvas_payload is None:
        try:
            curvas_payload = load_enem_tri_curvas_detail()
        except FileNotFoundError:
            curvas_payload = None

    faixas_data = tri_faixas_data if tri_faixas_data is not None else load_tri_enem_faixas()
    mapa_pontos: dict[AreaCode, list[tuple[int, list[Decimal]]]] = {
        "LC": [(p.acertos, p.lc) for p in faixas_data.pontos],
        "CH": [(p.acertos, p.ch) for p in faixas_data.pontos],
        "CN": [(p.acertos, p.cn) for p in faixas_data.pontos],
        "MT": [(p.acertos, p.mt) for p in faixas_data.pontos],
    }

    default_ano = _latest_ano_in_curvas(curvas_payload)
    target_ano = ano if ano is not None else default_ano
    has_curvas_list = bool(curvas_payload and isinstance(curvas_payload.get("faixas"), list))

    itens_raw: list[RoiMarginalArea] = []
    alertas: list[str] = []
    fontes_usadas: set[FonteRoiArea] = set()

    for area_code in _VALID_AREAS:
        atual = acertos_norm[area_code]
        alvo = min(45, atual + passo)
        delta_acertos = alvo - atual
        alerta_teto = atual >= 40

        ano_usado: int | None = None
        suppressed_fallback = False
        fonte: FonteRoiArea = "fallback_agregado"
        p50_atual: Decimal | None = None
        p50_alvo: Decimal | None = None

        if has_curvas_list and curvas_payload is not None:
            comp_atual = consultar_curva_empirica(area_code, atual, curvas_data=curvas_payload)
            comp_alvo = consultar_curva_empirica(area_code, alvo, curvas_data=curvas_payload)
            common_years = sorted(
                set(comp_atual.por_ano.keys()) & set(comp_alvo.por_ano.keys()),
                key=int,
                reverse=True,
            )
            if common_years:
                if ano is not None and str(ano) in common_years:
                    chosen_ano = ano
                    suppressed_fallback = False
                else:
                    chosen_ano = int(common_years[0])
                    suppressed_fallback = target_ano is not None and chosen_ano != target_ano
                ano_usado = chosen_ano
                key_ano = str(chosen_ano)
                p50_atual = comp_atual.por_ano[key_ano].p50
                p50_alvo = comp_alvo.por_ano[key_ano].p50
                fonte = "curvas_reais"

        if p50_atual is None or p50_alvo is None:
            _, p50_atual, _ = _interpolar(mapa_pontos[area_code], atual)
            _, p50_alvo, _ = _interpolar(mapa_pontos[area_code], alvo)
            ano_usado = None
            suppressed_fallback = True
            fonte = "fallback_agregado"

        fontes_usadas.add(fonte)
        ganho_bruto = _q2(p50_alvo - p50_atual)
        peso_area = pesos_norm[area_code]
        ganho_ponderado = _q2((ganho_bruto * peso_area) / soma_pesos)
        ganho_por_acerto = (
            _q2(ganho_ponderado / Decimal(delta_acertos)) if delta_acertos > 0 else Decimal("0.00")
        )

        itens_raw.append(
            RoiMarginalArea(
                posicao=0,
                area=area_code,
                area_nome=_NOMES_AREA_UPPER[area_code],
                acertos_atuais=atual,
                acertos_alvo=alvo,
                delta_acertos=delta_acertos,
                p50_atual=p50_atual,
                p50_alvo=p50_alvo,
                ganho_p50_bruto=ganho_bruto,
                peso_area=peso_area,
                soma_pesos=soma_pesos,
                ganho_ponderado=ganho_ponderado,
                ganho_ponderado_por_acerto=ganho_por_acerto,
                alerta_teto=alerta_teto,
                ano_usado=ano_usado,
                suppressed_fallback=suppressed_fallback,
                fonte=fonte,
            )
        )

    itens_raw.sort(
        key=lambda item: (
            -item.ganho_ponderado,
            -item.ganho_p50_bruto,
            _AREA_TIE_ORDER[item.area],
        )
    )
    ranking = [item.model_copy(update={"posicao": idx + 1}) for idx, item in enumerate(itens_raw)]

    if fontes_usadas == {"curvas_reais"}:
        fonte_dados: FonteRoiDados = "curvas_reais"
    elif fontes_usadas == {"fallback_agregado"}:
        fonte_dados = "fallback_agregado"
        alertas.append(
            "Curvas empíricas indisponíveis para os extremos informados; "
            "ROI marginal calculado com fallback da tabela histórica agregada."
        )
    else:
        fonte_dados = "misto"
        alertas.append(
            "Parte das áreas usou fallback da tabela histórica agregada "
            "por ausência de células não suprimidas em comum."
        )

    for item in ranking:
        if item.fonte == "curvas_reais" and item.suppressed_fallback and item.ano_usado is not None:
            ref_lbl = str(target_ano) if target_ano is not None else "mais recente"
            alertas.append(
                f"{item.area} {item.acertos_atuais}→{item.acertos_alvo}: "
                f"célula suprimida ou indisponível em {ref_lbl}; usado ano {item.ano_usado}."
            )
        if item.alerta_teto:
            alertas.append(
                f"{item.area} em {item.acertos_atuais}/45: proximidade do teto da prova "
                "(ganhos marginais sujeitos a maior variância e menor espaço restante)."
            )

    melhor_area: AreaCode | None = (
        ranking[0].area if ranking and ranking[0].ganho_ponderado > Decimal("0") else None
    )
    return RoiMarginalResult(
        passo=passo,
        ano_solicitado=ano,
        soma_pesos=soma_pesos,
        fonte_dados=fonte_dados,
        ranking=ranking,
        melhor_area=melhor_area,
        alertas=alertas,
    )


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

    roi_res = calcular_roi_marginal_sisu(
        {
            "LC": inp.acertos_lc,
            "CH": inp.acertos_ch,
            "CN": inp.acertos_cn,
            "MT": inp.acertos_mt,
        },
        {
            "LC": inp.peso_lc,
            "CH": inp.peso_ch,
            "CN": inp.peso_cn,
            "MT": inp.peso_mt,
            "RED": inp.peso_redacao,
        },
        curvas_data=(
            curvas_payload
            if curvas_payload is not None
            else {"min_group_n": _MIN_GROUP_N, "faixas": []}
        ),
        tri_faixas_data=data,
    )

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
    roi_por_area = {
        item.area.lower(): max(Decimal("0"), item.ganho_ponderado) for item in roi_res.ranking
    }
    soma_roi = sum(roi_por_area.values(), Decimal("0"))
    usar_roi = inp.modo_priorizacao == "roi_marginal" and soma_roi > Decimal("0")
    horas_red_roi = _q2((horas_conteudo * pesos["redacao"]) / soma_pesos)
    horas_obj_roi = horas_conteudo - horas_red_roi
    obj_horas: dict[str, Decimal] = {}
    if usar_roi:
        for code in ("lc", "ch", "cn", "mt"):
            obj_horas[code] = _q2((horas_obj_roi * roi_por_area[code]) / soma_roi)
        residuo = horas_obj_roi - sum(obj_horas.values(), Decimal("0"))
        if residuo != Decimal("0") and roi_res.ranking:
            lider = roi_res.ranking[0].area.lower()
            obj_horas[lider] = obj_horas[lider] + residuo

    blocos: list[BlocoCronograma] = []
    for idx, (k, label) in enumerate(rotulos):
        if usar_roi:
            h = horas_red_roi if k == "redacao" else obj_horas[k]
        else:
            h = _q2((horas_conteudo * pesos[k]) / soma_pesos)
        blocos.append(BlocoCronograma(disciplina=label, horas_semana=h, dia_sugerido=dias[idx]))
    blocos.append(
        BlocoCronograma(
            disciplina="Revisão Espaçada SM-2", horas_semana=horas_sm2, dia_sugerido=dias[5]
        )
    )

    modo_efetivo_ics: ModoPriorizacao = "roi_marginal" if usar_roi else "pesos_edital"
    ics = _gerar_ics(blocos, inp.semanas_ate_prova, modo_priorizacao=modo_efetivo_ics)
    alertas = [data.meta.nota]
    if inp.modo_priorizacao == "roi_marginal" and not usar_roi:
        alertas.append(_ALERTA_ROI_SEM_GANHO)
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
        modo_priorizacao=inp.modo_priorizacao,
        roi_marginal_sisu=roi_res,
    )
