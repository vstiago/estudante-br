"""Testes unitários, ETL Sucupira, Zero-PII e paridade Python <-> JS para WBS 17 (v0.11.0)."""

from __future__ import annotations

import json
import subprocess
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from etl.compile_sucupira_catalog import compile_sucupira_csv
from pydantic import ValidationError

from estudante_br.pos_graduacao import (
    PosBolsasInput,
    SucupiraConsultaInput,
    avaliar_pos_graduacao_bolsas,
    consultar_catalogo_sucupira,
)


def test_pos_bolsas_acumulo_e_prorrogacao_parental() -> None:
    clt_ok = avaliar_pos_graduacao_bolsas(
        PosBolsasInput(
            nivel="doutorado",
            orgao_fomento="capes_ds",
            atividade_remunerada="clt_ou_servidor",
            anuencia_orientador_ppg=True,
            maternidade_paternidade_adocao=True,
            data_fim_bolsa_atual=date(2027, 3, 1),
            data_limite_defesa_atual=date(2027, 6, 1),
        )
    )
    assert clt_ok.valor_bolsa_mensal == Decimal("3100.00")
    assert clt_ok.acumulo_permitido is True
    assert clt_ok.prorrogacao_parental_dias == 180
    assert clt_ok.nova_data_fim_bolsa == date(2027, 8, 28)
    assert clt_ok.nova_data_limite_defesa == date(2027, 11, 28)

    dupla_bolsa = avaliar_pos_graduacao_bolsas(
        PosBolsasInput(
            nivel="mestrado",
            orgao_fomento="cnpq",
            atividade_remunerada="outra_bolsa_publica",
        )
    )
    assert dupla_bolsa.acumulo_permitido is False

    sem_anuencia = avaliar_pos_graduacao_bolsas(
        PosBolsasInput(
            nivel="pos_doc",
            orgao_fomento="capes_proex",
            atividade_remunerada="docencia_ou_pesquisa",
            anuencia_orientador_ppg=False,
        )
    )
    assert sem_anuencia.valor_bolsa_mensal == Decimal("5200.00")
    assert sem_anuencia.acumulo_permitido is False

    with pytest.raises(ValidationError):
        PosBolsasInput(
            nivel="mestrado",
            orgao_fomento="capes_ds",
            cpf="12345678901",  # type: ignore[call-arg]
        )


def test_sucupira_filtros_e_etl_csv(tmp_path: Path) -> None:
    res = consultar_catalogo_sucupira(SucupiraConsultaInput(uf="SP", conceito_minimo=7))
    assert res.total_encontrados == 2
    assert {p.ies_sigla for p in res.ppgs} == {"USP", "UNICAMP"}

    prof = consultar_catalogo_sucupira(
        SucupiraConsultaInput(modalidade="mestrado_profissional", conceito_minimo=3)
    )
    assert prof.total_encontrados >= 3

    sample_csv = tmp_path / "sucupira.csv"
    sample_csv.write_text(
        "CD_PROGRAMA_IES;NM_PROGRAMA_IES;SG_ENTIDADE_ENSINO;SG_UF_PROGRAMA;"
        "NM_MUNICIPIO_PROGRAMA_IES;NM_GRANDE_AREA_CONHECIMENTO;NM_AREA_AVALIACAO;"
        "CD_CONCEITO_PROGRAMA\n"
        "33002010001P0;Ciencia da Computacao;USP;SP;Sao Paulo;Exatas;Computacao;7\n"
        "32001010010P6;Saude Publica;UFMG;MG;Belo Horizonte;Saude;Saude Coletiva;6\n",
        encoding="utf-8",
    )
    out_gz = tmp_path / "sucupira.json.gz"
    out_man = tmp_path / "sucupira-manifest.json"
    manifest = compile_sucupira_csv(sample_csv, out_gz, out_man)
    assert manifest["total_ppgs"] == 2
    assert len(manifest["sha256"]) == 64
    assert out_gz.exists() and out_man.exists()


