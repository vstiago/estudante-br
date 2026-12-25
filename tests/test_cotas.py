"""Testes do motor da Nova Lei de Cotas (Lei nº 14.723/2023)."""

from __future__ import annotations

from decimal import Decimal

from estudante_br.sisu.cotas import CotasInput, classificar_cotas_sisu


def test_cotas_exact_1_sm_boundary_and_cascade_order() -> None:
    # Exatamente 1 SM per capita em 2026-12 (3 * 1621 = 4863.00)
    res_in = classificar_cotas_sisu(
        CotasInput(
            escola_publica_integral=True,
            renda_familiar_bruta_mensal=Decimal("4863.00"),
            pessoas_familia=3,
            autodeclarado_ppi="pardo",
            possui_cadunico_atualizado=True,
        )
    )
    assert res_in.atende_baixa_renda is True
    assert res_in.renda_per_capita == Decimal("1621.00")
    assert res_in.modalidades_elegiveis_em_cascata == ["AC", "LI_EP", "LI_PPI", "LB_EP", "LB_PPI"]
    assert res_in.modalidade_mais_especifica == "LB_PPI"
    assert res_in.ordem_remanejamento_sugerida == [
        "LB_Q",
        "LB_PCD",
        "LB_EP",
        "LI_PPI",
        "LI_Q",
        "LI_PCD",
        "LI_EP",
        "AC",
    ]
    assert any("CadÚnico" in g.categoria for g in res_in.checklist_documental)
    assert any("Heteroidentificação" in g.categoria for g in res_in.checklist_documental)

    # 1 centavo acima de 1 SM cai para LI_*
    res_out = classificar_cotas_sisu(
        CotasInput(
            escola_publica_integral=True,
            renda_familiar_bruta_mensal=Decimal("1621.01"),
            pessoas_familia=1,
            autodeclarado_ppi="pardo",
        )
    )
    assert res_out.atende_baixa_renda is False
    assert res_out.modalidades_elegiveis_em_cascata == ["AC", "LI_EP", "LI_PPI"]
    assert res_out.modalidade_mais_especifica == "LI_PPI"


def test_cotas_private_school_disqualifies() -> None:
    res = classificar_cotas_sisu(
        CotasInput(
            escola_publica_integral=True,
            cursou_escola_privada=True,
            renda_familiar_bruta_mensal=Decimal("800.00"),
            pessoas_familia=2,
            autodeclarado_ppi="preto",
            pcd=True,
        )
    )
    assert res.atende_criterio_escola is False
    assert res.modalidades_elegiveis_em_cascata == ["AC"]
    assert res.modalidade_mais_especifica == "AC"
    assert res.checklist_documental == []
    assert any("privada" in a.lower() for a in res.alertas)


def test_cotas_escola_campo_e_encceja() -> None:
    res_campo = classificar_cotas_sisu(
        CotasInput(
            escola_publica_integral=False,
            escola_comunitaria_campo_conveniada=True,
            renda_familiar_bruta_mensal=Decimal("1000.00"),
            pessoas_familia=2,
            quilombola=True,
            mora_em_republica_ou_pensao=True,
        )
    )
    assert res_campo.atende_criterio_escola is True
    assert res_campo.modalidades_elegiveis_em_cascata == ["AC", "LI_EP", "LI_Q", "LB_EP", "LB_Q"]
    assert res_campo.modalidade_mais_especifica == "LB_Q"
    categorias = [g.categoria for g in res_campo.checklist_documental]
    assert any("Campo" in c for c in categorias)
    assert any("Quilombola" in c for c in categorias)
    assert any("República" in c for c in categorias)

    res_encceja_menor = classificar_cotas_sisu(
        CotasInput(
            escola_publica_integral=False,
            certificacao_encceja_enem=True,
            idade=17,
            renda_familiar_bruta_mensal=Decimal("1000.00"),
            pessoas_familia=2,
        )
    )
    assert res_encceja_menor.atende_criterio_escola is False
    assert any("18 anos" in a for a in res_encceja_menor.alertas)

    res_encceja_18 = classificar_cotas_sisu(
        CotasInput(
            escola_publica_integral=False,
            certificacao_encceja_enem=True,
            idade=18,
            renda_familiar_bruta_mensal=Decimal("1000.00"),
            pessoas_familia=2,
            autodeclarado_ppi="indigena",
        )
    )
    assert res_encceja_18.atende_criterio_escola is True
    assert res_encceja_18.modalidade_mais_especifica == "LB_PPI"
    assert any("Indígena" in g.categoria for g in res_encceja_18.checklist_documental)


def test_cotas_2027_provisional_threshold() -> None:
    # R$ 1.700,00 per capita: fora em 2026-12 (1.621), dentro em 2027-01 (1.743, Dec. 13.219/2026)
    res_26 = classificar_cotas_sisu(
        CotasInput(
            escola_publica_integral=True,
            renda_familiar_bruta_mensal=Decimal("1700.00"),
            pessoas_familia=1,
            pcd=True,
            competencia="2026-12",
        )
    )
    assert res_26.atende_baixa_renda is False
    assert res_26.modalidade_mais_especifica == "LI_PCD"

    res_27 = classificar_cotas_sisu(
        CotasInput(
            escola_publica_integral=True,
            renda_familiar_bruta_mensal=Decimal("1700.00"),
            pessoas_familia=1,
            pcd=True,
            competencia="2027-01",
        )
    )
    assert res_27.parametros_provisorios is False
    assert res_27.atende_baixa_renda is True
    assert res_27.modalidade_mais_especifica == "LB_PCD"
