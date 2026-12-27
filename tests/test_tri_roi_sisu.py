"""Testes do otimizador de ROI marginal (+5 acertos x pesos SISU) (Issue #88 / WBS 19.2.3)."""

from __future__ import annotations

import json
import subprocess
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from estudante_br.core.params import load_tri_enem_faixas
from estudante_br.estudo import (
    PesosCursoSisu,
    TriCronogramaInput,
    calcular_roi_marginal_sisu,
    estimar_tri_e_cronograma,
    load_enem_tri_curvas_detail,
)

ROOT = Path(__file__).resolve().parent.parent


def _run_node_json(script: str, payload: dict[str, Any]) -> Any:
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        cwd=ROOT,
        check=False,
    )
    assert proc.returncode == 0, f"node failed:\nSTDERR: {proc.stderr}\nSTDOUT: {proc.stdout}"
    return json.loads(proc.stdout)


def test_roi_marginal_real_2025_mt_supera_lc_acima_de_5x() -> None:
    acertos = {"LC": 25, "CH": 25, "CN": 25, "MT": 25}
    pesos_iguais = {"LC": 1, "CH": 1, "CN": 1, "MT": 1, "RED": 1}
    res_iguais = calcular_roi_marginal_sisu(acertos, pesos_iguais, ano=2025)

    assert res_iguais.fonte_dados == "curvas_reais"
    assert res_iguais.passo == 5
    assert res_iguais.melhor_area == "MT"
    assert [item.area for item in res_iguais.ranking] == ["MT", "CN", "CH", "LC"]
    assert [item.posicao for item in res_iguais.ranking] == [1, 2, 3, 4]

    brutos = [item.ganho_p50_bruto for item in res_iguais.ranking]
    assert brutos[0] > brutos[1] > brutos[2] > brutos[3]
    for item in res_iguais.ranking:
        assert item.ano_usado == 2025
        assert item.suppressed_fallback is False
        assert item.fonte == "curvas_reais"
        assert item.alerta_teto is False
        assert item.delta_acertos == 5

    pesos_desiguais = {"LC": 1, "CH": 1, "CN": 1, "MT": 3, "RED": 1}
    res_desiguais = calcular_roi_marginal_sisu(acertos, pesos_desiguais, ano=2025)
    by_area = {item.area: item for item in res_desiguais.ranking}
    assert by_area["MT"].ganho_ponderado > by_area["LC"].ganho_ponderado * Decimal("5")
    assert by_area["MT"].ganho_p50_bruto == Decimal("56.70")
    assert by_area["LC"].ganho_p50_bruto == Decimal("31.30")
    assert by_area["MT"].ganho_ponderado == Decimal("24.30")
    assert by_area["LC"].ganho_ponderado == Decimal("4.47")
    assert by_area["MT"].ganho_ponderado_por_acerto == Decimal("4.86")


def test_roi_marginal_teto_borda_45_e_supressao_fallback() -> None:
    res = calcular_roi_marginal_sisu(
        {"LC": 45, "CH": 40, "CN": 40, "MT": 44},
        {"LC": 1, "CH": 1, "CN": 1, "MT": 2, "RED": 1},
    )
    by_area = {item.area: item for item in res.ranking}

    # Todas as áreas >= 40 disparam alerta de teto
    for area in ("LC", "CH", "CN", "MT"):
        assert by_area[area].alerta_teto is True

    # LC em 45 -> delta_acertos == 0, ganhos zerados
    assert by_area["LC"].acertos_alvo == 45
    assert by_area["LC"].delta_acertos == 0
    assert by_area["LC"].ganho_p50_bruto == Decimal("0.00")
    assert by_area["LC"].ganho_ponderado == Decimal("0.00")
    assert by_area["LC"].ganho_ponderado_por_acerto == Decimal("0.00")

    # MT 44->45 está suprimido em 2025 -> recua para 2024 com suppressed_fallback=True
    assert by_area["MT"].delta_acertos == 1
    assert by_area["MT"].ano_usado == 2024
    assert by_area["MT"].suppressed_fallback is True
    assert by_area["MT"].ganho_ponderado_por_acerto == by_area["MT"].ganho_ponderado

    # CN 40->45 só tem ano comum 2023 -> recua para 2023
    assert by_area["CN"].ano_usado == 2023
    assert by_area["CN"].suppressed_fallback is True

    # Com ano=2024 explícito, MT 44->45 não é fallback de supressão
    res_2024 = calcular_roi_marginal_sisu(
        {"LC": 25, "CH": 25, "CN": 40, "MT": 44},
        {"LC": 1, "CH": 1, "CN": 1, "MT": 1, "RED": 1},
        ano=2024,
    )
    by_area_2024 = {item.area: item for item in res_2024.ranking}
    assert by_area_2024["MT"].ano_usado == 2024
    assert by_area_2024["MT"].suppressed_fallback is False
    assert by_area_2024["CN"].ano_usado == 2023
    assert by_area_2024["CN"].suppressed_fallback is True


