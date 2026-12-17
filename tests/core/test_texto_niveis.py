from esco_skills.core.niveis import level_sort_key, normalize_level, strip_level_terms
from esco_skills.core.texto import detectar_idioma, normalize, stem, tokenize


def test_normalize_e_tokenize():
    assert normalize("Análise de Dados") == "analise de dados"
    assert tokenize("C++ e Node.js") == ["c++", "e", "node.js"]
    assert stem("c++") == "c++"


def test_idioma():
    assert detectar_idioma("") == "vazio"
    assert detectar_idioma("we are looking for a team with experience and the ability to work with data and the business") == "en"


def test_niveis():
    assert normalize_level("Analista Sênior") == "senior"
    assert normalize_level("Coordenador Sênior") == "coordenador"
    assert normalize_level(None) == "nao_informado"
    assert strip_level_terms("Analista de Sistemas Pl II") == "analista de sistemas"
    assert level_sort_key("junior") < level_sort_key("pleno") < level_sort_key("gerente")
