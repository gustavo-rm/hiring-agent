"""Cruzamento currículo × ocupações ESCO e currículo × vagas."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, asdict

from esco_skills.esco.client import (
    EscoClient, EscoError,
    REL_ESSENTIAL_SKILL, REL_OPTIONAL_SKILL, REL_ESSENTIAL_FOR_OCC, REL_OPTIONAL_FOR_OCC,
)


@dataclass
class OccupationScore:
    uri: str
    title: str
    score: float                      # média harmônica entre cobertura e precisão (ver score_occupation)
    votes: float                      # nº ponderado de skills do currículo que apontam p/ a ocupação
    essential_hits: int
    essential_total: int
    optional_hits: int
    optional_total: int
    matched: list[str] = field(default_factory=list)
    missing_essential: list[str] = field(default_factory=list)
    coverage: float = 0.0             # fração (ponderada) das skills da ocupação que o texto cita
    precision: float = 0.0            # fração das skills do texto que pertencem à ocupação

    def to_dict(self) -> dict:
        return asdict(self)


def score_occupation(ess: set[str], opt: set[str], skills: set[str],
                     w_opt: float = 0.5) -> tuple[float, float, float, set[str], set[str]]:
    """Encaixe de um conjunto de skills (vaga/currículo) numa ocupação.

    cobertura = (essenciais citadas + w_opt·opcionais citadas) / (essenciais + w_opt·opcionais)
    precisão  = skills do texto que pertencem à ocupação / total de skills do texto
    score     = média harmônica (evita que ocupações com poucas skills vençam só por serem fáceis de cobrir)
    """
    eh, oh = ess & skills, opt & skills
    denom = len(ess) + w_opt * len(opt)
    cov = (len(eh) + w_opt * len(oh)) / denom if denom else 0.0
    prec = len(eh | oh) / len(skills) if skills else 0.0
    f = 2 * cov * prec / (cov + prec) if (cov + prec) else 0.0
    return f, cov, prec, eh, oh


def resolve_occupation(esco: EscoClient, title: str) -> dict | None:
    """Melhor ocupação ESCO para um título de cargo (primeiro resultado da busca)."""
    res = esco.search_results(title, type="occupation", limit=1)
    if not res:
        return None
    r = res[0]
    return {"uri": r["uri"], "title": r.get("title") or r.get("preferredLabel")}


def rank_occupations(
    esco: EscoClient,
    resume_uris: set[str],
    top_candidates: int = 30,
    top_n: int = 10,
    w_opt: float = 0.5,
) -> list[OccupationScore]:
    """1) candidatas: ocupações ligadas às skills do currículo (skill -> ocupação);
    2) pontua cada candidata com `score_occupation` (cobertura × precisão)."""
    votes: Counter = Counter()
    titles: dict[str, str] = {}
    errors = 0
    for s in resume_uris:
        for rel, w in ((REL_ESSENTIAL_FOR_OCC, 1.0), (REL_OPTIONAL_FOR_OCC, 0.3)):
            try:
                for it in esco.occupations_of_skill(s, rel):
                    if it["uri"]:
                        votes[it["uri"]] += w
                        titles[it["uri"]] = it["title"]
            except EscoError:
                errors += 1
    if not votes:
        raise RuntimeError(
            "Nenhuma ocupação candidata encontrada para as skills do currículo "
            f"({errors} erros de API). Rode `uv run esco-diagnostico` para conferir os nomes das relações."
        )

    results: list[OccupationScore] = []
    for occ_uri, v in votes.most_common(top_candidates):
        ess = esco.skills_of_occupation(occ_uri, REL_ESSENTIAL_SKILL)
        opt = esco.skills_of_occupation(occ_uri, REL_OPTIONAL_SKILL)
        ess_u = {x["uri"] for x in ess}
        opt_u = {x["uri"] for x in opt}
        score, cov, prec, eh, oh = score_occupation(ess_u, opt_u, resume_uris, w_opt)
        lookup = {x["uri"]: x["title"] for x in ess + opt}
        results.append(OccupationScore(
            uri=occ_uri, title=titles.get(occ_uri, ""), score=round(score, 4), votes=round(v, 2),
            essential_hits=len(eh), essential_total=len(ess_u),
            optional_hits=len(oh), optional_total=len(opt_u),
            matched=sorted(lookup[u] for u in eh | oh),
            missing_essential=sorted(x["title"] for x in ess if x["uri"] not in resume_uris),
            coverage=round(cov, 4), precision=round(prec, 4),
        ))
    results.sort(key=lambda r: (-r.score, -r.votes))
    return results[:top_n]


def match_job(resume_uris: set[str], job_skills: list[dict]) -> dict:
    """Cobertura das skills de uma vaga pelo currículo."""
    job_u = {s["uri"]: s["label"] for s in job_skills}
    hit = [l for u, l in job_u.items() if u in resume_uris]
    miss = [l for u, l in job_u.items() if u not in resume_uris]
    return {
        "coverage": round(len(hit) / len(job_u), 3) if job_u else 0.0,
        "matched": sorted(hit),
        "missing": sorted(miss),
        "n_job_skills": len(job_u),
    }
