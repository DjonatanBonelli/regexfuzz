"""M1: defeitos injetados (mutantes) e revocação dos oráculos.

Etapas:
  --prepare   corpus fixo (gramática, seed fixa), saídas dos 5 motores originais
              (uma vez só), linhas cobertas pelo corpus, sítios de mutação e
              amostra estratificada por (arquivo, operador).
  --identity  roda a cópia sem mutação de cada motor: precisa dar zero mortes.
  --run       avalia os mutantes sorteados (só o mutante roda; o resto vem do
              pré-cálculo) e grava results/raw/m1/mutants.jsonl (retoma se parar).

Uso:  python scripts/run_mutants.py --prepare
      python scripts/run_mutants.py --identity
      python scripts/run_mutants.py --run --procs 4
"""
import argparse
import gzip
import json
import multiprocessing as mp
import os
import random
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))

from regexfuzz import ENGINES, grammar, oracles, strings  # noqa: E402
from regexfuzz import mutation as M  # noqa: E402
from regexfuzz.harness import Harness  # noqa: E402
from regexfuzz.mutoracle import crash_kill, diff_kill, mr_kill, same_output  # noqa: E402

OUT = os.path.join(ROOT, "results", "raw", "m1")
CFG = json.load(open(os.path.join(ROOT, "configs", "campaign.json")))["mutation"]
PROBE = "a"  # mutante trivial: muda o resultado até da regex `a`
PROBE_ITEMS = [[s, op] for op in ("fullmatch", "search") for s in ("", "a", "b", "aa", "ba", "ab")]
MAX_TIMEOUTS = 25
MAX_SECONDS = 240
RLIMIT_MB = 1024


# --------------------------------------------------------------------------
# Preparação
# --------------------------------------------------------------------------
def build_corpus(n, seed):
    rng = random.Random(seed)
    vrng = random.Random(seed + 1)
    corpus = []
    for _ in range(n):
        ast, p = grammar.generate(rng)
        strs = strings.generate(rng, ast, p)
        var = {}
        for rel in oracles.RELATIONS:
            v = oracles.apply_relation(ast, rel, vrng)
            if v is not None:
                vp = grammar.render(v)
                if vp != p:
                    var[rel] = vp
        corpus.append({"p": p, "s": strs, "v": var})
    return corpus


def items_of(strs):
    return [[x, "fullmatch"] for x in strs] + [[x, "search"] for x in strs]


def run_originals(corpus):
    with Harness() as h:
        probe = h.run_many(PROBE, PROBE_ITEMS)
        for k, c in enumerate(corpus):
            c["res"] = h.run_many(c["p"], items_of(c["s"]))
            c["vres"] = {rel: h.run_many(vp, [[x, "fullmatch"] for x in c["s"]]) for rel, vp in c["v"].items()}
            if k % 500 == 0:
                print("originais", k, flush=True)
    return probe


COV_SNIPPET = r"""
import coverage, json, sys
cov = coverage.Coverage(branch=False, include=sys.argv[2].split(","), cover_pylib=True, data_file=None)
cov.start()
import re, regex
from re import _compiler
pats = json.load(open(sys.argv[1]))
for p in pats:
    for f in (lambda x: _compiler.compile(x, 0), lambda x: regex.compile(x, cache_pattern=False)):
        try:
            f(p)
        except Exception:
            pass
cov.stop()
d = cov.get_data()
print(json.dumps({f: sorted(d.lines(f) or []) for f in d.measured_files()}))
"""


def covered_lines(patterns):
    """Linhas dos arquivos-alvo executadas ao compilar o corpus nos motores originais."""
    files = [os.path.join(M.engine_files(e)[0], fn) for e in ("re", "regex") for fn in M.engine_files(e)[1]]
    with tempfile.TemporaryDirectory() as td:
        pj = os.path.join(td, "p.json")
        json.dump(patterns, open(pj, "w"))
        script = os.path.join(td, "cov.py")
        open(script, "w").write(COV_SNIPPET)
        out = subprocess.check_output([sys.executable, script, pj, ",".join(files)], text=True)
    return {os.path.basename(k): set(v) for k, v in json.loads(out).items()}


