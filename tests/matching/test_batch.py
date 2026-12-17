import csv
import json

from esco_skills.matching.batch import Config, classify_encaixe, process_rows, write_outputs
from esco_skills.core.documents import clean_text, read_csv_rows
from esco_skills.core.niveis import normalize_level, strip_level_terms
from esco_skills.esco.matcher import SkillMatcher
from esco_skills.esco.occupations import OccupationIndex, build_occupation_catalog

SKILLS = [
    {"uri": "s:python", "label": "Python (programação de computadores)", "alts": [], "skillType": "knowledge"},
    {"uri": "s:sql", "label": "SQL", "alts": [], "skillType": "knowledge"},
    {"uri": "s:java", "label": "Java (programação de computadores)", "alts": [], "skillType": "knowledge"},
    {"uri": "s:api", "label": "desenvolver APIs REST", "alts": [], "skillType": "skill/competence"},
    {"uri": "s:team", "label": "gerir equipes", "alts": [], "skillType": "skill/competence"},
]


def write_esco_csvs(tmp_path):
    occ = tmp_path / "occupations_pt.csv"
    with open(occ, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["conceptType", "conceptUri", "iscoGroup", "preferredLabel", "altLabels", "code"])
        w.writerow(["Occupation", "o:dev", "2512", "desenvolvedor de software", "programador de software\nengenheiro de software", "2512.1"])
        w.writerow(["Occupation", "o:dados", "2511", "analista de dados", "", "2511.2"])
        w.writerow(["Occupation", "o:ger", "1213", "gerente de projetos", "", "1213.1"])
    rel = tmp_path / "occupationSkillRelations_pt.csv"
    with open(rel, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["occupationUri", "relationType", "skillType", "skillUri"])
        for o, t, s in [("o:dev", "essential", "s:python"), ("o:dev", "essential", "s:sql"),
                        ("o:dev", "essential", "s:java"), ("o:dev", "essential", "s:api"),
                        ("o:dev", "optional", "s:team"),
                        ("o:dados", "essential", "s:sql"), ("o:dados", "essential", "s:python"),
                        ("o:ger", "essential", "s:team")]:
            w.writerow([o, t, "skill", s])
    return occ, rel


def make_index(tmp_path):
    return OccupationIndex(build_occupation_catalog(*write_esco_csvs(tmp_path)))


# ------------------------------------------------------------- utilidades
def test_clean_text_html():
    assert clean_text("<p>Python &amp; SQL</p><ul><li>Java</li></ul>") == "Python & SQL\n\n- Java".replace("\n\n", "\n")


def test_levels():
    assert normalize_level("Estagiário") == "estagiario"
    assert normalize_level("Sênior") == "senior"
    assert normalize_level("Coordenador Sênior") == "coordenador"
    assert normalize_level("") == "nao_informado"
    assert normalize_level("Analista") == "outro"
    assert strip_level_terms("Desenvolvedor de Software Sênior II") == "desenvolvedor de software"


def test_read_csv_cp1252_semicolon_multiline(tmp_path):
    p = tmp_path / "v.csv"
    p.write_bytes('descricao_vaga;descricao_cargo_vaga;descricao_nivel_cargo\n"linha 1\nlinha 2; com ponto e vírgula";Analista;Sênior\n'.encode("cp1252"))
    rows, meta = read_csv_rows(p)
    assert meta["sep"] == ";" and meta["encoding"] == "cp1252"
    assert rows[0]["descricao_nivel_cargo"] == "Sênior"
    assert "linha 2; com" in rows[0]["descricao_vaga"]


# ------------------------------------------------------------ ocupações
def test_match_title_ignores_level(tmp_path):
    idx = make_index(tmp_path)
    top = idx.match_title("Programador de Software Sênior")[0]
    assert top.uri == "o:dev" and top.score > 0.9
    assert idx.match_title("Estagiário de Marketing") == []


def test_rank_by_skills(tmp_path):
    idx = make_index(tmp_path)
    labels = {s["uri"]: s["label"] for s in SKILLS}
    res = idx.rank({"s:python", "s:sql", "s:java"}, labels, top_n=2)
    assert res[0].uri == "o:dev" and res[0].essential_hits == 3
    assert "desenvolver APIs REST" in res[0].missing_essential


