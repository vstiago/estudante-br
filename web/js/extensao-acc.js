/**
 * Controle de Horas Complementares (ACC) e Curricularização da Extensão (10%).
 * Paridade 100% com src/estudante_br/graduacao/extensao_acc.py.
 */

import { AVISO_LEGAL_ACESSO, divRoundHalfUp, mulRoundHalfUp } from "./money.js";

function q2(val) {
  return mulRoundHalfUp(String(val), "1", 2);
}

export function avaliarExtensaoEAcc(entrada) {
  const chTotal = Number(entrada.carga_horaria_total_curso ?? 3000);
  const extReal = q2(Number(entrada.horas_extensao_realizadas ?? 0));
  const metaAcc = q2(Number(entrada.meta_acc_horas ?? 200));
  const grupos = Array.isArray(entrada.grupos_acc) ? entrada.grupos_acc : [];

  const metaExt = mulRoundHalfUp(chTotal, "0.10", 2);
  const extFalt = q2(Math.max(0, metaExt - extReal));
  const pctExt = q2(Math.min(100, divRoundHalfUp(extReal * 100, metaExt, 2)));
  const extOk = extReal >= metaExt;

  const resumos = [];
  let totReal = 0;
  let totAprov = 0;
  let totExc = 0;
  const alertas = [];

  for (const g of grupos) {
    const realQ = q2(Number(g.horas_realizadas ?? 0));
    const tetoQ = q2(Number(g.teto_categoria ?? 0));
    const aprovQ = Math.min(realQ, tetoQ);
    const excQ = q2(Math.max(0, realQ - tetoQ));
    totReal += realQ;
    totAprov += aprovQ;
    totExc += excQ;
    resumos.push({
      categoria: String(g.categoria),
      horas_realizadas: realQ,
      teto_categoria: tetoQ,
      horas_aproveitadas: aprovQ,
      horas_excedentes_descartadas: excQ,
    });
    if (excQ > 0) {
      alertas.push(
        `Categoria '${g.categoria}' excedeu o teto em ${excQ.toFixed(2)}h (horas excedentes não serão aproveitadas).`,
      );
    }
  }

  const totRealQ = q2(totReal);
  const totAprovQ = q2(totAprov);
  const totExcQ = q2(totExc);
  const accFalt = q2(Math.max(0, metaAcc - totAprovQ));
  const accOk = totAprovQ >= metaAcc;

  if (!extOk) {
    alertas.push(
      `Faltam ${extFalt.toFixed(2)}h para cumprir o mínimo obrigatório de 10% de extensão (${metaExt.toFixed(2)}h).`,
    );
  }
  if (!accOk) {
    alertas.push(
      `Faltam ${accFalt.toFixed(2)}h aproveitáveis de ACC para atingir ${metaAcc.toFixed(2)}h.`,
    );
  }
  if (extOk && accOk) {
    alertas.push("Requisitos de extensão (10%) e horas complementares integralmente cumpridos.");
  }

  return {
    carga_horaria_total_curso: q2(chTotal),
    meta_extensao_10pct: metaExt,
    horas_extensao_realizadas: extReal,
    horas_extensao_faltantes: extFalt,
    percentual_extensao_concluido: pctExt,
    extensao_cumprida: extOk,
    meta_acc_horas: metaAcc,
    total_acc_realizadas: totRealQ,
    total_acc_aproveitadas: totAprovQ,
    total_acc_excedentes: totExcQ,
    horas_acc_faltantes: accFalt,
    acc_cumprida: accOk,
    grupos_resumo: resumos,
    alertas,
    citacoes_legais: [
      {
        norma: "Resolução CNE/CES nº 7/2018",
        dispositivo: "art. 4º (mínimo de 10% da carga horária em atividades de extensão)",
        url_oficial:
          "https://portal.mec.gov.br/index.php?option=com_docman&view=download&alias=104251-rces007-18&category_slug=dezembro-2018-pdf&Itemid=30192",
      },
    ],
    aviso_legal: AVISO_LEGAL_ACESSO,
  };
}
