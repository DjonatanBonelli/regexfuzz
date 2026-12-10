# Fuzzing diferencial e metamórfico de motores de regex: resultados da fase 2

Texto-base para o artigo do grupo 7 (Testes de Software). Não é o artigo: é a matéria-prima,
em texto corrido, com cada número apontando para o arquivo que o produziu. Caminhos relativos a
`artefato/`. `numbers.json` é `results/processed/numbers.json`, gerado por `scripts/analyze.py`.

## 1. Contexto e questões

Cinco motores de expressão regular (o `re` da biblioteca padrão do Python, o pacote `regex`, o
PCRE2, o RE2 e o V8 do Node) recebem a mesma regex e a mesma string e muitas vezes respondem
diferente. Parte disso é dialeto documentado e parte é defeito. O regexfuzz gera regex por
gramática, executa nos cinco motores, aplica um oráculo diferencial e um metamórfico e reduz os
casos com o ddmin. A fase 1 (piloto, 5 repetições de 5 minutos) está preservada em
`results/piloto_5x5/`. A fase 2 responde, com uma campanha maior e medições novas:

- **RQ1:** com o mesmo orçamento, a gramática acha mais divergências e exercita mais código que um
  gerador aleatório? O oráculo metamórfico ajuda a achar ou só custa tempo?
- **RQ2:** quanto do que o diferencial aponta é dialeto? Quantos defeitos reais cada oráculo detecta?
- **RQ3:** quanto o ddmin reduz regex e string, e com quantas execuções?

## 2. Metodologia

### 2.1 Geração, execução e oráculos

O gerador principal parte de uma gramática que produz uma árvore sintática (AST) e a renderiza na
sintaxe do Python; cada motor recebe uma tradução, e o motor que não tem um recurso (por exemplo,
lookbehind no RE2) fica como "sem suporte" em vez de gerar divergência falsa. O baseline sorteia
caracteres e metacaracteres com a mesma distribuição de comprimento da gramática. Para cada regex
são geradas até seis strings ASCII de no máximo 16 caracteres (três derivadas da AST, duas
derivadas mutadas e uma aleatória), testadas com `fullmatch` e com `search`. Cada motor roda num
processo próprio com timeout de 1 s por chamada; timeouts não contam como divergência.

O oráculo diferencial compara, entre os motores que compilaram a regex, se houve casamento, o
intervalo casado e os grupos, nessa ordem; o primeiro nível em que diferem dá o tipo da divergência
(`match`, `span` ou `groups`). Quando um motor aceita a regex e outro a rejeita, a divergência é de
compilação e é contada à parte. A assinatura de deduplicação, fixada antes da campanha da fase 1 e
mantida sem mudança, é `tipo | motores fora da classe majoritária | recursos léxicos da regex`; a
classe é a parte `tipo | motores`.

O oráculo metamórfico aplica cinco relações de equivalência à AST (`r|s ≡ s|r`, `(?:r*)* ≡ r*`,
`r? ≡ (?:r|)`, `r{n} ≡ rr…r` e `[ab] ≡ (?:a|b)`) e compara só o booleano de `fullmatch` entre a
regex e a variante, dentro de cada motor, com restrições que evitam relações que não valem em algum
motor. Antes da campanha, cada relação passou por 200 casos no `re` sem falso positivo
(`results/raw/mr_sanity.json`).

### 2.2 Configurações e campanha

Três configurações: (a) baseline com diferencial; (b) gramática com diferencial; (c) gramática com
diferencial e metamórfico (até duas relações sorteadas por regex; as variantes também passam pelo
diferencial). A campanha tem 10 repetições de 30 minutos por configuração, com seeds fixas
(`configs/campaign.json`). Para que as configurações sofram a mesma contenção de CPU, cada lote roda
uma repetição de cada configuração ao mesmo tempo, e o lote seguinte só começa quando o anterior
termina. Cada run grava um log comprimido com uma linha por regex (índice, instante, regex, strings,
variantes e assinaturas novas), o que permite as análises de número de regex, cobertura e causas sem
repetir a campanha.

