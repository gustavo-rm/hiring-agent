"""Perfil de TODAS as colunas em uma passada (streaming, memória limitada).

Para cada coluna: nulos, distintos, tamanho de texto, mín/máx/mediana, datas implausíveis,
valores inválidos para o tipo do schema e os valores mais frequentes (só colunas categóricas
e nunca de colunas pessoais).
"""
from __future__ import annotations

from typing import Callable

import numpy as np
import pandas as pd

from esco_skills.vagas.catalogo import CATALOGO, tipo_base
from esco_skills.vagas.leitura import ConjuntoHash, Formato, iterar_blocos, para_data, para_numero

TOP_MAX_DISTINTOS = 300      # acima disso a coluna deixa de ter "top valores"
TOP_EXIBIR = 8
AMOSTRA_NUM = 50_000


class _Coluna:
    def __init__(self, nome: str, tipo: str, guardar_top: bool):
        self.nome, self.tipo = nome, tipo
        self.n = self.nulos = self.brancos = 0
        self.distintos = ConjuntoHash()
        self.top: dict[str, int] | None = {} if guardar_top else None
        self.len_soma = 0
        self.len_max = 0
        self.invalidos = 0
        self.num_n = 0
        self.num_min, self.num_max = np.inf, -np.inf
        self.neg = self.zeros = 0
        self.amostra: list[np.ndarray] = []
        self.dt_min = self.dt_max = None
        self.futuras = self.antigas = 0

    def adicionar(self, s: pd.Series, hoje: pd.Timestamp) -> None:
        self.n += len(s)
        nn = s.dropna()
        self.nulos += len(s) - len(nn)
        if nn.empty:
            return
        brancos = nn.str.strip().eq("")
        self.brancos += int(brancos.sum())
        self.distintos.adicionar(nn)

        if self.top is not None:
            if self.distintos.n > TOP_MAX_DISTINTOS or self.distintos.truncado:
                self.top = None
            else:
                for v, c in nn.str.slice(0, 80).value_counts().items():
                    self.top[v] = self.top.get(v, 0) + int(c)

        if self.tipo == "texto":
            tam = nn.str.len()
            self.len_soma += int(tam.sum())
            self.len_max = max(self.len_max, int(tam.max()))
        elif self.tipo in ("inteiro", "decimal"):
            num = para_numero(nn)
            self.invalidos += int(num.isna().sum())
            v = num.dropna()
            if len(v):
                self.num_n += len(v)
                self.num_min, self.num_max = min(self.num_min, v.min()), max(self.num_max, v.max())
                self.neg += int((v < 0).sum())
                self.zeros += int((v == 0).sum())
                self.amostra.append(v.sample(min(len(v), 2000), random_state=len(self.amostra)).to_numpy())
        elif self.tipo in ("data", "timestamp"):
            d = para_data(nn)
            self.invalidos += int(d.isna().sum())
            v = d.dropna()
            if len(v):
                self.dt_min = v.min() if self.dt_min is None else min(self.dt_min, v.min())
                self.dt_max = v.max() if self.dt_max is None else max(self.dt_max, v.max())
                self.futuras += int((v > hoje + pd.Timedelta(days=1)).sum())
                self.antigas += int((v < pd.Timestamp("1990-01-01")).sum())

    def linha(self, posicao: int, tipo_schema: str, ocultar: bool) -> dict:
        n_nn = self.n - self.nulos
        amostra = np.concatenate(self.amostra)[:AMOSTRA_NUM] if self.amostra else np.array([])
        distintos = self.distintos.n
        r = {
            "posicao": posicao, "coluna": self.nome, "tipo_schema": tipo_schema, "presente_no_arquivo": True,
            "n_linhas": self.n, "n_nulos": self.nulos, "pct_nulo": round(self.nulos / self.n, 4) if self.n else None,
            "n_brancos": self.brancos,
            "n_distintos": distintos, "distintos_truncado": self.distintos.truncado,
            "pct_distintos": round(distintos / n_nn, 4) if n_nn else None,
            "constante": bool(n_nn and distintos == 1 and not self.distintos.truncado),
            "len_media": round(self.len_soma / n_nn, 1) if self.tipo == "texto" and n_nn else None,
            "len_max": self.len_max if self.tipo == "texto" else None,
            "minimo": None, "maximo": None, "mediana": None, "p95": None,
            "invalidos": self.invalidos or None, "negativos": self.neg or None, "zeros": self.zeros or None,
            "datas_futuras": self.futuras or None, "datas_antigas": self.antigas or None,
            "top_valores": None,
        }
        if self.num_n:
            r["minimo"], r["maximo"] = float(self.num_min), float(self.num_max)
            r["mediana"], r["p95"] = float(np.median(amostra)), float(np.percentile(amostra, 95))
        if self.dt_min is not None:
            r["minimo"], r["maximo"] = self.dt_min.date().isoformat(), self.dt_max.date().isoformat()
        if self.top and not ocultar:
            ordem = sorted(self.top.items(), key=lambda kv: -kv[1])[:TOP_EXIBIR]
            r["top_valores"] = "; ".join(f"{k} ({v})" for k, v in ordem)
        return r


def perfilar(path, fmt: Formato, schema: list[dict], colunas_arquivo: list[str], tamanho: int = 100_000,
             nrows: int | None = None, progresso: Callable[[int], None] | None = None) -> pd.DataFrame:
    """Perfil de todas as colunas do schema (as ausentes no arquivo aparecem com presente_no_arquivo=False)."""
    presentes = [r for r in schema if r["nome"] in colunas_arquivo]
    acc = {}
    for r in presentes:
        uso = CATALOGO[r["nome"]].uso if r["nome"] in CATALOGO else "texto"
        acc[r["nome"]] = _Coluna(r["nome"], tipo_base(r["tipo"]), guardar_top=uso != "pii" and r["nome"] != "descricao_vaga")
    hoje = pd.Timestamp.today().normalize()
    total = 0
    for bloco in iterar_blocos(path, fmt, [r["nome"] for r in presentes], tamanho, nrows):
        for nome, col in acc.items():
            col.adicionar(bloco[nome], hoje)
        total += len(bloco)
        if progresso:
            progresso(total)

    linhas = []
    for r in schema:
        nome = r["nome"]
        if nome in acc:
            oculta = nome in CATALOGO and CATALOGO[nome].uso == "pii"
            linha = acc[nome].linha(r["posicao"], r["tipo"], ocultar=oculta)
            if oculta:                      # coluna pessoal: só contagens, nunca valores
                linha["minimo"] = linha["maximo"] = None
            linhas.append(linha)
        else:
            linhas.append({"posicao": r["posicao"], "coluna": nome, "tipo_schema": r["tipo"], "presente_no_arquivo": False})
    return pd.DataFrame(linhas)
