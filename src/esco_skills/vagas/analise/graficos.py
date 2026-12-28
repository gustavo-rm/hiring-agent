"""Gráficos (matplotlib, backend Agg). Fundo branco, uma escala por gráfico, rótulos diretos, sem eixo duplo."""
from __future__ import annotations

import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from . import config as C  # noqa: E402

from esco_skills.relatorios.estilo import (AZUL, AQUA, AZUL_ESC, CINZA, DIV, GRADE, LARANJA, SEQ, SERIES, TEXTO,  # noqa: E402,F401
                                           TEXTO2, grade as _grade, salvar as _salvar_png)


def _curto(s, n=42) -> str:
    s = str(s)
    return s if len(s) <= n else s[: n - 1] + "…"


def _fig(w=9.5, h=5.2, titulo="", sub=""):
    fig, ax = plt.subplots(figsize=(w, h))
    fig.subplots_adjust(top=1 - (0.17 if sub else 0.1) * 5.2 / h, left=.1, right=.96, bottom=.12)
    _titulo(fig, titulo, sub, h)
    return fig, ax


def _titulo(fig, titulo, sub, h):
    fig.text(0.02, 1 - 0.28 / h, titulo, fontsize=13.5, fontweight="bold", color=TEXTO, va="top", ha="left")
    if sub:
        fig.text(0.02, 1 - 0.62 / h, sub, fontsize=9.5, color=TEXTO2, va="top", ha="left")


def _salvar(fig, pasta: Path, nome: str) -> str:
    _salvar_png(fig, pasta, nome, dpi=130)
    return nome


def _pct(x, _=None):
    return f"{x * 100:.0f}%"


def _ordem_nivel(vals):
    return sorted(vals, key=lambda n: C.NIVEL_ORDEM.index(n) if n in C.NIVEL_ORDEM else 99)


def _boxes(ax, grupos: list[tuple[str, pd.Series]], horizontal=True, cor=AZUL, log=False):
    """Boxplot manual (p5-p95 hastes, p25-p75 caixa, mediana). Evita diferenças de API entre versões do matplotlib."""
    for i, (nome, s) in enumerate(grupos):
        s = s.dropna()
        if len(s) < 3:
            continue
        p5, q1, med, q3, p95 = s.quantile([.05, .25, .5, .75, .95])
        if horizontal:
            ax.hlines(i, p5, p95, color=CINZA, lw=1.4, zorder=1)
            ax.barh(i, q3 - q1, left=q1, height=.52, color=cor, alpha=.9, zorder=2)
            ax.vlines(med, i - .26, i + .26, color="white", lw=2.2, zorder=3)
            ax.text(p95, i, f"  {med:,.0f}".replace(",", "."), va="center", fontsize=8.5, color=TEXTO2)
        else:
            ax.vlines(i, p5, p95, color=CINZA, lw=1.4, zorder=1)
            ax.bar(i, q3 - q1, bottom=q1, width=.52, color=cor, alpha=.9, zorder=2)
            ax.hlines(med, i - .26, i + .26, color="white", lw=2.2, zorder=3)
    n = len(grupos)
    if horizontal:
        ax.set_yticks(range(n))
        ax.set_yticklabels([f"{_curto(g)}  (n={len(s.dropna()):,})".replace(",", ".") for g, s in grupos])
        ax.invert_yaxis()
        if log:
            from matplotlib.ticker import FuncFormatter
            ax.set_xscale("log")
            from matplotlib.ticker import LogLocator, NullFormatter
            ax.xaxis.set_major_locator(LogLocator(base=10, subs=(1.0, 2.0, 5.0)))
            ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x:,.0f}".replace(",", ".")))
            ax.xaxis.set_minor_formatter(NullFormatter())
        ax.figure.subplots_adjust(left=.26)
    else:
        ax.set_xticks(range(n))
        ax.set_xticklabels([_curto(g, 14) for g, _ in grupos])


