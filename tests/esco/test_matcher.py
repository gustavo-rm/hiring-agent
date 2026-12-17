from esco_skills.esco.matcher import SkillMatcher, tokenize, stem

CATALOG = [
    {"uri": "s:python", "label": "Python (computer programming)", "alts": [], "skillType": "knowledge"},
    {"uri": "s:sql", "label": "SQL", "alts": ["linguagem SQL"], "skillType": "knowledge"},
    {"uri": "s:java", "label": "Java (computer programming)", "alts": [], "skillType": "knowledge"},
    {"uri": "s:budget", "label": "manage budgets", "alts": [], "skillType": "skill/competence"},
    {"uri": "s:api", "label": "develop REST APIs", "alts": ["desenvolver APIs REST"], "skillType": "skill/competence"},
    {"uri": "s:cpp", "label": "C++", "alts": [], "skillType": "knowledge"},
    {"uri": "s:the", "label": "the", "alts": [], "skillType": None},
]


def test_tokenize_keeps_tech_tokens():
    assert tokenize("Node.js e C++ em C#") == ["node.js", "e", "c++", "em", "c#"]


def test_stem_basic():
    assert stem("developers") == stem("developer") == "develop"
    assert stem("sql") == "sql"


def test_exact_matches_parenthetical_and_synonym():
    m = SkillMatcher(CATALOG)
    got = {x.uri: x for x in m.extract("Experiência com Python, Java e linguagem SQL; C++ também.")}
    assert {"s:python", "s:java", "s:sql", "s:cpp"} <= set(got)
    assert all(got[u].method == "exact" for u in ("s:python", "s:sql"))


def test_stopword_label_ignored():
    m = SkillMatcher(CATALOG)
    assert "s:the" not in {x.uri for x in m.extract("the the the")}


def test_fuzzy_inflection_and_order():
    m = SkillMatcher(CATALOG)
    got = {x.uri: x for x in m.extract("Responsible for developing the REST APIs of the platform")}
    assert "s:api" in got and got["s:api"].method == "fuzzy"
    got = {x.uri for x in m.extract("Responsável por gerenciar o orçamento")}
    assert "s:budget" not in got          # sem sinônimo em PT no catálogo de teste -> sem falso positivo


def test_fuzzy_off_and_far_apart_tokens():
    m = SkillMatcher(CATALOG)
    assert "s:api" not in {x.uri for x in m.extract("develop REST APIs", fuzzy=False) if x.method == "fuzzy"}
    far = "develop " + "algo qualquer coisa outra mais " * 6 + "REST"
    assert "s:api" not in {x.uri for x in m.extract(far)}
