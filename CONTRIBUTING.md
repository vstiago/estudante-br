# Contribuindo com o `estudante-br`

Obrigado por ajudar a manter ferramentas cívicas abertas, determinísticas e acessíveis para estudantes de todo o Brasil.

---

## Regra Inegociável: Política Zero-PII (LGPD-by-design)

O `estudante-br` **nunca coleta, armazena, recebe ou processa dados pessoais identificáveis**:
- Nunca envie nem crie exemplos reais com **CPF, NIS, PIS/PASEP, RG, número de inscrição do ENEM, RA/matrícula, nome completo, telefone, endereço completo, CID médico ou e-mail pessoal** — nem em código, nem em testes, nem em issues/pull requests.
- Ao reportar bugs ou listas de material escolar, anonimize qualquer trecho antes de publicar.

---

## Princípios Técnicos

1. **Paridade Estrita Python ↔ JavaScript:**
   - O núcleo Python usa `Decimal` (`ROUND_HALF_UP`) e modelos Pydantic v2 (`StrictZeroPIIModel`).
   - O PWA (`web/js/*.js`) espelha os mesmos cálculos usando `BigInt` / aritmética exata de centavos, sem bibliotecas externas nem CDNs.
2. **Parâmetros Versionados em TOML:**
   - Limites monetários, tetos de renda, notas de certificação e cargas horárias vivem em [`src/estudante_br/data/`](src/estudante_br/data/) e são exportados para `web/data/params.json` via `scripts/export_web_params.py`.
3. **Offline & CSP Estrita:**
   - Zero CDNs, zero Google Fonts, zero analytics. Qualquer novo arquivo JS em `web/js/` deve entrar em `PRECACHE_URLS` dentro de [`web/sw.js`](web/sw.js).
4. **Pacotes Enxutos:**
   - O wheel PyPI (`dist/*.whl`) deve permanecer abaixo de **1 MB**, livre de pipelines `etl/`, testes ou shards estaduais de escolas (`web/data/escolas/`).

---

## Fluxo Local de Desenvolvimento & Verificação

Instale o ambiente com [`uv`](https://docs.astral.sh/uv/):

```bash
uv sync
```

Antes de abrir um PR, execute toda a suíte determinística:

```bash
uv run ruff format --check .
uv run ruff check .
uv run mypy --strict src tests scripts etl
uv run pytest -v
uv run ecobr-kit check-versions --init-file src/estudante_br/__init__.py --expected-mcp-name io.github.vstiago/estudante-br --sw-js web/sw.js --sw-cache-prefix estudante-br-
uv run python scripts/export_web_params.py --check
uv run python scripts/build_web_pages.py --check-sitemap
```

Para testar modificações no PWA localmente com subpáginas compiladas:

```bash
uv run python scripts/build_web_pages.py --output-dir _site
python3 -m http.server --directory _site 8765
```

---

## Atualização Normativa e de Catálogos

- **Decreto anual do Salário Mínimo (`2027-01.toml`):** use `uv run python scripts/bump_normative_2027.py --salario-minimo <valor> --decreto "<Decreto DOU>"`.
- **Snapshot SISU ao vivo:** automatizado em [`.github/workflows/etl-sisu-snapshot.yml`](.github/workflows/etl-sisu-snapshot.yml).
- **Licença:** todas as contribuições são distribuídas sob licença **MIT**.
