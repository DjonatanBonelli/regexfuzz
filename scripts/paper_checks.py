"""Números do artigo que não saem do analyze.py.

  causas       efeito do limite de 3 reduções por classe e run na contagem de causas (valor exato)
  metamorfico  origem de cada falha metamórfica, por reexecução
  referencia   checagem dos rótulos com o casador de referência (reference_matcher.py): nos casos de
               dialeto todo motor segue as próprias regras; nos de bug, o motor suspeito se desvia
  rotulos      checagem complementar (não citada no artigo): reexecuta os casos reduzidos em versões
               que corrigem bugs e com otimizações do PCRE2 desligadas
  dialeto      exemplos de dialeto (Tabela 1) e formas equivalentes dos casos suspeitos
  cobertura    ramos por arquivo e ramos que só o baseline alcança

Precisa de Node >= 26.14.0 (corrige X04) e, para `rotulos`, de um regex >= 2026.12.6 (corrige X03)
numa pasta separada, sem trocar o da campanha:
    .venv/bin/pip install --target /tmp/regex-novo regex==2026.12.10
    .venv/bin/python scripts/paper_checks.py --regex-novo /tmp/regex-novo
`cobertura` recompila os logs de 14 runs (~15 min) e guarda os arcos em --arcos.

Saídas: results/processed/paper_checks.json e findings/exemplos_dialeto.md
"""
import argparse
import ast
import csv
import ctypes
import glob
import gzip
import importlib.util
import json
import os
import re
import statistics as st
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from math import comb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from regexfuzz import ENGINES  # noqa: E402
from regexfuzz.engines import Pcre2Engine  # noqa: E402
from regexfuzz.harness import Harness  # noqa: E402
from regexfuzz.oracles import coarse, item_divergence  # noqa: E402
from regexfuzz.stats import a12, holm  # noqa: E402
from reference_matcher import Matcher, Pike, Unsupported, expected  # noqa: E402

RAW = os.path.join(ROOT, "results", "raw")
PROC = os.path.join(ROOT, "results", "processed")
FIND = os.path.join(ROOT, "findings")


def jsonl(*path):
    with open(os.path.join(*path)) as f:
        return [json.loads(line) for line in f]


# --------------------------------------------------------------------------- causas
def causas():
    """Nº esperado de causas por run se só k reduções por classe fossem sorteadas (rarefação)."""
    runs = defaultdict(lambda: defaultdict(list))
    for r in jsonl(RAW, "causes_labeled.jsonl"):
        if r["kind"] != "compile":
            runs[(r["config"], r["run"])][r["coarse"]].append(r["causa_regra"])
    out = {}
    for k in (1, 2, 3):
        per = defaultdict(list)
        for (config, _), classes in runs.items():
            total = 0.0
            for cause in {c for v in classes.values() for c in v}:
                miss = 1.0
                for v in classes.values():
                    m, n, kk = len(v), v.count(cause), min(k, len(v))
                    miss *= comb(m - n, kk) / comb(m, kk)
                total += 1 - miss
            per[config].append(total)
        out[k] = {c: round(st.median(v), 2) for c, v in sorted(per.items())}
        out[k]["razao_b_a"] = round(out[k]["b"] / out[k]["a"], 2)
    return out


