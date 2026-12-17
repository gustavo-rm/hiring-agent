# Itau-Gabarito — vagas × ESCO

Verifica se as vagas de um CSV se encaixam na taxonomia ESCO: extrai as **skills ESCO** da descrição,
acha a **ocupação ESCO** pelo título e pelas skills, e resume tudo por **nível do cargo**.

## Estrutura

```
Itau-Gabarito/
├── pyproject.toml              dependências, comandos (esco-*) e extras
├── src/esco_skills/            UM pacote instalável (uv build gera o wheel)
│   ├── core/                   base sem regra de negócio: paths, output, documents, texto (normalize/stem/idioma), niveis
│   ├── esco/                   tudo da taxonomia ESCO: client (API), catalog, occupations, matcher, ranking
│   ├── matching/               cruzamento vagas × ESCO (batch.py = núcleo do esco-vagas-csv)
│   ├── vagas/                  tudo sobre a TABELA de vagas
│   │   ├── catalogo.py, leitura.py, schema/   decisão por coluna, leitura em blocos, schema (vai dentro do wheel)
│   │   ├── perfil/             1ª análise: perfil das 144 colunas, grão, seleção, qualidade, base limpa
│   │   └── analise/            análise avançada: indicadores, tempo até fechar, associações, texto
│   ├── relatorios/             estilo dos gráficos e peças HTML compartilhadas
│   └── cli/                    um módulo por comando
├── tests/                      espelha src/ (core, esco, matching, vagas)
├── data/catalog/               skills_pt.json e occupations_pt.json (gerados da API)   data/cache/  cache temporário
├── input/                      vagas.csv (seu CSV), exemplo_vagas.csv, vagas/ (txt), curriculo/
└── output/                     resultados (perfil_vagas/, analise_vagas/, ...)  — fora do git
```

Regra de dependência (garantida por teste): `core` não importa nada do projeto; `esco` e `vagas` só importam `core`;
`matching` junta `esco` + `core`; `cli` é a única camada que junta tudo. `vagas` e `esco` não se conhecem — por isso a
análise de dados roda sem a API ESCO e o cruzamento roda sem pandas.

## Fluxo completo

```powershell
uv sync --extra analise --group dev
uv run esco-perfil-vagas  input\vagas.csv      # 1) perfil + seleção de colunas + base limpa  -> output\perfil_vagas\
uv run esco-analise-vagas                       # 2) análise avançada (lê a base do passo 1)   -> output\analise_vagas\
uv run esco-vagas-csv output\perfil_vagas\vagas_para_cruzamento.csv --col-id codigo_requisicao_vaga --col-cargo nome_titulo_vaga   # 3) cruza com a ESCO
uv run esco-curriculo ...                       # 4) currículo × ocupações/vagas
```

> **Mudança de nomes**: o antigo `esco-analise-vagas` (perfil das colunas) agora é `esco-perfil-vagas`, com saída em
> `output\perfil_vagas\`. `esco-analise-vagas` passou a ser a análise avançada (`--demo` roda sem arquivo).

### Levar para outro computador (sem os dados)

```powershell
uv build                                        # gera dist\itau_gabarito-0.1.0-py3-none-any.whl
# no outro computador (Python >= 3.14):
pip install "itau_gabarito-0.1.0-py3-none-any.whl[analise]"
esco-perfil-vagas  vagas.csv
esco-analise-vagas --demo                       # teste sem dados
```

O wheel já leva o schema das 144 colunas dentro do pacote. Só `core` e `vagas` + pandas/numpy/matplotlib são usados nas análises.

## 1) Perfil da tabela de vagas — `esco-perfil-vagas` (rode ANTES do cruzamento)

A tabela de vagas tem 144 colunas e, pelas colunas `data_referencia`/`anomesdia` e `id_candidato`, provavelmente
repete a mesma vaga em vários snapshots e candidatos. `esco-perfil-vagas` descobre isso nos seus dados, escolhe as
colunas que importam e entrega uma base com **1 linha por vaga** pronta para o `esco-vagas-csv`.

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
| `vagas_para_cruzamento.csv` | **1 linha por vaga apta** (não cancelada, não confidencial, com título, descrição utilizável e em português) |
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

**Depois da análise**, o relatório mostra o comando exato (a coluna de título recomendada depende dos seus dados):

```powershell
uv run esco-vagas-csv output\perfil_vagas\vagas_para_cruzamento.csv --col-id codigo_requisicao_vaga --col-cargo nome_titulo_vaga
```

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

## Uso (100% via API ESCO — nada para baixar)

```powershell
uv sync --extra pdf --group dev          # 1ª vez

