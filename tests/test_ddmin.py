"""E8: ddmin e redutor."""
from regexfuzz.ddmin import Reducer, ddmin


def test_ddmin_classic():
    calls = []

    def test(c):
        calls.append(c)
        return 3 in c and 7 in c

    assert ddmin(list(range(10)), test) == [3, 7]


def test_ddmin_string_and_empty():
    t = lambda c: "<" in c and ">" in c
    assert "".join(ddmin(list("aa<bbb>cc"), t)) == "<>"
    assert ddmin(list("abc"), lambda c: True) == []


def test_ddmin_is_one_minimal():
    t = lambda c: "".join(c).count("a") >= 2
    r = ddmin(list("xaxyaxa"), t)
    assert r == ["a", "a"]


def test_reducer_preserves_divergence(h):
    red = Reducer(h)
    p, s, op = "xx$yy|$", "zz\n", "search"
    target = red.outcome(p, s, op)[0]
    assert target == "span|re2+node"
    p2, s2, n, res = red.reduce(p, s, op, target)
    assert (p2, s2) == ("$", "\n")
    assert n > 0 and red.outcome(p2, s2, op)[0] == target
