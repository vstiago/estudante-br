/**
 * Auditor offline zero-PII de lista de material escolar (Lei nº 12.886/2013 + CDC) e
 * Escudo de Direitos em Escolas Privadas (Lei nº 9.870/1999).
 * Paridade 100% com src/estudante_br/basica/{material_escolar,escola_privada}.py.
 */

import {
  AVISO_LEGAL_BASICA,
  divRoundHalfUp,
  formatBRL,
  mulRoundHalfUp,
  quantizeBRL,
  subBRL,
} from "./money.js";

const SAFE_ALLOWLIST_PREFIXES = [
  "giz de cera",
  "pincel escolar",
  "pincel artistico",
  "pincel chato",
  "marca-texto",
  "marca texto",
];

function escapeRegex(s) {
  return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

function normLower(texto) {
  return String(texto || "")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .trim()
    .toLowerCase()
    .replace(/\s+/g, " ");
}

function extrairLinhas(itensTexto, itens) {
  const brutas = [];
  if (itensTexto) {
    brutas.push(...String(itensTexto).split(/[\r\n;]+/));
  }
  if (Array.isArray(itens)) {
    brutas.push(...itens);
  }
  const limpas = [];
  for (const raw of brutas) {
    const stripped = String(raw || "")
      .replace(/^\s*(?:[-*•]+|\d{1,3}[.)]\s+)/, "")
      .trim();
    if (stripped) limpas.push(stripped);
  }
  return limpas;
}

function termMatches(normLine, term) {
  const t = normLower(term);
  if (!t) return false;
  const rx = new RegExp(`(?:^|[^a-z0-9])${escapeRegex(t)}(?:e?s)?(?=$|[^a-z0-9])`);
  return rx.test(normLine);
}

function stripSafeAllowlist(normLine) {
  let masked = normLine;
  for (const safe of SAFE_ALLOWLIST_PREFIXES) {
    const rx = new RegExp(`(?:^|[^a-z0-9])${escapeRegex(safe)}(?:s)?(?=$|[^a-z0-9])`, "g");
    masked = masked.replace(rx, " ");
  }
  return masked.replace(/\s+/g, " ").trim();
}

function extractQuantities(normLine) {
  const leadM = /^\s*(\d+)\b/.exec(normLine);
  const leadQty = leadM ? Number(leadM[1]) : 1;

  const pkgM = /(\d+)\s*(?:resmas?|pacotes?|pcts?|caixas?|cxs?)\b/.exec(normLine);
  const pkgMentions = /\b(?:resmas?|pacotes?|pcts?)\b/.test(normLine);
  const pkgQty = pkgM ? Number(pkgM[1]) : pkgMentions ? leadQty : 0;

  const unitM = /(\d+)\s*(?:folhas?|unidades?|uns?|tubos?)\b/.exec(normLine);
  const unitQty = unitM ? Number(unitM[1]) : leadQty;
  return [pkgQty, unitQty];
}