# --------------------------------------------------------------------------- PCRE2 em outros modos
class Pcre2Mode(Pcre2Engine):
    """PCRE2 com um verbo inicial, como (*NO_AUTO_POSSESS), ou com JIT."""

    def __init__(self, verb="", jit=False):
        super().__init__()
        self.verb, self.jit = verb, jit
        self.lib.pcre2_jit_compile_8.argtypes = [ctypes.c_void_p, ctypes.c_uint32]

    def item(self, p, s, op):
        """Saída para (regex, string, op), ou None se não compilar ou falhar."""
        L, b = self.lib, (self.verb + p).encode("ascii")
        err, off, cnt = ctypes.c_int(), ctypes.c_size_t(), ctypes.c_uint32()
        # fullmatch como opção de compilação: o JIT não aceita ANCHORED na hora de casar
        opts = self.ANCHORED | self.ENDANCHORED if op == "fullmatch" else 0
        code = L.pcre2_compile_8(b, len(b), opts, ctypes.byref(err), ctypes.byref(off), None)
        if not code:
            return None
        if self.jit and L.pcre2_jit_compile_8(code, 1) != 0:
            return None
        L.pcre2_pattern_info_8(code, self.INFO_CAPTURECOUNT, ctypes.byref(cnt))
        md = L.pcre2_match_data_create_from_pattern_8(code, None)
        out = self.run((code, md, cnt.value), s, "search")
        L.pcre2_match_data_free_8(md)
        L.pcre2_code_free_8(code)
        return out if "m" in out else None


MODES = {"sem_auto_possess": ("(*NO_AUTO_POSSESS)", False), "sem_otim_inicio": ("(*NO_START_OPT)", False),
         "jit": ("", True)}


# --------------------------------------------------------------------------- metamorfico
def metamorfico():
    """Atribui cada falha: X04 some no V8 corrigido; as do PCRE2, com uma otimização desligada."""
    pcre = {k: Pcre2Mode(*v) for k, v in MODES.items() if k != "jit"}
    count, detail = Counter(), []
    with Harness() as h:
        for r in jsonl(PROC, "rq2_mr_unique.jsonl"):
            p, v, s = r["pattern"], r["variant"], r["string"]
            (e,) = r["engines"]
            if e == "node":
                got = [h.run_many(x, [(s, "fullmatch")])[e]["items"][0].get("m") for x in (p, v)]
                origin = "X04" if got[0] == got[1] else "não explicada"
            else:
                fixed = [k for k, eng in pcre.items()
                         if eng.item(p, s, "fullmatch")["m"] == eng.item(v, s, "fullmatch")["m"]]
                if fixed == ["sem_auto_possess"]:  # ?+ ou {0,1}+ no grupo: X12; grupo atômico: X13
                    origin = "X13" if "(?>" in p and ")?+" not in p and "{0,1}+" not in p else "X12"
                elif fixed == ["sem_otim_inicio"]:
                    origin = "X14"
                else:
                    origin = "não explicada"
                detail.append({"regex": p, "variante": v, "string": s, "origem": origin})
            count[(e, origin)] += 1
    return {"falhas": {f"{e} {o}": n for (e, o), n in sorted(count.items())}, "pcre2": detail}


# --------------------------------------------------------------------------- rotulos
NEW_REGEX = r"""
import json, sys, regex
for line in sys.stdin:
    p, s, op = json.loads(line)
    try:
        rx = regex.compile(p)
        m = rx.fullmatch(s) if op == "fullmatch" else rx.search(s)
        o = {"m": False} if m is None else {"m": True, "span": list(m.span()), "groups": [
            None if m.span(g)[0] < 0 else list(m.span(g)) for g in range(1, rx.groups + 1)]}
    except regex.error:
        o = None
    print(json.dumps(o))
"""


