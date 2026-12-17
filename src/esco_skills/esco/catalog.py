"""Catálogos locais do ESCO (skills e ocupações), montados 100% pela API.

A busca `/search?type=...&full=true` devolve, página a página (máx. 100 itens), os rótulos,
sinônimos e as relações ocupação↔skill (`hasEssentialSkill`, `hasOptionalSkill`). Baixar tudo
(~13,5 mil skills + ~2,9 mil ocupações) leva alguns minutos e só precisa ser feito uma vez.
"""
from __future__ import annotations

import csv
import json
import math
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

import requests

from esco_skills.esco.client import DEFAULT_BASE_URL, EscoClient, EscoError, label
from esco_skills.esco.occupations import save_occupations
from esco_skills.core.paths import CACHE_DIR, CATALOG_DIR

PAGE_SIZE = 100  # limite da API (pedir mais devolve 100)


# --------------------------------------------------------------- parsing
def _as_list(v) -> list:
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def _tail(uri: str | None) -> str | None:
    return uri.rstrip("/").rsplit("/", 1)[-1] if uri else None


def _alts_from_api(r: dict, lang: str) -> list[str]:
    alts = r.get("alternativeLabel") or {}
    alts = alts.get(lang, []) if isinstance(alts, dict) else alts
    if isinstance(alts, str):
        alts = alts.splitlines()
    return [a.strip() for a in (alts or []) if isinstance(a, str) and a.strip()]


def skill_entry(r: dict, lang: str) -> dict:
    st = r.get("skillType")
    if not st:
        hs = _as_list((r.get("_links") or {}).get("hasSkillType"))
        st = hs[0].get("uri") if hs else None
    return {"uri": r["uri"], "label": label(r, lang), "alts": _alts_from_api(r, lang),
            "skillType": _tail(st)}


def occupation_entry(r: dict, lang: str) -> dict:
    """Os títulos de ocupação vêm com as duas formas de gênero ("Programador/Programadora")."""
    title = label(r, lang)
    forms = [p.strip() for p in title.split("/") if p.strip()]
    links = r.get("_links") or {}

    def uris(key: str) -> list[str]:
        return [x["uri"] for x in _as_list(links.get(key)) if isinstance(x, dict) and x.get("uri")]

    alts: list[str] = []
    for a in forms[1:] + _alts_from_api(r, lang):
        if a not in alts and a != (forms[0] if forms else title):
            alts.append(a)
    return {"uri": r["uri"], "label": forms[0] if forms else title, "alts": alts,
            "code": r.get("code") or "", "essential": uris("hasEssentialSkill"),
            "optional": uris("hasOptionalSkill")}


# --------------------------------------------------------------- download
# Cadeia de tamanhos de página: se uma página falhar, pede-se de novo em pedaços menores.
SIZES = (100, 50, 25, 5, 1)


