"""Testes unitários, Zero-PII e paridade Python <-> JS para WBS 16 (v0.10.0)."""

from __future__ import annotations

import json
import subprocess
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

from estudante_br.graduacao import (
    AbntReferenciaInput,
    CrIraInput,
    ExtensaoAccInput,
    GrupoAccInput,
    IesPrivadaInput,
    auditar_direitos_ies_privada,
    avaliar_extensao_e_acc,
    calcular_cr_ira_e_jubilamento,
    gerar_e_validar_abnt,
)


def test_cr_ira_conversao_e_risco_jubilamento() -> None:
    res = calcular_cr_ira_e_jubilamento(
        CrIraInput(
            escala="nota_10",
            cr_atual=Decimal("6.8"),
            creditos_concluidos=80,
            creditos_restantes_proximos=20,
            cr_meta=Decimal("7.0"),
            semestres_cursados=13,
            prazo_maximo_semestres=14,
            mencao_ou_conceito_converter="SS",
        )
    )
    assert res.cr_escala_10 == Decimal("6.80")
    assert res.cr_escala_100 == Decimal("68.00")
    assert res.gpa_4_equivalente == Decimal("2.72")
    assert res.nota_media_necessaria_proximos == Decimal("7.80")
    assert res.meta_viavel is True
    assert res.risco_jubilamento == "critico"
    assert res.conversao_mencao is not None
    assert res.conversao_mencao.gpa_4 == Decimal("4.00")

    with pytest.raises(ValidationError):
        CrIraInput(
            cr_atual=Decimal("7"),
            creditos_concluidos=40,
            cpf="12345678901",  # type: ignore[call-arg]
        )


def test_extensao_acc_tetos_e_10pct() -> None:
    res = avaliar_extensao_e_acc(
        ExtensaoAccInput(
            carga_horaria_total_curso=Decimal("3000"),
            horas_extensao_realizadas=Decimal("180"),
            meta_acc_horas=Decimal("200"),
            grupos_acc=[
                GrupoAccInput(
                    categoria="ensino",
                    horas_realizadas=Decimal("40"),
                    teto_categoria=Decimal("60"),
                ),
                GrupoAccInput(
                    categoria="pesquisa",
                    horas_realizadas=Decimal("90"),
                    teto_categoria=Decimal("80"),
                ),
            ],
        )
    )
    assert res.meta_extensao_10pct == Decimal("300.00")
    assert res.horas_extensao_faltantes == Decimal("120.00")
    assert res.extensao_cumprida is False
    assert res.total_acc_aproveitadas == Decimal("120.00")
    assert res.total_acc_excedentes == Decimal("10.00")
    assert res.acc_cumprida is False


def test_ies_privada_regras_principais() -> None:
    ret = auditar_direitos_ies_privada(
        IesPrivadaInput(situacao="retencao_documentos_inadimplencia")
    )
    assert ret.irregularidade_detectada is True
    assert "9.870/1999" in ret.fundamentacao

    exo_ok = auditar_direitos_ies_privada(
        IesPrivadaInput(
            situacao="transferencia_ex_officio",
            servidor_publico_ou_militar=True,
            ies_origem_tipo="publica",
            ies_destino_tipo="publica",
        )
    )
    assert exo_ok.irregularidade_detectada is True

    exo_nao_congenere = auditar_direitos_ies_privada(
        IesPrivadaInput(
            situacao="transferencia_ex_officio",
            servidor_publico_ou_militar=True,
            ies_origem_tipo="privada",
            ies_destino_tipo="publica",
        )
    )
    assert exo_nao_congenere.irregularidade_detectada is False

    canc = auditar_direitos_ies_privada(
        IesPrivadaInput(
            situacao="cancelamento_matricula",
            percentual_retido=Decimal("25"),
        )
    )
    assert canc.irregularidade_detectada is True


