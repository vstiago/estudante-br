"""Constrói páginas estáticas SEO por ferramenta, valida Zero-CDN/CSP/precache e sitemap.xml."""

from __future__ import annotations

import argparse
import html as html_lib
import json
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Final

from ecobr_kit.audit import (
    WebAuditConfig,
    audit_web_dir,
)
from ecobr_kit.audit import (
    extract_precache_urls as kit_extract_precache_urls,
)
from ecobr_kit.og_cards import OG_HEIGHT, OG_WIDTH, inspect_png_dimensions
from ecobr_kit.site_builder import DataStageMapping, stage_data_files
from ecobr_kit.web_builder import (
    NotFoundLink,
    NotFoundPageConfig,
    SitemapEntry,
    check_balanced_tags,
    find_element_span,
    minify_css,
    minify_html,
    remove_elements_by_id,
    render_404_html,
    rewrite_relative_asset_urls,
    set_element_hidden,
)
from ecobr_kit.web_builder import (
    render_sitemap_xml as kit_render_sitemap_xml,
)

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
BASE_URL: Final[str] = "https://vstiago.github.io/estudante-br"
SITEMAP_LASTMOD: Final[str] = "2026-12-28"
OG_PNG_MAX_BYTES: Final[int] = 120_000


@dataclass(frozen=True, slots=True)
class ToolPageSpec:
    """Metadados SEO, slug, FAQ e texto SSR de cada calculadora para rotas dedicadas."""

    slug: str
    short_title: str
    category: str
    title: str
    description: str
    og_alt: str
    legal_summary: str
    faqs: tuple[tuple[str, str], ...]


