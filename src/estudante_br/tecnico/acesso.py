"""Motores determinísticos de acesso ao Técnico Federal (IFs/CEFET/CPII), Partiu IF e ETEC."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from estudante_br.core.citations import (
    AVISO_LEGAL_TECNICO_EJA,
    ActionStep,
    LegalCitation,
)
from estudante_br.core.money import format_brl, quantize_brl
from estudante_br.core.params import (
    RedeTecnicaEstadual,
    load_cotas_checklists,
    load_params,
    load_vestibulinhos_guia,
    teto_em_sm,
)
from estudante_br.core.zero_pii import StrictZeroPIIModel
from estudante_br.sisu.cotas import ChecklistGrupo


class CotasTecnicoInput(StrictZeroPIIModel):
    """Entrada anônima para classificação na Lei de Cotas no Ensino Técnico Federal."""

    fundamental_publico_integral: bool = Field(
        description=(
            "Cursou integralmente o Ensino Fundamental (1º ao 9º ano / 1ª a 8ª série) em escola "
            "pública brasileira."
        )
    )
    escola_comunitaria_campo_conveniada: bool = Field(
        default=False,
        description=(
            "Cursou integralmente o Ensino Fundamental em escola comunitária do campo conveniada "
            "com o poder público (Lei nº 14.723/2023)."
        ),
    )
    certificacao_encceja_fundamental: bool = Field(
        default=False,
        description="Concluiu o Ensino Fundamental via ENCCEJA Fundamental (>= 15 anos).",
    )
    idade: int | None = Field(
        default=None,
        ge=10,
        le=120,
        description="Idade em anos completos no exame/matrícula.",
    )
    estudante_menor_de_18: bool = Field(
        default=True,
        description="Indica se o candidato é menor de 18 anos e terá representante legal.",
    )
    cursou_fundamental_privado: bool = Field(
        default=False,
        description="Cursou qualquer período do Ensino Fundamental em escola privada.",
    )
    renda_familiar_bruta_mensal: Decimal = Field(
        ge=Decimal("0"),
        description="Soma dos rendimentos brutos mensais da família (média últimos 3 meses).",
    )
    pessoas_familia: int = Field(
        ge=1,
        le=50,
        description="Total de pessoas no núcleo familiar (estudante + moradores).",
    )
    autodeclarado_ppi: Literal["nenhum", "preto", "pardo", "indigena"] = Field(
        default="nenhum",
        description="Autodeclaração étnico-racial para cotas PPI.",
    )
    quilombola: bool = Field(default=False, description="Candidato quilombola.")
    pcd: bool = Field(default=False, description="Pessoa com Deficiência (LBI nº 13.146/2015).")
    possui_cadunico_atualizado: bool = Field(
        default=False,
        description="Família possui inscrição ativa e atualizada no CadÚnico (<= 24 meses).",
    )
    modalidade_tecnico: Literal["integrado", "concomitante", "subsequente", "proeja"] = Field(
        default="integrado",
        description="Forma de oferta do curso técnico na Rede Federal.",
    )
    competencia: str = Field(
        default="2026-12",
        description="Competência normativa de referência (YYYY-MM).",
    )


class CotasTecnicoResult(BaseModel):
    """Resultado determinístico das cotas no Ensino Técnico Federal e checklist de matrícula."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    parametros_provisorios: bool
    modalidade_tecnico: Literal["integrado", "concomitante", "subsequente", "proeja"]
    renda_per_capita: Decimal
    teto_baixa_renda: Decimal
    atende_baixa_renda: bool
    atende_criterio_escola: bool
    modalidades_elegiveis_em_cascata: list[str]
    modalidade_mais_especifica: str
    ordem_remanejamento_sugerida: list[str]
    explicacao_cascata: str
    checklist_documental: list[ChecklistGrupo]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    aviso_legal: str


