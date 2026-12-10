"""M4: cobertura de código real (linhas e ramos) de re/_parser.py, re/_compiler.py e
regex/_regex_core.py, recompilando as regex logadas de cada run (sem rodar a campanha de novo).

Para cada run, compila as regex do log na ordem em que foram geradas e mede a cobertura
acumulada em pontos de corte (número de regex). Os pontos incluem N_comum (o menor número
de regex entre todos os runs, igual para todas as configurações) e o total do run.
Regex repetidas não mudam a cobertura (a compilação é determinística), então cada texto
é compilado uma vez só. Na config (c) há também a medida "com variantes", que inclui as
variantes metamórficas compiladas pelo run.

Uso:  python scripts/coverage_runs.py --procs 3
"""
import argparse
import glob
import gzip
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "results", "raw")
OUT = os.path.join(RAW, "coverage")

CHILD = r"""
import gzip, json, os, sys, warnings
warnings.simplefilter("ignore")
import coverage
log, out, ncommon, with_var = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4] == "1"
targets, total = json.loads(sys.argv[5]), int(sys.argv[6])
cov = coverage.Coverage(branch=True, include=targets, cover_pylib=True, data_file=None)
cov.start()
import re, regex          # importados com a cobertura ligada: o nível de módulo conta igual para todos
from re import _compiler
cov.stop()
recs = gzip.open(log, "rt")  # lido em fluxo: o log de um run pode ter centenas de milhares de linhas
cps = sorted({n for n in (100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000, 200000, 500000,
                          1000000) if n < total} | {min(ncommon, total), total})
seen, res, k = set(), [], 0

def measure(n):
    row = {"n": n, "unique": len(seen), "files": {}}
    for t in targets:
        a = cov._analyze(t).numbers
        row["files"][os.path.basename(t)] = {
            "lines": a.n_executed, "lines_total": a.n_statements,
            "branches": a.n_executed_branches, "branches_total": a.n_branches}
    return row

for cp in cps:
    cov.start()
    while k < cp:
        r = json.loads(next(recs))
        pats = [r["p"]] + (r.get("v", []) if with_var else [])
        for p in pats:
            if p in seen:
                continue
            seen.add(p)
            try:
                _compiler.compile(p, 0)
            except Exception:
                pass
            try:
                regex.compile(p, cache_pattern=False)
            except Exception:
                pass
        k += 1
    cov.stop()
    res.append(measure(cp))
json.dump({"log": os.path.basename(log), "n_regex": total, "n_common": ncommon,
           "with_variants": with_var, "checkpoints": res}, open(out, "w"), indent=1)
print(os.path.basename(out), total, len(seen))
"""


def targets():
    import re

    import regex
    rd, xd = os.path.dirname(re.__file__), os.path.dirname(regex.__file__)
    return [os.path.join(rd, "_parser.py"), os.path.join(rd, "_compiler.py"),
            os.path.join(xd, "_regex_core.py")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--procs", type=int, default=3)
    ap.add_argument("--raw", default=RAW)
    a = ap.parse_args()
    out = os.path.join(a.raw, "coverage")
    os.makedirs(out, exist_ok=True)
    runs = sorted(glob.glob(os.path.join(a.raw, "[abc]_r*.json")))
    ncommon = min(json.load(open(r))["n_regex"] for r in runs)
    print("N comum =", ncommon)
    child = os.path.join(out, "_child.py")
    open(child, "w").write(CHILD)
    jobs = []
    for r in runs:
        name = os.path.basename(r)[:-5]
        log = r[:-5] + "_log.jsonl.gz"
        n = json.load(open(r))["n_regex"]
        jobs.append((log, os.path.join(out, name + ".json"), "0", n))
        if name.startswith("c_"):
            jobs.append((log, os.path.join(out, name + "_var.json"), "1", n))
    jobs.sort(key=lambda j: (j[2], -j[3]))  # maiores primeiro; "com variantes" por último
    tg = json.dumps(targets())

    def go(job):
        log, dest, wv, n = job
        if os.path.exists(dest):
            return
        subprocess.run([sys.executable, child, log, dest, str(ncommon), wv, tg, str(n)], check=True)

    with ThreadPoolExecutor(a.procs) as ex:
        list(ex.map(go, jobs))
    os.remove(child)


if __name__ == "__main__":
    main()
