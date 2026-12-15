"""Ingestor oficial da API pública do SISU (sisu-api.sisu.mec.gov.br)."""

from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from etl.compile_sisu_xlsx import build_compact_catalog_from_offers, write_catalog_and_manifest
from etl.schema import fold_text, normalize_modality_code, parse_int, parse_pt_float
from etl.validate_snapshot import validate_catalog_files

SISU_API_BASE = "https://sisu-api.sisu.mec.gov.br/api/v1/oferta"

_URL_RE = re.compile(r"https?://[^\s<>\"'\)\]]+", re.I)


class SisuApiClosedError(RuntimeError):
    """Erro quando a sisu-api está fora da janela ativa (HTTP 403/404/503 ou bloqueio)."""


_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/132.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Origin": "https://acessounico.mec.gov.br",
    "Referer": "https://acessounico.mec.gov.br/",
}


def normalize_ds_documentacao(raw_text: str) -> tuple[list[str], str | None]:
    """Limpa ds_documentacao da sisu-api (mojibake, \\r\\n e URLs) em até 5 itens curtos."""
    if not raw_text or not raw_text.strip():
        return [], None

    cleaned = raw_text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    cleaned = cleaned.replace("\xbf", "\n- ").replace("¿", "\n- ")
    url_match = _URL_RE.search(cleaned)
    found_url = url_match.group(0).rstrip(".,;:") if url_match else None

    items: list[str] = []
    seen: set[str] = set()
    for raw_line in cleaned.splitlines():
        line = re.sub(r"^[\s\-*•·\u2022\u00b7]+", "", raw_line).strip()
        line = " ".join(line.split())
        if len(line) < 6:
            continue
        upper = line.upper()
        if upper.startswith("DOCUMENTOS PARA COMPROVA") and len(line) < 95:
            continue
        if len(line) > 180:
            line = line[:177].rstrip() + "..."
        key = line.casefold()
        if key not in seen:
            seen.add(key)
            items.append(line)
        if len(items) >= 5:
            break
    return items, found_url


def _fetch_json(url: str, retries: int = 3, timeout: int = 20) -> Any:
    last_exc: Exception | None = None
    ctx = ssl.create_default_context()
    for attempt in range(retries):
        req = urllib.request.Request(url, headers=_BROWSER_HEADERS)
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
                raw_text = resp.read().decode("utf-8", errors="replace")
            try:
                return json.loads(raw_text)
            except json.JSONDecodeError as exc:
                if "<html" in raw_text.lower() or "cloudfront" in raw_text.lower():
                    raise SisuApiClosedError(
                        f"Bloqueio HTML/CloudFront retornado por {url}."
                    ) from exc
                last_exc = exc
        except urllib.error.HTTPError as exc:
            if exc.code in {403, 404, 410}:
                raise SisuApiClosedError(
                    f"sisu-api indisponível fora da janela (HTTP {exc.code} em {url})."
                ) from exc
            last_exc = exc
        except (urllib.error.URLError, TimeoutError, ssl.SSLError) as exc:
            last_exc = exc
        time.sleep(0.5 * (2**attempt))
    if isinstance(last_exc, urllib.error.HTTPError) and last_exc.code in {500, 502, 503, 504}:
        raise SisuApiClosedError(f"sisu-api temporariamente fora (HTTP {last_exc.code}).")
    raise RuntimeError(f"Falha ao consultar {url}: {last_exc}")


