"""Leitura em blocos (CSV ou Parquet) e conversão de tipos da tabela de vagas.

Tudo é lido como TEXTO e convertido depois, coluna a coluna, conforme o schema: assim um valor
ruim vira "inválido" no relatório em vez de derrubar a leitura.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import numpy as np
import pandas as pd

from esco_skills.core.documents import decode_bytes

NULOS = ["", "null", "NULL", "Null", "None", "none", "nan", "NaN", "NA", "N/A", "n/a", "\\N"]
AMOSTRA_BYTES = 256 * 1024


@dataclass
class Formato:
    tipo: str            # "csv" | "parquet"
    sep: str = ","
    encoding: str = "utf-8-sig"


def detectar_formato(path: str | Path, sep: str | None = None, encoding: str | None = None) -> Formato:
    p = Path(path)
    if p.suffix.lower() in (".parquet", ".pq"):
        return Formato("parquet")
    with open(p, "rb") as f:
        raw = f.read(AMOSTRA_BYTES)
    corte = raw.rfind(b"\n")                 # evita cortar um caractere multibyte ao meio
    amostra = raw[:corte] if corte > 0 else raw
    if encoding:
        enc = encoding
        texto = amostra.decode(enc, errors="replace")
    else:
        texto, enc = decode_bytes(amostra)
    if sep is None:
        cab = texto.splitlines()[0] if texto else ""
        sep = max(",;\t|", key=cab.count)    # o cabeçalho não tem texto livre: é o mais confiável
    return Formato("csv", sep=sep, encoding="utf-8-sig" if enc.startswith("utf-8") else enc)


def ler_cabecalho(path: str | Path, fmt: Formato) -> list[str]:
    if fmt.tipo == "parquet":
        import pyarrow.parquet as pq
        return list(pq.ParquetFile(path).schema_arrow.names)
    cab = pd.read_csv(path, sep=fmt.sep, encoding=fmt.encoding, encoding_errors="replace", nrows=0, dtype=str)
    return [str(c).strip() for c in cab.columns]


def iterar_blocos(path: str | Path, fmt: Formato, colunas: list[str] | None = None,
                  tamanho: int = 100_000, nrows: int | None = None) -> Iterator[pd.DataFrame]:
    """Gera DataFrames de texto (NaN nos nulos) com no máximo `tamanho` linhas cada."""
    restante = nrows
    if colunas is not None:      # ignora colunas que não existem no arquivo (usecols/columns falhariam)
        existentes = set(ler_cabecalho(path, fmt))
        colunas = [c for c in colunas if c in existentes]
    if fmt.tipo == "parquet":
        import pyarrow.parquet as pq
        for lote in pq.ParquetFile(path).iter_batches(batch_size=tamanho, columns=colunas):
            df = lote.to_pandas()
            for c in df.columns:
                s = df[c]
                df[c] = s.where(s.isna(), s.astype(str))
            if restante is not None:
                df = df.head(restante)
                restante -= len(df)
            if len(df):
                yield df
            if restante is not None and restante <= 0:
                return
        return

    leitor = pd.read_csv(
        path, sep=fmt.sep, encoding=fmt.encoding, encoding_errors="replace", dtype=str,
        usecols=colunas, na_values=NULOS, keep_default_na=False, chunksize=tamanho,
        on_bad_lines="warn", skipinitialspace=False,
    )
    for df in leitor:
        df.columns = [str(c).strip() for c in df.columns]
        if restante is not None:
            df = df.head(restante)
            restante -= len(df)
        if len(df):
            yield df
        if restante is not None and restante <= 0:
            return


# --------------------------------------------------------------------------- conversão de tipos
def para_data(s: pd.Series) -> pd.Series:
    """Texto -> datetime64 (ISO8601; tenta dd/mm/aaaa e aaaammdd nos que sobrarem). Inválido -> NaT."""
    out = pd.to_datetime(s, format="ISO8601", errors="coerce")
    falta = out.isna() & s.notna()
    if falta.any():
        resto = s[falta]
        alt = pd.to_datetime(resto, format="%d/%m/%Y", errors="coerce")
        alt = alt.fillna(pd.to_datetime(resto, format="%Y%m%d", errors="coerce"))
        out = out.where(~falta, alt.reindex(out.index))
    if getattr(out.dt, "tz", None) is not None:
        out = out.dt.tz_localize(None)
    return out


def para_numero(s: pd.Series) -> pd.Series:
    """Texto -> float. Aceita vírgula decimal ('1.234,56' e '1234,5'). Inválido -> NaN."""
    out = pd.to_numeric(s, errors="coerce")
    falta = out.isna() & s.notna()
    if falta.any():
        alt = s[falta].str.strip().str.replace(r"[R$\s]", "", regex=True)
        alt = alt.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
        out = out.where(~falta, pd.to_numeric(alt, errors="coerce").reindex(out.index))
    return out


def converter_tipos(df: pd.DataFrame, tipos: dict[str, str]) -> tuple[pd.DataFrame, dict[str, int]]:
    """Converte as colunas conforme `tipos` (coluna -> data|timestamp|inteiro|decimal|texto).

    Devolve (df, invalidos) com a contagem de valores não nulos que não puderam ser convertidos.
    """
    df = df.copy()
    invalidos: dict[str, int] = {}
    for c in df.columns:
        t = tipos.get(c, "texto")
        if t in ("data", "timestamp"):
            novo = para_data(df[c])
        elif t in ("inteiro", "decimal"):
            novo = para_numero(df[c])
        else:
            continue
        ruim = int((novo.isna() & df[c].notna()).sum())
        if ruim:
            invalidos[c] = ruim
        df[c] = novo
    return df, invalidos


def eh_sim(s: pd.Series) -> pd.Series:
    """True para S/Sim/Y/Yes/True/1 (qualquer caixa/acento). NaN -> False."""
    v = s.astype("string").str.strip().str.lower().str.replace("ã", "a", regex=False)
    return v.isin(["s", "sim", "y", "yes", "true", "t", "1", "x"]).fillna(False).astype(bool)


class ConjuntoHash:
    """Conta valores distintos de forma compacta (hash de 64 bits) com teto de memória."""

    def __init__(self, teto: int = 200_000):
        self.teto = teto
        self.valores = np.empty(0, dtype=np.uint64)
        self.truncado = False

    def adicionar(self, obj: pd.Series | pd.DataFrame) -> None:
        if self.truncado or len(obj) == 0:
            return
        h = pd.util.hash_pandas_object(obj, index=False).to_numpy()
        self.valores = np.union1d(self.valores, np.unique(h))
        if len(self.valores) > self.teto:
            self.truncado = True

    @property
    def n(self) -> int:
        return len(self.valores)


def normalizar_texto(s: str) -> str:
    return re.sub(r"\s+", " ", s.lower()).strip()
