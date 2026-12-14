"""Motores determinísticos de EJA, ENCCEJA, Certificação ENEM (Portaria INEP 7/2026) e PROEJA."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from estudante_br.core.citations import (
    AVISO_LEGAL_TECNICO_EJA,
    ActionStep,
    CrossLink,
    LegalCitation,
)
from estudante_br.core.money import quantize_brl
from estudante_br.core.params import (
    CertificadorasEnemData,
    EjaParams,
    load_certificadoras_enem,
    load_params,
)
from estudante_br.core.zero_pii import StrictZeroPIIModel

AreaCode = Literal["linguagens", "humanas", "natureza", "matematica"]

_AREAS_ORDEM: tuple[AreaCode, ...] = ("linguagens", "humanas", "natureza", "matematica")

_AREA_NOMES_FUNDAMENTAL: dict[AreaCode, str] = {
    "linguagens": "Língua Portuguesa, Língua Estrangeira, Artes, Ed. Física e Redação",
    "humanas": "História e Geografia",
    "natureza": "Ciências Naturais",
    "matematica": "Matemática",
}

_AREA_NOMES_MEDIO: dict[AreaCode, str] = {
    "linguagens": "Linguagens, Códigos e suas Tecnologias e Redação",
    "humanas": "Ciências Humanas e suas Tecnologias",
    "natureza": "Ciências da Natureza e suas Tecnologias",
    "matematica": "Matemática e suas Tecnologias",
}


class AreaCertificacaoResult(BaseModel):
    """Situação determinística de cada área de conhecimento na certificação."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    area: AreaCode
    nome_exibicao: str
    nota: Decimal | None
    nota_minima_exigida: Decimal
    status: Literal["ja_eliminada_anteriormente", "aprovada_nesta_edicao", "pendente"]
    faltam_pontos: Decimal | None
    observacao: str


class OrientacaoCertificadoraUf(BaseModel):
    """Orientação por UF sobre onde solicitar o certificado ou declaração parcial."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    uf: str
    secretaria_estadual: str
    secretaria_emite_enem: bool
    secretaria_emite_encceja: bool
    instituto_federal_referencia: str
    permite_combinar_enem_encceja: bool
    canal_recomendado: str
    observacao: str
    url_referencia: str


class CertificacaoEjaInput(StrictZeroPIIModel):
    """Entrada anônima para verificação de certificado e declaração parcial no ENCCEJA ou ENEM."""

    exame: Literal["encceja_fundamental", "encceja_medio", "enem_medio"] = Field(
        description="Modalidade e nível avaliados: ENCCEJA Fundamental/Médio ou ENEM Médio."
    )
    idade_data_primeira_prova: int = Field(
        ge=10,
        le=120,
        description="Idade em anos completos na data de realização da 1ª prova do exame.",
    )
    indicou_certificacao_inscricao: bool = Field(
        default=True,
        description=(
            "No ENEM, indica se assinalou a intenção de certificar o Ensino Médio no ato da "
            "inscrição (requisito da Portaria INEP nº 7/2026)."
        ),
    )
    nota_linguagens: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("1000"))
    nota_humanas: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("1000"))
    nota_natureza: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("1000"))
    nota_matematica: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("1000"))
    nota_redacao: Decimal | None = Field(default=None, ge=Decimal("0"), le=Decimal("1000"))
    areas_ja_eliminadas: list[AreaCode] = Field(
        default_factory=list,
        description="Áreas já eliminadas por Declaração Parcial de Proficiência anterior.",
    )
    uf: str | None = Field(
        default=None,
        min_length=2,
        max_length=2,
        description="Sigla UF opcional para verificar instituição certificadora aderente.",
    )
    competencia: str = Field(
        default="2026-12",
        description="Competência normativa de referência (YYYY-MM).",
    )

    @model_validator(mode="after")
    def _validar_escala_encceja(self) -> CertificacaoEjaInput:
        if self.exame in {"encceja_fundamental", "encceja_medio"}:
            for nome, nota in (
                ("nota_linguagens", self.nota_linguagens),
                ("nota_humanas", self.nota_humanas),
                ("nota_natureza", self.nota_natureza),
                ("nota_matematica", self.nota_matematica),
            ):
                if nota is not None and nota > Decimal("200"):
                    raise ValueError(
                        f"{nome} ({nota}) excede o máximo da escala do ENCCEJA (0 a 200 pontos). "
                        "Se suas notas são de 0 a 1000, selecione exame='enem_medio'."
                    )
            if self.nota_redacao is not None and self.nota_redacao > Decimal("10"):
                raise ValueError(
                    f"nota_redacao ({self.nota_redacao}) excede o máximo do ENCCEJA (0 a 10 "
                    "pontos). No ENEM a escala de redação é 0 a 1000 (exame='enem_medio')."
                )
        return self


class CertificacaoEjaResult(BaseModel):
    """Resultado determinístico de certificação e declaração parcial (ENCCEJA / ENEM)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    exame: Literal["encceja_fundamental", "encceja_medio", "enem_medio"]
    etapa_certificada: Literal["ensino_fundamental", "ensino_medio"]
    idade_minima_exigida: int
    atende_idade: bool
    atende_inscricao: bool
    nota_minima_area: Decimal
    nota_minima_redacao: Decimal
    redacao_nota: Decimal | None
    redacao_aprovada: bool
    faltam_pontos_redacao: Decimal | None
    status_geral: Literal[
        "certificado_conclusao",
        "declaracao_parcial",
        "nao_atingiu_minimos",
        "inelegivel_requisito",
    ]
    areas_detalhadas: list[AreaCertificacaoResult]
    areas_para_declaracao_parcial: list[AreaCode]
    areas_pendentes: list[AreaCode]
    habilita_cotas_lei_14723: bool
    orientacao_certificadora_uf: OrientacaoCertificadoraUf | None
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    cross_links: list[CrossLink]
    passos: list[ActionStep]
    aviso_legal: str


