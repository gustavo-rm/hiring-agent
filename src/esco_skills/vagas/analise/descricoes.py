"""Análise do texto das descrições: léxico de skills, anos de experiência, formação, termos distintivos e co-ocorrência.

Vagas confidenciais ficam de fora de toda análise de texto. Nada do texto original é gravado nas saídas (só termos agregados).
"""
from __future__ import annotations

from collections import Counter

import numpy as np
import pandas as pd

from esco_skills.core.texto import normalize

from . import config as C
from . import estat, lexico


def _elegiveis(df: pd.DataFrame) -> pd.Series:
    ok = df["descricao_util"] if "descricao_util" in df else pd.Series(False, index=df.index)
    if "confidencial" in df:
        ok = ok & (df["confidencial"] != "sim")
    return ok


def extrair_features(df: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray, list[tuple[str, str]], pd.Series]:
    """Acrescenta anos_exp e exige_* ao df. Devolve (df, matriz vaga x termo do léxico, rótulos, máscara de elegíveis)."""
    df = df.copy()
    ok = _elegiveis(df)
    nlex = len(lexico.LEXICO)
    mat = np.zeros((len(df), nlex), dtype=bool)
    anos = np.full(len(df), np.nan)
    flags = {k: np.zeros(len(df), dtype=bool) for k in lexico.FORMACAO}
    textos = df["_texto_norm"].to_numpy() if "_texto_norm" in df else np.array([""] * len(df))
    for pos in np.flatnonzero(ok.to_numpy()):
        achados, a, f = lexico.extrair(textos[pos])
        mat[pos, achados] = True
        anos[pos] = a
        for k, v in f.items():
            flags[k][pos] = v
    df["anos_exp"] = anos
    for k, v in flags.items():
        df[k] = v
    df["n_skills_lexico"] = mat.sum(axis=1)
    return df, mat, [(c, r) for c, r, _ in lexico.LEXICO], ok


def prevalencia(df: pd.DataFrame, mat: np.ndarray, rot: list, ok: pd.Series, grupo: str | None, min_n: int, max_grupos: int = 8) -> pd.DataFrame:
    """% de vagas (com descrição útil) que citam cada termo do léxico, no total ou por grupo."""
    base = ok.to_numpy()
    if base.sum() == 0:
        return pd.DataFrame()
    if grupo is None:
        g = pd.Series("todas", index=df.index)
    elif grupo in df:
        g = df[grupo].astype("string").fillna("(vazio)")
    else:
        return pd.DataFrame()
    cont = g[ok].value_counts()
    grupos = [x for x in cont[cont >= min_n].index[:max_grupos]]
    if grupo == "nivel_normalizado":
        grupos = sorted(grupos, key=lambda n: C.NIVEL_ORDEM.index(n) if n in C.NIVEL_ORDEM else 99)
    linhas = []
    for i, (cat, rotulo) in enumerate(rot):
        r = {"categoria": cat, "termo": rotulo}
        for gv in grupos:
            idx = (g == gv).to_numpy() & base
            r[str(gv)] = mat[idx, i].mean()
        r["geral"] = mat[base, i].mean()
        r["vagas_geral"] = int(mat[base, i].sum())
        linhas.append(r)
    out = pd.DataFrame(linhas)
    return out[out["vagas_geral"] > 0].sort_values("geral", ascending=False).reset_index(drop=True)


def cooccorrencia(mat: np.ndarray, rot: list, ok: pd.Series, min_n: int) -> pd.DataFrame:
    """Pares de termos do léxico que aparecem juntos mais do que o acaso (NPMI e lift)."""
    m = mat[ok.to_numpy()].astype(np.float32)
    n = len(m)
    if n < 2 * min_n:
        return pd.DataFrame()
    co = m.T @ m
    cont = np.diag(co)
    linhas = []
    idx = [i for i in range(len(rot)) if cont[i] >= min_n]
    for a in range(len(idx)):
        for b in range(a + 1, len(idx)):
            i, j = idx[a], idx[b]
            nij = co[i, j]
            if nij < min_n:
                continue
            pi, pj, pij = cont[i] / n, cont[j] / n, nij / n
            lift = pij / (pi * pj)
            npmi = np.log(lift) / (-np.log(pij)) if pij < 1 else 0.0
            linhas.append({"termo_a": rot[i][1], "categoria_a": rot[i][0], "termo_b": rot[j][1], "categoria_b": rot[j][0],
                           "vagas_juntas": int(nij), "pct_a": pi, "pct_b": pj, "confianca_a_para_b": nij / cont[i],
                           "confianca_b_para_a": nij / cont[j], "lift": lift, "npmi": npmi})
    out = pd.DataFrame(linhas)
    return out.sort_values("npmi", ascending=False).reset_index(drop=True) if not out.empty else out


