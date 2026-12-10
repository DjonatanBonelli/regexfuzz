"""M6: kappa de Cohen da triagem (humano x humano e humano x agente).

Lê findings/triagem_cega.csv (colunas rotulo_avaliador1 e rotulo_avaliador2, preenchidas
pelo grupo) e findings/triagem100.csv (rótulos do agente). Rótulos válidos: dialeto,
suspeita, harness, indeterminado. Linhas com célula vazia ficam de fora do par.
Grava results/processed/kappa.json. Enquanto a planilha não estiver preenchida, o
resultado é "pendente".

Uso:  python scripts/kappa.py
"""
import csv
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from regexfuzz.stats import cohen_kappa  # noqa: E402

LABELS = {"dialeto", "suspeita", "harness", "indeterminado"}


def compute(blind_rows, agent):
    h1 = {r["id"]: r.get("rotulo_avaliador1", "").strip().lower() for r in blind_rows}
    h2 = {r["id"]: r.get("rotulo_avaliador2", "").strip().lower() for r in blind_rows}
    ids = sorted(h1)
    bad = sorted({x for d in (h1, h2) for x in d.values() if x and x not in LABELS})
    out = {"labels": sorted(LABELS), "invalid_labels": bad}
    pairs = {"humano1_x_humano2": (h1, h2), "humano1_x_agente": (h1, agent), "humano2_x_agente": (h2, agent)}
    for name, (a, b) in pairs.items():
        k, n, po = cohen_kappa([a.get(i, "") for i in ids], [b.get(i, "") for i in ids])
        out[name] = {"kappa": None if k != k else round(k, 3), "n": n,
                     "concordancia": None if po != po else round(po, 3)}
    out["status"] = "pendente" if out["humano1_x_humano2"]["n"] == 0 else "calculado"
    return out


def main():
    blind = list(csv.DictReader(open(os.path.join(ROOT, "findings", "triagem_cega.csv"))))
    agent = {r["id"]: r["rotulo"].strip().lower()
             for r in csv.DictReader(open(os.path.join(ROOT, "findings", "triagem100.csv")))}
    out = compute(blind, agent)
    os.makedirs(os.path.join(ROOT, "results", "processed"), exist_ok=True)
    with open(os.path.join(ROOT, "results", "processed", "kappa.json"), "w") as f:
        json.dump(out, f, indent=1, ensure_ascii=False)
    print(json.dumps(out, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
