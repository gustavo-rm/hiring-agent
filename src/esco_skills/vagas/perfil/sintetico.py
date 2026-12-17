"""Gerador de CSV SINTÉTICO com o schema real da tabela de vagas (144 colunas).

Serve para testar o pipeline sem os dados reais:
    uv run esco-perfil-vagas --gerar-exemplo input/vagas_sinteticas.csv --n-vagas 3000
Tudo é inventado (nomes, matrículas, textos); a estrutura imita o que se espera da tabela real:
snapshots mensais x candidatos, descrições em HTML, vagas vazias/curtas/em inglês/repetidas, nulos, etc.
"""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from esco_skills.vagas.catalogo import ler_schema

CARGOS = [
    ("Engenheiro de Dados", "Tecnologia", ["Python", "SQL", "Spark", "ETL", "AWS", "modelagem de dados"]),
    ("Desenvolvedor Java", "Tecnologia", ["Java", "Spring Boot", "microsserviços", "APIs REST", "Docker", "Git"]),
    ("Cientista de Dados", "Tecnologia", ["Python", "machine learning", "estatística", "SQL", "visualização de dados"]),
    ("Analista de Dados", "Dados e Analytics", ["SQL", "Power BI", "Excel", "indicadores", "dashboards"]),
    ("Analista de Crédito", "Crédito", ["análise de crédito", "risco", "Excel", "relacionamento com clientes"]),
    ("Analista de Riscos", "Riscos", ["gestão de riscos", "modelagem", "Basileia", "controles internos"]),
    ("Analista de Marketing", "Marketing", ["campanhas", "redes sociais", "CRM", "análise de métricas"]),
    ("Analista de Recursos Humanos", "Pessoas", ["recrutamento e seleção", "folha de pagamento", "treinamento"]),
    ("Gerente de Projetos", "Tecnologia", ["gestão de projetos", "metodologias ágeis", "orçamento", "liderança"]),
    ("Gerente Comercial", "Varejo", ["gestão de equipes", "metas comerciais", "negociação", "produtos financeiros"]),
    ("Especialista em Segurança da Informação", "Tecnologia", ["segurança da informação", "SIEM", "ISO 27001", "pentest"]),
    ("Product Owner", "Tecnologia", ["backlog", "Scrum", "discovery", "priorização"]),
    ("Designer de Produto", "Tecnologia", ["Figma", "pesquisa com usuários", "design system", "prototipação"]),
    ("Analista Contábil", "Finanças", ["conciliação contábil", "balanço", "tributos", "ERP"]),
    ("Auditor Interno", "Auditoria", ["auditoria", "controles internos", "compliance", "relatórios"]),
    ("Assistente Administrativo", "Operações", ["rotinas administrativas", "atendimento", "Excel", "organização de arquivos"]),
    ("Advogado", "Jurídico", ["contratos", "direito bancário", "contencioso", "pareceres"]),
    ("Analista de Cobrança", "Crédito", ["negociação", "cobrança", "atendimento ao cliente", "sistemas de cobrança"]),
]
NIVEIS = [("Estagiário", 1800, 2500), ("Júnior", 4000, 6500), ("Pleno", 7000, 11000), ("Sênior", 11500, 17000),
          ("Especialista", 14000, 22000), ("Coordenador", 17000, 26000), ("Gerente", 24000, 38000),
          ("Superintendente", 35000, 55000), ("Diretor", 50000, 90000)]
PESOS_NIVEL = [0.05, 0.14, 0.30, 0.22, 0.10, 0.07, 0.08, 0.03, 0.01]
UFS = [("SP", "Sudeste", "São Paulo"), ("RJ", "Sudeste", "Rio de Janeiro"), ("MG", "Sudeste", "Belo Horizonte"),
       ("PR", "Sul", "Curitiba"), ("RS", "Sul", "Porto Alegre"), ("BA", "Nordeste", "Salvador"),
       ("PE", "Nordeste", "Recife"), ("DF", "Centro-Oeste", "Brasília")]
STATUS = ["Aberta", "Em seleção", "Fechada", "Cancelada", "Congelada"]
MODELOS = ["Recrutamento Interno", "Recrutamento Externo", "Banco de Talentos", "Consultoria"]
MESES = 18


