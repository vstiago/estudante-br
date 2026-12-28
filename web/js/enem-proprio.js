// @ts-check
/**
 * Motor determinístico offline "ENEM fora do SISU" (ENEM-USP, Enem-Unicamp, Unesp-Enem e guias).
 * Paridade 100% com src/estudante_br/acesso/enem_proprio.py usando aritmética BigInt exata
 * (zero ponto flutuante IEEE-754 em médias ponderadas, médias simples e comparações de piso).
 */

import {
  divHalfUpBigInt,
  formatBrlFromCents,
  fromScaled,
  parseDecimalParts,
} from "../vendor/ecobr/decimal-math.js";
import {
  AVISO_LEGAL_ENEM_PROPRIO,
  FORBIDDEN_PII_KEYS,
  detectPII,
  foldText,
} from "./money.js";

/** @typedef {import("../vendor/ecobr/decimal-math.js").DecimalParts} DecimalParts */

/**
 * @typedef {"ativo" | "guia_extensivel"} StatusCatalogo
 * @typedef {"Biológicas" | "Exatas" | "Humanas"} GrandeArea
 * @typedef {"TODAS" | "USP" | "UNICAMP" | "UNESP"} InstituicaoFiltro
 * @typedef {"" | "Biológicas" | "Exatas" | "Humanas"} GrandeAreaFiltro
 */

/**
 * @typedef {object} InstituicaoDecodificada
 * @property {string} id
 * @property {string} ies_sigla
 * @property {string} titulo
 * @property {string} banca
 * @property {string} uf
 * @property {StatusCatalogo} status_catalogo
 * @property {number | null} vagas_total
 * @property {string | null} inscricoes_inicio
 * @property {string | null} inscricoes_fim
 * @property {number | null} taxa_inscricao_centavos
 * @property {number[]} edicoes_aceitas
 * @property {number | null} max_opcoes
 * @property {boolean} permite_ampla_concorrencia
 * @property {boolean} redacao_padronizada
 * @property {string[]} modalidades
 * @property {DecimalParts | null} media_minima_geral_sem_pesos
 * @property {boolean} exige_redacao_positiva
 * @property {string} url_oficial
 * @property {string} notas_normativas
 * @property {Record<string, string>} modalidades_detalhes
 */

/**
 * @typedef {object} OfertaDecodificada
 * @property {string} id
 * @property {number} inst_idx
 * @property {string} curso
 * @property {string} campus
 * @property {string | null} unidade
 * @property {string} turno
 * @property {GrandeArea} grande_area
 * @property {DecimalParts} peso_cn
 * @property {DecimalParts} peso_ch
 * @property {DecimalParts} peso_lc
 * @property {DecimalParts} peso_mt
 * @property {DecimalParts} peso_red
 * @property {DecimalParts | null} min_cn
 * @property {DecimalParts | null} min_ch
 * @property {DecimalParts | null} min_lc
 * @property {DecimalParts | null} min_mt
 * @property {DecimalParts | null} min_red
 * @property {DecimalParts | null} min_geral
 * @property {number | null} vagas_ref
 * @property {DecimalParts | null} referencia_corte_ac
 */

/**
 * @typedef {object} CatalogoEnemProprioDecodificado
 * @property {string} schema_name
 * @property {string} schema_version
 * @property {string} generated_at
 * @property {string} fonte
 * @property {string} nota
 * @property {InstituicaoDecodificada[]} instituicoes
 * @property {OfertaDecodificada[]} ofertas
 */

/**
 * @typedef {object} EdicaoInputRaw
 * @property {number} ano
 * @property {string | number} linguagens
 * @property {string | number} humanas
 * @property {string | number} natureza
 * @property {string | number} matematica
 * @property {string | number} redacao
 * @property {boolean} [treineiro]
 */

/**
 * @typedef {object} EdicaoValidada
 * @property {number} ano
 * @property {DecimalParts} linguagens
 * @property {DecimalParts} humanas
 * @property {DecimalParts} natureza
 * @property {DecimalParts} matematica
 * @property {DecimalParts} redacao
 * @property {boolean} treineiro
 */

/**
 * @typedef {object} EnemProprioInputRaw
 * @property {EdicaoInputRaw[]} edicoes_enem
 * @property {boolean} [escola_publica_integral]
 * @property {boolean} [autodeclarado_ppi]
 * @property {boolean} [pessoa_com_deficiencia]
 * @property {boolean} [pessoa_trans]
 * @property {string} [instituicao]
 * @property {string} [curso_busca]
 * @property {string} [campus_busca]
 * @property {string} [grande_area]
 * @property {boolean} [somente_elegiveis]
 * @property {number} [limite]
 */

/**
 * @typedef {object} LegalCitationOut
 * @property {string} norma
 * @property {string} dispositivo
 * @property {string | null} url_oficial
 * @property {string | null} resumo
 * @property {boolean} provisional
 */

/**
 * @typedef {object} ResumoInstituicaoOut
 * @property {string} id
 * @property {string} ies_sigla
 * @property {string} titulo
 * @property {string} banca
 * @property {string} uf
 * @property {StatusCatalogo} status_catalogo
 * @property {number | null} vagas_total
 * @property {string | null} inscricoes_inicio
 * @property {string | null} inscricoes_fim
 * @property {number | null} taxa_inscricao_centavos
 * @property {string | null} taxa_inscricao_brl
 * @property {number[]} edicoes_aceitas
 * @property {number | null} max_opcoes
 * @property {boolean} permite_ampla_concorrencia
 * @property {boolean} redacao_padronizada
 * @property {string | null} media_minima_geral_sem_pesos
 * @property {boolean} exige_redacao_positiva
 * @property {string[]} modalidades_disponiveis
 * @property {string[]} modalidades_elegiveis
 * @property {Record<string, string>} modalidades_detalhes
 * @property {boolean} elegivel_modalidade
 * @property {string | null} motivo_modalidade
 * @property {number[]} edicoes_validas
 * @property {Record<string, string>} edicoes_descartadas
 * @property {string[]} alertas_instituicao
 * @property {string} url_oficial
 * @property {string} notas_normativas
 */

/**
 * @typedef {object} ResultadoOfertaOut
 * @property {string} id
 * @property {string} inst_id
 * @property {string} ies_sigla
 * @property {string} titulo_processo
 * @property {string} banca
 * @property {string} uf
 * @property {string} curso
 * @property {string} campus
 * @property {string | null} unidade
 * @property {string} turno
 * @property {GrandeArea} grande_area
 * @property {Record<string, string>} pesos
 * @property {Record<string, string | null>} minimos
 * @property {string | null} media_minima_geral_sem_pesos
 * @property {number | null} taxa_inscricao_centavos
 * @property {string | null} taxa_inscricao_brl
 * @property {string | null} inscricoes_inicio
 * @property {string | null} inscricoes_fim
 * @property {number | null} max_opcoes
 * @property {boolean} redacao_padronizada
 * @property {number | null} melhor_edicao_ano
 * @property {string | null} nota_final
 * @property {string | null} media_simples_sem_pesos
 * @property {Record<string, string>} comparativo_por_edicao
 * @property {string[]} modalidades_elegiveis
 * @property {boolean} elegivel_modalidade
 * @property {boolean} elegivel_nota
 * @property {boolean} elegivel
 * @property {string[]} motivos_inelegibilidade
 * @property {string[]} alertas_oferta
 * @property {number | null} vagas_ref
 * @property {string | null} referencia_corte_ac
 * @property {string} url_oficial
 */

/**
 * @typedef {object} EnemProprioResultOut
 * @property {string} schema_catalogo
 * @property {string} schema_version
 * @property {string} catalogo_generated_at
 * @property {string | null} catalogo_sha256
 * @property {string} catalogo_fonte
 * @property {string} catalogo_nota
 * @property {number[]} edicoes_informadas
 * @property {number[]} edicoes_treineiro_descartadas
 * @property {ResumoInstituicaoOut[]} instituicoes
 * @property {number} total_ofertas_avaliadas
 * @property {number} total_ofertas_elegiveis
 * @property {number} total_ofertas_filtradas
 * @property {ResultadoOfertaOut[]} ofertas
 * @property {string[]} alertas
 * @property {LegalCitationOut[]} citacoes_legais
 * @property {string} aviso_legal
 */

