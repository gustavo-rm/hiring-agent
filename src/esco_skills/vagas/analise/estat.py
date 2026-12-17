"""Núcleo estatístico só com numpy/pandas (sem scipy): roda em qualquer computador.

Cramér's V (com correção de viés), qui-quadrado, eta², Kruskal-Wallis, intervalo de Wilson,
informação mútua normalizada, Kaplan-Meier / incidência acumulada com riscos competitivos e
log-odds com prior informativo (termos distintivos).
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd


# ----------------------------------------------------------------------------- qui-quadrado
def _gamma_inc_upper(a: float, x: float) -> float:
    """Q(a, x): gama incompleta regularizada superior (série + fração contínua)."""
    if x <= 0:
        return 1.0
    lg = math.lgamma(a)
    if x < a + 1:  # série da gama inferior
        termo = soma = 1.0 / a
        n = a
        for _ in range(2000):
            n += 1
            termo *= x / n
            soma += termo
            if abs(termo) < abs(soma) * 1e-15:
                break
        return max(0.0, 1.0 - soma * math.exp(-x + a * math.log(x) - lg))
    b = x + 1.0 - a
    c, d = 1e300, 1.0 / b
    h = d
    for i in range(1, 2000):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        d = d if abs(d) > 1e-300 else 1e-300
        c = b + an / c
        c = c if abs(c) > 1e-300 else 1e-300
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-15:
            break
    return min(1.0, math.exp(-x + a * math.log(x) - lg) * h)


def chi2_sf(x: float, graus: int) -> float:
    """P(X >= x) para X ~ qui-quadrado com `graus` graus de liberdade."""
    if graus <= 0 or not np.isfinite(x):
        return float("nan")
    return _gamma_inc_upper(graus / 2.0, x / 2.0)


def cramers_v(tab: pd.DataFrame, corrigir: bool = True) -> dict:
    """Associação entre duas categóricas a partir da tabela de contingência.

    Devolve {v, chi2, p, gl, n, linhas, colunas}. V=0 sem associação, 1 = uma variável determina a outra.
    """
    t = tab.loc[tab.sum(axis=1) > 0, tab.sum(axis=0) > 0].to_numpy(dtype=float)
    r, k = t.shape
    n = t.sum()
    vazio = {"v": float("nan"), "chi2": float("nan"), "p": float("nan"), "gl": 0, "n": int(n), "linhas": r, "colunas": k}
    if r < 2 or k < 2 or n < 2:
        return vazio
    esperado = t.sum(axis=1, keepdims=True) * t.sum(axis=0, keepdims=True) / n
    chi2 = float(((t - esperado) ** 2 / esperado).sum())
    gl = (r - 1) * (k - 1)
    phi2 = chi2 / n
    if corrigir:  # Bergsma (2013)
        phi2 = max(0.0, phi2 - gl / (n - 1))
        r_c, k_c = r - (r - 1) ** 2 / (n - 1), k - (k - 1) ** 2 / (n - 1)
        den = min(k_c - 1, r_c - 1)
    else:
        den = min(k - 1, r - 1)
    v = math.sqrt(phi2 / den) if den > 0 else float("nan")
    return {"v": min(v, 1.0), "chi2": chi2, "p": chi2_sf(chi2, gl), "gl": gl, "n": int(n), "linhas": r, "colunas": k}


def info_mutua_normalizada(tab: pd.DataFrame) -> float:
    """I(X;Y) / sqrt(H(X) H(Y)) em [0, 1]."""
    t = tab.to_numpy(dtype=float)
    n = t.sum()
    if n == 0:
        return float("nan")
    p = t / n
    px, py = p.sum(axis=1, keepdims=True), p.sum(axis=0, keepdims=True)
    nz = p > 0
    mi = float((p[nz] * np.log(p[nz] / (px @ py)[nz])).sum())
    hx = float(-(px[px > 0] * np.log(px[px > 0])).sum())
    hy = float(-(py[py > 0] * np.log(py[py > 0])).sum())
    return mi / math.sqrt(hx * hy) if hx > 0 and hy > 0 else float("nan")


# ----------------------------------------------------------------------------- numérico x categórica
def eta_quadrado(valores: pd.Series, grupos: pd.Series) -> float:
    """Razão de correlação: fração da variância de `valores` explicada pelos `grupos` (0 a 1)."""
    d = pd.DataFrame({"v": valores, "g": grupos}).dropna()
    if len(d) < 3 or d["g"].nunique() < 2:
        return float("nan")
    media = d["v"].mean()
    sst = float(((d["v"] - media) ** 2).sum())
    if sst == 0:
        return float("nan")
    g = d.groupby("g")["v"].agg(["count", "mean"])
    ssb = float((g["count"] * (g["mean"] - media) ** 2).sum())
    return ssb / sst


def kruskal(valores: pd.Series, grupos: pd.Series) -> tuple[float, float]:
    """Kruskal-Wallis (com correção de empates). Devolve (H, p)."""
    d = pd.DataFrame({"v": valores, "g": grupos}).dropna()
    k = d["g"].nunique()
    n = len(d)
    if k < 2 or n < 3:
        return float("nan"), float("nan")
    d["r"] = d["v"].rank(method="average")
    g = d.groupby("g")["r"].agg(["sum", "count"])
    h = 12.0 / (n * (n + 1)) * float((g["sum"] ** 2 / g["count"]).sum()) - 3 * (n + 1)
    empates = d["v"].value_counts().to_numpy(dtype=float)
    c = 1.0 - float((empates ** 3 - empates).sum()) / (n ** 3 - n)
    if c <= 0:
        return float("nan"), float("nan")
    h /= c
    return h, chi2_sf(h, k - 1)


# ----------------------------------------------------------------------------- proporções
def wilson(k, n, z: float = 1.96):
    """Intervalo de Wilson para proporção; aceita escalares ou arrays."""
    k, n = np.asarray(k, dtype=float), np.asarray(n, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        p = k / n
        den = 1 + z ** 2 / n
        centro = (p + z ** 2 / (2 * n)) / den
        meia = z * np.sqrt(p * (1 - p) / n + z ** 2 / (4 * n ** 2)) / den
    return np.clip(centro - meia, 0, 1), np.clip(centro + meia, 0, 1)


def gini(x) -> float:
    v = np.sort(np.asarray(x, dtype=float))
    v = v[v >= 0]
    if len(v) == 0 or v.sum() == 0:
        return float("nan")
    n = len(v)
    return float((2 * np.arange(1, n + 1) - n - 1).dot(v) / (n * v.sum()))


# ----------------------------------------------------------------------------- sobrevivência
def curva_eventos(duracao, evento, causas: tuple = (1, 2)) -> pd.DataFrame:
    """Kaplan-Meier geral + incidência acumulada por causa (Aalen-Johansen, riscos competitivos).

    `evento`: 0 = censurado (ainda aberta), 1..k = causa. Devolve DataFrame com
    [tempo, em_risco, S, cif_<causa>...]; S = P(ainda não ocorreu nenhum evento).
    """
    d = np.asarray(duracao, dtype=float)
    e = np.asarray(evento, dtype=int)
    ok = np.isfinite(d) & (d >= 0)
    d, e = d[ok], e[ok]
    if len(d) == 0:
        return pd.DataFrame(columns=["tempo", "em_risco", "S"] + [f"cif_{c}" for c in causas])
    ordem = np.argsort(d, kind="stable")
    d, e = d[ordem], e[ordem]
    tempos = np.unique(d[e > 0])
    n_total = len(d)
    s_ant, cif = 1.0, {c: 0.0 for c in causas}
    linhas = [{"tempo": 0.0, "em_risco": n_total, "S": 1.0, **{f"cif_{c}": 0.0 for c in causas}}]
    ini = np.searchsorted(d, tempos, side="left")   # nº de duração < t  => em risco = n - ini
    fim = np.searchsorted(d, tempos, side="right")
    for t, a, b in zip(tempos, ini, fim):
        risco = n_total - a
        ev = e[a:b]
        d_tot = int((ev > 0).sum())
        for c in causas:
            cif[c] += s_ant * int((ev == c).sum()) / risco
        s_ant *= 1.0 - d_tot / risco
        linhas.append({"tempo": float(t), "em_risco": int(risco), "S": s_ant, **{f"cif_{c}": cif[c] for c in causas}})
    return pd.DataFrame(linhas)


def valor_em(curva: pd.DataFrame, t: float, coluna: str) -> float:
    """Valor da curva em escada no tempo t."""
    if curva.empty:
        return float("nan")
    i = np.searchsorted(curva["tempo"].to_numpy(), t, side="right") - 1
    return float(curva[coluna].iloc[max(i, 0)])


def tempo_mediano(curva: pd.DataFrame, coluna_cif: str) -> float:
    """Primeiro tempo em que a incidência acumulada atinge 50% (NaN se nunca atinge)."""
    x = curva[curva[coluna_cif] >= 0.5]
    return float(x["tempo"].iloc[0]) if len(x) else float("nan")


# ----------------------------------------------------------------------------- termos distintivos
def log_odds_z(y_g: np.ndarray, y_total: np.ndarray, n_g: float, n_total: float, alpha0: float = 200.0) -> np.ndarray:
    """z do log-odds com prior de Dirichlet informativo (Monroe et al. 2008): termos típicos do grupo vs resto."""
    y_g = np.asarray(y_g, dtype=float)
    y_r = np.asarray(y_total, dtype=float) - y_g
    n_r = n_total - n_g
    a = alpha0 * (np.asarray(y_total, dtype=float) + 1) / (n_total + len(y_g))   # prior ∝ frequência geral
    # contagens são "documentos que contêm o termo": usa-se o total de documentos como base
    lg = np.log((y_g + a) / (n_g + alpha0 - y_g - a).clip(min=1e-9))
    lr = np.log((y_r + a) / (n_r + alpha0 - y_r - a).clip(min=1e-9))
    var = 1.0 / (y_g + a) + 1.0 / (y_r + a)
    return (lg - lr) / np.sqrt(var)
