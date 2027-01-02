"""Servidor MCP SDK v2 (transporte stdio) 100% offline e zero-PII do estudante-br."""

from __future__ import annotations

import json

from ecobr_core.mcp import READ_ONLY_ANNOTATIONS as _READ_ONLY_ANNOTATIONS
from ecobr_core.mcp import run_stdio_server
from mcp.server.mcpserver import MCPServer

from estudante_br import __version__
from estudante_br.acesso.enem_proprio import (
    EnemProprioInput,
    EnemProprioResult,
)
from estudante_br.acesso.enem_proprio import (
    simular_enem_fora_sisu as _simular_enem_fora_sisu,
)
from estudante_br.acesso.fies_simulador import FiesSimulacaoInput, FiesSimulacaoResult
from estudante_br.acesso.fies_simulador import (
    simular_fies_financeiro as _simular_fies_financeiro,
)
from estudante_br.acesso.olimpiadas import (
    OlimpiadasInput,
    OlimpiadasResult,
)
from estudante_br.acesso.olimpiadas import (
    consultar_vagas_olimpicas as _consultar_vagas_olimpicas,
)
from estudante_br.acesso.prouni import ProuniInput, ProuniResult
from estudante_br.acesso.prouni import (
    simular_prouni_elegibilidade as _simular_prouni_elegibilidade,
)
from estudante_br.acesso.prouni_ofertas import (
    ProuniOfertasInput,
    ProuniOfertasResult,
)
from estudante_br.acesso.prouni_ofertas import (
    consultar_prouni_ofertas as _consultar_prouni_ofertas,
)
from estudante_br.acesso.seriados import SeriadoInput, SeriadoResult
from estudante_br.acesso.seriados import (
    calcular_vestibular_seriado as _calcular_vestibular_seriado,
)
from estudante_br.basica import (
    AfastamentoLegalInput,
    AfastamentoLegalResult,
    CorteEtarioInput,
    CorteEtarioResult,
    CrecheTransporteInput,
    CrecheTransporteResult,
    EscolaPrivadaInput,
    EscolaPrivadaResult,
    EscolasBuscaInput,
    EscolasBuscaResult,
    FrequenciaInput,
    FrequenciaResult,
    InclusaoAeeInput,
    InclusaoAeeResult,
    Lei15100Input,
    Lei15100Result,
    MaterialEscolarInput,
    MaterialEscolarResult,
    NovoEnsinoMedioInput,
    NovoEnsinoMedioResult,
)
from estudante_br.basica import (
    auditar_lista_material as _auditar_lista_material,
)
from estudante_br.basica import (
    avaliar_creche_transporte_merenda as _avaliar_creche_transporte_merenda,
)
from estudante_br.basica import (
    avaliar_frequencia_multi_regra as _avaliar_frequencia_multi_regra,
)
from estudante_br.basica import (
    buscar_escolas_basica as _buscar_escolas_basica,
)
from estudante_br.basica import (
    calcular_corte_etario_e_vaga as _calcular_corte_etario_e_vaga,
)
from estudante_br.basica import (
    conferir_carga_novo_ensino_medio as _conferir_carga_novo_ensino_medio,
)
from estudante_br.basica import (
    verificar_afastamento_legal as _verificar_afastamento_legal,
)
from estudante_br.basica import (
    verificar_escola_privada as _verificar_escola_privada,
)
from estudante_br.basica import (
    verificar_inclusao_aee as _verificar_inclusao_aee,
)
from estudante_br.basica import (
    verificar_lei_15100_dispositivos as _verificar_lei_15100_dispositivos,
)
from estudante_br.core.params import list_competencias, load_params
from estudante_br.core.snapshot import (
    load_escolas_manifest,
    load_sisu_catalog,
    load_tecnico_catalog,
)
from estudante_br.direitos.acessibilidade_provas import (
    AcessibilidadeProvasInput,
    AcessibilidadeProvasResult,
)
from estudante_br.direitos.acessibilidade_provas import (
    consultar_acessibilidade_provas as _consultar_acessibilidade_provas,
)
from estudante_br.direitos.aprendiz import AprendizInput, AprendizResult
from estudante_br.direitos.aprendiz import (
    calcular_direitos_aprendiz as _calcular_direitos_aprendiz,
)
from estudante_br.direitos.estagio import EstagioInput, EstagioResult
from estudante_br.direitos.estagio import (
    calcular_direitos_estagio as _calcular_direitos_estagio,
)
from estudante_br.direitos.meia_entrada import MeiaEntradaInput, MeiaEntradaResult
from estudante_br.direitos.meia_entrada import (
    consultar_meia_entrada_e_passe_livre as _consultar_meia_entrada_e_passe_livre,
)
from estudante_br.direitos.pnaes_bolsas import PnaesBolsasInput, PnaesBolsasResult
from estudante_br.direitos.pnaes_bolsas import (
    verificar_pnaes_e_acumulo_bolsas as _verificar_pnaes_e_acumulo_bolsas,
)
from estudante_br.eja.certificacao import (
    CertificacaoEjaInput,
    CertificacaoEjaResult,
    RotasEjaInput,
    RotasEjaResult,
)
from estudante_br.eja.certificacao import (
    avaliar_certificacao_eja as _avaliar_certificacao_eja,
)
from estudante_br.eja.certificacao import (
    orientar_rotas_eja as _orientar_rotas_eja,
)
from estudante_br.estudo import (
    PACK_SCHEMA_VERSION,
    EstatisticasRedacaoEnemInput,
    EstatisticasRedacaoEnemResult,
    HabilidadesEnemInput,
    HabilidadesEnemResult,
    PercentilEnemConsultaResult,
    PercentilEnemInput,
    RedacaoEnemInput,
    RedacaoEnemResult,
    Sm2RevisaoInput,
    Sm2RevisaoResult,
    Tri3plEnemInput,
    Tri3plEnemResult,
    TriCronogramaInput,
    TriCronogramaResult,
)
from estudante_br.estudo import (
    avaliar_rubrica_redacao_enem as _avaliar_rubrica_redacao_enem,
)
from estudante_br.estudo import (
    calcular_revisao_sm2 as _calcular_revisao_sm2,
)
from estudante_br.estudo import (
    consultar_percentil_enem_tool as _consultar_percentil_enem_tool,
)
from estudante_br.estudo import (
    diagnosticar_habilidades_enem_tool as _diagnosticar_habilidades_enem_tool,
)
from estudante_br.estudo import (
    estatisticas_redacao_enem as _estatisticas_redacao_enem,
)
from estudante_br.estudo import (
    estimar_tri_3pl_enem as _estimar_tri_3pl_enem,
)
from estudante_br.estudo import (
    estimar_tri_e_cronograma as _estimar_tri_e_cronograma,
)
from estudante_br.graduacao import (
    AbntReferenciaInput,
    AbntResult,
    CrIraInput,
    CrIraResult,
    ExtensaoAccInput,
    ExtensaoAccResult,
    IesPrivadaInput,
    IesPrivadaResult,
)
from estudante_br.graduacao import (
    auditar_direitos_ies_privada as _auditar_direitos_ies_privada,
)
from estudante_br.graduacao import (
    avaliar_extensao_e_acc as _avaliar_extensao_e_acc,
)
from estudante_br.graduacao import (
    calcular_cr_ira_e_jubilamento as _calcular_cr_ira_e_jubilamento,
)
from estudante_br.graduacao import (
    gerar_e_validar_abnt as _gerar_e_validar_abnt,
)
from estudante_br.pos_graduacao import (
    PosBolsasInput,
    PosBolsasResult,
    SucupiraConsultaInput,
    SucupiraConsultaResult,
)
from estudante_br.pos_graduacao import (
    avaliar_pos_graduacao_bolsas as _avaliar_pos_graduacao_bolsas,
)
from estudante_br.pos_graduacao import (
    consultar_catalogo_sucupira as _consultar_catalogo_sucupira,
)
from estudante_br.sisu.cotas import CotasInput, CotasResult
from estudante_br.sisu.cotas import classificar_cotas_sisu as _classificar_cotas_sisu
from estudante_br.sisu.engine import SisuSimulacaoInput, SisuSimulacaoResult
from estudante_br.sisu.engine import simular_sisu_multi_enem as _simular_sisu_multi_enem
from estudante_br.tecnico import (
    CatalogoTecnicoInput,
    CatalogoTecnicoResult,
)
from estudante_br.tecnico import (
    consultar_catalogo_tecnico as _consultar_catalogo_tecnico,
)
from estudante_br.tecnico.acesso import (
    CotasTecnicoInput,
    CotasTecnicoResult,
    PartiuIfInput,
    PartiuIfResult,
    VestibulinhoEtecInput,
    VestibulinhoEtecResult,
)
from estudante_br.tecnico.acesso import (
    calcular_vestibulinho_etec as _calcular_vestibulinho_etec,
)
from estudante_br.tecnico.acesso import (
    classificar_cotas_tecnico as _classificar_cotas_tecnico,
)
from estudante_br.tecnico.acesso import (
    verificar_partiu_if as _verificar_partiu_if,
)


