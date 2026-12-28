/**
 * Dossiê A4 imprimível, cópia de resumo, rascunho de protocolo formal (14 canais),
 * compartilhamento offline Link/QR, exportação de calendário .ics e links contextuais.
 * 100% offline e Zero-PII.
 */

import {
  buildPlainTextSummary as coreBuildPlainTextSummary,
  collectPanelParameters as coreCollectPanelParameters,
  extractResultLines as coreExtractResultLines,
  renderShareQrInto as coreRenderShareQrInto,
  triggerIcsDownload as coreTriggerIcsDownload,
} from "../vendor/ecobr/report-core.js";
import { createQrSvgElement } from "./qrcode.js";

function cleanText(text) {
  return String(text ?? "")
    .replace(/\s+/g, " ")
    .trim();
}

export function collectPanelParameters(panelEl) {
  return coreCollectPanelParameters(panelEl);
}

export function extractResultLines(resultEl, opts = {}) {
  return coreExtractResultLines(resultEl, opts);
}

export function buildPlainTextSummary({
  title,
  competencia = "",
  paramsLines = [],
  resultLines = [],
  legalNotice = "",
}) {
  const raw = coreBuildPlainTextSummary({
    appName: "estudante-br",
    title: cleanText(title) || "estudante-br",
    competencia,
    paramsLines,
    resultLines,
    legalNotice,
  });
  return raw
    .replace("Referência normativa:", "Competência normativa:")
    .replace(
      "Privacidade: simulação calculada no seu aparelho, sem envio de CPF ou dados pessoais.",
      "Garantia de privacidade: nenhum CPF, NIS, matrícula ou nome pessoal incluído.",
    )
    .replace("Dados informados:", "Parâmetros informados:");
}

