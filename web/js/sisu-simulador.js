/**
 * Motor determinístico offline do SISU Multi-ENEM (2024, 2025 e 2026) no navegador.
 * Descomprime ./data/sisu-catalog.json.gz com DecompressionStream("gzip") nativo (sem DuckDB-Wasm).
 * Paridade 100% com src/estudante_br/sisu/engine.py.
 */

import { loadVerifiedCatalogArtifact } from "./catalog-verified.js";
import { classificarCotasSisu } from "./cotas.js";
import {
  AVISO_LEGAL_ACESSO,
  foldText,
  mulRoundHalfUp,
  parseBigScaled,
  roundHalfUp,
  subBRL,
} from "./money.js";

const CRITERIO_DESEMPATE_ORDEM = ["redacao", "linguagens", "matematica", "natureza", "humanas"];

let _cachedCatalogPromise = null;

export async function decompressCatalogBytes(uint8Array) {
  if (
    uint8Array.length >= 2 &&
    uint8Array[0] === 0x1f &&
    uint8Array[1] === 0x8b
  ) {
    if (typeof DecompressionStream !== "function") {
      throw new Error(
        "Seu navegador não suporta DecompressionStream('gzip') para abrir o catálogo offline.",
      );
    }
    const stream = new Response(uint8Array).body.pipeThrough(new DecompressionStream("gzip"));
    const jsonText = await new Response(stream).text();
    return JSON.parse(jsonText);
  }
  const text = new TextDecoder("utf-8").decode(uint8Array);
  return JSON.parse(text);
}

export async function loadSisuCatalog(url = "./data/sisu-catalog.json.gz", options = undefined) {
  if (!_cachedCatalogPromise || url !== "./data/sisu-catalog.json.gz" || options) {
    const loader = loadVerifiedCatalogArtifact(url, {
      manifestFilename: "manifest.json",
      selectIntegrity: (m) => ({ sha256: m?.sha256, sizeBytes: m?.size_bytes }),
      label: "catálogo SISU",
      manifestUrl: options?.manifestUrl,
      sha256: options?.sha256,
      sizeBytes: options?.sizeBytes,
      fetchImpl: options?.fetchImpl,
    });
    if (url !== "./data/sisu-catalog.json.gz" || options) {
      return loader;
    }
    _cachedCatalogPromise = loader.catch((err) => {
      _cachedCatalogPromise = null;
      throw err;
    });
  }
  return _cachedCatalogPromise;
}

function divScaledBigInt(numScaled, denScaled, numDecimalsOut = 2) {
  if (denScaled === 0n) return 0;
  const neg = (numScaled < 0n) !== (denScaled < 0n);
  const absA = numScaled < 0n ? -numScaled : numScaled;
  const absB = denScaled < 0n ? -denScaled : denScaled;
  const factor = 10n ** BigInt(numDecimalsOut);
  const scaled = absA * factor;
  let q = scaled / absB;
  const rem = scaled % absB;
  if (rem * 2n >= absB) q += 1n;
  const signed = neg ? -q : q;
  return Number(signed) / 10 ** numDecimalsOut;
}

function weightedAverageExact(ed, pesos) {
  // Calcula ((cn*w0 + ch*w1 + lc*w2 + mt*w3 + red*w4) / sum(w)) com aritmética BigInt exata
  const SCALE = 4;
  const cn = parseBigScaled(ed.natureza, SCALE);
  const ch = parseBigScaled(ed.humanas, SCALE);
  const lc = parseBigScaled(ed.linguagens, SCALE);
  const mt = parseBigScaled(ed.matematica, SCALE);
  const red = parseBigScaled(ed.redacao, SCALE);

  const w0 = parseBigScaled(pesos[0], SCALE);
  const w1 = parseBigScaled(pesos[1], SCALE);
  const w2 = parseBigScaled(pesos[2], SCALE);
  const w3 = parseBigScaled(pesos[3], SCALE);
  const w4 = parseBigScaled(pesos[4], SCALE);

  const sumWeightsScaled4 = w0 + w1 + w2 + w3 + w4;
  const weightedSumScaled8 = cn * w0 + ch * w1 + lc * w2 + mt * w3 + red * w4;
  const denomScaled8 = sumWeightsScaled4 * 10n ** BigInt(SCALE);
  return divScaledBigInt(weightedSumScaled8, denomScaled8, 2);
}

function simpleAverageExact(ed) {
  const SCALE = 4;
  const sum5 =
    parseBigScaled(ed.natureza, SCALE) +
    parseBigScaled(ed.humanas, SCALE) +
    parseBigScaled(ed.linguagens, SCALE) +
    parseBigScaled(ed.matematica, SCALE) +
    parseBigScaled(ed.redacao, SCALE);
  return divScaledBigInt(sum5, parseBigScaled(5, SCALE), 2);
}

