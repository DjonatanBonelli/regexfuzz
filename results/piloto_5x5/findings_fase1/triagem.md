# Triagem das divergências (E11)

Fonte dos dados: `findings/triagem.csv` (rótulos manuais), `findings/amostra_triagem.jsonl`
(amostra sorteada), `findings/casos_minimos.md` (saída de cada motor, gerada por
`scripts/minimal_cases.py`) e `results/processed/numbers.json` (contagens, gerado por
`scripts/analyze.py`).

## Como a triagem foi feita

- **Universo.** As 15 execuções produziram 44.852 assinaturas únicas (13.354 sem contar
  compilação), em 40 classes do tipo `tipo|motores` (`results/processed/rq2_classes.csv`).
  A assinatura inclui os recursos da regex, então muitas assinaturas têm a mesma causa.
- **Amostra principal (proporções da RQ2).** O `scripts/reduce.py` sorteou 100 assinaturas
  (seed 99) e reduziu cada uma com ddmin. Dessas, o `scripts/triage_sample.py` sorteou 30
  (seed 7). Só essa amostra entra nas proporções.
- **Falhas metamórficas.** Todas as 10 assinaturas únicas de falha metamórfica (linhas `M01` a `M10`).
- **Busca dirigida (fora das proporções).** Para cada classe sem compilação, reduzimos até
  3 exemplos sorteados (`findings/classes_alvo.json`) e olhamos com atenção as classes em que
  um motor sozinho discorda. Os casos que saíram daí são as linhas `X01` a `X08`.

Rótulos:

- **dialeto:** diferença explicada pela documentação ou especificação de pelo menos um dos motores;
- **suspeita:** caso mínimo, comportamento que contradiz a documentação do próprio motor ou
  a especificação, e nada nos docs que explique;
- **harness:** erro nosso;
- **indeterminado:** nenhuma das anteriores com segurança.

"Suspeita" não é bug confirmado. Nada foi reportado upstream. Os issue trackers e as
referências foram verificados na web em 2026-12-01; o resultado está em
`findings/verificacao-upstream.md` (resumo: X04 já é conhecido e corrigido no V8 15.4;
X01, X02 e X03 não foram encontrados nos trackers). Os outros trechos foram lidos
na documentação local: `man pcre2pattern`, o `__doc__` do `re` e o README do `regex` no
METADATA do pacote.

## Resultado da amostra (30 assinaturas)

| Rótulo | n |
|---|---|
| dialeto | 29 |
| suspeita | 1 |
| harness | 0 |
| indeterminado | 0 |

| id | regex mínima | string | op | motor(es) fora da maioria | causa | rótulo |
|---|---|---|---|---|---|---|
| A01 | `.(\1.{1})[\D]` | `a_ ` | fullmatch | node | backref para grupo aberto ou não participante | dialeto |
| A02 | `(?i:[^A])(a*\1)` | `\n` | fullmatch | node | backref para grupo aberto ou não participante | dialeto |
| A03 | `((?>(\1)))` |  | compile | pcre2 | backref para grupo aberto ou não participante | dialeto |
| A04 | `(?(?<!]{0,}))` |  | compile | regex | lookbehind de tamanho variável | dialeto |
| A05 | `(?<!]*())` |  | compile | regex+node | lookbehind de tamanho variável | dialeto |
| A06 | `(?<=(])+)` |  | compile | regex+node | lookbehind de tamanho variável | dialeto |
| A07 | `[.](?<!A?)` |  | compile | re | lookbehind de tamanho variável | dialeto |
| A08 | `[^\W\w]*` | `b` | search | regex | classe negada que cobre tudo (regex) | **suspeita** |
| A09 | `((-{0}\S)\|){2,}` | `A.` | fullmatch | re2+node | captura em iteração vazia | dialeto |
| A10 | `(()(\1))` |  | compile | pcre2+node | backref para grupo aberto ou não participante | dialeto |
| A11 | `(()(\1))` |  | compile | pcre2+node | backref para grupo aberto ou não participante | dialeto |
| A12 | `((\1))` |  | compile | pcre2+node | backref para grupo aberto ou não participante | dialeto |
| A13 | `(?<!(?>(?>A){,}))` |  | compile | re | sintaxe de quantificador | dialeto |
| A14 | `(?P<g1>(?P=g1)(?))` |  | compile | pcre2 | opções vazias (?) só no PCRE2 | dialeto |
| A15 | `c((?:a)?)*` | `ca` | fullmatch | re2+node | captura em iteração vazia | dialeto |
| A16 | `(((\1)))` |  | compile | pcre2+node | backref para grupo aberto ou não participante | dialeto |
| A17 | `((\1))` |  | compile | pcre2+node | backref para grupo aberto ou não participante | dialeto |
| A18 | `((\1))` |  | compile | pcre2+node | backref para grupo aberto ou não participante | dialeto |
| A19 | `()b(a\D\2\|])` | `baA` | fullmatch | node | backref para grupo aberto ou não participante | dialeto |
| A20 | `(?P<g>(?=\1))` |  | compile | pcre2+node | backref para grupo aberto ou não participante | dialeto |
| A21 | `((?<!]?))` |  | compile | re | lookbehind de tamanho variável | dialeto |
| A22 | `$+` |  | compile | regex+re2 | quantificador em âncora | dialeto |
| A23 | `(?<!(c)+)` |  | compile | regex+node | lookbehind de tamanho variável | dialeto |
| A24 | `(?<=(?>a)w\|A)` |  | compile | re | lookbehind de tamanho variável | dialeto |
| A25 | `(?P<g>\1(?:[.]){2})` | `..` | search | node | backref para grupo aberto ou não participante | dialeto |
| A26 | `(?P<g>c\|\1\|-)` | `-` | search | node | backref para grupo aberto ou não participante | dialeto |
| A27 | `\D(\1\s())b{3}-` | `b bbb-` | fullmatch | node | backref para grupo aberto ou não participante | dialeto |
| A28 | `(\1)b\*c` | `b*c` | fullmatch | node | backref para grupo aberto ou não participante | dialeto |
| A29 | `\21` |  | compile | pcre2+node | escape \N sem grupo vira octal | dialeto |
| A30 | `(())\|(c{3}c\1)-` | `cccc-` | fullmatch | node | backref para grupo aberto ou não participante | dialeto |

