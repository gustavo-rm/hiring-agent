"""Associações: Cramér's V entre categóricas, relação de cada variável com desfechos, regras de associação (suporte/confiança/lift)."""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from . import config as C
from . import estat

OUTROS, VAZIO = "(outros)", "(vazio)"


# ------------------------------------------------------------------------------------------ preparação
def categoricas(df: pd.DataFrame, cfg: C.Config, colunas: list[str] | None = None) -> pd.DataFrame:
    """Colunas categóricas com cardinalidade limitada: top-N valores, resto = '(outros)', nulo = '(vazio)'."""
    out = {}
    for c in colunas or C.CATEGORICAS_ASSOCIACAO:
        if c not in df:
            continue
        s = df[c].astype("string").str.strip()
        s = s.mask(s == "", None)
        if s.nunique(dropna=True) < 2:
            continue
        top = s.value_counts().head(cfg.top_categorias).index
        s = s.where(s.isin(top) | s.isna(), OUTROS).fillna(VAZIO)
        out[c] = s.astype(object)
    return pd.DataFrame(out, index=df.index)


def desfechos(df: pd.DataFrame) -> dict[str, tuple[pd.Series, str]]:
    """Desfechos binários: nome -> (série 0/1 com NaN fora da população, descrição da população)."""
    d: dict[str, tuple[pd.Series, str]] = {}
    enc = df["situacao"].isin(["fechada", "cancelada"])
    d["cancelada"] = ((df["situacao"] == "cancelada").astype(float).where(enc), "entre vagas encerradas (fechadas + canceladas)")
    if "dias_ate_fechar" in df and df["dias_ate_fechar"].notna().sum() >= 50:
        p75 = df["dias_ate_fechar"].quantile(.75)
        d["lenta"] = ((df["dias_ate_fechar"] > p75).astype(float).where(df["dias_ate_fechar"].notna()),
                      f"entre vagas fechadas; lenta = mais de {p75:.0f} dias (percentil 75)")
    if "sla_estourado" in df and df["sla_estourado"].notna().sum() >= 50:
        d["sla_estourado"] = (df["sla_estourado"].astype(float), "entre vagas com SLA informado")
    if "descricao_util" in df:
        d["desc_inutil"] = ((~df["descricao_util"]).astype(float), "todas as vagas (descrição curta ou vazia)")
    return d


# ------------------------------------------------------------------------------------------ V entre pares
def matriz_cramer(cats: pd.DataFrame, limite_redundante: float = 0.95) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(tabela longa dos pares, matriz simétrica de V). Pares com V >= limite são redundantes (uma coluna quase determina a outra)."""
    cols = list(cats.columns)
    m = pd.DataFrame(np.eye(len(cols)), index=cols, columns=cols)
    linhas = []
    for a, b in itertools.combinations(cols, 2):
        r = estat.cramers_v(pd.crosstab(cats[a], cats[b]))
        nmi = estat.info_mutua_normalizada(pd.crosstab(cats[a], cats[b]))
        m.loc[a, b] = m.loc[b, a] = r["v"]
        linhas.append({"coluna_a": a, "coluna_b": b, "cramer_v": r["v"], "info_mutua_norm": nmi, "qui2_p": r["p"], "n": r["n"],
                       "redundante": bool(r["v"] >= limite_redundante)})
    tab = pd.DataFrame(linhas).sort_values("cramer_v", ascending=False).reset_index(drop=True) if linhas else pd.DataFrame()
    return tab, m


def forca(v: float) -> str:
    if v != v:
        return "n/d"
    return "quase determinística" if v >= .95 else "forte" if v >= .5 else "moderada" if v >= .3 else "fraca" if v >= .1 else "desprezível"


# ------------------------------------------------------------------------------------------ desfechos
def associacao_desfecho(cats: pd.DataFrame, y: pd.Series, min_n: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(ranking de colunas por V com o desfecho, tabela categoria a categoria com lift e IC de Wilson)."""
    ok = y.notna()
    yv = y[ok].astype(int)
    base = float(yv.mean()) if len(yv) else np.nan
    rank, cat_rows = [], []
    for c in cats.columns:
        x = cats.loc[ok, c]
        tab = pd.crosstab(x, yv)
        if tab.shape[1] < 2:
            continue
        r = estat.cramers_v(tab)
        rank.append({"coluna": c, "cramer_v": r["v"], "forca": forca(r["v"]), "qui2_p": r["p"], "n": r["n"], "categorias": r["linhas"]})
        for cat, g in yv.groupby(x):
            n, k = len(g), int(g.sum())
            if n < min_n or cat in (OUTROS,):
                continue
            lo, hi = estat.wilson(k, n)
            cat_rows.append({"coluna": c, "categoria": cat, "n": n, "eventos": k, "taxa": k / n, "taxa_base": base,
                             "lift": (k / n) / base if base else np.nan, "ic95_baixo": float(lo), "ic95_alto": float(hi),
                             "diferenca_pp": (k / n - base) * 100, "significativo": bool(lo > base or hi < base)})
    rank_df = pd.DataFrame(rank).sort_values("cramer_v", ascending=False).reset_index(drop=True) if rank else pd.DataFrame()
    cat_df = pd.DataFrame(cat_rows)
    if not cat_df.empty:
        cat_df = cat_df.sort_values(["significativo", "lift"], ascending=[False, False]).reset_index(drop=True)
    return rank_df, cat_df


