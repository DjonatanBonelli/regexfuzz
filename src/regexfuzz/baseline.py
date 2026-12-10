"""Baseline aleatório: sequência de caracteres e metacaracteres, sem gramática.

O comprimento é sorteado da distribuição de comprimentos do gerador por
gramática (mesmo tamanho médio, E5).
"""
import random

from . import grammar

CHARS = list("abcA_ -") + list("()[]{}|*+?.^$\\") + list("0123,:=!<>P")
_LENGTHS = None


def grammar_lengths(n=2000, seed=12345):
    global _LENGTHS
    if _LENGTHS is None:
        rng = random.Random(seed)
        _LENGTHS = [len(grammar.generate(rng)[1]) for _ in range(n)]
    return _LENGTHS


def generate(rng):
    n = rng.choice(grammar_lengths())
    return "".join(rng.choice(CHARS) for _ in range(n))
