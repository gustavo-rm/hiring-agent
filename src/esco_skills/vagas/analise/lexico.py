"""Léxico de skills/requisitos (regex sobre texto sem acento e minúsculo) e extratores de experiência/formação.

Os termos são uma lista inicial: edite/estenda LEXICO à vontade (categoria, rótulo, regex).
"""
from __future__ import annotations

import re

from esco_skills.core.texto import normalize as sem_acento

# (categoria, rótulo exibido, regex sobre texto sem acento)
LEXICO: list[tuple[str, str, str]] = [
    # dados / tecnologia
    ("tecnologia", "python", r"\bpython\b"), ("tecnologia", "java", r"\bjava\b"), ("tecnologia", "javascript", r"\bjavascript\b|\bjs\b"),
    ("tecnologia", "typescript", r"\btypescript\b"), ("tecnologia", "c#/.net", r"(?<!\w)c#|\.net\b"), ("tecnologia", "scala", r"\bscala\b"),
    ("tecnologia", "sql", r"\bsql\b|\bpl/sql\b|\bt-sql\b"), ("tecnologia", "spark", r"\bspark\b|\bpyspark\b"),
    ("tecnologia", "hadoop", r"\bhadoop\b"), ("tecnologia", "airflow", r"\bairflow\b"), ("tecnologia", "kafka", r"\bkafka\b"),
    ("tecnologia", "docker", r"\bdocker\b"), ("tecnologia", "kubernetes", r"\bkubernetes\b|\bk8s\b"), ("tecnologia", "git", r"\bgit\b|\bgithub\b|\bgitlab\b"),
    ("tecnologia", "aws", r"\baws\b|\bamazon web services\b"), ("tecnologia", "azure", r"\bazure\b"), ("tecnologia", "gcp", r"\bgcp\b|\bgoogle cloud\b"),
    ("tecnologia", "cloud", r"\bcloud\b|\bnuvem\b"), ("tecnologia", "linux", r"\blinux\b"), ("tecnologia", "spring", r"\bspring\b"),
    ("tecnologia", "angular", r"\bangular\b"), ("tecnologia", "react", r"\breact\b"), ("tecnologia", "api/rest", r"\bapis?\b|\brest(ful)?\b"),
    ("tecnologia", "microsservicos", r"\bmicro-?s?servicos?\b|\bmicroservices?\b"), ("tecnologia", "etl", r"\betl\b|\belt\b"),
    ("tecnologia", "machine learning", r"\bmachine learning\b|\baprendizado de maquina\b|\bml\b"), ("tecnologia", "deep learning", r"\bdeep learning\b"),
    ("tecnologia", "nlp", r"\bnlp\b|\bprocessamento de linguagem natural\b"), ("tecnologia", "llm/ia generativa", r"\bllms?\b|\bia generativa\b|\bgenerative ai\b|\bgenai\b"),
    ("tecnologia", "inteligencia artificial", r"\binteligencia artificial\b|\bia\b"), ("tecnologia", "estatistica", r"\bestatistic\w*"),
    ("tecnologia", "big data", r"\bbig data\b"), ("tecnologia", "devops/ci-cd", r"\bdevops\b|\bci/cd\b|\bcicd\b|\bjenkins\b"),
    ("tecnologia", "seguranca da informacao", r"\bseguranca da informacao\b|\bcyber\w*|\bsiem\b|\bpentest\b|\biso ?27001\b"),
    ("tecnologia", "power bi", r"\bpower ?bi\b"), ("tecnologia", "tableau", r"\btableau\b"), ("tecnologia", "excel", r"\bexcel\b"),
    ("tecnologia", "vba", r"\bvba\b|\bmacros?\b"), ("tecnologia", "sap/erp", r"\bsap\b|\berp\b|\boracle\b"),
    ("tecnologia", "bi/dashboards", r"\bbi\b|\bdashboards?\b|\bindicadores\b|\bkpis?\b"),
    # métodos
    ("metodos", "scrum/agil", r"\bscrum\b|\bagil\b|\bageis\b|\bagile\b|\bkanban\b|\bsafe\b"), ("metodos", "jira", r"\bjira\b|\bconfluence\b"),
    ("metodos", "gestao de projetos", r"\bgestao de projetos\b|\bpmo\b|\bpmp\b|\bproject management\b"), ("metodos", "itil", r"\bitil\b"),
    ("metodos", "lean/six sigma", r"\blean\b|\bsix sigma\b"), ("metodos", "design/ux", r"\bux\b|\bui\b|\bfigma\b|\bdesign system\b|\bprototipa\w*"),
    # negócio / finanças
    ("negocio", "credito", r"\bcredito\b|\bcreditos\b"), ("negocio", "risco", r"\brisco\w*"), ("negocio", "compliance", r"\bcompliance\b|\bconformidade\b"),
    ("negocio", "auditoria", r"\bauditoria\b|\bauditor\w*"), ("negocio", "controles internos", r"\bcontroles? internos?\b"),
    ("negocio", "contabilidade", r"\bcontabil\w*|\bconciliacao\b|\bbalanco\b"), ("negocio", "tributos", r"\btribut\w*|\bfiscal\b|\bimpostos?\b"),
    ("negocio", "tesouraria/cambio", r"\btesouraria\b|\bcambio\b"), ("negocio", "investimentos", r"\binvestimentos?\b|\bmercado financeiro\b|\bcpa-?\d*\b|\bcea\b"),
    ("negocio", "seguros/previdencia", r"\bseguros?\b|\bprevidencia\b"), ("negocio", "cobranca", r"\bcobranca\b|\brecuperacao de credito\b"),
    ("negocio", "atendimento", r"\batendimento\b"), ("negocio", "vendas/comercial", r"\bvendas?\b|\bcomercial\b|\bmetas\b"),
    ("negocio", "marketing/crm", r"\bmarketing\b|\bcrm\b|\bcampanhas?\b|\bredes sociais\b"), ("negocio", "recursos humanos", r"\brecrutamento\b|\bfolha de pagamento\b|\bremuneracao\b|\bgente e gestao\b"),
    ("negocio", "juridico/contratos", r"\bcontratos?\b|\bjuridic\w*|\bdireito\b|\bcontencioso\b"), ("negocio", "lgpd/privacidade", r"\blgpd\b|\bprivacidade\b"),
    ("negocio", "prevencao a fraudes/pld", r"\bfraudes?\b|\bpld\b|\blavagem de dinheiro\b"), ("negocio", "basileia/regulatorio", r"\bbasileia\b|\bbacen\b|\bregulat\w*"),
    # comportamentais
    ("comportamental", "lideranca", r"\blideranca\b|\blider(ar|ando)?\b|\bgestao de equipes?\b|\bgestao de pessoas\b"),
    ("comportamental", "comunicacao", r"\bcomunicacao\b|\bcomunicativ\w*"), ("comportamental", "trabalho em equipe", r"\btrabalho em equipe\b|\bcolaborativ\w*"),
    ("comportamental", "negociacao", r"\bnegociacao\b|\bnegociar\b"), ("comportamental", "analise critica", r"\banalise critica\b|\bpensamento critico\b|\banalitic\w*"),
    ("comportamental", "proatividade", r"\bproativ\w*|\biniciativa\b|\bautonomia\b"), ("comportamental", "planejamento", r"\bplanejamento\b|\bplanejar\b|\borganizacao\b"),
    ("comportamental", "relacionamento com clientes", r"\brelacionamento com (o )?clientes?\b|\bfoco no cliente\b|\bcliente\b"),
    ("comportamental", "resolucao de problemas", r"\bresolucao de problemas\b|\bsolucao de problemas\b|\bproblem solving\b"),
    # idiomas e certificações
    ("idiomas", "ingles", r"\bingles\b|\benglish\b"), ("idiomas", "espanhol", r"\bespanhol\b|\bspanish\b"),
    ("certificacoes", "certificacoes", r"\bcertificac\w*|\bcertified\b|\bcissp\b|\bscrum master\b|\bcfa\b|\bcfp\b"),
]
_COMPILADOS = [(c, r, re.compile(p)) for c, r, p in LEXICO]

