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
    RedacaoEstatisticas2025,
    comparar_gargalos_redacao,
    load_redacao_2025_estatisticas,
    obter_estatisticas_nota_zero,
)

ROOT = Path(__file__).resolve().parent.parent
PARAMS_JSON = ROOT / "web" / "data" / "params.json"
INDEX_HTML = ROOT / "web" / "index.html"
STYLES_CSS = ROOT / "web" / "styles.css"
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


def _build_tie_and_round_fixtures(
    stats_dict: dict[str, Any],
) -> tuple[dict[str, int], dict[str, Any], dict[str, int], dict[str, Any]]:
    # Caso sintético para testar desempate exato (gap, nota_simulada, C1..C5).
    # Soma 720 -> faixa_atual="700-800" e proxima_faixa="800+".
    tie_stats_dict = json.loads(json.dumps(stats_dict))
    for item in tie_stats_dict["gargalos_por_faixa"]:
        if item["faixa"] == "800+":
            item["media_c1"] = 140.0
            item["media_c2"] = 180.0
            item["media_c3"] = 140.0
            item["media_c4"] = 150.0
            item["media_c5"] = 150.0
    tie_scores = {"C1": 120, "C2": 160, "C3": 120, "C4": 160, "C5": 160}

    # Caso sintético para ROUND_HALF_UP .xx5 positivo/negativo, zero e notação científica 1e-7.
    # Soma 280 -> faixa_atual="<500" e proxima_faixa="500-600".
    round_stats_dict = json.loads(json.dumps(stats_dict))
    for item in round_stats_dict["gargalos_por_faixa"]:
        if item["faixa"] == "500-600":
            item["media_c1"] = 0.005  # 0 - 0.005 = -0.005 -> -0.01
            item["media_c2"] = 1.0e-7  # 0 - 1e-7 -> 0
            item["media_c3"] = 39.995  # 40 - 39.995 = 0.005 -> +0.01
            item["media_c4"] = 120.0  # 120 - 120 = 0
            item["media_c5"] = 120.0050000001  # -> -0.01 (sem pré-arredondar para 8 casas)
    round_scores = {"C1": 0, "C2": 0, "C3": 40, "C4": 120, "C5": 120}

    return tie_scores, tie_stats_dict, round_scores, round_stats_dict


def test_redacao_fixtures_desempate_e_arredondamento_python() -> None:
    stats_dict = load_redacao_2025_estatisticas().model_dump(mode="json")
    tie_scores, tie_stats_dict, round_scores, round_stats_dict = _build_tie_and_round_fixtures(
        stats_dict
    )

    tie_res = comparar_gargalos_redacao(
        tie_scores,
        stats=RedacaoEstatisticas2025.model_validate(tie_stats_dict),
    )
    assert tie_res.faixa_atual == "700-800"
    assert tie_res.proxima_faixa == "800+"
    assert tie_res.gargalo_principal is not None
    assert tie_res.gargalo_principal.codigo == "C1"
    assert tie_res.gargalo_principal.gap_vs_referencia == -20.0
    gap_map_tie = {item.codigo: item.gap_vs_referencia for item in tie_res.competencias}
    assert gap_map_tie == {"C1": -20.0, "C2": -20.0, "C3": -20.0, "C4": 10.0, "C5": 10.0}

    round_res = comparar_gargalos_redacao(
        round_scores,
        stats=RedacaoEstatisticas2025.model_validate(round_stats_dict),
    )
    assert round_res.faixa_atual == "<500"
    assert round_res.proxima_faixa == "500-600"
    gap_map_round = {item.codigo: item.gap_vs_referencia for item in round_res.competencias}
    assert gap_map_round == {"C1": -0.01, "C2": 0.0, "C3": 0.01, "C4": 0.0, "C5": -0.01}


