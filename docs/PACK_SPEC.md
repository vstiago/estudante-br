# Especificação `.estudante-pack.json.gz` (`v1.0`) & Auditoria LDA

> **Princípio de Integridade & Lei de Direitos Autorais (`Lei nº 9.610/1998`):** o repositório `vstiago/estudante-br` e o *wheel* publicado no PyPI **nunca distribuem questões, textos literários, charges ou imagens de terceiros protegidos por direitos autorais**. Pacotes de bancos de questões são compilados externamente pelo pipeline `etl.packs.compile_pack` e importados de forma **opt-in e 100% local** pelo usuário no PWA ou na CLI.

---

## 1. Contrato de Arquivo (`.estudante-pack.json.gz`)

Um arquivo `.estudante-pack.json.gz` consiste em um JSON UTF-8 comprimido com `gzip` (ou JSON puro em testes unitários) aderente ao modelo Pydantic [`EstudantePack`](../src/estudante_br/estudo/packs.py).

### Metadados obrigatórios de nível raiz

| Campo | Tipo | Regra / Restrição |
|---|---|---|
| `schema_version` | `"1.0"` | Versão fixa do contrato v1.0 |
| `pack_id` | `string` | Slug lowercase (`^[a-z0-9][a-z0-9._-]+$`) |
| `title` | `string` | Título descritivo sem PII |
| `description` | `string` | Origem, filtros aplicados e propósito do pacote |
| `exam_type` | `enum` | `enem` \| `encceja_fund` \| `encceja_medio` \| `etec` \| `if_tecnico` \| `calibracao_mit` |
| `source_license` | `enum` | Apenas `MIT`, `Apache-2.0`, `CC-BY-4.0`, `CC0-1.0` ou `Public-Domain-BR` |
| `copyright_notice` | `string` | Aviso explícito de autoria/atribuição e eventuais reservas da Lei 9.610/1998 |
| `source_reference` | `string` | URL oficial ou identificador da origem do dataset/prova |
| `contains_third_party_copyright` | `bool` | Obrigatório `false` para qualquer pacote embutido no core/PyPI (`is_core_bundle_safe`) |
| `is_core_bundle_safe` | `bool` | `true` apenas se 100% autoral/livre de direitos de terceiros |
| `created_at` | `string` | Data ISO (`YYYY-MM-DD`) |
| `questions` | `PackQuestion[]` | 1 a 10.000 itens com `id` único |

### Campos por questão (`PackQuestion`)

- **Identificação e taxonomia:** `id`, `exam_type`, `year`, `area`, `discipline`, `topic`.
- **Tipo:** `question_kind` (`"objetiva"` com >= 4 alternativas + `correct_option` válida, ou `"discursiva_rubrica"` com `rubric_criteria` preenchida).
- **Acessibilidade WCAG obrigatória:** `has_image_dependency` + `alt_text` (>= 20 caracteres quando depender de elemento visual). Placeholders quebrados como `[imagem]`, `[figura ausente]` ou `missing image` são **rejeitados na validação**.
- **Proveniência obrigatória por questão:** `copyright_notice`, `source_license`, `source_reference`, `contains_third_party_copyright` e `official_caderno_url` (para referência direta ao caderno oficial INEP quando aplicável).
- **Zero-PII:** toda string passa por `validate_no_pii_text()` (bloqueia CPF, NIS, e-mail, telefone, inscrição ENEM, RG ou CID).

---

## 2. Manifesto SHA-256 Complementar (`*-manifest.json`)

Todo pacote gerado por `etl.packs.compile_pack` emite em paralelo um manifesto com:
- `sha256_gzip` e `sha256_json`;
- `size_bytes` e `total_questions`;
- `is_core_bundle_safe` e `contains_third_party_copyright`.

No navegador (`web/js/estudo-sm2.js`) e na CLI (`estudante-br pack-validar --sha256 <HASH>`), o hash do pacote importado é verificado integralmente antes de entrar na biblioteca local `IndexedDB`.

---

## 3. Matriz de Auditoria LDA (`Lei nº 9.610/1998`)