export const ENEM_PROPRIO_SCHEMA = "enem-proprio-v1";

/** @type {readonly string[]} */
export const EXPECTED_INSTITUICAO_FIELDS = Object.freeze([
  "id",
  "ies_sigla",
  "titulo",
  "banca",
  "uf",
  "status_catalogo",
  "vagas_total",
  "inscricoes_inicio",
  "inscricoes_fim",
  "taxa_inscricao_centavos",
  "edicoes_aceitas",
  "max_opcoes",
  "permite_ampla_concorrencia",
  "redacao_padronizada",
  "modalidades",
  "media_minima_geral_sem_pesos",
  "exige_redacao_positiva",
  "url_oficial",
  "notas_normativas",
  "modalidades_detalhes",
]);

/** @type {readonly string[]} */
export const EXPECTED_OFERTA_FIELDS = Object.freeze([
  "id",
  "inst_idx",
  "curso",
  "campus",
  "unidade",
  "turno",
  "grande_area",
  "peso_cn",
  "peso_ch",
  "peso_lc",
  "peso_mt",
  "peso_red",
  "min_cn",
  "min_ch",
  "min_lc",
  "min_mt",
  "min_red",
  "min_geral",
  "vagas_ref",
  "referencia_corte_ac",
]);

const OBJECTIVE_ZERO_ELIMINATES_IDS = new Set(["enem_unicamp", "unesp_enem"]);
const FORBIDDEN_PROTO_KEYS = new Set(["__proto__", "constructor", "prototype"]);
const ALLOWED_EDICAO_ANOS = new Set([2024, 2025, 2026]);
const ALLOWED_INST_FILTROS = new Set(["TODAS", "USP", "UNICAMP", "UNESP"]);
const ALLOWED_GRANDES_AREAS = new Set(["Biológicas", "Exatas", "Humanas"]);

const ALLOWED_INPUT_KEYS = new Set([
  "edicoes_enem",
  "escola_publica_integral",
  "autodeclarado_ppi",
  "pessoa_com_deficiencia",
  "pessoa_trans",
  "instituicao",
  "curso_busca",
  "campus_busca",
  "grande_area",
  "somente_elegiveis",
  "limite",
]);

const ALLOWED_EDICAO_KEYS = new Set([
  "ano",
  "linguagens",
  "humanas",
  "natureza",
  "matematica",
  "redacao",
  "treineiro",
]);

/** @type {DecimalParts} */
const ZERO_PART = { intVal: 0n, scale: 0 };
/** @type {DecimalParts} */
const FIVE_PART = { intVal: 5n, scale: 0 };
/** @type {DecimalParts} */
const THOUSAND_PART = { intVal: 1000n, scale: 0 };
const NEG_ONE_SCALED2 = -100n;

/**
 * @param {unknown} value
 * @returns {value is number}
 */
function isStrictInt(value) {
  return typeof value === "number" && Number.isInteger(value) && Number.isSafeInteger(value);
}

/**
 * @param {unknown} value
 * @returns {value is Record<string, unknown>}
 */
function isPlainObject(value) {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

/**
 * Expande notação científica (ex.: "1e-4" -> "0.0001", "2.5e3" -> "2500") sem float.
 * @param {string} str
 * @returns {string}
 */
function expandScientificNotation(str) {
  const match = /^([+-])?(\d+)(?:\.(\d+))?[eE]([+-]?\d+)$/.exec(str);
  if (!match) return str;
  const sign = match[1] === "-" ? "-" : "";
  const intDigits = match[2];
  const fracDigits = match[3] ?? "";
  const exp = Number.parseInt(match[4], 10);
  if (!Number.isSafeInteger(exp) || Math.abs(exp) > 100) {
    throw new Error(`Expoente científico fora do limite suportado: '${str}'.`);
  }
  const digits = intDigits + fracDigits;
  const pointPos = intDigits.length + exp;
  if (pointPos <= 0) {
    return `${sign}0.${"0".repeat(-pointPos)}${digits}`;
  }
  if (pointPos >= digits.length) {
    return `${sign}${digits}${"0".repeat(pointPos - digits.length)}`;
  }
  return `${sign}${digits.slice(0, pointPos)}.${digits.slice(pointPos)}`;
}

/**
 * @param {unknown} raw
 * @param {string} context
 * @returns {DecimalParts}
 */
function parseStrictDecimal(raw, context) {
  if (typeof raw === "boolean" || raw === null || raw === undefined) {
    throw new Error(`Valor decimal inválido em ${context}.`);
  }
  if (typeof raw === "number") {
    if (!Number.isFinite(raw)) {
      throw new Error(`Valor numérico não finito em ${context}.`);
    }
    return parseDecimalParts(expandScientificNotation(String(raw)));
  }
  if (typeof raw !== "string") {
    throw new Error(`Tipo decimal inválido em ${context}.`);
  }
  const trimmed = raw.trim();
  if (!trimmed) {
    throw new Error(`Valor decimal vazio em ${context}.`);
  }
  const normalized =
    trimmed.includes(",") && !trimmed.includes(".")
      ? trimmed.replace(",", ".")
      : trimmed;
  const expanded = expandScientificNotation(normalized);
  if (!/^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$/.test(expanded)) {
    throw new Error(`Formato decimal inválido em ${context}: '${raw}'.`);
  }
  return parseDecimalParts(expanded);
}

/**
 * @param {DecimalParts} a
 * @param {DecimalParts} b
 * @returns {{ va: bigint; vb: bigint; scale: number }}
 */
function toCommonScale(a, b) {
  const scale = a.scale >= b.scale ? a.scale : b.scale;
  const va = a.scale === scale ? a.intVal : a.intVal * 10n ** BigInt(scale - a.scale);
  const vb = b.scale === scale ? b.intVal : b.intVal * 10n ** BigInt(scale - b.scale);
  return { va, vb, scale };
}

/**
 * @param {DecimalParts} a
 * @param {DecimalParts} b
 * @returns {-1 | 0 | 1}
 */
function compareParts(a, b) {
  const { va, vb } = toCommonScale(a, b);
  if (va < vb) return -1;
  if (va > vb) return 1;
  return 0;
}

/**
 * @param {DecimalParts} a
 * @param {DecimalParts} b
 * @returns {DecimalParts}
 */
function addParts(a, b) {
  const { va, vb, scale } = toCommonScale(a, b);
  return { intVal: va + vb, scale };
}

/**
 * @param {DecimalParts} a
 * @param {DecimalParts} b
 * @returns {DecimalParts}
 */
function mulParts(a, b) {
  return { intVal: a.intVal * b.intVal, scale: a.scale + b.scale };
}

/**
 * Divide `num / den` em BigInt puro com `ROUND_HALF_UP` simétrico e 2 casas decimais.
 * @param {DecimalParts} num
 * @param {DecimalParts} den
 * @returns {bigint}
 */
function divPartsHalfUpScale2(num, den) {
  if (den.intVal === 0n) {
    throw new Error("Divisor decimal não pode ser zero.");
  }
  const negDen = den.intVal < 0n;
  const numVal = negDen ? -num.intVal : num.intVal;
  const denVal = negDen ? -den.intVal : den.intVal;
  const exp = den.scale - num.scale + 2;
  if (exp >= 0) {
    return divHalfUpBigInt(numVal * 10n ** BigInt(exp), denVal);
  }
  return divHalfUpBigInt(numVal, denVal * 10n ** BigInt(-exp));
}

/**
 * Formata DecimalParts preservando casas significativas acima de 2 (evita "500.00 < 500.00").
 * @param {DecimalParts} parts
 * @returns {string}
 */
function formatParts2(parts) {
  const raw = fromScaled(parts.intVal, parts.scale);
  if (!raw.includes(".")) return `${raw}.00`;
  const dotIdx = raw.indexOf(".");
  const intPart = raw.slice(0, dotIdx);
  let fracPart = raw.slice(dotIdx + 1).replace(/0+$/, "");
  if (fracPart.length < 2) {
    fracPart = fracPart.padEnd(2, "0");
  }
  return `${intPart}.${fracPart}`;
}

/**
 * @param {DecimalParts} parts
 * @returns {string}
 */
function formatPartsCanonical(parts) {
  const str = fromScaled(parts.intVal, parts.scale);
  if (!str.includes(".")) return str;
  const trimmed = str.replace(/0+$/, "").replace(/\.$/, "");
  return trimmed === "-0" ? "0" : trimmed;
}

/**
 * @param {DecimalParts | null} parts
 * @returns {string | null}
 */
function formatPartsCanonicalOpt(parts) {
  return parts === null ? null : formatPartsCanonical(parts);
}

/**
 * @param {number | null} centavos
 * @returns {string | null}
 */
function formatBrlCentavosOpt(centavos) {
  if (centavos === null) return null;
  return formatBrlFromCents(BigInt(centavos));
}

/**
 * @param {string} a
 * @param {string} b
 * @returns {number}
 */
function compareCodeUnits(a, b) {
  if (a < b) return -1;
  if (a > b) return 1;
  return 0;
}

/**
 * @param {readonly string[]} actual
 * @param {readonly string[]} expected
 * @returns {boolean}
 */
function sameFieldList(actual, expected) {
  if (actual.length !== expected.length) return false;
  for (let i = 0; i < expected.length; i += 1) {
    if (actual[i] !== expected[i]) return false;
  }
  return true;
}

/**
 * @param {string[]} strings
 * @param {unknown} idx
 * @param {string} context
 * @returns {string}
 */
function resolveStr(strings, idx, context) {
  if (!isStrictInt(idx) || idx < 0 || idx >= strings.length) {
    throw new Error(`Índice de string interning inválido em ${context}: ${String(idx)}.`);
  }
  return strings[idx];
}

/**
 * @param {string[]} strings
 * @param {unknown} idx
 * @param {string} context
 * @returns {string | null}
 */
function resolveStrOpt(strings, idx, context) {
  if (idx === null) return null;
  return resolveStr(strings, idx, context);
}

/**
 * @param {unknown} value
 * @param {string} context
 * @returns {DecimalParts | null}
 */
function validateScoreOpt(value, context) {
  if (value === null) return null;
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new Error(`Nota inválida (esperado número finito ou null) em ${context}: ${String(value)}.`);
  }
  const parts = parseDecimalParts(expandScientificNotation(String(value)));
  if (compareParts(parts, ZERO_PART) < 0 || compareParts(parts, THOUSAND_PART) > 0) {
    throw new Error(`Nota inválida (0..1000 ou null) em ${context}: ${String(value)}.`);
  }
  return parts;
}

