"""Série temporal: fluxo e backlog mensais, curvas de fechamento/cancelamento (riscos competitivos), coortes, sazonalidade."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C
from . import estat

PONTOS = (30, 60, 90, 180)


def fluxo_mensal(df: pd.DataFrame) -> pd.DataFrame | None:
    if C.CRIACAO not in df:
        return None
    cr = df[C.CRIACAO].dropna()
    fim = df.loc[df["situacao"] == "fechada", C.FECHAMENTO].dropna() if C.FECHAMENTO in df else pd.Series(dtype="datetime64[ns]")
    can = df.loc[df["situacao"] == "cancelada", C.CANCELAMENTO].dropna() if C.CANCELAMENTO in df else pd.Series(dtype="datetime64[ns]")
    todas = [s for s in (cr, fim, can) if len(s)]
    meses = pd.period_range(min(s.min() for s in todas).to_period("M"), max(s.max() for s in todas).to_period("M"), freq="M")
    out = pd.DataFrame({"mes": meses.astype(str)}, index=meses)
    for nome, s in (("criadas", cr), ("fechadas", fim), ("canceladas", can)):
        out[nome] = s.dt.to_period("M").value_counts().reindex(meses).fillna(0).astype(int).to_numpy()
    # backlog = vagas criadas até o fim do mês e ainda sem fechamento/cancelamento
    fins = pd.concat([fim, can]).sort_values().to_numpy()
    cr_ord = np.sort(cr.to_numpy())
    limite = np.array([p.end_time.to_datetime64() for p in meses])
    out["backlog_fim_mes"] = np.searchsorted(cr_ord, limite, side="right") - np.searchsorted(fins, limite, side="right")
    out["saldo"] = out["criadas"] - out["fechadas"] - out["canceladas"]
    if "dias_ate_fechar" in df:
        d = df.loc[df["situacao"] == "fechada"].assign(m=lambda x: x[C.FECHAMENTO].dt.to_period("M"))
        out["dias_fechar_mediana"] = d.groupby("m")["dias_ate_fechar"].median().reindex(meses).to_numpy()
    return out.reset_index(drop=True)


def curvas(df: pd.DataFrame, por: str | None = None, top: int = 6, min_n: int = 30) -> dict[str, pd.DataFrame]:
    """Curva de eventos por grupo ('geral' se `por` for None). Evento 1 = fechou, 2 = cancelou, 0 = aberta (censura)."""
    if "duracao" not in df:
        return {}
    d = df[df["evento"] >= 0]
    if por is None:
        return {"geral": estat.curva_eventos(d["duracao"], d["evento"])}
    if por not in d:
        return {}
    chave = d[por].astype("string").fillna("(vazio)")
    grupos = chave.value_counts()
    grupos = grupos[grupos >= min_n].head(top).index
    return {str(g): estat.curva_eventos(d.loc[chave == g, "duracao"], d.loc[chave == g, "evento"]) for g in grupos}


def tabela_curvas(cs: dict[str, pd.DataFrame], rotulo: str, tamanhos: dict | None = None) -> pd.DataFrame:
    linhas = []
    for g, c in cs.items():
        r = {rotulo: g}
        if tamanhos:
            r["vagas"] = tamanhos.get(g)
        for p in PONTOS:
            r[f"fechar_ate_{p}d"] = estat.valor_em(c, p, "cif_1")
            r[f"cancelar_ate_{p}d"] = estat.valor_em(c, p, "cif_2")
        r["mediana_dias_para_fechar"] = estat.tempo_mediano(c, "cif_1")
        linhas.append(r)
    return pd.DataFrame(linhas)


def coorte_trimestral(df: pd.DataFrame) -> pd.DataFrame | None:
    """Por trimestre de criação: chance de fechar/cancelar em N dias (corrige a censura das vagas ainda abertas)."""
    if "trimestre_criacao" not in df or "duracao" not in df:
        return None
    d = df[df["evento"] >= 0]
    linhas = []
    for tri, sub in d.groupby("trimestre_criacao"):
        if len(sub) < 20:
            continue
        c = estat.curva_eventos(sub["duracao"], sub["evento"])
        linhas.append({"trimestre": tri, "vagas": len(sub), **{f"fechar_ate_{p}d": estat.valor_em(c, p, "cif_1") for p in (30, 60, 90)},
                       "cancelar_ate_90d": estat.valor_em(c, 90, "cif_2"), "ainda_abertas": int((sub["situacao"] == "aberta").sum())})
    return pd.DataFrame(linhas) if linhas else None


def sazonalidade(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    out = {}
    if "ano_criacao" in df:
        p = df.pivot_table(index="ano_criacao", columns="mes_do_ano", values=C.CHAVE, aggfunc="count").fillna(0).astype(int)
        p.columns = [f"{int(c):02d}" for c in p.columns]
        out["criacao_ano_mes"] = p.reset_index()
        dias = ["seg", "ter", "qua", "qui", "sex", "sab", "dom"]
        s = df["dia_semana_criacao"].value_counts().reindex(range(7)).fillna(0).astype(int)
        out["criacao_dia_semana"] = pd.DataFrame({"dia": dias, "vagas": s.to_numpy(), "pct": (s / s.sum()).to_numpy()})
    return out


def idade_das_abertas(df: pd.DataFrame) -> pd.DataFrame | None:
    if "idade_aberta" not in df:
        return None
    ab = df[(df["situacao"] == "aberta") & df["idade_aberta"].notna()]
    if ab.empty:
        return None
    faixa = pd.cut(ab["idade_aberta"], [-1, 30, 60, 90, 180, 365, np.inf], labels=["0-30", "31-60", "61-90", "91-180", "181-365", "365+"])
    return pd.crosstab(ab["nivel_normalizado"], faixa).reindex(
        [n for n in C.NIVEL_ORDEM if n in ab["nivel_normalizado"].unique()]).rename_axis("nivel").reset_index()


def lacunas_de_tempo(df: pd.DataFrame) -> dict:
    """Alertas sobre o que a série temporal permite concluir."""
    a = {}
    if C.CRIACAO in df:
        a["pct_sem_data_criacao"] = float(df[C.CRIACAO].isna().mean())
    if "duracao" in df:
        a["pct_sem_duracao_valida"] = float((df["evento"] < 0).mean())
        a["pct_censuradas"] = float((df["evento"] == 0).mean())
    return a
