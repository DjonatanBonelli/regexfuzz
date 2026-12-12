# Exemplos de dialeto e formas equivalentes

Gerado por `scripts/paper_checks.py`. `g=` é o span de cada grupo (`-` = não participou).

| caso | regex | string | op | re | regex | pcre2 | re2 | node |
|---|---|---|---|---|---|---|---|---|
| fim do texto | `$` | `\n` | search | (0,0) | (0,0) | (0,0) | (1,1) | (1,1) |
| backreference sem captura | `(a)?\1b` | `b` | fullmatch | não casa | não casa | não casa | sem suporte | (0,1) g=- |
| backreference a grupo aberto | `(a\1)` | `a` | fullmatch | erro | erro | não casa | sem suporte | (0,1) g=(0,1) |
| iteração vazia | `(a?)*` | `a` | fullmatch | (0,1) g=(1,1) | (0,1) g=(1,1) | (0,1) g=(1,1) | (0,1) g=(0,1) | (0,1) g=(0,1) |
| captura zerada por iteração | `(?:(a)\|b)*` | `ab` | fullmatch | (0,2) g=(0,1) | (0,2) g=(0,1) | (0,2) g=(0,1) | (0,2) g=(0,1) | (0,2) g=- |
| limite omitido | `a{,2}` | `aa` | fullmatch | (0,2) | (0,2) | (0,2) | não casa | não casa |
| lookbehind variável | `(?<=a+)b` | `ab` | search | erro | (1,2) | erro | sem suporte | (1,2) |
| X01 | `(a+)*b\1` | `aaba` | fullmatch | (0,4) g=(1,2) | não casa | (0,4) g=(1,2) | sem suporte | (0,4) g=(1,2) |
| X01: com + no lugar de * | `(a+)+b\1` | `aaba` | fullmatch | (0,4) g=(1,2) | (0,4) g=(1,2) | (0,4) g=(1,2) | sem suporte | (0,4) g=(1,2) |
| X01: com {2} no lugar de * | `(a+){2}b\1` | `aaba` | fullmatch | (0,4) g=(1,2) | (0,4) g=(1,2) | (0,4) g=(1,2) | sem suporte | (0,4) g=(1,2) |
| X02 | `(?:a?a){3}+` | `aaaa` | fullmatch | não casa | (0,4) | (0,4) | sem suporte | sem suporte |
| X02: forma atômica | `(?>(?:a?a){3})` | `aaaa` | fullmatch | (0,4) | (0,4) | (0,4) | sem suporte | sem suporte |
| X10 | `(?:a*){1}+a` | `aa` | fullmatch | não casa | (0,2) | não casa | sem suporte | sem suporte |
| X10: forma atômica | `(?>(?:a*){1})a` | `aa` | fullmatch | não casa | não casa | não casa | sem suporte | sem suporte |
