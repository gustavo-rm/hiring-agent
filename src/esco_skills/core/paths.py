"""Caminhos do projeto, ancorados na raiz (pasta com pyproject.toml).

Sobrescreva com a variável de ambiente ESCO_HOME se rodar de fora do projeto.
"""
from __future__ import annotations

import os
from pathlib import Path


def project_root() -> Path:
    env = os.environ.get("ESCO_HOME")
    if env:
        return Path(env).resolve()
    cwd = Path.cwd().resolve()
    for d in (cwd, *cwd.parents):
        if (d / "pyproject.toml").exists():
            return d
    return cwd


ROOT = project_root()

DATA_DIR = ROOT / "data"
CATALOG_DIR = DATA_DIR / "catalog"      # skills_<lang>.json (gerado por esco-catalogo)
CACHE_DIR = DATA_DIR / "cache"          # respostas da API em disco
ESCO_DIR = DATA_DIR / "esco"            # CSVs baixados do ESCO (skills_pt.csv, occupations_pt.csv, ...)

INPUT_DIR = ROOT / "input"
VAGAS_DIR = INPUT_DIR / "vagas"         # um .txt/.md/.pdf por vaga
CURRICULO_DIR = INPUT_DIR / "curriculo"  # seu currículo (fora do git)

OUTPUT_DIR = ROOT / "output"            # CSV/JSON gerados
