"""Seleção de colunas: catálogo (papel esperado) + perfil dos dados (o que realmente existe).

Decisões: selecionada | rebaixada (catálogo pedia, dados não sustentam) | opcional | descartada |
pii_excluida | ausente_no_arquivo.
"""
from __future__ import annotations

import pandas as pd

from esco_skills.vagas.catalogo import CATALOGO, ESSENCIAL, OPCIONAL, RECOMENDADA, Coluna

LIM_NULO = 0.95           # >= 95% nulo: coluna praticamente vazia
LIM_CARD_CATEGORICA = 500  # filtro/segmentação com mais distintos que isso vira alerta
USOS_ESPARSOS_OK = ("filtro", "metrica")  # nulo alto é esperado (eventos): não rebaixa


def selecionar_colunas(schema: list[dict], colunas_arquivo: list[str], perfil: pd.DataFrame | None = None,
                       nivel_max: int = RECOMENDADA, lim_nulo: float = LIM_NULO) -> pd.DataFrame:
    p = perfil.set_index("coluna") if perfil is not None else None
    linhas = []
    for r in schema:
        nome = r["nome"]
        c: Coluna = CATALOGO[nome]
        dec, alerta = "descartada", ""
        pct_nulo = distintos = const = None
        if p is not None and nome in p.index and bool(p.at[nome, "presente_no_arquivo"]):
            pct_nulo, distintos, const = p.at[nome, "pct_nulo"], p.at[nome, "n_distintos"], p.at[nome, "constante"]

        if nome not in colunas_arquivo:
            dec = "ausente_no_arquivo"
            alerta = "ESSENCIAL ausente: ajuste --col-* ou o schema" if c.prioridade == ESSENCIAL else ""
        elif c.uso == "pii":
            dec = "pii_excluida"
        elif c.prioridade <= nivel_max:
            dec = "selecionada"
            vazia = pct_nulo is not None and pd.notna(pct_nulo) and pct_nulo >= lim_nulo
            constante = bool(const) if const is not None and pd.notna(const) else False
            if c.prioridade == ESSENCIAL:
                if vazia:
                    alerta = f"ESSENCIAL com {pct_nulo:.0%} de nulos: o cruzamento ficará pobre"
            elif vazia and c.uso in USOS_ESPARSOS_OK:
                # eventos raros (ex.: data de cancelamento) são nulos por natureza: mantém, mas avisa
                alerta = f"{pct_nulo:.0%} nula nas linhas brutas (evento raro? confira a taxa na base deduplicada)"
            elif vazia:
                dec, alerta = "rebaixada", f"{pct_nulo:.0%} nula"
            elif constante and c.uso not in ("chave", "snapshot"):
                dec, alerta = "rebaixada", "valor constante (sem informação)"
            if (dec == "selecionada" and c.uso in ("filtro", "segmentacao", "contexto") and distintos
                    and pd.notna(distintos) and distintos > LIM_CARD_CATEGORICA):
                alerta = f"cardinalidade alta ({int(distintos)} distintos) para uso {c.uso}"
        elif c.prioridade == OPCIONAL:
            dec = "opcional"
        linhas.append({"posicao": r["posicao"], "coluna": nome, "tipo": r["tipo"], "grupo": c.grupo, "uso": c.uso,
                       "prioridade": c.prioridade, "decisao": dec, "pct_nulo": pct_nulo, "n_distintos": distintos,
                       "alerta": alerta, "motivo_catalogo": c.motivo})
    return pd.DataFrame(linhas)


def colunas_da_base(selecao: pd.DataFrame) -> list[str]:
    return selecao.loc[selecao["decisao"] == "selecionada", "coluna"].tolist()


def comparar_cabecalho(schema: list[dict], colunas_arquivo: list[str]) -> dict:
    esperado = [r["nome"] for r in schema]
    return {
        "faltando_no_arquivo": [c for c in esperado if c not in colunas_arquivo],
        "extras_no_arquivo": [c for c in colunas_arquivo if c not in esperado],
        "mesma_ordem": [c for c in colunas_arquivo if c in esperado] == [c for c in esperado if c in colunas_arquivo],
        "n_arquivo": len(colunas_arquivo), "n_schema": len(esperado),
    }


def anexar_completude_base(selecao: pd.DataFrame, base: pd.DataFrame) -> pd.DataFrame:
    """Acrescenta `pct_nulo_base`: taxa de nulos medida na base deduplicada (1 linha por vaga)."""
    sel = selecao.copy()
    sel["pct_nulo_base"] = sel["coluna"].map(lambda c: round(float(base[c].isna().mean()), 4) if c in base else None)
    return sel
