/**
 * Calculadoras determinísticas de vestibulares seriados (PAS-UnB, PISM, SSA, Provão SP, PSC).
 * Paridade 100% com src/estudante_br/acesso/seriados.py.
 */

import { AVISO_LEGAL_ACESSO, parseBigScaled } from "./money.js";

const SCALE = 8;
const SCALE_SQ = SCALE * 2;

function roundScaledToQ2(val, currentScale) {
  const diff = currentScale - 2;
  const neg = val < 0n;
  const absVal = neg ? -val : val;
  let q;
  if (diff > 0) {
    const div = 10n ** BigInt(diff);
    q = absVal / div;
    if ((absVal % div) * 2n >= div) q += 1n;
  } else if (diff < 0) {
    q = absVal * 10n ** BigInt(-diff);
  } else {
    q = absVal;
  }
  return Number(neg ? -q : q) / 100;
}

function divScaledToQ2(num, den) {
  if (den === 0n) return 0;
  const neg = (num < 0n) !== (den < 0n);
  const absA = num < 0n ? -num : num;
  const absB = den < 0n ? -den : den;
  const scaled = absA * 100n;
  let q = scaled / absB;
  if ((scaled % absB) * 2n >= absB) q += 1n;
  return Number(neg ? -q : q) / 100;
}

export function calcularVestibularSeriado(entrada, seriadosRegras) {
  const progId = String(entrada.programa || "pism_ufjf");
  const prog = (seriadosRegras.programas || []).find((p) => p.id === progId);
  if (!prog) {
    throw new Error(`Programa seriado desconhecido: ${progId}`);
  }

  const parseOpt = (v, label) => {
    if (v === null || v === undefined || String(v).trim() === "") return null;
    const num = Number(v);
    if (!Number.isFinite(num)) {
      throw new Error(`Valor inválido para ${label}.`);
    }
    return { raw: String(v).trim(), num, big: parseBigScaled(v, SCALE) };
  };

  const n1 = parseOpt(entrada.nota_etapa_1 ?? 0, "nota da 1ª etapa");
  if (n1 === null) throw new Error("Nota da 1ª etapa é obrigatória.");
  const n2 = parseOpt(entrada.nota_etapa_2, "nota da 2ª etapa");
  const n3 = parseOpt(entrada.nota_etapa_3, "nota da 3ª etapa");
  const alvo = parseOpt(entrada.nota_corte_alvo, "nota de corte alvo");
  if (alvo !== null && alvo.num < 0) {
    throw new Error("Nota de corte alvo deve ser >= 0.");
  }

  if (n2 === null && n3 !== null) {
    throw new Error("Informe a nota da 2ª etapa antes de informar a nota da 3ª etapa.");
  }

  const notas = [n1, n2, n3];
  for (let i = 0; i < 3; i++) {
    const nota = notas[i];
    if (nota === null) continue;
    const minN = Number(prog.min_notas[i]);
    const maxN = Number(prog.max_notas[i]);
    if (!Number.isFinite(nota.num) || nota.num < minN || nota.num > maxN) {
      throw new Error(
        `Nota da etapa ${i + 1} (${nota.num}) fora da faixa permitida [${minN}, ${maxN}] para ${prog.sigla}.`,
      );
    }
  }

  let pesoTotalBig = 0n;
  let escoreMaxBig = 0n;
  let escoreAcumBig = 0n;
  let pesoConcluidoBig = 0n;
  let etapasInformadas = 0;
  let pesoRestanteBig = 0n;
  let maxPondRestBig = 0n;
  const maxRestantes = [];

  for (let i = 0; i < 3; i++) {
    const pBig = parseBigScaled(prog.pesos[i], SCALE);
    const mBig = parseBigScaled(prog.max_notas[i], SCALE);
    pesoTotalBig += pBig;
    escoreMaxBig += pBig * mBig;
    if (notas[i] !== null) {
      escoreAcumBig += notas[i].big * pBig;
      pesoConcluidoBig += pBig;
      etapasInformadas += 1;
    } else {
      pesoRestanteBig += pBig;
      maxPondRestBig += pBig * mBig;
      maxRestantes.push(Number(prog.max_notas[i]));
    }
  }

  const escoreAcum = roundScaledToQ2(escoreAcumBig, SCALE_SQ);
  const escoreMax = roundScaledToQ2(escoreMaxBig, SCALE_SQ);
  const percentualPeso = divScaledToQ2(pesoConcluidoBig * 100n, pesoTotalBig);
  const etapasRestantes = 3 - etapasInformadas;
  const alertas = [];

  let mediaNecessaria = null;
  let viavel = null;

  if (alvo !== null) {
    const alvoBig = alvo.big * 10n ** BigInt(SCALE);
    if (etapasRestantes === 0) {
      viavel = escoreAcumBig >= alvoBig;
      const diff = roundScaledToQ2(escoreAcumBig - alvoBig, SCALE_SQ);
      if (viavel) {
        alertas.push(`Escore final ${diff.toFixed(2)} acima da meta informada.`);
      } else {
        alertas.push(`Escore final ${Math.abs(diff).toFixed(2)} abaixo da meta informada.`);
      }
    } else {
      const faltaBig = alvoBig - escoreAcumBig;
      if (faltaBig <= 0n) {
        mediaNecessaria = 0;
        viavel = true;
        alertas.push("Meta já matematicamente alcançada com as notas acumuladas!");
      } else {
        mediaNecessaria = divScaledToQ2(faltaBig, pesoRestanteBig * 10n ** BigInt(SCALE));
        viavel = faltaBig <= maxPondRestBig;
        if (!viavel) {
          const maxFinal = roundScaledToQ2(escoreAcumBig + maxPondRestBig, SCALE_SQ);
          alertas.push(
            `Meta matematicamente inalcançável: mesmo tirando nota máxima nas ${etapasRestantes} etapa(s) restante(s), o escore máximo seria ${maxFinal.toFixed(2)}.`,
          );
        } else {
          alertas.push(
            `Você precisa de média mínima de ${mediaNecessaria.toFixed(2)} por etapa restante (teto da última etapa: ${maxRestantes[maxRestantes.length - 1]}).`,
          );
        }
      }
    }
  }

  if (prog.nota_eliminatoria_redacao) {
    alertas.push(
      `Atenção: ${prog.sigla} possui critério eliminatório para redação zerada na etapa final.`,
    );
  }

  return {
    programa: prog.id,
    sigla: prog.sigla,
    nome: prog.nome,
    banca: prog.banca,
    uf: prog.uf,
    escala_tipo: prog.escala_tipo,
    escore_acumulado: escoreAcum,
    escore_maximo_total: escoreMax,
    percentual_concluido_peso: percentualPeso,
    etapas_informadas: etapasInformadas,
    etapas_restantes: etapasRestantes,
    nota_corte_alvo: alvo !== null ? roundScaledToQ2(alvo.big, SCALE) : null,
    media_minima_necessaria_restante: mediaNecessaria,
    viavel,
    alertas,
    url_oficial: prog.url_oficial,
    citacoes_legais: [
      {
        norma: `Edital ${prog.sigla}`,
        dispositivo: `Banca ${prog.banca} (${prog.uf})`,
        url_oficial: prog.url_oficial,
      },
    ],
    aviso_legal: AVISO_LEGAL_ACESSO,
  };
}
