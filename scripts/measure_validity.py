"""E4/E5: taxa de regex válidas por motor, gramática vs baseline (1000 de cada)."""
import json
import os
import random
import statistics
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from regexfuzz import ENGINES, baseline, grammar  # noqa: E402
from regexfuzz.harness import Harness  # noqa: E402

N = 1000


def measure(h, gen):
    st = {e: {"ok": 0, "err": 0, "unsupported": 0} for e in ENGINES}
    lens, any_ok = [], 0
    for _ in range(N):
        p = gen()
        lens.append(len(p))
        res = h.run_many(p, [])
        for e, r in res.items():
            st[e][r["compile"]] += 1
        any_ok += any(r["compile"] == "ok" for r in res.values())
    rate = {e: round(s["ok"] / max(1, s["ok"] + s["err"]), 4) for e, s in st.items()}
    return {"n": N, "mean_len": statistics.mean(lens), "counts": st,
            "valid_rate_supported": rate, "valid_any": any_ok / N}


def main():
    rng = random.Random(4242)
    out = {}
    with Harness() as h:
        out["grammar"] = measure(h, lambda: grammar.generate(rng)[1])
        out["baseline"] = measure(h, lambda: baseline.generate(rng))
    for k, v in out.items():
        print(k, "len média", round(v["mean_len"], 1), "válida em >=1 motor", v["valid_any"],
              v["valid_rate_supported"])
    with open(os.path.join(ROOT, "results", "raw", "validity.json"), "w") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
