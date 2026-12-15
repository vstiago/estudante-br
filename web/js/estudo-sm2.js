/**
 * Estudo Offline Opt-In Zero-PII:
 * - Agendador determinístico SuperMemo SM-2 (paridade 100% com src/estudante_br/estudo/sm2.py)
 * - Validador e carregador de pacotes `.estudante-pack.json.gz` (SHA-256 + LDA + WCAG)
 * - Armazenamento local em IndexedDB (`estudante_br_estudo_v1`) com backup JSON anônimo e wipe total
 */

import { detectPII, parseBigScaled } from "./money.js";

export const ESTUDO_DB_NAME = "estudante_br_estudo_v1";
export const ESTUDO_DB_VERSION = 1;

export const ALLOWED_PACK_LICENSES = new Set([
  "MIT",
  "Apache-2.0",
  "CC-BY-4.0",
  "CC0-1.0",
  "Public-Domain-BR",
]);

const BLOCKED_SOURCE_PATTERNS = [
  ["yunger7/enem-api / enem.dev (GPL-2.0 incompatível)", /yunger7|enem-api|enem\.dev/i],
  ["BLUEX v1 sem licença explícita", /\bbluex[\s_-]?v?1\b|portuguese-benchmark-datasets\/bluex(?!v2)/i],
  ["Licença GPL/AGPL incompatível", /\b(?:a?gpl(?:-[23](?:\.0)?)?|all[\s_-]+rights[\s_-]+reserved)\b/i],
];

const BROKEN_VISUAL_RE =
  /\[(?:imagem|figura|grafico|gráfico|tabela)\s*(?:ausente|nao\s*disponivel|não\s*disponível)?\]|\b(?:imagem\s+ausente|figura\s+ausente|missing\s+image)\b/i;

const DESCRICOES_QUALIDADE = {
  0: "Apagão total — erro completo; retorna ao Caderno de Erros para amanhã (1 dia).",
  1: "Resposta incorreta, mas lembrou após ver o gabarito; reforço em 1 dia.",
  2: "Resposta incorreta, porém parecia familiar; reforço no Caderno de Erros em 1 dia.",
  3: "Acerto com dificuldade significativa; consolida sequência com revisão reforçada.",
  4: "Acerto bom após breve hesitação; avança no ciclo normal.",
  5: "Acerto imediato e seguro; maior aumento do fator de facilidade.",
};

function todayIsoUtc() {
  return new Date().toISOString().slice(0, 10);
}

function addDaysIso(isoDate, days) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(isoDate || "").trim());
  if (!m) {
    throw new Error(`Data base inválida para SM-2 (use YYYY-MM-DD): '${isoDate}'.`);
  }
  const ms = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])) + Number(days) * 86400000;
  return new Date(ms).toISOString().slice(0, 10);
}

