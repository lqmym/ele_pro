#!/usr/bin/env python3
"""Generate new M3 manuscript figures, preserving all older figure assets."""
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "manufacturer_all_source_model_comparison_v1"
EFFICIENCY = ROOT / "manufacturer_m3_data_efficiency_results_v1"
OUTPUT = ROOT / "iros_latex_template_2026/overleaf_ready/figures"
LABELS = {
    "ours_three_term": "Ours", "rf_terms": "RF-Terms", "rf_observable": "RF-Obs",
    "ridge_observable": "Ridge", "gradient_boosting_observable": "GBDT",
    "mlp_observable": "MLP", "pairwise_ltr_observable": "LTR",
    "movement_only": "Nearest door", "occupancy_only": "Shortest queue",
    "context_only": "Min. context", "nearest_car": "Nearest car", "minimax": "Minimax",
    "random_50": "Random", "oracle": "Oracle", "without_movement": "T2 + T3",
    "without_occupancy": "T1 + T3", "without_context": "T1 + T2",
}
LEARNED = ["rf_terms", "rf_observable", "ridge_observable", "gradient_boosting_observable",
           "mlp_observable", "pairwise_ltr_observable"]
POLICIES = ["ours_three_term", *LEARNED, "context_only", "occupancy_only", "movement_only",
            "nearest_car", "minimax", "random_50", "oracle"]
ABLATIONS = ["ours_three_term", "without_movement", "without_occupancy", "without_context",
             "movement_only", "occupancy_only", "context_only"]
PALETTE = ["#B77772", "#7C9BB5", "#8EAC9B", "#AD9CC0", "#C4AC7F", "#93B4BD", "#B69CA6"]


def save(fig, name):
    for extension in ("pdf", "png", "svg"):
        fig.savefig(OUTPUT / f"{name}.{extension}", bbox_inches="tight", dpi=300)
    plt.close(fig)


def paired_forest(summary, paired, methods, scope, name):
    rows = summary[(summary.source == "M3") & (summary.scope == scope)]
    intervals = paired[(paired.source == "M3") & (paired.scope == scope)]
    fig, axes = plt.subplots(1, 2, figsize=(7.16, 3.35 if len(methods) > 7 else 2.22), sharey=True)
    ypos = np.arange(len(methods))[::-1]
    for ax, metric, title, xlabel in zip(axes, ("trip_time", "social_exposure"),
            ("(a) Task time", "(b) Personal-space exposure"),
            (r"$\Delta$ task time (s)", r"$\Delta$ exposure (s)")):
        reference = rows[(rows.metric == metric) & (rows.method_key == "ours_three_term")]["mean"].iloc[0]
        local = rows[rows.metric == metric].set_index("method_key")
        effects = intervals[intervals.metric == metric].set_index("method_key")
        lows, highs = [0.], [0.]
        for y, key in zip(ypos, methods):
            mean = local.loc[key, "mean"]
            if key == "ours_three_term":
                delta = lo = hi = 0.
                color = "#A45955"
                ax.axhspan(y-.43, y+.43, color="#F4E8E5", zorder=0)
            else:
                effect = effects.loc[key]
                delta, lo, hi = effect.comparator_minus_ours, effect.ci_low, effect.ci_high
                np.testing.assert_allclose(delta, mean-reference, atol=1e-9)
                color = "#7295AD" if key in LEARNED else "#8A9097"
            lows.append(lo)
            highs.append(hi)
            ax.errorbar(delta, y, xerr=[[max(0, delta-lo)], [max(0, hi-delta)]], fmt="o",
                        color=color, markersize=4 if key == "ours_three_term" else 3.2,
                        elinewidth=.8, capsize=1.6, markeredgecolor="white", markeredgewidth=.3, zorder=3)
            printed = Decimal(str(mean)).quantize(Decimal(".001"), rounding=ROUND_HALF_UP)
            ax.text(1.025, y, f"{printed:.3f}", transform=ax.get_yaxis_transform(),
                    va="center", fontsize=7.1, color="#333333",
                    weight="bold" if key == "ours_three_term" else "normal")
        extent = max(highs)-min(lows)
        ax.set_xlim(min(lows)-.04*extent, max(highs)+.06*extent)
        ax.axvline(0, color="#6E747A", lw=.7, ls=(0, (3, 3)))
        ax.set_xlabel(xlabel, labelpad=3)
        ax.set_title(title, loc="left", fontsize=8.5, pad=9)
        ax.text(1.025, 1.025, "Mean", transform=ax.transAxes, fontsize=7.1, color="#555555")
        ax.grid(axis="x", alpha=.18, lw=.5)
        ax.set_ylim(-.65, len(methods)-.25)
        ax.tick_params(axis="y", length=0)
    axes[0].set_yticks(ypos, [LABELS[key] if len(methods)>7 or key not in
        {"movement_only", "occupancy_only", "context_only"} else
        {"movement_only":"T1 only", "occupancy_only":"T2 only", "context_only":"T3 only"}[key]
        for key in methods])
    axes[0].tick_params(axis="y", labelsize=7.6)
    fig.subplots_adjust(left=.155, right=.92, top=.89, bottom=.16, wspace=.56)
    save(fig, name)