SLOW_TIMEOUT = 0.25  # entrada "lenta": o original passa de 0,25 s (1/4 do timeout)


def slow_inputs():
    """Regex e variantes em que o motor original estoura 0,25 s.

    Nessas entradas um timeout do mutante não conta como morte (o original está perto
    do limite de 1 s e o resultado dependeria da carga da máquina).
    """
    _init()
    corpus = _DATA["corpus"]
    out = {}
    for eng in ("re", "regex"):
        slow = []
        with Harness(engines=[eng], timeout=SLOW_TIMEOUT) as h:
            for j, c in enumerate(corpus):
                r = h.run_many(c["p"], items_of(c["s"]))[eng]
                if r.get("error") == "timeout" or any("timeout" in it for it in r["items"]):
                    slow.append(c["p"])
                for vp in c["v"].values():
                    r = h.run_many(vp, [[x, "fullmatch"] for x in c["s"]])[eng]
                    if r.get("error") == "timeout" or any("timeout" in it for it in r["items"]):
                        slow.append(vp)
        out[eng] = sorted(set(slow))
        print(eng, len(out[eng]), "entradas lentas:", out[eng][:5])
    json.dump(out, open(os.path.join(OUT, "slow.json"), "w"), indent=1)


def _mask(o, m):
    """Cópias de o e m sem as posições em que algum dos dois deu timeout."""
    if o["compile"] != "ok" or m is None or m["compile"] != "ok":
        return o, m
    keep = [i for i in range(max(len(o["items"]), len(m["items"])))
            if not (i < len(o["items"]) and "timeout" in o["items"][i])
            and not (i < len(m["items"]) and "timeout" in m["items"][i])]
    pick = lambda r: {**r, "items": [r["items"][i] for i in keep if i < len(r["items"])]}  # noqa: E731
    return pick(o), pick(m)


def prepare():
    os.makedirs(OUT, exist_ok=True)
    t0 = time.monotonic()
    corpus = build_corpus(CFG["corpus_n"], CFG["corpus_seed"])
    probe = run_originals(corpus)
    with gzip.open(os.path.join(OUT, "corpus.json.gz"), "wt") as f:
        json.dump({"probe": probe, "corpus": corpus}, f)
    pats = [PROBE] + [c["p"] for c in corpus] + [v for c in corpus for v in c["v"].values()]
    lines = covered_lines(pats)
    sites, sample = {}, []
    for eng in ("re", "regex"):
        d, files = M.engine_files(eng)
        by_file = {}
        for fn in files:
            ss = M.enumerate_sites(open(os.path.join(d, fn), encoding="utf-8").read())
            for s in ss:
                s["covered"] = (s["line"] in lines.get(fn, set())) or not s["in_function"]
            by_file[fn] = ss
            sites[fn] = {"total": len(ss), "covered": sum(s["covered"] for s in ss),
                         "by_op": {op: [sum(1 for s in ss if s["op"] == op),
                                        sum(1 for s in ss if s["op"] == op and s["covered"])]
                                   for op in M.OPERATORS}}
        cov_by_file = {fn: [s for s in ss if s["covered"]] for fn, ss in by_file.items()}
        for k, (fn, s) in enumerate(M.stratified_sample(cov_by_file, CFG["n_per_engine"], CFG["seed"]), 1):
            sample.append({"id": f"{eng}_mut_{k:04d}", "engine": eng, "file": fn, "site": s})
    json.dump({"sites": sites, "corpus_n": len(corpus),
               "n_variants": sum(len(c["v"]) for c in corpus),
               "variants_by_relation": {r: sum(r in c["v"] for c in corpus) for r in oracles.RELATIONS},
               "seconds": round(time.monotonic() - t0, 1)},
              open(os.path.join(OUT, "sites.json"), "w"), indent=1)
    json.dump(sample, open(os.path.join(OUT, "sample.json"), "w"), indent=1)
    print(json.dumps(sites, indent=1))
    print(len(sample), "mutantes sorteados")


# --------------------------------------------------------------------------
# Avaliação de um mutante
# --------------------------------------------------------------------------
_DATA = {}