export function calcularRevisaoSm2(rawInput = {}) {
  const inp = rawInput || {};
  const q = Number(inp.qualidade);
  if (!Number.isInteger(q) || q < 0 || q > 5) {
    throw new Error("qualidade deve ser um número inteiro de 0 a 5.");
  }
  const rep = Math.max(0, Math.round(Number(inp.repeticoes_anteriores ?? 0)));
  const prevInterval = Math.max(0, Math.round(Number(inp.intervalo_anterior_dias ?? 0)));
  const efScaled = Number(parseBigScaled(inp.fator_facilidade_anterior ?? "2.50", 2));
  if (efScaled < 130 || efScaled > 400) {
    throw new Error("fator_facilidade_anterior deve estar entre 1.30 e 4.00.");
  }
  const dataRevisao = String(inp.data_revisao || todayIsoUtc()).slice(0, 10);

  const gap = 5 - q;
  const deltaCent = 10 - gap * (8 + gap * 2);
  const novoEfCent = Math.max(130, efScaled + deltaCent);
  const novoEf = novoEfCent / 100;

  let repeticoesNovas = 0;
  let intervaloNovoDias = 1;
  let entraCadernoErros = true;
  let revisaoReforcada = true;
  let recomendacao = "";

  if (q < 3) {
    repeticoesNovas = 0;
    intervaloNovoDias = 1;
    entraCadernoErros = true;
    revisaoReforcada = true;
    recomendacao =
      "Item encaminhado ao Caderno de Erros (nota < 3). Revise a resolução completa " +
      "e refaça em 1 dia para reconstruir retenção.";
  } else {
    if (rep === 0) {
      intervaloNovoDias = 1;
    } else if (rep === 1) {
      intervaloNovoDias = 6;
    } else {
      intervaloNovoDias = Math.max(1, Math.floor((prevInterval * novoEfCent + 50) / 100));
    }
    repeticoesNovas = rep + 1;
    entraCadernoErros = false;
    revisaoReforcada = q === 3;
    recomendacao =
      q === 3
        ? `Acerto com esforço (q=3): próxima revisão agendada para ${intervaloNovoDias} dia(s), mantendo alerta de revisão reforçada na mesma semana.`
        : `Retenção sólida (q=${q}): sequência avançou para ${repeticoesNovas} acerto(s) e próxima revisão em ${intervaloNovoDias} dia(s).`;
  }

  const proximaData = addDaysIso(dataRevisao, intervaloNovoDias);
  return {
    qualidade: q,
    descricao_qualidade: DESCRICOES_QUALIDADE[q],
    repeticoes_novas: repeticoesNovas,
    intervalo_novo_dias: intervaloNovoDias,
    fator_facilidade_novo: Number(novoEf.toFixed(2)),
    data_revisao: dataRevisao,
    proxima_revisao_data: proximaData,
    entra_caderno_erros: entraCadernoErros,
    revisao_reforcada: revisaoReforcada,
    recomendacao,
  };
}

