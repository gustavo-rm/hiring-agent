"""Índice OFFLINE de ocupações ESCO: título -> ocupação e skills -> ocupações.

Construído a partir dos CSVs oficiais do ESCO (occupations_<lang>.csv e
occupationSkillRelations_<lang>.csv) por `esco-catalogo`. Dispensa chamadas à API,
o que importa quando o CSV de vagas tem milhares de linhas.
"""
from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from esco_skills.core.documents import read_csv_rows
from esco_skills.core.niveis import strip_level_terms
from esco_skills.core.texto import PAREN_RE, STOP, stem, tokenize
from esco_skills.core.paths import CATALOG_DIR
from esco_skills.esco.ranking import OccupationScore, score_occupation


@dataclass
class TitleMatch:
    uri: str
    label: str
    score: float


def _col(header: list[str], *names: str) -> str | None:
    low = {h.lower(): h for h in header}
    for n in names:
        if n.lower() in low:
            return low[n.lower()]
    return None


# ------------------------------------------------------------ construção
def build_occupation_catalog(occupations_csv: Path, relations_csv: Path) -> list[dict]:
    """[{uri, label, alts, code, essential:[skill_uri], optional:[skill_uri]}]"""
    occ_rows, meta = read_csv_rows(occupations_csv, sep=",")
    c_uri = _col(meta["columns"], "conceptUri")
    c_label = _col(meta["columns"], "preferredLabel")
    c_alts = _col(meta["columns"], "altLabels")
    c_code = _col(meta["columns"], "code", "iscoGroup")
    if not (c_uri and c_label):
        raise ValueError(f"{occupations_csv}: colunas conceptUri/preferredLabel não encontradas "
                         f"(achei: {meta['columns']})")

    occs: dict[str, dict] = {}
    for r in occ_rows:
        uri = r[c_uri].strip()
        if not uri:
            continue
        occs[uri] = {
            "uri": uri,
            "label": r[c_label].strip(),
            "alts": [a.strip() for a in (r.get(c_alts, "") if c_alts else "").splitlines() if a.strip()],
            "code": (r.get(c_code, "") if c_code else "").strip(),
            "essential": [],
            "optional": [],
        }

    rel_rows, rmeta = read_csv_rows(relations_csv, sep=",")
    r_occ = _col(rmeta["columns"], "occupationUri")
    r_skill = _col(rmeta["columns"], "skillUri")
    r_type = _col(rmeta["columns"], "relationType")
    if not (r_occ and r_skill and r_type):
        raise ValueError(f"{relations_csv}: colunas occupationUri/skillUri/relationType não encontradas "
                         f"(achei: {rmeta['columns']})")
    for r in rel_rows:
        o = occs.get(r[r_occ].strip())
        if o is None:
            continue
        kind = "essential" if r[r_type].strip().lower().startswith("ess") else "optional"
        o[kind].append(r[r_skill].strip())
    return list(occs.values())


def save_occupations(occupations: list[dict], lang: str, out_dir: Path = CATALOG_DIR) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / f"occupations_{lang}.json"
    dest.write_text(json.dumps(occupations, ensure_ascii=False), encoding="utf-8")
    return dest


def load_occupation_index(lang: str = "pt", data_dir: Path = CATALOG_DIR) -> "OccupationIndex | None":
    path = Path(data_dir) / f"occupations_{lang}.json"
    if not path.exists():
        return None
    return OccupationIndex(json.loads(path.read_text(encoding="utf-8")))


# ----------------------------------------------------------------- índice
class OccupationIndex:
    def __init__(self, occupations: list[dict]):
        self.occ = {o["uri"]: o for o in occupations}

        self.skill_ess: dict[str, list[str]] = defaultdict(list)
        self.skill_opt: dict[str, list[str]] = defaultdict(list)
        for o in occupations:
            for s in o.get("essential", []):
                self.skill_ess[s].append(o["uri"])
            for s in o.get("optional", []):
                self.skill_opt[s].append(o["uri"])

        # índice de títulos (rótulos + sinônimos, com e sem parênteses)
        self.variants: list[tuple[str, tuple[str, ...]]] = []
        self.inv: dict[str, list[int]] = defaultdict(list)
        df: Counter = Counter()
        for o in occupations:
            seen: set[tuple[str, ...]] = set()
            for lab in [o.get("label", "")] + list(o.get("alts", [])):
                for form in {lab, PAREN_RE.sub("", lab).strip()}:
                    toks = tuple(sorted({stem(t) for t in tokenize(form) if t not in STOP}))
                    if toks and toks not in seen:
                        seen.add(toks)
                        vid = len(self.variants)
                        self.variants.append((o["uri"], toks))
                        for t in toks:
                            self.inv[t].append(vid)
                            df[t] += 1
        n = max(1, len(self.variants))
        self.idf = {t: math.log(1 + n / c) for t, c in df.items()}
        self.unknown_idf = math.log(1 + n)
        self.variant_total = [sum(self.idf[t] for t in toks) for _, toks in self.variants]

    # ------------------------------------------------------ título -> ocupação
    def match_title(self, title: str, top: int = 3, min_score: float = 0.3) -> list[TitleMatch]:
        """Ocupações ESCO mais parecidas com o título (nível/senioridade é ignorado).

        score = Dice ponderado por IDF entre os termos do título e os do rótulo/sinônimo.
        """
        toks = {stem(t) for t in tokenize(strip_level_terms(title)) if t not in STOP}
        if not toks:
            return []
        t_total = sum(self.idf.get(t, self.unknown_idf) for t in toks)
        cands: set[int] = set()
        for t in toks:
            cands.update(self.inv.get(t, ()))
        best: dict[str, float] = {}
        for vid in cands:
            uri, vt = self.variants[vid]
            inter = sum(self.idf[t] for t in vt if t in toks)
            score = 2 * inter / (t_total + self.variant_total[vid])
            if score > best.get(uri, 0.0):
                best[uri] = score
        ranked = sorted(best.items(), key=lambda kv: -kv[1])[:top]
        return [TitleMatch(u, self.occ[u]["label"], round(s, 3)) for u, s in ranked if s >= min_score]

    # ------------------------------------------------------ skills -> ocupação
    def rank(self, skill_uris: set[str], skill_labels: dict[str, str] | None = None,
             top_n: int = 5, top_candidates: int = 30, w_opt: float = 0.5) -> list[OccupationScore]:
        """Mesma pontuação de `ranking.rank_occupations`, mas sem API."""
        skill_labels = skill_labels or {}
        votes: Counter = Counter()
        for s in skill_uris:
            for u in self.skill_ess.get(s, ()):
                votes[u] += 1.0
            for u in self.skill_opt.get(s, ()):
                votes[u] += 0.3
        results: list[OccupationScore] = []
        for uri, v in votes.most_common(top_candidates):
            o = self.occ[uri]
            ess, opt = set(o.get("essential", [])), set(o.get("optional", []))
            score, cov, prec, eh, oh = score_occupation(ess, opt, skill_uris, w_opt)
            results.append(OccupationScore(
                uri=uri, title=o["label"], score=round(score, 4), votes=round(v, 2),
                essential_hits=len(eh), essential_total=len(ess),
                optional_hits=len(oh), optional_total=len(opt),
                matched=sorted(skill_labels.get(u, u) for u in eh | oh),
                missing_essential=sorted(skill_labels.get(u, u) for u in ess - skill_uris),
                coverage=round(cov, 4), precision=round(prec, 4),
            ))
        results.sort(key=lambda r: (-r.score, -r.votes))
        return results[:top_n]
