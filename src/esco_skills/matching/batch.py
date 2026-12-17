"""Processamento em lote de um CSV de vagas: skills ESCO, ocupação ESCO e nível do cargo.

Para cada linha:
  1. extrai skills ESCO da descrição da vaga (matcher);
  2. acha ocupações ESCO pelo TÍTULO do cargo (nível/senioridade é ignorado no casamento);
  3. acha ocupações ESCO pelas SKILLS extraídas (cobertura das skills essenciais/opcionais);
  4. cruza 2 e 3 e classifica o encaixe da vaga em ESCO: forte | parcial | fraco | nenhum.
"""
from __future__ import annotations

import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from esco_skills.esco.client import EscoClient, EscoError
from esco_skills.core.documents import clean_text
from esco_skills.core.niveis import level_sort_key, normalize_level, strip_level_terms
from esco_skills.esco.matcher import Match, SkillMatcher
from esco_skills.esco.occupations import OccupationIndex, TitleMatch
from esco_skills.core.output import write_csv, write_json
from esco_skills.esco.ranking import OccupationScore, rank_occupations, resolve_occupation

MIN_SKILLS_OK = 3          # >= 3 skills: extração "ok"
PARCIAL_MIN_SCORE = 0.10   # cobertura mínima da 1ª ocupação (por skills) p/ encaixe "parcial"
TITLE_STRONG = 0.6         # score de título considerado forte


@dataclass
class Config:
    col_desc: str = "descricao_vaga"
    col_cargo: str = "descricao_cargo_vaga"
    col_nivel: str = "descricao_nivel_cargo"
    col_id: str | None = None
    fuzzy: bool = True
    threshold: float = 0.8
    top: int = 5


def status_extracao(n_skills: int, tem_texto: bool) -> str:
    if not tem_texto:
        return "sem_descricao"
    if n_skills == 0:
        return "nenhuma"
    return "poucas" if n_skills < MIN_SKILLS_OK else "ok"


def classify_encaixe(n_skills: int, titles: list[TitleMatch], ranked: list[OccupationScore]) -> tuple[str, str]:
    """(encaixe, ocupação concordante). Concordante = ocupação do título que também aparece
    entre as melhores ocupações pelas skills."""
    top_uris = {r.uri: r.title for r in ranked}
    concord = next((t for t in titles if t.uri in top_uris), None)
    best_title = (titles[0].score or 0.0) if titles else 0.0
    top1 = ranked[0].score if ranked else 0.0

    if concord and n_skills >= 2:
        return "forte", concord.label
    if (n_skills >= MIN_SKILLS_OK and top1 >= PARCIAL_MIN_SCORE) or (best_title >= TITLE_STRONG and n_skills >= 1):
        return "parcial", concord.label if concord else ""
    if n_skills >= 1 or titles:
        return "fraco", concord.label if concord else ""
    return "nenhum", ""


def process_rows(
    rows: list[dict],
    cfg: Config,
    matcher: SkillMatcher,
    occ_index: OccupationIndex | None = None,
    esco: EscoClient | None = None,
    progress: Callable[[int, int], None] | None = None,
) -> list[dict]:
    """Devolve um dict por linha com tudo que foi inferido (ver chaves abaixo)."""
    skill_labels = {u: e.get("label", "") for u, e in matcher.skills.items()}
    extract_cache: dict[str, list[Match]] = {}
    title_cache: dict[str, list[TitleMatch]] = {}
    rank_cache: dict[frozenset, list[OccupationScore]] = {}
    out: list[dict] = []

    for i, row in enumerate(rows, 1):
        desc = clean_text(row.get(cfg.col_desc, ""))
        cargo = (row.get(cfg.col_cargo, "") or "").strip()
        nivel_raw = (row.get(cfg.col_nivel, "") or "").strip()

        if desc not in extract_cache:
            extract_cache[desc] = matcher.extract(desc, fuzzy=cfg.fuzzy, threshold=cfg.threshold) if desc else []
        matches = extract_cache[desc]
        uris = frozenset(m.uri for m in matches)

        titles: list[TitleMatch] = []
        ranked: list[OccupationScore] = []
        if occ_index or esco:
            tkey = strip_level_terms(cargo) or cargo
            if tkey and tkey not in title_cache:
                title_cache[tkey] = _titles(tkey, occ_index, esco)
            titles = title_cache.get(tkey, []) if tkey else []
            if uris:
                if uris not in rank_cache:
                    rank_cache[uris] = _rank(uris, cfg.top, skill_labels, occ_index, esco)
                ranked = rank_cache[uris]

        encaixe, concordante = classify_encaixe(len(matches), titles, ranked) if (occ_index or esco) else ("", "")
        out.append({
            "id_linha": row.get(cfg.col_id, "") if cfg.col_id else i,
            "row": row,
            "cargo": cargo,
            "nivel_original": nivel_raw,
            "nivel": normalize_level(nivel_raw),
            "tem_descricao": bool(desc),
            "matches": matches,
            "status_extracao": status_extracao(len(matches), bool(desc)),
            "titulos": titles,
            "ocupacoes": ranked,
            "ocupacao_concordante": concordante,
            "encaixe": encaixe,
        })
        if progress and (i % 200 == 0 or i == len(rows)):
            progress(i, len(rows))
    return out