def test_roi_marginal_fallback_agregado_e_misto() -> None:
    empty_curvas: dict[str, Any] = {"min_group_n": 10, "faixas": []}
    res_fb = calcular_roi_marginal_sisu(
        {"LC": 25, "CH": 25, "CN": 25, "MT": 25},
        {"LC": 1, "CH": 1, "CN": 1, "MT": 1, "RED": 1},
        curvas_data=empty_curvas,
    )
    assert res_fb.fonte_dados == "fallback_agregado"
    assert any("tabela histórica agregada" in a for a in res_fb.alertas)
    assert all("tri_enem_faixas.toml" not in a for a in res_fb.alertas)
    for item in res_fb.ranking:
        assert item.fonte == "fallback_agregado"
        assert item.ano_usado is None
        assert item.suppressed_fallback is True

    # Apenas MT tem células reais 25 e 30 -> resultado misto
    only_mt_curvas = {
        "min_group_n": 10,
        "faixas": [
            {
                "area": "MT",
                "acertos": 25,
                "ano": 2025,
                "n": 1000,
                "min": 600.0,
                "p10": 680.0,
                "p25": 700.0,
                "p50": 712.5,
                "p75": 725.0,
                "p90": 735.0,
                "max": 760.0,
            },
            {
                "area": "MT",
                "acertos": 30,
                "ano": 2025,
                "n": 1000,
                "min": 650.0,
                "p10": 735.0,
                "p25": 755.0,
                "p50": 769.2,
                "p75": 780.0,
                "p90": 790.0,
                "max": 820.0,
            },
        ],
    }
    res_misto = calcular_roi_marginal_sisu(
        {"LC": 25, "CH": 25, "CN": 25, "MT": 25},
        {"LC": 1, "CH": 1, "CN": 1, "MT": 1, "RED": 1},
        curvas_data=only_mt_curvas,
    )
    assert res_misto.fonte_dados == "misto"
    assert any("tabela histórica agregada" in a for a in res_misto.alertas)
    assert all("tri_enem_faixas.toml" not in a for a in res_misto.alertas)
    by_area = {item.area: item for item in res_misto.ranking}
    assert by_area["MT"].fonte == "curvas_reais"
    assert by_area["LC"].fonte == "fallback_agregado"


