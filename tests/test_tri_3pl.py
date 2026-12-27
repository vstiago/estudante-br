"""Testes do motor determinístico EAP 3PL exato (Issue #90 / WBS 19.3.1)."""

from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from estudante_br.core.zero_pii import FORBIDDEN_PII_KEYS
from estudante_br.estudo import (
    ESCALAS_TRI_INEP,
    MODELO_D,
    THETA_GRID_MAX,
    THETA_GRID_MIN,
    THETA_GRID_POINTS,
    ItemTri3pl,
    Tri3plInput,
    estimar_tri_3pl,
)
from estudante_br.estudo.tri_3pl import _round_half_up_1

ROOT = Path(__file__).resolve().parent.parent
GOLDEN_PATH = ROOT / "tests" / "fixtures" / "tri_3pl_golden.json"

_ALLOWED_CASE_KEYS = frozenset(
    {
        "id",
        "year",
        "area",
        "tp_lingua",
        "nota_oficial",
        "respostas_45",
        "gabarito_45",
        "itens",
    }
)
_ALLOWED_ITEM_KEYS = frozenset({"a", "b", "c", "aban", "gab"})
_EXTRA_FORBIDDEN_MICRODATA_KEYS = frozenset(
    {
        "nu_inscricao",
        "nu_sequencial",
        "co_escola",
        "co_municipio_esc",
        "no_municipio_esc",
        "co_uf_esc",
        "sg_uf_esc",
        "co_municipio_prova",
        "sg_uf_prova",
        "tp_sexo",
        "tp_faixa_etaria",
        "tp_cor_raca",
    }
)


def _load_golden_cases() -> list[dict[str, Any]]:
    raw = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    assert isinstance(raw, list)
    return raw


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


def test_tri_3pl_constantes_e_especificacao() -> None:
    assert MODELO_D == 1.0
    assert THETA_GRID_MIN == -4.0
    assert THETA_GRID_MAX == 4.0
    assert THETA_GRID_POINTS == 40
    assert ESCALAS_TRI_INEP == {
        "CN": {"alpha": 501.15, "beta": 113.09},
        "CH": {"alpha": 501.49, "beta": 112.30},
        "LC": {"alpha": 499.98, "beta": 108.08},
        "MT": {"alpha": 500.03, "beta": 129.62},
    }
    # Imutabilidade em runtime (MappingProxyType)
    with pytest.raises(TypeError):
        ESCALAS_TRI_INEP["CN"] = {}  # type: ignore[index]
    with pytest.raises(TypeError):
        ESCALAS_TRI_INEP["CN"]["alpha"] = 0.0  # type: ignore[index]


def test_tri_3pl_arredondamento_fronteiras() -> None:
    assert _round_half_up_1(500.05) == 500.1
    assert _round_half_up_1(500.0499999999996) == 500.1
    assert _round_half_up_1(999.9499999999996) == 1000.0
    assert _round_half_up_1(-0.05) == -0.1
    assert _round_half_up_1(-1e-13) == 0.0


