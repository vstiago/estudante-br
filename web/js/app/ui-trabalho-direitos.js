/**
 * Controladores de interface para Trabalho & Direitos (Estágio, Jovem Aprendiz e Meia-Entrada).
 */

import { formatBRL } from "../money.js";
import { loadEngine } from "./loaders.js";
import { esc, renderAlerts, renderCitations } from "./meta.js";

export async function runEstagio(app) {
  const out = document.getElementById("estagio-result");
  if (!out || !app.paramsData) return;

  const { calcularDireitosEstagio } = await loadEngine("estagio");
  const entrada = {
    modalidade: document.getElementById("estagio-modalidade")?.value || "nao_obrigatorio",
    nivel_ensino: document.getElementById("estagio-nivel")?.value || "medio_tecnico_superior",
    horas_dia: document.getElementById("estagio-horas-dia")?.value || "6",
    horas_semana: document.getElementById("estagio-horas-semana")?.value || "30",
    meses_contrato: document.getElementById("estagio-meses")?.value || "12",
    bolsa_mensal: document.getElementById("estagio-bolsa")?.value || "0",
    auxilio_transporte_mensal: document.getElementById("estagio-transporte")?.value || "0",
    pcd: document.getElementById("estagio-pcd")?.checked ?? false,
    possui_matricula_ativa: document.getElementById("estagio-vinculo-ativo")?.checked ?? true,
    possui_tce_assinado_3_partes: document.getElementById("estagio-tce")?.checked ?? true,
    atividades_compativeis_com_curso: document.getElementById("estagio-ppc")?.checked ?? true,
    possui_supervisor_na_area: document.getElementById("estagio-supervisor")?.checked ?? true,
    estagiarios_por_supervisor: document.getElementById("estagio-por-sup")?.value || "1",
    relatorio_semestral_enviado: document.getElementById("estagio-relatorio")?.checked ?? true,
    possui_seguro_acidentes: document.getElementById("estagio-seguro")?.checked ?? true,
    agente_cobrou_taxa_estudante: document.getElementById("estagio-taxa")?.checked ?? false,
  };
  const res = calcularDireitosEstagio(entrada, app.getActiveParams());
  const riscoCls =
    res.risco_vinculo_clt === "alto"
      ? "badge-red"
      : res.risco_vinculo_clt === "moderado"
        ? "badge-amber"
        : "badge-green";
  const sinaisHtml = res.sinais_fraude_clt
    .map(
      (s) =>
        `<div class="alert-box alert-red"><strong>[${esc(s.gravidade.toUpperCase())}] ${esc(s.codigo)}:</strong> ${esc(s.descricao)} <em>(${esc(s.base_legal)})</em></div>`,
    )
    .join("");

  out.innerHTML = `
    <div class="badges-row" style="margin-bottom:0.75rem">
      <span class="badge ${res.jornada_conforme ? "badge-green" : "badge-red"}">${res.jornada_conforme ? `Jornada regular (até ${res.limite_horas_dia}h/${res.limite_horas_semana}h)` : "Jornada acima do teto"}</span>
      <span class="badge ${riscoCls}">Risco vínculo CLT: ${esc(res.risco_vinculo_clt.toUpperCase())}</span>
    </div>
    <div class="kpi-strip">
      <div class="kpi-box"><div class="kpi-label">Recesso devido</div><div class="kpi-val">${res.dias_recesso_total_acumulado} dias</div></div>
      <div class="kpi-box"><div class="kpi-label">Valor do recesso (s/ 1/3)</div><div class="kpi-val">${esc(formatBRL(res.valor_recesso_estimado))}</div></div>
      <div class="kpi-box"><div class="kpi-label">Jornada máx. em provas</div><div class="kpi-val">${res.horas_dia_periodo_provas.toFixed(2)}h/dia</div></div>
    </div>
    ${sinaisHtml}
    ${renderAlerts(res.alertas, "alert-blue")}
    ${renderCitations(res.citacoes_legais, res.aviso_legal)}
  `;
}

