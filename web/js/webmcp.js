/**
 * Adaptador WebMCP Zero-PII (`navigator.modelContext`) expondo as 24 ferramentas
 * read-only determinísticas do estudante-br diretamente no navegador.
 */

import { calcularDireitosAprendiz } from "./aprendiz.js";
import {
  calcularCorteEtarioEVaga,
  verificarInclusaoAee,
  verificarLei15100Dispositivos,
} from "./basica.js";
import { verificarPnaesEAcumuloBolsas } from "./bolsas.js";
import { classificarCotasSisu } from "./cotas.js";
import { avaliarCertificacaoEja, orientarRotasEja } from "./eja.js";
import { buscarEscolasBasica } from "./escolas.js";
import { calcularDireitosEstagio } from "./estagio.js";
import { calcularRevisaoSm2 } from "./estudo-sm2.js";
import { simularFiesFinanceiro } from "./fies.js";
import {
  avaliarFrequenciaMultiRegra,
  conferirCargaNovoEnsinoMedio,
  verificarAfastamentoLegal,
} from "./frequencia.js";
import { auditarListaMaterial, verificarEscolaPrivada } from "./material-escolar.js";
import { consultarMeiaEntradaEPasseLivre } from "./meia-entrada.js";
import { detectPII } from "./money.js";
import { avaliarRubricaRedacaoEnem } from "./redacao.js";
import { simularSisuMultiEnem } from "./sisu-simulador.js";
import { consultarCatalogoTecnico } from "./tecnico-catalogo.js";
import {
  calcularVestibulinhoEtec,
  classificarCotasTecnico,
  verificarPartiuIf,
} from "./tecnico.js";

const WEBMCP_PII_KEY_RE =
  /^(cpf|nis|pis|pasep|nit|cnpj|nome|name|full_name|primeiro_nome|sobrenome|nome_aluno|nome_completo|nome_estudante|nome_mae|nome_pai|mae|pai|endereco|address|logradouro|rg|telefone|celular|phone|email|cep|data_nascimento|birth_date|codigo_familiar|numero_cadunico|numero_cie|numero_dne|inscricao_enem|numero_enem|numero_inscricao_enem|id_jovem_codigo|laudo_numero|cid|cid10|cid11|ctps|titulo_eleitor|titulo_eleitoral|matricula|numero_matricula|ra|registro_academico|chave_pix|pix|conta_bancaria|numero_conta|agencia|contrato_fies|numero_contrato|numero_tce|numero_protocolo|senha|token)$/i;

export function containsPiiInInput(value, seen = new Set()) {
  if (value === null || value === undefined) return null;
  if (typeof value === "string") {
    const hits = detectPII(value);
    if (hits.length > 0) {
      return `Possível dado pessoal (${hits.join(", ")}) detectado pela política Zero-PII.`;
    }
    return null;
  }
  if (typeof value !== "object") return null;
  if (seen.has(value)) return null;
  seen.add(value);
  if (Array.isArray(value)) {
    for (const item of value) {
      const hit = containsPiiInInput(item, seen);
      if (hit) return hit;
    }
    return null;
  }
  for (const [k, v] of Object.entries(value)) {
    if (WEBMCP_PII_KEY_RE.test(String(k)) && v !== null && v !== undefined && String(v).trim() !== "") {
      return `Campo identificador '${k}' não é permitido pela política Zero-PII.`;
    }
    const hit = containsPiiInInput(v, seen);
    if (hit) return hit;
  }
  return null;
}

function resolveParams(paramsData, competencia) {
  const defaultComp = paramsData?.default_competencia || "2026-12";
  const key = competencia && paramsData?.parametros?.[competencia] ? competencia : defaultComp;
  const params = paramsData?.parametros?.[key];
  if (!params) {
    throw new Error("Tabela normativa TOML não carregada.");
  }
  return params;
}

const READ_ONLY_ANNOTATIONS = Object.freeze({
  readOnlyHint: true,
  destructiveHint: false,
  idempotentHint: true,
  openWorldHint: false,
});

