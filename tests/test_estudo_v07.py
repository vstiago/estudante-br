"""Testes unitários, compiladores externos LDA e integridade Zero-AI/Zero-PII v0.7.0."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from etl.packs.compile_pack import compile_external_pack
from etl.packs.lda_audit import audit_matrix_as_dicts

from estudante_br.estudo import (
    RedacaoEnemInput,
    Sm2RevisaoInput,
    auditar_estrutura_redacao,
    avaliar_rubrica_redacao_enem,
    build_demo_calibration_pack,
    calcular_revisao_sm2,
    serialize_pack_gz,
    validate_pack_bytes,
)


def test_redacao_nota_zero_c5_contagem_e_impacto_sisu() -> None:
    zero = avaliar_rubrica_redacao_enem(RedacaoEnemInput(linhas_escritas=7))
    assert zero.nota_zero_ativada is True
    assert zero.nota_total == 0
    assert zero.c5_pontuacao == 0
    assert any("7 linhas" in m for m in zero.motivos_nota_zero)

    completo = avaliar_rubrica_redacao_enem(
        RedacaoEnemInput(
            linhas_escritas=29,
            c1_norma_culta=160,
            c2_compreensao_repertorio=200,
            c3_projeto_argumentacao=160,
            c4_coesao_operadores=200,
            c5_agente=True,
            c5_acao=True,
            c5_meio_modo=True,
            c5_efeito_finalidade=True,
            c5_detalhamento=True,
            peso_linguagens=Decimal("2"),
            peso_humanas=Decimal("1"),
            peso_natureza=Decimal("2"),
            peso_matematica=Decimal("2"),
            peso_redacao=Decimal("3"),
            nota_redacao_meta=960,
        )
    )
    assert completo.nota_zero_ativada is False
    assert completo.c5_elementos_presentes == 5
    assert completo.c5_pontuacao == 200
    assert completo.nota_total == 920
    assert completo.peso_redacao_percentual == Decimal("30.00")
    assert completo.impacto_sisu_meta_pontos == Decimal("12.00")
    assert completo.impacto_por_elemento_c5_pontos == Decimal("12.00")


def test_redacao_linter_estrutural_e_bloqueio_pii_sem_vazar_rascunho() -> None:
    rascunho = (
        "Na atualidade brasileira, a permanencia estudantil enfrenta entraves estruturais graves "
        "que limitam oportunidades em escolas e universidades publicas em todo o pais.\n\n"
        "Ademais, eu acho que faltam politicas continuas de transporte e infraestrutura basica "
        "para garantir a frequencia escolar de estudantes vulneraveis nas periferias urbanas.\n\n"
        "Portanto, o Ministerio da Educacao deve ampliar programas de permanencia por meio de "
        "editais anuais e parcerias estaduais, a fim de reduzir a evasao escolar."
    )
    res = avaliar_rubrica_redacao_enem(RedacaoEnemInput(texto_rascunho=rascunho))
    assert res.linter_estrutural is not None
    assert res.linter_estrutural.total_paragrafos == 3
    assert res.linter_estrutural.paragrafos_com_operador_c4 == 2
    assert "eu acho" in res.linter_estrutural.marcas_informais_encontradas
    assert "rascunho_secreto_teste" not in res.rubrica_byo_ai_texto
    assert "eu acho" not in res.rubrica_byo_ai_texto

    mono = auditar_estrutura_redacao(" ".join(["argumento consistente sobre educacao"] * 70))
    assert mono.alerta_monobloco is True

    with pytest.raises(ValueError, match=r"(?i)zero-PII|dado pessoal"):
        RedacaoEnemInput(texto_rascunho="Meu CPF é 123.456.789-01 na redação.")


def test_sm2_sequencia_caderno_erros_e_piso_ef() -> None:
    base = date(2026, 12, 15)
    r0 = calcular_revisao_sm2(
        Sm2RevisaoInput(
            qualidade=5,
            repeticoes_anteriores=0,
            intervalo_anterior_dias=0,
            fator_facilidade_anterior=Decimal("2.50"),
            data_revisao=base,
        )
    )
    assert r0.repeticoes_novas == 1
    assert r0.intervalo_novo_dias == 1
    assert r0.fator_facilidade_novo == Decimal("2.60")
    assert r0.entra_caderno_erros is False

    r1 = calcular_revisao_sm2(
        Sm2RevisaoInput(
            qualidade=4,
            repeticoes_anteriores=r0.repeticoes_novas,
            intervalo_anterior_dias=r0.intervalo_novo_dias,
            fator_facilidade_anterior=r0.fator_facilidade_novo,
            data_revisao=r0.proxima_revisao_data,
        )
    )
    assert r1.repeticoes_novas == 2
    assert r1.intervalo_novo_dias == 6
    assert r1.fator_facilidade_novo == Decimal("2.60")

    r2 = calcular_revisao_sm2(
        Sm2RevisaoInput(
            qualidade=5,
            repeticoes_anteriores=r1.repeticoes_novas,
            intervalo_anterior_dias=r1.intervalo_novo_dias,
            fator_facilidade_anterior=r1.fator_facilidade_novo,
            data_revisao=r1.proxima_revisao_data,
        )
    )
    assert r2.repeticoes_novas == 3
    assert r2.intervalo_novo_dias == 16
    assert r2.fator_facilidade_novo == Decimal("2.70")

    err = calcular_revisao_sm2(
        Sm2RevisaoInput(
            qualidade=0,
            repeticoes_anteriores=3,
            intervalo_anterior_dias=16,
            fator_facilidade_anterior=Decimal("1.50"),
            data_revisao=base,
        )
    )
    assert err.repeticoes_novas == 0
    assert err.intervalo_novo_dias == 1
    assert err.fator_facilidade_novo == Decimal("1.30")
    assert err.entra_caderno_erros is True


def test_pack_spec_demo_mit_rejeicoes_lda_e_compiladores(tmp_path: Path) -> None:
    demo = build_demo_calibration_pack()
    assert demo.is_core_bundle_safe is True
    assert demo.contains_third_party_copyright is False
    assert len(demo.questions) == 12
    gz_bytes, manifest = serialize_pack_gz(demo)
    val = validate_pack_bytes(
        gz_bytes, expected_sha256=manifest.sha256_gzip, require_core_safe=True
    )
    assert val.valido is True
    assert val.wcag_alt_text_ok is True

    # Rejeita hash adulterado
    bad_hash = validate_pack_bytes(gz_bytes, expected_sha256="0" * 64)
    assert bad_hash.valido is False

    # Rejeita fontes bloqueadas e mídia sem alt_text
    gpl_payload = json.dumps(
        {
            "schema_version": "1.0",
            "pack_id": "bad-enem-api",
            "title": "Blocked GPL test",
            "description": "Tentativa de uso GPL-2.0 proibida no core.",
            "exam_type": "enem",
            "source_license": "MIT",
            "copyright_notice": "Fonte yunger7/enem-api (GPL-2.0)",
            "source_reference": "https://github.com/yunger7/enem-api",
            "contains_third_party_copyright": True,
            "is_core_bundle_safe": False,
            "created_at": "2026-12-15",
            "questions": [demo.questions[0].model_dump(mode="json")],
        }
    ).encode("utf-8")
    assert validate_pack_bytes(gpl_payload).valido is False

    # Compila fonte Alvorada sintética filtrando item com imagem quebrada / placeholder U+FFFD
    alvorada_in = tmp_path / "alvorada.jsonl"
    alvorada_in.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "id": "alv-broken",
                        "stem": "Observe o grafico [imagem ausente] abaixo para responder.",
                        "alternatives": {"A": "1", "B": "2", "C": "3", "D": "4"},
                        "correct_option": "A",
                        "has_image_dependency": True,
                    }
                ),
                json.dumps(
                    {
                        "id": "alv-clean",
                        "stem": "Em uma progressao aritmetica de razao 4 e a1 = 3, calcule a5.",
                        "alternatives": {"A": "15", "B": "19", "C": "23", "D": "27", "E": "31"},
                        "correct_option": "B",
                        "area": "Matemática",
                        "discipline": "Matemática",
                        "topic": "Progressão Aritmética",
                    }
                ),
            ]
        ),
        encoding="utf-8",
    )
    summary = compile_external_pack(
        source="alvorada",
        input_path=alvorada_in,
        output_dir=tmp_path / "out",
    )
    assert summary["total_exported"] == 1
    assert summary["dropped_visual_or_corrupted"] == 1

    # Verifica matriz LDA
    matrix = audit_matrix_as_dicts()
    blocked_ids = {row["source_id"] for row in matrix if row["status"] == "blocked"}
    assert "yunger7/enem-api" in blocked_ids
    assert "portuguese-benchmark-datasets/bluex" in blocked_ids


def test_compile_pack_fetch_hf_mocked_e_notebook_colab(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    import urllib.request

    from estudante_br.estudo import validate_pack_file

    splits_payload = {
        "splits": [
            {
                "dataset": "HenriqueGodoy/Alvorada-bench",
                "config": "default",
                "split": "test",
            }
        ]
    }
    rows_payload = {
        "rows": [
            {
                "row": {
                    "id": "hf-broken",
                    "question_text": "Veja [imagem ausente] no texto.",
                    "choices": {"label": ["A", "B", "C", "D"], "text": ["1", "2", "3", "4"]},
                    "answerKey": "A",
                }
            },
            {
                "row": {
                    "id": "hf-clean-01",
                    "question_text": "Se 2x + 6 = 14, qual o valor real de x?",
                    "choices": {
                        "label": ["A", "B", "C", "D", "E"],
                        "text": ["2", "3", "4", "5", "6"],
                    },
                    "answerKey": "C",
                    "subject": "Matemática",
                    "disciplina": "Álgebra",
                }
            },
        ]
    }

    class _FakeResp:
        def __init__(self, data: object) -> None:
            self._raw = json.dumps(data).encode("utf-8")

        def read(self) -> bytes:
            return self._raw

        def __enter__(self) -> _FakeResp:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    seen_urls: list[str] = []

    def _fake_urlopen(req: urllib.request.Request, timeout: float = 30.0) -> _FakeResp:
        url = req.full_url
        seen_urls.append(url)
        if "/splits?" in url:
            return _FakeResp(splits_payload)
        return _FakeResp(rows_payload)

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    summary = compile_external_pack(
        source="alvorada",
        output_dir=tmp_path / "hf_out",
        fetch_hf=True,
        max_rows=5,
    )
    assert any("/splits?" in u for u in seen_urls)
    assert any("/rows?" in u for u in seen_urls)
    assert summary["total_input"] == 2
    assert summary["total_exported"] == 1
    assert summary["dropped_visual_or_corrupted"] == 1

    val = validate_pack_file(
        Path(summary["output_pack"]),
        expected_sha256=summary["sha256_gzip"],
    )
    assert val.valido is True
    assert val.total_questions == 1

    with pytest.raises(ValueError, match="não suporta --fetch-hf"):
        compile_external_pack(
            source="encceja-json",
            output_dir=tmp_path / "hf_out",
            fetch_hf=True,
        )

    nb_path = Path(__file__).resolve().parents[1] / "notebooks" / "gerar_pacote_estudante_br.ipynb"
    assert nb_path.exists()
    nb_data = json.loads(nb_path.read_text(encoding="utf-8"))
    assert nb_data["nbformat"] == 4
    joined_src = "\n".join("".join(cell.get("source", [])) for cell in nb_data["cells"])
    assert "compile_external_pack" in joined_src
    assert "fetch_hf" in joined_src
