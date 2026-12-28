"""Orquestra a análise: schema -> perfil -> grão -> seleção -> base deduplicada -> qualidade -> EDA -> gráficos -> relatório."""
from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pandas as pd

from esco_skills.core.paths import OUTPUT_DIR
from esco_skills.vagas import escopo as escopo_mod
from esco_skills.vagas.perfil import colunas as perfil_mod, eda, graficos, grao as grao_mod, qualidade, relatorio, selecao as sel_mod
from esco_skills.vagas.catalogo import (CATALOGO, COL_CARGO, COL_CHAVE, COL_DESCRICAO, COL_NIVEL, COL_TITULO, ler_schema, tipo_base,
                       colunas_sem_decisao)
from esco_skills.vagas.leitura import detectar_formato, ler_cabecalho

SAIDA_PADRAO = OUTPUT_DIR / "perfil_vagas"
COLS_CRUZAMENTO_FIXAS = [COL_CHAVE, COL_CARGO, COL_TITULO, COL_NIVEL, "nivel_normalizado", "carreira", COL_DESCRICAO,
                         "n_palavras_descricao", "idioma_descricao"]


@dataclass
class Config:
    arquivo: Path
    saida: Path = SAIDA_PADRAO
    schema: Path | None = None
    sep: str | None = None
    encoding: str | None = None
    chave: str = COL_CHAVE
    nivel_selecao: int = 2          # 1 = só essenciais, 2 = + recomendadas, 3 = + opcionais
    perfil_completo: bool = True    # False: pula o perfil das 144 colunas (mais rápido)
    nrows: int | None = None
    tamanho_bloco: int = 100_000
    min_palavras: int = 15
    lim_nulo: float = 0.95
    silencioso: bool = False
    escopo: escopo_mod.Escopo | None = None    # None = todas as vagas (a CLI aplica o escopo por padrão)
    extras: dict = field(default_factory=dict)

    def log(self, msg: str) -> None:
        if not self.silencioso:
            print(msg, file=sys.stderr, flush=True)


def _gravar(df: pd.DataFrame | None, path: Path, sep: str = ";") -> None:
    if df is None or len(df) == 0:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, sep=sep, encoding="utf-8-sig", date_format="%Y-%m-%d")


def gerar_alertas(c: dict) -> list[str]:
    a: list[str] = []
    cab, g, q, sel = c["cabecalho"], c.get("grao") or {}, c["qualidade"], c["selecao"]
    if cab["faltando_no_arquivo"]:
        a.append(f"{len(cab['faltando_no_arquivo'])} colunas do schema não existem no arquivo "
                 f"(ex.: {', '.join(cab['faltando_no_arquivo'][:5])}). Confira o export.")
    if cab["extras_no_arquivo"]:
        a.append(f"{len(cab['extras_no_arquivo'])} colunas do arquivo não estão no schema (ex.: {', '.join(cab['extras_no_arquivo'][:5])}) e foram ignoradas.")
    a += g.get("diagnostico", [])
    for _, r in sel[sel["alerta"].str.len() > 0].iterrows():
        if r["decisao"] in ("selecionada", "rebaixada", "ausente_no_arquivo"):
            a.append(f"Coluna {r['coluna']}: {r['alerta']}.")
    f = c["funil"]
    apt = f["vagas"].iloc[-1]
    if len(f) > 1 and f["vagas"].iloc[0]:
        perda = f.iloc[1:].sort_values("perdidas_na_etapa", ascending=False).iloc[0]
        a.append(f"Só {apt / f['vagas'].iloc[0]:.0%} das vagas ficam aptas ao cruzamento; a maior perda é em "
                 f"'{perda['etapa']}' ({int(perda['perdidas_na_etapa'])} vagas).")
    vazias = q["pct_descricao_vazia"] + q["pct_descricao_placeholder"] + q["pct_descricao_curta"]
    if vazias > 0.1:
        a.append(f"{vazias:.0%} das vagas têm descrição vazia, sem sentido ou curta demais (< {q['min_palavras']} palavras): "
                 "só o título/nível poderá ser usado nelas.")
    n = max(q["vagas"], 1)
    if (q["pct_vagas_com_descricao_repetida"] or 0) > 0.2:
        a.append(f"{q['pct_vagas_com_descricao_repetida']:.0%} das vagas compartilham a descrição com outra: "
                 "extraia skills uma vez por texto distinto.")
    if q["pct_com_secao_requisitos"] < 0.5:
        a.append(f"Só {q['pct_com_secao_requisitos']:.0%} das descrições têm seção de requisitos/qualificações identificável.")
    cons = c["consistencia"]
    for _, r in cons[(cons["pct_base"] > 0.01) & ~cons["verificacao"].str.startswith("vaga repetida")].iterrows():
        a.append(f"Consistência: {r['verificacao']} em {r['pct_base']:.1%} das vagas.")
    for col, n_inv in c["resumo_base"].get("valores_invalidos_por_coluna", {}).items():
        a.append(f"Coluna {col}: {n_inv} valores não puderam ser convertidos para o tipo do schema.")
    if c.get("resumo_base", {}).get("pct_vagas_com_descricao_que_mudou", 0) > 0.1:
        a.append(f"A descrição mudou entre snapshots em {c['resumo_base']['pct_vagas_com_descricao_que_mudou']:.0%} das vagas; a versão mais recente foi usada.")
    red = c["redundancias"]
    if len(red):
        a.append(f"{len(red)} pares de colunas selecionadas repetem informação (ver tabela de redundâncias): "
                 "considere manter só uma de cada par.")
    if c["perfil"] is not None:
        p = c["perfil"]
        odd = p[(p["datas_futuras"].fillna(0) > 0) | (p["datas_antigas"].fillna(0) > 0)]
        for _, r in odd.iterrows():
            a.append(f"Coluna {r['coluna']}: {int(r['datas_futuras'] or 0)} datas futuras e {int(r['datas_antigas'] or 0)} anteriores a 1990.")
    return a