Algumas regex mínimas parecem estranhas (`]` solto, `(?)`, `{,}`). Isso acontece porque o
ddmin corta caracteres e só exige que a divergência continue com o mesmo tipo e os mesmos
motores. Duas assinaturas diferentes podem acabar na mesma regex mínima (A10/A11, A17/A18).

### Justificativas das causas de dialeto

- **Backref para grupo aberto ou não participante (16).** No JS, uma referência a um grupo
  que ainda não capturou casa a string vazia (ECMA-262, §22.2.2.7.2 BackreferenceMatcher, verificado). No
  PCRE2 ela falha, a menos que `PCRE2_MATCH_UNSET_BACKREF` esteja ligada (`pcre2pattern`,
  seção Backreferences). O `re` e o `regex` rejeitam na compilação a referência a um grupo
  ainda aberto. A maioria dessas assinaturas vem de autorreferências como `(a\1)`.
- **Lookbehind de tamanho variável (7).** O `re` exige largura fixa ("must be fixed length",
  `__doc__` do `re`). O PCRE2 aceita lookbehind variável desde a 10.43, mas só com comprimento
  máximo limitado, sem `*` ou `+` (`pcre2pattern`, Lookbehind assertions). O `regex` e o V8
  aceitam qualquer tamanho.
- **Captura em iteração vazia (2).** Quando uma iteração de um quantificador não consome
  nada, cada motor faz uma coisa. No PCRE2 o casamento passa para o próximo item
  (`pcre2pattern`, seção sobre `(a?)*`). No JS a iteração vazia é rejeitada e as capturas
  são zeradas a cada iteração (ECMA-262, §22.2.2.3.1 RepeatMatcher, verificado). O `re` e o `regex` aceitam
  uma iteração vazia a mais no fim.
- **Sintaxe (3).** `{,}` é `{0,}` no Python e literal no PCRE2. `(?)` (opções vazias) só é
  aceito pelo PCRE2 (`pcre2pattern`, Internal option setting). Quantificar `$` é recusado por
  `re`, PCRE2 (erro 109) e V8, e aceito por `regex` e RE2.
- **`\21` sem 21 grupos (1).** O PCRE2 lê como octal (`pcre2pattern`, Octal escapes and back
  references), e o V8 também, no modo Annex B. O `re` e o `regex` dão erro de grupo inválido.

## Falhas metamórficas (10 assinaturas únicas)

