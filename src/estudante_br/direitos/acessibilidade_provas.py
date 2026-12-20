"""Guia determinístico de Atendimento Especializado em Provas (ENEM, Vestibulares e Concursos)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import AVISO_LEGAL, ActionStep, LegalCitation
from estudante_br.core.zero_pii import StrictZeroPIIModel

ExameTipo = Literal["enem", "vestibular_publico", "concurso_publico"]
CondicaoAtendimento = Literal[
    "baixa_visao_ou_cegueira",
    "surdez_ou_deficiencia_auditiva",
    "tdah_dislexia_ou_autismo",
    "deficiencia_fisica_mobilidade",
    "lactante",
    "sabatista",
    "nome_social",
    "gestante_ou_idoso",
]


class AcessibilidadeProvasInput(StrictZeroPIIModel):
    """Entrada anônima para consulta de recursos de acessibilidade em exames."""

    exame: ExameTipo = Field(default="enem")
    condicoes: list[CondicaoAtendimento] = Field(default_factory=list)
    teve_pedido_indeferido: bool = Field(default=False)


class AcessibilidadeProvasResult(BaseModel):
    """Resultado determinístico com recursos garantidos, checklist anônimo e recurso."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    exame: ExameTipo
    recursos_garantidos: list[str]
    checklist_documental_anonimo: list[str]
    texto_recurso_administrativo: str
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    aviso_legal: str


_RECURSOS_MAP: dict[CondicaoAtendimento, tuple[list[str], list[str]]] = {
    "baixa_visao_ou_cegueira": (
        [
            "Prova ampliada (fonte 18), superampliada (fonte 24) ou em Braille",
            "Auxílio ledor e transcritor (ou leitor de tela compatível)",
            "Tempo adicional de até 60 minutos por dia de prova (mediante laudo)",
        ],
        ["Laudo/relatório profissional assinado com CRM/registro e validade dentro do edital"],
    ),
    "surdez_ou_deficiencia_auditiva": (
        [
            "Videoprova em Libras (quando prevista no edital, ex.: ENEM) ou intérprete de Libras",
            "Leitura labial ou sala reservada com orientação visual",
            "Tempo adicional de até 60 minutos por dia de prova (mediante laudo)",
        ],
        ["Laudo ou exame audiométrico/relatório médico conforme exigido pelo edital"],
    ),
    "tdah_dislexia_ou_autismo": (
        [
            "Tempo adicional de até 60 minutos por dia de prova",
            "Sala individual ou com menor estímulo sensorial (quando indicado)",
            "Auxílio ledor/transcritor e correção diferenciada (quando prevista na norma)",
        ],
        [
            "Laudo/relatório técnico assinado por profissional habilitado com descrição "
            "da necessidade"
        ],
    ),
    "deficiencia_fisica_mobilidade": (
        [
            "Sala de fácil acesso e mobiliário acessível",
            "Auxílio para manuseio/transcrição de cartão-resposta se houver limitação motora",
            "Tempo adicional de até 60 minutos quando justificado funcionalmente",
        ],
        ["Documento comprobatório de necessidade de adaptação arquitetônica/funcional"],
    ),
    "lactante": (
        [
            "Acompanhante maior de idade para guarda do bebê em sala reservada",
            "Direito de amamentar a cada 2 horas por até 30 minutos (Lei nº 13.872/2019)",
            "Compensação integral do tempo despendido na amamentação ao final da prova",
        ],
        ["Certidão de nascimento da criança (sem necessidade de anexar dados sensíveis extras)"],
    ),
    "sabatista": (
        [
            "Atendimento em horário alternativo respeitando guarda religiosa (Lei nº 13.796/2019)",
            "Ingresso no local no horário regular e realização da prova após o pôr do sol",
        ],
        ["Declaração da instituição religiosa conforme prazo do edital (quando solicitada)"],
    ),
    "nome_social": (
        [
            "Identificação pelo nome social na lista de chamada, sala e materiais de prova",
            "Tratamento compatível com a identidade de gênero (Decreto nº 8.727/2016)",
        ],
        ["Solicitação formal na inscrição dentro do prazo previsto no edital"],
    ),
    "gestante_ou_idoso": (
        [
            "Sala de fácil acesso, prioridade no atendimento e mobiliário confortável",
            "Acesso facilitado a sanitários e água durante o exame",
        ],
        ["Autodeclaração ou comprovante de idade/gestação conforme regras do edital"],
    ),
}


def consultar_acessibilidade_provas(
    inp: AcessibilidadeProvasInput,
) -> AcessibilidadeProvasResult:
    """Retorna recursos de acessibilidade, checklist documental e minuta de recurso."""
    recursos: list[str] = []
    checklist: list[str] = []
    alertas: list[str] = []

    for cond in inp.condicoes:
        rec_list, doc_list = _RECURSOS_MAP[cond]
        for r in rec_list:
            if r not in recursos:
                recursos.append(r)
        for d in doc_list:
            if d not in checklist:
                checklist.append(d)

    if not inp.condicoes:
        alertas.append(
            "Selecione ao menos uma condição para listar recursos garantidos e checklist."
        )

    if inp.teve_pedido_indeferido:
        alertas.append(
            "Atenção ao prazo curto de recurso administrativo (geralmente 2 a 5 dias úteis após "
            "a divulgação do resultado preliminar de atendimento especializado)."
        )

    fundamentos = ["LBI (Lei nº 13.146/2015)"]
    if "lactante" in inp.condicoes:
        fundamentos.append("Lei nº 13.872/2019 (lactantes)")
    if "sabatista" in inp.condicoes:
        fundamentos.append("Lei nº 13.796/2019 (guarda religiosa)")
    if "nome_social" in inp.condicoes:
        fundamentos.append("Decreto nº 8.727/2016 (nome social)")
    recurso = (
        "Apresento recurso administrativo contra o indeferimento do pedido de atendimento "
        "especializado, requerendo a concessão integral dos recursos de acessibilidade "
        f"solicitados na inscrição, nos termos de: {', '.join(fundamentos)}."
    )

    citacoes = [
        LegalCitation(
            norma="LBI (Lei nº 13.146/2015)",
            dispositivo=(
                "arts. 27, 28 e 30 (acessibilidade e tempo adicional em processos seletivos)"
            ),
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2015/lei/l13146.htm",
        ),
        LegalCitation(
            norma="Lei nº 13.872/2019",
            dispositivo="direito à amamentação e compensação de tempo em concursos",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2019/lei/l13872.htm",
        ),
        LegalCitation(
            norma="Lei nº 13.796/2019",
            dispositivo="prestações alternativas por escusa de consciência religiosa",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2019/lei/l13796.htm",
        ),
    ]

    passos = [
        ActionStep(
            ordem=1,
            canal="Página do Participante / Banca Organizadora",
            acao="Conferir motivo do indeferimento e anexar documento complementar legível.",
        ),
        ActionStep(
            ordem=2,
            canal="Protocolo de Recurso / Ouvidoria",
            acao="Enviar recurso no prazo do edital e salvar o número de protocolo.",
        ),
    ]

    return AcessibilidadeProvasResult(
        exame=inp.exame,
        recursos_garantidos=recursos,
        checklist_documental_anonimo=checklist,
        texto_recurso_administrativo=recurso,
        alertas=alertas,
        citacoes_legais=citacoes,
        passos=passos,
        aviso_legal=AVISO_LEGAL,
    )