# ------------------------------------------------------------------------------------------------ gráficos
def g_situacao(df, pasta):
    c = df["situacao"].value_counts().reindex(["fechada", "cancelada", "aberta"]).fillna(0)
    fig, ax = _fig(7.5, 3.3, "Situação das vagas na data de corte", f"{len(df):,} vagas (1 linha por vaga)".replace(",", "."))
    cores = [AZUL, LARANJA, CINZA]
    ax.barh(range(3), c.to_numpy(), color=cores, height=.55)
    ax.set_yticks(range(3)); ax.set_yticklabels(c.index); ax.invert_yaxis()
    for i, v in enumerate(c.to_numpy()):
        ax.text(v, i, f"  {int(v):,}  ({v / len(df):.1%})".replace(",", "."), va="center", color=TEXTO)
    ax.set_xlim(0, c.max() * 1.25); ax.set_xticks([]); ax.spines["bottom"].set_visible(False)
    return _salvar(fig, pasta, "01_situacao.png")


def g_fluxo(fluxo, pasta):
    f = fluxo.copy()
    if len(f) > 1:
        f = f.iloc[:-1]       # último mês costuma estar incompleto
    x = np.arange(len(f))
    fig, ax = _fig(10, 4.9, "Vagas criadas e encerradas por mês", "o último mês (parcial) fica de fora; encerradas = fechadas + canceladas")
    ax.plot(x, f["criadas"], color=AZUL, lw=2, label="criadas")
    ax.plot(x, f["fechadas"] + f["canceladas"], color=LARANJA, lw=2, label="encerradas")
    ax.plot(x, f["canceladas"], color=CINZA, lw=1.6, label="canceladas")
    _rot_x(ax, f["mes"].tolist())
    _grade(ax); ax.legend(frameon=False, loc="upper left", ncol=3)
    return _salvar(fig, pasta, "02_fluxo_mensal.png")


