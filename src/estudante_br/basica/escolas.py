"""Consulta determinística e offline ao catálogo estadual de Escolas (Censo + IDEB + ENEM)."""

from __future__ import annotations

import math
import unicodedata
from collections import defaultdict
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Literal, TypeGuard

from pydantic import BaseModel, ConfigDict, Field, model_validator

from estudante_br.core.citations import AVISO_LEGAL_CATALOGOS, LegalCitation
from estudante_br.core.snapshot import EscolasUfEntry, load_escolas_uf
from estudante_br.core.zero_pii import StrictZeroPIIModel

RedeEscolaFiltro = Literal["todas", "federal", "estadual", "municipal", "privada"]
EtapaEscolaFiltro = Literal[
    "todas",
    "creche",
    "pre_escola",
    "fund_ai",
    "fund_af",
    "medio",
    "eja",
    "profissional",
    "especial",
    "noturno",
    "integral",
]
LocalizacaoFiltro = Literal["todas", "urbana", "rural"]
OrdenacaoEscola = Literal["relevancia", "ideb_em", "ideb_af", "ideb_ai", "matriculas", "nome"]
FaixaIdebEm = Literal["ate_3_9", "4_0_a_4_9", "5_0_a_5_9", "6_0_ou_mais", "sem_ideb_em"]
EnemStatusEscola = Literal[
    "disponivel",
    "sem_dados_enem_no_shard",
    "sem_ensino_medio",
    "amostra_insuficiente",
]
DeltaParesStatus = Literal["ok", "pares_insuficientes"]
DeltaDirecao = Literal["acima", "abaixo", "na_mediana"]

ENEM_ESCOLAS_FORMAT = "col_delta_p50_iqr_v1"
ENEM_ESCOLAS_AREAS: tuple[str, ...] = ("CN", "CH", "LC", "MT", "RED")
ENEM_ESCOLAS_ALLOWED_YEARS: tuple[str, ...] = ("2024", "2025")
MIN_ENEM_ESCOLA_N = 10
MIN_PEER_GROUP_ESCOLAS = 5

_ALLOWED_ENEM_KEYS: frozenset[str] = frozenset(
    {"format", "min_n", "areas", "red_inclui_zeros", "anos"}
)
_ALLOWED_ENEM_BLOCK_KEYS: frozenset[str] = frozenset({"e", "n", "c"})

FAIXA_IDEB_EM_LABELS: dict[FaixaIdebEm, str] = {
    "ate_3_9": "IDEB EM < 4,0",
    "4_0_a_4_9": "IDEB EM 4,0\u20134,9",
    "5_0_a_5_9": "IDEB EM 5,0\u20135,9",
    "6_0_ou_mais": "IDEB EM ≥ 6,0",
    "sem_ideb_em": "Sem IDEB EM 2025",
}

_REDE_PLURAL_LABELS: dict[str, str] = {
    "federal": "federais",
    "estadual": "estaduais",
    "municipal": "municipais",
    "privada": "privadas",
}

_UF_PREP: dict[str, str] = {
    "AC": "do AC",
    "AL": "de AL",
    "AM": "do AM",
    "AP": "do AP",
    "BA": "da BA",
    "CE": "do CE",
    "DF": "do DF",
    "ES": "do ES",
    "GO": "de GO",
    "MA": "do MA",
    "MG": "de MG",
    "MS": "do MS",
    "MT": "do MT",
    "PA": "do PA",
    "PB": "da PB",
    "PE": "de PE",
    "PI": "do PI",
    "PR": "do PR",
    "RJ": "do RJ",
    "RN": "do RN",
    "RO": "de RO",
    "RR": "de RR",
    "RS": "do RS",
    "SC": "de SC",
    "SE": "de SE",
    "SP": "de SP",
    "TO": "do TO",
}

NOTA_METODOLOGICA_RED_ZEROS = (
    "Redação inclui notas zero e em branco dos estudantes presentes nas 4 provas objetivas "
    "(exibida apenas quando há ao menos 10 redações válidas)."
)

AVISO_LGPD_ENEM_ESCOLAS = (
    "Nos microdados do ENEM 2024\u20132025, os resultados por código INEP da escola (CO_ESCOLA) "
    "não são vinculados ao questionário socioeconômico individual dos participantes "
    "(desacoplamento LGPD/INEP)."
)

_REDE_BY_CODE: dict[int, Literal["federal", "estadual", "municipal", "privada"]] = {
    1: "federal",
    2: "estadual",
    3: "municipal",
    4: "privada",
}
_CODE_BY_REDE: dict[str, int] = {v: k for k, v in _REDE_BY_CODE.items()}

_LOC_BY_CODE: dict[int, Literal["urbana", "rural"]] = {
    1: "urbana",
    2: "rural",
}
_CODE_BY_LOC: dict[str, int] = {v: k for k, v in _LOC_BY_CODE.items()}

ETAPA_BIT_LABELS: tuple[tuple[str, int, str], ...] = (
    ("creche", 1, "Creche"),
    ("pre_escola", 2, "Pré-escola"),
    ("fund_ai", 4, "Fundamental Anos Iniciais"),
    ("fund_af", 8, "Fundamental Anos Finais"),
    ("medio", 16, "Ensino Médio"),
    ("eja", 32, "EJA"),
    ("profissional", 64, "Educação Profissional"),
    ("especial", 128, "Educação Especial"),
    ("noturno", 256, "Turno Noturno"),
    ("integral", 512, "Tempo Integral"),
)
_ETAPA_MASK_BY_KEY: dict[str, int] = {key: bit for key, bit, _ in ETAPA_BIT_LABELS}

RECURSO_BIT_LABELS: tuple[tuple[int, str], ...] = (
    (1, "Sala de Atendimento Educacional Especializado (AEE)"),
    (2, "Acessibilidade física"),
    (4, "Biblioteca ou sala de leitura"),
    (8, "Internet para alunos"),
    (16, "Quadra de esportes"),
    (32, "Alimentação escolar"),
    (64, "Psicólogo escolar"),
    (128, "Assistente social escolar"),
    (256, "Tradutor e intérprete de Libras"),
    (512, "Revisor de Braille"),
)

