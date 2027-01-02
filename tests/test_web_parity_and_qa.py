"""Testes de integridade PWA, auditoria Zero-PII/CDN e paridade numérica Python <-> JS."""

from __future__ import annotations

import json
import re
import subprocess
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from scripts.build_web_pages import (
    TOOL_PAGES,
    build_site,
    extract_precache_urls,
    validate_web_integrity,
)
from scripts.export_web_params import export_web_assets

from estudante_br.acesso.fies_simulador import FiesSimulacaoInput, simular_fies_financeiro
from estudante_br.basica import (
    AfastamentoLegalInput,
    CorteEtarioInput,
    EscolaPrivadaInput,
    FrequenciaInput,
    InclusaoAeeInput,
    Lei15100Input,
    MaterialEscolarInput,
    NovoEnsinoMedioInput,
    auditar_lista_material,
    avaliar_frequencia_multi_regra,
    calcular_corte_etario_e_vaga,
    conferir_carga_novo_ensino_medio,
    verificar_afastamento_legal,
    verificar_escola_privada,
    verificar_inclusao_aee,
    verificar_lei_15100_dispositivos,
)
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
from estudante_br.eja import (
    CertificacaoEjaInput,
    RotasEjaInput,
    avaliar_certificacao_eja,
    orientar_rotas_eja,
)
from estudante_br.sisu.cotas import CotasInput, classificar_cotas_sisu
from estudante_br.sisu.engine import (
    NotasEnemEdicao,
    SisuSimulacaoInput,
    simular_sisu_multi_enem,
)
from estudante_br.tecnico import (
    CotasTecnicoInput,
    PartiuIfInput,
    VestibulinhoEtecInput,
    calcular_vestibulinho_etec,
    classificar_cotas_tecnico,
    verificar_partiu_if,
)

ROOT = Path(__file__).resolve().parent.parent
WEB_DIR = ROOT / "web"


def test_web_assets_sync_integrity_and_site_build(tmp_path: Path) -> None:
    assert export_web_assets(check_only=True) == []
    assert validate_web_integrity(WEB_DIR) == []
    precache = extract_precache_urls((WEB_DIR / "sw.js").read_text(encoding="utf-8"))
    assert not any("escolas-" in u and u.endswith(".json.gz") for u in precache)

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


