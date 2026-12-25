"""Testes da Virada 2026->2027 em estudante-br (SISU 98/2026, Pé-de-Meia, ProUni/FIES e JS)."""

from __future__ import annotations

import json
import subprocess
from decimal import Decimal
from pathlib import Path

from estudante_br.acesso.fies_simulador import FiesSimulacaoInput, simular_fies_financeiro
from estudante_br.acesso.prouni import ProuniInput, simular_prouni_elegibilidade
from estudante_br.basica.frequencia import FrequenciaInput, avaliar_frequencia_multi_regra
from estudante_br.estudo.redacao import RedacaoEnemInput, avaliar_rubrica_redacao_enem
from estudante_br.sisu.engine import (
    NotasEnemEdicao,
    SisuSimulacaoInput,
    simular_sisu_multi_enem,
)

ROOT = Path(__file__).resolve().parents[1]


def test_sisu_e_redacao_referenciam_edital_98_2026() -> None:
    res_sisu = simular_sisu_multi_enem(
        SisuSimulacaoInput(
            edicoes_enem=[
                NotasEnemEdicao(
                    ano=2026,
                    linguagens=Decimal("680"),
                    humanas=Decimal("690"),
                    natureza=Decimal("650"),
                    matematica=Decimal("720"),
                    redacao=Decimal("820"),
                )
            ],
            uf="SP",
            limite=5,
        )
    )
    assert any("86/2026" in c.norma and "98/2026" in c.norma for c in res_sisu.citacoes_legais)

    res_red = avaliar_rubrica_redacao_enem(RedacaoEnemInput(folha_em_branco=True))
    assert any("98/2026" in c.norma for c in res_red.citacoes_legais)
    assert any("98/2026" in a for a in res_red.alertas)


def test_prouni_e_fies_2027_alertas_e_2via_caixa() -> None:
    res_prouni = simular_prouni_elegibilidade(
        ProuniInput(
            renda_familiar_bruta_mensal=Decimal("2000.00"),
            pessoas_familia=2,
            nota_media_enem=Decimal("650"),
            nota_redacao_enem=Decimal("700"),
            competencia="2027-01",
        )
    )
    assert any("88/2026" in a and "2027/1" in a for a in res_prouni.alertas)
    assert len(res_prouni.passos[1].documentos_sugeridos) == 6
    assert any("preferencialmente com CID" in d for d in res_prouni.passos[1].documentos_sugeridos)

    res_fies = simular_fies_financeiro(
        FiesSimulacaoInput(
            mensalidade_integral=Decimal("1500.00"),
            renda_familiar_bruta_mensal=Decimal("3000.00"),
            pessoas_familia=3,
            competencia="2027-01",
        )
    )
    assert any("92/2026" in a and "2027/1" in a for a in res_fies.alertas)
    assert any(
        p.ordem == 3
        and "contratos Caixa" in p.acao
        and "sifesweb.caixa.gov.br" in (p.url_oficial or "")
        for p in res_fies.passos
    )


def test_frequencia_inclui_calendario_pe_de_meia_portaria_169() -> None:
    res = avaliar_frequencia_multi_regra(
        FrequenciaInput(
            etapa="medio",
            total_previsto=Decimal("100"),
            faltas_acumuladas=Decimal("22"),
            recebe_pe_de_meia=True,
            competencia="2027-01",
        )
    )
    assert any(
        "169/2026" in a
        and "ensino médio regular" in a
        and "concluintes do 3º ano" in a
        and "22/02-01/03/2027" in a
        for a in res.alertas
    )