export async function sha256Hex(rawInput) {
  const bytes =
    rawInput instanceof Uint8Array
      ? rawInput
      : rawInput instanceof ArrayBuffer
        ? new Uint8Array(rawInput)
        : new TextEncoder().encode(String(rawInput ?? ""));
  if (!globalThis.crypto?.subtle) {
    throw new Error("WebCrypto SHA-256 indisponível neste contexto.");
  }
  const digest = await globalThis.crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

export async function decodePackArrayBuffer(arrayBuffer) {
  const bytes = arrayBuffer instanceof Uint8Array ? arrayBuffer : new Uint8Array(arrayBuffer);
  const shaGzip = await sha256Hex(bytes);
  let jsonText;
  if (bytes.length >= 2 && bytes[0] === 0x1f && bytes[1] === 0x8b) {
    if (typeof DecompressionStream !== "function") {
      throw new Error("DecompressionStream('gzip') indisponível neste navegador.");
    }
    const ds = new DecompressionStream("gzip");
    const stream = new Blob([bytes]).stream().pipeThrough(ds);
    const ab = await new Response(stream).arrayBuffer();
    jsonText = new TextDecoder("utf-8", { fatal: true }).decode(ab);
  } else {
    jsonText = new TextDecoder("utf-8", { fatal: true }).decode(bytes);
  }
  const pack = JSON.parse(jsonText);
  return { pack, sha256_gzip: shaGzip, size_bytes: bytes.byteLength };
}

export function validarPacoteEstudante(
  pack,
  { expectedSha256 = null, actualSha256 = null, requireCoreSafe = false } = {},
) {
  const erros = [];
  if (expectedSha256 && actualSha256) {
    const exp = String(expectedSha256).trim().toLowerCase();
    if (exp !== String(actualSha256).trim().toLowerCase()) {
      erros.push(`SHA-256 divergente: esperado ${exp}, obtido ${actualSha256}.`);
    }
  }
  if (!pack || typeof pack !== "object" || Array.isArray(pack)) {
    erros.push("Estrutura JSON inválida para `.estudante-pack.json.gz`.");
    return { valido: false, erros, total_questions: 0 };
  }
  if (pack.schema_version !== "1.0") {
    erros.push(`schema_version '${pack.schema_version}' não suportada (esperado '1.0').`);
  }
  if (!/^[a-z0-9][a-z0-9._-]+$/.test(String(pack.pack_id || ""))) {
    erros.push("pack_id ausente ou inválido.");
  }
  if (!ALLOWED_PACK_LICENSES.has(pack.source_license)) {
    erros.push(`Licença '${pack.source_license}' não permitida na política LDA.`);
  }
  const rootProv = `${pack.copyright_notice || ""} ${pack.source_reference || ""} ${pack.source_license || ""}`;
  for (const [reason, pat] of BLOCKED_SOURCE_PATTERNS) {
    if (pat.test(rootProv)) erros.push(`Pacote bloqueado (LDA): ${reason}`);
  }
  if (!String(pack.copyright_notice || "").trim() || !String(pack.source_reference || "").trim()) {
    erros.push("Metadados obrigatórios copyright_notice e source_reference ausentes.");
  }
  if (requireCoreSafe && (!pack.is_core_bundle_safe || pack.contains_third_party_copyright)) {
    erros.push("Pacote não cumpre critério core-safe (sem direitos de terceiros).");
  }

  const questions = Array.isArray(pack.questions) ? pack.questions : [];
  if (questions.length === 0) {
    erros.push("Pacote sem questões.");
  }
  const seenIds = new Set();
  for (const q of questions) {
    const qid = String(q?.id || "");
    if (!qid || seenIds.has(qid)) {
      erros.push(`ID de questão inválido ou duplicado: '${qid}'.`);
      continue;
    }
    seenIds.add(qid);
    const qProv = `${q.copyright_notice || ""} ${q.source_reference || ""} ${q.source_license || ""}`;
    for (const [reason, pat] of BLOCKED_SOURCE_PATTERNS) {
      if (pat.test(qProv)) erros.push(`Questão '${qid}' bloqueada (LDA): ${reason}`);
    }
    if (!ALLOWED_PACK_LICENSES.has(q.source_license)) {
      erros.push(`Questão '${qid}' com licença não permitida: '${q.source_license}'.`);
    }
    if (BROKEN_VISUAL_RE.test(String(q.stem || ""))) {
      erros.push(`Questão '${qid}' contém placeholder visual quebrado.`);
    }
    if (q.has_image_dependency && String(q.alt_text || "").trim().length < 20) {
      erros.push(`Questão '${qid}' depende de imagem e exige alt_text >= 20 caracteres.`);
    }
    if (q.question_kind !== "discursiva_rubrica") {
      const alts = q.alternatives && typeof q.alternatives === "object" ? q.alternatives : {};
      if (Object.keys(alts).length < 4 || !q.correct_option || !(q.correct_option in alts)) {
        erros.push(`Questão objetiva '${qid}' exige >= 4 alternativas e gabarito válido.`);
      }
    } else if (!Array.isArray(q.rubric_criteria) || q.rubric_criteria.length === 0) {
      erros.push(`Questão discursiva '${qid}' exige rubric_criteria.`);
    }
    if (
      detectPII(q.stem).length > 0 ||
      detectPII(q.explanation).length > 0 ||
      detectPII(q.alt_text || "").length > 0
    ) {
      erros.push(`Questão '${qid}' contém padrão proibido pela política Zero-PII.`);
    }
  }

  return {
    valido: erros.length === 0,
    pack_id: pack.pack_id,
    title: pack.title,
    exam_type: pack.exam_type,
    source_license: pack.source_license,
    total_questions: questions.length,
    sha256_gzip: actualSha256 || null,
    erros,
  };
}

export async function loadSameOriginPack(packUrl, manifestUrl = null) {
  let expectedSha = null;
  if (manifestUrl) {
    const manRes = await fetch(manifestUrl);
    if (!manRes.ok) {
      throw new Error(`Falha ao carregar manifesto do pacote (${manRes.status}).`);
    }
    const manJson = await manRes.json();
    expectedSha = manJson?.sha256_gzip || null;
  }
  const res = await fetch(packUrl);
  if (!res.ok) {
    throw new Error(`Falha ao carregar pacote offline (${res.status}).`);
  }
  const ab = await res.arrayBuffer();
  const decoded = await decodePackArrayBuffer(ab);
  const val = validarPacoteEstudante(decoded.pack, {
    expectedSha256: expectedSha,
    actualSha256: decoded.sha256_gzip,
  });
  if (!val.valido) {
    throw new Error(val.erros.join("; "));
  }
  return { pack: decoded.pack, sha256_gzip: decoded.sha256_gzip, validation: val };
}

function createMemoryBackedStore() {
  const packs = new Map();
  const cards = new Map();
  return {
    backend: "memory",
    async savePack(pack, sha256Gzip) {
      packs.set(pack.pack_id, {
        pack_id: pack.pack_id,
        title: pack.title,
        exam_type: pack.exam_type,
        source_license: pack.source_license,
        copyright_notice: pack.copyright_notice,
        sha256_gzip: sha256Gzip || null,
        total_questions: pack.questions.length,
        pack,
      });
    },
    async listPacks() {
      return Array.from(packs.values());
    },
    async getPack(packId) {
      return packs.get(packId)?.pack || null;
    },
    async listCards(packId = null) {
      const all = Array.from(cards.values());
      return packId ? all.filter((c) => c.pack_id === packId) : all;
    },
    async putCard(card) {
      cards.set(card.card_key, { ...card });
    },
    async replaceAll(packEntries, cardEntries) {
      packs.clear();
      cards.clear();
      for (const p of packEntries) packs.set(p.pack_id, p);
      for (const c of cardEntries) cards.set(c.card_key, c);
    },
    async wipe() {
      packs.clear();
      cards.clear();
    },
    async deletePack(packId) {
      packs.delete(packId);
      for (const [k, c] of cards.entries()) {
        if (c.pack_id === packId) {
          cards.delete(k);
        }
      }
    },
  };
}

function openIdb(idbFactory) {
  return new Promise((resolve, reject) => {
    const req = idbFactory.open(ESTUDO_DB_NAME, ESTUDO_DB_VERSION);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains("packs")) {
        db.createObjectStore("packs", { keyPath: "pack_id" });
      }
      if (!db.objectStoreNames.contains("cards")) {
        db.createObjectStore("cards", { keyPath: "card_key" });
      }
      if (!db.objectStoreNames.contains("sessions")) {
        db.createObjectStore("sessions", { keyPath: "session_id" });
      }
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error || new Error("Erro ao abrir IndexedDB local."));
  });
}

