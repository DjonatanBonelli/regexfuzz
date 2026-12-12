"""Paper figure (granularity.pdf) and, with --slides, the PNG figures of the slides.

Usage: make_figs.py <results/processed> <output folder> [--slides]
"""
import csv
import sys
import statistics as st
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
from matplotlib.patches import FancyBboxPatch

DATA = sys.argv[1]   # .../pacote-claude-ai/dados
OUT = sys.argv[2]    # output folder

INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
CFG = {"a": "#257de0", "b": "#f47230", "c": "#00b894"}
CFG_LABEL = {"a": "(a) baseline", "b": "(b) grammar", "c": "(c) grammar\n+ metamorphic"}
SINGLE = "#6a4ce2"
DIALECT, SUSPECT = "#9c9c9c", "#ec4647"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 12, "axes.edgecolor": INK2,
    "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "axes.titlesize": 13, "axes.titleweight": "bold", "axes.titlecolor": INK,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.axisbelow": True, "figure.dpi": 100, "savefig.dpi": 220,
})


def rows(name):
    with open(f"{DATA}/{name}", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fmt(x):
    if abs(x - round(x)) < 1e-9:
        return f"{int(round(x)):,}"
    return f"{x:,.1f}"


def box(ax, groups, colors, labels):
    """Thin boxplots with every run drawn as a dot and the median printed above."""
    pos = list(range(1, len(groups) + 1))
    bp = ax.boxplot(groups, positions=pos, widths=0.5, patch_artist=True,
                    showfliers=False, medianprops=dict(color=INK, linewidth=2),
                    whiskerprops=dict(color=INK2), capprops=dict(color=INK2))
    for patch, c in zip(bp["boxes"], colors):
        patch.set_facecolor(c); patch.set_alpha(0.55); patch.set_edgecolor(c)
    for p, g, c in zip(pos, groups, colors):
        n = len(g)
        xs = [p - 0.12 + 0.24 * i / max(n - 1, 1) for i in range(n)]
        ax.scatter(xs, g, s=22, color=c, edgecolor="white", linewidth=0.8, zorder=3)
        m = st.median(g)
        ax.annotate(fmt(m), (p, max(g)), xytext=(0, 6), textcoords="offset points",
                    ha="center", va="bottom", fontsize=11, color=INK)
    ax.set_xticks(pos); ax.set_xticklabels(labels)
    ax.grid(axis="x", visible=False)
    ax.set_ylim(bottom=0)
    top = max(max(g) for g in groups)
    ax.set_ylim(0, top * 1.18)


# Figure 0: approach -----------------------------------------------------------
def fig_approach():
    fig, ax = plt.subplots(figsize=(11, 3.2))
    ax.set_xlim(0, 11); ax.set_ylim(0, 3.2); ax.axis("off")
    steps = [("Generator", "grammar (AST) or\nrandom baseline,\nASCII strings"),
             ("Harness", "5 engines in\nisolated processes,\n1 s timeout"),
             ("Oracles", "differential\n(across engines) +\nmetamorphic (5 rel.)"),
             ("ddmin", "reduces regex and\nstring, keeping\nthe signature")]
    w, h, y, gap = 2.3, 2.2, 0.75, 0.43
    for i, (title, body) in enumerate(steps):
        x = 0.1 + i * (w + gap)
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                    facecolor="#eef4fc", edgecolor="#257de0", linewidth=1.6))
        ax.text(x + w / 2, y + h - 0.35, title, ha="center", va="center",
                fontsize=15, fontweight="bold", color=INK)
        ax.text(x + w / 2, y + 0.85, body, ha="center", va="center", fontsize=11, color=INK2,
                linespacing=1.35)
        if i < 3:
            ax.annotate("", xy=(x + w + gap - 0.04, y + h / 2), xytext=(x + w + 0.04, y + h / 2),
                        arrowprops=dict(arrowstyle="-|>", color=INK, linewidth=1.6))
    ax.text(5.5, 0.3, "manual triage: dialect, suspected bug, harness artifact, or undetermined",
            ha="center", va="center", fontsize=11.5, color=INK2)
    fig.savefig(f"{OUT}/fig0_approach.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


# Figure: signatures, classes and causes (M5) ----------------------------------
def fig_causes():
    r = rows("m5_causas.csv")
    cfgs = ["a", "b", "c"]
    metrics = [("unique_div", "Unique signatures"), ("unique_coarse", "Classes"),
               ("causas", "Labeled causes")]
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.4))
    for ax, (key, title) in zip(axes, metrics):
        groups = [[float(x[key]) for x in r if x["config"] == c] for c in cfgs]
        box(ax, groups, [CFG[c] for c in cfgs], ["(a)", "(b)", "(c)"])
        ax.set_title(title)
    axes[0].set_ylabel("per run (no compile divergences)")
    fig.text(0.5, -0.02, "(a) baseline   (b) grammar   (c) grammar + metamorphic   ·   10 runs of 30 min each",
             ha="center", fontsize=11, color=INK2)
    fig.tight_layout()
    fig.savefig(f"{OUT}/fig9_causes.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


# Paper figure 2: the same runs counted in three units (vector, at print size) --
def fig_granularity():
    r = rows("m5_causas.csv")
    cfgs, names = ["a", "b", "c"], ["Random\n", "Grammar\n", "Grammar\n+MR"]
    units = [("unique_div", "Signatures"), ("unique_coarse", "Classes"), ("causas", "Distinct causes")]
    style = {"font.family": "STIXGeneral", "font.size": 9, "axes.titlesize": 9.5, "xtick.labelsize": 8,
             "ytick.labelsize": 8, "pdf.fonttype": 42, "grid.linewidth": 0.5, "axes.linewidth": 0.6,
             "xtick.major.width": 0.6, "ytick.major.width": 0.6}
    with plt.rc_context(style):
        fig, axes = plt.subplots(1, 3, figsize=(5.9, 1.85))
        for ax, (key, title) in zip(axes, units):
            groups = [[float(x[key]) for x in r if x["config"] == c] for c in cfgs]
            med = [st.median(g) for g in groups]
            for i, (g, c) in enumerate(zip(groups, cfgs)):
                xs = []  # runs with the same value sit side by side; signatures never repeat, so run order
                for j, v in enumerate(g):
                    k, n = (j, len(g)) if key == "unique_div" else (g[:j].count(v), g.count(v))
                    xs.append(i + (k - (n - 1) / 2) * 0.07)
                ax.scatter(xs, g, s=13, color=CFG[c], edgecolor="white", linewidth=0.4, zorder=3)
                ax.plot([i - 0.38, i + 0.38], [med[i]] * 2, color=INK, linewidth=1.1, zorder=2)
                ax.annotate(fmt(med[i]), (i, max(g)), xytext=(0, 4), textcoords="offset points",
                            ha="center", va="bottom", color=INK)
            ratio = med[1] / med[0]
            ax.set_title(f"{title}\nGrammar/Random = {ratio:.0f}" + ("" if ratio > 10 else f"{ratio % 1:.1f}"[1:]),
                         color=INK, fontweight="normal", linespacing=1.3)
            ax.set_xticks(range(3)); ax.set_xticklabels(names)
            ax.set_xlim(-0.5, 2.5); ax.set_ylim(0, max(max(g) for g in groups) * 1.2)
            ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{int(v):,}"))
            ax.yaxis.set_major_locator(matplotlib.ticker.MaxNLocator(4, integer=True))
            ax.grid(axis="x", visible=False); ax.tick_params(length=2)
        axes[0].set_ylabel("per 30-minute run")
        fig.tight_layout(pad=0.3, w_pad=1.2)
        fig.savefig(f"{OUT}/granularity.pdf")
        plt.close(fig)


# Figure: same time vs same number of regexes (M3) -----------------------------
def fig_same_n():
    r = rows("m3_mesmo_n.csv")
    get = lambda cfg, cut: [float(x["unique_div"]) for x in r if x["config"] == cfg and x["corte"] == cut]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.4), sharey=True)
    for ax, (bcut, title) in zip(axes, [("tempo", "Same time (whole run)"),
                                        ("n_regex", "Same number of regexes\n(b cut at the paired c's N)")]):
        box(ax, [get("b", bcut), get("c", "n_regex")], [CFG["b"], CFG["c"]],
            ["(b) grammar", "(c) grammar\n+ metamorphic"])
        ax.set_title(title)
    axes[0].set_ylabel("unique signatures (no compile)")
    top = max(get("b", "tempo")) * 1.18
    for ax in axes:
        ax.set_ylim(0, top)
    fig.tight_layout()
    fig.savefig(f"{OUT}/fig7_same_n.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


# Figure: mutant recall (M1) ---------------------------------------------------
def fig_mutants():
    r = {(x["motor"], x["grupo"]): x for x in rows("m1_revocacao.csv")}
    obs = r[("todos", "sutis_observaveis")]
    sub = r[("todos", "sutis")]
    n_obs = int(obs["n"])
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.2), gridspec_kw={"width_ratios": [1.1, 1]})
    ax = axes[0]
    names = [("diferencial", "differential"), ("metamorfico", "metamorphic"),
             ("crash", "crash/error"), ("qualquer", "any oracle")]
    vals = [int(obs[k]) for k, _ in names]
    ys = list(range(len(names)))[::-1]
    ax.barh(ys, [v / n_obs * 100 for v in vals], color=SINGLE, height=0.55)
    for y, v in zip(ys, vals):
        ax.text(v / n_obs * 100 + 1.5, y, f"{v} ({v / n_obs * 100:.0f}%)", va="center", fontsize=11, color=INK)
    ax.set_yticks(ys); ax.set_yticklabels([lab for _, lab in names])
    ax.set_xlim(0, 125); ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xlabel(f"% of the {n_obs} subtle observable mutants killed")
    ax.set_title("Mutants killed by oracle")
    ax.grid(axis="y", visible=False)

    ax = axes[1]
    rels = [("rel_alt_swap", "r|s ≡ s|r"), ("rel_star_star", "(?:r*)* ≡ r*"),
            ("rel_opt_alt", "r? ≡ (?:r|)"), ("rel_rep_unroll", "r{n} ≡ rr…r"),
            ("rel_class_alt", "[ab] ≡ (?:a|b)")]
    vals = [int(sub[k]) for k, _ in rels]
    ys = list(range(len(rels)))[::-1]
    ax.barh(ys, vals, color=SINGLE, height=0.55)
    for y, v in zip(ys, vals):
        ax.text(v + 2, y, str(v), va="center", fontsize=11, color=INK)
    ax.set_yticks(ys); ax.set_yticklabels([lab for _, lab in rels], fontfamily="DejaVu Sans Mono")
    ax.set_xlim(0, 125)
    ax.set_xlabel(f"subtle mutants killed (of {sub['n']})")
    ax.set_title("Metamorphic oracle, by relation")
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    fig.savefig(f"{OUT}/fig10_mutants.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


# Figure: triage causes ---------------------------------------------------------
def fig_triage():
    r = rows("rq2_triagem100_causas.csv")
    en = {
        "backref para grupo aberto ou não participante": "backref to open or non-participating group",
        "iteração vazia de quantificador": "empty quantifier iteration",
        "$ antes do \\n final": "$ before the final \\n",
        "JS zera as capturas a cada iteração": "JS resets captures on each iteration",
        "sintaxe {,n} ou {,}": "{,n} or {,} syntax",
        "classe negada que cobre tudo (regex)": "regex: [^\\s\\S] matches anything (X03)",
        "PCRE2: auto-possessificação antes de grupo opcional possessivo (bug conhecido)":
            "PCRE2 #1100, known bug (X12)",
    }
    labels = [en[x["causa"]] for x in r]
    vals = [int(x["n"]) for x in r]
    kinds = [x["rotulo"] for x in r]
    ys = list(range(len(r)))[::-1]
    fig, ax = plt.subplots(figsize=(10.5, 4.0))
    ax.barh(ys, vals, color=[SUSPECT if k == "suspeita" else DIALECT for k in kinds], height=0.6)
    for y, v, k in zip(ys, vals, kinds):
        tag = " suspect" if k == "suspeita" else ""
        ax.text(v + 0.6, y, f"{v}{tag}", va="center", fontsize=11, color=INK)
    ax.set_yticks(ys); ax.set_yticklabels(labels)
    ax.set_xlabel("signatures in the random sample of 100 (no compile)")
    ax.set_xlim(0, 52)
    ax.grid(axis="y", visible=False)
    ax.text(51, ys[-1] + 0.2, "dialect: 98 (95% CI 93–99%)\nsuspect: 2 (95% CI 1–7%)",
            ha="right", va="bottom", fontsize=11, color=INK2)
    fig.tight_layout()
    fig.savefig(f"{OUT}/fig3_triage.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


# Figure: final branch coverage (M4) -------------------------------------------
def fig_coverage():
    r = rows("m4_cobertura_final.csv")
    cfgs = ["a", "b", "c"]
    groups = [("re (_parser + _compiler)", "re: parser and compiler (794 branches)"),
              ("regex (_regex_core)", "regex: _regex_core (1,092 branches)")]
    points = [("n_comum", "common N\n(225,749 regexes)"), ("total", "whole run")]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.3), sharey=True)
    for ax, (g, title) in zip(axes, groups):
        width = 0.26
        for i, c in enumerate(cfgs):
            for j, (p, _) in enumerate(points):
                x = [row for row in r if row["ponto"] == p and row["grupo"] == g and row["config"] == c][0]
                v = float(x["ramos_pct_median"])
                xpos = j + (i - 1) * (width + 0.02)
                ax.bar(xpos, v, width=width, color=CFG[c], label=CFG_LABEL[c].replace("\n", " ") if j == 0 else None)
                ax.text(xpos, v + 0.8, f"{v:.1f}", ha="center", va="bottom", fontsize=10, color=INK)
        ax.set_xticks(range(len(points))); ax.set_xticklabels([lab for _, lab in points])
        ax.set_title(title); ax.set_ylim(0, 65)
        ax.grid(axis="x", visible=False)
    axes[0].set_ylabel("branch coverage (%, median of 10 runs)")
    axes[1].legend(frameon=False, loc="upper right", fontsize=10.5)
    fig.tight_layout()
    fig.savefig(f"{OUT}/fig8_coverage.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    fig_granularity()
    if "--slides" in sys.argv:  # PNG versions used by the slides
        fig_approach(); fig_causes(); fig_same_n(); fig_mutants(); fig_triage(); fig_coverage()
    print("ok")
