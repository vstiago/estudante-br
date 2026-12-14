"""Motores determinísticos de corte etário (31/03), vaga escolar, inclusão/AEE e Lei 15.100."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import AVISO_LEGAL_BASICA, ActionStep, LegalCitation
from estudante_br.core.params import load_params
from estudante_br.core.zero_pii import StrictZeroPIIModel

TipoEscola = Literal["publica", "privada"]
PublicoAee = Literal["deficiencia", "tea", "altas_habilidades", "em_investigacao"]
MomentoEscolar = Literal[
    "sala_de_aula",
    "recreio_intervalo",
    "entrada_saida",
    "atividade_pedagogica_autorizada",
]


class CorteEtarioInput(StrictZeroPIIModel):
    """Entrada estritamente zero-PII (sem dia/mês de nascimento ou nome) para corte 31/03."""

    ano_nascimento: int = Field(
        ge=1990,
        le=2035,
        description="Apenas o ano de nascimento do estudante.",
    )
    aniversario_ate_31_marco: bool = Field(
        description="Indica se fez ou fará aniversário até 31/03 do ano letivo alvo (inclusive).",
    )
    ano_letivo_alvo: int = Field(
        default=2027,
        ge=2024,
        le=2035,
        description="Ano letivo pretendido.",
    )
    ja_cursava_etapa_anterior_em_transferencia: bool = Field(
        default=False,
        description=(
            "Estudante já cursava regularmente a etapa/ano anterior e está em transferência."
        ),
    )
    precisa_transporte_escolar: bool = Field(
        default=False,
        description="Reside distante de escola pública e necessita transporte escolar gratuito.",
    )
    vaga_negada_ou_fila_espera: bool = Field(
        default=False,
        description="Houve recusa de vaga ou permanência em fila de espera sem atendimento.",
    )
    competencia: str = Field(default="2026-12", description="Competência TOML.")


class CorteEtarioResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    ano_letivo_alvo: int
    data_corte: str
    idade_em_31_marco: int
    codigo_etapa: Literal["abaixo_idade_letiva", "creche", "pre_escola", "fundamental_ou_medio"]
    etapa_indicada: str
    ensino_obrigatorio_para_familia: bool
    dever_estado_vaga_imediato: bool
    garante_continuidade_transferencia: bool
    direito_escola_proxima_ou_transporte: bool
    roteiro_exigibilidade_vaga: list[str]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    aviso_legal: str


class InclusaoAeeInput(StrictZeroPIIModel):
    """Entrada anônima para verificação de direitos de Educação Especial / Inclusiva (AEE)."""

    tipo_escola: TipoEscola = Field(
        default="publica",
        description="Natureza da instituição: pública ou privada.",
    )
    publico_alvo_aee: PublicoAee = Field(
        default="tea",
        description="Perfil atendido pelo Atendimento Educacional Especializado (AEE).",
    )
    necessita_profissional_apoio: bool = Field(
        default=False,
        description="Estudante necessita apoio em locomoção, higiene, alimentação ou escolar.",
    )
    escola_recusou_vaga: bool = Field(
        default=False,
        description="Instituição recusou inscrição ou sugeriu troca por falta de estrutura.",
    )
    escola_cobrou_taxa_extra: bool = Field(
        default=False,
        description="Instituição privada cobrou mensalidade diferenciada, taxa de apoio ou PEI.",
    )
    competencia: str = Field(default="2026-12", description="Competência TOML.")


class InclusaoAeeResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    tipo_escola: TipoEscola
    publico_alvo_aee: PublicoAee
    direito_vaga_garantido: bool
    cobranca_taxa_extra_proibida: bool
    exige_laudo_para_iniciar_aee: bool
    direito_profissional_apoio_sem_custo: bool
    tem_violacao_grave: bool
    direitos_exigiveis: list[str]
    checklist_pei_e_documentos: list[str]
    canais_denuncia: list[str]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    aviso_legal: str


class Lei15100Input(StrictZeroPIIModel):
    """Entrada anônima sobre restrições e exceções da Lei nº 15.100/2025 nas escolas."""

    momento_escolar: MomentoEscolar = Field(
        default="recreio_intervalo",
        description=(
            "Contexto na escola: sala de aula, recreio/intervalo, entrada/saída ou aula autorizada."
        ),
    )
    autorizacao_docente_pedagogica: bool = Field(
        default=False,
        description="Uso estritamente pedagógico com autorização do professor/equipe escolar.",
    )
    uso_acessibilidade_ou_inclusao: bool = Field(
        default=False,
        description="Recurso de acessibilidade, comunicação alternativa ou inclusão (PcD/TEA).",
    )
    uso_condicao_saude: bool = Field(
        default=False,
        description="Uso vinculado a condição de saúde (ex.: monitoramento de glicemia/diabetes).",
    )
    situacao_perigo_ou_forca_maior: bool = Field(
        default=False,
        description="Situação de emergência, perigo iminente ou força maior.",
    )
    competencia: str = Field(default="2026-12", description="Competência TOML.")


class Lei15100Result(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    momento_escolar: MomentoEscolar
    uso_permitido: bool
    excecoes_aplicaveis: list[str]
    resumo_regra: str
    orientacoes_escola_familia: list[str]
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    aviso_legal: str


def calcular_corte_etario_e_vaga(entrada: CorteEtarioInput) -> CorteEtarioResult:
    """Determina etapa pelo corte etário de 31/03 (Res. CNE/CEB nº 2/2018) e roteiro de vaga."""
    params = load_params(entrada.competencia)
    b = params.basica

    diff = entrada.ano_letivo_alvo - entrada.ano_nascimento
    idade_corte = diff if entrada.aniversario_ate_31_marco else diff - 1
    data_corte = f"{b.corte_etario_dia:02d}/{b.corte_etario_mes:02d}/{entrada.ano_letivo_alvo}"

    alertas: list[str] = []
    roteiro: list[str] = [
        "Respeite a prioridade constitucional de vaga em escola pública próxima à residência "
        "(ECA art. 53, V) ou transporte escolar público gratuito (LDB art. 4º, VIII)."
    ]

    if idade_corte < 0:
        codigo_etapa: Literal[
            "abaixo_idade_letiva",
            "creche",
            "pre_escola",
            "fundamental_ou_medio",
        ] = "abaixo_idade_letiva"
        etapa_indicada = "Fora da idade letiva no início do ano alvo (verifique ano letivo)"
        obrigatorio = False
        dever_estado = False
        alertas.append(
            f"Com os anos informados, a idade em {data_corte} resulta negativa ({idade_corte}). "
            "Confira o ano de nascimento e o ano letivo alvo."
        )
    elif idade_corte < b.corte_etario_pre_escola_idade:
        codigo_etapa = "creche"
        etapa_indicada = f"Educação Infantil - Creche ({idade_corte} anos em {data_corte})"
        obrigatorio = False
        dever_estado = True
        roteiro.insert(
            0,
            "STF Tema 548 (Tese vinculante): a creche (0 a 3 anos) constitui direito público "
            "subjetivo de aplicabilidade direta e imediata, não podendo o município alegar falta "
            "de orçamento para negar a vaga quando a família procura atendimento.",
        )
    elif idade_corte < b.corte_etario_fundamental_idade:
        codigo_etapa = "pre_escola"
        periodo = "1º período (4 anos)" if idade_corte == 4 else "2º período (5 anos)"
        etapa_indicada = f"Educação Infantil - Pré-escola obrigatória ({periodo})"
        obrigatorio = True
        dever_estado = True
        roteiro.insert(
            0,
            "Ensino obrigatório dos 4 aos 5 anos (LDB art. 4º, I e STF Tema 548): o poder público "
            "municipal tem obrigação imediata de ofertar vaga gratuita na pré-escola.",
        )
    else:
        codigo_etapa = "fundamental_ou_medio"
        obrigatorio = idade_corte <= 17
        dever_estado = True
        if idade_corte == 6:
            etapa_indicada = "1º ano do Ensino Fundamental (ingresso obrigatório aos 6 anos)"
        elif idade_corte <= 14:
            ano_ef = idade_corte - 5
            etapa_indicada = (
                f"{ano_ef}º ano do Ensino Fundamental (referência etária de {idade_corte} anos)"
            )
        elif idade_corte <= 17:
            etapa_indicada = (
                f"Ensino Médio regular (referência etária de {idade_corte} anos em {data_corte})"
            )
        else:
            etapa_indicada = (
                f"Ensino Médio / Educação de Jovens e Adultos - EJA ({idade_corte} anos)"
            )

    if not entrada.aniversario_ate_31_marco and idade_corte in (3, 5):
        proxima = "Pré-escola (4 anos)" if idade_corte == 3 else "1º ano do Fundamental (6 anos)"
        alertas.append(
            f"Corte de 31/03 (ADC 17 STF + Res. CNE/CEB nº 2/2018): como o aniversário ocorre após "
            f"{data_corte}, a entrada direta na etapa {proxima} só ocorre se o estudante já vinha "
            "cursando a etapa imediatamente anterior (regra de continuidade do art. 7º)."
        )

    if entrada.ja_cursava_etapa_anterior_em_transferencia:
        roteiro.append(
            "Regra de continuidade de percurso (Res. CNE/CEB nº 2/2018, art. 7º): em "
            "transferência com histórico regular na etapa anterior, é garantida a progressão sem "
            "retrocesso da trajetória escolar."
        )

    if entrada.precisa_transporte_escolar:
        roteiro.append(
            "Transporte escolar gratuito (LDB art. 4º, VIII e art. 10/11): protocole solicitação "
            "junto à Secretaria Municipal/Estadual de Educação quando não houver vaga próxima "
            "acessível a pé."
        )

    if entrada.vaga_negada_ou_fila_espera:
        alertas.append(
            "Recusa de vaga ou fila sem previsão: peça protocolo escrito na escola/SME com a "
            "posição na fila e acione Conselho Tutelar, Defensoria Pública ou Ministério Público "
            "com base no ECA art. 53, V e STF Tema 548."
        )

    return CorteEtarioResult(
        competencia=entrada.competencia,
        ano_letivo_alvo=entrada.ano_letivo_alvo,
        data_corte=data_corte,
        idade_em_31_marco=idade_corte,
        codigo_etapa=codigo_etapa,
        etapa_indicada=etapa_indicada,
        ensino_obrigatorio_para_familia=obrigatorio,
        dever_estado_vaga_imediato=dever_estado,
        garante_continuidade_transferencia=entrada.ja_cursava_etapa_anterior_em_transferencia,
        direito_escola_proxima_ou_transporte=True,
        roteiro_exigibilidade_vaga=roteiro,
        alertas=alertas,
        citacoes_legais=[
            LegalCitation(
                norma="Resolução CNE/CEB nº 2/2018 e STF ADC 17",
                dispositivo="arts. 2º, 3º e 7º",
                url_oficial="https://portal.mec.gov.br/docman/outubro-2018-pdf/98311-rceb002-18/file",
                resumo=(
                    "Fixa 31 de março como data-corte nacional para pré-escola (4 anos) e 1º ano "
                    "do Fundamental (6 anos), assegurando continuidade do percurso já iniciado."
                ),
            ),
            LegalCitation(
                norma="STF Tema 548 (RE 1.008.166) e ECA (Lei nº 8.069/1990)",
                dispositivo="Tema 548 STF e ECA art. 53, V",
                url_oficial="https://www.planalto.gov.br/ccivil_03/leis/l8069.htm",
                resumo=(
                    "Reconhece a exigibilidade imediata de vaga em creche e pré-escola, além do "
                    "direito a escola pública próxima à residência do estudante."
                ),
            ),
        ],
        passos=[
            ActionStep(
                ordem=1,
                canal="Central de Vagas / Secretaria Municipal ou Estadual de Educação",
                acao=(
                    "Registrar o pedido de vaga e guardar o número de protocolo e comprovante da "
                    "posição em lista de espera, se houver."
                ),
            ),
            ActionStep(
                ordem=2,
                canal="Conselho Tutelar / Defensoria Pública / Ministério Público Estadual",
                acao=(
                    "Apresentar o protocolo caso a vaga próxima ou o transporte gratuito sejam "
                    "negados, requerendo efetivação imediata (STF Tema 548)."
                ),
            ),
        ],
        aviso_legal=AVISO_LEGAL_BASICA,
    )


def verificar_inclusao_aee(entrada: InclusaoAeeInput) -> InclusaoAeeResult:
    """Consolida garantias legais da Educação Especial/Inclusiva e AEE (LBI + ADI 5357)."""
    alertas: list[str] = []

    direitos: list[str] = [
        "Direito à matrícula em classe comum de escola pública ou privada, vedada qualquer recusa "
        "por motivo de deficiência ou TEA (LBI art. 28, § 1º e Lei nº 12.764/2012, art. 7º).",
        "Atendimento Educacional Especializado (AEE) no contraturno e Plano Educacional "
        "Individualizado (PEI/PAEE) com adaptações razoáveis de avaliação e currículo.",
        "Proibição absoluta de cobrança de valor adicional na mensalidade, anuidade ou taxa de "
        "apoio escolar (LBI art. 28, § 1º e STF ADI 5357).",
    ]
    if entrada.necessita_profissional_apoio:
        direitos.append(
            "Direito a profissional de apoio escolar (mediador/cuidador) sem custo extra para "
            "família, sempre que houver necessidade comprovada de auxílio às atividades "
            "escolares e de vida diária (LBI art. 3º, XIII e art. 28, XVII; Lei 12.764/2012)."
        )

    checklist_pei = [
        "Nota Técnica MEC/SECADI nº 04/2014: o AEE tem natureza pedagógica e NÃO exige entrega "
        "prévia de laudo clínico para iniciar o Estudo de Caso e as adaptações na escola.",
        "Apresentar, quando já disponível, relatório multiprofissional/escolar (mantendo eventual "
        "CID sob sigilo na pasta de atendimento, sem exposição em sistemas abertos).",
        "Solicitar à coordenação pedagógica o cronograma do Estudo de Caso, elaboração do PEI "
        "participativo com a família e definição do contraturno na sala de recursos (SRM).",
    ]

    canais = [
        "Ouvidoria da Secretaria de Educação (SME/SEE) para rede pública ou supervisão de ensino.",
        "Ministério Público Estadual (Promotoria de Educação / Pessoa com Deficiência) e "
        "Defensoria Pública para garantia urgente de vaga e profissional de apoio.",
    ]
    if entrada.tipo_escola == "privada":
        canais.append(
            "Procon estadual/municipal e Delegacia de Polícia (crime previsto no art. 8º da "
            "Lei nº 7.853/1989 e multa administrativa da Lei nº 12.764/2012, art. 7º)."
        )

    tem_violacao_grave = entrada.escola_recusou_vaga or entrada.escola_cobrou_taxa_extra
    if entrada.escola_recusou_vaga:
        alertas.append(
            "ALERTA DE ILEGALIDADE GRAVE: recusar matrícula de estudante com deficiência ou TEA "
            "viola a LBI (Lei nº 13.146/2015) e configura ilícito administrativo e penal "
            "(Lei nº 7.853/1989, art. 8º). Registre a recusa por escrito/e-mail e acione o MP."
        )
    if entrada.escola_cobrou_taxa_extra:
        alertas.append(
            "ALERTA DE COBRANÇA ILEGAL: o STF (ADI 5357) declarou constitucional a proibição de "
            "qualquer sobretaxa na mensalidade de escolas privadas para inclusão, PEI ou "
            "profissional de apoio."
        )
    if entrada.publico_alvo_aee == "em_investigacao":
        alertas.append(
            "Estudante em investigação diagnóstica: a falta de laudo médico fechado NÃO autoriza a "
            "escola a negar acolhimento pedagógico nem a suspender o Estudo de Caso do AEE."
        )

    return InclusaoAeeResult(
        competencia=entrada.competencia,
        tipo_escola=entrada.tipo_escola,
        publico_alvo_aee=entrada.publico_alvo_aee,
        direito_vaga_garantido=True,
        cobranca_taxa_extra_proibida=True,
        exige_laudo_para_iniciar_aee=False,
        direito_profissional_apoio_sem_custo=entrada.necessita_profissional_apoio,
        tem_violacao_grave=tem_violacao_grave,
        direitos_exigiveis=direitos,
        checklist_pei_e_documentos=checklist_pei,
        canais_denuncia=canais,
        alertas=alertas,
        citacoes_legais=[
            LegalCitation(
                norma="Lei Brasileira de Inclusão (LBI - Lei nº 13.146/2015) e STF ADI 5357",
                dispositivo="arts. 27, 28 e § 1º",
                url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2015/lei/l13146.htm",
                resumo=(
                    "Assegura sistema educacional inclusivo em escolas públicas e privadas, AEE, "
                    "profissional de apoio e proibição absoluta de cobrança extra."
                ),
            ),
            LegalCitation(
                norma="Lei nº 12.764/2012 (TEA) e Decreto nº 7.611/2011 (AEE)",
                dispositivo="art. 3º, parágrafo único, e art. 7º (Lei 12.764)",
                url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2012/lei/l12764.htm",
                resumo=(
                    "Garante acompanhante especializado em caso de comprovada necessidade e pune "
                    "o gestor escolar que recusar matrícula de estudante com TEA."
                ),
            ),
        ],
        passos=[
            ActionStep(
                ordem=1,
                canal="Direção Escolar / Sala de Recursos Multifuncionais (AEE)",
                acao=(
                    "Protocolar pedido de avaliação pedagógica / PEI sem aguardar laudo fechado e "
                    "solicitar resposta escrita em caso de negativa."
                ),
            ),
            ActionStep(
                ordem=2,
                canal="Promotoria da Educação / Defensoria Pública / Procon",
                acao=(
                    "Encaminhar print, contrato ou protocolo caso haja recusa de vaga, "
                    "ausência de profissional de apoio ou cobrança de sobretaxa."
                ),
            ),
        ],
        aviso_legal=AVISO_LEGAL_BASICA,
    )


def verificar_lei_15100_dispositivos(entrada: Lei15100Input) -> Lei15100Result:
    """Verifica regras e exceções da Lei nº 15.100/2025 sobre aparelhos na Educação Básica."""
    excecoes: list[str] = []
    if entrada.autorizacao_docente_pedagogica:
        excecoes.append(
            "Uso estritamente pedagógico ou didático autorizado pelo docente (Lei 15.100/2025)."
        )
    if entrada.uso_acessibilidade_ou_inclusao:
        excecoes.append(
            "Garantia de acessibilidade, inclusão de estudantes com deficiência ou tecnologia "
            "assistiva (Lei nº 15.100/2025)."
        )
    if entrada.uso_condicao_saude:
        excecoes.append(
            "Atendimento a condições de saúde (ex.: monitoramento contínuo de glicemia/diabetes ou "
            "acompanhamento médico essencial)."
        )
    if entrada.situacao_perigo_ou_forca_maior:
        excecoes.append("Estado de perigo, estado de necessidade ou força maior (art. 3º, § 1º).")

    alertas: list[str] = []
    if entrada.uso_acessibilidade_ou_inclusao or entrada.uso_condicao_saude:
        uso_permitido = True
        resumo = (
            "Uso PERMITIDO por exceção legal obrigatória da Lei nº 15.100/2025 (acessibilidade/"
            "inclusão ou condição de saúde), mesmo durante aulas, recreios ou intervalos."
        )
    elif entrada.situacao_perigo_ou_forca_maior:
        uso_permitido = True
        resumo = (
            "Uso PERMITIDO em razão de situação de perigo, necessidade ou força maior prevista na "
            "Lei nº 15.100/2025."
        )
    elif entrada.momento_escolar == "entrada_saida":
        uso_permitido = True
        resumo = (
            "Na entrada e na saída fora do horário de aulas/recreios, a comunicação rápida com a "
            "família é admitida conforme o regimento local da escola."
        )
    elif entrada.momento_escolar == "atividade_pedagogica_autorizada":
        uso_permitido = entrada.autorizacao_docente_pedagogica
        if uso_permitido:
            resumo = (
                "Uso PERMITIDO exclusivamente para a atividade pedagógica conduzida e autorizada "
                "pelo professor (Lei nº 15.100/2025)."
            )
        else:
            resumo = (
                "Uso RESTRITO: mesmo em atividade de ensino, é obrigatória autorização expressa "
                "do docente para utilização do aparelho portátil."
            )
    else:
        uso_permitido = entrada.autorizacao_docente_pedagogica and (
            entrada.momento_escolar == "sala_de_aula"
        )
        if uso_permitido:
            resumo = (
                "Uso PERMITIDO pontualmente em sala de aula mediante autorização pedagógica "
                "expressa do professor."
            )
        else:
            uso_permitido = False
            local_txt = (
                "sala de aula"
                if entrada.momento_escolar == "sala_de_aula"
                else "recreio e intervalos entre aulas"
            )
            resumo = (
                f"Uso RESTRITO durante {local_txt} na Educação Básica pela Lei nº 15.100/2025 "
                "(salvaguardadas as exceções legais de saúde, acessibilidade, perigo e fins "
                "pedagógicos autorizados)."
            )

    if entrada.autorizacao_docente_pedagogica and entrada.momento_escolar == "recreio_intervalo":
        alertas.append(
            "Autorização pedagógica docente aplica-se a aulas/atividades orientadas, não liberando "
            "o uso recreativo livre durante o recreio ou intervalo."
        )

    orientacoes = [
        "Porte vs. uso: a lei proíbe a utilização durante aulas, recreios e intervalos; o porte na "
        "mochila/guarda conforme plano escolar permanece regulado pelo regimento interno.",
        "Em casos de saúde ou acessibilidade, entregue comunicação simples à direção escolar para "
        "conhecimento prévio dos professores e inspetores sem expor diagnóstico ao público.",
        "Toda escola deve disponibilizar canal institucional de contato emergencial para que "
        "famílias e alunos possam se comunicar em urgências.",
    ]

    return Lei15100Result(
        competencia=entrada.competencia,
        momento_escolar=entrada.momento_escolar,
        uso_permitido=uso_permitido,
        excecoes_aplicaveis=excecoes,
        resumo_regra=resumo,
        orientacoes_escola_familia=orientacoes,
        alertas=alertas,
        citacoes_legais=[
            LegalCitation(
                norma="Lei nº 15.100/2025",
                dispositivo="arts. 1º a 4º",
                url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/lei/l15100.htm",
                resumo=(
                    "Restringe o uso de aparelhos eletrônicos pessoais na Educação Básica durante "
                    "aulas, recreios e intervalos, ressalvando acessibilidade, saúde, "
                    "perigo/força maior e fins estritamente pedagógicos autorizados."
                ),
            ),
            LegalCitation(
                norma="Guia MEC - Celulares na Escola",
                dispositivo="Orientações às redes e famílias",
                url_oficial="https://www.gov.br/mec/pt-br/celular-escola",
                resumo=(
                    "Diretrizes operacionais de implementação, diálogo com famílias e acolhimento."
                ),
            ),
        ],
        passos=[
            ActionStep(
                ordem=1,
                canal="Direção / Coordenação da Escola",
                acao=(
                    "Solicitar registro da exceção legal de saúde ou acessibilidade no prontuário "
                    "de atendimento escolar quando houver necessidade comprovada."
                ),
            )
        ],
        aviso_legal=AVISO_LEGAL_BASICA,
    )


__all__ = [
    "CorteEtarioInput",
    "CorteEtarioResult",
    "InclusaoAeeInput",
    "InclusaoAeeResult",
    "Lei15100Input",
    "Lei15100Result",
    "MomentoEscolar",
    "PublicoAee",
    "TipoEscola",
    "calcular_corte_etario_e_vaga",
    "verificar_inclusao_aee",
    "verificar_lei_15100_dispositivos",
]
