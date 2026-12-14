# estudante-br

> **v0.3.0** — Plataforma **open-source (MIT)**, **100% offline no navegador (PWA)**, **biblioteca/CLI Python** e **servidor MCP v2 (`stdio`)** com política **Zero-PII (LGPD-by-design)** para estudantes brasileiros (educação básica/escolar, ensino superior, ensino técnico/IFs/ETEC, EJA/ENCCEJA, estágio e aprendizagem).  
> Acesse o Web App offline: **https://vstiago.github.io/estudante-br/** · Planejamento: [docs/WBS.md](docs/WBS.md) · [Issues](https://github.com/vstiago/estudante-br/issues)

---

## Como Usar

### 1. No Navegador (PWA 100% Offline, Sem Cadastro)
Acesse **https://vstiago.github.io/estudante-br/** (com filtro por perfil ou rota direta para `/sisu/`, `/cotas/`, `/fies/`, `/bolsas/`, `/tecnico/`, `/eja/`, `/frequencia/`, `/basica/`, `/material-escolar/`, `/estagio/`, `/aprendiz/`, `/meia-entrada/`):
- **Catálogo nacional pré-cacheado:** após o primeiro acesso, o Service Worker mantém o catálogo completo do SISU (6.863 ofertas em 26 UFs) e todas as **12 calculadoras** funcionando mesmo sem internet.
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

# Atualizar opt-in o snapshot do catálogo SISU via GitHub Releases (SHA-256 verificado)
uvx estudante-br update-data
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

Expõe **20 ferramentas `read_only` Zero-PII** (`simular_sisu_multi_enem`, `classificar_cotas_sisu`, `simular_fies_financeiro`, `verificar_pnaes_e_acumulo_bolsas`, `calcular_direitos_estagio`, `calcular_direitos_aprendiz`, `consultar_meia_entrada_e_passe_livre`, `classificar_cotas_tecnico`, `verificar_partiu_if`, `calcular_vestibulinho_etec`, `avaliar_certificacao_eja`, `orientar_rotas_eja`, `calcular_frequencia_e_alertas`, `consultar_afastamento_escolar`, `validar_carga_novo_ensino_medio`, `verificar_corte_etario_e_vaga`, `auditar_direito_inclusao_aee`, `consultar_lei_celulares_escola`, `auditar_lista_material_escolar`, `simular_escudo_escola_privada`) e os resources `estudante-br://parametros/{competencia}` e `estudante-br://catalogo-sisu/manifesto`.

---

## Princípios & Arquitetura

- **Zero-PII (LGPD-by-design):** recusa CPF, NIS, número de inscrição do ENEM, RG, matrícula ou dados pessoais identificáveis (`StrictZeroPIIModel` no Python e guarda em tempo real no JS).
- **Catálogo Compacto Sem Backend (`gzip` + *string interning*):** 6.863 ofertas em 26 UFs e 124 IES com histórico de cortes 2024/2025 em **400 KB**, descomprimido nativamente no navegador via `DecompressionStream` (sem DuckDB-Wasm) e embutido no wheel PyPI.
- **Separação ETL vs. Core CI:** `duckdb` e `openpyxl` ficam isolados no extra `[etl]` e em `.github/workflows/etl-sisu-snapshot.yml`; a instalação padrão roda apenas com `pydantic`, `mcp` e `click`.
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
