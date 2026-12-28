"""Orquestra a análise: cada etapa roda isolada (se uma falhar, as outras continuam e o relatório avisa)."""
from __future__ import annotations

import json
import time
import traceback
from pathlib import Path

import numpy as np
import pandas as pd

from . import associacao, carga, diagnosticos, graficos as G, descricoes, indicadores, lexico, tempo
from . import config as C

COLUNAS_PII = ["numfunc", "funcional", "nome_titular", "aprovada_por", "cancelada_por", "parceiro_", "id_candidato", "nome_pessoa", "recrutador"]


class Resultado(dict):
    """Acumula tabelas, gráficos e achados. Cada gráfico: (arquivo, título, seção, leitura)."""

    def __init__(self):
        super().__init__(tabelas={}, graficos=[], achados=[], alertas=[], etapas=[], kpis={}, meta={})

    def tabela(self, nome: str, df: pd.DataFrame | None):
        if df is not None and len(df):
            self["tabelas"][nome] = df

    def grafico(self, arquivo, titulo, secao, leitura=""):
        if arquivo:
            self["graficos"].append((arquivo, titulo, secao, leitura))


def _etapa(R: Resultado, cfg: C.Config, nome: str, fn, *args, **kw):
    t = time.time()
    try:
        out = fn(*args, **kw)
        R["etapas"].append({"etapa": nome, "ok": True, "segundos": round(time.time() - t, 1), "erro": ""})
        return out
    except Exception as e:   # noqa: BLE001 - a etapa não pode derrubar o restante
        R["etapas"].append({"etapa": nome, "ok": False, "segundos": round(time.time() - t, 1), "erro": f"{type(e).__name__}: {e}"})
        cfg.log(f"      ! etapa '{nome}' pulada: {type(e).__name__}: {e}")
        if not cfg.silencioso:
            traceback.print_exc()
        return None


def _p(x, d=0):
    return "n/d" if x is None or x != x else f"{x * 100:.{d}f}%"