def test_python_js_parity_wbs17() -> None:
    root = Path(__file__).resolve().parent.parent
    params_data = json.loads((root / "web" / "data" / "params.json").read_text(encoding="utf-8"))

    bolsa_in = PosBolsasInput(
        nivel="doutorado",
        orgao_fomento="capes_ds",
        atividade_remunerada="clt_ou_servidor",
        anuencia_orientador_ppg=True,
        maternidade_paternidade_adocao=True,
        data_fim_bolsa_atual=date(2027, 3, 1),
        data_limite_defesa_atual=date(2027, 6, 1),
    )
    suc_in = SucupiraConsultaInput(conceito_minimo=6)

    bolsa_py = avaliar_pos_graduacao_bolsas(bolsa_in)
    suc_py = consultar_catalogo_sucupira(suc_in)

    payload = json.dumps(
        {
            "params": params_data["parametros"]["2026-12"],
            "sucupira_ppgs": params_data["sucupira_ppgs"],
            "bolsa_in": bolsa_in.model_dump(mode="json"),
            "suc_in": suc_in.model_dump(mode="json"),
        }
    )
    script = """
import { avaliarPosGraduacaoBolsas, consultarCatalogoSucupira } from './web/js/pos-graduacao.js';
import fs from 'node:fs';

const d = JSON.parse(fs.readFileSync(0, 'utf8'));
console.log(JSON.stringify({
  bolsa: avaliarPosGraduacaoBolsas(d.bolsa_in, d.params),
  suc: consultarCatalogoSucupira(d.suc_in, d.sucupira_ppgs),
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

    assert Decimal(str(js["bolsa"]["valor_bolsa_mensal"])).quantize(Decimal("0.01")) == (
        bolsa_py.valor_bolsa_mensal
    )
    assert js["bolsa"]["acumulo_permitido"] == bolsa_py.acumulo_permitido
    assert js["bolsa"]["prorrogacao_parental_dias"] == bolsa_py.prorrogacao_parental_dias
    assert js["bolsa"]["nova_data_fim_bolsa"] == bolsa_py.nova_data_fim_bolsa.isoformat()  # type: ignore[union-attr]
    assert js["bolsa"]["nova_data_limite_defesa"] == bolsa_py.nova_data_limite_defesa.isoformat()  # type: ignore[union-attr]

    assert js["suc"]["total_encontrados"] == suc_py.total_encontrados
    assert [p["codigo"] for p in js["suc"]["ppgs"]] == [p.codigo for p in suc_py.ppgs]


def test_wbs17_review_regressions(tmp_path: Path) -> None:
    import json
    import subprocess

    from etl.compile_sucupira_catalog import compile_sucupira_csv

    empty_csv = tmp_path / "empty.csv"
    empty_csv.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="vazio"):
        compile_sucupira_csv(empty_csv, tmp_path / "out.json.gz", tmp_path / "man.json")

    bolsa_nenhuma = avaliar_pos_graduacao_bolsas(
        PosBolsasInput(nivel="mestrado", atividade_remunerada="nenhuma")
    )
    assert "acúmulo" not in bolsa_nenhuma.texto_protocolo_sugerido.lower()

    suc_fold = consultar_catalogo_sucupira(SucupiraConsultaInput(area_busca="computacao"))
    assert suc_fold.total_encontrados >= 1

    root = Path(__file__).resolve().parent.parent
    params_data = json.loads((root / "web" / "data" / "params.json").read_text(encoding="utf-8"))
    payload = json.dumps(
        {
            "params": params_data["parametros"]["2026-12"],
            "sucupira_ppgs": params_data["sucupira_ppgs"],
        }
    )
    script = """
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { avaliarPosGraduacaoBolsas, consultarCatalogoSucupira } from './web/js/pos-graduacao.js';

const d = JSON.parse(fs.readFileSync(0, 'utf8'));
assert.throws(() => avaliarPosGraduacaoBolsas(
  {
    nivel: 'mestrado',
    maternidade_paternidade_adocao: true,
    data_fim_bolsa_atual: '2026-02-31',
  },
  d.params,
));
const b = avaliarPosGraduacaoBolsas(
  { nivel: 'mestrado', atividade_remunerada: 'nenhuma' },
  d.params,
);
assert.ok(!b.texto_protocolo_sugerido.toLowerCase().includes('acúmulo'));
assert.throws(() => consultarCatalogoSucupira(
  { conceito_minimo: Number.NaN },
  d.sucupira_ppgs,
));
const sf = consultarCatalogoSucupira({ area_busca: 'computacao' }, d.sucupira_ppgs);
assert.ok(sf.total_encontrados >= 1);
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