BIT_MED = 16
BIT_AEE = 1
BIT_ACESSIBILIDADE = 2
BIT_BIBLIOTECA = 4
BIT_INTERNET = 8
BIT_QUADRA = 16
BIT_PSICOLOGO = 64
BIT_ASSIST_SOCIAL = 128


def _is_strict_int(value: Any) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool)


def _div_half_up(numerator: int, denominator: int) -> int:
    """Divisão inteira com arredondamento exato ROUND_HALF_UP (simétrico ao Decimal)."""
    if denominator <= 0:
        raise ValueError("Denominador deve ser positivo.")
    if numerator == 0:
        return 0
    negative = numerator < 0
    abs_num = -numerator if negative else numerator
    q, r = divmod(abs_num, denominator)
    rounded = q + 1 if r * 2 >= denominator else q
    return -rounded if negative else rounded


def _median_int_half_up(values: list[int]) -> int:
    """Mediana inteira de uma lista não vazia com ROUND_HALF_UP para tamanho par."""
    if not values:
        raise ValueError("Não é possível calcular mediana de lista vazia.")
    ordered = sorted(values)
    count = len(ordered)
    mid = count // 2
    if count % 2 == 1:
        return ordered[mid]
    return _div_half_up(ordered[mid - 1] + ordered[mid], 2)


def _format_signed_delta(value: int) -> str:
    if value > 0:
        return f"+{value} pts"
    if value < 0:
        return f"\u2212{abs(value)} pts"
    return "= 0 pts"


def classificar_faixa_ideb_em(ideb_em_2025: float | None) -> FaixaIdebEm:
    """Classifica o IDEB EM 2025 em faixa determinística para comparação entre pares.

    Cortes oficiais adotados no motor:
    - ``sem_ideb_em``: sem IDEB EM 2025 divulgado (``None``)
    - ``ate_3_9``: ``< 4,0``
    - ``4_0_a_4_9``: ``4,0 <= ideb < 5,0``
    - ``5_0_a_5_9``: ``5,0 <= ideb < 6,0``
    - ``6_0_ou_mais``: ``>= 6,0``
    """
    if ideb_em_2025 is None:
        return "sem_ideb_em"
    if (
        isinstance(ideb_em_2025, bool)
        or not isinstance(ideb_em_2025, (int, float))
        or not math.isfinite(ideb_em_2025)
        or ideb_em_2025 <= 0.0
        or ideb_em_2025 > 10.0
    ):
        raise ValueError(f"Valor de IDEB EM inválido: {ideb_em_2025!r}.")
    if ideb_em_2025 < 4.0:
        return "ate_3_9"
    if ideb_em_2025 < 5.0:
        return "4_0_a_4_9"
    if ideb_em_2025 < 6.0:
        return "5_0_a_5_9"
    return "6_0_ou_mais"


def calcular_media_4obj(cn_p50: int, ch_p50: int, lc_p50: int, mt_p50: int) -> int:
    """Calcula média simples das 4 medianas objetivas (CN, CH, LC, MT) com ROUND_HALF_UP."""
    for name, val in (("CN", cn_p50), ("CH", ch_p50), ("LC", lc_p50), ("MT", mt_p50)):
        if not _is_strict_int(val) or val < 0 or val > 1000:
            raise ValueError(f"Mediana inválida para {name}: {val!r}.")
    return _div_half_up(cn_p50 + ch_p50 + lc_p50 + mt_p50, 4)


