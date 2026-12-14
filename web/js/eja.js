/**
 * Motores determinísticos de EJA, ENCCEJA, Certificação ENEM (Portaria INEP 7/2026) e PROEJA.
 * Paridade 100% com src/estudante_br/eja/certificacao.py.
 */

import {
  AVISO_LEGAL_TECNICO_EJA,
  parseBigScaled,
  quantizeBRL,
} from "./money.js";

const AREAS_ORDEM = ["linguagens", "humanas", "natureza", "matematica"];

const AREA_NOMES_FUNDAMENTAL = {
  linguagens: "Língua Portuguesa, Língua Estrangeira, Artes, Ed. Física e Redação",
  humanas: "História e Geografia",
  natureza: "Ciências Naturais",
  matematica: "Matemática",
};

const AREA_NOMES_MEDIO = {
  linguagens: "Linguagens, Códigos e suas Tecnologias e Redação",
  humanas: "Ciências Humanas e suas Tecnologias",
  natureza: "Ciências da Natureza e suas Tecnologias",
  matematica: "Matemática e suas Tecnologias",
};

function roundScaled8To2(scaled8) {
  const neg = scaled8 < 0n;
  const absVal = neg ? -scaled8 : scaled8;
  const div = 10n ** 6n;
  let q = absVal / div;
  const rem = absVal % div;
  if (rem * 2n >= div) q += 1n;
  const signed = neg ? -q : q;
  return Number(signed) / 100;
}

function faltamPontosExact(minVal, notaVal) {
  if (notaVal === null || notaVal === undefined || notaVal === "") return null;
  const diff = parseBigScaled(minVal) - parseBigScaled(notaVal);
  if (diff <= 0n) return 0;
  return roundScaled8To2(diff);
}

function hasScore(val) {
  return val !== null && val !== undefined && val !== "";
}

function resolverOrientacaoUf(uf, exame, certData) {
  if (!uf) return null;
  const sigla = String(uf).trim().toUpperCase();
  const reg = (certData.ufs || []).find((item) => item.uf === sigla) || null;
  if (reg) {
    const canal =
      exame === "enem_medio" && !reg.secretaria_emite_enem
        ? `${reg.instituto_federal_referencia} / Sistema Digital INEP-IFSP (NÃO solicitar na ${reg.secretaria_estadual})`
        : `${reg.secretaria_estadual} ou ${reg.instituto_federal_referencia}`;
    return {
      uf: reg.uf,
      secretaria_estadual: reg.secretaria_estadual,
      secretaria_emite_enem: Boolean(reg.secretaria_emite_enem),
      secretaria_emite_encceja: Boolean(reg.secretaria_emite_encceja),
      instituto_federal_referencia: reg.instituto_federal_referencia,
      permite_combinar_enem_encceja: Boolean(reg.permite_combinar_enem_encceja),
      canal_recomendado: canal,
      observacao: reg.observacao,
      url_referencia: reg.url_referencia,
    };
  }

  return {
    uf: sigla,
    secretaria_estadual: `Secretaria Estadual de Educação (${sigla})`,
    secretaria_emite_enem: true,
    secretaria_emite_encceja: true,
    instituto_federal_referencia: `Instituto Federal em ${sigla} / Sistema INEP-IFSP`,
    permite_combinar_enem_encceja: false,
    canal_recomendado: `Secretaria Estadual (${sigla}) aderente ao INEP ou Instituto Federal`,
    observacao: certData.geral.observacao_rede_federal,
    url_referencia:
      exame === "enem_medio"
        ? certData.geral.portal_certificacao_enem
        : certData.geral.portal_inep,
  };
}

function crossLinksEja(ejaParams) {
  return [
    {
      projeto: "vstiago/direitos-br",
      ferramenta: "Pé-de-Meia EJA & Isenção ENEM/ENCCEJA",
      descricao:
        `Verifique elegibilidade socioeconômica (CadÚnico <= 0,5 SM) para receber as parcelas do Pé-de-Meia EJA (${ejaParams.pe_de_meia_eja_idade_minima} a ${ejaParams.pe_de_meia_eja_idade_maxima} anos) e isenção de inscrição.`,
      url: "https://github.com/vstiago/direitos-br",
    },
  ];
}

