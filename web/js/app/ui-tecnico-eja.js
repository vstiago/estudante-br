/**
 * Controladores de interface para Técnico, Catálogo Técnico CNCT e EJA/ENCCEJA.
 */

import { formatBRL } from "../money.js";
import { loadEngine } from "./loaders.js";
import { checkTextFieldPII, esc, renderAlerts, renderCitations } from "./meta.js";

export async function runTecnico(app) {
  const out = document.getElementById("tecnico-result");
  if (!out || !app.paramsData) return;

  const { calcularVestibulinhoEtec, classificarCotasTecnico, verificarPartiuIf } =
    await loadEngine("tecnico");
  const params = app.getActiveParams();
  const val = (id) => document.getElementById(id)?.value ?? "";
  const chk = (id) => Boolean(document.getElementById(id)?.checked);

  if (app.tecMode === "cotas") {
    const res = classificarCotasTecnico(
      {
        fundamental_publico_integral: chk("tec-cotas-fundamental") && !chk("tec-cotas-privado"),
        escola_comunitaria_campo_conveniada: chk("tec-cotas-comunitaria"),
        certificacao_encceja_fundamental: chk("tec-cotas-encceja"),
        idade: val("tec-cotas-idade") || null,
        estudante_menor_de_18: chk("tec-cotas-menor18"),
        cursou_fundamental_privado: chk("tec-cotas-privado"),
        renda_familiar_bruta_mensal: val("tec-cotas-renda") || "0",
        pessoas_familia: val("tec-cotas-pessoas") || "1",
        autodeclarado_ppi: val("tec-cotas-ppi") || "nenhum",
        quilombola: chk("tec-cotas-quilombola"),
        pcd: chk("tec-cotas-pcd"),
        possui_cadunico_atualizado: chk("tec-cotas-cadunico"),
        modalidade_tecnico: val("tec-cotas-modalidade") || "integrado",
      },
      params,
      app.paramsData.cotas_checklists,
    );

    const checklistHtml = (res.checklist_documental || [])
      .map(
        (blk) => `
        <div class="checklist-group">
          <h4>${esc(blk.categoria)}</h4>
          <p class="checklist-obs">${esc(blk.observacao || "")}</p>
          <ul>${(blk.itens || []).map((i) => `<li>${esc(i)}</li>`).join("")}</ul>
        </div>`,
      )
      .join("");

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${res.atende_criterio_escola ? "badge-green" : "badge-red"}">
          ${esc(res.modalidade_mais_especifica)}
        </span>
        <span class="badge ${res.atende_baixa_renda ? "badge-blue" : "badge-amber"}">
          ${res.atende_baixa_renda ? "Baixa renda <= 1 SM" : "Acima de 1 SM (LI_*)"}
        </span>
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Modalidade alvo</div><div class="kpi-val">${esc(res.modalidade_mais_especifica)}</div></div>
        <div class="kpi-box"><div class="kpi-label">Renda per capita</div><div class="kpi-val">${esc(formatBRL(res.renda_per_capita))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Teto Lei 14.723</div><div class="kpi-val">${esc(formatBRL(res.teto_baixa_renda))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Cascata</div><div class="kpi-val" style="font-size:0.9rem">${esc((res.modalidades_elegiveis_em_cascata || []).join(" → "))}</div></div>
      </div>
      <div class="alert-box alert-blue">${esc(res.explicacao_cascata)}</div>
      ${renderAlerts(res.alertas, "alert-amber")}
      <h3 style="margin:1rem 0 0.5rem;font-size:0.98rem">Checklist documental para matrícula no IF</h3>
      ${checklistHtml}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
    return;
  }

  if (app.tecMode === "partiu") {
    const res = verificarPartiuIf(
      {
        matriculado_9_ano_publica: chk("tec-partiu-9ano"),
        fundamental_integral_escola_publica: chk("tec-partiu-publico"),
        renda_familiar_bruta_mensal: val("tec-partiu-renda") || "0",
        pessoas_familia: val("tec-partiu-pessoas") || "1",
        autodeclarado_ppi: val("tec-partiu-ppi") || "nenhum",
        quilombola: chk("tec-partiu-quilombola"),
        pcd: chk("tec-partiu-pcd"),
        possui_cadunico_atualizado: chk("tec-partiu-cadunico"),
      },
      params,
    );

    const sitMap = {
      prioritario_partiu_if: ["Prioritário Partiu IF", "badge-green"],
      escola_publica_sem_criterio_prioritario: ["Pública (sem critério prioritário)", "badge-amber"],
      inelegivel: ["Inelegível ao Partiu IF", "badge-red"],
    };
    const [sitLabel, sitCls] = sitMap[res.situacao] || [res.situacao, "badge-blue"];

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${sitCls}">${esc(sitLabel)}</span>
        ${(res.grupos_prioritarios || []).map((g) => `<span class="badge badge-blue">${esc(g)}</span>`).join("")}
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Ajuda de custo</div><div class="kpi-val">${esc(formatBRL(res.ajuda_custo_mensal))}/mês</div></div>
        <div class="kpi-box"><div class="kpi-label">Duração</div><div class="kpi-val">${esc(String(res.duracao_meses))} meses</div></div>
        <div class="kpi-box"><div class="kpi-label">Total estimado</div><div class="kpi-val">${esc(formatBRL(res.valor_total_estimado))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Carga / Freq. mín.</div><div class="kpi-val">${esc(String(res.carga_horaria_horas))}h · ${esc(String(res.frequencia_minima_percentual))}%</div></div>
        <div class="kpi-box"><div class="kpi-label">Renda per capita</div><div class="kpi-val">${esc(formatBRL(res.renda_per_capita))}</div></div>
      </div>
      ${renderAlerts(res.alertas, "alert-amber")}
      ${
        res.checklist_documental?.length
          ? `<div class="checklist-group"><h4>Documentos típicos nos editais dos IFs</h4><ul>${res.checklist_documental
              .map((i) => `<li>${esc(i)}</li>`)
              .join("")}</ul></div>`
          : ""
      }
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
    return;
  }

  // Submodo padrão: Vestibulinho ETEC & Redes Estaduais
  const res = calcularVestibulinhoEtec(
    {
      acertos: val("tec-etec-acertos") || 0,
      total_questoes: val("tec-etec-total") || 50,
      modalidade_curso: val("tec-etec-modalidade") || "ensino_medio_integrado",
      afrodescendente: chk("tec-etec-afro"),
      escolaridade_publica_fundamental_6_ao_9: chk("tec-etec-publica"),
      nota_prova_aptidao: val("tec-etec-aptidao") || null,
      pcd: chk("tec-etec-pcd"),
      vagas_turma: val("tec-etec-vagas") || 40,
      uf_referencia: val("tec-etec-uf") || null,
    },
    params,
    app.paramsData.vestibulinhos_guia,
  );

  const bonusPct = Math.round(Number(res.percentual_bonus_total || 0) * 100);
  const redesHtml = (res.redes_estaduais_uf || [])
    .map(
      (r) => `
      <div class="offer-item">
        <div class="offer-top">
          <h4 class="offer-title">${esc(r.sigla)} — ${esc(r.nome)}</h4>
          <span class="badge badge-blue">${esc(r.uf)}</span>
        </div>
        <div class="offer-meta">${esc(r.forma_ingresso)}</div>
        <p style="margin:0 0 0.4rem;font-size:0.84rem">${esc(r.acoes_afirmativas)}</p>
        ${r.url_oficial ? `<a href="${esc(r.url_oficial)}" target="_blank" rel="noopener">Portal oficial ↗</a>` : ""}
      </div>`,
    )
    .join("");

  out.innerHTML = `
    <div class="badges-row" style="margin-bottom:0.75rem">
      <span class="badge ${res.pontuacao_acrescida_aplicavel ? "badge-green" : "badge-blue"}">
        ${res.pontuacao_acrescida_aplicavel ? `Bônus +${bonusPct}% (${res.fator_multiplicador}x)` : "Sem pontuação acrescida nesta modalidade"}
      </span>
      <span class="badge badge-blue">${esc(res.formula_aplicada)}</span>
      ${res.supera_maximo_prova ? '<span class="badge badge-amber">Nota supera máximo bruto (regra válida!)</span>' : ""}
    </div>
    <div class="kpi-strip">
      <div class="kpi-box"><div class="kpi-label">Nota base</div><div class="kpi-val">${esc(String(res.nota_base))}</div></div>
      <div class="kpi-box"><div class="kpi-label">Fator bônus</div><div class="kpi-val">${esc(String(res.fator_multiplicador))}x</div></div>
      <div class="kpi-box"><div class="kpi-label">Nota final ETEC</div><div class="kpi-val">${esc(String(res.nota_final))}</div></div>
      <div class="kpi-box"><div class="kpi-label">Ganho (+%)</div><div class="kpi-val">+${esc(String(res.ganho_pontuacao_acrescida))}</div></div>
      <div class="kpi-box"><div class="kpi-label">Vagas PcD turma</div><div class="kpi-val">${esc(String(res.vagas_reservadas_pcd_turma))}</div></div>
    </div>
    ${renderAlerts(res.alertas, "alert-amber")}
    ${redesHtml ? `<h3 style="margin:1rem 0 0.5rem;font-size:0.98rem">Redes técnicas públicas de referência</h3><div class="offers-list">${redesHtml}</div>` : ""}
    ${
      res.criterios_desempate?.length
        ? `<div class="checklist-group" style="margin-top:0.75rem"><h4>Critérios de desempate</h4><ul>${res.criterios_desempate
            .map((c) => `<li>${esc(c)}</li>`)
            .join("")}</ul></div>`
        : ""
    }
    ${
      app.paramsData.cnct_eixos?.etec_demanda_referencia?.length
        ? `<div class="checklist-group" style="margin-top:0.75rem">
             <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:0.5rem;margin-bottom:0.45rem">
               <h4 style="margin:0">Referências de concorrência ETEC-SP (candidatos/vaga)</h4>
               <button type="button" class="btn btn-sm" id="btn-go-catalogo-tecnico">Explorar Catálogo Técnico CNCT ↗</button>
             </div>
             <div class="badges-row">
               ${app.paramsData.cnct_eixos.etec_demanda_referencia
                 .slice(0, 6)
                 .map(
                   (ref) =>
                     `<span class="badge badge-neutral">${esc(ref.curso)}: ${esc(ref.demanda_referencia)}</span>`,
                 )
                 .join("")}
             </div>
           </div>`
        : ""
    }
    ${renderCitations(res.citacoes_legais, res.aviso_legal)}
  `;
  document.getElementById("btn-go-catalogo-tecnico")?.addEventListener("click", () => {
    void app.selectTab("catalogo-tecnico", true);
  });
}

export async function runEja(app) {
  const out = document.getElementById("eja-result");
  if (!out || !app.paramsData) return;

  const { avaliarCertificacaoEja, orientarRotasEja } = await loadEngine("eja");
  const params = app.getActiveParams();
  const val = (id) => document.getElementById(id)?.value ?? "";
  const chk = (id) => Boolean(document.getElementById(id)?.checked);

  const renderUfBox = (ufInfo) => {
    if (!ufInfo) return "";
    const cls = ufInfo.secretaria_emite_enem === false ? "alert-red" : "alert-blue";
    return `
      <div class="alert-box ${cls}">
        <strong>${esc(ufInfo.uf)} — ${esc(ufInfo.secretaria_estadual)}</strong> ·
        Canal recomendado: <strong>${esc(ufInfo.canal_recomendado)}</strong><br />
        <span>${esc(ufInfo.observacao)}</span>
        ${ufInfo.url_referencia ? `<br /><small><a href="${esc(ufInfo.url_referencia)}" target="_blank" rel="noopener">Norma / orientação oficial ↗</a></small>` : ""}
      </div>`;
  };

  const renderCrossLinks = (links) =>
    (links || [])
      .map(
        (lk) => `
        <div class="alert-box alert-green">
          <strong>${esc(lk.projeto)} · ${esc(lk.ferramenta)}</strong><br />
          <span>${esc(lk.descricao)}</span>
          ${lk.url ? ` <a href="${esc(lk.url)}" target="_blank" rel="noopener">Acessar ↗</a>` : ""}
        </div>`,
      )
      .join("");

  if (app.ejaMode === "rotas") {
    const res = orientarRotasEja(
      {
        idade: Number(val("eja-rotas-idade") || 18),
        escolaridade_atual: val("eja-rotas-esc") || "fundamental_completo",
        deseja_curso_tecnico: chk("eja-rotas-tecnico"),
        trabalha_ou_sem_tempo_diurno: chk("eja-rotas-trabalha"),
        cadunico_ativo: chk("eja-rotas-cadunico"),
        uf: val("eja-rotas-uf") || null,
      },
      params,
      app.paramsData.certificadoras_enem,
    );

    const rotasHtml = (res.rotas_recomendadas || [])
      .map(
        (rt) => `
        <div class="offer-item">
          <div class="offer-top">
            <h4 class="offer-title">${esc(rt.nome)}</h4>
            <span class="badge ${rt.elegivel_agora ? "badge-green" : "badge-amber"}">
              ${rt.elegivel_agora ? "Disponível agora" : `Falta(m) ${esc(String(rt.anos_faltantes))} ano(s) (mín. ${esc(String(rt.idade_minima_exigida))}+)`}
            </span>
          </div>
          <p style="margin:0 0 0.35rem;font-size:0.86rem">${esc(rt.resumo)}</p>
          <div class="offer-meta">
            Base: ${esc(rt.base_legal)}
            ${rt.url_oficial ? ` · <a href="${esc(rt.url_oficial)}" target="_blank" rel="noopener">Portal oficial ↗</a>` : ""}
          </div>
        </div>`,
      )
      .join("");

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge badge-blue">${esc(res.nivel_objetivo)}</span>
        ${res.pode_certificar_direto_medio_18_mais ? '<span class="badge badge-green">Certificação direta 18+ liberada</span>' : ""}
        ${res.potencial_pe_de_meia_eja ? '<span class="badge badge-green">Potencial Pé-de-Meia EJA (19–24)</span>' : ""}
      </div>
      ${renderUfBox(res.orientacao_certificadora_uf)}
      ${renderAlerts(res.alertas, "alert-amber")}
      <div class="offers-list">${rotasHtml}</div>
      ${renderCrossLinks(res.cross_links)}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
    return;
  }

  // Submodo padrão: Certificação ENCCEJA & ENEM
  const elim = [];
  if (chk("eja-cert-elim-lc")) elim.push("linguagens");
  if (chk("eja-cert-elim-ch")) elim.push("humanas");
  if (chk("eja-cert-elim-cn")) elim.push("natureza");
  if (chk("eja-cert-elim-mt")) elim.push("matematica");

  const res = avaliarCertificacaoEja(
    {
      exame: val("eja-cert-exame") || "enem_medio",
      idade_data_primeira_prova: Number(val("eja-cert-idade") || 18),
      indicou_certificacao_inscricao: chk("eja-cert-indicou"),
      nota_linguagens: val("eja-cert-lc") || null,
      nota_humanas: val("eja-cert-ch") || null,
      nota_natureza: val("eja-cert-cn") || null,
      nota_matematica: val("eja-cert-mt") || null,
      nota_redacao: val("eja-cert-red") || null,
      areas_ja_eliminadas: elim,
      uf: val("eja-cert-uf") || null,
    },
    params,
    app.paramsData.certificadoras_enem,
  );

  const stMap = {
    certificado_completo: ["Certificação completa atingida", "badge-green"],
    declaracao_parcial: ["Declaração parcial de proficiência", "badge-amber"],
    sem_eliminacao_nesta_edicao: ["Sem área eliminada nesta edição", "badge-red"],
    inelegivel_requisitos: ["Requisitos mínimos não atendidos", "badge-red"],
  };
  const [stLabel, stCls] = stMap[res.status_geral] || [res.status_geral, "badge-blue"];
  const areaBadge = {
    aprovada_nesta_edicao: ["Aprovada", "badge-green"],
    eliminada_anteriormente: ["Eliminada", "badge-blue"],
    pendente: ["Pendente", "badge-red"],
    nao_informada: ["Sem nota", "badge-amber"],
  };

  const rowsHtml = (res.areas_detalhadas || [])
    .map((a) => {
      const [lbl, cls] = areaBadge[a.status] || [a.status, "badge-blue"];
      const notaTxt = a.nota !== null && a.nota !== undefined ? String(a.nota) : "—";
      return `
        <tr>
          <td><strong>${esc(a.nome_exibicao)}</strong><br /><small style="color:var(--ink-muted)">${esc(a.observacao)}</small></td>
          <td class="num"><strong>${esc(notaTxt)}</strong><br /><small style="color:var(--ink-muted)">mín. ${esc(String(a.nota_minima_exigida))}</small></td>
          <td><span class="badge ${cls}">${esc(lbl)}</span></td>
        </tr>`;
    })
    .join("");

  out.innerHTML = `
    <div class="badges-row" style="margin-bottom:0.75rem">
      <span class="badge ${stCls}">${esc(stLabel)}</span>
      <span class="badge ${res.habilita_cotas_lei_14723 ? "badge-green" : "badge-blue"}">
        ${res.habilita_cotas_lei_14723 ? "Habilita cotas Lei 14.723 (se s/ privada)" : "Conferir etapa/escola privada"}
      </span>
    </div>
    <div class="kpi-strip">
      <div class="kpi-box"><div class="kpi-label">Etapa</div><div class="kpi-val">${res.etapa_certificada === "ensino_medio" ? "Médio" : "Fundamental"}</div></div>
      <div class="kpi-box"><div class="kpi-label">Idade mín.</div><div class="kpi-val">${esc(String(res.idade_minima_exigida))}+ (${res.atende_idade ? "OK" : "Abaixo"})</div></div>
      <div class="kpi-box"><div class="kpi-label">Piso / área</div><div class="kpi-val">${esc(String(res.nota_minima_area))} pts</div></div>
      <div class="kpi-box"><div class="kpi-label">Redação</div><div class="kpi-val">${res.redacao_nota !== null ? esc(String(res.redacao_nota)) : "—"} / ${esc(String(res.nota_minima_redacao))}</div></div>
      <div class="kpi-box"><div class="kpi-label">Parciais</div><div class="kpi-val">${esc(String((res.areas_para_declaracao_parcial || []).length))} área(s)</div></div>
    </div>
    ${renderUfBox(res.orientacao_certificadora_uf)}
    ${renderAlerts(res.alertas, "alert-amber")}
    <div class="table-scroll" style="margin:0.75rem 0">
      <table class="data-table">
        <thead><tr><th>Área do conhecimento</th><th>Nota / Mín.</th><th>Situação</th></tr></thead>
        <tbody>${rowsHtml}</tbody>
      </table>
    </div>
    ${renderCrossLinks(res.cross_links)}
    ${renderCitations(res.citacoes_legais, res.aviso_legal)}
  `;
}

export async function ensureTecnicoCatalog(app) {
  if (app.tecnicoCatalog) return app.tecnicoCatalog;
  if (app._tecnicoCatalogPromise) return app._tecnicoCatalogPromise;

  const statusBadge = document.getElementById("cattec-status-badge");
  if (statusBadge) {
    statusBadge.textContent = "Carregando catálogo…";
    statusBadge.className = "badge badge-amber";
  }
  const promise = (async () => {
    const { loadTecnicoCatalog } = await loadEngine("catalogo-tecnico");
    const data = await loadTecnicoCatalog(`${app.basePath}data/tecnico-catalog.json.gz`);
    app.tecnicoCatalog = data;
    if (statusBadge) {
      const total = (data.ofertas || []).length.toLocaleString("pt-BR");
      statusBadge.textContent = `${total} ofertas públicas · Offline pronto`;
      statusBadge.className = "badge badge-green";
    }
    return data;
  })().catch((err) => {
    if (app._tecnicoCatalogPromise === promise) app._tecnicoCatalogPromise = null;
    if (statusBadge) {
      statusBadge.textContent = "Falha no catálogo Técnico";
      statusBadge.className = "badge badge-red";
    }
    throw err;
  });

  app._tecnicoCatalogPromise = promise;
  return promise;
}

export async function runCatalogoTecnico(app) {
  const out = document.getElementById("catalogo-tecnico-result");
  if (!out) return;

  const tabSeq = app._tabSeq;
  const runSeq = (app._cattecSeq = (app._cattecSeq || 0) + 1);
  const val = (id) => document.getElementById(id)?.value ?? "";
  const isStale = () =>
    app._cattecSeq !== runSeq ||
    app._tabSeq !== tabSeq ||
    app.viewMode !== "tool" ||
    app.activeTab !== "catalogo-tecnico";

  const prePiiErr = checkTextFieldPII([
    ["Município", val("cattec-municipio")],
    ["Instituição", val("cattec-instituicao")],
    ["Curso", val("cattec-curso")],
    ["Eixo CNCT", val("cattec-eixo")],
  ]);
  if (prePiiErr) {
    out.innerHTML = `<div class="alert-box alert-red">${esc(prePiiErr)}</div>`;
    return;
  }

  try {
    const { consultarCatalogoTecnico } = await loadEngine("catalogo-tecnico");
    if (!app.tecnicoCatalog) {
      out.innerHTML = `<div class="alert-box alert-blue">Carregando catálogo Técnico/CNCT offline…</div>`;
    }
    await ensureTecnicoCatalog(app);
    if (isStale()) return;

    const uf = val("cattec-uf") || null;
    const municipio = val("cattec-municipio") || null;
    const escola = val("cattec-instituicao") || null;
    const curso = val("cattec-curso") || null;
    const eixo = val("cattec-eixo") || null;

    const piiErr = checkTextFieldPII([
      ["Município", municipio || ""],
      ["Instituição", escola || ""],
      ["Curso", curso || ""],
      ["Eixo CNCT", eixo || ""],
    ]);
    if (piiErr) {
      out.innerHTML = `<div class="alert-box alert-red">${esc(piiErr)}</div>`;
      return;
    }

    const res = consultarCatalogoTecnico(
      {
        uf,
        municipio_busca: municipio,
        escola_busca: escola,
        curso_busca: curso,
        eixo_busca: eixo,
        rede: val("cattec-rede") || "todas",
        modalidade: val("cattec-modalidade") || "todas",
        limite: Number(val("cattec-limite") || 20),
      },
      app.tecnicoCatalog,
    );

    const redeStyle = {
      federal: ["REDE FEDERAL", "badge-green"],
      etec: ["ETEC-SP", "badge-blue"],
      estadual: ["ESTADUAL", "badge-neutral"],
      municipal: ["MUNICIPAL", "badge-neutral"],
    };

    const cards = res.ofertas
      .map((item) => {
        const [rLbl, rCls] = redeStyle[item.rede] || [item.rede.toUpperCase(), "badge-neutral"];
        const modsHtml = (item.modalidades || [])
          .map((m) => `<span class="badge badge-neutral">${esc(m)}</span>`)
          .join("");
        const demHtml = item.demanda_etec_referencia
          ? `<span class="badge badge-amber">Demanda ETEC ref.: ${esc(item.demanda_etec_referencia)} (${esc(item.demanda_etec_periodo || "ref.")})</span>`
          : "";
        return `
          <article class="offer-item">
            <div class="offer-top">
              <h4 class="offer-title">${esc(item.curso)}</h4>
              <span class="badge ${rCls}">${esc(rLbl)}</span>
            </div>
            <div class="offer-meta">
              <strong>${esc(item.escola)}</strong> · ${esc(item.municipio)}/${esc(item.uf)} · Código INEP ${esc(String(item.co_entidade))}
            </div>
            <div class="badges-row" style="margin-bottom:0.45rem">
              <span class="badge badge-blue">${esc(item.eixo_tecnologico)}</span>
              <span class="badge badge-neutral">CNCT ${esc(String(item.carga_horaria_minima_cnct))}h</span>
              <span class="badge badge-neutral">${esc(item.conselho_classe)}</span>
              ${modsHtml}
              ${demHtml}
            </div>
            <div style="font-size:0.79rem;color:var(--ink-muted)">
              Matrículas no Censo ${esc(String(res.ano_censo))}: <strong>${esc(item.matriculas_censo.toLocaleString("pt-BR"))}</strong>
            </div>
          </article>`;
      })
      .join("");

    const cnctCitacoes = [
      {
        norma: "Catálogo Nacional de Cursos Técnicos (CNCT / MEC-CNE)",
        dispositivo: "Cargas mínimas 800h/1.000h/1.200h",
        url_oficial:
          "https://www.gov.br/mec/pt-br/acesso-a-informacao/institucional/estrutura-organizacional/orgaos-especificos-singulares/secretaria-de-educacao-profissional/catalogos-nacionais-de-cursos/catalogo-nacional-de-cursos-tecnicos-cntc",
        resumo: "Define os 14 eixos tecnológicos, denominações oficiais e referenciais de classe.",
      },
      {
        norma: "Lei nº 11.892/2008 + Censo Escolar INEP",
        dispositivo: "Rede Federal, ETECs e redes públicas",
        url_oficial: "https://www.gov.br/inep/pt-br/acesso-a-informacao/dados-abertos/microdados/censo-escolar",
        resumo: "Ofertas técnicas integradas, concomitantes, subsequentes e PROEJA por escola.",
      },
    ];

    out.innerHTML = `
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Ofertas filtradas</div><div class="kpi-val">${esc(res.total_ofertas_filtradas.toLocaleString("pt-BR"))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Exibidas</div><div class="kpi-val">${esc(String(res.ofertas.length))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Censo INEP</div><div class="kpi-val">${esc(String(res.ano_censo))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Privacidade</div><div class="kpi-val">Sem cadastro</div></div>
      </div>
      ${renderAlerts(res.alertas, "alert-amber")}
      <div class="offer-list">${cards}</div>
      ${renderCitations(cnctCitacoes, res.aviso_legal)}
    `;
    if (!isStale()) {
      await app.finalizeResult("catalogo-tecnico", tabSeq);
    }
  } catch (err) {
    if (isStale()) return;
    const msg = err instanceof Error ? err.message : String(err);
    out.innerHTML = `<div class="alert-box alert-red">${esc(msg)}</div>`;
  }
}
