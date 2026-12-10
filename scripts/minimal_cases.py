"""Roda os casos mínimos de findings/suspeitas.csv e as contraprovas nos 5 motores
e grava findings/casos_minimos.md."""
import csv
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from regexfuzz import ENGINES  # noqa: E402
from regexfuzz.harness import Harness  # noqa: E402

EXTRA = [  # contraprovas citadas na triagem
    ("X02b", r"(?>(?:a?a){3})", "aaaa", "fullmatch", "forma atômica equivalente pela doc do re"),
    ("X04b", r"(?i:[a]|x)", "A", "fullmatch", "mesma regex com as alternativas trocadas"),
    ("X01b", r"(a+)*b\1", "aaba", "search", "mesmo caso em search"),
    ("X09b", r"(?:^){0}b", "ab", "search", "grupo sem captura: casa"),
    ("X10b", r"(?>(?:a*){1})a", "aa", "fullmatch", "forma atômica: ninguém casa"),
    ("X11b", r"(?:(?i:e)|[^ab])", "A", "fullmatch", "com letra no (?i:), caso corrigido em #642"),
    ("X12b", r"a*(?:b)?a", "aa", "fullmatch", "sem o possessivo: casa"),
    ("X13b", r"b*(?>c|)b", "b", "search", "ramo vazio em segundo lugar: casa"),
    ("X14b", r"(?:(?=x)y|z){0}a", "a", "search", "lookahead na primeira alternativa: casa"),
]


def fmt(r):
    if r["error"]:
        return r["error"] if r["error"] in ("unsupported", "timeout") else "erro de compilação"
    if r["span"] is None:
        return "sem match"
    g = "" if not r["groups"] else " g=" + ",".join("-" if x is None else f"({x[0]},{x[1]})" for x in r["groups"])
    return f"({r['span'][0]},{r['span'][1]}){g}"


def main():
    rows = list(csv.DictReader(open(os.path.join(ROOT, "findings", "suspeitas.csv"))))
    cases = [(r["id"], r["regex"], r["string"].replace("\\n", "\n"), r["op"], f"{r['rotulo']}: {r['causa']}")
             for r in rows]
    cases += EXTRA
    lines = ["# Casos mínimos (saída de cada motor)", "",
             "Gerado por `scripts/minimal_cases.py`. `g=` lista os spans dos grupos (`-` = não participou).", "",
             "| id | regex | string | op | " + " | ".join(ENGINES) + " | nota |",
             "|---|---|---|---|" + "---|" * len(ENGINES) + "---|"]
    with Harness() as h:
        for cid, p, s, op, note in sorted(cases):
            outs = [fmt(h.run(e, p, s, op)) for e in ENGINES]
            esc = lambda x: "`" + x.replace("|", "\\|").replace("\n", "\\n") + "`"
            lines.append(f"| {cid} | {esc(p)} | {esc(s)} | {op} | " + " | ".join(outs) + f" | {note} |")
    with open(os.path.join(ROOT, "findings", "casos_minimos.md"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
