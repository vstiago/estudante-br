"""Auditor offline zero-PII de lista de material escolar (Lei nº 12.886/2013 e CDC)."""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from estudante_br.core.citations import AVISO_LEGAL_BASICA, ActionStep, LegalCitation
from estudante_br.core.params import load_material_escolar_regras
from estudante_br.core.zero_pii import StrictZeroPIIModel

EtapaMaterial = Literal["creche", "pre_escola", "fundamental", "medio"]
StatusItemMaterial = Literal["proibido", "alerta", "permitido"]

_BULLET_RE = re.compile(r"^\s*(?:[-*•]+|\d{1,3}[.)]\s+)")
_SPLIT_RE = re.compile(r"[\r\n;]+")
_LEAD_QTY_RE = re.compile(r"^\s*(\d+)\b")
_PKG_QTY_RE = re.compile(r"(\d+)\s*(?:resmas?|pacotes?|pcts?|caixas?|cxs?)\b")
_UNIT_QTY_RE = re.compile(r"(\d+)\s*(?:folhas?|unidades?|uns?|tubos?)\b")

_SAFE_ALLOWLIST_PREFIXES: tuple[str, ...] = (
    "giz de cera",
    "pincel escolar",
    "pincel artistico",
    "pincel chato",
    "marca-texto",
    "marca texto",
)


class MaterialEscolarInput(StrictZeroPIIModel):
    """Entrada anônima para auditoria offline de lista de material escolar."""

    itens_texto: str | None = Field(
        default=None,
        description=(
            "Lista colada em texto (um item por linha ou separado por ';'), sem dados pessoais."
        ),
    )
    itens: list[str] = Field(
        default_factory=list,
        description="Lista estruturada de descrições de materiais.",
    )
    etapa: EtapaMaterial = Field(
        default="fundamental",
        description="Etapa de ensino (ex.: 'creche' admite fraldas e lenços pessoais).",
    )
    competencia: str = Field(default="2026-12", description="Competência TOML.")

    @model_validator(mode="after")
    def _exige_ao_menos_um_item(self) -> MaterialEscolarInput:
        linhas = _extrair_linhas(self.itens_texto, self.itens)
        if not linhas:
            raise ValueError(
                "Informe ao menos um item em 'itens_texto' ou 'itens' para auditar a lista."
            )
        return self


