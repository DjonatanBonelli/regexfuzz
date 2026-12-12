"""Casador de referência: o resultado que cada motor deveria dar segundo as regras da própria semântica.

Interpreta a árvore do parser do `re`. Para os motores de retrocesso há cinco parâmetros:

  eol     `$` também casa antes do \\n final (re, regex, PCRE2) ou só no fim (RE2, V8)
  unset   backreference a grupo sem captura falha (re, regex, PCRE2) ou casa vazio (ECMAScript)
  reset   as capturas de dentro de um quantificador são apagadas a cada iteração (ECMAScript)
  empty   o que acontece com uma iteração opcional que não consome nada:
            accept  é aceita e encerra o laço (re, regex; a documentação deles não trata disso)
            copies  idem no laço sem limite, já na primeira iteração de um `+`; com limite, cada
                    repetição é uma cópia independente (PCRE2)
            reject  é rejeitada (ECMAScript, RepeatMatcher)
  behind  o corpo do lookbehind é avaliado para a frente, a partir do início mais distante e sem
          ler além do ponto da asserção (re, PCRE2), ou para trás (regex, ECMAScript)

O RE2 não usa retrocesso: `Pike` compila a árvore como ele (x{2,4} = xx(x(x)?)?, x* anulável = (x+)?)
e simula o autômato, em que um segundo caminho até o mesmo estado e posição é descartado.

`{,n}` é quantificador em re, regex e PCRE2 e texto literal em RE2 e V8. Só cobre o que a gramática
gera (strings ASCII); o resto levanta Unsupported.
"""
import re
import re._constants as C
import re._parser as P
import warnings

SEMANTICS = {
    "re": dict(eol=True, unset="fail", reset=False, empty="accept", behind="forward"),
    "regex": dict(eol=True, unset="fail", reset=False, empty="accept", behind="backward"),
    "pcre2": dict(eol=True, unset="fail", reset=False, empty="copies", behind="forward"),
    "re2": dict(eol=False),
    "node": dict(eol=False, unset="empty", reset=True, empty="reject", behind="backward"),
}
MAX_STEPS = 200_000
OUTSIDE = re.compile(r"\\[pPcNGK]|\(\?\(\?|\{\s*\d*\s+,?|\{\d*,\s+\d*\}|\[\[:")
ESCAPED = r"(\\.|\[\^?\]?(?:\\.|[^\]\\])*\])|"      # trecho que as reescritas não podem tocar


class Unsupported(Exception):
    """A regex usa algo que o casador não modela, ou passou do limite de passos."""


class State(P.State):
    """Estado do parser que aceita referência a grupo aberto, futuro ou do próprio lookbehind."""

    def __init__(self, pattern):
        super().__init__()
        bare = re.sub(r"\\.|\[\^?\]?(?:\\.|[^\]\\])*\]", "x", pattern)
        self.groupwidths += [(0, 1 << 16)] * len(re.findall(r"\((?!\?)|\(\?P<", bare))
        self.opened = 0

    def opengroup(self, name=None):
        self.opened += 1
        if name is not None:
            if name in self.groupdict:
                raise P.error("redefinition of group name")
            self.groupdict[name] = self.opened
        return self.opened

    def checkgroup(self, gid):
        return gid < self.groups

    def checklookbehindgroup(self, *args):
        pass


def rewrite(pattern, old, new):
    """Troca `old` por `new` fora de escapes e classes."""
    return re.sub(ESCAPED + old, lambda m: m[1] or (new(m) if callable(new) else new), pattern)


def parse(pattern, engine):
    """Árvore da regex, com as diferenças de sintaxe do motor reescritas na sintaxe do `re`."""
    if OUTSIDE.search(pattern):
        raise Unsupported(pattern)
    if engine == "node":                # [] não casa nada, [^] casa tudo, \\A é a letra A
        pattern = re.sub(r"(\\[^AZazG])|\\([AZa])|\[\]|\[\^\]",
                         lambda m: m[1] or m[2] or ("(?!)" if m[0] == "[]" else r"[\s\S]"), pattern)
    if engine in ("re2", "node"):
        pattern = rewrite(pattern, r"\{,(\d*)\}", lambda m: r"\{,%s\}" % m[2])
    elif engine == "pcre2":
        pattern = rewrite(pattern, r"\{,\}", r"\{,\}")
    pattern = rewrite(pattern, r"\(\?\)", "(?:)")
    if "(?|" in pattern:
        if re.search(r"\((?!\?)|\(\?P<", pattern):
            raise Unsupported(pattern)
        pattern = rewrite(pattern, r"\(\?\|", "(?:")
    if engine != "re":                  # o `re` recusa quantificador em âncora
        pattern = re.sub(r"(\\[^bB]|\[\^?\]?(?:\\.|[^\]\\])*\])|(\\[bB]|[$^])(?=[*+?{])",
                         lambda m: m[1] or "(?:%s)" % m[2], pattern)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return P.parse(pattern, 0, State(pattern))
    except (P.PatternError, OverflowError, IndexError) as e:
        raise Unsupported(str(e)) from None


