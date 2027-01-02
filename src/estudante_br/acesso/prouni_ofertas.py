"""Motor determinístico Decimal de consulta e comparação de ofertas/cortes históricos ProUni."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from estudante_br.acesso.prouni import PerfilEscolarProuni
from estudante_br.core.citations import (
    AVISO_LEGAL_ACESSO,
    ActionStep,
    CrossLink,
    LegalCitation,
)
from estudante_br.core.params import load_params
from estudante_br.core.qualidade import (
    IndicadoresQualidadeEmec,
    PeDeMeiaBadge,
    build_pe_de_meia_licenciaturas_badge,
    build_qualidade_emec,
)
from estudante_br.core.snapshot import load_prouni_manifest, load_prouni_uf
from estudante_br.core.zero_pii import StrictZeroPIIModel

_SCORE_QUANT = Decimal("0.01")
_FIVE = Decimal("5")
_TWO = Decimal("2")
_MARGEM_PROXIMO_PISO = Decimal("15.00")

ALL_BR_UFS: frozenset[str] = frozenset(
    {
        "AC",
        "AL",
        "AP",
        "AM",
        "BA",
        "CE",
        "DF",
        "ES",
        "GO",
        "MA",
        "MT",
        "MS",
        "MG",
        "PA",
        "PB",
        "PR",
        "PE",
        "PI",
        "RJ",
        "RN",
        "RS",
        "RO",
        "RR",
        "SC",
        "SP",
        "SE",
        "TO",
    }
)

TipoBolsaFiltro = Literal["todas", "integral_100", "parcial_50"]
ModalidadeEnsinoFiltro = Literal["todas", "Presencial", "Semipresencial", "EaD"]
CotaAplicavelProuni = Literal["AC", "PPI", "PCD"]
SituacaoReferenciaProuni = Literal[
    "acima_faixa_historica",
    "na_faixa_historica",
    "proximo_ao_piso",
    "abaixo_faixa_historica",
    "sem_corte_historico",
]

_SITUACAO_ORDER: dict[SituacaoReferenciaProuni, int] = {
    "acima_faixa_historica": 0,
    "na_faixa_historica": 1,
    "proximo_ao_piso": 2,
    "abaixo_faixa_historica": 3,
    "sem_corte_historico": 4,
}
_ENSINO_ORDER: dict[str, int] = {
    "Presencial": 0,
    "Semipresencial": 1,
    "EaD": 2,
}
_CURSOS_VEDADOS_EAD_2025_RE = re.compile(
    r"\b(DIREITO|ENFERMAGEM|ODONTOLOGIA|PSICOLOGIA)\b|\bMEDICINA\b(?!\s+VETERINARIA\b)"
)
NOTA_QUALIDADE_EAD = (
    "Atenção: os conceitos CPC e ENADE exibidos referem-se ao curso-matriz (CO_CURSO) "
    "no INEP/e-MEC, não ao polo local."
)
ALERTA_MARCO_EAD_2025 = (
    "Aviso regulatório (Decreto nº 12.456/2025 — Novo Marco EaD): este curso integra a "
    "lista de áreas vedadas à oferta EaD (Direito, Medicina, Enfermagem, Odontologia e "
    "Psicologia). Confirme a modalidade vigente no Portal e-MEC."
)


def _fold_text(value: str) -> str:
    cleaned = " ".join(value.strip().upper().split())
    nfkd = unicodedata.normalize("NFKD", cleaned)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _q2(value: Decimal) -> Decimal:
    return value.quantize(_SCORE_QUANT, rounding=ROUND_HALF_UP)


def _dec(value: float | int | str) -> Decimal:
    return Decimal(str(value))


def _calcular_mediana(valores: list[Decimal]) -> Decimal | None:
    if not valores:
        return None
    ordered = sorted(valores)
    n = len(ordered)
    mid = n // 2
    if n % 2 == 1:
        return _q2(ordered[mid])
    return _q2((ordered[mid - 1] + ordered[mid]) / _TWO)


class ProuniEnemEdicaoInput(StrictZeroPIIModel):
    """Notas de uma edição do ENEM (até 2 edições mais recentes) para o ProUni."""

    ano: int = Field(ge=2010, le=2030, description="Ano da edição do ENEM.")
    linguagens: Decimal = Field(ge=Decimal("0"), le=Decimal("1000"))
    humanas: Decimal = Field(ge=Decimal("0"), le=Decimal("1000"))
    natureza: Decimal = Field(ge=Decimal("0"), le=Decimal("1000"))
    matematica: Decimal = Field(ge=Decimal("0"), le=Decimal("1000"))
    redacao: Decimal = Field(ge=Decimal("0"), le=Decimal("1000"))
    treineiro: bool = Field(
        default=False,
        description="Edições realizadas como treineiro são descartadas pelo ProUni.",
    )

    @field_validator("linguagens", "humanas", "natureza", "matematica", "redacao", mode="before")
    @classmethod
    def _reject_bool_score(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("Nota ENEM não pode ser booleana.")
        return value


class ProuniOfertasInput(StrictZeroPIIModel):
    """Entrada anônima para consulta e comparação de ofertas/cortes históricos ProUni."""

    uf: str = Field(
        min_length=2,
        max_length=2,
        description="Sigla da UF obrigatória (AC..TO).",
    )
    edicoes_enem: list[ProuniEnemEdicaoInput] = Field(
        default_factory=list,
        max_length=2,
        description="Até 2 edições do ENEM com notas por área e redação.",
    )
    nota_media_enem: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        le=Decimal("1000"),
        description="Alternativa simplificada: média simples das 5 provas.",
    )
    nota_redacao_enem: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        le=Decimal("1000"),
        description="Nota de redação opcional quando informada apenas a média simples.",
    )
    perfil_escolar: PerfilEscolarProuni = Field(
        default="escola_publica_integral",
        description="Perfil de histórico escolar (6 faixas da Lei nº 14.350/2022).",
    )
    ppi: bool = Field(default=False)
    pcd: bool = Field(default=False)
    cota_aplicavel: CotaAplicavelProuni = Field(
        default="AC",
        description="Modalidade de cota para simulação em cascata AC → Cota (Dec. 12.917/2026).",
    )
    curso_busca: str = Field(default="", max_length=120)
    municipio_busca: str = Field(default="", max_length=120)
    ies_busca: str = Field(default="", max_length=120)
    tipo_bolsa: TipoBolsaFiltro = Field(default="todas")
    modalidade_ensino: ModalidadeEnsinoFiltro = Field(default="todas")
    turno: str = Field(default="", max_length=60)
    ocultar_alerta_regularidade: bool = Field(default=False)
    somente_com_corte: bool = Field(default=False)
    limite: int = Field(default=30, ge=1, le=200)
    competencia: str = Field(default="2027-01")

    @field_validator("nota_media_enem", "nota_redacao_enem", mode="before")
    @classmethod
    def _reject_bool_optional_score(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("Nota ENEM não pode ser booleana.")
        return value

    @field_validator("uf")
    @classmethod
    def _validate_uf(cls, value: str) -> str:
        uf_up = value.strip().upper()
        if uf_up not in ALL_BR_UFS:
            raise ValueError(f"UF inválida para consulta ProUni: {value!r}.")
        return uf_up

    @model_validator(mode="after")
    def _validate_edicoes_unicas(self) -> ProuniOfertasInput:
        anos = [ed.ano for ed in self.edicoes_enem]
        if len(anos) != len(set(anos)):
            raise ValueError("Informe no máximo uma entrada por ano de edição do ENEM.")
        return self


class VetorDesempateProuni(BaseModel):
    """Vetor oficial de desempate (Portaria Normativa MEC nº 1/2015, art. 12, § 3º)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    redacao: Decimal | None = None
    linguagens: Decimal | None = None
    matematica: Decimal | None = None
    natureza: Decimal | None = None
    humanas: Decimal | None = None
    ordem_oficial: list[str] = Field(
        default_factory=lambda: ["redacao", "linguagens", "matematica", "natureza", "humanas"]
    )


