"""M5/M6: classifica por regras as reduções de causes.jsonl nas causas da triagem.

As regras reproduzem as causas rotuladas à mão em findings/triagem100.csv e são
validadas contra esses 100 rótulos (concordância impressa e gravada). O que nenhuma
regra cobre vira "outra" e é inspecionado à mão (findings/taxonomia_classes.csv).

Saída: results/raw/causes_labeled.jsonl e results/raw/causes_rules_agreement.json
"""
import csv
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "results", "raw")

POSS_COUNT = re.compile(r"\{\d+(,\d*)?\}\+")
BACKREF = re.compile(r"\\[1-9]|\(\?P=")
COMPL_CLASS = re.compile(r"\[\^[^\]]*(\\s[^\]]*\\S|\\S[^\]]*\\s|\\d[^\]]*\\D|\\D[^\]]*\\d|\\w[^\]]*\\W|\\W[^\]]*\\w)")



def lookbehinds(p):
    """Texto dentro de cada lookbehind (?<= ou (?<! (com aninhamento)."""
    out, i = [], 0
    while True:
        i = p.find("(?<", i)
        if i < 0:
            return out
        if i + 3 >= len(p) or p[i + 3] not in "=!":
            i += 3
            continue
        depth, j = 0, i
        while j < len(p):
            if p[j] == "\\":
                j += 2
                continue
            if p[j] == "(":
                depth += 1
            elif p[j] == ")":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        out.append(p[i + 4:j])
        i += 4


def _g(o):
    return o.get("groups") if isinstance(o, dict) and o.get("m") else None


def classify_compile(mino, p):
    """Causas das divergências de compilação (um motor aceita, outro rejeita)."""
    if "{," in p:
        return "compilação: sintaxe {,n} ou {,}"
    if re.search(r"\[[:.=]", p):
        return "compilação: classes POSIX [[:x:]] e [.x.]"
    if re.search(r"\\c", p):
        return "compilação: escape \\c"
    if re.search(r"\\[pP]", p):
        return "compilação: escape \\p/\\P"
    if lookbehinds(p) and mino & {"re", "regex", "node", "pcre2"} and not BACKREF.search(p):
        return "compilação: lookbehind de tamanho variável"
    if "[]" in p or "[^]" in p:
        return "compilação: [] e [^] (classe vazia no JS)"
    if re.search(r"\(\?(\)|\||\d|[a-zA-Z]+\)|R\))", p):
        return "compilação: sintaxe de grupo (?), (?|, (?0), flags"
    if re.search(r"(\^|\$|\\[AbBzZG])[*+?{]", p) or re.search(r"[*+?}][*+]", p):
        return "compilação: quantificador em âncora ou repetição múltipla"
    if "re2" in mino and re.search(r"\[[^\]]*\\", p):
        return "compilação: escape dentro de classe no RE2"
    if BACKREF.search(p):
        return "compilação: referência a grupo inexistente, aberto ou octal"
    if lookbehinds(p):
        return "compilação: lookbehind de tamanho variável"
    return "compilação: outra"