function wrapToolExecute(fn) {
  return async (input = {}, ctx = {}) => {
    if (ctx?.signal?.aborted) {
      return { ok: false, error: "Execução cancelada." };
    }
    const safeInput = input && typeof input === "object" ? input : {};
    const payload =
      safeInput.entrada && typeof safeInput.entrada === "object" ? safeInput.entrada : safeInput;
    const piiReason = containsPiiInInput(safeInput);
    if (piiReason) {
      return {
        ok: false,
        error: `Política Zero-PII: ${piiReason} Remova dados pessoais e informe apenas números/critérios anônimos.`,
      };
    }
    try {
      const resultado = await fn(payload);
      return { ok: true, resultado };
    } catch (err) {
      return {
        ok: false,
        error: err instanceof Error ? err.message : String(err),
      };
    }
  };
}

export function buildWebMcpTools(runtime) {
  const getParamsData = () => {
    if (!runtime?.paramsData) {
      throw new Error("Parâmetros normativos ainda estão carregando.");
    }
    return runtime.paramsData;
  };

  const specs = [
    {
      name: "simular_sisu_multi_enem",
      description:
        "Simula melhor média ponderada por oferta entre ENEM 2024, 2025 e 2026 no SISU, pesos, notas mínimas, cortes históricos, selo Pé-de-Meia Licenciaturas e conceitos e-MEC/INEP. Use para ranquear cursos superiores; não use para Ensino Técnico (use consultar_catalogo_tecnico).",
      inputSchema: {
        type: "object",
        required: ["edicoes_enem"],
        properties: {
          edicoes_enem: { type: "array", description: "Até 3 edições ({ano, linguagens, humanas, natureza, matematica, redacao, treineiro?})." },
          curso_busca: { type: "string", description: "Nome parcial do curso sem necessidade de acentos." },
          uf: { type: "string", description: "Sigla da UF do campus (ex.: SP, MG, BA)." },
          ies_busca: { type: "string", description: "Sigla ou nome da instituição." },
          modalidade_codigo: { type: "string", enum: ["AC", "LI_EP", "LI_PCD", "LI_Q", "LI_PPI", "LB_EP", "LB_PCD", "LB_Q", "LB_PPI"] },
          competencia: { type: "string", enum: ["2026-12", "2027-01"] },
        },
      },
      run: async (inp) => {
        const pd = getParamsData();
        const catalog = runtime.ensureSisuCatalog
          ? await runtime.ensureSisuCatalog()
          : runtime.catalogData;
        if (!catalog) throw new Error("Catálogo SISU ainda não disponível.");
        return simularSisuMultiEnem(
          inp,
          catalog,
          resolveParams(pd, inp.competencia),
          pd.cotas_checklists,
        );
      },
    },
    {
      name: "classificar_cotas_sisu",
      description:
        "Classifica elegibilidade nas 9 modalidades da Nova Lei de Cotas (Lei nº 14.723/2023) para Ensino Superior, teto de 1 SM per capita, cascata (1º AC) e checklist de matrícula. Não use para Técnico Federal (use classificar_cotas_tecnico).",
      inputSchema: {
        type: "object",
        required: ["escola_publica_integral", "renda_familiar_bruta_mensal", "pessoas_familia"],
        properties: {
          escola_publica_integral: { type: "boolean", description: "Todo o Ensino Médio cursado em escola pública." },
          renda_familiar_bruta_mensal: { type: "number", description: "Soma dos rendimentos brutos mensais da família (R$)." },
          pessoas_familia: { type: "integer", description: "Total de moradores mantidos pela renda familiar." },
          autodeclarado_ppi: { type: "string", enum: ["nenhum", "preto", "pardo", "indigena"] },
          quilombola: { type: "boolean" },
          pcd: { type: "boolean" },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return classificarCotasSisu(inp, resolveParams(pd, inp.competencia), pd.cotas_checklists);
      },
    },
    {
      name: "simular_fies_financeiro",
      description:
        "Simula FIES Social (<= 0,5 SM + CadÚnico) ou Regular (<= 3 SM), tetos semestrais do Compromisso FIES (Res. 63/2025), combo ProUni 50% + FIES 50% e parcela pós-formatura travada em 13% da renda.",
      inputSchema: {
        type: "object",
        required: ["mensalidade_integral", "renda_familiar_bruta_mensal", "pessoas_familia"],
        properties: {
          mensalidade_integral: { type: "number", description: "Mensalidade cheia do curso em R$." },
          renda_familiar_bruta_mensal: { type: "number", description: "Renda bruta mensal total da família (R$)." },
          pessoas_familia: { type: "integer", description: "Total de pessoas na família." },
          cadunico_ativo: { type: "boolean", description: "Inscrição ativa no CadÚnico (para FIES Social)." },
          medicina: { type: "boolean" },
          prouni_parcial_50: { type: "boolean" },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return simularFiesFinanceiro(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "verificar_pnaes_e_acumulo_bolsas",
      description:
        "Avalia prioridade no PNAES/PAE (Lei 14.914/2024), Bolsa Permanência (PBP), compatibilidade par a par entre PIBIC, PIBID, Pé-de-Meia Licenciaturas, CAPES, estágio/CLT e impacto no CadÚnico/Bolsa Família.",
      inputSchema: {
        type: "object",
        required: ["renda_familiar_bruta_mensal", "pessoas_familia"],
        properties: {
          renda_familiar_bruta_mensal: { type: "number", description: "Renda bruta familiar mensal em R$." },
          pessoas_familia: { type: "integer" },
          bolsas_e_vinculos: { type: "array", description: "Ex.: pibic, pibid, pbp, pe_de_meia_licenciaturas, capes_pos, estagio, clt_geral." },
          familia_recebe_bolsa_familia: { type: "boolean" },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return verificarPnaesEAcumuloBolsas(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "calcular_direitos_estagio",
      description:
        "Calcula jornada máxima de estágio (4h/6h/8h), redução de 50% em provas, recesso remunerado proporcional (30 dias/ano) e 8 sinais de fraude trabalhista pela Lei 11.788/2008. Não use para Jovem Aprendiz.",
      inputSchema: {
        type: "object",
        required: ["modalidade", "horas_dia", "horas_semana", "meses_contrato"],
        properties: {
          modalidade: { type: "string", enum: ["obrigatorio", "nao_obrigatorio"] },
          horas_dia: { type: "number" },
          horas_semana: { type: "number" },
          meses_contrato: { type: "integer" },
          bolsa_mensal: { type: "number" },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return calcularDireitosEstagio(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "calcular_direitos_aprendiz",
      description:
        "Calcula salário-hora mínimo nacional, FGTS de 2%, férias escolares e impacto distinto da renda de Jovem Aprendiz (CLT arts. 428–433) no BPC/LOAS (acúmulo 2 anos) e Bolsa Família.",
      inputSchema: {
        type: "object",
        required: ["idade", "horas_dia", "horas_semana"],
        properties: {
          idade: { type: "integer", description: "Idade do aprendiz (14 a 24 anos, ou ilimitado para PcD)." },
          horas_dia: { type: "number", description: "Até 6h/dia ou até 8h/dia com Fundamental completo e teoria." },
          horas_semana: { type: "number" },
          familia_recebe_bpc: { type: "boolean" },
          familia_recebe_bolsa_familia: { type: "boolean" },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return calcularDireitosAprendiz(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "consultar_meia_entrada_e_passe_livre",
      description:
        "Verifica direito à Meia-Entrada (CIE/DNE presencial ou EaD, Lei 12.933/2013), elegibilidade à ID Jovem (15–29 anos, CadÚnico <= 2 SM) e guia estadual/municipal de Passe Livre.",
      inputSchema: {
        type: "object",
        required: ["nivel_ensino", "idade"],
        properties: {
          nivel_ensino: { type: "string", enum: ["infantil", "fundamental", "medio", "tecnico", "graduacao", "pos_graduacao", "curso_livre_ou_idiomas", "pre_vestibular_isolado", "nao_estudante"] },
          modalidade_ensino: { type: "string", enum: ["presencial", "ead", "nao_aplicavel"] },
          idade: { type: "integer" },
          uf: { type: "string", description: "Sigla UF para guia de Passe Livre local." },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return consultarMeiaEntradaEPasseLivre(
          inp,
          resolveParams(pd, inp.competencia),
          pd.passe_livre_guia,
        );
      },
    },
    {
      name: "classificar_cotas_tecnico",
      description:
        "Classifica elegibilidade às cotas da Lei nº 14.723/2023 (art. 4º) para cursos técnicos em Institutos Federais, CEFETs e CPII com base no Ensino Fundamental público. Não use para SISU graduação.",
      inputSchema: {
        type: "object",
        required: ["fundamental_publico_integral", "renda_familiar_bruta_mensal", "pessoas_familia"],
        properties: {
          fundamental_publico_integral: { type: "boolean" },
          renda_familiar_bruta_mensal: { type: "number" },
          pessoas_familia: { type: "integer" },
          autodeclarado_ppi: { type: "string", enum: ["nenhum", "preto", "pardo", "indigena"] },
          pcd: { type: "boolean" },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return classificarCotasTecnico(inp, resolveParams(pd, inp.competencia), pd.cotas_checklists);
      },
    },
    {
      name: "verificar_partiu_if",
      description:
        "Verifica elegibilidade e prioridade ao cursinho preparatório Partiu IF (Portaria MEC 1.169/2024) e bolsa mensal de R$ 200 para alunos do 9º ano público.",
      inputSchema: {
        type: "object",
        required: ["matriculado_9_ano_publica", "renda_familiar_bruta_mensal", "pessoas_familia"],
        properties: {
          matriculado_9_ano_publica: { type: "boolean" },
          renda_familiar_bruta_mensal: { type: "number" },
          pessoas_familia: { type: "integer" },
          possui_cadunico_atualizado: { type: "boolean" },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return verificarPartiuIf(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "calcular_vestibulinho_etec",
      description:
        "Calcula nota final com Pontuação Acrescida da ETEC-SP (+3% afro, +10% escola pública, fator máx. 1,13), reserva PcD estadual (Lei SP 18.167/2025) e resumo de redes técnicas por UF.",
      inputSchema: {
        type: "object",
        required: ["acertos"],
        properties: {
          acertos: { type: "integer", description: "Número de questões acertadas (ex.: 0 a 50)." },
          total_questoes: { type: "integer", description: "Padrão Vestibulinho ETEC: 50." },
          afrodescendente: { type: "boolean" },
          escolaridade_publica_fundamental_6_ao_9: { type: "boolean" },
          uf_referencia: { type: "string" },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return calcularVestibulinhoEtec(
          inp,
          resolveParams(pd, inp.competencia),
          pd.vestibulinhos_guia,
        );
      },
    },
    {
      name: "avaliar_certificacao_eja",
      description:
        "Avalia certificado completo ou Declaração Parcial no ENCCEJA e retorno da Certificação pelo ENEM (Portarias INEP nº 7 e nº 15/2026), com regra Linguagens+Redação e alertas estaduais.",
      inputSchema: {
        type: "object",
        required: ["exame", "idade_data_primeira_prova"],
        properties: {
          exame: { type: "string", enum: ["encceja_fundamental", "encceja_medio", "enem_medio"] },
          idade_data_primeira_prova: { type: "integer" },
          nota_linguagens: { type: "number" },
          nota_humanas: { type: "number" },
          nota_natureza: { type: "number" },
          nota_matematica: { type: "number" },
          nota_redacao: { type: "number" },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return avaliarCertificacaoEja(inp, resolveParams(pd, inp.competencia), pd.certificadoras_enem);
      },
    },
    {
      name: "orientar_rotas_eja",
      description:
        "Recomenda trilhas oficiais na EJA, PROEJA técnico, ENCCEJA, Certificação ENEM e Pé-de-Meia EJA segundo idade e última etapa escolar concluída.",
      inputSchema: {
        type: "object",
        required: ["idade", "escolaridade_atual"],
        properties: {
          idade: { type: "integer" },
          escolaridade_atual: { type: "string", enum: ["fundamental_incompleto", "fundamental_completo", "medio_incompleto", "medio_completo"] },
          deseja_curso_tecnico: { type: "boolean" },
          cadunico_ativo: { type: "boolean" },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return orientarRotasEja(inp, resolveParams(pd, inp.competencia), pd.certificadoras_enem);
      },
    },
    {
      name: "avaliar_frequencia_multi_regra",
      description:
        "Compara simultaneamente pisos de frequência escolar: 60% (pré-escola), 75% (LDB / Bolsa Família 6-17 / Partiu IF) e 80% (Pé-de-Meia, alertando zona crítica de 75%–79,9%).",
      inputSchema: {
        type: "object",
        required: ["total_previsto"],
        properties: {
          etapa: { type: "string", enum: ["pre_escola", "fundamental", "medio", "eja_medio", "tecnico_integrado"] },
          unidade: { type: "string", enum: ["aulas", "dias", "horas"] },
          total_previsto: { type: "number", description: "Total de aulas, dias letivos ou horas no período." },
          faltas_acumuladas: { type: "number" },
          faltas_amparadas_lei: { type: "number" },
          recebe_pe_de_meia: { type: "boolean" },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return avaliarFrequenciaMultiRegra(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "verificar_afastamento_legal",
      description:
        "Consulta regime de exercícios domiciliares e justificativas legais na escola (saúde DL 1.044/69, gestação Lei 6.202/75 e guarda religiosa Lei 13.796/2019). Nunca envie CID.",
      inputSchema: {
        type: "object",
        required: ["motivo"],
        properties: {
          motivo: { type: "string", enum: ["saude_exercicios_domiciliares", "gestante", "guarda_religiosa"] },
          mes_gestacao: { type: "integer" },
          possui_atestado_ou_declaracao: { type: "boolean" },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return verificarAfastamentoLegal(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "conferir_carga_novo_ensino_medio",
      description:
        "Audita cargas mínimas de Formação Geral Básica (2.400h regular; 2.100h ou 1.800h no técnico conforme CNCT) e itinerários do Novo Ensino Médio (Lei nº 14.945/2024, >= 3.000h totais).",
      inputSchema: {
        type: "object",
        required: ["horas_fgb_ofertadas", "horas_itinerario_ou_tecnico_ofertadas"],
        properties: {
          modalidade: { type: "string", enum: ["regular", "tecnico_integrado"] },
          horas_fgb_ofertadas: { type: "integer" },
          horas_itinerario_ou_tecnico_ofertadas: { type: "integer" },
          curso_tecnico_cnct_horas: { type: "integer" },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return conferirCargaNovoEnsinoMedio(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "calcular_corte_etario_e_vaga",
      description:
        "Calcula etapa escolar pelo corte etário de 31/03 (Res. CNE/CEB 2/2018) em modo Zero-PII (apenas ano de nascimento + se completa até 31/03) e orienta direito a vaga pública (STF Tema 548).",
      inputSchema: {
        type: "object",
        required: ["ano_nascimento", "aniversario_ate_31_marco"],
        properties: {
          ano_nascimento: { type: "integer", description: "Somente o ano (nunca informe data completa)." },
          aniversario_ate_31_marco: { type: "boolean" },
          ano_letivo_alvo: { type: "integer" },
          vaga_negada_ou_fila_espera: { type: "boolean" },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return calcularCorteEtarioEVaga(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "verificar_inclusao_aee",
      description:
        "Audita direitos de Educação Inclusiva, AEE e profissional de apoio na rede pública e privada (LBI nº 13.146/2015 e STF ADI 5357: sem exigência prévia de laudo nem cobrança de taxa extra).",
      inputSchema: {
        type: "object",
        properties: {
          tipo_escola: { type: "string", enum: ["publica", "privada"] },
          publico_alvo_aee: { type: "string", enum: ["deficiencia", "tea", "altas_habilidades", "em_investigacao"] },
          escola_recusou_vaga: { type: "boolean" },
          escola_cobrou_taxa_extra: { type: "boolean" },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return verificarInclusaoAee(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "verificar_lei_15100_dispositivos",
      description:
        "Verifica regras e exceções da Lei dos Celulares nas Escolas (Lei nº 15.100/2025): sala de aula vs. recreio, autorização pedagógica, acessibilidade/inclusão, condição de saúde e emergência.",
      inputSchema: {
        type: "object",
        properties: {
          momento_escolar: { type: "string", enum: ["sala_de_aula", "recreio_intervalo", "entrada_saida", "atividade_pedagogica_autorizada"] },
          autorizacao_docente_pedagogica: { type: "boolean" },
          uso_acessibilidade_ou_inclusao: { type: "boolean" },
          uso_condicao_saude: { type: "boolean" },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return verificarLei15100Dispositivos(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "auditar_lista_material",
      description:
        "Audita lista de material escolar identificando exigências proibidas de uso coletivo, higiene da escola ou marca exclusiva (Lei 12.886/2013 e CDC). Rejeita PII colado no texto.",
      inputSchema: {
        type: "object",
        properties: {
          itens_texto: { type: "string", description: "Lista anônima (1 item por linha, sem nomes/telefones/e-mails)." },
          itens: { type: "array", description: "Alternativa em lista de strings." },
          etapa: { type: "string", enum: ["creche", "pre_escola", "fundamental", "medio"] },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return auditarListaMaterial(
          inp,
          resolveParams(pd, inp.competencia),
          pd.material_escolar_regras,
        );
      },
    },
    {
      name: "verificar_escola_privada",
      description:
        "Verifica direitos contratuais em escolas privadas pela Lei nº 9.870/1999: proibição de reter documentos ou punir aluno inadimplente, planilha de reajuste 45 dias e multa pré-aulas.",
      inputSchema: {
        type: "object",
        required: ["situacao"],
        properties: {
          situacao: { type: "string", enum: ["retencao_documentos", "sancao_pedagogica_inadimplencia", "reajuste_anuidade", "desistencia_antes_aulas", "rematricula_inadimplente"] },
          dias_antecedencia_planilha: { type: "integer" },
          percentual_retencao_exigido: { type: "number" },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return verificarEscolaPrivada(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "consultar_catalogo_tecnico",
      description:
        "Consulta offline cursos técnicos públicos (Rede Federal/IFs, ETEC-SP, estaduais/municipais) com carga CNCT 5ª ed., conselho e demanda. Não use para escolas de Ensino Fundamental/Médio (use buscar_escolas_educacao_basica).",
      inputSchema: {
        type: "object",
        properties: {
          uf: { type: "string", description: "Sigla UF opcional." },
          municipio_busca: { type: "string" },
          curso_busca: { type: "string", description: "Nome parcial do curso técnico ou eixo CNCT." },
          rede: { type: "string", enum: ["todas", "federal", "etec", "estadual", "municipal"] },
          modalidade: { type: "string", enum: ["todas", "integrado", "concomitante", "subsequente", "proeja", "normal"] },
        },
      },
      run: async (inp) => {
        const cat = runtime.ensureTecnicoCatalog
          ? await runtime.ensureTecnicoCatalog()
          : runtime.tecnicoCatalogData;
        if (!cat) throw new Error("Catálogo Técnico ainda não disponível.");
        return consultarCatalogoTecnico(inp, cat);
      },
    },
    {
      name: "buscar_escolas_educacao_basica",
      description:
        "Busca escolas públicas e privadas de Educação Básica por UF no shard estadual verificado via SHA-256 (Censo Escolar + IDEB observado), com filtros de AEE, acessibilidade, internet e equipe psicossocial (Lei 13.935/2019).",
      inputSchema: {
        type: "object",
        required: ["uf"],
        properties: {
          uf: { type: "string", description: "Sigla UF obrigatória com 2 letras (ex.: DF, SP, BA)." },
          municipio_busca: { type: "string" },
          termo_busca: { type: "string" },
          rede: { type: "string", enum: ["todas", "federal", "estadual", "municipal", "privada"] },
          etapa: { type: "string", enum: ["todas", "creche", "pre_escola", "fund_ai", "fund_af", "medio", "eja", "profissional", "especial", "noturno", "integral"] },
          apenas_aee: { type: "boolean" },
          apenas_com_ideb: { type: "boolean" },
          ordenar_por: { type: "string", enum: ["relevancia", "ideb_em", "ideb_af", "ideb_ai", "matriculas", "nome"] },
        },
      },
      run: async (inp) => {
        const uf = String(inp?.uf || "").trim().toUpperCase();
        if (!/^[A-Z]{2}$/.test(uf)) {
          throw new Error("Informe uma sigla de UF válida com 2 letras (ex.: DF, SP, MG).");
        }
        const loaded = runtime.ensureEscolasUf
          ? await runtime.ensureEscolasUf(uf)
          : runtime.escolasByUf?.[uf];
        if (!loaded || !loaded.shardData) {
          throw new Error(`Shard estadual de escolas para ${uf} indisponível.`);
        }
        return buscarEscolasBasica(inp, loaded.shardData, loaded.entry, {
          origem: loaded.origem || "webmcp",
        });
      },
    },
    {
      name: "avaliar_rubrica_redacao_enem",
      description:
        "Autoavalia Redação do ENEM sem IA (Grade Específica INEP: Nota Zero <= 7 linhas/fuga, 5 competências 0–1000, C5 por 5 elementos), calcula impacto na média ponderada do SISU, gera rubrica BYO-AI Zero-PII e roda linter estrutural em RAM.",
      inputSchema: {
        type: "object",
        properties: {
          folha_em_branco: { type: "boolean" },
          linhas_escritas: { type: "integer" },
          fuga_total_tema: { type: "boolean" },
          tipo_nao_dissertativo: { type: "boolean" },
          copia_integral_motivadores: { type: "boolean" },
          identificacao_ou_sinal_proibido: { type: "boolean" },
          desrespeito_ou_improperios_folha: { type: "boolean" },
          c1_norma_culta: { type: "integer", enum: [0, 40, 80, 120, 160, 200] },
          c2_compreensao_repertorio: { type: "integer", enum: [0, 40, 80, 120, 160, 200] },
          c3_projeto_argumentacao: { type: "integer", enum: [0, 40, 80, 120, 160, 200] },
          c4_coesao_operadores: { type: "integer", enum: [0, 40, 80, 120, 160, 200] },
          c5_agente: { type: "boolean" },
          c5_acao: { type: "boolean" },
          c5_meio_modo: { type: "boolean" },
          c5_efeito_finalidade: { type: "boolean" },
          c5_detalhamento: { type: "boolean" },
          peso_linguagens: { type: "number" },
          peso_humanas: { type: "number" },
          peso_natureza: { type: "number" },
          peso_matematica: { type: "number" },
          peso_redacao: { type: "number" },
          nota_redacao_meta: { type: "integer" },
          texto_rascunho: { type: "string", description: "Analisado apenas em RAM, nunca persistido." },
        },
      },
      run: (inp) => avaliarRubricaRedacaoEnem(inp),
    },
    {
      name: "calcular_revisao_sm2",
      description:
        "Agenda próxima revisão espaçada SuperMemo SM-2 (intervalo em dias e Ease Factor >= 1.30) e indica encaminhamento ao Caderno de Erros local quando qualidade < 3.",
      inputSchema: {
        type: "object",
        required: ["qualidade"],
        properties: {
          qualidade: { type: "integer", minimum: 0, maximum: 5 },
          repeticoes_anteriores: { type: "integer", minimum: 0 },
          intervalo_anterior_dias: { type: "integer", minimum: 0 },
          fator_facilidade_anterior: { type: "number", minimum: 1.3, maximum: 4.0 },
          data_revisao: { type: "string", description: "Data base YYYY-MM-DD." },
        },
      },
      run: (inp) => calcularRevisaoSm2(inp),
    },
  ];

  return specs.map((spec) => ({
    name: spec.name,
    description: spec.description,
    inputSchema: spec.inputSchema,
    annotations: READ_ONLY_ANNOTATIONS,
    execute: wrapToolExecute(spec.run),
  }));
}

export async function registerEstudanteWebMcp(runtime, navObj = null) {
  const nav = navObj || (typeof navigator !== "undefined" ? navigator : null);
  const mc = nav?.modelContext;
  if (!mc || typeof mc.registerTool !== "function") {
    return { supported: false, count: 0 };
  }
  const tools = buildWebMcpTools(runtime);
  let registered = 0;
  for (const tool of tools) {
    try {
      await mc.registerTool(tool);
      registered += 1;
    } catch {
      // Ignore unsupported/duplicate registration in experimental browsers.
    }
  }
  return { supported: true, count: registered };
}