export function avaliarCertificacaoEja(entrada, params, certificadorasEnem) {
  const ejaP = params.eja;
  const exame = entrada.exame || "encceja_medio";
  const idadeProva = Math.trunc(Number(entrada.idade_data_primeira_prova || 18));
  const indicouInscricao =
    entrada.indicou_certificacao_inscricao === undefined
      ? true
      : Boolean(entrada.indicou_certificacao_inscricao);
  const competencia = params.meta.competencia;

  const notasCheck = [
    ["nota_linguagens", entrada.nota_linguagens],
    ["nota_humanas", entrada.nota_humanas],
    ["nota_natureza", entrada.nota_natureza],
    ["nota_matematica", entrada.nota_matematica],
  ];

  if (exame === "encceja_fundamental" || exame === "encceja_medio") {
    const maxAreaScaled = parseBigScaled(ejaP.encceja_nota_maxima_area);
    for (const [nome, nota] of notasCheck) {
      if (hasScore(nota) && parseBigScaled(nota) > maxAreaScaled) {
        throw new Error(
          `${nome} (${nota}) excede o máximo da escala do ENCCEJA (0 a 200 pontos). Se suas notas são de 0 a 1000, selecione exame='enem_medio'.`,
        );
      }
    }
    if (
      hasScore(entrada.nota_redacao) &&
      parseBigScaled(entrada.nota_redacao) > parseBigScaled(ejaP.encceja_nota_maxima_redacao)
    ) {
      throw new Error(
        `nota_redacao (${entrada.nota_redacao}) excede o máximo do ENCCEJA (0 a 10 pontos). No ENEM a escala de redação é 0 a 1000 (exame='enem_medio').`,
      );
    }
  }

  let etapa;
  let idadeMinima;
  let minArea;
  let minRed;
  let nomesMap;
  if (exame === "encceja_fundamental") {
    etapa = "ensino_fundamental";
    idadeMinima = Number(ejaP.encceja_idade_minima_fundamental);
    minArea = Number(ejaP.encceja_nota_minima_area);
    minRed = Number(ejaP.encceja_nota_minima_redacao);
    nomesMap = AREA_NOMES_FUNDAMENTAL;
  } else if (exame === "encceja_medio") {
    etapa = "ensino_medio";
    idadeMinima = Number(ejaP.encceja_idade_minima_medio);
    minArea = Number(ejaP.encceja_nota_minima_area);
    minRed = Number(ejaP.encceja_nota_minima_redacao);
    nomesMap = AREA_NOMES_MEDIO;
  } else {
    etapa = "ensino_medio";
    idadeMinima = Number(ejaP.enem_certificacao_idade_minima);
    minArea = Number(ejaP.enem_certificacao_nota_minima_area);
    minRed = Number(ejaP.enem_certificacao_nota_minima_redacao);
    nomesMap = AREA_NOMES_MEDIO;
  }

  const minAreaScaled = parseBigScaled(minArea);
  const minRedScaled = parseBigScaled(minRed);

  const atendeIdade = idadeProva >= idadeMinima;
  const atendeInscricao = exame !== "enem_medio" ? true : indicouInscricao;
  const eliminadasSet = new Set(entrada.areas_ja_eliminadas || []);

  const notasMap = {
    linguagens: hasScore(entrada.nota_linguagens) ? entrada.nota_linguagens : null,
    humanas: hasScore(entrada.nota_humanas) ? entrada.nota_humanas : null,
    natureza: hasScore(entrada.nota_natureza) ? entrada.nota_natureza : null,
    matematica: hasScore(entrada.nota_matematica) ? entrada.nota_matematica : null,
  };

  const redPresent = hasScore(entrada.nota_redacao);
  const redNota = redPresent ? quantizeBRL(entrada.nota_redacao) : null;
  const redAprovada =
    eliminadasSet.has("linguagens") ||
    (redPresent && parseBigScaled(entrada.nota_redacao) >= minRedScaled);
  const faltamRed = redPresent ? faltamPontosExact(minRed, entrada.nota_redacao) : null;

  const alertas = [];
  if (!atendeIdade) {
    alertas.push(
      `Idade informada (${idadeProva} anos) é inferior ao mínimo exigido de ${idadeMinima} anos completos na data da 1ª prova.`,
    );
  }
  if (exame === "enem_medio" && !atendeInscricao) {
    alertas.push(
      "A Portaria INEP nº 7/2026 exige ter assinalado a intenção de certificação do Ensino Médio no ato da inscrição do ENEM; sem essa opção, as notas não geram certificado.",
    );
  }

  const areasDetalhadas = [];
  for (const area of AREAS_ORDEM) {
    const notaBruta = notasMap[area];
    const notaFmt = notaBruta !== null ? quantizeBRL(notaBruta) : null;
    const faltamArea = faltamPontosExact(minArea, notaBruta);

    if (eliminadasSet.has(area)) {
      areasDetalhadas.push({
        area,
        nome_exibicao: nomesMap[area],
        nota: notaFmt,
        nota_minima_exigida: minArea,
        status: "ja_eliminada_anteriormente",
        faltam_pontos: 0,
        observacao: "Área já eliminada por Declaração Parcial de Proficiência anterior.",
      });
      continue;
    }

    let statusArea;
    let obs;
    if (area === "linguagens") {
      const areaOk = notaBruta !== null && parseBigScaled(notaBruta) >= minAreaScaled;
      const redOk = redPresent && parseBigScaled(entrada.nota_redacao) >= minRedScaled;
      if (areaOk && redOk) {
        statusArea = "aprovada_nesta_edicao";
        obs = "Aprovada nesta edição (Linguagens e Redação atingiram os mínimos juntos).";
      } else {
        statusArea = "pendente";
        if (areaOk && !redOk) {
          obs = `Pontuação objetiva em Linguagens atingida, MAS bloqueada pela Redação (mínimo exigido na mesma edição: ${minRed} pontos).`;
          alertas.push(
            `Regra oficial de Linguagens + Redação: para eliminar Linguagens/Códigos é obrigatório atingir na MESMA edição >= ${minArea} em Linguagens e >= ${minRed} na Redação.`,
          );
        } else if ((!areaOk || notaBruta === null) && redOk) {
          obs = `Redação atingiu o mínimo, MAS a prova objetiva de Linguagens ficou abaixo de ${minArea} (ou não foi informada). Ambas devem passar na mesma edição.`;
          alertas.push(
            `A aprovação apenas na Redação não gera declaração isolada: é obrigatório alcançar >= ${minArea} em Linguagens na mesma edição.`,
          );
        } else {
          obs = `Pendente: exige >= ${minArea} em Linguagens e >= ${minRed} na Redação na mesma edição.`;
        }
      }
    } else if (notaBruta !== null && parseBigScaled(notaBruta) >= minAreaScaled) {
      statusArea = "aprovada_nesta_edicao";
      obs = "Aprovada nesta edição (atingiu ou superou o mínimo da área).";
    } else {
      statusArea = "pendente";
      obs =
        faltamArea !== null
          ? `Faltam ${faltamArea} pontos para o mínimo de ${minArea}.`
          : `Nota não informada; mínimo exigido de ${minArea}.`;
    }

    areasDetalhadas.push({
      area,
      nome_exibicao: nomesMap[area],
      nota: notaFmt,
      nota_minima_exigida: minArea,
      status: statusArea,
      faltam_pontos: faltamArea,
      observacao: obs,
    });
  }

  if (exame === "enem_medio") {
    const vals = Object.values(notasMap).filter((v) => v !== null);
    if (vals.length === 4) {
      const sumScaled = vals.reduce((acc, v) => acc + parseBigScaled(v), 0n);
      const mediaScaled = sumScaled / 4n;
      const todas450 = vals.every((v) => parseBigScaled(v) >= minAreaScaled);
      if (mediaScaled >= minAreaScaled && !todas450) {
        const mediaFmt = roundScaled8To2(mediaScaled);
        alertas.push(
          `Atenção à armadilha da média: a certificação do Ensino Médio pelo ENEM NÃO usa média aritmética (sua média objetiva foi ${mediaFmt}), exigindo >= 450,00 pontos em CADA uma das 4 áreas individualmente e >= 500,00 na redação.`,
        );
      }
    }
  }

  const aprovadasNovas = areasDetalhadas
    .filter((i) => i.status === "aprovada_nesta_edicao")
    .map((i) => i.area);
  const pendentes = areasDetalhadas.filter((i) => i.status === "pendente").map((i) => i.area);
  const totalAprovadas = areasDetalhadas.filter((i) => i.status !== "pendente").length;

  let statusGeral;
  let areasDeclaracaoParcial = [];
  if (!atendeIdade || !atendeInscricao) {
    statusGeral = "inelegivel_requisito";
  } else if (totalAprovadas === 4) {
    statusGeral = "certificado_conclusao";
  } else if (totalAprovadas >= 1) {
    statusGeral = "declaracao_parcial";
    areasDeclaracaoParcial = aprovadasNovas;
  } else {
    statusGeral = "nao_atingiu_minimos";
  }

  const orientacaoUf = resolverOrientacaoUf(entrada.uf, exame, certificadorasEnem);
  if (orientacaoUf) {
    if (exame === "enem_medio" && !orientacaoUf.secretaria_emite_enem) {
      alertas.push(
        `Alerta ${orientacaoUf.uf}: ${orientacaoUf.secretaria_estadual} NÃO emite certificação pelo ENEM. Protocole diretamente via ${orientacaoUf.instituto_federal_referencia} ou plataforma digital INEP-IFSP.`,
      );
    }
    if (orientacaoUf.permite_combinar_enem_encceja) {
      alertas.push(`Norma local (${orientacaoUf.uf}): ${orientacaoUf.observacao}`);
    }
  }

  const habilitaCotas =
    statusGeral === "certificado_conclusao" &&
    atendeIdade &&
    (etapa === "ensino_fundamental" || etapa === "ensino_medio");
  if (statusGeral === "certificado_conclusao") {
    alertas.push(
      "O certificado via ENCCEJA/ENEM (>= 15 anos Fundamental / >= 18 anos Médio) habilita às cotas federais da Lei nº 14.723/2023 desde que você NÃO tenha cursado nenhuma etapa daquele nível em escola privada.",
    );
  }

  const citacoesLegais = [
    {
      norma:
        exame === "enem_medio"
          ? certificadorasEnem.geral.norma_enem
          : certificadorasEnem.geral.norma_encceja,
      dispositivo: "Requisitos de idade, mínimos por área/redação e Declaração Parcial",
      url_oficial:
        exame === "enem_medio"
          ? certificadorasEnem.geral.portal_certificacao_enem
          : certificadorasEnem.geral.portal_inep,
      resumo: `Idade mínima ${idadeMinima} anos; piso de ${minArea} pontos por área e ${minRed} na redação (com vínculo Linguagens + Redação na mesma edição).`,
    },
    {
      norma: "LDB — Lei nº 9.394/1996 e Portaria MEC nº 704/2025",
      dispositivo: "art. 38 e art. 15, § 1º-A",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/leis/l9394.htm",
      resumo:
        "Regulamenta exames supletivos de certificação (15+ Fundamental, 18+ Médio) e habilitação às cotas federais quando não houve passagem por escola privada.",
    },
  ];

  return {
    competencia,
    exame,
    etapa_certificada: etapa,
    idade_minima_exigida: idadeMinima,
    atende_idade: atendeIdade,
    atende_inscricao: atendeInscricao,
    nota_minima_area: minArea,
    nota_minima_redacao: minRed,
    redacao_nota: redNota,
    redacao_aprovada: redAprovada,
    faltam_pontos_redacao: faltamRed,
    status_geral: statusGeral,
    areas_detalhadas: areasDetalhadas,
    areas_para_declaracao_parcial: areasDeclaracaoParcial,
    areas_pendentes: pendentes,
    habilita_cotas_lei_14723: habilitaCotas,
    orientacao_certificadora_uf: orientacaoUf,
    alertas,
    citacoes_legais: citacoesLegais,
    cross_links: crossLinksEja(ejaP),
    aviso_legal: AVISO_LEGAL_TECNICO_EJA,
  };
}

