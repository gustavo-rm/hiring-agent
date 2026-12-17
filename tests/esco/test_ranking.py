from esco_skills.esco.ranking import rank_occupations, match_job


class FakeEsco:
    SKILL_TO_OCC = {
        "s:python": [{"uri": "o:dev", "title": "Software developer"}, {"uri": "o:ds", "title": "Data scientist"}],
        "s:sql": [{"uri": "o:dev", "title": "Software developer"}, {"uri": "o:dba", "title": "DBA"}],
    }
    OCC_ESS = {
        "o:dev": [{"uri": "s:python", "title": "Python"}, {"uri": "s:sql", "title": "SQL"},
                  {"uri": "s:java", "title": "Java"}],
        "o:ds": [{"uri": "s:python", "title": "Python"}, {"uri": "s:stats", "title": "Statistics"},
                 {"uri": "s:ml", "title": "ML"}, {"uri": "s:viz", "title": "Viz"}],
        "o:dba": [{"uri": "s:sql", "title": "SQL"}, {"uri": "s:backup", "title": "Backup"}],
    }

    def occupations_of_skill(self, uri, relation):
        return self.SKILL_TO_OCC.get(uri, []) if "Essential" in relation else []

    def skills_of_occupation(self, uri, relation):
        return self.OCC_ESS[uri] if "Essential" in relation else []


def test_rank_orders_by_coverage():
    res = rank_occupations(FakeEsco(), {"s:python", "s:sql"}, top_n=3)
    assert [r.title for r in res] == ["Software developer", "DBA", "Data scientist"]
    top = res[0]
    assert top.essential_hits == 2 and top.essential_total == 3
    assert top.missing_essential == ["Java"]
    assert round(top.coverage, 3) == round(2 / 3, 3) and top.precision == 1.0
    assert round(top.score, 3) == 0.8


def test_rank_without_candidates_raises():
    try:
        rank_occupations(FakeEsco(), {"s:nothing"})
        assert False
    except RuntimeError:
        pass


def test_match_job():
    m = match_job({"s:python"}, [{"uri": "s:python", "label": "Python"}, {"uri": "s:go", "label": "Go"}])
    assert m["coverage"] == 0.5 and m["missing"] == ["Go"]
