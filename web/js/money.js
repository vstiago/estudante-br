// @ts-check
/**
 * Utilitários monetários exatos (BigInt + ROUND_HALF_UP), dobra de texto e guarda Zero-PII.
 * Garante paridade exata com Python Decimal(ROUND_HALF_UP) sem erro de ponto flutuante IEEE-754.
 */

/** @typedef {string | number | bigint | null | undefined} DecimalInput */
/** @typedef {{ salario_minimo: { mensal: DecimalInput } }} SalarioMinimoParams */

const DEC_SCALE = 8;
const DEC_MULT = 10n ** BigInt(DEC_SCALE);

export const AVISO_LEGAL =
  "Resultado informativo baseado exclusivamente na legislação educacional, trabalhista e " +
  "assistencial vigente e nos dados anônimos declarados. Não substitui editais oficiais das " +
  "instituições de ensino (IES), Termo de Adesão do MEC, análise da CPSA/CRAS, fiscalização " +
  "do MTE ou Defensoria Pública, nem constitui parecer jurídico.";

export const AVISO_LEGAL_ESTUDO =
  "Módulo estático, determinístico, Zero-AI e Zero-PII baseado na Grade Específica do INEP " +
  "(Cartilha do Participante do ENEM), algoritmo SM-2 e auditoria LDA (Lei nº 9.610/1998). " +
  "O linter estrutural opcional opera apenas em memória RAM sem persistir rascunhos e não " +
  "avalia profundidade argumentativa, pertinência temática nem desvios sutis de norma culta.";

export const AVISO_LEGAL_ACESSO =
  "Resultado informativo baseado exclusivamente nas normas federais do SISU, Lei de Cotas, " +
  "ProUni, FIES e Pé-de-Meia Licenciaturas aplicáveis aos dados anônimos declarados. " +
  "Regras de bônus regional e exigências documentais podem variar por edital da IES ou decisão " +
  "judicial; confirme sempre no Portal Acesso Único e no edital oficial da instituição.";

export const AVISO_LEGAL_ENEM_PROPRIO =
  "Resultado informativo baseado exclusivamente nos editais próprios de cada instituição/banca " +
  "(FUVEST, COMVEST, VUNESP, Cebraspe, CEPS e DSEA), independentes do SISU e do Portal Acesso " +
  "Único, aplicados aos dados anônimos declarados. Prazos, taxas, pesos, pisos mínimos e regras " +
  "de reserva de vagas estão sujeitos a retificação anual; confirme sempre no edital oficial " +
  "vigente de cada instituição.";

export const AVISO_LEGAL_TRABALHO =
  "Resultado informativo baseado exclusivamente na Lei do Estágio (Lei nº 11.788/2008), CLT " +
  "(arts. 428-433), Lei nº 10.097/2000, Lei nº 14.914/2024 (PNAES), Lei nº 12.933/2013 e " +
  "normativos de bolsas CNPq/CAPES aplicáveis aos dados anônimos declarados. Convenções " +
  "coletivas (CCT/ACT), editais locais ou pareceres do CRAS/MTE podem trazer condições mais " +
  "benéficas ou específicas; não substitui orientação sindical ou jurídica.";

export const AVISO_LEGAL_TECNICO_EJA =
  "Resultado informativo baseado exclusivamente na legislação educacional federal " +
  "(LDB, Lei nº 12.711/2012, Lei nº 14.723/2023, Portarias INEP nº 7/2026 e nº 15/2026, " +
  "Programa Partiu IF) e normas estaduais de referência (Decreto SP nº 49.602/2005 e " +
  "Lei SP nº 18.167/2025) aplicadas aos dados anônimos declarados. Regras operacionais, " +
  "calendários, bancas e documentação variam por edital da instituição certificadora ou " +
  "escola técnica; confirme sempre no edital oficial.";

export const AVISO_LEGAL_BASICA =
  "Resultado informativo baseado exclusivamente na legislação educacional e consumerista federal " +
  "(LDB Lei nº 9.394/1996, Lei nº 14.945/2024, Lei nº 14.818/2024, Decreto-Lei nº 1.044/1969, " +
  "Lei nº 6.202/1975, Lei nº 13.796/2019, Res. CNE/CEB nº 2/2018, ECA, LBI Lei nº 13.146/2015, " +
  "Lei nº 15.100/2025, Lei nº 12.886/2013, Lei nº 9.870/1999 e CDC) aplicada aos dados " +
  "anônimos declarados. Normas estaduais/municipais, regimentos escolares ou contratos podem " +
  "prever condições adicionais; não substitui atendimento da secretaria de educação, " +
  "Conselho Tutelar, Procon ou Defensoria Pública.";