function avaliarMinimosEdicao(ed, notaPonderada, minimos) {
  const motivos = [];
  const checks = [
    ["Ciências da Natureza", Number(ed.natureza), minimos[0]],
    ["Ciências Humanas", Number(ed.humanas), minimos[1]],
    ["Linguagens", Number(ed.linguagens), minimos[2]],
    ["Matemática", Number(ed.matematica), minimos[3]],
    ["Redação", Number(ed.redacao), minimos[4]],
    ["Média Geral Mínima", notaPonderada, minimos[5]],
  ];
  for (const [label, obtida, minimo] of checks) {
    if (minimo > 0 && obtida < minimo) {
      motivos.push(`${label} abaixo do mínimo (${obtida.toFixed(2)} < ${minimo.toFixed(2)}).`);
    }
  }
  return [motivos.length === 0, motivos];
}

function isBetterEdition(cand, cur) {
  const keysA = [
    cand.okMins ? 1 : 0,
    cand.notaPonderada,
    Number(cand.ed.redacao),
    Number(cand.ed.linguagens),
    Number(cand.ed.matematica),
    Number(cand.ed.natureza),
    Number(cand.ed.humanas),
    Number(cand.ed.ano),
  ];
  const keysB = [
    cur.okMins ? 1 : 0,
    cur.notaPonderada,
    Number(cur.ed.redacao),
    Number(cur.ed.linguagens),
    Number(cur.ed.matematica),
    Number(cur.ed.natureza),
    Number(cur.ed.humanas),
    Number(cur.ed.ano),
  ];
  for (let i = 0; i < keysA.length; i += 1) {
    if (keysA[i] !== keysB[i]) return keysA[i] > keysB[i];
  }
  return false;
}

function matchesCandidateModality(offerMod, candidateMods, ppiDecl, aplicarBonusRegional) {
  if (candidateMods.includes(offerMod)) return true;
  if (aplicarBonusRegional && offerMod === "B" && candidateMods.includes("AC")) return true;
  if (candidateMods.includes("LB_PPI")) {
    if (offerMod === "LB_PP" && (ppiDecl === null || ppiDecl === "preto" || ppiDecl === "pardo")) {
      return true;
    }
    if (offerMod === "LB_I" && (ppiDecl === null || ppiDecl === "indigena")) return true;
  }
  if (candidateMods.includes("LI_PPI")) {
    if (offerMod === "LI_PP" && (ppiDecl === null || ppiDecl === "preto" || ppiDecl === "pardo")) {
      return true;
    }
    if (offerMod === "LI_I" && (ppiDecl === null || ppiDecl === "indigena")) return true;
  }
  return false;
}

function compareAscii(a, b) {
  return a < b ? -1 : a > b ? 1 : 0;
}

function buildQualidadeEmec(coIes, coCurso, catalog) {
  const qMeta = catalog.qualidade_meta;
  const qIes = catalog.qualidade_ies;
  const qCursos = catalog.qualidade_cursos;
  if (!qMeta && !qIes && !qCursos) return null;

  const iesEntry = qIes ? qIes[String(coIes)] : null;
  const curEntry = qCursos ? qCursos[String(coCurso)] : null;

  const igcFaixa = iesEntry ? iesEntry[0] ?? null : null;
  const igcContRaw = iesEntry ? iesEntry[1] ?? null : null;
  const igcCont = igcContRaw !== null ? roundHalfUp(igcContRaw, 2) : null;
  const igcAno = iesEntry && iesEntry[2] != null ? Number(iesEntry[2]) : null;

  const enadeFaixa = curEntry ? curEntry[0] ?? null : null;
  const enadeAno = curEntry && curEntry[1] != null ? Number(curEntry[1]) : null;
  const cpcFaixa = curEntry ? curEntry[2] ?? null : null;
  const cpcContRaw = curEntry ? curEntry[3] ?? null : null;
  const cpcCont = cpcContRaw !== null ? roundHalfUp(cpcContRaw, 2) : null;
  const cpcAno = curEntry && curEntry[4] != null ? Number(curEntry[4]) : null;
  const enamed = curEntry ? Number(curEntry[5] || 0) === 1 : false;

  const cpcIsNum = typeof cpcFaixa === "number";
  const enadeIsNum = typeof enadeFaixa === "number";

  let statusQualidade;
  let alertaRegularidade = null;
  let observacao;

  if ((cpcIsNum && cpcFaixa <= 2) || (enadeIsNum && enadeFaixa <= 2)) {
    statusQualidade = "alerta_regularidade";
    alertaRegularidade =
      "Conceito SINAES/INEP insatisfatório (faixa 1 ou 2): confira a situação de regularidade " +
      "e eventuais medidas cautelares no Portal e-MEC antes da matrícula.";
    observacao =
      "Conceito na faixa 1 ou 2 no último ciclo SINAES/INEP; recomenda-se consultar o histórico " +
      "completo no Portal e-MEC.";
  } else if ((cpcIsNum && cpcFaixa >= 4) || (enadeIsNum && enadeFaixa >= 4)) {
    statusQualidade = "excelencia";
    observacao = "Conceito de excelência (faixa 4 ou 5) no último ciclo SINAES/INEP.";
  } else if (cpcFaixa === 3 || enadeFaixa === 3) {
    statusQualidade = "satisfatorio";
    observacao = "Conceito satisfatório (faixa 3) dentro dos padrões de qualidade do SINAES/INEP.";
  } else if (cpcFaixa === "SC" || enadeFaixa === "SC") {
    statusQualidade = "sem_conceito";
    observacao =
      "Registro Sem Conceito (SC) no INEP (ex.: concluintes insuficientes no ciclo). " +
      "SC não equivale a nota baixa e não penaliza o curso.";
  } else {
    statusQualidade = "nao_avaliado_ciclo";
    observacao =
      "Curso sem conceito atribuído no ciclo trienal SINAES/INEP consultado (curso novo ou " +
      "área fora do ciclo). Não indica nota baixa.";
  }

  return {
    igc_faixa: igcFaixa,
    igc_continuo: igcCont,
    igc_ano: igcAno,
    cpc_faixa: cpcFaixa,
    cpc_continuo: cpcCont,
    cpc_ano: cpcAno,
    enade_faixa: enadeFaixa,
    enade_ano: enadeAno,
    enamed,
    status_qualidade: statusQualidade,
    alerta_regularidade: alertaRegularidade,
    observacao,
  };
}

