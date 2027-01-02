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
| **Decreto nº 12.456/2025** (Novo Marco EaD) | A partir de **2025** (transição regulatória) | Veda a oferta na modalidade **EaD** para **Direito, Medicina, Enfermagem, Odontologia e Psicologia**. Registros históricos EaD anteriores à restrição devem ser mantidos apenas com alerta regulatório explícito na camada de exibição/motor na `v0.16.0` (nunca misturados com ofertas presenciais). **Pé-de-Meia Licenciaturas** exige curso estritamente **Presencial** (bloqueado tanto em `EaD` quanto em `Semipresencial`). |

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
> | 16 | `TP_BOLSA` | Tipo da bolsa (`Integral` ou `Parcial`; normalizado no ETL para `"I"` / `"P"`). |
> | 17 | `DS_MODALIDADE_CONCORRENCIA` | Modalidade de concorrência (`AC` — Ampla Concorrência, `PPI` — Pretos, Pardos e Indígenas, `PcD` — Pessoa com Deficiência; normalizado no ETL para `"AC"` / `"PPI"` / `"PCD"`). |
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

---

## 3. Contrato Normativo do Schema Compacto `prouni-uf-v1`

O schema **`prouni-uf-v1`** foi projetado para operar sob as mesmas restrições de tamanho, integridade e carregamento sob demanda dos *shards* de Educação Básica (`escolas-{UF}.json.gz`):

- **27 partições estaduais** (`prouni-AC.json.gz` … `prouni-TO.json.gz`) + **1 manifesto nacional** (`prouni-manifest.json`).
- **Teto rígido por shard:** `MAX_PROUNI_SHARD_BYTES = 1_048_576` (**1 MiB gzip**), com alerta preventivo em **90%** (`943_718 B`).
- **Fora do wheel PyPI e fora do precache do Service Worker:** os *shards* ficam publicados no GitHub Releases (`data-prouni-YYYY-S`) e/ou servidos em `web/data/prouni/` com download sob demanda apenas da UF consultada. A rota `/data/prouni/` deve ser adicionada a `VERIFIED_DATA_BYPASS_PATHS` em [`web/sw.js`](../web/sw.js) (mesmo padrão de `/data/escolas/`), preservando intacto o teto offline ENEM (`400 KiB` / `240.473 B` atuais).
- **Evolução sem *breaking change* (`v0.15.0` → `v0.16.0`):** campos extras pós-LAI vivem em slots **opcionais** (nunca alteram a posição ou o significado dos índices existentes de `ofertas` nem removem campos do MVP).

### 3.1 Manifesto Nacional: `prouni-manifest.json`

Publicado ao lado dos *shards* estaduais e embutido opcionalmente em `src/estudante_br/data/catalogs/prouni-manifest.json` (status inicial `"awaiting_snapshot"` enquanto o primeiro snapshot oficial não é compilado).

| Campo | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `schema_version` | `string` | Sim | Versão semântica do contrato (inicialmente `"1.0"`). |
| `schema` | `string` | Sim | Identificador fixo `"prouni-uf-v1"`. |
| `generated_at` | `string` (ISO-8601 UTC) | Sim | Carimbo de data/hora da geração determinística (ex.: `"2027-01-10T12:00:00Z"`). |
| `release_tag` | `string` | Sim | Tag do GitHub Release onde os *shards* estão publicados (ex.: `"data-prouni-2026-2"` ou `""` em `awaiting_snapshot`). |
| `fonte` | `string` | Sim | Proveniência oficial dos dados (ex.: `"MEC/SESu SisProuni (LAI) + INEP/e-MEC"` ou descrição sintética em fixtures). |
| `status` | `"ok" \| "awaiting_snapshot"` | Sim | Indica se há *shards* publicados e prontos para consulta (`"ok"`) ou se o catálogo ainda aguarda primeira compilação (`"awaiting_snapshot"`). |
| `edicoes` | `string[]` | Sim | Lista ordenada de edições semestrais presentes (`^\d{4}-[12]$`, ex.: `["2024-1", "2024-2", "2025-1", "2025-2"]`). |
| `modalidades_cobertas` | `string[]` | Sim | Subconjunto de `["AC", "PPI", "PCD"]` (no MVP: `["AC"]`). |
| `ensino_coberto` | `string[]` | Sim | Subconjunto de `["Presencial", "Semipresencial", "EaD"]` (no MVP: `["Presencial", "Semipresencial"]`). |
| `regime_cotas_por_edicao` | `object` (`edicao -> "fila_exclusiva" \| "cascata_ac"`) | Sim | Mapa que documenta a quebra estrutural do **Decreto nº 12.917/2026**: deve cumprir `set(keys) == set(edicoes)`, com `"fila_exclusiva"` para edições `<= "2026-1"` e `"cascata_ac"` para edições `>= "2026-2"`. |
| `total_ofertas` | `int >= 0` | Sim | Soma de `total_ofertas` em todas as entradas de `ufs`. |
| `total_ufs` | `int` (`0..27`) | Sim | Quantidade de UFs presentes em `ufs`: `27` em produção quando `status == "ok"`, `0` em `awaiting_snapshot`. Fixtures parciais de teste (`1..26` UFs com `status == "ok"`) são aceitas exclusivamente quando o validador é invocado com `allow_partial_ufs=True`. |
| `emec_cobertura_ies_pct` | `float \| null` (`0..100`) | Sim | Percentual de `co_ies` distintas presentes em `ofertas` que possuem entrada correspondente em `qualidade_ies` (inclui registros `"SC"` quando a IES consta na base e-MEC/INEP; cobertura apenas de IGC numérico `1..5` pode ser derivada filtrando `igc_faixa`). |
| `ufs` | `object` (`SG_UF -> ProuniUfEntry`) | Sim | Dicionário indexado pela sigla da UF em maiúsculas (`"AC"`, …, `"TO"`). |
| `resumo_nacional` | `object \| null` | Opcional (`v0.16.0`) | Slot reservado para metadados do índice nacional leve (`prouni-resumo-nacional.json.gz`, `<= 64 KiB` gzip): `{filename, sha256, size_bytes, total_cursos, updated_at}`. Deve validar `filename`, `sha256` e `size_bytes <= 65_536` **antes** da descompressão gzip limitada. |

