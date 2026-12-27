"""Testes da UI, exportação web e paridade Python/JS de Redação 2025 (#95 / WBS 19.4.2)."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from etl.schema import assert_zero_pii
from etl.validate_catalogs import _assert_zero_copyright

from estudante_br.estudo.redacao import (
    comparar_gargalos_redacao,
    load_redacao_2025_estatisticas,
    obter_estatisticas_nota_zero,
)

ROOT = Path(__file__).resolve().parent.parent
PARAMS_JSON = ROOT / "web" / "data" / "params.json"
INDEX_HTML = ROOT / "web" / "index.html"
REDACAO_JS = ROOT / "web" / "js" / "redacao.js"
UI_REDACAO_JS = ROOT / "web" / "js" / "app" / "ui-redacao-estudo.js"
SHARE_CARD_JS = ROOT / "web" / "js" / "share-card.js"
REPORT_ACTIONS_JS = ROOT / "web" / "js" / "app" / "report-actions.js"
SW_JS = ROOT / "web" / "sw.js"


def test_params_json_exporta_redacao_2025_estatisticas_lf_e_zero_pii() -> None:
    assert PARAMS_JSON.exists()
    raw_bytes = PARAMS_JSON.read_bytes()
    assert b"\r\n" not in raw_bytes

    payload = json.loads(raw_bytes.decode("utf-8"))
    assert "redacao_2025_estatisticas" in payload
    exported = payload["redacao_2025_estatisticas"]
    expected = load_redacao_2025_estatisticas().model_dump(mode="json")
    assert exported == expected

    compact_size = len(json.dumps(exported, separators=(",", ":"), ensure_ascii=False).encode())
    assert compact_size < 4_096

    assert_zero_pii(exported, context="params.json:redacao_2025_estatisticas")
    _assert_zero_copyright(exported, context="params.json:redacao_2025_estatisticas")


@pytest.mark.skipif(shutil.which("node") is None, reason="node indisponível no ambiente local")
def test_redacao_js_paridade_python_js_gargalos_e_nota_zero() -> None:
    stats = load_redacao_2025_estatisticas()
    stats_dict = stats.model_dump(mode="json")

    casos: list[dict[str, Any]] = [
        {"nome": "560", "scores": {"C1": 120, "C2": 120, "C3": 120, "C4": 120, "C5": 80}},
        {"nome": "720", "scores": {"C1": 160, "C2": 160, "C3": 120, "C4": 160, "C5": 120}},
        {"nome": "920", "scores": {"C1": 200, "C2": 200, "C3": 160, "C4": 160, "C5": 200}},
        {"nome": "960", "scores": {"C1": 160, "C2": 200, "C3": 200, "C4": 200, "C5": 200}},
        {"nome": "1000", "scores": {"C1": 200, "C2": 200, "C3": 200, "C4": 200, "C5": 200}},
        {"nome": "seq_720", "scores": [160, 160, 120, 160, 120]},
    ]

    # Caso sintético para testar desempate exato (gap, nota_simulada, C1..C5)
    tie_stats_dict = json.loads(json.dumps(stats_dict))
    for item in tie_stats_dict["gargalos_por_faixa"]:
        if item["faixa"] == "700-800":
            item["media_c1"] = 140.0
            item["media_c2"] = 180.0
            item["media_c3"] = 140.0
            item["media_c4"] = 150.0
            item["media_c5"] = 150.0
    tie_scores = {"C1": 120, "C2": 160, "C3": 120, "C4": 160, "C5": 160}

    expected_casos = [
        comparar_gargalos_redacao(c["scores"], stats=stats).model_dump(mode="json") for c in casos
    ]
    from estudante_br.estudo.redacao import RedacaoEstatisticas2025

    expected_tie = comparar_gargalos_redacao(
        tie_scores,
        stats=RedacaoEstatisticas2025.model_validate(tie_stats_dict),
    ).model_dump(mode="json")

    expected_zero_default = [
        row.model_dump(mode="json") for row in obter_estatisticas_nota_zero(stats=stats)
    ]
    expected_zero_all = [
        row.model_dump(mode="json")
        for row in obter_estatisticas_nota_zero(
            incluir_sem_problemas=True,
            incluir_ausente=True,
            stats=stats,
        )
    ]

    js_script = """
import fs from "node:fs";
import { compararGargalosRedacao, obterEstatisticasNotaZero } from "./web/js/redacao.js";
import { formatRedacaoGargaloCardLine } from "./web/js/share-card.js";