TOOL_PAGES: Final[tuple[ToolPageSpec, ...]] = (
    ToolPageSpec(
        slug="sisu",
        short_title="Simulador SISU Multi-ENEM (2024-2026) & e-MEC",
        category="ENEM & Vestibular",
        title="Simulador SISU Multi-ENEM 2027 (2024-2026) — estudante-br",
        description=(
            "Simule gratuitamente e 100% offline sua melhor média ponderada entre ENEM 2024, "
            "2025 e 2026 por curso, turno, UF e cotas (inscrições SISU 2027: 19 a 23/01/2027)."
        ),
        og_alt="Simulador SISU Multi-ENEM 2027, Cortes e Indicadores e-MEC — estudante-br",
        legal_summary=(
            "Editais MEC/SESu nº 86/2026 (adesão IES) e nº 98/2026 (seleção Multi-ENEM 2024-2026), "
            "Portaria MEC nº 21/2012, Nova Lei de Cotas (Lei nº 14.723/2023) e "
            "conceitos INEP/SINAES."
        ),
        faqs=(
            (
                "Quais são as datas do SISU 2027 e onde fazer a inscrição?",
                "Pelo Edital MEC/SESu nº 98/2026, o resultado do ENEM 2026 sai em 18/01/2027, "
                "as inscrições do SISU 2027 vão de 19 a 23/01/2027 (até 23h59, horário de "
                "Brasília) em acessounico.mec.gov.br/sisu com conta Gov.br, a chamada regular "
                "sai em 29/01/2027 e a manifestação na Lista de Espera ocorre de 29/01 a "
                "02/02/2027.",
            ),
            (
                "Como o SISU 2027 escolhe entre as notas do ENEM 2024, 2025 e 2026?",
                "Para cada curso e instituição, o sistema calcula a média ponderada de todas as "
                "edições elegíveis (descartando treineiro e redação zero) e seleciona "
                "automaticamente a maior média.",
            ),
            (
                "Posso simular cursos com pesos, notas mínimas e indicadores e-MEC?",
                "Sim. O catálogo nacional offline traz pesos por área, notas mínimas, cortes "
                "históricos 2024-2025, conceitos ENADE/CPC/IGC e documentos de matrícula por IES.",
            ),
            (
                "Como funciona a Lista de Espera quando marco 1ª e 2ª opção?",
                "Pelas regras do MEC, quem é selecionado na chamada regular em qualquer uma das "
                "duas opções (1ª ou 2ª) fica impedido de participar da Lista de Espera.",
            ),
            (
                "Por que USP, Unicamp, Unesp, UERJ, UnB e UFPA não aparecem no Simulador SISU?",
                "Essas instituições não participam do SISU do MEC e realizam processos próprios "
                "com a nota do ENEM (ENEM-USP/FUVEST, ENEM-Unicamp/COMVEST, Unesp-Enem/VUNESP, "
                "Acesso Enem UnB e PS UFPA). Já o catálogo nacional do SISU reúne 124 "
                "instituições públicas (95 federais e 29 estaduais/distritais/municipais, como "
                "UEL, UEM, UNEB, UEMG, UDESC, UPE e FAMEMA).",
            ),
        ),
    ),
    ToolPageSpec(
        slug="cotas",
        short_title="Nova Lei de Cotas (Lei nº 14.723/2023) & Checklist",
        category="ENEM & Vestibular",
        title="Nova Lei de Cotas (Lei nº 14.723/2023) e Checklist — estudante-br",
        description=(
            "Verifique sua elegibilidade nas 9 modalidades da Lei de Cotas, teto de 1 salário "
            "mínimo per capita, ordem em cascata e checklist documental de matrícula."
        ),
        og_alt="Nova Lei de Cotas (Lei 14.723/2023) e Checklist de Matrícula — estudante-br",
        legal_summary=(
            "Lei nº 14.723/2023 (altera a Lei nº 12.711/2012) e Decreto nº 11.781/2023: "
            "concorrência em cascata iniciando na Ampla Concorrência e teto de 1 SM per capita."
        ),
        faqs=(
            (
                "Qual é o limite de renda das cotas LB_* na Nova Lei de Cotas?",
                "A Lei nº 14.723/2023 reduziu o teto de baixa renda para 1 salário mínimo bruto "
                "per capita familiar (R$ 1.621,00 na tabela 2026-12 e R$ 1.743,00 a partir de "
                "01/01/2027, pelo Decreto nº 13.219/2026).",
            ),
            (
                "O candidato cotista ainda pode perder vaga se tirar nota alta?",
                "Não. Todo candidato concorre primeiro na Ampla Concorrência e só passa às "
                "modalidades de reserva em cascata se não for aprovado na AC.",
            ),
            (
                "Qual é a ordem das modalidades para escola pública + PPI + baixa renda?",
                "A regra começa em AC, segue pelas reservas independentes de renda (LI_EP, "
                "LI_PCD, LI_Q, LI_PPI) e depois pelas reservas até 1 SM "
                "(LB_EP, LB_PCD, LB_Q, LB_PPI).",
            ),
        ),
    ),
    ToolPageSpec(
        slug="fies",
        short_title="Simulador Financeiro FIES / FIES Social & ProUni 50%",
        category="ENEM & Vestibular",
        title="Simulador Financeiro FIES, FIES Social e ProUni 50% — estudante-br",
        description=(
            "Calcule enquadramento no FIES Social ou Regular, tetos semestrais do Compromisso "
            "FIES (Res. 63/2025), coparticipação mensal e parcela travada em 13% da renda."
        ),
        og_alt="Simulador FIES Social, FIES Regular e ProUni 50% — estudante-br",
        legal_summary=(
            "Lei nº 10.260/2001 (Novo FIES), Resolução CG-Fies nº 58/2024 (FIES Social), "
            "Resolução CG-Fies nº 63/2025 (tetos e Compromisso FIES) e Edital MEC/SESu nº "
            "92/2026 (adesão IES 2027/1)."
        ),
        faqs=(
            (
                "Como emitir 2ª via de boleto do FIES na Caixa (sifesweb.caixa.gov.br)?",
                "Para contratos operados pela Caixa, a 2ª via de boleto, aditamentos e "
                "renegociações ficam disponíveis no portal sifesweb.caixa.gov.br ou no "
                "aplicativo FIES Caixa. Contratos antigos ou privados seguem no banco agente "
                "indicado no contrato. No FIES 2027/1, o Edital MEC/SESu nº 92/2026 trata da "
                "adesão das IES; o edital estudantil é esperado para janeiro de 2027.",
            ),
            (
                "Quem tem direito ao FIES Social com até 100% de financiamento?",
                "Estudantes inscritos no CadÚnico com renda familiar mensal bruta per capita de "
                "até 0,5 salário mínimo e nota média no ENEM >= 450 pontos (com redação > 0).",
            ),
            (
                "O que muda com o Compromisso FIES e os tetos semestrais?",
                "A IES aderente não pode cobrar do estudante valor excedente ao teto semestral "
                "financiável (R$ 78 mil em Medicina ou R$ 42.983,70 nos demais cursos).",
            ),
            (
                "Posso combinar bolsa parcial de 50% do ProUni com o FIES?",
                "Sim, respeitado o limite de 50% restante da mensalidade e as regras de renda "
                "e nota mínima vigentes.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="prouni",
        short_title="Simulador ProUni Completo (Leis 11.096 e 14.350)",
        category="ENEM & Vestibular",
        title="Simulador ProUni Completo (100% e 50%) — estudante-br",
        description=(
            "Verifique elegibilidade para bolsa integral (1,5 SM) e parcial (3 SM) do ProUni, "
            "ordem legal de prioridade, cotas PPI/PcD e dispensa de renda para professores."
        ),
        og_alt="Simulador ProUni Completo (Leis 11.096 e 14.350) — estudante-br",
        legal_summary=(
            "Lei nº 11.096/2005, Lei nº 14.350/2022 (6 faixas de prioridade escolar) e Decreto "
            "nº 12.917/2026 (concorrência em cascata AC → cotas PPI/PcD a partir de 2026/2): "
            "consulta de bolsas e cortes históricos multi-semestre (prouni-uf-v1), indicadores "
            "e-MEC/Enamed e Edital MEC/SESu nº 88/2026 (adesão IES 2027/1)."
        ),
        faqs=(
            (
                "Qual a renda máxima para bolsa integral e parcial do ProUni?",
                "Bolsa integral (100%) exige renda familiar bruta per capita de até 1,5 salário "
                "mínimo (R$ 2.614,50 a partir de 01/01/2027 pelo Decreto nº 13.219/2026); bolsa "
                "parcial (50%) admite até 3 salários mínimos per capita (R$ 5.229,00 em 2027).",
            ),
            (
                "O que mudou no ProUni com o Decreto nº 12.917/2026 e a Lei nº 14.350/2022?",
                "A partir do ProUni 2026/2, candidatos cotistas PPI e PcD concorrem primeiro na "
                "Ampla Concorrência (AC) e, se não pré-selecionados, em cascata nas vagas de "
                "cota. A Lei nº 14.350/2022 define 6 faixas de prioridade escolar, mantendo "
                "professores da rede pública na 1ª faixa para licenciatura/pedagogia.",
            ),
            (
                "Como funciona a consulta de bolsas e cortes históricos e o Pé-de-Meia?",
                "Os cortes históricos por UF (prouni-uf-v1) são carregados sob demanda com "
                "verificação SHA-256 pré-descompressão; enquanto aguardam resposta LAI "
                "(Fala.BR/MEC-SESu), nenhum corte é inventado. O selo Pé-de-Meia Licenciaturas "
                "(média simples >= 650) vale apenas para cursos presenciais, nunca "
                "semipresencial ou EaD.",
            ),
            (
                "Qual documentação é exigida para comprovar informações no ProUni 2027/1?",
                "Em geral, a IES solicita RG ou CNH do candidato e do grupo familiar, "
                "comprovante de residência, comprovantes de renda bruta familiar, histórico "
                "escolar ou declaração de bolsista no ensino médio e, se aplicável, vínculo "
                "docente ou documento/laudo PcD. O Edital MEC/SESu nº 88/2026 trata da adesão "
                "das IES; o edital estudantil 2027/1 é esperado para janeiro de 2027.",
            ),
            (
                "Professores da rede pública têm exceção no ProUni?",
                "Sim. Professores efetivos da rede pública em exercício que concorrem a cursos "
                "de licenciatura, normal superior ou pedagogia ficam dispensados do limite de "
                "renda e da vedação por diploma superior.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="seriados",
        short_title="Vestibulares Seriados (PAS, PISM, SSA, Provão SP, PSC)",
        category="ENEM & Vestibular",
        title="Calculadora de Vestibulares Seriados — estudante-br",
        description=(
            "Calcule escore ponderado acumulado e nota mínima necessária nas etapas restantes "
            "do PAS-UnB, PISM-UFJF, SSA-UPE, Provão Paulista e PSC-UFAM."
        ),
        og_alt="Calculadoras de Vestibulares Seriados — estudante-br",
        legal_summary=(
            "Editais oficiais de referência: Cebraspe (PAS-UnB), COPESE (PISM-UFJF), "
            "IAUPE (SSA-UPE), VUNESP/SEE-SP (Provão Paulista) e COMPEC (PSC-UFAM)."
        ),
        faqs=(
            (
                "Como funciona o cálculo da meta nos vestibulares seriados?",
                "A calculadora multiplica cada nota informada pelo peso oficial da etapa e "
                "divide a diferença restante pela soma dos pesos das etapas que faltam.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="olimpiadas",
        short_title="Vagas Olímpicas & Calendário Científico 2027",
        category="ENEM & Vestibular",
        title="Vagas Olímpicas e Calendário de Olimpíadas — estudante-br",
        description=(
            "Consulte universidades públicas que reservam vagas para medalhistas de OBMEP, "
            "OBI, OBF, OBM, ONHB, OBA, OBQ e OBB e confira datas das fases 2027."
        ),
        og_alt="Vagas Olímpicas e Calendário Científico 2027 — estudante-br",
        legal_summary=(
            "Editais públicos de ingresso por competições científicas: USP/FUVEST, "
            "Unicamp/COMVEST, Unesp/VUNESP, UNIFEI, UFMS e UFABC."
        ),
        faqs=(
            (
                "Quais medalhas costumam valer para vagas olímpicas?",
                "A maioria dos editais aceita ouro, prata e bronze em olimpíadas nacionais; "
                "algumas instituições (como Unicamp e UNIFEI) também pontuam menção honrosa.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="bolsas",
        short_title="PNAES (Lei nº 14.914/2024) & Acúmulo de Bolsas",
        category="Ensino Superior & Pós",
        title="PNAES (Lei nº 14.914/2024) e Acúmulo de Bolsas — estudante-br",
        description=(
            "Consulte elegibilidade ao PAE e Bolsa Permanência (PBP), compatibilidade entre "
            "PIBIC, PIBID, Pé-de-Meia Licenciaturas, estágio, CLT e impacto no CadÚnico."
        ),
        og_alt="PNAES (Lei 14.914/2024) e Matriz de Acúmulo de Bolsas — estudante-br",
        legal_summary=(
            "Lei nº 14.914/2024 (PNAES estatutário), Portaria MEC nº 389/2013 (PBP) e regras "
            "CAPES/CNPq de acúmulo com trabalho e CadÚnico/Bolsa Família."
        ),
        faqs=(
            (
                "Quem tem prioridade no Programa de Assistência Estudantil (PAE)?",
                "Estudantes de graduação presencial das IFES oriundos da rede pública ou com "
                "renda familiar per capita de até 1 salário mínimo "
                "(prioridade absoluta até 0,5 SM).",
            ),
            (
                "Bolsa acadêmica ou estágio faz perder o Bolsa Família imediatamente?",
                "Auxílios estritamente assistenciais costumam ser excluídos ou avaliados caso a "
                "caso, enquanto remuneração salarial/bolsa-trabalho entra na renda per capita e "
                "pode acionar a Regra de Proteção do Bolsa Família.",
            ),
            (
                "Bolsistas PIBIC ou CAPES podem acumular estágio ou CLT?",
                "Depende da portaria da agência e da anuência da instituição/orientador; a "
                "ferramenta mostra a matriz oficial par a par antes da assinatura do termo.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="enem-proprio",
        short_title="ENEM fora do SISU (USP, Unicamp, Unesp e guias)",
        category="ENEM & Vestibular",
        title="ENEM fora do SISU: USP, Unicamp e Unesp — estudante-br",
        description=(
            "Simule sua nota ponderada no ENEM-USP (FUVEST), Enem-Unicamp (COMVEST) e "
            "Unesp-Enem (VUNESP) com prazos, taxas, modalidades e guias UnB, UFPA e UERJ."
        ),
        og_alt="Simulador ENEM fora do SISU (ENEM-USP, Enem-Unicamp e Unesp-Enem) — estudante-br",
        legal_summary=(
            "Editais próprios do ciclo 2027 independentes do SISU: FUVEST (ENEM-USP 2027), "
            "COMVEST (Enem-Unicamp 2027), VUNESP (Unesp-Enem 2027), Cebraspe (Acesso Enem UnB), "
            "CEPS (PS UFPA) e DSEA (UERJ)."
        ),
        faqs=(
            (
                "Por que ENEM-USP, Enem-Unicamp e Unesp-Enem não aparecem no SISU?",
                "Essas universidades públicas estaduais paulistas mantêm editais, taxas e "
                "calendários próprios independentes do Portal Acesso Único do MEC. As inscrições "
                "costumam encerrar antes da abertura do SISU 2027.",
            ),
            (
                "Quem pode participar do Enem-Unicamp (COMVEST)?",
                "O Enem-Unicamp é exclusivo para candidatos de modalidades afirmativas (escola "
                "pública integral, PPI, PcD ou pessoas trans) e não admite ampla concorrência. "
                "A redação do ENEM também passa por padronização estatística (NR = 500 + "
                "(N - M)*100/DP) pela banca.",
            ),
            (
                "Como funciona a melhor edição no Unesp-Enem (VUNESP)?",
                "O Unesp-Enem aceita as edições de ENEM 2025 e 2026 e aproveita automaticamente "
                "a maior nota final ponderada entre as edições válidas (não eliminadas), desde "
                "que não haja nota zero em nenhuma prova objetiva ou na redação e a média "
                "simples sem pesos seja de pelo menos 400 pontos.",
            ),
            (
                "Este simulador informa notas de corte para USP, Unicamp ou Unesp?",
                "Não. O catálogo offline não inventa notas de corte históricas para evitar "
                "decisões equivocadas; ele aplica apenas pesos, mínimos confirmados, regras de "
                "modalidade, prazos e taxas oficiais sujeitas a retificação no edital vigente.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="cr-ira",
        short_title="CR / IRA / CRA, Escalas & Jubilamento",
        category="Ensino Superior & Pós",
        title="Calculadora de CR/IRA, Escalas e Jubilamento — estudante-br",
        description=(
            "Converta notas entre 0-10, 0-100, menções UnB, conceitos A-F e GPA 4.0, "
            "calcule a média necessária nos próximos créditos e cheque o risco de jubilamento."
        ),
        og_alt="Calculadora de CR/IRA/CRA e Risco de Jubilamento — estudante-br",
        legal_summary=(
            "LDB (Lei nº 9.394/1996, arts. 47 e 53): autonomia didática e integralização."
        ),
        faqs=(
            (
                "Como calcular a média necessária para subir meu CR?",
                "A ferramenta multiplica a meta pelos créditos totais (atuais + próximos), "
                "subtrai a pontuação acumulada e divide pelos próximos créditos.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="extensao-acc",
        short_title="Extensão (10%) & Horas Complementares (ACC)",
        category="Ensino Superior & Pós",
        title="Controle de Extensão (10%) e Horas Complementares (ACC) — estudante-br",
        description=(
            "Calcule a meta obrigatória de 10% de extensão (Res. CNE/CES nº 7/2018) e valide "
            "tetos por categoria de horas complementares (ACC) antes da colação de grau."
        ),
        og_alt="Extensão 10% e Controle de ACC — estudante-br",
        legal_summary="Resolução CNE/CES nº 7/2018: mínimo de 10% da carga horária em extensão.",
        faqs=(
            (
                "O que acontece se eu ultrapassar o teto de uma categoria de ACC?",
                "As horas acima do teto definido no PPC são descartadas e não abatem a meta "
                "total exigida para a colação de grau.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="ies-privada",
        short_title="Escudo do Ensino Superior Privado",
        category="Ensino Superior & Pós",
        title="Escudo de Direitos no Ensino Superior Privado — estudante-br",
        description=(
            "Verifique ilegalidade em retenção de documentos (Lei nº 9.870/1999), taxa de 1ª via "
            "de diploma (Port. MEC nº 1.095/2018), transferência ex officio e reajustes."
        ),
        og_alt="Escudo do Ensino Superior Privado — estudante-br",
        legal_summary=(
            "Lei nº 9.870/1999, Portaria MEC nº 1.095/2018, Lei nº 9.536/1997 (STF ADI 3324) "
            "e Código de Defesa do Consumidor."
        ),
        faqs=(
            (
                "A faculdade pode cobrar taxa para emitir a 1ª via do diploma?",
                "Não. A Portaria Normativa MEC nº 1.095/2018 proíbe cobrança adicional para "
                "expedição e registro da 1ª via do diploma em modelo padrão.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="abnt",
        short_title="Gerador & Validador ABNT (NBR 6023 / 10520:2023)",
        category="Ensino Superior & Pós",
        title="Gerador e Validador ABNT Offline (NBR 10520:2023) — estudante-br",
        description=(
            "Gere referências NBR 6023:2018, valide citações conforme a atualização "
            "NBR 10520:2023 só no seu navegador (não fica salvo) e confira o checklist NBR 14724."
        ),
        og_alt="Gerador e Validador ABNT Offline — estudante-br",
        legal_summary=(
            "ABNT NBR 6023:2018 (referências), NBR 10520:2023 (citações) e NBR 14724 (TCC)."
        ),
        faqs=(
            (
                "O que mudou nas citações com a ABNT NBR 10520:2023?",
                "Os sobrenomes de autores entre parênteses deixaram de exigir caixa alta "
                "obrigatória: usa-se apenas a inicial maiúscula, ex.: (Silva, 2024).",
            ),
        ),
    ),
    ToolPageSpec(
        slug="pos-graduacao",
        short_title="Pós-Graduação: CAPES/CNPq, Lei 14.925 & Sucupira",
        category="Ensino Superior & Pós",
        title="Pós-Graduação, Bolsas CAPES/CNPq e Catálogo Sucupira — estudante-br",
        description=(
            "Consulte regras de acúmulo de bolsas (Portaria CAPES nº 133/2023), prorrogação "
            "parental de 180 dias (Lei nº 14.925/2024) e PPGs da Plataforma Sucupira (3-7)."
        ),
        og_alt="Pós-Graduação: Bolsas CAPES/CNPq e Catálogo Sucupira — estudante-br",
        legal_summary=(
            "Portaria CAPES nº 133/2023, Lei nº 14.925/2024 (180 dias) e dados abertos "
            "da Plataforma Sucupira/CAPES."
        ),
        faqs=(
            (
                "Quem tem direito à prorrogação de 180 dias na pós-graduação?",
                "A Lei nº 14.925/2024 assegura prorrogação mínima de 180 dias para conclusão "
                "e vigência da bolsa em casos de parto, nascimento ou adoção.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="tecnico",
        short_title="Ensino Técnico: IFs, Cotas, Partiu IF & ETEC",
        category="Técnico & EJA",
        title="Ensino Técnico, Institutos Federais, ETEC e Partiu IF — estudante-br",
        description=(
            "Calcule Pontuação Acrescida ETEC-SP (+3%/+10%), cotas da Lei nº 14.723/2023 nos "
            "Institutos Federais, Programa Partiu IF (9º ano) e guia de redes técnicas estaduais."
        ),
        og_alt="Ensino Técnico Federal, Partiu IF e Vestibulinho ETEC — estudante-br",
        legal_summary=(
            "Lei nº 14.723/2023 art. 4º (Técnico Federal), Portaria MEC nº 1.169/2024 (Partiu IF) "
            "e Deliberação CEETEPS/CPS para Pontuação Acrescida na ETEC-SP."
        ),
        faqs=(
            (
                "Como funciona a Pontuação Acrescida no Vestibulinho ETEC?",
                "Candidatos afrodescendentes somam +3% e egressos da rede pública (6º ao 9º ano) "
                "somam +10% sobre a nota objetiva, chegando a fator multiplicador de 1,13.",
            ),
            (
                "As cotas da Lei nº 14.723/2023 valem no Ensino Técnico dos IFs?",
                "Sim, com o mesmo teto de 1 SM per capita e concorrência prioritária em Ampla "
                "Concorrência, exigindo comprovação integral do Ensino Fundamental público.",
            ),
            (
                "Quem recebe a ajuda de custo de R$ 200 no Partiu IF?",
                "Estudantes do 9º ano do Ensino Fundamental em escola pública que ingressam no "
                "cursinho preparatório dos Institutos Federais com frequência mínima de 75%.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="catalogo-tecnico",
        short_title="Catálogo Técnico Público (Rede Federal, ETEC & CNCT)",
        category="Técnico & EJA",
        title="Catálogo Técnico Público, Rede Federal, ETEC e CNCT — estudante-br",
        description=(
            "Busque offline cursos técnicos da Rede Federal (IFs, CEFETs), ETECs e redes "
            "públicas com carga horária CNCT, conselho profissional e demanda ETEC."
        ),
        og_alt="Catálogo Técnico Público Offline, Rede Federal, ETEC e CNCT — estudante-br",
        legal_summary=(
            "Censo Escolar INEP, Plataforma Nilo Peçanha (SETEC/MEC), Catálogo Nacional de "
            "Cursos Técnicos (CNCT 5ª ed.) e histórico de demanda ETEC/CPS."
        ),
        faqs=(
            (
                "O catálogo técnico funciona sem conexão após o primeiro carregamento?",
                "Sim. O snapshot nacional comprimido (~280 KB) fica pré-cacheado pelo Service "
                "Worker para buscas instantâneas por UF, município, rede e eixo CNCT.",
            ),
            (
                "Consigo verificar a carga horária mínima e o conselho profissional do curso?",
                "Sim. Cada curso vinculado ao CNCT 5ª edição exibe horas mínimas (800h/1.000h/"
                "1.200h), ocupações CBO e conselho fiscalizador (CFT, COREN, CREA etc.).",
            ),
            (
                "O catálogo diferencia Técnico Integrado ao Médio, Subsequente e PROEJA?",
                "Sim. Há filtros dedicados para modalidade, turno, dependência administrativa e "
                "histórico de relação candidato/vaga na rede ETEC-SP.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="eja",
        short_title="EJA, ENCCEJA & Certificação ENEM (Portarias INEP 7 e 15/2026)",
        category="Técnico & EJA",
        title="EJA, ENCCEJA e Certificação pelo ENEM — estudante-br",
        description=(
            "Verifique certificação completa ou declaração parcial no ENCCEJA e retorno do ENEM "
            "(Portarias INEP nº 7 e nº 15/2026), rotas EJA/PROEJA e Pé-de-Meia EJA."
        ),
        og_alt="Certificação EJA, ENCCEJA e ENEM (Portaria INEP 7/2026) — estudante-br",
        legal_summary=(
            "LDB arts. 37-38, Portaria INEP nº 7/2026 e nº 15/2026 (certificação ENEM) e regras "
            "oficiais do ENCCEJA Nacional para Fundamental e Médio."
        ),
        faqs=(
            (
                "Quais são as notas mínimas para certificar o Ensino Médio pelo ENEM?",
                "Ter 18 anos completos na data da primeira prova, indicar certificação na "
                "inscrição, alcançar >= 450 pontos em cada área objetiva e >= 500 pontos "
                "na redação.",
            ),
            (
                "Como funciona a Declaração Parcial de Proficiência no ENCCEJA?",
                "Cada área aprovada (>= 100 pontos; e Linguagens exige >= 5,0 na redação) gera "
                "aproveitamento permanente que pode ser somado em edições futuras.",
            ),
            (
                "Quem tem direito ao Pé-de-Meia na modalidade EJA?",
                "Estudantes de 19 a 24 anos matriculados na EJA da rede pública, com CPF, "
                "frequência mínima exigida e família inscrita no CadÚnico.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="frequencia",
        short_title="Frequência Escolar (60%/75%/80%), Afastamentos & Novo EM",
        category="Educação Básica",
        title="Frequência Escolar (60%/75%/80%) e Novo EM — estudante-br",
        description=(
            "Compare os pisos de frequência escolar (60%, 75% LDB e 80% Pé-de-Meia), confira "
            "afastamentos amparados por lei e valide carga horária da Lei nº 14.945/2024."
        ),
        og_alt="Frequência Escolar 60%/75%/80%, Afastamentos e Novo EM — estudante-br",
        legal_summary=(
            "LDB art. 24 e 31, Lei nº 14.818/2024 e Portaria MEC nº 169/2026 (Pé-de-Meia), "
            "Decreto-Lei nº 1.044/1969, Lei nº 6.202/1975 (gestante), Lei nº 13.796/2019 e "
            "Lei nº 14.945/2024."
        ),
        faqs=(
            (
                "Quando cai o bônus de R$ 1.000 do Pé-de-Meia (e a 9ª/10ª parcela)?",
                "Para o ensino médio regular (Portaria MEC nº 169/2026), a 9ª parcela foi "
                "escalonada entre 21 e 28/12/2026, a 10ª parcela vai de 25/01 a 01/02/2027 e o "
                "incentivo-conclusão de R$ 1.000 (+ bônus ENEM de R$ 200) cai de 22/02 a "
                "01/03/2027, com saque liberado para concluintes do 3º ano após o certificado. "
                "A modalidade EJA segue calendário próprio.",
            ),
            (
                "Por que existe zona crítica entre 75% e 79,9% de presença?",
                "Com 75% a escola aprova pela LDB, mas a parcela de R$ 200 do Pé-de-Meia exige "
                "pelo menos 80% de frequência mensal/acumulada.",
            ),
            (
                "Atestado médico ou gestação garantem exercícios domiciliares?",
                "Sim. O Decreto-Lei nº 1.044/1969 (afecções incapacitantes) e a Lei nº 6.202/1975 "
                "(3 meses a partir do 8º mês de gestação) asseguram compensação de ausências.",
            ),
            (
                "Qual é a carga horária mínima de Formação Geral Básica no Novo Ensino Médio?",
                "A Lei nº 14.945/2024 fixa 2.400h de FGB (ou até 2.100h/1.800h no técnico "
                "conforme o catálogo CNCT) somando no mínimo 3.000h totais.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="basica",
        short_title="Corte Etário (31/03), Vaga, Inclusão/AEE & Lei 15.100",
        category="Educação Básica",
        title="Corte Etário, Vaga, Inclusão/AEE e Lei do Celular — estudante-br",
        description=(
            "Consulte corte etário de 31/03 sem dados pessoais, exigibilidade de vaga "
            "(STF Tema 548), direitos de Educação Inclusiva/AEE (ADI 5357) e "
            "exceções da Lei nº 15.100/2025."
        ),
        og_alt="Corte Etário 31/03, Inclusão/AEE (LBI) e Lei do Celular 15.100 — estudante-br",
        legal_summary=(
            "Resolução CNE/CEB nº 2/2018 (corte 31/03), STF Tema 548 (creche/pré-escola), "
            "LBI nº 13.146/2015 + STF ADI 5357 e Lei nº 15.100/2025."
        ),
        faqs=(
            (
                "Preciso informar a data de nascimento completa da criança para ver o "
                "corte etário?",
                "Não. Por privacidade (sem dados pessoais), basta informar mês, ano ou se faz 4 ou "
                "6 anos até 31 de março do ano letivo (Resolução CNE/CEB nº 2/2018).",
            ),
            (
                "A escola privada pode cobrar taxa extra por profissional de apoio ou "
                "exigir laudo?",
                "Não. Pelo STF (ADI 5357) e pela LBI (Lei nº 13.146/2015), é vedada cobrança "
                "adicional, e o atendimento educacional não depende de laudo médico prévio.",
            ),
            (
                "Quais são as exceções da Lei nº 15.100/2025 sobre celulares na escola?",
                "O uso segue permitido para fins estritamente pedagógicos autorizados, condições "
                "de saúde (ex.: monitoramento médico) ou necessidades de acessibilidade e "
                "segurança.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="escolas",
        short_title="Buscador de Escolas Básicas por UF (Censo Escolar + IDEB)",
        category="Educação Básica",
        title="Buscador de Escolas Básicas (Censo Escolar + IDEB) — estudante-br",
        description=(
            "Consulte escolas públicas e privadas por UF com dados oficiais do Censo Escolar, "
            "IDEB, AEE, acessibilidade e equipe psicossocial."
        ),
        og_alt="Buscador Nacional de Escolas Básicas por UF (Censo + IDEB) — estudante-br",
        legal_summary=(
            "Censo Escolar da Educação Básica e IDEB por escola (INEP/MEC) + Lei nº 13.935/2019 "
            "(psicólogos e assistentes sociais nas redes públicas)."
        ),
        faqs=(
            (
                "Por que o buscador de escolas baixa apenas o estado (UF) selecionado?",
                "O Brasil possui mais de 180 mil escolas; baixar por estado evita sobrecarregar "
                "seu celular e verifica automaticamente a integridade dos dados.",
            ),
            (
                "Quais filtros de inclusão e infraestrutura existem na busca escolar?",
                "É possível filtrar por dependência administrativa, oferta de AEE, acessibilidade "
                "física, tempo integral, EJA noturno e presença de equipe psicossocial.",
            ),
            (
                "Posso usar os resultados na solicitação de vaga na secretaria de educação?",
                "Sim. O resumo e o rascunho formal de protocolo permitem solicitar matrícula com "
                "base no código INEP e infraestrutura apurada.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="material-escolar",
        short_title="Auditor de Lista de Material (12.886) & Escola Privada (9.870)",
        category="Educação Básica",
        title="Auditor de Material Escolar e Escola Privada — estudante-br",
        description=(
            "Audite offline listas de material escolar contra itens de uso coletivo e práticas "
            "abusivas do CDC, e consulte direitos em escolas privadas pela Lei nº 9.870/1999."
        ),
        og_alt="Auditor de Material Escolar (Lei 12.886) e Lei 9.870 — estudante-br",
        legal_summary=(
            "Lei nº 12.886/2013 e CDC art. 39 (nulidade de itens coletivos/marca); Lei nº "
            "9.870/1999 arts. 1º e 6º (anuidades, planilha 45 dias e proibição de retenção)."
        ),
        faqs=(
            (
                "A escola pode exigir papel higiênico, produto de limpeza ou marca específica?",
                "Não. A Lei nº 12.886/2013 torna nula cláusula que obrigue fornecimento de "
                "material de uso coletivo da instituição ou compra em local/marca exclusivos.",
            ),
            (
                "A escola particular pode reter boletim ou histórico por inadimplência?",
                "Não. O art. 6º da Lei nº 9.870/1999 proíbe retenção de documentos escolares, "
                "suspensão de provas ou sanções pedagógicas ao aluno.",
            ),
            (
                "O texto da lista colada no auditor sai do meu navegador?",
                "Não. A verificação roda no próprio navegador e remove ou bloqueia "
                "telefones, e-mails, CPFs e nomes antes de gerar minutas ao PROCON.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="estagio",
        short_title="Lei do Estágio (11.788/2008): Jornada, Recesso & Fraude CLT",
        category="Estágio & Direitos",
        title="Lei do Estágio (11.788/2008): Recesso e CLT — estudante-br",
        description=(
            "Calcule limite de jornada (4h/6h/8h), redução de 50% em provas, recesso remunerado "
            "proporcional e checklist de 8 sinais de fraude trabalhista no estágio."
        ),
        og_alt="Lei do Estágio (11.788): Jornada, Recesso e Sinais de Fraude — estudante-br",
        legal_summary=(
            "Lei nº 11.788/2008 arts. 10, 11, 12, 13 e 15 + Lei nº 14.913/2024 (estágio de "
            "estudantes e jornada/recesso)."
        ),
        faqs=(
            (
                "Como calcular o recesso remunerado proporcional no estágio?",
                "A cada 12 meses de estágio são devidos 30 dias de recesso remunerado (quando há "
                "bolsa-auxílio), ou fração proporcional em contratos mais curtos.",
            ),
            (
                "O estagiário tem direito a redução de carga em períodos de prova?",
                "Sim. O art. 10 § 2º da Lei nº 11.788/2008 garante redução de pelo menos metade "
                "da jornada nos dias de avaliação periódica se a IES adotar calendário oficial.",
            ),
            (
                "Quais sinais indicam fraude trabalhista com reconhecimento de vínculo CLT?",
                "Ausência de Termo de Compromisso, falta de supervisão na área, jornada acima do "
                "teto ou substituição direta de funcionário podem gerar vínculo pela CLT "
                "(art. 15).",
            ),
        ),
    ),
    ToolPageSpec(
        slug="aprendiz",
        short_title="Jovem Aprendiz (CLT 428-433): Piso, FGTS 2% & BPC/PBF",
        category="Estágio & Direitos",
        title="Jovem Aprendiz: Salário-Hora, FGTS e BPC — estudante-br",
        description=(
            "Confira salário-hora mínimo nacional, FGTS de 2%, férias escolares e impacto "
            "diferenciado da renda de aprendiz no BPC/LOAS e no Programa Bolsa Família."
        ),
        og_alt="Jovem Aprendiz (CLT arts. 428-433): Piso, FGTS 2% e Benefícios — estudante-br",
        legal_summary=(
            "CLT arts. 428-433 (Lei nº 10.097/2000), Decreto nº 11.479/2023, LOAS art. 20 § 11 "
            "(BPC por até 2 anos) e regulação vigente do Bolsa Família."
        ),
        faqs=(
            (
                "Qual é a diferença entre estágio e Jovem Aprendiz?",
                "O Jovem Aprendiz (14 a 24 anos, sem limite para PcD) tem carteira assinada na CLT "
                "(art. 428), 13º salário, FGTS de 2% e formação teórico-prática vinculada.",
            ),
            (
                "Quem recebe BPC/LOAS perde o benefício ao assinar contrato de aprendiz?",
                "Pessoas com deficiência que recebem BPC podem acumular o salário de aprendizagem "
                "com o benefício por até 2 anos (LOAS art. 20 § 11).",
            ),
            (
                "A renda de Jovem Aprendiz entra no cálculo do Bolsa Família?",
                "Diferente do BPC, a remuneração de aprendizagem compõe o cálculo per capita do "
                "CadÚnico/Bolsa Família, podendo enquadrar a família na Regra de Proteção.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="meia-entrada",
        short_title="Meia-Entrada (CIE/DNE), ID Jovem & Passe Livre por UF",
        category="Estágio & Direitos",
        title="Meia-Entrada (CIE/DNE), ID Jovem e Passe Livre por UF — estudante-br",
        description=(
            "Verifique direito à Carteira de Identificação Estudantil presencial ou EaD, ID Jovem "
            "(CadÚnico e transporte interestadual) e guia estadual/municipal de Passe Livre."
        ),
        og_alt="Meia-Entrada (Lei 12.933), ID Jovem e Passe Livre Estudantil — estudante-br",
        legal_summary=(
            "Lei nº 12.933/2013 + Decreto nº 8.537/2015 (CIE/DNE e 40% dos ingressos) + "
            "Decreto nº 8.537/2015 (ID Jovem CadÚnico até 2 SM)."
        ),
        faqs=(
            (
                "Estudante de curso EaD ou pós-graduação tem direito à meia-entrada?",
                "Sim. Alunos regularmente matriculados na Educação Básica ou Superior, presencial "
                "ou EaD, têm direito à CIE emitida por entidades autorizadas.",
            ),
            (
                "Qual é a diferença entre a Carteira de Estudante (CIE) e a ID Jovem?",
                "A CIE comprova matrícula estudantil; já a ID Jovem exige idade entre 15 e 29 anos "
                "e CadÚnico atualizado com renda familiar até 2 SM, dando também "
                "passagens interestaduais.",
            ),
            (
                "Como funcionam as regras de Passe Livre Estudantil?",
                "O Passe Livre varia por estado e município (SP/BOM/Bilhete Único, DF, RJ, RS, CE "
                "etc.). A ferramenta resume exigências por UF para agilizar o pedido local.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="redacao",
        short_title="Redação ENEM Offline (5 Competências INEP & SISU)",
        category="Estudo & Redação",
        title="Redação ENEM: Grade INEP, Nota Zero e Impacto no SISU — estudante-br",
        description=(
            "Audite gatilhos de Nota Zero (<= 7 linhas), calcule C1 a C5 (5 elementos INEP), "
            "meça o impacto na média do SISU e cheque a estrutura do texto sem usar IA."
        ),
        og_alt="Redação ENEM Offline: Grade INEP C1-C5, Nota Zero e SISU — estudante-br",
        legal_summary=(
            "Grade Específica de Correção da Redação do ENEM (INEP / Cartilha do Participante) "
            "e Edital MEC/SESu nº 98/2026 (eliminação de edição com redação zero no SISU)."
        ),
        faqs=(
            (
                "O auditor de Redação ENEM envia meu rascunho para alguma IA externa?",
                "Não. Toda a autoavaliação funciona 100% offline e sem IA; a conferência "
                "estrutural opcional analisa o texto apenas na memória temporária e nunca o "
                "grava ou exporta.",
            ),
            (
                "Como funciona a pontuação da Competência 5 (Proposta de Intervenção)?",
                "Cada um dos cinco elementos obrigatórios do INEP (Agente, Ação, Meio/Modo, "
                "Efeito/Finalidade e Detalhamento) soma 40 pontos, indo de 0 a 200 pontos.",
            ),
            (
                "Por que tirar Nota Zero na redação impede participar do SISU Multi-ENEM?",
                "Pelo Edital MEC nº 98/2026, edições com nota zero na redação são "
                "automaticamente descartadas no cálculo da melhor média ponderada entre "
                "2024, 2025 e 2026.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="estudo",
        short_title="Simulados Offline, Caderno de Erros & Revisão Inteligente",
        category="Estudo & Redação",
        title="Simulados Offline, Caderno de Erros e Revisão — estudante-br",
        description=(
            "Resolva simulados offline sem cadastro com pacote autoral MIT, crie pacotes por "
            "formulário, planilha ou IA ou importe .estudante-pack.json.gz no navegador."
        ),
        og_alt="Simulados Offline, Caderno de Erros e Revisão — estudante-br",
        legal_summary=(
            "Algoritmo local de revisão espaçada no navegador e especificação "
            ".estudante-pack.json.gz com auditoria de licenças pela Lei nº 9.610/1998 (LDA)."
        ),
        faqs=(
            (
                "Como criar ou encontrar novos pacotes .estudante-pack.json.gz?",
                "Na aba Criar Pacote você pode montar questões no formulário, importar planilha "
                "CSV ou copiar o roteiro para gerar questões inéditas na sua IA e colar o "
                "arquivo gerado; em Pacotes & Backup há links para bancos abertos auditados "
                "(maritaca-ai/enem, Alvorada-bench, BLUEX-v2) e notebook Google Colab 1-clique.",
            ),
            (
                "O repositório distribui questões protegidas por direitos autorais?",
                "Não. O núcleo embute apenas um pacote de calibração de 12 questões autorais "
                "sob licença MIT; provas externas seguem o formato opt-in .estudante-pack.json.gz.",
            ),
            (
                "Como a revisão inteligente organiza meu Caderno de Erros offline?",
                "Questões em que você tiver dificuldade retornam ao Caderno de Erros para "
                "revisão no dia seguinte; acertos ampliam o intervalo de retorno progressivamente.",
            ),
            (
                "Como exportar ou apagar todo o meu histórico de estudo do navegador?",
                "Você pode exportar ou restaurar um backup anônimo a qualquer momento ou limpar "
                "tudo com o botão 'Apagar meus dados locais' no topo da página.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="creche-transporte",
        short_title="Creche (Tema 548 STF), Transporte (PNATE) & Merenda (PNAE)",
        category="Educação Básica",
        title="Creche (Tema 548), Transporte PNATE e PNAE — estudante-br",
        description=(
            "Consulte o direito imediato a vaga em creche e pré-escola (STF Tema 548), "
            "transporte escolar gratuito (LDB/PNATE) e merenda adaptada (PNAE)."
        ),
        og_alt="Creche (Tema 548 STF), Transporte PNATE e Merenda PNAE - estudante-br",
        legal_summary=(
            "STF Tema 548 (RE 1.008.166), LDB art. 4º VIII (PNATE) e Leis nº 11.947/2009 "
            "e nº 12.982/2014 (PNAE / alimentação adaptada)."
        ),
        faqs=(
            (
                "A prefeitura pode negar vaga em creche alegando falta de verba ou fila?",
                "Não. No Tema 548 (RE 1.008.166), o STF fixou que o poder público tem dever "
                "constitucional imediato de assegurar vaga em creche e pré-escola.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="acessibilidade-provas",
        short_title="Acessibilidade em Provas (ENEM, Vestibulares & Concursos)",
        category="Estágio & Direitos",
        title="Atendimento Especializado e Acessibilidade em Provas - estudante-br",
        description=(
            "Verifique recursos de acessibilidade (tempo adicional, Libras, Braille, "
            "lactante, sabatista e nome social), checklist e minuta de recurso offline."
        ),
        og_alt="Acessibilidade em Provas (LBI, Lactante, Sabatista) - estudante-br",
        legal_summary=(
            "LBI (Lei nº 13.146/2015), Lei nº 13.872/2019 (lactantes), "
            "Lei nº 13.796/2019 (guarda religiosa) e Decreto nº 8.727/2016 (nome social)."
        ),
        faqs=(
            (
                "Lactantes têm compensação do tempo de amamentação na prova?",
                "Sim. A Lei nº 13.872/2019 assegura amamentação a cada 2 horas por até "
                "30 minutos com compensação integral do tempo ao final do exame.",
            ),
        ),
    ),
    ToolPageSpec(
        slug="tri-cronograma",
        short_title="Estimador TRI (ENEM) & Cronograma Semanal .ics",
        category="Estudo & Redação",
        title="Estimador TRI por Acertos e Cronograma Semanal .ics - estudante-br",
        description=(
            "Estime faixas históricas TRI (mínima, mediana e máxima) por acertos no ENEM, "
            "calcule média ponderada e exporte seu cronograma semanal com SM-2 em .ics."
        ),
        og_alt="Estimador TRI do ENEM e Cronograma .ics - estudante-br",
        legal_summary=(
            "Faixas históricas interpoladas com base nos Microdados Públicos do ENEM (INEP)."
        ),
        faqs=(
            (
                "Quando sai a nota do ENEM 2026 e como usar a faixa TRI no SISU 2027?",
                "O resultado do ENEM 2026 está previsto para 18 de janeiro de 2027 na Página do "
                "Participante do INEP. Antes da abertura do SISU (19 a 23/01/2027, pelo Edital "
                "MEC/SESu nº 98/2026), use a faixa TRI e os pesos por área para comparar cursos "
                "e organizar revisões semanais exportadas em .ics com revisão espaçada.",
            ),
            (
                "A estimativa TRI garante minha nota exata no ENEM?",
                "Não. A TRI depende da coerência pedagógica e dificuldade dos itens de cada "
                "edição; a ferramenta exibe faixas históricas de referência para planejamento.",
            ),
        ),
    ),
)


def extract_precache_urls(sw_text: str) -> list[str]:
    """Extrai a lista literal PRECACHE_URLS de web/sw.js."""
    urls = kit_extract_precache_urls(sw_text)
    if not urls:
        raise ValueError("PRECACHE_URLS não localizado em web/sw.js.")
    return urls


def render_not_found_html() -> str:
    """Gera página 404 estática offline usando ecobr_kit.web_builder."""
    links = tuple(
        NotFoundLink(label=page.short_title, href=f"/estudante-br/{page.slug}/")
        for page in TOOL_PAGES
    )
    html = render_404_html(
        NotFoundPageConfig(
            app_name="estudante-br",
            home_url="/estudante-br/",
            theme_init_src="/estudante-br/vendor/ecobr/theme-init.js",
            tokens_css_href="/estudante-br/vendor/ecobr/tokens.css",
            site_id="estudante",
            links=links,
        )
    )
    return html.replace(
        '<script src="/estudante-br/vendor/ecobr/theme-init.js"></script>',
        '<script src="/estudante-br/vendor/ecobr/theme-init.js" '
        'data-legacy-theme-key="estudante_br_theme_v1" '
        'data-legacy-font-key="estudante_br_font_scale_v1"></script>',
        1,
    )


def validate_web_integrity(web_dir: Path = WEB_DIR) -> list[str]:
    """Audita integridade offline, CSP estrita, manifest, SEO/OG e ausência de CDNs externos."""
    from ecobr_kit.sync import sync_web_assets

    errors: list[str] = []
    gsc_path = web_dir / "google92b539d17b95fd22.html"
    llms_path = web_dir / "llms.txt"
    llms_full_path = web_dir / "llms-full.txt"

    for required in (gsc_path, llms_path, llms_full_path):
        if not required.exists():
            errors.append(f"Arquivo obrigatório ausente em web/: {required}")
    if errors:
        return errors

    if "google92b539d17b95fd22.html" not in gsc_path.read_text(encoding="utf-8"):
        errors.append("web/google92b539d17b95fd22.html com conteúdo inesperado.")

    audit_issues = audit_web_dir(
        WebAuditConfig(
            web_dir=web_dir,
            cache_prefix="estudante-br-",
            require_csp=True,
            check_manifest=True,
            check_sw=True,
            require_all_js_precached=True,
            forbidden_ui_terms=("Zero-PII", "zero-PII"),
            check_no_target_blank_siblings=True,
        )
    )
    errors.extend(
        f"[{issue.path}] {issue.message}" for issue in audit_issues if issue.level == "error"
    )

    vendor_dir = web_dir / "vendor" / "ecobr"
    if vendor_dir.exists():
        sync_res = sync_web_assets(vendor_dir, profile="core", check=True)
        if not sync_res.ok:
            errors.append(
                f"Assets ecobr-kit em {vendor_dir} desatualizados "
                f"(missing={sync_res.missing}, drifted={sync_res.drifted})."
            )

    og_targets = [
        web_dir / "og-image.png",
        *(web_dir / "og" / f"{page.slug}.png" for page in TOOL_PAGES),
    ]
    for og_path in og_targets:
        if not og_path.exists():
            errors.append(f"Cartão OG ausente: {og_path}")
            continue
        if og_path.stat().st_size > OG_PNG_MAX_BYTES:
            errors.append(
                f"Cartão OG excede {OG_PNG_MAX_BYTES} bytes: {og_path} "
                f"({og_path.stat().st_size} bytes)"
            )
        try:
            dims = inspect_png_dimensions(og_path)
            if dims != (OG_WIDTH, OG_HEIGHT):
                errors.append(
                    f"Cartão OG deve ter {OG_WIDTH}x{OG_HEIGHT} "
                    f"(atual {dims[0]}x{dims[1]}): {og_path}"
                )
        except ValueError as exc:
            errors.append(str(exc))

    return errors


def render_sitemap_xml(pages: tuple[ToolPageSpec, ...] = TOOL_PAGES) -> str:
    """Gera sitemap.xml determinístico com URL raiz + 28 rotas de ferramentas."""
    entries = [
        SitemapEntry(
            loc=f"{BASE_URL}/", lastmod=SITEMAP_LASTMOD, changefreq="monthly", priority="1.0"
        ),
        *(
            SitemapEntry(
                loc=f"{BASE_URL}/{page.slug}/",
                lastmod=SITEMAP_LASTMOD,
                changefreq="monthly",
                priority="0.9",
            )
            for page in pages
        ),
    ]
    return kit_render_sitemap_xml(entries, default_lastmod=SITEMAP_LASTMOD)


def _build_route_jsonld(page: ToolPageSpec, canonical: str) -> str:
    graph = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebApplication",
                "name": page.title,
                "url": canonical,
                "description": page.description,
                "applicationCategory": "EducationalApplication",
                "operatingSystem": "Any",
                "browserRequirements": "Requires JavaScript",
                "inLanguage": "pt-BR",
                "isAccessibleForFree": True,
                "license": "https://opensource.org/licenses/MIT",
                "offers": {
                    "@type": "Offer",
                    "price": "0",
                    "priceCurrency": "BRL",
                },
            },
            {
                "@type": "BreadcrumbList",
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": 1,
                        "name": "Início",
                        "item": f"{BASE_URL}/",
                    },
                    {
                        "@type": "ListItem",
                        "position": 2,
                        "name": page.category,
                        "item": f"{BASE_URL}/#{page.slug}",
                    },
                    {
                        "@type": "ListItem",
                        "position": 3,
                        "name": page.short_title,
                        "item": canonical,
                    },
                ],
            },
            {
                "@type": "FAQPage",
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": question,
                        "acceptedAnswer": {"@type": "Answer", "text": answer},
                    }
                    for question, answer in page.faqs
                ],
            },
        ],
    }
    encoded = json.dumps(graph, indent=6, ensure_ascii=False).replace("</", "<\\/")
    return f'    <script type="application/ld+json">\n{encoded}\n    </script>'


def _render_route_faq_html(page: ToolPageSpec) -> str:
    items = "\n".join(
        [
            '          <details class="details-box">\n'
            f"            <summary>{html_lib.escape(q)}</summary>\n"
            f"            <p>{html_lib.escape(a)}</p>\n"
            "          </details>"
            for q, a in page.faqs
        ]
    )
    return (
        '\n        <section id="route-faq" class="sheet route-faq no-print" '
        'aria-labelledby="route-faq-title">\n'
        f'          <h2 id="route-faq-title">Perguntas frequentes — '
        f"{html_lib.escape(page.short_title)}</h2>\n"
        f'          <p class="sheet-lead">{html_lib.escape(page.legal_summary)}</p>\n'
        f"{items}\n"
        "        </section>\n      "
    )


def render_subpage_html(base_html: str, page: ToolPageSpec) -> str:
    """Gera HTML SSR-ready completo para /<slug>/index.html com OG, JSON-LD e painel aberto."""
    canonical = f"{BASE_URL}/{page.slug}/"
    og_image_url = f"{BASE_URL}/og/{page.slug}.png"
    esc_title = html_lib.escape(page.title)
    esc_desc = html_lib.escape(page.description)
    esc_alt = html_lib.escape(page.og_alt)
    route_jsonld = "\n" + _build_route_jsonld(page, canonical)

    out = base_html
    out = re.sub(
        r"<title>.*?</title>",
        lambda _m: f"<title>{esc_title}</title>",
        out,
        count=1,
        flags=re.DOTALL,
    )
    out = re.sub(
        r'<meta\s+name="description"\s+content="[^"]*"\s*/?>',
        lambda _m: f'<meta name="description" content="{esc_desc}" />',
        out,
        count=1,
        flags=re.DOTALL,
    )
    out = re.sub(
        r'<meta\s+property="og:title"\s+content="[^"]*"\s*/?>',
        lambda _m: f'<meta property="og:title" content="{esc_title}" />',
        out,
        count=1,
        flags=re.DOTALL,
    )
    out = re.sub(
        r'<meta\s+property="og:description"\s+content="[^"]*"\s*/?>',
        lambda _m: f'<meta property="og:description" content="{esc_desc}" />',
        out,
        count=1,
        flags=re.DOTALL,
    )
    out = re.sub(
        r'<meta\s+property="og:url"\s+content="[^"]*"\s*/?>',
        lambda _m: f'<meta property="og:url" content="{canonical}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<meta\s+property="og:image"\s+content="[^"]*"\s*/?>',
        lambda _m: f'<meta property="og:image" content="{og_image_url}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<meta\s+property="og:image:alt"\s+content="[^"]*"\s*/?>',
        lambda _m: f'<meta property="og:image:alt" content="{esc_alt}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<meta\s+name="twitter:title"\s+content="[^"]*"\s*/?>',
        lambda _m: f'<meta name="twitter:title" content="{esc_title}" />',
        out,
        count=1,
        flags=re.DOTALL,
    )
    out = re.sub(
        r'<meta\s+name="twitter:description"\s+content="[^"]*"\s*/?>',
        lambda _m: f'<meta name="twitter:description" content="{esc_desc}" />',
        out,
        count=1,
        flags=re.DOTALL,
    )
    out = re.sub(
        r'<meta\s+name="twitter:image"\s+content="[^"]*"\s*/?>',
        lambda _m: f'<meta name="twitter:image" content="{og_image_url}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<meta\s+name="twitter:image:alt"\s+content="[^"]*"\s*/?>',
        lambda _m: f'<meta name="twitter:image:alt" content="{esc_alt}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<link\s+rel="canonical"\s+href="[^"]*"\s*/?>',
        lambda _m: f'<link rel="canonical" href="{canonical}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'\s*<script\s+type="application/ld\+json">.*?</script>',
        lambda _m: route_jsonld,
        out,
        count=1,
        flags=re.DOTALL,
    )

    # Ajusta referências locais relativas './' e llms para '../' na subpasta /<slug>/
    out = rewrite_relative_asset_urls(
        out,
        prefix="../",
        exact_rel_files=("llms.txt", "llms-full.txt"),
    )

    def _rewrite_body(match: re.Match[str]) -> str:
        attrs = re.sub(r'\s*data-(?:base-path|initial-tab)="[^"]*"', "", match.group(1))
        if 'class="' in attrs:
            attrs = re.sub(r'class="([^"]*)"', r'class="\1 is-tool-mode"', attrs, count=1)
        else:
            attrs = f'{attrs} class="is-tool-mode"'
        return f'<body{attrs} data-initial-tab="{page.slug}" data-base-path="../">'

    out = re.sub(r"<body([^>]*)>", _rewrite_body, out, count=1)
    out = out.replace(
        '<h1 class="brand-title">estudante-br</h1>',
        '<span class="brand-title">estudante-br</span>',
        1,
    )

    # SSR-ready DOM pré-JS: oculta hub inicial, revela barra ativa + painel da rota + noscript/FAQ
    out = set_element_hidden(out, "active-calc-bar", hidden=False, tag="div")
    out = out.replace(
        '<span id="active-calc-breadcrumb" class="active-calc-breadcrumb"></span>',
        (
            '<span id="active-calc-breadcrumb" class="active-calc-breadcrumb">'
            f"{html_lib.escape(page.category)} \u203a {html_lib.escape(page.short_title)}</span>"
        ),
        1,
    )
    out = out.replace(
        f'<option value="{page.slug}">',
        f'<option value="{page.slug}" selected>',
        1,
    )
    out = set_element_hidden(out, "hub-view", hidden=True, tag="section")

    noscript_block = (
        '<noscript id="noscript-overview" class="sheet">\n'
        f"        <h2>{esc_title}</h2>\n"
        f"        <p>{esc_desc}</p>\n"
        f"        <p><strong>Base legal:</strong> {html_lib.escape(page.legal_summary)}</p>\n"
        "        <p>Ative o JavaScript para simular offline no navegador ou volte para "
        '<a href="../">todas as 28 ferramentas</a>.</p>\n'
        "      </noscript>"
    )
    out = re.sub(
        r'<noscript\s+id="noscript-overview"[^>]*>.*?</noscript>',
        lambda _m: noscript_block,
        out,
        count=1,
        flags=re.DOTALL,
    )

    panel_id = f"panel-{page.slug}"
    out = set_element_hidden(out, panel_id, hidden=False, tag="section")
    target_span = find_element_span(out, element_id=panel_id, tag="section")
    if target_span is None:
        raise ValueError(f"Painel SSR não localizado para slug {page.slug!r}")
    panel_inner = out[target_span.start_tag_end : target_span.inner_end]
    promoted_inner, h1_replacements = re.subn(
        r"<h2(\b[^>]*)>(.*?)</h2>",
        r"<h1\1>\2</h1>",
        panel_inner,
        count=1,
        flags=re.DOTALL,
    )
    if h1_replacements != 1:
        raise ValueError(f"Cabeçalho <h2> principal não localizado no painel {panel_id!r}")
    faq_html = _render_route_faq_html(page)
    out = (
        out[: target_span.start_tag_end] + promoted_inner + faq_html + out[target_span.inner_end :]
    )

    inactive_ids = [f"panel-{other.slug}" for other in TOOL_PAGES if other.slug != page.slug]
    out = remove_elements_by_id(out, inactive_ids, tag="section")

    balance_errors = check_balanced_tags(out, ("div", "section", "main"))
    if balance_errors:
        raise ValueError(f"HTML desbalanceado em /{page.slug}/: {'; '.join(balance_errors)}")

    return minify_html(out)


def _copy_escolas_shards(output_dir: Path, escolas_dir: Path) -> None:
    """Copia e valida via SHA-256 todos os shards UF de escolas para output_dir/data/escolas."""
    import hashlib

    man_src = (
        escolas_dir / "escolas-manifest.json"
        if (escolas_dir / "escolas-manifest.json").exists()
        else output_dir / "data" / "escolas-manifest.json"
    )
    manifest = json.loads(man_src.read_text(encoding="utf-8"))
    dest_dir = output_dir / "data" / "escolas"
    dest_dir.mkdir(parents=True, exist_ok=True)
    for uf, entry in sorted(manifest.get("ufs", {}).items()):
        fname = str(entry["filename"])
        src = escolas_dir / fname
        if not src.exists():
            raise FileNotFoundError(f"Shard de escolas ausente para {uf}: {src}")
        raw = src.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != str(entry["sha256"]):
            raise ValueError(
                f"SHA-256 divergente no shard {uf}: esperado={entry['sha256']}, atual={digest}"
            )
        (dest_dir / fname).write_bytes(raw)
    (output_dir / "data" / "escolas-manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    params_out = output_dir / "data" / "params.json"
    if params_out.exists():
        params_obj = json.loads(params_out.read_text(encoding="utf-8"))
        params_obj["escolas_manifest"] = manifest
        params_out.write_text(
            json.dumps(params_obj, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
            encoding="utf-8",
        )


def _copy_prouni_shards(
    output_dir: Path,
    prouni_dir: Path,
    *,
    allow_partial_ufs: bool = False,
) -> None:
    """Valida e copia shards UF ProUni (prouni-uf-v1) para output_dir/data/prouni/."""
    import hashlib

    man_src = prouni_dir / "prouni-manifest.json"
    if not man_src.exists():
        raise FileNotFoundError(f"Manifesto ProUni ausente em --prouni-dir: {man_src}")

    from etl.validate_catalogs import validate_prouni_catalog

    from estudante_br.core.snapshot import (
        MAX_PROUNI_SHARD_BYTES,
        _validate_prouni_simple_filename,
    )

    validate_prouni_catalog(
        man_src,
        prouni_dir=prouni_dir,
        allow_partial_ufs=allow_partial_ufs,
    )
    manifest = json.loads(man_src.read_text(encoding="utf-8"))
    if manifest.get("status") != "awaiting_snapshot":
        dest_dir = output_dir / "data" / "prouni"
        dest_dir.mkdir(parents=True, exist_ok=True)
        for uf, entry in sorted(manifest.get("ufs", {}).items()):
            fname = _validate_prouni_simple_filename(str(entry["filename"]))
            src = prouni_dir / fname
            raw = src.read_bytes()
            if len(raw) >= MAX_PROUNI_SHARD_BYTES:
                raise ValueError(f"Shard ProUni {uf} excede 1 MiB ({len(raw):,} bytes).")
            digest = hashlib.sha256(raw).hexdigest()
            if digest != str(entry["sha256"]):
                raise ValueError(
                    f"SHA-256 divergente no shard ProUni {uf}: "
                    f"esperado={entry['sha256']}, atual={digest}"
                )
            (dest_dir / fname).write_bytes(raw)
    (output_dir / "data" / "prouni-manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def build_site(
    web_dir: Path = WEB_DIR,
    output_dir: Path | None = None,
    *,
    escolas_dir: Path | None = None,
    prouni_dir: Path | None = None,
    prouni_allow_partial_ufs: bool = False,
) -> tuple[int, list[str]]:
    """Valida web/ e, se output_dir for fornecido, compila _site completo com subpáginas."""
    errors = validate_web_integrity(web_dir)
    if errors:
        return 0, errors

    if output_dir is None:
        return len(TOOL_PAGES), []

    if output_dir.exists():
        shutil.rmtree(output_dir)
    shutil.copytree(web_dir, output_dir)

    base_html = (web_dir / "index.html").read_text(encoding="utf-8")
    (output_dir / "index.html").write_text(minify_html(base_html), encoding="utf-8")
    (output_dir / "404.html").write_text(minify_html(render_not_found_html()), encoding="utf-8")

    css_files = [output_dir / "styles.css", *(output_dir / "vendor" / "ecobr").glob("*.css")]
    for css_path in css_files:
        if css_path.is_file():
            css_path.write_text(
                minify_css(css_path.read_text(encoding="utf-8")),
                encoding="utf-8",
            )

    for page in TOOL_PAGES:
        sub_dir = output_dir / page.slug
        sub_dir.mkdir(parents=True, exist_ok=True)
        (sub_dir / "index.html").write_text(
            render_subpage_html(base_html, page),
            encoding="utf-8",
        )
    (output_dir / "sitemap.xml").write_text(render_sitemap_xml(), encoding="utf-8")
    if escolas_dir is not None:
        _copy_escolas_shards(output_dir, escolas_dir)
    if prouni_dir is not None:
        _copy_prouni_shards(output_dir, prouni_dir, allow_partial_ufs=prouni_allow_partial_ufs)
    return len(TOOL_PAGES), []


STAGED_WEB_DATA_FILES: Final[tuple[str, ...]] = (
    "enem-cadernos-2023-2025.json.gz",
    "enem-habilidades.json.gz",
    "enem-itens-2023-2025.json.gz",
    "enem-percentis.json.gz",
    "enem-proprio-catalog.json.gz",
    "enem-proprio-manifest.json",
    "enem-tri-curvas.json.gz",
    "escolas-manifest.json",
    "manifest.json",
    "prouni-manifest.json",
    "sisu-catalog.json.gz",
    "tecnico-catalog.json.gz",
    "tecnico-manifest.json",
)


def stage_web_data(
    *,
    root: Path = ROOT,
    web_data_dir: Path | None = None,
    check: bool = False,
) -> list[Path]:
    """Copia (ou valida) os 13 arquivos canônicos de ``src/estudante_br/data/catalogs/``."""
    src_dir = root / "src" / "estudante_br" / "data" / "catalogs"
    dest_dir = web_data_dir if web_data_dir is not None else root / "web" / "data"
    mappings = [DataStageMapping(src_dir / name, dest_dir / name) for name in STAGED_WEB_DATA_FILES]
    return stage_data_files(mappings, check=check)


def main(argv: list[str] | None = None) -> int:
    """CLI de validação, sincronia de sitemap e build do pacote estático."""
    parser = argparse.ArgumentParser(
        description="Constrói subpáginas estáticas e valida integridade offline da web/."
    )
    parser.add_argument(
        "--stage-data-only",
        action="store_true",
        help=(
            "Apenas copia os 13 arquivos canônicos de "
            "src/estudante_br/data/catalogs/ para web/data/."
        ),
    )
    parser.add_argument(
        "--sync-sitemap",
        action="store_true",
        help="Atualiza web/sitemap.xml e web/404.html com a raiz e as rotas das ferramentas.",
    )
    parser.add_argument(
        "--check-sitemap",
        action="store_true",
        help="Verifica se web/sitemap.xml e a integridade estática de web/ estão válidos.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=None,
        help="Diretório de saída do site estático compilado (ex.: _site).",
    )
    parser.add_argument(
        "--escolas-dir",
        type=Path,
        default=None,
        help="Diretório com shards escolas-{UF}.json.gz para embutir em output-dir/data/escolas/.",
    )
    parser.add_argument(
        "--prouni-dir",
        type=Path,
        default=None,
        help="Diretório com shards prouni-{UF}.json.gz para embutir em output-dir/data/prouni/.",
    )
    parser.add_argument(
        "--prouni-allow-partial-ufs",
        action="store_true",
        help="Permite conjunto parcial de UFs ao validar --prouni-dir (apenas testes/preview).",
    )
    args = parser.parse_args(argv)

    if args.stage_data_only:
        staged = stage_web_data()
        print(f"OK: {len(staged)} arquivo(s) staged em web/data/.")
        return 0

    if args.output_dir is not None:
        stage_web_data()

    expected_sitemap = render_sitemap_xml()
    expected_404 = render_not_found_html()
    sitemap_path = WEB_DIR / "sitemap.xml"
    not_found_path = WEB_DIR / "404.html"

    if args.sync_sitemap:
        sitemap_path.write_text(expected_sitemap, encoding="utf-8")
        not_found_path.write_text(expected_404, encoding="utf-8")
        print(f"OK: {sitemap_path} atualizado com {len(TOOL_PAGES) + 1} URLs e web/404.html.")

    errors = validate_web_integrity(WEB_DIR)
    if args.check_sitemap:
        if not sitemap_path.exists():
            errors.append(f"Sitemap ausente: {sitemap_path}")
        elif sitemap_path.read_text(encoding="utf-8") != expected_sitemap:
            errors.append(
                f"{sitemap_path} desatualizado. Execute "
                "`uv run python scripts/build_web_pages.py --sync-sitemap`."
            )
        if not not_found_path.exists():
            errors.append(f"Página 404 ausente: {not_found_path}")
        elif not_found_path.read_text(encoding="utf-8") != expected_404:
            errors.append(
                f"{not_found_path} desatualizado. Execute "
                "`uv run python scripts/build_web_pages.py --sync-sitemap`."
            )

    if errors:
        for err in errors:
            print(f"ERRO: {err}", file=sys.stderr)
        return 1

    if args.output_dir is not None:
        count, build_errors = build_site(
            WEB_DIR,
            args.output_dir,
            escolas_dir=args.escolas_dir,
            prouni_dir=args.prouni_dir,
            prouni_allow_partial_ufs=args.prouni_allow_partial_ufs,
        )
        if build_errors:
            for err in build_errors:
                print(f"ERRO: {err}", file=sys.stderr)
            return 1
        print(f"OK: site compilado em {args.output_dir} (raiz + {count} rotas + sitemap.xml).")
    elif args.check_sitemap:
        print(f"OK: {sitemap_path} e ativos offline validados ({len(TOOL_PAGES) + 1} URLs).")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