#### Estrutura de `ProuniUfEntry` (`manifest.ufs[SG_UF]`)

| Campo | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `uf` | `string` | Sim | Sigla da UF (`2` letras maiúsculas; deve coincidir com a chave do dicionário). |
| `filename` | `string` | Sim | Nome canônico do shard (ex.: `"prouni-SP.json.gz"`, sem `..` ou `/`). |
| `sha256` | `string` | Sim | Hash SHA-256 hexadecimal minúsculo (`^[0-9a-f]{64}$`) do arquivo `.json.gz`. |
| `size_bytes` | `int` (`1 <= n < 1_048_576`) | Sim | Tamanho exato em bytes do arquivo `.json.gz` (validado **antes** da descompressão). |
| `total_ofertas` | `int >= 0` | Sim | Número de tuplas no array `ofertas` do shard. |
| `total_ies` | `int >= 0` | Sim | Número de `co_ies` distintos presentes em `ofertas` (não usar `tables.ies_sigla`, pois siglas podem ser vazias `""` ou repetidas entre IES distintas). |
| `ofertas_com_corte` | `int >= 0` | Sim | Quantidade de ofertas com ao menos uma nota de corte não nula em `cortes_chamada_1`. |
| `qualidade_ies_cobertas` | `int >= 0` | Sim | Quantidade de chaves em `qualidade_ies` no shard. |
| `qualidade_cursos_cobertos` | `int >= 0` | Sim | Quantidade de chaves em `qualidade_cursos` no shard. |

### 3.2 Shard Estadual: `prouni-{UF}.json.gz`

Cada shard contém um único objeto JSON UTF-8 comprimido com `gzip` (sem `NaN`/`Infinity`):

| Campo | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `schema_version` | `string` | Sim | `"1.0"`. |
| `schema` | `string` | Sim | `"prouni-uf-v1"`. |
| `uf` | `string` | Sim | Sigla da UF (2 letras maiúsculas). |
| `generated_at` | `string` (ISO-8601 UTC) | Sim | Timestamp de compilação do shard. |
| `edicoes` | `string[]` | Sim | Lista ordenada de edições semestrais indexadas no shard (`^\d{4}-[12]$`). |
| `modalidades_cobertas` | `string[]` | Sim | Modalidades de concorrência presentes no shard (`AC`, `PPI`, `PCD`). |
| `ensino_coberto` | `string[]` | Sim | Modalidades de ensino presentes no shard (`Presencial`, `Semipresencial`, `EaD`). |
| `tables` | `object` | Sim | Tabelas de *string interning* (índices base `0`). |
| `ofertas` | `array<array>` | Sim | Vetor compacto posicional de ofertas (veja §3.4). |
| `qualidade_meta` | `object` | Sim | Metadados de ciclo dos indicadores e-MEC/INEP (veja §3.5). |
| `qualidade_ies` | `object` | Sim | Mapa `str(CO_IES) -> [igc_faixa, igc_continuo, igc_ano]`. |
| `qualidade_cursos` | `object` | Sim | Mapa `str(CO_CURSO) -> [enade_faixa, enade_ano, cpc_faixa, cpc_continuo, cpc_ano, is_enamed]`. |
| `polos_ead_meta` | `object \| null` | Opcional (`v0.16.0`) | Dicionário compacto auxiliar para índices de municípios-polo caso `EaD` exija agrupamento adicional sem duplicar linhas de oferta. |

### 3.3 Tabelas de *String Interning* (`tables`)

Todas as strings repetitivas são armazenadas em arrays indexados a partir de `0` (arrays vazios `[]` apenas se o shard não possuir ofertas):