/**
 * @param {unknown} value
 * @param {string} context
 * @returns {DecimalParts}
 */
function validatePeso(value, context) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new Error(`Peso inválido (esperado número finito > 0) em ${context}: ${String(value)}.`);
  }
  const parts = parseDecimalParts(expandScientificNotation(String(value)));
  if (compareParts(parts, ZERO_PART) <= 0) {
    throw new Error(`Peso inválido (> 0) em ${context}: ${String(value)}.`);
  }
  return parts;
}

/**
 * Rejeita chaves de PII e padrões estruturados de PII em objetos e arrays.
 * @param {unknown} value
 * @param {string} path
 */
function scanNoPii(value, path) {
  if (typeof value === "string") {
    const hits = detectPII(value);
    if (hits.length > 0) {
      throw new Error(
        `Possível dado pessoal (${hits.join(", ")}) detectado em '${path}' e rejeitado pela política zero-PII.`,
      );
    }
    return;
  }
  if (Array.isArray(value)) {
    for (let i = 0; i < value.length; i += 1) {
      scanNoPii(value[i], `${path}[${i}]`);
    }
    return;
  }
  if (isPlainObject(value)) {
    for (const key of Object.keys(value)) {
      const norm = key.trim().toLowerCase();
      if (FORBIDDEN_PII_KEYS.has(norm)) {
        throw new Error(
          `Campo de dado pessoal (PII) rejeitado pela política zero-PII: '${key}'.`,
        );
      }
      scanNoPii(value[key], key);
    }
  }
}

/**
 * @param {unknown} raw
 * @returns {raw is CatalogoEnemProprioDecodificado}
 */
function isDecodedCatalog(raw) {
  return (
    isPlainObject(raw) &&
    raw.schema_name === ENEM_PROPRIO_SCHEMA &&
    Array.isArray(raw.instituicoes) &&
    Array.isArray(raw.ofertas) &&
    !Object.hasOwn(raw, "strings")
  );
}

/**
 * Decodifica catálogo compacto `enem-proprio-v1` validando limites de string interning.
 * @param {unknown} rawCatalog
 * @returns {CatalogoEnemProprioDecodificado}
 */
