"""Testes unitários, Zero-PII, Zero-Copyright e paridade Python Decimal vs JS BigInt (#40)."""

from __future__ import annotations

import copy
import gzip
import json
import subprocess
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import pytest
from etl.schema import assert_zero_copyright, assert_zero_pii
from pydantic import ValidationError

from estudante_br.acesso import (
    ENEM_PROPRIO_SCHEMA,
    EnemEdicaoInput,
    EnemProprioInput,
    decode_enem_proprio_catalog,
    load_enem_proprio_catalog,
    simular_enem_fora_sisu,
)
from estudante_br.core.citations import AVISO_LEGAL_ENEM_PROPRIO
from estudante_br.core.snapshot import ENEM_PROPRIO_CATALOG_FILENAME

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_CATALOG_PATH = (
    REPO_ROOT / "src" / "estudante_br" / "data" / "catalogs" / ENEM_PROPRIO_CATALOG_FILENAME
)


def _load_raw_catalog() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(
        gzip.decompress(RAW_CATALOG_PATH.read_bytes()).decode("utf-8")
    )
    return data


def _ed(
    ano: Literal[2024, 2025, 2026],
    *,
    lc: str | Decimal = "700",
    ch: str | Decimal = "700",
    cn: str | Decimal = "700",
    mt: str | Decimal = "700",
    red: str | Decimal = "700",
    treineiro: bool = False,
) -> EnemEdicaoInput:
    return EnemEdicaoInput(
        ano=ano,
        linguagens=Decimal(str(lc)),
        humanas=Decimal(str(ch)),
        natureza=Decimal(str(cn)),
        matematica=Decimal(str(mt)),
        redacao=Decimal(str(red)),
        treineiro=treineiro,
    )


def _find_oferta(ofertas: list[Any], oferta_id: str) -> Any:
    for item in ofertas:
        if item.id == oferta_id:
            return item
    raise AssertionError(f"Oferta {oferta_id!r} não encontrada no resultado.")


def _find_inst(insts: list[Any], inst_id: str) -> Any:
    for item in insts:
        if item.id == inst_id:
            return item
    raise AssertionError(f"Instituição {inst_id!r} não encontrada no resultado.")


def test_enem_usp_pesos_minimos_treineiro_e_trava() -> None:
    # FMUSP (3, 2, 2, 2, 2 -> soma 11) e Poli (2.5, 1.5, 2, 2.5, 1.5 -> soma 10)
    res = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[
                _ed(2025, cn="900", ch="900", lc="900", mt="900", red="900"),
                _ed(2026, cn="710", ch="650", lc="680", mt="740", red="820"),
            ],
            escola_publica_integral=True,
            autodeclarado_ppi=True,
            instituicao="usp",  # type: ignore[arg-type]
            limite=100,
        )
    )
    usp = _find_inst(res.instituicoes, "enem_usp")
    assert usp.taxa_inscricao_centavos == 5000
    assert usp.taxa_inscricao_brl == "R$ 50,00"
    assert usp.modalidades_elegiveis == ["AC", "EP", "PPI"]
    assert usp.edicoes_validas == [2026]
    assert "2025" in usp.edicoes_descartadas
    assert any("AC" in a and "primeiro" in a for a in usp.alertas_instituicao)
    assert any("3 opções" in a and "FUVEST" in a for a in usp.alertas_instituicao)
    assert res.aviso_legal == AVISO_LEGAL_ENEM_PROPRIO

    # Medicina FMUSP: (710*3 + 650*2 + 680*2 + 740*2 + 820*2) / 11 = 7910 / 11 = 719.0909...
    fmusp = _find_oferta(res.ofertas, "usp_med_sp")
    assert fmusp.melhor_edicao_ano == 2026
    assert fmusp.nota_final == Decimal("719.09")
    assert fmusp.elegivel is True
    assert fmusp.referencia_corte_ac is None

    # Poli: (710*2.5 + 650*1.5 + 680*2 + 740*2.5 + 820*1.5) / 10 = 7190 / 10 = 719.00
    poli = _find_oferta(res.ofertas, "usp_eng_civil_poli")
    assert poli.nota_final == Decimal("719.00")
    assert poli.elegivel is True

    # Eliminação < 500 em qualquer área (Medicina e Poli), preservando >2 casas (499.995 < 500.00)
    res_low = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[_ed(2026, cn="499.995", ch="700", lc="700", mt="700", red="800")],
            instituicao="USP",
        )
    )
    fmusp_low = _find_oferta(res_low.ofertas, "usp_med_sp")
    assert fmusp_low.elegivel is False
    assert fmusp_low.elegivel_nota is False
    assert any(
        "Ciências da Natureza" in m and "499.995 < 500.00" in m
        for m in fmusp_low.motivos_inelegibilidade
    )
    assert any("FUVEST" in a for a in fmusp_low.alertas_oferta)

    # USP sem min_*: redação 0 elimina, mas objetiva 0 não elimina automaticamente
    res_red0 = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[_ed(2026, cn="700", ch="700", lc="700", mt="700", red="0")],
            instituicao="USP",
        )
    )
    odonto_red0 = _find_oferta(res_red0.ofertas, "usp_odonto_sp")
    assert odonto_red0.elegivel is False
    assert any("Nota zero em Redação" in m for m in odonto_red0.motivos_inelegibilidade)

    res_obj0 = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[_ed(2026, cn="0", ch="700", lc="700", mt="700", red="700")],
            instituicao="USP",
        )
    )
    assert _find_oferta(res_obj0.ofertas, "usp_odonto_sp").elegivel is True

    # Treineiro em 2026 deixa USP sem edição válida
    res_tr = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[_ed(2026, treineiro=True)],
            instituicao="USP",
        )
    )
    assert res_tr.edicoes_treineiro_descartadas == [2026]
    fmusp_tr = _find_oferta(res_tr.ofertas, "usp_med_sp")
    assert fmusp_tr.elegivel is False
    assert fmusp_tr.melhor_edicao_ano is None
    assert fmusp_tr.nota_final is None
    assert any("Nenhuma edição válida" in m for m in fmusp_tr.motivos_inelegibilidade)


