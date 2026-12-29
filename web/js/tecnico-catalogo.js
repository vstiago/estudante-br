/**
 * Consulta determinística offline ao catálogo Técnico Público (Rede Federal, ETEC e CNCT).
 * Descomprime ./data/tecnico-catalog.json.gz via DecompressionStream("gzip") sem backend.
 * Paridade 100% com src/estudante_br/tecnico/catalogo.py.
 */

import { loadVerifiedCatalogArtifact } from "./catalog-verified.js";
import { AVISO_LEGAL_CATALOGOS, foldText } from "./money.js";

const REDE_BY_CODE = {
  0: "federal",
  1: "etec",
  2: "estadual",
  3: "municipal",
};

const CODE_BY_REDE = {
  federal: 0,
  etec: 1,
  estadual: 2,
  municipal: 3,
};

const MOD_MASK_MAP = {
  integrado: 1,
  concomitante: 2,
  subsequente: 4,
  proeja: 8,
  normal: 16,
};

const MOD_LABELS = [
  [1, "Integrado ao Médio"],
  [2, "Concomitante"],
  [4, "Subsequente"],
  [8, "PROEJA"],
  [16, "Normal/Magistério"],
];

let _cachedTecnicoPromise = null;

export async function loadTecnicoCatalog(
  url = "./data/tecnico-catalog.json.gz",
  options = undefined,
) {
  if (!_cachedTecnicoPromise || url !== "./data/tecnico-catalog.json.gz" || options) {
    const loader = loadVerifiedCatalogArtifact(url, {
      manifestFilename: "tecnico-manifest.json",
      selectIntegrity: (m) => ({ sha256: m?.sha256, sizeBytes: m?.size_bytes }),
      label: "catálogo Técnico",
      manifestUrl: options?.manifestUrl,
      sha256: options?.sha256,
      sizeBytes: options?.sizeBytes,
      fetchImpl: options?.fetchImpl,
    });
    if (url !== "./data/tecnico-catalog.json.gz" || options) {
      return loader;
    }
    _cachedTecnicoPromise = loader.catch((err) => {
      _cachedTecnicoPromise = null;
      throw err;
    });
  }
  return _cachedTecnicoPromise;
}

function compareAscii(a, b) {
  return a < b ? -1 : a > b ? 1 : 0;
}

function decodeModalidades(mask) {
  const out = [];
  for (const [bit, label] of MOD_LABELS) {
    if ((mask & bit) !== 0) out.push(label);
  }
  return out;
}

function lookupEtecDemanda(curso, etecDemanda) {
  if (!etecDemanda || typeof etecDemanda !== "object") return [null, null];
  const cFold = foldText(curso);
  const exact = etecDemanda[cFold];
  if (exact && typeof exact === "object") {
    return [exact.faixa || null, exact.periodo || null];
  }
  const keys = Object.keys(etecDemanda).sort(compareAscii);
  for (const k of keys) {
    if (cFold.includes(k) || k.includes(cFold)) {
      const info = etecDemanda[k];
      return [info.faixa || null, info.periodo || null];
    }
  }
  return [null, null];
}

