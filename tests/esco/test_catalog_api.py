"""Monta os catálogos contra um servidor HTTP local que imita a API ESCO (formato real observado)."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

import pytest

from esco_skills.esco.catalog import build_catalogs_from_api, ensure_catalogs
from esco_skills.esco.matcher import load_matcher
from esco_skills.esco.occupations import load_occupation_index

N_SKILLS, N_OCCS = 250, 130
SK = "http://data.europa.eu/esco/skill/"
OC = "http://data.europa.eu/esco/occupation/"
LANGS = {"de": "DEUTSCH", "pt": None, "en": "english"}


def skill(i):
    t = "Python" if i == 0 else f"habilidade {i}"
    return {"className": "Skill", "uri": f"{SK}{i}", "title": t,
            "preferredLabel": {"de": f"deutsch {i}", "pt": t},
            "alternativeLabel": {"pt": [f"sinonimo {i}"] if i % 2 == 0 else [], "ga": ["x"]},
            "_links": {"self": {"href": "x"},
                       "hasSkillType": [{"uri": "http://data.europa.eu/esco/skill-type/knowledge" if i % 3 == 0
                                         else "http://data.europa.eu/esco/skill-type/skill"}],
                       "isEssentialForOccupation": []}}


def occupation(i):
    t = "Programador de software/Programadora de software" if i == 0 else f"ocupacao {i}"
    return {"className": "Occupation", "uri": f"{OC}{i}", "title": t, "code": f"2512.{i}",
            "preferredLabel": {"de": "Softwareentwickler", "pt": t},
            "alternativeLabel": {"pt": ["Desenvolvedor"] if i == 0 else []},
            "_links": {"self": {"href": "x"},
                       "hasEssentialSkill": [{"uri": f"{SK}{i % N_SKILLS}", "title": "x"},
                                             {"uri": f"{SK}0", "title": "Python"}],
                       "hasOptionalSkill": {"uri": f"{SK}{(i + 1) % N_SKILLS}", "title": "y"}}}


class Handler(BaseHTTPRequestHandler):
    hits: list = []
    bad: set = set()

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        full = q.get("full") == "true"
        Handler.hits.append((q["type"], int(q["offset"])))
        data = [skill(i) for i in range(N_SKILLS)] if q["type"] == "skill" else [occupation(i) for i in range(N_OCCS)]
        lim, off = min(int(q["limit"]), 100), int(q["offset"])
        if u.path == "/resource/skill":  # recurso do registro problemático também falha
            return self._send(500, b'{"status":500}')
        if not full:
            data = [{k: v for k, v in d.items() if k in ("className", "uri", "title", "preferredLabel")} for d in data]
        elif Handler.bad and any(i in Handler.bad for i in range(off * lim, min((off + 1) * lim, len(data)))):
            return self._send(500, b'{"status":500,"message":"More than one value found for field hasSkillType"}')
        body = json.dumps({"total": len(data), "offset": off, "limit": lim,
                           "_embedded": {"results": data[off * lim:(off + 1) * lim]}}).encode()
        self._send(200, body)

    def _send(self, code, body):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture
def api():
    Handler.hits = []
    Handler.bad = set()
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def test_build_catalogs_from_api(api, tmp_path):
    saved = build_catalogs_from_api("pt", workers=3, out_dir=tmp_path, cache_dir=tmp_path / "c", base_url=api)
    skills = json.loads(saved["skills"].read_text(encoding="utf-8"))
    occs = json.loads(saved["occupations"].read_text(encoding="utf-8"))
    assert len(skills) == N_SKILLS and len(occs) == N_OCCS

    py = next(s for s in skills if s["uri"].endswith("/0"))
    assert py["label"] == "Python" and py["skillType"] == "knowledge"       # pt, não "deutsch"
    assert next(s for s in skills if s["uri"].endswith("/2"))["alts"] == ["sinonimo 2"]  # só alts em pt

    dev = next(o for o in occs if o["uri"].endswith("/0"))
    assert dev["label"] == "Programador de software"
    assert dev["alts"] == ["Programadora de software", "Desenvolvedor"]     # gênero separado + sinônimos
    assert dev["code"] == "2512.0" and f"{SK}0" in dev["essential"]
    assert dev["optional"] == [f"{SK}1"]                                    # link único (dict) vira lista
    assert not (tmp_path / "c").exists()                                    # cache removido após sucesso
    assert len({h for h in Handler.hits if h[0] == "skill"}) >= 3          # 250 skills -> 3 páginas


def test_catalog_usable_by_matcher_and_index(api, tmp_path):
    build_catalogs_from_api("pt", out_dir=tmp_path, cache_dir=tmp_path / "c", base_url=api)
    m = load_matcher("pt", tmp_path)
    assert [x.label for x in m.extract("experiência com Python")] == ["Python"]
    idx = load_occupation_index("pt", tmp_path)
    assert idx.match_title("Programadora de Software Sênior")[0].label == "Programador de software"
    assert idx.rank({f"{SK}0"}, top_n=1)


def test_ensure_catalogs_skips_when_present(tmp_path, monkeypatch):
    (tmp_path / "skills_pt.json").write_text("[]")
    (tmp_path / "occupations_pt.json").write_text("[]")
    monkeypatch.setattr("esco_skills.esco.catalog.build_catalogs_from_api",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("não deveria baixar")))
    ensure_catalogs("pt", out_dir=tmp_path)


def test_build_reports_network_failure_and_keeps_cache(tmp_path):
    with pytest.raises(SystemExit) as e:
        build_catalogs_from_api("pt", out_dir=tmp_path, cache_dir=tmp_path / "c", base_url="http://127.0.0.1:9")
    assert "Não consegui baixar" in str(e.value) and "--workers" in str(e.value)


def test_page_with_broken_record_is_bisected(api, tmp_path, capsys):
    Handler.bad = {137}  # um skill com dado inconsistente na 2ª página -> 500 em qualquer pedido que o inclua
    saved = build_catalogs_from_api("pt", out_dir=tmp_path, cache_dir=tmp_path / "c", base_url=api,
                                    what=("skills",))
    skills = json.loads(saved["skills"].read_text(encoding="utf-8"))
    assert len(skills) == N_SKILLS                                           # nenhum registro perdido
    assert {s["label"] for s in skills} >= {"habilidade 136", "habilidade 137", "habilidade 138"}
    assert next(s for s in skills if s["uri"].endswith("/136"))["alts"] == ["sinonimo 136"]  # vizinho completo
    assert "1 registro(s)" in capsys.readouterr().err