class PartiuIfInput(StrictZeroPIIModel):
    """Entrada anônima para verificação de elegibilidade ao programa Partiu IF (MEC)."""

    matriculado_9_ano_publica: bool = Field(
        description="Está regularmente matriculado no 9º ano do Ensino Fundamental público."
    )
    fundamental_integral_escola_publica: bool = Field(
        default=True,
        description="Cursou o Ensino Fundamental na rede pública sem passagem por escola privada.",
    )
    renda_familiar_bruta_mensal: Decimal = Field(
        ge=Decimal("0"),
        description="Renda familiar bruta mensal em R$.",
    )
    pessoas_familia: int = Field(
        ge=1,
        le=50,
        description="Total de pessoas no núcleo familiar.",
    )
    autodeclarado_ppi: Literal["nenhum", "preto", "pardo", "indigena"] = Field(
        default="nenhum",
        description="Autodeclaração preto, pardo ou indígena.",
    )
    quilombola: bool = Field(default=False, description="Candidato quilombola.")
    pcd: bool = Field(default=False, description="Pessoa com Deficiência (PcD).")
    possui_cadunico_atualizado: bool = Field(
        default=False,
        description="Família inscrita no Cadastro Único (facilita comprovação de renda).",
    )
    competencia: str = Field(
        default="2026-12",
        description="Competência normativa de referência (YYYY-MM).",
    )


class PartiuIfResult(BaseModel):
    """Resultado determinístico de elegibilidade ao cursinho preparatório Partiu IF."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    parametros_provisorios: bool
    situacao: Literal[
        "prioritario_partiu_if",
        "elegivel_sem_prioridade_cotas",
        "inelegivel_etapa_ou_rede",
    ]
    grupos_prioritarios: list[str]
    renda_per_capita: Decimal
    teto_baixa_renda: Decimal
    atende_baixa_renda: bool
    ajuda_custo_mensal: Decimal
    duracao_meses: int
    valor_total_estimado: Decimal
    carga_horaria_horas: int
    frequencia_minima_percentual: Decimal
    checklist_documental: list[str]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    aviso_legal: str


class VestibulinhoEtecInput(StrictZeroPIIModel):
    """Entrada anônima para cálculo da nota no Vestibulinho ETEC (CPS-SP) e guia estadual."""

    acertos: int = Field(
        ge=0,
        le=100,
        description="Número de acertos na prova objetiva (cada questão vale 1 ponto).",
    )
    total_questoes: int = Field(
        default=50,
        ge=10,
        le=100,
        description="Total de questões objetivas da prova (padrão ETEC: 50).",
    )
    modalidade_curso: Literal[
        "ensino_medio_integrado",
        "tecnico_modular",
        "especializacao_tecnica",
    ] = Field(
        default="ensino_medio_integrado",
        description="Modalidade disputada no Vestibulinho ETEC.",
    )
    afrodescendente: bool = Field(
        default=False,
        description="Declarou-se afrodescendente (+3% na Pontuação Acrescida).",
    )
    escolaridade_publica_fundamental_6_ao_9: bool = Field(
        default=False,
        description=(
            "Cursou integralmente do 6º ao 9º ano (ou 5ª a 8ª série) em escola pública (+10%)."
        ),
    )
    nota_prova_aptidao: Decimal | None = Field(
        default=None,
        ge=Decimal("0"),
        le=Decimal("100"),
        description="Nota opcional da Prova de Aptidão (PA) para cursos específicos.",
    )
    pcd: bool = Field(
        default=False,
        description="Pessoa com Deficiência concorrendo também à reserva legal estadual.",
    )
    vagas_turma: int = Field(
        default=40,
        ge=10,
        le=100,
        description="Total de vagas da turma para cálculo da cota PcD (Lei SP nº 18.167/2025).",
    )
    uf_referencia: str | None = Field(
        default="SP",
        min_length=2,
        max_length=2,
        description="Sigla UF opcional para consultar redes técnicas estaduais de referência.",
    )
    competencia: str = Field(
        default="2026-12",
        description="Competência normativa de referência (YYYY-MM).",
    )

    @model_validator(mode="after")
    def _validar_acertos(self) -> VestibulinhoEtecInput:
        if self.acertos > self.total_questoes:
            raise ValueError(
                f"Número de acertos ({self.acertos}) não pode ultrapassar "
                f"total_questoes ({self.total_questoes})."
            )
        return self


class VestibulinhoEtecResult(BaseModel):
    """Resultado determinístico do cálculo da ETEC, reserva PcD e redes estaduais."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    modalidade_curso: Literal[
        "ensino_medio_integrado",
        "tecnico_modular",
        "especializacao_tecnica",
    ]
    acertos: int
    total_questoes: int
    pontuacao_acrescida_aplicavel: bool
    percentual_afrodescendencia: Decimal
    percentual_escolaridade_publica: Decimal
    percentual_bonus_total: Decimal
    fator_multiplicador: Decimal
    formula_aplicada: str
    nota_base: Decimal
    nota_final: Decimal
    ganho_pontuacao_acrescida: Decimal
    supera_maximo_prova: bool
    vagas_reservadas_pcd_turma: int
    concorre_pcd_e_ampla_simultaneamente: bool
    criterios_desempate: list[str]
    redes_estaduais_uf: list[RedeTecnicaEstadual]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    aviso_legal: str