export function simularSisuMultiEnem(entrada, catalog, params, cotasChecklists) {
  const competencia = params.meta.competencia;
  const edicoesInput = Array.isArray(entrada.edicoes_enem) ? entrada.edicoes_enem : [];
  if (edicoesInput.length === 0) {
    throw new Error("Informe pelo menos uma edição do ENEM (2024, 2025 ou 2026).");
  }
  const anosSet = new Set(edicoesInput.map((e) => Number(e.ano)));
  if (anosSet.size !== edicoesInput.length) {
    throw new Error("Informe no máximo um conjunto de notas por ano de edição do ENEM.");
  }

  let classificacaoCotas = null;
  let candidateMods = ["AC"];
  let ppiDecl = null;

  if (entrada.perfil_cotas) {
    classificacaoCotas = classificarCotasSisu(entrada.perfil_cotas, params, cotasChecklists);
    candidateMods = [...classificacaoCotas.modalidades_elegiveis_em_cascata];
    ppiDecl = entrada.perfil_cotas.autodeclarado_ppi || "nenhum";
  } else if (entrada.modalidade_codigo) {
    const norm = String(entrada.modalidade_codigo).trim().toUpperCase();
    if (norm) {
      candidateMods = norm === "AC" ? ["AC"] : ["AC", norm];
    }
  }

  const alertas = [];
  if (params.meta.provisional && params.meta.nota_provisoria) {
    alertas.push(`Parâmetros provisórios (${competencia}): ${params.meta.nota_provisoria}`);
  }

  const edicoesValidasList = [];
  const edicoesDescartadas = {};
  const sortedEdicoes = [...edicoesInput].sort((a, b) => Number(a.ano) - Number(b.ano));
  for (const ed of sortedEdicoes) {
    if (ed.treineiro) {
      edicoesDescartadas[String(ed.ano)] =
        "Edição desconsiderada: participante como treineiro não concorre no SISU.";
      continue;
    }
    if (Number(ed.redacao) <= 0) {
      edicoesDescartadas[String(ed.ano)] =
        "Edição desconsiderada: nota zero na redação elimina a participação na edição.";
      continue;
    }
    edicoesValidasList.push(ed);
  }

  if (Object.keys(edicoesDescartadas).length > 0) {
    alertas.push(
      `Edições descartadas pelas regras oficiais do MEC: ${Object.keys(edicoesDescartadas).sort().join(", ")}.`,
    );
  }

  const edicoesCorte = (catalog.edicoes_corte || []).map((y) => Number(y));
  const citacoes = [
    {
      norma: "Portaria Normativa MEC nº 21/2012",
      dispositivo: "arts. 2º, 19, 20 e 22",
      url_oficial: "https://sisu.mec.gov.br/",
      resumo:
        "Regulamenta o SISU, notas mínimas exigidas pelas IES, ordem de desempate e concorrência.",
    },
    {
      norma: "Editais MEC/SESu nº 86/2026 (adesão IES) e nº 98/2026 (seleção SISU 2027)",
      dispositivo: "aproveitamento das 3 últimas edições",
      url_oficial: "https://www.gov.br/mec/pt-br/sisu",
      resumo:
        "Considera automaticamente a melhor média ponderada por opção entre ENEM 2024, 2025 e 2026.",
    },
    {
      norma: "Lei nº 14.723/2023 (Nova Lei de Cotas)",
      dispositivo: "arts. 1º e 3º",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/lei/l14723.htm",
      resumo:
        "Determina concorrência prioritária em Ampla Concorrência e teto de 1 SM per capita para reservas LB_*.",
    },
    {
      norma: "Lei nº 10.861/2004 (SINAES / Indicadores INEP-e-MEC)",
      dispositivo: "arts. 1º, 5º e 8º",
      url_oficial:
        "https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/indicadores-educacionais/indicadores-de-qualidade-da-educacao-superior",
      resumo:
        "Regula o Conceito ENADE/Enamed, CPC e IGC em escala de 1 a 5 (ciclos trienais); SC ou curso novo não equivalem a nota baixa.",
    },
  ];

  if (edicoesValidasList.length === 0) {
    return {
      competencia,
      parametros_provisorios: Boolean(params.meta.provisional),
      catalogo_edicoes_corte: edicoesCorte,
      edicoes_validas: [],
      edicoes_descartadas: edicoesDescartadas,
      classificacao_cotas: classificacaoCotas,
      modalidades_consideradas: candidateMods,
      total_ofertas_filtradas: 0,
      ofertas: [],
      alertas: [
        ...alertas,
        "Nenhuma edição válida do ENEM restou após aplicar os critérios eliminatórios.",
      ],
      citacoes_legais: citacoes,
      aviso_legal: AVISO_LEGAL_ACESSO,
    };
  }

  const t = catalog.tables;
  const cursoFold = entrada.curso_busca ? foldText(entrada.curso_busca) : null;
  const ufFold = entrada.uf ? String(entrada.uf).trim().toUpperCase() : null;
  const munFold = entrada.municipio_busca ? foldText(entrada.municipio_busca) : null;
  const iesFold = entrada.ies_busca ? foldText(entrada.ies_busca) : null;
  const aplicarBonus = Boolean(entrada.aplicar_bonus_regional);
  const somenteElegiveis = Boolean(entrada.somente_elegiveis);
  const limite = Math.max(1, Math.min(100, Number(entrada.limite || 20)));

  const ufIdxSet = new Set();
  if (ufFold) {
    t.ufs.forEach((v, i) => {
      if (v.toUpperCase() === ufFold) ufIdxSet.add(i);
    });
  }
  const cursoIdxSet = new Set();
  if (cursoFold) {
    t.cursos.forEach((v, i) => {
      if (foldText(v).includes(cursoFold)) cursoIdxSet.add(i);
    });
  }
  const munIdxSet = new Set();
  if (munFold) {
    t.municipios.forEach((v, i) => {
      if (foldText(v).includes(munFold)) munIdxSet.add(i);
    });
  }
  const iesIdxSet = new Set();
  if (iesFold) {
    t.ies_sigla.forEach((sg, i) => {
      const nm = t.ies_nome[i] || "";
      if (foldText(sg).includes(iesFold) || foldText(nm).includes(iesFold)) iesIdxSet.add(i);
    });
  }

  const grauTargetIdx = entrada.grau ? t.graus.indexOf(entrada.grau) : null;
  const turnoTargetIdx = entrada.turno ? t.turnos.indexOf(entrada.turno) : null;

  if (
    (ufFold !== null && ufIdxSet.size === 0) ||
    (cursoFold !== null && cursoIdxSet.size === 0) ||
    (munFold !== null && munIdxSet.size === 0) ||
    (iesFold !== null && iesIdxSet.size === 0) ||
    (entrada.grau && grauTargetIdx === -1) ||
    (entrada.turno && turnoTargetIdx === -1)
  ) {
    return {
      competencia,
      parametros_provisorios: Boolean(params.meta.provisional),
      catalogo_edicoes_corte: edicoesCorte,
      edicoes_validas: edicoesValidasList.map((e) => Number(e.ano)),
      edicoes_descartadas: edicoesDescartadas,
      classificacao_cotas: classificacaoCotas,
      modalidades_consideradas: candidateMods,
      total_ofertas_filtradas: 0,
      ofertas: [],
      alertas: [...alertas, "Nenhuma oferta encontrada para os filtros informados."],
      citacoes_legais: citacoes,
      aviso_legal: AVISO_LEGAL_ACESSO,
    };
  }

  const evaluated = [];
  const pmCfg = params.pe_de_meia_licenciaturas;

  for (const row of catalog.ofertas) {
    const ufIdx = row[6];
    if (ufFold !== null && !ufIdxSet.has(ufIdx)) continue;
    const cursoIdx = row[2];
    if (cursoFold !== null && !cursoIdxSet.has(cursoIdx)) continue;
    const munIdx = row[5];
    if (munFold !== null && !munIdxSet.has(munIdx)) continue;
    const iesIdx = row[3];
    if (iesFold !== null && !iesIdxSet.has(iesIdx)) continue;
    const grauIdx = row[7];
    if (grauTargetIdx !== null && grauIdx !== grauTargetIdx) continue;
    const turnoIdx = row[8];
    if (turnoTargetIdx !== null && turnoIdx !== turnoTargetIdx) continue;

    const coIesNum = Number(row[0]);
    const coCursoNum = Number(row[1]);
    const qualEmec = buildQualidadeEmec(coIesNum, coCursoNum, catalog);
    if (
      entrada.ocultar_alerta_regularidade &&
      qualEmec &&
      qualEmec.status_qualidade === "alerta_regularidade"
    ) {
      continue;
    }

    let pesosRaw = row[9].map((x) => Number(x));
    if (pesosRaw.reduce((a, b) => a + b, 0) <= 0) {
      pesosRaw = [1, 1, 1, 1, 1];
    }
    const minimosRaw = row[10].map((x) => Number(x));

    let best = null;
    const comparativo = {};
    for (const ed of edicoesValidasList) {
      const notaPonderada = weightedAverageExact(ed, pesosRaw);
      comparativo[String(ed.ano)] = notaPonderada;
      const [okMins, motivos] = avaliarMinimosEdicao(ed, notaPonderada, minimosRaw);
      const cand = { ed, notaPonderada, okMins, motivos };
      if (best === null || isBetterEdition(cand, best)) {
        best = cand;
      }
    }

    if (somenteElegiveis && !best.okMins) continue;

    const mediaSimples = simpleAverageExact(best.ed);
    const maxBonus = roundHalfUp(row[11], 2);
    let alertaBonus = null;
    if (maxBonus > 0) {
      alertaBonus =
        `Esta oferta registrou bônus regional de até ${maxBonus.toFixed(2)}% na Ampla Concorrência. ` +
        "Atenção: bônus regional NÃO se acumula com cotas da Lei nº 12.711/2012 e diversas IES " +
        "tiveram o benefício suspenso por decisão judicial/STF (ADI 7486).";
    }

    const modsAvaliadas = [];
    let melhorMargem = null;
    for (const mItem of row[12]) {
      const mCode = t.mod_codigos[mItem[0]];
      if (!matchesCandidateModality(mCode, candidateMods, ppiDecl, aplicarBonus)) continue;

      const vagas = Number(mItem[1]);
      const bonusPerc = roundHalfUp(mItem[2], 2);
      const aplicaBonusAqui =
        best.okMins && aplicarBonus && (mCode === "AC" || mCode === "B") && bonusPerc > 0;
      const fatorBonus = 1 + bonusPerc / 100;
      const notaAplicada = aplicaBonusAqui
        ? mulRoundHalfUp(best.notaPonderada, fatorBonus, 2)
        : best.notaPonderada;
      const notaComBonusOut = aplicaBonusAqui ? notaAplicada : null;

      const cortesDec = {};
      for (const [yr, val] of Object.entries(mItem[3] || {}).sort(([a], [b]) =>
        compareAscii(a, b),
      )) {
        cortesDec[String(yr)] = roundHalfUp(val, 2);
      }

      const corteYears = Object.keys(cortesDec);
      let ultimoAno = null;
      let ultimoNota = null;
      let margem = null;

      if (corteYears.length > 0) {
        const ultimoAnoStr = corteYears.reduce((a, b) => (Number(a) > Number(b) ? a : b));
        ultimoAno = Number(ultimoAnoStr);
        ultimoNota = cortesDec[ultimoAnoStr];
        if (best.okMins) {
          margem = subBRL(notaAplicada, ultimoNota);
          if (melhorMargem === null || margem > melhorMargem) {
            melhorMargem = margem;
          }
        }
      }

      let situacao;
      if (!best.okMins) {
        situacao = "inelegivel_minimo";
      } else if (margem === null) {
        situacao = "sem_corte_historico";
      } else if (margem >= 0) {
        situacao = "acima_do_corte";
      } else if (margem >= -15) {
        situacao = "proximo_ao_corte";
      } else {
        situacao = "abaixo_do_corte";
      }

      modsAvaliadas.push({
        codigo: mCode,
        vagas,
        bonus_percentual: bonusPerc,
        nota_com_bonus: notaComBonusOut,
        cortes_historicos: cortesDec,
        ultimo_corte_ano: ultimoAno,
        ultimo_corte_nota: ultimoNota,
        margem_vs_ultimo_corte: margem,
        situacao_referencia: situacao,
      });
    }

    const grauStr = t.graus[grauIdx];
    let peDeMeia = null;
    if (grauStr === "Licenciatura") {
      const elegivelPm =
        best.okMins && mediaSimples >= Number(pmCfg.nota_minima_enem_media_simples);
      const saque = Number(pmCfg.valor_saque_mensal);
      const poup = Number(pmCfg.valor_poupanca_mensal);
      peDeMeia = {
        elegivel_por_nota_e_grau: elegivelPm,
        nota_media_simples_melhor_edicao: mediaSimples,
        nota_corte_programa: Number(pmCfg.nota_minima_enem_media_simples),
        valor_mensal_total: roundHalfUp(saque + poup, 2),
        valor_saque_mensal: roundHalfUp(saque, 2),
        valor_poupanca_mensal: roundHalfUp(poup, 2),
        observacao: elegivelPm
          ? "Nota simples >= 650 atende o piso inicial do Pé-de-Meia Licenciaturas (Decreto nº 12.358/2025). Requer matrícula ativa em licenciatura presencial e adesão no MEC."
          : `Média simples (${mediaSimples.toFixed(2)}) abaixo do piso de ${pmCfg.nota_minima_enem_media_simples} pontos exigido para o Pé-de-Meia Licenciaturas.`,
      };
    }

    const iesDocRaw = catalog.ies_docs ? catalog.ies_docs[String(coIesNum)] : null;
    const docIes = iesDocRaw && Array.isArray(iesDocRaw.resumo) ? [...iesDocRaw.resumo] : [];
    const docUrl = iesDocRaw && iesDocRaw.url ? String(iesDocRaw.url) : null;

    evaluated.push({
      co_ies: coIesNum,
      co_curso: coCursoNum,
      ies_sigla: t.ies_sigla[iesIdx],
      ies_nome: t.ies_nome[iesIdx],
      curso: t.cursos[cursoIdx],
      campus: t.campi[row[4]],
      municipio: t.municipios[munIdx],
      uf: t.ufs[ufIdx],
      grau: grauStr,
      turno: t.turnos[turnoIdx],
      pesos: {
        cn: pesosRaw[0],
        ch: pesosRaw[1],
        lc: pesosRaw[2],
        mt: pesosRaw[3],
        redacao: pesosRaw[4],
      },
      minimos: {
        cn: minimosRaw[0],
        ch: minimosRaw[1],
        lc: minimosRaw[2],
        mt: minimosRaw[3],
        redacao: minimosRaw[4],
        media_geral: minimosRaw[5],
      },
      melhor_edicao_ano: Number(best.ed.ano),
      nota_ponderada_sem_bonus: best.notaPonderada,
      media_simples_edicao: mediaSimples,
      comparativo_por_edicao: comparativo,
      elegivel_minimos: best.okMins,
      motivos_inelegibilidade: best.motivos,
      vetor_desempate_oficial: [
        roundHalfUp(best.ed.redacao, 2),
        roundHalfUp(best.ed.linguagens, 2),
        roundHalfUp(best.ed.matematica, 2),
        roundHalfUp(best.ed.natureza, 2),
        roundHalfUp(best.ed.humanas, 2),
      ],
      criterio_desempate_ordem: [...CRITERIO_DESEMPATE_ORDEM],
      modalidades_avaliadas: modsAvaliadas,
      melhor_margem_corte: melhorMargem,
      bonus_regional_disponivel_percentual: maxBonus,
      alerta_bonus_regional: alertaBonus,
      pe_de_meia_licenciaturas: peDeMeia,
      qualidade_emec: qualEmec,
      documentacao_ies: docIes,
      url_documentacao_ies: docUrl,
    });
  }

  evaluated.sort((a, b) => {
    const eligA = a.elegivel_minimos ? 0 : 1;
    const eligB = b.elegivel_minimos ? 0 : 1;
    if (eligA !== eligB) return eligA - eligB;

    const hasMargA = a.melhor_margem_corte !== null ? 0 : 1;
    const hasMargB = b.melhor_margem_corte !== null ? 0 : 1;
    if (hasMargA !== hasMargB) return hasMargA - hasMargB;

    const mA = a.melhor_margem_corte !== null ? -a.melhor_margem_corte : 0;
    const mB = b.melhor_margem_corte !== null ? -b.melhor_margem_corte : 0;
    if (mA !== mB) return mA - mB;

    if (b.nota_ponderada_sem_bonus !== a.nota_ponderada_sem_bonus) {
      return b.nota_ponderada_sem_bonus - a.nota_ponderada_sem_bonus;
    }

    return (
      compareAscii(a.ies_sigla, b.ies_sigla) ||
      compareAscii(a.curso, b.curso) ||
      compareAscii(a.turno, b.turno)
    );
  });

  const recorte = evaluated.slice(0, limite);
  if (recorte.some((item) => item.alerta_bonus_regional !== null)) {
    alertas.push(
      "Há ofertas com registro histórico de bônus regional. Confirme no Termo de Adesão atual da IES se o bônus permanece válido após decisões do STF (ADI 7486).",
    );
  }

  return {
    competencia,
    parametros_provisorios: Boolean(params.meta.provisional),
    catalogo_edicoes_corte: edicoesCorte,
    edicoes_validas: edicoesValidasList.map((e) => Number(e.ano)),
    edicoes_descartadas: edicoesDescartadas,
    classificacao_cotas: classificacaoCotas,
    modalidades_consideradas: candidateMods,
    total_ofertas_filtradas: evaluated.length,
    ofertas: recorte,
    alertas,
    citacoes_legais: citacoes,
    aviso_legal: AVISO_LEGAL_ACESSO,
  };
}

