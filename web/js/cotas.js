/**
 * Classificador determinístico da Nova Lei de Cotas (Lei nº 14.723/2023) e checklist de matrícula.
 * Paridade 100% com src/estudante_br/sisu/cotas.py.
 */

import { AVISO_LEGAL_ACESSO, divRoundHalfUp, formatBRL, tetoEmSM } from "./money.js";

export function classificarCotasSisu(entrada, params, cotasChecklists) {
  const escolaPublicaIntegral = Boolean(entrada.escola_publica_integral);
  const escolaCampo = Boolean(entrada.escola_comunitaria_campo_conveniada);
  const enccejaEnem = Boolean(entrada.certificacao_encceja_enem);
  const idade = entrada.idade !== null && entrada.idade !== undefined && entrada.idade !== ""
    ? Number(entrada.idade)
    : null;
  const cursouPrivada = Boolean(entrada.cursou_escola_privada);
  const rendaFamiliar = Number(entrada.renda_familiar_bruta_mensal || 0);
  const pessoasFamilia = Math.max(1, Number(entrada.pessoas_familia || 1));
  const autodeclaradoPpi = entrada.autodeclarado_ppi || "nenhum";
  const quilombola = Boolean(entrada.quilombola);
  const pcd = Boolean(entrada.pcd);
  const republica = Boolean(entrada.mora_em_republica_ou_pensao);
  const cadunico = Boolean(entrada.possui_cadunico_atualizado);
  const competencia = params.meta.competencia;

  const rendaPerCapita = divRoundHalfUp(rendaFamiliar, pessoasFamilia, 2);
  const tetoBaixaRenda = tetoEmSM(params, params.cotas.teto_baixa_renda_sm);
  const atendeBaixaRenda = rendaPerCapita <= tetoBaixaRenda;

  const alertas = [];
  if (params.meta.provisional && params.meta.nota_provisoria) {
    alertas.push(`Parâmetros provisórios (${competencia}): ${params.meta.nota_provisoria}`);
  }

  const idadeCertificacaoOk =
    idade === null || idade >= Number(params.cotas.idade_minima_certificacao_enem_encceja);
  if (enccejaEnem && !idadeCertificacaoOk) {
    alertas.push(
      "Certificação via ENCCEJA/ENEM exige idade mínima de 18 anos completos na data do " +
        "exame (Portaria MEC nº 704/2025, art. 5º, § 1º-A e LDB art. 38, II).",
    );
  }

  const atendeCriterioEscola =
    !cursouPrivada &&
    (escolaPublicaIntegral || escolaCampo || (enccejaEnem && idadeCertificacaoOk));

  if (cursouPrivada && (escolaPublicaIntegral || escolaCampo || enccejaEnem)) {
    alertas.push(
      "Qualquer período cursado em escola privada (mesmo com bolsa de 100%) impede o uso " +
        "das cotas federais da Lei nº 12.711/2012. Atenção: no ProUni e no PNAES a regra de " +
        "bolsista integral em privada é diferente.",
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
      "Com base nos dados declarados, a concorrência ocorre em Ampla Concorrência (AC), " +
      "pois não foi preenchido o requisito de integralidade em escola pública/comunitária do " +
      "campo conveniada sem passagem por rede privada.";
  } else {
    ordemRemanejamento = [...(cotasChecklists.remanejamento[modalidadeMaisEspecifica] || [])];
    explicacaoCascata =
      "Pela Nova Lei de Cotas (Lei nº 14.723/2023) e art. 20 da Portaria Normativa MEC nº " +
      "21/2012, todos os candidatos concorrem PRIMEIRO na Ampla Concorrência (AC). Somente " +
      "se não alcançarem nota para AC disputam, em cascata, as reservas independentes de " +
      "renda (LI_*) e de baixa renda <= 1 SM (LB_*) até sua cota mais específica " +
      `(${modalidadeMaisEspecifica}), na ordem: ${modalidadesEmCascata.join(" -> ")}.`;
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
    addGrupo("escolaridade");
    if (escolaCampo) addGrupo("escolaridade_campo");
    if (enccejaEnem) addGrupo("escolaridade_encceja");

    if (atendeBaixaRenda) {
      if (cadunico) {
        addGrupo("renda_cadunico");
      } else {
        addGrupo("renda_geral");
        alertas.push(
          "Para as cotas LB_* (<= 1 SM), manter o CadÚnico atualizado no CRAS agiliza a " +
            "comprovação socioeconômica em muitas IFES (verifique se o edital exige holerites ou " +
            "extratos complementares).",
        );
      }
      if (republica) addGrupo("renda_republica");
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
      dispositivo: "arts. 1º a 5º",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14723.htm",
      resumo:
        "Define as 9 modalidades federais (AC, LI_*, LB_*), teto de 1 SM per capita para baixa " +
        "renda, inclusão de quilombolas e escolas comunitárias do campo conveniadas, e concorrência prévia em AC.",
    },
    {
      norma: "Decreto nº 11.781/2023",
      dispositivo: "arts. 1º e 2º (altera Decreto nº 7.824/2012)",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/decreto/d11781.htm",
      resumo: "Regulamenta a metodologia de reserva de vagas e apuração de renda per capita.",
    },
    {
      norma: "Portaria Normativa MEC nº 21/2012 (redação Portaria MEC nº 704/2025)",
      dispositivo: "arts. 15, 20, 20-A e Anexo",
      url_oficial: "https://mecnormas.mec.gov.br/pesquisa/detalhar/7067",
      resumo:
        "Define a ordem de classificação em cascata no SISU, certificação ENEM/ENCCEJA (18+) e a matriz 8x7 de remanejamento.",
    },
    {
      norma: `Parâmetro de Salário Mínimo (${competencia})`,
      dispositivo: params.meta.base_legal_sm,
      url_oficial: null,
      resumo: `Teto de 1 salário mínimo per capita vigente: ${formatBRL(tetoBaixaRenda)} (renda declarada: ${formatBRL(rendaPerCapita)}).`,
    },
  ];

  return {
    competencia,
    parametros_provisorios: Boolean(params.meta.provisional),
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
    aviso_legal: AVISO_LEGAL_ACESSO,
  };
}