| Chave em `tables` | Conteúdo | Exemplo |
|---|---|---|
| `cursos` | Nomes canônicos dos cursos | `["Direito", "Medicina", "Pedagogia"]` |
| `ies_sigla` | Siglas das IES (string vazia `""` se ausente) | `["UNIP-DF", "UCB"]` |
| `ies_nome` | Razão social / nome oficial da IES | `["Universidade Exemplo do DF"]` |
| `campi` | Nomes dos locais de oferta / campi | `["Campus Asa Norte", "Polo Taguatinga"]` |
| `municipios` | Nomes dos municípios (com código IBGE opcional em `municipios_ibge`) | `["Brasília", "Taguatinga"]` |
| `graus` | Grau acadêmico | `["Bacharelado", "Licenciatura", "Tecnológico"]` |
| `turnos` | Turno de oferta | `["Matutino", "Vespertino", "Noturno", "Integral", "Curso a distância"]` |
| `ensino` | Modalidade de ensino (domínio fechado) | `["Presencial", "Semipresencial", "EaD"]` |
| `mod_codigos` | Códigos de modalidade de concorrência (domínio fechado) | `["AC", "PPI", "PCD"]` |

*Nota de extensibilidade:* `tables.municipios_ibge` (opcional, paralelo a `tables.municipios`, inteiros de 7 dígitos) pode ser preenchido na `v0.15.0`/`v0.16.0` sem quebrar consumidores que leem apenas `tables.municipios`.

### 3.4 Layout Posicional de `ofertas[i]`

Cada item de `ofertas` é um array posicional com **12 posições fixas (`0..11`)**. Os slots opcionais da evolução `v0.16.0` residem como chaves nomeadas opcionais dentro de `serie` (posição `11`). A separação entre `vagas_ult_edicao` e `cortes_chamada_1` impede que consumidores confundam oferta da última edição com série histórica de cortes.

| Índice | Campo | Tipo | Obrigatório | Descrição |
|---|---|---|---|---|
| `0` | `co_ies` | `int > 0` | Sim | Código e-MEC da IES (chave em `qualidade_ies`). |
| `1` | `co_curso` | `int > 0` | Sim | Código e-MEC do curso (chave em `qualidade_cursos`). |
| `2` | `curso_idx` | `int >= 0` | Sim | Índice em `tables.cursos`. |
| `3` | `ies_sigla_idx` | `int >= 0` | Sim | Índice em `tables.ies_sigla`. |
| `4` | `ies_nome_idx` | `int >= 0` | Sim | Índice em `tables.ies_nome`. |
| `5` | `campus_idx` | `int >= 0` | Sim | Índice em `tables.campi`. |
| `6` | `municipio_idx` | `int >= 0` | Sim | Índice em `tables.municipios`. |
| `7` | `grau_idx` | `int >= 0` | Sim | Índice em `tables.graus`. |
| `8` | `turno_idx` | `int >= 0` | Sim | Índice em `tables.turnos`. |
| `9` | `ensino_idx` | `int >= 0` | Sim | Índice em `tables.ensino` (`"Presencial"`, `"Semipresencial"` ou `"EaD"`). |
| `10` | `tipo_bolsa` | `"I" \| "P"` | Sim | `"I"` = Integral (100%), `"P"` = Parcial (50%). |
| `11` | `serie` | `object` | Sim | Bloco estruturado com vagas, frequência semestral, cortes da 1ª chamada e slots opcionais pós-LAI (detalhado abaixo). |

#### Estrutura do objeto `serie` (`ofertas[i][11]`)

Usar objeto nomeado compacto para o bloco de métricas (em vez de índices numéricos frágeis para campos opcionais) garante legibilidade, validação estrita e evolução zero-breaking entre `v0.15.0` e `v0.16.0`:

| Chave | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `vagas_ult_edicao` | `object` (`mod_idx -> int >= 0`) | Sim | Bolsas ofertadas na edição mais recente do shard, indexadas por `str(mod_idx)` (índice em `tables.mod_codigos`). Ex.: `{"0": 4}` (AC). |
| `semestres_ofertados` | `object` (`mod_idx -> int[]`) | Sim | Índices em `edicoes` nos quais houve oferta daquela modalidade (ex.: `{"0": [0, 1, 2, 3]}`). |
| `cortes_chamada_1` | `object` (`mod_idx -> (float \| null)[]`) | Sim | Vetor alinhado a `edicoes` com nota de corte da **1ª chamada** (`450.00 <= x <= 1000.00` ou `null` = sem inscritos/sem corte na edição). |
| `cortes_chamada_2` | `object` (`mod_idx -> (float \| null)[]`) | Opcional (`v0.16.0`) | Nota de corte da **2ª chamada**, alinhada a `edicoes`. Nunca misturada com `cortes_chamada_1`. |
| `cortes_lista_espera` | `object` (`mod_idx -> (float \| null)[]`) | Opcional (`v0.16.0`) | Nota de corte da **Lista de Espera**, alinhada a `edicoes`. |
| `ocupacao` | `object` (`mod_idx -> ([int, int \| null] \| null)[]`) | Opcional (`v0.16.0`) | Vetor alinhado a `edicoes` com pares `[bolsas_ofertadas, bolsas_ocupadas]` (`0 <= bolsas_ocupadas <= bolsas_ofertadas`) ou `null` quando não houve oferta/dado na edição. Quando o último elemento não for nulo, `ocupacao[m][-1][0] == vagas_ult_edicao[m]`; índices com `ocupacao[m][k] != null` devem ser consistentes com `semestres_ofertados[m]`. |
| `sel_proprio` | `0 \| 1` | Opcional (`v0.16.0`) | `1` se a IES exige processo seletivo próprio adicional; `0` caso contrário; ausente/`null` quando não informado. |
| `polos_ead` | `int[]` | Opcional (`v0.16.0`) | Índices em `tables.municipios` dos municípios-polo associados à oferta EaD agrupada por `(co_ies, co_curso, turno)` dentro da UF. |

