/**
 * Estimador histórico Acertos -> Faixa TRI (ENEM) e gerador de cronograma .ics.
 * Paridade 100% com src/estudante_br/estudo/tri_cronograma.py.
 */

import { AVISO_LEGAL_ACESSO, divRoundHalfUp, mulRoundHalfUp } from "./money.js";

function q2(val) {
  return mulRoundHalfUp(String(val), "1", 2);
}

function interpolar(pontos, acertos) {
  const ordered = [...pontos].sort((a, b) => a.acertos - b.acertos);
  if (acertos <= ordered[0].acertos) {
    return ordered[0].vals.map((v) => q2(v));
  }
  const last = ordered[ordered.length - 1];
  if (acertos >= last.acertos) {
    return last.vals.map((v) => q2(v));
  }
  for (let i = 0; i < ordered.length - 1; i++) {
    const p0 = ordered[i];
    const p1 = ordered[i + 1];
    if (p0.acertos <= acertos && acertos <= p1.acertos) {
      if (p1.acertos === p0.acertos) {
        return p0.vals.map((v) => q2(v));
      }
      const t = (acertos - p0.acertos) / (p1.acertos - p0.acertos);
      return [0, 1, 2].map((j) => {
        const y0 = Number(p0.vals[j]);
        const y1 = Number(p1.vals[j]);
        return q2(y0 + (y1 - y0) * t);
      });
    }
  }
  return last.vals.map((v) => q2(v));
}

function gerarIcs(blocos, semanas) {
  const linhas = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//estudante-br//Cronograma TRI//PT",
    "CALSCALE:GREGORIAN",
  ];
  const diasDt = ["20270301", "20270302", "20270303", "20270304", "20270305", "20270306"];
  blocos.forEach((b, i) => {
    const dt = diasDt[i % diasDt.length];
    linhas.push(
      "BEGIN:VEVENT",
      `UID:estudante-br-cron-${i + 1}@local`,
      `DTSTART;VALUE=DATE:${dt}`,
      `RRULE:FREQ=WEEKLY;COUNT=${semanas}`,
      `SUMMARY:Estudo ${b.disciplina} (${b.horas_semana.toFixed(2)}h/semana)`,
      "DESCRIPTION:Bloco gerado offline pelo estudante-br (pesos do curso + SM-2).",
      "END:VEVENT",
    );
  });
  linhas.push("END:VCALENDAR");
  return `${linhas.join("\r\n")}\r\n`;
}

export function estimarTriECronograma(entrada, triFaixas) {
  const acertos = {
    lc: Math.max(0, Math.min(45, Number(entrada.acertos_lc ?? 30))),
    ch: Math.max(0, Math.min(45, Number(entrada.acertos_ch ?? 30))),
    cn: Math.max(0, Math.min(45, Number(entrada.acertos_cn ?? 25))),
    mt: Math.max(0, Math.min(45, Number(entrada.acertos_mt ?? 30))),
  };
  const red = q2(Number(entrada.nota_redacao_estimada ?? 800));
  const pesos = {
    lc: Number(entrada.peso_lc ?? 1),
    ch: Number(entrada.peso_ch ?? 1),
    cn: Number(entrada.peso_cn ?? 1),
    mt: Number(entrada.peso_mt ?? 1),
    redacao: Number(entrada.peso_redacao ?? 1),
  };
  const horasSemana = Number(entrada.horas_estudo_semana ?? 15);
  const semanas = Math.max(1, Number(entrada.semanas_ate_prova ?? 20));
  const nomesArea = {
    lc: "Linguagens (LC)",
    ch: "Humanas (CH)",
    cn: "Natureza (CN)",
    mt: "Matemática (MT)",
  };

  const faixas = [];
  const mins = {};
  const meds = {};
  const maxs = {};
  for (const code of ["lc", "ch", "cn", "mt"]) {
    const pts = (triFaixas.pontos || []).map((p) => ({
      acertos: Number(p.acertos),
      vals: p[code],
    }));
    const [lo, md, hi] = interpolar(pts, acertos[code]);
    mins[code] = lo;
    meds[code] = md;
    maxs[code] = hi;
    faixas.push({
      area: nomesArea[code],
      acertos: acertos[code],
      tri_min: lo,
      tri_mediana: md,
      tri_max: hi,
    });
  }

  const somaPesos = pesos.lc + pesos.ch + pesos.cn + pesos.mt + pesos.redacao;
  const media = (vals) => {
    const num =
      vals.lc * pesos.lc +
      vals.ch * pesos.ch +
      vals.cn * pesos.cn +
      vals.mt * pesos.mt +
      red * pesos.redacao;
    return divRoundHalfUp(num, somaPesos, 2);
  };

  const horasSm2 = mulRoundHalfUp(horasSemana, "0.15", 2);
  const horasConteudo = q2(horasSemana - horasSm2);
  const dias = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado"];
  const rotulos = [
    ["lc", "Linguagens (LC)"],
    ["ch", "Humanas (CH)"],
    ["cn", "Natureza (CN)"],
    ["mt", "Matemática (MT)"],
    ["redacao", "Redação"],
  ];
  const blocos = rotulos.map(([k, label], idx) => ({
    disciplina: label,
    horas_semana: divRoundHalfUp(horasConteudo * pesos[k], somaPesos, 2),
    dia_sugerido: dias[idx],
  }));
  blocos.push({
    disciplina: "Revisão Espaçada SM-2",
    horas_semana: horasSm2,
    dia_sugerido: dias[5],
  });

  const ics = gerarIcs(blocos, semanas);
  return {
    edicoes_referencia: triFaixas.meta?.edicoes_referencia || "ENEM 2021-2025 (INEP)",
    faixas_areas: faixas,
    media_ponderada_min: media(mins),
    media_ponderada_mediana: media(meds),
    media_ponderada_max: media(maxs),
    horas_revisao_sm2: horasSm2,
    cronograma_semanal: blocos,
    ics_conteudo: ics,
    alertas: triFaixas.meta?.nota ? [triFaixas.meta.nota] : [],
    citacoes_legais: [
      {
        norma: "Microdados Públicos do ENEM (INEP)",
        dispositivo: `Referência histórica ${triFaixas.meta?.edicoes_referencia || "ENEM 2021-2025 (INEP)"}`,
        url_oficial:
          "https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/microdados/enem",
      },
    ],
    aviso_legal: AVISO_LEGAL_ACESSO,
  };
}
