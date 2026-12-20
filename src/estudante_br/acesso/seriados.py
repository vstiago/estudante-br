"""Calculadoras determinísticas de vestibulares seriados (PAS-UnB, PISM, SSA, Provão SP, PSC)."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import AVISO_LEGAL_ACESSO, LegalCitation
from estudante_br.core.params import load_seriados_regras
from estudante_br.core.zero_pii import StrictZeroPIIModel

ProgramaSeriadoId = Literal[
    "pas_unb",
    "pism_ufjf",
    "ssa_upe",
    "provao_paulista",
    "psc_ufam",
]

_TWO_DEC = Decimal("0.01")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_TWO_DEC, rounding=ROUND_HALF_UP)


class SeriadoInput(StrictZeroPIIModel):
    """Entrada anônima para cálculo de escore acumulado e meta em vestibular seriado."""

    programa: ProgramaSeriadoId = Field(
        default="pism_ufjf",
        description="Identificador do vestibular seriado.",
    )
    nota_etapa_1: Decimal = Field(
        ge=Decimal("0"),
        description="Nota obtida na 1ª etapa / módulo I / 1ª série.",
    )
    nota_etapa_2: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        description="Nota obtida na 2ª etapa (omitir se ainda não realizou).",
    )
    nota_etapa_3: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        description="Nota obtida na 3ª etapa (omitir se ainda não realizou).",
    )
    nota_corte_alvo: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        description="Pontuação ou média final alvo (corte de referência do curso).",
    )


class SeriadoResult(BaseModel):
    """Resultado determinístico do cálculo de vestibular seriado."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    programa: ProgramaSeriadoId
    sigla: str
    nome: str
    banca: str
    uf: str
    escala_tipo: Literal["pontos_etapa", "media_ponderada"]
    escore_acumulado: Decimal
    escore_maximo_total: Decimal
    percentual_concluido_peso: Decimal
    etapas_informadas: int
    etapas_restantes: int
    nota_corte_alvo: Decimal | None
    media_minima_necessaria_restante: Decimal | None
    viavel: bool | None
    alertas: list[str]
    url_oficial: str
    citacoes_legais: list[LegalCitation]
    aviso_legal: str


def calcular_vestibular_seriado(inp: SeriadoInput) -> SeriadoResult:
    """Calcula escore ponderado acumulado e nota necessária nas etapas restantes."""
    regras = load_seriados_regras()
    prog = next((p for p in regras.programas if p.id == inp.programa), None)
    if prog is None:
        raise ValueError(f"Programa seriado desconhecido: {inp.programa}")

    notas: list[Decimal | None] = [inp.nota_etapa_1, inp.nota_etapa_2, inp.nota_etapa_3]
    alertas: list[str] = []

    if inp.nota_etapa_2 is None and inp.nota_etapa_3 is not None:
        raise ValueError("Informe a nota da 2ª etapa antes de informar a nota da 3ª etapa.")

    for idx, nota in enumerate(notas):
        if nota is None:
            continue
        if nota < prog.min_notas[idx] or nota > prog.max_notas[idx]:
            raise ValueError(
                f"Nota da etapa {idx + 1} ({nota}) fora da faixa permitida "
                f"[{prog.min_notas[idx]}, {prog.max_notas[idx]}] para {prog.sigla}."
            )

    peso_total = sum(prog.pesos, Decimal("0"))
    escore_maximo = sum(
        (p * m for p, m in zip(prog.pesos, prog.max_notas, strict=True)),
        Decimal("0"),
    )

    escore_acum = Decimal("0")
    peso_concluido = Decimal("0")
    etapas_informadas = 0
    peso_restante = Decimal("0")
    max_ponderado_restante = Decimal("0")
    notas_restantes_max: list[Decimal] = []

    for idx, nota in enumerate(notas):
        peso = prog.pesos[idx]
        max_n = prog.max_notas[idx]
        if nota is not None:
            escore_acum += nota * peso
            peso_concluido += peso
            etapas_informadas += 1
        else:
            peso_restante += peso
            max_ponderado_restante += peso * max_n
            notas_restantes_max.append(max_n)

    percentual_peso = _q2((peso_concluido / peso_total) * Decimal("100"))
    escore_acum_q = _q2(escore_acum)
    escore_max_q = _q2(escore_maximo)

    etapas_restantes = 3 - etapas_informadas
    media_necessaria: Decimal | None = None
    viavel: bool | None = None

    if inp.nota_corte_alvo is not None:
        if etapas_restantes == 0:
            viavel = escore_acum >= inp.nota_corte_alvo
            diff = _q2(escore_acum - inp.nota_corte_alvo)
            if viavel:
                alertas.append(f"Escore final {diff} acima da meta informada.")
            else:
                alertas.append(f"Escore final {_q2(abs(diff))} abaixo da meta informada.")
        else:
            falta = inp.nota_corte_alvo - escore_acum
            if falta <= Decimal("0"):
                media_necessaria = Decimal("0.00")
                viavel = True
                alertas.append("Meta já matematicamente alcançada com as notas acumuladas!")
            else:
                nec = _q2(falta / peso_restante)
                media_necessaria = nec
                # Verifica viabilidade contra o teto ponderado máximo possível nas etapas restantes
                viavel = falta <= max_ponderado_restante
                if not viavel:
                    alertas.append(
                        f"Meta matematicamente inalcançável: mesmo tirando nota máxima nas "
                        f"{etapas_restantes} etapa(s) restante(s), o escore máximo seria "
                        f"{_q2(escore_acum + max_ponderado_restante)}."
                    )
                else:
                    alertas.append(
                        f"Você precisa de média mínima de {media_necessaria} por etapa restante "
                        f"(teto da última etapa: {notas_restantes_max[-1]})."
                    )

    if prog.nota_eliminatoria_redacao:
        alertas.append(
            f"Atenção: {prog.sigla} possui critério eliminatório para redação zerada "
            "na etapa final."
        )

    citacoes = [
        LegalCitation(
            norma=f"Edital {prog.sigla}",
            dispositivo=f"Banca {prog.banca} ({prog.uf})",
            url_oficial=prog.url_oficial,
        )
    ]

    return SeriadoResult(
        programa=inp.programa,
        sigla=prog.sigla,
        nome=prog.nome,
        banca=prog.banca,
        uf=prog.uf,
        escala_tipo=prog.escala_tipo,
        escore_acumulado=escore_acum_q,
        escore_maximo_total=escore_max_q,
        percentual_concluido_peso=percentual_peso,
        etapas_informadas=etapas_informadas,
        etapas_restantes=etapas_restantes,
        nota_corte_alvo=_q2(inp.nota_corte_alvo) if inp.nota_corte_alvo is not None else None,
        media_minima_necessaria_restante=media_necessaria,
        viavel=viavel,
        alertas=alertas,
        url_oficial=prog.url_oficial,
        citacoes_legais=citacoes,
        aviso_legal=AVISO_LEGAL_ACESSO,
    )
