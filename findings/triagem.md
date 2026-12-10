# Triagem das divergências (fase 2, M6)

A triagem da fase 1 (amostra de 30, campanha 5 × 5 min) está preservada em
`results/piloto_5x5/findings_fase1/`. Este arquivo descreve a fase 2.

Fontes: `findings/amostra_triagem100.jsonl` (amostra reduzida, com a saída de cada motor),
`findings/triagem100.csv` (rótulos do agente), `findings/triagem_cega.csv` (planilha cega),
`findings/taxonomia_classes.csv` e `findings/taxonomia_causas.csv` (todas as classes),
`findings/suspeitas.csv` e `findings/casos_minimos.md` (casos mínimos),
`results/processed/numbers.json` (contagens, gerado por `scripts/analyze.py`).

## Rótulos

- **dialeto:** diferença explicada pela documentação ou especificação de pelo menos um dos motores;
- **suspeita:** caso mínimo, comportamento que contradiz a documentação do próprio motor e nada
  nos docs que explique (inclui bugs já relatados por terceiros, marcados como "bug conhecido");
- **harness:** erro nosso;
- **indeterminado:** nenhuma das anteriores com segurança.

"Suspeita" não é bug confirmado. Nada foi reportado upstream; os trackers foram consultados só
para leitura (`gh search issues`, `gh issue view` e busca na web) em 2026-12-02.

## Amostra aleatória de 100 (proporções da RQ2)

O universo são as 155.461 assinaturas únicas sem compilação da campanha (primeira ocorrência
de cada assinatura nos 30 runs, `numbers.json`, `rq2_pool`). `scripts/triage_sample.py`
sorteou 100 (seed 7, `configs/campaign.json`), reduziu as 100 com o ddmin (todas reproduziram)
e gravou a saída de cada motor. A rotulagem foi feita caso a caso pelo agente e está registrada
em `scripts/label_triagem100.py`, que gera `findings/triagem100.csv` com a justificativa.

| Rótulo | n | proporção | IC 95% (Wilson) |
|---|---|---|---|
| dialeto | 98 | 0,98 | 0,93 a 0,99 |
| suspeita | 2 | 0,02 | 0,01 a 0,07 |
| harness | 0 | 0,00 | 0,00 a 0,04 |
| indeterminado | 0 | 0,00 | 0,00 a 0,04 |

Fonte: `results/processed/rq2_triagem100_proporcoes.csv`.

| Causa | n | rótulo | justificativa (resumo) |
|---|---|---|---|
| backref para grupo aberto ou não participante | 44 | dialeto | No JS a referência a um grupo sem captura casa vazio (ECMA-262, 22.2.2.7.2); no PCRE2 ela falha (pcre2pattern, Backreferences); `re` e `regex` recusam referência a grupo aberto |
| iteração vazia de quantificador | 38 | dialeto | O JS rejeita a iteração que não consome nada (ECMA-262, 22.2.2.3.1); o PCRE2 aceita e segue (pcre2pattern, parágrafo de `(a?)*`); `re` e `regex` fazem como o PCRE2 e o RE2 como o JS |
| `$` antes do `\n` final | 11 | dialeto | `__doc__` do `re`; pcre2pattern; RE2 `syntax.txt` ("like \z not \Z") |
| JS zera as capturas a cada iteração | 3 | dialeto | ECMA-262, 22.2.2.3.1 RepeatMatcher |
| sintaxe `{,n}` ou `{,}` | 2 | dialeto | No Python é `{0,n}`; no JS (Anexo B) `{,n}` é literal; no PCRE2 `{,}` é literal (pcre2pattern: "{,} is a literal string") |
| `[^\W\w]` casa no `regex` | 1 | suspeita | T015, mesma causa de X03 |
| PCRE2 auto-possessifica antes de grupo opcional possessivo | 1 | suspeita | T079: `c*(?>])?+c{2}` contra `"cc"`; `pcre2test /B` mostra `c*+`; com `(*NO_AUTO_POSSESS)` casa. Bug conhecido: PCRE2Project/pcre2#1100, aberto |

Fonte: `results/processed/rq2_triagem100_causas.csv`. As duas suspeitas da amostra são de
causas já listadas em `findings/suspeitas.csv` (X03 e X12).

## Planilha cega e concordância

