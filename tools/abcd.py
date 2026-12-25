"""Rebuild the illustrative README schematic with Matplotlib 3.8+.

Run python tools/abcd.py docs/figures from the repository root.
"""

from argparse import ArgumentParser
from pathlib import Path
from shutil import which

import matplotlib as mpl

mpl.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.patches import Circle, Polygon, Rectangle

INK = "#171a20"
BLUE = "#205dc6"
RED = "#c82e32"
MUTED = "#414958"
RULE = "#adb6c2"
TEX = bool(which("latex") and which("dvipng"))
ANCHORS = (("B cells", 11), ("NK cells", 11), ("Monocytes", 10))


def render(directory):
    mpl.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["Computer Modern Roman" if TEX else "STIXGeneral"],
            "text.usetex": TEX,
            "pdf.fonttype": 42,
        }
    )
    width, height = 1000, 374
    fig = plt.figure(figsize=(width / 100, height / 100), facecolor="white")
    ax = fig.add_axes((0, 0, 1, 1), xlim=(0, width), ylim=(height, 0))
    ax.set_axis_off()

    def label(x, y, text, size=17, color=INK, bold=False, align="center"):
        ax.text(
            x,
            y,
            text,
            ha=align,
            va="center",
            fontsize=size * 0.72,
            color=color,
            weight="bold" if bold else "normal",
        )

    def bracket(left, right, name):
        label((left + right) / 2, 61, name, 17, MUTED, True)
        ax.plot([left, left, right, right], [85, 78, 78, 85], color=MUTED, lw=0.8)

    def panel(x, w, heading, subheading, color=INK):
        ax.add_patch(Rectangle((x, 91), w, 239, fill=False, ec=RULE, lw=0.7))
        mid = x + w / 2
        label(mid, 116, heading, 21, color, True)
        label(mid, 142, subheading, 17)
        return mid

    def anchors(x, name, color):
        count = sum(n for _, n in ANCHORS)
        mid = panel(x, 244, name, f"{count} anchor cells", color)
        for row, (cell_type, n) in enumerate(ANCHORS):
            y = 175 + 55 * row
            label(mid, y, f"{cell_type} ({n})", color=MUTED)
            for col in range(n):
                cx = mid + 20.5 * (col - (n - 1) / 2)
                points = [(cx, y + 12), (cx - 8.5, y + 27), (cx + 8.5, y + 27)]
                ax.add_patch(Polygon(points, color=color, lw=0))

    def targets(mid, rows, color, *, generated=False, hidden=False):
        label(mid, 175, "T cells", color=MUTED)
        for row in range(rows):
            for col in range(4):
                x = mid + (col - 1.5) * 26
                y = 247 + (row - (rows - 1) / 2) * 26
                if generated:
                    ax.add_patch(Rectangle((x - 9, y - 9), 18, 18, color=color, lw=0))
                else:
                    ax.add_patch(
                        Circle(
                            (x, y),
                            10,
                            ec=color,
                            fc="none" if hidden else color,
                            lw=1.3 if hidden else 0,
                        )
                    )

    label(14, 26, "Mouse-to-human transfer in lung tissue", 24, bold=True, align="left")
    label(986, 26, "Illustrative example", 17, MUTED, align="right")
    bracket(14, 668, "Shown to the model")
    bracket(678, 824, "Model output")
    bracket(848, 986, "Hidden for scoring")
    ax.plot([836, 836], [48, 330], color=MUTED, lw=0.8, ls=(0, (4, 3)))

    anchors(14, "A   Mouse", BLUE)
    anchors(268, "B   Human", INK)
    targets(panel(522, 146, "C   Mouse", "16 target cells", BLUE), 4, BLUE)
    targets(panel(678, 146, "D   Human", "8 generated cells", RED), 2, RED, generated=True)
    targets(panel(848, 138, "Ground truth", "8 real human cells"), 2, INK, hidden=True)
    label(
        500,
        354,
        "Each marker represents one cell. The evaluator compares the generated "
        "cells with held-out T cells from the donor in B.",
        16,
        MUTED,
    )

    directory.mkdir(parents=True, exist_ok=True)
    fig.savefig(directory / "abcd.png", dpi=240)
    fig.savefig(directory / "abcd.pdf", metadata={"CreationDate": None})
    plt.close(fig)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    render(parser.parse_args().directory)