def rotulos(folder):
    manual = {r["id"]: r for r in csv.DictReader(open(os.path.join(FIND, "triagem100.csv")))}
    sample = [(r["min_pattern"], r["min_string"], r["op"], manual[r["id"]]["assinatura_grossa"],
               manual[r["id"]]["causa"]) for r in jsonl(FIND, "amostra_triagem100.jsonl")]
    recs = [r for r in jsonl(RAW, "causes_labeled.jsonl") if r["kind"] != "compile"]
    reds = [(r["min_pattern"], r["min_string"], r["op"], r["coarse"], r["causa_regra"]) for r in recs]
    cases = sample + reds
    env = dict(os.environ, PYTHONPATH=folder)
    run = subprocess.run([sys.executable, "-c", NEW_REGEX], env=env, text=True, check=True, capture_output=True,
                         input="".join(json.dumps(c[:3]) + "\n" for c in cases))
    newer = [json.loads(line) for line in run.stdout.splitlines()]
    pcre = {k: Pcre2Mode(*v) for k, v in MODES.items()}
    changed = []
    with Harness() as h:
        for (p, s, op, cls, _), new in zip(cases, newer):
            res, ch = h.run_many(p, [(s, op)]), set()
            d = item_divergence(res, 0)
            if (coarse(d) if d else None) != cls:
                ch.add("v8_corrigido")
            if res["regex"]["compile"] == "ok" and res["regex"]["items"][0] != new:
                ch.add("regex_corrigido")
            if res["pcre2"]["compile"] == "ok" and "m" in res["pcre2"]["items"][0]:
                for k, eng in pcre.items():
                    o = eng.item(p, s, op)
                    if o is not None and o != res["pcre2"]["items"][0]:
                        ch.add(k)
                        # o JIT evita o X05; se ele também diverge do regex, o desvio é do próprio JIT
                        if k == "jit" and o != res["regex"]["items"][0]:
                            ch.add("jit_diverge")
            changed.append(ch)
    out = {}
    for name, part, chs in (("amostra_100", sample, changed[:len(sample)]), ("reducoes", reds, changed[len(sample):])):
        by = defaultdict(Counter)
        for c, ch in zip(part, chs):
            for k in ch:
                by[k][c[4]] += 1
        out[name] = {"n": len(part), "mudam": {k: dict(v) for k, v in sorted(by.items())}}
    # regras x reexecução, nos defeitos que têm versão corrigida ou opção que desliga a causa
    x05 = "possessivo ou atômico dentro de lookbehind (PCRE2 x regex)"
    expect = {"regex_corrigido": ("classe negada que cobre tudo",), "v8_corrigido": (),
              "sem_auto_possess": ("PCRE2: auto-possessificação",), "jit": (x05,)}
    tested = [(c, ch) for c, ch in zip(reds, changed[len(sample):]) if ch & set(expect)]
    wrong = [(c, ch) for c, ch in tested if not any(c[4].startswith(expect[k]) for k in ch if expect.get(k))]
    out["regras"] = {"mudam": len(tested), "causa_certa": len(tested) - len(wrong),
                     "erradas": [{"regex": c[0], "string": c[1], "op": c[2], "classe": c[3], "regra": c[4],
                                  "muda_com": sorted(ch)} for c, ch in wrong]}
    # contagem de causas com os rótulos corrigidos: o X04, que as regras não têm, e o X05 que elas perdem
    per, pool = defaultdict(set), defaultdict(set)
    for r, ch in zip(recs, changed[len(sample):]):
        cause = r["causa_regra"]
        if "v8_corrigido" in ch and "regex_corrigido" not in ch:
            cause = "X04"
        elif "jit" in ch and "jit_diverge" not in ch:
            cause = x05
        per[(r["config"], r["run"])].add(cause)
        pool[r["config"]].add(cause)
    out["causas_corrigidas"] = {
        "mediana": {c: st.median(len(v) for (x, _), v in per.items() if x == c) for c in "abc"},
        "total": {c: len(pool[c]) for c in "abc"}}
    return out


