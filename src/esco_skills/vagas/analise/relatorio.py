"""Relatório HTML único (imagens embutidas): abre em qualquer navegador, sem internet."""
from __future__ import annotations

import html
from pathlib import Path

import pandas as pd

from esco_skills.relatorios import colunas as K
from esco_skills.relatorios import explicacoes as E
from esco_skills.relatorios.html import png_base64

from . import colunas_usadas
from . import config as C

CSS = """
body{font:15px/1.5 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#191919;margin:0;background:#fafbfc}
main{max-width:1080px;margin:0 auto;padding:28px 22px 80px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:20px;margin:42px 0 6px;border-bottom:2px solid #257de0;padding-bottom:4px}
h3{font-size:16px;margin:26px 0 4px}.sub{color:#666;margin:0 0 18px}
.cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px;margin:14px 0}
.card{background:#fff;border:1px solid #e6e6e6;border-radius:8px;padding:10px 12px}.card b{display:block;font-size:22px;color:#1757ac}
.card span{color:#666;font-size:12.5px}
.fig{background:#fff;border:1px solid #e6e6e6;border-radius:8px;padding:10px;margin:14px 0}.fig img{max-width:100%;height:auto;display:block;margin:auto}
.fig p{margin:6px 4px 2px;color:#666;font-size:13.5px}
table{border-collapse:collapse;font-size:12.5px;background:#fff;margin:8px 0 18px;display:block;overflow-x:auto}
th,td{border:1px solid #e6e6e6;padding:4px 8px;text-align:left;white-space:nowrap}th{background:#f1f5fb;position:sticky;top:0}
td.n{text-align:right}.alerta{background:#fff4ec;border-left:4px solid #f47230;padding:8px 12px;margin:8px 0;border-radius:4px}
.achado{background:#eef5fd;border-left:4px solid #257de0;padding:8px 12px;margin:8px 0;border-radius:4px}
details{margin:8px 0}summary{cursor:pointer;color:#1757ac}code{background:#f0f2f5;padding:1px 5px;border-radius:3px}
.nota{color:#666;font-size:13px}
"""

GLOSSARIO = [
    ("Cramér's V", "Força da associação entre duas colunas categóricas, de 0 (independentes) a 1 (uma determina a outra). Usamos a versão corrigida para viés de amostra pequena (Bergsma)."),
    ("Lift", "Quantas vezes a taxa do grupo é maior (ou menor) que a taxa geral. 1 = igual; 2 = o dobro."),
    ("IC 95% (Wilson)", "Faixa plausível para a taxa verdadeira. Se não cobre a taxa geral, a diferença é estatisticamente significativa (com muitas comparações, alguns falsos positivos são esperados)."),
    ("Incidência acumulada (Aalen-Johansen)", "Probabilidade de a vaga fechar (ou ser cancelada) até N dias, tratando vagas ainda abertas como censuradas e cancelar como risco que impede fechar. Evita o viés de olhar só vagas já encerradas."),
    ("Suporte / confiança / leverage", "Suporte: fração das vagas com os dois itens. Confiança: entre as vagas com A, fração que também tem B. Leverage: diferença entre o suporte observado e o esperado se fossem independentes."),
    ("eta² / Kruskal-Wallis", "Quanto de uma variável numérica (ex.: dias até fechar) é explicado pelos grupos de uma coluna; Kruskal testa se as distribuições diferem entre grupos sem supor normalidade."),
    ("NPMI", "Informação mútua pontual normalizada entre duas skills: de 0 (independentes) a 1 (sempre juntas)."),
    ("Termo distintivo (z)", "Log-odds com prior informativo (Monroe et al.): quanto uma palavra é mais típica do grupo do que do resto, descontando palavras raras."),
]


def _img(pasta: Path, nome: str) -> str:
    return png_base64(pasta / "graficos" / nome)


def _fmt(v) -> str:
    if isinstance(v, float):
        if v != v:
            return ""
        if abs(v) < 1 and v != 0:
            return f"{v:.3f}"
        return f"{v:,.1f}".replace(",", "X").replace(".", ",").replace("X", ".") if abs(v) < 1e5 else f"{v:,.0f}".replace(",", ".")
    return html.escape(str(v))


