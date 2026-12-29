"""Testes de integração Issue #41 (WBS 14.3): PWA /enem-proprio/, CLI, MCP, WebMCP e v0.14.0."""

from __future__ import annotations

import asyncio
import gzip
import json
import re
import subprocess
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner
from ecobr_kit.versions import VersionCheckConfig, check_project_versions
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult
from pydantic import ValidationError
from scripts.build_web_pages import (
    TOOL_PAGES,
    extract_precache_urls,
    render_subpage_html,
    validate_web_integrity,
)

from estudante_br.acesso.enem_proprio import (
    EnemEdicaoInput,
    EnemProprioInput,
    load_enem_proprio_catalog,
    simular_enem_fora_sisu,
)
from estudante_br.cli import main as cli_main
from estudante_br.mcp_server import create_mcp_server

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"


def _run_node_module(script: str) -> str:
    proc = subprocess.run(
        ["node", "--input-type=module"],
        input=script,
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=ROOT,
        check=False,
    )
    assert proc.returncode == 0, f"Node falhou:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    return proc.stdout


def test_pwa_route_enem_proprio_seo_og_sw_e_a11y() -> None:
    slugs = [p.slug for p in TOOL_PAGES]
    assert "enem-proprio" in slugs
    assert len(TOOL_PAGES) == 28

    errors = validate_web_integrity(WEB_DIR)
    assert errors == [], f"Falhas de integridade web/: {errors}"

    sitemap = (WEB_DIR / "sitemap.xml").read_text(encoding="utf-8")
    assert sitemap.count("<loc>") == 29
    assert "/estudante-br/enem-proprio/" in sitemap

    page_404 = (WEB_DIR / "404.html").read_text(encoding="utf-8")
    assert 'href="/estudante-br/enem-proprio/"' in page_404

    og_png = WEB_DIR / "og" / "enem-proprio.png"
    assert og_png.is_file()
    assert 15_000 < og_png.stat().st_size < 120_000

    spec = next(p for p in TOOL_PAGES if p.slug == "enem-proprio")
    base_html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    rendered = render_subpage_html(base_html, spec)
    assert "application/ld+json" in rendered
    assert "ENEM fora do SISU" in rendered
    assert 'id="panel-enem-proprio"' in rendered
    assert 'id="form-enem-proprio"' in rendered
    assert 'id="enem-proprio-result"' in rendered
    assert "onclick=" not in rendered.lower()
    assert "onchange=" not in rendered.lower()
    assert "zero-pii" not in rendered.lower()

    # Garante associação label[for] nos inputs principais do painel
    panel_match = re.search(
        r'<section id="panel-enem-proprio"[^>]*>(.*?)</section>',
        base_html,
        flags=re.DOTALL,
    )
    assert panel_match is not None
    panel_html = panel_match.group(1)
    for control_id in (
        "ep-lc-2026",
        "ep-ch-2026",
        "ep-cn-2026",
        "ep-mt-2026",
        "ep-red-2026",
        "ep-instituicao",
        "ep-grande-area",
        "ep-curso",
        "ep-campus",
        "ep-limite",
    ):
        assert f'id="{control_id}"' in panel_html
        assert f'for="{control_id}"' in panel_html

    sw_txt = (WEB_DIR / "sw.js").read_text(encoding="utf-8")
    assert 'const CACHE_NAME = "estudante-br-v0.14.0-eco2"' in sw_txt
    precache = extract_precache_urls(sw_txt)
    assert "./js/enem-proprio.js" in precache
    assert "./data/enem-proprio-catalog.json.gz" not in precache
    assert '"./data/enem-proprio-catalog.json.gz"' in sw_txt
    assert "./data/enem-proprio-manifest.json" in precache
    assert 'p.endsWith("/data/enem-proprio-manifest.json")' in sw_txt