def test_enem_unicamp_afirmativas_padronizacao_redacao_e_zero() -> None:
    # Escola privada sem PcD/Trans -> inelegível na modalidade, orienta Vestibular Tradicional
    res_priv = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[_ed(2026, cn="750", ch="750", lc="750", mt="750", red="850")],
            instituicao="UNICAMP",
        )
    )
    uni = _find_inst(res_priv.instituicoes, "enem_unicamp")
    assert uni.permite_ampla_concorrencia is False
    assert uni.redacao_padronizada is True
    assert uni.taxa_inscricao_centavos == 5000
    assert uni.taxa_inscricao_brl == "R$ 50,00"
    assert uni.elegivel_modalidade is False
    assert uni.modalidades_elegiveis == []
    assert uni.motivo_modalidade is not None
    assert "Vestibular Tradicional da Unicamp" in uni.motivo_modalidade
    # Alerta metodológico obrigatório SEMPRE presente mesmo quando inelegível
    assert any(
        "NR = 500 + (N - M)*100/DP" in a and "redação maior que zero" in a
        for a in uni.alertas_instituicao
    )
    assert any("NR = 500 + (N - M)*100/DP" in a for a in res_priv.alertas)
    assert res_priv.total_ofertas_elegiveis == 0

    # PcD, Trans, EP, PPI elegíveis
    res_pcd = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[_ed(2026, cn="750", ch="700", lc="700", mt="700", red="700")],
            pessoa_com_deficiencia=True,
            instituicao="UNICAMP",
        )
    )
    assert _find_inst(res_pcd.instituicoes, "enem_unicamp").modalidades_elegiveis == ["PCD"]
    assert _find_oferta(res_pcd.ofertas, "unicamp_med").elegivel is True

    res_trans = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[_ed(2026, cn="750", ch="700", lc="700", mt="700", red="699.99")],
            pessoa_trans=True,
            instituicao="UNICAMP",
        )
    )
    assert _find_inst(res_trans.instituicoes, "enem_unicamp").modalidades_elegiveis == ["TRANS"]
    umed_low = _find_oferta(res_trans.ofertas, "unicamp_med")
    assert umed_low.elegivel is False
    assert any("Redação" in m and "700.00" in m for m in umed_low.motivos_inelegibilidade)

    # Escola privada com autodeclarado_ppi=True (sem escola_publica_integral) segue inelegível
    res_priv_ppi = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[_ed(2026, cn="750", ch="750", lc="750", mt="750", red="850")],
            autodeclarado_ppi=True,
            instituicao="UNICAMP",
        )
    )
    assert _find_inst(res_priv_ppi.instituicoes, "enem_unicamp").elegivel_modalidade is False
    assert res_priv_ppi.total_ofertas_elegiveis == 0

    # Zero em redação elimina na Unicamp mesmo sem min_red (ex.: farmácia)
    res_uni_red0 = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[_ed(2026, cn="750", ch="700", lc="700", mt="700", red="0")],
            escola_publica_integral=True,
            instituicao="UNICAMP",
        )
    )
    ufarm_r0 = _find_oferta(res_uni_red0.ofertas, "unicamp_farm")
    assert ufarm_r0.elegivel is False
    assert any("Nota zero em Redação" in m for m in ufarm_r0.motivos_inelegibilidade)

    # Zero em objetiva elimina na Unicamp mesmo sem piso confirmado (ex.: farmácia)
    res_zero = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[_ed(2026, cn="750", ch="700", lc="700", mt="0", red="800")],
            escola_publica_integral=True,
            autodeclarado_ppi=True,
            instituicao="UNICAMP",
        )
    )
    assert _find_inst(res_zero.instituicoes, "enem_unicamp").modalidades_elegiveis == ["EP", "PPI"]
    ufarm = _find_oferta(res_zero.ofertas, "unicamp_farm")
    assert ufarm.elegivel is False
    assert any("Nota zero em Matemática" in m for m in ufarm.motivos_inelegibilidade)