function idbTx(db, storeNames, mode, fn) {
  return new Promise((resolve, reject) => {
    const tx = db.transaction(storeNames, mode);
    const out = fn(tx);
    tx.oncomplete = () => resolve(out);
    tx.onerror = () => reject(tx.error || new Error("Erro na transação IndexedDB."));
  });
}

function idbGetAll(store) {
  return new Promise((resolve, reject) => {
    const req = store.getAll();
    req.onsuccess = () => resolve(req.result || []);
    req.onerror = () => reject(req.error);
  });
}

function idbGet(store, key) {
  return new Promise((resolve, reject) => {
    const req = store.get(key);
    req.onsuccess = () => resolve(req.result || null);
    req.onerror = () => reject(req.error);
  });
}

export function createEstudoStore(idbFactory = null) {
  const idb =
    idbFactory || (typeof globalThis !== "undefined" ? globalThis.indexedDB || null : null);
  if (!idb) {
    return createMemoryBackedStore();
  }
  const fallback = createMemoryBackedStore();
  return {
    backend: "indexeddb",
    async _db() {
      try {
        return await openIdb(idb);
      } catch {
        return null;
      }
    },
    async savePack(pack, sha256Gzip) {
      const db = await this._db();
      if (!db) return fallback.savePack(pack, sha256Gzip);
      try {
        await idbTx(db, ["packs"], "readwrite", (tx) => {
          tx.objectStore("packs").put({
            pack_id: pack.pack_id,
            title: pack.title,
            exam_type: pack.exam_type,
            source_license: pack.source_license,
            copyright_notice: pack.copyright_notice,
            sha256_gzip: sha256Gzip || null,
            total_questions: pack.questions.length,
            pack,
          });
        });
      } finally {
        db.close();
      }
    },
    async listPacks() {
      const db = await this._db();
      if (!db) return fallback.listPacks();
      try {
        return await new Promise((resolve, reject) => {
          const tx = db.transaction(["packs"], "readonly");
          idbGetAll(tx.objectStore("packs")).then(resolve, reject);
        });
      } finally {
        db.close();
      }
    },
    async getPack(packId) {
      const db = await this._db();
      if (!db) return fallback.getPack(packId);
      try {
        const rec = await new Promise((resolve, reject) => {
          const tx = db.transaction(["packs"], "readonly");
          idbGet(tx.objectStore("packs"), packId).then(resolve, reject);
        });
        return rec?.pack || null;
      } finally {
        db.close();
      }
    },
    async listCards(packId = null) {
      const db = await this._db();
      if (!db) return fallback.listCards(packId);
      try {
        const all = await new Promise((resolve, reject) => {
          const tx = db.transaction(["cards"], "readonly");
          idbGetAll(tx.objectStore("cards")).then(resolve, reject);
        });
        return packId ? all.filter((c) => c.pack_id === packId) : all;
      } finally {
        db.close();
      }
    },
    async putCard(card) {
      const db = await this._db();
      if (!db) return fallback.putCard(card);
      try {
        await idbTx(db, ["cards"], "readwrite", (tx) => {
          tx.objectStore("cards").put({ ...card });
        });
      } finally {
        db.close();
      }
    },
    async replaceAll(packEntries, cardEntries) {
      const db = await this._db();
      if (!db) return fallback.replaceAll(packEntries, cardEntries);
      try {
        await idbTx(db, ["packs", "cards"], "readwrite", (tx) => {
          const pStore = tx.objectStore("packs");
          const cStore = tx.objectStore("cards");
          pStore.clear();
          cStore.clear();
          for (const p of packEntries) pStore.put(p);
          for (const c of cardEntries) cStore.put(c);
        });
      } finally {
        db.close();
      }
    },
    async wipe() {
      await fallback.wipe();
      const db = await this._db();
      if (!db) return;
      try {
        await idbTx(db, ["packs", "cards", "sessions"], "readwrite", (tx) => {
          tx.objectStore("packs").clear();
          tx.objectStore("cards").clear();
          tx.objectStore("sessions").clear();
        });
      } finally {
        db.close();
      }
    },
    async deletePack(packId) {
      await fallback.deletePack(packId);
      const db = await this._db();
      if (!db) return;
      try {
        const allCards = await new Promise((resolve, reject) => {
          const tx = db.transaction(["cards"], "readonly");
          idbGetAll(tx.objectStore("cards")).then(resolve, reject);
        });
        await idbTx(db, ["packs", "cards"], "readwrite", (tx) => {
          tx.objectStore("packs").delete(packId);
          const cardStore = tx.objectStore("cards");
          for (const c of allCards) {
            if (c.pack_id === packId) {
              cardStore.delete(c.card_key);
            }
          }
        });
      } finally {
        db.close();
      }
    },
  };
}