const PROTOCOL_CHANNELS = {
  sisu: {
    destinatario: "À Coordenação de Graduação / Comissão Permanente de Matrícula da Instituição de Ensino (e Ouvidoria Fala.BR/MEC)",
    assunto: "Conferência de Nota Ponderada Multi-ENEM e Enquadramento no SISU (Portaria Normativa MEC nº 21/2012 e Edital SISU)",
    canal: "Portal Acesso Único / Sistema de Matrícula da IES / Fala.BR (MEC)",
  },
  "enem-proprio": {
    destinatario: "À Banca Organizadora do Processo Próprio (FUVEST / ENEM-USP, COMVEST / Enem-Unicamp ou VUNESP / Unesp-Enem)",
    assunto: "Conferência de Inscrição, Taxa, Modalidade Afirmativa e Aproveitamento da Nota ENEM fora do SISU (ciclo 2027)",
    canal: "Área do Candidato da Banca Oficial (fuvest.br, comvest.unicamp.br ou vunesp.com.br)",
  },
  cotas: {
    destinatario: "À Comissão de Matrícula / Banca de Heteroidentificação ou Avaliação Biopsicossocial da Instituição",
    assunto: "Enquadramento e Conferência Documental pela Nova Lei de Cotas (Lei nº 14.723/2023 e Decreto nº 11.781/2023)",
    canal: "Sistema de Matrícula da IES / Comissão de Heteroidentificação ou Recurso Administrativo",
  },
  fies: {
    destinatario: "À CPSA (Comissão Permanente de Supervisão e Acompanhamento da IES) / Caixa Econômica Federal / FNDE",
    assunto: "Solicitação de Conferência de Elegibilidade, Coparticipação e Tetos no FIES / FIES Social (Res. CG-Fies nº 63/2025)",
    canal: "CPSA da Faculdade / Portal FIES Seleção / Agência Caixa / Fala.BR (MEC/FNDE)",
  },
  bolsas: {
    destinatario: "À Pró-Reitoria de Assistência Estudantil (PRAE / PROAE / Assistência Estudantil da Instituição Federal)",
    assunto: "Requerimento de Assistência Estudantil PNAES (Lei nº 14.914/2024) e Declaração de Acúmulo Permitido de Bolsas",
    canal: "Sistema de Assistência Estudantil da IFES / Protocolo Geral da Universidade ou IF",
  },
  "tecnico:etec": {
    destinatario: "À Comissão do Vestibulinho / Secretaria Acadêmica da ETEC (Centro Paula Souza)",
    assunto: "Conferência de Sistema de Pontuação Acrescida (Lei Estadual SP / Deliberação CEETEPS) no Vestibulinho ETEC",
    canal: "Área do Candidato Vestibulinho ETEC / Secretaria da Unidade ETEC",
  },
  "tecnico:partiu_if": {
    destinatario: "À Coordenação do Programa Partiu IF / Pró-Reitoria de Extensão e Ensino do Instituto Federal",
    assunto: "Solicitação de Inscrição e Conferência de Prioridade no Programa Nacional Partiu IF (Portaria MEC nº 1.169/2024)",
    canal: "Campus do Instituto Federal / Secretaria Municipal ou Estadual de Educação",
  },
  tecnico: {
    destinatario: "À Comissão de Processo Seletivo / Secretaria Acadêmica do Instituto Federal, CEFET ou Escola Técnica",
    assunto: "Conferência de Reserva de Vagas no Ensino Técnico Federal (Lei nº 14.723/2023) e Documentação de Matrícula",
    canal: "Portal de Ingressos do IF / Secretaria Escolar / Ouvidoria Fala.BR",
  },
  "catalogo-tecnico": {
    destinatario: "À Diretoria de Ensino / Ouvidoria da Rede Ofertante (SETEC/MEC, Instituto Federal ou Secretaria Estadual)",
    assunto: "Pedido de Informação sobre Oferta de Curso Técnico Público, Carga Horária CNCT e Editais Abertos",
    canal: "Fala.BR (LAI / SETEC-MEC) / Secretaria Acadêmica da Unidade",
  },
  "eja:rotas": {
    destinatario: "À Secretaria Estadual ou Municipal de Educação — Coordenação de Educação de Jovens e Adultos (EJA / PROEJA)",
    assunto: "Solicitação de Matrícula e Aproveitamento de Estudos em EJA / PROEJA (LDB art. 37–38 e Res. CNE/CEB nº 1/2021)",
    canal: "Diretoria Regional de Ensino / Secretaria Escolar / IF (PROEJA)",
  },
  eja: {
    destinatario: "À Secretaria Estadual de Educação Certificadora / Instituto Federal Credenciado (ENCCEJA / ENEM)",
    assunto: "Requerimento de Certificação de Conclusão ou Declaração Parcial de Proficiência (Portarias INEP nº 7 e nº 15/2026)",
    canal: "Portal da Secretaria Estadual de Educação ou Campus Certificador do IF",
  },
  "frequencia:afastamento": {
    destinatario: "À Direção Escolar e Coordenação Pedagógica da Instituição de Ensino",
    assunto: "Requerimento de Regime de Exercícios Domiciliares e Afastamento Amparado por Lei (Decreto-Lei nº 1.044/1969 e Lei nº 6.202/1975)",
    canal: "Secretaria Escolar (com atestado entregue diretamente no protocolo oficial)",
  },
  "frequencia:novo_em": {
    destinatario: "À Direção Escolar / Conselho Escolar e Diretoria Regional de Ensino",
    assunto: "Conferência da Carga Horária Obrigatória de Formação Geral Básica e Itinerários (Lei nº 14.945/2024)",
    canal: "Diretoria Regional de Ensino / Secretaria de Educação / Ouvidoria",
  },
  frequencia: {
    destinatario: "À Direção Escolar, Coordenação do Pé-de-Meia / Busca Ativa e Secretaria Acadêmica",
    assunto: "Conferência e Justificativa de Frequência Escolar (LDB art. 24, Lei nº 14.818/2024 Pé-de-Meia e Lei nº 13.803/2019)",
    canal: "Secretaria Escolar / Gestão Escolar do MEC-SGP",
  },
  "basica:aee": {
    destinatario: "À Direção Escolar, Secretaria de Educação e Ministério Público / Conselho Tutelar",
    assunto: "Solicitação de Matrícula Inclusiva, AEE e Profissional de Apoio sem Cobrança Adicional (LBI nº 13.146/2015 e STF ADI 5357)",
    canal: "Secretaria Escolar / Ouvidoria SEDUC-SME / MP Estadual",
  },
  "basica:lei15100": {
    destinatario: "À Direção Escolar e Coordenação Pedagógica",
    assunto: "Solicitação de Autorização de Dispositivo por Necessidade de Acessibilidade, Saúde ou Fins Pedagógicos (Lei nº 15.100/2025)",
    canal: "Secretaria Escolar / Coordenação Pedagógica",
  },
  basica: {
    destinatario: "À Secretaria Municipal/Estadual de Educação, Conselho Tutelar e Defensoria Pública / MP Estadual",
    assunto: "Garantia de Vaga na Educação Básica e Aplicação do Corte Etário (CF art. 208, Res. CNE/CEB nº 2/2018 e STF Tema 548)",
    canal: "Central de Matrículas da Rede / Conselho Tutelar / Defensoria Pública Estadual",
  },
  escolas: {
    destinatario: "À Secretaria Municipal ou Estadual de Educação (SEDUC / SME) e Diretoria de Ensino",
    assunto: "Solicitação de Vaga ou Atendimento Educacional Especializado em Unidade Escolar Identificada no Censo Escolar",
    canal: "Portal de Matrícula Municipal/Estadual / Diretoria Regional de Ensino",
  },
  "material-escolar:privada": {
    destinatario: "À Direção/Mantenedora da Escola Privada e ao PROCON Estadual/Municipal",
    assunto: "Questionamento de Reajuste, Multa de Desistência ou Cobrança na Anuidade Escolar (Lei nº 9.870/1999 e CDC)",
    canal: "Secretaria Financeira da Escola / Consumidor.gov.br / PROCON",
  },
  "material-escolar": {
    destinatario: "À Direção Escolar e ao PROCON Estadual ou Municipal",
    assunto: "Impugnação de Itens de Uso Coletivo ou Exigência de Marca na Lista de Material Escolar (Lei nº 12.886/2013 e CDC art. 39)",
    canal: "Coordenação da Escola / PROCON / Senacon (Consumidor.gov.br)",
  },
  estagio: {
    destinatario: "À Coordenação de Estágios da Instituição de Ensino, Parte Concedente e Ministério do Trabalho/MPT",
    assunto: "Regularização de Termo de Compromisso, Jornada, Redução em Provas e Recesso Remunerado de Estágio (Lei nº 11.788/2008)",
    canal: "Central de Estágios da IES / Agente de Integração / Canal Denúncia SIT-MTE / MPT",
  },
  aprendiz: {
    destinatario: "Ao Departamento de RH, Entidade Qualificadora e Inspeção do Trabalho (MTE / MPT)",
    assunto: "Conferência de Contrato de Aprendizagem (CLT arts. 428–433, FGTS 2%, Salário-Hora e Manutenção de Benefícios)",
    canal: "Entidade Formadora / Canal Denúncia Trabalhista (gov.br/trabalho) / MPT",
  },
  "meia-entrada": {
    destinatario: "À Secretaria de Transportes / Empresa Operadora / PROCON / CRAS (ID Jovem)",
    assunto: "Exercício do Direito à Meia-Entrada Estudantil (Lei nº 12.933/2013), ID Jovem ou Passe Livre Estudantil",
    canal: "Bilheteria/SAC do Promotor / PROCON / Gestor de Transporte Local",
  },
  redacao: {
    destinatario: "Ao Participante / Coordenação Pedagógica / Estudo Autônomo ENEM",
    assunto: "Autoavaliação Offline da Redação ENEM (Grade INEP C1-C5) e Impacto na Média Ponderada SISU",
    canal: "Checklist de Revisão Pessoal / Edital MEC-INEP & Portal Acesso Único SISU",
  },
  estudo: {
    destinatario: "Ao Caderno de Erros Pessoal / Plano Semanal de Revisão Espaçada",
    assunto: "Relatório Anônimo de Simulado Offline, Lacunas por Disciplina e Agenda de Revisão",
    canal: "Armazenamento Local do Navegador / Backup Sem Dados Pessoais",
  },
};

