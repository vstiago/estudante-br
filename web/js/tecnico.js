/**
 * Motores determinísticos de acesso ao Ensino Técnico Federal (IFs/CEFET/CPII), Partiu IF e Vestibulinhos.
 * Paridade 100% com src/estudante_br/tecnico/acesso.py.
 */

import {
  AVISO_LEGAL_TECNICO_EJA,
  divRoundHalfUp,
  formatBRL,
  mulRoundHalfUp,
  parseBigScaled,
  quantizeBRL,
  subBRL,
  tetoEmSM,
} from "./money.js";

function roundScaled16To2Decimals(scaled16) {
  const neg = scaled16 < 0n;
  const absVal = neg ? -scaled16 : scaled16;
  const div = 10n ** 14n;
  let q = absVal / div;
  const rem = absVal % div;
  if (rem * 2n >= div) q += 1n;
  const signed = neg ? -q : q;
  return Number(signed) / 100;
}

export function classificarCotasTecnico(entrada, params, cotasChecklists) {
  const fundPublico = Boolean(entrada.fundamental_publico_integral);
  const escolaCampo = Boolean(entrada.escola_comunitaria_campo_conveniada);
  const enccejaFund = Boolean(entrada.certificacao_encceja_fundamental);
  const idade =
    entrada.idade !== null && entrada.idade !== undefined && entrada.idade !== ""
      ? Number(entrada.idade)
      : null;
  const menor18Flag =
    entrada.estudante_menor_de_18 === undefined ? true : Boolean(entrada.estudante_menor_de_18);
  const cursouPrivado = Boolean(entrada.cursou_fundamental_privado);
  const rendaFamiliar = entrada.renda_familiar_bruta_mensal ?? 0;
  const pessoasFamilia = Math.max(1, Number(entrada.pessoas_familia || 1));
  const autodeclaradoPpi = entrada.autodeclarado_ppi || "nenhum";
  const quilombola = Boolean(entrada.quilombola);
  const pcd = Boolean(entrada.pcd);
  const cadunico = Boolean(entrada.possui_cadunico_atualizado);
  const modalidadeTecnico = entrada.modalidade_tecnico || "integrado";
  const competencia = params.meta.competencia;

  const rendaPerCapita = divRoundHalfUp(rendaFamiliar, pessoasFamilia, 2);
  const tetoBaixaRenda = tetoEmSM(params, params.tecnico.teto_baixa_renda_sm);
  const atendeBaixaRenda = parseBigScaled(rendaPerCapita) <= parseBigScaled(tetoBaixaRenda);

  const alertas = [];
  if (params.meta.provisional && params.meta.nota_provisoria) {
    alertas.push(`Parâmetros provisórios (${competencia}): ${params.meta.nota_provisoria}`);
  }

  const idadeMinEncceja = Number(params.eja.encceja_idade_minima_fundamental);
  const idadeEnccejaOk = idade === null || idade >= idadeMinEncceja;
  if (enccejaFund && !idadeEnccejaOk) {
    alertas.push(
      `Certificação do Ensino Fundamental via ENCCEJA exige idade mínima de ${idadeMinEncceja} anos completos na data do exame (LDB art. 38, I).`,
    );
  }

  const atendeCriterioEscola =
    !cursouPrivado && (fundPublico || escolaCampo || (enccejaFund && idadeEnccejaOk));

  if (cursouPrivado && (fundPublico || escolaCampo || enccejaFund)) {
    alertas.push(
      "Qualquer período do Ensino Fundamental cursado em escola privada (mesmo com bolsa de 100%) impede o uso das cotas federais da Lei nº 12.711/2012 (art. 4º).",
    );
  }

  if (modalidadeTecnico === "subsequente") {
    alertas.push(
      "No Técnico Subsequente, a Lei nº 12.711/2012 (art. 4º) prevê escola pública no Ensino Fundamental, mas alguns editais de IFs/CEFETs exigem também comprovação do Ensino Médio; confira o edital da instituição.",
    );
  } else if (
    modalidadeTecnico === "proeja" &&
    idade !== null &&
    idade < Number(params.eja.encceja_idade_minima_medio)
  ) {
    alertas.push(
      "Cursos técnicos na modalidade PROEJA exigem idade mínima de 18 anos na matrícula (Decreto nº 5.840/2006).",
    );
  }

  const isPpi = autodeclaradoPpi !== "nenhum";
  const elegiveisSet = new Set(["AC"]);
  if (atendeCriterioEscola) {
    elegiveisSet.add("LI_EP");
    if (pcd) elegiveisSet.add("LI_PCD");
    if (quilombola) elegiveisSet.add("LI_Q");
    if (isPpi) elegiveisSet.add("LI_PPI");

    if (atendeBaixaRenda) {
      elegiveisSet.add("LB_EP");
      if (pcd) elegiveisSet.add("LB_PCD");
      if (quilombola) elegiveisSet.add("LB_Q");
      if (isPpi) elegiveisSet.add("LB_PPI");
    }
  }

  const modalidadesEmCascata = params.cotas.ordem_cascata.filter((mod) => elegiveisSet.has(mod));
  const modalidadeMaisEspecifica = modalidadesEmCascata[modalidadesEmCascata.length - 1];

  let ordemRemanejamento = [];
  let explicacaoCascata;
  if (modalidadeMaisEspecifica === "AC") {
    explicacaoCascata =
      "Com base nos dados declarados, a concorrência no processo seletivo federal ocorre em Ampla Concorrência (AC), pois não foi preenchido o requisito de integralidade do Ensino Fundamental em escola pública ou comunitária do campo conveniada.";
  } else {
    ordemRemanejamento = [...(cotasChecklists.remanejamento[modalidadeMaisEspecifica] || [])];
    explicacaoCascata =
      "Pelo art. 4º da Lei nº 12.711/2012 (com redação da Lei nº 14.723/2023), as instituições federais de ensino técnico de nível médio reservam >= 50% das vagas a egressos integrais do Ensino Fundamental público. Todos concorrem PRIMEIRO em AC e, não atingindo a nota de corte, disputam em cascata até " +
      `${modalidadeMaisEspecifica}: ${modalidadesEmCascata.join(" -> ")}.`;
  }

  const ehMenor = menor18Flag || (idade !== null && idade < 18);
  if (atendeCriterioEscola && atendeBaixaRenda && !cadunico) {
    alertas.push(
      "Para as cotas LB_* (<= 1 SM), manter o CadÚnico atualizado agiliza a análise socioeconômica nos editais dos Institutos Federais e CEFETs.",
    );
  }

  const checklist = [];
  const ck = cotasChecklists.checklists;
  const addGrupo = (key) => {
    const grp = ck[key];
    if (grp) {
      checklist.push({
        categoria: grp.categoria,
        itens: [...grp.itens],
        observacao: grp.observacao,
      });
    }
  };

  if (atendeCriterioEscola) {
    if (fundPublico || enccejaFund) addGrupo("escolaridade_fundamental");
    if (escolaCampo) addGrupo("escolaridade_campo");
    if (ehMenor) addGrupo("menor_responsavel_tecnico");
    if (atendeBaixaRenda) {
      if (cadunico) addGrupo("renda_cadunico");
      addGrupo("renda_geral");
    }
    if (autodeclaradoPpi === "preto" || autodeclaradoPpi === "pardo") {
      addGrupo("ppi_preto_pardo");
    } else if (autodeclaradoPpi === "indigena") {
      addGrupo("ppi_indigena");
    }
    if (quilombola) addGrupo("quilombola");
    if (pcd) addGrupo("pcd");
  }

  const citacoesLegais = [
    {
      norma: "Lei nº 12.711/2012 (redação da Lei nº 14.723/2023)",
      dispositivo: "art. 4º e art. 5º",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14723.htm",
      resumo:
        "Estende a reserva de 50% (LI_*/LB_*, quilombolas, PcD, PPI e teto de 1 SM per capita) às instituições federais de ensino técnico de nível médio para egressos do Ensino Fundamental público.",
    },
    {
      norma: "Decreto nº 11.781/2023",
      dispositivo: "art. 1º e art. 2º",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/decreto/d11781.htm",
      resumo: "Regulamenta a reserva de vagas e apuração de renda familiar per capita.",
    },
    {
      norma: "Portaria MEC nº 2.027/2023",
      dispositivo: "arts. 1º a 4º",
      url_oficial: "https://mecnormas.mec.gov.br/pesquisa/detalhar/5120",
      resumo: "Atualiza diretrizes operacionais das cotas na Rede Federal.",
    },
    {
      norma: `Parâmetro de Salário Mínimo (${competencia})`,
      dispositivo: params.meta.base_legal_sm,
      url_oficial: null,
      resumo: `Teto de 1 SM per capita vigente: ${formatBRL(tetoBaixaRenda)} (renda familiar apurada: ${formatBRL(rendaPerCapita)}/pessoa).`,
    },
  ];

  return {
    competencia,
    parametros_provisorios: Boolean(params.meta.provisional),
    modalidade_tecnico: modalidadeTecnico,
    renda_per_capita: rendaPerCapita,
    teto_baixa_renda: tetoBaixaRenda,
    atende_baixa_renda: atendeBaixaRenda,
    atende_criterio_escola: atendeCriterioEscola,
    modalidades_elegiveis_em_cascata: modalidadesEmCascata,
    modalidade_mais_especifica: modalidadeMaisEspecifica,
    ordem_remanejamento_sugerida: ordemRemanejamento,
    explicacao_cascata: explicacaoCascata,
    checklist_documental: checklist,
    alertas,
    citacoes_legais: citacoesLegais,
    aviso_legal: AVISO_LEGAL_TECNICO_EJA,
  };
}