def executar(cfg: C.Config, df_demo: pd.DataFrame | None = None) -> Resultado:
    R = Resultado()
    pasta = Path(cfg.saida)
    (pasta / "tabelas").mkdir(parents=True, exist_ok=True)
    graf = pasta / "graficos"

    # 1) carga ---------------------------------------------------------------------------------------
    cfg.log("[1/7] Lendo e deduplicando (1 linha por vaga)...")
    if df_demo is not None:
        tmp = pasta / "_demo_origem.csv"
        df_demo.to_csv(tmp, sep=";", index=False)
        cfg.arquivo = tmp
    base, meta = carga.ler_base(cfg)
    if cfg.demo and df_demo is not None:
        Path(cfg.arquivo).unlink(missing_ok=True)
    for nome, t in meta.pop("escopo_tabelas", {}).items():
        R.tabela(nome, t)
    R["alertas"].extend(meta.pop("escopo_avisos", []))
    R["meta"] = meta
    cfg.log(f"      {meta['linhas_lidas']:,} linhas -> {meta['vagas']:,} vagas".replace(",", "."))
    derivadas = {"nivel_normalizado", "n_palavras_descricao", "idioma_descricao", "flag_cancelada", "flag_confidencial", "n_snapshots"}
    faltam = [c for c in meta["colunas_ausentes"] if c not in derivadas]
    if faltam:
        R["alertas"].append(f"{len(faltam)} colunas esperadas não existem no arquivo ({', '.join(faltam[:12])}{'...' if len(faltam) > 12 else ''}): "
                            "as análises que dependem delas foram puladas automaticamente.")
    df = carga.preparar(base, cfg, meta)
    for o in meta.get("observacoes", []):
        R["alertas"].append(o)

    # 2) texto (features) -----------------------------------------------------------------------------
    mat = rot = ok = None
    if not cfg.sem_texto and "_texto_norm" in df:
        cfg.log("[2/7] Extraindo skills, anos de experiência e formação do texto...")
        r = _etapa(R, cfg, "extração de texto", descricoes.extrair_features, df)
        if r:
            df, mat, rot, ok = r
    else:
        cfg.log("[2/7] Texto: pulado.")

    # 3) indicadores e tempo --------------------------------------------------------------------------
    cfg.log("[3/7] Indicadores e análise temporal...")
    curvas_geral = _etapa(R, cfg, "curvas de fechamento", tempo.curvas, df)
    R["kpis"] = _etapa(R, cfg, "indicadores globais", indicadores.kpis_globais, df, meta, curvas_geral) or {}
    base_cancel = R["kpis"].get("pct_cancelada_entre_encerradas", np.nan)
    kseg = {}
    for col in C.SEGMENTOS:
        k = _etapa(R, cfg, f"kpis por {col}", indicadores.kpis_segmento, df, col, cfg.min_n)
        if k is not None:
            kseg[col] = k
            R.tabela(f"kpi_por_{col}", k)
    R["kpi_seg"] = kseg

    fluxo = _etapa(R, cfg, "fluxo mensal", tempo.fluxo_mensal, df)
    R.tabela("fluxo_mensal", fluxo)
    R.tabela("curva_geral", curvas_geral["geral"] if curvas_geral else None)
    cs_nivel = _etapa(R, cfg, "curvas por nível", tempo.curvas, df, "nivel_normalizado", 7, cfg.min_n) or {}
    cs_area = _etapa(R, cfg, "curvas por área", tempo.curvas, df, "area_executiva_vaga", 6, cfg.min_n) or {}
    if cs_nivel:
        tam = df["nivel_normalizado"].value_counts().to_dict()
        R.tabela("tempo_por_nivel", tempo.tabela_curvas(cs_nivel, "nivel", tam))
    if cs_area:
        R.tabela("tempo_por_area", tempo.tabela_curvas(cs_area, "area", df["area_executiva_vaga"].value_counts().to_dict()))
    coorte = _etapa(R, cfg, "coorte trimestral", tempo.coorte_trimestral, df)
    R.tabela("coorte_trimestral", coorte)
    saz = _etapa(R, cfg, "sazonalidade", tempo.sazonalidade, df) or {}
    for k, v in saz.items():
        R.tabela(k, v)
    idade_ab = _etapa(R, cfg, "idade das abertas", tempo.idade_das_abertas, df)
    R.tabela("idade_das_abertas", idade_ab)
    conc, conc_m = {}, {}
    for col, rot_ in (("cargo_base", "cargo_base"), (C.TITULO, "titulo"), ("nome_comunidade", "comunidade")):
        if col in df:
            t, m = indicadores.concentracao(df[col], rot_)
            if len(t):
                conc[col], conc_m[col] = t, m
                R.tabela(f"concentracao_{rot_}", t)
    R["lacunas_tempo"] = tempo.lacunas_de_tempo(df)

    # 4) associações ----------------------------------------------------------------------------------
    cfg.log("[4/7] Associações, regras e desfechos...")
    A = _etapa(R, cfg, "associações", associacao.executar, df, cfg) or {}
    R["assoc"] = A
    if A.get("cramer_pares") is not None:
        R.tabela("cramer_pares", A["cramer_pares"])
    for nome, r in (A.get("desfecho_rank") or {}).items():
        R.tabela(f"desfecho_{nome}_ranking_colunas", r)
        R.tabela(f"desfecho_{nome}_por_categoria", A["desfecho_cat"].get(nome))
        R.tabela(f"desfecho_{nome}_regras", A["desfecho_regras"].get(nome))
    for t in A.get("numericas") or []:
        R.tabela(f"numerica_{t['variavel'].iat[0]}_vs_categoricas", t)
    R.tabela("regras_associacao_pares", (A.get("regras_pares") if A.get("regras_pares") is not None else pd.DataFrame()).head(300))
    if A.get("spearman") is not None:
        R.tabela("correlacao_spearman", A["spearman"].reset_index().rename(columns={"index": "variavel"}))
    if A.get("dominadas"):
        R.tabela("colunas_redundantes", pd.DataFrame([{"coluna_descartada": b, "mantida_no_lugar": a} for b, a in A["dominadas"].items()]))

    # 5) texto ----------------------------------------------------------------------------------------
    T: dict = {}
    if mat is not None:
        cfg.log("[5/7] Análise de texto (skills, termos distintivos, co-ocorrência)...")
        T["prev_nivel"] = _etapa(R, cfg, "skills por nível", descricoes.prevalencia, df, mat, rot, ok, "nivel_normalizado", cfg.min_n)
        T["prev_area"] = _etapa(R, cfg, "skills por área", descricoes.prevalencia, df, mat, rot, ok, "area_executiva_vaga", cfg.min_n)
        T["prev_geral"] = _etapa(R, cfg, "skills geral", descricoes.prevalencia, df, mat, rot, ok, None, cfg.min_n)
        T["co"] = _etapa(R, cfg, "co-ocorrência de skills", descricoes.cooccorrencia, mat, rot, ok, cfg.min_n)
        T["anos"] = _etapa(R, cfg, "anos por nível", descricoes.anos_por_grupo, df, ok)
        for g, nome in (("nivel_normalizado", "nivel"), ("area_executiva_vaga", "area")):
            T[f"dist_{nome}"] = _etapa(R, cfg, f"termos distintivos por {nome}", descricoes.termos_distintivos, df, ok, g, cfg.min_n)
        T["dist_titulo_nivel"] = _etapa(R, cfg, "termos de título", descricoes.termos_distintivos, df, ok, "nivel_normalizado", cfg.min_n, True)
        T["rep_resumo"], T["rep"] = _etapa(R, cfg, "descrições repetidas", descricoes.modelos_repetidos, df) or ({}, pd.DataFrame())
        for k, nome in (("prev_nivel", "skills_por_nivel"), ("prev_area", "skills_por_area"), ("prev_geral", "skills_geral"), ("co", "skills_coocorrencia"),
                        ("anos", "experiencia_formacao_por_nivel"), ("dist_nivel", "termos_distintivos_por_nivel"),
                        ("dist_area", "termos_distintivos_por_area"), ("dist_titulo_nivel", "termos_titulo_por_nivel"), ("rep", "descricoes_repetidas")):
            R.tabela(nome, T.get(k))
    R["texto"] = T

    # 6) diagnósticos ---------------------------------------------------------------------------------
    cfg.log("[6/7] Diagnósticos de qualidade...")
    D: dict = {}
    D["completude"] = _etapa(R, cfg, "completude", diagnosticos.completude_geral, df)
    D["comp_mensal"] = _etapa(R, cfg, "completude mensal", diagnosticos.completude_mensal, df)
    D["deriva"] = _etapa(R, cfg, "deriva", diagnosticos.deriva, D["comp_mensal"])
    D["consist"] = _etapa(R, cfg, "consistência", diagnosticos.consistencia, df)
    D["outliers"] = _etapa(R, cfg, "outliers", diagnosticos.outliers, df)
    sal = _etapa(R, cfg, "salário por nível", diagnosticos.salario_por_nivel, df, cfg.min_n) or (None, pd.DataFrame())
    D["sal"], D["sal_inv"] = sal
    for k, nome in (("completude", "completude_colunas"), ("comp_mensal", "completude_mensal"), ("deriva", "deriva_completude"),
                    ("consist", "consistencia"), ("outliers", "outliers"), ("sal", "salario_por_nivel"), ("sal_inv", "salario_inversoes")):
        R.tabela(nome, D.get(k))
    R["diag"] = D

    # 7) gráficos --------------------------------------------------------------------------------------
    cfg.log("[7/7] Gráficos...")
    _graficos(R, cfg, df, graf, fluxo, curvas_geral, cs_nivel, cs_area, coorte, saz, idade_ab, conc, kseg, base_cancel, A, T, D, idade_ab)

    # tabela final por vaga (sem texto e sem PII) para o cruzamento posterior
    R["base_analitica"] = _base_analitica(df, mat, ok)
    R["achados"] = achados(R, df, cfg)
    R["df"] = df
    return R