export function consultarCatalogoTecnico(entrada, catalog) {
  const t = catalog.tables;
  const tUfs = t.ufs || [];
  const tMuns = t.municipios || [];
  const tEscolas = t.escolas || [];
  const tEixos = t.eixos || [];
  const tCursos = t.cursos || [];
  const tConselhos = t.conselhos || [];
  const cursoConselho = t.curso_conselho || [];
  const etecDemanda = catalog.etec_demanda || {};

  const ufTarget = entrada.uf ? String(entrada.uf).trim().toUpperCase() : null;
  const munFold = entrada.municipio_busca ? foldText(entrada.municipio_busca) : null;
  const escFold = entrada.escola_busca ? foldText(entrada.escola_busca) : null;
  const curFold = entrada.curso_busca ? foldText(entrada.curso_busca) : null;
  const eixoFold = entrada.eixo_busca ? foldText(entrada.eixo_busca) : null;
  const redeTarget = CODE_BY_REDE[entrada.rede] ?? null;
  const modBitTarget = MOD_MASK_MAP[entrada.modalidade] ?? null;
  const limite = Math.max(1, Math.min(100, Number(entrada.limite || 20)));

  const ufIdxSet = new Set();
  if (ufTarget) {
    tUfs.forEach((v, i) => {
      if (v.toUpperCase() === ufTarget) ufIdxSet.add(i);
    });
  }
  const munIdxSet = new Set();
  if (munFold) {
    tMuns.forEach((v, i) => {
      if (foldText(v).includes(munFold)) munIdxSet.add(i);
    });
  }
  const escIdxSet = new Set();
  if (escFold) {
    tEscolas.forEach((v, i) => {
      if (foldText(v).includes(escFold)) escIdxSet.add(i);
    });
  }
  const curIdxSet = new Set();
  if (curFold) {
    tCursos.forEach((v, i) => {
      if (foldText(v).includes(curFold)) curIdxSet.add(i);
    });
  }
  const eixoIdxSet = new Set();
  if (eixoFold) {
    tEixos.forEach((v, i) => {
      if (foldText(v).includes(eixoFold)) eixoIdxSet.add(i);
    });
  }

  const citacoes = [
    {
      norma: "Catálogo Nacional de Cursos Técnicos (CNCT / MEC-CNE)",
      dispositivo: "Resolução CNE/CEB vigente (4ª ed. e atualização para 5ª ed.)",
      url_oficial:
        "https://www.gov.br/mec/pt-br/acesso-a-informacao/institucional/" +
        "estrutura-organizacional/orgaos-especificos-singulares/" +
        "secretaria-de-educacao-profissional/catalogos-nacionais-de-cursos/" +
        "catalogo-nacional-de-cursos-tecnicos-cntc",
      resumo:
        "Define eixos tecnológicos, denominações oficiais, cargas horárias mínimas " +
        "(800h, 1.000h e 1.200h) e referências de conselhos de classe.",
    },
    {
      norma: "Lei nº 11.892/2008 e Plataforma Nilo Peçanha / Censo Escolar INEP",
      dispositivo: "Rede Federal de Educação Profissional, Científica e Tecnológica",
      url_oficial: "https://www.gov.br/mec/pt-br/pnp",
      resumo:
        "Regula Institutos Federais, CEFETs e Colégio Pedro II e sistematiza ofertas nas " +
        "formas Integrada, Concomitante, Subsequente e PROEJA.",
    },
    {
      norma: "Centro Paula Souza - Vestibulinho ETEC/SP",
      dispositivo: "Tabelas públicas de demanda por curso e unidade",
      url_oficial: "https://vestibulinho.etec.sp.gov.br/demanda/",
      resumo:
        "Referências históricas públicas de concorrência (candidatos por vaga) no " +
        "Vestibulinho das Escolas Técnicas Estaduais de SP.",
    },
  ];

  const noMatch =
    (ufTarget !== null && ufIdxSet.size === 0) ||
    (munFold !== null && munIdxSet.size === 0) ||
    (escFold !== null && escIdxSet.size === 0) ||
    (curFold !== null && curIdxSet.size === 0) ||
    (eixoFold !== null && eixoIdxSet.size === 0);

  if (noMatch) {
    return {
      ano_censo: Number(catalog.ano_censo || 2024),
      total_ofertas_filtradas: 0,
      ofertas: [],
      alertas: ["Nenhuma oferta técnica encontrada para os filtros informados."],
      citacoes_legais: citacoes,
      aviso_legal: AVISO_LEGAL_CATALOGOS,
    };
  }

  const matched = [];
  for (const row of catalog.ofertas || []) {
    const redeCode = Number(row[2]);
    if (redeTarget !== null && redeCode !== redeTarget) continue;
    const ufIdx = Number(row[4]);
    if (ufTarget !== null && !ufIdxSet.has(ufIdx)) continue;
    const munIdx = Number(row[3]);
    if (munFold !== null && !munIdxSet.has(munIdx)) continue;
    const escIdx = Number(row[1]);
    if (escFold !== null && !escIdxSet.has(escIdx)) continue;
    const curIdx = Number(row[7]);
    if (curFold !== null && !curIdxSet.has(curIdx)) continue;
    const eixoIdx = Number(row[5]);
    if (eixoFold !== null && !eixoIdxSet.has(eixoIdx)) continue;
    const modMask = Number(row[8]);
    if (modBitTarget !== null && (modMask & modBitTarget) === 0) continue;
    matched.push([redeCode, row]);
  }

  matched.sort((a, b) => {
    const ra = a[1];
    const rb = b[1];
    if (a[0] !== b[0]) return a[0] - b[0];
    if (Number(rb[9]) !== Number(ra[9])) return Number(rb[9]) - Number(ra[9]);
    return (
      compareAscii(tUfs[ra[4]], tUfs[rb[4]]) ||
      compareAscii(tMuns[ra[3]], tMuns[rb[3]]) ||
      compareAscii(tEscolas[ra[1]], tEscolas[rb[1]]) ||
      compareAscii(tCursos[ra[7]], tCursos[rb[7]]) ||
      Number(ra[0]) - Number(rb[0])
    );
  });

  const items = matched.slice(0, limite).map(([redeCode, row]) => {
    const redeStr = REDE_BY_CODE[redeCode];
    const curIdx = Number(row[7]);
    const cursoNome = tCursos[curIdx];
    const consIdx = curIdx < cursoConselho.length ? Number(cursoConselho[curIdx]) : 0;
    const conselho = consIdx < tConselhos.length ? tConselhos[consIdx] : "Conforme edital";
    const [demFaixa, demPer] =
      redeStr === "etec" ? lookupEtecDemanda(cursoNome, etecDemanda) : [null, null];

    return {
      co_entidade: Number(row[0]),
      escola: tEscolas[row[1]],
      rede: redeStr,
      municipio: tMuns[row[3]],
      uf: tUfs[row[4]],
      eixo_tecnologico: tEixos[row[5]],
      co_curso_cnct: Number(row[6]),
      curso: cursoNome,
      modalidades: decodeModalidades(Number(row[8])),
      matriculas_censo: Number(row[9]),
      carga_horaria_minima_cnct: Number(row[10]),
      conselho_classe: conselho,
      demanda_etec_referencia: demFaixa,
      demanda_etec_periodo: demPer,
    };
  });

  const alertas = items.length === 0 ? ["Nenhuma oferta técnica encontrada para os filtros informados."] : [];

  return {
    ano_censo: Number(catalog.ano_censo || 2024),
    total_ofertas_filtradas: matched.length,
    ofertas: items,
    alertas,
    citacoes_legais: citacoes,
    aviso_legal: AVISO_LEGAL_CATALOGOS,
  };
}
