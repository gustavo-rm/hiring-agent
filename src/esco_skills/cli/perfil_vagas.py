"""Análise completa da tabela de vagas (144 colunas) antes do cruzamento com extração de skills.

    uv sync --extra analise                                   # 1ª vez (pandas + matplotlib)
    uv run esco-perfil-vagas input\\vagas.csv                 # análise completa
    uv run esco-perfil-vagas input\\vagas.csv --nrows 200000  # teste rápido nas primeiras linhas
    uv run esco-perfil-vagas --gerar-exemplo input\\vagas_sinteticas.csv   # CSV sintético para testar

O que faz: confere o cabeçalho contra o schema, perfila TODAS as colunas, descobre o grão (snapshots x
candidatos), seleciona as colunas relevantes, reduz para 1 linha por vaga, mede a qualidade do texto,
gera tabelas, gráficos e relatorio.html em output/perfil_vagas/, e grava vagas_para_cruzamento.csv
(pronta para `vagas-skills`).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from esco_skills.core.output import utf8_stdout
from esco_skills.core.paths import INPUT_DIR


def main() -> None:
    utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("arquivo", type=Path, nargs="?", default=INPUT_DIR / "vagas.csv", help="CSV (ou .parquet) da tabela de vagas")
    ap.add_argument("--saida", type=Path, help="pasta de saída (padrão: output/perfil_vagas)")
    ap.add_argument("--schema", type=Path, help="CSV do schema (padrão: o schema embutido no pacote)")
    ap.add_argument("--sep", help="separador (padrão: detecta pelo cabeçalho)")
    ap.add_argument("--encoding", help="encoding (padrão: utf-8, depois cp1252)")
    ap.add_argument("--chave", default="codigo_requisicao_vaga", help="coluna que identifica a vaga")
    ap.add_argument("--nivel-selecao", type=int, choices=(1, 2, 3), default=2,
                    help="1 = só essenciais, 2 = + recomendadas (padrão), 3 = + opcionais")
    ap.add_argument("--rapido", action="store_true", help="não perfila as 144 colunas (só grão, seleção por catálogo e base)")
    ap.add_argument("--nrows", type=int, help="usa só as N primeiras linhas")
    ap.add_argument("--bloco", type=int, default=100_000, help="linhas por bloco de leitura (reduza se faltar memória)")
    ap.add_argument("--min-palavras", type=int, default=15, help="mínimo de palavras para a descrição ser utilizável")
    ap.add_argument("--gerar-exemplo", type=Path, metavar="CSV", help="gera um CSV sintético com o schema e sai")
    ap.add_argument("--n-vagas", type=int, default=3000, help="nº de vagas do CSV sintético")
    ap.add_argument("--sem-escopo", action="store_true", help="analisa todas as vagas, sem os filtros do estudo")
    args = ap.parse_args()

    if args.gerar_exemplo:
        from esco_skills.vagas.perfil.sintetico import gerar_csv
        p = gerar_csv(args.gerar_exemplo, args.n_vagas, schema_path=args.schema)
        print(f"CSV sintético gerado: {p}\nAgora rode: uv run esco-perfil-vagas {p}")
        return

    try:
        import matplotlib  # noqa: F401
        import pandas  # noqa: F401
    except ImportError:
        sys.exit("Faltam dependências da análise. Rode:  uv sync --extra analise")

    from esco_skills.vagas.perfil.pipeline import SAIDA_PADRAO, Config, executar

    if not args.arquivo.exists():
        sys.exit(f"Arquivo não encontrado: {args.arquivo}\n(salve o CSV da tabela em input\\vagas.csv ou passe o caminho)")
    from esco_skills.vagas.escopo import Escopo
    cfg = Config(escopo=None if args.sem_escopo else Escopo(), arquivo=args.arquivo, saida=args.saida or SAIDA_PADRAO, schema=args.schema, sep=args.sep,
                 encoding=args.encoding, chave=args.chave, nivel_selecao=args.nivel_selecao,
                 perfil_completo=not args.rapido, nrows=args.nrows, tamanho_bloco=args.bloco,
                 min_palavras=args.min_palavras)
    r = executar(cfg)
    print(f"\n{r['base']['vagas']} vagas | {r['vagas_aptas']} aptas ao cruzamento | {len(r['colunas_selecionadas'])} colunas selecionadas")
    for a in r["alertas"][:12]:
        print(" -", a)
    print("\nPróximo passo:\n ", r["comando_proximo"])


if __name__ == "__main__":
    main()
