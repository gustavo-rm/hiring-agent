"""Regras de dependência entre as camadas do pacote (evita o projeto virar um emaranhado de imports)."""
from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "esco_skills"

# camada -> camadas que ela PODE importar (além de si mesma e da stdlib/terceiros)
PERMITIDO = {
    "core": set(),
    "esco": {"core"},
    "vagas": {"core", "relatorios"},
    "relatorios": {"core"},
    "matching": {"core", "esco"},
    "cli": {"core", "esco", "vagas", "matching", "relatorios"},
}


def _imports(arq: Path) -> set[str]:
    achados: set[str] = set()
    for no in ast.walk(ast.parse(arq.read_text(encoding="utf-8"))):
        if isinstance(no, ast.ImportFrom) and no.module and no.module.startswith("esco_skills."):
            achados.add(no.module.split(".")[1])
        elif isinstance(no, ast.Import):
            achados.update(a.name.split(".")[1] for a in no.names if a.name.startswith("esco_skills."))
    return achados


def test_camadas_respeitam_as_dependencias():
    erros = []
    for arq in SRC.rglob("*.py"):
        camada = arq.relative_to(SRC).parts[0]
        if camada not in PERMITIDO:
            continue
        for dep in _imports(arq) - {camada}:
            if dep not in PERMITIDO[camada]:
                erros.append(f"{arq.relative_to(SRC)}: '{camada}' não pode importar '{dep}'")
    assert not erros, "\n".join(erros)


def test_nao_ha_modulos_soltos_nem_pacotes_antigos():
    topo = {p.name for p in SRC.iterdir() if not p.name.startswith("__")}
    assert topo == {"core", "esco", "matching", "vagas", "relatorios", "cli"}, topo
