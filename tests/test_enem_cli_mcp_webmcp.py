"""Testes dos novos comandos CLI, tools MCP v2 e adaptador WebMCP ENEM (#100)."""

from __future__ import annotations

import asyncio
import gzip
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner
from etl.compile_escolas_uf import EnemSchoolStats, encode_enem_shard_payload
from etl.validate_catalogs import FORBIDDEN_COPYRIGHT_KEYS as _CANONICAL_COPYRIGHT_KEYS
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from estudante_br import __version__
from estudante_br.basica.escolas import BIT_MED
from estudante_br.cli import main
from estudante_br.estudo.tri_autopsia import listar_cadernos_disponiveis
from estudante_br.mcp_server import create_mcp_server

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"
WEBMCP_JS = WEB_DIR / "js" / "webmcp.js"
APP_JS = WEB_DIR / "js" / "app.js"
LLMS_TXT = WEB_DIR / "llms.txt"
LLMS_FULL_TXT = WEB_DIR / "llms-full.txt"
SERVER_JSON = ROOT / "server.json"
SW_JS = WEB_DIR / "sw.js"

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
DF_SAMPLE_PATH = FIXTURES_DIR / "escolas_DF_sample.json.gz"
DF_MANIFEST_PATH = FIXTURES_DIR / "escolas_manifest_sample.json"

NEW_TOOL_NAMES = (
    "estimar_tri_3pl_enem",
    "diagnosticar_habilidades_enem",
    "consultar_percentil_enem",
    "estatisticas_redacao_enem",
)

FORBIDDEN_COPYRIGHT_KEYS = frozenset(k.lower() for k in _CANONICAL_COPYRIGHT_KEYS) | {
    "texto_questao",
    "item_text",
}


def _assert_no_copyright_keys(obj: Any) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            assert str(k).lower() not in FORBIDDEN_COPYRIGHT_KEYS, f"Chave proibida: {k}"
            _assert_no_copyright_keys(v)
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            _assert_no_copyright_keys(item)


def _sample_respostas_45() -> str:
    return "ABCDE" * 8 + "AB.D*"


def _write_enem_enriched_df_shard(
    shards_dir: Path,
) -> Path:
    """Cria um shard DF com bloco ENEM 2024-2025 e 6 pares para testar Delta vs. Pares."""
    rows: list[list[Any]] = []
    enem_2024: dict[int, EnemSchoolStats] = {}
    enem_2025: dict[int, EnemSchoolStats] = {}
    for idx in range(6):
        co_ent = 53000010 + idx * 10
        rows.append(
            [
                co_ent,
                f"ESCOLA TESTE ENEM {idx + 1}",
                0,
                0,
                2,
                1,
                BIT_MED,
                0,
                400 + idx * 10,
                [None, None, None, None, 5.4, 5.2],
            ]
        )
        base = 500 + idx * 20
        enem_2024[co_ent] = (
            20 + idx,
            (base - 20, base, base + 20),
            (base - 15, base + 5, base + 25),
            (base - 10, base + 10, base + 30),
            (base - 25, base + 15, base + 40),
            (base - 40, base + 40, base + 80),
        )
        enem_2025[co_ent] = (
            22 + idx,
            (base - 10, base + 10, base + 30),
            (base - 5, base + 15, base + 35),
            (base, base + 20, base + 40),
            (base - 15, base + 25, base + 50),
            (base - 30, base + 50, base + 90),
        )

    enem_payload, _, _ = encode_enem_shard_payload({"2024": enem_2024, "2025": enem_2025})
    assert enem_payload is not None
    shard = {
        "schema_version": "1.0",
        "uf": "DF",
        "ano_censo": 2025,
        "ano_ideb": 2025,
        "tables": {
            "municipios": ["BRASILIA"],
            "bairros": ["ASA SUL"],
        },
        "escolas": rows,
        "enem": enem_payload,
    }
    raw_gz = gzip.compress(json.dumps(shard, ensure_ascii=False).encode("utf-8"))
    shard_path = shards_dir / "escolas-DF.json.gz"
    shard_path.write_bytes(raw_gz)
    sha = hashlib.sha256(raw_gz).hexdigest()
    manifest = {
        "schema_version": "1.0",
        "generated_at": "2026-12-27T00:00:00Z",
        "release_tag": "data-escolas-2025",
        "ano_censo": 2025,
        "ano_ideb": 2025,
        "total_ufs": 1,
        "total_escolas": len(rows),
        "fonte": "Fixture sintética de teste ENEM + Censo Escolar",
        "ufs": {
            "DF": {
                "uf": "DF",
                "filename": "escolas-DF.json.gz",
                "sha256": sha,
                "size_bytes": len(raw_gz),
                "total_escolas": len(rows),
                "escolas_com_ideb": len(rows),
            }
        },
    }
    man_path = shards_dir / "escolas-manifest.json"
    man_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    return man_path


