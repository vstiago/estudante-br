"""Testes determinísticos do motor Multi-ENEM SISU 2027 e do catálogo compacto."""

from __future__ import annotations

import time
from decimal import Decimal

import pytest
from pydantic import ValidationError

from estudante_br.sisu.cotas import CotasInput
from estudante_br.sisu.engine import (
    NotasEnemEdicao,
    SisuSimulacaoInput,
    simular_sisu_com_catalogo,
    simular_sisu_multi_enem,
)


def _sample_catalog() -> dict[str, object]:
    """Catálogo sintético compacto cobrindo pesos, mínimos, cotas, bônus e licenciatura."""
    return {
        "schema_version": "1.0",
        "generated_at": "2026-12-14T00:00:00Z",
        "edicoes_oferta": [2025],
        "edicoes_corte": [2024, 2025],
        "fonte": "Fixture Unitário",
        "tables": {
            "cursos": ["Engenharia de Computação", "Pedagogia", "Medicina"],
            "ies_sigla": ["USP", "UFBA"],
            "ies_nome": ["Universidade de São Paulo", "Universidade Federal da Bahia"],
            "campi": ["Campus Butantã", "Campus Ondina"],
            "municipios": ["São Paulo", "Salvador"],
            "ufs": ["SP", "BA"],
            "graus": ["Bacharelado", "Licenciatura"],
            "turnos": ["Integral", "Noturno"],
            "mod_codigos": ["AC", "LI_EP", "LB_EP", "LB_PP", "LB_I", "B"],
        },
        "ofertas": [
            # 0: Engenharia USP - min MT=600, pesos [CN=2, CH=1, LC=1, MT=4, RED=2] (soma=10)
            [
                55,
                101,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                [2.0, 1.0, 1.0, 4.0, 2.0],
                [0.0, 0.0, 0.0, 600.0, 500.0, 0.0],
                0.0,
                [
                    [0, 30, 0.0, {"2024": 710.0, "2025": 720.0}],
                    [1, 10, 0.0, {"2024": 680.0, "2025": 690.0}],
                    [2, 10, 0.0, {"2024": 640.0, "2025": 650.0}],
                ],
            ],
            # 1: Pedagogia UFBA (Licenciatura Noturno), pesos iguais [1,1,1,1,1] + bônus AC 10%
            [
                578,
                202,
                1,
                1,
                1,
                1,
                1,
                1,
                1,
                [1.0, 1.0, 1.0, 1.0, 1.0],
                [400.0, 400.0, 400.0, 400.0, 450.0, 450.0],
                10.0,
                [
                    [0, 20, 10.0, {"2024": 670.0, "2025": 675.0}],
                    [2, 10, 0.0, {"2024": 590.0, "2025": 600.0}],
                    [3, 5, 0.0, {"2025": 580.0}],
                    [4, 2, 0.0, {"2025": 540.0}],
                ],
            ],
        ],
    }


def test_multi_enem_prefers_eligible_edition_over_disqualified_higher_weighted() -> None:
    # Em 2024, nota ponderada em Engenharia é maior (724.00), porém MT=580 < mínimo 600!
    # Em 2026, MT=640 >= 600, embora ponderada seja 708.00 -> deve escolher 2026.
    ed_2024 = NotasEnemEdicao(
        ano=2024,
        natureza=Decimal("800"),
        humanas=Decimal("800"),
        linguagens=Decimal("800"),
        matematica=Decimal("580"),
        redacao=Decimal("860"),
    )
    ed_2026 = NotasEnemEdicao(
        ano=2026,
        natureza=Decimal("700"),
        humanas=Decimal("700"),
        linguagens=Decimal("700"),
        matematica=Decimal("640"),
        redacao=Decimal("860"),
    )
    entrada = SisuSimulacaoInput(
        edicoes_enem=[ed_2024, ed_2026],
        curso_busca="Engenharia",
        uf="SP",
    )
    res = simular_sisu_com_catalogo(
        entrada=entrada,
        catalog=_sample_catalog(),
        catalogo_origem="teste",
        catalogo_sha256="abc",
    )
    assert res.total_ofertas_filtradas == 1
    oferta = res.ofertas[0]
    assert oferta.elegivel_minimos is True
    assert oferta.melhor_edicao_ano == 2026
    assert oferta.nota_ponderada_sem_bonus == Decimal("708.00")
    assert oferta.comparativo_por_edicao["2024"] == Decimal("724.00")
    assert oferta.comparativo_por_edicao["2026"] == Decimal("708.00")
    assert oferta.pe_de_meia_licenciaturas is None