def test_abnt_nbr_6023_e_10520_2023() -> None:
    res = gerar_e_validar_abnt(
        AbntReferenciaInput(
            tipo_obra="livro",
            autoria="SILVA, Maria",
            titulo_obra="Educação aberta",
            local_publicacao="São Paulo",
            editora="Editora Aberta",
            ano_publicacao="2024",
            citacao_texto='Segundo (SILVA, 2024), "a ciência aberta amplia o acesso público".',
        )
    )
    assert res.referencia_formatada == (
        "SILVA, MARIA. Educação aberta. São Paulo: Editora Aberta, 2024."
    )
    assert res.citacao_parenteses_2023 == "(Silva, 2024)"
    assert res.citacao_valida_nbr_10520_2023 is False
    assert any("NBR 10520:2023" in a for a in res.alertas_citacao)
    assert any("página" in a for a in res.alertas_citacao)


def test_python_js_parity_wbs16() -> None:
    root = Path(__file__).resolve().parent.parent
    cr_in = CrIraInput(
        escala="nota_10",
        cr_atual=Decimal("6.8"),
        creditos_concluidos=80,
        creditos_restantes_proximos=20,
        cr_meta=Decimal("7.0"),
        semestres_cursados=12,
        prazo_maximo_semestres=14,
        mencao_ou_conceito_converter="MS",
    )
    acc_in = ExtensaoAccInput(
        carga_horaria_total_curso=Decimal("3000"),
        horas_extensao_realizadas=Decimal("180"),
        meta_acc_horas=Decimal("200"),
        grupos_acc=[
            GrupoAccInput(
                categoria="pesquisa",
                horas_realizadas=Decimal("90"),
                teto_categoria=Decimal("80"),
            )
        ],
    )
    ies_in = IesPrivadaInput(
        situacao="taxa_emissao_diploma",
        valor_cobrado=Decimal("250"),
    )
    abnt_in = AbntReferenciaInput(
        tipo_obra="livro",
        autoria="SILVA, Maria",
        titulo_obra="Educação aberta",
        local_publicacao="São Paulo",
        editora="Editora Aberta",
        ano_publicacao="2024",
        citacao_texto='(SILVA, 2024) et al "trecho longo de citacao direta"',
    )

    cr_py = calcular_cr_ira_e_jubilamento(cr_in)
    acc_py = avaliar_extensao_e_acc(acc_in)
    ies_py = auditar_direitos_ies_privada(ies_in)
    abnt_py = gerar_e_validar_abnt(abnt_in)

    payload = json.dumps(
        {
            "cr_in": cr_in.model_dump(mode="json"),
            "acc_in": acc_in.model_dump(mode="json"),
            "ies_in": ies_in.model_dump(mode="json"),
            "abnt_in": abnt_in.model_dump(mode="json"),
        }
    )
    script = """
import { calcularCrIraEJubilamento } from './web/js/cr-ira.js';
import { avaliarExtensaoEAcc } from './web/js/extensao-acc.js';
import { auditarDireitosIesPrivada } from './web/js/ies-privada.js';
import { gerarEValidarAbnt } from './web/js/abnt.js';
import fs from 'node:fs';

const d = JSON.parse(fs.readFileSync(0, 'utf8'));
console.log(JSON.stringify({
  cr: calcularCrIraEJubilamento(d.cr_in),
  acc: avaliarExtensaoEAcc(d.acc_in),
  ies: auditarDireitosIesPrivada(d.ies_in),
  abnt: gerarEValidarAbnt(d.abnt_in),
}));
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

    assert Decimal(str(js["cr"]["cr_escala_10"])).quantize(Decimal("0.01")) == cr_py.cr_escala_10
    assert Decimal(str(js["cr"]["gpa_4_equivalente"])).quantize(Decimal("0.01")) == (
        cr_py.gpa_4_equivalente
    )
    assert Decimal(str(js["cr"]["nota_media_necessaria_proximos"])).quantize(Decimal("0.01")) == (
        cr_py.nota_media_necessaria_proximos
    )
    assert js["cr"]["risco_jubilamento"] == cr_py.risco_jubilamento

    assert Decimal(str(js["acc"]["meta_extensao_10pct"])).quantize(Decimal("0.01")) == (
        acc_py.meta_extensao_10pct
    )
    assert Decimal(str(js["acc"]["total_acc_aproveitadas"])).quantize(Decimal("0.01")) == (
        acc_py.total_acc_aproveitadas
    )
    assert Decimal(str(js["acc"]["total_acc_excedentes"])).quantize(Decimal("0.01")) == (
        acc_py.total_acc_excedentes
    )

    assert js["ies"]["irregularidade_detectada"] == ies_py.irregularidade_detectada
    assert js["ies"]["fundamentacao"] == ies_py.fundamentacao

    assert js["abnt"]["referencia_formatada"] == abnt_py.referencia_formatada
    assert js["abnt"]["citacao_parenteses_2023"] == abnt_py.citacao_parenteses_2023
    assert js["abnt"]["citacao_valida_nbr_10520_2023"] == abnt_py.citacao_valida_nbr_10520_2023
    assert len(js["abnt"]["alertas_citacao"]) == len(abnt_py.alertas_citacao)
    assert js["cr"]["aviso_legal"] == cr_py.aviso_legal
    assert js["acc"]["aviso_legal"] == acc_py.aviso_legal
    assert js["ies"]["aviso_legal"] == ies_py.aviso_legal
    assert js["abnt"]["aviso_legal"] == abnt_py.aviso_legal


def test_wbs16_review_regressions() -> None:
    import subprocess
    from pathlib import Path

    # carga_horaria_total_curso=0.01 rejeitada (evita DivisionUndefined)
    with pytest.raises(ValidationError):
        ExtensaoAccInput(carga_horaria_total_curso=Decimal("0.01"))

    # Múltiplos autores entre parênteses + aspas tipográficas
    abnt_multi = gerar_e_validar_abnt(
        AbntReferenciaInput(
            autoria="SILVA, Maria",
            titulo_obra="Pesquisa aberta",
            ano_publicacao="2024",
            citacao_texto=(
                "Como afirmam (SILVA; SOUZA, 2020) e \u201ctrecho direto longo sem pagina\u201d."
            ),
        )
    )
    assert any("(Silva; Souza, 2020)" in a for a in abnt_multi.alertas_citacao)
    assert any("sem indicação de página" in a for a in abnt_multi.alertas_citacao)

    root = Path(__file__).resolve().parent.parent
    script = """
