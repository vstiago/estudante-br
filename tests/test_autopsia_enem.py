"""Testes da autópsia de prova oficial ENEM (2023-2025) e detector de distratores (#91)."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from etl.schema import assert_zero_pii
from etl.validate_catalogs import _assert_zero_copyright

from estudante_br.estudo import (
    EXPECTED_QUESTOES_AREA,
    NOTA_ZERO_COPYRIGHT_AUTOPSIA,
    CardErroSm2Export,
    executar_autopsia_prova,
    listar_cadernos_disponiveis,
    load_enem_cadernos,
    load_enem_itens,
    load_enem_tri_curvas_detail,
)

ROOT = Path(__file__).resolve().parent.parent
WEB_DATA = ROOT / "web" / "data"
PKG_CAT = ROOT / "src" / "estudante_br" / "data" / "catalogs"
ENEM_MANIFEST = WEB_DATA / "enem-manifest.json"
ITENS_WEB_GZ = WEB_DATA / "enem-itens-2023-2025.json.gz"
ITENS_PKG_GZ = PKG_CAT / "enem-itens-2023-2025.json.gz"
CADERNOS_WEB_GZ = WEB_DATA / "enem-cadernos-2023-2025.json.gz"
CADERNOS_PKG_GZ = PKG_CAT / "enem-cadernos-2023-2025.json.gz"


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


def _build_answers(
    ano: int,
    area: str,
    co_prova: str,
    *,
    tp_lingua: str | None = None,
    overrides_by_co_item: dict[int, str] | None = None,
    all_wrong: bool = False,
) -> str:
    itens_data = load_enem_itens()
    cad_data = load_enem_cadernos()
    meta = cad_data["anos"][str(ano)][co_prova]
    seq = cad_data["ordens"][meta["o"]]
    filtered = [
        (pos, co_item)
        for pos, co_item, item_tp in seq
        if area != "LC" or item_tp is None or item_tp == tp_lingua
    ]
    filtered.sort(key=lambda pair: pair[0])
    assert len(filtered) == EXPECTED_QUESTOES_AREA

    it_idx = {
        entry["co_item"]: entry
        for entry in itens_data["anos"][str(ano)]["itens"]
        if entry["area"] == area
    }
    overrides = overrides_by_co_item or {}
    chars: list[str] = []
    for _, co_item in filtered:
        if co_item in overrides:
            chars.append(overrides[co_item])
            continue
        gab = str(it_idx[co_item]["gabarito"]).upper()
        if all_wrong:
            chars.append("." if gab == "X" else ("B" if gab == "A" else "A"))
        else:
            chars.append("A" if gab == "X" else gab)
    return "".join(chars)


def test_artefatos_itens_e_cadernos_integridade_e_paridade_pkg_web() -> None:
    manifest = json.loads(ENEM_MANIFEST.read_text(encoding="utf-8"))
    for key, web_path, pkg_path in (
        ("items", ITENS_WEB_GZ, ITENS_PKG_GZ),
        ("cadernos", CADERNOS_WEB_GZ, CADERNOS_PKG_GZ),
    ):
        assert web_path.exists()
        assert pkg_path.exists()
        web_bytes = web_path.read_bytes()
        assert web_bytes == pkg_path.read_bytes()
        meta = manifest["artefatos"][key]
        assert hashlib.sha256(web_bytes).hexdigest() == meta["sha256"]
        assert len(web_bytes) == meta["size_bytes_gzip"]

    itens_data = load_enem_itens()
    cad_data = load_enem_cadernos()
    assert_zero_pii(itens_data, context="enem-itens-2023-2025.json.gz")
    _assert_zero_copyright(itens_data, context="enem-itens-2023-2025.json.gz")
    assert_zero_pii(cad_data, context="enem-cadernos-2023-2025.json.gz")
    _assert_zero_copyright(cad_data, context="enem-cadernos-2023-2025.json.gz")

    min_n = itens_data["min_group_n"]
    assert min_n >= 10
    for yr_data in itens_data["anos"].values():
        for item in yr_data["itens"]:
            if item.get("suppressed") is True:
                assert item.get("n_respostas") is None
                continue
            for band in item.get("faixas", {}).values():
                if band.get("suppressed") is True:
                    assert band.get("n") is None
                    assert band.get("pct") is None
                else:
                    assert band["n"] >= min_n


def test_autopsia_real_2023_2024_2025_lc_anulados_e_zero_acertos() -> None:
    # 2023 CH (sem anulados)
    resp_ch = _build_answers(2023, "CH", "1191")
    res_ch = executar_autopsia_prova(2023, "CH", "1191", resp_ch)
    assert res_ch.ano == 2023
    assert res_ch.area == "CH"
    assert res_ch.cor == "AZUL"
    assert res_ch.acertos == 45
    assert res_ch.itens_validos == 45
    assert res_ch.itens_anulados == 0
    assert res_ch.erros == []
    assert res_ch.cards_sm2 == []
    assert res_ch.nota_zero_copyright == NOTA_ZERO_COPYRIGHT_AUTOPSIA

    # 2024 LC Inglês (tp_lingua='0') e Espanhol (tp_lingua='1')
    resp_lc_en = _build_answers(2024, "LC", "1353", tp_lingua="0")
    resp_lc_es = _build_answers(2024, "LC", "1353", tp_lingua="1")
    res_lc_en = executar_autopsia_prova(2024, "LC", "1353", resp_lc_en, tp_lingua="0")
    res_lc_es = executar_autopsia_prova(2024, "LC", "1353", resp_lc_es, tp_lingua="1")
    assert res_lc_en.tp_lingua == "0"
    assert res_lc_es.tp_lingua == "1"
    assert res_lc_en.itens_anulados == 1
    assert res_lc_en.acertos == res_lc_en.itens_validos
    assert res_lc_es.acertos == res_lc_es.itens_validos

    # 2025 CN com espaços/quebras e itens anulados
    resp_cn_raw = _build_answers(2025, "CN", "1483")
    resp_cn_spaced = "\n".join(resp_cn_raw[i : i + 9] for i in range(0, 45, 9))
    res_cn = executar_autopsia_prova(2025, "CN", "1483", resp_cn_spaced)
    assert res_cn.itens_anulados == 3
    assert res_cn.itens_validos == 42
    assert res_cn.acertos == 42

    # 0 acertos -> nota_estimada == 0.0 e theta_hat is None
    resp_zero = _build_answers(2025, "CH", "1447", all_wrong=True)
    res_zero = executar_autopsia_prova(2025, "CH", "1447", resp_zero)
    assert res_zero.acertos == 0
    assert res_zero.theta_hat is None
    assert res_zero.nota_estimada == 0.0
    assert res_zero.faixa_nota_estimada is None
    assert len(res_zero.top5_erros) == 5


def test_detector_pegadinha_classica_mt_2025_co_item_141568() -> None:
    resp = _build_answers(2025, "MT", "1471", overrides_by_co_item={141568: "A"})
    res = executar_autopsia_prova(2025, "MT", "1471", resp)
    assert res.itens_anulados == 2
    assert res.itens_validos == 43
    assert res.acertos == 42
    assert res.nota_estimada == 926.9
    assert res.curva_ano_ref == 2025
    assert res.posicao_vs_faixa == "abaixo_p10"
    assert res.total_pegadinhas == 1
    assert len(res.top5_erros) == 1

    err = res.top5_erros[0]
    assert err.co_item == 141568
    assert err.posicao == 140
    assert err.habilidade == "H18"
    assert err.gabarito == "E"
    assert err.resposta == "A"
    assert err.nota_com_acerto == 967.7
    assert err.delta_se_acertar == 40.8
    assert err.faixa_distrator == "600-700"
    assert err.distrator_principal == "A"
    assert err.distrator_principal_pct == 57.84
    assert err.pegadinha_classica is True

    # Marcando '.' (branco), não dispara pegadinha clássica
    resp_branco = _build_answers(2025, "MT", "1471", overrides_by_co_item={141568: "."})
    res_branco = executar_autopsia_prova(2025, "MT", "1471", resp_branco)
    assert res_branco.total_pegadinhas == 0
    assert res_branco.top5_erros[0].pegadinha_classica is False
    assert res_branco.top5_erros[0].faixa_distrator is None


def test_exportacao_cards_sm2_zero_copyright_e_zero_pii() -> None:
    resp = _build_answers(2025, "MT", "1471", overrides_by_co_item={141568: "A"})
    res = executar_autopsia_prova(2025, "MT", "1471", resp)
    assert len(res.cards_sm2) == 1
    card = res.cards_sm2[0]
    assert isinstance(card, CardErroSm2Export)
    dumped = card.model_dump()
    assert sorted(dumped.keys()) == [
        "area",
        "b",
        "co_item",
        "co_prova",
        "custo_coerencia_pts",
        "gabarito",
        "habilidade",
        "id",
        "pegadinha",
        "posicao",
        "resposta_marcada",
        "year",
    ]
    assert dumped["id"] == "enem-2025-mt-1471-q140"
    assert dumped["pegadinha"] is True
    assert_zero_pii(dumped, context="cards_sm2")
    _assert_zero_copyright(dumped, context="cards_sm2")


def test_autopsia_validacoes_negativas_e_suppressed() -> None:
    valid_mt = _build_answers(2025, "MT", "1471")
    with pytest.raises(ValueError):
        executar_autopsia_prova(2025, "MT", "99999", valid_mt)
    with pytest.raises(ValueError):
        executar_autopsia_prova(2025, "CH", "1471", valid_mt)
    with pytest.raises(ValueError):
        executar_autopsia_prova(2025, "MT", "1471", "ABCDE")
    with pytest.raises(ValueError):
        executar_autopsia_prova(2025, "MT", "1471", "Z" + valid_mt[1:])
    with pytest.raises(ValueError):
        executar_autopsia_prova(2024, "LC", "1353", valid_mt)
    with pytest.raises(ValueError):
        executar_autopsia_prova(2025, "MT", "1471", valid_mt, tp_lingua="0")
    with pytest.raises(ValueError):
        executar_autopsia_prova(True, "MT", "1471", valid_mt)
    with pytest.raises(ValueError):
        executar_autopsia_prova(2024, "LC", "1353", valid_mt, tp_lingua=True)
    with pytest.raises(ValueError):
        executar_autopsia_prova(2025, "MT", True, valid_mt)

    # Faixa 600-700 suprimida ou com n < 10 não vaza dados nem marca pegadinha
    raw_itens = json.loads(json.dumps(load_enem_itens()))
    for entry in raw_itens["anos"]["2025"]["itens"]:
        if entry["area"] == "MT" and entry["co_item"] == 141568:
            entry["faixas"]["600-700"] = {"n": None, "suppressed": True, "pct": None}
    resp = _build_answers(2025, "MT", "1471", overrides_by_co_item={141568: "A"})
    res_sup = executar_autopsia_prova(2025, "MT", "1471", resp, data=raw_itens)
    assert res_sup.total_pegadinhas == 0
    assert res_sup.top5_erros[0].faixa_distrator is None
    assert res_sup.top5_erros[0].pegadinha_classica is False
    assert res_sup.top5_erros[0].distrator_principal is None

    # n=9 (< 10) também é ignorado
    for entry in raw_itens["anos"]["2025"]["itens"]:
        if entry["area"] == "MT" and entry["co_item"] == 141568:
            entry["faixas"]["600-700"] = {
                "n": 9,
                "pct": {"A": 90.0, "B": 0.0, "C": 0.0, "D": 0.0, "E": 10.0, ".": 0.0, "*": 0.0},
            }
    res_low_n = executar_autopsia_prova(2025, "MT", "1471", resp, data=raw_itens)
    assert res_low_n.total_pegadinhas == 0
    assert res_low_n.top5_erros[0].pegadinha_classica is False


def test_ui_sw_loaders_e_sem_dependencias_pesadas() -> None:
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert 'id="form-tri-autopsia"' in html
    assert 'id="autopsia-respostas" data-no-persist="true"' in html
    assert 'id="tri-autopsia-result"' in html
    assert 'for="autopsia-caderno"' in html

    sw = (ROOT / "web" / "sw.js").read_text(encoding="utf-8")
    assert 'const CACHE_NAME = "estudante-br-v0.12.1-eco1-autopsia1";' in sw
    assert '"./js/tri-autopsia.js"' in sw
    assert '"./data/enem-itens-2023-2025.json.gz"' in sw
    assert '"./data/enem-cadernos-2023-2025.json.gz"' in sw

    loaders = (ROOT / "web" / "js" / "app" / "loaders.js").read_text(encoding="utf-8")
    assert '"tri-autopsia": () => import("../tri-autopsia.js")' in loaders

    for mod in ("numpy", "pandas", "scipy", "duckdb", "openpyxl"):
        assert mod not in sys.modules


def test_autopsia_python_js_exact_parity() -> None:
    itens_data = load_enem_itens()
    cad_data = load_enem_cadernos()
    curvas_data = load_enem_tri_curvas_detail()

    py_cads = [c.model_dump(mode="json") for c in listar_cadernos_disponiveis(2025, "MT")]
    resp_mt = _build_answers(2025, "MT", "1471", overrides_by_co_item={141568: "A"})
    resp_lc_en = _build_answers(2024, "LC", "1353", tp_lingua="0")
    resp_lc_es = _build_answers(2024, "LC", "1353", tp_lingua="1")

    py_mt = executar_autopsia_prova(
        2025,
        "MT",
        "1471",
        resp_mt,
        data=itens_data,
        cadernos_data=cad_data,
        curvas_data=curvas_data,
    ).model_dump(mode="json")
    py_lc_en = executar_autopsia_prova(
        2024,
        "LC",
        "1353",
        resp_lc_en,
        tp_lingua="0",
        data=itens_data,
        cadernos_data=cad_data,
        curvas_data=curvas_data,
    ).model_dump(mode="json")
    py_lc_es = executar_autopsia_prova(
        2024,
        "LC",
        "1353",
        resp_lc_es,
        tp_lingua="1",
        data=itens_data,
        cadernos_data=cad_data,
        curvas_data=curvas_data,
    ).model_dump(mode="json")

    payload = {
        "itens_data": itens_data,
        "cad_data": cad_data,
        "curvas_data": curvas_data,
        "resp_mt": resp_mt,
        "resp_lc_en": resp_lc_en,
        "resp_lc_es": resp_lc_es,
    }
    js_out = _run_node_json(
        """
