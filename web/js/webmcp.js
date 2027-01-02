// @ts-check
/**
 * Adaptador WebMCP Zero-PII (`navigator.modelContext`) expondo as 42 ferramentas
 * read-only determinísticas do estudante-br diretamente no navegador.
 */

import { containsPiiInInput as coreContainsPiiInInput } from "../vendor/ecobr/pii-guard.js";
import {
  DEFAULT_READONLY_ANNOTATIONS,
  getModelContext,
  registerWebMcpToolsBatchAsync,
  wrapSafeToolExecute,
} from "../vendor/ecobr/webmcp-core.js";
import { consultarAcessibilidadeProvas } from "./acessibilidade-provas.js";
import { calcularDireitosAprendiz } from "./aprendiz.js";
import {
  calcularCorteEtarioEVaga,
  verificarInclusaoAee,
  verificarLei15100Dispositivos,
} from "./basica.js";
import { verificarPnaesEAcumuloBolsas } from "./bolsas.js";
import { classificarCotasSisu } from "./cotas.js";
import { avaliarCrecheTransporteMerenda } from "./creche-transporte.js";
import { avaliarCertificacaoEja, orientarRotasEja } from "./eja.js";
import { buscarEscolasBasica } from "./escolas.js";
import { calcularDireitosEstagio } from "./estagio.js";
import { calcularRevisaoSm2 } from "./estudo-sm2.js";
import { gerarEValidarAbnt } from "./abnt.js";
import { calcularCrIraEJubilamento } from "./cr-ira.js";
import { avaliarExtensaoEAcc } from "./extensao-acc.js";
import { simularEnemForaSisu } from "./enem-proprio.js";
import { simularFiesFinanceiro } from "./fies.js";
import { auditarDireitosIesPrivada } from "./ies-privada.js";
import { consultarVagasOlimpicas } from "./olimpiadas.js";
import { avaliarPosGraduacaoBolsas, consultarCatalogoSucupira } from "./pos-graduacao.js";
import { simularProuniElegibilidade } from "./prouni.js";
import {
  consultarProuniOfertasComShard,
  loadProuniOfertasCatalog,
} from "./prouni-ofertas.js";
import { calcularVestibularSeriado } from "./seriados.js";
import { estimarTriECronograma } from "./tri-cronograma.js";
import {
  avaliarFrequenciaMultiRegra,
  conferirCargaNovoEnsinoMedio,
  verificarAfastamentoLegal,
} from "./frequencia.js";
import { auditarListaMaterial, verificarEscolaPrivada } from "./material-escolar.js";
import { consultarMeiaEntradaEPasseLivre } from "./meia-entrada.js";
import { detectPII } from "./money.js";
import {
  compararForcaRelativaMultiEnem,
  consultarPercentilEnem,
} from "./enem-percentis.js";
import {
  AVISO_LEGAL_REDACAO,
  FAIXAS_REDACAO_ORDEM,
  avaliarRubricaRedacaoEnem,
  compararGargalosRedacao,
  obterEstatisticasNotaZero,
} from "./redacao.js";
import { roundHalfUpDigits } from "./tri-3pl.js";
import {
  NOTA_ZERO_COPYRIGHT_AUTOPSIA,
  executarAutopsiaProva,
  listarCadernosDisponiveis,
} from "./tri-autopsia.js";
import {
  diagnosticarHabilidadesEnem,
  obterEstrategiaProva,
} from "./tri-habilidades.js";
import { simularSisuMultiEnem } from "./sisu-simulador.js";
import { consultarCatalogoTecnico } from "./tecnico-catalogo.js";
import {
  calcularVestibulinhoEtec,
  classificarCotasTecnico,
  verificarPartiuIf,
} from "./tecnico.js";

/** @typedef {import("../vendor/ecobr/pii-guard.js").PiiOptions} PiiOptions */
/** @typedef {import("../vendor/ecobr/webmcp-core.js").WebMcpToolDefinition} WebMcpToolDefinition */
/** @typedef {import("../vendor/ecobr/webmcp-core.js").WebMcpModelContext} WebMcpModelContext */

/**
 * @typedef {object} WebMcpToolSpec
 * @property {string} name
 * @property {string} description
 * @property {Record<string, any>} inputSchema
 * @property {(inp: Record<string, any>) => unknown} run
 * @property {PiiOptions} [piiOptions]
 */

/**
 * @param {unknown} value
 * @param {Set<object>} [seen]
 * @param {PiiOptions} [opts]
 * @returns {string | null}
 */
export function containsPiiInInput(value, seen = new Set(), opts = {}) {
  if (typeof value === "string") {
    const hits = detectPII(value);
    if (hits.length > 0) {
      return `Possível dado pessoal (${hits.join(", ")}) detectado pela política Zero-PII.`;
    }
  }
  return coreContainsPiiInInput(value, seen, opts);
}

/**
 * @param {Record<string, any> | null | undefined} paramsData
 * @param {string | null | undefined} competencia
 * @returns {import("./money.js").SalarioMinimoParams & Record<string, any>}
 */
function resolveParams(paramsData, competencia) {
  const defaultComp = paramsData?.default_competencia || "2026-12";
  const key = competencia && paramsData?.parametros?.[competencia] ? competencia : defaultComp;
  const params = paramsData?.parametros?.[key];
  if (!params) {
    throw new Error("Tabela normativa TOML não carregada.");
  }
  return params;
}

const READ_ONLY_ANNOTATIONS = DEFAULT_READONLY_ANNOTATIONS;
const DEFAULT_EXTRA_FORBIDDEN_KEYS = ["nu_inscricao", "nu_sequencial"];
/** @type {PiiOptions} */
const ENEM_STRICT_PII_OPTIONS = {
  extraForbiddenKeys: ["nu_inscricao", "nu_sequencial", "co_escola"],
  rejectEmptyForbiddenKeys: true,
};
const VALID_ENEM_ANOS_SET = new Set([2023, 2024, 2025]);
const NOTA_METODOLOGICA_TRI_3PL =
  "Estimativa empírica EAP 3PL sobre parâmetros públicos de referência (não oficial INEP); não substitui nem equivale à nota oficial emitida pelo INEP.";

/**
 * @param {unknown} val
 * @param {string} [label]
 * @returns {number}
 */