import assert from 'node:assert/strict';
import { calcularCrIraEJubilamento } from './web/js/cr-ira.js';
import { avaliarExtensaoEAcc } from './web/js/extensao-acc.js';
import { auditarDireitosIesPrivada } from './web/js/ies-privada.js';
import { gerarEValidarAbnt } from './web/js/abnt.js';

assert.throws(() => calcularCrIraEJubilamento({ escala: 'nota_10', cr_atual: -1 }));
assert.throws(() => calcularCrIraEJubilamento({ escala: 'invalida', cr_atual: 7 }));
assert.throws(() => avaliarExtensaoEAcc({ carga_horaria_total_curso: 0.5 }));
assert.throws(() => auditarDireitosIesPrivada({ situacao: 'desconhecida' }));

const canc = auditarDireitosIesPrivada({
  situacao: 'cancelamento_matricula',
  percentual_retido: '',
});
assert.ok(canc.alertas.some((a) => a.includes('Informe o percentual')));

const abnt = gerarEValidarAbnt({
  autoria: 'SILVA, Maria',
  titulo_obra: 'Pesquisa aberta',
  ano_publicacao: '2024',
  citacao_texto:
    'Como afirmam (SILVA; SOUZA, 2020) e \\u201ctrecho direto longo sem pagina\\u201d.',
});
assert.ok(abnt.alertas_citacao.some((a) => a.includes('(Silva; Souza, 2020)')));
assert.ok(abnt.alertas_citacao.some((a) => a.includes('sem indicação de página')));
console.log('OK');
"""
    proc = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=root,
        text=True,
        capture_output=True,
        check=True,
    )
    assert proc.stdout.strip() == "OK"
