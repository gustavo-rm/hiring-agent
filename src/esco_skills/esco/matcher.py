"""Extrai skills ESCO de um texto (vaga ou currículo) usando o catálogo local de skills.

Dois níveis de casamento:
  * exact: o rótulo (ou sinônimo) da skill aparece literalmente no texto -> score 1.0
           (ótimo para ferramentas/tecnologias: Python, SQL, Docker...)
  * fuzzy: quase todos os termos (com radical) de um rótulo multi-palavra aparecem
           juntos numa janela curta do texto -> score = cobertura ponderada por IDF.

O catálogo é gerado por `uv run esco-catalogo` (API ou CSV oficial do ESCO).
"""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, asdict
from pathlib import Path

from esco_skills.core.paths import CATALOG_DIR
from esco_skills.core.texto import PAREN_RE, STOP, TOKEN_RE, normalize, stem, tokenize  # noqa: F401  (reexportados)

SEGMENT_RE = re.compile(r"(?<=[.!?])\s+|[\n\r•·;|]+")


@dataclass
class Match:
    uri: str
    label: str
    skill_type: str | None
    score: float
    method: str       # "exact" | "fuzzy"
    evidence: str     # trecho do texto que gerou o casamento

    def to_dict(self) -> dict:
        return asdict(self)


class SkillMatcher:
    def __init__(self, catalog: list[dict], max_ngram: int = 6):
        self.skills = {e["uri"]: e for e in catalog}
        self.max_ngram = max_ngram
        self.exact: dict[tuple[str, ...], set[str]] = defaultdict(set)
        self.variants: list[tuple[str, tuple[str, ...]]] = []
        self.inv: dict[str, list[int]] = defaultdict(list)

        df: Counter = Counter()
        for e in catalog:
            seen_variants: set[tuple[str, ...]] = set()
            for lab in self._labels(e):
                toks = tokenize(lab)
                if not toks or len(toks) > max_ngram:
                    continue
                if len(toks) == 1 and (len(toks[0]) < 2 or toks[0] in STOP):
                    continue
                self.exact[tuple(toks)].add(e["uri"])

                stemmed = tuple(sorted({stem(t) for t in toks if t not in STOP}))
                if len(stemmed) >= 2 and stemmed not in seen_variants:
                    seen_variants.add(stemmed)
                    vid = len(self.variants)
                    self.variants.append((e["uri"], stemmed))
                    for t in stemmed:
                        self.inv[t].append(vid)
                        df[t] += 1

        n = max(1, len(self.variants))
        self.idf = {t: math.log(1 + n / c) for t, c in df.items()}
        self.variant_total = [sum(self.idf[t] for t in toks) for _, toks in self.variants]

        # Índice de candidatos: cada variante é indexada só pelos seus termos "raros"
        # (df baixo). Termos genéricos (gerir, equipe...) têm listas enormes; só entram
        # no índice se a variante não tiver nenhum termo raro. A pontuação continua
        # usando todos os termos.
        generic_df = max(200, len(self.variants) // 200)
        self.key_inv: dict[str, list[int]] = defaultdict(list)
        for vid, (_, toks) in enumerate(self.variants):
            keys = [t for t in toks if df[t] <= generic_df] or list(toks)
            for t in keys:
                self.key_inv[t].append(vid)

    @staticmethod
    def _labels(e: dict) -> list[str]:
        out = []
        for lab in [e.get("label", "")] + list(e.get("alts", [])):
            if not lab:
                continue
            out.append(lab)
            stripped = PAREN_RE.sub("", lab).strip()
            if stripped and stripped != lab:
                out.append(stripped)
        return out

    # ------------------------------------------------------------ extração
    def _match(self, uri: str, score: float, method: str, evidence: str) -> Match:
        e = self.skills[uri]
        return Match(uri, e.get("label", ""), e.get("skillType"), round(score, 3), method, evidence)

    def extract(self, text: str, fuzzy: bool = True, threshold: float = 0.8,
                window: int = 10) -> list[Match]:
        found: dict[str, Match] = {}

        tokens = tokenize(text)
        n = len(tokens)
        for i in range(n):
            for length in range(min(self.max_ngram, n - i), 0, -1):
                key = tuple(tokens[i:i + length])
                uris = self.exact.get(key)
                if uris:
                    for uri in uris:
                        found.setdefault(uri, self._match(uri, 1.0, "exact", " ".join(key)))
                    break  # só o casamento mais longo em cada posição

        if fuzzy:
            for seg in SEGMENT_RE.split(text):
                raw = [t for t in tokenize(seg) if t not in STOP]
                if len(raw) < 2:
                    continue
                stemmed = [stem(t) for t in raw]
                step = max(1, window // 2)
                for start in range(0, max(1, len(stemmed) - window + step), step):
                    win = set(stemmed[start:start + window])
                    cands: set[int] = set()
                    for t in win:
                        post = self.key_inv.get(t)
                        if post:
                            cands.update(post)
                    for vid in cands:
                        uri, vtoks = self.variants[vid]
                        got = sum(self.idf[t] for t in vtoks if t in win)
                        score = got / self.variant_total[vid]
                        if score >= threshold:
                            cur = found.get(uri)
                            if cur is None or (cur.method == "fuzzy" and score > cur.score):
                                ev = " ".join(raw[start:start + window])
                                found[uri] = self._match(uri, score, "fuzzy", ev)

        return sorted(found.values(), key=lambda m: (-m.score, m.label))


# --------------------------------------------------------------------- IO
def load_catalog(lang: str = "pt", data_dir: Path = CATALOG_DIR) -> list[dict]:
    path = Path(data_dir) / f"skills_{lang}.json"
    if not path.exists():
        raise FileNotFoundError(
            f"Catálogo {path} não encontrado. Rode: uv run esco-catalogo --lang {lang} --csv <skills_{lang}.csv>"
        )
    return json.loads(path.read_text(encoding="utf-8"))


def load_matcher(lang: str = "pt", data_dir: Path = CATALOG_DIR) -> SkillMatcher:
    return SkillMatcher(load_catalog(lang, data_dir))
