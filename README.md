# Itau-Gabarito — análise de vagas e skills

Analisa a tabela de vagas e extrai as skills das descrições com um LLM. Não usa dados externos.

## Estrutura

```
src/esco_skills/            (o nome do pacote é histórico)
├── core/                   paths, output, documents, texto, niveis
├── llm/                    cliente.py (ligação com o modelo) e extrator.py (prompt + validação)
├── vagas/                  tabela de vagas: escopo.py (filtros), catalogo, leitura, perfil/, analise/
├── relatorios/             gráficos e peças HTML
└── cli/                    um módulo por comando
```

## Fluxo

```powershell
uv sync --extra analise --group dev
uv run esco-perfil-vagas input\vagas.csv          # 1) escopo + base limpa            -> output\perfil_vagas\
uv run esco-analise-vagas                         # 2) análise avançada               -> output\analise_vagas\
uv run vagas-skills --cliente simulado --limit 20 # 3) testa a extração, sem modelo
uv run vagas-skills                               # 3) extração com o modelo interno  -> output\skills\
```

## Escopo do estudo

Aplicado por padrão em `esco-perfil-vagas` e `esco-analise-vagas` (`--sem-escopo` desliga):
não confidencial, sem indicação, criada em 2025 ou 2026 (`data_criacao_vaga`), nível júnior, pleno ou sênior e carreira em:
engenharia de TI, engenharia de dados, engenharia de analytics, cientista de dados, analista de dados e analytics,
de ciência de dados, de produtos digitais e de planejamento.

