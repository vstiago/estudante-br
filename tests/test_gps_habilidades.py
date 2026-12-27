"""Testes do GPS de Habilidades (H1-H30), Fadiga e Inglês vs. Espanhol (Issue #92)."""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from etl.schema import assert_zero_pii
from etl.validate_catalogs import _assert_zero_copyright, validate_enem_artifacts

from estudante_br.estudo import (
    NOTA_METODOLOGICA_LINGUA,
    classificar_faixa_nota_enem,
    diagnosticar_habilidades_enem,
    load_enem_habilidades,
    obter_estrategia_prova,
)

ROOT = Path(__file__).resolve().parent.parent
WEB_DATA = ROOT / "web" / "data"
PKG_CAT = ROOT / "src" / "estudante_br" / "data" / "catalogs"
ENEM_MANIFEST = WEB_DATA / "enem-manifest.json"
SKILLS_WEB_GZ = WEB_DATA / "enem-habilidades.json.gz"
SKILLS_PKG_GZ = PKG_CAT / "enem-habilidades.json.gz"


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


def test_enem_habilidades_empacotado_sha256_zero_pii_e_zero_copyright() -> None:
    assert SKILLS_WEB_GZ.exists()
    assert SKILLS_PKG_GZ.exists()
    web_bytes = SKILLS_WEB_GZ.read_bytes()
    pkg_bytes = SKILLS_PKG_GZ.read_bytes()
    assert pkg_bytes == web_bytes

    manifest = json.loads(ENEM_MANIFEST.read_text(encoding="utf-8"))
    skills_meta = manifest["artefatos"]["skills"]
    assert hashlib.sha256(web_bytes).hexdigest() == skills_meta["sha256"]
    assert len(web_bytes) == skills_meta["size_bytes_gzip"]
    assert skills_meta["size_bytes_raw"] == 34_438
    assert skills_meta["count"] == 120

    summary = validate_enem_artifacts(ENEM_MANIFEST, root_dir=ROOT)
    assert summary["verified_artifacts"] == 7
    assert summary["total_gzip_bytes"] == 240_473
    assert summary["total_gzip_bytes"] < 409_600

    pkg_data = load_enem_habilidades()
    web_data = load_enem_habilidades(SKILLS_WEB_GZ)
    assert pkg_data == web_data
    assert_zero_pii(pkg_data, context="enem-habilidades.json.gz")
    _assert_zero_copyright(pkg_data, context="enem-habilidades.json.gz")
    assert pkg_data["min_group_n"] >= 10
    assert pkg_data["anos"] == [2023, 2024, 2025]
    assert len(pkg_data["habilidades"]) == 120

    for areas_map in pkg_data["fadiga_por_ano"].values():
        for blocks in areas_map.values():
            for blk in blocks:
                if blk.get("suppressed") is True:
                    assert blk.get("n") is None
                else:
                    assert blk["n"] >= 10

    for langs in pkg_data["comparativo_lingua_lc"]["por_ano"].values():
        for entry in langs.values():
            if entry.get("suppressed") is True:
                assert entry.get("n") is None
            else:
                assert entry["n"] >= 10


def test_diagnostico_habilidades_reais_ordenacao_e_mesma_faixa() -> None:
    cn = diagnosticar_habilidades_enem("CN", 600, 750, limite=10)
    assert cn.area == "CN"
    assert cn.faixa_atual == "600-700"
    assert cn.faixa_alvo == "700-800"
    assert cn.faixa_alvo_ajustada is False
    assert cn.aviso_faixa is None
    assert cn.total_avaliadas == 30
    assert cn.habilidades_suprimidas == 0
    assert len(cn.habilidades) == 10
    assert cn.habilidades[0].habilidade == "H26"
    assert cn.habilidades[0].delta_pp == pytest.approx(41.54)
    assert cn.habilidades[0].frequencia_total == 9
    assert cn.habilidades[0].b_medio is not None
    keys_cn = [(-h.delta_pp, -h.frequencia_total, h.co_habilidade) for h in cn.habilidades]
    assert keys_cn == sorted(keys_cn)

    lc = diagnosticar_habilidades_enem("lc", 520, 650, limite=5)
    assert lc.area == "LC"
    assert lc.faixa_atual == "500-600"
    assert lc.faixa_alvo == "600-700"
    assert len(lc.habilidades) == 5
    assert lc.habilidades[0].habilidade == "H27"
    assert lc.habilidades[0].delta_pp == pytest.approx(39.14)

    mt = diagnosticar_habilidades_enem("MT", 550, 750, limite=30)
    assert mt.faixa_atual == "500-600"
    assert mt.faixa_alvo == "700-800"
    assert len(mt.habilidades) == 30
    assert mt.habilidades[0].habilidade == "H11"
    assert mt.habilidades[0].delta_pp == pytest.approx(51.19)

    # Mesma faixa abaixo de 800 avança para o próximo degrau
    same_band = diagnosticar_habilidades_enem("MT", 610, 680, limite=5)
    assert same_band.faixa_atual == "600-700"
    assert same_band.faixa_alvo == "700-800"
    assert same_band.faixa_alvo_ajustada is True
    assert same_band.aviso_faixa is not None

    # Fronteiras de classificação
    assert classificar_faixa_nota_enem(0) == "<500"
    assert classificar_faixa_nota_enem(499.9) == "<500"
    assert classificar_faixa_nota_enem(500) == "500-600"
    assert classificar_faixa_nota_enem(600) == "600-700"
    assert classificar_faixa_nota_enem(700) == "700-800"
    assert classificar_faixa_nota_enem(800) == "800+"
    assert classificar_faixa_nota_enem(1000) == "800+"


