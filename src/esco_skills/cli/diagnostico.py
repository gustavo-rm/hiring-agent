"""Confere o formato real das respostas da API ESCO (rode uma vez e me envie a saída se algo falhar).

    uv run esco-diagnostico [idioma]
"""
from __future__ import annotations

import sys

from esco_skills.esco.client import EscoClient, EscoError, REL_ESSENTIAL_SKILL, REL_ESSENTIAL_FOR_OCC
from esco_skills.core.output import utf8_stdout


def show(title: str, obj) -> None:
    print(f"\n### {title}")
    if isinstance(obj, dict):
        for k, v in obj.items():
            preview = repr(v)
            print(f"  {k}: {preview[:110]}")
    else:
        print(" ", repr(obj)[:300])


def step(title: str, fn):
    try:
        return fn()
    except (EscoError, Exception) as e:  # noqa: BLE001
        print(f"\n### {title}\n  ERRO: {e}")
        return None


def main() -> None:
    utf8_stdout()
    lang = sys.argv[1] if len(sys.argv) > 1 else "en"
    esco = EscoClient(language=lang, min_interval=0.3)

    res = step("search occupation", lambda: esco.search("software developer", type="occupation", limit=2))
    if not res:
        return
    show("search -> chaves do topo", {k: v for k, v in res.items() if k != "_embedded"})
    first = res["_embedded"]["results"][0]
    show("search -> 1º resultado", first)

    occ = step("resource/occupation", lambda: esco.occupation(first["uri"]))
    if occ:
        links = occ.get("_links", {})
        print("\n### occupation _links:", {k: (len(v) if isinstance(v, list) else 1) for k, v in links.items()})
        skills = links.get(REL_ESSENTIAL_SKILL) or []
        if skills:
            show("hasEssentialSkill[0]", skills[0])
            skill = step("resource/skill", lambda: esco.skill(skills[0]["uri"]))
            if skill:
                sl = skill.get("_links", {})
                print("\n### skill _links:", {k: (len(v) if isinstance(v, list) else 1) for k, v in sl.items()})
                print(f"    '{REL_ESSENTIAL_FOR_OCC}' presente? {REL_ESSENTIAL_FOR_OCC in sl}")

    rel = step("resource/related", lambda: esco.related(first["uri"], REL_ESSENTIAL_SKILL, limit=2))
    if rel:
        show("related -> topo", {k: v for k, v in rel.items() if k != "_embedded"})
        emb = rel.get("_embedded", {})
        print("  _embedded keys:", list(emb)[:5])

    full = step("search skill full=true", lambda: esco.search("python", type="skill", limit=1, full=True))
    if full:
        r = full["_embedded"]["results"][0]
        show("skill full -> 1º resultado", r)


if __name__ == "__main__":
    main()
