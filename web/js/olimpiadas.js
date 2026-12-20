/**
 * Consultor determinístico de Vagas Olímpicas e calendário de olimpíadas científicas.
 * Paridade 100% com src/estudante_br/acesso/olimpiadas.py.
 */

import { AVISO_LEGAL_ACESSO } from "./money.js";

export function consultarVagasOlimpicas(entrada, olimpiadasVagas) {
  const olimpiada = String(entrada.olimpiada || "OBMEP").toUpperCase();
  const medalha = String(entrada.medalha || "ouro").toLowerCase();
  const ufFilter = entrada.uf ? String(entrada.uf).trim().toUpperCase() : "";
  const areaFilter = entrada.area ? String(entrada.area).trim().toLowerCase() : "";

  const encontradas = (olimpiadasVagas.instituicoes || [])
    .filter((inst) => {
      if (!inst.olimpiadas.includes(olimpiada)) return false;
      if (!inst.medalhas_aceitas.includes(medalha)) return false;
      if (ufFilter && inst.uf.toUpperCase() !== ufFilter) return false;
      if (areaFilter && !inst.areas.some((a) => a.toLowerCase().includes(areaFilter))) return false;
      return true;
    })
    .map((inst) => ({
      id: inst.id,
      sigla: inst.sigla,
      nome: inst.nome,
      uf: inst.uf,
      areas: [...inst.areas],
      criterio: inst.criterio,
      url_oficial: inst.url_oficial,
    }))
    .sort((a, b) => {
      if (a.uf !== b.uf) return a.uf < b.uf ? -1 : 1;
      return a.sigla === b.sigla ? 0 : a.sigla < b.sigla ? -1 : 1;
    });

  const calendarioGeral = (olimpiadasVagas.calendario || []).map((c) => ({ ...c }));
  const calSel = calendarioGeral.find((c) => c.olimpiada === olimpiada) || null;

  const alertas = [];
  if (encontradas.length === 0) {
    alertas.push(
      "Nenhuma instituição encontrada com essa combinação exata de olimpíada, medalha e filtros. Remova o filtro de UF/área ou verifique medalhas aceitas nos editais.",
    );
  }
  if (medalha === "mencao_honrosa") {
    alertas.push(
      "Menção honrosa é aceita por menos instituições e costuma pontuar menos que medalhas de ouro, prata ou bronze.",
    );
  }
  if (olimpiadasVagas.meta?.nota) {
    alertas.push(olimpiadasVagas.meta.nota);
  }

  return {
    olimpiada,
    medalha,
    ano_calendario: Number(olimpiadasVagas.meta?.ano_calendario ?? 2027),
    total_elegiveis: encontradas.length,
    instituicoes: encontradas,
    calendario_olimpiada: calSel,
    calendario_geral: calendarioGeral,
    alertas,
    citacoes_legais: encontradas.slice(0, 4).map((item) => ({
      norma: `Edital ${item.sigla}`,
      dispositivo: "Vagas Olímpicas / Competições Científicas",
      url_oficial: item.url_oficial,
    })),
    aviso_legal: AVISO_LEGAL_ACESSO,
  };
}
