"""Testes do Simulador Financeiro FIES / FIES Social (Res. CG-Fies 63/2025)."""

from __future__ import annotations

from decimal import Decimal

from estudante_br.acesso.fies_simulador import FiesSimulacaoInput, simular_fies_financeiro


def test_fies_social_medicina_acima_do_teto() -> None:
    # Mensalidade R$ 14.000 -> R$ 84.000/sem (> teto R$ 78.000/sem da Res. 63/2025)
    res = simular_fies_financeiro(
        FiesSimulacaoInput(
            mensalidade_integral=Decimal("14000.00"),
            semestres=12,
            medicina=True,
            renda_familiar_bruta_mensal=Decimal("1621.00"),
            pessoas_familia=2,  # R$ 810,50 per capita = exatamente 0,5 SM
            cadunico_ativo=True,
            nota_media_enem=Decimal("710"),
            nota_redacao_enem=Decimal("880"),
            ano_enem=2025,
            renda_esperada_pos_formatura=Decimal("12000.00"),
        )
    )
    assert res.elegivel is True
    assert res.modalidade == "fies_social"
    assert res.dispensa_comprovacao_renda_cpsa is True
    assert res.dispensa_fiador_fg_fies is True
    assert res.teto_semestral_compromisso_fies == Decimal("78000.00")
    assert res.valor_semestral_curso == Decimal("84000.00")
    assert res.excedente_semestral_acima_teto == Decimal("6000.00")
    assert res.alerta_excedente_proibido_res_63 is True
    assert res.percentual_financiado == Decimal("1.00")
    assert res.valor_financiado_semestral == Decimal("78000.00")
    assert res.saldo_devedor_total_real == Decimal("936000.00")
    assert res.parcela_pos_formatura_teto_13pct == Decimal("1560.00")
    assert res.meses_estimados_quitacao_sem_ipca == 600


def test_fies_regular_combo_prouni_50() -> None:
    # Mensalidade R$ 3.000 -> ProUni 50% reduz base p/ R$ 1.500 (R$ 9.000/sem <= teto R$ 42.983,70)
    res = simular_fies_financeiro(
        FiesSimulacaoInput(
            mensalidade_integral=Decimal("3000.00"),
            semestres=8,
            medicina=False,
            renda_familiar_bruta_mensal=Decimal("6000.00"),
            pessoas_familia=2,  # R$ 3.000 per capita <= 3 SM (4.863) e > 1,5 SM (2.431,50)
            cadunico_ativo=False,
            prouni_parcial_50=True,
            renda_esperada_pos_formatura=Decimal("5000.00"),
        )
    )
    assert res.elegivel is True
    assert res.modalidade == "fies_regular"
    assert res.dispensa_comprovacao_renda_cpsa is False
    assert res.dispensa_fiador_fg_fies is False
    assert res.mensalidade_base_apos_prouni == Decimal("1500.00")
    assert res.valor_semestral_curso == Decimal("9000.00")
    assert res.alerta_excedente_proibido_res_63 is False
    assert res.valor_financiado_semestral == Decimal("9000.00")
    assert res.coparticipacao_mensal_estimada == Decimal("0.00")
    assert res.saldo_devedor_total_real == Decimal("72000.00")
    assert res.parcela_pos_formatura_teto_13pct == Decimal("650.00")
    assert len(res.cross_links) == 1


def test_fies_inelegivel_enem_e_renda() -> None:
    res = simular_fies_financeiro(
        FiesSimulacaoInput(
            mensalidade_integral=Decimal("8000.00"),
            semestres=8,
            medicina=False,
            renda_familiar_bruta_mensal=Decimal("10000.00"),
            pessoas_familia=2,  # R$ 5.000 > R$ 4.863
            nota_media_enem=Decimal("440"),
            nota_redacao_enem=Decimal("0"),
            ano_enem=2009,
        )
    )
    assert res.elegivel is False
    assert res.modalidade == "inelegivel"
    assert len(res.motivos_inelegibilidade) == 4
    assert res.alerta_excedente_proibido_res_63 is True
    assert res.saldo_devedor_total_real == Decimal("0.00")


def test_fies_sem_cadunico_com_renda_social_recebe_dica() -> None:
    res = simular_fies_financeiro(
        FiesSimulacaoInput(
            mensalidade_integral=Decimal("1000.00"),
            renda_familiar_bruta_mensal=Decimal("1000.00"),
            pessoas_familia=2,  # 500 per capita <= 0,5 SM, mas total < 1 SM e sem CadÚnico
            cadunico_ativo=False,
        )
    )
    assert res.elegivel is False
    assert any("CadÚnico" in a for a in res.alertas)
