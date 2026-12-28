"""Utilitários de texto compartilhados: normalização, tokenização, radical (stem) e detecção de idioma."""
from __future__ import annotations

import re
import unicodedata

STOP = set("""
a o as os um uma uns umas de do da dos das em no na nos nas por para com sem sob sobre e ou que se ao aos
à às pelo pela pelos pelas como mais menos muito ser ter ha foi são é à entre ate até
the an of in on at by for with without and or to from as is are be been into over under per via
""".split())

TOKEN_RE = re.compile(r"[a-z0-9]+(?:[+#]+|\.[a-z0-9]+)*")
PAREN_RE = re.compile(r"\s*\([^)]*\)")

_SUFFIXES = sorted(
    ["ations", "ation", "ments", "ment", "ings", "ing", "ies", "es", "ed", "s",
     "acoes", "acao", "mentos", "mento", "idades", "idade", "ores", "or", "ar", "er", "ir", "os", "as"],
    key=len, reverse=True,
)


def normalize(text: str) -> str:
    """Minúsculas e sem acentos. Valor que não é texto (ex.: NaN de célula vazia no pandas) vira ""."""
    if not isinstance(text, str):
        return ""
    t = unicodedata.normalize("NFKD", text.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def tokenize(text: str) -> list[str]:
    return TOKEN_RE.findall(normalize(text))


def stem(tok: str) -> str:
    """Radical grosseiro (PT/EN). Termos técnicos (c++, node.js, sql) ficam intactos."""
    if not tok.isalpha():
        return tok
    for _ in range(2):  # duas passadas: developers -> developer -> develop
        if len(tok) <= 4:
            break
        for suf in _SUFFIXES:
            if tok.endswith(suf) and len(tok) - len(suf) >= 4:
                tok = tok[: -len(suf)]
                break
        else:
            break
    return tok


# ---- idioma (heurística por stopwords; precisa de pelo menos 3 ocorrências)
_STOP_IDIOMA = {
    "pt": set("de da do das dos para com em um uma que os as na no nas nos por ao aos ou se mais como sua seu suas seus "
              "experiencia conhecimento area vaga voce ter ser sobre entre atividades responsabilidades requisitos".split()),
    "en": set("the and of to in for with a an is are be will on as or you your we our experience knowledge team skills "
              "work ability strong responsibilities requirements".split()),
    "es": set("el la los las de del para con en un una que y o se su sus por como mas experiencia conocimiento equipo "
              "responsabilidades requisitos trabajo".split()),
}


def detectar_idioma(texto: str) -> str:
    """pt | en | es | indef | vazio."""
    if not texto:
        return "vazio"
    toks = re.findall(r"[a-z]+", normalize(texto))
    pontos = {k: sum(t in sw for t in toks) for k, sw in _STOP_IDIOMA.items()}
    melhor = max(pontos, key=pontos.get)
    segundo = sorted(pontos.values())[-2]
    if pontos[melhor] < 3 or pontos[melhor] < 1.3 * segundo:
        return "indef"
    return melhor