export function auditarListaMaterial(entrada, params, regras) {
  const competencia = params.meta.competencia;
  const etapa = entrada.etapa || "fundamental";
  const linhas = extrairLinhas(entrada.itens_texto || null, entrada.itens || []);

  const auditados = [];
  for (const rawLine of linhas) {
    const norm = normLower(rawLine);
    const masked = stripSafeAllowlist(norm);
    let achou = false;

    for (const cond of regras.itens_condicionais_creche || []) {
      if ((cond.termos || []).some((t) => termMatches(norm, t))) {
        if (etapa === "creche") {
          auditados.push({
            item_original: rawLine,
            item_normalizado: norm,
            status: "permitido",
            codigo_regra: cond.codigo,
            categoria: "higiene_pessoal_creche",
            motivo:
              "Permitido na creche/berçário por ser item de uso individual da criança.",
            base_legal: "Lei nº 12.886/2013",
          });
        } else {
          auditados.push({
            item_original: rawLine,
            item_normalizado: norm,
            status: "proibido",
            codigo_regra: cond.codigo,
            categoria: "higiene_coletiva",
            motivo: cond.motivo_fora_creche,
            base_legal: "Lei nº 12.886/2013 (Lei nº 9.870/1999, art. 1º, § 7º)",
          });
        }
        achou = true;
        break;
      }
    }
    if (achou) continue;

    for (const proibido of regras.itens_proibidos || []) {
      if ((proibido.termos || []).some((t) => termMatches(masked, t))) {
        auditados.push({
          item_original: rawLine,
          item_normalizado: norm,
          status: "proibido",
          codigo_regra: proibido.codigo,
          categoria: proibido.categoria,
          motivo: proibido.motivo,
          base_legal: "Lei nº 12.886/2013 (Lei nº 9.870/1999, art. 1º, § 7º)",
        });
        achou = true;
        break;
      }
    }
    if (achou) continue;

    for (const abusivo of regras.padroes_abusivos_cdc || []) {
      if ((abusivo.termos || []).some((t) => termMatches(masked, t))) {
        auditados.push({
          item_original: rawLine,
          item_normalizado: norm,
          status: "alerta",
          codigo_regra: abusivo.codigo,
          categoria: abusivo.tipo,
          motivo: abusivo.motivo,
          base_legal: "CDC (Lei nº 8.078/1990, arts. 39, I e V, e 51)",
        });
        achou = true;
        break;
      }
    }
    if (achou) continue;

    const [pkgQty, unitQty] = extractQuantities(norm);
    for (const lim of regras.itens_limite_quantidade || []) {
      if ((lim.termos || []).some((t) => termMatches(norm, t))) {
        const excedeuPkg = pkgQty > Number(lim.limite_pacotes);
        const excedeuUnit = unitQty > Number(lim.limite_unidades);
        if (excedeuPkg || excedeuUnit) {
          auditados.push({
            item_original: rawLine,
            item_normalizado: norm,
            status: "alerta",
            codigo_regra: `quantidade_${lim.codigo}`,
            categoria: "quantidade_desproporcional",
            motivo: lim.motivo,
            base_legal: "Lei nº 12.886/2013 e CDC art. 39, V",
          });
          achou = true;
          break;
        }
      }
    }
    if (achou) continue;

    let cat = "uso_individual";
    for (const allow of regras.itens_permitidos_explicitos || []) {
      if (termMatches(norm, allow.termo)) {
        cat = allow.categoria;
        break;
      }
    }
    auditados.push({
      item_original: rawLine,
      item_normalizado: norm,
      status: "permitido",
      codigo_regra: "uso_individual_ok",
      categoria: cat,
      motivo: "Item compatível com uso pedagógico individual do estudante.",
      base_legal: "Lei nº 12.886/2013",
    });
  }

  const proibidosList = auditados.filter((i) => i.status === "proibido");
  const alertasList = auditados.filter((i) => i.status === "alerta");
  const permitidosCount = auditados.filter((i) => i.status === "permitido").length;
  const possuiIrreg = proibidosList.length > 0 || alertasList.length > 0;

  let modelo = null;
  if (possuiIrreg) {
    const linhasModelo = [
      "Assunto: Solicitação de esclarecimento/adequação de lista de material escolar (Lei nº 12.886/2013 e CDC)",
      "",
      "À Direção / Coordenação Escolar,",
      "",
      "Solicito revisão e justificativa pedagógica por escrito acerca dos seguintes itens constantes na lista de material desta etapa:",
    ];
    for (const item of [...proibidosList, ...alertasList]) {
      const tag =
        item.status === "proibido"
          ? "Item de uso coletivo (Lei 12.886/2013)"
          : "Alerta CDC";
      linhasModelo.push(`- ${item.item_original} [${tag}]: ${item.motivo}`);
    }
    linhasModelo.push(
      "",
      "Nos termos do art. 1º, § 7º, da Lei nº 9.870/1999 (incluído pela Lei nº 12.886/2013) e do art. 39, I e V, do CDC, é nula cláusula que transfira custo de material de uso coletivo, imponha marca específica ou condicione a aquisição à própria instituição de ensino.",
      "",
      "Atenciosamente,",
      "Responsável / Família - Estudante da etapa/série",
    );
    modelo = linhasModelo.join("\n");
  }

  const alertas = [];
  if (proibidosList.length > 0) {
    alertas.push(
      `Foram identificados ${proibidosList.length} item(ns) proibidos de uso coletivo pela Lei nº 12.886/2013. A escola não pode condicionar a matrícula ou frequência à entrega desses produtos.`,
    );
  }
  if (alertasList.length > 0) {
    alertas.push(
      `Foram identificados ${alertasList.length} ponto(s) de atenção pelo CDC (exigência de marca, venda casada/taxa ou volume desproporcional). Solicite o plano de uso pedagógico individual.`,
    );
  }

  return {
    competencia,
    etapa,
    total_itens_analisados: auditados.length,
    total_proibidos: proibidosList.length,
    total_alertas: alertasList.length,
    total_permitidos: permitidosCount,
    possui_irregularidades: possuiIrreg,
    itens_auditados: auditados,
    modelo_solicitacao_anonima: modelo,
    alertas,
    citacoes_legais: [
      {
        norma: "Lei nº 12.886/2013 (altera Lei nº 9.870/1999, art. 1º, § 7º)",
        dispositivo: "art. 1º, § 7º",
        url_oficial: regras.geral.url_lei,
        resumo:
          "Torna nula cláusula contratual que obrigue o fornecimento adicional de material escolar de uso coletivo dos estudantes ou da instituição.",
      },
      {
        norma: "Código de Defesa do Consumidor (Lei nº 8.078/1990)",
        dispositivo: "arts. 39, I e V, e 51",
        url_oficial: regras.geral.url_cdc,
        resumo:
          "Proíbe venda casada, exigência abusiva de marca específica e cobrança de vantagem manifestamente excessiva.",
      },
    ],
    aviso_legal: AVISO_LEGAL_BASICA,
  };
}