def classify(kind, minority, p, s, outputs):
    """Causa (texto igual ao de triagem100.csv) ou 'outra'. A ordem das regras importa."""
    mino = set(minority)
    if kind == "compile":
        return classify_compile(mino, p)
    if COMPL_CLASS.search(p):
        return "classe negada que cobre tudo (regex)"
    if "{," in p:
        return "sintaxe {,n} ou {,}"
    lbs = lookbehinds(p)
    if any(re.search(r"\?\+|\*\+|\+\+|\}\+|\(\?>", lb) for lb in lbs):
        return "possessivo ou atômico dentro de lookbehind (PCRE2 x regex)"
    if mino == {"pcre2"} and re.search(r"\)\?\+|\)\{0,1\}\+", p):
        return "PCRE2: auto-possessificação antes de grupo opcional possessivo (bug conhecido)"
    if mino == {"pcre2"} and "(?>" in p:
        return "PCRE2: auto-possessificação antes de grupo atômico com ramo vazio (X13)"
    if "pcre2" in mino and re.search(r"\{ +\d|\d +[,}]", p):
        return "espaços dentro de {m,n} (PCRE2)"
    if "$" in p and s and "\n" in s and (mino <= {"re2", "node"} or mino <= {"re", "regex", "pcre2"}):
        return "$ antes do \\n final"
    if "re" in mino and "regex" not in mino and POSS_COUNT.search(p):
        return "re: {n}+ possessivo difere da forma atômica (X02)"
    if "regex" in mino and re.search(r"\{1(,1)?\}\+", p):
        return "regex: {1}+ possessivo não é atômico"
    if "regex" in mino and re.search(r"\(\?i:[^A-Za-z()|]\)", p) and "[^" in p:
        return "regex: classe negada vira insensível a caixa ao lado de (?i:c) sem caixa"
    if "pcre2" in mino and re.search(r"\)\{0\}", p) and ("^" in p or "(?=" in p or "(?!" in p):
        return "PCRE2: análise de início ignora o {0} (X09, X14)"
    if "regex" in mino and BACKREF.search(p) and re.search(r"\)[*+]|\)\{", p):
        return "regex: backref para grupo repetido (X01)"
    if re.search(r"\\[pP]", p):
        return "escape \\p/\\P (baseline)"
    if "node" in mino and (re.search(r"\\[Aac]", p) or "[]" in p or "[^]" in p):
        return "escapes \\A, \\a, \\c e [] no JS"
    if any(re.search(r"\((?!\?)|\(\?P<", lb) for lb in lbs) and (BACKREF.search(p) or kind == "groups"):
        return "direção do lookbehind nas capturas"
    if BACKREF.search(p) and ("node" in mino or "pcre2" in mino):
        return "backref para grupo aberto ou não participante"
    if mino <= {"node", "re2"} and re.search(r"[*+?}]", p):
        node = outputs.get("node")
        if kind == "groups" and mino == {"node"} and isinstance(node, dict):
            other = next((outputs[e] for e in ("re", "pcre2", "regex") if isinstance(outputs.get(e), dict)), None)
            gn, go = _g(node), _g(other)
            if gn and go and any(a is None and b is not None and b[0] != b[1] for a, b in zip(gn, go)):
                return "JS zera as capturas a cada iteração"
        return "iteração vazia de quantificador"
    if kind in ("groups", "span", "match") and re.search(r"\{\d+,\d*\}|[*+?}]\?", p):
        return "iteração vazia em repetição contada ou preguiçosa"
    return "outra"


def main():
    tri = {r["id"]: r for r in csv.DictReader(open(os.path.join(ROOT, "findings", "triagem100.csv")))}
    agree, total, mism = 0, 0, []
    for line in open(os.path.join(ROOT, "findings", "amostra_triagem100.jsonl")):
        r = json.loads(line)
        got = classify(r["kind"], r["minority"], r["min_pattern"], r["min_string"], r["outputs"])
        total += 1
        if got == tri[r["id"]]["causa"]:
            agree += 1
        else:
            mism.append({"id": r["id"], "manual": tri[r["id"]]["causa"], "regra": got})
    out = {"n": total, "concordam": agree, "discordancias": mism}
    json.dump(out, open(os.path.join(RAW, "causes_rules_agreement.json"), "w"), indent=1, ensure_ascii=False)
    print(f"concordância regras x rótulo manual: {agree}/{total}")
    for m in mism:
        print("  ", m)
    n_out = 0
    with open(os.path.join(RAW, "causes_labeled.jsonl"), "w") as f:
        for line in open(os.path.join(RAW, "causes.jsonl")):
            r = json.loads(line)
            if not r["reproduced"]:
                continue
            mino = r["coarse"].split("|")[1].split("+")
            r["causa_regra"] = classify(r["kind"], mino, r["min_pattern"], r["min_string"] or "", r["outputs"])
            n_out += r["causa_regra"] == "outra"
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("reduções em 'outra':", n_out)


if __name__ == "__main__":
    sys.exit(main())