def test_ui_acesso_superior_nao_importa_enem_proprio_estaticamente() -> None:
    txt = (WEB_DIR / "js" / "app" / "ui-acesso-superior.js").read_text(encoding="utf-8")
    assert 'from "../enem-proprio.js"' not in txt
    assert "from '../enem-proprio.js'" not in txt
    assert 'loadEngine("enem-proprio")' in txt
    assert "export async function ensureEnemProprioCatalog" in txt
    assert "export async function runEnemProprio" in txt


def test_ics_e_companion_links_enem_proprio_via_node() -> None:
    script = """
import assert from "node:assert/strict";
import {
  buildEstudanteCalendarIcs,
  detectProtocolChannel,
  getCompanionLinks,
} from "./web/js/report-tools.js";
import { buildEstudanteCardData } from "./web/js/app/report-actions.js";

const ics = buildEstudanteCalendarIcs({ year: 2027 });
assert.ok(ics.includes("Enem-Unicamp 2027"));
assert.ok(ics.includes("DTSTART;VALUE=DATE:20261001"));
assert.ok(ics.includes("DTEND;VALUE=DATE:20261021"));
assert.ok(ics.includes("Unesp-Enem 2027"));
assert.ok(ics.includes("DTSTART;VALUE=DATE:20261123"));
assert.ok(ics.includes("DTEND;VALUE=DATE:20270115"));
assert.ok(ics.includes("ENEM-USP 2027"));
assert.ok(ics.includes("DTSTART;VALUE=DATE:20261208"));
assert.ok(ics.includes("DTEND;VALUE=DATE:20270109"));
assert.ok(ics.includes("R$ 50\\\\,00"));
assert.ok(ics.includes("R$ 20\\\\,00"));

const comp = getCompanionLinks("enem-proprio");
const slugs = comp.internal.map((i) => i.slug);
assert.ok(slugs.includes("sisu"));
assert.ok(slugs.includes("cotas"));
assert.ok(slugs.includes("prouni"));
assert.ok(slugs.includes("tri-cronograma"));

const sisuComp = getCompanionLinks("sisu");
assert.ok(sisuComp.internal.some((i) => i.slug === "enem-proprio"));

const ch = detectProtocolChannel("enem-proprio");
assert.ok(ch.destinatario.includes("FUVEST"));
assert.ok(ch.canal.includes("fuvest.br"));

const fakeDoc = {
  getElementById(id) {
    if (id === "ep-instituicao") return { value: "USP" };
    if (id === "ep-grande-area") return { value: "Biológicas" };
    if (id === "ep-curso") return { value: "Medicina" };
    return null;
  },
};
const fakeResult = {
  querySelector(sel) {
    if (sel === ".citation-list li strong") return { textContent: "FUVEST — Edital ENEM-USP" };
    return null;
  },
  querySelectorAll(sel) {
    if (sel === ".kpi-box") {
      return [
        { querySelector: (s) => ({ textContent: s === ".kpi-label" ? "Ofertas avaliadas" : "3" }) },
        { querySelector: (s) => ({ textContent: s === ".kpi-label" ? "Elegíveis" : "3" }) },
      ];
    }
    if (sel === ".offer-item") {
      return [
        {
          querySelector(s) {
            if (s === ".offer-title") return { textContent: "USP — Medicina" };
            if (s === "[data-ep-nota]") return { textContent: "725.45 (ENEM 2026)" };
            if (s === "[data-ep-status]") return { textContent: "Elegível" };
            return null;
          },
        },
      ];
    }
    return [];
  },
};
const card = buildEstudanteCardData("enem-proprio", fakeResult, { doc: fakeDoc });
assert.ok(card.subtitle.includes("USP"));
assert.ok(card.subtitle.includes("Medicina"));
assert.ok(card.highlights.some((h) => h.includes("3 elegíveis de 3 avaliadas")));
assert.ok(card.highlights.some((h) => h.includes("USP — Medicina")));
console.log("OK");
"""
    assert _run_node_module(script).strip() == "OK"


