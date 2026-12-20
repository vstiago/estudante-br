/**
 * Direito à vaga em creche (Tema 548 STF), transporte escolar (PNATE) e merenda (PNAE).
 * Paridade 100% com src/estudante_br/basica/creche_transporte.py.
 */

import { AVISO_LEGAL_BASICA } from "./money.js";

export function avaliarCrecheTransporteMerenda(entrada) {
  const idade = Number(entrada.idade_anos ?? 3);
  if (!Number.isInteger(idade) || idade < 0 || idade > 18) {
    throw new Error("Idade deve ser um número inteiro entre 0 e 18 anos.");
  }
  const zona = String(entrada.zona_residencia || "urbana");
  if (zona !== "urbana" && zona !== "rural") {
    throw new Error(`Zona de residência inválida: '${zona}'.`);
  }
  const distKm = Number(entrada.distancia_escola_km ?? 0);
  if (!Number.isFinite(distKm) || distKm < 0 || distKm > 200) {
    throw new Error("Distância até a escola deve estar entre 0 e 200 km.");
  }
  const fila = Boolean(entrada.negativa_ou_fila_creche);
  const necAlim = Boolean(entrada.necessidade_alimentar_especial);
  const redePub = entrada.rede_publica === undefined ? true : Boolean(entrada.rede_publica);

  let etapa = "EJA / Educação de Jovens e Adultos";
  if (idade <= 3) etapa = "Creche (0 a 3 anos)";
  else if (idade <= 5) etapa = "Pré-escola (4 a 5 anos - obrigatória)";
  else if (idade <= 14) etapa = "Ensino Fundamental (obrigatório)";
  else if (idade <= 17) etapa = "Ensino Médio (obrigatório)";

  const vagaImediata = redePub && idade <= 5;
  const transporteOk = redePub && (zona === "rural" || distKm >= 2);
  const alimentacaoOk = redePub && necAlim;

  const alertas = [];
  if (vagaImediata) {
    alertas.push(
      "Tema 548 do STF (RE 1.008.166): o poder público tem dever constitucional imediato de assegurar vaga em creche e pré-escola, sem alegação genérica de fila de espera.",
    );
  }
  if (fila) {
    alertas.push(
      "Em caso de negativa ou fila indefinida, solicite certidão/protocolo por escrito e procure Conselho Tutelar, Defensoria Pública ou Ministério Público Estadual.",
    );
  }
  if (transporteOk) {
    alertas.push(
      "Transporte escolar público gratuito garantido (LDB art. 4º, VIII / PNATE) em virtude da zona rural ou distância igual ou superior a 2 km.",
    );
  }
  if (alimentacaoOk) {
    alertas.push(
      "PNAE (Lei nº 11.947/2009 e Lei nº 12.982/2014): direito a cardápio escolar adaptado mediante laudo ou prescrição nutricional.",
    );
  }
  if (!redePub) {
    alertas.push(
      "PNATE e PNAE aplicam-se à rede pública; na rede privada aplicam-se o contrato educacional e o Código de Defesa do Consumidor.",
    );
  }

  const baseLegal =
    idade <= 5
      ? "Constituição Federal (art. 208), LDB (art. 4º, VIII) e Tema 548 do STF"
      : "Constituição Federal (art. 208) e LDB (art. 4º, VIII)";

  return {
    etapa_faixa: etapa,
    direito_vaga_imediata: vagaImediata,
    direito_transporte_gratuito: transporteOk,
    direito_alimentacao_adaptada: alimentacaoOk,
    texto_protocolo_sugerido: `Com fundamento na ${baseLegal}, solicito providências referentes à faixa '${etapa}', incluindo garantia de vaga em unidade próxima à residência, transporte escolar gratuito (quando aplicável) e alimentação adaptada às necessidades nutricionais.`,
    alertas,
    citacoes_legais: [
      {
        norma: "STF Tema 548 (RE 1.008.166)",
        dispositivo: "autoaplicabilidade do direito à vaga em creche e pré-escola",
        url_oficial: "https://portal.stf.jus.br/",
      },
      {
        norma: "LDB (Lei nº 9.394/1996)",
        dispositivo: "art. 4º, VIII (transporte escolar gratuito)",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/leis/l9394.htm",
      },
      {
        norma: "PNAE (Lei nº 11.947/2009 e Lei nº 12.982/2014)",
        dispositivo: "alimentação escolar e cardápio adaptado",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2007-2010/2009/lei/l11947.htm",
      },
    ],
    aviso_legal: AVISO_LEGAL_BASICA,
  };
}