def test_excludes_treineiro_and_zero_redacao_and_applies_tiebreaker() -> None:
    ed_treineiro = NotasEnemEdicao(
        ano=2024,
        natureza=Decimal("900"),
        humanas=Decimal("900"),
        linguagens=Decimal("900"),
        matematica=Decimal("900"),
        redacao=Decimal("980"),
        treineiro=True,
    )
    ed_zero_red = NotasEnemEdicao(
        ano=2025,
        natureza=Decimal("800"),
        humanas=Decimal("800"),
        linguagens=Decimal("800"),
        matematica=Decimal("800"),
        redacao=Decimal("0"),
    )
    ed_valida = NotasEnemEdicao(
        ano=2026,
        natureza=Decimal("650"),
        humanas=Decimal("650"),
        linguagens=Decimal("660"),
        matematica=Decimal("670"),
        redacao=Decimal("720"),
    )
    entrada = SisuSimulacaoInput(
        edicoes_enem=[ed_treineiro, ed_zero_red, ed_valida],
        curso_busca="Pedagogia",
    )
    res = simular_sisu_com_catalogo(
        entrada=entrada,
        catalog=_sample_catalog(),
        catalogo_origem="teste",
        catalogo_sha256="abc",
    )
    assert res.edicoes_validas == [2026]
    assert set(res.edicoes_descartadas.keys()) == {"2024", "2025"}
    oferta = res.ofertas[0]
    assert oferta.melhor_edicao_ano == 2026
    # Ordem oficial de desempate: Redação, Linguagens, Matemática, Natureza, Humanas
    assert oferta.criterio_desempate_ordem == [
        "redacao",
        "linguagens",
        "matematica",
        "natureza",
        "humanas",
    ]
    assert oferta.vetor_desempate_oficial == [
        Decimal("720"),
        Decimal("660"),
        Decimal("670"),
        Decimal("650"),
        Decimal("650"),
    ]
    # Média simples (650+650+660+670+720)/5 = 670.00 -> elegível ao Pé-de-Meia Licenciaturas
    assert oferta.pe_de_meia_licenciaturas is not None
    assert oferta.pe_de_meia_licenciaturas.elegivel_por_nota_e_grau is True
    assert oferta.pe_de_meia_licenciaturas.valor_mensal_total == Decimal("1050.00")


def test_tiebreaker_selects_higher_redacao_on_equal_weighted_average() -> None:
    ed_2025 = NotasEnemEdicao(
        ano=2025,
        natureza=Decimal("700"),
        humanas=Decimal("700"),
        linguagens=Decimal("700"),
        matematica=Decimal("700"),
        redacao=Decimal("600"),
    )  # média = 680.00, red=600
    ed_2026 = NotasEnemEdicao(
        ano=2026,
        natureza=Decimal("640"),
        humanas=Decimal("660"),
        linguagens=Decimal("650"),
        matematica=Decimal("650"),
        redacao=Decimal("800"),
    )  # média = 680.00, red=800 -> ganha no critério 1 de desempate
    entrada = SisuSimulacaoInput(
        edicoes_enem=[ed_2025, ed_2026],
        curso_busca="Pedagogia",
    )
    res = simular_sisu_com_catalogo(
        entrada=entrada,
        catalog=_sample_catalog(),
        catalogo_origem="teste",
        catalogo_sha256="abc",
    )
    assert res.ofertas[0].melhor_edicao_ano == 2026


