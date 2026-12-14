/**
 * Motores determinísticos de corte etário (31/03), vaga escolar, inclusão/AEE e Lei 15.100/2025.
 * Paridade 100% com src/estudante_br/basica/matricula_etaria.py.
 */

import { AVISO_LEGAL_BASICA } from "./money.js";

export function calcularCorteEtarioEVaga(entrada, params) {
  const competencia = params.meta.competencia;
  const b = params.basica;

  const anoNascimento = Number(entrada.ano_nascimento || 2021);
  const ate31Marco = Boolean(entrada.aniversario_ate_31_marco);
  const anoAlvo = Number(entrada.ano_letivo_alvo || 2027);
  const jaCursava = Boolean(entrada.ja_cursava_etapa_anterior_em_transferencia);
  const precisaTransporte = Boolean(entrada.precisa_transporte_escolar);
  const vagaNegada = Boolean(entrada.vaga_negada_ou_fila_espera);

  const diff = anoAlvo - anoNascimento;
  const idadeCorte = ate31Marco ? diff : diff - 1;
  const diaStr = String(b.corte_etario_dia).padStart(2, "0");
  const mesStr = String(b.corte_etario_mes).padStart(2, "0");
  const dataCorte = `${diaStr}/${mesStr}/${anoAlvo}`;

  const alertas = [];
  const roteiro = [
    "Respeite a prioridade constitucional de vaga em escola pública próxima à residência (ECA art. 53, V) ou transporte escolar público gratuito (LDB art. 4º, VIII).",
  ];

  let codigoEtapa;
  let etapaIndicada;
  let obrigatorio;
  let deverEstado;

  if (idadeCorte < 0) {
    codigoEtapa = "abaixo_idade_letiva";
    etapaIndicada = "Fora da idade letiva no início do ano alvo (verifique ano letivo)";
    obrigatorio = false;
    deverEstado = false;
    alertas.push(
      `Com os anos informados, a idade em ${dataCorte} resulta negativa (${idadeCorte}). Confira o ano de nascimento e o ano letivo alvo.`,
    );
  } else if (idadeCorte < Number(b.corte_etario_pre_escola_idade)) {
    codigoEtapa = "creche";
    etapaIndicada = `Educação Infantil - Creche (${idadeCorte} anos em ${dataCorte})`;
    obrigatorio = false;
    deverEstado = true;
    roteiro.unshift(
      "STF Tema 548 (Tese vinculante): a creche (0 a 3 anos) constitui direito público subjetivo de aplicabilidade direta e imediata, não podendo o município alegar falta de orçamento para negar a vaga quando a família procura atendimento.",
    );
  } else if (idadeCorte < Number(b.corte_etario_fundamental_idade)) {
    codigoEtapa = "pre_escola";
    const periodo = idadeCorte === 4 ? "1º período (4 anos)" : "2º período (5 anos)";
    etapaIndicada = `Educação Infantil - Pré-escola obrigatória (${periodo})`;
    obrigatorio = true;
    deverEstado = true;
    roteiro.unshift(
      "Ensino obrigatório dos 4 aos 5 anos (LDB art. 4º, I e STF Tema 548): o poder público municipal tem obrigação imediata de ofertar vaga gratuita na pré-escola.",
    );
  } else {
    codigoEtapa = "fundamental_ou_medio";
    obrigatorio = idadeCorte <= 17;
    deverEstado = true;
    if (idadeCorte === 6) {
      etapaIndicada = "1º ano do Ensino Fundamental (ingresso obrigatório aos 6 anos)";
    } else if (idadeCorte <= 14) {
      etapaIndicada = `${idadeCorte - 5}º ano do Ensino Fundamental (referência etária de ${idadeCorte} anos)`;
    } else if (idadeCorte <= 17) {
      etapaIndicada = `Ensino Médio regular (referência etária de ${idadeCorte} anos em ${dataCorte})`;
    } else {
      etapaIndicada = `Ensino Médio / Educação de Jovens e Adultos - EJA (${idadeCorte} anos)`;
    }
  }

  if (!ate31Marco && (idadeCorte === 3 || idadeCorte === 5)) {
    const proxima =
      idadeCorte === 3 ? "Pré-escola (4 anos)" : "1º ano do Fundamental (6 anos)";
    alertas.push(
      `Corte de 31/03 (ADC 17 STF + Res. CNE/CEB nº 2/2018): como o aniversário ocorre após ${dataCorte}, a entrada direta na etapa ${proxima} só ocorre se o estudante já vinha cursando a etapa imediatamente anterior (regra de continuidade do art. 7º).`,
    );
  }

  if (jaCursava) {
    roteiro.push(
      "Regra de continuidade de percurso (Res. CNE/CEB nº 2/2018, art. 7º): em transferência com histórico regular na etapa anterior, é garantida a progressão sem retrocesso da trajetória escolar.",
    );
  }
  if (precisaTransporte) {
    roteiro.push(
      "Transporte escolar gratuito (LDB art. 4º, VIII e art. 10/11): protocole solicitação junto à Secretaria Municipal/Estadual de Educação quando não houver vaga próxima acessível a pé.",
    );
  }
  if (vagaNegada) {
    alertas.push(
      "Recusa de vaga ou fila sem previsão: peça protocolo escrito na escola/SME com a posição na fila e acione Conselho Tutelar, Defensoria Pública ou Ministério Público com base no ECA art. 53, V e STF Tema 548.",
    );
  }

  return {
    competencia,
    ano_letivo_alvo: anoAlvo,
    data_corte: dataCorte,
    idade_em_31_marco: idadeCorte,
    codigo_etapa: codigoEtapa,
    etapa_indicada: etapaIndicada,
    ensino_obrigatorio_para_familia: obrigatorio,
    dever_estado_vaga_imediato: deverEstado,
    garante_continuidade_transferencia: jaCursava,
    direito_escola_proxima_ou_transporte: true,
    roteiro_exigibilidade_vaga: roteiro,
    alertas,
    citacoes_legais: [
      {
        norma: "Resolução CNE/CEB nº 2/2018 e STF ADC 17",
        dispositivo: "arts. 2º, 3º e 7º",
        url_oficial: "https://portal.mec.gov.br/docman/outubro-2018-pdf/98311-rceb002-18/file",
        resumo:
          "Fixa 31 de março como data-corte nacional para pré-escola (4 anos) e 1º ano do Fundamental (6 anos), assegurando continuidade do percurso já iniciado.",
      },
      {
        norma: "STF Tema 548 (RE 1.008.166) e ECA (Lei nº 8.069/1990)",
        dispositivo: "Tema 548 STF e ECA art. 53, V",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/leis/l8069.htm",
        resumo:
          "Reconhece a exigibilidade imediata de vaga em creche e pré-escola, além do direito a escola pública próxima à residência do estudante.",
      },
    ],
    aviso_legal: AVISO_LEGAL_BASICA,
  };
}

