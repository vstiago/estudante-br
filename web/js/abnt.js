/**
 * Gerador e validador determinístico ABNT offline (NBR 6023:2018, 10520:2023 e 14724).
 * Paridade 100% com src/estudante_br/graduacao/abnt.py.
 */

import { AVISO_LEGAL } from "./money.js";

const PAREN_UPPER_RE = /\(([A-ZÀ-Ý]{3,}(?:[;\s]+[A-ZÀ-Ý]{2,})*),\s*(\d{4})/g;
const ET_AL_NO_DOT_RE = /\bet\s+al\b(?!\.)/;
const DIRECT_QUOTE_RE = /["\u201c][^"\u201d]{15,}["\u201d]/;
const PAGE_REF_RE = /\bp\.\s*\d+/i;

const CHECKLIST_NBR_14724 = [
  "Pré-textual: Capa (obrigatório)",
  "Pré-textual: Folha de rosto (obrigatório)",
  "Pré-textual: Folha de aprovação (obrigatório para TCC/dissertação/tese)",
  "Pré-textual: Resumo em língua vernácula e em língua estrangeira (obrigatório)",
  "Pré-textual: Sumário (obrigatório)",
  "Textual: Introdução, Desenvolvimento e Conclusão (obrigatórios)",
  "Pós-textual: Referências conforme NBR 6023:2018 (obrigatório)",
  "Pós-textual: Apêndices e Anexos (opcionais)",
];

function extrairAutorCitacao2023(autoria) {
  const raw = String(autoria || "").trim();
  if (!raw) return "Autor";
  const base = raw.split(",")[0].split(";")[0].trim();
  if (!base) return "Autor";
  return base[0].toUpperCase() + base.slice(1).toLowerCase();
}

function capitalizarAutoresParenteses(grp) {
  return grp
    .split(";")
    .map((p) => {
      const s = p.trim();
      return s ? s[0].toUpperCase() + s.slice(1).toLowerCase() : "";
    })
    .join("; ");
}

export function gerarEValidarAbnt(entrada) {
  const tipoObra = String(entrada.tipo_obra || "livro");
  const autoria = String(entrada.autoria || "").trim();
  let autorRef = autoria.toUpperCase();
  if (!autorRef.endsWith(".")) autorRef = `${autorRef}.`;

  let tituloFull = String(entrada.titulo_obra || "").trim();
  const subtitulo = entrada.subtitulo ? String(entrada.subtitulo).trim() : "";
  if (subtitulo) tituloFull = `${tituloFull}: ${subtitulo}`;

  const local = (entrada.local_publicacao ? String(entrada.local_publicacao).trim() : "") || "S. l.";
  const editora = (entrada.editora ? String(entrada.editora).trim() : "") || "s. n.";
  const ano = String(entrada.ano_publicacao || "").trim();

  let ref = "";
  if (tipoObra === "legislacao") {
    ref = `${autorRef} ${tituloFull}. ${local}, ${ano}.`;
  } else if (tipoObra === "site") {
    ref = `${autorRef} ${tituloFull}. ${ano}.`;
  } else if (tipoObra === "artigo") {
    ref = `${autorRef} ${tituloFull}. ${editora}, ${ano}.`;
  } else if (tipoObra === "tcc") {
    ref = `${autorRef} ${tituloFull}. ${ano}. Trabalho de Conclusão de Curso — ${editora}, ${local}, ${ano}.`;
  } else {
    ref = `${autorRef} ${tituloFull}. ${local}: ${editora}, ${ano}.`;
  }

  const urlAcesso = entrada.url_acesso ? String(entrada.url_acesso).trim() : "";
  const dataAcesso = entrada.data_acesso ? String(entrada.data_acesso).trim() : "";
  if (urlAcesso) {
    ref = `${ref} Disponível em: ${urlAcesso}.`;
    if (dataAcesso) {
      ref = `${ref} Acesso em: ${dataAcesso}.`;
    }
  }

  const cit2023 = `(${extrairAutorCitacao2023(autoria)}, ${ano})`;
  const alertas = [];
  let valida = null;
  const citTexto = entrada.citacao_texto ? String(entrada.citacao_texto).trim() : "";

  if (citTexto) {
    for (const m of citTexto.matchAll(PAREN_UPPER_RE)) {
      const grp = m[1];
      const y = m[2];
      const sugerido = capitalizarAutoresParenteses(grp);
      alertas.push(
        `NBR 10520:2023: substitua (${grp}, ${y}) por (${sugerido}, ${y}) (fim da caixa alta obrigatória para sobrenomes entre parênteses).`,
      );
    }
    if (ET_AL_NO_DOT_RE.test(citTexto)) {
      alertas.push("Use ponto final na expressão 'et al.'.");
    }
    if (DIRECT_QUOTE_RE.test(citTexto) && !PAGE_REF_RE.test(citTexto)) {
      alertas.push(
        "Citação direta entre aspas identificada sem indicação de página (ex.: p. 15).",
      );
    }
    valida = alertas.length === 0;
  }

  return {
    tipo_obra: tipoObra,
    referencia_formatada: ref,
    citacao_parenteses_2023: cit2023,
    citacao_valida_nbr_10520_2023: valida,
    alertas_citacao: alertas,
    checklist_tcc_nbr_14724: [...CHECKLIST_NBR_14724],
    citacoes_legais: [
      {
        norma: "ABNT NBR 6023:2018",
        dispositivo: "Informação e documentação — Referências",
        url_oficial: "https://www.abnt.org.br/",
      },
      {
        norma: "ABNT NBR 10520:2023",
        dispositivo: "Citações em documentos (inicial maiúscula entre parênteses)",
        url_oficial: "https://www.abnt.org.br/",
      },
      {
        norma: "ABNT NBR 14724",
        dispositivo: "Trabalhos acadêmicos — Apresentação",
        url_oficial: "https://www.abnt.org.br/",
      },
    ],
    aviso_legal: AVISO_LEGAL,
  };
}
