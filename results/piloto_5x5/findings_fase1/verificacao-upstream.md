# Verificação na web (2026-12-01)

Versões testadas: Python 3.14.10, `regex` 2026.11.30, PCRE2 10.49, google-re2 1.1.20251105 e Node v26.13.1 (V8 14.6.202.34).

## Suspeitas

| id | caso | situação | evidência |
|---|---|---|---|
| X04 | `(?i:x\|[a])` contra `"A"` no V8 | **Bug já conhecido e corrigido upstream** | [nodejs/node#66277](https://github.com/nodejs/node/issues/66277), aberta em 2026-09-25: um comentário cita exatamente "uma classe em qualquer alternativa depois da primeira, dentro de `(?i:…)`". Corrigido no V8 15.4 e com backport proposto para o Node 26 ([nodejs/node#67207](https://github.com/nodejs/node/pull/67207)). O Node 26.13.1 que usamos tem o V8 14.6, por isso ainda falha |
| X02 | `(?:a?a){3}+` contra `"aaaa"` no `re` | **Não encontrado no tracker** | A documentação do Python 3 diz que "x{m,n}+ is equivalent to (?>x{m,n})", e `(?>(?:a?a){3})` casa. Bugs parecidos foram corrigidos ([cpython#100061](https://github.com/python/cpython/issues/100061) e [cpython#106052](https://github.com/python/cpython/issues/106052), com `*+`), mas nenhum issue com repetição fixa. Probe local: `{3}+` e `{3,3}+` falham; `{2}+`, `{1,3}+` e `++` casam |
| X01 | `(a+)*b\1` contra `"aaba"` no `regex` | **Não encontrado no tracker** | Busca em mrabarnett/mrab-regex por backreference e grupo repetido: só [#408](https://github.com/mrabarnett/mrab-regex/issues/408), corrigido em 2021 e diferente do nosso. Falha igual nas versões 2025.7.34, 2026.9.29, 2026.11.9 e 2026.11.30. Com `(?V1)` casa; `(a)*b\1` e `(a\|aa)*b\1` casam no V0. O problema aparece com `+` dentro do grupo repetido |
| X03 | `[^\s\S]` casa qualquer caractere no `regex` | **Não encontrado no tracker** | Issues vizinhas: [#584](https://github.com/mrabarnett/mrab-regex/issues/584) (`AnyAll`, corrigida em 2025.8.29) e [#632](https://github.com/mrabarnett/mrab-regex/issues/632) (`[^\d\D]` com IGNORECASE, corrigida em 2026.11.9). Na 2025.7.34, `[^\s\S]` dava AttributeError; da 2026.9.29 em diante, casa tudo. Parece uma regressão introduzida pela correção da #584, sem issue aberta |

## Referências

| referência | situação |
|---|---|
| ECMA-262 2025, §22.2.2.7.2 BackreferenceMatcher | Confere: se o grupo é `undefined`, a backreference casa vazio ("If r is undefined, return c(x)") |
| ECMA-262 2025, §22.2.2.3.1 RepeatMatcher | Confere: as capturas do corpo são zeradas a cada iteração ("set cap[k] to undefined") |
| RegExp Modifiers (TC39) | Confere: estágio 4 em 2024-10, entrou no ES2025; UpdateModifiers aplica a flag ao grupo inteiro |
| Python `re`, possessivos | Confere: "x{m,n}+ is equivalent to (?>x{m,n})" (Python 3.11+) |
| RE2 `doc/syntax.txt` | Confere: "$ at end of text (like \z not \Z)" |
| Klees, Ruef, Cooper, Wei e Hicks, "Evaluating Fuzz Testing", ACM CCS 2018, pp. 2123–2138, doi:10.1145/3243734.3243804 | Confere |
| Çakar, Lee e Davis, "Towards the Systematic Testing of Regular Expression Engines", arXiv:2603.00311, fev. 2026, apresentado no JAWs 2026 | Confere. **O ReTest também combina fuzzing por gramática com teste metamórfico** (16 relações tiradas da álgebra de Kleene) e avalia no PCRE. O metamórfico **não** é diferencial nosso |

## O que muda na apresentação

- Restam três suspeitas sem relato encontrado (X01, X02 e X03), e o X04 vira **bug real e já conhecido**. Isso é bom para o slide: o fuzzer reencontrou sozinho um bug confirmado pelos mantenedores.
- No posicionamento contra o ReTest, nosso diferencial é: diferencial entre 5 motores no ecossistema Python, medição de quanto do diferencial é dialeto (29 de 30) e a comparação empírica metamórfico × diferencial no mesmo orçamento. O metamórfico em si não é novo.
