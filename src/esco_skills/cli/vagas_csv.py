"""Processa um CSV de vagas e verifica o encaixe de cada uma na taxonomia ESCO.

Colunas esperadas (nomes configuráveis):
  descricao_vaga          texto da vaga (HTML é limpo automaticamente)
  descricao_cargo_vaga    nome do cargo
  descricao_nivel_cargo   estagiário, júnior, pleno, sênior, coordenador...

    uv run esco-vagas-csv input\\vagas.csv
    uv run esco-vagas-csv input\\vagas.csv --limit 200            # teste rápido
    uv run esco-vagas-csv input\\vagas.csv --sem-ocupacoes        # só extrai skills

Usa só a API do ESCO: na 1ª execução baixa os catálogos de skills e ocupações (alguns minutos,
uma única vez) para data/catalog/.

Saídas em output/: vagas_enriquecidas.csv, vagas_skills_long.csv, skills_frequencia.csv,
skills_frequencia_por_nivel.csv, resumo_por_nivel.csv, ocupacoes_frequencia.csv, resumo.json
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from esco_skills.matching.batch import Config, process_rows, write_outputs
from esco_skills.esco.catalog import ensure_catalogs
from esco_skills.core.documents import read_csv_rows
from esco_skills.core.niveis import level_sort_key
from esco_skills.esco.matcher import load_matcher
from esco_skills.esco.occupations import load_occupation_index
from esco_skills.core.output import utf8_stdout
from esco_skills.core.paths import INPUT_DIR, OUTPUT_DIR


def main() -> None:
    utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("csv", type=Path, nargs="?", default=INPUT_DIR / "vagas.csv")
    ap.add_argument("--lang", default="pt")
    ap.add_argument("--out", type=Path, default=OUTPUT_DIR)
    ap.add_argument("--sep", help="separador (padrão: detecta , ; tab |)")
    ap.add_argument("--encoding", help="encoding (padrão: utf-8, depois cp1252)")
    ap.add_argument("--col-descricao", default="descricao_vaga")
    ap.add_argument("--col-cargo", default="descricao_cargo_vaga")
    ap.add_argument("--col-nivel", default="descricao_nivel_cargo")
    ap.add_argument("--col-id", help="coluna com o id da vaga (padrão: nº da linha)")
    ap.add_argument("--limit", type=int, help="processa só as N primeiras linhas")
    ap.add_argument("--threshold", type=float, default=0.8, help="cobertura mínima do casamento fuzzy")
    ap.add_argument("--sem-fuzzy", action="store_true")
    ap.add_argument("--top", type=int, default=5, help="nº de ocupações por vaga")
    ap.add_argument("--sem-ocupacoes", action="store_true", help="só extrai skills (não casa com ocupações)")
    ap.add_argument("--workers", type=int, default=4, help="downloads em paralelo ao montar o catálogo")
    args = ap.parse_args()

    if not args.csv.exists():
        sys.exit(f"CSV não encontrado: {args.csv}")

    rows, meta = read_csv_rows(args.csv, sep=args.sep, encoding=args.encoding)
    print(f"{len(rows)} linhas | sep={meta['sep']!r} encoding={meta['encoding']} | colunas: {meta['columns']}")
    if args.limit:
        rows = rows[: args.limit]

    cols = meta["columns"]
    if args.col_descricao not in cols:
        sys.exit(f"Coluna '{args.col_descricao}' não existe. Colunas: {cols}\n"
                 f"Use --col-descricao NOME (e --col-cargo / --col-nivel).")
    for flag, name in (("--col-cargo", args.col_cargo), ("--col-nivel", args.col_nivel)):
        if name not in cols:
            print(f"[aviso] coluna '{name}' não existe; ignorando (use {flag} NOME).", file=sys.stderr)

    cfg = Config(col_desc=args.col_descricao, col_cargo=args.col_cargo, col_nivel=args.col_nivel,
                 col_id=args.col_id, fuzzy=not args.sem_fuzzy, threshold=args.threshold, top=args.top)

    ensure_catalogs(args.lang, need_occupations=not args.sem_ocupacoes, workers=args.workers)
    matcher = load_matcher(args.lang)
    occ_index = None if args.sem_ocupacoes else load_occupation_index(args.lang)
    esco = None
    com_ocupacao = occ_index is not None

    results = process_rows(rows, cfg, matcher, occ_index, esco,
                           progress=lambda i, n: print(f"  {i}/{n}", file=sys.stderr))
    resumo = write_outputs(results, args.out, cfg, meta, com_ocupacao)

    print(f"\n{resumo['n_vagas']} vagas")
    print("Extração de skills:", resumo["status_extracao"])
    if com_ocupacao:
        print("Encaixe em ocupações ESCO:", resumo["encaixe"])
    print("Níveis:", {k: resumo["niveis"][k] for k in sorted(resumo["niveis"], key=level_sort_key)})
    if resumo["niveis_nao_reconhecidos"]:
        print("Níveis não reconhecidos (viraram 'outro'):", resumo["niveis_nao_reconhecidos"])
    print(f"\nArquivos em {args.out}/")


if __name__ == "__main__":
    main()
