/**
 * Escudo de direitos no Ensino Superior Privado (Leis 9.870/1999, 9.536/1997 e Port. 1.095).
 * Paridade 100% com src/estudante_br/graduacao/ies_privada.py.
 */

import { AVISO_LEGAL } from "./money.js";

const VALID_SITUACOES = new Set([
  "retencao_documentos_inadimplencia",
  "taxa_emissao_diploma",
  "transferencia_ex_officio",
  "reajuste_mensalidade",
  "cancelamento_matricula",
]);

export function auditarDireitosIesPrivada(entrada) {
  const situacao = String(entrada.situacao || "retencao_documentos_inadimplencia");
  if (!VALID_SITUACOES.has(situacao)) {
    throw new Error(`Situação inválida: '${situacao}'.`);
  }
  const servidor = Boolean(entrada.servidor_publico_ou_militar);
  const origem = String(entrada.ies_origem_tipo || "privada");
  const destino = String(entrada.ies_destino_tipo || "privada");
  const valorCobradoRaw = entrada.valor_cobrado;
  const valorCobrado =
    valorCobradoRaw === null ||
    valorCobradoRaw === undefined ||
    String(valorCobradoRaw).trim() === ""
      ? null
      : Number(valorCobradoRaw);
  const pctRetidoRaw = entrada.percentual_retido;
  const pctRetido =
    pctRetidoRaw === null || pctRetidoRaw === undefined || String(pctRetidoRaw).trim() === ""
      ? null
      : Number(pctRetidoRaw);

  let irregular = false;
  let fundamentacao = "";
  let protocolo = "";
  const alertas = [];
  const citacoes = [];

  if (situacao === "retencao_documentos_inadimplencia") {
    irregular = true;
    fundamentacao =
      "A Lei nº 9.870/1999 (art. 6º) proíbe retenção de documentos escolares, histórico, diploma, suspensão de provas ou impedimento de colação de grau por inadimplência.";
    protocolo =
      "Solicito a imediata liberação da documentação acadêmica/realização das avaliações, nos termos do art. 6º da Lei nº 9.870/1999, que veda penalidades pedagógicas e retenção de documentos por inadimplência.";
    citacoes.push({
      norma: "Lei nº 9.870/1999",
      dispositivo: "art. 6º",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/leis/l9870.htm",
    });
  } else if (situacao === "taxa_emissao_diploma") {
    irregular = valorCobrado === null || valorCobrado > 0;
    fundamentacao =
      "A Portaria Normativa MEC nº 1.095/2018 (art. 18, § 2º) proíbe cobrança de taxa para expedição e registro da 1ª via do diploma em modelo padrão.";
    protocolo =
      "Requeiro a emissão e o registro gratuitos da 1ª via do diploma em modelo padrão, conforme previsto na Portaria Normativa MEC nº 1.095/2018 (prazo máximo de 60 dias para expedição após colação de grau).";
    if (!irregular) {
      alertas.push("Sem valor cobrado informado acima de zero; confira prazos legais.");
    }
    citacoes.push({
      norma: "Portaria Normativa MEC nº 1.095/2018",
      dispositivo: "arts. 18 e 19",
      url_oficial: "https://www.gov.br/mec/pt-br",
    });
  } else if (situacao === "transferencia_ex_officio") {
    const congenere = origem === destino;
    if (!servidor) {
      irregular = false;
      fundamentacao =
        "A transferência ex officio (Lei nº 9.536/1997) aplica-se apenas a servidor público federal civil ou militar (ou dependente) removido de ofício no interesse da Administração.";
      alertas.push("Requisito subjetivo de servidor público/militar não assinalado.");
    } else if (!congenere) {
      irregular = false;
      fundamentacao =
        "Pelo entendimento do STF na ADI 3324, exige-se congeneridade entre as instituições (pública → pública ou privada → privada), salvo inexistência de instituição congênere na localidade de destino.";
      alertas.push(
        "Origem e destino têm naturezas distintas; verifique se há IES congênere com curso equivalente na cidade de destino.",
      );
    } else {
      irregular = true;
      fundamentacao =
        "Atendidos os requisitos de remoção ex officio e congeneridade, a IES é obrigada a aceitar a matrícula em qualquer época do ano e independentemente de vaga (Lei nº 9.536/1997 e STF ADI 3324).";
    }
    protocolo =
      "Com base na Lei nº 9.536/1997 e no entendimento do STF (ADI 3324), solicito a efetivação de transferência ex officio mediante comprovação da remoção de ofício e da congeneridade institucional.";
    citacoes.push({
      norma: "Lei nº 9.536/1997",
      dispositivo: "art. 1º (c/c STF ADI 3324)",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/leis/l9536.htm",
    });
  } else if (situacao === "reajuste_mensalidade") {
    irregular = true;
    fundamentacao =
      "A Lei nº 9.870/1999 (art. 1º) exige reajuste anual (vedados aumentos semestrais) justificado por planilha de variação de custos de pessoal e custeio.";
    protocolo =
      "Nos termos do art. 1º da Lei nº 9.870/1999, solicito a apresentação da planilha de custos que fundamenta o reajuste da anuidade/semestralidade vigente.";
    citacoes.push({
      norma: "Lei nº 9.870/1999",
      dispositivo: "art. 1º",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/leis/l9870.htm",
    });
  } else {
    if (pctRetido !== null && (!Number.isFinite(pctRetido) || pctRetido < 0 || pctRetido > 100)) {
      throw new Error("Percentual retido deve estar entre 0 e 100.");
    }
    irregular = pctRetido !== null && pctRetido > 10;
    fundamentacao =
      "Retenção superior a 10% sobre valores pagos antes do início das aulas é amplamente considerada abusiva pela jurisprudência e pelo CDC (art. 51).";
    protocolo =
      "Solicito o cancelamento de matrícula e a devolução proporcional dos valores pagos, afastando retenção abusiva superior ao limite razoável de custos administrativos (CDC, art. 51, IV).";
    if (pctRetido === null) {
      alertas.push("Informe o percentual retido (%) para verificar se ultrapassa a referência de 10%.");
    } else if (!irregular) {
      alertas.push(`Percentual retido (${pctRetido}%) dentro da referência de até 10%.`);
    }
    citacoes.push({
      norma: "CDC (Lei nº 8.078/1990)",
      dispositivo: "art. 51, IV e V",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/leis/l8078compilado.htm",
    });
  }

  return {
    situacao,
    irregularidade_detectada: irregular,
    fundamentacao,
    texto_protocolo_sugerido: protocolo,
    alertas,
    citacoes_legais: citacoes,
    aviso_legal: AVISO_LEGAL,
  };
}
