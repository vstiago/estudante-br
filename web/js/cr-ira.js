/**
 * Calculadora determinística de CR/IRA/CRA, conversão de escalas e risco de jubilamento.
 * Paridade 100% com src/estudante_br/graduacao/cr_ira.py.
 */

import { AVISO_LEGAL_ACESSO, divRoundHalfUp, mulRoundHalfUp } from "./money.js";

const MENCAO_UNB_MAP = {
  SS: [9.5, 95.0, 4.0],
  MS: [8.0, 80.0, 3.5],
  MM: [6.0, 60.0, 2.7],
  MI: [4.0, 40.0, 1.5],
  II: [2.0, 20.0, 0.7],
  SR: [0.0, 0.0, 0.0],
};

const CONCEITO_AF_MAP = {
  A: [9.5, 95.0, 4.0],
  B: [8.0, 80.0, 3.3],
  C: [6.5, 65.0, 2.5],
  D: [5.0, 50.0, 1.7],
  F: [0.0, 0.0, 0.0],
};

function q2(val) {
  return mulRoundHalfUp(String(val), "1", 2);
}

export function calcularCrIraEJubilamento(entrada) {
  const escala = String(entrada.escala || "nota_10");
  const crAtual = Number(entrada.cr_atual ?? 0);
  const credConc = Math.max(0, Number(entrada.creditos_concluidos ?? 0));
  const credRest = Math.max(0, Number(entrada.creditos_restantes_proximos ?? 20));
  const crMetaRaw = entrada.cr_meta;
  const crMeta =
    crMetaRaw === null || crMetaRaw === undefined || String(crMetaRaw).trim() === ""
      ? null
      : Number(crMetaRaw);
  const semCursados = Math.max(0, Number(entrada.semestres_cursados ?? 1));
  const prazoMax = Math.max(1, Number(entrada.prazo_maximo_semestres ?? 14));
  const trancUsados = Math.max(0, Number(entrada.trancamentos_usados ?? 0));
  const limTranc = Math.max(0, Number(entrada.limite_trancamentos ?? 4));
  const mencaoConv = entrada.mencao_ou_conceito_converter
    ? String(entrada.mencao_ou_conceito_converter).trim().toUpperCase()
    : "";

  const maxEscala = escala === "nota_100" ? 100 : 10;
  if (escala !== "nota_100" && crAtual > 10) {
    throw new Error("Para a escala selecionada, cr_atual deve estar entre 0 e 10.");
  }

  const cr10 = escala === "nota_100" ? divRoundHalfUp(crAtual, 10, 2) : q2(crAtual);
  const cr100 = escala === "nota_100" ? q2(crAtual) : mulRoundHalfUp(crAtual, 10, 2);
  const gpa4 = mulRoundHalfUp(divRoundHalfUp(cr10, 10, 6), 4, 2);

  const alertas = [];
  let notaNec = null;
  let metaViavel = null;

  if (crMeta !== null) {
    if (crMeta > maxEscala) {
      throw new Error(`cr_meta (${crMeta}) acima do máximo da escala (${maxEscala}).`);
    }
    if (credRest === 0) {
      metaViavel = crAtual >= crMeta;
      notaNec = 0;
      alertas.push("Sem créditos restantes informados: meta comparada diretamente ao CR atual.");
    } else {
      const totalCred = credConc + credRest;
      const pontosAtuais = mulRoundHalfUp(crAtual, credConc, 4);
      const pontosAlvo = mulRoundHalfUp(crMeta, totalCred, 4);
      const falta = Number((pontosAlvo - pontosAtuais).toFixed(4));
      if (falta <= 0) {
        notaNec = 0;
        metaViavel = true;
        alertas.push("Meta já garantida mesmo com nota mínima nos próximos créditos.");
      } else {
        notaNec = divRoundHalfUp(falta, credRest, 2);
        metaViavel = notaNec <= maxEscala;
        if (!metaViavel) {
          alertas.push(
            `Meta inatingível nos próximos ${credRest} crédito(s): exigiria média ${notaNec.toFixed(2)}, acima do teto ${maxEscala}.`,
          );
        } else {
          alertas.push(
            `Para atingir ${crMeta}, mantenha média mínima de ${notaNec.toFixed(2)} nos próximos ${credRest} crédito(s).`,
          );
        }
      }
    }
  }

  const semRest = prazoMax - semCursados;
  const trancRest = Math.max(0, limTranc - trancUsados);
  let risco = "baixo";
  if (semRest <= 1) {
    risco = "critico";
    alertas.push(
      "Risco crítico de jubilamento/desligamento: 1 semestre ou menos até o prazo máximo de integralização. Procure a coordenação para plano de estudos ou dilação.",
    );
  } else if (semRest <= 2) {
    risco = "atencao";
    alertas.push("Atenção ao prazo máximo de integralização: restam apenas 2 semestres.");
  }
  if (trancRest === 0) {
    alertas.push("Limite de trancamentos informado já foi atingido.");
  }

  let conversaoMencao = null;
  if (mencaoConv) {
    if (MENCAO_UNB_MAP[mencaoConv]) {
      const [n10, n100, g4] = MENCAO_UNB_MAP[mencaoConv];
      conversaoMencao = { origem: mencaoConv, nota_10: n10, nota_100: n100, gpa_4: g4 };
    } else if (CONCEITO_AF_MAP[mencaoConv]) {
      const [n10, n100, g4] = CONCEITO_AF_MAP[mencaoConv];
      conversaoMencao = { origem: mencaoConv, nota_10: n10, nota_100: n100, gpa_4: g4 };
    } else {
      alertas.push(
        `Menção/conceito '${mencaoConv}' não reconhecido (use SS/MS/MM/MI/II/SR ou A/B/C/D/F).`,
      );
    }
  }

  return {
    escala,
    cr_atual: q2(crAtual),
    cr_escala_10: cr10,
    cr_escala_100: cr100,
    gpa_4_equivalente: gpa4,
    cr_meta: crMeta !== null ? q2(crMeta) : null,
    nota_media_necessaria_proximos: notaNec,
    meta_viavel: metaViavel,
    semestres_restantes: semRest,
    trancamentos_restantes: trancRest,
    risco_jubilamento: risco,
    conversao_mencao: conversaoMencao,
    alertas,
    citacoes_legais: [
      {
        norma: "LDB (Lei nº 9.394/1996)",
        dispositivo: "arts. 47 e 53 (autonomia didático-científica e integralização)",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/leis/l9394.htm",
      },
    ],
    aviso_legal: AVISO_LEGAL_ACESSO,
  };
}
