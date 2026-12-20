/**
 * Controladores de interface para Vida Universitária (CR/IRA, ACC/Extensão, IES Privada e ABNT).
 */

import { formatBRL } from "../money.js";
import { loadEngine } from "./loaders.js";
import { esc, renderAlerts, renderCitations } from "./meta.js";

const RISCO_LABELS = {
  baixo: "Baixo",
  atencao: "Atenção",
  critico: "Crítico",
};

const ACC_LABELS = {
  ensino: "Ensino",
  pesquisa: "Pesquisa",
  extensao: "Extensão",
  eventos: "Eventos",
  representacao: "Representação",
};

export async function runCrIra() {
  const out = document.getElementById("cr-ira-result");
  if (!out) return;

  const { calcularCrIraEJubilamento } = await loadEngine("cr-ira");
  const entrada = {
    escala: document.getElementById("cr-escala")?.value || "nota_10",
    cr_atual: document.getElementById("cr-atual")?.value || "0",
    creditos_concluidos: document.getElementById("cr-cred-conc")?.value || "0",
    creditos_restantes_proximos: document.getElementById("cr-cred-rest")?.value || "20",
    cr_meta: document.getElementById("cr-meta")?.value || "",
    semestres_cursados: document.getElementById("cr-sem-cursados")?.value || "1",
    prazo_maximo_semestres: document.getElementById("cr-prazo-max")?.value || "14",
    trancamentos_usados: document.getElementById("cr-tranc-usados")?.value || "0",
    limite_trancamentos: document.getElementById("cr-tranc-lim")?.value || "4",
    mencao_ou_conceito_converter: document.getElementById("cr-mencao")?.value || "",
  };

  try {
    const res = calcularCrIraEJubilamento(entrada);
    const riscoCls =
      res.risco_jubilamento === "critico"
        ? "badge-red"
        : res.risco_jubilamento === "atencao"
          ? "badge-amber"
          : "badge-green";
    const convHtml = res.conversao_mencao
      ? `<div class="alert-box alert-blue"><strong>Conversão (${esc(res.conversao_mencao.origem)}):</strong> Escala 0–10: ${res.conversao_mencao.nota_10.toFixed(2)} · 0–100: ${res.conversao_mencao.nota_100.toFixed(2)} · GPA 4.0: ${res.conversao_mencao.gpa_4.toFixed(2)}</div>`
      : "";

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${riscoCls}">Risco de jubilamento: ${esc(RISCO_LABELS[res.risco_jubilamento] || res.risco_jubilamento)}</span>
        <span class="badge badge-blue">GPA 4.0: ${res.gpa_4_equivalente.toFixed(2)}</span>
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">CR (0–10)</div><div class="kpi-val">${res.cr_escala_10.toFixed(2)}</div></div>
        <div class="kpi-box"><div class="kpi-label">Média necessária</div><div class="kpi-val">${res.nota_media_necessaria_proximos !== null ? res.nota_media_necessaria_proximos.toFixed(2) : "—"}</div></div>
        <div class="kpi-box"><div class="kpi-label">Semestres restantes</div><div class="kpi-val">${res.semestres_restantes}</div></div>
        <div class="kpi-box"><div class="kpi-label">Trancamentos restantes</div><div class="kpi-val">${res.trancamentos_restantes}</div></div>
      </div>
      ${convHtml}
      ${renderAlerts(res.alertas, res.risco_jubilamento === "critico" || res.meta_viavel === false ? "alert-red" : "alert-amber")}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  } catch (err) {
    out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
  }
}