export function detectProtocolChannel(slug, submode = null) {
  const compound = submode ? `${slug}:${submode}` : slug;
  return PROTOCOL_CHANNELS[compound] || PROTOCOL_CHANNELS[slug] || {
    destinatario: "Ao Órgão Competente / Secretaria Acadêmica ou Ouvidoria Responsável",
    assunto: "Solicitação de Análise e Protocolo Formal — estudante-br",
    canal: "Protocolo Oficial da Instituição ou Ouvidoria Pública",
  };
}

export function buildProtocolDraft({
  slug,
  submode = null,
  title = "",
  competencia = "",
  paramsLines = [],
  resultLines = [],
  legalLines = [],
}) {
  const ch = detectProtocolChannel(slug, submode);
  const out = [];
  out.push(ch.destinatario);
  out.push(`Assunto: ${ch.assunto}`);
  out.push(`Canal sugerido: ${ch.canal}`);
  out.push("");
  out.push(
    "IDENTIFICAÇÃO DO REQUERENTE (PREENCHA SOMENTE NO PORTAL OFICIAL OU ATENDIMENTO PRESENCIAL):",
  );
  out.push("- Nome completo / Responsável legal: [INSIRA AQUI APENAS NO PROTOCOLO OFICIAL]");
  out.push("- CPF / Nº de Matrícula ou Inscrição: [INSIRA AQUI APENAS NO PROTOCOLO OFICIAL]");
  out.push("- Protocolo anterior / Data da ocorrência: [OPCIONAL]");
  out.push("");
  out.push("1. SÍNTESE FÁTICA E PARÂMETROS CONFERIDOS:");
  if (title) out.push(`- Referência: ${cleanText(title)}${competencia ? ` (tabela ${cleanText(competencia)})` : ""}`);
  for (const p of (paramsLines || []).slice(0, 14)) {
    if (p?.label && p?.value !== undefined) {
      out.push(`- ${cleanText(p.label)}: ${cleanText(p.value)}`);
    }
  }
  out.push("");
  out.push("2. RESULTADO OBJETIVO APURADO PELOS CRITÉRIOS NORMATIVOS:");
  for (const line of (resultLines || []).slice(0, 12)) {
    out.push(`- ${cleanText(line)}`);
  }
  if (legalLines && legalLines.length > 0) {
    out.push("");
    out.push("3. FUNDAMENTAÇÃO LEGAL APLICÁVEL:");
    for (const l of legalLines.slice(0, 8)) {
      out.push(`- ${cleanText(l)}`);
    }
  }
  out.push("");
  out.push("4. PEDIDO OBJETIVO:");
  out.push(
    "Diante do exposto, requer-se a análise documental e o registro formal da presente solicitação conforme as normas vigentes acima citadas, com retorno por escrito em caso de exigência complementar ou indeferimento motivado.",
  );
  out.push("");
  out.push("[Local e data], [__/__/202_]");
  out.push("[Assinatura do(a) estudante ou responsável legal]");
  return out.join("\n");
}

export function mountReportToolbar(
  resultEl,
  {
    includeQrOnPrint = true,
    showIcs = false,
    onPrint = () => {},
    onCopySummary = async () => false,
    onOpenProtocol = () => {},
    onOpenShare = () => {},
    onExportIcs = () => {},
    onTogglePrintQr = () => {},
  } = {},
) {
  if (!resultEl || typeof resultEl.prepend !== "function") return null;
  const existing = resultEl.querySelector?.("[data-report-toolbar]");
  if (existing) existing.remove();

  const doc = resultEl.ownerDocument;
  const bar = doc.createElement("div");
  bar.className = "report-toolbar no-print";
  bar.setAttribute("data-report-toolbar", "true");

  const actions = doc.createElement("div");
  actions.className = "report-toolbar-actions";

  const btnPrint = doc.createElement("button");
  btnPrint.type = "button";
  btnPrint.id = "btn-report-print";
  btnPrint.className = "btn btn-sm btn-primary";
  btnPrint.textContent = "Imprimir Dossiê (A4)";
  btnPrint.addEventListener("click", () => onPrint());

  const btnCopy = doc.createElement("button");
  btnCopy.type = "button";
  btnCopy.id = "btn-report-copy";
  btnCopy.className = "btn btn-sm";
  btnCopy.textContent = "Copiar Resumo";
  btnCopy.addEventListener("click", async () => {
    const ok = await onCopySummary();
    if (ok) {
      btnCopy.textContent = "Resumo copiado ✓";
      setTimeout(() => {
        btnCopy.textContent = "Copiar Resumo";
      }, 2200);
    }
  });

  const btnProtocol = doc.createElement("button");
  btnProtocol.type = "button";
  btnProtocol.id = "btn-report-protocol";
  btnProtocol.className = "btn btn-sm";
  btnProtocol.textContent = "Texto para Protocolo";
  btnProtocol.addEventListener("click", () => onOpenProtocol());

  const btnShare = doc.createElement("button");
  btnShare.type = "button";
  btnShare.id = "btn-report-share";
  btnShare.className = "btn btn-sm";
  btnShare.textContent = "Compartilhar Link / QR / PNG";
  btnShare.addEventListener("click", () => onOpenShare());

  actions.append(btnPrint, btnCopy, btnProtocol, btnShare);

  if (showIcs) {
    const btnIcs = doc.createElement("button");
    btnIcs.type = "button";
    btnIcs.id = "btn-report-ics";
    btnIcs.className = "btn btn-sm";
    btnIcs.textContent = "Calendário (.ics)";
    btnIcs.addEventListener("click", () => onExportIcs());
    actions.appendChild(btnIcs);
  }

  const opts = doc.createElement("div");
  opts.className = "report-toolbar-opts";

  const qrLabel = doc.createElement("label");
  qrLabel.className = "report-qr-toggle";
  const chkQr = doc.createElement("input");
  chkQr.type = "checkbox";
  chkQr.id = "chk-print-qr";
  chkQr.checked = Boolean(includeQrOnPrint);
  chkQr.addEventListener("change", () => {
    onTogglePrintQr(Boolean(chkQr.checked));
  });
  const qrText = doc.createElement("span");
  qrText.textContent = "Incluir QR Code ao imprimir";
  qrLabel.append(chkQr, qrText);
  opts.appendChild(qrLabel);

  bar.append(actions, opts);
  resultEl.prepend(bar);
  return bar;
}