export const AVISO_LEGAL_CATALOGOS =
  "Consulta informativa sobre snapshots compilados de dados abertos oficiais do INEP/MEC " +
  "(Censo Escolar da Educação Básica 2024, Suplemento de Cursos Técnicos, IDEB 2025 e CNCT). " +
  "Ofertas de cursos, turnos, disponibilidade de vagas, sala de AEE e documentação devem ser " +
  "confirmadas diretamente na instituição de ensino ou secretaria de educação.";

export const FORBIDDEN_PII_KEYS = new Set([
  "cpf",
  "nis",
  "pis",
  "pasep",
  "nit",
  "nome",
  "nome_completo",
  "nome_estudante",
  "nome_aluno",
  "name",
  "full_name",
  "primeiro_nome",
  "sobrenome",
  "endereco",
  "address",
  "logradouro",
  "cep",
  "rg",
  "telefone",
  "celular",
  "phone",
  "email",
  "data_nascimento",
  "birth_date",
  "ctps",
  "titulo_eleitor",
  "titulo_eleitoral",
  "numero_inscricao_enem",
  "inscricao_enem",
  "numero_enem",
  "nu_inscricao",
  "nu_sequencial",
  "co_escola",
  "matricula",
  "numero_matricula",
  "ra",
  "registro_academico",
  "numero_tce",
  "numero_cie",
  "numero_dne",
  "id_jovem_codigo",
  "numero_cadunico",
  "codigo_familiar",
  "contrato_fies",
  "numero_contrato",
  "numero_protocolo",
  "cid",
  "cid10",
  "cid11",
  "laudo_numero",
  "conta_bancaria",
  "numero_conta",
  "agencia",
  "chave_pix",
  "pix",
  "mae",
  "nome_mae",
  "pai",
  "nome_pai",
  "senha",
  "token",
]);

/** @type {ReadonlyArray<readonly [string, RegExp]>} */
const PII_PATTERNS = [
  ["CPF formatado", /\b\d{3}\.\d{3}\.\d{3}-\d{2}\b/],
  ["CPF numérico (11 dígitos)", /\b\d{11}\b/],
  ["NIS/PIS formatado", /\b\d{3}\.\d{5}\.\d{2}-\d\b/],
  ["Inscrição ENEM (12 dígitos)", /\b2\d{11}\b/],
  ["RG formatado", /\b\d{1,2}\.\d{3}\.\d{3}-[\dxX]\b/],
  ["e-mail", /\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b/],
  ["telefone/celular", /\b(?:\+?55\s?)?\(?\d{2}\)?\s?9?\d{4}-\d{4}\b/],
  ["código CID", /\bCID[-\s]?(?:10|11)?\s*:?\s*[A-Z]\d{2}(?:\.\d)?\b/i],
];

/**
 * @param {DecimalInput} val
 * @param {number} [targetScale]
 * @returns {bigint}
 */
export function parseBigScaled(val, targetScale = DEC_SCALE) {
  if (val === null || val === undefined || val === "") return 0n;
  const s = String(val).trim().replace(",", ".");
  if (!s) return 0n;
  const neg = s.startsWith("-");
  const clean = neg || s.startsWith("+") ? s.slice(1) : s;
  if (!/^\d+(?:\.\d+)?$/.test(clean)) {
    throw new Error(`Valor numérico inválido: '${val}'.`);
  }
  const [intPart = "0", fracPart = ""] = clean.split(".");
  const padded = (fracPart + "0".repeat(targetScale + 1)).slice(0, targetScale + 1);
  const mainDigits = padded.slice(0, targetScale);
  const nextDigit = Number(padded.slice(targetScale, targetScale + 1) || "0");
  let raw = BigInt((intPart || "0") + mainDigits);
  if (nextDigit >= 5) raw += 1n;
  return neg ? -raw : raw;
}

/**
 * @param {bigint} scaledVal
 * @param {number} currentScale
 * @param {number} decimals
 * @returns {number}
 */
function roundBigScaledToNumber(scaledVal, currentScale, decimals) {
  const diff = currentScale - decimals;
  const neg = scaledVal < 0n;
  const absVal = neg ? -scaledVal : scaledVal;
  let q;
  if (diff > 0) {
    const div = 10n ** BigInt(diff);
    q = absVal / div;
    const rem = absVal % div;
    if (rem * 2n >= div) q += 1n;
  } else if (diff < 0) {
    q = absVal * 10n ** BigInt(-diff);
  } else {
    q = absVal;
  }
  const signed = neg ? -q : q;
  return Number(signed) / 10 ** decimals;
}

/**
 * @param {DecimalInput} value
 * @param {number} [decimals]
 * @returns {number}
 */
export function roundHalfUp(value, decimals = 2) {
  const scaled = parseBigScaled(value, decimals + 4);
  return roundBigScaledToNumber(scaled, decimals + 4, decimals);
}

