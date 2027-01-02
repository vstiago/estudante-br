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

---

## 3. Contrato Normativo do Schema Compacto `prouni-uf-v1`

O schema **`prouni-uf-v1`** foi projetado para operar sob as mesmas restrições de tamanho, integridade e carregamento sob demanda dos *shards* de Educação Básica (`escolas-{UF}.json.gz`):

- **27 partições estaduais** (`prouni-AC.json.gz` … `prouni-TO.json.gz`) + **1 manifesto nacional** (`prouni-manifest.json`).
- **Teto rígido por shard:** `MAX_PROUNI_SHARD_BYTES = 1_048_576` (**1 MiB gzip**), com alerta preventivo em **90%** (`943_718 B`).
- **Fora do wheel PyPI e fora do precache do Service Worker:** os *shards* ficam publicados no GitHub Releases (`data-prouni-YYYY-S`) e/ou servidos em `web/data/prouni/` com download sob demanda apenas da UF consultada.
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
| `regime_cotas_por_edicao` | `object` (`edicao -> "fila_exclusiva" \| "cascata_ac"`) | Sim | Mapa que documenta a quebra estrutural do **Decreto nº 12.917/2026** (`"fila_exclusiva"` até `"2026-1"`, `"cascata_ac"` a partir de `"2026-2"`). |
| `total_ofertas` | `int >= 0` | Sim | Soma de `total_ofertas` em todas as entradas de `ufs`. |
| `total_ufs` | `int` (`0..27`) | Sim | Quantidade de UFs presentes em `ufs` (`27` quando `status == "ok"`, `0` em `awaiting_snapshot`). |
| `emec_cobertura_ies_pct` | `float \| null` (`0..100`) | Sim | Percentual de IES distintas do catálogo cruzadas com indicadores e-MEC/INEP (`IGC`). |
| `ufs` | `object` (`SG_UF -> ProuniUfEntry`) | Sim | Dicionário indexado pela sigla da UF em maiúsculas (`"AC"`, …, `"TO"`). |
| `resumo_nacional` | `object \| null` | Opcional (`v0.16.0`) | Slot reservado para metadados do índice nacional leve (`prouni-resumo-nacional.json.gz`, `<= 64 KiB` gzip): `{filename, sha256, size_bytes, total_cursos, updated_at}`. |

#### Estrutura de `ProuniUfEntry` (`manifest.ufs[SG_UF]`)

| Campo | Tipo | Obrigatório | Descrição |
|---|---|---|---|
| `uf` | `string` | Sim | Sigla da UF (`2` letras maiúsculas; deve coincidir com a chave do dicionário). |
| `filename` | `string` | Sim | Nome canônico do shard (ex.: `"prouni-SP.json.gz"`, sem `..` ou `/`). |
| `sha256` | `string` | Sim | Hash SHA-256 hexadecimal minúsculo (`^[0-9a-f]{64}$`) do arquivo `.json.gz`. |
| `size_bytes` | `int` (`1 <= n < 1_048_576`) | Sim | Tamanho exato em bytes do arquivo `.json.gz` (validado **antes** da descompressão). |
| `total_ofertas` | `int >= 0` | Sim | Número de tuplas no array `ofertas` do shard. |
| `total_ies` | `int >= 0` | Sim | Número de IES distintas em `tables.ies_sigla` / `ofertas`. |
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
| `ocupacao` | `object` (`mod_idx -> [int, int \| null][]`) | Opcional (`v0.16.0`) | Vetor alinhado a `edicoes` com pares `[bolsas_ofertadas, bolsas_ocupadas]`, onde `0 <= bolsas_ocupadas <= bolsas_ofertadas` (ou `null` se indisponível na edição). |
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
- **`qualidade_ies[str(co_ies)]`:** `[igc_faixa, igc_continuo, igc_ano]`
  - `igc_faixa`: inteiro `1..5` ou `null`
  - `igc_continuo`: float finito `0.0..5.0` ou `null`
  - `igc_ano`: inteiro (ex.: `2023`) ou `null`
- **`qualidade_cursos[str(co_curso)]`:** `[enade_faixa, enade_ano, cpc_faixa, cpc_continuo, cpc_ano, is_enamed]`
  - `enade_faixa` / `cpc_faixa`: inteiro `1..5` ou `null`
  - `cpc_continuo`: float finito `0.0..5.0` ou `null`
  - `enade_ano` / `cpc_ano`: inteiro ou `null`
  - `is_enamed`: `0` (ENADE tradicional) ou `1` (avaliado via **Enamed**)
  - *Nota para ofertas EaD (`v0.16.0`):* o `CPC`/`ENADE` pertence sempre ao **curso-matriz (`co_curso`)**, nunca ao polo local.