export function verificarInclusaoAee(entrada, params) {
  const competencia = params.meta.competencia;
  const tipoEscola = entrada.tipo_escola || "publica";
  const publico = entrada.publico_alvo_aee || "tea";
  const necessitaApoio = Boolean(entrada.necessita_profissional_apoio);
  const recusouVaga = Boolean(entrada.escola_recusou_vaga);
  const cobrouTaxa = Boolean(entrada.escola_cobrou_taxa_extra);

  const alertas = [];
  const direitos = [
    "Direito à matrícula em classe comum de escola pública ou privada, vedada qualquer recusa por motivo de deficiência ou TEA (LBI art. 28, § 1º e Lei nº 12.764/2012, art. 7º).",
    "Atendimento Educacional Especializado (AEE) no contraturno e Plano Educacional Individualizado (PEI/PAEE) com adaptações razoáveis de avaliação e currículo.",
    "Proibição absoluta de cobrança de valor adicional na mensalidade, anuidade ou taxa de apoio escolar (LBI art. 28, § 1º e STF ADI 5357).",
  ];
  if (necessitaApoio) {
    direitos.push(
      "Direito a profissional de apoio escolar (mediador/cuidador) sem custo extra para família, sempre que houver necessidade comprovada de auxílio às atividades escolares e de vida diária (LBI art. 3º, XIII e art. 28, XVII; Lei 12.764/2012).",
    );
  }

  const checklistPei = [
    "Nota Técnica MEC/SECADI nº 04/2014: o AEE tem natureza pedagógica e NÃO exige entrega prévia de laudo clínico para iniciar o Estudo de Caso e as adaptações na escola.",
    "Apresentar, quando já disponível, relatório multiprofissional/escolar (mantendo eventual CID sob sigilo na pasta de atendimento, sem exposição em sistemas abertos).",
    "Solicitar à coordenação pedagógica o cronograma do Estudo de Caso, elaboração do PEI participativo com a família e definição do contraturno na sala de recursos (SRM).",
  ];

  const canais = [
    "Ouvidoria da Secretaria de Educação (SME/SEE) para rede pública ou supervisão de ensino.",
    "Ministério Público Estadual (Promotoria de Educação / Pessoa com Deficiência) e Defensoria Pública para garantia urgente de vaga e profissional de apoio.",
  ];
  if (tipoEscola === "privada") {
    canais.push(
      "Procon estadual/municipal e Delegacia de Polícia (crime previsto no art. 8º da Lei nº 7.853/1989 e multa administrativa da Lei nº 12.764/2012, art. 7º).",
    );
  }

  const temViolacaoGrave = recusouVaga || cobrouTaxa;
  if (recusouVaga) {
    alertas.push(
      "ALERTA DE ILEGALIDADE GRAVE: recusar matrícula de estudante com deficiência ou TEA viola a LBI (Lei nº 13.146/2015) e configura ilícito administrativo e penal (Lei nº 7.853/1989, art. 8º). Registre a recusa por escrito/e-mail e acione o MP.",
    );
  }
  if (cobrouTaxa) {
    alertas.push(
      "ALERTA DE COBRANÇA ILEGAL: o STF (ADI 5357) declarou constitucional a proibição de qualquer sobretaxa na mensalidade de escolas privadas para inclusão, PEI ou profissional de apoio.",
    );
  }
  if (publico === "em_investigacao") {
    alertas.push(
      "Estudante em investigação diagnóstica: a falta de laudo médico fechado NÃO autoriza a escola a negar acolhimento pedagógico nem a suspender o Estudo de Caso do AEE.",
    );
  }

  return {
    competencia,
    tipo_escola: tipoEscola,
    publico_alvo_aee: publico,
    direito_vaga_garantido: true,
    cobranca_taxa_extra_proibida: true,
    exige_laudo_para_iniciar_aee: false,
    direito_profissional_apoio_sem_custo: necessitaApoio,
    tem_violacao_grave: temViolacaoGrave,
    direitos_exigiveis: direitos,
    checklist_pei_e_documentos: checklistPei,
    canais_denuncia: canais,
    alertas,
    citacoes_legais: [
      {
        norma: "Lei Brasileira de Inclusão (LBI - Lei nº 13.146/2015) e STF ADI 5357",
        dispositivo: "arts. 27, 28 e § 1º",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2015/lei/l13146.htm",
        resumo:
          "Assegura sistema educacional inclusivo em escolas públicas e privadas, AEE, profissional de apoio e proibição absoluta de cobrança extra.",
      },
      {
        norma: "Lei nº 12.764/2012 (TEA) e Decreto nº 7.611/2011 (AEE)",
        dispositivo: "art. 3º, parágrafo único, e art. 7º (Lei 12.764)",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2012/lei/l12764.htm",
        resumo:
          "Garante acompanhante especializado em caso de comprovada necessidade e pune o gestor escolar que recusar matrícula de estudante com TEA.",
      },
    ],
    aviso_legal: AVISO_LEGAL_BASICA,
  };
}

