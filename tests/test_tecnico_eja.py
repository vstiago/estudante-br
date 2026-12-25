"""Testes determinísticos, legais e Zero-PII dos módulos Técnico (#17) e EJA/Certificação (#18)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from estudante_br.eja import (
    CertificacaoEjaInput,
    RotasEjaInput,
    avaliar_certificacao_eja,
    orientar_rotas_eja,
)
from estudante_br.tecnico import (
    CotasTecnicoInput,
    PartiuIfInput,
    VestibulinhoEtecInput,
    calcular_vestibulinho_etec,
    classificar_cotas_tecnico,
    verificar_partiu_if,
)


def test_cotas_tecnico_federal_cascata_e_checklists() -> None:
    res = classificar_cotas_tecnico(
        CotasTecnicoInput(
            fundamental_publico_integral=True,
            estudante_menor_de_18=True,
            renda_familiar_bruta_mensal=Decimal("3242.00"),
            pessoas_familia=2,
            autodeclarado_ppi="preto",
            quilombola=True,
            pcd=True,
            possui_cadunico_atualizado=True,
            modalidade_tecnico="integrado",
            competencia="2026-12",
        )
    )
    assert res.renda_per_capita == Decimal("1621.00")
    assert res.atende_baixa_renda is True
    assert res.atende_criterio_escola is True
    assert res.modalidade_mais_especifica == "LB_PPI"
    assert res.modalidades_elegiveis_em_cascata[0] == "AC"
    assert "LB_Q" in res.modalidades_elegiveis_em_cascata
    categorias = {grp.categoria for grp in res.checklist_documental}
    assert any("Ensino Fundamental" in c for c in categorias)
    assert any("Menor de 18 Anos" in c for c in categorias)
    assert any("Quilombola" in c for c in categorias)


def test_cotas_tecnico_bloqueio_privada_encceja_e_proeja() -> None:
    bloqueada = classificar_cotas_tecnico(
        CotasTecnicoInput(
            fundamental_publico_integral=True,
            cursou_fundamental_privado=True,
            renda_familiar_bruta_mensal=Decimal("1000"),
            pessoas_familia=3,
            autodeclarado_ppi="pardo",
        )
    )
    assert bloqueada.atende_criterio_escola is False
    assert bloqueada.modalidade_mais_especifica == "AC"
    assert any("escola privada" in a.lower() for a in bloqueada.alertas)

    encceja_14 = classificar_cotas_tecnico(
        CotasTecnicoInput(
            fundamental_publico_integral=False,
            certificacao_encceja_fundamental=True,
            idade=14,
            renda_familiar_bruta_mensal=Decimal("1200"),
            pessoas_familia=2,
        )
    )
    assert encceja_14.atende_criterio_escola is False
    assert encceja_14.modalidade_mais_especifica == "AC"

    proeja_16_prov = classificar_cotas_tecnico(
        CotasTecnicoInput(
            fundamental_publico_integral=False,
            certificacao_encceja_fundamental=True,
            idade=16,
            modalidade_tecnico="proeja",
            renda_familiar_bruta_mensal=Decimal("1600"),
            pessoas_familia=2,
            competencia="2027-01",
        )
    )
    assert proeja_16_prov.parametros_provisorios is False
    assert proeja_16_prov.atende_criterio_escola is True
    assert any("PROEJA" in a for a in proeja_16_prov.alertas)


def test_partiu_if_cenarios() -> None:
    prio = verificar_partiu_if(
        PartiuIfInput(
            matriculado_9_ano_publica=True,
            fundamental_integral_escola_publica=True,
            renda_familiar_bruta_mensal=Decimal("1800.00"),
            pessoas_familia=3,
            autodeclarado_ppi="pardo",
            possui_cadunico_atualizado=False,
        )
    )
    assert prio.situacao == "prioritario_partiu_if"
    assert prio.grupos_prioritarios == ["baixa_renda_1sm", "ppi"]
    assert prio.ajuda_custo_mensal == Decimal("200.00")
    assert prio.valor_total_estimado == Decimal("1600.00")
    assert prio.carga_horaria_horas == 320
    assert prio.frequencia_minima_percentual == Decimal("75.0")

    sem_prio = verificar_partiu_if(
        PartiuIfInput(
            matriculado_9_ano_publica=True,
            fundamental_integral_escola_publica=True,
            renda_familiar_bruta_mensal=Decimal("8000.00"),
            pessoas_familia=2,
        )
    )
    assert sem_prio.situacao == "elegivel_sem_prioridade_cotas"
    assert sem_prio.grupos_prioritarios == []

    fora = verificar_partiu_if(
        PartiuIfInput(
            matriculado_9_ano_publica=False,
            renda_familiar_bruta_mensal=Decimal("1000.00"),
            pessoas_familia=3,
            pcd=True,
        )
    )
    assert fora.situacao == "inelegivel_etapa_ou_rede"


def test_vestibulinho_etec_formulas_arredondamento_aptidao_e_cota_pcd() -> None:
    base = calcular_vestibulinho_etec(VestibulinhoEtecInput(acertos=40))
    assert base.nota_final == Decimal("40.00")
    assert base.supera_maximo_prova is False

    afro = calcular_vestibulinho_etec(VestibulinhoEtecInput(acertos=40, afrodescendente=True))
    assert afro.nota_final == Decimal("41.20")

    pub = calcular_vestibulinho_etec(
        VestibulinhoEtecInput(acertos=40, escolaridade_publica_fundamental_6_ao_9=True)
    )
    assert pub.nota_final == Decimal("44.00")

    max_45 = calcular_vestibulinho_etec(
        VestibulinhoEtecInput(
            acertos=45,
            afrodescendente=True,
            escolaridade_publica_fundamental_6_ao_9=True,
            pcd=True,
            vagas_turma=30,
        )
    )
    assert max_45.nota_final == Decimal("50.85")
    assert max_45.ganho_pontuacao_acrescida == Decimal("5.85")
    assert max_45.supera_maximo_prova is True
    assert max_45.vagas_reservadas_pcd_turma == 2

    max_50 = calcular_vestibulinho_etec(
        VestibulinhoEtecInput(
            acertos=50,
            afrodescendente=True,
            escolaridade_publica_fundamental_6_ao_9=True,
            vagas_turma=40,
        )
    )
    assert max_50.nota_final == Decimal("56.50")
    assert max_50.vagas_reservadas_pcd_turma == 3

    arred_37 = calcular_vestibulinho_etec(
        VestibulinhoEtecInput(
            acertos=37,
            afrodescendente=True,
            escolaridade_publica_fundamental_6_ao_9=True,
        )
    )
    assert arred_37.nota_final == Decimal("41.81")

    apt = calcular_vestibulinho_etec(
        VestibulinhoEtecInput(
            acertos=35,
            nota_prova_aptidao=Decimal("64.50"),
            afrodescendente=True,
            escolaridade_publica_fundamental_6_ao_9=True,
            uf_referencia="RJ",
        )
    )
    assert apt.formula_aplicada == "NF = [(N + 2 * PA) / 2] * (1 + A + P)"
    assert apt.nota_base == Decimal("82.00")
    assert apt.nota_final == Decimal("92.66")
    assert any(r.sigla == "FAETEC" for r in apt.redes_estaduais_uf)

    esp = calcular_vestibulinho_etec(
        VestibulinhoEtecInput(
            acertos=40,
            modalidade_curso="especializacao_tecnica",
            afrodescendente=True,
            escolaridade_publica_fundamental_6_ao_9=True,
            uf_referencia="PE",
        )
    )
    assert esp.pontuacao_acrescida_aplicavel is False
    assert esp.nota_final == Decimal("40.00")
    assert any(r.sigla == "ETEs-PE" for r in esp.redes_estaduais_uf)

    with pytest.raises(ValidationError):
        VestibulinhoEtecInput(acertos=51, total_questoes=50)


def test_certificacao_encceja_e_regra_linguagens_redacao() -> None:
    fund_14 = avaliar_certificacao_eja(
        CertificacaoEjaInput(
            exame="encceja_fundamental",
            idade_data_primeira_prova=14,
            nota_linguagens=Decimal("120"),
            nota_humanas=Decimal("120"),
            nota_natureza=Decimal("120"),
            nota_matematica=Decimal("120"),
            nota_redacao=Decimal("7.5"),
        )
    )
    assert fund_14.atende_idade is False
    assert fund_14.status_geral == "inelegivel_requisito"
    assert fund_14.areas_para_declaracao_parcial == []

    # Regra critica: Linguagens >= 100 mas Redacao < 5.0 bloqueia Linguagens
    parcial_bloqueio = avaliar_certificacao_eja(
        CertificacaoEjaInput(
            exame="encceja_medio",
            idade_data_primeira_prova=19,
            nota_linguagens=Decimal("130.5"),
            nota_humanas=Decimal("115.0"),
            nota_natureza=Decimal("92.0"),
            nota_matematica=Decimal("108.0"),
            nota_redacao=Decimal("4.5"),
        )
    )
    assert parcial_bloqueio.status_geral == "declaracao_parcial"
    assert parcial_bloqueio.redacao_aprovada is False
    assert parcial_bloqueio.faltam_pontos_redacao == Decimal("0.50")
    assert parcial_bloqueio.areas_para_declaracao_parcial == ["humanas", "matematica"]
    assert "linguagens" in parcial_bloqueio.areas_pendentes
    assert "natureza" in parcial_bloqueio.areas_pendentes

    # Conclui aproveitando areas ja eliminadas anteriormente
    completo = avaliar_certificacao_eja(
        CertificacaoEjaInput(
            exame="encceja_fundamental",
            idade_data_primeira_prova=15,
            nota_linguagens=Decimal("105.0"),
            nota_redacao=Decimal("5.0"),
            areas_ja_eliminadas=["humanas", "natureza", "matematica"],
        )
    )
    assert completo.status_geral == "certificado_conclusao"
    assert completo.habilita_cotas_lei_14723 is True
    assert completo.areas_pendentes == []

    with pytest.raises(ValidationError):
        CertificacaoEjaInput(
            exame="encceja_medio",
            idade_data_primeira_prova=20,
            nota_linguagens=Decimal("550"),
        )


def test_certificacao_enem_portaria_7_2026_armadilha_media_e_ufs() -> None:
    # Media objetiva >= 450, mas Matematica < 450 e Redacao < 500
    armadilha_sp = avaliar_certificacao_eja(
        CertificacaoEjaInput(
            exame="enem_medio",
            idade_data_primeira_prova=21,
            indicou_certificacao_inscricao=True,
            nota_linguagens=Decimal("580"),
            nota_humanas=Decimal("590"),
            nota_natureza=Decimal("460"),
            nota_matematica=Decimal("440"),
            nota_redacao=Decimal("480"),
            uf="SP",
        )
    )
    assert armadilha_sp.status_geral == "declaracao_parcial"
    assert armadilha_sp.areas_para_declaracao_parcial == ["humanas", "natureza"]
    assert any("armadilha da média" in a.lower() for a in armadilha_sp.alertas)
    assert armadilha_sp.orientacao_certificadora_uf is not None
    assert armadilha_sp.orientacao_certificadora_uf.secretaria_emite_enem is False
    assert "IFSP" in armadilha_sp.orientacao_certificadora_uf.canal_recomendado
    assert any("SEDUC-SP NÃO emite" in a for a in armadilha_sp.alertas)

    sem_indicacao = avaliar_certificacao_eja(
        CertificacaoEjaInput(
            exame="enem_medio",
            idade_data_primeira_prova=22,
            indicou_certificacao_inscricao=False,
            nota_linguagens=Decimal("500"),
            nota_humanas=Decimal("500"),
            nota_natureza=Decimal("500"),
            nota_matematica=Decimal("500"),
            nota_redacao=Decimal("600"),
        )
    )
    assert sem_indicacao.status_geral == "inelegivel_requisito"

    df_completo = avaliar_certificacao_eja(
        CertificacaoEjaInput(
            exame="enem_medio",
            idade_data_primeira_prova=18,
            indicou_certificacao_inscricao=True,
            nota_linguagens=Decimal("450"),
            nota_humanas=Decimal("450"),
            nota_natureza=Decimal("450"),
            nota_matematica=Decimal("450"),
            nota_redacao=Decimal("500"),
            uf="DF",
        )
    )
    assert df_completo.status_geral == "certificado_conclusao"
    assert df_completo.orientacao_certificadora_uf is not None
    assert df_completo.orientacao_certificadora_uf.permite_combinar_enem_encceja is True


def test_orientador_rotas_eja_idades_e_proeja() -> None:
    r14 = orientar_rotas_eja(
        RotasEjaInput(
            idade=14,
            escolaridade_atual="fundamental_incompleto",
            deseja_curso_tecnico=True,
        )
    )
    assert r14.pode_certificar_direto_medio_18_mais is False
    assert r14.potencial_pe_de_meia_eja is False

    r20 = orientar_rotas_eja(
        RotasEjaInput(
            idade=20,
            escolaridade_atual="medio_incompleto",
            deseja_curso_tecnico=True,
            trabalha_ou_sem_tempo_diurno=True,
            cadunico_ativo=True,
            uf="SP",
        )
    )
    assert r20.potencial_pe_de_meia_eja is True
    assert r20.pode_certificar_direto_medio_18_mais is True
    assert r20.rotas_recomendadas[0].codigo == "proeja_tecnico_if"
    assert any(cl.projeto == "vstiago/direitos-br" for cl in r20.cross_links)

    r35 = orientar_rotas_eja(RotasEjaInput(idade=35, escolaridade_atual="fundamental_incompleto"))
    assert any(item.codigo == "encceja_medio_direto" for item in r35.rotas_recomendadas)

    r_concluido = orientar_rotas_eja(RotasEjaInput(idade=25, escolaridade_atual="medio_completo"))
    assert r_concluido.rotas_recomendadas[0].prioridade == "concluida"


@pytest.mark.parametrize(
    ("cls", "payload"),
    [
        (
            CotasTecnicoInput,
            {
                "fundamental_publico_integral": True,
                "renda_familiar_bruta_mensal": "1500",
                "pessoas_familia": 3,
                "cpf": "123.456.789-01",
            },
        ),
        (
            PartiuIfInput,
            {
                "matriculado_9_ano_publica": True,
                "renda_familiar_bruta_mensal": "1500",
                "pessoas_familia": 3,
                "nome": "Estudante Teste",
            },
        ),
        (
            VestibulinhoEtecInput,
            {"acertos": 40, "email": "aluno@example.com"},
        ),
        (
            CertificacaoEjaInput,
            {
                "exame": "enem_medio",
                "idade_data_primeira_prova": 18,
                "competencia": "2026-12",
                "numero_inscricao_enem": "251012345678",
            },
        ),
        (
            RotasEjaInput,
            {
                "idade": 20,
                "escolaridade_atual": "medio_incompleto",
                "rg": "12.345.678-9",
            },
        ),
    ],
)
def test_zero_pii_rejeita_dados_pessoais_em_tecnico_e_eja(
    cls: type[Any], payload: dict[str, Any]
) -> None:
    with pytest.raises(ValidationError):
        cls(**payload)
