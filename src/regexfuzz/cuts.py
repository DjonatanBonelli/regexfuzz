"""M3: contagens de um run cortado num número de regex (ou num instante).

Cada assinatura registrada pela campanha traz `i`, o índice (0-based) da regex que a
gerou pela primeira vez, e `t`, o instante em segundos. Cortar um run em N regex é
contar só as assinaturas com i < N; isso reproduz exatamente o que o run teria achado
se tivesse parado depois da N-ésima regex.
"""


def counts(sigs):
    """Assinaturas e classes, sem e com divergências de compilação."""
    nc = [s for s in sigs if s["kind"] != "compile"]
    return {"unique_div": len(nc), "unique_div_with_compile": len(sigs),
            "classes": len({s["coarse"] for s in nc}),
            "classes_with_compile": len({s["coarse"] for s in sigs})}


def cut_by_regex(sigs, n):
    """Contagens do run se ele tivesse parado depois de n regex."""
    return counts([s for s in sigs if s["i"] < n])


def cut_by_time(sigs, t):
    """Contagens do run se ele tivesse parado no instante t (segundos)."""
    return counts([s for s in sigs if s["t"] <= t])
