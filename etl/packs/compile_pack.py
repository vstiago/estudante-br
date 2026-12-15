"""Compilador de pacotes `.estudante-pack.json.gz` v1.0 com auditoria LDA e filtro WCAG."""

from __future__ import annotations

import argparse
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from estudante_br.estudo.packs import (
    AllowedLicense,
    EstudantePack,
    ExamType,
    PackQuestion,
    QuestionKind,
    build_demo_calibration_pack,
    serialize_pack_gz,
    validate_pack_bytes,
)

SourceKind = Literal[
    "demo-mit",
    "enem-maritaca",
    "alvorada",
    "bluex-v2",
    "encceja-json",
    "vestibulinho-json",
]

HF_SOURCE_REPOS: dict[str, str] = {
    "enem-maritaca": "maritaca-ai/enem",
    "alvorada": "HenriqueGodoy/Alvorada-bench",
    "bluex-v2": "Tropic-AI/BLUEX-v2",
}

_CORRUPT_TEXT_RE = re.compile(
    r"\ufffd|\[(?:imagem|figura|grafico|gráfico|img)\s*(?:ausente|quebrada|broken)?\]|"
    r"(?:imagem|figura)\s+ausente|missing\s+image|\\includegraphics",
    re.I,
)


def _clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def _http_get_json(url: str, *, timeout: float = 30.0) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "estudante-br-pack-compiler/0.7.1"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError(f"Resposta JSON inesperada da Hugging Face API: {url}")
    return parsed


def fetch_huggingface_rows(
    dataset_id: str,
    *,
    config: str | None = None,
    split: str | None = None,
    max_rows: int = 500,
    timeout: float = 30.0,
) -> list[dict[str, Any]]:
    """Baixa linhas via Hugging Face Datasets Server API sem dependências externas."""
    encoded_ds = urllib.parse.quote(dataset_id, safe="")
    chosen_config = config
    chosen_split = split
    if not chosen_config or not chosen_split:
        splits_url = f"https://datasets-server.huggingface.co/splits?dataset={encoded_ds}"
        splits_payload = _http_get_json(splits_url, timeout=timeout)
        splits = splits_payload.get("splits") or []
        if not isinstance(splits, list) or not splits:
            raise ValueError(f"Nenhum split encontrado para dataset HF '{dataset_id}'.")
        preferred = [
            s
            for s in splits
            if isinstance(s, dict)
            and (not chosen_config or s.get("config") == chosen_config)
            and (not chosen_split or s.get("split") == chosen_split)
        ]
        candidates = preferred or [s for s in splits if isinstance(s, dict)]
        selected = next(
            (s for s in candidates if s.get("split") in {"test", "validation", "train"}),
            candidates[0],
        )
        chosen_config = str(selected.get("config") or "default")
        chosen_split = str(selected.get("split") or "train")

    rows: list[dict[str, Any]] = []
    offset = 0
    limit = max(1, min(max_rows, 5000))
    while len(rows) < limit:
        page_len = min(100, limit - len(rows))
        query = urllib.parse.urlencode(
            {
                "dataset": dataset_id,
                "config": chosen_config,
                "split": chosen_split,
                "offset": offset,
                "length": page_len,
            }
        )
        page_url = f"https://datasets-server.huggingface.co/rows?{query}"
        payload = _http_get_json(page_url, timeout=timeout)
        entries = payload.get("rows") or []
        if not isinstance(entries, list) or not entries:
            break
        for entry in entries:
            if isinstance(entry, dict) and isinstance(entry.get("row"), dict):
                rows.append(dict(entry["row"]))
        if len(entries) < page_len:
            break
        offset += len(entries)
    return rows


def _load_records(input_path: Path) -> list[dict[str, Any]]:
    raw = input_path.read_text(encoding="utf-8").strip()
    if not raw:
        return []
    if input_path.suffix == ".jsonl" or (raw.startswith("{") and "\n{" in raw):
        records: list[dict[str, Any]] = []
        for line in raw.splitlines():
            line = line.strip()
            if line:
                records.append(json.loads(line))
        return records
    parsed = json.loads(raw)
    if isinstance(parsed, dict) and isinstance(parsed.get("questions"), list):
        return [dict(item) for item in parsed["questions"]]
    if isinstance(parsed, list):
        return [dict(item) for item in parsed]
    raise ValueError(f"Formato JSON não suportado para compilação de pacote: {input_path}")


