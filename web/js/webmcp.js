/**
 * Adaptador WebMCP Zero-PII (`navigator.modelContext`) expondo as 22 ferramentas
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
import { simularFiesFinanceiro } from "./fies.js";
import {
  avaliarFrequenciaMultiRegra,
  conferirCargaNovoEnsinoMedio,
  verificarAfastamentoLegal,
} from "./frequencia.js";
import { auditarListaMaterial, verificarEscolaPrivada } from "./material-escolar.js";
import { consultarMeiaEntradaEPasseLivre } from "./meia-entrada.js";
import { detectPII } from "./money.js";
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
        "Simula SISU Multi-ENEM (2024/2025/2026), pesos por curso, cortes, qualidade e-MEC/INEP e docs por IES (Zero-PII).",
      inputSchema: {
        type: "object",
        properties: {
          edicoes_enem: { type: "array" },
          curso_busca: { type: "string" },
          uf: { type: "string" },
          competencia: { type: "string" },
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
        "Classifica elegibilidade nas 9 modalidades da Nova Lei de Cotas (Lei nº 14.723/2023), ordem em cascata e checklist documental.",
      inputSchema: { type: "object", properties: { renda_familiar_bruta_mensal: {}, pessoas_familia: { type: "integer" } } },
      run: (inp) => {
        const pd = getParamsData();
        return classificarCotasSisu(inp, resolveParams(pd, inp.competencia), pd.cotas_checklists);
      },
    },
    {
      name: "simular_fies_financeiro",
      description:
        "Simula enquadramento no FIES Social ou Regular, tetos semestrais (Res. CG-Fies nº 63/2025), ProUni 50%+FIES e teto de 13%.",
      inputSchema: { type: "object", properties: { mensalidade_integral: {}, renda_familiar_bruta_mensal: {} } },
      run: (inp) => {
        const pd = getParamsData();
        return simularFiesFinanceiro(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "verificar_pnaes_e_acumulo_bolsas",
      description:
        "Verifica prioridade PNAES (Lei nº 14.914/2024), Bolsa Permanência (PBP), acúmulo de bolsas (PIBIC/PIBID/Pé-de-Meia) e CadÚnico.",
      inputSchema: { type: "object", properties: { renda_familiar_bruta_mensal: {}, bolsas_e_vinculos: { type: "array" } } },
      run: (inp) => {
        const pd = getParamsData();
        return verificarPnaesEAcumuloBolsas(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "calcular_direitos_estagio",
      description:
        "Calcula jornada máxima, recesso remunerado proporcional e detector de 8 sinais de fraude trabalhista na Lei do Estágio (11.788/2008).",
      inputSchema: { type: "object", properties: { horas_dia: {}, horas_semana: {}, meses_contrato: { type: "integer" } } },
      run: (inp) => {
        const pd = getParamsData();
        return calcularDireitosEstagio(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "calcular_direitos_aprendiz",
      description:
        "Calcula salário-hora mínimo, FGTS 2%, férias escolares e impacto da renda de Jovem Aprendiz no BPC e Bolsa Família.",
      inputSchema: { type: "object", properties: { idade: { type: "integer" }, horas_dia: {}, horas_semana: {} } },
      run: (inp) => {
        const pd = getParamsData();
        return calcularDireitosAprendiz(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "consultar_meia_entrada_e_passe_livre",
      description:
        "Verifica direito à CIE/DNE (presencial/EaD), ID Jovem (CadÚnico) e guia estadual/municipal de Passe Livre Estudantil.",
      inputSchema: { type: "object", properties: { nivel_ensino: { type: "string" }, uf: { type: "string" } } },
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
        "Classifica elegibilidade às cotas da Lei nº 14.723/2023 para cursos técnicos em Institutos Federais, CEFETs e CPII.",
      inputSchema: { type: "object", properties: { fundamental_publico_integral: { type: "boolean" } } },
      run: (inp) => {
        const pd = getParamsData();
        return classificarCotasTecnico(inp, resolveParams(pd, inp.competencia), pd.cotas_checklists);
      },
    },
    {
      name: "verificar_partiu_if",
      description:
        "Verifica elegibilidade e prioridade ao Programa Partiu IF (9º ano em escola pública + vulnerabilidade/cotas).",
      inputSchema: { type: "object", properties: { matriculado_9_ano_publica: { type: "boolean" } } },
      run: (inp) => {
        const pd = getParamsData();
        return verificarPartiuIf(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "calcular_vestibulinho_etec",
      description:
        "Calcula nota final com Pontuação Acrescida da ETEC-SP (+3% afro, +10% escola pública, +13% acumulado) e guia estadual técnico.",
      inputSchema: { type: "object", properties: { acertos: {}, total_questoes: {} } },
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
        "Verifica certificação ou declaração parcial no ENCCEJA e retorno do ENEM (Portarias INEP nº 7 e nº 15/2026).",
      inputSchema: { type: "object", properties: { exame: { type: "string" }, idade_data_primeira_prova: { type: "integer" } } },
      run: (inp) => {
        const pd = getParamsData();
        return avaliarCertificacaoEja(inp, resolveParams(pd, inp.competencia), pd.certificadoras_enem);
      },
    },
    {
      name: "orientar_rotas_eja",
      description:
        "Orienta rotas oficiais de conclusão na EJA, PROEJA, ENCCEJA e Certificação ENEM conforme idade e escolaridade.",
      inputSchema: { type: "object", properties: { idade: { type: "integer" }, escolaridade_atual: { type: "string" } } },
      run: (inp) => {
        const pd = getParamsData();
        return orientarRotasEja(inp, resolveParams(pd, inp.competencia), pd.certificadoras_enem);
      },
    },
    {
      name: "avaliar_frequencia_multi_regra",
      description:
        "Compara simultaneamente os pisos de frequência escolar (60% EJA, 75% LDB/Partiu IF, 80% Pé-de-Meia) e alerta retenção.",
      inputSchema: { type: "object", properties: { etapa: { type: "string" }, total_previsto: {}, faltas_acumuladas: {} } },
      run: (inp) => {
        const pd = getParamsData();
        return avaliarFrequenciaMultiRegra(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "verificar_afastamento_legal",
      description:
        "Consulta afastamentos escolares amparados (gestação Lei 6.202, saúde DL 1.044, luto/casamento e guarda religiosa Lei 13.796).",
      inputSchema: { type: "object", properties: { motivo: { type: "string" } } },
      run: (inp) => {
        const pd = getParamsData();
        return verificarAfastamentoLegal(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "conferir_carga_novo_ensino_medio",
      description:
        "Valida cargas mínimas de Formação Geral Básica (2.400h/2.100h) e itinerários do Novo Ensino Médio (Lei nº 14.945/2024).",
      inputSchema: { type: "object", properties: { modalidade: { type: "string" }, horas_fgb_ofertadas: {} } },
      run: (inp) => {
        const pd = getParamsData();
        return conferirCargaNovoEnsinoMedio(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "calcular_corte_etario_e_vaga",
      description:
        "Calcula etapa escolar pelo corte etário de 31/03 sem PII e analisa direito a vaga obrigatória (STF Tema 548) e transporte.",
      inputSchema: { type: "object", properties: { ano_nascimento: { type: "integer" }, aniversario_ate_31_marco: { type: "boolean" } } },
      run: (inp) => {
        const pd = getParamsData();
        return calcularCorteEtarioEVaga(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "verificar_inclusao_aee",
      description:
        "Audita direitos de Educação Inclusiva, AEE e profissional de apoio escolar na rede pública e privada (LBI / STF ADI 5357).",
      inputSchema: { type: "object", properties: { tipo_escola: { type: "string" }, publico_alvo_aee: { type: "string" } } },
      run: (inp) => {
        const pd = getParamsData();
        return verificarInclusaoAee(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "verificar_lei_15100_dispositivos",
      description:
        "Verifica regras e exceções da Lei dos Celulares nas Escolas (Lei nº 15.100/2025: saúde, acessibilidade, pedagógico e perigo).",
      inputSchema: { type: "object", properties: { momento_escolar: { type: "string" } } },
      run: (inp) => {
        const pd = getParamsData();
        return verificarLei15100Dispositivos(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "auditar_lista_material",
      description:
        "Audita itens de lista de material escolar identificando exigências proibidas de uso coletivo, higiene ou marca (Lei 12.886/2013).",
      inputSchema: { type: "object", properties: { itens_texto: { type: "string" }, etapa: { type: "string" } } },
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
        "Verifica direitos em escolas privadas (reajuste anual com planilha 45 dias, devolução pré-aula, inadimplência) pela Lei nº 9.870/1999.",
      inputSchema: { type: "object", properties: { situacao: { type: "string" } } },
      run: (inp) => {
        const pd = getParamsData();
        return verificarEscolaPrivada(inp, resolveParams(pd, inp.competencia));
      },
    },
    {
      name: "consultar_catalogo_tecnico",
      description:
        "Consulta offline cursos técnicos públicos (Rede Federal, ETEC, estaduais/municipais) enriquecidos com CNCT 5ª ed. e demanda.",
      inputSchema: { type: "object", properties: { uf: { type: "string" }, curso_busca: { type: "string" }, rede: { type: "string" } } },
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
        "Busca escolas de educação básica por UF no shard estadual (Censo Escolar + IDEB), com filtros de AEE, acessibilidade e apoio psicossocial.",
      inputSchema: { type: "object", required: ["uf"], properties: { uf: { type: "string" }, termo_busca: { type: "string" } } },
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