def decode_enem_escolas_payload(enem_obj: Any) -> dict[str, Any]:
    """Decodifica e valida estritamente payload ``col_delta_p50_iqr_v1`` de ``shard['enem']``."""
    if not isinstance(enem_obj, Mapping):
        raise ValueError("Bloco 'enem' inválido: esperado objeto JSON.")

    keys = set(enem_obj.keys())
    extra_keys = keys - _ALLOWED_ENEM_KEYS
    if extra_keys:
        raise ValueError(f"Chaves não permitidas em shard['enem']: {sorted(extra_keys)}.")
    missing_keys = _ALLOWED_ENEM_KEYS - keys
    if missing_keys:
        raise ValueError(f"Chaves obrigatórias ausentes em shard['enem']: {sorted(missing_keys)}.")

    fmt = enem_obj["format"]
    if fmt != ENEM_ESCOLAS_FORMAT:
        raise ValueError(f"Formato ENEM inválido: {fmt!r} (esperado {ENEM_ESCOLAS_FORMAT!r}).")

    min_n = enem_obj["min_n"]
    if not _is_strict_int(min_n) or min_n < MIN_ENEM_ESCOLA_N:
        raise ValueError(f"Violação k-anonymity em shard['enem']: min_n={min_n!r} < 10.")

    areas = enem_obj["areas"]
    if not isinstance(areas, list) or areas != list(ENEM_ESCOLAS_AREAS):
        raise ValueError(
            f"Áreas ENEM inválidas: {areas!r} (esperado {list(ENEM_ESCOLAS_AREAS)!r})."
        )

    red_inclui_zeros = enem_obj["red_inclui_zeros"]
    if red_inclui_zeros is not True:
        raise ValueError(
            f"Campo obrigatório 'red_inclui_zeros' deve ser True: {red_inclui_zeros!r}."
        )

    anos = enem_obj["anos"]
    if not isinstance(anos, Mapping) or not anos:
        raise ValueError("Campo 'anos' ausente ou inválido em shard['enem'].")

    expected_cols = len(ENEM_ESCOLAS_AREAS) * 3
    allowed_years = set(ENEM_ESCOLAS_ALLOWED_YEARS)
    decoded_anos: dict[str, dict[int, dict[str, Any]]] = {}

    for year_key, block in anos.items():
        if not isinstance(year_key, str) or year_key not in allowed_years:
            raise ValueError(
                f"Ano ENEM não permitido em shard['enem']: {year_key!r} "
                f"(permitidos: {list(ENEM_ESCOLAS_ALLOWED_YEARS)})."
            )
        if not isinstance(block, Mapping):
            raise ValueError(f"Bloco ENEM inválido para o ano {year_key}.")
        block_keys = set(block.keys())
        block_extra = block_keys - _ALLOWED_ENEM_BLOCK_KEYS
        if block_extra:
            raise ValueError(
                f"Chaves não permitidas em shard['enem'].anos[{year_key!r}]: {sorted(block_extra)}."
            )
        block_missing = _ALLOWED_ENEM_BLOCK_KEYS - block_keys
        if block_missing:
            raise ValueError(
                f"Chaves obrigatórias ausentes em shard['enem'].anos[{year_key!r}]: "
                f"{sorted(block_missing)}."
            )

        e_col = block["e"]
        n_col = block["n"]
        cols = block["c"]
        if not isinstance(e_col, list) or not isinstance(n_col, list) or not isinstance(cols, list):
            raise ValueError(f"Colunas e/n/c inválidas em shard['enem'].anos[{year_key!r}].")
        row_count = len(e_col)
        if row_count == 0:
            raise ValueError(f"Bloco vazio em shard['enem'].anos[{year_key!r}].")
        if len(n_col) != row_count:
            raise ValueError(
                f"Tamanho divergente entre e ({row_count}) e n ({len(n_col)}) em {year_key}."
            )
        if len(cols) != expected_cols:
            raise ValueError(
                f"Quantidade de colunas inválida em {year_key}.c: {len(cols)} "
                f"(esperado {expected_cols})."
            )
        for c_idx, col in enumerate(cols):
            if not isinstance(col, list) or len(col) != row_count:
                raise ValueError(f"Coluna {c_idx} com tamanho inválido em {year_key}.c.")

        year_records: dict[int, dict[str, Any]] = {}
        co_acc = 0
        for idx in range(row_count):
            delta = e_col[idx]
            if not _is_strict_int(delta) or delta <= 0:
                raise ValueError(
                    f"Delta de código escolar inválido em {year_key}[{idx}]: {delta!r}."
                )
            co_acc = delta if idx == 0 else co_acc + delta
            if co_acc < 10_000_000 or co_acc > 99_999_999:
                raise ValueError(
                    f"Código INEP fora da faixa de 8 dígitos em {year_key}[{idx}]: {co_acc}."
                )

            n_val = n_col[idx]
            if not _is_strict_int(n_val) or n_val < min_n:
                raise ValueError(
                    f"Violação k-anonymity em {year_key}[{idx}] (escola {co_acc}): "
                    f"n={n_val!r} < {min_n}."
                )

            rec: dict[str, Any] = {"n": n_val}
            for area_idx, area_name in enumerate(ENEM_ESCOLAS_AREAS):
                base = area_idx * 3
                p50 = cols[base][idx]
                lo = cols[base + 1][idx]
                hi = cols[base + 2][idx]
                if p50 is None and lo is None and hi is None:
                    if area_idx != 4:
                        raise ValueError(
                            f"Área objetiva {area_name} ausente em {year_key}[{idx}] "
                            f"(escola {co_acc})."
                        )
                    rec[area_name] = None
                    continue
                if p50 is None or lo is None or hi is None:
                    raise ValueError(
                        f"Tripla parcialmente nula em {year_key}[{idx}].{area_name}: "
                        f"p50={p50!r}, lo={lo!r}, hi={hi!r}."
                    )
                if not (_is_strict_int(p50) and _is_strict_int(lo) and _is_strict_int(hi)):
                    raise ValueError(
                        f"Valores não-inteiros em {year_key}[{idx}].{area_name}: "
                        f"p50={p50!r}, lo={lo!r}, hi={hi!r}."
                    )
                if lo < 0 or hi < 0:
                    raise ValueError(
                        f"Deltas IQR negativos em {year_key}[{idx}].{area_name}: lo={lo}, hi={hi}."
                    )
                p25 = p50 - lo
                p75 = p50 + hi
                if p25 < 0 or p25 > p50 or p75 < p50 or p75 > 1000:
                    raise ValueError(
                        f"Faixa IQR inválida em {year_key}[{idx}].{area_name}: "
                        f"p25={p25}, p50={p50}, p75={p75}."
                    )
                rec[area_name] = (p25, p50, p75)

            year_records[co_acc] = rec

        decoded_anos[year_key] = year_records

    return {
        "format": ENEM_ESCOLAS_FORMAT,
        "min_n": min_n,
        "areas": ENEM_ESCOLAS_AREAS,
        "red_inclui_zeros": True,
        "anos": dict(sorted(decoded_anos.items())),
    }


def _fold_text(value: str) -> str:
    cleaned = " ".join(value.strip().upper().split())
    nfkd = unicodedata.normalize("NFKD", cleaned)
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def _decode_mask(mask: int, table: tuple[tuple[int, str], ...]) -> list[str]:
    return [label for bit, label in table if (mask & bit) != 0]


def _decode_etapas(mask: int) -> list[str]:
    return [label for _key, bit, label in ETAPA_BIT_LABELS if (mask & bit) != 0]