*Por que não achatar `cortes_chamada_2`/`ocupacao`/`polos_ead` em posições fixas `12..16`?* No JSON comprimido por `gzip` (deflate LZ77), chaves curtas repetidas custam poucos bytes após compressão e eliminam `null, null, null` obrigatórios no MVP `v0.15.0`, além de permitir evolução incremental sem acoplar a ordem de campos entre `v0.15.0` e `v0.16.0`.

### 3.5 Qualidade e-MEC / INEP & Enamed (`qualidade_*`)

O shard reutiliza exatamente o mesmo formato compacto de tuplas já validado em [`etl/enrich_sisu_emec.py`](../etl/enrich_sisu_emec.py) e [`etl/validate_snapshot.py`](../etl/validate_snapshot.py):

- **`qualidade_meta`:**
  ```json
  {
    "ciclo_enade": [2021, 2022, 2023, 2025],
    "ciclo_cpc": [2021, 2022, 2023],
    "ciclo_igc": [2021, 2022, 2023],
    "ciclo_enamed": [2025, 2026],
    "fonte": "INEP/MEC Indicadores de Qualidade (ENADE/Enamed, CPC e IGC)"
  }
  ```
  *Nota:* `ciclo_enamed` é uma adição nova prevista em `#149` (`etl/emec_quality.py`); atualmente `etl/enrich_sisu_emec.py` emite apenas `ciclo_enade`, `ciclo_cpc`, `ciclo_igc` e `fonte`.
- **`qualidade_ies[str(co_ies)]`:** `[igc_faixa, igc_continuo, igc_ano]`
  - `igc_faixa`: `ConceitoFaixa = int | Literal["SC"] | None` (`1..5`, `"SC"` — Sem Conceito, ou `null`)
  - `igc_continuo`: float finito `0.0..5.0` ou `null`
  - `igc_ano`: inteiro (ex.: `2023`) ou `null`
- **`qualidade_cursos[str(co_curso)]`:** `[enade_faixa, enade_ano, cpc_faixa, cpc_continuo, cpc_ano, is_enamed]`
  - `enade_faixa` / `cpc_faixa`: `ConceitoFaixa = int | Literal["SC"] | None` (`1..5`, `"SC"` — Sem Conceito, ou `null`)
  - `cpc_continuo`: float finito `0.0..5.0` ou `null`
  - `enade_ano` / `cpc_ano`: inteiro ou `null`
  - `is_enamed`: `0` (ENADE tradicional) ou `1` (avaliado via **Enamed**)
  - *Nota para ofertas EaD (`v0.16.0`):* o `CPC`/`ENADE` pertence sempre ao **curso-matriz (`co_curso`)**, nunca ao polo local.

---

## 4. Regras Estritas de Validação, Zero-PII & `k-anonymity`

Todo manifesto e shard `prouni-uf-v1` (em produção ou fixture de teste) deve satisfazer integralmente as regras abaixo antes de publicação ou carregamento.

### 4.1 Domínios Fechados & Invariantes Numéricas