def _titles(title: str, occ_index: OccupationIndex | None, esco: EscoClient | None) -> list[TitleMatch]:
    if occ_index:
        return occ_index.match_title(title)
    try:
        hit = resolve_occupation(esco, title)
    except EscoError as e:
        print(f"[aviso] título '{title}': {e}", file=sys.stderr)
        return []
    return [TitleMatch(hit["uri"], hit["title"] or "", 0.0)] if hit else []


def _rank(uris: frozenset, top: int, skill_labels: dict, occ_index: OccupationIndex | None,
          esco: EscoClient | None) -> list[OccupationScore]:
    if occ_index:
        return occ_index.rank(set(uris), skill_labels, top_n=top)
    try:
        return rank_occupations(esco, set(uris), top_candidates=15, top_n=top)
    except (RuntimeError, EscoError):
        return []


# ---------------------------------------------------------------- saídas
def _row_record(r: dict, original_cols: list[str], cfg: Config, com_ocupacao: bool) -> dict:
    rec = {"id_linha": r["id_linha"]}
    for c in original_cols:
        if c != cfg.col_desc:
            rec[c] = r["row"].get(c, "")
    ms = r["matches"]
    rec.update({
        "nivel_normalizado": r["nivel"],
        "n_skills": len(ms),
        "n_skills_exatas": sum(m.method == "exact" for m in ms),
        "status_extracao": r["status_extracao"],
        "skills": "; ".join(m.label for m in ms[:20]),
    })
    if com_ocupacao:
        t, o = r["titulos"], r["ocupacoes"]
        rec.update({
            "ocupacao_titulo": t[0].label if t else "",
            "score_titulo": t[0].score if t and t[0].score else "",
            "ocupacao_skills_top1": o[0].title if o else "",
            "score_skills_top1": o[0].score if o else "",
            "ocupacoes_skills_top": "; ".join(f"{x.title} ({x.score:.0%})" for x in o),
            "ocupacao_concordante": r["ocupacao_concordante"],
            "encaixe": r["encaixe"],
        })
    return rec


