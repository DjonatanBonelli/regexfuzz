"""M1: geração de mutantes, carga como motor e regra de morte com subtração do original."""
import ast
import os

import pytest

from regexfuzz import mutation as M
from regexfuzz.harness import Harness
from regexfuzz.mutoracle import crash_kill, diff_kill, mr_kill, same_output

SRC = """
def f(x, y):
    if x < y and y > 0:
        return x + 1
    while x:
        break
    return y
"""


def test_sites_cover_all_operators():
    ops = {s["op"] for s in M.enumerate_sites(SRC)}
    assert ops == set(M.OPERATORS)


@pytest.mark.parametrize("op,expect", [
    ("ROR", "x <= y"), ("AOR", "x - 1"), ("CRP", "y > 1"), ("NEG", "if not (x < y and y > 0)"),
    ("LCR", "x < y or y > 0"),
])
def test_apply_site_changes_only_target(op, expect):
    site = next(s for s in M.enumerate_sites(SRC) if s["op"] == op)
    out, before, after = M.apply_site(SRC, site)
    assert expect in out
    assert before != after
    ast.parse(out)  # continua sendo Python válido


def test_sdl_replaces_by_pass():
    site = next(s for s in M.enumerate_sites(SRC) if s["op"] == "SDL" and "Return" in s["desc"])
    out, _, after = M.apply_site(SRC, site)
    assert after == "pass" and out.count("return") == 1


def test_identity_is_semantically_equal():
    out, _, _ = M.apply_site(SRC, None)
    assert ast.dump(ast.parse(out)) == ast.dump(ast.parse(SRC))


def test_stratified_sample_proportional_and_deterministic():
    sites = {"a.py": [{"k": i, "op": "ROR", "sub": 0} for i in range(80)]
             + [{"k": 100 + i, "op": "SDL", "sub": 0} for i in range(20)],
             "b.py": [{"k": i, "op": "CRP", "sub": 1} for i in range(100)]}
    s1 = M.stratified_sample(sites, 20, seed=1)
    s2 = M.stratified_sample(sites, 20, seed=1)
    assert s1 == s2 and len(s1) == 20
    count = {}
    for fn, s in s1:
        count[(fn, s["op"])] = count.get((fn, s["op"]), 0) + 1
    assert count == {("a.py", "ROR"): 8, ("a.py", "SDL"): 2, ("b.py", "CRP"): 10}


@pytest.fixture(scope="module")
def mutroot(tmp_path_factory):
    root = str(tmp_path_factory.mktemp("mut"))
    M.materialize("re", "re_mut_ident", root)
    M.materialize("regex", "regex_mut_ident", root)
    # mutante real do re: o parser deixa de reconhecer `|` (nega a condição do laço da alternação)
    src = open(os.path.join(M.engine_files("re")[0], "_parser.py")).read()
    site = next(s for s in M.enumerate_sites(src) if s["op"] == "NEG" and s["line"] and
                'sourcematch("|")' in src.splitlines()[s["line"] - 1])
    M.materialize("re", "re_mut_alt", root, "_parser.py", site)
    os.environ["REGEXFUZZ_MUT_PATH"] = root
    return root


CASES = [("a(b)?c", [["ac", "fullmatch"], ["xabc", "search"]]),
         ("(a+)*b\\1", [["aaba", "fullmatch"]]),
         ("[^\\s\\S]", [[" ", "search"]]),
         ("(?P<n>a|b)(?P=n)", [["bb", "fullmatch"]]),
         ("(?<=a)b", [["ab", "search"]])]


def test_identity_mutant_loads_and_matches_original(mutroot):
    with Harness(engines=["re", "regex", "re_mut_ident", "regex_mut_ident"]) as h:
        for p, items in CASES:
            r = h.run_many(p, items)
            assert r["re_mut_ident"] == r["re"], p
            assert r["regex_mut_ident"] == r["regex"], p


def test_real_mutant_is_killed_with_subtraction(mutroot):
    with Harness() as h, Harness(engines=["re_mut_alt"]) as hm:
        items = [["a", "fullmatch"], ["b", "fullmatch"]]
        res = h.run_many("a|b", items)
        mres = hm.run_many("a|b", items)["re_mut_alt"]
        assert not same_output(res["re"], mres)
        assert diff_kill(res, "re", mres, len(items))  # mutante cria divergência nova
        # a mesma saída do original nunca mata, mesmo onde o re já diverge por dialeto
        dial = h.run_many("(a)|\\1b", [["b", "fullmatch"]])
        assert not diff_kill(dial, "re", dial["re"], 1)


def test_diff_kill_subtracts_existing_divergence():
    ok = lambda m: {"m": m, "span": [0, 1] if m else None, "groups": []}  # noqa: E731
    base = {e: {"compile": "ok", "items": [ok(True)]} for e in ("re", "regex", "pcre2", "re2", "node")}
    base["node"] = {"compile": "ok", "items": [ok(False)]}  # divergência de dialeto já existente
    assert not diff_kill(base, "re", base["re"], 1)
    assert diff_kill(base, "re", {"compile": "ok", "items": [ok(False)]}, 1)  # re passa a divergir
    assert not diff_kill(base, "node", {"compile": "ok", "items": [ok(False)]}, 1)


def test_mr_kill_subtracts_original_failure():
    t = {"compile": "ok", "items": [{"m": True}]}
    f = {"compile": "ok", "items": [{"m": False}]}
    assert not mr_kill(t, f, t, f, 1)  # mesma falha no original: não mata
    assert mr_kill(t, t, t, f, 1)  # falha só no mutante: mata
    assert mr_kill(t, t, t, {"compile": "err", "items": []}, 1)  # compila a regex e não a variante


def test_crash_kill_only_new_problems():
    o = {"compile": "ok", "items": [{"m": True}, {"timeout": True}]}
    assert not crash_kill(o, o)
    assert crash_kill(o, {"compile": "ok", "items": [{"rterr": "x"}, {"timeout": True}]})
    assert crash_kill(o, {"compile": "err", "error": "boom", "internal": True, "etype": "IndexError", "items": []})
    assert not crash_kill(o, {"compile": "err", "error": "bad", "internal": False, "etype": "error", "items": []})