def is_word(c):
    return c == "_" or (c.isascii() and c.isalnum())


def groups_in(nodes):
    """Números dos grupos de captura dentro de uma lista de nós."""
    out = set()
    for op, a in nodes:
        if op is C.SUBPATTERN:
            out |= ({a[0]} if a[0] is not None else set()) | groups_in(a[3])
        elif op is C.BRANCH:
            for b in a[1]:
                out |= groups_in(b)
        elif op in (C.MAX_REPEAT, C.MIN_REPEAT, C.POSSESSIVE_REPEAT):
            out |= groups_in(a[2])
        elif op in (C.ASSERT, C.ASSERT_NOT):
            out |= groups_in(a[1])
        elif op is C.ATOMIC_GROUP:
            out |= groups_in(a)
        elif op is C.GROUPREF_EXISTS:
            out |= groups_in(a[1]) | groups_in(a[2] or [])
    return out


class Matcher:
    def __init__(self, pattern, engine, **override):
        self.tree = parse(pattern, engine)
        self.sem = {**SEMANTICS[engine], **override}

    def run(self, string, op):
        """Resultado no formato normalizado do harness."""
        self.s, self.steps = string, 0
        n, keep = len(string), lambda p, g: (p, g)
        last = (lambda p, g: (p, g) if p == n else None) if op == "fullmatch" else keep
        for start in range(1 if op == "fullmatch" else n + 1):
            r = self.seq(list(self.tree), start, {}, 1, n, False, last)
            if r is not None:
                caps = [list(r[1][i]) if i in r[1] else None for i in range(1, self.tree.state.groups)]
                return {"m": True, "span": [start, r[0]], "groups": caps}
        return {"m": False}

    # d = 1 anda para a frente, d = -1 para trás; end = limite de leitura à frente; k = continuação
    def seq(self, nodes, p, g, d, end, ic, k):
        if not nodes:
            return k(p, g)
        node, rest = (nodes[0], nodes[1:]) if d > 0 else (nodes[-1], nodes[:-1])
        return self.node(node, p, g, d, end, ic, lambda p2, g2: self.seq(rest, p2, g2, d, end, ic, k))

    def node(self, node, p, g, d, end, ic, k):
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise Unsupported("limite de passos")
        op, a = node
        if op in (C.LITERAL, C.NOT_LITERAL, C.ANY, C.IN):
            if (d > 0 and p >= end) or (d < 0 and p <= 0):
                return None
            return k(p + d, g) if self.char(op, a, self.s[p if d > 0 else p - 1], ic) else None
        if op is C.AT:
            return k(p, g) if self.at(a, p) else None
        if op is C.FAILURE:
            return None
        if op is C.SUBPATTERN:
            gid, add, remove, body = a
            ic = (ic or bool(add & re.I)) and not remove & re.I

            def close(p2, g2):
                return k(p2, g2 if gid is None else {**g2, gid: (min(p, p2), max(p, p2))})
            return self.seq(list(body), p, g, d, end, ic, close)
        if op is C.BRANCH:
            for b in a[1]:
                r = self.seq(list(b), p, g, d, end, ic, k)
                if r is not None:
                    return r
            return None
        if op is C.ATOMIC_GROUP:
            r = self.seq(list(a), p, g, d, end, ic, lambda p2, g2: (p2, g2))
            return None if r is None else k(*r)
        if op is C.POSSESSIVE_REPEAT:       # x{m,n}+ equivale a (?>x{m,n})
            r = self.repeat(C.MAX_REPEAT, a, p, g, d, end, ic, lambda p2, g2: (p2, g2))
            return None if r is None else k(*r)
        if op in (C.MAX_REPEAT, C.MIN_REPEAT):
            return self.repeat(op, a, p, g, d, end, ic, k)
        if op is C.GROUPREF:
            if a not in g:
                return k(p, g) if self.sem["unset"] == "empty" else None
            x = self.s[g[a][0]:g[a][1]]
            q = p + d * len(x)
            y = self.s[min(p, q):max(p, q)] if q >= 0 else None
            same = y == x or (ic and y is not None and y.lower() == x.lower())
            return k(q, g) if same and (d < 0 or q <= end) else None
        if op is C.GROUPREF_EXISTS:
            cond, yes, no = a
            return self.seq(list((yes if cond in g else no) or []), p, g, d, end, ic, k)
        if op in (C.ASSERT, C.ASSERT_NOT):
            direction, body = a
            if direction > 0:
                r = self.seq(list(body), p, g, 1, len(self.s), ic, lambda p2, g2: (p2, g2))
            elif self.sem["behind"] == "backward":
                r = self.seq(list(body), p, g, -1, 0, ic, lambda p2, g2: (p2, g2))
            else:
                r = self.behind(list(body), p, g, ic)
            if op is C.ASSERT:
                return None if r is None else k(p, r[1])
            return k(p, g) if r is None else None
        raise Unsupported(str(op))

    def char(self, op, a, c, ic):
        cs = {c, c.swapcase()} if ic else {c}
        if op is C.ANY:
            return c != "\n"
        if op is C.LITERAL:
            return chr(a) in cs
        if op is C.NOT_LITERAL:
            return chr(a) not in cs
        hit = negate = False
        for o, v in a:
            if o is C.NEGATE:
                negate = True
            elif o is C.LITERAL:
                hit |= chr(v) in cs
            elif o is C.RANGE:
                hit |= any(v[0] <= ord(x) <= v[1] for x in cs)
            else:
                hit |= {C.CATEGORY_DIGIT: c.isdigit(), C.CATEGORY_NOT_DIGIT: not c.isdigit(),
                        C.CATEGORY_SPACE: c in " \t\n\r\f\v", C.CATEGORY_NOT_SPACE: c not in " \t\n\r\f\v",
                        C.CATEGORY_WORD: is_word(c), C.CATEGORY_NOT_WORD: not is_word(c)}[v]
        return hit != negate

    def at(self, a, p):
        n = len(self.s)
        before, after = p > 0 and is_word(self.s[p - 1]), p < n and is_word(self.s[p])
        if a in (C.AT_BEGINNING, C.AT_BEGINNING_STRING):
            return p == 0
        if a is C.AT_END:
            return p == n or (self.sem["eol"] and p == n - 1 and self.s[p] == "\n")
        if a is C.AT_END_STRING:
            return p == n
        if a in (C.AT_BOUNDARY, C.AT_NON_BOUNDARY):
            return (before != after) == (a is C.AT_BOUNDARY)
        raise Unsupported(str(a))

    def repeat(self, op, a, p, g, d, end, ic, k):
        lo, hi, body = a
        body, finite = list(body), hi is not C.MAXREPEAT
        inner = groups_in(body) if self.sem["reset"] else ()
        empty = self.sem["empty"]
        stop = lo - 1 if empty == "copies" else lo      # 1ª iteração em que um vazio encerra o laço

        def again(i, p1, g1):
            if finite and i >= hi:
                return None

            def after(p2, g2):
                if p2 == p1 and i >= stop and not (empty == "copies" and finite):
                    return None if empty == "reject" else k(p2, g2)
                return loop(i + 1, p2, g2)
            return self.seq(body, p1, {x: v for x, v in g1.items() if x not in inner} if inner else g1,
                            d, end, ic, after)

        def loop(i, p1, g1):
            if i < lo:
                return again(i, p1, g1)
            first, second = (again, None) if op is C.MAX_REPEAT else (None, again)
            r = first(i, p1, g1) if first else k(p1, g1)
            if r is not None:
                return r
            return second(i, p1, g1) if second else k(p1, g1)
        return loop(0, p, g)

    def behind(self, body, p, g, ic):
        """Para a frente: cada alternativa, do início mais distante ao mais próximo, até terminar em p."""
        alts = [list(b) for b in body[0][1][1]] if len(body) == 1 and body[0][0] is C.BRANCH else [body]
        for alt in alts:
            lo, hi = P.SubPattern(self.tree.state, alt).getwidth()
            for start in range(max(0, p - hi), p - lo + 1):
                r = self.seq(alt, start, g, 1, p, ic, lambda p2, g2: (p2, g2) if p2 == p else None)
                if r is not None:
                    return r
        return None


