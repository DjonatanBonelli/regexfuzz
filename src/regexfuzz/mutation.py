"""M1: mutantes do código Python puro de dois motores e oráculos com subtração do original.

Alvos:
  re:    re/_parser.py e re/_compiler.py (stdlib; o casamento, `_sre`, é C)
  regex: regex/_regex_core.py (o casamento, `_regex`, é C)

Cada mutante é uma cópia isolada do pacote (`re_mut_<id>`, `regex_mut_<id>`)
numa pasta própria. O worker carrega o mutante como um motor a mais
(`python -m regexfuzz.engines re_mut_0001`, com a pasta em REGEXFUZZ_MUT_PATH).
Os arquivos originais nunca são alterados.

Operadores (um sítio = um nó da AST + uma troca):
  ROR troca de operador relacional (<→<=, ==→!=, in→not in, is→is not, ...)
  AOR troca de operador aritmético ou de bits (+→-, *→//, |→&, <<→>>, ...)
  CRP constante inteira ±1
  NEG negação da condição de if, while e expressão condicional
  LCR troca de and/or
  SDL remoção de return, break e continue (vira pass)
"""
import ast
import os
import random
import re as _re_mod
import shutil

OPERATORS = ["ROR", "AOR", "CRP", "NEG", "LCR", "SDL"]

ROR_SWAP = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt,
            ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.In: ast.NotIn, ast.NotIn: ast.In,
            ast.Is: ast.IsNot, ast.IsNot: ast.Is}
AOR_SWAP = {ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.FloorDiv, ast.FloorDiv: ast.Mult,
            ast.Div: ast.Mult, ast.Mod: ast.FloorDiv, ast.BitOr: ast.BitAnd,
            ast.BitAnd: ast.BitOr, ast.BitXor: ast.BitOr, ast.LShift: ast.RShift,
            ast.RShift: ast.LShift}


def engine_files(engine):
    """(pasta do pacote original, arquivos-alvo da mutação)."""
    if engine == "re":
        import re
        return os.path.dirname(re.__file__), ["_parser.py", "_compiler.py"]
    if engine == "regex":
        import regex
        return os.path.dirname(regex.__file__), ["_regex_core.py"]
    raise ValueError(engine)


def _function_lines(tree):
    """Linhas que ficam dentro do corpo de alguma função (o resto roda no import)."""
    lines = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            lines.update(range(n.lineno, (n.end_lineno or n.lineno) + 1))
    return lines


def enumerate_sites(source):
    """Lista de sítios de mutação, em ordem determinística (ordem de ast.walk)."""
    tree = ast.parse(source)
    in_func = _function_lines(tree)
    sites = []
    for k, n in enumerate(ast.walk(tree)):
        line = getattr(n, "lineno", None)
        base = {"k": k, "line": line, "in_function": line in in_func}
        if isinstance(n, ast.Compare):
            for j, op in enumerate(n.ops):
                if type(op) in ROR_SWAP:
                    sites.append({**base, "op": "ROR", "sub": j,
                                  "desc": f"{type(op).__name__}->{ROR_SWAP[type(op)].__name__}"})
        elif isinstance(n, (ast.BinOp, ast.AugAssign)) and type(n.op) in AOR_SWAP:
            sites.append({**base, "op": "AOR", "sub": 0,
                          "desc": f"{type(n.op).__name__}->{AOR_SWAP[type(n.op)].__name__}"})
        elif isinstance(n, ast.Constant) and type(n.value) is int:
            for d in (1, -1):
                sites.append({**base, "op": "CRP", "sub": d, "desc": f"{n.value}->{n.value + d}"})
        elif isinstance(n, (ast.If, ast.While, ast.IfExp)):
            sites.append({**base, "op": "NEG", "sub": 0, "desc": f"{type(n).__name__} not(cond)"})
        elif isinstance(n, ast.BoolOp):
            new = "Or" if isinstance(n.op, ast.And) else "And"
            sites.append({**base, "op": "LCR", "sub": 0, "desc": f"{type(n.op).__name__}->{new}"})
        elif isinstance(n, (ast.Return, ast.Break, ast.Continue)):
            sites.append({**base, "op": "SDL", "sub": 0, "desc": f"del {type(n).__name__}"})
    return sites