export function decodeEnemProprioCatalog(rawCatalog) {
  if (!isPlainObject(rawCatalog)) {
    throw new Error("Catálogo enem-proprio deve ser um objeto JSON.");
  }
  if (rawCatalog.schema !== ENEM_PROPRIO_SCHEMA) {
    throw new Error(
      `Schema inválido no catálogo enem-proprio: ${String(rawCatalog.schema)}.`,
    );
  }
  const instFieldsRaw = rawCatalog.instituicao_fields;
  if (
    !Array.isArray(instFieldsRaw) ||
    !instFieldsRaw.every((item) => typeof item === "string") ||
    !sameFieldList(instFieldsRaw, EXPECTED_INSTITUICAO_FIELDS)
  ) {
    throw new Error("Campos 'instituicao_fields' divergentes do schema enem-proprio-v1.");
  }
  const ofFieldsRaw = rawCatalog.oferta_fields;
  if (
    !Array.isArray(ofFieldsRaw) ||
    !ofFieldsRaw.every((item) => typeof item === "string") ||
    !sameFieldList(ofFieldsRaw, EXPECTED_OFERTA_FIELDS)
  ) {
    throw new Error("Campos 'oferta_fields' divergentes do schema enem-proprio-v1.");
  }

  const stringsRaw = rawCatalog.strings;
  if (!Array.isArray(stringsRaw)) {
    throw new Error("Tabela 'strings' ausente ou inválida no catálogo enem-proprio.");
  }
  /** @type {string[]} */
  const strings = [];
  for (let i = 0; i < stringsRaw.length; i += 1) {
    const item = stringsRaw[i];
    if (
      typeof item !== "string" ||
      item.length === 0 ||
      item !== item.trim() ||
      item.includes("\u0000")
    ) {
      throw new Error(`String inválida em strings[${i}].`);
    }
    strings.push(item);
  }

  const rawInsts = rawCatalog.instituicoes;
  if (!Array.isArray(rawInsts) || rawInsts.length === 0) {
    throw new Error("Lista 'instituicoes' ausente ou vazia no catálogo enem-proprio.");
  }

  /** @type {InstituicaoDecodificada[]} */
  const instituicoes = [];
  for (let i = 0; i < rawInsts.length; i += 1) {
    const ctx = `instituicoes[${i}]`;
    const row = rawInsts[i];
    if (!Array.isArray(row) || row.length !== EXPECTED_INSTITUICAO_FIELDS.length) {
      throw new Error(`Linha inválida em ${ctx}.`);
    }

    const statusStr = resolveStr(strings, row[5], `${ctx}.status_catalogo`);
    if (statusStr !== "ativo" && statusStr !== "guia_extensivel") {
      throw new Error(`status_catalogo inválido em ${ctx}: ${statusStr}.`);
    }
    /** @type {StatusCatalogo} */
    const statusCatalogo = statusStr === "ativo" ? "ativo" : "guia_extensivel";

    const vagasTotalRaw = row[6];
    /** @type {number | null} */
    let vagasTotal = null;
    if (vagasTotalRaw !== null) {
      if (!isStrictInt(vagasTotalRaw) || vagasTotalRaw < 0) {
        throw new Error(`vagas_total inválido em ${ctx}.`);
      }
      vagasTotal = vagasTotalRaw;
    }

    const taxaRaw = row[9];
    /** @type {number | null} */
    let taxa = null;
    if (taxaRaw !== null) {
      if (!isStrictInt(taxaRaw) || taxaRaw < 0) {
        throw new Error(`taxa_inscricao_centavos inválida em ${ctx}.`);
      }
      taxa = taxaRaw;
    }

    const edicoesRaw = row[10];
    if (!Array.isArray(edicoesRaw)) {
      throw new Error(`edicoes_aceitas inválida em ${ctx}.`);
    }
    /** @type {number[]} */
    const edicoes = [];
    for (const yr of edicoesRaw) {
      if (!isStrictInt(yr) || yr < 2000 || yr > 2100 || edicoes.includes(yr)) {
        throw new Error(`Ano inválido ou duplicado em ${ctx}.edicoes_aceitas: ${String(yr)}.`);
      }
      edicoes.push(yr);
    }

    const maxOpcoesRaw = row[11];
    /** @type {number | null} */
    let maxOpcoes = null;
    if (maxOpcoesRaw !== null) {
      if (!isStrictInt(maxOpcoesRaw) || maxOpcoesRaw < 1) {
        throw new Error(`max_opcoes inválido em ${ctx}.`);
      }
      maxOpcoes = maxOpcoesRaw;
    }

    const permiteAc = row[12];
    const redPad = row[13];
    const exigeRed = row[16];
    if (typeof permiteAc !== "boolean") {
      throw new Error(`permite_ampla_concorrencia deve ser bool em ${ctx}.`);
    }
    if (typeof redPad !== "boolean") {
      throw new Error(`redacao_padronizada deve ser bool em ${ctx}.`);
    }
    if (typeof exigeRed !== "boolean") {
      throw new Error(`exige_redacao_positiva deve ser bool em ${ctx}.`);
    }

    const modsRaw = row[14];
    if (!Array.isArray(modsRaw)) {
      throw new Error(`modalidades inválida em ${ctx}.`);
    }
    /** @type {string[]} */
    const modalidades = [];
    for (let mi = 0; mi < modsRaw.length; mi += 1) {
      modalidades.push(resolveStr(strings, modsRaw[mi], `${ctx}.modalidades[${mi}]`));
    }

    const detRaw = row[19];
    if (!Array.isArray(detRaw)) {
      throw new Error(`modalidades_detalhes inválida em ${ctx}.`);
    }
    /** @type {Record<string, string>} */
    const detalhes = {};
    for (let di = 0; di < detRaw.length; di += 1) {
      const pair = detRaw[di];
      if (!Array.isArray(pair) || pair.length !== 2) {
        throw new Error(`Par inválido em ${ctx}.modalidades_detalhes[${di}].`);
      }
      const mk = resolveStr(strings, pair[0], `${ctx}.modalidades_detalhes[${di}][0]`);
      const mv = resolveStr(strings, pair[1], `${ctx}.modalidades_detalhes[${di}][1]`);
      if (FORBIDDEN_PROTO_KEYS.has(mk)) {
        throw new Error(`Chave proibida em ${ctx}.modalidades_detalhes: '${mk}'.`);
      }
      if (Object.hasOwn(detalhes, mk)) {
        throw new Error(`Chave duplicada em ${ctx}.modalidades_detalhes: '${mk}'.`);
      }
      detalhes[mk] = mv;
    }

    instituicoes.push({
      id: resolveStr(strings, row[0], `${ctx}.id`),
      ies_sigla: resolveStr(strings, row[1], `${ctx}.ies_sigla`),
      titulo: resolveStr(strings, row[2], `${ctx}.titulo`),
      banca: resolveStr(strings, row[3], `${ctx}.banca`),
      uf: resolveStr(strings, row[4], `${ctx}.uf`),
      status_catalogo: statusCatalogo,
      vagas_total: vagasTotal,
      inscricoes_inicio: resolveStrOpt(strings, row[7], `${ctx}.inscricoes_inicio`),
      inscricoes_fim: resolveStrOpt(strings, row[8], `${ctx}.inscricoes_fim`),
      taxa_inscricao_centavos: taxa,
      edicoes_aceitas: edicoes,
      max_opcoes: maxOpcoes,
      permite_ampla_concorrencia: permiteAc,
      redacao_padronizada: redPad,
      modalidades,
      media_minima_geral_sem_pesos: validateScoreOpt(
        row[15],
        `${ctx}.media_minima_geral_sem_pesos`,
      ),
      exige_redacao_positiva: exigeRed,
      url_oficial: resolveStr(strings, row[17], `${ctx}.url_oficial`),
      notas_normativas: resolveStr(strings, row[18], `${ctx}.notas_normativas`),
      modalidades_detalhes: detalhes,
    });
  }

  const rawOfertas = rawCatalog.ofertas;
  if (!Array.isArray(rawOfertas)) {
    throw new Error("Lista 'ofertas' ausente ou inválida no catálogo enem-proprio.");
  }

  /** @type {OfertaDecodificada[]} */
  const ofertas = [];
  for (let i = 0; i < rawOfertas.length; i += 1) {
    const ctx = `ofertas[${i}]`;
    const row = rawOfertas[i];
    if (!Array.isArray(row) || row.length !== EXPECTED_OFERTA_FIELDS.length) {
      throw new Error(`Linha inválida em ${ctx}.`);
    }
    const instIdx = row[1];
    if (!isStrictInt(instIdx) || instIdx < 0 || instIdx >= instituicoes.length) {
      throw new Error(`inst_idx fora dos limites em ${ctx}: ${String(instIdx)}.`);
    }
    const areaStr = resolveStr(strings, row[6], `${ctx}.grande_area`);
    if (areaStr !== "Biológicas" && areaStr !== "Exatas" && areaStr !== "Humanas") {
      throw new Error(`grande_area inválida em ${ctx}: ${areaStr}.`);
    }
    /** @type {GrandeArea} */
    const grandeArea =
      areaStr === "Biológicas" ? "Biológicas" : areaStr === "Exatas" ? "Exatas" : "Humanas";

    const vagasRefRaw = row[18];
    /** @type {number | null} */
    let vagasRef = null;
    if (vagasRefRaw !== null) {
      if (!isStrictInt(vagasRefRaw) || vagasRefRaw < 0) {
        throw new Error(`vagas_ref inválido em ${ctx}.`);
      }
      vagasRef = vagasRefRaw;
    }

    ofertas.push({
      id: resolveStr(strings, row[0], `${ctx}.id`),
      inst_idx: instIdx,
      curso: resolveStr(strings, row[2], `${ctx}.curso`),
      campus: resolveStr(strings, row[3], `${ctx}.campus`),
      unidade: resolveStrOpt(strings, row[4], `${ctx}.unidade`),
      turno: resolveStr(strings, row[5], `${ctx}.turno`),
      grande_area: grandeArea,
      peso_cn: validatePeso(row[7], `${ctx}.peso_cn`),
      peso_ch: validatePeso(row[8], `${ctx}.peso_ch`),
      peso_lc: validatePeso(row[9], `${ctx}.peso_lc`),
      peso_mt: validatePeso(row[10], `${ctx}.peso_mt`),
      peso_red: validatePeso(row[11], `${ctx}.peso_red`),
      min_cn: validateScoreOpt(row[12], `${ctx}.min_cn`),
      min_ch: validateScoreOpt(row[13], `${ctx}.min_ch`),
      min_lc: validateScoreOpt(row[14], `${ctx}.min_lc`),
      min_mt: validateScoreOpt(row[15], `${ctx}.min_mt`),
      min_red: validateScoreOpt(row[16], `${ctx}.min_red`),
      min_geral: validateScoreOpt(row[17], `${ctx}.min_geral`),
      vagas_ref: vagasRef,
      referencia_corte_ac: validateScoreOpt(row[19], `${ctx}.referencia_corte_ac`),
    });
  }

  const schemaVersion = rawCatalog.schema_version;
  const generatedAt = rawCatalog.generated_at;
  const fonte = rawCatalog.fonte;
  const nota = rawCatalog.nota;
  if (typeof schemaVersion !== "string") {
    throw new Error("Metadado 'schema_version' ausente ou não textual no catálogo enem-proprio.");
  }
  if (typeof generatedAt !== "string") {
    throw new Error("Metadado 'generated_at' ausente ou não textual no catálogo enem-proprio.");
  }
  if (typeof fonte !== "string") {
    throw new Error("Metadado 'fonte' ausente ou não textual no catálogo enem-proprio.");
  }
  if (typeof nota !== "string") {
    throw new Error("Metadado 'nota' ausente ou não textual no catálogo enem-proprio.");
  }

  return {
    schema_name: ENEM_PROPRIO_SCHEMA,
    schema_version: schemaVersion,
    generated_at: generatedAt,
    fonte,
    nota,
    instituicoes,
    ofertas,
  };
}

