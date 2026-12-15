/**
 * Criador offline Zero-PII de pacotes `.estudante-pack.json.gz`, importador CSV
 * e gerador/validador de pacotes via BYO-AI (Prompt + Colagem Direta de JSON).
 */

import { detectPII } from "./money.js";
import { ALLOWED_PACK_LICENSES, sha256Hex, validarPacoteEstudante } from "./estudo-sm2.js";

const VALID_EXAM_TYPES = new Set([
  "enem",
  "encceja_fund",
  "encceja_medio",
  "etec",
  "if_tecnico",
  "calibracao_mit",
]);

export const CSV_TEMPLATE_HEADER =
  "area;disciplina;assunto;enunciado;a;b;c;d;e;gabarito;explicacao";

export const CSV_TEMPLATE_SAMPLE = [
  CSV_TEMPLATE_HEADER,
  'Matematica;Matematica;Porcentagem e Descontos;"Uma apostila de R$ 120,00 recebeu desconto de 15% na feira do livro. Qual o valor final?";"R$ 100,00";"R$ 102,00";"R$ 105,00";"R$ 108,00";"R$ 110,00";B;"15% de 120 = 18; logo 120 - 18 = R$ 102,00."',
  'Ciencias da Natureza;Fisica;Velocidade Media;"Um onibus escolar percorre 90 km em 1,5 hora em rodovia. Qual foi sua velocidade escalar media?";"45 km/h";"50 km/h";"60 km/h";"65 km/h";"75 km/h";C;"v = 90 km / 1,5 h = 60 km/h."',
].join("\n");

export function slugifyPackId(title) {
  const raw = String(title || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9._-]+/g, "-")
    .replace(/^[._-]+|[._-]+$/g, "")
    .slice(0, 60);
  if (!raw || raw.length < 2 || !/^[a-z0-9][a-z0-9._-]+$/.test(raw)) {
    return "meu-pacote-estudo";
  }
  return raw;
}

function sanitizeQuestionId(rawId, prefix, index) {
  const clean = String(rawId || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9_-]+/g, "-")
    .replace(/^-+|-+$/g, "");
  if (clean) return clean.slice(0, 64);
  return `${prefix}-q${String(index + 1).padStart(2, "0")}`;
}