def test_js_ics_frequencia_e_passos_prouni_fies_2027() -> None:
    params_2027 = json.loads((ROOT / "web/data/params.json").read_text(encoding="utf-8"))[
        "parametros"
    ]["2027-01"]
    script = f"""
import assert from "node:assert/strict";
import {{ buildEstudanteCalendarIcs }} from "./web/js/report-tools.js";
import {{ simularProuniElegibilidade }} from "./web/js/prouni.js";
import {{ simularFiesFinanceiro }} from "./web/js/fies.js";
import {{ avaliarFrequenciaMultiRegra }} from "./web/js/frequencia.js";

const ics27 = buildEstudanteCalendarIcs({{ year: 2027 }});
for (const needle of [
  "DTSTART;VALUE=DATE:20261221",
  "DTEND;VALUE=DATE:20261229",
  "DTSTART;VALUE=DATE:20270125",
  "DTEND;VALUE=DATE:20270202",
  "DTSTART;VALUE=DATE:20270222",
  "DTEND;VALUE=DATE:20270302",
  "1.000",
  "concluintes do 3º ano",
  "sifesweb.caixa.gov.br",
  "98/2026",
  "88/2026",
]) {{
  assert.ok(ics27.includes(needle), `Missing in ICS 2027: ${{needle}}`);
}}

const ics28 = buildEstudanteCalendarIcs({{ year: 2028 }});
for (const forbidden of [
  "pe-de-meia-9a-2026",
  "pe-de-meia-10a-2028",
  "pe-de-meia-conclusao-2028",
  "2027/1",
]) {{
  assert.ok(!ics28.includes(forbidden), `Should not be in ICS 2028: ${{forbidden}}`);
}}

const params = {json.dumps(params_2027)};
const prouni = simularProuniElegibilidade({{
  renda_familiar_bruta_mensal: "2000.00",
  pessoas_familia: 2,
  nota_media_enem: "650",
  nota_redacao_enem: "700",
}}, params);
assert.ok(prouni.alertas.some((a) => a.includes("88/2026") && a.includes("2027/1")));
assert.equal(prouni.passos[1].documentos_sugeridos.length, 6);
assert.ok(
  prouni.passos[1].documentos_sugeridos.some((d) => d.includes("preferencialmente com CID")),
);

const fies = simularFiesFinanceiro({{
  mensalidade_integral: "1500.00",
  renda_familiar_bruta_mensal: "3000.00",
  pessoas_familia: 3,
}}, params);
const idx92 = fies.alertas.findIndex((a) => a.includes("92/2026") && a.includes("2027/1"));
assert.ok(idx92 >= 0, "Missing FIES 92/2026 alert");
if (params.meta.provisional) {{
  assert.equal(idx92, 1, "Expected 92/2026 alert right after provisional alert");
}}
assert.ok(
  fies.passos.some(
    (p) =>
      p.ordem === 3 &&
      p.acao.includes("contratos Caixa") &&
      p.url_oficial?.includes("sifesweb.caixa.gov.br"),
  ),
);

const freq = avaliarFrequenciaMultiRegra({{
  etapa: "medio",
  total_previsto: "100",
  faltas_acumuladas: "22",
  recebe_pe_de_meia: true,
}}, params);
assert.ok(
  freq.alertas.some(
    (a) =>
      a.includes("169/2026") &&
      a.includes("ensino médio regular") &&
      a.includes("concluintes do 3º ano") &&
      a.includes("22/02-01/03/2027"),
  ),
);
console.log("OK");
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"node failed: {proc.stderr}\n{proc.stdout}"
    assert proc.stdout.strip() == "OK"


def test_seo_faq_virada_2027_subpaginas(tmp_path: Path) -> None:
    from scripts.build_web_pages import build_site, validate_web_integrity

    assert validate_web_integrity() == []

    site_dir = tmp_path / "site"
    count, errors = build_site(output_dir=site_dir)
    assert errors == []
    assert count >= 27

    checks: dict[str, tuple[str, ...]] = {
        "sisu": ("acessounico.mec.gov.br/sisu", "19 a 23/01/2027", "98/2026"),
        "cotas": ("1.621,00", "1.743,00", "13.219/2026"),
        "fies": ("sifesweb.caixa.gov.br", "2ª via de boleto", "92/2026"),
        "prouni": ("documentação", "2.614,50", "5.229,00", "88/2026"),
        "frequencia": ("1.000", "22/02", "169/2026"),
        "tri-cronograma": ("18 de janeiro de 2027", "19 a 23/01/2027", "98/2026"),
    }
    for slug, needles in checks.items():
        html = (site_dir / slug / "index.html").read_text(encoding="utf-8")
        assert "zero-pii" not in html.lower(), f"Forbidden zero-PII in /{slug}/"
        for needle in needles:
            assert needle in html, f"Missing '{needle}' in /{slug}/index.html"
