"""Interface de linha de comando (CLI Click) da plataforma estudante-br."""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Literal, cast

import click
from ecobr_core.mcp import format_validation_error
from pydantic import BaseModel, ValidationError

from estudante_br import __version__
from estudante_br.acesso.enem_proprio import (
    EnemProprioInput,
    simular_enem_fora_sisu,
)
from estudante_br.acesso.fies_simulador import FiesSimulacaoInput, simular_fies_financeiro
from estudante_br.acesso.olimpiadas import (
    MedalhaTipo,
    OlimpiadaSigla,
    OlimpiadasInput,
    consultar_vagas_olimpicas,
)
from estudante_br.acesso.prouni import (
    PerfilEscolarProuni,
    ProuniInput,
    simular_prouni_elegibilidade,
)
from estudante_br.acesso.seriados import (
    ProgramaSeriadoId,
    SeriadoInput,
    calcular_vestibular_seriado,
)
from estudante_br.basica import (
    AfastamentoLegalInput,
    CorteEtarioInput,
    CrecheTransporteInput,
    EscolaPrivadaInput,
    EtapaFrequencia,
    EtapaMaterial,
    FrequenciaInput,
    InclusaoAeeInput,
    Lei15100Input,
    MaterialEscolarInput,
    ModalidadeNem,
    MomentoEscolar,
    MotivoAfastamento,
    NovoEnsinoMedioInput,
    PublicoAee,
    SituacaoEscolaPrivada,
    TipoEscola,
    UnidadeFrequencia,
    ZonaResidencia,
    auditar_lista_material,
    avaliar_creche_transporte_merenda,
    avaliar_frequencia_multi_regra,
    calcular_corte_etario_e_vaga,
    conferir_carga_novo_ensino_medio,
    verificar_afastamento_legal,
    verificar_escola_privada,
    verificar_inclusao_aee,
    verificar_lei_15100_dispositivos,
)
from estudante_br.core.money import format_brl
from estudante_br.core.params import list_competencias, load_params
from estudante_br.core.snapshot import load_sisu_catalog, update_sisu_snapshot
from estudante_br.direitos.acessibilidade_provas import (
    AcessibilidadeProvasInput,
    CondicaoAtendimento,
    ExameTipo,
    consultar_acessibilidade_provas,
)
from estudante_br.direitos.aprendiz import AprendizInput, calcular_direitos_aprendiz
from estudante_br.direitos.estagio import EstagioInput, calcular_direitos_estagio
from estudante_br.direitos.meia_entrada import (
    MeiaEntradaInput,
    NivelEnsinoMeiaEntrada,
    consultar_meia_entrada_e_passe_livre,
)
from estudante_br.direitos.pnaes_bolsas import (
    PnaesBolsasInput,
    TipoBolsaOuVinculo,
    verificar_pnaes_e_acumulo_bolsas,
)
from estudante_br.eja import (
    AreaCode,
    CertificacaoEjaInput,
    RotasEjaInput,
    avaliar_certificacao_eja,
    orientar_rotas_eja,
)
from estudante_br.estudo import (
    AnoEnemCatalogo,
    CompetenciaCodigo,
    CompetenciaNivel,
    EstatisticasRedacaoEnemInput,
    FaixaRedacaoCode,
    HabilidadesEnemInput,
    PercentilEnemInput,
    ProvaPercentilCode,
    RedacaoEnemInput,
    Sm2RevisaoInput,
    Tri3plEnemInput,
    TriCronogramaInput,
    avaliar_rubrica_redacao_enem,
    calcular_revisao_sm2,
    consultar_percentil_enem_tool,
    diagnosticar_habilidades_enem_tool,
    estatisticas_redacao_enem,
    estimar_tri_3pl_enem,
    estimar_tri_e_cronograma,
    validate_pack_file,
)
from estudante_br.estudo.tri_3pl import AreaTriCode
from estudante_br.graduacao import (
    AbntReferenciaInput,
    CategoriaAcc,
    CrIraInput,
    EscalaNota,
    ExtensaoAccInput,
    GrupoAccInput,
    IesPrivadaInput,
    SituacaoIesPrivada,
    TipoIes,
    TipoObraAbnt,
    auditar_direitos_ies_privada,
    avaliar_extensao_e_acc,
    calcular_cr_ira_e_jubilamento,
    gerar_e_validar_abnt,
)
from estudante_br.mcp_server import run_stdio
from estudante_br.pos_graduacao import (
    AgenciaPos,
    AtividadeRemuneradaPos,
    ModalidadePpgFiltro,
    NivelBolsaPos,
    PosBolsasInput,
    SucupiraConsultaInput,
    avaliar_pos_graduacao_bolsas,
    consultar_catalogo_sucupira,
)
from estudante_br.sisu.cotas import CotasInput, classificar_cotas_sisu
from estudante_br.sisu.engine import (
    NotasEnemEdicao,
    SisuSimulacaoInput,
    simular_sisu_multi_enem,
)
from estudante_br.tecnico import (
    CotasTecnicoInput,
    PartiuIfInput,
    VestibulinhoEtecInput,
    calcular_vestibulinho_etec,
    classificar_cotas_tecnico,
    verificar_partiu_if,
)


def _dec_opt(raw: str | None) -> Decimal | None:
    if raw is None:
        return None
    try:
        return Decimal(raw.replace(",", "."))
    except InvalidOperation as exc:
        raise click.BadParameter(f"Valor numérico inválido: '{raw}'.") from exc


