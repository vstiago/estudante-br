"""Testes unitários e Zero-PII para ProUni, Vestibulares Seriados e Vagas Olímpicas (WBS 15)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError

from estudante_br.acesso import (
    OlimpiadasInput,
    ProuniInput,
    SeriadoInput,
    calcular_vestibular_seriado,
    consultar_vagas_olimpicas,
    simular_prouni_elegibilidade,
)


def test_prouni_integral_parcial_professor_e_inelegivel() -> None:
    integral = simular_prouni_elegibilidade(
        ProuniInput(
            renda_familiar_bruta_mensal=Decimal("4000.00"),
            pessoas_familia=2,
            nota_media_enem=Decimal("640"),
            nota_redacao_enem=Decimal("780"),
            perfil_escolar="escola_publica_integral",
            ppi=True,
            uf="SP",
        )
    )
    assert integral.elegivel is True
    assert integral.modalidade_bolsa == "integral_100"
    assert integral.prioridade_legal == 2
    assert integral.elegivel_cota_ppi is True
    assert integral.pode_combinar_fies_50 is False

    parcial = simular_prouni_elegibilidade(
        ProuniInput(
            renda_familiar_bruta_mensal=Decimal("6000.00"),
            pessoas_familia=2,
            nota_media_enem=Decimal("580"),
            nota_redacao_enem=Decimal("600"),
            perfil_escolar="bolsista_integral_privada",
        )
    )
    assert parcial.elegivel is True
    assert parcial.modalidade_bolsa == "parcial_50"
    assert parcial.prioridade_legal == 5
    assert parcial.pode_combinar_fies_50 is True

    professor = simular_prouni_elegibilidade(
        ProuniInput(
            renda_familiar_bruta_mensal=Decimal("20000.00"),
            pessoas_familia=1,
            nota_media_enem=Decimal("660"),
            nota_redacao_enem=Decimal("700"),
            perfil_escolar="professor_rede_publica",
            possui_diploma_superior=True,
            curso_licenciatura_ou_pedagogia=True,
        )
    )
    assert professor.elegivel is True
    assert professor.modalidade_bolsa == "integral_100"
    assert professor.dispensa_renda_professor is True
    assert professor.prioridade_legal == 1

    inelegivel = simular_prouni_elegibilidade(
        ProuniInput(
            renda_familiar_bruta_mensal=Decimal("1000.00"),
            pessoas_familia=2,
            nota_media_enem=Decimal("440"),
            nota_redacao_enem=Decimal("0"),
        )
    )
    assert inelegivel.elegivel is False
    assert inelegivel.modalidade_bolsa == "inelegivel"
    assert len(inelegivel.motivos_inelegibilidade) == 2

    with pytest.raises(ValidationError):
        ProuniInput(
            renda_familiar_bruta_mensal=Decimal("1000"),
            pessoas_familia=2,
            nota_media_enem=Decimal("600"),
            nota_redacao_enem=Decimal("700"),
            cpf="12345678901",  # type: ignore[call-arg]
        )


def test_seriados_calculo_acumulado_e_viabilidade() -> None:
    pism = calcular_vestibular_seriado(
        SeriadoInput(
            programa="pism_ufjf",
            nota_etapa_1=Decimal("80"),
            nota_etapa_2=Decimal("85"),
            nota_corte_alvo=Decimal("950"),
        )
    )
    assert pism.escore_acumulado == Decimal("415.00")
    assert pism.escore_maximo_total == Decimal("1300.00")
    assert pism.percentual_concluido_peso == Decimal("50.00")
    assert pism.media_minima_necessaria_restante == Decimal("107.00")
    assert pism.viavel is True

    impossivel = calcular_vestibular_seriado(
        SeriadoInput(
            programa="ssa_upe",
            nota_etapa_1=Decimal("20"),
            nota_etapa_2=Decimal("20"),
            nota_corte_alvo=Decimal("80"),
        )
    )
    assert impossivel.viavel is False

    with pytest.raises(ValueError, match="2ª etapa"):
        calcular_vestibular_seriado(
            SeriadoInput(
                programa="pas_unb",
                nota_etapa_1=Decimal("50"),
                nota_etapa_3=Decimal("60"),
            )
        )


def test_olimpiadas_consulta_e_filtros() -> None:
    ouro_sp = consultar_vagas_olimpicas(OlimpiadasInput(olimpiada="OBMEP", medalha="ouro", uf="SP"))
    assert ouro_sp.total_elegiveis >= 3
    siglas = {i.sigla for i in ouro_sp.instituicoes}
    assert {"USP", "Unicamp", "Unesp", "UFABC"}.issubset(siglas)
    assert ouro_sp.calendario_olimpiada is not None
    assert ouro_sp.calendario_olimpiada.olimpiada == "OBMEP"

    mh = consultar_vagas_olimpicas(OlimpiadasInput(olimpiada="ONHB", medalha="mencao_honrosa"))
    assert mh.total_elegiveis == 1
    assert mh.instituicoes[0].sigla == "Unicamp"


def test_python_js_parity_wbs15() -> None:
    import json
    import subprocess
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    params_path = root / "web" / "data" / "params.json"
    params_data = json.loads(params_path.read_text(encoding="utf-8"))

    prouni_in = ProuniInput(
        renda_familiar_bruta_mensal=Decimal("4000.00"),
        pessoas_familia=2,
        nota_media_enem=Decimal("640"),
        nota_redacao_enem=Decimal("780"),
        perfil_escolar="escola_publica_integral",
        ppi=True,
        uf="SP",
    )
    prouni_py = simular_prouni_elegibilidade(prouni_in)

    ser_in = SeriadoInput(
        programa="pism_ufjf",
        nota_etapa_1=Decimal("80"),
        nota_etapa_2=Decimal("85"),
        nota_corte_alvo=Decimal("950"),
    )
    ser_py = calcular_vestibular_seriado(ser_in)

    olimp_in = OlimpiadasInput(olimpiada="OBMEP", medalha="ouro", uf="SP")
    olimp_py = consultar_vagas_olimpicas(olimp_in)

    payload = json.dumps(
        {
            "params": params_data["parametros"]["2026-12"],
            "seriados_regras": params_data["seriados_regras"],
            "olimpiadas_vagas": params_data["olimpiadas_vagas"],
            "prouni_in": prouni_in.model_dump(mode="json"),
            "ser_in": ser_in.model_dump(mode="json"),
            "olimp_in": olimp_in.model_dump(mode="json"),
        }
    )

    script = """