# --------------------------------------------------------------------------- referencia
# causa atribuída pelas regras -> motor que deve se desviar do modelo
BUG_ENGINE = {
    "regex: backref para grupo repetido (X01)": "regex",
    "re: {n}+ possessivo difere da forma atômica (X02)": "re",
    "classe negada que cobre tudo (regex)": "regex",
    "possessivo ou atômico dentro de lookbehind (PCRE2 x regex)": "pcre2",
    "PCRE2: auto-possessificação antes de grupo atômico com ramo vazio (X13)": "pcre2",
    "PCRE2: auto-possessificação antes de grupo opcional possessivo (bug conhecido)": "pcre2",
    "PCRE2: análise de início ignora o {0} (X09, X14)": "pcre2",
    "regex: {1}+ possessivo não é atômico": "regex",
    "regex: classe negada vira insensível a caixa ao lado de (?i:c) sem caixa": "regex",
}
DIRECTION = "direção do lookbehind nas capturas"
# bug escondido num rótulo de dialeto -> causa, pelo motor que se desvia e pela construção envolvida
HIDDEN = {"re": ("re: {n}+ possessivo difere da forma atômica (X02)", r"\{\d+\}\+"),
          "regex": ("regex: backref para grupo repetido (X01)", r"\\\d"),
          "pcre2": ("possessivo ou atômico dentro de lookbehind (PCRE2 x regex)", r"\(\?<[=!].*(\+\)|\(\?>)"),
          "node": ("X04", r"\(\?i:[^)]*\|\[")}
# casos mínimos da Tabela 4: motor considerado incorreto
MINIMAL = [("B1", r"(?i:x|[a])", "A", "fullmatch", "node"), ("B2", r"a*(?:b)?+a", "aa", "fullmatch", "pcre2"),
           ("B3", r"(?<!.?+)b", "b", "search", "pcre2"), ("B4", r"[^\s\S]", " ", "search", "regex"),
           ("B5", r"b*(?>|c)b", "b", "search", "pcre2"), ("B6", r"(?:a?a){3}+", "aaaa", "fullmatch", "re"),
           ("B7", r"(a+)*b\1", "aaba", "fullmatch", "regex"), ("B8", r"(?:a*){1}+a", "aa", "fullmatch", "regex"),
           ("B9", r"(?:(?i:_)|[^ab])", "A", "fullmatch", "regex"), ("B10", r"(a|^){0}b", "ab", "search", "pcre2"),
           ("B11", r"(?:z|(?=x)y){0}a", "a", "search", "pcre2")]


def deviating(p, s, op, outputs):
    """Motores cuja saída gravada difere do modelo; None se algum deles não tem modelo para a regex."""
    out = set()
    for eng, o in outputs.items():
        if isinstance(o, dict) and "m" in o:
            try:
                x = expected(eng, p, s, op)
            except Unsupported:
                return None
            if x != {k: o[k] for k in ("m", "span", "groups") if k in o}:
                out.add(eng)
    return out


