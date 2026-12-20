/**
 * Motores determinísticos de frequência multi-regra, afastamentos legais e Novo Ensino Médio.
 * Paridade 100% com src/estudante_br/basica/frequencia.py.
 */

import {
  AVISO_LEGAL_BASICA,
  DEC_MULT,
  divRoundHalfUp,
  formatBRL,
  parseBigScaled,
  quantizeBRL,
  subBRL,
} from "./money.js";

function calcMaxFaltas(totalPrevisto, pisoPct, unidade) {
  const complementPct = 100 - Number(pisoPct);
  const numScaled = parseBigScaled(totalPrevisto) * parseBigScaled(complementPct);
  const denScaled = 100n * DEC_MULT * DEC_MULT;
  if (unidade === "horas") {
    const floorScaled2 = (numScaled * 100n) / denScaled;
    return Number(floorScaled2) / 100;
  }
  return Number(numScaled / denScaled);
}

function meetsPisoExact(presencas, totalPrevisto, pisoPct) {
  const lhs = parseBigScaled(presencas) * 100n * DEC_MULT;
  const rhs = parseBigScaled(totalPrevisto) * parseBigScaled(pisoPct);
  return lhs >= rhs;
}

export function avaliarFrequenciaMultiRegra(entrada, params) {
  const competencia = params.meta.competencia;
  const b = params.basica;

  const etapa = entrada.etapa || "medio";
  const unidade = entrada.unidade || "aulas";
  const total = quantizeBRL(entrada.total_previsto || 1);
  const faltasBrutas = quantizeBRL(Math.max(0, Number(entrada.faltas_acumuladas || 0)));
  const amparadasRaw = quantizeBRL(Math.max(0, Number(entrada.faltas_amparadas_lei || 0)));
  const amparadas = quantizeBRL(Math.min(amparadasRaw, faltasBrutas));
  const faltasComp = quantizeBRL(Math.max(0, subBRL(faltasBrutas, amparadas)));
  const presencas = quantizeBRL(Math.max(0, subBRL(total, faltasComp)));
  const presencasX100 = Number(parseBigScaled(presencas, 2));
  const freqPctExact = divRoundHalfUp(presencasX100, total, 2);

  const recebePeDeMeia = Boolean(entrada.recebe_pe_de_meia);
  const recebeBolsaFamilia = Boolean(entrada.recebe_bolsa_familia);
  const idadeEstudante =
    entrada.idade_estudante !== null &&
    entrada.idade_estudante !== undefined &&
    entrada.idade_estudante !== ""
      ? Number(entrada.idade_estudante)
      : null;
  const participaPartiuIf = Boolean(entrada.participa_partiu_if);

  const specs = [
    [
      "piso_60",
      "60% - Educação Infantil / Pré-escola",
      Number(b.frequencia_minima_pre_escola_pct),
      etapa === "pre_escola" ||
        (recebeBolsaFamilia &&
          idadeEstudante !== null &&
          idadeEstudante >= 4 &&
          idadeEstudante <= 5),
      "LDB art. 31, IV e condicionalidade Bolsa Família (4 a 5 anos).",
    ],
    [
      "piso_75",
      "75% - Aprovação LDB / Bolsa Família / Partiu IF",
      Number(b.frequencia_minima_ldb_pct),
      etapa !== "pre_escola" ||
        participaPartiuIf ||
        (recebeBolsaFamilia &&
          idadeEstudante !== null &&
          idadeEstudante >= 6 &&
          idadeEstudante <= 17),
      "LDB art. 24, VI (Fundamental e Médio), Bolsa Família (6-17 anos) e Partiu IF.",
    ],
    [
      "piso_80",
      "80% - Parcela mensal do Programa Pé-de-Meia",
      Number(b.frequencia_minima_pe_de_meia_pct),
      ["medio", "eja_medio", "tecnico_integrado"].includes(etapa) || recebePeDeMeia,
      `Lei nº 14.818/2024 e Portaria MEC nº 169/2026 (parcela de ${formatBRL(b.pe_de_meia_parcela_frequencia_mensal)}).`,
    ],
  ];

  const pisos = [];
  const atendimentos = {};
  for (const [codigo, nome, pisoPct, aplicavel, regraLegal] of specs) {
    const atendido = meetsPisoExact(presencas, total, pisoPct);
    const maxFaltas = calcMaxFaltas(total, pisoPct, unidade);
    const saldo = quantizeBRL(Math.max(0, subBRL(maxFaltas, faltasComp)));
    const excedente = quantizeBRL(Math.max(0, subBRL(faltasComp, maxFaltas)));
    atendimentos[codigo] = atendido;
    pisos.push({
      codigo,
      nome,
      percentual_minimo: pisoPct,
      aplicavel_ao_perfil: aplicavel,
      atendido,
      max_faltas_permitidas: maxFaltas,
      saldo_faltas_restantes: saldo,
      excedente_faltas: excedente,
      regra_legal: regraLegal,
    });
  }

  const atende60 = atendimentos.piso_60;
  const atende75 = atendimentos.piso_75;
  const atende80 = atendimentos.piso_80;
  const perfilEm = ["medio", "eja_medio", "tecnico_integrado"].includes(etapa) || recebePeDeMeia;
  const zonaCritica = atende75 && !atende80 && perfilEm;

  let situacaoGeral;
  if (etapa === "pre_escola" && !recebePeDeMeia) {
    situacaoGeral = atende60 ? "atende_pre_escola_60" : "risco_reprovacao_ldb";
  } else if (!atende75) {
    situacaoGeral = "risco_reprovacao_ldb";
  } else if (zonaCritica) {
    situacaoGeral = "atencao_zona_critica_pe_de_meia";
  } else {
    situacaoGeral = "regular_todos_pisos";
  }

  const alertas = [];
  if (params.meta.provisional && params.meta.nota_provisoria) {
    alertas.push(`Parâmetros provisórios (${competencia}): ${params.meta.nota_provisoria}`);
  }
  if (amparadasRaw > faltasBrutas) {
    alertas.push(
      "As faltas amparadas informadas superaram as faltas acumuladas; o cálculo considerou zero faltas computáveis.",
    );
  }
  if (amparadas > 0) {
    alertas.push(
      `${amparadas} ${unidade} com amparo legal (DL 1.044/1969, Lei 6.202/1975 ou Lei 13.796/2019) foram descontadas da apuração por não gerarem reprovação por falta.`,
    );
  }
  if (zonaCritica) {
    alertas.push(
      `ZONA CRÍTICA PÉ-DE-MEIA (75%-79,9%): com ${freqPctExact}%, você atende ao mínimo escolar da LDB (75%), MAS fica abaixo dos 80% exigidos e perde a parcela mensal de ${formatBRL(b.pe_de_meia_parcela_frequencia_mensal)} no Pé-de-Meia do mês apurado.`,
    );
  }
  if (perfilEm || recebePeDeMeia) {
    alertas.push(
      "Calendário Pé-de-Meia (Portaria MEC nº 169/2026, ensino médio regular; EJA tem cadência semestral): 9ª parcela 21-28/12/2026, 10ª parcela 25/01-01/02/2027 e Conclusão (R$ 1.000,00) + ENEM (R$ 200,00 para concluintes do 3º ano) em 22/02-01/03/2027 (saque da conclusão após finalizar o 3º ano).",
    );
  }
  if (etapa !== "pre_escola" && !atende75) {
    alertas.push(
      `Abaixo do mínimo de 75% da LDB (excedeu ${pisos[1].excedente_faltas} ${unidade}). Procure a coordenação imediatamente para conferir lançamentos, justificativas legais e busca ativa/compensação de ausências previstas no regimento.`,
    );
  } else if (etapa === "pre_escola" && !atende60) {
    alertas.push(
      "Na Educação Infantil (4 e 5 anos), a LDB art. 31, IV e o Bolsa Família exigem frequência mínima de 60%. Verifique imediatamente os registros junto à escola.",
    );
  }
  if (participaPartiuIf && !atende75) {
    alertas.push(
      "Programa Partiu IF: é exigida frequência mensal mínima de 75% para recebimento da ajuda de custo de R$ 200,00.",
    );
  }
  if (recebeBolsaFamilia) {
    const pisoPbf =
      idadeEstudante !== null && idadeEstudante >= 4 && idadeEstudante <= 5
        ? "60% (4 a 5 anos)"
        : "75% (6 a 17 anos)";
    alertas.push(
      `Condicionalidade Bolsa Família (${pisoPbf}): mantenha justificativas arquivadas na secretaria escolar e no CRAS quando houver faltas médicas/legais.`,
    );
  }

  return {
    competencia,
    etapa,
    unidade,
    total_previsto: total,
    faltas_brutas: faltasBrutas,
    faltas_amparadas_lei: amparadas,
    faltas_computaveis: faltasComp,
    presencas_computaveis: presencas,
    frequencia_atual_pct: freqPctExact,
    atende_60: atende60,
    atende_75: atende75,
    atende_80: atende80,
    zona_critica_pe_de_meia: zonaCritica,
    situacao_geral: situacaoGeral,
    pisos,
    alertas,
    citacoes_legais: [
      {
        norma: "LDB - Lei nº 9.394/1996",
        dispositivo: "art. 24, VI e art. 31, IV",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/leis/l9394.htm",
        resumo:
          "Fixa frequência mínima de 60% na pré-escola e 75% do total de horas letivas para aprovação no Ensino Fundamental e Médio.",
      },
      {
        norma: "Lei nº 14.818/2024 e Portaria MEC nº 169/2026 (Pé-de-Meia)",
        dispositivo: "Condicionalidade de frequência mensal",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2024/lei/l14818.htm",
        resumo:
          "Exige frequência mínima mensal de 80% das horas ofertadas para liberação da parcela mensal de incentivo-frequência.",
      },
    ],
    cross_links: [
      {
        projeto: "vstiago/direitos-br",
        ferramenta: "Pé-de-Meia & Bolsa Família",
        descricao:
          "Verifique critérios socioeconômicos (CadÚnico <= 0,5 SM) e calendário de pagamentos do Pé-de-Meia e Bolsa Família.",
        url: "https://github.com/vstiago/direitos-br",
      },
    ],
    aviso_legal: AVISO_LEGAL_BASICA,
  };
}