def _descricao(rng, titulo, skills, nivel) -> str:
    r = rng.random()
    if r < 0.07:
        return ""
    if r < 0.11:
        return rng.choice(["a definir", "N/A", "ver descrição", "teste"])
    if r < 0.17:  # inglês
        return (f"<p><b>Requirements</b></p><ul><li>Experience with {skills[0]} and {skills[1]}</li>"
                f"<li>Strong knowledge of {skills[2 % len(skills)]}</li></ul><p>You will work with the team on our projects.</p>")
    if r < 0.23:
        return f"Vaga para {titulo}."  # curta
    if r < 0.30:  # texto padrão repetido entre vagas
        return ("<p>Atuar nas atividades da área, com foco em resultados, apoiando a equipe e os clientes internos, "
                "conforme as responsabilidades do cargo e as diretrizes da instituição.</p>")
    blocos = [f"<p><b>Sobre a vaga</b></p><p>Buscamos um(a) {titulo} {nivel} para atuar com {skills[0]} em um time multidisciplinar "
              "e colaborar com as áreas de negócio.</p>"]
    if rng.random() < 0.85:
        blocos.append("<p><b>Responsabilidades</b></p><ul>" + "".join(
            f"<li>Desenvolver atividades de {s} para apoiar a área</li>" for s in skills[:3]) + "</ul>")
    if rng.random() < 0.85:
        blocos.append("<p><b>Requisitos</b></p><ul>" + "".join(
            f"<li>Experiência com {s}</li>" for s in skills[1:5]) + "<li>Ensino superior completo ou em andamento</li></ul>")
    if rng.random() < 0.5:
        blocos.append("<p><b>Diferenciais</b></p><ul><li>Inglês intermediário</li><li>Trabalho em equipe</li></ul>")
    txt = "".join(blocos)
    return txt if rng.random() < 0.8 else txt.replace("<p>", "").replace("</p>", "\n").replace("<b>", "").replace("</b>", "")