def _init(out=None):
    """Carrega o corpus pré-calculado (em cada processo do pool; `out` vem do pai)."""
    global OUT
    OUT = out or OUT
    with gzip.open(os.path.join(OUT, "corpus.json.gz"), "rt") as f:
        _DATA.update(json.load(f))
    sp = os.path.join(OUT, "slow.json")
    _DATA["slow"] = {k: set(v) for k, v in json.load(open(sp)).items()} if os.path.exists(sp) else {}


def evaluate(task):
    """Roda o mutante no corpus e aplica as três regras de morte (com subtração do original)."""
    eng, name, file, site = task["engine"], task["id"], task["file"], task["site"]
    probe, corpus = _DATA["probe"], _DATA["corpus"]
    t0 = time.monotonic()
    root = tempfile.mkdtemp(prefix="mut_", dir=os.environ.get("REGEXFUZZ_MUT_WORK"))
    rec = {"id": name, "engine": eng, "file": file, "op": site["op"] if site else "ID",
           "desc": site["desc"] if site else "identidade", "line": site["line"] if site else None}
    try:
        _, before, after = M.materialize(eng, name, root, file, site)
        rec["before"], rec["after"] = (before or "")[:300], (after or "")[:300]
        os.environ["REGEXFUZZ_MUT_PATH"] = root
        os.environ["REGEXFUZZ_RLIMIT_AS_MB"] = str(RLIMIT_MB)
        os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
        kill = {"diff": None, "diff_var": None, "mr": None, "crash": None}
        mr_rel = {r: False for r in oracles.RELATIONS}
        differs = False
        orig_h = None

        slow = _DATA.get("slow", {}).get(eng, set())

        def same(o, m, pattern):
            """Saída igual à do original; em entrada lenta, ignora posições com timeout."""
            if pattern in slow:
                o, m = _mask(o, m)
            return same_output(o, m)

        def confirm_timeout(pattern, items, probs):
            """Um timeout novo só conta se a entrada não é lenta no original e se o original,
            rodado de novo agora, não estoura também."""
            nonlocal orig_h
            if not any(p[1] == "timeout" for p in probs):
                return probs
            if pattern in slow:
                return {p for p in probs if p[1] != "timeout"}
            if orig_h is None:
                orig_h = Harness(engines=[eng])
            o = orig_h.run_many(pattern, items)[eng]
            otime = {p for p in probs if p[1] == "timeout" and (
                (p[0] == "compile" and o.get("error") == "timeout") or
                (p[0] != "compile" and p[0] < len(o["items"]) and "timeout" in o["items"][p[0]]))}
            return probs - otime

        with Harness(engines=[name]) as h:
            mp_ = h.run_many(PROBE, PROBE_ITEMS)[name]
            rec["trivial"] = (not same_output(probe[eng], mp_)) or bool(crash_kill(probe[eng], mp_))
            aborted = False
            for j, c in enumerate(corpus):
                if h.timeouts > MAX_TIMEOUTS or time.monotonic() - t0 > MAX_SECONDS:
                    aborted = True
                    break
                items = items_of(c["s"])
                mres = h.run_many(c["p"], items)[name]
                o = c["res"][eng]
                differs |= not same(o, mres, c["p"])
                d = diff_kill(c["res"], eng, mres, len(items))
                if d and kill["diff"] is None:
                    kill["diff"] = {"j": j, "p": c["p"], "ex": str(sorted(d)[0])}
                cr = confirm_timeout(c["p"], items, crash_kill(o, mres))
                if cr:
                    differs = True
                    if kill["crash"] is None:
                        kill["crash"] = {"j": j, "p": c["p"], "ex": str(sorted(cr, key=str)[0])}
                fm = [[x, "fullmatch"] for x in c["s"]]
                for rel, vp in c["v"].items():
                    mv = h.run_many(vp, fm)[name]
                    ov = c["vres"][rel][eng]
                    differs |= not same(ov, mv, vp)
                    m = mr_kill(o, ov, mres, mv, len(c["s"]))
                    if m:
                        mr_rel[rel] = True
                        if kill["mr"] is None:
                            kill["mr"] = {"j": j, "p": c["p"], "v": vp, "rel": rel, "ex": str(sorted(m, key=str)[0])}
                    dv = diff_kill(c["vres"][rel], eng, mv, len(fm))
                    if dv and kill["diff_var"] is None:
                        kill["diff_var"] = {"j": j, "p": vp, "ex": str(sorted(dv)[0])}
                    crv = confirm_timeout(vp, fm, crash_kill(ov, mv))
                    if crv:
                        differs = True
                        if kill["crash"] is None:
                            kill["crash"] = {"j": j, "p": vp, "ex": str(sorted(crv, key=str)[0])}
            rec["timeouts"] = h.timeouts
            rec["n_regex_done"] = j + 1 if not aborted else j
        if orig_h is not None:
            orig_h.close()
        rec.update({"aborted": aborted, "differs": differs or rec["trivial"],
                    "killed": {k: v is not None for k, v in kill.items()},
                    "mr_by_relation": mr_rel, "evidence": kill})
    except Exception as e:  # erro do nosso lado: registra e segue
        rec["harness_error"] = f"{type(e).__name__}: {e}"[:300]
    finally:
        shutil.rmtree(root, ignore_errors=True)
    rec["seconds"] = round(time.monotonic() - t0, 1)
    return rec


