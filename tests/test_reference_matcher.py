"""Casador de referência: dialetos da Tabela 1 e casos mínimos da Tabela 4 do artigo."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from reference_matcher import Unsupported, expected  # noqa: E402

ENGINES = ("re", "regex", "pcre2", "re2", "node")


def group1(engine, p, s, op="fullmatch"):
    r = expected(engine, p, s, op)
    return tuple(r["groups"][0]) if r["groups"][0] else None


def test_end_anchor():
    assert [expected(e, "$", "\n", "search")["span"][0] for e in ENGINES] == [0, 0, 0, 1, 1]


def test_backreference_to_unset_or_open_group():
    for p, s in ((r"(a)?\1b", "b"), (r"(a\1)", "a")):
        assert not expected("pcre2", p, s, "fullmatch")["m"]
        assert expected("node", p, s, "fullmatch")["m"]


def test_empty_iteration():
    assert [group1(e, "(a?)*", "a") for e in ENGINES] == [(1, 1)] * 3 + [(0, 1)] * 2
    assert [group1(e, "(|b){2,5}", "b") for e in ENGINES] == [(1, 1)] * 2 + [(0, 1)] * 3
    assert [group1(e, "(.*?)+?", "Aa") for e in ENGINES] == [(1, 2)] * 3 + [(0, 2), (1, 2)]


def test_capture_reset():
    assert [group1(e, "(?:(a)|b)*", "ab") for e in ENGINES] == [(0, 1)] * 4 + [None]


def test_omitted_lower_bound():
    assert [expected(e, "a{,2}", "aa", "fullmatch")["m"] for e in ENGINES] == [True] * 3 + [False] * 2


def test_lookbehind_direction():
    p = r"(?<=(a?)(a?))b"           # para a frente o primeiro grupo fica com o "a"; para trás, o segundo
    assert expected("pcre2", p, "ab", "search")["groups"] == [[0, 1], [1, 1]]
    assert expected("node", p, "ab", "search")["groups"] == [[0, 0], [0, 1]]


@pytest.mark.parametrize("engine,p,s,op,matches", [
    ("node", r"(?i:x|[a])", "A", "fullmatch", True), ("pcre2", r"a*(?:b)?+a", "aa", "fullmatch", True),
    ("pcre2", r"(?<!.?+)b", "b", "search", False), ("regex", r"[^\s\S]", " ", "search", False),
    ("pcre2", r"b*(?>|c)b", "b", "search", True), ("re", r"(?:a?a){3}+", "aaaa", "fullmatch", True),
    ("regex", r"(a+)*b\1", "aaba", "fullmatch", True), ("regex", r"(?:a*){1}+a", "aa", "fullmatch", False),
    ("regex", r"(?:(?i:_)|[^ab])", "A", "fullmatch", True), ("pcre2", r"(a|^){0}b", "ab", "search", True),
    ("pcre2", r"(?:z|(?=x)y){0}a", "a", "search", True)])
def test_expected_result_of_the_eleven_bugs(engine, p, s, op, matches):
    assert expected(engine, p, s, op)["m"] is matches


def test_unsupported_syntax():
    with pytest.raises(Unsupported):
        expected("pcre2", r"\p{Lu}", "A", "search")