def test_cli_enem_proprio_json_texto_multiedicao_e_zero_pii() -> None:
    runner = CliRunner()

    res_json = runner.invoke(
        cli_main,
        [
            "enem-proprio",
            "-e",
            "2025:650:660:640:710:840",
            "-e",
            "2026:680:690:670:740:880",
            "--escola-publica",
            "--instituicao",
            "UNESP",
            "--curso",
            "Medicina",
            "--json",
        ],
    )
    assert res_json.exit_code == 0, res_json.output
    data = json.loads(res_json.output)
    assert data["edicoes_informadas"] == [2025, 2026]
    assert data["total_ofertas_avaliadas"] >= 1
    assert all(of["ies_sigla"] == "UNESP" for of in data["ofertas"])
    assert all(of["melhor_edicao_ano"] == 2026 for of in data["ofertas"])
    assert all(of["referencia_corte_ac"] is None for of in data["ofertas"])

    res_txt = runner.invoke(
        cli_main,
        [
            "enem-proprio",
            "--lc",
            "680",
            "--ch",
            "690",
            "--cn",
            "670",
            "--mt",
            "740",
            "--red",
            "880",
            "--instituicao",
            "UNICAMP",
            "--curso",
            "Medicina",
        ],
    )
    assert res_txt.exit_code == 0, res_txt.output
    assert "sem modalidade elegível" in res_txt.output
    assert "INELEGÍVEL" in res_txt.output

    # Rejeita PII em filtro textual
    res_pii = runner.invoke(
        cli_main,
        [
            "enem-proprio",
            "--lc",
            "680",
            "--ch",
            "690",
            "--cn",
            "670",
            "--mt",
            "740",
            "--red",
            "880",
            "--curso",
            "123.456.789-00",
        ],
    )
    assert res_pii.exit_code != 0

    # Rejeita nota fora da faixa com ClickException limpa (sem traceback)
    res_oob = runner.invoke(
        cli_main,
        [
            "enem-proprio",
            "--lc",
            "9999",
            "--ch",
            "690",
            "--cn",
            "670",
            "--mt",
            "740",
            "--red",
            "880",
        ],
    )
    assert res_oob.exit_code != 0
    assert "Traceback" not in res_oob.output
    assert "Entrada inválida" in res_oob.output

    # Rejeita mistura de -e com atalho de edição única
    res_conflict = runner.invoke(
        cli_main,
        [
            "enem-proprio",
            "-e",
            "2026:680:690:670:740:880",
            "--lc",
            "680",
        ],
    )
    assert res_conflict.exit_code == 2
    assert "Não combine --enem/-e" in res_conflict.output

    # Respeita --somente-elegiveis e --limite
    res_elig = runner.invoke(
        cli_main,
        [
            "enem-proprio",
            "-e",
            "2026:680:690:670:740:880",
            "--somente-elegiveis",
            "--limite",
            "3",
            "--json",
        ],
    )
    assert res_elig.exit_code == 0, res_elig.output
    data_elig = json.loads(res_elig.output)
    assert len(data_elig["ofertas"]) <= 3
    assert all(of["elegivel"] is True for of in data_elig["ofertas"])
    assert all(of["ies_sigla"] != "UNICAMP" for of in data_elig["ofertas"])