class Pike(Matcher):
    """Autômato do RE2: instruções (tipo, a, b); as continuações vêm antes (compila de trás para a frente)."""

    def __init__(self, pattern, engine="re2"):
        super().__init__(pattern, engine)
        self.prog = [("match", None, None)]
        self.start = self.comp(list(self.tree), 0, False)

    def emit(self, *ins):
        self.prog.append(ins)
        return len(self.prog) - 1

    def comp(self, nodes, out, ic):
        for op, a in reversed(nodes):
            if op in (C.LITERAL, C.NOT_LITERAL, C.ANY, C.IN):
                out = self.emit("char", out, (op, a, ic))
            elif op is C.AT:
                out = self.emit("at", out, a)
            elif op is C.SUBPATTERN:
                gid, add, remove, body = a
                ic2 = (ic or bool(add & re.I)) and not remove & re.I
                if gid is not None:
                    out = self.emit("cap", out, 2 * gid + 1)
                out = self.comp(list(body), out, ic2)
                if gid is not None:
                    out = self.emit("cap", out, 2 * gid)
            elif op is C.BRANCH:
                starts = [self.comp(list(b), out, ic) for b in a[1]]
                out = starts.pop()
                while starts:
                    out = self.emit("alt", starts.pop(), out)
            elif op in (C.MAX_REPEAT, C.MIN_REPEAT):
                out = self.rep(op is C.MAX_REPEAT, *a, out, ic)
            else:
                raise Unsupported(str(op))
            if len(self.prog) > 5000:
                raise Unsupported("programa grande")
        return out

    def alt(self, greedy, body, out):
        return self.emit("alt", *((body, out) if greedy else (out, body)))

    def rep(self, greedy, lo, hi, body, out, ic):
        body = list(body)
        nullable = P.SubPattern(self.tree.state, body).getwidth()[0] == 0
        if hi is C.MAXREPEAT:
            loop = self.emit("alt", None, None)
            start = self.comp(body, loop, ic)
            self.prog[loop] = ("alt", *((start, out) if greedy else (out, start)))
            if lo == 0:
                return self.alt(greedy, start, out) if nullable else loop
            lo, out = lo - 1, start
        else:
            end = out
            for _ in range(hi - lo):
                out = self.alt(greedy, self.comp(body, out, ic), end)
        for _ in range(lo):
            out = self.comp(body, out, ic)
        return out

    def run(self, string, op):
        self.s, n = string, len(string)
        full, best, threads = op == "fullmatch", None, []
        for p in range(n + 1):
            seen, ready = set(), []
            starts = [(self.start, {0: p})] if best is None and (p == 0 or not full) else []
            for pc, caps in threads + starts:
                self.add(pc, caps, p, seen, ready)
            threads = []
            for pc, caps in ready:
                kind, out, arg = self.prog[pc]
                if kind == "match":
                    if full and p != n:
                        continue
                    best = {**caps, 1: p}
                    break                        # os caminhos restantes têm prioridade menor
                if p < n and self.char(arg[0], arg[1], string[p], arg[2]):
                    threads.append((out, caps))
            if best is not None and not threads:
                break
        if best is None:
            return {"m": False}
        caps = [[best[2 * i], best[2 * i + 1]] if 2 * i + 1 in best else None
                for i in range(1, self.tree.state.groups)]
        return {"m": True, "span": [best[0], best[1]], "groups": caps}

    def add(self, pc, caps, p, seen, ready):
        if pc in seen:
            return
        seen.add(pc)
        kind, out, arg = self.prog[pc]
        if kind == "alt":
            self.add(out, caps, p, seen, ready)
            self.add(arg, caps, p, seen, ready)
        elif kind == "cap":
            self.add(out, {**caps, arg: p}, p, seen, ready)
        elif kind == "at":
            if self.at(arg, p):
                self.add(out, caps, p, seen, ready)
        else:
            ready.append((pc, caps))


def expected(engine, pattern, string, op):
    return (Pike if engine == "re2" else Matcher)(pattern, engine).run(string, op)