const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const out = {
  casos: payload.casos.map((c) => compararGargalosRedacao(c.scores, payload.stats)),
  tie: compararGargalosRedacao(payload.tie_scores, payload.tie_stats),
  zero_default: obterEstatisticasNotaZero(payload.stats),
  zero_all: obterEstatisticasNotaZero(payload.stats, {
    incluir_sem_problemas: true,
    incluir_ausente: true,
  }),
  card_720: formatRedacaoGargaloCardLine(
    compararGargalosRedacao(payload.casos[1].scores, payload.stats),
  ),
  card_1000: formatRedacaoGargaloCardLine(
    compararGargalosRedacao(payload.casos[4].scores, payload.stats),
  ),
  card_acima: formatRedacaoGargaloCardLine({
    ano_referencia: 2025,
    proxima_faixa: "700-800",
    teto_atingido: false,
    gargalo_principal: { codigo: "C3", gap_vs_referencia: 5.5 },
  }),
};
console.log(JSON.stringify(out));
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", js_script],
        cwd=ROOT,
        input=json.dumps(
            {
                "stats": stats_dict,
                "casos": casos,
                "tie_scores": tie_scores,
                "tie_stats": tie_stats_dict,
            }
        ),
        text=True,
        capture_output=True,
        check=True,
    )
    js_out = json.loads(proc.stdout)

    assert js_out["casos"] == expected_casos
    assert js_out["casos"][4]["teto_atingido"] is True
    assert js_out["casos"][4]["gargalo_principal"] is None
    assert js_out["tie"] == expected_tie
    assert js_out["tie"]["gargalo_principal"]["codigo"] == "C1"
    assert js_out["zero_default"] == expected_zero_default
    assert js_out["zero_all"] == expected_zero_all
    assert any(
        r["codigo"] == "ausente" and r["pct_sobre_avaliadas"] is None for r in js_out["zero_all"]
    )
    assert js_out["card_720"].startswith("Gargalo ENEM 2025: ")
    assert js_out["card_1000"] == "ENEM 2025: teto atingido (1000/1000)"
    assert js_out["card_acima"] == "Acima da média 700\u2013800"


def test_redacao_ui_smoke_checks_zero_pii_acessibilidade_e_sw() -> None:
    index_txt = INDEX_HTML.read_text(encoding="utf-8")
    rascunho_match = re.search(r"<textarea[^>]*id=\"redacao-rascunho\"[^>]*>", index_txt, re.S)
    assert rascunho_match is not None
    assert 'data-no-persist="true"' in rascunho_match.group(0)

    redacao_js_txt = REDACAO_JS.read_text(encoding="utf-8")
    assert "export function compararGargalosRedacao(" in redacao_js_txt
    assert "export function obterEstatisticasNotaZero(" in redacao_js_txt
    assert "REDACAO_COMPETENCIAS_ORDEM" in redacao_js_txt
    assert "FAIXAS_REDACAO_ORDEM" in redacao_js_txt

    ui_txt = UI_REDACAO_JS.read_text(encoding="utf-8")
    assert "compararGargalosRedacao" in ui_txt
    assert "obterEstatisticasNotaZero" in ui_txt
    assert "app.paramsData?.redacao_2025_estatisticas ?? null" in ui_txt
    assert '<caption class="sr-only">' in ui_txt
    assert 'scope="col"' in ui_txt
    assert 'scope="row"' in ui_txt
    assert "|AV1 \u2212 AV2| &gt; 80" in ui_txt
    assert "AV4 é subconjunto de AV3" in ui_txt
    assert "Gargalo principal" in ui_txt
    assert "teto atingido" in ui_txt
    assert "data-redacao-card-summary" in ui_txt
    assert "localStorage" not in ui_txt

    share_txt = SHARE_CARD_JS.read_text(encoding="utf-8")
    assert "export function formatRedacaoGargaloCardLine(" in share_txt
    assert "redacao-rascunho" not in share_txt
    assert "texto_rascunho" not in share_txt

    report_txt = REPORT_ACTIONS_JS.read_text(encoding="utf-8")
    assert 'slug === "redacao"' in report_txt
    assert 'slug !== "redacao"' in report_txt
    assert "data-redacao-card-summary" in report_txt
    assert "redacao-rascunho" not in report_txt
    assert "texto_rascunho" not in report_txt

    sw_txt = SW_JS.read_text(encoding="utf-8")
    assert 'const CACHE_NAME = "estudante-br-v0.12.1-eco1-red1";' in sw_txt