/**
 * @param {unknown} rawScore
 * @param {string} context
 * @returns {DecimalParts}
 */
function parseInputScore(rawScore, context) {
  const parts = parseStrictDecimal(rawScore, context);
  if (compareParts(parts, ZERO_PART) < 0 || compareParts(parts, THOUSAND_PART) > 0) {
    throw new Error(`Nota fora do intervalo [0, 1000] em ${context}.`);
  }
  return parts;
}

/**
 * @param {unknown} entradaRaw
 * @returns {{
 *   edicoes_enem: EdicaoValidada[];
 *   escola_publica_integral: boolean;
 *   autodeclarado_ppi: boolean;
 *   pessoa_com_deficiencia: boolean;
 *   pessoa_trans: boolean;
 *   instituicao: InstituicaoFiltro;
 *   curso_busca: string;
 *   campus_busca: string;
 *   grande_area: GrandeAreaFiltro;
 *   somente_elegiveis: boolean;
 *   limite: number;
 * }}
 */
function validateInput(entradaRaw) {
  if (!isPlainObject(entradaRaw)) {
    throw new Error("Entrada inválida: esperado objeto JSON.");
  }
  scanNoPii(entradaRaw, "entrada");

  for (const key of Object.keys(entradaRaw)) {
    if (!ALLOWED_INPUT_KEYS.has(key)) {
      throw new Error(`Campo desconhecido não permitido em EnemProprioInput: '${key}'.`);
    }
  }

  const edicoesRaw = entradaRaw.edicoes_enem;
  if (!Array.isArray(edicoesRaw) || edicoesRaw.length < 1 || edicoesRaw.length > 3) {
    throw new Error("Informe entre 1 e 3 edições em edicoes_enem.");
  }

  /** @type {Set<number>} */
  const seenYears = new Set();
  /** @type {EdicaoValidada[]} */
  const edicoes = [];
  for (let i = 0; i < edicoesRaw.length; i += 1) {
    const ctx = `edicoes_enem[${i}]`;
    const item = edicoesRaw[i];
    if (!isPlainObject(item)) {
      throw new Error(`${ctx} deve ser um objeto JSON.`);
    }
    for (const key of Object.keys(item)) {
      if (!ALLOWED_EDICAO_KEYS.has(key)) {
        throw new Error(`Campo desconhecido não permitido em ${ctx}: '${key}'.`);
      }
    }
    const ano = item.ano;
    if (!isStrictInt(ano) || !ALLOWED_EDICAO_ANOS.has(ano)) {
      throw new Error(`Ano inválido em ${ctx}.ano: esperado 2024, 2025 ou 2026.`);
    }
    if (seenYears.has(ano)) {
      throw new Error("Informe no máximo um conjunto de notas por ano de edição do ENEM.");
    }
    seenYears.add(ano);

    const treineiroRaw =
      Object.hasOwn(item, "treineiro") && item.treineiro !== undefined
        ? item.treineiro
        : false;
    if (typeof treineiroRaw !== "boolean") {
      throw new Error(`Campo ${ctx}.treineiro deve ser booleano.`);
    }

    edicoes.push({
      ano,
      linguagens: parseInputScore(item.linguagens, `${ctx}.linguagens`),
      humanas: parseInputScore(item.humanas, `${ctx}.humanas`),
      natureza: parseInputScore(item.natureza, `${ctx}.natureza`),
      matematica: parseInputScore(item.matematica, `${ctx}.matematica`),
      redacao: parseInputScore(item.redacao, `${ctx}.redacao`),
      treineiro: treineiroRaw,
    });
  }

  /** @param {string} field */
  const readBool = (field) => {
    if (!Object.hasOwn(entradaRaw, field) || entradaRaw[field] === undefined) {
      return false;
    }
    const val = entradaRaw[field];
    if (typeof val !== "boolean") {
      throw new Error(`Campo '${field}' deve ser booleano.`);
    }
    return val;
  };

  let instRaw = "TODAS";
  if (Object.hasOwn(entradaRaw, "instituicao") && entradaRaw.instituicao !== undefined) {
    if (typeof entradaRaw.instituicao !== "string") {
      throw new Error("Campo 'instituicao' deve ser string.");
    }
    instRaw = entradaRaw.instituicao.trim().toUpperCase();
  }
  if (!ALLOWED_INST_FILTROS.has(instRaw)) {
    throw new Error(`Filtro 'instituicao' inválido: '${instRaw}'.`);
  }
  /** @type {InstituicaoFiltro} */
  const instituicao =
    instRaw === "USP"
      ? "USP"
      : instRaw === "UNICAMP"
        ? "UNICAMP"
        : instRaw === "UNESP"
          ? "UNESP"
          : "TODAS";

  /** @param {string} field */
  const readSearch = (field) => {
    if (!Object.hasOwn(entradaRaw, field) || entradaRaw[field] === undefined) {
      return "";
    }
    const val = entradaRaw[field];
    if (typeof val !== "string") {
      throw new Error(`Campo '${field}' deve ser string.`);
    }
    const trimmed = val.trim();
    if (trimmed.length > 120) {
      throw new Error(`Campo '${field}' excede o limite de 120 caracteres.`);
    }
    return trimmed;
  };

  let grandeAreaRaw = "";
  if (Object.hasOwn(entradaRaw, "grande_area") && entradaRaw.grande_area !== undefined) {
    if (typeof entradaRaw.grande_area !== "string") {
      throw new Error("Campo 'grande_area' deve ser string.");
    }
    grandeAreaRaw = entradaRaw.grande_area.trim();
  }
  if (grandeAreaRaw !== "" && !ALLOWED_GRANDES_AREAS.has(grandeAreaRaw)) {
    throw new Error(`Filtro 'grande_area' inválido: '${grandeAreaRaw}'.`);
  }
  /** @type {GrandeAreaFiltro} */
  const grandeArea =
    grandeAreaRaw === "Biológicas"
      ? "Biológicas"
      : grandeAreaRaw === "Exatas"
        ? "Exatas"
        : grandeAreaRaw === "Humanas"
          ? "Humanas"
          : "";

  let limite = 60;
  if (Object.hasOwn(entradaRaw, "limite") && entradaRaw.limite !== undefined) {
    const val = entradaRaw.limite;
    if (!isStrictInt(val) || val < 1 || val > 200) {
      throw new Error("Campo 'limite' deve ser inteiro entre 1 e 200.");
    }
    limite = val;
  }

  return {
    edicoes_enem: edicoes,
    escola_publica_integral: readBool("escola_publica_integral"),
    autodeclarado_ppi: readBool("autodeclarado_ppi"),
    pessoa_com_deficiencia: readBool("pessoa_com_deficiencia"),
    pessoa_trans: readBool("pessoa_trans"),
    instituicao,
    curso_busca: readSearch("curso_busca"),
    campus_busca: readSearch("campus_busca"),
    grande_area: grandeArea,
    somente_elegiveis: readBool("somente_elegiveis"),
    limite,
  };
}