export function verificarAfastamentoLegal(entrada, params) {
  const competencia = params.meta.competencia;
  const b = params.basica;
  const motivo = entrada.motivo || "saude_exercicios_domiciliares";
  const mesGestacao =
    entrada.mes_gestacao !== null &&
    entrada.mes_gestacao !== undefined &&
    entrada.mes_gestacao !== ""
      ? Number(entrada.mes_gestacao)
      : null;
  const possuiDoc =
    entrada.possui_atestado_ou_declaracao === undefined
      ? true
      : Boolean(entrada.possui_atestado_ou_declaracao);

  const alertas = [];
  let requisitos;
  let prazos;
  let citacoes;
  let duracao = null;

  if (motivo === "gestante") {
    const desde8 = mesGestacao === null || mesGestacao >= Number(b.gestante_mes_inicio_direito);
    if (desde8) {
      requisitos = [
        "Requerimento formal à direção/secretaria da escola solicitando regime de exercícios domiciliares (Lei nº 6.202/1975).",
        "Atestado médico informando o período de afastamento (a partir do 8º mês), sem exposição desnecessária de dados clínicos sensíveis.",
      ];
      prazos = [
        `Duração legal padrão: ${b.gestante_meses_exercicios_domiciliares} meses a partir do ${b.gestante_mes_inicio_direito}º mês de gestação.`,
        "Em casos excepcionais devidamente comprovados por atestado médico, o período de repouso antes e depois do parto pode ser ampliado.",
        "Assegurado o direito à prestação dos exames finais em data/formato compatível.",
      ];
      if (!possuiDoc) {
        alertas.push(
          "Solicite atestado médico simples ao pré-natal para formalizar a concessão do regime de exercícios domiciliares.",
        );
      }
    } else {
      requisitos = [
        "Antes do 8º mês, o afastamento por intercorrência médica exige atestado para regime de exercícios domiciliares pelo Decreto-Lei nº 1.044/1969.",
        `A licença automática de ${b.gestante_meses_exercicios_domiciliares} meses pela Lei nº 6.202/1975 inicia-se no ${b.gestante_mes_inicio_direito}º mês.`,
      ];
      prazos = [
        "Protocole imediatamente na secretaria assim que obtiver atestado médico de repouso (DL 1.044/1969) e renove/converta para a Lei 6.202/1975 no 8º mês.",
      ];
      alertas.push(
        `Gestação no ${mesGestacao}º mês: antes do ${b.gestante_mes_inicio_direito}º mês, utilize o Decreto-Lei nº 1.044/1969 caso haja recomendação médica de repouso.`,
      );
    }
    citacoes = [
      {
        norma: "Lei nº 6.202/1975",
        dispositivo: "art. 1º e parágrafo único",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/leis/1970-1979/l6202.htm",
        resumo:
          "Assegura à estudante gestante, a partir do 8º mês e durante 3 meses, assistência pelo regime de exercícios domiciliares e direito aos exames.",
      },
      {
        norma: "Decreto-Lei nº 1.044/1969",
        dispositivo: "arts. 1º a 4º",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/decreto-lei/del1044.htm",
        resumo: "Regime de exercícios domiciliares para incapacidade física temporária.",
      },
    ];
    duracao = Number(b.gestante_meses_exercicios_domiciliares);
  } else if (motivo === "guarda_religiosa") {
    requisitos = [
      "Requerimento prévio e formal de prestação alternativa entregue à secretaria escolar por motivo de consciência ou crença religiosa (Lei nº 13.796/2019).",
      "Indicação do dia/horário protegido pela guarda religiosa (sem exigir comprovação invasiva nem cobrança de taxa adicional).",
    ];
    prazos = [
      "O requerimento deve ser protocolado com antecedência razoável em relação à prova ou ao início das aulas no turno afetado.",
      "A escola deve oferecer gratuitamente prova ou aula de reposição em data alternativa ou trabalho escrito/modalidade equivalente em substituição à ausência.",
    ];
    if (!possuiDoc) {
      alertas.push(
        "Entregue solicitação formal assinada (pelo responsável, se menor de 18 anos) requerendo a prestação alternativa prevista na LDB art. 7º-A.",
      );
    }
    citacoes = [
      {
        norma: "Lei nº 13.796/2019 (inclui art. 7º-A na LDB)",
        dispositivo: "art. 7º-A, caput e §§ 1º a 4º",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2019/lei/l13796.htm",
        resumo:
          "Garante ausência justificada por escusa de consciência religiosa a aulas e provas mediante prestação alternativa gratuita e sem ônus ao estudante.",
      },
    ];
  } else {
    requisitos = [
      "Laudo ou atestado médico atestando incapacidade física temporária para frequência às aulas presenciais e compatibilidade com manutenção do aprendizado no domicílio.",
      "Não é obrigatório expor o código CID no protocolo administrativo escolar quando houver sigilo médico; basta a indicação clínica de afastamento e período.",
    ];
    prazos = [
      "Protocole na secretaria escolar logo no início do afastamento (ou por terceiro / canal digital da escola).",
      "A escola deve entregar roteiro de exercícios domiciliares e manter o acompanhamento sem computar faltas punitivas no período deferido.",
    ];
    if (!possuiDoc) {
      alertas.push(
        "Sem atestado médico indicando o período necessário, a escola pode registrar falta comum. Peça o documento sem necessidade de CID público.",
      );
    }
    citacoes = [
      {
        norma: "Decreto-Lei nº 1.044/1969",
        dispositivo: "arts. 1º, 2º e 3º",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/decreto-lei/del1044.htm",
        resumo:
          "Concede tratamento excepcional mediante exercícios domiciliares a alunos portadores de afecções que impossibilitem a frequência física temporária.",
      },
    ];
  }

  alertas.push(
    "Privacidade LGPD: escolas não podem exigir publicação ou digitação aberta de diagnóstico clínico (CID) em formulários sem tratamento médico sigiloso.",
  );

  return {
    competencia,
    motivo,
    amparado_regime_especial: true,
    exige_cid_no_atestado: false,
    duracao_padrao_meses: duracao,
    direito_provas_ou_atividades_alternativas: true,
    cobrar_taxa_segunda_chamada_proibido: true,
    requisitos_documentais: requisitos,
    prazos_e_procedimentos: prazos,
    alertas,
    citacoes_legais: citacoes,
    aviso_legal: AVISO_LEGAL_BASICA,
  };
}

