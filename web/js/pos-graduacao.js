/**
 * Bolsas de Pós-Graduação (Port. CAPES 133/2023), Lei 14.925/2024 e Catálogo Sucupira.
 * Paridade 100% com src/estudante_br/pos_graduacao/.
 */

import { AVISO_LEGAL_CATALOGOS, AVISO_LEGAL_TRABALHO, foldText } from "./money.js";

const VALID_NIVEIS = new Set(["ic", "mestrado", "doutorado", "pos_doc"]);
const VALID_ORGAOS = new Set(["capes_ds", "capes_proex", "capes_prosup", "cnpq", "fap_estadual"]);
const VALID_ATIVIDADES = new Set([
  "nenhuma",
  "clt_ou_servidor",
  "autonomo_mei",
  "docencia_ou_pesquisa",
  "outra_bolsa_publica",
]);
const VALID_MODALIDADES_PPG = new Set([
  "todas",
  "mestrado_academico",
  "mestrado_profissional",
  "doutorado_academico",
  "doutorado_profissional",
]);

function addDaysIso(isoDate, days) {
  if (isoDate === null || isoDate === undefined || String(isoDate).trim() === "") return null;
  const s = String(isoDate).trim();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(s)) {
    throw new Error(`Data inválida '${s}'. Use o formato AAAA-MM-DD.`);
  }
  const [y, m, d] = s.split("-").map((n) => Number(n));
  const dt = new Date(Date.UTC(y, m - 1, d));
  if (dt.getUTCFullYear() !== y || dt.getUTCMonth() !== m - 1 || dt.getUTCDate() !== d) {
    throw new Error(`Data inexistente no calendário: '${s}'.`);
  }
  dt.setUTCDate(dt.getUTCDate() + Number(days));
  return dt.toISOString().slice(0, 10);
}

function cmpStr(a, b) {
  return a === b ? 0 : a < b ? -1 : 1;
}

export function avaliarPosGraduacaoBolsas(entrada, params) {
  const nivel = String(entrada.nivel || "mestrado");
  if (!VALID_NIVEIS.has(nivel)) {
    throw new Error(`Nível de bolsa inválido: '${nivel}'.`);
  }
  const orgao_fomento = String(entrada.orgao_fomento || "capes_ds");
  if (!VALID_ORGAOS.has(orgao_fomento)) {
    throw new Error(`Órgão de fomento inválido: '${orgao_fomento}'.`);
  }
  const atividade = String(entrada.atividade_remunerada || "nenhuma");
  if (!VALID_ATIVIDADES.has(atividade)) {
    throw new Error(`Atividade remunerada inválida: '${atividade}'.`);
  }
  const anuencia =
    entrada.anuencia_orientador_ppg === undefined ? true : Boolean(entrada.anuencia_orientador_ppg);
  const parental = Boolean(entrada.maternidade_paternidade_adocao);
  const bolsas = params.bolsas;

  const valorMap = {
    ic: Number(bolsas.pibic_mensal),
    mestrado: Number(bolsas.capes_mestrado_mensal),
    doutorado: Number(bolsas.capes_doutorado_mensal),
    pos_doc: Number(bolsas.capes_posdoc_mensal),
  };
  const valor = valorMap[nivel];
  const alertas = [];

  let acumuloOk = true;
  let just = "";
  if (atividade === "nenhuma") {
    acumuloOk = true;
    just = "Sem atividade remunerada paralela: bolsa mantida integralmente conforme edital.";
  } else if (atividade === "outra_bolsa_publica") {
    acumuloOk = false;
    just =
      "Vedado o acúmulo de bolsa CAPES/CNPq com outra bolsa de agência pública federal de mesma natureza.";
  } else if (orgao_fomento === "fap_estadual") {
    acumuloOk = anuencia;
    just =
      "Bolsas de FAPs estaduais seguem editais próprios; confirme no termo de outorga se há permissão de acúmulo com atividade remunerada.";
    alertas.push(
      "Algumas fundações estaduais mantêm vedação ou teto específico para vínculo externo.",
    );
  } else if (anuencia) {
    acumuloOk = true;
    just =
      "Permitido pela Portaria CAPES nº 133/2023 e normas vigentes do CNPq, desde que registrada a anuência formal do orientador e da comissão do PPG.";
  } else {
    acumuloOk = false;
    just =
      "Sem anuência formal do orientador e do PPG, o acúmulo com atividade remunerada não atende aos requisitos da Portaria CAPES nº 133/2023.";
  }

  let diasProrrog = 0;
  let novaFimBolsa = null;
  let novaDefesa = null;
  if (parental) {
    diasProrrog = Number(bolsas.prorrogacao_parental_dias ?? 180);
    novaFimBolsa = addDaysIso(entrada.data_fim_bolsa_atual, diasProrrog);
    novaDefesa = addDaysIso(entrada.data_limite_defesa_atual, diasProrrog);
    alertas.push(
      `Lei nº 14.925/2024 garante prorrogação mínima de ${diasProrrog} dias para conclusão e vigência da bolsa em caso de parto, nascimento ou adoção.`,
    );
  }

  let protocolo = "";
  if (parental) {
    protocolo = `Solicito a prorrogação mínima de ${diasProrrog} dias no prazo de conclusão/defesa e na vigência da bolsa de pesquisa, com fundamento na Lei nº 14.925/2024.`;
  } else if (atividade === "nenhuma") {
    protocolo =
      "Solicito a manutenção regular da bolsa de pesquisa e confirmação dos prazos de vigência/defesa junto à secretaria do PPG.";
  } else {
    protocolo =
      "Solicito o registro formal da anuência do orientador e da coordenação do PPG para acúmulo de bolsa com atividade remunerada, nos termos da Portaria CAPES nº 133/2023.";
  }

  if (params.meta?.provisional && params.meta?.nota_provisoria) {
    alertas.push(params.meta.nota_provisoria);
  }

  return {
    competencia: params.meta?.competencia || "2026-12",
    nivel,
    orgao_fomento,
    valor_bolsa_mensal: valor,
    acumulo_permitido: acumuloOk,
    justificativa_acumulo: just,
    prorrogacao_parental_dias: diasProrrog,
    nova_data_fim_bolsa: novaFimBolsa,
    nova_data_limite_defesa: novaDefesa,
    texto_protocolo_sugerido: protocolo,
    alertas,
    citacoes_legais: [
      {
        norma: "Portaria CAPES nº 133/2023",
        dispositivo: "arts. 1º a 4º (acúmulo de bolsas com atividade remunerada)",
        url_oficial: "https://www.gov.br/capes/pt-br",
      },
      {
        norma: "Lei nº 14.925/2024",
        dispositivo: "prorrogação mínima de 180 dias (maternidade, paternidade e adoção)",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2024/lei/l14925.htm",
      },
    ],
    aviso_legal: AVISO_LEGAL_TRABALHO,
  };
}