class ComparativoCascataProuni(BaseModel):
    """Comparativo AC → Cota aplicável sob o regime em cascata (Decreto nº 12.917/2026)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    via_ac_situacao: SituacaoReferenciaProuni
    via_ac_mediana: Decimal | None
    via_cota: Literal["PPI", "PCD"]
    via_cota_situacao: SituacaoReferenciaProuni
    via_cota_mediana: Decimal | None
    via_mais_acessivel: Literal["AC", "PPI", "PCD", "sem_corte"]


class ResultadoOfertaProuni(BaseModel):
    """Oferta ProUni comparada contra a série histórica de cortes por chamada."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    co_ies: int
    co_curso: int
    ies_sigla: str
    ies_nome: str
    curso: str
    campus: str
    municipio: str
    uf: str
    grau: str
    turno: str
    modalidade_ensino: str
    tipo_bolsa: Literal["integral_100", "parcial_50"]
    modalidade_concorrencia: str
    modalidade_avaliada: str = "AC"
    vagas_ult_edicao: int
    oferta_micro: bool
    n_semestres_ofertados: int
    n_semestres_com_corte: int
    cortes_por_edicao: dict[str, Decimal | None]
    cortes_chamada_2_por_edicao: dict[str, Decimal | None] = Field(default_factory=dict)
    cortes_lista_espera_por_edicao: dict[str, Decimal | None] = Field(default_factory=dict)
    corte_min: Decimal | None
    corte_mediana: Decimal | None
    corte_max: Decimal | None
    margem_vs_mediana: Decimal | None
    situacao_referencia: SituacaoReferenciaProuni
    taxa_ocupacao_ult_edicao_pct: Decimal | None = None
    risco_nao_formacao_turma: bool = False
    processo_seletivo_proprio: bool = False
    comparativo_cascata: ComparativoCascataProuni | None = None
    n_polos_ead: int | None = None
    nota_qualidade_ead: str | None = None
    alerta_marco_ead_2025: str | None = None
    qualidade_emec: IndicadoresQualidadeEmec | None = None
    pe_de_meia_licenciaturas: PeDeMeiaBadge | None = None


