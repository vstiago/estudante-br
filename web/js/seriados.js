/**
 * Calculadoras determinísticas de vestibulares seriados (PAS-UnB, PISM, SSA, Provão SP, PSC).
 * Paridade 100% com src/estudante_br/acesso/seriados.py.
 */

import { AVISO_LEGAL_ACESSO, divRoundHalfUp, mulRoundHalfUp } from "./money.js";

function q2(val) {
  return mulRoundHalfUp(String(val), "1", 2);
}

export function calcularVestibularSeriado(entrada, seriadosRegras) {
  const progId = String(entrada.programa || "pism_ufjf");
  const prog = (seriadosRegras.programas || []).find((p) => p.id === progId);
  if (!prog) {
    throw new Error(`Programa seriado desconhecido: ${progId}`);
  }

  const parseOpt = (v) =>
    v === null || v === undefined || String(v).trim() === "" ? null : Number(v);

  const n1 = Number(entrada.nota_etapa_1 ?? 0);
  const n2 = parseOpt(entrada.nota_etapa_2);
  const n3 = parseOpt(entrada.nota_etapa_3);
  const alvo = parseOpt(entrada.nota_corte_alvo);

  if (n2 === null && n3 !== null) {
    throw new Error("Informe a nota da 2ª etapa antes de informar a nota da 3ª etapa.");
  }

  const notas = [n1, n2, n3];
  for (let i = 0; i < 3; i++) {
    const nota = notas[i];
    if (nota === null) continue;
    const minN = Number(prog.min_notas[i]);
    const maxN = Number(prog.max_notas[i]);
    if (nota < minN || nota > maxN) {
      throw new Error(
        `Nota da etapa ${i + 1} (${nota}) fora da faixa permitida [${minN}, ${maxN}] para ${prog.sigla}.`,
      );
    }
  }

  let pesoTotal = 0;
  let escoreMax = 0;
  let escoreAcum = 0;
  let pesoConcluido = 0;
  let etapasInformadas = 0;
  let pesoRestante = 0;
  let maxPonderadoRestante = 0;
  const maxRestantes = [];

  for (let i = 0; i < 3; i++) {
    const p = Number(prog.pesos[i]);
    const m = Number(prog.max_notas[i]);
    pesoTotal += p;
    escoreMax += mulRoundHalfUp(p, m, 2);
    if (notas[i] !== null) {
      escoreAcum += mulRoundHalfUp(notas[i], p, 2);
      pesoConcluido += p;
      etapasInformadas += 1;
    } else {
      pesoRestante += p;
      maxPonderadoRestante += mulRoundHalfUp(p, m, 2);
      maxRestantes.push(m);
    }
  }

  escoreAcum = q2(escoreAcum);
  escoreMax = q2(escoreMax);
  const percentualPeso = divRoundHalfUp(pesoConcluido * 100, pesoTotal, 2);
  const etapasRestantes = 3 - etapasInformadas;
  const alertas = [];

  let mediaNecessaria = null;
  let viavel = null;

  if (alvo !== null) {
    if (etapasRestantes === 0) {
      viavel = escoreAcum >= alvo;
      const diff = q2(escoreAcum - alvo);
      if (viavel) {
        alertas.push(`Escore final ${diff.toFixed(2)} acima da meta informada.`);
      } else {
        alertas.push(`Escore final ${Math.abs(diff).toFixed(2)} abaixo da meta informada.`);
      }
    } else {
      const falta = q2(alvo - escoreAcum);
      if (falta <= 0) {
        mediaNecessaria = 0;
        viavel = true;
        alertas.push("Meta já matematicamente alcançada com as notas acumuladas!");
      } else {
        mediaNecessaria = divRoundHalfUp(falta, pesoRestante, 2);
        viavel = falta <= q2(maxPonderadoRestante);
        if (!viavel) {
          alertas.push(
            `Meta matematicamente inalcançável: mesmo tirando nota máxima nas ${etapasRestantes} etapa(s) restante(s), o escore máximo seria ${q2(escoreAcum + maxPonderadoRestante).toFixed(2)}.`,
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
    nota_corte_alvo: alvo !== null ? q2(alvo) : null,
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