def _check_js_delimiters(path: Path) -> None:
    """Checador léxico de delimitadores JS ES2022 para ambientes sem node instalado."""
    text = path.read_text(encoding="utf-8")
    stack: list[tuple[str, int]] = []
    pairs = {")": "(", "]": "[", "}": "{"}
    i = 0
    n = len(text)
    line = 1
    in_str: str | None = None
    in_line_comment = False
    in_block_comment = False
    while i < n:
        ch = text[i]
        nxt = text[i + 1] if i + 1 < n else ""
        if ch == "\n":
            line += 1
            in_line_comment = False
            i += 1
            continue
        if in_line_comment:
            i += 1
            continue
        if in_block_comment:
            if ch == "*" and nxt == "/":
                in_block_comment = False
                i += 2
                continue
            i += 1
            continue
        if in_str is not None:
            if ch == "\\":
                i += 2
                continue
            if ch == in_str:
                in_str = None
            elif in_str == "`" and ch == "$" and nxt == "{":
                stack.append(("${", line))
                in_str = None
                i += 2
                continue
            i += 1
            continue
        if ch == "/" and nxt == "/":
            in_line_comment = True
            i += 2
            continue
        if ch == "/" and nxt == "*":
            in_block_comment = True
            i += 2
            continue
        if ch in ('"', "'", "`"):
            in_str = ch
            i += 1
            continue
        if ch in "([{":
            stack.append((ch, line))
        elif ch in ")]}":
            assert stack, f"{path.name}:{line} delimitador de fechamento inesperado '{ch}'"
            top, top_line = stack[-1]
            if ch == "}" and top == "${":
                stack.pop()
                in_str = "`"
            elif top == pairs[ch]:
                stack.pop()
            else:
                raise AssertionError(
                    f"{path.name}:{line} delimitador incompatível '{top}' (linha {top_line}) "
                    f"vs '{ch}'"
                )
        i += 1
    assert not stack, f"{path.name} possui delimitadores abertos: {stack[:5]}"


def test_cli_tri_3pl_real_catalog_and_errors() -> None:
    runner = CliRunner()
    res = runner.invoke(
        main,
        [
            "tri-3pl",
            "--ano",
            "2025",
            "--area",
            "MT",
            "--cor",
            "AZUL",
            "--respostas",
            _sample_respostas_45(),
            "--json",
        ],
    )
    assert res.exit_code == 0, res.output
    data = json.loads(res.output)
    _assert_no_copyright_keys(data)
    assert data["ano"] == 2025
    assert data["area"] == "MT"
    assert data["cor"] == "AZUL"
    assert 0.0 <= data["nota_estimada"] <= 1000.0
    assert data["resumo_distratores"]["total_erros"] == len(data["erros"])
    assert "não oficial INEP" in data["nota_metodologica"]
    assert "PDF oficial do INEP" in data["nota_zero_copyright"]

    # Modo texto exibe nota metodológica não oficial INEP
    txt = runner.invoke(
        main,
        [
            "tri-3pl",
            "--ano",
            "2025",
            "--area",
            "MT",
            "--cor",
            "AZUL",
            "--respostas",
            _sample_respostas_45(),
        ],
    )
    assert txt.exit_code == 0, txt.output
    assert "não oficial INEP" in txt.output

    # LC exige --lingua
    lc_missing = runner.invoke(
        main,
        [
            "tri-3pl",
            "--ano",
            "2025",
            "--area",
            "LC",
            "--cor",
            "AZUL",
            "--respostas",
            _sample_respostas_45(),
        ],
    )
    assert lc_missing.exit_code != 0

    for alias, esperado in (("ingles", "0"), ("inglês", "0"), ("en", "0"), ("es", "1")):
        lc_ok = runner.invoke(
            main,
            [
                "tri-3pl",
                "--ano",
                "2025",
                "--area",
                "LC",
                "--cor",
                "AZUL",
                "--lingua",
                alias,
                "--respostas",
                _sample_respostas_45(),
                "--json",
            ],
        )
        assert lc_ok.exit_code == 0, lc_ok.output
        assert json.loads(lc_ok.output)["tp_lingua"] == esperado

    # Menos de 45 marcações deve falhar
    bad_len = runner.invoke(
        main,
        ["tri-3pl", "--ano", "2025", "--area", "MT", "--cor", "AZUL", "--respostas", "ABC"],
    )
    assert bad_len.exit_code != 0


