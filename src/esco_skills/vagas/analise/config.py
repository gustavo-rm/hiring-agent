"""Configuração e listas de colunas da análise avançada (a base vem de `vagas.perfil`; nível/texto vêm de `core`)."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from esco_skills.core.niveis import LEVEL_ORDER
from esco_skills.vagas.catalogo import CATALOGO, RECOMENDADA

# ---- colunas (as selecionadas pela 1ª análise, vindas do catálogo)
CHAVE = "codigo_requisicao_vaga"
DESCRICAO, TITULO, CARGO, NIVEL = "descricao_vaga", "nome_titulo_vaga", "descricao_cargo_vaga", "descricao_nivel_cargo"
CRIACAO, FECHAMENTO, CANCELAMENTO = "data_criacao_vaga", "data_fechamento_vaga", "data_cancelamento"
SNAPSHOT_COLS = ["data_referencia", "anomesdia", "dt_inclusao_registro"]

# 1ª análise: prioridades 1 e 2 do catálogo, exceto colunas pessoais (uso "pii")
COLUNAS_USADAS = [c.nome for c in CATALOGO.values() if c.prioridade <= RECOMENDADA and c.uso != "pii"]
COLUNAS_DATA = {CRIACAO, FECHAMENTO, CANCELAMENTO, "dt_status_atual", "data_referencia", "dt_inclusao_registro", "snapshot_usado"}
COLUNAS_NUM = {"dias_em_aberto", "dias_restantes_sla", "valor_minimo_contratacao", "valor_maximo_contratacao",
               "numero_score_complexidade_hub", "n_palavras_descricao", "n_snapshots"}
COLUNAS_SIM_NAO = ["itau_vaga_efetiva", "recrutamento_externo", "efetivos", "confidencial", "flag_vaga_pcd",
                   "flag_vaga_afirmativa", "status_em_aberto"]

# ---- segmentos usados nos indicadores e nas associações (só entram se existirem na base)
SEGMENTOS = [
    "carreira", "nivel_normalizado", "area_executiva_vaga", "descricao_agrupamento_executivo_departamento", "nome_comunidade",
    "nome_papel_comunidade", "estado", "regiao_brasil", "polo_vaga", "nome_modelo_recrutamento", "tipo_origem_vaga",
    "nome_tipo_vaga_hub", "origem_registro", "recrutamento_externo", "itau_vaga_efetiva", "complexidade_categoria",
    "flag_vaga_pcd", "flag_vaga_afirmativa", "trimestre_criacao",
]
CATEGORICAS_ASSOCIACAO = [
    "carreira", "nivel_normalizado", "area_executiva_vaga", "descricao_agrupamento_executivo_departamento", "nome_comunidade",
    "nome_squad_comunidade", "nome_papel_comunidade", "estado", "regiao_brasil", "polo_vaga", "origem_registro",
    "nome_modelo_recrutamento", "tipo_origem_vaga", "nome_tipo_vaga_hub", "recrutamento_externo", "itau_vaga_efetiva",
    "complexidade_categoria", "flag_vaga_pcd", "flag_vaga_afirmativa", "confidencial", "status_sla_selecao",
    "idioma_descricao", "faixa_palavras", "trimestre_criacao", "situacao",
]

NIVEL_ORDEM = LEVEL_ORDER   # fonte única: esco_skills.core.niveis


@dataclass
class Config:
    arquivo: Path | None = None
    saida: Path = Path("output/analise_vagas")
    sep: str | None = None
    encoding: str | None = None
    nrows: int | None = None
    bloco: int = 200_000
    min_n: int = 30                 # tamanho mínimo de grupo para entrar em rankings/tabelas
    top_categorias: int = 12        # valores mais frequentes por coluna nas associações (resto vira "outros")
    min_palavras: int = 15          # descrição utilizável
    data_obs: str | None = None     # data de corte (aaaa-mm-dd); padrão: maior data de snapshot/evento
    sem_texto: bool = False
    sem_xlsx: bool = False
    demo: bool = False
    n_demo: int = 4000
    semente: int = 11
    silencioso: bool = False
    escopo: object | None = None    # vagas.escopo.Escopo; None = todas as vagas
    avisos: list = field(default_factory=list)

    def log(self, msg: str) -> None:
        if not self.silencioso:
            import sys
            print(msg, file=sys.stderr, flush=True)
