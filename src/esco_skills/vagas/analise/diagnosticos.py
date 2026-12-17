"""Diagnósticos de qualidade: completude por mês, deriva, outliers, consistência de datas e de faixa salarial."""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C

COLUNAS_COMPLETUDE = [c for c in C.COLUNAS_USADAS if c not in C.SNAPSHOT_COLS and c not in (
    "n_palavras_descricao", "idioma_descricao", "flag_cancelada", "flag_confidencial", "n_snapshots", "nivel_normalizado")] + ["situacao"]


def completude_geral(df: pd.DataFrame) -> pd.DataFrame:
    cols = [c for c in COLUNAS_COMPLETUDE if c in df]
    v = df[cols].astype(object).replace({"": None})
    return pd.DataFrame({"coluna": cols, "preenchido": [float(v[c].notna().mean()) for c in cols],
                         "distintos": [int(v[c].nunique()) for c in cols]}).sort_values("preenchido").reset_index(drop=True)


def completude_mensal(df: pd.DataFrame, min_vagas: int = 20) -> pd.DataFrame | None:
    """% preenchido por coluna × mês de criação (só meses com volume mínimo)."""
    if "mes_criacao" not in df:
        return None
    cols = [c for c in COLUNAS_COMPLETUDE if c in df and c not in (C.FECHAMENTO, C.CANCELAMENTO, "dt_status_atual", "dias_restantes_sla", "dias_em_aberto")]
    mes = df["mes_criacao"]
    vc = mes.value_counts()
    meses = sorted(vc[vc >= min_vagas].index.dropna())
    if len(meses) < 2:
        return None
    v = df[cols].astype(object).replace({"": None}).notna()
    out = v.groupby(mes).mean().reindex(meses).T
    out.index.name = "coluna"
    return out.reset_index()