function getOfferSignature(offer) {
  if (!offer || typeof offer !== "object") return "";
  if (offer.offerKey) return String(offer.offerKey);
  return [
    offer.co_ies ?? "",
    offer.co_curso ?? "",
    offer.ies_sigla ?? "",
    offer.campus ?? "",
    offer.turno ?? "",
  ].join("|");
}

function getOfferMargin(offer) {
  if (!offer || typeof offer !== "object") return null;
  if (offer.melhor_margem_corte !== null && offer.melhor_margem_corte !== undefined) {
    const num = Number(offer.melhor_margem_corte);
    return Number.isFinite(num) ? num : null;
  }
  return null;
}

export function avaliarEstrategiaDuasOpcoes(opcao1, opcao2) {
  if (!opcao1 || !opcao2) {
    return {
      perfil_estrategia: "incompleta",
      risco_lista_espera: false,
      alerta_ordem: false,
      resumo:
        "Fixe uma 1ª e uma 2ª opção para comparar notas ponderadas, margens de corte e a regra da Lista de Espera.",
      recomendacoes: [
        "Use a 1ª opção para sua prioridade principal e avalie com cuidado se deseja concorrer em uma 2ª opção.",
      ],
    };
  }

  const sig1 = getOfferSignature(opcao1);
  const sig2 = getOfferSignature(opcao2);
  if (sig1 && sig1 === sig2) {
    return {
      perfil_estrategia: "duplicada",
      risco_lista_espera: false,
      alerta_ordem: true,
      resumo:
        "As duas opções apontam para a mesma oferta de curso, campus e turno. No SISU oficial, escolha ofertas distintas.",
      recomendacoes: [
        "Selecione uma oferta diferente para a 2ª opção ou mantenha apenas uma inscrição confirmada no portal.",
      ],
    };
  }

  const elig1 = opcao1.elegivel_minimos !== false;
  const elig2 = opcao2.elegivel_minimos !== false;
  if (!elig1 && !elig2) {
    return {
      perfil_estrategia: "inelegivel",
      risco_lista_espera: false,
      alerta_ordem: false,
      resumo:
        "Nenhuma das duas opções fixadas atinge as notas mínimas exigidas pelas instituições.",
      recomendacoes: [
        "Filtre ofertas com 'Ocultar ofertas em que nenhuma edição atinge as notas mínimas' para encontrar opções válidas.",
      ],
    };
  }

  const m1 = getOfferMargin(opcao1);
  const m2 = getOfferMargin(opcao2);
  const recs = [];
  let perfil = "equilibrada";
  let riscoEspera = false;
  let alertaOrdem = false;
  let resumo = "";

  if (!elig1 && elig2 && m2 !== null && m2 >= 0) {
    perfil = "equilibrada";
    riscoEspera = true;
    alertaOrdem = true;
    resumo =
      "A 1ª opção não cumpre mínimos, mas a 2ª supera o corte: atenção máxima à regra da Lista de Espera.";
    recs.push(
      "No SISU, ser selecionado na chamada regular em qualquer uma das duas opções impede participar da Lista de Espera da outra.",
    );
  } else if (elig1 && elig2 && m1 !== null && m2 !== null && m1 >= 0 && m2 >= 0) {
    perfil = "conservadora_risco_espera";
    riscoEspera = true;
    resumo =
      "Ambas as opções superam o último corte histórico. Se passar na 2ª opção na chamada regular, você NÃO poderá ir para a Lista de Espera da 1ª.";
    recs.push(
      "Só mantenha uma 2ª opção acima do corte se aceitar matricular-se nela caso a nota de corte da 1ª opção suba durante o período de inscrições.",
    );
  } else if (elig1 && elig2 && m1 !== null && m1 < 0 && m2 !== null && m2 >= 0) {
    perfil = "equilibrada";
    riscoEspera = true;
    resumo =
      "Estratégia mista (1ª opção mais disputada + 2ª opção como garantia): cuidado com a trava da Lista de Espera do MEC.";
    recs.push(
      "Regra oficial MEC: se for pré-selecionado na 2ª opção, você fica automaticamente impedido de disputar a Lista de Espera da 1ª opção.",
      "Se preferir apostar tudo na Lista de Espera da 1ª opção, reavalie manter uma 2ª opção garantida.",
    );
  } else if (elig1 && m1 !== null && m1 >= 0 && (m2 === null || m2 < 0 || !elig2)) {
    perfil = "equilibrada";
    riscoEspera = false;
    alertaOrdem = m2 !== null && m2 < m1 - 30;
    resumo =
      "A 1ª opção tem margem positiva em relação ao último corte histórico e concentra sua chance principal na chamada regular.";
    recs.push(
      "Se houver convocação na 1ª opção, a 2ª opção é automaticamente desconsiderada pela regra oficial.",
    );
  } else {
    perfil = "ambiciosa_dupla";
    riscoEspera = false;
    resumo =
      "Ambas as opções estão abaixo do último corte histórico (ou sem corte comparável): cenário propício para disputar a Lista de Espera.";
    recs.push(
      "Caso não seja chamado em nenhuma das duas opções na chamada regular, o MEC permite manifestar interesse na Lista de Espera de apenas UM dos cursos escolhidos.",
    );
    if (m1 !== null && m2 !== null && m2 > m1 + 15) {
      alertaOrdem = true;
      recs.push(
        "A 2ª opção tem margem significativamente maior que a 1ª; confirme se a ordem de preferência reflete qual curso você realmente prioriza.",
      );
    }
  }

  return {
    perfil_estrategia: perfil,
    risco_lista_espera: riscoEspera,
    alerta_ordem: alertaOrdem,
    resumo,
    recomendacoes: recs,
  };
}