export function verificarPartiuIf(entrada, params) {
  const matriculado9 = Boolean(entrada.matriculado_9_ano_publica);
  const fundIntegral =
    entrada.fundamental_integral_escola_publica === undefined
      ? true
      : Boolean(entrada.fundamental_integral_escola_publica);
  const rendaFamiliar = entrada.renda_familiar_bruta_mensal ?? 0;
  const pessoasFamilia = Math.max(1, Number(entrada.pessoas_familia || 1));
  const autodeclaradoPpi = entrada.autodeclarado_ppi || "nenhum";
  const quilombola = Boolean(entrada.quilombola);
  const pcd = Boolean(entrada.pcd);
  const cadunico = Boolean(entrada.possui_cadunico_atualizado);
  const competencia = params.meta.competencia;

  const rendaPerCapita = divRoundHalfUp(rendaFamiliar, pessoasFamilia, 2);
  const tetoBaixaRenda = tetoEmSM(params, params.tecnico.teto_baixa_renda_sm);
  const atendeBaixaRenda = parseBigScaled(rendaPerCapita) <= parseBigScaled(tetoBaixaRenda);

  const isPpi = autodeclaradoPpi !== "nenhum";
  const gruposPrioritarios = [];
  if (atendeBaixaRenda) gruposPrioritarios.push("baixa_renda_1sm");
  if (isPpi) gruposPrioritarios.push("ppi");
  if (quilombola) gruposPrioritarios.push("quilombola");
  if (pcd) gruposPrioritarios.push("pcd");

  let situacao;
  if (!matriculado9) {
    situacao = "inelegivel_etapa_ou_rede";
  } else if (fundIntegral && gruposPrioritarios.length > 0) {
    situacao = "prioritario_partiu_if";
  } else {
    situacao = "elegivel_sem_prioridade_cotas";
  }

  const ajudaMensal = quantizeBRL(params.tecnico.partiu_if_bolsa_mensal);
  const duracaoMeses = Number(params.tecnico.partiu_if_duracao_meses);
  const valorTotalEstimado = mulRoundHalfUp(ajudaMensal, duracaoMeses, 2);
  const cargaHoraria = Number(params.tecnico.partiu_if_carga_horaria_horas);
  const freqMin = Number(params.tecnico.partiu_if_frequencia_minima_percentual);

  const alertas = [];
  if (params.meta.provisional && params.meta.nota_provisoria) {
    alertas.push(`Parâmetros provisórios (${competencia}): ${params.meta.nota_provisoria}`);
  }
  if (situacao === "inelegivel_etapa_ou_rede") {
    alertas.push(
      "O Partiu IF atende estudantes regularmente matriculados no 9º ano do Ensino Fundamental da rede pública que se preparam para o técnico integrado nos IFs/CEFETs.",
    );
  } else if (situacao === "elegivel_sem_prioridade_cotas") {
    alertas.push(
      "O público prioritário do Partiu IF é formado por estudantes do 9º ano público nos grupos da Lei nº 14.723/2023 (renda <= 1 SM per capita, PPI, quilombolas ou PcD). Sem enquadramento prioritário, a participação depende de eventuais vagas ociosas.",
    );
  } else {
    alertas.push(
      `O recebimento da ajuda de custo de ${formatBRL(ajudaMensal)}/mês durante os ${duracaoMeses} meses exige frequência mínima mensal de ${freqMin}% nas aulas do curso.`,
    );
  }

  if (situacao === "prioritario_partiu_if" && atendeBaixaRenda && !cadunico) {
    alertas.push(
      "Para comprovar renda <= 1 SM per capita no edital do campus, ter o CadÚnico atualizado costuma substituir a entrega de múltiplos comprovantes de renda familiar.",
    );
  }

  const checklistDocumental = [
    "Comprovante ou declaração de matrícula ativa no 9º ano do Ensino Fundamental público.",
    "Histórico escolar parcial do Ensino Fundamental (ou declaração de escolaridade pública).",
    "RG/CPF do estudante e do representante legal (menor de 18 anos).",
  ];
  if (atendeBaixaRenda) {
    checklistDocumental.push(
      "Folha Resumo do CadÚnico ou comprovantes de renda familiar <= 1 SM per capita.",
    );
  }
  if (isPpi) {
    checklistDocumental.push("Autodeclaração étnico-racial assinada pelo estudante e responsável.");
  }
  if (quilombola) {
    checklistDocumental.push("Declaração de pertencimento quilombola conforme edital do IF.");
  }
  if (pcd) {
    checklistDocumental.push("Laudo médico comprobatório da condição de PcD.");
  }

  const citacoesLegais = [
    {
      norma: "Programa Partiu IF — Portaria MEC / SETEC e FAQ Oficial MEC",
      dispositivo: "Critérios de acesso, carga horária (320h) e bolsa (R$ 200/mês)",
      url_oficial: "https://www.gov.br/mec/pt-br/acesso-a-informacao/perguntas-frequentes/partiu-if",
      resumo:
        "Curso gratuito de reforço escolar em Português, Matemática, Ciências da Natureza e acompanhamento psicopedagógico para estudantes do 9º ano público nos grupos prioritários da Lei nº 14.723/2023.",
    },
    {
      norma: "Lei nº 14.723/2023 (Lei de Cotas)",
      dispositivo: "Critérios de grupo prioritário e teto de 1 SM per capita",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14723.htm",
      resumo: `Teto de renda baixa renda referência (${competencia}): ${formatBRL(tetoBaixaRenda)} por pessoa.`,
    },
  ];

  return {
    competencia,
    parametros_provisorios: Boolean(params.meta.provisional),
    situacao,
    grupos_prioritarios: gruposPrioritarios,
    renda_per_capita: rendaPerCapita,
    teto_baixa_renda: tetoBaixaRenda,
    atende_baixa_renda: atendeBaixaRenda,
    ajuda_custo_mensal: ajudaMensal,
    duracao_meses: duracaoMeses,
    valor_total_estimado: valorTotalEstimado,
    carga_horaria_horas: cargaHoraria,
    frequencia_minima_percentual: freqMin,
    checklist_documental: checklistDocumental,
    alertas,
    citacoes_legais: citacoesLegais,
    aviso_legal: AVISO_LEGAL_TECNICO_EJA,
  };
}