export function verificarEscolaPrivada(entrada, params) {
  const competencia = params.meta.competencia;
  const b = params.basica;
  const prazoDias = Number(b.escola_privada_prazo_planilha_dias);
  const tetoRetPct = Number(b.escola_privada_retencao_referencia_max_pct);

  const situacao = entrada.situacao || "retencao_documentos";
  const antecedencia =
    entrada.dias_antecedencia_planilha !== null &&
    entrada.dias_antecedencia_planilha !== undefined &&
    entrada.dias_antecedencia_planilha !== ""
      ? Number(entrada.dias_antecedencia_planilha)
      : null;

  const hasPago =
    entrada.valor_pago_antecipado !== null &&
    entrada.valor_pago_antecipado !== undefined &&
    entrada.valor_pago_antecipado !== "";
  const pago = hasPago ? quantizeBRL(entrada.valor_pago_antecipado) : null;

  const hasPct =
    entrada.percentual_retencao_exigido !== null &&
    entrada.percentual_retencao_exigido !== undefined &&
    entrada.percentual_retencao_exigido !== "";
  const pctReq = hasPct ? quantizeBRL(entrada.percentual_retencao_exigido) : null;

  const inadimplente = Boolean(entrada.inadimplencia_no_ano_anterior);

  const max10 = pago !== null ? divRoundHalfUp(mulRoundHalfUp(pago, tetoRetPct, 4), 100, 2) : null;
  const retExigida =
    pago !== null && pctReq !== null
      ? divRoundHalfUp(mulRoundHalfUp(pago, pctReq, 4), 100, 2)
      : null;
  const restituicaoMin = pago !== null && max10 !== null ? subBRL(pago, max10) : null;

  const alertas = [];
  const direitos = [
    "Durante o ano ou semestre letivo contratado, são vedadas sanções pedagógicas e retenção de histórico ou declaração de transferência por inadimplência (Lei nº 9.870/1999, art. 6º).",
  ];

  let praticaIlegal;
  let enquadramento;
  let explicacao;

  if (situacao === "retencao_documentos") {
    praticaIlegal = true;
    enquadramento =
      "PROIBIDA POR LEI - Retenção de documentos escolares (Lei 9.870/1999, art. 6º)";
    explicacao =
      "A instituição de ensino não pode reter histórico escolar, guia de transferência, certificados ou boletins por atraso em mensalidades em nenhum mês do ano.";
    direitos.push(
      "Obrigação imediata de expedição dos documentos de transferência quando solicitados.",
    );
    alertas.push(
      "A dívida civil deve ser cobrada pelos meios regulares sem constrangimento, não podendo impedir o estudante de mudar de escola (ECA art. 53).",
    );
  } else if (situacao === "sancao_pedagogica_inadimplencia") {
    praticaIlegal = true;
    enquadramento =
      "PROIBIDA POR LEI - Sanção pedagógica por inadimplência (Lei 9.870/1999, art. 6º)";
    explicacao =
      "São expressamente proibidos a suspensão de provas escolares, a retenção de documentos escolares ou a aplicação de quaisquer penalidades pedagógicas ou exposição constrangedora do aluno em razão de atraso no pagamento.";
    direitos.push(
      "Participação normal em aulas, avaliações, atividades e acesso ao boletim até o encerramento do período letivo contratado.",
    );
    alertas.push(
      "Cobranças não podem expor o estudante em sala de aula nem bloquear notas no portal durante o ano letivo vigente (Lei nº 9.870/1999, art. 6º e CDC art. 42).",
    );
  } else if (situacao === "reajuste_anuidade") {
    if (antecedencia !== null && antecedencia < prazoDias) {
      praticaIlegal = true;
      enquadramento = `IRREGULAR - Divulgação fora do prazo legal mínimo de ${prazoDias} dias (Lei 9.870/1999, art. 2º)`;
      explicacao = `O texto da proposta contratual, o valor apurado e a planilha de custos devem ser divulgados em local de fácil acesso com pelo menos ${prazoDias} dias de antecedência ao encerramento das rematrículas (informado: ${antecedencia} dias).`;
      alertas.push(
        "Qualquer aumento na anuidade só é legítimo quando acompanhado de variação de custos de pessoal e custeio demonstrada em planilha (Lei nº 9.870/1999, art. 1º, § 3º e § 4º).",
      );
    } else {
      praticaIlegal = false;
      enquadramento = `EXIGE PLANILHA E ANTECEDÊNCIA DE ${prazoDias} DIAS (Lei 9.870/1999, art. 2º)`;
      explicacao = `Além da antecedência mínima de ${prazoDias} dias antes do fim da matrícula, a escola deve justificar o reajuste em planilha de variação de custos (sem reajuste extra no mesmo ano antes de 12 meses).`;
    }
    direitos.push(
      "Acesso público ao contrato, valor anual/semestral e planilha de custos antes do prazo final de renovação.",
    );
  } else if (situacao === "desistencia_antes_aulas") {
    if (pctReq !== null && pctReq > tetoRetPct) {
      praticaIlegal = true;
      enquadramento =
        "CLÁUSULA POTENCIALMENTE ABUSIVA - Retenção acima de 10% antes das aulas (CDC art. 51)";
      explicacao = `Retenção informada de ${pctReq}% supera a referência usual de ${tetoRetPct}% admitida pelos Procons para despesas administrativas quando o cancelamento ocorre antes do início das aulas e sem prejuízo efetivo de vaga.`;
    } else {
      praticaIlegal = false;
      enquadramento =
        "RESTITUIÇÃO INTEGRAL OU RETENÇÃO ADMINISTRATIVA LIMITADA (CDC art. 51)";
      explicacao = `Antes do início das aulas, não houve prestação do serviço educacional. A jurisprudência e os Procons consideram nula a perda total do valor pago, admitindo no máximo pequena retenção comprovada de despesas administrativas (referência de até ${tetoRetPct}%).`;
    }
    if (pago !== null && max10 !== null && restituicaoMin !== null) {
      direitos.push(
        `Referência para valor pago de ${formatBRL(pago)}: retenção máxima usual de ${formatBRL(max10)} (10%) e restituição mínima esperada de ${formatBRL(restituicaoMin)}.`,
      );
      if (retExigida !== null && retExigida > max10) {
        const excesso = subBRL(retExigida, max10);
        alertas.push(
          `A retenção cobrada (${formatBRL(retExigida)}) excede em ${formatBRL(excesso)} o teto de referência de 10%.`,
        );
      }
    }
    alertas.push(
      "Se a inscrição ocorreu fora do estabelecimento (internet/telefone), o CDC art. 49 assegura arrependimento em 7 dias com devolução de 100% do valor pago.",
    );
  } else {
    praticaIlegal = false;
    if (inadimplente) {
      enquadramento =
        "RECUSA DE RENOVAÇÃO PERMITIDA APÓS O PERÍODO (Lei 9.870/1999, art. 5º)";
      explicacao =
        "Pelo art. 5º da Lei nº 9.870/1999, a escola particular não é obrigada a renovar o contrato para o novo ano/semestre se houver inadimplência pendente ao fim do período anterior, mas deve entregar documentos de transferência sem bloqueios.";
      alertas.push(
        "Mesmo havendo recusa de renovação para o próximo ano, a escola é proibida de reter histórico escolar ou desligar o estudante antes do fim do ano em curso.",
      );
    } else {
      enquadramento = "DIREITO À RENOVAÇÃO NO PRAZO ESCOLAR (Lei 9.870/1999, art. 5º)";
      explicacao =
        "Alunos já matriculados adimplentes têm direito à renovação da matrícula no prazo fixado no calendário escolar, salvo desligamento disciplinar regimental.";
    }
    direitos.push(
      "Garantia de transferência sem retenção documental mesmo quando não houver renovação (Lei nº 9.870/1999, art. 6º).",
    );
  }

  return {
    competencia,
    situacao,
    pratica_ilegal_ou_abusiva: praticaIlegal,
    enquadramento_legal: enquadramento,
    explicacao_detalhada: explicacao,
    valor_pago_antecipado: pago,
    valor_referencia_max_10pct: max10,
    valor_retencao_exigido: retExigida,
    valor_restituicao_minima_referencia: restituicaoMin,
    prazo_legal_planilha_dias: prazoDias,
    direitos_garantidos: direitos,
    alertas,
    citacoes_legais: [
      {
        norma: "Lei nº 9.870/1999 (Mensalidades Escolares)",
        dispositivo: "arts. 1º, 2º, 5º e 6º",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/leis/l9870.htm",
        resumo:
          "Proíbe suspensão de provas, retenção de documentos e penalidades pedagógicas por inadimplência, regula planilha de 45 dias e renovação de matrícula.",
      },
      {
        norma: "Código de Defesa do Consumidor (Lei nº 8.078/1990)",
        dispositivo: "arts. 39, 42, 49 e 51",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm",
        resumo:
          "Veda cláusulas abusivas de perda integral de valores pagos e cobrança vexatória do consumidor.",
      },
    ],
    aviso_legal: AVISO_LEGAL_BASICA,
  };
}
