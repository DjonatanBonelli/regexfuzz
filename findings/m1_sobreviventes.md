# M1: inspeção manual de 10 mutantes sobreviventes

Fonte: `results/raw/m1/sobreviventes_amostra.json`, sorteada por `scripts/m1_survivors.py`
(seed 10) entre os 185 mutantes que nenhum oráculo matou (`results/raw/m1/mutants.jsonl`).
Nenhum dos 185 tem saída diferente da do original em alguma entrada do corpus
(`differs = false` em todos, ver `results/processed/m1_revocacao.csv`). Ou seja, os
sobreviventes não escaparam dos oráculos: o corpus não os distingue do original.

| mutante | local | mudança | avaliação |
|---|---|---|---|
| regex_mut_0186 | `_regex_core.py:3419` | `return self` vira `pass` no ramo de dobra de caixa completa | equivalente no corpus: o caminho seguinte só muda algo para caracteres que se expandem na dobra de caixa, e o alfabeto é ASCII |
| re_mut_0025 | `_compiler.py:530` | `hi > MAXCODE` vira `hi >= MAXCODE` | equivalente: quando `hi == MAXCODE` a atribuição `hi = MAXCODE` não muda nada |
| regex_mut_0071 | `_regex_core.py:1615` | `version == VERSION1 and source.match('-')` vira `or` | não exercitado: só muda com `--` dentro de classe na versão 0, que a gramática não gera |
| regex_mut_0114 | `_regex_core.py:3215` | `if reverse` vira `if not reverse` (flag `REVERSE_OP` do lookaround) | provavelmente equivalente: o sentido do lookaround é dado pelo terceiro campo do opcode (`not self.behind`) e pelo `compile(self.behind)` do subpadrão |
| regex_mut_0191 | `_regex_core.py:3601` | negação do teste que encerra o cálculo do *firstset* | equivalente quanto ao resultado: o *firstset* é uma otimização de busca |
| re_mut_0010 | `_compiler.py:539` | negação do teste que procura prefixo literal | equivalente quanto ao resultado: só desliga a otimização de prefixo |
| re_mut_0138 | `_compiler.py:198` | backreference com IGNORECASE passa a usar a variante de LOCALE | equivalente no corpus: para ASCII as duas variantes dão o mesmo resultado |
| regex_mut_0093 | `_regex_core.py:2285` | negação do teste de UNICODE ao fatorar prefixo comum de alternativas | equivalente no corpus: só importa para sequências que se expandem na dobra de caixa |
| regex_mut_0125 | `_regex_core.py:3589` | `return False` vira `pass` em `can_be_affix` | equivalente: a função passa a devolver `None`, que também é falso |
| re_mut_0259 | `_parser.py:575` | `this in '-&~\|'` vira `not in` | equivalente quanto ao resultado: só muda quando o `FutureWarning` de conjunto é emitido |

Resumo: 8 dos 10 são equivalentes (ou só mudam otimizações e avisos), 1 é provavelmente
equivalente (regex_mut_0114) e 1 é alcançável mas não exercitado pela gramática
(regex_mut_0071). Nenhum é um defeito observável que os oráculos deixaram passar.

## Ajuste feito durante a medição (registrado)

Na primeira rodada, 22 mutantes do `regex` foram contados como mortos pelo oráculo de
crash por um timeout numa única variante metamórfica,
`(?:\-)(?i:.?.|c+(?:(?:c*b*)*?)*){2,3}-`, em que o próprio original leva perto de 1 s.
Antes de olhar os números finais, fixamos a regra: entrada em que o motor original passa
de 0,25 s (um quarto do timeout) é "lenta", e um timeout novo nela não conta
(`scripts/run_mutants.py --slow`, `results/raw/m1/slow.json`: uma entrada em cada motor).
Os 26 mutantes afetados foram reavaliados (`results/raw/m1/redo_slow.txt`); a rodada
anterior está em `results/raw/m1/mutants_antes_regra_lenta.jsonl`. Três mutantes que
imprimiam a saída de depuração do `re` no stdout quebraram o protocolo do worker; o worker
passou a desviar o stdout do motor para o stderr e eles foram reavaliados
(`results/raw/m1/harness_errors_primeira_rodada.jsonl`).