RE_ANOS = re.compile(r"(\d{1,2})\s*(?:\+\s*)?(?:(?:a|ou|-|ate)\s*(\d{1,2})\s*)?(?:anos?|years?)\b")
FORMACAO = {
    "exige_superior": re.compile(r"\bensino superior\b|\bgraduacao\b|\bbacharel\w*|\bformacao superior\b|\bnivel superior\b|\bcursando\b|\bgraduad\w*"),
    "exige_pos": re.compile(r"\bpos-? ?graduacao\b|\bmestrado\b|\bdoutorado\b|\bmba\b|\bespecializacao\b"),
    "exige_tecnico": re.compile(r"\bcurso tecnico\b|\bensino tecnico\b|\bnivel tecnico\b|\btecnico em\b"),
    "exige_medio": re.compile(r"\bensino medio\b|\b2o grau\b|\bsegundo grau\b"),
    "exige_ingles": re.compile(r"\bingles\b|\benglish\b"),
    "ingles_avancado": re.compile(r"\bingles (avancado|fluente)\b|\bfluencia em ingles\b|\bfluent english\b|\badvanced english\b"),
}
STOPWORDS = set("""
a o as os um uma uns umas de do da dos das em no na nos nas por para com sem sob sobre e ou que se ao aos à às pelo pela pelos pelas
como mais menos muito ser ter ha foi sao é entre ate até seu sua seus suas esta este isso essa esse nosso nossa voce vai sera serao
the an of in on at by for with without and or to from as is are be been into over under per via your our you we will
""".split())
STOPWORDS |= {sem_acento(s) for s in STOPWORDS}
RE_TOKEN = re.compile(r"[a-z][a-z0-9+#]{2,}")


def anos_experiencia(t: str) -> float:
    """Maior nº de anos citado perto de 'experiência' (NaN se não houver). `t` já sem acento/minúsculo."""
    melhor = float("nan")
    for m in RE_ANOS.finditer(t):
        janela = t[max(0, m.start() - 90): m.end() + 90]
        if "experienc" in janela or "experience" in janela:
            n = float(m.group(2) or m.group(1))
            if n <= 40 and (melhor != melhor or n > melhor):
                melhor = n
    return melhor


def extrair(t: str) -> tuple[list[int], float, dict]:
    """(índices do léxico presentes, anos de experiência, flags de formação) de um texto normalizado."""
    achados = [i for i, (_, _, rx) in enumerate(_COMPILADOS) if rx.search(t)]
    return achados, anos_experiencia(t), {k: bool(rx.search(t)) for k, rx in FORMACAO.items()}


def tokens(t: str) -> set[str]:
    return {w for w in RE_TOKEN.findall(t) if w not in STOPWORDS and not w.isdigit()}


def bigramas(t: str) -> set[str]:
    ws = [w for w in RE_TOKEN.findall(t)]
    return {f"{a} {b}" for a, b in zip(ws, ws[1:]) if a not in STOPWORDS and b not in STOPWORDS}