class EscolasBuscaInput(StrictZeroPIIModel):
    """Filtros anônimos para busca em escolas de Educação Básica por UF."""

    uf: str = Field(
        min_length=2,
        max_length=2,
        description="Sigla obrigatória da UF (ex.: DF, SP, BA) para shard estadual.",
    )
    municipio_busca: str | None = Field(
        default=None,
        max_length=120,
        description="Filtro textual por município (insensível a acentos).",
    )
    termo_busca: str | None = Field(
        default=None,
        max_length=120,
        description="Busca por nome da escola, bairro ou código INEP.",
    )
    rede: RedeEscolaFiltro = Field(
        default="todas",
        description="Rede: todas, federal, estadual (inclui DF), municipal ou privada.",
    )
    etapa: EtapaEscolaFiltro = Field(
        default="todas",
        description="Etapa/modalidade ou turno/jornada integral.",
    )
    localizacao: LocalizacaoFiltro = Field(
        default="todas",
        description="Localização: todas, urbana ou rural.",
    )
    apenas_aee: bool = Field(
        default=False,
        description="Filtrar escolas com sala de Atendimento Educacional Especializado.",
    )
    apenas_acessibilidade: bool = Field(
        default=False,
        description="Filtrar escolas com recursos de acessibilidade física.",
    )
    apenas_biblioteca: bool = Field(
        default=False,
        description="Filtrar escolas com biblioteca ou sala de leitura.",
    )
    apenas_internet_alunos: bool = Field(
        default=False,
        description="Filtrar escolas com internet disponível para estudantes.",
    )
    apenas_quadra: bool = Field(
        default=False,
        description="Filtrar escolas com quadra de esportes.",
    )
    apenas_apoio_psicossocial: bool = Field(
        default=False,
        description="Filtrar escolas com psicólogo ou assistente social (Lei 13.935/2019).",
    )
    apenas_com_ideb: bool = Field(
        default=False,
        description="Retornar apenas escolas com IDEB observado divulgado.",
    )
    ordenar_por: OrdenacaoEscola = Field(
        default="relevancia",
        description="Ordenação determinística dos resultados.",
    )
    limite: int = Field(
        default=20,
        ge=1,
        le=100,
        description="Quantidade máxima de escolas retornadas.",
    )

    @model_validator(mode="after")
    def _normalize_uf(self) -> EscolasBuscaInput:
        cleaned = self.uf.strip().upper()
        if len(cleaned) != 2 or not cleaned.isalpha():
            raise ValueError("Informe uma sigla de UF válida com 2 letras (ex.: DF, SP, MG).")
        object.__setattr__(self, "uf", cleaned)
        return self


class EnemFaixaArea(BaseModel):
    """Distribuição quartílica (P25, P50, P75) de uma área ENEM da escola."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    p25: int = Field(ge=0, le=1000)
    p50: int = Field(ge=0, le=1000)
    p75: int = Field(ge=0, le=1000)


class EscolaEnemAno(BaseModel):
    """Resultados ENEM agregados da escola em um ano (n >= 10)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    n: int = Field(ge=MIN_ENEM_ESCOLA_N)
    cn: EnemFaixaArea
    ch: EnemFaixaArea
    lc: EnemFaixaArea
    mt: EnemFaixaArea
    red: EnemFaixaArea | None = None
    media_4obj: int = Field(ge=0, le=1000)


class EscolaEnemTendencia(BaseModel):
    """Variação absoluta das medianas (P50) entre ENEM 2024 e ENEM 2025."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    n_2024: int = Field(ge=MIN_ENEM_ESCOLA_N)
    n_2025: int = Field(ge=MIN_ENEM_ESCOLA_N)
    media_4obj_2024: int = Field(ge=0, le=1000)
    media_4obj_2025: int = Field(ge=0, le=1000)
    delta_media_4obj: int
    delta_cn: int
    delta_ch: int
    delta_lc: int
    delta_mt: int
    delta_red: int | None = None


class EscolaEnemDeltaPares(BaseModel):
    """Comparação determinística da escola frente aos pares (UF x Rede x Faixa IDEB EM).

    O benchmark é a mediana inteira (``ROUND_HALF_UP``) do grupo de pares no mesmo ano,
    incluindo a própria escola, exigindo ao menos ``MIN_PEER_GROUP_ESCOLAS`` (5) escolas.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: DeltaParesStatus
    ano_referencia: str
    uf: str
    rede: Literal["federal", "estadual", "municipal", "privada"]
    faixa_ideb_em: FaixaIdebEm
    faixa_ideb_label: str
    peer_count: int = Field(ge=0)
    min_pares_exigido: int = MIN_PEER_GROUP_ESCOLAS
    escola_media_4obj: int = Field(ge=0, le=1000)
    mediana_pares_media_4obj: int | None = None
    delta_media_4obj: int | None = None
    direcao: DeltaDirecao | None = None
    mediana_pares_por_area: dict[str, int | None] = Field(default_factory=dict)
    delta_por_area: dict[str, int | None] = Field(default_factory=dict)
    resumo: str


class EscolaBasicaItem(BaseModel):
    """Resumo institucional anônimo de escola básica no Censo Escolar + IDEB + ENEM."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    co_entidade: int
    escola: str
    municipio: str
    bairro: str | None
    uf: str
    rede: Literal["federal", "estadual", "municipal", "privada"]
    localizacao: Literal["urbana", "rural"]
    etapas: list[str]
    recursos: list[str]
    matriculas_basica: int
    ideb_ai_2025: float | None = None
    ideb_ai_2023: float | None = None
    ideb_af_2025: float | None = None
    ideb_af_2023: float | None = None
    ideb_em_2025: float | None = None
    ideb_em_2023: float | None = None
    ideb_melhor_2025: float | None = None
    possui_ideb: bool = False
    faixa_ideb_em: FaixaIdebEm = "sem_ideb_em"
    enem_status: EnemStatusEscola = "sem_dados_enem_no_shard"
    enem_red_inclui_zeros: bool | None = None
    enem_anos: dict[str, EscolaEnemAno] = Field(default_factory=dict)
    enem_tendencia_2024_2025: EscolaEnemTendencia | None = None
    enem_delta_pares: EscolaEnemDeltaPares | None = None
    enem_delta_pares_por_ano: dict[str, EscolaEnemDeltaPares] = Field(default_factory=dict)


class EscolasBuscaResult(BaseModel):
    """Resultado determinístico da consulta ao shard estadual de Educação Básica."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    uf: str
    origem_catalogo: str
    sha256_shard: str
    ano_censo: int
    ano_ideb: int
    total_escolas_uf: int
    total_escolas_filtradas: int
    total_com_ideb: int = 0
    enem_disponivel_no_shard: bool = False
    enem_anos_disponiveis: list[str] = Field(default_factory=list)
    enem_min_n: int = MIN_ENEM_ESCOLA_N
    enem_red_inclui_zeros: bool = False
    total_com_enem: int = 0
    escolas: list[EscolaBasicaItem]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    aviso_legal: str