def sample_efficiency(summary):
    fig, ax = plt.subplots(figsize=(7.16, 2.48))
    selected = summary[(summary.scope == "same_layout") & (summary.metric == "trip_time")]
    markers = ["o", "s", "^", "D", "P", "X", "v"]
    for key, color, marker in zip(["ours_three_term", *LEARNED], PALETTE, markers):
        rows = selected[selected.method_key == key].sort_values("fraction")
        x = rows.fraction.to_numpy(float)*100
        ax.plot(x, rows["mean"], color=color, lw=.95, marker=marker, markersize=3.4, label=LABELS[key])
        ax.fill_between(x, rows.training_repeat_ci_low, rows.training_repeat_ci_high, color=color, alpha=.055, lw=0)
    ax.set_xticks([10, 20, 50, 100], ["10%", "20%", "50%", "100%"])
    ax.set_xlabel("Training data fraction")
    ax.set_ylabel("Mean task time (s)")
    ax.grid(axis="y", alpha=.18, lw=.5)
    ax.margins(x=.025, y=.08)
    ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(.5, 1.29), frameon=False,
              fontsize=7.8, columnspacing=1.35)
    fig.subplots_adjust(left=.075, right=.985, bottom=.20, top=.83)
    save(fig, "data_efficiency_m3")


def layout_diagram():
    pitch, door_width = 3.0226, 1.2192
    centers = np.array([0, pitch, 2*pitch])
    obs_x = 1.5*pitch
    fig, ax = plt.subplots(figsize=(3.45, 1.88))
    ax.plot([-.8, 2*pitch+.8], [0, 0], color="#ADB5BB", lw=1)
    for index, center in enumerate(centers):
        ax.add_patch(Rectangle((center-door_width/2, -.09), door_width, .18,
                               facecolor="#8EA8B9", edgecolor="#627E91", lw=.6))
        ax.text(center, .30, f"E{index+1}", ha="center", fontsize=8)
    for left, right in zip(centers[:-1], centers[1:]):
        ax.annotate("", xy=(left, .8), xytext=(right, .8), arrowprops=dict(arrowstyle="<->", lw=.65, color="#616B73"))
        ax.text((left+right)/2, .92, "3.0226 m", ha="center", fontsize=7.4)
    ax.plot(obs_x, -3, "*", color="#B77772", markersize=8)
    ax.text(obs_x-.14, -3.25, "Observation", ha="right", va="center", fontsize=7.5)
    ax.plot([obs_x, obs_x], [-3, 0], color="#C5B4AC", ls="--", lw=.7)
    ax.annotate("", xy=(obs_x+.32, 0), xytext=(obs_x+.32, -3), arrowprops=dict(arrowstyle="<->", lw=.65, color="#616B73"))
    ax.text(obs_x+.45, -1.5, "3.0 m", fontsize=7.4, va="center")
    ax.set_xlim(-.85, 2*pitch+.85)
    ax.set_ylim(-3.65, 1.35)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.subplots_adjust(left=.02, right=.98, top=.98, bottom=.02)
    save(fig, "lobby_geometry_m3")


def main():
    OUTPUT.mkdir(exist_ok=True)
    plt.rcParams.update({"font.family":"DejaVu Sans", "font.size":8, "axes.labelsize":8,
        "axes.spines.top":False, "axes.spines.right":False, "axes.linewidth":.65,
        "xtick.labelsize":7.3, "ytick.labelsize":7.3, "pdf.fonttype":42, "ps.fonttype":42})
    summary = pd.read_csv(SOURCE / "summary.csv")
    paired = pd.read_csv(SOURCE / "paired_comparisons.csv")
    efficiency = pd.read_csv(EFFICIENCY / "summary.csv")
    paired_forest(summary, paired, POLICIES, "same_layout", "lobby_policy_m3")
    paired_forest(summary, paired, ABLATIONS, "same_layout", "lobby_ablation_m3")
    paired_forest(summary, paired, POLICIES, "same_count_unseen_spacing", "lobby_transfer_m3")
    sample_efficiency(efficiency)
    layout_diagram()
    summary[summary.source.eq("M3")].to_csv(OUTPUT/"m3_plot_summary.csv", index=False)
    paired[paired.source.eq("M3")].to_csv(OUTPUT/"m3_plot_paired_intervals.csv", index=False)
    efficiency.to_csv(OUTPUT/"m3_plot_data_efficiency.csv", index=False)
    source_files = [SOURCE/"summary.csv", SOURCE/"paired_comparisons.csv", EFFICIENCY/"summary.csv",
                    EFFICIENCY/"scoring_latency_summary.csv"]
    manifest = dict(source_profile="M3", pitch_m=3.0226, old_figures_preserved=True,
        summaries={str(path.relative_to(ROOT)):hashlib.sha256(path.read_bytes()).hexdigest() for path in source_files},
        paired_plot_mean_labels="absolute means; positions/intervals=comparator minus Ours",
        paired_interval="10000 matched-case cluster bootstrap draws, conditional on fitted models",
        learning_curve_band="Student-t interval of ten training-repeat means on fixed test traffic",
        figures=["lobby_policy_m3", "lobby_ablation_m3", "lobby_transfer_m3", "data_efficiency_m3", "lobby_geometry_m3"])
    (OUTPUT/"m3_figure_manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    print("Generated five new figure sets; archived figures were not changed.")


if __name__ == "__main__":
    main()