def test_estrategia_prova_fadiga_e_comparativo_lingua() -> None:
    est = obter_estrategia_prova()
    assert est.anos == [2023, 2024, 2025]
    assert est.min_group_n == 10
    assert "autosseleção" in est.nota_metodologica.lower()
    assert "não vantagem causal" in est.nota_metodologica.lower()

    for yr in ("2023", "2024", "2025"):
        assert yr in est.fadiga_por_ano
        for area in ("LC", "CH", "CN", "MT"):
            blocks = est.fadiga_por_ano[yr][area]
            assert [b.bloco for b in blocks] == ["1-15", "16-30", "31-45"]
            assert all(not b.suppressed and b.n is not None and b.n >= 10 for b in blocks)
        # CH e MT aumentam brancos do primeiro para o último terço em todos os anos
        for area in ("CH", "MT"):
            b1, _b2, b3 = est.fadiga_por_ano[yr][area]
            assert b1.pct_branco is not None and b3.pct_branco is not None
            assert b3.pct_branco > b1.pct_branco

        langs = est.comparativo_lingua_lc[yr]
        assert list(langs.keys()) == ["Inglês", "Espanhol"]
        assert langs["Inglês"].tp_lingua == "0"
        assert langs["Espanhol"].tp_lingua == "1"
        assert langs["Inglês"].n is not None and langs["Inglês"].n >= 10
        assert langs["Espanhol"].n is not None and langs["Espanhol"].n >= 10
        assert langs["Inglês"].media_nota_lc is not None
        assert langs["Espanhol"].media_nota_lc is not None