export async function runExtensaoAcc() {
  const out = document.getElementById("extensao-acc-result");
  if (!out) return;

  try {
    const { avaliarExtensaoEAcc } = await loadEngine("extensao-acc");
    const grupos = [
      { categoria: "ensino", horas_realizadas: document.getElementById("acc-ensino")?.value || "0", teto_categoria: document.getElementById("acc-teto-ensino")?.value || "60" },
      { categoria: "pesquisa", horas_realizadas: document.getElementById("acc-pesquisa")?.value || "0", teto_categoria: document.getElementById("acc-teto-pesquisa")?.value || "80" },
      { categoria: "eventos", horas_realizadas: document.getElementById("acc-eventos")?.value || "0", teto_categoria: document.getElementById("acc-teto-eventos")?.value || "80" },
    ];
    const res = avaliarExtensaoEAcc({
      carga_horaria_total_curso: document.getElementById("acc-ch-total")?.value || "3000",
      horas_extensao_realizadas: document.getElementById("acc-ext-real")?.value || "0",
      meta_acc_horas: document.getElementById("acc-meta")?.value || "200",
      grupos_acc: grupos,
    });

    const rows = res.grupos_resumo
      .map(
        (g) => `<tr><td>${esc(ACC_LABELS[g.categoria] || g.categoria)}</td><td>${g.horas_realizadas.toFixed(1)}h</td><td>${g.teto_categoria.toFixed(1)}h</td><td><strong>${g.horas_aproveitadas.toFixed(1)}h</strong></td><td>${g.horas_excedentes_descartadas.toFixed(1)}h</td></tr>`,
      )
      .join("");

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${res.extensao_cumprida ? "badge-green" : "badge-amber"}">Extensão 10%: ${res.extensao_cumprida ? "Cumprida" : "Pendente"}</span>
        <span class="badge ${res.acc_cumprida ? "badge-green" : "badge-amber"}">ACC: ${res.acc_cumprida ? "Cumprida" : "Pendente"}</span>
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Meta extensão (10%)</div><div class="kpi-val">${res.meta_extensao_10pct.toFixed(0)}h</div></div>
        <div class="kpi-box"><div class="kpi-label">Extensão concluída</div><div class="kpi-val">${res.percentual_extensao_concluido.toFixed(1)}%</div></div>
        <div class="kpi-box"><div class="kpi-label">ACC aproveitadas</div><div class="kpi-val">${res.total_acc_aproveitadas.toFixed(0)}h</div></div>
        <div class="kpi-box"><div class="kpi-label">ACC excedentes</div><div class="kpi-val">${res.total_acc_excedentes.toFixed(0)}h</div></div>
      </div>
      <div class="table-scroll" style="margin-bottom:0.75rem">
        <table class="data-table"><thead><tr><th>Categoria</th><th>Realizadas</th><th>Teto</th><th>Aproveitadas</th><th>Excedente</th></tr></thead><tbody>${rows}</tbody></table>
      </div>
      ${renderAlerts(res.alertas, "alert-amber")}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  } catch (err) {
    out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
  }
}

export async function runIesPrivada() {
  const out = document.getElementById("ies-privada-result");
  if (!out) return;

  try {
    const { auditarDireitosIesPrivada } = await loadEngine("ies-privada");
    const res = auditarDireitosIesPrivada({
      situacao: document.getElementById("ies-situacao")?.value || "retencao_documentos_inadimplencia",
      servidor_publico_ou_militar: document.getElementById("ies-servidor")?.checked ?? false,
      ies_origem_tipo: document.getElementById("ies-origem")?.value || "privada",
      ies_destino_tipo: document.getElementById("ies-destino")?.value || "privada",
      valor_cobrado: document.getElementById("ies-valor")?.value || "",
      percentual_retido: document.getElementById("ies-pct-retido")?.value || "",
    });

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${res.irregularidade_detectada ? "badge-red" : "badge-blue"}">${res.irregularidade_detectada ? "Possível irregularidade / Direito assegurado" : "Conferir requisitos"}</span>
      </div>
      <div class="alert-box alert-blue"><strong>Fundamentação:</strong> ${esc(res.fundamentacao)}</div>
      <div class="alert-box alert-amber"><strong>Texto sugerido para protocolo (sem dados pessoais):</strong><br />${esc(res.texto_protocolo_sugerido)}</div>
      ${renderAlerts(res.alertas, "alert-amber")}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  } catch (err) {
    out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
  }
}

export async function runAbnt() {
  const out = document.getElementById("abnt-result");
  if (!out) return;

  try {
    const { gerarEValidarAbnt } = await loadEngine("abnt");
    const res = gerarEValidarAbnt({
      tipo_obra: document.getElementById("abnt-tipo")?.value || "livro",
      autoria: document.getElementById("abnt-autoria")?.value || "SILVA, Maria",
      titulo_obra: document.getElementById("abnt-titulo")?.value || "Educação aberta no Brasil",
      subtitulo: document.getElementById("abnt-subtitulo")?.value || "",
      local_publicacao: document.getElementById("abnt-local")?.value || "",
      editora: document.getElementById("abnt-editora")?.value || "",
      ano_publicacao: document.getElementById("abnt-ano")?.value || "2024",
      url_acesso: document.getElementById("abnt-url")?.value || "",
      data_acesso: document.getElementById("abnt-data-acesso")?.value || "",
      citacao_texto: document.getElementById("abnt-citacao")?.value || "",
    });

    const citBadge =
      res.citacao_valida_nbr_10520_2023 === null
        ? ""
        : `<span class="badge ${res.citacao_valida_nbr_10520_2023 ? "badge-green" : "badge-amber"}">${res.citacao_valida_nbr_10520_2023 ? "Citação ok (NBR 10520:2023)" : "Ajustes sugeridos na citação"}</span>`;

    const ckHtml = res.checklist_tcc_nbr_14724.map((item) => `<li>${esc(item)}</li>`).join("");

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge badge-blue">ABNT NBR 6023:2018</span>
        ${citBadge}
      </div>
      <div class="alert-box alert-blue"><strong>Referência formatada:</strong><br />${esc(res.referencia_formatada)}</div>
      <div class="alert-box alert-blue"><strong>Citação entre parênteses (NBR 10520:2023):</strong> ${esc(res.citacao_parenteses_2023)}</div>
      ${renderAlerts(res.alertas_citacao, "alert-amber")}
      <h3 style="margin:0.8rem 0 0.4rem;font-size:0.95rem">Checklist Estrutural TCC (NBR 14724)</h3>
      <ul style="margin:0;padding-left:1.2rem;font-size:0.88rem">${ckHtml}</ul>
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  } catch (err) {
    out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
  }
}

