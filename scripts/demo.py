"""Demonstração ao vivo para a apresentação (reserva, ~40 s no total).

Parte 1: roda nos 5 motores o caso do `$` e os casos mínimos do slide 10.
Parte 2: roda o fuzzer (gramática + diferencial) por alguns segundos e mostra
         quantas divergências achou e algumas delas.
Parte 3: pega uma divergência achada agora e reduz com ddmin, mostrando antes e depois.

Uso:  .venv/bin/python scripts/demo.py            # tudo
      .venv/bin/python scripts/demo.py --casos    # só a parte 1
      .venv/bin/python scripts/demo.py --segundos 20
Nada em results/ é alterado: a saída do fuzzer vai para uma pasta temporária.
"""
import argparse
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from regexfuzz import ENGINES  # noqa: E402
from regexfuzz.campaign import Run  # noqa: E402
from regexfuzz.ddmin import Reducer  # noqa: E402
from regexfuzz.harness import Harness  # noqa: E402

CASOS = [
    ("$", "\n", "search", "dialeto documentado ($ antes do \\n final)"),
    ("(?i:x|[a])", "A", "fullmatch", "bug conhecido do V8 (node#66277): não casava no Node 26.13.1 da campanha; corrigido no 26.14"),
    ("(?i:[a]|x)", "A", "fullmatch", "  contraprova: alternativas trocadas, V8 casa"),
    ("a*(?:b)?+a", "aa", "fullmatch", "bug conhecido do PCRE2 (#1100)"),
    ("(a|^){0}b", "ab", "search", "suspeita PCRE2, sem relato (X09)"),
    ("(?:^){0}b", "ab", "search", "  contraprova: sem captura, PCRE2 casa"),
    ("(?:a*){1}+a", "aa", "fullmatch", "suspeita regex, sem relato (X10)"),
    ("(?:(?i:_)|[^ab])", "A", "fullmatch", "suspeita regex, variante de #642 (X11)"),
]


def fmt(r):
    if r["error"]:
        return {"unsupported": "n/s", "timeout": "timeout"}.get(r["error"], "erro")
    if r["span"] is None:
        return "não"
    return f"({r['span'][0]},{r['span'][1]})"


def fmt_item(o):
    if not isinstance(o, dict):
        return {"unsupported": "n/s", "err": "erro"}.get(o, str(o))
    if not o.get("m"):
        return "não"
    g = o.get("groups") or []
    gs = "" if not g else " g=" + ",".join("-" if x is None else f"{x[0]}-{x[1]}" for x in g)
    return f"({o['span'][0]},{o['span'][1]}){gs}"


def esc(s):
    return s.replace("\n", "\\n")


def parte1(h):
    print("\n=== Parte 1: casos mínimos nos 5 motores (span do match, 'não' = sem match) ===\n")
    print(f"{'regex':20} {'string':6} {'op':9} " + " ".join(f"{e:7}" for e in ENGINES) + "  nota")
    for p, s, op, nota in CASOS:
        outs = [fmt(h.run(e, p, s, op)) for e in ENGINES]
        print(f"{esc(p):20} {esc(s):6} {op:9} " + " ".join(f"{o:7}" for o in outs) + "  " + nota)


def parte2_3(segundos):
    print(f"\n=== Parte 2: fuzzer (gramática + diferencial) por {segundos:g} s ===\n")
    tmp = tempfile.mkdtemp(prefix="regexfuzz-demo-")
    run = Run("b", 12345, segundos, os.path.join(tmp, "demo"), log=False)
    run.run()
    s = run.s
    print(f"regex geradas: {s['n_regex']}   execuções: {s['n_exec']}   "
          f"assinaturas únicas (sem compilação): {s['unique_div']}   "
          f"(com compilação): {s['unique_div_with_compile']}")
    divs = [v for v in run.sigs.values() if v["kind"] != "compile"]
    print("\nalgumas divergências (regex, string, op -> saída de cada motor):")
    for d in divs[:4]:
        print(f"  regex {esc(d['pattern'])!r}  string {esc(d['string'] or '')!r}  {d['op']}")
        print("     " + "  ".join(f"{e}={fmt_item(d['outputs'][e])}" for e in ENGINES))
    if not divs:
        return
    print("\n=== Parte 3: ddmin na maior das divergências acima ===\n")
    d = max(divs[:20], key=lambda x: len(x["pattern"]))
    with Harness() as h:
        red = Reducer(h)
        target = red.outcome(d["pattern"], d["string"], d["op"])[0]
        p2, s2, n, res = red.reduce(d["pattern"], d["string"], d["op"], target)
    print(f"tipo da divergência: {target}")
    print(f"antes:  regex {esc(d['pattern'])!r} ({len(d['pattern'])} car.), string {esc(d['string'])!r}")
    print(f"depois: regex {esc(p2)!r} ({len(p2)} car.), string {esc(s2)!r}   [{n} execuções]")
    print("saída de cada motor no caso mínimo: " + "  ".join(
        f"{e}={fmt_item(r['items'][0] if r['compile'] == 'ok' and r['items'] else r['compile'])}"
        for e, r in res.items()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--casos", action="store_true", help="só a parte 1")
    ap.add_argument("--segundos", type=float, default=15)
    a = ap.parse_args()
    with Harness() as h:
        parte1(h)
    if not a.casos:
        parte2_3(a.segundos)


if __name__ == "__main__":
    main()