/**
 * @param {InstituicaoDecodificada} inst
 * @param {{
 *   escola_publica_integral: boolean;
 *   autodeclarado_ppi: boolean;
 *   pessoa_com_deficiencia: boolean;
 *   pessoa_trans: boolean;
 * }} entrada
 * @returns {{ elegivelMod: boolean; elegiveis: string[]; motivoMod: string | null; alertas: string[] }}
 */
function avaliarModalidadesInst(inst, entrada) {
  /** @type {string[]} */
  const alertas = [];
  const taxaBrl = formatBrlCentavosOpt(inst.taxa_inscricao_centavos);
  if (inst.status_catalogo !== "ativo") {
    if (inst.inscricoes_inicio && inst.inscricoes_fim) {
      const taxaTxt = taxaBrl !== null ? `taxa de inscrição de ${taxaBrl}` : "consulte a taxa";
      alertas.push(
        `${inst.titulo} (${inst.banca}): prazo próprio de inscrição ` +
          `(${inst.inscricoes_inicio} a ${inst.inscricoes_fim}, ${taxaTxt}) — ` +
          "consulte cronograma e regras no edital oficial.",
      );
    } else if (taxaBrl !== null) {
      alertas.push(
        `${inst.titulo} (${inst.banca}): guia extensível com taxa de referência de ` +
          `${taxaBrl} — consulte cronograma e regras no edital oficial.`,
      );
    }
    return { elegivelMod: true, elegiveis: [], motivoMod: null, alertas };
  }

  if (inst.inscricoes_inicio && inst.inscricoes_fim) {
    const taxaTxt = taxaBrl !== null ? `taxa de inscrição de ${taxaBrl}` : "consulte a taxa";
    alertas.push(
      `${inst.titulo} (${inst.banca}): prazo próprio de inscrição ` +
        `(${inst.inscricoes_inicio} a ${inst.inscricoes_fim}, ${taxaTxt}) — ` +
        "pode encerrar antes da abertura do SISU do MEC.",
    );
  }

  /** @type {string[]} */
  const elegiveis = [];
  if (inst.id === "enem_usp") {
    if (inst.modalidades.includes("AC")) elegiveis.push("AC");
    if (entrada.escola_publica_integral && inst.modalidades.includes("EP")) {
      elegiveis.push("EP");
    }
    if (
      entrada.escola_publica_integral &&
      entrada.autodeclarado_ppi &&
      inst.modalidades.includes("PPI")
    ) {
      elegiveis.push("PPI");
    }
    alertas.push(
      "ENEM-USP: todos os candidatos concorrem primeiro em Ampla Concorrência (AC) " +
        "antes de eventual migração para EP ou PPI.",
    );
    alertas.push(
      "ENEM-USP: a escolha de até 3 opções de curso é travada antes da divulgação das " +
        "notas do INEP e possui vínculo com o vestibular tradicional da FUVEST.",
    );
  } else if (inst.id === "enem_unicamp" || !inst.permite_ampla_concorrencia) {
    if (entrada.escola_publica_integral && inst.modalidades.includes("EP")) {
      elegiveis.push("EP");
    }
    if (
      entrada.escola_publica_integral &&
      entrada.autodeclarado_ppi &&
      inst.modalidades.includes("PPI")
    ) {
      elegiveis.push("PPI");
    }
    if (entrada.pessoa_com_deficiencia && inst.modalidades.includes("PCD")) {
      elegiveis.push("PCD");
    }
    if (entrada.pessoa_trans && inst.modalidades.includes("TRANS")) {
      elegiveis.push("TRANS");
    }
  } else if (inst.id === "unesp_enem") {
    if (inst.modalidades.includes("SU")) elegiveis.push("SU");
    if (entrada.escola_publica_integral && inst.modalidades.includes("SRVEBP")) {
      elegiveis.push("SRVEBP");
    }
    if (
      entrada.escola_publica_integral &&
      entrada.autodeclarado_ppi &&
      inst.modalidades.includes("SRVEBP_PPI")
    ) {
      elegiveis.push("SRVEBP_PPI");
    }
    alertas.push(
      "Unesp-Enem: seleciona automaticamente a maior nota final ponderada entre as edições " +
        "válidas (não eliminadas) de ENEM 2025 e 2026 aceitas; zerar qualquer prova objetiva " +
        "ou a Redação elimina, e exige média simples sem pesos >= 400 pontos (soma >= 2000,00).",
    );
  } else {
    for (const mod of inst.modalidades) {
      const aplicaAc = mod === "AC" || mod === "SU";
      const aplicaEp =
        (mod === "EP" || mod === "SRVEBP") && entrada.escola_publica_integral;
      const aplicaPpi =
        (mod === "PPI" || mod === "SRVEBP_PPI") &&
        entrada.escola_publica_integral &&
        entrada.autodeclarado_ppi;
      const aplicaPcd = mod === "PCD" && entrada.pessoa_com_deficiencia;
      const aplicaTrans = mod === "TRANS" && entrada.pessoa_trans;
      if (aplicaAc || aplicaEp || aplicaPpi || aplicaPcd || aplicaTrans) {
        elegiveis.push(mod);
      }
    }
  }

  if (inst.redacao_padronizada) {
    alertas.push(
      "Atenção metodológica (Enem-Unicamp): a nota calculada usa a Redação bruta apenas " +
        "como referência — a COMVEST aplica padronização estatística " +
        "NR = 500 + (N - M)*100/DP sobre os inscritos com nota de redação maior que zero.",
    );
  }

  /** @type {string | null} */
  let motivoMod = null;
  const elegivelMod = elegiveis.length > 0;
  if (!elegivelMod && !inst.permite_ampla_concorrencia) {
    const orientacao =
      inst.id === "enem_unicamp"
        ? "Orientação: preste o Vestibular Tradicional da Unicamp."
        : "Orientação: consulte o vestibular tradicional oficial da instituição.";
    motivoMod =
      `${inst.titulo} não admite inscrição em Ampla Concorrência e nenhuma modalidade ` +
      `afirmativa (EP, PPI, PcD ou Trans) se aplica ao perfil informado. ${orientacao}`;
  } else if (!elegivelMod) {
    motivoMod = `Nenhuma modalidade elegível em ${inst.titulo} para o perfil informado.`;
  }

  return { elegivelMod, elegiveis, motivoMod, alertas };
}

/**
 * @param {EdicaoValidada} ed
 * @param {InstituicaoDecodificada} inst
 * @param {OfertaDecodificada} of
 * @returns {{ notaScaled2: bigint; mediaScaled2: bigint; ok: boolean; motivos: string[] }}
 */
