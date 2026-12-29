"""Testes de decodificação ENEM, Delta vs. Pares, tendência e UI em /escolas/ (#98)."""

from __future__ import annotations

import copy
import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest
from etl.compile_escolas_uf import EnemSchoolStats, encode_enem_shard_payload
from etl.schema import assert_zero_pii

from estudante_br.basica import (
    AVISO_LGPD_ENEM_ESCOLAS,
    MIN_ENEM_ESCOLA_N,
    MIN_PEER_GROUP_ESCOLAS,
    NOTA_METODOLOGICA_RED_ZEROS,
    EscolasBuscaInput,
    buscar_escolas_basica,
    buscar_escolas_com_catalogo,
    calcular_media_4obj,
    classificar_faixa_ideb_em,
    decode_enem_escolas_payload,
)
from estudante_br.basica.escolas import BIT_MED

ROOT = Path(__file__).resolve().parent.parent
INDEX_HTML = ROOT / "web" / "index.html"
ESCOLAS_JS = ROOT / "web" / "js" / "escolas.js"
UI_BASICA_JS = ROOT / "web" / "js" / "app" / "ui-educacao-basica.js"
STYLES_CSS = ROOT / "web" / "styles.css"
SW_JS = ROOT / "web" / "sw.js"
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
DF_SAMPLE_PATH = FIXTURES_DIR / "escolas_DF_sample.json.gz"
DF_MANIFEST_PATH = FIXTURES_DIR / "escolas_manifest_sample.json"


def _make_school_row(
    co_ent: int,
    nome: str,
    *,
    mun_idx: int = 0,
    bairro_idx: int = 0,
    rede_code: int = 2,
    loc_code: int = 1,
    etapas_mask: int = BIT_MED,
    rec_mask: int = 0,
    matriculas: int = 500,
    ideb: list[float | None] | None = None,
) -> list[Any]:
    return [
        co_ent,
        nome,
        mun_idx,
        bairro_idx,
        rede_code,
        loc_code,
        etapas_mask,
        rec_mask,
        matriculas,
        ideb,
    ]


def _make_stats(
    n: int,
    cn: tuple[int, int, int],
    ch: tuple[int, int, int],
    lc: tuple[int, int, int],
    mt: tuple[int, int, int],
    red: tuple[int, int, int] | None,
) -> EnemSchoolStats:
    return (n, cn, ch, lc, mt, red)