def _citacoes_escolas() -> list[LegalCitation]:
    return [
        LegalCitation(
            norma="Lei nº 9.394/1996 (LDB)",
            dispositivo="Art. 4º e Art. 9º, V",
            resumo=(
                "Direito à educação básica obrigatória e coleta nacional oficial do Censo Escolar."
            ),
            url_oficial="https://www.planalto.gov.br/ccivil_03/leis/l9394.htm",
        ),
        LegalCitation(
            norma="Lei nº 13.146/2015 (LBI)",
            dispositivo="Art. 28",
            resumo=(
                "Sistema educacional inclusivo, AEE e acessibilidade arquitetônica e em Libras."
            ),
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2015/lei/l13146.htm",
        ),
        LegalCitation(
            norma="Lei nº 13.935/2019",
            dispositivo="Art. 1º",
            resumo=(
                "Prestação de serviços de psicologia e serviço social nas redes públicas "
                "de educação básica."
            ),
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2019/lei/l13935.htm",
        ),
        LegalCitation(
            norma="Decreto nº 6.094/2007 (Plano de Metas / IDEB)",
            dispositivo="Art. 3º",
            resumo="Cálculo oficial do IDEB pelo INEP a partir de aprovação escolar e SAEB.",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2007-2010/2007/decreto/d6094.htm",
        ),
    ]


def _extract_ideb_max_2025(ideb: list[float | None] | None) -> float | None:
    if not ideb:
        return None
    candidates: list[float] = []
    for idx in (0, 2, 4):
        if idx < len(ideb):
            val = ideb[idx]
            if val is not None:
                candidates.append(float(val))
    if not candidates:
        return None
    return max(candidates)


def _format_peer_group_label(
    uf: str,
    rede: Literal["federal", "estadual", "municipal", "privada"],
    faixa_ideb_em: FaixaIdebEm,
) -> str:
    rede_plural = _REDE_PLURAL_LABELS[rede]
    if uf == "DF" and rede == "estadual":
        rede_plural = "estaduais/distritais"
    prep_uf = _UF_PREP.get(uf, f"de {uf}")
    if faixa_ideb_em == "sem_ideb_em":
        return f"escolas {rede_plural} {prep_uf} sem IDEB EM 2025 divulgado"
    return f"escolas {rede_plural} {prep_uf} na faixa {FAIXA_IDEB_EM_LABELS[faixa_ideb_em]}"


def _build_enem_ano_model(raw_rec: Mapping[str, Any]) -> EscolaEnemAno:
    cn_t = raw_rec["CN"]
    ch_t = raw_rec["CH"]
    lc_t = raw_rec["LC"]
    mt_t = raw_rec["MT"]
    red_t = raw_rec["RED"]
    media_4 = calcular_media_4obj(cn_t[1], ch_t[1], lc_t[1], mt_t[1])
    return EscolaEnemAno(
        n=raw_rec["n"],
        cn=EnemFaixaArea(p25=cn_t[0], p50=cn_t[1], p75=cn_t[2]),
        ch=EnemFaixaArea(p25=ch_t[0], p50=ch_t[1], p75=ch_t[2]),
        lc=EnemFaixaArea(p25=lc_t[0], p50=lc_t[1], p75=lc_t[2]),
        mt=EnemFaixaArea(p25=mt_t[0], p50=mt_t[1], p75=mt_t[2]),
        red=(
            EnemFaixaArea(p25=red_t[0], p50=red_t[1], p75=red_t[2]) if red_t is not None else None
        ),
        media_4obj=media_4,
    )


def _compute_tendencia(
    enem_anos_map: Mapping[str, EscolaEnemAno],
) -> EscolaEnemTendencia | None:
    y24 = enem_anos_map.get("2024")
    y25 = enem_anos_map.get("2025")
    if y24 is None or y25 is None:
        return None
    delta_red: int | None = None
    if y24.red is not None and y25.red is not None:
        delta_red = y25.red.p50 - y24.red.p50
    return EscolaEnemTendencia(
        n_2024=y24.n,
        n_2025=y25.n,
        media_4obj_2024=y24.media_4obj,
        media_4obj_2025=y25.media_4obj,
        delta_media_4obj=y25.media_4obj - y24.media_4obj,
        delta_cn=y25.cn.p50 - y24.cn.p50,
        delta_ch=y25.ch.p50 - y24.ch.p50,
        delta_lc=y25.lc.p50 - y24.lc.p50,
        delta_mt=y25.mt.p50 - y24.mt.p50,
        delta_red=delta_red,
    )


def _build_peer_benchmarks(
    rows: list[list[Any]],
    shard_uf: str,
    decoded_anos: Mapping[str, Mapping[int, Mapping[str, Any]]],
) -> dict[tuple[str, str, str, FaixaIdebEm], dict[str, Any]]:
    """Agrupa todas as escolas da UF com ENEM em (ano, uf, rede, faixa_ideb_em).

    A mediana do grupo inclui a própria escola; grupos com menos de
    ``MIN_PEER_GROUP_ESCOLAS`` escolas ficam marcados como ``pares_insuficientes``.
    """
    groups: dict[tuple[str, str, str, FaixaIdebEm], dict[str, list[int]]] = defaultdict(
        lambda: {
            "media_4obj": [],
            "CN": [],
            "CH": [],
            "LC": [],
            "MT": [],
            "RED": [],
        }
    )

    for row in rows:
        if len(row) < 10:
            continue
        co_ent = int(row[0])
        present_recs = [
            (year_key, year_map[co_ent])
            for year_key, year_map in decoded_anos.items()
            if co_ent in year_map
        ]
        if not present_recs:
            continue
        rede = _REDE_BY_CODE.get(int(row[4]), "privada")
        ideb = row[9]
        ideb_em_2025: float | None = ideb[4] if ideb and len(ideb) > 4 else None
        faixa = classificar_faixa_ideb_em(ideb_em_2025)
        for year_key, raw_rec in present_recs:
            bucket = groups[(year_key, shard_uf, rede, faixa)]
            cn_p50 = raw_rec["CN"][1]
            ch_p50 = raw_rec["CH"][1]
            lc_p50 = raw_rec["LC"][1]
            mt_p50 = raw_rec["MT"][1]
            bucket["media_4obj"].append(calcular_media_4obj(cn_p50, ch_p50, lc_p50, mt_p50))
            bucket["CN"].append(cn_p50)
            bucket["CH"].append(ch_p50)
            bucket["LC"].append(lc_p50)
            bucket["MT"].append(mt_p50)
            red_t = raw_rec["RED"]
            if red_t is not None:
                bucket["RED"].append(red_t[1])

    benchmarks: dict[tuple[str, str, str, FaixaIdebEm], dict[str, Any]] = {}
    for g_key, bucket in groups.items():
        peer_count = len(bucket["media_4obj"])
        if peer_count < MIN_PEER_GROUP_ESCOLAS:
            benchmarks[g_key] = {
                "status": "pares_insuficientes",
                "peer_count": peer_count,
                "mediana_media_4obj": None,
                "mediana_por_area": {},
            }
            continue
        med_areas: dict[str, int | None] = {
            "CN": _median_int_half_up(bucket["CN"]),
            "CH": _median_int_half_up(bucket["CH"]),
            "LC": _median_int_half_up(bucket["LC"]),
            "MT": _median_int_half_up(bucket["MT"]),
            "RED": (
                _median_int_half_up(bucket["RED"])
                if len(bucket["RED"]) >= MIN_PEER_GROUP_ESCOLAS
                else None
            ),
        }
        benchmarks[g_key] = {
            "status": "ok",
            "peer_count": peer_count,
            "mediana_media_4obj": _median_int_half_up(bucket["media_4obj"]),
            "mediana_por_area": med_areas,
        }
    return benchmarks


