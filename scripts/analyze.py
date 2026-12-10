"""Gera todas as tabelas, estatísticas e figuras a partir de results/raw/ e findings/.

Saídas em results/processed/ (CSV + numbers.json) e results/figures/ (PNG).
Cada seção roda só se os arquivos brutos dela existirem:
  RQ1 e M2   results/raw/[abc]_r*.json (campanha)
  M3         results/raw/[bc]_r*_divs.jsonl (campo i de cada assinatura)
  M4         results/raw/coverage/*.json (scripts/coverage_runs.py)
  M5         results/raw/causes.jsonl (scripts/causes.py)
  RQ2        *_divs.jsonl, c_r*_mr.jsonl, mr_sanity.json, findings/triagem100.csv
  RQ3        results/raw/ddmin.jsonl (scripts/reduce.py)
  M1         results/raw/m1/ (scripts/run_mutants.py)
  piloto     results/pilot_fase2/p3 e p6 (escolha do paralelismo)
"""
import csv
import glob
import json
import os
import sys
from itertools import combinations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.stats import mannwhitneyu, wilcoxon  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
from regexfuzz import ENGINES  # noqa: E402
from regexfuzz.cuts import cut_by_regex, cut_by_time  # noqa: E402
from regexfuzz.engines import ALL_FEATURES  # noqa: E402
from regexfuzz.oracles import RELATIONS  # noqa: E402
from regexfuzz.stats import a12, holm, wilson  # noqa: E402

RAW = os.path.join(ROOT, "results", "raw")
PROC = os.path.join(ROOT, "results", "processed")
FIG = os.path.join(ROOT, "results", "figures")
FIND = os.path.join(ROOT, "findings")

CFG_NAME = {"a": "(a) baseline", "b": "(b) gramática", "c": "(c) gram. + metam."}
COLORS = {"a": "#257de0", "b": "#f47230", "c": "#00b894"}
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
REL_NAME = {"alt_swap": "r|s ≡ s|r", "star_star": "(?:r*)* ≡ r*", "opt_alt": "r? ≡ (?:r|)",
            "rep_unroll": "r{n} ≡ rr…r", "class_alt": "[ab] ≡ (?:a|b)"}
plt.rcParams.update({
    "font.size": 15, "axes.titlesize": 17, "axes.labelsize": 15, "xtick.labelsize": 14,
    "ytick.labelsize": 14, "legend.fontsize": 13, "axes.edgecolor": TEXT2,
    "axes.labelcolor": TEXT, "xtick.color": TEXT2, "ytick.color": TEXT2, "text.color": TEXT,
    "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 100,
    "savefig.dpi": 200, "savefig.bbox": "tight", "axes.grid": True, "grid.color": GRID,
    "axes.axisbelow": True,
})


def r4(x):
    return None if x is None or x != x else round(float(x), 4)


def save(fig, name):
    fig.savefig(os.path.join(FIG, name))
    plt.close(fig)


def compare(df, metric, groups="abc", col="config"):
    """Mann-Whitney bilateral (Holm entre os pares) e Â12 para uma métrica."""
    pairs = list(combinations(groups, 2))
    res = []
    for x, y in pairs:
        X = df[df[col] == x][metric].dropna().tolist()
        Y = df[df[col] == y][metric].dropna().tolist()
        if not X or not Y:
            continue
        p = mannwhitneyu(X, Y, alternative="two-sided").pvalue if len(set(X + Y)) > 1 else 1.0
        res.append((x, y, p, a12(X, Y)))
    adj = holm([r[2] for r in res])
    return [{"metric": metric, "x": x, "y": y, "p": round(p, 5), "p_holm": round(pa, 5),
             "A12_x_gt_y": round(a, 3)} for (x, y, p, a), pa in zip(res, adj)]


def summary(df, metrics, by="config"):
    rows = []
    for c, g in df.groupby(by):
        row = {by: c, "n": len(g)}
        for m in metrics:
            v = g[m].dropna()
            row[f"{m}_median"] = r4(v.median())
            row[f"{m}_q1"] = r4(v.quantile(0.25))
            row[f"{m}_q3"] = r4(v.quantile(0.75))
        rows.append(row)
    return rows


def boxpanel(ax, data, labels, colors, ylabel=None, title=None):
    bp = ax.boxplot(data, patch_artist=True, widths=0.5, showfliers=False,
                    medianprops={"color": TEXT, "lw": 2})
    for patch, col in zip(bp["boxes"], colors):
        patch.set_facecolor(col)
        patch.set_alpha(0.85)
    for i, ys in enumerate(data):
        ys = np.asarray(ys)
        ax.scatter(np.full(len(ys), i + 1) + np.linspace(-0.1, 0.1, len(ys)), ys, s=34, color=TEXT,
                   zorder=3, edgecolor="white", linewidth=1)
    ax.set_xticks(range(1, len(labels) + 1), labels)
    if ylabel:
        ax.set_ylabel(ylabel)
    if title:
        ax.set_title(title)
    ax.set_ylim(bottom=0)


