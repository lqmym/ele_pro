#!/usr/bin/env python3
"""Plot absolute button-Euclidean cabin preferences as horizontal score bars."""
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import MultipleLocator
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "paper_current_observables_20261104/analysis"
OUT = ROOT / "three_car_time_only_figures_v1"
METHODS = ["ours", "ridge", "random_forest", "hist_gradient_boosting", "mlp", "pairwise_ltr",
           "lambdamart", "equal_weights", "random"]
LABELS = dict(zip(METHODS, ["Ours", "Ridge", "RF", "GBDT", "MLP", "Linear LTR", "LambdaMART",
    "Equal weights", "Random"]))
COLORS = {"ours": "#BE7B76", "learning": "#289D91", "reference": "#8B8B8B"}


def fmt(value, digits):
    return str(Decimal(str(round(float(value), 10))).quantize(Decimal(10)**-digits, rounding=ROUND_HALF_UP))


def legend_handles():
    return [Line2D([], [], marker="o", linestyle="", color=COLORS[k], markersize=6, label=label)
        for k, label in [("ours", "Ours"), ("learning", "Learning baseline"), ("reference", "Reference")]]


def plot_panel(ax, metric, summary, paired, order):
    top1 = metric == "top1_accuracy"
    factor = 100. if top1 else 1.
    local = summary[summary.metric.eq(metric)].set_index("method_key")
    palette = {"ours": "#C9928A", "learning": "#A8C4D1", "reference": "#D2D5D9"}
    for y, method in enumerate(order):
        group = "ours" if method == "ours" else "reference" if method in ["equal_weights", "random"] else "learning"
        row = local.loc[method]
        value, low, high = factor*row["mean"], factor*row.ci_low, factor*row.ci_high
        if method == "ours":
            ax.axhspan(y-.40, y+.40, color="#FAF4F2", zorder=-2)
        ax.barh(y, value, height=.57, color=palette[group], edgecolor="none", zorder=2)
        ax.errorbar(value, y, xerr=[[max(0., value-low)], [max(0., high-value)]], fmt="none",
            ecolor="#62717B", elinewidth=.75, capsize=2.1, capthick=.7, zorder=3)
        ax.text(1.025, y, fmt(value, 2 if top1 else 4)+("%" if top1 else ""),
            transform=ax.get_yaxis_transform(), ha="left", va="center", fontsize=8,
            color="#9E655E" if method == "ours" else "#333333",
            fontweight="bold" if method == "ours" else "normal")
    ax.set_xlim(0, 100 if top1 else 1)
    ax.set_ylim(len(order)-.55, -.55)
    ax.set_yticks(range(len(order)), [LABELS[m] for m in order], fontsize=8)
    if ax.get_yticklabels():
        ax.get_yticklabels()[0].set_fontweight("bold")
        ax.get_yticklabels()[0].set_color("#9E655E")
    ax.xaxis.set_major_locator(MultipleLocator(20 if top1 else .2))
    ax.grid(axis="x", color="#E2E6E9", lw=.55, alpha=.8)
    ax.set_axisbelow(True)
    ax.set_title("Top-1 ↑" if top1 else "NDCG@3 ↑", loc="left", fontweight="bold", fontsize=10.5, pad=13)
    ax.text(1.025, 1.025, "Mean", transform=ax.transAxes, ha="left", va="bottom", fontsize=7.5)
    ax.set_xlabel("Top-1 agreement (%)" if top1 else "NDCG@3 score", fontsize=8, labelpad=6)
    ax.tick_params(axis="y", length=0)
    ax.tick_params(axis="x", labelsize=7.5)
    ax.spines["left"].set_visible(False)
    ax.spines["bottom"].set_color("#A5ADB3")


def save(fig, name):
    for extension in ["png", "pdf"]:
        fig.savefig(OUT / (name+"."+extension), dpi=300, bbox_inches="tight", pad_inches=.09)
    plt.close(fig)


def main():
    OUT.mkdir(exist_ok=True)
    summary = pd.read_csv(DATA / "station_summary.csv")
    paired = pd.read_csv(DATA / "station_paired.csv")
    # Check the adopted run, not a path-origin diagnostic or old candidate mask.
    actual = pd.read_csv(ROOT / "station_button_euclidean_results_v1/summary.csv")
    for metric in ["ndcg_at_3", "top1_accuracy"]:
        left = summary[summary.metric.eq(metric) & summary.method_key.isin(METHODS)].set_index("method_key")["mean"].reindex(METHODS)
        right = actual[actual.metric.eq(metric) & actual.method_key.isin(METHODS)].set_index("method_key")["mean"].reindex(METHODS)
        if left.isna().any() or not np.allclose(left, right, atol=1e-12, rtol=0):
            raise ValueError("Preference figures do not match the adopted button-Euclidean results")
    means = summary[summary.metric.eq("ndcg_at_3")].set_index("method_key")["mean"]
    order = sorted(METHODS, key=lambda m: -means[m])
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8,
        "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 1., "pdf.fonttype": 42})
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.55), sharey=True)
    for ax, metric in zip(axes, ["ndcg_at_3", "top1_accuracy"]):
        plot_panel(ax, metric, summary, paired, order)
    fig.subplots_adjust(left=.14, right=.90, bottom=.17, top=.87, wspace=.42)
    save(fig, "station_preference_comparison")
    for metric, name in [("ndcg_at_3", "station_ndcg_at_3"), ("top1_accuracy", "station_top1_accuracy")]:
        fig, ax = plt.subplots(figsize=(5.25, 3.55))
        plot_panel(ax, metric, summary, paired, order)
        fig.subplots_adjust(left=.24, right=.84, bottom=.17, top=.87)
        save(fig, name)
    print("Saved combined and separate station preference PNG/PDF figures to", OUT)
    for metric in ["ndcg_at_3", "top1_accuracy"]:
        row = summary[summary.method_key.eq("ours") & summary.metric.eq(metric)].iloc[0]
        print(metric, row["mean"])


if __name__ == "__main__":
    main()