@pytest.mark.skipif(shutil.which("node") is None, reason="node indisponível no ambiente local")
def test_redacao_js_paridade_python_js_gargalos_e_nota_zero() -> None:
    stats = load_redacao_2025_estatisticas()
    stats_dict = stats.model_dump(mode="json")

    casos: list[dict[str, Any]] = [
        {"nome": "0", "scores": {"C1": 0, "C2": 0, "C3": 0, "C4": 0, "C5": 0}},
        {"nome": "560", "scores": {"C1": 120, "C2": 120, "C3": 120, "C4": 120, "C5": 80}},
        {"nome": "720", "scores": {"C1": 160, "C2": 160, "C3": 120, "C4": 160, "C5": 120}},
        {"nome": "800", "scores": {"C1": 160, "C2": 160, "C3": 160, "C4": 160, "C5": 160}},
        {"nome": "920", "scores": {"C1": 200, "C2": 200, "C3": 160, "C4": 160, "C5": 200}},
        {"nome": "960", "scores": {"C1": 160, "C2": 200, "C3": 200, "C4": 200, "C5": 200}},
        {"nome": "1000", "scores": {"C1": 200, "C2": 200, "C3": 200, "C4": 200, "C5": 200}},
        {"nome": "seq_720", "scores": [160, 160, 120, 160, 120]},
    ]

    tie_scores, tie_stats_dict, round_scores, round_stats_dict = _build_tie_and_round_fixtures(
        stats_dict
    )

    zero_av_stats_dict = json.loads(json.dumps(stats_dict))
    zero_av_stats_dict["avaliadores"]["avaliadas_n"] = 0

    expected_casos = [
        comparar_gargalos_redacao(c["scores"], stats=stats).model_dump(mode="json") for c in casos
    ]
    expected_tie = comparar_gargalos_redacao(
        tie_scores,
        stats=RedacaoEstatisticas2025.model_validate(tie_stats_dict),
    ).model_dump(mode="json")
    expected_round = comparar_gargalos_redacao(
        round_scores,
        stats=RedacaoEstatisticas2025.model_validate(round_stats_dict),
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
    expected_zero_av0 = [
        row.model_dump(mode="json")
        for row in obter_estatisticas_nota_zero(
            stats=RedacaoEstatisticas2025.model_validate(zero_av_stats_dict)
        )
    ]

    js_script = """
import assert from "node:assert/strict";
import fs from "node:fs";
import { buildEstudanteCardData } from "./web/js/app/report-actions.js";
import { compararGargalosRedacao, obterEstatisticasNotaZero } from "./web/js/redacao.js";
import { formatRedacaoGargaloCardLine } from "./web/js/share-card.js";

const payload = JSON.parse(fs.readFileSync(0, "utf8"));
const clone = (v) => JSON.parse(JSON.stringify(v));

const expectThrows = (fn, msg) => {
  let threw = false;
  try {
    fn();
  } catch {
    threw = true;
  }
  assert.equal(threw, true, msg);
};

// Paridade casos normais e fronteiras
const casos = payload.casos.map((c) => compararGargalosRedacao(c.scores, payload.stats));
const tie = compararGargalosRedacao(payload.tie_scores, payload.tie_stats);
const roundRes = compararGargalosRedacao(payload.round_scores, payload.round_stats);
const zeroDefault = obterEstatisticasNotaZero(payload.stats);
const zeroAll = obterEstatisticasNotaZero(payload.stats, {
  incluir_sem_problemas: true,
  incluir_ausente: true,
});
const zeroAv0 = obterEstatisticasNotaZero(payload.zero_av_stats);

// Validação estrita / casos negativos em compararGargalosRedacao
for (const bad of [
  [NaN, 120, 120, 120, 120],
  [Infinity, 120, 120, 120, 120],
  [true, 120, 120, 120, 120],
  [false, 120, 120, 120, 120],
  [120.5, 120, 120, 120, 120],
  ["160", 120, 120, 120, 120],
  [-40, 120, 120, 120, 120],
  [240, 120, 120, 120, 120],
  [120, 120, 120, 120],
  [120, 120, 120, 120, 120, 120],
  { C1: 120, C2: 120, C3: 120, C4: 120, C5: 120, C6: 120 },
  { c1: 120, C1: 120, C2: 120, C3: 120, C4: 120, C5: 120 },
  { C1: 120, C2: 120, C3: 120, C4: 120 },
  new Map([["C1", 120]]),
  new Set([120]),
  new Date(),
  /C1/,
]) {
  expectThrows(() => compararGargalosRedacao(bad, payload.stats), `deve rejeitar ${String(bad)}`);
}
expectThrows(() => compararGargalosRedacao([120, 120, 120, 120, 120], null), "stats null");
expectThrows(() => compararGargalosRedacao([120, 120, 120, 120, 120], {}), "stats vazio");

const badAnoStats = clone(payload.stats);
badAnoStats.meta.ano_referencia = "2025";
expectThrows(
  () => compararGargalosRedacao([120, 120, 120, 120, 120], badAnoStats),
  "ano_referencia string",
);

const badMediaStats = clone(payload.stats);
badMediaStats.competencias.C1.media = "120";
expectThrows(
  () => compararGargalosRedacao([120, 120, 120, 120, 120], badMediaStats),
  "media string",
);

// Validação estrita / casos negativos em obterEstatisticasNotaZero
expectThrows(() => obterEstatisticasNotaZero(null), "zero stats null");
expectThrows(() => obterEstatisticasNotaZero({}), "zero stats vazio");
const badAvStats = clone(payload.stats);
badAvStats.avaliadores.avaliadas_n = -1;
expectThrows(() => obterEstatisticasNotaZero(badAvStats), "avaliadas_n negativo");
const badAvBoolStats = clone(payload.stats);
badAvBoolStats.avaliadores.avaliadas_n = true;
expectThrows(() => obterEstatisticasNotaZero(badAvBoolStats), "avaliadas_n bool");
const badPctStats = clone(payload.stats);
badPctStats.status["4"].pct = "2.37";
expectThrows(() => obterEstatisticasNotaZero(badPctStats), "status.pct string");
const badNStats = clone(payload.stats);
badNStats.status["4"].n = 10.5;
expectThrows(() => obterEstatisticasNotaZero(badNStats), "status.n float");
const badNBoolStats = clone(payload.stats);
badNBoolStats.status["4"].n = true;
expectThrows(() => obterEstatisticasNotaZero(badNBoolStats), "status.n bool");

// Edge cases de formatRedacaoGargaloCardLine
const cardCases = {
  gap_null: formatRedacaoGargaloCardLine({
    ano_referencia: 2025,
    proxima_faixa: "700-800",
    teto_atingido: false,
    gargalo_principal: { codigo: "C3", gap_vs_referencia: null },
  }),
  gap_zero: formatRedacaoGargaloCardLine({
    ano_referencia: 2025,
    proxima_faixa: "700-800",
    teto_atingido: false,
    gargalo_principal: { codigo: "C3", gap_vs_referencia: 0 },
  }),
  gap_zero_bad_faixa: formatRedacaoGargaloCardLine({
    ano_referencia: 2025,
    proxima_faixa: "TEXTO LIVRE",
    teto_atingido: false,
    gargalo_principal: { codigo: "C3", gap_vs_referencia: 0 },
  }),
  ano_zero: formatRedacaoGargaloCardLine({
    ano_referencia: 0,
    proxima_faixa: "700-800",
    teto_atingido: true,
    gargalo_principal: null,
  }),
  ano_1999: formatRedacaoGargaloCardLine({
    ano_referencia: 1999,
    proxima_faixa: "700-800",
    teto_atingido: true,
    gargalo_principal: null,
  }),
  ano_null: formatRedacaoGargaloCardLine({
    ano_referencia: null,
    proxima_faixa: "700-800",
    teto_atingido: true,
    gargalo_principal: null,
  }),
  bad_codigo: formatRedacaoGargaloCardLine({
    ano_referencia: 2025,
    proxima_faixa: "700-800",
    teto_atingido: false,
    gargalo_principal: { codigo: "C9", gap_vs_referencia: -5 },
  }),
  card_720: formatRedacaoGargaloCardLine(casos[2]),
  card_1000: formatRedacaoGargaloCardLine(casos[6]),
  card_acima: formatRedacaoGargaloCardLine({
    ano_referencia: 2025,
    proxima_faixa: "700-800",
    teto_atingido: false,
    gargalo_principal: { codigo: "C3", gap_vs_referencia: 5.5 },
  }),
};

// Mock mínimo de resultEl para buildEstudanteCardData("redacao", ...)
const makeKpi = (label, value) => ({
  querySelector(sel) {
    if (sel === ".kpi-label") return { textContent: label };
    if (sel === ".kpi-val, .kpi-value") return { textContent: value };
    return null;
  },
});
const makeResultEl = ({ kpis = [], summary = null, hasAlert = false } = {}) => ({
  querySelectorAll(sel) {
    if (sel === ".kpi-box") return kpis;
    return [];
  },
  querySelector(sel) {
    if (sel === "[data-redacao-card-summary]" && summary !== null) {
      return { getAttribute: (name) => (name === "data-redacao-card-summary" ? summary : null) };
    }
    if (sel === ".alert-box" && hasAlert) return { textContent: "SEGREDO DO RASCUNHO" };
    return null;
  },
});
const extractStub = () => ["LINHA_PROIBIDA_DO_RASCUNHO"];

const cardDataNormal = buildEstudanteCardData(
  "redacao",
  makeResultEl({
    kpis: [
      makeKpi("Nota Simulada", "720/1000"),
      makeKpi("C5 (5 elementos)", "3/5 (120)"),
      makeKpi("Ganho até Meta", "+66.67 pts SISU"),
    ],
    summary: "Gargalo ENEM 2025: C3",
  }),
  { doc: null, competencia: "2026-12", extractLines: extractStub },
);
const cardDataNotaZero = buildEstudanteCardData(
  "redacao",
  makeResultEl({
    kpis: [
      makeKpi("Nota Simulada", "0/1000"),
      makeKpi("C5 (5 elementos)", "0/5 (0)"),
      makeKpi("Ganho até Meta", "+306.67 pts SISU"),
    ],
    summary: null,
    hasAlert: true,
  }),
  { doc: null, competencia: "2026-12", extractLines: extractStub },
);
const cardDataEmpty = buildEstudanteCardData(
  "redacao",
  makeResultEl({ kpis: [], summary: null, hasAlert: true }),
  { doc: null, competencia: "2026-12", extractLines: extractStub },
);
const cardDataSpoofed = buildEstudanteCardData(
  "redacao",
  makeResultEl({
    kpis: [
      makeKpi("Nota Simulada", "MEU RASCUNHO CPF 123.456.789-00"),
      makeKpi("C5 (5 elementos)", "TEXTO LIVRE"),
      makeKpi("Ganho até Meta", "TEXTO LIVRE"),
    ],
    summary: "Gargalo ENEM 2025: texto secreto",
  }),
  { doc: null, competencia: "2026-12", extractLines: extractStub },
);

console.log(
  JSON.stringify({
    casos,
    tie,
    round: roundRes,
    zero_default: zeroDefault,
    zero_all: zeroAll,
    zero_av0: zeroAv0,
    card_cases: cardCases,
    card_data_normal: cardDataNormal,
    card_data_nota_zero: cardDataNotaZero,
    card_data_empty: cardDataEmpty,
    card_data_spoofed: cardDataSpoofed,
  }),
);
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
                "round_scores": round_scores,
                "round_stats": round_stats_dict,
                "zero_av_stats": zero_av_stats_dict,
            }
        ),
        text=True,
        capture_output=True,
        check=True,
    )
    js_out = json.loads(proc.stdout)

    assert js_out["casos"] == expected_casos
    assert js_out["casos"][6]["teto_atingido"] is True
    assert js_out["casos"][6]["gargalo_principal"] is None
    assert js_out["tie"] == expected_tie
    assert js_out["tie"]["gargalo_principal"]["codigo"] == "C1"
    assert js_out["round"] == expected_round
    assert js_out["zero_default"] == expected_zero_default
    assert js_out["zero_all"] == expected_zero_all
    assert js_out["zero_av0"] == expected_zero_av0
    assert any(
        r["codigo"] == "ausente" and r["pct_sobre_avaliadas"] is None for r in js_out["zero_all"]
    )
    assert all(r["pct_sobre_avaliadas"] is None for r in js_out["zero_av0"])

    cc = js_out["card_cases"]
    assert cc["gap_null"] == ""
    assert cc["gap_zero"] == "Na média 700\u2013800"
    assert cc["gap_zero_bad_faixa"] == "Na média ENEM 2025"
    assert cc["ano_zero"] == "ENEM 2025: teto atingido (1000/1000)"
    assert cc["ano_1999"] == "ENEM 2025: teto atingido (1000/1000)"
    assert cc["ano_null"] == "ENEM 2025: teto atingido (1000/1000)"
    assert cc["bad_codigo"] == ""
    assert cc["card_720"].startswith("Gargalo ENEM 2025: ")
    assert cc["card_1000"] == "ENEM 2025: teto atingido (1000/1000)"
    assert cc["card_acima"] == "Acima da média 700\u2013800"

    assert js_out["card_data_normal"]["highlights"] == [
        "Nota simulada: 720/1000",
        "C5 (5 elementos): 3/5 (120)",
        "Ganho até meta: +66.67 pts SISU",
        "Gargalo ENEM 2025: C3",
    ]
    assert len(js_out["card_data_nota_zero"]["highlights"]) == 3
    assert all("Gargalo" not in line for line in js_out["card_data_nota_zero"]["highlights"])
    assert js_out["card_data_empty"]["highlights"] == []
    assert js_out["card_data_spoofed"]["highlights"] == []


def test_redacao_ui_smoke_checks_zero_pii_acessibilidade_e_sw() -> None:
    index_txt = INDEX_HTML.read_text(encoding="utf-8")
    rascunho_match = re.search(r"<textarea[^>]*id=\"redacao-rascunho\"[^>]*>", index_txt, re.S)
    assert rascunho_match is not None
    assert 'data-no-persist="true"' in rascunho_match.group(0)

    css_txt = STYLES_CSS.read_text(encoding="utf-8")
    assert ".data-table th.num" in css_txt
    assert ".data-table td.num" in css_txt
    td_num_match = re.search(r"\.data-table td\.num\s*\{[^}]*\}", css_txt)
    assert td_num_match is not None
    assert "text-align: right;" in td_num_match.group(0)
    assert ".table-scroll" in css_txt

    redacao_js_txt = REDACAO_JS.read_text(encoding="utf-8")
    assert "export function compararGargalosRedacao(" in redacao_js_txt
    assert "export function formatRedacaoGargaloCardLine(" in redacao_js_txt
    assert "export function obterEstatisticasNotaZero(" in redacao_js_txt
    assert "REDACAO_COMPETENCIAS_ORDEM" in redacao_js_txt
    assert "FAIXAS_REDACAO_ORDEM" in redacao_js_txt
    assert "function requireStrictNonNegInt(" in redacao_js_txt
    assert "function requireFiniteNumber(" in redacao_js_txt
    assert "function parseDecimalToExactParts(" in redacao_js_txt

    ui_txt = UI_REDACAO_JS.read_text(encoding="utf-8")
    assert "../share-card.js" not in ui_txt
    assert re.search(
        r'const\s*\{[^}]*\bformatRedacaoGargaloCardLine\b[^}]*\}\s*=\s*await\s+loadEngine\("redacao"\);',
        ui_txt,
    )
    assert "buildRedacaoCardSummary" not in ui_txt
    assert "compararGargalosRedacao" in ui_txt
    assert "obterEstatisticasNotaZero" in ui_txt
    assert "app.paramsData?.redacao_2025_estatisticas ?? null" in ui_txt
    assert 'class="table-scroll"' in ui_txt
    assert 'class="table-wrap"' not in ui_txt
    assert 'data-share-skip="true"' in ui_txt
    assert 'aria-labelledby="redacao-ref-title"' in ui_txt
    assert 'id="redacao-ref-title"' in ui_txt
    assert 'role="status" aria-live="polite"' in ui_txt
    assert "Principais frequências reais" in ui_txt
    assert "Base estatística:" in ui_txt
    assert "formatIntBr(stats2025.meta?.redacoes_validas_n)" in ui_txt
    assert "formatIntBr(stats2025.avaliadores?.avaliadas_n)" in ui_txt
    assert "<code>redacoes_validas_n</code>" not in ui_txt
    assert "<code>avaliadas_n</code>" not in ui_txt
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
    assert 'export { formatRedacaoGargaloCardLine } from "./redacao.js";' in share_txt
    assert "redacao-rascunho" not in share_txt
    assert "texto_rascunho" not in share_txt

    report_txt = REPORT_ACTIONS_JS.read_text(encoding="utf-8")
    assert "REDACAO_CARD_SUMMARY_RE" in report_txt
    assert 'slug === "redacao"' in report_txt
    assert 'slug !== "redacao"' in report_txt
    assert "data-redacao-card-summary" in report_txt
    assert "redacao-rascunho" not in report_txt
    assert "texto_rascunho" not in report_txt

    sw_txt = SW_JS.read_text(encoding="utf-8")
    assert 'const CACHE_NAME = "estudante-br-v0.12.1-eco1-red1";' in sw_txt