def test_bonus_regional_only_on_ac_and_never_stacks_with_quotas() -> None:
    ed_2026 = NotasEnemEdicao(
        ano=2026,
        natureza=Decimal("640"),
        humanas=Decimal("640"),
        linguagens=Decimal("640"),
        matematica=Decimal("640"),
        redacao=Decimal("640"),
    )  # nota base = 640.00; AC com +10% = 704.00 > corte 675.00; LB_EP = sem bônus
    perfil = CotasInput(
        escola_publica_integral=True,
        renda_familiar_bruta_mensal=Decimal("1000"),
        pessoas_familia=2,
        autodeclarado_ppi="pardo",
    )
    entrada = SisuSimulacaoInput(
        edicoes_enem=[ed_2026],
        curso_busca="Pedagogia",
        perfil_cotas=perfil,
        aplicar_bonus_regional=True,
    )
    res = simular_sisu_com_catalogo(
        entrada=entrada,
        catalog=_sample_catalog(),
        catalogo_origem="teste",
        catalogo_sha256="abc",
    )
    oferta = res.ofertas[0]
    assert oferta.alerta_bonus_regional is not None
    assert "ADI 7486" in oferta.alerta_bonus_regional

    by_code = {m.codigo: m for m in oferta.modalidades_avaliadas}
    assert by_code["AC"].nota_com_bonus == Decimal("704.00")
    assert by_code["AC"].situacao_referencia == "acima_do_corte"
    assert by_code["LB_EP"].nota_com_bonus is None
    # Pardo em cascata casa LB_PP desdobrada na UFBA, mas não LB_I (indígena)
    assert "LB_PP" in by_code
    assert "LB_I" not in by_code


def test_somente_elegiveis_filters_below_minimum_and_zero_pii_rejects_cpf() -> None:
    ed_fraca = NotasEnemEdicao(
        ano=2026,
        natureza=Decimal("600"),
        humanas=Decimal("600"),
        linguagens=Decimal("600"),
        matematica=Decimal("500"),  # abaixo de 600 em Engenharia USP
        redacao=Decimal("600"),
    )
    res_all = simular_sisu_com_catalogo(
        entrada=SisuSimulacaoInput(edicoes_enem=[ed_fraca], curso_busca="Engenharia", uf="SP"),
        catalog=_sample_catalog(),
        catalogo_origem="teste",
        catalogo_sha256="abc",
    )
    assert res_all.ofertas[0].elegivel_minimos is False
    assert any("Matemática" in m for m in res_all.ofertas[0].motivos_inelegibilidade)

    res_only_ok = simular_sisu_com_catalogo(
        entrada=SisuSimulacaoInput(
            edicoes_enem=[ed_fraca],
            curso_busca="Engenharia",
            uf="SP",
            somente_elegiveis=True,
        ),
        catalog=_sample_catalog(),
        catalogo_origem="teste",
        catalogo_sha256="abc",
    )
    assert res_only_ok.total_ofertas_filtradas == 0

    with pytest.raises(ValidationError):
        SisuSimulacaoInput(
            edicoes_enem=[ed_fraca],
            curso_busca="Engenharia 123.456.789-01",
        )


def test_embedded_full_sisu_catalog_lookup_performance() -> None:
    entrada = SisuSimulacaoInput(
        edicoes_enem=[
            NotasEnemEdicao(
                ano=2024,
                linguagens=Decimal("660"),
                humanas=Decimal("670"),
                natureza=Decimal("650"),
                matematica=Decimal("710"),
                redacao=Decimal("840"),
            ),
            NotasEnemEdicao(
                ano=2026,
                linguagens=Decimal("690"),
                humanas=Decimal("680"),
                natureza=Decimal("670"),
                matematica=Decimal("750"),
                redacao=Decimal("900"),
            ),
        ],
        curso_busca="Medicina",
        uf="MG",
        limite=10,
    )
    # Warmup para decodificar catálogo embutido uma única vez no processo
    first = simular_sisu_multi_enem(entrada)
    t0 = time.perf_counter()
    res = simular_sisu_multi_enem(entrada)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert first.catalogo_origem == "embutido"
    assert res.total_ofertas_filtradas > 0
    assert len(res.ofertas) <= 10
    assert all(item.uf == "MG" for item in res.ofertas)
    assert elapsed_ms < 250.0