def _source_defaults(
    source: SourceKind,
) -> tuple[ExamType, AllowedLicense, str, str, bool]:
    if source == "enem-maritaca":
        return (
            "enem",
            "Apache-2.0",
            "Questões baseadas em provas públicas INEP e audiodescrições maritaca-ai/enem "
            "(Apache-2.0); textos/obras de terceiros sujeitos à Lei nº 9.610/1998.",
            "https://huggingface.co/datasets/maritaca-ai/enem",
            True,
        )
    if source == "alvorada":
        return (
            "enem",
            "MIT",
            "Subconjunto texto-limpo filtrado de HenriqueGodoy/Alvorada-bench (MIT); "
            "referências literárias de terceiros sujeitas à Lei nº 9.610/1998.",
            "https://huggingface.co/datasets/HenriqueGodoy/Alvorada-bench",
            True,
        )
    if source == "bluex-v2":
        return (
            "enem",
            "CC-BY-4.0",
            "Rubricas discursivas derivadas de Tropic-AI/BLUEX-v2 (CC BY 4.0); enunciados "
            "originais das bancas com atribuição ao repositório.",
            "https://huggingface.co/datasets/Tropic-AI/BLUEX-v2",
            True,
        )
    if source == "encceja-json":
        return (
            "encceja_medio",
            "Public-Domain-BR",
            "Provas públicas do ENCCEJA (INEP / domínio público governamental); "
            "eventuais citações de terceiros referenciadas pelo caderno oficial.",
            "https://www.gov.br/inep/pt-br/areas-de-atuacao/avaliacao-e-exames-educacionais/encceja",
            True,
        )
    if source == "vestibulinho-json":
        return (
            "etec",
            "Public-Domain-BR",
            "Questões abertas de vestibulinhos públicos (ETEC-SP / IFs); textos citados "
            "referenciados à banca emissora sem redistribuição de mídia.",
            "https://www.vestibulinhoetec.com.br/",
            True,
        )
    return (
        "calibracao_mit",
        "MIT",
        "Obra autoral estudante-br (MIT).",
        "estudante-br://estudo/demo-mit-v1",
        False,
    )


def _normalize_alternatives(raw_alts: Any) -> dict[str, str]:
    labels = ["A", "B", "C", "D", "E"]
    if isinstance(raw_alts, dict):
        hf_text = raw_alts.get("text")
        hf_label = raw_alts.get("label")
        if isinstance(hf_text, list):
            lbls = (
                [str(lbl).strip().upper() for lbl in hf_label]
                if isinstance(hf_label, list) and len(hf_label) == len(hf_text)
                else labels
            )
            return {
                lbls[idx]: _clean_text(val)
                for idx, val in enumerate(hf_text[:5])
                if _clean_text(val)
            }
        return {
            str(k).strip().upper(): _clean_text(v) for k, v in raw_alts.items() if _clean_text(v)
        }
    if isinstance(raw_alts, list):
        return {
            labels[idx]: _clean_text(val)
            for idx, val in enumerate(raw_alts[:5])
            if _clean_text(val)
        }
    return {}


