import pytest

from esco_skills.llm.cliente import ClienteEmpresa, ClienteLLM, ClienteSimulado
from esco_skills.llm.extrator import ExtratorSkills, RespostaInvalida, interpretar


def test_interpretar_valida_evidencia_e_repetidas():
    r = '```json\n{"skills":[{"nome":"SQL","evidencia":"domínio de SQL"},{"nome":"sql"},{"nome":"Rust","evidencia":"Rust"}]}\n```'
    s = interpretar(r, "Exigimos domínio de SQL")
    assert [(x.nome, x.evidencia_no_texto) for x in s] == [("SQL", True), ("Rust", False)]
    with pytest.raises(RespostaInvalida):
        interpretar("não sei", "x")


def test_nova_tentativa_e_cache(tmp_path):
    class Instavel(ClienteLLM):
        chamadas = 0

        def enviar(self, prompt):
            self.chamadas += 1
            return "erro" if self.chamadas == 1 else '{"skills":[{"nome":"Python","evidencia":"Python"}]}'

    c = Instavel()
    cache = tmp_path / "c.jsonl"
    assert ExtratorSkills(c, cache, espera=0).extrair("Python")[0].nome == "Python"
    assert ExtratorSkills(c, cache, espera=0).extrair("Python")[0].nome == "Python"
    assert c.chamadas == 2


def test_clientes():
    assert ExtratorSkills(ClienteSimulado()).extrair("Vaga com Spark e AWS")
    with pytest.raises(NotImplementedError):
        ExtratorSkills(ClienteEmpresa()).extrair("Python")