def anos_por_grupo(df: pd.DataFrame, ok: pd.Series) -> pd.DataFrame | None:
    if "anos_exp" not in df:
        return None
    d = df[ok & df["nivel_normalizado"].notna()]
    linhas = []
    for nivel, sub in d.groupby("nivel_normalizado"):
        if len(sub) < 10:
            continue
        a = sub["anos_exp"].dropna()
        linhas.append({"nivel": nivel, "vagas_com_descricao": len(sub), "pct_cita_anos": len(a) / len(sub),
                       "anos_p25": a.quantile(.25) if len(a) else np.nan, "anos_mediana": a.median() if len(a) else np.nan,
                       "anos_p75": a.quantile(.75) if len(a) else np.nan,
                       **{k: float(sub[k].mean()) for k in lexico.FORMACAO if k in sub}})
    out = pd.DataFrame(linhas)
    if out.empty:
        return None
    return out.sort_values("nivel", key=lambda s: s.map(lambda n: C.NIVEL_ORDEM.index(n) if n in C.NIVEL_ORDEM else 99)).reset_index(drop=True)


def termos_distintivos(df: pd.DataFrame, ok: pd.Series, grupo: str, min_n: int, usar_titulo: bool = False, top: int = 15,
                       max_grupos: int = 8, min_df: int = 5) -> pd.DataFrame:
    """Termos (e bigramas) típicos de cada grupo versus o resto, por log-odds com prior informativo (z>0: típico do grupo)."""
    col = C.TITULO if usar_titulo and C.TITULO in df else None
    if grupo not in df or (not usar_titulo and "_texto_norm" not in df):
        return pd.DataFrame()
    base = ok if not usar_titulo else df[C.TITULO].notna() if col else ok
    g = df[grupo].astype("string")
    cont = g[base].value_counts()
    grupos = [x for x in cont[cont >= min_n].index[:max_grupos] if x not in ("(vazio)",)]
    if len(grupos) < 2:
        return pd.DataFrame()
    fonte = df[col].map(normalize) if col else df["_texto_norm"]
    cont_g: dict[str, Counter] = {x: Counter() for x in grupos}
    total, n_g, n_tot = Counter(), Counter(), 0
    for texto, gv, b in zip(fonte.to_numpy(), g.to_numpy(), base.to_numpy()):
        if not b or not isinstance(texto, str):
            continue
        termos = lexico.tokens(texto) | (lexico.bigramas(texto) if not usar_titulo else set())
        if not termos:
            continue
        n_tot += 1
        total.update(termos)
        if gv in cont_g:
            cont_g[gv].update(termos)
            n_g[gv] += 1
    vocab = [t for t, c in total.items() if c >= min_df]
    if len(vocab) < 20:
        return pd.DataFrame()
    y_tot = np.array([total[t] for t in vocab], dtype=float)
    linhas = []
    for gv in grupos:
        y_g = np.array([cont_g[gv][t] for t in vocab], dtype=float)
        z = estat.log_odds_z(y_g, y_tot, float(n_g[gv]), float(n_tot))
        ordem = np.argsort(-z)[:top]
        for rk, i in enumerate(ordem, 1):
            if y_g[i] < max(3, 0.03 * n_g[gv]):    # evita termos raros demais para sustentar o grupo
                continue
            linhas.append({"grupo": gv, "posicao": rk, "termo": vocab[i], "z": float(z[i]), "pct_no_grupo": y_g[i] / n_g[gv],
                           "pct_no_resto": (y_tot[i] - y_g[i]) / max(n_tot - n_g[gv], 1), "vagas_no_grupo": int(y_g[i])})
    return pd.DataFrame(linhas)


def modelos_repetidos(df: pd.DataFrame, top: int = 15) -> tuple[dict, pd.DataFrame]:
    """Descrições idênticas em várias vagas (modelos/templates): importante para não superestimar skills repetidas.

    Devolve (resumo, tabela dos maiores grupos com o cargo mais comum - nunca o texto).
    """
    vazio = ({}, pd.DataFrame())
    if "_descricao_chave" not in df or df["_descricao_chave"].notna().sum() == 0:
        return vazio
    d = df[df["_descricao_chave"].notna()]
    if "confidencial" in df:
        d = d[d["confidencial"] != "sim"]
    vc = d["_descricao_chave"].value_counts()
    rep = vc[vc > 1]
    resumo = {"descricoes_repetidas": int(len(rep)), "vagas_em_descricao_repetida": int(rep.sum()),
              "pct_das_vagas": float(rep.sum() / len(d)) if len(d) else 0.0, "maior_grupo": int(rep.iloc[0]) if len(rep) else 1}
    ex = []
    for h, n in rep.head(top).items():
        sub = d[d["_descricao_chave"] == h]
        ex.append({"vagas_com_o_mesmo_texto": int(n), "cargo_mais_comum": sub["cargo_base"].mode().iat[0] if len(sub) else "",
                   "cargos_distintos": int(sub["cargo_base"].nunique())})
    return resumo, pd.DataFrame(ex)