import { simularProuniElegibilidade } from './web/js/prouni.js';
import { calcularVestibularSeriado } from './web/js/seriados.js';
import { consultarVagasOlimpicas } from './web/js/olimpiadas.js';
import fs from 'node:fs';

const data = JSON.parse(fs.readFileSync(0, 'utf8'));
const prouni = simularProuniElegibilidade(data.prouni_in, data.params);
const seriados = calcularVestibularSeriado(data.ser_in, data.seriados_regras);
const olimpiadas = consultarVagasOlimpicas(data.olimp_in, data.olimpiadas_vagas);
console.log(JSON.stringify({ prouni, seriados, olimpiadas }));
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=root,
        input=payload,
        text=True,
        capture_output=True,
        check=True,
    )
    js = json.loads(proc.stdout)

    assert js["prouni"]["modalidade_bolsa"] == prouni_py.modalidade_bolsa
    assert js["prouni"]["prioridade_legal"] == prouni_py.prioridade_legal
    assert Decimal(str(js["prouni"]["renda_per_capita"])) == prouni_py.renda_per_capita
    assert js["prouni"]["elegivel_cota_ppi"] == prouni_py.elegivel_cota_ppi
    assert js["prouni"]["citacoes_legais"][0]["url_oficial"] == (
        prouni_py.citacoes_legais[0].url_oficial
    )

    assert Decimal(str(js["seriados"]["escore_acumulado"])).quantize(Decimal("0.01")) == (
        ser_py.escore_acumulado
    )
    assert (
        Decimal(str(js["seriados"]["media_minima_necessaria_restante"])).quantize(Decimal("0.01"))
        == ser_py.media_minima_necessaria_restante
    )
    assert js["seriados"]["viavel"] == ser_py.viavel
    assert js["seriados"]["citacoes_legais"][0]["url_oficial"] == (
        ser_py.citacoes_legais[0].url_oficial
    )

    assert js["olimpiadas"]["total_elegiveis"] == olimp_py.total_elegiveis
    assert [i["sigla"] for i in js["olimpiadas"]["instituicoes"]] == [
        i.sigla for i in olimp_py.instituicoes
    ]
    assert js["olimpiadas"]["citacoes_legais"][0]["url_oficial"] == (
        olimp_py.citacoes_legais[0].url_oficial
    )