function avaliarEdicaoOferta(ed, inst, of) {
  const somaPesos = addParts(
    addParts(addParts(of.peso_cn, of.peso_ch), addParts(of.peso_lc, of.peso_mt)),
    of.peso_red,
  );
  const weightedSum = addParts(
    addParts(
      addParts(mulParts(ed.natureza, of.peso_cn), mulParts(ed.humanas, of.peso_ch)),
      addParts(mulParts(ed.linguagens, of.peso_lc), mulParts(ed.matematica, of.peso_mt)),
    ),
    mulParts(ed.redacao, of.peso_red),
  );
  const notaScaled2 = divPartsHalfUpScale2(weightedSum, somaPesos);

  const soma5 = addParts(
    addParts(addParts(ed.natureza, ed.humanas), addParts(ed.linguagens, ed.matematica)),
    ed.redacao,
  );
  const mediaScaled2 = divPartsHalfUpScale2(soma5, FIVE_PART);

  /** @type {string[]} */
  const motivos = [];
  const zerouObj = OBJECTIVE_ZERO_ELIMINATES_IDS.has(inst.id);

  /** @type {ReadonlyArray<readonly [string, DecimalParts, DecimalParts | null, boolean]>} */
  const areasCheck = [
    ["Ciências da Natureza", ed.natureza, of.min_cn, zerouObj],
    ["Ciências Humanas", ed.humanas, of.min_ch, zerouObj],
    ["Linguagens", ed.linguagens, of.min_lc, zerouObj],
    ["Matemática", ed.matematica, of.min_mt, zerouObj],
    ["Redação", ed.redacao, of.min_red, inst.exige_redacao_positiva],
  ];

  for (const [label, obtida, minimo, eliminaZero] of areasCheck) {
    if (eliminaZero && compareParts(obtida, ZERO_PART) <= 0) {
      motivos.push(`Nota zero em ${label} elimina o candidato na edição ${ed.ano}.`);
      continue;
    }
    if (
      minimo !== null &&
      compareParts(minimo, ZERO_PART) > 0 &&
      compareParts(obtida, minimo) < 0
    ) {
      motivos.push(
        `${label} abaixo do mínimo (${formatParts2(obtida)} < ${formatParts2(minimo)}).`,
      );
    }
  }

  if (inst.media_minima_geral_sem_pesos !== null) {
    const pisoSoma = mulParts(inst.media_minima_geral_sem_pesos, FIVE_PART);
    if (compareParts(soma5, pisoSoma) < 0) {
      motivos.push(
        "Média simples sem pesos abaixo do mínimo exigido " +
          `(soma exata ${formatParts2(soma5)} < ${formatParts2(pisoSoma)}; ` +
          `mínimo ${formatParts2(inst.media_minima_geral_sem_pesos)}).`,
      );
    }
  }

  if (
    of.min_geral !== null &&
    (inst.media_minima_geral_sem_pesos === null ||
      compareParts(of.min_geral, inst.media_minima_geral_sem_pesos) !== 0)
  ) {
    const pisoPond = mulParts(of.min_geral, somaPesos);
    if (compareParts(weightedSum, pisoPond) < 0) {
      motivos.push(
        "Média ponderada abaixo do mínimo geral exigido " +
          `(${fromScaled(notaScaled2, 2)} < ${formatParts2(of.min_geral)}).`,
      );
    }
  }

  return { notaScaled2, mediaScaled2, ok: motivos.length === 0, motivos };
}

/**
 * @param {InstituicaoDecodificada[]} instituicoes
 * @returns {LegalCitationOut[]}
 */
function buildCitacoesLegais(instituicoes) {
  /** @type {Record<string, readonly [string, string]>} */
  const resumos = {
    enem_usp: [
      "FUVEST — Edital ENEM-USP (ciclo 2027)",
      "Regras de inscrição própria, trava de até 3 opções, concorrência em AC/EP/PPI e " +
        "vínculo com o vestibular tradicional da FUVEST.",
    ],
    enem_unicamp: [
      "COMVEST — Edital Enem-Unicamp (ciclo 2027)",
      "Modalidade exclusiva para políticas afirmativas (EP, PPI, PcD e Trans) e " +
        "padronização estatística da redação NR = 500 + (N - M)*100/DP sobre inscritos " +
        "com nota de redação maior que zero.",
    ],
    unesp_enem: [
      "VUNESP — Edital Unesp-Enem (ciclo 2027)",
      "Aproveitamento automático da maior nota ponderada entre ENEM 2025 e 2026, média " +
        "simples mínima de 400 pontos e eliminação por nota zero em qualquer prova.",
    ],
  };

  /** @type {LegalCitationOut[]} */
  const out = [];
  for (const inst of instituicoes) {
    if (Object.hasOwn(resumos, inst.id)) {
      const pair = resumos[inst.id];
      out.push({
        norma: pair[0],
        dispositivo: "Editais e manuais oficiais do ciclo 2027",
        url_oficial: inst.url_oficial,
        resumo: pair[1],
        provisional: false,
      });
    }
  }
  return out;
}

/**
 * Executa simulação determinística "ENEM fora do SISU" com aritmética BigInt exata.
 * @param {EnemProprioInputRaw} entradaRaw
 * @param {unknown} rawCatalog
 * @param {{ catalogoSha256?: string | null }} [options]
 * @returns {EnemProprioResultOut}
 */