class _Replace(ast.NodeTransformer):
    def __init__(self, target, new):
        self.target, self.new = target, new

    def generic_visit(self, node):
        if node is self.target:
            return self.new
        return super().generic_visit(node)


def apply_site(source, site):
    """Fonte mutada (via ast.unparse). site=None devolve a cópia sem mutação (identidade)."""
    tree = ast.parse(source)
    if site is None:
        return ast.unparse(tree) + "\n", None, None
    nodes = list(ast.walk(tree))
    n = nodes[site["k"]]
    before = ast.unparse(n)
    op = site["op"]
    if op == "ROR":
        n.ops[site["sub"]] = ROR_SWAP[type(n.ops[site["sub"]])]()
    elif op == "AOR":
        n.op = AOR_SWAP[type(n.op)]()
    elif op == "CRP":
        n.value = n.value + site["sub"]
    elif op == "NEG":
        n.test = ast.UnaryOp(op=ast.Not(), operand=n.test)
    elif op == "LCR":
        n.op = ast.Or() if isinstance(n.op, ast.And) else ast.And()
    elif op == "SDL":
        tree = _Replace(n, ast.copy_location(ast.Pass(), n)).visit(tree)
    else:
        raise ValueError(op)
    after = "pass" if op == "SDL" else ast.unparse(n)
    ast.fix_missing_locations(tree)
    return ast.unparse(tree) + "\n", before, after


def materialize(engine, name, dest_root, file=None, site=None):
    """Cria a cópia isolada `dest_root/name/` do pacote, com `file` mutado no `site`.

    Sem `site`, todos os alvos passam por ast.unparse sem mutação (mutante identidade,
    usado para validar a cópia). Devolve (pasta do pacote, antes, depois).
    """
    src_dir, targets = engine_files(engine)
    pkg = os.path.join(dest_root, name)
    if os.path.exists(pkg):
        shutil.rmtree(pkg)
    os.makedirs(pkg)
    before = after = None
    for fn in sorted(os.listdir(src_dir)):
        if not fn.endswith(".py"):
            continue
        text = open(os.path.join(src_dir, fn), encoding="utf-8").read()
        if fn in targets:
            text, b, a = apply_site(text, site if fn == file else None)
            if fn == file:
                before, after = b, a
        if engine == "regex":
            text = _rename_regex(text, name)
        with open(os.path.join(pkg, fn), "w", encoding="utf-8") as f:
            f.write(text)
    return pkg, before, after


def _rename_regex(text, name):
    """O pacote regex usa imports absolutos; aponta os módulos Python para a cópia.

    O módulo C `_regex` continua vindo do pacote original (é compartilhado e não é mutado).
    """
    text = text.replace("from regex import _regex_core", f"from {name} import _regex_core")
    text = text.replace("from regex._regex_core import", f"from {name}._regex_core import")
    text = text.replace("from regex import DEFAULT_VERSION", f"from {name} import DEFAULT_VERSION")
    text = _re_mod.sub(r"\bregex\._main\b", f"{name}._main", text)
    return text


def stratified_sample(sites_by_file, n, seed):
    """Amostra estratificada por (arquivo, operador), alocação proporcional, mínimo 1 por estrato.

    sites_by_file: {arquivo: [sítios]}. Devolve [(arquivo, sítio)] em ordem determinística.
    """
    strata = {}
    for fn in sorted(sites_by_file):
        for s in sites_by_file[fn]:
            strata.setdefault((fn, s["op"]), []).append(s)
    total = sum(len(v) for v in strata.values())
    n = min(n, total)
    keys = sorted(strata)
    alloc = {k: max(1, int(n * len(strata[k]) / total)) for k in keys}
    # ajuste por maiores restos até fechar n
    rema = sorted(keys, key=lambda k: -(n * len(strata[k]) / total - int(n * len(strata[k]) / total)))
    i = 0
    while sum(alloc.values()) < n:
        k = rema[i % len(rema)]
        if alloc[k] < len(strata[k]):
            alloc[k] += 1
        i += 1
    while sum(alloc.values()) > n:
        k = max(keys, key=lambda k: alloc[k])
        alloc[k] -= 1
    rng = random.Random(seed)
    out = []
    for k in keys:
        for s in rng.sample(strata[k], min(alloc[k], len(strata[k]))):
            out.append((k[0], s))
    out.sort(key=lambda x: (x[0], x[1]["k"], str(x[1]["sub"])))
    return out
