"""Testes de integridade PWA, auditoria Zero-PII/CDN e paridade numérica Python <-> JS."""

from __future__ import annotations

import json
import re
import subprocess
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from scripts.build_web_pages import TOOL_PAGES, build_site, validate_web_integrity
from scripts.export_web_params import export_web_assets

from estudante_br.acesso.fies_simulador import FiesSimulacaoInput, simular_fies_financeiro
from estudante_br.core.zero_pii import FORBIDDEN_PII_KEYS
from estudante_br.direitos.aprendiz import AprendizInput, calcular_direitos_aprendiz
from estudante_br.direitos.estagio import EstagioInput, calcular_direitos_estagio
from estudante_br.direitos.meia_entrada import (
    MeiaEntradaInput,
    consultar_meia_entrada_e_passe_livre,
)
from estudante_br.direitos.pnaes_bolsas import (
    PnaesBolsasInput,
    verificar_pnaes_e_acumulo_bolsas,
)
from estudante_br.sisu.cotas import CotasInput, classificar_cotas_sisu
from estudante_br.sisu.engine import (
    NotasEnemEdicao,
    SisuSimulacaoInput,
    simular_sisu_multi_enem,
)

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"


def test_web_assets_sync_integrity_and_site_build(tmp_path: Path) -> None:
    assert export_web_assets(check_only=True) == []
    assert validate_web_integrity(WEB_DIR) == []

    site_dir = tmp_path / "_site"
    count, errors = build_site(WEB_DIR, site_dir)
    assert errors == []
    assert count == len(TOOL_PAGES)

    for page in TOOL_PAGES:
        sub_html = (site_dir / page.slug / "index.html").read_text(encoding="utf-8")
        assert f'data-initial-tab="{page.slug}"' in sub_html
        assert 'data-base-path="../"' in sub_html
        assert 'data-base-path="./"' not in sub_html
        assert 'href="../styles.css"' in sub_html
        assert 'src="../js/app.js"' in sub_html

    sitemap = (site_dir / "sitemap.xml").read_text(encoding="utf-8")
    assert sitemap.count("<loc>") == len(TOOL_PAGES) + 1


def test_web_html_has_no_pii_inputs_and_strict_csp() -> None:
    html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    assert html.count("<h1") == 1
    assert "default-src 'self'" in html
    assert "connect-src 'self'" in html

    # Nenhum id/name/placeholder de input deve pedir CPF, NIS, matrícula, RG ou e-mail
    ids = re.findall(r'id="([^"]+)"', html)
    for elem_id in ids:
        tokens = set(elem_id.lower().split("-"))
        assert not (tokens & FORBIDDEN_PII_KEYS), f"Possível campo PII no HTML: {elem_id}"