### 2.3 Mesmo número de regex

A configuração (c) gasta tempo com as variantes e processa menos regex que (b). Para separar custo e
efeito, cada run de (b) é cortado no número de regex que o run de (c) do mesmo lote processou. Como
cada assinatura guarda o índice da regex que a gerou primeiro, o corte reproduz exatamente o que o
run teria achado se tivesse parado ali (`src/regexfuzz/cuts.py`, testado em `tests/test_cuts.py`).

### 2.4 Cobertura de código

Medimos cobertura de linhas e de ramos com o coverage.py (núcleo `sys.monitoring`) em
`re/_parser.py`, `re/_compiler.py` e `regex/_regex_core.py`, recompilando as regex do log de cada run
na ordem original (`scripts/coverage_runs.py`). Regex repetidas não mudam a cobertura e são
compiladas uma vez. Reportamos a cobertura em dois pontos: no "N comum", o menor número de regex entre
os 30 runs (225.749, `results/raw/coverage.log`), igual para todas as configurações; e no total de
cada run. Em (c) medimos também com as variantes metamórficas.

### 2.5 Causas distintas

Para cada run e cada classe do run, sorteamos até três assinaturas e as reduzimos com o ddmin
preservando a classe (`scripts/causes.py`). O plano previa deduplicar pela regex mínima normalizada
(literais viram `a`, nomes de grupo viram `g`). Como isso quase não juntou nada (seção 4.4),
atribuímos a cada redução uma causa por regras (`scripts/classify_causes.py`) escritas a partir dos
rótulos manuais da triagem e validadas contra eles.

### 2.6 Defeitos injetados (revocação dos oráculos)

Injetamos defeitos por mutação no código Python de dois motores: `re/_parser.py` e
`re/_compiler.py` (o casamento do `re`, `_sre`, é C) e `regex/_regex_core.py` (o casamento do
`regex` também é C). Os operadores são troca de operador relacional (ROR), troca de operador
aritmético ou de bits (AOR), constante inteira ±1 (CRP), negação de condição (NEG), troca de `and`
por `or` (LCR) e remoção de `return`, `break` ou `continue` (SDL). Cada mutante é uma cópia isolada
do pacote (`re_mut_<id>`, `regex_mut_<id>`) que o harness carrega como mais um motor; os arquivos
instalados nunca são alterados (`src/regexfuzz/mutation.py`). Sorteamos 300 mutantes por motor,
estratificados por arquivo e operador, entre os sítios em linhas que o corpus executa ou no nível de
módulo.

O corpus é fixo: 2.000 regex da gramática com seed fixa, suas strings e uma variante por relação
metamórfica aplicável (1.889 variantes). As saídas dos cinco motores originais são calculadas uma vez;
para cada mutante só ele roda, no lugar do motor original. As regras de morte sempre subtraem o
original na mesma entrada, porque `re` e `regex` já divergem dos outros motores por dialeto
(`src/regexfuzz/mutoracle.py`):

- diferencial: o conjunto de divergências (item, tipo, motores da minoria) com o mutante tem algum
  elemento que o original não tem;
- metamórfico: alguma relação falha no mutante e não falha no original, na mesma regex, variante e
  string;
- crash/erro: exceção fora da classe de erro documentada do motor, erro em tempo de execução ou
  timeout novo. Um timeout só conta se o original, rodado de novo, não estoura e se a entrada não é
  "lenta" (o original passa de 0,25 s nela; havia uma entrada assim em cada motor,
  `results/raw/m1/slow.json`).

Um mutante é trivial quando muda o resultado até da regex `a` (strings `""`, `a`, `b`, `aa`, `ba` e
`ab`, nas duas operações); os demais são sutis. Um mutante é observável quando alguma saída dele no
corpus difere da do original; um não observável não pode ser morto por oráculo nenhum com esse corpus.
A cópia sem mutação de cada motor (identidade) passou pelo mesmo processo e não foi morta
(`results/raw/m1/identity.json`).

