"""Grão da tabela (o que significa UMA linha) e redução para UMA linha por vaga.

A tabela tem data_referencia/anomesdia (snapshots) e id_candidato (pretendentes), então a mesma
vaga provavelmente aparece em várias linhas. Se isso não for tratado, o cruzamento com a ESCO conta
a mesma vaga várias vezes. Aqui medimos o grão e depois ficamos com o snapshot mais recente de cada vaga.
"""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

from esco_skills.vagas.catalogo import (COL_CANDIDATO, COL_CHAVE, COL_DESCRICAO, COL_INCLUSAO, COL_SNAP_DATA, COL_SNAP_DIA,
                       COL_SNAP_MES)
from esco_skills.vagas.leitura import ConjuntoHash, Formato, converter_tipos, iterar_blocos, para_data

COLS_GRAO = [COL_CHAVE, COL_SNAP_DATA, COL_SNAP_DIA, COL_SNAP_MES, "codigo_requisicao_posicao", "codigo_posicao",
             COL_CANDIDATO, "tipo_pretendente", "origem_registro"]
COLS_TEXTO_HISTORICO = [COL_DESCRICAO, "nome_titulo_vaga", "descricao_cargo_vaga", "descricao_nivel_cargo",
                        "nome_perfil_vaga_hub"]


def coluna_snapshot(df: pd.DataFrame) -> pd.Series:
    """Data do snapshot por linha: data_referencia -> anomesdia -> ano_mes (o primeiro que existir)."""
    snap = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")
    if COL_SNAP_DATA in df:
        snap = para_data(df[COL_SNAP_DATA])
    if COL_SNAP_DIA in df:
        snap = snap.fillna(pd.to_datetime(df[COL_SNAP_DIA], format="%Y%m%d", errors="coerce"))
    if COL_SNAP_MES in df:
        snap = snap.fillna(pd.to_datetime(df[COL_SNAP_MES], format="%Y%m", errors="coerce"))
    return snap