class RotasEjaInput(StrictZeroPIIModel):
    """Entrada anônima para orientação de trilhas oficiais na EJA, PROEJA e exames."""

    idade: int = Field(ge=14, le=120, description="Idade atual do estudante em anos completos.")
    escolaridade_atual: Literal[
        "fundamental_incompleto",
        "fundamental_completo",
        "medio_incompleto",
        "medio_completo",
    ] = Field(description="Última etapa escolar já concluída.")
    deseja_curso_tecnico: bool = Field(
        default=False,
        description="Tem interesse em cursar ensino técnico integrado/subsequente (PROEJA/IF).",
    )
    trabalha_ou_sem_tempo_diurno: bool = Field(
        default=False,
        description="Necessita de turno noturno, semipresencial ou certificação por exame.",
    )
    cadunico_ativo: bool = Field(
        default=False,
        description="Família possui inscrição ativa no Cadastro Único.",
    )
    uf: str | None = Field(
        default=None,
        min_length=2,
        max_length=2,
        description="Sigla UF opcional para consultar regras locais de certificação.",
    )
    competencia: str = Field(
        default="2026-12",
        description="Competência normativa de referência (YYYY-MM).",
    )


class RotaEjaItem(BaseModel):
    """Caminho educacional oficial avaliado para o perfil anônimo."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    codigo: str
    nome: str
    elegivel_agora: bool
    idade_minima_exigida: int
    anos_faltantes: int
    prioridade: Literal["recomendada", "alternativa", "futura", "concluida"]
    resumo: str
    base_legal: str
    url_oficial: str


class RotasEjaResult(BaseModel):
    """Resultado determinístico do orientador de rotas EJA e PROEJA."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    idade: int
    escolaridade_atual: Literal[
        "fundamental_incompleto",
        "fundamental_completo",
        "medio_incompleto",
        "medio_completo",
    ]
    nivel_objetivo: str
    pode_certificar_direto_medio_18_mais: bool
    potencial_pe_de_meia_eja: bool
    rotas_recomendadas: list[RotaEjaItem]
    orientacao_certificadora_uf: OrientacaoCertificadoraUf | None
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    cross_links: list[CrossLink]
    passos: list[ActionStep]
    aviso_legal: str


def _resolver_orientacao_uf(
    uf: str | None,
    exame: Literal["encceja_fundamental", "encceja_medio", "enem_medio"],
    cert_data: CertificadorasEnemData,
) -> OrientacaoCertificadoraUf | None:
    if not uf:
        return None
    sigla = uf.strip().upper()
    reg = cert_data.por_uf(sigla)
    if reg is not None:
        if exame == "enem_medio" and not reg.secretaria_emite_enem:
            canal = (
                f"{reg.instituto_federal_referencia} / Sistema Digital INEP-IFSP "
                f"(NÃO solicitar na {reg.secretaria_estadual})"
            )
        else:
            canal = f"{reg.secretaria_estadual} ou {reg.instituto_federal_referencia}"
        return OrientacaoCertificadoraUf(
            uf=reg.uf,
            secretaria_estadual=reg.secretaria_estadual,
            secretaria_emite_enem=reg.secretaria_emite_enem,
            secretaria_emite_encceja=reg.secretaria_emite_encceja,
            instituto_federal_referencia=reg.instituto_federal_referencia,
            permite_combinar_enem_encceja=reg.permite_combinar_enem_encceja,
            canal_recomendado=canal,
            observacao=reg.observacao,
            url_referencia=reg.url_referencia,
        )

    return OrientacaoCertificadoraUf(
        uf=sigla,
        secretaria_estadual=f"Secretaria Estadual de Educação ({sigla})",
        secretaria_emite_enem=True,
        secretaria_emite_encceja=True,
        instituto_federal_referencia=f"Instituto Federal em {sigla} / Sistema INEP-IFSP",
        permite_combinar_enem_encceja=False,
        canal_recomendado=f"Secretaria Estadual ({sigla}) aderente ao INEP ou Instituto Federal",
        observacao=cert_data.geral.observacao_rede_federal,
        url_referencia=(
            cert_data.geral.portal_certificacao_enem
            if exame == "enem_medio"
            else cert_data.geral.portal_inep
        ),
    )