export const NON_SISU_IES_GUIDE = [
  {
    sigla: "USP",
    nome: "Universidade de São Paulo (FUVEST)",
    processo: "ENEM-USP 2027 (FUVEST)",
    resumo:
      "1.500 vagas próprias com a nota do ENEM 2026 (inscrições de 08/12/2026 a 08/01/2027, taxa de R$ 50). Não participa do SISU.",
    url: "https://www.fuvest.br/enem-usp/",
    aliases: ["usp", "fuvest", "enem usp", "universidade de sao paulo"],
  },
  {
    sigla: "UNICAMP",
    nome: "Universidade Estadual de Campinas (COMVEST)",
    processo: "ENEM-Unicamp 2027 (COMVEST)",
    resumo:
      "431 vagas em edital próprio pela COMVEST com nota do ENEM (inscrições próprias antecipadas). Não participa do SISU.",
    url: "https://www.comvest.unicamp.br/",
    aliases: ["unicamp", "comvest", "enem unicamp", "universidade estadual de campinas"],
  },
  {
    sigla: "UNESP",
    nome: "Universidade Estadual Paulista (VUNESP)",
    processo: "Unesp-Enem 2027 (VUNESP)",
    resumo:
      "726 vagas próprias aceitando notas do ENEM 2025 ou 2026 (inscrições de 23/11/2026 a 14/01/2027). Não participa do SISU.",
    url: "https://vestibular.unesp.br/",
    aliases: ["unesp", "vunesp", "unesp enem", "enem unesp", "universidade estadual paulista"],
  },
  {
    sigla: "UERJ",
    nome: "Universidade do Estado do Rio de Janeiro",
    processo: "Vestibular Estadual & Editais ENEM UERJ",
    resumo:
      "Ingresso por Vestibular Estadual e editais próprios via nota do ENEM. Não participa do SISU.",
    url: "https://www.vestibular.uerj.br/",
    aliases: ["uerj", "universidade do estado do rio de janeiro"],
  },
  {
    sigla: "UnB",
    nome: "Universidade de Brasília (Cebraspe)",
    processo: "Acesso Enem UnB",
    resumo:
      "Seleção própria e gratuita organizada pelo Cebraspe para ingresso via nota do ENEM (fora do SISU).",
    url: "https://saa.unb.br/acesso-enem-unb/",
    aliases: ["unb", "universidade de brasilia", "acesso enem unb"],
  },
  {
    sigla: "UFPA",
    nome: "Universidade Federal do Pará (CEPS)",
    processo: "Processo Seletivo UFPA (PS UFPA)",
    resumo:
      "Seleção própria organizada pelo CEPS/UFPA utilizando a nota do ENEM (fora do SISU).",
    url: "https://www.ceps.ufpa.br/",
    aliases: ["ufpa", "universidade federal do para", "ps ufpa"],
  },
  {
    sigla: "FATEC",
    nome: "Faculdades de Tecnologia do Estado de SP (Centro Paula Souza)",
    processo: "Vestibular FATEC & Provão Paulista",
    resumo:
      "Seleção própria pelo Centro Paula Souza (vestibular semestral com aproveitamento do ENEM conforme edital e Provão Paulista). Não participa do SISU.",
    url: "https://vestibular.fatec.sp.gov.br/",
    aliases: ["fatec", "fatecs", "centro paula souza"],
  },
];

function normalizeMatchTokens(value) {
  return foldText(value)
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

export function detectarIesForaDoSisu(iesBusca) {
  const norm = normalizeMatchTokens(iesBusca);
  if (!norm) return [];
  const padded = ` ${norm} `;
  return NON_SISU_IES_GUIDE.filter((entry) =>
    entry.aliases.some((alias) => padded.includes(` ${alias} `)),
  );
}

