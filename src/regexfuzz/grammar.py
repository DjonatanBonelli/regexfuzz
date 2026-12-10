"""Gerador de regex por gramática (AST) e renderização no texto canônico.

Nós da AST (tuplas):
  ("lit", c) ("esc", c) ("dot",) ("short", x) ("anchor", a) ("empty",)
  ("class", neg, items)   items: ("ch", c) | ("range", a, b) | ("short", x)
  ("cat", [nós]) ("alt", [nós])
  ("group", kind, filho, nome, idx)  kind: cap noncap named la nla lb nlb atomic flag_i
  ("rep", filho, lo, hi, modo, forma)  modo: greedy lazy possessive
  ("backref", idx, nome)

Limites (mitigação A6): quantificadores {m,n} com n <= 5 e no máximo 3
quantificadores aninhados.
"""
LIT = "aaabbbcccA_ -"
ESC = ".-*"
CLASS_CH = "abcA_ ."
RANGES = [("a", "c"), ("b", "c"), ("a", "z"), ("A", "Z"), ("A", "c")]
SHORT = "dwsDWS"
MAX_DEPTH = 3
MAX_LEN = 48
MAX_QNEST = 3

GROUP_KINDS = [("cap", 35), ("noncap", 25), ("named", 8), ("la", 6), ("nla", 5),
               ("lb", 6), ("nlb", 5), ("atomic", 5), ("flag_i", 5)]
COMMON_GROUP_KINDS = [("cap", 55), ("noncap", 45)]
ATOM_KINDS = [("lit", 35), ("esc", 4), ("dot", 6), ("class", 12), ("short", 7),
              ("group", 20), ("backref", 4)]
QUANT_FORMS = [("*", 30), ("+", 25), ("?", 20), ("{m}", 10), ("{m,}", 5), ("{m,n}", 10)]


def _pick(rng, weighted):
    tot = sum(w for _, w in weighted)
    x = rng.random() * tot
    for v, w in weighted:
        x -= w
        if x < 0:
            return v
    return weighted[-1][0]


class Generator:
    def __init__(self, rng, ext=True):
        self.rng = rng
        self.ext = ext

    def generate(self):
        self.groups = []  # (índice, nome) dos grupos já abertos
        return self.regex(0, 0)

    def regex(self, depth, qn):
        r = self.rng
        if depth < MAX_DEPTH and r.random() < 0.2:
            branches = [self.concat(depth + 1, qn) for _ in range(r.choice([2, 2, 3]))]
            if r.random() < 0.15:
                branches[r.randrange(len(branches))] = ("empty",)
            return ("alt", branches)
        return self.concat(depth, qn)

    def concat(self, depth, qn):
        r = self.rng
        n = r.choice([1, 1, 2, 2, 3]) if depth > 0 else r.choice([1, 2, 3, 3, 4])
        terms = [self.term(depth, qn) for _ in range(n)]
        return terms[0] if len(terms) == 1 else ("cat", terms)

    def term(self, depth, qn):
        r = self.rng
        if r.random() < 0.08:
            return ("anchor", r.choice(["^", "$", "\\b", "\\B"]))
        quant = qn < MAX_QNEST and r.random() < 0.35
        atom = self.atom(depth, qn + (1 if quant else 0))
        lookaround = atom[0] == "group" and atom[1] in ("la", "nla", "lb", "nlb")
        if quant and not lookaround:  # não quantifica lookaround
            return self.quantify(atom)
        return atom

    def quantify(self, atom):
        r = self.rng
        form = _pick(r, QUANT_FORMS)
        lo, hi = {"*": (0, None), "+": (1, None), "?": (0, 1)}.get(form, (None, None))
        if form == "{m}":
            lo = hi = r.randint(0, 4)
        elif form == "{m,}":
            lo, hi = r.randint(0, 3), None
        elif form == "{m,n}":
            lo = r.randint(0, 3)
            hi = r.randint(max(lo, 1), 5)
        mode = "greedy"
        x = r.random()
        if x < 0.2:
            mode = "lazy"
        elif x < 0.25 and self.ext:
            mode = "possessive"
        return ("rep", atom, lo, hi, mode, form)

    def atom(self, depth, qn):
        r = self.rng
        kinds = ATOM_KINDS if (depth < MAX_DEPTH) else [k for k in ATOM_KINDS if k[0] != "group"]
        if not (self.ext and self.groups):
            kinds = [k for k in kinds if k[0] != "backref"]
        kind = _pick(r, kinds)
        if kind == "lit":
            return ("lit", r.choice(LIT))
        if kind == "esc":
            return ("esc", r.choice(ESC))
        if kind == "dot":
            return ("dot",)
        if kind == "short":
            return ("short", r.choice(SHORT))
        if kind == "class":
            items = []
            for _ in range(r.choice([1, 2, 2, 3])):
                x = r.random()
                if x < 0.6:
                    items.append(("ch", r.choice(CLASS_CH)))
                elif x < 0.85:
                    items.append(("range",) + r.choice(RANGES))
                else:
                    items.append(("short", r.choice(SHORT)))
            return ("class", r.random() < 0.25, items)
        if kind == "backref":
            idx, name = r.choice(self.groups)
            return ("backref", idx, name if name and r.random() < 0.5 else None)
        gk = _pick(r, GROUP_KINDS if self.ext else COMMON_GROUP_KINDS)
        name = idx = None
        if gk in ("cap", "named"):
            idx = len(self.groups) + 1
            name = f"g{idx}" if gk == "named" else None
            self.groups.append((idx, name))
        return ("group", gk, self.regex(depth + 1, qn), name, idx)