def associacao_numerica(cats: pd.DataFrame, valores: pd.Series, nome: str, min_n: int) -> pd.DataFrame:
    """Quanto cada categórica explica de uma variável numérica (eta², Kruskal-Wallis)."""
    linhas = []
    for c in cats.columns:
        d = pd.DataFrame({"v": valores, "g": cats[c]}).dropna()
        vc = d["g"].value_counts()
        d = d[d["g"].isin(vc[vc >= min_n].index)]
        if d["g"].nunique() < 2 or len(d) < 3 * min_n:
            continue
        h, p = estat.kruskal(d["v"], d["g"])
        med = d.groupby("g")["v"].median()
        linhas.append({"variavel": nome, "coluna": c, "eta2": estat.eta_quadrado(d["v"], d["g"]), "kruskal_H": h, "p": p, "n": len(d),
                       "grupo_mais_baixo": med.idxmin(), "mediana_baixa": med.min(), "grupo_mais_alto": med.idxmax(), "mediana_alta": med.max()})
    out = pd.DataFrame(linhas)
    return out.sort_values("eta2", ascending=False).reset_index(drop=True) if not out.empty else out


def spearman(df: pd.DataFrame, colunas: list[str]) -> pd.DataFrame | None:
    cols = [c for c in colunas if c in df and df[c].notna().sum() >= 30 and df[c].nunique() > 2]
    if len(cols) < 2:
        return None
    return df[cols].apply(pd.to_numeric, errors="coerce").corr(method="spearman")


# ------------------------------------------------------------------------------------------ regras de associação
def itens(cats: pd.DataFrame, min_n: int, max_itens: int = 70, redundantes: set[frozenset] | None = None) -> tuple[np.ndarray, list[tuple[str, str]]]:
    """Matriz binária vaga x item ('coluna=valor'); ignora '(outros)'/'(vazio)'. Guarda os `max_itens` mais frequentes."""
    cand = []
    for c in cats.columns:
        vc = cats[c].value_counts()
        for v, n in vc.items():
            if v not in (OUTROS, VAZIO) and n >= min_n and n < len(cats) * 0.98:
                cand.append((n, c, v))
    cand.sort(reverse=True)
    cand = cand[:max_itens]
    nomes = [(c, v) for _, c, v in cand]
    x = np.column_stack([(cats[c] == v).to_numpy() for c, v in nomes]).astype(np.float32) if nomes else np.zeros((len(cats), 0), np.float32)
    return x, nomes