def executar(cfg: Config) -> dict:
    t0 = time.time()
    saida, tab_dir, graf_dir = cfg.saida, cfg.saida / "tabelas", cfg.saida / "graficos"
    for d in (saida, tab_dir, graf_dir):
        d.mkdir(parents=True, exist_ok=True)
    arq = Path(cfg.arquivo)
    if not arq.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {arq}")

    # 1. schema e cabeçalho
    schema = ler_schema(cfg.schema)
    faltam = colunas_sem_decisao(schema)
    if faltam:
        raise ValueError(f"Colunas do schema sem decisão no catálogo: {faltam}")
    tipos = {r["nome"]: tipo_base(r["tipo"]) for r in schema}
    fmt = detectar_formato(arq, cfg.sep, cfg.encoding)
    colunas_arq = ler_cabecalho(arq, fmt)
    cab = sel_mod.comparar_cabecalho(schema, colunas_arq)
    cfg.log(f"[1/8] {arq.name}: formato={fmt.tipo} sep={fmt.sep!r} enc={fmt.encoding} | {cab['n_arquivo']} colunas "
            f"(schema: {cab['n_schema']}) | faltando={len(cab['faltando_no_arquivo'])} extras={len(cab['extras_no_arquivo'])}")
    if cfg.chave not in colunas_arq:
        raise ValueError(f"Coluna-chave '{cfg.chave}' não existe no arquivo. Colunas: {colunas_arq[:15]}...")

    prog = lambda rotulo: (lambda n: cfg.log(f"      {rotulo}: {n:,} linhas".replace(",", ".")))

    # 2. perfil de todas as colunas
    perfil = None
    if cfg.perfil_completo:
        cfg.log("[2/8] Perfil das colunas (uma passada)...")
        perfil = perfil_mod.perfilar(arq, fmt, schema, colunas_arq, cfg.tamanho_bloco, cfg.nrows, prog("perfil"))
        _gravar(perfil, tab_dir / "perfil_colunas.csv")
    else:
        cfg.log("[2/8] Perfil completo pulado (--rapido).")

    # 3. grão
    cfg.log("[3/8] Grão da tabela (linhas por vaga, snapshots, candidatos)...")
    grao = grao_mod.analisar_grao(arq, fmt, colunas_arq, cfg.chave, cfg.tamanho_bloco, cfg.nrows, prog("grão"))
    _gravar(grao["_vagas_por_snapshot"], tab_dir / "vagas_por_snapshot.csv")

    # 4. seleção de colunas
    cfg.log("[4/8] Seleção de colunas...")
    sel = sel_mod.selecionar_colunas(schema, colunas_arq, perfil, cfg.nivel_selecao, cfg.lim_nulo)
    usar = sel_mod.colunas_da_base(sel)
    cfg.log(f"      {len(usar)} colunas selecionadas de {len(schema)}")

    # 5. base deduplicada
    cfg.log("[5/8] Base deduplicada (1 linha por vaga, snapshot mais recente)...")
    if cfg.escopo:    # colunas dos filtros entram mesmo que o perfil as tenha rebaixado
        usar_escopo = [c for c in escopo_mod.COLUNAS_NECESSARIAS if c in colunas_arq]
        usar = list(dict.fromkeys([*usar, *usar_escopo]))
    base, resumo_base = grao_mod.construir_base(arq, fmt, usar, tipos, cfg.chave, max(10_000, cfg.tamanho_bloco // 2),
                                                cfg.nrows, prog("base"))
    base["n_snapshots"] = base[cfg.chave].astype(str).map(grao["_snaps_por_vaga"]).astype("Int64")
    base["n_linhas_origem"] = base[cfg.chave].astype(str).map(grao["_por_vaga"]).astype("Int64")
    sel = sel_mod.anexar_completude_base(sel, base)
    _gravar(sel, tab_dir / "selecao_colunas.csv")
    avisos_escopo: list[str] = []
    if cfg.escopo:
        base, tabs_escopo, avisos_escopo = escopo_mod.aplicar(base, cfg.escopo)
        usar = [c for c in usar if c in base.columns]
        for nome, t in tabs_escopo.items():
            _gravar(t, tab_dir / f"{nome}.csv")
        f = tabs_escopo["escopo_funil"]["vagas"]
        avisos_escopo.insert(0, f"Escopo do estudo aplicado: {f.iloc[-1]} de {f.iloc[0]} vagas (ver tabelas/escopo_*.csv).")
        cfg.log("      " + avisos_escopo[0])
        if base.empty:
            raise ValueError(f"Nenhuma vaga no escopo. Veja {tab_dir / 'escopo_funil.csv'} e escopo_valores_flags.csv.")
    cfg.log(f"      {resumo_base['linhas_lidas']:,} linhas -> {resumo_base['vagas']:,} vagas".replace(",", "."))

    # 6. qualidade
    cfg.log("[6/8] Qualidade e prontidão para o cruzamento...")
    df = qualidade.enriquecer(base, cfg.min_palavras)
    funil = qualidade.funil(df)
    q, repetidas = qualidade.qualidade_texto(df, cfg.min_palavras)
    cmp_tit = qualidade.comparar_titulos(df)
    col_tit, motivo_tit = qualidade.recomendar_coluna_titulo(cmp_tit) if len(cmp_tit) else (COL_CARGO, "")
    cons = qualidade.consistencia(df)
    nao_rec = qualidade.niveis_nao_reconhecidos(df)
    red = qualidade.redundancias(df, [c for c in usar if CATALOGO[c].uso in ("filtro", "segmentacao", "contexto", "nivel", "texto")
                                      and c != COL_DESCRICAO])
    for nome, t in (("funil_cruzamento", funil), ("qualidade_titulos", cmp_tit), ("consistencia", cons),
                    ("niveis_nao_reconhecidos", nao_rec), ("redundancia_colunas", red), ("descricoes_repetidas", repetidas)):
        _gravar(t, tab_dir / f"{nome}.csv")

    # 7. EDA
    cfg.log("[7/8] Tabelas e gráficos...")
    tabs = eda.tabelas_eda(df)
    for nome, t in tabs.items():
        _gravar(t, tab_dir / f"{nome}.csv")
    figs = graficos.gerar_todos(df, tabs, funil, grao, sel, q, cfg.min_palavras, graf_dir, aviso=cfg.log)

    # 8. exportações e relatório
    cfg.log("[8/8] Exportando bases e relatório...")
    base_out = df.drop(columns=[c for c in df.columns if c.startswith("_")]).copy()
    base_out.loc[base_out["flag_confidencial"], COL_DESCRICAO] = pd.NA   # vaga confidencial nunca sai com o texto
    _gravar(base_out, saida / "vagas_base_selecionada.csv")
    ctx_cols = [c for c in usar if CATALOGO[c].uso in ("contexto", "nivel") and c not in COLS_CRUZAMENTO_FIXAS]
    cols_cruz = [c for c in COLS_CRUZAMENTO_FIXAS + ctx_cols if c in base_out.columns]
    cruz = base_out.loc[base_out["apta_cruzamento"], cols_cruz]
    _gravar(cruz, saida / "vagas_para_cruzamento.csv")

    cmd = "uv run vagas-skills"
    ctx = {"escopo": cfg.escopo is not None, "arquivo": arq, "gerado_em": datetime.now().strftime("%d/%m/%Y %H:%M"), "cabecalho": cab, "grao": grao,
           "selecao": sel, "perfil": perfil, "funil": funil, "qualidade": q, "titulos": cmp_tit, "col_titulo": col_tit,
           "col_titulo_motivo": motivo_tit, "repetidas": repetidas, "niveis_nao_rec": nao_rec, "consistencia": cons,
           "redundancias": red, "tabelas": tabs, "graficos": figs, "resumo_base": resumo_base, "comando_proximo": cmd}
    ctx["alertas"] = avisos_escopo + gerar_alertas(ctx)
    (saida / "relatorio.html").write_text(relatorio.montar(ctx), encoding="utf-8")

    resumo = {
        "arquivo": str(arq), "formato": {"tipo": fmt.tipo, "sep": fmt.sep, "encoding": fmt.encoding},
        "cabecalho": cab, "grao": {k: v for k, v in grao.items() if not k.startswith("_")}, "base": resumo_base,
        "colunas_selecionadas": usar, "decisoes": sel["decisao"].value_counts().to_dict(),
        "funil": funil.to_dict("records"), "qualidade_texto": q, "coluna_titulo_recomendada": col_tit,
        "vagas_aptas": int(len(cruz)), "alertas": ctx["alertas"], "comando_proximo": cmd,
        "segundos": round(time.time() - t0, 1),
    }
    (saida / "resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    cfg.log(f"\nPronto em {resumo['segundos']}s -> {saida}\n  relatorio.html | vagas_para_cruzamento.csv ({len(cruz)} vagas) | tabelas/ | graficos/")
    return resumo