def test_python_js_exact_numerical_and_categorical_parity() -> None:
    sisu_case_1 = SisuSimulacaoInput(
        edicoes_enem=[
            NotasEnemEdicao(
                ano=2024,
                linguagens=Decimal("650.45"),
                humanas=Decimal("670.10"),
                natureza=Decimal("640.80"),
                matematica=Decimal("715.25"),
                redacao=Decimal("840.00"),
            ),
            NotasEnemEdicao(
                ano=2026,
                linguagens=Decimal("688.20"),
                humanas=Decimal("680.50"),
                natureza=Decimal("672.15"),
                matematica=Decimal("752.80"),
                redacao=Decimal("920.00"),
            ),
        ],
        curso_busca="Engenharia",
        uf="SP",
        limite=8,
    )
    sisu_case_2 = SisuSimulacaoInput(
        edicoes_enem=[
            NotasEnemEdicao(
                ano=2024,
                linguagens=Decimal("900"),
                humanas=Decimal("900"),
                natureza=Decimal("900"),
                matematica=Decimal("900"),
                redacao=Decimal("900"),
                treineiro=True,
            ),
            NotasEnemEdicao(
                ano=2025,
                linguagens=Decimal("800"),
                humanas=Decimal("800"),
                natureza=Decimal("800"),
                matematica=Decimal("800"),
                redacao=Decimal("0"),
            ),
            NotasEnemEdicao(
                ano=2026,
                linguagens=Decimal("660.50"),
                humanas=Decimal("670.25"),
                natureza=Decimal("645.10"),
                matematica=Decimal("680.40"),
                redacao=Decimal("740.00"),
            ),
        ],
        grau="Licenciatura",
        uf="BA",
        perfil_cotas=CotasInput(
            escola_publica_integral=True,
            renda_familiar_bruta_mensal=Decimal("2000"),
            pessoas_familia=4,
            autodeclarado_ppi="pardo",
        ),
        aplicar_bonus_regional=True,
        limite=8,
    )
    cotas_case = CotasInput(
        escola_publica_integral=True,
        renda_familiar_bruta_mensal=Decimal("1621.00"),
        pessoas_familia=1,
        autodeclarado_ppi="indigena",
        quilombola=True,
        pcd=True,
        mora_em_republica_ou_pensao=True,
        possui_cadunico_atualizado=False,
        competencia="2026-12",
    )
    fies_case = FiesSimulacaoInput(
        mensalidade_integral=Decimal("13500.00"),
        semestres=12,
        medicina=True,
        renda_familiar_bruta_mensal=Decimal("1600.00"),
        pessoas_familia=2,
        cadunico_ativo=True,
        nota_media_enem=Decimal("680.00"),
        nota_redacao_enem=Decimal("800.00"),
        ano_enem=2025,
        renda_esperada_pos_formatura=Decimal("14000.00"),
        competencia="2026-12",
    )
    bolsas_case = PnaesBolsasInput(
        renda_familiar_bruta_mensal=Decimal("2000.00"),
        pessoas_familia=4,
        instituicao_federal=True,
        indigena_ou_quilombola=False,
        pcd=True,
        curso_carga_minima_5h_ou_ept=True,
        modalidade_curso="presencial",
        bolsas_e_vinculos=["pbp", "pibic", "pibid", "residencia_pedagogica"],
        valor_outros_auxilios_permanencia_mensal=Decimal("1800.00"),
        familia_recebe_bolsa_familia=True,
        familia_recebe_bpc=True,
        competencia="2026-12",
    )
    estagio_case = EstagioInput(
        modalidade="nao_obrigatorio",
        nivel_ensino="medio_tecnico_superior",
        horas_dia=Decimal("6"),
        horas_semana=Decimal("30"),
        meses_contrato=7,
        bolsa_mensal=Decimal("1350.55"),
        auxilio_transporte_mensal=Decimal("200"),
        possui_tce_assinado_3_partes=False,
        agente_cobrou_taxa_estudante=True,
        competencia="2026-12",
    )
    aprendiz_case = AprendizInput(
        idade=17,
        pcd=False,
        concluiu_ensino_fundamental=True,
        horas_dia=Decimal("6"),
        horas_semana=Decimal("30"),
        meses_contrato=15,
        familia_recebe_bpc=True,
        familia_recebe_bolsa_familia=True,
        competencia="2027-01",
    )
    meia_case = MeiaEntradaInput(
        nivel_ensino="graduacao",
        modalidade_ensino="ead",
        matricula_ativa=True,
        idade=22,
        cadunico_ativo=True,
        renda_familiar_total_mensal=Decimal("3000.00"),
        pcd=True,
        uf="DF",
        data_referencia=date(2026, 6, 15),
        competencia="2026-12",
    )

    py_sisu_1 = simular_sisu_multi_enem(sisu_case_1)
    py_sisu_2 = simular_sisu_multi_enem(sisu_case_2)
    py_cotas = classificar_cotas_sisu(cotas_case)
    py_fies = simular_fies_financeiro(fies_case)
    py_bolsas = verificar_pnaes_e_acumulo_bolsas(bolsas_case)
    py_estagio = calcular_direitos_estagio(estagio_case)
    py_aprendiz = calcular_direitos_aprendiz(aprendiz_case)
    py_meia = consultar_meia_entrada_e_passe_livre(meia_case)

    node_payload = {
        "sisu1": sisu_case_1.model_dump(mode="json"),
        "sisu2": sisu_case_2.model_dump(mode="json"),
        "cotas": cotas_case.model_dump(mode="json"),
        "fies": fies_case.model_dump(mode="json"),
        "bolsas": bolsas_case.model_dump(mode="json"),
        "estagio": estagio_case.model_dump(mode="json"),
        "aprendiz": aprendiz_case.model_dump(mode="json"),
        "meia": meia_case.model_dump(mode="json"),
    }

    node_script = """
import fs from "node:fs";
import path from "node:path";
import { detectPII } from "./web/js/money.js";
import { decompressCatalogBytes, simularSisuMultiEnem } from "./web/js/sisu-simulador.js";
import { classificarCotasSisu } from "./web/js/cotas.js";
import { simularFiesFinanceiro } from "./web/js/fies.js";
import { verificarPnaesEAcumuloBolsas } from "./web/js/bolsas.js";
import { calcularDireitosEstagio } from "./web/js/estagio.js";
import { calcularDireitosAprendiz } from "./web/js/aprendiz.js";
import { consultarMeiaEntradaEPasseLivre } from "./web/js/meia-entrada.js";

const input = JSON.parse(fs.readFileSync(0, "utf8"));
const paramsData = JSON.parse(fs.readFileSync(path.resolve("web/data/params.json"), "utf8"));
const catBytes = fs.readFileSync(path.resolve("web/data/sisu-catalog.json.gz"));
const catalog = await decompressCatalogBytes(new Uint8Array(catBytes));

const p26 = paramsData.parametros["2026-12"];
const p27 = paramsData.parametros["2027-01"];
const cks = paramsData.cotas_checklists;
const out = {
  sisu1: simularSisuMultiEnem(input.sisu1, catalog, p26, cks),
  sisu2: simularSisuMultiEnem(input.sisu2, catalog, p26, cks),
  cotas: classificarCotasSisu(input.cotas, p26, cks),
  fies: simularFiesFinanceiro(input.fies, p26),
  bolsas: verificarPnaesEAcumuloBolsas(input.bolsas, p26),
  estagio: calcularDireitosEstagio(input.estagio, p26),
  aprendiz: calcularDireitosAprendiz(input.aprendiz, p27),
  meia: consultarMeiaEntradaEPasseLivre(input.meia, p26, paramsData.passe_livre_guia),
  piiHits: {
    cpf: detectPII("123.456.789-01"),
    enem: detectPII("251012345678"),
    clean: detectPII("Engenharia de Computação SP"),
  },
};
console.log(JSON.stringify(out));
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        cwd=ROOT,
        input=json.dumps(node_payload),
        text=True,
        capture_output=True,
        check=True,
    )
    js: dict[str, Any] = json.loads(proc.stdout)

    # SISU Case 1 & 2 paridade campo-a-campo
    for py_res, js_res in ((py_sisu_1, js["sisu1"]), (py_sisu_2, js["sisu2"])):
        assert js_res["total_ofertas_filtradas"] == py_res.total_ofertas_filtradas
        assert js_res["edicoes_validas"] == py_res.edicoes_validas
        assert sorted(js_res["edicoes_descartadas"].keys()) == sorted(
            py_res.edicoes_descartadas.keys()
        )
        assert js_res["modalidades_consideradas"] == py_res.modalidades_consideradas
        assert len(js_res["ofertas"]) == len(py_res.ofertas)
        for p_of, j_of in zip(py_res.ofertas, js_res["ofertas"], strict=True):
            assert j_of["co_ies"] == p_of.co_ies
            assert j_of["co_curso"] == p_of.co_curso
            assert j_of["melhor_edicao_ano"] == p_of.melhor_edicao_ano
            assert (
                Decimal(str(j_of["nota_ponderada_sem_bonus"])).quantize(Decimal("0.01"))
                == p_of.nota_ponderada_sem_bonus
            )
            assert j_of["elegivel_minimos"] == p_of.elegivel_minimos
            if p_of.melhor_margem_corte is None:
                assert j_of["melhor_margem_corte"] is None
            else:
                assert (
                    Decimal(str(j_of["melhor_margem_corte"])).quantize(Decimal("0.01"))
                    == p_of.melhor_margem_corte
                )
            if p_of.pe_de_meia_licenciaturas is None:
                assert j_of["pe_de_meia_licenciaturas"] is None
            else:
                assert (
                    j_of["pe_de_meia_licenciaturas"]["elegivel_por_nota_e_grau"]
                    == p_of.pe_de_meia_licenciaturas.elegivel_por_nota_e_grau
                )

    # Cotas
    assert js["cotas"]["modalidade_mais_especifica"] == py_cotas.modalidade_mais_especifica
    assert (
        js["cotas"]["modalidades_elegiveis_em_cascata"] == py_cotas.modalidades_elegiveis_em_cascata
    )
    assert js["cotas"]["ordem_remanejamento_sugerida"] == py_cotas.ordem_remanejamento_sugerida
    assert (
        Decimal(str(js["cotas"]["renda_per_capita"])).quantize(Decimal("0.01"))
        == py_cotas.renda_per_capita
    )

    # FIES
    assert js["fies"]["elegivel"] == py_fies.elegivel
    assert js["fies"]["modalidade"] == py_fies.modalidade
    assert (
        Decimal(str(js["fies"]["valor_financiado_semestral"])).quantize(Decimal("0.01"))
        == py_fies.valor_financiado_semestral
    )
    assert (
        Decimal(str(js["fies"]["excedente_semestral_acima_teto"])).quantize(Decimal("0.01"))
        == py_fies.excedente_semestral_acima_teto
    )
    assert (
        Decimal(str(js["fies"]["saldo_devedor_total_real"])).quantize(Decimal("0.01"))
        == py_fies.saldo_devedor_total_real
    )
    assert (
        js["fies"]["meses_estimados_quitacao_sem_ipca"] == py_fies.meses_estimados_quitacao_sem_ipca
    )

    # Bolsas
    assert js["bolsas"]["faixa_prioridade_pae"] == py_bolsas.faixa_prioridade_pae
    assert js["bolsas"]["elegivel_pbp"] == py_bolsas.elegivel_pbp
    assert (
        Decimal(str(js["bolsas"]["valor_pbp_mensal"])).quantize(Decimal("0.01"))
        == py_bolsas.valor_pbp_mensal
    )
    assert js["bolsas"]["excede_teto_1_5_sm"] == py_bolsas.excede_teto_1_5_sm
    assert js["bolsas"]["acumulo_valido"] == py_bolsas.acumulo_valido
    assert [x["status"] for x in js["bolsas"]["analise_acumulo"]] == [
        x.status for x in py_bolsas.analise_acumulo
    ]

    # Estágio
    assert js["estagio"]["jornada_conforme"] == py_estagio.jornada_conforme
    assert js["estagio"]["dias_recesso_total_acumulado"] == py_estagio.dias_recesso_total_acumulado
    assert (
        Decimal(str(js["estagio"]["valor_recesso_estimado"])).quantize(Decimal("0.01"))
        == py_estagio.valor_recesso_estimado
    )
    assert js["estagio"]["risco_vinculo_clt"] == py_estagio.risco_vinculo_clt
    assert [s["codigo"] for s in js["estagio"]["sinais_fraude_clt"]] == [
        s.codigo for s in py_estagio.sinais_fraude_clt
    ]

    # Aprendiz
    assert js["aprendiz"]["elegivel"] == py_aprendiz.elegivel
    assert (
        Decimal(str(js["aprendiz"]["salario_mensal_piso_estimado"])).quantize(Decimal("0.01"))
        == py_aprendiz.salario_mensal_piso_estimado
    )
    assert (
        Decimal(str(js["aprendiz"]["fgts_total_contrato_estimado"])).quantize(Decimal("0.01"))
        == py_aprendiz.fgts_total_contrato_estimado
    )

    # Meia-Entrada
    assert js["meia"]["direito_meia_entrada_estudante"] == py_meia.direito_meia_entrada_estudante
    assert js["meia"]["direito_meia_entrada_id_jovem"] == py_meia.direito_meia_entrada_id_jovem
    assert js["meia"]["validade_cie_dne"] == str(py_meia.validade_cie_dne)
    assert js["meia"]["passe_livre_local"]["uf"] == (
        py_meia.passe_livre_local.uf if py_meia.passe_livre_local else None
    )

    # Zero-PII JS
    assert len(js["piiHits"]["cpf"]) >= 1
    assert len(js["piiHits"]["enem"]) >= 1
    assert js["piiHits"]["clean"] == []