def test_python_js_exact_numerical_and_categorical_parity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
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
    cotas_tec_case = CotasTecnicoInput(
        fundamental_publico_integral=True,
        estudante_menor_de_18=True,
        renda_familiar_bruta_mensal=Decimal("3242.00"),
        pessoas_familia=2,
        autodeclarado_ppi="preto",
        quilombola=True,
        pcd=True,
        possui_cadunico_atualizado=False,
        modalidade_tecnico="integrado",
        competencia="2026-12",
    )
    partiu_if_case = PartiuIfInput(
        matriculado_9_ano_publica=True,
        fundamental_integral_escola_publica=True,
        renda_familiar_bruta_mensal=Decimal("1800.00"),
        pessoas_familia=3,
        autodeclarado_ppi="pardo",
        possui_cadunico_atualizado=True,
        competencia="2026-12",
    )
    etec_simples_case = VestibulinhoEtecInput(
        acertos=37,
        afrodescendente=True,
        escolaridade_publica_fundamental_6_ao_9=True,
        pcd=True,
        vagas_turma=30,
        uf_referencia="SP",
        competencia="2026-12",
    )
    etec_apt_case = VestibulinhoEtecInput(
        acertos=35,
        nota_prova_aptidao=Decimal("64.50"),
        afrodescendente=True,
        escolaridade_publica_fundamental_6_ao_9=True,
        vagas_turma=40,
        uf_referencia="RJ",
        competencia="2026-12",
    )
    etec_esp_case = VestibulinhoEtecInput(
        acertos=40,
        modalidade_curso="especializacao_tecnica",
        afrodescendente=True,
        escolaridade_publica_fundamental_6_ao_9=True,
        uf_referencia="PE",
        competencia="2026-12",
    )
    cert_encceja_case = CertificacaoEjaInput(
        exame="encceja_medio",
        idade_data_primeira_prova=19,
        nota_linguagens=Decimal("130.50"),
        nota_humanas=Decimal("115.00"),
        nota_natureza=Decimal("92.25"),
        nota_matematica=Decimal("108.00"),
        nota_redacao=Decimal("4.50"),
        uf="DF",
        competencia="2026-12",
    )
    cert_enem_sp_case = CertificacaoEjaInput(
        exame="enem_medio",
        idade_data_primeira_prova=21,
        indicou_certificacao_inscricao=True,
        nota_linguagens=Decimal("580.40"),
        nota_humanas=Decimal("590.10"),
        nota_natureza=Decimal("460.00"),
        nota_matematica=Decimal("440.25"),
        nota_redacao=Decimal("480.00"),
        uf="SP",
        competencia="2026-12",
    )
    cert_enem_df_case = CertificacaoEjaInput(
        exame="enem_medio",
        idade_data_primeira_prova=18,
        indicou_certificacao_inscricao=True,
        nota_linguagens=Decimal("450.00"),
        nota_humanas=Decimal("450.00"),
        nota_natureza=Decimal("450.00"),
        nota_matematica=Decimal("450.00"),
        nota_redacao=Decimal("500.00"),
        uf="DF",
        competencia="2026-12",
    )
    rotas_eja_case = RotasEjaInput(
        idade=20,
        escolaridade_atual="medio_incompleto",
        deseja_curso_tecnico=True,
        trabalha_ou_sem_tempo_diurno=True,
        cadunico_ativo=True,
        uf="SP",
        competencia="2026-12",
    )
    freq_case = FrequenciaInput(
        etapa="medio",
        unidade="aulas",
        total_previsto=Decimal("1000"),
        faltas_acumuladas=Decimal("220"),
        faltas_amparadas_lei=Decimal("19"),
        recebe_pe_de_meia=True,
        recebe_bolsa_familia=True,
        idade_estudante=16,
        competencia="2026-12",
    )
    afastamento_case = AfastamentoLegalInput(
        motivo="gestante",
        mes_gestacao=8,
        possui_atestado_ou_declaracao=True,
        competencia="2026-12",
    )
    nem_case = NovoEnsinoMedioInput(
        modalidade="tecnico_integrado",
        horas_fgb_ofertadas=1800,
        horas_itinerario_ou_tecnico_ofertadas=1200,
        curso_tecnico_cnct_horas=1200,
        competencia="2026-12",
    )
    corte_case = CorteEtarioInput(
        ano_nascimento=2021,
        aniversario_ate_31_marco=False,
        ano_letivo_alvo=2027,
        ja_cursava_etapa_anterior_em_transferencia=True,
        precisa_transporte_escolar=True,
        vaga_negada_ou_fila_espera=True,
        competencia="2026-12",
    )
    aee_case = InclusaoAeeInput(
        tipo_escola="privada",
        publico_alvo_aee="tea",
        necessita_profissional_apoio=True,
        escola_recusou_vaga=False,
        escola_cobrou_taxa_extra=True,
        competencia="2026-12",
    )
    lei15100_case = Lei15100Input(
        momento_escolar="recreio_intervalo",
        autorizacao_docente_pedagogica=False,
        uso_acessibilidade_ou_inclusao=False,
        uso_condicao_saude=True,
        situacao_perigo_ou_forca_maior=False,
        competencia="2026-12",
    )
    material_case = MaterialEscolarInput(
        itens_texto=(
            "2 rolos de papel higienico\n"
            "1 caixa de giz de cera\n"
            "2 pinceis para quadro branco\n"
            "3 resmas de papel sulfite A4\n"
            "1 caderno marca Tilibra\n"
            "1 pacote de fralda descartavel"
        ),
        etapa="fundamental",
        competencia="2026-12",
    )
    escola_priv_case = EscolaPrivadaInput(
        situacao="desistencia_antes_aulas",
        valor_pago_antecipado=Decimal("1875.50"),
        percentual_retencao_exigido=Decimal("25.00"),
        competencia="2026-12",
    )

    from estudante_br.basica import EscolasBuscaInput, buscar_escolas_basica
    from estudante_br.tecnico import CatalogoTecnicoInput, consultar_catalogo_tecnico

    cat_tec_case = CatalogoTecnicoInput(
        uf="SP",
        rede="etec",
        curso_busca="Enfermagem",
        limite=10,
    )
    esc_df_sample = Path(__file__).resolve().parent / "fixtures" / "escolas_DF_sample.json.gz"
    esc_df_man = Path(__file__).resolve().parent / "fixtures" / "escolas_manifest_sample.json"
    monkeypatch.setenv("ESTUDANTE_BR_ESCOLAS_MANIFEST_PATH", str(esc_df_man))
    escolas_case = EscolasBuscaInput(
        uf="DF",
        termo_busca="Brasilia",
        apenas_com_ideb=True,
        ordenar_por="nome",
        limite=15,
    )

    py_sisu_1 = simular_sisu_multi_enem(sisu_case_1)
    py_sisu_2 = simular_sisu_multi_enem(sisu_case_2)
    py_cotas = classificar_cotas_sisu(cotas_case)
    py_fies = simular_fies_financeiro(fies_case)
    py_bolsas = verificar_pnaes_e_acumulo_bolsas(bolsas_case)
    py_estagio = calcular_direitos_estagio(estagio_case)
    py_aprendiz = calcular_direitos_aprendiz(aprendiz_case)
    py_meia = consultar_meia_entrada_e_passe_livre(meia_case)
    py_cotas_tec = classificar_cotas_tecnico(cotas_tec_case)
    py_partiu_if = verificar_partiu_if(partiu_if_case)
    py_etec_simples = calcular_vestibulinho_etec(etec_simples_case)
    py_etec_apt = calcular_vestibulinho_etec(etec_apt_case)
    py_etec_esp = calcular_vestibulinho_etec(etec_esp_case)
    py_cert_encceja = avaliar_certificacao_eja(cert_encceja_case)
    py_cert_enem_sp = avaliar_certificacao_eja(cert_enem_sp_case)
    py_cert_enem_df = avaliar_certificacao_eja(cert_enem_df_case)
    py_rotas_eja = orientar_rotas_eja(rotas_eja_case)
    py_freq = avaliar_frequencia_multi_regra(freq_case)
    py_afast = verificar_afastamento_legal(afastamento_case)
    py_nem = conferir_carga_novo_ensino_medio(nem_case)
    py_corte = calcular_corte_etario_e_vaga(corte_case)
    py_aee = verificar_inclusao_aee(aee_case)
    py_lei15100 = verificar_lei_15100_dispositivos(lei15100_case)
    py_material = auditar_lista_material(material_case)
    py_escola_priv = verificar_escola_privada(escola_priv_case)
    py_cat_tec = consultar_catalogo_tecnico(cat_tec_case)
    py_escolas = buscar_escolas_basica(escolas_case, catalog_path=esc_df_sample)

    node_payload = {
        "sisu1": sisu_case_1.model_dump(mode="json"),
        "sisu2": sisu_case_2.model_dump(mode="json"),
        "cotas": cotas_case.model_dump(mode="json"),
        "fies": fies_case.model_dump(mode="json"),
        "bolsas": bolsas_case.model_dump(mode="json"),
        "estagio": estagio_case.model_dump(mode="json"),
        "aprendiz": aprendiz_case.model_dump(mode="json"),
        "meia": meia_case.model_dump(mode="json"),
        "cotasTec": cotas_tec_case.model_dump(mode="json"),
        "partiuIf": partiu_if_case.model_dump(mode="json"),
        "etecSimples": etec_simples_case.model_dump(mode="json"),
        "etecApt": etec_apt_case.model_dump(mode="json"),
        "etecEsp": etec_esp_case.model_dump(mode="json"),
        "certEncceja": cert_encceja_case.model_dump(mode="json"),
        "certEnemSp": cert_enem_sp_case.model_dump(mode="json"),
        "certEnemDf": cert_enem_df_case.model_dump(mode="json"),
        "rotasEja": rotas_eja_case.model_dump(mode="json"),
        "freq": freq_case.model_dump(mode="json"),
        "afast": afastamento_case.model_dump(mode="json"),
        "nem": nem_case.model_dump(mode="json"),
        "corte": corte_case.model_dump(mode="json"),
        "aee": aee_case.model_dump(mode="json"),
        "lei15100": lei15100_case.model_dump(mode="json"),
        "material": material_case.model_dump(mode="json"),
        "escolaPriv": escola_priv_case.model_dump(mode="json"),
        "catTec": cat_tec_case.model_dump(mode="json"),
        "escolas": escolas_case.model_dump(mode="json"),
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
import {
  classificarCotasTecnico,
  verificarPartiuIf,
  calcularVestibulinhoEtec,
} from "./web/js/tecnico.js";
import { consultarCatalogoTecnico } from "./web/js/tecnico-catalogo.js";
import { avaliarCertificacaoEja, orientarRotasEja } from "./web/js/eja.js";
import {
  avaliarFrequenciaMultiRegra,
  verificarAfastamentoLegal,
  conferirCargaNovoEnsinoMedio,
} from "./web/js/frequencia.js";
import {
  calcularCorteEtarioEVaga,
  verificarInclusaoAee,
  verificarLei15100Dispositivos,
} from "./web/js/basica.js";
import { buscarEscolasBasica } from "./web/js/escolas.js";
import {
  auditarListaMaterial,
  verificarEscolaPrivada,
} from "./web/js/material-escolar.js";

const input = JSON.parse(fs.readFileSync(0, "utf8"));
const paramsData = JSON.parse(fs.readFileSync(path.resolve("web/data/params.json"), "utf8"));
const catBytes = fs.readFileSync(path.resolve("web/data/sisu-catalog.json.gz"));
const catalog = await decompressCatalogBytes(new Uint8Array(catBytes));
const tecBytes = fs.readFileSync(path.resolve("web/data/tecnico-catalog.json.gz"));
const tecCatalog = await decompressCatalogBytes(new Uint8Array(tecBytes));
const dfBytes = fs.readFileSync(path.resolve("tests/fixtures/escolas_DF_sample.json.gz"));
const dfShard = await decompressCatalogBytes(new Uint8Array(dfBytes));

const p26 = paramsData.parametros["2026-12"];
const p27 = paramsData.parametros["2027-01"];
const cks = paramsData.cotas_checklists;
const vg = paramsData.vestibulinhos_guia;
const ce = paramsData.certificadoras_enem;
const matRegras = paramsData.material_escolar_regras;
const out = {
  sisu1: simularSisuMultiEnem(input.sisu1, catalog, p26, cks),
  sisu2: simularSisuMultiEnem(input.sisu2, catalog, p26, cks),
  cotas: classificarCotasSisu(input.cotas, p26, cks),
  fies: simularFiesFinanceiro(input.fies, p26),
  bolsas: verificarPnaesEAcumuloBolsas(input.bolsas, p26),
  estagio: calcularDireitosEstagio(input.estagio, p26),
  aprendiz: calcularDireitosAprendiz(input.aprendiz, p27),
  meia: consultarMeiaEntradaEPasseLivre(input.meia, p26, paramsData.passe_livre_guia),
  cotasTec: classificarCotasTecnico(input.cotasTec, p26, cks),
  partiuIf: verificarPartiuIf(input.partiuIf, p26),
  etecSimples: calcularVestibulinhoEtec(input.etecSimples, p26, vg),
  etecApt: calcularVestibulinhoEtec(input.etecApt, p26, vg),
  etecEsp: calcularVestibulinhoEtec(input.etecEsp, p26, vg),
  catTec: consultarCatalogoTecnico(input.catTec, tecCatalog),
  certEncceja: avaliarCertificacaoEja(input.certEncceja, p26, ce),
  certEnemSp: avaliarCertificacaoEja(input.certEnemSp, p26, ce),
  certEnemDf: avaliarCertificacaoEja(input.certEnemDf, p26, ce),
  rotasEja: orientarRotasEja(input.rotasEja, p26, ce),
  freq: avaliarFrequenciaMultiRegra(input.freq, p26),
  afast: verificarAfastamentoLegal(input.afast, p26),
  nem: conferirCargaNovoEnsinoMedio(input.nem, p26),
  corte: calcularCorteEtarioEVaga(input.corte, p26),
  aee: verificarInclusaoAee(input.aee, p26),
  lei15100: verificarLei15100Dispositivos(input.lei15100, p26),
  material: auditarListaMaterial(input.material, p26, matRegras),
  escolaPriv: verificarEscolaPrivada(input.escolaPriv, p26),
  escolas: buscarEscolasBasica(input.escolas, dfShard),
  piiHits: {
    cpf: detectPII("123.456.789-01"),
    enem: detectPII("251012345678"),
    fone: detectPII("Contato: (11) 98765-4321"),
    cid: detectPII("Laudo CID-10: F84.0"),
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

    # SISU Case 1 & 2 paridade campo-a-campo (incluindo e-MEC e documentação IES)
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
            if p_of.qualidade_emec is None:
                assert j_of["qualidade_emec"] is None
            else:
                assert (
                    j_of["qualidade_emec"]["status_qualidade"]
                    == p_of.qualidade_emec.status_qualidade
                )
                assert j_of["qualidade_emec"]["igc_faixa"] == p_of.qualidade_emec.igc_faixa
                assert j_of["qualidade_emec"]["cpc_faixa"] == p_of.qualidade_emec.cpc_faixa
                assert j_of["qualidade_emec"]["enade_faixa"] == p_of.qualidade_emec.enade_faixa
            assert j_of["documentacao_ies"] == p_of.documentacao_ies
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

    # Catálogo Técnico/CNCT paridade (#24)
    assert js["catTec"]["total_ofertas_filtradas"] == py_cat_tec.total_ofertas_filtradas
    assert [
        (o["co_entidade"], o["co_curso_cnct"], o["rede"], o["demanda_etec_referencia"])
        for o in js["catTec"]["ofertas"]
    ] == [
        (o.co_entidade, o.co_curso_cnct, o.rede, o.demanda_etec_referencia)
        for o in py_cat_tec.ofertas
    ]

    # Buscador Escolas Básicas DF paridade (#25)
    assert js["escolas"]["total_escolas_filtradas"] == py_escolas.total_escolas_filtradas
    assert js["escolas"]["total_com_ideb"] == py_escolas.total_com_ideb
    assert [
        (e["co_entidade"], e["escola"], e["ideb_melhor_2025"]) for e in js["escolas"]["escolas"]
    ] == [(e.co_entidade, e.escola, e.ideb_melhor_2025) for e in py_escolas.escolas]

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

    # Técnico Federal (#17)
    assert js["cotasTec"]["modalidade_mais_especifica"] == py_cotas_tec.modalidade_mais_especifica
    assert (
        js["cotasTec"]["modalidades_elegiveis_em_cascata"]
        == py_cotas_tec.modalidades_elegiveis_em_cascata
    )
    assert (
        js["cotasTec"]["ordem_remanejamento_sugerida"] == py_cotas_tec.ordem_remanejamento_sugerida
    )
    assert (
        Decimal(str(js["cotasTec"]["renda_per_capita"])).quantize(Decimal("0.01"))
        == py_cotas_tec.renda_per_capita
    )
    assert [g["categoria"] for g in js["cotasTec"]["checklist_documental"]] == [
        g.categoria for g in py_cotas_tec.checklist_documental
    ]

    # Partiu IF (#17)
    assert js["partiuIf"]["situacao"] == py_partiu_if.situacao
    assert js["partiuIf"]["grupos_prioritarios"] == py_partiu_if.grupos_prioritarios
    assert (
        Decimal(str(js["partiuIf"]["valor_total_estimado"])).quantize(Decimal("0.01"))
        == py_partiu_if.valor_total_estimado
    )
    assert (
        Decimal(str(js["partiuIf"]["ajuda_custo_mensal"])).quantize(Decimal("0.01"))
        == py_partiu_if.ajuda_custo_mensal
    )

    # Vestibulinho ETEC (#17)
    for py_e, js_e in (
        (py_etec_simples, js["etecSimples"]),
        (py_etec_apt, js["etecApt"]),
        (py_etec_esp, js["etecEsp"]),
    ):
        assert js_e["pontuacao_acrescida_aplicavel"] == py_e.pontuacao_acrescida_aplicavel
        assert js_e["formula_aplicada"] == py_e.formula_aplicada
        assert Decimal(str(js_e["nota_base"])).quantize(Decimal("0.01")) == py_e.nota_base
        assert Decimal(str(js_e["nota_final"])).quantize(Decimal("0.01")) == py_e.nota_final
        assert (
            Decimal(str(js_e["ganho_pontuacao_acrescida"])).quantize(Decimal("0.01"))
            == py_e.ganho_pontuacao_acrescida
        )
        assert js_e["supera_maximo_prova"] == py_e.supera_maximo_prova
        assert js_e["vagas_reservadas_pcd_turma"] == py_e.vagas_reservadas_pcd_turma
        assert [r["sigla"] for r in js_e["redes_estaduais_uf"]] == [
            r.sigla for r in py_e.redes_estaduais_uf
        ]

    # ENCCEJA / ENEM Certificação (#18)
    for py_c, js_c in (
        (py_cert_encceja, js["certEncceja"]),
        (py_cert_enem_sp, js["certEnemSp"]),
        (py_cert_enem_df, js["certEnemDf"]),
    ):
        assert js_c["status_geral"] == py_c.status_geral
        assert js_c["etapa_certificada"] == py_c.etapa_certificada
        assert js_c["redacao_aprovada"] == py_c.redacao_aprovada
        assert (
            Decimal(str(js_c["faltam_pontos_redacao"])).quantize(Decimal("0.01"))
            == py_c.faltam_pontos_redacao
        )
        assert js_c["areas_para_declaracao_parcial"] == py_c.areas_para_declaracao_parcial
        assert js_c["areas_pendentes"] == py_c.areas_pendentes
        assert js_c["habilita_cotas_lei_14723"] == py_c.habilita_cotas_lei_14723
        assert [a["status"] for a in js_c["areas_detalhadas"]] == [
            a.status for a in py_c.areas_detalhadas
        ]
        assert [
            Decimal(str(a["faltam_pontos"])).quantize(Decimal("0.01"))
            if a["faltam_pontos"] is not None
            else None
            for a in js_c["areas_detalhadas"]
        ] == [a.faltam_pontos for a in py_c.areas_detalhadas]
        assert py_c.orientacao_certificadora_uf is not None
        assert (
            js_c["orientacao_certificadora_uf"]["canal_recomendado"]
            == py_c.orientacao_certificadora_uf.canal_recomendado
        )

    # Orientador Rotas EJA (#18)
    assert (
        js["rotasEja"]["pode_certificar_direto_medio_18_mais"]
        == py_rotas_eja.pode_certificar_direto_medio_18_mais
    )
    assert js["rotasEja"]["potencial_pe_de_meia_eja"] == py_rotas_eja.potencial_pe_de_meia_eja
    assert [r["codigo"] for r in js["rotasEja"]["rotas_recomendadas"]] == [
        r.codigo for r in py_rotas_eja.rotas_recomendadas
    ]
    assert [r["prioridade"] for r in js["rotasEja"]["rotas_recomendadas"]] == [
        r.prioridade for r in py_rotas_eja.rotas_recomendadas
    ]

    # Educação Básica — Frequência, Afastamentos & Novo Ensino Médio (#20)
    assert (
        Decimal(str(js["freq"]["frequencia_atual_pct"])).quantize(Decimal("0.01"))
        == py_freq.frequencia_atual_pct
    )
    assert js["freq"]["atende_60"] == py_freq.atende_60
    assert js["freq"]["atende_75"] == py_freq.atende_75
    assert js["freq"]["atende_80"] == py_freq.atende_80
    assert js["freq"]["zona_critica_pe_de_meia"] == py_freq.zona_critica_pe_de_meia
    assert js["freq"]["situacao_geral"] == py_freq.situacao_geral
    assert [
        Decimal(str(p["max_faltas_permitidas"])).quantize(Decimal("0.01"))
        for p in js["freq"]["pisos"]
    ] == [p.max_faltas_permitidas for p in py_freq.pisos]

    assert js["afast"]["amparado_regime_especial"] == py_afast.amparado_regime_especial
    assert js["afast"]["exige_cid_no_atestado"] == py_afast.exige_cid_no_atestado
    assert js["afast"]["duracao_padrao_meses"] == py_afast.duracao_padrao_meses

    assert js["nem"]["conforme_lei_14945"] == py_nem.conforme_lei_14945
    assert js["nem"]["fgb_minima_exigida"] == py_nem.fgb_minima_exigida
    assert js["nem"]["total_minimo_exigido"] == py_nem.total_minimo_exigido
    assert js["nem"]["regra_articulacao_300h_aplicavel"] == py_nem.regra_articulacao_300h_aplicavel

    # Educação Básica — Corte Etário, AEE & Lei 15.100 (#21)
    assert js["corte"]["idade_em_31_marco"] == py_corte.idade_em_31_marco
    assert js["corte"]["codigo_etapa"] == py_corte.codigo_etapa
    assert js["corte"]["etapa_indicada"] == py_corte.etapa_indicada
    assert (
        js["corte"]["ensino_obrigatorio_para_familia"] == py_corte.ensino_obrigatorio_para_familia
    )
    assert js["corte"]["dever_estado_vaga_imediato"] == py_corte.dever_estado_vaga_imediato

    assert js["aee"]["tem_violacao_grave"] == py_aee.tem_violacao_grave
    assert js["aee"]["cobranca_taxa_extra_proibida"] == py_aee.cobranca_taxa_extra_proibida
    assert js["aee"]["exige_laudo_para_iniciar_aee"] == py_aee.exige_laudo_para_iniciar_aee

    assert js["lei15100"]["uso_permitido"] == py_lei15100.uso_permitido
    assert js["lei15100"]["excecoes_aplicaveis"] == py_lei15100.excecoes_aplicaveis

    # Educação Básica — Auditor Material Escolar & Escola Privada (#22)
    assert js["material"]["total_proibidos"] == py_material.total_proibidos
    assert js["material"]["total_alertas"] == py_material.total_alertas
    assert js["material"]["total_permitidos"] == py_material.total_permitidos
    assert [i["status"] for i in js["material"]["itens_auditados"]] == [
        i.status for i in py_material.itens_auditados
    ]
    assert [i["codigo_regra"] for i in js["material"]["itens_auditados"]] == [
        i.codigo_regra for i in py_material.itens_auditados
    ]
    assert js["material"]["modelo_solicitacao_anonima"] == py_material.modelo_solicitacao_anonima

    assert js["escolaPriv"]["pratica_ilegal_ou_abusiva"] == py_escola_priv.pratica_ilegal_ou_abusiva
    assert (
        Decimal(str(js["escolaPriv"]["valor_referencia_max_10pct"])).quantize(Decimal("0.01"))
        == py_escola_priv.valor_referencia_max_10pct
    )
    assert (
        Decimal(str(js["escolaPriv"]["valor_retencao_exigido"])).quantize(Decimal("0.01"))
        == py_escola_priv.valor_retencao_exigido
    )
    assert (
        Decimal(str(js["escolaPriv"]["valor_restituicao_minima_referencia"])).quantize(
            Decimal("0.01")
        )
        == py_escola_priv.valor_restituicao_minima_referencia
    )

    # Zero-PII JS
    assert len(js["piiHits"]["cpf"]) >= 1
    assert len(js["piiHits"]["enem"]) >= 1
    assert len(js["piiHits"]["fone"]) >= 1
    assert len(js["piiHits"]["cid"]) >= 1
    assert js["piiHits"]["clean"] == []


def test_v05_ux_hub_og_jsonld_and_shared_controls() -> None:
    import struct

    html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    og_path = WEB_DIR / "og-image.png"
    assert og_path.exists()
    og_bytes = og_path.read_bytes()
    assert og_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", og_bytes[16:24])
    assert (width, height) == (1200, 630)

    ld_match = re.search(
        r'<script\s+type="application/ld\+json">\s*(\{.*?\})\s*</script>',
        html,
        flags=re.DOTALL,
    )
    assert ld_match is not None
    ld_data = json.loads(ld_match.group(1))
    assert ld_data["@graph"][0]["@type"] == "WebApplication"
    assert ld_data["@graph"][0]["isAccessibleForFree"] is True

    for required_id in (
        "btn-brand-home",
        "btn-font-dec",
        "btn-font-reset",
        "btn-font-inc",
        "hub-view",
        "hub-search",
        "hub-triage",
        "active-calc-bar",
        "btn-back-hub",
        "quick-calc-select",
        "print-dossier-header",
        "print-dossier-footer",
        "companion-links-slot",
        "share-modal",
        "protocol-modal",
        "btn-export-ics",
    ):
        assert f'id="{required_id}"' in html, f"Elemento obrigatório ausente: {required_id}"

    assert "https://vstiago.github.io/direitos-br/" in html
    assert "https://vstiago.github.io/mei-br/" in html
    assert "og-image.png" in html


def test_v05_node_ux_modules_and_webmcp() -> None:
    html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    html_ids = set(re.findall(r'id="([^"]+)"', html))
    all_slugs = [page.slug for page in TOOL_PAGES]
    params_json = json.loads((WEB_DIR / "data" / "params.json").read_text(encoding="utf-8"))

    script = f"""
import assert from "node:assert/strict";
import {{ encodeQrMatrix, qrMatrixToSvgPath }} from "./web/js/qrcode.js";
import {{ buildShareUrl, decodeShareFragment, encodeShareFragment }} from "./web/js/share-state.js";
import {{ SHARED_FIELD_LINKS }} from "./web/js/shared-state.js";
import {{
  buildEstudanteCalendarIcs,
  buildProtocolDraft,
  getCompanionLinks,
}} from "./web/js/report-tools.js";
import {{ buildWebMcpTools, containsPiiInInput }} from "./web/js/webmcp.js";

const slugs = {json.dumps(all_slugs)};
const htmlIds = new Set({json.dumps(sorted(html_ids))});
const paramsData = {json.dumps(params_json)};

// 1. qrcode.js offline matrix + path
const qrMatrix = encodeQrMatrix("https://vstiago.github.io/estudante-br/#cotas");
assert.ok(qrMatrix.size >= 21);
const qrSvg = qrMatrixToSvgPath(qrMatrix);
assert.ok(qrSvg.viewBoxSize >= 29 && qrSvg.pathData.length > 50);

// 2. share-state.js roundtrip + zero ?query + PII block
const sisuUrl = buildShareUrl({{
  slug: "sisu",
  competencia: "2026-12",
  fields: {{ "sisu-uf": "SP", "sisu-curso": "Engenharia", "sisu-somente-elegiveis": true }},
  enemEditions: [
    {{
      ano: 2026,
      linguagens: "700",
      humanas: "700",
      natureza: "700",
      matematica: "760",
      redacao: "900",
      treineiro: false,
    }},
  ],
}});
assert.ok(!sisuUrl.includes("?"));
assert.ok(sisuUrl.includes("#sisu&s="));
const decodedSisu = decodeShareFragment(sisuUrl.split("#")[1]);
assert.equal(decodedSisu.slug, "sisu");
assert.equal(decodedSisu.shared.fields["sisu-uf"], "SP");
assert.equal(decodedSisu.shared.enemEditions[0].matematica, "760");

const cotasFrag = encodeShareFragment({{
  slug: "cotas",
  competencia: "2026-12",
  fields: {{ "cotas-renda": "1621", "cotas-pessoas": "2" }},
}});
const decodedCotas = decodeShareFragment(cotasFrag);
assert.equal(decodedCotas.slug, "cotas");
assert.equal(decodedCotas.shared.fields["cotas-renda"], "1621");

assert.throws(() =>
  encodeShareFragment({{ slug: "cotas", fields: {{ cpf: "123.456.789-01" }} }}),
);
assert.throws(() =>
  encodeShareFragment({{ slug: "sisu", fields: {{ "sisu-curso": "teste@exemplo.com" }} }}),
);

// 3. shared-state.js control IDs exist verbatim in web/index.html
for (const [key, spec] of Object.entries(SHARED_FIELD_LINKS)) {{
  assert.ok(spec.controls.length >= 4, key);
  for (const cid of spec.controls) {{
    assert.ok(htmlIds.has(cid), `Missing shared control id: ${{cid}}`);
  }}
}}

// 4. report-tools.js protocol drafts across all 14 slugs, .ics and companion links
for (const slug of slugs) {{
  const draft = buildProtocolDraft({{
    slug,
    title: slug,
    competencia: "2026-12",
    paramsLines: [{{ label: "UF", value: "DF" }}],
    resultLines: ["Elegível conforme norma"],
  }});
  assert.ok(draft.includes("Assunto:") && draft.includes("IDENTIFICAÇÃO DO REQUERENTE"), slug);
  const comp = getCompanionLinks(slug);
  assert.ok(Array.isArray(comp.internal) && comp.internal.length >= 1, slug);
  assert.ok(Array.isArray(comp.external) && comp.external.length >= 1, slug);
  assert.ok(
    comp.external.some((e) => e.url.includes("direitos-br") || e.url.includes("mei-br")),
    slug,
  );
}}

const ics = buildEstudanteCalendarIcs({{ year: 2027 }});
assert.ok(
  ics.includes("BEGIN:VCALENDAR") &&
    ics.includes("BEGIN:VEVENT") &&
    ics.includes("END:VCALENDAR"),
);
assert.ok(ics.includes("DTSTART;VALUE=DATE:20270118"));
assert.ok(ics.includes("DTEND;VALUE=DATE:20270119"));
assert.ok(ics.includes("DTSTART;VALUE=DATE:20270119"));
assert.ok(ics.includes("DTEND;VALUE=DATE:20270124"));
assert.ok(ics.includes("DTSTART;VALUE=DATE:20270129"));
assert.ok(ics.includes("DTEND;VALUE=DATE:20270130"));
assert.ok(ics.includes("DTEND;VALUE=DATE:20270203"));
assert.ok(ics.includes("Edital MEC/SESu nº 98/2026"));

// 5. webmcp.js 24 read-only tools + PII guard + real execution
assert.ok(containsPiiInInput({{ cpf: "12345678901" }}) !== null);
assert.ok(containsPiiInInput({{ curso_busca: "123.456.789-01" }}) !== null);
assert.ok(containsPiiInInput({{ uf: "aluno@escola.br" }}) !== null);
assert.ok(containsPiiInInput({{ inscricao_enem: "261000123456" }}) !== null);
assert.equal(
  containsPiiInInput({{ renda_familiar_bruta_mensal: "1621", pessoas_familia: 2 }}),
  null,
);

const tools = buildWebMcpTools({{ paramsData }});
assert.equal(tools.length, 42);
for (const t of tools) {{
  assert.equal(t.annotations.readOnlyHint, true);
}}
const cotasTool = tools.find((t) => t.name === "classificar_cotas_sisu");
const out = await cotasTool.execute({{
  escola_publica_integral: true,
  renda_familiar_bruta_mensal: "1500",
  pessoas_familia: 4,
  autodeclarado_ppi: "pardo",
}});
assert.equal(out.ok, true);
assert.equal(out.resultado.modalidade_mais_especifica, "LB_PPI");

const blocked = await cotasTool.execute({{ cpf: "123.456.789-01" }});
assert.equal(blocked.ok, false);
console.log("V05_NODE_OK");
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
    assert "V05_NODE_OK" in proc.stdout


def test_v06_og_cards_seo_ssr_subpages_and_llms_full(tmp_path: Path) -> None:
    import struct

    assert validate_web_integrity(WEB_DIR) == []
    assert (WEB_DIR / "google92b539d17b95fd22.html").exists()
    llms_full = (WEB_DIR / "llms-full.txt").read_text(encoding="utf-8")
    assert "planejar_sisu_2027" in llms_full
    assert "direitos-br" in llms_full

    from scripts.generate_og_cards import (
        CARD_SPECS,
        build_root_og_spec,
        render_root_og_card_png,
    )

    assert set(CARD_SPECS) == {page.slug for page in TOOL_PAGES}
    root_spec = build_root_og_spec()
    assert f"{len(TOOL_PAGES)} Ferramentas" in root_spec.title
    assert any(f"{len(TOOL_PAGES)} Módulos" in pill for pill in root_spec.pills)
    rendered_root = render_root_og_card_png(tmp_path / "og-image.png")
    rendered_bytes = rendered_root.read_bytes()
    assert rendered_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    assert struct.unpack(">II", rendered_bytes[16:24]) == (1200, 630)
    assert len(rendered_bytes) < 120_000

    root_og = WEB_DIR / "og-image.png"
    assert root_og.exists()
    root_raw = root_og.read_bytes()
    assert root_raw[:8] == b"\x89PNG\r\n\x1a\n"
    assert struct.unpack(">II", root_raw[16:24]) == (1200, 630)
    assert len(root_raw) < 120_000

    for page in TOOL_PAGES:
        og_path = WEB_DIR / "og" / f"{page.slug}.png"
        assert og_path.exists(), f"Missing OG PNG: {og_path}"
        raw = og_path.read_bytes()
        assert raw[:8] == b"\x89PNG\r\n\x1a\n"
        assert struct.unpack(">II", raw[16:24]) == (1200, 630)
        assert len(raw) < 120_000

    site_dir = tmp_path / "_site_v06"
    count, errors = build_site(WEB_DIR, site_dir)
    assert count == len(TOOL_PAGES)
    assert errors == []

    sitemap_text = (site_dir / "sitemap.xml").read_text(encoding="utf-8")
    assert "<lastmod>" in sitemap_text

    home_html = (site_dir / "index.html").read_text(encoding="utf-8")
    assert 'id="hub-faq"' in home_html
    home_ld_match = re.search(
        r'<script\s+type="application/ld\+json">\s*(\{.*?\})\s*</script>',
        home_html,
        flags=re.DOTALL,
    )
    assert home_ld_match is not None
    home_graph = json.loads(home_ld_match.group(1))["@graph"]
    assert {item["@type"] for item in home_graph} >= {"WebApplication", "FAQPage"}

    for slug in ("sisu", "cotas", "escolas"):
        sub_html = (site_dir / slug / "index.html").read_text(encoding="utf-8")
        assert f"https://vstiago.github.io/estudante-br/og/{slug}.png" in sub_html
        assert f'id="panel-{slug}"' in sub_html
        assert (
            f'id="panel-{slug}" role="tabpanel" aria-labelledby="tab-{slug}" hidden' not in sub_html
        )
        assert (
            'id="hub-view" class="hub-view no-print" '
            'aria-label="Catálogo de ferramentas estudante-br" hidden' in sub_html
        )
        assert 'id="route-faq"' in sub_html

        sub_ld_match = re.search(
            r'<script\s+type="application/ld\+json">\s*(\{.*?\})\s*</script>',
            sub_html,
            flags=re.DOTALL,
        )
        assert sub_ld_match is not None
        sub_types = [item["@type"] for item in json.loads(sub_ld_match.group(1))["@graph"]]
        assert sub_types == ["WebApplication", "BreadcrumbList", "FAQPage"]


def test_v06_node_share_card_and_sisu_strategy() -> None:
    params_json = json.loads((WEB_DIR / "data" / "params.json").read_text(encoding="utf-8"))

    script = f"""
import assert from "node:assert/strict";
import {{ buildSafeCardPayload }} from "./web/js/share-card.js";
import {{ avaliarEstrategiaDuasOpcoes }} from "./web/js/sisu-simulador.js";
import {{ buildWebMcpTools }} from "./web/js/webmcp.js";

const paramsData = {json.dumps(params_json)};

// 1. share-card.js Zero-PII validation
const blocked = buildSafeCardPayload({{
  slug: "cotas",
  title: "Cotas",
  shareUrl: "https://vstiago.github.io/estudante-br/#cotas&cpf=123.456.789-01",
  highlights: ["Modalidade LB_PPI"],
}});
assert.equal(blocked.ok, false);

const safe = buildSafeCardPayload({{
  slug: "sisu",
  title: "Simulador SISU Multi-ENEM",
  category: "Ensino Superior",
  competencia: "2026-12",
  highlights: [
    "Compartilhar Link / QR / PNG",
    "Melhor nota ENEM 2026: 745.20 pts",
    "Contato pessoal: aluno@escola.br",
    "UFBA Engenharia Civil: +18.40 pts vs. corte",
  ],
  legalBasis: "Edital MEC/SESu nº 98/2026",
  shareUrl: "https://vstiago.github.io/estudante-br/#sisu",
}});
assert.equal(safe.ok, true);
assert.equal(safe.payload.highlights.length, 2);
assert.ok(!safe.payload.highlights.some((h) => h.includes("aluno@escola.br")));

// 2. avaliarEstrategiaDuasOpcoes
const incomplete = avaliarEstrategiaDuasOpcoes({{ co_ies: 1, co_curso: 2 }}, null);
assert.equal(incomplete.perfil_estrategia, "incompleta");

const dup = avaliarEstrategiaDuasOpcoes(
  {{ co_ies: 1, co_curso: 2, campus: "A", turno: "Matutino" }},
  {{ co_ies: 1, co_curso: 2, campus: "A", turno: "Matutino" }},
);
assert.equal(dup.perfil_estrategia, "duplicada");

const inelig = avaliarEstrategiaDuasOpcoes(
  {{ co_ies: 1, co_curso: 2, elegivel_minimos: false }},
  {{ co_ies: 1, co_curso: 3, elegivel_minimos: false }},
);
assert.equal(inelig.perfil_estrategia, "inelegivel");

const bothPass = avaliarEstrategiaDuasOpcoes(
  {{
    co_ies: 1, co_curso: 2, campus: "A", turno: "Matutino",
    elegivel_minimos: true, melhor_margem_corte: 12.5,
  }},
  {{
    co_ies: 1, co_curso: 3, campus: "A", turno: "Noturno",
    elegivel_minimos: true, melhor_margem_corte: 25.0,
  }},
);
assert.equal(bothPass.perfil_estrategia, "conservadora_risco_espera");
assert.equal(bothPass.risco_lista_espera, true);

const trap2nd = avaliarEstrategiaDuasOpcoes(
  {{
    co_ies: 1, co_curso: 2, campus: "A", turno: "Matutino",
    elegivel_minimos: true, melhor_margem_corte: -14.0,
  }},
  {{
    co_ies: 1, co_curso: 3, campus: "B", turno: "Noturno",
    elegivel_minimos: true, melhor_margem_corte: 18.0,
  }},
);
assert.equal(trap2nd.perfil_estrategia, "equilibrada");
assert.equal(trap2nd.risco_lista_espera, true);

const bothBelow = avaliarEstrategiaDuasOpcoes(
  {{
    co_ies: 1, co_curso: 2, campus: "A", turno: "Matutino",
    elegivel_minimos: true, melhor_margem_corte: -12.0,
  }},
  {{
    co_ies: 1, co_curso: 3, campus: "B", turno: "Noturno",
    elegivel_minimos: true, melhor_margem_corte: -5.0,
  }},
);
assert.equal(bothBelow.perfil_estrategia, "ambiciosa_dupla");
assert.equal(bothBelow.risco_lista_espera, false);

// 3. webmcp upgraded descriptions
const tools = buildWebMcpTools({{ paramsData }});
assert.equal(tools.length, 42);
for (const tool of tools) {{
  assert.ok(tool.description.length >= 60, tool.name);
}}
console.log("V06_NODE_OK");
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
    assert "V06_NODE_OK" in proc.stdout


def test_v07_redacao_sm2_parity_non_persistence_and_web_assets() -> None:
    from datetime import date
    from decimal import Decimal

    from estudante_br.estudo import (
        RedacaoEnemInput,
        Sm2RevisaoInput,
        avaliar_rubrica_redacao_enem,
        calcular_revisao_sm2,
    )

    draft = (
        "Na sociedade contemporanea brasileira, a democratizacao do acesso a leitura "
        "enfrenta desafios historicos e estruturais.\n\n"
        "Ademais, a carencia de bibliotecas escolares atinge municipios vulneraveis, "
        "conforme dados de infraestrutura basica.\n\n"
        "Portanto, o Ministerio da Educacao deve ampliar verbas de acervo por meio de "
        "convenios estaduais para assegurar equidade educacional."
    )
    py_red = avaliar_rubrica_redacao_enem(
        RedacaoEnemInput(
            linhas_escritas=26,
            c1_norma_culta=160,
            c2_compreensao_repertorio=160,
            c3_projeto_argumentacao=160,
            c4_coesao_operadores=200,
            c5_agente=True,
            c5_acao=True,
            c5_meio_modo=True,
            c5_efeito_finalidade=True,
            c5_detalhamento=False,
            peso_linguagens=Decimal("1"),
            peso_humanas=Decimal("1"),
            peso_natureza=Decimal("1"),
            peso_matematica=Decimal("1"),
            peso_redacao=Decimal("2"),
            nota_redacao_meta=920,
            texto_rascunho=draft,
        )
    )
    assert py_red.linter_estrutural is not None
    py_zero = avaliar_rubrica_redacao_enem(RedacaoEnemInput(linhas_escritas=5, c1_norma_culta=200))
    py_sm2_err = calcular_revisao_sm2(
        Sm2RevisaoInput(
            qualidade=1,
            repeticoes_anteriores=2,
            intervalo_anterior_dias=6,
            fator_facilidade_anterior=Decimal("2.50"),
            data_revisao=date(2026, 12, 15),
        )
    )
    py_sm2_ok = calcular_revisao_sm2(
        Sm2RevisaoInput(
            qualidade=4,
            repeticoes_anteriores=2,
            intervalo_anterior_dias=6,
            fator_facilidade_anterior=Decimal("2.50"),
            data_revisao=date(2026, 12, 15),
        )
    )

    js_script = f"""
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import {{ avaliarRubricaRedacaoEnem }} from "./web/js/redacao.js";
import {{
  calcularRevisaoSm2,
  decodePackArrayBuffer,
  validarPacoteEstudante,
}} from "./web/js/estudo-sm2.js";
import {{ buildShareUrl, decodeShareFragment }} from "./web/js/share-state.js";

const jsRed = avaliarRubricaRedacaoEnem({{
  linhas_escritas: 26,
  c1_norma_culta: 160,
  c2_compreensao_repertorio: 160,
  c3_projeto_argumentacao: 160,
  c4_coesao_operadores: 200,
  c5_agente: true,
  c5_acao: true,
  c5_meio_modo: true,
  c5_efeito_finalidade: true,
  c5_detalhamento: false,
  peso_linguagens: "1",
  peso_humanas: "1",
  peso_natureza: "1",
  peso_matematica: "1",
  peso_redacao: "2",
  nota_redacao_meta: 920,
  texto_rascunho: {json.dumps(draft)},
}});
assert.equal(jsRed.nota_total, {py_red.nota_total});
assert.equal(jsRed.c5_pontuacao, {py_red.c5_pontuacao});
assert.equal(jsRed.nota_zero_ativada, false);
assert.ok(
  Math.abs(jsRed.impacto_sisu_meta_pontos - {float(py_red.impacto_sisu_meta_pontos)}) < 1e-6,
);
assert.ok(Math.abs(jsRed.peso_redacao_percentual - {float(py_red.peso_redacao_percentual)}) < 1e-6);
assert.equal(
  jsRed.linter_estrutural.total_paragrafos,
  {py_red.linter_estrutural.total_paragrafos},
);
assert.equal(
  jsRed.linter_estrutural.paragrafos_com_operador_c4,
  {py_red.linter_estrutural.paragrafos_com_operador_c4},
);
assert.ok(!jsRed.rubrica_byo_ai_texto.includes("sociedade contemporanea"));

const jsZero = avaliarRubricaRedacaoEnem({{ linhas_escritas: 5, c1_norma_culta: 200 }});
assert.equal(jsZero.nota_zero_ativada, true);
assert.equal(jsZero.nota_total, {py_zero.nota_total});
assert.equal(jsZero.c5_pontuacao, {py_zero.c5_pontuacao});

const jsErr = calcularRevisaoSm2({{
  qualidade: 1,
  repeticoes_anteriores: 2,
  intervalo_anterior_dias: 6,
  fator_facilidade_anterior: "2.50",
  data_revisao: "2026-12-15",
}});
assert.equal(jsErr.repeticoes_novas, {py_sm2_err.repeticoes_novas});
assert.equal(jsErr.intervalo_novo_dias, {py_sm2_err.intervalo_novo_dias});
assert.equal(jsErr.fator_facilidade_novo, {float(py_sm2_err.fator_facilidade_novo)});
assert.equal(jsErr.proxima_revisao_data, {json.dumps(py_sm2_err.proxima_revisao_data.isoformat())});
assert.equal(jsErr.entra_caderno_erros, true);

const jsOk = calcularRevisaoSm2({{
  qualidade: 4,
  repeticoes_anteriores: 2,
  intervalo_anterior_dias: 6,
  fator_facilidade_anterior: "2.50",
  data_revisao: "2026-12-15",
}});
assert.equal(jsOk.repeticoes_novas, {py_sm2_ok.repeticoes_novas});
assert.equal(jsOk.intervalo_novo_dias, {py_sm2_ok.intervalo_novo_dias});
assert.equal(jsOk.fator_facilidade_novo, {float(py_sm2_ok.fator_facilidade_novo)});
assert.equal(jsOk.proxima_revisao_data, {json.dumps(py_sm2_ok.proxima_revisao_data.isoformat())});
assert.equal(jsOk.entra_caderno_erros, false);

const packBytes = fs.readFileSync(path.resolve("web/data/demo-pack.estudante-pack.json.gz"));
const manifestJson = fs.readFileSync(
  path.resolve("web/data/demo-pack-manifest.json"),
  "utf8",
);
const manifest = JSON.parse(manifestJson);
const decoded = await decodePackArrayBuffer(packBytes);
assert.equal(decoded.sha256_gzip, manifest.sha256_gzip);
const val = validarPacoteEstudante(decoded.pack, {{
  expectedSha256: manifest.sha256_gzip,
  actualSha256: decoded.sha256_gzip,
  requireCoreSafe: true,
}});
assert.equal(val.valido, true, val.erros.join("; "));
assert.equal(decoded.pack.questions.length, 12);

assert.throws(
  () =>
    buildShareUrl({{
      baseUrl: "https://vstiago.github.io/estudante-br/",
      slug: "redacao",
      fields: {{ "redacao-rascunho": "Texto privado em RAM" }},
    }}),
  /Zero-PII/,
);
assert.throws(
  () =>
    buildShareUrl({{
      baseUrl: "https://vstiago.github.io/estudante-br/",
      slug: "redacao",
      fields: {{ texto_rascunho: "Outro rascunho" }},
    }}),
  /Zero-PII/,
);
const shareUrl = buildShareUrl({{
  baseUrl: "https://vstiago.github.io/estudante-br/",
  slug: "redacao",
  competencia: "2026-12",
  fields: {{ "redacao-c1": "160" }},
}});
const parsed = decodeShareFragment(new URL(shareUrl).hash);
assert.equal(parsed.slug, "redacao");
assert.equal(parsed.shared.fields["redacao-c1"], "160");
console.log("V07_NODE_OK");
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", js_script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "V07_NODE_OK" in proc.stdout

    index_html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert 'id="redacao-rascunho"' in index_html
    assert 'data-no-persist="true"' in index_html
    assert (ROOT / "web" / "og" / "redacao.png").exists()
    assert (ROOT / "web" / "og" / "estudo.png").exists()

    sw_js = (ROOT / "web" / "sw.js").read_text(encoding="utf-8")
    for asset in (
        "./js/redacao.js",
        "./js/estudo-sm2.js",
        "./data/demo-pack.estudante-pack.json.gz",
        "./data/demo-pack-manifest.json",
    ):
        assert asset in sw_js

    llms_full = (ROOT / "web" / "llms-full.txt").read_text(encoding="utf-8")
    assert "avaliar_rubrica_redacao_enem" in llms_full
    assert "calcular_revisao_sm2" in llms_full


def test_v071_pack_builder_csv_byo_ai_and_store_delete() -> None:
    js_script = """
import assert from "node:assert/strict";
import {
  CSV_TEMPLATE_SAMPLE,
  buildByoAiPackPrompt,
  buildCustomEstudantePack,
  encodePackToGzipBytes,
  parseAndValidatePastedPackJson,
  parseQuestionsCsv,
  slugifyPackId,
} from "./web/js/pack-builder.js";
import {
  createEstudoStore,
  decodePackArrayBuffer,
  deletePackFromStore,
  recordStudyOutcome,
  validarPacoteEstudante,
} from "./web/js/estudo-sm2.js";

assert.equal(slugifyPackId("Física — Eletrodinâmica 2027!"), "fisica-eletrodinamica-2027");

const csvRes = parseQuestionsCsv(CSV_TEMPLATE_SAMPLE);
assert.equal(csvRes.errors.length, 0);
assert.equal(csvRes.questions.length, 2);

const commaCsv = [
  "area,disciplina,assunto,enunciado,a,b,c,d,gabarito,explicacao",
  'Matematica,Algebra,Funcao,"Se f(x) = 3x - 1, calcule f(4).",9,10,11,12,C,"3*4 - 1 = 11."',
].join("\\n");
const commaRes = parseQuestionsCsv(commaCsv);
assert.equal(commaRes.errors.length, 0);
assert.equal(commaRes.questions.length, 1);

const piiCsv = [
  "enunciado,a,b,c,d,gabarito",
  "CPF 123.456.789-01 na questao,1,2,3,4,A",
].join("\\n");
const piiRes = parseQuestionsCsv(piiCsv);
assert.equal(piiRes.questions.length, 0);
assert.equal(piiRes.errors.length, 1);

const customPack = buildCustomEstudantePack({
  title: "Revisão Óptica & Eletrodinâmica",
  examType: "enem",
  sourceLicense: "MIT",
  questions: csvRes.questions,
});
assert.equal(customPack.pack_id, "revisao-optica-eletrodinamica");
assert.equal(customPack.questions.length, 2);

const encoded = await encodePackToGzipBytes(customPack);
const decoded = await decodePackArrayBuffer(encoded.gzBytes);
const reval = validarPacoteEstudante(decoded.pack, {
  expectedSha256: encoded.sha256_gzip,
  actualSha256: decoded.sha256_gzip,
  requireCoreSafe: true,
});
assert.equal(reval.valido, true, reval.erros.join("; "));

const prompt = buildByoAiPackPrompt({
  tema: "Termodinâmica e Ciclos",
  examType: "enem",
  quantidade: 8,
});
assert.ok(prompt.includes('"schema_version": "1.0"'));
assert.ok(prompt.includes("Termodinâmica e Ciclos"));
assert.throws(
  () => buildByoAiPackPrompt({ tema: "Simulado CPF 123.456.789-01" }),
  /Zero-PII/,
);

const aiPasted = "```json\\n" + JSON.stringify(customPack) + "\\n```";
const imported = await parseAndValidatePastedPackJson(aiPasted);
assert.equal(imported.pack.pack_id, customPack.pack_id);
assert.equal(imported.validation.valido, true);

const blockedPack = { ...customPack, source_reference: "https://enem.dev/api" };
await assert.rejects(
  () => parseAndValidatePastedPackJson(JSON.stringify(blockedPack)),
  /bloqueado/i,
);

const store = createEstudoStore(null);
await store.savePack(customPack, encoded.sha256_gzip);
await recordStudyOutcome(store, {
  packId: customPack.pack_id,
  question: customPack.questions[0],
  qualidade: 1,
  reviewDate: "2026-12-15",
});
assert.equal((await store.listPacks()).length, 1);
assert.equal((await store.listCards()).length, 1);
await deletePackFromStore(store, customPack.pack_id);
assert.equal((await store.listPacks()).length, 0);
assert.equal((await store.listCards()).length, 0);
console.log("V071_NODE_OK");
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", js_script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "V071_NODE_OK" in proc.stdout

    index_html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert 'data-estudo-mode="criar"' in index_html
    sw_js = (ROOT / "web" / "sw.js").read_text(encoding="utf-8")
    assert "./js/pack-builder.js" in sw_js


def test_sisu_non_sisu_university_guidance_and_faq() -> None:
    index_html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert 'id="sisu-ies" type="text" placeholder="Ex.: UFSCAR, UFMG, UEL, IFSP"' in index_html
    assert "Ex.: USP" not in index_html
    assert 'id="sisu-fora-details"' in index_html
    assert "https://www.fuvest.br/enem-usp/" in index_html

    sisu_ui_js = (ROOT / "web" / "js" / "app" / "ui-acesso-superior.js").read_text(encoding="utf-8")
    assert "detectarIesForaDoSisu" in sisu_ui_js
    assert 'id="sisu-non-sisu-guide"' in sisu_ui_js
    assert 'id="btn-clear-sisu-ies"' in sisu_ui_js

    sisu_page = next(p for p in TOOL_PAGES if p.slug == "sisu")
    assert any("USP" in q and "Unicamp" in q and "SISU" in q for q, _ in sisu_page.faqs)

    js_script = """
import assert from "node:assert/strict";
import { NON_SISU_IES_GUIDE, detectarIesForaDoSisu } from "./web/js/sisu-simulador.js";

assert.ok(NON_SISU_IES_GUIDE.length >= 7);

for (const [query, expectedSigla] of [
  ["USP", "USP"],
  ["fuvest", "USP"],
  ["ENEM-USP", "USP"],
  ["Universidade de São Paulo", "USP"],
  ["Unicamp", "UNICAMP"],
  ["comvest", "UNICAMP"],
  ["unesp", "UNESP"],
  ["Unesp-Enem", "UNESP"],
  ["UERJ", "UERJ"],
  ["UnB", "UnB"],
  ["Universidade de Brasília", "UnB"],
  ["UFPA", "UFPA"],
  ["FATEC", "FATEC"],
]) {
  const res = detectarIesForaDoSisu(query);
  assert.ok(
    res.some((item) => item.sigla === expectedSigla),
    `Expected ${expectedSigla} for query ${query}`,
  );
}

for (const negative of ["", "   ", "UFMG", "UFSCAR", "suspenso", "uspbrasilfake"]) {
  assert.equal(detectarIesForaDoSisu(negative).length, 0, `Unexpected match for ${negative}`);
}

const multi = detectarIesForaDoSisu("USP e Unicamp");
assert.deepEqual(multi.map((m) => m.sigla), ["USP", "UNICAMP"]);
console.log("NON_SISU_GUIDE_NODE_OK");
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", js_script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "NON_SISU_GUIDE_NODE_OK" in proc.stdout


def test_eco_wbs_1_2_wave1_regressions() -> None:
    styles_css = (WEB_DIR / "styles.css").read_text(encoding="utf-8")
    tokens_css = (WEB_DIR / "vendor" / "ecobr" / "tokens.css").read_text(encoding="utf-8")
    combined_css = f"{tokens_css}\n{styles_css}"
    assert ':root[data-theme="dark"] .btn-primary,\n@media' not in combined_css
    assert "--civic-green-btn:" in combined_css
    assert "--civic-green-btn-hover: #2e65cf;" in combined_css
    assert "#1c8c5b" not in combined_css
    assert ".sheet-head" in styles_css
    assert ".fieldset-title" in styles_css
    assert ".submode-btn.is-active" in styles_css

    index_html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    assert 'class="calc-layout"' not in index_html
    assert 'class="subtab-bar"' not in index_html
    assert 'class="subtab-btn' not in index_html

    report_tools = (WEB_DIR / "js" / "report-tools.js").read_text(encoding="utf-8")
    assert "ONTT" not in report_tools
    assert "ID Jovem, ANTT" in report_tools
    companion_script = """
import assert from "node:assert/strict";
import { getCompanionLinks } from "./web/js/report-tools.js";
for (const slug of ["tecnico", "basica", "redacao", "estudo", "creche-transporte"]) {
  const urls = getCompanionLinks(slug).external.map((item) => item.url);
  assert.ok(
    urls.includes("https://vstiago.github.io/direitos-br/bolsa-familia/"),
    `Expected bolsa-familia link for ${slug}, got ${JSON.stringify(urls)}`,
  );
}
const crecheUrls = getCompanionLinks("creche-transporte").external.map((item) => item.url);
assert.ok(crecheUrls.includes("https://vstiago.github.io/campo-br/compras-publicas/"));
assert.ok(crecheUrls.includes("https://vstiago.github.io/saude-br/vacinas/"));
for (const slug of ["tecnico", "catalogo-tecnico"]) {
  const urls = getCompanionLinks(slug).external.map((item) => item.url);
  assert.ok(urls.includes("https://vstiago.github.io/campo-br/"));
}
assert.ok(
  getCompanionLinks("escolas")
    .external.map((item) => item.url)
    .includes("https://vstiago.github.io/atlas-risco-br/"),
);
"""
    subprocess.run(
        ["node", "--input-type=module", "-e", companion_script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )

    manifest = json.loads((WEB_DIR / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert "28 ferramentas" in manifest["description"]

    app_js = (WEB_DIR / "js" / "app.js").read_text(encoding="utf-8")
    assert 'updateViaCache: "none"' in app_js


def test_eco_wbs_2_4_wave2_regressions() -> None:
    styles_css = (WEB_DIR / "styles.css").read_text(encoding="utf-8")
    tokens_css = (WEB_DIR / "vendor" / "ecobr" / "tokens.css").read_text(encoding="utf-8")
    components_css = (WEB_DIR / "vendor" / "ecobr" / "components.css").read_text(encoding="utf-8")
    combined_css = f"{tokens_css}\n{components_css}\n{styles_css}"
    for token_hex in ("#234fa8", "#7db1ff", "#2556b8", "#2e65cf"):
        assert token_hex in combined_css
    assert ".eco-microbar" in combined_css
    assert ".eco-microbar {" not in styles_css
    for css_cls in (
        ".triage-disclosure",
        ".advanced-details",
        ".preset-row",
        ".footer-privacy-row",
    ):
        assert css_cls in styles_css
    assert ':root[data-theme="light"] {\n  color-scheme: light;' in tokens_css
    assert ':root[data-theme="dark"] {\n  color-scheme: dark;' in tokens_css
    assert ':root:not([data-theme="light"])' in tokens_css.split("@media print", 1)[1]

    index_html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    assert 'content="#234fa8"' in index_html
    assert 'src="./vendor/ecobr/theme-init.js"' in index_html
    header_slice = index_html.split('<header class="site-header eco-site-header no-print">', 1)[
        1
    ].split("</header>", 1)[0]
    assert '<div class="eco-microbar">' in header_slice
    assert "Dev &amp; MCP" in header_slice
    for badge_txt in (
        "124 universidades · SISU",
        "181 mil escolas · IDEB",
        "7.080 escolas técnicas · CNCT",
    ):
        assert badge_txt in header_slice
    assert 'id="privacy-popover"' not in index_html
    assert 'id="hub-presets"' not in index_html
    assert 'id="active-version-badge"' not in index_html
    assert 'id="btn-clear-search"' in index_html
    footer_slice = index_html.split('<footer class="site-footer eco-footer no-print">', 1)[1].split(
        "</footer>", 1
    )[0]
    assert 'id="btn-clear-local"' in footer_slice
    assert (
        '<span id="privacy-feedback" class="badge badge-green" '
        'role="status" aria-live="polite" hidden></span>' in footer_slice
    )
    assert '<details id="hub-triage" class="triage-disclosure"' in index_html
    assert 'class="privacy-banner' not in index_html
    expected_presets = (
        ("form-sisu", "sisu-eng-multi"),
        ("form-cotas", "cotas-lb-ppi"),
        ("form-fies", "fies-social-med"),
        ("form-estagio", "estagio-clt"),
        ("form-tecnico", "etec-pontuacao"),
        ("form-eja", "eja-enem-2026"),
        ("form-frequencia", "freq-pedemeia"),
        ("form-material-escolar", "material-abusivo"),
        ("form-redacao", "redacao-c5-sisu"),
        ("form-estudo", "estudo-demo-sm2"),
    )
    for form_id, preset_id in expected_presets:
        form_slice = index_html.split(f'id="{form_id}"', 1)[1].split("</form>", 1)[0]
        assert f'data-preset="{preset_id}"' in form_slice

    sibling_links = re.findall(
        r'<a[^>]*href="https://vstiago\.github\.io/[^"]*"[^>]*>',
        index_html,
    )
    assert len(sibling_links) >= 9
    for link in sibling_links:
        assert 'target="_blank"' not in link

    manifest = json.loads((WEB_DIR / "manifest.webmanifest").read_text(encoding="utf-8"))
    assert manifest["theme_color"] == "#234fa8"
    assert "#234fa8" in (WEB_DIR / "icons" / "icon.svg").read_text(encoding="utf-8")
    assert "#234FA8" in (WEB_DIR / "js" / "share-card.js").read_text(encoding="utf-8")

    theme_init_js = (WEB_DIR / "vendor" / "ecobr" / "theme-init.js").read_text(encoding="utf-8")
    app_js = (WEB_DIR / "js" / "app.js").read_text(encoding="utf-8")
    all_app_js = "\n".join(
        [
            app_js,
            *(p.read_text(encoding="utf-8") for p in sorted((WEB_DIR / "js" / "app").glob("*.js"))),
        ]
    )
    report_js = (WEB_DIR / "js" / "report-tools.js").read_text(encoding="utf-8")
    escolas_js = (WEB_DIR / "js" / "escolas.js").read_text(encoding="utf-8")
    sw_js = (WEB_DIR / "sw.js").read_text(encoding="utf-8")

    prefs_js = (WEB_DIR / "vendor" / "ecobr" / "prefs.js").read_text(encoding="utf-8")
    for storage_key in ("ecobr:theme", "ecobr:font"):
        assert storage_key in theme_init_js
        assert storage_key in prefs_js

    assert "legacyThemeKey: LEGACY_THEME_KEY" in app_js
    assert "legacyFontKey: LEGACY_FONT_SCALE_STORAGE_KEY" in app_js
    assert "safeRemoveStorage(w, legacyThemeKey)" in prefs_js
    assert "safeRemoveStorage(w, legacyFontKey)" in prefs_js
    assert "Zero-PII" not in index_html
    assert "Dossiê Estudantil (Sem Cadastro)" in report_js
    assert "Garantia Zero-PII" not in report_js
    assert "Zero-AI" not in report_js
    assert "./vendor/ecobr/theme-init.js" in sw_js
    assert "total_com_ideb" in escolas_js
    assert "Com nota IDEB" in all_app_js
    assert "advanced-details" in all_app_js
    assert 'id="ics-export-feedback"' in index_html
    assert 'id="ics-export-feedback"' not in footer_slice
    assert "sem PII" not in all_app_js
    assert "${loaded.origem}" not in all_app_js
    assert "updateVersionBadge" not in all_app_js

    styles_css = (WEB_DIR / "styles.css").read_text(encoding="utf-8")
    tokens_css = (WEB_DIR / "vendor" / "ecobr" / "tokens.css").read_text(encoding="utf-8")
    assert ".privacy-popover" not in styles_css
    assert ".presets-disclosure" not in styles_css
    print_css = tokens_css.split("@media print", 1)[1]
    assert "--civic-green: #234fa8;" in print_css
    assert "--civic-green-soft: #eaf0fb;" in print_css

    from scripts.build_web_pages import TOOL_PAGES, render_subpage_html

    basica_spec = next(spec for spec in TOOL_PAGES if spec.slug == "basica")
    basica_html = render_subpage_html(index_html, basica_spec)
    assert "sem PII" not in basica_html and "Zero-PII" not in basica_html


def test_eco_wbs_3_2_ecobr_kit_adoption(tmp_path: Path) -> None:
    from ecobr_kit.audit import WebAuditConfig, audit_web_dir
    from ecobr_kit.sync import sync_web_assets
    from ecobr_kit.web_builder import check_balanced_tags

    sync_res = sync_web_assets(WEB_DIR / "vendor" / "ecobr", profile="core", check=True)
    assert sync_res.ok, f"Vendor assets out of sync: {sync_res}"

    issues = audit_web_dir(
        WebAuditConfig(
            web_dir=WEB_DIR,
            cache_prefix="estudante-br-v",
            require_all_js_precached=False,
        )
    )
    assert issues == [], f"Unexpected WebAuditConfig issues: {issues}"

    page_404 = (WEB_DIR / "404.html").read_text(encoding="utf-8")
    assert 'data-eco-site="estudante"' in page_404
    assert 'name="robots" content="noindex"' in page_404
    assert "script-src 'self'" in page_404
    assert 'src="/estudante-br/vendor/ecobr/theme-init.js"' in page_404
    assert 'href="/estudante-br/vendor/ecobr/tokens.css"' in page_404
    for spec in TOOL_PAGES:
        assert f'href="/estudante-br/{spec.slug}/"' in page_404

    count, errors = build_site(output_dir=tmp_path)
    assert errors == []
    assert count == len(TOOL_PAGES)
    orig_index_len = len((WEB_DIR / "index.html").read_text(encoding="utf-8"))
    for slug in ("sisu", "cotas"):
        sub_html = (tmp_path / slug / "index.html").read_text(encoding="utf-8")
        assert f'id="panel-{slug}"' in sub_html
        for other in TOOL_PAGES:
            if other.slug != slug:
                assert f'id="panel-{other.slug}"' not in sub_html
        assert check_balanced_tags(sub_html) == []
        assert len(sub_html) < orig_index_len

    node_script = """
import assert from "node:assert/strict";
import { createCommandPalette } from "./web/vendor/ecobr/eco-shell.js";
import { ECO_FONT_KEY, ECO_THEME_KEY, initEcoPrefs } from "./web/vendor/ecobr/prefs.js";

const store = new Map([
  ["estudante_br_theme_v1", "dark"],
  ["estudante_br_font_scale_v1", "lg"],
]);
const listeners = new Map();
const attrs = new Map();
const rootEl = {
  dataset: {},
  setAttribute: (k, v) => attrs.set(k, String(v)),
  removeAttribute: (k) => attrs.delete(k),
};
function makeBtn() {
  const bAttrs = new Map();
  const bListeners = new Map();
  const classes = new Set();
  return {
    textContent: "",
    disabled: false,
    classList: {
      toggle: (cls, force) => (force ? classes.add(cls) : classes.delete(cls)),
    },
    setAttribute: (k, v) => bAttrs.set(k, String(v)),
    getAttribute: (k) => bAttrs.get(k) ?? null,
    addEventListener: (ev, fn) => bListeners.set(ev, fn),
    removeEventListener: (ev) => bListeners.delete(ev),
  };
}
const fakeWin = {
  localStorage: {
    getItem: (k) => store.get(k) ?? null,
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: (k) => store.delete(k),
  },
  matchMedia: () => ({ matches: false, addEventListener() {}, removeEventListener() {} }),
  addEventListener: (ev, fn) => listeners.set(ev, fn),
  removeEventListener: (ev) => listeners.delete(ev),
};
const fakeDoc = { documentElement: rootEl };
const themeBtn = makeBtn();
const prefs = initEcoPrefs({
  cycle: "tri",
  legacyThemeKey: "estudante_br_theme_v1",
  legacyFontKey: "estudante_br_font_scale_v1",
  themeButton: themeBtn,
  fontDecBtn: makeBtn(),
  fontResetBtn: makeBtn(),
  fontIncBtn: makeBtn(),
  win: fakeWin,
  doc: fakeDoc,
});
assert.equal(prefs.getThemeMode(), "dark");
assert.equal(prefs.getFontScale(), "lg");
assert.equal(rootEl.dataset.fontScale, "lg");
prefs.cycleTheme();
assert.equal(prefs.getThemeMode(), "light");
assert.equal(store.get(ECO_THEME_KEY), "light");
assert.equal(store.has("estudante_br_theme_v1"), false);
prefs.setFontScale("xl");
assert.equal(store.get(ECO_FONT_KEY), "xl");
assert.equal(store.has("estudante_br_font_scale_v1"), false);
prefs.destroy();

function makeEl(tag) {
  const el = {
    tagName: tag.toUpperCase(),
    children: [],
    listeners: new Map(),
    attrs: new Map(),
    className: "",
    textContent: "",
    value: "",
    open: false,
    classList: { add() {} },
    setAttribute(k, v) { this.attrs.set(k, String(v)); },
    removeAttribute(k) { this.attrs.delete(k); },
    addEventListener(ev, fn) { this.listeners.set(ev, fn); },
    removeEventListener(ev) { this.listeners.delete(ev); },
    appendChild(c) { this.children.push(c); return c; },
    showModal() { this.open = true; },
    close() { this.open = false; },
    focus() {},
    remove() {},
    set innerHTML(v) { if (v === "") this.children = []; },
  };
  return el;
}
const palDocListeners = new Map();
const palDoc = {
  body: makeEl("body"),
  activeElement: null,
  createElement: (tag) => makeEl(tag),
  addEventListener: (ev, fn) => palDocListeners.set(ev, fn),
  removeEventListener: (ev) => palDocListeners.delete(ev),
};
let chosen = null;
const triggerEl = makeEl("button");
const palette = createCommandPalette({
  items: [
    {
      id: "sisu",
      title: "Simulador SISU Multi-ENEM",
      category: "Superior",
      keywords: ["sisu", "enem"],
    },
    {
      id: "cotas",
      title: "Nova Lei de Cotas",
      category: "Superior",
      keywords: ["cotas", "renda"],
    },
  ],
  triggerEl,
  onSelect: (item) => { chosen = item.id; },
  doc: palDoc,
  win: { location: { href: "" } },
});
palette.open();
assert.equal(palette.getFiltered().length, 2);
const dialogEl = palDoc.body.children[0];
const inputEl = dialogEl.children[0].children[0];
inputEl.value = "cotas";
inputEl.listeners.get("input")();
assert.equal(palette.getFiltered().length, 1);
assert.equal(palette.getFiltered()[0].id, "cotas");
inputEl.listeners.get("keydown")({ key: "Enter", preventDefault() {} });
assert.equal(chosen, "cotas");
palette.destroy();
console.log(JSON.stringify({ ok: true }));
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(proc.stdout)["ok"] is True


def test_wave3_r1_regressions() -> None:
    from scripts.build_web_pages import render_not_found_html

    nf_html = render_not_found_html()
    assert 'data-legacy-theme-key="estudante_br_theme_v1"' in nf_html
    assert 'data-legacy-font-key="estudante_br_font_scale_v1"' in nf_html
    assert (WEB_DIR / "404.html").read_text(encoding="utf-8") == nf_html

    node_script = r"""
import assert from "node:assert/strict";
import fs from "node:fs";
import { SHARED_FIELD_LINKS, applySharedProfileToDoc } from "./web/js/shared-state.js";
import { registerEstudanteWebMcp, buildWebMcpTools } from "./web/js/webmcp.js";

// 0. Controles prouni-* vinculados ao perfil compartilhado Zero-PII
assert.ok(SHARED_FIELD_LINKS.uf.controls.includes("prouni-uf"));
assert.ok(SHARED_FIELD_LINKS.renda_familiar.controls.includes("prouni-renda"));
assert.ok(SHARED_FIELD_LINKS.pessoas_familia.controls.includes("prouni-pessoas"));
assert.ok(SHARED_FIELD_LINKS.pcd.controls.includes("prouni-pcd"));

// 1. applySharedProfileToDoc(doc, profile) does not mutate sessionStorage
let setCalls = 0;
const spyStorage = {
  getItem: () => null,
  setItem: () => { setCalls += 1; },
  removeItem: () => {},
};
const idadeEl = {
  id: "cotas-idade", type: "number", min: "0", max: "120", value: "", tagName: "INPUT",
};
const prouniUfEl = { id: "prouni-uf", type: "text", value: "", tagName: "INPUT" };
const prouniRendaEl = { id: "prouni-renda", type: "number", value: "", tagName: "INPUT" };
const prouniPessoasEl = { id: "prouni-pessoas", type: "number", value: "", tagName: "INPUT" };
const prouniPcdEl = { id: "prouni-pcd", type: "checkbox", checked: false, tagName: "INPUT" };
const els = {
  "cotas-idade": idadeEl,
  "prouni-uf": prouniUfEl,
  "prouni-renda": prouniRendaEl,
  "prouni-pessoas": prouniPessoasEl,
  "prouni-pcd": prouniPcdEl,
};
const applied = applySharedProfileToDoc(
  { getElementById: (id) => els[id] || null },
  { idade: 19, uf: "DF", renda_familiar: "3200.50", pessoas_familia: "3", pcd: true },
  spyStorage,
);
assert.equal(setCalls, 0);
assert.ok(applied.includes("cotas-idade"));
assert.ok(applied.includes("prouni-uf"));
assert.ok(applied.includes("prouni-renda"));
assert.ok(applied.includes("prouni-pessoas"));
assert.ok(applied.includes("prouni-pcd"));
assert.equal(idadeEl.value, "19");
assert.equal(prouniUfEl.value, "DF");
assert.equal(prouniRendaEl.value, "3200.50");
assert.equal(prouniPessoasEl.value, "3");
assert.equal(prouniPcdEl.checked, true);

// 2. registerEstudanteWebMcp awaits async registerTool and allows clean texto_rascunho
const regNames = [];
const regRes = await registerEstudanteWebMcp(
  { paramsData: { default_competencia: "2026-12", parametros: { "2026-12": {} } } },
  {
    modelContext: {
      async registerTool(t) {
        await Promise.resolve();
        regNames.push(t.name);
      },
    },
  },
);
assert.equal(regRes.supported, true);
assert.ok(regRes.count >= 20);
assert.ok(regNames.includes("avaliar_rubrica_redacao_enem"));

const tools = buildWebMcpTools({});
const redacaoTool = tools.find((t) => t.name === "avaliar_rubrica_redacao_enem");
const cleanRes = await redacaoTool.execute({
  linhas_escritas: 25,
  c1_norma_culta: 160,
  c2_compreensao_repertorio: 160,
  c3_projeto_argumentacao: 160,
  c4_coesao_operadores: 160,
  c5_agente: true,
  c5_acao: true,
  c5_meio_modo: true,
  c5_efeito_finalidade: true,
  c5_detalhamento: false,
  texto_rascunho: "A democratização da educação básica exige investimento contínuo.",
});
assert.equal(cleanRes.ok, true);
const piiRes = await redacaoTool.execute({
  linhas_escritas: 25,
  texto_rascunho: "Meu CPF é 123.456.789-00.",
});
assert.equal(piiRes.ok, false);

// 3. Static contracts for sw.js, app.js and state-forms.js
const swText = fs.readFileSync("./web/sw.js", "utf8");
assert.match(swText, /offlineRedirectSingleSlug:\s*true/);
const appText = fs.readFileSync("./web/js/app.js", "utf8");
assert.match(appText, /navigator\.onLine\s*===\s*false/);
const stateFormsText = fs.readFileSync("./web/js/app/state-forms.js", "utf8");
assert.match(stateFormsText, /const prev = loadJsonStorage\(STORAGE_KEY, null\);/);
console.log(JSON.stringify({ ok: true }));
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(proc.stdout)["ok"] is True


def test_wave3_r2_regressions() -> None:
    root = Path(__file__).resolve().parents[1]
    script = r"""
import assert from "node:assert/strict";
import path from "node:path";
import { pathToFileURL } from "node:url";

const webDir = process.argv[2];
const scMod = await import(pathToFileURL(path.join(webDir, "js", "share-card.js")).href);

const base = {
  slug: "sisu",
  title: "SISU 2026",
  category: "Acesso ao Ensino Superior",
  legalBasis: "Edital MEC 2026",
  highlights: ["Nota de corte simulada"],
};
const payloadRes = scMod.buildSafeCardPayload({
  ...base,
  shareUrl: "https://vstiago.github.io/estudante-br/#sisu&s=eyJ2IjoxfQ-12345678901-ab",
});
assert.equal(payloadRes.ok, true, `Share payload bloqueado indevidamente: ${payloadRes.error}`);

for (const badUrl of [
  "https://vstiago.github.io/estudante-br/?cpf=12345678900#sisu&s=eyJ2IjoxfQ",
  "https://vstiago.github.io/estudante-br/#sisu&s=eyJ2IjoxfQ&cpf=123.456.789-00",
  "https://vstiago.github.io/estudante-br/?a=1&s=12345678900",
  "https://vstiago.github.io/estudante-br/?a=1&s=joao@email.com",
  "https://vstiago.github.io/estudante-br/#sisu&s=123.456.789-00",
  "https://vstiago.github.io/estudante-br/#sisu&s=joao@email.com",
  "https://vstiago.github.io/estudante-br/#sisu&s=12.345.678/0001-99",
  "https://vstiago.github.io/estudante-br/#s=12345678900",
]) {
  const blocked = scMod.buildSafeCardPayload({ ...base, shareUrl: badUrl });
  assert.equal(blocked.ok, false, `Bypass de PII detectado em: ${badUrl}`);
}

const ctxProxy = new Proxy(
  {
    measureText: (txt) => ({ width: String(txt || "").length * 8 }),
    createLinearGradient: () => ({ addColorStop() {} }),
  },
  {
    get(target, prop) {
      if (prop in target) return target[prop];
      return () => {};
    },
    set(target, prop, value) {
      target[prop] = value;
      return true;
    },
  },
);
const badDoc = {
  createElement(tag) {
    assert.equal(tag, "canvas");
    return {
      width: 0,
      height: 0,
      getContext: (kind) => (kind === "2d" ? ctxProxy : null),
      toDataURL: () => "",
    };
  },
  body: { appendChild() {}, removeChild() {} },
};

await assert.rejects(
  () => scMod.downloadResultCardPng(payloadRes.payload, { format: "square", doc: badDoc }),
  /Canvas indisponível/i,
);
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-", str(root / "web")],
        input=script,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"


def test_eco_wbs_4_2_modular_app_and_lazy_imports() -> None:
    app_entry = (WEB_DIR / "js" / "app.js").resolve()
    app_txt = app_entry.read_text(encoding="utf-8")
    assert len(app_txt.splitlines()) < 900
    assert len(app_txt.encode("utf-8")) < 35_000

    static_re = re.compile(
        r"""(?:import|export)\s+[^;]*?from\s+["'](\.[^"']+)["']|import\s+["'](\.[^"']+)["']""",
        re.S,
    )
    visited: set[Path] = set()
    stack: list[Path] = [app_entry]
    while stack:
        cur = stack.pop()
        if cur in visited or not cur.is_file():
            continue
        visited.add(cur)
        txt = cur.read_text(encoding="utf-8")
        for match in static_re.finditer(txt):
            rel = match.group(1) or match.group(2)
            stack.append((cur.parent / rel).resolve())

    boot_bytes = sum(p.stat().st_size for p in visited)
    assert boot_bytes < 90_000, f"Static boot closure too large: {boot_bytes} B"

    visited_names = {p.name for p in visited}
    lazy_targets = {
        "sisu-simulador.js",
        "enem-proprio.js",
        "cotas.js",
        "fies.js",
        "bolsas.js",
        "tecnico.js",
        "tecnico-catalogo.js",
        "eja.js",
        "frequencia.js",
        "basica.js",
        "escolas.js",
        "material-escolar.js",
        "estagio.js",
        "aprendiz.js",
        "meia-entrada.js",
        "redacao.js",
        "estudo-sm2.js",
        "pack-builder.js",
        "report-tools.js",
        "share-card.js",
        "share-state.js",
        "shared-state.js",
        "webmcp.js",
    }
    ui_chunk_names = {
        "report-actions.js",
        "hub-presets.js",
        "state-forms.js",
        "ui-acesso-superior.js",
        "ui-graduacao.js",
        "ui-trabalho-direitos.js",
        "ui-tecnico-eja.js",
        "ui-educacao-basica.js",
        "ui-redacao-estudo.js",
    }
    leaked_boot = sorted(visited_names & (lazy_targets | ui_chunk_names))
    assert not leaked_boot, f"Boot static closure leaked lazy modules: {leaked_boot}"
    assert "money.js" not in visited_names, "money.js leaked back into static boot closure"
    assert {"hub-presets.js", "state-forms.js"}.isdisjoint(visited_names)

    app_dir = (WEB_DIR / "js" / "app").resolve()
    app_modules = sorted(app_dir.glob("*.js"))
    sw_urls = extract_precache_urls((WEB_DIR / "sw.js").read_text(encoding="utf-8"))
    for mod_path in app_modules:
        assert f"./js/app/{mod_path.name}" in sw_urls, f"Missing SW precache for {mod_path.name}"
        if mod_path.name in ui_chunk_names:
            mod_txt = mod_path.read_text(encoding="utf-8")
            static_refs = {
                (mod_path.parent / (m.group(1) or m.group(2))).resolve().name
                for m in static_re.finditer(mod_txt)
            }
            forbidden_refs = lazy_targets | (ui_chunk_names - {mod_path.name})
            leaked_ui = sorted(static_refs & forbidden_refs)
            assert not leaked_ui, (
                f"{mod_path.name} statically imports lazy/sibling targets: {leaked_ui}"
            )

    index_html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    assert "Carregando parâmetros locais…" in index_html
    assert "28 ferramentas prontas · Offline" in app_txt
    assert "document.modelContext" in app_txt
    show_hub_block = app_txt.split("showHub(", 1)[1].split("async runModule(", 1)[0]
    assert "_tabSeq" in show_hub_block
    report_actions_txt = (app_dir / "report-actions.js").read_text(encoding="utf-8")
    assert "app._tabSeq !== seq" in report_actions_txt
    state_forms_txt = (app_dir / "state-forms.js").read_text(encoding="utf-8")
    assert "TAB_SLUGS.filter" in state_forms_txt
    basica_txt = (app_dir / "ui-educacao-basica.js").read_text(encoding="utf-8")
    assert "_escolasStatusSeq" in basica_txt and "_escolasRunSeq" in basica_txt
    tecnico_txt = (app_dir / "ui-tecnico-eja.js").read_text(encoding="utf-8")
    assert "ensureTecnicoCatalog" in tecnico_txt and "_cattecSeq" in tecnico_txt
    redacao_txt = (app_dir / "ui-redacao-estudo.js").read_text(encoding="utf-8")
    assert "_estudoRenderSeq" in redacao_txt

    subprocess.run(
        ["node", "--check", str(app_entry), *(str(p) for p in app_modules)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )

    node_script = """
import assert from "node:assert/strict";
import { SHARED_CONTROL_IDS, TAB_SLUGS } from "./web/js/app/meta.js";
import { SHARED_FIELD_LINKS } from "./web/js/shared-state.js";
import {
  ENGINE_LOADERS,
  SLUG_TO_UI_GROUP,
  clearLoaderCacheForTests,
  loadEngine,
  loadHubPresets,
  loadReportActions,
  loadReportTools,
  loadShareCard,
  loadShareState,
  loadSharedState,
  loadStateForms,
  loadUiChunk,
  loadUiForSlug,
  loadWebMcp,
} from "./web/js/app/loaders.js";

const expectedSharedIds = new Set(
  Object.values(SHARED_FIELD_LINKS).flatMap((g) => g.controls),
);
assert.deepEqual([...SHARED_CONTROL_IDS].sort(), [...expectedSharedIds].sort());

assert.equal(TAB_SLUGS.length, 28);
for (const slug of TAB_SLUGS) {
  assert.ok(slug in ENGINE_LOADERS, `Missing ENGINE_LOADERS[${slug}]`);
  assert.ok(slug in SLUG_TO_UI_GROUP, `Missing SLUG_TO_UI_GROUP[${slug}]`);
  const modA = await loadEngine(slug);
  const modB = await loadEngine(slug);
  assert.equal(modA, modB, `loadEngine(${slug}) not memoized`);
  assert.ok(Object.keys(modA).length > 0, `Empty exports for ${slug}`);
}

for (const [label, fn] of [
  ["pack-builder", () => loadEngine("pack-builder")],
  ["report-tools", loadReportTools],
  ["share-card", loadShareCard],
  ["share-state", loadShareState],
  ["shared-state", loadSharedState],
  ["report-actions", loadReportActions],
  ["hub-presets", loadHubPresets],
  ["state-forms", loadStateForms],
  ["webmcp", loadWebMcp],
]) {
  const a = await fn();
  const b = await fn();
  assert.equal(a, b, `${label} not memoized`);
  assert.ok(Object.keys(a).length > 0, `${label} exported nothing`);
}

const expectedUiExports = {
  "acesso-superior": [
    "renderEnemEditions",
    "ensureSisuCatalog",
    "runSisu",
    "runCotas",
    "runProuni",
    "runFies",
    "runSeriados",
    "runOlimpiadas",
    "runBolsas",
  ],
  graduacao: ["runCrIra", "runExtensaoAcc", "runIesPrivada", "runAbnt", "runPosGraduacao"],
  "trabalho-direitos": [
    "runEstagio",
    "runAprendiz",
    "runMeiaEntrada",
    "runAcessibilidadeProvas",
  ],
  "tecnico-eja": ["ensureTecnicoCatalog", "runTecnico", "runEja", "runCatalogoTecnico"],
  "educacao-basica": [
    "runFrequencia",
    "runBasica",
    "runMaterialEscolar",
    "updateEscolasShardStatus",
    "runEscolas",
    "runCrecheTransporte",
  ],
  "redacao-estudo": [
    "bindEstudoPanelEvents",
    "ensureEstudoState",
    "resetEstudoState",
    "ensureEstudoStore",
    "wipeEstudoLocalData",
    "exportEstudoProgress",
    "importEstudoProgress",
    "runRedacao",
    "runTriCronograma",
    "initEstudoView",
    "renderEstudo",
  ],
};

for (const [group, names] of Object.entries(expectedUiExports)) {
  const chunkA = await loadUiChunk(group);
  const chunkB = await loadUiChunk(group);
  assert.equal(chunkA, chunkB, `loadUiChunk(${group}) not memoized`);
  for (const name of names) {
    assert.equal(typeof chunkA[name], "function", `Missing ${name} in ${group}`);
  }
}

assert.equal(await loadUiForSlug("sisu"), await loadUiChunk("acesso-superior"));
const actions = await loadReportActions();
for (const name of [
  "bindModalControls",
  "buildCurrentShareUrl",
  "exportStudentCalendar",
  "finalizeResult",
  "syncPrintDossier",
  "renderCompanionStrip",
  "openShareModal",
  "exportShareCard",
  "openProtocolModal",
]) {
  assert.equal(typeof actions[name], "function", `Missing ${name} in report-actions`);
}

await assert.rejects(() => loadEngine("inexistente"), /desconhecido/i);
await assert.rejects(() => loadUiChunk("inexistente"), /desconhecido/i);
clearLoaderCacheForTests();
const origCotasLoader = ENGINE_LOADERS.cotas;
let cotasAttempts = 0;
ENGINE_LOADERS.cotas = () => {
  cotasAttempts += 1;
  if (cotasAttempts === 1) {
    return Promise.reject(new Error("Simulated transient network error"));
  }
  return origCotasLoader();
};
try {
  await assert.rejects(() => loadEngine("cotas"), /Simulated transient/);
  const cotasRetried = await loadEngine("cotas");
  assert.equal(typeof cotasRetried.classificarCotasSisu, "function");
  assert.equal(cotasAttempts, 2);
} finally {
  ENGINE_LOADERS.cotas = origCotasLoader;
}
console.log("MODULAR_APP_OK");
"""
    proc_mod = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "MODULAR_APP_OK" in proc_mod.stdout


def test_estudante_share_card_v020_highlights() -> None:
    node_script = r"""
import assert from "node:assert/strict";
import { buildEstudanteCardData } from "./web/js/app/report-actions.js";
import { buildSafeCardPayload } from "./web/js/share-card.js";

const makeEl = (props) => ({
  querySelector: (s) => props.qs?.[s] ?? null,
  querySelectorAll: (s) => props.qsa?.[s] ?? [],
  textContent: props.text ?? "",
});

const catDoc = {
  getElementById: (id) => ({
    "cattec-uf": { value: "SP" },
    "cattec-rede": { value: "todas" },
    "cattec-curso": { value: "Informática" },
  })[id] ?? null,
};
const catRes = makeEl({
  qsa: {
    ".kpi-box": [
      makeEl({
        qs: {
          ".kpi-label": { textContent: "Ofertas filtradas" },
          ".kpi-val, .kpi-value": { textContent: "42" },
        },
      }),
      makeEl({
        qs: {
          ".kpi-label": { textContent: "Exibidas" },
          ".kpi-val, .kpi-value": { textContent: "20" },
        },
      }),
      makeEl({
        qs: {
          ".kpi-label": { textContent: "Privacidade" },
          ".kpi-val, .kpi-value": { textContent: "Sem cadastro" },
        },
      }),
    ],
    ".offer-item": [
      makeEl({
        qs: {
          ".offer-title": { textContent: "Técnico em Informática" },
          ".offer-top .badge": { textContent: "REDE FEDERAL" },
          ".offer-meta strong": { textContent: "IFSP Campus Campinas" },
          ".offer-meta": {
            textContent: "IFSP Campus Campinas · Campinas/SP · Código INEP 35000001",
          },
        },
        qsa: {
          ".badges-row .badge": [
            { textContent: "Informação e Comunicação" },
            { textContent: "CNCT 1200h" },
          ],
        },
      }),
    ],
  },
});
const catData = buildEstudanteCardData("catalogo-tecnico", catRes, {
  doc: catDoc,
  competencia: "2026-12 (Vigente · SM R$ 1.621,00)",
});
assert.equal(catData.subtitle, "Filtros: SP · Informática");
assert.equal(catData.competencia, "2026-12");
assert.ok(catData.highlights.some((h) => h.includes("42 ofertas públicas")));
assert.ok(
  catData.highlights.some(
    (h) => h.includes("Técnico em Informática") && h.includes("IFSP Campus Campinas"),
  ),
);
assert.ok(catData.highlights.every((h) => !/Privacidade|Exibidas/i.test(h)));
const catBuilt = buildSafeCardPayload({
  slug: "catalogo-tecnico",
  title: "Catálogo Técnico",
  ...catData,
});
assert.equal(catBuilt.ok, true);
assert.equal(catBuilt.payload.subtitle, "Filtros: SP · Informática");

const cotasRes = makeEl({
  qs: { ".alert-box": { textContent: "Cascata de concorrência: AC -> LI_EP -> LB_PPI." } },
  qsa: {
    ".kpi-box": [
      makeEl({
        qs: {
          ".kpi-label": { textContent: "Cota mais específica" },
          ".kpi-val, .kpi-value": { textContent: "LB_PPI" },
        },
      }),
      makeEl({
        qs: {
          ".kpi-label": { textContent: "Renda per capita" },
          ".kpi-val, .kpi-value": { textContent: "R$ 800,00" },
        },
      }),
    ],
  },
});
const cotasData = buildEstudanteCardData("cotas", cotasRes, {
  doc: { getElementById: () => null },
  competencia: "2026-12",
});
assert.ok(cotasData.highlights.some((h) => h.includes("Cota mais específica: LB_PPI")));
assert.ok(cotasData.highlights.some((h) => h.includes("→") && !h.includes("->")));

const matRes = makeEl({
  qsa: {
    ".badges-row .badge": [
      { textContent: "2 proibido(s) (Lei 12.886)" },
      { textContent: "1 permitido(s)" },
    ],
    "tbody tr": [
      makeEl({
        qsa: {
          td: [
            { textContent: "2 rolos de papel higiênico" },
            { textContent: "Uso coletivo" },
            { textContent: "Proibido" },
          ],
        },
      }),
      makeEl({
        qsa: {
          td: [
            { textContent: "1 caixa de lápis" },
            { textContent: "Individual" },
            { textContent: "OK" },
          ],
        },
      }),
    ],
  },
});
const matData = buildEstudanteCardData("material-escolar", matRes, {
  doc: { getElementById: () => null },
  competencia: "2026-12",
});
assert.ok(matData.highlights[0].includes("Resumo:"));
assert.ok(matData.highlights.some((h) => h.includes("Proibido: 2 rolos de papel higiênico")));

const sisuDoc = {
  getElementById: (id) =>
    ({ "sisu-uf": { value: "MG" }, "sisu-curso": { value: "Engenharia" } })[id] ?? null,
};
const sisuRes = makeEl({
  qsa: {
    ".kpi-box": [
      makeEl({
        qs: {
          ".kpi-label": { textContent: "Ofertas filtradas" },
          ".kpi-val, .kpi-value": { textContent: "8" },
        },
      }),
      makeEl({
        qs: {
          ".kpi-label": { textContent: "Edições válidas" },
          ".kpi-val, .kpi-value": { textContent: "2026" },
        },
      }),
    ],
    ".offer-item": [
      makeEl({
        qs: {
          ".offer-title": { textContent: "UFMG (MG) · Engenharia Civil" },
          ".offer-top .badge-blue": { textContent: "Melhor ENEM 2026: 740.20" },
          "tbody tr": makeEl({
            qsa: {
              td: [
                { textContent: "AC" },
                { textContent: "40" },
                { textContent: "740.20" },
                { textContent: "725.10" },
                { textContent: "+15.10" },
                { textContent: "Acima" },
              ],
            },
          }),
        },
      }),
    ],
  },
});
const sisuData = buildEstudanteCardData("sisu", sisuRes, { doc: sisuDoc, competencia: "2026-12" });
assert.ok(sisuData.subtitle.includes("MG") && sisuData.subtitle.includes("Engenharia"));
assert.ok(sisuData.highlights.some((h) => h.includes("UFMG (MG)") && h.includes("740.20")));
console.log("ESTUDANTE_CARD_V020_OK");
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert "ESTUDANTE_CARD_V020_OK" in proc.stdout


def test_hub_filter_counts_and_vestibular_area() -> None:
    """Garante que os chips de filtro, seções e optgroups batem com os cards reais."""
    import re
    from collections import Counter

    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    meta_js = (ROOT / "web" / "js" / "app" / "meta.js").read_text(encoding="utf-8")
    app_js = (ROOT / "web" / "js" / "app.js").read_text(encoding="utf-8")

    cards = re.findall(r'class="hub-card"[^>]*data-group="([^"]+)"', html)
    assert len(cards) == 28
    group_counts = Counter(cards)
    assert group_counts["vestibular"] == 7
    assert group_counts["superior"] == 6

    sections = set(re.findall(r'data-group-section="([^"]+)"', html))
    assert sections == set(group_counts.keys())

    chips = re.findall(
        r'data-group-filter="([^"]+)"[^>]*>([^<]+)</button>',
        html,
    )
    assert len(chips) == len(group_counts) + 1
    for group_key, label in chips:
        m = re.search(r"\((\d+)\)\s*$", label)
        assert m is not None, f"Chip sem contador: {label!r}"
        expected = len(cards) if group_key == "all" else group_counts[group_key]
        assert int(m.group(1)) == expected, (
            f"Chip {group_key!r} mostra {m.group(1)}, esperado {expected}"
        )

    select_match = re.search(
        r'<select id="quick-calc-select"[^>]*>(.*?)</select>',
        html,
        flags=re.DOTALL,
    )
    assert select_match is not None
    optgroups = re.findall(
        r'<optgroup label="([^"]+)">(.*?)</optgroup>',
        select_match.group(1),
        flags=re.DOTALL,
    )
    assert len(optgroups) == len(group_counts)
    for label, body in optgroups:
        m = re.search(r"\((\d+)\)\s*$", label)
        assert m is not None, f"Optgroup sem contador: {label!r}"
        options = re.findall(r"<option value=", body)
        assert int(m.group(1)) == len(options), (
            f"Optgroup {label!r} mostra {m.group(1)}, esperado {len(options)}"
        )

    presets_js = (ROOT / "web" / "js" / "app" / "hub-presets.js").read_text(encoding="utf-8")
    assert 'category: "ENEM & Vestibular"' in meta_js
    assert 'category: "Ensino Superior & Pós"' in meta_js
    assert "vestibular: {" in presets_js
    assert "syncHubFilterCounts()" in app_js
    assert "allCards.length || 16" not in app_js

    assert "Ensino Superior (12)" not in html
    footer_groups = re.findall(
        r'<div class="tool-directory-group">\s*<h3>([^<]+)</h3>\s*'
        r'<ul class="tool-directory-list">(.*?)</ul>\s*</div>',
        html,
        flags=re.DOTALL,
    )
    assert len(footer_groups) == 6
    footer_total = 0
    for heading, ul_body in footer_groups:
        m = re.search(r"\((\d+)\)\s*$", heading)
        assert m is not None, f"Grupo do rodapé sem contador: {heading!r}"
        links = re.findall(r"<li><a href=", ul_body)
        assert int(m.group(1)) == len(links), (
            f"Rodapé {heading!r} mostra {m.group(1)}, esperado {len(links)}"
        )
        footer_total += len(links)
    assert footer_total == 28


def test_wbs_20_4_1_prouni_ui_aria_sw_bypass_and_escaping() -> None:
    html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    for elem_id in (
        "btn-prouni-reusar-sisu",
        "prouni-reuse-feedback",
        "prouni-ofertas-panel",
        "prouni-ofertas-curso",
        "prouni-ofertas-municipio",
        "prouni-ofertas-ies",
        "prouni-ofertas-turno",
        "prouni-ofertas-bolsa",
        "prouni-ofertas-ensino",
        "prouni-ofertas-ocultar-alerta",
        "prouni-ofertas-somente-corte",
        "btn-prouni-buscar-ofertas",
        "prouni-ofertas-status",
        "prouni-comparador",
        "prouni-ofertas-result",
    ):
        assert f'id="{elem_id}"' in html, f"Elemento obrigatório ausente: {elem_id}"
    assert 'aria-controls="prouni-ofertas-result"' in html
    assert 'aria-labelledby="prouni-ofertas-heading"' in html

    sw_js = (WEB_DIR / "sw.js").read_text(encoding="utf-8")
    assert '"/data/prouni/"' in sw_js
    assert '"./data/prouni-manifest.json"' in sw_js
    assert 'p.endsWith("/data/prouni-manifest.json")' in sw_js
    assert '"./js/prouni-ofertas.js"' in sw_js

    import shutil

    node = shutil.which("node")
    assert node is not None
    script = r"""
import assert from "node:assert/strict";
import { loadEngine, loadProuniManifest } from "./web/js/app/loaders.js";
import {
  applySisuScoresToProuniForm,
  bindProuniOfertasUi,
  formatProuniMicroBadge,
  prouniOfferKey,
  renderProuniAwaitingSnapshotHtml,
  renderProuniComparadorHtml,
  renderProuniOfertaCardHtml,
  validateProuniManifestEntry,
} from "./web/js/app/ui-acesso-superior.js";

// Lazy loader memoizado
const modA = await loadEngine("prouni-ofertas");
const modB = await loadEngine("prouni-ofertas");
assert.equal(modA, modB);
assert.equal(typeof modA.consultarProuniOfertasComShard, "function");

// Fallback gracioso awaiting_snapshot
const waitMan = await loadProuniManifest(async () => new Response("nope", { status: 404 }));
assert.equal(waitMan.status, "awaiting_snapshot");
const waitHtml = renderProuniAwaitingSnapshotHtml("DF");
assert.match(waitHtml, /Fala\.BR/);
assert.match(waitHtml, /DF/);
assert.match(waitHtml, /Nenhum corte histórico foi fabricado/);

// Micro-oferta distingue vagas === 0 de 1-2 bolsas e retorna null para null/undefined
assert.equal(formatProuniMicroBadge(null), null);
assert.equal(formatProuniMicroBadge(undefined), null);
assert.equal(formatProuniMicroBadge(0)?.label, "Sem vagas na última edição");
assert.equal(formatProuniMicroBadge(1)?.label, "Micro-oferta: 1 bolsa");
assert.equal(formatProuniMicroBadge(2)?.label, "Micro-oferta: 2 bolsas");
assert.equal(formatProuniMicroBadge(3), null);

// SEC-B1: rejeita '../' e uf divergente antes de montar URL do shard
assert.throws(
  () => validateProuniManifestEntry("DF", { uf: "DF", filename: "../evil.json.gz" }),
  /inseguro/,
);
assert.throws(
  () => validateProuniManifestEntry("DF", { uf: "SP", filename: "prouni-SP.json.gz" }),
  /divergente/,
);
assert.equal(
  validateProuniManifestEntry("DF", { uf: "DF", filename: "prouni-DF.json.gz" }),
  "prouni-DF.json.gz",
);

// COR-B2: vírgula decimal PT-BR ('780,5') e desempate oficial por Redação
const fakeEls = new Map();
const origDoc = globalThis.document;
globalThis.document = {
  getElementById: (id) => {
    if (!fakeEls.has(id)) {
      const listeners = {};
      fakeEls.set(id, {
        value: "",
        dataset: {},
        addEventListener: (ev, fn) => {
          (listeners[ev] ||= []).push(fn);
        },
        _dispatch: (ev) => (listeners[ev] || []).forEach((fn) => fn()),
      });
    }
    return fakeEls.get(id);
  },
};
const fakeApp = {
  enemEditions: [
    {
      ano: 2025,
      linguagens: "600",
      humanas: "600",
      natureza: "600",
      matematica: "600",
      redacao: "850",
      treineiro: false,
    },
    {
      ano: 2026,
      linguagens: "650",
      humanas: "650",
      natureza: "650",
      matematica: "650",
      redacao: "650",
      treineiro: false,
    },
  ],
};
const tieInfo = applySisuScoresToProuniForm(fakeApp);
assert.equal(tieInfo.bestYear, 2025);
assert.equal(tieInfo.media, "650.00");
assert.equal(fakeApp._prouniEnemEditions.length, 2);

const ptApp = {
  enemEditions: [
    {
      ano: 2026,
      linguagens: "600,5",
      humanas: "600,0",
      natureza: "600,0",
      matematica: "600,0",
      redacao: "780,5",
      treineiro: false,
    },
  ],
};
const ptInfo = applySisuScoresToProuniForm(ptApp);
assert.equal(ptInfo.count, 1);
assert.equal(ptInfo.bestYear, 2026);
assert.equal(ptInfo.media, "636.20");

// COR-B1: edição manual limpa _prouniEnemEditions
bindProuniOfertasUi(ptApp);
fakeEls.get("prouni-nota-enem")._dispatch("input");
assert.equal(ptApp._prouniEnemEditions, null);
globalThis.document = origDoc;

// Escaping XSS + Sem corte (nunca 0) + FIES 50% + Pé-de-Meia + 1º/2º sem separados
const sample = {
  co_ies: 999001,
  co_curso: 999101,
  ies_sigla: "EX<script>",
  ies_nome: "IES \"Teste\"",
  curso: "Pedagogia",
  campus: "Campus A",
  municipio: "Brasília",
  uf: "DF",
  grau: "Licenciatura",
  turno: "Matutino",
  modalidade_ensino: "Presencial",
  tipo_bolsa: "parcial_50",
  vagas_ult_edicao: 0,
  oferta_micro: true,
  n_semestres_ofertados: 2,
  n_semestres_com_corte: 1,
  cortes_por_edicao: { "2026-1": null, "2026-2": "658.40" },
  corte_min: "658.40",
  corte_mediana: "658.40",
  corte_max: "658.40",
  situacao_referencia: "na_faixa_historica",
  qualidade_emec: { status_qualidade: "sem_conceito", enamed: true, alerta_regularidade: null },
  pe_de_meia_licenciaturas: { elegivel_por_nota_e_grau: true },
};
// COR-B3: campi distintos não colidem em prouniOfferKey
assert.notEqual(
  prouniOfferKey(sample),
  prouniOfferKey({ ...sample, campus: "Campus B" }),
);
const card = renderProuniOfertaCardHtml(sample, { opt1Key: prouniOfferKey(sample) });
assert.ok(!card.includes("<script>"));
assert.ok(card.includes("&lt;script&gt;"));
assert.ok(card.includes("Sem vagas na última edição"));
assert.ok(card.includes("2026-1: Sem corte"));
assert.ok(card.includes("2026-2: 658.40"));
assert.ok(card.includes("e-MEC: Sem Conceito (SC)"));
assert.ok(card.includes("Enamed"));
assert.ok(card.includes("Pé-de-Meia Licenciaturas (Presencial)"));
assert.ok(card.includes("Simular 50% restante no FIES"));
assert.ok(card.includes('aria-pressed="true"'));

// Comparador inclui alerta da Lista de Espera da 1ª opção
const comp = renderProuniComparadorHtml(sample, null);
assert.match(comp, /Lista de Espera da 1ª opção/);
console.log("UI_PROUNI_OK");
"""
    proc = subprocess.run(
        [node, "--input-type=module", "-e", script],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
    assert proc.stdout.strip() == "UI_PROUNI_OK"


def test_wbs_20_4_3_prouni_pages_build_faq_and_workflows(tmp_path: Path) -> None:
    import hashlib

    from scripts.build_web_pages import build_site, stage_web_data

    # .gitignore e workflows CI/Pages
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "web/data/prouni-manifest.json" in gitignore

    ci_yml = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    pages_yml = (ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert "--require-sw-bypass /data/prouni/" in ci_yml
    assert "--require-sw-bypass /data/prouni/" in pages_yml
    assert "data-prouni-" in pages_yml
    assert "--prouni-dir /tmp/prouni_shards" in pages_yml

    # Stage + build_site com fixture DF sintética em --prouni-dir
    stage_web_data(root=ROOT)
    fix_dir = ROOT / "tests" / "fixtures"
    prouni_in = tmp_path / "prouni_in"
    prouni_in.mkdir()
    shard_src = fix_dir / "prouni_DF_sample.json.gz"
    (prouni_in / "prouni_DF_sample.json.gz").write_bytes(shard_src.read_bytes())
    (prouni_in / "prouni-manifest.json").write_bytes(
        (fix_dir / "prouni_manifest_sample.json").read_bytes()
    )

    site_out = tmp_path / "_site"
    count, errors = build_site(
        WEB_DIR,
        site_out,
        prouni_dir=prouni_in,
        prouni_allow_partial_ufs=True,
    )
    assert errors == []
    assert count == 28

    copied_shard = site_out / "data" / "prouni" / "prouni_DF_sample.json.gz"
    assert copied_shard.is_file()
    assert (
        hashlib.sha256(copied_shard.read_bytes()).hexdigest()
        == hashlib.sha256(shard_src.read_bytes()).hexdigest()
    )
    copied_man = json.loads(
        (site_out / "data" / "prouni-manifest.json").read_text(encoding="utf-8")
    )
    assert copied_man["total_ufs"] == 1
    assert copied_man["total_ofertas"] == 7

    # FAQ/JSON-LD da rota /prouni/
    prouni_html = (site_out / "prouni" / "index.html").read_text(encoding="utf-8")
    assert "Decreto nº 12.917/2026" in prouni_html
    assert "Lei nº 14.350/2022" in prouni_html
    assert "cortes históricos" in prouni_html
    assert "Pé-de-Meia Licenciaturas" in prouni_html
    assert "apenas para cursos presenciais" in prouni_html


def test_wbs_20_5_2_prouni_lai_ui_badges_and_cascade() -> None:
    import shutil

    html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    assert 'id="prouni-ofertas-cota"' in html
    assert 'value="PPI"' in html
    assert 'value="PCD"' in html

    node = shutil.which("node")
    assert node is not None
    script = r"""
import assert from "node:assert/strict";
import { renderProuniOfertaCardHtml } from "./web/js/app/ui-acesso-superior.js";

const laiCard = renderProuniOfertaCardHtml({
  co_ies: 999001,
  co_curso: 999101,
  ies_sigla: "CUEDF",
  ies_nome: "Centro <script>x</script>",
  curso: "Direito",
  campus: "Campus Asa Norte",
  municipio: "Brasília",
  uf: "DF",
  grau: "Bacharelado",
  turno: "Noturno",
  modalidade_ensino: "Presencial",
  tipo_bolsa: "integral_100",
  vagas_ult_edicao: 6,
  n_semestres_ofertados: 3,
  n_semestres_com_corte: 3,
  cortes_por_edicao: { "2026-1": "675.00", "2026-2": "682.10" },
  cortes_chamada_2_por_edicao: { "2026-1": "661.40", "2026-2": "664.00" },
  cortes_lista_espera_por_edicao: { "2026-1": null, "2026-2": "652.80" },
  corte_min: "670.50",
  corte_mediana: "675.00",
  corte_max: "682.10",
  situacao_referencia: "abaixo_faixa_historica",
  taxa_ocupacao_ult_edicao_pct: "66.67",
  risco_nao_formacao_turma: false,
  processo_seletivo_proprio: true,
  comparativo_cascata: {
    via_ac_situacao: "abaixo_faixa_historica",
    via_ac_mediana: "675.00",
    via_cota: "PPI",
    via_cota_situacao: "acima_faixa_historica",
    via_cota_mediana: "628.75",
    via_mais_acessivel: "PPI",
  },
  qualidade_emec: { status_qualidade: "excelencia", enamed: false, alerta_regularidade: null },
  pe_de_meia_licenciaturas: null,
});
assert.ok(!laiCard.includes("<script>"));
assert.ok(laiCard.includes("Processo seletivo próprio"));
assert.ok(laiCard.includes("Ocupação: 66.67%"));
assert.ok(laiCard.includes("2ª chamada (AC):"));
assert.ok(laiCard.includes("Lista de Espera (AC):"));
assert.ok(laiCard.includes("2026-1: Sem corte"));
assert.ok(laiCard.includes("Cascata AC → PPI"));

const riskCard = renderProuniOfertaCardHtml({
  co_ies: 999002,
  co_curso: 999201,
  ies_sigla: "FEDF",
  ies_nome: "Faculdade DF",
  curso: "Física",
  campus: "Unidade Sul",
  municipio: "Brasília",
  uf: "DF",
  grau: "Licenciatura",
  turno: "Noturno",
  modalidade_ensino: "Presencial",
  tipo_bolsa: "parcial_50",
  vagas_ult_edicao: 2,
  n_semestres_ofertados: 1,
  n_semestres_com_corte: 0,
  cortes_por_edicao: { "2026-2": null },
  cortes_chamada_2_por_edicao: {},
  cortes_lista_espera_por_edicao: {},
  corte_min: null,
  corte_mediana: null,
  corte_max: null,
  situacao_referencia: "sem_corte_historico",
  taxa_ocupacao_ult_edicao_pct: "0.00",
  risco_nao_formacao_turma: true,
  processo_seletivo_proprio: false,
  comparativo_cascata: null,
  qualidade_emec: null,
  pe_de_meia_licenciaturas: null,
});
assert.ok(riskCard.includes("Risco: 0 bolsas ocupadas"));
assert.ok(laiCard.includes("2ª chamada (AC):"));
assert.ok(laiCard.includes("Lista de Espera (AC):"));

const eadCard = renderProuniOfertaCardHtml({
  co_ies: 888002,
  co_curso: 888201,
  ies_sigla: "CUEAD",
  ies_nome: "Centro EaD",
  curso: "Psicologia",
  campus: "Polos EaD (SP)",
  municipio: "São Paulo",
  uf: "SP",
  grau: "Bacharelado",
  turno: "Curso a distância",
  modalidade_ensino: "EaD",
  tipo_bolsa: "integral_100",
  vagas_ult_edicao: 600,
  n_semestres_ofertados: 1,
  n_semestres_com_corte: 1,
  cortes_por_edicao: { "2026-2": "590.00" },
  cortes_chamada_2_por_edicao: {},
  cortes_lista_espera_por_edicao: {},
  corte_min: "590.00",
  corte_mediana: "590.00",
  corte_max: "590.00",
  situacao_referencia: "acima_faixa_historica",
  n_polos_ead: 300,
  nota_qualidade_ead: "Conceitos CPC e ENADE do curso-matriz (CO_CURSO).",
  alerta_marco_ead_2025: "Aviso regulatório (Decreto nº 12.456/2025).",
  qualidade_emec: null,
  pe_de_meia_licenciaturas: null,
});
assert.ok(eadCard.includes("300 polos EaD"));
assert.ok(eadCard.includes("CO_CURSO"));
assert.ok(eadCard.includes("12.456/2025"));
console.log("UI_LAI_OK");
"""
    proc = subprocess.run(
        [node, "--input-type=module", "-e", script], cwd=ROOT, text=True, capture_output=True
    )
    assert proc.returncode == 0, f"STDERR:\n{proc.stderr}\nSTDOUT:\n{proc.stdout}"
    assert proc.stdout.strip() == "UI_LAI_OK"
