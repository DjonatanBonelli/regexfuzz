"""Gerador de strings de entrada: derivadas da AST + mutadas + aleatórias.

Alfabeto ASCII pequeno (mitigação A5), tamanho <= 16.
"""
ALPHABET = "abcA0_ -.\n"
MAXLEN = 16
WORD = set("abcA0_")
DIGIT = {"0"}
SPACE = set(" \n")


def short_set(x):
    base = {"d": DIGIT, "w": WORD, "s": SPACE}[x.lower()]
    return base if x.islower() else set(ALPHABET) - base


def class_set(node):
    _, neg, items = node
    s = set()
    for it in items:
        if it[0] == "ch":
            s.add(it[1])
        elif it[0] == "range":
            s |= {c for c in ALPHABET if it[1] <= c <= it[2]}
        else:
            s |= short_set(it[1])
    return set(ALPHABET) - s if neg else s


class Deriver:
    """Percorre a AST e sorteia uma string que tende a casar."""

    def __init__(self, rng):
        self.rng = rng

    def derive(self, ast):
        self.caps = {}
        return self.walk(ast, False)[:MAXLEN]

    def pick(self, pool):
        pool = sorted(pool)
        return self.rng.choice(pool) if pool else self.rng.choice(ALPHABET)

    def walk(self, n, ci):
        r, t = self.rng, n[0]
        if t == "lit" or t == "esc":
            c = n[1]
            return c.swapcase() if ci and r.random() < 0.4 else c
        if t == "dot":
            return self.pick(set(ALPHABET) - {"\n"})
        if t == "short":
            return self.pick(short_set(n[1]))
        if t == "class":
            return self.pick(class_set(n))
        if t in ("anchor", "empty"):
            return ""
        if t == "cat":
            return "".join(self.walk(c, ci) for c in n[1])
        if t == "alt":
            return self.walk(r.choice(n[1]), ci)
        if t == "group":
            kind = n[1]
            if kind in ("la", "nla", "lb", "nlb"):
                return ""
            s = self.walk(n[2], ci or kind == "flag_i")
            if n[4] is not None:
                self.caps[n[4]] = s
            return s
        if t == "backref":
            return self.caps.get(n[1], "")
        if t == "rep":
            child, lo, hi = n[1], n[2], n[3]
            top = lo + 3 if hi is None else min(hi, lo + 3)
            return "".join(self.walk(child, ci) for _ in range(r.randint(lo, top)))
        raise ValueError(t)


def mutate(rng, s):
    i = rng.randint(0, len(s))
    x = rng.random()
    if x < 0.4 or not s:
        s = s[:i] + rng.choice(ALPHABET) + s[i:]
    elif x < 0.7:
        i = min(i, len(s) - 1)
        s = s[:i] + s[i + 1:]
    else:
        i = min(i, len(s) - 1)
        s = s[:i] + rng.choice(ALPHABET) + s[i + 1:]
    return s[:MAXLEN]


def random_string(rng, pool=ALPHABET, maxlen=8):
    return "".join(rng.choice(pool) for _ in range(rng.randint(0, maxlen)))


def generate(rng, ast=None, pattern=""):
    """3 derivadas, 2 derivadas mutadas e 1 aleatória (sem repetição).

    Para o baseline (sem AST): 6 aleatórias com viés para os caracteres da regex.
    """
    if ast is not None:
        d = Deriver(rng)
        derived = [d.derive(ast) for _ in range(3)]
        out = derived + [mutate(rng, rng.choice(derived)) for _ in range(2)]
        out.append(random_string(rng))
    else:
        pool = ALPHABET + "".join(c for c in pattern if c in ALPHABET)
        out = [random_string(rng, pool, maxlen=10) for _ in range(6)]
    seen, res = set(), []
    for s in out:
        if s not in seen:
            seen.add(s)
            res.append(s)
    return res
