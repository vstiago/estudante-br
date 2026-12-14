/**
 * Consultor determinístico de Meia-Entrada (Lei nº 12.933/2013), ID Jovem e Passe Livre local.
 * Paridade 100% com src/estudante_br/direitos/meia_entrada.py.
 */

import { AVISO_LEGAL_TRABALHO, formatBRL, quantizeBRL, tetoEmSM } from "./money.js";

const NIVEIS_REGULARES_LDB = new Set([
  "infantil",
  "fundamental",
  "medio",
  "tecnico",
  "graduacao",
  "pos_graduacao",
]);

export function consultarMeiaEntradaEPasseLivre(entrada, params, passeLivreGuia) {
  const competencia = params.meta.competencia;
  const me = params.meia_entrada;
  const nivel = entrada.nivel_ensino || "graduacao";
  const modalidadeEnsino = entrada.modalidade_ensino || "presencial";
  const matriculaAtiva = entrada.matricula_ativa !== false;
  const idade = Number(entrada.idade || 20);
  const cadunicoAtivo = Boolean(entrada.cadunico_ativo);
  const rendaTotal =
    entrada.renda_familiar_total_mensal !== null &&
    entrada.renda_familiar_total_mensal !== undefined &&
    entrada.renda_familiar_total_mensal !== ""
      ? Number(entrada.renda_familiar_total_mensal)
      : null;
  const pcd = Boolean(entrada.pcd);
  const ufRaw = entrada.uf ? String(entrada.uf).trim().toUpperCase() : null;
  const dataRef = entrada.data_referencia ? String(entrada.data_referencia).trim() : null;

  const direitoEstudante = matriculaAtiva && NIVEIS_REGULARES_LDB.has(nivel);
  const tetoIdJovem = tetoEmSM(params, me.id_jovem_teto_renda_familiar_sm);
  const elegivelIdJovem =
    idade >= Number(me.id_jovem_idade_minima) &&
    idade <= Number(me.id_jovem_idade_maxima) &&
    cadunicoAtivo &&
    rendaTotal !== null &&
    rendaTotal <= tetoIdJovem;

  const direitoPcd = pcd;
  const elegivelGeral = direitoEstudante || elegivelIdJovem || direitoPcd;

  let validadeCie = null;
  if (direitoEstudante) {
    const refYear = dataRef
      ? Number(dataRef.slice(0, 4))
      : Number(String(params.meta.vigencia_inicio).slice(0, 4));
    const mm = String(me.cie_validade_mes).padStart(2, "0");
    const dd = String(me.cie_validade_dia).padStart(2, "0");
    validadeCie = `${refYear + 1}-${mm}-${dd}`;
  }

  let passeLivreLocal = null;
  if (ufRaw && passeLivreGuia && Array.isArray(passeLivreGuia.estados)) {
    passeLivreLocal =
      passeLivreGuia.estados.find((item) => String(item.uf).toUpperCase() === ufRaw) || null;
  }

  const notaPasseLivre =
    "Não existe lei federal unificada de Passe Livre Estudantil no transporte coletivo urbano " +
    "ou intermunicipal metropolitano; cada Estado, Distrito Federal e Município define regras, " +
    "faixas de renda e cotas próprias.";

  const alertas = [];
  if (params.meta.provisional && params.meta.nota_provisoria) {
    alertas.push(`Parâmetros provisórios (${competencia}): ${params.meta.nota_provisoria}`);
  }
  if (nivel === "curso_livre_ou_idiomas" || nivel === "pre_vestibular_isolado") {
    alertas.push(
      "Cursos livres, idiomas e pré-vestibulares isolados NÃO dão direito à Carteira de Identificação Estudantil (CIE/DNE) nem à meia-entrada da Lei nº 12.933/2013.",
    );
  }
  if (direitoEstudante && modalidadeEnsino === "ead") {
    alertas.push(
      "Estudantes de cursos regulares na modalidade EaD (técnico, graduação ou pós-graduação) têm o mesmo direito à CIE/DNE e meia-entrada em eventos presenciais que os de ensino presencial.",
    );
  }
  if (elegivelIdJovem) {
    alertas.push(
      "Com a ID Jovem, você também tem isenção da taxa de emissão da CIE/DNE e direito a 2 vagas gratuitas + 2 vagas com 50% de desconto no transporte interestadual convencional (Decreto nº 8.537/2015; taxas de embarque/pedágio cobradas à parte).",
    );
  } else if (
    idade >= Number(me.id_jovem_idade_minima) &&
    idade <= Number(me.id_jovem_idade_maxima) &&
    !cadunicoAtivo
  ) {
    alertas.push(
      `Jovens de 15 a 29 anos com renda familiar total <= 2 SM (${formatBRL(tetoIdJovem)}) podem obter a ID Jovem gratuita ao cadastrar ou atualizar a família no CadÚnico.`,
    );
  }
  if (ufRaw && !passeLivreLocal) {
    alertas.push(
      `A UF '${ufRaw}' não está detalhada no guia resumido; consulte a secretaria municipal de transportes ou órgão estadual de mobilidade local.`,
    );
  }

  const citacoesLegais = [
    {
      norma: "Lei nº 12.933/2013",
      dispositivo: "art. 1º, caput e §§ 2º, 6º, 8º, 9º e 10",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2011-2014/2013/lei/l12933.htm",
      resumo:
        "Garante meia-entrada (50%) em 40% dos ingressos para estudantes do ensino regular (Título V da LDB) com CIE/DNE válida até 31/03 do ano subsequente, PcD e jovens de baixa renda.",
    },
    {
      norma: "Decreto nº 8.537/2015 e Resolução ANTT nº 5.063/2016",
      dispositivo: "arts. 5º e 13 a 21 do Decreto; Estatuto da Juventude (Lei 12.852/2013)",
      url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2015/decreto/d8537.htm",
      resumo:
        "Regulamenta a ID Jovem (15-29 anos, CadÚnico, renda familiar total <= 2 SM) para meia-entrada e passagens interestaduais gratuitas/com desconto.",
    },
  ];

  return {
    competencia,
    parametros_provisorios: Boolean(params.meta.provisional),
    direito_meia_entrada_estudante: direitoEstudante,
    direito_meia_entrada_id_jovem: elegivelIdJovem,
    direito_meia_entrada_pcd: direitoPcd,
    elegivel_meia_entrada_geral: elegivelGeral,
    cota_ingressos_percentual: quantizeBRL(me.cota_ingressos_percentual),
    validade_cie_dne: validadeCie,
    direito_transporte_interestadual_id_jovem: elegivelIdJovem,
    passe_livre_local: passeLivreLocal,
    nota_passe_livre_competencia_local: notaPasseLivre,
    alertas,
    citacoes_legais: citacoesLegais,
    aviso_legal: AVISO_LEGAL_TRABALHO,
  };
}
