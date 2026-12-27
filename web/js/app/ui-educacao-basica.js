/**
 * Controladores de interface para Educação Básica (Frequência, Básica/AEE/Lei 15.100, Material Escolar e Escolas).
 */

import { checkTextFieldPII, formatBRL } from "../money.js";
import { loadEngine } from "./loaders.js";
import { esc, renderAlerts, renderCitations } from "./meta.js";

export async function runFrequencia(app) {
  const out = document.getElementById("frequencia-result");
  if (!out || !app.paramsData) return;

  const { avaliarFrequenciaMultiRegra, conferirCargaNovoEnsinoMedio, verificarAfastamentoLegal } =
    await loadEngine("frequencia");
  const params = app.getActiveParams();
  const val = (id) => document.getElementById(id)?.value ?? "";
  const chk = (id) => Boolean(document.getElementById(id)?.checked);

  if (app.freqMode === "afastamento") {
    const res = verificarAfastamentoLegal(
      {
        motivo: val("freq-afast-motivo") || "saude_exercicios_domiciliares",
        mes_gestacao: val("freq-afast-mes-gestacao") || null,
        possui_atestado_ou_declaracao: chk("freq-afast-doc"),
        instituicao_publica: chk("freq-afast-publica"),
      },
      params,
    );

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge badge-green">Amparado por regime legal especial</span>
        <span class="badge badge-blue">CID não obrigatório</span>
        ${res.cobrar_taxa_segunda_chamada_proibido ? '<span class="badge badge-blue">Taxa 2ª chamada proibida</span>' : ""}
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">CID no atestado</div><div class="kpi-val">Dispensado</div></div>
        <div class="kpi-box"><div class="kpi-label">Ativ. alternativas</div><div class="kpi-val">${res.direito_provas_ou_atividades_alternativas ? "Garantido" : "Não"}</div></div>
        ${res.duracao_padrao_meses ? `<div class="kpi-box"><div class="kpi-label">Duração padrão</div><div class="kpi-val">${esc(String(res.duracao_padrao_meses))} meses</div></div>` : ""}
      </div>
      ${renderAlerts(res.alertas, "alert-amber")}
      <div class="checklist-group">
        <h4>Requisitos documentais</h4>
        <ul>${res.requisitos_documentais.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
      </div>
      <div class="checklist-group">
        <h4>Prazos e procedimentos</h4>
        <ul>${res.prazos_e_procedimentos.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>
      </div>
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
    return;
  }

  if (app.freqMode === "nem") {
    const res = conferirCargaNovoEnsinoMedio(
      {
        modalidade: val("freq-nem-modalidade") || "regular",
        horas_fgb_ofertadas: val("freq-nem-fgb") || 0,
        horas_itinerario_ou_tecnico_ofertadas: val("freq-nem-itinerario") || 0,
        curso_tecnico_cnct_horas: val("freq-nem-cnct") || null,
      },
      params,
    );

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${res.conforme_lei_14945 ? "badge-green" : "badge-red"}">
          ${res.conforme_lei_14945 ? "Conforme Lei nº 14.945/2024" : "Abaixo do mínimo da Lei 14.945"}
        </span>
        ${res.regra_articulacao_300h_aplicavel ? '<span class="badge badge-blue">Articulação CNCT (1.800h FGB)</span>' : ""}
      </div>
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">FGB mínima</div><div class="kpi-val">${esc(String(res.fgb_minima_exigida))}h</div></div>
        <div class="kpi-box"><div class="kpi-label">Itinerário / Téc. mín.</div><div class="kpi-val">${esc(String(res.itinerario_ou_tecnico_minimo))}h</div></div>
        <div class="kpi-box"><div class="kpi-label">Total ofertado</div><div class="kpi-val">${esc(String(res.total_ofertado))}h / ${esc(String(res.total_minimo_exigido))}h</div></div>
      </div>
      <div class="alert-box alert-blue">${esc(res.regra_aplicada)}</div>
      ${renderAlerts(res.alertas, "alert-amber")}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
    return;
  }

  // Submodo padrão: Frequência 60/75/80%
  const res = avaliarFrequenciaMultiRegra(
    {
      etapa: val("freq-etapa") || "medio",
      unidade: val("freq-unidade") || "aulas",
      total_previsto: val("freq-total") || "1",
      faltas_acumuladas: val("freq-faltas") || "0",
      faltas_amparadas_lei: val("freq-amparadas") || "0",
      idade_estudante: val("freq-idade") || null,
      recebe_pe_de_meia: chk("freq-pedemeia"),
      recebe_bolsa_familia: chk("freq-bolsafam"),
      participa_partiu_if: chk("freq-partiuif"),
    },
    params,
  );

  const sitMap = {
    regular_todos_pisos: ["Regular em todos os pisos", "badge-green"],
    atencao_zona_critica_pe_de_meia: ["Zona crítica Pé-de-Meia (75%–79,9%)", "badge-amber"],
    atende_pre_escola_60: ["Regular Pré-escola (60%+)", "badge-green"],
    risco_reprovacao_ldb: ["Abaixo do mínimo LDB", "badge-red"],
  };
  const [sitLabel, sitCls] = sitMap[res.situacao_geral] || [res.situacao_geral, "badge-blue"];

  const rowsHtml = (res.pisos || [])
    .map((p) => {
      const badgeCls = p.atendido ? "badge-green" : p.aplicavel_ao_perfil ? "badge-red" : "badge-amber";
      const badgeLbl = p.atendido ? "Atendido" : "Abaixo";
      const subMeta = p.atendido
        ? `saldo: ${p.saldo_faltas_restantes}`
        : `excesso: ${p.excedente_faltas}`;
      return `
        <tr>
          <td><strong>${esc(p.nome)}</strong><br /><small style="color:var(--ink-muted)">${esc(p.regra_legal)}</small></td>
          <td class="num"><strong>${esc(String(p.max_faltas_permitidas))}</strong><br /><small style="color:var(--ink-muted)">${esc(subMeta)}</small></td>
          <td><span class="badge ${badgeCls}">${esc(badgeLbl)}</span></td>
        </tr>`;
    })
    .join("");

  const crossHtml = (res.cross_links || [])
    .map(
      (lk) => `
      <div class="alert-box alert-green">
        <strong>${esc(lk.projeto)} · ${esc(lk.ferramenta)}</strong><br />
        <span>${esc(lk.descricao)}</span>
        ${lk.url ? ` <a href="${esc(lk.url)}" target="_blank" rel="noopener">Acessar ↗</a>` : ""}
      </div>`,
    )
    .join("");

  out.innerHTML = `
    <div class="badges-row" style="margin-bottom:0.75rem">
      <span class="badge ${sitCls}">${esc(sitLabel)}</span>
      ${res.zona_critica_pe_de_meia ? '<span class="badge badge-red">Perde parcela R$ 200 Pé-de-Meia</span>' : ""}
    </div>
    <div class="kpi-strip">
      <div class="kpi-box"><div class="kpi-label">Frequência apurada</div><div class="kpi-val">${esc(String(res.frequencia_atual_pct))}%</div></div>
      <div class="kpi-box"><div class="kpi-label">Faltas computáveis</div><div class="kpi-val">${esc(String(res.faltas_computaveis))}</div></div>
      <div class="kpi-box"><div class="kpi-label">Presenças</div><div class="kpi-val">${esc(String(res.presencas_computaveis))} / ${esc(String(res.total_previsto))}</div></div>
    </div>
    ${renderAlerts(res.alertas, res.zona_critica_pe_de_meia || !res.atende_75 ? "alert-red" : "alert-amber")}
    <div class="table-scroll" style="margin:0.75rem 0">
      <table class="data-table">
        <thead><tr><th>Piso legal</th><th>Máx. / Saldo</th><th>Status</th></tr></thead>
        <tbody>${rowsHtml}</tbody>
      </table>
    </div>
    ${crossHtml}
    ${renderCitations(res.citacoes_legais, res.aviso_legal)}
  `;
}

export async function runBasica(app) {
  const out = document.getElementById("basica-result");
  if (!out || !app.paramsData) return;

  const { calcularCorteEtarioEVaga, verificarInclusaoAee, verificarLei15100Dispositivos } =
    await loadEngine("basica");
  const params = app.getActiveParams();
  const val = (id) => document.getElementById(id)?.value ?? "";
  const chk = (id) => Boolean(document.getElementById(id)?.checked);

  if (app.basicaMode === "aee") {
    const res = verificarInclusaoAee(
      {
        tipo_escola: val("basica-aee-escola") || "publica",
        publico_alvo_aee: val("basica-aee-publico") || "tea",
        necessita_profissional_apoio: chk("basica-aee-apoio"),
        escola_recusou_vaga: chk("basica-aee-recusa"),
        escola_cobrou_taxa_extra: chk("basica-aee-taxa"),
      },
      params,
    );

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge badge-green">Vaga garantida em classe comum</span>
        <span class="badge badge-blue">Laudo não exigido p/ iniciar AEE</span>
        <span class="badge ${res.tem_violacao_grave ? "badge-red" : "badge-green"}">
          ${res.tem_violacao_grave ? "Violação grave apontada" : "Taxa extra proibida (ADI 5357)"}
        </span>
      </div>
      ${renderAlerts(res.alertas, res.tem_violacao_grave ? "alert-red" : "alert-amber")}
      <div class="checklist-group">
        <h4>Direitos exigíveis</h4>
        <ul>${res.direitos_exigiveis.map((d) => `<li>${esc(d)}</li>`).join("")}</ul>
      </div>
      <div class="checklist-group">
        <h4>Plano Educacional Individualizado (PEI) e documentos</h4>
        <ul>${res.checklist_pei_e_documentos.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>
      </div>
      <div class="checklist-group">
        <h4>Canais de denúncia</h4>
        <ul>${res.canais_denuncia.map((c) => `<li>${esc(c)}</li>`).join("")}</ul>
      </div>
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
    return;
  }

  if (app.basicaMode === "lei15100") {
    const res = verificarLei15100Dispositivos(
      {
        momento_escolar: val("basica-disp-momento") || "recreio_intervalo",
        autorizacao_docente_pedagogica: chk("basica-disp-pedagogico"),
        uso_acessibilidade_ou_inclusao: chk("basica-disp-acessibilidade"),
        uso_condicao_saude: chk("basica-disp-saude"),
        situacao_perigo_ou_forca_maior: chk("basica-disp-perigo"),
      },
      params,
    );

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${res.uso_permitido ? "badge-green" : "badge-red"}">
          ${res.uso_permitido ? "Uso PERMITIDO neste contexto" : "Uso RESTRITO (Lei 15.100/2025)"}
        </span>
      </div>
      <div class="alert-box ${res.uso_permitido ? "alert-green" : "alert-blue"}">${esc(res.resumo_regra)}</div>
      ${renderAlerts(res.alertas, "alert-amber")}
      ${
        res.excecoes_aplicaveis.length
          ? `<div class="checklist-group"><h4>Exceções legais aplicáveis</h4><ul>${res.excecoes_aplicaveis
              .map((e) => `<li>${esc(e)}</li>`)
              .join("")}</ul></div>`
          : ""
      }
      <div class="checklist-group">
        <h4>Orientações escola e família</h4>
        <ul>${res.orientacoes_escola_familia.map((o) => `<li>${esc(o)}</li>`).join("")}</ul>
      </div>
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
    return;
  }

  // Submodo padrão: Corte Etário 31/03 & Direito à Vaga
  const res = calcularCorteEtarioEVaga(
    {
      ano_nascimento: val("basica-ano-nasc") || 2021,
      aniversario_ate_31_marco: chk("basica-ate-31-marco"),
      ano_letivo_alvo: val("basica-ano-alvo") || 2027,
      ja_cursava_etapa_anterior_em_transferencia: chk("basica-transferencia"),
      precisa_transporte_escolar: chk("basica-transporte"),
      vaga_negada_ou_fila_espera: chk("basica-vaga-negada"),
    },
    params,
  );

  out.innerHTML = `
    <div class="badges-row" style="margin-bottom:0.75rem">
      <span class="badge badge-green">${esc(res.etapa_indicada)}</span>
      ${res.dever_estado_vaga_imediato ? '<span class="badge badge-blue">Dever imediato de vaga (Tema 548)</span>' : ""}
    </div>
    <div class="kpi-strip">
      <div class="kpi-box"><div class="kpi-label">Data-corte</div><div class="kpi-val">${esc(res.data_corte)}</div></div>
      <div class="kpi-box"><div class="kpi-label">Idade no corte</div><div class="kpi-val">${esc(String(res.idade_em_31_marco))} anos</div></div>
      <div class="kpi-box"><div class="kpi-label">Obrigatório (4–17)</div><div class="kpi-val">${res.ensino_obrigatorio_para_familia ? "Sim" : "Facultativo"}</div></div>
    </div>
    ${renderAlerts(res.alertas, "alert-amber")}
    <div class="checklist-group">
      <h4>Roteiro de exigibilidade da vaga e continuidade</h4>
      <ul>${res.roteiro_exigibilidade_vaga.map((r) => `<li>${esc(r)}</li>`).join("")}</ul>
    </div>
    ${renderCitations(res.citacoes_legais, res.aviso_legal)}
  `;
}

export async function runMaterialEscolar(app) {
  const out = document.getElementById("material-escolar-result");
  if (!out || !app.paramsData) return;

  const { auditarListaMaterial, verificarEscolaPrivada } = await loadEngine("material-escolar");
  const params = app.getActiveParams();
  const val = (id) => document.getElementById(id)?.value ?? "";
  const chk = (id) => Boolean(document.getElementById(id)?.checked);

  if (app.matMode === "privada") {
    const res = verificarEscolaPrivada(
      {
        situacao: val("mat-priv-situacao") || "desistencia_antes_aulas",
        dias_antecedencia_planilha: val("mat-priv-dias") || null,
        valor_pago_antecipado: val("mat-priv-valor") || null,
        percentual_retencao_exigido: val("mat-priv-pct") || null,
        inadimplencia_no_ano_anterior: chk("mat-priv-inadimplente"),
      },
      params,
    );

    const kpisHtml =
      res.valor_pago_antecipado !== null
        ? `
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Valor pago</div><div class="kpi-val">${esc(formatBRL(res.valor_pago_antecipado))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Teto ref. 10%</div><div class="kpi-val">${esc(formatBRL(res.valor_referencia_max_10pct || 0))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Restituição mín.</div><div class="kpi-val">${esc(formatBRL(res.valor_restituicao_minima_referencia || 0))}</div></div>
      </div>`
        : "";

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${res.pratica_ilegal_ou_abusiva ? "badge-red" : "badge-blue"}">
          ${res.pratica_ilegal_ou_abusiva ? "Prática ilegal / abusiva apontada" : "Orientação legal aplicável"}
        </span>
        <span class="badge badge-blue">Planilha 45 dias (Lei 9.870)</span>
      </div>
      <div class="alert-box ${res.pratica_ilegal_ou_abusiva ? "alert-red" : "alert-blue"}">
        <strong>${esc(res.enquadramento_legal)}</strong><br />
        <span>${esc(res.explicacao_detalhada)}</span>
      </div>
      ${kpisHtml}
      ${renderAlerts(res.alertas, "alert-amber")}
      <div class="checklist-group">
        <h4>Direitos garantidos</h4>
        <ul>${res.direitos_garantidos.map((d) => `<li>${esc(d)}</li>`).join("")}</ul>
      </div>
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
    return;
  }

  // Submodo padrão: Auditor de Lista de Material Escolar
  const texto = val("mat-lista-texto");
  const piiErr = checkTextFieldPII([["Lista de material", texto]]);
  if (piiErr) {
    out.innerHTML = `<div class="alert-box alert-red">${esc(piiErr)}</div>`;
    return;
  }

  const linhas = String(texto || "")
    .split(/[\r\n;]+/)
    .map((s) => s.trim())
    .filter(Boolean);
  if (linhas.length === 0) {
    out.innerHTML = `<div class="alert-box alert-blue">Cole ao menos um item na caixa ao lado para auditar pela Lei nº 12.886/2013 e pelo CDC.</div>`;
    return;
  }

  const res = auditarListaMaterial(
    {
      itens_texto: texto,
      etapa: val("mat-etapa") || "fundamental",
    },
    params,
    app.paramsData.material_escolar_regras,
  );

  const statusBadge = {
    proibido: ["Proibido", "badge-red"],
    alerta: ["Alerta CDC", "badge-amber"],
    permitido: ["OK", "badge-green"],
  };

  const rowsHtml = (res.itens_auditados || [])
    .map((item) => {
      const [lbl, cls] = statusBadge[item.status] || [item.status, "badge-blue"];
      return `
        <tr>
          <td><strong>${esc(item.item_original)}</strong></td>
          <td><small style="color:var(--ink-muted)">${esc(item.motivo)}</small></td>
          <td><span class="badge ${cls}">${esc(lbl)}</span></td>
        </tr>`;
    })
    .join("");

  const letterHtml = res.modelo_solicitacao_anonima
    ? `
    <div class="checklist-group" style="margin-top:0.85rem">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:0.5rem">
        <h4 style="margin:0">Texto-modelo anônimo para escola / Procon</h4>
        <button type="button" class="btn btn-sm" id="btn-copy-letter">Copiar modelo</button>
      </div>
      <span id="copy-letter-status" class="badge badge-green" hidden style="margin-top:0.4rem"></span>
      <pre class="letter-box">${esc(res.modelo_solicitacao_anonima)}</pre>
    </div>`
    : "";

  out.innerHTML = `
    <div class="badges-row" style="margin-bottom:0.75rem">
      <span class="badge ${res.total_proibidos > 0 ? "badge-red" : "badge-green"}">
        ${res.total_proibidos} proibido(s) (Lei 12.886)
      </span>
      <span class="badge ${res.total_alertas > 0 ? "badge-amber" : "badge-blue"}">
        ${res.total_alertas} alerta(s) CDC
      </span>
      <span class="badge badge-green">${res.total_permitidos} permitido(s)</span>
    </div>
    ${renderAlerts(res.alertas, "alert-amber")}
    <div class="table-scroll" style="margin:0.75rem 0">
      <table class="data-table">
        <thead><tr><th>Item da lista</th><th>Análise legal</th><th>Status</th></tr></thead>
        <tbody>${rowsHtml}</tbody>
      </table>
    </div>
    ${letterHtml}
    ${renderCitations(res.citacoes_legais, res.aviso_legal)}
  `;

  document.getElementById("btn-copy-letter")?.addEventListener("click", () => {
    const txt = res.modelo_solicitacao_anonima || "";
    const st = document.getElementById("copy-letter-status");
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard
        .writeText(txt)
        .then(() => {
          if (st) {
            st.textContent = "Modelo anônimo copiado para a área de transferência.";
            st.hidden = false;
          }
        })
        .catch(() => {});
    }
  });
}

export async function updateEscolasShardStatus(app) {
  const infoBar = document.getElementById("esc-shard-info");
  const badge = document.getElementById("esc-download-status");
  const manifest = app.paramsData?.escolas_manifest;
  const uf = (document.getElementById("esc-uf")?.value || "DF").toUpperCase();
  const entry = manifest?.ufs?.[uf];
  if (!entry) return;

  const statusSeq = (app._escolasStatusSeq = (app._escolasStatusSeq || 0) + 1);
  const { isEscolasUfCached } = await loadEngine("escolas");
  const kb = Math.max(1, Math.round(Number(entry.size_bytes || 0) / 1024));
  const cached = Boolean(app.escolasShards?.[uf]) || (await isEscolasUfCached(uf, manifest));
  const curUf = (document.getElementById("esc-uf")?.value || "DF").toUpperCase();
  if (app._escolasStatusSeq !== statusSeq || curUf !== uf) return;

  if (infoBar) {
    const span = infoBar.querySelector("span");
    if (span) {
      span.textContent =
        `${uf}: ${Number(entry.total_escolas).toLocaleString("pt-BR")} escolas ` +
        `(${Number(entry.escolas_com_ideb).toLocaleString("pt-BR")} com IDEB) · ${kb} KB`;
    }
  }
  if (badge) {
    badge.textContent = cached ? `${uf} salvo offline` : `${uf} sob demanda (${kb} KB)`;
    badge.className = cached ? "badge badge-green" : "badge badge-blue";
  }
}

export async function runEscolas(app, forceDownload = false) {
  const out = document.getElementById("escolas-result");
  const badge = document.getElementById("esc-download-status");
  const infoBar = document.getElementById("esc-shard-info");
  if (!out || !app.paramsData) return;

  const tabSeq = app._tabSeq;
  const runSeq = (app._escolasRunSeq = (app._escolasRunSeq || 0) + 1);
  const val = (id) => document.getElementById(id)?.value ?? "";
  const chk = (id) => Boolean(document.getElementById(id)?.checked);

  const uf = (val("esc-uf") || "DF").toUpperCase();
  const municipio = val("esc-municipio") || null;
  const termo = val("esc-termo") || null;
  const isStale = () => {
    const curUf = (document.getElementById("esc-uf")?.value || "DF").toUpperCase();
    return (
      app._escolasRunSeq !== runSeq ||
      app._tabSeq !== tabSeq ||
      app.viewMode !== "tool" ||
      app.activeTab !== "escolas" ||
      curUf !== uf
    );
  };

  const piiErr = checkTextFieldPII([
    ["Município", municipio || ""],
    ["Termo de busca", termo || ""],
  ]);
  if (piiErr) {
    out.innerHTML = `<div class="alert-box alert-red">${esc(piiErr)}</div>`;
    return;
  }

  const manifest = app.paramsData.escolas_manifest;
  const entry = manifest?.ufs?.[uf];
  if (!manifest || !entry) {
    out.innerHTML = `<div class="alert-box alert-red">Lista nacional de escolas indisponível.</div>`;
    return;
  }

  const {
    AVISO_LGPD_ENEM_ESCOLAS,
    NOTA_METODOLOGICA_RED_ZEROS,
    buscarEscolasBasica,
    isEscolasUfCached,
    loadEscolasUf,
  } = await loadEngine("escolas");
  if (isStale()) return;

  const kb = Math.max(1, Math.round(Number(entry.size_bytes || 0) / 1024));
  app.escolasShards = app.escolasShards || {};
  const alreadyReady =
    Boolean(app.escolasShards[uf]) || (await isEscolasUfCached(uf, manifest));
  if (isStale()) return;

  if (!alreadyReady && !forceDownload) {
    if (infoBar) {
      const span = infoBar.querySelector("span");
      if (span) {
        span.textContent =
          `${uf}: ${Number(entry.total_escolas).toLocaleString("pt-BR")} escolas ` +
          `(${Number(entry.escolas_com_ideb).toLocaleString("pt-BR")} com IDEB) · ${kb} KB`;
      }
    }
    if (badge) {
      badge.textContent = `${uf} sob demanda (${kb} KB)`;
      badge.className = "badge badge-blue";
    }
    out.innerHTML = `
      <div class="alert-box alert-blue">
        Os dados estaduais de <strong>${esc(uf)}</strong> (${Number(entry.total_escolas).toLocaleString("pt-BR")} escolas,
        <strong>${kb} KB</strong>) são carregados apenas quando você pedir.
        Clique em <strong>Carregar UF</strong> ou <strong>Buscar Escolas na UF</strong> para consultar.
      </div>`;
    return;
  }

  try {
    let loaded = app.escolasShards[uf];
    if (!loaded) {
      if (badge) {
        badge.textContent = `Carregando ${uf} (${kb} KB)…`;
        badge.className = "badge badge-amber";
      }
      out.innerHTML = `<div class="alert-box alert-blue">Carregando lista de escolas de ${esc(uf)}…</div>`;
      loaded = await loadEscolasUf(uf, manifest, {
        baseUrl: `${app.basePath}data/escolas`,
      });
      app.escolasShards[uf] = loaded;
    }
    if (isStale()) return;

    if (badge) {
      const origemLabel =
        loaded.origem === "cache-offline-sha256"
          ? "salvo offline"
          : loaded.origem === "memoria"
            ? "em memória"
            : "verificado";
      badge.textContent = `${uf} pronto · ${origemLabel}`;
      badge.className = "badge badge-green";
    }

    const res = buscarEscolasBasica(
      {
        uf,
        municipio_busca: municipio,
        termo_busca: termo,
        rede: val("esc-rede") || "todas",
        etapa: val("esc-etapa") || "todas",
        localizacao: val("esc-localizacao") || "todas",
        apenas_aee: chk("esc-aee"),
        apenas_acessibilidade: chk("esc-acessibilidade"),
        apenas_biblioteca: chk("esc-biblioteca"),
        apenas_internet_alunos: chk("esc-internet"),
        apenas_quadra: chk("esc-quadra"),
        apenas_apoio_psicossocial: chk("esc-psicossocial"),
        apenas_com_ideb: chk("esc-com-ideb"),
        ordenar_por: val("esc-ordenar") || "relevancia",
        limite: Number(val("esc-limite") || 15),
      },
      loaded.shardData,
      entry,
      { origem: loaded.origem },
    );

    const redeStyle = {
      federal: ["FEDERAL", "badge-green"],
      estadual: ["ESTADUAL / DF", "badge-blue"],
      municipal: ["MUNICIPAL", "badge-blue"],
      privada: ["PRIVADA", "badge-neutral"],
    };

    const fmtDeltaTrend = (val) => {
      if (val === null || val === undefined) return "—";
      if (val > 0) return `+${val}`;
      if (val < 0) return `\u2212${Math.abs(val)}`;
      return "= 0";
    };

    const fmtAreaCell = (areaObj, isRed = false) => {
      if (!areaObj) return isRed ? `n &lt; ${esc(String(res.enem_min_n))}` : "—";
      return `<strong>${esc(String(areaObj.p50))}</strong> <small>(${esc(String(areaObj.p25))}\u2013${esc(String(areaObj.p75))})</small>`;
    };

    const renderEnemEscolaSection = (e) => {
      if (!res.enem_disponivel_no_shard || e.enem_status === "sem_dados_enem_no_shard") {
        return `<div class="badges-row" style="margin-top:0.4rem"><span class="badge badge-neutral">ENEM 2024\u20132025 não incluído neste pacote estadual</span></div>`;
      }
      if (e.enem_status === "sem_ensino_medio") {
        return `<div class="alert-box alert-blue" style="margin-top:0.5rem"><strong>ENEM não aplicável:</strong> esta unidade não oferta Ensino Médio no Censo Escolar ${esc(String(res.ano_censo))}.</div>`;
      }
      if (e.enem_status === "amostra_insuficiente") {
        return `<div class="alert-box alert-amber" style="margin-top:0.5rem"><strong>Amostra insuficiente no ENEM 2024\u20132025:</strong> esta escola oferta Ensino Médio, mas não atingiu o corte mínimo de <strong>${esc(String(res.enem_min_n))}</strong> estudantes presentes nas 4 provas objetivas (corte mínimo de privacidade).</div>`;
      }

      const y24 = e.enem_anos?.["2024"] || null;
      const y25 = e.enem_anos?.["2025"] || null;
      const tend = e.enem_tendencia_2024_2025 || null;
      const dp = e.enem_delta_pares || null;

      let deltaHtml = "";
      if (dp) {
        if (dp.status === "ok") {
          const dVal = Number(dp.delta_media_4obj ?? 0);
          const alertCls = dVal > 0 ? "alert-green" : dVal < 0 ? "alert-amber" : "alert-blue";
          const badgeCls = dVal > 0 ? "badge-green" : dVal < 0 ? "badge-amber" : "badge-blue";
          const badgeTxt =
            dVal > 0
              ? `+${dVal} pts acima`
              : dVal < 0
                ? `\u2212${Math.abs(dVal)} pts abaixo`
                : "= 0 pts (na mediana)";
          deltaHtml = `
            <div class="alert-box ${alertCls}" style="margin-top:0.5rem">
              <div class="badges-row" style="margin-bottom:0.25rem">
                <span class="badge ${badgeCls}">${esc(badgeTxt)}</span>
                <span class="badge badge-neutral">Delta vs. Pares · ${esc(dp.faixa_ideb_label)}</span>
              </div>
              <span>${esc(dp.resumo)}</span>
            </div>`;
        } else {
          deltaHtml = `
            <div class="alert-box alert-blue" style="margin-top:0.5rem">
              <div class="badges-row" style="margin-bottom:0.25rem">
                <span class="badge badge-neutral">Pares insuficientes</span>
                <span class="badge badge-neutral">Delta vs. Pares · ${esc(dp.faixa_ideb_label)}</span>
              </div>
              <span>${esc(dp.resumo)}</span>
            </div>`;
        }
      }

      const areaRows = [
        { label: "CN (Natureza)", key: "cn", trendKey: "delta_cn", isRed: false },
        { label: "CH (Humanas)", key: "ch", trendKey: "delta_ch", isRed: false },
        { label: "LC (Linguagens)", key: "lc", trendKey: "delta_lc", isRed: false },
        { label: "MT (Matemática)", key: "mt", trendKey: "delta_mt", isRed: false },
        {
          label: "Média 4 objetivas",
          key: "media_4obj",
          trendKey: "delta_media_4obj",
          isMedia: true,
        },
        {
          label: res.enem_red_inclui_zeros ? "RED (inclui zeros*)" : "RED (Redação)",
          key: "red",
          trendKey: "delta_red",
          isRed: true,
        },
      ];

      const bodyHtml = areaRows
        .map((rowMeta) => {
          const td24 = y24
            ? `<td class="num">${rowMeta.isMedia ? `<strong>${esc(String(y24.media_4obj))}</strong>` : fmtAreaCell(y24[rowMeta.key], Boolean(rowMeta.isRed))}</td>`
            : "";
          const td25 = y25
            ? `<td class="num">${rowMeta.isMedia ? `<strong>${esc(String(y25.media_4obj))}</strong>` : fmtAreaCell(y25[rowMeta.key], Boolean(rowMeta.isRed))}</td>`
            : "";
          const tdTend = tend
            ? `<td class="num">${esc(fmtDeltaTrend(tend[rowMeta.trendKey]))}</td>`
            : "";
          return `
            <tr>
              <th scope="row">${esc(rowMeta.label)}</th>
              ${td24}${td25}${tdTend}
            </tr>`;
        })
        .join("");

      const sampleParts = [];
      if (y24) sampleParts.push(`2024: n = ${esc(y24.n.toLocaleString("pt-BR"))}`);
      if (y25) sampleParts.push(`2025: n = ${esc(y25.n.toLocaleString("pt-BR"))}`);
      const redFoot = res.enem_red_inclui_zeros
        ? " · *RED inclui notas zero e em branco dos presentes nas 4 objetivas."
        : "";

      return `
        ${deltaHtml}
        <div class="table-scroll" tabindex="0" role="region" aria-label="Resultados ENEM de ${esc(e.escola)}" style="margin-top:0.5rem">
          <table class="data-table">
            <caption class="sr-only">
              Resultados ENEM por área para ${esc(e.escola)}: mediana, faixa P25 a P75 e tendência 2024 para 2025
            </caption>
            <thead>
              <tr>
                <th scope="col">Área ENEM</th>
                ${y24 ? '<th scope="col" class="num">2024 Mediana (P25\u2013P75)</th>' : ""}
                ${y25 ? '<th scope="col" class="num">2025 Mediana (P25\u2013P75)</th>' : ""}
                ${tend ? '<th scope="col" class="num">Tend. 2024\u21922025</th>' : ""}
              </tr>
            </thead>
            <tbody>${bodyHtml}</tbody>
          </table>
        </div>
        <p style="margin:0.35rem 0 0;font-size:0.78rem;color:var(--ink-muted)">
          Amostra válida (4 provas objetivas): ${sampleParts.join(" · ")}. P25\u2013P75 indica a faixa dos 50% centrais dos participantes.${esc(redFoot)}
        </p>`;
    };

    const cards = res.escolas
      .map((e) => {
        const [rLbl, rCls] = redeStyle[e.rede] || [e.rede.toUpperCase(), "badge-neutral"];
        const bairroTxt = e.bairro ? ` · ${esc(e.bairro)}` : "";
        const etapasHtml = (e.etapas || [])
          .map((et) => `<span class="badge badge-neutral">${esc(et)}</span>`)
          .join("");
        const recHtml = (e.recursos || [])
          .map((rec) => {
            const cls =
              rec.includes("AEE") || rec.includes("Psicólogo") || rec.includes("Assistente social")
                ? "badge-green"
                : "badge-blue";
            return `<span class="badge ${cls}">${esc(rec)}</span>`;
          })
          .join("");

        const fmtIdeb = (v25, v23) =>
          v25 !== null && v25 !== undefined
            ? `${v25.toFixed(1)}${v23 !== null && v23 !== undefined ? ` <small>(2023: ${v23.toFixed(1)})</small>` : ""}`
            : "—";

        const idebHtml = e.possui_ideb
          ? `
            <div class="ideb-grid">
              <div class="ideb-pill"><span>IDEB AI 2025</span><strong>${fmtIdeb(e.ideb_ai_2025, e.ideb_ai_2023)}</strong></div>
              <div class="ideb-pill"><span>IDEB AF 2025</span><strong>${fmtIdeb(e.ideb_af_2025, e.ideb_af_2023)}</strong></div>
              <div class="ideb-pill"><span>IDEB EM 2025</span><strong>${fmtIdeb(e.ideb_em_2025, e.ideb_em_2023)}</strong></div>
            </div>`
          : `<div class="badges-row" style="margin-top:0.4rem"><span class="badge badge-neutral">Sem IDEB observado divulgado neste ciclo</span></div>`;

        return `
          <article class="offer-item">
            <div class="offer-top">
              <h4 class="offer-title">${esc(e.escola)}</h4>
              <span class="badge ${rCls}">${esc(rLbl)}</span>
            </div>
            <div class="offer-meta">
              ${esc(e.municipio)}${bairroTxt}/${esc(e.uf)} · ${esc(e.localizacao)} · INEP ${esc(String(e.co_entidade))} · <strong>${esc(e.matriculas_basica.toLocaleString("pt-BR"))}</strong> matrículas
            </div>
            ${etapasHtml ? `<div class="badges-row" style="margin-bottom:0.4rem">${etapasHtml}</div>` : ""}
            ${idebHtml}
            ${renderEnemEscolaSection(e)}
            ${recHtml ? `<div class="badges-row" style="margin-top:0.45rem">${recHtml}</div>` : ""}
          </article>`;
      })
      .join("");

    const escCitacoes = [
      {
        norma: "Lei nº 9.394/1996 (LDB) e Decreto nº 6.094/2007",
        dispositivo: "Censo Escolar + IDEB INEP",
        url_oficial: "https://www.gov.br/inep/pt-br/areas-de-atuacao/pesquisas-estatisticas-e-indicadores/ideb",
        resumo: "Indicadores oficiais de aprovação, SAEB e matrícula escolar por unidade.",
      },
      {
        norma: "Lei nº 13.146/2015 (LBI) e Lei nº 13.935/2019",
        dispositivo: "AEE, Acessibilidade e Equipe Psicossocial",
        url_oficial: "https://www.planalto.gov.br/ccivil_03/_ato2019-2022/2019/lei/l13935.htm",
        resumo: "Registra recursos de inclusão, Libras/Braille, psicólogo e assistente social.",
      },
    ];

    const totalComIdeb = Number(
      res.total_com_ideb ?? res.escolas.filter((e) => e.possui_ideb).length,
    );
    const totalComEnem = Number(res.total_com_enem ?? 0);

    const extraAlertas = (res.alertas || []).filter(
      (a) => a !== AVISO_LGPD_ENEM_ESCOLAS && a !== NOTA_METODOLOGICA_RED_ZEROS,
    );

    const enemBannerHtml = res.enem_disponivel_no_shard
      ? res.total_escolas_filtradas > 0
        ? `
        <div class="alert-box alert-blue">
          <strong>Comparação contextual (não é ranking):</strong> o <em>Delta vs. Pares</em>
          compara cada escola apenas com unidades da mesma UF, rede e faixa de IDEB EM 2025
          (mínimo de 5 escolas, incluindo a própria escola). Não constitui ranking nacional
          nem avaliação punitiva.
        </div>
        <div class="alert-box alert-blue">
          <strong>Aviso LGPD / Desacoplamento:</strong> ${esc(AVISO_LGPD_ENEM_ESCOLAS)}
        </div>
        ${
          res.enem_red_inclui_zeros
            ? `<div class="alert-box alert-amber"><strong>Nota metodológica — Redação (RED):</strong> ${esc(NOTA_METODOLOGICA_RED_ZEROS)}</div>`
            : ""
        }`
        : ""
      : `
        <div class="alert-box alert-blue">
          <strong>ENEM por escola ainda não disponível neste arquivo de dados de ${esc(res.uf)}.</strong>
          Os dados do Censo Escolar e do IDEB continuam completos. Quando o pacote estadual de dados incluir
          os agregados ENEM 2024\u20132025 (n ≥ ${esc(String(res.enem_min_n))}), as medianas, a tendência e o Delta vs. Pares
          aparecerão automaticamente aqui.
        </div>`;

    out.innerHTML = `
      <div class="kpi-strip">
        <div class="kpi-box"><div class="kpi-label">Encontradas</div><div class="kpi-val">${esc(res.total_escolas_filtradas.toLocaleString("pt-BR"))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Total em ${esc(res.uf)}</div><div class="kpi-val">${esc(res.total_escolas_uf.toLocaleString("pt-BR"))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Censo / IDEB</div><div class="kpi-val">${esc(String(res.ano_censo))} / ${esc(String(res.ano_ideb))}</div></div>
        <div class="kpi-box"><div class="kpi-label">Com nota IDEB</div><div class="kpi-val">${esc(totalComIdeb.toLocaleString("pt-BR"))}</div></div>
        ${
          res.enem_disponivel_no_shard
            ? `<div class="kpi-box"><div class="kpi-label">Com ENEM (n≥${esc(String(res.enem_min_n))})</div><div class="kpi-val">${esc(totalComEnem.toLocaleString("pt-BR"))}</div></div>`
            : ""
        }
      </div>
      ${enemBannerHtml}
      ${renderAlerts(extraAlertas, "alert-amber")}
      <div class="offer-list">${cards}</div>
      ${renderCitations(escCitacoes, res.aviso_legal)}
    `;
    if (!isStale()) {
      await app.finalizeResult("escolas", tabSeq);
    }
  } catch (err) {
    if (isStale()) return;
    const msg = err instanceof Error ? err.message : String(err);
    if (badge) {
      badge.textContent = `Erro ao carregar ${uf}`;
      badge.className = "badge badge-red";
    }
    out.innerHTML = `<div class="alert-box alert-red">${esc(msg)}</div>`;
  }
}

export async function runCrecheTransporte() {
  const out = document.getElementById("creche-transporte-result");
  if (!out) return;

  try {
    const { avaliarCrecheTransporteMerenda } = await loadEngine("creche-transporte");
    const res = avaliarCrecheTransporteMerenda({
      idade_anos: document.getElementById("creche-idade")?.value || "3",
      zona_residencia: document.getElementById("creche-zona")?.value || "urbana",
      distancia_escola_km: document.getElementById("creche-dist")?.value || "0",
      negativa_ou_fila_creche: document.getElementById("creche-fila")?.checked ?? false,
      necessidade_alimentar_especial: document.getElementById("creche-alim")?.checked ?? false,
      rede_publica: document.getElementById("creche-publica")?.checked ?? true,
    });

    out.innerHTML = `
      <div class="badges-row" style="margin-bottom:0.75rem">
        <span class="badge ${res.direito_vaga_imediata ? "badge-green" : "badge-blue"}">Vaga imediata (Tema 548): ${res.direito_vaga_imediata ? "Sim" : "Ver regra da faixa/rede"}</span>
        <span class="badge ${res.direito_transporte_gratuito ? "badge-green" : "badge-blue"}">Transporte PNATE: ${res.direito_transporte_gratuito ? "Garantido" : "Conferir regra local"}</span>
        <span class="badge ${res.direito_alimentacao_adaptada ? "badge-green" : "badge-blue"}">Merenda adaptada: ${res.direito_alimentacao_adaptada ? "Garantida" : "Não solicitada"}</span>
      </div>
      <div class="alert-box alert-blue"><strong>Faixa identificada:</strong> ${esc(res.etapa_faixa)}</div>
      <div class="alert-box alert-amber"><strong>Texto sugerido para protocolo (sem dados pessoais):</strong><br />${esc(res.texto_protocolo_sugerido)}</div>
      ${renderAlerts(res.alertas, "alert-amber")}
      ${renderCitations(res.citacoes_legais, res.aviso_legal)}
    `;
  } catch (err) {
    out.innerHTML = `<div class="alert-box alert-red">${esc(err instanceof Error ? err.message : String(err))}</div>`;
  }
}