`findings/triagem_cega.csv` tem os mesmos 100 casos, com a regex e a string mínimas, a operação
e a saída de cada motor, sem rótulo, e quatro colunas vazias (`rotulo_avaliador1`,
`causa_avaliador1`, `rotulo_avaliador2`, `causa_avaliador2`). Quando duas pessoas do grupo
preencherem os rótulos (valores aceitos: dialeto, suspeita, harness, indeterminado),
`scripts/kappa.py` calcula o kappa de Cohen humano × humano e humano × agente e grava
`results/processed/kappa.json`. Hoje o status é "pendente".

## Taxonomia de todas as classes

Para cobrir todas as 49 classes (34 sem compilação), usamos as 2.305 reduções da M5
(`results/raw/causes.jsonl`: até 3 assinaturas reduzidas por classe e por run). As causas foram
atribuídas por regras (`scripts/classify_causes.py`) escritas a partir da amostra rotulada à mão
e das reduções que ficavam fora delas. Na amostra de 100 as regras concordam com o rótulo manual
em 95 casos (`results/raw/causes_rules_agreement.json`); as 5 discordâncias são casos com duas
causas ao mesmo tempo (por exemplo, backreference e iteração vazia). Nenhuma redução ficou sem
causa. O resultado está em `findings/taxonomia_classes.csv` (128 pares classe × causa, com
exemplo mínimo) e `findings/taxonomia_causas.csv` (30 causas).

