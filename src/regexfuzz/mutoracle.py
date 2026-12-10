"""M1: regra de morte dos mutantes, sempre com subtração do original na mesma entrada.

Entradas por regex j do corpus (todas pré-calculadas nos 5 motores originais):
  res[j]   saída dos 5 motores para os itens (fullmatch e search) da regex j
  vres[j]  {relação: saída dos 5 motores para a variante, só fullmatch}
O mutante do motor E entra no lugar de E; os outros 4 motores ficam com a
saída original.

Oráculos:
  diferencial   o conjunto de divergências (item, tipo, motores da minoria) com o
                mutante tem algum elemento que o original não tem
  metamórfico   alguma relação falha no mutante (booleano de fullmatch, ou
                compilação diferente entre regex e variante) e não falha no original
  crash         exceção interna (não é a classe de erro do motor), erro em tempo de
                execução ou timeout que o original não tem na mesma entrada
"""
from .oracles import differential, metamorphic


def _divset(res, n_items):
    return {(i, d["kind"], tuple(d["minority"])) for i, d in differential(res, n_items)}


def diff_kill(res, engine, mres, n_items):
    """Divergências novas que o mutante produz (vazio = não mata)."""
    if mres is None:
        return set()
    mut = dict(res)
    mut[engine] = mres
    return _divset(mut, n_items) - _divset(res, n_items)


def mr_kill(orig, vorig, mres, mvres, n_fm):
    """Falhas metamórficas novas no mutante, num só motor (vazio = não mata)."""
    if mres is None or mvres is None:
        return set()
    return set(metamorphic({"e": mres}, {"e": mvres}, n_fm)) - set(metamorphic({"e": orig}, {"e": vorig}, n_fm))


def _problems(r):
    """Conjunto de (posição, problema) de uma saída de motor: exceção interna, rterr, timeout."""
    out = set()
    if r is None:
        return out
    if r["compile"] == "err":
        if r.get("error") == "timeout":
            out.add(("compile", "timeout"))
        elif r.get("internal"):
            out.add(("compile", "internal:" + str(r.get("etype"))))
    for i, it in enumerate(r.get("items") or []):
        if "timeout" in it:
            out.add((i, "timeout"))
        elif "rterr" in it:
            out.add((i, "rterr"))
    return out


def crash_kill(orig, mres):
    """Problemas novos (exceção interna, erro de execução, timeout) no mutante."""
    if mres is None:
        return set()
    return _problems(mres) - _problems(orig)


def same_output(orig, mres):
    """True se a saída observável do mutante é idêntica à do original."""
    if mres is None:
        return True
    if orig["compile"] != mres["compile"]:
        return False
    if orig["compile"] != "ok":
        return True
    return orig["items"] == mres["items"]