def _build_shared_ce_shard() -> dict[str, Any]:
    """Fixture compartilhada Python + JS com pares suficientes, insuficientes e bordas."""
    # 6 escolas estaduais do CE na faixa 5_0_a_5_9 em 2025 -> peer_count=6 >= 5
    # Medias 4obj em 2025:
    # 23000010: (500,500,501,501) -> 2002/4 = 500.5 -> 501 (ROUND_HALF_UP!)
    # 23000020: (520,520,520,520) -> 520
    # 23000030: (530,530,530,530) -> 530
    # 23000040: (540,540,540,540) -> 540
    # 23000050: (560,560,560,560) -> 560
    # 23000060: (580,580,580,580) -> 580
    # Mediana dos 6 pares = half_up(530 + 540, 2) = 535.
    # RED disponivel em apenas 4 das 6 escolas -> mediana_pares RED deve ser None!
    rows = [
        _make_school_row(
            23000010, "EEMTI Alfa", mun_idx=0, rede_code=2, ideb=[None, None, None, None, 5.0, 4.7]
        ),
        _make_school_row(
            23000020, "EEMTI Beta", mun_idx=0, rede_code=2, ideb=[None, None, None, None, 5.2, 4.8]
        ),
        _make_school_row(
            23000030, "EEMTI Gama", mun_idx=1, rede_code=2, ideb=[None, None, None, None, 5.4, 5.0]
        ),
        _make_school_row(
            23000040, "EEMTI Delta", mun_idx=1, rede_code=2, ideb=[None, None, None, None, 5.6, 5.1]
        ),
        _make_school_row(
            23000050,
            "EEMTI Epsilon",
            mun_idx=1,
            rede_code=2,
            ideb=[None, None, None, None, 5.8, 5.3],
        ),
        _make_school_row(
            23000060, "EEMTI Zeta", mun_idx=1, rede_code=2, ideb=[None, None, None, None, 5.9, 5.5]
        ),
        # Escola federal unica -> peer_count=1 < 5 -> pares_insuficientes
        _make_school_row(
            23000070, "IFCE Unico", mun_idx=0, rede_code=1, ideb=[None, None, None, None, 6.2, 6.0]
        ),
        # Escola privada sem IDEB EM -> faixa sem_ideb_em, peer_count=1
        _make_school_row(23000080, "Colegio Privado Sem IDEB", mun_idx=0, rede_code=4, ideb=None),
        # Escola com EM mas ausente no ENEM -> amostra_insuficiente
        _make_school_row(
            23000090,
            "EEMTI Amostra Pequena",
            mun_idx=0,
            rede_code=2,
            etapas_mask=BIT_MED,
            ideb=[None, None, None, None, 4.5, 4.2],
        ),
        # Escola somente Fundamental (sem BIT_MED) e ausente no ENEM -> sem_ensino_medio
        _make_school_row(
            23000100,
            "EEF Sem Medio",
            mun_idx=0,
            rede_code=3,
            etapas_mask=4 | 8,
            ideb=[5.5, 5.1, 5.2, 4.9, None, None],
        ),
        # Escola sem BIT_MED no Censo mas presente no ENEM -> disponivel
        _make_school_row(
            23000110,
            "EJA Enem Presente",
            mun_idx=0,
            rede_code=2,
            etapas_mask=32,
            ideb=None,
        ),
    ]

    enem_by_year: dict[str, dict[int, EnemSchoolStats]] = {
        "2024": {
            # Alfa: ambos os anos, RED presente em ambos
            23000010: _make_stats(
                20,
                (480, 490, 500),
                (470, 490, 510),
                (485, 495, 505),
                (490, 505, 520),
                (520, 600, 680),
            ),
            # Beta: ambos os anos, RED ausente em 2024 -> delta_red None
            23000020: _make_stats(
                15, (500, 510, 520), (500, 510, 520), (500, 510, 520), (500, 510, 520), None
            ),
            # Gama: ambos os anos, ZERO delta na media_4obj
            23000030: _make_stats(
                18,
                (530, 530, 530),
                (520, 530, 540),
                (525, 530, 535),
                (510, 530, 550),
                (560, 640, 720),
            ),
            # Privada: so 2024 -> tendencia None, delta_pares usa ano 2024
            23000080: _make_stats(
                12,
                (600, 620, 640),
                (600, 620, 640),
                (600, 620, 640),
                (600, 620, 640),
                (700, 760, 820),
            ),
        },
        "2025": {
            23000010: _make_stats(
                25,
                (490, 500, 510),
                (490, 500, 510),
                (495, 501, 515),
                (490, 501, 520),
                (540, 640, 700),
            ),
            23000020: _make_stats(
                14,
                (510, 520, 530),
                (510, 520, 530),
                (510, 520, 530),
                (510, 520, 530),
                (600, 660, 720),
            ),
            23000030: _make_stats(
                19,
                (520, 530, 540),
                (520, 530, 540),
                (520, 530, 540),
                (520, 530, 540),
                (580, 650, 710),
            ),
            23000040: _make_stats(
                22, (530, 540, 550), (530, 540, 550), (530, 540, 550), (530, 540, 550), None
            ),
            23000050: _make_stats(
                30, (550, 560, 570), (550, 560, 570), (550, 560, 570), (550, 560, 570), None
            ),
            23000060: _make_stats(
                28,
                (570, 580, 590),
                (570, 580, 590),
                (570, 580, 590),
                (570, 580, 590),
                (680, 740, 800),
            ),
            23000070: _make_stats(
                40,
                (610, 620, 630),
                (610, 620, 630),
                (610, 620, 630),
                (610, 620, 630),
                (700, 760, 820),
            ),
            23000110: _make_stats(
                10,
                (440, 450, 460),
                (440, 450, 460),
                (440, 450, 460),
                (440, 450, 460),
                (0, 400, 520),
            ),
        },
    }
    enem_payload, _counts, _distinct = encode_enem_shard_payload(enem_by_year)
    assert enem_payload is not None
    return {
        "schema_version": "1.0",
        "uf": "CE",
        "ano_censo": 2024,
        "ano_ideb": 2025,
        "tables": {"municipios": ["Fortaleza", "Sobral"], "bairros": ["Centro"]},
        "escolas": rows,
        "enem": enem_payload,
    }


