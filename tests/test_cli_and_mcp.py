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

    prouni = runner.invoke(
        cli.main,
        [
            "prouni",
            "--renda",
            "3200",
            "--pessoas",
            "3",
            "--nota-enem",
            "620",
            "--redacao",
            "760",
            "--ppi",
            "--json",
        ],
    )
    assert prouni.exit_code == 0
    prouni_data = json.loads(prouni.output)
    assert prouni_data["modalidade_bolsa"] == "integral_100"
    assert prouni_data["elegivel_cota_ppi"] is True

    seriados = runner.invoke(
        cli.main,
        [
            "seriados",
            "--programa",
            "pism_ufjf",
            "--n1",
            "80",
            "--n2",
            "85",
            "--alvo",
            "950",
            "--json",
        ],
    )
    assert seriados.exit_code == 0
    assert json.loads(seriados.output)["viavel"] is True

    olimp = runner.invoke(
        cli.main,
        [
            "olimpiadas",
            "--olimpiada",
            "OBMEP",
            "--medalha",
            "ouro",
            "--uf",
            "SP",
            "--json",
        ],
    )
    assert olimp.exit_code == 0
    assert json.loads(olimp.output)["total_elegiveis"] >= 3

    cr_ira = runner.invoke(
        cli.main,
        [
            "cr-ira",
            "--atual",
            "6.8",
            "--creditos-concluidos",
            "80",
            "--creditos-restantes",
            "20",
            "--meta",
            "7.0",
            "--json",
        ],
    )
    assert cr_ira.exit_code == 0
    assert json.loads(cr_ira.output)["meta_viavel"] is True

    acc = runner.invoke(
        cli.main,
        [
            "extensao-acc",
            "--ch-total",
            "3000",
            "--extensao",
            "180",
            "--grupo",
            "pesquisa:90:80",
            "--json",
        ],
    )
    assert acc.exit_code == 0
    assert json.loads(acc.output)["total_acc_excedentes"] == "10.00"

    ies_p = runner.invoke(
        cli.main,
        [
            "ies-privada",
            "--situacao",
            "taxa_emissao_diploma",
            "--valor",
            "250",
            "--json",
        ],
    )
    assert ies_p.exit_code == 0
    assert json.loads(ies_p.output)["irregularidade_detectada"] is True

    abnt = runner.invoke(
        cli.main,
        [
            "abnt",
            "--autoria",
            "SILVA, Maria",
            "--titulo",
            "Ciência aberta",
            "--ano",
            "2024",
            "--json",
        ],
    )
    assert abnt.exit_code == 0
    assert json.loads(abnt.output)["citacao_parenteses_2023"] == "(Silva, 2024)"

    pos_b = runner.invoke(
        cli.main,
        [
            "pos-bolsas",
            "--nivel",
            "doutorado",
            "--orgao-fomento",
            "capes_ds",
            "--atividade",
            "clt_ou_servidor",
            "--parental",
            "--fim-bolsa",
            "2027-03-01",
            "--json",
        ],
    )
    assert pos_b.exit_code == 0
    assert json.loads(pos_b.output)["prorrogacao_parental_dias"] == 180

    suc = runner.invoke(
        cli.main,
        ["sucupira", "--uf", "SP", "--conceito-min", "7", "--json"],
    )
    assert suc.exit_code == 0
    assert json.loads(suc.output)["total_encontrados"] == 2

    tri = runner.invoke(
        cli.main,
        ["tri-cronograma", "--lc", "32", "--mt", "35", "--semanas", "12", "--json"],
    )
    assert tri.exit_code == 0
    tri_data = json.loads(tri.output)
    assert "BEGIN:VCALENDAR" in tri_data["ics_conteudo"]

    acess = runner.invoke(
        cli.main,
        [
            "acessibilidade-provas",
            "--exame",
            "enem",
            "--condicao",
            "lactante",
            "--indeferido",
            "--json",
        ],
    )
    assert acess.exit_code == 0
    assert any("amamentar" in r for r in json.loads(acess.output)["recursos_garantidos"])

    creche = runner.invoke(
        cli.main,
        [
            "creche-transporte",
            "--idade",
            "3",
            "--zona",
            "rural",
            "--fila-creche",
            "--alimentacao-especial",
            "--json",
        ],
    )
    assert creche.exit_code == 0
    creche_data = json.loads(creche.output)
    assert creche_data["direito_vaga_imediata"] is True
    assert creche_data["direito_transporte_gratuito"] is True
    assert creche_data["direito_alimentacao_adaptada"] is True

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

    freq = runner.invoke(
        cli.main,
        [
            "frequencia",
            "--etapa",
            "medio",
            "--total",
            "1000",
            "--faltas",
            "210",
            "--pe-de-meia",
            "--json",
        ],
    )
    assert freq.exit_code == 0
    assert json.loads(freq.output)["zona_critica_pe_de_meia"] is True

    afast = runner.invoke(
        cli.main,
        ["afastamento", "--motivo", "gestante", "--mes-gestacao", "8", "--json"],
    )
    assert afast.exit_code == 0
    assert json.loads(afast.output)["exige_cid_no_atestado"] is False

    nem = runner.invoke(
        cli.main,
        [
            "novo-em",
            "--modalidade",
            "tecnico_integrado",
            "--fgb",
            "1800",
            "--itinerario",
            "1200",
            "--cnct",
            "1200",
            "--json",
        ],
    )
    assert nem.exit_code == 0
    assert json.loads(nem.output)["conforme_lei_14945"] is True

    corte = runner.invoke(
        cli.main,
        [
            "corte-etario",
            "--ano-nascimento",
            "2023",
            "--ate-31-marco",
            "--ano-letivo",
            "2027",
            "--json",
        ],
    )
    assert corte.exit_code == 0
    assert json.loads(corte.output)["codigo_etapa"] == "pre_escola"

    aee = runner.invoke(
        cli.main,
        ["inclusao-aee", "--escola", "privada", "--publico", "tea", "--taxa-extra", "--json"],
    )
    assert aee.exit_code == 0
    assert json.loads(aee.output)["tem_violacao_grave"] is True

    l15 = runner.invoke(
        cli.main,
        ["lei-15100", "--momento", "recreio_intervalo", "--saude", "--json"],
    )
    assert l15.exit_code == 0
    assert json.loads(l15.output)["uso_permitido"] is True

    mat = runner.invoke(
        cli.main,
        [
            "material-escolar",
            "-i",
            "2 rolos de papel higienico",
            "-i",
            "1 caixa de giz de cera",
            "--etapa",
            "fundamental",
            "--json",
        ],
    )
    assert mat.exit_code == 0
    assert json.loads(mat.output)["total_proibidos"] == 1

    esc_priv = runner.invoke(
        cli.main,
        [
            "escola-privada",
            "--situacao",
            "desistencia_antes_aulas",
            "--valor-pago",
            "1500",
            "--pct-retencao",
            "30",
            "--json",
        ],
    )
    assert esc_priv.exit_code == 0
    assert json.loads(esc_priv.output)["pratica_ilegal_ou_abusiva"] is True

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

    from estudante_br.core import snapshot as snap_mod

    monkeypatch.setattr(
        snap_mod,
        "update_tecnico_snapshot",
        lambda **kwargs: SnapshotUpdateResult(
            atualizado=False,
            origem="embutido",
            tag_release="data-tecnico-2024",
            sha256_anterior="b" * 64,
            sha256_novo="b" * 64,
            total_ofertas=17461,
            cache_path=str(tmp_path / "tecnico-catalog.json.gz"),
            mensagem="Técnico OK (mock).",
        ),
    )
    upd_tec = runner.invoke(
        cli.main, ["update-data", "--catalog", "tecnico", "--check-only", "--json"]
    )
    assert upd_tec.exit_code == 0
    assert json.loads(upd_tec.output)["tag_release"] == "data-tecnico-2024"

    monkeypatch.setattr(
        snap_mod,
        "update_escolas_uf_snapshot",
        lambda **kwargs: SnapshotUpdateResult(
            atualizado=False,
            origem="cache",
            tag_release="data-escolas-2025",
            sha256_anterior="c" * 64,
            sha256_novo="c" * 64,
            total_ofertas=40,
            cache_path=str(tmp_path / "escolas-DF.json.gz"),
            mensagem="DF OK (mock).",
        ),
    )
    upd_esc = runner.invoke(
        cli.main,
        ["update-data", "--catalog", "escolas", "--uf", "DF", "--check-only", "--json"],
    )
    assert upd_esc.exit_code == 0
    assert json.loads(upd_esc.output)["tag_release"] == "data-escolas-2025"

    upd_esc_no_uf = runner.invoke(cli.main, ["update-data", "--catalog", "escolas"])
    assert upd_esc_no_uf.exit_code != 0

    cat_tec = runner.invoke(
        cli.main,
        ["catalogo-tecnico", "--uf", "SP", "--rede", "etec", "--limite", "5", "--json"],
    )
    assert cat_tec.exit_code == 0
    cat_tec_data = json.loads(cat_tec.output)
    assert cat_tec_data["total_ofertas_filtradas"] >= 1
    assert all(o["rede"] == "etec" for o in cat_tec_data["ofertas"])

    df_fixture = Path(__file__).resolve().parent / "fixtures" / "escolas_DF_sample.json.gz"
    df_man_fixture = Path(__file__).resolve().parent / "fixtures" / "escolas_manifest_sample.json"
    monkeypatch.setenv("ESTUDANTE_BR_ESCOLAS_MANIFEST_PATH", str(df_man_fixture))
    esc_cli = runner.invoke(
        cli.main,
        ["escolas", "--uf", "DF", "--catalog", str(df_fixture), "--limite", "5", "--json"],
    )
    assert esc_cli.exit_code == 0
    assert json.loads(esc_cli.output)["uf"] == "DF"

    monkeypatch.setenv("ESTUDANTE_BR_ESCOLAS_DIR", str(tmp_path / "empty_shards"))
    esc_missing = runner.invoke(cli.main, ["escolas", "--uf", "RR"])
    assert esc_missing.exit_code != 0
    assert "update-data --catalog escolas --uf RR" in esc_missing.output

    bad_pii = runner.invoke(
        cli.main,
        ["sisu", "-e", "2026:650:650:650:650:650", "--curso", "Direito 123.456.789-01"],
    )
    assert bad_pii.exit_code != 0
    assert "zero-pii" in bad_pii.output.lower()

    red_cli = runner.invoke(
        cli.main,
        [
            "redacao",
            "--c1",
            "160",
            "--c2",
            "160",
            "--c3",
            "160",
            "--c4",
            "160",
            "--detalhamento",
            "--pesos",
            "1,1,1,1,2",
            "--meta",
            "920",
            "--texto",
            (
                "Introducao sobre educacao publica.\n\n"
                "Ademais, argumentacao clara.\n\n"
                "Portanto, intervencao."
            ),
            "--json",
        ],
    )
    assert red_cli.exit_code == 0
    red_data = json.loads(red_cli.output)
    assert red_data["nota_total"] == 840
    assert red_data["c5_pontuacao"] == 200
    assert red_data["linter_estrutural"] is not None
    assert red_data["linter_estrutural"]["total_paragrafos"] == 3

    red_zero = runner.invoke(cli.main, ["redacao", "--folha-branco", "--json"])
    assert red_zero.exit_code == 0
    assert json.loads(red_zero.output)["nota_zero_ativada"] is True

    red_pii = runner.invoke(cli.main, ["redacao", "--texto", "Aluno CPF 123.456.789-01"])
    assert red_pii.exit_code != 0
    assert "zero-pii" in red_pii.output.lower()

    sm2_cli = runner.invoke(
        cli.main,
        [
            "revisao-sm2",
            "--qualidade",
            "4",
            "--repeticoes",
            "2",
            "--intervalo",
            "6",
            "--ef",
            "2.50",
            "--data",
            "2026-12-15",
            "--json",
        ],
    )
    assert sm2_cli.exit_code == 0
    sm2_data = json.loads(sm2_cli.output)
    assert sm2_data["repeticoes_novas"] == 3
    assert sm2_data["intervalo_novo_dias"] == 15
    assert sm2_data["proxima_revisao_data"] == "2026-12-30"
    assert sm2_data["entra_caderno_erros"] is False

    demo_pack = (
        Path(__file__).resolve().parents[1] / "web" / "data" / "demo-pack.estudante-pack.json.gz"
    )
    pack_cli = runner.invoke(
        cli.main,
        ["pack-validar", str(demo_pack), "--exigir-core-safe", "--json"],
    )
    assert pack_cli.exit_code == 0
    pack_data = json.loads(pack_cli.output)
    assert pack_data["valido"] is True
    assert pack_data["total_questions"] == 12
    assert pack_data["is_core_bundle_safe"] is True