def _graficos(R, cfg, df, graf, fluxo, curvas_geral, cs_nivel, cs_area, coorte, saz, idade_ab, conc, kseg, base_cancel, A, T, D, _):
    def g(secao, titulo, leitura, fn, *a, **k):
        arq = _etapa(R, cfg, f"gráfico: {titulo}", fn, *a, **k)
        R.grafico(arq, titulo, secao, leitura)

    g("Panorama", "Situação das vagas", "Quantas vagas estão abertas, fechadas e canceladas na data de corte.", G.g_situacao, df, graf)
    if fluxo is not None:
        g("Panorama", "Vagas criadas e encerradas por mês", "Se a demanda (criadas) acompanha a capacidade de encerrar.", G.g_fluxo, fluxo, graf)
        g("Panorama", "Estoque de vagas abertas", "Backlog mensal: sobe quando entram mais vagas do que saem.", G.g_backlog, fluxo, graf)
    if saz.get("criacao_ano_mes") is not None:
        g("Panorama", "Sazonalidade de criação", "Meses de pico e vale por ano.", G.g_sazonal, saz["criacao_ano_mes"], graf)
    if curvas_geral:
        g("Tempo", "Fechar ou cancelar ao longo do tempo", "Probabilidade acumulada em N dias, já corrigida pelas vagas ainda abertas.", G.g_cif_geral, curvas_geral["geral"], graf)
    if cs_nivel:
        g("Tempo", "Probabilidade de fechar, por nível", "Níveis mais altos demoram mais?", G.g_cif_por, cs_nivel, "nível", "05_cif_por_nivel.png", graf,
          ("junior", "pleno", "senior", "gerente"))
    if cs_area:
        g("Tempo", "Probabilidade de fechar, por área", "Áreas mais rápidas e mais lentas.", G.g_cif_por, cs_area, "área executiva", "06_cif_por_area.png", graf)
    g("Tempo", "Dias até fechar, por nível", "Distribuição do tempo de fechamento (só vagas fechadas).", G.g_box_dias, df, graf)
    if coorte is not None:
        g("Tempo", "Coortes trimestrais", "Se o desempenho melhora ou piora com o tempo.", G.g_coorte, coorte, graf)
    if idade_ab is not None:
        g("Tempo", "Idade das vagas abertas", "Onde está o estoque envelhecido.", G.g_idade_abertas, idade_ab, graf)
    if base_cancel == base_cancel:
        seg_rank = []
        rk = (A.get("desfecho_rank") or {}).get("cancelada")
        if rk is not None and len(rk):
            seg_rank = [c for c in rk["coluna"] if c in kseg][:3]
        for i, c in enumerate(seg_rank or [c for c in ("area_executiva_vaga", "nome_modelo_recrutamento", "nivel_normalizado") if c in kseg][:3]):
            g("Cancelamento", f"Taxa de cancelamento por {c}", "Segmentos acima da linha tracejada cancelam mais que a média.",
              G.g_taxa_segmento, kseg[c], c, base_cancel, f"08_cancelamento_{i + 1}_{c[:28]}.png", graf)
    if A.get("cramer_matriz") is not None:
        g("Associações", "Associação entre colunas categóricas", "V próximo de 1 = uma coluna repete a outra (candidata a descarte antes do cruzamento).",
          G.g_matriz, A["cramer_matriz"], "09_matriz_cramer.png", graf, "Associação entre colunas (Cramér's V)", "0 = independentes; 1 = uma determina a outra")
    if A.get("desfecho_rank"):
        g("Associações", "Variáveis associadas a cada desfecho", "Quais colunas mais explicam cancelamento, lentidão, SLA estourado e descrição inútil.",
          G.g_desfecho_rank, A["desfecho_rank"], None, graf)
    for nome in ("cancelada", "lenta"):
        cat = (A.get("desfecho_cat") or {}).get(nome)
        if cat is not None and len(cat):
            base = float(cat["taxa_base"].iat[0])
            g("Associações", f"Categorias que mudam a taxa de {nome}", "Pontos com IC fora da linha tracejada diferem da média.", G.g_lift, cat, nome, base, f"11_lift_{nome}.png", graf)
        rg = (A.get("desfecho_regras") or {}).get(nome)
        if rg is not None and len(rg):
            g("Associações", f"Combinações que elevam {nome}", "Regras com 1 ou 2 condições, só quando a combinação acrescenta informação.", G.g_regras, rg, nome, f"12_regras_{nome}.png", graf)
    if A.get("spearman") is not None:
        g("Associações", "Correlação entre variáveis numéricas", "Spearman (ordem), robusto a outliers.", G.g_matriz, A["spearman"], "12b_spearman.png", graf,
          "Correlação de Spearman", "−1 a +1", True)
    if "valor_maximo_contratacao" in df:
        g("Qualidade", "Faixa salarial por nível", "Deve crescer com o nível; inversões indicam dado suspeito.", G.g_salario, df, graf)
    for col, ch in conc.items():
        if col == "cargo_base":
            g("Cargos", "Concentração dos cargos", "Poucos cargos concentram a maior parte das vagas? Afeta o esforço de revisar cargos.", G.g_pareto, ch, "cargos (sem nível)", "13b_pareto_cargos.png", graf)
    if T.get("prev_nivel") is not None and len(T["prev_nivel"]):
        g("Texto", "Skills por nível", "Skills e requisitos citados, por nível.", G.g_prevalencia, T["prev_nivel"], graf)
    if T.get("prev_area") is not None and len(T["prev_area"]):
        g("Texto", "Skills por área", "Quais skills diferenciam as áreas (ordenadas pela diferença entre áreas).", G.g_prevalencia, T["prev_area"], graf,
          26, "área executiva", "14b_prevalencia_por_area.png", True)
    if T.get("co") is not None:
        g("Texto", "Skills que aparecem juntas", "Pares de skills que costumam vir no mesmo texto.", G.g_coocorrencia, T["co"], graf)
    if T.get("anos") is not None:
        g("Texto", "Anos de experiência pedidos", "Experiência pedida por nível.", G.g_anos, T["anos"], graf)
    g("Texto", "Tamanho das descrições", "Distribuição de palavras e corte de descrição útil.", G.g_palavras, df, graf)
    if D.get("comp_mensal") is not None:
        g("Qualidade", "Preenchimento das colunas no tempo", "Quedas bruscas indicam mudança de processo ou sistema.", G.g_completude, D["comp_mensal"], graf)


