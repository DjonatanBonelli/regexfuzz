"""Oráculos diferencial e metamórfico.

Assinatura de deduplicação (mitigação A9, fixada antes da campanha):
    tipo | motores que discordam da maioria | recursos léxicos da regex
com tipo em compile / match / span / groups. Divergências de compilação
formam uma categoria separada (A8). Timeouts, erros de execução e motores
sem suporte ficam fora da comparação (A3, A6).

Assinatura grossa (secundária, também fixada antes): tipo | motores.
"""
from . import ENGINES

LEVELS = ["match", "span", "groups"]


def _usable(item):
    return item is not None and "m" in item


def _partition(keys):
    """keys: {motor: chave}. Devolve os motores fora da classe majoritária.

    Empate: vence a classe que contém o primeiro motor na ordem de ENGINES.
    """
    classes = {}
    for e in ENGINES:
        if e in keys:
            classes.setdefault(keys[e], []).append(e)
    best = max(classes.values(), key=lambda c: (len(c), -ENGINES.index(c[0])))
    return sorted((e for e in keys if e not in best), key=ENGINES.index)


def _key(item, level):
    if level == "match":
        return item["m"]
    if level == "span":
        return tuple(item.get("span") or ())
    return tuple(tuple(g) if g else None for g in item.get("groups") or ())


def compile_divergence(res):
    st = {e: r["compile"] for e, r in res.items() if r["compile"] in ("ok", "err")}
    if len(set(st.values())) > 1:
        return {"kind": "compile", "minority": _partition(st)}
    return None


def item_divergence(res, i):
    """Compara o item i entre os motores que compilaram e não deram timeout."""
    items = {e: r["items"][i] for e, r in res.items()
             if r["compile"] == "ok" and i < len(r["items"]) and _usable(r["items"][i])}
    if len(items) < 2:
        return None
    for level in LEVELS:
        keys = {e: _key(it, level) for e, it in items.items()}
        if len(set(keys.values())) > 1:
            return {"kind": level, "minority": _partition(keys)}
    return None


def differential(res, n_items):
    """Lista de divergências: (índice do item ou None para compilação, dados)."""
    out = []
    c = compile_divergence(res)
    if c:
        out.append((None, c))
    for i in range(n_items):
        d = item_divergence(res, i)
        if d:
            out.append((i, d))
    return out


def signature(div, feats):
    return f"{div['kind']}|{'+'.join(div['minority'])}|{','.join(sorted(feats))}"


def coarse(div):
    return f"{div['kind']}|{'+'.join(div['minority'])}"


# --------------------------------------------------------------------------
# Relações metamórficas (sobre o booleano de fullmatch, mitigação A10)
# --------------------------------------------------------------------------
RELATIONS = ["alt_swap", "star_star", "opt_alt", "rep_unroll", "class_alt"]
SIMPLE_CLASS_CH = set("abcA_ ")


def walk(n, path=(), ctx=False):
    """Gera (caminho, nó, dentro_de_contexto_atômico)."""
    yield path, n, ctx
    t = n[0]
    if t in ("cat", "alt"):
        for i, c in enumerate(n[1]):
            yield from walk(c, path + (i,), ctx)
    elif t == "group":
        yield from walk(n[2], path + (0,), ctx or n[1] == "atomic")
    elif t == "rep":
        yield from walk(n[1], path + (0,), ctx or n[4] == "possessive")


def replace(n, path, new):
    if not path:
        return new
    i, rest = path[0], path[1:]
    t = n[0]
    if t in ("cat", "alt"):
        kids = list(n[1])
        kids[i] = replace(kids[i], rest, new)
        return (t, kids)
    if t == "group":
        return n[:2] + (replace(n[2], rest, new),) + n[3:]
    if t == "rep":
        return (t, replace(n[1], rest, new)) + n[2:]
    raise ValueError(t)


def has_captures(n):
    return any(x[0] == "group" and x[4] is not None for _, x, _ in walk(n))


def has_backrefs(n):
    return any(x[0] == "backref" for _, x, _ in walk(n))


def _applicable(rel, n):
    t = n[0]
    if rel == "alt_swap":
        return t == "alt"
    if rel == "star_star":
        return t == "rep" and n[5] == "*" and n[4] != "possessive"
    if rel == "opt_alt":
        return t == "rep" and n[5] == "?" and n[4] != "possessive"
    if rel == "rep_unroll":
        return (t == "rep" and n[5] == "{m}" and 1 <= n[2] <= 4 and n[4] != "possessive"
                and not has_captures(n[1]))
    if rel == "class_alt":
        return (t == "class" and not n[1] and len(n[2]) >= 1
                and all(it[0] == "ch" and it[1] in SIMPLE_CLASS_CH for it in n[2]))
    raise ValueError(rel)


def sites(ast, rel):
    if rel != "class_alt" and has_backrefs(ast):
        return []
    return [p for p, n, atomic in walk(ast) if not atomic and _applicable(rel, n)]


def _noncap(n):
    return ("group", "noncap", n, None, None)


def transform(n, rel):
    if rel == "alt_swap":
        return ("alt", list(reversed(n[1])))
    if rel == "star_star":  # r* -> (?:r*)*
        return ("rep", _noncap(n), 0, None, "greedy", "*")
    if rel == "opt_alt":  # r? -> (?:r|) ; r?? -> (?:|r)
        branches = [n[1], ("empty",)]
        if n[4] == "lazy":
            branches.reverse()
        return _noncap(("alt", branches))
    if rel == "rep_unroll":  # r{n} -> (?:r)(?:r)...
        return ("cat", [_noncap(n[1]) for _ in range(n[2])])
    if rel == "class_alt":  # [ab] -> (?:a|b)
        return _noncap(("alt", [("lit", it[1]) for it in n[2]]))
    raise ValueError(rel)


def apply_relation(ast, rel, rng):
    """Aplica a relação num ponto sorteado; None se não for aplicável."""
    ss = sites(ast, rel)
    if not ss:
        return None
    path = rng.choice(ss)
    node = ast
    for i in path:
        node = node[1][i] if node[0] in ("cat", "alt") else (node[2] if node[0] == "group" else node[1])
    return replace(ast, path, transform(node, rel))


def metamorphic(res_orig, res_var, n_items):
    """Falhas por motor: booleano de fullmatch diferente entre original e variante.

    Devolve lista de (motor, índice do item ou None se só a compilação difere).
    """
    fails = []
    for e in res_orig:
        a, b = res_orig[e], res_var.get(e)
        if b is None or "unsupported" in (a["compile"], b["compile"]):
            continue
        if a["compile"] != b["compile"]:
            fails.append((e, None))
            continue
        if a["compile"] != "ok":
            continue
        for i in range(n_items):
            x = a["items"][i] if i < len(a["items"]) else None
            y = b["items"][i] if i < len(b["items"]) else None
            if _usable(x) and _usable(y) and x["m"] != y["m"]:
                fails.append((e, i))
    return fails