def test_roi_marginal_passo_aliases_fracionarios_empate_e_curva_invertida() -> None:
    acertos = {"LC": 25, "CH": 25, "CN": 25, "MT": 25}

    # passo != 5
    res_p3 = calcular_roi_marginal_sisu(
        acertos, {"LC": 1, "CH": 1, "CN": 1, "MT": 1, "RED": 1}, ano=2025, passo=3
    )
    assert res_p3.passo == 3
    assert all(item.acertos_alvo == 28 and item.delta_acertos == 3 for item in res_p3.ranking)

    # RED omitido -> soma apenas LC+CH+CN+MT; alias REDACAO funciona igual a RED
    res_no_red = calcular_roi_marginal_sisu(acertos, {"LC": 1, "CH": 1, "CN": 1, "MT": 3}, ano=2025)
    assert res_no_red.soma_pesos == Decimal("6")
    res_alias = calcular_roi_marginal_sisu(
        acertos, {"LC": 1.25, "CH": 1, "CN": 2.5, "MT": 3, "REDACAO": 1.25}, ano=2025
    )
    res_red = calcular_roi_marginal_sisu(
        acertos, {"LC": 1.25, "CH": 1, "CN": 2.5, "MT": 3, "RED": 1.25}, ano=2025
    )
    assert res_alias == res_red
    assert res_alias.soma_pesos == Decimal("9.00")

    # Desempate determinístico MT > CN > CH > LC com ganhos e pesos idênticos
    curvas_empate: dict[str, Any] = {
        "min_group_n": 10,
        "faixas": [
            {
                "area": area,
                "acertos": ac,
                "ano": 2025,
                "n": 500,
                "min": p50 - 20,
                "p10": p50 - 10,
                "p25": p50 - 5,
                "p50": p50,
                "p75": p50 + 5,
                "p90": p50 + 10,
                "max": p50 + 20,
            }
            for area in ("LC", "CH", "CN", "MT")
            for ac, p50 in ((25, 600.0), (30, 640.0))
        ],
    }
    res_empate = calcular_roi_marginal_sisu(
        acertos,
        {"LC": 1, "CH": 1, "CN": 1, "MT": 1, "RED": 1},
        curvas_data=curvas_empate,
    )
    assert [item.area for item in res_empate.ranking] == ["MT", "CN", "CH", "LC"]

    # Curva invertida (ganho_ponderado < 0) -> melhor_area None e fallback no cronograma
    curvas_invertida: dict[str, Any] = {
        "min_group_n": 10,
        "faixas": [
            {
                "area": area,
                "acertos": ac,
                "ano": 2025,
                "n": 500,
                "min": p50 - 20,
                "p10": p50 - 10,
                "p25": p50 - 5,
                "p50": p50,
                "p75": p50 + 5,
                "p90": p50 + 10,
                "max": p50 + 20,
            }
            for area in ("LC", "CH", "CN", "MT")
            for ac, p50 in ((25, 650.0), (30, 630.0))
        ],
    }
    res_inv = calcular_roi_marginal_sisu(
        acertos,
        {"LC": 1, "CH": 1, "CN": 1, "MT": 1, "RED": 1},
        curvas_data=curvas_invertida,
    )
    assert res_inv.melhor_area is None
    assert all(item.ganho_ponderado == Decimal("-4.00") for item in res_inv.ranking)
    cron_inv = estimar_tri_e_cronograma(
        TriCronogramaInput(
            acertos_lc=25,
            acertos_ch=25,
            acertos_cn=25,
            acertos_mt=25,
            horas_estudo_semana=Decimal("20"),
            modo_priorizacao="roi_marginal",
        ),
        curvas_data=curvas_invertida,
    )
    assert any("pesos do edital" in a for a in cron_inv.alertas)
    assert "pesos do curso + SM-2" in cron_inv.ics_conteudo