def test_validacoes_estritas_e_celulas_suprimidas() -> None:
    # nota_alvo <= nota_atual
    with pytest.raises(ValueError, match="estritamente maior"):
        diagnosticar_habilidades_enem("MT", 700, 700)
    with pytest.raises(ValueError, match="estritamente maior"):
        diagnosticar_habilidades_enem("MT", 750, 650)

    # Ambas na faixa máxima 800+
    with pytest.raises(ValueError, match="800\\+"):
        diagnosticar_habilidades_enem("MT", 810, 850)

    # Área inválida
    for bad_area in ("XX", "", 123, None):
        with pytest.raises(ValueError):
            diagnosticar_habilidades_enem(bad_area, 500, 600)  # type: ignore[arg-type]

    # Notas inválidas: bool, NaN, Inf, fora de [0, 1000]
    for bad_nota in (True, False, math.nan, math.inf, -math.inf, -1, 1001, "600"):
        with pytest.raises(ValueError):
            diagnosticar_habilidades_enem("MT", bad_nota, 700)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            diagnosticar_habilidades_enem("MT", 500, bad_nota)  # type: ignore[arg-type]

    # Limite inválido
    for bad_lim in (0, -5, 31, True, False, 10.5, "10"):
        with pytest.raises(ValueError):
            diagnosticar_habilidades_enem("MT", 500, 700, limite=bad_lim)  # type: ignore[arg-type]

    # min_group_n inválido
    with pytest.raises(ValueError):
        diagnosticar_habilidades_enem("MT", 500, 700, data={"min_group_n": True, "habilidades": []})
    with pytest.raises(ValueError):
        diagnosticar_habilidades_enem("MT", 500, 700, data={"min_group_n": 9, "habilidades": []})

    # Supressão em habilidades, fadiga e comparativo de línguas + fallback de nota metodológica
    synthetic: dict[str, Any] = {
        "min_group_n": 10,
        "anos": [2025],
        "habilidades": [
            {
                "area": "MT",
                "co_habilidade": 1,
                "frequencia_total": 5,
                "frequencia_por_ano": {"2025": 5},
                "a_medio": 1.2,
                "b_medio": 0.8,
                "c_medio": 0.2,
                "taxa_acerto_por_faixa": {"500-600": None, "700-800": 70.0},
            },
            {
                "area": "MT",
                "co_habilidade": 2,
                "frequencia_total": 8,
                "frequencia_por_ano": {"2025": 8},
                "a_medio": 1.5,
                "b_medio": 1.1,
                "c_medio": 0.18,
                "taxa_acerto_por_faixa": {"500-600": 25.0, "700-800": {"suppressed": True}},
            },
            {
                "area": "MT",
                "co_habilidade": 3,
                "frequencia_total": 12,
                "frequencia_por_ano": {"2025": 12},
                "a_medio": 1.4,
                "b_medio": 0.9,
                "c_medio": 0.19,
                "taxa_acerto_por_faixa": {"500-600": 30.0, "700-800": 62.5},
            },
        ],
        "fadiga_por_ano": {
            "2025": {
                "MT": [
                    {"bloco": "31-45", "n": 9, "pct_branco": 5.0, "pct_dupla": 0.1},
                    {"bloco": "1-15", "n": 100, "pct_branco": 0.4, "pct_dupla": 0.05},
                    {"bloco": "16-30", "suppressed": True, "n": None, "pct_branco": None},
                ]
            }
        },
        "comparativo_lingua_lc": {
            "nota_metodologica": "",
            "por_ano": {
                "2025": {
                    "Espanhol": {"tp_lingua": "1", "n": 5, "media_nota_lc": 500.0},
                    "Inglês": {"tp_lingua": "0", "n": 100, "media_nota_lc": 540.0},
                }
            },
        },
    }
    diag_sup = diagnosticar_habilidades_enem("MT", 550, 750, data=synthetic)
    assert diag_sup.total_avaliadas == 1
    assert diag_sup.habilidades_suprimidas == 2
    assert [h.habilidade for h in diag_sup.habilidades] == ["H3"]
    assert diag_sup.habilidades[0].delta_pp == 32.5

    est_sup = obter_estrategia_prova(data=synthetic)
    assert est_sup.nota_metodologica == NOTA_METODOLOGICA_LINGUA
    blocks = est_sup.fadiga_por_ano["2025"]["MT"]
    assert [b.bloco for b in blocks] == ["1-15", "16-30", "31-45"]
    assert blocks[0].suppressed is False and blocks[0].n == 100
    assert blocks[1].suppressed is True and blocks[1].pct_branco is None
    assert blocks[2].suppressed is True and blocks[2].n is None and blocks[2].pct_branco is None

    esp = est_sup.comparativo_lingua_lc["2025"]["Espanhol"]
    ing = est_sup.comparativo_lingua_lc["2025"]["Inglês"]
    assert esp.suppressed is True and esp.n is None and esp.media_nota_lc is None
    assert ing.suppressed is False and ing.n == 100 and ing.media_nota_lc == 540.0

    # Boolean em n deve falhar fechado
    bad_bool_n = json.loads(json.dumps(synthetic))
    bad_bool_n["fadiga_por_ano"]["2025"]["MT"][1]["n"] = True
    with pytest.raises(ValueError):
        obter_estrategia_prova(data=bad_bool_n)


