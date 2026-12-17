"""Gerador de base SINTÉTICA com relações conhecidas ("verdade plantada"), usado em --demo e nos testes.

Nenhum dado real. As relações plantadas permitem conferir se o pipeline as reencontra:
  * área executiva -> agrupamento: 1:1 (V = 1, deve ser marcada como redundante)
  * comunidade depende fortemente da área (V alto, não 1)
  * cancelamento: taxa base ~12%, muito maior em "Varejo" e, combinado com modelo "Consultoria", ainda maior
  * tempo para fechar: cresce com o nível (júnior < pleno < sênior < gerente)
  * texto: "Dados e IA" cita machine learning/python/nlp; anos de experiência exigidos crescem com o nível
  * deriva: nome_squad_comunidade quase sempre vazio antes de 2024-07
  * ~5% de vagas confidenciais (com descrição preenchida: nunca devem aparecer nas saídas de texto)
  * salários por nível com alguns valores absurdos (outliers)
"""
from __future__ import annotations

import numpy as np
import pandas as pd

AREAS = {
    "Tecnologia": ["python", "java", "spring", "sql", "aws", "docker", "microsservicos", "git"],
    "Dados e IA": ["python", "machine learning", "spark", "sql", "nlp", "estatistica", "airflow", "llm"],
    "Riscos": ["risco de credito", "compliance", "basileia", "estatistica", "excel", "auditoria", "sql"],
    "Varejo": ["vendas", "atendimento", "crm", "marketing", "negociacao", "relacionamento com clientes"],
    "Juridico": ["contratos", "direito", "lgpd", "contencioso", "comunicacao"],
    "Operacoes": ["excel", "sap", "controles internos", "planejamento", "six sigma", "power bi"],
}
AGRUP = {a: f"Agrupamento {a}" for a in AREAS}
COMUNIDADES = {a: [f"Comunidade {a} {i}" for i in (1, 2, 3)] for a in AREAS}
NIVEIS = ["Estagiário", "Júnior", "Pleno", "Sênior", "Especialista", "Coordenador", "Gerente"]
P_NIVEL = [.05, .17, .28, .25, .1, .08, .07]
MEDIANA_DIAS = {"Estagiário": 25, "Júnior": 35, "Pleno": 50, "Sênior": 75, "Especialista": 85, "Coordenador": 100, "Gerente": 120}
ANOS = {"Estagiário": 0, "Júnior": 1, "Pleno": 3, "Sênior": 5, "Especialista": 7, "Coordenador": 6, "Gerente": 8}
SALARIO = {"Estagiário": 2500, "Júnior": 6000, "Pleno": 9500, "Sênior": 15000, "Especialista": 19000, "Coordenador": 24000, "Gerente": 32000}
MODELOS = ["Padrão", "Consultoria", "Banco de talentos", "Indicação"]
ESTADOS = [("SP", "Sudeste", "São Paulo"), ("RJ", "Sudeste", "Rio de Janeiro"), ("MG", "Sudeste", "Belo Horizonte"),
           ("PR", "Sul", "Curitiba"), ("RS", "Sul", "Porto Alegre"), ("BA", "Nordeste", "Salvador")]
DATA_OBS = pd.Timestamp("2026-10-01")


def _descricao(rng, area: str, nivel: str, ingles: bool) -> str:
    skills = rng.choice(AREAS[area], size=int(rng.integers(3, 6)), replace=False)
    # "Dados e IA" cita ML quase sempre; as demais áreas, quase nunca
    if area == "Dados e IA" and rng.random() < .7 and "machine learning" not in skills:
        skills[0] = "machine learning"
    anos = ANOS[nivel]
    if ingles:
        return (f"<p>We are looking for a {nivel} professional in {area}. Requirements: experience with {', '.join(skills)}. "
                f"{anos} years of experience. Advanced English. Responsibilities: develop solutions, work with the team and support the business.</p>")
    exp = f"Experiência mínima de {anos} anos em {area.lower()}. " if anos and rng.random() < .8 else ""
    forma = rng.choice(["Graduação em áreas correlatas. ", "Ensino superior completo. ", "Pós-graduação ou MBA desejável. ", ""],
                       p=[.35, .3, .15, .2] if nivel not in ("Estagiário",) else [.1, .1, 0, .8])
    ing = "Inglês avançado. " if rng.random() < (.5 if area in ("Dados e IA", "Tecnologia") else .15) else ""
    soft = [f for f, pr in (("trabalhar de forma colaborativa", .4), ("acompanhar indicadores e entregas", .35),
                            ("Buscamos pessoas com proatividade", .3), ("boa comunicação", .35), ("capacidade de negociação", .15)) if rng.random() < pr]
    liderar = " Liderar equipes e gestão de pessoas." if nivel in ("Coordenador", "Gerente") and rng.random() < .8 else ""
    return (f"<p><b>Requisitos:</b> {exp}{forma}Conhecimento em {', '.join(skills)}. {ing}</p>"
            f"<p><b>Atividades:</b> atuar em projetos da área de {area}, apoiar as decisões do time. {'; '.join(soft)}.{liderar}</p>")