def test_cronograma_ics_modo_roi_marginal_e_fallback_45() -> None:
    base_kwargs: dict[str, Any] = {
        "acertos_lc": 25,
        "acertos_ch": 25,
        "acertos_cn": 25,
        "acertos_mt": 25,
        "peso_lc": Decimal("1"),
        "peso_ch": Decimal("1"),
        "peso_cn": Decimal("1"),
        "peso_mt": Decimal("3"),
        "peso_redacao": Decimal("1"),
        "horas_estudo_semana": Decimal("20"),
        "semanas_ate_prova": 16,
    }
    res_edital = estimar_tri_e_cronograma(
        TriCronogramaInput(**base_kwargs, modo_priorizacao="pesos_edital")
    )
    res_roi = estimar_tri_e_cronograma(
        TriCronogramaInput(**base_kwargs, modo_priorizacao="roi_marginal")
    )

    horas_edital = {b.disciplina: b.horas_semana for b in res_edital.cronograma_semanal}
    horas_roi = {b.disciplina: b.horas_semana for b in res_roi.cronograma_semanal}

    assert horas_roi["Matemática (MT)"] > horas_edital["Matemática (MT)"]
    assert horas_roi["Redação"] == horas_edital["Redação"]
    assert horas_roi["Revisão Espaçada SM-2"] == horas_edital["Revisão Espaçada SM-2"]
    assert "pesos do curso + SM-2" in res_edital.ics_conteudo
    assert "ROI marginal +5 x pesos + SM-2" in res_roi.ics_conteudo
    for linha in res_roi.ics_conteudo.splitlines():
        if linha.startswith("DESCRIPTION:"):
            assert len(linha.encode("utf-8")) <= 75
    assert sum((b.horas_semana for b in res_roi.cronograma_semanal), Decimal("0")) == Decimal("20")
    assert res_roi.roi_marginal_sisu is not None
    assert res_roi.roi_marginal_sisu.melhor_area == "MT"

    # Casos que sem absorção de resíduo teriam desvio de ±0.01h..±0.02h
    for horas_tot, pesos_t in (
        (Decimal("15"), (Decimal("1"), Decimal("1"), Decimal("1"), Decimal("1"), Decimal("1"))),
        (Decimal("17.5"), (Decimal("1"), Decimal("2"), Decimal("1"), Decimal("3"), Decimal("1"))),
        (
            Decimal("10"),
            (Decimal("1.25"), Decimal("1.5"), Decimal("2.5"), Decimal("2"), Decimal("1")),
        ),
    ):
        inp_res = TriCronogramaInput(
            acertos_lc=25,
            acertos_ch=25,
            acertos_cn=25,
            acertos_mt=25,
            peso_lc=pesos_t[0],
            peso_ch=pesos_t[1],
            peso_cn=pesos_t[2],
            peso_mt=pesos_t[3],
            peso_redacao=pesos_t[4],
            horas_estudo_semana=horas_tot,
            semanas_ate_prova=12,
            modo_priorizacao="roi_marginal",
        )
        r_res = estimar_tri_e_cronograma(inp_res)
        assert sum((b.horas_semana for b in r_res.cronograma_semanal), Decimal("0")) == horas_tot

    # Teto parcial: 3 áreas em 45/45 e apenas LC em 25/45 -> horas objetivas vão todas para LC
    res_parcial = estimar_tri_e_cronograma(
        TriCronogramaInput(
            acertos_lc=25,
            acertos_ch=45,
            acertos_cn=45,
            acertos_mt=45,
            peso_lc=Decimal("1"),
            peso_ch=Decimal("2"),
            peso_cn=Decimal("2"),
            peso_mt=Decimal("3"),
            peso_redacao=Decimal("1"),
            horas_estudo_semana=Decimal("20"),
            semanas_ate_prova=16,
            modo_priorizacao="roi_marginal",
        )
    )
    h_parcial = {b.disciplina: b.horas_semana for b in res_parcial.cronograma_semanal}
    assert h_parcial["Humanas (CH)"] == Decimal("0.00")
    assert h_parcial["Natureza (CN)"] == Decimal("0.00")
    assert h_parcial["Matemática (MT)"] == Decimal("0.00")
    assert h_parcial["Linguagens (LC)"] > Decimal("14.00")
    assert sum((b.horas_semana for b in res_parcial.cronograma_semanal), Decimal("0")) == Decimal(
        "20"
    )
    assert res_parcial.roi_marginal_sisu is not None
    assert res_parcial.roi_marginal_sisu.melhor_area == "LC"

    # Todas as áreas em 45 -> sem ganho positivo -> fallback transparente para pesos do edital
    inp_45_kwargs: dict[str, Any] = {
        "acertos_lc": 45,
        "acertos_ch": 45,
        "acertos_cn": 45,
        "acertos_mt": 45,
        "peso_lc": Decimal("1"),
        "peso_ch": Decimal("1"),
        "peso_cn": Decimal("2"),
        "peso_mt": Decimal("3"),
        "peso_redacao": Decimal("1"),
        "horas_estudo_semana": Decimal("20"),
        "semanas_ate_prova": 16,
    }
    res_45_edital = estimar_tri_e_cronograma(
        TriCronogramaInput(**inp_45_kwargs, modo_priorizacao="pesos_edital")
    )
    res_45_roi = estimar_tri_e_cronograma(
        TriCronogramaInput(**inp_45_kwargs, modo_priorizacao="roi_marginal")
    )
    assert res_45_roi.cronograma_semanal == res_45_edital.cronograma_semanal
    assert res_45_roi.ics_conteudo == res_45_edital.ics_conteudo
    assert res_45_roi.roi_marginal_sisu is not None
    assert res_45_roi.roi_marginal_sisu.melhor_area is None
    assert any("pesos do edital" in a for a in res_45_roi.alertas)


