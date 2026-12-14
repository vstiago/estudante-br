/**
 * Calculadora determinística da Lei do Estágio (Lei nº 11.788/2008 + Lei nº 14.913/2024).
 * Paridade 100% com src/estudante_br/direitos/estagio.py.
 */

import { AVISO_LEGAL_TRABALHO, divRoundHalfUp, mulRoundHalfUp, roundHalfUp } from "./money.js";

export function calcularDireitosEstagio(entrada, params) {
  const competencia = params.meta.competencia;
  const ep = params.estagio;
  const modalidade = entrada.modalidade || "nao_obrigatorio";
  const nivel = entrada.nivel_ensino || "medio_tecnico_superior";
  const horasDia = Number(entrada.horas_dia || 0);
  const horasSemana = Number(entrada.horas_semana || 0);
  const meses = Math.max(1, Number(entrada.meses_contrato || 6));
  const bolsaMensal = Number(entrada.bolsa_mensal || 0);
  const auxTransporte = Number(entrada.auxilio_transporte_mensal || 0);
  const pcd = Boolean(entrada.pcd);
  const matriculaAtiva = entrada.possui_matricula_ativa !== false;
  const tce3Partes = entrada.possui_tce_assinado_3_partes !== false;
  const atividadesComp = entrada.atividades_compativeis_com_curso !== false;
  const supervisor = entrada.possui_supervisor_na_area !== false;
  const estPorSup = Math.max(1, Number(entrada.estagiarios_por_supervisor || 1));
  const relatorioOk = entrada.relatorio_semestral_enviado !== false;
  const seguroOk = entrada.possui_seguro_acidentes !== false;
  const cobrouTaxa = Boolean(entrada.agente_cobrou_taxa_estudante);
  const iesVerificacao = entrada.ies_adota_verificacao_periodica !== false;

  let limiteDia;
  let limiteSem;
  if (nivel === "especial_ou_eja_ef") {
    limiteDia = Number(ep.horas_dia_especial_eja);
    limiteSem = Number(ep.horas_semana_especial_eja);
  } else if (nivel === "alternancia_ppc_sem_aulas") {
    limiteSem = Number(ep.horas_semana_alternancia_ppc);
    limiteDia = 8;
  } else {
    limiteDia = Number(ep.horas_dia_regular);
    limiteSem = Number(ep.horas_semana_regular);
  }

  const jornadaConforme = horasDia <= limiteDia && horasSemana <= limiteSem;
  const baseDiaProvas = Math.min(horasDia, limiteDia);
  const horasDiaProvas = mulRoundHalfUp(baseDiaProvas, ep.reducao_provas_minima, 2);

  const duracaoConforme = pcd || meses <= Number(ep.duracao_maxima_meses);

  const bolsaTransporteObrigatorios = modalidade === "nao_obrigatorio";
  const bolsaTransporteConformes =
    !bolsaTransporteObrigatorios || (bolsaMensal > 0 && auxTransporte > 0);

  const recessoAnual = Number(ep.recesso_anual_dias);
  const diasRecessoTotal = roundHalfUp((recessoAnual * meses) / 12, 0);
  const mesesCiclo = meses % 12 || 12;
  const diasRecessoCiclo = roundHalfUp((recessoAnual * mesesCiclo) / 12, 0);
  const valorRecesso = divRoundHalfUp(mulRoundHalfUp(bolsaMensal, diasRecessoTotal, 4), 30, 2);

  const sinais = [];
  if (!matriculaAtiva) {
    sinais.push({
      codigo: "SEM_MATRICULA_ATIVA",
      descricao: "Ausência de matrícula ou frequência regular na instituição de ensino.",
      gravidade: "critica",
      base_legal: "Lei nº 11.788/2008, art. 3º, I e § 2º",
    });
  }
  if (!tce3Partes) {
    sinais.push({
      codigo: "AUSENCIA_TCE_3_PARTES",
      descricao:
        "Inexistência de Termo de Compromisso de Estágio (TCE) assinado pelas 3 partes (estudante, concedente e IES).",
      gravidade: "critica",
      base_legal: "Lei nº 11.788/2008, art. 3º, II e § 2º",
    });
  }
  if (!atividadesComp) {
    sinais.push({
      codigo: "DESVIO_ATIVIDADES_PPC",
      descricao: "Atividades desempenhadas incompatíveis com o plano previsto no TCE/PPC.",
      gravidade: "critica",
      base_legal: "Lei nº 11.788/2008, art. 3º, III e § 2º",
    });
  }
  if (!supervisor || estPorSup > Number(ep.max_estagiarios_por_supervisor)) {
    sinais.push({
      codigo: "FALHA_SUPERVISAO_OU_EXCESSO_10",
      descricao: `Ausência de supervisor com formação/experiência na área ou limite excedido de ${ep.max_estagiarios_por_supervisor} estagiários por supervisor.`,
      gravidade: "critica",
      base_legal: "Lei nº 11.788/2008, art. 9º, III e art. 15",
    });
  }
  if (!relatorioOk) {
    sinais.push({
      codigo: "AUSENCIA_RELATORIO_SEMESTRAL",
      descricao: "Falta de envio semestral (<= 6 meses) do relatório de atividades à IES.",
      gravidade: "alta",
      base_legal: "Lei nº 11.788/2008, art. 9º, VII e art. 15",
    });
  }
  if (!jornadaConforme || !duracaoConforme) {
    sinais.push({
      codigo: "EXCESSO_JORNADA_OU_PRAZO",
      descricao:
        "Desrespeito ao limite legal de jornada ou permanência > 2 anos na mesma concedente (sem enquadramento PcD).",
      gravidade: "critica",
      base_legal: "Lei nº 11.788/2008, arts. 10, 11 e 15",
    });
  }
  if (!seguroOk) {
    sinais.push({
      codigo: "SEM_SEGURO_ACIDENTES",
      descricao: "Falta de contratação de seguro obrigatório contra acidentes pessoais.",
      gravidade: "critica",
      base_legal: "Lei nº 11.788/2008, art. 9º, IV e art. 15",
    });
  }
  if (cobrouTaxa) {
    sinais.push({
      codigo: "COBRANCA_TAXA_AGENTE_INTEGRACAO",
      descricao: "Cobrança ilícita de taxa do estudante por agente de integração.",
      gravidade: "alta",
      base_legal: "Lei nº 11.788/2008, art. 5º, § 2º",
    });
  }

  let riscoClt = "baixo";
  if (sinais.some((s) => s.gravidade === "critica") || sinais.length >= 2) {
    riscoClt = "alto";
  } else if (sinais.length === 1) {
    riscoClt = "moderado";
  }

  const alertas = [];
  if (bolsaTransporteObrigatorios && !bolsaTransporteConformes) {
    alertas.push(
      "Estágio não obrigatório exige pagamento compulsório de bolsa/contraprestação E auxílio-transporte (Lei nº 11.788/2008, art. 12).",
    );
  }
  if (iesVerificacao) {
    alertas.push(
      "Nos termos da Lei nº 14.913/2024, a instituição de ensino pode substituir a apresentação prévia da apólice de seguro pela verificação periódica no contrato.",
    );
  }
  alertas.push(
    "O recesso remunerado do estágio (30 dias/ano ou proporcional) é pago no valor da bolsa integral, SEM o adicional constitucional de 1/3 de férias celetistas.",
  );
  if (riscoClt === "alto") {
    alertas.push(
      "ALERTA: A presença de falhas críticas nos requisitos da Lei nº 11.788/2008 caracteriza vínculo empregatício direto com a concedente para fins trabalhistas e previdenciários (art. 3º, § 2º e art. 15).",
    );
  }

  const citacoesLegais = [
    {
      norma: "Lei nº 11.788/2008 (Lei do Estágio)",
      dispositivo: "arts. 3º, 5º, 9º, 10, 11, 12, 13 e 15",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2007-2010/2008/lei/l11788.htm",
      resumo:
        "Define requisitos de validade do estágio (matrícula, TCE, seguro, supervisor <= 10), jornada máxima, redução em provas, recesso proporcional e vínculo CLT em caso de fraude.",
    },
    {
      norma: "Lei nº 14.913/2024",
      dispositivo: "art. 1º (altera Lei nº 11.788/2008, art. 7º)",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2024/lei/l14913.htm",
      resumo:
        "Substitui a obrigatoriedade de documento físico prévio na IES pela verificação periódica de regularidade e seguro.",
    },
  ];

  return {
    competencia,
    jornada_conforme: jornadaConforme,
    limite_horas_dia: limiteDia,
    limite_horas_semana: limiteSem,
    horas_dia_periodo_provas: horasDiaProvas,
    duracao_conforme: duracaoConforme,
    bolsa_e_transporte_obrigatorios: bolsaTransporteObrigatorios,
    bolsa_e_transporte_conformes: bolsaTransporteConformes,
    dias_recesso_total_acumulado: diasRecessoTotal,
    dias_recesso_ciclo_atual: diasRecessoCiclo,
    valor_recesso_estimado: valorRecesso,
    possui_adicional_um_terco: false,
    sinais_fraude_clt: sinais,
    risco_vinculo_clt: riscoClt,
    alertas,
    citacoes_legais: citacoesLegais,
    aviso_legal: AVISO_LEGAL_TRABALHO,
  };
}
