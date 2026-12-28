import pandas as pd
import pytest

from esco_skills.vagas.escopo import aplicar, classificar_carreira


@pytest.mark.parametrize("titulo,esperado", [
    ("Engenharia de TI Pl", "eng_ti"), ("Eng. de Software Sr", "eng_ti"), ("Software Engineer", "eng_ti"),
    ("Analista de Engenharia de TI", "eng_ti"), ("Anl Dados e Analytics Jr", "anl_dados_analytics"),
    ("Analista de BI", "anl_dados_analytics"), ("Analista de Negócios e Dados", "anl_dados_analytics"),
    ("Anl. Produtos Digitais", "anl_produtos_digitais"), ("Product Analyst", "anl_produtos_digitais"),
    ("Anl Planejamento Financeiro", "anl_planejamento"), ("ANL CIENCIA DE DADOS III", "anl_ciencia_dados"),
    ("Eng Dados", "eng_dados"), ("Senior Data Engineer", "eng_dados"), ("Pessoa Engenheira de Dados", "eng_dados"),
    ("Eng. Analytics", "eng_analytics"), ("Analytics Engineer", "eng_analytics"),
    ("Cientista de Dados Pleno", "cientista_dados"), ("Data Scientist", "cientista_dados"),
    ("Analista de Proteção de Dados", None), ("Analista de Crédito", None), ("Gerente de Agência", None),
    ("Engenheiro Civil", None),
])
def test_carreiras(titulo, esperado):
    assert classificar_carreira(titulo) == esperado


def _base(**kw):
    vaga = {"nome_titulo_vaga": "Eng Dados", "descricao_cargo_vaga": "", "descricao_nivel_cargo": "Pleno",
            "data_criacao_vaga": "2025-03-01", "confidencial": "N", "indicador_vaga_indicacao_hub": "N",
            "nome_pessoa_indicacao_vaga_hub": None}
    return {**vaga, **kw}


def test_filtros():
    linhas = [_base(), _base(confidencial="S"), _base(indicador_vaga_indicacao_hub="Sim"),
              _base(nome_pessoa_indicacao_vaga_hub="Fulano"), _base(data_criacao_vaga="2024-12-31"),
              _base(descricao_nivel_cargo="Especialista"),
              _base(descricao_nivel_cargo="Analista", nome_titulo_vaga="Eng Dados Jr", data_criacao_vaga="2026-01-02")]
    out, tabelas, _ = aplicar(pd.DataFrame(linhas))
    assert len(out) == 2 and set(out["carreira"]) == {"Engenharia de Dados"}
    assert "nome_pessoa_indicacao_vaga_hub" not in out
    assert tabelas["escopo_funil"]["removidas_na_etapa"].tolist() == [0, 1, 2, 1, 1, 0]


def test_sem_coluna_de_filtro_para():
    with pytest.raises(ValueError):
        aplicar(pd.DataFrame([_base()]).drop(columns="confidencial"))
