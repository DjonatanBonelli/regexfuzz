"""M1: sorteia 10 mutantes sobreviventes (nenhum oráculo matou) para inspeção manual.

Imprime arquivo, linha, operador e o trecho antes/depois, com o contexto do código
original, e grava results/raw/m1/sobreviventes_amostra.json. A classificação manual
(equivalente, não alcançado pelo corpus, alcançável mas não detectado) fica em
findings/m1_sobreviventes.md.
"""
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from regexfuzz.mutation import engine_files  # noqa: E402

M1 = os.path.join(ROOT, "results", "raw", "m1")


def main():
    recs = [json.loads(line) for line in open(os.path.join(M1, "mutants.jsonl"))]
    surv = sorted((r for r in recs if "killed" in r and not any(r["killed"][k] for k in ("diff", "mr", "crash"))),
                  key=lambda r: r["id"])
    sample = random.Random(10).sample(surv, min(10, len(surv)))
    print(f"{len(surv)} sobreviventes; amostra de {len(sample)}\n")
    for r in sample:
        src = open(os.path.join(engine_files(r["engine"])[0], r["file"])).read().splitlines()
        lo, hi = max(0, r["line"] - 4), min(len(src), r["line"] + 3)
        print(f"== {r['id']} {r['file']}:{r['line']} {r['op']} {r['desc']} differs={r['differs']} "
              f"diff_var={r['killed']['diff_var']}")
        print(f"   antes:  {r['before'][:200]!r}\n   depois: {r['after'][:200]!r}")
        for i in range(lo, hi):
            print(f"   {i + 1:5d}{'>' if i + 1 == r['line'] else ' '} {src[i]}")
        print()
    json.dump(sample, open(os.path.join(M1, "sobreviventes_amostra.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