def _base_analitica(df: pd.DataFrame, mat, ok) -> pd.DataFrame:
    """Uma linha por vaga com as derivadas úteis ao cruzamento. Sem texto da descrição e sem colunas de pessoas."""
    cols = [c for c in (C.CHAVE, C.TITULO, "cargo_base", C.CARGO, "nivel_normalizado", "nivel_ordem", "situacao", C.CRIACAO, C.FECHAMENTO,
                        C.CANCELAMENTO, "dias_ate_fechar", "area_executiva_vaga", "nome_comunidade", "estado", "polo_vaga", "confidencial",
                        "n_palavras_descricao", "descricao_util", "idioma_descricao", "anos_exp", "n_skills_lexico", *lexico.FORMACAO, "valor_minimo_contratacao",
                        "valor_maximo_contratacao") if c in df]
    out = df[cols].copy()
    if mat is not None and ok is not None:
        rotulos = np.array([r for _, r, _ in lexico.LEXICO], dtype=object)
        out["skills_lexico"] = ["|".join(rotulos[row]) if row.any() else "" for row in mat]
    return out


# ------------------------------------------------------------------------------------------------ achados
def achados(R: Resultado, df: pd.DataFrame, cfg: C.Config) -> list[str]:
    """Frases geradas a partir dos números (nunca afirmam causalidade)."""
    k, A, T, D = R["kpis"], R.get("assoc") or {}, R.get("texto") or {}, R.get("diag") or {}
    a: list[str] = []
    if k:
        a.append(f"{k['vagas']:,}".replace(",", ".") + f" vagas únicas: {_p(k['pct_fechadas'])} fechadas, {_p(k['pct_canceladas'])} canceladas e "
                 f"{_p(k['pct_abertas'])} ainda abertas (corte em {k['data_corte']}).")
        if "prob_fechar_ate_90d" in k and k["prob_fechar_ate_90d"] == k["prob_fechar_ate_90d"]:
            a.append(f"Chance estimada de fechar em até 90 dias: {_p(k['prob_fechar_ate_90d'])}; de ser cancelada nesse prazo: {_p(k['prob_cancelar_ate_90d'])} "
                     "(já considerando as vagas que ainda estão abertas).")
    for nome, rk in (A.get("desfecho_rank") or {}).items():
        if rk is not None and len(rk) and rk["cramer_v"].iat[0] >= .1:
            top = rk.iloc[0]
            a.append(f"Para '{nome.replace('_', ' ')}', a variável mais associada é {top['coluna']} (Cramér's V = {top['cramer_v']:.2f}, {top['forca']}).")
    cat = (A.get("desfecho_cat") or {}).get("cancelada")
    if cat is not None and len(cat):
        s = cat[cat["significativo"] & (cat["taxa"] > cat["taxa_base"])].head(2)
        for r in s.itertuples():
            a.append(f"Cancelamento é mais frequente em {r.coluna} = {r.categoria}: {_p(r.taxa)} contra {_p(r.taxa_base)} na base (n={r.n}).")
    reg = (A.get("desfecho_regras") or {}).get("cancelada")
    if reg is not None and len(reg):
        dois = reg[(reg["itens"] == 2) & (reg["direcao"] == "aumenta")].head(1)
        for r in dois.itertuples():
            a.append(f"Combinação com efeito além de cada condição isolada: {r.antecedente} → {_p(r.taxa)} de cancelamento (n={r.n}).")
    if A.get("dominadas"):
        a.append("Colunas que repetem outra (V ≥ 0,95) e podem sair do cruzamento: " + "; ".join(f"{b} (≈ {x})" for b, x in A["dominadas"].items()) + ".")
    tn = R["tabelas"].get("tempo_por_nivel")
    if tn is not None and len(tn) >= 2 and tn["mediana_dias_para_fechar"].notna().sum() >= 2:
        r = tn.dropna(subset=["mediana_dias_para_fechar"]).sort_values("mediana_dias_para_fechar")
        a.append(f"Tempo até fechar varia por nível: do mais rápido ({r['nivel'].iat[0]}, ~{r['mediana_dias_para_fechar'].iat[0]:.0f} dias para metade fechar) "
                 f"ao mais lento ({r['nivel'].iat[-1]}, ~{r['mediana_dias_para_fechar'].iat[-1]:.0f} dias).")
    if k.get("pct_desc_util") is not None:
        a.append(f"{_p(k['pct_desc_util'])} das descrições são utilizáveis (≥ {cfg.min_palavras} palavras); {_p(k.get('pct_desc_repetida'))} das vagas têm texto idêntico ao de outra.")
    if k.get("pct_cita_anos_experiencia") is not None:
        a.append(f"{_p(k['pct_cita_anos_experiencia'])} das vagas citam anos de experiência (extração por regra; confira no relatório antes de usar como filtro).")
    pg = T.get("prev_geral")
    if pg is not None and len(pg):
        a.append("Termos mais citados no texto: " + ", ".join(pg["termo"].head(6)) + ".")
    dv = D.get("deriva")
    if dv is not None and len(dv):
        r = dv.iloc[0]
        a.append(f"Preenchimento de {r['coluna']} mudou {r['variacao_pp']:+.0f} p.p. entre o início e o fim do período: provável mudança de processo/sistema; use com cuidado em comparações no tempo.")
    cs = D.get("consist")
    if cs is not None and len(cs):
        r = cs[cs["pct"] > .005].sort_values("pct", ascending=False).head(1)
        for x in r.itertuples():
            a.append(f"Inconsistência a revisar: {x.regra} ({x.vagas} vagas, {_p(x.pct, 1)}).")
    inv = D.get("sal_inv")
    if inv is not None and len(inv):
        a.append("Faixa salarial com inversão entre níveis (" + "; ".join(f"{x.nivel_superior} < {x.nivel_inferior}" for x in inv.itertuples()) + "): revisar a coluna de nível ou valores.")
    return a