export function simularEnemForaSisu(entradaRaw, rawCatalog, options = {}) {
  const entrada = validateInput(entradaRaw);
  const decoded = isDecodedCatalog(rawCatalog)
    ? rawCatalog
    : decodeEnemProprioCatalog(rawCatalog);
  const shaOut =
    options.catalogoSha256 !== undefined ? options.catalogoSha256 : null;

  const edicoesOrdenadas = [...entrada.edicoes_enem].sort((a, b) => a.ano - b.ano);
  const edicoesInformadas = edicoesOrdenadas.map((ed) => ed.ano);
  const treineiroAnos = edicoesOrdenadas
    .filter((ed) => ed.treineiro)
    .map((ed) => ed.ano);

  /** @type {ResumoInstituicaoOut[]} */
  const instResumos = [];
  /** @type {EdicaoValidada[][]} */
  const instEdicoesValidas = [];
  /** @type {string[]} */
  const alertasGlobais = [
    "Processos próprios fora do SISU possuem calendários independentes e podem cobrar taxa " +
      "de inscrição própria, encerrando antes da abertura do SISU do MEC.",
  ];
  if (treineiroAnos.length > 0) {
    alertasGlobais.push(
      `Edição(ões) marcada(s) como treineiro ignorada(s): ${treineiroAnos.join(", ")}.`,
    );
  }

  for (const inst of decoded.instituicoes) {
    const { elegivelMod, elegiveis, motivoMod, alertas } = avaliarModalidadesInst(
      inst,
      entrada,
    );
    /** @type {EdicaoValidada[]} */
    const validasInst = [];
    /** @type {Record<string, string>} */
    const descartadasInst = {};

    if (inst.status_catalogo === "ativo") {
      const aceitasSet = new Set(inst.edicoes_aceitas);
      const aceitasTxt = inst.edicoes_aceitas.join("/");
      for (const ed of edicoesOrdenadas) {
        if (ed.treineiro) {
          descartadasInst[String(ed.ano)] =
            "Edição desconsiderada: participante como treineiro não concorre.";
          continue;
        }
        if (!aceitasSet.has(ed.ano)) {
          descartadasInst[String(ed.ano)] =
            `Edição ${ed.ano} não aceita por ${inst.titulo} (aceita: ${aceitasTxt}).`;
          continue;
        }
        validasInst.push(ed);
      }

      if (validasInst.length === 0) {
        alertas.push(
          `Nenhuma edição válida do ENEM para ${inst.titulo} (exige: ${aceitasTxt}).`,
        );
      }
      for (const alerta of alertas) {
        if (!alertasGlobais.includes(alerta)) {
          alertasGlobais.push(alerta);
        }
      }
    }

    instEdicoesValidas.push(validasInst);
    instResumos.push({
      id: inst.id,
      ies_sigla: inst.ies_sigla,
      titulo: inst.titulo,
      banca: inst.banca,
      uf: inst.uf,
      status_catalogo: inst.status_catalogo,
      vagas_total: inst.vagas_total,
      inscricoes_inicio: inst.inscricoes_inicio,
      inscricoes_fim: inst.inscricoes_fim,
      taxa_inscricao_centavos: inst.taxa_inscricao_centavos,
      taxa_inscricao_brl: formatBrlCentavosOpt(inst.taxa_inscricao_centavos),
      edicoes_aceitas: [...inst.edicoes_aceitas],
      max_opcoes: inst.max_opcoes,
      permite_ampla_concorrencia: inst.permite_ampla_concorrencia,
      redacao_padronizada: inst.redacao_padronizada,
      media_minima_geral_sem_pesos: formatPartsCanonicalOpt(
        inst.media_minima_geral_sem_pesos,
      ),
      exige_redacao_positiva: inst.exige_redacao_positiva,
      modalidades_disponiveis: [...inst.modalidades],
      modalidades_elegiveis: elegiveis,
      modalidades_detalhes: { ...inst.modalidades_detalhes },
      elegivel_modalidade: elegivelMod,
      motivo_modalidade: motivoMod,
      edicoes_validas: validasInst.map((ed) => ed.ano),
      edicoes_descartadas: descartadasInst,
      alertas_instituicao: alertas,
      url_oficial: inst.url_oficial,
      notas_normativas: inst.notas_normativas,
    });
  }

  const cursoFold = entrada.curso_busca ? foldText(entrada.curso_busca) : "";
  const campusFold = entrada.campus_busca ? foldText(entrada.campus_busca) : "";

  /** @type {Array<{ out: ResultadoOfertaOut; sortScore: bigint }>} */
  const resultadosAvaliados = [];
  let totalElegiveis = 0;

  for (const of of decoded.ofertas) {
    const inst = decoded.instituicoes[of.inst_idx];
    if (inst.status_catalogo !== "ativo") continue;
    if (
      entrada.instituicao !== "TODAS" &&
      inst.ies_sigla.toUpperCase() !== entrada.instituicao
    ) {
      continue;
    }
    if (entrada.grande_area && of.grande_area !== entrada.grande_area) continue;
    if (cursoFold && !foldText(of.curso).includes(cursoFold)) continue;
    if (campusFold) {
      const campusMatch = foldText(of.campus).includes(campusFold);
      const unidadeMatch =
        of.unidade !== null && foldText(of.unidade).includes(campusFold);
      if (!campusMatch && !unidadeMatch) continue;
    }

    const resumoInst = instResumos[of.inst_idx];
    const validasInst = instEdicoesValidas[of.inst_idx];

    /** @type {string[]} */
    const motivos = [];
    if (!resumoInst.elegivel_modalidade && resumoInst.motivo_modalidade) {
      motivos.push(resumoInst.motivo_modalidade);
    }

    /** @type {Record<string, string>} */
    const comparativo = {};
    /** @type {number | null} */
    let melhorEdicaoAno = null;
    /** @type {bigint | null} */
    let melhorNotaScaled2 = null;
    /** @type {bigint | null} */
    let melhorMediaScaled2 = null;
    let elegivelNota = false;

    if (validasInst.length === 0) {
      const aceitasTxt = inst.edicoes_aceitas.join("/");
      motivos.push(
        `Nenhuma edição válida informada para ${inst.titulo} (aceita: ${aceitasTxt}).`,
      );
    } else {
      let bestOk = -1;
      let bestScore = -1n;
      let bestYear = -1;
      /** @type {string[]} */
      let bestMotivos = [];

      for (const ed of validasInst) {
        const aval = avaliarEdicaoOferta(ed, inst, of);
        comparativo[String(ed.ano)] = fromScaled(aval.notaScaled2, 2);
        const okFlag = aval.ok ? 1 : 0;
        const isBetter =
          bestOk === -1 ||
          okFlag > bestOk ||
          (okFlag === bestOk &&
            (aval.notaScaled2 > bestScore ||
              (aval.notaScaled2 === bestScore && ed.ano > bestYear)));
        if (isBetter) {
          bestOk = okFlag;
          bestScore = aval.notaScaled2;
          bestYear = ed.ano;
          melhorEdicaoAno = ed.ano;
          melhorNotaScaled2 = aval.notaScaled2;
          melhorMediaScaled2 = aval.mediaScaled2;
          elegivelNota = aval.ok;
          bestMotivos = aval.motivos;
        }
      }
      if (!elegivelNota) {
        motivos.push(...bestMotivos);
      }
    }

    const elegivel = resumoInst.elegivel_modalidade && elegivelNota;
    if (elegivel) totalElegiveis += 1;

    /** @type {string[]} */
    const alertasOferta = [];
    if (inst.redacao_padronizada) {
      alertasOferta.push(
        "Redação bruta usada apenas como referência: a COMVEST padroniza via " +
          "NR = 500 + (N - M)*100/DP (inscritos com nota de redação > 0).",
      );
    }
    if (inst.id === "enem_usp") {
      alertasOferta.push(
        "Trava de até 3 opções antes da nota INEP; concorre em AC primeiro; " +
          "vínculo com a FUVEST tradicional.",
      );
    }

    resultadosAvaliados.push({
      sortScore: melhorNotaScaled2 !== null ? melhorNotaScaled2 : NEG_ONE_SCALED2,
      out: {
        id: of.id,
        inst_id: inst.id,
        ies_sigla: inst.ies_sigla,
        titulo_processo: inst.titulo,
        banca: inst.banca,
        uf: inst.uf,
        curso: of.curso,
        campus: of.campus,
        unidade: of.unidade,
        turno: of.turno,
        grande_area: of.grande_area,
        pesos: {
          cn: formatPartsCanonical(of.peso_cn),
          ch: formatPartsCanonical(of.peso_ch),
          lc: formatPartsCanonical(of.peso_lc),
          mt: formatPartsCanonical(of.peso_mt),
          red: formatPartsCanonical(of.peso_red),
        },
        minimos: {
          cn: formatPartsCanonicalOpt(of.min_cn),
          ch: formatPartsCanonicalOpt(of.min_ch),
          lc: formatPartsCanonicalOpt(of.min_lc),
          mt: formatPartsCanonicalOpt(of.min_mt),
          red: formatPartsCanonicalOpt(of.min_red),
          geral: formatPartsCanonicalOpt(of.min_geral),
        },
        media_minima_geral_sem_pesos: formatPartsCanonicalOpt(
          inst.media_minima_geral_sem_pesos,
        ),
        taxa_inscricao_centavos: inst.taxa_inscricao_centavos,
        taxa_inscricao_brl: resumoInst.taxa_inscricao_brl,
        inscricoes_inicio: inst.inscricoes_inicio,
        inscricoes_fim: inst.inscricoes_fim,
        max_opcoes: inst.max_opcoes,
        redacao_padronizada: inst.redacao_padronizada,
        melhor_edicao_ano: melhorEdicaoAno,
        nota_final:
          melhorNotaScaled2 !== null ? fromScaled(melhorNotaScaled2, 2) : null,
        media_simples_sem_pesos:
          melhorMediaScaled2 !== null ? fromScaled(melhorMediaScaled2, 2) : null,
        comparativo_por_edicao: comparativo,
        modalidades_elegiveis: [...resumoInst.modalidades_elegiveis],
        elegivel_modalidade: resumoInst.elegivel_modalidade,
        elegivel_nota: elegivelNota,
        elegivel,
        motivos_inelegibilidade: motivos,
        alertas_oferta: alertasOferta,
        vagas_ref: of.vagas_ref,
        referencia_corte_ac: formatPartsCanonicalOpt(of.referencia_corte_ac),
        url_oficial: inst.url_oficial,
      },
    });
  }

  const filtradas = entrada.somente_elegiveis
    ? resultadosAvaliados.filter((item) => item.out.elegivel)
    : resultadosAvaliados;

  filtradas.sort((a, b) => {
    const eligDiff = (a.out.elegivel ? 0 : 1) - (b.out.elegivel ? 0 : 1);
    if (eligDiff !== 0) return eligDiff;
    if (a.sortScore !== b.sortScore) return a.sortScore > b.sortScore ? -1 : 1;
    const siglaDiff = compareCodeUnits(a.out.ies_sigla, b.out.ies_sigla);
    if (siglaDiff !== 0) return siglaDiff;
    const cursoDiff = compareCodeUnits(a.out.curso, b.out.curso);
    if (cursoDiff !== 0) return cursoDiff;
    const campusDiff = compareCodeUnits(a.out.campus, b.out.campus);
    if (campusDiff !== 0) return campusDiff;
    return compareCodeUnits(a.out.id, b.out.id);
  });

  return {
    schema_catalogo: decoded.schema_name,
    schema_version: decoded.schema_version,
    catalogo_generated_at: decoded.generated_at,
    catalogo_sha256: shaOut,
    catalogo_fonte: decoded.fonte,
    catalogo_nota: decoded.nota,
    edicoes_informadas: edicoesInformadas,
    edicoes_treineiro_descartadas: treineiroAnos,
    instituicoes: instResumos,
    total_ofertas_avaliadas: resultadosAvaliados.length,
    total_ofertas_elegiveis: totalElegiveis,
    total_ofertas_filtradas: filtradas.length,
    ofertas: filtradas.slice(0, entrada.limite).map((item) => item.out),
    alertas: alertasGlobais,
    citacoes_legais: buildCitacoesLegais(decoded.instituicoes),
    aviso_legal: AVISO_LEGAL_ENEM_PROPRIO,
  };
}