def test_mcp_simular_enem_fora_sisu_readonly_e_zero_pii() -> None:
    server = create_mcp_server()

    async def _run() -> None:
        tools = await server.list_tools()
        assert len(tools) == 41
        by_name = {t.name: t for t in tools}
        assert "simular_enem_fora_sisu" in by_name
        ann = by_name["simular_enem_fora_sisu"].annotations
        assert ann is not None
        assert ann.read_only_hint is True
        assert ann.destructive_hint is False
        assert ann.idempotent_hint is True
        assert ann.open_world_hint is False

        ok_res = await server.call_tool(
            "simular_enem_fora_sisu",
            {
                "entrada": {
                    "edicoes_enem": [
                        {
                            "ano": 2026,
                            "linguagens": 680,
                            "humanas": 690,
                            "natureza": 670,
                            "matematica": 740,
                            "redacao": 880,
                        }
                    ],
                    "escola_publica_integral": True,
                    "instituicao": "USP",
                    "curso_busca": "Medicina",
                }
            },
        )
        assert isinstance(ok_res, CallToolResult)
        assert ok_res.is_error is False
        assert ok_res.structured_content is not None
        sc = ok_res.structured_content
        assert sc["total_ofertas_avaliadas"] >= 1
        assert sc["total_ofertas_elegiveis"] >= 1
        assert len(sc["ofertas"]) == sc["total_ofertas_filtradas"]
        assert all(of["ies_sigla"] == "USP" for of in sc["ofertas"])
        assert all(of["elegivel"] is True for of in sc["ofertas"])
        assert all(of["referencia_corte_ac"] is None for of in sc["ofertas"])

        with pytest.raises((ToolError, ValidationError, ValueError)):
            await server.call_tool(
                "simular_enem_fora_sisu",
                {
                    "entrada": {
                        "edicoes_enem": [
                            {
                                "ano": 2026,
                                "linguagens": 680,
                                "humanas": 690,
                                "natureza": 670,
                                "matematica": 740,
                                "redacao": 880,
                            }
                        ],
                        "nu_inscricao": "123456789012",
                    }
                },
            )

    asyncio.run(_run())

    with pytest.raises(ValidationError):
        EnemProprioInput.model_validate(
            {
                "edicoes_enem": [
                    {
                        "ano": 2026,
                        "linguagens": 680,
                        "humanas": 690,
                        "natureza": 670,
                        "matematica": 740,
                        "redacao": 880,
                    }
                ],
                "cpf": "123.456.789-00",
            }
        )


