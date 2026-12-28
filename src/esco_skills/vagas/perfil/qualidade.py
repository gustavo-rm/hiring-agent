"""Qualidade e prontidão da base (1 linha por vaga) para a extração de skills."""
from __future__ import annotations

import re
from itertools import combinations

import pandas as pd

from esco_skills.core.documents import clean_text
from esco_skills.core.niveis import normalize_level
from esco_skills.core.texto import detectar_idioma, normalize
from esco_skills.vagas.catalogo import COL_CARGO, COL_CHAVE, COL_DESCRICAO, COL_NIVEL, COL_TITULO
from esco_skills.vagas.leitura import eh_sim

_PLACEHOLDERS = {"a definir", "n/a", "na", "nao informado", "ver descricao", "sem descricao", "teste", "tbd", "-", "x",
                 "descricao", "vaga", "conforme descricao", "a combinar"}
RE_REQ = re.compile(r"(?i)\b(?:requisitos?|qualifica[cç][oõ]es|conhecimentos?|habilidades|compet[eê]ncias|"
                    r"pr[eé]-?requisitos|diferenciais|forma[cç][aã]o|experi[eê]ncia)\b")
RE_ATIV = re.compile(r"(?i)\b(?:responsabilidades|atividades|atribui[cç][oõ]es|o que voc[eê] vai fazer|desafios|"
                     r"principais entregas)\b")
RE_HTML = re.compile(r"<[a-zA-Z/][^>]*>")


def idioma(texto: str) -> str:
    """pt | en | es | indef (ver core.texto.detectar_idioma)."""
    return detectar_idioma(texto)


def _placeholder(t: str) -> bool:
    if not t:
        return False
    n = normalize(t).strip(" .!-_")
    return n in _PLACEHOLDERS or len(re.sub(r"\W", "", n)) < 4


def _col(df: pd.DataFrame, nome: str) -> pd.Series:
    return df[nome] if nome in df else pd.Series(pd.NA, index=df.index, dtype="object")


def enriquecer(base: pd.DataFrame, min_palavras: int = 15) -> pd.DataFrame:
    """Acrescenta colunas derivadas (qualidade do texto, nível normalizado, flags e `apta_cruzamento`)."""
    df = base.copy()
    desc = _col(df, COL_DESCRICAO)
    limpa = desc.fillna("").astype(str).map(clean_text)
    df["n_palavras_descricao"] = limpa.str.split().str.len().fillna(0).astype(int)
    df["descricao_tem_html"] = desc.fillna("").astype(str).str.contains(RE_HTML)
    df["descricao_placeholder"] = limpa.map(_placeholder)
    df["idioma_descricao"] = limpa.map(idioma)
    df["descricao_tem_requisitos"] = limpa.str.contains(RE_REQ)
    df["descricao_tem_atividades"] = limpa.str.contains(RE_ATIV)
    df["descricao_util"] = (df["n_palavras_descricao"] >= min_palavras) & ~df["descricao_placeholder"]
    df["_descricao_chave"] = pd.util.hash_pandas_object(limpa.str.lower(), index=False).where(limpa.ne(""))

    nivel = _col(df, COL_NIVEL).map(lambda x: normalize_level(x if isinstance(x, str) else None))
    do_titulo = _col(df, COL_TITULO).fillna(_col(df, COL_CARGO)).map(
        lambda x: normalize_level(x if isinstance(x, str) else None))
    usar_titulo = nivel.isin(["nao_informado", "outro"]) & ~do_titulo.isin(["outro", "nao_informado"])
    df["nivel_normalizado"] = nivel.where(~usar_titulo, do_titulo)
    df["nivel_origem"] = usar_titulo.map({True: "titulo", False: "coluna"})

    status = _col(df, "status_people").astype("string").str.lower()
    df["flag_cancelada"] = _col(df, "data_cancelamento").notna() | status.str.contains("cancel", na=False)
    df["flag_confidencial"] = eh_sim(_col(df, "confidencial"))
    df["tem_titulo"] = _col(df, COL_TITULO).notna() | _col(df, COL_CARGO).notna()
    df["idioma_ok"] = df["idioma_descricao"].isin(["pt", "en", "es", "indef"])    # o LLM lê os três
    df["apta_cruzamento"] = (~df["flag_cancelada"] & ~df["flag_confidencial"] & df["tem_titulo"]
                             & df["descricao_util"] & df["idioma_ok"])
    return df


