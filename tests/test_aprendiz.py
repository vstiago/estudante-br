"""Testes da calculadora Jovem Aprendiz (CLT arts. 428-433, FGTS 2% e BPC/PBF)."""

from __future__ import annotations

from decimal import Decimal

from estudante_br.direitos.aprendiz import AprendizInput, calcular_direitos_aprendiz


def test_aprendiz_padrao_menor_18_fgts_2pct_e_ferias() -> None:
    res = calcular_direitos_aprendiz(
        AprendizInput(
            idade=17,
            concluiu_ensino_fundamental=False,
            horas_dia=Decimal("6"),
            horas_semana=Decimal("30"),
            meses_contrato=18,
            familia_recebe_bolsa_familia=True,
        )
    )
    assert res.elegivel is True
    assert res.limite_horas_dia == 6
    assert res.jornada_conforme is True
    assert res.duracao_conforme is True
    assert res.salario_hora_minimo == Decimal("7.37")
    assert res.salario_mensal_piso_estimado == Decimal("1105.50")
    assert res.salario_conforme is True
    assert res.fgts_aliquota == Decimal("0.02")
    assert res.fgts_mensal_estimado == Decimal("22.11")
    assert res.fgts_total_contrato_estimado == Decimal("397.98")
    assert res.ferias_coincidentes_escolares_obrigatorio is True
    assert "Regra de Proteção" in res.impacto_bolsa_familia
    assert "PL nº 3.175/2026" in res.impacto_bolsa_familia


def test_aprendiz_pcd_sem_limite_idade_e_duracao_e_bpc() -> None:
    res = calcular_direitos_aprendiz(
        AprendizInput(
            idade=29,
            pcd=True,
            concluiu_ensino_fundamental=True,
            horas_dia=Decimal("8"),
            horas_semana=Decimal("40"),
            salario_hora_informado=Decimal("8.00"),
            meses_contrato=36,
            familia_recebe_bpc=True,
        )
    )
    assert res.elegivel is True
    assert res.limite_horas_dia == 8
    assert res.jornada_conforme is True
    assert res.duracao_conforme is True
    assert res.ferias_coincidentes_escolares_obrigatorio is False
    assert "NÃO entra" in res.impacto_bpc
    assert "2 anos" in res.impacto_bpc


def test_aprendiz_inelegivel_e_salario_abaixo_piso() -> None:
    res = calcular_direitos_aprendiz(
        AprendizInput(
            idade=25,
            pcd=False,
            concluiu_ensino_fundamental=False,
            horas_dia=Decimal("8"),
            horas_semana=Decimal("30"),
            salario_hora_informado=Decimal("6.50"),
            meses_contrato=30,
        )
    )
    assert res.elegivel is False
    assert len(res.motivos_inelegibilidade) == 2
    assert res.jornada_conforme is False
    assert res.duracao_conforme is False
    assert res.salario_conforme is False


def test_aprendiz_2027_valor_hora_decreto_13219() -> None:
    res = calcular_direitos_aprendiz(
        AprendizInput(
            idade=17,
            concluiu_ensino_fundamental=False,
            horas_dia=Decimal("6"),
            horas_semana=Decimal("30"),
            meses_contrato=12,
            competencia="2027-01",
        )
    )
    assert res.parametros_provisorios is False
    assert res.salario_hora_minimo == Decimal("8.30")
    assert res.salario_mensal_piso_estimado == Decimal("1245.00")
    assert res.fgts_mensal_estimado == Decimal("24.90")
