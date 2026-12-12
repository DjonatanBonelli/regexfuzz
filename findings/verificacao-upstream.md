# Verificação nos trackers e na web

Fase 1: 2026-12-01. Fase 2: 2026-12-02. Só leitura (`gh search issues`, `gh issue view`, busca
na web). Nada foi aberto, comentado ou reportado.

Versões testadas: Python 3.14.10, `regex` 2026.11.30, PCRE2 10.49, google-re2 1.1.20251105 e
Node v26.13.1 (V8 14.6.202.34). Casos e saídas: `findings/suspeitas.csv` e
`findings/casos_minimos.md`.

## Números da fase 2 que motivam esta verificação

- Campanha de 10 × 30 min por configuração: 509.388 assinaturas únicas em 49 classes, 155.461
  sem compilação (`results/processed/numbers.json`, `rq2_pool`).
- Amostra aleatória de 100 sem compilação: 98 dialeto (IC 95% de Wilson 0,93 a 0,99) e 2
  suspeitas (0,01 a 0,07), ambas de causas da lista abaixo (X03 e X12)
  (`results/processed/rq2_triagem100_proporcoes.csv`).
- Taxonomia de todas as classes: 16 das 34 classes sem compilação têm pelo menos uma causa
  rotulada como suspeita (`findings/taxonomia_classes.csv`).
- Metamórfico: 222 assinaturas únicas de falha, 212 do V8 (X04) e 10 do PCRE2 (X09, X12, X13,
  X14), nenhuma vista só pelo metamórfico (`results/processed/rq2_mr_unique.jsonl`).

## Suspeitas e bugs