# seu CSV em input\vagas.csv  (colunas: descricao_vaga, descricao_cargo_vaga, descricao_nivel_cargo)
uv run esco-vagas-csv input\vagas.csv --limit 200     # teste rápido
uv run esco-vagas-csv input\vagas.csv                 # tudo
```

Na **primeira execução** os catálogos são montados sozinhos a partir da API pública da ESCO
(https://ec.europa.eu/esco/api, sem autenticação): ~13,5 mil skills e ~2,9 mil ocupações, em ~140 páginas
de 100 itens, baixadas em paralelo. Leva alguns minutos e depende da internet/VPN. Salva
`data/catalog/skills_pt.json` e `occupations_pt.json`; nas próximas vezes é instantâneo.
Se cair no meio, rode de novo: as páginas já baixadas ficam em `data/cache/catalogo` e o download continua
de onde parou (a pasta é apagada ao terminar com sucesso).

Para baixar só o catálogo (opcional), ou refazê-lo:

```powershell
uv run esco-catalogo                       # skills + ocupações, idioma pt
uv run esco-catalogo --so occupations      # só um deles
uv run esco-catalogo --lang en --workers 2 # outro idioma / menos conexões paralelas
```

Opções do `esco-vagas-csv`: `--col-id id_vaga` (coluna com o id), `--col-descricao/--col-cargo/--col-nivel NOME`
(se os nomes forem outros), `--sep ";"`, `--encoding cp1252` (padrão: detecta), `--top 5`,
`--sem-fuzzy` (só casamento exato), `--threshold 0.7`, `--sem-ocupacoes` (só skills, baixa só o catálogo de skills),
`--workers N` (conexões paralelas no download do catálogo).

> Alternativa offline: `esco-catalogo --esco-dir <pasta>` (ou `--csv/--occupations-csv/--relations-csv`) monta o
> catálogo a partir dos CSVs do download oficial, se você preferir não usar a API.

## O que sai em `output/`

| arquivo | conteúdo |
|---|---|
| `vagas_enriquecidas.csv` | **uma linha por vaga**: colunas originais (sem a descrição) + nível normalizado, nº de skills, status da extração, skills, ocupação pelo título, ocupações pelas skills, concordância e **encaixe** |
| `vagas_skills_long.csv` | vaga × skill, com score, método (exact/fuzzy) e trecho de evidência |
| `skills_frequencia.csv` / `skills_frequencia_por_nivel.csv` | skills mais pedidas, geral e por nível |
| `resumo_por_nivel.csv` | por nível: nº de vagas, % com skills, média de skills, encaixes, ocupação mais comum |
| `ocupacoes_frequencia.csv` | ocupações ESCO mais frequentes entre as vagas |
| `resumo.json` | totais, colunas usadas, separador/encoding detectados e níveis não reconhecidos |

### Como ler `status_extracao` e `encaixe`

- `status_extracao`: `ok` (≥ 3 skills), `poucas` (1–2), `nenhuma`, `sem_descricao`.
- `encaixe` (heurística, ajustável em `batch.py`):
  **forte** = a ocupação do título aparece entre as melhores ocupações pelas skills (e há ≥ 2 skills);
  **parcial** = ≥ 3 skills com score ≥ 0,10, ou título muito parecido (≥ 0,6) com ≥ 1 skill;
  **fraco** = há alguma skill ou algum título parecido; **nenhum** = nada encontrado.

## Como funciona

- **Nível**: `descricao_nivel_cargo` → estagiario, trainee, junior, pleno, senior, especialista, lider,
  coordenador, gerente, superintendente, diretor, outro, nao_informado. Cargos de gestão têm precedência
  sobre senioridade ("Coordenador Sênior" → coordenador). Termos de nível são removidos do título antes de casá-lo.
- **Skills**: dicionário local do catálogo ESCO; `exact` = rótulo/sinônimo literal (1.0), `fuzzy` = quase
  todos os termos de um rótulo numa janela de 10 palavras. HTML da descrição é limpo.
- **Ocupação pelo título**: similaridade ponderada por IDF entre o título e rótulos/sinônimos ESCO.
- **Ocupação pelas skills**: score = média harmônica entre *cobertura* (skills da ocupação citadas) e
  *precisão* (skills do texto que pertencem à ocupação). Descrições idênticas são processadas uma só vez.

## Limitações

- Rótulos ESCO são competências genéricas; tecnologias recentes (Spring Boot, Angular, RAG...) podem não existir
  → muitas vagas técnicas terão `poucas`/`nenhuma` skills. Cargos de bancos/áreas de negócio tendem a casar melhor.
- O download do catálogo depende da API pública da ESCO estar acessível (proxy/VPN corporativa pode bloquear
  `ec.europa.eu`). Se a rede for lenta, use `--workers 1` ou `2`.
- O formato da API (relações `hasEssentialSkill`/`hasOptionalSkill`) foi conferido; se a ESCO mudar, `uv run esco-diagnostico` mostra o que mudou.
- Próximo passo para melhorar recall: similaridade por embeddings multilíngues no lugar do fuzzy.

## Outros comandos

`esco-vagas` (pasta de vagas .txt/.pdf), `esco-curriculo` (currículo × ocupações, usa o catálogo local),
`esco-diagnostico` (confere o formato da API), `uv run pytest`.
