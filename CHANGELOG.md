# Changelog

Todas as mudanças relevantes deste projeto seguem [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e Versionamento Semântico (`SemVer`).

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