def test_tri_3pl_golden_fixture_zero_pii_e_cobertura() -> None:
    cases = _load_golden_cases()
    assert len(cases) == 24

    forbidden = FORBIDDEN_PII_KEYS | _EXTRA_FORBIDDEN_MICRODATA_KEYS
    years: set[int] = set()
    areas: set[str] = set()
    lc_langs: set[int | None] = set()
    has_zero = False
    has_aban = False
    has_tail_900 = False
    mt25_25_notas: list[float] = []

    for case in cases:
        assert set(case.keys()) == _ALLOWED_CASE_KEYS
        for key in case:
            assert key.lower() not in forbidden
        assert len(case["respostas_45"]) == 45
        assert len(case["gabarito_45"]) == 45
        assert len(case["itens"]) == 45
        for i, it in enumerate(case["itens"]):
            if not it["aban"] and it["gab"] != "X":
                assert it["gab"] == case["gabarito_45"][i], (case["id"], i)
            else:
                assert it["aban"] is True or it["gab"] == "X"

        for it in case["itens"]:
            assert set(it.keys()) == _ALLOWED_ITEM_KEYS
            for key in it:
                assert key.lower() not in forbidden

        years.add(case["year"])
        areas.add(case["area"])
        if case["area"] == "LC":
            lc_langs.add(case["tp_lingua"])
        if case["nota_oficial"] == 0.0:
            has_zero = True
        if any(it["aban"] or it["gab"] == "X" for it in case["itens"]):
            has_aban = True
        if case["year"] == 2025 and case["area"] == "MT" and case["nota_oficial"] > 900.0:
            has_tail_900 = True
        if case["year"] == 2025 and case["area"] == "MT":
            ac = sum(
                1
                for i, it in enumerate(case["itens"])
                if not it["aban"] and it["gab"] != "X" and case["respostas_45"][i] == it["gab"]
            )
            if ac == 25:
                mt25_25_notas.append(case["nota_oficial"])

    assert years == {2023, 2024, 2025}
    assert areas == {"CN", "CH", "LC", "MT"}
    assert lc_langs == {0, 1}
    assert has_zero is True
    assert has_aban is True
    assert has_tail_900 is True
    assert len(mt25_25_notas) >= 2
    assert max(mt25_25_notas) - min(mt25_25_notas) >= 50.0


def test_tri_3pl_golden_cases_precisao_inep() -> None:
    cases = _load_golden_cases()
    obs: list[float] = []
    preds: list[float] = []
    abs_errs: list[float] = []

    for case in cases:
        inp = Tri3plInput(
            area=case["area"],
            respostas=case["respostas_45"],
            itens=[ItemTri3pl.model_validate(it) for it in case["itens"]],
        )
        res = estimar_tri_3pl(inp)
        nota_of = float(case["nota_oficial"])
        err = abs(res.nota_estimada - nota_of)
        obs.append(nota_of)
        preds.append(res.nota_estimada)
        abs_errs.append(err)

        assert err <= 0.1 + 1e-9, (
            f"{case['id']} ({case['year']} {case['area']}): "
            f"oficial={nota_of} pred={res.nota_estimada} err={err}"
        )
        if nota_of == 0.0:
            assert res.acertos == 0
            assert res.nota_estimada == 0.0
            assert res.theta_hat is None
            assert res.b_medio_acertos is None
        else:
            assert res.theta_hat is not None
            assert res.b_medio_acertos is not None

        assert res.acertos + len(res.top_erros_custo_coerencia) == res.itens_validos
        assert res.itens_validos + res.itens_anulados == 45

    mae = sum(abs_errs) / len(abs_errs)
    max_err = max(abs_errs)
    mean_obs = sum(obs) / len(obs)
    ss_res = sum((o - p) ** 2 for o, p in zip(obs, preds, strict=True))
    ss_tot = sum((o - mean_obs) ** 2 for o in obs)
    r2 = 1.0 - (ss_res / ss_tot)

    assert mae <= 0.05, f"MAE acima do limite: {mae:.6f}"
    assert max_err <= 0.1 + 1e-9, f"MAX acima do limite: {max_err:.6f}"
    assert r2 >= 0.99999, f"R² abaixo do limite: {r2:.8f}"