def test_roi_marginal_validacoes_estritas_e_zero_pii() -> None:
    acertos = {"LC": 25, "CH": 25, "CN": 25, "MT": 25}
    pesos_ok = {"LC": 1, "CH": 1, "CN": 1, "MT": 1, "RED": 1}

    with pytest.raises(ValueError):
        calcular_roi_marginal_sisu(acertos, {"LC": 0, "CH": 0, "CN": 0, "MT": 0, "RED": 0})
    with pytest.raises(ValueError):
        calcular_roi_marginal_sisu(acertos, {"LC": 1, "CH": 1, "CN": 1, "MT": -1, "RED": 1})
    with pytest.raises(ValueError):
        calcular_roi_marginal_sisu(acertos, {"LC": True, "CH": 1, "CN": 1, "MT": 1})
    bad_str_pesos: dict[str, Any] = {"LC": "2", "CH": 1, "CN": 1, "MT": 1}
    with pytest.raises(ValueError):
        calcular_roi_marginal_sisu(acertos, bad_str_pesos)
    with pytest.raises(ValueError):
        calcular_roi_marginal_sisu(acertos, {"LC": float("nan"), "CH": 1, "CN": 1, "MT": 1})
    with pytest.raises(ValueError):
        calcular_roi_marginal_sisu(acertos, {"LC": float("inf"), "CH": 1, "CN": 1, "MT": 1})
    with pytest.raises(ValueError):
        calcular_roi_marginal_sisu({"LC": True, "CH": 25, "CN": 25, "MT": 25}, pesos_ok)
    with pytest.raises(ValueError):
        calcular_roi_marginal_sisu(acertos, {**pesos_ok, "cpf": 1})
    with pytest.raises(ValueError):
        calcular_roi_marginal_sisu(acertos, pesos_ok, passo=0)
    with pytest.raises(ValueError):
        calcular_roi_marginal_sisu(acertos, pesos_ok, ano=True)

    with pytest.raises(ValidationError):
        PesosCursoSisu.model_validate({"cpf": "000.000.000-00"})
    with pytest.raises(ValidationError):
        PesosCursoSisu.model_validate({"LC": True})
    with pytest.raises(ValidationError):
        PesosCursoSisu.model_validate({"LC": "2"})
    with pytest.raises(ValidationError):
        PesosCursoSisu.model_validate({"LC": float("nan")})
    with pytest.raises(ValidationError):
        PesosCursoSisu.model_validate({"LC": -1})
    with pytest.raises(ValidationError):
        PesosCursoSisu(
            LC=Decimal("0"),
            CH=Decimal("0"),
            CN=Decimal("0"),
            MT=Decimal("0"),
            RED=Decimal("0"),
        )

    # PesosCursoSisu válido é aceito diretamente
    pesos_model = PesosCursoSisu(LC=Decimal("1"), CH=Decimal("1"), CN=Decimal("2"), MT=Decimal("3"))
    res_model = calcular_roi_marginal_sisu(acertos, pesos_model, ano=2025)
    assert res_model.melhor_area == "MT"


