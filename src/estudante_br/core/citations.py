"""Modelos estruturados de citações legais, prazos, passos acionáveis e cross-links."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

AVISO_LEGAL = (
    "Resultado informativo baseado exclusivamente na legislação educacional, trabalhista e "
    "assistencial vigente e nos dados anônimos declarados. Não substitui editais oficiais das "
    "instituições de ensino (IES), Termo de Adesão do MEC, análise da CPSA/CRAS, fiscalização "
    "do MTE ou Defensoria Pública, nem constitui parecer jurídico."
)

AVISO_LEGAL_ACESSO = (
    "Resultado informativo baseado exclusivamente nas normas federais do SISU, Lei de Cotas, "
    "ProUni, FIES e Pé-de-Meia Licenciaturas aplicáveis aos dados anônimos declarados. "
    "Regras de bônus regional e exigências documentais podem variar por edital da IES ou decisão "
    "judicial; confirme sempre no Portal Acesso Único e no edital oficial da instituição."
)

AVISO_LEGAL_ENEM_PROPRIO = (
    "Resultado informativo baseado exclusivamente nos editais próprios de cada instituição/banca "
    "(FUVEST, COMVEST, VUNESP, Cebraspe, CEPS e DSEA), independentes do SISU e do Portal Acesso "
    "Único, aplicados aos dados anônimos declarados. Prazos, taxas, pesos, pisos mínimos e regras "
    "de reserva de vagas estão sujeitos a retificação anual; confirme sempre no edital oficial "
    "vigente de cada instituição."
)

AVISO_LEGAL_TRABALHO = (
    "Resultado informativo baseado exclusivamente na Lei do Estágio (Lei nº 11.788/2008), CLT "
    "(arts. 428-433), Lei nº 10.097/2000, Lei nº 14.914/2024 (PNAES), Lei nº 12.933/2013 e "
    "normativos de bolsas CNPq/CAPES aplicáveis aos dados anônimos declarados. Convenções "
    "coletivas (CCT/ACT), editais locais ou pareceres do CRAS/MTE podem trazer condições mais "
    "benéficas ou específicas; não substitui orientação sindical ou jurídica."
)

AVISO_LEGAL_TECNICO_EJA = (
    "Resultado informativo baseado exclusivamente na legislação educacional federal "
    "(LDB, Lei nº 12.711/2012, Lei nº 14.723/2023, Portarias INEP nº 7/2026 e nº 15/2026, "
    "Programa Partiu IF) e normas estaduais de referência (Decreto SP nº 49.602/2005 e "
    "Lei SP nº 18.167/2025) aplicadas aos dados anônimos declarados. Regras operacionais, "
    "calendários, bancas e documentação variam por edital da instituição certificadora ou "
    "escola técnica; confirme sempre no edital oficial."
)

AVISO_LEGAL_BASICA = (
    "Resultado informativo baseado exclusivamente na legislação educacional e consumerista federal "
    "(LDB Lei nº 9.394/1996, Lei nº 14.945/2024, Lei nº 14.818/2024, Decreto-Lei nº 1.044/1969, "
    "Lei nº 6.202/1975, Lei nº 13.796/2019, Res. CNE/CEB nº 2/2018, ECA, LBI Lei nº 13.146/2015, "
    "Lei nº 15.100/2025, Lei nº 12.886/2013, Lei nº 9.870/1999 e CDC) aplicada aos dados "
    "anônimos declarados. Normas estaduais/municipais, regimentos escolares ou contratos podem "
    "prever condições adicionais; não substitui atendimento da secretaria de educação, "
    "Conselho Tutelar, Procon ou Defensoria Pública."
)

AVISO_LEGAL_CATALOGOS = (
    "Consulta informativa sobre snapshots compilados de dados abertos oficiais do INEP/MEC "
    "(Censo Escolar da Educação Básica 2024, Suplemento de Cursos Técnicos, IDEB 2025 e CNCT). "
    "Ofertas de cursos, turnos, disponibilidade de vagas, sala de AEE e documentação devem ser "
    "confirmadas diretamente na instituição de ensino ou secretaria de educação."
)

AVISO_LEGAL_ESTUDO = (
    "Módulo estático, determinístico, Zero-AI e Zero-PII baseado na Grade Específica do INEP "
    "(Cartilha do Participante do ENEM), algoritmo SM-2 e auditoria LDA (Lei nº 9.610/1998). "
    "O linter estrutural opcional opera apenas em memória RAM sem persistir rascunhos e não "
    "avalia profundidade argumentativa, pertinência temática nem desvios sutis de norma culta."
)


class LegalCitation(BaseModel):
    """Citação normativa estruturada a fonte oficial primária."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    norma: str = Field(min_length=1, description="Identificação oficial da norma ou lei.")
    dispositivo: str = Field(
        min_length=1,
        description="Artigo, parágrafo, inciso, resolução ou anexo específico.",
    )
    url_oficial: str | None = Field(
        default=None,
        description="URL oficial (Planalto, MEC Normas, DOU, CAPES, CNPq ou Gov.br).",
    )
    resumo: str | None = Field(
        default=None,
        description="Síntese objetiva do comando normativo aplicável.",
    )


class StatutoryDeadline(BaseModel):
    """Prazo legal ou regulatório determinístico para exercício de direito ou obrigação."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    descricao: str = Field(min_length=1, description="Descrição do prazo aplicável.")
    prazo_quantidade: int = Field(ge=0, description="Quantidade numérica na unidade legal.")
    unidade: Literal["horas", "dias_corridos", "dias_uteis", "meses", "anos"]
    data_limite: date | None = Field(
        default=None,
        description="Data-limite calculada quando houver data de referência.",
    )
    base_legal: str = Field(min_length=1, description="Base legal ou regulatória do prazo.")


class ActionStep(BaseModel):
    """Passo prático e acionável em canal oficial ou instituição de ensino."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ordem: int = Field(ge=1, description="Ordem sequencial recomendada da etapa.")
    canal: str = Field(min_length=1, description="Canal oficial ou instituição responsável.")
    acao: str = Field(min_length=1, description="Ação objetiva a realizar nessa etapa.")
    documentos_sugeridos: list[str] = Field(
        default_factory=list,
        description="Documentos ou comprovantes habitualmente solicitados.",
    )
    url_oficial: str | None = Field(
        default=None,
        description="Link oficial do portal ou atendimento.",
    )


class CrossLink(BaseModel):
    """Referência cruzada para outro projeto do Ecossistema Aberto BR."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    projeto: str = Field(min_length=1, description="Repositório/projeto irmão (ex.: direitos-br).")
    ferramenta: str = Field(min_length=1, description="Módulo ou calculadora complementar.")
    descricao: str = Field(min_length=1, description="Quando utilizar a ferramenta irmã.")
    url: str = Field(min_length=1, description="URL oficial da ferramenta no ecossistema.")


__all__ = [
    "AVISO_LEGAL",
    "AVISO_LEGAL_ACESSO",
    "AVISO_LEGAL_BASICA",
    "AVISO_LEGAL_CATALOGOS",
    "AVISO_LEGAL_ENEM_PROPRIO",
    "AVISO_LEGAL_ESTUDO",
    "AVISO_LEGAL_TECNICO_EJA",
    "AVISO_LEGAL_TRABALHO",
    "ActionStep",
    "CrossLink",
    "LegalCitation",
    "StatutoryDeadline",
]
