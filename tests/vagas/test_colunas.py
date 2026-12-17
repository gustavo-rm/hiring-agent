"""A análise avançada deriva as colunas do catálogo (fonte única) — nada de lista duplicada."""
from __future__ import annotations

import pytest

from esco_skills.vagas import catalogo
from esco_skills.vagas.analise import config as C

PII = ["aprovada_por", "cancelada_por", "id_candidato", "parceiro_1", "parceiro_2", "parceiro_3",
       "funcional_recrutador_hub", "nome_pessoa_indicacao_vaga_hub"]


def test_colunas_usadas_sao_as_45_do_catalogo():
    assert len(C.COLUNAS_USADAS) == 45 and len(set(C.COLUNAS_USADAS)) == 45
    esperado = {c.nome for c in catalogo.CATALOGO.values() if c.prioridade <= catalogo.RECOMENDADA and c.uso != "pii"}
    assert set(C.COLUNAS_USADAS) == esperado
    assert C.CHAVE in C.COLUNAS_USADAS


@pytest.mark.parametrize("coluna", PII)
def test_nenhuma_coluna_pessoal_e_lida(coluna):
    assert coluna not in C.COLUNAS_USADAS


def test_nivel_e_texto_tem_fonte_unica():
    from esco_skills.core import niveis, texto
    assert C.NIVEL_ORDEM is niveis.LEVEL_ORDER
    assert texto.detectar_idioma("a empresa busca pessoas com experiencia em dados para as atividades da vaga e os requisitos") == "pt"
    assert texto.detectar_idioma("") == "vazio"
