# estudante-br

> **v0.5.0** — Plataforma **open-source (MIT)**, **100% offline no navegador (PWA)**, **biblioteca/CLI Python** e **servidor MCP v2 (`stdio`) + WebMCP** com política **Zero-PII (LGPD-by-design)** para estudantes brasileiros (educação básica/escolar, ensino superior, ensino técnico/IFs/ETEC, EJA/ENCCEJA, estágio e aprendizagem).  
> Acesse o Web App offline: **https://vstiago.github.io/estudante-br/** · Planejamento: [docs/WBS.md](docs/WBS.md) · [Issues](https://github.com/vstiago/estudante-br/issues)

---

## Como Usar

### 1. No Navegador (PWA 100% Offline, Sem Cadastro)
Acesse **https://vstiago.github.io/estudante-br/** (Hub Inteligente estilo `direitos-br` ou rota direta para `/sisu/`, `/cotas/`, `/fies/`, `/bolsas/`, `/tecnico/`, `/catalogo-tecnico/`, `/eja/`, `/frequencia/`, `/basica/`, `/escolas/`, `/material-escolar/`, `/estagio/`, `/aprendiz/`, `/meia-entrada/`):
- **Hub Inteligente, Acessibilidade & Dossiê:** busca instantânea, triagem guiada por situação, **8 cenários prontos** de 1 clique, **controle de tamanho da fonte (`A− / A / A+`)**, perfil compartilhado de sessão Zero-PII, **Imprimir Dossiê (A4)**, **Copiar Resumo**, **Texto pronto para Protocolo (14 canais)**, **Compartilhar Link (`#fragmento`) + QR Code SVG offline**, exportação de **Calendário 2027 (`.ics`)** e **WebMCP (`navigator.modelContext`)** com links contextuais para [`direitos-br`](https://vstiago.github.io/direitos-br/) e [`mei-br`](https://vstiago.github.io/mei-br/).
- **Catálogos offline e *shards* sob demanda:** após o primeiro acesso, o Service Worker mantém todas as **14 calculadoras/consultas**, o catálogo completo do SISU enriquecido com indicadores **e-MEC/INEP (ENADE, CPC, IGC)** e documentação por IES e o **Catálogo Técnico/CNCT (17.461 ofertas)** operando sem internet; já o buscador de **Escolas de Educação Básica (181.065 escolas em 27 UFs)** baixa sob demanda apenas o *shard* `.json.gz` da UF escolhida (verificado via SHA-256 e salvo no `Cache API`).
- **Zero-PII no navegador:** nenhum dado sai do dispositivo; há botão de 1 clique **"Apagar meus dados locais"** no cabeçalho.
- **Paridade Python ↔ JS verificada em CI:** todas as regras financeiras, cotas, pontuação acrescida, frequência/carga horária e médias ponderadas usam aritmética decimal exata (`BigInt` `ROUND_HALF_UP`) com saída idêntica ao núcleo Python.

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

Expõe **22 ferramentas `read_only` Zero-PII** (`simular_sisu_multi_enem`, `classificar_cotas_sisu`, `simular_fies_financeiro`, `verificar_pnaes_e_acumulo_bolsas`, `calcular_direitos_estagio`, `calcular_direitos_aprendiz`, `consultar_meia_entrada_e_passe_livre`, `classificar_cotas_tecnico`, `verificar_partiu_if`, `calcular_vestibulinho_etec`, `consultar_catalogo_tecnico`, `avaliar_certificacao_eja`, `orientar_rotas_eja`, `calcular_frequencia_e_alertas`, `consultar_afastamento_escolar`, `validar_carga_novo_ensino_medio`, `verificar_corte_etario_e_vaga`, `auditar_direito_inclusao_aee`, `consultar_lei_celulares_escola`, `auditar_lista_material_escolar`, `simular_escudo_escola_privada`, `buscar_escolas_educacao_basica`) e os 4 resources `estudante-br://parametros/{competencia}`, `estudante-br://catalogo-sisu/manifesto`, `estudante-br://catalogo-tecnico/manifesto` e `estudante-br://catalogo-escolas/manifesto`.

---

## Princípios & Arquitetura

- **Zero-PII (LGPD-by-design):** recusa CPF, NIS, número de inscrição do ENEM, RG, matrícula ou dados pessoais identificáveis (`StrictZeroPIIModel` no Python e guarda em tempo real no JS).
- **Catálogos Compactos & *Shards* por UF (`gzip` + *string interning*):** o catálogo SISU enriquecido com e-MEC/INEP (`6.863` ofertas, `437 KB`) e o catálogo Técnico/CNCT (`17.461` ofertas, `269 KB`) vêm embutidos no wheel PyPI e descomprimidos nativamente via `DecompressionStream` (sem DuckDB-Wasm); já as `181.065` escolas de educação básica (Censo 2024 + IDEB 2025) ficam em **27 *shards* estaduais** publicados separadamente na release `data-escolas-2025` e baixados sob demanda via SHA-256.
- **Separação ETL vs. Core CI:** `duckdb` e `openpyxl` ficam isolados no extra `[etl]` e nos workflows `.github/workflows/etl-sisu-snapshot.yml` e `.github/workflows/etl-catalogs.yml`; a instalação padrão roda apenas com `pydantic`, `mcp` e `click`.
- **Competências Versionadas em TOML:** tabelas `2026-12.toml` (vigente) e `2027-01.toml` (provisória) compartilhadas por `scripts/export_web_params.py` com o PWA.

---

## Desenvolvimento Local

```bash
uv sync --frozen
uv run ruff check . && uv run ruff format --check .
uv run python scripts/check_versions.py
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
| [`vstiago/atlas-risco-br`](https://github.com/vstiago/atlas-risco-br) | Motor local de risco climático e desastres (GeoParquet / DuckDB / MCP v2) | Referência irmã de pipeline ETL separado em GitHub Releases. |

---

## Registro MCP

mcp-name: io.github.vstiago/estudante-br

---

## Licença

[MIT](LICENSE) © 2026 vstiago
