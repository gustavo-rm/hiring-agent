"""Explicações exibidas junto de cada gráfico e tabela dos relatórios de vagas.

Cada item tem três partes: (o que mostra, como ler, o que observar). Só texto fixo: não depende dos dados.
"""
from __future__ import annotations

import html

CSS_EXPLICACAO = """
.colunas{font-size:12.5px;color:#555;margin:4px 0 16px}.colunas code{background:#f0f2f5;padding:0 4px;border-radius:3px}
.explica{background:#f7f9fc;border:1px solid #e3e8f0;border-radius:6px;padding:8px 14px;margin:8px 0 18px;font-size:13.5px;color:#333}
.explica p{margin:4px 0;color:#333}.explica b{color:#1757ac}
"""

# ------------------------------------------------------------------ análise de perfil (relatorio.html)
PERFIL_GRAFICOS: dict[str, tuple[str, str, str]] = {
    "grao": (
        "Quantas linhas da tabela original correspondem a uma mesma vaga e quantas vagas existem em cada data de fotografia (snapshot).",
        "À esquerda, o eixo horizontal é o número de linhas por vaga e a altura da barra é o número de vagas; a linha tracejada é a mediana. "
        "À direita, cada ponto é um snapshot.",
        "Mediana acima de 1 indica que contar linhas não é contar vagas. Quedas ou saltos bruscos na curva da direita sugerem carga incompleta "
        "ou mudança na extração, e não necessariamente menos ou mais vagas."),
    "completude": (
        "O percentual de vagas com valor preenchido em cada coluna escolhida para a análise.",
        "Cada barra é uma coluna; as menos preenchidas ficam no topo. Azul é coluna essencial e cinza é recomendada.",
        "Uma coluna essencial pouco preenchida limita o cruzamento. Antes de usar uma coluna como filtro, veja quantas vagas ficariam de fora."),
    "funil": (
        "Quantas vagas sobram depois de cada filtro até chegar às aptas à extração de skills.",
        "Cada barra aplica um filtro a mais sobre a anterior: não cancelada, não confidencial, com título, descrição utilizável e em português. "
        "O percentual é sempre sobre o total inicial.",
        "A maior queda entre duas barras mostra onde vale investir. Como os filtros são em sequência, a perda atribuída a cada um depende da ordem."),
    "vagas_mes": (
        "Vagas criadas, fechadas e canceladas em cada mês.",
        "Uma linha por tipo de evento, contado no mês da respectiva data.",
        "Criadas acima de fechadas e canceladas por vários meses indica acúmulo. O último mês costuma estar incompleto, então não leia a queda final como tendência."),
    "nivel": (
        "A distribuição das vagas por nível do cargo, já padronizado.",
        "Cada barra mostra a quantidade e o percentual do total. O nível vem da coluna de nível e, quando ela não ajuda, do título.",
        "Barras cinza (não reconhecido ou não informado) grandes indicam que o mapeamento de níveis precisa de ajuste."),
    "status": (
        "Em que situação as vagas estão, conforme a coluna status_people.",
        "Uma barra por status, com quantidade e percentual; só os mais frequentes aparecem.",
        "Status escritos de formas diferentes para a mesma situação inflam a lista e devem ser agrupados antes de qualquer indicador."),
    "titulos": (
        "Os títulos de vaga que mais se repetem.",
        "Os 20 valores mais frequentes de nome_titulo_vaga, com quantidade e percentual.",
        "Variações de grafia e de nível do mesmo cargo aparecem separadas. Títulos genéricos tendem a ser difíceis de classificar."),
    "area": (
        "Quais áreas executivas concentram as vagas.",
        "Uma barra por área, da maior para a menor, limitada às 15 primeiras.",
        "Poucas áreas dominando o total significa que médias gerais refletem principalmente essas áreas."),
    "uf": (
        "A distribuição geográfica das vagas por estado.",
        "Uma barra por valor da coluna estado, com quantidade e percentual.",
        "Verifique a fatia sem informação e se vagas remotas ou de polos aparecem concentradas em um único estado por convenção de cadastro."),
    "descricao": (
        "O tamanho das descrições, em palavras, no geral e por nível.",
        "À esquerda, um histograma com a linha do mínimo aceito para o cruzamento. À direita, caixas: a caixa cobre metade das vagas (25% a 75%) "
        "e o traço é a mediana; valores extremos não são desenhados.",
        "Muitas vagas perto do mínimo têm pouco conteúdo para extrair skills. Picos isolados no histograma costumam ser textos-modelo."),
    "tempo": (
        "Quantos dias levou para fechar as vagas, por nível.",
        "Cada caixa cobre 25% a 75% das vagas fechadas e o traço é a mediana.",
        "Considera só vagas já fechadas, por isso tende a subestimar o tempo real: as que demoram muito ainda estão abertas. "
        "Para comparação justa, use as curvas da análise avançada."),
    "remuneracao": (
        "A faixa de contratação típica de cada nível.",
        "A linha vai da mediana dos valores mínimos à mediana dos valores máximos.",
        "O esperado é a faixa subir com o nível. Inversões sugerem nível cadastrado errado ou valor em unidade diferente."),
    "qualidade": (
        "Os problemas de texto que afetam o aproveitamento das descrições.",
        "Cada barra é uma característica, com quantidade e percentual das vagas. Uma vaga pode aparecer em várias, então não some as barras.",
        "Vazia, sem sentido e curta impedem extrair skills. Repetição indica modelo de texto, que não diferencia as vagas."),
}