def parse_api_offer_and_modalities(
    offer_raw: dict[str, Any],
    mods_raw: list[dict[str, Any]],
    edition_year: int = 2027,
) -> dict[str, Any] | None:
    """Converte um registro de oferta + modalidades da sisu-api em estrutura normalizada."""
    co_ies = parse_int(offer_raw.get("co_ies"))
    co_curso = parse_int(offer_raw.get("co_curso"))
    if co_ies <= 0 or co_curso <= 0:
        return None

    pesos = [
        parse_pt_float(offer_raw.get("nu_peso_cn")),
        parse_pt_float(offer_raw.get("nu_peso_ch")),
        parse_pt_float(offer_raw.get("nu_peso_l")),
        parse_pt_float(offer_raw.get("nu_peso_m")),
        parse_pt_float(offer_raw.get("nu_peso_r")),
    ]
    if sum(pesos) <= 0.0:
        pesos = [1.0, 1.0, 1.0, 1.0, 1.0]

    minimos = [
        parse_pt_float(offer_raw.get("nu_nmin_cn")),
        parse_pt_float(offer_raw.get("nu_nmin_ch")),
        parse_pt_float(offer_raw.get("nu_nmin_l")),
        parse_pt_float(offer_raw.get("nu_nmin_m")),
        parse_pt_float(offer_raw.get("nu_nmin_r")),
        parse_pt_float(offer_raw.get("nu_media_minima")),
    ]

    modalidades: dict[str, dict[str, Any]] = {}
    max_bonus = 0.0
    year_key = str(edition_year)
    doc_items: list[str] = []
    doc_seen: set[str] = set()
    doc_url: str | None = None

    for m in mods_raw:
        tp_mod = str(m.get("tp_mod_concorrencia") or "")
        tp_cota = str(m.get("tp_cota") or "")
        no_conc = str(m.get("no_concorrencia") or "")
        tp_sm = str(m.get("tp_salario_minimo") or "").strip().upper()
        bonus = parse_pt_float(m.get("qt_bonus_perc"))

        raw_doc = str(m.get("ds_documentacao") or "").strip()
        if raw_doc and len(doc_items) < 5:
            items, found_url = normalize_ds_documentacao(raw_doc)
            if found_url and not doc_url:
                doc_url = found_url
            for it in items:
                k = it.casefold()
                if k not in doc_seen and len(doc_items) < 5:
                    doc_seen.add(k)
                    doc_items.append(it)

        # Garante distinção LB vs LI mesmo quando descrição vier abreviada na API
        if tp_mod.strip().upper() == "L" and not no_conc.strip() and tp_sm in {"I", "N", "A"}:
            no_conc = "1 SALARIO MINIMO" if tp_sm == "I" else "INDEPENDENTEMENTE DA RENDA"

        mod_code = normalize_modality_code(
            tp_mod=tp_mod,
            tp_cota=tp_cota,
            bonus_perc=bonus,
            no_concorrencia=no_conc,
        )
        vagas = parse_int(m.get("qt_vagas") or m.get("qt_vagas_concorrencia"))
        corte = parse_pt_float(m.get("nu_nota_corte"))
        cortes: dict[str, float] = {}
        if corte > 0.0:
            cortes[year_key] = round(corte, 2)

        existing = modalidades.get(mod_code)
        if existing is None:
            modalidades[mod_code] = {
                "vagas": vagas,
                "bonus": round(bonus, 2),
                "cortes": cortes,
            }
        else:
            existing["vagas"] += vagas
            existing["bonus"] = max(existing["bonus"], round(bonus, 2))
            existing["cortes"].update(cortes)

        if bonus > max_bonus:
            max_bonus = round(bonus, 2)

    return {
        "co_ies": co_ies,
        "co_curso": co_curso,
        "curso": str(offer_raw.get("no_curso") or ""),
        "ies_sigla": str(offer_raw.get("sg_ies") or ""),
        "ies_nome": str(offer_raw.get("no_ies") or ""),
        "campus": str(offer_raw.get("no_campus") or ""),
        "municipio": str(offer_raw.get("no_municipio_campus") or ""),
        "uf": str(offer_raw.get("sg_uf_campus") or ""),
        "grau": str(offer_raw.get("no_grau") or ""),
        "turno": str(offer_raw.get("no_turno") or ""),
        "pesos": pesos,
        "minimos": minimos,
        "max_bonus": max_bonus,
        "modalidades": modalidades,
        "doc_url": doc_url,
        "doc_resumo": doc_items,
    }


def _load_historical_cutoffs_index(
    base_catalog_path: Path | None,
) -> tuple[
    dict[tuple[int, int, str, str, str], dict[str, dict[str, float]]],
    dict[tuple[int, int, str, str], dict[str, dict[str, float]]],
    list[int],
]:
    if base_catalog_path is None or not base_catalog_path.exists():
        return {}, {}, []
    raw = json.loads(gzip.decompress(base_catalog_path.read_bytes()).decode("utf-8"))
    t = raw["tables"]
    exact: dict[tuple[int, int, str, str, str], dict[str, dict[str, float]]] = {}
    fb: dict[tuple[int, int, str, str], dict[str, dict[str, float]]] = {}

    for row in raw.get("ofertas", []):
        co_ies = int(row[0])
        co_curso = int(row[1])
        campus = fold_text(t["campi"][row[4]])
        grau = fold_text(t["graus"][row[7]])
        turno = fold_text(t["turnos"][row[8]])
        e_key = (co_ies, co_curso, campus, grau, turno)
        f_key = (co_ies, co_curso, grau, turno)
        for m_idx, _, _, cortes in row[12]:
            mod_code = t["mod_codigos"][m_idx]
            if cortes:
                exact.setdefault(e_key, {}).setdefault(mod_code, {}).update(cortes)
                fb.setdefault(f_key, {}).setdefault(mod_code, {}).update(cortes)

    return exact, fb, [int(y) for y in raw.get("edicoes_corte", [])]


