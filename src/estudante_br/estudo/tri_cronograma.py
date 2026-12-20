"""Estimador histórico Acertos -> Faixa TRI (ENEM) e gerador de cronograma .ics (WBS 18.1)."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import AVISO_LEGAL_ESTUDO, LegalCitation
from estudante_br.core.params import load_tri_enem_faixas
from estudante_br.core.zero_pii import StrictZeroPIIModel

_TWO_DEC = Decimal("0.01")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_TWO_DEC, rounding=ROUND_HALF_UP)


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


class FaixaAreaTri(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    area: str
    acertos: int
    tri_min: Decimal
    tri_mediana: Decimal
    tri_max: Decimal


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


def estimar_tri_e_cronograma(inp: TriCronogramaInput) -> TriCronogramaResult:
    """Estima faixas históricas TRI por área e distribui horas semanais pelos pesos."""
    data = load_tri_enem_faixas()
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
    min_vals: dict[str, Decimal] = {}
    med_vals: dict[str, Decimal] = {}
    max_vals: dict[str, Decimal] = {}
    for code in ("lc", "ch", "cn", "mt"):
        lo, md, hi = _interpolar(mapa_pontos[code], acertos_map[code])
        min_vals[code] = lo
        med_vals[code] = md
        max_vals[code] = hi
        faixas.append(
            FaixaAreaTri(
                area=nomes_area[code],
                acertos=acertos_map[code],
                tri_min=lo,
                tri_mediana=md,
                tri_max=hi,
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
    )