PERFIL_TABELAS: dict[str, tuple[str, str, str]] = {
    "grao": (
        "Os números que descrevem o que é uma linha da tabela.",
        "Cada linha é uma medida: total de linhas, vagas distintas, snapshots, linhas sem chave, entre outras.",
        "Compare linhas com vagas distintas e veja linhas_por_par_vaga_snapshot: acima de 1, há mais de um registro da vaga na mesma data."),
    "decisoes": (
        "Quantas colunas receberam cada decisão na seleção.",
        "Uma linha por decisão e a quantidade de colunas.",
        "Muitas colunas ausentes no arquivo indicam que o export não segue o schema esperado."),
    "selecionadas": (
        "O detalhe de cada coluna selecionada ou rebaixada.",
        "uso é o papel da coluna; prioridade 1 é essencial e 2 recomendada; pct_nulo mede a tabela original e pct_nulo_base a base com uma linha por vaga "
        "(0,25 significa 25% vazio); n_distintos é a variedade de valores.",
        "Leia a coluna alerta. Rebaixada significa que o dado real não sustentou o papel previsto no catálogo."),
    "titulos": (
        "A comparação entre as colunas que podem servir de título para identificar o cargo.",
        "preenchimento é a fração de vagas com valor; distintos e pct_distintos indicam especificidade; tamanho_medio é em caracteres; "
        "pct_com_termo_de_nivel mostra quantos trazem júnior, pleno e similares.",
        "A melhor coluna é bem preenchida e específica sem ser única por vaga. A recomendação abaixo da tabela segue essa lógica."),
    "repetidas": (
        "As descrições idênticas que aparecem em mais vagas.",
        "Cada linha é um texto: quantas vagas o usam e seus primeiros caracteres.",
        "Um mesmo texto em cargos diferentes é um modelo genérico: extraia skills uma vez só e trate o resultado com cautela."),
    "niveis": (
        "Os valores de nível que o sistema não soube classificar.",
        "valor é o texto original e vagas é quantas o usam.",
        "Incluir os mais frequentes no mapeamento de níveis recupera mais vagas com menos esforço."),
    "funil": (
        "Os números do gráfico de funil.",
        "vagas é o que sobra após a etapa; pct_do_total é em fração (0,80 = 80%); perdidas_na_etapa é o que aquele filtro removeu.",
        "A última linha é o volume que de fato segue para o cruzamento."),
    "consistencia": (
        "Verificações automáticas de datas, status, salário, nível e repetição.",
        "Cada linha é uma regra violada ou a conferir: vagas_afetadas, pct_base (em fração) e uma observação.",
        "Zero é o desejado. Percentuais altos costumam vir de regra de negócio ou de carga, e vale confirmar com o dono do dado antes de descartar."),
    "redundancias": (
        "Pares de colunas que carregam a mesma informação.",
        "Equivalentes (1:1) são a mesma coisa com nomes diferentes; 'A determina B' significa que sabendo A você já sabe B.",
        "Mantenha a mais detalhada ou a mais legível. Com poucos dados, a relação pode ser coincidência."),
}