def funil(df: pd.DataFrame) -> pd.DataFrame:
    etapas = [
        ("Vagas (1 por requisição)", pd.Series(True, index=df.index)),
        ("Não canceladas", ~df["flag_cancelada"]),
        ("Não confidenciais", ~df["flag_confidencial"]),
        ("Com título/cargo", df["tem_titulo"]),
        ("Descrição utilizável", df["descricao_util"]),
        ("Descrição em pt, en ou es", df["idioma_ok"]),
    ]
    mask, linhas, anterior = pd.Series(True, index=df.index), [], len(df)
    for nome, m in etapas:
        mask = mask & m
        n = int(mask.sum())
        linhas.append({"etapa": nome, "vagas": n, "pct_do_total": round(n / len(df), 4) if len(df) else None,
                       "perdidas_na_etapa": anterior - n})
        anterior = n
    return pd.DataFrame(linhas)


def qualidade_texto(df: pd.DataFrame, min_palavras: int) -> tuple[dict, pd.DataFrame]:
    n = len(df)
    desc = _col(df, COL_DESCRICAO)
    vazia = desc.isna() | df["n_palavras_descricao"].eq(0)
    curta = ~vazia & ~df["descricao_util"] & ~df["descricao_placeholder"]
    com = df.loc[~vazia]
    chaves = df["_descricao_chave"].dropna()
    rep = chaves.value_counts()
    top = []
    if len(rep) and rep.iloc[0] > 1:
        amostra = df.assign(_t=_col(df, COL_DESCRICAO).fillna("").astype(str).map(clean_text).str.slice(0, 120))
        for h, c in rep[rep > 1].head(10).items():
            top.append({"vagas_com_mesmo_texto": int(c), "inicio_do_texto": amostra.loc[df["_descricao_chave"] == h, "_t"].iloc[0]})
    pct = lambda x: round(float(x) / n, 4) if n else None
    m = {
        "vagas": n, "min_palavras": min_palavras,
        "pct_descricao_vazia": pct(vazia.sum()), "pct_descricao_placeholder": pct(df["descricao_placeholder"].sum()),
        "pct_descricao_curta": pct(curta.sum()), "pct_descricao_util": pct(df["descricao_util"].sum()),
        "palavras_p10": float(com["n_palavras_descricao"].quantile(0.10)) if len(com) else None,
        "palavras_mediana": float(com["n_palavras_descricao"].median()) if len(com) else None,
        "palavras_p90": float(com["n_palavras_descricao"].quantile(0.90)) if len(com) else None,
        "pct_com_html": pct(df["descricao_tem_html"].sum()),
        "idiomas": df["idioma_descricao"].value_counts().to_dict(),
        "pct_com_secao_requisitos": pct(df["descricao_tem_requisitos"].sum()),
        "pct_com_secao_atividades": pct(df["descricao_tem_atividades"].sum()),
        "descricoes_distintas": int(chaves.nunique()),
        "pct_vagas_com_descricao_repetida": pct(int(chaves.map(rep).gt(1).sum())) if len(chaves) else None,
    }
    return m, pd.DataFrame(top)


def comparar_titulos(df: pd.DataFrame) -> pd.DataFrame:
    linhas = []
    for c in (COL_TITULO, COL_CARGO, "nome_perfil_vaga_hub"):
        if c not in df:
            continue
        s = df[c].dropna()
        linhas.append({"coluna": c, "preenchimento": round(len(s) / len(df), 4) if len(df) else None,
                       "distintos": int(s.nunique()), "pct_distintos": round(s.nunique() / len(s), 4) if len(s) else None,
                       "tamanho_medio": round(float(s.str.len().mean()), 1) if len(s) else None,
                       "pct_com_termo_de_nivel": round(float(s.map(lambda x: normalize_level(x) not in ("outro", "nao_informado")).mean()), 4) if len(s) else None})
    out = pd.DataFrame(linhas)
    if COL_TITULO in df and COL_CARGO in df:
        ambos = df[[COL_TITULO, COL_CARGO]].dropna()
        if len(ambos):
            igual = (ambos[COL_TITULO].str.lower().str.strip() == ambos[COL_CARGO].str.lower().str.strip()).mean()
            out.attrs["pct_titulo_igual_cargo"] = round(float(igual), 4)
    return out


def recomendar_coluna_titulo(cmp: pd.DataFrame) -> tuple[str, str]:
    """Qual coluna usar como título para identificar o cargo."""
    c = cmp.set_index("coluna")
    if COL_TITULO not in c.index:
        return COL_CARGO, "só existe descricao_cargo_vaga"
    if COL_CARGO not in c.index:
        return COL_TITULO, "só existe nome_titulo_vaga"
    t, g = c.loc[COL_TITULO], c.loc[COL_CARGO]
    if t["preenchimento"] >= 0.9 * g["preenchimento"] and t["distintos"] >= g["distintos"]:
        return COL_TITULO, (f"mais específico ({int(t['distintos'])} distintos vs {int(g['distintos'])}) e bem preenchido "
                            f"({t['preenchimento']:.0%})")
    return COL_CARGO, (f"mais preenchido ({g['preenchimento']:.0%} vs {t['preenchimento']:.0%}) ou com mais variedade "
                       f"({int(g['distintos'])} vs {int(t['distintos'])} distintos)")


