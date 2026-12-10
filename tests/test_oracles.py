"""E6/E7: oráculo diferencial, assinatura, recursos e relações metamórficas."""
import random

from regexfuzz import grammar, oracles
from regexfuzz.engines import features, translate


def ok(m, span=None, groups=()):
    return {"m": m, "span": span, "groups": list(groups)} if m else {"m": False}


def res_of(**items):
    return {e: ({"compile": "ok", "items": [it]} if isinstance(it, dict) else
                {"compile": it, "items": []}) for e, it in items.items()}


def test_partition_minority_and_tie_break():
    assert oracles._partition({"re": 1, "regex": 1, "pcre2": 1, "re2": 2, "node": 2}) == ["re2", "node"]
    assert oracles._partition({"re": 1, "regex": 2}) == ["regex"]  # empate: vence o primeiro motor
    assert oracles._partition({"re": 2, "regex": 1, "node": 1}) == ["re"]


def test_levels_match_span_groups():
    a = ok(True, [0, 1], [[0, 1]])
    assert oracles.item_divergence(res_of(re=a, node=ok(False)), 0)["kind"] == "match"
    assert oracles.item_divergence(res_of(re=a, node=ok(True, [0, 2], [[0, 1]])), 0)["kind"] == "span"
    d = oracles.item_divergence(res_of(re=a, regex=a, node=ok(True, [0, 1], [None])), 0)
    assert d == {"kind": "groups", "minority": ["node"]}
    assert oracles.item_divergence(res_of(re=a, regex=a), 0) is None


def test_timeouts_unsupported_and_compile_are_separate():
    a = ok(True, [0, 1])
    r = res_of(re=a, regex={"timeout": True}, re2="unsupported", node="err")
    assert oracles.item_divergence(r, 0) is None  # timeout e erro não entram (A6)
    c = oracles.compile_divergence(r)
    assert c == {"kind": "compile", "minority": ["node"]}  # re2 sem suporte fica de fora (A3)
    divs = oracles.differential(r, 1)
    assert [i for i, _ in divs] == [None]


def test_signature_is_fixed_format():
    d = {"kind": "groups", "minority": ["node"]}
    assert oracles.signature(d, {"star", "capture_group"}) == "groups|node|capture_group,star"
    assert oracles.coarse(d) == "groups|node"


def test_features_lexical():
    f = features(r"(?P<n>a)(?P=n)[^a-c\d]x{1,3}?b*+|(?<=a)(?i:b)\b(?:c)(d)\1.$^")
    for x in ["named_group", "named_backref", "neg_class", "class_range", "class_shorthand",
              "counted", "lazy", "possessive", "alternation", "lookbehind", "inline_flag_i",
              "word_boundary", "noncap_group", "capture_group", "backref", "dot",
              "anchor_end", "anchor_start", "star", "literal"]:
        assert x in f, x
    assert "empty_alt" in features("a|") and "empty_alt" in features("(|a)")
    assert "class_range" not in features("[^-a]")


def test_translation():
    assert translate("(?P<g1>a)(?P=g1)", "node") == r"(?<g1>a)\k<g1>"
    assert translate("a(?=b)", "re2") is None
    assert translate("a++", "node") is None


def test_relation_transforms():
    lit = lambda c: ("lit", c)
    alt = ("alt", [lit("a"), lit("b")])
    assert grammar.render(oracles.transform(alt, "alt_swap")) == "b|a"
    star = ("rep", lit("a"), 0, None, "greedy", "*")
    assert grammar.render(oracles.transform(star, "star_star")) == "(?:a*)*"
    opt = ("rep", lit("a"), 0, 1, "lazy", "?")
    assert grammar.render(oracles.transform(opt, "opt_alt")) == "(?:|a)"
    rep = ("rep", ("class", False, [("ch", "a")]), 3, 3, "greedy", "{m}")
    assert grammar.render(oracles.transform(rep, "rep_unroll")) == "(?:[a])(?:[a])(?:[a])"
    cls = ("class", False, [("ch", "a"), ("ch", "b")])
    assert grammar.render(oracles.transform(cls, "class_alt")) == "(?:a|b)"


def test_relation_restrictions():
    lit = lambda c: ("lit", c)
    cap = ("group", "cap", lit("a"), None, 1)
    # r{n} com grupo de captura não se aplica (mudaria a numeração)
    assert oracles.sites(("rep", cap, 2, 2, "greedy", "{m}"), "rep_unroll") == []
    # classe com intervalo, negação ou escape não se aplica
    assert oracles.sites(("class", False, [("range", "a", "c")]), "class_alt") == []
    assert oracles.sites(("class", True, [("ch", "a")]), "class_alt") == []
    # dentro de grupo atômico ou possessivo não se aplica
    atomic = ("group", "atomic", ("alt", [lit("a"), lit("b")]), None, None)
    assert oracles.sites(atomic, "alt_swap") == []
    # com backreference, só a relação de classe vale
    ast = ("cat", [cap, ("alt", [lit("a"), lit("b")]), ("backref", 1, None)])
    assert oracles.sites(ast, "alt_swap") == []


def test_apply_relation_on_generated_asts():
    rng = random.Random(0)
    applied = 0
    for _ in range(300):
        ast, p = grammar.generate(rng)
        for rel in oracles.RELATIONS:
            v = oracles.apply_relation(ast, rel, rng)
            if v is not None:
                applied += 1
                assert grammar.render(v) != p or rel == "alt_swap"
    assert applied > 100


def test_metamorphic_compare():
    o = {"re": {"compile": "ok", "items": [ok(True, [0, 1]), ok(False)]},
         "re2": {"compile": "unsupported", "items": []}}
    v = {"re": {"compile": "ok", "items": [ok(True, [0, 1]), ok(True, [0, 1])]},
         "re2": {"compile": "unsupported", "items": []}}
    assert oracles.metamorphic(o, v, 2) == [("re", 1)]
