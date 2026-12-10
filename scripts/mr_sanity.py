"""E7: sanidade das relações metamórficas no `re` (200 casos por relação).

Um caso é uma regex da gramática que compila no `re`, com a relação aplicada.
Qualquer diferença no booleano de fullmatch é falso positivo da relação.
"""
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from regexfuzz import grammar, oracles, strings  # noqa: E402
from regexfuzz.harness import Harness  # noqa: E402

N = 200


def main():
    rng = random.Random(777)
    out = {}
    with Harness(["re"]) as h:
        for rel in oracles.RELATIONS:
            cases = fps = checks = 0
            examples = []
            while cases < N:
                ast, p = grammar.generate(rng)
                var = oracles.apply_relation(ast, rel, rng)
                if var is None:
                    continue
                strs = strings.generate(rng, ast, p)
                items = [(s, "fullmatch") for s in strs]
                ro = h.run_many(p, items)
                if ro["re"]["compile"] != "ok":
                    continue
                vp = grammar.render(var)
                rv = h.run_many(vp, items)
                cases += 1
                checks += len(items)
                f = oracles.metamorphic(ro, rv, len(items))
                if f:
                    fps += 1
                    examples.append({"pattern": p, "variant": vp,
                                     "strings": [strs[i] for _, i in f if i is not None]})
            out[rel] = {"cases": cases, "checks": checks, "false_positives": fps,
                        "examples": examples[:5]}
            print(f"{rel:11s} casos={cases} checagens={checks} falsos_positivos={fps}")
    with open(os.path.join(ROOT, "results", "raw", "mr_sanity.json"), "w") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