GROUP_OPEN = {"cap": "(", "noncap": "(?:", "la": "(?=", "nla": "(?!", "lb": "(?<=",
              "nlb": "(?<!", "atomic": "(?>", "flag_i": "(?i:"}
ATOMS = ("lit", "esc", "dot", "short", "class", "group", "backref")


def _class_item(it):
    if it[0] == "ch":
        return "\\-" if it[1] == "-" else it[1]
    if it[0] == "range":
        return f"{it[1]}-{it[2]}"
    return "\\" + it[1]


def render(n):
    t = n[0]
    if t == "lit":
        return n[1]
    if t == "esc":
        return "\\" + n[1]
    if t == "dot":
        return "."
    if t == "short":
        return "\\" + n[1]
    if t == "anchor":
        return n[1]
    if t == "empty":
        return ""
    if t == "class":
        return "[" + ("^" if n[1] else "") + "".join(_class_item(i) for i in n[2]) + "]"
    if t == "cat":
        return "".join(render(c) for c in n[1])
    if t == "alt":
        return "|".join(render(c) for c in n[1])
    if t == "group":
        kind, child, name = n[1], n[2], n[3]
        opn = f"(?P<{name}>" if kind == "named" else GROUP_OPEN[kind]
        return opn + render(child) + ")"
    if t == "backref":
        return f"(?P={n[2]})" if n[2] else f"\\{n[1]}"
    if t == "rep":
        child, lo, hi, mode, form = n[1:]
        inner = render(child)
        if child[0] not in ATOMS:
            inner = "(?:" + inner + ")"
        q = {"*": "*", "+": "+", "?": "?", "{m}": f"{{{lo}}}", "{m,}": f"{{{lo},}}",
             "{m,n}": f"{{{lo},{hi}}}"}[form]
        return inner + q + {"greedy": "", "lazy": "?", "possessive": "+"}[mode]
    raise ValueError(t)


def generate(rng, ext=True):
    """Devolve (ast, padrão canônico); descarta padrões com mais de MAX_LEN."""
    gen = Generator(rng, ext)
    while True:
        ast = gen.generate()
        p = render(ast)
        if len(p) <= MAX_LEN:
            return ast, p