def _cross_links_eja(eja_params: EjaParams) -> list[CrossLink]:
    return [
        CrossLink(
            projeto="vstiago/direitos-br",
            ferramenta="Pé-de-Meia EJA & Isenção ENEM/ENCCEJA",
            descricao=(
                "Verifique elegibilidade socioeconômica (CadÚnico <= 0,5 SM) para receber as "
                f"parcelas do Pé-de-Meia EJA ({eja_params.pe_de_meia_eja_idade_minima} a "
                f"{eja_params.pe_de_meia_eja_idade_maxima} anos) e isenção de inscrição."
            ),
            url="https://github.com/vstiago/direitos-br",
        ),
    ]


def avaliar_certificacao_eja(entrada: CertificacaoEjaInput) -> CertificacaoEjaResult:
    """Avalia certificado de conclusão e declaração parcial de proficiência (ENCCEJA / ENEM)."""
    params = load_params(entrada.competencia)
    cert_data = load_certificadoras_enem()
    eja_p = params.eja

    if entrada.exame == "encceja_fundamental":
        etapa: Literal["ensino_fundamental", "ensino_medio"] = "ensino_fundamental"
        idade_minima = eja_p.encceja_idade_minima_fundamental
        min_area = eja_p.encceja_nota_minima_area
        min_red = eja_p.encceja_nota_minima_redacao
        nomes_map = _AREA_NOMES_FUNDAMENTAL
    elif entrada.exame == "encceja_medio":
        etapa = "ensino_medio"
        idade_minima = eja_p.encceja_idade_minima_medio
        min_area = eja_p.encceja_nota_minima_area
        min_red = eja_p.encceja_nota_minima_redacao
        nomes_map = _AREA_NOMES_MEDIO
    else:
        etapa = "ensino_medio"
        idade_minima = eja_p.enem_certificacao_idade_minima
        min_area = eja_p.enem_certificacao_nota_minima_area
        min_red = eja_p.enem_certificacao_nota_minima_redacao
        nomes_map = _AREA_NOMES_MEDIO

    atende_idade = entrada.idade_data_primeira_prova >= idade_minima
    atende_inscricao = (
        True if entrada.exame != "enem_medio" else entrada.indicou_certificacao_inscricao
    )

    eliminadas_set = set(entrada.areas_ja_eliminadas)
    notas_map: dict[AreaCode, Decimal | None] = {
        "linguagens": entrada.nota_linguagens,
        "humanas": entrada.nota_humanas,
        "natureza": entrada.nota_natureza,
        "matematica": entrada.nota_matematica,
    }

    red_nota = quantize_brl(entrada.nota_redacao) if entrada.nota_redacao is not None else None
    red_aprovada = "linguagens" in eliminadas_set or (
        entrada.nota_redacao is not None and entrada.nota_redacao >= min_red
    )
    faltam_red: Decimal | None = (
        None
        if entrada.nota_redacao is None
        else quantize_brl(max(Decimal("0.00"), min_red - entrada.nota_redacao))
    )

    alertas: list[str] = []
    if not atende_idade:
        alertas.append(
            f"Idade informada ({entrada.idade_data_primeira_prova} anos) é inferior ao mínimo "
            f"exigido de {idade_minima} anos completos na data da 1ª prova."
        )
    if entrada.exame == "enem_medio" and not atende_inscricao:
        alertas.append(
            "A Portaria INEP nº 7/2026 exige ter assinalado a intenção de certificação do Ensino "
            "Médio no ato da inscrição do ENEM; sem essa opção, as notas não geram certificado."
        )

    areas_detalhadas: list[AreaCertificacaoResult] = []
    for area in _AREAS_ORDEM:
        nota_bruta = notas_map[area]
        nota_fmt = quantize_brl(nota_bruta) if nota_bruta is not None else None
        faltam_area: Decimal | None = (
            None
            if nota_bruta is None
            else quantize_brl(max(Decimal("0.00"), min_area - nota_bruta))
        )

        if area in eliminadas_set:
            areas_detalhadas.append(
                AreaCertificacaoResult(
                    area=area,
                    nome_exibicao=nomes_map[area],
                    nota=nota_fmt,
                    nota_minima_exigida=min_area,
                    status="ja_eliminada_anteriormente",
                    faltam_pontos=Decimal("0.00"),
                    observacao="Área já eliminada por Declaração Parcial de Proficiência anterior.",
                )
            )
            continue

        if area == "linguagens":
            area_ok = nota_bruta is not None and nota_bruta >= min_area
            red_ok = entrada.nota_redacao is not None and entrada.nota_redacao >= min_red
            if area_ok and red_ok:
                status_area: Literal[
                    "ja_eliminada_anteriormente",
                    "aprovada_nesta_edicao",
                    "pendente",
                ] = "aprovada_nesta_edicao"
                obs = "Aprovada nesta edição (Linguagens e Redação atingiram os mínimos juntos)."
            else:
                status_area = "pendente"
                if area_ok and not red_ok:
                    obs = (
                        "Pontuação objetiva em Linguagens atingida, MAS bloqueada pela Redação "
                        f"(mínimo exigido na mesma edição: {min_red} pontos)."
                    )
                    alertas.append(
                        "Regra oficial de Linguagens + Redação: para eliminar Linguagens/Códigos "
                        f"é obrigatório atingir na MESMA edição >= {min_area} em Linguagens e >= "
                        f"{min_red} na Redação."
                    )
                elif (nota_bruta is None or not area_ok) and red_ok:
                    obs = (
                        "Redação atingiu o mínimo, MAS a prova objetiva de Linguagens ficou abaixo "
                        f"de {min_area} (ou não foi informada). Ambas devem passar na mesma edição."
                    )
                    alertas.append(
                        "A aprovação apenas na Redação não gera declaração isolada: é obrigatório "
                        f"alcançar >= {min_area} em Linguagens na mesma edição."
                    )
                else:
                    obs = (
                        f"Pendente: exige >= {min_area} em Linguagens e >= {min_red} na Redação "
                        "na mesma edição."
                    )
        else:
            if nota_bruta is not None and nota_bruta >= min_area:
                status_area = "aprovada_nesta_edicao"
                obs = "Aprovada nesta edição (atingiu ou superou o mínimo da área)."
            else:
                status_area = "pendente"
                obs = (
                    f"Faltam {faltam_area} pontos para o mínimo de {min_area}."
                    if faltam_area is not None
                    else f"Nota não informada; mínimo exigido de {min_area}."
                )

        areas_detalhadas.append(
            AreaCertificacaoResult(
                area=area,
                nome_exibicao=nomes_map[area],
                nota=nota_fmt,
                nota_minima_exigida=min_area,
                status=status_area,
                faltam_pontos=faltam_area,
                observacao=obs,
            )
        )

    if entrada.exame == "enem_medio":
        areas_informadas = [n for n in notas_map.values() if n is not None]
        if len(areas_informadas) == 4:
            media_objetiva = sum(areas_informadas) / Decimal("4")
            todas_450 = all(n >= min_area for n in areas_informadas)
            if media_objetiva >= min_area and not todas_450:
                media_fmt = quantize_brl(media_objetiva)
                alertas.append(
                    "Atenção à armadilha da média: a certificação do Ensino Médio pelo ENEM NÃO "
                    f"usa média aritmética (sua média objetiva foi {media_fmt}), "
                    "exigindo >= 450,00 pontos em CADA uma das 4 áreas individualmente e >= 500,00 "
                    "na redação."
                )

    aprovadas_novas: list[AreaCode] = [
        item.area for item in areas_detalhadas if item.status == "aprovada_nesta_edicao"
    ]
    pendentes: list[AreaCode] = [
        item.area for item in areas_detalhadas if item.status == "pendente"
    ]
    total_aprovadas = sum(1 for item in areas_detalhadas if item.status != "pendente")

    if not atende_idade or not atende_inscricao:
        status_geral: Literal[
            "certificado_conclusao",
            "declaracao_parcial",
            "nao_atingiu_minimos",
            "inelegivel_requisito",
        ] = "inelegivel_requisito"
        areas_declaracao_parcial: list[AreaCode] = []
    elif total_aprovadas == 4:
        status_geral = "certificado_conclusao"
        areas_declaracao_parcial = []
    elif total_aprovadas >= 1:
        status_geral = "declaracao_parcial"
        areas_declaracao_parcial = aprovadas_novas
    else:
        status_geral = "nao_atingiu_minimos"
        areas_declaracao_parcial = []

    orientacao_uf = _resolver_orientacao_uf(entrada.uf, entrada.exame, cert_data)
    if orientacao_uf is not None:
        if entrada.exame == "enem_medio" and not orientacao_uf.secretaria_emite_enem:
            alertas.append(
                f"Alerta {orientacao_uf.uf}: {orientacao_uf.secretaria_estadual} NÃO emite "
                f"certificação pelo ENEM. Protocole diretamente via "
                f"{orientacao_uf.instituto_federal_referencia} ou plataforma digital INEP-IFSP."
            )
        if orientacao_uf.permite_combinar_enem_encceja:
            alertas.append(f"Norma local ({orientacao_uf.uf}): {orientacao_uf.observacao}")

    habilita_cotas = (
        status_geral == "certificado_conclusao"
        and atende_idade
        and etapa in {"ensino_fundamental", "ensino_medio"}
    )
    if status_geral == "certificado_conclusao":
        alertas.append(
            "O certificado via ENCCEJA/ENEM (>= 15 anos Fundamental / >= 18 anos Médio) habilita "
            "às cotas federais da Lei nº 14.723/2023 desde que você NÃO tenha cursado nenhuma "
            "etapa daquele nível em escola privada."
        )

    norma_exame = (
        cert_data.geral.norma_enem
        if entrada.exame == "enem_medio"
        else cert_data.geral.norma_encceja
    )
    citacoes = [
        LegalCitation(
            norma=norma_exame,
            dispositivo="Requisitos de idade, mínimos por área/redação e Declaração Parcial",
            url_oficial=(
                cert_data.geral.portal_certificacao_enem
                if entrada.exame == "enem_medio"
                else cert_data.geral.portal_inep
            ),
            resumo=(
                f"Idade mínima {idade_minima} anos; piso de {min_area} pontos por área e "
                f"{min_red} na redação (com vínculo Linguagens + Redação na mesma edição)."
            ),
        ),
        LegalCitation(
            norma="LDB — Lei nº 9.394/1996 e Portaria MEC nº 704/2025",
            dispositivo="art. 38 e art. 15, § 1º-A",
            url_oficial="https://www.planalto.gov.br/ccivil_03/leis/l9394.htm",
            resumo=(
                "Regulamenta exames supletivos de certificação (15+ Fundamental, 18+ Médio) e "
                "habilitação às cotas federais quando não houve passagem por escola privada."
            ),
        ),
    ]

    canal_passo = (
        orientacao_uf.canal_recomendado
        if orientacao_uf is not None
        else "Instituto Federal ou Secretaria Estadual aderente ao INEP"
    )
    url_passo = (
        orientacao_uf.url_referencia
        if orientacao_uf is not None
        else (
            cert_data.geral.portal_certificacao_enem
            if entrada.exame == "enem_medio"
            else cert_data.geral.portal_inep
        )
    )
    passos = [
        ActionStep(
            ordem=1,
            canal=canal_passo,
            acao=(
                "Baixar o boletim oficial de notas na Página do Participante (INEP) e solicitar o "
                "Certificado de Conclusão ou a Declaração Parcial de Proficiência."
            ),
            url_oficial=url_passo,
            documentos_sugeridos=[
                "Boletim de desempenho individual (INEP)",
                "Documento oficial com foto e CPF",
                "Declarações Parciais de Proficiência anteriores (se houver áreas eliminadas)",
            ],
        ),
    ]

    return CertificacaoEjaResult(
        competencia=entrada.competencia,
        exame=entrada.exame,
        etapa_certificada=etapa,
        idade_minima_exigida=idade_minima,
        atende_idade=atende_idade,
        atende_inscricao=atende_inscricao,
        nota_minima_area=min_area,
        nota_minima_redacao=min_red,
        redacao_nota=red_nota,
        redacao_aprovada=red_aprovada,
        faltam_pontos_redacao=faltam_red,
        status_geral=status_geral,
        areas_detalhadas=areas_detalhadas,
        areas_para_declaracao_parcial=areas_declaracao_parcial,
        areas_pendentes=pendentes,
        habilita_cotas_lei_14723=habilita_cotas,
        orientacao_certificadora_uf=orientacao_uf,
        alertas=alertas,
        citacoes_legais=citacoes,
        cross_links=_cross_links_eja(eja_p),
        passos=passos,
        aviso_legal=AVISO_LEGAL_TECNICO_EJA,
    )


