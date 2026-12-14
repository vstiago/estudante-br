# Changelog

Todas as mudanças relevantes deste projeto seguem [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e Versionamento Semântico (`SemVer`).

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
