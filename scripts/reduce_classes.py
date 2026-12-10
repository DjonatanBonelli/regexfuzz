"""E11 (busca dirigida): reduz até 3 exemplos sorteados de cada classe sem compilação
(findings/classes_alvo.json) e as falhas metamórficas únicas (findings/mr_reduzidas.txt)."""
import glob, json, random, sys, os
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT + "/src")
from regexfuzz.ddmin import Reducer
from regexfuzz.harness import Harness
pool = {}
for p in sorted(glob.glob(ROOT + "/results/raw/[abc]_r*_divs.jsonl")):
    for l in open(p):
        d = json.loads(l)
        if d["kind"] != "compile":
            pool.setdefault(d["coarse"], []).append(d)
rng = random.Random(11)
out = []
with Harness() as h:
    red = Reducer(h)
    for k in sorted(pool, key=lambda k: -len(pool[k])):
        exs = rng.sample(pool[k], min(3, len(pool[k])))
        print(f"== {k}  ({len(pool[k])} assinaturas)")
        for d in exs:
            s = d["string"]
            t = red.outcome(d["pattern"], s, d["op"])[0]
            if t != k:
                print("   não reproduz", d["pattern"]); continue
            p2, s2, n, res = red.reduce(d["pattern"], s, d["op"], t)
            o = {e: (r["items"][0] if r["compile"] == "ok" else r["compile"]) for e, r in res.items()}
            out.append({"coarse": k, "n_sigs": len(pool[k]), "pattern": d["pattern"], "string": s, "op": d["op"], "min_pattern": p2, "min_string": s2, "tests": n, "outputs": o})
            print(f"   {p2!r:30s} {s2!r:12s} {d['op']:9s} " + " | ".join(f"{e}:{(v if isinstance(v,str) else (('nm') if not v.get('m') else str(tuple(v['span']))+str(v['groups'])))}" for e, v in o.items()))


        lines = []
        for l in open(ROOT + "/results/processed/rq2_mr_unique.jsonl"):
            d = json.loads(l)
            for p in (d["pattern"], d["variant"]):
                t = red.outcome(p, d["string"], "fullmatch")[0]
                if t and "node" in t:
                    p2, s2, n, res = red.reduce(p, d["string"], "fullmatch", t)
                    lines.append(f"{t} {p!r} -> {p2!r} {s2!r} {n} " + str({e: (v["items"][0] if v["compile"] == "ok" else v["compile"]) for e, v in res.items()}))
                    break
        open(ROOT + "/findings/mr_reduzidas.txt", "w").write("\n".join(lines) + "\n")
json.dump(out, open(ROOT + "/findings/classes_alvo.json", "w"), indent=1)