export function calcularVestibulinhoEtec(entrada, params, vestibulinhosGuia) {
  const acertos = Math.trunc(Number(entrada.acertos || 0));
  const totalQuestoes = Math.trunc(Number(entrada.total_questoes || 50));
  if (acertos > totalQuestoes) {
    throw new Error(
      `Número de acertos (${acertos}) não pode ultrapassar total_questoes (${totalQuestoes}).`,
    );
  }

  const modalidadeCurso = entrada.modalidade_curso || "ensino_medio_integrado";
  const afro = Boolean(entrada.afrodescendente);
  const publica6a9 = Boolean(entrada.escolaridade_publica_fundamental_6_ao_9);
  const temPa =
    entrada.nota_prova_aptidao !== null &&
    entrada.nota_prova_aptidao !== undefined &&
    entrada.nota_prova_aptidao !== "";
  const pcd = Boolean(entrada.pcd);
  const vagasTurma = Math.trunc(Number(entrada.vagas_turma || 40));
  const ufRef = entrada.uf_referencia === undefined ? "SP" : entrada.uf_referencia;
  const competencia = params.meta.competencia;

  const aplicavel = modalidadeCurso !== "especializacao_tecnica";
  const percAfro = aplicavel && afro ? quantizeBRL(params.tecnico.etec_bonus_afrodescendencia) : 0;
  const percPublica =
    aplicavel && publica6a9 ? quantizeBRL(params.tecnico.etec_bonus_escola_publica) : 0;

  const fatorScaled =
    parseBigScaled("1") + parseBigScaled(percAfro) + parseBigScaled(percPublica);
  const percTotal = roundScaled16To2Decimals((parseBigScaled(percAfro) + parseBigScaled(percPublica)) * 10n ** 8n);
  const fator = roundScaled16To2Decimals(fatorScaled * 10n ** 8n);

  let notaBaseScaled;
  let formulaAplicada;
  if (!temPa) {
    notaBaseScaled = parseBigScaled(acertos);
    formulaAplicada = "NF = N * (1 + A + P)";
  } else {
    const nScaled = parseBigScaled(acertos);
    const paScaled = parseBigScaled(entrada.nota_prova_aptidao);
    notaBaseScaled = (nScaled + 2n * paScaled) / 2n;
    formulaAplicada = "NF = [(N + 2 * PA) / 2] * (1 + A + P)";
  }

  const notaBase = roundScaled16To2Decimals(notaBaseScaled * 10n ** 8n);
  const notaFinal = roundScaled16To2Decimals(notaBaseScaled * fatorScaled);
  const ganho = subBRL(notaFinal, notaBase);
  const superaMaximo = !temPa && parseBigScaled(notaFinal) > parseBigScaled(totalQuestoes);

  let vagasPcd;
  if (vagasTurma < 32) {
    vagasPcd = Number(params.tecnico.etec_cota_pcd_vagas_turma_ate_31);
  } else if (vagasTurma <= 40) {
    vagasPcd = Number(params.tecnico.etec_cota_pcd_vagas_turma_32_a_40);
  } else {
    const calc = divRoundHalfUp(
      mulRoundHalfUp(vagasTurma, params.tecnico.etec_cota_pcd_percentual_ibge, 6),
      100,
      0,
    );
    vagasPcd = Math.max(Number(params.tecnico.etec_cota_pcd_vagas_turma_32_a_40), calc);
  }

  const alertas = [];
  if (!aplicavel && (afro || publica6a9)) {
    alertas.push(
      "Nos cursos de Especialização Técnica de Nível Médio, o Sistema de Pontuação Acrescida não é aplicado à nota final (as respostas valem apenas para pesquisa CPS).",
    );
  }
  if (superaMaximo) {
    alertas.push(
      `Com a Pontuação Acrescida aplicada, sua nota final (${notaFinal}) supera o total de questões da prova (${totalQuestoes}), o que é normal e válido na regra do Vestibulinho ETEC.`,
    );
  }
  if (pcd) {
    alertas.push(
      `Reserva PcD (Lei Estadual SP nº 18.167/2025): ${vagasPcd} vaga(s) reservada(s) para turma de ${vagasTurma} vagas (6,3% IBGE). O candidato PcD concorre simultaneamente na Ampla Concorrência e acumula normalmente a Pontuação Acrescida, devendo enviar laudo médico no prazo do edital.`,
    );
  }
  if (aplicavel && publica6a9) {
    alertas.push(
      "Os +10% de escolaridade pública exigem comprovação integral do 6º ao 9º ano (ou 5ª a 8ª série) em escola pública na matrícula; na falta de documento, a pontuação acrescida é cancelada.",
    );
  }

  const ufUpper = ufRef ? String(ufRef).trim().toUpperCase() : "";
  const redesUf = ufUpper
    ? (vestibulinhosGuia.redes_estaduais || []).filter((item) => item.uf === ufUpper)
    : [];

  const citacoesLegais = [
    {
      norma: vestibulinhosGuia.etec.norma_pontuacao,
      dispositivo: "Sistema de Pontuação Acrescida (NF = N*(1+A+P))",
      url_oficial: vestibulinhosGuia.etec.url_oficial,
      resumo:
        "Concede +3% ao candidato que se autodeclarar afrodescendente e +10% ao egresso integral de escola pública do 6º ao 9º ano (+13% cumulativos).",
    },
    {
      norma: vestibulinhosGuia.etec.norma_cota_pcd,
      dispositivo: "Reserva de vagas PcD nas ETECs/FATECs",
      url_oficial: vestibulinhosGuia.etec.url_oficial,
      resumo:
        "Reserva 2 vagas (< 32 vagas) ou 3 vagas (32–40 vagas) conforme proporção PcD de 6,3% da população paulista (Censo IBGE 2022), com concorrência simultânea em AC.",
    },
  ];

  return {
    competencia,
    modalidade_curso: modalidadeCurso,
    acertos,
    total_questoes: totalQuestoes,
    pontuacao_acrescida_aplicavel: aplicavel,
    percentual_afrodescendencia: percAfro,
    percentual_escolaridade_publica: percPublica,
    percentual_bonus_total: percTotal,
    fator_multiplicador: fator,
    formula_aplicada: formulaAplicada,
    nota_base: notaBase,
    nota_final: notaFinal,
    ganho_pontuacao_acrescida: ganho,
    supera_maximo_prova: superaMaximo,
    vagas_reservadas_pcd_turma: vagasPcd,
    concorre_pcd_e_ampla_simultaneamente: true,
    criterios_desempate: [...vestibulinhosGuia.etec.criterios_desempate],
    redes_estaduais_uf: redesUf,
    alertas,
    citacoes_legais: citacoesLegais,
    aviso_legal: AVISO_LEGAL_TECNICO_EJA,
  };
}
