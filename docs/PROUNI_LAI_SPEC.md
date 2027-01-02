# Especificação LAI (SisProuni) & Contrato de Schema `prouni-uf-v1`

> **Status:** Congelado para `WBS 20.1.1` (`v0.15.0` MVP & evolução compatível `v0.16.0`)  
> **Issue de referência:** [#147](https://github.com/vstiago/estudante-br/issues/147) (Épico pai: [#141](https://github.com/vstiago/estudante-br/issues/141) — `WBS 20.1`)  
> **Princípio de privacidade:** **Zero-PII na origem** — nenhum dado pessoal de candidato ou bolsista é solicitado, ingerido, persistido ou redistribuído.

---

## 1. Objetivo, Contexto & Diferenciação do Legado `PDA_PROUNI`

Este documento cumpre duas finalidades normativas do roadmap **ProUni Empírico (`WBS 20`)**:

1. **Minuta formal LAI (Lei nº 12.527/2011)** pronta para protocolo no portal **Fala.BR** dirigida ao **MEC/SESu**, solicitando extração agregada oficial do **SisProuni** para o intervalo **`2023/1`–`2026/2`**.
2. **Contrato de schema compacto extensível `prouni-uf-v1`**, compartilhado entre o MVP **`v0.15.0`** (Presencial e Semipresencial, ampla concorrência e enriquecimento e-MEC/INEP + Enamed 2026) e a expansão pós-LAI **`v0.16.0`** (cotas PPI/PcD, chamadas separadas, taxa real de ocupação, prova própria da IES e polos EaD), sem *breaking change*.

### 1.1 Diferença em relação ao conjunto legado `PDA_PROUNI` (2005–2020)

O conjunto histórico público `PDA_PROUNI` (divulgado no Portal Brasileiro de Dados Abertos para edições de 2005 a 2020) continha **microdados individuais de bolsistas** (com colunas sensíveis/demográficas como sexo, raça/cor, deficiência, data de nascimento, CPF mascarado e município/região de residência). **O projeto `estudante-br` NÃO solicita, NÃO usa como contrato e NÃO redistribui microdados individuais de bolsistas.**

Em contraste, a extração solicitada via LAI neste documento pede **exclusivamente tabelas agregadas por oferta/edição** do SisProuni (grão curso × local de oferta × turno × modalidade de ensino × tipo de bolsa × modalidade de concorrência × ano/semestre), impossibilitando a identificação direta ou indireta de qualquer pessoa física.

### 1.2 Quebras Estruturais e Marcos Regulatórios Relevantes

Ao interpretar a série histórica **`2023/1`–`2026/2`**, consumidores e compiladores devem registrar explicitamente duas quebras normativas:

| Marco Normativo | Vigência | Efeito sobre os Dados do SisProuni |
|---|---|---|
| **Decreto nº 12.917/2026** | A partir de **`2026-2`** (efeito comparativo pré vs. pós) | Altera a mecânica de concorrência das cotas **PPI/PcD** de **fila exclusiva** (`fila_exclusiva`) para **concorrência em cascata** (`cascata_ac`: cotistas disputam primeiro a Ampla Concorrência e, se não alcançarem nota, concorrem automaticamente às bolsas reservadas). Séries pré e pós-`2026-2` não devem ser agregadas sem sinalização metodológica no manifesto (`regime_cotas_por_edicao`). |
| **Decreto nº 12.456/2025** (Novo Marco EaD) | A partir de **2025** (transição regulatória) | Veda a oferta na modalidade **EaD** para **Direito, Medicina, Enfermagem, Odontologia e Psicologia**. Registros históricos EaD anteriores à restrição devem ser mantidos apenas com alerta regulatório explícito na camada de exibição/motor na `v0.16.0` (nunca misturados com ofertas presenciais nem elegíveis ao Pé-de-Meia Licenciaturas). |

---

## 2. Minuta Técnica para Protocolo no Fala.BR (LAI — Lei nº 12.527/2011)

Copie e cole o texto abaixo ao registrar pedido de acesso à informação na plataforma **Fala.BR** (`https://falabr.cgu.gov.br`), selecionando o órgão destinatário **Ministério da Educação (MEC)** / assunto **Educação Superior — ProUni / SESu**.

> **Assunto sugerido:** Pedido de acesso à informação — Base agregada oficial de ofertas, bolsas e notas de corte do SisProuni (2023/1 a 2026/2) — Sem dados pessoais (Zero-PII)
>
> **Texto da solicitação:**
>
> Prezada equipe do Ministério da Educação / Secretaria de Educação Superior (MEC/SESu),
>
> Com fundamento na **Lei de Acesso à Informação (Lei nº 12.527/2011)** e no Decreto nº 7.724/2012, solicito o fornecimento de **base de dados pública agregada**, extraída do **SisProuni**, referente às edições semestrais do **Programa Universidade para Todos (ProUni) de `2023/1` a `2026/2`** (ou até a última edição semestral consolidada disponível na data do atendimento).
>
> **1. Granularidade e caráter estritamente não pessoal (Zero-PII):**
>
> Os dados solicitados correspondem exclusivamente ao **nível agregado de oferta** (`edição semestral × IES × curso × local de oferta × turno × modalidade de ensino × tipo de bolsa × modalidade de concorrência`). **Não é solicitado nenhum dado pessoal ou individualizado** de candidatos inscritos, pré-selecionados ou bolsistas (tais como CPF, nome, data de nascimento, sexo, raça/cor individual, condição individual de deficiência, endereço ou município de residência). Trata-se de demanda distinta do antigo conjunto de microdados individuais `PDA_PROUNI` (2005–2020), pois requer unicamente estatísticas institucionais e notas de corte oficiais por oferta.
>
> **2. Formato de entrega solicitado:**
>
> - Arquivo compactado em **ZIP** contendo **CSV** com codificação **UTF-8** e delimitador ponto e vírgula (**`;`**) — aceita-se um arquivo por edição semestral ou arquivo único consolidado.
> - Caso existam valores decimais, solicita-se ponto (`.`) ou vírgula (`,`) padronizado e informado em nota técnica ou dicionário de dados.
> - Quando não houver inscritos suficientes para apuração de nota de corte em determinada oferta/modalidade, solicita-se campo **vazio (`null`)**, evitando o preenchimento com `0`.
>
> **3. Colunas solicitadas (23 campos agregados):**
>
> | # | Nome da Coluna | Descrição Esperada |
> |---|---|---|
> | 1 | `ANO` | Ano da edição do ProUni (ex.: `2023`, `2024`, `2025`, `2026`). |
> | 2 | `SEMESTRE` | Semestre da edição (`1` ou `2`). |
> | 3 | `CO_IES` | Código e-MEC da Instituição de Ensino Superior. |
> | 4 | `NO_IES` | Nome/razão social da IES no e-MEC. |
> | 5 | `SG_IES` | Sigla da IES (quando cadastrada). |
> | 6 | `CO_CURSO` | Código e-MEC do curso ofertado. |
> | 7 | `NO_CURSO` | Nome do curso. |
> | 8 | `DS_GRAU` | Grau acadêmico (`Bacharelado`, `Licenciatura`, `Tecnológico`). |
> | 9 | `CO_LOCAL_OFERTA` | Código identificador do campus/local de oferta no e-MEC/SisProuni. |
> | 10 | `NO_LOCAL_OFERTA` | Nome do campus/local de oferta (ou polo, quando EaD). |
> | 11 | `CO_MUNICIPIO_IBGE` | Código IBGE de 7 dígitos do município da oferta/polo. |
> | 12 | `NO_MUNICIPIO` | Nome do município da oferta/polo. |
> | 13 | `SG_UF` | Sigla da Unidade da Federação (2 letras). |
> | 14 | `DS_TURNO` | Turno de funcionamento (`Matutino`, `Vespertino`, `Noturno`, `Integral`, `Curso a distância`). |
> | 15 | `DS_MODALIDADE_ENSINO` | Modalidade de ensino (`Presencial`, `Semipresencial` ou `EaD`). |
> | 16 | `TP_BOLSA` | Tipo da bolsa (`Integral` ou `Parcial`). |
> | 17 | `DS_MODALIDADE_CONCORRENCIA` | Modalidade de concorrência (`AC` — Ampla Concorrência, `PPI` — Pretos, Pardos e Indígenas, `PcD` — Pessoa com Deficiência). |
> | 18 | `QT_BOLSAS_OFERTADAS` | Quantidade total de bolsas ofertadas no recorte da linha. |
> | 19 | `QT_BOLSAS_OCUPADAS` | Quantidade de bolsas efetivamente ocupadas/aprovadas ao final da edição (ou da etapa especificada). |
> | 20 | `NU_NOTA_CORTE_CHAMADA_1` | Nota de corte oficial da **1ª chamada** (escala ENEM; vazio se sem inscritos). |
> | 21 | `NU_NOTA_CORTE_CHAMADA_2` | Nota de corte oficial da **2ª chamada** (escala ENEM; vazio se sem inscritos/vagas remanescentes). |
> | 22 | `NU_NOTA_CORTE_LISTA_ESPERA` | Nota de corte oficial da **Lista de Espera** (escala ENEM; vazio se não houve convocação). |
> | 23 | `IN_PROCESSO_SELETIVO_PROPRIO` | Indicador (`S`/`N` ou `1`/`0`) de exigência de processo seletivo próprio adicional pela IES (quando registrado no SisProuni). |
>
> **4. Observações metodológicas adicionais solicitadas (se disponíveis):**
>
> - Caso alguma coluna opcional (ex.: `NU_NOTA_CORTE_CHAMADA_2`, `NU_NOTA_CORTE_LISTA_ESPERA`, `QT_BOLSAS_OCUPADAS` ou `IN_PROCESSO_SELETIVO_PROPRIO`) não esteja disponível de forma retroativa para todas as edições de `2023/1`–`2026/2`, solicita-se o envio das demais colunas disponíveis acompanhadas de breve nota indicando a partir de qual edição cada campo passou a existir.
> - Solicita-se confirmar, em especial para as edições de **2026**, a data/edição de transição da regra de concorrência em cascata do **Decreto nº 12.917/2026** (se aplicada a partir de `2026/2`) e eventuais impactos na classificação de `DS_MODALIDADE_ENSINO` decorrentes do **Decreto nº 12.456/2025** (Novo Marco EaD).
>
> **5. Reaproveitamento em transparência ativa e interesse público:**
>
> Os dados serão utilizados para construir ferramenta pública, gratuita e de código aberto (licença MIT) voltada a orientar estudantes brasileiros na comparação de ofertas, notas de corte históricas e indicadores oficiais de qualidade e-MEC/INEP, com total transparência da fonte e sem armazenamento de dados pessoais.
>
> Desde já agradeço pela atenção e disponibilização das informações.
>
> Atenciosamente,  
> *[Identificação automática do requerente no Fala.BR]*
