"""Peças comuns dos relatórios HTML autocontidos (imagens embutidas em base64, sem internet)."""
from __future__ import annotations

import base64
import html
from pathlib import Path


def png_base64(caminho: str | Path) -> str:
    return base64.b64encode(Path(caminho).read_bytes()).decode()


def img_tag(caminho: str | Path | None) -> str:
    if not caminho or not Path(caminho).exists():
        return ""
    return f'<img src="data:image/png;base64,{png_base64(caminho)}" alt="{html.escape(Path(caminho).stem)}">'


def milhar(n) -> str:
    """12345 -> '12.345' (padrão brasileiro)."""
    return f"{n:,}".replace(",", ".")
