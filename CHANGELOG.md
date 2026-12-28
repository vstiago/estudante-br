# Changelog

Todas as mudanças relevantes deste projeto seguem [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e Versionamento Semântico (`SemVer`).

## [0.14.0] - 2026-12-28

### Adicionado
- **WBS 14 (`#39`–`#41`) — ENEM fora do SISU (USP, Unicamp, Unesp & guias extensíveis):**
  - **ETL & Catálogo compacto `enem-proprio-v1` (`#39`):** seed curado [`etl/seeds/enem_proprio_seed.json`](etl/seeds/enem_proprio_seed.json) e compilador determinístico [`etl/compile_enem_proprio.py`](etl/compile_enem_proprio.py) gerando `enem-proprio-catalog.json.gz` (`4.147 B` gzip, `12.410 B` bruto, 6 instituições / 3 ativas / 61 ofertas / 221 strings únicas, `referencia_corte_ac = null` em todas as ofertas — zero cortes inventados), manifesto `EnemProprioManifest` validado por SHA-256 em [`etl/validate_catalogs.py`](etl/validate_catalogs.py) e exportado em `web/data/params.json`. Centralização de `FORBIDDEN_COPYRIGHT_KEYS` e `assert_zero_copyright` em `etl/schema.py`.
  - **Motor determinístico com paridade exata (`#40`):** [`src/estudante_br/acesso/enem_proprio.py`](src/estudante_br/acesso/enem_proprio.py) (Python `Decimal`) ↔ [`web/js/enem-proprio.js`](web/js/enem-proprio.js) (ES2022 `BigInt`, `// @ts-check`). Avalia pesos e pisos oficiais confirmados (ENEM-USP/FUVEST, Enem-Unicamp/COMVEST exclusivo para modalidades afirmativas e aviso de padronização estatística da redação, Unesp-Enem/VUNESP melhor edição 2025/2026 com média simples `>= 400` e eliminação por nota zero), além de guias extensíveis (UnB, UFPA e UERJ) e constante `AVISO_LEGAL_ENEM_PROPRIO`.
  - **Rota PWA `/enem-proprio/`, CLI, MCP v2 & WebMCP (`#41`):**
    - Nova rota `/enem-proprio/` (**28 módulos**, sitemap com **29 URLs**), OG card `web/og/enem-proprio.png` (`16.857 B`), hub card, triagem, painel acessível com reaproveitamento de notas do SISU, perfil compartilhado (`ep-escola-publica`, `ep-pcd`), cartão PNG sem dados pessoais, protocolo e links contextuais (`getCompanionLinks("enem-proprio")`).
    - Calendário `.ics` atualizado com prazos e taxas oficiais do ciclo 2027: **Enem-Unicamp** (`01/10–20/10/2026`, R$ 50,00), **Unesp-Enem** (`23/11/2026–14/01/2027`, R$ 20,00) e **ENEM-USP** (`08/12/2026–08/01/2027`, R$ 50,00).
    - Novo comando CLI `estudante-br enem-proprio` e nova tool `read_only` Zero-PII `simular_enem_fora_sisu` no MCP v2 (`stdio`) e no WebMCP (`navigator.modelContext`), elevando o servidor para **41 tools read-only**.

### Alterado
- **Release & Service Worker:** bump sincronizado para `0.14.0` (`pyproject.toml`, `src/estudante_br/__init__.py`, `server.json`, `uv.lock`, `web/data/params.json`, `README.md`, `web/llms.txt`, `web/llms-full.txt`, `web/manifest.webmanifest`), `CACHE_NAME` atualizado para `estudante-br-v0.14.0-eco1` (com pré-cache de `enem-proprio.js`, `enem-proprio-catalog.json.gz` e `enem-proprio-manifest.json`), checagem de wheel atualizada em `.github/workflows/release.yml` e `docs/WBS.md` atualizado (`#39`–`#41` concluídas; `#116`–`#118` registradas em `v0.13.0`).

## [0.13.0] - 2026-12-27

### Adicionado
- **WBS 19 (`#82`–`#101`, Milestone `#15`) — Inteligência Empírica ENEM 2023–2025:**
  - **ETL em streaming Python 3.12 puro (`#83`, `#84`):** [`etl/compile_enem.py`](etl/compile_enem.py) processando `MICRODADOS_ENEM_2023.csv` (`3.933.955` linhas) e o schema particionado `PARTICIPANTES` + `RESULTADOS` 2024 (`4.332.944`) e 2025 (`4.810.772`) **sem join** (conformidade LGPD), alinhamento de gabaritos com `real_mismatches = 0` nas 3 edições, filtro duplo de itens anulados (`IN_ITEM_ABAN == 1` e `'X'`) e validação `EnemManifest` / `validate_enem_artifacts` em [`etl/validate_catalogs.py`](etl/validate_catalogs.py).
  - **Curvas reais, percentis ECDF & ROI marginal SISU (`#86`–`#88`):** artefatos compactos `enem-tri-curvas.json.gz` (`16.679 B`, 545 entradas, faixas P10–P90 e deriva Multi-ENEM) e `enem-percentis.json.gz` (`84.571 B`, 504 entradas, Brasil/UF com supressão `n >= 10` e proteção contra subtração), além do ranking de **ROI marginal SISU (`+5` acertos × pesos)** integrado ao cronograma `.ics` (RFC 5545).
  - **Motor TRI 3PL EAP, autópsia de distratores & GPS H1–H30 (`#90`–`#92`):** motor determinístico em Python `Decimal` ↔ ES2022 JS ([`src/estudante_br/estudo/tri_3pl.py`](src/estudante_br/estudo/tri_3pl.py) / [`web/js/tri-3pl.js`](web/js/tri-3pl.js)) — **estimativa não oficial INEP** (`MAE = 0.0083 pt`, `R² = 0.99999999`); autópsia agregada de distratores (`enem-itens-2023-2025.json.gz`: `111.603 B` / `1.327` itens; `enem-cadernos-2023-2025.json.gz`: `21.870 B` / `372` cadernos, Zero-Copyright) com exportação ao Caderno de Erros SM-2; e **GPS de Habilidades H1–H30** (`enem-habilidades.json.gz`: `5.750 B`, 120 habilidades) com fadiga por terço e comparativo Inglês vs. Espanhol.
  - **Orçamento offline ENEM (Service Worker):** **`240.473 / 409.600 B` (`58,7%`)** somando os 5 artefatos `.json.gz` pré-cacheados em `web/sw.js` (`CACHE_NAME = "estudante-br-v0.13.0-eco1"`).
  - **Redação ENEM 2025 (`#94`, `#95`):** [`src/estudante_br/data/redacao_2025_estatisticas.toml`](src/estudante_br/data/redacao_2025_estatisticas.toml) exportado em `params.json` (`total_registros = 4.810.772`, `avaliadas_n = 3.457.555`, `redacoes_validas_n = 3.245.696`, `AV3 = 33,1%`, `AV4 = 5,4%` subconjunto não exclusivo de AV3), comparador de gargalos por faixa, subjetividade `|AV1 − AV2| > 80 pts`, taxas de Nota Zero sobre redações avaliadas e resumo no card PNG.
  - **ENEM por escola (*Delta vs. Pares*, `#97`, `#98`):** enriquecimento opcional nos 27 *shards* por UF (`compile_escolas_uf.py`, `23.023 / 23.570 / 25.252` escolas em `n >= 10`), codificação `col_delta_p50_iqr_v1` e UI em `/escolas/`. **Nota empírica real:** o overhead de `col_delta_p50_iqr_v1` somou **`944.364 B` (`922,23 KiB`, média `34,16 KiB/UF`, SP `996.458 B` = `973,10 KiB < 1 MiB`)** — acima da estimativa teórica inicial (`~71,4 KiB`) pela entropia de Shannon de `46.593` registros escola-ano × 5 áreas × 3 quantis.
  - **CLI, MCP v2 & WebMCP (`#100`):** 4 novos comandos CLI (`tri-3pl`, `habilidades-enem`, `percentil-enem`, `redacao-stats`) e 4 novas tools `read_only` Zero-PII (`estimar_tri_3pl_enem`, `diagnosticar_habilidades_enem`, `consultar_percentil_enem`, `estatisticas_redacao_enem`), elevando o servidor para **40 tools MCP/WebMCP**.

### Corrigido & Alterado
- **Polimento A11y / UX / Docs (`#101`):** `hr.divider` no lugar de `var(--border)` indefinido em `/tri-cronograma/`, `class="num-input"` e `step="0.1"` em `#gps-nota-atual`/`#gps-nota-alvo`, reset explícito de `#gps-estrategia-ano` em `clearLocalData()`, validação `shard_path.is_file()` em `compile_escolas_uf.py`, remoção de `monkeypatch.chdir` no-op em `test_compile_escolas_enem.py` e padronização de docstrings `"estimativa EAP 3PL (não oficial INEP)"` em `enem_tools.py`.
- **Release & Service Worker:** bump sincronizado para `0.13.0` (`pyproject.toml`, `src/estudante_br/__init__.py`, `server.json`, `uv.lock`, `web/data/params.json`, `README.md`) e `CACHE_NAME` atualizado para `estudante-br-v0.13.0-eco1` (92 URLs validadas em `PRECACHE_URLS`).

### Limitações Conhecidas
- **TRI 3PL EAP:** estimativa determinística **não oficial INEP** (reconstituição paramétrica com itens públicos; não substitui a nota oficial divulgada pelo INEP).
- **Schema 2024–2025 (LGPD):** `PARTICIPANTES_*.csv` e `RESULTADOS_*.csv` não são vinculados (*sem join*), preservando a desidentificação original do INEP.
- **Redação por escola (`red_inclui_zeros`):** agregados escolares sinalizam explicitamente quando médias/quantis incluem notas zero de redação.
- **Shards base de escolas:** publicados separadamente no GitHub Releases (`data-escolas-2025`), fora do wheel PyPI e do pré-cache do Service Worker.

## [0.12.1] - 2026-12-25

### Alterado & Adicionado
- **Salário Mínimo 2027 definitivo (PR `#79`, `Refs #14`):** `src/estudante_br/data/2027-01.toml` atualizado (`provisional = false`) conforme **Decreto nº 13.219, de 23 de dezembro de 2026** (EC nº 141/2026): **R$ 1.743,00/mês**, **R$ 58,10/dia** e **R$ 8,30/hora** no divisor `210` a partir de 01/01/2027 (`R$ 8,72` no divisor `200` a partir de 16/12/2027); `scripts/bump_normative_2027.py` ganhou `--divisor-horario` e `--horario`. `default_competencia` permanece `"2026-12"` até 01/01/2027.
- **Virada 2027 — Onda 1 (`#77`, fecha `#74`) & Calendário SISU (PR `#70`):** referências oficiais ao **Edital MEC/SESu nº 98/2026** (SISU 2027: resultado ENEM 2026 em 18/01, inscrições 19–23/01, chamada regular 29/01, Lista de Espera 29/01–02/02), **Portaria MEC nº 169/2026** (Pé-de-Meia regular: 9ª/10ª parcelas e bônus de R$ 1.000 em 22/02–01/03/2027), **Editais MEC/SESu nº 88/2026 (ProUni)** e **nº 92/2026 (FIES)** e 2ª via Caixa (`sifesweb.caixa.gov.br`).
- **Virada 2027 — Onda 3 SEO/FAQ (PR `#80`, fecha `#76`):** `SITEMAP_LASTMOD` atualizado para `2026-12-25` e metadados/FAQ otimizados em `/sisu/`, `/cotas/`, `/fies/`, `/prouni/`, `/frequencia/` e `/tri-cronograma/` com datas 2027, documentação ProUni, 2ª via FIES Caixa, bônus Pé-de-Meia e limiares de renda pelo Decreto nº 13.219/2026.
- **Hub `ENEM & Vestibular` e rodapé (PRs `#71` e `#73`):** separação entre `ENEM & Vestibular (6)` e `Ensino Superior & Pós (6)` no hub e no rodapé, contadores dinâmicos (`Todas (27)`) e `syncHubFilterCounts()` em `web/js/app/meta.js`.
- **Boot modular (PR `#72`):** lazy-load de `hub-presets.js` e `state-forms.js` (`app.js` reduzido e fechamento estático reduzido em ~26 KB) com auto-wiring de todos os 24 formulários padrão.
- **Tipagem JS & ecossistema (`#78`, `e29aadf`, `35f2205`):** anotações JSDoc com `strictNullChecks`, checagem `tsc` no CI, atualização para `ecobr-kit v0.2.5` e links/navegação para `saude-br`.
- **Release & Service Worker:** bump sincronizado para `0.12.1` (`pyproject.toml`, `src/estudante_br/__init__.py`, `server.json`, `uv.lock`, `web/data/params.json`, `README.md`) e `CACHE_NAME` atualizado para `estudante-br-v0.12.1-eco1`.

## [0.12.0] - 2026-12-20

### Adicionado
- **WBS 15 (`#50`–`#53`, PR `#65`) — ProUni Completo, Vestibulares Seriados & Vagas Olímpicas:**
  - Motor e rota PWA `/prouni/` (`Lei nº 11.096/2005` e `Lei nº 14.350/2022`), calculadoras `/seriados/` (`PAS-UnB`, `PISM-UFJF`, `SSA-UPE`, `Provão Paulista`, `PSC-UFAM` — `seriados_regras.toml`) e catálogo/calendário `/olimpiadas/` (`OBMEP`, `OBF`, `OBI`, `ONHB`, `OBA` — `olimpiadas_vagas.toml`).
  - Comandos CLI `prouni`, `seriados`, `olimpiadas` e tools MCP/WebMCP `simular_prouni_elegibilidade`, `calcular_vestibular_seriado`, `consultar_vagas_olimpicas`.
- **WBS 16 (`#54`–`#57`, PR `#66`) — Vida Universitária, IES Privada & ABNT Offline:**
  - Rotas PWA `/cr-ira/` (CR/IRA/CRA, conversão de escalas e risco de jubilamento), `/extensao-acc/` (horas complementares e curricularização da extensão 10% — `Res. CNE/CES nº 7/2018`), `/ies-privada/` (`Lei nº 9.870/1999`, `Portaria MEC nº 1.095/2018`, `Lei nº 9.536/1997`) e `/abnt/` (gerador e validador `NBR 6023:2018`, `NBR 10520:2023`, `NBR 14724`).
  - Comandos CLI `cr-ira`, `extensao-acc`, `ies-privada`, `abnt` e tools MCP/WebMCP `calcular_cr_ira_e_jubilamento`, `avaliar_extensao_e_acc`, `auditar_direitos_ies_privada`, `gerar_e_validar_abnt`.
- **WBS 17 (`#58`–`#60`, PR `#67`) — Pós-Graduação, Bolsas CAPES/CNPq & Catálogo Sucupira:**
  - Motor de bolsas e direitos (`Portaria CAPES nº 133/2023` e `Lei nº 14.925/2024` — prorrogação de 180 dias por maternidade/paternidade), pipeline ETL [`etl/compile_sucupira_catalog.py`](etl/compile_sucupira_catalog.py), catálogo offline `sucupira_ppgs.toml` (PPGs conceito 3–7) e rota PWA `/pos-graduacao/`.
  - Comandos CLI `pos-bolsas`, `sucupira` e tools MCP/WebMCP `avaliar_pos_graduacao_bolsas`, `consultar_catalogo_sucupira`.
- **WBS 18 (`#61`–`#64`, PR `#68`) — Estudo TRI & Cronograma `.ics`, Acessibilidade em Provas & Creche/PNATE/PNAE:**
  - Estimador histórico acertos → faixa TRI (`tri_enem_faixas.toml`) e gerador de cronograma ponderado `.ics` (RFC 5545) em `/tri-cronograma/`, guia determinístico de atendimento especializado em provas (`Lei nº 13.872/2019`) em `/acessibilidade-provas/` e direitos de vaga em creche (`STF Tema 548`), transporte escolar (`PNATE`) e alimentação (`PNAE`) em `/creche-transporte/`.
  - Comandos CLI `tri-cronograma`, `acessibilidade-provas`, `creche-transporte` e tools MCP/WebMCP `estimar_tri_e_cronograma`, `consultar_acessibilidade_provas`, `avaliar_creche_transporte_merenda`.
- **Escala do PWA & Agentes:** 11 novas rotas (**27 módulos PWA**, 28 URLs no `sitemap.xml`, 27 cartões OG em `web/og/`) e 12 novas ferramentas (**36 tools MCP/WebMCP `read_only` Zero-PII**).

### Corrigido & Alterado
- **Hardening pós-revisão independente (UI/UX, Acessibilidade, Paridade & Segurança) nas ondas WBS 15–18:**
  - Paridade decimal exata (`BigInt` `ROUND_HALF_UP`) reforçada em `seriados.js`, `cr-ira.js` e `tri-cronograma.js`; validação estrita de datas/enums e `foldText` com desempate determinístico em `prouni.js`, `olimpiadas.js/.py`, `ies-privada.js`, `pos-graduacao.js` e `abnt`.
  - Correção de `DivisionUndefined` em `extensao_acc.py`, restrição de `direito_vaga_imediata` à rede pública `0–5` anos (`STF Tema 548`), `DTSTAMP`/`DTEND` RFC 5545 no `.ics`, padronização de `AVISO_LEGAL`/`AVISO_LEGAL_ESTUDO` em `web/js/money.js` e remoção de alegações imprecisas nos cards OG de `/abnt/`, `/tri-cronograma/` e `/creche-transporte/`.
  - Acessibilidade e UI: `<fieldset>/<legend>`, `.offer-top`/`.btn`, `num-input`, rótulos pt-BR, empty states, `try/catch` e anúncio `aria-live` na exportação `.ics`.
  - Regressão e qualidade: novos testes em `test_wbs15_review_regressions`, `test_wbs16_review_regressions`, `test_wbs17_review_regressions` e `test_wbs18_review_regressions`, além de correção de lint/format `ruff` em `tests/test_web_parity_and_qa.py`.
- **Release & Empacotamento:** bump sincronizado para `0.12.0` (`pyproject.toml`, `src/estudante_br/__init__.py`, `server.json`, `uv.lock`, `web/data/params.json`), `CACHE_NAME` do Service Worker atualizado para `estudante-br-v0.12.0-eco1` e inclusão dos 4 novos TOMLs (`seriados_regras.toml`, `olimpiadas_vagas.toml`, `sucupira_ppgs.toml`, `tri_enem_faixas.toml`) na verificação de conteúdo do wheel em `.github/workflows/release.yml`.

## [0.7.1] - 2026-12-15

### Adicionado
- **Criador Offline de Pacotes `.estudante-pack.json.gz` (`#36`, WBS 13.4):**
  - Nova aba **Criar Pacote** dentro de `/estudo/` ([`web/js/pack-builder.js`](web/js/pack-builder.js) + [`web/js/app.js`](web/js/app.js)) com formulário manual de questões, download de modelo e importação de planilhas **CSV** (`;` ou `,`), validação instantânea Zero-PII/LDA e compactação nativa via `CompressionStream('gzip')` para download e compartilhamento offline, além de botões individuais **Baixar `.json.gz`** e **Remover** na biblioteca local (`IndexedDB`).
- **Gerador de Prompt BYO-AI & Colagem Direta de JSON (`#37`, WBS 13.5):**
  - Painel **Gerar Pacote com sua IA (BYO-AI · Zero-PII)** no `/estudo/` que monta o prompt completo com o contrato v1.0 livre de direitos de terceiros e valida/importa JSON puro ou blocos ```` ```json ```` colados diretamente no navegador.
- **Guia de Bancos Abertos, `--fetch-hf` & Notebook Google Colab (`#38`, WBS 13.6):**
  - Refatoração de **Pacotes & Backup** para exibir guia prático de fontes compatíveis (`maritaca-ai/enem`, `HenriqueGodoy/Alvorada-bench`, `Tropic-AI/BLUEX-v2`) mesmo com biblioteca vazia.
  - Suporte a `--fetch-hf` (Hugging Face Datasets Server API sem dependências extras) em [`etl/packs/compile_pack.py`](etl/packs/compile_pack.py) e notebook zero-install [`notebooks/gerar_pacote_estudante_br.ipynb`](notebooks/gerar_pacote_estudante_br.ipynb) pronto para Google Colab.

## [0.7.0] - 2026-12-15

### Adicionado
- **Autoavaliador Zero-AI de Redação ENEM (`#35`, WBS 13.3):**
  - Novo motor [`src/estudante_br/estudo/redacao.py`](src/estudante_br/estudo/redacao.py) com paridade Python ↔ JS em [`web/js/redacao.js`](web/js/redacao.js) e rota PWA `/redacao/` implementando a Grade Oficial do INEP (C1–C5, `0–1000`), os 7 gatilhos objetivos de Nota Zero (<= 7 linhas, folha em branco, fuga ao tema, tipo não dissertativo, cópia integral dos motivadores, identificação e desrespeito), contagem dos 5 elementos obrigatórios da Proposta de Intervenção em C5 (`40` pts cada), **linter estrutural opcional apenas em RAM** (extensão em linhas, contagem de parágrafos, alerta de monobloco, conectivos interparágrafos em C4, marcas de 1ª pessoa/coloquialidade e repetição lexical em janela curta — bloqueado em URL/storage via `data-no-persist="true"`), cálculo do impacto exato na média ponderada do SISU e exportação anônima **Copiar Rubrica INEP (BYO-AI)**.
  - Nova tool MCP `avaliar_rubrica_redacao_enem`, comando CLI `estudante-br redacao` e registro WebMCP.
- **Especificação `.estudante-pack.json.gz`, Auditoria LDA & Compiladores Externos (`#26`, WBS 13.2):**
  - Contrato [`docs/PACK_SPEC.md`](docs/PACK_SPEC.md), validador rigoroso em [`src/estudante_br/estudo/packs.py`](src/estudante_br/estudo/packs.py) (`schema_version = "1.0"`, verificação SHA-256, `alt_text >= 20` caracteres para itens visuais segundo WCAG e atribuição `copyright_notice`/`source_license`), comando CLI `pack-validar`, resource MCP `estudante-br://estudo/pack-spec` e compiladores/auditoria LDA (Lei nº 9.610/1998) em [`etl/packs/`](etl/packs/compile_pack.py) — rejeitando `yunger7/enem-api` (GPL-2.0) e `BLUEX v1` sem licença explícita e mantendo **zero questões ou imagens de terceiros** no core e no wheel PyPI.
- **Simulado Offline Opt-In, Caderno de Erros & Revisão Espaçada SM-2 (`#16`, WBS 13.1):**
  - Agendador determinístico SuperMemo SM-2 ([`src/estudante_br/estudo/sm2.py`](src/estudante_br/estudo/sm2.py) ↔ [`web/js/estudo-sm2.js`](web/js/estudo-sm2.js)) com rota PWA `/estudo/` baseada em `IndexedDB` (`estudante_br_estudo_v1`), importação local `.estudante-pack.json.gz`, **pacote demonstrativo autoral MIT com 12 questões inéditas** em `web/data/demo-pack.estudante-pack.json.gz`, fila automática do Caderno de Erros (`qualidade < 3`), backup/restauração JSON anônima e limpeza completa pelo botão *"Apagar meus dados locais"*.
  - Nova tool MCP `calcular_revisao_sm2`, 7º MCP Prompt `preparar_redacao_e_revisao_enem`, comando CLI `revisao-sm2`, cartões OG dedicados (`web/og/redacao.png`, `web/og/estudo.png`) e **16 módulos PWA / 24 tools MCP & WebMCP**.

## [0.6.0] - 2026-12-15

### Adicionado
- **Social Sharing Cards (`#31`, WBS 12.1):**
  - Gerador determinístico [`scripts/generate_og_cards.py`](scripts/generate_og_cards.py) criando 14 cartões `og:image` / `twitter:image` dedicados (`1200×630` em `web/og/<slug>.png`) e textos `og:image:alt` por rota.
  - Novo módulo [`web/js/share-card.js`](web/js/share-card.js) para gerar **Cartões Visuais PNG Zero-PII 100% offline** no Canvas 2D (`1080×1080` WhatsApp/Stories e `1200×630` X/LinkedIn) com métricas anônimas, base legal e QR Code ISO/IEC 18004 embutido no modal de compartilhamento.
- **Busca & SEO Técnico (`#32`, WBS 12.2):**
  - Verificação Google Search Console ([`web/google92b539d17b95fd22.html`](web/google92b539d17b95fd22.html)), `<meta name="robots" ...>`, `<lastmod>` no `sitemap.xml` e `manifest.webmanifest` refinado.
  - Evolução de [`scripts/build_web_pages.py`](scripts/build_web_pages.py) para compilar todas as 14 rotas (`/<slug>/index.html`) já no HTML pré-JS (**SSR-ready**: `#hub-view` oculto, `#active-calc-bar` e `#panel-<slug>` abertos, `<noscript>` contextual e `JSON-LD @graph` com `WebApplication`, `BreadcrumbList` e `FAQPage` visível sincronizada em `#hub-faq` e `#route-faq`).
- **Fine-Tuning para Agentes de IA (`#33`, WBS 12.3):**
  - Referência completa [`web/llms-full.txt`](web/llms-full.txt) + [`web/llms.txt`](web/llms.txt) atualizado com matriz de roteamento (`estudante-br` × `direitos-br` × `mei-br`).
  - Servidor MCP (`src/estudante_br/mcp_server.py`) ampliado com instruções dos 3 catálogos, refinamento das descrições das 22 tools ("Use quando / Não use para") e **6 MCP Prompts (`@server.prompt`)**: `planejar_sisu_2027`, `checar_cotas_e_matricula`, `auditar_direitos_escola_basica`, `revisar_estagio_ou_aprendiz`, `escolher_tecnico_ou_eja` e `dossie_permanencia_pnaes`; espelhado em [`web/js/webmcp.js`](web/js/webmcp.js).
- **Estratégia SISU 1ª × 2ª Opção, Hardening ETL 2027 & Governança (`#34`, WBS 12.4):**
  - Planejador interativo **1ª × 2ª Opção & Lista de Espera** ([`avaliarEstrategiaDuasOpcoes`](web/js/sisu-simulador.js) + fixação de opções em `/sisu/`) alertando a regra oficial do MEC (convocação em qualquer opção impede Lista de Espera).
  - Auditoria ao vivo em 15/12/2026 confirmando `gov.br/mec/pt-br/sisu/relatorios` atualizado em `10/11/2025` (até planilhas 2025; sem cortes 2026 divulgados) e `sisu-api.sisu.mec.gov.br` em `HTTP 403` fora da janela ativa; [`etl/fetch_sisu_api.py`](etl/fetch_sisu_api.py) e [`.github/workflows/etl-sisu-snapshot.yml`](.github/workflows/etl-sisu-snapshot.yml) endurecidos com `--allow-closed-exit`, detecção de mudança via SHA-256 e PR automatizado.
  - Helper determinístico [`scripts/bump_normative_2027.py`](scripts/bump_normative_2027.py) para finalizar `2027-01.toml` em 1 comando após Decreto do Salário Mínimo 2027, além de [`CONTRIBUTING.md`](CONTRIBUTING.md) e templates Zero-PII em `.github/ISSUE_TEMPLATE/`.

## [0.5.0] - 2026-12-14

### Adicionado
- **Hub Inteligente, Controle de Fonte, Triagem & Cenários (`#27`, WBS 11.1):**
  - Substituição da faixa horizontal de 14 abas pelo modelo de Hub estilo `direitos-br` (busca instantânea, triagem guiada em 5 cenários práticos, 8 cenários prontos de 1 clique, filtro por 4 categorias em cards de 2 colunas e barra sticky `#active-calc-bar` com `← Todos os módulos (14)`, breadcrumb, `Ver resultado ↓` e `<select>` agrupado).
  - Controle persistente de tamanho de fonte (`A−`, `A`, `A+`) via `data-font-scale` (`sm`/`md`/`lg`/`xl`) e links diretos para `direitos-br` e `mei-br` no cabeçalho e rodapé.
- **Dossiê A4, Copiar Resumo, Texto para Protocolo, Link/QR Offline & `.ics` (`#28`, WBS 11.2):**
  - Novos módulos [`web/js/report-tools.js`](web/js/report-tools.js), [`web/js/share-state.js`](web/js/share-state.js) e [`web/js/qrcode.js`](web/js/qrcode.js) (ISO/IEC 18004 SVG puro sem dependências) montando barra de ações em todos os 14 módulos: **Imprimir Dossiê (A4)** (com cabeçalho de parâmetros + QR opcional), **Copiar Resumo**, **Texto para Protocolo** com 14 minutas formais (SISU/Fala.BR, Heteroidentificação, CPSA/Caixa, PRAE, IF/ETEC, EJA/INEP, Direção Escolar/SEDUC/Conselho Tutelar/MP, PROCON e MTE/MPT), **Compartilhar Link/QR** exclusivamente via `#fragmento` (nunca `?query`, validado Zero-PII) e exportação da agenda estudantil 2027 (`.ics`).
- **Perfil Compartilhado Zero-PII, Sugestões Contextuais & WebMCP (`#29`, WBS 11.3):**
  - [`web/js/shared-state.js`](web/js/shared-state.js) reaproveitando `uf`, `renda_familiar`, `pessoas_familia`, `cadunico`, `escola_publica`, `pcd` e `idade` entre os formulários via `sessionStorage` (limpo no botão *"Apagar meus dados locais"*).
  - Faixa pós-resultado `#companion-links-slot` com atalhos internos de próximo passo e links contextuais para `direitos-br` e `mei-br`.
  - Adaptador WebMCP [`web/js/webmcp.js`](web/js/webmcp.js) registrando as **22 ferramentas `read_only` Zero-PII** diretamente no navegador (`navigator.modelContext`).
- **SEO, Cartão Social OG & QA (`#30`, WBS 11.4):**
  - Imagem social `web/og-image.png` (`1200×630`), metadados `og:image` / `twitter:card` (reescritos por rota no [`build_web_pages.py`](scripts/build_web_pages.py)), `JSON-LD WebApplication`, atalhos em [`manifest.webmanifest`](web/manifest.webmanifest) e cobertura completa de testes Node 22 + Browser QA desktop/mobile.

## [0.4.0] - 2026-12-14

### Adicionado
- **Qualidade Superior e-MEC/INEP & Docs por IES (`#15`, WBS 10.1):**
  - Enriquecimento do catálogo SISU (`sisu-catalog.json.gz`, `436.833 bytes`) com conceitos oficiais **ENADE**, **CPC** e **IGC** (e equivalentes Enamed), cálculo de `qualidade_emec` + status neutro para cursos `SC` (`sem conceito`), filtro opcional `ocultar_alerta_regularidade` que preserva cursos `SC` e exposição de `documentacao_ies` / `url_documentacao_ies` por instituição no motor Python, JS, CLI (`sisu`) e PWA (`/sisu/`).
- **Catálogo Offline Rede Federal & Cursos Técnicos (`#24`, WBS 10.2):**
  - Novo módulo [`src/estudante_br/tecnico/catalogo.py`](src/estudante_br/tecnico/catalogo.py) + paridade PWA (`/catalogo-tecnico/`) com catálogo compilado da CNCT 5ª ed. / PNP / Rede Federal (`tecnico-catalog.json.gz`, `17.461` ofertas em `7.080` escolas e `27` UFs), referência de demanda ETEC e ferramentas `catalogo-tecnico` (CLI) e `consultar_catalogo_tecnico` + resource `estudante-br://catalogo-tecnico/manifesto` (MCP).
- **Catálogo Particionado por UF de Escolas de Educação Básica (`#25`, WBS 10.3):**
  - Novo módulo [`src/estudante_br/basica/escolas.py`](src/estudante_br/basica/escolas.py) + rota PWA (`/escolas/`) compilando Censo Escolar 2024 + IDEB 2025 em **27 *shards* estaduais** (`181.065` escolas ativas) publicados separadamente na release `data-escolas-2025` (fora do wheel PyPI e do pré-cache do Service Worker), com verificação SHA-256 (`SubtleCrypto` / `hashlib`), descompressão nativa (`DecompressionStream`), cache sob demanda (`Cache API`), CLI (`escolas` e `update-data --catalog`), MCP (`buscar_escolas_educacao_basica` + resource `estudante-br://catalogo-escolas/manifesto`) e workflow automatizado [`etl-catalogs.yml`](.github/workflows/etl-catalogs.yml).

## [0.1.0] - 2026-12-14

### Adicionado
- **Núcleo Normativo & Zero-PII (`src/estudante_br/core/`):**
  - Modelos estritos (`StrictZeroPIIModel`) com bloqueio de chaves e padrões de CPF, NIS, número de inscrição do ENEM, RG, matrícula e e-mail.
  - Aritmética decimal exata (`Decimal`, `ROUND_HALF_UP`), citações estruturadas (`LegalCitation`) e carregador versionado de tabelas TOML (`2026-12.toml`, `2027-01.toml` provisório, `cotas_checklists.toml`, `passe_livre_guia.toml`).
  - Gerenciador de snapshots do SISU (`snapshot.py`) com verificação SHA-256 e fallback automático ao catálogo embutido no wheel.
- **Pipeline ETL & Catálogo SISU Compacto (`etl/`):**
  - Compilador de planilhas oficiais MEC (SISU 2024–2025) e ingestor `sisu-api.sisu.mec.gov.br` (`fetch_sisu_api.py`), gerando catálogo nacional compacto (`6.863` ofertas, `26` UFs, `124` IES, `400.476 bytes`) + workflow sazonal `etl-sisu-snapshot.yml`.
- **7 Motores Determinísticos:**
  - `simular_sisu_multi_enem`: seleção automática da melhor média ponderada elegível entre ENEM 2024, 2025 e 2026 por oferta, descarte de treineiro/redação zero, desempate oficial MEC, bônus regional apenas na AC (alerta ADI 7486) e selo Pé-de-Meia Licenciaturas.
  - `classificar_cotas_sisu`: Lei nº 14.723/2023, 9 modalidades em cascata (`1º AC`), matriz 8×7 de remanejamento e checklist documental de matrícula.
  - `simular_fies_financeiro`: FIES Regular vs. FIES Social, Compromisso FIES (Res. CG-Fies nº 63/2025), ProUni 50% + FIES 50% e teto de amortização de 13%.
  - `verificar_pnaes_e_acumulo_bolsas`: PNAES (Lei nº 14.914/2024), PBP, matriz completa de acúmulo (PIBIC/CNPq, PIBID/CAPES, Pé-de-Meia Licenciaturas, Pós CAPES, Estágio, CLT) e alertas CadÚnico/Bolsa Família/BPC.
  - `calcular_direitos_estagio`: Lei nº 11.788/2008 + 14.913/2024, limites de jornada, redução em provas, recesso proporcional e detector de 8 sinais de vínculo CLT.
  - `calcular_direitos_aprendiz`: CLT arts. 428–433, salário-hora mínimo, FGTS 2%, férias escolares e impacto BPC vs. Bolsa Família.
  - `consultar_meia_entrada_e_passe_livre`: CIE/DNE presencial/EaD, ID Jovem e guia estadual/municipal de Passe Livre.
- **Interfaces:**
  - CLI `click` (`estudante-br`) e servidor MCP SDK v2 `stdio` (`estudante-br serve` / `estudante-br-mcp`) com 7 tools read-only e 2 resources.
  - PWA estático 100% offline (`web/`) com pré-cache completo do catálogo SISU via Service Worker (`DecompressionStream`), paridade 100% Python ↔ JS validada por testes automatizados, CSP estrita e acessibilidade WAI-ARIA.
