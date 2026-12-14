"""Testes de PNAES (Lei nº 14.914/2024) e matriz de acúmulo de bolsas."""

from __future__ import annotations

from decimal import Decimal

from estudante_br.direitos.pnaes_bolsas import (
    PnaesBolsasInput,
    verificar_pnaes_e_acumulo_bolsas,
)


def test_pnaes_pbp_geral_e_pibic_com_estagio() -> None:
    res = verificar_pnaes_e_acumulo_bolsas(
        PnaesBolsasInput(
            renda_familiar_bruta_mensal=Decimal("1500.00"),
            pessoas_familia=2,  # 750 <= 0.5 SM (810.50)
            instituicao_federal=True,
            curso_carga_minima_5h_ou_ept=True,
            bolsas_e_vinculos=["pbp", "pibic", "estagio"],
            valor_outros_auxilios_permanencia_mensal=Decimal("400.00"),
            familia_recebe_bolsa_familia=True,
        )
    )
    assert res.faixa_prioridade_pae == "prioridade_maxima"
    assert res.elegivel_pbp is True
    assert res.valor_pbp_mensal == Decimal("700.00")
    assert res.total_auxilios_permanencia_estimado == Decimal("1100.00")
    assert res.excede_teto_1_5_sm is False
    assert res.acumulo_valido is True
    statuses = {tuple(a.itens): a.status for a in res.analise_acumulo}
    assert statuses[("pbp", "pibic")] == "permitido"
    assert statuses[("pibic", "estagio")] == "permitido_com_condicao"
    assert any("Regra de Proteção" in x for x in res.alertas_cadunico_pbf_bpc)


def test_pbp_indigena_quilombola_isento_renda_carga_e_teto() -> None:
    res = verificar_pnaes_e_acumulo_bolsas(
        PnaesBolsasInput(
            renda_familiar_bruta_mensal=Decimal("5000.00"),
            pessoas_familia=2,
            instituicao_federal=True,
            indigena_ou_quilombola=True,
            curso_carga_minima_5h_ou_ept=False,
            bolsas_e_vinculos=["pbp", "pibid", "clt_geral"],
            valor_outros_auxilios_permanencia_mensal=Decimal("1500.00"),
        )
    )
    assert res.faixa_prioridade_pae == "prioridade"
    assert res.elegivel_pbp is True
    assert res.valor_pbp_mensal == Decimal("1400.00")
    assert res.pbp_isento_teto_1_5_sm is True
    assert res.excede_teto_1_5_sm is False
    assert res.acumulo_valido is True


def test_conflitos_e_normas_especificas() -> None:
    # PIBIC + CLT proibido; PIBID + CLT na IES proibido; Residência Pedagógica encerrada;
    # Pé-de-Meia Licenciaturas EaD proibido; teto 1,5 SM excedido
    res = verificar_pnaes_e_acumulo_bolsas(
        PnaesBolsasInput(
            renda_familiar_bruta_mensal=Decimal("1600.00"),
            pessoas_familia=1,
            instituicao_federal=True,
            curso_carga_minima_5h_ou_ept=True,
            modalidade_curso="ead",
            bolsas_e_vinculos=[
                "pbp",
                "pibic",
                "pibid",
                "clt_ies_ou_escola_parceira",
                "residencia_pedagogica",
                "pe_de_meia_licenciaturas",
            ],
            valor_outros_auxilios_permanencia_mensal=Decimal("2000.00"),
        )
    )
    assert res.excede_teto_1_5_sm is True
    assert res.acumulo_valido is False
    statuses = {tuple(a.itens): a.status for a in res.analise_acumulo}
    assert statuses[("residencia_pedagogica",)] == "programa_encerrado"
    assert statuses[("pe_de_meia_licenciaturas",)] == "proibido"
    assert statuses[("pibic",)] == "permitido_com_condicao"
    assert statuses[("pibic", "pibid")] == "proibido"
    assert statuses[("pibid", "clt_ies_ou_escola_parceira")] == "proibido"


def test_pcd_prioridade_independente_renda_e_capes_pos() -> None:
    res = verificar_pnaes_e_acumulo_bolsas(
        PnaesBolsasInput(
            renda_familiar_bruta_mensal=Decimal("9000.00"),
            pessoas_familia=2,
            instituicao_federal=True,
            pcd=True,
            bolsas_e_vinculos=["capes_pos", "clt_geral"],
        )
    )
    assert res.faixa_prioridade_pae == "prioridade"
    assert res.elegivel_pbp is False
    assert res.acumulo_valido is True
    assert res.analise_acumulo[0].status == "permitido_com_condicao"