def write_outputs(results: list[dict], out_dir: Path, cfg: Config, meta: dict, com_ocupacao: bool) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    original_cols = meta["columns"]

    # 1) uma linha por vaga
    records = [_row_record(r, original_cols, cfg, com_ocupacao) for r in results]
    fields = list(records[0].keys()) if records else []
    write_csv(out_dir / "vagas_enriquecidas.csv", records, fields)

    # 2) formato longo: vaga x skill
    long_rows = [
        {"id_linha": r["id_linha"], "cargo": r["cargo"], "nivel": r["nivel"], "skill": m.label, "uri": m.uri,
         "tipo": m.skill_type, "score": m.score, "metodo": m.method, "evidencia": m.evidence}
        for r in results for m in r["matches"]
    ]
    write_csv(out_dir / "vagas_skills_long.csv", long_rows,
              ["id_linha", "cargo", "nivel", "skill", "uri", "tipo", "score", "metodo", "evidencia"])

    # 3) frequência de skills (geral e por nível)
    com_texto = [r for r in results if r["tem_descricao"]]
    freq: Counter = Counter()
    freq_nivel: dict[str, Counter] = defaultdict(Counter)
    n_nivel: Counter = Counter()
    info: dict[str, tuple[str, str | None]] = {}
    for r in com_texto:
        n_nivel[r["nivel"]] += 1
        for m in r["matches"]:
            freq[m.uri] += 1
            freq_nivel[r["nivel"]][m.uri] += 1
            info[m.uri] = (m.label, m.skill_type)
    n_txt = max(1, len(com_texto))
    write_csv(out_dir / "skills_frequencia.csv",
              [{"skill": info[u][0], "uri": u, "tipo": info[u][1], "n_vagas": n,
                "pct_vagas": round(100 * n / n_txt, 1)} for u, n in freq.most_common()],
              ["skill", "uri", "tipo", "n_vagas", "pct_vagas"])
    por_nivel = []
    for nivel in sorted(freq_nivel, key=level_sort_key):
        for u, n in freq_nivel[nivel].most_common(30):
            por_nivel.append({"nivel": nivel, "skill": info[u][0], "uri": u, "n_vagas": n,
                              "pct_nivel": round(100 * n / n_nivel[nivel], 1)})
    write_csv(out_dir / "skills_frequencia_por_nivel.csv", por_nivel,
              ["nivel", "skill", "uri", "n_vagas", "pct_nivel"])

    # 4) resumo por nível
    grupos: dict[str, list[dict]] = defaultdict(list)
    for r in results:
        grupos[r["nivel"]].append(r)
    resumo = []
    for nivel in sorted(grupos, key=level_sort_key):
        g = grupos[nivel]
        gt = [r for r in g if r["tem_descricao"]]
        enc = Counter(r["encaixe"] for r in g)
        tops = Counter(r["ocupacoes"][0].title for r in g if r["ocupacoes"])
        resumo.append({
            "nivel": nivel, "n_vagas": len(g), "n_com_descricao": len(gt),
            "n_com_skills": sum(1 for r in gt if r["matches"]),
            "pct_com_skills": round(100 * sum(1 for r in gt if r["matches"]) / max(1, len(gt)), 1),
            "media_skills": round(sum(len(r["matches"]) for r in gt) / max(1, len(gt)), 2),
            "encaixe_forte": enc["forte"], "encaixe_parcial": enc["parcial"],
            "encaixe_fraco": enc["fraco"], "encaixe_nenhum": enc["nenhum"],
            "ocupacao_mais_comum": tops.most_common(1)[0][0] if tops else "",
        })
    write_csv(out_dir / "resumo_por_nivel.csv", resumo,
              ["nivel", "n_vagas", "n_com_descricao", "n_com_skills", "pct_com_skills", "media_skills",
               "encaixe_forte", "encaixe_parcial", "encaixe_fraco", "encaixe_nenhum", "ocupacao_mais_comum"])

    # 5) ocupações mais frequentes (1ª ocupação por skills)
    if com_ocupacao:
        occ_cnt: Counter = Counter(r["ocupacoes"][0].title for r in results if r["ocupacoes"])
        write_csv(out_dir / "ocupacoes_frequencia.csv",
                  [{"ocupacao": o, "n_vagas": n} for o, n in occ_cnt.most_common()],
                  ["ocupacao", "n_vagas"])

    resumo_geral = {
        "arquivo_meta": {k: meta[k] for k in ("sep", "encoding")},
        "colunas_usadas": {"descricao": cfg.col_desc, "cargo": cfg.col_cargo, "nivel": cfg.col_nivel},
        "n_vagas": len(results),
        "status_extracao": dict(Counter(r["status_extracao"] for r in results)),
        "encaixe": dict(Counter(r["encaixe"] for r in results)) if com_ocupacao else None,
        "niveis": dict(Counter(r["nivel"] for r in results)),
        "niveis_nao_reconhecidos": sorted({r["nivel_original"] for r in results if r["nivel"] == "outro"})[:30],
    }
    write_json(out_dir / "resumo.json", resumo_geral)
    return resumo_geral