def _tabela(df: pd.DataFrame, n=15, legenda="") -> str:
    d = df.head(n)
    cab = "".join(f"<th>{html.escape(str(c))}</th>" for c in d.columns)
    linhas = "".join("<tr>" + "".join(f"<td class='{'n' if isinstance(v, (int, float)) else ''}'>{_fmt(v)}</td>" for v in r) + "</tr>"
                     for r in d.itertuples(index=False))
    cap = f"<p class='nota'>{legenda} (mostrando {len(d)} de {len(df)} linhas; tabela completa em CSV)</p>" if legenda else ""
    return f"{cap}<table><tr>{cab}</tr>{linhas}</table>"


def _cards(k: dict) -> str:
    def p(x):
        return "n/d" if x is None or x != x else f"{x * 100:.0f}%"
    def n(x):
        return f"{int(x):,}".replace(",", ".")
    itens = [("vagas únicas", n(k.get("vagas", 0))), ("fechadas", p(k.get("pct_fechadas"))), ("canceladas", p(k.get("pct_canceladas"))), ("abertas", p(k.get("pct_abertas"))),
             ("cancelam (entre encerradas)", p(k.get("pct_cancelada_entre_encerradas"))), ("fecham em ≤ 90 dias", p(k.get("prob_fechar_ate_90d"))),
             ("mediana p/ fechar (dias)", f"{k['dias_fechar_p50']:.0f}" if k.get("dias_fechar_p50") == k.get("dias_fechar_p50") and "dias_fechar_p50" in k else "n/d"),
             ("descrição utilizável", p(k.get("pct_desc_util"))), ("citam anos de experiência", p(k.get("pct_cita_anos_experiencia"))),
             ("descrições repetidas", p(k.get("pct_desc_repetida"))), ("abertas com SLA estourado", p(k.get("pct_abertas_sla_estourado")))]
    return "<div class='cards'>" + "".join(f"<div class='card'><b>{v}</b><span>{html.escape(t)}</span></div>" for t, v in itens if v != "n/d") + "</div>"


# tabelas mostradas no relatório (nome, legenda, linhas)
TABELAS_CHAVE = [
    ("Panorama", "kpi_por_nivel_normalizado", "Indicadores por nível", 12), ("Panorama", "kpi_por_area_executiva_vaga", "Indicadores por área executiva", 12),
    ("Tempo", "tempo_por_nivel", "Probabilidade de fechar/cancelar por nível", 12), ("Tempo", "coorte_trimestral", "Coortes trimestrais", 20),
    ("Associações", "cramer_pares", "Pares de colunas mais associados", 15), ("Associações", "colunas_redundantes", "Colunas redundantes", 20),
    ("Associações", "desfecho_cancelada_regras", "Regras para cancelamento", 15), ("Associações", "desfecho_lenta_regras", "Regras para vagas lentas", 10),
    ("Associações", "regras_associacao_pares", "Regras de associação entre atributos", 15),
    ("Texto", "skills_geral", "Skills mais citadas", 20), ("Texto", "experiencia_formacao_por_nivel", "Experiência e formação por nível", 12),
    ("Texto", "termos_distintivos_por_nivel", "Termos típicos de cada nível", 30), ("Texto", "termos_titulo_por_nivel", "Termos de título típicos de cada nível", 30),
    ("Qualidade", "consistencia", "Verificações de consistência", 20), ("Qualidade", "outliers", "Valores extremos", 10),
    ("Qualidade", "deriva_completude", "Colunas com mudança de preenchimento", 10), ("Qualidade", "salario_inversoes", "Inversões de faixa salarial", 10),
    ("Cargos", "concentracao_cargo_base", "Cargos mais frequentes (sem nível)", 20),
]
SECOES = ["Panorama", "Tempo", "Cancelamento", "Associações", "Cargos", "Texto", "Qualidade"]


