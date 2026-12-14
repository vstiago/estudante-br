"""Testes de Meia-Entrada Estudantil (Lei nº 12.933/2013), ID Jovem e Passe Livre."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from estudante_br.direitos.meia_entrada import (
    MeiaEntradaInput,
    consultar_meia_entrada_e_passe_livre,
)


def test_meia_entrada_graduacao_ead_e_passe_livre_df() -> None:
    res = consultar_meia_entrada_e_passe_livre(
        MeiaEntradaInput(
            nivel_ensino="graduacao",
            modalidade_ensino="ead",
            matricula_ativa=True,
            idade=21,
            uf="df",
            data_referencia=date(2026, 12, 14),
        )
    )
    assert res.direito_meia_entrada_estudante is True
    assert res.direito_meia_entrada_id_jovem is False
    assert res.elegivel_meia_entrada_geral is True
    assert res.cota_ingressos_percentual == Decimal("0.40")
    assert res.validade_cie_dne == date(2027, 3, 31)
    assert res.passe_livre_local is not None
    assert res.passe_livre_local.uf == "DF"
    assert any("EaD" in a for a in res.alertas)


def test_meia_entrada_curso_livre_nao_da_cie_mas_id_jovem_garante() -> None:
    res = consultar_meia_entrada_e_passe_livre(
        MeiaEntradaInput(
            nivel_ensino="curso_livre_ou_idiomas",
            modalidade_ensino="presencial",
            matricula_ativa=True,
            idade=22,
            cadunico_ativo=True,
            renda_familiar_total_mensal=Decimal("3242.00"),  # exato 2 SM em 2026-12
            uf="SP",
        )
    )
    assert res.direito_meia_entrada_estudante is False
    assert res.validade_cie_dne is None
    assert res.direito_meia_entrada_id_jovem is True
    assert res.direito_transporte_interestadual_id_jovem is True
    assert res.elegivel_meia_entrada_geral is True
    assert res.passe_livre_local is not None
    assert res.passe_livre_local.uf == "SP"
    assert any("NÃO dão direito" in a for a in res.alertas)


def test_meia_entrada_pcd_e_uf_nao_listada() -> None:
    res = consultar_meia_entrada_e_passe_livre(
        MeiaEntradaInput(
            nivel_ensino="pre_vestibular_isolado",
            matricula_ativa=True,
            idade=35,
            pcd=True,
            uf="MT",
        )
    )
    assert res.direito_meia_entrada_estudante is False
    assert res.direito_meia_entrada_pcd is True
    assert res.elegivel_meia_entrada_geral is True
    assert res.passe_livre_local is None
    assert "federal" in res.nota_passe_livre_competencia_local.lower()
    assert any("MT" in a for a in res.alertas)