def merge_historical_cutoffs(
    offers: list[dict[str, Any]],
    base_catalog_path: Path | None,
    edition_year: int,
) -> tuple[list[int], list[int]]:
    """Enriquece ofertas da sisu-api com série histórica de cortes do catálogo base."""
    exact, fb, hist_years = _load_historical_cutoffs_index(base_catalog_path)
    seen_cut_years: set[int] = set(hist_years)

    for offer in offers:
        e_key = (
            int(offer["co_ies"]),
            int(offer["co_curso"]),
            fold_text(str(offer["campus"])),
            fold_text(str(offer["grau"])),
            fold_text(str(offer["turno"])),
        )
        f_key = (
            int(offer["co_ies"]),
            int(offer["co_curso"]),
            fold_text(str(offer["grau"])),
            fold_text(str(offer["turno"])),
        )
        hist_exact = exact.get(e_key, {})
        hist_fb = fb.get(f_key, {})
        for mod_code, mod_info in offer["modalidades"].items():
            lookup = "AC" if mod_code == "B" else mod_code
            hist = hist_exact.get(lookup) or hist_fb.get(lookup) or {}
            merged = dict(hist)
            merged.update(mod_info["cortes"])
            mod_info["cortes"] = merged
            for yr in merged:
                if yr.isdigit():
                    seen_cut_years.add(int(yr))

    return [edition_year], sorted(seen_cut_years)


def fetch_live_sisu_catalog(
    edition_year: int = 2027,
    base_catalog_path: Path | None = None,
    delay_seconds: float = 0.12,
    max_ies: int | None = None,
) -> dict[str, Any]:
    """Coleta ofertas e modalidades da sisu-api e mescla com cortes históricos."""
    instituicoes = _fetch_json(f"{SISU_API_BASE}/instituicoes")
    if not isinstance(instituicoes, list):
        raise RuntimeError("Resposta inesperada de /instituicoes na sisu-api.")
    if not instituicoes:
        raise SisuApiClosedError("Lista de instituições vazia na sisu-api.")

    if max_ies is not None:
        instituicoes = instituicoes[:max_ies]

    parsed_offers: list[dict[str, Any]] = []
    for inst in instituicoes:
        co_ies = str(inst.get("co_ies") or "").strip()
        if not co_ies:
            continue
        inst_offers = _fetch_json(f"{SISU_API_BASE}/instituicao/{co_ies}")
        if not isinstance(inst_offers, dict):
            continue
        for key, offer_raw in inst_offers.items():
            if key == "search_rule" or not isinstance(offer_raw, dict):
                continue
            co_oferta = str(offer_raw.get("co_oferta") or "").strip()
            if not co_oferta:
                continue
            mods_payload = _fetch_json(f"{SISU_API_BASE}/{co_oferta}/modalidades")
            mods_list = (
                mods_payload.get("modalidades", []) if isinstance(mods_payload, dict) else []
            )
            parsed = parse_api_offer_and_modalities(
                offer_raw,
                mods_list,
                edition_year=edition_year,
            )
            if parsed is not None:
                parsed_offers.append(parsed)
            if delay_seconds > 0:
                time.sleep(delay_seconds)

    ed_oferta, ed_corte = merge_historical_cutoffs(
        parsed_offers,
        base_catalog_path=base_catalog_path,
        edition_year=edition_year,
    )
    sigla_to_nome: dict[str, str] = {}
    parsed_offers.sort(
        key=lambda o: (str(o["uf"]), str(o["ies_sigla"]), str(o["curso"]), str(o["campus"]))
    )
    for o in parsed_offers:
        sig = " ".join(str(o["ies_sigla"] or "").strip().split()) or str(o["ies_nome"])[:24]
        sigla_to_nome.setdefault(sig, " ".join(str(o["ies_nome"]).strip().split()))

    catalog = build_compact_catalog_from_offers(
        parsed_offers,
        edicoes_oferta=ed_oferta,
        edicoes_corte=ed_corte,
        fonte=f"MEC/SISU API Oficial (Oferta {edition_year} + Cortes {ed_corte})",
    )
    catalog["tables"]["ies_nome"] = [sigla_to_nome[s] for s in catalog["tables"]["ies_sigla"]]

    ies_docs: dict[str, dict[str, Any]] = {}
    if base_catalog_path is not None and base_catalog_path.exists():
        base_raw = json.loads(gzip.decompress(base_catalog_path.read_bytes()).decode("utf-8"))
        ies_set = {int(o["co_ies"]) for o in parsed_offers}
        course_set = {int(o["co_curso"]) for o in parsed_offers}
        if "qualidade_meta" in base_raw:
            catalog["qualidade_meta"] = base_raw["qualidade_meta"]
        if "qualidade_ies" in base_raw:
            catalog["qualidade_ies"] = {
                k: v for k, v in base_raw["qualidade_ies"].items() if int(k) in ies_set
            }
        if "qualidade_cursos" in base_raw:
            catalog["qualidade_cursos"] = {
                k: v for k, v in base_raw["qualidade_cursos"].items() if int(k) in course_set
            }
        if "ies_docs" in base_raw:
            for k, v in base_raw["ies_docs"].items():
                if int(k) in ies_set:
                    ies_docs[k] = v

    for o in parsed_offers:
        cid = str(o["co_ies"])
        d_items = list(o.get("doc_resumo") or [])
        d_url = o.get("doc_url")
        if not d_items and not d_url:
            continue
        cur = ies_docs.setdefault(cid, {"url": d_url, "resumo": []})
        if d_url and not cur.get("url"):
            cur["url"] = d_url
        seen_doc = {it.casefold() for it in cur["resumo"]}
        for it in d_items:
            if it.casefold() not in seen_doc and len(cur["resumo"]) < 5:
                seen_doc.add(it.casefold())
                cur["resumo"].append(it)
    if ies_docs:
        catalog["ies_docs"] = dict(sorted(ies_docs.items()))
    return catalog


