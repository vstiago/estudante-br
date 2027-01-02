"""Testes unitários do motor determinístico ProUni (WBS 20.3.1) e core/qualidade.py."""

from __future__ import annotations

import gzip
import hashlib
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from estudante_br.acesso import (
    ProuniEnemEdicaoInput,
    ProuniOfertasInput,
    consultar_prouni_ofertas,
    consultar_prouni_ofertas_com_shard,
)
from estudante_br.core.params import load_params
from estudante_br.core.qualidade import (
    IndicadoresQualidadeEmec,
    PeDeMeiaBadge,
    build_pe_de_meia_licenciaturas_badge,
)
from estudante_br.sisu import engine as sisu_engine

_SYNTH_NOTE = "Fixture sintética curada para testes offline (não representa cortes oficiais)"


def _synthetic_df_shard() -> dict[str, Any]:
    return {
        "schema_version": "1.0",
        "schema": "prouni-uf-v1",
        "uf": "DF",
        "generated_at": "2027-01-10T12:00:00Z",
        "edicoes": ["2025-2", "2026-1", "2026-2"],
        "modalidades_cobertas": ["AC"],
        "ensino_coberto": ["Presencial", "Semipresencial", "EaD"],
        "tables": {
            "cursos": [
                "Direito",
                "Pedagogia",
                "Matemática",
                "Administração",
                "Engenharia de Software",
                "Física",
                "História",
            ],
            "ies_sigla": ["CUEDF", "FEAC", "FNEX"],
            "ies_nome": [
                "Centro Universitário Exemplo DF (Sintético)",
                "Faculdade Exemplo Águas Claras (Sintética)",
                "Faculdade Nova Exemplo (Sintética)",
            ],
            "campi": ["Campus Asa Norte", "Unidade Águas Claras", "Campus Taguatinga"],
            "municipios": ["Brasília", "Taguatinga"],
            "graus": ["Bacharelado", "Licenciatura"],
            "turnos": ["Noturno", "Matutino", "Integral", "Curso a distância"],
            "ensino": ["Presencial", "Semipresencial", "EaD"],
            "mod_codigos": ["AC"],
        },
        "ofertas": [
            # 0. Direito Presencial Integral — cortes [640, 650, 660], mediana 650, vagas 4
            [
                999001,
                999101,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                0,
                "I",
                {
                    "vagas_ult_edicao": {"0": 4},
                    "semestres_ofertados": {"0": [0, 1, 2]},
                    "cortes_chamada_1": {"0": [640.0, 650.0, 660.0]},
                },
            ],
            # 1. Pedagogia Presencial Integral — [620, null, 640], mediana 630, vagas 2 (micro)
            [
                999001,
                999102,
                1,
                0,
                0,
                0,
                0,
                1,
                1,
                0,
                "I",
                {
                    "vagas_ult_edicao": {"0": 2},
                    "semestres_ofertados": {"0": [0, 1, 2]},
                    "cortes_chamada_1": {"0": [620.0, None, 640.0]},
                },
            ],
            # 2. Matemática Semipresencial Parcial — Licenciatura (Pé-de-Meia BLOQUEADO!)
            [
                999002,
                999201,
                2,
                1,
                1,
                1,
                0,
                1,
                0,
                1,
                "P",
                {
                    "vagas_ult_edicao": {"0": 6},
                    "semestres_ofertados": {"0": [0, 2]},
                    "cortes_chamada_1": {"0": [510.0, None, 530.0]},
                },
            ],
            # 3. Administração Presencial Parcial — conceito 2 (alerta_regularidade)
            [
                999002,
                999202,
                3,
                1,
                1,
                1,
                0,
                0,
                0,
                0,
                "P",
                {
                    "vagas_ult_edicao": {"0": 8},
                    "semestres_ofertados": {"0": [0, 1, 2]},
                    "cortes_chamada_1": {"0": [700.0, 710.0, 720.0]},
                },
            ],
            # 4. Eng. Software Presencial Integral — SC (Sem Conceito) + corte alto
            [
                999003,
                999301,
                4,
                2,
                2,
                2,
                1,
                0,
                2,
                0,
                "I",
                {
                    "vagas_ult_edicao": {"0": 1},
                    "semestres_ofertados": {"0": [0, 1, 2]},
                    "cortes_chamada_1": {"0": [680.0, 690.0, 695.0]},
                },
            ],
            # 5. Física Presencial Parcial — sem nenhum corte (todos null)
            [
                999003,
                999302,
                5,
                2,
                2,
                2,
                1,
                1,
                0,
                0,
                "P",
                {
                    "vagas_ult_edicao": {"0": 3},
                    "semestres_ofertados": {"0": [2]},
                    "cortes_chamada_1": {"0": [None, None, None]},
                },
            ],
            # 6. História EaD Parcial — Licenciatura (Pé-de-Meia BLOQUEADO!)
            [
                999001,
                999103,
                6,
                0,
                0,
                0,
                0,
                1,
                3,
                2,
                "P",
                {
                    "vagas_ult_edicao": {"0": 10},
                    "semestres_ofertados": {"0": [0, 1, 2]},
                    "cortes_chamada_1": {"0": [480.0, 485.0, 490.0]},
                },
            ],
        ],
        "qualidade_meta": {
            "ciclo_enade": [2021, 2022, 2023, 2025],
            "ciclo_cpc": [2021, 2022, 2023],
            "ciclo_igc": [2021, 2022, 2023],
            "ciclo_enamed": [2025, 2026],
            "fonte": _SYNTH_NOTE,
        },
        "qualidade_ies": {
            "999001": [4, 3.42, 2023],
            "999002": [2, 1.78, 2023],
            "999003": ["SC", None, 2023],
        },
        "qualidade_cursos": {
            "999101": [4, 2022, 4, 3.6, 2022, 0],
            "999102": [5, 2026, 4, 3.9, 2023, 1],
            "999201": [3, 2021, 3, 2.8, 2021, 0],
            "999202": [2, 2022, 2, 1.7, 2022, 0],
            "999301": ["SC", 2025, None, None, None, 0],
        },
    }


