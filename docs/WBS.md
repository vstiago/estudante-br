# Árvore WBS (Work Breakdown Structure) — `estudante-br`

> **Visão de Roadmap:** MVP **`v0.1.0`** entregue (14/12/2026) antes do resultado do ENEM 2026 (`18/01/2027`), expandido para **toda a jornada educacional brasileira** — Ensino Técnico/IFs & EJA (`v0.2.0`), Educação Básica & Direitos Escolares (`v0.3.0`), Catálogos Oficiais & Qualidade INEP/e-MEC/CNCT (`v0.4.0`), Paridade UX / Hub Inteligente / Dossiê / Link+QR / WebMCP (`v0.5.0`), **Pré-SISU 2027: Social Cards, SEO/Busca, Agentes & Estratégia SISU (`v0.6.0`)**, patch normativo **`Normativa 2027-01`** na janela do DOU/SISU, **Estudo Offline Opt-In com SM-2 & Redação INEP Zero-AI (`v0.7.0` / `v0.7.1`)**, **ProUni Completo, Vestibulares Seriados & Vagas Olímpicas (`v0.9.0`)**, **Vida Universitária, IES Privada & ABNT Offline (`v0.10.0`)**, **Pós-Graduação, CAPES/CNPq & Catálogo Sucupira (`v0.11.0`)**, **Estudo TRI/Cronograma `.ics`, Acessibilidade em Provas & Creche/PNATE (`v0.12.0`)**, **Inteligência Empírica ENEM 2023–2025 (`v0.13.0`)**, **ENEM fora do SISU (`WBS 14` / `v0.14.0`)**, e **ProUni Empírico (`WBS 20`: `v0.15.0` MVP & `v0.16.0` Expansão)**.

---

## Decisões Arquiteturais Aprovadas

