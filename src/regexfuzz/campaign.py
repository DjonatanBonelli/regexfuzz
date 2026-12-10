"""Uma repetição de campanha: gera, executa, compara e registra.

Configurações:
  a: baseline aleatório + diferencial
  b: gramática + diferencial
  c: gramática + diferencial + metamórfico
"""
import argparse
import gzip
import json
import os
import random
import resource
import time

from . import ENGINES, baseline, grammar, oracles, strings
from .engines import features
from .harness import Harness

MR_PER_REGEX = 2  # no máximo 2 relações sorteadas por regex na config c


def _out(res, e, i):
    r = res[e]
    if r["compile"] != "ok":
        return r["compile"]
    return r["items"][i] if i is not None and i < len(r["items"]) else "ok"


class Run:
    def __init__(self, config, seed, duration, out_prefix, batch=None, log=True):
        self.config, self.seed, self.duration = config, seed, duration
        self.prefix = out_prefix
        self.rng = random.Random(seed)
        self.sigs, self.mr_sigs = {}, {}
        self.log = gzip.open(out_prefix + "_log.jsonl.gz", "wt", compresslevel=6) if log else None
        self.new, self.new_mr, self.variants = [], [], []
        self.s = {
            "config": config, "seed": seed, "duration": duration, "batch": batch,
            "started_at": time.time(), "n_regex": 0,
            "n_exec": 0, "supported": dict.fromkeys(ENGINES, 0),
            "valid": dict.fromkeys(ENGINES, 0), "n_valid_any": 0, "n_valid_all": 0,
            "raw_div": {"compile": 0, "match": 0, "span": 0, "groups": 0},
            "t_first_div": None, "t_first_any": None, "timeouts": 0, "rterr": 0,
            "mr_applied": dict.fromkeys(oracles.RELATIONS, 0), "mr_exec": 0,
            "mr_fail_raw": 0, "mr_fail_only_raw": 0, "timeline": [],
        }
        self.cov = set()

    def now(self):
        return time.monotonic() - self.t0

    def record(self, div, feats, pattern, string, op, res, i):
        sig = oracles.signature(div, feats)
        s = self.s
        s["raw_div"][div["kind"]] += 1
        t = round(self.now(), 3)
        if s["t_first_any"] is None:
            s["t_first_any"] = t
        if div["kind"] != "compile" and s["t_first_div"] is None:
            s["t_first_div"] = t
        if sig in self.sigs:
            self.sigs[sig]["count"] += 1
            return
        self.new.append(len(self.sigs))
        self.sigs[sig] = {
            "sig": sig, "coarse": oracles.coarse(div), "kind": div["kind"],
            "minority": div["minority"], "features": sorted(feats), "count": 1, "t": t,
            "i": s["n_regex"] - 1, "ord": len(self.sigs),
            "pattern": pattern, "string": string, "op": op,
            "outputs": {e: _out(res, e, i) for e in res},
        }

    def step(self, h):
        s, rng = self.s, self.rng
        ast = None
        if self.config == "a":
            pattern = baseline.generate(rng)
        else:
            ast, pattern = grammar.generate(rng)
        strs = strings.generate(rng, ast, pattern)
        items = [(x, "fullmatch") for x in strs] + [(x, "search") for x in strs]
        feats = features(pattern)
        res = h.run_many(pattern, items)
        s["n_regex"] += 1
        s["n_exec"] += len(items)
        ok = []
        for e, r in res.items():
            if r["compile"] != "unsupported":
                s["supported"][e] += 1
                if r["compile"] == "ok":
                    s["valid"][e] += 1
                    ok.append(e)
                    s["timeouts"] += sum("timeout" in it for it in r["items"])
                    s["rterr"] += sum("rterr" in it for it in r["items"])
        if ok:
            s["n_valid_any"] += 1
            self.cov |= feats
            if all(res[e]["compile"] != "err" for e in res):
                s["n_valid_all"] += 1
        divs = oracles.differential(res, len(items))
        for i, d in divs:
            string, op = (None, None) if i is None else items[i]
            self.record(d, feats, pattern, string, op, res, i)
        if self.config == "c" and ast is not None and ok:
            fm_div = {i for i, d in divs if i is not None and i < len(strs)}
            self.metamorphic(h, ast, pattern, strs, res, feats, fm_div)
        self.write_log(pattern, strs)

    def write_log(self, pattern, strs):
        """M2: uma linha por regex executada (índice, tempo, regex, strings, assinaturas novas)."""
        if self.log is None:
            return
        rec = {"i": self.s["n_regex"] - 1, "t": round(self.now(), 3), "p": pattern, "s": strs}
        if self.new:
            rec["new"] = self.new
        if self.new_mr:
            rec["new_mr"] = self.new_mr
        if self.variants:
            rec["v"] = self.variants
        self.log.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self.new, self.new_mr, self.variants = [], [], []

    def metamorphic(self, h, ast, pattern, strs, res, feats, fm_div):
        s, rng = self.s, self.rng
        rels = [r for r in oracles.RELATIONS if oracles.sites(ast, r)]
        for rel in rng.sample(rels, min(MR_PER_REGEX, len(rels))):
            var = oracles.apply_relation(ast, rel, rng)
            vp = grammar.render(var)
            if vp == pattern:
                continue
            s["mr_applied"][rel] += 1
            self.variants.append(vp)
            vres = h.run_many(vp, [(x, "fullmatch") for x in strs])
            s["mr_exec"] += len(strs)
            var_div = {i for i, d in oracles.differential(vres, len(strs)) if i is not None}
            fails = {}
            for e, i in oracles.metamorphic(res, vres, len(strs)):
                fails.setdefault(i, []).append(e)
            for i, engs in fails.items():
                engs = sorted(engs, key=ENGINES.index)
                only = i is not None and i not in fm_div and i not in var_div
                s["mr_fail_raw"] += 1
                s["mr_fail_only_raw"] += only
                sig = f"{rel}|{'+'.join(engs)}|{','.join(sorted(feats))}"
                rec = self.mr_sigs.get(sig)
                if rec is None:
                    self.new_mr.append(len(self.mr_sigs))
                    rec = self.mr_sigs[sig] = {
                        "sig": sig, "relation": rel, "engines": engs, "count": 0, "only_count": 0,
                        "t": round(self.now(), 3), "i": s["n_regex"] - 1, "ord": len(self.mr_sigs),
                        "pattern": pattern, "variant": vp,
                        "string": None if i is None else strs[i],
                        "orig": {e: _out(res, e, i) for e in engs},
                        "var": {e: _out(vres, e, i) for e in engs}, "only_mr": only,
                    }
                rec["count"] += 1
                rec["only_count"] += only

    def run(self):
        self.t0 = time.monotonic()
        next_tick = 10
        with Harness() as h:
            while self.now() < self.duration:
                self.step(h)
                if self.now() >= next_tick:
                    self.s["timeline"].append([next_tick, self.n_unique(False), self.n_unique(True),
                                               self.s["n_regex"]])
                    next_tick += 10
            self.s["worker_restarts"] = {e: w.restarts for e, w in h.workers.items()}
            self.s["harness_timeouts"] = h.timeouts
        self.finish()

    def n_unique(self, with_compile):
        return sum(1 for v in self.sigs.values() if with_compile or v["kind"] != "compile")

    def finish(self):
        s = self.s
        s["elapsed"] = round(self.now(), 2)
        s["exec_per_s"] = round(s["n_exec"] / s["elapsed"], 1)
        s["regex_per_s"] = round(s["n_regex"] / s["elapsed"], 2)
        me, ch = resource.getrusage(resource.RUSAGE_SELF), resource.getrusage(resource.RUSAGE_CHILDREN)
        s["cpu_s"] = {"self": round(me.ru_utime + me.ru_stime, 1),
                      "workers": round(ch.ru_utime + ch.ru_stime, 1)}
        s["maxrss_kb"] = {"self": me.ru_maxrss, "workers_max": ch.ru_maxrss}
        if self.log is not None:
            self.log.close()
        s["coverage"] = sorted(self.cov)
        s["unique_div"] = self.n_unique(False)
        s["unique_div_with_compile"] = self.n_unique(True)
        s["unique_coarse"] = len({v["coarse"] for v in self.sigs.values() if v["kind"] != "compile"})
        s["unique_coarse_with_compile"] = len({v["coarse"] for v in self.sigs.values()})
        s["mr_unique"] = len(self.mr_sigs)
        s["mr_unique_only"] = sum(1 for v in self.mr_sigs.values() if v["only_count"] > 0)
        with open(self.prefix + ".json", "w") as f:
            json.dump(s, f, indent=1)
        with open(self.prefix + "_divs.jsonl", "w") as f:
            for v in self.sigs.values():
                f.write(json.dumps(v) + "\n")
        with open(self.prefix + "_mr.jsonl", "w") as f:
            for v in self.mr_sigs.values():
                f.write(json.dumps(v) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", choices="abc", required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--duration", type=float, default=300)
    ap.add_argument("--out", required=True, help="prefixo dos arquivos de saída")
    ap.add_argument("--batch", type=int, default=None, help="lote da campanha (M2)")
    ap.add_argument("--no-log", action="store_true", help="não grava o log por regex")
    a = ap.parse_args()
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    Run(a.config, a.seed, a.duration, a.out, batch=a.batch, log=not a.no_log).run()


if __name__ == "__main__":
    main()