| Fonte / Dataset | Licença | Uso no Core/PyPI | Uso Opt-In Externo | Critério Técnico & Legal |
|---|---|---|---|---|
| `demo-calibracao-mit` (`estudante-br`) | `MIT` | ✅ Sim (12 itens) | ✅ Sim | 100% autoral do projeto, zero terceiros; pré-cacheado no PWA em `web/data/`. |
| `maritaca-ai/enem` | `Apache-2.0` | ❌ Não | ✅ Sim | Prioriza audiodescrições do Caderno Laranja INEP (`alt_text`) sem redistribuir JPGs de tirinhas de terceiros. |
| `HenriqueGodoy/Alvorada-bench` | `MIT` | ❌ Não | ✅ Sim | Compilador filtra ~8,9% de questões dependentes de imagem ausente ou fórmulas LaTeX corrompidas. |
| `Tropic-AI/BLUEX-v2` | `CC-BY-4.0` | ❌ Não | ✅ Sim | Exporta questões de 2ª fase com `rubric_criteria` para autoavaliação determinística sem IA. |
| Provas abertas **ENCCEJA (INEP)** & **Vestibulinhos (ETEC/IFs)** | `Public-Domain-BR` | ❌ Não | ✅ Sim | Compilados via `encceja-json` / `vestibulinho-json` mantendo atribuição e filtro WCAG. |
| `yunger7/enem-api` (`enem.dev`) | `GPL-2.0` | ❌ Bloqueado | ❌ Bloqueado | Licença copyleft incompatível com núcleo MIT e redistribuição de mídia terceirizada. |
| `portuguese-benchmark-datasets/bluex` (v1) | Desconhecida | ❌ Bloqueado | ❌ Bloqueado | Ausência de licença clara incompatível com conformidade LDA; usar `BLUEX-v2`. |

---

## 4. Comandos de Compilação e Validação

```bash
# 1. Gerar/atualizar o pacote demonstrativo original (12 questões MIT)
uv run python -m etl.packs.compile_pack --source demo-mit --output-dir dist/packs

# 2. Compilar pacote externo direto da API pública Hugging Face (sem baixar JSON manual)
uv run python -m etl.packs.compile_pack \
  --source alvorada \
  --fetch-hf \
  --max-rows 200 \
  --output-dir dist/packs

# 3. Ou compilar a partir de export JSON/JSONL local
uv run python -m etl.packs.compile_pack \
  --source alvorada \
  --input ./alvorada_export.jsonl \
  --output-dir dist/packs

# 4. Validar integridade, schema, WCAG e SHA-256 pela CLI
uv run estudante-br pack-validar dist/packs/demo-pack.estudante-pack.json.gz --exigir-core-safe
```

---

## 5. Como Estudantes e Professores Podem Criar ou Obter Pacotes

1. **Criador Offline no Navegador (`/estudo/` → *Criar Pacote*):** formulário questão a questão e importador de planilha **CSV** (`;` ou `,`) com download de modelo e exportação direta em `.estudante-pack.json.gz` (compactado nativamente via `CompressionStream('gzip')`).
2. **Gerador Prompt BYO-AI + Colagem Direta de JSON (`/estudo/` → *Criar Pacote*):** gera o prompt exato no schema v1.0 para que o estudante peça questões inéditas e livres de direitos à sua IA preferida e cole o JSON resultante (inclusive blocos ```` ```json ````) direto na biblioteca local `IndexedDB`.
3. **Google Colab 1-Clique (sem instalar Python):** [`notebooks/gerar_pacote_estudante_br.ipynb`](../notebooks/gerar_pacote_estudante_br.ipynb) compila `alvorada`, `enem-maritaca` ou `bluex-v2` direto em `.estudante-pack.json.gz` para importação em `/estudo/`.
4. **Pacote Demo Integrado & CLI `--fetch-hf`:** 1 clique em **"Carregar Pacote Demo MIT (12 questões)"** dentro de `/estudo/` ou compilação direta via `--fetch-hf`.