def deriva(comp_mensal: pd.DataFrame | None, limite: float = 0.25) -> pd.DataFrame:
    """Colunas cuja completude muda muito entre o 1º e o último terço do período (provável mudança de processo/sistema)."""
    if comp_mensal is None or comp_mensal.shape[1] < 5:
        return pd.DataFrame()
    m = comp_mensal.set_index("coluna")
    k = max(1, m.shape[1] // 3)
    ini, fim = m.iloc[:, :k].mean(axis=1), m.iloc[:, -k:].mean(axis=1)
    out = pd.DataFrame({"inicio": ini, "fim": fim, "variacao_pp": (fim - ini) * 100})
    out = out[out["variacao_pp"].abs() >= limite * 100].sort_values("variacao_pp")
    return out.reset_index()


def consistencia(df: pd.DataFrame) -> pd.DataFrame:
    """Regras de coerência entre datas/status. Cada linha: regra, nº de vagas, % da base."""
    n = len(df)
    regras: list[tuple[str, pd.Series]] = []
    if C.CRIACAO in df:
        regras.append(("sem data de criação", df[C.CRIACAO].isna()))
        if C.FECHAMENTO in df:
            regras.append(("fechamento antes da criação", df[C.FECHAMENTO].notna() & (df[C.FECHAMENTO] < df[C.CRIACAO])))
        if C.CANCELAMENTO in df:
            regras.append(("cancelamento antes da criação", df[C.CANCELAMENTO].notna() & (df[C.CANCELAMENTO] < df[C.CRIACAO])))
        regras.append(("criação anterior a 2000", df[C.CRIACAO] < pd.Timestamp("2000-01-01")))
    if C.FECHAMENTO in df and C.CANCELAMENTO in df:
        regras.append(("fechamento E cancelamento preenchidos", df[C.FECHAMENTO].notna() & df[C.CANCELAMENTO].notna()))
    if "status_people" in df:
        s = df["status_people"].astype("string").str.lower()
        if C.FECHAMENTO in df:
            regras.append(("status 'fechada' sem data de fechamento", s.str.contains(r"fechad|conclu", na=False) & df[C.FECHAMENTO].isna()))
        if C.CANCELAMENTO in df:
            regras.append(("status 'cancelada' sem data de cancelamento", s.str.contains("cancel", na=False) & df[C.CANCELAMENTO].isna()))
    if "dias_em_aberto" in df:
        regras.append(("dias_em_aberto negativo", df["dias_em_aberto"] < 0))
        if "idade_aberta" in df:
            dif = (df["dias_em_aberto"] - df["idade_aberta"]).abs()
            regras.append(("dias_em_aberto difere >30 dias da idade calculada (vagas abertas)", (df["situacao"] == "aberta") & (dif > 30)))
    if "valor_minimo_contratacao" in df and "valor_maximo_contratacao" in df:
        regras.append(("faixa salarial com mínimo > máximo", (df["valor_minimo_contratacao"] > df["valor_maximo_contratacao"])))
        regras.append(("faixa salarial com valor zero ou negativo", (df["valor_minimo_contratacao"] <= 0) | (df["valor_maximo_contratacao"] <= 0)))
    if "duracao" in df:
        regras.append(("duração impossível (negativa ou nula)", df["evento"] < 0))
    linhas = [{"regra": r, "vagas": int(m.sum()), "pct": float(m.sum() / n)} for r, m in regras]
    return pd.DataFrame(linhas)


def _limites_iqr(s: pd.Series, k: float = 3.0) -> tuple[float, float]:
    q1, q3 = s.quantile(.25), s.quantile(.75)
    return q1 - k * (q3 - q1), q3 + k * (q3 - q1)


def outliers(df: pd.DataFrame) -> pd.DataFrame:
    """Valores extremos (cerca de 3×IQR) nas variáveis numéricas; salários na escala log."""
    linhas = []
    for c in ("dias_ate_fechar", "dias_ate_cancelar", "dias_em_aberto", "n_palavras_descricao", "valor_minimo_contratacao", "valor_maximo_contratacao"):
        if c not in df:
            continue
        s = df[c].dropna()
        s = s[s > 0] if c.startswith("valor") else s
        if len(s) < 50:
            continue
        x = np.log10(s) if c.startswith("valor") else s
        lo, hi = _limites_iqr(x)
        if c.startswith("valor"):
            lo, hi = 10 ** lo, 10 ** hi
        ext = s[(s < lo) | (s > hi)]
        linhas.append({"variavel": c, "n": len(s), "min": s.min(), "p01": s.quantile(.01), "mediana": s.median(), "p99": s.quantile(.99),
                       "max": s.max(), "limite_inferior": max(lo, 0.0), "limite_superior": hi, "extremos": int(len(ext)), "pct_extremos": len(ext) / len(s)})
    return pd.DataFrame(linhas)


def salario_por_nivel(df: pd.DataFrame, min_n: int) -> tuple[pd.DataFrame | None, pd.DataFrame]:
    """Faixa salarial mediana por nível e inversões (nível superior com faixa mediana menor que um nível inferior)."""
    if "valor_maximo_contratacao" not in df:
        return None, pd.DataFrame()
    d = df[(df["valor_maximo_contratacao"] > 0) & df["nivel_normalizado"].isin(C.NIVEL_ORDEM[:-2])]
    linhas = []
    for nivel, sub in d.groupby("nivel_normalizado"):
        if len(sub) < min_n:
            continue
        linhas.append({"nivel": nivel, "vagas": len(sub), "ordem": C.NIVEL_ORDEM.index(nivel),
                       "minimo_mediana": sub["valor_minimo_contratacao"].median() if "valor_minimo_contratacao" in sub else np.nan,
                       "maximo_p25": sub["valor_maximo_contratacao"].quantile(.25), "maximo_mediana": sub["valor_maximo_contratacao"].median(),
                       "maximo_p75": sub["valor_maximo_contratacao"].quantile(.75)})
    tab = pd.DataFrame(linhas).sort_values("ordem").reset_index(drop=True) if linhas else None
    inv = []
    if tab is not None and len(tab) > 1:
        # 'especialista' e 'lider' correm em carreira paralela: só compara a escada estagiário→senior e gestão
        escada = [n for n in ("estagiario", "trainee", "junior", "pleno", "senior", "gerente", "superintendente", "diretor") if n in set(tab["nivel"])]
        t = tab.set_index("nivel")
        for a, b in zip(escada, escada[1:]):
            if t.loc[b, "maximo_mediana"] < t.loc[a, "maximo_mediana"]:
                inv.append({"nivel_inferior": a, "nivel_superior": b, "mediana_inferior": t.loc[a, "maximo_mediana"],
                            "mediana_superior": t.loc[b, "maximo_mediana"], "observacao": "faixa do nível superior é MENOR: revisar nível ou valor"})
    return tab, pd.DataFrame(inv)