# ------------------------------------------------------------------------------------------------ saída
def verificar_pii(pasta: Path) -> list[str]:
    """Procura nomes de colunas de pessoas nos CSVs gravados. Lista vazia = ok."""
    achados_ = []
    for f in Path(pasta).rglob("*.csv"):
        try:
            cab = f.read_text(encoding="utf-8-sig", errors="ignore").splitlines()[0].lower()
        except (OSError, IndexError):
            continue
        for p in COLUNAS_PII:
            if p in cab:
                achados_.append(f"{f.name}: cabeçalho contém '{p}'")
    return achados_


def gravar(R: Resultado, cfg: C.Config) -> dict:
    pasta = Path(cfg.saida)
    tdir = pasta / "tabelas"
    tdir.mkdir(parents=True, exist_ok=True)
    for nome, t in R["tabelas"].items():
        t.to_csv(tdir / f"{nome}.csv", sep=";", index=False, encoding="utf-8-sig")
    R["base_analitica"].to_csv(pasta / "base_analitica_vagas.csv", sep=";", index=False, encoding="utf-8-sig")
    pd.DataFrame(R["etapas"]).to_csv(tdir / "_execucao_etapas.csv", sep=";", index=False, encoding="utf-8-sig")
    if not cfg.sem_xlsx:
        try:
            with pd.ExcelWriter(pasta / "tabelas.xlsx") as w:
                for i, (nome, t) in enumerate(R["tabelas"].items()):
                    t.head(100000).to_excel(w, sheet_name=nome[:31] if len(nome) <= 31 else f"{i:02d}_{nome[:27]}", index=False)
        except ImportError:
            R["alertas"].append("openpyxl não instalado: tabelas.xlsx não foi gerado (os CSVs foram).")
    resumo = {"meta": {k: v for k, v in R["meta"].items() if k != "colunas_usadas"}, "indicadores": R["kpis"], "achados": R["achados"],
              "alertas": R["alertas"], "etapas": R["etapas"]}
    (pasta / "resumo.json").write_text(json.dumps(resumo, ensure_ascii=False, indent=2, default=lambda o: None if o != o else str(o)), encoding="utf-8")
    vaz = verificar_pii(pasta)
    if vaz:
        R["alertas"].append("ATENÇÃO: possível coluna de pessoas nas saídas: " + "; ".join(vaz))
    return resumo
