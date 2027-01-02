// @ts-check
/**
 * Simulador determinístico completo do ProUni (Leis 11.096/2005 e 14.350/2022 e Dec. 12.917/2026).
 * Paridade 100% com src/estudante_br/acesso/prouni.py.
 */

import {
  AVISO_LEGAL_ACESSO,
  divRoundHalfUp,
  formatBRL,
  tetoEmSM,
} from "./money.js";

/**
 * Ordem legal das 6 faixas de prioridade (Lei nº 14.350/2022 / Edital MEC/SESu nº 2/2026,
 * item 3.3.1), preservando compatibilidade retroativa com os valores legados.
 * @type {Readonly<Record<string, readonly [number, string]>>}
 */
const PRIORIDADE_MAP = {
  professor_rede_publica: [
    1,
    "Professor da rede pública em exercício (licenciatura/pedagogia — dispensa renda e diploma)",
  ],
  escola_publica_integral: [
    2,
    "Ensino médio completo em escola pública (2ª faixa — 1ª prioridade entre estudantes)",
  ],
  publica_e_privada_integral: [
    3,
    "Ensino médio em escola pública e privada como bolsista integral (3ª faixa — Lei nº 14.350/2022)",
  ],
  publica_e_privada_parcial_ou_sem_bolsa: [
    4,
    "Ensino médio em escola pública e privada como bolsista parcial ou sem bolsa (4ª faixa — Lei nº 14.350/2022)",
  ],
  bolsista_integral_privada: [
    5,
    "Ensino médio completo em escola privada com bolsa integral (5ª faixa — Lei nº 14.350/2022)",
  ],
  bolsista_parcial_privada: [
    6,
    "Ensino médio completo em escola privada com bolsa parcial (6ª faixa — Lei nº 14.350/2022)",
  ],
  privada_sem_bolsa: [
    6,
    "Ensino médio completo em escola privada sem bolsa (6ª faixa — Lei nº 14.350/2022)",
  ],
  pcd: [
    6,
    "Pessoa com deficiência (PcD) — elegível independente de escola pública (padrão legado na 6ª faixa; informe o histórico escolar se cursou rede pública/bolsa)",
  ],
};

/**
 * Avalia elegibilidade, prioridade legal (6 faixas) e cotas em cascata do ProUni.
 * @param {Record<string, any>} entrada
 * @param {import("./money.js").SalarioMinimoParams & Record<string, any>} params
 */