# --------------------------------------------------------------------------
# Campanha: RQ1 e M2
# --------------------------------------------------------------------------
def load_runs():
    rows = []
    for path in sorted(glob.glob(os.path.join(RAW, "[abc]_r*.json"))):
        s = json.load(open(path))
        run = os.path.basename(path)[:-5]
        rows.append({
            "run": run, "config": s["config"], "rep": int(run.split("_r")[1]), "seed": s["seed"],
            "batch": s.get("batch"), "elapsed_s": s["elapsed"], "n_regex": s["n_regex"],
            "n_exec": s["n_exec"], "exec_per_s": s["exec_per_s"],
            "regex_per_s": s.get("regex_per_s", s["n_regex"] / s["elapsed"]),
            "cpu_s": (s["cpu_s"]["self"] + s["cpu_s"]["workers"]) if "cpu_s" in s else None,
            "valid_any_rate": s["n_valid_any"] / s["n_regex"],
            "valid_all_rate": s["n_valid_all"] / s["n_regex"],
            "coverage": len(set(s["coverage"]) & set(ALL_FEATURES)),
            "unique_div": s["unique_div"], "unique_div_with_compile": s["unique_div_with_compile"],
            "unique_compile": s["unique_div_with_compile"] - s["unique_div"],
            "unique_coarse": s["unique_coarse"],
            "unique_coarse_with_compile": s["unique_coarse_with_compile"],
            "raw_compile": s["raw_div"]["compile"],
            "raw_match_span_groups": s["raw_div"]["match"] + s["raw_div"]["span"] + s["raw_div"]["groups"],
            "t_first_div": s["t_first_div"], "timeouts": s["timeouts"],
            "harness_timeouts": s.get("harness_timeouts", 0), "rterr": s["rterr"],
            "mr_variants": sum(s["mr_applied"].values()), "mr_exec": s["mr_exec"],
            "mr_fail_raw": s["mr_fail_raw"], "mr_fail_only_raw": s["mr_fail_only_raw"],
            "mr_unique": s["mr_unique"], "mr_unique_only": s["mr_unique_only"],
            **{f"valid_{e}": s["valid"][e] / max(1, s["supported"][e]) for e in ENGINES},
        })
    return pd.DataFrame(rows)


def rq1(df, numbers):
    metrics = ["unique_div", "unique_div_with_compile", "unique_coarse", "unique_coarse_with_compile",
               "coverage", "valid_any_rate", "valid_all_rate", "exec_per_s", "regex_per_s", "n_regex",
               "t_first_div", "mr_unique"]
    summ = summary(df, metrics)
    pd.DataFrame(summ).to_csv(os.path.join(PROC, "rq1_summary.csv"), index=False)
    stats = []
    for m in ["unique_div", "unique_div_with_compile", "unique_coarse", "unique_coarse_with_compile",
              "coverage", "valid_any_rate"]:
        stats += compare(df, m)
    pd.DataFrame(stats).to_csv(os.path.join(PROC, "rq1_stats.csv"), index=False)
    reps = int(df.groupby("config").size().min())
    minutes = round(float(df.elapsed_s.median()) / 60)
    numbers["rq1"] = {"summary": summ, "stats": stats, "reps_per_config": reps, "minutes": minutes}

    fig, axes = plt.subplots(1, 2, figsize=(13, 5.5))
    for ax, m, title in [(axes[0], "unique_div", "Sem divergências de compilação"),
                         (axes[1], "unique_div_with_compile", "Com divergências de compilação")]:
        boxpanel(ax, [df[df.config == c][m].values for c in "abc"],
                 [CFG_NAME[c].replace(") ", ")\n") for c in "abc"], [COLORS[c] for c in "abc"], title=title)
    axes[0].set_ylabel("assinaturas únicas por run")
    fig.suptitle(f"RQ1: divergências únicas em {minutes} min ({reps} repetições)", fontsize=18, y=1.02)
    save(fig, "fig1_rq1_unicas.png")

    fig, ax = plt.subplots(figsize=(10, 5.5))
    tmax = 0
    for c in "abc":
        series = [{t[0]: t[1] for t in json.load(open(os.path.join(RAW, f"{r}.json")))["timeline"]}
                  for r in df[df.config == c].run]
        ts = sorted(set.intersection(*[set(s) for s in series]))
        med = [np.median([s[t] for s in series]) for t in ts]
        q1 = [np.percentile([s[t] for s in series], 25) for t in ts]
        q3 = [np.percentile([s[t] for s in series], 75) for t in ts]
        x = np.array(ts) / 60
        ax.fill_between(x, q1, q3, color=COLORS[c], alpha=0.18, lw=0)
        ax.plot(x, med, lw=2.5, color=COLORS[c], label=CFG_NAME[c])
        ax.annotate(CFG_NAME[c], (x[-1], med[-1]), xytext=(6, 0), textcoords="offset points",
                    va="center", fontsize=13, color=TEXT)
        tmax = max(tmax, x[-1])
    ax.set_xlabel("tempo (min)")
    ax.set_ylabel("assinaturas únicas (mediana e IQR)")
    ax.set_title("Divergências únicas ao longo do tempo (sem compilação)")
    ax.set_xlim(0, tmax * 1.3)
    ax.set_ylim(bottom=0)
    save(fig, "fig5_tempo.png")


def throughput(df, numbers):
    """M2: vazão por run e variação entre lotes."""
    if df.batch.isna().all():
        return
    rows = []
    for c, g in df.groupby("config"):
        v = g.exec_per_s
        rows.append({"config": c, "exec_per_s_median": r4(v.median()), "exec_per_s_min": r4(v.min()),
                     "exec_per_s_max": r4(v.max()), "cv": r4(v.std(ddof=1) / v.mean()),
                     "regex_per_s_median": r4(g.regex_per_s.median()),
                     "cpu_s_median": r4(g.cpu_s.median()) if g.cpu_s.notna().any() else None})
    pd.DataFrame(rows).to_csv(os.path.join(PROC, "m2_vazao.csv"), index=False)
    piv = df.pivot_table(index="batch", columns="config", values="exec_per_s")
    piv.to_csv(os.path.join(PROC, "m2_vazao_por_lote.csv"))
    # razão de vazão (b/c e a/b) dentro de cada lote: estável se a contenção é a mesma
    ratio = (piv["b"] / piv["c"]) if {"b", "c"} <= set(piv.columns) else None
    numbers["m2"] = {"by_config": rows, "batches": int(df.batch.nunique()),
                     "per_batch": int(df.groupby("batch").size().max()),
                     "ratio_b_over_c_by_batch": None if ratio is None else [r4(x) for x in ratio.values],
                     "ratio_b_over_c_cv": None if ratio is None else r4(ratio.std(ddof=1) / ratio.mean())}
    mon = os.path.join(RAW, "monitor.csv")
    if os.path.exists(mon):
        m = pd.read_csv(mon)
        numbers["m2"]["monitor"] = {"mem_available_mb_min": int(m.mem_available_mb.min()),
                                    "mem_available_mb_median": r4(m.mem_available_mb.median()),
                                    "cpu_busy_pct_median": r4(m.cpu_busy_pct.median()),
                                    "load1_median": r4(m.load1.median())}
    fig, ax = plt.subplots(figsize=(10, 5))
    for c in "abc":
        if c in piv:
            ax.plot(piv.index, piv[c], marker="o", ms=8, lw=2, color=COLORS[c], label=CFG_NAME[c])
    ax.set_xlabel("lote (as três configurações rodam juntas em cada lote)")
    ax.set_ylabel("execuções por segundo")
    ax.set_xticks(piv.index)
    ax.set_ylim(bottom=0)
    ax.legend(frameon=False, ncol=3, loc="lower center", bbox_to_anchor=(0.5, 1.0))
    ax.set_title("M2: vazão por run em cada lote", pad=40)
    save(fig, "fig6_vazao_lotes.png")