def _build_df_estadual_tie_shard() -> dict[str, Any]:
    """5 escolas estaduais/distritais do DF na mesma faixa com empate exato na mediana."""
    rows = [
        _make_school_row(
            53000010 + i * 10,
            f"CED 0{i + 1}",
            rede_code=2,
            ideb=[None, None, None, None, 5.1, 4.9],
        )
        for i in range(5)
    ]
    # Medias: 500, 510, 520, 530, 540 -> mediana = 520
    enem_2025: dict[int, EnemSchoolStats] = {}
    for i in range(5):
        s = 500 + i * 10
        enem_2025[53000010 + i * 10] = _make_stats(
            12, (s, s, s), (s, s, s), (s, s, s), (s, s, s), (600, 600 + i * 20, 700)
        )
    enem_payload, _c, _d = encode_enem_shard_payload({"2025": enem_2025})
    assert enem_payload is not None
    return {
        "schema_version": "1.0",
        "uf": "DF",
        "ano_censo": 2024,
        "ano_ideb": 2025,
        "tables": {"municipios": ["Brasília"], "bairros": ["Asa Sul"]},
        "escolas": rows,
        "enem": enem_payload,
    }


def test_decode_enem_escolas_valid_and_invalid_cases() -> None:
    shard = _build_shared_ce_shard()
    valid = copy.deepcopy(shard["enem"])
    decoded = decode_enem_escolas_payload(valid)
    assert decoded["format"] == "col_delta_p50_iqr_v1"
    assert decoded["min_n"] == MIN_ENEM_ESCOLA_N
    assert decoded["red_inclui_zeros"] is True
    assert decoded["anos"]["2025"][23000010]["CN"] == (490, 500, 510)
    assert decoded["anos"]["2025"][23000040]["RED"] is None
    assert decoded["anos"]["2025"][23000110]["RED"] == (0, 400, 520)

    # Nao-dict
    with pytest.raises(ValueError, match="objeto JSON"):
        decode_enem_escolas_payload(["invalido"])

    # Chave extra
    bad = copy.deepcopy(valid)
    bad["extra"] = 1
    with pytest.raises(ValueError, match="não permitidas"):
        decode_enem_escolas_payload(bad)

    # Chave ausente
    bad = copy.deepcopy(valid)
    del bad["red_inclui_zeros"]
    with pytest.raises(ValueError, match="ausentes"):
        decode_enem_escolas_payload(bad)

    # Formato invalido
    bad = copy.deepcopy(valid)
    bad["format"] = "outro_v2"
    with pytest.raises(ValueError, match="Formato ENEM"):
        decode_enem_escolas_payload(bad)

    # min_n < 10, bool e float
    for bad_min in (9, True, 10.0, "10"):
        bad = copy.deepcopy(valid)
        bad["min_n"] = bad_min
        with pytest.raises(ValueError, match="min_n"):
            decode_enem_escolas_payload(bad)

    # red_inclui_zeros != True
    for bad_flag in (False, 1, None, "true"):
        bad = copy.deepcopy(valid)
        bad["red_inclui_zeros"] = bad_flag
        with pytest.raises(ValueError, match="red_inclui_zeros"):
            decode_enem_escolas_payload(bad)

    # Areas incorretas
    bad = copy.deepcopy(valid)
    bad["areas"] = ["CN", "CH", "LC", "MT"]
    with pytest.raises(ValueError, match="Áreas"):
        decode_enem_escolas_payload(bad)

    # Ano nao permitido
    bad = copy.deepcopy(valid)
    bad["anos"]["2023"] = bad["anos"]["2024"]
    with pytest.raises(ValueError, match="Ano ENEM"):
        decode_enem_escolas_payload(bad)

    # Delta escolar <= 0 ou bool
    for bad_delta in (0, -5, True):
        bad = copy.deepcopy(valid)
        bad["anos"]["2025"]["e"][1] = bad_delta
        with pytest.raises(ValueError, match="Delta de código"):
            decode_enem_escolas_payload(bad)

    # Codigo INEP fora da faixa de 8 digitos
    bad = copy.deepcopy(valid)
    bad["anos"]["2025"]["e"][0] = 9999999
    with pytest.raises(ValueError, match="8 dígitos"):
        decode_enem_escolas_payload(bad)

    # n < min_n ou bool
    for bad_n in (9, True, 12.0):
        bad = copy.deepcopy(valid)
        bad["anos"]["2025"]["n"][0] = bad_n
        with pytest.raises(ValueError, match="k-anonymity"):
            decode_enem_escolas_payload(bad)

    # Tripla RED parcialmente nula
    bad = copy.deepcopy(valid)
    bad["anos"]["2025"]["c"][12][0] = None
    with pytest.raises(ValueError, match="parcialmente nula"):
        decode_enem_escolas_payload(bad)

    # Area objetiva nula
    bad = copy.deepcopy(valid)
    bad["anos"]["2025"]["c"][0][0] = None
    bad["anos"]["2025"]["c"][1][0] = None
    bad["anos"]["2025"]["c"][2][0] = None
    with pytest.raises(ValueError, match="objetiva CN ausente"):
        decode_enem_escolas_payload(bad)

    # p50 bool/float, lo negativo, p25 < 0, p75 > 1000
    bad = copy.deepcopy(valid)
    bad["anos"]["2025"]["c"][0][0] = True
    with pytest.raises(ValueError, match="não-inteiros"):
        decode_enem_escolas_payload(bad)

    bad = copy.deepcopy(valid)
    bad["anos"]["2025"]["c"][1][0] = -1
    with pytest.raises(ValueError, match="negativos"):
        decode_enem_escolas_payload(bad)

    bad = copy.deepcopy(valid)
    bad["anos"]["2025"]["c"][1][0] = 501  # p25 = 500 - 501 = -1
    with pytest.raises(ValueError, match="Faixa IQR inválida"):
        decode_enem_escolas_payload(bad)

    bad = copy.deepcopy(valid)
    bad["anos"]["2025"]["c"][2][0] = 501  # p75 = 500 + 501 = 1001
    with pytest.raises(ValueError, match="Faixa IQR inválida"):
        decode_enem_escolas_payload(bad)


