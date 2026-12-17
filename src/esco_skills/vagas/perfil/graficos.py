"""Gráficos PNG (matplotlib) da análise. Cada função devolve o Path gravado ou None se faltar dado.

Estilo: fundo branco, texto escuro, grade só no eixo do valor, sem bordas superior/direita, azul como
cor principal e rótulos diretos nas barras (sem depender só de cor).
"""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from esco_skills.relatorios.estilo import (AQUA, AZUL, AZUL_ESC as AZUL_ESCURO, CINZA as CINZA_BARRA, GRADE, LARANJA, TEXTO,  # noqa: E402,F401
                                           TEXTO2, salvar as _salvar_png)


def _fmt(n: float) -> str:
    return f"{n:,.0f}".replace(",", ".")


def _titulo(ax, titulo: str, sub: str = "") -> None:
    ax.set_title(titulo, loc="left", fontsize=13, fontweight="bold", color=TEXTO, pad=28 if sub else 12)
    if sub:  # subtítulo ancorado em pontos acima do eixo (não depende da altura da figura)
        ax.annotate(sub, xy=(0, 1), xycoords="axes fraction", xytext=(0, 7), textcoords="offset points",
                    fontsize=9.5, color=TEXTO2, va="bottom", ha="left")


def _salvar(fig, pasta: Path, nome: str) -> Path:
    return _salvar_png(fig, pasta, nome, dpi=150, bbox_inches="tight")


def _grade_x(ax) -> None:
    ax.grid(axis="x", color=GRADE, linewidth=0.8)
    ax.set_axisbelow(True)


def _barras_h(pasta, nome, rotulos, valores, titulo, sub="", pct=None, cores=None, max_rotulo=48, legenda=None):
    if len(rotulos) == 0:
        return None
    rot = [str(r) if len(str(r)) <= max_rotulo else str(r)[: max_rotulo - 1] + "…" for r in rotulos]
    fig, ax = plt.subplots(figsize=(9, max(2.6, 0.34 * len(rot) + 1.4)))
    y = np.arange(len(rot))[::-1]
    ax.barh(y, valores, color=cores or AZUL, height=0.66)
    ax.set_yticks(y, rot)
    m = max(valores) if len(valores) else 1
    for yi, v, i in zip(y, valores, range(len(valores))):
        txt = _fmt(v) if pct is None else f"{_fmt(v)}  ({pct[i]:.0%})"
        ax.text(v + m * 0.012, yi, txt, va="center", fontsize=9, color=TEXTO)
    ax.set_xlim(0, m * 1.18)
    ax.xaxis.set_visible(False)
    ax.spines["bottom"].set_visible(False)
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    if legenda:
        ax.legend(handles=legenda, loc="lower right", frameon=False, fontsize=9)
    _titulo(ax, titulo, sub)
    return _salvar(fig, pasta, nome)


def _de_tabela(tab: pd.DataFrame | None, rot: str, top: int, ordenar_por_valor: bool = True):
    if tab is None or tab.empty:
        return None
    t = tab.head(top)
    return t[rot].tolist(), t["vagas"].to_numpy(), t["pct"].to_numpy()


# ------------------------------------------------------------------------------------------ gráficos
def g_grao(grao: dict, pasta: Path):
    if not grao:
        return None
    por_vaga, snaps = grao["_por_vaga"], grao["_vagas_por_snapshot"]
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 4.2), gridspec_kw={"width_ratios": [1, 1.25]})
    lim = max(float(por_vaga.quantile(0.99)), 2)
    a.hist(por_vaga.clip(upper=lim), bins=min(30, int(lim)), color=AZUL, edgecolor="white", linewidth=0.6)
    a.axvline(por_vaga.median(), color=TEXTO2, linestyle="--", linewidth=1.2)
    a.text(por_vaga.median(), a.get_ylim()[1] * 0.95, f" mediana: {por_vaga.median():.0f}", color=TEXTO2, fontsize=9, va="top")
    a.set_xlabel("linhas por vaga (valores acima do p99 agrupados)")
    a.set_ylabel("vagas")
    a.grid(axis="y", color=GRADE)
    a.set_axisbelow(True)
    _titulo(a, "Quantas linhas cada vaga tem", f"{_fmt(grao['linhas'])} linhas para {_fmt(grao['vagas_distintas'])} vagas")
    if len(snaps):
        b.plot(snaps["snapshot"], snaps["vagas"], color=AZUL, linewidth=2, marker="o", markersize=4)
        b.set_ylim(bottom=0)
        b.grid(axis="y", color=GRADE)
        b.set_axisbelow(True)
        b.set_ylabel("vagas no snapshot")
        b.tick_params(axis="x", rotation=30)
    _titulo(b, "Vagas presentes em cada snapshot", f"{grao['snapshots_distintos']} snapshots, de {grao['primeiro_snapshot']} a {grao['ultimo_snapshot']}")
    fig.tight_layout()
    return _salvar(fig, pasta, "01_grao_snapshots.png")


