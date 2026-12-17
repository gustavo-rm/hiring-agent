"""Estilo visual único dos gráficos (matplotlib, backend Agg): paleta, rcParams, grade e gravação de PNG."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

AZUL, LARANJA, AQUA, AZUL_ESC = "#257de0", "#f47230", "#00b894", "#1757ac"
CINZA, TEXTO, TEXTO2, GRADE = "#b6bcc6", "#191919", "#666666", "#e6e6e6"
SERIES = [AZUL, LARANJA, AQUA, AZUL_ESC]
SEQ = LinearSegmentedColormap.from_list("seq", ["#f4f8fd", "#9cc3ee", AZUL, AZUL_ESC])
DIV = LinearSegmentedColormap.from_list("div", [LARANJA, "#f2f2f2", AZUL])


def aplicar() -> None:
    """Fundo branco, texto escuro, sem bordas superior/direita (chamado ao importar)."""
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": CINZA, "axes.labelcolor": TEXTO2,
        "xtick.color": TEXTO2, "ytick.color": TEXTO2, "text.color": TEXTO, "figure.facecolor": "white",
        "axes.facecolor": "white", "savefig.facecolor": "white", "axes.spines.top": False, "axes.spines.right": False,
    })


aplicar()


def grade(ax, eixo: str = "y") -> None:
    ax.grid(axis=eixo, color=GRADE, linewidth=0.8)
    ax.set_axisbelow(True)


def salvar(fig, pasta: Path, nome: str, dpi: int = 130, **kw) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    p = pasta / nome
    fig.savefig(p, dpi=dpi, **kw)
    plt.close(fig)
    return p
