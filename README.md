# estudante-br

> **v0.14.0** — Plataforma **open-source (MIT)**, **100% offline no navegador (PWA)**, **biblioteca/CLI Python** e **servidor MCP v2 (`stdio`) + WebMCP** com política **Zero-PII (LGPD-by-design)** para estudantes brasileiros (educação básica/escolar, ensino superior, pós-graduação, ensino técnico/IFs/ETEC, EJA/ENCCEJA, ENEM fora do SISU — USP, Unicamp e Unesp —, ProUni, seriados, olimpíadas, redação ENEM 2025, inteligência empírica ENEM 2023–2025 com TRI 3PL EAP não oficial INEP, GPS H1–H30, percentis BR/UF, ENEM por escola *Delta vs. Pares*, cronograma `.ics`, revisão SM-2, ABNT, estágio e aprendizagem).  
> Acesse o Web App offline: **https://vstiago.github.io/estudante-br/** · Planejamento: [docs/WBS.md](docs/WBS.md) · [Issues](https://github.com/vstiago/estudante-br/issues)

---

## Como Usar

### 1. No Navegador (PWA 100% Offline, Sem Cadastro)
Acesse **https://vstiago.github.io/estudante-br/** (Hub Inteligente estilo `direitos-br` ou rota direta para `/sisu/`, `/enem-proprio/`, `/cotas/`, `/fies/`, `/bolsas/`, `/prouni/`, `/seriados/`, `/olimpiadas/`, `/tecnico/`, `/catalogo-tecnico/`, `/eja/`, `/frequencia/`, `/basica/`, `/escolas/`, `/material-escolar/`, `/creche-transporte/`, `/acessibilidade-provas/`, `/redacao/`, `/estudo/`, `/tri-cronograma/`, `/cr-ira/`, `/extensao-acc/`, `/ies-privada/`, `/abnt/`, `/pos-graduacao/`, `/estagio/`, `/aprendiz/`, `/meia-entrada/`):
- **Hub Inteligente, Acessibilidade & Dossiê:** busca instantânea, triagem guiada por situação, **cenários prontos** de 1 clique, **controle de tamanho da fonte (`A− / A / A+`)**, perfil compartilhado de sessão Zero-PII, **Imprimir Dossiê (A4)**, **Copiar Resumo**, **Texto pronto para Protocolo**, **Compartilhar Link (`#fragmento`) + QR Code SVG offline**, exportação de **Cartão Visual PNG (1080×1080 / 1200×630)** e **Calendário `.ics` (RFC 5545)** e **WebMCP (`navigator.modelContext`)** com links contextuais para [`direitos-br`](https://vstiago.github.io/direitos-br/) e [`mei-br`](https://vstiago.github.io/mei-br/).
- **Estudo Zero-AI, Inteligência Empírica ENEM 2023–2025 & Zero-Copyright em Core:** `/redacao/` roda a rubrica INEP (0–1000, Nota Zero, 5 elementos de C5, linter estrutural apenas em RAM, exportação anônima **Copiar Rubrica INEP (BYO-AI)** e comparador de gargalos reais **ENEM 2025** com subjetividade `AV1–AV4` e Nota Zero); `/tri-cronograma/` combina curvas reais **2023–2025 (P10–P90)**, percentis ECDF Brasil/UF, **ROI marginal SISU** (`+5` acertos × pesos), estimativa **TRI 3PL EAP (não oficial INEP, `MAE = 0.0083 pt`, `R² = 0.99999999`)**, autópsia de distratores e **GPS de Habilidades H1–H30** (com fadiga por terço e Inglês vs. Espanhol) + cronograma `.ics`; `/estudo/` executa simulados offline, Caderno de Erros e revisão espaçada **SuperMemo SM-2** em `IndexedDB` ([`docs/PACK_SPEC.md`](docs/PACK_SPEC.md)).
- **Catálogos offline e *shards* sob demanda:** após o primeiro acesso, o Service Worker mantém todas as **28 calculadoras/consultas**, o catálogo completo do SISU enriquecido com indicadores **e-MEC/INEP (ENADE, CPC, IGC)** e documentação por IES, o catálogo compacto **ENEM fora do SISU (`4.147 B` gzip — USP/FUVEST, Unicamp/COMVEST, Unesp/VUNESP e guias UnB/UFPA/UERJ)**, o **Catálogo Técnico/CNCT (17.461 ofertas)**, os **5 artefatos ENEM 2023–2025 (`240.473 B` / `409.600 B`, `58,7%`)** e o catálogo offline **Sucupira/CAPES** operando sem internet; já o buscador de **Escolas de Educação Básica (181.065 escolas em 27 UFs)** baixa sob demanda apenas o *shard* `.json.gz` da UF escolhida (verificado via SHA-256 e salvo no `Cache API`), com suporte ao enriquecimento **ENEM 2024–2025 (*Delta vs. Pares*, `23.023 / 23.570 / 25.252` escolas em `n >= 10`)**, processando `PARTICIPANTES` × `RESULTADOS` **sem join** (LGPD) e sinalizando `red_inclui_zeros` quando notas zero de Redação entram no agregado escolar.
- **Zero-PII no navegador:** nenhum dado sai do dispositivo; há botão de 1 clique **"Apagar meus dados locais"** no cabeçalho (inclui `IndexedDB` de estudo e rascunhos em RAM).
- **Paridade Python ↔ JS verificada em CI:** todas as regras financeiras, cotas, pontuação acrescida, frequência/carga horária, redação INEP, algoritmo SM-2 e médias ponderadas usam aritmética decimal exata (`BigInt` `ROUND_HALF_UP`) com saída idêntica ao núcleo Python.

### 2. Via CLI ou Python (`uvx estudante-br`)

```bash
# Consultar cotas da Lei nº 14.723/2023 (teto 1 SM per capita)
uvx estudante-br cotas --escola-publica --renda 2000 --pessoas 4 --ppi pardo

# Simular SISU Multi-ENEM comparando ENEM 2024 e 2026 automaticamente por oferta
uvx estudante-br sisu \
  -e 2024:650:660:640:720:840 \
  -e 2026:690:680:670:760:920 \
  --curso Engenharia --uf SP --limite 5

# Ensino Técnico (Cotas IF, Programa Partiu IF e Vestibulinho ETEC-SP)
uvx estudante-br cotas-tecnico --fundamental-publico --renda 2000 --pessoas 4 --ppi pardo
uvx estudante-br partiu-if --matriculado-9-publica --renda 1800 --pessoas 3 --ppi preto
uvx estudante-br etec --acertos 45 --afrodescendente --escola-publica --pcd

# EJA, ENCCEJA & Certificação pelo ENEM (Portarias INEP nº 7 e nº 15/2026)
uvx estudante-br certificacao --exame enem_medio --idade 21 --lc 580 --ch 590 --cn 460 --mt 440 --red 480 --uf SP
uvx estudante-br rotas-eja --idade 22 --escolaridade fundamental_completo --tecnico --trabalha --cadunico --uf SP

# Educação Básica (Frequência 60/75/80%, Novo EM, Corte Etário, AEE/LBI, Lei 15.100, Material e Escola Privada)
uvx estudante-br frequencia --dadas 200 --faltas 42 --pe-de-meia
uvx estudante-br afastamento --tipo gestacao --mes-gestacao 8
uvx estudante-br novo-em --fgb 2400 --itinerario 600 --tecnico
uvx estudante-br corte-etario --anos 6 --mes-aniversario 3 --dia-aniversario 31
uvx estudante-br inclusao-aee --necessidade-aee --recusa-vaga
uvx estudante-br lei-15100 --etapa medio --contexto saude_acessibilidade
uvx estudante-br material-escolar -i "2 cadernos marca Tilibra" -i "1 pincel para quadro branco"
uvx estudante-br escola-privada --valor-pago 1500 --percentual-retido 30 --dias-antes 30

# Redação ENEM (Grade INEP Zero-AI), Revisão Espaçada SM-2 e Validação de Pacotes
uvx estudante-br redacao --c1 160 --c2 160 --c3 160 --c4 200 --detalhamento --pesos 1,1,1,1,2 --meta 920
uvx estudante-br revisao-sm2 --qualidade 4 --repeticoes 2 --intervalo 6 --ef 2.50 --data 2026-12-15
uvx estudante-br pack-validar web/data/demo-pack.estudante-pack.json.gz --exigir-core-safe

# Simular FIES / FIES Social, PNAES/bolsas, Estágio, Jovem Aprendiz e Meia-Entrada
uvx estudante-br fies --mensalidade 2400 --renda 1500 --pessoas 3 --cadunico
uvx estudante-br bolsas --renda 1800 --pessoas 3 --carga-5h-ou-ept -v pbp -v pibic
uvx estudante-br estagio --horas-dia 6 --horas-semana 30 --meses 12 --bolsa 1500
uvx estudante-br aprendiz --idade 17 --horas-dia 6 --horas-semana 30 --bpc
uvx estudante-br meia-entrada --nivel graduacao --idade 21 --cadunico --renda-total 1621 --uf SP

# Catálogo Técnico / Rede Federal (CNCT 5ª ed.) e Escolas Básicas por UF (Censo + IDEB)
uvx estudante-br catalogo-tecnico --uf DF --rede federal --turno integral
uvx estudante-br update-data --catalog tecnico
uvx estudante-br update-data --catalog escolas --uf DF
uvx estudante-br escolas --uf DF --apenas-aee --ordenar-por ideb

# ProUni, Vestibulares Seriados e Vagas Olímpicas (WBS 15)
uvx estudante-br prouni --renda 2000 --pessoas 4 --nota-enem 650 --redacao 760 --perfil escola_publica_integral
uvx estudante-br seriados --programa pism_ufjf --n1 75 --n2 80 --n3 85
uvx estudante-br olimpiadas --olimpiada OBMEP --medalha ouro

# Vida Universitária, IES Privada e ABNT Offline (WBS 16)
uvx estudante-br cr-ira --escala nota_10 --atual 7.8 --creditos-concluidos 120 --creditos-restantes 40 --meta 8.2
uvx estudante-br extensao-acc --ch-total 3000 --extensao 240 --meta-acc 200 --grupo pesquisa:90:80
uvx estudante-br ies-privada --situacao retencao_documentos_inadimplencia
uvx estudante-br abnt --tipo livro --autoria "SILVA, Maria" --titulo "Educação aberta" --ano 2025

# Pós-Graduação, Catálogo Sucupira, TRI, Acessibilidade e Creche/PNATE (WBS 17–18)
uvx estudante-br pos-bolsas --nivel mestrado --orgao-fomento capes_ds --atividade docencia_ou_pesquisa --parental --fim-bolsa 2027-02-28
uvx estudante-br sucupira --uf SP --conceito-min 5
uvx estudante-br tri-cronograma --lc 34 --ch 36 --cn 28 --mt 32 --redacao 840
uvx estudante-br acessibilidade-provas --exame enem --condicao tdah_dislexia_ou_autismo --indeferido
uvx estudante-br creche-transporte --idade 3 --fila-creche --zona rural --distancia-km 4

# Inteligência Empírica ENEM 2023–2025 (WBS 19 — v0.13.0)
uvx estudante-br tri-3pl --ano 2025 --area MT --cor azul --respostas "ABCDEABCDEABCDEABCDEABCDEABCDEABCDEABCDEABCDE"  # 45 marcações A-E, '.' ou '*'
uvx estudante-br habilidades-enem --area MT --nota-atual 550 --nota-alvo 750 --limite 10
uvx estudante-br percentil-enem --nota 720 --prova MT --ano 2025 --uf SP
uvx estudante-br redacao-stats --c1 160 --c2 160 --c3 120 --c4 160 --c5 160

# ENEM fora do SISU: USP, Unicamp, Unesp & guias (WBS 14 — v0.14.0)
uvx estudante-br enem-proprio \
  -e 2025:650:660:640:710:840 \
  -e 2026:680:690:670:740:880 \
  --escola-publica --curso Medicina

# Atualizar opt-in os catálogos via GitHub Releases (SHA-256 verificado)
uvx estudante-br update-data --catalog sisu
```

### 3. Como Servidor MCP v2 (`stdio`) para Agentes de IA

```json
{
  "mcpServers": {
    "estudante-br": {
      "command": "uvx",
      "args": ["estudante-br", "serve"]
    }
  }
}
```

Expõe **41 ferramentas `read_only` Zero-PII** (`simular_sisu_multi_enem`, `simular_enem_fora_sisu`, `classificar_cotas_sisu`, `simular_fies_financeiro`, `verificar_pnaes_e_acumulo_bolsas`, `calcular_direitos_estagio`, `calcular_direitos_aprendiz`, `consultar_meia_entrada_e_passe_livre`, `classificar_cotas_tecnico`, `verificar_partiu_if`, `calcular_vestibulinho_etec`, `consultar_catalogo_tecnico`, `avaliar_certificacao_eja`, `orientar_rotas_eja`, `avaliar_frequencia_multi_regra`, `verificar_afastamento_legal`, `conferir_carga_novo_ensino_medio`, `calcular_corte_etario_e_vaga`, `verificar_inclusao_aee`, `verificar_lei_15100_dispositivos`, `auditar_lista_material`, `verificar_escola_privada`, `buscar_escolas_educacao_basica`, `avaliar_rubrica_redacao_enem`, `calcular_revisao_sm2`, `simular_prouni_elegibilidade`, `calcular_vestibular_seriado`, `consultar_vagas_olimpicas`, `calcular_cr_ira_e_jubilamento`, `avaliar_extensao_e_acc`, `auditar_direitos_ies_privada`, `gerar_e_validar_abnt`, `avaliar_pos_graduacao_bolsas`, `consultar_catalogo_sucupira`, `estimar_tri_e_cronograma`, `consultar_acessibilidade_provas`, `avaliar_creche_transporte_merenda`, `estimar_tri_3pl_enem`, `diagnosticar_habilidades_enem`, `consultar_percentil_enem`, `estatisticas_redacao_enem`), **7 MCP Prompts** (incluindo `preparar_redacao_e_revisao_enem`) e os **5 resources** `estudante-br://parametros/{competencia}`, `estudante-br://catalogo-sisu/manifesto`, `estudante-br://catalogo-tecnico/manifesto`, `estudante-br://catalogo-escolas/manifesto` e `estudante-br://estudo/pack-spec`.

---

## Princípios & Arquitetura

- **Zero-PII (LGPD-by-design):** recusa CPF, NIS, número de inscrição do ENEM, RG, matrícula ou dados pessoais identificáveis (`StrictZeroPIIModel` no Python e guarda em tempo real no JS). Rascunhos no avaliador de Redação rodam apenas em RAM (`data-no-persist="true"`).
- **Zero-Copyright no Core (LDA / Lei nº 9.610/1998):** o wheel PyPI e o repositório principal não embarcam questões nem imagens de terceiros; bancos públicos compatíveis podem ser compilados externamente via [`etl/packs/`](etl/packs/compile_pack.py) em pacotes `.estudante-pack.json.gz` validados por SHA-256 e audiodescrição WCAG (`docs/PACK_SPEC.md`).
- **Catálogos Compactos & *Shards* por UF (`gzip` + *string interning*):** o catálogo SISU enriquecido com e-MEC/INEP (`6.863` ofertas, `437 KB`) e o catálogo Técnico/CNCT (`17.461` ofertas, `269 KB`) vêm embutidos no wheel PyPI e descomprimidos nativamente via `DecompressionStream` (sem DuckDB-Wasm); já as `181.065` escolas de educação básica (Censo 2024 + IDEB 2025) ficam em **27 *shards* estaduais** publicados separadamente na release `data-escolas-2025` e baixados sob demanda via SHA-256.
- **Separação ETL vs. Core CI:** `duckdb` e `openpyxl` ficam isolados no extra `[etl]` e nos workflows `.github/workflows/etl-sisu-snapshot.yml` e `.github/workflows/etl-catalogs.yml`; a instalação padrão roda apenas com `pydantic`, `mcp` e `click`.
- **Competências Versionadas em TOML:** tabelas `2026-12.toml` (vigente) e `2027-01.toml` (definitiva a partir de 01/01/2027 — Decreto nº 13.219/2026) compartilhadas por `scripts/export_web_params.py` com o PWA.

---

## Desenvolvimento Local

```bash
uv sync --frozen
uv run ruff check . && uv run ruff format --check .
uv run ecobr-kit check-versions --init-file src/estudante_br/__init__.py --expected-mcp-name io.github.vstiago/estudante-br --sw-js web/sw.js --sw-cache-prefix estudante-br-
uv run python scripts/export_web_params.py --check
uv run python scripts/build_web_pages.py --check-sitemap
uv run mypy --strict src tests scripts etl
uv run pytest -v
```

---

## Fronteira com o Ecossistema Aberto BR

| Projeto | Foco | Relação com `estudante-br` |
|---|---|---|
| [`vstiago/direitos-br`](https://github.com/vstiago/direitos-br) | Benefícios sociais gerais, Bolsa Família, BPC/LOAS, CLT/IRPF, Pé-de-Meia EM/EJA e Isenção ENEM/ENCCEJA | **Cross-link:** `estudante-br` foca na camada educacional/trabalhista estudantil (Educação Básica/Frequência/AEE/Lei 15.100/Material, SISU, cotas, FIES, Técnico/IF/ETEC, Partiu IF, EJA/ENCCEJA, PNAES, Estágio, Aprendiz e CIE/DNE). |
| [`vstiago/mei-br`](https://github.com/vstiago/mei-br) | Microempreendedor Individual e ME (Anexo XI, DASN, NFS-e, LC 238/2026) | Referência irmã de PWA modular offline Zero-PII e paridade Python/JS. |
| [`vstiago/saude-br`](https://github.com/vstiago/saude-br) | Saúde pública (SUS), medicamentos (ANVISA/CMED/PFPB/RENAME/receitas), TFD, OPM/SIGTAP, planos ANS (Rol TUSS/DUT e operadoras), vacinas PNI 2026 e direitos do paciente | Referência irmã de PWA offline Zero-PII (`v0.9.0`, 32 módulos PWA em 5 categorias, 30 tools MCP, shards por UF com SHA-256). |
| [`vstiago/campo-br`](https://github.com/vstiago/campo-br) ([web](https://vstiago.github.io/campo-br/)) | Produtor rural, ZARC 2026/27, FUNRURAL, Plano Safra/PROAGRO, ITR/VTN, IRPF/LCDPR, Segurado Especial, Trabalho Rural e PNAE/PAA | Referência irmã de PWA modular offline Zero-PII e MCP para o campo brasileiro. |
| [`vstiago/atlas-risco-br`](https://github.com/vstiago/atlas-risco-br) | Motor local de risco climático e desastres (GeoParquet / DuckDB / MCP v2) | Referência irmã de pipeline ETL separado em GitHub Releases. |

---

## Registro MCP

mcp-name: io.github.vstiago/estudante-br

---

## Licença

[MIT](LICENSE) © 2026 vstiago
