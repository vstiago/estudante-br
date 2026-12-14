"""Classificador da Nova Lei de Cotas (Lei nº 14.723/2023), cascata e checklist de matrícula."""

from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from estudante_br.core.citations import (
    AVISO_LEGAL_ACESSO,
    ActionStep,
    LegalCitation,
)
from estudante_br.core.money import format_brl, quantize_brl
from estudante_br.core.params import (
    load_cotas_checklists,
    load_params,
    teto_em_sm,
)
from estudante_br.core.zero_pii import StrictZeroPIIModel


class CotasInput(StrictZeroPIIModel):
    """Entrada anônima para classificação na Lei de Cotas (Lei nº 12.711/2012 e 14.723/2023)."""

    escola_publica_integral: bool = Field(
        description="Cursou integralmente o Ensino Médio em escola pública brasileira."
    )
    escola_comunitaria_campo_conveniada: bool = Field(
        default=False,
        description=(
            "Cursou integralmente o Ensino Médio em escola comunitária de educação do campo "
            "conveniada com o poder público (Lei nº 14.723/2023)."
        ),
    )
    certificacao_encceja_enem: bool = Field(
        default=False,
        description="Concluiu o Ensino Médio via ENCCEJA, exame estadual ou ENEM.",
    )
    idade: int | None = Field(
        default=None,
        ge=10,
        le=120,
        description="Idade na certificação (>= 18 anos para ENCCEJA/ENEM).",
    )
    cursou_escola_privada: bool = Field(
        default=False,
        description="Cursou qualquer parte do Ensino Médio em escola privada (mesmo bolsista).",
    )
    renda_familiar_bruta_mensal: Decimal = Field(
        ge=Decimal("0"),
        description="Soma dos rendimentos brutos mensais da família (média últimos 3 meses).",
    )
    pessoas_familia: int = Field(
        ge=1,
        le=50,
        description="Total de pessoas no núcleo familiar (estudante + moradores mantenedores).",
    )
    autodeclarado_ppi: Literal["nenhum", "preto", "pardo", "indigena"] = Field(
        default="nenhum",
        description="Autodeclaração étnico-racial para cotas PPI.",
    )
    quilombola: bool = Field(
        default=False,
        description="Candidato pertencente a comunidade quilombola.",
    )
    pcd: bool = Field(
        default=False,
        description="Pessoa com Deficiência (PcD) nos termos da LBI (Lei nº 13.146/2015).",
    )
    mora_em_republica_ou_pensao: bool = Field(
        default=False,
        description="Mora provisoriamente fora de casa (república, pensão ou moradia estudantil).",
    )
    possui_cadunico_atualizado: bool = Field(
        default=False,
        description="Família possui inscrição ativa e atualizada no CadÚnico (<= 24 meses).",
    )
    competencia: str = Field(
        default="2026-12",
        description="Competência normativa de referência (YYYY-MM).",
    )


class ChecklistGrupo(BaseModel):
    """Grupo de documentos necessários para conferência na matrícula."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    categoria: str
    itens: list[str]
    observacao: str


class CotasResult(BaseModel):
    """Resultado determinístico da classificação na Nova Lei de Cotas e checklist."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    parametros_provisorios: bool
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