def _build_delta_pares_model(
    *,
    year_key: str,
    uf: str,
    rede: Literal["federal", "estadual", "municipal", "privada"],
    faixa_ideb_em: FaixaIdebEm,
    enem_ano: EscolaEnemAno,
    benchmark: Mapping[str, Any] | None,
) -> EscolaEnemDeltaPares:
    group_label = _format_peer_group_label(uf, rede, faixa_ideb_em)
    faixa_lbl = FAIXA_IDEB_EM_LABELS[faixa_ideb_em]
    if benchmark is None or benchmark["status"] != "ok":
        peer_count = int(benchmark["peer_count"]) if benchmark is not None else 0
        if peer_count == 1:
            resumo_insuf = (
                f"Grupo de pares insuficiente (apenas 1 unidade entre as {group_label}; "
                f"mínimo exigido: {MIN_PEER_GROUP_ESCOLAS}, ENEM {year_key})."
            )
        else:
            resumo_insuf = (
                f"Grupo de pares insuficiente ({peer_count} {group_label}; "
                f"mínimo exigido: {MIN_PEER_GROUP_ESCOLAS}, ENEM {year_key})."
            )
        return EscolaEnemDeltaPares(
            status="pares_insuficientes",
            ano_referencia=year_key,
            uf=uf,
            rede=rede,
            faixa_ideb_em=faixa_ideb_em,
            faixa_ideb_label=faixa_lbl,
            peer_count=peer_count,
            min_pares_exigido=MIN_PEER_GROUP_ESCOLAS,
            escola_media_4obj=enem_ano.media_4obj,
            mediana_pares_media_4obj=None,
            delta_media_4obj=None,
            direcao=None,
            mediana_pares_por_area={},
            delta_por_area={},
            resumo=resumo_insuf,
        )

    med_4 = int(benchmark["mediana_media_4obj"])
    peer_count = int(benchmark["peer_count"])
    delta_4 = enem_ano.media_4obj - med_4
    med_areas: dict[str, int | None] = dict(benchmark["mediana_por_area"])
    school_p50_map: dict[str, int | None] = {
        "CN": enem_ano.cn.p50,
        "CH": enem_ano.ch.p50,
        "LC": enem_ano.lc.p50,
        "MT": enem_ano.mt.p50,
        "RED": enem_ano.red.p50 if enem_ano.red is not None else None,
    }
    delta_areas: dict[str, int | None] = {}
    for area in ENEM_ESCOLAS_AREAS:
        s_val = school_p50_map[area]
        b_val = med_areas.get(area)
        delta_areas[area] = s_val - b_val if (s_val is not None and b_val is not None) else None

    if delta_4 > 0:
        direcao: DeltaDirecao = "acima"
        resumo = (
            f"{_format_signed_delta(delta_4)} acima da mediana das {group_label} "
            f"(grupo de {peer_count} escolas, ENEM {year_key})"
        )
    elif delta_4 < 0:
        direcao = "abaixo"
        resumo = (
            f"{_format_signed_delta(delta_4)} abaixo da mediana das {group_label} "
            f"(grupo de {peer_count} escolas, ENEM {year_key})"
        )
    else:
        direcao = "na_mediana"
        resumo = (
            f"= 0 pts (na mediana das {group_label}; "
            f"grupo de {peer_count} escolas, ENEM {year_key})"
        )

    return EscolaEnemDeltaPares(
        status="ok",
        ano_referencia=year_key,
        uf=uf,
        rede=rede,
        faixa_ideb_em=faixa_ideb_em,
        faixa_ideb_label=faixa_lbl,
        peer_count=peer_count,
        min_pares_exigido=MIN_PEER_GROUP_ESCOLAS,
        escola_media_4obj=enem_ano.media_4obj,
        mediana_pares_media_4obj=med_4,
        delta_media_4obj=delta_4,
        direcao=direcao,
        mediana_pares_por_area=med_areas,
        delta_por_area=delta_areas,
        resumo=resumo,
    )