| Regra | Condição Obrigatória | Motivo / Referência |
|---|---|---|
| Edição semestral | Regex `^[0-9]{4}-[12]\Z` (ordem cronológica estrita, sem duplicatas) | Indexação determinística `YYYY-1` / `YYYY-2` |
| Sigla UF | Uma das 27 siglas oficiais (`AC`..`TO`), coincidente com a chave em `manifest.ufs` | Previne shards órfãos ou duplicados |
| `tipo_bolsa` | `"I"` (Integral) ou `"P"` (Parcial) — normalização LAI: `Integral -> "I"`, `Parcial -> "P"` | Domínio fechado do ProUni |
| `tables.ensino[*]` | `"Presencial"`, `"Semipresencial"` ou `"EaD"` (deve coincidir com `ensino_coberto`) | Alinhado à classificação MEC / Decreto nº 12.456/2025 |
| `tables.mod_codigos[*]` | `"AC"`, `"PPI"` ou `"PCD"` — normalização LAI: `PcD -> "PCD"` | Modalidades de concorrência ProUni |
| Regime de cotas | `set(regime_cotas_por_edicao.keys()) == set(edicoes)`; valores `"fila_exclusiva"` (`<= "2026-1"`) ou `"cascata_ac"` (`>= "2026-2"`) | Sinaliza quebra estrutural do Decreto nº 12.917/2026 (`2026-2+`) |
| **Nota de corte** | `null` OU número finito (`not bool`, sem `NaN`/`Infinity`) com **`450.00 <= corte <= 1000.00`** | Portaria Normativa MEC nº 1/2015, art. 12, § 3º (média aritmética simples, `redacao > 0`, descarte de treineiro, melhor das 2 últimas edições e desempate Redação > LC > MT > CN > CH); Lei nº 11.096/2005; Lei nº 14.350/2022; Portaria INEP nº 624/2026 — **`0` é proibido** (`null` = sem inscritos/sem corte) |
| **Vagas / Ocupação** | Inteiros estritos (`not bool`); `vagas >= 0`; em `ocupacao`, `null` ou `[ofertadas, ocupadas]` com **`0 <= ocupadas <= ofertadas`** e `ocupacao[m][-1][0] == vagas_ult_edicao[m]` quando não nulo; consistência com `semestres_ofertados[m]` | Previne corrupção ou inversão de contagens |
| **Flag `sel_proprio`** | Ausente, `null`, `0` ou `1` (inteiro estrito) | Processo seletivo próprio adicional da IES |
| **Qualidade e-MEC** | `igc_faixa`, `enade_faixa`, `cpc_faixa` em `{1,2,3,4,5} \| "SC" \| null`; contínuos em `[0.0, 5.0]` ou `null`; `is_enamed` em `{0, 1}` | Compatível com `ConceitoFaixa` em `etl/enrich_sisu_emec.py` e `etl/validate_snapshot.py` |
| **Contagem `total_ufs`** | `27` em produção (`status == "ok"`); `0` em `awaiting_snapshot`; fixtures parciais exigem `allow_partial_ufs=True` no validador | Evita publicação acidental de snapshot incompleto |
| ***String interning*** | Todo índice `*_idx`, chave de `mod_idx`, elemento de `semestres_ofertados` ou `polos_ead` deve ser inteiro estrito dentro dos limites do array alvo | Evita *out-of-bounds* em Python/JS |
| **Tamanhos de vetores** | `cortes_chamada_1[m]`, `cortes_chamada_2[m]`, `cortes_lista_espera[m]` e `ocupacao[m]` têm exatamente `len(edicoes)` elementos | Alinhamento temporal garantido |
| **JSON estrito** | Rejeitar `NaN`, `Infinity` e `-Infinity` (`parse_constant=_reject_json_constant`) | Compatibilidade estrita JSON ↔ JS |

### 4.2 Integridade Criptográfica & Orçamento de Tamanho

- **`filename`:** apenas nome de arquivo simples (`prouni-{UF}.json.gz`, ou `prouni-resumo-nacional.json.gz`), sem `\x00`, `\`, `/`, `..`, drive ou caminho absoluto — **mais estrito** que `EnemArtifactMeta._validate_filename` em `etl/validate_catalogs.py` (que permite subdiretórios relativos com `/`).
- **`sha256`:** regex `^[0-9a-f]{64}\Z`.
- **Verificação pré-descompressão:** `len(gz_bytes) == entry.size_bytes` e `compute_bytes_sha256(gz_bytes) == entry.sha256` devem ser validados **antes** de descomprimir o payload gzip (mitigação contra *gzip bomb* e arquivos truncados/adulterados). O mesmo vale para `resumo_nacional` (`prouni-resumo-nacional.json.gz`, exigindo `size_bytes <= 65_536` antes de descomprimir).
- **Orçamento por shard:** `MAX_PROUNI_SHARD_BYTES = 1_048_576` (**1 MiB gzip**, estritamente menor). O compilador emite aviso preventivo ao ultrapassar `90%` (`943_718 B`, especialmente relevante para `SP` na expansão EaD da `v0.16.0`).
- **Teto de descompressão segura:** usar `decompress_gzip_bytes_bounded` (importado de `ecobr_core.snapshots` em `src/estudante_br/core/snapshot.py`). Embora o teto genérico de catálogo em `snapshot.py` seja `_MAX_DECOMPRESSED_CATALOG_BYTES = 256 * 1024 * 1024` (linha 34), recomenda-se teto dedicado menor para *shards* `< 1 MiB` (ex.: `16–32 MiB`) e para `resumo_nacional` (`<= 1 MiB`).
- **Proteção contra sobrescrita parcial (`v0.16.0`):** workflows de atualização devem exigir `min_offers` mínimo antes de publicar nova tag `data-prouni-YYYY-S`.

### 4.3 Guarda Zero-PII Ampliada (`FORBIDDEN_PII_KEYS` + `PDA_PROUNI`)

Além das chaves já bloqueadas em [`etl/schema.py`](../etl/schema.py) (`CPF`, `NOME`, `NU_INSCRICAO`, `NU_IDADE`, `TP_SEXO`, `Q001`–`Q025`, etc.), o validador ProUni (`#151` / `WBS 20.2.3`) deve bloquear recursivamente chaves oriundas do conjunto legado **`PDA_PROUNI` (2005–2020)** e sinônimos demográficos/contato individuais. **Importante:** `assert_zero_pii` deve rodar **sempre sobre o dicionário JSON bruto** *antes* de modelos Pydantic com `extra="ignore"` descartarem chaves desconhecidas.

