"""Contratos Zero-PII e orquestradores das tools MCP/CLI de inteligência ENEM 2023-2025.

Reutiliza exclusivamente os motores determinísticos em Python 3.12 puro:
- ``tri_3pl`` / ``tri_autopsia`` (estimativa EAP 3PL não oficial INEP e distratores Zero-Copyright)
- ``tri_habilidades`` (GPS H1-H30, fadiga por terço e comparativo Inglês vs. Espanhol)
- ``tri_percentis`` (ECDF Brasil/UF e força relativa Multi-ENEM)
- ``redacao`` (subjetividade AV1-AV4, Nota Zero e gargalos empíricos ENEM 2025)
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import Field, field_validator, model_validator

from estudante_br.core.zero_pii import StrictZeroPIIModel
from estudante_br.estudo.redacao import (
    AVISO_LEGAL_REDACAO,
    ComparativoGargaloRedacao,
    CompetenciaCodigo,
    RedacaoAvaliadoresStats,
    RedacaoCompetenciaStats,
    RedacaoEstatisticas2025,
    RedacaoGargaloFaixa,
    RedacaoStatusNotaZero,
    comparar_gargalos_redacao,
    load_redacao_2025_estatisticas,
    obter_estatisticas_nota_zero,
)
from estudante_br.estudo.tri_3pl import AreaTriCode
from estudante_br.estudo.tri_autopsia import (
    EXPECTED_QUESTOES_AREA,
    NOTA_ZERO_COPYRIGHT_AUTOPSIA,
    AutopsiaProvaResult,
    ErroAutopsiaItem,
    PosicaoVsFaixa,
    executar_autopsia_prova,
    listar_cadernos_disponiveis,
)
from estudante_br.estudo.tri_habilidades import (
    LIMITE_HABILIDADES_DEFAULT,
    LIMITE_HABILIDADES_MAX,
    BlocoFadigaItem,
    ComparativoLinguaItem,
    HabilidadeDegrauItem,
    diagnosticar_habilidades_enem,
    load_enem_habilidades,
    obter_estrategia_prova,
)
from estudante_br.estudo.tri_percentis import (
    ComparativoPercentilMultiEnem,
    PercentilEnemResult,
    comparar_forca_relativa_multi_enem,
    consultar_percentil_enem,
    load_enem_percentis,
)

AnoEnemCatalogo = Literal[2023, 2024, 2025]
ProvaPercentilCode = Literal["LC", "CH", "CN", "MT", "RED", "MEDIA_5"]
FaixaRedacaoCode = Literal["<500", "500-600", "600-700", "700-800", "800+"]

_VALID_AREAS: frozenset[str] = frozenset({"LC", "CH", "CN", "MT"})
_VALID_PROVAS: frozenset[str] = frozenset({"LC", "CH", "CN", "MT", "RED", "MEDIA_5"})
_VALID_LINGUA_ALIASES: dict[str, Literal["0", "1"]] = {
    "0": "0",
    "ingles": "0",
    "inglês": "0",
    "en": "0",
    "1": "1",
    "espanhol": "1",
    "es": "1",
}


NOTA_METODOLOGICA_TRI_3PL: str = (
    "Estimativa empírica EAP 3PL sobre parâmetros públicos de referência (não oficial INEP); "
    "não substitui nem equivale à nota oficial emitida pelo INEP."
)

_TWO_DEC = Decimal("0.01")


def _round_half_up_2(val: float) -> float:
    out = float(Decimal(f"{val:.12f}").quantize(_TWO_DEC, rounding=ROUND_HALF_UP))
    return 0.0 if out == 0.0 else out


class Tri3plEnemInput(StrictZeroPIIModel):
    """Entrada anônima para estimativa EAP 3PL (não oficial INEP) e distratores ENEM."""

    ano: AnoEnemCatalogo = Field(
        description="Edição oficial do ENEM disponível no catálogo (2023, 2024 ou 2025)."
    )
    area: AreaTriCode = Field(description="Área objetiva: LC, CH, CN ou MT.")
    co_prova: str | None = Field(
        default=None,
        description="Código INEP do caderno (ex.: '1471'). Opcional se 'cor' for informada.",
    )
    cor: str | None = Field(
        default=None,
        max_length=40,
        description=(
            "Cor do caderno (ex.: AZUL, AMARELA, BRANCA, ROSA), usada para resolver "
            "automaticamente o caderno regular quando 'co_prova' não for informado."
        ),
    )
    tp_lingua: Literal["0", "1"] | None = Field(
        default=None,
        description="Obrigatório para LC: '0' (Inglês) ou '1' (Espanhol).",
    )
    respostas: str = Field(
        description=(
            "45 marcações em ordem do caderno usando letras A-E, '.' (em branco) "
            "ou '*' (dupla marcação). Espaços são ignorados."
        )
    )

    @field_validator("area", mode="before")
    @classmethod
    def _norm_area(cls, val: object) -> object:
        if isinstance(val, str):
            code = val.strip().upper()
            if code in _VALID_AREAS:
                return code
        return val

    @field_validator("co_prova", mode="before")
    @classmethod
    def _norm_co_prova(cls, val: object) -> object:
        if val is None:
            return None
        if isinstance(val, bool):
            raise ValueError("co_prova não pode ser booleano.")
        if isinstance(val, int):
            return str(val)
        if isinstance(val, str):
            cleaned = val.strip()
            return cleaned or None
        return val

    @field_validator("cor", mode="before")
    @classmethod
    def _norm_cor(cls, val: object) -> object:
        if val is None:
            return None
        if isinstance(val, str):
            cleaned = val.strip().upper()
            return cleaned or None
        return val

    @field_validator("tp_lingua", mode="before")
    @classmethod
    def _norm_lingua(cls, val: object) -> object:
        if val is None:
            return None
        if isinstance(val, bool):
            raise ValueError("tp_lingua inválido. Use '0' (Inglês) ou '1' (Espanhol).")
        if isinstance(val, int) and val in (0, 1):
            return str(val)
        if isinstance(val, str):
            key = val.strip().lower()
            if key in _VALID_LINGUA_ALIASES:
                return _VALID_LINGUA_ALIASES[key]
        return val

    @model_validator(mode="after")
    def _validate_caderno_and_lingua(self) -> Tri3plEnemInput:
        if not self.co_prova and not self.cor:
            raise ValueError("Informe 'co_prova' ou 'cor' do caderno (ex.: cor='AZUL').")
        if self.area == "LC" and self.tp_lingua is None:
            raise ValueError("Para a área LC, informe tp_lingua='0' (Inglês) ou '1' (Espanhol).")
        if self.area != "LC" and self.tp_lingua is not None:
            raise ValueError("tp_lingua só deve ser informado para a área LC.")
        return self


class ResumoDistratoresTri(StrictZeroPIIModel):
    """Resumo agregado de coerência TRI e distratores (Zero-Copyright)."""

    total_erros: int = Field(ge=0, le=EXPECTED_QUESTOES_AREA)
    total_pegadinhas: int = Field(ge=0, le=EXPECTED_QUESTOES_AREA)
    erros_com_distrator_observado: int = Field(ge=0, le=EXPECTED_QUESTOES_AREA)
    custo_total_top5_pts: float = Field(ge=0.0)
    coerencia_resumo: str


class Tri3plEnemResult(StrictZeroPIIModel):
    """Saída determinística da estimativa EAP 3PL (não oficial INEP) e autópsia Zero-Copyright."""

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
    resumo_distratores: ResumoDistratoresTri
    top5_erros: list[ErroAutopsiaItem]
    erros: list[ErroAutopsiaItem]
    nota_metodologica: str = NOTA_METODOLOGICA_TRI_3PL
    nota_zero_copyright: str = NOTA_ZERO_COPYRIGHT_AUTOPSIA


def _build_coerencia_resumo(autopsia: AutopsiaProvaResult) -> str:
    if autopsia.b_medio_acertos is not None and autopsia.b_medio_erros is not None:
        diff = _round_half_up_2(autopsia.b_medio_erros - autopsia.b_medio_acertos)
        if diff >= 0.35:
            perfil = "Padrão altamente coerente (acertos mais fáceis que erros)."
        elif diff >= 0.0:
            perfil = "Padrão coerente com a dificuldade média dos itens."
        else:
            perfil = "Atenção à incoerência (errou itens mais fáceis que os acertados)."
    elif autopsia.acertos == 0:
        perfil = "Nenhum acerto válido contabilizado (nota mínima 0,0)."
    else:
        perfil = "Padrão sem erros válidos para contraste de dificuldade."

    if autopsia.posicao_vs_faixa == "abaixo_p10":
        return f"{perfil} Nota abaixo do P10 empírico para o mesmo número de acertos."
    if autopsia.posicao_vs_faixa == "acima_p90":
        return f"{perfil} Nota acima do P90 empírico para o mesmo número de acertos."
    if autopsia.posicao_vs_faixa == "dentro_p10_p90":
        return f"{perfil} Nota dentro da faixa empírica P10-P90 para o mesmo número de acertos."
    return perfil


def _resolve_co_prova(entrada: Tri3plEnemInput) -> str:
    if entrada.co_prova:
        return entrada.co_prova
    cor_alvo = (entrada.cor or "").strip().upper()
    disponiveis = listar_cadernos_disponiveis(entrada.ano, entrada.area)
    if not disponiveis:
        raise ValueError(f"Nenhum caderno encontrado para ENEM {entrada.ano} ({entrada.area}).")
    exatos = [c for c in disponiveis if c.cor == cor_alvo]
    regulares = [c for c in exatos if not c.adaptada]
    if regulares:
        return regulares[0].co_prova
    if exatos:
        return exatos[0].co_prova
    cores = sorted({c.cor for c in disponiveis})
    raise ValueError(
        f"Cor de caderno '{cor_alvo}' não encontrada em ENEM {entrada.ano} ({entrada.area}). "
        f"Cores disponíveis: {', '.join(cores)}."
    )


def estimar_tri_3pl_enem(entrada: Tri3plEnemInput) -> Tri3plEnemResult:
    """Executa estimativa EAP 3PL (não oficial INEP) + autópsia agregada de distratores."""
    co_prova = _resolve_co_prova(entrada)
    aut = executar_autopsia_prova(
        entrada.ano,
        entrada.area,
        co_prova,
        entrada.respostas,
        tp_lingua=entrada.tp_lingua,
    )
    erros_com_dist = sum(1 for e in aut.erros if e.distrator_principal is not None)
    custo_top5 = _round_half_up_2(sum(e.delta_se_acertar for e in aut.top5_erros))
    resumo = ResumoDistratoresTri(
        total_erros=len(aut.erros),
        total_pegadinhas=aut.total_pegadinhas,
        erros_com_distrator_observado=erros_com_dist,
        custo_total_top5_pts=custo_top5,
        coerencia_resumo=_build_coerencia_resumo(aut),
    )
    return Tri3plEnemResult(
        ano=aut.ano,
        area=aut.area,
        co_prova=aut.co_prova,
        cor=aut.cor,
        adaptada=aut.adaptada,
        tp_lingua=aut.tp_lingua,
        alpha=aut.alpha,
        beta=aut.beta,
        theta_hat=aut.theta_hat,
        nota_estimada=aut.nota_estimada,
        acertos=aut.acertos,
        itens_validos=aut.itens_validos,
        itens_anulados=aut.itens_anulados,
        b_medio_acertos=aut.b_medio_acertos,
        b_medio_erros=aut.b_medio_erros,
        faixa_nota_estimada=aut.faixa_nota_estimada,
        curva_ano_ref=aut.curva_ano_ref,
        curva_n=aut.curva_n,
        curva_p10=aut.curva_p10,
        curva_p50=aut.curva_p50,
        curva_p90=aut.curva_p90,
        posicao_vs_faixa=aut.posicao_vs_faixa,
        resumo_distratores=resumo,
        top5_erros=aut.top5_erros,
        erros=aut.erros,
        nota_metodologica=NOTA_METODOLOGICA_TRI_3PL,
        nota_zero_copyright=aut.nota_zero_copyright,
    )


class HabilidadesEnemInput(StrictZeroPIIModel):
    """Entrada anônima para diagnóstico de habilidades H1-H30 de virada no ENEM."""

    area: AreaTriCode = Field(description="Área objetiva: LC, CH, CN ou MT.")
    nota_atual: float = Field(ge=0.0, le=1000.0, description="Nota atual na área (0-1000).")
    nota_alvo: float = Field(ge=0.0, le=1000.0, description="Nota-alvo na área (> nota_atual).")
    limite: int = Field(
        default=LIMITE_HABILIDADES_DEFAULT,
        ge=1,
        le=LIMITE_HABILIDADES_MAX,
        description="Quantidade máxima de habilidades H1-H30 retornadas.",
    )
    ano: AnoEnemCatalogo | None = Field(
        default=None,
        description="Ano opcional (2023-2025) para filtrar a estratégia de fadiga/língua.",
    )
    incluir_estrategia: bool = Field(
        default=False,
        description="Se True, inclui curva de fadiga por bloco e comparativo Inglês vs. Espanhol.",
    )

    @field_validator("area", mode="before")
    @classmethod
    def _norm_area(cls, val: object) -> object:
        if isinstance(val, str):
            code = val.strip().upper()
            if code in _VALID_AREAS:
                return code
        return val


class HabilidadesEnemResult(StrictZeroPIIModel):
    """Top habilidades H1-H30 de virada, frequência 2023-2025 e nota de autosseleção."""

    area: AreaTriCode
    nota_atual: float = Field(ge=0.0, le=1000.0)
    nota_alvo: float = Field(ge=0.0, le=1000.0)
    faixa_atual: str
    faixa_alvo: str
    faixa_alvo_ajustada: bool = False
    aviso_faixa: str | None = None
    anos: list[int]
    ano_filtro: int | None = None
    limite: int = Field(ge=1, le=LIMITE_HABILIDADES_MAX)
    total_avaliadas: int = Field(ge=0)
    habilidades_suprimidas: int = Field(ge=0)
    habilidades: list[HabilidadeDegrauItem]
    nota_metodologica: str
    estrategia_fadiga: dict[str, list[BlocoFadigaItem]] | None = None
    comparativo_lingua_lc: dict[str, dict[str, ComparativoLinguaItem]] | None = None
    nota_zero_copyright: str = NOTA_ZERO_COPYRIGHT_AUTOPSIA


def diagnosticar_habilidades_enem_tool(entrada: HabilidadesEnemInput) -> HabilidadesEnemResult:
    """Diagnostica top habilidades H1-H30 com frequência 2023-2025 e nota de autosseleção."""
    raw_data = load_enem_habilidades()
    diag = diagnosticar_habilidades_enem(
        entrada.area,
        entrada.nota_atual,
        entrada.nota_alvo,
        limite=entrada.limite,
        data=raw_data,
    )
    estrategia = obter_estrategia_prova(data=raw_data)

    fadiga_out: dict[str, list[BlocoFadigaItem]] | None = None
    lingua_out: dict[str, dict[str, ComparativoLinguaItem]] | None = None
    if entrada.incluir_estrategia or entrada.ano is not None:
        if entrada.ano is not None:
            yr_key = str(entrada.ano)
            yr_fad = estrategia.fadiga_por_ano.get(yr_key, {})
            fadiga_out = {yr_key: yr_fad[entrada.area]} if entrada.area in yr_fad else {}
            yr_ling = estrategia.comparativo_lingua_lc.get(yr_key)
            lingua_out = {yr_key: yr_ling} if yr_ling is not None else {}
        else:
            fadiga_out = {
                yr: areas[entrada.area]
                for yr, areas in estrategia.fadiga_por_ano.items()
                if entrada.area in areas
            }
            lingua_out = estrategia.comparativo_lingua_lc

    return HabilidadesEnemResult(
        area=diag.area,
        nota_atual=diag.nota_atual,
        nota_alvo=diag.nota_alvo,
        faixa_atual=diag.faixa_atual,
        faixa_alvo=diag.faixa_alvo,
        faixa_alvo_ajustada=diag.faixa_alvo_ajustada,
        aviso_faixa=diag.aviso_faixa,
        anos=diag.anos,
        ano_filtro=entrada.ano,
        limite=diag.limite,
        total_avaliadas=diag.total_avaliadas,
        habilidades_suprimidas=diag.habilidades_suprimidas,
        habilidades=diag.habilidades,
        nota_metodologica=estrategia.nota_metodologica,
        estrategia_fadiga=fadiga_out,
        comparativo_lingua_lc=lingua_out,
        nota_zero_copyright=NOTA_ZERO_COPYRIGHT_AUTOPSIA,
    )


class PercentilEnemInput(StrictZeroPIIModel):
    """Entrada anônima para consulta de percentil real ENEM (ECDF BR/UF e Multi-ENEM)."""

    nota: float = Field(ge=0.0, le=1000.0, description="Nota na prova ou média das 5 áreas.")
    prova: ProvaPercentilCode = Field(
        description="Código da prova: LC, CH, CN, MT, RED ou MEDIA_5."
    )
    ano: AnoEnemCatalogo = Field(description="Edição de referência (2023, 2024 ou 2025).")
    uf: str | None = Field(
        default=None,
        max_length=2,
        description="Sigla opcional de UF (2 letras). Se omitida ou 'BR', retorna Brasil.",
    )

    @field_validator("prova", mode="before")
    @classmethod
    def _norm_prova(cls, val: object) -> object:
        if isinstance(val, str):
            code = val.strip().upper()
            if code in _VALID_PROVAS:
                return code
        return val

    @field_validator("uf", mode="before")
    @classmethod
    def _norm_uf(cls, val: object) -> object:
        if val is None:
            return None
        if isinstance(val, str):
            cleaned = val.strip().upper()
            return cleaned or None
        return val


class PercentilEnemConsultaResult(StrictZeroPIIModel):
    """Percentil Brasil/UF na edição solicitada e força relativa Multi-ENEM (2023-2025)."""

    escopo_solicitado: str
    edicao: PercentilEnemResult
    brasil: PercentilEnemResult
    uf_resultado: PercentilEnemResult | None = None
    comparativo_multi_enem: ComparativoPercentilMultiEnem
    nota_metodologica: str


def consultar_percentil_enem_tool(entrada: PercentilEnemInput) -> PercentilEnemConsultaResult:
    """Consulta percentil Brasil/UF e comparativo de força relativa Multi-ENEM (2023-2025)."""
    payload = load_enem_percentis()
    brasil_res = consultar_percentil_enem(
        entrada.nota, entrada.prova, entrada.ano, "BR", data=payload
    )
    escopo = entrada.uf if entrada.uf and entrada.uf != "BR" else "BR"
    if escopo == "BR":
        edicao_res = brasil_res
        uf_res: PercentilEnemResult | None = None
    else:
        edicao_res = consultar_percentil_enem(
            entrada.nota, entrada.prova, entrada.ano, escopo, data=payload
        )
        uf_res = edicao_res

    comparativo = comparar_forca_relativa_multi_enem(
        entrada.nota, entrada.prova, escopo, data=payload
    )
    return PercentilEnemConsultaResult(
        escopo_solicitado=escopo,
        edicao=edicao_res,
        brasil=brasil_res,
        uf_resultado=uf_res,
        comparativo_multi_enem=comparativo,
        nota_metodologica=(
            "Percentis calculados por interpolação ECDF contínua à direita sobre quantis reais "
            "ENEM 2023-2025 (k-anonymity n >= 10). No escopo BR, 'n' pode ser omitido por "
            "proteção contra differencing em relação às 27 UFs."
        ),
    )


class RedacaoDenominadores(StrictZeroPIIModel):
    """Os 3 denominadores oficiais das estatísticas agregadas da Redação ENEM 2025."""

    total_registros: int = Field(ge=10)
    descricao_total_registros: str
    avaliadas_n: int = Field(ge=0)
    descricao_avaliadas_n: str
    redacoes_validas_n: int = Field(ge=0)
    descricao_redacoes_validas_n: str


class EstatisticasRedacaoEnemInput(StrictZeroPIIModel):
    """Entrada anônima opcional para estatísticas, subjetividade e gargalos da Redação ENEM."""

    competencias: dict[CompetenciaCodigo, int] | None = Field(
        default=None,
        description=(
            "Opcional: notas simuladas C1-C5 (múltiplos de 40 entre 0 e 200) para comparar "
            "gargalos empíricos contra a faixa de referência."
        ),
    )
    faixa: FaixaRedacaoCode | None = Field(
        default=None,
        description="Faixa opcional (<500, 500-600, 600-700, 700-800 ou 800+) para destaque.",
    )
    incluir_sem_problemas: bool = Field(
        default=False,
        description="Inclui o status '1' (Sem problemas) na tabela de status da redação.",
    )
    incluir_ausente: bool = Field(
        default=False,
        description="Inclui o status 'ausente' (Ausente/sem status) na tabela de status.",
    )

    @field_validator("competencias", mode="before")
    @classmethod
    def _norm_comp_keys(cls, val: object) -> object:
        if val is None or not isinstance(val, dict):
            return val
        normalized: dict[str, object] = {}
        for k, v in val.items():
            if not isinstance(k, str):
                raise ValueError(f"Chave de competência inválida (esperado texto): {k!r}.")
            key = k.strip().upper()
            if key in normalized:
                raise ValueError(f"Chave de competência duplicada após normalização: '{key}'.")
            normalized[key] = v
        return normalized


class EstatisticasRedacaoEnemResult(StrictZeroPIIModel):
    """Estatísticas agregadas da Redação ENEM 2025: AV1-AV4, Nota Zero e gargalos C1-C5."""

    ano_referencia: int
    min_group_n: int
    denominadores: RedacaoDenominadores
    media_geral: float
    avaliadores: RedacaoAvaliadoresStats
    competencias_stats: dict[CompetenciaCodigo, RedacaoCompetenciaStats]
    nota_zero: list[RedacaoStatusNotaZero]
    gargalos_por_faixa: list[RedacaoGargaloFaixa]
    faixa_selecionada: RedacaoGargaloFaixa | None = None
    comparativo_gargalos: ComparativoGargaloRedacao | None = None
    notas_metodologicas: list[str]
    nota_zero_pii: str
    aviso_legal: str = AVISO_LEGAL_REDACAO


def estatisticas_redacao_enem(
    entrada: EstatisticasRedacaoEnemInput,
    *,
    stats: RedacaoEstatisticas2025 | None = None,
) -> EstatisticasRedacaoEnemResult:
    """Retorna subjetividade AV1-AV4, Nota Zero (3 denominadores) e gargalos C1-C5."""
    data = stats if stats is not None else load_redacao_2025_estatisticas()
    comparativo = (
        comparar_gargalos_redacao(
            {str(k): v for k, v in entrada.competencias.items()},
            stats=data,
        )
        if entrada.competencias is not None
        else None
    )
    nota_zero = obter_estatisticas_nota_zero(
        incluir_sem_problemas=entrada.incluir_sem_problemas,
        incluir_ausente=entrada.incluir_ausente,
        stats=data,
    )
    faixas_map = {item.faixa: item for item in data.gargalos_por_faixa}
    faixa_sel = faixas_map.get(entrada.faixa) if entrada.faixa is not None else None
    faixas_out = [faixa_sel] if faixa_sel is not None else list(data.gargalos_por_faixa)

    denominadores = RedacaoDenominadores(
        total_registros=data.meta.total_registros,
        descricao_total_registros=(
            "Total de inscritos no ENEM (inclui ausentes/sem status); base de nota_zero[*].pct."
        ),
        avaliadas_n=data.avaliadores.avaliadas_n,
        descricao_avaliadas_n=(
            "Redações efetivamente corrigidas (exclui ausentes); base de av3_pct, av4_pct, "
            "div_total_gt_100_pct, div_status_pct e nota_zero[*].pct_sobre_avaliadas."
        ),
        redacoes_validas_n=data.meta.redacoes_validas_n,
        descricao_redacoes_validas_n=(
            "Redações válidas sem problemas (status == '1'); base de media_geral e "
            "estatísticas agregadas de competências C1-C5."
        ),
    )
    notas_metodologicas = [
        (
            f"Três denominadores distintos no ENEM {data.meta.ano_referencia}: "
            f"total_registros={data.meta.total_registros} (inscritos), "
            f"avaliadas_n={data.avaliadores.avaliadas_n} (corrigidas, sem ausentes) e "
            f"redacoes_validas_n={data.meta.redacoes_validas_n} (status '1')."
        ),
        (
            "Subjetividade AV1-AV4: div_av1_av2_pct mede divergência |AV1 - AV2| > 80 pontos "
            "por competência; div_total_gt_100_pct mede divergência total > 100 pontos "
            "(pode se sobrepor a div_status_pct)."
        ),
        (
            "AV4 é um subconjunto não exclusivo dos casos que acionaram AV3 "
            "(não some av3_pct + av4_pct)."
        ),
    ]
    return EstatisticasRedacaoEnemResult(
        ano_referencia=data.meta.ano_referencia,
        min_group_n=data.meta.min_group_n,
        denominadores=denominadores,
        media_geral=data.meta.media_geral,
        avaliadores=data.avaliadores,
        competencias_stats=data.competencias,
        nota_zero=nota_zero,
        gargalos_por_faixa=faixas_out,
        faixa_selecionada=faixa_sel,
        comparativo_gargalos=comparativo,
        notas_metodologicas=notas_metodologicas,
        nota_zero_pii=data.meta.nota_zero_pii,
        aviso_legal=AVISO_LEGAL_REDACAO,
    )


__all__ = [
    "NOTA_METODOLOGICA_TRI_3PL",
    "AnoEnemCatalogo",
    "EstatisticasRedacaoEnemInput",
    "EstatisticasRedacaoEnemResult",
    "FaixaRedacaoCode",
    "HabilidadesEnemInput",
    "HabilidadesEnemResult",
    "PercentilEnemConsultaResult",
    "PercentilEnemInput",
    "ProvaPercentilCode",
    "RedacaoDenominadores",
    "ResumoDistratoresTri",
    "Tri3plEnemInput",
    "Tri3plEnemResult",
    "consultar_percentil_enem_tool",
    "diagnosticar_habilidades_enem_tool",
    "estatisticas_redacao_enem",
    "estimar_tri_3pl_enem",
]