def gerar_csv(destino: str | Path, n_vagas: int = 3000, seed: int = 7, schema_path: str | Path | None = None,
              sep: str = ";") -> Path:
    rng = np.random.default_rng(seed)
    schema = ler_schema(schema_path)
    cols = [r["nome"] for r in schema]
    inicio = np.datetime64("2025-01-01")
    snaps = [str(np.datetime64("2025-01-31") + np.timedelta64(30 * i, "D")) for i in range(MESES + 1)]
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)

    with open(destino, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=sep)
        w.writerow(cols)
        for i in range(n_vagas):
            cod = 5_000_000 + i * 7 + int(rng.integers(0, 5))
            cargo, area, skills = CARGOS[int(rng.integers(len(CARGOS)))]
            ni = int(rng.choice(len(NIVEIS), p=PESOS_NIVEL))
            nivel, smin, smax = NIVEIS[ni]
            rotulo_nivel = nivel if rng.random() > 0.08 else rng.choice(["", "Analista Pl II", "N/I", "Sr"])
            titulo = f"{cargo} {nivel}" if rng.random() < 0.6 else cargo
            uf, regiao, cidade = UFS[int(rng.choice(len(UFS), p=[.45, .12, .1, .08, .06, .07, .06, .06]))]
            criada = inicio + np.timedelta64(int(rng.integers(0, 30 * (MESES - 1))), "D")
            status = str(rng.choice(STATUS, p=[.18, .22, .42, .13, .05]))
            dur = int(rng.lognormal(3.6, 0.6))
            fechada = str(criada + np.timedelta64(dur, "D")) if status == "Fechada" else ""
            cancel = str(criada + np.timedelta64(int(dur * .6), "D")) if status == "Cancelada" else ""
            descricao = _descricao(rng, titulo, skills, nivel)
            confid = "S" if rng.random() < 0.03 else "N"
            vmin = round(float(rng.uniform(smin, smax * .9)), 2) if rng.random() > .08 else 0.0
            vmax = round(vmin * float(rng.uniform(1.1, 1.5)), 2) if vmin else 0.0
            if rng.random() < 0.01:
                vmin, vmax = vmax, vmin  # inconsistência proposital
            fim = np.datetime64(fechada or cancel or "2026-06-30")
            validos = [s for s in snaps if criada <= np.datetime64(s) <= fim + np.timedelta64(31, "D")] or [snaps[-1]]
            n_cand = 0 if status == "Cancelada" else int(rng.integers(0, 5))
            for k, snap in enumerate(validos):
                ultimo = k == len(validos) - 1
                for c in range(max(n_cand if ultimo else min(n_cand, 2), 1)):
                    row = dict.fromkeys(cols, "")
                    row.update({
                        "data_referencia": snap, "ano_mes": snap[:7].replace("-", ""), "anomesdia": snap.replace("-", ""),
                        "origem_registro": str(rng.choice(["PEOPLE", "HUB"], p=[.7, .3])), "codigo_requisicao_vaga": cod,
                        "posicao_expandida": "N", "codigo_requisicao_posicao": f"{cod}-1", "codigo_posicao": f"P{cod % 100000}",
                        "codigo_estabelecimento_vaga": f"E{int(rng.integers(100, 999))}",
                        "status_people": status if ultimo else "Em seleção", "status_codigo": {"Aberta": "010", "Em seleção": "050",
                        "Fechada": "090", "Cancelada": "099", "Congelada": "060"}[status if ultimo else "Em seleção"],
                        "dt_status_atual": snap, "itau_vaga_efetiva": "S" if rng.random() > .1 else "N",
                        "valor_minimo_contratacao": vmin if vmin else "", "valor_maximo_contratacao": vmax if vmax else "",
                        # a descrição às vezes some no snapshot mais recente (testa o fallback p/ histórico)
                        "descricao_vaga": "" if (ultimo and k > 0 and rng.random() < 0.05) else descricao,
                        "data_criacao_vaga": str(criada), "dt_inclusao_registro": f"{snap} 03:00:00.000",
                        "data_fechamento_vaga": fechada if ultimo else "", "data_cancelamento": cancel if ultimo else "",
                        "motivo_cancelamento": "Reestruturação" if cancel and ultimo else "",
                        "cancelada_por": f"Fulano {int(rng.integers(1, 50))}" if cancel and ultimo else "",
                        "aprovada_por": f"Gestor {int(rng.integers(1, 80))}",
                        "nome_modelo_recrutamento": str(rng.choice(MODELOS)), "tipo_origem_vaga": str(rng.choice(["Nova", "Reposição"])),
                        "recrutamento_externo": "S" if rng.random() > .4 else "N", "codigo_cargo_vaga": f"C{sum(map(ord, cargo)) % 9000 + 1000}",
                        "descricao_cargo_vaga": cargo if rng.random() > .02 else "", "nome_titulo_vaga": titulo,
                        "codigo_nivel_cargo_vaga": f"N{ni + 1}", "descricao_nivel_cargo": rotulo_nivel,
                        "complexidade_categoria": ["Baixa", "Média", "Alta"][min(ni // 3, 2)], "efetivos": "S", "confidencial": confid,
                        "pcd": "N", "numfunc_gestor": f"F{int(rng.integers(100000, 999999))}",
                        "dias_em_aberto": int((np.datetime64(snap) - criada).astype(int)),
                        "dias_restantes_sla": int(45 - (np.datetime64(snap) - criada).astype(int)),
                        "status_em_aberto": "N" if status in ("Fechada", "Cancelada") and ultimo else "S",
                        "status_sla_selecao": str(rng.choice(["No prazo", "Atrasada", "Crítica"], p=[.6, .3, .1])),
                        "funcional_recrutador_hub": f"F{int(rng.integers(100000, 999999))}",
                        "nome_perfil_vaga_hub": f"Perfil {cargo}", "numero_score_complexidade_hub": int(rng.integers(1 + ni, 4 + ni)),
                        "nome_tipo_vaga_hub": str(rng.choice(["Efetiva", "Temporária"], p=[.9, .1])),
                        "codigo_departamento_vaga": f"D{int(rng.integers(1000, 1100))}", "area_executiva_vaga": area,
                        "nome_completo_departamento": f"Departamento de {area} {int(rng.integers(1, 6))}",
                        "nome_titular_departamento": f"Titular {int(rng.integers(1, 40))}",
                        "descricao_agrupamento_executivo_departamento": f"Diretoria {area}",
                        "nome_empresa_departamento": "Empresa do Grupo S.A.", "estado": uf, "cidade": cidade,
                        "bairro": f"Bairro {int(rng.integers(1, 300))}", "regiao_brasil": regiao, "polo_vaga": cidade,
                        "nome_comunidade": f"Comunidade {area}", "nome_squad_comunidade": f"Squad {int(rng.integers(1, 30))}",
                        "nome_papel_comunidade": cargo if area == "Tecnologia" else "",
                        "parceiro_1": f"Parceiro {int(rng.integers(1, 20))}",
                        "flag_vaga_pcd": "S" if rng.random() < .04 else "N", "flag_vaga_afirmativa": "S" if rng.random() < .08 else "N",
                        "flag_diversidade_mulheres": "S" if rng.random() < .05 else "N",
                        "id_candidato": int(rng.integers(10_000_000, 99_999_999)) if n_cand else "",
                        "tipo_pretendente": str(rng.choice(["Interno", "Externo"])) if n_cand else "",
                    })
                    for h in range(1, int(rng.integers(3, 8))):  # hierarquia só até um nível aleatório
                        row[f"codigo_departamento_hierarquia_{h}"] = f"H{h}{int(rng.integers(10, 99))}"
                        row[f"nome_completo_departamento_hierarquia_{h}"] = f"Nível {h} - {area}"
                        row[f"nome_titular_departamento_hierarquia_{h}"] = f"Titular H{h}-{int(rng.integers(1, 30))}"
                    w.writerow([row[c] for c in cols])
    return destino