def pilot_parallel(numbers):
    rows = []
    for k in ("p3", "p6"):
        runs = sorted(glob.glob(os.path.join(ROOT, "results", "pilot_fase2", k, "[abc]_r*.json")))
        if not runs:
            continue
        mon = pd.read_csv(os.path.join(ROOT, "results", "pilot_fase2", k, "monitor.csv"))
        tot = {c: 0 for c in "abc"}
        cpu = 0.0
        for r in runs:
            s = json.load(open(r))
            tot[s["config"]] += s["n_regex"]
            cpu += s["cpu_s"]["self"] + s["cpu_s"]["workers"]
        rows.append({"processos": len(runs), "duracao_s": json.load(open(runs[0]))["duration"],
                     **{f"regex_{c}": tot[c] for c in "abc"}, "cpu_s_total": round(cpu, 1),
                     "cpu_ocupada_pct_mediana": r4(mon.cpu_busy_pct.median()),
                     "ram_disponivel_mb_min": int(mon.mem_available_mb.min())})
    if rows:
        pd.DataFrame(rows).to_csv(os.path.join(PROC, "piloto_paralelismo.csv"), index=False)
        numbers["pilot_parallel"] = rows


# --------------------------------------------------------------------------
# M3: mesmo número de regex, (b) contra (c)
# --------------------------------------------------------------------------
def load_sigs(run):
    out = []
    for line in open(os.path.join(RAW, f"{run}_divs.jsonl")):
        d = json.loads(line)
        out.append({"i": d["i"], "t": d["t"], "kind": d["kind"], "coarse": d["coarse"]})
    return out