def referencia():
    out = {}
    manual = {r["id"]: r for r in csv.DictReader(open(os.path.join(FIND, "triagem100.csv")))}
    c = Counter()
    for r in jsonl(FIND, "amostra_triagem100.jsonl"):
        dev = deviating(r["min_pattern"], r["min_string"], r["op"], r["outputs"])
        lab = manual[r["id"]]
        want = {lab["motor"]} if lab["rotulo"] == "suspeita" else set()
        c[(lab["rotulo"], "sem modelo" if dev is None else "de acordo" if dev == want else "em desacordo")] += 1
    out["amostra_100"] = {" / ".join(k): v for k, v in sorted(c.items())}

    recs = [r for r in jsonl(RAW, "causes_labeled.jsonl") if r["kind"] != "compile"]
    c, classes, wrong = Counter(), set(), []
    per, pool = defaultdict(set), defaultdict(set)
    for r in recs:
        p, cause = r["min_pattern"], r["causa_regra"]
        dev, new = deviating(p, r["min_string"], r["op"], r["outputs"]), cause
        if dev:
            classes.add(r["coarse"])
        if dev is None:
            c["sem modelo"] += 1
        elif cause in BUG_ENGINE and BUG_ENGINE[cause] in dev or cause not in BUG_ENGINE and not dev:
            c["de acordo"] += 1
        elif not dev:
            c["dialeto rotulado como bug"] += 1
            new = DIRECTION
            assert "(?<=" in p or "(?<!" in p, p
        elif cause in BUG_ENGINE:
            c["bug trocado"] += 1
            new = "regex: {1}+ possessivo não é atômico"
            assert dev == {"regex"} and "{1}+" in p, p
        else:
            c["bug rotulado como dialeto"] += 1
            new, construct = HIDDEN[min(dev)]
            assert len(dev) == 1 and re.search(construct, p), p
        if new != cause:
            wrong.append({"regex": p, "string": r["min_string"], "op": r["op"], "regra": cause, "corrigido": new})
        per[(r["config"], r["run"])].add(new)
        pool[r["config"]].add(new)
    out["reducoes"] = {"n": len(recs), "modeladas": len(recs) - c["sem modelo"], **c,
                       "classes_com_desvio": len(classes), "classes": len({r["coarse"] for r in recs})}
    med = {x: st.median(len(v) for (y, _), v in per.items() if y == x) for x in "abc"}
    out["causas_corrigidas"] = {"mediana": med, "razao_b_a": round(med["b"] / med["a"], 2),
                                "total": {x: len(pool[x]) for x in "abc"}}
    out["rotulos_corrigidos"] = wrong

    with Harness() as h:
        hits = []
        for b, p, s, op, eng in MINIMAL:
            o = {e: v["items"][0] for e, v in h.run_many(p, [(s, op)]).items() if v["compile"] == "ok"}
            dev = deviating(p, s, op, o)
            hits.append(dev == {eng} or (eng == "node" and not dev))     # o Node >= 26.14 já corrige o B1
    out["tabela_4"] = {"casos": len(MINIMAL), "de_acordo": sum(hits)}

    # fidelidade no corpus da análise de mutação, que não serviu para ajustar o casador
    with gzip.open(os.path.join(RAW, "m1", "corpus.json.gz"), "rt") as f:
        corpus = json.load(f)["corpus"]
    n, diffs = 0, []
    for k in corpus:
        items = [(s, "fullmatch") for s in k["s"]] + [(s, "search") for s in k["s"]]
        for eng, r in k["res"].items():
            if r["compile"] != "ok":
                continue
            try:
                m = (Pike if eng == "re2" else Matcher)(k["p"], eng)
                for (s, op), o in zip(items, r["items"]):
                    if "m" in o:
                        x = m.run(s, op)
                        n += 1
                        if x != {y: o[y] for y in ("m", "span", "groups") if y in o}:
                            diffs.append({"motor": eng, "regex": k["p"], "string": s, "op": op})
            except Unsupported:
                pass
    out["corpus"] = {"regexes": len(corpus), "resultados": n, "iguais": n - len(diffs),
                     "regexes_com_desvio": len({d["regex"] for d in diffs}), "desvios": diffs}
    return out


# --------------------------------------------------------------------------- dialeto
EXAMPLES = [
    ("fim do texto", r"$", "\n", "search"),
    ("backreference sem captura", r"(a)?\1b", "b", "fullmatch"),
    ("backreference a grupo aberto", r"(a\1)", "a", "fullmatch"),
    ("iteração vazia", r"(a?)*", "a", "fullmatch"),
    ("captura zerada por iteração", r"(?:(a)|b)*", "ab", "fullmatch"),
    ("limite omitido", r"a{,2}", "aa", "fullmatch"),
    ("lookbehind variável", r"(?<=a+)b", "ab", "search"),
    ("X01", r"(a+)*b\1", "aaba", "fullmatch"),
    ("X01: com + no lugar de *", r"(a+)+b\1", "aaba", "fullmatch"),
    ("X01: com {2} no lugar de *", r"(a+){2}b\1", "aaba", "fullmatch"),
    ("X02", r"(?:a?a){3}+", "aaaa", "fullmatch"),
    ("X02: forma atômica", r"(?>(?:a?a){3})", "aaaa", "fullmatch"),
    ("X10", r"(?:a*){1}+a", "aa", "fullmatch"),
    ("X10: forma atômica", r"(?>(?:a*){1})a", "aa", "fullmatch"),
]