def orientar_rotas_eja(entrada: RotasEjaInput) -> RotasEjaResult:
    """Identifica rotas oficiais de conclusão escolar, EJA, PROEJA e exames de certificação."""
    params = load_params(entrada.competencia)
    cert_data = load_certificadoras_enem()
    eja_p = params.eja

    idade = entrada.idade
    esc = entrada.escolaridade_atual
    rotas: list[RotaEjaItem] = []
    alertas: list[str] = []

    pode_certificar_direto_medio = (
        idade >= eja_p.encceja_idade_minima_medio and esc != "medio_completo"
    )
    potencial_pe_de_meia_eja = (
        eja_p.pe_de_meia_eja_idade_minima <= idade <= eja_p.pe_de_meia_eja_idade_maxima
        and esc in {"fundamental_completo", "medio_incompleto"}
    )

    if esc == "fundamental_incompleto":
        nivel_objetivo = "Concluir o Ensino Fundamental (e avançar para o Ensino Médio / Técnico)"
        ok_15 = idade >= eja_p.encceja_idade_minima_fundamental
        falta_15 = max(0, eja_p.encceja_idade_minima_fundamental - idade)
        rotas.append(
            RotaEjaItem(
                codigo="eja_fundamental",
                nome="EJA Ensino Fundamental (Presencial / Semipresencial)",
                elegivel_agora=ok_15,
                idade_minima_exigida=eja_p.encceja_idade_minima_fundamental,
                anos_faltantes=falta_15,
                prioridade="recomendada" if ok_15 else "futura",
                resumo=(
                    "Matrícula gratuita na rede pública municipal/estadual (noturno ou flexível)."
                ),
                base_legal="LDB (Lei nº 9.394/1996, arts. 37 e 38, I)",
                url_oficial="https://www.gov.br/mec/pt-br/",
            )
        )
        rotas.append(
            RotaEjaItem(
                codigo="encceja_fundamental",
                nome="ENCCEJA Ensino Fundamental (Certificação por Prova Única)",
                elegivel_agora=ok_15,
                idade_minima_exigida=eja_p.encceja_idade_minima_fundamental,
                anos_faltantes=falta_15,
                prioridade="recomendada" if ok_15 else "futura",
                resumo=(
                    "Exame gratuito anual do INEP: exige >= 100 pontos por área e >= 5,0 na "
                    "redação (gera declaração parcial nas matérias aprovadas)."
                ),
                base_legal="Edital INEP ENCCEJA & LDB art. 38, I",
                url_oficial=cert_data.geral.portal_inep,
            )
        )
        if idade >= eja_p.encceja_idade_minima_medio:
            alertas.append(
                "Atalho legal importante: com 18+ anos completos, você pode prestar diretamente "
                "o ENCCEJA Ensino Médio ou a Certificação pelo ENEM (Portaria INEP nº 7/2026), "
                "sem precisar concluir o Ensino Fundamental antes."
            )
            rotas.append(
                RotaEjaItem(
                    codigo="encceja_medio_direto",
                    nome="ENCCEJA Ensino Médio ou Certificação ENEM (Acesso Direto 18+)",
                    elegivel_agora=True,
                    idade_minima_exigida=eja_p.encceja_idade_minima_medio,
                    anos_faltantes=0,
                    prioridade="recomendada",
                    resumo=(
                        "Permite concluir diretamente o Ensino Médio por exame nacional "
                        "(ENCCEJA 100/5 ou ENEM 450/500)."
                    ),
                    base_legal="LDB art. 38, II e Portaria INEP nº 7/2026",
                    url_oficial=cert_data.geral.portal_certificacao_enem,
                )
            )
        else:
            rotas.append(
                RotaEjaItem(
                    codigo="fundamental_regular",
                    nome="Ensino Fundamental Regular / Correção de Fluxo",
                    elegivel_agora=True,
                    idade_minima_exigida=14,
                    anos_faltantes=0,
                    prioridade="recomendada",
                    resumo="Permanência na rede regular até completar 15 anos para EJA/ENCCEJA.",
                    base_legal="LDB art. 4º",
                    url_oficial="https://www.gov.br/mec/pt-br/",
                )
            )
            if entrada.deseja_curso_tecnico:
                rotas.append(
                    RotaEjaItem(
                        codigo="proeja_fic_fundamental",
                        nome="PROEJA Técnico Integrado (após 18 anos e término do Fundamental)",
                        elegivel_agora=False,
                        idade_minima_exigida=eja_p.encceja_idade_minima_medio,
                        anos_faltantes=eja_p.encceja_idade_minima_medio - idade,
                        prioridade="futura",
                        resumo=(
                            "Cursos técnicos integrados para jovens e adultos nos Institutos "
                            "Federais."
                        ),
                        base_legal="Decreto nº 5.840/2006",
                        url_oficial="https://www.gov.br/mec/pt-br/",
                    )
                )

    elif esc in {"fundamental_completo", "medio_incompleto"}:
        nivel_objetivo = "Concluir o Ensino Médio (e opcionalmente formação técnica)"
        ok_18 = idade >= eja_p.encceja_idade_minima_medio
        falta_18 = max(0, eja_p.encceja_idade_minima_medio - idade)

        if entrada.deseja_curso_tecnico and ok_18:
            rotas.append(
                RotaEjaItem(
                    codigo="proeja_tecnico_if",
                    nome="PROEJA — Ensino Médio Integrado ao Técnico (Institutos Federais)",
                    elegivel_agora=True,
                    idade_minima_exigida=eja_p.encceja_idade_minima_medio,
                    anos_faltantes=0,
                    prioridade="recomendada",
                    resumo=(
                        "Combina conclusão do Ensino Médio com formação técnica gratuita nos IFs "
                        "(em regra no período noturno)."
                    ),
                    base_legal="Decreto nº 5.840/2006",
                    url_oficial="https://www.gov.br/mec/pt-br/acesso-a-informacao/instituicoes-da-rede-federal",
                )
            )

        rotas.append(
            RotaEjaItem(
                codigo="eja_medio",
                nome="EJA Ensino Médio (Presencial, Noturno ou Semipresencial CEEJA)",
                elegivel_agora=ok_18,
                idade_minima_exigida=eja_p.encceja_idade_minima_medio,
                anos_faltantes=falta_18,
                prioridade="recomendada" if ok_18 else "futura",
                resumo=(
                    "Redes estaduais e CEEJAs oferecem conclusão em semestres com atendimento "
                    "noturno ou flexível; elegível ao Pé-de-Meia EJA dos 19 aos 24 anos (CadÚnico)."
                ),
                base_legal="LDB art. 38, II e Lei nº 14.818/2024",
                url_oficial="https://www.gov.br/mec/pt-br/pe-de-meia",
            )
        )
        rotas.append(
            RotaEjaItem(
                codigo="encceja_medio",
                nome="ENCCEJA Ensino Médio (Certificação Rápida por Áreas)",
                elegivel_agora=ok_18,
                idade_minima_exigida=eja_p.encceja_idade_minima_medio,
                anos_faltantes=falta_18,
                prioridade="recomendada" if ok_18 else "futura",
                resumo=(
                    "Exige >= 100 pontos por área e >= 5,0 na redação; declarações parciais "
                    "eliminam matérias de forma cumulativa."
                ),
                base_legal="Edital INEP ENCCEJA & LDB art. 38, II",
                url_oficial=cert_data.geral.portal_inep,
            )
        )
        rotas.append(
            RotaEjaItem(
                codigo="enem_certificacao_medio",
                nome="Certificação do Ensino Médio via ENEM (Portaria INEP nº 7/2026)",
                elegivel_agora=ok_18,
                idade_minima_exigida=eja_p.enem_certificacao_idade_minima,
                anos_faltantes=falta_18,
                prioridade="recomendada" if ok_18 else "futura",
                resumo=(
                    "Exige marcar intenção na inscrição, ter 18+ na 1ª prova, >= 450 pontos em "
                    "cada área e >= 500 na redação. A mesma nota vale para o SISU/ProUni/FIES!"
                ),
                base_legal=cert_data.geral.norma_enem,
                url_oficial=cert_data.geral.portal_certificacao_enem,
            )
        )

        if not ok_18:
            rotas.append(
                RotaEjaItem(
                    codigo="medio_tecnico_integrado",
                    nome="Ensino Médio Regular ou Técnico Integrado (IFs / ETEC)",
                    elegivel_agora=True,
                    idade_minima_exigida=14,
                    anos_faltantes=0,
                    prioridade="recomendada",
                    resumo=(
                        f"Com {idade} anos (faltam {falta_18} ano(s) para 18 anos), o caminho "
                        "vigente é o Ensino Médio regular ou Técnico Integrado nos IFs/ETECs."
                    ),
                    base_legal="LDB arts. 35 e 36-A",
                    url_oficial="https://www.gov.br/mec/pt-br/",
                )
            )
            alertas.append(
                f"Falta(m) {falta_18} ano(s) para atingir a idade mínima legal de 18 anos "
                "necessária para EJA Ensino Médio, ENCCEJA Médio e Certificação pelo ENEM."
            )

    else:
        nivel_objetivo = "Ensino Médio concluído — acesso ao Técnico Subsequente ou Ensino Superior"
        rotas.append(
            RotaEjaItem(
                codigo="proximo_passo_subsequente_ou_superior",
                nome="Técnico Subsequente (IFs/ETEC) ou Acesso Superior (SISU / ProUni / FIES)",
                elegivel_agora=True,
                idade_minima_exigida=14,
                anos_faltantes=0,
                prioridade="concluida",
                resumo=(
                    "Como o Ensino Médio já está concluído, utilize os módulos SISU Multi-ENEM, "
                    "Cotas Lei nº 14.723/2023, FIES/ProUni e Técnico Subsequente."
                ),
                base_legal="Lei nº 12.711/2012 e Edital SISU MEC",
                url_oficial="https://acessounico.mec.gov.br/",
            )
        )

    if potencial_pe_de_meia_eja:
        msg_cad = (
            "Com CadÚnico ativo, confira no direitos-br se a renda per capita familiar (<= 0,5 SM) "
            "habilita o Pé-de-Meia EJA."
            if entrada.cadunico_ativo
            else "Para receber o Pé-de-Meia EJA (19-24 anos), a família precisa estar no CadÚnico "
            "com renda per capita <= 0,5 SM."
        )
        alertas.append(msg_cad)

    if entrada.trabalha_ou_sem_tempo_diurno and esc != "medio_completo":
        alertas.append(
            "Para quem trabalha ou estuda à noite, combine busca por EJA noturno/CEEJA com os "
            "exames nacionais gratuitos (ENCCEJA / ENEM Certificação) e lembre da redução de "
            "jornada em estágios EJA (4h/dia e 20h/semana pela Lei nº 11.788/2008)."
        )

    orientacao_uf = _resolver_orientacao_uf(entrada.uf, "enem_medio", cert_data)
    if (
        orientacao_uf is not None
        and not orientacao_uf.secretaria_emite_enem
        and esc != "medio_completo"
    ):
        alertas.append(
            f"Em {orientacao_uf.uf}, se optar pela Certificação via ENEM, solicite no "
            f"{orientacao_uf.instituto_federal_referencia} / sistema INEP-IFSP (a "
            f"{orientacao_uf.secretaria_estadual} não adere ao ENEM certificador)."
        )

    citacoes = [
        LegalCitation(
            norma="LDB — Lei nº 9.394/1996",
            dispositivo="arts. 37 e 38",
            url_oficial="https://www.planalto.gov.br/ccivil_03/leis/l9394.htm",
            resumo=(
                "Assegura Educação de Jovens e Adultos gratuita e exames de certificação com "
                "idades mínimas de 15 anos (Fundamental) e 18 anos (Ensino Médio)."
            ),
        ),
        LegalCitation(
            norma=cert_data.geral.norma_enem,
            dispositivo="Certificação do Ensino Médio pelo ENEM",
            url_oficial=cert_data.geral.portal_certificacao_enem,
            resumo="Permite certificar o Ensino Médio pelo ENEM a partir dos 18 anos completos.",
        ),
        LegalCitation(
            norma="Decreto nº 5.840/2006 (PROEJA)",
            dispositivo="arts. 1º a 4º",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2006/decreto/d5840.htm",
            resumo="Institui o programa nacional de educação profissional integrada à EJA.",
        ),
    ]

    passos = [
        ActionStep(
            ordem=1,
            canal="Secretaria de Educação local / CEEJA ou Instituto Federal",
            acao=(
                "Escolher a rota elegível mais aderente ao seu horário (EJA/PROEJA presencial ou "
                "exames ENCCEJA/ENEM) e confirmar o calendário de inscrições."
            ),
            url_oficial=cert_data.geral.portal_inep,
            documentos_sugeridos=[
                "Documento oficial com foto e CPF",
                "Histórico escolar parcial ou declaração de escolaridade (se houver)",
                "Comprovante de residência e Folha Resumo do CadÚnico (para isenção/Pé-de-Meia)",
            ],
        ),
    ]

    return RotasEjaResult(
        competencia=entrada.competencia,
        idade=idade,
        escolaridade_atual=esc,
        nivel_objetivo=nivel_objetivo,
        pode_certificar_direto_medio_18_mais=pode_certificar_direto_medio,
        potencial_pe_de_meia_eja=potencial_pe_de_meia_eja,
        rotas_recomendadas=rotas,
        orientacao_certificadora_uf=orientacao_uf,
        alertas=alertas,
        citacoes_legais=citacoes,
        cross_links=_cross_links_eja(eja_p),
        passos=passos,
        aviso_legal=AVISO_LEGAL_TECNICO_EJA,
    )


__all__ = [
    "AreaCertificacaoResult",
    "AreaCode",
    "CertificacaoEjaInput",
    "CertificacaoEjaResult",
    "OrientacaoCertificadoraUf",
    "RotaEjaItem",
    "RotasEjaInput",
    "RotasEjaResult",
    "avaliar_certificacao_eja",
    "orientar_rotas_eja",
]