def test_mcp_server_in_memory_tools_annotations_resources_and_zero_pii(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    shards_dir = tmp_path / "shards"
    shards_dir.mkdir(parents=True, exist_ok=True)
    df_fix = Path(__file__).resolve().parent / "fixtures" / "escolas_DF_sample.json.gz"
    df_man = Path(__file__).resolve().parent / "fixtures" / "escolas_manifest_sample.json"
    (shards_dir / "escolas-DF.json.gz").write_bytes(df_fix.read_bytes())
    (shards_dir / "escolas-manifest.json").write_bytes(df_man.read_bytes())
    monkeypatch.setenv("ESTUDANTE_BR_ESCOLAS_DIR", str(shards_dir))
    monkeypatch.setenv("ESTUDANTE_BR_ESCOLAS_MANIFEST_PATH", str(df_man))

    server = create_mcp_server()

    async def _run() -> dict[str, Any]:
        tools = await server.list_tools()
        assert len(tools) == 42
        names = {t.name for t in tools}
        assert {
            "simular_prouni_elegibilidade",
            "consultar_ofertas_prouni",
            "calcular_vestibular_seriado",
            "consultar_vagas_olimpicas",
            "calcular_cr_ira_e_jubilamento",
            "avaliar_extensao_e_acc",
            "auditar_direitos_ies_privada",
            "gerar_e_validar_abnt",
            "avaliar_pos_graduacao_bolsas",
            "consultar_catalogo_sucupira",
            "estimar_tri_e_cronograma",
            "consultar_acessibilidade_provas",
            "avaliar_creche_transporte_merenda",
            "estimar_tri_3pl_enem",
            "diagnosticar_habilidades_enem",
            "consultar_percentil_enem",
            "estatisticas_redacao_enem",
        }.issubset(names)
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

        cat_tec_res = await server.call_tool(
            "consultar_catalogo_tecnico",
            {"entrada": {"uf": "SP", "rede": "etec", "limite": 5}},
        )
        assert isinstance(cat_tec_res, CallToolResult)
        assert cat_tec_res.is_error is False
        assert cat_tec_res.structured_content is not None
        assert cat_tec_res.structured_content["total_ofertas_filtradas"] >= 1

        esc_mcp_res = await server.call_tool(
            "buscar_escolas_educacao_basica",
            {"entrada": {"uf": "DF", "limite": 5}},
        )
        assert isinstance(esc_mcp_res, CallToolResult)
        assert esc_mcp_res.is_error is False
        assert esc_mcp_res.structured_content is not None
        assert esc_mcp_res.structured_content["uf"] == "DF"

        with pytest.raises(ToolError, match="update-data --catalog escolas --uf RR"):
            await server.call_tool(
                "buscar_escolas_educacao_basica",
                {"entrada": {"uf": "RR"}},
            )

        freq_res = await server.call_tool(
            "avaliar_frequencia_multi_regra",
            {
                "entrada": {
                    "etapa": "medio",
                    "total_previsto": "1000",
                    "faltas_acumuladas": "210",
                    "recebe_pe_de_meia": True,
                }
            },
        )
        assert isinstance(freq_res, CallToolResult)
        assert freq_res.is_error is False
        assert freq_res.structured_content is not None
        assert freq_res.structured_content["zona_critica_pe_de_meia"] is True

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

        for tool in tools:
            assert tool.description and len(tool.description.strip()) >= 50, tool.name

        prompts = await server.list_prompts()
        prompt_names = sorted(p.name for p in prompts)
        assert prompt_names == [
            "auditar_direitos_escola_basica",
            "checar_cotas_e_matricula",
            "dossie_permanencia_pnaes",
            "escolher_tecnico_ou_eja",
            "planejar_sisu_2027",
            "preparar_redacao_e_revisao_enem",
            "revisar_estagio_ou_aprendiz",
        ]
        from mcp.types import GetPromptResult

        prompt_res = await server.get_prompt(
            "planejar_sisu_2027", {"curso": "Medicina", "uf": "MG"}
        )
        assert isinstance(prompt_res, GetPromptResult)
        assert len(prompt_res.messages) >= 1

        param_raw = await server.read_resource("estudante-br://parametros/2026-12")
        manifest_raw = await server.read_resource("estudante-br://catalogo-sisu/manifesto")
        tec_man_raw = await server.read_resource("estudante-br://catalogo-tecnico/manifesto")
        esc_man_raw = await server.read_resource("estudante-br://catalogo-escolas/manifesto")
        pack_spec_raw = await server.read_resource("estudante-br://estudo/pack-spec")
        assert isinstance(param_raw, list)
        assert isinstance(manifest_raw, list)
        assert isinstance(tec_man_raw, list)
        assert isinstance(esc_man_raw, list)
        assert isinstance(pack_spec_raw, list)
        return {
            "tool_names": sorted(t.name for t in tools),
            "param_text": str(param_raw[0].content),
            "manifest_text": str(manifest_raw[0].content),
            "tec_man_text": str(tec_man_raw[0].content),
            "esc_man_text": str(esc_man_raw[0].content),
            "pack_spec_text": str(pack_spec_raw[0].content),
        }

    out = asyncio.run(_run())
    assert out["tool_names"] == [
        "auditar_direitos_ies_privada",
        "auditar_lista_material",
        "avaliar_certificacao_eja",
        "avaliar_creche_transporte_merenda",
        "avaliar_extensao_e_acc",
        "avaliar_frequencia_multi_regra",
        "avaliar_pos_graduacao_bolsas",
        "avaliar_rubrica_redacao_enem",
        "buscar_escolas_educacao_basica",
        "calcular_corte_etario_e_vaga",
        "calcular_cr_ira_e_jubilamento",
        "calcular_direitos_aprendiz",
        "calcular_direitos_estagio",
        "calcular_revisao_sm2",
        "calcular_vestibular_seriado",
        "calcular_vestibulinho_etec",
        "classificar_cotas_sisu",
        "classificar_cotas_tecnico",
        "conferir_carga_novo_ensino_medio",
        "consultar_acessibilidade_provas",
        "consultar_catalogo_sucupira",
        "consultar_catalogo_tecnico",
        "consultar_meia_entrada_e_passe_livre",
        "consultar_ofertas_prouni",
        "consultar_percentil_enem",
        "consultar_vagas_olimpicas",
        "diagnosticar_habilidades_enem",
        "estatisticas_redacao_enem",
        "estimar_tri_3pl_enem",
        "estimar_tri_e_cronograma",
        "gerar_e_validar_abnt",
        "orientar_rotas_eja",
        "simular_enem_fora_sisu",
        "simular_fies_financeiro",
        "simular_prouni_elegibilidade",
        "simular_sisu_multi_enem",
        "verificar_afastamento_legal",
        "verificar_escola_privada",
        "verificar_inclusao_aee",
        "verificar_lei_15100_dispositivos",
        "verificar_partiu_if",
        "verificar_pnaes_e_acumulo_bolsas",
    ]
    assert json.loads(out["param_text"])["parametros"]["salario_minimo"]["mensal"] == "1621.00"
    assert json.loads(out["manifest_text"])["manifesto"]["total_ofertas"] >= 6000
    assert json.loads(out["tec_man_text"])["manifesto"]["total_ofertas"] >= 15000
    assert json.loads(out["esc_man_text"])["total_ufs"] == 27
    assert json.loads(out["pack_spec_text"])["schema_version"] == "1.0"


def test_mcp_stdio_client_subprocess_e2e() -> None:
    import os

    src_path = str(Path(__file__).resolve().parent.parent / "src")
    proc_env = {**os.environ, "PYTHONPATH": src_path}

    async def _e2e() -> None:
        server_params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "estudante_br.cli", "serve"],
            env=proc_env,
        )
        async with (
            stdio_client(server_params) as (read, write),
            ClientSession(read, write) as session,
        ):
            init_res = await session.initialize()
            assert init_res.server_info.name == "estudante-br"

            tools_res = await session.list_tools()
            assert len(tools_res.tools) == 42

            prompts_res = await session.list_prompts()
            assert len(prompts_res.prompts) == 7
            got_prompt = await session.get_prompt("checar_cotas_e_matricula", {"nivel": "tecnico"})
            assert got_prompt.messages

            red_res = await session.call_tool(
                "avaliar_rubrica_redacao_enem",
                {
                    "entrada": {
                        "c1_norma_culta": 160,
                        "c5_detalhamento": True,
                        "nota_redacao_meta": 920,
                    }
                },
            )
            assert red_res.is_error is False
            assert red_res.structured_content is not None
            assert red_res.structured_content["nota_total"] == 840

            sm2_res = await session.call_tool(
                "calcular_revisao_sm2",
                {"entrada": {"qualidade": 4, "data_revisao": "2026-12-15"}},
            )
            assert sm2_res.is_error is False
            assert sm2_res.structured_content is not None
            assert sm2_res.structured_content["intervalo_novo_dias"] == 1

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

            mat_res = await session.call_tool(
                "auditar_lista_material",
                {
                    "entrada": {
                        "itens_texto": "2 rolos de papel higienico\n1 caixa de giz de cera",
                        "etapa": "fundamental",
                    }
                },
            )
            assert mat_res.is_error is False
            assert mat_res.structured_content is not None
            assert mat_res.structured_content["total_proibidos"] == 1

            err_res = await session.call_tool(
                "auditar_lista_material",
                {
                    "entrada": {
                        "itens_texto": "Contato secretaria: (11) 98765-4321\n1 caderno",
                        "etapa": "fundamental",
                    }
                },
            )
            assert err_res.is_error is True

    asyncio.run(_e2e())


