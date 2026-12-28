import re
from pathlib import Path

from esco_skills.vagas.analise import config as C, demo, pipeline, relatorio
from esco_skills.vagas.perfil.pipeline import Config, executar
from esco_skills.vagas.perfil.sintetico import gerar_csv


def test_todo_grafico_e_tabela_informa_colunas(tmp_path: Path):
    cfg = C.Config(saida=tmp_path / "a", demo=True, silencioso=True)
    R = pipeline.executar(cfg, demo.gerar(1500, 11)[0])
    pipeline.gravar(R, cfg)
    html = relatorio.gerar(R, cfg).read_text(encoding="utf-8")
    figuras = re.findall(r"<div class='fig'>(.*?)<p><b>O que mostra|<div class='fig'>(.*?)</div>", html, re.S)
    assert figuras and all("Colunas utilizadas" in a + b for a, b in figuras)
    assert html.count("<table>") <= html.count("Colunas utilizadas")

    executar(Config(arquivo=gerar_csv(tmp_path / "s.csv", 300), saida=tmp_path / "p", silencioso=True))
    perfil = (tmp_path / "p" / "relatorio.html").read_text(encoding="utf-8")
    assert perfil.count("<img") + perfil.count("<table") <= perfil.count("Colunas utilizadas")