Todas são da relação `r|s ≡ s|r` (alt_swap), todas só no V8 e todas dentro de um grupo
`(?i:...)`. Nas 10, o oráculo diferencial também acusou divergência (na regex original ou
na variante), então nenhuma foi vista **só** pelo metamórfico. Rótulo: **bug conhecido**, mesma
causa de X04 (nodejs/node#66277). A redução por ddmin de cada uma está em `findings/mr_reduzidas.txt`. Exemplo:
`(?i:|-?[c])` com `"C"` casa em re, regex, PCRE2 e RE2, e não casa no V8.

A sanidade das relações (E7) teve 0 falsos positivos em 5 × 200 casos no `re`
(`results/raw/mr_sanity.json`).

## Busca dirigida (fora das proporções)

| id | caso mínimo | o que acontece | rótulo |
|---|---|---|---|
| X01 | `(a+)*b\1` com `"aaba"` | `regex.fullmatch` dá None; re, PCRE2 e V8 casam com g1=(1,2). Em search, o `regex` devolve (1,4) quando existe match em 0. Contradiz "a primeira posição em que o padrão casa" e a compatibilidade com o `re` que a doc do `regex` promete para a versão 0. Saiu da classe `span\|regex` (`(-+)*( \|c)A\1`, depois do ddmin); a última redução foi manual | **suspeita** |
| X02 | `(?:a?a){3}+` com `"aaaa"` | O `re` não casa, mas casa `(?>(?:a?a){3})`. A doc do `re` diz que `x{m,n}+` equivale a `(?>x{m,n})` (docs.python.org, re, Python 3.11+, verificado: "x{m,n}+ is equivalent to (?>x{m,n})"). `regex` e PCRE2 casam. Classe `match\|re` (38 assinaturas) e `span\|re` | **suspeita** |
| X03 | `[^\s\S]` com `" "` | O `regex` casa qualquer caractere; a classe deveria ser vazia. O mesmo vale para `[^\d\D]` e `[^\w\W]`. Mesma causa de A08. Classes `match\|regex` (191) e `span\|regex` (55). Existe desde o regex 2025.8.29 (antes dava AttributeError, issues #584 e #632) | **suspeita** |
| X04 | `(?i:x\|[a])` com `"A"` | O V8 não casa. `(?i:[a]\|x)` e `/(?:x\|[a])/i` casam; `(?i:\B\|a\|_)` falha e `(?i:b\|a\|_)` casa. Parece que classes (inclusive as que o V8 cria ao juntar alternativas de 1 caractere) perdem o modificador quando não estão na primeira alternativa. Pela proposta de modificadores (ES2025), a flag vale para o grupo inteiro (ECMA-262 2025, UpdateModifiers, verificado). **Já conhecido:** nodejs/node#66277 descreve exatamente "uma classe em qualquer alternativa depois da primeira, dentro de `(?i:…)`"; corrigido no V8 15.4, e o Node 26 (V8 14.6) ainda não tem a correção | **bug conhecido** |
| X05 | `(?<!.?+)b` com `"b"` | O PCRE2 casa e o `regex` não. O PCRE2 casa o lookbehind para frente a partir de um ponto de início, e o `.?+` consome além da posição atual; o `regex` casa para trás. A doc não define possessivo dentro de lookbehind variável | indeterminado |
| X06 | `$` com `"\n"` | Python e PCRE2 casam em 0 (antes do `\n` final); RE2 e V8 em 1. Documentado: `__doc__` do `re`, `pcre2pattern`, sintaxe do RE2 (doc/syntax.txt: "$ at end of text (like \z not \Z)", verificado) | dialeto |
| X07 | `(c*?)*?\|_` com `"cc"` | Só o RE2 dá g1=(0,2); os outros dão (1,2). A doc do RE2 não descreve iterações vazias com quantificador preguiçoso | indeterminado |
| X08 | `\Pc` com `"."` | No `regex`, `\pc` e `\Pc` não casam nenhum caractere (deveriam ser complementares). Veio do baseline e está fora da gramática | indeterminado |

## Resumo para os slides

- Na amostra aleatória, 29 de 30 assinaturas são dialeto e 1 é suspeita. Nenhuma é artefato do harness.
- No total, quatro causas distintas com caso mínimo: três suspeitas sem relato encontrado,
  duas no `regex` (X01; X03 = A08) e uma no `re` (X02), e um bug já conhecido no V8
  (X04 = M01 a M10, nodejs/node#66277, corrigido no V8 15.4).
- O metamórfico achou 10 assinaturas de falha, todas da causa X04 e sem falso positivo
  na triagem. Nenhuma passou despercebida pelo diferencial.
