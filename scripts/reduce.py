"""E8/RQ3: reduz com ddmin uma amostra das divergências únicas da campanha.

Junta as assinaturas únicas de todos os arquivos *_divs.jsonl, sorteia até N
(seed fixa) e reduz regex e string preservando a assinatura grossa.
"""
import argparse
import glob
import json
import os
import random
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from regexfuzz.ddmin import Reducer  # noqa: E402
from regexfuzz.harness import Harness  # noqa: E402


def load(pattern):
    pool = {}
    for path in sorted(glob.glob(pattern)):
        run = os.path.basename(path).replace("_divs.jsonl", "")
        for line in open(path):
            d = json.loads(line)
            if d["sig"] in pool:  # primeira ocorrência de cada assinatura
                continue
            pool[d["sig"]] = {k: d[k] for k in ("sig", "coarse", "kind", "pattern", "string", "op")}
            pool[d["sig"]]["run"] = run
    return [pool[k] for k in sorted(pool)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--inputs", default=os.path.join(ROOT, "results", "raw", "[abc]_r*_divs.jsonl"))
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=99)
    ap.add_argument("--out", default=os.path.join(ROOT, "results", "raw", "ddmin.jsonl"))
    a = ap.parse_args()
    divs = load(a.inputs)
    sample = random.Random(a.seed).sample(divs, min(a.n, len(divs)))
    print(f"{len(divs)} assinaturas únicas, reduzindo {len(sample)}")
    with Harness() as h, open(a.out, "w") as f:
        red = Reducer(h)
        for k, d in enumerate(sample):
            op = d["op"]
            s = d["string"] if op else ""
            target = red.outcome(d["pattern"], s, op)[0]
            rec = {"sig": d["sig"], "coarse": d["coarse"], "kind": d["kind"], "run": d["run"],
                   "pattern": d["pattern"], "string": d["string"], "op": op,
                   "reproduced": target == d["coarse"]}
            if rec["reproduced"]:
                t = time.monotonic()
                p2, s2, n, res = red.reduce(d["pattern"], s, op, target)
                rec.update({"min_pattern": p2, "min_string": s2 if op else None, "tests": n,
                            "seconds": round(time.monotonic() - t, 3),
                            "outputs": {e: (r["items"][0] if r["compile"] == "ok" and r["items"]
                                            else r["compile"]) for e, r in res.items()}})
            f.write(json.dumps(rec) + "\n")
            f.flush()
            if k % 10 == 0:
                print(k, rec.get("min_pattern"), repr(rec.get("min_string")), rec.get("tests"))


if __name__ == "__main__":
    main()