def gerar(n: int = 4000, semente: int = 11, com_snapshots: bool = True) -> tuple[pd.DataFrame, dict]:
    rng = np.random.default_rng(semente)
    area = rng.choice(list(AREAS), size=n, p=[.25, .15, .15, .2, .1, .15])
    nivel = rng.choice(NIVEIS, size=n, p=P_NIVEL)
    modelo = rng.choice(MODELOS, size=n, p=[.55, .2, .15, .1])
    est = rng.integers(0, len(ESTADOS), size=n)
    # criação com sazonalidade (picos em março e agosto) e crescimento
    meses = pd.period_range("2023-01", "2026-09", freq="M")
    peso = np.array([1 + .6 * (m.month in (3, 8)) + .02 * i for i, m in enumerate(meses)], dtype=float)
    mes = rng.choice(len(meses), size=n, p=peso / peso.sum())
    dia = rng.integers(0, 28, size=n)
    criacao = pd.to_datetime([meses[m].start_time + pd.Timedelta(days=int(d)) for m, d in zip(mes, dia)])

    p_cancel = np.full(n, .10)
    p_cancel[area == "Varejo"] = .30
    p_cancel[(area == "Varejo") & (modelo == "Consultoria")] = .62
    p_cancel[(area != "Varejo") & (modelo == "Consultoria")] = .14
    cancelou = rng.random(n) < p_cancel
    med = np.array([MEDIANA_DIAS[x] for x in nivel], dtype=float)
    dur_fecha = np.maximum(1, rng.lognormal(np.log(med), .55)).round()
    dur_cancela = np.maximum(1, rng.lognormal(np.log(30), .8, size=n)).round()
    dur = np.where(cancelou, dur_cancela, dur_fecha)
    fim = criacao + pd.to_timedelta(dur, unit="D")
    encerrada = fim <= DATA_OBS
    fechou_ok = encerrada & ~cancelou
    cancel_ok = encerrada & cancelou

    base_sal = np.array([SALARIO[x] for x in nivel], dtype=float) * rng.lognormal(0, .18, size=n)
    vmax = base_sal.round(-1)
    vmin = (vmax * rng.uniform(.65, .85, size=n)).round(-1)
    ruim = rng.random(n) < .004
    vmax[ruim] *= 100          # outliers de digitação

    ingles = rng.random(n) < .05
    descr = np.array([_descricao(rng, a, nv, bool(i)) for a, nv, i in zip(area, nivel, ingles)], dtype=object)
    curta = rng.random(n) < .07
    descr[curta] = rng.choice(["", "Ver descrição no sistema", "<p>A definir</p>"], size=curta.sum())
    # 12% das vagas reutilizam um modelo de texto idêntico
    modelo_txt = descr[np.flatnonzero(~curta & ~ingles)[:5]]
    reuso = (rng.random(n) < .12) & ~curta
    descr[reuso] = rng.choice(modelo_txt, size=reuso.sum())
    conf = rng.random(n) < .05

    squad_vazio = (criacao < pd.Timestamp("2024-07-01")) & (rng.random(n) < .92)
    comunidade = np.array([rng.choice(COMUNIDADES[a]) if rng.random() < .9 else rng.choice(COMUNIDADES[rng.choice(list(AREAS))]) for a in area])

    status = np.where(cancel_ok, "Cancelada", np.where(fechou_ok, "Fechada", "Em andamento"))
    idade = (DATA_OBS - criacao).days
    df = pd.DataFrame({
        "codigo_requisicao_vaga": [100000 + i for i in range(n)],  # bigint no schema
        "data_referencia": DATA_OBS.strftime("%Y-%m-%d"), "anomesdia": DATA_OBS.strftime("%Y%m%d"),
        "dt_inclusao_registro": (DATA_OBS + pd.Timedelta(hours=3)).strftime("%Y-%m-%d %H:%M:%S"),
        "origem_registro": rng.choice(["people", "hub"], size=n, p=[.8, .2]),
        "status_people": status, "status_codigo": np.where(cancel_ok, "C", np.where(fechou_ok, "F", "A")),
        "status_em_aberto": np.where(encerrada, "N", "S"),
        "status_sla_selecao": np.where(encerrada, "Encerrada", np.where(idade > 90, "Estourado", "No prazo")),
        "itau_vaga_efetiva": np.where(rng.random(n) < .85, "S", "N"),
        "recrutamento_externo": np.where(rng.random(n) < .7, "S", "N"),
        "efetivos": 1, "confidencial": np.where(conf, "S", "N"), "nome_modelo_recrutamento": modelo,
        "tipo_origem_vaga": rng.choice(["Crescimento", "Reposição"], size=n, p=[.4, .6]),
        "nome_tipo_vaga_hub": rng.choice(["Efetiva", "Temporária"], size=n, p=[.9, .1]),
        "descricao_vaga": descr,
        "nome_titulo_vaga": [f"Analista de {a.replace('Operacoes', 'Operações').replace('Juridico', 'Jurídico')} {nv}" for a, nv in zip(area, nivel)],
        "descricao_cargo_vaga": [f"Analista {a}" for a in area], "descricao_nivel_cargo": nivel,
        "complexidade_categoria": rng.choice(["Baixa", "Média", "Alta"], size=n, p=[.3, .5, .2]),
        "area_executiva_vaga": area, "nome_completo_departamento": [f"Dep. {a} {rng.integers(1, 9)}" for a in area],
        "descricao_agrupamento_executivo_departamento": [AGRUP[a] for a in area],
        "nome_comunidade": comunidade, "nome_squad_comunidade": [f"Squad {rng.integers(1, 15)}" for _ in range(n)],
        "nome_papel_comunidade": rng.choice(["Dev", "Analista", "PO", "Gestor"], size=n),
        "estado": [ESTADOS[i][0] for i in est], "regiao_brasil": [ESTADOS[i][1] for i in est], "polo_vaga": [ESTADOS[i][2] for i in est],
        "flag_vaga_pcd": np.where(rng.random(n) < .06, "S", "N"), "flag_vaga_afirmativa": np.where(rng.random(n) < .09, "S", "N"),
        "data_criacao_vaga": criacao.strftime("%Y-%m-%d"),
        "data_fechamento_vaga": pd.Series(np.where(fechou_ok, fim.strftime("%Y-%m-%d"), None)),
        "data_cancelamento": pd.Series(np.where(cancel_ok, fim.strftime("%Y-%m-%d"), None)),
        "dt_status_atual": np.where(encerrada, fim.strftime("%Y-%m-%d"), DATA_OBS.strftime("%Y-%m-%d")),
        "dias_em_aberto": np.where(encerrada, np.nan, idade), "dias_restantes_sla": np.where(encerrada, np.nan, 90 - idade),
        "valor_minimo_contratacao": vmin, "valor_maximo_contratacao": vmax,
        # coluna com PII só para provar que ela nunca é lida nem aparece nas saídas
        "aprovada_por": [f"Fulano {i}" for i in range(n)],
    })
    df.loc[squad_vazio, "nome_squad_comunidade"] = None
    for c in ("area_executiva_vaga", "estado"):
        df.loc[rng.random(n) < .01, c] = None
    # 3% dos salários ausentes
    sem_sal = rng.random(n) < .03
    df.loc[sem_sal, ["valor_minimo_contratacao", "valor_maximo_contratacao"]] = np.nan

    if com_snapshots:   # histórico: 25% das vagas aparecem também num snapshot mais antigo (com status "Em andamento")
        velho = df.sample(frac=.25, random_state=semente).copy()
        velho["data_referencia"] = "2026-06-30"
        velho["anomesdia"] = "20260630"
        velho["dt_inclusao_registro"] = "2026-06-30 03:00:00"
        velho["status_people"] = "Em andamento"
        df = pd.concat([velho, df], ignore_index=True)

    verdade = {"n_vagas": n, "taxa_cancel_base": .10, "varejo_taxa": .30, "varejo_consultoria_taxa": .62,
               "redundante": {"area_executiva_vaga", "descricao_agrupamento_executivo_departamento"},
               "mediana_dias": MEDIANA_DIAS, "confidenciais": int(conf.sum())}
    return df, verdade
