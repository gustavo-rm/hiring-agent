"""Testes offline (sem rede) do parsing/roteamento do cliente, com respostas simuladas."""
from unittest.mock import MagicMock

from esco_skills.esco.client import EscoClient, EscoError


def fake_response(payload, ok=True, status=200):
    r = MagicMock()
    r.ok, r.status_code, r.url, r.text = ok, status, "http://x", "err"
    r.json.return_value = payload
    return r


def make(payload, **kw):
    c = EscoClient(**kw)
    c.session = MagicMock()
    c.session.get.return_value = fake_response(payload)
    return c


def test_search_params_and_results():
    c = make({"_embedded": {"results": [{"uri": "u1", "title": "Dev"}]}}, language="pt", version="v1.2.1")
    out = c.search_results("dev", type="occupation", limit=3)
    assert out == [{"uri": "u1", "title": "Dev"}]
    _, kw = c.session.get.call_args
    assert kw["params"]["text"] == "dev"
    assert kw["params"]["language"] == "pt"
    assert kw["params"]["selectedVersion"] == "v1.2.1"
    assert kw["params"]["limit"] == 3


def test_skills_from_links():
    c = make({"_links": {"hasEssentialSkill": [{"uri": "s1", "title": "Python", "skillType": "skill/competence"}]}})
    assert c.skills_of_occupation("occ")[0]["title"] == "Python"


def test_skills_fallback_related():
    c = EscoClient()
    c.session = MagicMock()
    c.session.get.side_effect = [
        fake_response({"_links": {}}),
        fake_response({"_embedded": {"s1": {"uri": "s1", "title": "SQL"}}}),
    ]
    assert c.skills_of_occupation("occ")[0]["uri"] == "s1"


def test_error():
    c = EscoClient()
    c.session = MagicMock()
    c.session.get.return_value = fake_response({}, ok=False, status=404)
    try:
        c.occupation("x")
        assert False
    except EscoError:
        pass