export function populatePrintDossier({
  headerEl,
  footerEl,
  title = "",
  category = "",
  competencia = "",
  paramsLines = [],
  shareUrl = "",
  includeQr = true,
  legalNotice = "",
  generatedAtLabel = "",
}) {
  if (headerEl) {
    const doc = headerEl.ownerDocument;
    const brandRow = doc.createElement("div");
    brandRow.className = "print-brand-row";

    const brandTitle = doc.createElement("strong");
    brandTitle.textContent = "estudante-br · Dossiê Estudantil (Sem Cadastro)";
    const brandCategory = doc.createElement("span");
    brandCategory.textContent = cleanText(category) || "Simulador Cívico Offline";
    brandRow.append(brandTitle, brandCategory);

    const h2 = doc.createElement("h2");
    h2.className = "print-dossier-title";
    h2.textContent = cleanText(title) || "Resultado de Simulação";

    const meta = doc.createElement("p");
    meta.className = "print-dossier-meta";
    const metaParts = [];
    if (competencia) metaParts.push(`Tabela normativa: ${cleanText(competencia)}`);
    if (generatedAtLabel) metaParts.push(`Emitido localmente em ${cleanText(generatedAtLabel)}`);
    metaParts.push("100% no seu aparelho: sem CPF, NIS, matrícula ou envio a servidores");
    meta.textContent = metaParts.join(" · ");

    const nodes = [brandRow, h2, meta];

    const items = Array.isArray(paramsLines) ? paramsLines.slice(0, 24) : [];
    if (items.length > 0) {
      const grid = doc.createElement("div");
      grid.className = "print-params-grid";
      for (const item of items) {
        if (!item || !item.label) continue;
        const cell = doc.createElement("div");
        cell.className = "print-param-item";
        const lbl = doc.createElement("span");
        lbl.className = "print-param-label";
        lbl.textContent = cleanText(item.label);
        const val = doc.createElement("strong");
        val.className = "print-param-value";
        val.textContent = cleanText(item.value);
        cell.append(lbl, val);
        grid.appendChild(cell);
      }
      if (grid.children.length > 0) nodes.push(grid);
    }

    headerEl.replaceChildren(...nodes);
  }

  if (footerEl) {
    const doc = footerEl.ownerDocument;
    const nodes = [];

    const noteWrap = doc.createElement("div");
    noteWrap.className = "print-footer-notes";

    const legalP = doc.createElement("p");
    legalP.textContent =
      cleanText(legalNotice) ||
      "Ferramenta cívica informativa sem fins lucrativos. Não substitui edital oficial, comissão de matrícula ou orientação jurídica.";
    const privacyP = doc.createElement("p");
    privacyP.textContent =
      "Garantia de privacidade: nenhum CPF, NIS, matrícula ou dado pessoal é incluído neste dossiê ou no QR Code.";
    noteWrap.append(legalP, privacyP);
    nodes.push(noteWrap);

    if (includeQr && shareUrl) {
      const qrBox = doc.createElement("div");
      qrBox.className = "print-qr-block";
      try {
        const svg = createQrSvgElement(doc, shareUrl, {
          size: 110,
          label: "QR Code offline com configuração sem dados pessoais no estudante-br",
        });
        const caption = doc.createElement("div");
        caption.className = "print-qr-caption";
        const capTitle = doc.createElement("strong");
        capTitle.textContent = "Reabrir esta configuração";
        const capDesc = doc.createElement("span");
        capDesc.textContent =
          "Escaneie para carregar os mesmos filtros offline (salvos no próprio link, sem envio a servidores).";
        caption.append(capTitle, capDesc);
        qrBox.append(svg, caption);
      } catch {
        const fallback = doc.createElement("p");
        fallback.className = "print-qr-fallback";
        fallback.textContent =
          "Configuração longa demais para caber em QR Code único; copie o link diretamente na tela.";
        qrBox.appendChild(fallback);
      }
      nodes.push(qrBox);
    }

    footerEl.replaceChildren(...nodes);
  }
}

export function renderShareQrInto(containerEl, shareUrl, { size = 160 } = {}) {
  if (!containerEl) return { ok: false, error: "Contêiner de QR indisponível." };
  const ok = coreRenderShareQrInto(containerEl, shareUrl, {
    size,
    label: "QR Code sem dados pessoais do estudante-br",
  });
  if (ok) {
    return { ok: true, error: null };
  }
  const msg =
    containerEl.textContent ||
    "Configuração longa demais para QR Code único; utilize a cópia do link.";
  containerEl.replaceChildren();
  return { ok: false, error: msg };
}

function escapeIcsText(text) {
  return String(text || "")
    .replace(/\\/g, "\\\\")
    .replace(/;/g, "\\;")
    .replace(/,/g, "\\,")
    .replace(/\r?\n/g, "\\n");
}

function addOneDayIso(isoDate) {
  const [y, m, d] = isoDate.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d + 1));
  return dt.toISOString().slice(0, 10);
}