def classificar_cotas_tecnico(entrada: CotasTecnicoInput) -> CotasTecnicoResult:
    """Classifica cotas federais no Ensino Técnico de Nível Médio (Lei nº 12.711/2012, art. 4º)."""
    params = load_params(entrada.competencia)
    checklists_data = load_cotas_checklists()

    renda_per_capita = quantize_brl(
        entrada.renda_familiar_bruta_mensal / Decimal(entrada.pessoas_familia)
    )
    teto_baixa_renda = teto_em_sm(params, params.tecnico.teto_baixa_renda_sm)
    atende_baixa_renda = renda_per_capita <= teto_baixa_renda

    alertas: list[str] = []
    if params.meta.provisional and params.meta.nota_provisoria:
        alertas.append(
            f"Parâmetros provisórios ({entrada.competencia}): {params.meta.nota_provisoria}"
        )

    idade_encceja_ok = (
        entrada.idade is None or entrada.idade >= params.eja.encceja_idade_minima_fundamental
    )
    if entrada.certificacao_encceja_fundamental and not idade_encceja_ok:
        alertas.append(
            "Certificação do Ensino Fundamental via ENCCEJA exige idade mínima de "
            f"{params.eja.encceja_idade_minima_fundamental} anos completos na data do exame "
            "(LDB art. 38, I)."
        )

    atende_criterio_escola = not entrada.cursou_fundamental_privado and (
        entrada.fundamental_publico_integral
        or entrada.escola_comunitaria_campo_conveniada
        or (entrada.certificacao_encceja_fundamental and idade_encceja_ok)
    )

    if entrada.cursou_fundamental_privado and (
        entrada.fundamental_publico_integral
        or entrada.escola_comunitaria_campo_conveniada
        or entrada.certificacao_encceja_fundamental
    ):
        alertas.append(
            "Qualquer período do Ensino Fundamental cursado em escola privada (mesmo com bolsa "
            "de 100%) impede o uso das cotas federais da Lei nº 12.711/2012 (art. 4º)."
        )

    if entrada.modalidade_tecnico == "subsequente":
        alertas.append(
            "No Técnico Subsequente, a Lei nº 12.711/2012 (art. 4º) prevê escola pública no "
            "Ensino Fundamental, mas alguns editais de IFs/CEFETs exigem também comprovação do "
            "Ensino Médio; confira o edital da instituição."
        )
    elif (
        entrada.modalidade_tecnico == "proeja"
        and entrada.idade is not None
        and entrada.idade < params.eja.encceja_idade_minima_medio
    ):
        alertas.append(
            "Cursos técnicos na modalidade PROEJA exigem idade mínima de 18 anos na matrícula "
            "(Decreto nº 5.840/2006)."
        )

    is_ppi = entrada.autodeclarado_ppi != "nenhum"
    elegiveis_set: set[str] = {"AC"}
    if atende_criterio_escola:
        elegiveis_set.add("LI_EP")
        if entrada.pcd:
            elegiveis_set.add("LI_PCD")
        if entrada.quilombola:
            elegiveis_set.add("LI_Q")
        if is_ppi:
            elegiveis_set.add("LI_PPI")

        if atende_baixa_renda:
            elegiveis_set.add("LB_EP")
            if entrada.pcd:
                elegiveis_set.add("LB_PCD")
            if entrada.quilombola:
                elegiveis_set.add("LB_Q")
            if is_ppi:
                elegiveis_set.add("LB_PPI")

    modalidades_em_cascata = [mod for mod in params.cotas.ordem_cascata if mod in elegiveis_set]
    modalidade_mais_especifica = modalidades_em_cascata[-1]

    if modalidade_mais_especifica == "AC":
        ordem_remanejamento: list[str] = []
        explicacao_cascata = (
            "Com base nos dados declarados, a concorrência no processo seletivo federal ocorre em "
            "Ampla Concorrência (AC), pois não foi preenchido o requisito de integralidade do "
            "Ensino Fundamental em escola pública ou comunitária do campo conveniada."
        )
    else:
        ordem_remanejamento = list(
            checklists_data.remanejamento.get(modalidade_mais_especifica, [])
        )
        explicacao_cascata = (
            "Pelo art. 4º da Lei nº 12.711/2012 (com redação da Lei nº 14.723/2023), as "
            "instituições federais de ensino técnico de nível médio reservam >= 50% das vagas "
            "a egressos integrais do Ensino Fundamental público. Todos concorrem PRIMEIRO em AC "
            "e, não atingindo a nota de corte, disputam em cascata até "
            f"{modalidade_mais_especifica}: {' -> '.join(modalidades_em_cascata)}."
        )

    eh_menor = entrada.estudante_menor_de_18 or (entrada.idade is not None and entrada.idade < 18)

    if atende_criterio_escola and atende_baixa_renda and not entrada.possui_cadunico_atualizado:
        alertas.append(
            "Para as cotas LB_* (<= 1 SM), manter o CadÚnico atualizado agiliza a análise "
            "socioeconômica nos editais dos Institutos Federais e CEFETs."
        )

    checklist: list[ChecklistGrupo] = []

    def _add_grupo(chave: str) -> None:
        g = checklists_data.checklists[chave]
        checklist.append(
            ChecklistGrupo(
                categoria=g.categoria,
                itens=list(g.itens),
                observacao=g.observacao,
            )
        )

    if atende_criterio_escola:
        if entrada.fundamental_publico_integral or entrada.certificacao_encceja_fundamental:
            _add_grupo("escolaridade_fundamental")
        if entrada.escola_comunitaria_campo_conveniada:
            _add_grupo("escolaridade_campo")
        if eh_menor:
            _add_grupo("menor_responsavel_tecnico")
        if atende_baixa_renda:
            if entrada.possui_cadunico_atualizado:
                _add_grupo("renda_cadunico")
            _add_grupo("renda_geral")
        if entrada.autodeclarado_ppi in {"preto", "pardo"}:
            _add_grupo("ppi_preto_pardo")
        elif entrada.autodeclarado_ppi == "indigena":
            _add_grupo("ppi_indigena")
        if entrada.quilombola:
            _add_grupo("quilombola")
        if entrada.pcd:
            _add_grupo("pcd")

    citacoes = [
        LegalCitation(
            norma="Lei nº 12.711/2012 (redação da Lei nº 14.723/2023)",
            dispositivo="art. 4º e art. 5º",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14723.htm",
            resumo=(
                "Estende a reserva de 50% (LI_*/LB_*, quilombolas, PcD, PPI e teto de 1 SM per "
                "capita) às instituições federais de ensino técnico de nível médio para egressos "
                "do Ensino Fundamental público."
            ),
        ),
        LegalCitation(
            norma="Decreto nº 11.781/2023",
            dispositivo="art. 1º e art. 2º",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/decreto/d11781.htm",
            resumo="Regulamenta a reserva de vagas e apuração de renda familiar per capita.",
        ),
        LegalCitation(
            norma="Portaria MEC nº 2.027/2023",
            dispositivo="arts. 1º a 4º",
            url_oficial="https://mecnormas.mec.gov.br/pesquisa/detalhar/5120",
            resumo="Atualiza diretrizes operacionais das cotas na Rede Federal.",
        ),
        LegalCitation(
            norma=f"Parâmetro de Salário Mínimo ({entrada.competencia})",
            dispositivo=params.meta.base_legal_sm,
            resumo=(
                f"Teto de 1 SM per capita vigente: {format_brl(teto_baixa_renda)} "
                f"(renda familiar apurada: {format_brl(renda_per_capita)}/pessoa)."
            ),
        ),
    ]

    passos = [
        ActionStep(
            ordem=1,
            canal="Portal de Seleção do Instituto Federal / CEFET / Colégio Pedro II",
            acao=(
                "Ler o edital do campus desejado (vestibulinho/sorteio/análise de histórico) e "
                "indicar a modalidade elegível dentro do prazo de inscrição."
            ),
            url_oficial="https://www.gov.br/mec/pt-br/acesso-a-informacao/instituicoes-da-rede-federal",
        ),
        ActionStep(
            ordem=2,
            canal="Matrícula Acadêmica (com responsável legal, se menor de 18 anos)",
            acao=(
                "Reunir o histórico integral do Ensino Fundamental em escola pública e os "
                "comprovantes da cota antes da publicação da 1ª chamada."
            ),
            documentos_sugeridos=(
                checklist[0].itens
                if checklist
                else ["Histórico/declaração escolar e documento com foto + CPF"]
            ),
        ),
    ]

    return CotasTecnicoResult(
        competencia=entrada.competencia,
        parametros_provisorios=params.meta.provisional,
        modalidade_tecnico=entrada.modalidade_tecnico,
        renda_per_capita=renda_per_capita,
        teto_baixa_renda=teto_baixa_renda,
        atende_baixa_renda=atende_baixa_renda,
        atende_criterio_escola=atende_criterio_escola,
        modalidades_elegiveis_em_cascata=modalidades_em_cascata,
        modalidade_mais_especifica=modalidade_mais_especifica,
        ordem_remanejamento_sugerida=ordem_remanejamento,
        explicacao_cascata=explicacao_cascata,
        checklist_documental=checklist,
        alertas=alertas,
        citacoes_legais=citacoes,
        passos=passos,
        aviso_legal=AVISO_LEGAL_TECNICO_EJA,
    )