/**
 * @param {DecimalInput} value
 * @returns {number}
 */
export function quantizeBRL(value) {
  return roundHalfUp(value, 2);
}

/**
 * @param {DecimalInput} a
 * @param {DecimalInput} b
 * @returns {number}
 */
export function addBRL(a, b) {
  const sa = parseBigScaled(a, 2);
  const sb = parseBigScaled(b, 2);
  return Number(sa + sb) / 100;
}

/**
 * @param {DecimalInput} a
 * @param {DecimalInput} b
 * @returns {number}
 */
export function subBRL(a, b) {
  const sa = parseBigScaled(a, 2);
  const sb = parseBigScaled(b, 2);
  return Number(sa - sb) / 100;
}

/**
 * @param {DecimalInput} a
 * @param {DecimalInput} b
 * @param {number} [decimals]
 * @returns {number}
 */
export function mulRoundHalfUp(a, b, decimals = 2) {
  const sa = parseBigScaled(a, DEC_SCALE);
  const sb = parseBigScaled(b, DEC_SCALE);
  return roundBigScaledToNumber(sa * sb, DEC_SCALE * 2, decimals);
}

/**
 * @param {DecimalInput} a
 * @param {DecimalInput} b
 * @param {DecimalInput} c
 * @param {number} [decimals]
 * @returns {number}
 */
export function mul3RoundHalfUp(a, b, c, decimals = 2) {
  const sa = parseBigScaled(a, DEC_SCALE);
  const sb = parseBigScaled(b, DEC_SCALE);
  const sc = parseBigScaled(c, DEC_SCALE);
  return roundBigScaledToNumber(sa * sb * sc, DEC_SCALE * 3, decimals);
}

/**
 * @param {DecimalInput} num
 * @param {DecimalInput} den
 * @param {number} [decimals]
 * @returns {number}
 */
export function divRoundHalfUp(num, den, decimals = 2) {
  const a = parseBigScaled(num, DEC_SCALE);
  const b = parseBigScaled(den, DEC_SCALE);
  if (b === 0n) return 0;
  const neg = (a < 0n) !== (b < 0n);
  const absA = a < 0n ? -a : a;
  const absB = b < 0n ? -b : b;
  const factor = 10n ** BigInt(decimals);
  const scaled = absA * factor;
  let q = scaled / absB;
  const rem = scaled % absB;
  if (rem * 2n >= absB) q += 1n;
  const signed = neg ? -q : q;
  return Number(signed) / 10 ** decimals;
}

/**
 * @param {DecimalInput} num
 * @param {DecimalInput} den
 * @returns {number}
 */
export function ceilDiv(num, den) {
  const a = parseBigScaled(num, DEC_SCALE);
  const b = parseBigScaled(den, DEC_SCALE);
  if (b <= 0n || a <= 0n) return 0;
  return Number((a + b - 1n) / b);
}

/**
 * @param {DecimalInput} value
 * @returns {string}
 */
export function formatBRL(value) {
  const num = quantizeBRL(value);
  const [intPart, decPart] = num.toFixed(2).split(".");
  const sign = intPart.startsWith("-") ? "-" : "";
  const digits = sign ? intPart.slice(1) : intPart;
  const grouped = digits.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  return `R$ ${sign}${grouped},${decPart}`;
}

/**
 * @param {SalarioMinimoParams} params
 * @param {DecimalInput} fator
 * @returns {number}
 */
export function tetoEmSM(params, fator) {
  return mulRoundHalfUp(params.salario_minimo.mensal, fator, 2);
}

/**
 * @param {unknown} value
 * @returns {string}
 */
export function foldText(value) {
  return String(value || "")
    .trim()
    .toUpperCase()
    .replace(/\s+/g, " ")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "");
}

/**
 * @param {unknown} value
 * @returns {string[]}
 */
export function detectPII(value) {
  /** @type {string[]} */
  const hits = [];
  if (value === null || value === undefined) return hits;
  const text = String(value);
  for (const [label, regex] of PII_PATTERNS) {
    if (regex.test(text)) {
      hits.push(label);
    }
  }
  return hits;
}

/**
 * @param {ReadonlyArray<readonly [string, unknown]>} fields
 * @returns {string | null}
 */
export function checkTextFieldPII(fields) {
  for (const [label, value] of fields) {
    if (!value) continue;
    const hits = detectPII(value);
    if (hits.length > 0) {
      return `Possível dado pessoal (${hits.join(", ")}) detectado em "${label}". Remova dados pessoais para continuar.`;
    }
  }
  return null;
}

/**
 * @param {DecimalInput} value
 * @param {number} [decimals]
 * @returns {string}
 */
export function toFixedStr(value, decimals = 2) {
  return roundHalfUp(value, decimals).toFixed(decimals);
}

export { DEC_MULT };