def test_unesp_melhor_edicao_empate_borda_1999_99_e_zero_objetiva() -> None:
    # Melhor edição 2025 vs 2026
    res_25 = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[
                _ed(2025, cn="750", ch="700", lc="750", mt="700", red="800"),
                _ed(2026, cn="650", ch="650", lc="650", mt="650", red="650"),
            ],
            escola_publica_integral=True,
            autodeclarado_ppi=True,
            instituicao="UNESP",
        )
    )
    unesp = _find_inst(res_25.instituicoes, "unesp_enem")
    assert unesp.taxa_inscricao_centavos == 2000
    assert unesp.taxa_inscricao_brl == "R$ 20,00"
    assert unesp.modalidades_elegiveis == ["SU", "SRVEBP", "SRVEBP_PPI"]
    assert any(">= 400" in a and "válidas" in a for a in unesp.alertas_instituicao)
    med_25 = _find_oferta(res_25.ofertas, "unesp_med_botucatu")
    assert med_25.melhor_edicao_ano == 2025
    assert med_25.elegivel is True
    assert set(med_25.comparativo_por_edicao) == {"2025", "2026"}

    # Empate exato prefere 2026
    res_tie = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[
                _ed(2025, cn="700", ch="700", lc="700", mt="700", red="700"),
                _ed(2026, cn="700", ch="700", lc="700", mt="700", red="700"),
            ],
            instituicao="UNESP",
        )
    )
    assert _find_oferta(res_tie.ofertas, "unesp_med_botucatu").melhor_edicao_ano == 2026

    # Borda exata soma = 1999.99 -> média simples exibe 400.00 mas REPROVA!
    res_1999 = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[_ed(2026, cn="399.99", ch="400", lc="400", mt="400", red="400")],
            instituicao="UNESP",
        )
    )
    med_1999 = _find_oferta(res_1999.ofertas, "unesp_med_botucatu")
    assert med_1999.media_simples_sem_pesos == Decimal("400.00")
    assert med_1999.elegivel_nota is False
    assert med_1999.elegivel is False
    assert any("1999.99 < 2000.00" in m for m in med_1999.motivos_inelegibilidade)

    # Borda exata soma = 2000.00 -> APROVA!
    res_2000 = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[_ed(2026, cn="400", ch="400", lc="400", mt="400", red="400")],
            instituicao="UNESP",
        )
    )
    med_2000 = _find_oferta(res_2000.ofertas, "unesp_med_botucatu")
    assert med_2000.media_simples_sem_pesos == Decimal("400.00")
    assert med_2000.elegivel is True

    # Média simples >= 400 (460) mas ponderada < 400 (325) -> APROVA pela regra oficial Unesp!
    res_simp_ok = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[_ed(2026, cn="100", ch="1000", lc="100", mt="1000", red="100")],
            instituicao="UNESP",
        )
    )
    med_simp_ok = _find_oferta(res_simp_ok.ofertas, "unesp_med_botucatu")
    assert med_simp_ok.media_simples_sem_pesos == Decimal("460.00")
    assert med_simp_ok.nota_final == Decimal("325.00")
    assert med_simp_ok.elegivel is True

    # Zero em objetiva elimina mesmo com média simples >= 400
    res_z = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[_ed(2026, cn="800", ch="0", lc="800", mt="800", red="800")],
            instituicao="UNESP",
        )
    )
    med_z = _find_oferta(res_z.ofertas, "unesp_med_botucatu")
    assert med_z.elegivel is False
    assert any("Nota zero em Ciências Humanas" in m for m in med_z.motivos_inelegibilidade)


