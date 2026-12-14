# estudante-br

> **Status:** Em construção — **MVP v0.1.0 previsto antes de 18/01/2027** (divulgação do ENEM 2026 / abertura do SISU 2027).  
> Planejamento completo e issues: [docs/WBS.md](docs/WBS.md) · [Milestones](https://github.com/vstiago/estudante-br/milestones) · [Issues](https://github.com/vstiago/estudante-br/issues)

Plataforma **open-source (MIT)**, **100% offline no navegador (PWA)**, **biblioteca Python + CLI** e **servidor MCP v2 (`stdio`)** para estudantes brasileiros — vestibulandos, universitários, estagiários e jovens aprendizes.

Segue a tese do **Ecossistema Aberto BR** (`direitos-br`, `mei-br`, `atlas-risco-br`): **compilar dados oficiais e legislação complexa uma vez -> executar de forma determinística, gratuita, sem anúncios, sem cadastro e Zero-PII (LGPD-by-design)**.

---

## Princípios & Decisões Arquiteturais

- **Zero-PII (LGPD-by-design):** recusa CPF, NIS, número de inscrição do ENEM, RG, matrícula ou dados pessoais identificáveis. No PWA, notas e preferências ficam apenas no armazenamento local do dispositivo (`localStorage`/`IndexedDB`), com zero requisições externas e zero telemetria.
- **PWA 100% Offline (Opção A):** catálogo nacional completo do SISU compactado com *string interning* (~280 KB 1 ano / ~600 KB 3 anos em `gzip`, sem DuckDB-Wasm ou WASM pesado), pré-cacheado no Service Worker para busca instantânea em qualquer UF do Brasil.
- **PyPI Out-of-the-Box Offline:** o snapshot mais recente do catálogo SISU acompanha o pacote Python (`uvx estudante-br`) para uso offline imediato, com atualização opt-in via `estudante-br update-data` validada por SHA-256 nos GitHub Releases.
- **Série Histórica Incremental:** lançamento com cortes oficiais do **SISU 2024 + 2025** combinados aos **pesos, notas mínimas, vagas e bônus oficiais do SISU 2027** capturados da `sisu-api.sisu.mec.gov.br` assim que o MEC abrir a consulta pública, expandindo à medida que novos relatórios forem publicados.
- **Motor Determinístico com Citação Legal:** toda saída inclui referência normativa exata (`LegalCitation`) e aviso informativo (`aviso_legal`).

---

## Escopo Planejado (v0.1 vs. v0.2)

### v0.1 — Pré-ENEM/SISU 2027 (7 ferramentas MCP `read_only`)

| # | Ferramenta / Módulo | Base Legal & Funcionalidade |
|---|---|---|
| 1 | `simular_sisu_multi_enem` | Regra multi-edição **ENEM 2024/2025/2026** (`Edital nº 86/2026`, `Portaria 21/2012` e `704/2025`): escolha automática da maior média ponderada por opção, descarte de treineiro/redação zero, validação de mínimos, desempate nacional, alerta de bônus regional e selo **Pé-de-Meia Licenciaturas (R$ 1.050/mês)**. |
| 2 | `classificar_cotas_sisu` | Nova Lei de Cotas (`Lei nº 14.723/2023`): 9 modalidades (`AC`, `LI_*`, `LB_*`), teto de 1 SM per capita versionado em TOML, escola comunitária do campo / ENCCEJA, ordem exata em cascata (`1º AC`) e checklist documental de matrícula. |
| 3 | `simular_fies_financeiro` | FIES Regular vs. **FIES Social** (`Res. CG-Fies 58/2024`), tetos do **Compromisso FIES (`Res. 63/2025`: R$ 78k Medicina / R$ 42,98k demais)** com proibição de cobrança de excedente, combo ProUni 50% + FIES 50%, coparticipação e amortização travada em 13% da renda. |
| 4 | `verificar_pnaes_e_acumulo_bolsas` | **PNAES (`Lei nº 14.914/2024`)** e Bolsa Permanência (R$ 700 / R$ 1.400 indígenas e quilombolas, teto 1,5 SM), matriz de acúmulo (PIBIC `CNPq 2.539/2025` + `2.634/2026` EaD, PIBID `CAPES 90/2024`, Pé-de-Meia Licenciaturas `CAPES 220/2025`, CAPES Pós `133/2023`), estágio, CLT e alertas CadÚnico/Bolsa Família. |
| 5 | `calcular_direitos_estagio` | **Lei do Estágio (`Lei nº 11.788/2008` + `14.913/2024`)**: jornada (`4h/6h/8h`), redução de 50% em provas, teto de 2 anos (exceto PcD), cálculo de recesso remunerado proporcional (sem 1/3) e detector de 8 sinais de fraude -> vínculo CLT. |
| 6 | `calcular_direitos_aprendiz` | **Jovem Aprendiz (`Lei nº 10.097/2000` / CLT art. 428)**: salário-hora mínimo, FGTS 2%, férias escolares (< 18 anos) e distinção rigorosa entre **BPC/LOAS** (renda excluída / acúmulo 2 anos) e **Bolsa Família** (Regra de Proteção). |
| 7 | `consultar_meia_entrada_e_passe_livre` | **Meia-Entrada (`Lei nº 12.933/2013`)**: CIE/DNE (validade até 31/03), ensino regular presencial/EaD vs. cursos livres, cota de 40%, guia estadual/municipal de Passe Livre e cross-link para ID Jovem / ANTT. |

### v0.2 — Pós-SISU (Roadmap)
- **Qualidade e-MEC / INEP:** integração de conceitos **ENADE / CPC / IGC** por `CO_IES` e `CO_CURSO`, cortes oficiais 2026/2027 e checklist por IES.
- **Estudo Ativo Offline (Opt-In):** módulo de Simulado + Caderno de Erros + Revisão Espaçada (**SM-2**) no `IndexedDB` via pacotes externos opt-in (`maritaca-ai/enem` com audiodescrição oficial do Caderno Laranja INEP, `Alvorada-bench` filtrado e rubricas `BLUEX-v2`), sem commitar conteúdo protegido por terceiros no repositório principal.

---

## Fronteira Limpa com o Ecossistema Aberto BR

| Projeto | Foco | Relação com `estudante-br` |
|---|---|---|
| [`vstiago/direitos-br`](https://github.com/vstiago/direitos-br) | Benefícios sociais gerais, Bolsa Família, BPC/LOAS, CLT/IRPF, Pé-de-Meia EM, Isenção ENEM, ID Jovem / ANTT e triagem básica ProUni/FIES | **Cross-link**: `estudante-br` foca na camada profunda estudantil (catálogo SISU, simulador financeiro FIES, PNAES/bolsas, Estágio, Aprendiz e CIE/DNE) sem duplicar regras já cobertas lá. |
| [`vstiago/mei-br`](https://github.com/vstiago/mei-br) | Microempreendedor Individual e ME (DAS, DASN, RBT12, NF-e/NFS-e, LC 238/2026) | Referência de arquitetura PWA modular offline e privacidade estrita. |
| [`vstiago/atlas-risco-br`](https://github.com/vstiago/atlas-risco-br) | Motor local de risco climático e desastres (GeoParquet / DuckDB / MCP v2) | Referência de separação ETL (`GitHub Releases`) vs. CI determinístico. |

---

## Registro MCP

mcp-name: io.github.vstiago/estudante-br

---

## Licença

[MIT](LICENSE) © 2026 vstiago