class ItemMaterialAuditado(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    item_original: str
    item_normalizado: str
    status: StatusItemMaterial
    codigo_regra: str
    categoria: str
    motivo: str
    base_legal: str


class MaterialEscolarResult(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    competencia: str
    etapa: EtapaMaterial
    total_itens_analisados: int
    total_proibidos: int
    total_alertas: int
    total_permitidos: int
    possui_irregularidades: bool
    itens_auditados: list[ItemMaterialAuditado]
    modelo_solicitacao_anonima: str | None
    alertas: list[str]
    citacoes_legais: list[LegalCitation]
    passos: list[ActionStep]
    aviso_legal: str


def _norm_lower(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto)
    sem_acentos = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", sem_acentos.strip().lower())


def _extrair_linhas(itens_texto: str | None, itens: list[str]) -> list[str]:
    brutas: list[str] = []
    if itens_texto:
        brutas.extend(_SPLIT_RE.split(itens_texto))
    brutas.extend(itens)

    limpas: list[str] = []
    for raw in brutas:
        stripped = _BULLET_RE.sub("", str(raw)).strip()
        if stripped:
            limpas.append(stripped)
    return limpas


def _term_matches(norm_line: str, term: str) -> bool:
    t = _norm_lower(term)
    if not t:
        return False
    # Aceita plural simples com 's' ou 'es' no termo alvo, respeitando fronteiras alfanumericas.
    pattern = re.compile(rf"(?:^|[^a-z0-9]){re.escape(t)}(?:e?s)?(?=$|[^a-z0-9])")
    return pattern.search(norm_line) is not None


def _strip_safe_allowlist(norm_line: str) -> str:
    masked = norm_line
    for safe in _SAFE_ALLOWLIST_PREFIXES:
        masked = re.sub(
            rf"(?:^|[^a-z0-9]){re.escape(safe)}(?:s)?(?=$|[^a-z0-9])",
            " ",
            masked,
        )
    return re.sub(r"\s+", " ", masked).strip()


def _extract_quantities(norm_line: str) -> tuple[int, int]:
    lead_m = _LEAD_QTY_RE.search(norm_line)
    lead_qty = int(lead_m.group(1)) if lead_m else 1

    pkg_m = _PKG_QTY_RE.search(norm_line)
    pkg_mentions = bool(re.search(r"\b(?:resmas?|pacotes?|pcts?)\b", norm_line))
    pkg_qty = int(pkg_m.group(1)) if pkg_m else (lead_qty if pkg_mentions else 0)

    unit_m = _UNIT_QTY_RE.search(norm_line)
    unit_qty = int(unit_m.group(1)) if unit_m else lead_qty
    return pkg_qty, unit_qty


def auditar_lista_material(entrada: MaterialEscolarInput) -> MaterialEscolarResult:
    """Audita lista de material escolar offline contra Lei nº 12.886/2013 e CDC."""
    regras = load_material_escolar_regras()
    linhas = _extrair_linhas(entrada.itens_texto, entrada.itens)

    auditados: list[ItemMaterialAuditado] = []
    for raw_line in linhas:
        norm = _norm_lower(raw_line)
        masked = _strip_safe_allowlist(norm)

        achou = False

        # 1. Itens condicionais de creche (fralda / lenco umedecido)
        for cond in regras.itens_condicionais_creche:
            if any(_term_matches(norm, termo) for termo in cond.termos):
                if entrada.etapa == "creche":
                    auditados.append(
                        ItemMaterialAuditado(
                            item_original=raw_line,
                            item_normalizado=norm,
                            status="permitido",
                            codigo_regra=cond.codigo,
                            categoria="higiene_pessoal_creche",
                            motivo=(
                                "Permitido na creche/berçário por ser item de uso individual "
                                "da criança."
                            ),
                            base_legal="Lei nº 12.886/2013",
                        )
                    )
                else:
                    auditados.append(
                        ItemMaterialAuditado(
                            item_original=raw_line,
                            item_normalizado=norm,
                            status="proibido",
                            codigo_regra=cond.codigo,
                            categoria="higiene_coletiva",
                            motivo=cond.motivo_fora_creche,
                            base_legal="Lei nº 12.886/2013 (Lei nº 9.870/1999, art. 1º, § 7º)",
                        )
                    )
                achou = True
                break
        if achou:
            continue

        # 2. Itens proibidos de uso coletivo (usando texto sem falsos positivos do allowlist)
        for proibido in regras.itens_proibidos:
            if any(_term_matches(masked, termo) for termo in proibido.termos):
                auditados.append(
                    ItemMaterialAuditado(
                        item_original=raw_line,
                        item_normalizado=norm,
                        status="proibido",
                        codigo_regra=proibido.codigo,
                        categoria=proibido.categoria,
                        motivo=proibido.motivo,
                        base_legal="Lei nº 12.886/2013 (Lei nº 9.870/1999, art. 1º, § 7º)",
                    )
                )
                achou = True
                break
        if achou:
            continue

        # 3. Padroes abusivos CDC (marca especifica, venda casada ou taxa)
        for abusivo in regras.padroes_abusivos_cdc:
            if any(_term_matches(masked, termo) for termo in abusivo.termos):
                auditados.append(
                    ItemMaterialAuditado(
                        item_original=raw_line,
                        item_normalizado=norm,
                        status="alerta",
                        codigo_regra=abusivo.codigo,
                        categoria=abusivo.tipo,
                        motivo=abusivo.motivo,
                        base_legal="CDC (Lei nº 8.078/1990, arts. 39, I e V, e 51)",
                    )
                )
                achou = True
                break
        if achou:
            continue

        # 4. Limites de quantidade (resmas de sulfite, cola, EVA/cartolina)
        pkg_qty, unit_qty = _extract_quantities(norm)
        for lim in regras.itens_limite_quantidade:
            if any(_term_matches(norm, termo) for termo in lim.termos):
                excedeu_pkg = pkg_qty > lim.limite_pacotes
                excedeu_unit = unit_qty > lim.limite_unidades
                if excedeu_pkg or excedeu_unit:
                    auditados.append(
                        ItemMaterialAuditado(
                            item_original=raw_line,
                            item_normalizado=norm,
                            status="alerta",
                            codigo_regra=f"quantidade_{lim.codigo}",
                            categoria="quantidade_desproporcional",
                            motivo=lim.motivo,
                            base_legal="Lei nº 12.886/2013 e CDC art. 39, V",
                        )
                    )
                    achou = True
                    break
        if achou:
            continue

        # 5. Permitidos explicitos ou uso individual padrao
        cat = "uso_individual"
        for allow in regras.itens_permitidos_explicitos:
            if _term_matches(norm, allow.termo):
                cat = allow.categoria
                break

        auditados.append(
            ItemMaterialAuditado(
                item_original=raw_line,
                item_normalizado=norm,
                status="permitido",
                codigo_regra="uso_individual_ok",
                categoria=cat,
                motivo="Item compatível com uso pedagógico individual do estudante.",
                base_legal="Lei nº 12.886/2013",
            )
        )

    proibidos_list = [i for i in auditados if i.status == "proibido"]
    alertas_list = [i for i in auditados if i.status == "alerta"]
    permitidos_count = sum(1 for i in auditados if i.status == "permitido")
    possui_irreg = bool(proibidos_list or alertas_list)

    modelo: str | None = None
    if possui_irreg:
        linhas_modelo = [
            "Assunto: Solicitação de esclarecimento/adequação de lista de material escolar "
            "(Lei nº 12.886/2013 e CDC)",
            "",
            "À Direção / Coordenação Escolar,",
            "",
            "Solicito revisão e justificativa pedagógica por escrito acerca dos seguintes itens "
            "constantes na lista de material desta etapa:",
        ]
        for item in proibidos_list + alertas_list:
            tag = (
                "Item de uso coletivo (Lei 12.886/2013)"
                if item.status == "proibido"
                else "Alerta CDC"
            )
            linhas_modelo.append(f"- {item.item_original} [{tag}]: {item.motivo}")
        linhas_modelo.extend(
            [
                "",
                "Nos termos do art. 1º, § 7º, da Lei nº 9.870/1999 (incluído pela Lei nº "
                "12.886/2013) e do art. 39, I e V, do CDC, é nula cláusula que transfira custo de "
                "material de uso coletivo, imponha marca específica ou condicione a aquisição à "
                "própria instituição de ensino.",
                "",
                "Atenciosamente,",
                "Responsável / Família - Estudante da etapa/série",
            ]
        )
        modelo = "\n".join(linhas_modelo)

    alertas: list[str] = []
    if proibidos_list:
        alertas.append(
            f"Foram identificados {len(proibidos_list)} item(ns) proibidos de uso coletivo pela "
            "Lei nº 12.886/2013. A escola não pode condicionar a matrícula ou frequência à "
            "entrega desses produtos."
        )
    if alertas_list:
        alertas.append(
            f"Foram identificados {len(alertas_list)} ponto(s) de atenção pelo CDC (exigência de "
            "marca, venda casada/taxa ou volume desproporcional). Solicite o plano de uso "
            "pedagógico individual."
        )

    return MaterialEscolarResult(
        competencia=entrada.competencia,
        etapa=entrada.etapa,
        total_itens_analisados=len(auditados),
        total_proibidos=len(proibidos_list),
        total_alertas=len(alertas_list),
        total_permitidos=permitidos_count,
        possui_irregularidades=possui_irreg,
        itens_auditados=auditados,
        modelo_solicitacao_anonima=modelo,
        alertas=alertas,
        citacoes_legais=[
            LegalCitation(
                norma="Lei nº 12.886/2013 (altera Lei nº 9.870/1999, art. 1º, § 7º)",
                dispositivo="art. 1º, § 7º",
                url_oficial=regras.geral.url_lei,
                resumo=(
                    "Torna nula cláusula contratual que obrigue o fornecimento adicional de "
                    "material escolar de uso coletivo dos estudantes ou da instituição."
                ),
            ),
            LegalCitation(
                norma="Código de Defesa do Consumidor (Lei nº 8.078/1990)",
                dispositivo="arts. 39, I e V, e 51",
                url_oficial=regras.geral.url_cdc,
                resumo=(
                    "Proíbe venda casada, exigência abusiva de marca específica e cobrança de "
                    "vantagem manifestamente excessiva."
                ),
            ),
        ],
        passos=[
            ActionStep(
                ordem=1,
                canal="Secretaria / Coordenação Pedagógica",
                acao=(
                    "Protocolar pedido escrito de retirada dos itens de uso coletivo ou "
                    "apresentação do plano de uso individual."
                ),
            ),
            ActionStep(
                ordem=2,
                canal="Procon Estadual / Municipal ou Consumidor.gov.br",
                acao=(
                    "Se a instituição mantiver a exigência ilegal ou recusar marca equivalente, "
                    "registrar reclamação anexando a lista original."
                ),
                url_oficial="https://www.consumidor.gov.br/",
            ),
        ],
        aviso_legal=AVISO_LEGAL_BASICA,
    )


__all__ = [
    "EtapaMaterial",
    "ItemMaterialAuditado",
    "MaterialEscolarInput",
    "MaterialEscolarResult",
    "StatusItemMaterial",
    "auditar_lista_material",
]