def run(procs, which, limit):
    sample = json.load(open(os.path.join(OUT, "sample.json")))
    if which:
        sample = [s for s in sample if s["engine"] == which]
    out = os.path.join(OUT, "mutants.jsonl")
    done = set()
    if os.path.exists(out):
        done = {json.loads(line)["id"] for line in open(out)}
    todo = [s for s in sample if s["id"] not in done][:limit]
    print(f"{len(todo)} mutantes a avaliar ({len(done)} já feitos), {procs} processos", flush=True)
    t0 = time.monotonic()
    with mp.Pool(procs, initializer=_init, initargs=(OUT,)) as pool, open(out, "a") as f:
        for k, rec in enumerate(pool.imap_unordered(evaluate, todo), 1):
            f.write(json.dumps(rec) + "\n")
            f.flush()
            kl = rec.get("killed", {})
            print(f"[{time.monotonic() - t0:6.0f}s] {k}/{len(todo)} {rec['id']} {rec['op']} {rec['desc']} "
                  f"triv={rec.get('trivial')} D={kl.get('diff')} M={kl.get('mr')} C={kl.get('crash')} "
                  f"{rec['seconds']}s {rec.get('harness_error', '')}", flush=True)


def identity():
    _init()
    res = [evaluate({"engine": e, "id": f"{e}_mut_ident", "file": None, "site": None}) for e in ("re", "regex")]
    json.dump(res, open(os.path.join(OUT, "identity.json"), "w"), indent=1)
    for r in res:
        print(r["id"], r.get("differs"), r.get("killed"), r.get("trivial"), r["seconds"], r.get("harness_error"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--identity", action="store_true")
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--slow", action="store_true", help="marca as entradas lentas no original")
    ap.add_argument("--redo", default=None, help="arquivo com ids a reavaliar (substitui as linhas)")
    ap.add_argument("--procs", type=int, default=3)
    ap.add_argument("--engine", choices=["re", "regex"], default=None)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--out", default=None, help="pasta de saída (padrão results/raw/m1)")
    ap.add_argument("--corpus-n", type=int, default=None, help="só para testes rápidos")
    ap.add_argument("--n-per-engine", type=int, default=None, help="só para testes rápidos")
    a = ap.parse_args()
    global OUT
    if a.out:
        OUT = a.out
    if a.corpus_n:
        CFG["corpus_n"] = a.corpus_n
    if a.n_per_engine:
        CFG["n_per_engine"] = a.n_per_engine
    if a.prepare:
        prepare()
    if a.slow:
        slow_inputs()
    if a.redo:
        ids = set(open(a.redo).read().split())
        path = os.path.join(OUT, "mutants.jsonl")
        keep = [line for line in open(path) if json.loads(line)["id"] not in ids]
        open(path, "w").writelines(keep)
        print(len(ids), "mutantes serão reavaliados")
    if a.identity:
        identity()
    if a.run:
        run(a.procs, a.engine, a.limit)


if __name__ == "__main__":
    main()
