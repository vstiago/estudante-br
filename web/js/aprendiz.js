/**
 * Calculadora determinística dos direitos do Jovem Aprendiz (Lei nº 10.097/2000 / CLT arts. 428-433).
 * Paridade 100% com src/estudante_br/direitos/aprendiz.py.
 */

import {
  AVISO_LEGAL_TRABALHO,
  formatBRL,
  mul3RoundHalfUp,
  mulRoundHalfUp,
  quantizeBRL,
} from "./money.js";

export function calcularDireitosAprendiz(entrada, params) {
  const competencia = params.meta.competencia;
  const ap = params.aprendiz;
  const idade = Number(entrada.idade || 16);
  const pcd = Boolean(entrada.pcd);
  const concluiuEf = entrada.concluiu_ensino_fundamental !== false;
  const horasDia = Number(entrada.horas_dia || 6);
  const horasSemana = Number(entrada.horas_semana || 30);
  const salHoraInf =
    entrada.salario_hora_informado !== null &&
    entrada.salario_hora_informado !== undefined &&
    entrada.salario_hora_informado !== ""
      ? Number(entrada.salario_hora_informado)
      : null;
  const salMensalInf =
    entrada.salario_mensal_informado !== null &&
    entrada.salario_mensal_informado !== undefined &&
    entrada.salario_mensal_informado !== ""
      ? Number(entrada.salario_mensal_informado)
      : null;
  const meses = Math.max(1, Number(entrada.meses_contrato || 12));
  const recBpc = Boolean(entrada.familia_recebe_bpc);
  const recPbf = Boolean(entrada.familia_recebe_bolsa_familia);

  const motivos = [];
  if (idade < Number(ap.idade_minima)) {
    motivos.push(
      `Idade (${idade} anos) abaixo do mínimo constitucional de ${ap.idade_minima} anos (CLT art. 428).`,
    );
  } else if (idade > Number(ap.idade_maxima) && !pcd) {
    motivos.push(
      `Idade (${idade} anos) excede o teto geral de ${ap.idade_maxima} anos (teto não aplicável a aprendiz com deficiência — CLT art. 428, § 5º).`,
    );
  }

  const duracaoConforme = pcd || meses <= Number(ap.duracao_maxima_meses);
  if (!duracaoConforme) {
    motivos.push(
      `Contrato de ${meses} meses ultrapassa o prazo máximo de ${ap.duracao_maxima_meses} meses (exceção para PcD — CLT art. 428, § 3º).`,
    );
  }

  const limiteDia = concluiuEf ? Number(ap.horas_dia_ef_completo) : Number(ap.horas_dia_padrao);
  const jornadaConforme = horasDia <= limiteDia && horasSemana <= limiteDia * 6;

  const salarioHoraMinimo = quantizeBRL(params.salario_minimo.horario);
  const salarioMensalPiso = mul3RoundHalfUp(
    params.salario_minimo.horario,
    horasSemana,
    ap.semanas_mes_dsr,
    2,
  );

  let salarioConforme = true;
  if (salHoraInf !== null && salHoraInf < salarioHoraMinimo) {
    salarioConforme = false;
  }
  if (salMensalInf !== null && salMensalInf < salarioMensalPiso) {
    salarioConforme = false;
  }

  let baseRemuneracao;
  if (salMensalInf !== null) {
    baseRemuneracao = quantizeBRL(salMensalInf);
  } else if (salHoraInf !== null) {
    baseRemuneracao = mul3RoundHalfUp(salHoraInf, horasSemana, ap.semanas_mes_dsr, 2);
  } else {
    baseRemuneracao = salarioMensalPiso;
  }

  const fgtsMensal = mulRoundHalfUp(baseRemuneracao, ap.fgts_aliquota, 2);
  const fgtsTotal = mulRoundHalfUp(fgtsMensal, meses, 2);
  const feriasEscolares = idade < 18;

  const impactoBpc =
    "No BPC/LOAS (Lei nº 8.742/1993, art. 20, § 9º e art. 21-A, § 2º), a remuneração do contrato de aprendizagem NÃO entra no cálculo da renda familiar per capita de outro beneficiário da casa, e o próprio jovem PcD titular do BPC pode acumular BPC + salário de aprendiz por até 2 anos (24 meses).";
  const impactoPbf =
    "No Programa Bolsa Família (Lei nº 14.601/2023), em dezembro de 2026 a remuneração de jovem aprendiz AINDA compõe a renda familiar per capita (o PL nº 3.175/2026 para excluí-la segue em tramitação). Caso a per capita ultrapasse R$ 218,00 (até R$ 706,00), a família entra na Regra de Proteção (mantém 50% do benefício e tem 36 meses de Retorno Garantido — Decreto nº 12.064/2024, art. 33).";

  const alertas = [];
  if (params.meta.provisional && params.meta.nota_provisoria) {
    alertas.push(`Parâmetros provisórios (${competencia}): ${params.meta.nota_provisoria}`);
  }
  if (!jornadaConforme) {
    alertas.push(
      `Jornada informada (${horasDia}h/dia) excede o limite de ${limiteDia}h/dia (CLT art. 432). São proibidas prorrogação (horas extras) e compensação de jornada.`,
    );
  }
  if (!salarioConforme) {
    alertas.push(
      `Remuneração informada abaixo do piso mínimo nacional (${formatBRL(salarioHoraMinimo)}/h ou piso mensal estimado de ${formatBRL(salarioMensalPiso)} considerando DSR). Verifique também piso estadual ou CCT mais favorável.`,
    );
  }
  if (feriasEscolares) {
    alertas.push(
      "Para aprendiz menor de 18 anos, as férias devem coincidir obrigatoriamente com as férias escolares (CLT art. 136, § 2º).",
    );
  }
  if (recBpc) alertas.push(impactoBpc);
  if (recPbf) alertas.push(impactoPbf);
  alertas.push(
    "O contrato de aprendizagem é vínculo CLT especial com registro em CTPS digital, 13º salário, férias + 1/3, vale-transporte, INSS e FGTS reduzido para 2%.",
  );

  const citacoesLegais = [
    {
      norma: "CLT (redação Lei nº 10.097/2000)",
      dispositivo: "arts. 428 a 433 e art. 136, § 2º",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/decreto-lei/del5452compilado.htm",
      resumo:
        "Define contrato de aprendizagem (14-24 anos ou PcD sem teto), salário mínimo-hora, jornada máxima de 6h/8h sem horas extras e férias escolares para menores de 18.",
    },
    {
      norma: "Lei nº 8.036/1990 (incluído pela Lei nº 10.097/2000)",
      dispositivo: "art. 15, § 7º",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/leis/l8036compilada.htm",
      resumo: "Fixa em 2% a alíquota de depósito do FGTS para contratos de aprendizagem.",
    },
    {
      norma: "Lei nº 8.742/1993 (LOAS) e Lei nº 14.601/2023 (Bolsa Família)",
      dispositivo: "art. 20, § 9º e art. 21-A, § 2º da LOAS; arts. 4º e 6º da Lei nº 14.601",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/leis/l8742.htm",
      resumo:
        "Exclui renda de aprendizagem do BPC e permite acúmulo por 2 anos para PcD; no Bolsa Família aplica-se a Regra de Proteção caso a per capita suba.",
    },
  ];

  return {
    competencia,
    parametros_provisorios: Boolean(params.meta.provisional),
    elegivel: motivos.length === 0,
    motivos_inelegibilidade: motivos,
    limite_horas_dia: limiteDia,
    jornada_conforme: jornadaConforme,
    duracao_conforme: duracaoConforme,
    salario_hora_minimo: salarioHoraMinimo,
    salario_mensal_piso_estimado: salarioMensalPiso,
    salario_conforme: salarioConforme,
    fgts_aliquota: Number(ap.fgts_aliquota),
    fgts_mensal_estimado: fgtsMensal,
    fgts_total_contrato_estimado: fgtsTotal,
    ferias_coincidentes_escolares_obrigatorio: feriasEscolares,
    impacto_bpc: impactoBpc,
    impacto_bolsa_familia: impactoPbf,
    alertas,
    citacoes_legais: citacoesLegais,
    aviso_legal: AVISO_LEGAL_TRABALHO,
  };
}
