"""M6: amostra aleatória de 100 assinaturas sem compilação, reduzidas pelo ddmin.

Gera:
  findings/amostra_triagem100.jsonl  casos reduzidos com a saída de cada motor (base da rotulagem)
  findings/triagem_cega.csv          mesmos 100 casos, sem rótulo, para dois avaliadores humanos

A rotulagem do agente fica em findings/triagem100.csv (feita à mão a partir do .jsonl).
O universo é o conjunto de assinaturas únicas de todos os runs (primeira ocorrência),
só dos tipos match, span e groups. Seed e tamanho em configs/campaign.json.
"""
import csv
import glob
import json
import os
import random
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from regexfuzz import ENGINES  # noqa: E402
from regexfuzz.ddmin import Reducer  # noqa: E402
from regexfuzz.harness import Harness  # noqa: E402

RAW = os.path.join(ROOT, "results", "raw")
FIND = os.path.join(ROOT, "findings")
SLIM = ("sig", "coarse", "kind", "minority", "pattern", "string", "op")


def pool_noncompile():
    pool = {}
    for path in sorted(glob.glob(os.path.join(RAW, "[abc]_r*_divs.jsonl"))):
        run = os.path.basename(path).replace("_divs.jsonl", "")
        for line in open(path):
            d = json.loads(line)
            if d["kind"] == "compile" or d["sig"] in pool:
                continue
            pool[d["sig"]] = {**{k: d[k] for k in SLIM}, "run": run}
    return [pool[k] for k in sorted(pool)]


def fmt(o):
    if isinstance(o, str):
        return {"ok": "ok", "err": "erro de compilação", "unsupported": "sem suporte"}.get(o, o)
    if "timeout" in o:
        return "timeout"
    if "rterr" in o:
        return "erro em execução"
    if not o.get("m"):
        return "sem match"
    g = "" if not o.get("groups") else " g=" + ",".join(
        "-" if x is None else f"({x[0]},{x[1]})" for x in o["groups"])
    return f"({o['span'][0]},{o['span'][1]}){g}"


def main():
    cfg = json.load(open(os.path.join(ROOT, "configs", "campaign.json")))["triage_sample"]
    pool = pool_noncompile()
    sample = random.Random(cfg["seed"]).sample(pool, min(cfg["n"], len(pool)))
    print(f"{len(pool)} assinaturas sem compilação; amostra de {len(sample)}")
    recs = []
    with Harness() as h:
        red = Reducer(h)
        for k, d in enumerate(sample, 1):
            target = red.outcome(d["pattern"], d["string"], d["op"])[0]
            rec = {**d, "id": f"T{k:03d}", "reproduced": target == d["coarse"], "pool_size": len(pool)}
            if rec["reproduced"]:
                p2, s2, n, res = red.reduce(d["pattern"], d["string"], d["op"], target)
                rec.update({"min_pattern": p2, "min_string": s2, "tests": n,
                            "outputs": {e: (r["items"][0] if r["compile"] == "ok" and r["items"]
                                            else r["compile"]) for e, r in res.items()}})
            recs.append(rec)
            print(rec["id"], rec["coarse"], repr(rec.get("min_pattern")), repr(rec.get("min_string")), flush=True)
    with open(os.path.join(FIND, "amostra_triagem100.jsonl"), "w") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(os.path.join(FIND, "triagem_cega.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "regex_min", "string_min", "op"] + [f"saida_{e}" for e in ENGINES]
                   + ["rotulo_avaliador1", "causa_avaliador1", "rotulo_avaliador2", "causa_avaliador2"])
        for r in recs:
            if not r["reproduced"]:
                continue
            w.writerow([r["id"], r["min_pattern"], r["min_string"], r["op"]]
                       + [fmt(r["outputs"][e]) for e in ENGINES] + ["", "", "", ""])


if __name__ == "__main__":
    main()