# ------------------------------------------------------------------ análise avançada (gráficos: prefixo do arquivo)
ANALISE_GRAFICOS: dict[str, tuple[str, str, str]] = {
    "01_situacao": (
        "Quantas vagas estão fechadas, canceladas e abertas na data de corte.",
        "Uma barra por situação, com quantidade e percentual.",
        "Muitas abertas significa que médias de tempo calculadas só com vagas encerradas são otimistas."),
    "02_fluxo_mensal": (
        "Vagas criadas, encerradas (fechadas mais canceladas) e canceladas por mês.",
        "Compare a linha de criadas (demanda) com a de encerradas (vazão). O último mês, parcial, não aparece.",
        "Distância persistente entre as duas explica o crescimento ou a queda do estoque."),
    "03_backlog": (
        "Quantas vagas estavam em aberto no fim de cada mês.",
        "Estoque: tudo que foi criado até o mês menos o que foi fechado ou cancelado até ali.",
        "O começo da série pode parecer baixo se o arquivo não traz vagas antigas. Vagas sem data de encerramento inflam o estoque."),
    "04_cif_geral": (
        "A probabilidade de uma vaga fechar ou ser cancelada até um número de dias após a criação.",
        "A altura da curva no dia 90, por exemplo, é a chance de o evento ter ocorrido até 90 dias. Os degraus incluem as vagas ainda abertas sem tratá-las como fracasso.",
        "Trecho plano indica período em que pouca coisa acontece. A diferença entre 100% e a soma das curvas é a chance de seguir aberta."),
    "05_cif_por_nivel": (
        "A probabilidade de fechar ao longo do tempo, comparando até quatro níveis.",
        "Curva mais alta no mesmo dia significa fechamento mais rápido. Cancelamento é tratado como um desfecho que impede fechar.",
        "Curvas que se cruzam indicam que um nível é mais rápido no início e outro no longo prazo. Níveis com poucas vagas oscilam mais."),
    "06_cif_por_area": (
        "A probabilidade de fechar ao longo do tempo nas maiores áreas executivas.",
        "Mesma leitura do gráfico por nível: quanto mais alta a curva, mais rápido a área fecha.",
        "Uma área pode parecer lenta só por ter mais vagas sênior; compare também dentro do mesmo nível antes de concluir."),
    "07_dias_por_nivel": (
        "A variação dos dias até fechar em cada nível.",
        "A caixa cobre 25% a 75% das vagas fechadas, o traço branco é a mediana (número ao lado) e a haste vai de 5% a 95%.",
        "Hastes longas indicam prazo imprevisível. Como só entram fechadas, os prazos longos estão sub-representados."),
    "08_cancelamento": (
        "A taxa de cancelamento de cada grupo de uma coluna, entre as vagas encerradas.",
        "O ponto é a taxa; o traço é o intervalo de confiança de 95%; a linha tracejada é a taxa geral. Laranja está acima da geral e azul abaixo.",
        "Só há diferença clara quando o traço inteiro fica de um lado da linha. n pequeno gera traços largos."),
    "09_matriz_cramer": (
        "A força da associação entre cada par de colunas categóricas.",
        "Cada célula vai de 0 (sem relação) a 1 (uma coluna determina a outra); quanto mais escura, mais forte. Cramér's V não tem direção.",
        "Blocos muito escuros são informação duplicada: escolha uma coluna do bloco antes de modelar."),
    "10_associacao_desfechos": (
        "Quais colunas mais se relacionam com cada desfecho: cancelada, lenta, SLA estourado e descrição inútil.",
        "Um painel por desfecho, com as seis colunas de maior V. Referência: 0,1 fraca, 0,3 moderada, 0,5 forte.",
        "V alto aponta onde investigar, não a causa. Uma coluna com muitas categorias merece uma conferida na tabela por categoria."),
    "11_lift": (
        "As categorias cuja taxa do desfecho difere de verdade da taxa geral.",
        "O ponto é a taxa da categoria, o rótulo traz o lift (×2,0 é o dobro da média) e o traço é o intervalo de 95%.",
        "Priorize lift distante de 1 com n alto. Como muitas categorias são testadas, algumas aparecem por acaso."),
    "12_regras": (
        "Condições, sozinhas ou em dupla, em que o desfecho é mais frequente.",
        "Cada barra é uma regra, com a taxa e o número de vagas; a linha tracejada é a taxa geral. Azul escuro são duas condições juntas.",
        "Uma dupla só entra se acrescentar ao menos 5 pontos percentuais sobre a melhor condição isolada. É um padrão observado, não uma causa."),
    "12b_spearman": (
        "Como as variáveis numéricas variam juntas.",
        "De -1 a +1: positivo, sobem juntas; negativo, uma sobe e a outra desce; perto de 0, sem relação monotônica. Usa a ordem dos valores, então resiste a extremos.",
        "Correlação muito alta entre mínimo e máximo salarial é esperada. Relações em forma de U não aparecem."),
    "13_salario_por_nivel": (
        "A distribuição do valor máximo da faixa de contratação em cada nível.",
        "Escala logarítmica: distâncias iguais representam proporções iguais. Caixa 25% a 75%, traço branco na mediana, haste 5% a 95%.",
        "A mediana deve crescer com o nível. Sobreposição grande entre níveis vizinhos é comum; inversão pede revisão."),
    "13b_pareto_cargos": (
        "Quanto das vagas é coberto pelos cargos mais frequentes (sem o nível no nome).",
        "Indo para a direita somam-se cargos, do mais comum ao menos comum; os pontos marcam quantos cargos cobrem 50% e 80% das vagas.",
        "Curva que sobe rápido significa que tratar poucos cargos já cobre grande parte das vagas."),
    "14_prevalencia_skills": (
        "Em que percentual das descrições de cada nível cada skill ou requisito é citado.",
        "Linhas são termos, colunas são níveis e a última é o total; quanto mais escura a célula, mais citado.",
        "Só encontra o que está no léxico (lexico.py) e não distingue obrigatório de desejável."),
    "14b_prevalencia_por_area": (
        "Quais skills diferenciam as áreas.",
        "Mesmo mapa de calor por nível, com os termos ordenados pela maior diferença entre áreas.",
        "Os termos do topo são candidatos a caracterizar a área. Verifique o tamanho de cada área antes de comparar."),
    "15_coocorrencia_skills": (
        "Pares de skills que aparecem no mesmo texto mais do que o esperado por acaso.",
        "NPMI de 0 (independentes) a 1 (sempre juntas); entre parênteses, quantas vagas têm as duas.",
        "Textos-modelo repetidos inflam a co-ocorrência. Um NPMI alto com poucas vagas pesa menos."),
    "16_anos_experiencia": (
        "Quantos anos de experiência as descrições pedem, por nível.",
        "O ponto é a mediana e a barra cobre 25% a 75%; o percentual no rótulo é quantas vagas citam anos.",
        "Se poucas vagas citam anos, o número representa só essa minoria. A extração é por regra, então confira exemplos."),
    "17_completude_mensal": (
        "Como o preenchimento de cada coluna mudou ao longo dos meses de criação.",
        "Linhas são colunas e colunas do mapa são meses; quanto mais escuro, mais preenchido.",
        "Mudança brusca de claro para escuro indica novo campo, processo ou sistema, e torna comparações no tempo arriscadas."),
    "18_sazonalidade": (
        "Quantas vagas foram criadas em cada mês de cada ano.",
        "Anos nas linhas, meses nas colunas, com o número em cada célula.",
        "Um padrão só é sazonal se repetir em mais de um ano. O mês corrente e o primeiro mês do arquivo podem estar incompletos."),
    "19_tamanho_descricao": (
        "Quantas vagas têm cada tamanho de descrição, em palavras.",
        "Histograma depois de remover HTML; a linha tracejada marca o menor tamanho considerado útil na base.",
        "Concentração à esquerda significa pouco material para extrair skills. Barras muito altas e isoladas sugerem texto padrão."),
    "20_coorte_trimestral": (
        "A chance de fechar em 60 e 90 dias e de cancelar em 90 dias, para vagas criadas em cada trimestre.",
        "Cada ponto é um grupo de vagas criadas no mesmo trimestre; compare os grupos entre si.",
        "Trimestres recentes ainda não completaram 90 dias, então o valor deles é provisório e pode subir."),
    "21_idade_abertas": (
        "Há quanto tempo as vagas ainda abertas estão em aberto, por nível.",
        "Cada barra soma 100% das abertas do nível, divididas em faixas de dias.",
        "Fatias grandes acima de 180 dias podem ser vagas paradas ou não encerradas no sistema. A barra não mostra o volume de cada nível."),
}