def _fetch_range(esco: EscoClient, type_: str, start: int, size_idx: int,
                 problems: list[str]) -> list[dict]:
    """Itens [start, start+size) de /search?full=true. A API às vezes devolve 500 para uma página
    inteira por causa de UM registro com dado inconsistente (ex.: "More than one value found for
    field 'hasSkillType'"). Nesse caso a página é dividida até isolar o registro problemático,
    que é então obtido sem `full` (só rótulo)."""
    size = SIZES[size_idx]
    try:
        return esco.search_results(None, type=type_, limit=size, offset=start // size, full=True)
    except EscoError as e:
        if e.status != 500:
            raise
        err = e
    if size == 1:
        light = esco.search_results(None, type=type_, limit=1, offset=start, full=False)
        fixed = []
        for r in light:
            try:  # tenta recuperar sinônimos pelo endpoint do recurso
                res = esco.skill(r["uri"]) if type_ == "skill" else esco.occupation(r["uri"])
                r = {**r, **{k: v for k, v in res.items() if k in ("alternativeLabel", "code")}}
            except (EscoError, requests.RequestException):
                pass
            fixed.append(r)
        problems.append(f"{type_} #{start}: {str(err)[:150]}")
        return fixed
    nxt = SIZES[size_idx + 1]
    out: list[dict] = []
    for s in range(start, start + size, nxt):
        out += _fetch_range(esco, type_, s, size_idx + 1, problems)
    return out


def fetch_all(esco: EscoClient, type_: str, workers: int = 4,
              progress: Callable[[int, int], None] | None = None) -> list[dict]:
    """Baixa todas as páginas de /search?type=<type_>&full=true (em paralelo, com cache em disco)."""
    problems: list[str] = []
    first = esco.search(None, type=type_, limit=PAGE_SIZE, offset=0, full=False)
    total = int(first.get("total") or 0)
    pages = max(1, math.ceil(total / PAGE_SIZE))
    results: list[dict] = []
    if progress:
        progress(0, pages)

    def get(page: int) -> list[dict]:
        return _fetch_range(esco, type_, page * PAGE_SIZE, 0, problems)

    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        for done, res in enumerate(ex.map(get, range(pages)), 1):
            results += res
            if progress:
                progress(done, pages)

    if problems:
        print(f"[aviso] {type_}: {len(problems)} registro(s) com erro 500 na API da ESCO; "
              f"usei só o rótulo deles (sem sinônimos/relações):", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
    unique = {r["uri"]: r for r in results if r.get("uri")}
    if total and len(unique) < total:
        print(f"[aviso] {type_}: esperado {total}, obtido {len(unique)}", file=sys.stderr)
    return list(unique.values())


def from_api(esco: EscoClient, lang: str, workers: int = 4,
             progress: Callable[[int, int], None] | None = None) -> list[dict]:
    return [skill_entry(r, lang) for r in fetch_all(esco, "skill", workers, progress)]


def occupations_from_api(esco: EscoClient, lang: str, workers: int = 4,
                         progress: Callable[[int, int], None] | None = None) -> list[dict]:
    return [occupation_entry(r, lang) for r in fetch_all(esco, "occupation", workers, progress)]


def build_catalogs_from_api(lang: str = "pt", version: str = "latest", workers: int = 4,
                            out_dir: Path = CATALOG_DIR, cache_dir: Path | None = None,
                            what: tuple[str, ...] = ("skills", "occupations"),
                            base_url: str = DEFAULT_BASE_URL) -> dict[str, Path]:
    """Monta data/catalog/skills_<lang>.json e occupations_<lang>.json só com a API.

    As páginas baixadas ficam em cache (cache_dir) até o fim: se der erro de rede, rode de novo
    e ele continua de onde parou. Em caso de sucesso o cache é apagado.
    """
    cache_dir = cache_dir or (CACHE_DIR / "catalogo")
    esco = EscoClient(base_url=base_url, language=lang, version=version, timeout=180.0,
                      cache_dir=cache_dir)
    saved: dict[str, Path] = {}

    def prog(nome: str) -> Callable[[int, int], None]:
        def _p(done: int, total: int) -> None:
            if done == total or done % 10 == 0:
                print(f"  {nome}: {done}/{total} páginas", file=sys.stderr, flush=True)
        return _p

    try:
        if "skills" in what:
            print("Baixando skills da API ESCO...", file=sys.stderr, flush=True)
            catalog = from_api(esco, lang, workers, prog("skills"))
            saved["skills"] = save_catalog(catalog, lang, out_dir)
        if "occupations" in what:
            print("Baixando ocupações da API ESCO...", file=sys.stderr, flush=True)
            occs = occupations_from_api(esco, lang, workers, prog("ocupações"))
            saved["occupations"] = save_occupations(occs, lang, out_dir)

    except (EscoError, requests.RequestException) as e:
        sys.exit(f"\nNão consegui baixar o catálogo da API ESCO: {type(e).__name__}: {str(e)[:300]}\n"
                 f"Confira internet/VPN/proxy e rode de novo — as páginas já baixadas ficam em {cache_dir} "
                 f"e o download continua de onde parou. Se o servidor estiver lento, use --workers 1 ou 2.")

    shutil.rmtree(cache_dir, ignore_errors=True)
    return saved


def ensure_catalogs(lang: str = "pt", need_occupations: bool = True, workers: int = 4,
                    out_dir: Path = CATALOG_DIR) -> None:
    """Se faltar algum catálogo, monta pela API (uma vez; vários minutos)."""
    need = []
    if not (out_dir / f"skills_{lang}.json").exists():
        need.append("skills")
    if need_occupations and not (out_dir / f"occupations_{lang}.json").exists():
        need.append("occupations")
    if need:
        print(f"Catálogo ESCO ({', '.join(need)}) não encontrado — baixando pela API (só na 1ª vez, "
              f"alguns minutos)...", file=sys.stderr, flush=True)
        build_catalogs_from_api(lang, workers=workers, out_dir=out_dir, what=tuple(need))


# --------------------------------------------------------------- CSV (opcional)
def from_csv(path: Path) -> list[dict]:
    out = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            uri = row.get("conceptUri")
            if not uri:
                continue
            out.append({
                "uri": uri,
                "label": (row.get("preferredLabel") or "").strip(),
                "alts": [a.strip() for a in (row.get("altLabels") or "").splitlines() if a.strip()],
                "skillType": row.get("skillType") or None,
            })
    return out


def save_catalog(catalog: list[dict], lang: str, out_dir: Path = CATALOG_DIR) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / f"skills_{lang}.json"
    dest.write_text(json.dumps(catalog, ensure_ascii=False), encoding="utf-8")
    return dest