function requireStrictEnemAno(val, label = "ano") {
  if (typeof val !== "number" || !Number.isInteger(val) || !VALID_ENEM_ANOS_SET.has(val)) {
    throw new Error(`${label} inválido: esperado inteiro em [2023, 2024, 2025].`);
  }
  return val;
}

/**
 * @param {(input: Record<string, any>) => unknown} fn
 * @param {{ piiOptions?: PiiOptions, inputSchema?: Record<string, any> | null }} [opts]
 * @returns {(input: Record<string, unknown>, ...rest: unknown[]) => Promise<unknown>}
 */
function wrapToolExecute(fn, { piiOptions = {}, inputSchema = null } = {}) {
  const mergedExtra = [
    ...new Set([
      ...DEFAULT_EXTRA_FORBIDDEN_KEYS,
      ...(piiOptions?.extraForbiddenKeys ? Array.from(piiOptions.extraForbiddenKeys) : []),
    ]),
  ];
  /** @type {PiiOptions} */
  const mergedPiiOptions = {
    ...piiOptions,
    extraForbiddenKeys: mergedExtra,
  };
  const safeExec = wrapSafeToolExecute(
    async (input = {}) => {
      const safeInput = input && typeof input === "object" && !Array.isArray(input) ? input : {};
      const hasEnvelope =
        safeInput.entrada !== undefined &&
        safeInput.entrada !== null &&
        typeof safeInput.entrada === "object" &&
        !Array.isArray(safeInput.entrada);
      const payload = /** @type {Record<string, any>} */ (
        hasEnvelope ? safeInput.entrada : safeInput
      );
      return fn(payload);
    },
    { returnEnvelope: true, piiOptions: mergedPiiOptions, throwOnPii: false },
  );
  return async (input = {}, ...rest) => {
    const ctx = /** @type {{ signal?: AbortSignal } | undefined} */ (rest[0]);
    if (ctx?.signal?.aborted) {
      return { ok: false, error: "Execução cancelada." };
    }
    const piiReason = containsPiiInInput(input, new Set(), mergedPiiOptions);
    if (piiReason) {
      return {
        ok: false,
        error: `Política Zero-PII: ${piiReason} Remova dados pessoais e informe apenas números/critérios anônimos.`,
      };
    }
    if (inputSchema?.additionalProperties === false) {
      const safeInput = input && typeof input === "object" && !Array.isArray(input) ? input : {};
      const hasEnvelope =
        safeInput.entrada !== undefined &&
        safeInput.entrada !== null &&
        typeof safeInput.entrada === "object" &&
        !Array.isArray(safeInput.entrada);
      if (hasEnvelope) {
        for (const outerKey of Object.keys(safeInput)) {
          if (outerKey !== "entrada") {
            return {
              ok: false,
              error: `Campo não permitido ('${outerKey}') rejeitado pelo schema estrito (additionalProperties: false).`,
            };
          }
        }
      }
      const payload = /** @type {Record<string, unknown>} */ (
        hasEnvelope ? safeInput.entrada : safeInput
      );
      const allowed = new Set(Object.keys(inputSchema.properties || {}));
      for (const key of Object.keys(payload)) {
        if (!allowed.has(key)) {
          return {
            ok: false,
            error: `Campo não permitido ('${key}') rejeitado pelo schema estrito (additionalProperties: false).`,
          };
        }
      }
    }
    return safeExec(input, ctx);
  };
}

/**
 * @param {Record<string, any>} runtime
 * @returns {WebMcpToolDefinition[]}
 */
