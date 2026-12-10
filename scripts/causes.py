"""M5: causas distintas em vez de assinaturas.

Para cada run e cada classe (tipo|motores) do run, sorteia até K assinaturas, reduz
cada uma com o ddmin (preservando a classe) e normaliza a regex mínima. O número de
causas distintas de um run é o número de regex mínimas normalizadas diferentes.

Normalização (fixada antes de olhar os resultados da fase 2):
  - literal comum fora de classe (letra, dígito, espaço, _ e -) vira `a`;
    literal escapado (`\\.`, `\\-`, `\\*`) também vira `a`;
  - dentro de classe, cada caractere comum vira `a` e repetições somem (`[ab]` -> `[a]`);
  - nome de grupo vira `g` (`(?P<g1>` -> `(?P<g>`, `(?P=g1)` -> `(?P=g>`);
  - escapes de letra (`\\d`, `\\b`, `\\1`), quantificadores e números ficam como estão.

Uso:  python scripts/causes.py --procs 3
Saída: results/raw/causes.jsonl
"""
import argparse
import glob
import json
import os
import random
import re
import sys
from concurrent.futures import ProcessPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

PLAIN = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _-")
NAME = re.compile(r"\(\?P<\w+>|\(\?P=\w+\)")


GROUP_PREFIX = re.compile(r"\(\?(?:P<g>|P=g\)|<=|<!|[:=!>]|[a-zA-Z]+:|[a-zA-Z]*\)|)")


def normalize(p):
    """Regex mínima normalizada (ver docstring do módulo)."""
    p = NAME.sub(lambda m: "(?P<g>" if m.group().startswith("(?P<") else "(?P=g)", p)
    out, i, n = [], 0, len(p)
    while i < n:
        c = p[i]
        if c == "\\" and i + 1 < n:
            d = p[i + 1]
            if d.isdigit():  # backreference numérica: todos os dígitos
                j = i + 1
                while j < n and p[j].isdigit():
                    j += 1
                out.append(p[i:j])
                i = j
                continue
            out.append("a" if not d.isalnum() else "\\" + d)
            i += 2
            continue
        if c == "(" and p.startswith("(?", i):
            m = GROUP_PREFIX.match(p, i)
            out.append(m.group())
            i = m.end()
            continue
        if c == "[":
            j, first, items = i + 1, True, []
            head = "["
            if j < n and p[j] == "^":
                head += "^"
                j += 1
            while j < n and (p[j] != "]" or first):
                first = False
                if p[j] == "\\" and j + 1 < n:
                    items.append("a" if not p[j + 1].isalnum() else p[j:j + 2])
                    j += 2
                    continue
                if j + 2 < n and p[j + 1] == "-" and p[j + 2] != "]":  # intervalo: fica igual
                    items.append(p[j:j + 3])
                    j += 3
                    continue
                items.append("a" if p[j] in PLAIN else p[j])
                j += 1
            seen, uniq = set(), []
            for x in items:
                if x not in seen:
                    seen.add(x)
                    uniq.append(x)
            out.append(head + "".join(uniq) + ("]" if j < n else ""))
            i = j + 1
            continue
        if c == "{":  # quantificador numérico fica igual
            m = re.match(r"\{\d*(,\d*)?\}", p[i:])
            if m:
                out.append(m.group())
                i += len(m.group())
                continue
        out.append("a" if c in PLAIN else c)
        i += 1
    return "".join(out)


def load_run(path):
    return [json.loads(line) for line in open(path)]


def work(args):
    path, k, seed = args
    from regexfuzz.ddmin import Reducer
    from regexfuzz.harness import Harness
    run = os.path.basename(path).replace("_divs.jsonl", "")
    divs = load_run(path)
    by_class = {}
    for d in divs:
        by_class.setdefault(d["coarse"], []).append(d)
    rng = random.Random(f"{seed}-{run}")
    out = []
    with Harness() as h:
        red = Reducer(h)
        for cls in sorted(by_class):
            for d in rng.sample(by_class[cls], min(k, len(by_class[cls]))):
                op = d["op"]
                s = d["string"] if op else ""
                target = red.outcome(d["pattern"], s, op)[0]
                rec = {"run": run, "config": run[0], "coarse": cls, "kind": d["kind"],
                       "n_sigs_class": len(by_class[cls]), "sig": d["sig"], "pattern": d["pattern"],
                       "string": d["string"], "op": op, "reproduced": target == cls}
                if rec["reproduced"]:
                    p2, s2, n, res = red.reduce(d["pattern"], s, op, target)
                    rec.update({"min_pattern": p2, "min_string": s2 if op else None, "tests": n,
                                "norm": normalize(p2),
                                "outputs": {e: (r["items"][0] if r["compile"] == "ok" and r["items"]
                                                else r["compile"]) for e, r in res.items()}})
                out.append(rec)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--procs", type=int, default=3)
    ap.add_argument("--raw", default=os.path.join(ROOT, "results", "raw"))
    a = ap.parse_args()
    cfg = json.load(open(os.path.join(ROOT, "configs", "campaign.json")))["causes"]
    paths = sorted(glob.glob(os.path.join(a.raw, "[abc]_r*_divs.jsonl")))
    dest = os.path.join(a.raw, "causes.jsonl")
    with ProcessPoolExecutor(a.procs) as ex, open(dest, "w") as f:
        for recs in ex.map(work, [(p, cfg["per_run_class"], cfg["seed"]) for p in paths]):
            for r in recs:
                f.write(json.dumps(r) + "\n")
            f.flush()
            print(recs[0]["run"] if recs else "?", len(recs), "reduções",
                  len({r["norm"] for r in recs if r.get("norm")}), "causas", flush=True)


if __name__ == "__main__":
    main()
