/**
 * Calculadora determinística de CR/IRA/CRA, conversão de escalas e risco de jubilamento.
 * Paridade 100% com src/estudante_br/graduacao/cr_ira.py.
 */

import { AVISO_LEGAL, divRoundHalfUp, mulRoundHalfUp, parseBigScaled } from "./money.js";

const VALID_ESCALAS = new Set(["nota_10", "nota_100", "mencao_unb", "conceito_af"]);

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
  if (!VALID_ESCALAS.has(escala)) {
    throw new Error(`Escala inválida: '${escala}'.`);
  }
  const crAtual = Number(entrada.cr_atual ?? 0);
  if (!Number.isFinite(crAtual) || crAtual < 0 || crAtual > 100) {
    throw new Error("cr_atual deve ser um número válido entre 0 e 100.");
  }
  const credConc = Number(entrada.creditos_concluidos ?? 0);
  const credRest = Number(entrada.creditos_restantes_proximos ?? 20);
  if (!Number.isInteger(credConc) || credConc < 0) {
    throw new Error("creditos_concluidos deve ser um inteiro >= 0.");
  }
  if (!Number.isInteger(credRest) || credRest < 0) {
    throw new Error("creditos_restantes_proximos deve ser um inteiro >= 0.");
  }
  const crMetaRaw = entrada.cr_meta;
  const crMeta =
    crMetaRaw === null || crMetaRaw === undefined || String(crMetaRaw).trim() === ""
      ? null
      : Number(crMetaRaw);
  if (crMeta !== null && (!Number.isFinite(crMeta) || crMeta < 0)) {
    throw new Error("cr_meta deve ser um número >= 0.");
  }
  const semCursados = Number(entrada.semestres_cursados ?? 1);
  const prazoMax = Number(entrada.prazo_maximo_semestres ?? 14);
  const trancUsados = Number(entrada.trancamentos_usados ?? 0);
  const limTranc = Number(entrada.limite_trancamentos ?? 4);
  if (!Number.isInteger(semCursados) || semCursados < 0) {
    throw new Error("semestres_cursados deve ser um inteiro >= 0.");
  }
  if (!Number.isInteger(prazoMax) || prazoMax < 1) {
    throw new Error("prazo_maximo_semestres deve ser um inteiro >= 1.");
  }
  if (!Number.isInteger(trancUsados) || trancUsados < 0) {
    throw new Error("trancamentos_usados deve ser um inteiro >= 0.");
  }
  if (!Number.isInteger(limTranc) || limTranc < 0) {
    throw new Error("limite_trancamentos deve ser um inteiro >= 0.");
  }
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
      const totalCredBig = BigInt(credConc + credRest);
      const pontosAtuaisBig = parseBigScaled(crAtual, 8) * BigInt(credConc);
      const pontosAlvoBig = parseBigScaled(crMeta, 8) * totalCredBig;
      const faltaBig = pontosAlvoBig - pontosAtuaisBig;
      if (faltaBig <= 0n) {
        notaNec = 0;
        metaViavel = true;
        alertas.push("Meta já garantida mesmo com nota mínima nos próximos créditos.");
      } else {
        const den = BigInt(credRest) * 10n ** 6n;
        let q = faltaBig / den;
        if ((faltaBig % den) * 2n >= den) q += 1n;
        notaNec = Number(q) / 100;
        metaViavel = notaNec <= maxEscala;
        if (!metaViavel) {
          alertas.push(
            `Meta inatingível nos próximos ${credRest} crédito(s): exigiria média ${notaNec.toFixed(2)}, acima do teto ${maxEscala}.`,
          );
        } else {
          alertas.push(
            `Para atingir ${q2(crMeta).toFixed(2)}, mantenha média mínima de ${notaNec.toFixed(2)} nos próximos ${credRest} crédito(s).`,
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
    aviso_legal: AVISO_LEGAL,
  };
}