def _rot_x(ax, meses: list[str], max_rot=12):
    passo = max(1, len(meses) // max_rot)
    ax.set_xticks(range(0, len(meses), passo))
    ax.set_xticklabels([meses[i] for i in range(0, len(meses), passo)], rotation=45, ha="right", fontsize=8.5)


def g_backlog(fluxo, pasta):
    f = fluxo.iloc[:-1] if len(fluxo) > 1 else fluxo
    x = np.arange(len(f))
    fig, ax = _fig(10, 4.4, "Vagas em aberto no fim de cada mês (estoque)", "criadas até o mês e ainda sem fechamento nem cancelamento")
    ax.fill_between(x, f["backlog_fim_mes"], color=AZUL, alpha=.18)
    ax.plot(x, f["backlog_fim_mes"], color=AZUL, lw=2)
    ax.text(x[-1], f["backlog_fim_mes"].iloc[-1], f"  {int(f['backlog_fim_mes'].iloc[-1]):,}".replace(",", "."), va="center")
    _rot_x(ax, f["mes"].tolist()); _grade(ax); ax.set_ylim(bottom=0)
    return _salvar(fig, pasta, "03_backlog.png")


def g_cif_geral(curva, pasta):
    c = curva[curva["tempo"] <= 365]
    fig, ax = _fig(9, 4.8, "Probabilidade acumulada de a vaga fechar ou ser cancelada", "método Aalen-Johansen: considera as vagas ainda abertas (censura) e que cancelar impede fechar")
    ax.step(c["tempo"], c["cif_1"], where="post", color=AZUL, lw=2.2)
    ax.step(c["tempo"], c["cif_2"], where="post", color=LARANJA, lw=2.2)
    ax.text(c["tempo"].iloc[-1], c["cif_1"].iloc[-1], "  fechada", color=TEXTO, va="center")
    ax.text(c["tempo"].iloc[-1], c["cif_2"].iloc[-1], "  cancelada", color=TEXTO, va="center")
    for d in (30, 60, 90, 180):
        ax.axvline(d, color=GRADE, lw=1, zorder=0)
    ax.set_xlabel("dias desde a criação"); ax.yaxis.set_major_formatter(_pct); ax.set_xlim(0, 365 * 1.15); ax.set_ylim(0, 1)
    _grade(ax)
    return _salvar(fig, pasta, "04_cif_geral.png")


def _quatro(chaves: list[str], ordem_pref: list[str]) -> list[str]:
    pref = [k for k in ordem_pref if k in chaves]
    resto = [k for k in chaves if k not in pref]
    return (pref + resto)[:4]


def g_cif_por(cs: dict, rotulo: str, nome_arq: str, pasta, pref=()):
    ks = _quatro(list(cs), list(pref))
    if len(ks) < 2:
        return None
    fig, ax = _fig(9.5, 4.9, f"Probabilidade de fechar ao longo do tempo, por {rotulo}", "incidência acumulada de fechamento (cancelamento tratado como risco concorrente)")
    for k, cor in zip(ks, SERIES):
        c = cs[k][cs[k]["tempo"] <= 300]
        ax.step(c["tempo"], c["cif_1"], where="post", color=cor, lw=2.2, label=_curto(k, 24))
    ax.set_xlim(0, 305); ax.set_ylim(0, 1); ax.yaxis.set_major_formatter(_pct); ax.set_xlabel("dias desde a criação")
    _grade(ax); ax.legend(frameon=False, loc="upper left")
    return _salvar(fig, pasta, nome_arq)


def g_box_dias(df, pasta):
    d = df[df["dias_ate_fechar"].notna()]
    ns = d["nivel_normalizado"].value_counts()
    grupos = [(n, d.loc[d["nivel_normalizado"] == n, "dias_ate_fechar"]) for n in _ordem_nivel(ns[ns >= 20].index)]
    if len(grupos) < 2:
        return None
    fig, ax = _fig(9.5, 0.45 * len(grupos) + 2.1, "Dias até fechar, por nível", "caixa = 25%-75%, traço branco = mediana (valor ao lado), haste = 5%-95%; só vagas fechadas")
    _boxes(ax, grupos); _grade(ax, "x"); ax.set_xlabel("dias")
    return _salvar(fig, pasta, "07_dias_por_nivel.png")


def g_taxa_segmento(kpi: pd.DataFrame, col: str, base: float, nome_arq: str, pasta, top=12):
    k = kpi[kpi["pct_cancelada_entre_encerradas"].notna()].copy()
    k["enc"] = k["fechadas"] + k["canceladas"]
    k = k[k["enc"] >= 30].sort_values("pct_cancelada_entre_encerradas", ascending=False).head(top)
    if len(k) < 2:
        return None
    k = k.iloc[::-1]
    fig, ax = _fig(9.5, 0.42 * len(k) + 2.2, f"Taxa de cancelamento por {col.replace('_', ' ')}", "% de vagas canceladas entre as encerradas; traço = IC 95% (Wilson); linha tracejada = taxa geral")
    y = np.arange(len(k))
    x = k["pct_cancelada_entre_encerradas"].to_numpy()
    ax.hlines(y, k["ic95_cancel_baixo"], k["ic95_cancel_alto"], color=CINZA, lw=2)
    ax.scatter(x, y, color=np.where(x > base, LARANJA, AZUL), s=55, zorder=3)
    ax.axvline(base, color=TEXTO2, ls="--", lw=1)
    ax.set_yticks(y); ax.set_yticklabels([f"{_curto(v)}  (n={int(n):,})".replace(",", ".") for v, n in zip(k[col], k["enc"])])
    for xi, yi in zip(x, y):
        ax.text(xi, yi - .32, f"{xi:.0%}", ha="center", fontsize=8.5, color=TEXTO)
    ax.xaxis.set_major_formatter(_pct); _grade(ax, "x"); ax.set_xlim(left=0)
    fig.subplots_adjust(left=.34)
    return _salvar(fig, pasta, nome_arq)


def g_matriz(m: pd.DataFrame, nome_arq: str, pasta, titulo, sub, diverging=False, vmax=1.0, anot=True, rotulos_curtos=True):
    n = len(m)
    lado = max(6.5, 0.32 * n + 4.2)
    fig, ax = _fig(lado + 3, lado, titulo, sub)
    fig.subplots_adjust(left=.27, right=.93, bottom=.2 * 9 / lado, top=1 - 1.2 / lado)
    im = ax.imshow(m.to_numpy(dtype=float), cmap=DIV if diverging else SEQ, vmin=-vmax if diverging else 0, vmax=vmax)
    lab = [_curto(str(c).replace("descricao_", "").replace("_", " "), 30) for c in m.columns]
    ax.set_xticks(range(n)); ax.set_xticklabels(lab, rotation=60, ha="right", fontsize=8.5)
    ax.set_yticks(range(len(m.index))); ax.set_yticklabels([_curto(str(c).replace("descricao_", "").replace("_", " "), 30) for c in m.index], fontsize=8.5)
    ax.spines[:].set_visible(False); ax.tick_params(length=0)
    if anot and n <= 22:
        for i in range(len(m.index)):
            for j in range(n):
                v = m.to_numpy(dtype=float)[i, j]
                if v == v:
                    ax.text(j, i, f"{v:.2f}".replace("0.", ".") if abs(v) < 1 else "1", ha="center", va="center", fontsize=7.5,
                            color="white" if abs(v) > .6 * vmax else TEXTO)
    fig.colorbar(im, ax=ax, fraction=.035, pad=.02)
    return _salvar(fig, pasta, nome_arq)


def g_desfecho_rank(ranks: dict, pastas, pasta):
    itens = [(k, r.head(6)) for k, r in ranks.items() if r is not None and len(r)]
    if not itens:
        return None
    n = len(itens)
    nc = 2 if n > 1 else 1
    nl = (n + nc - 1) // nc
    h = 1.9 * nl + 1.5
    fig, axs = plt.subplots(nl, nc, figsize=(5.6 * nc + 2, h), squeeze=False)
    fig.subplots_adjust(top=1 - 1.1 / h, bottom=.04, left=.2, right=.97, wspace=.75, hspace=.55)
    _titulo(fig, "Quais variáveis mais se associam a cada desfecho (Cramér's V)", "0 = nenhuma relação; 0,1 fraca; 0,3 moderada; 0,5 forte", h)
    for ax in axs.flat[n:]:
        ax.axis("off")
    for ax, (nome, r) in zip(axs.flat, itens):
        r = r.iloc[::-1]
        ax.barh(range(len(r)), r["cramer_v"], color=AZUL, height=.6)
        ax.set_yticks(range(len(r))); ax.set_yticklabels([_curto(c.replace("descricao_", "").replace("_", " "), 26) for c in r["coluna"]], fontsize=8.5)
        for i, v in enumerate(r["cramer_v"]):
            ax.text(v, i, f" {v:.2f}", va="center", fontsize=8.5)
        ax.set_title(nome.replace("_", " "), fontsize=10.5, color=TEXTO, loc="left")
        ax.set_xlim(0, max(.2, float(r["cramer_v"].max()) * 1.25)); ax.set_xticks([])
        ax.spines["bottom"].set_visible(False)
    return _salvar(fig, pasta, "10_associacao_desfechos.png")


def selecionar_lift(cat: pd.DataFrame, base: float, top: int = 10) -> pd.DataFrame:
    """Categorias que aparecem no gráfico de lift."""
    sig = cat[cat["significativo"]].copy()
    if sig.empty:
        return sig
    sig["efeito"] = (sig["taxa"] - base).abs() * np.sqrt(sig["n"])
    sig = sig.sort_values("efeito", ascending=False).head(top * 2)
    alt = sig[sig["taxa"] > base].head(top // 2 + 1)
    bai = sig[sig["taxa"] < base].head(top // 2 + 1)
    return pd.concat([alt, bai]).sort_values("taxa").reset_index(drop=True)


def g_lift(cat: pd.DataFrame, nome: str, base: float, nome_arq: str, pasta, top=10):
    if cat is None or cat.empty:
        return None
    s = selecionar_lift(cat, base, top)
    if s.empty:
        return None
    fig, ax = _fig(10.5, 0.43 * len(s) + 2.3, f"Categorias que mais mudam a taxa de '{nome.replace('_', ' ')}'", "só diferenças estatisticamente significativas (IC 95% de Wilson fora da taxa geral); linha tracejada = taxa geral")
    y = np.arange(len(s))
    ax.hlines(y, s["ic95_baixo"], s["ic95_alto"], color=CINZA, lw=2)
    ax.scatter(s["taxa"], y, color=np.where(s["taxa"] > base, LARANJA, AZUL), s=55, zorder=3)
    ax.axvline(base, color=TEXTO2, ls="--", lw=1)
    ax.set_yticks(y)
    ax.set_yticklabels([_curto(f"{c.replace('descricao_', '').replace('_', ' ')}: {v}", 52) + f"  (n={n:,})".replace(",", ".") for c, v, n in zip(s["coluna"], s["categoria"], s["n"])], fontsize=8.5)
    for xi, yi, l in zip(s["taxa"], y, s["lift"]):
        ax.text(xi, yi - .3, f"{xi:.0%} (×{l:.1f})", ha="center", fontsize=8, color=TEXTO)
    ax.xaxis.set_major_formatter(_pct); _grade(ax, "x"); ax.set_xlim(left=0)
    fig.subplots_adjust(left=.42)
    return _salvar(fig, pasta, nome_arq)


def g_regras(regras: pd.DataFrame, nome: str, nome_arq: str, pasta, top=10):
    if regras is None or regras.empty:
        return None
    r = regras[regras["direcao"] == "aumenta"].head(top).sort_values("taxa")
    if r.empty:
        return None
    fig, ax = _fig(11, 0.5 * len(r) + 2.3, f"Combinações que mais elevam '{nome.replace('_', ' ')}'", "taxa observada na combinação (rótulo: vagas); linha tracejada = taxa geral")
    base = float(r["taxa_base"].iloc[0])
    ax.barh(range(len(r)), r["taxa"], color=[AZUL_ESC if i > 1 else AZUL for i in r["itens"]], height=.6)
    ax.set_yticks(range(len(r)))
    ax.set_yticklabels(["\n".join(textwrap.wrap(a.replace("descricao_", "").replace("_", " "), 58)) for a in r["antecedente"]], fontsize=8)
    for i, (t, n) in enumerate(zip(r["taxa"], r["n"])):
        ax.text(t, i, f"  {t:.0%}  ({int(n):,} vagas)".replace(",", "."), va="center", fontsize=8.5)
    ax.axvline(base, color=TEXTO2, ls="--", lw=1); ax.set_xlim(0, min(1.15, float(r["taxa"].max()) * 1.35)); ax.set_xticks([])
    ax.spines["bottom"].set_visible(False); fig.subplots_adjust(left=.46)
    return _salvar(fig, pasta, nome_arq)


def g_salario(df, pasta):
    d = df[(df["valor_maximo_contratacao"] > 0) & df["nivel_normalizado"].isin(C.NIVEL_ORDEM[:-2])]
    ns = d["nivel_normalizado"].value_counts()
    grupos = [(n, d.loc[d["nivel_normalizado"] == n, "valor_maximo_contratacao"]) for n in _ordem_nivel(ns[ns >= 20].index)]
    if len(grupos) < 2:
        return None
    fig, ax = _fig(9.5, 0.45 * len(grupos) + 2.1, "Valor máximo da faixa de contratação, por nível", "escala logarítmica; caixa = 25%-75%, traço branco = mediana, haste = 5%-95%")
    _boxes(ax, grupos, log=True, cor=AQUA); _grade(ax, "x"); ax.set_xlabel("valor (escala log)")
    return _salvar(fig, pasta, "13_salario_por_nivel.png")


def g_pareto(tab: pd.DataFrame, rotulo: str, nome_arq: str, pasta):
    if tab is None or tab.empty:
        return None
    t = tab.head(100)
    fig, ax = _fig(9, 4.6, f"Concentração das vagas em {rotulo}", "% acumulado de vagas conforme se somam os valores mais frequentes (posição 1 = o mais comum)")
    ax.plot(t["posicao"], t["pct_acumulado"], color=AZUL, lw=2.2)
    for lim in (.5, .8):
        i = int((tab["pct_acumulado"] < lim).sum())
        if i < len(tab):
            ax.scatter([i + 1], [lim], color=LARANJA, zorder=3)
            ax.text(i + 1.8, lim - .045, f"{i + 1} valores = {lim:.0%}", fontsize=9)
    ax.yaxis.set_major_formatter(_pct); ax.set_ylim(0, 1.02); ax.set_xlabel("nº de valores distintos (do mais ao menos frequente)"); _grade(ax)
    return _salvar(fig, pasta, nome_arq)


def g_prevalencia(prev: pd.DataFrame, pasta, top=26, rotulo="nível", nome_arq="14_prevalencia_skills.png", por_variacao=False):
    if prev is None or prev.empty:
        return None
    cols = [c for c in prev.columns if c not in ("categoria", "termo", "geral", "vagas_geral")]
    if not cols:
        return None
    if por_variacao and len(cols) > 1:   # termos que mais diferenciam os grupos
        prev = prev.assign(_v=prev[cols].max(axis=1) - prev[cols].min(axis=1)).sort_values("_v", ascending=False)
    t = prev.head(top).set_index("termo")[cols + ["geral"]]
    m = t.to_numpy(dtype=float)
    fig, ax = _fig(max(8, 1.0 * len(cols) + 5), 0.33 * len(t) + 2.4, f"Skills e requisitos citados nas descrições, por {rotulo}", "% das vagas com descrição útil que citam o termo (léxico em lexico.py)" + ("; termos ordenados pela diferença entre grupos" if por_variacao else ""))
    fig.subplots_adjust(left=.25, right=.95, bottom=.08)
    im = ax.imshow(m, cmap=SEQ, vmin=0, vmax=max(.2, float(np.nanmax(m))), aspect="auto")
    ax.set_xticks(range(len(t.columns))); ax.set_xticklabels([_curto(c, 14) for c in t.columns], rotation=30, ha="right")
    ax.set_yticks(range(len(t))); ax.set_yticklabels(t.index, fontsize=8.5)
    for i in range(m.shape[0]):
        for j in range(m.shape[1]):
            ax.text(j, i, f"{m[i, j]:.0%}", ha="center", va="center", fontsize=7.5, color="white" if m[i, j] > .5 * np.nanmax(m) else TEXTO)
    ax.spines[:].set_visible(False); ax.tick_params(length=0)
    return _salvar(fig, pasta, nome_arq)


def g_coocorrencia(co: pd.DataFrame, pasta, top=14):
    if co is None or co.empty:
        return None
    c = co[co["lift"] > 1.2].head(top).iloc[::-1]
    if c.empty:
        return None
    fig, ax = _fig(9.5, 0.4 * len(c) + 2.2, "Pares de skills que aparecem juntos além do acaso", "NPMI: 0 = independentes, 1 = sempre juntos (rótulo: vagas com os dois)")
    ax.barh(range(len(c)), c["npmi"], color=AQUA, height=.6)
    ax.set_yticks(range(len(c))); ax.set_yticklabels([f"{a} + {b}" for a, b in zip(c["termo_a"], c["termo_b"])], fontsize=9)
    for i, (v, n) in enumerate(zip(c["npmi"], c["vagas_juntas"])):
        ax.text(v, i, f"  {v:.2f}  ({int(n):,})".replace(",", "."), va="center", fontsize=8.5)
    ax.set_xlim(0, float(c["npmi"].max()) * 1.3); ax.set_xticks([]); ax.spines["bottom"].set_visible(False); fig.subplots_adjust(left=.28)
    return _salvar(fig, pasta, "15_coocorrencia_skills.png")


def g_anos(anos: pd.DataFrame, pasta):
    if anos is None or anos.empty or anos["anos_mediana"].notna().sum() < 2:
        return None
    a = anos[anos["anos_mediana"].notna()]
    fig, ax = _fig(9, 0.45 * len(a) + 2.1, "Anos de experiência pedidos na descrição, por nível", "ponto = mediana; traço = 25%-75%; entre parênteses, % das vagas que citam anos")
    y = np.arange(len(a))
    ax.hlines(y, a["anos_p25"], a["anos_p75"], color=CINZA, lw=5)
    ax.scatter(a["anos_mediana"], y, color=AZUL, s=60, zorder=3)
    ax.set_yticks(y); ax.set_yticklabels([f"{n}  ({p:.0%})" for n, p in zip(a["nivel"], a["pct_cita_anos"])]); ax.invert_yaxis()
    for m, yi in zip(a["anos_mediana"], y):
        ax.text(m, yi - .28, f"{m:.0f}", ha="center", fontsize=8.5)
    _grade(ax, "x"); ax.set_xlabel("anos"); ax.set_xlim(left=0); fig.subplots_adjust(left=.2)
    return _salvar(fig, pasta, "16_anos_experiencia.png")


def g_completude(comp: pd.DataFrame, pasta):
    if comp is None or comp.empty:
        return None
    m = comp.set_index("coluna")
    m = m.loc[m.mean(axis=1).sort_values().index].head(30)
    meses = list(m.columns)
    fig, ax = _fig(11, 0.28 * len(m) + 2.4, "Preenchimento de cada coluna ao longo do tempo", "% de vagas com a coluna preenchida, por mês de criação (colunas menos completas no topo)")
    fig.subplots_adjust(left=.27, right=.9, bottom=.14)
    im = ax.imshow(m.to_numpy(dtype=float), cmap=SEQ, vmin=0, vmax=1, aspect="auto")
    ax.set_yticks(range(len(m))); ax.set_yticklabels([_curto(c, 34) for c in m.index], fontsize=8)
    passo = max(1, len(meses) // 14)
    ax.set_xticks(range(0, len(meses), passo)); ax.set_xticklabels([meses[i] for i in range(0, len(meses), passo)], rotation=45, ha="right", fontsize=8)
    ax.spines[:].set_visible(False); ax.tick_params(length=0); fig.colorbar(im, ax=ax, fraction=.025, pad=.01, format=matplotlib.ticker.FuncFormatter(_pct))
    return _salvar(fig, pasta, "17_completude_mensal.png")


def g_sazonal(tab: pd.DataFrame, pasta):
    if tab is None or tab.empty:
        return None
    m = tab.set_index("ano_criacao")
    fig, ax = _fig(9.5, 0.55 * len(m) + 2.6, "Vagas criadas por ano e mês", "mostra sazonalidade; mês corrente é parcial")
    im = ax.imshow(m.to_numpy(dtype=float), cmap=SEQ, aspect="auto")
    ax.set_xticks(range(m.shape[1])); ax.set_xticklabels(m.columns); ax.set_yticks(range(len(m))); ax.set_yticklabels(m.index.astype(int))
    for i in range(m.shape[0]):
        for j in range(m.shape[1]):
            ax.text(j, i, int(m.iat[i, j]), ha="center", va="center", fontsize=8, color="white" if m.iat[i, j] > .6 * m.to_numpy().max() else TEXTO)
    ax.spines[:].set_visible(False); ax.tick_params(length=0)
    return _salvar(fig, pasta, "18_sazonalidade.png")


def g_palavras(df, pasta):
    if "n_palavras_descricao" not in df:
        return None
    x = df["n_palavras_descricao"]
    fig, ax = _fig(9.5, 4.4, "Tamanho das descrições", "nº de palavras após remover HTML (corte de 'descrição útil' em tracejado)")
    ax.hist(x.clip(upper=x.quantile(.99)), bins=40, color=AZUL, alpha=.9)
    corte = int(df.loc[df["descricao_util"], "n_palavras_descricao"].min()) if df["descricao_util"].any() else 15
    ax.axvline(corte, color=LARANJA, ls="--"); ax.set_xlabel("palavras"); ax.set_ylabel("vagas"); _grade(ax)
    return _salvar(fig, pasta, "19_tamanho_descricao.png")


def g_coorte(coorte: pd.DataFrame, pasta):
    if coorte is None or len(coorte) < 3:
        return None
    fig, ax = _fig(9.5, 4.5, "Chance de fechar em até 60 e 90 dias, por trimestre de criação", "corrige vagas ainda abertas; trimestres recentes têm mais incerteza")
    x = np.arange(len(coorte))
    ax.plot(x, coorte["fechar_ate_60d"], color=AZUL, lw=2, marker="o", ms=4, label="até 60 dias")
    ax.plot(x, coorte["fechar_ate_90d"], color=AZUL_ESC, lw=2, marker="o", ms=4, label="até 90 dias")
    ax.plot(x, coorte["cancelar_ate_90d"], color=LARANJA, lw=2, marker="o", ms=4, label="cancelar até 90 dias")
    ax.set_xticks(x); ax.set_xticklabels(coorte["trimestre"], rotation=45, ha="right", fontsize=8.5); ax.yaxis.set_major_formatter(_pct)
    ax.set_ylim(0, 1); _grade(ax); ax.legend(frameon=False, loc="upper left", ncol=3)
    return _salvar(fig, pasta, "20_coorte_trimestral.png")


def g_idade_abertas(tab: pd.DataFrame, pasta):
    if tab is None or tab.empty:
        return None
    t = tab.set_index("nivel")
    p = t.div(t.sum(axis=1), axis=0)
    fig, ax = _fig(9.5, 0.45 * len(t) + 2.4, "Idade das vagas ainda abertas, por nível", "% das abertas em cada faixa de dias desde a criação")
    esq = np.zeros(len(t))
    cores = [AQUA, AZUL, AZUL_ESC, LARANJA, "#c04a0f", TEXTO2]
    for j, col in enumerate(p.columns):
        ax.barh(range(len(t)), p[col], left=esq, color=cores[j % len(cores)], height=.6, label=col, edgecolor="white", lw=1.5)
        esq += p[col].to_numpy()
    ax.set_yticks(range(len(t))); ax.set_yticklabels(t.index); ax.invert_yaxis(); ax.set_xlim(0, 1); ax.xaxis.set_major_formatter(_pct)
    ax.legend(frameon=False, ncol=len(p.columns), loc="upper center", bbox_to_anchor=(.5, -.08), fontsize=8.5, title="dias em aberto", title_fontsize=8.5)
    return _salvar(fig, pasta, "21_idade_abertas.png")