export function conferirCargaNovoEnsinoMedio(entrada, params) {
  const competencia = params.meta.competencia;
  const b = params.basica;

  const modalidade = entrada.modalidade || "regular";
  const horasFgb = Math.max(0, Number(entrada.horas_fgb_ofertadas || 0));
  const horasIt = Math.max(0, Number(entrada.horas_itinerario_ou_tecnico_ofertadas || 0));
  const cnct =
    entrada.curso_tecnico_cnct_horas !== null &&
    entrada.curso_tecnico_cnct_horas !== undefined &&
    entrada.curso_tecnico_cnct_horas !== ""
      ? Math.max(0, Number(entrada.curso_tecnico_cnct_horas))
      : null;

  const totalOfertado = horasFgb + horasIt;
  const alertas = [];

  let fgbMin;
  let itinerarioMin;
  let totalMin;
  let regraAplicada;
  let articulacao300h = false;

  if (modalidade === "regular") {
    fgbMin = Number(b.nem_regular_fgb_horas);
    itinerarioMin = Number(b.nem_regular_itinerario_horas);
    totalMin = Number(b.nem_regular_total_horas);
    regraAplicada = `Ensino Médio Regular: mínimo de ${fgbMin}h de Formação Geral Básica + ${itinerarioMin}h de Itinerários Formativos (total mínimo ${totalMin}h).`;
  } else {
    const corte1800 = Number(b.nem_tecnico_cnct_horas_corte_1800);
    const totalBase = Number(b.nem_tecnico_total_minimo_horas);
    if (cnct !== null && cnct >= corte1800) {
      fgbMin = Number(b.nem_tecnico_fgb_minimo_cnct_horas);
      articulacao300h = true;
      totalMin = Math.max(totalBase, fgbMin + cnct);
      itinerarioMin = Math.max(cnct, totalMin - fgbMin);
      regraAplicada = `Técnico Integrado ao Médio com curso CNCT de ${cnct}h: FGB admitida a partir de ${fgbMin}h (com 300h articuladas à formação técnica) e total mínimo de ${totalMin}h nos 3 anos.`;
    } else {
      fgbMin = Number(b.nem_tecnico_fgb_padrao_horas);
      const tecMin = cnct !== null ? cnct : 900;
      totalMin = Math.max(totalBase, fgbMin + tecMin);
      itinerarioMin = Math.max(tecMin, totalMin - fgbMin);
      regraAplicada = `Técnico Integrado / Concomitante (regra padrão): mínimo de ${fgbMin}h de FGB + formação técnica/itinerários totalizando ao menos ${totalMin}h.`;
    }
  }

  const atendeFgb = horasFgb >= fgbMin;
  const atendeIt = horasIt >= itinerarioMin;
  const atendeTotal = totalOfertado >= totalMin;
  const conforme = atendeFgb && atendeIt && atendeTotal;

  const deficitFgb = Math.max(0, fgbMin - horasFgb);
  const deficitTotal = Math.max(0, totalMin - totalOfertado);

  if (!atendeFgb) {
    alertas.push(
      `Déficit de ${deficitFgb}h na Formação Geral Básica em relação ao piso legal de ${fgbMin}h da Lei nº 14.945/2024.`,
    );
  }
  if (!atendeIt) {
    alertas.push(
      `Faltam ${itinerarioMin - horasIt}h na carga de itinerários formativos / habilitação técnica (mínimo de referência: ${itinerarioMin}h).`,
    );
  }
  if (!atendeTotal) {
    alertas.push(
      `Carga horária total ofertada (${totalOfertado}h) está ${deficitTotal}h abaixo do mínimo legal de ${totalMin}h nos 3 anos.`,
    );
  }
  if (modalidade === "tecnico_integrado" && !articulacao300h) {
    alertas.push(
      "Para reduzir a FGB para 1.800h no Técnico Integrado, a Lei nº 14.945/2024 exige articulação com curso técnico do CNCT >= 800h (com até 300h integradas).",
    );
  }

  return {
    competencia,
    modalidade,
    regra_aplicada: regraAplicada,
    fgb_minima_exigida: fgbMin,
    itinerario_ou_tecnico_minimo: itinerarioMin,
    total_minimo_exigido: totalMin,
    total_ofertado: totalOfertado,
    atende_fgb: atendeFgb,
    atende_itinerario_ou_tecnico: atendeIt,
    atende_total: atendeTotal,
    conforme_lei_14945: conforme,
    deficit_fgb_horas: deficitFgb,
    deficit_total_horas: deficitTotal,
    regra_articulacao_300h_aplicavel: articulacao300h,
    alertas,
    citacoes_legais: [
      {
        norma: "Lei nº 14.945/2024 (Novo Ensino Médio, altera LDB)",
        dispositivo: "LDB arts. 24, 35-A e 36-B",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2024/lei/l14945.htm",
        resumo:
          "Recomposição da FGB para 2.400h + 600h de itinerários no EM regular e regra de 2.100h ou 1.800h (com técnico CNCT >= 800h) na formação técnica.",
      },
    ],
    aviso_legal: AVISO_LEGAL_BASICA,
  };
}
