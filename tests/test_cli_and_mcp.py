"""Testes de integração offline da CLI Click e do servidor MCP SDK v2 (stdio E2E)."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import CallToolResult

from estudante_br import __version__, cli
from estudante_br.core.snapshot import SnapshotUpdateResult
from estudante_br.mcp_server import create_mcp_server


def test_cli_all_subcommands_offline(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    runner = CliRunner()

    ver = runner.invoke(cli.main, ["--version"])
    assert ver.exit_code == 0
    assert __version__ in ver.output

    params_list = runner.invoke(cli.main, ["params", "--list"])
    assert params_list.exit_code == 0
    assert "2026-12" in params_list.output

    params_json = runner.invoke(cli.main, ["params", "--json"])
    assert params_json.exit_code == 0
    params_data = json.loads(params_json.output)
    assert params_data["catalogo_manifest"]["total_ofertas"] >= 6000

    cotas = runner.invoke(
        cli.main,
        [
            "cotas",
            "--escola-publica",
            "--renda",
            "2000",
            "--pessoas",
            "4",
            "--ppi",
            "pardo",
            "--json",
        ],
    )
    assert cotas.exit_code == 0
    assert json.loads(cotas.output)["modalidade_mais_especifica"] == "LB_PPI"

    sisu = runner.invoke(
        cli.main,
        [
            "sisu",
            "-e",
            "2024:650:660:640:720:840",
            "-e",
            "2026:690:680:670:760:920",
            "--curso",
            "Engenharia",
            "--uf",
            "SP",
            "--limite",
            "2",
            "--json",
        ],
    )
    assert sisu.exit_code == 0
    sisu_data = json.loads(sisu.output)
    assert sisu_data["edicoes_validas"] == [2024, 2026]
    assert len(sisu_data["ofertas"]) >= 1

    sisu_single = runner.invoke(
        cli.main,
        [
            "sisu",
            "--ano",
            "2026",
            "--lc",
            "650",
            "--ch",
            "660",
            "--cn",
            "640",
            "--mt",
            "710",
            "--red",
            "820",
            "--curso",
            "Direito",
            "--uf",
            "BA",
            "--limite",
            "2",
        ],
    )
    assert sisu_single.exit_code == 0
    assert "Aviso legal:" in sisu_single.output

    fies = runner.invoke(
        cli.main,
        [
            "fies",
            "--mensalidade",
            "2400",
            "--renda",
            "1500",
            "--pessoas",
            "3",
            "--cadunico",
            "--json",
        ],
    )
    assert fies.exit_code == 0
    assert json.loads(fies.output)["modalidade"] == "fies_social"

    bolsas = runner.invoke(
        cli.main,
        [
            "bolsas",
            "--renda",
            "1200",
            "--pessoas",
            "4",
            "-v",
            "pibic",
            "-v",
            "auxilio_pnaes",
            "--json",
        ],
    )
    assert bolsas.exit_code == 0
    assert json.loads(bolsas.output)["acumulo_valido"] is True

    estagio = runner.invoke(
        cli.main,
        [
            "estagio",
            "--horas-dia",
            "6",
            "--horas-semana",
            "30",
            "--meses",
            "6",
            "--bolsa",
            "1200",
            "--json",
        ],
    )
    assert estagio.exit_code == 0
    assert json.loads(estagio.output)["dias_recesso_total_acumulado"] == 15

    aprendiz = runner.invoke(
        cli.main,
        ["aprendiz", "--idade", "18", "--horas-dia", "6", "--horas-semana", "30", "--json"],
    )
    assert aprendiz.exit_code == 0
    assert json.loads(aprendiz.output)["jornada_conforme"] is True

    meia = runner.invoke(
        cli.main,
        [
            "meia-entrada",
            "--nivel",
            "graduacao",
            "--idade",
            "21",
            "--cadunico",
            "--renda-total",
            "1621",
            "--uf",
            "SP",
            "--json",
        ],
    )
    assert meia.exit_code == 0
    meia_data = json.loads(meia.output)
    assert meia_data["direito_meia_entrada_estudante"] is True
    assert meia_data["direito_meia_entrada_id_jovem"] is True

    cotas_tec = runner.invoke(
        cli.main,
        [
            "cotas-tecnico",
            "--fundamental-publico",
            "--renda",
            "2000",
            "--pessoas",
            "4",
            "--ppi",
            "pardo",
            "--json",
        ],
    )
    assert cotas_tec.exit_code == 0
    assert json.loads(cotas_tec.output)["modalidade_mais_especifica"] == "LB_PPI"

    partiu_if = runner.invoke(
        cli.main,
        [
            "partiu-if",
            "--matriculado-9-publica",
            "--renda",
            "1800",
            "--pessoas",
            "3",
            "--ppi",
            "preto",
            "--json",
        ],
    )
    assert partiu_if.exit_code == 0
    assert json.loads(partiu_if.output)["situacao"] == "prioritario_partiu_if"

    etec = runner.invoke(
        cli.main,
        [
            "etec",
            "--acertos",
            "45",
            "--afrodescendente",
            "--escola-publica",
            "--pcd",
            "--json",
        ],
    )
    assert etec.exit_code == 0
    etec_data = json.loads(etec.output)
    assert etec_data["nota_final"] == "50.85"
    assert etec_data["supera_maximo_prova"] is True

    cert = runner.invoke(
        cli.main,
        [
            "certificacao",
            "--exame",
            "enem_medio",
            "--idade",
            "21",
            "--lc",
            "580",
            "--ch",
            "590",
            "--cn",
            "460",
            "--mt",
            "440",
            "--red",
            "480",
            "--uf",
            "SP",
            "--json",
        ],
    )
    assert cert.exit_code == 0
    cert_data = json.loads(cert.output)
    assert cert_data["status_geral"] == "declaracao_parcial"
    assert cert_data["areas_para_declaracao_parcial"] == ["humanas", "natureza"]

    rotas_eja = runner.invoke(
        cli.main,
        [
            "rotas-eja",
            "--idade",
            "20",
            "--escolaridade",
            "medio_incompleto",
            "--tecnico",
            "--cadunico",
            "--uf",
            "SP",
            "--json",
        ],
    )
    assert rotas_eja.exit_code == 0
    rotas_data = json.loads(rotas_eja.output)
    assert rotas_data["potencial_pe_de_meia_eja"] is True
    assert rotas_data["rotas_recomendadas"][0]["codigo"] == "proeja_tecnico_if"

    monkeypatch.setattr(
        cli,
        "update_sisu_snapshot",
        lambda **kwargs: SnapshotUpdateResult(
            atualizado=False,
            origem="embutido",
            tag_release="data-sisu-2027-01",
            sha256_anterior="a" * 64,
            sha256_novo="a" * 64,
            total_ofertas=6863,
            cache_path=str(tmp_path / "sisu-catalog.json.gz"),
            mensagem="Sincronizado (mock).",
        ),
    )
    upd = runner.invoke(cli.main, ["update-data", "--check-only", "--json"])
    assert upd.exit_code == 0
    assert json.loads(upd.output)["tag_release"] == "data-sisu-2027-01"

    bad_pii = runner.invoke(
        cli.main,
        ["sisu", "-e", "2026:650:650:650:650:650", "--curso", "Direito 123.456.789-01"],
    )
    assert bad_pii.exit_code != 0
    assert "zero-PII" in bad_pii.output


def test_mcp_server_in_memory_tools_annotations_resources_and_zero_pii() -> None:
    server = create_mcp_server()

    async def _run() -> dict[str, Any]:
        tools = await server.list_tools()
        assert len(tools) == 12
        for tool in tools:
            assert tool.annotations is not None
            assert tool.annotations.read_only_hint is True
            assert tool.annotations.destructive_hint is False
            assert tool.annotations.idempotent_hint is True
            assert tool.annotations.open_world_hint is False

        cotas_res = await server.call_tool(
            "classificar_cotas_sisu",
            {
                "entrada": {
                    "escola_publica_integral": True,
                    "renda_familiar_bruta_mensal": "1000",
                    "pessoas_familia": 2,
                    "autodeclarado_ppi": "preto",
                }
            },
        )
        assert isinstance(cotas_res, CallToolResult)
        assert cotas_res.is_error is False
        assert cotas_res.structured_content is not None
        assert cotas_res.structured_content["modalidade_mais_especifica"] == "LB_PPI"

        sisu_res = await server.call_tool(
            "simular_sisu_multi_enem",
            {
                "entrada": {
                    "edicoes_enem": [
                        {
                            "ano": 2026,
                            "linguagens": "680",
                            "humanas": "690",
                            "natureza": "670",
                            "matematica": "730",
                            "redacao": "880",
                        }
                    ],
                    "curso_busca": "Medicina",
                    "uf": "MG",
                    "limite": 2,
                }
            },
        )
        assert isinstance(sisu_res, CallToolResult)
        assert sisu_res.is_error is False
        assert sisu_res.structured_content is not None
        assert sisu_res.structured_content["total_ofertas_filtradas"] > 0

        etec_res = await server.call_tool(
            "calcular_vestibulinho_etec",
            {
                "entrada": {
                    "acertos": 45,
                    "afrodescendente": True,
                    "escolaridade_publica_fundamental_6_ao_9": True,
                }
            },
        )
        assert isinstance(etec_res, CallToolResult)
        assert etec_res.is_error is False
        assert etec_res.structured_content is not None
        assert etec_res.structured_content["nota_final"] == "50.85"

        with pytest.raises(ToolError):
            await server.call_tool(
                "classificar_cotas_sisu",
                {
                    "entrada": {
                        "escola_publica_integral": True,
                        "renda_familiar_bruta_mensal": "1000",
                        "pessoas_familia": 2,
                        "cpf": "12345678901",
                    }
                },
            )

        param_raw = await server.read_resource("estudante-br://parametros/2026-12")
        manifest_raw = await server.read_resource("estudante-br://catalogo-sisu/manifesto")
        assert isinstance(param_raw, list)
        assert isinstance(manifest_raw, list)
        return {
            "tool_names": sorted(t.name for t in tools),
            "param_text": str(param_raw[0].content),
            "manifest_text": str(manifest_raw[0].content),
        }

    out = asyncio.run(_run())
    assert out["tool_names"] == [
        "avaliar_certificacao_eja",
        "calcular_direitos_aprendiz",
        "calcular_direitos_estagio",
        "calcular_vestibulinho_etec",
        "classificar_cotas_sisu",
        "classificar_cotas_tecnico",
        "consultar_meia_entrada_e_passe_livre",
        "orientar_rotas_eja",
        "simular_fies_financeiro",
        "simular_sisu_multi_enem",
        "verificar_partiu_if",
        "verificar_pnaes_e_acumulo_bolsas",
    ]
    assert json.loads(out["param_text"])["parametros"]["salario_minimo"]["mensal"] == "1621.00"
    assert json.loads(out["manifest_text"])["manifesto"]["total_ofertas"] >= 6000


def test_mcp_stdio_client_subprocess_e2e() -> None:
    async def _e2e() -> None:
        server_params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "estudante_br.cli", "serve"],
        )
        async with (
            stdio_client(server_params) as (read, write),
            ClientSession(read, write) as session,
        ):
            init_res = await session.initialize()
            assert init_res.server_info.name == "estudante-br"

            tools_res = await session.list_tools()
            assert len(tools_res.tools) == 12

            call_res = await session.call_tool(
                "calcular_direitos_estagio",
                {
                    "entrada": {
                        "modalidade": "nao_obrigatorio",
                        "horas_dia": "6",
                        "horas_semana": "30",
                        "meses_contrato": 12,
                        "bolsa_mensal": "1500",
                    }
                },
            )
            assert call_res.is_error is False
            assert call_res.structured_content is not None
            assert call_res.structured_content["dias_recesso_total_acumulado"] == 30

            eja_res = await session.call_tool(
                "avaliar_certificacao_eja",
                {
                    "entrada": {
                        "exame": "enem_medio",
                        "idade_data_primeira_prova": 19,
                        "indicou_certificacao_inscricao": True,
                        "nota_linguagens": "500",
                        "nota_humanas": "500",
                        "nota_natureza": "500",
                        "nota_matematica": "500",
                        "nota_redacao": "600",
                        "uf": "SP",
                    }
                },
            )
            assert eja_res.is_error is False
            assert eja_res.structured_content is not None
            assert eja_res.structured_content["status_geral"] == "certificado_conclusao"

            err_res = await session.call_tool(
                "consultar_meia_entrada_e_passe_livre",
                {
                    "entrada": {
                        "nivel_ensino": "graduacao",
                        "idade": 22,
                        "uf": "SP",
                        "email": "estudante@exemplo.br",
                    }
                },
            )
            assert err_res.is_error is True

    asyncio.run(_e2e())
