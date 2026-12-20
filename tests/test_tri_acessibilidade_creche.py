"""Testes unitários, Zero-PII e paridade exata Python <-> JS para WBS 18.1-18.4."""

from __future__ import annotations

import json
import subprocess
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from estudante_br.basica import (
    CrecheTransporteInput,
    avaliar_creche_transporte_merenda,
)
from estudante_br.core.params import load_tri_enem_faixas
from estudante_br.direitos import (
    AcessibilidadeProvasInput,
    consultar_acessibilidade_provas,
)
from estudante_br.estudo import (
    TriCronogramaInput,
    estimar_tri_e_cronograma,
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


def test_tri_cronograma_basic_and_ics() -> None:
    inp = TriCronogramaInput(
        acertos_lc=32,
        acertos_ch=34,
        acertos_cn=27,
        acertos_mt=35,
        nota_redacao_estimada=Decimal("880"),
        peso_lc=Decimal("1.5"),
        peso_ch=Decimal("1"),
        peso_cn=Decimal("2"),
        peso_mt=Decimal("3"),
        peso_redacao=Decimal("2.5"),
        horas_estudo_semana=Decimal("20"),
        semanas_ate_prova=16,
    )
    res = estimar_tri_e_cronograma(inp)
    assert len(res.faixas_areas) == 4
    assert res.media_ponderada_min < res.media_ponderada_mediana < res.media_ponderada_max
    assert res.horas_revisao_sm2 == Decimal("3.00")
    assert len(res.cronograma_semanal) == 6
    assert "BEGIN:VCALENDAR" in res.ics_conteudo
    assert "RRULE:FREQ=WEEKLY;COUNT=16" in res.ics_conteudo
    assert "END:VCALENDAR" in res.ics_conteudo


def test_acessibilidade_provas_recursos_e_indeferimento() -> None:
    inp = AcessibilidadeProvasInput(
        exame="enem",
        condicoes=["tdah_dislexia_ou_autismo", "lactante", "sabatista"],
        teve_pedido_indeferido=True,
    )
    res = consultar_acessibilidade_provas(inp)
    assert any("60 minutos" in r for r in res.recursos_garantidos)
    assert any("amamentar" in r for r in res.recursos_garantidos)
    assert any("guarda religiosa" in r for r in res.recursos_garantidos)
    assert len(res.checklist_documental_anonimo) == 3
    assert any("prazo curto" in a for a in res.alertas)


def test_creche_transporte_merenda_tema_548_pnate_pnae() -> None:
    inp = CrecheTransporteInput(
        idade_anos=2,
        zona_residencia="rural",
        distancia_escola_km=Decimal("0.5"),
        negativa_ou_fila_creche=True,
        necessidade_alimentar_especial=True,
        rede_publica=True,
    )
    res = avaliar_creche_transporte_merenda(inp)
    assert res.direito_vaga_imediata is True
    assert res.direito_transporte_gratuito is True
    assert res.direito_alimentacao_adaptada is True
    assert any("Tema 548" in a for a in res.alertas)
    assert any("Conselho Tutelar" in a for a in res.alertas)

    priv = avaliar_creche_transporte_merenda(
        CrecheTransporteInput(
            idade_anos=8,
            zona_residencia="rural",
            distancia_escola_km=Decimal("5"),
            necessidade_alimentar_especial=True,
            rede_publica=False,
        )
    )
    assert priv.direito_transporte_gratuito is False
    assert priv.direito_alimentacao_adaptada is False


def test_wbs18_models_reject_pii_fields() -> None:
    with pytest.raises(ValidationError):
        TriCronogramaInput.model_validate({"cpf": "000.000.000-00"})
    with pytest.raises(ValidationError):
        AcessibilidadeProvasInput.model_validate({"nome": "Estudante"})
    with pytest.raises(ValidationError):
        CrecheTransporteInput.model_validate({"telefone": "11999999999"})


def test_wbs18_python_js_exact_parity() -> None:
    tri_inp = TriCronogramaInput(
        acertos_lc=33,
        acertos_ch=31,
        acertos_cn=22,
        acertos_mt=37,
        nota_redacao_estimada=Decimal("900"),
        peso_lc=Decimal("1"),
        peso_ch=Decimal("1"),
        peso_cn=Decimal("2"),
        peso_mt=Decimal("3"),
        peso_redacao=Decimal("2"),
        horas_estudo_semana=Decimal("18"),
        semanas_ate_prova=24,
    )
    tri_py = estimar_tri_e_cronograma(tri_inp)
    tri_data = load_tri_enem_faixas()

    acess_inp = AcessibilidadeProvasInput(
        exame="concurso_publico",
        condicoes=["baixa_visao_ou_cegueira", "nome_social", "lactante"],
        teve_pedido_indeferido=True,
    )
    acess_py = consultar_acessibilidade_provas(acess_inp)

    creche_inp = CrecheTransporteInput(
        idade_anos=4,
        zona_residencia="urbana",
        distancia_escola_km=Decimal("2.5"),
        negativa_ou_fila_creche=False,
        necessidade_alimentar_especial=True,
        rede_publica=True,
    )
    creche_py = avaliar_creche_transporte_merenda(creche_inp)

    payload = {
        "tri_inp": tri_inp.model_dump(mode="json"),
        "tri_data": tri_data.model_dump(mode="json"),
        "acess_inp": acess_inp.model_dump(mode="json"),
        "creche_inp": creche_inp.model_dump(mode="json"),
    }
    js_out = _run_node_json(
        """
import fs from "node:fs";
import { estimarTriECronograma } from "./web/js/tri-cronograma.js";
import { consultarAcessibilidadeProvas } from "./web/js/acessibilidade-provas.js";
import { avaliarCrecheTransporteMerenda } from "./web/js/creche-transporte.js";

const payload = JSON.parse(fs.readFileSync(0, "utf8"));
console.log(JSON.stringify({
  tri: estimarTriECronograma(payload.tri_inp, payload.tri_data),
  acess: consultarAcessibilidadeProvas(payload.acess_inp),
  creche: avaliarCrecheTransporteMerenda(payload.creche_inp),
}));
""",
        payload,
    )

    assert js_out["tri"]["media_ponderada_min"] == float(tri_py.media_ponderada_min)
    assert js_out["tri"]["media_ponderada_mediana"] == float(tri_py.media_ponderada_mediana)
    assert js_out["tri"]["media_ponderada_max"] == float(tri_py.media_ponderada_max)
    assert js_out["tri"]["horas_revisao_sm2"] == float(tri_py.horas_revisao_sm2)
    assert js_out["tri"]["ics_conteudo"] == tri_py.ics_conteudo
    assert len(js_out["tri"]["cronograma_semanal"]) == len(tri_py.cronograma_semanal)
    for py_b, js_b in zip(
        tri_py.cronograma_semanal, js_out["tri"]["cronograma_semanal"], strict=True
    ):
        assert js_b["disciplina"] == py_b.disciplina
        assert js_b["horas_semana"] == float(py_b.horas_semana)
        assert js_b["dia_sugerido"] == py_b.dia_sugerido

    assert js_out["acess"]["recursos_garantidos"] == acess_py.recursos_garantidos
    assert js_out["acess"]["checklist_documental_anonimo"] == acess_py.checklist_documental_anonimo
    assert js_out["acess"]["texto_recurso_administrativo"] == acess_py.texto_recurso_administrativo
    assert js_out["acess"]["alertas"] == acess_py.alertas

    assert js_out["creche"]["etapa_faixa"] == creche_py.etapa_faixa
    assert js_out["creche"]["direito_vaga_imediata"] == creche_py.direito_vaga_imediata
    assert js_out["creche"]["direito_transporte_gratuito"] == creche_py.direito_transporte_gratuito
    assert (
        js_out["creche"]["direito_alimentacao_adaptada"] == creche_py.direito_alimentacao_adaptada
    )
    assert js_out["creche"]["texto_protocolo_sugerido"] == creche_py.texto_protocolo_sugerido
    assert js_out["creche"]["alertas"] == creche_py.alertas
    assert js_out["tri"]["aviso_legal"] == tri_py.aviso_legal
    assert js_out["acess"]["aviso_legal"] == acess_py.aviso_legal
    assert js_out["creche"]["aviso_legal"] == creche_py.aviso_legal
    assert "DTSTAMP:20270301T000000Z" in tri_py.ics_conteudo
    assert "DTEND;VALUE=DATE:" in tri_py.ics_conteudo


def test_wbs18_review_regressions() -> None:
    # Tema 548 (RE 1.008.166) aplica-se à Educação Infantil (0-5 anos) na rede pública
    infantil = avaliar_creche_transporte_merenda(
        CrecheTransporteInput(idade_anos=2, rede_publica=True)
    )
    assert infantil.direito_vaga_imediata is True
    assert any("Tema 548" in a for a in infantil.alertas)

    pre = avaliar_creche_transporte_merenda(CrecheTransporteInput(idade_anos=5, rede_publica=True))
    assert pre.direito_vaga_imediata is True
    assert any("Tema 548" in a for a in pre.alertas)

    fund = avaliar_creche_transporte_merenda(
        CrecheTransporteInput(idade_anos=10, rede_publica=True)
    )
    assert fund.direito_vaga_imediata is False
    assert "Tema 548" not in fund.texto_protocolo_sugerido

    tri_data = load_tri_enem_faixas().model_dump(mode="json")
    proc = subprocess.run(
        [
            "node",
            "--input-type=module",
            "-e",
            """
import assert from "node:assert/strict";
import fs from "node:fs";
import { estimarTriECronograma } from "./web/js/tri-cronograma.js";
import { consultarAcessibilidadeProvas } from "./web/js/acessibilidade-provas.js";
import { avaliarCrecheTransporteMerenda } from "./web/js/creche-transporte.js";

const triData = JSON.parse(fs.readFileSync(0, "utf8"));
assert.throws(() => estimarTriECronograma({ acertos_lc: Number.NaN }, triData));
assert.throws(() => estimarTriECronograma({ peso_lc: 0 }, triData));
assert.throws(() => consultarAcessibilidadeProvas({ exame: "invalido" }));
assert.throws(() => consultarAcessibilidadeProvas({ condicoes: ["invalida"] }));
assert.throws(() => avaliarCrecheTransporteMerenda({ idade_anos: -1 }));
assert.throws(() => avaliarCrecheTransporteMerenda({ idade_anos: Number.NaN }));
console.log("OK");
""",
        ],
        input=json.dumps(tri_data),
        text=True,
        capture_output=True,
        cwd=ROOT,
        check=True,
    )
    assert proc.stdout.strip() == "OK"