def create_mcp_server() -> MCPServer:
    """Cria e configura o MCPServer com 42 tools read-only, 5 resources e 7 prompts."""
    server = MCPServer(
        name="estudante-br",
        title="estudante-br (Direitos e Acesso Estudantil BR)",
        description=(
            "Motor determinístico offline e zero-PII: SISU/e-MEC, Cotas, FIES, IFs/ETEC/CNCT, "
            "EJA/ENCCEJA, Educação Básica (Frequência, Corte 31/03, AEE, Material, IDEB), "
            "Redação ENEM Zero-AI, SM-2, PNAES, estágio, aprendiz e CIE."
        ),
        instructions=(
            "Todas as ferramentas operam 100% offline sobre parâmetros TOML versionados, 3 "
            "catálogos compactos (SISU + e-MEC, Técnico/CNCT e Escolas por UF sob demanda via "
            "`estudante-br update-data --catalog escolas --uf <UF>`), grade oficial Zero-AI da "
            "Redação ENEM e agendador SM-2. Política Zero-PII: nunca solicite nem envie CPF, NIS, "
            "inscrição do ENEM, RG, matrícula, nome completo, telefone, CID ou e-mail — entradas "
            "com PII serão rejeitadas, e rascunhos de redação nunca devem ser persistidos. "
            "Fronteira de ecossistema: para elegibilidade financeira geral de Bolsa Família, "
            "CadÚnico, BPC, CLT/IRPF/INSS ou benefício Pé-de-Meia encaminhe para `direitos-br` "
            "(vstiago.github.io/direitos-br/); para MEI/DAS/NFSe encaminhe para `mei-br` "
            "(vstiago.github.io/mei-br/)."
        ),
        website_url="https://vstiago.github.io/estudante-br/",
        version=__version__,
    )

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def simular_sisu_multi_enem(entrada: SisuSimulacaoInput) -> SisuSimulacaoResult:
        """Simula melhor média ponderada por oferta entre ENEM 2024, 2025 e 2026 no SISU.

        Use quando precisar ranquear ofertas com pesos, notas mínimas, cortes históricos,
        selo Pé-de-Meia Licenciaturas e conceitos INEP/e-MEC (IGC, CPC, ENADE/Enamed).
        Não use para classificar apenas reserva de cotas sem notas (use `classificar_cotas_sisu`)
        ou consultar vagas técnicas (use `consultar_catalogo_tecnico`).
        """
        return _simular_sisu_multi_enem(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def classificar_cotas_sisu(entrada: CotasInput) -> CotasResult:
        """Classifica modalidades da Nova Lei de Cotas (Lei 14.723/2023) e checklist de matrícula.

        Use quando avaliar ingresso no Ensino Superior por escola pública, teto de 1 SM per
        capita, PPI, quilombola ou PcD com ordem em cascata (1º Ampla Concorrência).
        Não use para cotas do Ensino Técnico Federal nos IFs (use `classificar_cotas_tecnico`).
        """
        return _classificar_cotas_sisu(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def simular_fies_financeiro(entrada: FiesSimulacaoInput) -> FiesSimulacaoResult:
        """Simula elegibilidade, coparticipação e parcelas no FIES, FIES Social e ProUni 50%.

        Use quando precisar estimar teto semestral (Res. CG-Fies nº 63/2025), financiamento de
        até 100% (CadÚnico <= 0,5 SM), combo ProUni 50% + FIES 50% e parcela de 13% da renda.
        Não use para bolsas da Rede Federal/PNAES (use `verificar_pnaes_e_acumulo_bolsas`).
        """
        return _simular_fies_financeiro(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def verificar_pnaes_e_acumulo_bolsas(entrada: PnaesBolsasInput) -> PnaesBolsasResult:
        """Analisa elegibilidade ao PNAES/PBP e compatibilidade par a par de bolsas e vínculos.

        Use quando checar prioridade no PAE (Lei 14.914/2024), Bolsa Permanência e acúmulo de
        PIBIC, PIBID, Pé-de-Meia Licenciaturas, CAPES Pós, estágio, CLT, BPC e CadÚnico/PBF.
        Para recálculo completo do valor do Bolsa Família, encaminhe ao `direitos-br`.
        """
        return _verificar_pnaes_e_acumulo_bolsas(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def calcular_direitos_estagio(entrada: EstagioInput) -> EstagioResult:
        """Calcula teto de jornada, redução em provas, recesso e 8 sinais de fraude no estágio.

        Use quando revisar Termo de Compromisso (Lei 11.788/2008 + 14.913/2024), férias
        proporcionais, carga de 4h/6h/8h ou risco de vínculo CLT (art. 15).
        Não use para contrato CLT de Jovem Aprendiz (use `calcular_direitos_aprendiz`).
        """
        return _calcular_direitos_estagio(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def calcular_direitos_aprendiz(entrada: AprendizInput) -> AprendizResult:
        """Calcula salário-hora mínimo, FGTS de 2%, férias e impacto BPC/Bolsa Família do aprendiz.

        Use quando analisar contrato de aprendizagem (CLT arts. 428-433, 14-24 anos ou PcD) e
        acúmulo temporário de 2 anos com BPC/LOAS versus entrada na renda per capita do PBF.
        Não use para estágio sem vínculo CLT (use `calcular_direitos_estagio`).
        """
        return _calcular_direitos_aprendiz(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def consultar_meia_entrada_e_passe_livre(entrada: MeiaEntradaInput) -> MeiaEntradaResult:
        """Consulta regras de Meia-Entrada (CIE/DNE), ID Jovem (CadÚnico) e Passe Livre por UF.

        Use quando verificar direito em curso presencial ou EaD (Lei 12.933/2013), cota de 40%,
        validade de 31/03, ID Jovem (15-29 anos, <= 2 SM) e exigências estaduais de transporte.
        """
        return _consultar_meia_entrada_e_passe_livre(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def classificar_cotas_tecnico(entrada: CotasTecnicoInput) -> CotasTecnicoResult:
        """Classifica cotas no Técnico Federal (Lei 14.723/2023, art. 4º) e checklist documental.

        Use quando avaliar ingresso técnico em IFs, CEFETs e CPII com base no Ensino Fundamental
        integralmente público, escola do campo conveniada ou ENCCEJA Fundamental.
        Não use para graduação/SISU (use `classificar_cotas_sisu`) nem ETEC-SP.
        """
        return _classificar_cotas_tecnico(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def verificar_partiu_if(entrada: PartiuIfInput) -> PartiuIfResult:
        """Verifica elegibilidade e prioridade ao cursinho Partiu IF e ajuda de custo de R$ 200/mês.

        Use quando o estudante estiver no 9º ano do Ensino Fundamental em escola pública buscando
        reforço preparatório nos Institutos Federais (Portaria MEC nº 1.169/2024).
        """
        return _verificar_partiu_if(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def calcular_vestibulinho_etec(entrada: VestibulinhoEtecInput) -> VestibulinhoEtecResult:
        """Calcula nota final da ETEC com Pontuação Acrescida (+3%/+10%/+13%) e cota PcD.

        Use quando simular desempenho objetivo no Vestibulinho ETEC-SP (50 questões), prova de
        aptidão, reserva PcD estadual ou consultar resumo de outras redes técnicas por UF.
        """
        return _calcular_vestibulinho_etec(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def avaliar_certificacao_eja(entrada: CertificacaoEjaInput) -> CertificacaoEjaResult:
        """Avalia certificação e declaração parcial no ENCCEJA ou ENEM (Portarias INEP 7 e 15/2026).

        Use quando verificar aprovação por área (>= 100 ENCCEJA; >= 450 ENEM + 500 redação),
        vínculo Linguagens+Redação e alertas estaduais (ex.: SEDUC-SP vs IFSP/DF).
        Não use para recomendar rotas de matrícula por idade (use `orientar_rotas_eja`).
        """
        return _avaliar_certificacao_eja(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def orientar_rotas_eja(entrada: RotasEjaInput) -> RotasEjaResult:
        """Identifica rotas oficiais de EJA, PROEJA, ENCCEJA, Certificação ENEM e Pé-de-Meia EJA.

        Use quando o estudante precisar decidir entre retorno à EJA presencial, PROEJA técnico ou
        exames nacionais segundo idade atual, escolaridade concluída e turno disponível.
        """
        return _orientar_rotas_eja(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def avaliar_frequencia_multi_regra(entrada: FrequenciaInput) -> FrequenciaResult:
        """Compara pisos de frequência de 60% (pré-escola), 75% (LDB) e 80% (Pé-de-Meia).

        Use quando auditar faltas acumuladas (descontando faltas amparadas em lei), detectar zona
        crítica (75%-79,9% no Pé-de-Meia) ou conferir mínimo de 75% no Partiu IF / Bolsa Família.
        """
        return _avaliar_frequencia_multi_regra(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def verificar_afastamento_legal(entrada: AfastamentoLegalInput) -> AfastamentoLegalResult:
        """Verifica direito a exercícios domiciliares (DL 1.044/69), gestante e guarda religiosa.

        Use quando o estudante estiver afastado por saúde, gestação (Lei 6.202/75) ou dia de
        guarda religiosa (Lei 13.796/2019). Nunca envie número de CID ou laudo detalhado.
        """
        return _verificar_afastamento_legal(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def conferir_carga_novo_ensino_medio(
        entrada: NovoEnsinoMedioInput,
    ) -> NovoEnsinoMedioResult:
        """Confere horas de Formação Geral Básica (FGB) e itinerário/técnico na Lei nº 14.945/2024.

        Use quando validar se a matriz de 3 anos do Ensino Médio regular (>= 2.400h FGB) ou
        técnico integrado (2.100h ou 1.800h conforme CNCT) atinge o mínimo legal de 3.000h.
        """
        return _conferir_carga_novo_ensino_medio(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def calcular_corte_etario_e_vaga(entrada: CorteEtarioInput) -> CorteEtarioResult:
        """Calcula etapa pelo corte de 31/03 (Res. CNE/CEB 2/2018) e roteiro de vaga (Tema 548).

        Use com Zero-PII (informando apenas ano de nascimento e se faz aniversário até 31/03)
        para verificar Pré-escola/1º Ano e acionar vaga pública obrigatória ou transporte gratuito.
        """
        return _calcular_corte_etario_e_vaga(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def verificar_inclusao_aee(entrada: InclusaoAeeInput) -> InclusaoAeeResult:
        """Verifica Inclusão Escolar, AEE, apoio e vedação de taxa extra (LBI / ADI 5357).

        Use quando escola pública ou privada recusar matrícula inclusiva, exigir laudo prévio
        obrigatório ou cobrar mensalidade/taxa adicional por profissional de apoio ou PEI.
        """
        return _verificar_inclusao_aee(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def verificar_lei_15100_dispositivos(entrada: Lei15100Input) -> Lei15100Result:
        """Consulta restrições e exceções legais ao uso de celular na escola (Lei nº 15.100/2025).

        Use quando checar permissão em sala, recreio ou intervalo e exceções para fins
        pedagógicos autorizados, acessibilidade/inclusão, condição de saúde ou perigo/força maior.
        """
        return _verificar_lei_15100_dispositivos(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def auditar_lista_material(entrada: MaterialEscolarInput) -> MaterialEscolarResult:
        """Audita lista de material escolar offline (Lei 12.886/2013 e CDC) com guarda Zero-PII.

        Use quando conferir itens abusivos de uso coletivo, higiene/limpeza da escola ou exigência
        de marca/loja específica. Remova nomes, telefones e e-mails antes de colar `itens_texto`.
        """
        return _auditar_lista_material(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def verificar_escola_privada(entrada: EscolaPrivadaInput) -> EscolaPrivadaResult:
        """Avalia direitos contratuais em escola privada (Lei 9.870/1999) e devolução pré-aulas.

        Use quando analisar retenção abusiva de boletim/histórico, sanção pedagógica ao aluno
        por inadimplência, prazo de 45 dias na planilha de reajuste ou multa de desistência.
        """
        return _verificar_escola_privada(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def consultar_catalogo_tecnico(entrada: CatalogoTecnicoInput) -> CatalogoTecnicoResult:
        """Consulta catálogo técnico público (Rede Federal/IFs, ETEC, estaduais e CNCT) offline.

        Use quando buscar oferta real de cursos técnicos públicos por UF, município, rede,
        modalidade (integrado/subsequente/PROEJA) e eixo tecnológico CNCT 5ª ed.
        Não use para Educação Básica regular (use `buscar_escolas_educacao_basica`).
        """
        return _consultar_catalogo_tecnico(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def buscar_escolas_educacao_basica(entrada: EscolasBuscaInput) -> EscolasBuscaResult:
        """Busca escolas de Educação Básica por UF (Censo Escolar + IDEB + ENEM 2024-2025).

        Use quando procurar escolas por estado/município com filtros de IDEB observado, sala AEE,
        acessibilidade física, biblioteca, internet para alunos, quadra ou equipe Lei 13.935/2019.
        Quando o shard estadual inclui bloco `enem`, expõe também medianas/IQR ENEM 2024-2025,
        tendência, *Delta vs. Pares* (`enem_delta_pares`), `enem_status` e `alertas` LGPD/RED;
        shards legados sem bloco `enem` seguem compatíveis
        (`enem_status="sem_dados_enem_no_shard"`).
        Requer shard estadual via `estudante-br update-data --catalog escolas --uf <UF>`.
        """
        try:
            return _buscar_escolas_basica(entrada)
        except FileNotFoundError as exc:
            from mcp.server.mcpserver.exceptions import ToolError

            raise ToolError(
                f"Shard de escolas de {entrada.uf} não encontrado localmente. "
                "Baixe sob demanda com: "
                f"estudante-br update-data --catalog escolas --uf {entrada.uf}"
            ) from exc

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def avaliar_rubrica_redacao_enem(entrada: RedacaoEnemInput) -> RedacaoEnemResult:
        """Autoavalia Redação ENEM (5 Competências INEP, Nota Zero, SISU e linter Zero-AI).

        Use para verificar gatilhos de Nota Zero (<= 7 linhas, fuga ao tema, cópia), contar
        elementos da Proposta de Intervenção C5 (40 pts cada), calcular impacto exato na média
        ponderada do SISU, gerar rubrica BYO-AI sem PII e rodar linter estrutural em RAM.
        """
        return _avaliar_rubrica_redacao_enem(entrada)

    @server.tool(annotations=_READ_ONLY_ANNOTATIONS)
    def calcular_revisao_sm2(entrada: Sm2RevisaoInput) -> Sm2RevisaoResult:
        """Calcula próxima revisão espaçada SuperMemo SM-2 e status no Caderno de Erros.

        Use com autoavaliação de qualidade (0 a 5), repetições anteriores e Ease Factor para
        definir intervalo em dias e encaminhar erros (q < 3) ao Caderno de Erros em 1 dia.
        """
        return _calcular_revisao_sm2(entrada)

    @server.resource(
        "estudante-br://parametros/{competencia}",
        name="parametros_normativos",
        description="Parâmetros normativos versionados por competência (TOML serializado em JSON).",
        mime_type="application/json",
    )
    def read_parametros(competencia: str) -> str:
        params = load_params(competencia)
        return json.dumps(
            {
                "competencias_disponiveis": list_competencias(),
                "parametros": params.model_dump(mode="json"),
            },
            indent=2,
            ensure_ascii=False,
        )

    @server.resource(
        "estudante-br://catalogo-sisu/manifesto",
        name="catalogo_sisu_manifesto",
        description="Metadados, origem ativa e hash SHA-256 do catálogo SISU offline.",
        mime_type="application/json",
    )
    def read_catalogo_manifesto() -> str:
        _, manifest, origem = load_sisu_catalog()
        return json.dumps(
            {
                "origem": origem,
                "manifesto": manifest.model_dump(mode="json"),
            },
            indent=2,
            ensure_ascii=False,
        )

    @server.resource(
        "estudante-br://catalogo-tecnico/manifesto",
        name="catalogo_tecnico_manifesto",
        description="Metadados, origem ativa e hash SHA-256 do catálogo Técnico/CNCT offline.",
        mime_type="application/json",
    )
    def read_catalogo_tecnico_manifesto() -> str:
        _, manifest, origem = load_tecnico_catalog()
        return json.dumps(
            {
                "origem": origem,
                "manifesto": manifest.model_dump(mode="json"),
            },
            indent=2,
            ensure_ascii=False,
        )

    @server.resource(
        "estudante-br://catalogo-escolas/manifesto",
        name="catalogo_escolas_manifesto",
        description="Índice nacional SHA-256 das 27 partições estaduais de Educação Básica.",
        mime_type="application/json",
    )
    def read_catalogo_escolas_manifesto() -> str:
        manifest = load_escolas_manifest()
        return json.dumps(
            manifest.model_dump(mode="json"),
            indent=2,
            ensure_ascii=False,
        )

    @server.resource(
        "estudante-br://estudo/pack-spec",
        name="estudo_pack_spec",
        description="Contrato v1.0 `.estudante-pack.json.gz`, regras LDA (Lei 9.610) e WCAG.",
        mime_type="application/json",
    )
    def read_estudo_pack_spec() -> str:
        return json.dumps(
            {
                "schema_version": PACK_SCHEMA_VERSION,
                "allowed_licenses": [
                    "MIT",
                    "Apache-2.0",
                    "CC-BY-4.0",
                    "CC0-1.0",
                    "Public-Domain-BR",
                ],
                "blocked_sources": [
                    "yunger7/enem-api (GPL-2.0)",
                    "portuguese-benchmark-datasets/bluex (sem licença)",
                ],
                "wcag_alt_text_min_chars": 20,
                "zero_pii_enforced": True,
                "core_bundle_rule": "Zero conteúdo de terceiros embutido no core ou PyPI wheel.",
                "docs_url": "https://github.com/vstiago/estudante-br/blob/main/docs/PACK_SPEC.md",
            },
            indent=2,
            ensure_ascii=False,
        )

    @server.prompt(
        title="Planejar SISU 2027 Multi-ENEM",
        description=(
            "Roteiro completo para cotas, melhores ofertas multi-ENEM (2024-2026), e-MEC, "
            "estratégia 1ª x 2ª opção e financiamento/permanência."
        ),
    )
    def planejar_sisu_2027(curso: str = "", uf: str = "") -> str:
        alvo = f" para o curso '{curso}'" if curso.strip() else ""
        local = f" na UF '{uf.upper()}'" if uf.strip() else ""
        return (
            f"Conduza um planejamento Zero-PII do SISU 2027{alvo}{local} usando estudante-br:\n"
            "1. Nunca peça CPF, nome, número de inscrição ENEM ou RG.\n"
            "2. Primeiro consulte `estudante-br://parametros/2026-12` (ou `2027-01`) para conferir "
            "o salário mínimo ativo.\n"
            "3. Se o candidato estudou em escola pública, execute `classificar_cotas_sisu` para "
            "definir o perfil em cascata (sempre começando por Ampla Concorrência).\n"
            "4. Execute `simular_sisu_multi_enem` com até 3 edições do ENEM (2024/2025/2026) "
            "observando selo Pé-de-Meia Licenciaturas, indicadores e-MEC (IGC/CPC/ENADE) e docs.\n"
            "5. Ajude a escolher 1ª opção (ambiciosa) e 2ª opção (segurança), lembrando que ser "
            "chamado em QUALQUER das duas opções impede participar da Lista de Espera.\n"
            "6. Se aplicável, complemente com `verificar_pnaes_e_acumulo_bolsas` ou "
            "`simular_fies_financeiro` (e aponte `direitos-br` para elegibilidade ao CadÚnico)."
        )

    @server.prompt(
        title="Checar Cotas e Checklist Documental",
        description="Define enquadramento na Lei nº 14.723/2023 (Superior ou Técnico Federal).",
    )
    def checar_cotas_e_matricula(nivel: str = "superior") -> str:
        tool_name = (
            "classificar_cotas_tecnico" if "tec" in nivel.lower() else "classificar_cotas_sisu"
        )
        return (
            f"Avalie elegibilidade à Lei de Cotas (Lei nº 14.723/2023) no nível '{nivel}':\n"
            "1. Nunca solicite documentos escaneados, CPF, nome completo ou número de NIS.\n"
            "2. Colete apenas critérios anônimos (trajetória integral pública, renda familiar "
            "bruta total, número de moradores, PPI/Quilombola/PcD e CadÚnico atualizado).\n"
            f"3. Execute `{tool_name}` e apresente a ordem exata em cascata iniciando na AC e o "
            "checklist documental resumido para matrícula."
        )

    @server.prompt(
        title="Auditar Direitos na Educação Básica",
        description=(
            "Fluxo para frequência 60/75/80%, corte etário 31/03, inclusão AEE, Lei 15.100, "
            "material escolar e busca de escolas por UF."
        ),
    )
    def auditar_direitos_escola_basica(uf: str = "") -> str:
        uf_hint = f" (UF foco: {uf.upper()})" if uf.strip() else ""
        return (
            f"Audite dúvidas e direitos da Educação Básica sem PII{uf_hint}:\n"
            "1. Nunca solicite data de nascimento exata da criança (apenas ano + aniversário até "
            "31/03), nome do aluno, CID médico ou telefone.\n"
            "2. Escolha a(s) tool(s) conforme a demanda: `avaliar_frequencia_multi_regra` "
            "(alerta 75%-79,9% no Pé-de-Meia), `verificar_afastamento_legal`, "
            "`calcular_corte_etario_e_vaga`, `verificar_inclusao_aee` (LBI/ADI 5357), "
            "`verificar_lei_15100_dispositivos`, `auditar_lista_material` ou "
            "`verificar_escola_privada`.\n"
            "3. Caso precise localizar escolas por IDEB ou sala de AEE na UF, use "
            "`buscar_escolas_educacao_basica` (com shard pré-baixado via `update-data`)."
        )

    @server.prompt(
        title="Revisar Contrato de Estágio ou Jovem Aprendiz",
        description="Audita jornada, recesso/férias, fraude CLT e impacto BPC/Bolsa Família.",
    )
    def revisar_estagio_ou_aprendiz(modalidade: str = "estagio") -> str:
        tool_name = (
            "calcular_direitos_aprendiz"
            if "aprendiz" in modalidade.lower()
            else "calcular_direitos_estagio"
        )
        return (
            f"Revise os direitos trabalhistas e acadêmicos no regime '{modalidade}':\n"
            "1. Nunca peça CNPJ da empresa empregadora, CPF, CTPS nem número de TCE.\n"
            f"2. Execute `{tool_name}` com horas diárias/semanais, duração, bolsa/salário e flags "
            "operacionais (seguro, TCE assinado, supervisão, BPC/Bolsa Família).\n"
            "3. Destaque eventuais alertas de nulidade ou descaracterização de estágio para CLT."
        )

    @server.prompt(
        title="Escolher Curso Técnico, EJA ou Certificação",
        description="Combina rotas EJA/ENCCEJA/ENEM, Partiu IF, Vestibulinho ETEC e catálogo CNCT.",
    )
    def escolher_tecnico_ou_eja(uf: str = "") -> str:
        uf_hint = f" (considerando UF '{uf.upper()}')" if uf.strip() else ""
        return (
            f"Oriente trilhas técnicas e de aceleração escolar{uf_hint} sem PII:\n"
            "1. Para conclusão de Ensino Fundamental/Médio, combine `orientar_rotas_eja` e "
            "`avaliar_certificacao_eja` (ENCCEJA ou ENEM sob Portarias INEP 7 e 15/2026).\n"
            "2. Para cursos técnicos, use `verificar_partiu_if` (9º ano público), "
            "`classificar_cotas_tecnico` (IFs/CEFETs), `calcular_vestibulinho_etec` (ETEC-SP) e "
            "`consultar_catalogo_tecnico` (CNCT 5ª ed. + demanda)."
        )

    @server.prompt(
        title="Montar Dossiê de Permanência (PNAES & Benefícios)",
        description="Combina PNAES/PBP, matriz de acúmulo de bolsas, Meia-Entrada e ID Jovem.",
    )
    def dossie_permanencia_pnaes() -> str:
        return (
            "Monte um diagnóstico Zero-PII de permanência estudantil:\n"
            "1. Execute `verificar_pnaes_e_acumulo_bolsas` para checar prioridade PAE/PBP e a "
            "compatibilidade entre bolsas acadêmicas (PIBIC/PIBID/CAPES/Pé-de-Meia) e trabalho.\n"
            "2. Execute `consultar_meia_entrada_e_passe_livre` para CIE/DNE, ID Jovem e "
            "Passe Livre.\n"
            "3. Caso o usuário precise simular valores de Bolsa Família, BPC/LOAS ou auxílio "
            "financeiro do Pé-de-Meia, indique claramente o projeto irmão `direitos-br`."
        )

    @server.prompt(
        title="Preparar Redação ENEM e Revisão Espaçada SM-2",
        description="Combina grade INEP Zero-AI (C1-C5 + impacto SISU) e agenda SM-2 sem PII.",
    )
    def preparar_redacao_e_revisao_enem(meta_nota: int = 920) -> str:
        return (
            f"Conduza um ciclo de preparo para ENEM (meta de redação {meta_nota}/1000) sem PII:\n"
            "1. Nunca peça nome do candidato nem armazene rascunhos em histórico persistente.\n"
            "2. Execute `avaliar_rubrica_redacao_enem` com níveis C1-C4, flags dos 5 elementos "
            "de C5 e pesos do curso desejado no SISU para medir o ganho na média ponderada.\n"
            "3. Use `calcular_revisao_sm2` (qualidade 0-5) para agendar revisões e encaminhar "
            "lacunas (q < 3) ao Caderno de Erros com retorno em 1 dia.\n"
            "4. Consulte `estudante-br://estudo/pack-spec` caso o usuário importe simulados."
        )

    @server.tool(
        name="simular_prouni_elegibilidade",
        title="Simular Elegibilidade ProUni Completo",
        description=(
            "Verifica elegibilidade a bolsa integral (100% — até 1,5 SM) ou parcial "
            "(50% — até 3 SM) do ProUni (Leis 11.096/2005 e 14.350/2022, Decreto 12.917/2026), "
            "6 faixas de prioridade escolar, cotas PPI/PcD em cascata AC → cotas e dispensa "
            "de renda para professores da rede pública."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def simular_prouni_elegibilidade(entrada: ProuniInput) -> ProuniResult:
        """Verifica elegibilidade ao ProUni sem coletar dados pessoais identificáveis."""
        return _simular_prouni_elegibilidade(entrada)

    @server.tool(
        name="consultar_ofertas_prouni",
        title="Consultar Ofertas e Cortes Históricos do ProUni",
        description=(
            "Consulta ofertas e notas de corte históricas multi-semestre do ProUni por UF "
            "(prouni-uf-v1, Zero-PII, piso 450.00, cascata AC → cotas PPI/PcD via cota_aplicavel, "
            "3 chamadas separadas, taxa de ocupação, prova própria, e-MEC/Enamed e Pé-de-Meia "
            "Licenciaturas apenas presencial). Retorna awaiting_snapshot antes do snapshot LAI."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def consultar_ofertas_prouni(entrada: ProuniOfertasInput) -> ProuniOfertasResult:
        """Consulta ofertas e cortes históricos do ProUni sem coletar dados pessoais."""
        return _consultar_prouni_ofertas(entrada)

    @server.tool(
        name="calcular_vestibular_seriado",
        title="Calcular Vestibular Seriado",
        description=(
            "Calcula escore ponderado acumulado e média mínima necessária nas etapas restantes "
            "de PAS-UnB, PISM-UFJF, SSA-UPE, Provão Paulista e PSC-UFAM."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def calcular_vestibular_seriado(entrada: SeriadoInput) -> SeriadoResult:
        """Calcula escore e meta para vestibulares seriados brasileiros."""
        return _calcular_vestibular_seriado(entrada)

    @server.tool(
        name="consultar_vagas_olimpicas",
        title="Consultar Vagas Olímpicas e Calendário",
        description=(
            "Lista universidades públicas que reservam vagas para medalhistas de olimpíadas "
            "científicas (OBMEP, OBI, OBF, OBM, ONHB, OBA, OBQ, OBB) e calendário 2027."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def consultar_vagas_olimpicas(entrada: OlimpiadasInput) -> OlimpiadasResult:
        """Consulta vagas olímpicas por olimpíada, medalha, UF e área."""
        return _consultar_vagas_olimpicas(entrada)

    @server.tool(
        name="calcular_cr_ira_e_jubilamento",
        title="Calcular CR/IRA, Escalas e Risco de Jubilamento",
        description=(
            "Converte índices entre 0-10, 0-100, menções UnB (SS-SR), conceitos A-F e GPA 4.0, "
            "estima média necessária nos próximos créditos e avalia risco de jubilamento."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def calcular_cr_ira_e_jubilamento(entrada: CrIraInput) -> CrIraResult:
        """Calcula CR/IRA normalizado e integralização sem dados pessoais."""
        return _calcular_cr_ira_e_jubilamento(entrada)

    @server.tool(
        name="avaliar_extensao_e_acc",
        title="Avaliar Extensão (10%) e Horas Complementares (ACC)",
        description=(
            "Verifica cumprimento do mínimo de 10% de extensão (Res. CNE/CES nº 7/2018) "
            "e aplica tetos por categoria nas horas complementares (ACC) da graduação."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def avaliar_extensao_e_acc(entrada: ExtensaoAccInput) -> ExtensaoAccResult:
        """Acompanha requisitos de extensão e ACC para colação de grau."""
        return _avaliar_extensao_e_acc(entrada)

    @server.tool(
        name="auditar_direitos_ies_privada",
        title="Auditar Direitos no Ensino Superior Privado",
        description=(
            "Audita retenção de documentos (Lei 9.870/1999), taxa de 1ª via de diploma "
            "(Port. MEC 1.095/2018), transferência ex officio (Lei 9.536/1997) e gera protocolo."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def auditar_direitos_ies_privada(entrada: IesPrivadaInput) -> IesPrivadaResult:
        """Verifica direitos estudantis em IES privadas com minuta Zero-PII."""
        return _auditar_direitos_ies_privada(entrada)

    @server.tool(
        name="gerar_e_validar_abnt",
        title="Gerar e Validar ABNT Offline",
        description=(
            "Gera referência ABNT NBR 6023:2018, valida citação conforme a atualização "
            "NBR 10520:2023 apenas em RAM e retorna checklist estrutural NBR 14724."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def gerar_e_validar_abnt(entrada: AbntReferenciaInput) -> AbntResult:
        """Formata referências e audita citações ABNT sem envio para servidores."""
        return _gerar_e_validar_abnt(entrada)

    @server.tool(
        name="avaliar_pos_graduacao_bolsas",
        title="Avaliar Bolsas de Pós-Graduação (CAPES/CNPq)",
        description=(
            "Avalia acúmulo de bolsa com atividade remunerada (Portaria CAPES nº 133/2023), "
            "valores vigentes e prorrogação mínima de 180 dias (Lei nº 14.925/2024)."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def avaliar_pos_graduacao_bolsas(entrada: PosBolsasInput) -> PosBolsasResult:
        """Consulta regras de pós-graduação sem dados pessoais."""
        return _avaliar_pos_graduacao_bolsas(entrada)

    @server.tool(
        name="consultar_catalogo_sucupira",
        title="Consultar Catálogo Sucupira / CAPES",
        description=(
            "Filtra PPGs de referência da Plataforma Sucupira/CAPES por UF, área de "
            "conhecimento, modalidade (acadêmico/profissional) e conceito CAPES (3 a 7)."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def consultar_catalogo_sucupira(entrada: SucupiraConsultaInput) -> SucupiraConsultaResult:
        """Consulta offline o catálogo curado de PPGs da CAPES."""
        return _consultar_catalogo_sucupira(entrada)

    @server.tool(
        name="estimar_tri_e_cronograma",
        title="Estimar Faixa TRI (ENEM) & Cronograma .ics",
        description=(
            "Estima faixas históricas TRI (mínima, mediana e máxima) por acertos nas "
            "4 áreas do ENEM, calcula média ponderada e gera cronograma semanal .ics com SM-2."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def estimar_tri_e_cronograma(entrada: TriCronogramaInput) -> TriCronogramaResult:
        """Estima faixas históricas TRI e monta grade semanal offline."""
        return _estimar_tri_e_cronograma(entrada)

    @server.tool(
        name="consultar_acessibilidade_provas",
        title="Consultar Acessibilidade em Provas",
        description=(
            "Retorna recursos de atendimento especializado garantidos em ENEM, vestibulares "
            "e concursos (LBI, lactantes Lei 13.872, sabatistas Lei 13.796 e nome social)."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def consultar_acessibilidade_provas(
        entrada: AcessibilidadeProvasInput,
    ) -> AcessibilidadeProvasResult:
        """Consulta direitos de acessibilidade em provas sem dados pessoais."""
        return _consultar_acessibilidade_provas(entrada)

    @server.tool(
        name="avaliar_creche_transporte_merenda",
        title="Avaliar Creche (Tema 548), PNATE & PNAE",
        description=(
            "Avalia direito imediato a vaga em creche/pré-escola (STF Tema 548), transporte "
            "escolar gratuito (LDB/PNATE) e merenda adaptada (PNAE) com protocolo pronto."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def avaliar_creche_transporte_merenda(
        entrada: CrecheTransporteInput,
    ) -> CrecheTransporteResult:
        """Avalia vaga em creche, transporte e merenda escolar sem dados pessoais."""
        return _avaliar_creche_transporte_merenda(entrada)

    @server.tool(
        name="estimar_tri_3pl_enem",
        title="Estimar Nota TRI 3PL (Não Oficial INEP) & Distratores ENEM",
        description=(
            "Estima nota TRI via EAP 3PL (não oficial INEP, D=1.0) sobre cadernos oficiais do ENEM "
            "2023-2025, coerência pedagógica, custo de incoerência e resumo de distratores "
            "(estritamente Zero-Copyright: zero enunciados ou alternativas textuais)."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def estimar_tri_3pl_enem(entrada: Tri3plEnemInput) -> Tri3plEnemResult:
        """Estima TRI EAP 3PL (não oficial INEP) e autópsia Zero-Copyright de cadernos ENEM."""
        return _estimar_tri_3pl_enem(entrada)

    @server.tool(
        name="diagnosticar_habilidades_enem",
        title="Diagnosticar Habilidades H1-H30 de Virada (GPS ENEM)",
        description=(
            "Identifica as habilidades H1-H30 com maior salto condicional de acerto entre a nota "
            "atual e a nota-alvo no ENEM (frequência empírica 2023-2025), curva de fadiga opcional "
            "e nota metodológica de viés de autosseleção Inglês vs. Espanhol."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def diagnosticar_habilidades_enem(entrada: HabilidadesEnemInput) -> HabilidadesEnemResult:
        """Diagnostica top habilidades H1-H30 de virada no ENEM sem dados pessoais."""
        return _diagnosticar_habilidades_enem_tool(entrada)

    @server.tool(
        name="consultar_percentil_enem",
        title="Consultar Percentil Real ENEM (BR/UF & Multi-ENEM)",
        description=(
            "Consulta percentil e 'Top X%' via ECDF empírica real do ENEM 2023-2025 (Brasil e UF, "
            "k-anonymity n >= 10) e compara força relativa da mesma nota entre edições Multi-ENEM."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def consultar_percentil_enem(entrada: PercentilEnemInput) -> PercentilEnemConsultaResult:
        """Consulta posição percentual Brasil/UF e comparativo Multi-ENEM 2023-2025."""
        return _consultar_percentil_enem_tool(entrada)

    @server.tool(
        name="estatisticas_redacao_enem",
        title="Estatísticas da Redação ENEM 2025 (AV1-AV4 & Nota Zero)",
        description=(
            "Retorna subjetividade de correção AV1-AV4 (|AV1 - AV2| > 80 pts, AV4 subconjunto não "
            "exclusivo de AV3), taxas reais de Nota Zero com os 3 denominadores explícitos e, "
            "quando C1-C5 são informadas, compara gargalos empíricos frente à faixa de referência."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def estatisticas_redacao_enem(
        entrada: EstatisticasRedacaoEnemInput,
    ) -> EstatisticasRedacaoEnemResult:
        """Retorna estatísticas agregadas, subjetividade e gargalos da Redação ENEM 2025."""
        return _estatisticas_redacao_enem(entrada)

    @server.tool(
        name="simular_enem_fora_sisu",
        title="Simular ENEM fora do SISU (USP, Unicamp e Unesp)",
        description=(
            "Simula notas ponderadas nos processos próprios fora do SISU (ENEM-USP/FUVEST, "
            "Enem-Unicamp/COMVEST e Unesp-Enem/VUNESP) com prazos, taxas, regras de modalidade "
            "(Unicamp exclusiva afirmativa e redação padronizada), melhor edição 2025/2026 na "
            "Unesp e guias extensíveis (UnB, UFPA e UERJ), sem inventar notas de corte."
        ),
        annotations=_READ_ONLY_ANNOTATIONS,
    )
    def simular_enem_fora_sisu(entrada: EnemProprioInput) -> EnemProprioResult:
        """Simula elegibilidade e médias ponderadas fora do SISU sem dados pessoais."""
        return _simular_enem_fora_sisu(entrada)

    return server


def run_stdio() -> None:
    """Inicia o servidor MCP no transporte stdio."""
    server = create_mcp_server()
    run_stdio_server(server)


def run_stdio_cli() -> None:
    """Entrypoint console_scripts dedicado (`estudante-br-mcp`)."""
    run_stdio()


if __name__ == "__main__":
    run_stdio()
