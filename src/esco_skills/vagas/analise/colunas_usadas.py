"""Quais colunas alimentam cada gráfico e tabela da análise avançada."""
from __future__ import annotations

from esco_skills.relatorios import colunas as K

from . import config as C
from .graficos import selecionar_lift

_DATAS = [C.CRIACAO, C.FECHAMENTO, C.CANCELAMENTO]
_TEXTO = ["descricao_vaga", "descricao_util", "confidencial"]
_DESFECHOS = {    # desfecho -> colunas que o definem
    "cancelada": ["situacao"], "lenta": ["dias_ate_fechar"], "sla_estourado": ["sla_estourado"], "desc_inutil": ["descricao_util"],
}
CONSISTENCIA = {    # regra -> colunas (mostradas na própria tabela)
    "sem data de criação": "data_criacao_vaga",
    "fechamento antes da criação": "data_fechamento_vaga, data_criacao_vaga",
    "cancelamento antes da criação": "data_cancelamento, data_criacao_vaga",
    "criação anterior a 2000": "data_criacao_vaga",
    "fechamento E cancelamento preenchidos": "data_fechamento_vaga, data_cancelamento",
    "status 'fechada' sem data de fechamento": "status_people, data_fechamento_vaga",
    "status 'cancelada' sem data de cancelamento": "status_people, data_cancelamento",
    "dias_em_aberto negativo": "dias_em_aberto",
    "dias_em_aberto difere >30 dias da idade calculada (vagas abertas)": "dias_em_aberto, data_criacao_vaga",
    "faixa salarial com mínimo > máximo": "valor_minimo_contratacao, valor_maximo_contratacao",
    "faixa salarial com valor zero ou negativo": "valor_minimo_contratacao, valor_maximo_contratacao",
    "duração impossível (negativa ou nula)": "data_criacao_vaga, data_fechamento_vaga, data_cancelamento",
}
_GRAFICOS = {    # prefixo do arquivo -> colunas fixas
    "01_situacao": ["situacao"],
    "02_fluxo_mensal": [*_DATAS, "situacao"],
    "03_backlog": [*_DATAS, "situacao"],
    "04_cif_geral": ["duracao"],
    "05_cif_por_nivel": ["duracao", "nivel_normalizado"],
    "06_cif_por_area": ["duracao", "area_executiva_vaga"],
    "07_dias_por_nivel": ["dias_ate_fechar", "nivel_normalizado"],
    "13_salario_por_nivel": ["valor_maximo_contratacao", "nivel_normalizado"],
    "13b_pareto_cargos": ["cargo_base"],
    "14_prevalencia_skills": [*_TEXTO, "nivel_normalizado"],
    "14b_prevalencia_por_area": [*_TEXTO, "area_executiva_vaga"],
    "15_coocorrencia_skills": _TEXTO,
    "16_anos_experiencia": ["anos_exp", "nivel_normalizado", "confidencial"],
    "18_sazonalidade": [C.CRIACAO],
    "19_tamanho_descricao": ["n_palavras_descricao", "descricao_util"],
    "20_coorte_trimestral": ["trimestre_criacao", "duracao"],
    "21_idade_abertas": ["idade_aberta", "situacao", "nivel_normalizado"],
}
_INDICADORES = ["situacao", "duracao", "descricao_util", "anos_exp", "sla_estourado"]


