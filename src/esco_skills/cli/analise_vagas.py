"""Análise avançada da tabela de vagas (indicadores, tempo até fechar, associações, texto).

    uv run esco-analise-vagas                       # lê output/perfil_vagas/vagas_base_selecionada.csv (saída do esco-perfil-vagas)
    uv run esco-analise-vagas input\\vagas.csv       # ou direto a tabela completa
    uv run esco-analise-vagas --demo                # dados sintéticos, sem arquivo

Sem instalar nada: `python -m esco_skills.cli.analise_vagas ...` (precisa só de numpy, pandas e matplotlib).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from esco_skills.core.output import utf8_stdout
from esco_skills.vagas.escopo import Escopo
from esco_skills.core.paths import OUTPUT_DIR
from esco_skills.vagas.analise import config as C
from esco_skills.vagas.analise import demo, pipeline, relatorio

ARQUIVO_PADRAO = OUTPUT_DIR / "perfil_vagas" / "vagas_base_selecionada.csv"
SAIDA_PADRAO = OUTPUT_DIR / "analise_vagas"


def main(argv=None) -> int:
    utf8_stdout()
    ap = argparse.ArgumentParser(prog="esco-analise-vagas", description="Análise avançada da tabela de vagas (1 linha por vaga ou histórico de snapshots).")
    ap.add_argument("arquivo", nargs="?", help=f"CSV/TSV/Parquet: a tabela de vagas completa OU o vagas_base_selecionada.csv do esco-perfil-vagas (padrão: {ARQUIVO_PADRAO})")
    ap.add_argument("--demo", action="store_true", help="roda com dados sintéticos (não precisa de arquivo)")
    ap.add_argument("--saida", default=str(SAIDA_PADRAO), help=f"pasta de saída (padrão: {SAIDA_PADRAO})")
    ap.add_argument("--sep", help="separador (detecta sozinho)")
    ap.add_argument("--encoding", help="encoding (detecta sozinho: utf-8-sig, cp1252, latin-1)")
    ap.add_argument("--nrows", type=int, help="lê só as primeiras N linhas (teste rápido)")
    ap.add_argument("--bloco", type=int, default=200_000, help="linhas por bloco de leitura (padrão 200000)")
    ap.add_argument("--min-n", type=int, default=30, help="tamanho mínimo de grupo em rankings/tabelas (padrão 30)")
    ap.add_argument("--top-cat", type=int, default=12, help="valores mais frequentes por coluna nas associações (padrão 12)")
    ap.add_argument("--min-palavras", type=int, default=15, help="mínimo de palavras para 'descrição útil' (padrão 15)")
    ap.add_argument("--data-obs", help="data de corte aaaa-mm-dd (padrão: maior data encontrada)")
    ap.add_argument("--sem-texto", action="store_true", help="pula a análise de texto")
    ap.add_argument("--sem-xlsx", action="store_true", help="não gera tabelas.xlsx")
    ap.add_argument("--n-demo", type=int, default=4000, help="vagas do --demo (padrão 4000)")
    ap.add_argument("--semente", type=int, default=11, help="semente do --demo")
    ap.add_argument("--sem-escopo", action="store_true", help="analisa todas as vagas, sem os filtros do estudo")
    a = ap.parse_args(argv)
    if not a.arquivo and not a.demo:
        if not ARQUIVO_PADRAO.exists():
            ap.error(f"informe o ARQUIVO, rode antes o esco-perfil-vagas (gera {ARQUIVO_PADRAO}) ou use --demo")
        a.arquivo = str(ARQUIVO_PADRAO)
    cfg = C.Config(arquivo=Path(a.arquivo) if a.arquivo else None, saida=Path(a.saida), sep=a.sep, encoding=a.encoding, nrows=a.nrows,
                   bloco=a.bloco, min_n=a.min_n, top_categorias=a.top_cat, min_palavras=a.min_palavras, data_obs=a.data_obs,
                   sem_texto=a.sem_texto, sem_xlsx=a.sem_xlsx, demo=a.demo, escopo=None if a.demo or a.sem_escopo else Escopo(), n_demo=a.n_demo, semente=a.semente)
    df_demo = None
    if a.demo:
        df_demo, _ = demo.gerar(a.n_demo, a.semente)
        cfg.log(f"Modo demo: {len(df_demo):,} linhas sintéticas.".replace(",", "."))
    R = pipeline.executar(cfg, df_demo)
    pipeline.gravar(R, cfg)
    dest = relatorio.gerar(R, cfg)
    cfg.log(f"\nPronto. Abra: {dest.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
