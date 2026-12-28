"""Catálogo curado das 144 colunas da tabela de vagas.

Cada coluna recebe uma decisão explícita (papel na análise e na extração de skills) baseada no
NOME e no TIPO — o perfil dos dados (`perfil.py`) confirma ou rebaixa a decisão depois.

Prioridade
  1 essencial     entra sempre (chave, texto e nível usados no cruzamento)
  2 recomendada   contexto, filtros de escopo, segmentação e métricas para a análise
  3 opcional      só entra com --nivel-selecao 3
  9 descartar     redundante, código técnico ou baixo valor
  (pessoais)      uso="pii": nunca são gravadas em nenhum arquivo de saída

Uso
  chave | snapshot | texto | nivel | contexto | filtro | segmentacao | metrica | pii | descartar
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path


ESSENCIAL, RECOMENDADA, OPCIONAL, DESCARTAR = 1, 2, 3, 9
USOS = ("chave", "snapshot", "texto", "nivel", "contexto", "filtro", "segmentacao", "metrica", "pii", "descartar")
SCHEMA_PADRAO = Path(__file__).resolve().parent / "schema" / "colunas_tabela_vagas.csv"  # dado do pacote (vai no wheel)

# colunas de referência usadas pelo pipeline
COL_CHAVE = "codigo_requisicao_vaga"
COL_DESCRICAO = "descricao_vaga"
COL_TITULO = "nome_titulo_vaga"
COL_CARGO = "descricao_cargo_vaga"
COL_NIVEL = "descricao_nivel_cargo"
COL_SNAP_DATA = "data_referencia"
COL_SNAP_DIA = "anomesdia"
COL_SNAP_MES = "ano_mes"
COL_INCLUSAO = "dt_inclusao_registro"
COL_CANDIDATO = "id_candidato"


@dataclass(frozen=True)
class Coluna:
    nome: str
    grupo: str
    uso: str
    prioridade: int
    motivo: str


# (nome, grupo, uso, prioridade, motivo)
_BASE: list[tuple[str, str, str, int, str]] = [
    # --- identificação e snapshot
    ("data_referencia", "snapshot", "snapshot", 1, "data do snapshot: escolhe a versão mais recente de cada vaga"),
    ("ano_mes", "snapshot", "snapshot", 3, "redundante com data_referencia; fallback p/ série mensal"),
    ("origem_registro", "snapshot", "filtro", 2, "sistema de origem; pode mudar o formato da descrição"),
    ("codigo_requisicao_vaga", "identificacao", "chave", 1, "chave da vaga: deduplicação e id no cruzamento"),
    ("posicao_expandida", "identificacao", "segmentacao", 3, "indica expansão de posição"),
    ("codigo_requisicao_posicao", "identificacao", "chave", 3, "requisição x posição: ajuda a entender o grão"),
    ("codigo_posicao", "identificacao", "chave", 3, "posição orçamentária; ajuda a entender o grão"),
    ("codigo_estabelecimento_vaga", "local", "descartar", 9, "código técnico; cidade/estado já cobrem o local"),
    # --- status e ciclo de vida
    ("status_people", "status", "filtro", 2, "status da vaga: separa canceladas/abertas/fechadas"),
    ("status_codigo", "status", "filtro", 2, "código do status (apoia status_people)"),
    ("dt_status_atual", "prazo", "metrica", 2, "data do status atual"),
    ("itau_vaga_efetiva", "escopo", "filtro", 2, "vaga efetiva x outros vínculos"),
    ("valor_minimo_contratacao", "remuneracao", "metrica", 2, "faixa salarial: apoia nível; não entra no matching"),
    ("valor_maximo_contratacao", "remuneracao", "metrica", 2, "faixa salarial: apoia nível; não entra no matching"),
    ("descricao_vaga", "texto", "texto", 1, "TEXTO PRINCIPAL: de onde saem as skills (LLM)"),
    ("data_criacao_vaga", "prazo", "metrica", 2, "série temporal e tempo de preenchimento"),
    ("dt_inclusao_registro", "snapshot", "snapshot", 2, "desempata snapshots no mesmo dia"),
    ("dt_primeira_aprov", "prazo", "metrica", 3, "marco do fluxo de aprovação"),
    ("dt_ultima_aprov", "prazo", "metrica", 3, "marco do fluxo de aprovação"),
    ("dt_status_090", "prazo", "metrica", 3, "marco do status 090"),
    ("dt_envio_link", "prazo", "metrica", 3, "marco de envio de link"),
    ("data_fechamento_vaga", "prazo", "metrica", 2, "tempo até fechar a vaga"),
    ("data_cancelamento", "status", "filtro", 2, "vagas canceladas saem da base de cruzamento"),
    ("motivo_cancelamento", "status", "segmentacao", 3, "análise dos cancelamentos"),
    ("cancelada_por", "pessoa", "pii", 9, "pessoa que cancelou: dado pessoal"),
    ("aprovada_por", "pessoa", "pii", 9, "pessoa que aprovou: dado pessoal"),
    ("nome_modelo_recrutamento", "escopo", "filtro", 2, "modelo de recrutamento (escopo da base)"),
    ("tipo_origem_vaga", "escopo", "filtro", 2, "origem da vaga (nova, reposição...)"),
    ("desc_vaga_baldao_efetivacao", "escopo", "filtro", 3, "provável pool de efetivação: validar no perfil"),
    ("recrutamento_externo", "escopo", "filtro", 2, "vaga aberta ao mercado"),
    # --- cargo e nível (texto de matching)
    ("codigo_cargo_vaga", "cargo", "nivel", 2, "código do cargo: join com taxonomia interna"),
    ("descricao_cargo_vaga", "cargo", "texto", 1, "cargo: identifica a carreira"),
    ("nome_titulo_vaga", "cargo", "texto", 1, "título da vaga: identifica a carreira"),
    ("codigo_nivel_cargo_vaga", "cargo", "nivel", 2, "código do nível"),
    ("descricao_nivel_cargo", "cargo", "nivel", 1, "nível/senioridade: compara com o currículo"),
    ("complexidade_categoria", "cargo", "nivel", 2, "complexidade da vaga: proxy de senioridade"),
    ("efetivos", "escopo", "filtro", 2, "indicador de efetivos: checar redundância com itau_vaga_efetiva"),
    ("confidencial", "escopo", "filtro", 2, "vagas confidenciais não devem ir para o cruzamento"),
    ("pcd", "diversidade", "segmentacao", 3, "redundante com flag_vaga_pcd"),
    ("pcd_nvl", "diversidade", "segmentacao", 3, "redundante com flag_vaga_pcd"),
    ("numfunc_gestor", "pessoa", "pii", 9, "matrícula do gestor: dado pessoal"),
    ("numfunc_contratado", "pessoa", "pii", 9, "matrícula do contratado: dado pessoal"),
    # --- prazos / SLA
    ("prazo_env_link_dias", "prazo", "metrica", 3, "prazo de envio de link"),
    ("prazo_env_link_data", "prazo", "metrica", 3, "prazo de envio de link"),
    ("dias_em_aberto", "prazo", "metrica", 2, "idade da vaga"),
    ("dias_restantes_sla", "prazo", "metrica", 2, "folga do SLA"),
    ("status_em_aberto", "status", "filtro", 2, "vaga em aberto sim/não"),
    ("status_sla_selecao", "prazo", "metrica", 2, "situação do SLA de seleção"),
    ("controle_cong", "status", "filtro", 3, "controle de congelamento"),
    ("tempo_cong", "prazo", "metrica", 3, "tempo congelada"),
    # --- hub de recrutamento
    ("funcional_recrutador_hub", "pessoa", "pii", 9, "matrícula do recrutador: dado pessoal"),
    ("nome_gerencia_responsavel_hub", "organizacao", "contexto", 3, "gerência responsável (validar se não é nome de pessoa)"),
    ("nome_pessoa_indicacao_vaga_hub", "pessoa", "pii", 9, "nome de pessoa que indicou: dado pessoal"),
    ("indicador_vaga_indicacao_hub", "escopo", "filtro", 2, "vagas com indicação ficam fora do escopo"),
    ("codigo_identificacao_perfil_vaga_hub", "cargo", "chave", 3, "código do perfil"),
    ("nome_perfil_vaga_hub", "cargo", "texto", 2, "perfil da vaga: texto curto que reforça o título"),
    ("codigo_identificacao_ponto_atencao_vaga_hub", "status", "descartar", 9, "código técnico"),
    ("nome_status_posicao_vaga_hub", "status", "filtro", 3, "status da posição no hub"),
    ("nome_ponto_atencao_hub", "status", "segmentacao", 3, "ponto de atenção operacional"),
    ("nome_agrupamento_squad_hub", "organizacao", "contexto", 3, "agrupamento de squad"),
    ("nome_motivo_suspensao_hub", "status", "segmentacao", 3, "motivo de suspensão"),
    ("nome_modelo_recrutamento_vaga_hub", "escopo", "filtro", 3, "provável duplicata de nome_modelo_recrutamento"),
    ("nome_consultoria_externa_vaga_hub", "escopo", "segmentacao", 3, "consultoria externa envolvida"),
    ("numero_score_complexidade_hub", "cargo", "nivel", 2, "score numérico de complexidade: proxy de senioridade"),
    ("nome_tipo_vaga_hub", "escopo", "filtro", 2, "tipo da vaga"),
    # --- organização
    ("cod_departamento", "organizacao", "descartar", 9, "código; duplica codigo_departamento_vaga"),
    ("codigo_departamento_vaga", "organizacao", "chave", 3, "código do departamento (join)"),
    ("area_executiva_vaga", "organizacao", "contexto", 2, "área executiva: desambigua ocupações"),
    ("departamento", "organizacao", "descartar", 9, "duplica nome_completo_departamento"),
    ("classdeptid", "organizacao", "descartar", 9, "código técnico do PeopleSoft"),
    ("codigo_empresa_vaga", "organizacao", "descartar", 9, "código; nome_empresa_departamento descreve"),
    ("nome_completo_departamento", "organizacao", "contexto", 2, "departamento: contexto da vaga"),
    ("nome_abreviado_departamento", "organizacao", "descartar", 9, "duplica nome_completo_departamento"),
    ("nome_titular_departamento", "pessoa", "pii", 9, "nome do titular: dado pessoal"),
    ("descricao_agrupamento_executivo_departamento", "organizacao", "contexto", 2, "agrupamento executivo"),
    ("nome_empresa_departamento", "organizacao", "contexto", 3, "empresa do grupo"),
    ("codigo_empresa_departamento", "organizacao", "descartar", 9, "código técnico"),
    # --- local
    ("estado", "local", "segmentacao", 2, "UF da vaga"),
    ("cidade", "local", "segmentacao", 2, "cidade da vaga"),
    ("bairro", "local", "descartar", 9, "cardinalidade alta, pouco valor"),
    ("regiao_brasil", "local", "segmentacao", 2, "região do país"),
    ("polo_vaga", "local", "segmentacao", 2, "polo/hub da vaga"),
    ("codigo_centro_custo_departamento", "organizacao", "descartar", 9, "código financeiro"),
    ("codigo_agencia_departamento", "organizacao", "descartar", 9, "código de agência"),
    # --- comunidade / squad (estrutura ágil)
    ("codigo_comunidade", "comunidade", "descartar", 9, "código; usar o nome"),
    ("nome_comunidade", "comunidade", "contexto", 2, "comunidade: contexto técnico/negócio"),
    ("codigo_squad_comunidade", "comunidade", "descartar", 9, "código; usar o nome"),
    ("nome_squad_comunidade", "comunidade", "contexto", 2, "squad: contexto técnico/negócio"),
    ("codigo_release_train_comunidade", "comunidade", "descartar", 9, "código; usar o nome"),
    ("nome_release_train_comunidade", "comunidade", "contexto", 3, "release train"),
    ("codigo_papel_comunidade", "comunidade", "descartar", 9, "código; usar o nome"),
    ("nome_papel_comunidade", "comunidade", "contexto", 2, "papel na comunidade: reforça a ocupação"),
    ("parceiro_1", "pessoa", "pii", 9, "provável nome do parceiro de RH: tratado como dado pessoal"),
    ("parceiro_2", "pessoa", "pii", 9, "provável nome do parceiro de RH: tratado como dado pessoal"),
    ("parceiro_3", "pessoa", "pii", 9, "provável nome do parceiro de RH: tratado como dado pessoal"),
    # --- diversidade (só segmentação agregada; nunca para pontuar candidatos)
    ("flag_vaga_pcd", "diversidade", "segmentacao", 2, "vaga PcD: só para recortes agregados"),
    ("flag_vaga_afirmativa", "diversidade", "segmentacao", 2, "vaga afirmativa: só para recortes agregados"),
    ("recrutamento_vaga_afirmativa", "diversidade", "segmentacao", 3, "tipo de recrutamento afirmativo"),
    ("lista_grupo_diversidade", "diversidade", "segmentacao", 3, "grupos de diversidade"),
    ("lista_vaga_afirmativa", "diversidade", "segmentacao", 3, "lista de vagas afirmativas"),
    ("lista_descricao_grupos", "diversidade", "segmentacao", 3, "descrição dos grupos"),
    ("flag_diversidade_mulheres", "diversidade", "segmentacao", 3, "flag de diversidade"),
    ("flag_diversidade_lgbt", "diversidade", "segmentacao", 3, "flag de diversidade"),
    ("flag_diversidade_geracao_40", "diversidade", "segmentacao", 3, "flag de diversidade"),
    ("flag_diversidade_negras", "diversidade", "segmentacao", 3, "flag de diversidade"),
    # --- candidato / partição
    ("id_candidato", "candidato", "pii", 9, "id do candidato: só conta distintos p/ entender o grão"),
    ("tipo_pretendente", "candidato", "segmentacao", 3, "tipo do pretendente (interno/externo): explica o grão"),
    ("anomesdia", "snapshot", "snapshot", 1, "partição diária: escolhe o snapshot mais recente"),
]


def _hierarquia() -> list[tuple[str, str, str, int, str]]:
    out = []
    for n in range(1, 13):
        out.append((f"codigo_departamento_hierarquia_{n}", "hierarquia", "descartar", 9, "código técnico da hierarquia"))
        if n <= 3:
            out.append((f"nome_completo_departamento_hierarquia_{n}", "hierarquia", "contexto", 3,
                        "topo da hierarquia organizacional (use se area_executiva_vaga for pobre)"))
        else:
            out.append((f"nome_completo_departamento_hierarquia_{n}", "hierarquia", "descartar", 9,
                        "níveis profundos: muito esparsos"))
        out.append((f"nome_titular_departamento_hierarquia_{n}", "pessoa", "pii", 9, "nome do titular: dado pessoal"))
    return out


CATALOGO: dict[str, Coluna] = {c[0]: Coluna(*c) for c in _BASE + _hierarquia()}


def ler_schema(path: str | Path | None = None) -> list[dict]:
    """Lê o CSV de schema (posicao, nome_coluna, tipo_dado) -> lista ordenada de dicts."""
    p = Path(path) if path else SCHEMA_PADRAO
    if not p.exists():
        raise FileNotFoundError(f"Schema não encontrado: {p}. Esperado um CSV com posicao,nome_coluna,tipo_dado.")
    with open(p, newline="", encoding="utf-8-sig") as f:
        rows = [{"posicao": int(r["posicao"]), "nome": r["nome_coluna"].strip(), "tipo": r["tipo_dado"].strip().lower()}
                for r in csv.DictReader(f)]
    return sorted(rows, key=lambda r: r["posicao"])


def tipo_base(tipo: str) -> str:
    """varchar->texto, bigint/integer->inteiro, double->decimal, date->data, timestamp(3)->timestamp."""
    t = tipo.lower()
    if t.startswith("timestamp"):
        return "timestamp"
    return {"varchar": "texto", "bigint": "inteiro", "integer": "inteiro", "double": "decimal", "date": "data"}.get(t, "texto")


def colunas_sem_decisao(schema: list[dict]) -> list[str]:
    """Colunas do schema que não estão no catálogo (deve ser vazio)."""
    return [r["nome"] for r in schema if r["nome"] not in CATALOGO]


def colunas_por_uso(*usos: str, ate_prioridade: int = RECOMENDADA) -> list[str]:
    return [c.nome for c in CATALOGO.values() if c.uso in usos and c.prioridade <= ate_prioridade]
