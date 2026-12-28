"""Extrai as skills das vagas do escopo com um LLM.

    uv run vagas-skills --cliente simulado --limit 20     # testa o fluxo, sem modelo
    uv run vagas-skills                                   # modelo interno (llm/cliente.py)

Lê output/perfil_vagas/vagas_para_cruzamento.csv (saída do esco-perfil-vagas) e grava em output/skills/:
vagas_skills.csv, skills_frequencia.csv (por carreira e nível), erros.csv e cache.jsonl.
Se parar no meio, rode de novo: o que já foi respondido vem do cache.
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from esco_skills.core.documents import read_csv_rows
from esco_skills.core.output import utf8_stdout, write_csv
from esco_skills.core.paths import OUTPUT_DIR
from esco_skills.llm.cliente import criar_cliente
from esco_skills.llm.extrator import ExtratorSkills

ENTRADA = OUTPUT_DIR / "perfil_vagas" / "vagas_para_cruzamento.csv"
MAX_FALHAS_SEGUIDAS = 10


def main(argv=None) -> int:
    utf8_stdout()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("arquivo", type=Path, nargs="?", default=ENTRADA)
    ap.add_argument("--cliente", default="empresa", help="empresa | simulado | modulo:Classe")
    ap.add_argument("--saida", type=Path, default=OUTPUT_DIR / "skills")
    ap.add_argument("--limit", type=int, help="processa só as N primeiras vagas")
    a = ap.parse_args(argv)
    if not a.arquivo.exists():
        sys.exit(f"Arquivo não encontrado: {a.arquivo}\nRode antes o esco-perfil-vagas.")

    rows, meta = read_csv_rows(a.arquivo)
    if "carreira" not in meta["columns"] or "descricao_vaga" not in meta["columns"]:
        sys.exit("O arquivo precisa ter as colunas carreira e descricao_vaga (saída do esco-perfil-vagas com escopo).")
    rows = rows[: a.limit] if a.limit else rows
    cliente = criar_cliente(a.cliente)
    extrator = ExtratorSkills(cliente, cache=a.saida / "cache.jsonl")

    longas, erros, falhas = [], [], 0
    n_grupo, freq = Counter(), Counter()
    for i, r in enumerate(rows, 1):
        vaga = {"id_vaga": r.get("codigo_requisicao_vaga", i), "carreira": r.get("carreira", ""),
                "nivel": r.get("nivel_normalizado", "")}
        try:
            skills = extrator.extrair(r.get("descricao_vaga", ""),
                                      r.get("nome_titulo_vaga") or r.get("descricao_cargo_vaga", ""))
            falhas = 0
        except NotImplementedError as e:
            sys.exit(str(e))
        except Exception as e:    # noqa: BLE001 - uma vaga com erro não derruba o lote
            erros.append({**vaga, "erro": f"{type(e).__name__}: {e}"[:300]})
            falhas += 1
            if falhas >= MAX_FALHAS_SEGUIDAS:
                print(f"[erro] {falhas} falhas seguidas; interrompendo. Último erro: {e}", file=sys.stderr)
                break
            continue
        grupo = (vaga["carreira"], vaga["nivel"])
        n_grupo[grupo] += 1
        for s in skills:
            longas.append({**vaga, **s.to_dict()})
            freq[(*grupo, normalize_nome(s.nome))] += 1
        if i % 50 == 0 or i == len(rows):
            print(f"  {i}/{len(rows)}", file=sys.stderr)

    write_csv(a.saida / "vagas_skills.csv", longas,
              ["id_vaga", "carreira", "nivel", "nome", "categoria", "obrigatoria", "evidencia", "evidencia_no_texto"])
    write_csv(a.saida / "skills_frequencia.csv",
              [{"carreira": c, "nivel": n, "skill": s, "vagas": q, "pct_vagas": round(100 * q / n_grupo[(c, n)], 1)}
               for (c, n, s), q in sorted(freq.items(), key=lambda kv: (kv[0][0], kv[0][1], -kv[1]))],
              ["carreira", "nivel", "skill", "vagas", "pct_vagas"])
    write_csv(a.saida / "erros.csv", erros, ["id_vaga", "carreira", "nivel", "erro"])
    print(f"\n{sum(n_grupo.values())} vagas processadas | {len(longas)} skills | {len(erros)} erros -> {a.saida}")
    return 1 if erros else 0


def normalize_nome(nome: str) -> str:
    return " ".join(nome.lower().split())


if __name__ == "__main__":
    sys.exit(main())
