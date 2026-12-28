"""Linha "Colunas utilizadas" exibida abaixo de cada gráfico e tabela dos relatórios.

`linha` recebe nomes de colunas originais ou derivadas. As derivadas aparecem com as colunas da tabela
que as geraram (só as que existem no arquivo analisado). Se mudar um cálculo, atualize aqui.
"""
from __future__ import annotations

import html
from typing import Iterable

_TITULOS = ["nome_titulo_vaga", "descricao_cargo_vaga"]
_DATAS = ["data_criacao_vaga", "data_fechamento_vaga", "data_cancelamento"]
_SITUACAO = ["status_people", "data_fechamento_vaga", "data_cancelamento"]
_CORTE = ["data_referencia", "dt_status_atual", *_DATAS]
SNAPSHOT = ["data_referencia", "anomesdia", "ano_mes"]

# derivada -> (colunas de origem, como é calculada)
DERIVADAS: dict[str, tuple[list[str], str]] = {
    "carreira": ([*_TITULOS, "nome_perfil_vaga_hub"], "primeira dessas colunas em que a carreira é reconhecida"),
    "nivel_normalizado": (["descricao_nivel_cargo", *_TITULOS], "nível da coluna de nível; se ela não informar, do título ou cargo"),
    "situacao": (_SITUACAO, "cancelada, fechada ou aberta"),
    "flag_cancelada": (["data_cancelamento", "status_people"], "data de cancelamento preenchida ou status com 'cancel'"),
    "cargo_base": (_TITULOS, "título (ou o cargo, se não houver título) sem o termo de nível"),
    "n_palavras_descricao": (["descricao_vaga"], "palavras após remover HTML"),
    "faixa_palavras": (["descricao_vaga"], "faixa de tamanho da descrição"),
    "descricao_util": (["descricao_vaga"], "mínimo de palavras e não ser texto genérico"),
    "idioma_descricao": (["descricao_vaga"], "idioma identificado no texto"),
    "anos_exp": (["descricao_vaga"], "anos de experiência citados no texto"),
    "trimestre_criacao": (["data_criacao_vaga"], "trimestre da criação"),
    "dias_ate_fechar": (["data_criacao_vaga", *_SITUACAO], "fechamento menos criação, só vagas fechadas"),
    "duracao": ([*_DATAS, "status_people", *_CORTE], "dias da criação até fechar, cancelar ou a data de corte"),
    "idade_aberta": (["data_criacao_vaga", "dias_em_aberto", *_CORTE, "status_people"], "dias em aberto até a data de corte"),
    "sla_estourado": (["dias_restantes_sla"], "dias restantes de SLA negativos"),
}


def linha(colunas: Iterable[str], disponiveis: Iterable[str] | None = None, nota: str = "") -> str:
    existe = None if disponiveis is None else set(disponiveis)
    partes = []
    for nome in dict.fromkeys(colunas):
        if nome in DERIVADAS:
            origem, como = DERIVADAS[nome]
            origem = [c for c in dict.fromkeys(origem) if existe is None or c in existe]
            cods = ", ".join(f"<code>{html.escape(c)}</code>" for c in origem)
            partes.append(f"<code>{nome}</code> (calculada de {cods}: {html.escape(como)})")
        elif existe is None or nome in existe:
            partes.append(f"<code>{html.escape(str(nome))}</code>")
    if not partes and not nota:
        return ""
    texto = "; ".join(partes)
    if nota:
        texto += (". " if texto else "") + html.escape(nota)
    return f"<p class='colunas'><b>Colunas utilizadas:</b> {texto}</p>"


ESCOPO = linha(["confidencial", "indicador_vaga_indicacao_hub", "nome_pessoa_indicacao_vaga_hub", "data_criacao_vaga",
                "nivel_normalizado", "carreira"],
               nota="Esses filtros do escopo valem para as análises deste relatório que usam 1 linha por vaga.")
