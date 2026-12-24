"""Six-panel study figure from aggregate tables. Requires pandas and matplotlib ≥3.8."""

from argparse import ArgumentParser
from pathlib import Path
import shutil

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

TEX = bool(shutil.which("latex") and shutil.which("dvipng"))
INK = "#222222"
BLUE = "#346e9f"
TEAL = "#26786b"
PLUM = "#6d3fa0"
ROSE = "#b84a5e"
GRAY = "#686868"
mpl.rcParams.update(
    {
        "font.family": "serif",
        "font.serif": ["Computer Modern Roman" if TEX else "STIXGeneral"],
        "mathtext.fontset": "cm" if TEX else "stix",
        "text.usetex": TEX,
        "font.size": 9,
        "axes.labelsize": 9,
        "axes.titlesize": 11,
        "axes.titleweight": "bold",
        "axes.titlepad": 9,
        "axes.spines.right": False,
        "axes.spines.top": False,
        "axes.edgecolor": "#777777",
        "axes.linewidth": 0.55,
        "text.color": INK,
        "axes.labelcolor": INK,
        "xtick.color": INK,
        "ytick.color": INK,
        "xtick.major.size": 2,
        "ytick.major.size": 2,
        "legend.fontsize": 8.2,
        "legend.frameon": False,
        "legend.handlelength": 1.45,
        "legend.handletextpad": 0.45,
        "axes.axisbelow": True,
        "grid.color": "#e6e6e6",
        "grid.linewidth": 0.6,
        "pdf.fonttype": 42,
    }
)
MODELS = ["resample-b", "poisson-abc", "poisson-b", "mean-b", "zero"]
LABELS = ["Resample B", "Poisson ABC", "Poisson B", "Mean B", "Zeros"]
FAMILIES = ["animal-human", "human-animal", "animal-animal", "assay"]
F_LABELS = [
    r"Animal $\rightarrow$ human",
    r"Human $\rightarrow$ animal",
    "Between animals",
    "Across assays",
]
MODE = [
    ("blind", "Blind", GRAY, "o", ":"),
    ("distribution", "Distribution", BLUE, "s", "-"),
    ("specificity", "Specificity", PLUM, "^", "--"),
]