def test_wbs_20_4_2_prouni_cli_mcp_and_webmcp_parity(tmp_path: Path) -> None:
    import asyncio
    import json
    import shutil
    import subprocess
    from unittest.mock import patch

    from click.testing import CliRunner
    from mcp.server.mcpserver.exceptions import ToolError

    from estudante_br import cli
    from estudante_br.mcp_server import create_mcp_server

    runner = CliRunner()
    # 1. CLI prouni-ofertas em awaiting_snapshot (manifesto embutido)
    res_wait = runner.invoke(cli.main, ["prouni-ofertas", "--uf", "DF", "--json"])
    assert res_wait.exit_code == 0, res_wait.output
    data_wait = json.loads(res_wait.output)
    assert data_wait["status"] == "awaiting_snapshot"
    assert data_wait["ofertas"] == []

    # 2. CLI prouni-ofertas sobre fixture DF curada (copiada com nome prouni-manifest.json)
    fix_dir = Path(__file__).resolve().parent / "fixtures"
    cat_dir = tmp_path / "prouni_fix"
    cat_dir.mkdir()
    shard_dst = cat_dir / "prouni_DF_sample.json.gz"
    shard_dst.write_bytes((fix_dir / "prouni_DF_sample.json.gz").read_bytes())
    (cat_dir / "prouni-manifest.json").write_bytes(
        (fix_dir / "prouni_manifest_sample.json").read_bytes()
    )
    res_df = runner.invoke(
        cli.main,
        [
            "prouni-ofertas",
            "--uf",
            "DF",
            "--nota-media",
            "670",
            "--catalog-path",
            str(shard_dst),
        ],
    )
    assert res_df.exit_code == 0, res_df.output
    assert "Direito" in res_df.output
    assert "Pé-de-Meia Lic. (Presencial)" in res_df.output
    assert "Sem corte" in res_df.output

    # 3. CLI update-data --catalog prouni exige --uf e suporta --check-only mockado
    res_no_uf = runner.invoke(cli.main, ["update-data", "--catalog", "prouni"])
    assert res_no_uf.exit_code != 0
    assert "--uf" in res_no_uf.output

    man_bytes = (fix_dir / "prouni_manifest_sample.json").read_bytes()
    with (
        patch(
            "estudante_br.core.snapshot._discover_release_assets",
            return_value=(
                "data-prouni-2026-2",
                {
                    "prouni-manifest.json": "https://example.test/prouni-manifest.json",
                    "prouni-DF.json.gz": "https://example.test/prouni-DF.json.gz",
                },
            ),
        ),
        patch("estudante_br.core.snapshot._http_get_bytes", return_value=man_bytes),
    ):
        upd = runner.invoke(
            cli.main,
            [
                "update-data",
                "--catalog",
                "prouni",
                "--uf",
                "DF",
                "--check-only",
                "--cache-dir",
                str(tmp_path / "cache"),
                "--json",
            ],
        )
    assert upd.exit_code == 0, upd.output
    assert json.loads(upd.output)["tag_release"] == "data-prouni-2026-2"

    # 4. MCP: consultar_ofertas_prouni (42 tools, additionalProperties: false, Zero-PII)
    server = create_mcp_server()

    async def _check_mcp() -> dict[str, object]:
        tools = {t.name: t for t in await server.list_tools()}
        assert len(tools) == 42
        assert "consultar_ofertas_prouni" in tools
        sim_desc = tools["simular_prouni_elegibilidade"].description or ""
        assert "12.917/2026" in sim_desc and "6 faixas" in sim_desc and "cascata" in sim_desc

        from mcp.types import CallToolResult

        of_tool = tools["consultar_ofertas_prouni"]
        params_schema = of_tool.input_schema
        defs = params_schema.get("$defs", {})
        inp_schema = defs.get("ProuniOfertasInput", params_schema)
        assert inp_schema.get("additionalProperties") is False

        ok_res = await server.call_tool("consultar_ofertas_prouni", {"entrada": {"uf": "DF"}})
        assert isinstance(ok_res, CallToolResult)
        assert ok_res.structured_content is not None
        assert ok_res.structured_content["status"] == "awaiting_snapshot"

        with pytest.raises((ToolError, ValueError)):
            await server.call_tool(
                "consultar_ofertas_prouni",
                {"entrada": {"uf": "DF", "campo_extra": 123}},
            )
        with pytest.raises((ToolError, ValueError)):
            await server.call_tool(
                "consultar_ofertas_prouni",
                {"entrada": {"uf": "DF", "curso_busca": "Direito 123.456.789-01"}},
            )
        return dict(inp_schema.get("properties", {}))

    mcp_props = asyncio.run(_check_mcp())

    # 5. WebMCP: paridade exata de schema + additionalProperties: false em ambas tools ProUni
    node = shutil.which("node")
    assert node is not None
    script = r"""
import assert from "node:assert/strict";
import fs from "node:fs";
import { buildWebMcpTools } from "./web/js/webmcp.js";

const expectedProps = JSON.parse(fs.readFileSync(0, "utf8"));
const tools = Object.fromEntries(buildWebMcpTools(() => ({})).map((t) => [t.name, t]));
assert.equal(Object.keys(tools).length, 42);
assert.equal(tools.simular_prouni_elegibilidade.inputSchema.additionalProperties, false);
assert.equal(tools.consultar_ofertas_prouni.inputSchema.additionalProperties, false);
assert.deepEqual(
  Object.keys(tools.consultar_ofertas_prouni.inputSchema.properties).sort(),
  Object.keys(expectedProps).sort(),
);
console.log("WEBMCP_PROUNI_OK");
"""
    proc = subprocess.run(
        [node, "--input-type=module", "-e", script],
        input=json.dumps(mcp_props),
        text=True,
        capture_output=True,
        cwd=Path(__file__).resolve().parent.parent,
    )
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
    assert proc.stdout.strip() == "WEBMCP_PROUNI_OK"

    # 6. CLI update-data --catalog prouni rejeita UF inválida localmente sem acessar rede
    res_bad_uf = runner.invoke(cli.main, ["update-data", "--catalog", "prouni", "--uf", "ZZ"])
    assert res_bad_uf.exit_code != 0
    assert "inválida" in res_bad_uf.output.lower()

    # 7. B1 WebMCP: rejeita '../evil.json.gz' e entry.uf divergente antes de buscar o shard
    sec_script = r"""
import assert from "node:assert/strict";
import fs from "node:fs";
import { buildWebMcpTools } from "./web/js/webmcp.js";

const paramsData = JSON.parse(fs.readFileSync("./web/data/params.json", "utf8"));
const tools = Object.fromEntries(buildWebMcpTools({ paramsData }).map((t) => [t.name, t]));
assert.equal(tools.consultar_ofertas_prouni.inputSchema.properties.uf.enum.length, 27);
assert.deepEqual(
  tools.consultar_ofertas_prouni.inputSchema.properties.competencia.enum,
  ["2026-12", "2027-01"],
);

const origFetch = globalThis.fetch;
let shardFetches = 0;
const sha = "a".repeat(64);
for (const [label, entry, re] of [
  ["dotdot", { uf: "DF", filename: "../evil.json.gz", sha256: sha, size_bytes: 100 }, /inseguro/],
  ["drive", { uf: "DF", filename: "C:evil.json.gz", sha256: sha, size_bytes: 100 }, /inseguro/],
  ["uf_diff", { uf: "SP", filename: "prouni-SP.json.gz", sha256: sha, size_bytes: 100 }, /diverg/],
]) {
  shardFetches = 0;
  globalThis.fetch = async (url) => {
    if (String(url).endsWith("prouni-manifest.json")) {
      return new Response(JSON.stringify({ status: "ok", ufs: { DF: entry } }), { status: 200 });
    }
    shardFetches += 1;
    throw new Error(`Shard não deveria ser baixado em ${label}`);
  };
  const out = await tools.consultar_ofertas_prouni.execute({ uf: "DF" });
  assert.equal(out.ok, false, `Esperado erro em ${label}`);
  assert.match(String(out.error), re, `Mensagem inesperada em ${label}: ${out.error}`);
  assert.equal(shardFetches, 0, `Fetch indevido do shard em ${label}`);
}
globalThis.fetch = origFetch;
console.log("WEBMCP_B1_OK");
"""
    sec_proc = subprocess.run(
        [node, "--input-type=module", "-e", sec_script],
        text=True,
        capture_output=True,
        cwd=Path(__file__).resolve().parent.parent,
    )
    assert sec_proc.returncode == 0, f"STDERR:\n{sec_proc.stderr}\nSTDOUT:\n{sec_proc.stdout}"
    assert sec_proc.stdout.strip() == "WEBMCP_B1_OK"

    # 8. CLI prouni-ofertas pós-LAI (--cota-aplicavel PPI, 3 chamadas, ocupação, prova própria)
    lai_cat_dir = tmp_path / "prouni_lai_cli"
    lai_cat_dir.mkdir()
    lai_shard_dst = lai_cat_dir / "prouni_DF_lai_sample.json.gz"
    lai_shard_dst.write_bytes((fix_dir / "prouni_DF_lai_sample.json.gz").read_bytes())
    (lai_cat_dir / "prouni-manifest.json").write_bytes(
        (fix_dir / "prouni_manifest_lai_sample.json").read_bytes()
    )
    res_lai = runner.invoke(
        cli.main,
        [
            "prouni-ofertas",
            "--uf",
            "DF",
            "--nota-media",
            "640",
            "--cota-aplicavel",
            "PPI",
            "--catalog-path",
            str(lai_shard_dst),
        ],
    )
    assert res_lai.exit_code == 0, res_lai.output
    assert "2ª chamada:" in res_lai.output
    assert "Lista de Espera:" in res_lai.output
    assert "Processo seletivo próprio" in res_lai.output
    assert "Risco: 0 ocupadas" in res_lai.output
    assert "Ocupação: 66.67%" in res_lai.output
    assert "Cascata AC->PPI:" in res_lai.output