def g_completude(selecao: pd.DataFrame, pasta: Path):
    s = selecao[selecao["decisao"].isin(["selecionada", "rebaixada"]) & selecao["pct_nulo_base"].notna()].copy()
    if s.empty:
        return None
    s["preenchido"] = 1 - s["pct_nulo_base"]
    s = s.sort_values("preenchido", ascending=False)   # as menos completas ficam no topo
    fig, ax = plt.subplots(figsize=(9, max(3, 0.25 * len(s) + 1.4)))
    y = np.arange(len(s))
    cores = [AZUL if p == 1 else CINZA_BARRA for p in s["prioridade"]]
    ax.barh(y, s["preenchido"], color=cores, height=0.68)
    ax.set_yticks(y, s["coluna"], fontsize=8.5)
    for yi, v in zip(y, s["preenchido"]):
        ax.text(min(v, 1) + 0.01, yi, f"{v:.0%}", va="center", fontsize=8.5)
    ax.set_xlim(0, 1.1)
    ax.xaxis.set_visible(False)
    for sp in ("bottom", "left"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(axis="y", length=0)
    from matplotlib.patches import Patch
    ax.legend(handles=[Patch(color=AZUL, label="essencial"), Patch(color=CINZA_BARRA, label="recomendada")],
              loc="lower right", frameon=False, fontsize=9)
    _titulo(ax, "Preenchimento das colunas selecionadas", "% de vagas (1 por requisição) com valor")
    return _salvar(fig, pasta, "02_completude_colunas.png")


def g_funil(funil: pd.DataFrame, pasta: Path):
    cores = [AZUL] * (len(funil) - 1) + [AZUL_ESCURO]
    return _barras_h(pasta, "03_funil_cruzamento.png", funil["etapa"].tolist(), funil["vagas"].to_numpy(),
                     "Quantas vagas chegam aptas ao cruzamento", "cada barra aplica um filtro além dos anteriores",
                     pct=funil["pct_do_total"].to_numpy(), cores=cores)


def g_vagas_mes(tab: pd.DataFrame | None, pasta: Path):
    if tab is None or tab.empty:
        return None
    fig, ax = plt.subplots(figsize=(10, 4.4))
    estilos = [("criadas", AZUL, "criadas"), ("fechadas", LARANJA, "fechadas"), ("canceladas", AQUA, "canceladas")]
    x = np.arange(len(tab))
    for col, cor, nome in estilos:
        if col in tab:
            ax.plot(x, tab[col], color=cor, linewidth=2, marker="o", markersize=4, label=nome)
    ax.set_xticks(x[:: max(1, len(x) // 12)], tab["mes"].iloc[:: max(1, len(x) // 12)], rotation=35, ha="right")
    ax.set_ylim(bottom=0)
    ax.grid(axis="y", color=GRADE)
    ax.set_axisbelow(True)
    ax.set_ylabel("vagas")
    ax.legend(frameon=False, loc="upper right", ncol=3)
    _titulo(ax, "Vagas criadas, fechadas e canceladas por mês", "mês da data de criação / fechamento / cancelamento")
    return _salvar(fig, pasta, "04_vagas_por_mes.png")


def g_barras_tabela(tab, rot, top, nome, titulo, sub, pasta, cor=AZUL):
    d = _de_tabela(tab, rot, top)
    return _barras_h(pasta, nome, *(d[0], d[1]), titulo, sub, pct=d[2], cores=cor) if d else None


def g_nivel(tab, pasta):
    if tab is None or tab.empty:
        return None
    cores = [CINZA_BARRA if n in ("outro", "nao_informado") else AZUL for n in tab["nivel"]]
    return _barras_h(pasta, "05_vagas_por_nivel.png", tab["nivel"].tolist(), tab["vagas"].to_numpy(),
                     "Vagas por nível do cargo", "nível normalizado; em cinza: não reconhecido / não informado",
                     pct=tab["pct"].to_numpy(), cores=cores)


def g_descricao(df: pd.DataFrame, min_palavras: int, pasta: Path):
    com = df[df["n_palavras_descricao"] > 0]
    if com.empty:
        return None
    fig, (a, b) = plt.subplots(1, 2, figsize=(11.5, 4.6), gridspec_kw={"width_ratios": [1, 1.2]})
    lim = max(float(com["n_palavras_descricao"].quantile(0.99)), min_palavras + 5)
    a.hist(com["n_palavras_descricao"].clip(upper=lim), bins=40, color=AZUL, edgecolor="white", linewidth=0.5)
    a.axvline(min_palavras, color=LARANJA, linewidth=1.6)
    a.text(min_palavras, a.get_ylim()[1] * 0.97, f"  mínimo p/ cruzar: {min_palavras}", color=TEXTO, fontsize=9, va="top")
    a.set_xlabel("palavras na descrição (acima do p99 agrupadas)")
    a.set_ylabel("vagas")
    a.grid(axis="y", color=GRADE)
    a.set_axisbelow(True)
    _titulo(a, "Tamanho da descrição", f"mediana {com['n_palavras_descricao'].median():.0f} palavras")
    niveis = [n for n in df["nivel_normalizado"].unique()]
    from esco_skills.core.niveis import level_sort_key
    niveis = sorted(niveis, key=level_sort_key)
    dados = [com.loc[com["nivel_normalizado"] == n, "n_palavras_descricao"].clip(upper=lim) for n in niveis]
    ok = [(n, d) for n, d in zip(niveis, dados) if len(d) >= 5]
    if ok:
        bp = b.boxplot([d for _, d in ok][::-1], orientation="horizontal", tick_labels=[n for n, _ in ok][::-1], showfliers=False,
                       patch_artist=True, medianprops={"color": TEXTO, "linewidth": 1.5})
        for caixa in bp["boxes"]:
            caixa.set(facecolor="#cce3fd", edgecolor=AZUL)
        b.set_xlabel("palavras")
        b.grid(axis="x", color=GRADE)
        b.set_axisbelow(True)
    _titulo(b, "Tamanho por nível", "caixa = 25%–75%, linha = mediana")
    fig.tight_layout()
    return _salvar(fig, pasta, "10_tamanho_descricao.png")


def g_tempo_fechamento(df: pd.DataFrame, pasta: Path):
    if "data_fechamento_vaga" not in df or "data_criacao_vaga" not in df:
        return None
    dias = (df["data_fechamento_vaga"] - df["data_criacao_vaga"]).dt.days
    d = pd.DataFrame({"nivel": df["nivel_normalizado"], "dias": dias.where(dias >= 0)}).dropna()
    from esco_skills.core.niveis import level_sort_key
    grupos = [(n, g["dias"]) for n, g in d.groupby("nivel") if len(g) >= 5]
    if not grupos:
        return None
    grupos.sort(key=lambda t: level_sort_key(t[0]))
    fig, ax = plt.subplots(figsize=(9, max(3, 0.45 * len(grupos) + 1.5)))
    bp = ax.boxplot([g for _, g in grupos][::-1], orientation="horizontal", tick_labels=[n for n, _ in grupos][::-1], showfliers=False,
                    patch_artist=True, medianprops={"color": TEXTO, "linewidth": 1.5})
    for caixa in bp["boxes"]:
        caixa.set(facecolor="#cce3fd", edgecolor=AZUL)
    ax.set_xlabel("dias entre criação e fechamento")
    _grade_x(ax)
    _titulo(ax, "Tempo até fechar a vaga, por nível", f"{_fmt(len(d))} vagas fechadas; caixa = 25%–75%, linha = mediana")
    return _salvar(fig, pasta, "11_tempo_fechamento.png")


def g_remuneracao(tabs: dict, pasta: Path):
    mn, mx = tabs.get("remuneracao_min_por_nivel"), tabs.get("remuneracao_max_por_nivel")
    if mn is None or mx is None:
        return None
    t = mn[["nivel", "min_mediana"]].merge(mx[["nivel", "max_mediana"]], on="nivel")
    t = t[~t["nivel"].isin(["outro", "nao_informado"])]
    if t.empty:
        return None
    fig, ax = plt.subplots(figsize=(9, max(3, 0.45 * len(t) + 1.5)))
    y = np.arange(len(t))[::-1]
    ax.hlines(y, t["min_mediana"], t["max_mediana"], color=AZUL, linewidth=3)
    ax.plot(t["min_mediana"], y, "o", color=AZUL_ESCURO, markersize=8)
    ax.plot(t["max_mediana"], y, "o", color=AZUL, markersize=8, markeredgecolor="white")
    ax.set_yticks(y, t["nivel"])
    for yi, a_, b_ in zip(y, t["min_mediana"], t["max_mediana"]):
        ax.text(b_ + t["max_mediana"].max() * 0.025, yi, f"{_fmt(a_)} – {_fmt(b_)}", va="center", fontsize=8.5)
    ax.set_xlim(0, t["max_mediana"].max() * 1.28)
    ax.set_xlabel("valor de contratação (mediana dos mínimos e dos máximos)")
    _grade_x(ax)
    _titulo(ax, "Faixa de contratação por nível", "só vagas com valor > 0; serve para validar o nível, não entra no cruzamento")
    return _salvar(fig, pasta, "12_remuneracao_por_nivel.png")


def g_qualidade_descricao(m: dict, pasta: Path):
    idi = m.get("idiomas", {})
    n = max(m["vagas"], 1)
    itens = [
        ("descrição vazia", m["pct_descricao_vazia"]), ("texto sem sentido (placeholder)", m["pct_descricao_placeholder"]),
        (f"curta (< {m['min_palavras']} palavras)", m["pct_descricao_curta"]),
        ("em inglês", idi.get("en", 0) / n), ("em espanhol", idi.get("es", 0) / n),
        ("texto repetido em outra vaga", m["pct_vagas_com_descricao_repetida"] or 0),
        ("sem seção de requisitos", 1 - m["pct_com_secao_requisitos"]), ("com HTML (limpo no cruzamento)", m["pct_com_html"]),
    ]
    itens.sort(key=lambda t: -t[1])
    return _barras_h(pasta, "13_qualidade_descricao.png", [i[0] for i in itens], np.array([i[1] * n for i in itens]),
                     "Características das descrições que exigem tratamento", f"% das {_fmt(n)} vagas; HTML é limpo automaticamente pelo esco-vagas-csv",
                     pct=np.array([i[1] for i in itens]))


def gerar_todos(df: pd.DataFrame, tabs: dict, funil: pd.DataFrame, grao: dict | None, selecao: pd.DataFrame,
                qual: dict, min_palavras: int, pasta: Path, aviso=print) -> dict[str, Path]:
    jobs = {
        "grao": lambda: g_grao(grao, pasta) if grao else None,
        "completude": lambda: g_completude(selecao, pasta),
        "funil": lambda: g_funil(funil, pasta),
        "vagas_mes": lambda: g_vagas_mes(tabs.get("vagas_por_mes"), pasta),
        "nivel": lambda: g_nivel(tabs.get("vagas_por_nivel"), pasta),
        "status": lambda: g_barras_tabela(tabs.get("vagas_por_status"), "status", 12, "06_status.png", "Vagas por status", "status_people", pasta),
        "titulos": lambda: g_barras_tabela(tabs.get("titulos_frequentes"), "titulo", 20, "07_top_titulos.png", "Títulos mais frequentes", "nome_titulo_vaga", pasta),
        "area": lambda: g_barras_tabela(tabs.get("vagas_por_area_executiva"), "area_executiva", 15, "08_area_executiva.png", "Vagas por área executiva", "area_executiva_vaga", pasta),
        "uf": lambda: g_barras_tabela(tabs.get("vagas_por_uf"), "uf", 15, "09_uf.png", "Vagas por estado", "estado", pasta),
        "descricao": lambda: g_descricao(df, min_palavras, pasta),
        "tempo": lambda: g_tempo_fechamento(df, pasta),
        "remuneracao": lambda: g_remuneracao(tabs, pasta),
        "qualidade": lambda: g_qualidade_descricao(qual, pasta),
    }
    out = {}
    for nome, job in jobs.items():
        try:
            p = job()
            if p:
                out[nome] = p
        except Exception as e:  # um gráfico com problema não pode derrubar o pipeline
            aviso(f"[aviso] gráfico '{nome}' não gerado: {type(e).__name__}: {e}")
    return out