### 2.7 Triagem

Sorteamos 100 assinaturas sem compilação do universo de assinaturas únicas da campanha, reduzimos as
100 e as rotulamos como dialeto, suspeita, artefato do harness ou indeterminado, com justificativa
(`findings/triagem100.csv`). "Suspeita" exige caso mínimo e nenhuma explicação na documentação do
motor. As proporções têm intervalo de Wilson de 95%. Os mesmos 100 casos, sem rótulo, estão em
`findings/triagem_cega.csv` para dois membros do grupo; `scripts/kappa.py` calcula o kappa de Cohen
quando a planilha for preenchida. Para a taxonomia, rotulamos todas as classes por meio das causas
das reduções da seção 2.5. Suspeitas novas foram procuradas nos trackers (só leitura).

### 2.8 Estatística

Comparamos configurações com Mann-Whitney bilateral, correção de Holm entre os pares e o tamanho de
efeito Â12 de Vargha e Delaney (`src/regexfuzz/stats.py`). Na comparação pareada por lote (M3)
reportamos também o teste de Wilcoxon.

## 3. Setup

A máquina tem 8 núcleos e 5,7 GB de RAM (cerca de 2,4 GB livres no início). Versões: Python 3.14.10,
`regex` 2026.11.30, PCRE2 10.49, google-re2 1.1.20251105 e Node v26.13.1 [numbers.json, `env`;
`results/raw/env.json` tem o `pip freeze`].

Um piloto de 2 minutos decidiu o paralelismo. Com 3 processos (um de cada configuração), os runs
processaram 40.574, 25.755 e 14.770 regex; com 6 processos (dois de cada), 39.474, 25.912 e 14.786
somados, com a CPU em 99% contra 88% e a RAM livre mínima caindo de 1.971 para 1.774 MB
[`results/processed/piloto_paralelismo.csv`]. Como a vazão total é a mesma, usamos 3 processos por
lote. A campanha durou cerca de 5 horas de relógio (10 lotes de 30 minutos,
`results/raw/campaign.log`), com a CPU ocupada em 77% na mediana e pelo menos 1.961 MB de RAM livre
[numbers.json, `m2.monitor`]. O M1, a cobertura e as reduções rodaram depois da campanha.

No total, a campanha executou 8.165.838 regex no baseline, 4.688.716 em (b) e 2.388.162 em (c)
[numbers.json, `totals`].

## 4. Resultados

### 4.1 Vazão e paralelismo justo (M2)

A vazão mediana foi de 5.358 execuções por segundo em (a), 2.678 em (b) e 1.374 em (c), com
coeficiente de variação entre lotes de 2,3%, 2,0% e 3,6% [`results/processed/m2_vazao.csv`]. A razão
de vazão entre (b) e (c) no mesmo lote variou de 1,85 a 2,12 (coeficiente de variação de 3,7%)
[numbers.json, `m2`; `m2_vazao_por_lote.csv`; `results/figures/fig6_vazao_lotes.png`]. Com lotes
justos, a diferença de vazão entre configurações é estável e não depende de qual lote cada run caiu,
o que resolve o problema da fase 1 (lá, o último lote tinha menos processos e mais vazão).

### 4.2 Gramática contra baseline (RQ1)

