"""E2/E3: API comum, normalização e isolamento com timeout."""
import time

import pytest

from regexfuzz import ENGINES

# (regex, string, op, span esperado, grupos esperados) no subconjunto comum
COMMON = [
    ("abc", "xabcx", "search", (1, 4), ()),
    ("a|ab", "ab", "search", (0, 1), ()),  # leftmost-first, não POSIX
    ("(a)(b)?", "a", "fullmatch", (0, 1), ((0, 1), None)),  # grupo não participante -> None
    ("[a-c]+", "zzbca", "search", (2, 5), ()),
    ("a*?b", "aab", "fullmatch", (0, 3), ()),
    (r"\bab\b", "x ab", "search", (2, 4), ()),
    ("(?:ab){2}", "abab", "fullmatch", (0, 4), ()),
    ("^$", "", "search", (0, 0), ()),
]


@pytest.mark.parametrize("p,s,op,span,groups", COMMON)
def test_common_subset_agrees(h, p, s, op, span, groups):
    for e in ENGINES:
        r = h.run(e, p, s, op)
        assert r == {"ok": True, "span": span, "groups": groups, "error": None}, e


def test_fullmatch_does_not_accept_trailing_newline(h):
    # A4: fullmatch não pode virar "casa antes do \n final" em nenhum motor
    for e in ENGINES:
        assert h.run(e, "a", "a\n", "fullmatch")["span"] is None, e
        assert h.run(e, "a$", "a\n", "fullmatch")["span"] is None, e


def test_documented_divergence_dollar_before_newline(h):
    # Divergência documentada 1: $ casa antes do \n final em Python e PCRE2, não em RE2 e JS
    spans = {e: h.run(e, "$", "a\n", "search")["span"] for e in ENGINES}
    assert spans == {"re": (1, 1), "regex": (1, 1), "pcre2": (1, 1), "re2": (2, 2), "node": (2, 2)}


def test_documented_divergence_js_resets_captures(h):
    # Divergência documentada 2: em JS cada iteração de um quantificador zera as capturas
    groups = {e: h.run(e, "(?:(a)|b)+", "ab", "fullmatch")["groups"] for e in ENGINES}
    assert groups["node"] == (None,)
    assert all(groups[e] == ((0, 1),) for e in ENGINES if e != "node")


def test_unsupported_and_compile_error(h):
    assert h.run("re2", "a(?=b)", "ab", "search")["error"] == "unsupported"
    assert h.run("node", "(?>a)", "a", "search")["error"] == "unsupported"
    assert h.run("re", "(", "", "search")["ok"] is False
    # tradução de grupo nomeado para JS
    assert h.run("node", "(?P<x>a)(?P=x)", "aa", "fullmatch")["groups"] == ((0, 1),)


def test_timeout_kills_and_recovers(h):
    # E3: backtracking explosivo no re vira timeout sem travar o harness
    t = time.monotonic()
    r = h.run("re", "(a+)+$", "a" * 30 + "b", "search")
    assert r["error"] == "timeout"
    assert time.monotonic() - t < 3
    assert h.run("re", "a", "a", "search")["span"] == (0, 1)


def test_timeout_mid_batch_keeps_other_items(h):
    res = h.run_many("(a+)+$", [("a", "search"), ("a" * 30 + "b", "search"), ("aa", "search")])
    items = res["re"]["items"]
    assert items[0]["span"] == [0, 1]
    assert items[1] == {"timeout": True}
    assert items[2]["span"] == [0, 2]
    assert res["re2"]["items"][1]["m"] is False  # o RE2 é linear e responde
