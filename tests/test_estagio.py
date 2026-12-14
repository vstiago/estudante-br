"""Testes da calculadora da Lei do Estágio (Lei nº 11.788/2008)."""

from __future__ import annotations

from decimal import Decimal

from estudante_br.direitos.estagio import EstagioInput, calcular_direitos_estagio


def test_estagio_nao_obrigatorio_regular_e_recesso() -> None:
    res = calcular_direitos_estagio(
        EstagioInput(
            modalidade="nao_obrigatorio",
            nivel_ensino="medio_tecnico_superior",
            horas_dia=Decimal("6"),
            horas_semana=Decimal("30"),
            meses_contrato=6,
            bolsa_mensal=Decimal("1500.00"),
            auxilio_transporte_mensal=Decimal("220.00"),
        )
    )
    assert res.jornada_conforme is True
    assert res.limite_horas_dia == 6
    assert res.limite_horas_semana == 30
    assert res.horas_dia_periodo_provas == Decimal("3.00")
    assert res.duracao_conforme is True
    assert res.bolsa_e_transporte_obrigatorios is True
    assert res.bolsa_e_transporte_conformes is True
    assert res.dias_recesso_total_acumulado == 15
    assert res.dias_recesso_ciclo_atual == 15
    assert res.valor_recesso_estimado == Decimal("750.00")
    assert res.possui_adicional_um_terco is False
    assert res.sinais_fraude_clt == []
    assert res.risco_vinculo_clt == "baixo"


def test_estagio_pcd_isento_limite_2_anos_e_niveis() -> None:
    res_pcd = calcular_direitos_estagio(
        EstagioInput(
            modalidade="obrigatorio",
            nivel_ensino="especial_ou_eja_ef",
            horas_dia=Decimal("4"),
            horas_semana=Decimal("20"),
            meses_contrato=30,
            pcd=True,
        )
    )
    assert res_pcd.jornada_conforme is True
    assert res_pcd.limite_horas_dia == 4
    assert res_pcd.duracao_conforme is True
    assert res_pcd.bolsa_e_transporte_obrigatorios is False
    assert res_pcd.bolsa_e_transporte_conformes is True
    assert res_pcd.dias_recesso_total_acumulado == 75
    assert res_pcd.dias_recesso_ciclo_atual == 15

    res_alt = calcular_direitos_estagio(
        EstagioInput(
            modalidade="obrigatorio",
            nivel_ensino="alternancia_ppc_sem_aulas",
            horas_dia=Decimal("8"),
            horas_semana=Decimal("40"),
            meses_contrato=12,
        )
    )
    assert res_alt.jornada_conforme is True
    assert res_alt.limite_horas_semana == 40


def test_estagio_detector_8_sinais_fraude_clt() -> None:
    res = calcular_direitos_estagio(
        EstagioInput(
            modalidade="nao_obrigatorio",
            horas_dia=Decimal("8"),
            horas_semana=Decimal("44"),
            meses_contrato=30,
            pcd=False,
            bolsa_mensal=Decimal("0"),
            auxilio_transporte_mensal=Decimal("0"),
            possui_matricula_ativa=False,
            possui_tce_assinado_3_partes=False,
            atividades_compativeis_com_curso=False,
            possui_supervisor_na_area=True,
            estagiarios_por_supervisor=15,
            relatorio_semestral_enviado=False,
            possui_seguro_acidentes=False,
            agente_cobrou_taxa_estudante=True,
        )
    )
    assert res.jornada_conforme is False
    assert res.duracao_conforme is False
    assert res.bolsa_e_transporte_conformes is False
    assert len(res.sinais_fraude_clt) == 8
    assert res.risco_vinculo_clt == "alto"
    assert any("2 anos" in a for a in res.alertas)
