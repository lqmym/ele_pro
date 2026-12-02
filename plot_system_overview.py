#!/usr/bin/env python3
"""Generate the paper-ready overview of the two-stage elevator system."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle


ROOT = Path(__file__).resolve().parent
OUTPUTS = (
    ROOT / "iros_latex_template_2026" / "overleaf_ready" / "figures",
    ROOT / "paper_figures",
)

BLUE = "#1877B8"
BLUE_LIGHT = "#EAF3FA"
ORANGE = "#D97706"
ORANGE_LIGHT = "#FFF3E2"
TEAL = "#138A72"
TEAL_LIGHT = "#E7F5F1"
INK = "#243447"
MUTED = "#667788"
LINE = "#B8C4CE"


def rounded(ax, xy, width, height, color, edge, radius=0.18, lw=1.3, zorder=1):
    patch = FancyBboxPatch(
        xy,
        width,
        height,
        boxstyle=f"round,pad=0.08,rounding_size={radius}",
        facecolor=color,
        edgecolor=edge,
        linewidth=lw,
        zorder=zorder,
    )
    ax.add_patch(patch)
    return patch


def arrow(ax, start, end, color=INK, style="-|>", lw=1.4, dashed=False, zorder=5):
    patch = FancyArrowPatch(
        start,
        end,
        arrowstyle=style,
        mutation_scale=11,
        linewidth=lw,
        linestyle="--" if dashed else "-",
        color=color,
        shrinkA=2,
        shrinkB=2,
        zorder=zorder,
    )
    ax.add_patch(patch)
    return patch


def draw_lobby_observation(ax):
    x0, y0 = 0.45, 4.72
    rounded(ax, (x0, y0), 3.15, 2.55, BLUE_LIGHT, BLUE)
    ax.text(x0 + 0.18, y0 + 2.28, "Lobby observation", color=BLUE,
            fontsize=7.8, fontweight="bold", va="center")
    centers = [x0 + 0.65, x0 + 1.58, x0 + 2.51]
    queues = [2, 1, 3]
    floors = ["4↑", "9↓", "6–"]
    for index, (center, count, floor) in enumerate(zip(centers, queues, floors)):
        ax.add_patch(Rectangle((center - 0.31, y0 + 1.05), 0.62, 0.82,
                               facecolor="white", edgecolor=INK, linewidth=1.0))
        ax.plot([center, center], [y0 + 1.06, y0 + 1.86], color=LINE, lw=0.8)
        ax.text(center, y0 + 2.02, floor, ha="center", va="center",
                fontsize=7.1, color=INK,
                bbox=dict(boxstyle="round,pad=0.12", fc="white", ec=LINE, lw=0.6))
        for person in range(count):
            px = center
            py = y0 + 0.76 - person * 0.22
            ax.scatter([px], [py], s=18, color=ORANGE, edgecolor="white",
                       linewidth=0.4, zorder=4)
        if index == 1:
            ax.scatter([center], [y0 + 0.47], marker="*", s=65, color=BLUE, zorder=4)


def draw_cabin_observation(ax):
    x0, y0 = 0.45, 1.00
    rounded(ax, (x0, y0), 3.15, 2.55, ORANGE_LIGHT, ORANGE)
    ax.text(x0 + 0.18, y0 + 2.28, "Cabin observation", color=ORANGE,
            fontsize=7.8, fontweight="bold", va="center")
    gx, gy, cell = x0 + 0.94, y0 + 0.43, 0.48
    for row in range(3):
        for col in range(3):
            ax.add_patch(Rectangle((gx + col * cell, gy + row * cell), cell, cell,
                                   facecolor="white", edgecolor=LINE, linewidth=0.8))
            number = (row + 1) * 3 - col
            ax.text(gx + col * cell + 0.08, gy + row * cell + 0.09, str(number),
                    fontsize=5.7, color="#A0A9B1")
    for row, col in ((0, 0), (1, 2)):
        ax.scatter([gx + (col + 0.5) * cell], [gy + (row + 0.5) * cell],
                   s=30, color=ORANGE, edgecolor="white", linewidth=0.5, zorder=4)
    ax.add_patch(Rectangle((gx + cell, gy - 0.14), cell, 0.11,
                           facecolor=INK, edgecolor=INK))
    ax.text(gx + 1.5 * cell, gy - 0.25, "door", ha="center", va="center",
            fontsize=6.1, color=MUTED)


def draw_mapping(ax, y0, stage, color, light, rows):
    x0 = 4.05
    rounded(ax, (x0, y0), 4.08, 2.55, light, color)
    scene = "Lobby" if stage == "Q" else "Cabin"
    ax.text(x0 + 0.18, y0 + 2.28, f"{scene} cost mapping  ($s={stage}$)",
            color=color, fontsize=7.8, fontweight="bold", va="center")
    for index, (symbol, name) in enumerate(rows):
        yy = y0 + 1.78 - index * 0.58
        ax.text(x0 + 0.24, yy, symbol, fontsize=8.2, color=color, fontweight="bold",
                ha="left", va="center")
        ax.text(x0 + 1.03, yy, name, fontsize=6.8, color=INK, ha="left", va="center")
    ax.text(x0 + 0.24, y0 + 0.16, "dimensionless cost; lower is better",
            fontsize=5.8, color=MUTED, ha="left", va="center")


def draw_shared_model(ax):
    x0, y0 = 8.72, 2.12
    rounded(ax, (x0, y0), 3.50, 4.05, TEAL_LIGHT, TEAL, radius=0.24, lw=1.6)
    ax.text(x0 + 1.75, y0 + 3.69, "Shared ranking model", ha="center", va="center",
            fontsize=8.5, fontweight="bold", color=TEAL)
    ax.text(x0 + 1.75, y0 + 3.12,
            r"$J_s(c)=\sum_{k=1}^{3} w_k^s\,\phi_k^s(c)$",
            ha="center", va="center", fontsize=9.8, color=INK)
    ax.plot([x0 + 0.34, x0 + 3.16], [y0 + 2.74, y0 + 2.74], color=LINE, lw=0.9)
    ax.text(x0 + 0.40, y0 + 2.27, r"$\phi_1^s=d_s/d_{s,\max}$",
            ha="left", va="center", fontsize=8.7, color=INK)
    ax.text(x0 + 0.40, y0 + 1.76, r"$\phi_2^s=\rho_s/(1+\rho_s)$",
            ha="left", va="center", fontsize=8.7, color=INK)
    ax.text(x0 + 0.40, y0 + 1.25, r"$\phi_3^s=(\delta_s+I_s)/2$",
            ha="left", va="center", fontsize=8.7, color=INK)
    ax.text(x0 + 1.75, y0 + 0.66, r"$c_s^*=\arg\min_c J_s(c)$",
            ha="center", va="center", fontsize=9.6, color=TEAL, fontweight="bold")
    ax.text(x0 + 1.75, y0 + 0.22, r"shared forms; stage-specific $\mathbf{w}^s$",
            ha="center", va="center", fontsize=5.9, color=MUTED)


def draw_actions(ax):
    top_x, top_y = 12.78, 4.72
    rounded(ax, (top_x, top_y), 2.78, 2.55, "#F4F8FB", BLUE)
    ax.text(top_x + 1.39, top_y + 2.24, "Lobby decision", ha="center", va="center",
            fontsize=7.8, fontweight="bold", color=BLUE)
    for index in range(3):
        center = top_x + 0.60 + index * 0.79
        face = BLUE if index == 2 else "white"
        ax.add_patch(Rectangle((center - 0.25, top_y + 1.04), 0.50, 0.72,
                               facecolor=face, edgecolor=BLUE, linewidth=1.0))
        if index == 2:
            ax.text(center, top_y + 1.41, "✓", ha="center", va="center",
                    fontsize=12, color="white", fontweight="bold")
    ax.text(top_x + 1.39, top_y + 0.55, "select door and join queue",
            ha="center", va="center", fontsize=6.4, color=INK)
    ax.text(top_x + 1.39, top_y + 0.20, "evaluate time and exposure",
            ha="center", va="center", fontsize=5.8, color=MUTED)

    bot_x, bot_y = 12.78, 1.00
    rounded(ax, (bot_x, bot_y), 2.78, 2.55, "#FFF9F1", ORANGE)
    ax.text(bot_x + 1.39, bot_y + 2.24, "Cabin decision", ha="center", va="center",
            fontsize=7.8, fontweight="bold", color=ORANGE)
    gx, gy, cell = bot_x + 0.87, bot_y + 0.64, 0.35
    for row in range(3):
        for col in range(3):
            ax.add_patch(Rectangle((gx + col * cell, gy + row * cell), cell, cell,
                                   facecolor="white", edgecolor=LINE, linewidth=0.7))
    ax.scatter([gx + 0.5 * cell], [gy + 0.5 * cell], s=24, color=ORANGE, zorder=4)
    ax.scatter([gx + 2.5 * cell], [gy + 2.5 * cell], marker="*", s=72,
               color=BLUE, edgecolor="white", linewidth=0.5, zorder=5)
    ax.text(bot_x + 1.39, bot_y + 0.31, "select a reachable cell",
            ha="center", va="center", fontsize=6.4, color=INK)

    arrow(ax, (top_x + 2.56, top_y + 0.45), (bot_x + 2.56, bot_y + 2.08),
          color=MUTED, dashed=True, lw=1.1)
    ax.text(top_x + 2.70, 4.10, "after\nboarding", ha="left", va="center",
            fontsize=6.5, color=MUTED)


def main() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "mathtext.fontset": "dejavusans",
            "figure.facecolor": "white",
            "savefig.facecolor": "white",
        }
    )
    fig, ax = plt.subplots(figsize=(7.16, 4.35))
    ax.set_xlim(0, 16.0)
    ax.set_ylim(0.45, 8.05)
    ax.axis("off")

    ax.text(8.0, 7.84, "Two-stage observable elevator decision pipeline",
            fontsize=10.5, fontweight="bold", color=INK, ha="center", va="center")
    ax.text(8.0, 7.52,
            "Uses one observation only: no dispatch API, future stops, passenger destinations, or load sensor",
            fontsize=6.0, color=MUTED, ha="center", va="center")

    draw_lobby_observation(ax)
    draw_cabin_observation(ax)
    draw_mapping(
        ax,
        4.72,
        "Q",
        BLUE,
        BLUE_LIGHT,
        (
            (r"$\phi_1^Q$", "door-distance burden"),
            (r"$\phi_2^Q$", "visible-queue pressure"),
            (r"$\phi_3^Q$", "floor–direction conflict"),
        ),
    )
    draw_mapping(
        ax,
        1.00,
        "P",
        ORANGE,
        ORANGE_LIGHT,
        (
            (r"$\phi_1^P$", "reachable-path burden"),
            (r"$\phi_2^P$", "nearest-person pressure"),
            (r"$\phi_3^P$", "corner/flow conflict"),
        ),
    )
    draw_shared_model(ax)
    draw_actions(ax)

    for y, color in ((5.98, BLUE), (2.26, ORANGE)):
        arrow(ax, (3.63, y), (4.02, y), color=color)
        arrow(ax, (8.15, y), (8.70, y), color=color)
        arrow(ax, (12.24, y), (12.75, y), color=color)

    fig.subplots_adjust(left=0.012, right=0.992, top=0.985, bottom=0.015)
    for folder in OUTPUTS:
        folder.mkdir(parents=True, exist_ok=True)
        for extension in ("png", "pdf", "svg"):
            kwargs = {"dpi": 450} if extension == "png" else {}
            fig.savefig(folder / f"system_framework.{extension}",
                        bbox_inches="tight", **kwargs)
    plt.close(fig)


if __name__ == "__main__":
    main()
