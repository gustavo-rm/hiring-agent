"""Testes offline da análise de vagas (precisam de pandas/matplotlib: uv sync --extra analise)."""
from __future__ import annotations

import csv

import pytest

pd = pytest.importorskip("pandas")
pytest.importorskip("matplotlib")

from esco_skills.vagas import catalogo, leitura
from esco_skills.vagas.perfil import grao, qualidade, selecao  # noqa: E402
from esco_skills.vagas.perfil.pipeline import Config, executar  # noqa: E402
from esco_skills.vagas.perfil.sintetico import gerar_csv  # noqa: E402

PII = ["numfunc_gestor", "funcional_recrutador_hub", "id_candidato", "nome_titular_departamento", "aprovada_por",
       "cancelada_por", "parceiro_1"]


def _schema_mini(tmp_path):
    p = tmp_path / "schema.csv"
    linhas = [("codigo_requisicao_vaga", "bigint"), ("data_referencia", "date"), ("anomesdia", "varchar"),
              ("dt_inclusao_registro", "timestamp(3)"), ("descricao_vaga", "varchar"), ("nome_titulo_vaga", "varchar"),
              ("status_people", "varchar"), ("descricao_nivel_cargo", "varchar")]
    p.write_text("posicao,nome_coluna,tipo_dado\n" + "\n".join(f"{i + 1},{n},{t}" for i, (n, t) in enumerate(linhas)),
                 encoding="utf-8")
    return p


def test_catalogo_cobre_todas_as_colunas_do_schema():
    schema = catalogo.ler_schema()
    assert len(schema) == 144
    assert catalogo.colunas_sem_decisao(schema) == []
    assert all(c.uso in catalogo.USOS for c in catalogo.CATALOGO.values())
    essenciais = {c.nome for c in catalogo.CATALOGO.values() if c.prioridade == catalogo.ESSENCIAL}
    assert {"codigo_requisicao_vaga", "descricao_vaga", "nome_titulo_vaga", "descricao_cargo_vaga",
            "descricao_nivel_cargo"} <= essenciais


def test_detecta_virgula_e_cp1252(tmp_path):
    p = tmp_path / "v.csv"
    p.write_bytes("codigo_requisicao_vaga,descricao_nivel_cargo\n1,Sênior\n2,Júnior\n".encode("cp1252"))
    fmt = leitura.detectar_formato(p)
    assert fmt.sep == "," and fmt.encoding == "cp1252"
    bloco = next(leitura.iterar_blocos(p, fmt))
    assert bloco["descricao_nivel_cargo"].tolist() == ["Sênior", "Júnior"]


def test_conversao_de_tipos_aceita_virgula_decimal_e_marca_invalidos():
    df = pd.DataFrame({"v": ["1.234,50", "10", "abc", None], "d": ["2025-01-31", "31/01/2025", "x", None]})
    out, inval = leitura.converter_tipos(df, {"v": "decimal", "d": "data"})
    assert out["v"].iloc[0] == 1234.5 and out["v"].iloc[1] == 10
    assert out["d"].iloc[0] == out["d"].iloc[1]
    assert inval == {"v": 1, "d": 1}


def test_base_usa_snapshot_mais_recente_e_recupera_texto_do_historico(tmp_path):
    csv_path = tmp_path / "v.csv"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["codigo_requisicao_vaga", "data_referencia", "anomesdia", "dt_inclusao_registro", "descricao_vaga",
                    "nome_titulo_vaga", "status_people", "descricao_nivel_cargo"])
        w.writerow([10, "2025-01-31", "20250131", "2025-01-31 03:00:00", "Texto antigo da vaga", "Analista", "Em seleção", "Pleno"])
        w.writerow([10, "2025-02-28", "20250228", "2025-02-28 03:00:00", "", "Analista", "Fechada", "Pleno"])
        w.writerow([10, "2025-02-28", "20250228", "2025-02-28 03:00:00", "", "Analista", "Fechada", "Pleno"])  # candidato extra
        w.writerow([11, "2025-02-28", "20250228", "2025-02-28 03:00:00", "Outra", "Gerente", "Aberta", "Gerente"])
    schema = catalogo.ler_schema(_schema_mini(tmp_path))
    tipos = {r["nome"]: catalogo.tipo_base(r["tipo"]) for r in schema}
    fmt = leitura.detectar_formato(csv_path)
    base, resumo = grao.construir_base(csv_path, fmt, [r["nome"] for r in schema], tipos, tamanho=2)
    assert resumo["vagas"] == 2 and resumo["linhas_lidas"] == 4
    v10 = base[base["codigo_requisicao_vaga"] == 10].iloc[0]
    assert v10["status_people"] == "Fechada"                      # snapshot mais recente manda
    assert v10["descricao_vaga"] == "Texto antigo da vaga"        # texto vazio recupera o último não vazio
    assert base["codigo_requisicao_vaga"].is_unique


