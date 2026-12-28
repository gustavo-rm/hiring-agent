"""Relatório HTML autocontido (gráficos embutidos em base64) da análise de vagas."""
from __future__ import annotations

import html
from pathlib import Path

import pandas as pd

from esco_skills.relatorios import colunas as K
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


_GRAO = ["codigo_requisicao_vaga", *K.SNAPSHOT]
_CONSISTENCIA = {
    "fechamento antes da criação": "data_fechamento_vaga, data_criacao_vaga",
    "cancelamento antes da criação": "data_cancelamento, data_criacao_vaga",
    "criação no futuro": "data_criacao_vaga",
    "dias_em_aberto negativo": "dias_em_aberto",
    "faixa salarial invertida (mín > máx)": "valor_minimo_contratacao, valor_maximo_contratacao",
    "faixa salarial zero ou negativa": "valor_minimo_contratacao, valor_maximo_contratacao",
    "status cancelada sem data_cancelamento": "status_people, data_cancelamento",
    "data_cancelamento com status não cancelado": "data_cancelamento, status_people",
    "sem nível informado nem inferível": "descricao_nivel_cargo, nome_titulo_vaga, descricao_cargo_vaga",
    "nível não reconhecido (virou 'outro')": "descricao_nivel_cargo, nome_titulo_vaga, descricao_cargo_vaga",
    "vaga repetida (mesma descrição+título+nível)": "descricao_vaga, nome_titulo_vaga, descricao_cargo_vaga, descricao_nivel_cargo",
}
# chave do gráfico (e do funil) -> colunas
_GRAFICOS = {
    "grao": _GRAO,
    "funil": ["flag_cancelada", "confidencial", "nome_titulo_vaga", "descricao_cargo_vaga", "descricao_util", "idioma_descricao"],
    "vagas_mes": ["data_criacao_vaga", "data_fechamento_vaga", "data_cancelamento"],
    "nivel": ["nivel_normalizado"],
    "status": ["status_people"],
    "titulos": ["nome_titulo_vaga"],
    "area": ["area_executiva_vaga"],
    "uf": ["estado"],
    "descricao": ["n_palavras_descricao", "nivel_normalizado"],
    "tempo": ["data_criacao_vaga", "data_fechamento_vaga", "nivel_normalizado"],
    "remuneracao": ["valor_minimo_contratacao", "valor_maximo_contratacao", "nivel_normalizado"],
    "qualidade": ["descricao_vaga"],
}