Com o mesmo tamanho médio (13,7 contra 13,5 caracteres), 92% a 100% das regex da gramática compilam
em cada motor, contra 31% a 33% do baseline [`results/processed/validity.csv`]. Por run de 30
minutos, as medianas de assinaturas únicas sem compilação foram 228 em (a), 15.510,5 em (b) e 8.458
em (c); com compilação, 5.339, 48.836 e 26.369; em classes (tipo e motores), 10, 23,5 e 22
[`results/processed/rq1_summary.csv`]. Nos três pares, as assinaturas diferem com p ajustado de 0,0005
e Â12 de 0 ou 1, ou seja, sem sobreposição entre as repetições; em classes, (b) contra (c) dá p = 0,014
e Â12 = 0,82 [`results/processed/rq1_stats.csv`; `results/figures/fig1_rq1_unicas.png`]. O baseline
cobre 23 dos 31 recursos léxicos que medimos (mediana), e a gramática cobre os 31
[`rq1_summary.csv`].

### 4.3 O metamórfico custa ou ajuda? (M3)

Por tempo, (c) processou metade das regex de (b) (240.339 contra 467.890 na mediana) e achou menos
assinaturas. Cortando cada run de (b) no número de regex do run de (c) do mesmo lote, as medianas
ficam em 8.430 para (b) e 8.458 para (c), com p = 0,79 e Â12 = 0,46; em classes, 21,5 contra 22, p =
0,73 [`results/processed/m3_mesmo_n.csv`, `m3_stats.csv`; `results/figures/fig7_m3_mesmo_n.png`].
Os testes de Wilcoxon pareados dão a mesma leitura (p = 0,375 em assinaturas). A diferença entre (b) e
(c) é, portanto, só de custo: com o mesmo número de regex, os dois acham o mesmo. O que (c) acrescenta
são as falhas metamórficas, 23,5 assinaturas por run na mediana [numbers.json, `m3`], e nenhuma das
222 assinaturas de falha metamórfica da campanha foi vista só pelo metamórfico: em todas, o diferencial
também acusou divergência na regex ou na variante [numbers.json, `rq2_mr`].

### 4.4 Causas distintas (M5)

A deduplicação planejada, pela regex mínima normalizada, não funcionou como medida de causa: 92,8%
das reduções sem compilação viraram "causas" distintas [numbers.json, `m5.texto_igual_a_reducoes_pct`],
porque o ddmin deixa restos diferentes em cada redução. As causas rotuladas por regras concordam com o
rótulo manual em 95 dos 100 casos da triagem (as 5 discordâncias têm duas causas ao mesmo tempo)
[`results/raw/causes_rules_agreement.json`]. Com elas, as medianas por run de causas sem compilação
são 5 em (a), 11 em (b) e 11 em (c); com compilação, 14, 15,5 e 16 [`results/processed/m5_causas.csv`].
O baseline fica abaixo da gramática em causas (p ajustado de 0,0004, Â12 = 0), e (b) e (c) não diferem
(p = 0,51) [`m5_stats.csv`]. Somando os 10 runs, (a) chega a 6 causas sem compilação, (b) a 14 e (c) a
17 [numbers.json, `m5.pooled`]. Com compilação, a diferença entre (a) e (b) já não é significativa
depois da correção (p ajustado de 0,072). A figura `results/figures/fig9_causas.png` mostra a mesma
comparação em assinaturas, classes e causas: a vantagem da gramática cai de 68 vezes em assinaturas para
2,2 vezes em causas.

### 4.5 Cobertura de código (M4)

No `re` (parser e compilador, 794 ramos), a gramática cobre 56,3% dos ramos no N comum e no total, e o
baseline 53,8% no N comum e 55,6% no total (p ajustado de 0,0002 e Â12 = 0 nos dois pontos)
[`results/processed/m4_cobertura_final.csv`, `m4_stats.csv`]. No `regex/_regex_core.py` (1.092 ramos),
o resultado se inverte: o baseline cobre 43,2% no N comum e 44,7% no total, e a gramática 36,6% (Â12 =
1). A gramática satura cedo: (b) e (c) chegam à cobertura final do `regex` com 5.000 regex e à do `re`
com 20.000 a 50.000 (mediana nos pontos de corte), enquanto o baseline ainda cresce no fim do run [`results/processed/m4_cobertura_curvas.csv`;
`results/figures/fig8_cobertura.png`]. Os 20 runs de (b) e (c) terminam exatamente na mesma cobertura, e
as variantes metamórficas não acrescentam nenhum ramo [`m4_cobertura_final.csv`, linhas
`total_com_variantes`]. A leitura é que o baseline, por gerar regex inválidas, exercita caminhos de erro
do parser do `regex` que a gramática nunca visita; em linhas do `re`, o baseline também passa a gramática
no total (54,9% contra 54,3%, Â12 = 0,95).

