/**
 * Análise determinística do PNAES (Lei nº 14.914/2024), Bolsa Permanência (PBP) e acúmulo de bolsas.
 * Paridade 100% com src/estudante_br/direitos/pnaes_bolsas.py.
 */

import { AVISO_LEGAL_TRABALHO, addBRL, divRoundHalfUp, formatBRL, quantizeBRL, tetoEmSM } from "./money.js";

const CIT_PNAES = {
  norma: "Lei nº 14.914/2024 (PNAES)",
  dispositivo: "arts. 4º, 6º e 8º a 10",
  url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2024/lei/l14914.htm",
  resumo:
    "Define prioridade no PAE, critérios da Bolsa Permanência (PBP) e teto de 1,5 SM em auxílios pecuniários (isento para indígenas/quilombolas).",
};

const CIT_CNPQ = {
  norma: "Portaria CNPq nº 2.539/2025 e Portaria nº 2.634/2026",
  dispositivo: "art. 10 e Anexo (PIBIC)",
  url_oficial: "https://www.gov.br/cnpq/pt-br",
  resumo:
    "Permite PIBIC em cursos presenciais e EaD, e estágio mediante declaração formal do orientador; proíbe vínculo CLT/estatutário.",
};

const CIT_PIBID = {
  norma: "Portaria CAPES nº 90/2024",
  dispositivo: "arts. 34 e revogação da Portaria nº 259/2019",
  url_oficial: "https://www.gov.br/capes/pt-br",
  resumo:
    "Regulamenta o PIBID (vedando acúmulo com outras bolsas CAPES/CNPq e vínculo CLT na IES/escola parceira) e revoga a Residência Pedagógica.",
};

const CIT_PDM_LIC = {
  norma: "Portaria CAPES nº 220/2025 (Pé-de-Meia Licenciaturas)",
  dispositivo: "arts. 2º, 4º § 2º e 5º",
  url_oficial: "https://www.gov.br/capes/pt-br",
  resumo:
    "Veda acúmulo com outras bolsas acadêmicas (PIBIC, PIBID, CAPES/CNPq), admitindo acúmulo com auxílios estudantis/PNAES.",
};

const CIT_CAPES_POS = {
  norma: "Portarias CAPES nº 133/2023 e nº 187/2023",
  dispositivo: "acúmulo na pós-graduação",
  url_oficial: "https://www.gov.br/capes/pt-br",
  resumo:
    "Permite acúmulo de bolsas de mestrado/doutorado CAPES com atividade remunerada, sujeito à regulamentação do programa (PPG).",
};

const CIT_ESTAGIO_CLT = {
  norma: "Lei nº 11.788/2008",
  dispositivo: "arts. 3º e 10",
  url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2007-2010/2008/lei/l11788.htm",
  resumo: "Estágio exige compatibilidade de horário escolar e não gera vínculo CLT.",
};

