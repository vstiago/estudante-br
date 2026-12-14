"""Testes determinísticos e zero-PII dos módulos de Educação Básica (#20, #21 e #22)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from pydantic import ValidationError

from estudante_br.basica import (
    AfastamentoLegalInput,
    CorteEtarioInput,
    EscolaPrivadaInput,
    FrequenciaInput,
    InclusaoAeeInput,
    Lei15100Input,
    MaterialEscolarInput,
    NovoEnsinoMedioInput,
    auditar_lista_material,
    avaliar_frequencia_multi_regra,
    calcular_corte_etario_e_vaga,
    conferir_carga_novo_ensino_medio,
    verificar_afastamento_legal,
    verificar_escola_privada,
    verificar_inclusao_aee,
    verificar_lei_15100_dispositivos,
)


def test_frequencia_pisos_60_75_80_fronteira_exata_e_zona_critica() -> None:
    # 79.9% (ou 79.996%) aprova na LDB (75%), mas NAO aprova no Pe-de-Meia (80%)
    zona_critica = avaliar_frequencia_multi_regra(
        FrequenciaInput(
            etapa="medio",
            unidade="aulas",
            total_previsto=Decimal("1000"),
            faltas_acumuladas=Decimal("220"),
            faltas_amparadas_lei=Decimal("19"),  # 201 computaveis -> 799/1000 = 79.90%
            recebe_pe_de_meia=True,
            recebe_bolsa_familia=True,
            idade_estudante=16,
        )
    )
    assert zona_critica.faltas_computaveis == Decimal("201.00")
    assert zona_critica.frequencia_atual_pct == Decimal("79.90")
    assert zona_critica.atende_60 is True
    assert zona_critica.atende_75 is True
    assert zona_critica.atende_80 is False
    assert zona_critica.zona_critica_pe_de_meia is True
    assert zona_critica.situacao_geral == "atencao_zona_critica_pe_de_meia"
    assert any("ZONA CRÍTICA PÉ-DE-MEIA" in a for a in zona_critica.alertas)

    # Caso limite critico: 79.996% arredonda para 80.00%, mas NAO pode passar na regra exata de 80%
    quase_80 = avaliar_frequencia_multi_regra(
        FrequenciaInput(
            etapa="medio",
            unidade="horas",
            total_previsto=Decimal("3000"),
            faltas_acumuladas=Decimal("600.10"),
            recebe_pe_de_meia=True,
        )
    )
    assert quase_80.frequencia_atual_pct == Decimal("80.00")
    assert quase_80.atende_80 is False
    assert quase_80.zona_critica_pe_de_meia is True

    # Exato 80.0% aprovado em todos os pisos
    ok_80 = avaliar_frequencia_multi_regra(
        FrequenciaInput(
            etapa="tecnico_integrado",
            unidade="dias",
            total_previsto=Decimal("200"),
            faltas_acumuladas=Decimal("40"),
            recebe_pe_de_meia=True,
        )
    )
    assert ok_80.atende_80 is True
    assert ok_80.zona_critica_pe_de_meia is False
    assert ok_80.situacao_geral == "regular_todos_pisos"
    assert ok_80.pisos[2].max_faltas_permitidas == Decimal("40.00")

    # Pre-escola atende piso de 60%
    pre_ok = avaliar_frequencia_multi_regra(
        FrequenciaInput(
            etapa="pre_escola",
            unidade="dias",
            total_previsto=Decimal("200"),
            faltas_acumuladas=Decimal("70"),  # 65%
            recebe_bolsa_familia=True,
            idade_estudante=4,
        )
    )
    assert pre_ok.atende_60 is True
    assert pre_ok.atende_75 is False
    assert pre_ok.situacao_geral == "atende_pre_escola_60"
    assert pre_ok.pisos[0].aplicavel_ao_perfil is True


def test_afastamentos_legais_saude_gestante_e_guarda_religiosa() -> None:
    saude = verificar_afastamento_legal(
        AfastamentoLegalInput(motivo="saude_exercicios_domiciliares")
    )
    assert saude.amparado_regime_especial is True
    assert saude.exige_cid_no_atestado is False
    assert any("1.044/1969" in c.norma for c in saude.citacoes_legais)

    gestante_8 = verificar_afastamento_legal(
        AfastamentoLegalInput(motivo="gestante", mes_gestacao=8)
    )
    assert gestante_8.duracao_padrao_meses == 3
    assert any("8º mês" in p for p in gestante_8.prazos_e_procedimentos)

    gestante_6 = verificar_afastamento_legal(
        AfastamentoLegalInput(motivo="gestante", mes_gestacao=6)
    )
    assert any("antes do 8º mês" in a for a in gestante_6.alertas)

    religiosa = verificar_afastamento_legal(
        AfastamentoLegalInput(motivo="guarda_religiosa", possui_atestado_ou_declaracao=False)
    )
    assert religiosa.cobrar_taxa_segunda_chamada_proibido is True
    assert religiosa.direito_provas_ou_atividades_alternativas is True
    assert any("13.796/2019" in c.norma for c in religiosa.citacoes_legais)


def test_novo_ensino_medio_lei_14945_cargas() -> None:
    regular_ok = conferir_carga_novo_ensino_medio(
        NovoEnsinoMedioInput(
            modalidade="regular",
            horas_fgb_ofertadas=2400,
            horas_itinerario_ou_tecnico_ofertadas=600,
        )
    )
    assert regular_ok.conforme_lei_14945 is True
    assert regular_ok.fgb_minima_exigida == 2400
    assert regular_ok.total_minimo_exigido == 3000

    regular_deficit = conferir_carga_novo_ensino_medio(
        NovoEnsinoMedioInput(
            modalidade="regular",
            horas_fgb_ofertadas=1800,
            horas_itinerario_ou_tecnico_ofertadas=1200,
        )
    )
    assert regular_deficit.conforme_lei_14945 is False
    assert regular_deficit.deficit_fgb_horas == 600

    tec_padrao = conferir_carga_novo_ensino_medio(
        NovoEnsinoMedioInput(
            modalidade="tecnico_integrado",
            horas_fgb_ofertadas=2100,
            horas_itinerario_ou_tecnico_ofertadas=900,
        )
    )
    assert tec_padrao.conforme_lei_14945 is True
    assert tec_padrao.fgb_minima_exigida == 2100

    tec_cnct_1200 = conferir_carga_novo_ensino_medio(
        NovoEnsinoMedioInput(
            modalidade="tecnico_integrado",
            horas_fgb_ofertadas=1800,
            horas_itinerario_ou_tecnico_ofertadas=1200,
            curso_tecnico_cnct_horas=1200,
        )
    )
    assert tec_cnct_1200.conforme_lei_14945 is True
    assert tec_cnct_1200.fgb_minima_exigida == 1800
    assert tec_cnct_1200.regra_articulacao_300h_aplicavel is True


def test_corte_etario_31_marco_inclusao_aee_e_lei_15100() -> None:
    creche = calcular_corte_etario_e_vaga(
        CorteEtarioInput(
            ano_nascimento=2023,
            aniversario_ate_31_marco=False,
            ano_letivo_alvo=2027,
            vaga_negada_ou_fila_espera=True,
        )
    )
    assert creche.idade_em_31_marco == 3
    assert creche.codigo_etapa == "creche"
    assert creche.ensino_obrigatorio_para_familia is False
    assert creche.dever_estado_vaga_imediato is True
    assert any("Tema 548" in r for r in creche.roteiro_exigibilidade_vaga)

    pre = calcular_corte_etario_e_vaga(
        CorteEtarioInput(
            ano_nascimento=2023,
            aniversario_ate_31_marco=True,
            ano_letivo_alvo=2027,
        )
    )
    assert pre.idade_em_31_marco == 4
    assert pre.codigo_etapa == "pre_escola"
    assert pre.ensino_obrigatorio_para_familia is True

    fund1 = calcular_corte_etario_e_vaga(
        CorteEtarioInput(
            ano_nascimento=2021,
            aniversario_ate_31_marco=True,
            ano_letivo_alvo=2027,
            ja_cursava_etapa_anterior_em_transferencia=True,
            precisa_transporte_escolar=True,
        )
    )
    assert fund1.idade_em_31_marco == 6
    assert fund1.codigo_etapa == "fundamental_ou_medio"
    assert "1º ano do Ensino Fundamental" in fund1.etapa_indicada

    aee = verificar_inclusao_aee(
        InclusaoAeeInput(
            tipo_escola="privada",
            publico_alvo_aee="tea",
            necessita_profissional_apoio=True,
            escola_recusou_vaga=True,
            escola_cobrou_taxa_extra=True,
        )
    )
    assert aee.tem_violacao_grave is True
    assert aee.cobranca_taxa_extra_proibida is True
    assert aee.exige_laudo_para_iniciar_aee is False
    assert any("ADI 5357" in a for a in aee.alertas)

    recreio_bloqueado = verificar_lei_15100_dispositivos(
        Lei15100Input(momento_escolar="recreio_intervalo")
    )
    assert recreio_bloqueado.uso_permitido is False

    saude_permitida = verificar_lei_15100_dispositivos(
        Lei15100Input(
            momento_escolar="recreio_intervalo",
            uso_condicao_saude=True,
        )
    )
    assert saude_permitida.uso_permitido is True
    assert len(saude_permitida.excecoes_aplicaveis) == 1

    acessibilidade_permitida = verificar_lei_15100_dispositivos(
        Lei15100Input(
            momento_escolar="sala_de_aula",
            uso_acessibilidade_ou_inclusao=True,
        )
    )
    assert acessibilidade_permitida.uso_permitido is True


def test_auditor_material_escolar_e_escudo_escola_privada() -> None:
    lista = "\n".join(
        [
            "1. 2 rolos de papel higienico",
            "2. 1 frasco de alcool em gel 70%",
            "3. 1 caixa de giz para quadro branco",
            "4. 1 caixa de giz de cera 12 cores",
            "5. 1 pincel artistico chato nº 6",
            "6. 2 cadernos universitarios marca Tilibra",
            "7. 1 kit para comprar na escola obrigatoriamente",
            "8. 3 resmas de papel sulfite A4",
            "9. 1 pacote de fralda descartavel",
            "10. 2 marca-texto amarelos",
        ]
    )
    fund = auditar_lista_material(MaterialEscolarInput(itens_texto=lista, etapa="fundamental"))
    statuses = {item.item_normalizado: item.status for item in fund.itens_auditados}
    assert statuses["2 rolos de papel higienico"] == "proibido"
    assert statuses["1 frasco de alcool em gel 70%"] == "proibido"
    assert statuses["1 caixa de giz para quadro branco"] == "proibido"
    assert statuses["1 caixa de giz de cera 12 cores"] == "permitido"
    assert statuses["1 pincel artistico chato no 6"] == "permitido"
    assert statuses["2 cadernos universitarios marca tilibra"] == "alerta"
    assert statuses["1 kit para comprar na escola obrigatoriamente"] == "alerta"
    assert statuses["3 resmas de papel sulfite a4"] == "alerta"
    assert statuses["1 pacote de fralda descartavel"] == "proibido"
    assert statuses["2 marca-texto amarelos"] == "permitido"
    assert fund.total_proibidos == 4
    assert fund.total_alertas == 3
    assert fund.total_permitidos == 3
    assert fund.modelo_solicitacao_anonima is not None
    assert "Lei nº 12.886/2013" in fund.modelo_solicitacao_anonima

    creche = auditar_lista_material(
        MaterialEscolarInput(itens=["1 pacote de fralda descartavel"], etapa="creche")
    )
    assert creche.total_proibidos == 0
    assert creche.total_permitidos == 1

    ret_docs = verificar_escola_privada(EscolaPrivadaInput(situacao="retencao_documentos"))
    assert ret_docs.pratica_ilegal_ou_abusiva is True

    sancao = verificar_escola_privada(
        EscolaPrivadaInput(situacao="sancao_pedagogica_inadimplencia")
    )
    assert sancao.pratica_ilegal_ou_abusiva is True

    reajuste_curto = verificar_escola_privada(
        EscolaPrivadaInput(situacao="reajuste_anuidade", dias_antecedencia_planilha=15)
    )
    assert reajuste_curto.pratica_ilegal_ou_abusiva is True

    desistencia = verificar_escola_privada(
        EscolaPrivadaInput(
            situacao="desistencia_antes_aulas",
            valor_pago_antecipado=Decimal("1500.00"),
            percentual_retencao_exigido=Decimal("30"),
        )
    )
    assert desistencia.pratica_ilegal_ou_abusiva is True
    assert desistencia.valor_referencia_max_10pct == Decimal("150.00")
    assert desistencia.valor_retencao_exigido == Decimal("450.00")
    assert desistencia.valor_restituicao_minima_referencia == Decimal("1350.00")

    rematricula = verificar_escola_privada(
        EscolaPrivadaInput(
            situacao="rematricula_inadimplente",
            inadimplencia_no_ano_anterior=True,
        )
    )
    assert rematricula.pratica_ilegal_ou_abusiva is False


@pytest.mark.parametrize(
    ("model_cls", "payload"),
    [
        (FrequenciaInput, {"total_previsto": 200, "nome": "Joao"}),
        (AfastamentoLegalInput, {"motivo": "saude_exercicios_domiciliares", "cid": "F84.0"}),
        (CorteEtarioInput, {"ano_nascimento": 2021, "aniversario_ate_31_marco": True, "cpf": "1"}),
        (InclusaoAeeInput, {"tipo_escola": "publica", "data_nascimento": "2020-01-01"}),
        (Lei15100Input, {"momento_escolar": "recreio_intervalo", "celular": True}),
        (EscolaPrivadaInput, {"situacao": "retencao_documentos", "matricula": "123"}),
        (
            MaterialEscolarInput,
            {"itens_texto": "1 caderno\nContato: (11) 98765-4321"},
        ),
        (
            MaterialEscolarInput,
            {"itens": ["Laudo CID-10: F84.0 para caderno"]},
        ),
        (
            MaterialEscolarInput,
            {"itens_texto": "CPF do responsavel 123.456.789-01\n1 caderno"},
        ),
    ],
)
def test_zero_pii_rejeita_chaves_telefone_cid_e_cpf_em_basica(
    model_cls: type[Any],
    payload: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        model_cls.model_validate(payload)