def buscar_escolas_com_catalogo(
    entrada: EscolasBuscaInput,
    shard_data: dict[str, Any],
    *,
    uf_entry: EscolasUfEntry | None = None,
    origem_catalogo: str = "shard-local",
) -> EscolasBuscaResult:
    """Filtra e ordena escolas de Educação Básica em shard estadual Censo + IDEB [+ ENEM]."""
    shard_uf = str(shard_data.get("uf") or entrada.uf).strip().upper()
    if shard_uf != entrada.uf:
        raise ValueError(f"Shard carregado ({shard_uf}) diverge da UF solicitada ({entrada.uf}).")

    tables = shard_data.get("tables", {})
    t_muns: list[str] = list(tables.get("municipios", []))
    t_bairros: list[str] = list(tables.get("bairros", []))
    rows: list[list[Any]] = list(shard_data.get("escolas", []))

    has_enem = "enem" in shard_data
    decoded_enem = decode_enem_escolas_payload(shard_data["enem"]) if has_enem else None
    decoded_anos: dict[str, dict[int, dict[str, Any]]] = (
        decoded_enem["anos"] if decoded_enem is not None else {}
    )
    enem_anos_disp = sorted(decoded_anos.keys())
    enem_min_n = int(decoded_enem["min_n"]) if decoded_enem is not None else MIN_ENEM_ESCOLA_N
    enem_red_zeros = bool(decoded_enem["red_inclui_zeros"]) if decoded_enem is not None else False
    peer_benchmarks = (
        _build_peer_benchmarks(rows, shard_uf, decoded_anos) if decoded_enem is not None else {}
    )

    mun_fold = _fold_text(entrada.municipio_busca) if entrada.municipio_busca else None
    mun_idx_set = (
        {idx for idx, m in enumerate(t_muns) if mun_fold in _fold_text(m)}
        if mun_fold is not None
        else None
    )
    termo_fold = _fold_text(entrada.termo_busca) if entrada.termo_busca else None
    bairro_idx_set = (
        {idx for idx, b in enumerate(t_bairros) if termo_fold in _fold_text(b)}
        if termo_fold is not None
        else None
    )

    rede_target = _CODE_BY_REDE.get(entrada.rede) if entrada.rede != "todas" else None
    etapa_bit = _ETAPA_MASK_BY_KEY.get(entrada.etapa) if entrada.etapa != "todas" else None
    loc_target = _CODE_BY_LOC.get(entrada.localizacao) if entrada.localizacao != "todas" else None

    required_rec_bits = 0
    if entrada.apenas_aee:
        required_rec_bits |= BIT_AEE
    if entrada.apenas_acessibilidade:
        required_rec_bits |= BIT_ACESSIBILIDADE
    if entrada.apenas_biblioteca:
        required_rec_bits |= BIT_BIBLIOTECA
    if entrada.apenas_internet_alunos:
        required_rec_bits |= BIT_INTERNET
    if entrada.apenas_quadra:
        required_rec_bits |= BIT_QUADRA

    matched: list[tuple[list[Any], str, str | None, float | None]] = []
    for row in rows:
        if len(row) < 10:
            continue
        if rede_target is not None and int(row[4]) != rede_target:
            continue
        if loc_target is not None and int(row[5]) != loc_target:
            continue
        mun_idx = int(row[2])
        if mun_idx_set is not None and mun_idx not in mun_idx_set:
            continue
        etapas_mask = int(row[6])
        if etapa_bit is not None and (etapas_mask & etapa_bit) == 0:
            continue
        rec_mask = int(row[7])
        if required_rec_bits and (rec_mask & required_rec_bits) != required_rec_bits:
            continue
        if (
            entrada.apenas_apoio_psicossocial
            and (rec_mask & (BIT_PSICOLOGO | BIT_ASSIST_SOCIAL)) == 0
        ):
            continue

        ideb = row[9]
        if entrada.apenas_com_ideb and ideb is None:
            continue

        co_ent = int(row[0])
        nome_escola = str(row[1])
        bairro_idx = int(row[3])
        if termo_fold is not None:
            in_nome = termo_fold in _fold_text(nome_escola)
            in_cod = termo_fold in str(co_ent)
            in_bairro = (
                bairro_idx >= 0 and bairro_idx_set is not None and bairro_idx in bairro_idx_set
            )
            if not (in_nome or in_cod or in_bairro):
                continue

        bairro_val = t_bairros[bairro_idx] if 0 <= bairro_idx < len(t_bairros) else None
        max_2025 = _extract_ideb_max_2025(ideb)
        matched.append((row, _fold_text(nome_escola), bairro_val, max_2025))

    def _sort_key(
        entry: tuple[list[Any], str, str | None, float | None],
    ) -> tuple[Any, ...]:
        row, folded_name, _bairro, max_2025 = entry
        co_ent = int(row[0])
        raw_name = str(row[1])
        qt_mat = int(row[8])
        ideb = row[9]
        if entrada.ordenar_por == "ideb_em":
            v = ideb[4] if ideb and len(ideb) > 4 and ideb[4] is not None else -1.0
            return (-float(v), -qt_mat, folded_name, raw_name, co_ent)
        if entrada.ordenar_por == "ideb_af":
            v = ideb[2] if ideb and len(ideb) > 2 and ideb[2] is not None else -1.0
            return (-float(v), -qt_mat, folded_name, raw_name, co_ent)
        if entrada.ordenar_por == "ideb_ai":
            v = ideb[0] if ideb and len(ideb) > 0 and ideb[0] is not None else -1.0
            return (-float(v), -qt_mat, folded_name, raw_name, co_ent)
        if entrada.ordenar_por == "matriculas":
            return (-qt_mat, folded_name, raw_name, co_ent)
        if entrada.ordenar_por == "nome":
            return (folded_name, raw_name, co_ent)
        best = max_2025 if max_2025 is not None else -1.0
        return (-float(best), -qt_mat, folded_name, raw_name, co_ent)

    matched.sort(key=_sort_key)

    items: list[EscolaBasicaItem] = []
    for row, _folded, bairro_val, max_2025 in matched[: entrada.limite]:
        co_ent = int(row[0])
        rede = _REDE_BY_CODE.get(int(row[4]), "privada")
        etapas_mask = int(row[6])
        ideb = row[9]
        ideb_em_2025: float | None = ideb[4] if ideb and len(ideb) > 4 else None
        faixa_ideb_em = classificar_faixa_ideb_em(ideb_em_2025)

        enem_status: EnemStatusEscola = "sem_dados_enem_no_shard"
        enem_anos_map: dict[str, EscolaEnemAno] = {}
        enem_tendencia: EscolaEnemTendencia | None = None
        enem_delta_pares: EscolaEnemDeltaPares | None = None
        enem_delta_por_ano: dict[str, EscolaEnemDeltaPares] = {}

        if decoded_enem is not None:
            for year_key in enem_anos_disp:
                raw_rec = decoded_anos[year_key].get(co_ent)
                if raw_rec is not None:
                    enem_ano_model = _build_enem_ano_model(raw_rec)
                    enem_anos_map[year_key] = enem_ano_model
                    bench = peer_benchmarks.get((year_key, shard_uf, rede, faixa_ideb_em))
                    enem_delta_por_ano[year_key] = _build_delta_pares_model(
                        year_key=year_key,
                        uf=shard_uf,
                        rede=rede,
                        faixa_ideb_em=faixa_ideb_em,
                        enem_ano=enem_ano_model,
                        benchmark=bench,
                    )
            if enem_anos_map:
                enem_status = "disponivel"
                enem_tendencia = _compute_tendencia(enem_anos_map)
                latest_year = max(enem_delta_por_ano.keys())
                enem_delta_pares = enem_delta_por_ano[latest_year]
            elif (etapas_mask & BIT_MED) == 0:
                enem_status = "sem_ensino_medio"
            else:
                enem_status = "amostra_insuficiente"

        items.append(
            EscolaBasicaItem(
                co_entidade=co_ent,
                escola=str(row[1]),
                municipio=t_muns[int(row[2])],
                bairro=bairro_val,
                uf=shard_uf,
                rede=rede,
                localizacao=_LOC_BY_CODE.get(int(row[5]), "urbana"),
                etapas=_decode_etapas(etapas_mask),
                recursos=_decode_mask(int(row[7]), RECURSO_BIT_LABELS),
                matriculas_basica=int(row[8]),
                ideb_ai_2025=ideb[0] if ideb and len(ideb) > 0 else None,
                ideb_ai_2023=ideb[1] if ideb and len(ideb) > 1 else None,
                ideb_af_2025=ideb[2] if ideb and len(ideb) > 2 else None,
                ideb_af_2023=ideb[3] if ideb and len(ideb) > 3 else None,
                ideb_em_2025=ideb_em_2025,
                ideb_em_2023=ideb[5] if ideb and len(ideb) > 5 else None,
                ideb_melhor_2025=max_2025,
                possui_ideb=ideb is not None,
                faixa_ideb_em=faixa_ideb_em,
                enem_status=enem_status,
                enem_red_inclui_zeros=True if decoded_enem is not None else None,
                enem_anos=enem_anos_map,
                enem_tendencia_2024_2025=enem_tendencia,
                enem_delta_pares=enem_delta_pares,
                enem_delta_pares_por_ano=enem_delta_por_ano,
            )
        )

    alertas: list[str] = []
    if not items:
        alertas.append(f"Nenhuma escola encontrada em {shard_uf} para os filtros informados.")
    if decoded_enem is not None:
        alertas.append(AVISO_LGPD_ENEM_ESCOLAS)
        if enem_red_zeros:
            alertas.append(NOTA_METODOLOGICA_RED_ZEROS)

    total_com_ideb = sum(1 for row, *_ in matched if row[9] is not None)
    total_com_enem = 0
    if decoded_enem is not None:
        all_enem_ids = {co_ent for year_map in decoded_anos.values() for co_ent in year_map}
        total_com_enem = sum(1 for row, *_ in matched if int(row[0]) in all_enem_ids)

    return EscolasBuscaResult(
        uf=shard_uf,
        origem_catalogo=origem_catalogo,
        sha256_shard=uf_entry.sha256 if uf_entry is not None else "",
        ano_censo=int(shard_data.get("ano_censo", 2024)),
        ano_ideb=int(shard_data.get("ano_ideb", 2025)),
        total_escolas_uf=len(rows),
        total_escolas_filtradas=len(matched),
        total_com_ideb=total_com_ideb,
        enem_disponivel_no_shard=decoded_enem is not None,
        enem_anos_disponiveis=enem_anos_disp,
        enem_min_n=enem_min_n,
        enem_red_inclui_zeros=enem_red_zeros,
        total_com_enem=total_com_enem,
        escolas=items,
        alertas=alertas,
        citacoes_legais=_citacoes_escolas(),
        aviso_legal=AVISO_LEGAL_CATALOGOS,
    )