def verificar_partiu_if(entrada: PartiuIfInput) -> PartiuIfResult:
    """Verifica elegibilidade ao programa preparatório Partiu IF (MEC) e ajuda de custo."""
    params = load_params(entrada.competencia)

    renda_per_capita = quantize_brl(
        entrada.renda_familiar_bruta_mensal / Decimal(entrada.pessoas_familia)
    )
    teto_baixa_renda = teto_em_sm(params, params.tecnico.teto_baixa_renda_sm)
    atende_baixa_renda = renda_per_capita <= teto_baixa_renda

    is_ppi = entrada.autodeclarado_ppi != "nenhum"
    grupos_prioritarios: list[str] = []
    if atende_baixa_renda:
        grupos_prioritarios.append("baixa_renda_1sm")
    if is_ppi:
        grupos_prioritarios.append("ppi")
    if entrada.quilombola:
        grupos_prioritarios.append("quilombola")
    if entrada.pcd:
        grupos_prioritarios.append("pcd")

    situacao: Literal[
        "prioritario_partiu_if",
        "elegivel_sem_prioridade_cotas",
        "inelegivel_etapa_ou_rede",
    ]
    if not entrada.matriculado_9_ano_publica:
        situacao = "inelegivel_etapa_ou_rede"
    elif entrada.fundamental_integral_escola_publica and grupos_prioritarios:
        situacao = "prioritario_partiu_if"
    else:
        situacao = "elegivel_sem_prioridade_cotas"

    ajuda_mensal = params.tecnico.partiu_if_bolsa_mensal
    duracao_meses = params.tecnico.partiu_if_duracao_meses
    valor_total_estimado = quantize_brl(ajuda_mensal * Decimal(duracao_meses))
    carga_horaria = params.tecnico.partiu_if_carga_horaria_horas
    freq_min = params.tecnico.partiu_if_frequencia_minima_percentual

    alertas: list[str] = []
    if params.meta.provisional and params.meta.nota_provisoria:
        alertas.append(
            f"Parâmetros provisórios ({entrada.competencia}): {params.meta.nota_provisoria}"
        )

    if situacao == "inelegivel_etapa_ou_rede":
        alertas.append(
            "O Partiu IF atende estudantes regularmente matriculados no 9º ano do Ensino "
            "Fundamental da rede pública que se preparam para o técnico integrado nos IFs/CEFETs."
        )
    elif situacao == "elegivel_sem_prioridade_cotas":
        alertas.append(
            "O público prioritário do Partiu IF é formado por estudantes do 9º ano público nos "
            "grupos da Lei nº 14.723/2023 (renda <= 1 SM per capita, PPI, quilombolas ou PcD). "
            "Sem enquadramento prioritário, a participação depende de eventuais vagas ociosas."
        )
    else:
        alertas.append(
            f"O recebimento da ajuda de custo de {format_brl(ajuda_mensal)}/mês durante os "
            f"{duracao_meses} meses exige frequência mínima mensal de {freq_min}% nas aulas do "
            "curso."
        )

    if (
        situacao == "prioritario_partiu_if"
        and atende_baixa_renda
        and not entrada.possui_cadunico_atualizado
    ):
        alertas.append(
            "Para comprovar renda <= 1 SM per capita no edital do campus, ter o CadÚnico "
            "atualizado costuma substituir a entrega de múltiplos comprovantes de renda familiar."
        )

    checklist_documental = [
        "Comprovante ou declaração de matrícula ativa no 9º ano do Ensino Fundamental público.",
        "Histórico escolar parcial do Ensino Fundamental (ou declaração de escolaridade pública).",
        "RG/CPF do estudante e do representante legal (menor de 18 anos).",
    ]
    if atende_baixa_renda:
        checklist_documental.append(
            "Folha Resumo do CadÚnico ou comprovantes de renda familiar <= 1 SM per capita."
        )
    if is_ppi:
        checklist_documental.append(
            "Autodeclaração étnico-racial assinada pelo estudante e responsável."
        )
    if entrada.quilombola:
        checklist_documental.append("Declaração de pertencimento quilombola conforme edital do IF.")
    if entrada.pcd:
        checklist_documental.append("Laudo médico comprobatório da condição de PcD.")

    citacoes = [
        LegalCitation(
            norma="Programa Partiu IF — Portaria MEC / SETEC e FAQ Oficial MEC",
            dispositivo="Critérios de acesso, carga horária (320h) e bolsa (R$ 200/mês)",
            url_oficial="https://www.gov.br/mec/pt-br/acesso-a-informacao/perguntas-frequentes/partiu-if",
            resumo=(
                "Curso gratuito de reforço escolar em Português, Matemática, Ciências da Natureza "
                "e acompanhamento psicopedagógico para estudantes do 9º ano público nos grupos "
                "prioritários da Lei nº 14.723/2023."
            ),
        ),
        LegalCitation(
            norma="Lei nº 14.723/2023 (Lei de Cotas)",
            dispositivo="Critérios de grupo prioritário e teto de 1 SM per capita",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14723.htm",
            resumo=(
                f"Teto de renda baixa renda referência ({entrada.competencia}): "
                f"{format_brl(teto_baixa_renda)} por pessoa."
            ),
        ),
    ]

    passos = [
        ActionStep(
            ordem=1,
            canal="Portal de Editais do IF / CEFET / Colégio Pedro II mais próximo",
            acao=(
                "Acompanhar a abertura das inscrições do edital Partiu IF (geralmente no 1º "
                "trimestre de cada ano letivo) diretamente no site do Instituto Federal."
            ),
            url_oficial="https://www.gov.br/mec/pt-br/acesso-a-informacao/perguntas-frequentes/partiu-if",
            documentos_sugeridos=checklist_documental,
        ),
        ActionStep(
            ordem=2,
            canal="Coordenação do Partiu IF no Campus",
            acao=(
                "Manter frequência >= 75% nas 320h presenciais ao longo de 8 meses e cadastrar "
                "conta bancária no nome do estudante para receber a ajuda de custo mensal."
            ),
        ),
    ]

    return PartiuIfResult(
        competencia=entrada.competencia,
        parametros_provisorios=params.meta.provisional,
        situacao=situacao,
        grupos_prioritarios=grupos_prioritarios,
        renda_per_capita=renda_per_capita,
        teto_baixa_renda=teto_baixa_renda,
        atende_baixa_renda=atende_baixa_renda,
        ajuda_custo_mensal=ajuda_mensal,
        duracao_meses=duracao_meses,
        valor_total_estimado=valor_total_estimado,
        carga_horaria_horas=carga_horaria,
        frequencia_minima_percentual=freq_min,
        checklist_documental=checklist_documental,
        alertas=alertas,
        citacoes_legais=citacoes,
        passos=passos,
        aviso_legal=AVISO_LEGAL_TECNICO_EJA,
    )