export function consultarCatalogoSucupira(entrada, sucupiraPpgs) {
  const ufF = entrada.uf ? String(entrada.uf).trim().toUpperCase() : "";
  const areaF = entrada.area_busca ? foldText(entrada.area_busca) : "";
  const termoF = entrada.termo_busca ? foldText(entrada.termo_busca) : "";
  const modF = String(entrada.modalidade || "todas");
  if (!VALID_MODALIDADES_PPG.has(modF)) {
    throw new Error(`Modalidade de PPG inválida: '${modF}'.`);
  }
  const concMin = Number(entrada.conceito_minimo ?? 3);
  if (!Number.isInteger(concMin) || concMin < 3 || concMin > 7) {
    throw new Error("Conceito mínimo CAPES deve ser um inteiro entre 3 e 7.");
  }

  const encontrados = (sucupiraPpgs?.ppgs || [])
    .filter((p) => {
      if (Number(p.conceito_capes) < concMin) return false;
      if (ufF && String(p.uf).toUpperCase() !== ufF) return false;
      if (modF !== "todas" && !p.modalidades.includes(modF)) return false;
      if (
        areaF &&
        !foldText(p.grande_area).includes(areaF) &&
        !foldText(p.area_avaliacao).includes(areaF)
      ) {
        return false;
      }
      if (
        termoF &&
        !foldText(p.nome_ppg).includes(termoF) &&
        !foldText(p.ies_sigla).includes(termoF) &&
        !foldText(p.municipio).includes(termoF)
      ) {
        return false;
      }
      return true;
    })
    .map((p) => ({
      ...p,
      modalidades: [...p.modalidades],
    }))
    .sort((a, b) => {
      if (b.conceito_capes !== a.conceito_capes) return b.conceito_capes - a.conceito_capes;
      return (
        cmpStr(a.uf, b.uf) ||
        cmpStr(a.ies_sigla, b.ies_sigla) ||
        cmpStr(a.nome_ppg, b.nome_ppg) ||
        cmpStr(a.codigo, b.codigo)
      );
    });

  const alertas = [];
  if (encontrados.length === 0) {
    alertas.push("Nenhum PPG encontrado com os filtros atuais. Reduza o conceito ou área.");
  }
  if (sucupiraPpgs?.meta?.nota) {
    alertas.push(sucupiraPpgs.meta.nota);
  }

  return {
    total_encontrados: encontrados.length,
    ppgs: encontrados,
    alertas,
    citacoes_legais: [
      {
        norma: "Plataforma Sucupira / CAPES",
        dispositivo: "Dados abertos — Avaliação Quadrienal de PPGs",
        url_oficial: "https://sucupira.capes.gov.br/",
      },
    ],
    aviso_legal: AVISO_LEGAL_CATALOGOS,
  };
}