```text
CPF_BENEFICIARIO
CPF_BENEFICIARIO_BOLSA
NU_CPF
NOME_BENEFICIARIO
NO_BENEFICIARIO
MATRICULA
EMAIL
TELEFONE
ENDERECO
LOGRADOURO
CEP
RG
SEXO_BENEFICIARIO
SEXO_BENEFICIARIO_BOLSA
RACA_BENEFICIARIO
RACA_BENEFICIARIO_BOLSA
DT_NASCIMENTO_BENEFICIARIO
DATA_NASCIMENTO
BENEFICIARIO_DEFICIENTE_FISICO
DEFICIENCIA_BENEFICIARIO
MUNICIPIO_BENEFICIARIO
MUNICIPIO_BENEFICIARIO_BOLSA
SIGLA_UF_BENEFICIARIO_BOLSA
REGIAO_BENEFICIARIO_BOLSA
MUNICIPIO_RESIDENCIA
UF_RESIDENCIA
RACA_COR
PESSOA_COM_DEFICIENCIA
```

### 4.4 Política `k-anonymity` (`min_group_n >= 10`)

- A extração oficial solicitada via LAI (§2) já nasce agregada por oferta no SisProuni e não contém microdados pessoais.
- **Se, em qualquer cenário futuro**, algum indicador auxiliar ou análise complementar for derivado de **microdados individuais**, é **obrigatório** aplicar supressão estatística com **`min_group_n >= 10`** (mesmo piso `MIN_ENEM_GROUP_N = 10` de `etl/validate_catalogs.py`), suprimindo qualquer célula com contagem inferior a 10 indivíduos.
- Notas de corte oficiais publicadas pelo MEC/SESu por oferta/modalidade (dado institucional de acesso público) permanecem preservadas conforme publicadas na origem.

---

## 5. Compatibilidade com `etl/validate_catalogs.py` e `src/estudante_br/core/snapshot.py`

O contrato `prouni-uf-v1` segue deliberadamente as convenções já consolidadas no repositório para **Escolas por UF** (`escolas-manifest.json` + `escolas-{UF}.json.gz`) e **Qualidade e-MEC** (`etl/enrich_sisu_emec.py`), minimizando código novo nas issues `#149`–`#151`.

### 5.1 Modelos Pydantic Espelhados (`src/estudante_br/core/snapshot.py`)

Espelhando `EscolasUfEntry` e `EscolasManifest`:

- Constantes de arquivo:
  - `PROUNI_MANIFEST_FILENAME = "prouni-manifest.json"`
  - `PROUNI_RESUMO_NACIONAL_FILENAME = "prouni-resumo-nacional.json.gz"` *(opcional na `v0.16.0`)*
- `ProuniUfEntry(BaseModel)` (`frozen=True, extra="ignore"` para compatibilidade futura):
  - `uf`, `filename`, `sha256`, `size_bytes`, `total_ofertas`, `total_ies`, `ofertas_com_corte`, `qualidade_ies_cobertas`, `qualidade_cursos_cobertos`.
- `ProuniResumoNacionalMeta(BaseModel)` *(opcional)*:
  - `filename`, `sha256`, `size_bytes`, `total_cursos`, `updated_at`.
- `ProuniManifest(BaseModel)` (`frozen=True, extra="ignore"`):
  - `schema_version`, `schema` (via `Field(alias="schema")` + `populate_by_name=True`, mesmo padrão de `EnemProprioManifest`), `generated_at`, `release_tag`, `fonte`, `status`, `edicoes`, `modalidades_cobertas`, `ensino_coberto`, `regime_cotas_por_edicao`, `total_ofertas`, `total_ufs`, `emec_cobertura_ies_pct`, `ufs: dict[str, ProuniUfEntry]`, `resumo_nacional: ProuniResumoNacionalMeta | None = None`.
  - *Ordem de validação:* executar `assert_zero_pii(raw_dict)` **antes** de `ProuniManifest.model_validate(raw_dict)`, impedindo que `extra="ignore"` descarte silenciosamente chaves PII proibidas.

### 5.2 Loaders & Precedência de Resolução

Seguindo `load_escolas_manifest` / `load_escolas_uf` em `src/estudante_br/core/snapshot.py`:

1. Argumento explícito (`catalog_path`) — valida SHA-256 se houver manifesto irmão (`prouni-manifest.json`).
2. Variáveis de ambiente `ESTUDANTE_BR_PROUNI_MANIFEST_PATH` / `ESTUDANTE_BR_PROUNI_DIR` (com `read_regular_file_nofollow`).
3. Cache local do usuário em `~/.cache/estudante-br/prouni/` (atualizado via `estudante-br update-data --catalog prouni --uf <UF>`).
4. Manifesto embutido em `src/estudante_br/data/catalogs/prouni-manifest.json` (inicialmente `status = "awaiting_snapshot"`, `total_ufs = 0`, sem shards embutidos no wheel PyPI).

### 5.3 Pontos de Integração no Pipeline (`etl/validate_catalogs.py`)

Na issue `#151` (`WBS 20.2.3`), `validate_prouni_catalog` reutilizará diretamente os helpers existentes de `etl/validate_catalogs.py`:

