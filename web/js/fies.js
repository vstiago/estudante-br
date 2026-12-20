/**
 * Simulador financeiro determinístico do FIES, FIES Social, Compromisso FIES e ProUni 50%.
 * Paridade 100% com src/estudante_br/acesso/fies_simulador.py.
 */

import {
  AVISO_LEGAL_ACESSO,
  ceilDiv,
  divRoundHalfUp,
  formatBRL,
  mulRoundHalfUp,
  quantizeBRL,
  subBRL,
  tetoEmSM,
} from "./money.js";

export function simularFiesFinanceiro(entrada, params) {
  const competencia = params.meta.competencia;
  const fies = params.fies;
  const mensalidadeIntegral = Number(entrada.mensalidade_integral || 0);
  const semestres = Math.max(1, Number(entrada.semestres || 8));
  const medicina = Boolean(entrada.medicina);
  const rendaFamiliar = Number(entrada.renda_familiar_bruta_mensal || 0);
  const pessoasFamilia = Math.max(1, Number(entrada.pessoas_familia || 1));
  const cadunicoAtivo = Boolean(entrada.cadunico_ativo);
  const prouni50 = Boolean(entrada.prouni_parcial_50);
  const percDesejado =
    entrada.percentual_financiamento_desejado !== null &&
    entrada.percentual_financiamento_desejado !== undefined &&
    entrada.percentual_financiamento_desejado !== ""
      ? Number(entrada.percentual_financiamento_desejado)
      : null;
  const notaMediaEnem =
    entrada.nota_media_enem !== null &&
    entrada.nota_media_enem !== undefined &&
    entrada.nota_media_enem !== ""
      ? Number(entrada.nota_media_enem)
      : null;
  const notaRedacao =
    entrada.nota_redacao_enem !== null &&
    entrada.nota_redacao_enem !== undefined &&
    entrada.nota_redacao_enem !== ""
      ? Number(entrada.nota_redacao_enem)
      : null;
  const anoEnem =
    entrada.ano_enem !== null && entrada.ano_enem !== undefined && entrada.ano_enem !== ""
      ? Number(entrada.ano_enem)
      : null;
  const rendaPos =
    entrada.renda_esperada_pos_formatura !== null &&
    entrada.renda_esperada_pos_formatura !== undefined &&
    entrada.renda_esperada_pos_formatura !== ""
      ? Number(entrada.renda_esperada_pos_formatura)
      : null;

  const rendaPerCapita = divRoundHalfUp(rendaFamiliar, pessoasFamilia, 2);
  const tetoSocial = tetoEmSM(params, fies.teto_renda_social_sm);
  const tetoRegular = tetoEmSM(params, fies.teto_renda_regular_sm);
  const pisoFamTotal = tetoEmSM(params, fies.piso_renda_familiar_total_sm);
  const tetoFgFies = tetoEmSM(params, fies.teto_fg_fies_sm);

  const tetoSemestral = medicina
    ? Number(fies.teto_semestral_medicina)
    : Number(fies.teto_semestral_demais);

  const mensalidadeBase = prouni50
    ? mulRoundHalfUp(mensalidadeIntegral, "0.50", 2)
    : quantizeBRL(mensalidadeIntegral);

  const valorSemestralCurso = mulRoundHalfUp(mensalidadeBase, 6, 2);
  const excedenteSemestral = Math.max(0, subBRL(valorSemestralCurso, tetoSemestral));
  const alertaExcedente = excedenteSemestral > 0;

  const motivos = [];
  const alertas = [];

  if (params.meta.provisional && params.meta.nota_provisoria) {
    alertas.push(`Parâmetros provisórios (${competencia}): ${params.meta.nota_provisoria}`);
  }
  if (String(competencia).startsWith("2027")) {
    alertas.push(
      "FIES 2027/1: o edital de seleção de candidatos ainda não foi publicado (publicado apenas o Edital MEC/SESu nº 92/2026 de adesão das IES). Acompanhe o Portal Acesso Único.",
    );
  }

  if (notaMediaEnem !== null && notaMediaEnem < Number(fies.nota_minima_enem_media)) {
    motivos.push(
      `Média simples no ENEM (${notaMediaEnem}) inferior ao mínimo de ${fies.nota_minima_enem_media} pontos.`,
    );
  }
  if (notaRedacao !== null && notaRedacao <= 0) {
    motivos.push("Nota da redação no ENEM precisa ser superior a zero.");
  }
  if (anoEnem !== null && anoEnem < Number(fies.ano_minimo_enem)) {
    motivos.push(`Edição do ENEM (${anoEnem}) anterior ao mínimo aceito (${fies.ano_minimo_enem}).`);
  }
  if (valorSemestralCurso < Number(fies.piso_semestral)) {
    motivos.push(
      `Valor semestral (${formatBRL(valorSemestralCurso)}) abaixo do piso financiável do FIES (${formatBRL(fies.piso_semestral)}).`,
    );
  }

  const atendeFiesSocial = rendaPerCapita <= tetoSocial && cadunicoAtivo;

  if (rendaPerCapita > tetoRegular) {
    motivos.push(
      `Renda familiar per capita (${formatBRL(rendaPerCapita)}) excede o teto de 3 salários mínimos do FIES (${formatBRL(tetoRegular)}).`,
    );
  } else if (!atendeFiesSocial && rendaFamiliar < pisoFamTotal) {
    motivos.push(
      `Sem enquadramento no FIES Social (CadÚnico ativo), a regra financeira regular exige renda familiar bruta total >= 1 salário mínimo (${formatBRL(pisoFamTotal)}).`,
    );
  }

  if (rendaPerCapita <= tetoSocial && !cadunicoAtivo) {
    alertas.push(
      `Sua renda per capita é <= 0,5 SM (${formatBRL(tetoSocial)}). Com inscrição ativa no CadÚnico, você se enquadra no FIES Social (até 100% de financiamento, dispensa de comprovação de renda na CPSA e sem necessidade de fiador).`,
    );
  }

  const elegivel = motivos.length === 0;
  let modalidade;
  if (!elegivel) {
    modalidade = "inelegivel";
  } else if (atendeFiesSocial) {
    modalidade = "fies_social";
  } else {
    modalidade = "fies_regular";
  }

  const dispensaCpsa = elegivel && modalidade === "fies_social";
  const dispensaFiador =
    elegivel && (modalidade === "fies_social" || cadunicoAtivo || rendaPerCapita <= tetoFgFies);

  if (alertaExcedente) {
    alertas.push(
      `ATENÇÃO (Compromisso FIES — Res. MEC/CG-Fies nº 63/2025): o valor semestral informado (${formatBRL(valorSemestralCurso)}) ultrapassa o teto de ${formatBRL(tetoSemestral)} em ${formatBRL(excedenteSemestral)}. Para contratos novos firmados a partir de 2026/1, a IES é PROIBIDA de cobrar essa diferença do estudante e fica limitada a reajuste de até 100% do IPCA.`,
    );
  }

  if (prouni50) {
    alertas.push(
      `Combo ProUni 50% + FIES 50%: o financiamento incide sobre a metade restante da mensalidade (base simulada: ${formatBRL(mensalidadeBase)}/mês). É exigido vínculo no mesmo curso e IES.`,
    );
  }

  let percentualFinanciado;
  if (modalidade === "inelegivel") {
    percentualFinanciado = 0;
  } else if (percDesejado !== null) {
    percentualFinanciado = percDesejado;
  } else if (modalidade === "fies_social" || prouni50) {
    percentualFinanciado = Number(fies.percentual_maximo_social);
  } else {
    percentualFinanciado = Number(fies.percentual_minimo_regular);
    alertas.push(
      "Percentual simulado pelo piso mínimo garantido de 50% do FIES Regular; o percentual final (50% a 100%) depende do comprometimento da renda familiar calculado no FiesSeleção.",
    );
  }

  const baseFinanciavelSemestral = Math.min(valorSemestralCurso, tetoSemestral);
  let valorFinanciadoSemestral = 0;
  let coparticipacaoMensal = 0;
  let saldoDevedorTotal = 0;

  if (elegivel) {
    valorFinanciadoSemestral = mulRoundHalfUp(baseFinanciavelSemestral, percentualFinanciado, 2);
    coparticipacaoMensal = divRoundHalfUp(
      subBRL(baseFinanciavelSemestral, valorFinanciadoSemestral),
      6,
      2,
    );
    saldoDevedorTotal = mulRoundHalfUp(valorFinanciadoSemestral, semestres, 2);
    alertas.push(
      "Além da eventual coparticipação mensal, incidem durante o curso despesas operacionais bancárias e seguro prestamista (Portaria MEC nº 209/2018, art. 105). O financiamento tem juro real zero (correção monetária vinculada ao IPCA, conforme contrato).",
    );
  }

  let parcelaTeto13 = null;
  let mesesQuitacao = null;
  if (elegivel && rendaPos !== null) {
    parcelaTeto13 = mulRoundHalfUp(rendaPos, fies.teto_amortizacao_renda, 2);
    if (parcelaTeto13 > 0 && saldoDevedorTotal > 0) {
      mesesQuitacao = ceilDiv(saldoDevedorTotal, parcelaTeto13);
    } else if (rendaPos === 0) {
      alertas.push(
        "Sem renda formal apurada após a formatura, aplica-se a parcela mínima prevista em contrato até nova vinculação remunerada.",
      );
    }
  }

  const citacoesLegais = [
    {
      norma: "Lei nº 10.260/2001",
      dispositivo: "arts. 1º, 4º e 5º-C",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/leis/leis_2001/l10260.htm",
      resumo:
        "Institui o FIES, o teto de renda familiar per capita de 3 salários mínimos e a amortização vinculada à renda (teto 13%).",
    },
    {
      norma: "Resolução MEC/CG-Fies nº 58/2024 (FIES Social)",
      dispositivo: "arts. 1º a 5º",
      url_oficial: "https://www.gov.br/mec/pt-br/acesso-unico/fies",
      resumo:
        "Permite financiamento de até 100% dos encargos educacionais para inscritos no CadÚnico com renda per capita <= 0,5 SM.",
    },
    {
      norma: "Resolução MEC/CG-Fies nº 63/2025 (Compromisso FIES)",
      dispositivo: "vigência 2026/1+",
      url_oficial: "https://www.gov.br/mec/pt-br/acesso-unico/fies",
      resumo:
        "Fixa tetos semestrais de financiamento (R$ 78 mil Medicina / R$ 42.983,70 demais), proíbe cobrança de excedente e trava reajuste ao IPCA.",
    },
  ];

  return {
    competencia,
    parametros_provisorios: Boolean(params.meta.provisional),
    elegivel,
    modalidade,
    motivos_inelegibilidade: motivos,
    renda_per_capita: rendaPerCapita,
    dispensa_comprovacao_renda_cpsa: dispensaCpsa,
    dispensa_fiador_fg_fies: dispensaFiador,
    teto_semestral_compromisso_fies: quantizeBRL(tetoSemestral),
    mensalidade_base_apos_prouni: mensalidadeBase,
    valor_semestral_curso: valorSemestralCurso,
    excedente_semestral_acima_teto: excedenteSemestral,
    alerta_excedente_proibido_res_63: alertaExcedente,
    percentual_financiado: quantizeBRL(percentualFinanciado),
    valor_financiado_semestral: valorFinanciadoSemestral,
    coparticipacao_mensal_estimada: coparticipacaoMensal,
    saldo_devedor_total_real: saldoDevedorTotal,
    parcela_pos_formatura_teto_13pct: parcelaTeto13,
    meses_estimados_quitacao_sem_ipca: mesesQuitacao,
    alertas,
    citacoes_legais: citacoesLegais,
    passos: [
      {
        ordem: 1,
        canal: "Portal Acesso Único / FiesSeleção",
        acao: "Conferir o Grupo de Preferência e os parâmetros de teto do curso na inscrição.",
        documentos_sugeridos: [],
        url_oficial: "https://acessounico.mec.gov.br/fies",
      },
      {
        ordem: 2,
        canal: "CPSA da IES e Agente Financeiro (Caixa/BB)",
        acao: "Validar a inscrição na CPSA dentro do prazo do edital e formalizar o contrato no banco.",
        documentos_sugeridos: [
          "Documento de identificação e CPF",
          "Comprovante de residência e notas do ENEM",
          "Comprovante do CadÚnico (FIES Social) ou comprovação de renda familiar",
        ],
        url_oficial: null,
      },
      {
        ordem: 3,
        canal: "Agente Financeiro Caixa Econômica Federal (SIFESWeb)",
        acao: "Para 2ª via de boleto FIES (contratos Caixa), extrato ou renegociação (Desenrola FIES), acesse o Portal SIFESWeb, o App FIES Caixa ou ligue Alô Caixa (4004-0104 capitais / 0800-104-0104 demais localidades).",
        documentos_sugeridos: [],
        url_oficial: "https://sifesweb.caixa.gov.br/",
      },
    ],
    aviso_legal: AVISO_LEGAL_ACESSO,
  };
}