export function buildCustomEstudantePack({
  packId = null,
  title,
  description = "",
  examType = "enem",
  sourceLicense = "CC0-1.0",
  questions = [],
  createdAt = null,
} = {}) {
  const cleanTitle = String(title || "").trim();
  if (cleanTitle.length < 3) {
    throw new Error("Informe um título com ao menos 3 caracteres para o pacote.");
  }
  const cleanDesc =
    String(description || "").trim() ||
    `Pacote autoral criado offline no navegador (${cleanTitle}).`;
  const titleDescPii = detectPII(`${cleanTitle} ${cleanDesc}`);
  if (titleDescPii.length > 0) {
    throw new Error(`Título ou descrição contém padrão proibido pela política Zero-PII (${titleDescPii.join(", ")}).`);
  }

  const finalPackId = packId ? slugifyPackId(packId) : slugifyPackId(cleanTitle);
  const cleanExam = VALID_EXAM_TYPES.has(examType) ? examType : "enem";
  const cleanLicense = ALLOWED_PACK_LICENSES.has(sourceLicense) ? sourceLicense : "CC0-1.0";
  const isoDate =
    createdAt && /^\d{4}-\d{2}-\d{2}$/.test(String(createdAt))
      ? String(createdAt)
      : new Date().toISOString().slice(0, 10);

  if (!Array.isArray(questions) || questions.length === 0) {
    throw new Error("Adicione ao menos 1 questão válida antes de salvar ou exportar o pacote.");
  }

  const seenIds = new Set();
  const normalizedQuestions = questions.map((item, idx) => {
    let qid = sanitizeQuestionId(item?.id, finalPackId, idx);
    while (seenIds.has(qid)) {
      qid = `${finalPackId}-q${String(idx + 1).padStart(2, "0")}-${seenIds.size}`;
    }
    seenIds.add(qid);

    const rawAlts = item?.alternatives && typeof item.alternatives === "object" ? item.alternatives : {};
    const alts = {};
    for (const letter of ["A", "B", "C", "D", "E"]) {
      const candidate = rawAlts[letter] ?? rawAlts[letter.toLowerCase()] ?? "";
      const txt = String(candidate || "").trim();
      if (txt) alts[letter] = txt;
    }

    const qNotice =
      String(item?.copyright_notice || "").trim() ||
      `Questão autoral criada localmente (${cleanLicense}) no módulo Zero-PII estudante-br.`;

    return {
      id: qid,
      exam_type: VALID_EXAM_TYPES.has(item?.exam_type) ? item.exam_type : cleanExam,
      year:
        Number.isFinite(Number(item?.year)) && Number(item.year) >= 1998
          ? Math.round(Number(item.year))
          : 2026,
      area: String(item?.area || "Geral").trim() || "Geral",
      discipline: String(item?.discipline || "Revisão").trim() || "Revisão",
      topic: String(item?.topic || "Questão autoral").trim() || "Questão autoral",
      question_kind: "objetiva",
      stem: String(item?.stem || "").trim(),
      has_image_dependency: false,
      alt_text: null,
      alternatives: alts,
      correct_option: String(item?.correct_option || "").trim().toUpperCase(),
      rubric_criteria: [],
      explanation:
        String(item?.explanation || "").trim() ||
        "Consulte seu caderno de estudos e revise os conceitos desta questão.",
      official_caderno_url: null,
      copyright_notice: qNotice,
      source_license: cleanLicense,
      source_reference: "estudante-br://estudo/local-builder",
      contains_third_party_copyright: false,
    };
  });

  const pack = {
    schema_version: "1.0",
    pack_id: finalPackId,
    title: cleanTitle,
    description: cleanDesc,
    exam_type: cleanExam,
    source_license: cleanLicense,
    copyright_notice: `Pacote autoral local (${cleanLicense}) sem conteúdo de terceiros.`,
    source_reference: "estudante-br://estudo/local-builder",
    contains_third_party_copyright: false,
    is_core_bundle_safe: true,
    created_at: isoDate,
    questions: normalizedQuestions,
  };

  const validation = validarPacoteEstudante(pack, { requireCoreSafe: true });
  if (!validation.valido) {
    throw new Error(validation.erros.join(" | "));
  }
  return pack;
}

function parseCsvMatrix(text, delimiter) {
  const rows = [];
  let row = [];
  let cell = "";
  let inQuotes = false;
  const s = String(text || "").replace(/\r\n/g, "\n").replace(/\r/g, "\n");
  for (let i = 0; i < s.length; i++) {
    const ch = s[i];
    if (inQuotes) {
      if (ch === '"') {
        if (s[i + 1] === '"') {
          cell += '"';
          i += 1;
        } else {
          inQuotes = false;
        }
      } else {
        cell += ch;
      }
    } else if (ch === '"') {
      inQuotes = true;
    } else if (ch === delimiter) {
      row.push(cell);
      cell = "";
    } else if (ch === "\n") {
      row.push(cell);
      if (row.some((c) => c.trim() !== "")) rows.push(row);
      row = [];
      cell = "";
    } else {
      cell += ch;
    }
  }
  row.push(cell);
  if (row.some((c) => c.trim() !== "")) rows.push(row);
  return rows;
}