- `_reject_json_constant` (bloqueio de `NaN`/`Infinity`)
- `_is_strict_int` e `_is_strict_number` (rejeição de `bool` e não-finitos)
- `_check_interned_str` (bounds-check das 9 tabelas em `tables`)
- `_assert_zero_pii` (com extensão das chaves `PDA_PROUNI` de §4.3)
- `compute_bytes_sha256` / `verify_bytes_sha256` / `decompress_gzip_bytes_bounded` (de `ecobr_core.snapshots`)
- Validação de `qualidade_ies` e `qualidade_cursos` alinhada a `etl/validate_snapshot.py` (reaproveitando `etl/emec_quality.py` extraído em `#149`)
- Flag `--prouni-dir` em `etl/validate_catalogs.py` e bloqueio de `duckdb`/`openpyxl` no top-level de módulos runtime (importação apenas lazy em scripts ETL quando necessário).

---

## 6. Exemplos JSON Sintéticos Validados

> **Aviso de proveniência:** Todos os exemplos abaixo são **dados estritamente sintéticos** elaborados para documentação e validação de schema. **Não representam ofertas, instituições ou notas de corte oficiais do MEC/INEP.**

### 6.1 Manifesto Nacional: `prouni-manifest.json`

#### (a) Estado inicial antes do primeiro snapshot (`status: "awaiting_snapshot"`)

```json
{
  "schema_version": "1.0",
  "schema": "prouni-uf-v1",
  "generated_at": "2027-01-02T00:00:00Z",
  "release_tag": "",
  "fonte": "Aguardando primeira compilação oficial (MEC/SESu SisProuni + INEP/e-MEC)",
  "status": "awaiting_snapshot",
  "edicoes": [],
  "modalidades_cobertas": [],
  "ensino_coberto": [],
  "regime_cotas_por_edicao": {},
  "total_ofertas": 0,
  "total_ufs": 0,
  "emec_cobertura_ies_pct": null,
  "ufs": {},
  "resumo_nacional": null
}
```

#### (b) Estado populado ilustrativo (fixture parcial: 1 UF sintética — `DF`, validada com `allow_partial_ufs=True`)

*Nota:* em produção, `status == "ok"` exige `total_ufs == 27`. Este exemplo usa apenas `DF` (`total_ufs: 1`) para ilustrar o formato com fixture parcial.

```json
{
  "schema_version": "1.0",
  "schema": "prouni-uf-v1",
  "generated_at": "2027-01-10T12:00:00Z",
  "release_tag": "data-prouni-2026-2",
  "fonte": "Fixture sintética curada para testes offline (não representa cortes oficiais)",
  "status": "ok",
  "edicoes": ["2024-2", "2025-1", "2025-2", "2026-1", "2026-2"],
  "modalidades_cobertas": ["AC"],
  "ensino_coberto": ["Presencial", "Semipresencial"],
  "regime_cotas_por_edicao": {
    "2024-2": "fila_exclusiva",
    "2025-1": "fila_exclusiva",
    "2025-2": "fila_exclusiva",
    "2026-1": "fila_exclusiva",
    "2026-2": "cascata_ac"
  },
  "total_ofertas": 2,
  "total_ufs": 1,
  "emec_cobertura_ies_pct": 100.0,
  "ufs": {
    "DF": {
      "uf": "DF",
      "filename": "prouni-DF.json.gz",
      "sha256": "0000000000000000000000000000000000000000000000000000000000000000",
      "size_bytes": 612,
      "total_ofertas": 2,
      "total_ies": 1,
      "ofertas_com_corte": 2,
      "qualidade_ies_cobertas": 1,
      "qualidade_cursos_cobertos": 2
    }
  },
  "resumo_nacional": null
}
```

### 6.2 Shard MVP (`v0.15.0`): AC Presencial & Semipresencial (sintético)

Exemplo de `prouni-DF.json` antes da compressão `gzip`, contendo uma oferta **Presencial** (`Integral`) e uma **Semipresencial** (`Parcial`), com `null` representando edição sem inscritos/corte apurado (nunca `0`):

```json
{
  "schema_version": "1.0",
  "schema": "prouni-uf-v1",
  "uf": "DF",
  "generated_at": "2027-01-10T12:00:00Z",
  "edicoes": ["2024-2", "2025-1", "2025-2", "2026-1", "2026-2"],
  "modalidades_cobertas": ["AC"],
  "ensino_coberto": ["Presencial", "Semipresencial"],
  "tables": {
    "cursos": ["Direito", "Pedagogia"],
    "ies_sigla": ["IESEX"],
    "ies_nome": ["Centro Universitário Exemplo (Sintético)"],
    "campi": ["Campus Asa Norte", "Unidade Águas Claras"],
    "municipios": ["Brasília"],
    "municipios_ibge": [5300108],
    "graus": ["Bacharelado", "Licenciatura"],
    "turnos": ["Noturno", "Matutino"],
    "ensino": ["Presencial", "Semipresencial"],
    "mod_codigos": ["AC"]
  },
  "ofertas": [
    [
      999001, 999101, 0, 0, 0, 0, 0, 0, 0, 0, "I",
      {
        "vagas_ult_edicao": { "0": 4 },
        "semestres_ofertados": { "0": [0, 1, 2, 3, 4] },
        "cortes_chamada_1": { "0": [642.5, 650.2, 648.0, 655.4, 660.1] }
      }
    ],
    [
      999001, 999102, 1, 0, 0, 1, 0, 1, 1, 1, "P",
      {
        "vagas_ult_edicao": { "0": 6 },
        "semestres_ofertados": { "0": [0, 2, 4] },
        "cortes_chamada_1": { "0": [512.0, null, 528.4, null, 535.2] }
      }
    ]
  ],
  "qualidade_meta": {
    "ciclo_enade": [2021, 2022, 2023, 2025],
    "ciclo_cpc": [2021, 2022, 2023],
    "ciclo_igc": [2021, 2022, 2023],
    "ciclo_enamed": [2025, 2026],
    "fonte": "Fixture sintética curada para testes offline (não representa cortes oficiais)"
  },
  "qualidade_ies": {
    "999001": [4, 3.42, 2023]
  },
  "qualidade_cursos": {
    "999101": [4, 2022, 4, 3.55, 2022, 0],
    "999102": [3, 2021, 3, 2.88, 2021, 0]
  }
}
```