def montar(ctx: dict) -> str:
    g = ctx.get("grao") or {}
    graf: dict[str, Path] = ctx["graficos"]
    sel: pd.DataFrame = ctx["selecao"]
    alertas = ctx["alertas"]
    tabs = ctx["tabelas"]
    q = ctx["qualidade"]
    funil: pd.DataFrame = ctx["funil"]
    aptas = int(funil["vagas"].iloc[-1])
    disp = [r for r in sel.loc[sel["decisao"] != "ausente_no_arquivo", "coluna"]]

    def cols(nomes, nota=""):
        return K.linha(nomes, disp, nota)

    def figura(chave):
        if not graf.get(chave):
            return ""
        nomes = _GRAFICOS.get(chave, [])
        nota = ""
        if chave == "completude":
            nota = "Cada barra é a própria coluna cujo nome aparece no eixo."
        return _img(graf.get(chave)) + cols(nomes, nota) + E.bloco(E.PERFIL_GRAFICOS[chave])

    cards = [("linhas na tabela", f"{g.get('linhas', ctx['resumo_base']['linhas_lidas']):,}".replace(",", ".")),
             ("vagas (1 por requisição)", f"{ctx['resumo_base']['vagas']:,}".replace(",", ".")),
             ("aptas ao cruzamento", f"{aptas:,}".replace(",", ".")),
             ("descrição utilizável", f"{q['pct_descricao_util']:.0%}"),
             ("colunas selecionadas", f"{int((sel['decisao'] == 'selecionada').sum())} de {len(sel)}")]

    h = [f"<!doctype html><html lang='pt-br'><head><meta charset='utf-8'><title>Análise da tabela de vagas</title><style>{CSS}{E.CSS_EXPLICACAO}</style></head><body>",
         "<h1>Análise da tabela de vagas</h1>", f"<p class='sub'>Arquivo: {html.escape(str(ctx['arquivo']))} · gerado em {ctx['gerado_em']}</p>",
         _cards(cards), K.ESCOPO if ctx.get("escopo") else "", "<h2>1. Alertas e recomendações</h2>"]
    h += [f"<div class='alerta'>{html.escape(a)}</div>" for a in alertas] or ["<div class='ok'>Nenhum alerta.</div>"]

    h += ["<h2>2. Estrutura da tabela (o que é uma linha?)</h2>"]
    h += [f"<p>{html.escape(m)}</p>" for m in g.get("diagnostico", [])]
    h += [figura("grao")]
    if g:
        itens = pd.DataFrame([{"medida": k, "valor": v} for k, v in g.items() if not k.startswith("_") and k != "diagnostico"
                              and not isinstance(v, (dict, list))])
        h += [E.bloco(E.PERFIL_TABELAS["grao"]), _tab(itens, 40),
              cols([*_GRAO, "codigo_requisicao_posicao", "codigo_posicao", "id_candidato", "tipo_pretendente", "origem_registro"])]

    h += ["<h2>3. Seleção de colunas</h2>", "<p>Cada coluna do schema recebeu uma decisão (catálogo + perfil dos dados). "
          "Pessoais (<code>pii_excluida</code>) nunca são gravadas nos arquivos de saída.</p>",
          E.bloco(E.PERFIL_TABELAS["decisoes"]),
          _tab(sel["decisao"].value_counts().rename_axis("decisao").reset_index(name="colunas")),
          cols([], "Todas as colunas do schema e do arquivo (uma decisão por coluna)."),
          figura("completude"), "<h3>Selecionadas</h3>", E.bloco(E.PERFIL_TABELAS["selecionadas"]),
          _tab(sel[sel["decisao"].isin(["selecionada", "rebaixada"])][
              ["coluna", "uso", "prioridade", "decisao", "pct_nulo", "pct_nulo_base", "n_distintos", "alerta", "motivo_catalogo"]], 80),
          cols([], "A coluna analisada em cada linha é a indicada no campo coluna.")]

    h += ["<h2>4. Qualidade do texto</h2>", figura("qualidade"),
          "<h3>Título/cargo: qual coluna identifica melhor o cargo?</h3>", E.bloco(E.PERFIL_TABELAS["titulos"]), _tab(ctx["titulos"]),
          cols(["nome_titulo_vaga", "descricao_cargo_vaga", "nome_perfil_vaga_hub"]),
          f"<p><b>Recomendação:</b> <code>--col-cargo {html.escape(ctx['col_titulo'])}</code> ({html.escape(ctx['col_titulo_motivo'])}).</p>",
          "<h3>Descrições repetidas</h3>", E.bloco(E.PERFIL_TABELAS["repetidas"]), _tab(ctx["repetidas"], 10), cols(["descricao_vaga"]), "<h3>Níveis não reconhecidos</h3>", E.bloco(E.PERFIL_TABELAS["niveis"]), _tab(ctx["niveis_nao_rec"], 15), cols(["descricao_nivel_cargo"])]

    h += ["<h2>5. Funil até o cruzamento</h2>", figura("funil"), E.bloco(E.PERFIL_TABELAS["funil"]), _tab(funil), cols(_GRAFICOS["funil"])]

    h += ["<h2>6. Panorama das vagas</h2>"]
    for k in ("nivel", "vagas_mes", "status", "titulos", "area", "uf", "descricao", "tempo", "remuneracao"):
        if graf.get(k):
            h += [figura(k)]

    h += ["<h2>7. Consistência e redundância</h2>", E.bloco(E.PERFIL_TABELAS["consistencia"]), _tab(ctx["consistencia"].assign(colunas_utilizadas=ctx["consistencia"]["verificacao"].map(_CONSISTENCIA))
                                                        if len(ctx["consistencia"]) else ctx["consistencia"]),
          cols([], "As colunas de cada verificação estão no campo colunas_utilizadas."),
          "<h3>Colunas selecionadas que repetem informação</h3>", E.bloco(E.PERFIL_TABELAS["redundancias"]), _tab(ctx["redundancias"], 40),
          cols([], "Os pares comparados são os indicados em coluna_a e coluna_b.")]

    h += ["<h2>8. Próximo passo: extrair skills</h2>", "<p>A base limpa está em <code>vagas_para_cruzamento.csv</code>:</p>",
          f"<pre>{html.escape(ctx['comando_proximo'])}</pre>", "<h2>Outras tabelas</h2>",
          "<p>" + ", ".join(f"<code>{html.escape(k)}.csv</code>" for k in sorted(tabs)) + "</p>", "</body></html>"]
    return "\n".join(h)