def test_classify_encaixe(tmp_path):
    idx = make_index(tmp_path)
    titles = idx.match_title("Desenvolvedor de Software")
    ranked = idx.rank({"s:python", "s:sql"}, top_n=3)
    assert classify_encaixe(2, titles, ranked)[0] == "forte"
    assert classify_encaixe(0, [], [])[0] == "nenhum"
    assert classify_encaixe(1, [], ranked)[0] == "fraco"


# ------------------------------------------------------------- ponta a ponta
def test_batch_end_to_end(tmp_path):
    idx = make_index(tmp_path)
    matcher = SkillMatcher(SKILLS)
    vagas = tmp_path / "vagas.csv"
    with open(vagas, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["id_vaga", "descricao_cargo_vaga", "descricao_nivel_cargo", "descricao_vaga"])
        w.writerow(["1", "Desenvolvedor de Software Sênior", "Sênior",
                    "<p>Requisitos:</p><ul><li>Python e Java</li><li>SQL</li><li>desenvolver APIs REST</li></ul>"])
        w.writerow(["2", "Analista de Dados Pleno", "Pleno", "Python e SQL"])
        w.writerow(["3", "Estagiário de Marketing", "Estagiário", "Apoiar campanhas"])
        w.writerow(["4", "Gerente de Projetos", "Gerente", ""])
    rows, meta = read_csv_rows(vagas)
    cfg = Config(col_id="id_vaga")
    results = process_rows(rows, cfg, matcher, occ_index=idx)

    by_id = {r["id_linha"]: r for r in results}
    assert by_id["1"]["encaixe"] == "forte" and by_id["1"]["status_extracao"] == "ok"
    assert by_id["1"]["ocupacoes"][0].title == "desenvolvedor de software"
    assert by_id["2"]["encaixe"] == "forte"
    assert by_id["3"]["encaixe"] == "nenhum" and by_id["3"]["status_extracao"] == "nenhuma"
    assert by_id["4"]["status_extracao"] == "sem_descricao" and by_id["4"]["encaixe"] == "fraco"
    assert by_id["1"]["nivel"] == "senior" and by_id["3"]["nivel"] == "estagiario"

    out = tmp_path / "out"
    resumo = write_outputs(results, out, cfg, meta, com_ocupacao=True)
    assert resumo["encaixe"]["forte"] == 2
    enr = list(csv.DictReader(open(out / "vagas_enriquecidas.csv", encoding="utf-8-sig")))
    assert "descricao_vaga" not in enr[0] and enr[0]["nivel_normalizado"] == "senior"
    assert enr[0]["encaixe"] == "forte"
    niveis = {r["nivel"]: r for r in csv.DictReader(open(out / "resumo_por_nivel.csv", encoding="utf-8-sig"))}
    assert niveis["senior"]["encaixe_forte"] == "1" and niveis["estagiario"]["encaixe_nenhum"] == "1"
    assert json.loads((out / "resumo.json").read_text(encoding="utf-8"))["n_vagas"] == 4
    for name in ("vagas_skills_long.csv", "skills_frequencia.csv", "skills_frequencia_por_nivel.csv",
                 "ocupacoes_frequencia.csv"):
        assert (out / name).exists()


def test_batch_without_occupations(tmp_path):
    matcher = SkillMatcher(SKILLS)
    rows = [{"descricao_vaga": "Python e SQL", "descricao_cargo_vaga": "Dev", "descricao_nivel_cargo": "Junior"}]
    cfg = Config()
    results = process_rows(rows, cfg, matcher)
    assert results[0]["encaixe"] == "" and results[0]["status_extracao"] == "poucas"
    meta = {"columns": list(rows[0]), "sep": ",", "encoding": "utf-8"}
    write_outputs(results, tmp_path / "o", cfg, meta, com_ocupacao=False)
    assert not (tmp_path / "o" / "ocupacoes_frequencia.csv").exists()
