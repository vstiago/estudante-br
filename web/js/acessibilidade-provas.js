/**
 * Guia determinístico de Atendimento Especializado em Provas.
 * Paridade 100% com src/estudante_br/direitos/acessibilidade_provas.py.
 */

import { AVISO_LEGAL } from "./money.js";

const VALID_EXAMES = new Set(["enem", "vestibular_publico", "concurso_publico"]);

const RECURSOS_MAP = {
  baixa_visao_ou_cegueira: [
    [
      "Prova ampliada (fonte 18), superampliada (fonte 24) ou em Braille",
      "Auxílio ledor e transcritor (ou leitor de tela compatível)",
      "Tempo adicional de até 60 minutos por dia de prova (mediante laudo)",
    ],
    ["Laudo/relatório profissional assinado com CRM/registro e validade dentro do edital"],
  ],
  surdez_ou_deficiencia_auditiva: [
    [
      "Videoprova em Libras (quando prevista no edital, ex.: ENEM) ou intérprete de Libras",
      "Leitura labial ou sala reservada com orientação visual",
      "Tempo adicional de até 60 minutos por dia de prova (mediante laudo)",
    ],
    ["Laudo ou exame audiométrico/relatório médico conforme exigido pelo edital"],
  ],
  tdah_dislexia_ou_autismo: [
    [
      "Tempo adicional de até 60 minutos por dia de prova",
      "Sala individual ou com menor estímulo sensorial (quando indicado)",
      "Auxílio ledor/transcritor e correção diferenciada (quando prevista na norma)",
    ],
    ["Laudo/relatório técnico assinado por profissional habilitado com descrição da necessidade"],
  ],
  deficiencia_fisica_mobilidade: [
    [
      "Sala de fácil acesso e mobiliário acessível",
      "Auxílio para manuseio/transcrição de cartão-resposta se houver limitação motora",
      "Tempo adicional de até 60 minutos quando justificado funcionalmente",
    ],
    ["Documento comprobatório de necessidade de adaptação arquitetônica/funcional"],
  ],
  lactante: [
    [
      "Acompanhante maior de idade para guarda do bebê em sala reservada",
      "Direito de amamentar a cada 2 horas por até 30 minutos (Lei nº 13.872/2019)",
      "Compensação integral do tempo despendido na amamentação ao final da prova",
    ],
    ["Certidão de nascimento da criança (sem necessidade de anexar dados sensíveis extras)"],
  ],
  sabatista: [
    [
      "Atendimento em horário alternativo respeitando guarda religiosa (Lei nº 13.796/2019)",
      "Ingresso no local no horário regular e realização da prova após o pôr do sol",
    ],
    ["Declaração da instituição religiosa conforme prazo do edital (quando solicitada)"],
  ],
  nome_social: [
    [
      "Identificação pelo nome social na lista de chamada, sala e materiais de prova",
      "Tratamento compatível com a identidade de gênero (Decreto nº 8.727/2016)",
    ],
    ["Solicitação formal na inscrição dentro do prazo previsto no edital"],
  ],
  gestante_ou_idoso: [
    [
      "Sala de fácil acesso, prioridade no atendimento e mobiliário confortável",
      "Acesso facilitado a sanitários e água durante o exame",
    ],
    ["Autodeclaração ou comprovante de idade/gestação conforme regras do edital"],
  ],
};

export function consultarAcessibilidadeProvas(entrada) {
  const exame = String(entrada.exame || "enem");
  if (!VALID_EXAMES.has(exame)) {
    throw new Error(`Tipo de exame inválido: '${exame}'.`);
  }
  const condicoes = Array.isArray(entrada.condicoes) ? entrada.condicoes : [];
  const indeferido = Boolean(entrada.teve_pedido_indeferido);

  const recursos = [];
  const checklist = [];
  const alertas = [];

  for (const cond of condicoes) {
    if (!Object.prototype.hasOwnProperty.call(RECURSOS_MAP, cond)) {
      throw new Error(`Condição de atendimento inválida: '${cond}'.`);
    }
    const pair = RECURSOS_MAP[cond];
    for (const r of pair[0]) {
      if (!recursos.includes(r)) recursos.push(r);
    }
    for (const d of pair[1]) {
      if (!checklist.includes(d)) checklist.push(d);
    }
  }

  if (condicoes.length === 0) {
    alertas.push("Selecione ao menos uma condição para listar recursos garantidos e checklist.");
  }
  if (indeferido) {
    alertas.push(
      "Atenção ao prazo curto de recurso administrativo (geralmente 2 a 5 dias úteis após a divulgação do resultado preliminar de atendimento especializado).",
    );
  }

  const fundamentos = ["LBI (Lei nº 13.146/2015)"];
  if (condicoes.includes("lactante")) fundamentos.push("Lei nº 13.872/2019 (lactantes)");
  if (condicoes.includes("sabatista")) fundamentos.push("Lei nº 13.796/2019 (guarda religiosa)");
  if (condicoes.includes("nome_social")) fundamentos.push("Decreto nº 8.727/2016 (nome social)");

  return {
    exame,
    recursos_garantidos: recursos,
    checklist_documental_anonimo: checklist,
    texto_recurso_administrativo: `Apresento recurso administrativo contra o indeferimento do pedido de atendimento especializado, requerendo a concessão integral dos recursos de acessibilidade solicitados na inscrição, nos termos de: ${fundamentos.join(", ")}.`,
    alertas,
    citacoes_legais: [
      {
        norma: "LBI (Lei nº 13.146/2015)",
        dispositivo: "arts. 27, 28 e 30 (acessibilidade e tempo adicional em processos seletivos)",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2015/lei/l13146.htm",
      },
      {
        norma: "Lei nº 13.872/2019",
        dispositivo: "direito à amamentação e compensação de tempo em concursos",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2019/lei/l13872.htm",
      },
      {
        norma: "Lei nº 13.796/2019",
        dispositivo: "prestações alternativas por escusa de consciência religiosa",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2019/lei/l13796.htm",
      },
    ],
    aviso_legal: AVISO_LEGAL,
  };
}