def test_cli_habilidades_percentil_e_redacao_stats() -> None:
    runner = CliRunner()

    hab = runner.invoke(
        main,
        [
            "habilidades-enem",
            "--area",
            "MT",
            "--nota-atual",
            "560",
            "--nota-alvo",
            "740",
            "--limite",
            "5",
            "--ano",
            "2025",
            "--estrategia",
            "--json",
        ],
    )
    assert hab.exit_code == 0, hab.output
    hab_data = json.loads(hab.output)
    _assert_no_copyright_keys(hab_data)
    assert hab_data["area"] == "MT"
    assert len(hab_data["habilidades"]) <= 5
    assert "autosseleção" in hab_data["nota_metodologica"].lower()
    assert hab_data["estrategia_fadiga"] is not None
    assert "2025" in hab_data["estrategia_fadiga"]

    hab_bad = runner.invoke(
        main,
        ["habilidades-enem", "--area", "MT", "--nota-atual", "700", "--nota-alvo", "600"],
    )
    assert hab_bad.exit_code != 0

    pct = runner.invoke(
        main,
        [
            "percentil-enem",
            "--nota",
            "720",
            "--prova",
            "MT",
            "--ano",
            "2025",
            "--uf",
            "SP",
            "--json",
        ],
    )
    assert pct.exit_code == 0, pct.output
    pct_data = json.loads(pct.output)
    assert pct_data["escopo_solicitado"] == "SP"
    assert pct_data["edicao"]["escopo"] == "SP"
    assert pct_data["brasil"]["escopo"] == "BR"
    assert pct_data["uf_resultado"] is not None
    assert pct_data["comparativo_multi_enem"]["escopo"] == "SP"
    assert set(pct_data["comparativo_multi_enem"]["por_ano"].keys()) == {"2023", "2024", "2025"}

    pct_bad = runner.invoke(
        main,
        ["percentil-enem", "--nota", "1200", "--prova", "MT", "--ano", "2025"],
    )
    assert pct_bad.exit_code != 0

    pct_txt = runner.invoke(
        main,
        ["percentil-enem", "--nota", "720", "--prova", "MT", "--ano", "2025", "--uf", "SP"],
    )
    assert pct_txt.exit_code == 0, pct_txt.output
    assert "Nota metodológica:" in pct_txt.output

    red = runner.invoke(
        main,
        [
            "redacao-stats",
            "--c1",
            "160",
            "--c2",
            "160",
            "--c3",
            "120",
            "--c4",
            "160",
            "--c5",
            "120",
            "--incluir-ausente",
            "--json",
        ],
    )
    assert red.exit_code == 0, red.output
    red_data = json.loads(red.output)
    assert set(red_data["denominadores"].keys()) >= {
        "total_registros",
        "avaliadas_n",
        "redacoes_validas_n",
    }
    assert red_data["comparativo_gargalos"] is not None
    assert red_data["avaliadores"]["av4_n"] <= red_data["avaliadores"]["av3_n"]
    assert any(
        "não exclusivo" in nota and "AV4" in nota for nota in red_data["notas_metodologicas"]
    )
    assert any("|AV1 - AV2| > 80" in nota for nota in red_data["notas_metodologicas"])
    assert any(item["codigo"] == "ausente" for item in red_data["nota_zero"])

    red_txt = runner.invoke(main, ["redacao-stats"])
    assert red_txt.exit_code == 0, red_txt.output
    assert "subconjunto não exclusivo de AV3" in red_txt.output
    assert "|AV1 - AV2| > 80" in red_txt.output
    assert "Divergência |AV1 - AV2| > 80 pts (top 2): C5 2,78%, C2 1,33%" in red_txt.output

    red_partial = runner.invoke(main, ["redacao-stats", "--c1", "160"])
    assert red_partial.exit_code != 0


