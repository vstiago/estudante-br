# Árvore WBS (Work Breakdown Structure) — `estudante-br`

> **Visão de Roadmap:** MVP **`v0.1.0`** entregue (14/12/2026) antes do resultado do ENEM 2026 (`18/01/2027`), seguido pelo patch normativo **`v0.1.1` (`Normativa 2027-01`)** e pela expansão modular para **toda a jornada educacional brasileira** — Ensino Técnico/IFs & EJA (`v0.2.0`), Educação Básica & Direitos Escolares (`v0.3.0`), Catálogos Oficiais & Qualidade INEP/e-MEC/CNCT (`v0.4.0`), Paridade UX / Hub Inteligente / Dossiê / Link+QR / WebMCP (`v0.5.0`) e Estudo Offline Opt-In com SM-2 (`v0.6.0`).

---

## Decisões Arquiteturais Aprovadas

1. **Repositório & Gestão:** Repositório público [`vstiago/estudante-br`](https://github.com/vstiago/estudante-br) sob licença **MIT**, estruturado nesta árvore WBS e rastreado via Milestones (`#1`–`#7`) + Issues no GitHub.
2. **Catálogo SISU no PWA (Opção A):** Distribuição de catálogo compacto **Brasil inteiro** (~400 KB comprimido via `gzip` + *string interning*) pré-cacheado pelo Service Worker (`DecompressionStream` nativo no navegador), eliminando DuckDB-Wasm e permitindo busca nacional offline em < 10 ms.
3. **Empacotamento no PyPI (`uvx estudante-br`):** Snapshot mais recente embutido diretamente no wheel Python (~859 KB com todos os catálogos leves) para funcionar **100% offline logo após a instalação**, com atualização opt-in via `estudante-br update-data` validada por SHA-256 nos GitHub Releases (e fallback automático via `releases.atom`).
4. **Série Histórica Inicial:** Lançamento `v0.1.0` com cortes oficiais do **SISU 2024 + SISU 2025** combinados às vagas e pesos oficiais compilados (`6.863` ofertas / `124` IES / `26` UFs), atualizado em `v0.1.1` com o Decreto do Salário Mínimo 2027 e a oferta viva da `sisu-api.sisu.mec.gov.br` assim que o MEC abrir a edição 2027.
5. **Escopo `v0.1.0` vs. Expansão Modular (`v0.2.0`–`v0.6.0`):** `v0.1.0` entregue com 7 ferramentas MCP `read_only`, CLI `click`, PWA offline e paridade Python (`Decimal`) ↔ JS (`BigInt`). Regras determinísticas puras avançaram em `v0.2.0` e `v0.3.0`, catálogos INEP/CNCT/e-MEC em `v0.4.0`, paridade UX completa com `direitos-br`/`mei-br` em `v0.5.0` e módulo opt-in de simulados externos com auditoria LDA em `v0.6.0`.
6. **Expansão para Toda a Jornada Educacional & Fronteira Limpa com `direitos-br`:**

| Projeto | Responsabilidade na Jornada Educacional (Fronteira Limpa) |
|---|---|
| [`vstiago/direitos-br`](https://github.com/vstiago/direitos-br) | **Elegibilidade socioeconômica & renda:** CadÚnico, Bolsa Família, Pé-de-Meia (Regular/EJA/Licenciaturas como benefício financeiro), ID Jovem, Isenção de taxa ENEM/ENCCEJA e BPC/CLT/MEI. |
| [`vstiago/estudante-br`](https://github.com/vstiago/estudante-br) | **Seleção/acesso, certificação, vida acadêmica, direitos escolares & catálogos oficiais:** SISU Multi-ENEM, ProUni/FIES financeiro, Cotas Lei 14.723 (Superior + Técnico Federal), Partiu IF, Vestibulinho ETEC, ENCCEJA + Certificação ENEM, Frequência multi-regra (60%/75%/80%), Corte etário (31/03), Material escolar, AEE/Inclusão, Lei 15.100, Escola Privada, PNAES/Estágio/Aprendiz/Meia-Entrada e catálogos INEP/CNCT/e-MEC. |

7. **Navegação Hub Inteligente no PWA (`v0.5.0+`):** Evolução das abas horizontais para o modelo de **Hub inicial estilo `direitos-br`** (busca instantânea, triagem guiada por situação, cenários prontos de 1 clique, filtro por categoria, controle de tamanho da fonte `A−/A/A+`, dossiê A4 imprimível, texto formal para protocolo em 14 canais, link via `#fragmento` + QR Code ISO/IEC 18004 offline, calendário `.ics`, perfil compartilhado Zero-PII e WebMCP), preservando todas as URLs canônicas (`/sisu/`, `/cotas/`, etc.) com barra compacta `#active-calc-bar`.
8. **Estratégia de Catálogos (`v0.4.0`):** Catálogo único nacional `.json.gz` para **SISU** e **Rede Federal / CNCT / Demanda ETEC** (poucos milhares de registros) vs. snapshots `.json.gz` **particionados por UF sob demanda** para **Escolas de Educação Básica** (Censo Escolar + IDEB INEP, ~181 mil estabelecimentos), cacheando no Service Worker e na CLI (`--uf <UF>`) apenas o estado consultado.

---

## Árvore Hierárquica WBS

> Legenda: `✅` Concluído | `⏳` Janela oficial 2027 | `📋` Planejado

```text
estudante-br
├── 1. Fundação, Contratos & Parâmetros Normativos [M1: v0.1.0 ✅]
│   ├── 1.1 Scaffolding, Empacotamento Enxuto (uv), Zero-PII & CI Determinístico .......... [#1 ✅]
│   └── 1.2 Parâmetros Versionados em TOML (2026-12 / 2027-01), Checklists & Guias ....... [#2 ✅]
│
├── 2. Pipeline ETL SISU & Distribuição de Snapshots [M1: v0.1.0 ✅]
│   ├── 2.1 Compilação XLSX Histórico (2024–2025) & Catálogo Embutido no PyPI ............ [#3 ✅]
│   └── 2.2 Ingestor sisu-api.sisu.mec.gov.br, Workflow Sazonal & `update-data` .......... [#4 ✅]
│
├── 3. Acesso ao Ensino Superior (SISU / Cotas / FIES) [M1: v0.1.0 ✅]
│   ├── 3.1 Motor Multi-ENEM SISU 2027 (2024/2025/2026), Pesos, Mínimos & Pé-de-Meia ..... [#5 ✅]
│   ├── 3.2 Nova Lei de Cotas (Lei 14.723/2023), Cascata (1º AC) & Checklist Matrícula ... [#6 ✅]
│   └── 3.3 Simulador Financeiro FIES / FIES Social (Res. 63/2025) & ProUni 50%+FIES 50% . [#7 ✅]
│
├── 4. Permanência Estudantil, Primeiro Emprego & Benefícios [M1: v0.1.0 ✅]
│   ├── 4.1 PNAES (Lei 14.914/2024) & Matriz de Acúmulo de Bolsas + CadÚnico/PBF ......... [#8 ✅]
│   ├── 4.2 Lei do Estágio (Lei 11.788/2008): Jornada, Recesso & Fraude -> CLT ........... [#9 ✅]
│   └── 4.3 Jovem Aprendiz (CLT 428 / BPC vs. PBF) & Meia-Entrada (CIE/DNE) / Passe Livre . [#10 ✅]
│
├── 5. Interfaces de Usuário & Agentes v0.1 [M1: v0.1.0 ✅]
│   ├── 5.1 CLI (`click`) & Servidor MCP v2 (`stdio`, 7 tools read-only) + Zero-PII ...... [#11 ✅]
│   └── 5.2 PWA 100% Offline (Opção A Brasil Inteiro), CSP Estrita & WAI-ARIA ............ [#12 ✅]
│
├── 6. Qualidade & Publicação Inicial [M1: v0.1.0 ✅]
│   └── 6.1 QA E2E (Mobile/Offline/Zero-PII), GitHub Pages, PyPI & MCP Registry .......... [#13 ✅]
│
├── 7. Janela Oficial Janeiro/2027 [M2: v0.1.1 / Normativa 2027-01 ⏳]
│   └── 7.1 Decreto Salário Mínimo 2027 & Snapshot Oficial Oferta SISU 2027 (sisu-api) ... [#14 ⏳]
│
├── 8. Acesso Técnico, EJA & Navegação Multi-Perfil [M3: v0.2.0 ✅]
│   ├── 8.1 Técnico Federal (Cotas IFs Lei 14.723), `Partiu IF` & ETEC Pontuação Acrescida [#17 ✅]
│   ├── 8.2 EJA & Certificação: ENCCEJA, ENEM (Portaria INEP 7/2026) & Rotas EJA/PROEJA .. [#18 ✅]
│   └── 8.3 Navegação Multi-Perfil no PWA, CLI, MCP v0.2 & Publicação (`v0.2.0`) .......... [#19 ✅]
│
├── 9. Educação Básica, Frequência & Direitos Escolares [M4: v0.3.0 ✅]
│   ├── 9.1 Calculadora Faltas (60%/75%/80%), Afastamentos & Novo Ensino Médio (Lei 14.945) [#20 ✅]
│   ├── 9.2 Corte Etário (31/03), Direito à Vaga, Inclusão/AEE (LBI) & Lei 15.100/2025 ... [#21 ✅]
│   ├── 9.3 Auditor Lista de Material (Lei 12.886/2013) & Escudo Escola Privada (Lei 9.870) [#22 ✅]
│   └── 9.4 Trilha Educação Básica no PWA, CLI, MCP v0.3 & Publicação (`v0.3.0`) .......... [#23 ✅]
│
├── 10. Catálogos Oficiais & Indicadores de Qualidade [M5: v0.4.0 ✅]
│   ├── 10.1 Qualidade Superior e-MEC/INEP (ENADE/CPC/IGC), Cortes 2026/27 & Docs por IES [#15 ✅]
│   ├── 10.2 Catálogo Offline Rede Federal & Técnicos (CNCT 5ª ed., PNP & Demanda ETEC) ... [#24 ✅]
│   └── 10.3 Catálogo Particionado por UF de Escolas Básicas (Censo Escolar + IDEB/INEP) .. [#25 ✅]
│
├── 11. Paridade UX, Dossiê/Protocolo, Link+QR & WebMCP [M7: v0.5.0 ✅]
│   ├── 11.1 Hub Inteligente (direitos-br), Fonte (A−/A/A+), Triagem & Cenários .......... [#27 ✅]
│   ├── 11.2 Dossiê A4, Copiar Resumo, Protocolo (14 canais), Link/QR & Calendário .ics .. [#28 ✅]
│   ├── 11.3 Perfil Compartilhado Zero-PII, Links direitos-br/mei-br & WebMCP .......... [#29 ✅]
│   └── 11.4 SEO/OG Image, Manifest PWA, Testes QA & Release (`v0.5.0`) .................. [#30 ✅]
│
└── 12. Estudo Offline Opt-In & Pacotes de Questões [M6: v0.6.0 📋]
    ├── 12.1 Motor Simulado, Caderno de Erros & SM-2 Offline (ENEM, ENCCEJA, Vestibulinhos) [#16 📋]
    └── 12.2 Spec & Compilador `.estudante-pack.json.gz` (ENCCEJA/Vestibulinhos + LDA) ... [#26 📋]
```

---

## Matriz Completa de Pacotes de Trabalho (Issues)

| WBS | Issue | Status | Título | Milestone | Prioridade | Dependências |
|---|---|---|---|---|---|---|
| **1.1** | [#1](https://github.com/vstiago/estudante-br/issues/1) | ✅ | Scaffolding do Repositório, Empacotamento Enxuto (`uv` / Python `>=3.12`) & CI Determinístico | `v0.1.0` | Alta | — |
| **1.2** | [#2](https://github.com/vstiago/estudante-br/issues/2) | ✅ | Parâmetros Normativos Versionados em TOML (`2026-12.toml`, `2027-01.toml`, Checklists & Guias) | `v0.1.0` | Alta | [#1](https://github.com/vstiago/estudante-br/issues/1) |
| **2.1** | [#3](https://github.com/vstiago/estudante-br/issues/3) | ✅ | Pipeline ETL SISU Histórico (2024–2025) & Catálogo Compacto com String Interning Embutido no PyPI | `v0.1.0` | Alta | [#1](https://github.com/vstiago/estudante-br/issues/1) |
| **2.2** | [#4](https://github.com/vstiago/estudante-br/issues/4) | ✅ | Ingestor Oficial `sisu-api.sisu.mec.gov.br`, Workflow ETL Sazonal (GitHub Releases) & Comando `update-data` | `v0.1.0` | Alta | [#3](https://github.com/vstiago/estudante-br/issues/3) |
| **3.1** | [#5](https://github.com/vstiago/estudante-br/issues/5) | ✅ | Motor Multi-ENEM SISU 2027 (ENEM 2024/2025/2026), Pesos, Notas Mínimas, Desempate & Selo Pé-de-Meia Licenciaturas | `v0.1.0` | Alta | [#2](https://github.com/vstiago/estudante-br/issues/2), [#3](https://github.com/vstiago/estudante-br/issues/3) |
| **3.2** | [#6](https://github.com/vstiago/estudante-br/issues/6) | ✅ | Motor da Nova Lei de Cotas (`Lei 14.723/2023`), Concorrência em Cascata & Checklist Documental de Matrícula | `v0.1.0` | Alta | [#2](https://github.com/vstiago/estudante-br/issues/2) |
| **3.3** | [#7](https://github.com/vstiago/estudante-br/issues/7) | ✅ | Simulador Financeiro FIES / FIES Social (`Res. CG-Fies 63/2025`) & Combo ProUni 50% + FIES 50% | `v0.1.0` | Média | [#2](https://github.com/vstiago/estudante-br/issues/2) |
| **4.1** | [#8](https://github.com/vstiago/estudante-br/issues/8) | ✅ | PNAES (`Lei 14.914/2024`) & Matriz Determinística de Acúmulo de Bolsas + Alerta CadÚnico/Bolsa Família | `v0.1.0` | Alta | [#2](https://github.com/vstiago/estudante-br/issues/2) |
| **4.2** | [#9](https://github.com/vstiago/estudante-br/issues/9) | ✅ | Calculadora da Lei do Estágio (`Lei 11.788/2008` + `14.913/2024`) & Checklist de Sinais de Fraude CLT | `v0.1.0` | Alta | [#2](https://github.com/vstiago/estudante-br/issues/2) |
| **4.3** | [#10](https://github.com/vstiago/estudante-br/issues/10) | ✅ | Calculadora Jovem Aprendiz (`Lei 10.097/2000` / CLT 428) & Guia Meia-Entrada (`Lei 12.933/2013`) / Passe Livre | `v0.1.0` | Média | [#2](https://github.com/vstiago/estudante-br/issues/2) |
| **5.1** | [#11](https://github.com/vstiago/estudante-br/issues/11) | ✅ | CLI (`click`) & Servidor MCP v2 (`stdio`) com 7 Tools Read-Only + Guarda Zero-PII | `v0.1.0` | Alta | [#4](https://github.com/vstiago/estudante-br/issues/4)–[#10](https://github.com/vstiago/estudante-br/issues/10) |
| **5.2** | [#12](https://github.com/vstiago/estudante-br/issues/12) | ✅ | PWA 100% Offline (Opção A: Catálogo Brasil Inteiro Pré-Cacheado), Zero-PII Estrito & Acessibilidade WAI-ARIA | `v0.1.0` | Alta | [#3](https://github.com/vstiago/estudante-br/issues/3), [#5](https://github.com/vstiago/estudante-br/issues/5)–[#10](https://github.com/vstiago/estudante-br/issues/10) |
| **6.1** | [#13](https://github.com/vstiago/estudante-br/issues/13) | ✅ | QA End-to-End (Mobile/Offline/Zero-PII), GitHub Pages, PyPI & Official MCP Registry (`v0.1.0`) | `v0.1.0` | Alta | [#11](https://github.com/vstiago/estudante-br/issues/11), [#12](https://github.com/vstiago/estudante-br/issues/12) |
| **7.1** | [#14](https://github.com/vstiago/estudante-br/issues/14) | ⏳ | Atualização Normativa 2027: Decreto do Salário Mínimo 2027 & Snapshot Oficial Oferta SISU 2027 (`sisu-api`) | `v0.1.1 / Normativa 2027-01` | Alta | [#4](https://github.com/vstiago/estudante-br/issues/4), [#13](https://github.com/vstiago/estudante-br/issues/13) |
| **8.1** | [#17](https://github.com/vstiago/estudante-br/issues/17) | ✅ | Acesso Técnico Federal & Vestibulinhos: Cotas IFs/CEFET/CPII (`Lei 14.723`), `Partiu IF` & ETEC Pontuação Acrescida | `v0.2.0` | Alta | [#2](https://github.com/vstiago/estudante-br/issues/2), [#6](https://github.com/vstiago/estudante-br/issues/6), [#13](https://github.com/vstiago/estudante-br/issues/13) |
| **8.2** | [#18](https://github.com/vstiago/estudante-br/issues/18) | ✅ | EJA & Certificação Acelerada: ENCCEJA, Certificação ENEM (`Portaria INEP 7/2026`) & Orientador de Rotas EJA | `v0.2.0` | Alta | [#2](https://github.com/vstiago/estudante-br/issues/2), [#13](https://github.com/vstiago/estudante-br/issues/13) |
| **8.3** | [#19](https://github.com/vstiago/estudante-br/issues/19) | ✅ | Navegação Multi-Perfil no PWA, CLI, MCP v0.2 & Publicação (`v0.2.0`) | `v0.2.0` | Alta | [#17](https://github.com/vstiago/estudante-br/issues/17), [#18](https://github.com/vstiago/estudante-br/issues/18) |
| **9.1** | [#20](https://github.com/vstiago/estudante-br/issues/20) | ✅ | Calculadora Multi-Regra de Faltas (`60%/75%/80%`), Afastamentos Legais & Novo Ensino Médio (`Lei 14.945/2024`) | `v0.3.0` | Alta | [#2](https://github.com/vstiago/estudante-br/issues/2), [#19](https://github.com/vstiago/estudante-br/issues/19) |
| **9.2** | [#21](https://github.com/vstiago/estudante-br/issues/21) | ✅ | Corte Etário (`31/03`), Direito à Vaga, Inclusão/AEE (LBI) & Lei dos Celulares (`Lei 15.100/2025`) | `v0.3.0` | Alta | [#2](https://github.com/vstiago/estudante-br/issues/2), [#19](https://github.com/vstiago/estudante-br/issues/19) |
| **9.3** | [#22](https://github.com/vstiago/estudante-br/issues/22) | ✅ | Auditor de Lista de Material Escolar (`Lei 12.886/2013`) & Escudo Escola Privada (`Lei 9.870/1999`) | `v0.3.0` | Alta | [#2](https://github.com/vstiago/estudante-br/issues/2), [#19](https://github.com/vstiago/estudante-br/issues/19) |
| **9.4** | [#23](https://github.com/vstiago/estudante-br/issues/23) | ✅ | Trilha Educação Básica no PWA, CLI, MCP v0.3 & Publicação (`v0.3.0`) | `v0.3.0` | Alta | [#20](https://github.com/vstiago/estudante-br/issues/20), [#21](https://github.com/vstiago/estudante-br/issues/21), [#22](https://github.com/vstiago/estudante-br/issues/22) |
| **10.1** | [#15](https://github.com/vstiago/estudante-br/issues/15) | ✅ | Qualidade Ensino Superior: e-MEC / INEP (ENADE, CPC & IGC), Cortes SISU 2026/2027 & Checklist por IES (`ds_documentacao`) | `v0.4.0` | Média | [#14](https://github.com/vstiago/estudante-br/issues/14) |
| **10.2** | [#24](https://github.com/vstiago/estudante-br/issues/24) | ✅ | Catálogo Offline Rede Federal & Cursos Técnicos (CNCT 5ª ed., Plataforma Nilo Peçanha & Demanda ETEC) | `v0.4.0` | Média | [#17](https://github.com/vstiago/estudante-br/issues/17), [#19](https://github.com/vstiago/estudante-br/issues/19) |
| **10.3** | [#25](https://github.com/vstiago/estudante-br/issues/25) | ✅ | Catálogo Particionado por UF de Escolas de Educação Básica (Censo Escolar + IDEB / INEP) | `v0.4.0` | Média | [#23](https://github.com/vstiago/estudante-br/issues/23) |
| **11.1** | [#27](https://github.com/vstiago/estudante-br/issues/27) | ✅ | Hub Inteligente (`direitos-br`), Controle de Fonte (`A−/A/A+`), Triagem, Cenários & Links Ecossistema | `v0.5.0` | Alta | [#25](https://github.com/vstiago/estudante-br/issues/25) |
| **11.2** | [#28](https://github.com/vstiago/estudante-br/issues/28) | ✅ | Dossiê A4 Imprimível, Copiar Resumo, Texto para Protocolo (14 canais), Link/QR Offline & Calendário `.ics` | `v0.5.0` | Alta | [#27](https://github.com/vstiago/estudante-br/issues/27) |
| **11.3** | [#29](https://github.com/vstiago/estudante-br/issues/29) | ✅ | Perfil Compartilhado Zero-PII (`shared-state`), Sugestões Contextuais & `WebMCP` no Navegador | `v0.5.0` | Alta | [#27](https://github.com/vstiago/estudante-br/issues/27) |
| **11.4** | [#30](https://github.com/vstiago/estudante-br/issues/30) | ✅ | SEO/OG Image (`1200×630`), Manifest PWA, Testes Paridade/QA & Publicação (`v0.5.0`) | `v0.5.0` | Alta | [#27](https://github.com/vstiago/estudante-br/issues/27)–[#29](https://github.com/vstiago/estudante-br/issues/29) |
| **12.1** | [#16](https://github.com/vstiago/estudante-br/issues/16) | 📋 | Módulo Opt-In de Simulado, Caderno de Erros & Revisão Espaçada (SM-2) Offline via Pacotes Externos (ENEM, ENCCEJA & Vestibulinhos) | `v0.6.0` | Média | [#13](https://github.com/vstiago/estudante-br/issues/13) |
| **12.2** | [#26](https://github.com/vstiago/estudante-br/issues/26) | 📋 | Especificação & Compilador de Pacotes Abertos de Questões (`.estudante-pack.json.gz`, ENCCEJA, Vestibulinhos & Auditoria LDA) | `v0.6.0` | Média | [#16](https://github.com/vstiago/estudante-br/issues/16) |

---

## Cronograma de Versões & Ondas

| Versão / Milestone | Janela Alvo | Status | Pacotes WBS | Entregável Principal |
|---|---|---|---|---|
| **`v0.1.0` — MVP Pré-ENEM/SISU 2027** | Dez/2026 (entregue em 14/12/2026) | ✅ Entregue | `#1`–`#13` (`WBS 1`–`6`) | Motor Multi-ENEM SISU, Cotas `14.723`, FIES, PNAES/Bolsas, Estágio, Aprendiz, Meia-Entrada, CLI, MCP `stdio`, PWA 100% offline, PyPI & MCP Registry |
| **`v0.1.1 / Normativa 2027-01`** | Dez/2026–18/01/2027 | ⏳ Aguardando MEC/DOU | `#14` (`WBS 7.1`) | SM 2027 definitivo em `2027-01.toml` (`provisional = false`) + snapshot oficial oferta SISU 2027 via `sisu-api` |
| **`v0.2.0` — Técnico, EJA & UX Multi-Perfil** | Dez/2026 (entregue em 14/12/2026) | ✅ Entregue | `#17`–`#19` (`WBS 8.1`–`8.3`) | Cotas Técnico Federal (`14.723`), `Partiu IF`, Pontuação Acrescida ETEC, Verificador ENCCEJA + Certificação ENEM (`Portaria 7/2026`), Rotas EJA/PROEJA, PWA Multi-Perfil (9 módulos) e 12 tools MCP |
| **`v0.3.0` — Educação Básica & Direitos Escolares** | Dez/2026 (entregue em 14/12/2026) | ✅ Entregue | `#20`–`#23` (`WBS 9.1`–`9.4`) | Calculadora Faltas (`60%/75%/80%`) + Afastamentos + Novo Ensino Médio (`14.945`), Corte Etário (`31/03`) + AEE/LBI + Lei Celular (`15.100`), Auditor Lista Material (`12.886`), Escola Privada (`9.870`), PWA (12 módulos) e 20 tools MCP |
| **`v0.4.0` — Catálogos Oficiais & Qualidade** | Dez/2026 (entregue em 14/12/2026) | ✅ Entregue | `#15`, `#24`, `#25` (`WBS 10.1`–`10.3`) | Qualidade Superior e-MEC/INEP (ENADE/CPC/IGC + Docs por IES), Catálogo Técnico/Rede Federal (CNCT 5ª ed. + PNP + Demanda ETEC) e 27 *shards* por UF de Escolas Básicas (`data-escolas-2025` com Censo 2024 + IDEB 2025) |
| **`v0.5.0` — Paridade UX, Dossiê/Protocolo, Link+QR & WebMCP** | Dez/2026 (entregue em 14/12/2026) | ✅ Entregue | `#27`–`#30` (`WBS 11.1`–`11.4`) | Hub estilo `direitos-br`, controle de fonte (`A−/A/A+`), triagem, 8 cenários, perfil compartilhado Zero-PII, Dossiê A4, Texto para Protocolo (14 canais), Link/QR offline, `.ics`, `direitos-br`/`mei-br` contextual, WebMCP e SEO/OG |
| **`v0.6.0` — Estudo Offline Opt-In (SM-2)** | Mai–Jun/2027 | 📋 Planejada | `#16`, `#26` (`WBS 12.1`–`12.2`) | Simulado offline + Caderno de Erros zero-PII + Revisão Espaçada SM-2 + especificação `.estudante-pack.json.gz` com auditoria LDA (ENEM, ENCCEJA, Vestibulinhos) |