def test_tri_3pl_impacto_marginal_coerencia() -> None:
    # 5 itens com mesma discriminação 'a' e chute 'c', dificuldades crescentes
    itens = [
        ItemTri3pl(a=2.0, b=-2.0, c=0.2, gab="A"),
        ItemTri3pl(a=2.0, b=-1.0, c=0.2, gab="B"),
        ItemTri3pl(a=2.0, b=0.0, c=0.2, gab="C"),
        ItemTri3pl(a=2.0, b=1.0, c=0.2, gab="D"),
        ItemTri3pl(a=2.0, b=2.0, c=0.2, gab="E"),
    ]
    # Acertou apenas o item difícil (pos 5), errou todos os mais fáceis (pos 1-4)
    inp = Tri3plInput(area="MT", respostas="..*AE", itens=itens)
    res = estimar_tri_3pl(inp)

    assert res.acertos == 1
    assert res.itens_validos == 5
    assert res.itens_anulados == 0
    assert res.b_medio_acertos == 2.0
    assert res.b_medio_erros == -0.5

    deltas = [item.delta_se_acertar for item in res.top_erros_custo_coerencia]
    assert deltas == sorted(deltas, reverse=True)
    # Item mais fácil (b=-2.0) deve dar ganho estritamente maior que o item difícil errado (b=1.0)
    by_pos = {item.posicao: item for item in res.top_erros_custo_coerencia}
    assert by_pos[1].delta_se_acertar > by_pos[4].delta_se_acertar
    assert by_pos[1].resposta == "."
    assert by_pos[3].resposta == "*"

    # Consistência exata com reexecução flipping o item de erro -> acerto
    for impacto in res.top_erros_custo_coerencia:
        flipped_resp = (
            inp.respostas[: impacto.indice] + impacto.gabarito + inp.respostas[impacto.indice + 1 :]
        )
        res_flip = estimar_tri_3pl(Tri3plInput(area="MT", respostas=flipped_resp, itens=itens))
        assert res_flip.nota_estimada == impacto.nota_com_acerto
        assert math.isclose(
            res.nota_estimada + impacto.delta_se_acertar,
            impacto.nota_com_acerto,
            abs_tol=1e-9,
        )


def test_tri_3pl_bordas_zero_e_todos_anulados() -> None:
    itens = [
        ItemTri3pl(a=1.5, b=-1.0, c=0.2, gab="A"),
        ItemTri3pl(a=1.8, b=0.5, c=0.2, gab="B"),
        ItemTri3pl(aban=True, gab="C"),
        ItemTri3pl(aban=False, gab="X"),
    ]
    res_zero = estimar_tri_3pl(Tri3plInput(area="CN", respostas=".*AA", itens=itens))
    assert res_zero.acertos == 0
    assert res_zero.itens_validos == 2
    assert res_zero.itens_anulados == 2
    assert res_zero.theta_hat is None
    assert res_zero.nota_estimada == 0.0
    assert res_zero.b_medio_acertos is None
    assert res_zero.b_medio_erros == -0.25
    assert len(res_zero.top_erros_custo_coerencia) == 2
    assert all(it.delta_se_acertar > 200.0 for it in res_zero.top_erros_custo_coerencia)

    itens_all_aban = [
        ItemTri3pl(aban=True, gab="A"),
        ItemTri3pl(aban=False, gab="X"),
    ]
    res_all_aban = estimar_tri_3pl(Tri3plInput(area="LC", respostas="AB", itens=itens_all_aban))
    assert res_all_aban.acertos == 0
    assert res_all_aban.itens_validos == 0
    assert res_all_aban.itens_anulados == 2
    assert res_all_aban.theta_hat is None
    assert res_all_aban.nota_estimada == 0.0
    assert res_all_aban.b_medio_acertos is None
    assert res_all_aban.b_medio_erros is None
    assert res_all_aban.top_erros_custo_coerencia == []