| Causa | reduções | classes | configs | rótulo |
|---|---|---|---|---|
| `$` antes do `\n` final | 232 | 7 | abc | dialeto |
| iteração vazia em repetição contada ou preguiçosa | 229 | 10 | bc | indeterminado |
| iteração vazia de quantificador | 228 | 7 | abc | dialeto |
| compilação: referência a grupo inexistente, aberto ou octal | 168 | 4 | abc | dialeto |
| compilação: lookbehind de tamanho variável | 163 | 3 | bc | dialeto |
| `regex`: backref para grupo repetido (X01) | 143 | 9 | bc | suspeita |
| backref para grupo aberto ou não participante | 129 | 8 | bc | dialeto |
| `re`: `{n}+` difere da forma atômica (X02) | 117 | 3 | bc | suspeita |
| `regex`: classe negada que cobre tudo (X03) | 114 | 8 | bc | suspeita |
| compilação: quantificador em âncora ou repetição múltipla | 100 | 4 | abc | dialeto |
| possessivo ou atômico dentro de lookbehind (X05) | 88 | 3 | bc | suspeita (provável PCRE2 #1105) |
| outras 11 causas de sintaxe (8 delas de compilação) | 514 | | | dialeto (2 reduções indeterminadas) |
| direção do lookbehind nas capturas | 29 | 6 | bc | dialeto |
| `\p` e `\P` fora de compilação (X08) | 22 | 2 | a | indeterminado |
| PCRE2: auto-possessificação antes de grupo atômico com ramo vazio (X13) | 9 | 3 | bc | suspeita |
| PCRE2: auto-possessificação antes de grupo opcional possessivo (X12) | 7 | 2 | bc | suspeita (bug conhecido, #1100) |
| `regex`: `{1}+` não é atômico (X10) | 6 | 2 | bc | suspeita |
| JS zera as capturas a cada iteração | 4 | 1 | c | dialeto |
| PCRE2: análise de início ignora o `{0}` (X09, X14) | 2 | 1 | c | suspeita |
| `regex`: classe negada vira insensível a caixa ao lado de `(?i:_)` (X11) | 1 | 1 | c | suspeita |

Contagens de reduções, não de assinaturas: cada run contribui com até 3 reduções por classe, então
a coluna mede em quantos runs e classes a causa aparece, não a sua fatia do universo. A família
"iteração vazia em repetição contada ou preguiçosa" (por exemplo `(|b){2,5}` contra `"b"`: `re` e
`regex` dão o grupo em (1,1), os outros três em (0,1)) ficou como indeterminada: o PCRE2 e o JS
documentam o próprio comportamento, mas o do `re` e do `regex` não é documentado, e há um relato
aberto parecido no PCRE2 (#1108, `{0,3}` contra `{0,}`).

## Casos mínimos das suspeitas

`findings/suspeitas.csv` lista os casos; `findings/casos_minimos.md` tem a saída de cada motor,
com contraprovas (`scripts/minimal_cases.py`). O status nos trackers está em
`findings/verificacao-upstream.md`.

| id | motor | caso mínimo | rótulo | status |
|---|---|---|---|---|
| X01 | regex | `(a+)*b\1` contra `"aaba"` (fullmatch) | suspeita | sem relato |
| X02 | re | `(?:a?a){3}+` contra `"aaaa"` (fullmatch) | suspeita | sem relato |
| X03 | regex | `[^\s\S]` contra `" "` | suspeita | sem relato |
| X04 | V8 | `(?i:x\|[a])` contra `"A"` | bug conhecido | nodejs/node#66277 |
| X05 | PCRE2 | `(?<!.?+)b` contra `"b"` | bug conhecido (provável) | PCRE2 #1105; interpretador e JIT discordam |
| X09 | PCRE2 | `(a\|^){0}b` contra `"ab"` | suspeita | **nova**, sem relato |
| X10 | regex | `(?:a*){1}+a` contra `"aa"` (fullmatch) | suspeita | **nova**, sem relato |
| X11 | regex | `(?:(?i:_)\|[^ab])` contra `"A"` | suspeita | **nova**: variante não coberta pela correção de mrab-regex#642 |
| X12 | PCRE2 | `a*(?:b)?+a` contra `"aa"` | bug conhecido | PCRE2 #1100 |
| X13 | PCRE2 | `b*(?>\|c)b` contra `"b"` | suspeita | **nova**, mecanismo parecido com #1100 |
| X14 | PCRE2 | `(?:z\|(?=x)y){0}a` contra `"a"` | suspeita | **nova**, mesma família de X09 |

X06 (`$` com `"\n"`) é dialeto; X07 (`(c*?)*?|_` no RE2) e X08 (`\Pc` no `regex`) continuam
indeterminados, como na fase 1.

Evidência das novas, além da tabela de saídas:

- **X09 e X14.** pcre2pattern diz que um quantificador `{0}` faz o item "behave as if the previous
  item and the quantifier were not present". `pcre2test /I` mostra `Overall options: anchored`
  para `(a|^){0}b` e `First code unit = 'x'` para `(?:z|(?=x)y){0}a`. Com grupo sem captura
  (`(?:^){0}b`) ou com o lookahead na primeira alternativa, casa. X14 se corrige com
  `(*NO_START_OPT)`; X09 não.
- **X10.** O README do `regex` trata `{m,n}+` como possessivo; `(?>(?:a*){1})a` não casa `"aa"` em
  nenhum motor, mas `(?:a*){1}+a` casa no `regex` (também `{1,1}+`). Com `{2}+`, `?+` e `*+` o
  `regex` acerta.
- **X11.** mrab-regex#642 (fechada em 2026-11-24, "Fixed in regex 2026.11.23") relata que uma classe
  negada ao lado de `(?i:e)` passa a ignorar caixa. Na versão 2026.11.30 os exemplos da #642
  funcionam, mas com um caractere sem caixa dentro do `(?i:)` (`_`, `0`, `-`) o erro continua:
  `(?:(?i:_)|[^ab])` não casa `"A"`. Classes de um caractere (`[^a]`) e com intervalo (`[^a-c]`)
  não são afetadas.
- **X13.** `b*(?>|c)b` não casa `"b"`; com `(*NO_AUTO_POSSESS)` ou com `(?>c|)` casa. A #1100 cobre
  `(?:y)?+` e `{0,1}+`; o gatilho com grupo atômico de ramo vazio não aparece no relato nem nos
  controles dele.

## Falhas metamórficas

O metamórfico produziu 222 assinaturas únicas de falha em 2.031.289 variantes
(`numbers.json`, `rq2_mr`). 212 são do V8 e todas têm `(?i:` na regex: causa X04. As outras 10 são
do PCRE2 e caem nas famílias X12 (`?+`), X13 (grupo atômico com ramo que casa vazio) e X09/X14
(`{0}`), conforme `results/processed/rq2_mr_unique.jsonl`. Em nenhuma das 222 o metamórfico viu
algo que o diferencial não viu na mesma regex ou na variante (`unique_only_pooled = 0`). A sanidade
das relações teve 0 falsos positivos em 5 × 200 casos no `re` (`results/raw/mr_sanity.json`).