### 4.6 Revocação dos oráculos com defeitos injetados (M1, RQ2)

Dos 1.837 sítios de mutação do `re`, 1.019 ficam em linhas cobertas pelo corpus ou no nível de módulo;
no `regex`, 1.097 de 2.444 [numbers.json, `m1.sites`]. Dos 600 mutantes avaliados, 51 são triviais e
549 sutis; 364 dos sutis são observáveis e 185 não mudam nenhuma saída do corpus
[`results/processed/m1_revocacao.csv`; `results/figures/fig10_m1_mutantes.png`]. 23 mutantes pararam
antes do fim do corpus por excesso de timeouts, todos já mortos pelo oráculo de crash [numbers.json,
`m1.aborted`].

| grupo | n | diferencial | metamórfico | crash/erro | qualquer um |
|---|---|---|---|---|---|
| triviais | 51 | 51 | 12 | 49 | 51 |
| sutis | 549 | 358 (65%) | 168 (31%) | 182 (33%) | 364 (66%) |
| sutis observáveis | 364 | 358 (98%) | 168 (46%) | 182 (50%) | 364 (100%) |

Fonte: `results/processed/m1_revocacao.csv` (linhas `todos`).

Entre os sutis, o diferencial mata sozinho 107 mutantes, o metamórfico 2 e o crash 3; o metamórfico
mata 3 mutantes que o diferencial não mata, e 0 quando o diferencial também roda nas variantes (as
mesmas entradas do metamórfico) [`m1_revocacao.csv`, colunas `so_*`, `M_sem_D` e
`M_sem_D_mesmas_entradas`]. Por motor, entre os sutis observáveis, o diferencial mata 188 de 190 no `re`
e 170 de 174 no `regex`; o metamórfico mata 70 e 98 [`m1_revocacao.csv`]. Por relação, entre os 549
sutis, `r{n} ≡ rr…r` e `[ab] ≡ (?:a|b)` matam 95 cada, `r? ≡ (?:r|)` 92, `(?:r*)* ≡ r*` 49 e
`r|s ≡ s|r` 37 [`m1_revocacao.csv`, colunas `rel_*`]. Por operador, a fração de mutantes observáveis
vai de 44% (LCR no `regex`, 8 de 18) a 82% (SDL no `re`, 18 de 22)
[`results/processed/m1_por_operador.csv`].

Nenhum dos 185 sobreviventes é observável. Na inspeção manual de 10 sorteados, 8 são equivalentes (só
mudam otimizações, avisos ou caminhos sem efeito no ASCII), 1 é provavelmente equivalente e 1 só muda
com uma construção que a gramática não gera [`findings/m1_sobreviventes.md`].

### 4.7 Dialeto ou bug? (RQ2)

A campanha produziu 509.388 assinaturas únicas, 155.461 sem compilação, em 49 classes (34 sem
compilação) [numbers.json, `rq2_pool`; `results/processed/rq2_classes.csv`]. Na amostra aleatória de
100 sem compilação, 98 são dialeto (IC 95% de 0,93 a 0,99), 2 são suspeita (0,01 a 0,07) e nenhuma é
erro do harness (0 a 0,04) [`results/processed/rq2_triagem100_proporcoes.csv`]. As causas mais comuns
são backreference a grupo aberto ou que não participou (44) e iteração vazia de quantificador (38),
seguidas de `$` antes do `\n` final (11) [`rq2_triagem100_causas.csv`; `results/figures/fig3_rq2_taxonomia.png`].
As duas suspeitas pertencem a causas listadas abaixo (X03 e X12). A concordância entre avaliadores
ainda não foi medida: a planilha cega aguarda dois membros do grupo [`results/processed/kappa.json`,
status "pendente"].