1. **Repositório & Gestão:** Repositório público [`vstiago/estudante-br`](https://github.com/vstiago/estudante-br) sob licença **MIT**, estruturado nesta árvore WBS e rastreado via Milestones (`#1`–`#17`) + Issues no GitHub.
2. **Catálogo SISU no PWA (Opção A):** Distribuição de catálogo compacto **Brasil inteiro** (~400 KB comprimido via `gzip` + *string interning*) pré-cacheado pelo Service Worker (`DecompressionStream` nativo no navegador), eliminando DuckDB-Wasm e permitindo busca nacional offline em < 10 ms.
3. **Empacotamento no PyPI (`uvx estudante-br`):** Snapshot mais recente embutido diretamente no wheel Python (~1,16 MiB, abaixo do teto de 1,5 MiB, com todos os catálogos leves) para funcionar **100% offline logo após a instalação**, com atualização opt-in via `estudante-br update-data` validada por SHA-256 nos GitHub Releases (e fallback automático via `releases.atom`).
4. **Série Histórica Inicial:** Lançamento `v0.1.0` com cortes oficiais do **SISU 2024 + SISU 2025** combinados às vagas e pesos oficiais compilados (`6.863` ofertas / `124` IES / `26` UFs), com checagem de cortes 2026 na `v0.6.0` e atualização definitiva em **`Normativa 2027-01`** após o Decreto do Salário Mínimo 2027 e abertura da `sisu-api.sisu.mec.gov.br`.
5. **Escopo `v0.1.0` vs. Expansão Modular (`v0.2.0`–`v0.16.0`):** `v0.1.0` entregue com 7 ferramentas MCP `read_only`, CLI `click`, PWA offline e paridade Python (`Decimal`) ↔ JS (`BigInt`). Regras determinísticas puras avançaram em `v0.2.0` e `v0.3.0`, catálogos INEP/CNCT/e-MEC em `v0.4.0`, paridade UX completa com `direitos-br`/`mei-br` em `v0.5.0`, otimizações de Social Cards/SEO/Agentes + estratégia SISU 1ª×2ª opção + hardening ETL em `v0.6.0`, estudo offline opt-in (simulados com auditoria LDA, criador de pacotes no navegador, BYO-AI e Redação INEP Zero-AI) em `v0.7.0`–`v0.7.1`, seleções ENEM fora do SISU entregues na `v0.14.0` (`WBS 14`, consolidando `v0.8.0`), e **ProUni Empírico** estruturado em `WBS 20` (**`v0.15.0` MVP** & **`v0.16.0` Expansão**).
6. **Expansão para Toda a Jornada Educacional & Fronteira Limpa com `direitos-br`:**

| Projeto | Responsabilidade na Jornada Educacional (Fronteira Limpa) |
|---|---|
| [`vstiago/direitos-br`](https://github.com/vstiago/direitos-br) | **Elegibilidade socioeconômica & renda:** CadÚnico, Bolsa Família, Pé-de-Meia (Regular/EJA/Licenciaturas como benefício financeiro), ID Jovem, Isenção de taxa ENEM/ENCCEJA e BPC/CLT/MEI. |
| [`vstiago/estudante-br`](https://github.com/vstiago/estudante-br) | **Seleção/acesso, certificação, vida acadêmica, direitos escolares & catálogos oficiais:** SISU Multi-ENEM, ENEM fora do SISU (`WBS 14` / `v0.14.0`), ProUni/FIES financeiro, Cotas Lei 14.723 (Superior + Técnico Federal), Partiu IF, Vestibulinho ETEC, ENCCEJA + Certificação ENEM, Frequência multi-regra (60%/75%/80%), Corte etário (31/03), Material escolar, AEE/Inclusão, Lei 15.100, Escola Privada, PNAES/Estágio/Aprendiz/Meia-Entrada e catálogos INEP/CNCT/e-MEC. |

7. **Navegação Hub Inteligente no PWA (`v0.5.0+`):** Evolução das abas horizontais para o modelo de **Hub inicial estilo `direitos-br`** (busca instantânea, triagem guiada por situação, cenários prontos de 1 clique, filtro por categoria, controle de tamanho da fonte `A−/A/A+`, dossiê A4 imprimível, texto formal para protocolo em 14 canais, link via `#fragmento` + QR Code ISO/IEC 18004 offline, calendário `.ics`, perfil compartilhado Zero-PII e WebMCP), preservando todas as URLs canônicas (`/sisu/`, `/cotas/`, etc.) com barra compacta `#active-calc-bar`.
8. **Estratégia de Catálogos (`v0.4.0`):** Catálogo único nacional `.json.gz` para **SISU** e **Rede Federal / CNCT / Demanda ETEC** (poucos milhares de registros) vs. snapshots `.json.gz` **particionados por UF sob demanda** para **Escolas de Educação Básica** (Censo Escolar + IDEB INEP, ~181 mil estabelecimentos), cacheando no Service Worker e na CLI (`--uf <UF>`) apenas o estado consultado.
9. **Social Cards, SEO Indexável, Agentes & Redação Determinística Zero-AI (`v0.6.0`–`v0.7.0`):** Cartões OG PNG `1200×630` dedicados por rota + gerador client-side Canvas 2D Zero-PII (`1080×1080` e `1200×630` com QR offline); subpáginas `/<slug>/` pré-abertas antes da hidratação JS com `JSON-LD` (`WebApplication`, `BreadcrumbList`, `FAQPage`) e verificação Google Search Console; documentação `llms-full.txt`, 6 `@server.prompt` no MCP Server, refinamento de schemas das 22 tools e sincronização WebMCP; e módulo de Redação ENEM (`v0.7.0`) estritamente sem IA e sem persistência de rascunho (grade de 5 competências INEP + auditor de Nota Zero + linter estrutural RegEx em RAM).
10. **Seleções ENEM fora do SISU (`WBS 14` / `v0.14.0`, consolidando `v0.8.0`):** Universidades como **USP** (ENEM-USP / FUVEST), **Unicamp** (ENEM-Unicamp / COMVEST), **Unesp** (Unesp-Enem / VUNESP), **UERJ**, **UnB** e **UFPA** não participam do SISU do MEC. Além do guia informativo no `/sisu/`, a **`v0.14.0`** entrega o catálogo compacto `enem-proprio-v1` (`.json.gz` separado do SISU, zero notas de corte inventadas), motor determinístico Python `Decimal` ↔ JS `BigInt` (`#40`), rota PWA `/enem-proprio/`, CLI, MCP/WebMCP `simular_enem_fora_sisu`, calendário `.ics` e cartão PNG sem dados pessoais (`#41`).
11. **ProUni Empírico (`WBS 20`: `v0.15.0` MVP & `v0.16.0` Expansão):** O MVP (`v0.15.0`) cobre ofertas **Presencial e Semipresencial** sobre o schema compacto extensível `prouni-uf-v1` particionado em **27 shards por UF** (`< 1 MiB/UF`, publicados em GitHub Releases **`data-prouni-*`**, fora do wheel PyPI e do pré-cache do Service Worker com bypass Zero-Trust **`/data/prouni/`**, preservando o teto offline ENEM de **`400 KiB`**). Todo carregamento valida `filename` simples, **`size_bytes` e SHA-256 estritamente antes da descompressão gzip** (teto `32 MiB` descomprimido por shard e `resumo_nacional <= 64 KiB` gzip / `1 MiB` descomprimido). Estabelece protocolo oficial **LAI** via Fala.BR (MEC/SESu — SisProuni 2023/1–2026/2, **Zero-PII na origem**), cruzamento de qualidade **e-MEC/INEP + Enamed 2026 (`Portaria INEP nº 624/2026`)** via módulo ETL compartilhado (`etl/emec_quality.py`), atualização normativa (**`Lei nº 11.096/2005`**, **6 faixas de prioridade escolar da `Lei nº 14.350/2022`** e **`Decreto nº 12.917/2026`** — quebra estrutural **`fila_exclusiva <= 2026-1`** vs. **`cascata_ac >= 2026-2`**), desempate oficial (`Portaria Normativa MEC nº 1/2015, art. 12, § 3º`: `Redação > LC > MT > CN > CH`), piso legal **`450.00..1000.00`** com classificação qualitativa (**nunca `%` inventada**) e **Pé-de-Meia Licenciaturas estritamente `Presencial`** (bloqueado em `Semipresencial` e `EaD` já no MVP `v0.15.0`). A expansão (`v0.16.0`) evolui o mesmo contrato `prouni-uf-v1` sem *breaking change* para ingerir a base oficial LAI (cotas PPI/PcD, chamadas separadas 1ª/2ª/Lista de Espera, ocupação real e prova própria da IES), adicionar modelagem compacta de polos **EaD** com travas regulatórias do **Decreto nº 12.456/2025** (vedando Direito, Medicina, Enfermagem, Odontologia e Psicologia e preservando bloqueio do Pé-de-Meia Licenciaturas), índice nacional leve (`<= 64 KiB` gzip) e automação semestral via GitHub Actions/Releases.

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
├── 7. Janela Oficial Janeiro/2027 [M2: Normativa 2027-01 ⏳]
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
├── 12. Pré-SISU 2027: Social Cards, SEO/Search, Agentes & Estratégia SISU [M8: v0.6.0 ✅]
│   ├── 12.1 Social Sharing Cards (OG por Rota + Cartão PNG Zero-PII Canvas) ............ [#31 ✅]
│   ├── 12.2 SEO Técnico: GSC, Subpáginas Indexáveis, JSON-LD & Auditoria Offline ....... [#32 ✅]
│   ├── 12.3 Fine-Tuning Agentes: llms-full.txt, MCP Prompts, 22 Tools & WebMCP ......... [#33 ✅]
│   └── 12.4 Estratégia SISU (1ª×2ª), Cortes 2026, Hardening ETL 2027 & Comunidade ...... [#34 ✅]
│
├── 13. Estudo Offline Opt-In, SM-2 & Redação INEP [M6: v0.7.0 ✅ · M9: v0.7.1 ✅]
│   ├── 13.1 Motor Simulado, Caderno de Erros & SM-2 (ENEM, ENCCEJA, Vestibulinhos) ..... [#16 ✅]
│   ├── 13.2 Spec & Compilador `.estudante-pack.json.gz` (ENEM/ENCCEJA/Vestib. + LDA) ... [#26 ✅]
│   ├── 13.3 Checklist & Linter Determinístico Redação ENEM (INEP, Zero-AI & SISU) ...... [#35 ✅]
│   ├── 13.4 Criador de Pacotes no Navegador (Formulário, CSV & `.json.gz` Offline) ...... [#36 ✅]
│   ├── 13.5 Gerador de Prompt BYO-AI & Importação Direta de JSON Colado ................. [#37 ✅]
│   └── 13.6 Guia LDA na UI, `--fetch-hf` no Compilador ETL & Notebook Colab Zero-Install  [#38 ✅]
│
├── 14. ENEM fora do SISU — Estaduais Paulistas & Seleções Próprias [M10: v0.14.0 ✅]
│   ├── 14.1 ETL & Catálogo Oficial (ENEM-USP/FUVEST, COMVEST, VUNESP; base UnB/UFPA/UERJ) [#39 ✅]
│   ├── 14.2 Motor Determinístico ENEM fora do SISU (Pesos, Mínimos & Prazos Próprios) .... [#40 ✅]
│   └── 14.3 Rota PWA `/enem-proprio/`, CLI, MCP Tools, `.ics` & Release (`v0.14.0`) ...... [#41 ✅]
│
├── 15. ProUni Completo, Vestibulares Seriados & Vagas Olímpicas [M11: v0.9.0 ✅]
│   ├── 15.1 Motor & Catálogo ProUni Completo (`Lei 11.096/2005` & `Lei 14.350/2022`) ..... [#50 ✅]
│   ├── 15.2 Calculadoras de Vestibulares Seriados (PAS-UnB, PISM, SSA, Provão SP, PSC) ... [#51 ✅]
│   ├── 15.3 Vagas Olímpicas & Calendário de Olimpíadas Científicas (OBMEP/OBF/OBI/ONHB) .. [#52 ✅]
│   └── 15.4 Rotas PWA (`/prouni/`, `/seriados/`, `/olimpiadas/`), CLI, MCP & (`v0.9.0`) .. [#53 ✅]
│
├── 16. Vida Universitária, Ensino Superior Privado & ABNT Offline [M12: v0.10.0 ✅]
│   ├── 16.1 Calculadora de CR / IRA / CRA, Conversor de Escalas & Risco de Jubilamento ... [#54 ✅]
│   ├── 16.2 Controle de Horas Complementares (ACC) & Extensão 10% (`Res. CNE/CES 7/2018`) [#55 ✅]
│   ├── 16.3 Escudo Ensino Superior Privado (`Lei 9.870`, `Port. MEC 1.095`, `Lei 9.536`) . [#56 ✅]
│   └── 16.4 Gerador/Validador ABNT (`NBR 6023/10520:2023/14724`), PWA, CLI, MCP (`v0.10`) [#57 ✅]
│
├── 17. Pós-Graduação, Bolsas CAPES/CNPq & Catálogo Sucupira [M13: v0.11.0 ✅]
│   ├── 17.1 Motor de Bolsas & Direitos Pós (`Port. CAPES 133/2023` & `Lei 14.925/2024`) .. [#58 ✅]
│   ├── 17.2 ETL & Catálogo Offline Plataforma Sucupira / CAPES (PPGs Conceito 3–7) ....... [#59 ✅]
│   └── 17.3 Rota PWA `/pos-graduacao/`, CLI, MCP Tools, Dossiê/Protocolo & (`v0.11.0`) ... [#60 ✅]
│
├── 18. Estudo TRI & Cronograma `.ics`, Acessibilidade em Provas & Creche/PNATE [M14: v0.12.0 ✅]
│   ├── 18.1 Estimador Histórico Acertos → Faixa TRI (INEP) & Cronograma Ponderado `.ics` . [#61 ✅]
│   ├── 18.2 Guia Determinístico de Atendimento Especializado em Provas (`Lei 13.872`) .... [#62 ✅]
│   ├── 18.3 Direito à Vaga em Creche (`Tema 548 STF`), Transporte (`PNATE`) & (`PNAE`) ... [#63 ✅]
│   └── 18.4 Integração PWA (`/estudo/`, `/acessibilidade-provas/`, `/basica/`) (`v0.12.0`) [#64 ✅]
│
├── 19. Inteligência Empírica ENEM 2023–2025 [M15: v0.13.0 ✅]
│   ├── 19.1 Pipeline ETL & Validação de Microdados ENEM 2023–2025 ................ [#82 ✅]
│   │   ├── 19.1.1 Compilador em streaming Python 3.12 puro (`etl/compile_enem.py`)  [#83 ✅]
│   │   └── 19.1.2 `EnemManifest` & `validate_enem_artifacts` (Zero-PII/Copyright) . [#84 ✅]
│   ├── 19.2 Curvas TRI Reais, Percentis ECDF & ROI Marginal SISU ................. [#85 ✅]
│   │   ├── 19.2.1 Curvas TRI reais 2023–2025 (P10–P90 & deriva Multi-ENEM) ........ [#86 ✅]
│   │   ├── 19.2.2 Percentis ECDF Brasil/UF (`enem-percentis.json.gz`, `n >= 10`) .. [#87 ✅]
│   │   └── 19.2.3 ROI Marginal SISU (+5 acertos × pesos) & cronograma `.ics` ...... [#88 ✅]
│   ├── 19.3 Motor TRI 3PL EAP, Autópsia de Distratores & GPS de Habilidades ........ [#89 ✅]
│   │   ├── 19.3.1 Motor TRI 3PL EAP não oficial INEP (`MAE = 0.0083 pt`) .......... [#90 ✅]
│   │   ├── 19.3.2 Autópsia de distratores (`enem-itens`/`enem-cadernos`) & SM-2 ... [#91 ✅]
│   │   └── 19.3.3 GPS de Habilidades H1–H30, fadiga & Inglês vs. Espanhol ......... [#92 ✅]
│   ├── 19.4 Estatísticas Reais de Redação ENEM 2025 & Gargalos ................... [#93 ✅]
│   │   ├── 19.4.1 Estatísticas agregadas 2025 (`redacao_2025_estatisticas.toml`) .. [#94 ✅]
│   │   └── 19.4.2 UI `/redacao/`: gargalos, subjetividade AV1–AV4 & card PNG ..... [#95 ✅]
│   ├── 19.5 ENEM por Escola (*Delta vs. Pares*) em Shards por UF ................... [#96 ✅]
│   │   ├── 19.5.1 ETL ENEM 2024–2025 nos shards por UF (`compile_escolas_uf.py`) .. [#97 ✅]
│   │   └── 19.5.2 `col_delta_p50_iqr_v1`, *Delta vs. Pares* & UI `/escolas/` ...... [#98 ✅]
│   └── 19.6 CLI/MCP/WebMCP, QA, Acessibilidade & Release `v0.13.0` ................. [#99 ✅]
│       ├── 19.6.1 4 tools ENEM na CLI/MCP/WebMCP (total: 40 tools `read_only`) ... [#100 ✅]
│       ├── 19.6.2 QA completo, A11y WAI-ARIA, `docs/WBS.md` & prep. `v0.13.0` .... [#101 ✅]
│       ├── 19.6.3 Testes Node `stdin` UTF-8 & auditoria Zero-Copyright canônica .. [#116 ✅]
│       ├── 19.6.4 Hardening menor (validação ETL, `escolas` & CLI redação) ....... [#117 ✅]
│       └── 19.6.5 `// @ts-check` em `redacao`/`escolas`/`webmcp.js` & `WBS.md` ... [#118 ✅]
│
└── 20. ProUni Empírico: Ofertas, Cortes Históricos & Qualidade e-MEC [M16: v0.15.0 ✅ · M17: v0.16.0 📋]
    ├── 20.1 Protocolo LAI (SisProuni), Schema `prouni-uf-v1` & Normativa 2026 .... [#141 ✅]
    │   ├── 20.1.1 Minuta LAI (Fala.BR/MEC-SESu) & contrato `prouni-uf-v1` ........ [#147 ✅]
    │   └── 20.1.2 Normativa 2026 (Dec. 12.917, 6 faixas 14.350 & `shared-state`) . [#148 ✅]
    ├── 20.2 Pipeline ETL MVP, Qualidade e-MEC/Enamed 2026 & Validação ............ [#142 ✅]
    │   ├── 20.2.1 Módulo compartilhado `etl/emec_quality.py` & Enamed 2026 ....... [#149 ✅]
    │   ├── 20.2.2 Compilador `etl/compile_prouni_uf.py` (27 UFs + fixture DF) .... [#150 ✅]
    │   └── 20.2.3 Validador estrito, guarda Zero-PII, `< 1 MiB/UF` & loaders ..... [#151 ✅]
    ├── 20.3 Motor Determinístico de Ofertas & Cortes Históricos (Python ↔ JS) .... [#143 ✅]
    │   ├── 20.3.1 Motor Python `Decimal` (`prouni_ofertas.py`, 2 edições ENEM) ... [#152 ✅]
    │   └── 20.3.2 Paridade JS `BigInt` (`prouni-ofertas.js`, golden tests) ....... [#153 ✅]
    ├── 20.4 Integração `/prouni/`, CLI, MCP v2 / WebMCP, QA & Release `v0.15.0` .. [#144 ✅]
    │   ├── 20.4.1 UI `/prouni/`: busca UF/mun., reusar ENEM, 1ª×2ª & SW bypass ... [#154 ✅]
    │   ├── 20.4.2 CLI, MCP v2 & WebMCP (`consultar_ofertas_prouni`, 42 tools) ... [#155 ✅]
    │   └── 20.4.3 Deploy Pages (shards), QA, A11y, `docs/WBS.md` & `v0.15.0` ..... [#156 ✅]
    ├── 20.5 Expansão Pós-LAI: Cotas PPI/PcD, Múltiplas Chamadas & Ocupação ....... [#145 📋]
    │   ├── 20.5.1 Ingestão oficial LAI (SisProuni): cotas, chamadas & ocupação ... [#157 📋]
    │   └── 20.5.2 Motor & UI pós-LAI: cascata AC → cotas, ociosidade & prova IES . [#158 📋]
    └── 20.6 Expansão EaD Compacta, Índice Nacional & Automação (v0.16.0) ......... [#146 📋]
        ├── 20.6.1 Modelagem compacta EaD (`< 1 MiB` SP) & Dec. 12.456/2025 ....... [#159 📋]
        └── 20.6.2 Workflow semestral, índice nacional leve & Release `v0.16.0` ... [#160 📋]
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
| **7.1** | [#14](https://github.com/vstiago/estudante-br/issues/14) | ⏳ | Atualização Normativa 2027: Decreto do Salário Mínimo 2027 & Snapshot Oficial Oferta SISU 2027 (`sisu-api`) | `Normativa 2027-01` | Alta | [#4](https://github.com/vstiago/estudante-br/issues/4), [#13](https://github.com/vstiago/estudante-br/issues/13), [#34](https://github.com/vstiago/estudante-br/issues/34) |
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
| **12.1** | [#31](https://github.com/vstiago/estudante-br/issues/31) | ✅ | Social Sharing Cards: OG/Twitter 1200×630 por Rota + Cartão Compartilhável PNG Zero-PII (Canvas Offline) | `v0.6.0` | Alta | [#30](https://github.com/vstiago/estudante-br/issues/30) |
| **12.2** | [#32](https://github.com/vstiago/estudante-br/issues/32) | ✅ | Fine-Tuning de Busca & SEO Técnico: Google Search Console, Subpáginas Indexáveis (SSR-Ready), JSON-LD (FAQPage/Breadcrumb) & Auditoria Offline | `v0.6.0` | Alta | [#31](https://github.com/vstiago/estudante-br/issues/31) |
| **12.3** | [#33](https://github.com/vstiago/estudante-br/issues/33) | ✅ | Fine-Tuning para Agentes de IA: `llms-full.txt`, MCP Prompts (`@server.prompt`), Descrições/Schemas de 22 Tools, `WebMCP` & `server.json` | `v0.6.0` | Alta | [#30](https://github.com/vstiago/estudante-br/issues/30) |
| **12.4** | [#34](https://github.com/vstiago/estudante-br/issues/34) | ✅ | Estratégia SISU (1ª × 2ª Opção + Lista de Espera), Checagem Cortes SISU 2026, Hardening ETL Jan/2027 & Comunidade Zero-PII | `v0.6.0` | Alta | [#4](https://github.com/vstiago/estudante-br/issues/4), [#15](https://github.com/vstiago/estudante-br/issues/15), [#30](https://github.com/vstiago/estudante-br/issues/30) |
| **13.1** | [#16](https://github.com/vstiago/estudante-br/issues/16) | ✅ | Módulo Opt-In de Simulado, Caderno de Erros & Revisão Espaçada (SM-2) Offline via Pacotes Externos (ENEM, ENCCEJA & Vestibulinhos) | `v0.7.0` | Média | [#13](https://github.com/vstiago/estudante-br/issues/13) |
| **13.2** | [#26](https://github.com/vstiago/estudante-br/issues/26) | ✅ | Especificação & Compilador de Pacotes Abertos de Questões (`.estudante-pack.json.gz`, ENEM, ENCCEJA, Vestibulinhos & Auditoria LDA) | `v0.7.0` | Média | [#16](https://github.com/vstiago/estudante-br/issues/16) |
| **13.3** | [#35](https://github.com/vstiago/estudante-br/issues/35) | ✅ | Checklist & Autoavaliação Determinística de Redação ENEM (5 Competências INEP, Linter Estrutural Zero-AI & Impacto no SISU) | `v0.7.0` | Média | [#16](https://github.com/vstiago/estudante-br/issues/16), [#30](https://github.com/vstiago/estudante-br/issues/30) |
| **13.4** | [#36](https://github.com/vstiago/estudante-br/issues/36) | ✅ | Criador de Pacotes no Navegador (`/estudo/`: Formulário, CSV/Planilha & Exportação `.estudante-pack.json.gz` Offline) | `v0.7.1` | Alta | [#16](https://github.com/vstiago/estudante-br/issues/16), [#26](https://github.com/vstiago/estudante-br/issues/26) |
| **13.5** | [#37](https://github.com/vstiago/estudante-br/issues/37) | ✅ | Gerador de Prompt BYO-AI & Importação Direta de JSON Colado no `/estudo/` | `v0.7.1` | Alta | [#36](https://github.com/vstiago/estudante-br/issues/36) |
| **13.6** | [#38](https://github.com/vstiago/estudante-br/issues/38) | ✅ | Guia "Onde Encontrar & Criar Pacotes" na UI, `--fetch-hf` no Compilador ETL & Notebook Google Colab Zero-Install | `v0.7.1` | Alta | [#26](https://github.com/vstiago/estudante-br/issues/26), [#36](https://github.com/vstiago/estudante-br/issues/36) |
| **14.1** | [#39](https://github.com/vstiago/estudante-br/issues/39) | ✅ | ETL & Catálogo Oficial ENEM fora do SISU (ENEM-USP/FUVEST, ENEM-Unicamp/COMVEST & Unesp-Enem/VUNESP; schema extensível para UnB, UFPA & UERJ) | `v0.14.0` | Média | [#2](https://github.com/vstiago/estudante-br/issues/2), [#30](https://github.com/vstiago/estudante-br/issues/30) |
| **14.2** | [#40](https://github.com/vstiago/estudante-br/issues/40) | ✅ | Motor Determinístico "ENEM fora do SISU" (Python `Decimal` ↔ JS `BigInt`, pesos/mínimos próprios, ENEM 2025/2026 & alertas de prazos/taxas) | `v0.14.0` | Média | [#39](https://github.com/vstiago/estudante-br/issues/39) |
| **14.3** | [#41](https://github.com/vstiago/estudante-br/issues/41) | ✅ | Rota PWA `/enem-proprio/`, CLI, MCP Tools, Dossiê A4/QR, Calendário `.ics`, QA & Release (`v0.14.0`) | `v0.14.0` | Média | [#40](https://github.com/vstiago/estudante-br/issues/40) |
| **15.1** | [#50](https://github.com/vstiago/estudante-br/issues/50) | ✅ | Motor & Catálogo ProUni Completo (`Lei 11.096/2005` & `Lei 14.350/2022`) | `v0.9.0` | Alta | [#2](https://github.com/vstiago/estudante-br/issues/2), [#30](https://github.com/vstiago/estudante-br/issues/30) |
| **15.2** | [#51](https://github.com/vstiago/estudante-br/issues/51) | ✅ | Calculadoras de Vestibulares Seriados (PAS-UnB, PISM-UFJF, SSA-UPE, Provão Paulista & PSC-UFAM) | `v0.9.0` | Média | [#2](https://github.com/vstiago/estudante-br/issues/2) |
| **15.3** | [#52](https://github.com/vstiago/estudante-br/issues/52) | ✅ | Vagas Olímpicas & Calendário de Olimpíadas Científicas (OBMEP, OBF, OBI, ONHB & OBA) | `v0.9.0` | Média | [#28](https://github.com/vstiago/estudante-br/issues/28) |
| **15.4** | [#53](https://github.com/vstiago/estudante-br/issues/53) | ✅ | Rotas PWA (`/prouni/`, `/seriados/`, `/olimpiadas/`), CLI, MCP Tools, QA & Release (`v0.9.0`) | `v0.9.0` | Alta | [#50](https://github.com/vstiago/estudante-br/issues/50)–[#52](https://github.com/vstiago/estudante-br/issues/52) |
| **16.1** | [#54](https://github.com/vstiago/estudante-br/issues/54) | ✅ | Calculadora de CR / IRA / CRA, Conversor de Escalas & Risco de Jubilamento | `v0.10.0` | Média | [#30](https://github.com/vstiago/estudante-br/issues/30) |
| **16.2** | [#55](https://github.com/vstiago/estudante-br/issues/55) | ✅ | Controle de Horas Complementares (ACC) & Curricularização da Extensão (`10% — Res. CNE/CES 7/2018`) | `v0.10.0` | Média | [#30](https://github.com/vstiago/estudante-br/issues/30) |
| **16.3** | [#56](https://github.com/vstiago/estudante-br/issues/56) | ✅ | Escudo do Ensino Superior Privado (`Lei 9.870/1999`, `Portaria MEC 1.095/2018` & `Lei 9.536/1997`) | `v0.10.0` | Alta | [#22](https://github.com/vstiago/estudante-br/issues/22), [#28](https://github.com/vstiago/estudante-br/issues/28) |
| **16.4** | [#57](https://github.com/vstiago/estudante-br/issues/57) | ✅ | Gerador & Validador ABNT Offline (`NBR 6023:2018`, `NBR 10520:2023` & `NBR 14724`) + Rotas PWA, CLI, MCP & Release (`v0.10.0`) | `v0.10.0` | Alta | [#54](https://github.com/vstiago/estudante-br/issues/54)–[#56](https://github.com/vstiago/estudante-br/issues/56) |
| **17.1** | [#58](https://github.com/vstiago/estudante-br/issues/58) | ✅ | Motor de Bolsas & Direitos da Pós-Graduação (`Portaria CAPES 133/2023` & `Lei 14.925/2024`) | `v0.11.0` | Alta | [#2](https://github.com/vstiago/estudante-br/issues/2), [#8](https://github.com/vstiago/estudante-br/issues/8) |
| **17.2** | [#59](https://github.com/vstiago/estudante-br/issues/59) | ✅ | ETL & Catálogo Offline Plataforma Sucupira / CAPES (PPGs por Área, UF & Conceito 3–7) | `v0.11.0` | Média | [#24](https://github.com/vstiago/estudante-br/issues/24) |
| **17.3** | [#60](https://github.com/vstiago/estudante-br/issues/60) | ✅ | Rota PWA (`/pos-graduacao/`), CLI, MCP Tools, Dossiê A4/Protocolo, QA & Release (`v0.11.0`) | `v0.11.0` | Média | [#58](https://github.com/vstiago/estudante-br/issues/58), [#59](https://github.com/vstiago/estudante-br/issues/59) |
| **18.1** | [#61](https://github.com/vstiago/estudante-br/issues/61) | ✅ | Estimador Histórico de Acertos → Faixa TRI (ENEM) & Gerador de Cronograma Ponderado `.ics` | `v0.12.0` | Alta | [#16](https://github.com/vstiago/estudante-br/issues/16), [#29](https://github.com/vstiago/estudante-br/issues/29) |
| **18.2** | [#62](https://github.com/vstiago/estudante-br/issues/62) | ✅ | Guia Determinístico de Atendimento Especializado em Provas (ENEM, Vestibulares & Concursos) | `v0.12.0` | Média | [#21](https://github.com/vstiago/estudante-br/issues/21), [#28](https://github.com/vstiago/estudante-br/issues/28) |
| **18.3** | [#63](https://github.com/vstiago/estudante-br/issues/63) | ✅ | Direito à Vaga em Creche (`Tema 548 STF`), Transporte Escolar (`PNATE`) & Alimentação (`PNAE`) | `v0.12.0` | Média | [#21](https://github.com/vstiago/estudante-br/issues/21), [#28](https://github.com/vstiago/estudante-br/issues/28) |
| **18.4** | [#64](https://github.com/vstiago/estudante-br/issues/64) | ✅ | Integração PWA (`/estudo/`, `/acessibilidade-provas/`, `/basica/`), CLI, MCP Tools, QA & Release (`v0.12.0`) | `v0.12.0` | Média | [#61](https://github.com/vstiago/estudante-br/issues/61)–[#63](https://github.com/vstiago/estudante-br/issues/63) |
| **19.1** | [#82](https://github.com/vstiago/estudante-br/issues/82) | ✅ | *(Épico)* Pipeline ETL & Validação de Microdados ENEM 2023–2025 | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Alta | [#64](https://github.com/vstiago/estudante-br/issues/64) |
| **19.1.1** | [#83](https://github.com/vstiago/estudante-br/issues/83) | ✅ | Compilador em streaming Python 3.12 puro (`etl/compile_enem.py`) & manifesto SHA-256 | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Alta | [#82](https://github.com/vstiago/estudante-br/issues/82) |
| **19.1.2** | [#84](https://github.com/vstiago/estudante-br/issues/84) | ✅ | `EnemManifest` & `validate_enem_artifacts` em `etl/validate_catalogs.py` | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Alta | [#83](https://github.com/vstiago/estudante-br/issues/83) |
| **19.2** | [#85](https://github.com/vstiago/estudante-br/issues/85) | ✅ | *(Épico)* Curvas TRI Reais, Percentis ECDF & ROI Marginal SISU | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Alta | [#84](https://github.com/vstiago/estudante-br/issues/84) |
| **19.2.1** | [#86](https://github.com/vstiago/estudante-br/issues/86) | ✅ | Curvas TRI reais 2023–2025 (`enem-tri-curvas.json.gz`, P10–P90 & deriva Multi-ENEM) | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Alta | [#84](https://github.com/vstiago/estudante-br/issues/84) |
| **19.2.2** | [#87](https://github.com/vstiago/estudante-br/issues/87) | ✅ | Percentis ECDF Brasil/UF (`enem-percentis.json.gz`, supressão `n >= 10`) | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Alta | [#84](https://github.com/vstiago/estudante-br/issues/84) |
| **19.2.3** | [#88](https://github.com/vstiago/estudante-br/issues/88) | ✅ | ROI Marginal SISU (`+5` acertos × pesos) & cronograma `.ics` | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Alta | [#86](https://github.com/vstiago/estudante-br/issues/86) |
| **19.3** | [#89](https://github.com/vstiago/estudante-br/issues/89) | ✅ | *(Épico)* Motor TRI 3PL EAP, Autópsia de Distratores & GPS de Habilidades | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Alta | [#84](https://github.com/vstiago/estudante-br/issues/84) |
| **19.3.1** | [#90](https://github.com/vstiago/estudante-br/issues/90) | ✅ | Motor TRI 3PL EAP não oficial INEP (Python `Decimal` ↔ JS, `MAE = 0.0083 pt`) | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Alta | [#84](https://github.com/vstiago/estudante-br/issues/84) |
| **19.3.2** | [#91](https://github.com/vstiago/estudante-br/issues/91) | ✅ | Autópsia de distratores (`enem-itens`/`enem-cadernos` 2023–2025) & exportação SM-2 | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Alta | [#90](https://github.com/vstiago/estudante-br/issues/90) |
| **19.3.3** | [#92](https://github.com/vstiago/estudante-br/issues/92) | ✅ | GPS de Habilidades H1–H30 (`enem-habilidades.json.gz`), fadiga & Inglês vs. Espanhol | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Alta | [#84](https://github.com/vstiago/estudante-br/issues/84) |
| **19.4** | [#93](https://github.com/vstiago/estudante-br/issues/93) | ✅ | *(Épico)* Estatísticas Reais de Redação ENEM 2025 & Gargalos | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Média | [#84](https://github.com/vstiago/estudante-br/issues/84) |
| **19.4.1** | [#94](https://github.com/vstiago/estudante-br/issues/94) | ✅ | Estatísticas agregadas de Redação 2025 (`redacao_2025_estatisticas.toml`) | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Média | [#84](https://github.com/vstiago/estudante-br/issues/84) |
| **19.4.2** | [#95](https://github.com/vstiago/estudante-br/issues/95) | ✅ | UI `/redacao/`: gargalos por faixa, subjetividade AV1–AV4, Nota Zero & card PNG | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Média | [#94](https://github.com/vstiago/estudante-br/issues/94) |
| **19.5** | [#96](https://github.com/vstiago/estudante-br/issues/96) | ✅ | *(Épico)* ENEM por Escola (*Delta vs. Pares*) em Shards por UF | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Alta | [#25](https://github.com/vstiago/estudante-br/issues/25), [#84](https://github.com/vstiago/estudante-br/issues/84) |
| **19.5.1** | [#97](https://github.com/vstiago/estudante-br/issues/97) | ✅ | ETL ENEM 2024–2025 nos shards por UF (`compile_escolas_uf.py` + `validate_catalogs.py`) | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Alta | [#96](https://github.com/vstiago/estudante-br/issues/96) |
| **19.5.2** | [#98](https://github.com/vstiago/estudante-br/issues/98) | ✅ | Decodificador `col_delta_p50_iqr_v1`, *Delta vs. Pares* & UI `/escolas/` | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Alta | [#97](https://github.com/vstiago/estudante-br/issues/97) |
| **19.6** | [#99](https://github.com/vstiago/estudante-br/issues/99) | ✅ | *(Épico)* CLI/MCP/WebMCP, QA, Acessibilidade & Release `v0.13.0` | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Alta | [#85](https://github.com/vstiago/estudante-br/issues/85), [#89](https://github.com/vstiago/estudante-br/issues/89), [#93](https://github.com/vstiago/estudante-br/issues/93), [#96](https://github.com/vstiago/estudante-br/issues/96) |
| **19.6.1** | [#100](https://github.com/vstiago/estudante-br/issues/100) | ✅ | CLI (`tri-3pl`, `habilidades-enem`, `percentil-enem`, `redacao-stats`), MCP & WebMCP (40 tools) | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Alta | [#99](https://github.com/vstiago/estudante-br/issues/99) |
| **19.6.2** | [#101](https://github.com/vstiago/estudante-br/issues/101) | ✅ | QA completo, acessibilidade WAI-ARIA, `docs/WBS.md` & preparação da release `v0.13.0` | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Alta | [#100](https://github.com/vstiago/estudante-br/issues/100) |
| **19.6.3** | [#116](https://github.com/vstiago/estudante-br/issues/116) | ✅ | Testes Node via `stdin` UTF-8 & auditoria Zero-Copyright recursiva com `FORBIDDEN_COPYRIGHT_KEYS` canônica | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Média | [#101](https://github.com/vstiago/estudante-br/issues/101) |
| **19.6.4** | [#117](https://github.com/vstiago/estudante-br/issues/117) | ✅ | Hardening menor: validação de anos em `ufs[*].enem_escolas_por_ano`, anotação `object` em `classificar_faixa_ideb_em` e top 2 competências divergentes em `redacao-stats` | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Baixa | [#116](https://github.com/vstiago/estudante-br/issues/116) |
| **19.6.5** | [#118](https://github.com/vstiago/estudante-br/issues/118) | ✅ | Habilitar `// @ts-check` com JSDoc limpo em `redacao.js`, `escolas.js` e `webmcp.js`, polimentos de `#95` & atualizar `docs/WBS.md` | `v0.13.0` ([M15](https://github.com/vstiago/estudante-br/milestone/15)) | Baixa | [#117](https://github.com/vstiago/estudante-br/issues/117) |
| **20.1** | [#141](https://github.com/vstiago/estudante-br/issues/141) | ✅ | *(Épico)* Protocolo LAI Oficial (SisProuni), Contrato de Schema & Atualização Normativa ProUni 2026 | `v0.15.0` ([M16](https://github.com/vstiago/estudante-br/milestone/16)) | Alta | — |
| **20.1.1** | [#147](https://github.com/vstiago/estudante-br/issues/147) | ✅ | Especificação do Pedido LAI (Fala.BR / MEC-SESu) & Contrato de Schema `prouni-uf-v1` | `v0.15.0` ([M16](https://github.com/vstiago/estudante-br/milestone/16)) | Alta | [#141](https://github.com/vstiago/estudante-br/issues/141) |
| **20.1.2** | [#148](https://github.com/vstiago/estudante-br/issues/148) | ✅ | Atualização Normativa ProUni 2026 (`Decreto 12.917/2026` Cascata, 6 Faixas `Lei 14.350/2022` & `shared-state.js`) | `v0.15.0` ([M16](https://github.com/vstiago/estudante-br/milestone/16)) | Alta | [#141](https://github.com/vstiago/estudante-br/issues/141) |
| **20.2** | [#142](https://github.com/vstiago/estudante-br/issues/142) | ✅ | *(Épico)* Pipeline ETL MVP ProUni (Presencial/Semipresencial), Qualidade e-MEC/Enamed 2026 & Validação | `v0.15.0` ([M16](https://github.com/vstiago/estudante-br/milestone/16)) | Alta | [#141](https://github.com/vstiago/estudante-br/issues/141) |
| **20.2.1** | [#149](https://github.com/vstiago/estudante-br/issues/149) | ✅ | Extrair Módulo Compartilhado e-MEC/INEP (`etl/emec_quality.py`) & Adicionar Enamed 2026 | `v0.15.0` ([M16](https://github.com/vstiago/estudante-br/milestone/16)) | Alta | [#142](https://github.com/vstiago/estudante-br/issues/142), [#147](https://github.com/vstiago/estudante-br/issues/147) |
| **20.2.2** | [#150](https://github.com/vstiago/estudante-br/issues/150) | ✅ | Compilador ETL MVP `etl/compile_prouni_uf.py` (27 Shards UF, Presencial/Semipresencial & Fixture DF) | `v0.15.0` ([M16](https://github.com/vstiago/estudante-br/milestone/16)) | Alta | [#142](https://github.com/vstiago/estudante-br/issues/142), [#147](https://github.com/vstiago/estudante-br/issues/147), [#149](https://github.com/vstiago/estudante-br/issues/149) |
| **20.2.3** | [#151](https://github.com/vstiago/estudante-br/issues/151) | ✅ | Validador Estrito ProUni, Guarda Zero-PII (`PDA_PROUNI`), Budget `< 1 MiB/UF` & Loaders Python/JS | `v0.15.0` ([M16](https://github.com/vstiago/estudante-br/milestone/16)) | Alta | [#142](https://github.com/vstiago/estudante-br/issues/142), [#150](https://github.com/vstiago/estudante-br/issues/150) |
| **20.3** | [#143](https://github.com/vstiago/estudante-br/issues/143) | ✅ | *(Épico)* Motor Determinístico de Ofertas & Cortes Históricos ProUni (Paridade Python ↔ JS) | `v0.15.0` ([M16](https://github.com/vstiago/estudante-br/milestone/16)) | Alta | [#141](https://github.com/vstiago/estudante-br/issues/141), [#142](https://github.com/vstiago/estudante-br/issues/142) |
| **20.3.1** | [#152](https://github.com/vstiago/estudante-br/issues/152) | ✅ | Motor Python `Decimal` (`prouni_ofertas.py`): 2 Edições ENEM, Estabilidade Multi-Semestre & Salvaguardas | `v0.15.0` ([M16](https://github.com/vstiago/estudante-br/milestone/16)) | Alta | [#143](https://github.com/vstiago/estudante-br/issues/143), [#148](https://github.com/vstiago/estudante-br/issues/148), [#151](https://github.com/vstiago/estudante-br/issues/151) |
| **20.3.2** | [#153](https://github.com/vstiago/estudante-br/issues/153) | ✅ | Paridade JS `BigInt` (`web/js/prouni-ofertas.js`, `// @ts-check`) & Suíte Golden Python ↔ Node | `v0.15.0` ([M16](https://github.com/vstiago/estudante-br/milestone/16)) | Alta | [#143](https://github.com/vstiago/estudante-br/issues/143), [#152](https://github.com/vstiago/estudante-br/issues/152) |
| **20.4** | [#144](https://github.com/vstiago/estudante-br/issues/144) | ✅ | *(Épico)* Integração `/prouni/` (Fluxo ENEM), CLI, MCP v2 / WebMCP, QA & Release `v0.15.0` | `v0.15.0` ([M16](https://github.com/vstiago/estudante-br/milestone/16)) | Alta | [#143](https://github.com/vstiago/estudante-br/issues/143) |
| **20.4.1** | [#154](https://github.com/vstiago/estudante-br/issues/154) | ✅ | UI `/prouni/`: Busca por UF/Município, Botão "Reusar Notas ENEM/SISU", 1ª×2ª Opção & SW Bypass | `v0.15.0` ([M16](https://github.com/vstiago/estudante-br/milestone/16)) | Alta | [#144](https://github.com/vstiago/estudante-br/issues/144), [#153](https://github.com/vstiago/estudante-br/issues/153) |
| **20.4.2** | [#155](https://github.com/vstiago/estudante-br/issues/155) | ✅ | CLI (`prouni-ofertas` + `update-data --catalog prouni`), MCP v2 & WebMCP (`consultar_ofertas_prouni`) | `v0.15.0` ([M16](https://github.com/vstiago/estudante-br/milestone/16)) | Alta | [#144](https://github.com/vstiago/estudante-br/issues/144), [#153](https://github.com/vstiago/estudante-br/issues/153) |
| **20.4.3** | [#156](https://github.com/vstiago/estudante-br/issues/156) | ✅ | Build/Deploy Pages (`prouni` shards), QA Completo, A11y WAI-ARIA, `docs/WBS.md` & Release `v0.15.0` | `v0.15.0` ([M16](https://github.com/vstiago/estudante-br/milestone/16)) | Alta | [#144](https://github.com/vstiago/estudante-br/issues/144), [#154](https://github.com/vstiago/estudante-br/issues/154), [#155](https://github.com/vstiago/estudante-br/issues/155) |
| **20.5** | [#145](https://github.com/vstiago/estudante-br/issues/145) | 📋 | *(Épico)* Ingestão da Base Oficial LAI (SisProuni): Cotas PPI/PcD, Múltiplas Chamadas & Ocupação Real | `v0.16.0` ([M17](https://github.com/vstiago/estudante-br/milestone/17)) | Média | [#141](https://github.com/vstiago/estudante-br/issues/141), [#144](https://github.com/vstiago/estudante-br/issues/144) |
| **20.5.1** | [#157](https://github.com/vstiago/estudante-br/issues/157) | 📋 | Ingestão da Extração Oficial LAI (SisProuni): Cotas PPI/PcD, 1ª/2ª Chamada/Lista de Espera & Ocupação | `v0.16.0` ([M17](https://github.com/vstiago/estudante-br/milestone/17)) | Média | [#145](https://github.com/vstiago/estudante-br/issues/145), [#147](https://github.com/vstiago/estudante-br/issues/147), [#151](https://github.com/vstiago/estudante-br/issues/151) |
| **20.5.2** | [#158](https://github.com/vstiago/estudante-br/issues/158) | 📋 | Motor & UI Pós-LAI: Simulação em Cascata AC → Cotas PPI/PcD, Taxa de Ocupação & Prova Própria da IES | `v0.16.0` ([M17](https://github.com/vstiago/estudante-br/milestone/17)) | Média | [#145](https://github.com/vstiago/estudante-br/issues/145), [#157](https://github.com/vstiago/estudante-br/issues/157), [#156](https://github.com/vstiago/estudante-br/issues/156) |
| **20.6** | [#146](https://github.com/vstiago/estudante-br/issues/146) | 📋 | *(Épico)* Expansão EaD Compacta (`Decreto 12.456/2025`), Índice Nacional Leve & Automação Semestral (`v0.16.0`) | `v0.16.0` ([M17](https://github.com/vstiago/estudante-br/milestone/17)) | Média | [#144](https://github.com/vstiago/estudante-br/issues/144), [#145](https://github.com/vstiago/estudante-br/issues/145) |
| **20.6.1** | [#159](https://github.com/vstiago/estudante-br/issues/159) | 📋 | Modelagem Compacta de Polos EaD (`< 1 MiB` em SP) & Alertas do Novo Marco EaD (`Decreto 12.456/2025`) | `v0.16.0` ([M17](https://github.com/vstiago/estudante-br/milestone/17)) | Média | [#146](https://github.com/vstiago/estudante-br/issues/146), [#156](https://github.com/vstiago/estudante-br/issues/156) |
| **20.6.2** | [#160](https://github.com/vstiago/estudante-br/issues/160) | 📋 | Workflow Semestral (`etl-prouni-snapshot.yml`), Índice Nacional Leve & Release `v0.16.0` | `v0.16.0` ([M17](https://github.com/vstiago/estudante-br/milestone/17)) | Média | [#146](https://github.com/vstiago/estudante-br/issues/146), [#158](https://github.com/vstiago/estudante-br/issues/158), [#159](https://github.com/vstiago/estudante-br/issues/159) |

> **Nota Empírica Transparente — WBS 19 (`v0.13.0`):**
> - **Orçamento offline ENEM (Service Worker):** `240.473 / 409.600 B` (**`58,7%`** do teto de `400 KiB`) somando os 5 artefatos `.json.gz`: `enem-tri-curvas.json.gz` (`16.679 B`), `enem-percentis.json.gz` (`84.571 B`), `enem-itens-2023-2025.json.gz` (`111.603 B`), `enem-cadernos-2023-2025.json.gz` (`21.870 B`) e `enem-habilidades.json.gz` (`5.750 B`).
> - **Achado empírico real de `col_delta_p50_iqr_v1` (shards por UF):** o acréscimo real dos agregados ENEM nos 27 *shards* estaduais foi **`944.364 B` (`922,23 KiB`), média `34,16 KiB/UF`, com SP totalizando `996.458 B` (`973,10 KiB < 1 MiB`)**. A estimativa teórica inicial de `~71,4 KiB` ficou abaixo da entropia de Shannon para `46.593` registros escola-ano × 5 áreas × 3 quantis. Os *shards* base continuam publicados separadamente no GitHub Releases (`data-escolas-2025`), fora do wheel PyPI e do pré-cache do Service Worker. Acompanhamento futuro: [#119](https://github.com/vstiago/estudante-br/issues/119) (`[Roadmap v0.14+] Estratégia < 1 MiB para shards ENEM por escola no ciclo 2026+`).
> - **Desacoplamento LGPD 2024–2025 & `red_inclui_zeros`:** `PARTICIPANTES_*.csv` e `RESULTADOS_*.csv` são processados **sem join**, preservando a desidentificação original do INEP; nos agregados escolares, a flag `red_inclui_zeros` sinaliza explicitamente quando médias/quantis de Redação incluem notas zero.
> - **Acurácia TRI 3PL EAP (não oficial INEP):** `MAE = 0.0083 pt` e `R² = 0.99999999` frente às notas publicadas pelo INEP, com `real_mismatches = 0` no alinhamento de gabaritos 2023–2025.
>
> **Nota Empírica Transparente — WBS 20 (`v0.15.0` MVP):**
> - **Status honesto dos dados oficiais:** `src/estudante_br/data/catalogs/prouni-manifest.json` encontra-se em **`status: "awaiting_snapshot"`** (`0` UFs, `0` ofertas) aguardando resposta ao protocolo **LAI (Fala.BR — MEC/SESu SisProuni)**. Nenhum corte histórico oficial foi fabricado.
> - **Fixture sintética curada (apenas testes offline):** `tests/fixtures/prouni_DF_sample.json.gz` (`1.003 B` gzip nível 9, `7` ofertas, `3` IES, `6` ofertas com corte válido, `100,0%` cobertura e-MEC) validada com `validate_prouni_catalog(..., allow_partial_ufs=True)` e suíte golden bit-a-bit Python `Decimal` ↔ Node `BigInt` (**14 cenários**).
> - **Superfícies & Orçamento:** **42 tools** read-only no MCP v2 (`stdio`) e WebMCP (`consultar_ofertas_prouni` + `simular_prouni_elegibilidade` retrocompatível); bypass Zero-Trust **`/data/prouni/`** verificado no CI e no `pages.yml` (`ecobr-kit audit --require-sw-bypass /data/prouni/`); orçamento offline ENEM inalterado em **`240.473 / 409.600 B`** (`58,7%`).
> - **Download condicional no Pages:** `.github/workflows/pages.yml` verifica automaticamente releases `data-prouni-*` sem falhar enquanto o snapshot oficial não estiver publicado.

---

## Cronograma de Versões & Ondas

| Versão / Milestone | Janela Alvo | Status | Pacotes WBS | Entregável Principal |
|---|---|---|---|---|
| **`v0.1.0` — MVP Pré-ENEM/SISU 2027** | Dez/2026 (entregue em 14/12/2026) | ✅ Entregue | `#1`–`#13` (`WBS 1`–`6`) | Motor Multi-ENEM SISU, Cotas `14.723`, FIES, PNAES/Bolsas, Estágio, Aprendiz, Meia-Entrada, CLI, MCP `stdio`, PWA 100% offline, PyPI & MCP Registry |
| **`Normativa 2027-01`** | Dez/2026–18/01/2027 | ⏳ Aguardando MEC/DOU | `#14` (`WBS 7.1`) | Patch normativo (sobre a release ativa): SM 2027 definitivo em `2027-01.toml` (`provisional = false`) + snapshot oficial oferta SISU 2027 via `sisu-api` |
| **`v0.2.0` — Técnico, EJA & UX Multi-Perfil** | Dez/2026 (entregue em 14/12/2026) | ✅ Entregue | `#17`–`#19` (`WBS 8.1`–`8.3`) | Cotas Técnico Federal (`14.723`), `Partiu IF`, Pontuação Acrescida ETEC, Verificador ENCCEJA + Certificação ENEM (`Portaria 7/2026`), Rotas EJA/PROEJA, PWA Multi-Perfil (9 módulos) e 12 tools MCP |
| **`v0.3.0` — Educação Básica & Direitos Escolares** | Dez/2026 (entregue em 14/12/2026) | ✅ Entregue | `#20`–`#23` (`WBS 9.1`–`9.4`) | Calculadora Faltas (`60%/75%/80%`) + Afastamentos + Novo Ensino Médio (`14.945`), Corte Etário (`31/03`) + AEE/LBI + Lei Celular (`15.100`), Auditor Lista Material (`12.886`), Escola Privada (`9.870`), PWA (12 módulos) e 20 tools MCP |
| **`v0.4.0` — Catálogos Oficiais & Qualidade** | Dez/2026 (entregue em 14/12/2026) | ✅ Entregue | `#15`, `#24`, `#25` (`WBS 10.1`–`10.3`) | Qualidade Superior e-MEC/INEP (ENADE/CPC/IGC + Docs por IES), Catálogo Técnico/Rede Federal (CNCT 5ª ed. + PNP + Demanda ETEC) e 27 *shards* por UF de Escolas Básicas (`data-escolas-2025` com Censo 2024 + IDEB 2025) |
| **`v0.5.0` — Paridade UX, Dossiê/Protocolo, Link+QR & WebMCP** | Dez/2026 (entregue em 14/12/2026) | ✅ Entregue | `#27`–`#30` (`WBS 11.1`–`11.4`) | Hub estilo `direitos-br`, controle de fonte (`A−/A/A+`), triagem, 8 cenários, perfil compartilhado Zero-PII, Dossiê A4, Texto para Protocolo (14 canais), Link/QR offline, `.ics`, `direitos-br`/`mei-br` contextual, WebMCP e SEO/OG |
| **`v0.6.0` — Pré-SISU 2027: Social Cards, SEO, Agentes & Estratégia** | Dez/2026 (entregue em 15/12/2026) | ✅ Entregue | `#31`–`#34` (`WBS 12.1`–`12.4`) | Social cards OG `1200×630` por rota + Cartão PNG Zero-PII offline, GSC + subpáginas SSR-ready + `JSON-LD`, `llms-full.txt` + 6 MCP Prompts + WebMCP, SISU 1ª×2ª opção, checagem cortes 2026, hardening ETL 2027 & `CONTRIBUTING.md` |
| **`v0.7.0` — Estudo Offline Opt-In (SM-2 & Redação INEP)** | Entregue (15/12/2026) | ✅ Concluída | `#16`, `#26`, `#35` (`WBS 13.1`–`13.3`) | Simulado offline + Caderno de Erros zero-PII + Revisão Espaçada SM-2 + `.estudante-pack.json.gz` com auditoria LDA (ENEM, ENCCEJA, Vestibulinhos) + Checklist/Linter determinístico Zero-AI de Redação ENEM |
| **`v0.7.1` — Criador de Pacotes, Prompt BYO-AI & Guia de Bancos Abertos** | Entregue (15/12/2026) | ✅ Concluída | `#36`–`#38` (`WBS 13.4`–`13.6`) | Criador offline no navegador (`/estudo/`: formulário + CSV + `.json.gz`), gerador de prompt BYO-AI + colagem direta de JSON, guia LDA na UI, `--fetch-hf` em `etl/packs/compile_pack.py` e notebook Google Colab zero-install |
| **`v0.8.0` — ENEM fora do SISU (USP, Unicamp, Unesp & Seleções Próprias)** | Dez/2026 (consolidada em `v0.14.0`) | ✅ Entregue | `#39`–`#41` (`WBS 14.1`–`14.3`) | Catálogo oficial e motor determinístico para ENEM-USP (FUVEST), ENEM-Unicamp (COMVEST) e Unesp-Enem (VUNESP) — extensível para UnB, UFPA & UERJ — com reaproveitamento das notas ENEM, Dossiê/QR, `.ics`, CLI & MCP |
| **`v0.9.0` — ProUni Completo, Vestibulares Seriados & Vagas Olímpicas** | Dez/2026 (consolidada em `v0.12.0`) | ✅ Entregue | `#50`–`#53` (`WBS 15.1`–`15.4`) | Motor & catálogo ProUni (`Lei 11.096` / `14.350`), calculadoras de seriados (PAS-UnB, PISM-UFJF, SSA-UPE, Provão Paulista, PSC-UFAM) e vagas olímpicas + calendário `.ics` de olimpíadas científicas |
| **`v0.10.0` — Vida Universitária, IES Privada & ABNT Offline** | Dez/2026 (consolidada em `v0.12.0`) | ✅ Entregue | `#54`–`#57` (`WBS 16.1`–`16.4`) | Calculadora CR/IRA/CRA & risco de jubilamento, horas complementares (ACC) + extensão 10% (`Res. 7/2018`), Escudo IES Privada (`Lei 9.870`, `Port. MEC 1.095`, `Lei 9.536`) e gerador/validador ABNT offline (`NBR 6023/10520:2023/14724`) |
| **`v0.11.0` — Pós-Graduação, Bolsas CAPES/CNPq & Catálogo Sucupira** | Dez/2026 (consolidada em `v0.12.0`) | ✅ Entregue | `#58`–`#60` (`WBS 17.1`–`17.3`) | Regras de acúmulo de bolsa (`Port. CAPES 133/2023`), prorrogação por maternidade/paternidade (`Lei 14.925/2024` — 180 dias) e catálogo offline Sucupira/CAPES (PPGs conceito 3–7) |
| **`v0.12.0` — Estudo TRI/Cronograma `.ics`, Acessibilidade em Provas & Creche/PNATE** | Dez/2026 (20/12/2026) | ✅ Entregue | `#61`–`#64` (`WBS 18.1`–`18.4`) | Estimador histórico acertos → faixa TRI (INEP) + cronograma ponderado `.ics` em `/tri-cronograma/`, guia determinístico de atendimento especializado em provas (`Lei 13.872/2019`) e creche (`Tema 548 STF`) / transporte (`PNATE`) / merenda (`PNAE`) |
| **`v0.12.1` — SM 2027 Definitivo, Virada 2027 & Boot Modular** | Dez/2026 (25/12/2026) | ✅ Entregue | `#70`–`#80` (`Refs #14`) | Salário mínimo 2027 definitivo (`Decreto nº 13.219/2026`), calendário SISU/ProUni/FIES/Pé-de-Meia 2027, SEO/FAQ Onda 3, Hub `ENEM & Vestibular`, boot modular e tipagem JSDoc `strictNullChecks` |
| **`v0.13.0` — Inteligência Empírica ENEM 2023–2025** | Dez/2026 (27/12/2026) | ✅ Entregue | `#82`–`#101`, `#116`–`#118` (`WBS 19.1`–`19.6`) | ETL streaming puro (2023–2025), curvas reais P10–P90, percentis ECDF BR/UF, ROI marginal SISU, motor TRI 3PL EAP não oficial INEP (`MAE = 0.0083 pt`), autópsia de distratores, GPS H1–H30, estatísticas reais Redação 2025, ENEM por escola (*Delta vs. Pares*), CLI/MCP/WebMCP (**40 tools**) e orçamento offline ENEM `240.473 / 409.600 B` (`58,7%`) |
| **`v0.14.0` — ENEM fora do SISU (USP, Unicamp, Unesp & Guias)** | Dez/2026 (28/12/2026) | ✅ Preparada (sem tag) | `#39`–`#41` (`WBS 14.1`–`14.3`) | Catálogo compacto `enem-proprio-v1` (`4.147 B` gzip, 6 instituições / 61 ofertas, zero cortes inventados), motor Python `Decimal` ↔ JS `BigInt`, rota PWA `/enem-proprio/` (**28 módulos**), CLI `enem-proprio`, MCP/WebMCP `simular_enem_fora_sisu` (**41 tools**), calendário `.ics` (ENEM-USP, Enem-Unicamp e Unesp-Enem) e cartão PNG sem dados pessoais |
| **`v0.15.0` — ProUni Empírico (MVP)** | Jan/2027 | ✅ Preparada (sem tag) | `#141`–`#144`, `#147`–`#156` (`WBS 20.1`–`20.4`) | Protocolo LAI (Fala.BR/SisProuni), schema `prouni-uf-v1` (`awaiting_snapshot`, `< 1 MiB/UF`, bypass `/data/prouni/`), normativa 2026 (`Decreto 12.917/2026` + 6 faixas `Lei 14.350/2022`), `etl/emec_quality.py` (+ Enamed 2026), compilador `etl/compile_prouni_uf.py`, motor Python `Decimal` ↔ JS `BigInt`, UI `/prouni/` (reuso ENEM/SISU, 1ª×2ª opção, FIES 50%), CLI, MCP v2 & WebMCP (**42 tools**), download condicional no `pages.yml` |
| **`v0.16.0` — ProUni Empírico (Expansão LAI, Cotas & EaD)** | Pós-resposta LAI (2027) | 📋 Planejado | `#145`–`#146`, `#157`–`#160` (`WBS 20.5`–`20.6`) | Ingestão da base oficial LAI (SisProuni): cotas PPI/PcD em cascata, cortes separados (1ª/2ª chamada/Lista de Espera), taxa real de ocupação e prova própria da IES; modelagem compacta de polos EaD (`< 1 MiB` em SP) com travas do `Decreto 12.456/2025`; índice nacional leve (`<= 64 KiB` gzip) e workflow semestral (`etl-prouni-snapshot.yml`) |


