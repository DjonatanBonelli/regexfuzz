"""Delta debugging (ddmin de Zeller e Hildebrandt) e redução de divergências."""
import re

from .engines import features
from .oracles import coarse, compile_divergence, item_divergence


def ddmin(seq, test):
    """Reduz `seq` (lista) a um subconjunto 1-mínimo para o qual test() é True."""
    assert test(seq), "a entrada original precisa falhar"
    if seq and test([]):
        return []
    n = 2
    while len(seq) >= 2:
        size = len(seq) // n
        chunks = [seq[i:i + size] for i in range(0, len(seq), size)]
        reduced = False
        for i in range(len(chunks)):  # tenta cada complemento
            comp = [x for j, c in enumerate(chunks) if j != i for x in c]
            if test(comp):
                seq, n, reduced = comp, max(n - 1, 2), True
                break
        if not reduced:
            for c in chunks:  # tenta cada pedaço sozinho
                if len(c) < len(seq) and test(c):
                    seq, n, reduced = c, 2, True
                    break
        if not reduced:
            if n >= len(seq):
                break
            n = min(n * 2, len(seq))
    return seq


_LETTER_ESC = re.compile(r"\\[A-Za-z]")


class Reducer:
    """Reduz (regex, string) preservando a assinatura grossa da divergência.

    A assinatura grossa (tipo + motores que discordam) é usada aqui porque a
    assinatura completa inclui os recursos da regex, que a redução remove.
    Candidatas que não compilam em nenhum motor são descartadas. Para evitar
    que a redução "escorregue" para outra causa, a candidata não pode ter
    recursos léxicos nem escapes de letra (ex.: `\\a`) ausentes da original.
    """

    def __init__(self, harness):
        self.h = harness
        self.cache = {}
        self.tests = 0

    def outcome(self, pattern, string, op):
        key = (pattern, string, op)
        if key not in self.cache:
            self.tests += 1
            res = self.h.run_many(pattern, [] if op is None else [(string, op)])
            if not any(r["compile"] == "ok" for r in res.values()):
                self.cache[key] = (None, res)
            elif op is None:
                d = compile_divergence(res)
                self.cache[key] = (coarse(d) if d else None, res)
            else:
                d = item_divergence(res, 0)
                self.cache[key] = (coarse(d) if d else None, res)
        return self.cache[key]

    def reduce(self, pattern, string, op, target):
        """op=None para divergência de compilação (só a regex é reduzida)."""
        self.tests, self.cache = 0, {}
        feats, escs = features(pattern), set(_LETTER_ESC.findall(pattern))

        def same(p, s):
            if not features(p) <= feats or not set(_LETTER_ESC.findall(p)) <= escs:
                return False
            return self.outcome(p, s, op)[0] == target

        if op is not None:
            string = "".join(ddmin(list(string), lambda c: same(pattern, "".join(c))))
        pattern = "".join(ddmin(list(pattern), lambda c: same("".join(c), string)))
        if op is not None:
            string = "".join(ddmin(list(string), lambda c: same(pattern, "".join(c))))
        return pattern, string, self.tests, self.outcome(pattern, string, op)[1]