def test_classificar_faixa_ideb_em_e_media_4obj_half_up() -> None:
    assert classificar_faixa_ideb_em(None) == "sem_ideb_em"
    assert classificar_faixa_ideb_em(3.9) == "ate_3_9"
    assert classificar_faixa_ideb_em(4.0) == "4_0_a_4_9"
    assert classificar_faixa_ideb_em(4.9) == "4_0_a_4_9"
    assert classificar_faixa_ideb_em(5.0) == "5_0_a_5_9"
    assert classificar_faixa_ideb_em(5.9) == "5_0_a_5_9"
    assert classificar_faixa_ideb_em(6.0) == "6_0_ou_mais"
    assert classificar_faixa_ideb_em(7.5) == "6_0_ou_mais"

    for bad_ideb in (True, "5.0", 0, -1.0, 10.1, float("nan"), float("inf")):
        with pytest.raises(ValueError, match="IDEB EM"):
            classificar_faixa_ideb_em(bad_ideb)

    # ROUND_HALF_UP exato em .00, .25, .50 e .75
    assert calcular_media_4obj(500, 500, 500, 500) == 500
    assert calcular_media_4obj(500, 500, 500, 501) == 500
    assert calcular_media_4obj(500, 500, 501, 501) == 501
    assert calcular_media_4obj(500, 501, 501, 501) == 501

    with pytest.raises(ValueError, match="Mediana inválida"):
        calcular_media_4obj(True, 500, 500, 500)
    with pytest.raises(ValueError, match="Mediana inválida"):
        calcular_media_4obj(1001, 500, 500, 500)


