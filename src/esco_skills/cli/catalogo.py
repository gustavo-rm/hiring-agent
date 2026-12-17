"""Monta os catálogos locais do ESCO em data/catalog/ — por padrão, 100% pela API (sem baixar nada).

  skills_<lang>.json       skills: rótulos + sinônimos
  occupations_<lang>.json  ocupações: rótulos + sinônimos + skills essenciais/opcionais

    uv run esco-catalogo                    # tudo pela API (~5-10 min, só na 1ª vez; retoma se cair)
    uv run esco-catalogo --lang pt --workers 6

Os comandos esco-vagas-csv / esco-vagas / esco-curriculo chamam isto sozinhos se o catálogo não existir.

Alternativa opcional, sem API, a partir dos CSVs do download oficial do ESCO:
    uv run esco-catalogo --esco-dir "C:\\Downloads\\ESCO dataset - v1.2.1 - csv - pt"
    uv run esco-catalogo --csv skills_pt.csv --occupations-csv occupations_pt.csv ^
                         --relations-csv occupationSkillRelations_pt.csv
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from esco_skills.esco.catalog import build_catalogs_from_api, from_csv, save_catalog
from esco_skills.esco.occupations import build_occupation_catalog, save_occupations
from esco_skills.core.paths import CATALOG_DIR


def _fill_from_dir(args, folder: Path) -> None:
    """Completa --csv/--occupations-csv/--relations-csv com os arquivos da pasta (e subpastas diretas)."""
    if not folder.is_dir():
        sys.exit(f"Pasta não encontrada: {folder.resolve()}")
    files = {p.name.lower(): p for p in [*folder.glob("*/*.csv"), *folder.glob("*.csv")]}
    wanted = {
        "csv": f"skills_{args.lang}.csv",
        "occupations_csv": f"occupations_{args.lang}.csv",
        "relations_csv": f"occupationskillrelations_{args.lang}.csv",
    }
    for attr, name in wanted.items():
        if getattr(args, attr) is None and name in files:
            setattr(args, attr, files[name])
    if not (args.csv or args.occupations_csv):
        achados = ", ".join(sorted(p.name for p in files.values())[:15]) or "nenhum CSV"
        sys.exit(f"Não achei skills_{args.lang}.csv / occupations_{args.lang}.csv em {folder.resolve()}.\n"
                 f"CSVs encontrados: {achados}")
    print(f"Usando CSVs de {folder.resolve()}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lang", default="pt")
    ap.add_argument("--workers", type=int, default=4, help="downloads em paralelo (padrão 4)")
    ap.add_argument("--version", default="latest", help="versão do dataset na API, ex.: v1.2.1")
    ap.add_argument("--out", type=Path, default=CATALOG_DIR)
    ap.add_argument("--so", choices=["skills", "occupations"], help="monta só um dos catálogos (API)")
    g = ap.add_argument_group("alternativa: CSVs do download oficial (sem API)")
    g.add_argument("--esco-dir", type=Path, help="pasta com os CSVs do ESCO")
    g.add_argument("--csv", type=Path, help="skills_<lang>.csv")
    g.add_argument("--occupations-csv", type=Path)
    g.add_argument("--relations-csv", type=Path)
    args = ap.parse_args()

    if args.esco_dir:
        _fill_from_dir(args, args.esco_dir)

    usa_csv = bool(args.csv or args.occupations_csv)
    if not usa_csv:
        what = (args.so,) if args.so else ("skills", "occupations")
        saved = build_catalogs_from_api(args.lang, args.version, args.workers, args.out, what=what)
        for nome, path in saved.items():
            print(f"{nome}: {path}")
        return

    if bool(args.occupations_csv) != bool(args.relations_csv):
        ap.error("--occupations-csv e --relations-csv devem ser usados juntos")
    for flag, path in (("--csv", args.csv), ("--occupations-csv", args.occupations_csv),
                       ("--relations-csv", args.relations_csv)):
        if path and not path.is_file():
            sys.exit(f"Arquivo não encontrado ({flag}): {path.resolve()}")
    if args.csv:
        catalog = from_csv(args.csv)
        dest = save_catalog(catalog, args.lang, args.out)
        print(f"{len(catalog)} skills ({sum(1 for e in catalog if e['alts'])} com sinônimos) -> {dest}")
    if args.occupations_csv:
        occs = build_occupation_catalog(args.occupations_csv, args.relations_csv)
        dest = save_occupations(occs, args.lang, args.out)
        print(f"{len(occs)} ocupações -> {dest}")


if __name__ == "__main__":
    main()