def test_webmcp_simular_enem_fora_sisu_paridade_e_zero_pii() -> None:
    _decoded, manifest = load_enem_proprio_catalog()
    gz_path = WEB_DIR / "data" / "enem-proprio-catalog.json.gz"
    raw_catalog = json.loads(gzip.decompress(gz_path.read_bytes()).decode("utf-8"))

    entrada_py = EnemProprioInput(
        edicoes_enem=[
            EnemEdicaoInput(
                ano=2025,
                linguagens=Decimal("650"),
                humanas=Decimal("660"),
                natureza=Decimal("640"),
                matematica=Decimal("710"),
                redacao=Decimal("840"),
            ),
            EnemEdicaoInput(
                ano=2026,
                linguagens=Decimal("680"),
                humanas=Decimal("690"),
                natureza=Decimal("670"),
                matematica=Decimal("740"),
                redacao=Decimal("880"),
            ),
        ],
        escola_publica_integral=True,
        curso_busca="Medicina",
        limite=20,
    )
    py_res = simular_enem_fora_sisu(entrada_py)

    payload: dict[str, Any] = {
        "rawCatalog": raw_catalog,
        "sha256": manifest.sha256,
        "entrada": {
            "edicoes_enem": [
                {
                    "ano": 2025,
                    "linguagens": 650,
                    "humanas": 660,
                    "natureza": 640,
                    "matematica": 710,
                    "redacao": 840,
                },
                {
                    "ano": 2026,
                    "linguagens": 680,
                    "humanas": 690,
                    "natureza": 670,
                    "matematica": 740,
                    "redacao": 880,
                },
            ],
            "escola_publica_integral": True,
            "curso_busca": "Medicina",
            "limite": 20,
        },
        "expected": {
            "total_ofertas_avaliadas": py_res.total_ofertas_avaliadas,
            "total_ofertas_elegiveis": py_res.total_ofertas_elegiveis,
            "ofertas": [
                {
                    "id": of.id,
                    "nota_final": str(of.nota_final) if of.nota_final is not None else None,
                    "elegivel": of.elegivel,
                    "melhor_edicao_ano": of.melhor_edicao_ano,
                }
                for of in py_res.ofertas
            ],
        },
    }

    script = f"""
import assert from "node:assert/strict";
import {{ buildWebMcpTools }} from "./web/js/webmcp.js";

const payload = {json.dumps(payload, ensure_ascii=False)};
const tools = buildWebMcpTools({{
  paramsData: {{ default_competencia: "2026-12", parametros: {{ "2026-12": {{}} }} }},
  ensureEnemProprioCatalog: async () => ({{
    decoded: payload.rawCatalog,
    sha256: payload.sha256,
  }}),
}});
assert.equal(tools.length, 41);
const tool = tools.find((t) => t.name === "simular_enem_fora_sisu");
assert.ok(tool);
assert.equal(tool.annotations.readOnlyHint, true);
assert.equal(tool.inputSchema.additionalProperties, false);

const ok = await tool.execute(payload.entrada);
assert.equal(ok.ok, true, ok.error);
assert.equal(ok.resultado.total_ofertas_avaliadas, payload.expected.total_ofertas_avaliadas);
assert.equal(ok.resultado.total_ofertas_elegiveis, payload.expected.total_ofertas_elegiveis);
assert.equal(ok.resultado.ofertas.length, payload.expected.ofertas.length);
for (let i = 0; i < payload.expected.ofertas.length; i += 1) {{
  assert.equal(ok.resultado.ofertas[i].id, payload.expected.ofertas[i].id);
  assert.equal(ok.resultado.ofertas[i].nota_final, payload.expected.ofertas[i].nota_final);
  assert.equal(ok.resultado.ofertas[i].elegivel, payload.expected.ofertas[i].elegivel);
  assert.equal(
    ok.resultado.ofertas[i].melhor_edicao_ano,
    payload.expected.ofertas[i].melhor_edicao_ano,
  );
}}

// Rejeita edicoes_enem vazia ou com item nulo
const badEmpty = await tool.execute({{ edicoes_enem: [] }});
assert.equal(badEmpty.ok, false);
const badNullItem = await tool.execute({{ edicoes_enem: [null] }});
assert.equal(badNullItem.ok, false);

// Rejeita campo extra (additionalProperties: false)
const badExtra = await tool.execute({{ ...payload.entrada, campo_desconhecido: 1 }});
assert.equal(badExtra.ok, false);

// Rejeita PII estrita (nu_inscricao / CPF)
const badPii = await tool.execute({{ ...payload.entrada, nu_inscricao: "123456789012" }});
assert.equal(badPii.ok, false);
console.log("OK");
"""
    assert _run_node_module(script).strip() == "OK"


def test_release_v0140_sync_server_json_e_workflow() -> None:
    cfg = VersionCheckConfig(
        root=ROOT,
        init_file_rel="src/estudante_br/__init__.py",
        server_json_rel="server.json",
        expected_mcp_name="io.github.vstiago/estudante-br",
        sw_js_rel="web/sw.js",
        sw_cache_prefix="estudante-br-",
    )
    assert check_project_versions(cfg) == []

    server_data = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    assert server_data["version"] == "0.14.0"
    assert server_data["packages"][0]["version"] == "0.14.0"
    assert "41 tools" in server_data["description"]
    assert len(server_data["description"]) <= 100

    release_yml = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    assert '"estudante_br/data/catalogs/enem-proprio-catalog.json.gz"' in release_yml
    assert '"estudante_br/data/catalogs/enem-proprio-manifest.json"' in release_yml

    cat_gz = WEB_DIR / "data" / "enem-proprio-catalog.json.gz"
    assert cat_gz.is_file()
    assert cat_gz.stat().st_size < 15 * 1024
