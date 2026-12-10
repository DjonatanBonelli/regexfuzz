"""Wilson, kappa de Cohen, Â12 e Holm."""
import math

import pytest

from regexfuzz.stats import a12, cohen_kappa, holm, wilson


def test_wilson_known_values():
    # valores de referência (Newcombe 1998, tabela I): 81/263 -> 0,2553 a 0,3662
    p, lo, hi = wilson(81, 263)
    assert p == pytest.approx(81 / 263)
    assert lo == pytest.approx(0.2553, abs=5e-4) and hi == pytest.approx(0.3662, abs=5e-4)
    # 0/10 não dá intervalo degenerado: limite superior ~0,2775
    _, lo, hi = wilson(0, 10)
    assert lo == 0 and hi == pytest.approx(0.2775, abs=5e-4)
    _, lo, hi = wilson(10, 10)
    assert hi == pytest.approx(1.0) and lo == pytest.approx(0.7225, abs=5e-4)


def test_wilson_empty():
    p, lo, hi = wilson(0, 0)
    assert math.isnan(p) and (lo, hi) == (0.0, 1.0)


def test_kappa_textbook_example():
    # Exemplo clássico: 50 itens, sim/não; a: 20 sim-sim, 5 sim-não, 10 não-sim, 15 não-não
    a = ["s"] * 25 + ["n"] * 25
    b = ["s"] * 20 + ["n"] * 5 + ["s"] * 10 + ["n"] * 15
    k, n, po = cohen_kappa(a, b)
    assert n == 50 and po == pytest.approx(0.7)
    assert k == pytest.approx(0.4)


def test_kappa_perfect_and_chance():
    assert cohen_kappa(list("aabb"), list("aabb"))[0] == pytest.approx(1.0)
    assert cohen_kappa(list("abab"), list("aabb"))[0] == pytest.approx(0.0)


def test_kappa_ignores_blank_cells():
    k, n, _ = cohen_kappa(["a", "", "b", "a"], ["a", "b", "", "a"])
    assert n == 2


def test_a12_and_holm():
    assert a12([3, 4], [1, 2]) == 1.0
    assert a12([1, 2], [1, 2]) == 0.5
    assert holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])


def test_kappa_script_pending_and_filled():
    import importlib.util
    import os
    spec = importlib.util.spec_from_file_location(
        "kappa", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "kappa.py"))
    kmod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kmod)
    agent = {"T1": "dialeto", "T2": "suspeita", "T3": "dialeto", "T4": "dialeto"}
    empty = [{"id": i, "rotulo_avaliador1": "", "rotulo_avaliador2": ""} for i in agent]
    assert kmod.compute(empty, agent)["status"] == "pendente"
    filled = [{"id": "T1", "rotulo_avaliador1": "dialeto", "rotulo_avaliador2": "dialeto"},
              {"id": "T2", "rotulo_avaliador1": "suspeita", "rotulo_avaliador2": "Suspeita "},
              {"id": "T3", "rotulo_avaliador1": "dialeto", "rotulo_avaliador2": "suspeita"},
              {"id": "T4", "rotulo_avaliador1": "dialeto", "rotulo_avaliador2": "dialeto"}]
    out = kmod.compute(filled, agent)
    assert out["status"] == "calculado"
    assert out["humano1_x_agente"]["kappa"] == 1.0
    assert out["humano1_x_humano2"]["n"] == 4 and out["humano1_x_humano2"]["kappa"] == 0.5
