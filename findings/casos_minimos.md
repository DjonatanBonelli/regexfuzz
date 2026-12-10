# Casos mínimos (saída de cada motor)

Gerado por `scripts/minimal_cases.py`. `g=` lista os spans dos grupos (`-` = não participou).

| id | regex | string | op | re | regex | pcre2 | re2 | node | nota |
|---|---|---|---|---|---|---|---|---|---|
| X01 | `(a+)*b\1` | `aaba` | fullmatch | (0,4) g=(1,2) | sem match | (0,4) g=(1,2) | unsupported | (0,4) g=(1,2) | suspeita: backref para grupo repetido: o regex fica com a captura de uma iteração anterior |
| X01b | `(a+)*b\1` | `aaba` | search | (0,4) g=(1,2) | (1,4) g=(1,2) | (0,4) g=(1,2) | unsupported | (0,4) g=(1,2) | mesmo caso em search |
| X02 | `(?:a?a){3}+` | `aaaa` | fullmatch | sem match | (0,4) | (0,4) | unsupported | unsupported | suspeita: x{n}+ não equivale a (?>x{n}) como diz a documentação do re |
| X02b | `(?>(?:a?a){3})` | `aaaa` | fullmatch | (0,4) | (0,4) | (0,4) | unsupported | unsupported | forma atômica equivalente pela doc do re |
| X03 | `[^\s\S]` | ` ` | search | sem match | (0,1) | sem match | sem match | sem match | suspeita: classe negada que cobre tudo casa qualquer caractere |
| X04 | `(?i:x\|[a])` | `A` | fullmatch | (0,1) | (0,1) | (0,1) | (0,1) | sem match | bug conhecido: classe fora da primeira alternativa perde o (?i:) |
| X04b | `(?i:[a]\|x)` | `A` | fullmatch | (0,1) | (0,1) | (0,1) | (0,1) | (0,1) | mesma regex com as alternativas trocadas |
| X05 | `(?<!.?+)b` | `b` | search | erro de compilação | sem match | (0,1) | unsupported | unsupported | bug conhecido (provável): possessivo ou atômico dentro de lookbehind não tenta o ramo vazio |
| X06 | `$` | `\n` | search | (0,0) | (0,0) | (0,0) | (1,1) | (1,1) | dialeto: $ antes do \n final |
| X07 | `(c*?)*?\|_` | `cc` | fullmatch | (0,2) g=(1,2) | (0,2) g=(1,2) | (0,2) g=(1,2) | (0,2) g=(0,2) | (0,2) g=(1,2) | indeterminado: iteração vazia com quantificador preguiçoso no RE2 |
| X08 | `\Pc` | `.` | search | erro de compilação | sem match | (0,1) | erro de compilação | sem match | indeterminado: \pc e \Pc não são complementares no regex |
| X09 | `(a\|^){0}b` | `ab` | search | (1,2) g=- | (1,2) g=- | sem match | (1,2) g=- | (1,2) g=- | suspeita: grupo de captura com {0} e ^ deixa o padrão ancorado (pcre2test /I: anchored) |
| X09b | `(?:^){0}b` | `ab` | search | (1,2) | (1,2) | (1,2) | (1,2) | (1,2) | grupo sem captura: casa |
| X10 | `(?:a*){1}+a` | `aa` | fullmatch | sem match | (0,2) | sem match | unsupported | unsupported | suspeita: {1}+ possessivo não é atômico no regex |
| X10b | `(?>(?:a*){1})a` | `aa` | fullmatch | sem match | sem match | sem match | unsupported | unsupported | forma atômica: ninguém casa |
| X11 | `(?:(?i:_)\|[^ab])` | `A` | fullmatch | (0,1) | sem match | (0,1) | (0,1) | (0,1) | suspeita: classe negada vira insensível a caixa ao lado de (?i:c) com c sem caixa |
| X11b | `(?:(?i:e)\|[^ab])` | `A` | fullmatch | (0,1) | (0,1) | (0,1) | (0,1) | (0,1) | com letra no (?i:), caso corrigido em #642 |
| X12 | `a*(?:b)?+a` | `aa` | fullmatch | (0,2) | (0,2) | sem match | unsupported | unsupported | bug conhecido: auto-possessificação antes de grupo opcional possessivo |
| X12b | `a*(?:b)?a` | `aa` | fullmatch | (0,2) | (0,2) | (0,2) | (0,2) | (0,2) | sem o possessivo: casa |
| X13 | `b*(?>\|c)b` | `b` | search | (0,1) | (0,1) | sem match | unsupported | unsupported | suspeita: auto-possessificação antes de grupo atômico com ramo vazio |
| X13b | `b*(?>c\|)b` | `b` | search | (0,1) | (0,1) | (0,1) | unsupported | unsupported | ramo vazio em segundo lugar: casa |
| X14 | `(?:z\|(?=x)y){0}a` | `a` | search | (0,1) | (0,1) | sem match | unsupported | (0,1) | suspeita: lookahead dentro de grupo com {0} define o primeiro caractere (pcre2test /I: first code unit = x) |
| X14b | `(?:(?=x)y\|z){0}a` | `a` | search | (0,1) | (0,1) | (0,1) | unsupported | (0,1) | lookahead na primeira alternativa: casa |
