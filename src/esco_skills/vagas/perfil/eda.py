"""Análise exploratória: tabelas agregadas sobre a base (1 linha por vaga). Só agregados — nada pessoal."""
from __future__ import annotations

import pandas as pd

from esco_skills.core.niveis import LEVEL_ORDER, level_sort_key
from esco_skills.vagas.catalogo import COL_CARGO, COL_NIVEL, COL_TITULO
from esco_skills.vagas.leitura import eh_sim


def contagem(df: pd.DataFrame, col: str, top: int | None = None, rotulo: str = "valor") -> pd.DataFrame | None:
    if col not in df:
        return None
    vc = df[col].fillna("(nulo)").astype(str).str.strip().replace("", "(nulo)").value_counts()
    if top:
        vc = vc.head(top)
    out = vc.rename_axis(rotulo).reset_index(name="vagas")
    out["pct"] = (out["vagas"] / len(df)).round(4)
    return out


def _mensal(s: pd.Series, nome: str) -> pd.Series:
    return s.dropna().dt.to_period("M").value_counts().sort_index().rename(nome)


def _resumo_por_nivel(df: pd.DataFrame, valor: pd.Series, nome: str) -> pd.DataFrame:
    g = pd.DataFrame({"nivel": df["nivel_normalizado"], "v": valor}).dropna()
    if g.empty:
        return pd.DataFrame()
    r = g.groupby("nivel")["v"].agg(vagas="count", mediana="median", p10=lambda x: x.quantile(0.1),
                                    p90=lambda x: x.quantile(0.9), media="mean").round(1).reset_index()
    r = r.rename(columns={"mediana": f"{nome}_mediana", "p10": f"{nome}_p10", "p90": f"{nome}_p90", "media": f"{nome}_media"})
    return r.sort_values("nivel", key=lambda s: s.map(level_sort_key)).reset_index(drop=True)


def tabelas_eda(df: pd.DataFrame, top: int = 30) -> dict[str, pd.DataFrame]:
    t: dict[str, pd.DataFrame] = {}

    def add(nome: str, tab):
        if tab is not None and len(tab):
            t[nome] = tab

    # série temporal
    series = [_mensal(df[c], n) for c, n in (("data_criacao_vaga", "criadas"), ("data_fechamento_vaga", "fechadas"),
                                             ("data_cancelamento", "canceladas")) if c in df]
    series = [s for s in series if len(s)]
    if series:
        meses = pd.period_range(min(s.index.min() for s in series), max(s.index.max() for s in series), freq="M")
        # dentro do período de cada série meses sem evento = 0; fora dele fica vazio (não é "zero vagas")
        cols = [s.reindex(meses).where((meses >= s.index.min()) & (meses <= s.index.max()), other=float("nan")).fillna(0)
                .where((meses >= s.index.min()) & (meses <= s.index.max())) for s in series]
        m = pd.concat(cols, axis=1).astype("Int64")
        m.index = m.index.astype(str)
        add("vagas_por_mes", m.rename_axis("mes").reset_index())

    # níveis
    n = contagem(df, "nivel_normalizado", rotulo="nivel")
    if n is not None:
        n = n.sort_values("nivel", key=lambda s: s.map(level_sort_key)).reset_index(drop=True)
        add("vagas_por_nivel", n)
    add("niveis_brutos", contagem(df, COL_NIVEL, top, "descricao_nivel_cargo"))

    for col, nome, rot in [
        ("status_people", "vagas_por_status", "status"), ("status_em_aberto", "vagas_por_status_em_aberto", "status"),
        ("status_sla_selecao", "vagas_por_sla_selecao", "sla"), ("complexidade_categoria", "vagas_por_complexidade", "complexidade"),
        ("area_executiva_vaga", "vagas_por_area_executiva", "area_executiva"),
        ("descricao_agrupamento_executivo_departamento", "vagas_por_agrupamento_executivo", "agrupamento"),
        ("nome_comunidade", "vagas_por_comunidade", "comunidade"), ("nome_papel_comunidade", "vagas_por_papel", "papel"),
        ("estado", "vagas_por_uf", "uf"), ("regiao_brasil", "vagas_por_regiao", "regiao"), ("polo_vaga", "vagas_por_polo", "polo"),
        ("nome_modelo_recrutamento", "vagas_por_modelo_recrutamento", "modelo"), ("nome_tipo_vaga_hub", "vagas_por_tipo_vaga", "tipo"),
        ("tipo_origem_vaga", "vagas_por_origem", "origem"), ("origem_registro", "vagas_por_sistema_origem", "sistema"),
        ("recrutamento_externo", "vagas_por_recrutamento_externo", "externo"),
        ("itau_vaga_efetiva", "vagas_por_efetiva", "efetiva"), ("idioma_descricao", "idioma_descricoes", "idioma"),
    ]:
        add(nome, contagem(df, col, top, rot))

    # títulos
    for col, nome in ((COL_TITULO, "titulos_frequentes"), (COL_CARGO, "cargos_frequentes")):
        add(nome, contagem(df, col, 100, "titulo" if col == COL_TITULO else "cargo"))

    # prazos, descrição e remuneração por nível
    if "data_fechamento_vaga" in df and "data_criacao_vaga" in df:
        dias = (df["data_fechamento_vaga"] - df["data_criacao_vaga"]).dt.days
        add("tempo_fechamento_por_nivel", _resumo_por_nivel(df, dias.where(dias >= 0), "dias"))
    add("tamanho_descricao_por_nivel", _resumo_por_nivel(df, df["n_palavras_descricao"].where(df["n_palavras_descricao"] > 0), "palavras"))
    if "valor_minimo_contratacao" in df:
        for c, nome in (("valor_minimo_contratacao", "min"), ("valor_maximo_contratacao", "max")):
            if c in df:
                add(f"remuneracao_{nome}_por_nivel", _resumo_por_nivel(df, df[c].where(df[c] > 0), nome))

    # diversidade (somente agregado)
    linhas = []
    for c in ("flag_vaga_pcd", "flag_vaga_afirmativa", "flag_diversidade_mulheres", "flag_diversidade_lgbt",
              "flag_diversidade_geracao_40", "flag_diversidade_negras"):
        if c in df:
            linhas.append({"indicador": c, "vagas": int(eh_sim(df[c]).sum()), "pct": round(float(eh_sim(df[c]).mean()), 4)})
    add("diversidade_resumo", pd.DataFrame(linhas))
    return t


def ordem_niveis() -> list[str]:
    return list(LEVEL_ORDER)