def dialeto():
    def fmt(r):
        if r["compile"] != "ok":
            return "erro" if r["compile"] == "err" else "sem suporte"
        it = r["items"][0]
        if not it.get("m"):
            return "não casa"
        return f"({it['span'][0]},{it['span'][1]})" + "".join(
            " g=" + ("-" if g is None else f"({g[0]},{g[1]})") for g in it["groups"])

    def code(x):
        return "`" + x.replace("|", "\\|").replace("\n", "\\n") + "`"

    lines = ["# Exemplos de dialeto e formas equivalentes", "",
             "Gerado por `scripts/paper_checks.py`. `g=` é o span de cada grupo (`-` = não participou).", "",
             "| caso | regex | string | op | " + " | ".join(ENGINES) + " |", "|---|" + "---|" * (3 + len(ENGINES))]
    with Harness() as h:
        for name, p, s, op in EXAMPLES:
            res = h.run_many(p, [(s, op)])
            lines.append(f"| {name} | {code(p)} | {code(s)} | {op} | " + " | ".join(fmt(res[e]) for e in ENGINES) + " |")
    with open(os.path.join(FIND, "exemplos_dialeto.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    return {"casos": len(EXAMPLES), "arquivo": "findings/exemplos_dialeto.md"}


# --------------------------------------------------------------------------- cobertura
ARCS = r"""
import gzip, json, os, sys, warnings
warnings.simplefilter("ignore")
import coverage
log, out, targets = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
cov = coverage.Coverage(branch=True, include=targets, cover_pylib=True, data_file=None)
cov.start()
import re, regex
from re import _compiler
seen = set()
for line in gzip.open(log, "rt"):
    p = json.loads(line)["p"]
    if p in seen:
        continue
    seen.add(p)
    for f in (lambda: _compiler.compile(p, 0), lambda: regex.compile(p, cache_pattern=False)):
        try:
            f()
        except Exception:
            pass
cov.stop()
res = {os.path.basename(t): sorted([a, b] for a, bs in cov._analyze(t).executed_branch_arcs().items() for b in bs)
       for t in targets}
json.dump(res, open(out, "w"))
"""
# funções de _regex_core.py que tratam sintaxe ausente da nossa gramática
OUTSIDE = {
    "propriedades Unicode e classes POSIX": {"parse_property", "parse_property_name", "lookup_property",
                                             "make_property", "parse_posix_class", "float_to_rational",
                                             "numeric_to_rational"},
    "casamento aproximado (fuzzy)": {"parse_fuzzy", "parse_cost_constraint", "parse_constraint",
                                     "parse_fuzzy_compare", "parse_cost_equation", "parse_cost_term",
                                     "parse_cost_limit"},
    "condicionais": {"parse_conditional"},
    "chamadas recursivas de grupo": {"parse_call_group", "parse_rel_call_group", "parse_call_named_group",
                                     "_check_group_features"},
}


def _source_info(path):
    """Linha -> função que a contém, e linhas a partir das quais o bloco só pode terminar em raise."""
    tree, func, size, error = ast.parse(open(path, encoding="utf-8").read()), {}, {}, set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            for n in range(node.lineno, node.end_lineno + 1):
                if n not in func or node.end_lineno - node.lineno < size[n]:
                    func[n], size[n] = node.name, node.end_lineno - node.lineno
        for field in ("body", "orelse", "finalbody"):
            block = getattr(node, field, None)
            if not isinstance(block, list):
                continue
            tail = False
            for stmt in reversed(block):
                simple = isinstance(stmt, (ast.Assign, ast.AugAssign, ast.Expr))
                tail = isinstance(stmt, ast.Raise) or (simple and tail)
                if tail:
                    error.add(stmt.lineno)
    return func, error


def cobertura(folder, procs):
    files = defaultdict(lambda: defaultdict(list))
    for path in sorted(glob.glob(os.path.join(RAW, "coverage", "[abc]_r*.json"))):
        if path.endswith("_var.json"):
            continue
        d, config = json.load(open(path)), os.path.basename(path)[0]
        for point, cp in (("n_comum", next(c for c in d["checkpoints"] if c["n"] == d["n_common"])),
                          ("fim", d["checkpoints"][-1])):
            for name, v in cp["files"].items():
                files[(name, v["branches_total"], point)][config].append(v["branches"])
    from scipy.stats import mannwhitneyu
    table = []
    for (name, total, point), by in sorted(files.items()):
        pairs = [("a", "b"), ("a", "c"), ("b", "c")]
        ps = holm([1.0 if set(by[x]) == set(by[y]) and len(set(by[x])) == 1 else
                   mannwhitneyu(by[x], by[y], alternative="two-sided").pvalue for x, y in pairs])
        table.append({"arquivo": name, "ramos": total, "ponto": point,
                      **{f"pct_{c}": round(100 * st.median(by[c]) / total, 1) for c in "abc"},
                      "p_holm_ab": round(ps[0], 5), "A12_ab": a12(by["a"], by["b"])})

    import re

    import regex
    core = os.path.join(os.path.dirname(regex.__file__), "_regex_core.py")
    targets = [os.path.join(os.path.dirname(re.__file__), f) for f in ("_parser.py", "_compiler.py")] + [core]
    os.makedirs(folder, exist_ok=True)
    runs = [f"a_r{i}" for i in range(1, 11)] + ["b_r1", "b_r5", "c_r1", "c_r6"]

    def arcs(run):
        out = os.path.join(folder, run + ".json")
        if not os.path.exists(out):
            subprocess.run([sys.executable, "-c", ARCS, os.path.join(RAW, run + "_log.jsonl.gz"), out,
                            json.dumps(targets)], check=True)
        return {k: {tuple(x) for x in v} for k, v in json.load(open(out)).items()}

    with ThreadPoolExecutor(procs) as ex:
        A = dict(zip(runs, ex.map(arcs, runs)))
    gram = [A[r] for r in runs if r[0] != "a"]
    func, error = _source_info(core)
    rows = []
    for r in runs[:10]:
        only = A[r]["_regex_core.py"] - gram[0]["_regex_core.py"]
        fam = Counter(next((k for k, v in OUTSIDE.items() if func.get(a) in v), "outra") for a, b in only)
        rows.append({"run": r, "so_baseline": len(only), "levam_a_erro": sum(b in error for _, b in only),
                     "sintaxe_fora_da_gramatica": len(only) - fam["outra"],
                     "erro_ou_fora": sum(b in error or func.get(a) in set().union(*OUTSIDE.values()) for a, b in only)})
    keys = [k for k in rows[0] if k != "run"]
    return {"por_arquivo": table, "gramatica_mesmos_ramos": all(g == gram[0] for g in gram),
            "regex_core_so_baseline": {"mediana": {k: st.median(x[k] for x in rows) for k in keys}, "runs": rows}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("partes", nargs="*", help="padrão: todas")
    ap.add_argument("--regex-novo", help="pasta com regex >= 2026.12.6 (parte rotulos)")
    ap.add_argument("--arcos", default=os.path.join(RAW, "coverage", "arcos"))
    ap.add_argument("--procs", type=int, default=3)
    a = ap.parse_args()
    parts = {"causas": causas, "metamorfico": metamorfico, "referencia": referencia,
             "rotulos": lambda: rotulos(a.regex_novo),
             "dialeto": dialeto, "cobertura": lambda: cobertura(a.arcos, a.procs)}
    dest = os.path.join(PROC, "paper_checks.json")
    out = json.load(open(dest)) if os.path.exists(dest) else {}
    for name in a.partes or parts:
        out[name] = parts[name]()
        print("==", name, json.dumps(out[name], ensure_ascii=False)[:1500])
    with open(dest, "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