def gerar(R, cfg: C.Config) -> Path:
    pasta = Path(cfg.saida)
    meta = R["meta"]
    p = ["<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><title>Análise avançada das vagas</title>"
         f"<style>{CSS}{E.CSS_EXPLICACAO}</style></head><body><main>",
         "<h1>Análise avançada das vagas</h1>",
         f"<p class='sub'>{meta.get('vagas', 0):,} vagas únicas a partir de {meta.get('linhas_lidas', 0):,} linhas · corte em {meta.get('data_obs', '?')} · "
         f"arquivo: {html.escape(Path(str(meta.get('arquivo', ''))).name)}</p>".replace(",", ".")]
    colunas = colunas_usadas.Colunas(R, cfg)
    p.append(_cards(R["kpis"]))
    p.append(colunas.indicadores())
    if cfg.escopo:
        p.append(K.ESCOPO)
    if R["alertas"]:
        p.append("<h2>Atenção</h2>" + "".join(f"<div class='alerta'>{html.escape(a)}</div>" for a in R["alertas"]))
    if R["achados"]:
        p.append("<h2>O que os dados mostram</h2><p class='nota'>Frases geradas automaticamente a partir dos números. Descrevem associações, não causas.</p>"
                 + "".join(f"<div class='achado'>{html.escape(a)}</div>" for a in R["achados"]))
    for sec in SECOES:
        grafs = [g for g in R["graficos"] if g[2] == sec]
        tabs = [t for t in TABELAS_CHAVE if t[0] == sec and t[1] in R["tabelas"]]
        if not grafs and not tabs:
            continue
        p.append(f"<h2>{sec}</h2>")
        for arq, titulo, _, leitura in grafs:
            p.append(f"<div class='fig'><img alt='{html.escape(titulo)}' src='data:image/png;base64,{_img(pasta, arq)}'><p>{html.escape(leitura)}</p>{colunas.grafico(arq)}{E.do_grafico_analise(arq)}</div>")
        for _, nome, leg, n in tabs:
            p.append(f"<h3>{html.escape(leg)}</h3>" + E.bloco(E.ANALISE_TABELAS.get(nome)))
            tab = R["tabelas"][nome]
            if nome == "consistencia":
                tab = tab.assign(colunas_utilizadas=tab["regra"].map(colunas_usadas.CONSISTENCIA))
            p.append(_tabela(tab, n, "Tabela") + colunas.tabela(nome, n))
    p.append("<h2>Como ler</h2>" + "".join(f"<details><summary>{html.escape(t)}</summary><p>{html.escape(d)}</p></details>" for t, d in GLOSSARIO))
    p.append("<h2>Limites desta análise</h2><ul>"
             "<li>Associação não é causa: as regras e os V mostram o que anda junto na base, não o motivo.</li>"
             "<li>Skills, anos de experiência e formação vêm de regras sobre o texto (léxico em <code>lexico.py</code>); revise e estenda antes de usar como filtro.</li>"
             "<li>Colunas de pessoas (matrículas, nomes de gestores/recrutadores, candidatos) não são lidas. Descrições de vagas confidenciais ficam fora das análises de texto.</li>"
             "<li>Colunas de diversidade (PcD, afirmativa) servem só para segmentar indicadores agregados, nunca para pontuar candidatos.</li>"
             "<li>Com muitos testes, alguns resultados 'significativos' ocorrem por acaso: priorize efeitos grandes e com n alto.</li></ul>")
    ok = [e for e in R["etapas"] if e["ok"]]
    falha = [e for e in R["etapas"] if not e["ok"]]
    p.append(f"<h2>Execução</h2><p class='nota'>{len(ok)} etapas concluídas, {len(falha)} puladas.</p>")
    if falha:
        p.append(_tabela(pd.DataFrame(falha)[["etapa", "erro"]], 50, "Etapas puladas (por coluna ausente ou erro)"))
    p.append("</main></body></html>")
    dest = pasta / "relatorio_analise_avancada.html"
    dest.write_text("".join(p), encoding="utf-8")
    return dest
