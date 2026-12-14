# Árvore WBS (Work Breakdown Structure) — `estudante-br`

> **Meta estratégica:** MVP **`v0.1.0`** pronto antes de **18/01/2027** (resultado do ENEM 2026), seguido de atualização normativa 2027 e abertura da oferta SISU 2027 (`Normativa 2027-01`), e expansão de qualidade/estudo no **`v0.2.0`**.

---

## Decisões Arquiteturais Aprovadas

1. **Repositório & Gestão:** Repositório público [`vstiago/estudante-br`](https://github.com/vstiago/estudante-br) sob licença **MIT**, estruturado nesta árvore WBS e rastreado via Milestones + 16 Issues no GitHub.
2. **Catálogo SISU no PWA (Opção A):** Distribuição de catálogo compacto **Brasil inteiro** (~280 KB 1 ano / ~600 KB 3 anos comprimido via `gzip` + *string interning*) pré-cacheado pelo Service Worker (`DecompressionStream` nativo no navegador), eliminando DuckDB-Wasm e permitindo busca nacional offline em < 10 ms.
3. **Empacotamento no PyPI (`uvx estudante-br`):** Snapshot mais recente embutido diretamente no wheel Python (~300–600 KB) para funcionar **100% offline logo após a instalação**, com atualização opt-in via `estudante-br update-data` validada por SHA-256 nos GitHub Releases.
4. **Série Histórica Inicial:** Lançamento com cortes oficiais do **SISU 2024 + SISU 2025** combinados aos **pesos, notas mínimas, vagas e bônus oficiais do SISU 2027** capturados da `sisu-api.sisu.mec.gov.br` assim que o MEC abrir a consulta pública (fim de dez/2026), atualizando conforme novos dados oficiais forem publicados.
5. **Recorte v0.1 vs. v0.2:** 7 ferramentas MCP `read_only` no **v0.1** com fronteira limpa frente ao [`vstiago/direitos-br`](https://github.com/vstiago/direitos-br); indicadores **e-MEC / INEP (ENADE/CPC/IGC)** e módulo opt-in de **Simulado / Caderno de Erros / SM-2** (pacotes externos fora do repo principal) reservados para o **v0.2**.

---

## Árvore Hierárquica WBS

```text
estudante-br
├── 1. Fundação, Contratos & Parâmetros Normativos [M1: v0.1.0]
│   ├── 1.1 Scaffolding, Empacotamento Enxuto (uv), Zero-PII & CI Determinístico .......... [#1]
│   └── 1.2 Parâmetros Versionados em TOML (2026-12 / 2027-01), Checklists & Guias ....... [#2]
│
├── 2. Pipeline ETL SISU & Distribuição de Snapshots [M1: v0.1.0]
│   ├── 2.1 Compilação XLSX Histórico (2024–2025) & Catálogo Embutido no PyPI ............ [#3]
│   └── 2.2 Ingestor sisu-api.sisu.mec.gov.br, Workflow Sazonal & `update-data` .......... [#4]
│
├── 3. Acesso ao Ensino Superior (SISU / Cotas / FIES) [M1: v0.1.0]
│   ├── 3.1 Motor Multi-ENEM SISU 2027 (2024/2025/2026), Pesos, Mínimos & Pé-de-Meia ..... [#5]
│   ├── 3.2 Nova Lei de Cotas (Lei 14.723/2023), Cascata (1º AC) & Checklist Matrícula ... [#6]
│   └── 3.3 Simulador Financeiro FIES / FIES Social (Res. 63/2025) & ProUni 50%+FIES 50% . [#7]
│
├── 4. Permanência Estudantil, Primeiro Emprego & Benefícios [M1: v0.1.0]
│   ├── 4.1 PNAES (Lei 14.914/2024) & Matriz de Acúmulo de Bolsas + CadÚnico/PBF ......... [#8]
│   ├── 4.2 Lei do Estágio (Lei 11.788/2008): Jornada, Recesso & Fraude -> CLT ........... [#9]
│   └── 4.3 Jovem Aprendiz (CLT 428 / BPC vs. PBF) & Meia-Entrada (CIE/DNE) / Passe Livre . [#10]
│
├── 5. Interfaces de Usuário & Agentes [M1: v0.1.0]
│   ├── 5.1 CLI (`click`) & Servidor MCP v2 (`stdio`, 7 tools read-only) + Zero-PII ...... [#11]
│   └── 5.2 PWA 100% Offline (Opção A Brasil Inteiro), CSP Estrita & WAI-ARIA ............ [#12]
│
├── 6. Qualidade & Publicação Inicial [M1: v0.1.0]
│   └── 6.1 QA E2E (Mobile/Offline/Zero-PII), GitHub Pages, PyPI & MCP Registry .......... [#13]
│
├── 7. Janela Oficial Janeiro/2027 [M2: Normativa 2027-01]
│   └── 7.1 Decreto Salário Mínimo 2027 & Snapshot Oficial Oferta SISU 2027 (sisu-api) ... [#14]
│
└── 8. Expansão Pós-SISU [M3: v0.2.0]
    ├── 8.1 Indicadores e-MEC / INEP (ENADE/CPC/IGC), Cortes 2026/2027 & Docs por IES .... [#15]
    └── 8.2 Simulado, Caderno de Erros & SM-2 Offline (Pacotes Externos Opt-In / LDA) ...... [#16]
```

---

## Matriz Completa de Pacotes de Trabalho (Issues)

| WBS | Issue | Título | Milestone | Prioridade | Dependências |
|---|---|---|---|---|---|
| **1.1** | [#1](https://github.com/vstiago/estudante-br/issues/1) | Scaffolding do Repositório, Empacotamento Enxuto (`uv` / Python `>=3.12`) & CI Determinístico | `v0.1.0` | Alta | — |
| **1.2** | [#2](https://github.com/vstiago/estudante-br/issues/2) | Parâmetros Normativos Versionados em TOML (`2026-12.toml`, `2027-01.toml`, Checklists & Guias) | `v0.1.0` | Alta | [#1](https://github.com/vstiago/estudante-br/issues/1) |
| **2.1** | [#3](https://github.com/vstiago/estudante-br/issues/3) | Pipeline ETL SISU Histórico (2024–2025) & Catálogo Compacto com String Interning Embutido no PyPI | `v0.1.0` | Alta | [#1](https://github.com/vstiago/estudante-br/issues/1) |
| **2.2** | [#4](https://github.com/vstiago/estudante-br/issues/4) | Ingestor Oficial `sisu-api.sisu.mec.gov.br`, Workflow ETL Sazonal (GitHub Releases) & Comando `update-data` | `v0.1.0` | Alta | [#3](https://github.com/vstiago/estudante-br/issues/3) |
| **3.1** | [#5](https://github.com/vstiago/estudante-br/issues/5) | Motor Multi-ENEM SISU 2027 (ENEM 2024/2025/2026), Pesos, Notas Mínimas, Desempate & Selo Pé-de-Meia Licenciaturas | `v0.1.0` | Alta | [#2](https://github.com/vstiago/estudante-br/issues/2), [#3](https://github.com/vstiago/estudante-br/issues/3) |
| **3.2** | [#6](https://github.com/vstiago/estudante-br/issues/6) | Motor da Nova Lei de Cotas (`Lei 14.723/2023`), Concorrência em Cascata & Checklist Documental de Matrícula | `v0.1.0` | Alta | [#2](https://github.com/vstiago/estudante-br/issues/2) |
| **3.3** | [#7](https://github.com/vstiago/estudante-br/issues/7) | Simulador Financeiro FIES / FIES Social (`Res. CG-Fies 63/2025`) & Combo ProUni 50% + FIES 50% | `v0.1.0` | Média | [#2](https://github.com/vstiago/estudante-br/issues/2) |
| **4.1** | [#8](https://github.com/vstiago/estudante-br/issues/8) | PNAES (`Lei 14.914/2024`) & Matriz Determinística de Acúmulo de Bolsas + Alerta CadÚnico/Bolsa Família | `v0.1.0` | Alta | [#2](https://github.com/vstiago/estudante-br/issues/2) |
| **4.2** | [#9](https://github.com/vstiago/estudante-br/issues/9) | Calculadora da Lei do Estágio (`Lei 11.788/2008` + `14.913/2024`) & Checklist de Sinais de Fraude CLT | `v0.1.0` | Alta | [#2](https://github.com/vstiago/estudante-br/issues/2) |
| **4.3** | [#10](https://github.com/vstiago/estudante-br/issues/10) | Calculadora Jovem Aprendiz (`Lei 10.097/2000` / CLT 428) & Guia Meia-Entrada (`Lei 12.933/2013`) / Passe Livre | `v0.1.0` | Média | [#2](https://github.com/vstiago/estudante-br/issues/2) |
| **5.1** | [#11](https://github.com/vstiago/estudante-br/issues/11) | CLI (`click`) & Servidor MCP v2 (`stdio`) com 7 Tools Read-Only + Guarda Zero-PII | `v0.1.0` | Alta | [#4](https://github.com/vstiago/estudante-br/issues/4)–[#10](https://github.com/vstiago/estudante-br/issues/10) |
| **5.2** | [#12](https://github.com/vstiago/estudante-br/issues/12) | PWA 100% Offline (Opção A: Catálogo Brasil Inteiro Pré-Cacheado), Zero-PII Estrito & Acessibilidade WAI-ARIA | `v0.1.0` | Alta | [#3](https://github.com/vstiago/estudante-br/issues/3), [#5](https://github.com/vstiago/estudante-br/issues/5)–[#10](https://github.com/vstiago/estudante-br/issues/10) |
| **6.1** | [#13](https://github.com/vstiago/estudante-br/issues/13) | QA End-to-End (Mobile/Offline/Zero-PII), GitHub Pages, PyPI & Official MCP Registry (`v0.1.0`) | `v0.1.0` | Alta | [#11](https://github.com/vstiago/estudante-br/issues/11), [#12](https://github.com/vstiago/estudante-br/issues/12) |
| **7.1** | [#14](https://github.com/vstiago/estudante-br/issues/14) | Atualização Normativa 2027: Decreto do Salário Mínimo 2027 & Snapshot Oficial Oferta SISU 2027 (`sisu-api`) | `Normativa 2027-01` | Alta | [#4](https://github.com/vstiago/estudante-br/issues/4), [#13](https://github.com/vstiago/estudante-br/issues/13) |
| **8.1** | [#15](https://github.com/vstiago/estudante-br/issues/15) | Qualidade e-MEC / INEP (ENADE, CPC & IGC), Cortes SISU 2026/2027 & Checklist por IES (`ds_documentacao`) | `v0.2.0` | Média | [#14](https://github.com/vstiago/estudante-br/issues/14) |
| **8.2** | [#16](https://github.com/vstiago/estudante-br/issues/16) | Módulo Opt-In de Simulado, Caderno de Erros & Revisão Espaçada (SM-2) Offline via Pacotes Externos | `v0.2.0` | Média | [#13](https://github.com/vstiago/estudante-br/issues/13) |

---

## Cronograma em Ondas (Rumo a 18/01/2027)

| Onda | Janela Alvo | Pacotes WBS | Entregável Principal |
|---|---|---|---|
| **Wave 1 — Fundação & Direitos Core** | 15–21/12/2026 | `#1`, `#2`, `#6`, `#7`, `#8`, `#9`, `#10` | Repositório base, TOMLs 2026-12/2027-01 e 5 motores determinísticos testados |
| **Wave 2 — ETL, Motor SISU & CLI/MCP** | 22–28/12/2026 | `#3`, `#4`, `#5`, `#11` | Catálogo SISU compacto embutido + ingestor `sisu-api` + motor Multi-ENEM + CLI + 7 tools MCP `stdio` |
| **Wave 3 — PWA Offline & Normativa 2027** | 29/12/2026–04/01/2027 | `#12`, `#14` (parte SM 2027) | PWA modular 100% offline + atualização do Decreto do Salário Mínimo 2027 |
| **Wave 4 — QA, Publicação & Oferta 2027** | 05–15/01/2027 | `#13`, `#14` (SISU 2027) | Release `v0.1.0` / `v0.1.1` no PyPI, GitHub Pages, GitHub Releases e Official MCP Registry antes de 18/01/2027 |
| **Wave 5 — Expansão Pós-SISU (`v0.2.0`)** | Fev–Mar/2027 | `#15`, `#16` | ENADE/CPC/IGC no simulador + Simulado/Caderno de Erros/SM-2 via pacotes externos opt-in |