def test_tri_3pl_validacao_estrita_zero_pii() -> None:
    ok_item = ItemTri3pl(a=1.5, b=0.0, c=0.2, gab="A")

    # Rejeita bool / str / NaN / Inf / fora de faixa em parâmetros
    for bad in (True, False, "1.5", float("nan"), float("inf"), float("-inf"), 0.0, -0.5):
        with pytest.raises(ValidationError):
            ItemTri3pl.model_validate({"a": bad, "b": 0.0, "c": 0.2, "gab": "A"})

    for bad in (True, False, "0.0", float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValidationError):
            ItemTri3pl.model_validate({"a": 1.0, "b": bad, "c": 0.2, "gab": "A"})

    for bad in (True, False, "0.2", float("nan"), float("inf"), -0.01, 1.0, 1.5):
        with pytest.raises(ValidationError):
            ItemTri3pl.model_validate({"a": 1.0, "b": 0.0, "c": bad, "gab": "A"})

    with pytest.raises(ValidationError):
        ItemTri3pl.model_validate({"a": 1.0, "b": 0.0, "c": 0.2, "aban": "false", "gab": "A"})

    with pytest.raises(ValidationError):
        ItemTri3pl.model_validate({"a": 1.0, "b": 0.0, "c": 0.2, "gab": "Z"})

    for bad_pos in (True, False, 0, -1, 181, 202512345678, "1"):
        with pytest.raises(ValidationError):
            ItemTri3pl.model_validate(
                {"a": 1.0, "b": 0.0, "c": 0.2, "gab": "A", "posicao": bad_pos}
            )

    # Item ativo sem parâmetros deve falhar
    with pytest.raises(ValidationError):
        ItemTri3pl.model_validate({"gab": "A"})

    # Entrada com tamanho divergente, área inválida, resposta inválida, PII e microdados
    with pytest.raises(ValidationError):
        Tri3plInput(area="CN", respostas="AB", itens=[ok_item])

    with pytest.raises(ValidationError):
        Tri3plInput.model_validate({"area": "RED", "respostas": "A", "itens": [ok_item]})

    for bad_resp in ("", "F", "1", "X", " "):
        with pytest.raises(ValidationError):
            Tri3plInput(area="CN", respostas=bad_resp, itens=[ok_item])

    for pii_key in ("cpf", "nu_inscricao", "nu_sequencial", "co_escola"):
        with pytest.raises(ValidationError):
            Tri3plInput.model_validate(
                {"area": "CN", "respostas": "A", "itens": [ok_item], pii_key: "1"}
            )
        with pytest.raises(ValidationError):
            ItemTri3pl.model_validate({"a": 1.0, "b": 0.0, "c": 0.2, "gab": "A", pii_key: "1"})


