"""Leitura (reaproveita `vagas.leitura`/`vagas.perfil.grao`) e variáveis derivadas da análise avançada."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from esco_skills.core.documents import clean_text
from esco_skills.core.niveis import level_sort_key, strip_level_terms
from esco_skills.core.texto import normalize
from esco_skills.vagas import escopo as escopo_mod
from esco_skills.vagas.catalogo import ler_schema, tipo_base
from esco_skills.vagas.leitura import detectar_formato, ler_cabecalho
from esco_skills.vagas.perfil import grao, qualidade

from . import config as C


def ler_base(cfg: C.Config) -> tuple[pd.DataFrame, dict]:
    """Lê só as colunas úteis e devolve 1 linha por vaga (snapshot mais recente), com tipos do schema."""
    p = Path(cfg.arquivo)
    fmt = detectar_formato(p, cfg.sep, cfg.encoding)
    cab = ler_cabecalho(p, fmt)
    usar = [c for c in C.COLUNAS_USADAS if c in cab]
    if cfg.escopo:
        usar = list(dict.fromkeys([*usar, *[c for c in escopo_mod.COLUNAS_NECESSARIAS if c in cab]]))
    if C.CHAVE not in usar:
        raise ValueError(f"Coluna-chave '{C.CHAVE}' não existe no arquivo. Colunas encontradas: {cab[:20]}...")
    tipos = {r["nome"]: tipo_base(r["tipo"]) for r in ler_schema()}
    meta = {"arquivo": str(p), "formato": fmt.tipo, "sep": fmt.sep, "encoding": fmt.encoding, "colunas_arquivo": len(cab),
            "colunas_usadas": usar, "colunas_ausentes": [c for c in C.COLUNAS_USADAS if c not in cab]}
    prog = lambda n: cfg.log(f"      lidas {n:,} linhas".replace(",", "."))
    base, resumo = grao.construir_base(p, fmt, usar, tipos, C.CHAVE, cfg.bloco, cfg.nrows, prog)
    meta["linhas_lidas"], meta["vagas"] = resumo["linhas_lidas"], resumo["vagas"]
    if cfg.escopo:
        base, meta["escopo_tabelas"], meta["escopo_avisos"] = escopo_mod.aplicar(base, cfg.escopo)
        meta["vagas"] = len(base)
        if base.empty:
            raise ValueError(f"Nenhuma vaga no escopo: {meta['escopo_tabelas']['escopo_funil'].to_dict('records')}")
    return base, meta


def _sim_nao(s: pd.Series) -> pd.Series:
    v = s.astype("string").str.strip().str.lower().map(lambda x: normalize(x) if isinstance(x, str) else x)
    sim = {"s", "sim", "y", "yes", "true", "t", "1", "x"}
    nao = {"n", "nao", "no", "false", "f", "0"}
    return pd.Series(np.where(v.isin(sim), "sim", np.where(v.isin(nao), "nao", None)), index=s.index, dtype=object)


def preparar(df: pd.DataFrame, cfg: C.Config, meta: dict) -> pd.DataFrame:
    """Cria situação (aberta/fechada/cancelada), durações, nível, texto e flags. Não altera a base original."""
    df = df.copy()
    obs: list[str] = []

    # texto, idioma, nível e flags: mesma lógica da 1ª análise (fonte única)
    df = qualidade.enriquecer(df, cfg.min_palavras)
    for c in C.COLUNAS_SIM_NAO:
        if c in df:
            df[c] = _sim_nao(df[c])
    df["nivel_ordem"] = df["nivel_normalizado"].map(level_sort_key)
    titulo = df[C.TITULO] if C.TITULO in df else (df[C.CARGO] if C.CARGO in df else None)
    df["cargo_base"] = titulo.map(strip_level_terms) if titulo is not None else ""

    # situação
    status = df["status_people"].astype("string").str.lower() if "status_people" in df else pd.Series("", index=df.index)
    cancel = df["flag_cancelada"].fillna(False).astype(bool)
    fechou = df[C.FECHAMENTO].notna() if C.FECHAMENTO in df else pd.Series(False, index=df.index)
    fechou = fechou | status.str.contains(r"fechad|conclu|preench|contratad", na=False)
    df["situacao"] = np.where(cancel, "cancelada", np.where(fechou, "fechada", "aberta"))

    # data de corte e durações (em dias)
    if cfg.data_obs:
        obsd = pd.Timestamp(cfg.data_obs)
    else:
        cands = [df[c].max() for c in ("data_referencia", "snapshot_usado", "dt_status_atual", C.CRIACAO, C.FECHAMENTO, C.CANCELAMENTO) if c in df]
        obsd = max([x for x in cands if pd.notna(x)], default=pd.Timestamp.today().normalize())
    meta["data_obs"] = str(pd.Timestamp(obsd).date())
    if C.CRIACAO in df:
        cr = df[C.CRIACAO]
        fim = df[C.FECHAMENTO] if C.FECHAMENTO in df else pd.Series(pd.NaT, index=df.index)
        can = df[C.CANCELAMENTO] if C.CANCELAMENTO in df else pd.Series(pd.NaT, index=df.index)
        df["dias_ate_fechar"] = np.where(df["situacao"] == "fechada", (fim - cr).dt.days, np.nan)
        df["dias_ate_cancelar"] = np.where(df["situacao"] == "cancelada", (can - cr).dt.days, np.nan)
        idade = (pd.Timestamp(obsd) - cr).dt.days
        dur = np.where(df["situacao"] == "fechada", df["dias_ate_fechar"],
                       np.where(df["situacao"] == "cancelada", df["dias_ate_cancelar"], idade))
        # cancelada/fechada sem a data correspondente não tem duração válida
        df["duracao"] = pd.Series(dur, index=df.index).where(lambda s: s >= 0)
        df["evento"] = np.where(df["situacao"] == "fechada", 1, np.where(df["situacao"] == "cancelada", 2, 0))
        df.loc[df["duracao"].isna(), "evento"] = -1
        df["idade_aberta"] = pd.Series(idade, index=df.index).where(df["situacao"] == "aberta")
        if "dias_em_aberto" in df:
            df["idade_aberta"] = df["dias_em_aberto"].where(df["situacao"] == "aberta", np.nan).fillna(df["idade_aberta"])
        df["mes_criacao"] = cr.dt.to_period("M").astype("string")
        df["trimestre_criacao"] = cr.dt.to_period("Q").astype("string")
        df["ano_criacao"] = cr.dt.year
        df["mes_do_ano"] = cr.dt.month
        df["dia_semana_criacao"] = cr.dt.dayofweek
    else:
        obs.append("sem data_criacao_vaga: análises temporais e de duração foram puladas")
    if "dias_restantes_sla" in df:
        df["sla_estourado"] = (df["dias_restantes_sla"] < 0).where(df["dias_restantes_sla"].notna())

    # texto (a limpeza/contagem/idioma já vieram de `enriquecer`)
    if C.DESCRICAO in df:
        df["_texto_norm"] = df[C.DESCRICAO].fillna("").astype(str).map(clean_text).map(normalize)
        df["faixa_palavras"] = pd.cut(df["n_palavras_descricao"], [-1, 0, cfg.min_palavras - 1, 60, 120, 250, np.inf],
                                      labels=["vazia", "curta", "60-", "61-120", "121-250", "250+"]).astype("string")
    else:
        obs.append("sem descricao_vaga: análise de texto pulada")
    meta["observacoes"] = obs
    return df