def analisar_grao(path, fmt: Formato, colunas_arquivo: list[str], chave: str = COL_CHAVE, tamanho: int = 100_000,
                  nrows: int | None = None, progresso: Callable[[int], None] | None = None) -> dict:
    """Mede o grão. Devolve dict com números, tabelas e o diagnóstico em texto."""
    usar = [c for c in COLS_GRAO if c in colunas_arquivo]
    if chave not in usar:
        raise ValueError(f"Coluna-chave '{chave}' não existe no arquivo.")

    linhas = 0
    chave_nula = 0
    por_vaga = pd.Series(dtype="int64")
    pares_snap = pd.DataFrame(columns=[chave, "_snap"])
    pendentes: list[pd.DataFrame] = []      # consolidados a cada 10 blocos (evita custo quadrático)
    h_pos, h_cand, h_vaga_pos = ConjuntoHash(), ConjuntoHash(), ConjuntoHash()
    cand_nn = 0
    tipos: dict[str, int] = {}
    origens: dict[str, int] = {}

    for bloco in iterar_blocos(path, fmt, usar, tamanho, nrows):
        linhas += len(bloco)
        nulos = bloco[chave].isna()
        chave_nula += int(nulos.sum())
        b = bloco[~nulos].copy()
        b["_snap"] = coluna_snapshot(b)
        por_vaga = por_vaga.add(b.groupby(chave).size(), fill_value=0)
        pendentes.append(b[[chave, "_snap"]].drop_duplicates())
        if len(pendentes) >= 10:
            pares_snap, pendentes = pd.concat([pares_snap, *pendentes]).drop_duplicates(), []
        if "codigo_requisicao_posicao" in b:
            h_vaga_pos.adicionar(b[[chave, "codigo_requisicao_posicao"]].dropna())
            h_pos.adicionar(b["codigo_requisicao_posicao"].dropna())
        if COL_CANDIDATO in b:
            cand_nn += int(b[COL_CANDIDATO].notna().sum())
            h_cand.adicionar(b[COL_CANDIDATO].dropna())
        for nome, destino in (("tipo_pretendente", tipos), ("origem_registro", origens)):
            if nome in b:
                for v, c in b[nome].fillna("(nulo)").str.slice(0, 40).value_counts().items():
                    destino[v] = destino.get(v, 0) + int(c)
        if progresso:
            progresso(linhas)

    if pendentes:
        pares_snap = pd.concat([pares_snap, *pendentes]).drop_duplicates()
    por_vaga = por_vaga.astype("int64")
    n_vagas = int(len(por_vaga))
    snaps_por_vaga = pares_snap.dropna(subset=["_snap"]).groupby(chave).size().rename("n_snapshots")
    vagas_por_snap = (pares_snap.dropna(subset=["_snap"]).groupby("_snap").size().rename("vagas").reset_index()
                      .rename(columns={"_snap": "snapshot"}).sort_values("snapshot"))
    pares = int(len(pares_snap))
    r = {
        "linhas": linhas, "chave": chave, "chave_nula": chave_nula, "vagas_distintas": n_vagas,
        "linhas_por_vaga": {"media": round(float(por_vaga.mean()), 2) if n_vagas else None,
                            "mediana": float(por_vaga.median()) if n_vagas else None,
                            "p95": float(por_vaga.quantile(0.95)) if n_vagas else None,
                            "max": int(por_vaga.max()) if n_vagas else None},
        "pares_vaga_snapshot": pares,
        "linhas_por_par_vaga_snapshot": round(linhas / pares, 2) if pares else None,
        "snapshots_distintos": int(vagas_por_snap["snapshot"].nunique()) if len(vagas_por_snap) else 0,
        "primeiro_snapshot": vagas_por_snap["snapshot"].min().date().isoformat() if len(vagas_por_snap) else None,
        "ultimo_snapshot": vagas_por_snap["snapshot"].max().date().isoformat() if len(vagas_por_snap) else None,
        "snapshots_por_vaga_mediana": float(snaps_por_vaga.median()) if len(snaps_por_vaga) else None,
        "candidatos_distintos": h_cand.n if COL_CANDIDATO in usar else None,
        "candidatos_distintos_truncado": h_cand.truncado,
        "pct_linhas_com_candidato": round(cand_nn / linhas, 4) if linhas and COL_CANDIDATO in usar else None,
        "posicoes_por_vaga": round(h_vaga_pos.n / n_vagas, 2) if n_vagas and "codigo_requisicao_posicao" in usar else None,
        "tipo_pretendente": dict(sorted(tipos.items(), key=lambda kv: -kv[1])[:10]),
        "origem_registro": dict(sorted(origens.items(), key=lambda kv: -kv[1])[:10]),
    }
    r["diagnostico"] = _diagnostico(r)
    r["_por_vaga"] = por_vaga.rename("n_linhas")
    r["_snaps_por_vaga"] = snaps_por_vaga
    r["_vagas_por_snapshot"] = vagas_por_snap
    return r


def _diagnostico(r: dict) -> list[str]:
    msgs = []
    m = r["linhas_por_vaga"]["mediana"] or 0
    if m > 1.5:
        msgs.append(f"Cada vaga aparece em ~{m:.0f} linhas (mediana): a tabela NÃO está no grão de vaga. "
                    "Use sempre a base deduplicada (1 linha por vaga) no cruzamento.")
    else:
        msgs.append("A maioria das vagas tem 1 linha: grão provável = vaga.")
    if (r["snapshots_por_vaga_mediana"] or 0) > 1:
        msgs.append(f"Histórico de snapshots: mediana de {r['snapshots_por_vaga_mediana']:.0f} por vaga "
                    f"({r['primeiro_snapshot']} a {r['ultimo_snapshot']}). A base usa o mais recente.")
    if (r["linhas_por_par_vaga_snapshot"] or 1) > 1.2:
        extra = " (candidatos)" if r["candidatos_distintos"] else ""
        msgs.append(f"Mesmo dentro de um snapshot há ~{r['linhas_por_par_vaga_snapshot']:.1f} linhas por vaga{extra}: "
                    "o grão inclui candidato/posição.")
    if r["chave_nula"]:
        msgs.append(f"{r['chave_nula']} linhas sem {r['chave']} foram ignoradas.")
    if (r["posicoes_por_vaga"] or 1) > 1.05:
        msgs.append(f"Uma requisição tem em média {r['posicoes_por_vaga']} posições: a descrição costuma ser a mesma, "
                    "então a deduplicação por requisição é adequada.")
    return msgs