def compile_external_pack(
    *,
    source: SourceKind,
    output_dir: Path,
    input_path: Path | None = None,
    pack_id: str | None = None,
    title: str | None = None,
    exam_type: ExamType | None = None,
    created_at: str = "2026-12-15",
    fetch_hf: bool = False,
    hf_config: str | None = None,
    hf_split: str | None = None,
    max_rows: int = 500,
) -> dict[str, Any]:
    """Compila uma fonte suportada em `.estudante-pack.json.gz` + manifesto SHA-256."""
    output_dir.mkdir(parents=True, exist_ok=True)
    if source == "demo-mit":
        pack = build_demo_calibration_pack()
        gz_bytes, manifest = serialize_pack_gz(pack)
        val = validate_pack_bytes(gz_bytes, require_core_safe=True)
        if not val.valido:
            raise ValueError(f"Falha ao validar pacote demo MIT: {val.erros}")
        pack_path = output_dir / "demo-pack.estudante-pack.json.gz"
        man_path = output_dir / "demo-pack-manifest.json"
        pack_path.write_bytes(gz_bytes)
        man_path.write_text(
            json.dumps(manifest.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return {
            "source": source,
            "pack_id": pack.pack_id,
            "total_input": len(pack.questions),
            "total_exported": len(pack.questions),
            "dropped_visual_or_corrupted": 0,
            "sha256_gzip": manifest.sha256_gzip,
            "size_bytes": manifest.size_bytes,
            "output_pack": str(pack_path),
            "output_manifest": str(man_path),
        }

    if fetch_hf:
        dataset_id = HF_SOURCE_REPOS.get(source)
        if not dataset_id:
            raise ValueError(
                f"Fonte '{source}' não suporta --fetch-hf. Use: "
                + ", ".join(sorted(HF_SOURCE_REPOS))
            )
        rows = fetch_huggingface_rows(
            dataset_id,
            config=hf_config,
            split=hf_split,
            max_rows=max_rows,
        )
    elif input_path is not None:
        rows = _load_records(input_path)
    else:
        raise ValueError(f"Informe --input ou use --fetch-hf para a fonte externa '{source}'.")

    def_exam, def_lic, def_notice, def_ref, def_third_party = _source_defaults(source)
    chosen_exam: ExamType = exam_type or def_exam

    questions: list[PackQuestion] = []
    dropped = 0
    for idx, row in enumerate(rows, start=1):
        stem = _clean_text(
            row.get("stem")
            or row.get("question")
            or row.get("enunciado")
            or row.get("question_text")
        )
        alt_text = _clean_text(row.get("alt_text") or row.get("audiodescricao")) or None
        has_img = bool(row.get("has_image_dependency") or row.get("image_url") or row.get("images"))

        if not stem or _CORRUPT_TEXT_RE.search(stem):
            dropped += 1
            continue
        if has_img and (not alt_text or len(alt_text) < 20):
            dropped += 1
            continue

        q_kind: QuestionKind = (
            "discursiva_rubrica"
            if source == "bluex-v2" or row.get("question_kind") == "discursiva_rubrica"
            else "objetiva"
        )
        alts = _normalize_alternatives(
            row.get("alternatives") or row.get("alternativas") or row.get("choices")
        )
        correct_raw = (
            row.get("correct_option")
            or row.get("answerKey")
            or row.get("label")
            or row.get("gabarito")
        )
        correct = _clean_text(correct_raw).upper() or None
        rubric_raw = row.get("rubric_criteria") or row.get("rubrica") or []
        rubric = [_clean_text(r) for r in rubric_raw if _clean_text(r)]
        if q_kind == "discursiva_rubrica" and not rubric:
            dropped += 1
            continue

        qid = _clean_text(row.get("id") or f"{source}-{idx:04d}").replace("/", "-")
        try:
            q = PackQuestion(
                id=qid,
                exam_type=row.get("exam_type") or chosen_exam,
                year=int(row.get("year") or row.get("ano") or 2025),
                area=_clean_text(row.get("area") or row.get("subject") or "Conhecimentos Gerais"),
                discipline=_clean_text(
                    row.get("discipline") or row.get("disciplina") or row.get("materia") or "Geral"
                ),
                topic=_clean_text(row.get("topic") or row.get("assunto") or "Questão comentada"),
                question_kind=q_kind,
                stem=stem,
                has_image_dependency=has_img,
                alt_text=alt_text,
                alternatives=alts if q_kind == "objetiva" else {},
                correct_option=correct if q_kind == "objetiva" else None,
                rubric_criteria=rubric if q_kind == "discursiva_rubrica" else [],
                explanation=_clean_text(
                    row.get("explanation")
                    or row.get("explicacao")
                    or (f"Critérios de referência: {'; '.join(rubric[:3])}" if rubric else "")
                    or "Consulte o gabarito e o caderno oficial comentados."
                ),
                official_caderno_url=_clean_text(row.get("official_caderno_url")) or None,
                copyright_notice=_clean_text(row.get("copyright_notice")) or def_notice,
                source_license=row.get("source_license") or def_lic,
                source_reference=_clean_text(row.get("source_reference")) or def_ref,
                contains_third_party_copyright=bool(
                    row.get("contains_third_party_copyright", def_third_party)
                ),
            )
        except (ValidationError, ValueError):
            dropped += 1
            continue
        questions.append(q)

    if not questions:
        raise ValueError(
            f"Nenhuma questão válida restou após o filtro WCAG/LDA (descartadas: {dropped})."
        )

    final_pack_id = pack_id or f"{source}-{chosen_exam}-v1"
    final_title = title or f"Pacote Opt-In {source.upper()} ({len(questions)} questões)"
    pack = EstudantePack(
        schema_version="1.0",
        pack_id=final_pack_id,
        title=final_title,
        description=(
            f"Pacote opt-in compilado externamente da fonte '{source}' com filtro anti-mídia "
            f"quebrada e atribuição por item ({dropped} item(ns) filtrado(s))."
        ),
        exam_type=chosen_exam,
        source_license=def_lic,
        copyright_notice=def_notice,
        source_reference=def_ref,
        contains_third_party_copyright=def_third_party,
        is_core_bundle_safe=not def_third_party,
        created_at=created_at,
        questions=questions,
    )

    gz_bytes, manifest = serialize_pack_gz(pack)
    val = validate_pack_bytes(gz_bytes)
    if not val.valido:
        raise ValueError(f"Pacote compilado falhou na validação final: {val.erros}")

    pack_path = output_dir / f"{final_pack_id}.estudante-pack.json.gz"
    man_path = output_dir / f"{final_pack_id}-manifest.json"
    pack_path.write_bytes(gz_bytes)
    man_path.write_text(
        json.dumps(manifest.model_dump(mode="json"), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    return {
        "source": source,
        "pack_id": final_pack_id,
        "total_input": len(rows),
        "total_exported": len(questions),
        "dropped_visual_or_corrupted": dropped,
        "sha256_gzip": manifest.sha256_gzip,
        "size_bytes": manifest.size_bytes,
        "output_pack": str(pack_path),
        "output_manifest": str(man_path),
    }


def main(argv: list[str] | None = None) -> int:
    """CLI de compilação de pacotes externos `.estudante-pack.json.gz`."""
    parser = argparse.ArgumentParser(
        description="Compila pacotes opt-in `.estudante-pack.json.gz` com filtro LDA e WCAG."
    )
    parser.add_argument(
        "--source",
        required=True,
        choices=[
            "demo-mit",
            "enem-maritaca",
            "alvorada",
            "bluex-v2",
            "encceja-json",
            "vestibulinho-json",
        ],
        help="Fonte homologada na matriz LDA.",
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=None,
        help="Arquivo JSON/JSONL bruto exportado da fonte (exceto demo-mit/--fetch-hf).",
    )
    parser.add_argument(
        "--fetch-hf",
        action="store_true",
        help="Busca linhas direto da Hugging Face API (maritaca/Alvorada/BLUEX-v2).",
    )
    parser.add_argument("--hf-config", default=None, help="Subset/config opcional no Hugging Face.")
    parser.add_argument(
        "--hf-split",
        default=None,
        help="Split opcional no Hugging Face (ex.: test).",
    )
    parser.add_argument(
        "--max-rows",
        type=int,
        default=500,
        help="Máximo de linhas a baixar quando --fetch-hf está ativo (1-5000).",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("dist/packs"),
        help="Diretório de saída dos pacotes externos.",
    )
    parser.add_argument("--pack-id", default=None, help="Identificador opcional do pacote.")
    parser.add_argument("--title", default=None, help="Título opcional do pacote.")
    parser.add_argument(
        "--exam-type",
        default=None,
        choices=["enem", "encceja_fund", "encceja_medio", "etec", "if_tecnico", "calibracao_mit"],
        help="Sobrescreve o tipo de exame.",
    )
    args = parser.parse_args(argv)

    summary = compile_external_pack(
        source=args.source,
        output_dir=args.output_dir,
        input_path=args.input,
        pack_id=args.pack_id,
        title=args.title,
        exam_type=args.exam_type,
        fetch_hf=args.fetch_hf,
        hf_config=args.hf_config,
        hf_split=args.hf_split,
        max_rows=args.max_rows,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