export function buildEstudanteCalendarIcs({ year = 2027 } = {}) {
  const y = Number(year) || 2027;
  const events = [
    {
      uid: `enem-resultado-${y}@estudante-br`,
      date: `${y}-01-18`,
      summary: `Divulgação oficial do resultado do ENEM ${y - 1}`,
      description:
        "Resultado das notas do ENEM. No SISU 2027 (Edital MEC/SESu nº 98/2026), o sistema considera automaticamente a melhor média ponderada elegível entre 2024, 2025 e 2026 (exceto treineiro ou redação zero).",
    },
    {
      uid: `sisu-inscricoes-${y}@estudante-br`,
      date: `${y}-01-19`,
      endDate: `${y}-01-23`,
      summary: `Inscrições SISU ${y} (19 a 23/01 — até 23h59 BRT)`,
      description:
        "Edital MEC/SESu nº 98/2026: inscrição gratuita no Portal Acesso Único (acessounico.mec.gov.br/sisu) com conta Gov.br, até 2 opções de curso e reserva de vagas pela Lei de Cotas (Lei nº 14.723/2023).",
    },
    {
      uid: `sisu-chamada-regular-${y}@estudante-br`,
      date: `${y}-01-29`,
      summary: `Resultado da Chamada Regular SISU ${y}`,
      description:
        "Chamada única do SISU 2027 (Edital MEC/SESu nº 98/2026). Acompanhe o edital próprio da instituição selecionada para prazos, matrícula e comprovação documental.",
    },
    {
      uid: `sisu-lista-espera-${y}@estudante-br`,
      date: `${y}-01-29`,
      endDate: `${y}-02-02`,
      summary: `Lista de Espera SISU ${y} (29/01 a 02/02 — até 23h59 BRT)`,
      description:
        "Manifestação para apenas 1 opção no Portal Acesso Único, exclusiva para quem NÃO foi selecionado na chamada regular em nenhuma das duas opções (Edital MEC/SESu nº 98/2026).",
    },
    {
      uid: `prouni-fies-janela-${y}@estudante-br`,
      date: `${y}-02-02`,
      summary: `Janela prevista: ProUni / FIES ${y}.1 e Documentação de Matrícula`,
      description:
        `${y === 2027 ? "Aguarda edital de seleção 2027/1 (adesão IES: Editais MEC nº 88/2026 e nº 92/2026). " : ""}Prepare comprovantes de renda per capita, escola pública, heteroidentificação e CadÚnico conforme checklist da IES. 2ª via boleto FIES Caixa: sifesweb.caixa.gov.br.`,
    },
    ...(y === 2027
      ? [
          {
            uid: "enem-unicamp-inscricoes-2026@estudante-br",
            date: "2026-10-01",
            endDate: "2026-10-20",
            summary: "Enem-Unicamp 2027: Inscrições COMVEST (01 a 20/10/2026 · R$ 50,00)",
            description:
              "Modalidade exclusiva para políticas afirmativas (EP, PPI, PcD e Trans — sem ampla concorrência). Taxa de inscrição de R$ 50,00 e redação padronizada estatisticamente pela COMVEST (comvest.unicamp.br).",
          },
          {
            uid: "unesp-enem-inscricoes-2026@estudante-br",
            date: "2026-11-23",
            endDate: "2027-01-14",
            summary: "Unesp-Enem 2027: Inscrições VUNESP (23/11/2026 a 14/01/2027 · R$ 20,00)",
            description:
              "Aproveita automaticamente a maior nota final ponderada entre ENEM 2025 e 2026. Exige média simples sem pesos >= 400 pontos e sem nota zero em nenhuma prova. Taxa de inscrição de R$ 20,00 (vunesp.com.br).",
          },
          {
            uid: "enem-usp-inscricoes-2026@estudante-br",
            date: "2026-12-08",
            endDate: "2027-01-08",
            summary: "ENEM-USP 2027: Inscrições FUVEST (08/12/2026 a 08/01/2027 · R$ 50,00)",
            description:
              "Encerra antes da abertura do SISU 2027. Escolha de até 3 opções travada antes da divulgação das notas INEP; concorrência em AC primeiro e vínculo com a FUVEST tradicional. Taxa de R$ 50,00 (fuvest.br).",
          },
          {
            uid: "pe-de-meia-9a-2026@estudante-br",
            date: "2026-12-21",
            endDate: "2026-12-28",
            summary: "Pé-de-Meia: 9ª parcela Frequência (21 a 28/12/2026)",
            description:
              "Portaria MEC nº 169/2026: parcela mensal de R$ 200,00 escalonada por mês de nascimento (exige frequência mensal >= 80%).",
          },
          {
            uid: `pe-de-meia-10a-${y}@estudante-br`,
            date: `${y}-01-25`,
            endDate: `${y}-02-01`,
            summary: `Pé-de-Meia: 10ª parcela Frequência (25/01 a 01/02/${y})`,
            description:
              "Portaria MEC nº 169/2026: 10ª parcela mensal de incentivo-frequência (R$ 200,00), escalonada por mês de nascimento no Caixa Tem.",
          },
          {
            uid: `pe-de-meia-conclusao-${y}@estudante-br`,
            date: `${y}-02-22`,
            endDate: `${y}-03-01`,
            summary: `Pé-de-Meia: Conclusão R$ 1.000 e ENEM R$ 200 (22/02 a 01/03/${y})`,
            description:
              "Portaria MEC nº 169/2026: depósito do Incentivo-Conclusão (R$ 1.000,00 por aprovação) e Incentivo-ENEM (R$ 200,00 para concluintes do 3º ano). O saque dos depósitos de conclusão fica liberado após finalizar o 3º ano do Ensino Médio.",
          },
        ]
      : []),
    {
      uid: `corte-etario-bimestre-${y}@estudante-br`,
      date: `${y}-03-31`,
      summary: `Marco legal 31/03 (Corte Etário Educação Básica) e Conferência de Frequência`,
      description:
        "Data de corte etário da Educação Básica (Res. CNE/CEB nº 2/2018) e conferência do limite de faltas (75% LDB / 80% Pé-de-Meia).",
    },
    {
      uid: `enem-encceja-insc-${y}@estudante-br`,
      date: `${y}-05-15`,
      summary: `Janela prevista: Isenção/Inscrições ENEM e Vestibulinhos Técnicos (${y})`,
      description:
        "Conferir editais do ENEM, ENCCEJA, ETEC e Institutos Federais (Cotas Lei 14.723/2023 e Partiu IF).",
    },
    {
      uid: `encceja-preparo-${y}@estudante-br`,
      date: `${y}-08-15`,
      summary: `Janela prevista: ENCCEJA / Certificação EJA (${y})`,
      description:
        "Conferir cartão de confirmação, metas mínimas (100 pts objetivas + 5,0 redação) e declarações parciais.",
    },
    {
      uid: `estagio-recesso-${y}@estudante-br`,
      date: `${y}-10-15`,
      summary: `Revisão Semestral de Estágio e Recesso Remunerado (Lei 11.788)`,
      description:
        "Conferir entrega do relatório semestral (máx. 6 meses) e programação do recesso remunerado proporcional.",
    },
  ];

  const dtStamp = `${y}0101T090000Z`;
  const lines = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//estudante-br//Agenda Estudantil Sem Dados Pessoais//PT",
    "CALSCALE:GREGORIAN",
    "METHOD:PUBLISH",
    `X-WR-CALNAME:estudante-br Agenda Estudantil ${y}`,
  ];

  for (const ev of events) {
    const startCompact = ev.date.replace(/-/g, "");
    const endCompact = addOneDayIso(ev.endDate || ev.date).replace(/-/g, "");
    lines.push("BEGIN:VEVENT");
    lines.push(`UID:${ev.uid}`);
    lines.push(`DTSTAMP:${dtStamp}`);
    lines.push(`DTSTART;VALUE=DATE:${startCompact}`);
    lines.push(`DTEND;VALUE=DATE:${endCompact}`);
    lines.push(`SUMMARY:${escapeIcsText(ev.summary)}`);
    lines.push(`DESCRIPTION:${escapeIcsText(ev.description)}`);
    lines.push("BEGIN:VALARM");
    lines.push("ACTION:DISPLAY");
    lines.push(`DESCRIPTION:${escapeIcsText(ev.summary)}`);
    lines.push("TRIGGER:-P3D");
    lines.push("END:VALARM");
    lines.push("END:VEVENT");
  }

  lines.push("END:VCALENDAR");
  return `${lines.join("\r\n")}\r\n`;
}

