"""Escopo do estudo: quais vagas entram na análise e na extração de skills.

Regras (todas aplicadas sobre a base com 1 linha por vaga):
  1. não confidencial
  2. sem indicação
  3. criada em um dos anos do escopo (2025 e 2026)
  4. nível júnior, pleno ou sênior
  5. carreira reconhecida no título, no cargo ou no perfil da vaga

Para ajustar as variações de nomes, edite ABREVIACOES e CARREIRAS. A tabela `titulos` devolvida por
`aplicar` mostra o que entrou e o que ficou de fora: é por ela que se descobre variação faltando.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

from esco_skills.core.niveis import normalize_level
from esco_skills.core.texto import normalize
from esco_skills.vagas.leitura import eh_sim, para_data

COL_CONFIDENCIAL = "confidencial"
COL_INDICACAO = "indicador_vaga_indicacao_hub"
COL_PESSOA_INDICACAO = "nome_pessoa_indicacao_vaga_hub"    # dado pessoal: vira flag e é descartada
COL_CRIACAO = "data_criacao_vaga"
COL_NIVEL = "descricao_nivel_cargo"
COLS_TITULO = ["nome_titulo_vaga", "descricao_cargo_vaga", "nome_perfil_vaga_hub"]    # ordem de precedência
COLUNAS_NECESSARIAS = [COL_CONFIDENCIAL, COL_INDICACAO, COL_PESSOA_INDICACAO, COL_CRIACAO, COL_NIVEL, *COLS_TITULO]

# valores que significam "sem indicação" nas colunas de indicação
_VAZIOS = {"", "n", "nao", "no", "false", "f", "0", "0.0", "-", "na", "n/a", "nao se aplica", "sem indicacao", "nan", "none"}

ABREVIACOES = {
    "anl": "analista", "anls": "analista", "anlst": "analista", "analist": "analista", "anali": "analista",
    "analyst": "analista", "an": "analista",
    "eng": "engenheiro", "engo": "engenheiro", "enga": "engenheiro", "engr": "engenheiro", "engenharia": "engenheiro",
    "engenheira": "engenheiro", "engineer": "engenheiro", "engineering": "engenheiro",
    "cien": "ciencia", "cienc": "ciencia", "cient": "cientista", "science": "ciencia", "scientist": "cientista",
    "dado": "dados", "data": "dados", "dds": "dados",
    "produto": "produtos", "prod": "produtos", "product": "produtos",
    "dig": "digital", "digit": "digital", "digitais": "digital",
    "plan": "planejamento", "planej": "planejamento", "planejto": "planejamento", "planejam": "planejamento",
    "planning": "planejamento",
    "tec": "tecnologia", "tecn": "tecnologia", "technology": "tecnologia",
}
_IGNORAR = {"de", "da", "do", "das", "dos", "e", "em", "of", "a", "o", "i", "ii", "iii", "iv",
            "junior", "jr", "jnr", "pleno", "pl", "senior", "sr", "snr", "nivel"}

_X = r"(?:\w+ ){0,2}?"    # até duas palavras no meio ("analista de negócios e dados")

# (chave, rótulo, padrões sobre o título canonizado) — a ordem define a precedência
CARREIRAS: list[tuple[str, str, list[str]]] = [
    ("eng_analytics", "Engenharia de Analytics", [rf"engenheiro {_X}analytics", r"analytics engenheiro"]),
    ("eng_dados", "Engenharia de Dados", [rf"engenheiro {_X}dados", r"dados (?:\w+ )?engenheiro"]),
    ("cientista_dados", "Cientista de Dados", [rf"cientista {_X}dados", r"dados cientista"]),
    ("anl_ciencia_dados", "Analista de Ciência de Dados", [rf"analista {_X}ciencia dados", rf"analista {_X}cientista"]),
    ("anl_produtos_digitais", "Analista de Produtos Digitais",
     [rf"analista {_X}produtos {_X}digital", rf"analista {_X}digital {_X}produtos", r"produtos (?:digital )?analista",
      r"digital produtos analista"]),
    ("anl_planejamento", "Analista de Planejamento", [rf"analista {_X}planejamento", r"planejamento analista"]),
    ("anl_dados_analytics", "Analista de Dados e Analytics",
     [rf"analista {_X}(?:dados|analytics|bi|business intelligence|mis)\b", r"(?:dados|analytics|bi) analista"]),
    ("eng_ti", "Engenharia de TI",
     [rf"engenheiro {_X}(?:ti|it|software|sistemas|tecnologia)\b", r"(?:software|ti|it|sistemas) engenheiro"]),
]
ROTULOS = {chave: rotulo for chave, rotulo, _ in CARREIRAS}
_COMPILADAS = [(chave, [re.compile(rf"\b(?:{p})\b") for p in pads])
               for chave, _, pads in CARREIRAS]
# "analista de proteção/cadastro de dados" não é carreira de dados
_FALSOS = re.compile(r"\b(?:protecao|privacidade|cadastro|digitacao) (?:\w+ )?dados\b")
_QUASE = re.compile(r"\b(?:dados|analytics|bi|produtos|planejamento|engenheiro|cientista|software|sistemas|"
                    r"tecnologia|ti|desenvolvedor\w*|developer|machine learning|ia)\b")


def canonizar(titulo: str | None) -> str:
    """'Anl. Ciência de Dados Pl' -> 'analista ciencia dados'."""
    tokens = re.findall(r"[a-z0-9]+", normalize(titulo))
    tokens = [ABREVIACOES.get(t, t) for t in tokens]
    return " ".join(t for t in tokens if t not in _IGNORAR)


def classificar_carreira(titulo: str | None) -> str | None:
    """Chave da carreira (ex.: 'eng_dados') ou None."""
    t = _FALSOS.sub(" ", canonizar(titulo))
    if not t:
        return None
    for chave, padroes in _COMPILADAS:
        if any(p.search(t) for p in padroes):
            return chave
    return None


@dataclass(frozen=True)
class Escopo:
    anos: tuple[int, ...] = (2025, 2026)
    niveis: tuple[str, ...] = ("junior", "pleno", "senior")
    carreiras: tuple[str, ...] = tuple(ROTULOS)


def _col(df: pd.DataFrame, nome: str) -> pd.Series:
    return df[nome] if nome in df else pd.Series(pd.NA, index=df.index, dtype="object")


def _indicado(s: pd.Series) -> pd.Series:
    return s.map(lambda v: isinstance(v, str) and normalize(v).strip() not in _VAZIOS).astype(bool)


def _nivel(df: pd.DataFrame) -> pd.Series:
    """Nível da coluna própria; se ela não disser o nível, procura no título/cargo."""
    nivel = _col(df, COL_NIVEL).map(lambda x: normalize_level(x if isinstance(x, str) else None))
    for c in COLS_TITULO[:2]:
        outro = _col(df, c).map(lambda x: normalize_level(x if isinstance(x, str) else None))
        usar = nivel.isin(["outro", "nao_informado"]) & ~outro.isin(["outro", "nao_informado"])
        nivel = nivel.where(~usar, outro)
    return nivel


def aplicar(base: pd.DataFrame, escopo: Escopo = Escopo()) -> tuple[pd.DataFrame, dict[str, pd.DataFrame], list[str]]:
    """Filtra a base. Devolve (base no escopo com a coluna `carreira`, tabelas de auditoria, avisos)."""
    avisos = []
    exigidas = {COL_CONFIDENCIAL: "o filtro de confidenciais", COL_CRIACAO: "o filtro de ano"}
    faltam = [f"{c} (necessária para {uso})" for c, uso in exigidas.items() if c not in base]
    if COL_INDICACAO not in base and COL_PESSOA_INDICACAO not in base:
        faltam.append(f"{COL_INDICACAO} (necessária para o filtro de indicação)")
    if faltam:    # melhor parar do que deixar passar vaga que deveria sair
        raise ValueError("Escopo não pode ser aplicado; colunas ausentes: " + "; ".join(faltam))

    df = base.copy()
    confidencial = eh_sim(_col(df, COL_CONFIDENCIAL))
    indicacao = _indicado(_col(df, COL_INDICACAO)) | _indicado(_col(df, COL_PESSOA_INDICACAO))
    criacao = _col(df, COL_CRIACAO)
    if not pd.api.types.is_datetime64_any_dtype(criacao):
        criacao = para_data(criacao)
    ano_ok = criacao.dt.year.isin(escopo.anos)
    nivel_ok = _nivel(df).isin(escopo.niveis)

    carreira = pd.Series(None, index=df.index, dtype=object)
    for c in COLS_TITULO:
        carreira = carreira.where(carreira.notna(), _col(df, c).map(
            lambda x: classificar_carreira(x if isinstance(x, str) else None)))
    carreira_ok = carreira.isin(escopo.carreiras)

    mask, linhas, anterior = pd.Series(True, index=df.index), [("Vagas (1 por requisição)", len(df), 0)], len(df)
    for nome, m in (("Não confidenciais", ~confidencial), ("Sem indicação", ~indicacao),
                    (f"Criadas em {', '.join(map(str, escopo.anos))}", ano_ok),
                    ("Júnior, pleno ou sênior", nivel_ok), ("Carreiras do escopo", carreira_ok)):
        if nome == "Carreiras do escopo":
            antes_carreira = mask.copy()
        mask = mask & m
        n = int(mask.sum())
        linhas.append((nome, n, anterior - n))
        anterior = n
    funil = pd.DataFrame(linhas, columns=["etapa", "vagas", "removidas_na_etapa"])

    # auditoria só com vagas que passaram nos demais filtros (nunca inclui título confidencial)
    aud = pd.DataFrame({c: _col(df, c)[antes_carreira].fillna("") for c in COLS_TITULO[:2]})
    aud["carreira"] = carreira.where(carreira_ok)[antes_carreira].fillna("(fora)")
    titulos = (aud.groupby(["carreira", *COLS_TITULO[:2]]).size().rename("vagas").reset_index()
               .sort_values("vagas", ascending=False))
    fora = titulos[titulos["carreira"].eq("(fora)")]
    quase = fora[fora.apply(lambda r: bool(_QUASE.search(canonizar(" ".join(r[COLS_TITULO[:2]])))), axis=1)]
    valores = pd.DataFrame(
        [(c, v, int(n)) for c in (COL_CONFIDENCIAL, COL_INDICACAO) if c in df
         for v, n in df[c].fillna("(vazio)").astype(str).value_counts().head(15).items()],
        columns=["coluna", "valor", "vagas"])

    if criacao.isna().any():
        avisos.append(f"{int(criacao.isna().sum())} vagas sem data de criação válida ficaram fora.")
    if not mask.any():
        avisos.append("Nenhuma vaga no escopo: confira escopo_funil.csv e escopo_valores_flags.csv.")

    out = df[mask].drop(columns=[COL_PESSOA_INDICACAO], errors="ignore")
    out["carreira"] = carreira[mask].map(ROTULOS)
    tabelas = {"escopo_funil": funil, "escopo_titulos": titulos, "escopo_titulos_quase": quase,
               "escopo_valores_flags": valores}
    return out.reset_index(drop=True), tabelas, avisos