| id | caso | situação | evidência |
|---|---|---|---|
| X04 | `(?i:x\|[a])` contra `"A"` no V8 | **Bug conhecido e corrigido upstream** | [nodejs/node#66277](https://github.com/nodejs/node/issues/66277): "uma classe em qualquer alternativa depois da primeira, dentro de `(?i:…)`". Corrigido no V8 15.4, backport proposto em [nodejs/node#67207](https://github.com/nodejs/node/pull/67207). Node 26.13.1 usa V8 14.6 |
| X12 | `a*(?:b)?+a` contra `"aa"` no PCRE2 | **Bug conhecido, aberto** (novo nesta fase, já relatado por terceiros) | [PCRE2Project/pcre2#1100](https://github.com/PCRE2Project/pcre2/issues/1100), aberto em 2026-11-26: auto-possessificação antes de grupo opcional possessivo. Reproduzimos com `pcre2test /B` (`a*+`) e `(*NO_AUTO_POSSESS)` |
| X05 | `(?<!.?+)b` contra `"b"` no PCRE2 | **Provável bug conhecido, aberto** (era indeterminado na fase 1) | `pcre2test`: o interpretador casa e o JIT não casa, o mesmo padrão de [PCRE2Project/pcre2#1105](https://github.com/PCRE2Project/pcre2/issues/1105) ("atomic group in a lookbehind never tries its empty branch", "except under the JIT"). O `regex` concorda com o JIT |
| X02 | `(?:a?a){3}+` contra `"aaaa"` no `re` | **Não encontrado** | Doc do Python: "x{m,n}+ is equivalent to (?>x{m,n})"; `(?>(?:a?a){3})` casa. Vizinhos corrigidos: [cpython#100061](https://github.com/python/cpython/issues/100061), [cpython#106052](https://github.com/python/cpython/issues/106052). Rechecado em 2026-12-02: nada novo; a issue aberta mais próxima é [cpython#153044](https://github.com/python/cpython/issues/153044), uma proposta de otimização (auto-possessificação), pelo título não relacionada |
| X01 | `(a+)*b\1` contra `"aaba"` no `regex` | **Não encontrado** | Só [mrab-regex#408](https://github.com/mrabarnett/mrab-regex/issues/408), corrigido em 2021 e diferente. Rechecado em 2026-12-02 |
| X03 | `[^\s\S]` casa qualquer caractere no `regex` | **Não encontrado** | Vizinhos: [#584](https://github.com/mrabarnett/mrab-regex/issues/584) e [#632](https://github.com/mrabarnett/mrab-regex/issues/632). Rechecado em 2026-12-02 (issues abertas desde 2026-11-20: #642, #649, #650, nenhuma sobre isso) |
| X09 | `(a\|^){0}b` contra `"ab"` no PCRE2 | **Nova; não encontrado** | pcre2pattern: `{0}` faz o item se comportar "as if the previous item and the quantifier were not present". `pcre2test /I`: "Overall options: anchored". Buscas por "anchored", "{0}", "SKIPZERO", "is_anchored" e issues de 2026-11 no tracker do PCRE2, e busca na web: nada |
| X14 | `(?:z\|(?=x)y){0}a` contra `"a"` no PCRE2 | **Nova; não encontrado** (mesma família de X09) | `pcre2test /I`: "First code unit = 'x'"; `(*NO_START_OPT)` corrige. Buscas por "first code unit", "NO_START_OPT", "start of match optimization": nada parecido ([#851](https://github.com/PCRE2Project/pcre2/issues/851) é sobre desempenho) |
| X13 | `b*(?>\|c)b` contra `"b"` no PCRE2 | **Nova; não encontrado** (mecanismo parecido com #1100) | `(*NO_AUTO_POSSESS)` corrige. A #1100 e os controles dela tratam de `(?:y)?+` e `{0,1}+`, não de grupo atômico com ramo vazio. A #1105 é só dentro de lookbehind |
| X10 | `(?:a*){1}+a` contra `"aa"` no `regex` | **Nova; não encontrado** | `(?>(?:a*){1})a` não casa em nenhum motor; `{2}+`, `?+` e `*+` funcionam. Buscas por "possessive", "{1}+" e "atomic" em mrabarnett/mrab-regex e na web: nada |
| X11 | `(?:(?i:_)\|[^ab])` contra `"A"` no `regex` | **Variante não coberta por uma correção recente** | [mrab-regex#642](https://github.com/mrabarnett/mrab-regex/issues/642), fechada em 2026-11-24 ("Fixed in regex 2026.11.23"), relata classes negadas que ignoram caixa ao lado de `(?i:e)`. Na 2026.11.30 os exemplos da #642 funcionam, mas com caractere sem caixa no `(?i:)` (`_`, `0`, `-`) o erro continua. Sem issue para essa variante |

## Referências (verificadas na fase 1, ainda válidas)

| referência | situação |
|---|---|
| ECMA-262 2025, §22.2.2.7.2 BackreferenceMatcher | Confere: grupo `undefined` casa vazio |
| ECMA-262 2025, §22.2.2.3.1 RepeatMatcher | Confere: capturas zeradas a cada iteração; iteração vazia rejeitada |
| RegExp Modifiers (TC39, ES2025) | Confere: UpdateModifiers aplica a flag ao grupo inteiro |
| Python `re`, possessivos | Confere: "x{m,n}+ is equivalent to (?>x{m,n})" (Python 3.11+) |
| RE2 `doc/syntax.txt` | Confere: "$ at end of text (like \z not \Z)" |
| pcre2pattern (10.49, `man pcre2pattern`) | Confere: `{,}` é literal; espaços dentro de chaves de quantificador são ignorados; `{0}` faz o item se comportar como ausente |
| Klees et al., "Evaluating Fuzz Testing", ACM CCS 2018, doi:10.1145/3243734.3243804 | Confere |
| Çakar, Lee e Davis, "Towards the Systematic Testing of Regular Expression Engines", arXiv:2603.00311 (2026) | Confere; o ReTest também usa gramática e metamórfico |

## O que muda em relação à fase 1

- Antes: 1 bug conhecido (X04) e 3 suspeitas sem relato (X01, X02, X03).
- Agora: 3 bugs conhecidos ou prováveis (X04 no V8; X12 e X05 no PCRE2, ambos abertos) e 8
  suspeitas sem relato encontrado: X01, X02, X03 (fase 1) e X09, X10, X11, X13, X14 (fase 2).
- A decisão de reportar é do grupo. Se o grupo reportar, X09 e X14 podem ir juntas (mesma
  análise de início de casamento), e X11 cabe como comentário de regressão parcial na #642.

## Rechecagem de 2026-12-11

Só leitura, desta vez incluindo pull requests (a busca anterior olhava só issues). O artigo usa os
números B1 a B11; a coluna `id` liga cada um aos arquivos deste repositório.

| artigo | id | situação em 2026-12-11 |
|---|---|---|
| B1 | X04 | Corrigido também no Node: [nodejs/node#67207](https://github.com/nodejs/node/pull/67207) saiu no v26.14.0 (2026-11-30). No v26.14.0 o caso casa |
| B2 | X12 | [#1100](https://github.com/PCRE2Project/pcre2/issues/1100) segue aberta; correção proposta em [#1123](https://github.com/PCRE2Project/pcre2/pull/1123) (2026-12-03, aberta) |
| B3 | X05 | [#1105](https://github.com/PCRE2Project/pcre2/issues/1105) segue aberta; um comentário de 2026-12-01 mostra a mesma diferença entre interpretador e JIT para quantificador possessivo em lookbehind. Deixa de ser "provável" e passa a conhecido |
| B4 | X03 | **Corrigido por terceiros depois da campanha**: [mrab-regex#660](https://github.com/mrabarnett/mrab-regex/pull/660), na versão 2026.12.6 (2026.12.2 ainda erra) |
| B5 | X13 | **Descrito por terceiros depois da campanha**: a [#1123](https://github.com/PCRE2Project/pcre2/pull/1123) dá `x?(?>\|y)x` como causa comum com a #1100 |
| B6 | X02 | Sem relato encontrado |
| B7 | X01 | Sem relato encontrado; continua no `regex` 2026.12.10. `(a+)+b\1` e `(a+){2}b\1` casam e `(a+)*b\1` não (`exemplos_dialeto.md`) |
| B8 | X10 | Sem relato encontrado; continua no 2026.12.10 |
| B9 | X11 | Sem relato encontrado; continua no 2026.12.10. É **regressão**: certo nas versões 2026.11.23 a 2026.11.25 (depois da correção da #642) e errado a partir da 2026.11.30 (mudança da [#651](https://github.com/mrabarnett/mrab-regex/pull/651)) |
| B10 | X09 | Sem relato encontrado; a 10.49 ainda é a última versão do PCRE2 |
| B11 | X14 | Sem relato encontrado |

Correção ao que está acima: as 10 falhas metamórficas do PCRE2 vêm de X12 (5), X13 (3) e X14 (2).
Nenhuma é de X09 (`results/processed/paper_checks.json`, parte `metamorfico`).

### Checagem com o casador de referência

`scripts/reference_matcher.py` calcula o resultado que cada motor deveria dar segundo as regras do
próprio dialeto; `scripts/paper_checks.py referencia` compara com as saídas gravadas
(`results/processed/paper_checks.json`, parte `referencia`).

- Amostra de 100: nos 98 casos de dialeto todos os motores seguem o modelo; nos 2 suspeitos só o
  motor apontado se desvia. Nos 11 casos mínimos (B1 a B11) também.
- 2.000 regexes do corpus da análise de mutação: 92.186 de 92.190 resultados iguais; os 4 desvios são
  de uma regex só, com `(\1+a*){2}+` no `re`, que é o X02.
- Reduções: as regras de `classify_causes.py` concordam com o casador em 1.413 de 1.456. As 43
  divergências estão listadas em `rotulos_corrigidos`: 23 bugs rotulados como dialeto (a regra de
  `{,n}` vem antes), 19 casos de direção de avaliação do lookbehind rotulados como bug (15 deles X05)
  e 1 X10 rotulado como X13. Os arquivos de rótulos não foram alterados.
- As regras de iteração vazia do `re` e do `regex` e a direção do lookbehind vieram do comportamento
  observado, não da documentação.

Sobre o JIT do PCRE2 (fora do escopo do artigo): ele trata o ponto da asserção como fim do texto para
`$`, `\b` e `\B` em lookbehind de tamanho variável; `(?<=b?$)a` casa em `ba` só com JIT. Já é conhecido:
[#358](https://github.com/PCRE2Project/pcre2/issues/358) e
[#1004](https://github.com/PCRE2Project/pcre2/pull/1004). A #1004 faz o JIT ler até o fim real do
texto, o que pode levá-lo ao comportamento do interpretador no B3; vale acompanhar.