def regras_pares(x: np.ndarray, nomes: list[tuple[str, str]], redundantes: set[frozenset], min_suporte_n: int, min_lift: float = 1.5) -> pd.DataFrame:
    """Regras A -> B entre itens de colunas diferentes (e não redundantes): suporte, confiança, lift, leverage."""
    n = len(x)
    if x.shape[1] < 2:
        return pd.DataFrame()
    co = x.T @ x
    cont = np.diag(co)
    linhas = []
    for i, j in itertools.combinations(range(len(nomes)), 2):
        ci, cj = nomes[i][0], nomes[j][0]
        if ci == cj or frozenset((ci, cj)) in redundantes:
            continue
        nij = co[i, j]
        if nij < min_suporte_n:
            continue
        pi, pj, pij = cont[i] / n, cont[j] / n, nij / n
        lift = pij / (pi * pj)
        if lift < min_lift:
            continue
        for a, b, na, nb in ((i, j, cont[i], cont[j]), (j, i, cont[j], cont[i])):
            linhas.append({"se": f"{nomes[a][0]} = {nomes[a][1]}", "entao": f"{nomes[b][0]} = {nomes[b][1]}", "vagas_juntas": int(nij),
                           "suporte": pij, "confianca": nij / na, "lift": lift, "leverage": pij - pi * pj, "vagas_antecedente": int(na)})
    out = pd.DataFrame(linhas)
    if out.empty:
        return out
    return out.sort_values(["lift", "vagas_juntas"], ascending=[False, False]).reset_index(drop=True)


def regras_desfecho(x: np.ndarray, nomes: list[tuple[str, str]], y: pd.Series, redundantes: set[frozenset], min_n: int,
                    max_antecedentes: int = 2) -> pd.DataFrame:
    """Combinações de até 2 itens que elevam (ou reduzem) significativamente a taxa do desfecho e acrescentam informação além de cada item sozinho."""
    ok = y.notna().to_numpy()
    if ok.sum() < 3 * min_n or x.shape[1] == 0:
        return pd.DataFrame()
    xs, ys = x[ok], y.to_numpy()[ok].astype(np.float32)
    base = float(ys.mean())
    cont = xs.sum(axis=0)
    ev = xs.T @ ys
    linhas = []

    def add(idx: tuple[int, ...], n: float, k: float, extra: str = ""):
        lo, hi = estat.wilson(k, n)
        sig_alta, sig_baixa = lo > base, hi < base
        if not (sig_alta or sig_baixa):
            return None
        return {"antecedente": " E ".join(f"{nomes[i][0]} = {nomes[i][1]}" for i in idx), "itens": len(idx), "n": int(n), "eventos": int(k),
                "taxa": k / n, "taxa_base": base, "lift": (k / n) / base if base else np.nan, "ic95_baixo": float(lo), "ic95_alto": float(hi),
                "direcao": "aumenta" if sig_alta else "reduz", "ganho_vs_melhor_item": extra}

    for i in range(len(nomes)):
        if cont[i] >= min_n:
            r = add((i,), cont[i], ev[i])
            if r:
                linhas.append(r)
    if max_antecedentes >= 2:
        co = xs.T @ xs
        ev2 = (xs * ys[:, None]).T @ xs
        for i, j in itertools.combinations(range(len(nomes)), 2):
            ci, cj = nomes[i][0], nomes[j][0]
            if ci == cj or frozenset((ci, cj)) in redundantes or co[i, j] < min_n:
                continue
            n, k = co[i, j], ev2[i, j]
            ti, tj = ev[i] / cont[i], ev[j] / cont[j]
            taxa = k / n
            # só interessa se a combinação diz mais do que o melhor item isolado (≥ 5 pp na direção do efeito)
            if taxa > base:
                ganho = taxa - max(ti, tj)
            else:
                ganho = min(ti, tj) - taxa
            if ganho < 0.05:
                continue
            r = add((i, j), n, k, f"{ganho * 100:+.1f} pp")
            if r:
                linhas.append(r)
    out = pd.DataFrame(linhas)
    if out.empty:
        return out
    out["_forca"] = (out["taxa"] - out["taxa_base"]).abs() * np.sqrt(out["n"])
    return out.sort_values("_forca", ascending=False).drop(columns="_forca").reset_index(drop=True)