class Colunas:
    def __init__(self, R: dict, cfg: C.Config):
        self.R, self.cfg = R, cfg
        self.disp = R["meta"].get("colunas_usadas", [])
        self.assoc = R.get("assoc") or {}

    def _linha(self, nomes, nota: str = "") -> str:
        return K.linha(nomes, self.disp, nota)

    def _categoricas(self) -> list[str]:
        cats = self.assoc.get("cats")
        return list(cats.columns) if cats is not None else []

    def _candidatas(self) -> list[str]:
        fora = {"situacao", *(self.assoc.get("dominadas") or {})}
        return [c for c in self._categoricas() if c not in fora]

    def _citadas(self, textos) -> list[str]:
        junto = " | ".join(map(str, textos))
        return [c for c in self._categoricas() if f"{c} = " in junto or f"{c}=" in junto]

    def indicadores(self) -> str:
        return self._linha(_INDICADORES, "Base dos cartões e das frases automáticas; cada frase cita a coluna quando depende de uma.")

    def grafico(self, arquivo: str) -> str:
        nome = arquivo.removesuffix(".png")
        if nome.startswith("08_cancelamento_"):
            sufixo = nome.split("_", 3)[-1]
            col = next((c for c in C.SEGMENTOS if c[:28] == sufixo), sufixo)
            return self._linha([col, "situacao"])
        if nome.startswith("09_matriz_cramer"):
            return self._linha(self._categoricas())
        if nome.startswith("10_associacao"):
            nomes, desf = [], []
            for d, rank in (self.assoc.get("desfecho_rank") or {}).items():
                if rank is not None and len(rank):
                    nomes += list(rank["coluna"].head(6))
                    desf += _DESFECHOS.get(d, [])
            return self._linha([*desf, *nomes])
        if nome.startswith("11_lift_"):
            d = nome.removeprefix("11_lift_")
            cat = self.assoc["desfecho_cat"][d]
            return self._linha([*_DESFECHOS.get(d, []), *selecionar_lift(cat, float(cat["taxa_base"].iat[0]))["coluna"]])
        if nome.startswith("12_regras_"):
            d = nome.removeprefix("12_regras_")
            r = self.assoc["desfecho_regras"][d]
            top = r[r["direcao"] == "aumenta"].head(10)
            return self._linha([*_DESFECHOS.get(d, []), *self._citadas(top["antecedente"])])
        if nome.startswith("12b_spearman"):
            return self._linha(list(self.assoc["spearman"].columns))
        if nome.startswith("17_completude"):
            return self._linha([C.CRIACAO], "Cada linha do mapa é a própria coluna cujo nome aparece no eixo.")
        fixas = _GRAFICOS.get(nome)
        return self._linha(fixas) if fixas else ""

    def tabela(self, nome: str, n: int) -> str:
        tab = self.R["tabelas"][nome].head(n)
        if nome.startswith("kpi_por_"):
            return self._linha([nome.removeprefix("kpi_por_"), "situacao", "dias_ate_fechar", "idade_aberta", "sla_estourado",
                                "n_palavras_descricao", "descricao_util", "anos_exp", "valor_minimo_contratacao", "valor_maximo_contratacao"])
        if nome == "tempo_por_nivel":
            return self._linha(["nivel_normalizado", "duracao"])
        if nome == "coorte_trimestral":
            return self._linha(["trimestre_criacao", "duracao"])
        if nome == "cramer_pares":
            return self._linha([*tab["coluna_a"], *tab["coluna_b"]])
        if nome == "colunas_redundantes":
            return self._linha([*tab["coluna_descartada"], *tab["mantida_no_lugar"]])
        if nome in ("desfecho_cancelada_regras", "desfecho_lenta_regras"):
            d = nome.split("_")[1]
            return self._linha([*_DESFECHOS[d], *self._citadas(tab["antecedente"])])
        if nome == "regras_associacao_pares":
            return self._linha(self._citadas([*tab["se"], *tab["entao"]]))
        if nome == "skills_geral":
            return self._linha(_TEXTO)
        if nome == "experiencia_formacao_por_nivel":
            return self._linha([*_TEXTO, "anos_exp", "nivel_normalizado"])
        if nome == "termos_distintivos_por_nivel":
            return self._linha([*_TEXTO, "nivel_normalizado"])
        if nome == "termos_titulo_por_nivel":
            return self._linha(["nome_titulo_vaga", "nivel_normalizado"])
        if nome == "consistencia":
            return self._linha([], "As colunas de cada verificação estão no campo colunas_utilizadas.")
        if nome == "outliers":
            return self._linha(list(tab["variavel"]))
        if nome == "deriva_completude":
            return self._linha([C.CRIACAO, *tab["coluna"]])
        if nome == "salario_inversoes":
            return self._linha(["valor_maximo_contratacao", "nivel_normalizado"])
        if nome == "concentracao_cargo_base":
            return self._linha(["cargo_base"])
        return ""