export function orientarRotasEja(entrada, params, certificadorasEnem) {
  const ejaP = params.eja;
  const competencia = params.meta.competencia;
  const idade = Math.trunc(Number(entrada.idade || 18));
  const esc = entrada.escolaridade_atual || "medio_incompleto";
  const desejaTecnico = Boolean(entrada.deseja_curso_tecnico);
  const trabalha = Boolean(entrada.trabalha_ou_sem_tempo_diurno);
  const cadunicoAtivo = Boolean(entrada.cadunico_ativo);

  const rotas = [];
  const alertas = [];
  const idadeMinFund = Number(ejaP.encceja_idade_minima_fundamental);
  const idadeMinMed = Number(ejaP.encceja_idade_minima_medio);

  const podeCertificarDiretoMedio = idade >= idadeMinMed && esc !== "medio_completo";
  const potencialPeDeMeiaEja =
    idade >= Number(ejaP.pe_de_meia_eja_idade_minima) &&
    idade <= Number(ejaP.pe_de_meia_eja_idade_maxima) &&
    (esc === "fundamental_completo" || esc === "medio_incompleto");

  let nivelObjetivo;
  if (esc === "fundamental_incompleto") {
    nivelObjetivo = "Concluir o Ensino Fundamental (e avançar para o Ensino Médio / Técnico)";
    const ok15 = idade >= idadeMinFund;
    const falta15 = Math.max(0, idadeMinFund - idade);
    rotas.push({
      codigo: "eja_fundamental",
      nome: "EJA Ensino Fundamental (Presencial / Semipresencial)",
      elegivel_agora: ok15,
      idade_minima_exigida: idadeMinFund,
      anos_faltantes: falta15,
      prioridade: ok15 ? "recomendada" : "futura",
      resumo: "Matrícula gratuita na rede pública municipal/estadual (noturno ou flexível).",
      base_legal: "LDB (Lei nº 9.394/1996, arts. 37 e 38, I)",
      url_oficial: "https://www.gov.br/mec/pt-br/",
    });
    rotas.push({
      codigo: "encceja_fundamental",
      nome: "ENCCEJA Ensino Fundamental (Certificação por Prova Única)",
      elegivel_agora: ok15,
      idade_minima_exigida: idadeMinFund,
      anos_faltantes: falta15,
      prioridade: ok15 ? "recomendada" : "futura",
      resumo:
        "Exame gratuito anual do INEP: exige >= 100 pontos por área e >= 5,0 na redação (gera declaração parcial nas matérias aprovadas).",
      base_legal: "Edital INEP ENCCEJA & LDB art. 38, I",
      url_oficial: certificadorasEnem.geral.portal_inep,
    });

    if (idade >= idadeMinMed) {
      alertas.push(
        "Atalho legal importante: com 18+ anos completos, você pode prestar diretamente o ENCCEJA Ensino Médio ou a Certificação pelo ENEM (Portaria INEP nº 7/2026), sem precisar concluir o Ensino Fundamental antes.",
      );
      rotas.push({
        codigo: "encceja_medio_direto",
        nome: "ENCCEJA Ensino Médio ou Certificação ENEM (Acesso Direto 18+)",
        elegivel_agora: true,
        idade_minima_exigida: idadeMinMed,
        anos_faltantes: 0,
        prioridade: "recomendada",
        resumo:
          "Permite concluir diretamente o Ensino Médio por exame nacional (ENCCEJA 100/5 ou ENEM 450/500).",
        base_legal: "LDB art. 38, II e Portaria INEP nº 7/2026",
        url_oficial: certificadorasEnem.geral.portal_certificacao_enem,
      });
    } else {
      rotas.push({
        codigo: "fundamental_regular",
        nome: "Ensino Fundamental Regular / Correção de Fluxo",
        elegivel_agora: true,
        idade_minima_exigida: 14,
        anos_faltantes: 0,
        prioridade: "recomendada",
        resumo: "Permanência na rede regular até completar 15 anos para EJA/ENCCEJA.",
        base_legal: "LDB art. 4º",
        url_oficial: "https://www.gov.br/mec/pt-br/",
      });
      if (desejaTecnico) {
        rotas.push({
          codigo: "proeja_fic_fundamental",
          nome: "PROEJA Técnico Integrado (após 18 anos e término do Fundamental)",
          elegivel_agora: false,
          idade_minima_exigida: idadeMinMed,
          anos_faltantes: idadeMinMed - idade,
          prioridade: "futura",
          resumo: "Cursos técnicos integrados para jovens e adultos nos Institutos Federais.",
          base_legal: "Decreto nº 5.840/2006",
          url_oficial: "https://www.gov.br/mec/pt-br/",
        });
      }
    }
  } else if (esc === "fundamental_completo" || esc === "medio_incompleto") {
    nivelObjetivo = "Concluir o Ensino Médio (e opcionalmente formação técnica)";
    const ok18 = idade >= idadeMinMed;
    const falta18 = Math.max(0, idadeMinMed - idade);

    if (desejaTecnico && ok18) {
      rotas.push({
        codigo: "proeja_tecnico_if",
        nome: "PROEJA — Ensino Médio Integrado ao Técnico (Institutos Federais)",
        elegivel_agora: true,
        idade_minima_exigida: idadeMinMed,
        anos_faltantes: 0,
        prioridade: "recomendada",
        resumo:
          "Combina conclusão do Ensino Médio com formação técnica gratuita nos IFs (em regra no período noturno).",
        base_legal: "Decreto nº 5.840/2006",
        url_oficial: "https://www.gov.br/mec/pt-br/acesso-a-informacao/instituicoes-da-rede-federal",
      });
    }

    rotas.push({
      codigo: "eja_medio",
      nome: "EJA Ensino Médio (Presencial, Noturno ou Semipresencial CEEJA)",
      elegivel_agora: ok18,
      idade_minima_exigida: idadeMinMed,
      anos_faltantes: falta18,
      prioridade: ok18 ? "recomendada" : "futura",
      resumo:
        "Redes estaduais e CEEJAs oferecem conclusão em semestres com atendimento noturno ou flexível; elegível ao Pé-de-Meia EJA dos 19 aos 24 anos (CadÚnico).",
      base_legal: "LDB art. 38, II e Lei nº 14.818/2024",
      url_oficial: "https://www.gov.br/mec/pt-br/pe-de-meia",
    });
    rotas.push({
      codigo: "encceja_medio",
      nome: "ENCCEJA Ensino Médio (Certificação Rápida por Áreas)",
      elegivel_agora: ok18,
      idade_minima_exigida: idadeMinMed,
      anos_faltantes: falta18,
      prioridade: ok18 ? "recomendada" : "futura",
      resumo:
        "Exige >= 100 pontos por área e >= 5,0 na redação; declarações parciais eliminam matérias de forma cumulativa.",
      base_legal: "Edital INEP ENCCEJA & LDB art. 38, II",
      url_oficial: certificadorasEnem.geral.portal_inep,
    });
    rotas.push({
      codigo: "enem_certificacao_medio",
      nome: "Certificação do Ensino Médio via ENEM (Portaria INEP nº 7/2026)",
      elegivel_agora: ok18,
      idade_minima_exigida: Number(ejaP.enem_certificacao_idade_minima),
      anos_faltantes: falta18,
      prioridade: ok18 ? "recomendada" : "futura",
      resumo:
        "Exige marcar intenção na inscrição, ter 18+ na 1ª prova, >= 450 pontos em cada área e >= 500 na redação. A mesma nota vale para o SISU/ProUni/FIES!",
      base_legal: certificadorasEnem.geral.norma_enem,
      url_oficial: certificadorasEnem.geral.portal_certificacao_enem,
    });

    if (!ok18) {
      rotas.push({
        codigo: "medio_tecnico_integrado",
        nome: "Ensino Médio Regular ou Técnico Integrado (IFs / ETEC)",
        elegivel_agora: true,
        idade_minima_exigida: 14,
        anos_faltantes: 0,
        prioridade: "recomendada",
        resumo: `Com ${idade} anos (faltam ${falta18} ano(s) para 18 anos), o caminho vigente é o Ensino Médio regular ou Técnico Integrado nos IFs/ETECs.`,
        base_legal: "LDB arts. 35 e 36-A",
        url_oficial: "https://www.gov.br/mec/pt-br/",
      });
      alertas.push(
        `Falta(m) ${falta18} ano(s) para atingir a idade mínima legal de 18 anos necessária para EJA Ensino Médio, ENCCEJA Médio e Certificação pelo ENEM.`,
      );
    }
  } else {
    nivelObjetivo = "Ensino Médio concluído — acesso ao Técnico Subsequente ou Ensino Superior";
    rotas.push({
      codigo: "proximo_passo_subsequente_ou_superior",
      nome: "Técnico Subsequente (IFs/ETEC) ou Acesso Superior (SISU / ProUni / FIES)",
      elegivel_agora: true,
      idade_minima_exigida: 14,
      anos_faltantes: 0,
      prioridade: "concluida",
      resumo:
        "Como o Ensino Médio já está concluído, utilize os módulos SISU Multi-ENEM, Cotas Lei nº 14.723/2023, FIES/ProUni e Técnico Subsequente.",
      base_legal: "Lei nº 12.711/2012 e Edital SISU MEC",
      url_oficial: "https://acessounico.mec.gov.br/",
    });
  }

  if (potencialPeDeMeiaEja) {
    alertas.push(
      cadunicoAtivo
        ? "Com CadÚnico ativo, confira no direitos-br se a renda per capita familiar (<= 0,5 SM) habilita o Pé-de-Meia EJA."
        : "Para receber o Pé-de-Meia EJA (19-24 anos), a família precisa estar no CadÚnico com renda per capita <= 0,5 SM.",
    );
  }

  if (trabalha && esc !== "medio_completo") {
    alertas.push(
      "Para quem trabalha ou estuda à noite, combine busca por EJA noturno/CEEJA com os exames nacionais gratuitos (ENCCEJA / ENEM Certificação) e lembre da redução de jornada em estágios EJA (4h/dia e 20h/semana pela Lei nº 11.788/2008).",
    );
  }

  const orientacaoUf = resolverOrientacaoUf(entrada.uf, "enem_medio", certificadorasEnem);
  if (orientacaoUf && !orientacaoUf.secretaria_emite_enem && esc !== "medio_completo") {
    alertas.push(
      `Em ${orientacaoUf.uf}, se optar pela Certificação via ENEM, solicite no ${orientacaoUf.instituto_federal_referencia} / sistema INEP-IFSP (a ${orientacaoUf.secretaria_estadual} não adere ao ENEM certificador).`,
    );
  }

  const citacoesLegais = [
    {
      norma: "LDB — Lei nº 9.394/1996",
      dispositivo: "arts. 37 e 38",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/leis/l9394.htm",
      resumo:
        "Assegura Educação de Jovens e Adultos gratuita e exames de certificação com idades mínimas de 15 anos (Fundamental) e 18 anos (Ensino Médio).",
    },
    {
      norma: certificadorasEnem.geral.norma_enem,
      dispositivo: "Certificação do Ensino Médio pelo ENEM",
      url_oficial: certificadorasEnem.geral.portal_certificacao_enem,
      resumo: "Permite certificar o Ensino Médio pelo ENEM a partir dos 18 anos completos.",
    },
    {
      norma: "Decreto nº 5.840/2006 (PROEJA)",
      dispositivo: "arts. 1º a 4º",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2006/decreto/d5840.htm",
      resumo: "Institui o programa nacional de educação profissional integrada à EJA.",
    },
  ];

  return {
    competencia,
    idade,
    escolaridade_atual: esc,
    nivel_objetivo: nivelObjetivo,
    pode_certificar_direto_medio_18_mais: podeCertificarDiretoMedio,
    potencial_pe_de_meia_eja: potencialPeDeMeiaEja,
    rotas_recomendadas: rotas,
    orientacao_certificadora_uf: orientacaoUf,
    alertas,
    citacoes_legais: citacoesLegais,
    cross_links: crossLinksEja(ejaP),
    aviso_legal: AVISO_LEGAL_TECNICO_EJA,
  };
}