def consistencia(df: pd.DataFrame) -> pd.DataFrame:
    n = len(df)
    checks: list[tuple[str, pd.Series, str]] = []

    def tem(*cols):
        return all(c in df for c in cols)

    if tem("data_fechamento_vaga", "data_criacao_vaga"):
        checks.append(("fechamento antes da criação", df["data_fechamento_vaga"] < df["data_criacao_vaga"], "datas incoerentes"))
    if tem("data_cancelamento", "data_criacao_vaga"):
        checks.append(("cancelamento antes da criação", df["data_cancelamento"] < df["data_criacao_vaga"], "datas incoerentes"))
    if tem("data_criacao_vaga"):
        checks.append(("criação no futuro", df["data_criacao_vaga"] > pd.Timestamp.today() + pd.Timedelta(days=1), "data implausível"))
    if tem("dias_em_aberto"):
        checks.append(("dias_em_aberto negativo", df["dias_em_aberto"] < 0, "métrica inválida"))
    if tem("valor_minimo_contratacao", "valor_maximo_contratacao"):
        checks.append(("faixa salarial invertida (mín > máx)", df["valor_minimo_contratacao"] > df["valor_maximo_contratacao"], "faixa inconsistente"))
        zero = (df["valor_minimo_contratacao"] <= 0) | (df["valor_maximo_contratacao"] <= 0)
        checks.append(("faixa salarial zero ou negativa", zero, "provável valor não informado"))
    if tem("status_people", "data_cancelamento"):
        st = df["status_people"].astype("string").str.lower().str.contains("cancel", na=False)
        checks.append(("status cancelada sem data_cancelamento", st & df["data_cancelamento"].isna(), "status x data"))
        checks.append(("data_cancelamento com status não cancelado", ~st & df["data_cancelamento"].notna(), "status x data"))
    if tem(COL_TITULO, COL_NIVEL):
        checks.append(("sem nível informado nem inferível", df["nivel_normalizado"].isin(["nao_informado"]), "nível ausente"))
        checks.append(("nível não reconhecido (virou 'outro')", df["nivel_normalizado"].eq("outro"), "ver valores em tabelas/niveis_nao_reconhecidos.csv"))
    chave = [c for c in (COL_TITULO, COL_CARGO, COL_NIVEL) if c in df]
    if "_descricao_chave" in df and chave:
        dup = df.duplicated(subset=["_descricao_chave", *chave], keep="first") & df["_descricao_chave"].notna()
        checks.append(("vaga repetida (mesma descrição+título+nível)", dup, "processar uma vez e replicar no cruzamento"))
    return pd.DataFrame([{"verificacao": nome, "vagas_afetadas": int(m.fillna(False).sum()),
                          "pct_base": round(float(m.fillna(False).sum()) / n, 4) if n else None, "observacao": obs}
                         for nome, m, obs in checks])


def niveis_nao_reconhecidos(df: pd.DataFrame, top: int = 30) -> pd.DataFrame:
    if COL_NIVEL not in df:
        return pd.DataFrame(columns=["valor", "vagas"])
    m = df["nivel_normalizado"].eq("outro") & df[COL_NIVEL].notna()
    return df.loc[m, COL_NIVEL].value_counts().head(top).rename_axis("valor").reset_index(name="vagas")


def redundancias(df: pd.DataFrame, colunas: list[str], max_distintos: int = 300, max_colunas: int = 30) -> pd.DataFrame:
    """Pares de colunas equivalentes (1:1) ou em que uma determina a outra: candidatas a descarte."""
    cand = [c for c in colunas if c in df and df[c].dtype != "datetime64[ns]" and 1 < df[c].nunique() <= max_distintos]
    cand = cand[:max_colunas]
    out = []
    for a, b in combinations(cand, 2):
        par = df[[a, b]].dropna().drop_duplicates()
        if len(par) < 2:
            continue
        na, nb = par[a].nunique(), par[b].nunique()
        if len(par) == na == nb:
            out.append({"coluna_a": a, "coluna_b": b, "relacao": "equivalentes (1:1)", "distintos_a": na, "distintos_b": nb})
        elif len(par) == na and na > nb:
            out.append({"coluna_a": a, "coluna_b": b, "relacao": f"{a} determina {b}", "distintos_a": na, "distintos_b": nb})
        elif len(par) == nb and nb > na:
            out.append({"coluna_a": a, "coluna_b": b, "relacao": f"{b} determina {a}", "distintos_a": na, "distintos_b": nb})
    return pd.DataFrame(out, columns=["coluna_a", "coluna_b", "relacao", "distintos_a", "distintos_b"])
