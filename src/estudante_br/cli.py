"""Interface de linha de comando (CLI Click) da plataforma estudante-br."""

from __future__ import annotations

import json
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Literal, cast

import click
from pydantic import BaseModel, ValidationError

from estudante_br import __version__
from estudante_br.acesso.fies_simulador import FiesSimulacaoInput, simular_fies_financeiro
from estudante_br.core.money import format_brl
from estudante_br.core.params import list_competencias, load_params
from estudante_br.core.snapshot import load_sisu_catalog, update_sisu_snapshot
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
from estudante_br.mcp_server import run_stdio
from estudante_br.sisu.cotas import CotasInput, classificar_cotas_sisu
from estudante_br.sisu.engine import (
    NotasEnemEdicao,
    SisuSimulacaoInput,
    simular_sisu_multi_enem,
)


def _dec_opt(raw: str | None) -> Decimal | None:
    if raw is None:
        return None
    try:
        return Decimal(raw.replace(",", "."))
    except InvalidOperation as exc:
        raise click.BadParameter(f"Valor numérico inválido: '{raw}'.") from exc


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
            limite=limite,
            competencia=competencia,
        )
        res = simular_sisu_multi_enem(entrada)
    except (ValidationError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc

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
        lines.append(
            f"- {item.ies_sigla} ({item.uf}) | {item.curso} [{item.grau}/{item.turno}] | "
            f"melhor ENEM {item.melhor_edicao_ano}: {item.nota_ponderada_sem_bonus} | {corte_info}"
        )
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
        raise click.ClickException(str(exc)) from exc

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
        raise click.ClickException(str(exc)) from exc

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
        raise click.ClickException(str(exc)) from exc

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
        raise click.ClickException(str(exc)) from exc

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
        raise click.ClickException(str(exc)) from exc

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
        raise click.ClickException(str(exc)) from exc

    lines = [
        f"CIE/DNE: {res.direito_meia_entrada_estudante} | "
        f"ID Jovem: {res.direito_meia_entrada_id_jovem}",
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
        raise click.ClickException(str(exc)) from exc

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
@click.option("--check-only", is_flag=True, help="Apenas verifica se há nova release sem baixar.")
@click.option("--tag", default=None, help="Tag específica (ex.: data-sisu-2027-01).")
@click.option("--repo", default="vstiago/estudante-br", show_default=True)
@click.option("--cache-dir", type=click.Path(path_type=Path), default=None)
@click.option("--json", "as_json", is_flag=True, help="Emite resposta JSON.")
def cmd_update_data(
    check_only: bool,
    tag: str | None,
    repo: str,
    cache_dir: Path | None,
    as_json: bool,
) -> None:
    """Atualiza opcionalmente o catálogo SISU via GitHub Releases (SHA-256 verificado)."""
    try:
        res = update_sisu_snapshot(
            repo=repo,
            tag=tag,
            cache_dir=cache_dir,
            check_only=check_only,
        )
    except Exception as exc:
        raise click.ClickException(str(exc)) from exc

    _emit_model(res, as_json, [f"[{res.tag_release}] {res.mensagem}"])


@main.command("serve")
def cmd_serve() -> None:
    """Inicia o servidor MCP v2 via transporte stdio (compatível com mcp-name registry)."""
    run_stdio()


if __name__ == "__main__":
    main()
