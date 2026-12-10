"""M6: taxonomia de todas as classes (tipo|motores) da campanha.

Junta as reduções classificadas (results/raw/causes_labeled.jsonl, de causes.py e
classify_causes.py) e o tamanho de cada classe no universo de assinaturas únicas.
Cada causa recebe o rótulo decidido na triagem (findings/triagem.md, seção Taxonomia).

Saídas: findings/taxonomia_classes.csv (classe x causa) e findings/taxonomia_causas.csv.
"""
import csv
import glob
import json
import os
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "results", "raw")
FIND = os.path.join(ROOT, "findings")

# rótulo e referência (id em findings/suspeitas.csv ou documentação) de cada causa
LABEL = {
    "backref para grupo aberto ou não participante": ("dialeto", "ECMA-262 22.2.2.7.2; pcre2pattern Backreferences"),
    "iteração vazia de quantificador": ("dialeto", "ECMA-262 22.2.2.3.1; pcre2pattern (a?)*"),
    "JS zera as capturas a cada iteração": ("dialeto", "ECMA-262 22.2.2.3.1"),
    "$ antes do \\n final": ("dialeto", "__doc__ do re; pcre2pattern; RE2 syntax.txt (X06)"),
    "sintaxe {,n} ou {,}": ("dialeto", "pcre2pattern Repetition; ECMA-262 Anexo B"),
    "espaços dentro de {m,n} (PCRE2)": ("dialeto", "pcre2pattern (espaços em chaves)"),
    "escapes \\A, \\a, \\c e [] no JS": ("dialeto", "ECMA-262 Anexo B (identity escape) e ClassContents vazio"),
    "direção do lookbehind nas capturas": ("dialeto", "ECMA-262 (lookbehind casa para trás); pcre2pattern Lookbehind"),
    "iteração vazia em repetição contada ou preguiçosa": ("indeterminado", "comportamento do re/regex não documentado; ver PCRE2 #1108"),
    "escape \\p/\\P (baseline)": ("indeterminado", "X08"),
    "possessivo ou atômico dentro de lookbehind (PCRE2 x regex)": ("suspeita", "X05, provável PCRE2 #1105 (conhecido)"),
    "classe negada que cobre tudo (regex)": ("suspeita", "X03"),
    "re: {n}+ possessivo difere da forma atômica (X02)": ("suspeita", "X02"),
    "regex: backref para grupo repetido (X01)": ("suspeita", "X01"),
    "regex: {1}+ possessivo não é atômico": ("suspeita", "X10"),
    "regex: classe negada vira insensível a caixa ao lado de (?i:c) sem caixa": ("suspeita", "X11"),
    "PCRE2: análise de início ignora o {0} (X09, X14)": ("suspeita", "X09 e X14"),
    "PCRE2: auto-possessificação antes de grupo opcional possessivo (bug conhecido)": ("suspeita", "X12, PCRE2 #1100 (conhecido)"),
    "PCRE2: auto-possessificação antes de grupo atômico com ramo vazio (X13)": ("suspeita", "X13"),
    "compilação: outra": ("indeterminado", ""),
}
COMPILE_DOC = "documentação de sintaxe de cada motor"


def label(cause):
    if cause in LABEL:
        return LABEL[cause]
    if cause.startswith("compilação"):
        return ("dialeto", COMPILE_DOC)
    return ("indeterminado", "")


def main():
    sizes = Counter()
    seen = set()
    for path in sorted(glob.glob(os.path.join(RAW, "[abc]_r*_divs.jsonl"))):
        for line in open(path):
            d = json.loads(line)
            if d["sig"] not in seen:
                seen.add(d["sig"])
                sizes[d["coarse"]] += 1
    del seen
    recs = [json.loads(line) for line in open(os.path.join(RAW, "causes_labeled.jsonl"))]
    by = defaultdict(list)
    for r in recs:
        by[(r["coarse"], r["causa_regra"])].append(r)
    rows = []
    for (cls, cause), rs in sorted(by.items(), key=lambda x: (-sizes[x[0][0]], -len(x[1]))):
        rot, ref = label(cause)
        ex = sorted(rs, key=lambda r: (len(r["min_pattern"]), r["min_pattern"]))[0]
        rows.append({"classe": cls, "assinaturas_na_classe": sizes[cls], "causa": cause, "rotulo": rot,
                     "reducoes": len(rs), "configs": "".join(sorted({r["config"] for r in rs})),
                     "exemplo_regex": ex["min_pattern"], "exemplo_string": ex["min_string"] or "",
                     "op": ex["op"] or "compile", "referencia": ref})
    with open(os.path.join(FIND, "taxonomia_classes.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    causes = defaultdict(lambda: {"classes": set(), "reducoes": 0, "configs": set()})
    for r in recs:
        c = causes[r["causa_regra"]]
        c["classes"].add(r["coarse"])
        c["reducoes"] += 1
        c["configs"].add(r["config"])
    with open(os.path.join(FIND, "taxonomia_causas.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["causa", "rotulo", "referencia", "classes", "reducoes", "configs"])
        for cause, c in sorted(causes.items(), key=lambda x: -x[1]["reducoes"]):
            rot, ref = label(cause)
            w.writerow([cause, rot, ref, len(c["classes"]), c["reducoes"], "".join(sorted(c["configs"]))])
    print(len(sizes), "classes;", len(rows), "linhas classe x causa;", len(causes), "causas")
    missing = [c for c in sizes if not any(r["classe"] == c for r in rows)]
    print("classes sem redução:", missing)


if __name__ == "__main__":
    main()
