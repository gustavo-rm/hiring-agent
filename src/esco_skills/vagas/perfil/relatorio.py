"""Relatório HTML autocontido (gráficos embutidos em base64) da análise de vagas."""
from __future__ import annotations

import html
from pathlib import Path

import pandas as pd

from esco_skills.relatorios import explicacoes as E
from esco_skills.relatorios.html import img_tag

CSS = """
body{font-family:Segoe UI,Arial,sans-serif;color:#191919;max-width:1100px;margin:24px auto;padding:0 18px;line-height:1.45}
h1{font-size:26px;margin-bottom:4px} h2{font-size:19px;margin-top:38px;border-bottom:2px solid #e6e6e6;padding-bottom:6px}
.sub{color:#666;margin-top:0} .cards{display:flex;flex-wrap:wrap;gap:12px;margin:18px 0}
.card{border:1px solid #e0e0e0;border-radius:8px;padding:10px 16px;min-width:150px}
.card b{display:block;font-size:22px;color:#1757ac} .card span{font-size:12px;color:#666}
table.tab{border-collapse:collapse;font-size:12.5px;margin:10px 0 18px;width:100%}
.tab th{background:#f4f6f9;text-align:left;padding:5px 8px;border-bottom:2px solid #d8dde5}
.tab td{padding:4px 8px;border-bottom:1px solid #eee;vertical-align:top;max-width:380px;word-break:break-word}
.alerta{background:#fff7e6;border-left:4px solid #f4a600;padding:8px 12px;margin:6px 0}
.ok{background:#eef8f0;border-left:4px solid #0a8a23;padding:8px 12px;margin:6px 0}
img{max-width:100%;margin:8px 0 18px;border:1px solid #eee} code{background:#f2f2f2;padding:1px 5px;border-radius:4px}
pre{background:#f6f8fa;padding:12px;border-radius:6px;overflow:auto}
"""


_img = img_tag


def _tab(df: pd.DataFrame | None, max_linhas: int = 25) -> str:
    if df is None or len(df) == 0:
        return "<p class='sub'>(sem dados)</p>"
    extra = f"<p class='sub'>mostrando {max_linhas} de {len(df)} linhas — tabela completa em /tabelas</p>" if len(df) > max_linhas else ""
    return df.head(max_linhas).to_html(index=False, border=0, classes="tab", na_rep="", float_format=lambda x: f"{x:,.4g}") + extra


def _cards(itens: list[tuple[str, str]]) -> str:
    return "<div class='cards'>" + "".join(f"<div class='card'><b>{html.escape(v)}</b><span>{html.escape(k)}</span></div>" for k, v in itens) + "</div>"