def test_tri_roi_sisu_python_js_exact_parity() -> None:
    tri_data = load_tri_enem_faixas().model_dump(mode="json")
    curvas_data = load_enem_tri_curvas_detail()
    empty_curvas: dict[str, Any] = {"min_group_n": 10, "faixas": []}

    py_base = calcular_roi_marginal_sisu(
        {"LC": 25, "CH": 25, "CN": 25, "MT": 25},
        {"LC": 1, "CH": 1, "CN": 1, "MT": 3, "RED": 1},
        ano=2025,
        curvas_data=curvas_data,
    )
    py_bordas = calcular_roi_marginal_sisu(
        {"LC": 45, "CH": 40, "CN": 40, "MT": 44},
        {"LC": 1, "CH": 1, "CN": 1, "MT": 2, "RED": 1},
        curvas_data=curvas_data,
    )
    py_2024 = calcular_roi_marginal_sisu(
        {"LC": 25, "CH": 25, "CN": 40, "MT": 44},
        {"LC": 1, "CH": 1, "CN": 1, "MT": 1, "RED": 1},
        ano=2024,
        curvas_data=curvas_data,
    )
    py_fallback = calcular_roi_marginal_sisu(
        {"LC": 25, "CH": 25, "CN": 25, "MT": 25},
        {"LC": 1, "CH": 1, "CN": 1, "MT": 1, "RED": 1},
        curvas_data=empty_curvas,
    )

    inp_roi = TriCronogramaInput(
        acertos_lc=25,
        acertos_ch=25,
        acertos_cn=25,
        acertos_mt=25,
        peso_lc=Decimal("1"),
        peso_ch=Decimal("1"),
        peso_cn=Decimal("1"),
        peso_mt=Decimal("3"),
        peso_redacao=Decimal("1"),
        horas_estudo_semana=Decimal("20"),
        semanas_ate_prova=16,
        modo_priorizacao="roi_marginal",
    )
    py_cron_roi = estimar_tri_e_cronograma(inp_roi, curvas_data=curvas_data)

    inp_45_roi = TriCronogramaInput(
        acertos_lc=45,
        acertos_ch=45,
        acertos_cn=45,
        acertos_mt=45,
        peso_lc=Decimal("1"),
        peso_ch=Decimal("1"),
        peso_cn=Decimal("2"),
        peso_mt=Decimal("3"),
        peso_redacao=Decimal("1"),
        horas_estudo_semana=Decimal("20"),
        semanas_ate_prova=16,
        modo_priorizacao="roi_marginal",
    )
    py_cron_45 = estimar_tri_e_cronograma(inp_45_roi, curvas_data=curvas_data)

    payload = {
        "tri_data": tri_data,
        "curvas_data": curvas_data,
        "empty_curvas": empty_curvas,
        "inp_roi": inp_roi.model_dump(mode="json"),
        "inp_45_roi": inp_45_roi.model_dump(mode="json"),
    }
    js_out = _run_node_json(
        """
import assert from "node:assert/strict";
import fs from "node:fs";
import { calcularRoiMarginalSisu, estimarTriECronograma } from "./web/js/tri-cronograma.js";

const p = JSON.parse(fs.readFileSync(0, "utf8"));
const okAcertos = { LC: 25, CH: 25, CN: 25, MT: 25 };
const okPesos = { LC: 1, CH: 1, CN: 1, MT: 1, RED: 1 };
const baseOpts = { curvasData: p.curvas_data, triFaixas: p.tri_data };

const roi = (a, w, extra = {}) => calcularRoiMarginalSisu(a, w, { ...baseOpts, ...extra });

assert.throws(() => roi(okAcertos, { LC: 0, CH: 0, CN: 0, MT: 0, RED: 0 }));
assert.throws(() => roi(okAcertos, { LC: -1, CH: 1, CN: 1, MT: 1, RED: 1 }));
assert.throws(() => roi(okAcertos, { LC: true, CH: 1, CN: 1, MT: 1 }));
assert.throws(() => roi(okAcertos, { LC: "2", CH: 1, CN: 1, MT: 1 }));
assert.throws(() => roi(okAcertos, { LC: Number.NaN, CH: 1, CN: 1, MT: 1 }));
assert.throws(() => roi(okAcertos, { LC: Number.POSITIVE_INFINITY, CH: 1, CN: 1, MT: 1 }));
assert.throws(() => roi({ LC: true, CH: 25, CN: 25, MT: 25 }, okPesos));
assert.throws(() => roi(okAcertos, { ...okPesos, cpf: 1 }));

console.log(JSON.stringify({
  base: roi(okAcertos, { LC: 1, CH: 1, CN: 1, MT: 3, RED: 1 }, { ano: 2025 }),
  bordas: roi({ LC: 45, CH: 40, CN: 40, MT: 44 }, { LC: 1, CH: 1, CN: 1, MT: 2, RED: 1 }),
  ano2024: roi({ LC: 25, CH: 25, CN: 40, MT: 44 }, okPesos, { ano: 2024 }),
  fallback: roi(okAcertos, okPesos, { curvasData: p.empty_curvas }),
  cron_roi: estimarTriECronograma(p.inp_roi, p.tri_data, p.curvas_data),
  cron_45: estimarTriECronograma(p.inp_45_roi, p.tri_data, p.curvas_data),
}));
""",
        payload,
    )

    for py_r, js_r in (
        (py_base, js_out["base"]),
        (py_bordas, js_out["bordas"]),
        (py_2024, js_out["ano2024"]),
        (py_fallback, js_out["fallback"]),
    ):
        assert js_r["fonte_dados"] == py_r.fonte_dados
        assert js_r["melhor_area"] == py_r.melhor_area
        assert js_r["soma_pesos"] == float(py_r.soma_pesos)
        assert js_r["alertas"] == py_r.alertas
        assert len(js_r["ranking"]) == len(py_r.ranking)
        for py_item, js_item in zip(py_r.ranking, js_r["ranking"], strict=True):
            assert js_item["posicao"] == py_item.posicao
            assert js_item["area"] == py_item.area
            assert js_item["acertos_atuais"] == py_item.acertos_atuais
            assert js_item["acertos_alvo"] == py_item.acertos_alvo
            assert js_item["delta_acertos"] == py_item.delta_acertos
            assert js_item["p50_atual"] == float(py_item.p50_atual)
            assert js_item["p50_alvo"] == float(py_item.p50_alvo)
            assert js_item["ganho_p50_bruto"] == float(py_item.ganho_p50_bruto)
            assert js_item["peso_area"] == float(py_item.peso_area)
            assert js_item["ganho_ponderado"] == float(py_item.ganho_ponderado)
            assert js_item["ganho_ponderado_por_acerto"] == float(
                py_item.ganho_ponderado_por_acerto
            )
            assert js_item["alerta_teto"] == py_item.alerta_teto
            assert js_item["ano_usado"] == py_item.ano_usado
            assert js_item["suppressed_fallback"] == py_item.suppressed_fallback
            assert js_item["fonte"] == py_item.fonte

    for py_c, js_c in ((py_cron_roi, js_out["cron_roi"]), (py_cron_45, js_out["cron_45"])):
        assert js_c["modo_priorizacao"] == py_c.modo_priorizacao
        assert js_c["ics_conteudo"] == py_c.ics_conteudo
        assert js_c["alertas"] == py_c.alertas
        for py_b, js_b in zip(py_c.cronograma_semanal, js_c["cronograma_semanal"], strict=True):
            assert js_b["disciplina"] == py_b.disciplina
            assert js_b["horas_semana"] == float(py_b.horas_semana)
            assert js_b["dia_sugerido"] == py_b.dia_sugerido


def test_roi_sisu_sem_dependencias_pesadas() -> None:
    for mod in ("numpy", "pandas", "scipy", "duckdb", "openpyxl"):
        assert mod not in sys.modules