export async function runAprendiz(app) {
  const out = document.getElementById("aprendiz-result");
  if (!out || !app.paramsData) return;

  const { calcularDireitosAprendiz } = await loadEngine("aprendiz");
  const entrada = {
    idade: document.getElementById("aprendiz-idade")?.value || "17",
    pcd: document.getElementById("aprendiz-pcd")?.checked ?? false,
    concluiu_ensino_fundamental: document.getElementById("aprendiz-ef")?.checked ?? true,
    horas_dia: document.getElementById("aprendiz-horas-dia")?.value || "6",
    horas_semana: document.getElementById("aprendiz-horas-semana")?.value || "30",
    salario_hora_informado: document.getElementById("aprendiz-sal-hora")?.value || null,
    salario_mensal_informado: document.getElementById("aprendiz-sal-mensal")?.value || null,
    meses_contrato: document.getElementById("aprendiz-meses")?.value || "12",
    familia_recebe_bpc: document.getElementById("aprendiz-bpc")?.checked ?? false,
    familia_recebe_bolsa_familia: document.getElementById("aprendiz-pbf")?.checked ?? false,
  };
  const res = calcularDireitosAprendiz(entrada, app.getActiveParams());

  out.innerHTML = `
    <div class="badges-row" style="margin-bottom:0.75rem">
      <span class="badge ${res.elegivel ? "badge-green" : "badge-red"}">${res.elegivel ? "Elegível" : "Inelegível"}</span>
      <span class="badge ${res.jornada_conforme ? "badge-green" : "badge-red"}">${res.jornada_conforme ? `Jornada até ${res.limite_horas_dia}h/dia` : "Acima do limite"}</span>
      <span class="badge ${res.salario_conforme ? "badge-green" : "badge-red"}">${res.salario_conforme ? "Piso respeitado" : "Abaixo do piso mínimo"}</span>
    </div>
    <div class="kpi-strip">
      <div class="kpi-box"><div class="kpi-label">Salário-hora mínimo</div><div class="kpi-val">${esc(formatBRL(res.salario_hora_minimo))}/h</div></div>
      <div class="kpi-box"><div class="kpi-label">Piso mensal (c/ DSR)</div><div class="kpi-val">${esc(formatBRL(res.salario_mensal_piso_estimado))}</div></div>
      <div class="kpi-box"><div class="kpi-label">FGTS 2% / mês</div><div class="kpi-val">${esc(formatBRL(res.fgts_mensal_estimado))}</div></div>
      <div class="kpi-box"><div class="kpi-label">Férias escolares (&lt;18)</div><div class="kpi-val">${res.ferias_coincidentes_escolares_obrigatorio ? "Obrigatório" : "Regra geral"}</div></div>
    </div>
    ${renderAlerts(res.motivos_inelegibilidade, "alert-red")}
    <div class="alert-box alert-green"><strong>BPC/LOAS:</strong> ${esc(res.impacto_bpc)}</div>
    <div class="alert-box alert-amber"><strong>Bolsa Família:</strong> ${esc(res.impacto_bolsa_familia)}</div>
    ${renderAlerts(res.alertas, "alert-blue")}
    ${renderCitations(res.citacoes_legais, res.aviso_legal)}
  `;
}