def test_filtros_guias_extensiveis_zero_pii_e_zero_copyright() -> None:
    # Todas as 61 ofertas do catálogo devem ter referencia_corte_ac is None
    decoded_full, _manifest = load_enem_proprio_catalog()
    assert len(decoded_full.ofertas) == 61
    assert all(of.referencia_corte_ac is None for of in decoded_full.ofertas)

    # Zero-PII e Zero-Copyright no catálogo bruto e no resultado sem filtros (limite=200)
    raw_cat = _load_raw_catalog()
    assert_zero_pii(raw_cat, context="enem_proprio_catalog_raw")
    assert_zero_copyright(raw_cat, context="enem_proprio_catalog_raw")

    res_full = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[_ed(2026, cn="720", ch="700", lc="710", mt="760", red="800")],
            limite=200,
        )
    )
    assert res_full.total_ofertas_avaliadas == 61
    assert res_full.aviso_legal == AVISO_LEGAL_ENEM_PROPRIO
    assert any(
        "redação maior que zero" in (c.resumo or "")
        for c in res_full.citacoes_legais
        if "Unicamp" in c.norma
    )
    full_dump = res_full.model_dump(mode="json")
    assert_zero_pii(full_dump, context="enem_proprio_result_full")
    assert_zero_copyright(full_dump, context="enem_proprio_result_full")

    # Guia extensível UnB traz alerta de taxa de referência R$ 0,00
    unb = _find_inst(res_full.instituicoes, "acesso_enem_unb")
    assert unb.taxa_inscricao_centavos == 0
    assert unb.taxa_inscricao_brl == "R$ 0,00"
    assert any("R$ 0,00" in a for a in unb.alertas_instituicao)

    # Filtros combinados
    res = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[_ed(2026, cn="720", ch="700", lc="710", mt="760", red="800")],
            curso_busca="computacao",
            campus_busca="poli",
            grande_area="Exatas",
            somente_elegiveis=True,
            limite=5,
        )
    )
    assert res.schema_catalogo == ENEM_PROPRIO_SCHEMA
    assert res.total_ofertas_filtradas >= 1
    assert all(of.elegivel for of in res.ofertas)
    assert all(of.referencia_corte_ac is None for of in res.ofertas)
    assert any(of.id == "usp_eng_comp_poli" for of in res.ofertas)

    # Guias extensíveis sempre presentes nos resumos institucionais
    ext_ids = {inst.id for inst in res.instituicoes if inst.status_catalogo == "guia_extensivel"}
    assert ext_ids == {"acesso_enem_unb", "ps_ufpa", "enem_uerj"}

    # Zero-PII: rejeita chaves proibidas, extras e anos duplicados
    for bad_key in (
        "cpf",
        "nu_inscricao",
        "nu_sequencial",
        "co_escola",
        "nome",
        "extra_desconhecido",
    ):
        with pytest.raises(ValidationError):
            EnemProprioInput.model_validate(
                {"edicoes_enem": [_ed(2026).model_dump()], bad_key: "valor"}
            )
    with pytest.raises(ValidationError, match="no máximo um conjunto"):
        EnemProprioInput(edicoes_enem=[_ed(2026), _ed(2026)])
    with pytest.raises(ValidationError):
        EnemProprioInput(edicoes_enem=[_ed(2026)], curso_busca="123.456.789-01")
    with pytest.raises(ValidationError):
        EnemProprioInput(edicoes_enem=[_ed(2026)], campus_busca="teste@exemplo.com")