def figure(table, practice, out):
    def load(name):
        return pd.read_csv(table / (name + ".csv"))

    def curves(name):
        return pd.read_csv(practice / (name + ".csv"))

    fig = plt.figure(figsize=(8.2, 9.05))
    # Separate left margins accommodate different label lengths.
    a = fig.add_axes([0.18, 0.765, 0.265, 0.147])
    b = fig.add_axes([0.614, 0.765, 0.35, 0.147])
    c = fig.add_axes([0.242, 0.427, 0.238, 0.222])
    d = fig.add_axes([0.636, 0.427, 0.328, 0.222])
    e = fig.add_axes([0.096, 0.09, 0.37, 0.207])
    f = fig.add_axes([0.595, 0.09, 0.369, 0.207])

    def title(x, y, label):
        fig.text(x, y, label, fontsize=11.6, weight="bold", va="bottom")

    for x, y, label in [
        (0.03, 0.953, "A   Eligible episodes"),
        (0.527, 0.953, "B   Fidelity by transfer"),
        (0.03, 0.696, "C   Translation into humans"),
        (0.527, 0.696, "D   Conditional sensitivity"),
        (0.03, 0.345, "E   Feedback and hidden loss"),
        (0.527, 0.345, "F   Query assignment"),
    ]:
        title(x, y, label)
    overall = load("families").query("model=='resample-b'").set_index("family").loc[FAMILIES]
    eligible = (
        load("noninferiority")
        .query("model=='resample-b'")
        .groupby("family")
        .eligible.sum()
        .loc[FAMILIES]
    )
    y = np.arange(4)
    a.barh(y, overall.tasks, color="#d7e6f1", height=0.51, label="All")
    a.barh(y, eligible, color=BLUE, height=0.51, label="Real comparison")
    for i, (v, n) in enumerate(zip(eligible, overall.tasks)):
        a.text(215, i, f"{v:,}", va="center", color="white", fontsize=8, weight="bold")
        a.text(n + 120, i, f"{n:,}", va="center", fontsize=8)
    a.set(yticks=y, yticklabels=F_LABELS, xticks=[], xlim=(0, 10600))
    a.tick_params(axis="y", length=0, pad=5)
    a.invert_yaxis()
    for spine in a.spines.values():
        spine.set_visible(False)
    a.legend(loc="lower center", bbox_to_anchor=(0.43, 0.96), ncol=2, columnspacing=1.2)
    matrix = load("families").pivot(index="model", columns="family", values="mmd2").loc[MODELS, FAMILIES]
    b.imshow(matrix, cmap="Blues", vmin=0, vmax=1.3, aspect="auto")
    for (i, j), v in np.ndenumerate(matrix.values):
        b.text(
            j, i, f"{v:.3f}", ha="center", va="center", color="white" if v > 0.77 else INK, fontsize=8.5
        )
    b.set(
        yticks=np.arange(5),
        yticklabels=LABELS,
        xticks=np.arange(4),
        xticklabels=["To human", "To animal", "Animal pair", "Assay"],
    )
    b.tick_params(length=0, axis="both")
    b.tick_params(axis="x", labelsize=8.1)
    b.xaxis.tick_top()
    b.set_xlabel(r"All tasks, mean MMD$^2$ (lower is better)")
    for spine in b.spines.values():
        spine.set_visible(False)
    ni = (
        load("noninferiority")
        .query("family=='animal-human' and model=='resample-b'")
        .set_index("direction")
    )
    short = [
        "Mouse, adipose",
        "Marmoset, cortex",
        "Rhesus, cortex",
        "Mouse, prostate",
        "Mouse lemur, lung T",
        "Mouse lemur, lung V",
        "Mouse, lung T",
        "Mouse, lung V",
    ]
    names = [
        "adipose_mouse",
        "mtg_marmoset",
        "mtg_rhesus",
        "prostate_mouse",
        "tabula_lemur",
        "tabula_lemur",
        "tabula_mouse",
        "tabula_mouse",
    ]
    dest = ["adipose", "mtg", "mtg", "prostate", "tabula", "travaglini", "tabula", "travaglini"]
    ni = ni.loc[[src + "/rna -> " + target + "_human/rna" for src, target in zip(names, dest)]]
    y = np.arange(len(ni))
    c.hlines(y, ni.real, ni.generated, lw=1, color="#b2b2b2")
    c.scatter(ni.real, y, s=19, color=TEAL, label="Real redraw", zorder=3)
    c.scatter(ni.generated, y, s=20, color=BLUE, marker="s", label="Resample B", zorder=3)
    c.set(
        yticks=y,
        yticklabels=[f"{s}  ({n})" for s, n in zip(short, ni.donors)],
        xlim=(0, 0.47),
        xlabel=r"Eligible tasks, mean MMD$^2$",
    )
    c.invert_yaxis()
    c.grid(axis="x")
    c.legend(loc="lower center", bbox_to_anchor=(0.36, 0.99), ncol=2, columnspacing=0.95)
    y = np.arange(5)
    for df, col, label, color, mark, offset in [
        (load("targets"), "target_win", "Change C", PLUM, "D", -0.12),
        (load("donor_swap"), "swap_win", "Swap B", TEAL, "o", 0.12),
    ]:
        vals = df.groupby("model")[col].mean().loc[MODELS] * 100
        d.scatter(vals, y + offset, color=color, s=24, marker=mark, label=label, zorder=3)
    d.set(
        yticks=y,
        yticklabels=LABELS,
        xticks=[50, 55, 60, 65],
        xlim=(47, 66),
        ylim=(4.45, -0.45),
        xlabel=r"Win rate (\%), ties count half" if TEX else "Win rate (%), ties count half",
    )
    d.axvline(50, color=GRAY, ls=":", lw=0.9)
    d.grid(axis="x")
    d.legend(loc="lower center", bbox_to_anchor=(0.47, 0.99), ncol=2)
    for ax, name, metric, mult in [
        (e, "single_curve", "mmd2", 1),
        (f, "paired_curve", "query_win", 100),
    ]:
        frame = curves(name)
        for mode, label, color, marker, style in MODE:
            grp = frame.loc[frame["mode"] == mode]
            avg = grp.groupby("probes")[metric].mean() * mult
            for _, one in grp.groupby("seed"):
                ax.scatter(one.probes, one[metric] * mult, s=9, color=color, alpha=0.5)
            ax.plot(
                avg.index,
                avg.values,
                c=color,
                marker=marker,
                ls=style,
                lw=1.2,
                ms=5,
                mfc="white",
                label=label,
            )
        ax.grid(axis="y")
        ax.set(xticks=[1, 2, 4], xlim=(0.8, 4.2), xlabel="A/B probes before commitment")
    fixed = curves("paired_curve").query("mode=='fixed-nearest'").query_win.mean() * 100
    f.axhline(fixed, color=TEAL, ls="-.", lw=1)
    f.text(1, fixed + 0.65, "Fixed nearest", fontsize=8.6, color=TEAL)
    f.set(ylabel=r"Paired C wins (\%)" if TEX else "Paired C wins (%)", ylim=(47, 62))
    e.set_ylabel(r"Hidden MMD$^2$ (lower is better)")
    for ax in [e, f]:
        ax.legend(loc="lower center", bbox_to_anchor=(0.5, 0.995), ncol=3, columnspacing=0.9)
    out.mkdir(exist_ok=True, parents=True)
    for ext in ["pdf", "png"]:
        fig.savefig(out / ("translation." + ext), dpi=240, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--tables", type=Path, default=Path("evaluation/results/mmd"))
    parser.add_argument("--practice", type=Path, default=Path("evaluation/rehearsal/results/mmd_v2"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    figure(args.tables, args.practice, args.out)