def test_cli_escolas_enem_and_legacy_shard(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    runner = CliRunner()

    # Shard legado (sem bloco enem)
    leg_dir = tmp_path / "legacy"
    leg_dir.mkdir()
    (leg_dir / "escolas-DF.json.gz").write_bytes(DF_SAMPLE_PATH.read_bytes())
    leg_man = leg_dir / "escolas-manifest.json"
    leg_man.write_bytes(DF_MANIFEST_PATH.read_bytes())
    monkeypatch.setenv("ESTUDANTE_BR_ESCOLAS_DIR", str(leg_dir))
    monkeypatch.setenv("ESTUDANTE_BR_ESCOLAS_MANIFEST_PATH", str(leg_man))

    leg_res = runner.invoke(main, ["escolas", "--uf", "DF", "--limite", "3", "--json"])
    assert leg_res.exit_code == 0, leg_res.output
    leg_json = json.loads(leg_res.output)
    assert leg_json["enem_disponivel_no_shard"] is False
    assert all(e["enem_status"] == "sem_dados_enem_no_shard" for e in leg_json["escolas"])

    # Shard enriquecido com ENEM 2024-2025 e Delta vs. Pares
    enem_dir = tmp_path / "enem"
    enem_dir.mkdir()
    enem_man = _write_enem_enriched_df_shard(enem_dir)
    monkeypatch.setenv("ESTUDANTE_BR_ESCOLAS_DIR", str(enem_dir))
    monkeypatch.setenv("ESTUDANTE_BR_ESCOLAS_MANIFEST_PATH", str(enem_man))

    en_txt = runner.invoke(main, ["escolas", "--uf", "DF", "--limite", "3"])
    assert en_txt.exit_code == 0, en_txt.output
    assert "ENEM 2025:" in en_txt.output
    assert "Delta pares:" in en_txt.output
    assert "Alerta:" in en_txt.output

    en_json_res = runner.invoke(main, ["escolas", "--uf", "DF", "--limite", "3", "--json"])
    assert en_json_res.exit_code == 0, en_json_res.output
    en_json = json.loads(en_json_res.output)
    assert en_json["enem_disponivel_no_shard"] is True
    assert en_json["total_com_enem"] == 6
    assert en_json["escolas"][0]["enem_status"] == "disponivel"
    assert en_json["escolas"][0]["enem_delta_pares"]["status"] == "ok"
    assert any("LGPD" in a for a in en_json["alertas"])


def test_mcp_four_new_tools_and_escolas_enem(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    enem_dir = tmp_path / "enem"
    enem_dir.mkdir()
    enem_man = _write_enem_enriched_df_shard(enem_dir)
    monkeypatch.setenv("ESTUDANTE_BR_ESCOLAS_DIR", str(enem_dir))
    monkeypatch.setenv("ESTUDANTE_BR_ESCOLAS_MANIFEST_PATH", str(enem_man))

    mt_cad = listar_cadernos_disponiveis(2025, "MT")[0]
    server = create_mcp_server()

    async def _run() -> None:
        tools = await server.list_tools()
        assert len(tools) == 41
        by_name = {t.name: t for t in tools}
        # Annotations obrigatórias em TODAS as 41 tools MCP
        for tool in tools:
            ann = tool.annotations
            assert ann is not None, tool.name
            assert ann.read_only_hint is True, tool.name
            assert ann.destructive_hint is False, tool.name
            assert ann.idempotent_hint is True, tool.name
            assert ann.open_world_hint is False, tool.name
        for name in NEW_TOOL_NAMES:
            assert name in by_name

        # 1. estimar_tri_3pl_enem
        tri_res = await server.call_tool(
            "estimar_tri_3pl_enem",
            {
                "entrada": {
                    "ano": 2025,
                    "area": "MT",
                    "co_prova": mt_cad.co_prova,
                    "respostas": _sample_respostas_45(),
                }
            },
        )
        assert isinstance(tri_res, CallToolResult)
        assert tri_res.is_error is False
        assert tri_res.structured_content is not None
        _assert_no_copyright_keys(tri_res.structured_content)
        assert tri_res.structured_content["co_prova"] == mt_cad.co_prova
        assert "não oficial INEP" in tri_res.structured_content["nota_metodologica"]

        # Rejeita chaves proibidas de PII e microdados
        for bad_key, bad_val in (
            ("cpf", "12345678901"),
            ("NU_INSCRICAO", "251000123456"),
            ("NU_SEQUENCIAL", "999999"),
            ("nome", "Estudante Teste"),
            ("CO_ESCOLA", "53000010"),
        ):
            with pytest.raises(ToolError):
                await server.call_tool(
                    "estimar_tri_3pl_enem",
                    {
                        "entrada": {
                            "ano": 2025,
                            "area": "MT",
                            "cor": "AZUL",
                            "respostas": _sample_respostas_45(),
                            bad_key: bad_val,
                        }
                    },
                )

        # 2. diagnosticar_habilidades_enem (LC sem estrategia ainda traz autosseleção)
        hab_lc_res = await server.call_tool(
            "diagnosticar_habilidades_enem",
            {
                "entrada": {
                    "area": "LC",
                    "nota_atual": 520,
                    "nota_alvo": 710,
                    "limite": 5,
                    "incluir_estrategia": False,
                }
            },
        )
        assert isinstance(hab_lc_res, CallToolResult)
        assert hab_lc_res.is_error is False
        assert hab_lc_res.structured_content is not None
        _assert_no_copyright_keys(hab_lc_res.structured_content)
        assert "autosseleção" in hab_lc_res.structured_content["nota_metodologica"].lower()
        assert hab_lc_res.structured_content["estrategia_fadiga"] is None

        hab_res = await server.call_tool(
            "diagnosticar_habilidades_enem",
            {
                "entrada": {
                    "area": "CN",
                    "nota_atual": 520,
                    "nota_alvo": 710,
                    "limite": 5,
                    "incluir_estrategia": True,
                }
            },
        )
        assert isinstance(hab_res, CallToolResult)
        assert hab_res.is_error is False
        assert hab_res.structured_content is not None
        _assert_no_copyright_keys(hab_res.structured_content)
        assert "autosseleção" in hab_res.structured_content["nota_metodologica"].lower()

        with pytest.raises(ToolError):
            await server.call_tool(
                "diagnosticar_habilidades_enem",
                {
                    "entrada": {
                        "area": "CN",
                        "nota_atual": 520,
                        "nota_alvo": 710,
                        "campo_extra": 123,
                    }
                },
            )

        # 3. consultar_percentil_enem
        pct_res = await server.call_tool(
            "consultar_percentil_enem",
            {"entrada": {"nota": 700, "prova": "RED", "ano": 2025, "uf": "MG"}},
        )
        assert isinstance(pct_res, CallToolResult)
        assert pct_res.is_error is False
        assert pct_res.structured_content is not None
        assert pct_res.structured_content["escopo_solicitado"] == "MG"
        assert pct_res.structured_content["brasil"]["escopo"] == "BR"

        # 4. estatisticas_redacao_enem
        red_res = await server.call_tool(
            "estatisticas_redacao_enem",
            {
                "entrada": {
                    "competencias": {"C1": 160, "C2": 120, "C3": 160, "C4": 160, "C5": 120},
                    "faixa": "600-700",
                }
            },
        )
        assert isinstance(red_res, CallToolResult)
        assert red_res.is_error is False
        assert red_res.structured_content is not None
        assert red_res.structured_content["comparativo_gargalos"] is not None
        assert red_res.structured_content["faixa_selecionada"]["faixa"] == "600-700"
        assert set(red_res.structured_content["denominadores"].keys()) >= {
            "total_registros",
            "avaliadas_n",
            "redacoes_validas_n",
        }
        notas_red = red_res.structured_content["notas_metodologicas"]
        assert any("|AV1 - AV2| > 80" in n for n in notas_red)
        assert any("não exclusivo" in n and "AV4" in n for n in notas_red)
        assert (
            red_res.structured_content["avaliadores"]["av4_n"]
            <= red_res.structured_content["avaliadores"]["av3_n"]
        )

        # Chaves duplicadas após normalização devem ser rejeitadas
        with pytest.raises(ToolError):
            await server.call_tool(
                "estatisticas_redacao_enem",
                {
                    "entrada": {
                        "competencias": {"c1": 160, "C1": 120, "C2": 160, "C3": 160, "C4": 160},
                    }
                },
            )

        # 5. buscar_escolas_educacao_basica expandida com ENEM + Delta vs. Pares
        esc_res = await server.call_tool(
            "buscar_escolas_educacao_basica",
            {"entrada": {"uf": "DF", "limite": 3}},
        )
        assert isinstance(esc_res, CallToolResult)
        assert esc_res.is_error is False
        assert esc_res.structured_content is not None
        assert esc_res.structured_content["enem_disponivel_no_shard"] is True
        assert esc_res.structured_content["enem_red_inclui_zeros"] is True
        assert esc_res.structured_content["escolas"][0]["enem_delta_pares"] is not None
        assert any("LGPD" in a for a in esc_res.structured_content["alertas"])
        assert any("zero" in a.lower() for a in esc_res.structured_content["alertas"])

    asyncio.run(_run())


def test_cross_surface_parity_and_wiring() -> None:
    mcp_names = sorted(t.name for t in asyncio.run(create_mcp_server().list_tools()))
    assert len(mcp_names) == 41

    webmcp_text = WEBMCP_JS.read_text(encoding="utf-8")
    webmcp_names = sorted(re.findall(r'^\s{6}name:\s*"([a-z0-9_]+)",', webmcp_text, re.M))
    assert webmcp_names == mcp_names

    for path in (LLMS_TXT, LLMS_FULL_TXT, SERVER_JSON):
        assert b"\r" not in path.read_bytes(), f"CRLF encontrado em {path.name}"

    llms_text = LLMS_TXT.read_text(encoding="utf-8")
    llms_full_text = LLMS_FULL_TXT.read_text(encoding="utf-8")
    assert "41 tools read-only" in llms_text
    assert "41 tools `readOnlyHint: true`" in llms_full_text
    assert "41 Tools Read-Only" in llms_full_text
    assert "NU_INSCRICAO" in llms_full_text
    assert "NU_SEQUENCIAL" in llms_full_text
    assert "CO_ESCOLA" in llms_full_text
    assert "não oficial INEP" in llms_full_text
    for name in mcp_names:
        assert f"`{name}`" in llms_text, f"{name} ausente em web/llms.txt"
        assert f"`{name}`" in llms_full_text, f"{name} ausente em web/llms-full.txt"

    server_data = json.loads(SERVER_JSON.read_text(encoding="utf-8"))
    assert server_data["version"] == __version__
    assert "41 tools" in server_data["description"]
    assert len(server_data["description"]) <= 100

    sw_text = SW_JS.read_text(encoding="utf-8")
    assert 'const CACHE_NAME = "estudante-br-v0.14.0-eco1' in sw_text
    assert '"./js/webmcp.js"' in sw_text

    # Cabeamento dos loaders ENEM lazy em app.js e webmcp.js
    app_text = APP_JS.read_text(encoding="utf-8")
    for loader in (
        "ensureEnemTriCurvas",
        "ensureEnemPercentis",
        "ensureEnemItens",
        "ensureEnemCadernos",
        "ensureEnemHabilidades",
    ):
        assert loader in app_text, f"{loader} ausente em web/js/app.js"
        assert loader in webmcp_text, f"{loader} ausente em web/js/webmcp.js"

    _check_js_delimiters(WEBMCP_JS)
    _check_js_delimiters(APP_JS)


@pytest.mark.skipif(shutil.which("node") is None, reason="node ausente no ambiente local")
def test_node_webmcp_new_enem_tools() -> None:
    from estudante_br.estudo import (
        EstatisticasRedacaoEnemInput,
        HabilidadesEnemInput,
        PercentilEnemInput,
        Tri3plEnemInput,
        consultar_percentil_enem_tool,
        diagnosticar_habilidades_enem_tool,
        estatisticas_redacao_enem,
        estimar_tri_3pl_enem,
    )

    py_tri = estimar_tri_3pl_enem(
        Tri3plEnemInput(ano=2025, area="MT", cor="AZUL", respostas=_sample_respostas_45())
    )
    py_gps = diagnosticar_habilidades_enem_tool(
        HabilidadesEnemInput(area="MT", nota_atual=560, nota_alvo=740, limite=5)
    )
    py_pct = consultar_percentil_enem_tool(
        PercentilEnemInput(nota=720, prova="MT", ano=2025, uf="SP")
    )
    py_red = estatisticas_redacao_enem(
        EstatisticasRedacaoEnemInput(
            competencias={"C1": 160, "C2": 120, "C3": 160, "C4": 160, "C5": 120}
        )
    )
    py_pct_val = float(py_pct.edicao.percentil) if py_pct.edicao.percentil is not None else None
    py_gargalo = (
        py_red.comparativo_gargalos.gargalo_principal.codigo
        if py_red.comparativo_gargalos and py_red.comparativo_gargalos.gargalo_principal
        else ""
    )

    script = f"""
import assert from "node:assert/strict";
import fs from "node:fs";
import zlib from "node:zlib";
import {{ buildWebMcpTools }} from "./web/js/webmcp.js";

const loadGz = (p) => JSON.parse(zlib.gunzipSync(fs.readFileSync(p)).toString("utf8"));
const paramsData = JSON.parse(fs.readFileSync("./web/data/params.json", "utf8"));
const enemTriCurvasData = loadGz("./web/data/enem-tri-curvas.json.gz");
const enemPercentisData = loadGz("./web/data/enem-percentis.json.gz");
const enemItensData = loadGz("./web/data/enem-itens-2023-2025.json.gz");
const enemCadernosData = loadGz("./web/data/enem-cadernos-2023-2025.json.gz");
const enemHabilidadesData = loadGz("./web/data/enem-habilidades.json.gz");

const forbiddenCopyrightKeys = new Set({json.dumps(sorted(FORBIDDEN_COPYRIGHT_KEYS))});
function assertZeroCopyright(value, path = "$", seen = new WeakSet()) {{
  if (value === null || typeof value !== "object") {{
    return;
  }}
  if (seen.has(value)) {{
    return;
  }}
  seen.add(value);
  if (Array.isArray(value)) {{
    for (let i = 0; i < value.length; i += 1) {{
      assertZeroCopyright(value[i], `${{path}}[${{i}}]`, seen);
    }}
    return;
  }}
  for (const [key, child] of Object.entries(value)) {{
    assert.ok(
      !forbiddenCopyrightKeys.has(key.toLowerCase()),
      `Chave proibida (Zero-Copyright): ${{path}}.${{key}}`,
    );
    assertZeroCopyright(child, `${{path}}.${{key}}`, seen);
  }}
}}
assert.throws(
  () => assertZeroCopyright({{ nested: {{ texto_base: "x" }} }}),
  /Chave proibida \\(Zero-Copyright\\): \\$\\.nested\\.texto_base/,
);
assert.throws(
  () => assertZeroCopyright({{ items: [{{ TEXTO_APOIO: "x" }}] }}),
  /Chave proibida \\(Zero-Copyright\\): \\$\\.items\\[0\\]\\.TEXTO_APOIO/,
);

const calls = {{ curvas: 0, pct: 0, itens: 0, cadernos: 0, hab: 0 }};
const tools = buildWebMcpTools({{
  paramsData,
  ensureEnemTriCurvas: async () => {{ calls.curvas += 1; return enemTriCurvasData; }},
  ensureEnemPercentis: async () => {{ calls.pct += 1; return enemPercentisData; }},
  ensureEnemItens: async () => {{ calls.itens += 1; return enemItensData; }},
  ensureEnemCadernos: async () => {{ calls.cadernos += 1; return enemCadernosData; }},
  ensureEnemHabilidades: async () => {{ calls.hab += 1; return enemHabilidadesData; }},
}});
assert.equal(tools.length, 41);
for (const t of tools) {{
  assert.equal(t.annotations.readOnlyHint, true, t.name);
  assert.equal(t.annotations.destructiveHint, false, t.name);
  assert.equal(t.annotations.openWorldHint, false, t.name);
}}

const byName = new Map(tools.map((t) => [t.name, t]));
for (const n of [
  "estimar_tri_3pl_enem",
  "diagnosticar_habilidades_enem",
  "consultar_percentil_enem",
  "estatisticas_redacao_enem",
]) {{
  assert.equal(byName.get(n).inputSchema.additionalProperties, false, n);
}}

const triCrono = await byName.get("estimar_tri_e_cronograma").execute({{ acertos_mt: 30 }});
assert.equal(triCrono.ok, true);
assert.ok(calls.curvas >= 1);
assertZeroCopyright(triCrono.resultado);

const fallbackTools = buildWebMcpTools({{
  paramsData,
  ensureEnemTriCurvas: async () => {{ throw new Error("offline"); }},
}});
const fbTool = fallbackTools.find((t) => t.name === "estimar_tri_e_cronograma");
const fbRes = await fbTool.execute({{ acertos_mt: 30 }});
assert.equal(fbRes.ok, true);

const tri3pl = await byName.get("estimar_tri_3pl_enem").execute({{
  ano: 2025, area: "MT", cor: "AZUL", respostas: "ABCDE".repeat(8) + "AB.D*",
}});
assert.equal(tri3pl.ok, true);
assert.equal(tri3pl.resultado.nota_estimada, {py_tri.nota_estimada});
assert.equal(
  tri3pl.resultado.resumo_distratores.custo_total_top5_pts,
  {py_tri.resumo_distratores.custo_total_top5_pts},
);
assert.ok(tri3pl.resultado.nota_metodologica.includes("não oficial INEP"));
assert.ok(calls.itens >= 1 && calls.cadernos >= 1);
assertZeroCopyright(tri3pl.resultado);

const lcNoLang = await byName.get("estimar_tri_3pl_enem").execute({{
  ano: 2025, area: "LC", cor: "AZUL", respostas: "ABCDE".repeat(8) + "AB.D*",
}});
assert.equal(lcNoLang.ok, false);
const lcOk = await byName.get("estimar_tri_3pl_enem").execute({{
  ano: 2025, area: "LC", cor: "AZUL", tp_lingua: "0", respostas: "ABCDE".repeat(8) + "AB.D*",
}});
assert.equal(lcOk.ok, true);
assertZeroCopyright(lcOk.resultado);

const r9 = "ABCDE".repeat(9);
for (const badPayload of [
  {{ ano: 2025, area: "MT", cor: "AZUL", respostas: r9, nu_inscricao: "251000123456" }},
  {{ ano: 2025, area: "MT", cor: "AZUL", respostas: r9, nu_sequencial: "123" }},
  {{ ano: 2025, area: "MT", cor: "AZUL", respostas: r9, co_escola: "53000010" }},
  {{ ano: 2025, area: "MT", cor: "AZUL", respostas: r9, extra_key: 1 }},
  {{ ano: 2025, area: "MT", cor: "AZUL", respostas: r9, cpf: "" }},
  {{ ano: 2022, area: "MT", cor: "AZUL", respostas: r9 }},
  {{ ano: "2025", area: "MT", cor: "AZUL", respostas: r9 }},
  {{ ano: "abc", area: "MT", cor: "AZUL", respostas: r9 }},
]) {{
  const bad = await byName.get("estimar_tri_3pl_enem").execute(badPayload);
  assert.equal(bad.ok, false, JSON.stringify(badPayload));
}}

const gps = await byName.get("diagnosticar_habilidades_enem").execute({{
  area: "MT", nota_atual: 560, nota_alvo: 740, limite: 5, incluir_estrategia: true,
}});
assert.equal(gps.ok, true);
assert.ok(calls.hab >= 1);
assert.ok(gps.resultado.nota_metodologica.toLowerCase().includes("autosseleção"));
assert.equal(
  gps.resultado.habilidades[0].habilidade,
  {json.dumps(py_gps.habilidades[0].habilidade)},
);
assertZeroCopyright(gps.resultado);
const gpsBadAno = await byName.get("diagnosticar_habilidades_enem").execute({{
  area: "MT", nota_atual: 560, nota_alvo: 740, ano: "2025",
}});
assert.equal(gpsBadAno.ok, false);

const pct = await byName.get("consultar_percentil_enem").execute({{
  nota: 720, prova: "MT", ano: 2025, uf: "SP",
}});
assert.equal(pct.ok, true);
assert.ok(calls.pct >= 1);
assert.equal(pct.resultado.escopo_solicitado, "SP");
assert.equal(pct.resultado.edicao.percentil, {json.dumps(py_pct_val)});
assertZeroCopyright(pct.resultado);
const pctBadAno = await byName.get("consultar_percentil_enem").execute({{
  nota: 720, prova: "MT", ano: "2025",
}});
assert.equal(pctBadAno.ok, false);

const red = await byName.get("estatisticas_redacao_enem").execute({{
  competencias: {{ C1: 160, C2: 120, C3: 160, C4: 160, C5: 120 }},
}});
assert.equal(red.ok, true);
assert.ok(red.resultado.comparativo_gargalos !== null);
assert.equal(red.resultado.comparativo_gargalos.gargalo_principal.codigo, {json.dumps(py_gargalo)});
assertZeroCopyright(red.resultado);
const redBadFaixa = await byName.get("estatisticas_redacao_enem").execute({{ faixa: "900+" }});
assert.equal(redBadFaixa.ok, false);
const redBadEmpty = await byName.get("estatisticas_redacao_enem").execute({{ competencias: "" }});
assert.equal(redBadEmpty.ok, false);
const redDup = await byName.get("estatisticas_redacao_enem").execute({{
  competencias: {{ c1: 160, C1: 120, C2: 160, C3: 160, C4: 160 }},
}});
assert.equal(redDup.ok, false);
console.log("WEBMCP_ENEM_NODE_OK");
"""
    proc = subprocess.run(
        ["node", "--input-type=module"],
        cwd=ROOT,
        input=script,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    )
    assert "WEBMCP_ENEM_NODE_OK" in proc.stdout
