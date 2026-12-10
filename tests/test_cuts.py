"""M3: corte de um run por número de regex."""
from regexfuzz.cuts import cut_by_regex, cut_by_time

SIGS = [
    {"i": 0, "t": 0.1, "kind": "compile", "coarse": "compile|re"},
    {"i": 0, "t": 0.1, "kind": "match", "coarse": "match|node"},
    {"i": 5, "t": 1.0, "kind": "match", "coarse": "match|node"},
    {"i": 9, "t": 2.0, "kind": "span", "coarse": "span|re2"},
    {"i": 10, "t": 2.5, "kind": "compile", "coarse": "compile|pcre2"},
]


def test_cut_by_regex_is_exclusive():
    assert cut_by_regex(SIGS, 0) == {"unique_div": 0, "unique_div_with_compile": 0,
                                     "classes": 0, "classes_with_compile": 0}
    assert cut_by_regex(SIGS, 1) == {"unique_div": 1, "unique_div_with_compile": 2,
                                     "classes": 1, "classes_with_compile": 2}
    assert cut_by_regex(SIGS, 10) == {"unique_div": 3, "unique_div_with_compile": 4,
                                      "classes": 2, "classes_with_compile": 3}
    assert cut_by_regex(SIGS, 10 ** 9)["unique_div_with_compile"] == 5


def test_cut_by_time():
    assert cut_by_time(SIGS, 1.0)["unique_div"] == 2
    assert cut_by_time(SIGS, 100)["classes_with_compile"] == 4


def test_cut_matches_campaign_records():
    """Com um run real curto, cortar no total reproduz as contagens gravadas pela campanha."""
    import json
    import os
    import tempfile

    from regexfuzz.campaign import Run
    with tempfile.TemporaryDirectory() as d:
        prefix = os.path.join(d, "b_r1")
        Run("b", 7, 3, prefix).run()
        s = json.load(open(prefix + ".json"))
        sigs = [json.loads(line) for line in open(prefix + "_divs.jsonl")]
        full = cut_by_regex(sigs, s["n_regex"])
        assert full["unique_div"] == s["unique_div"]
        assert full["unique_div_with_compile"] == s["unique_div_with_compile"]
        assert full["classes"] == s["unique_coarse"]
        import gzip
        log = [json.loads(line) for line in gzip.open(prefix + "_log.jsonl.gz", "rt")]
        assert len(log) == s["n_regex"]
        # cada assinatura nova aparece no log na linha da regex que a gerou
        new = {o: r["i"] for r in log for o in r.get("new", [])}
        assert all(new[x["ord"]] == x["i"] for x in sigs)