export function buildWebMcpTools(runtime) {
  const getParamsData = () => {
    if (!runtime?.paramsData) {
      throw new Error("Parâmetros normativos ainda estão carregando.");
    }
    return runtime.paramsData;
  };

  /** @type {WebMcpToolSpec[]} */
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
        "Busca escolas públicas e privadas de Educação Básica por UF no shard estadual verificado via SHA-256 (Censo Escolar + IDEB observado + ENEM 2024-2025 e Delta vs. Pares quando presente no shard, com enem_status e alertas LGPD/RED), filtros de AEE, acessibilidade, internet e equipe psicossocial (Lei 13.935/2019). Shards legados sem bloco enem seguem compatíveis.",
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
      piiOptions: { allowedKeys: ["texto_rascunho"] },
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
    {
      name: "simular_prouni_elegibilidade",
      description:
        "Verifica elegibilidade a bolsa integral (100% — até 1,5 SM) ou parcial (50% — até 3 SM) do ProUni (Leis 11.096/2005 e 14.350/2022, Decreto 12.917/2026), 6 faixas de prioridade escolar, cotas PPI/PcD em cascata e dispensa para professores.",
      inputSchema: {
        type: "object",
        additionalProperties: false,
        required: ["renda_familiar_bruta_mensal", "pessoas_familia", "nota_media_enem", "nota_redacao_enem"],
        properties: {
          renda_familiar_bruta_mensal: { type: "number", minimum: 0 },
          pessoas_familia: { type: "integer", minimum: 1, maximum: 50 },
          nota_media_enem: { type: "number", minimum: 0, maximum: 1000 },
          nota_redacao_enem: { type: "number", minimum: 0, maximum: 1000 },
          perfil_escolar: {
            type: "string",
            enum: [
              "escola_publica_integral",
              "publica_e_privada_integral",
              "publica_e_privada_parcial_ou_sem_bolsa",
              "bolsista_integral_privada",
              "bolsista_parcial_privada",
              "privada_sem_bolsa",
              "pcd",
              "professor_rede_publica",
            ],
          },
          possui_diploma_superior: { type: "boolean" },
          curso_licenciatura_ou_pedagogia: { type: "boolean" },
          ppi: { type: "boolean" },
          pcd: { type: "boolean" },
          uf: { type: "string", minLength: 2, maxLength: 2 },
          competencia: { type: "string", enum: ["2026-12", "2027-01"] },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return simularProuniElegibilidade(inp, resolveParams(pd, inp?.competencia));
      },
    },
    {
      name: "consultar_ofertas_prouni",
      description:
        "Consulta ofertas e notas de corte históricas multi-semestre do ProUni por UF (prouni-uf-v1, Zero-PII, piso legal 450.00, desempate oficial, qualidade e-MEC/Enamed e Pé-de-Meia Licenciaturas apenas presencial). Retorna awaiting_snapshot quando o catálogo oficial ainda aguarda publicação LAI.",
      inputSchema: {
        type: "object",
        additionalProperties: false,
        required: ["uf"],
        properties: {
          uf: {
            type: "string",
            enum: [
              "AC", "AL", "AP", "AM", "BA", "CE", "DF", "ES", "GO",
              "MA", "MT", "MS", "MG", "PA", "PB", "PR", "PE", "PI",
              "RJ", "RN", "RS", "RO", "RR", "SC", "SP", "SE", "TO",
            ],
          },
          edicoes_enem: {
            type: "array",
            maxItems: 2,
            items: {
              type: "object",
              additionalProperties: false,
              required: ["ano", "linguagens", "humanas", "natureza", "matematica", "redacao"],
              properties: {
                ano: { type: "integer", minimum: 2010, maximum: 2030 },
                linguagens: { type: "number", minimum: 0, maximum: 1000 },
                humanas: { type: "number", minimum: 0, maximum: 1000 },
                natureza: { type: "number", minimum: 0, maximum: 1000 },
                matematica: { type: "number", minimum: 0, maximum: 1000 },
                redacao: { type: "number", minimum: 0, maximum: 1000 },
                treineiro: { type: "boolean" },
              },
            },
          },
          nota_media_enem: { type: "number", minimum: 0, maximum: 1000 },
          nota_redacao_enem: { type: "number", minimum: 0, maximum: 1000 },
          perfil_escolar: {
            type: "string",
            enum: [
              "escola_publica_integral",
              "publica_e_privada_integral",
              "publica_e_privada_parcial_ou_sem_bolsa",
              "bolsista_integral_privada",
              "bolsista_parcial_privada",
              "privada_sem_bolsa",
              "pcd",
              "professor_rede_publica",
            ],
          },
          ppi: { type: "boolean" },
          pcd: { type: "boolean" },
          cota_aplicavel: { type: "string", enum: ["AC", "PPI", "PCD"] },
          curso_busca: { type: "string", maxLength: 120 },
          municipio_busca: { type: "string", maxLength: 120 },
          ies_busca: { type: "string", maxLength: 120 },
          tipo_bolsa: { type: "string", enum: ["todas", "integral_100", "parcial_50"] },
          modalidade_ensino: {
            type: "string",
            enum: ["todas", "Presencial", "Semipresencial", "EaD"],
          },
          turno: { type: "string", maxLength: 60 },
          ocultar_alerta_regularidade: { type: "boolean" },
          somente_com_corte: { type: "boolean" },
          limite: { type: "integer", minimum: 1, maximum: 200 },
          competencia: { type: "string", enum: ["2026-12", "2027-01"] },
        },
      },
      run: async (inp) => {
        const pd = getParamsData();
        const params = resolveParams(pd, inp?.competencia);
        const uf = String(inp?.uf ?? "").trim().toUpperCase();
        /** @type {Record<string, any> | null} */
        let manifest = null;
        try {
          const resp = await globalThis.fetch("./data/prouni-manifest.json");
          if (resp.ok) manifest = await resp.json();
        } catch {
          manifest = null;
        }
        if (!manifest || manifest.status === "awaiting_snapshot" || !manifest.ufs?.[uf]) {
          return consultarProuniOfertasComShard(inp, null, params, {
            status: "awaiting_snapshot",
          });
        }
        const entry = manifest.ufs[uf];
        const entryUf = String(entry?.uf ?? "").trim().toUpperCase();
        if (entryUf !== uf) {
          throw new Error(`UF divergente no manifesto ProUni: esperado '${uf}', obtido '${entryUf}'.`);
        }
        const safeFilename = entry?.filename;
        if (
          typeof safeFilename !== "string" ||
          !safeFilename ||
          safeFilename !== safeFilename.trim() ||
          safeFilename.includes("\0") ||
          safeFilename.includes("/") ||
          safeFilename.includes("\\") ||
          safeFilename === "." ||
          safeFilename.includes("..") ||
          /^[A-Za-z]:/.test(safeFilename)
        ) {
          throw new Error(`Nome de arquivo inseguro no manifesto ProUni: '${String(safeFilename)}'.`);
        }
        const shard = await loadProuniOfertasCatalog(uf, `./data/prouni/${safeFilename}`, {
          sha256: entry.sha256,
          sizeBytes: Number(entry.size_bytes),
        });
        return consultarProuniOfertasComShard(inp, shard, params, {
          catalogoOrigem: `webmcp:${safeFilename}`,
          catalogoSha256: entry.sha256,
          regimeCotasPorEdicao: manifest.regime_cotas_por_edicao || null,
        });
      },
    },
    {
      name: "calcular_vestibular_seriado",
      description:
        "Calcula escore ponderado acumulado e média mínima necessária nas etapas restantes de PAS-UnB, PISM-UFJF, SSA-UPE, Provão Paulista e PSC-UFAM.",
      inputSchema: {
        type: "object",
        required: ["programa", "nota_etapa_1"],
        properties: {
          programa: { type: "string", enum: ["pas_unb", "pism_ufjf", "ssa_upe", "provao_paulista", "psc_ufam"] },
          nota_etapa_1: { type: "number", minimum: 0 },
          nota_etapa_2: { type: "number", minimum: 0 },
          nota_etapa_3: { type: "number", minimum: 0 },
          nota_corte_alvo: { type: "number", minimum: 0 },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return calcularVestibularSeriado(inp, pd.seriados_regras);
      },
    },
    {
      name: "consultar_vagas_olimpicas",
      description:
        "Lista universidades públicas que reservam vagas para medalhistas de olimpíadas científicas (OBMEP, OBI, OBF, OBM, ONHB, OBA, OBQ, OBB) e calendário 2027.",
      inputSchema: {
        type: "object",
        required: ["olimpiada", "medalha"],
        properties: {
          olimpiada: { type: "string", enum: ["OBMEP", "OBF", "OBI", "OBM", "ONHB", "OBA", "OBQ", "OBB"] },
          medalha: { type: "string", enum: ["ouro", "prata", "bronze", "mencao_honrosa"] },
          uf: { type: "string", minLength: 2, maxLength: 2 },
          area: { type: "string", maxLength: 80 },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return consultarVagasOlimpicas(inp, pd.olimpiadas_vagas);
      },
    },
    {
      name: "calcular_cr_ira_e_jubilamento",
      description:
        "Converte índices entre 0–10, 0–100, menções UnB (SS–SR), conceitos A–F e GPA 4.0, estima média necessária nos próximos créditos e avalia risco de jubilamento.",
      inputSchema: {
        type: "object",
        required: ["cr_atual", "creditos_concluidos"],
        properties: {
          escala: { type: "string", enum: ["nota_10", "nota_100", "mencao_unb", "conceito_af"] },
          cr_atual: { type: "number", minimum: 0, maximum: 100 },
          creditos_concluidos: { type: "integer", minimum: 0 },
          creditos_restantes_proximos: { type: "integer", minimum: 0 },
          cr_meta: { type: "number", minimum: 0, maximum: 100 },
          semestres_cursados: { type: "integer", minimum: 0 },
          prazo_maximo_semestres: { type: "integer", minimum: 1 },
          trancamentos_usados: { type: "integer", minimum: 0 },
          limite_trancamentos: { type: "integer", minimum: 0 },
          mencao_ou_conceito_converter: { type: "string" },
        },
      },
      run: (inp) => calcularCrIraEJubilamento(inp),
    },
    {
      name: "avaliar_extensao_e_acc",
      description:
        "Verifica cumprimento do mínimo obrigatório de 10% de extensão (Res. CNE/CES nº 7/2018) e aplica tetos por categoria nas horas complementares (ACC) da graduação.",
      inputSchema: {
        type: "object",
        required: ["carga_horaria_total_curso"],
        properties: {
          carga_horaria_total_curso: { type: "number", minimum: 1 },
          horas_extensao_realizadas: { type: "number", minimum: 0 },
          meta_acc_horas: { type: "number", minimum: 0 },
          grupos_acc: { type: "array" },
        },
      },
      run: (inp) => avaliarExtensaoEAcc(inp),
    },
    {
      name: "auditar_direitos_ies_privada",
      description:
        "Audita retenção de documentos (Lei 9.870/1999), taxa de 1ª via de diploma (Port. MEC 1.095/2018), transferência ex officio (Lei 9.536/1997) e gera minuta Zero-PII.",
      inputSchema: {
        type: "object",
        required: ["situacao"],
        properties: {
          situacao: {
            type: "string",
            enum: [
              "retencao_documentos_inadimplencia",
              "taxa_emissao_diploma",
              "transferencia_ex_officio",
              "reajuste_mensalidade",
              "cancelamento_matricula",
            ],
          },
          servidor_publico_ou_militar: { type: "boolean" },
          ies_origem_tipo: { type: "string", enum: ["publica", "privada"] },
          ies_destino_tipo: { type: "string", enum: ["publica", "privada"] },
          valor_cobrado: { type: "number", minimum: 0 },
          percentual_retido: { type: "number", minimum: 0, maximum: 100 },
        },
      },
      run: (inp) => auditarDireitosIesPrivada(inp),
    },
    {
      name: "gerar_e_validar_abnt",
      description:
        "Gera referência bibliográfica ABNT NBR 6023:2018, valida citação conforme a atualização NBR 10520:2023 apenas em RAM e retorna checklist estrutural NBR 14724.",
      inputSchema: {
        type: "object",
        required: ["autoria", "titulo_obra", "ano_publicacao"],
        properties: {
          tipo_obra: { type: "string", enum: ["livro", "artigo", "legislacao", "tcc", "site"] },
          autoria: { type: "string" },
          titulo_obra: { type: "string" },
          subtitulo: { type: "string" },
          local_publicacao: { type: "string" },
          editora: { type: "string" },
          ano_publicacao: { type: "string" },
          url_acesso: { type: "string" },
          data_acesso: { type: "string" },
          citacao_texto: { type: "string" },
        },
      },
      run: (inp) => gerarEValidarAbnt(inp),
    },
    {
      name: "avaliar_pos_graduacao_bolsas",
      description:
        "Avalia acúmulo de bolsa com atividade remunerada (Portaria CAPES nº 133/2023), valores vigentes e prorrogação mínima de 180 dias (Lei nº 14.925/2024).",
      inputSchema: {
        type: "object",
        required: ["nivel", "orgao_fomento"],
        properties: {
          nivel: { type: "string", enum: ["ic", "mestrado", "doutorado", "pos_doc"] },
          orgao_fomento: { type: "string", enum: ["capes_ds", "capes_proex", "capes_prosup", "cnpq", "fap_estadual"] },
          atividade_remunerada: {
            type: "string",
            enum: ["nenhuma", "clt_ou_servidor", "autonomo_mei", "docencia_ou_pesquisa", "outra_bolsa_publica"],
          },
          anuencia_orientador_ppg: { type: "boolean" },
          maternidade_paternidade_adocao: { type: "boolean" },
          data_fim_bolsa_atual: { type: "string" },
          data_limite_defesa_atual: { type: "string" },
          competencia: { type: "string", enum: ["2026-12", "2027-01"] },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return avaliarPosGraduacaoBolsas(inp, resolveParams(pd, inp?.competencia));
      },
    },
    {
      name: "consultar_catalogo_sucupira",
      description:
        "Filtra PPGs de referência da Plataforma Sucupira/CAPES por UF, área de conhecimento, modalidade (acadêmico/profissional) e conceito CAPES (3 a 7).",
      inputSchema: {
        type: "object",
        properties: {
          uf: { type: "string" },
          area_busca: { type: "string" },
          termo_busca: { type: "string" },
          modalidade: {
            type: "string",
            enum: [
              "todas",
              "mestrado_academico",
              "mestrado_profissional",
              "doutorado_academico",
              "doutorado_profissional",
            ],
          },
          conceito_minimo: { type: "integer", minimum: 3, maximum: 7 },
        },
      },
      run: (inp) => {
        const pd = getParamsData();
        return consultarCatalogoSucupira(inp, pd.sucupira_ppgs);
      },
    },
    {
      name: "estimar_tri_e_cronograma",
      description:
        "Estima faixas históricas TRI (mínima, mediana e máxima) por acertos nas 4 áreas do ENEM, calcula média ponderada e gera cronograma semanal .ics com SM-2.",
      inputSchema: {
        type: "object",
        properties: {
          acertos_lc: { type: "integer", minimum: 0, maximum: 45 },
          acertos_ch: { type: "integer", minimum: 0, maximum: 45 },
          acertos_cn: { type: "integer", minimum: 0, maximum: 45 },
          acertos_mt: { type: "integer", minimum: 0, maximum: 45 },
          nota_redacao_estimada: { type: "number", minimum: 0, maximum: 1000 },
          peso_lc: { type: "number", minimum: 0.1, maximum: 10 },
          peso_ch: { type: "number", minimum: 0.1, maximum: 10 },
          peso_cn: { type: "number", minimum: 0.1, maximum: 10 },
          peso_mt: { type: "number", minimum: 0.1, maximum: 10 },
          peso_redacao: { type: "number", minimum: 0.1, maximum: 10 },
          horas_estudo_semana: { type: "number", minimum: 1, maximum: 70 },
          semanas_ate_prova: { type: "integer", minimum: 1, maximum: 104 },
        },
      },
      run: async (inp) => {
        const pd = getParamsData();
        let curvasDetail = runtime.enemTriCurvasData || null;
        if (!curvasDetail && runtime.ensureEnemTriCurvas) {
          try {
            curvasDetail = (await runtime.ensureEnemTriCurvas()) || null;
          } catch {
            curvasDetail = null;
          }
        }
        return estimarTriECronograma(inp, pd.tri_enem_faixas, curvasDetail);
      },
    },
    {
      name: "consultar_acessibilidade_provas",
      description:
        "Retorna recursos de atendimento especializado garantidos em ENEM, vestibulares e concursos (LBI, lactantes Lei 13.872, sabatistas Lei 13.796 e nome social).",
      inputSchema: {
        type: "object",
        properties: {
          exame: { type: "string", enum: ["enem", "vestibular_publico", "concurso_publico"] },
          condicoes: {
            type: "array",
            items: {
              type: "string",
              enum: [
                "baixa_visao_ou_cegueira",
                "surdez_ou_deficiencia_auditiva",
                "tdah_dislexia_ou_autismo",
                "deficiencia_fisica_mobilidade",
                "lactante",
                "sabatista",
                "nome_social",
                "gestante_ou_idoso",
              ],
            },
          },
          teve_pedido_indeferido: { type: "boolean" },
        },
      },
      run: (inp) => consultarAcessibilidadeProvas(inp),
    },
    {
      name: "avaliar_creche_transporte_merenda",
      description:
        "Avalia direito imediato a vaga em creche/pré-escola (STF Tema 548), transporte escolar gratuito (LDB/PNATE) e merenda adaptada (PNAE) com protocolo pronto.",
      inputSchema: {
        type: "object",
        properties: {
          idade_anos: { type: "integer", minimum: 0, maximum: 18 },
          zona_residencia: { type: "string", enum: ["urbana", "rural"] },
          distancia_escola_km: { type: "number", minimum: 0, maximum: 200 },
          negativa_ou_fila_creche: { type: "boolean" },
          necessidade_alimentar_especial: { type: "boolean" },
          rede_publica: { type: "boolean" },
        },
      },
      run: (inp) => avaliarCrecheTransporteMerenda(inp),
    },
    {
      name: "estimar_tri_3pl_enem",
      description:
        "Estima nota TRI via EAP 3PL (não oficial INEP, D=1.0) sobre cadernos oficiais do ENEM 2023-2025, coerência pedagógica, custo de incoerência e resumo agregado de distratores/pegadinhas (estritamente Zero-Copyright: zero enunciados ou alternativas textuais).",
      inputSchema: {
        type: "object",
        additionalProperties: false,
        required: ["ano", "area", "respostas"],
        properties: {
          ano: { type: "integer", enum: [2023, 2024, 2025] },
          area: { type: "string", enum: ["LC", "CH", "CN", "MT"] },
          co_prova: { type: "string", description: "Código INEP do caderno (opcional se 'cor' for informada)." },
          cor: { type: "string", description: "Cor do caderno (AZUL, AMARELA, BRANCA, ROSA)." },
          tp_lingua: { type: "string", enum: ["0", "1"], description: "Obrigatório para LC: '0' Inglês, '1' Espanhol." },
          respostas: { type: "string", description: "45 marcações A-E, '.' (branco) ou '*' (dupla)." },
        },
      },
      piiOptions: ENEM_STRICT_PII_OPTIONS,
      run: async (inp) => {
        const ano = requireStrictEnemAno(inp?.ano, "ano");
        const area = String(inp?.area || "").trim().toUpperCase();
        const respostas = inp?.respostas;
        let tpLingua = inp?.tp_lingua ?? null;
        if (typeof tpLingua === "string") {
          const low = tpLingua.trim().toLowerCase();
          if (low === "ingles" || low === "inglês" || low === "en") tpLingua = "0";
          else if (low === "espanhol" || low === "es") tpLingua = "1";
        }
        const itensData = runtime.ensureEnemItens
          ? await runtime.ensureEnemItens()
          : runtime.enemItensData;
        const cadernosData = runtime.ensureEnemCadernos
          ? await runtime.ensureEnemCadernos()
          : runtime.enemCadernosData;
        if (!itensData || !cadernosData) {
          throw new Error("Catálogos ENEM de itens/cadernos ainda não disponíveis.");
        }
        let curvasData = runtime.enemTriCurvasData || null;
        if (!curvasData && runtime.ensureEnemTriCurvas) {
          try {
            curvasData = (await runtime.ensureEnemTriCurvas()) || null;
          } catch {
            curvasData = null;
          }
        }
        let coProva = inp?.co_prova !== undefined && inp?.co_prova !== null ? String(inp.co_prova).trim() : "";
        if (!coProva) {
          const corAlvo = String(inp?.cor || "").trim().toUpperCase();
          if (!corAlvo) {
            throw new Error("Informe 'co_prova' ou 'cor' do caderno (ex.: cor='AZUL').");
          }
          const disponiveis = listarCadernosDisponiveis(ano, area, cadernosData);
          const exatos = disponiveis.filter((c) => c.cor === corAlvo);
          const regulares = exatos.filter((c) => !c.adaptada);
          const escolhido = regulares[0] || exatos[0];
          if (!escolhido) {
            const cores = [...new Set(disponiveis.map((c) => c.cor))].sort();
            throw new Error(
              `Cor de caderno '${corAlvo}' não encontrada em ENEM ${ano} (${area}). Cores disponíveis: ${cores.join(", ")}.`,
            );
          }
          coProva = escolhido.co_prova;
        }
        const aut = executarAutopsiaProva(ano, area, coProva, respostas, {
          tp_lingua: tpLingua,
          data: itensData,
          cadernos_data: cadernosData,
          curvas_data: curvasData,
        });
        const errosComDist = aut.erros.filter((e) => e.distrator_principal !== null).length;
        const custoTop5 = roundHalfUpDigits(
          aut.top5_erros.reduce((acc, e) => acc + e.delta_se_acertar, 0),
          2,
        );
        let perfil = "Padrão sem erros válidos para contraste de dificuldade.";
        if (aut.b_medio_acertos !== null && aut.b_medio_erros !== null) {
          const diff = roundHalfUpDigits(aut.b_medio_erros - aut.b_medio_acertos, 2);
          if (diff >= 0.35) perfil = "Padrão altamente coerente (acertos mais fáceis que erros).";
          else if (diff >= 0) perfil = "Padrão coerente com a dificuldade média dos itens.";
          else perfil = "Atenção à incoerência (errou itens mais fáceis que os acertados).";
        } else if (aut.acertos === 0) {
          perfil = "Nenhum acerto válido contabilizado (nota mínima 0,0).";
        }
        let coerenciaResumo = perfil;
        if (aut.posicao_vs_faixa === "abaixo_p10") {
          coerenciaResumo = `${perfil} Nota abaixo do P10 empírico para o mesmo número de acertos.`;
        } else if (aut.posicao_vs_faixa === "acima_p90") {
          coerenciaResumo = `${perfil} Nota acima do P90 empírico para o mesmo número de acertos.`;
        } else if (aut.posicao_vs_faixa === "dentro_p10_p90") {
          coerenciaResumo = `${perfil} Nota dentro da faixa empírica P10-P90 para o mesmo número de acertos.`;
        }
        return {
          ano: aut.ano,
          area: aut.area,
          co_prova: aut.co_prova,
          cor: aut.cor,
          adaptada: aut.adaptada,
          tp_lingua: aut.tp_lingua,
          alpha: aut.alpha,
          beta: aut.beta,
          theta_hat: aut.theta_hat,
          nota_estimada: aut.nota_estimada,
          acertos: aut.acertos,
          itens_validos: aut.itens_validos,
          itens_anulados: aut.itens_anulados,
          b_medio_acertos: aut.b_medio_acertos,
          b_medio_erros: aut.b_medio_erros,
          faixa_nota_estimada: aut.faixa_nota_estimada,
          curva_ano_ref: aut.curva_ano_ref,
          curva_n: aut.curva_n,
          curva_p10: aut.curva_p10,
          curva_p50: aut.curva_p50,
          curva_p90: aut.curva_p90,
          posicao_vs_faixa: aut.posicao_vs_faixa,
          resumo_distratores: {
            total_erros: aut.erros.length,
            total_pegadinhas: aut.total_pegadinhas,
            erros_com_distrator_observado: errosComDist,
            custo_total_top5_pts: custoTop5,
            coerencia_resumo: coerenciaResumo,
          },
          top5_erros: aut.top5_erros,
          erros: aut.erros,
          nota_metodologica: NOTA_METODOLOGICA_TRI_3PL,
          nota_zero_copyright: aut.nota_zero_copyright,
        };
      },
    },
    {
      name: "diagnosticar_habilidades_enem",
      description:
        "Identifica as habilidades H1-H30 com maior salto condicional de acerto entre a nota atual e a nota-alvo no ENEM (frequência empírica 2023-2025), curva de fadiga opcional e nota metodológica de viés de autosseleção Inglês vs. Espanhol.",
      inputSchema: {
        type: "object",
        additionalProperties: false,
        required: ["area", "nota_atual", "nota_alvo"],
        properties: {
          area: { type: "string", enum: ["LC", "CH", "CN", "MT"] },
          nota_atual: { type: "number", minimum: 0, maximum: 1000 },
          nota_alvo: { type: "number", minimum: 0, maximum: 1000 },
          limite: { type: "integer", minimum: 1, maximum: 30 },
          ano: { type: "integer", enum: [2023, 2024, 2025] },
          incluir_estrategia: { type: "boolean" },
        },
      },
      piiOptions: ENEM_STRICT_PII_OPTIONS,
      run: async (inp) => {
        const area = String(inp?.area || "").trim().toUpperCase();
        const anoFiltro =
          inp?.ano !== undefined && inp?.ano !== null
            ? requireStrictEnemAno(inp.ano, "ano")
            : null;
        const rawData = runtime.ensureEnemHabilidades
          ? await runtime.ensureEnemHabilidades()
          : runtime.enemHabilidadesData;
        if (!rawData) {
          throw new Error("Catálogo ENEM de habilidades ainda não disponível.");
        }
        const diag = diagnosticarHabilidadesEnem(area, inp?.nota_atual, inp?.nota_alvo, {
          limite: inp?.limite ?? 10,
          data: rawData,
        });
        const estrategia = obterEstrategiaProva(rawData);
        /** @type {Record<string, any> | null} */
        let estrategiaFadiga = null;
        /** @type {Record<string, any> | null} */
        let comparativoLinguaLc = null;
        if (inp?.incluir_estrategia || anoFiltro !== null) {
          if (anoFiltro !== null) {
            const yrKey = String(anoFiltro);
            const yrFad = Object.hasOwn(estrategia.fadiga_por_ano, yrKey)
              ? estrategia.fadiga_por_ano[yrKey]
              : {};
            estrategiaFadiga = Object.hasOwn(yrFad, area) ? { [yrKey]: yrFad[area] } : {};
            const yrLing = Object.hasOwn(estrategia.comparativo_lingua_lc, yrKey)
              ? estrategia.comparativo_lingua_lc[yrKey]
              : null;
            comparativoLinguaLc = yrLing ? { [yrKey]: yrLing } : {};
          } else {
            estrategiaFadiga = {};
            for (const [yr, areasMap] of Object.entries(estrategia.fadiga_por_ano)) {
              if (Object.hasOwn(areasMap, area)) estrategiaFadiga[yr] = areasMap[area];
            }
            comparativoLinguaLc = estrategia.comparativo_lingua_lc;
          }
        }
        return {
          ...diag,
          ano_filtro: anoFiltro,
          nota_metodologica: estrategia.nota_metodologica,
          estrategia_fadiga: estrategiaFadiga,
          comparativo_lingua_lc: comparativoLinguaLc,
          nota_zero_copyright: NOTA_ZERO_COPYRIGHT_AUTOPSIA,
        };
      },
    },
    {
      name: "consultar_percentil_enem",
      description:
        "Consulta percentil e 'Top X%' via ECDF empírica real do ENEM 2023-2025 (Brasil e UF, k-anonymity n >= 10) e compara força relativa da mesma nota entre edições Multi-ENEM.",
      inputSchema: {
        type: "object",
        additionalProperties: false,
        required: ["nota", "prova", "ano"],
        properties: {
          nota: { type: "number", minimum: 0, maximum: 1000 },
          prova: { type: "string", enum: ["LC", "CH", "CN", "MT", "RED", "MEDIA_5"] },
          ano: { type: "integer", enum: [2023, 2024, 2025] },
          uf: { type: "string", description: "Sigla opcional de UF (2 letras) ou BR." },
        },
      },
      piiOptions: ENEM_STRICT_PII_OPTIONS,
      run: async (inp) => {
        const ano = requireStrictEnemAno(inp?.ano, "ano");
        const data = runtime.ensureEnemPercentis
          ? await runtime.ensureEnemPercentis()
          : runtime.enemPercentisData;
        if (!data) {
          throw new Error("Catálogo ENEM de percentis ainda não disponível.");
        }
        const ufNorm = inp?.uf ? String(inp.uf).trim().toUpperCase() : "BR";
        const escopo = ufNorm && ufNorm !== "BR" ? ufNorm : "BR";
        const brasilRes = consultarPercentilEnem(inp?.nota, inp?.prova, ano, "BR", data);
        const ufRes =
          escopo === "BR"
            ? null
            : consultarPercentilEnem(inp?.nota, inp?.prova, ano, escopo, data);
        const edicaoRes = ufRes || brasilRes;
        const comparativo = compararForcaRelativaMultiEnem(inp?.nota, inp?.prova, escopo, data);
        return {
          escopo_solicitado: escopo,
          edicao: edicaoRes,
          brasil: brasilRes,
          uf_resultado: ufRes,
          comparativo_multi_enem: comparativo,
          nota_metodologica:
            "Percentis calculados por interpolação ECDF contínua à direita sobre quantis reais ENEM 2023-2025 (k-anonymity n >= 10). No escopo BR, 'n' pode ser omitido por proteção contra differencing em relação às 27 UFs.",
        };
      },
    },
    {
      name: "estatisticas_redacao_enem",
      description:
        "Retorna subjetividade de correção AV1-AV4 (|AV1 - AV2| > 80 pts, AV4 subconjunto não exclusivo de AV3), taxas reais de Nota Zero com os 3 denominadores explícitos e, quando C1-C5 são informadas, compara gargalos empíricos frente à faixa de referência.",
      inputSchema: {
        type: "object",
        additionalProperties: false,
        properties: {
          competencias: {
            type: "object",
            additionalProperties: false,
            required: ["C1", "C2", "C3", "C4", "C5"],
            description: "Opcional: {C1, C2, C3, C4, C5} em múltiplos de 40 (0 a 200).",
            properties: {
              C1: { type: "integer", enum: [0, 40, 80, 120, 160, 200] },
              C2: { type: "integer", enum: [0, 40, 80, 120, 160, 200] },
              C3: { type: "integer", enum: [0, 40, 80, 120, 160, 200] },
              C4: { type: "integer", enum: [0, 40, 80, 120, 160, 200] },
              C5: { type: "integer", enum: [0, 40, 80, 120, 160, 200] },
            },
          },
          faixa: { type: "string", enum: ["<500", "500-600", "600-700", "700-800", "800+"] },
          incluir_sem_problemas: { type: "boolean" },
          incluir_ausente: { type: "boolean" },
        },
      },
      piiOptions: ENEM_STRICT_PII_OPTIONS,
      run: (inp) => {
        const pd = getParamsData();
        const stats = pd.redacao_2025_estatisticas;
        if (!stats) {
          throw new Error("Estatísticas da Redação ENEM 2025 ainda não carregadas.");
        }
        let comparativo = null;
        if (inp?.competencias !== undefined && inp?.competencias !== null) {
          if (typeof inp.competencias !== "object" || Array.isArray(inp.competencias)) {
            throw new Error("competencias inválido: esperado objeto {C1, C2, C3, C4, C5}.");
          }
          /** @type {Record<string, unknown>} */
          const normComps = {};
          for (const [k, v] of Object.entries(inp.competencias)) {
            if (typeof k !== "string") {
              throw new Error(`Chave de competência inválida: ${String(k)}.`);
            }
            const key = k.trim().toUpperCase();
            if (Object.hasOwn(normComps, key)) {
              throw new Error(`Chave de competência duplicada após normalização: '${key}'.`);
            }
            normComps[key] = v;
          }
          comparativo = compararGargalosRedacao(normComps, stats);
        }
        const notaZero = obterEstatisticasNotaZero(stats, {
          incluir_sem_problemas: Boolean(inp?.incluir_sem_problemas),
          incluir_ausente: Boolean(inp?.incluir_ausente),
        });
        let faixaSel = null;
        if (inp?.faixa !== undefined && inp?.faixa !== null) {
          if (
            typeof inp.faixa !== "string" ||
            !/** @type {readonly string[]} */ (FAIXAS_REDACAO_ORDEM).includes(inp.faixa)
          ) {
            throw new Error(
              `faixa inválida: ${String(inp.faixa)}. Use uma de ${FAIXAS_REDACAO_ORDEM.join(", ")}.`,
            );
          }
          faixaSel =
            stats.gargalos_por_faixa.find(
              (/** @type {{ faixa?: string }} */ item) => item.faixa === inp.faixa,
            ) || null;
        }
        const faixasOut = faixaSel ? [faixaSel] : stats.gargalos_por_faixa;
        return {
          ano_referencia: stats.meta.ano_referencia,
          min_group_n: stats.meta.min_group_n,
          denominadores: {
            total_registros: stats.meta.total_registros,
            descricao_total_registros:
              "Total de inscritos no ENEM (inclui ausentes/sem status); base de nota_zero[*].pct.",
            avaliadas_n: stats.avaliadores.avaliadas_n,
            descricao_avaliadas_n:
              "Redações efetivamente corrigidas (exclui ausentes); base de av3_pct, av4_pct, div_total_gt_100_pct, div_status_pct e nota_zero[*].pct_sobre_avaliadas.",
            redacoes_validas_n: stats.meta.redacoes_validas_n,
            descricao_redacoes_validas_n:
              "Redações válidas sem problemas (status == '1'); base de media_geral e estatísticas agregadas de competências C1-C5.",
          },
          media_geral: stats.meta.media_geral,
          avaliadores: stats.avaliadores,
          competencias_stats: stats.competencias,
          nota_zero: notaZero,
          gargalos_por_faixa: faixasOut,
          faixa_selecionada: faixaSel,
          comparativo_gargalos: comparativo,
          notas_metodologicas: [
            `Três denominadores distintos no ENEM ${stats.meta.ano_referencia}: total_registros=${stats.meta.total_registros} (inscritos), avaliadas_n=${stats.avaliadores.avaliadas_n} (corrigidas, sem ausentes) e redacoes_validas_n=${stats.meta.redacoes_validas_n} (status '1').`,
            "Subjetividade AV1-AV4: div_av1_av2_pct mede divergência |AV1 - AV2| > 80 pontos por competência; div_total_gt_100_pct mede divergência total > 100 pontos (pode se sobrepor a div_status_pct).",
            "AV4 é um subconjunto não exclusivo dos casos que acionaram AV3 (não some av3_pct + av4_pct).",
          ],
          nota_zero_pii: stats.meta.nota_zero_pii,
          aviso_legal: AVISO_LEGAL_REDACAO,
        };
      },
    },
    {
      name: "simular_enem_fora_sisu",
      description:
        "Simula notas ponderadas nos processos próprios fora do SISU (ENEM-USP/FUVEST, Enem-Unicamp/COMVEST e Unesp-Enem/VUNESP) com prazos, taxas, regras de modalidade (Unicamp exclusiva afirmativa e redação padronizada), melhor edição 2025/2026 na Unesp e guias extensíveis (UnB, UFPA e UERJ), sem notas de corte inventadas.",
      piiOptions: ENEM_STRICT_PII_OPTIONS,
      inputSchema: {
        type: "object",
        additionalProperties: false,
        required: ["edicoes_enem"],
        properties: {
          edicoes_enem: {
            type: "array",
            minItems: 1,
            maxItems: 3,
            description: "Notas das últimas edições do ENEM (2024, 2025 e/ou 2026).",
            items: {
              type: "object",
              additionalProperties: false,
              required: ["ano", "linguagens", "humanas", "natureza", "matematica", "redacao"],
              properties: {
                ano: { type: "integer", enum: [2024, 2025, 2026] },
                linguagens: { type: ["number", "string"] },
                humanas: { type: ["number", "string"] },
                natureza: { type: ["number", "string"] },
                matematica: { type: ["number", "string"] },
                redacao: { type: ["number", "string"] },
                treineiro: { type: "boolean" },
              },
            },
          },
          escola_publica_integral: { type: "boolean" },
          autodeclarado_ppi: { type: "boolean" },
          pessoa_com_deficiencia: { type: "boolean" },
          pessoa_trans: { type: "boolean" },
          instituicao: { type: "string", enum: ["TODAS", "USP", "UNICAMP", "UNESP"] },
          curso_busca: { type: "string" },
          campus_busca: { type: "string" },
          grande_area: { type: "string", enum: ["", "Biológicas", "Exatas", "Humanas"] },
          somente_elegiveis: { type: "boolean" },
          limite: { type: "integer", minimum: 1, maximum: 200 },
        },
      },
      run: async (inp) => {
        const pack = runtime.ensureEnemProprioCatalog
          ? await runtime.ensureEnemProprioCatalog()
          : runtime.enemProprioCatalogData;
        const catalog = pack?.decoded || pack;
        if (!catalog) {
          throw new Error("Catálogo ENEM fora do SISU ainda não disponível.");
        }
        const entrada = /** @type {import("./enem-proprio.js").EnemProprioInputRaw} */ ({
          ...inp,
          edicoes_enem: inp.edicoes_enem,
        });
        if (!Array.isArray(entrada.edicoes_enem) || entrada.edicoes_enem.length === 0) {
          throw new Error("Informe ao menos uma edição do ENEM em 'edicoes_enem'.");
        }
        return simularEnemForaSisu(entrada, catalog, {
          catalogoSha256: pack?.sha256 ?? null,
        });
      },
    },
  ];

  return specs.map((spec) => ({
    name: spec.name,
    description: spec.description,
    inputSchema: spec.inputSchema,
    annotations: READ_ONLY_ANNOTATIONS,
    execute: wrapToolExecute(spec.run, {
      piiOptions: spec.piiOptions,
      inputSchema: spec.inputSchema,
    }),
  }));
}

/**
 * @param {Record<string, any>} runtime
 * @param {(Navigator & { modelContext?: WebMcpModelContext }) | { modelContext?: WebMcpModelContext } | null} [navObj]
 * @returns {Promise<{ supported: boolean, count: number }>}
 */
export async function registerEstudanteWebMcp(runtime, navObj = null) {
  const mc = getModelContext(navObj);
  if (!mc) {
    return { supported: false, count: 0 };
  }
  const tools = buildWebMcpTools(runtime);
  const res = await registerWebMcpToolsBatchAsync(tools, {
    modelContext: mc,
    wrapExecute: false,
  });
  return { supported: res.supported, count: res.registeredCount };
}
