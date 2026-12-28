"""Ligação com o modelo: recebe um prompt (texto) e devolve a resposta (texto).

Para ligar o modelo interno, implemente `ClienteEmpresa.enviar`. Nada mais no projeto precisa mudar.
Se preferir outra classe, rode com  --cliente pacote.modulo:NomeDaClasse
"""
from __future__ import annotations

import importlib
import json
from abc import ABC, abstractmethod


class ClienteLLM(ABC):
    nome = "base"    # entra na chave do cache: mude ao trocar de modelo

    @abstractmethod
    def enviar(self, prompt: str) -> str:
        """Envia o prompt e devolve o texto da resposta. Em falha, levante uma exceção."""


class ClienteEmpresa(ClienteLLM):
    nome = "modelo-interno"

    def enviar(self, prompt: str) -> str:
        # TODO: chamar a API interna (URL, autenticação e formato a confirmar com o time de treinamento).
        # Leia credenciais de variáveis de ambiente, nunca do código.
        raise NotImplementedError("ClienteEmpresa ainda não está ligado à API interna (ver llm/cliente.py).")


class ClienteSimulado(ClienteLLM):
    """Não é um modelo: marca termos de uma lista curta. Serve para testar o fluxo de ponta a ponta."""

    nome = "simulado"
    TERMOS = ("Python", "SQL", "Java", "Spark", "AWS", "Power BI", "Excel", "Scrum")

    def enviar(self, prompt: str) -> str:
        texto = prompt.rsplit("<vaga>", 1)[-1].split("</vaga>")[0]
        achados = [{"nome": t, "categoria": "ferramenta", "obrigatoria": True, "evidencia": t}
                   for t in self.TERMOS if t.lower() in texto.lower()]
        return json.dumps({"skills": achados}, ensure_ascii=False)


def criar_cliente(nome: str) -> ClienteLLM:
    """'empresa' | 'simulado' | 'pacote.modulo:Classe'."""
    atalhos = {"empresa": ClienteEmpresa, "simulado": ClienteSimulado}
    if nome in atalhos:
        return atalhos[nome]()
    modulo, _, classe = nome.partition(":")
    if not classe:
        raise ValueError(f"Cliente desconhecido: {nome!r}. Use empresa, simulado ou modulo:Classe.")
    return getattr(importlib.import_module(modulo), classe)()