def test_delta_pares_tendencia_e_motivos_ausencia_python() -> None:
    shard = _build_shared_ce_shard()
    # Filtra apenas Fortaleza para provar que o grupo de pares continua usando TODA a UF (6 escolas)
    res_fort = buscar_escolas_com_catalogo(
        EscolasBuscaInput(uf="CE", municipio_busca="Fortaleza", limite=20),
        shard,
    )
    assert res_fort.enem_disponivel_no_shard is True
    assert res_fort.enem_anos_disponiveis == ["2024", "2025"]
    assert res_fort.enem_red_inclui_zeros is True
    assert res_fort.enem_min_n == MIN_ENEM_ESCOLA_N
    assert AVISO_LGPD_ENEM_ESCOLAS in res_fort.alertas
    assert NOTA_METODOLOGICA_RED_ZEROS in res_fort.alertas
    by_id = {e.co_entidade: e for e in res_fort.escolas}

    # Alfa (23000010): media 2025 = 501, pares (6 escolas CE estaduais 5.0-5.9) mediana = 535
    alfa = by_id[23000010]
    assert alfa.enem_status == "disponivel"
    assert alfa.faixa_ideb_em == "5_0_a_5_9"
    assert alfa.enem_anos["2025"].media_4obj == 501
    assert alfa.enem_anos["2024"].media_4obj == 495
    assert alfa.enem_delta_pares is not None
    assert alfa.enem_delta_pares.status == "ok"
    assert alfa.enem_delta_pares.peer_count == 6
    assert alfa.enem_delta_pares.mediana_pares_media_4obj == 535
    assert alfa.enem_delta_pares.delta_media_4obj == -34
    assert alfa.enem_delta_pares.direcao == "abaixo"
    assert alfa.enem_delta_pares.mediana_pares_por_area["RED"] is None  # so 4 com RED < 5
    assert alfa.enem_delta_pares.delta_por_area["RED"] is None
    assert (
        alfa.enem_delta_pares.resumo
        == "\u221234 pts abaixo da mediana das escolas estaduais do CE "
        "na faixa IDEB EM 5,0\u20135,9 (grupo de 6 escolas, ENEM 2025)"
    )
    # Tendencia 2024->2025
    assert alfa.enem_tendencia_2024_2025 is not None
    assert alfa.enem_tendencia_2024_2025.delta_cn == 10
    assert alfa.enem_tendencia_2024_2025.delta_ch == 10
    assert alfa.enem_tendencia_2024_2025.delta_lc == 6
    assert alfa.enem_tendencia_2024_2025.delta_mt == -4
    assert alfa.enem_tendencia_2024_2025.delta_red == 40
    assert alfa.enem_tendencia_2024_2025.delta_media_4obj == 6

    # Beta (23000020): RED ausente em 2024 -> delta_red None
    beta = by_id[23000020]
    assert beta.enem_tendencia_2024_2025 is not None
    assert beta.enem_tendencia_2024_2025.delta_red is None
    assert beta.enem_tendencia_2024_2025.delta_media_4obj == 10

    # IFCE Unico (23000070): grupo federal com 1 escola -> pares_insuficientes
    ifce = by_id[23000070]
    assert ifce.enem_status == "disponivel"
    assert ifce.enem_delta_pares is not None
    assert ifce.enem_delta_pares.status == "pares_insuficientes"
    assert ifce.enem_delta_pares.peer_count == 1
    assert ifce.enem_delta_pares.min_pares_exigido == MIN_PEER_GROUP_ESCOLAS
    assert ifce.enem_delta_pares.delta_media_4obj is None
    assert ifce.enem_delta_pares.mediana_pares_media_4obj is None
    assert "apenas 1 unidade entre as" in ifce.enem_delta_pares.resumo
    assert "insuficiente" in ifce.enem_delta_pares.resumo.lower()

    # Privada sem IDEB (23000080): apenas 2024 -> tendencia None, faixa sem_ideb_em
    priv = by_id[23000080]
    assert priv.faixa_ideb_em == "sem_ideb_em"
    assert priv.enem_tendencia_2024_2025 is None
    assert priv.enem_delta_pares is not None
    assert priv.enem_delta_pares.ano_referencia == "2024"
    assert priv.enem_delta_pares.status == "pares_insuficientes"

    # Amostra insuficiente e sem ensino medio
    assert by_id[23000090].enem_status == "amostra_insuficiente"
    assert by_id[23000100].enem_status == "sem_ensino_medio"
    # Presente no ENEM mesmo sem BIT_MED no Censo
    assert by_id[23000110].enem_status == "disponivel"

    # Consulta UF inteira para testar Zeta acima e Gama tendencia 0
    res_all = buscar_escolas_com_catalogo(EscolasBuscaInput(uf="CE", limite=20), shard)
    all_by_id = {e.co_entidade: e for e in res_all.escolas}
    zeta = all_by_id[23000060]
    assert zeta.enem_delta_pares is not None
    assert zeta.enem_delta_pares.direcao == "acima"
    assert zeta.enem_delta_pares.delta_media_4obj == 45
    assert zeta.enem_delta_pares.resumo.startswith("+45 pts acima")
    assert all_by_id[23000030].enem_tendencia_2024_2025 is not None
    assert all_by_id[23000030].enem_tendencia_2024_2025.delta_media_4obj == 0

    # Zero-PII nos resultados serializados (UF inteira e filtrado)
    assert_zero_pii(res_fort.model_dump(mode="json"), context="escolas_ce_fortaleza_result")
    assert_zero_pii(res_all.model_dump(mode="json"), context="escolas_ce_result")

    # Escola sem ENEM com ideb[4] invalido nao pode derrubar a UF inteira em _build_peer_benchmarks
    shard_bad_no_enem = copy.deepcopy(shard)
    shard_bad_no_enem["escolas"].append(
        _make_school_row(
            23999990,
            "Escola Sem ENEM Com IDEB Invalido",
            mun_idx=0,
            rede_code=2,
            ideb=[None, None, None, None, 99.0, None],
        )
    )
    res_guarded = buscar_escolas_com_catalogo(
        EscolasBuscaInput(uf="CE", municipio_busca="Sobral", limite=10),
        shard_bad_no_enem,
    )
    assert res_guarded.total_escolas_filtradas == 4

    # DF estadual/distrital + empate exato (delta == 0 -> na_mediana)
    df_shard = _build_df_estadual_tie_shard()
    df_res = buscar_escolas_com_catalogo(EscolasBuscaInput(uf="DF", limite=10), df_shard)
    assert AVISO_LGPD_ENEM_ESCOLAS in df_res.alertas
    assert NOTA_METODOLOGICA_RED_ZEROS in df_res.alertas
    assert_zero_pii(df_res.model_dump(mode="json"), context="escolas_df_result")
    df_by_id = {e.co_entidade: e for e in df_res.escolas}
    mid = df_by_id[53000030]
    assert mid.enem_delta_pares is not None
    assert mid.enem_delta_pares.status == "ok"
    assert mid.enem_delta_pares.delta_media_4obj == 0
    assert mid.enem_delta_pares.direcao == "na_mediana"
    assert "estaduais/distritais do DF" in mid.enem_delta_pares.resumo
    assert mid.enem_delta_pares.resumo.startswith("= 0 pts")
    # RED disponivel nas 5 escolas -> benchmark RED calculado!
    assert mid.enem_delta_pares.mediana_pares_por_area["RED"] == 640
    assert mid.enem_delta_pares.delta_por_area["RED"] == 0


