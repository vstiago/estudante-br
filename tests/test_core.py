"""Testes do núcleo compartilhado: versões, monetário, zero-PII e parâmetros TOML."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from ecobr_kit.versions import VersionCheckConfig, check_project_versions
from pydantic import ValidationError

from estudante_br.core import (
    ActionStep,
    CrossLink,
    LegalCitation,
    StrictZeroPIIModel,
    format_brl,
    list_competencias,
    load_cotas_checklists,
    load_params,
    load_passe_livre_guia,
    quantize_brl,
    teto_em_sm,
)


class _SampleInput(StrictZeroPIIModel):
    competencia: str = "2026-12"
    observacao: str = ""
    valor: Decimal = Decimal("100.00")


ROOT = Path(__file__).resolve().parent.parent


def test_versions_synced(version_check_config: VersionCheckConfig) -> None:
    assert check_project_versions(version_check_config) == []


def test_crosslink_validates_https_url() -> None:
    from estudante_br.core.citations import CrossLink

    ok = CrossLink(
        projeto="direitos-br",
        ferramenta="CLT",
        descricao="Calculadora",
        url="https://vstiago.github.io/direitos-br/",
    )
    assert ok.url.startswith("https://")
    anchor = CrossLink(projeto="estudante-br", ferramenta="FIES", descricao="Simular", url="#fies")
    assert anchor.url == "#fies"
    for bad in (
        "http://vstiago.github.io/direitos-br/",
        "https://127.0.0.1/app",
        "https://vstiago.github.io:8443/app",
        "javascript:alert(1)",
        "#bad space",
        "#",
        "#/evil",
    ):
        with pytest.raises(ValidationError):
            CrossLink(projeto="x", ferramenta="y", descricao="z", url=bad)


def test_money_formatting() -> None:
    assert quantize_brl(Decimal("10.125")) == Decimal("10.13")
    assert format_brl(Decimal("1621")) == "R$ 1.621,00"
    assert format_brl(Decimal("78000.00")) == "R$ 78.000,00"


def test_salario_minimo_matches_ecobr_core_normativa() -> None:
    from datetime import date

    from ecobr_core.normativa import load_federal_normativa

    sm26_local = load_params("2026-12").salario_minimo
    sm26_core = load_federal_normativa(date(2026, 12, 1)).salario_minimo
    assert sm26_local.mensal == sm26_core.valor
    assert sm26_local.diario == sm26_core.diario
    assert sm26_local.horario == sm26_core.horario

    sm27_local = load_params("2027-01").salario_minimo
    sm27_core = load_federal_normativa("2027-01").salario_minimo
    assert sm27_local.mensal == sm27_core.valor
    assert sm27_local.diario == sm27_core.diario
    assert sm27_local.horario == sm27_core.horario


def test_zero_pii_rejects_forbidden_keys_and_patterns() -> None:
    with pytest.raises(ValidationError):
        _SampleInput.model_validate({"cpf": "123.456.789-00", "observacao": "ok"})

    with pytest.raises(ValidationError):
        _SampleInput.model_validate({"numero_inscricao_enem": "261000000001"})

    with pytest.raises(ValidationError):
        _SampleInput.model_validate({"observacao": "Meu CPF é 123.456.789-00"})

    with pytest.raises(ValidationError):
        _SampleInput.model_validate({"observacao": "Inscrição ENEM 261012345678"})

    with pytest.raises(ValidationError):
        _SampleInput.model_validate({"observacao": "Contato aluno@universidade.edu.br"})

    with pytest.raises(ValidationError):
        _SampleInput.model_validate({"observacao": "RG 12.345.678-9"})

    with pytest.raises(ValidationError):
        _SampleInput.model_validate({"campo_extra": 1})

    ok = _SampleInput(
        competencia="2026-12", observacao="Curso Medicina UFMG 2027", valor=Decimal("7.37")
    )
    assert ok.competencia == "2026-12"


def test_params_loader_and_competencias() -> None:
    comps = list_competencias()
    assert comps == ["2026-12", "2027-01"]

    p26 = load_params("2026-12")
    assert p26.meta.provisional is False
    assert p26.salario_minimo.mensal == Decimal("1621.00")
    assert p26.salario_minimo.horario == Decimal("7.37")
    assert teto_em_sm(p26, Decimal("0.5")) == Decimal("810.50")
    assert teto_em_sm(p26, Decimal("1.5")) == Decimal("2431.50")
    assert teto_em_sm(p26, Decimal("3.0")) == Decimal("4863.00")

    p27 = load_params("2027-01")
    assert p27.meta.provisional is False
    assert p27.salario_minimo.mensal == Decimal("1743.00")
    assert p27.salario_minimo.diario == Decimal("58.10")
    assert p27.salario_minimo.horario == Decimal("8.30")
    assert "13.219" in p27.meta.base_legal_sm

    with pytest.raises(ValueError, match="indisponível"):
        load_params("2025-01")


def test_cotas_matrix_and_passe_livre_guia() -> None:
    data = load_cotas_checklists()
    assert len(data.modalidades) == 9
    assert len(data.remanejamento) == 8
    for mod, ordem in data.remanejamento.items():
        assert mod not in ordem
        assert ordem[-1] == "AC"
        assert len(ordem) == 8

    guia = load_passe_livre_guia()
    assert guia.por_uf("df") is not None
    assert guia.por_uf("sp") is not None
    assert guia.por_uf("ZZ") is None


def test_citations_models_frozen() -> None:
    cit = LegalCitation(norma="Lei 14.723/2023", dispositivo="art. 1º")
    step = ActionStep(ordem=1, canal="SISU", acao="Confirmar opção")
    link = CrossLink(
        projeto="direitos-br",
        ferramenta="evaluate_id_jovem",
        descricao="Teste",
        url="https://vstiago.github.io/direitos-br/",
    )
    assert cit.norma == "Lei 14.723/2023"
    assert step.ordem == 1
    assert link.projeto == "direitos-br"