export function simularProuniElegibilidade(entrada, params) {
  const competencia = params.meta.competencia;
  const prouni = params.prouni;
  const rendaNum = Number(entrada.renda_familiar_bruta_mensal ?? 0);
  if (!Number.isFinite(rendaNum) || rendaNum < 0) {
    throw new Error("Renda familiar bruta mensal deve ser um número >= 0.");
  }
  const rendaFamiliar = String(entrada.renda_familiar_bruta_mensal ?? "0");
  const pessoasFamilia = Number(entrada.pessoas_familia ?? 1);
  if (!Number.isInteger(pessoasFamilia) || pessoasFamilia < 1 || pessoasFamilia > 50) {
    throw new Error("Pessoas na família deve ser um inteiro entre 1 e 50.");
  }
  const notaMediaEnem = Number(entrada.nota_media_enem ?? 0);
  if (!Number.isFinite(notaMediaEnem) || notaMediaEnem < 0 || notaMediaEnem > 1000) {
    throw new Error("Média simples do ENEM deve estar entre 0 e 1000.");
  }
  const notaRedacao = Number(entrada.nota_redacao_enem ?? 0);
  if (!Number.isFinite(notaRedacao) || notaRedacao < 0 || notaRedacao > 1000) {
    throw new Error("Nota da redação do ENEM deve estar entre 0 e 1000.");
  }
  const perfilEscolar = String(entrada.perfil_escolar || "escola_publica_integral");
  if (!Object.prototype.hasOwnProperty.call(PRIORIDADE_MAP, perfilEscolar)) {
    throw new Error(`Perfil escolar inválido para o ProUni: '${perfilEscolar}'.`);
  }
  const possuiDiploma = Boolean(entrada.possui_diploma_superior);
  const cursoLic = Boolean(entrada.curso_licenciatura_ou_pedagogia);
  const ppi = Boolean(entrada.ppi);
  const pcd = Boolean(entrada.pcd);
  const ufUp = String(entrada.uf ?? "SP").trim().toUpperCase();
  if (ufUp.length !== 2) {
    throw new Error("UF da instituição deve conter exatamente 2 letras.");
  }

  const rendaPerCapita = divRoundHalfUp(rendaFamiliar, pessoasFamilia, 2);
  const tetoIntegral = tetoEmSM(params, prouni.teto_integral_sm);
  const tetoParcial = tetoEmSM(params, prouni.teto_parcial_sm);
  const notaMin = Number(prouni.nota_minima_enem_media);

  const motivos = [];
  const alertas = [];

  const isProfLic = perfilEscolar === "professor_rede_publica" && cursoLic;

  if (notaMediaEnem < notaMin) {
    motivos.push(
      `Média simples do ENEM (${notaMediaEnem}) inferior ao mínimo de ${notaMin}.`,
    );
  }
  if (notaRedacao <= 0) {
    motivos.push("Nota da redação do ENEM zerada (exige-se redação > 0).");
  }
  if (perfilEscolar === "professor_rede_publica" && !cursoLic) {
    motivos.push(
      "A exceção para professor da rede pública exige curso de licenciatura, normal superior ou pedagogia (Lei nº 11.096/2005, art. 2º, § 3º).",
    );
  }
  if (possuiDiploma && !isProfLic) {
    motivos.push(
      "Quem já possui diploma de ensino superior não é elegível ao ProUni, salvo professor efetivo da rede pública concorrendo a licenciatura/pedagogia.",
    );
  }

  let modalidade = "inelegivel";
  if (isProfLic) {
    modalidade = "integral_100";
    alertas.push(
      "Professor efetivo da rede pública em exercício tem dispensa do limite de renda para bolsas de licenciatura/pedagogia.",
    );
  } else if (rendaPerCapita <= tetoIntegral) {
    modalidade = "integral_100";
  } else if (rendaPerCapita <= tetoParcial) {
    modalidade = "parcial_50";
  } else {
    motivos.push(
      `Renda familiar bruta per capita (${formatBRL(rendaPerCapita)}) acima do teto de bolsa parcial (${formatBRL(tetoParcial)} — ${prouni.teto_parcial_sm} SM).`,
    );
  }

  if (motivos.length > 0) {
    modalidade = "inelegivel";
  }

  const elegivel = modalidade !== "inelegivel";
  /** @type {number | null} */
  let prioridadeLegal = null;
  let descricaoPrioridade = "Não elegível pelas regras informadas.";
  if (elegivel) {
    [prioridadeLegal, descricaoPrioridade] = PRIORIDADE_MAP[perfilEscolar];
  }

  const elegivelCotaPpi = elegivel && ppi;
  const elegivelCotaPcd = elegivel && (pcd || perfilEscolar === "pcd");
  const podeCombinarFies50 = elegivel && modalidade === "parcial_50";

  if (podeCombinarFies50) {
    alertas.push(
      "Bolsa parcial (50%) do ProUni pode ser combinada com financiamento FIES dos 50% restantes no mesmo curso e instituição.",
    );
  }
  if (elegivelCotaPpi || elegivelCotaPcd) {
    alertas.push(
      `Percentual de cotas PPI/PcD no ProUni é proporcional à população da UF (${ufUp}) segundo o último censo do IBGE. Pelo Decreto nº 12.917/2026 (vigente a partir de 2026/2, revogando a fila exclusiva de 2022-2026/1), cotistas disputam primeiro a Ampla Concorrência e, se não alcançarem nota, concorrem automaticamente às bolsas reservadas.`,
    );
  }
  const notaMinPdm = Number(params.pe_de_meia_licenciaturas?.nota_minima_enem_media_simples ?? 650);
  if (elegivel && notaMediaEnem >= notaMinPdm && cursoLic) {
    alertas.push(
      `Com média ≥ ${notaMinPdm} em licenciatura, avalie também o programa Pé-de-Meia Licenciaturas.`,
    );
  }
  if (params.meta.provisional && params.meta.nota_provisoria) {
    alertas.push(params.meta.nota_provisoria);
  }
  if (String(competencia).startsWith("2027")) {
    alertas.push(
      "ProUni 2027/1: o edital de seleção de candidatos ainda não foi publicado (publicado apenas o Edital MEC/SESu nº 88/2026 de adesão das IES). As regras de cascata (Decreto nº 12.917/2026) e as 6 faixas de prioridade (Lei nº 14.350/2022) permanecem como referência até a publicação do edital. Acompanhe o Portal Acesso Único.",
    );
  }

  return {
    competencia,
    parametros_provisorios: Boolean(params.meta.provisional),
    elegivel,
    modalidade_bolsa: modalidade,
    prioridade_legal: prioridadeLegal,
    descricao_prioridade: descricaoPrioridade,
    dispensa_renda_professor: isProfLic,
    elegivel_cota_ppi: elegivelCotaPpi,
    elegivel_cota_pcd: elegivelCotaPcd,
    renda_per_capita: rendaPerCapita,
    teto_integral_valor: tetoIntegral,
    teto_parcial_valor: tetoParcial,
    pode_combinar_fies_50: podeCombinarFies50,
    motivos_inelegibilidade: motivos,
    alertas,
    citacoes_legais: [
      {
        norma: "Lei nº 11.096/2005",
        dispositivo: "arts. 1º e 2º",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2005/lei/l11096.htm",
      },
      {
        norma: "Lei nº 14.350/2022",
        dispositivo: "6 faixas de prioridade escolar, cotas e comprovação",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2022/lei/l14350.htm",
      },
      {
        norma: "Decreto nº 12.917, de 31/03/2026",
        dispositivo: "concorrência em cascata (AC → cotas PPI/PcD a partir de 2026/2)",
        url_oficial: null,
      },
    ],
    passos: [
      {
        ordem: 1,
        canal: "Portal INEP / Edital ProUni",
        acao: `Conferir edição do ENEM aceita: o ProUni utiliza as ${params.prouni.edicoes_enem_aceitas} edições mais recentes (média >= 450 e redação > 0).`,
        documentos_sugeridos: [],
        url_oficial: null,
      },
      {
        ordem: 2,
        canal: "Instituição de Ensino (IES)",
        acao: "Separar comprovação de renda e escolaridade: histórico do ensino médio, comprovantes de renda do grupo familiar e, se aplicável, laudo PcD ou declaração de vínculo docente público.",
        documentos_sugeridos: [
          "Documento de identificação com foto e CPF de todos os membros do grupo familiar",
          "Comprovante de residência atualizado",
          "Histórico escolar do Ensino Médio (ou declaração de bolsista integral/parcial)",
          "Comprovantes de renda do grupo familiar (contracheques, IRPF, extratos ou CadÚnico)",
          "Laudo médico PcD (preferencialmente com CID, se cota PcD) ou declaração de vínculo docente público",
          "Termo de autodeclaração étnico-racial (quando concorrer a cotas PPI)",
        ],
        url_oficial: null,
      },
      {
        ordem: 3,
        canal: "Portal Acesso Único (MEC)",
        acao: "Inscrever-se e acompanhar 1ª e 2ª chamadas, além da manifestação de interesse na Lista de Espera.",
        documentos_sugeridos: [],
        url_oficial: "https://acessounico.mec.gov.br/prouni",
      },
    ],
    aviso_legal: AVISO_LEGAL_ACESSO,
  };
}
