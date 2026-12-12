# regexfuzz: fuzzing diferencial e metamórfico de motores de regex

> **English summary.** Artifact of the paper *Dialect or Bug? An Empirical Evaluation of Differential
> and Metamorphic Oracles for Regular Expression Engines* (final project, Software Testing,
> PPGPCA/UFFS, 2026). It generates regexes from a grammar (and from a random baseline),
> runs them on Python `re`, PyPI `regex`, PCRE2, RE2 and V8 (Node), compares the results
> (differential oracle), checks metamorphic relations inside each engine, and reduces failing
> cases with delta debugging. Paper source and PDF: `paper/sbc-en/`. Seeds: `configs/campaign.json`.
> The large raw files of the campaign (per-regex logs and divergence lists, ~1 GB) are not in
> the repository: download `campaign-raw-data.tar` from the
> [`campaign-data` release](https://github.com/DjonatanBonelli/regexfuzz/releases/tag/campaign-data)
> and extract it in `results/raw/`. Everything else, including every processed table and figure,
> is here. The rest of this README is in Portuguese.

Autores: Djonatan Bonelli, Eduardo Porfírio e João Piva (grupo 7).

Artefato do trabalho final de Testes de Software (grupo 7). Gera regex por
gramática (e por um baseline aleatório), roda cada regex em cinco motores,
compara os resultados (oráculo diferencial), testa relações metamórficas
dentro de cada motor e reduz os casos com delta debugging (ddmin).

## Motores

| Motor | Como roda | Versão usada |
|---|---|---|
| Python `re` | worker Python | Python 3.14.10 |
| PyPI `regex` | worker Python | 2026.11.30 |
| PCRE2 | worker Python, `ctypes` na `libpcre2-8.so` do sistema | 10.49 |
| RE2 | worker Python, `google-re2` (wheel para 3.14) | google-re2 1.1.20251105 |
| V8 | um processo Node persistente (`node_worker.js`) | Node v26.13.1 |

As versões exatas e o `pip freeze` de cada campanha ficam em `results/raw/env.json`.

## Estrutura

```
src/regexfuzz/
  grammar.py     gerador por gramática (AST) e renderização no texto canônico
  baseline.py    baseline aleatório (caracteres e metacaracteres, mesmo tamanho médio)
  strings.py     strings de entrada: derivadas da AST, mutadas e aleatórias (ASCII, <= 16)
  engines.py     recursos léxicos, tradução por motor, motores Python, worker (inclui mutantes)
  node_worker.js worker persistente do V8
  harness.py     workers com timeout de 1 s por chamada (mata e recria o worker)
  oracles.py     oráculo diferencial, assinatura de deduplicação, relações metamórficas
  ddmin.py       ddmin e redutor de divergências
  campaign.py    uma repetição de campanha (grava o log por regex, M2)
  cuts.py        M3: corte de um run por número de regex ou por tempo
  mutation.py    M1: sítios de mutação, cópia isolada do pacote, amostra estratificada
  mutoracle.py   M1: regras de morte com subtração do original
  stats.py       Â12, Holm, intervalo de Wilson e kappa de Cohen
scripts/
  check_engines.py      versão e ok/indisponível de cada motor (grava env.json)
  run_campaign.py       M2: campanha em lotes justos (ou piloto com --pilot)
  measure_validity.py   taxa de regex válidas (gramática vs baseline)
  mr_sanity.py          sanidade das relações metamórficas no re
  reduce.py             RQ3: ddmin numa amostra das divergências únicas
  run_mutants.py        M1: corpus, saídas originais, mutantes e avaliação
  m1_survivors.py       M1: amostra de 10 sobreviventes para inspeção manual
  coverage_runs.py      M4: cobertura de linhas e ramos recompilando os logs
  causes.py             M5: reduções por run e classe (regex mínima normalizada)
  classify_causes.py    M5/M6: causa de cada redução por regras validadas na triagem
  taxonomy.py           M6: taxonomia de todas as classes
  triage_sample.py      M6: amostra de 100, reduzida, e planilha cega
  label_triagem100.py   M6: rótulos do agente para a amostra de 100 (decisão manual registrada)
  kappa.py              M6: kappa de Cohen quando a planilha cega for preenchida
  minimal_cases.py      saída de cada motor para os casos mínimos de findings/suspeitas.csv
  analyze.py            tabelas, estatística e figuras (regenera results/processed e figures)
  paper_checks.py       números do artigo que não saem do analyze.py (origem das falhas metamórficas,
                        checagem dos rótulos, limite de reduções, cobertura por arquivo)
  reference_matcher.py  casador de referência: o resultado esperado de cada motor segundo as regras do
                        próprio dialeto (usado para checar os rótulos da triagem)
  demo.py               demonstração rápida: casos mínimos, fuzzer por alguns segundos e ddmin ao vivo
  reduce_classes.py     busca dirigida da fase 1 (não usada na fase 2)
configs/campaign.json   configurações, seeds, duração, amostras e parâmetros de M1, M5 e M6
results/raw/            saídas brutas da fase 2 (runs, logs, m1/, coverage/, causes*.jsonl)
results/processed/      CSVs e numbers.json gerados por analyze.py
results/figures/        figuras PNG geradas por analyze.py
results/pilot_fase2/    piloto de 2 min com 3 e com 6 processos (escolha do paralelismo)
results/piloto_5x5/     fase 1 inteira (5 × 5 min), preservada, com a triagem da fase 1
findings/               triagem, taxonomia, suspeitas, casos mínimos, verificação upstream
tests/                  testes pytest
paper/resultados.md     texto-base do artigo (metodologia, resultados, ameaças)
```

## Decisões de projeto (mitigações do plano)

- **Tradução por motor (A3).** O texto canônico usa a sintaxe do Python. Para o V8,
  `(?P<n>...)` vira `(?<n>...)` e `(?P=n)` vira `\k<n>`. RE2 não tem lookaround,
  backreference, grupo atômico nem quantificador possessivo; V8 não tem os dois
  últimos. Nesses casos o motor fica como `unsupported` e sai da comparação.
- **Normalização (A4).** Saída `{m, span, groups}` com `None` para grupo não
  participante. Fullmatch nativo em `re`, `regex` e RE2; em PCRE2 com
  `PCRE2_ANCHORED | PCRE2_ENDANCHORED`; no V8 como `^(?:r)$` sem flag `m`.
  Grupos no V8 vêm da flag `d` (índices).
- **Alfabeto ASCII (A5):** `abcA0_ -.` e `\n`.
- **Timeouts (A6):** cada motor roda em processo separado; uma chamada acima de 1 s
  mata e recria o worker. Timeouts e erros de execução não contam como divergência.
  Quantificadores limitados a `{m,n}` com n <= 5 e no máximo 3 aninhados.
- **Node persistente (A7):** um processo por campanha, protocolo JSON por linha.
- **Compilação à parte (A8):** "um motor aceita, outro rejeita" é a categoria `compile`;
  a RQ1 é reportada com e sem ela.
- **Assinatura fixada antes da campanha (A9):**
  `tipo | motores fora da classe majoritária | recursos léxicos da regex`, com tipo em
  `compile`, `match`, `span`, `groups` (o primeiro nível em que os motores diferem).
  Empate na classe majoritária: vence a classe do primeiro motor na ordem
  `re, regex, pcre2, re2, node`. Também registramos uma assinatura grossa
  (`tipo | motores`), definida junto, antes da campanha.
- **Relações metamórficas (A10):** só o booleano de fullmatch; `(?:...)` para não mudar
  a numeração de grupos; `r{n}` só sem grupos de captura; `[ab]` só para classes sem
  intervalo, negação ou escape; nenhuma relação dentro de grupo atômico ou possessivo;
  com backreference na regex, só a relação de classe se aplica.
- **ddmin:** preserva a assinatura grossa (a completa inclui os recursos, que a redução
  remove). A candidata não pode ter recursos léxicos nem escapes de letra ausentes da
  original, para a redução não trocar a causa da divergência.

## Dados brutos grandes

Os logs por regex (`results/raw/*_log.jsonl.gz`) e as listas de divergências
(`results/raw/*_divs.jsonl`) da campanha somam ~1 GB e ficam fora do git. Baixe
`campaign-raw-data.tar` da release `campaign-data` e extraia dentro de `results/raw/`:

```bash
gh release download campaign-data -R DjonatanBonelli/regexfuzz -p campaign-raw-data.tar
tar -xf campaign-raw-data.tar -C results/raw
```

Só são necessários para refazer M3, M4, M5, a triagem e o ddmin a partir dos brutos; as tabelas e
figuras já processadas estão em `results/processed/` e `results/figures/`.

## Como reproduzir

```bash
cd artefato
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/check_engines.py
.venv/bin/python -m pytest -q tests

# Escolha do paralelismo (piloto de 2 min, 1 lote)
.venv/bin/python scripts/run_campaign.py --pilot 120 --per-config 1 --out results/pilot_fase2/p3
.venv/bin/python scripts/run_campaign.py --pilot 120 --per-config 2 --out results/pilot_fase2/p6

# M2: campanha 10 × 30 min, 3 processos por lote (~5 h); --resume retoma se parar
.venv/bin/python scripts/run_campaign.py

.venv/bin/python scripts/measure_validity.py
.venv/bin/python scripts/mr_sanity.py
.venv/bin/python scripts/reduce.py                 # RQ3: ddmin em 100 assinaturas
.venv/bin/python scripts/triage_sample.py          # M6: amostra de 100 + planilha cega
.venv/bin/python scripts/label_triagem100.py       # M6: rótulos do agente (findings/triagem100.csv)

# M1: mutantes (~20 min com 4 processos)
.venv/bin/python scripts/run_mutants.py --prepare --identity --slow
.venv/bin/python scripts/run_mutants.py --run --procs 4
.venv/bin/python scripts/m1_survivors.py

.venv/bin/python scripts/coverage_runs.py --procs 4  # M4 (~45 min)
.venv/bin/python scripts/causes.py --procs 1         # M5 (~25 min)
.venv/bin/python scripts/classify_causes.py          # M5/M6: causas por regras
.venv/bin/python scripts/taxonomy.py                 # M6: todas as classes
.venv/bin/python scripts/minimal_cases.py
.venv/bin/python scripts/kappa.py                    # depois que o grupo preencher a planilha cega
.venv/bin/python scripts/analyze.py
```

Requisitos: Python 3.14, Node 26 e a `libpcre2-8.so` do sistema (o `pcre2test` do sistema foi
usado só para conferir casos à mão). Nada é compilado. As seeds estão em `configs/campaign.json`.
A campanha é limitada por tempo, então uma nova execução dá números próximos, não idênticos;
o corpus e a amostra de mutantes do M1 são determinísticos. Os mutantes são cópias isoladas
criadas numa pasta temporária (`REGEXFUZZ_MUT_WORK`); os arquivos do `re` e do `regex`
instalados nunca são alterados.

## Resultados (onde estão)

- `results/processed/numbers.json`: todos os números citados em `paper/resultados.md` e no roteiro.
- RQ1 e M2: `rq1_summary.csv`, `rq1_stats.csv`, `runs.csv`, `m2_vazao.csv`, `m2_vazao_por_lote.csv`,
  `piloto_paralelismo.csv`.
- M3: `m3_mesmo_n.csv`, `m3_stats.csv`. M4: `m4_cobertura_curvas.csv`, `m4_cobertura_final.csv`,
  `m4_stats.csv`. M5: `m5_causas.csv`, `m5_stats.csv`.
- M1: `m1_revocacao.csv` (Venn por motor e por grupo), `m1_por_operador.csv`;
  brutos em `results/raw/m1/`.
- RQ2/M6: `rq2_classes.csv`, `rq2_triagem100_proporcoes.csv`, `rq2_triagem100_causas.csv`,
  `rq2_mr_unique.jsonl`, `kappa.json`; `findings/`.
- RQ3: `rq3_ddmin.csv`. Validade: `validity.csv`.
- `paper_checks.json` (gerado por `scripts/paper_checks.py`) e `findings/exemplos_dialeto.md`
  (Tabela 1 do artigo).
- Numeração das perguntas no artigo: RQ1 geração, RQ2 precisão do diferencial, RQ3 os dois oráculos
  nas faltas injetadas (M1), RQ4 ddmin. Os nomes dos arquivos seguem a numeração antiga.
- Figuras: `results/figures/fig0` a `fig10`.

## Desvios em relação ao plano

Fase 1 (mantidos): RE2 instalou por wheel; "execução" é um par (regex, string, op) nos 5
motores; na config (c) cada regex recebe até 2 relações; o ddmin preserva a assinatura grossa;
a triagem tem o rótulo "indeterminado"; sem `fuzzingbook`.

Fase 2:

- Paralelismo: 3 processos por lote (um de cada configuração). O piloto mostrou que 6 processos
  dão a mesma vazão total (CPU saturada), então 6 só dividiria a vazão de cada run.
- M1 rodou depois da campanha, porque a campanha já ocupava cerca de 80% da CPU. Foram 300
  mutantes por motor (o máximo do plano), sorteados só entre sítios em linhas executadas pelo
  corpus (ou no nível de módulo); a fração de sítios cobertos está em `results/raw/m1/sites.json`.
- M1: duas correções durante a medição, registradas em `findings/m1_sobreviventes.md` (regra de
  entrada lenta para timeouts e desvio do stdout do motor no worker).
- M5: a deduplicação pela regex mínima normalizada quase não junta nada (93% das reduções viram
  "causas" distintas). Por isso a contagem principal de causas usa as causas rotuladas por regras
  (`scripts/classify_causes.py`), validadas contra os 100 rótulos manuais (95 de 100).
- M6: a amostra de 100 não inclui as 30 da fase 1, porque o universo de assinaturas mudou e 19
  das 30 antigas eram de compilação. Todas as classes foram rotuladas por meio das causas.