def test_legacy_shard_sem_enem_continua_compativel(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ESTUDANTE_BR_ESCOLAS_MANIFEST_PATH", str(DF_MANIFEST_PATH))
    res = buscar_escolas_basica(
        EscolasBuscaInput(uf="DF", limite=5),
        catalog_path=DF_SAMPLE_PATH,
    )
    assert res.enem_disponivel_no_shard is False
    assert res.enem_anos_disponiveis == []
    assert res.enem_red_inclui_zeros is False
    assert res.total_com_enem == 0
    assert AVISO_LGPD_ENEM_ESCOLAS not in res.alertas
    assert NOTA_METODOLOGICA_RED_ZEROS not in res.alertas
    assert all(e.enem_status == "sem_dados_enem_no_shard" for e in res.escolas)


@pytest.mark.skipif(shutil.which("node") is None, reason="node indisponível no ambiente local")
def test_escolas_python_js_parity_delta_pares_e_validacao() -> None:
    ce_shard = _build_shared_ce_shard()
    df_shard = _build_df_estadual_tie_shard()
    legacy_shard = copy.deepcopy(ce_shard)
    del legacy_shard["enem"]

    py_ce = buscar_escolas_com_catalogo(EscolasBuscaInput(uf="CE", limite=20), ce_shard).model_dump(
        mode="json"
    )
    py_ce_fort = buscar_escolas_com_catalogo(
        EscolasBuscaInput(uf="CE", municipio_busca="Fortaleza", limite=20), ce_shard
    ).model_dump(mode="json")
    py_df = buscar_escolas_com_catalogo(EscolasBuscaInput(uf="DF", limite=10), df_shard).model_dump(
        mode="json"
    )
    py_leg = buscar_escolas_com_catalogo(
        EscolasBuscaInput(uf="CE", limite=20), legacy_shard
    ).model_dump(mode="json")

    bad_payloads: list[dict[str, Any]] = [
        {**copy.deepcopy(ce_shard["enem"]), "min_n": 9},
        {**copy.deepcopy(ce_shard["enem"]), "min_n": True},
        {**copy.deepcopy(ce_shard["enem"]), "min_n": 10.5},
        {**copy.deepcopy(ce_shard["enem"]), "min_n": "10"},
        {**copy.deepcopy(ce_shard["enem"]), "red_inclui_zeros": False},
        {**copy.deepcopy(ce_shard["enem"]), "extra": 1},
    ]

    bad_n = copy.deepcopy(ce_shard["enem"])
    bad_n["anos"]["2025"]["n"][0] = 9
    bad_payloads.append(bad_n)

    bad_year = copy.deepcopy(ce_shard["enem"])
    bad_year["anos"]["2023"] = copy.deepcopy(bad_year["anos"]["2024"])
    bad_payloads.append(bad_year)

    bad_delta = copy.deepcopy(ce_shard["enem"])
    bad_delta["anos"]["2025"]["e"][1] = 0
    bad_payloads.append(bad_delta)

    bad_co = copy.deepcopy(ce_shard["enem"])
    bad_co["anos"]["2025"]["e"][0] = 9999999
    bad_payloads.append(bad_co)

    bad_lo = copy.deepcopy(ce_shard["enem"])
    bad_lo["anos"]["2025"]["c"][1][0] = -1
    bad_payloads.append(bad_lo)

    bad_p25 = copy.deepcopy(ce_shard["enem"])
    bad_p25["anos"]["2025"]["c"][1][0] = 501
    bad_payloads.append(bad_p25)

    bad_p75 = copy.deepcopy(ce_shard["enem"])
    bad_p75["anos"]["2025"]["c"][2][0] = 501
    bad_payloads.append(bad_p75)

    bad_obj_null = copy.deepcopy(ce_shard["enem"])
    bad_obj_null["anos"]["2025"]["c"][0][0] = None
    bad_obj_null["anos"]["2025"]["c"][1][0] = None
    bad_obj_null["anos"]["2025"]["c"][2][0] = None
    bad_payloads.append(bad_obj_null)

    bad_partial = copy.deepcopy(ce_shard["enem"])
    bad_partial["anos"]["2025"]["c"][12][0] = None
    bad_payloads.append(bad_partial)

    parity_blob = json.dumps(
        {
            "ce": ce_shard,
            "df": df_shard,
            "leg": legacy_shard,
            "pyCe": py_ce,
            "pyCeFort": py_ce_fort,
            "pyDf": py_df,
            "pyLeg": py_leg,
            "bads": bad_payloads,
        }
    )

    script = f"""
import assert from "node:assert/strict";
import {{
  buscarEscolasBasica,
  calcularMedia4Obj,
  classificarFaixaIdebEm,
  decodeEnemEscolasPayload,
}} from {json.dumps(ESCOLAS_JS.as_uri())};

assert.equal(classificarFaixaIdebEm(null), "sem_ideb_em");
assert.equal(classificarFaixaIdebEm(3.9), "ate_3_9");
assert.equal(classificarFaixaIdebEm(4.0), "4_0_a_4_9");
assert.equal(classificarFaixaIdebEm(5.0), "5_0_a_5_9");
assert.equal(classificarFaixaIdebEm(6.0), "6_0_ou_mais");
for (const badIdeb of [Number.NaN, Number.POSITIVE_INFINITY, 0, 10.1, true]) {{
  assert.throws(() => classificarFaixaIdebEm(badIdeb));
}}
assert.equal(calcularMedia4Obj(500, 500, 501, 501), 501);
assert.equal(calcularMedia4Obj(500, 500, 500, 501), 500);

const payload = JSON.parse({json.dumps(parity_blob)});

for (const bad of payload.bads) {{
  assert.throws(() => decodeEnemEscolasPayload(bad));
}}

function compare(jsRes, pyRes) {{
  assert.equal(jsRes.enem_disponivel_no_shard, pyRes.enem_disponivel_no_shard);
  assert.deepEqual(jsRes.enem_anos_disponiveis, pyRes.enem_anos_disponiveis);
  assert.equal(jsRes.enem_min_n, pyRes.enem_min_n);
  assert.equal(jsRes.enem_red_inclui_zeros, pyRes.enem_red_inclui_zeros);
  assert.equal(jsRes.total_com_enem, pyRes.total_com_enem);
  assert.deepEqual(jsRes.alertas, pyRes.alertas);
  assert.equal(jsRes.escolas.length, pyRes.escolas.length);
  for (let i = 0; i < jsRes.escolas.length; i += 1) {{
    const je = jsRes.escolas[i];
    const pe = pyRes.escolas[i];
    assert.equal(je.co_entidade, pe.co_entidade);
    assert.equal(je.faixa_ideb_em, pe.faixa_ideb_em);
    assert.equal(je.enem_status, pe.enem_status);
    assert.deepEqual(je.enem_anos, pe.enem_anos);
    assert.deepEqual(je.enem_tendencia_2024_2025, pe.enem_tendencia_2024_2025);
    assert.deepEqual(je.enem_delta_pares, pe.enem_delta_pares);
    assert.deepEqual(je.enem_delta_pares_por_ano, pe.enem_delta_pares_por_ano);
  }}
}}

compare(buscarEscolasBasica({{ uf: "CE", limite: 20 }}, payload.ce), payload.pyCe);
compare(
  buscarEscolasBasica({{ uf: "CE", municipio_busca: "Fortaleza", limite: 20 }}, payload.ce),
  payload.pyCeFort,
);
compare(buscarEscolasBasica({{ uf: "DF", limite: 10 }}, payload.df), payload.pyDf);
compare(buscarEscolasBasica({{ uf: "CE", limite: 20 }}, payload.leg), payload.pyLeg);
console.log("PARITY_OK");
"""
    proc = subprocess.run(
        ["node", "--input-type=module"],
        input=script,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    assert proc.returncode == 0, f"Falha Node: {proc.stderr}\n{proc.stdout}"
    assert "PARITY_OK" in proc.stdout


def test_smoke_ui_a11y_lgpd_red_e_sw_cache() -> None:
    escolas_js_raw = ESCOLAS_JS.read_bytes()
    ui_js_raw = UI_BASICA_JS.read_bytes()
    assert b"\r\n" not in escolas_js_raw
    assert b"\r\n" not in ui_js_raw

    escolas_js = escolas_js_raw.decode("utf-8")
    ui_js = ui_js_raw.decode("utf-8")
    html = INDEX_HTML.read_text(encoding="utf-8")
    css = STYLES_CSS.read_text(encoding="utf-8")
    sw = SW_JS.read_text(encoding="utf-8")

    # Exportacoes e helpers obrigatorios em escolas.js
    for sym in (
        "export const MIN_ENEM_ESCOLA_N = 10;",
        "export const MIN_PEER_GROUP_ESCOLAS = 5;",
        "export const AVISO_LGPD_ENEM_ESCOLAS =",
        "export const NOTA_METODOLOGICA_RED_ZEROS =",
        "export function classificarFaixaIdebEm(",
        "export function calcularMedia4Obj(",
        "export function decodeEnemEscolasPayload(",
        "divHalfUpBigInt",
    ):
        assert sym in escolas_js, f"Ausente em web/js/escolas.js: {sym}"

    # UI acessivel, avisos LGPD/RED/ausencias, nota nao-ranking e zero classes CSS inventadas
    for snippet in (
        'class="table-scroll" tabindex="0" role="region"',
        'class="data-table"',
        'class="sr-only"',
        'scope="col"',
        'scope="row"',
        'class="num"',
        "2024 Mediana (P25\\u2013P75)",
        "2025 Mediana (P25\\u2013P75)",
        "50% centrais",
        "AVISO_LGPD_ENEM_ESCOLAS",
        "NOTA_METODOLOGICA_RED_ZEROS",
        "Comparação contextual (não é ranking)",
        "Não constitui ranking nacional",
        "corte mínimo de privacidade",
        "pacote estadual de dados",
        "sem_dados_enem_no_shard",
        "sem_ensino_medio",
        "amostra_insuficiente",
        "Delta vs. Pares",
        "extraAlertas",
        "esc(dp.resumo)",
        "esc(e.escola)",
        "n &lt; ",
    ):
        assert snippet in ui_js, f"Ausente em ui-educacao-basica.js: {snippet}"

    # Input #esc-termo marcado como data-no-persist (evita gravar CO_ESCOLA em storage/URL)
    assert re.search(r'<input[^>]*id="esc-termo"[^>]*data-no-persist="true"', html)

    # Nenhuma persistencia de CO_ESCOLA ou notas em localStorage/sessionStorage
    for label, text in (("ui-educacao-basica.js", ui_js), ("escolas.js", escolas_js)):
        assert "localStorage" not in text, f"localStorage encontrado em {label}"
        assert "sessionStorage" not in text, f"sessionStorage encontrado em {label}"

    # Regressao CSS BLOCKER: body.is-tool-mode .badges-row deve ser escopado ao .site-header
    assert "body.is-tool-mode .site-header .badges-row" in css
    assert not re.search(r"body\.is-tool-mode\s+\.badges-row\b", css)
    assert not re.search(r"body\.is-tool-mode\s+\.brand-sub\b", css)

    # Todas as classes usadas no bloco de escolas existem em web/styles.css
    for cls in (
        ".table-scroll",
        ".data-table",
        ".sr-only",
        ".alert-box",
        ".alert-blue",
        ".alert-amber",
        ".alert-green",
        ".badge",
        ".badge-green",
        ".badge-amber",
        ".badge-blue",
        ".badge-neutral",
        ".badges-row",
        ".kpi-strip",
        ".kpi-box",
        ".kpi-label",
        ".kpi-val",
    ):
        assert cls in css, f"Classe CSS usada nao encontrada em web/styles.css: {cls}"

    # Bump do Service Worker e precache dos modulos de escolas
    assert 'const CACHE_NAME = "estudante-br-v0.14.0-eco2' in sw
    assert '"./js/escolas.js"' in sw
    assert '"./js/app/ui-educacao-basica.js"' in sw

    # Checagem simples de balanceamento de chaves/parenteses/colchetes no JS alterado
    for label, text in (("escolas.js", escolas_js), ("ui-educacao-basica.js", ui_js)):
        stripped = re.sub(r"/\*[\s\S]*?\*/", "", text)
        stripped = re.sub(r"(?<!:)//.*", "", stripped)
        assert stripped.count("{") == stripped.count("}"), f"Chaves desbalanceadas em {label}"
        assert stripped.count("(") == stripped.count(")"), f"Parenteses desbalanceados em {label}"
        assert stripped.count("[") == stripped.count("]"), f"Colchetes desbalanceados em {label}"
