"""Estatística usada nas análises: Â12, Holm, intervalo de Wilson e kappa de Cohen."""
import math


def a12(x, y):
    """Vargha-Delaney Â12: P(X > Y) + 0,5 P(X = Y)."""
    gt = sum(1 for i in x for j in y if i > j)
    eq = sum(1 for i in x for j in y if i == j)
    return (gt + 0.5 * eq) / (len(x) * len(y))


def holm(ps):
    """p-valores ajustados por Holm-Bonferroni, na ordem de entrada."""
    order = sorted(range(len(ps)), key=lambda i: ps[i])
    adj, m, running = [0.0] * len(ps), len(ps), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * ps[i]))
        adj[i] = running
    return adj


def wilson(k, n, z=1.959963984540054):
    """Intervalo de Wilson (95% por padrão) para a proporção k/n. Devolve (p, inf, sup)."""
    if n == 0:
        return (float("nan"), 0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (p, max(0.0, centre - half), min(1.0, centre + half))


def cohen_kappa(a, b):
    """Kappa de Cohen para dois avaliadores (listas de rótulos do mesmo tamanho).

    Pares em que algum rótulo está vazio são descartados. Devolve (kappa, n, concordância).
    """
    pairs = [(x.strip(), y.strip()) for x, y in zip(a, b) if x and y and x.strip() and y.strip()]
    n = len(pairs)
    if n == 0:
        return (float("nan"), 0, float("nan"))
    po = sum(1 for x, y in pairs if x == y) / n
    labels = {x for p in pairs for x in p}
    pe = sum((sum(1 for x, _ in pairs if x == lab) / n) * (sum(1 for _, y in pairs if y == lab) / n)
             for lab in labels)
    if pe == 1:
        return (1.0 if po == 1 else float("nan"), n, po)
    return ((po - pe) / (1 - pe), n, po)