def _write_temp_prouni_catalog(tmp_path: Path, shard: dict[str, Any]) -> Path:
    gz = gzip.compress(json.dumps(shard, ensure_ascii=False).encode("utf-8"), mtime=0)
    shard_path = tmp_path / "prouni-DF.json.gz"
    shard_path.write_bytes(gz)
    manifest = {
        "schema_version": "1.0",
        "schema": "prouni-uf-v1",
        "generated_at": "2027-01-10T12:00:00Z",
        "release_tag": "data-prouni-2026-2",
        "fonte": _SYNTH_NOTE,
        "status": "ok",
        "edicoes": shard["edicoes"],
        "modalidades_cobertas": shard["modalidades_cobertas"],
        "ensino_coberto": shard["ensino_coberto"],
        "regime_cotas_por_edicao": {
            "2025-2": "fila_exclusiva",
            "2026-1": "fila_exclusiva",
            "2026-2": "cascata_ac",
        },
        "total_ofertas": len(shard["ofertas"]),
        "total_ufs": 1,
        "emec_cobertura_ies_pct": 100.0,
        "ufs": {
            "DF": {
                "uf": "DF",
                "filename": "prouni-DF.json.gz",
                "sha256": hashlib.sha256(gz).hexdigest(),
                "size_bytes": len(gz),
                "total_ofertas": len(shard["ofertas"]),
                "total_ies": len({of[0] for of in shard["ofertas"]}),
                "ofertas_com_corte": 6,
                "qualidade_ies_cobertas": len(shard["qualidade_ies"]),
                "qualidade_cursos_cobertos": len(shard["qualidade_cursos"]),
            }
        },
        "resumo_nacional": None,
    }
    (tmp_path / "prouni-manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return shard_path


def test_core_qualidade_reexported_by_sisu_engine() -> None:
    assert sisu_engine.IndicadoresQualidadeEmec is IndicadoresQualidadeEmec
    assert sisu_engine.PeDeMeiaBadge is PeDeMeiaBadge

    pm_cfg = load_params("2027-01").pe_de_meia_licenciaturas
    assert (
        build_pe_de_meia_licenciaturas_badge(
            grau="Licenciatura",
            media_simples=Decimal("660.00"),
            elegivel_base=True,
            pm_cfg=pm_cfg,
            modalidade_ensino="Presencial",
        )
        is not None
    )
    assert (
        build_pe_de_meia_licenciaturas_badge(
            grau="Licenciatura",
            media_simples=Decimal("660.00"),
            elegivel_base=True,
            pm_cfg=pm_cfg,
            modalidade_ensino="Semipresencial",
        )
        is None
    )
    assert (
        build_pe_de_meia_licenciaturas_badge(
            grau="Licenciatura",
            media_simples=Decimal("660.00"),
            elegivel_base=True,
            pm_cfg=pm_cfg,
            modalidade_ensino="EaD",
        )
        is None
    )


def test_two_editions_discard_treineiro_redacao_zero_and_tiebreak() -> None:
    shard = _synthetic_df_shard()
    res = consultar_prouni_ofertas_com_shard(
        ProuniOfertasInput(
            uf="DF",
            edicoes_enem=[
                # Descartada: treineiro
                ProuniEnemEdicaoInput(
                    ano=2025,
                    linguagens=Decimal("800"),
                    humanas=Decimal("800"),
                    natureza=Decimal("800"),
                    matematica=Decimal("800"),
                    redacao=Decimal("900"),
                    treineiro=True,
                ),
                # Válida: média 660.00
                ProuniEnemEdicaoInput(
                    ano=2026,
                    linguagens=Decimal("620"),
                    humanas=Decimal("600"),
                    natureza=Decimal("640"),
                    matematica=Decimal("660"),
                    redacao=Decimal("780"),
                ),
            ],
        ),
        shard,
        catalogo_origem="sintetico",
        catalogo_sha256="0" * 64,
    )
    assert res.melhor_edicao_ano == 2026
    assert res.media_simples_selecionada == Decimal("660.00")
    assert res.atende_piso_enem is True
    assert res.edicoes_validas == [2026]
    assert len(res.edicoes_descartadas) == 1 and "treineiro" in res.edicoes_descartadas[0]
    assert res.vetor_desempate.ordem_oficial == [
        "redacao",
        "linguagens",
        "matematica",
        "natureza",
        "humanas",
    ]
    assert res.vetor_desempate.redacao == Decimal("780.00")

    # Redação zerada descartada
    res_zero = consultar_prouni_ofertas_com_shard(
        ProuniOfertasInput(
            uf="DF",
            edicoes_enem=[
                ProuniEnemEdicaoInput(
                    ano=2026,
                    linguagens=Decimal("700"),
                    humanas=Decimal("700"),
                    natureza=Decimal("700"),
                    matematica=Decimal("700"),
                    redacao=Decimal("0"),
                )
            ],
        ),
        shard,
        catalogo_origem="sintetico",
        catalogo_sha256="0" * 64,
    )
    assert res_zero.melhor_edicao_ano is None
    assert res_zero.media_simples_selecionada is None
    assert res_zero.atende_piso_enem is False
    assert any("redação zerada" in d for d in res_zero.edicoes_descartadas)

    # Desempate entre 2 edições com média idêntica (650.00) -> maior Redação vence
    res_tie = consultar_prouni_ofertas_com_shard(
        ProuniOfertasInput(
            uf="DF",
            edicoes_enem=[
                ProuniEnemEdicaoInput(
                    ano=2025,
                    linguagens=Decimal("600"),
                    humanas=Decimal("600"),
                    natureza=Decimal("600"),
                    matematica=Decimal("600"),
                    redacao=Decimal("850"),
                ),
                ProuniEnemEdicaoInput(
                    ano=2026,
                    linguagens=Decimal("650"),
                    humanas=Decimal("650"),
                    natureza=Decimal("650"),
                    matematica=Decimal("650"),
                    redacao=Decimal("650"),
                ),
            ],
        ),
        shard,
        catalogo_origem="sintetico",
        catalogo_sha256="0" * 64,
    )
    assert res_tie.melhor_edicao_ano == 2025
    assert res_tie.vetor_desempate.redacao == Decimal("850.00")


def test_metrics_null_exclusion_situations_pe_de_meia_and_alerts(tmp_path: Path) -> None:
    shard = _synthetic_df_shard()
    shard_path = _write_temp_prouni_catalog(tmp_path, shard)

    # Média 670.00:
    # - Direito [640..660] -> acima_faixa_historica
    # - Pedagogia Presencial [620, null, 640] -> mediana 630, micro=True, Pé-de-Meia ATIVO!
    # - Eng. Software [680..695] -> proximo_ao_piso (670 >= 680 - 15), SC
    # - Administração [700..720] -> abaixo_faixa_historica, alerta_regularidade
    # - Física [null, null, null] -> sem_corte_historico
    # - Matemática Semipresencial -> Pé-de-Meia None!
    # - História EaD -> Pé-de-Meia None!
    res = consultar_prouni_ofertas(
        ProuniOfertasInput(
            uf="DF",
            nota_media_enem=Decimal("670.00"),
            nota_redacao_enem=Decimal("740"),
            perfil_escolar="bolsista_integral_privada",
            ppi=True,
            pcd=True,
        ),
        catalog_path=shard_path,
    )
    assert res.status == "ok"
    assert res.total_ofertas_filtradas == 7
    by_curso = {o.curso: o for o in res.ofertas}

    assert by_curso["Direito"].situacao_referencia == "acima_faixa_historica"
    assert by_curso["Direito"].corte_mediana == Decimal("650.00")
    assert by_curso["Direito"].oferta_micro is False

    ped = by_curso["Pedagogia"]
    assert ped.cortes_por_edicao["2026-1"] is None
    assert ped.n_semestres_ofertados == 3
    assert ped.n_semestres_com_corte == 2
    assert ped.corte_min == Decimal("620.00")
    assert ped.corte_mediana == Decimal("630.00")
    assert ped.corte_max == Decimal("640.00")
    assert ped.oferta_micro is True
    assert ped.pe_de_meia_licenciaturas is not None
    assert ped.pe_de_meia_licenciaturas.elegivel_por_nota_e_grau is True
    assert ped.qualidade_emec is not None and ped.qualidade_emec.enamed is True

    assert by_curso["Matemática"].pe_de_meia_licenciaturas is None
    assert by_curso["História"].pe_de_meia_licenciaturas is None

    assert by_curso["Engenharia de Software"].situacao_referencia == "proximo_ao_piso"
    assert by_curso["Engenharia de Software"].qualidade_emec is not None
    assert by_curso["Engenharia de Software"].qualidade_emec.status_qualidade == "sem_conceito"

    assert by_curso["Administração"].situacao_referencia == "abaixo_faixa_historica"
    assert by_curso["Administração"].qualidade_emec is not None
    assert by_curso["Administração"].qualidade_emec.status_qualidade == "alerta_regularidade"

    fis = by_curso["Física"]
    assert fis.situacao_referencia == "sem_corte_historico"
    assert fis.corte_min is None and fis.corte_mediana is None and fis.corte_max is None
    assert fis.n_semestres_ofertados == 1 and fis.n_semestres_com_corte == 0

    # Alertas: prioridade 14.350, MVP cotas PPI/PcD, e quebra Decreto 12.917/2026
    assert any("14.350/2022" in a for a in res.alertas)
    assert any("PPI" in a and "MVP" in a for a in res.alertas)
    assert any("PcD" in a and "MVP" in a for a in res.alertas)
    assert any("12.917/2026" in a for a in res.alertas)

    # Teste na_faixa_historica
    res_in = consultar_prouni_ofertas_com_shard(
        ProuniOfertasInput(uf="DF", nota_media_enem=Decimal("650.00"), curso_busca="direito"),
        shard,
        catalogo_origem="sintetico",
        catalogo_sha256="0" * 64,
    )
    assert len(res_in.ofertas) == 1
    assert res_in.ofertas[0].situacao_referencia == "na_faixa_historica"


def test_filters_zero_pii_and_awaiting_snapshot() -> None:
    shard = _synthetic_df_shard()
    # Filtros combinados
    res_filt = consultar_prouni_ofertas_com_shard(
        ProuniOfertasInput(
            uf="DF",
            nota_media_enem=Decimal("600.00"),
            tipo_bolsa="parcial_50",
            modalidade_ensino="Presencial",
            ocultar_alerta_regularidade=True,
            somente_com_corte=True,
        ),
        shard,
        catalogo_origem="sintetico",
        catalogo_sha256="0" * 64,
    )
    # Administração (alerta_regularidade) e Física (sem corte) filtradas fora
    assert res_filt.total_ofertas_filtradas == 0

    res_mun = consultar_prouni_ofertas_com_shard(
        ProuniOfertasInput(uf="DF", municipio_busca="taguatinga", ies_busca="fnex"),
        shard,
        catalogo_origem="sintetico",
        catalogo_sha256="0" * 64,
    )
    assert res_mun.total_ofertas_filtradas == 2

    # Piso < 450
    res_low = consultar_prouni_ofertas_com_shard(
        ProuniOfertasInput(uf="DF", nota_media_enem=Decimal("449.99")),
        shard,
        catalogo_origem="sintetico",
        catalogo_sha256="0" * 64,
    )
    assert res_low.atende_piso_enem is False
    assert any("450.00" in a for a in res_low.alertas)

    # Zero-PII: chave proibida e CPF/email em campo textual
    with pytest.raises(ValidationError):
        ProuniOfertasInput(uf="DF", cpf="12345678901")  # type: ignore[call-arg]
    with pytest.raises(ValidationError):
        ProuniOfertasInput(uf="DF", curso_busca="Direito 123.456.789-01")
    with pytest.raises(ValidationError):
        ProuniOfertasInput(uf="DF", ies_busca="contato@ies.edu.br")

    # awaiting_snapshot gracioso com manifesto embutido
    res_wait = consultar_prouni_ofertas(ProuniOfertasInput(uf="DF", nota_media_enem=Decimal("650")))
    assert res_wait.status == "awaiting_snapshot"
    assert res_wait.ofertas == []
    assert any("awaiting_snapshot" in a for a in res_wait.alertas)


def test_b1_b2_bool_rejection_exact_sum_and_median_round_half_up() -> None:
    from estudante_br.acesso.prouni_ofertas import _calcular_mediana

    shard = _synthetic_df_shard()

    # B-1: media=None não fabrica badge Pé-de-Meia "0.00"
    res_no_score = consultar_prouni_ofertas_com_shard(
        ProuniOfertasInput(uf="DF", curso_busca="pedagogia"),
        shard,
        catalogo_origem="sintetico",
        catalogo_sha256="0" * 64,
    )
    assert res_no_score.media_simples_selecionada is None
    assert len(res_no_score.ofertas) == 1
    assert res_no_score.ofertas[0].pe_de_meia_licenciaturas is None

    # B-2: professor_rede_publica (1ª faixa) não recebe alerta falso de prioridade inferior
    res_prof = consultar_prouni_ofertas_com_shard(
        ProuniOfertasInput(
            uf="DF",
            nota_media_enem=Decimal("660.00"),
            perfil_escolar="professor_rede_publica",
        ),
        shard,
        catalogo_origem="sintetico",
        catalogo_sha256="0" * 64,
    )
    assert not any("concorrem após faixas prioritárias" in a for a in res_prof.alertas)

    # Rejeita bool em campos Decimal
    with pytest.raises(ValidationError):
        ProuniOfertasInput(uf="DF", nota_media_enem=True)  # type: ignore[arg-type]
    with pytest.raises(ValidationError):
        ProuniEnemEdicaoInput(
            ano=2026,
            linguagens=Decimal("600"),
            humanas=Decimal("600"),
            natureza=Decimal("600"),
            matematica=Decimal("600"),
            redacao=True,  # type: ignore[arg-type]
        )

    # Soma exata evita perda por arredondamento na comparação de 2 edições
    # 2025: soma 3250.02 (média 650.004 -> 650.00) vs 2026: soma 3250.00 (média 650.00)
    res_exact = consultar_prouni_ofertas_com_shard(
        ProuniOfertasInput(
            uf="DF",
            edicoes_enem=[
                ProuniEnemEdicaoInput(
                    ano=2025,
                    linguagens=Decimal("650.02"),
                    humanas=Decimal("650"),
                    natureza=Decimal("650"),
                    matematica=Decimal("650"),
                    redacao=Decimal("650"),
                ),
                ProuniEnemEdicaoInput(
                    ano=2026,
                    linguagens=Decimal("600"),
                    humanas=Decimal("600"),
                    natureza=Decimal("600"),
                    matematica=Decimal("600"),
                    redacao=Decimal("850"),
                ),
            ],
        ),
        shard,
        catalogo_origem="sintetico",
        catalogo_sha256="0" * 64,
    )
    assert res_exact.melhor_edicao_ano == 2025
    assert res_exact.media_simples_selecionada == Decimal("650.00")

    # ROUND_HALF_UP (.xx5) na mediana par: (650.00 + 650.01) / 2 = 650.005 -> 650.01
    assert _calcular_mediana([Decimal("650.00"), Decimal("650.01")]) == Decimal("650.01")
    assert _calcular_mediana([Decimal("650.02"), Decimal("650.03")]) == Decimal("650.03")


def test_post_lai_cascade_calls_ocupacao_and_mvp_alert() -> None:
    shard = _synthetic_df_shard()

    # cota_aplicavel="PPI" em shard MVP (apenas AC) ainda emite alerta de escopo MVP
    res_mvp = consultar_prouni_ofertas_com_shard(
        ProuniOfertasInput(uf="DF", nota_media_enem=Decimal("650.00"), cota_aplicavel="PPI"),
        shard,
        catalogo_origem="sintetico",
        catalogo_sha256="0" * 64,
    )
    assert any("PPI" in a and "MVP" in a for a in res_mvp.alertas)
    assert all(o.comparativo_cascata is None for o in res_mvp.ofertas)
    assert all(o.taxa_ocupacao_ult_edicao_pct is None for o in res_mvp.ofertas)
    assert all(o.risco_nao_formacao_turma is False for o in res_mvp.ofertas)

    # Fixture LAI completa: cascata, 3 chamadas separadas, ocupação, 0 ocupadas e prova própria
    fix_dir = Path(__file__).resolve().parent / "fixtures"
    lai_gz = (fix_dir / "prouni_DF_lai_sample.json.gz").read_bytes()
    lai_shard: dict[str, Any] = json.loads(gzip.decompress(lai_gz).decode("utf-8"))
    lai_man: dict[str, Any] = json.loads(
        (fix_dir / "prouni_manifest_lai_sample.json").read_text(encoding="utf-8")
    )

    res_ppi = consultar_prouni_ofertas_com_shard(
        ProuniOfertasInput(uf="DF", nota_media_enem=Decimal("640.00"), cota_aplicavel="PPI"),
        lai_shard,
        catalogo_origem="fixture:DF_lai",
        catalogo_sha256=hashlib.sha256(lai_gz).hexdigest(),
        regime_cotas_por_edicao=lai_man["regime_cotas_por_edicao"],
    )
    by_curso = {o.curso: o for o in res_ppi.ofertas}
    assert any("12.917/2026" in a for a in res_ppi.alertas)
    assert not any("Escopo MVP" in a for a in res_ppi.alertas)

    dir_of = by_curso["Direito"]
    assert dir_of.cortes_por_edicao["2026-2"] == Decimal("682.10")
    assert dir_of.cortes_chamada_2_por_edicao["2026-2"] == Decimal("664.00")
    assert dir_of.cortes_lista_espera_por_edicao["2026-2"] == Decimal("652.80")
    assert dir_of.cortes_lista_espera_por_edicao["2026-1"] is None
    assert dir_of.taxa_ocupacao_ult_edicao_pct == Decimal("66.67")
    assert dir_of.risco_nao_formacao_turma is False
    assert dir_of.processo_seletivo_proprio is False
    assert dir_of.comparativo_cascata is not None
    assert dir_of.comparativo_cascata.via_cota == "PPI"
    assert dir_of.comparativo_cascata.via_ac_mediana == Decimal("675.00")
    assert dir_of.comparativo_cascata.via_cota_mediana == Decimal("628.75")
    assert dir_of.comparativo_cascata.via_mais_acessivel == "PPI"
    assert dir_of.modalidade_avaliada == "PPI"

    med_of = by_curso["Medicina"]
    assert med_of.processo_seletivo_proprio is True
    assert med_of.taxa_ocupacao_ult_edicao_pct == Decimal("100.00")

    fis_of = by_curso["Física"]
    assert fis_of.taxa_ocupacao_ult_edicao_pct == Decimal("0.00")
    assert fis_of.risco_nao_formacao_turma is True

    mat_of = by_curso["Matemática"]
    assert mat_of.taxa_ocupacao_ult_edicao_pct == Decimal("33.33")
    assert mat_of.risco_nao_formacao_turma is False

    # Proteção divisão por zero quando ofertadas == 0
    zero_oft = json.loads(json.dumps(lai_shard))
    zero_oft["ofertas"] = [zero_oft["ofertas"][2]]
    zero_oft["ofertas"][0][11]["ocupacao"]["0"][-1] = [0, 0]
    res_z = consultar_prouni_ofertas_com_shard(
        ProuniOfertasInput(uf="DF", nota_media_enem=Decimal("600.00")),
        zero_oft,
        catalogo_origem="sintetico",
        catalogo_sha256="0" * 64,
    )
    assert res_z.ofertas[0].taxa_ocupacao_ult_edicao_pct is None
    assert res_z.ofertas[0].risco_nao_formacao_turma is True


def _synthetic_ead_shard() -> dict[str, Any]:
    cursos = [
        "Direito",
        "Medicina",
        "Enfermagem",
        "Odontologia",
        "Psicologia",
        "Pedagogia",
        "Medicina Veterinária",
    ]
    ofertas = [
        [
            888001,
            888000 + i,
            i,
            0,
            0,
            0,
            0,
            1 if c == "Pedagogia" else 0,
            1,
            2,  # EaD
            "I",
            {
                "vagas_ult_edicao": {"0": 100},
                "semestres_ofertados": {"0": [0]},
                "cortes_chamada_1": {"0": [600.0]},
                "polos_ead": [0, 1, 2],
            },
        ]
        for i, c in enumerate(cursos)
    ]
    # Adiciona Pedagogia Presencial (0) e Semipresencial (1) para testar ordenação e Pé-de-Meia
    ofertas.append(
        [
            888002,
            888100,
            5,
            1,
            1,
            1,
            0,
            1,
            0,
            0,  # Presencial
            "I",
            {
                "vagas_ult_edicao": {"0": 4},
                "semestres_ofertados": {"0": [0]},
                "cortes_chamada_1": {"0": [690.0]},
            },
        ]
    )
    ofertas.append(
        [
            888002,
            888101,
            5,
            1,
            1,
            1,
            0,
            1,
            0,
            1,  # Semipresencial
            "I",
            {
                "vagas_ult_edicao": {"0": 4},
                "semestres_ofertados": {"0": [0]},
                "cortes_chamada_1": {"0": [640.0]},
            },
        ]
    )
    return {
        "schema_version": "1.0",
        "schema": "prouni-uf-v1",
        "uf": "SP",
        "generated_at": "2027-01-10T12:00:00Z",
        "edicoes": ["2026-2"],
        "modalidades_cobertas": ["AC"],
        "ensino_coberto": ["Presencial", "Semipresencial", "EaD"],
        "tables": {
            "cursos": cursos,
            "ies_sigla": ["EADX", "PRESX"],
            "ies_nome": ["IES EaD Sintética", "IES Presencial Sintética"],
            "campi": ["Polos EaD (SP)", "Campus Sede"],
            "municipios": ["São Paulo", "Campinas", "Santos"],
            "graus": ["Bacharelado", "Licenciatura"],
            "turnos": ["Noturno", "Curso a distância"],
            "ensino": ["Presencial", "Semipresencial", "EaD"],
            "mod_codigos": ["AC"],
        },
        "ofertas": ofertas,
        "qualidade_meta": {"igc_ano": 2023, "enade_ano_max": 2025, "cpc_ano_max": 2023},
        "qualidade_ies": {},
        "qualidade_cursos": {},
    }


def test_ead_sorting_decree_12456_and_pe_de_meia_blocked() -> None:
    shard = _synthetic_ead_shard()
    res = consultar_prouni_ofertas_com_shard(
        ProuniOfertasInput(uf="SP", nota_media_enem=Decimal("700.00")),
        shard,
        catalogo_origem="sintetico:ead",
        catalogo_sha256="0" * 64,
    )
    # Ordenação: Presencial (0) -> Semipresencial (1) -> EaD (2)
    ensinos = [o.modalidade_ensino for o in res.ofertas]
    assert ensinos[0] == "Presencial"
    assert ensinos[1] == "Semipresencial"
    assert all(e == "EaD" for e in ensinos[2:])

    ead_ofs = [o for o in res.ofertas if o.modalidade_ensino == "EaD"]
    for of in ead_ofs:
        assert of.n_polos_ead == 3
        assert of.nota_qualidade_ead is not None and "CO_CURSO" in of.nota_qualidade_ead
        if of.curso in {"Direito", "Medicina", "Enfermagem", "Odontologia", "Psicologia"}:
            assert of.alerta_marco_ead_2025 is not None
            assert "12.456/2025" in of.alerta_marco_ead_2025
        else:
            assert of.alerta_marco_ead_2025 is None
            assert of.pe_de_meia_licenciaturas is None  # Bloqueado em EaD!

    med_vet = next(o for o in ead_ofs if o.curso == "Medicina Veterinária")
    assert med_vet.alerta_marco_ead_2025 is None

    pres_ped = next(o for o in res.ofertas if o.modalidade_ensino == "Presencial")
    semi_ped = next(o for o in res.ofertas if o.modalidade_ensino == "Semipresencial")
    assert pres_ped.pe_de_meia_licenciaturas is not None
    assert pres_ped.pe_de_meia_licenciaturas.elegivel_por_nota_e_grau is True
    assert semi_ped.pe_de_meia_licenciaturas is None  # Bloqueado em Semipresencial!