def pares_redundantes(tab_v: pd.DataFrame) -> set[frozenset]:
    if tab_v is None or tab_v.empty:
        return set()
    return {frozenset((r.coluna_a, r.coluna_b)) for r in tab_v.itertuples() if r.redundante}


def executar(df: pd.DataFrame, cfg: C.Config) -> dict:
    """Roda todas as análises de associação. Devolve dict de DataFrames/objetos (cada item opcional)."""
    res: dict = {}
    cats = categoricas(df, cfg)
    res["cats"] = cats
    if cats.shape[1] < 2:
        return res
    tab_v, mat = matriz_cramer(cats)
    res["cramer_pares"], res["cramer_matriz"] = tab_v, mat
    red = pares_redundantes(tab_v)
    res["redundantes"] = red

    # associação das categóricas com cada desfecho (exclui 'situacao', que define alguns desfechos)
    # colunas redundantes entre si (V >= 0,95) repetiriam o mesmo achado: fica a primeira da lista de CATEGORICAS_ASSOCIACAO
    ordem = {c: i for i, c in enumerate(C.CATEGORICAS_ASSOCIACAO)}
    dominadas = {}
    for par in sorted(red, key=lambda p: sorted(p)):
        a, b = sorted(par, key=lambda c: ordem.get(c, 99))
        if b not in dominadas and a not in dominadas:
            dominadas[b] = a
    res["dominadas"] = dominadas
    base_cats = cats.drop(columns=[c for c in ["situacao", *dominadas] if c in cats])
    res["desfechos"], res["desfecho_rank"], res["desfecho_cat"], res["desfecho_regras"] = {}, {}, {}, {}
    # colunas que definem (ou quase) o próprio desfecho ficam de fora dele, para não "descobrir" o óbvio
    # 'trimestre_criacao' sai dos desfechos de tempo: vagas recentes ainda não tiveram tempo de fechar/cancelar (viés de censura)
    excl = {"desc_inutil": {"faixa_palavras", "idioma_descricao"}, "sla_estourado": {"status_sla_selecao", "trimestre_criacao"},
            "lenta": {"status_sla_selecao", "trimestre_criacao"}, "cancelada": {"status_sla_selecao", "trimestre_criacao"}}
    for nome, (y, pop) in desfechos(df).items():
        if y.notna().sum() < 3 * cfg.min_n or y.dropna().nunique() < 2:
            continue
        bc = base_cats.drop(columns=[c for c in excl.get(nome, ()) if c in base_cats])
        xo, no = itens(bc, cfg.min_n)
        res["desfechos"][nome] = pop
        rank, catdf = associacao_desfecho(bc, y, cfg.min_n)
        res["desfecho_rank"][nome], res["desfecho_cat"][nome] = rank, catdf
        res["desfecho_regras"][nome] = regras_desfecho(xo, no, y, red, cfg.min_n)
    x, nomes = itens(base_cats, cfg.min_n)
    res["itens"] = nomes

    res["numericas"] = []
    for col, nome in (("dias_ate_fechar", "dias_ate_fechar"), ("n_palavras_descricao", "n_palavras_descricao"), ("valor_maximo_contratacao", "valor_maximo")):
        if col in df and df[col].notna().sum() >= 100:
            v = df[col].where(df[col] > 0) if col.startswith("valor") else df[col]
            t = associacao_numerica(base_cats, v, nome, cfg.min_n)
            if not t.empty:
                res["numericas"].append(t)
    res["regras_pares"] = regras_pares(x, nomes, red, cfg.min_n)
    res["spearman"] = spearman(df, ["dias_ate_fechar", "dias_em_aberto", "dias_restantes_sla", "n_palavras_descricao", "anos_exp",
                                    "valor_minimo_contratacao", "valor_maximo_contratacao", "numero_score_complexidade_hub", "nivel_ordem"])
    return res
