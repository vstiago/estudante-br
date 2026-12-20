/**
 * Bolsas de Pós-Graduação (Port. CAPES 133/2023), Lei 14.925/2024 e Catálogo Sucupira.
 * Paridade 100% com src/estudante_br/pos_graduacao/.
 */

import { AVISO_LEGAL_CATALOGOS, AVISO_LEGAL_TRABALHO } from "./money.js";

function addDaysIso(isoDate, days) {
  if (!isoDate || !/^\d{4}-\d{2}-\d{2}$/.test(String(isoDate).trim())) return null;
  const [y, m, d] = String(isoDate)
    .trim()
    .split("-")
    .map((n) => Number(n));
  const dt = new Date(Date.UTC(y, m - 1, d));
  dt.setUTCDate(dt.getUTCDate() + Number(days));
  return dt.toISOString().slice(0, 10);
}

function cmpStr(a, b) {
  return a === b ? 0 : a < b ? -1 : 1;
}

export function avaliarPosGraduacaoBolsas(entrada, params) {
  const nivel = String(entrada.nivel || "mestrado");
  const orgao_fomento = String(entrada.orgao_fomento || "capes_ds");
  const atividade = String(entrada.atividade_remunerada || "nenhuma");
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
  const valor = valorMap[nivel] ?? valorMap.mestrado;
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

  const protocolo = parental
    ? "Solicito a prorrogação mínima de 180 dias no prazo de conclusão/defesa e na vigência da bolsa de pesquisa, com fundamento na Lei nº 14.925/2024."
    : "Solicito o registro formal da anuência do orientador e da coordenação do PPG para acúmulo de bolsa com atividade remunerada, nos termos da Portaria CAPES nº 133/2023.";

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
  const areaF = entrada.area_busca ? String(entrada.area_busca).trim().toLowerCase() : "";
  const termoF = entrada.termo_busca ? String(entrada.termo_busca).trim().toLowerCase() : "";
  const modF = String(entrada.modalidade || "todas");
  const concMin = Math.max(3, Math.min(7, Number(entrada.conceito_minimo ?? 3)));

  const encontrados = (sucupiraPpgs?.ppgs || [])
    .filter((p) => {
      if (Number(p.conceito_capes) < concMin) return false;
      if (ufF && String(p.uf).toUpperCase() !== ufF) return false;
      if (modF !== "todas" && !p.modalidades.includes(modF)) return false;
      if (
        areaF &&
        !String(p.grande_area).toLowerCase().includes(areaF) &&
        !String(p.area_avaliacao).toLowerCase().includes(areaF)
      ) {
        return false;
      }
      if (
        termoF &&
        !String(p.nome_ppg).toLowerCase().includes(termoF) &&
        !String(p.ies_sigla).toLowerCase().includes(termoF) &&
        !String(p.municipio).toLowerCase().includes(termoF)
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
      return cmpStr(a.uf, b.uf) || cmpStr(a.ies_sigla, b.ies_sigla) || cmpStr(a.nome_ppg, b.nome_ppg);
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