def m3(df, numbers):
    if not os.path.exists(os.path.join(RAW, "b_r1_divs.jsonl")) or "i" not in json.loads(
            open(os.path.join(RAW, "b_r1_divs.jsonl")).readline()):
        return
    rows = []
    for rep in sorted(df.rep.unique()):
        try:
            b = df[(df.config == "b") & (df.rep == rep)].iloc[0]
            c = df[(df.config == "c") & (df.rep == rep)].iloc[0]
        except IndexError:
            continue
        bs = load_sigs(b.run)
        n_c = int(c.n_regex)
        rows.append({"rep": rep, "config": "b", "corte": "tempo", "n_regex": int(b.n_regex),
                     **cut_by_time(bs, 10 ** 9)})
        rows.append({"rep": rep, "config": "b", "corte": "n_regex", "n_regex": n_c, **cut_by_regex(bs, n_c)})
        cs = load_sigs(c.run)
        full_c = cut_by_time(cs, 10 ** 9)
        mr = int(c.mr_unique)
        for corte in ("tempo", "n_regex"):
            rows.append({"rep": rep, "config": "c", "corte": corte, "n_regex": n_c, **full_c, "mr_unique": mr})
        rows.append({"rep": rep, "config": "b", "corte": "n_regex_metade", "n_regex": n_c // 2,
                     **cut_by_regex(bs, n_c // 2)})
        rows.append({"rep": rep, "config": "c", "corte": "n_regex_metade", "n_regex": n_c // 2,
                     **cut_by_regex(cs, n_c // 2)})
    d = pd.DataFrame(rows)
    d.to_csv(os.path.join(PROC, "m3_mesmo_n.csv"), index=False)
    res = {"pairs": int(d.rep.nunique())}
    stats = []
    for corte in ("tempo", "n_regex"):
        dd = d[d.corte == corte]
        res[corte] = summary(dd, ["unique_div", "unique_div_with_compile", "classes", "classes_with_compile",
                                  "n_regex"])
        for m in ["unique_div", "unique_div_with_compile", "classes", "classes_with_compile"]:
            for st in compare(dd, m, groups="bc"):
                bb = dd[dd.config == "b"].sort_values("rep")[m].values
                cc = dd[dd.config == "c"].sort_values("rep")[m].values
                st["p_wilcoxon_pareado"] = round(float(wilcoxon(bb, cc).pvalue), 5) if np.any(bb != cc) else 1.0
                st["corte"] = corte
                stats.append(st)
    pd.DataFrame(stats).to_csv(os.path.join(PROC, "m3_stats.csv"), index=False)
    res["stats"] = stats
    res["c_mr_unique_median"] = r4(d[(d.config == "c") & (d.corte == "tempo")].mr_unique.median())
    numbers["m3"] = res

    fig, axes = plt.subplots(1, 2, figsize=(13, 5.5), sharey=True)
    for ax, corte, title in [(axes[0], "tempo", "Mesmo tempo (run inteiro)"),
                             (axes[1], "n_regex", "Mesmo número de regex\n(b cortado no N do c pareado)")]:
        dd = d[d.corte == corte]
        boxpanel(ax, [dd[dd.config == c].unique_div.values for c in "bc"],
                 [CFG_NAME[c].replace(") ", ")\n") for c in "bc"], [COLORS[c] for c in "bc"], title=title)
    axes[0].set_ylabel("assinaturas únicas (sem compilação)")
    fig.suptitle("M3: custo (vazão) contra efeito (capacidade de achar)", fontsize=18, y=1.04)
    save(fig, "fig7_m3_mesmo_n.png")


# --------------------------------------------------------------------------
# M4: cobertura de código
# --------------------------------------------------------------------------
GROUPS = {"re (_parser + _compiler)": ["_parser.py", "_compiler.py"], "regex (_regex_core)": ["_regex_core.py"]}


def m4(numbers):
    files = sorted(glob.glob(os.path.join(RAW, "coverage", "[abc]_r*.json")))
    if not files:
        return
    rows = []
    for f in files:
        d = json.load(open(f))
        run = os.path.basename(f)[:-5].replace("_var", "")
        for cp in d["checkpoints"]:
            for g, fns in GROUPS.items():
                L = sum(cp["files"][x]["lines"] for x in fns)
                LT = sum(cp["files"][x]["lines_total"] for x in fns)
                B = sum(cp["files"][x]["branches"] for x in fns)
                BT = sum(cp["files"][x]["branches_total"] for x in fns)
                rows.append({"run": run, "config": run[0], "variantes": d["with_variants"], "n": cp["n"],
                             "n_total": d["n_regex"], "n_comum": d["n_common"], "unicas": cp["unique"],
                             "grupo": g, "linhas": L, "linhas_total": LT, "ramos": B, "ramos_total": BT,
                             "linhas_pct": 100 * L / LT, "ramos_pct": 100 * B / BT})
    d = pd.DataFrame(rows)
    d.to_csv(os.path.join(PROC, "m4_cobertura_curvas.csv"), index=False)
    base = d[~d.variantes]
    res = {"n_comum": int(base.n_comum.iloc[0])}
    final_rows, stats = [], []
    for ponto, sel in (("n_comum", base[base.n == base.n_comum]), ("total", base[base.n == base.n_total])):
        for g in GROUPS:
            dd = sel[sel.grupo == g]
            for r in summary(dd, ["ramos_pct", "linhas_pct", "ramos", "n"]):
                final_rows.append({"ponto": ponto, "grupo": g, **r})
            for m in ("ramos_pct", "linhas_pct"):
                for st in compare(dd, m):
                    stats.append({"ponto": ponto, "grupo": g, **st})
    var = d[d.variantes & (d.n == d.n_total)]
    for g in GROUPS:
        dd = var[var.grupo == g]
        if len(dd):
            for r in summary(dd, ["ramos_pct", "linhas_pct", "ramos", "n"]):
                final_rows.append({"ponto": "total_com_variantes", "grupo": g, **r})
    pd.DataFrame(final_rows).to_csv(os.path.join(PROC, "m4_cobertura_final.csv"), index=False)
    pd.DataFrame(stats).to_csv(os.path.join(PROC, "m4_stats.csv"), index=False)
    res["final"] = final_rows
    res["stats"] = stats
    numbers["m4"] = res

    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5))
    for ax, g in zip(axes, GROUPS):
        dd = base[base.grupo == g]
        for c in "abc":
            dc = dd[dd.config == c]
            if dc.empty:
                continue
            grid = sorted(set.intersection(*[set(x.n) for _, x in dc.groupby("run")]))
            med = [dc[dc.n == n].ramos_pct.median() for n in grid]
            ax.plot(grid, med, lw=2.5, marker="o", ms=5, color=COLORS[c], label=CFG_NAME[c])
            fin = dc[dc.n == dc.n_total]
            ax.scatter(fin.n, fin.ramos_pct, s=22, color=COLORS[c], alpha=0.6, zorder=3)
        ax.axvline(res["n_comum"], color=TEXT2, ls="--", lw=1.2)
        ax.text(res["n_comum"], ax.get_ylim()[0], " N comum", color=TEXT2, fontsize=12, va="bottom")
        ax.set_xscale("log")
        ax.set_xlabel("regex compiladas (escala log)")
        ax.set_title(g)
    axes[0].set_ylabel("cobertura de ramos (%)")
    axes[0].legend(frameon=False, loc="lower right")
    fig.suptitle("M4: cobertura de ramos × número de regex (mediana; pontos = total de cada run)",
                 fontsize=17, y=1.03)
    save(fig, "fig8_cobertura.png")


# --------------------------------------------------------------------------
# M5: causas distintas
# --------------------------------------------------------------------------
def m5(df, numbers):
    """Causas distintas por run: (1) regex mínima normalizada (plano original);
    (2) causa rotulada pelas regras de classify_causes.py (validadas na amostra de 100)."""
    path = os.path.join(RAW, "causes_labeled.jsonl")
    if not os.path.exists(path):
        return
    ok = [json.loads(line) for line in open(path)]
    total = sum(1 for _ in open(os.path.join(RAW, "causes.jsonl")))
    rows = []
    for run, g in pd.DataFrame(ok).groupby("run"):
        nc = g[g.kind != "compile"]
        rows.append({"run": run, "config": run[0], "reducoes": len(g), "reducoes_sem_compilacao": len(nc),
                     "causas_texto": nc.norm.nunique(), "causas_texto_com_compilacao": g.norm.nunique(),
                     "causas": nc.causa_regra.nunique(), "causas_com_compilacao": g.causa_regra.nunique(),
                     "classes_reduzidas": nc.coarse.nunique()})
    d = pd.DataFrame(rows).merge(df[["run", "unique_div", "unique_coarse", "unique_div_with_compile",
                                     "unique_coarse_with_compile"]], on="run")
    d.to_csv(os.path.join(PROC, "m5_causas.csv"), index=False)
    pooled = {}
    for c in "abc":
        cc = [r for r in ok if r["config"] == c]
        nc = [r for r in cc if r["kind"] != "compile"]
        pooled[c] = {"causas": len({r["causa_regra"] for r in nc}),
                     "causas_com_compilacao": len({r["causa_regra"] for r in cc}),
                     "causas_texto": len({r["norm"] for r in nc}),
                     "suspeitas_ou_bugs": sorted({r["causa_regra"] for r in nc
                                                  if r["causa_regra"].startswith(("re:", "regex:", "PCRE2:", "classe negada",
                                                                                   "possessivo ou"))})}
    stats = []
    for m in ("causas", "causas_com_compilacao", "causas_texto"):
        stats += compare(d, m)
    pd.DataFrame(stats).to_csv(os.path.join(PROC, "m5_stats.csv"), index=False)
    agr = json.load(open(os.path.join(RAW, "causes_rules_agreement.json")))
    numbers["m5"] = {"reductions": total, "reproduced": len(ok),
                     "summary": summary(d, ["causas", "causas_com_compilacao", "causas_texto", "reducoes_sem_compilacao",
                                            "unique_div", "unique_coarse"]),
                     "pooled": pooled, "stats": stats,
                     "texto_igual_a_reducoes_pct": r4(100 * d.causas_texto.sum() / d.reducoes_sem_compilacao.sum()),
                     "rules_agreement": {"n": agr["n"], "agree": agr["concordam"]}}

    fig, axes = plt.subplots(1, 3, figsize=(15, 5.2))
    for ax, m, title in [(axes[0], "unique_div", "Assinaturas"), (axes[1], "unique_coarse", "Classes"),
                         (axes[2], "causas", "Causas rotuladas")]:
        boxpanel(ax, [d[d.config == c][m].values for c in "abc"], ["(a)", "(b)", "(c)"],
                 [COLORS[c] for c in "abc"], title=title)
    axes[0].set_ylabel("por run (sem compilação)")
    fig.suptitle("M5: a mesma comparação em três granularidades", fontsize=18, y=1.03)
    save(fig, "fig9_causas.png")


# --------------------------------------------------------------------------
# Validade das regex, RQ2, RQ3
# --------------------------------------------------------------------------
def validity(numbers, df):
    path = os.path.join(RAW, "validity.json")
    if not os.path.exists(path):
        return
    v = json.load(open(path))
    rows = []
    for gen, d in v.items():
        for e in ENGINES:
            c = d["counts"][e]
            rows.append({"generator": gen, "engine": e, "ok": c["ok"], "err": c["err"],
                         "unsupported": c["unsupported"], "valid_rate": d["valid_rate_supported"][e]})
    pd.DataFrame(rows).to_csv(os.path.join(PROC, "validity.csv"), index=False)
    numbers["validity"] = {g: {"mean_len": d["mean_len"], "valid_any": d["valid_any"],
                               "valid_rate": d["valid_rate_supported"]} for g, d in v.items()}
    fig, axes = plt.subplots(1, 2, figsize=(14, 5.5), gridspec_kw={"width_ratios": [2.2, 1]})
    ax = axes[0]
    x = np.arange(len(ENGINES))
    for k, (gen, label, color) in enumerate([("baseline", "baseline", COLORS["a"]),
                                             ("grammar", "gramática", COLORS["b"])]):
        vals = [v[gen]["valid_rate_supported"][e] * 100 for e in ENGINES]
        bars = ax.bar(x + (k - 0.5) * 0.38, vals, width=0.36, color=color, label=label)
        for b, val in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, val + 1.5, f"{val:.0f}", ha="center", fontsize=12)
    ax.set_xticks(x, ENGINES)
    ax.set_ylim(0, 112)
    ax.set_ylabel("% de regex que compilam")
    ax.set_title("Regex válidas por motor (1000 de cada gerador)")
    ax.legend(frameon=False, loc="upper left", ncol=2)
    ax = axes[1]
    cov = [df[df.config == c]["coverage"].median() for c in "abc"]
    bars = ax.bar(range(3), cov, color=[COLORS[c] for c in "abc"], width=0.6)
    for b, val in zip(bars, cov):
        ax.text(b.get_x() + b.get_width() / 2, val + 0.5, f"{val:.0f}/{len(ALL_FEATURES)}", ha="center", fontsize=13)
    ax.set_xticks(range(3), ["(a)", "(b)", "(c)"])
    ax.set_ylim(0, len(ALL_FEATURES) + 4)
    ax.set_title("Recursos cobertos (mediana)")
    save(fig, "fig2_validas_cobertura.png")


def rq2(df, numbers):
    by_sig = {}
    for path in sorted(glob.glob(os.path.join(RAW, "[abc]_r*_divs.jsonl"))):
        for line in open(path):
            d = json.loads(line)
            if d["sig"] not in by_sig:
                by_sig[d["sig"]] = (d["kind"], "+".join(d["minority"]))
    classes = {}
    for k in by_sig.values():
        classes[k] = classes.get(k, 0) + 1
    rows = [{"kind": k, "minority": m, "unique_signatures": n}
            for (k, m), n in sorted(classes.items(), key=lambda x: -x[1])]
    pd.DataFrame(rows).to_csv(os.path.join(PROC, "rq2_classes.csv"), index=False)
    numbers["rq2_pool"] = {"unique_signatures_all_runs": len(by_sig),
                           "unique_non_compile": sum(1 for k in by_sig.values() if k[0] != "compile"),
                           "coarse_classes": len(classes),
                           "coarse_classes_non_compile": sum(1 for k in classes if k[0] != "compile")}
    del by_sig

    mr_by = {}
    for path in sorted(glob.glob(os.path.join(RAW, "c_r*_mr.jsonl"))):
        for line in open(path):
            d = json.loads(line)
            mr_by.setdefault(d["sig"], d)
    c = df[df.config == "c"]
    numbers["rq2_mr"] = {
        "variants_total": int(c.mr_variants.sum()), "mr_exec_total": int(c.mr_exec.sum()),
        "fail_raw_total": int(c.mr_fail_raw.sum()), "fail_only_raw_total": int(c.mr_fail_only_raw.sum()),
        "unique_sigs_pooled": len(mr_by),
        "unique_only_pooled": sum(1 for d in mr_by.values() if d["only_count"] > 0),
        "fail_raw_median": float(c.mr_fail_raw.median()), "by_relation_engine": {}}
    for d in mr_by.values():
        k = f"{d['relation']}|{'+'.join(d['engines'])}"
        numbers["rq2_mr"]["by_relation_engine"][k] = numbers["rq2_mr"]["by_relation_engine"].get(k, 0) + 1
    with open(os.path.join(PROC, "rq2_mr_unique.jsonl"), "w") as f:
        for d in mr_by.values():
            f.write(json.dumps(d) + "\n")
    san = os.path.join(RAW, "mr_sanity.json")
    if os.path.exists(san):
        numbers["mr_sanity"] = {r: {"cases": v["cases"], "false_positives": v["false_positives"]}
                                for r, v in json.load(open(san)).items()}
    triage100(numbers)


LABELS = ["dialeto", "suspeita", "harness", "indeterminado"]
SHORT = {"PCRE2: auto-possessificação antes de grupo opcional possessivo (bug conhecido)":
         "PCRE2 #1100 (bug conhecido)", "classe negada que cobre tudo (regex)": "regex: [^\\s\\S] (X03)",
         "backref para grupo aberto ou não participante": "backref a grupo sem captura"}
LAB_COLOR = {"dialeto": "#257de0", "suspeita": "#ec4647", "harness": "#f2a600", "indeterminado": "#9a9a9a"}


def triage100(numbers):
    path = os.path.join(FIND, "triagem100.csv")
    if not os.path.exists(path):
        return
    tri = list(csv.DictReader(open(path)))
    n = len(tri)
    counts = {lab: sum(1 for t in tri if t["rotulo"] == lab) for lab in LABELS}
    props = {}
    for lab in LABELS:
        p, lo, hi = wilson(counts[lab], n)
        props[lab] = {"n": counts[lab], "p": r4(p), "wilson95": [r4(lo), r4(hi)]}
    pd.DataFrame([{"rotulo": lab, **{k: v for k, v in props[lab].items() if k != "wilson95"},
                   "ic95_inf": props[lab]["wilson95"][0], "ic95_sup": props[lab]["wilson95"][1]}
                  for lab in LABELS]).to_csv(os.path.join(PROC, "rq2_triagem100_proporcoes.csv"), index=False)
    causes = {}
    for t in tri:
        causes[(t["causa"], t["rotulo"])] = causes.get((t["causa"], t["rotulo"]), 0) + 1
    pd.DataFrame([{"causa": k[0], "rotulo": k[1], "n": v} for k, v in sorted(causes.items(), key=lambda x: -x[1])]
                 ).to_csv(os.path.join(PROC, "rq2_triagem100_causas.csv"), index=False)
    numbers["rq2_triage100"] = {"sample_size": n, "labels": props,
                                "suspeitas": [{k: t[k] for k in ("id", "motor", "regex_min", "string_min", "causa")}
                                              for t in tri if t["rotulo"] == "suspeita"]}
    tax = os.path.join(FIND, "taxonomia_classes.csv")
    if os.path.exists(tax):
        tx = list(csv.DictReader(open(tax)))
        numbers["rq2_taxonomia"] = {
            "classes": len({t["classe"] for t in tx}), "linhas": len(tx),
            "rotulos": {lab: sum(1 for t in tx if t["rotulo"] == lab) for lab in LABELS},
            "classes_com_suspeita": sorted({t["classe"] for t in tx if t["rotulo"] == "suspeita"})}
    kp = os.path.join(PROC, "kappa.json")
    if os.path.exists(kp):
        numbers["kappa"] = json.load(open(kp))

    items = sorted(causes.items(), key=lambda x: x[1])
    fig, ax = plt.subplots(figsize=(12, 0.5 * len(items) + 2))
    y = np.arange(len(items))
    ax.barh(y, [v for _, v in items], color=[LAB_COLOR[k[1]] for k, _ in items], height=0.65)
    for yi, (k, v) in zip(y, items):
        ax.text(v + 0.3, yi, str(v), va="center", fontsize=13)
    ax.set_yticks(y, [SHORT.get(k[0], k[0]) for k, _ in items])
    ax.set_xlabel("assinaturas na amostra")
    ax.grid(axis="y", visible=False)
    handles = [plt.Rectangle((0, 0), 1, 1, color=LAB_COLOR[lab]) for lab in LABELS if counts[lab]]
    ax.legend(handles, [f"{lab}: {counts[lab]} ({100 * props[lab]['p']:.0f}%, IC95% "
                        f"{100 * props[lab]['wilson95'][0]:.0f}–{100 * props[lab]['wilson95'][1]:.0f}%)"
                        for lab in LABELS if counts[lab]], frameon=False, loc="lower right")
    ax.set_title(f"RQ2: causa das divergências (amostra aleatória de {n}, sem compilação)")
    save(fig, "fig3_rq2_taxonomia.png")


def rq3(numbers):
    path = os.path.join(RAW, "ddmin.jsonl")
    if not os.path.exists(path):
        return
    recs = [json.loads(line) for line in open(path)]
    ok = [r for r in recs if r["reproduced"]]
    d = pd.DataFrame([{"sig": r["sig"], "kind": r["kind"], "regex_before": len(r["pattern"]),
                       "regex_after": len(r["min_pattern"]),
                       "string_before": len(r["string"]) if r["op"] else None,
                       "string_after": len(r["min_string"]) if r["op"] else None,
                       "tests": r["tests"], "seconds": r["seconds"]} for r in ok])
    d["regex_reduction"] = 1 - d.regex_after / d.regex_before
    d.to_csv(os.path.join(PROC, "rq3_ddmin.csv"), index=False)
    s = d.dropna(subset=["string_before"])
    s = s[s.string_before > 0]
    numbers["rq3"] = {
        "sampled": len(recs), "reproduced": len(ok),
        "regex_len_before_median": float(d.regex_before.median()),
        "regex_len_after_median": float(d.regex_after.median()),
        "regex_reduction_median": round(float(d.regex_reduction.median()), 3),
        "string_len_before_median": float(s.string_before.median()),
        "string_len_after_median": float(s.string_after.median()),
        "string_reduction_median": round(float((1 - s.string_after / s.string_before).median()), 3),
        "tests_median": float(d.tests.median()), "tests_q1": float(d.tests.quantile(0.25)),
        "tests_q3": float(d.tests.quantile(0.75)), "tests_max": int(d.tests.max()),
        "seconds_median": float(d.seconds.median()),
        "n_compile": int((d.kind == "compile").sum()), "n_match_span_groups": int((d.kind != "compile").sum())}
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.5))
    for ax, (b, a, title) in zip(axes, [("regex_before", "regex_after", "Regex (caracteres)"),
                                        ("string_before", "string_after", "String (caracteres)")]):
        dd = d.dropna(subset=[b])
        if b == "string_before":
            dd = dd[dd[b] > 0]
        for _, r in dd.iterrows():
            ax.plot([0, 1], [r[b], r[a]], color="#c9c9c9", lw=1, zorder=1)
        ax.scatter(np.zeros(len(dd)), dd[b], color=COLORS["a"], s=30, zorder=2, label="original")
        ax.scatter(np.ones(len(dd)), dd[a], color=COLORS["b"], s=30, zorder=2, label="mínima")
        ax.plot([0, 1], [dd[b].median(), dd[a].median()], color=TEXT, lw=3, zorder=3, label="mediana")
        ax.set_xticks([0, 1], ["original", "após ddmin"])
        ax.set_xlim(-0.4, 1.4)
        ax.set_ylim(bottom=0)
        ax.set_title(f"{title}: mediana {dd[b].median():.0f} → {dd[a].median():.0f}")
    axes[0].set_ylabel("tamanho")
    axes[0].legend(frameon=False, loc="upper right")
    fig.suptitle(f"RQ3: redução por ddmin ({len(d)} divergências, mediana de "
                 f"{d.tests.median():.0f} execuções cada)", fontsize=18, y=1.02)
    save(fig, "fig4_rq3_ddmin.png")


# --------------------------------------------------------------------------
# M1: mutantes
# --------------------------------------------------------------------------
ORACLES = [("diff", "diferencial"), ("mr", "metamórfico"), ("crash", "crash/erro")]


def m1_table(recs):
    """Contagens por oráculo e regiões do diagrama de Venn (D, M, C)."""
    n = len(recs)
    k = lambda f: sum(1 for r in recs if f(r["killed"]))  # noqa: E731
    D, Mm, C = (lambda x: x["diff"]), (lambda x: x["mr"]), (lambda x: x["crash"])
    row = {"n": n, "observaveis": sum(1 for r in recs if r["differs"]),
           "diferencial": k(D), "diferencial_mesmas_entradas": k(lambda x: x["diff"] or x["diff_var"]),
           "metamorfico": k(Mm), "crash": k(C), "qualquer": k(lambda x: D(x) or Mm(x) or C(x)),
           "so_diferencial": k(lambda x: D(x) and not Mm(x) and not C(x)),
           "so_metamorfico": k(lambda x: Mm(x) and not D(x) and not C(x)),
           "so_crash": k(lambda x: C(x) and not D(x) and not Mm(x)),
           "D_e_M_sem_C": k(lambda x: D(x) and Mm(x) and not C(x)),
           "D_e_C_sem_M": k(lambda x: D(x) and C(x) and not Mm(x)),
           "M_e_C_sem_D": k(lambda x: Mm(x) and C(x) and not D(x)),
           "D_M_C": k(lambda x: D(x) and Mm(x) and C(x)),
           "nenhum": k(lambda x: not (D(x) or Mm(x) or C(x))),
           "nenhum_mas_observavel": sum(1 for r in recs if r["differs"] and not any(
               r["killed"][o] for o in ("diff", "mr", "crash")))}
    row["M_sem_D"] = k(lambda x: Mm(x) and not D(x))
    row["M_sem_D_mesmas_entradas"] = k(lambda x: Mm(x) and not (x["diff"] or x["diff_var"]))
    row["D_sem_M"] = k(lambda x: D(x) and not Mm(x))
    for rel in RELATIONS:
        row[f"rel_{rel}"] = sum(1 for r in recs if r["mr_by_relation"].get(rel))
    return row


def m1(numbers):
    path = os.path.join(RAW, "m1", "mutants.jsonl")
    if not os.path.exists(path):
        return
    allr = [json.loads(line) for line in open(path)]
    recs = [r for r in allr if "killed" in r]
    sites = json.load(open(os.path.join(RAW, "m1", "sites.json")))
    rows = []
    for eng in ("re", "regex", "todos"):
        er = [r for r in recs if eng == "todos" or r["engine"] == eng]
        for grp, f in (("total", lambda r: True), ("triviais", lambda r: r["trivial"]),
                       ("sutis", lambda r: not r["trivial"]),
                       ("sutis_observaveis", lambda r: not r["trivial"] and r["differs"])):
            rows.append({"motor": eng, "grupo": grp, **m1_table([r for r in er if f(r)])})
    t = pd.DataFrame(rows)
    t.to_csv(os.path.join(PROC, "m1_revocacao.csv"), index=False)
    ops = []
    for (eng, op), g in pd.DataFrame([{"engine": r["engine"], "op": r["op"], "trivial": r["trivial"],
                                        "differs": r["differs"], **r["killed"]} for r in recs]).groupby(["engine", "op"]):
        ops.append({"motor": eng, "operador": op, "n": len(g), "triviais": int(g.trivial.sum()),
                    "observaveis": int(g.differs.sum()), "diferencial": int(g["diff"].sum()),
                    "metamorfico": int(g.mr.sum()), "crash": int(g.crash.sum())})
    pd.DataFrame(ops).to_csv(os.path.join(PROC, "m1_por_operador.csv"), index=False)
    ident = os.path.join(RAW, "m1", "identity.json")
    numbers["m1"] = {"evaluated": len(recs), "harness_errors": len(allr) - len(recs),
                     "aborted": sum(1 for r in recs if r.get("aborted")),
                     "sites": sites["sites"], "corpus_n": sites["corpus_n"], "n_variants": sites["n_variants"],
                     "variants_by_relation": sites["variants_by_relation"],
                     "table": rows, "by_operator": ops,
                     "identity": json.load(open(ident)) if os.path.exists(ident) else None}

    fig, axes = plt.subplots(1, 2, figsize=(15, 6), gridspec_kw={"width_ratios": [1.25, 1], "wspace": 0.55})
    ax = axes[0]
    cats = [("diferencial", "diferencial"), ("metamorfico", "metamórfico"), ("crash", "crash/erro"),
            ("qualquer", "qualquer um")]
    tt = t[t.motor == "todos"].set_index("grupo")
    groups = [("triviais", "#9a9a9a", "triviais"), ("sutis", COLORS["c"], "sutis"),
              ("sutis_observaveis", COLORS["a"], "sutis observáveis")]
    y = np.arange(len(cats))
    for k, (g, col, lab) in enumerate(groups):
        n = tt.loc[g, "n"]
        vals = [100 * tt.loc[g, c] / n if n else 0 for c, _ in cats]
        bars = ax.barh(y + (1 - k) * 0.27, vals, height=0.25, color=col, label=f"{lab} (n={n})")
        for b, v, (c, _) in zip(bars, vals, cats):
            ax.text(v + 1, b.get_y() + b.get_height() / 2, f"{tt.loc[g, c]} ({v:.0f}%)", va="center", fontsize=11)
    ax.set_yticks(y, [lab for _, lab in cats])
    ax.invert_yaxis()
    ax.set_xlim(0, 118)
    ax.set_xlabel("% de mutantes mortos")
    ax.grid(axis="y", visible=False)
    ax.legend(frameon=False, loc="lower center", bbox_to_anchor=(0.5, -0.32), ncol=3, fontsize=12)
    ax.set_title("Mutantes mortos por oráculo")
    ax = axes[1]
    s = tt.loc["sutis"]
    vals = [s[f"rel_{r}"] for r in RELATIONS]
    yy = np.arange(len(RELATIONS))
    ax.barh(yy, vals, color=COLORS["c"], height=0.6)
    for yi, v in zip(yy, vals):
        ax.text(v + 0.3, yi, f"{v} ({100 * v / max(1, s['n']):.0f}%)", va="center", fontsize=12)
    ax.set_yticks(yy, [REL_NAME[r] for r in RELATIONS])
    ax.invert_yaxis()
    ax.set_xlim(0, max(vals + [1]) * 1.45)
    ax.set_xlabel(f"mutantes sutis mortos (de {s['n']})")
    ax.grid(axis="y", visible=False)
    ax.set_title("Metamórfico: por relação")
    fig.suptitle(f"M1: revocação dos oráculos em {len(recs)} mutantes (re e regex)", fontsize=18, y=1.02)
    save(fig, "fig10_m1_mutantes.png")


def pipeline_figure():
    """Figura 0: diagrama da abordagem (estático, não depende dos dados)."""
    fig, ax = plt.subplots(figsize=(14, 4.2))
    ax.axis("off")
    ax.set_xlim(0, 14)
    ax.set_ylim(0, 4.2)
    boxes = [
        (0.2, "Gerador", "gramática (AST)\nou baseline\n+ strings ASCII"),
        (3.7, "Harness", "5 motores em\nprocessos isolados\ntimeout 1 s"),
        (7.2, "Oráculos", "diferencial\nentre motores\n+ metamórfico\n(5 relações)"),
        (10.7, "ddmin", "reduz regex e string\nmantendo a\nassinatura"),
    ]
    for x, title, body in boxes:
        ax.add_patch(plt.Rectangle((x, 0.6), 3.0, 2.9, facecolor="#eef4fc", edgecolor="#257de0", lw=2))
        ax.text(x + 1.5, 3.0, title, ha="center", va="center", fontsize=19, weight="bold")
        ax.text(x + 1.5, 1.75, body, ha="center", va="center", fontsize=13, color=TEXT)
    for x in (3.25, 6.75, 10.25):
        ax.annotate("", xy=(x + 0.4, 2.05), xytext=(x, 2.05), arrowprops={"arrowstyle": "-|>", "lw": 2.5, "color": TEXT})
    ax.text(7, 0.15, "triagem: dialeto, suspeita de bug, artefato do harness ou indeterminado",
            ha="center", fontsize=14, color=TEXT2)
    save(fig, "fig0_abordagem.png")


def main():
    global RAW, PROC, FIG
    if len(sys.argv) > 2 and sys.argv[1] == "--results":  # só para testes: outra pasta de resultados
        base = sys.argv[2]
        RAW, PROC, FIG = (os.path.join(base, x) for x in ("raw", "processed", "figures"))
    os.makedirs(PROC, exist_ok=True)
    os.makedirs(FIG, exist_ok=True)
    pipeline_figure()
    df = load_runs()
    df.to_csv(os.path.join(PROC, "runs.csv"), index=False)
    numbers = {"runs": len(df), "env": json.load(open(os.path.join(RAW, "env.json")))["versions"]}
    numbers["totals"] = {c: {"n_regex": int(g.n_regex.sum()), "n_exec": int(g.n_exec.sum()),
                             "timeouts": int(g.timeouts.sum()), "harness_timeouts": int(g.harness_timeouts.sum()),
                             "rterr": int(g.rterr.sum())} for c, g in df.groupby("config")}
    for step in (lambda: rq1(df, numbers), lambda: throughput(df, numbers), lambda: pilot_parallel(numbers),
                 lambda: m3(df, numbers), lambda: m4(numbers), lambda: m5(df, numbers),
                 lambda: validity(numbers, df), lambda: rq2(df, numbers), lambda: rq3(numbers),
                 lambda: m1(numbers)):
        step()
    with open(os.path.join(PROC, "numbers.json"), "w") as f:
        json.dump(numbers, f, indent=1, ensure_ascii=False, default=float)
    print("ok:", ", ".join(k for k in numbers))


if __name__ == "__main__":
    main()