def classificar_cotas_sisu(entrada: CotasInput) -> CotasResult:
    """Classifica modalidades elegíveis da Lei de Cotas, cascata e documentos de matrícula."""
    params = load_params(entrada.competencia)
    checklists_data = load_cotas_checklists()

    renda_per_capita = quantize_brl(
        entrada.renda_familiar_bruta_mensal / Decimal(entrada.pessoas_familia)
    )
    teto_baixa_renda = teto_em_sm(params, params.cotas.teto_baixa_renda_sm)
    atende_baixa_renda = renda_per_capita <= teto_baixa_renda

    alertas: list[str] = []
    if params.meta.provisional and params.meta.nota_provisoria:
        alertas.append(
            f"Parâmetros provisórios ({entrada.competencia}): {params.meta.nota_provisoria}"
        )

    idade_certificacao_ok = (
        entrada.idade is None
        or entrada.idade >= params.cotas.idade_minima_certificacao_enem_encceja
    )
    if entrada.certificacao_encceja_enem and not idade_certificacao_ok:
        alertas.append(
            "Certificação via ENCCEJA/ENEM exige idade mínima de 18 anos completos na data do "
            "exame (Portaria MEC nº 704/2025, art. 5º, § 1º-A e LDB art. 38, II)."
        )

    atende_criterio_escola = not entrada.cursou_escola_privada and (
        entrada.escola_publica_integral
        or entrada.escola_comunitaria_campo_conveniada
        or (entrada.certificacao_encceja_enem and idade_certificacao_ok)
    )

    if entrada.cursou_escola_privada and (
        entrada.escola_publica_integral
        or entrada.escola_comunitaria_campo_conveniada
        or entrada.certificacao_encceja_enem
    ):
        alertas.append(
            "Qualquer período cursado em escola privada (mesmo com bolsa de 100%) impede o uso "
            "das cotas federais da Lei nº 12.711/2012. Atenção: no ProUni e no PNAES a regra de "
            "bolsista integral em privada é diferente."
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
            "Com base nos dados declarados, a concorrência ocorre em Ampla Concorrência (AC), "
            "pois não foi preenchido o requisito de integralidade em escola pública/comunitária do "
            "campo conveniada sem passagem por rede privada."
        )
    else:
        ordem_remanejamento = list(
            checklists_data.remanejamento.get(modalidade_mais_especifica, [])
        )
        explicacao_cascata = (
            "Pela Nova Lei de Cotas (Lei nº 14.723/2023) e art. 20 da Portaria Normativa MEC nº "
            "21/2012, todos os candidatos concorrem PRIMEIRO na Ampla Concorrência (AC). Somente "
            "se não alcançarem nota para AC disputam, em cascata, as reservas independentes de "
            "renda (LI_*) e de baixa renda <= 1 SM (LB_*) até sua cota mais específica ("
            f"{modalidade_mais_especifica}), na ordem: {' -> '.join(modalidades_em_cascata)}."
        )

    if atende_criterio_escola and atende_baixa_renda and not entrada.possui_cadunico_atualizado:
        alertas.append(
            "Para as cotas LB_* (<= 1 SM), manter o CadÚnico atualizado no CRAS agiliza a "
            "comprovação socioeconômica em muitas IFES (verifique se o edital exige holerites ou "
            "extratos complementares)."
        )

    if is_ppi and entrada.pcd:
        alertas.append(
            "Você atende tanto ao critério PPI quanto a PcD: o SISU prioriza a disputa sequencial "
            "em todas as modalidades elegíveis e algumas IES têm ações afirmativas combinadas."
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
        if entrada.escola_publica_integral:
            _add_grupo("escolaridade")
        if entrada.escola_comunitaria_campo_conveniada:
            _add_grupo("escolaridade_campo")
        if entrada.certificacao_encceja_enem and idade_certificacao_ok:
            _add_grupo("escolaridade_encceja")

        if atende_baixa_renda:
            if entrada.possui_cadunico_atualizado:
                _add_grupo("renda_cadunico")
            _add_grupo("renda_geral")
            if entrada.mora_em_republica_ou_pensao:
                _add_grupo("renda_republica")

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
            dispositivo="arts. 1º a 5º",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14723.htm",
            resumo=(
                "Define as 9 modalidades federais (AC, LI_*, LB_*), teto de 1 SM per capita para "
                "baixa renda, inclusão de quilombolas e escolas comunitárias do campo conveniadas, "
                "e concorrência prévia em Ampla Concorrência."
            ),
        ),
        LegalCitation(
            norma="Decreto nº 11.781/2023",
            dispositivo="arts. 1º e 2º (altera Decreto nº 7.824/2012)",
            url_oficial="https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/decreto/d11781.htm",
            resumo=(
                "Regulamenta a metodologia de reserva de vagas e apuração de renda per capita."
            ),
        ),
        LegalCitation(
            norma="Portaria Normativa MEC nº 21/2012 (redação Portaria MEC nº 704/2025)",
            dispositivo="arts. 15, 20, 20-A e Anexo",
            url_oficial="https://mecnormas.mec.gov.br/pesquisa/detalhar/7067",
            resumo=(
                "Define a ordem de classificação em cascata no SISU, certificação ENEM/ENCCEJA "
                "(18+) e a matriz 8x7 de remanejamento de vagas ociosas."
            ),
        ),
    ]
    if atende_baixa_renda and atende_criterio_escola:
        citacoes.append(
            LegalCitation(
                norma=f"Parâmetro de Salário Mínimo ({entrada.competencia})",
                dispositivo=params.meta.base_legal_sm,
                resumo=(
                    "Teto de 1 salário mínimo per capita vigente na competência: "
                    f"{format_brl(teto_baixa_renda)} "
                    f"(renda declarada: {format_brl(renda_per_capita)})."
                ),
            )
        )

    passos = [
        ActionStep(
            ordem=1,
            canal="Portal Único de Acesso (SISU)",
            acao=(
                "Preencher o questionário socioeconômico no SISU exatamente conforme sua realidade "
                "documental; o sistema aplicará a cascata automaticamente a partir de AC."
            ),
            url_oficial="https://acessounico.mec.gov.br/sisu",
        ),
        ActionStep(
            ordem=2,
            canal="Instituição de Ensino Superior (Edital de Matrícula)",
            acao=(
                "Separar com antecedência o histórico escolar integral e os comprovantes de renda, "
                "banca de heteroidentificação, laudo PcD ou certidão quilombola/indígena."
            ),
            documentos_sugeridos=(
                checklist[0].itens if checklist else ["Documento oficial com foto e CPF"]
            ),
        ),
    ]

    return CotasResult(
        competencia=entrada.competencia,
        parametros_provisorios=params.meta.provisional,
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
        aviso_legal=AVISO_LEGAL_ACESSO,
    )


__all__ = [
    "ChecklistGrupo",
    "CotasInput",
    "CotasResult",
    "classificar_cotas_sisu",
]