let defaultStore = null;

export function getDefaultEstudoStore() {
  if (!defaultStore) {
    defaultStore = createEstudoStore();
  }
  return defaultStore;
}

export async function recordStudyOutcome(
  store,
  { packId, question, qualidade, reviewDate = todayIsoUtc() },
) {
  const activeStore = store || getDefaultEstudoStore();
  const cardKey = `${packId}::${question.id}`;
  const existingCards = await activeStore.listCards(packId);
  const prev = existingCards.find((c) => c.card_key === cardKey) || {
    card_key: cardKey,
    pack_id: packId,
    question_id: question.id,
    area: question.area,
    discipline: question.discipline,
    topic: question.topic,
    repeticoes: 0,
    intervalo_dias: 0,
    fator_facilidade: 2.5,
    proxima_revisao_data: reviewDate,
    caderno_erros: false,
    ultima_qualidade: null,
    total_revisoes: 0,
  };

  const sm2 = calcularRevisaoSm2({
    qualidade,
    repeticoes_anteriores: prev.repeticoes,
    intervalo_anterior_dias: prev.intervalo_dias,
    fator_facilidade_anterior: prev.fator_facilidade,
    data_revisao: reviewDate,
  });

  const updated = {
    card_key: cardKey,
    pack_id: packId,
    question_id: question.id,
    area: question.area,
    discipline: question.discipline,
    topic: question.topic,
    repeticoes: sm2.repeticoes_novas,
    intervalo_dias: sm2.intervalo_novo_dias,
    fator_facilidade: sm2.fator_facilidade_novo,
    proxima_revisao_data: sm2.proxima_revisao_data,
    caderno_erros: sm2.entra_caderno_erros,
    ultima_qualidade: qualidade,
    total_revisoes: Number(prev.total_revisoes || 0) + 1,
    ultima_revisao_data: reviewDate,
  };
  await activeStore.putCard(updated);
  return { card: updated, sm2 };
}

