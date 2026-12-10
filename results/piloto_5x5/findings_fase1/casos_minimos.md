# Casos mínimos (saída de cada motor)

Gerado por `scripts/minimal_cases.py`. `g=` lista os spans dos grupos (`-` = não participou).

| id | regex | string | op | re | regex | pcre2 | re2 | node | nota |
|---|---|---|---|---|---|---|---|---|---|
| X01 | `(a+)*b\1` | `aaba` | fullmatch | (0,4) g=(1,2) | sem match | (0,4) g=(1,2) | unsupported | (0,4) g=(1,2) | suspeita: regex perde match com backref após grupo repetido |
| X01b | `(a+)*b\1` | `aaba` | search | (0,4) g=(1,2) | (1,4) g=(1,2) | (0,4) g=(1,2) | unsupported | (0,4) g=(1,2) | mesmo caso em search |
| X02 | `(?:a?a){3}+` | `aaaa` | fullmatch | sem match | (0,4) | (0,4) | unsupported | unsupported | suspeita: re: possessivo {n}+ não equivale a (?>x{n}) |
| X02b | `(?>(?:a?a){3})` | `aaaa` | fullmatch | (0,4) | (0,4) | (0,4) | unsupported | unsupported | forma atômica equivalente pela doc do re |
| X03 | `[^\s\S]` | ` ` | fullmatch | sem match | (0,1) | sem match | sem match | sem match | suspeita: classe negada que cobre tudo (regex) |
| X04 | `(?i:x\|[a])` | `A` | fullmatch | (0,1) | (0,1) | (0,1) | (0,1) | sem match | suspeita: V8: (?i:...) não vale em parte das alternativas |
| X04b | `(?i:[a]\|x)` | `A` | fullmatch | (0,1) | (0,1) | (0,1) | (0,1) | (0,1) | mesma regex com as alternativas trocadas |
| X05 | `(?<!.?+)b` | `b` | search | erro de compilação | sem match | (0,1) | unsupported | unsupported | indeterminado: possessivo dentro de lookbehind variável |
| X06 | `$` | `\n` | search | (0,0) | (0,0) | (0,0) | (1,1) | (1,1) | dialeto: $ antes do \n final |
| X07 | `(c*?)*?\|_` | `cc` | fullmatch | (0,2) g=(1,2) | (0,2) g=(1,2) | (0,2) g=(1,2) | (0,2) g=(0,2) | (0,2) g=(1,2) | indeterminado: captura em iteração vazia |
| X08 | `\Pc` | `.` | search | erro de compilação | sem match | (0,1) | erro de compilação | sem match | indeterminado: propriedade Unicode \pc / \Pc (fora da gramática) |
