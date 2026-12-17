"""Indicadores globais e por segmento, e concentração (Pareto/HHI/Gini)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C
from . import estat


def _q(s: pd.Series, q: float) -> float:
    s = s.dropna()
    return float(s.quantile(q)) if len(s) else float("nan")


def _resumo(sub: pd.DataFrame, total: int) -> dict:
    n = len(sub)
    f, c, a = (int((sub["situacao"] == s).sum()) for s in ("fechada", "cancelada", "aberta"))
    enc = f + c
    lo, hi = estat.wilson(c, enc) if enc else (np.nan, np.nan)
    r = {"vagas": n, "pct_do_total": n / total if total else np.nan, "abertas": a, "fechadas": f, "canceladas": c,
         "pct_cancelada_entre_encerradas": c / enc if enc else np.nan, "ic95_cancel_baixo": float(lo), "ic95_cancel_alto": float(hi)}
    if "dias_ate_fechar" in sub:
        r.update(dias_fechar_p50=_q(sub["dias_ate_fechar"], .5), dias_fechar_p90=_q(sub["dias_ate_fechar"], .9))
    if "idade_aberta" in sub:
        r["idade_aberta_mediana"] = _q(sub["idade_aberta"], .5)
    if "sla_estourado" in sub and sub["sla_estourado"].notna().any():
        r["pct_sla_estourado"] = float(sub["sla_estourado"].dropna().astype(float).mean())
    if "descricao_util" in sub:
        r["pct_desc_util"] = float(sub["descricao_util"].mean())
        r["palavras_mediana"] = _q(sub["n_palavras_descricao"], .5)
    if "anos_exp" in sub:
        r["anos_exp_mediana"] = _q(sub["anos_exp"], .5)
        r["pct_cita_experiencia"] = float(sub["anos_exp"].notna().mean())
    for c_ in ("valor_minimo_contratacao", "valor_maximo_contratacao"):
        if c_ in sub:
            r[c_.replace("_contratacao", "_mediana")] = _q(sub[c_].where(sub[c_] > 0), .5)
    return r


def kpis_segmento(df: pd.DataFrame, col: str, min_n: int = 30, max_grupos: int = 200) -> pd.DataFrame | None:
    if col not in df or df[col].nunique(dropna=True) < 2:
        return None
    chave = df[col].astype("string").fillna("(vazio)")
    top = chave.value_counts().head(max_grupos)
    linhas = []
    for valor, n in top.items():
        if n < min_n:
            continue
        linhas.append({col: valor, **_resumo(df[chave == valor], len(df))})
    out = pd.DataFrame(linhas)
    if out.empty:
        return None
    if col == "nivel_normalizado":
        out = out.sort_values(col, key=lambda s: s.map(lambda n: C.NIVEL_ORDEM.index(n) if n in C.NIVEL_ORDEM else 99))
    else:
        out = out.sort_values("vagas", ascending=False)
    return out.reset_index(drop=True)


def concentracao(serie: pd.Series, rotulo: str = "valor", top: int = 200) -> tuple[pd.DataFrame, dict]:
    vc = serie.dropna().astype(str)
    vc = vc[vc.str.strip() != ""].value_counts()
    if vc.empty:
        return pd.DataFrame(), {}
    acum = vc.cumsum() / vc.sum()
    tab = pd.DataFrame({"posicao": np.arange(1, len(vc) + 1), rotulo: vc.index, "vagas": vc.to_numpy(),
                        "pct": (vc / vc.sum()).to_numpy(), "pct_acumulado": acum.to_numpy()}).head(top)
    p = (vc / vc.sum()).to_numpy()
    m = {"distintos": int(len(vc)), "com_uma_vaga": int((vc == 1).sum()), "pct_top1": float(p[0]),
         "pct_top10": float(p[:10].sum()), "hhi": float((p ** 2).sum()), "gini": estat.gini(vc.to_numpy()),
         "n_para_50": int((acum < .5).sum() + 1), "n_para_80": int((acum < .8).sum() + 1), "n_para_90": int((acum < .9).sum() + 1)}
    return tab, m


def kpis_globais(df: pd.DataFrame, meta: dict, curvas: dict | None = None) -> dict:
    n = len(df)
    sit = df["situacao"].value_counts()
    f, c, a = (int(sit.get(s, 0)) for s in ("fechada", "cancelada", "aberta"))
    k = {"vagas": n, "data_corte": meta.get("data_obs"), "abertas": a, "fechadas": f, "canceladas": c,
         "pct_abertas": a / n, "pct_fechadas": f / n, "pct_canceladas": c / n,
         "pct_cancelada_entre_encerradas": c / (f + c) if f + c else np.nan}
    if C.CRIACAO in df:
        k["primeira_criacao"], k["ultima_criacao"] = str(df[C.CRIACAO].min().date()), str(df[C.CRIACAO].max().date())
        m = df[C.CRIACAO].dt.to_period("M").value_counts().sort_index()
        if len(m) >= 7:
            ult3, ant3 = m.iloc[-4:-1].sum(), m.iloc[-7:-4].sum()   # ignora o último mês (parcial)
            k["variacao_criacao_3m_vs_3m_anterior"] = float(ult3 / ant3 - 1) if ant3 else np.nan
            k["criadas_por_mes_mediana"] = float(m.iloc[:-1].median())
    if "dias_ate_fechar" in df:
        for q in (.5, .75, .9):
            k[f"dias_fechar_p{int(q * 100)}"] = _q(df["dias_ate_fechar"], q)
    if curvas and "geral" in curvas:
        t = curvas["geral"]
        for d in (30, 60, 90, 180):
            k[f"prob_fechar_ate_{d}d"] = estat.valor_em(t, d, "cif_1")
            k[f"prob_cancelar_ate_{d}d"] = estat.valor_em(t, d, "cif_2")
    if "idade_aberta" in df:
        k["idade_aberta_mediana"] = _q(df["idade_aberta"], .5)
        k["abertas_mais_de_90d"] = float((df["idade_aberta"].dropna() > 90).mean()) if df["idade_aberta"].notna().any() else np.nan
    if "sla_estourado" in df and df["sla_estourado"].notna().any():
        ab = df[df["situacao"] == "aberta"]["sla_estourado"].dropna()
        k["pct_abertas_sla_estourado"] = float(ab.astype(float).mean()) if len(ab) else np.nan
    for col, nome in (("recrutamento_externo", "pct_externa"), ("itau_vaga_efetiva", "pct_efetiva"), ("flag_vaga_pcd", "pct_pcd"),
                      ("flag_vaga_afirmativa", "pct_afirmativa"), ("confidencial", "pct_confidencial")):
        if col in df and df[col].notna().any():
            k[nome] = float((df[col] == "sim").sum() / df[col].notna().sum())
    if "descricao_util" in df:
        k["pct_desc_util"] = float(df["descricao_util"].mean())
        k["palavras_mediana"] = _q(df.loc[df["n_palavras_descricao"] > 0, "n_palavras_descricao"], .5)
        k["pct_desc_repetida"] = float(df["_descricao_chave"].dropna().duplicated(keep=False).mean()) if df["_descricao_chave"].notna().any() else np.nan
        k["pct_desc_ingles_espanhol"] = float(df["idioma_descricao"].isin(["en", "es"]).mean())
    if "anos_exp" in df:
        k["pct_cita_anos_experiencia"] = float(df["anos_exp"].notna().mean())
    _, conc = concentracao(df["cargo_base"], "cargo_base")
    if conc:
        k["cargos_base_distintos"], k["cargos_base_p/80pct"] = conc["distintos"], conc["n_para_80"]
        k["cargo_base_top1_pct"] = conc["pct_top1"]
    return k