import assert from "node:assert/strict";
import fs from "node:fs";
import { executarAutopsiaProva, listarCadernosDisponiveis } from "./web/js/tri-autopsia.js";

const p = JSON.parse(fs.readFileSync(0, "utf8"));
const opts = { data: p.itens_data, cadernos_data: p.cad_data, curvas_data: p.curvas_data };

assert.throws(() => executarAutopsiaProva(2025, "MT", "99999", p.resp_mt, opts));
assert.throws(() => executarAutopsiaProva(2024, "LC", "1353", p.resp_lc_en, opts));
assert.throws(() => executarAutopsiaProva(true, "MT", "1471", p.resp_mt, opts));
assert.throws(() => executarAutopsiaProva(2025, "MT", "1471", "ABCDE", opts));

console.log(JSON.stringify({
  cads: listarCadernosDisponiveis(2025, "MT", p.cad_data),
  mt: executarAutopsiaProva(2025, "MT", "1471", p.resp_mt, opts),
  lc_en: executarAutopsiaProva(2024, "LC", "1353", p.resp_lc_en, { ...opts, tp_lingua: "0" }),
  lc_es: executarAutopsiaProva(2024, "LC", "1353", p.resp_lc_es, { ...opts, tp_lingua: "1" }),
}));
""",
        payload,
    )

    assert js_out["cads"] == py_cads
    assert js_out["mt"] == py_mt
    assert js_out["lc_en"] == py_lc_en
    assert js_out["lc_es"] == py_lc_es