function foldHeaderName(val) {
  return String(val || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .trim()
    .toLowerCase()
    .replace(/\s+/g, "_");
}

function detectDelimiter(headerLine) {
  let semicolons = 0;
  let commas = 0;
  let inQ = false;
  for (let i = 0; i < headerLine.length; i++) {
    const ch = headerLine[i];
    if (ch === '"') inQ = !inQ;
    else if (!inQ) {
      if (ch === ";") semicolons += 1;
      else if (ch === ",") commas += 1;
    }
  }
  return semicolons >= commas && semicolons > 0 ? ";" : ",";
}

export function parseQuestionsCsv(rawText, defaults = {}) {
  const cleaned = String(rawText || "").replace(/^\uFEFF/, "").trim();
  if (!cleaned) {
    return { questions: [], errors: ["Arquivo CSV vazio."] };
  }
  const firstLine = cleaned.split(/\r?\n/, 1)[0] || "";
  const delimiter = detectDelimiter(firstLine);
  const matrix = parseCsvMatrix(cleaned, delimiter);
  if (matrix.length < 2) {
    return { questions: [], errors: ["CSV deve conter cabeçalho e ao menos 1 linha de questão."] };
  }

  const headers = matrix[0].map(foldHeaderName);
  const colIndex = {};
  const aliases = {
    area: ["area", "area_conhecimento"],
    discipline: ["disciplina", "discipline", "materia"],
    topic: ["assunto", "topic", "tema"],
    stem: ["enunciado", "stem", "pergunta", "questao"],
    a: ["a", "alt_a", "alternativa_a"],
    b: ["b", "alt_b", "alternativa_b"],
    c: ["c", "alt_c", "alternativa_c"],
    d: ["d", "alt_d", "alternativa_d"],
    e: ["e", "alt_e", "alternativa_e"],
    correct: ["gabarito", "correta", "resposta", "correct_option"],
    explanation: ["explicacao", "explanation", "comentario", "resolucao"],
  };
  for (const [key, names] of Object.entries(aliases)) {
    colIndex[key] = headers.findIndex((h) => names.includes(h));
  }
  if (
    colIndex.stem < 0 ||
    colIndex.a < 0 ||
    colIndex.b < 0 ||
    colIndex.c < 0 ||
    colIndex.d < 0 ||
    colIndex.correct < 0
  ) {
    return {
      questions: [],
      errors: [
        "Cabeçalho CSV inválido. Inclua colunas obrigatórias: enunciado, a, b, c, d e gabarito.",
      ],
    };
  }

  const questions = [];
  const errors = [];
  const getCell = (row, key) => {
    const idx = colIndex[key];
    return idx >= 0 && idx < row.length ? String(row[idx] || "").trim() : "";
  };

  for (let r = 1; r < matrix.length; r++) {
    const lineNum = r + 1;
    const row = matrix[r];
    const stem = getCell(row, "stem");
    const alts = {};
    for (const [lower, upper] of [
      ["a", "A"],
      ["b", "B"],
      ["c", "C"],
      ["d", "D"],
      ["e", "E"],
    ]) {
      const txt = getCell(row, lower);
      if (txt) alts[upper] = txt;
    }
    const correct = getCell(row, "correct").toUpperCase();
    const explanation = getCell(row, "explanation");
    const area = getCell(row, "area") || defaults.area || "Geral";
    const discipline = getCell(row, "discipline") || defaults.discipline || "Revisão";
    const topic = getCell(row, "topic") || defaults.topic || "Importado CSV";

    if (!stem) {
      errors.push(`Linha ${lineNum}: enunciado vazio.`);
      continue;
    }
    if (Object.keys(alts).length < 4 || !correct || !(correct in alts)) {
      errors.push(`Linha ${lineNum}: exige alternativas A–D preenchidas e gabarito válido.`);
      continue;
    }
    const piiHits = detectPII(
      [area, discipline, topic, stem, explanation, ...Object.values(alts)].join(" "),
    );
    if (piiHits.length > 0) {
      errors.push(`Linha ${lineNum}: bloqueada pela política Zero-PII (${piiHits.join(", ")}).`);
      continue;
    }

    questions.push({
      exam_type: defaults.examType || "enem",
      area,
      discipline,
      topic,
      stem,
      alternatives: alts,
      correct_option: correct,
      explanation: explanation || "Revise o enunciado e a resolução desta questão.",
    });
  }

  return { questions, errors };
}

export async function encodePackToGzipBytes(pack) {
  const jsonText = JSON.stringify(pack) + "\n";
  const rawBytes = new TextEncoder().encode(jsonText);
  let outBytes = rawBytes;
  let isGzip = false;
  if (typeof CompressionStream === "function") {
    const cs = new CompressionStream("gzip");
    const stream = new Blob([rawBytes]).stream().pipeThrough(cs);
    const ab = await new Response(stream).arrayBuffer();
    outBytes = new Uint8Array(ab);
    isGzip = true;
  }
  const shaGzip = await sha256Hex(outBytes);
  return {
    gzBytes: outBytes,
    sha256_gzip: shaGzip,
    size_bytes: outBytes.byteLength,
    isGzip,
    filename: `${pack.pack_id}.estudante-pack.json.gz`,
  };
}

export function buildByoAiPackPrompt({
  tema = "Eletrodinâmica e Leis de Ohm",
  examType = "enem",
  quantidade = 10,
  area = "Geral",
} = {}) {
  const cleanTema = String(tema || "").trim() || "Revisão Geral";
  const cleanArea = String(area || "").trim() || "Geral";
  const pii = detectPII(`${cleanTema} ${cleanArea}`);
  if (pii.length > 0) {
    throw new Error(`Tema contém padrão proibido pela política Zero-PII (${pii.join(", ")}).`);
  }
  const cleanExam = VALID_EXAM_TYPES.has(examType) ? examType : "enem";
  const qtd = Math.max(1, Math.min(30, Math.round(Number(quantidade) || 10)));
  const slug = slugifyPackId(`byo-${cleanExam}-${cleanTema}`).slice(0, 48);

  return [
    `Crie ${qtd} questões INÉDITAS e 100% autorais no estilo ${cleanExam.toUpperCase()} sobre "${cleanTema}" (área sugerida: ${cleanArea}).`,
    "Responda SOMENTE com um único objeto JSON válido seguindo exatamente este contrato (.estudante-pack schema_version 1.0):",
    "",
    "```json",
    JSON.stringify(
      {
        schema_version: "1.0",
        pack_id: slug,
        title: `Simulado ${cleanTema} (${qtd} questões)`,
        description: `Questões inéditas para treino offline sobre ${cleanTema}.`,
        exam_type: cleanExam,
        source_license: "CC0-1.0",
        copyright_notice: "Questões inéditas geradas por IA sem conteúdo de terceiros.",
        source_reference: "estudante-br://estudo/byo-ai",
        contains_third_party_copyright: false,
        is_core_bundle_safe: true,
        created_at: new Date().toISOString().slice(0, 10),
        questions: [
          {
            id: `${slug}-01`,
            exam_type: cleanExam,
            year: 2026,
            area: cleanArea,
            discipline: "Disciplina",
            topic: cleanTema,
            question_kind: "objetiva",
            stem: "Enunciado completo, claro e 100% textual (sem imagens externas).",
            has_image_dependency: false,
            alt_text: null,
            alternatives: {
              A: "Alternativa A",
              B: "Alternativa B",
              C: "Alternativa C",
              D: "Alternativa D",
              E: "Alternativa E",
            },
            correct_option: "B",
            rubric_criteria: [],
            explanation: "Explicação passo a passo da resposta correta.",
            official_caderno_url: null,
            copyright_notice: "Questão autoral CC0-1.0.",
            source_license: "CC0-1.0",
            source_reference: "estudante-br://estudo/byo-ai",
            contains_third_party_copyright: false,
          },
        ],
      },
      null,
      2,
    ),
    "```",
    "",
    "Regras obrigatórias: (1) zero poemas, charges, letras de música ou trechos de terceiros protegidos por direitos autorais; (2) zero imagens externas (`has_image_dependency: false`); (3) exatamente A-E válidas e `correct_option` correta; (4) zero CPF, e-mail, telefone ou dados pessoais.",
  ].join("\n");
}

function stripMarkdownCodeFence(rawText) {
  const trimmed = String(rawText || "").trim();
  const fenced = /^```(?:json)?\s*\n?([\s\S]*?)\n?```\s*$/i.exec(trimmed);
  if (fenced) {
    return fenced[1].trim();
  }
  return trimmed;
}

export async function parseAndValidatePastedPackJson(rawText) {
  const unwrapped = stripMarkdownCodeFence(rawText);
  if (!unwrapped) {
    throw new Error("Cole um JSON válido antes de validar ou importar.");
  }
  let parsed;
  try {
    parsed = JSON.parse(unwrapped);
  } catch (err) {
    throw new Error(`JSON inválido: ${err instanceof Error ? err.message : String(err)}`);
  }
  const rootPii = detectPII(`${parsed?.title || ""} ${parsed?.description || ""}`);
  if (rootPii.length > 0) {
    throw new Error(`Pacote rejeitado pela política Zero-PII (${rootPii.join(", ")}).`);
  }
  const preCheck = validarPacoteEstudante(parsed);
  if (!preCheck.valido) {
    throw new Error(preCheck.erros.join(" | "));
  }
  const encoded = await encodePackToGzipBytes(parsed);
  const validation = validarPacoteEstudante(parsed, { actualSha256: encoded.sha256_gzip });
  if (!validation.valido) {
    throw new Error(validation.erros.join(" | "));
  }
  return {
    pack: parsed,
    ...encoded,
    validation,
  };
}