def _format_cli_error(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        from estudante_br.core.zero_pii import ESTUDANTE_ZERO_PII_POLICY

        return format_validation_error(exc, policy=ESTUDANTE_ZERO_PII_POLICY)
    return str(exc)


def _dec_req(raw: str) -> Decimal:
    val = _dec_opt(raw)
    if val is None:
        raise click.BadParameter("Valor obrigatório não informado.")
    return val


def _emit_model(model: BaseModel, as_json: bool, summary_lines: list[str]) -> None:
    if as_json:
        click.echo(model.model_dump_json(indent=2))
        return
    for line in summary_lines:
        click.echo(line)


def _parse_enem_spec(spec: str) -> NotasEnemEdicao:
    """Converte 'ANO:LC:CH:CN:MT:RED[:treineiro]' em NotasEnemEdicao."""
    parts = [p.strip() for p in spec.split(":")]
    if len(parts) not in {6, 7}:
        raise click.BadParameter(
            "Formato de --enem deve ser ANO:LC:CH:CN:MT:RED[:treineiro], "
            "ex.: 2026:650:660:640:720:880"
        )
    try:
        ano = int(parts[0])
    except ValueError as exc:
        raise click.BadParameter(f"Ano inválido em --enem: '{parts[0]}'.") from exc
    if ano not in {2024, 2025, 2026}:
        raise click.BadParameter(f"Ano ENEM inválido ({ano}); aceitos: 2024, 2025 ou 2026.")
    treineiro = len(parts) == 7 and parts[6].lower() in {"1", "true", "sim", "treineiro"}
    return NotasEnemEdicao(
        ano=cast(Literal[2024, 2025, 2026], ano),
        linguagens=_dec_req(parts[1]),
        humanas=_dec_req(parts[2]),
        natureza=_dec_req(parts[3]),
        matematica=_dec_req(parts[4]),
        redacao=_dec_req(parts[5]),
        treineiro=treineiro,
    )


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(version=__version__, prog_name="estudante-br")
def main() -> None:
    """estudante-br - Motor determinístico, 100% offline e zero-PII para estudantes."""


@main.command("sisu")
@click.option(
    "-e",
    "--enem",
    "enem_specs",
    multiple=True,
    help="Edição no formato ANO:LC:CH:CN:MT:RED[:treineiro] (até 3 edições).",
)
@click.option("--ano", type=click.Choice(["2024", "2025", "2026"]), default="2026")
@click.option("--lc", help="Linguagens (atalho de edição única).")
@click.option("--ch", help="Ciências Humanas (atalho de edição única).")
@click.option("--cn", help="Ciências da Natureza (atalho de edição única).")
@click.option("--mt", help="Matemática (atalho de edição única).")
@click.option("--red", help="Redação (atalho de edição única).")
@click.option("--treineiro", is_flag=True, help="Marca a edição única como treineiro.")
@click.option("--curso", default=None, help="Filtro textual no nome do curso.")
@click.option("--uf", default=None, help="Sigla da UF do campus (ex.: SP, MG, BA).")
@click.option("--municipio", default=None, help="Filtro textual no município.")
@click.option("--ies", default=None, help="Filtro textual na sigla ou nome da IES.")
@click.option(
    "--grau",
    type=click.Choice(
        [
            "Bacharelado",
            "Licenciatura",
            "Tecnológico",
            "Área Básica de Ingresso (ABI)",
        ]
    ),
    default=None,
)
@click.option(
    "--turno",
    type=click.Choice(["Matutino", "Vespertino", "Noturno", "Integral", "EaD"]),
    default=None,
)
@click.option("--modalidade", default=None, help="Código de modalidade (ex.: AC, LB_PPI).")
@click.option("--bonus-regional", is_flag=True, help="Simula bônus regional na AC.")
@click.option("--somente-elegiveis", is_flag=True, help="Oculta ofertas abaixo dos mínimos.")
@click.option(
    "--ocultar-alerta-regularidade",
    is_flag=True,
    help="Oculta cursos com CPC/ENADE/IGC 1 ou 2 em alerta (nunca oculta SC/sem conceito).",
)
@click.option("--limite", type=int, default=10, show_default=True)
@click.option("--competencia", default="2026-12", show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_sisu(
    enem_specs: tuple[str, ...],
    ano: str,
    lc: str | None,
    ch: str | None,
    cn: str | None,
    mt: str | None,
    red: str | None,
    treineiro: bool,
    curso: str | None,
    uf: str | None,
    municipio: str | None,
    ies: str | None,
    grau: Literal[
        "Bacharelado",
        "Licenciatura",
        "Tecnológico",
        "Área Básica de Ingresso (ABI)",
    ]
    | None,
    turno: Literal["Matutino", "Vespertino", "Noturno", "Integral", "EaD"] | None,
    modalidade: str | None,
    bonus_regional: bool,
    somente_elegiveis: bool,
    ocultar_alerta_regularidade: bool,
    limite: int,
    competencia: str,
    as_json: bool,
) -> None:
    """Simula SISU Multi-ENEM (melhor média entre 2024, 2025 e 2026) offline."""
    edicoes: list[NotasEnemEdicao] = [_parse_enem_spec(s) for s in enem_specs]
    if not edicoes:
        if lc is None or ch is None or cn is None or mt is None or red is None:
            raise click.UsageError(
                "Informe --enem ANO:LC:CH:CN:MT:RED ou todas as notas --lc --ch --cn --mt --red."
            )
        edicoes.append(
            NotasEnemEdicao(
                ano=cast(Literal[2024, 2025, 2026], int(ano)),
                linguagens=_dec_req(lc),
                humanas=_dec_req(ch),
                natureza=_dec_req(cn),
                matematica=_dec_req(mt),
                redacao=_dec_req(red),
                treineiro=treineiro,
            )
        )

    try:
        entrada = SisuSimulacaoInput(
            edicoes_enem=edicoes,
            curso_busca=curso,
            uf=uf,
            municipio_busca=municipio,
            ies_busca=ies,
            grau=grau,
            turno=turno,
            modalidade_codigo=modalidade,
            aplicar_bonus_regional=bonus_regional,
            somente_elegiveis=somente_elegiveis,
            ocultar_alerta_regularidade=ocultar_alerta_regularidade,
            limite=limite,
            competencia=competencia,
        )
        res = simular_sisu_multi_enem(entrada)
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"SISU Multi-ENEM ({res.competencia}) - Origem: {res.catalogo_origem}",
        f"Edições válidas: {res.edicoes_validas} | "
        f"Ofertas filtradas: {res.total_ofertas_filtradas}",
    ]
    for item in res.ofertas:
        top_mod = item.modalidades_avaliadas[0] if item.modalidades_avaliadas else None
        corte_info = (
            f"corte {top_mod.ultimo_corte_ano}: {top_mod.ultimo_corte_nota} "
            f"(margem {top_mod.margem_vs_ultimo_corte})"
            if top_mod and top_mod.ultimo_corte_nota is not None
            else "sem corte histórico"
        )
        emec = item.qualidade_emec
        if emec is not None:
            ind_parts = [
                f"IGC {emec.igc_faixa}" if emec.igc_faixa is not None else "IGC -",
                (
                    f"{'Enamed' if emec.enamed else 'ENADE'} {emec.enade_faixa}"
                    if emec.enade_faixa is not None
                    else "ENADE -"
                ),
                f"CPC {emec.cpc_faixa}" if emec.cpc_faixa is not None else "CPC -",
                f"[{emec.status_qualidade}]",
            ]
            emec_info = " | e-MEC: " + ", ".join(ind_parts)
        else:
            emec_info = ""
        lines.append(
            f"- {item.ies_sigla} ({item.uf}) | {item.curso} [{item.grau}/{item.turno}] | "
            f"melhor ENEM {item.melhor_edicao_ano}: {item.nota_ponderada_sem_bonus} | "
            f"{corte_info}{emec_info}"
        )
        if item.documentacao_ies:
            doc_summary = "; ".join(item.documentacao_ies)[:180]
            doc_line = f"  Documentação IES: {doc_summary}"
            if item.url_documentacao_ies:
                doc_line += f" ({item.url_documentacao_ies})"
            lines.append(doc_line)
    lines.append(f"Aviso legal: {res.aviso_legal}")
    _emit_model(res, as_json, lines)


@main.command("cotas")
@click.option("--escola-publica/--no-escola-publica", default=True, show_default=True)
@click.option("--comunitaria-campo", is_flag=True)
@click.option("--encceja-enem", is_flag=True)
@click.option("--idade", type=int, default=None)
@click.option("--escola-privada", is_flag=True)
@click.option("--renda", required=True, help="Renda familiar bruta mensal em R$.")
@click.option("--pessoas", type=int, default=1, show_default=True)
@click.option(
    "--ppi",
    type=click.Choice(["nenhum", "preto", "pardo", "indigena"]),
    default="nenhum",
    show_default=True,
)
@click.option("--quilombola", is_flag=True)
@click.option("--pcd", is_flag=True)
@click.option("--republica", is_flag=True)
@click.option("--cadunico", is_flag=True)
@click.option("--competencia", default="2026-12", show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_cotas(
    escola_publica: bool,
    comunitaria_campo: bool,
    encceja_enem: bool,
    idade: int | None,
    escola_privada: bool,
    renda: str,
    pessoas: int,
    ppi: Literal["nenhum", "preto", "pardo", "indigena"],
    quilombola: bool,
    pcd: bool,
    republica: bool,
    cadunico: bool,
    competencia: str,
    as_json: bool,
) -> None:
    """Classifica modalidades da Lei de Cotas (Lei nº 14.723/2023) e gera checklist."""
    try:
        entrada = CotasInput(
            escola_publica_integral=escola_publica,
            escola_comunitaria_campo_conveniada=comunitaria_campo,
            certificacao_encceja_enem=encceja_enem,
            idade=idade,
            cursou_escola_privada=escola_privada,
            renda_familiar_bruta_mensal=_dec_req(renda),
            pessoas_familia=pessoas,
            autodeclarado_ppi=ppi,
            quilombola=quilombola,
            pcd=pcd,
            mora_em_republica_ou_pensao=republica,
            possui_cadunico_atualizado=cadunico,
            competencia=competencia,
        )
        res = classificar_cotas_sisu(entrada)
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"Modalidade mais específica: {res.modalidade_mais_especifica}",
        f"Cascata elegível: {' -> '.join(res.modalidades_elegiveis_em_cascata)}",
        f"Renda per capita: {format_brl(res.renda_per_capita)} "
        f"(teto baixa renda: {format_brl(res.teto_baixa_renda)})",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("fies")
@click.option("--mensalidade", required=True, help="Mensalidade integral mensal em R$.")
@click.option("--semestres", type=int, default=8, show_default=True)
@click.option("--medicina", is_flag=True)
@click.option("--renda", required=True, help="Renda familiar bruta mensal em R$.")
@click.option("--pessoas", type=int, default=1, show_default=True)
@click.option("--cadunico", is_flag=True)
@click.option("--prouni-50", is_flag=True)
@click.option("--percentual", default=None, help="Percentual desejado (ex.: 0.80).")
@click.option("--nota-enem", default=None)
@click.option("--redacao", default=None)
@click.option("--ano-enem", type=int, default=None)
@click.option("--renda-pos-formatura", default=None)
@click.option("--competencia", default="2026-12", show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_fies(
    mensalidade: str,
    semestres: int,
    medicina: bool,
    renda: str,
    pessoas: int,
    cadunico: bool,
    prouni_50: bool,
    percentual: str | None,
    nota_enem: str | None,
    redacao: str | None,
    ano_enem: int | None,
    renda_pos_formatura: str | None,
    competencia: str,
    as_json: bool,
) -> None:
    """Simula FIES Regular, FIES Social, Compromisso FIES e ProUni 50%."""
    try:
        entrada = FiesSimulacaoInput(
            mensalidade_integral=_dec_req(mensalidade),
            semestres=semestres,
            medicina=medicina,
            renda_familiar_bruta_mensal=_dec_req(renda),
            pessoas_familia=pessoas,
            cadunico_ativo=cadunico,
            prouni_parcial_50=prouni_50,
            percentual_financiamento_desejado=_dec_opt(percentual),
            nota_media_enem=_dec_opt(nota_enem),
            nota_redacao_enem=_dec_opt(redacao),
            ano_enem=ano_enem,
            renda_esperada_pos_formatura=_dec_opt(renda_pos_formatura),
            competencia=competencia,
        )
        res = simular_fies_financeiro(entrada)
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"Modalidade FIES: {res.modalidade} | Elegível: {res.elegivel}",
        f"Valor financiado semestral: {format_brl(res.valor_financiado_semestral)} | "
        f"Saldo projetado: {format_brl(res.saldo_devedor_total_real)}",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("bolsas")
@click.option("--renda", required=True, help="Renda familiar bruta mensal em R$.")
@click.option("--pessoas", type=int, default=1, show_default=True)
@click.option("--federal/--nao-federal", default=True, show_default=True)
@click.option("--escola-publica-ou-bolsista-100", is_flag=True)
@click.option("--cotista", is_flag=True)
@click.option("--indigena-quilombola", is_flag=True)
@click.option("--pcd", is_flag=True)
@click.option("--carga-5h-ou-ept", is_flag=True)
@click.option(
    "--modalidade-curso",
    type=click.Choice(["presencial", "semipresencial", "ead"]),
    default="presencial",
    show_default=True,
)
@click.option(
    "-v",
    "--vinculo",
    "vinculos",
    multiple=True,
    type=click.Choice(
        [
            "pbp",
            "auxilio_pnaes",
            "pibic",
            "pibid",
            "residencia_pedagogica",
            "pe_de_meia_licenciaturas",
            "capes_pos",
            "estagio",
            "clt_geral",
            "clt_ies_ou_escola_parceira",
        ]
    ),
)
@click.option("--outros-auxilios", default="0", show_default=True)
@click.option("--bolsa-familia", is_flag=True)
@click.option("--bpc", is_flag=True)
@click.option("--competencia", default="2026-12", show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_bolsas(
    renda: str,
    pessoas: int,
    federal: bool,
    escola_publica_ou_bolsista_100: bool,
    cotista: bool,
    indigena_quilombola: bool,
    pcd: bool,
    carga_5h_ou_ept: bool,
    modalidade_curso: Literal["presencial", "semipresencial", "ead"],
    vinculos: tuple[TipoBolsaOuVinculo, ...],
    outros_auxilios: str,
    bolsa_familia: bool,
    bpc: bool,
    competencia: str,
    as_json: bool,
) -> None:
    """Analisa PNAES, Bolsa Permanência e compatibilidade de acúmulo de bolsas."""
    try:
        entrada = PnaesBolsasInput(
            renda_familiar_bruta_mensal=_dec_req(renda),
            pessoas_familia=pessoas,
            instituicao_federal=federal,
            escola_publica_ou_bolsista_100=escola_publica_ou_bolsista_100,
            cotista_lei_12711=cotista,
            indigena_ou_quilombola=indigena_quilombola,
            pcd=pcd,
            curso_carga_minima_5h_ou_ept=carga_5h_ou_ept,
            modalidade_curso=modalidade_curso,
            bolsas_e_vinculos=list(vinculos),
            valor_outros_auxilios_permanencia_mensal=_dec_req(outros_auxilios),
            familia_recebe_bolsa_familia=bolsa_familia,
            familia_recebe_bpc=bpc,
            competencia=competencia,
        )
        res = verificar_pnaes_e_acumulo_bolsas(entrada)
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    conflitos_proibidos = sum(1 for item in res.analise_acumulo if item.status == "proibido")
    lines = [
        f"PAE: {res.faixa_prioridade_pae} | PBP elegível: {res.elegivel_pbp}",
        f"Acúmulo válido: {res.acumulo_valido} | Conflitos proibidos: {conflitos_proibidos}",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("estagio")
@click.option(
    "--modalidade",
    type=click.Choice(["obrigatorio", "nao_obrigatorio"]),
    default="nao_obrigatorio",
    show_default=True,
)
@click.option(
    "--nivel",
    type=click.Choice(
        ["especial_ou_eja_ef", "medio_tecnico_superior", "alternancia_ppc_sem_aulas"]
    ),
    default="medio_tecnico_superior",
    show_default=True,
)
@click.option("--horas-dia", required=True)
@click.option("--horas-semana", required=True)
@click.option("--meses", type=int, default=6, show_default=True)
@click.option("--bolsa", default="0", show_default=True)
@click.option("--transporte", default="0", show_default=True)
@click.option("--pcd", is_flag=True)
@click.option("--sem-tce", is_flag=True)
@click.option("--sem-seguro", is_flag=True)
@click.option("--competencia", default="2026-12", show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_estagio(
    modalidade: Literal["obrigatorio", "nao_obrigatorio"],
    nivel: Literal["especial_ou_eja_ef", "medio_tecnico_superior", "alternancia_ppc_sem_aulas"],
    horas_dia: str,
    horas_semana: str,
    meses: int,
    bolsa: str,
    transporte: str,
    pcd: bool,
    sem_tce: bool,
    sem_seguro: bool,
    competencia: str,
    as_json: bool,
) -> None:
    """Calcula jornada, recesso remunerado e sinais de fraude na Lei do Estágio."""
    try:
        entrada = EstagioInput(
            modalidade=modalidade,
            nivel_ensino=nivel,
            horas_dia=_dec_req(horas_dia),
            horas_semana=_dec_req(horas_semana),
            meses_contrato=meses,
            bolsa_mensal=_dec_req(bolsa),
            auxilio_transporte_mensal=_dec_req(transporte),
            pcd=pcd,
            possui_tce_assinado_3_partes=not sem_tce,
            possui_seguro_acidentes=not sem_seguro,
            competencia=competencia,
        )
        res = calcular_direitos_estagio(entrada)
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"Jornada regular: {res.jornada_conforme} | Recesso devido: "
        f"{res.dias_recesso_total_acumulado} dias ({format_brl(res.valor_recesso_estimado)})",
        f"Risco vínculo CLT: {res.risco_vinculo_clt}",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("aprendiz")
@click.option("--idade", type=int, required=True)
@click.option("--pcd", is_flag=True)
@click.option("--fundamental-incompleto", is_flag=True)
@click.option("--horas-dia", required=True)
@click.option("--horas-semana", required=True)
@click.option("--salario-hora", default=None)
@click.option("--salario-mensal", default=None)
@click.option("--meses", type=int, default=12, show_default=True)
@click.option("--bpc", is_flag=True)
@click.option("--bolsa-familia", is_flag=True)
@click.option("--competencia", default="2026-12", show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_aprendiz(
    idade: int,
    pcd: bool,
    fundamental_incompleto: bool,
    horas_dia: str,
    horas_semana: str,
    salario_hora: str | None,
    salario_mensal: str | None,
    meses: int,
    bpc: bool,
    bolsa_familia: bool,
    competencia: str,
    as_json: bool,
) -> None:
    """Calcula salário-hora mínimo, FGTS 2% e impactos BPC/Bolsa Família do Jovem Aprendiz."""
    try:
        entrada = AprendizInput(
            idade=idade,
            pcd=pcd,
            concluiu_ensino_fundamental=not fundamental_incompleto,
            horas_dia=_dec_req(horas_dia),
            horas_semana=_dec_req(horas_semana),
            salario_hora_informado=_dec_opt(salario_hora),
            salario_mensal_informado=_dec_opt(salario_mensal),
            meses_contrato=meses,
            familia_recebe_bpc=bpc,
            familia_recebe_bolsa_familia=bolsa_familia,
            competencia=competencia,
        )
        res = calcular_direitos_aprendiz(entrada)
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"Elegível: {res.elegivel} | Jornada regular: {res.jornada_conforme}",
        f"Piso mensal estimado: {format_brl(res.salario_mensal_piso_estimado)} | "
        f"FGTS 2%/mês: {format_brl(res.fgts_mensal_estimado)}",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("meia-entrada")
@click.option(
    "--nivel",
    type=click.Choice(
        [
            "infantil",
            "fundamental",
            "medio",
            "tecnico",
            "graduacao",
            "pos_graduacao",
            "curso_livre_ou_idiomas",
            "pre_vestibular_isolado",
            "nao_estudante",
        ]
    ),
    default="graduacao",
    show_default=True,
)
@click.option(
    "--modalidade",
    type=click.Choice(["presencial", "ead", "nao_aplicavel"]),
    default="presencial",
    show_default=True,
)
@click.option("--sem-matricula", is_flag=True)
@click.option("--idade", type=int, required=True)
@click.option("--cadunico", is_flag=True)
@click.option("--renda-total", default=None)
@click.option("--pcd", is_flag=True)
@click.option("--uf", default=None)
@click.option("--competencia", default="2026-12", show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_meia_entrada(
    nivel: NivelEnsinoMeiaEntrada,
    modalidade: Literal["presencial", "ead", "nao_aplicavel"],
    sem_matricula: bool,
    idade: int,
    cadunico: bool,
    renda_total: str | None,
    pcd: bool,
    uf: str | None,
    competencia: str,
    as_json: bool,
) -> None:
    """Consulta Meia-Entrada (CIE/DNE), ID Jovem e Passe Livre local por UF."""
    try:
        entrada = MeiaEntradaInput(
            nivel_ensino=nivel,
            modalidade_ensino=modalidade,
            matricula_ativa=not sem_matricula,
            idade=idade,
            cadunico_ativo=cadunico,
            renda_familiar_total_mensal=_dec_opt(renda_total),
            pcd=pcd,
            uf=uf,
            competencia=competencia,
        )
        res = consultar_meia_entrada_e_passe_livre(entrada)
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"CIE/DNE: {res.direito_meia_entrada_estudante} | "
        f"ID Jovem: {res.direito_meia_entrada_id_jovem}",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


def _narrow_ppi(val: str) -> Literal["nenhum", "preto", "pardo", "indigena"]:
    mapping: dict[str, Literal["nenhum", "preto", "pardo", "indigena"]] = {
        "nenhum": "nenhum",
        "preto": "preto",
        "pardo": "pardo",
        "indigena": "indigena",
    }
    return mapping[val]


@main.command("cotas-tecnico")
@click.option(
    "--fundamental-publico/--no-fundamental-publico",
    default=True,
    help="Cursou integralmente o fundamental em escola pública.",
)
@click.option(
    "--comunitaria-campo",
    is_flag=True,
    help="Escola comunitária do campo conveniada (Lei 14.945/2024).",
)
@click.option(
    "--encceja-fundamental",
    is_flag=True,
    help="Concluiu o fundamental via ENCCEJA.",
)
@click.option("--idade", type=int, default=None, help="Idade do estudante.")
@click.option(
    "--menor-18/--maior-18",
    "menor_18",
    default=True,
    help="Estudante menor de 18 anos (checklist de responsável legal).",
)
@click.option(
    "--fundamental-privado",
    is_flag=True,
    help="Cursou qualquer parte do fundamental em escola privada.",
)
@click.option("--renda", required=True, help="Renda familiar bruta mensal (ex.: 2000).")
@click.option("--pessoas", required=True, type=int, help="Pessoas na família.")
@click.option(
    "--ppi",
    type=click.Choice(["nenhum", "preto", "pardo", "indigena"]),
    default="nenhum",
)
@click.option("--quilombola", is_flag=True)
@click.option("--pcd", is_flag=True)
@click.option("--cadunico", is_flag=True)
@click.option(
    "--modalidade",
    type=click.Choice(["integrado", "concomitante", "subsequente", "proeja"]),
    default="integrado",
)
@click.option("--competencia", default="2026-12")
@click.option("--json", "as_json", is_flag=True)
def cmd_cotas_tecnico(
    fundamental_publico: bool,
    comunitaria_campo: bool,
    encceja_fundamental: bool,
    idade: int | None,
    menor_18: bool,
    fundamental_privado: bool,
    renda: str,
    pessoas: int,
    ppi: str,
    quilombola: bool,
    pcd: bool,
    cadunico: bool,
    modalidade: str,
    competencia: str,
    as_json: bool,
) -> None:
    """Elegibilidade a cotas da Lei 14.723/2023 nos Institutos Federais."""
    mod_map: dict[str, Literal["integrado", "concomitante", "subsequente", "proeja"]] = {
        "integrado": "integrado",
        "concomitante": "concomitante",
        "subsequente": "subsequente",
        "proeja": "proeja",
    }
    res = classificar_cotas_tecnico(
        CotasTecnicoInput(
            fundamental_publico_integral=fundamental_publico and not fundamental_privado,
            escola_comunitaria_campo_conveniada=comunitaria_campo,
            certificacao_encceja_fundamental=encceja_fundamental,
            idade=idade,
            estudante_menor_de_18=menor_18,
            cursou_fundamental_privado=fundamental_privado,
            renda_familiar_bruta_mensal=_dec_req(renda),
            pessoas_familia=pessoas,
            autodeclarado_ppi=_narrow_ppi(ppi),
            quilombola=quilombola,
            pcd=pcd,
            possui_cadunico_atualizado=cadunico,
            modalidade_tecnico=mod_map[modalidade],
            competencia=competencia,
        )
    )
    lines = [
        f"Elegível cotas IF: {res.atende_criterio_escola} | "
        f"Modalidade: {res.modalidade_mais_especifica}",
        f"Renda per capita: R$ {res.renda_per_capita} (teto R$ {res.teto_baixa_renda})",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("partiu-if")
@click.option(
    "--matriculado-9-publica/--nao-matriculado-9-publica",
    "matriculado_9_ano",
    default=True,
    help="Matriculado no 9o ano do Ensino Fundamental em escola pública.",
)
@click.option(
    "--fundamental-publico/--fundamental-privado",
    default=True,
    help="Cursou integralmente o fundamental em escola pública.",
)
@click.option("--renda", required=True, help="Renda familiar bruta mensal.")
@click.option("--pessoas", required=True, type=int, help="Pessoas na família.")
@click.option(
    "--ppi",
    type=click.Choice(["nenhum", "preto", "pardo", "indigena"]),
    default="nenhum",
)
@click.option("--quilombola", is_flag=True)
@click.option("--pcd", is_flag=True)
@click.option("--cadunico", is_flag=True)
@click.option("--competencia", default="2026-12")
@click.option("--json", "as_json", is_flag=True)
def cmd_partiu_if(
    matriculado_9_ano: bool,
    fundamental_publico: bool,
    renda: str,
    pessoas: int,
    ppi: str,
    quilombola: bool,
    pcd: bool,
    cadunico: bool,
    competencia: str,
    as_json: bool,
) -> None:
    """Elegibilidade e auxílio do Programa Partiu IF (Portaria MEC 1.169/2024)."""
    res = verificar_partiu_if(
        PartiuIfInput(
            matriculado_9_ano_publica=matriculado_9_ano,
            fundamental_integral_escola_publica=fundamental_publico,
            renda_familiar_bruta_mensal=_dec_req(renda),
            pessoas_familia=pessoas,
            autodeclarado_ppi=_narrow_ppi(ppi),
            quilombola=quilombola,
            pcd=pcd,
            possui_cadunico_atualizado=cadunico,
            competencia=competencia,
        )
    )
    lines = [
        f"Situação Partiu IF: {res.situacao} | Ajuda de custo: R$ {res.ajuda_custo_mensal}",
        f"Parcelas: {res.duracao_meses} meses | Total est.: R$ {res.valor_total_estimado}",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("etec")
@click.option("--acertos", required=True, type=int, help="Quantidade de acertos na prova.")
@click.option("--total-questoes", type=int, default=50, help="Total de questões válidas.")
@click.option(
    "--modalidade",
    type=click.Choice(["ensino_medio_integrado", "tecnico_modular", "especializacao_tecnica"]),
    default="ensino_medio_integrado",
)
@click.option("--afrodescendente", is_flag=True, help="Bônus de +3% afrodescendente.")
@click.option(
    "--escola-publica",
    is_flag=True,
    help="Bônus de +10% escolaridade pública integral (6o ao 9o ano).",
)
@click.option("--aptidao", default=None, help="Nota da prova de aptidão (0 a 100), se houver.")
@click.option("--pcd", is_flag=True, help="Reserva de vagas PcD.")
@click.option("--vagas", type=int, default=40, help="Vagas da turma para estimativa de reserva.")
@click.option("--uf", default="SP", help="UF para referências de redes técnicas.")
@click.option("--competencia", default="2026-12")
@click.option("--json", "as_json", is_flag=True)
def cmd_etec(
    acertos: int,
    total_questoes: int,
    modalidade: str,
    afrodescendente: bool,
    escola_publica: bool,
    aptidao: str | None,
    pcd: bool,
    vagas: int,
    uf: str | None,
    competencia: str,
    as_json: bool,
) -> None:
    """Nota do Vestibulinho ETEC-SP (acréscimos 3%/10%) e guias estaduais."""
    mod_map: dict[
        str,
        Literal["ensino_medio_integrado", "tecnico_modular", "especializacao_tecnica"],
    ] = {
        "ensino_medio_integrado": "ensino_medio_integrado",
        "tecnico_modular": "tecnico_modular",
        "especializacao_tecnica": "especializacao_tecnica",
    }
    res = calcular_vestibulinho_etec(
        VestibulinhoEtecInput(
            acertos=acertos,
            total_questoes=total_questoes,
            modalidade_curso=mod_map[modalidade],
            afrodescendente=afrodescendente,
            escolaridade_publica_fundamental_6_ao_9=escola_publica,
            nota_prova_aptidao=_dec_opt(aptidao),
            pcd=pcd,
            vagas_turma=vagas,
            uf_referencia=uf,
            competencia=competencia,
        )
    )
    lines = [
        f"Nota base: {res.nota_base} | Fator: {res.fator_multiplicador} | "
        f"Nota final: {res.nota_final}",
        f"Vagas PcD estimadas: {res.vagas_reservadas_pcd_turma} de {vagas}",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("catalogo-tecnico")
@click.option("--uf", default=None, help="Sigla da UF (ex.: SP, MG, DF).")
@click.option("--municipio", default=None, help="Filtro textual por município.")
@click.option("--escola", default=None, help="Filtro textual por escola/campus (IF, CEFET, ETEC).")
@click.option("--curso", default=None, help="Filtro textual por nome do curso CNCT.")
@click.option("--eixo", default=None, help="Filtro textual por eixo tecnológico do CNCT.")
@click.option(
    "--rede",
    type=click.Choice(["todas", "federal", "etec", "estadual", "municipal"]),
    default="todas",
    show_default=True,
)
@click.option(
    "--modalidade",
    type=click.Choice(["todas", "integrado", "concomitante", "subsequente", "proeja", "normal"]),
    default="todas",
    show_default=True,
)
@click.option("--limite", type=int, default=20, show_default=True)
@click.option(
    "--catalog",
    type=click.Path(path_type=Path, exists=True, dir_okay=False),
    default=None,
    help="Caminho alternativo para tecnico-catalog.json.gz.",
)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_catalogo_tecnico(
    uf: str | None,
    municipio: str | None,
    escola: str | None,
    curso: str | None,
    eixo: str | None,
    rede: str,
    modalidade: str,
    limite: int,
    catalog: Path | None,
    as_json: bool,
) -> None:
    """Consulta offline o catálogo Técnico Público, Rede Federal, ETEC e CNCT."""
    from estudante_br.tecnico import (
        CatalogoTecnicoInput,
        ModalidadeTecnicaFiltro,
        RedeTecnicaFiltro,
        consultar_catalogo_tecnico,
    )

    try:
        entrada = CatalogoTecnicoInput(
            uf=uf,
            municipio_busca=municipio,
            escola_busca=escola,
            curso_busca=curso,
            eixo_busca=eixo,
            rede=cast(RedeTecnicaFiltro, rede),
            modalidade=cast(ModalidadeTecnicaFiltro, modalidade),
            limite=limite,
        )
        res = consultar_catalogo_tecnico(entrada, catalog_path=catalog)
    except (ValidationError, ValueError, FileNotFoundError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"Catálogo Técnico ({res.ano_censo}) - Origem: {res.origem_catalogo} | "
        f"Ofertas filtradas: {res.total_ofertas_filtradas}",
    ]
    for item in res.ofertas:
        dem = (
            f" | demanda ETEC ref.: {item.demanda_etec_referencia} ({item.demanda_etec_periodo})"
            if item.demanda_etec_referencia
            else ""
        )
        mods = ", ".join(item.modalidades) or "-"
        lines.append(
            f"- [{item.rede.upper()}] {item.escola} ({item.municipio}/{item.uf}) | "
            f"{item.curso} ({item.eixo_tecnologico}) | {mods} | "
            f"CNCT {item.carga_horaria_minima_cnct}h ({item.conselho_classe}){dem}"
        )
    lines.append(f"Aviso legal: {res.aviso_legal}")
    _emit_model(res, as_json, lines)


@main.command("escolas")
@click.option("--uf", required=True, help="Sigla da UF (ex.: DF, SP, MG) do shard estadual.")
@click.option("--municipio", default=None, help="Filtro textual por município.")
@click.option("--termo", default=None, help="Busca por nome da escola, bairro ou código INEP.")
@click.option(
    "--rede",
    type=click.Choice(["todas", "federal", "estadual", "municipal", "privada"]),
    default="todas",
    show_default=True,
)
@click.option(
    "--etapa",
    type=click.Choice(
        [
            "todas",
            "creche",
            "pre_escola",
            "fund_ai",
            "fund_af",
            "medio",
            "eja",
            "profissional",
            "especial",
            "noturno",
            "integral",
        ]
    ),
    default="todas",
    show_default=True,
)
@click.option(
    "--localizacao",
    type=click.Choice(["todas", "urbana", "rural"]),
    default="todas",
    show_default=True,
)
@click.option("--aee", is_flag=True, help="Filtrar escolas com sala de AEE.")
@click.option("--acessibilidade", is_flag=True, help="Filtrar escolas com acessibilidade física.")
@click.option("--biblioteca", is_flag=True, help="Filtrar escolas com biblioteca/leitura.")
@click.option("--internet", is_flag=True, help="Filtrar escolas com internet para alunos.")
@click.option("--quadra", is_flag=True, help="Filtrar escolas com quadra de esportes.")
@click.option(
    "--apoio-psicossocial",
    is_flag=True,
    help="Psicólogo ou assistente social escolar (Lei 13.935/2019).",
)
@click.option("--com-ideb", is_flag=True, help="Apenas escolas com IDEB observado divulgado.")
@click.option(
    "--ordenar-por",
    type=click.Choice(["relevancia", "ideb_em", "ideb_af", "ideb_ai", "matriculas", "nome"]),
    default="relevancia",
    show_default=True,
)
@click.option("--limite", type=int, default=20, show_default=True)
@click.option(
    "--catalog",
    type=click.Path(path_type=Path, exists=True, dir_okay=False),
    default=None,
    help="Caminho alternativo para o shard escolas-{UF}.json.gz.",
)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_escolas(
    uf: str,
    municipio: str | None,
    termo: str | None,
    rede: str,
    etapa: str,
    localizacao: str,
    aee: bool,
    acessibilidade: bool,
    biblioteca: bool,
    internet: bool,
    quadra: bool,
    apoio_psicossocial: bool,
    com_ideb: bool,
    ordenar_por: str,
    limite: int,
    catalog: Path | None,
    as_json: bool,
) -> None:
    """Busca offline escolas de Educação Básica (Censo Escolar + IDEB) por UF."""
    from estudante_br.basica import (
        EscolasBuscaInput,
        EtapaEscolaFiltro,
        LocalizacaoFiltro,
        OrdenacaoEscola,
        RedeEscolaFiltro,
        buscar_escolas_basica,
    )

    uf_norm = uf.strip().upper()
    try:
        entrada = EscolasBuscaInput(
            uf=uf_norm,
            municipio_busca=municipio,
            termo_busca=termo,
            rede=cast(RedeEscolaFiltro, rede),
            etapa=cast(EtapaEscolaFiltro, etapa),
            localizacao=cast(LocalizacaoFiltro, localizacao),
            apenas_aee=aee,
            apenas_acessibilidade=acessibilidade,
            apenas_biblioteca=biblioteca,
            apenas_internet_alunos=internet,
            apenas_quadra=quadra,
            apenas_apoio_psicossocial=apoio_psicossocial,
            apenas_com_ideb=com_ideb,
            ordenar_por=cast(OrdenacaoEscola, ordenar_por),
            limite=limite,
        )
        res = buscar_escolas_basica(entrada, catalog_path=catalog)
    except FileNotFoundError as exc:
        raise click.ClickException(
            f"Shard de escolas de {uf_norm} não encontrado localmente. "
            f"Baixe sob demanda com: estudante-br update-data --catalog escolas --uf {uf_norm}"
        ) from exc
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"Escolas Básicas {res.uf} (Censo {res.ano_censo} / IDEB {res.ano_ideb}) - "
        f"Origem: {res.origem_catalogo} | Filtradas: {res.total_escolas_filtradas} "
        f"de {res.total_escolas_uf} | ENEM no shard: {res.enem_disponivel_no_shard} "
        f"({res.total_com_enem} com ENEM)"
    ]
    for esc in res.escolas:
        ideb_parts = []
        if esc.ideb_ai_2025 is not None:
            ideb_parts.append(f"AI {esc.ideb_ai_2025}")
        if esc.ideb_af_2025 is not None:
            ideb_parts.append(f"AF {esc.ideb_af_2025}")
        if esc.ideb_em_2025 is not None:
            ideb_parts.append(f"EM {esc.ideb_em_2025}")
        ideb_str = ", ".join(ideb_parts) if ideb_parts else "sem IDEB divulgado"
        bairro_str = f" - {esc.bairro}" if esc.bairro else ""
        enem_info = f" | ENEM: {esc.enem_status}"
        if esc.enem_status == "disponivel" and esc.enem_anos:
            latest_yr = max(esc.enem_anos.keys())
            yr_data = esc.enem_anos[latest_yr]
            red_txt = f"RED P50 {yr_data.red.p50}" if yr_data.red is not None else "RED -"
            enem_info = f" | ENEM {latest_yr}: 4obj P50 {yr_data.media_4obj}, {red_txt}"
            if esc.enem_delta_pares is not None:
                enem_info += f" | Delta pares: {esc.enem_delta_pares.resumo}"
        lines.append(
            f"- [{esc.rede.upper()}/{esc.localizacao}] {esc.escola} "
            f"({esc.municipio}{bairro_str}/{esc.uf}) | INEP {esc.co_entidade} | "
            f"Matrículas {esc.matriculas_basica} | IDEB 2025: {ideb_str}{enem_info}"
        )
    for alerta in res.alertas:
        lines.append(f"Alerta: {alerta}")
    lines.append(f"Aviso legal: {res.aviso_legal}")
    _emit_model(res, as_json, lines)


@main.command("certificacao")
@click.option(
    "--exame",
    type=click.Choice(["encceja_fundamental", "encceja_medio", "enem_medio"]),
    default="encceja_medio",
)
@click.option("--idade", required=True, type=int, help="Idade na data da primeira prova.")
@click.option(
    "--indicou-certificacao/--nao-indicou-certificacao",
    default=True,
    help="Indicou opção de certificação na inscrição (ENEM).",
)
@click.option("--lc", "--linguagens", "linguagens", default=None, help="Nota em Linguagens.")
@click.option("--ch", "--humanas", "humanas", default=None, help="Nota em Ciências Humanas.")
@click.option("--cn", "--natureza", "natureza", default=None, help="Nota em Ciências da Natureza.")
@click.option("--mt", "--matematica", "matematica", default=None, help="Nota em Matemática.")
@click.option("--red", "--redacao", "redacao", default=None, help="Nota na Redação.")
@click.option(
    "--eliminada",
    "areas_eliminadas",
    multiple=True,
    type=click.Choice(["linguagens", "humanas", "natureza", "matematica"]),
    help="Área já eliminada em edição anterior (pode repetir).",
)
@click.option("--uf", default=None, help="UF da certificação (ex.: SP, DF).")
@click.option("--competencia", default="2026-12")
@click.option("--json", "as_json", is_flag=True)
def cmd_certificacao(
    exame: str,
    idade: int,
    indicou_certificacao: bool,
    linguagens: str | None,
    humanas: str | None,
    natureza: str | None,
    matematica: str | None,
    redacao: str | None,
    areas_eliminadas: tuple[str, ...],
    uf: str | None,
    competencia: str,
    as_json: bool,
) -> None:
    """Certificação EJA via ENCCEJA e retorno do ENEM (Portaria INEP 179/2025)."""
    exame_map: dict[str, Literal["encceja_fundamental", "encceja_medio", "enem_medio"]] = {
        "encceja_fundamental": "encceja_fundamental",
        "encceja_medio": "encceja_medio",
        "enem_medio": "enem_medio",
    }
    area_map: dict[str, AreaCode] = {
        "linguagens": "linguagens",
        "humanas": "humanas",
        "natureza": "natureza",
        "matematica": "matematica",
    }
    res = avaliar_certificacao_eja(
        CertificacaoEjaInput(
            exame=exame_map[exame],
            idade_data_primeira_prova=idade,
            indicou_certificacao_inscricao=indicou_certificacao,
            nota_linguagens=_dec_opt(linguagens),
            nota_humanas=_dec_opt(humanas),
            nota_natureza=_dec_opt(natureza),
            nota_matematica=_dec_opt(matematica),
            nota_redacao=_dec_opt(redacao),
            areas_ja_eliminadas=[area_map[a] for a in areas_eliminadas],
            uf=uf,
            competencia=competencia,
        )
    )
    lines = [
        f"Status: {res.status_geral} | Etapa: {res.etapa_certificada}",
        f"Parciais: {', '.join(res.areas_para_declaracao_parcial) or 'nenhuma'}",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("rotas-eja")
@click.option("--idade", required=True, type=int, help="Idade atual.")
@click.option(
    "--escolaridade",
    type=click.Choice(
        [
            "fundamental_incompleto",
            "fundamental_completo",
            "medio_incompleto",
            "medio_completo",
        ]
    ),
    required=True,
)
@click.option("--tecnico", is_flag=True, help="Deseja cursar Ensino Médio integrado a técnico.")
@click.option("--trabalha", is_flag=True, help="Trabalha ou sem disponibilidade diurna.")
@click.option("--cadunico", is_flag=True, help="Família com CadÚnico ativo.")
@click.option("--uf", default=None, help="UF de residência.")
@click.option("--competencia", default="2026-12")
@click.option("--json", "as_json", is_flag=True)
def cmd_rotas_eja(
    idade: int,
    escolaridade: str,
    tecnico: bool,
    trabalha: bool,
    cadunico: bool,
    uf: str | None,
    competencia: str,
    as_json: bool,
) -> None:
    """Rotas EJA, PROEJA e Pé-de-Meia EJA (LDB arts. 37-38 e Lei 14.818/2024)."""
    esc_map: dict[
        str,
        Literal[
            "fundamental_incompleto",
            "fundamental_completo",
            "medio_incompleto",
            "medio_completo",
        ],
    ] = {
        "fundamental_incompleto": "fundamental_incompleto",
        "fundamental_completo": "fundamental_completo",
        "medio_incompleto": "medio_incompleto",
        "medio_completo": "medio_completo",
    }
    res = orientar_rotas_eja(
        RotasEjaInput(
            idade=idade,
            escolaridade_atual=esc_map[escolaridade],
            deseja_curso_tecnico=tecnico,
            trabalha_ou_sem_tempo_diurno=trabalha,
            cadunico_ativo=cadunico,
            uf=uf,
            competencia=competencia,
        )
    )
    top = res.rotas_recomendadas[0].codigo if res.rotas_recomendadas else "nenhuma"
    lines = [
        f"Rota principal: {top} | Pé-de-Meia EJA potencial: {res.potencial_pe_de_meia_eja}",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("frequencia")
@click.option(
    "--etapa",
    type=click.Choice(["pre_escola", "fundamental", "medio", "eja_medio", "tecnico_integrado"]),
    default="medio",
)
@click.option("--unidade", type=click.Choice(["aulas", "dias", "horas"]), default="aulas")
@click.option("--total", required=True, help="Total de aulas, dias ou horas previstas.")
@click.option("--faltas", default="0", help="Faltas acumuladas.")
@click.option("--amparadas", default="0", help="Faltas cobertas por afastamento legal.")
@click.option("--pe-de-meia", is_flag=True, help="Recebe Pé-de-Meia (exige 80%).")
@click.option("--bolsa-familia", is_flag=True, help="Família no Bolsa Família.")
@click.option("--idade", type=int, default=None, help="Idade do estudante.")
@click.option("--partiu-if", is_flag=True, help="Participa do Programa Partiu IF (75%).")
@click.option("--competencia", default="2026-12")
@click.option("--json", "as_json", is_flag=True)
def cmd_frequencia(
    etapa: str,
    unidade: str,
    total: str,
    faltas: str,
    amparadas: str,
    pe_de_meia: bool,
    bolsa_familia: bool,
    idade: int | None,
    partiu_if: bool,
    competencia: str,
    as_json: bool,
) -> None:
    """Frequência escolar multi-regra (60%, 75% LDB e 80% Pé-de-Meia)."""
    res = avaliar_frequencia_multi_regra(
        FrequenciaInput(
            etapa=cast(EtapaFrequencia, etapa),
            unidade=cast(UnidadeFrequencia, unidade),
            total_previsto=_dec_req(total),
            faltas_acumuladas=_dec_req(faltas),
            faltas_amparadas_lei=_dec_req(amparadas),
            recebe_pe_de_meia=pe_de_meia,
            recebe_bolsa_familia=bolsa_familia,
            idade_estudante=idade,
            participa_partiu_if=partiu_if,
            competencia=competencia,
        )
    )
    lines = [
        f"Frequência apurada: {res.frequencia_atual_pct}% | Situação: {res.situacao_geral}",
        f"Pisos -> 60%: {res.atende_60} | 75%: {res.atende_75} | 80%: {res.atende_80}",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("afastamento")
@click.option(
    "--motivo",
    type=click.Choice(["saude_exercicios_domiciliares", "gestante", "guarda_religiosa"]),
    required=True,
)
@click.option("--mes-gestacao", type=int, default=None, help="Mês gestacional (1 a 9).")
@click.option("--atestado/--sem-atestado", default=True)
@click.option("--publica/--privada", default=True)
@click.option("--competencia", default="2026-12")
@click.option("--json", "as_json", is_flag=True)
def cmd_afastamento(
    motivo: str,
    mes_gestacao: int | None,
    atestado: bool,
    publica: bool,
    competencia: str,
    as_json: bool,
) -> None:
    """Afastamentos legais amparados (DL 1.044/69, Gestante Lei 6.202 e Guarda Religiosa)."""
    res = verificar_afastamento_legal(
        AfastamentoLegalInput(
            motivo=cast(MotivoAfastamento, motivo),
            mes_gestacao=mes_gestacao,
            possui_atestado_ou_declaracao=atestado,
            instituicao_publica=publica,
            competencia=competencia,
        )
    )
    lines = [
        f"Motivo: {res.motivo} | Exige CID no atestado: {res.exige_cid_no_atestado}",
        f"Taxa de 2ª chamada proibida: {res.cobrar_taxa_segunda_chamada_proibido}",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("novo-em")
@click.option(
    "--modalidade",
    type=click.Choice(["regular", "tecnico_integrado"]),
    default="regular",
)
@click.option("--fgb", required=True, type=int, help="Horas de Formação Geral Básica nos 3 anos.")
@click.option("--itinerario", required=True, type=int, help="Horas de itinerários ou técnico.")
@click.option("--cnct", type=int, default=None, help="Carga mínima CNCT do curso técnico.")
@click.option("--competencia", default="2026-12")
@click.option("--json", "as_json", is_flag=True)
def cmd_novo_em(
    modalidade: str,
    fgb: int,
    itinerario: int,
    cnct: int | None,
    competencia: str,
    as_json: bool,
) -> None:
    """Conferência de carga horária do Novo Ensino Médio (Lei nº 14.945/2024)."""
    res = conferir_carga_novo_ensino_medio(
        NovoEnsinoMedioInput(
            modalidade=cast(ModalidadeNem, modalidade),
            horas_fgb_ofertadas=fgb,
            horas_itinerario_ou_tecnico_ofertadas=itinerario,
            curso_tecnico_cnct_horas=cnct,
            competencia=competencia,
        )
    )
    lines = [
        f"Conforme Lei 14.945: {res.conforme_lei_14945} | Total: {res.total_ofertado}h/"
        f"{res.total_minimo_exigido}h",
        f"FGB mínima exigida: {res.fgb_minima_exigida}h",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("corte-etario")
@click.option("--ano-nascimento", required=True, type=int, help="Apenas o ano de nascimento.")
@click.option("--ate-31-marco/--apos-31-marco", default=True)
@click.option("--ano-letivo", type=int, default=2027)
@click.option("--transferencia", is_flag=True, help="Já cursava etapa anterior.")
@click.option("--transporte", is_flag=True, help="Necessita transporte escolar gratuito.")
@click.option("--vaga-negada", is_flag=True, help="Vaga negada ou fila sem atendimento.")
@click.option("--competencia", default="2026-12")
@click.option("--json", "as_json", is_flag=True)
def cmd_corte_etario(
    ano_nascimento: int,
    ate_31_marco: bool,
    ano_letivo: int,
    transferencia: bool,
    transporte: bool,
    vaga_negada: bool,
    competencia: str,
    as_json: bool,
) -> None:
    """Corte etário de 31/03 (Res. CNE/CEB 2/2018) e direito à vaga (STF Tema 548)."""
    res = calcular_corte_etario_e_vaga(
        CorteEtarioInput(
            ano_nascimento=ano_nascimento,
            aniversario_ate_31_marco=ate_31_marco,
            ano_letivo_alvo=ano_letivo,
            ja_cursava_etapa_anterior_em_transferencia=transferencia,
            precisa_transporte_escolar=transporte,
            vaga_negada_ou_fila_espera=vaga_negada,
            competencia=competencia,
        )
    )
    lines = [
        f"Idade em {res.data_corte}: {res.idade_em_31_marco} | Etapa: {res.etapa_indicada}",
        f"Obrigatório família: {res.ensino_obrigatorio_para_familia} | "
        f"Dever Estado: {res.dever_estado_vaga_imediato}",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("inclusao-aee")
@click.option("--escola", type=click.Choice(["publica", "privada"]), default="publica")
@click.option(
    "--publico",
    type=click.Choice(["deficiencia", "tea", "altas_habilidades", "em_investigacao"]),
    default="tea",
)
@click.option("--apoio", is_flag=True, help="Necessita profissional de apoio escolar.")
@click.option("--recusa-vaga", is_flag=True, help="Escola recusou inscrição/vaga.")
@click.option("--taxa-extra", is_flag=True, help="Escola cobrou sobretaxa pela inclusão.")
@click.option("--competencia", default="2026-12")
@click.option("--json", "as_json", is_flag=True)
def cmd_inclusao_aee(
    escola: str,
    publico: str,
    apoio: bool,
    recusa_vaga: bool,
    taxa_extra: bool,
    competencia: str,
    as_json: bool,
) -> None:
    """Direitos de Inclusão Escolar, AEE e vedação de taxa extra (LBI e STF ADI 5357)."""
    res = verificar_inclusao_aee(
        InclusaoAeeInput(
            tipo_escola=cast(TipoEscola, escola),
            publico_alvo_aee=cast(PublicoAee, publico),
            necessita_profissional_apoio=apoio,
            escola_recusou_vaga=recusa_vaga,
            escola_cobrou_taxa_extra=taxa_extra,
            competencia=competencia,
        )
    )
    lines = [
        f"Taxa extra proibida: {res.cobranca_taxa_extra_proibida} | "
        f"Exige laudo para iniciar AEE: {res.exige_laudo_para_iniciar_aee}",
        f"Violação grave relatada: {res.tem_violacao_grave}",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("lei-15100")
@click.option(
    "--momento",
    type=click.Choice(
        ["sala_de_aula", "recreio_intervalo", "entrada_saida", "atividade_pedagogica_autorizada"]
    ),
    default="recreio_intervalo",
)
@click.option("--pedagogico", is_flag=True, help="Uso pedagógico autorizado pelo docente.")
@click.option("--acessibilidade", is_flag=True, help="Uso para acessibilidade/inclusão.")
@click.option("--saude", is_flag=True, help="Uso por condição de saúde.")
@click.option("--perigo", is_flag=True, help="Emergência, perigo ou força maior.")
@click.option("--competencia", default="2026-12")
@click.option("--json", "as_json", is_flag=True)
def cmd_lei_15100(
    momento: str,
    pedagogico: bool,
    acessibilidade: bool,
    saude: bool,
    perigo: bool,
    competencia: str,
    as_json: bool,
) -> None:
    """Regras e exceções da Lei nº 15.100/2025 (aparelhos eletrônicos na escola)."""
    res = verificar_lei_15100_dispositivos(
        Lei15100Input(
            momento_escolar=cast(MomentoEscolar, momento),
            autorizacao_docente_pedagogica=pedagogico,
            uso_acessibilidade_ou_inclusao=acessibilidade,
            uso_condicao_saude=saude,
            situacao_perigo_ou_forca_maior=perigo,
            competencia=competencia,
        )
    )
    lines = [
        f"Uso permitido: {res.uso_permitido} | {res.resumo_regra}",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("material-escolar")
@click.option("--texto", default=None, help="Lista em texto (itens separados por ';' ou linha).")
@click.option("-i", "--item", "itens", multiple=True, help="Item individual (pode repetir).")
@click.option(
    "--etapa",
    type=click.Choice(["creche", "pre_escola", "fundamental", "medio"]),
    default="fundamental",
)
@click.option("--competencia", default="2026-12")
@click.option("--json", "as_json", is_flag=True)
def cmd_material_escolar(
    texto: str | None,
    itens: tuple[str, ...],
    etapa: str,
    competencia: str,
    as_json: bool,
) -> None:
    """Auditor offline zero-PII de lista de material escolar (Lei 12.886/2013 + CDC)."""
    res = auditar_lista_material(
        MaterialEscolarInput(
            itens_texto=texto,
            itens=list(itens),
            etapa=cast(EtapaMaterial, etapa),
            competencia=competencia,
        )
    )
    lines = [
        f"Auditados: {res.total_itens_analisados} | Proibidos: {res.total_proibidos} | "
        f"Alertas CDC: {res.total_alertas} | Permitidos: {res.total_permitidos}",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("escola-privada")
@click.option(
    "--situacao",
    type=click.Choice(
        [
            "retencao_documentos",
            "sancao_pedagogica_inadimplencia",
            "reajuste_anuidade",
            "desistencia_antes_aulas",
            "rematricula_inadimplente",
        ]
    ),
    required=True,
)
@click.option("--dias-planilha", type=int, default=None, help="Dias de antecedência da planilha.")
@click.option("--valor-pago", default=None, help="Valor pago antecipado em desistência.")
@click.option("--pct-retencao", default=None, help="Percentual de retenção cobrado pela escola.")
@click.option("--inadimplente-anterior", is_flag=True, help="Débito do período letivo anterior.")
@click.option("--competencia", default="2026-12")
@click.option("--json", "as_json", is_flag=True)
def cmd_escola_privada(
    situacao: str,
    dias_planilha: int | None,
    valor_pago: str | None,
    pct_retencao: str | None,
    inadimplente_anterior: bool,
    competencia: str,
    as_json: bool,
) -> None:
    """Escudo de direitos em escola privada (Lei nº 9.870/1999 e CDC)."""
    res = verificar_escola_privada(
        EscolaPrivadaInput(
            situacao=cast(SituacaoEscolaPrivada, situacao),
            dias_antecedencia_planilha=dias_planilha,
            valor_pago_antecipado=_dec_opt(valor_pago),
            percentual_retencao_exigido=_dec_opt(pct_retencao),
            inadimplencia_no_ano_anterior=inadimplente_anterior,
            competencia=competencia,
        )
    )
    lines = [
        f"Prática ilegal/abusiva: {res.pratica_ilegal_ou_abusiva} | {res.enquadramento_legal}",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("params")
@click.option("--list", "list_only", is_flag=True, help="Lista competências disponíveis.")
@click.option("--competencia", default="2026-12", show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Emite JSON dos parâmetros/catálogo.")
def cmd_params(list_only: bool, competencia: str, as_json: bool) -> None:
    """Inspeciona competências normativas (TOML) e catálogo SISU ativo."""
    comps = list_competencias()
    if list_only:
        payload: dict[str, Any] = {"competencias": comps}
        if as_json:
            click.echo(json.dumps(payload, indent=2, ensure_ascii=False))
        else:
            click.echo("Competências disponíveis: " + ", ".join(comps))
        return

    try:
        params = load_params(competencia)
        _, manifest, origem = load_sisu_catalog()
    except ValueError as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    if as_json:
        out = {
            "competencia": competencia,
            "parametros": params.model_dump(mode="json"),
            "catalogo_origem": origem,
            "catalogo_manifest": manifest.model_dump(mode="json"),
        }
        click.echo(json.dumps(out, indent=2, ensure_ascii=False))
        return

    click.echo(f"Competência: {params.meta.competencia} (provisório={params.meta.provisional})")
    click.echo(f"Salário mínimo mensal: {format_brl(params.salario_minimo.mensal)}")
    click.echo(
        f"Catálogo SISU: {origem} | {manifest.total_ofertas} ofertas | "
        f"sha256={manifest.sha256[:12]}..."
    )


@main.command("update-data")
@click.option(
    "--catalog",
    type=click.Choice(["sisu", "tecnico", "escolas", "prouni"]),
    default="sisu",
    show_default=True,
    help="Catálogo alvo: sisu, tecnico, escolas ou prouni (requer --uf).",
)
@click.option(
    "--uf",
    default=None,
    help="Sigla da UF obrigatória quando --catalog escolas ou --catalog prouni.",
)
@click.option("--check-only", is_flag=True, help="Apenas verifica se há nova release sem baixar.")
@click.option("--tag", default=None, help="Tag específica (ex.: data-sisu-2027-01).")
@click.option("--repo", default="vstiago/estudante-br", show_default=True)
@click.option("--cache-dir", type=click.Path(path_type=Path), default=None)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON.")
def cmd_update_data(
    catalog: str,
    uf: str | None,
    check_only: bool,
    tag: str | None,
    repo: str,
    cache_dir: Path | None,
    as_json: bool,
) -> None:
    """Atualiza catálogos SISU, Técnico/CNCT ou shard UF (Escolas/ProUni) via GitHub Releases."""
    from estudante_br.core.snapshot import (
        update_escolas_uf_snapshot,
        update_prouni_uf_snapshot,
        update_tecnico_snapshot,
    )

    try:
        if catalog == "sisu":
            res = update_sisu_snapshot(
                repo=repo,
                tag=tag,
                cache_dir=cache_dir,
                check_only=check_only,
            )
        elif catalog == "tecnico":
            res = update_tecnico_snapshot(
                repo=repo,
                tag=tag,
                cache_dir=cache_dir,
                check_only=check_only,
            )
        elif catalog == "prouni":
            if not uf or not uf.strip():
                raise click.UsageError("Informe --uf (ex.: --uf DF) ao usar --catalog prouni.")
            from estudante_br.acesso.prouni_ofertas import ALL_BR_UFS

            uf_norm = uf.strip().upper()
            if uf_norm not in ALL_BR_UFS:
                raise click.UsageError(
                    f"UF inválida para --catalog prouni: {uf!r}. "
                    "Informe uma sigla oficial (AC..TO)."
                )
            res = update_prouni_uf_snapshot(
                uf=uf_norm,
                repo=repo,
                tag=tag,
                cache_dir=cache_dir,
                check_only=check_only,
            )
        else:
            if not uf or not uf.strip():
                raise click.UsageError("Informe --uf (ex.: --uf DF) ao usar --catalog escolas.")
            res = update_escolas_uf_snapshot(
                uf=uf,
                repo=repo,
                tag=tag,
                cache_dir=cache_dir,
                check_only=check_only,
            )
    except click.UsageError:
        raise
    except Exception as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    _emit_model(res, as_json, [f"[{res.tag_release}] {res.mensagem}"])


@main.command("redacao")
@click.option("--c1", type=click.Choice(["0", "40", "80", "120", "160", "200"]), default="160")
@click.option("--c2", type=click.Choice(["0", "40", "80", "120", "160", "200"]), default="160")
@click.option("--c3", type=click.Choice(["0", "40", "80", "120", "160", "200"]), default="160")
@click.option("--c4", type=click.Choice(["0", "40", "80", "120", "160", "200"]), default="160")
@click.option("--linhas", type=int, default=28, show_default=True)
@click.option("--folha-branco", is_flag=True, help="Folha de redação entregue em branco.")
@click.option("--fuga-tema", is_flag=True, help="Fuga total ao tema.")
@click.option("--nao-dissertativo", is_flag=True, help="Texto não dissertativo-argumentativo.")
@click.option("--copia-motivadores", is_flag=True, help="Cópia dos textos motivadores.")
@click.option("--identificacao", is_flag=True, help="Assinatura/sinal de identificação.")
@click.option("--desrespeito", is_flag=True, help="Desrespeito/impropérios ou recados.")
@click.option("--sem-agente", is_flag=True, help="C5 sem Agente.")
@click.option("--sem-acao", is_flag=True, help="C5 sem Ação.")
@click.option("--sem-meio", is_flag=True, help="C5 sem Meio/Modo.")
@click.option("--sem-efeito", is_flag=True, help="C5 sem Efeito/Finalidade.")
@click.option("--detalhamento/--sem-detalhamento", default=False)
@click.option(
    "--pesos",
    default="1,1,1,1,2",
    show_default=True,
    help="Pesos SISU na ordem L,H,N,M,Red (ex.: 2,1,2,3,2).",
)
@click.option("--meta", type=int, default=920, show_default=True)
@click.option("--texto", default=None, help="Rascunho opcional para linter estrutural em RAM.")
@click.option(
    "--arquivo",
    type=click.Path(path_type=Path, exists=True, dir_okay=False),
    default=None,
    help="Arquivo TXT opcional para linter estrutural local (nunca armazenado).",
)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_redacao(
    c1: str,
    c2: str,
    c3: str,
    c4: str,
    linhas: int,
    folha_branco: bool,
    fuga_tema: bool,
    nao_dissertativo: bool,
    copia_motivadores: bool,
    identificacao: bool,
    desrespeito: bool,
    sem_agente: bool,
    sem_acao: bool,
    sem_meio: bool,
    sem_efeito: bool,
    detalhamento: bool,
    pesos: str,
    meta: int,
    texto: str | None,
    arquivo: Path | None,
    as_json: bool,
) -> None:
    """Autoavalia Redação ENEM (5 Competências INEP, Nota Zero, linter Zero-AI e SISU)."""
    partes = [p.strip() for p in pesos.split(",") if p.strip()]
    if len(partes) != 5:
        raise click.UsageError("--pesos deve conter 5 números separados por vírgula: L,H,N,M,Red.")
    p_vals = [_dec_req(p) for p in partes]
    rascunho = arquivo.read_text(encoding="utf-8") if arquivo is not None else texto

    try:
        entrada = RedacaoEnemInput(
            folha_em_branco=folha_branco,
            linhas_escritas=linhas,
            fuga_total_tema=fuga_tema,
            tipo_nao_dissertativo=nao_dissertativo,
            copia_integral_motivadores=copia_motivadores,
            identificacao_ou_sinal_proibido=identificacao,
            desrespeito_ou_improperios_folha=desrespeito,
            c1_norma_culta=cast(CompetenciaNivel, int(c1)),
            c2_compreensao_repertorio=cast(CompetenciaNivel, int(c2)),
            c3_projeto_argumentacao=cast(CompetenciaNivel, int(c3)),
            c4_coesao_operadores=cast(CompetenciaNivel, int(c4)),
            c5_agente=not sem_agente,
            c5_acao=not sem_acao,
            c5_meio_modo=not sem_meio,
            c5_efeito_finalidade=not sem_efeito,
            c5_detalhamento=detalhamento,
            peso_linguagens=p_vals[0],
            peso_humanas=p_vals[1],
            peso_natureza=p_vals[2],
            peso_matematica=p_vals[3],
            peso_redacao=p_vals[4],
            nota_redacao_meta=meta,
            texto_rascunho=rascunho,
        )
    except ValidationError as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    res = avaliar_rubrica_redacao_enem(entrada)
    lines = [
        f"Nota Redação: {res.nota_total}/1000 | Nota Zero: {res.nota_zero_ativada} | "
        f"C5: {res.c5_elementos_presentes}/5 ({res.c5_pontuacao} pts)",
        f"Peso da Redação no SISU: {res.peso_redacao_percentual}% | "
        f"Ganho até meta ({meta}): +{res.impacto_sisu_meta_pontos} pts",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("revisao-sm2")
@click.option("--qualidade", type=int, required=True, help="Nota de revisão de 0 a 5.")
@click.option("--repeticoes", type=int, default=0, show_default=True)
@click.option("--intervalo", type=int, default=0, show_default=True)
@click.option("--ef", default="2.50", show_default=True, help="Ease Factor atual (1.30 a 4.00).")
@click.option("--data", "data_str", default=None, help="Data base YYYY-MM-DD (padrão: hoje).")
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_revisao_sm2(
    qualidade: int,
    repeticoes: int,
    intervalo: int,
    ef: str,
    data_str: str | None,
    as_json: bool,
) -> None:
    """Agenda próxima revisão e Caderno de Erros via algoritmo determinístico SM-2."""
    from datetime import date

    base_date = date.fromisoformat(data_str) if data_str else date.today()
    try:
        entrada = Sm2RevisaoInput(
            qualidade=qualidade,
            repeticoes_anteriores=repeticoes,
            intervalo_anterior_dias=intervalo,
            fator_facilidade_anterior=_dec_req(ef),
            data_revisao=base_date,
        )
    except ValidationError as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    res = calcular_revisao_sm2(entrada)
    lines = [
        f"Qualidade {res.qualidade} | Próxima revisão: {res.proxima_revisao_data} "
        f"({res.intervalo_novo_dias} dia(s)) | EF novo: {res.fator_facilidade_novo}",
        f"Caderno de Erros: {res.entra_caderno_erros} | {res.recomendacao}",
    ]
    _emit_model(res, as_json, lines)


@main.command("pack-validar")
@click.argument("arquivo", type=click.Path(path_type=Path, exists=True, dir_okay=False))
@click.option(
    "--sha256",
    default=None,
    help="SHA-256 esperado do arquivo `.estudante-pack.json.gz`.",
)
@click.option(
    "--exigir-core-safe",
    is_flag=True,
    help="Exige is_core_bundle_safe=True e zero direitos de terceiros.",
)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON.")
def cmd_pack_validar(
    arquivo: Path,
    sha256: str | None,
    exigir_core_safe: bool,
    as_json: bool,
) -> None:
    """Valida contrato, auditoria LDA, WCAG alt_text e SHA-256 de `.estudante-pack.json.gz`."""
    res = validate_pack_file(
        arquivo,
        expected_sha256=sha256,
        require_core_safe=exigir_core_safe,
    )
    if as_json:
        click.echo(res.model_dump_json(indent=2))
        if not res.valido:
            raise SystemExit(1)
        return
    if not res.valido:
        raise click.ClickException("; ".join(res.erros))
    click.echo(
        f"OK: pacote '{res.pack_id}' válido ({res.total_questions} questões, "
        f"licença={res.source_license}, sha256={res.sha256_gzip[:12]}...)"
    )


@main.command("prouni")
@click.option("--renda", required=True, help="Renda familiar bruta mensal total (R$).")
@click.option("--pessoas", type=int, required=True, help="Total de pessoas no grupo familiar.")
@click.option("--nota-enem", required=True, help="Média simples das 5 notas do ENEM.")
@click.option("--redacao", required=True, help="Nota da redação no ENEM.")
@click.option(
    "--perfil",
    type=click.Choice(
        [
            "escola_publica_integral",
            "publica_e_privada_integral",
            "publica_e_privada_parcial_ou_sem_bolsa",
            "bolsista_integral_privada",
            "bolsista_parcial_privada",
            "privada_sem_bolsa",
            "pcd",
            "professor_rede_publica",
        ]
    ),
    default="escola_publica_integral",
    show_default=True,
)
@click.option("--licenciatura", is_flag=True, help="Curso de licenciatura/pedagogia.")
@click.option("--diploma", is_flag=True, help="Já possui diploma de ensino superior.")
@click.option("--ppi", is_flag=True, help="Autodeclarado preto, pardo ou indígena.")
@click.option("--pcd", is_flag=True, help="Pessoa com deficiência.")
@click.option("--uf", default="SP", show_default=True, help="UF da instituição pretendida.")
@click.option("--competencia", default="2026-12", show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_prouni(
    renda: str,
    pessoas: int,
    nota_enem: str,
    redacao: str,
    perfil: str,
    licenciatura: bool,
    diploma: bool,
    ppi: bool,
    pcd: bool,
    uf: str,
    competencia: str,
    as_json: bool,
) -> None:
    """Verifica elegibilidade, prioridade legal e cotas do ProUni (100% / 50%)."""
    try:
        res = simular_prouni_elegibilidade(
            ProuniInput(
                renda_familiar_bruta_mensal=_dec_req(renda),
                pessoas_familia=pessoas,
                nota_media_enem=_dec_req(nota_enem),
                nota_redacao_enem=_dec_req(redacao),
                perfil_escolar=cast(PerfilEscolarProuni, perfil),
                possui_diploma_superior=diploma,
                curso_licenciatura_ou_pedagogia=licenciatura,
                ppi=ppi,
                pcd=pcd,
                uf=uf,
                competencia=competencia,
            )
        )
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"ProUni: {res.modalidade_bolsa} | Renda per capita: {format_brl(res.renda_per_capita)}",
        f"Prioridade: {res.descricao_prioridade}",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("prouni-ofertas")
@click.option("--uf", required=True, help="Sigla da UF obrigatória (ex.: DF, SP).")
@click.option("--nota-media", default=None, help="Média simples do ENEM (0 a 1000).")
@click.option("--nota-redacao", default=None, help="Nota da redação do ENEM (0 a 1000).")
@click.option(
    "--perfil",
    type=click.Choice(
        [
            "escola_publica_integral",
            "publica_e_privada_integral",
            "publica_e_privada_parcial_ou_sem_bolsa",
            "bolsista_integral_privada",
            "bolsista_parcial_privada",
            "privada_sem_bolsa",
            "pcd",
            "professor_rede_publica",
        ]
    ),
    default="escola_publica_integral",
    show_default=True,
)
@click.option("--ppi", is_flag=True, help="Autodeclarado preto, pardo ou indígena (PPI).")
@click.option("--pcd", is_flag=True, help="Pessoa com deficiência (PcD).")
@click.option(
    "--cota-aplicavel",
    type=click.Choice(["AC", "PPI", "PCD"]),
    default="AC",
    show_default=True,
    help="Modalidade de cota para comparativo em cascata AC -> Cota (Dec. 12.917/2026).",
)
@click.option("--curso", default="", help="Filtro textual por nome do curso.")
@click.option("--municipio", default="", help="Filtro textual por município.")
@click.option("--ies", default="", help="Filtro textual por sigla/nome da IES.")
@click.option(
    "--tipo-bolsa",
    type=click.Choice(["todas", "integral_100", "parcial_50"]),
    default="todas",
    show_default=True,
)
@click.option(
    "--ensino",
    type=click.Choice(["todas", "Presencial", "Semipresencial", "EaD"]),
    default="todas",
    show_default=True,
)
@click.option("--turno", default="", help="Filtro textual por turno.")
@click.option("--ocultar-alerta", is_flag=True, help="Oculta cursos com conceito e-MEC 1 ou 2.")
@click.option("--somente-com-corte", is_flag=True, help="Apenas ofertas com corte histórico.")
@click.option("--limite", type=int, default=30, show_default=True)
@click.option("--competencia", default="2027-01", show_default=True)
@click.option("--catalog-path", type=click.Path(path_type=Path), default=None)
@click.option("--cache-dir", type=click.Path(path_type=Path), default=None)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_prouni_ofertas(
    uf: str,
    nota_media: str | None,
    nota_redacao: str | None,
    perfil: str,
    ppi: bool,
    pcd: bool,
    cota_aplicavel: str,
    curso: str,
    municipio: str,
    ies: str,
    tipo_bolsa: str,
    ensino: str,
    turno: str,
    ocultar_alerta: bool,
    somente_com_corte: bool,
    limite: int,
    competencia: str,
    catalog_path: Path | None,
    cache_dir: Path | None,
    as_json: bool,
) -> None:
    """Consulta ofertas e notas de corte históricas do ProUni sobre shards UF."""
    from estudante_br.acesso.prouni_ofertas import (
        CotaAplicavelProuni,
        ModalidadeEnsinoFiltro,
        ProuniOfertasInput,
        TipoBolsaFiltro,
        consultar_prouni_ofertas,
    )

    try:
        entrada = ProuniOfertasInput(
            uf=uf,
            nota_media_enem=_dec_req(nota_media) if nota_media is not None else None,
            nota_redacao_enem=_dec_req(nota_redacao) if nota_redacao is not None else None,
            perfil_escolar=cast(PerfilEscolarProuni, perfil),
            ppi=ppi,
            pcd=pcd,
            cota_aplicavel=cast(CotaAplicavelProuni, cota_aplicavel),
            curso_busca=curso,
            municipio_busca=municipio,
            ies_busca=ies,
            tipo_bolsa=cast(TipoBolsaFiltro, tipo_bolsa),
            modalidade_ensino=cast(ModalidadeEnsinoFiltro, ensino),
            turno=turno,
            ocultar_alerta_regularidade=ocultar_alerta,
            somente_com_corte=somente_com_corte,
            limite=limite,
            competencia=competencia,
        )
        res = consultar_prouni_ofertas(entrada, catalog_path=catalog_path, cache_dir=cache_dir)
    except (ValidationError, ValueError, FileNotFoundError, LookupError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    if res.status == "awaiting_snapshot":
        lines = [
            f"ProUni Ofertas ({res.uf}): aguardando snapshot oficial (status=awaiting_snapshot).",
            *res.alertas,
            f"Aviso legal: {res.aviso_legal}",
        ]
    else:
        lines = [
            f"ProUni Ofertas ({res.uf}) | Origem: {res.catalogo_origem} | "
            f"Filtradas: {res.total_ofertas_filtradas}",
        ]
        for of in res.ofertas:
            faixa = (
                f"{of.corte_min}-{of.corte_mediana}-{of.corte_max}"
                if of.corte_mediana is not None
                else "Sem corte"
            )
            pm_tag = (
                " | Pé-de-Meia Lic. (Presencial)"
                if (
                    of.pe_de_meia_licenciaturas
                    and of.pe_de_meia_licenciaturas.elegivel_por_nota_e_grau
                )
                else ""
            )
            sp_tag = " | Processo seletivo próprio" if of.processo_seletivo_proprio else ""
            if of.risco_nao_formacao_turma:
                oc_tag = " | Risco: 0 ocupadas"
            elif of.taxa_ocupacao_ult_edicao_pct is not None:
                oc_tag = f" | Ocupação: {of.taxa_ocupacao_ult_edicao_pct}%"
            else:
                oc_tag = ""
            lines.append(
                f"  - {of.curso} ({of.ies_sigla or of.ies_nome}) | {of.modalidade_ensino} · "
                f"{of.turno} · {of.tipo_bolsa} | Faixa 1ª: {faixa} | "
                f"{of.situacao_referencia}{oc_tag}{sp_tag}{pm_tag}"
            )
            if of.cortes_chamada_2_por_edicao:
                c2_s = ", ".join(
                    f"{k}:{'Sem corte' if v is None else v}"
                    for k, v in of.cortes_chamada_2_por_edicao.items()
                )
                lines.append(f"      2ª chamada: {c2_s}")
            if of.cortes_lista_espera_por_edicao:
                cl_s = ", ".join(
                    f"{k}:{'Sem corte' if v is None else v}"
                    for k, v in of.cortes_lista_espera_por_edicao.items()
                )
                lines.append(f"      Lista de Espera: {cl_s}")
            if of.comparativo_cascata is not None:
                cc = of.comparativo_cascata
                lines.append(
                    f"      Cascata AC->{cc.via_cota}: "
                    f"AC={cc.via_ac_mediana} vs {cc.via_cota}={cc.via_cota_mediana} "
                    f"(mais acessível: {cc.via_mais_acessivel})"
                )
        lines.extend(res.alertas)
        lines.append(f"Aviso legal: {res.aviso_legal}")
    _emit_model(res, as_json, lines)


@main.command("seriados")
@click.option(
    "--programa",
    type=click.Choice(["pas_unb", "pism_ufjf", "ssa_upe", "provao_paulista", "psc_ufam"]),
    default="pism_ufjf",
    show_default=True,
)
@click.option("--n1", required=True, help="Nota da 1ª etapa.")
@click.option("--n2", default=None, help="Nota da 2ª etapa (opcional).")
@click.option("--n3", default=None, help="Nota da 3ª etapa (opcional).")
@click.option("--alvo", default=None, help="Escore/média final alvo (opcional).")
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_seriados(
    programa: str,
    n1: str,
    n2: str | None,
    n3: str | None,
    alvo: str | None,
    as_json: bool,
) -> None:
    """Calcula escore acumulado e meta em vestibulares seriados."""
    try:
        res = calcular_vestibular_seriado(
            SeriadoInput(
                programa=cast(ProgramaSeriadoId, programa),
                nota_etapa_1=_dec_req(n1),
                nota_etapa_2=_dec_opt(n2),
                nota_etapa_3=_dec_opt(n3),
                nota_corte_alvo=_dec_opt(alvo),
            )
        )
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"{res.sigla} | Escore acumulado: {res.escore_acumulado}/{res.escore_maximo_total} "
        f"({res.percentual_concluido_peso}% do peso)",
        f"Viável: {res.viavel} | Média necessária restante: {res.media_minima_necessaria_restante}",
        f"Aviso legal: {res.aviso_legal}",
    ]
    _emit_model(res, as_json, lines)


@main.command("olimpiadas")
@click.option(
    "--olimpiada",
    type=click.Choice(["OBMEP", "OBF", "OBI", "OBM", "ONHB", "OBA", "OBQ", "OBB"]),
    default="OBMEP",
    show_default=True,
)
@click.option(
    "--medalha",
    type=click.Choice(["ouro", "prata", "bronze", "mencao_honrosa"]),
    default="ouro",
    show_default=True,
)
@click.option("--uf", default=None, help="Filtro opcional por UF.")
@click.option("--area", default=None, help="Filtro opcional por área.")
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_olimpiadas(
    olimpiada: str,
    medalha: str,
    uf: str | None,
    area: str | None,
    as_json: bool,
) -> None:
    """Consulta universidades que aceitam Vagas Olímpicas e calendário 2027."""
    try:
        res = consultar_vagas_olimpicas(
            OlimpiadasInput(
                olimpiada=cast(OlimpiadaSigla, olimpiada),
                medalha=cast(MedalhaTipo, medalha),
                uf=uf,
                area=area,
            )
        )
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"Vagas Olímpicas ({res.olimpiada} — {res.medalha}): "
        f"{res.total_elegiveis} instituição(ões)",
    ]
    for inst in res.instituicoes:
        lines.append(f"- {inst.sigla} ({inst.uf}): {inst.criterio}")
    lines.append(f"Aviso legal: {res.aviso_legal}")
    _emit_model(res, as_json, lines)


@main.command("cr-ira")
@click.option(
    "--escala",
    type=click.Choice(["nota_10", "nota_100", "mencao_unb", "conceito_af"]),
    default="nota_10",
    show_default=True,
)
@click.option("--atual", required=True, help="CR/IRA atual.")
@click.option("--creditos-concluidos", type=int, required=True, help="Créditos concluídos.")
@click.option("--creditos-restantes", type=int, default=20, show_default=True)
@click.option("--meta", default=None, help="CR/IRA meta desejada.")
@click.option("--semestres-cursados", type=int, default=1, show_default=True)
@click.option("--prazo-maximo", type=int, default=14, show_default=True)
@click.option("--trancamentos-usados", type=int, default=0, show_default=True)
@click.option("--limite-trancamentos", type=int, default=4, show_default=True)
@click.option("--converter", default=None, help="Menção UnB (SS-SR) ou conceito (A-F).")
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_cr_ira(
    escala: str,
    atual: str,
    creditos_concluidos: int,
    creditos_restantes: int,
    meta: str | None,
    semestres_cursados: int,
    prazo_maximo: int,
    trancamentos_usados: int,
    limite_trancamentos: int,
    converter: str | None,
    as_json: bool,
) -> None:
    """Calcula CR/IRA normalizado, meta para próximos créditos e risco de jubilamento."""
    try:
        res = calcular_cr_ira_e_jubilamento(
            CrIraInput(
                escala=cast(EscalaNota, escala),
                cr_atual=_dec_req(atual),
                creditos_concluidos=creditos_concluidos,
                creditos_restantes_proximos=creditos_restantes,
                cr_meta=_dec_opt(meta),
                semestres_cursados=semestres_cursados,
                prazo_maximo_semestres=prazo_maximo,
                trancamentos_usados=trancamentos_usados,
                limite_trancamentos=limite_trancamentos,
                mencao_ou_conceito_converter=converter,
            )
        )
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"CR (0-10): {res.cr_escala_10} | GPA 4.0: {res.gpa_4_equivalente} | "
        f"Risco jubilamento: {res.risco_jubilamento}",
        f"Média necessária: {res.nota_media_necessaria_proximos} | "
        f"Semestres restantes: {res.semestres_restantes}",
    ]
    _emit_model(res, as_json, lines)


@main.command("extensao-acc")
@click.option("--ch-total", required=True, help="Carga horária total do curso (h).")
@click.option("--extensao", default="0", show_default=True, help="Horas de extensão realizadas.")
@click.option("--meta-acc", default="200", show_default=True, help="Meta total de ACC (h).")
@click.option(
    "--grupo",
    "grupos",
    multiple=True,
    help="Formato CATEGORIA:REALIZADAS:TETO (ex.: pesquisa:90:80).",
)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_extensao_acc(
    ch_total: str,
    extensao: str,
    meta_acc: str,
    grupos: tuple[str, ...],
    as_json: bool,
) -> None:
    """Confere curricularização da extensão (10%) e tetos de horas complementares (ACC)."""
    grupos_in: list[GrupoAccInput] = []
    try:
        for spec in grupos:
            parts = spec.split(":")
            if len(parts) != 3:
                raise click.BadParameter(f"Grupo inválido '{spec}'. Use CATEGORIA:REALIZADAS:TETO.")
            grupos_in.append(
                GrupoAccInput(
                    categoria=cast(CategoriaAcc, parts[0].strip().lower()),
                    horas_realizadas=_dec_req(parts[1]),
                    teto_categoria=_dec_req(parts[2]),
                )
            )
        res = avaliar_extensao_e_acc(
            ExtensaoAccInput(
                carga_horaria_total_curso=_dec_req(ch_total),
                horas_extensao_realizadas=_dec_req(extensao),
                meta_acc_horas=_dec_req(meta_acc),
                grupos_acc=grupos_in,
            )
        )
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"Extensão: {res.horas_extensao_realizadas}/{res.meta_extensao_10pct}h "
        f"({res.percentual_extensao_concluido}%)",
        f"ACC aproveitadas: {res.total_acc_aproveitadas}/{res.meta_acc_horas}h "
        f"(excedentes: {res.total_acc_excedentes}h)",
    ]
    _emit_model(res, as_json, lines)


@main.command("ies-privada")
@click.option(
    "--situacao",
    type=click.Choice(
        [
            "retencao_documentos_inadimplencia",
            "taxa_emissao_diploma",
            "transferencia_ex_officio",
            "reajuste_mensalidade",
            "cancelamento_matricula",
        ]
    ),
    default="retencao_documentos_inadimplencia",
    show_default=True,
)
@click.option("--servidor", is_flag=True, help="Servidor público federal civil/militar.")
@click.option(
    "--origem",
    type=click.Choice(["publica", "privada"]),
    default="privada",
    show_default=True,
)
@click.option(
    "--destino",
    type=click.Choice(["publica", "privada"]),
    default="privada",
    show_default=True,
)
@click.option("--valor", default=None, help="Valor cobrado (R$).")
@click.option("--percentual-retido", default=None, help="Percentual retido (%).")
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_ies_privada(
    situacao: str,
    servidor: bool,
    origem: str,
    destino: str,
    valor: str | None,
    percentual_retido: str | None,
    as_json: bool,
) -> None:
    """Audita direitos estudantis em instituições de ensino superior privadas."""
    try:
        res = auditar_direitos_ies_privada(
            IesPrivadaInput(
                situacao=cast(SituacaoIesPrivada, situacao),
                servidor_publico_ou_militar=servidor,
                ies_origem_tipo=cast(TipoIes, origem),
                ies_destino_tipo=cast(TipoIes, destino),
                valor_cobrado=_dec_opt(valor),
                percentual_retido=_dec_opt(percentual_retido),
            )
        )
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"Situação: {res.situacao} | Irregularidade/direito: {res.irregularidade_detectada}",
        f"Fundamentação: {res.fundamentacao}",
    ]
    _emit_model(res, as_json, lines)


@main.command("abnt")
@click.option(
    "--tipo",
    type=click.Choice(["livro", "artigo", "legislacao", "tcc", "site"]),
    default="livro",
    show_default=True,
)
@click.option("--autoria", required=True, help="Ex.: 'SILVA, Maria' ou 'BRASIL'.")
@click.option("--titulo", required=True, help="Título da obra.")
@click.option("--subtitulo", default=None)
@click.option("--local", default=None)
@click.option("--editora", default=None)
@click.option("--ano", required=True)
@click.option("--url", default=None)
@click.option("--data-acesso", default=None)
@click.option("--citacao", default=None, help="Trecho analisado em RAM contra NBR 10520:2023.")
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_abnt(
    tipo: str,
    autoria: str,
    titulo: str,
    subtitulo: str | None,
    local: str | None,
    editora: str | None,
    ano: str,
    url: str | None,
    data_acesso: str | None,
    citacao: str | None,
    as_json: bool,
) -> None:
    """Gera referência ABNT NBR 6023:2018 e valida citação NBR 10520:2023 offline."""
    try:
        res = gerar_e_validar_abnt(
            AbntReferenciaInput(
                tipo_obra=cast(TipoObraAbnt, tipo),
                autoria=autoria,
                titulo_obra=titulo,
                subtitulo=subtitulo,
                local_publicacao=local,
                editora=editora,
                ano_publicacao=ano,
                url_acesso=url,
                data_acesso=data_acesso,
                citacao_texto=citacao,
            )
        )
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"Referência: {res.referencia_formatada}",
        f"Citação (NBR 10520:2023): {res.citacao_parenteses_2023}",
    ]
    _emit_model(res, as_json, lines)


@main.command("pos-bolsas")
@click.option(
    "--nivel",
    type=click.Choice(["ic", "mestrado", "doutorado", "pos_doc"]),
    default="mestrado",
    show_default=True,
)
@click.option(
    "--orgao-fomento",
    type=click.Choice(["capes_ds", "capes_proex", "capes_prosup", "cnpq", "fap_estadual"]),
    default="capes_ds",
    show_default=True,
)
@click.option(
    "--atividade",
    type=click.Choice(
        [
            "nenhuma",
            "clt_ou_servidor",
            "autonomo_mei",
            "docencia_ou_pesquisa",
            "outra_bolsa_publica",
        ]
    ),
    default="nenhuma",
    show_default=True,
)
@click.option("--sem-anuencia", is_flag=True, help="Indica ausência de anuência do orientador/PPG.")
@click.option("--parental", is_flag=True, help="Maternidade/paternidade/adoção (Lei 14.925/2024).")
@click.option("--fim-bolsa", default=None, help="Data fim atual da bolsa (YYYY-MM-DD).")
@click.option("--fim-defesa", default=None, help="Data limite atual de defesa (YYYY-MM-DD).")
@click.option("--competencia", default="2026-12", show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_pos_bolsas(
    nivel: str,
    orgao_fomento: str,
    atividade: str,
    sem_anuencia: bool,
    parental: bool,
    fim_bolsa: str | None,
    fim_defesa: str | None,
    competencia: str,
    as_json: bool,
) -> None:
    """Avalia acúmulo de bolsas CAPES/CNPq e prorrogação parental (+180 dias)."""
    from datetime import date

    try:
        res = avaliar_pos_graduacao_bolsas(
            PosBolsasInput(
                nivel=cast(NivelBolsaPos, nivel),
                orgao_fomento=cast(AgenciaPos, orgao_fomento),
                atividade_remunerada=cast(AtividadeRemuneradaPos, atividade),
                anuencia_orientador_ppg=not sem_anuencia,
                maternidade_paternidade_adocao=parental,
                data_fim_bolsa_atual=date.fromisoformat(fim_bolsa) if fim_bolsa else None,
                data_limite_defesa_atual=date.fromisoformat(fim_defesa) if fim_defesa else None,
                competencia=competencia,
            )
        )
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"Bolsa ({res.nivel}/{res.orgao_fomento}): {format_brl(res.valor_bolsa_mensal)} | "
        f"Acúmulo permitido: {res.acumulo_permitido}",
        f"Prorrogação parental: +{res.prorrogacao_parental_dias} dias | "
        f"Nova defesa: {res.nova_data_limite_defesa}",
    ]
    _emit_model(res, as_json, lines)


@main.command("sucupira")
@click.option("--uf", default=None, help="Filtrar por UF.")
@click.option("--area", default=None, help="Filtrar por área de conhecimento.")
@click.option("--termo", default=None, help="Filtrar por IES, PPG ou município.")
@click.option(
    "--modalidade",
    type=click.Choice(
        [
            "todas",
            "mestrado_academico",
            "mestrado_profissional",
            "doutorado_academico",
            "doutorado_profissional",
        ]
    ),
    default="todas",
    show_default=True,
)
@click.option("--conceito-min", type=int, default=3, show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_sucupira(
    uf: str | None,
    area: str | None,
    termo: str | None,
    modalidade: str,
    conceito_min: int,
    as_json: bool,
) -> None:
    """Consulta PPGs de referência da Plataforma Sucupira / CAPES."""
    try:
        res = consultar_catalogo_sucupira(
            SucupiraConsultaInput(
                uf=uf,
                area_busca=area,
                termo_busca=termo,
                modalidade=cast(ModalidadePpgFiltro, modalidade),
                conceito_minimo=conceito_min,
            )
        )
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [f"Sucupira/CAPES: {res.total_encontrados} PPG(s) encontrado(s)"]
    for p in res.ppgs:
        lines.append(f"- [{p.conceito_capes}] {p.ies_sigla} ({p.uf}) — {p.nome_ppg}")
    _emit_model(res, as_json, lines)


@main.command("tri-cronograma")
@click.option("--lc", type=int, default=30, show_default=True, help="Acertos Linguagens (0-45).")
@click.option("--ch", type=int, default=30, show_default=True, help="Acertos Humanas (0-45).")
@click.option("--cn", type=int, default=25, show_default=True, help="Acertos Natureza (0-45).")
@click.option("--mt", type=int, default=30, show_default=True, help="Acertos Matemática (0-45).")
@click.option(
    "--redacao", type=str, default="800", show_default=True, help="Nota estimada Redação."
)
@click.option("--peso-lc", type=str, default="1", show_default=True)
@click.option("--peso-ch", type=str, default="1", show_default=True)
@click.option("--peso-cn", type=str, default="1", show_default=True)
@click.option("--peso-mt", type=str, default="1", show_default=True)
@click.option("--peso-redacao", type=str, default="1", show_default=True)
@click.option("--horas", type=str, default="15", show_default=True, help="Horas por semana.")
@click.option("--semanas", type=int, default=20, show_default=True, help="Semanas até a prova.")
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_tri_cronograma(
    lc: int,
    ch: int,
    cn: int,
    mt: int,
    redacao: str,
    peso_lc: str,
    peso_ch: str,
    peso_cn: str,
    peso_mt: str,
    peso_redacao: str,
    horas: str,
    semanas: int,
    as_json: bool,
) -> None:
    """Estima faixas históricas TRI (ENEM) e gera cronograma semanal .ics."""
    try:
        res = estimar_tri_e_cronograma(
            TriCronogramaInput(
                acertos_lc=lc,
                acertos_ch=ch,
                acertos_cn=cn,
                acertos_mt=mt,
                nota_redacao_estimada=_dec_req(redacao),
                peso_lc=_dec_req(peso_lc),
                peso_ch=_dec_req(peso_ch),
                peso_cn=_dec_req(peso_cn),
                peso_mt=_dec_req(peso_mt),
                peso_redacao=_dec_req(peso_redacao),
                horas_estudo_semana=_dec_req(horas),
                semanas_ate_prova=semanas,
            )
        )
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"Média ponderada estimada: {res.media_ponderada_min} | "
        f"mediana {res.media_ponderada_mediana} | máx {res.media_ponderada_max}",
        f"Revisão SM-2 sugerida: {res.horas_revisao_sm2}h/semana",
    ]
    _emit_model(res, as_json, lines)


@main.command("acessibilidade-provas")
@click.option(
    "--exame",
    type=click.Choice(["enem", "vestibular_publico", "concurso_publico"]),
    default="enem",
    show_default=True,
)
@click.option(
    "--condicao",
    "condicoes",
    multiple=True,
    type=click.Choice(
        [
            "baixa_visao_ou_cegueira",
            "surdez_ou_deficiencia_auditiva",
            "tdah_dislexia_ou_autismo",
            "deficiencia_fisica_mobilidade",
            "lactante",
            "sabatista",
            "nome_social",
            "gestante_ou_idoso",
        ]
    ),
    help="Condição para atendimento especializado (pode repetir).",
)
@click.option("--indeferido", is_flag=True, help="Pedido preliminar foi indeferido.")
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_acessibilidade_provas(
    exame: str,
    condicoes: tuple[str, ...],
    indeferido: bool,
    as_json: bool,
) -> None:
    """Consulta recursos de acessibilidade em ENEM, vestibulares e concursos."""
    try:
        res = consultar_acessibilidade_provas(
            AcessibilidadeProvasInput(
                exame=cast(ExameTipo, exame),
                condicoes=[cast(CondicaoAtendimento, c) for c in condicoes],
                teve_pedido_indeferido=indeferido,
            )
        )
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [f"Acessibilidade ({res.exame}): {len(res.recursos_garantidos)} recurso(s)"]
    for r in res.recursos_garantidos:
        lines.append(f"- {r}")
    _emit_model(res, as_json, lines)


@main.command("creche-transporte")
@click.option("--idade", type=int, default=3, show_default=True, help="Idade em anos (0-18).")
@click.option(
    "--zona",
    type=click.Choice(["urbana", "rural"]),
    default="urbana",
    show_default=True,
)
@click.option("--distancia-km", type=str, default="0", show_default=True)
@click.option("--fila-creche", is_flag=True, help="Houve negativa ou fila para vaga em creche.")
@click.option("--alimentacao-especial", is_flag=True, help="Necessidade alimentar especial.")
@click.option("--rede-privada", is_flag=True, help="Estudante matriculado na rede privada.")
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_creche_transporte(
    idade: int,
    zona: str,
    distancia_km: str,
    fila_creche: bool,
    alimentacao_especial: bool,
    rede_privada: bool,
    as_json: bool,
) -> None:
    """Avalia vaga em creche (Tema 548 STF), transporte PNATE e merenda PNAE."""
    try:
        res = avaliar_creche_transporte_merenda(
            CrecheTransporteInput(
                idade_anos=idade,
                zona_residencia=cast(ZonaResidencia, zona),
                distancia_escola_km=_dec_req(distancia_km),
                negativa_ou_fila_creche=fila_creche,
                necessidade_alimentar_especial=alimentacao_especial,
                rede_publica=not rede_privada,
            )
        )
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"Faixa: {res.etapa_faixa}",
        f"Vaga imediata: {res.direito_vaga_imediata} | "
        f"Transporte PNATE: {res.direito_transporte_gratuito} | "
        f"Merenda adaptada: {res.direito_alimentacao_adaptada}",
    ]
    _emit_model(res, as_json, lines)


@main.command("tri-3pl")
@click.option(
    "--ano",
    type=click.Choice(["2023", "2024", "2025"]),
    required=True,
    help="Edição oficial do ENEM no catálogo.",
)
@click.option(
    "--area",
    type=click.Choice(["LC", "CH", "CN", "MT"], case_sensitive=False),
    required=True,
    help="Área objetiva: LC, CH, CN ou MT.",
)
@click.option("--co-prova", default=None, help="Código INEP do caderno (ex.: 1471).")
@click.option("--cor", default=None, help="Cor do caderno (ex.: AZUL, AMARELA, BRANCA, ROSA).")
@click.option(
    "--lingua",
    type=click.Choice(["0", "1", "ingles", "inglês", "en", "espanhol", "es"], case_sensitive=False),
    default=None,
    help="Obrigatório para LC: 0/ingles/inglês/en ou 1/espanhol/es.",
)
@click.option(
    "--respostas",
    required=True,
    help="45 marcações em ordem (A-E, '.' branco, '*' dupla marcação).",
)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_tri_3pl(
    ano: str,
    area: str,
    co_prova: str | None,
    cor: str | None,
    lingua: str | None,
    respostas: str,
    as_json: bool,
) -> None:
    """Estima nota TRI via EAP 3PL (não oficial INEP) e distratores ENEM 2023-2025."""
    lingua_norm: Literal["0", "1"] | None = None
    if lingua is not None:
        l_low = lingua.strip().lower()
        lingua_norm = "0" if l_low in {"0", "ingles", "inglês", "en"} else "1"
    try:
        entrada = Tri3plEnemInput(
            ano=cast(AnoEnemCatalogo, int(ano)),
            area=cast(AreaTriCode, area.strip().upper()),
            co_prova=co_prova,
            cor=cor,
            tp_lingua=lingua_norm,
            respostas=respostas,
        )
        res = estimar_tri_3pl_enem(entrada)
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"TRI 3PL ENEM {res.ano} {res.area} (caderno {res.co_prova} {res.cor}): "
        f"nota={res.nota_estimada} | acertos={res.acertos}/{res.itens_validos} "
        f"(anulados={res.itens_anulados})",
        f"Coerência: {res.resumo_distratores.coerencia_resumo}",
        f"Erros={res.resumo_distratores.total_erros} | "
        f"Pegadinhas={res.resumo_distratores.total_pegadinhas} | "
        f"Custo top 5=+{res.resumo_distratores.custo_total_top5_pts} pts",
        f"Nota metodológica: {res.nota_metodologica}",
        res.nota_zero_copyright,
    ]
    _emit_model(res, as_json, lines)


@main.command("habilidades-enem")
@click.option(
    "--area",
    type=click.Choice(["LC", "CH", "CN", "MT"], case_sensitive=False),
    required=True,
    help="Área objetiva: LC, CH, CN ou MT.",
)
@click.option("--nota-atual", required=True, type=float, help="Nota atual na área (0-1000).")
@click.option("--nota-alvo", required=True, type=float, help="Nota-alvo na área (> nota-atual).")
@click.option("--limite", type=int, default=10, show_default=True, help="Máx. habilidades (1-30).")
@click.option(
    "--ano",
    type=click.Choice(["2023", "2024", "2025"]),
    default=None,
    help="Filtra curva de fadiga e comparativo Inglês/Espanhol para o ano.",
)
@click.option(
    "--estrategia",
    is_flag=True,
    help="Inclui curva de fadiga por bloco e comparativo Inglês vs. Espanhol.",
)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_habilidades_enem(
    area: str,
    nota_atual: float,
    nota_alvo: float,
    limite: int,
    ano: str | None,
    estrategia: bool,
    as_json: bool,
) -> None:
    """Diagnostica top habilidades H1-H30 de virada no ENEM (2023-2025)."""
    try:
        entrada = HabilidadesEnemInput(
            area=cast(AreaTriCode, area.strip().upper()),
            nota_atual=nota_atual,
            nota_alvo=nota_alvo,
            limite=limite,
            ano=cast(AnoEnemCatalogo, int(ano)) if ano is not None else None,
            incluir_estrategia=estrategia,
        )
        res = diagnosticar_habilidades_enem_tool(entrada)
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"GPS Habilidades {res.area}: {res.faixa_atual} -> {res.faixa_alvo} "
        f"({len(res.habilidades)} exibidas de {res.total_avaliadas})",
    ]
    for hab in res.habilidades[:5]:
        lines.append(
            f"- {hab.habilidade}: salto +{hab.delta_pp} p.p. "
            f"({hab.taxa_atual}% -> {hab.taxa_alvo}%) | freq={hab.frequencia_total}"
        )
    lines.append(f"Nota metodológica: {res.nota_metodologica}")
    _emit_model(res, as_json, lines)


@main.command("percentil-enem")
@click.option("--nota", required=True, type=float, help="Nota na prova ou média das 5 áreas.")
@click.option(
    "--prova",
    type=click.Choice(["LC", "CH", "CN", "MT", "RED", "MEDIA_5"], case_sensitive=False),
    required=True,
    help="Prova ou média geral.",
)
@click.option(
    "--ano",
    type=click.Choice(["2023", "2024", "2025"]),
    default="2025",
    show_default=True,
    help="Edição de referência (2023-2025).",
)
@click.option("--uf", default=None, help="Sigla opcional de UF (ou BR).")
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_percentil_enem(
    nota: float,
    prova: str,
    ano: str,
    uf: str | None,
    as_json: bool,
) -> None:
    """Consulta percentil real ENEM (BR/UF) e força relativa Multi-ENEM (2023-2025)."""
    try:
        entrada = PercentilEnemInput(
            nota=nota,
            prova=cast(ProvaPercentilCode, prova.strip().upper()),
            ano=cast(AnoEnemCatalogo, int(ano)),
            uf=uf,
        )
        res = consultar_percentil_enem_tool(entrada)
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    lines = [
        f"Percentil ENEM {res.edicao.ano} {res.edicao.prova} ({res.escopo_solicitado}): "
        f"percentil={res.edicao.percentil} | top={res.edicao.top_pct}% "
        f"[{res.edicao.posicao_faixa}]",
        f"Referência BR {res.brasil.ano}: percentil={res.brasil.percentil} | "
        f"top={res.brasil.top_pct}%",
        f"Melhor edição Multi-ENEM: {res.comparativo_multi_enem.melhor_ano}",
        f"Nota metodológica: {res.nota_metodologica}",
    ]
    _emit_model(res, as_json, lines)


@main.command("redacao-stats")
@click.option("--c1", type=click.Choice(["0", "40", "80", "120", "160", "200"]), default=None)
@click.option("--c2", type=click.Choice(["0", "40", "80", "120", "160", "200"]), default=None)
@click.option("--c3", type=click.Choice(["0", "40", "80", "120", "160", "200"]), default=None)
@click.option("--c4", type=click.Choice(["0", "40", "80", "120", "160", "200"]), default=None)
@click.option("--c5", type=click.Choice(["0", "40", "80", "120", "160", "200"]), default=None)
@click.option(
    "--faixa",
    type=click.Choice(["<500", "500-600", "600-700", "700-800", "800+"]),
    default=None,
    help="Filtra/destaca faixa de nota total.",
)
@click.option("--incluir-sem-problemas", is_flag=True, help="Inclui status '1' (Sem problemas).")
@click.option("--incluir-ausente", is_flag=True, help="Inclui status 'ausente'.")
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_redacao_stats(
    c1: str | None,
    c2: str | None,
    c3: str | None,
    c4: str | None,
    c5: str | None,
    faixa: str | None,
    incluir_sem_problemas: bool,
    incluir_ausente: bool,
    as_json: bool,
) -> None:
    """Estatísticas reais Redação ENEM 2025: AV1-AV4, Nota Zero e gargalos C1-C5."""
    comp_raw = [c1, c2, c3, c4, c5]
    if any(v is not None for v in comp_raw) and not all(v is not None for v in comp_raw):
        raise click.UsageError(
            "Informe todas as cinco notas (--c1 --c2 --c3 --c4 --c5) ou nenhuma."
        )
    competencias: dict[CompetenciaCodigo, int] | None = None
    if all(v is not None for v in comp_raw):
        competencias = {
            "C1": int(cast(str, c1)),
            "C2": int(cast(str, c2)),
            "C3": int(cast(str, c3)),
            "C4": int(cast(str, c4)),
            "C5": int(cast(str, c5)),
        }
    try:
        entrada = EstatisticasRedacaoEnemInput(
            competencias=competencias,
            faixa=cast(FaixaRedacaoCode, faixa) if faixa is not None else None,
            incluir_sem_problemas=incluir_sem_problemas,
            incluir_ausente=incluir_ausente,
        )
        res = estatisticas_redacao_enem(entrada)
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(_format_cli_error(exc)) from exc

    top_div_comps = sorted(
        res.competencias_stats.items(),
        key=lambda item: (-item[1].div_av1_av2_pct, item[0]),
    )[:2]
    top_div_txt = ", ".join(
        f"{codigo} {stats.div_av1_av2_pct:.2f}%".replace(".", ",")
        for codigo, stats in top_div_comps
    )
    lines = [
        f"Redação ENEM {res.ano_referencia} | média geral={res.media_geral}",
        f"Denominadores: total_registros={res.denominadores.total_registros} | "
        f"avaliadas_n={res.denominadores.avaliadas_n} | "
        f"redacoes_validas_n={res.denominadores.redacoes_validas_n}",
        f"AV3={res.avaliadores.av3_pct}% | AV4={res.avaliadores.av4_pct}% "
        f"(subconjunto não exclusivo de AV3) | "
        f"|AV1-AV2|>100={res.avaliadores.div_total_gt_100_pct}% | "
        f"Divergência |AV1 - AV2| > 80 pts (top 2): {top_div_txt}",
    ]
    if res.comparativo_gargalos is not None:
        g = res.comparativo_gargalos.gargalo_principal
        lines.append(
            f"Gargalo principal ({res.comparativo_gargalos.faixa_atual} -> "
            f"{res.comparativo_gargalos.proxima_faixa}): "
            f"{g.codigo if g is not None else 'teto atingido'}"
        )
    lines.append(f"Aviso legal: {res.aviso_legal}")
    _emit_model(res, as_json, lines)


@main.command("enem-proprio")
@click.option(
    "-e",
    "--enem",
    "enem_specs",
    multiple=True,
    help="Edição no formato ANO:LC:CH:CN:MT:RED[:treineiro] (até 3 edições: 2024, 2025 e/ou 2026).",
)
@click.option("--ano", type=click.Choice(["2024", "2025", "2026"]), default="2026")
@click.option("--lc", help="Linguagens (atalho de edição única).")
@click.option("--ch", help="Ciências Humanas (atalho de edição única).")
@click.option("--cn", help="Ciências da Natureza (atalho de edição única).")
@click.option("--mt", help="Matemática (atalho de edição única).")
@click.option("--red", help="Redação (atalho de edição única).")
@click.option("--treineiro", is_flag=True, help="Marca a edição única como treineiro.")
@click.option(
    "--escola-publica",
    is_flag=True,
    help="Cursou Ensino Médio integralmente em escola pública.",
)
@click.option("--ppi", is_flag=True, help="Autodeclarado preto, pardo ou indígena.")
@click.option("--pcd", is_flag=True, help="Pessoa com deficiência (PcD).")
@click.option("--trans", is_flag=True, help="Pessoa trans, travesti ou não-binária.")
@click.option(
    "--instituicao",
    type=click.Choice(["TODAS", "USP", "UNICAMP", "UNESP"], case_sensitive=False),
    default="TODAS",
    show_default=True,
)
@click.option(
    "--grande-area",
    type=click.Choice(["", "Biológicas", "Exatas", "Humanas"]),
    default="",
    help="Filtro opcional por grande área do conhecimento.",
)
@click.option("--curso", default="", help="Filtro textual no nome do curso.")
@click.option("--campus", default="", help="Filtro textual no nome do campus ou unidade.")
@click.option("--somente-elegiveis", is_flag=True, help="Oculta ofertas inelegíveis.")
@click.option("--limite", type=int, default=20, show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON completa.")
def cmd_enem_proprio(
    enem_specs: tuple[str, ...],
    ano: str,
    lc: str | None,
    ch: str | None,
    cn: str | None,
    mt: str | None,
    red: str | None,
    treineiro: bool,
    escola_publica: bool,
    ppi: bool,
    pcd: bool,
    trans: bool,
    instituicao: str,
    grande_area: str,
    curso: str,
    campus: str,
    somente_elegiveis: bool,
    limite: int,
    as_json: bool,
) -> None:
    """Simula processos ENEM fora do SISU (ENEM-USP, Enem-Unicamp e Unesp-Enem) offline."""
    ctx = click.get_current_context()
    shortcut_flags = ("ano", "lc", "ch", "cn", "mt", "red", "treineiro")
    passed_shortcuts = [
        f"--{name}"
        for name in shortcut_flags
        if ctx.get_parameter_source(name) == click.core.ParameterSource.COMMANDLINE
    ]
    if enem_specs and passed_shortcuts:
        raise click.UsageError(
            "Não combine --enem/-e com atalhos de edição única ("
            + ", ".join(passed_shortcuts)
            + ")."
        )

    inst_lit = cast(Literal["TODAS", "USP", "UNICAMP", "UNESP"], instituicao.strip().upper())
    area_lit = cast(Literal["", "Biológicas", "Exatas", "Humanas"], grande_area)
    try:
        edicoes: list[NotasEnemEdicao] = [_parse_enem_spec(s) for s in enem_specs]
        if not edicoes:
            if lc is None or ch is None or cn is None or mt is None or red is None:
                raise click.UsageError(
                    "Informe --enem ANO:LC:CH:CN:MT:RED ou todas as notas "
                    "--lc --ch --cn --mt --red."
                )
            edicoes.append(
                NotasEnemEdicao(
                    ano=cast(Literal[2024, 2025, 2026], int(ano)),
                    linguagens=_dec_req(lc),
                    humanas=_dec_req(ch),
                    natureza=_dec_req(cn),
                    matematica=_dec_req(mt),
                    redacao=_dec_req(red),
                    treineiro=treineiro,
                )
            )
        entrada = EnemProprioInput(
            edicoes_enem=edicoes,
            escola_publica_integral=escola_publica,
            autodeclarado_ppi=ppi,
            pessoa_com_deficiencia=pcd,
            pessoa_trans=trans,
            instituicao=inst_lit,
            grande_area=area_lit,
            curso_busca=curso,
            campus_busca=campus,
            somente_elegiveis=somente_elegiveis,
            limite=limite,
        )
        res = simular_enem_fora_sisu(entrada)
    except click.ClickException:
        raise
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(f"Entrada inválida: {_format_cli_error(exc)}") from exc

    lines = [
        f"ENEM fora do SISU | edições={','.join(str(y) for y in res.edicoes_informadas)} | "
        f"elegíveis={res.total_ofertas_elegiveis}/{res.total_ofertas_avaliadas} "
        f"(exibidas: {len(res.ofertas)})",
    ]
    for inst in res.instituicoes:
        if inst.status_catalogo == "ativo":
            status_mod = (
                f"elegível ({','.join(inst.modalidades_elegiveis)})"
                if inst.elegivel_modalidade
                else "sem modalidade elegível"
            )
            if inst.inscricoes_inicio and inst.inscricoes_fim:
                prazo_txt = f"{inst.inscricoes_inicio}..{inst.inscricoes_fim}"
            elif inst.inscricoes_inicio:
                prazo_txt = f"a partir de {inst.inscricoes_inicio}"
            elif inst.inscricoes_fim:
                prazo_txt = f"até {inst.inscricoes_fim}"
            else:
                prazo_txt = "a confirmar no edital"
            lines.append(
                f"  [{inst.ies_sigla}] {inst.titulo} ({inst.banca}) | "
                f"prazo={prazo_txt} | "
                f"taxa={inst.taxa_inscricao_brl or 'n/d'} | {status_mod}"
            )
    for of in res.ofertas:
        st = "ELEGÍVEL" if of.elegivel else "INELEGÍVEL"
        nota = (
            f"{of.nota_final} (ENEM {of.melhor_edicao_ano})" if of.nota_final is not None else "-"
        )
        corte_txt = (
            f"corte AC ref.: {of.referencia_corte_ac}"
            if of.referencia_corte_ac is not None
            else "corte AC: não divulgado (sem estimativa)"
        )
        lines.append(
            f"  - [{st}] {of.ies_sigla} | {of.curso} ({of.campus}, {of.turno}) | "
            f"nota={nota} | {corte_txt}"
        )
    guias = [i.ies_sigla for i in res.instituicoes if i.status_catalogo == "guia_extensivel"]
    if guias:
        lines.append(f"Guias extensíveis (edital próprio): {', '.join(guias)}")
    lines.append(f"Aviso legal: {res.aviso_legal}")
    _emit_model(res, as_json, lines)


@main.command("serve")
def cmd_serve() -> None:
    """Inicia o servidor MCP v2 via transporte stdio (compatível com mcp-name registry)."""
    run_stdio()


if __name__ == "__main__":
    main()