def _write_github_output(output_path: Path | None, values: dict[str, str]) -> None:
    target = output_path
    if target is None:
        env_path = os.environ.get("GITHUB_OUTPUT", "").strip()
        if env_path:
            target = Path(env_path)
    if target is None:
        return
    lines = "".join(f"{k}={v}\n" for k, v in values.items())
    with target.open("a", encoding="utf-8") as fh:
        fh.write(lines)


def _read_base_manifest_sha(base_catalog: Path | None) -> str | None:
    if base_catalog is None:
        return None
    man = base_catalog.parent / "manifest.json"
    if not man.exists():
        return None
    try:
        return str(json.loads(man.read_text(encoding="utf-8")).get("sha256") or "") or None
    except Exception:
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Ingestor oficial da sisu-api.sisu.mec.gov.br.")
    parser.add_argument("--edition-year", type=int, default=2027)
    parser.add_argument(
        "--base-catalog",
        type=Path,
        default=Path("src/estudante_br/data/catalogs/sisu-catalog.json.gz"),
    )
    parser.add_argument("--output-dir", type=Path, default=Path("etl/dist"))
    parser.add_argument("--delay", type=float, default=0.12)
    parser.add_argument("--min-offers", type=int, default=5000)
    parser.add_argument("--max-ies", type=int, default=None)
    parser.add_argument(
        "--allow-closed-exit",
        action="store_true",
        help="Encerra com código 0 (no-op) quando a sisu-api estiver fechada ou parcial.",
    )
    parser.add_argument(
        "--github-output",
        type=Path,
        default=None,
        help="Arquivo opcional para exportar sisu_available e sisu_changed.",
    )
    args = parser.parse_args(argv)

    try:
        catalog = fetch_live_sisu_catalog(
            edition_year=args.edition_year,
            base_catalog_path=args.base_catalog,
            delay_seconds=args.delay,
            max_ies=args.max_ies,
        )
    except SisuApiClosedError as exc:
        if args.allow_closed_exit:
            print(f"AVISO (no-op): {exc}")
            _write_github_output(
                args.github_output,
                {"sisu_available": "false", "sisu_changed": "false"},
            )
            return 0
        raise

    total_ofertas = len(catalog.get("ofertas", []))
    if total_ofertas < args.min_offers and args.allow_closed_exit:
        print(
            f"AVISO (no-op): sisu-api retornou apenas {total_ofertas} ofertas "
            f"(mínimo exigido: {args.min_offers})."
        )
        _write_github_output(
            args.github_output,
            {"sisu_available": "false", "sisu_changed": "false"},
        )
        return 0

    cat_path = args.output_dir / "sisu-catalog.json.gz"
    man_path = args.output_dir / "manifest.json"
    manifest = write_catalog_and_manifest(catalog, cat_path, man_path)
    errors = validate_catalog_files(cat_path, man_path, min_offers=args.min_offers)
    if errors:
        for err in errors:
            print(f"ERRO: {err}", file=sys.stderr)
        return 1

    base_sha = _read_base_manifest_sha(args.base_catalog)
    changed = "false" if base_sha and base_sha == str(manifest["sha256"]) else "true"
    _write_github_output(
        args.github_output,
        {"sisu_available": "true", "sisu_changed": changed},
    )
    print(
        f"Snapshot API gravado e validado: {manifest['total_ofertas']} ofertas "
        f"({manifest['size_bytes']:,} bytes) · changed={changed}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