export async function runMeiaEntrada(app) {
  const out = document.getElementById("meia-entrada-result");
  if (!out || !app.paramsData) return;

  const { consultarMeiaEntradaEPasseLivre } = await loadEngine("meia-entrada");
  const entrada = {
    nivel_ensino: document.getElementById("meia-nivel")?.value || "graduacao",
    modalidade_ensino: document.getElementById("meia-modalidade")?.value || "presencial",
    matricula_ativa: document.getElementById("meia-vinculo-ativo")?.checked ?? true,
    idade: document.getElementById("meia-idade")?.value || "20",
    cadunico_ativo: document.getElementById("meia-cadunico")?.checked ?? false,
    renda_familiar_total_mensal: document.getElementById("meia-renda-total")?.value || null,
    pcd: document.getElementById("meia-pcd")?.checked ?? false,
    uf: document.getElementById("meia-uf")?.value || null,
  };
  const res = consultarMeiaEntradaEPasseLivre(
    entrada,
    app.getActiveParams(),
    app.paramsData.passe_livre_guia,
  );

  const plHtml = res.passe_livre_local
    ? `
      <div class="alert-box alert-green">
        <strong>${esc(res.passe_livre_local.uf)} — ${esc(res.passe_livre_local.programa)}</strong> (${esc(res.passe_livre_local.esfera)})<br />
        <span>${esc(res.passe_livre_local.resumo)}</span><br />
        <small>Critério típico: ${esc(res.passe_livre_local.criterio_tipico)} · <a href="${esc(res.passe_livre_local.url_oficial)}" target="_blank" rel="noopener">${esc(res.passe_livre_local.canal_oficial)} ↗</a></small>
      </div>
    `
    : `<div class="alert-box alert-blue">${esc(res.nota_passe_livre_competencia_local)}</div>`;

  out.innerHTML = `
    <div class="kpi-strip">
      <div class="kpi-box"><div class="kpi-label">CIE/DNE Estudantil</div><div class="kpi-val">${res.direito_meia_entrada_estudante ? "Elegível" : "Não elegível"}</div></div>
      <div class="kpi-box"><div class="kpi-label">ID Jovem (15–29)</div><div class="kpi-val">${res.direito_meia_entrada_id_jovem ? "Elegível" : "Não elegível"}</div></div>
      <div class="kpi-box"><div class="kpi-label">Validade CIE/DNE</div><div class="kpi-val">${esc(res.validade_cie_dne || "—")}</div></div>
    </div>
    ${plHtml}
    ${renderAlerts(res.alertas, "alert-amber")}
    ${renderCitations(res.citacoes_legais, res.aviso_legal)}
  `;
}

export async function runAcessibilidadeProvas() {
  const out = document.getElementById("acessibilidade-provas-result");
  if (!out) return;

  try {
    const { consultarAcessibilidadeProvas } = await loadEngine("acessibilidade-provas");
    const condicoes = [...document.querySelectorAll("[data-acess-cond]:checked")].map((el) =>
      el.getAttribute("data-acess-cond"),
    );
    const indeferido = document.getElementById("acess-indeferido")?.checked ?? false;
    const res = consultarAcessibilidadeProvas({
      exame: document.getElementById("acess-exame")?.value || "enem",
      condicoes,
      teve_pedido_indeferido: indeferido,
    });

    const recHtml = res.recursos_garantidos.map((r) => `<li>${esc(r)}</li>`).join("");
    const docHtml = res.checklist_documental_anonimo.map((d) => `<li>${esc(d)}</li>`).join("");
    const recursoHtml = indeferido
      ? `<div class="alert-box alert-amber"><strong>Texto sugerido para recurso (sem dados pessoais):</strong><br />${esc(res.texto_recurso_administrativo)}</div>`
      : `<details class="legal-drawer"><summary>Modelo opcional de recurso administrativo (em caso de indeferimento)</summary><p>${esc(res.texto_recurso_administrativo)}</p></details>`;

    out.innerHTML = `
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Recursos identificados</div><div class="kpi-val">${res.recursos_garantidos.length}</div></div>
        <div class="kpi-box"><div class="kpi-label">Itens de checklist</div><div class="kpi-val">${res.checklist_documental_anonimo.length}</div></div>
      </div>
      ${recHtml ? `<h3 style="margin:0.6rem 0 0.3rem;font-size:0.95rem">Recursos garantidos</h3><ul style="margin:0 0 0.6rem;padding-left:1.2rem;font-size:0.88rem">${recHtml}</ul>` : ""}
      ${docHtml ? `<h3 style="margin:0.6rem 0 0.3rem;font-size:0.95rem">Checklist documental</h3><ul style="margin:0 0 0.6rem;padding-left:1.2rem;font-size:0.88rem">${docHtml}</ul>` : ""}
      ${recursoHtml}
      ${renderAlerts(res.alertas, "alert-amber")}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  } catch (err) {
    out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
  }
}
