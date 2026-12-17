"""Cruza o currículo com ocupações ESCO (e, opcionalmente, com as vagas já mapeadas).

    uv run esco-curriculo input/curriculo/curriculo.txt
    uv run esco-curriculo input/curriculo/curriculo.pdf --vagas-json output/vagas_skills.json --top 10

Saídas em output/: curriculo_skills.csv, curriculo_ocupacoes.(csv|json), curriculo_vs_vagas.csv
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from esco_skills.esco.occupations import load_occupation_index
from esco_skills.esco.ranking import match_job
from esco_skills.esco.catalog import ensure_catalogs
from esco_skills.core.documents import read_document
from esco_skills.esco.matcher import load_matcher
from esco_skills.core.paths import CURRICULO_DIR, OUTPUT_DIR
from esco_skills.core.output import utf8_stdout, write_csv, write_json


def main() -> None:
    utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("curriculo", type=Path, nargs="?", default=CURRICULO_DIR / "curriculo.txt")
    ap.add_argument("--lang", default="pt")
    ap.add_argument("--out", type=Path, default=OUTPUT_DIR)
    ap.add_argument("--top", type=int, default=10, help="nº de ocupações no ranking")
    ap.add_argument("--candidatas", type=int, default=30, help="nº de ocupações candidatas avaliadas")
    ap.add_argument("--threshold", type=float, default=0.8)
    ap.add_argument("--sem-fuzzy", action="store_true")
    ap.add_argument("--vagas-json", type=Path, help="output/vagas_skills.json gerado por esco-vagas")
    args = ap.parse_args()

    if not args.curriculo.exists():
        sys.exit(f"Currículo não encontrado: {args.curriculo}")

    ensure_catalogs(args.lang, need_occupations=True)
    matcher = load_matcher(args.lang)
    matches = matcher.extract(read_document(args.curriculo), fuzzy=not args.sem_fuzzy,
                              threshold=args.threshold)
    if not matches:
        sys.exit("Nenhuma skill ESCO reconhecida no currículo (confira o idioma/catálogo).")

    write_csv(args.out / "curriculo_skills.csv", [m.to_dict() for m in matches],
              ["label", "uri", "skill_type", "score", "method", "evidence"])
    resume_uris = {m.uri for m in matches}
    print(f"{len(matches)} skills ESCO no currículo "
          f"({sum(m.method == 'exact' for m in matches)} exatas, "
          f"{sum(m.method == 'fuzzy' for m in matches)} fuzzy)")

    # ---- currículo x ocupações (índice local, montado pela API)
    occ_index = load_occupation_index(args.lang)
    skill_labels = {u: e.get("label", "") for u, e in matcher.skills.items()}
    ranking = occ_index.rank(resume_uris, skill_labels, top_n=args.top, top_candidates=args.candidatas)
    if not ranking:
        sys.exit("Nenhuma ocupação ESCO ligada às skills do currículo.")

    rows = [r.to_dict() for r in ranking]
    for r in rows:
        r["matched"] = "; ".join(r["matched"])
        r["missing_essential"] = "; ".join(r["missing_essential"][:15])
    write_csv(args.out / "curriculo_ocupacoes.csv", rows,
              ["title", "score", "coverage", "precision", "votes", "essential_hits", "essential_total",
               "optional_hits", "optional_total", "matched", "missing_essential", "uri"])
    write_json(args.out / "curriculo_ocupacoes.json", [r.to_dict() for r in ranking])

    print(f"\nTop {len(ranking)} ocupações:")
    for i, r in enumerate(ranking, 1):
        print(f"{i:>2}. {r.score:6.1%}  {r.title}  "
              f"(essenciais {r.essential_hits}/{r.essential_total}, opcionais {r.optional_hits}/{r.optional_total})")

    # ---- currículo x vagas
    if args.vagas_json:
        jobs = json.loads(args.vagas_json.read_text(encoding="utf-8"))
        vrows = []
        for j in jobs:
            m = match_job(resume_uris, j["skills"])
            vrows.append({"vaga": j["vaga"], "cobertura": m["coverage"], "n_skills_vaga": m["n_job_skills"],
                          "atendidas": "; ".join(m["matched"]), "faltantes": "; ".join(m["missing"])})
        vrows.sort(key=lambda r: -r["cobertura"])
        write_csv(args.out / "curriculo_vs_vagas.csv", vrows,
                  ["vaga", "cobertura", "n_skills_vaga", "atendidas", "faltantes"])
        print("\nAderência às vagas:")
        for r in vrows:
            print(f"  {r['cobertura']:6.1%}  {r['vaga']}")

    print(f"\nArquivos em {args.out}/")


if __name__ == "__main__":
    main()