def calcular_vestibulinho_etec(entrada: VestibulinhoEtecInput) -> VestibulinhoEtecResult:
    """Calcula nota final com Pontuação Acrescida da ETEC/CPS-SP, cota PcD e guia estadual."""
    params = load_params(entrada.competencia)
    guia = load_vestibulinhos_guia()

    aplicavel = entrada.modalidade_curso != "especializacao_tecnica"
    perc_afro = (
        params.tecnico.etec_bonus_afrodescendencia
        if (aplicavel and entrada.afrodescendente)
        else Decimal("0.00")
    )
    perc_publica = (
        params.tecnico.etec_bonus_escola_publica
        if (aplicavel and entrada.escolaridade_publica_fundamental_6_ao_9)
        else Decimal("0.00")
    )
    perc_total = perc_afro + perc_publica
    fator = Decimal("1.00") + perc_total

    if entrada.nota_prova_aptidao is None:
        nota_base_raw = Decimal(entrada.acertos)
        formula = "NF = N * (1 + A + P)"
    else:
        nota_base_raw = (
            Decimal(entrada.acertos) + Decimal("2") * entrada.nota_prova_aptidao
        ) / Decimal("2")
        formula = "NF = [(N + 2 * PA) / 2] * (1 + A + P)"

    nota_base = quantize_brl(nota_base_raw)
    nota_final = quantize_brl(nota_base_raw * fator)
    ganho = quantize_brl(nota_final - nota_base)
    supera_maximo = (entrada.nota_prova_aptidao is None) and (
        nota_final > Decimal(entrada.total_questoes)
    )

    if entrada.vagas_turma < 32:
        vagas_pcd = params.tecnico.etec_cota_pcd_vagas_turma_ate_31
    elif entrada.vagas_turma <= 40:
        vagas_pcd = params.tecnico.etec_cota_pcd_vagas_turma_32_a_40
    else:
        calculadas = int(
            (
                Decimal(entrada.vagas_turma)
                * params.tecnico.etec_cota_pcd_percentual_ibge
                / Decimal("100")
            ).to_integral_value(rounding=ROUND_HALF_UP)
        )
        vagas_pcd = max(params.tecnico.etec_cota_pcd_vagas_turma_32_a_40, calculadas)

    alertas: list[str] = []
    if not aplicavel and (
        entrada.afrodescendente or entrada.escolaridade_publica_fundamental_6_ao_9
    ):
        alertas.append(
            "Nos cursos de Especialização Técnica de Nível Médio, o Sistema de Pontuação "
            "Acrescida não é aplicado à nota final (as respostas valem apenas para pesquisa CPS)."
        )
    if supera_maximo:
        alertas.append(
            f"Com a Pontuação Acrescida aplicada, sua nota final ({nota_final}) supera o total "
            f"de questões da prova ({entrada.total_questoes}), o que é normal e válido na regra do "
            "Vestibulinho ETEC."
        )
    if entrada.pcd:
        alertas.append(
            f"Reserva PcD (Lei Estadual SP nº 18.167/2025): {vagas_pcd} vaga(s) reservada(s) "
            f"para turma de {entrada.vagas_turma} vagas (6,3% IBGE). O candidato PcD concorre "
            "simultaneamente na Ampla Concorrência e acumula normalmente a Pontuação Acrescida, "
            "devendo enviar laudo médico no prazo do edital."
        )
    if aplicavel and entrada.escolaridade_publica_fundamental_6_ao_9:
        alertas.append(
            "Os +10% de escolaridade pública exigem comprovação integral do 6º ao 9º ano (ou 5ª "
            "a 8ª série) em escola pública na matrícula; na falta de documento, a pontuação "
            "acrescida é cancelada."
        )

    redes_uf = guia.por_uf(entrada.uf_referencia) if entrada.uf_referencia else []

    citacoes = [
        LegalCitation(
            norma=guia.etec.norma_pontuacao,
            dispositivo="Sistema de Pontuação Acrescida (NF = N*(1+A+P))",
            url_oficial=guia.etec.url_oficial,
            resumo=(
                "Concede +3% ao candidato que se autodeclarar afrodescendente e +10% ao egresso "
                "integral de escola pública do 6º ao 9º ano (+13% cumulativos)."
            ),
        ),
        LegalCitation(
            norma=guia.etec.norma_cota_pcd,
            dispositivo="Reserva de vagas PcD nas ETECs/FATECs",
            url_oficial=guia.etec.url_oficial,
            resumo=(
                "Reserva 2 vagas (< 32 vagas) ou 3 vagas (32-40 vagas) conforme proporção PcD de "
                "6,3% da população paulista (Censo IBGE 2022), com concorrência simultânea em AC."
            ),
        ),
    ]

    passos = [
        ActionStep(
            ordem=1,
            canal="Portal Vestibulinho ETEC (Centro Paula Souza)",
            acao=(
                "Assinalar corretamente os quesitos do Sistema de Pontuação Acrescida na ficha de "
                "inscrição e conferir a demanda por vaga da unidade/turno escolhida."
            ),
            url_oficial=guia.etec.url_oficial,
            documentos_sugeridos=(
                ["Histórico escolar ou declaração oficial do 6º ao 9º ano em escola pública"]
                if entrada.escolaridade_publica_fundamental_6_ao_9
                else ["Documento oficial com foto e CPF"]
            ),
        ),
    ]

    return VestibulinhoEtecResult(
        competencia=entrada.competencia,
        modalidade_curso=entrada.modalidade_curso,
        acertos=entrada.acertos,
        total_questoes=entrada.total_questoes,
        pontuacao_acrescida_aplicavel=aplicavel,
        percentual_afrodescendencia=perc_afro,
        percentual_escolaridade_publica=perc_publica,
        percentual_bonus_total=perc_total,
        fator_multiplicador=fator,
        formula_aplicada=formula,
        nota_base=nota_base,
        nota_final=nota_final,
        ganho_pontuacao_acrescida=ganho,
        supera_maximo_prova=supera_maximo,
        vagas_reservadas_pcd_turma=vagas_pcd,
        concorre_pcd_e_ampla_simultaneamente=True,
        criterios_desempate=list(guia.etec.criterios_desempate),
        redes_estaduais_uf=redes_uf,
        alertas=alertas,
        citacoes_legais=citacoes,
        passos=passos,
        aviso_legal=AVISO_LEGAL_TECNICO_EJA,
    )


__all__ = [
    "CotasTecnicoInput",
    "CotasTecnicoResult",
    "PartiuIfInput",
    "PartiuIfResult",
    "VestibulinhoEtecInput",
    "VestibulinhoEtecResult",
    "calcular_vestibulinho_etec",
    "classificar_cotas_tecnico",
    "verificar_partiu_if",
]
