"""Testes com verdade conhecida: o pipeline precisa reencontrar o que foi plantado em demo.py."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from esco_skills.vagas.analise import associacao, carga, demo, descricoes as texto, estat, pipeline, relatorio, tempo
from esco_skills.vagas.analise import config as C


@pytest.fixture(scope="module")
def dados():
    df, verdade = demo.gerar(3000, semente=5)
    return df, verdade


@pytest.fixture(scope="module")
def rodada(tmp_path_factory, dados):
    df, _ = dados
    pasta = tmp_path_factory.mktemp("saida")
    cfg = C.Config(saida=pasta, silencioso=True, demo=True)
    R = pipeline.executar(cfg, df)
    pipeline.gravar(R, cfg)
    relatorio.gerar(R, cfg)
    return R, pasta


# ---------------------------------------------------------------- estatística
def test_qui2_e_v_batem_com_scipy():
    scipy_stats = pytest.importorskip("scipy.stats")
    rng = np.random.default_rng(0)
    a = rng.choice(list("abcd"), 800)
    b = np.where(rng.random(800) < .4, a, rng.choice(list("xyz"), 800))
    tab = pd.crosstab(a, b)
    r = estat.cramers_v(tab, corrigir=False)
    chi2, p, gl, _ = scipy_stats.chi2_contingency(tab, correction=False)
    assert r["chi2"] == pytest.approx(chi2, rel=1e-9) and r["p"] == pytest.approx(p, rel=1e-6) and r["gl"] == gl
    assert r["v"] == pytest.approx(scipy_stats.contingency.association(tab, method="cramer", correction=False), rel=1e-9)


def test_kruskal_bate_com_scipy():
    scipy_stats = pytest.importorskip("scipy.stats")
    rng = np.random.default_rng(1)
    v = pd.Series(np.round(rng.lognormal(3, .6, 500)))
    g = pd.Series(rng.choice(list("abc"), 500))
    h, p = estat.kruskal(v, g)
    h2, p2 = scipy_stats.kruskal(*[v[g == k] for k in "abc"])
    assert h == pytest.approx(h2, rel=1e-9) and p == pytest.approx(p2, rel=1e-6)


def test_curva_eventos_fecha_em_um():
    dur = pd.Series([5, 10, 10, 20, 30, 40, 50, 60])
    ev = pd.Series([1, 2, 1, 1, 0, 2, 1, 0])
    c = estat.curva_eventos(dur, ev)
    ult = c.iloc[-1]
    assert ult["cif_1"] + ult["cif_2"] + ult["S"] == pytest.approx(1.0)      # incidências + sobrevivência = 1
    assert (c["cif_1"].diff().dropna() >= -1e-12).all()                       # monótona
    # sem censura nem 2ª causa, CIF = fração observada que já fechou
    c2 = estat.curva_eventos(pd.Series([1, 2, 3, 4]), pd.Series([1, 1, 1, 1]))
    assert estat.valor_em(c2, 2, "cif_1") == pytest.approx(.5)


def test_wilson_contem_proporcao():
    lo, hi = estat.wilson(30, 100)
    assert lo < .3 < hi and 0 <= lo and hi <= 1


# ---------------------------------------------------------------- carga
def test_dedup_uma_linha_por_vaga(dados, tmp_path):
    df, v = dados
    assert len(df) > v["n_vagas"]                       # a demo repete vagas em snapshots antigos
    cfg = C.Config(arquivo=tmp_path / "x.csv", silencioso=True)
    df.to_csv(cfg.arquivo, sep=";", index=False)
    base, meta = carga.ler_base(cfg)
    assert len(base) == v["n_vagas"] and base[C.CHAVE].is_unique
    assert "aprovada_por" not in base.columns           # coluna de pessoa nunca é lida
    # o snapshot mais recente vence ("Em andamento" só no antigo)
    assert (base["status_people"] == "Em andamento").sum() < len(base) * .2


def test_leitura_robusta_virgula_cp1252_decimal_e_poucas_colunas(dados, tmp_path):
    df, v = dados
    mini = df[[C.CHAVE, "data_referencia", "status_people", "data_criacao_vaga", "data_fechamento_vaga", "data_cancelamento",
               "descricao_nivel_cargo", "valor_maximo_contratacao", "area_executiva_vaga"]].copy()
    mini["valor_maximo_contratacao"] = mini["valor_maximo_contratacao"].map(lambda x: "NULL" if pd.isna(x) else f"{x:.2f}".replace(".", ","))
    mini = mini.fillna("NULL")
    arq = tmp_path / "mini.csv"
    mini.to_csv(arq, sep=",", index=False, encoding="cp1252")
    cfg = C.Config(saida=tmp_path / "o", arquivo=arq, silencioso=True, sem_xlsx=True)
    R = pipeline.executar(cfg)
    assert len(R["df"]) == v["n_vagas"]
    assert R["df"]["valor_maximo_contratacao"].median() > 1000            # vírgula decimal convertida
    assert R["kpis"]["pct_canceladas"] > 0
    assert any("não existem" in a for a in R["alertas"])                   # avisou das colunas ausentes
    assert not [e for e in R["etapas"] if not e["ok"] and "extração" in e["etapa"]]


# ---------------------------------------------------------------- verdade plantada
def test_situacao_e_duracao(rodada):
    R, _ = rodada
    df = R["df"]
    assert set(df["situacao"]) <= {"aberta", "fechada", "cancelada"}
    assert df.loc[df["situacao"] == "fechada", "dias_ate_fechar"].notna().all()
    assert (df["dias_ate_fechar"].dropna() >= 0).all()
    k = R["kpis"]
    assert k["pct_abertas"] + k["pct_fechadas"] + k["pct_canceladas"] == pytest.approx(1.0)


def test_tempo_cresce_com_o_nivel(rodada):
    R, _ = rodada
    t = R["tabelas"]["tempo_por_nivel"].set_index("nivel")["mediana_dias_para_fechar"]
    assert t["estagiario"] < t["pleno"] < t["senior"] < t["gerente"]


def test_varejo_cancela_mais_e_combinacao_aparece(rodada):
    R, _ = rodada
    cat = R["tabelas"]["desfecho_cancelada_por_categoria"]
    varejo = cat[(cat["coluna"] == "area_executiva_vaga") & (cat["categoria"] == "Varejo")].iloc[0]
    assert varejo["significativo"] and varejo["lift"] > 1.8
    regras = R["tabelas"]["desfecho_cancelada_regras"]
    combo = regras[(regras["itens"] == 2) & regras["antecedente"].str.contains("Varejo") & regras["antecedente"].str.contains("Consultoria")]
    assert len(combo) and combo["taxa"].max() > .5
    rk = R["tabelas"]["desfecho_cancelada_ranking_colunas"]
    assert rk.iloc[0]["coluna"] in ("area_executiva_vaga", "nome_comunidade")


def test_redundancia_detectada(rodada):
    R, _ = rodada
    dom = R["assoc"]["dominadas"]
    assert "descricao_agrupamento_executivo_departamento" in dom or "area_executiva_vaga" in dom      # area <-> agrupamento 1:1
    assert "polo_vaga" in dom and "regiao_brasil" in dom                                            # estado/região/polo
    m = R["assoc"]["cramer_matriz"]
    assert m.loc["area_executiva_vaga", "nome_comunidade"] > .5


def test_nao_inventa_associacao_entre_colunas_independentes(rodada):
    R, _ = rodada
    m = R["assoc"]["cramer_matriz"]
    assert m.loc["flag_vaga_pcd", "tipo_origem_vaga"] < .1
    assert m.loc["origem_registro", "complexidade_categoria"] < .1


def test_texto_skills_por_area_e_anos_por_nivel(rodada):
    R, _ = rodada
    p = R["tabelas"]["skills_por_area"].set_index("termo")
    assert p.loc["machine learning", "Dados e IA"] > .5 and p.loc["machine learning", "Varejo"] < .1
    a = R["tabelas"]["experiencia_formacao_por_nivel"].set_index("nivel")["anos_mediana"]
    assert a["junior"] < a["pleno"] < a["senior"] < a["gerente"]


def test_drift_e_outliers_e_consistencia(rodada):
    R, _ = rodada
    dv = R["tabelas"]["deriva_completude"]
    assert "nome_squad_comunidade" in set(dv["coluna"])
    out = R["tabelas"]["outliers"].set_index("variavel")
    assert out.loc["valor_maximo_contratacao", "extremos"] > 0
    assert "consistencia" in R["tabelas"]


# ---------------------------------------------------------------- privacidade
def test_sem_pii_e_sem_texto_de_descricao_nas_saidas(rodada, dados):
    _, pasta = rodada
    df, _ = dados
    assert not pipeline.verificar_pii(pasta)
    corpus = ""
    for f in list(Path(pasta).rglob("*.csv")) + [Path(pasta) / "resumo.json", Path(pasta) / "relatorio_analise_avancada.html"]:
        corpus += f.read_text(encoding="utf-8-sig", errors="ignore")
    assert "Fulano" not in corpus                                          # valores da coluna de PII
    amostra = df["descricao_vaga"].dropna().iloc[10]
    assert "Atividades:" not in corpus and amostra[:60] not in corpus      # texto da descrição não é exportado


def test_confidenciais_fora_da_analise_de_texto(rodada):
    R, _ = rodada
    df = R["df"]
    conf = df["confidencial"] == "sim"
    assert conf.any()
    assert df.loc[conf, "anos_exp"].isna().all() and (df.loc[conf, "n_skills_lexico"] == 0).all()
    base = R["base_analitica"]
    assert (base.loc[base["confidencial"] == "sim", "skills_lexico"] == "").all()


def test_saidas_existem(rodada):
    _, pasta = rodada
    for nome in ("relatorio_analise_avancada.html", "resumo.json", "base_analitica_vagas.csv", "tabelas.xlsx"):
        assert (pasta / nome).exists(), nome
    assert len(list((pasta / "graficos").glob("*.png"))) >= 20
    r = json.loads((pasta / "resumo.json").read_text(encoding="utf-8"))
    assert r["achados"] and not [e for e in r["etapas"] if not e["ok"]]
