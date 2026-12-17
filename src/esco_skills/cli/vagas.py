"""Mapeia as skills ESCO exigidas por cada vaga.

Coloque as vagas em input/vagas/ (um arquivo .txt/.md/.pdf por vaga; o nome do arquivo = título).

    uv run esco-vagas                       # só extração (offline, usa data/catalog/skills_pt.json)
    uv run esco-vagas --ocupacao            # + ocupação ESCO do título e skills essenciais "implícitas"

Saídas em output/: vagas_skills.json, vagas_skills.csv, skills_frequencia.csv
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from esco_skills.esco.client import EscoClient, EscoError, REL_ESSENTIAL_SKILL
from esco_skills.esco.ranking import resolve_occupation
from esco_skills.esco.catalog import ensure_catalogs
from esco_skills.core.documents import read_document
from esco_skills.esco.matcher import load_matcher
from esco_skills.core.paths import CACHE_DIR, OUTPUT_DIR, VAGAS_DIR
from esco_skills.core.output import utf8_stdout, write_csv, write_json

EXTS = {".txt", ".md", ".pdf"}


def main() -> None:
    utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vagas", type=Path, default=VAGAS_DIR)
    ap.add_argument("--lang", default="pt")
    ap.add_argument("--out", type=Path, default=OUTPUT_DIR)
    ap.add_argument("--threshold", type=float, default=0.8, help="cobertura mínima do casamento fuzzy")
    ap.add_argument("--sem-fuzzy", action="store_true", help="só casamento exato (mais preciso, menos recall)")
    ap.add_argument("--ocupacao", action="store_true", help="consulta a API para achar a ocupação do título")
    ap.add_argument("--versao", default="latest")
    args = ap.parse_args()

    files = sorted(p for p in args.vagas.glob("*") if p.suffix.lower() in EXTS)
    if not files:
        sys.exit(f"Nenhuma vaga em {args.vagas}/ (.txt, .md ou .pdf)")

    ensure_catalogs(args.lang, need_occupations=False)
    matcher = load_matcher(args.lang)
    esco = None
    if args.ocupacao:
        esco = EscoClient(language=args.lang, version=args.versao, min_interval=0.2,
                          cache_dir=CACHE_DIR)

    jobs, rows = [], []
    for p in files:
        matches = matcher.extract(read_document(p), fuzzy=not args.sem_fuzzy, threshold=args.threshold)
        job = {"vaga": p.stem, "arquivo": p.name, "skills": [m.to_dict() for m in matches]}

        if esco:
            try:
                occ = resolve_occupation(esco, p.stem)
                job["ocupacao_esco"] = occ
                if occ:
                    have = {m.uri for m in matches}
                    job["skills_essenciais_nao_citadas"] = sorted(
                        s["title"] for s in esco.skills_of_occupation(occ["uri"], REL_ESSENTIAL_SKILL)
                        if s["uri"] not in have
                    )
            except EscoError as e:
                print(f"[aviso] {p.name}: {e}", file=sys.stderr)

        jobs.append(job)
        for m in matches:
            rows.append({"vaga": p.stem, "skill": m.label, "uri": m.uri, "tipo": m.skill_type,
                         "score": m.score, "metodo": m.method, "evidencia": m.evidence})
        print(f"{p.name}: {len(matches)} skills")

    freq = Counter()
    info: dict[str, tuple[str, str | None]] = {}
    for j in jobs:
        for s in j["skills"]:
            freq[s["uri"]] += 1
            info[s["uri"]] = (s["label"], s["skill_type"])
    freq_rows = [
        {"skill": info[u][0], "uri": u, "tipo": info[u][1], "n_vagas": n,
         "pct_vagas": round(100 * n / len(jobs), 1)}
        for u, n in freq.most_common()
    ]

    write_json(args.out / "vagas_skills.json", jobs)
    write_csv(args.out / "vagas_skills.csv", rows,
              ["vaga", "skill", "uri", "tipo", "score", "metodo", "evidencia"])
    write_csv(args.out / "skills_frequencia.csv", freq_rows,
              ["skill", "uri", "tipo", "n_vagas", "pct_vagas"])

    print(f"\nTop skills nas {len(jobs)} vagas:")
    for r in freq_rows[:15]:
        print(f"  {r['n_vagas']:>3}  {r['skill']}")
    print(f"\nArquivos em {args.out}/")


if __name__ == "__main__":
    main()