# --------------------------------------------------------------------------- base deduplicada
def _reduzir(df: pd.DataFrame, chave: str, texto_cols: list[str]) -> pd.DataFrame:
    """Uma linha por chave: valores do snapshot mais recente; nos campos de texto, o último não vazio."""
    df = df.sort_values(["_snap", "_inc"], kind="stable", na_position="first")
    ultimo = df.drop_duplicates(chave, keep="last").set_index(chave)
    if texto_cols:
        hist = df.groupby(chave, sort=False)[texto_cols].last()
        for c in texto_cols:
            ultimo[c] = hist[c].reindex(ultimo.index)
    return ultimo.reset_index()


def construir_base(path, fmt: Formato, colunas: list[str], tipos: dict[str, str], chave: str = COL_CHAVE,
                   tamanho: int = 50_000, nrows: int | None = None,
                   progresso: Callable[[int], None] | None = None) -> tuple[pd.DataFrame, dict]:
    """Lê só `colunas` e devolve (1 linha por vaga, resumo). Datas/números já convertidos."""
    extras = [c for c in (COL_SNAP_DATA, COL_SNAP_DIA, COL_SNAP_MES, COL_INCLUSAO) if c not in colunas]
    ler = list(dict.fromkeys([chave, *colunas, *extras]))
    texto = [c for c in COLS_TEXTO_HISTORICO if c in ler]

    parciais: list[pd.DataFrame] = []       # reduzidos a cada 5 blocos (evita reordenar tudo a cada bloco)
    pend_desc: list[pd.DataFrame] = []
    pares_desc = pd.DataFrame(columns=[chave, "_h"])
    lidas = 0
    for bloco in iterar_blocos(path, fmt, ler, tamanho, nrows):
        lidas += len(bloco)
        bloco = bloco.dropna(subset=[chave]).copy()
        for c in texto:                                  # texto em branco vira nulo (permite fallback p/ histórico)
            bloco[c] = bloco[c].where(bloco[c].str.strip().ne(""))
        bloco["_snap"] = coluna_snapshot(bloco)
        bloco["_inc"] = para_data(bloco[COL_INCLUSAO]) if COL_INCLUSAO in bloco else pd.NaT
        if COL_DESCRICAO in bloco:
            d = bloco[[chave, COL_DESCRICAO]].dropna()
            h = pd.util.hash_pandas_object(d[COL_DESCRICAO], index=False)
            pend_desc.append(pd.DataFrame({chave: d[chave].to_numpy(), "_h": h.to_numpy()}).drop_duplicates())
        parciais.append(_reduzir(bloco, chave, texto))
        if len(parciais) >= 5:
            parciais = [_reduzir(pd.concat(parciais, ignore_index=True), chave, texto)]
        if len(pend_desc) >= 10:
            pares_desc, pend_desc = pd.concat([pares_desc, *pend_desc]).drop_duplicates(), []
        if progresso:
            progresso(lidas)

    if not parciais:
        raise ValueError("Nenhuma linha lida.")
    acc = _reduzir(pd.concat(parciais, ignore_index=True), chave, texto)
    if pend_desc:
        pares_desc = pd.concat([pares_desc, *pend_desc]).drop_duplicates()
    base = acc.drop(columns=["_inc"]).rename(columns={"_snap": "snapshot_usado"})
    base, invalidos = converter_tipos(base, tipos)
    base[chave] = pd.to_numeric(base[chave], errors="coerce").astype("Int64")
    resumo = {"linhas_lidas": lidas, "vagas": int(len(base)), "valores_invalidos_por_coluna": invalidos}
    if COL_DESCRICAO in ler and len(pares_desc):
        n_desc = pares_desc.groupby(chave).size()
        resumo["vagas_com_descricao_que_mudou"] = int((n_desc > 1).sum())
        resumo["pct_vagas_com_descricao_que_mudou"] = round(float((n_desc > 1).mean()), 4)
    return base, resumo
