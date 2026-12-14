# Changelog

Todas as mudanças relevantes deste projeto seguem [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e Versionamento Semântico (`SemVer`).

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