def test_tri_3pl_python_js_parity() -> None:
    cases = _load_golden_cases()
    py_results = [
        estimar_tri_3pl(
            Tri3plInput(
                area=c["area"],
                respostas=c["respostas_45"],
                itens=[ItemTri3pl.model_validate(it) for it in c["itens"]],
            )
        ).model_dump(mode="json")
        for c in cases
    ]

    payload = {
        "cases": [
            {"id": c["id"], "area": c["area"], "respostas": c["respostas_45"], "itens": c["itens"]}
            for c in cases
        ]
    }
    js_out = _run_node_json(
        """
import assert from "node:assert/strict";
import fs from "node:fs";
import { ESCALAS_TRI_INEP, estimarTri3pl, roundHalfUpDigits } from "./web/js/tri-3pl.js";

const p = JSON.parse(fs.readFileSync(0, "utf8"));
assert.equal(ESCALAS_TRI_INEP.MT.beta, 129.62);

// Fronteiras de arredondamento IEEE-754 / ROUND_HALF_UP exato
assert.equal(roundHalfUpDigits(500.05, 1), 500.1);
assert.equal(roundHalfUpDigits(500.0499999999996, 1), 500.1);
assert.equal(roundHalfUpDigits(999.9499999999996, 1), 1000.0);
assert.equal(roundHalfUpDigits(-0.05, 1), -0.1);
assert.equal(roundHalfUpDigits(-1e-13, 1), 0.0);
assert.ok(Object.is(roundHalfUpDigits(-1e-13, 1), 0));

// Negative checks
const okIt = { a: 1.5, b: 0.0, c: 0.2, gab: "A" };
const runOne = (it) => estimarTri3pl({ area: "CN", respostas: "A", itens: [it] });
assert.throws(() => runOne({ ...okIt, a: true }));
assert.throws(() => runOne({ ...okIt, a: "1.5" }));
assert.throws(() => runOne({ ...okIt, a: 0 }));
assert.throws(() => runOne({ ...okIt, a: -0.5 }));
assert.throws(() => runOne({ ...okIt, c: -0.01 }));
assert.throws(() => runOne({ ...okIt, c: 1.0 }));
assert.throws(() => runOne({ ...okIt, b: NaN }));
assert.throws(() => runOne({ ...okIt, b: Infinity }));
assert.throws(() => runOne({ ...okIt, aban: "false" }));
assert.throws(() => runOne({ ...okIt, gab: "Z" }));
assert.throws(() => runOne({ gab: "A" }));
assert.throws(() => runOne({ ...okIt, posicao: 0 }));
assert.throws(() => runOne({ ...okIt, posicao: 181 }));
assert.throws(() => runOne({ ...okIt, posicao: 202512345678 }));
assert.throws(() => runOne({ ...okIt, posicao: true }));
assert.throws(() => estimarTri3pl({ area: "RED", respostas: "A", itens: [okIt] }));
assert.throws(() => estimarTri3pl({ area: "CN", respostas: "AB", itens: [okIt] }));
assert.throws(() => estimarTri3pl({ area: "CN", respostas: "F", itens: [okIt] }));
assert.throws(() => estimarTri3pl({ area: "CN", respostas: "A", itens: [okIt], cpf: "1" }));
assert.throws(() =>
  estimarTri3pl({ area: "CN", respostas: "A", itens: [okIt], nu_inscricao: "1" }),
);
assert.throws(() => estimarTri3pl({ area: "CN", respostas: "A", itens: [okIt], co_escola: "1" }));

// Todos anulados
const allAban = estimarTri3pl({
  area: "LC",
  respostas: "AB",
  itens: [{ aban: true, gab: "A" }, { aban: false, gab: "X" }],
});
assert.equal(allAban.itens_validos, 0);
assert.equal(allAban.itens_anulados, 2);
assert.equal(allAban.nota_estimada, 0.0);
assert.equal(allAban.theta_hat, null);
assert.equal(allAban.b_medio_acertos, null);
assert.equal(allAban.b_medio_erros, null);
assert.deepEqual(allAban.top_erros_custo_coerencia, []);

const results = p.cases.map((c) =>
  estimarTri3pl({ area: c.area, respostas: c.respostas, itens: c.itens })
);
console.log(JSON.stringify({ results }));
""",
        payload,
    )

    js_results = js_out["results"]
    assert len(js_results) == len(py_results)
    for case, py_r, js_r in zip(cases, py_results, js_results, strict=True):
        assert js_r["nota_estimada"] == py_r["nota_estimada"], case["id"]
        assert js_r["acertos"] == py_r["acertos"]
        assert js_r["itens_validos"] == py_r["itens_validos"]
        assert js_r["itens_anulados"] == py_r["itens_anulados"]
        assert js_r["b_medio_acertos"] == py_r["b_medio_acertos"]
        assert js_r["b_medio_erros"] == py_r["b_medio_erros"]
        if py_r["theta_hat"] is None:
            assert js_r["theta_hat"] is None
        else:
            assert math.isclose(js_r["theta_hat"], py_r["theta_hat"], abs_tol=1e-5)
        assert len(js_r["top_erros_custo_coerencia"]) == len(py_r["top_erros_custo_coerencia"])
        for py_e, js_e in zip(
            py_r["top_erros_custo_coerencia"],
            js_r["top_erros_custo_coerencia"],
            strict=True,
        ):
            assert js_e["posicao"] == py_e["posicao"]
            assert js_e["nota_com_acerto"] == py_e["nota_com_acerto"]
            assert js_e["delta_se_acertar"] == py_e["delta_se_acertar"]


def test_tri_3pl_sem_dependencias_pesadas() -> None:
    for mod in ("numpy", "pandas", "scipy", "duckdb", "openpyxl"):
        assert mod not in sys.modules