def montar(ctx: dict) -> str:
    g = ctx.get("grao") or {}
    graf: dict[str, Path] = ctx["graficos"]
    sel: pd.DataFrame = ctx["selecao"]
    alertas = ctx["alertas"]
    tabs = ctx["tabelas"]
    q = ctx["qualidade"]
    funil: pd.DataFrame = ctx["funil"]
    aptas = int(funil["vagas"].iloc[-1])

    cards = [("linhas na tabela", f"{g.get('linhas', ctx['resumo_base']['linhas_lidas']):,}".replace(",", ".")),
             ("vagas (1 por requisição)", f"{ctx['resumo_base']['vagas']:,}".replace(",", ".")),
             ("aptas ao cruzamento", f"{aptas:,}".replace(",", ".")),
             ("descrição utilizável", f"{q['pct_descricao_util']:.0%}"),
             ("colunas selecionadas", f"{int((sel['decisao'] == 'selecionada').sum())} de {len(sel)}")]

    h = [f"<!doctype html><html lang='pt-br'><head><meta charset='utf-8'><title>Análise da tabela de vagas</title><style>{CSS}{E.CSS_EXPLICACAO}</style></head><body>",
         "<h1>Análise da tabela de vagas</h1>", f"<p class='sub'>Arquivo: {html.escape(str(ctx['arquivo']))} · gerado em {ctx['gerado_em']}</p>",
         _cards(cards), "<h2>1. Alertas e recomendações</h2>"]
    h += [f"<div class='alerta'>{html.escape(a)}</div>" for a in alertas] or ["<div class='ok'>Nenhum alerta.</div>"]

    h += ["<h2>2. Estrutura da tabela (o que é uma linha?)</h2>"]
    h += [f"<p>{html.escape(m)}</p>" for m in g.get("diagnostico", [])]
    h += [_img(graf.get("grao")), E.bloco(E.PERFIL_GRAFICOS["grao"]) if graf.get("grao") else ""]
    if g:
        itens = pd.DataFrame([{"medida": k, "valor": v} for k, v in g.items() if not k.startswith("_") and k != "diagnostico"
                              and not isinstance(v, (dict, list))])
        h += [E.bloco(E.PERFIL_TABELAS["grao"]), _tab(itens, 40)]

    h += ["<h2>3. Seleção de colunas</h2>", "<p>Cada coluna do schema recebeu uma decisão (catálogo + perfil dos dados). "
          "Pessoais (<code>pii_excluida</code>) nunca são gravadas nos arquivos de saída.</p>",
          E.bloco(E.PERFIL_TABELAS["decisoes"]),
          _tab(sel["decisao"].value_counts().rename_axis("decisao").reset_index(name="colunas")),
          _img(graf.get("completude")), E.bloco(E.PERFIL_GRAFICOS["completude"]) if graf.get("completude") else "", "<h3>Selecionadas</h3>", E.bloco(E.PERFIL_TABELAS["selecionadas"]),
          _tab(sel[sel["decisao"].isin(["selecionada", "rebaixada"])][
              ["coluna", "uso", "prioridade", "decisao", "pct_nulo", "pct_nulo_base", "n_distintos", "alerta", "motivo_catalogo"]], 80)]

    h += ["<h2>4. Qualidade do texto</h2>", _img(graf.get("qualidade")), E.bloco(E.PERFIL_GRAFICOS["qualidade"]) if graf.get("qualidade") else "",
          "<h3>Título/cargo: qual coluna usar no casamento com ocupação ESCO?</h3>", E.bloco(E.PERFIL_TABELAS["titulos"]), _tab(ctx["titulos"]),
          f"<p><b>Recomendação:</b> <code>--col-cargo {html.escape(ctx['col_titulo'])}</code> ({html.escape(ctx['col_titulo_motivo'])}).</p>",
          "<h3>Descrições repetidas</h3>", E.bloco(E.PERFIL_TABELAS["repetidas"]), _tab(ctx["repetidas"], 10), "<h3>Níveis não reconhecidos</h3>", E.bloco(E.PERFIL_TABELAS["niveis"]), _tab(ctx["niveis_nao_rec"], 15)]

    h += ["<h2>5. Funil até o cruzamento</h2>", _img(graf.get("funil")), E.bloco(E.PERFIL_GRAFICOS["funil"]) if graf.get("funil") else "", E.bloco(E.PERFIL_TABELAS["funil"]), _tab(funil)]

    h += ["<h2>6. Panorama das vagas</h2>"]
    for k in ("nivel", "vagas_mes", "status", "titulos", "area", "uf", "descricao", "tempo", "remuneracao"):
        if graf.get(k):
            h += [_img(graf.get(k)), E.bloco(E.PERFIL_GRAFICOS[k])]

    h += ["<h2>7. Consistência e redundância</h2>", E.bloco(E.PERFIL_TABELAS["consistencia"]), _tab(ctx["consistencia"]),
          "<h3>Colunas selecionadas que repetem informação</h3>", E.bloco(E.PERFIL_TABELAS["redundancias"]), _tab(ctx["redundancias"], 40)]

    h += ["<h2>8. Próximo passo: cruzar com a ESCO</h2>", "<p>A base limpa está em <code>vagas_para_cruzamento.csv</code>:</p>",
          f"<pre>{html.escape(ctx['comando_proximo'])}</pre>", "<h2>Outras tabelas</h2>",
          "<p>" + ", ".join(f"<code>{html.escape(k)}.csv</code>" for k in sorted(tabs)) + "</p>", "</body></html>"]
    return "\n".join(h)