export async function listDueAndErrorCards(store, referenceDate = todayIsoUtc(), packId = null) {
  const activeStore = store || getDefaultEstudoStore();
  const cards = await activeStore.listCards(packId);
  const due = cards
    .filter((c) => String(c.proxima_revisao_data || "") <= referenceDate)
    .sort((a, b) => String(a.proxima_revisao_data).localeCompare(String(b.proxima_revisao_data)));
  const errors = cards.filter((c) => Boolean(c.caderno_erros));
  return { due, errors, all: cards };
}

export async function exportEstudoProgressJson(store) {
  const activeStore = store || getDefaultEstudoStore();
  const cards = await activeStore.listCards();
  const packs = await activeStore.listPacks();
  const payload = {
    schema_version: "1.0",
    exported_at: todayIsoUtc(),
    zero_pii: true,
    packs_meta: packs.map((p) => ({
      pack_id: p.pack_id,
      title: p.title,
      sha256_gzip: p.sha256_gzip || null,
      total_questions: p.total_questions || p.pack?.questions?.length || 0,
    })),
    cards: cards.map((c) => ({
      card_key: c.card_key,
      pack_id: c.pack_id,
      question_id: c.question_id,
      area: c.area,
      discipline: c.discipline,
      topic: c.topic,
      repeticoes: c.repeticoes,
      intervalo_dias: c.intervalo_dias,
      fator_facilidade: c.fator_facilidade,
      proxima_revisao_data: c.proxima_revisao_data,
      caderno_erros: Boolean(c.caderno_erros),
      ultima_qualidade: c.ultima_qualidade,
      total_revisoes: c.total_revisoes,
      ultima_revisao_data: c.ultima_revisao_data || null,
    })),
  };
  return JSON.stringify(payload, null, 2);
}

export async function importEstudoProgressJson(store, jsonText) {
  const piiHits = detectPII(jsonText);
  if (piiHits.length > 0) {
    throw new Error(`Backup rejeitado pela política Zero-PII (${piiHits.join(", ")}).`);
  }
  const parsed = JSON.parse(jsonText);
  if (!parsed || parsed.schema_version !== "1.0" || !Array.isArray(parsed.cards)) {
    throw new Error("Arquivo de progresso inválido para restauração local.");
  }
  const activeStore = store || getDefaultEstudoStore();
  let imported = 0;
  for (const c of parsed.cards) {
    if (!c?.card_key || !c?.pack_id || !c?.question_id) continue;
    await activeStore.putCard({
      card_key: String(c.card_key),
      pack_id: String(c.pack_id),
      question_id: String(c.question_id),
      area: String(c.area || ""),
      discipline: String(c.discipline || ""),
      topic: String(c.topic || ""),
      repeticoes: Math.max(0, Number(c.repeticoes || 0)),
      intervalo_dias: Math.max(0, Number(c.intervalo_dias || 0)),
      fator_facilidade: Math.max(1.3, Math.min(4, Number(c.fator_facilidade || 2.5))),
      proxima_revisao_data: String(c.proxima_revisao_data || todayIsoUtc()),
      caderno_erros: Boolean(c.caderno_erros),
      ultima_qualidade: c.ultima_qualidade ?? null,
      total_revisoes: Math.max(0, Number(c.total_revisoes || 0)),
      ultima_revisao_data: c.ultima_revisao_data || null,
    });
    imported += 1;
  }
  return imported;
}

export async function deletePackFromStore(store, packId) {
  if (!packId) return;
  const activeStore = store || getDefaultEstudoStore();
  if (typeof activeStore.deletePack === "function") {
    await activeStore.deletePack(String(packId));
  }
}

export async function wipeEstudoStore(store = null) {
  const activeStore = store || getDefaultEstudoStore();
  await activeStore.wipe();
}