Confira depois de rodar, em `output\perfil_vagas\tabelas\`:

| arquivo | para quê |
|---|---|
| `escopo_funil.csv` | quantas vagas cada filtro removeu |
| `escopo_titulos.csv` | título/cargo → carreira reconhecida |
| `escopo_titulos_quase.csv` | ficaram fora mas parecem próximas: procure variações faltando |
| `escopo_valores_flags.csv` | valores das colunas de confidencial e indicação |

Variações de nome se ajustam em `vagas/escopo.py` (`ABREVIACOES` e `CARREIRAS`).

## Ligar o modelo interno

Implemente `ClienteEmpresa.enviar(prompt) -> str` em `llm/cliente.py`. O prompt está em `llm/extrator.py`.
A saída marca `evidencia_no_texto=False` quando o modelo cita um trecho que não está na vaga.

### Levar para outro computador (sem os dados)

```powershell
uv build
pip install "itau_gabarito-0.1.0-py3-none-any.whl[analise]"
```

## 1) Perfil da tabela de vagas — `esco-perfil-vagas` (rode ANTES da extração)

A tabela de vagas tem 144 colunas e, pelas colunas `data_referencia`/`anomesdia` e `id_candidato`, provavelmente
repete a mesma vaga em vários snapshots e candidatos. `esco-perfil-vagas` descobre isso nos seus dados, escolhe as
colunas que importam e entrega uma base com **1 linha por vaga** pronta para o `vagas-skills`.

```powershell
uv sync --extra analise --group dev                      # 1ª vez (pandas + matplotlib)
uv run esco-perfil-vagas input\vagas.csv                # análise completa (CSV ou .parquet com --extra parquet)
uv run esco-perfil-vagas input\vagas.csv --nrows 200000 # teste rápido nas primeiras linhas
uv run esco-perfil-vagas input\vagas.csv --rapido       # pula o perfil das 144 colunas
uv run esco-perfil-vagas --gerar-exemplo input\vagas_sinteticas.csv   # CSV sintético p/ testar sem dados reais
```

Opções: `--sep`, `--encoding` (padrão: detecta), `--chave` (padrão `codigo_requisicao_vaga`), `--nivel-selecao 1|2|3`
(só essenciais / + recomendadas, padrão / + opcionais), `--min-palavras` (descrição mínima para cruzar, padrão 15),
`--bloco` (linhas por bloco; reduza se faltar memória), `--saida`. A leitura é em blocos, então tabelas grandes cabem em memória.

**O que sai em `output/perfil_vagas/`**

| arquivo | conteúdo |
|---|---|
| `relatorio.html` | relatório único: alertas, grão, seleção de colunas, qualidade do texto, funil, gráficos |
| `vagas_para_cruzamento.csv` | **1 linha por vaga apta** (no escopo, não cancelada, com título, descrição utilizável e em pt, en ou es) |
| `vagas_base_selecionada.csv` | todas as vagas deduplicadas, colunas selecionadas + flags (`apta_cruzamento`, `idioma_descricao`, `nivel_normalizado`...) |
| `tabelas/perfil_colunas.csv` | perfil das 144 colunas: nulos, distintos, tamanho, mín/máx, datas implausíveis, valores mais frequentes |
| `tabelas/selecao_colunas.csv` | decisão por coluna (selecionada, rebaixada, opcional, descartada, pii_excluida) com o motivo |
| `tabelas/*.csv`, `graficos/*.png`, `resumo.json` | agregados da análise exploratória e gráficos |

**Como as colunas foram escolhidas** (catálogo em `vagas/catalogo.py`, uma decisão explícita para cada uma das 144):

| decisão | qtde | exemplos |
|---|---|---|
| essencial | 7 | `codigo_requisicao_vaga`, `descricao_vaga`, `nome_titulo_vaga`, `descricao_cargo_vaga`, `descricao_nivel_cargo`, `data_referencia`, `anomesdia` |
| recomendada | 38 | contexto (`area_executiva_vaga`, `nome_papel_comunidade`...), filtros de escopo (`status_people`, `confidencial`, `data_cancelamento`...), nível (`complexidade_categoria`...), local, prazos, faixa salarial |
| opcional (`--nivel-selecao 3`) | 40 | hierarquia 1–3 do departamento, flags de diversidade extras, marcos do fluxo de aprovação |
| descartada | 36 | códigos técnicos, hierarquia 4–12, bairro, duplicatas |
| pessoal (`pii`) | 23 | matrículas, nomes de gestor/recrutador/titular, `id_candidato`: **nunca** são gravados nas saídas |

A decisão do catálogo vem do **nome e tipo** das colunas; o perfil dos dados confirma ou rebaixa (coluna quase vazia ou
constante). Confira `tabelas/selecao_colunas.csv` e `tabelas/perfil_colunas.csv` — se alguma coluna tiver significado
diferente do que o nome sugere, ajuste `_BASE` em `catalogo.py`. As colunas de diversidade servem só para recortes
agregados, nunca para pontuar candidatos.

**Deduplicação**: fica o snapshot mais recente de cada `codigo_requisicao_vaga` (desempate por `dt_inclusao_registro`);
se a descrição/título/nível estiver vazio nesse snapshot, usa o último valor não vazio do histórico. Vagas
confidenciais saem sem o texto da descrição.

## 2) Análise avançada — `esco-analise-vagas`

Usa as 45 colunas selecionadas (prioridades 1–2 do catálogo) e gera tabelas, gráficos, indicadores e associações:
situação (aberta/fechada/cancelada) e tempo até fechar com **incidência acumulada de riscos concorrentes** (Aalen-Johansen),
indicadores por segmento, **associações** (Cramér's V, eta², Kruskal, regras com suporte/confiança/lift), colunas
redundantes, deriva ao longo do tempo, salários, e análise do texto (skills, anos de experiência, formação, termos distintivos).

```powershell
uv run esco-analise-vagas                              # lê output\perfil_vagas\vagas_base_selecionada.csv
uv run esco-analise-vagas input\vagas.csv              # ou a tabela completa
uv run esco-analise-vagas --demo                       # dados sintéticos com relações conhecidas (sem arquivo)
python -m esco_skills.cli.analise_vagas --demo            # idem, sem instalar o comando
```

Saída em `output\analise_vagas\`: `relatorio_analise_avancada.html`, `tabelas/*.csv`, `tabelas.xlsx`, `graficos/*.png`,
`base_analitica_vagas.csv`, `resumo.json`. Colunas pessoais nunca são gravadas; vagas confidenciais ficam fora da análise de
texto e nenhum texto de descrição vai para as saídas; colunas de diversidade só entram em recortes agregados.