def test_idioma_placeholder_e_nivel():
    assert qualidade.idioma("Experiência com Python e conhecimento de SQL para atuar com dados na área") == "pt"
    assert qualidade.idioma("Experience with Python and knowledge of SQL, you will work with our team") == "en"
    assert qualidade.idioma("") == "vazio"
    assert qualidade._placeholder("A definir") and not qualidade._placeholder("Atuar com análise de dados")
    df = pd.DataFrame({"codigo_requisicao_vaga": [1, 2], "descricao_vaga": ["x " * 30, "y"],
                       "nome_titulo_vaga": ["Analista de Dados Sênior", "Gerente"], "descricao_nivel_cargo": [None, "Gerente"]})
    out = qualidade.enriquecer(df)
    assert out["nivel_normalizado"].tolist() == ["senior", "gerente"]       # 1º inferido do título
    assert out["nivel_origem"].tolist() == ["titulo", "coluna"]


def test_selecao_nao_rebaixa_eventos_raros_mas_rebaixa_contexto_vazio():
    schema = catalogo.ler_schema()
    nomes = [r["nome"] for r in schema]
    perfil = pd.DataFrame({"coluna": nomes, "presente_no_arquivo": True, "pct_nulo": 0.0, "n_distintos": 5, "constante": False})
    perfil.loc[perfil["coluna"] == "data_cancelamento", "pct_nulo"] = 0.99
    perfil.loc[perfil["coluna"] == "nome_squad_comunidade", "pct_nulo"] = 0.99
    sel = selecao.selecionar_colunas(schema, nomes, perfil).set_index("coluna")
    assert sel.loc["data_cancelamento", "decisao"] == "selecionada"
    assert sel.loc["nome_squad_comunidade", "decisao"] == "rebaixada"
    assert sel.loc["numfunc_gestor", "decisao"] == "pii_excluida"


@pytest.mark.parametrize("rapido", [False, True])
def test_pipeline_ponta_a_ponta(tmp_path, rapido):
    csv_path = gerar_csv(tmp_path / "vagas.csv", n_vagas=120, seed=3)
    saida = tmp_path / "saida"
    r = executar(Config(arquivo=csv_path, saida=saida, silencioso=True, perfil_completo=not rapido, tamanho_bloco=1500))
    for nome in ("relatorio.html", "resumo.json", "vagas_base_selecionada.csv", "vagas_para_cruzamento.csv",
                 "tabelas/selecao_colunas.csv", "tabelas/funil_cruzamento.csv", "graficos/03_funil_cruzamento.png"):
        assert (saida / nome).exists(), nome
    base = pd.read_csv(saida / "vagas_base_selecionada.csv", sep=";", encoding="utf-8-sig")
    assert base["codigo_requisicao_vaga"].is_unique and len(base) == r["base"]["vagas"] == 120
    cruz = pd.read_csv(saida / "vagas_para_cruzamento.csv", sep=";", encoding="utf-8-sig")
    assert len(cruz) == r["vagas_aptas"] > 0
    assert {"codigo_requisicao_vaga", "descricao_vaga", "nome_titulo_vaga", "nivel_normalizado"} <= set(cruz.columns)
    # nenhuma coluna pessoal sai nas bases; confidenciais saem sem texto
    assert not set(PII) & set(base.columns) and not set(PII) & set(cruz.columns)
    assert base.loc[base["flag_confidencial"], "descricao_vaga"].isna().all()
    assert not cruz["codigo_requisicao_vaga"].isin(base.loc[base["flag_cancelada"], "codigo_requisicao_vaga"]).any()
    if not rapido:  # o perfil não pode vazar valores de colunas pessoais
        perfil = pd.read_csv(saida / "tabelas/perfil_colunas.csv", sep=";", encoding="utf-8-sig").set_index("coluna")
        for c in PII:
            assert pd.isna(perfil.loc[c, "top_valores"])


def test_pipeline_com_poucas_colunas(tmp_path):
    csv_path = gerar_csv(tmp_path / "vagas.csv", n_vagas=40, seed=5)
    df = pd.read_csv(csv_path, sep=";", dtype=str, encoding="utf-8-sig", keep_default_na=False)
    mini = df[["codigo_requisicao_vaga", "data_referencia", "descricao_vaga", "nome_titulo_vaga"]]
    mini.to_csv(tmp_path / "mini.csv", sep=",", index=False)
    r = executar(Config(arquivo=tmp_path / "mini.csv", saida=tmp_path / "s", silencioso=True))
    assert r["base"]["vagas"] == 40 and len(r["cabecalho"]["faltando_no_arquivo"]) == 140