Na taxonomia de todas as classes, 16 das 34 classes sem compilação têm pelo menos uma causa rotulada como
suspeita, e as 15 classes de compilação são todas dialeto, salvo 2 reduções indeterminadas
[`findings/taxonomia_classes.csv`, `findings/taxonomia_causas.csv`; numbers.json, `rq2_taxonomia`]. A
diferença entre a amostra (2%) e a taxonomia (16 classes) vem de as suspeitas ocuparem poucas
assinaturas dentro de muitas classes: a amostra estima a precisão do oráculo, e a taxonomia é a busca
de causas.

Os casos mínimos estão em `findings/suspeitas.csv` e `findings/casos_minimos.md`, e o status nos
trackers em `findings/verificacao-upstream.md`. São 3 bugs conhecidos ou prováveis: X04 no V8
(`(?i:x|[a])` contra `"A"`, nodejs/node#66277, já corrigido no V8 15.4), X12 no PCRE2 (`a*(?:b)?+a`
contra `"aa"`, PCRE2 #1100, aberto) e X05 no PCRE2 (`(?<!.?+)b`, em que o interpretador e o JIT do próprio
PCRE2 discordam, como na #1105, aberta). E 8 suspeitas sem relato encontrado: X01 (`regex`, backref para
grupo repetido), X02 (`re`, `{n}+` diferente de `(?>x{n})`), X03 (`regex`, `[^\s\S]` casa tudo), e as
cinco novas desta fase, X09 (PCRE2, `(a|^){0}b` fica ancorado), X10 (`regex`, `(?:a*){1}+a` volta atrás),
X11 (`regex`, classe negada vira insensível a caixa ao lado de `(?i:_)`, variante não coberta pela
correção da mrab-regex#642), X13 (PCRE2, `b*(?>|c)b`) e X14 (PCRE2, `(?:z|(?=x)y){0}a`). Na fase 1 eram
1 bug conhecido e 3 suspeitas.

O oráculo metamórfico teve 329 falhas brutas em 2.031.289 variantes, 222 assinaturas únicas: 212 no V8,
todas com `(?i:` (X04), e 10 no PCRE2, nas famílias X09, X12, X13 e X14 [numbers.json, `rq2_mr`;
`results/processed/rq2_mr_unique.jsonl`].

### 4.8 Redução (RQ3)

Em 100 divergências sorteadas (todas reproduzidas), o ddmin reduziu a regex de 29,5 para 11 caracteres e
a string de 4 para 1,5 (medianas), com 78,5 execuções por caso na mediana (quartis de 55 a 110,25, máximo
225) e 0,1 s por caso [numbers.json, `rq3`; `results/processed/rq3_ddmin.csv`;
`results/figures/fig4_rq3_ddmin.png`].

### 4.9 Comparação com o piloto

| medida | piloto (5 × 5 min) | fase 2 (10 × 30 min) |
|---|---|---|
| assinaturas sem compilação por run, (a)/(b)/(c) | 49 / 1.752 / 1.019 | 228 / 15.510,5 / 8.458 |
| classes por run, (a)/(b)/(c) | 7 / 17 / 15 | 10 / 23,5 / 22 |
| (b) contra (c) em classes | p = 0,16 | p = 0,014, Â12 = 0,82 |
| assinaturas únicas no total | 44.852 | 509.388 |
| classes no total | 40 | 49 |
| triagem | 29 de 30 dialeto | 98 de 100 dialeto (IC 95% 0,93 a 0,99) |
| bugs conhecidos / suspeitas sem relato | 1 / 3 | 3 / 8 |
| assinaturas de falha metamórfica | 10 | 222 |
| ddmin: regex, string, execuções (medianas) | 27→9, 4→1, 69,5 | 29,5→11, 4→1,5, 78,5 |

Fontes: `results/piloto_5x5/processed/numbers.json` e `rq1_stats.csv`; os números da fase 2 são os
citados acima.

## 5. Discussão

O diferencial é o oráculo que faz o trabalho: mata 98% dos mutantes sutis observáveis e, na campanha,
viu todas as falhas que o metamórfico viu. O metamórfico tem revocação menor (46%) e o pouco que acrescenta
nos mutantes vem das entradas novas que as variantes criam, não da relação em si: quando o diferencial roda
também nas variantes, o ganho do metamórfico vai a zero. Na campanha, o metamórfico só custou tempo; com o
mesmo número de regex, (b) e (c) acham o mesmo. O ponto forte do metamórfico é outro: ele não depende de
um segundo motor, e isso não aparece aqui porque temos cinco.

A alta revocação do diferencial vem junto com precisão baixa: 98% do que ele aponta é dialeto. Por isso o
ddmin e a triagem são parte do método. Contar assinaturas exagera a diferença entre geradores (68 vezes);
em causas, a gramática acha cerca do dobro do baseline. A cobertura de código mostra o outro lado: a
gramática satura em poucos milhares de regex e nunca visita os caminhos de erro do `regex` que o baseline
visita. Uma gramática que gerasse também regex inválidas de propósito poderia juntar as duas coisas.

Os achados novos se concentram em construções raras e combinadas: possessivos e grupos atômicos, `{0}`,
flags de escopo e backreferences em grupos repetidos. Três dos casos se relacionam com relatos recentes de
terceiros (PCRE2 #1100 e #1105, mrab-regex#642), o que indica que essas regiões estão sendo exercitadas por
outros fuzzers e ainda têm defeitos.

## 6. Ameaças à validade

**Validade interna.** A triagem e a taxonomia foram feitas pelo agente; as regras de causa concordam com os
rótulos manuais em 95 de 100 casos, mas a concordância entre humanos (kappa) ainda não foi medida. A
amostra de 100 tem intervalo largo para as categorias raras (suspeita: 1% a 7%). A normalização da M5
planejada não funcionou, e a contagem de causas depende das regras. No M1, duas correções foram feitas
durante a medição e estão registradas (entrada lenta e saída de depuração no stdout); os 26 mutantes
afetados pela primeira foram reavaliados com a regra nova. Timeouts dependem da carga da máquina; a regra
de reexecução e a de entrada lenta reduzem, mas não eliminam, esse efeito.

**Validade de construção.** A assinatura inclui os recursos da regex e infla as contagens; por isso
reportamos também classes e causas. Os mutantes cobrem só o código Python do `re` e do `regex`: o casamento
(C) desses motores, o PCRE2, o RE2 e o V8 não foram mutados, e os operadores de mutação são clássicos e
simples. A revocação vale para esse tipo de defeito e para um corpus de 2.000 regex da própria gramática;
185 mutantes não são observáveis com esse corpus. O mutante "trivial" foi definido pela regex `a`, um
critério estreito.

**Validade externa.** Versões específicas de cada motor, strings só ASCII de até 16 caracteres, sem flags
globais e sem ReDoS. A campanha rodou numa só máquina, com 3 processos por lote; a vazão absoluta depende
dela, mas a comparação entre configurações não, porque elas sempre rodaram juntas.

**Conclusão estatística.** Dez repetições por configuração; as diferenças grandes têm Â12 de 0 ou 1, e as
pequenas ((b) contra (c) em classes) dependem de poucas classes. "Suspeita" não é bug confirmado pelos
mantenedores, e nada foi reportado.

## 7. Reprodução

Comandos em `README.md` (seção "Como reproduzir"). Tudo o que está em `results/processed/` e
`results/figures/` sai de `scripts/analyze.py` a partir de `results/raw/` e `findings/`.