const RAW_PAIR_RULES = {
  "auxilio_pnaes|pbp": [
    "permitido_com_condicao",
    "PBP e auxílios pecuniários PNAES/PAE podem ser acumulados até o teto global de 1,5 SM (teto dispensado para indígenas e quilombolas).",
    CIT_PNAES,
  ],
  "pbp|pibic": [
    "permitido",
    "Bolsa Permanência (PBP) é expressamente acumulável com bolsa de pesquisa PIBIC.",
    CIT_PNAES,
  ],
  "pbp|pibid": [
    "permitido",
    "Bolsa Permanência (PBP) é expressamente acumulável com bolsa do PIBID.",
    CIT_PNAES,
  ],
  "pbp|pe_de_meia_licenciaturas": [
    "permitido",
    "Pé-de-Meia Licenciaturas pode ser acumulado com PNAES / Bolsa Permanência (PBP).",
    CIT_PDM_LIC,
  ],
  "capes_pos|pbp": [
    "permitido",
    "PBP atende graduação/EPT e é legalmente compatível quando previsto na transição; verifique encerramento do PBP ao colar grau.",
    CIT_PNAES,
  ],
  "estagio|pbp": [
    "permitido_com_condicao",
    "Acúmulo permitido desde que a renda familiar per capita permaneça <= 1 SM (para não indígenas/quilombolas) e não haja choque com carga mínima de 5h/dia.",
    CIT_PNAES,
  ],
  "clt_geral|pbp": [
    "permitido_com_condicao",
    "Acúmulo possível somente se a renda familiar per capita continuar <= 1 SM (regra geral) ou para indígenas/quilombolas (isentos do requisito de renda).",
    CIT_PNAES,
  ],
  "clt_ies_ou_escola_parceira|pbp": [
    "permitido_com_condicao",
    "Acúmulo possível se a renda familiar per capita continuar <= 1 SM (ou indígena/quilombola) e respeitadas as regras funcionais da instituição.",
    CIT_PNAES,
  ],
  "auxilio_pnaes|pibic": [
    "permitido",
    "Auxílios de permanência (PNAES) são acumuláveis com bolsas de iniciação científica CNPq.",
    CIT_CNPQ,
  ],
  "auxilio_pnaes|pibid": [
    "permitido",
    "Auxílios de permanência (PNAES) são acumuláveis com bolsa PIBID.",
    CIT_PNAES,
  ],
  "auxilio_pnaes|pe_de_meia_licenciaturas": [
    "permitido",
    "Auxílios de assistência estudantil/PNAES são exceção expressa e acumulam com Pé-de-Meia Licenciaturas.",
    CIT_PDM_LIC,
  ],
  "auxilio_pnaes|estagio": [
    "permitido_com_condicao",
    "Permitido desde que a bolsa de estágio não faça a renda per capita superar o limite do edital PNAES da IES (em regra 1 SM).",
    CIT_PNAES,
  ],
  "estagio|pibic": [
    "permitido_com_condicao",
    "PIBIC permite estágio (obrigatório ou não obrigatório) desde que o orientador emita declaração formal de não prejuízo à pesquisa (arquivada por 5 anos).",
    CIT_CNPQ,
  ],
  "clt_geral|pibic": [
    "proibido",
    "É vedado acumular bolsa de iniciação científica PIBIC/CNPq com vínculo empregatício CLT ou estatutário.",
    CIT_CNPQ,
  ],
  "clt_ies_ou_escola_parceira|pibic": [
    "proibido",
    "É vedado acumular bolsa PIBIC/CNPq com vínculo empregatício CLT/estatutário.",
    CIT_CNPQ,
  ],
  "pibic|pibid": [
    "proibido",
    "Vedado acumular bolsas de fomento acadêmico CNPq (PIBIC) e CAPES (PIBID) simultaneamente.",
    CIT_PIBID,
  ],
  "pe_de_meia_licenciaturas|pibic": [
    "proibido",
    "A Portaria CAPES nº 220/2025 proíbe acumular Pé-de-Meia Licenciaturas com PIBIC/CNPq.",
    CIT_PDM_LIC,
  ],
  "capes_pos|pibic": [
    "proibido",
    "Incompatível acumular bolsa de graduação PIBIC com bolsa de pós-graduação CAPES.",
    CIT_CNPQ,
  ],
  "pe_de_meia_licenciaturas|pibid": [
    "proibido",
    "A Portaria CAPES nº 220/2025 proíbe acumular Pé-de-Meia Licenciaturas com PIBID.",
    CIT_PDM_LIC,
  ],
  "clt_geral|pibid": [
    "permitido_com_condicao",
    "PIBID admite emprego CLT desde que não seja na IES nem na escola parceira e garanta as horas mínimas semanais do programa (10h/sem).",
    CIT_PIBID,
  ],
  "clt_ies_ou_escola_parceira|pibid": [
    "proibido",
    "PIBID veda vínculo trabalhista com a IES promotora do subprojeto ou escola parceira.",
    CIT_PIBID,
  ],
  "estagio|pibid": [
    "permitido_com_condicao",
    "Compatível se não houver choque de horário e o estudante cumprir integralmente a carga do PIBID.",
    CIT_PIBID,
  ],
  "capes_pos|pibid": [
    "proibido",
    "Vedado acumular duas bolsas CAPES de formação/pesquisa de níveis distintos.",
    CIT_PIBID,
  ],
  "capes_pos|pe_de_meia_licenciaturas": [
    "proibido",
    "Vedado acumular Pé-de-Meia Licenciaturas com outras bolsas CAPES/CNPq/FNDE.",
    CIT_PDM_LIC,
  ],
  "estagio|pe_de_meia_licenciaturas": [
    "permitido",
    "A vedação do art. 4º § 2º alcança outras bolsas CAPES/CNPq/FNDE, não impedindo estágio (desde que mantidos frequência e aproveitamento acadêmico).",
    CIT_PDM_LIC,
  ],
  "clt_geral|pe_de_meia_licenciaturas": [
    "permitido",
    "A vedação normativa foca em outras bolsas acadêmicas (CAPES/CNPq/FNDE), não havendo vedação direta a trabalho CLT desde que mantida aprovação e frequência integral.",
    CIT_PDM_LIC,
  ],
  "clt_ies_ou_escola_parceira|pe_de_meia_licenciaturas": [
    "permitido",
    "Sem vedação específica na Portaria CAPES nº 220/2025, observada compatibilidade horária e desempenho acadêmico.",
    CIT_PDM_LIC,
  ],
  "capes_pos|estagio": [
    "permitido_com_condicao",
    "Regra geral CAPES permite acúmulo com atividade remunerada, mediante anuência do PPG.",
    CIT_CAPES_POS,
  ],
  "capes_pos|clt_geral": [
    "permitido_com_condicao",
    "Portarias CAPES 133 e 187/2023 permitem acúmulo com CLT se autorizado pelo PPG.",
    CIT_CAPES_POS,
  ],
  "capes_pos|clt_ies_ou_escola_parceira": [
    "permitido_com_condicao",
    "Permitido em regra pela CAPES, sujeito a aprovação do colegiado do PPG e regras de dedicação.",
    CIT_CAPES_POS,
  ],
  "clt_geral|estagio": [
    "permitido_com_condicao",
    "Estágio e emprego CLT paralelo são juridicamente possíveis em empregadores distintos, exigindo compatibilidade integral de horários com as aulas.",
    CIT_ESTAGIO_CLT,
  ],
  "clt_ies_ou_escola_parceira|estagio": [
    "permitido_com_condicao",
    "Possível se forem vínculos distintos e sem desvio de jornada; na mesma concedente pode configurar fraude se confundir estágio com emprego.",
    CIT_ESTAGIO_CLT,
  ],
};