export async function runPosGraduacao(app) {
  const out = document.getElementById("pos-graduacao-result");
  if (!out || !app.paramsData) return;

  try {
    const { avaliarPosGraduacaoBolsas, consultarCatalogoSucupira } = await loadEngine(
      "pos-graduacao",
    );

    const bolsaRes = avaliarPosGraduacaoBolsas(
      {
        nivel: document.getElementById("pos-nivel")?.value || "mestrado",
        orgao_fomento: document.getElementById("pos-orgao-fomento")?.value || "capes_ds",
        atividade_remunerada: document.getElementById("pos-atividade")?.value || "nenhuma",
        anuencia_orientador_ppg: document.getElementById("pos-anuencia")?.checked ?? true,
        maternidade_paternidade_adocao: document.getElementById("pos-parental")?.checked ?? false,
        data_fim_bolsa_atual: document.getElementById("pos-fim-bolsa")?.value || "",
        data_limite_defesa_atual: document.getElementById("pos-fim-defesa")?.value || "",
      },
      app.getActiveParams(),
    );

    const sucRes = consultarCatalogoSucupira(
      {
        uf: document.getElementById("pos-suc-uf")?.value || "",
        area_busca: document.getElementById("pos-suc-area")?.value || "",
        termo_busca: document.getElementById("pos-suc-termo")?.value || "",
        modalidade: document.getElementById("pos-suc-mod")?.value || "todas",
        conceito_minimo: document.getElementById("pos-suc-conc")?.value || "3",
      },
      app.paramsData.sucupira_ppgs,
    );

    const tableHtml =
      sucRes.ppgs.length > 0
        ? `<div class="table-scroll" style="margin-bottom:0.75rem">
      <table class="data-table"><thead><tr><th>IES</th><th>Programa / Área</th><th>Nota</th><th>Fonte</th></tr></thead><tbody>${sucRes.ppgs
        .map(
          (p) =>
            `<tr><td><strong>${esc(p.ies_sigla)}</strong> (${esc(p.uf)})</td><td>${esc(p.nome_ppg)}<br /><small>${esc(p.area_avaliacao)}</small></td><td><strong>${p.conceito_capes}</strong></td><td><a href="${esc(p.url_oficial)}" target="_blank" rel="noopener noreferrer">Sucupira</a></td></tr>`,
        )
        .join("")}</tbody></table>
    </div>`
        : `<div class="alert-box alert-blue">Nenhum programa encontrado para os filtros informados. Reduza o conceito mínimo ou limpe UF/área.</div>`;

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${bolsaRes.acumulo_permitido ? "badge-green" : "badge-red"}">${bolsaRes.acumulo_permitido ? "Acúmulo permitido" : "Acúmulo vedado / sem anuência"}</span>
        ${bolsaRes.prorrogacao_parental_dias > 0 ? `<span class="badge badge-blue">Prorrogação +${bolsaRes.prorrogacao_parental_dias} dias (Lei 14.925)</span>` : ""}
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Valor mensal</div><div class="kpi-val">${esc(formatBRL(bolsaRes.valor_bolsa_mensal))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Nova data bolsa</div><div class="kpi-val">${esc(bolsaRes.nova_data_fim_bolsa || "—")}</div></div>
        <div class="kpi-box"><div class="kpi-label">Nova data defesa</div><div class="kpi-val">${esc(bolsaRes.nova_data_limite_defesa || "—")}</div></div>
        <div class="kpi-box"><div class="kpi-label">PPGs encontrados</div><div class="kpi-val">${sucRes.total_encontrados}</div></div>
      </div>
      <div class="alert-box alert-blue"><strong>Regra de acúmulo:</strong> ${esc(bolsaRes.justificativa_acumulo)}</div>
      <div class="alert-box alert-amber"><strong>Texto sugerido para protocolo (sem dados pessoais):</strong><br />${esc(bolsaRes.texto_protocolo_sugerido)}</div>
      ${renderAlerts(bolsaRes.alertas, "alert-amber")}
      <h3 style="margin:0.8rem 0 0.4rem;font-size:0.95rem">Catálogo Sucupira / CAPES (referência)</h3>
      ${tableHtml}
      ${renderAlerts(sucRes.alertas, "alert-blue")}
      ${renderCitations(bolsaRes.citacoes_legais, bolsaRes.aviso_legal)}
    `;
  } catch (err) {
    out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
  }
}