ANALISE_TABELAS: dict[str, tuple[str, str, str]] = {
    "kpi_por_nivel_normalizado": (
        "Os indicadores principais de cada nível.",
        "vagas, pct_do_total e situação; pct_cancelada_entre_encerradas com intervalo de 95%; dias_fechar_p50 e p90 (metade e 90% das fechadas levaram até esse prazo). Frações: 0,25 = 25%.",
        "Só aparecem níveis com volume mínimo. Os prazos consideram apenas vagas fechadas."),
    "kpi_por_area_executiva_vaga": (
        "Os mesmos indicadores, por área executiva.",
        "Uma linha por área, da maior para a menor; mesmas colunas da tabela por nível.",
        "Compare intervalos de confiança, não só as taxas, e lembre que o mix de níveis difere entre áreas."),
    "tempo_por_nivel": (
        "A probabilidade de fechar ou cancelar em 30, 60, 90 e 180 dias, por nível.",
        "Valores em fração, já considerando as vagas abertas; mediana_dias_para_fechar é o dia em que a chance de fechamento atinge 50%.",
        "Mediana vazia significa que o nível não chegou a 50% de fechamento no período observado."),
    "coorte_trimestral": (
        "Os números do gráfico por trimestre de criação.",
        "vagas do trimestre, chance de fechar em 30, 60 e 90 dias, de cancelar em 90 e quantas seguem abertas.",
        "Muitas ainda abertas em relação ao total indicam um trimestre com resultado provisório."),
    "cramer_pares": (
        "Os pares de colunas mais associados.",
        "cramer_v de 0 a 1; info_mutua_norm é outra medida de dependência; qui2_p testa se há relação; redundante marca V de 0,95 ou mais.",
        "Com base grande quase tudo tem p pequeno: decida pelo tamanho do V."),
    "colunas_redundantes": (
        "As colunas retiradas das análises de desfecho por repetirem outra.",
        "coluna_descartada foi substituída por mantida_no_lugar.",
        "Confirme que a equivalência faz sentido no negócio antes de remover a coluna do seu cruzamento."),
    "desfecho_cancelada_regras": (
        "As condições que aumentam ou reduzem o cancelamento.",
        "antecedente é a condição; taxa compara com taxa_base; lift é a razão entre elas; direcao indica o sentido; ganho_vs_melhor_item vale para duplas.",
        "Prefira regras com n alto e intervalo distante da taxa base."),
    "desfecho_lenta_regras": (
        "As condições associadas a vagas lentas (entre os 25% mais demorados das fechadas).",
        "Mesmas colunas das regras de cancelamento.",
        "Vagas ainda abertas não entram, então gargalos muito longos podem ficar escondidos."),
    "regras_associacao_pares": (
        "Atributos que costumam aparecer juntos.",
        "'se' e 'entao' formam a regra; suporte é a fração da base com os dois; confianca é a fração de 'se' que também tem 'entao'; lift acima de 1 é mais que o acaso; leverage é o excesso sobre o esperado.",
        "Regras com lift muito alto costumam ser hierarquia de cadastro (cidade e estado, por exemplo), e não descoberta."),
    "skills_geral": (
        "Os termos do léxico mais citados no conjunto das descrições.",
        "categoria, termo, geral (fração das descrições úteis) e vagas_geral (quantidade).",
        "Ausência na lista pode significar termo fora do léxico. Compare com as skills extraídas pelo LLM antes de usar."),
    "experiencia_formacao_por_nivel": (
        "Os requisitos de experiência e formação por nível.",
        "pct_cita_anos, anos no percentil 25, mediana e 75, e as colunas exige_* com a fração que menciona cada formação.",
        "Menção não é exigência: um diferencial também conta."),
    "termos_distintivos_por_nivel": (
        "As palavras e expressões mais típicas das descrições de cada nível.",
        "z mede o quanto o termo é característico do grupo; pct_no_grupo e pct_no_resto mostram a frequência dentro e fora dele.",
        "Termos com grande diferença entre as duas frequências são os mais informativos. Nomes de programas ou áreas podem dominar."),
    "termos_titulo_por_nivel": (
        "As palavras de título típicas de cada nível.",
        "Mesmas colunas da tabela de termos distintivos, calculadas sobre o título.",
        "Se a própria palavra do nível domina, o título confirma a classificação; termos inesperados indicam nível mal cadastrado."),
    "consistencia": (
        "Verificações de coerência entre datas, status e valores.",
        "regra, quantidade de vagas e pct (fração da base).",
        "Investigue primeiro as regras de maior volume, porque afetam os indicadores de tempo."),
    "outliers": (
        "Valores muito distantes do padrão em variáveis numéricas.",
        "Mínimo, percentis, máximo, limites calculados por amplitude interquartil e a quantidade de extremos.",
        "Extremo não é sinônimo de erro: confira os casos antes de excluir."),
    "deriva_completude": (
        "Colunas cujo preenchimento mudou muito entre o início e o fim do período.",
        "inicio e fim são frações preenchidas; variacao_pp é a diferença em pontos percentuais.",
        "Não compare períodos usando uma coluna que mudou assim sem saber o motivo."),
    "salario_inversoes": (
        "Níveis superiores com faixa mediana menor que o nível abaixo.",
        "Cada linha traz o par de níveis e as duas medianas.",
        "Verifique o mapeamento de nível e a unidade do valor nesses casos."),
    "concentracao_cargo_base": (
        "Os cargos mais frequentes, sem o nível no nome.",
        "posicao no ranking, vagas, pct e pct_acumulado (frações).",
        "Use como fila de prioridade para revisar cargos manualmente."),
}


def bloco(textos: tuple[str, str, str] | None) -> str:
    if not textos:
        return ""
    rotulos = ("O que mostra", "Como ler", "O que observar")
    return "<div class='explica'>" + "".join(f"<p><b>{r}:</b> {html.escape(t)}</p>" for r, t in zip(rotulos, textos)) + "</div>"


def do_grafico_analise(arquivo: str) -> str:
    """Casa pelo prefixo mais longo (alguns nomes têm sufixo variável: desfecho, segmento)."""
    chaves = [k for k in ANALISE_GRAFICOS if arquivo == f"{k}.png" or arquivo.startswith(f"{k}_")]
    return bloco(ANALISE_GRAFICOS[max(chaves, key=len)]) if chaves else ""