export function verificarPnaesEAcumuloBolsas(entrada, params) {
  const competencia = params.meta.competencia;
  const pnaes = params.pnaes;
  const rendaFamiliar = Number(entrada.renda_familiar_bruta_mensal || 0);
  const pessoasFamilia = Math.max(1, Number(entrada.pessoas_familia || 1));
  const instFederal = entrada.instituicao_federal !== false;
  const indigenaQuilombola = Boolean(entrada.indigena_ou_quilombola);
  const pcd = Boolean(entrada.pcd);
  const carga5h = Boolean(entrada.curso_carga_minima_5h_ou_ept);
  const modalidadeCurso = entrada.modalidade_curso || "presencial";
  const bolsasEVinculos = Array.isArray(entrada.bolsas_e_vinculos) ? entrada.bolsas_e_vinculos : [];
  const outrosAuxilios = quantizeBRL(entrada.valor_outros_auxilios_permanencia_mensal || 0);
  const recPbf = Boolean(entrada.familia_recebe_bolsa_familia);
  const recBpc = Boolean(entrada.familia_recebe_bpc);

  const rendaPerCapita = divRoundHalfUp(rendaFamiliar, pessoasFamilia, 2);
  const tetoPaeAbs = tetoEmSM(params, pnaes.teto_prioridade_absoluta_sm);
  const tetoPae = tetoEmSM(params, pnaes.teto_prioridade_pae_sm);
  const teto15Sm = tetoEmSM(params, pnaes.pbp_teto_acumulo_auxilios_sm);

  let faixaPae;
  if (!instFederal) {
    faixaPae = "nao_se_aplica_privada";
  } else if (rendaPerCapita <= tetoPaeAbs) {
    faixaPae = "prioridade_maxima";
  } else if (rendaPerCapita <= tetoPae || pcd || indigenaQuilombola) {
    faixaPae = "prioridade";
  } else {
    faixaPae = "sem_prioridade_renda";
  }

  let elegivelPbp = false;
  let valorPbp = 0;
  if (instFederal && indigenaQuilombola) {
    elegivelPbp = true;
    valorPbp = quantizeBRL(pnaes.pbp_indigena_quilombola_mensal);
  } else if (instFederal && rendaPerCapita <= tetoPae && carga5h) {
    elegivelPbp = true;
    valorPbp = quantizeBRL(pnaes.pbp_geral_mensal);
  }

  const itensUnicos = [...new Set(bolsasEVinculos)];
  const itensSet = new Set(itensUnicos);
  const pbpIncluido = itensSet.has("pbp") && elegivelPbp;
  const totalAuxilios = addBRL(pbpIncluido ? valorPbp : 0, outrosAuxilios);
  const pbpIsentoCap = indigenaQuilombola;
  const excedeTeto = !pbpIsentoCap && totalAuxilios > teto15Sm;

  const analise = [];
  const alertas = [];
  if (params.meta.provisional && params.meta.nota_provisoria) {
    alertas.push(`Parâmetros provisórios (${competencia}): ${params.meta.nota_provisoria}`);
  }

  if (itensSet.has("residencia_pedagogica")) {
    analise.push({
      itens: ["residencia_pedagogica"],
      status: "programa_encerrado",
      explicacao:
        "A Portaria CAPES nº 259/2019 foi revogada pela Portaria CAPES nº 90/2024; não houve novos editais da Residência Pedagógica no ciclo 2024-2026 (substituída na prática por PIBID ampliado e Pé-de-Meia Licenciaturas).",
      citacao: CIT_PIBID,
    });
  }
  if (itensSet.has("pe_de_meia_licenciaturas") && modalidadeCurso !== "presencial") {
    analise.push({
      itens: ["pe_de_meia_licenciaturas"],
      status: "proibido",
      explicacao:
        "O Pé-de-Meia Licenciaturas exige matrícula em curso de licenciatura PRESENCIAL (além de média simples >= 650 no ENEM utilizado no ingresso).",
      citacao: CIT_PDM_LIC,
    });
  }
  if (itensSet.has("pibic") && modalidadeCurso === "ead") {
    analise.push({
      itens: ["pibic"],
      status: "permitido_com_condicao",
      explicacao:
        "A Portaria CNPq nº 2.634/2026 alterou a Portaria nº 2.539/2025 (art. 10) para permitir PIBIC em cursos EaD e semipresenciais, conforme regras do edital da instituição.",
      citacao: CIT_CNPQ,
    });
  }
  if (itensSet.has("pbp") && !elegivelPbp) {
    analise.push({
      itens: ["pbp"],
      status: "proibido",
      explicacao:
        "Perfil não atende aos critérios do PBP (IFES/Rede Federal + renda <= 1 SM e curso >= 5h/dia ou EPT, ou condição indígena/quilombola).",
      citacao: CIT_PNAES,
    });
  }

  for (let i = 0; i < itensUnicos.length; i += 1) {
    for (let j = i + 1; j < itensUnicos.length; j += 1) {
      const a = itensUnicos[i];
      const b = itensUnicos[j];
      const key = [a, b].sort().join("|");
      const rule = RAW_PAIR_RULES[key];
      if (rule) {
        analise.push({
          itens: [a, b],
          status: rule[0],
          explicacao: rule[1],
          citacao: rule[2],
        });
      }
    }
  }

  if (excedeTeto) {
    alertas.push(
      `Soma de auxílios pecuniários de assistência estudantil (${formatBRL(totalAuxilios)}) ultrapassa o teto de 1,5 SM (${formatBRL(teto15Sm)}) previsto no art. 10, § 3º da Lei nº 14.914/2024 (teto não aplicável a indígenas e quilombolas).`,
    );
  }
  if (!instFederal) {
    alertas.push(
      "O PNAES (Lei nº 14.914/2024) aplica-se às IFES e à Rede Federal EPT. Em instituições privadas com ProUni 100%, verifique as regras próprias de Bolsa Permanência do ProUni.",
    );
  }
  if (pcd && faixaPae === "prioridade") {
    alertas.push(
      "Estudantes com deficiência (PcD) têm prioridade no PAE/PNAES independentemente de renda ou escola de origem (Lei nº 14.914/2024, art. 6º).",
    );
  }

  const alertasCadunico = [
    "Auxílios assistenciais de permanência estudantil (PNAES, PBP, moradia/alimentação) têm natureza assistencial e NÃO entram na renda do CadÚnico / Bolsa Família (Lei nº 14.601/2023, art. 4º, § 1º, I e III; Decreto nº 11.016/2022, art. 5º, VI).",
  ];
  if (
    recPbf ||
    itensSet.has("estagio") ||
    itensSet.has("pibic") ||
    itensSet.has("clt_geral") ||
    itensSet.has("clt_ies_ou_escola_parceira")
  ) {
    alertasCadunico.push(
      "No Bolsa Família, rendimentos habituais de emprego, estágio ou bolsas contínuas de pesquisa podem ser computados após atualização cadastral/CNIS. Caso a per capita ultrapasse R$ 218,00 (até R$ 706,00), aplica-se a Regra de Proteção (50% do benefício + 36 meses de Retorno Garantido — Decreto nº 12.064/2024, art. 33).",
    );
  }
  if (recBpc || itensSet.has("estagio")) {
    alertasCadunico.push(
      "No BPC/LOAS, os valores recebidos a título de bolsa de estágio supervisionado e contrato de aprendizagem são EXPRESSAMENTE excluídos do cálculo de renda familiar (Lei nº 8.742/1993, art. 20, § 9º).",
    );
  }

  const acumuloValido =
    !excedeTeto &&
    !analise.some((item) => item.status === "proibido" || item.status === "programa_encerrado");

  return {
    competencia,
    parametros_provisorios: Boolean(params.meta.provisional),
    renda_per_capita: rendaPerCapita,
    faixa_prioridade_pae: faixaPae,
    elegivel_pbp: elegivelPbp,
    valor_pbp_mensal: valorPbp,
    pbp_isento_teto_1_5_sm: pbpIsentoCap,
    teto_auxilios_permanencia_1_5_sm: teto15Sm,
    total_auxilios_permanencia_estimado: totalAuxilios,
    excede_teto_1_5_sm: excedeTeto,
    acumulo_valido: acumuloValido,
    analise_acumulo: analise,
    alertas_cadunico_pbf_bpc: alertasCadunico,
    alertas,
    citacoes_legais: [CIT_PNAES, CIT_CNPQ, CIT_PIBID, CIT_PDM_LIC, CIT_CAPES_POS],
    aviso_legal: AVISO_LEGAL_TRABALHO,
  };
}
