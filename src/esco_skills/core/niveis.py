"""Normalização do nível do cargo (estagiário, júnior, pleno, sênior, coordenador...)."""
from __future__ import annotations

import re

from esco_skills.core.texto import normalize, tokenize

# (nível canônico, padrão sobre o texto sem acento/minúsculo) — a ordem define a precedência
_LEVELS: list[tuple[str, re.Pattern]] = [
    (nome, re.compile(pat)) for nome, pat in [
        ("estagiario", r"\bestagi\w*|\bestagio\b|\bintern(ship)?\b"),
        ("trainee", r"\btrainee\b|\baprendiz\b"),
        # cargos de gestão têm precedência sobre senioridade ("Coordenador Sênior" -> coordenador)
        ("diretor", r"\bdiretor\w*|\bdirector\b|\bhead\b|\bvp\b|\bc-level\b|\bexecutiv\w*"),
        ("superintendente", r"\bsuperintendente\b"),
        ("gerente", r"\bgerente\b|\bmanager\b"),
        ("coordenador", r"\bcoordenador\w*|\bcoordinator\b|\bsupervisor\w*"),
        ("lider", r"\blider\b|\blead\b|\btech lead\b"),
        ("especialista", r"\bespecialista\b|\bspecialist\b|\bstaff\b|\bprincipal\b"),
        ("senior", r"\bsenior\b|\bsr\b|\bsnr\b"),
        ("pleno", r"\bpleno\b|\bpl\b|\bmid(dle)?\b"),
        ("junior", r"\bjunior\b|\bjr\b|\bjnr\b"),
    ]
]

# ordem hierárquica (para ordenar relatórios)
LEVEL_ORDER = ["estagiario", "trainee", "junior", "pleno", "senior", "especialista", "lider",
               "coordenador", "gerente", "superintendente", "diretor", "outro", "nao_informado"]

# palavras de nível que atrapalham o casamento do título com a ocupação ESCO
_LEVEL_WORDS = {
    "estagiario", "estagiaria", "estagio", "trainee", "aprendiz", "junior", "jr", "jnr", "pleno", "pl",
    "senior", "sr", "snr", "i", "ii", "iii", "iv", "v", "vi", "nivel", "intern", "mid", "middle",
}


def normalize_level(raw: str | None) -> str:
    """'Analista Sênior' -> 'senior'; vazio -> 'nao_informado'; sem correspondência -> 'outro'."""
    if not raw or not raw.strip():
        return "nao_informado"
    text = normalize(raw)
    for nome, pat in _LEVELS:
        if pat.search(text):
            return nome
    return "outro"


def strip_level_terms(title: str | None) -> str:
    """Remove termos de nível do título ('Analista de Sistemas Pl II' -> 'analista de sistemas')."""
    if not title:
        return ""
    return " ".join(t for t in tokenize(title) if t not in _LEVEL_WORDS)


def level_sort_key(level: str) -> int:
    return LEVEL_ORDER.index(level) if level in LEVEL_ORDER else len(LEVEL_ORDER)