def test_decode_catalog_defensive_bounds() -> None:
    decoded, manifest = load_enem_proprio_catalog()
    assert decoded.schema_name == ENEM_PROPRIO_SCHEMA
    assert len(manifest.sha256) == 64

    raw = _load_raw_catalog()
    bad_schema = copy.deepcopy(raw)
    bad_schema["schema"] = "outro"
    with pytest.raises(ValueError, match="Schema inválido"):
        decode_enem_proprio_catalog(bad_schema)

    bad_idx = copy.deepcopy(raw)
    bad_idx["ofertas"][0][2] = len(bad_idx["strings"])
    with pytest.raises(ValueError, match="string interning"):
        decode_enem_proprio_catalog(bad_idx)

    bad_inst = copy.deepcopy(raw)
    bad_inst["ofertas"][0][1] = 99
    with pytest.raises(ValueError, match="inst_idx"):
        decode_enem_proprio_catalog(bad_inst)

    bad_peso = copy.deepcopy(raw)
    bad_peso["ofertas"][0][7] = 0
    with pytest.raises(ValueError, match="Peso inválido"):
        decode_enem_proprio_catalog(bad_peso)

    bad_bool = copy.deepcopy(raw)
    bad_bool["instituicoes"][0][12] = 1
    with pytest.raises(ValueError, match="bool"):
        decode_enem_proprio_catalog(bad_bool)

    bad_meta = copy.deepcopy(raw)
    bad_meta["nota"] = 123
    with pytest.raises(ValueError, match="Metadado 'nota'"):
        decode_enem_proprio_catalog(bad_meta)

    bad_dup_det = copy.deepcopy(raw)
    bad_dup_det["instituicoes"][0][19].append(list(bad_dup_det["instituicoes"][0][19][0]))
    with pytest.raises(ValueError, match="Chave duplicada"):
        decode_enem_proprio_catalog(bad_dup_det)

    # Teste de of.min_geral ponderado independente (sem media_minima_geral_sem_pesos)
    syn = copy.deepcopy(raw)
    syn["instituicoes"][0][15] = None  # garantia sem_pesos = None
    syn["ofertas"][0][17] = 600  # min_geral ponderado independente
    syn_res = simular_enem_fora_sisu(
        EnemProprioInput(
            edicoes_enem=[_ed(2026, cn="599.99", ch="600", lc="600", mt="600", red="600")],
            instituicao="USP",
        ),
        syn,
    )
    syn_med = _find_oferta(syn_res.ofertas, "usp_med_sp")
    assert syn_med.elegivel_nota is False
    assert any(
        "Média ponderada abaixo do mínimo geral" in m for m in syn_med.motivos_inelegibilidade
    )

    # Teste de orientação genérica quando outra IES não permite AC
    syn_no_ac = copy.deepcopy(raw)
    syn_no_ac["instituicoes"][0][12] = False
    syn_no_ac["instituicoes"][0][14] = []
    syn_no_ac_res = simular_enem_fora_sisu(
        EnemProprioInput(edicoes_enem=[_ed(2026)], instituicao="USP"),
        syn_no_ac,
    )
    usp_no_ac = _find_inst(syn_no_ac_res.instituicoes, "enem_usp")
    assert usp_no_ac.motivo_modalidade is not None
    assert "consulte o vestibular tradicional oficial" in usp_no_ac.motivo_modalidade