class ProuniOfertasResult(BaseModel):
    """Resposta estruturada e determinística do motor de ofertas históricas ProUni."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["ok", "awaiting_snapshot"]
    competencia: str
    uf: str
    catalogo_origem: str
    catalogo_sha256: str
    edicoes_catalogo: list[str]
    modalidades_cobertas: list[str]
    regime_cotas_por_edicao: dict[str, str]
    melhor_edicao_ano: int | None
    media_simples_selecionada: Decimal | None
    atende_piso_enem: bool
    vetor_desempate: VetorDesempateProuni
    edicoes_validas: list[int]
    edicoes_descartadas: list[str]
    total_ofertas_filtradas: int
    ofertas: list[ResultadoOfertaProuni]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    cross_links: list[CrossLink]
    aviso_legal: str


def _resolver_nota_candidato(
    entrada: ProuniOfertasInput,
    nota_min: Decimal,
) -> tuple[
    int | None,
    Decimal | None,
    bool,
    VetorDesempateProuni,
    list[int],
    list[str],
]:
    edicoes_validas: list[int] = []
    edicoes_descartadas: list[str] = []

    if entrada.edicoes_enem:
        candidatos: list[
            tuple[
                tuple[Decimal, Decimal, Decimal, Decimal, Decimal, Decimal, int],
                ProuniEnemEdicaoInput,
                Decimal,
            ]
        ] = []
        for ed in entrada.edicoes_enem:
            if ed.treineiro:
                edicoes_descartadas.append(f"ENEM {ed.ano}: descartado (edição como treineiro).")
                continue
            if ed.redacao <= Decimal("0"):
                edicoes_descartadas.append(
                    f"ENEM {ed.ano}: descartado (redação zerada — exige-se > 0)."
                )
                continue
            soma_exata = ed.linguagens + ed.humanas + ed.natureza + ed.matematica + ed.redacao
            media = _q2(soma_exata / _FIVE)
            edicoes_validas.append(ed.ano)
            tie_key = (
                soma_exata,
                ed.redacao,
                ed.linguagens,
                ed.matematica,
                ed.natureza,
                ed.humanas,
                ed.ano,
            )
            candidatos.append((tie_key, ed, media))
        if not candidatos:
            return (
                None,
                None,
                False,
                VetorDesempateProuni(),
                sorted(edicoes_validas),
                edicoes_descartadas,
            )
        _, best_ed, best_media = max(candidatos, key=lambda x: x[0])
        atende_piso = best_media >= nota_min
        vetor = VetorDesempateProuni(
            redacao=_q2(best_ed.redacao),
            linguagens=_q2(best_ed.linguagens),
            matematica=_q2(best_ed.matematica),
            natureza=_q2(best_ed.natureza),
            humanas=_q2(best_ed.humanas),
        )
        return (
            best_ed.ano,
            best_media,
            atende_piso,
            vetor,
            sorted(edicoes_validas),
            edicoes_descartadas,
        )

    if entrada.nota_media_enem is not None:
        if entrada.nota_redacao_enem is not None and entrada.nota_redacao_enem <= Decimal("0"):
            edicoes_descartadas.append("Média direta descartada (redação zerada — exige-se > 0).")
            return None, None, False, VetorDesempateProuni(), [], edicoes_descartadas
        media = _q2(entrada.nota_media_enem)
        atende_piso = media >= nota_min
        vetor = VetorDesempateProuni(
            redacao=_q2(entrada.nota_redacao_enem)
            if entrada.nota_redacao_enem is not None
            else None
        )
        return None, media, atende_piso, vetor, [], edicoes_descartadas

    return None, None, False, VetorDesempateProuni(), [], edicoes_descartadas


def _classificar_situacao(
    media: Decimal | None,
    corte_min: Decimal | None,
    corte_max: Decimal | None,
) -> SituacaoReferenciaProuni:
    if media is None or corte_min is None:
        return "sem_corte_historico"
    if media < corte_min:
        if media >= corte_min - _MARGEM_PROXIMO_PISO:
            return "proximo_ao_piso"
        return "abaixo_faixa_historica"
    if corte_max is not None and media > corte_max:
        return "acima_faixa_historica"
    return "na_faixa_historica"


def _base_citacoes() -> list[LegalCitation]:
    return [
        LegalCitation(
            norma="Lei nº 11.096/2005",
            dispositivo="arts. 1º e 2º",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2005/lei/l11096.htm",
        ),
        LegalCitation(
            norma="Lei nº 14.350/2022",
            dispositivo="6 faixas de prioridade escolar, cotas e comprovação",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2022/lei/l14350.htm",
        ),
        LegalCitation(
            norma="Decreto nº 12.917, de 31/03/2026",
            dispositivo="concorrência em cascata (AC → cotas PPI/PcD a partir de 2026/2)",
        ),
        LegalCitation(
            norma="Portaria Normativa MEC nº 1/2015",
            dispositivo="art. 12, § 3º (desempate Redação > LC > MT > CN > CH)",
        ),
        LegalCitation(
            norma="Lei nº 10.861/2004 (SINAES)",
            dispositivo="indicadores de qualidade ENADE/Enamed, CPC e IGC",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l10861.htm",
        ),
    ]


def _base_passos() -> list[ActionStep]:
    return [
        ActionStep(
            ordem=1,
            canal="Portal Acesso Único (MEC)",
            acao=(
                "Confirmar ofertas vigentes, turno, modalidade de ensino e eventuais "
                "requisitos adicionais de seleção própria no edital da IES."
            ),
            url_oficial="https://acessounico.mec.gov.br/prouni",
        ),
        ActionStep(
            ordem=2,
            canal="Portal e-MEC",
            acao=(
                "Conferir regularidade institucional e conceitos IGC/CPC/ENADE antes da matrícula."
            ),
            url_oficial="https://emec.mec.gov.br",
        ),
    ]


def _base_cross_links() -> list[CrossLink]:
    return [
        CrossLink(
            projeto="estudante-br",
            ferramenta="Elegibilidade ProUni (100%/50%)",
            descricao="Valide teto de renda per capita, prioridade legal e cotas.",
            url="#prouni",
        ),
        CrossLink(
            projeto="estudante-br",
            ferramenta="FIES / ProUni 50% + FIES 50%",
            descricao="Simule financiamento dos 50% restantes para bolsas parciais.",
            url="#fies",
        ),
    ]


def _build_alerts(
    entrada: ProuniOfertasInput,
    modalidades_cobertas: list[str],
    atende_piso: bool,
    media: Decimal | None,
    nota_min: Decimal,
    regime_cotas: dict[str, str],
) -> list[str]:
    alertas: list[str] = []
    if media is not None and not atende_piso:
        alertas.append(
            f"Média simples ({media:.2f}) abaixo do piso legal de {nota_min:.2f} pontos do ProUni."
        )
    if entrada.perfil_escolar not in {"escola_publica_integral", "professor_rede_publica"}:
        alertas.append(
            "Atenção à ordem legal de prioridade (Lei nº 14.350/2022 — 6 faixas): "
            "perfis fora de escola pública integral concorrem após faixas prioritárias "
            "quando há disputa pela mesma bolsa."
        )
    if (entrada.ppi or entrada.cota_aplicavel == "PPI") and "PPI" not in modalidades_cobertas:
        alertas.append(
            "Escopo MVP: o snapshot carregado contém apenas cortes de Ampla Concorrência (AC); "
            "séries históricas de cotas PPI serão incluídas após resposta oficial LAI (v0.16.0)."
        )
    if (entrada.pcd or entrada.cota_aplicavel == "PCD") and "PCD" not in modalidades_cobertas:
        alertas.append(
            "Escopo MVP: o snapshot carregado contém apenas cortes de Ampla Concorrência (AC); "
            "séries históricas de cotas PcD serão incluídas após resposta oficial LAI (v0.16.0)."
        )
    if "fila_exclusiva" in regime_cotas.values() and "cascata_ac" in regime_cotas.values():
        alertas.append(
            "Nota metodológica: o Decreto nº 12.917/2026 mudou as cotas PPI/PcD de fila "
            "exclusiva (até 2026-1) para cascata AC → cotas (a partir de 2026-2)."
        )
    return alertas


def consultar_prouni_ofertas_com_shard(
    entrada: ProuniOfertasInput,
    shard: dict[str, Any],
    *,
    catalogo_origem: str,
    catalogo_sha256: str,
    regime_cotas_por_edicao: Mapping[str, str] | None = None,
) -> ProuniOfertasResult:
    """Executa consulta determinística sobre um shard prouni-uf-v1 já carregado e verificado."""
    params = load_params(entrada.competencia)
    nota_min = Decimal(params.prouni.nota_minima_enem_media)
    pm_cfg = params.pe_de_meia_licenciaturas

    melhor_ano, media, atende_piso, vetor, ed_validas, ed_desc = _resolver_nota_candidato(
        entrada, nota_min
    )
    edicoes_cat: list[str] = [str(e) for e in shard.get("edicoes", [])]
    mod_cobertas: list[str] = [str(m) for m in shard.get("modalidades_cobertas", [])]
    regime_cotas = (
        dict(regime_cotas_por_edicao)
        if regime_cotas_por_edicao is not None
        else {ed: ("fila_exclusiva" if ed <= "2026-1" else "cascata_ac") for ed in edicoes_cat}
    )

    alertas = _build_alerts(entrada, mod_cobertas, atende_piso, media, nota_min, regime_cotas)
    if params.meta.provisional and params.meta.nota_provisoria:
        alertas.append(params.meta.nota_provisoria)

    tables = shard.get("tables", {})
    t_cursos: list[str] = tables.get("cursos", [])
    t_sigla: list[str] = tables.get("ies_sigla", [])
    t_nome: list[str] = tables.get("ies_nome", [])
    t_campi: list[str] = tables.get("campi", [])
    t_mun: list[str] = tables.get("municipios", [])
    t_graus: list[str] = tables.get("graus", [])
    t_turnos: list[str] = tables.get("turnos", [])
    t_ensino: list[str] = tables.get("ensino", [])
    t_mods: list[str] = tables.get("mod_codigos", ["AC"])

    curso_f = _fold_text(entrada.curso_busca)
    mun_f = _fold_text(entrada.municipio_busca)
    ies_f = _fold_text(entrada.ies_busca)
    turno_f = _fold_text(entrada.turno)

    target_mod = "AC"
    mod_idx_str = "0"
    if "AC" in t_mods:
        mod_idx_str = str(t_mods.index("AC"))
    elif t_mods:
        target_mod = t_mods[0]

    uf_shard = str(shard.get("uf", entrada.uf)).upper()
    avaliadas: list[ResultadoOfertaProuni] = []

    for row in shard.get("ofertas", []):
        co_ies, co_curso, ci, si, ni, cpi, mi, gi, ti, ei, tp_raw, serie = row
        tipo_bolsa: Literal["integral_100", "parcial_50"] = (
            "integral_100" if tp_raw == "I" else "parcial_50"
        )
        if entrada.tipo_bolsa != "todas" and entrada.tipo_bolsa != tipo_bolsa:
            continue

        ensino_str = t_ensino[ei]
        if entrada.modalidade_ensino != "todas" and ensino_str != entrada.modalidade_ensino:
            continue

        curso_str = t_cursos[ci]
        if curso_f and curso_f not in _fold_text(curso_str):
            continue

        mun_str = t_mun[mi]
        if mun_f and mun_f not in _fold_text(mun_str):
            continue

        sigla_str = t_sigla[si]
        nome_str = t_nome[ni]
        if ies_f and ies_f not in _fold_text(f"{sigla_str} {nome_str}"):
            continue

        turno_str = t_turnos[ti]
        if turno_f and turno_f not in _fold_text(turno_str):
            continue

        qual_emec = build_qualidade_emec(int(co_ies), int(co_curso), shard)
        if (
            entrada.ocultar_alerta_regularidade
            and qual_emec is not None
            and qual_emec.status_qualidade == "alerta_regularidade"
        ):
            continue

        c1_vec: list[Any] = serie.get("cortes_chamada_1", {}).get(mod_idx_str, [])
        sem_idxs: list[int] = serie.get("semestres_ofertados", {}).get(mod_idx_str, [])
        vagas_ult = int(serie.get("vagas_ult_edicao", {}).get(mod_idx_str, 0))

        cortes_por_edicao: dict[str, Decimal | None] = {}
        cortes_validos: list[Decimal] = []
        for idx_ed, ed_label in enumerate(edicoes_cat):
            raw_c = c1_vec[idx_ed] if idx_ed < len(c1_vec) else None
            if raw_c is None:
                cortes_por_edicao[ed_label] = None
            else:
                dec_c = _q2(_dec(raw_c))
                cortes_por_edicao[ed_label] = dec_c
                cortes_validos.append(dec_c)

        if entrada.somente_com_corte and not cortes_validos:
            continue

        corte_min = min(cortes_validos) if cortes_validos else None
        corte_max = max(cortes_validos) if cortes_validos else None
        corte_mediana = _calcular_mediana(cortes_validos)
        margem_med = (
            _q2(media - corte_mediana)
            if (media is not None and corte_mediana is not None)
            else None
        )
        situacao = _classificar_situacao(media, corte_min, corte_max)

        cortes_c2_por_edicao: dict[str, Decimal | None] = {}
        c2_map_raw = serie.get("cortes_chamada_2")
        if isinstance(c2_map_raw, dict) and mod_idx_str in c2_map_raw:
            c2_vec = c2_map_raw[mod_idx_str]
            for idx_ed, ed_label in enumerate(edicoes_cat):
                raw_c2 = c2_vec[idx_ed] if idx_ed < len(c2_vec) else None
                cortes_c2_por_edicao[ed_label] = _q2(_dec(raw_c2)) if raw_c2 is not None else None

        cortes_cl_por_edicao: dict[str, Decimal | None] = {}
        cl_map_raw = serie.get("cortes_lista_espera")
        if isinstance(cl_map_raw, dict) and mod_idx_str in cl_map_raw:
            cl_vec = cl_map_raw[mod_idx_str]
            for idx_ed, ed_label in enumerate(edicoes_cat):
                raw_cl = cl_vec[idx_ed] if idx_ed < len(cl_vec) else None
                cortes_cl_por_edicao[ed_label] = _q2(_dec(raw_cl)) if raw_cl is not None else None

        taxa_ocup_pct: Decimal | None = None
        risco_nao_form = False
        oc_map_raw = serie.get("ocupacao")
        if isinstance(oc_map_raw, dict) and mod_idx_str in oc_map_raw:
            oc_vec = oc_map_raw[mod_idx_str]
            if isinstance(oc_vec, list) and len(oc_vec) == len(edicoes_cat) and oc_vec:
                last_pair = oc_vec[-1]
                if isinstance(last_pair, list) and len(last_pair) == 2:
                    oft_val, ocp_val = last_pair
                    if oft_val is not None and ocp_val is not None:
                        oft_i = int(oft_val)
                        ocp_i = int(ocp_val)
                        if oft_i > 0:
                            taxa_ocup_pct = _q2(Decimal(ocp_i) * Decimal("100") / Decimal(oft_i))
                        if ocp_i == 0:
                            risco_nao_form = True

        sel_proprio = bool(int(serie.get("sel_proprio") or 0) == 1)

        comparativo_cascata: ComparativoCascataProuni | None = None
        modalidade_avaliada = target_mod
        if entrada.cota_aplicavel in {"PPI", "PCD"} and entrada.cota_aplicavel in t_mods:
            cota_code: Literal["PPI", "PCD"] = entrada.cota_aplicavel
            cota_idx_str = str(t_mods.index(cota_code))
            c1_all = serie.get("cortes_chamada_1", {})
            if isinstance(c1_all, dict) and cota_idx_str in c1_all:
                cota_vec = c1_all[cota_idx_str]
                cota_validos = [_q2(_dec(v)) for v in cota_vec[: len(edicoes_cat)] if v is not None]
                cota_min = min(cota_validos) if cota_validos else None
                cota_max = max(cota_validos) if cota_validos else None
                cota_med = _calcular_mediana(cota_validos)
                cota_sit = _classificar_situacao(media, cota_min, cota_max)
                via_mais: Literal["AC", "PPI", "PCD", "sem_corte"]
                if corte_mediana is None and cota_med is None:
                    via_mais = "sem_corte"
                elif corte_mediana is None:
                    via_mais = cota_code
                elif cota_med is None:
                    via_mais = "AC"
                elif cota_med < corte_mediana:
                    via_mais = cota_code
                else:
                    via_mais = "AC"
                comparativo_cascata = ComparativoCascataProuni(
                    via_ac_situacao=situacao,
                    via_ac_mediana=corte_mediana,
                    via_cota=cota_code,
                    via_cota_situacao=cota_sit,
                    via_cota_mediana=cota_med,
                    via_mais_acessivel=via_mais,
                )
                if via_mais in {"PPI", "PCD"}:
                    modalidade_avaliada = via_mais

        n_polos_ead: int | None = None
        nota_qualidade_ead: str | None = None
        alerta_marco_ead_2025: str | None = None
        if ensino_str == "EaD":
            raw_polos = serie.get("polos_ead")
            if isinstance(raw_polos, list):
                n_polos_ead = len(raw_polos)
            nota_qualidade_ead = NOTA_QUALIDADE_EAD
            if _CURSOS_VEDADOS_EAD_2025_RE.search(_fold_text(curso_str)):
                alerta_marco_ead_2025 = ALERTA_MARCO_EAD_2025

        grau_str = t_graus[gi]
        pe_de_meia: PeDeMeiaBadge | None = None
        if media is not None:
            pe_de_meia = build_pe_de_meia_licenciaturas_badge(
                grau=grau_str,
                media_simples=media,
                elegivel_base=atende_piso,
                pm_cfg=pm_cfg,
                modalidade_ensino=ensino_str,
            )

        avaliadas.append(
            ResultadoOfertaProuni(
                co_ies=int(co_ies),
                co_curso=int(co_curso),
                ies_sigla=sigla_str,
                ies_nome=nome_str,
                curso=curso_str,
                campus=t_campi[cpi],
                municipio=mun_str,
                uf=uf_shard,
                grau=grau_str,
                turno=turno_str,
                modalidade_ensino=ensino_str,
                tipo_bolsa=tipo_bolsa,
                modalidade_concorrencia=target_mod,
                modalidade_avaliada=modalidade_avaliada,
                vagas_ult_edicao=vagas_ult,
                oferta_micro=vagas_ult <= 2,
                n_semestres_ofertados=len(sem_idxs),
                n_semestres_com_corte=len(cortes_validos),
                cortes_por_edicao=cortes_por_edicao,
                cortes_chamada_2_por_edicao=cortes_c2_por_edicao,
                cortes_lista_espera_por_edicao=cortes_cl_por_edicao,
                corte_min=corte_min,
                corte_mediana=corte_mediana,
                corte_max=corte_max,
                margem_vs_mediana=margem_med,
                situacao_referencia=situacao,
                taxa_ocupacao_ult_edicao_pct=taxa_ocup_pct,
                risco_nao_formacao_turma=risco_nao_form,
                processo_seletivo_proprio=sel_proprio,
                comparativo_cascata=comparativo_cascata,
                n_polos_ead=n_polos_ead,
                nota_qualidade_ead=nota_qualidade_ead,
                alerta_marco_ead_2025=alerta_marco_ead_2025,
                qualidade_emec=qual_emec,
                pe_de_meia_licenciaturas=pe_de_meia,
            )
        )

    avaliadas.sort(
        key=lambda o: (
            0 if o.n_semestres_com_corte > 0 else 1,
            _ENSINO_ORDER.get(o.modalidade_ensino, 9),
            _SITUACAO_ORDER[o.situacao_referencia],
            abs(o.margem_vs_mediana) if o.margem_vs_mediana is not None else Decimal("9999"),
            1 if o.oferta_micro else 0,
            o.curso,
            o.ies_sigla,
            o.campus,
            o.turno,
            o.tipo_bolsa,
            o.co_ies,
            o.co_curso,
        )
    )

    total_filtradas = len(avaliadas)
    recorte = avaliadas[: entrada.limite]
    return ProuniOfertasResult(
        status="ok",
        competencia=params.meta.competencia,
        uf=uf_shard,
        catalogo_origem=catalogo_origem,
        catalogo_sha256=catalogo_sha256,
        edicoes_catalogo=edicoes_cat,
        modalidades_cobertas=mod_cobertas,
        regime_cotas_por_edicao=regime_cotas,
        melhor_edicao_ano=melhor_ano,
        media_simples_selecionada=media,
        atende_piso_enem=atende_piso,
        vetor_desempate=vetor,
        edicoes_validas=ed_validas,
        edicoes_descartadas=ed_desc,
        total_ofertas_filtradas=total_filtradas,
        ofertas=recorte,
        alertas=alertas,
        citacoes_legais=_base_citacoes(),
        passos=_base_passos(),
        cross_links=_base_cross_links(),
        aviso_legal=AVISO_LEGAL_ACESSO,
    )


def consultar_prouni_ofertas(
    entrada: ProuniOfertasInput,
    *,
    catalog_path: Path | None = None,
    cache_dir: Path | None = None,
) -> ProuniOfertasResult:
    """Carrega manifesto/shard estadual ProUni (SHA-256 verificado) e consulta ofertas."""
    if catalog_path is None:
        manifest = load_prouni_manifest(cache_dir=cache_dir)
        if manifest.status == "awaiting_snapshot":
            params = load_params(entrada.competencia)
            nota_min = Decimal(params.prouni.nota_minima_enem_media)
            melhor_ano, media, atende_piso, vetor, ed_validas, ed_desc = _resolver_nota_candidato(
                entrada, nota_min
            )
            alertas = [
                "Catálogo empírico ProUni ainda aguarda primeira compilação oficial "
                "(status=awaiting_snapshot). Nenhum corte histórico foi inventado; "
                "use a calculadora de elegibilidade em /prouni/ ou aguarde o snapshot LAI."
            ]
            alertas.extend(_build_alerts(entrada, [], atende_piso, media, nota_min, {}))
            return ProuniOfertasResult(
                status="awaiting_snapshot",
                competencia=params.meta.competencia,
                uf=entrada.uf,
                catalogo_origem="embutido:awaiting_snapshot",
                catalogo_sha256="",
                edicoes_catalogo=[],
                modalidades_cobertas=[],
                regime_cotas_por_edicao={},
                melhor_edicao_ano=melhor_ano,
                media_simples_selecionada=media,
                atende_piso_enem=atende_piso,
                vetor_desempate=vetor,
                edicoes_validas=ed_validas,
                edicoes_descartadas=ed_desc,
                total_ofertas_filtradas=0,
                ofertas=[],
                alertas=alertas,
                citacoes_legais=_base_citacoes(),
                passos=_base_passos(),
                cross_links=_base_cross_links(),
                aviso_legal=AVISO_LEGAL_ACESSO,
            )
        regime = dict(manifest.regime_cotas_por_edicao)
    else:
        regime = None

    shard, entry, origem = load_prouni_uf(
        entrada.uf, catalog_path=catalog_path, cache_dir=cache_dir
    )
    return consultar_prouni_ofertas_com_shard(
        entrada,
        shard,
        catalogo_origem=origem,
        catalogo_sha256=entry.sha256 or "",
        regime_cotas_por_edicao=regime,
    )


__all__ = [
    "ALL_BR_UFS",
    "ComparativoCascataProuni",
    "CotaAplicavelProuni",
    "ModalidadeEnsinoFiltro",
    "ProuniEnemEdicaoInput",
    "ProuniOfertasInput",
    "ProuniOfertasResult",
    "ResultadoOfertaProuni",
    "SituacaoReferenciaProuni",
    "TipoBolsaFiltro",
    "VetorDesempateProuni",
    "consultar_prouni_ofertas",
    "consultar_prouni_ofertas_com_shard",
]