export function triggerIcsDownload(filename, icsContent) {
  return coreTriggerIcsDownload(filename, icsContent);
}

const COMPANION_MAP = {
  sisu: {
    internal: [
      { slug: "enem-proprio", label: "ENEM fora do SISU (USP, Unicamp, Unesp)", desc: "Confira prazos próprios, taxas e pesos fora do Portal Acesso Único." },
      { slug: "cotas", label: "Conferir Cotas Lei 14.723", desc: "Valide cascata (1º AC) e documentos da cota." },
      { slug: "fies", label: "Plano B: FIES / ProUni", desc: "Simule FIES Social ou combinação ProUni 50%." },
    ],
    external: [
      {
        site: "direitos-br",
        url: "https://vstiago.github.io/direitos-br/pe-de-meia-licenciaturas/",
        label: "Pé-de-Meia Licenciaturas & Isenção ENEM no direitos-br ↗",
        desc: "Simule benefícios educacionais, CadÚnico e transição renda familiar.",
      },
    ],
  },
  "enem-proprio": {
    internal: [
      { slug: "sisu", label: "Simular no SISU Multi-ENEM", desc: "Compare com 124 IES públicas no Portal Acesso Único." },
      { slug: "cotas", label: "Conferir Lei de Cotas 14.723", desc: "Veja regras federais de escola pública, renda, PPI e PcD." },
      { slug: "prouni", label: "Plano B: ProUni (100% / 50%)", desc: "Verifique bolsas em IES privadas com a nota do ENEM." },
      { slug: "tri-cronograma", label: "Estimador TRI & Cronograma .ics", desc: "Projete faixas de nota por acertos e monte sua rotina." },
    ],
    external: [
      {
        site: "direitos-br",
        url: "https://vstiago.github.io/direitos-br/pe-de-meia-licenciaturas/",
        label: "Pé-de-Meia Licenciaturas & Isenção ENEM no direitos-br ↗",
        desc: "Simule benefícios educacionais, CadÚnico e isenção de taxas.",
      },
    ],
  },
  cotas: {
    internal: [
      { slug: "sisu", label: "Simular no SISU Multi-ENEM", desc: "Aplique sua modalidade de cota direto nos cursos." },
      { slug: "bolsas", label: "Conferir Prioridade PNAES / PBP", desc: "Renda <= 1 SM e PPI/Q/PcD têm prioridade na assistência." },
    ],
    external: [
      {
        site: "direitos-br",
        url: "https://vstiago.github.io/direitos-br/bolsa-familia/",
        label: "CadÚnico & Bolsa Família no direitos-br ↗",
        desc: "Confira enquadramento socioeconômico e BPC da composição familiar.",
      },
    ],
  },
  fies: {
    internal: [
      { slug: "sisu", label: "Comparar com notas de corte SISU", desc: "Veja vagas públicas com bônus ou cotas antes de financiar." },
      { slug: "estagio", label: "Simular Estágio Remunerado", desc: "Planeje bolsa-auxílio durante a graduação." },
    ],
    external: [
      {
        site: "direitos-br",
        url: "https://vstiago.github.io/direitos-br/prouni-fies/",
        label: "Conferir CadÚnico (FIES Social) no direitos-br ↗",
        desc: "Verifique regras de inclusão e manutenção no CadÚnico.",
      },
    ],
  },
  bolsas: {
    internal: [
      { slug: "cotas", label: "Enquadramento Lei de Cotas", desc: "Cheque renda per capita e documentos para ingresso." },
      { slug: "estagio", label: "Regras do Estágio Remunerado", desc: "Veja limites de carga horária e acúmulo com bolsas." },
    ],
    external: [
      {
        site: "direitos-br",
        url: "https://vstiago.github.io/direitos-br/bolsa-familia/",
        label: "Impacto no Bolsa Família / BPC no direitos-br ↗",
        desc: "Simule a Regra de Proteção e soma de rendas no núcleo familiar.",
      },
    ],
  },
  tecnico: {
    internal: [
      { slug: "catalogo-tecnico", label: "Buscar Cursos Técnicos Públicos", desc: "Pesquise IFs, ETECs e CNCT 5ª ed. na sua UF." },
      { slug: "aprendiz", label: "Simular Jovem Aprendiz", desc: "Combine formação técnica com contrato de aprendizagem." },
    ],
    external: [
      {
        site: "direitos-br",
        url: "https://vstiago.github.io/direitos-br/bolsa-familia/",
        label: "Pé-de-Meia EM / CadÚnico no direitos-br ↗",
        desc: "Consulte elegibilidade ao Pé-de-Meia para ensino médio integrado.",
      },
      {
        site: "campo-br",
        url: "https://vstiago.github.io/campo-br/",
        label: "Escolas do Campo & Agropecuária no campo-br ↗",
        desc: "Calculadoras agronômicas e rurais offline (ZARC, calagem, semeadura e crédito).",
      },
    ],
  },
  "catalogo-tecnico": {
    internal: [
      { slug: "tecnico", label: "Simular Cotas IF, Partiu IF & ETEC", desc: "Verifique sua modalidade e pontuação acrescida." },
      { slug: "frequencia", label: "Validar Novo Ensino Médio Técnico", desc: "Confira carga horária CNCT (Lei 14.945/2024)." },
    ],
    external: [
      {
        site: "mei-br",
        url: "https://vstiago.github.io/mei-br/cnae-mei/",
        label: "Atuação autônoma / MEI técnico no mei-br ↗",
        desc: "Consulte CNAEs permitidos e obrigações ao prestar serviços após formar.",
      },
      {
        site: "campo-br",
        url: "https://vstiago.github.io/campo-br/",
        label: "Técnico em Agropecuária / Recursos Naturais (campo-br) ↗",
        desc: "Explore ferramentas práticas de ZARC, manejo, balança e extensão rural.",
      },
    ],
  },
  eja: {
    internal: [
      { slug: "catalogo-tecnico", label: "Explorar Cursos Técnicos / PROEJA", desc: "Busque vagas públicas de técnico integrado à EJA." },
      { slug: "sisu", label: "Simular SISU com nota ENEM", desc: "Se já concluiu pelo ENCCEJA/ENEM, teste opções no SISU." },
    ],
    external: [
      {
        site: "direitos-br",
        url: "https://vstiago.github.io/direitos-br/bolsa-familia/",
        label: "Pé-de-Meia EJA & CadÚnico no direitos-br ↗",
        desc: "Veja critérios etários e de renda para incentivos federais na EJA.",
      },
    ],
  },
  frequencia: {
    internal: [
      { slug: "basica", label: "Corte Etário, Vaga & AEE", desc: "Verifique direito à vaga e adaptações de inclusão." },
      { slug: "catalogo-tecnico", label: "Cursos Técnicos / Itinerário", desc: "Consulte cargas horárias mínimas do CNCT." },
    ],
    external: [
      {
        site: "direitos-br",
        url: "https://vstiago.github.io/direitos-br/bolsa-familia/",
        label: "Benefício Pé-de-Meia & Bolsa Família no direitos-br ↗",
        desc: "Acompanhe exigências de condicionalidade escolar nos programas sociais.",
      },
    ],
  },
  basica: {
    internal: [
      { slug: "escolas", label: "Buscar Escolas com AEE / IDEB na UF", desc: "Localize escolas da rede com sala de AEE e acessibilidade." },
      { slug: "material-escolar", label: "Auditar Material & Escola Privada", desc: "Bloqueie itens proibidos (Lei 12.886) e taxas abusivas." },
    ],
    external: [
      {
        site: "direitos-br",
        url: "https://vstiago.github.io/direitos-br/bolsa-familia/",
        label: "BPC/LOAS & Auxílio-Inclusão no direitos-br ↗",
        desc: "Simule direitos socioeconômicos para estudantes PcD / TEA.",
      },
    ],
  },
  escolas: {
    internal: [
      { slug: "basica", label: "Conferir Corte 31/03, Vaga & AEE", desc: "Cheque regras de ingresso obrigatório e inclusão." },
      { slug: "material-escolar", label: "Auditar Lista de Material", desc: "Verifique itens proibidos pela Lei 12.886/2013." },
    ],
    external: [
      {
        site: "direitos-br",
        url: "https://vstiago.github.io/direitos-br/passe-livre-pcd/",
        label: "Passe Livre & Programas Escolares no direitos-br ↗",
        desc: "Confira benefícios federais ligados à frequência escolar.",
      },
      {
        site: "atlas-risco-br",
        url: "https://vstiago.github.io/atlas-risco-br/",
        label: "Risco Climático & Escolas Expostas (atlas-risco-br) ↗",
        desc: "Consulte alertas de chuva, enchente e exposição escolar no município.",
      },
    ],
  },
  "material-escolar": {
    internal: [
      { slug: "basica", label: "Direito à Vaga, AEE & Lei 15.100", desc: "Consulte regras de matrícula sem taxa extra." },
      { slug: "escolas", label: "Buscar Escolas por UF", desc: "Compare infraestrutura de bibliotecas, quadras e AEE." },
    ],
    external: [
      {
        site: "direitos-br",
        url: "https://vstiago.github.io/direitos-br/cdc/",
        label: "Direitos do Consumidor (CDC) no direitos-br ↗",
        desc: "Ferramentas de cobrança indevida e proteção consumerista.",
      },
    ],
  },
  estagio: {
    internal: [
      { slug: "aprendiz", label: "Comparar com Jovem Aprendiz", desc: "Veja FGTS 2%, 13º e vínculo CLT especial." },
      { slug: "bolsas", label: "Conferir Acúmulo com Bolsas PNAES", desc: "Veja se o estágio acumula com PIBIC, PBP ou PAE." },
    ],
    external: [
      {
        site: "direitos-br",
        url: "https://vstiago.github.io/direitos-br/salario-liquido/",
        label: "Simulador CLT / Salário Líquido no direitos-br ↗",
        desc: "Se há vínculo CLT disfarçado, compare férias, 13º, FGTS e INSS.",
      },
      {
        site: "mei-br",
        url: "https://vstiago.github.io/mei-br/conflitos-mei/",
        label: "Estágio × MEI (" + "pejotização" + ") no mei-br ↗",
        desc: "Entenda riscos de pejotização e tributação para serviços técnicos.",
      },
    ],
  },
  aprendiz: {
    internal: [
      { slug: "estagio", label: "Comparar com Lei do Estágio", desc: "Veja diferenças de jornada, férias e 13º salário." },
      { slug: "tecnico", label: "Acesso ao Ensino Técnico (IF / ETEC)", desc: "Combine formação profissional com aprendizagem." },
    ],
    external: [
      {
        site: "direitos-br",
        url: "https://vstiago.github.io/direitos-br/bolsa-familia/",
        label: "Salário CLT, BPC & Bolsa Família no direitos-br ↗",
        desc: "Simule a isenção da renda de aprendiz no BPC (LOAS art. 20 § 9º).",
      },
      {
        site: "mei-br",
        url: "https://vstiago.github.io/mei-br/funcionario-mei/",
        label: "MEI com 1 funcionário (3% INSS + 8% FGTS) no mei-br ↗",
        desc: "Referência para empresas/MEIs contratando jovem aprendiz.",
      },
    ],
  },
  "meia-entrada": {
    internal: [
      { slug: "cotas", label: "Checar CadÚnico & Renda Per Capita", desc: "O mesmo critério de renda abre portas para cotas e ID Jovem." },
      { slug: "bolsas", label: "Auxílio-Transporte PNAES", desc: "Consulte apoios extras de permanência estudantil." },
    ],
    external: [
      {
        site: "direitos-br",
        url: "https://vstiago.github.io/direitos-br/prioridades-meia-entrada/",
        label: "ID Jovem, ANTT & Prioridades no direitos-br ↗",
        desc: "Confira gratuidade interestadual de ônibus e tarifas sociais.",
      },
    ],
  },
  redacao: {
    internal: [
      { slug: "sisu", label: "Testar impacto no Simulador SISU", desc: "Aplique sua meta de redação nos pesos reais de cada IES e curso." },
      { slug: "estudo", label: "Revisar Linguagens & C5 no Estudo Offline", desc: "Pratique coesão e proposta de intervenção no modo offline." },
    ],
    external: [
      {
        site: "direitos-br",
        url: "https://vstiago.github.io/direitos-br/bolsa-familia/",
        label: "Isenção ENEM & CadÚnico no direitos-br ↗",
        desc: "Confira regras de isenção da taxa do ENEM e ENCCEJA.",
      },
    ],
  },
  estudo: {
    internal: [
      { slug: "redacao", label: "Auditar Redação ENEM (Grade INEP)", desc: "Cheque Nota Zero, 5 elementos de C5 e ganho ponderado." },
      { slug: "sisu", label: "Simular notas no SISU Multi-ENEM", desc: "Compare evoluções de simulados com cortes históricos." },
    ],
    external: [
      {
        site: "direitos-br",
        url: "https://vstiago.github.io/direitos-br/bolsa-familia/",
        label: "Pé-de-Meia & Programas Educacionais no direitos-br ↗",
        desc: "Consulte regras financeiras de permanência no Ensino Médio e EJA.",
      },
    ],
  },
  "creche-transporte": {
    internal: [
      { slug: "basica", label: "Corte Etário 31/03, Vaga & AEE", desc: "Verifique regras de matrícula obrigatória e inclusão escolar." },
      { slug: "escolas", label: "Buscar Escolas & Creches na UF", desc: "Localize unidades públicas próximas com dados do Censo Escolar." },
    ],
    external: [
      {
        site: "campo-br",
        url: "https://vstiago.github.io/campo-br/compras-publicas/",
        label: "PNAE 45% — Agricultura Familiar na Merenda (campo-br) ↗",
        desc: "Conheça a cota de 45% (Lei 15.226/2025) sob a ótica do produtor rural fornecedor.",
      },
      {
        site: "saude-br",
        url: "https://vstiago.github.io/saude-br/vacinas/",
        label: "Calendário Vacinal PNI 2026 (saude-br) ↗",
        desc: "Confira a caderneta de vacinação infantil exigida na matrícula em creche.",
      },
      {
        site: "direitos-br",
        url: "https://vstiago.github.io/direitos-br/bolsa-familia/",
        label: "Bolsa Família & Primeira Infância (direitos-br) ↗",
        desc: "Simule o adicional de R$ 173 para crianças de 0 a 6 anos no CadÚnico.",
      },
    ],
  },
};

export function getCompanionLinks(slug) {
  return COMPANION_MAP[slug] || {
    internal: [{ slug: "sisu", label: "Simular SISU Multi-ENEM", desc: "Explore vagas em universidades federais." }],
    external: [
      {
        site: "direitos-br",
        url: "https://vstiago.github.io/direitos-br/",
        label: "direitos-br (Benefícios, CLT & CadÚnico) ↗",
        desc: "Simuladores cívicos de benefícios sociais e trabalho.",
      },
      {
        site: "mei-br",
        url: "https://vstiago.github.io/mei-br/",
        label: "mei-br (MEI & Microempresa) ↗",
        desc: "Calculadoras de CNAE, DAS, notas fiscais e transição PJ.",
      },
    ],
  };
}