export function verificarLei15100Dispositivos(entrada, params) {
  const competencia = params.meta.competencia;
  const momento = entrada.momento_escolar || "recreio_intervalo";
  const autorizacaoDocente = Boolean(entrada.autorizacao_docente_pedagogica);
  const acessibilidade = Boolean(entrada.uso_acessibilidade_ou_inclusao);
  const saude = Boolean(entrada.uso_condicao_saude);
  const perigo = Boolean(entrada.situacao_perigo_ou_forca_maior);

  const excecoes = [];
  if (autorizacaoDocente) {
    excecoes.push(
      "Uso estritamente pedagógico ou didático autorizado pelo docente (Lei 15.100/2025).",
    );
  }
  if (acessibilidade) {
    excecoes.push(
      "Garantia de acessibilidade, inclusão de estudantes com deficiência ou tecnologia assistiva (Lei nº 15.100/2025).",
    );
  }
  if (saude) {
    excecoes.push(
      "Atendimento a condições de saúde (ex.: monitoramento contínuo de glicemia/diabetes ou acompanhamento médico essencial).",
    );
  }
  if (perigo) {
    excecoes.push("Estado de perigo, estado de necessidade ou força maior (art. 3º, § 1º).");
  }

  const alertas = [];
  let usoPermitido;
  let resumo;

  if (acessibilidade || saude) {
    usoPermitido = true;
    resumo =
      "Uso PERMITIDO por exceção legal obrigatória da Lei nº 15.100/2025 (acessibilidade/inclusão ou condição de saúde), mesmo durante aulas, recreios ou intervalos.";
  } else if (perigo) {
    usoPermitido = true;
    resumo =
      "Uso PERMITIDO em razão de situação de perigo, necessidade ou força maior prevista na Lei nº 15.100/2025.";
  } else if (momento === "entrada_saida") {
    usoPermitido = true;
    resumo =
      "Na entrada e na saída fora do horário de aulas/recreios, a comunicação rápida com a família é admitida conforme o regimento local da escola.";
  } else if (momento === "atividade_pedagogica_autorizada") {
    usoPermitido = autorizacaoDocente;
    resumo = usoPermitido
      ? "Uso PERMITIDO exclusivamente para a atividade pedagógica conduzida e autorizada pelo professor (Lei nº 15.100/2025)."
      : "Uso RESTRITO: mesmo em atividade de ensino, é obrigatória autorização expressa do docente para utilização do aparelho portátil.";
  } else {
    usoPermitido = autorizacaoDocente && momento === "sala_de_aula";
    if (usoPermitido) {
      resumo =
        "Uso PERMITIDO pontualmente em sala de aula mediante autorização pedagógica expressa do professor.";
    } else {
      const localTxt =
        momento === "sala_de_aula" ? "sala de aula" : "recreio e intervalos entre aulas";
      resumo = `Uso RESTRITO durante ${localTxt} na Educação Básica pela Lei nº 15.100/2025 (salvaguardadas as exceções legais de saúde, acessibilidade, perigo e fins pedagógicos autorizados).`;
    }
  }

  if (autorizacaoDocente && momento === "recreio_intervalo") {
    alertas.push(
      "Autorização pedagógica docente aplica-se a aulas/atividades orientadas, não liberando o uso recreativo livre durante o recreio ou intervalo.",
    );
  }

  const orientacoes = [
    "Porte vs. uso: a lei proíbe a utilização durante aulas, recreios e intervalos; o porte na mochila/guarda conforme plano escolar permanece regulado pelo regimento interno.",
    "Em casos de saúde ou acessibilidade, entregue comunicação simples à direção escolar para conhecimento prévio dos professores e inspetores sem expor diagnóstico ao público.",
    "Toda escola deve disponibilizar canal institucional de contato emergencial para que famílias e alunos possam se comunicar em urgências.",
  ];

  return {
    competencia,
    momento_escolar: momento,
    uso_permitido: usoPermitido,
    excecoes_aplicaveis: excecoes,
    resumo_regra: resumo,
    orientacoes_escola_familia: orientacoes,
    alertas,
    citacoes_legais: [
      {
        norma: "Lei nº 15.100/2025",
        dispositivo: "arts. 1º a 4º",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/lei/l15100.htm",
        resumo:
          "Restringe o uso de aparelhos eletrônicos portáteis pessoais na Educação Básica durante aulas, recreios e intervalos, ressalvando acessibilidade, saúde, perigo/força maior e fins estritamente pedagógicos autorizados.",
      },
      {
        norma: "Guia MEC - Celulares na Escola",
        dispositivo: "Orientações às redes e famílias",
        url_oficial: "https://www.gov.br/mec/pt-br/celular-escola",
        resumo:
          "Diretrizes operacionais de implementação, diálogo com famílias e acolhimento.",
      },
    ],
    aviso_legal: AVISO_LEGAL_BASICA,
  };
}