def test_wbs15_review_regressions() -> None:
    import json
    import subprocess
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    params_data = json.loads((root / "web" / "data" / "params.json").read_text(encoding="utf-8"))

    # Provão Paulista (70.03, 70.03) -> 35.02 exato em Py e JS
    sp_in = SeriadoInput(
        programa="provao_paulista",
        nota_etapa_1=Decimal("70.03"),
        nota_etapa_2=Decimal("70.03"),
    )
    sp_py = calcular_vestibular_seriado(sp_in)
    assert sp_py.escore_acumulado == Decimal("35.02")

    # Dobra de acentos no filtro de área ("matematica" vs "Matemática")
    ol_py = consultar_vagas_olimpicas(
        OlimpiadasInput(olimpiada="OBMEP", medalha="ouro", area="matematica")
    )
    assert ol_py.total_elegiveis >= 1

    payload = json.dumps(
        {
            "params": params_data["parametros"]["2026-12"],
            "seriados_regras": params_data["seriados_regras"],
            "olimpiadas_vagas": params_data["olimpiadas_vagas"],
        }
    )
    script = """
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { simularProuniElegibilidade } from './web/js/prouni.js';
import { calcularVestibularSeriado } from './web/js/seriados.js';
import { consultarVagasOlimpicas } from './web/js/olimpiadas.js';

const d = JSON.parse(fs.readFileSync(0, 'utf8'));
const sp = calcularVestibularSeriado(
  { programa: 'provao_paulista', nota_etapa_1: '70.03', nota_etapa_2: '70.03' },
  d.seriados_regras,
);
assert.equal(sp.escore_acumulado, 35.02);

const ol = consultarVagasOlimpicas(
  { olimpiada: 'OBMEP', medalha: 'ouro', area: 'matematica' },
  d.olimpiadas_vagas,
);
assert.ok(ol.total_elegiveis >= 1);

assert.throws(() => simularProuniElegibilidade(
  {
    renda_familiar_bruta_mensal: -10,
    pessoas_familia: 1,
    nota_media_enem: 600,
    nota_redacao_enem: 600,
  },
  d.params,
));
assert.throws(() => simularProuniElegibilidade(
  {
    renda_familiar_bruta_mensal: 1000,
    pessoas_familia: 1,
    nota_media_enem: Number.NaN,
    nota_redacao_enem: 600,
  },
  d.params,
));
assert.throws(() => calcularVestibularSeriado(
  { programa: 'provao_paulista', nota_etapa_1: Number.NaN },
  d.seriados_regras,
));
console.log('OK');
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=root,
        input=payload,
        text=True,
        capture_output=True,
        check=True,
    )
    assert proc.stdout.strip() == "OK"


def test_prouni_6_faixas_decreto_12917_e_paridade_js() -> None:
    import json
    import subprocess
    from pathlib import Path

    from estudante_br.acesso.prouni import PerfilEscolarProuni

    expected_tiers: list[tuple[PerfilEscolarProuni, int, bool, bool]] = [
        ("professor_rede_publica", 1, True, True),
        ("escola_publica_integral", 2, False, False),
        ("publica_e_privada_integral", 3, False, False),
        ("publica_e_privada_parcial_ou_sem_bolsa", 4, False, False),
        ("bolsista_integral_privada", 5, False, False),
        ("bolsista_parcial_privada", 6, False, False),
        ("privada_sem_bolsa", 6, False, False),
        ("pcd", 6, False, False),
    ]

    root = Path(__file__).resolve().parent.parent
    params_data = json.loads((root / "web" / "data" / "params.json").read_text(encoding="utf-8"))
    cases: list[dict[str, object]] = []
    for perfil, tier, lic, diploma in expected_tiers:
        inp = ProuniInput(
            renda_familiar_bruta_mensal=Decimal("2000.00"),
            pessoas_familia=2,
            nota_media_enem=Decimal("640"),
            nota_redacao_enem=Decimal("700"),
            perfil_escolar=perfil,
            curso_licenciatura_ou_pedagogia=lic,
            possui_diploma_superior=diploma,
            ppi=(perfil == "publica_e_privada_integral"),
            pcd=(perfil == "bolsista_parcial_privada"),
            uf="DF",
            competencia="2027-01",
        )
        py_res = simular_prouni_elegibilidade(inp)
        assert py_res.elegivel is True
        assert py_res.prioridade_legal == tier
        assert any("12.917" in c.norma for c in py_res.citacoes_legais)
        assert any(
            "88/2026" in a and "12.917/2026" in a and "14.350/2022" in a for a in py_res.alertas
        )
        if py_res.elegivel_cota_ppi or py_res.elegivel_cota_pcd:
            assert any(
                "12.917/2026" in a and "Ampla Concorrência" in a and "2026/2" in a
                for a in py_res.alertas
            )
        if perfil == "pcd":
            assert py_res.elegivel_cota_pcd is True
        cases.append(
            {
                "input": inp.model_dump(mode="json"),
                "py": {
                    "elegivel": py_res.elegivel,
                    "modalidade_bolsa": py_res.modalidade_bolsa,
                    "prioridade_legal": py_res.prioridade_legal,
                    "descricao_prioridade": py_res.descricao_prioridade,
                    "elegivel_cota_ppi": py_res.elegivel_cota_ppi,
                    "elegivel_cota_pcd": py_res.elegivel_cota_pcd,
                    "alertas": py_res.alertas,
                    "citacoes_legais": [
                        {
                            "norma": c.norma,
                            "dispositivo": c.dispositivo,
                            "url_oficial": c.url_oficial,
                        }
                        for c in py_res.citacoes_legais
                    ],
                },
            }
        )

    payload = json.dumps({"params": params_data["parametros"]["2027-01"], "cases": cases})
    script = """
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { simularProuniElegibilidade } from './web/js/prouni.js';

const { params, cases } = JSON.parse(fs.readFileSync(0, 'utf8'));
for (const { input, py } of cases) {
  const js = simularProuniElegibilidade(input, params);
  assert.equal(js.elegivel, py.elegivel);
  assert.equal(js.modalidade_bolsa, py.modalidade_bolsa);
  assert.equal(js.prioridade_legal, py.prioridade_legal);
  assert.equal(js.descricao_prioridade, py.descricao_prioridade);
  assert.equal(js.elegivel_cota_ppi, py.elegivel_cota_ppi);
  assert.equal(js.elegivel_cota_pcd, py.elegivel_cota_pcd);
  assert.deepEqual(js.alertas, py.alertas);
  assert.deepEqual(js.citacoes_legais, py.citacoes_legais);
}
console.log('PARITY_OK');
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=root,
        input=payload,
        text=True,
        capture_output=True,
        check=True,
    )
    assert proc.stdout.strip() == "PARITY_OK"