def buscar_escolas_basica(
    entrada: EscolasBuscaInput,
    *,
    catalog_path: Path | None = None,
    cache_dir: Path | None = None,
) -> EscolasBuscaResult:
    """Carrega o shard estadual verificado via SHA-256 e executa a busca offline."""
    shard_data, uf_entry, origem = load_escolas_uf(
        entrada.uf,
        catalog_path=catalog_path,
        cache_dir=cache_dir,
    )
    return buscar_escolas_com_catalogo(
        entrada,
        shard_data,
        uf_entry=uf_entry,
        origem_catalogo=origem,
    )


__all__ = [
    "AVISO_LGPD_ENEM_ESCOLAS",
    "BIT_ACESSIBILIDADE",
    "BIT_AEE",
    "BIT_ASSIST_SOCIAL",
    "BIT_BIBLIOTECA",
    "BIT_INTERNET",
    "BIT_MED",
    "BIT_PSICOLOGO",
    "BIT_QUADRA",
    "ENEM_ESCOLAS_ALLOWED_YEARS",
    "ENEM_ESCOLAS_AREAS",
    "ENEM_ESCOLAS_FORMAT",
    "ETAPA_BIT_LABELS",
    "FAIXA_IDEB_EM_LABELS",
    "MIN_ENEM_ESCOLA_N",
    "MIN_PEER_GROUP_ESCOLAS",
    "NOTA_METODOLOGICA_RED_ZEROS",
    "RECURSO_BIT_LABELS",
    "DeltaDirecao",
    "DeltaParesStatus",
    "EnemFaixaArea",
    "EnemStatusEscola",
    "EscolaBasicaItem",
    "EscolaEnemAno",
    "EscolaEnemDeltaPares",
    "EscolaEnemTendencia",
    "EscolasBuscaInput",
    "EscolasBuscaResult",
    "EtapaEscolaFiltro",
    "FaixaIdebEm",
    "LocalizacaoFiltro",
    "OrdenacaoEscola",
    "RedeEscolaFiltro",
    "buscar_escolas_basica",
    "buscar_escolas_com_catalogo",
    "calcular_media_4obj",
    "classificar_faixa_ideb_em",
    "decode_enem_escolas_payload",
]