### 6.3 Shard Pós-LAI (`v0.16.0`): Cotas PPI/PcD, Múltiplas Chamadas, Ocupação, Prova Própria & Polos EaD (sintético)

Mesmo schema `prouni-uf-v1`, estendido sem *breaking change* com:
- `tables.mod_codigos = ["AC", "PPI", "PCD"]`
- `tables.ensino` incluindo `"EaD"`
- `cortes_chamada_2`, `cortes_lista_espera`, `ocupacao` (`[ofertadas, ocupadas]`), `sel_proprio` e `polos_ead` (índices em `tables.municipios`) dentro de `serie`:

```json
{
  "schema_version": "1.0",
  "schema": "prouni-uf-v1",
  "uf": "DF",
  "generated_at": "2027-06-15T12:00:00Z",
  "edicoes": ["2025-2", "2026-1", "2026-2"],
  "modalidades_cobertas": ["AC", "PPI", "PCD"],
  "ensino_coberto": ["Presencial", "EaD"],
  "tables": {
    "cursos": ["Medicina", "Administração"],
    "ies_sigla": ["IESEX"],
    "ies_nome": ["Centro Universitário Exemplo (Sintético)"],
    "campi": ["Campus Asa Norte", "Polo Sede DF"],
    "municipios": ["Brasília"],
    "municipios_ibge": [5300108],
    "graus": ["Bacharelado"],
    "turnos": ["Integral", "Curso a distância"],
    "ensino": ["Presencial", "EaD"],
    "mod_codigos": ["AC", "PPI", "PCD"]
  },
  "ofertas": [
    [
      999001, 999201, 0, 0, 0, 0, 0, 0, 0, 0, "I",
      {
        "vagas_ult_edicao": { "0": 2, "1": 3, "2": 1 },
        "semestres_ofertados": { "0": [0, 1, 2], "1": [0, 1, 2], "2": [0, 1, 2] },
        "cortes_chamada_1": {
          "0": [782.4, 785.1, 788.6],
          "1": [741.2, 745.0, 748.9],
          "2": [698.5, null, 704.2]
        },
        "cortes_chamada_2": {
          "0": [779.0, 781.2, 784.0],
          "1": [736.8, 740.1, 743.5],
          "2": [null, null, 699.1]
        },
        "cortes_lista_espera": {
          "0": [775.3, null, 779.8],
          "1": [731.4, 735.0, 738.2],
          "2": [null, null, null]
        },
        "ocupacao": {
          "0": [[2, 2], [2, 2], [2, 2]],
          "1": [[3, 3], [3, 2], [3, 3]],
          "2": [[1, 1], [1, 0], [1, 1]]
        },
        "sel_proprio": 1
      }
    ],
    [
      999001, 999202, 1, 0, 0, 1, 0, 0, 1, 1, "P",
      {
        "vagas_ult_edicao": { "0": 15, "1": 12 },
        "semestres_ofertados": { "0": [0, 1, 2], "1": [0, 1, 2] },
        "cortes_chamada_1": {
          "0": [485.0, 490.2, 492.8],
          "1": [468.4, 471.0, 474.6]
        },
        "cortes_chamada_2": {
          "0": [472.1, null, 478.0],
          "1": [459.2, null, 463.4]
        },
        "ocupacao": {
          "0": [[15, 11], [15, 9], [15, 12]],
          "1": [[12, 8], [12, 7], [12, 9]]
        },
        "sel_proprio": 0,
        "polos_ead": [0]
      }
    ]
  ],
  "qualidade_meta": {
    "ciclo_enade": [2021, 2022, 2023, 2025],
    "ciclo_cpc": [2021, 2022, 2023],
    "ciclo_igc": [2021, 2022, 2023],
    "ciclo_enamed": [2025, 2026],
    "fonte": "Fixture sintética curada para testes offline (não representa cortes oficiais)"
  },
  "qualidade_ies": {
    "999001": [4, 3.42, 2023]
  },
  "qualidade_cursos": {
    "999201": [5, 2026, 4, 3.91, 2023, 1],
    "999202": [3, 2022, 3, 2.74, 2022, 0]
  },
  "polos_ead_meta": {
    "agrupamento": "co_ies+co_curso+turno",
    "nota_cpc_enade": "CPC/ENADE pertencem ao curso-matriz (co_curso), não ao polo local."
  }
}
```