def test_gps_ui_sw_loaders_e_sem_deps_pesadas() -> None:
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    assert 'id="tri-gps-details"' in html
    assert 'id="form-tri-gps"' in html
    assert 'id="gps-area"' in html
    assert 'id="gps-nota-atual"' in html
    assert 'id="gps-nota-alvo"' in html
    assert 'id="gps-limite"' in html
    assert 'id="gps-estrategia-ano"' in html
    assert 'id="tri-gps-result"' in html
    assert 'id="tri-estrategia-result"' in html

    ui_js = (ROOT / "web" / "js" / "app" / "ui-redacao-estudo.js").read_text(encoding="utf-8")
    assert "void initTriAutopsia(app);" in ui_js
    assert "void initTriGps(app);" in ui_js
    assert "app._autopsiaSyncSeq = (app._autopsiaSyncSeq || 0) + 1;" in ui_js
    assert 'role="note"' in ui_js
    assert '<caption class="sr-only">' in ui_js
    assert "export async function runTriGps(app)" in ui_js
    assert "export async function renderTriEstrategia(app)" in ui_js

    state_js = (ROOT / "web" / "js" / "app" / "state-forms.js").read_text(encoding="utf-8")
    assert "app.lastGpsResult = null" in state_js
    assert '$("tri-gps-result")' in state_js

    gps_js = (ROOT / "web" / "js" / "tri-habilidades.js").read_text(encoding="utf-8")
    assert gps_js.startswith("// @ts-check")
    assert "new Blob([/** @type {BlobPart} */ (uint8Array)])" in gps_js

    sw = (ROOT / "web" / "sw.js").read_text(encoding="utf-8")
    assert 'const CACHE_NAME = "estudante-br-v0.12.1-eco1-gps1";' in sw
    assert '"./js/tri-habilidades.js"' in sw
    assert '"./data/enem-habilidades.json.gz"' in sw

    loaders = (ROOT / "web" / "js" / "app" / "loaders.js").read_text(encoding="utf-8")
    assert '"tri-habilidades": () => import("../tri-habilidades.js")' in loaders

    for mod in ("numpy", "pandas", "scipy", "duckdb", "openpyxl"):
        assert mod not in sys.modules


def test_gps_habilidades_python_js_exact_parity() -> None:
    raw = load_enem_habilidades()
    py_cn = diagnosticar_habilidades_enem("CN", 600, 750, limite=10, data=raw).model_dump(
        mode="json"
    )
    py_lc = diagnosticar_habilidades_enem("LC", 520, 650, limite=10, data=raw).model_dump(
        mode="json"
    )
    py_mt = diagnosticar_habilidades_enem("MT", 550, 750, limite=10, data=raw).model_dump(
        mode="json"
    )
    py_same = diagnosticar_habilidades_enem("MT", 610, 680, limite=5, data=raw).model_dump(
        mode="json"
    )
    py_est = obter_estrategia_prova(data=raw).model_dump(mode="json")

    js_out = _run_node_json(
        """
import assert from "node:assert/strict";
import fs from "node:fs";
import {
  classificarFaixaNotaEnem,
  diagnosticarHabilidadesEnem,
  obterEstrategiaProva,
} from "./web/js/tri-habilidades.js";

const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const data = payload.data;

assert.throws(() => diagnosticarHabilidadesEnem("MT", 700, 700, { data }));
assert.throws(() => diagnosticarHabilidadesEnem("MT", 750, 650, { data }));
assert.throws(() => diagnosticarHabilidadesEnem("MT", 810, 850, { data }));
assert.throws(() => diagnosticarHabilidadesEnem("XX", 500, 700, { data }));
assert.throws(() => diagnosticarHabilidadesEnem("MT", true, 700, { data }));
assert.throws(() => diagnosticarHabilidadesEnem("MT", NaN, 700, { data }));
assert.throws(() => diagnosticarHabilidadesEnem("MT", Infinity, 700, { data }));
assert.throws(() => diagnosticarHabilidadesEnem("MT", -1, 700, { data }));
assert.throws(() => diagnosticarHabilidadesEnem("MT", 500, 1001, { data }));
assert.throws(() => diagnosticarHabilidadesEnem("MT", 500, 700, { limite: 0, data }));
assert.throws(() => diagnosticarHabilidadesEnem("MT", 500, 700, { limite: 31, data }));
assert.throws(() => diagnosticarHabilidadesEnem("MT", 500, 700, { limite: true, data }));
assert.throws(() => diagnosticarHabilidadesEnem("MT", 500, 700, {
  data: { min_group_n: true, habilidades: [] },
}));
assert.equal(classificarFaixaNotaEnem(499.9), "<500");
assert.equal(classificarFaixaNotaEnem(800), "800+");

console.log(JSON.stringify({
  cn: diagnosticarHabilidadesEnem("CN", 600, 750, { limite: 10, data }),
  lc: diagnosticarHabilidadesEnem("LC", 520, 650, { limite: 10, data }),
  mt: diagnosticarHabilidadesEnem("MT", 550, 750, { limite: 10, data }),
  same: diagnosticarHabilidadesEnem("MT", 610, 680, { limite: 5, data }),
  est: obterEstrategiaProva(data),
}));
""",
        {"data": raw},
    )

    assert js_out["cn"] == py_cn
    assert js_out["lc"] == py_lc
    assert js_out["mt"] == py_mt
    assert js_out["same"] == py_same
    assert js_out["est"] == py_est