def test_round_half_up_dot_xx5_and_full_node_parity_stdin() -> None:
    raw_catalog = _load_raw_catalog()
    _decoded, manifest = load_enem_proprio_catalog()

    scenarios: list[dict[str, Any]] = [
        # 1. Completo todas IES + perfil público PPI (com Poli .025 -> .03!)
        {
            "edicoes_enem": [
                {
                    "ano": 2025,
                    "linguagens": "700.00",
                    "humanas": "700.00",
                    "natureza": "700.02",
                    "matematica": "700.00",
                    "redacao": "700.00",
                    "treineiro": False,
                },
                {
                    "ano": 2026,
                    "linguagens": "700.00",
                    "humanas": "700.00",
                    "natureza": "700.10",
                    "matematica": "700.00",
                    "redacao": "700.00",
                    "treineiro": False,
                },
            ],
            "escola_publica_integral": True,
            "autodeclarado_ppi": True,
            "limite": 100,
        },
        # 2. Escola privada sem PcD/Trans (Unicamp inelegível, orienta Vestibular Tradicional)
        {
            "edicoes_enem": [
                {
                    "ano": 2026,
                    "linguagens": "710.50",
                    "humanas": "680.25",
                    "natureza": "740.75",
                    "matematica": "790.10",
                    "redacao": "860.00",
                }
            ],
            "instituicao": "TODAS",
            "limite": 60,
        },
        # 3. Unesp borda exata soma 1999.99 -> exibe 400.00 mas REPROVA!
        {
            "edicoes_enem": [
                {
                    "ano": 2026,
                    "linguagens": "400",
                    "humanas": "400",
                    "natureza": "399.99",
                    "matematica": "400",
                    "redacao": "400",
                }
            ],
            "instituicao": "unesp",
        },
        # 4. Unesp borda exata soma 2000.00 -> APROVA!
        {
            "edicoes_enem": [
                {
                    "ano": 2026,
                    "linguagens": "400",
                    "humanas": "400",
                    "natureza": "400",
                    "matematica": "400",
                    "redacao": "400",
                }
            ],
            "instituicao": "UNESP",
        },
        # 5. Unesp média simples >= 400 mas ponderada < 400 + edição 2025 vence 2026 zerada
        {
            "edicoes_enem": [
                {
                    "ano": 2025,
                    "linguagens": "100",
                    "humanas": "1000",
                    "natureza": "100",
                    "matematica": "1000",
                    "redacao": "100",
                },
                {
                    "ano": 2026,
                    "linguagens": "900",
                    "humanas": "0",
                    "natureza": "900",
                    "matematica": "900",
                    "redacao": "900",
                },
            ],
            "instituicao": "UNESP",
        },
        # 6. Unicamp PcD + zero em objetiva vs Medicina com red=699.99
        {
            "edicoes_enem": [
                {
                    "ano": 2026,
                    "linguagens": "700",
                    "humanas": "700",
                    "natureza": "700",
                    "matematica": "700",
                    "redacao": "699.99",
                }
            ],
            "pessoa_com_deficiencia": True,
            "instituicao": "UNICAMP",
        },
        # 7. Unicamp Trans + filtro curso sem acento + somente_elegiveis
        {
            "edicoes_enem": [
                {
                    "ano": 2026,
                    "linguagens": "700",
                    "humanas": "700",
                    "natureza": "700",
                    "matematica": "700",
                    "redacao": "700",
                }
            ],
            "pessoa_trans": True,
            "curso_busca": "medicina",
            "somente_elegiveis": True,
        },
        # 8. Treineiro + somente 2024 (nenhuma IES ativa aceita 2024)
        {
            "edicoes_enem": [
                {
                    "ano": 2024,
                    "linguagens": "800",
                    "humanas": "800",
                    "natureza": "800",
                    "matematica": "800",
                    "redacao": "800",
                },
                {
                    "ano": 2026,
                    "linguagens": "900",
                    "humanas": "900",
                    "natureza": "900",
                    "matematica": "900",
                    "redacao": "900",
                    "treineiro": True,
                },
            ],
            "limite": 20,
        },
        # 9. Empate .xx5 em Poli e Unesp Biológicas + filtro campus_busca unidade + grande_area
        {
            "edicoes_enem": [
                {
                    "ano": 2026,
                    "linguagens": "500",
                    "humanas": "500",
                    "natureza": "500.02",
                    "matematica": "500",
                    "redacao": "500",
                }
            ],
            "campus_busca": "fmb",
            "grande_area": "Biológicas",
        },
        # 10. Poli empate exato 700.025 -> ROUND_HALF_UP 700.03
        {
            "edicoes_enem": [
                {
                    "ano": 2026,
                    "linguagens": "700",
                    "humanas": "700",
                    "natureza": "700.10",
                    "matematica": "700",
                    "redacao": "700",
                }
            ],
            "campus_busca": "poli",
            "limite": 10,
        },
        # 11. Nota "700.125" x peso 2.5 (Poli) + mensagem >2 casas (499.995 < 500.00)
        {
            "edicoes_enem": [
                {
                    "ano": 2026,
                    "linguagens": "700.125",
                    "humanas": "700",
                    "natureza": "499.995",
                    "matematica": "700",
                    "redacao": "700",
                }
            ],
            "campus_busca": "poli",
            "limite": 10,
        },
    ]

    # Verifica explicitamente ROUND_HALF_UP .xx5 (divergiria de ROUND_HALF_EVEN)
    unesp_half = simular_enem_fora_sisu(
        EnemProprioInput.model_validate(scenarios[0]),
        raw_catalog,
        catalogo_sha256=manifest.sha256,
    )
    assert _find_oferta(unesp_half.ofertas, "unesp_med_botucatu").comparativo_por_edicao[
        "2025"
    ] == Decimal("700.01")
    assert _find_oferta(unesp_half.ofertas, "usp_eng_civil_poli").nota_final == Decimal("700.03")

    expected_results = [
        simular_enem_fora_sisu(
            EnemProprioInput.model_validate(sc),
            raw_catalog,
            catalogo_sha256=manifest.sha256,
        ).model_dump(mode="json")
        for sc in scenarios
    ]

    stdin_payload = json.dumps(
        {
            "catalog": raw_catalog,
            "sha256": manifest.sha256,
            "scenarios": scenarios,
            "expected": expected_results,
        },
        ensure_ascii=False,
    )

    node_script = """
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { decodeEnemProprioCatalog, simularEnemForaSisu } from './web/js/enem-proprio.js';

const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const decoded = decodeEnemProprioCatalog(payload.catalog);

for (let i = 0; i < payload.scenarios.length; i += 1) {
  const actual = simularEnemForaSisu(
    payload.scenarios[i],
    i % 2 === 0 ? payload.catalog : decoded,
    { catalogoSha256: payload.sha256 },
  );
  assert.deepStrictEqual(actual, payload.expected[i], `Divergência no cenário ${i}`);
}

// Guards Zero-PII e validação estrita no JS
const baseEd = {
  ano: 2026,
  linguagens: 600,
  humanas: 600,
  natureza: 600,
  matematica: 600,
  redacao: 600,
};
for (const badKey of ['cpf', 'nu_inscricao', 'nu_sequencial', 'co_escola', 'nome']) {
  assert.throws(
    () => simularEnemForaSisu(
      { edicoes_enem: [baseEd], [badKey]: 'teste' },
      decoded,
    ),
    /zero-PII/i,
  );
}
assert.throws(
  () => simularEnemForaSisu(
    { edicoes_enem: [baseEd], curso_busca: '123.456.789-01' },
    decoded,
  ),
  /zero-PII/i,
);
assert.throws(
  () => simularEnemForaSisu(
    { edicoes_enem: [baseEd], campus_busca: 'teste@exemplo.com' },
    decoded,
  ),
  /zero-PII/i,
);
// treineiro: undefined tratado como false + notação científica expandida sem float
const resUndef = simularEnemForaSisu(
  { edicoes_enem: [{ ...baseEd, natureza: '1e-2', treineiro: undefined }], instituicao: 'USP' },
  decoded,
);
assert.equal(resUndef.edicoes_treineiro_descartadas.length, 0);
assert.throws(() => simularEnemForaSisu(
  { edicoes_enem: [{ ...baseEd, linguagens: Number.NaN }] },
  decoded,
));
assert.throws(() => simularEnemForaSisu(
  { edicoes_enem: [baseEd, baseEd] },
  decoded,
));
assert.throws(() => simularEnemForaSisu(
  { edicoes_enem: [baseEd], extra_desconhecido: true },
  decoded,
));
const badCat = structuredClone(payload.catalog);
badCat.ofertas[0][2] = badCat.strings.length;
assert.throws(() => decodeEnemProprioCatalog(badCat));
const badProto = structuredClone(payload.catalog);
badProto.strings.push('__proto__');
badProto.instituicoes[0][19].push([badProto.strings.length - 1, 0]);
assert.throws(() => decodeEnemProprioCatalog(badProto));
const badStrScore = structuredClone(payload.catalog);
badStrScore.ofertas[0][12] = '500';
assert.throws(() => decodeEnemProprioCatalog(badStrScore));
const badStrPeso = structuredClone(payload.catalog);
badStrPeso.ofertas[0][7] = '2.5';
assert.throws(() => decodeEnemProprioCatalog(badStrPeso));
const badMeta = structuredClone(payload.catalog);
badMeta.fonte = null;
assert.throws(() => decodeEnemProprioCatalog(badMeta));
const badDupMod = structuredClone(payload.catalog);
badDupMod.instituicoes[0][19].push([...badDupMod.instituicoes[0][19][0]]);
assert.throws(() => decodeEnemProprioCatalog(badDupMod));

console.log(`PARITY_OK:${payload.scenarios.length}`);
"""

    proc = subprocess.run(
        ["node", "--input-type=module", "-e", node_script],
        cwd=REPO_ROOT,
        input=stdin_payload,
        text=True,
        encoding="utf-8",
        capture_output=True,
        check=True,
    )
    assert proc.stdout.strip() == f"PARITY_OK:{len(scenarios)}"
