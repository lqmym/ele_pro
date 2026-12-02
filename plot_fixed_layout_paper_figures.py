#!/usr/bin/env python3
"""Create publication figures for the fixed-layout elevator experiment.

This script only reads the archived 350-scene experiment outputs.  The paper
figures deliberately report the target 3-car, 2.5 m layout subset and do not
mix it with the separate layout-shift stress test.
"""

from __future__ import annotations

import math
import hashlib
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
from scipy.stats import t as student_t

matplotlib.use("Agg")
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "queue_canonical_generalization_350_v1"
ALL_STRATEGY_SOURCE = ROOT / "fixed_layout_all_strategy_results_v1"
OUTPUT = ROOT / "iros_latex_template_2026" / "overleaf_ready" / "figures"

COLORS = {
    "oracle": "#6C757D",
    "ours_three_term": "#0067A5",
    "rf_terms": "#2A9D8F",
    "rf_observable": "#E76F51",
    "random_50": "#B8B8B8",
}

LABELS = {
    "oracle": "Full-information oracle",
    "ours_three_term": "Ours",
    "rf_terms": "RF: three terms",
    "rf_observable": "RF: all observables",
    "random_50": "Random (50-seed mean)",
}

ORDER = ["oracle", "ours_three_term", "rf_terms", "rf_observable", "random_50"]
SEED = 20260917


def mean_ci(values: pd.Series) -> tuple[float, float, float]:
    array = values.to_numpy(dtype=float)
    mean = float(array.mean())
    if len(array) <= 1:
        return mean, mean, mean
    std = float(array.std(ddof=1))
    half = float(student_t.ppf(0.975, len(array) - 1) * std / math.sqrt(len(array)))
    return mean, mean - half, mean + half


def configure_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 8.5,
            "axes.labelsize": 9,
            "axes.titlesize": 9.5,
            "axes.titleweight": "bold",
            "xtick.labelsize": 8,
            "ytick.labelsize": 8,
            "legend.fontsize": 7.8,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.linewidth": 0.8,
            "grid.color": "#D9D9D9",
            "grid.linewidth": 0.6,
            "grid.alpha": 0.7,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
        }
    )


def save(fig: plt.Figure, stem: str) -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUTPUT / f"{stem}.png", dpi=400, bbox_inches="tight")
    fig.savefig(OUTPUT / f"{stem}.pdf", bbox_inches="tight")
    fig.savefig(OUTPUT / f"{stem}.svg", bbox_inches="tight")
    plt.close(fig)


def strategy_comparison(summary: pd.DataFrame) -> None:
    local = summary[
        (summary.test_scope == "same_layout")
        & np.isclose(summary.training_fraction, 1.0)
    ].set_index("method_key").loc[ORDER]

    fig, axes = plt.subplots(1, 2, figsize=(7.16, 3.15), sharey=True)
    y = np.arange(len(ORDER))[::-1]
    specifications = [
        (
            axes[0],
            "mean_total_trip_time",
            "Mean time to target floor (s)",
            "(a) Task efficiency",
            (55, 111),
            "",
        ),
        (
            axes[1],
            "mean_social_exposure",
            "Mean social exposure",
            "(b) Human-aware secondary metric",
            (2.5, 10.1),
            "",
        ),
    ]

    for ax, metric, xlabel, title, limits, note in specifications:
        means = local[f"{metric}_mean"].to_numpy(dtype=float)
        lows = local[f"{metric}_ci_low"].to_numpy(dtype=float)
        highs = local[f"{metric}_ci_high"].to_numpy(dtype=float)
        for index, key in enumerate(ORDER):
            ax.errorbar(
                means[index],
                y[index],
                xerr=[[means[index] - lows[index]], [highs[index] - means[index]]],
                fmt="o",
                markersize=7.2 if key == "ours_three_term" else 5.8,
                markeredgecolor="white",
                markeredgewidth=0.8,
                color=COLORS[key],
                ecolor=COLORS[key],
                elinewidth=1.8 if key == "ours_three_term" else 1.25,
                capsize=3,
                zorder=3,
            )
            ax.annotate(
                f"{means[index]:.1f}",
                (means[index], y[index]),
                xytext=(6, 0),
                textcoords="offset points",
                va="center",
                fontsize=7.5,
                fontweight="bold" if key == "ours_three_term" else "normal",
            )
        ax.set_xlim(*limits)
        ax.set_xlabel(xlabel)
        ax.set_title(title, loc="left", pad=8)
        ax.grid(axis="x")
        if note:
            ax.text(0.99, 1.01, note, transform=ax.transAxes, ha="right",
                    va="bottom", color="#555555", fontsize=7.3)

    axes[0].set_yticks(y, [LABELS[key] for key in ORDER])
    axes[0].tick_params(axis="y", length=0, pad=5)
    axes[1].tick_params(axis="y", length=0)
    fig.suptitle(
        "Task and interaction outcomes",
        fontsize=10.5,
        fontweight="bold",
        y=1.02,
    )
    fig.subplots_adjust(left=0.25, right=0.985, bottom=0.18, top=0.82, wspace=0.18)
    save(fig, "selected_strategy_outcomes")


def data_and_paired_comparison(
    metrics: pd.DataFrame, efficiency_summary: pd.DataFrame
) -> pd.DataFrame:
    core = [
        "ours_three_term",
        "rf_terms",
        "rf_observable",
        "ridge_observable",
        "gradient_boosting_observable",
        "mlp_observable",
        "pairwise_ltr_observable",
    ]
    local_summary = efficiency_summary[
        efficiency_summary.method_key.isin(core)
    ].copy()

    # Keep data efficiency as one conventional learning-curve panel.  The
    # intervals are wide and overlap strongly, so capped error bars are more
    # legible than three superimposed ribbons.  Mean lines remain deliberately
    # thin and the compact axes avoid the empty space of the previous layout.
    fig, ax = plt.subplots(figsize=(7.16, 2.42))
    compact_labels = {
        "ours_three_term": "Ours",
        "rf_terms": "RF-Terms",
        "rf_observable": "RF-Obs",
        "ridge_observable": "Ridge",
        "gradient_boosting_observable": "GBDT",
        "mlp_observable": "MLP",
        "pairwise_ltr_observable": "LTR",
    }
    marker_styles = {
        "ours_three_term": "o",
        "rf_terms": "s",
        "rf_observable": "^",
        "ridge_observable": "D",
        "gradient_boosting_observable": "P",
        "mlp_observable": "X",
        "pairwise_ltr_observable": "v",
    }
    # A lighter, low-saturation palette is used only for this learning curve;
    # the stronger global colors remain unchanged in the main comparisons.
    curve_colors = {
        "ours_three_term": "#6F9FBE",
        "rf_terms": "#79AEA6",
        "rf_observable": "#D9917E",
        "ridge_observable": "#A495BD",
        "gradient_boosting_observable": "#C9A66B",
        "mlp_observable": "#879EAD",
        "pairwise_ltr_observable": "#C58FA5",
    }
    x_offsets = {
        "ours_three_term": -0.090,
        "rf_terms": -0.060,
        "rf_observable": -0.030,
        "ridge_observable": 0.000,
        "gradient_boosting_observable": 0.030,
        "mlp_observable": 0.060,
        "pairwise_ltr_observable": 0.090,
    }
    # Draw the learned baselines first and Ours last so the proposed curve
    # remains legible where the full-data means converge.
    for key in [
        "ridge_observable",
        "gradient_boosting_observable",
        "mlp_observable",
        "pairwise_ltr_observable",
        "rf_terms",
        "rf_observable",
        "ours_three_term",
    ]:
        group = local_summary[local_summary.method_key == key].sort_values(
            "training_fraction"
        )
        x = np.arange(len(group), dtype=float) + x_offsets[key]
        mean = group.mean_total_trip_time_mean.to_numpy(dtype=float)
        low = group.mean_total_trip_time_ci_low.to_numpy(dtype=float)
        high = group.mean_total_trip_time_ci_high.to_numpy(dtype=float)
        error_container = ax.errorbar(
            x,
            mean,
            yerr=np.vstack((mean - low, high - mean)),
            marker=marker_styles[key],
            linewidth=0.95,
            markersize=4.6 if key == "ours_three_term" else 4.0,
            color=curve_colors[key],
            markeredgecolor="white",
            markeredgewidth=0.55,
            elinewidth=0.65,
            capsize=1.8,
            capthick=0.65,
            alpha=0.82,
            label=compact_labels[key],
            zorder=3 if key == "ours_three_term" else 2,
        )
        # Keep the means readable while making uncertainty visually quieter.
        for artist in (*error_container[1], *error_container[2]):
            artist.set_alpha(0.48)

    ax.set_ylabel("Trip time (s)")
    ax.set_xticks(np.arange(4), ["10%", "20%", "50%", "100%"])
    ax.set_xlabel("Fraction of training data")
    ax.grid(axis="y")
    handles, labels = ax.get_legend_handles_labels()
    legend_order = ["Ours", "RF-Terms", "RF-Obs", "Ridge", "GBDT", "MLP", "LTR"]
    order = [labels.index(name) for name in legend_order]
    ax.legend(
        [handles[index] for index in order],
        [labels[index] for index in order],
        frameon=False,
        loc="upper center",
        bbox_to_anchor=(0.5, 1.055),
        ncol=7,
        fontsize=6.25,
        handlelength=1.05,
        handletextpad=0.25,
        columnspacing=0.72,
    )
    ax.set_ylim(67.5, 103.5)
    ax.set_xlim(-0.18, 3.18)
    ax.set_yticks([70, 80, 90, 100])
    fig.subplots_adjust(left=0.085, right=0.995, bottom=0.22, top=0.94)
    save(fig, "data_efficiency")

    full = metrics[
        (metrics.test_scope == "same_layout")
        & np.isclose(metrics.training_fraction, 1.0)
    ]
    pivot = full.pivot(
        index="repeat", columns="method_key", values="mean_total_trip_time"
    )
    comparison_order = ["oracle", "rf_observable", "rf_terms", "random_50"]
    rows = []
    for key in comparison_order:
        mean, low, high = mean_ci(pivot[key] - pivot.ours_three_term)
        rows.append(
            {
                "method_key": key,
                "comparison": f"{LABELS[key]} minus Ours",
                "mean_delta_seconds": mean,
                "ci_low": low,
                "ci_high": high,
            }
        )
    paired = pd.DataFrame(rows)
    return paired


def stable_seed(*parts: object) -> int:
    digest = hashlib.sha256(":".join(map(str, parts)).encode()).digest()
    return int.from_bytes(digest[:8], "little") % (2**63 - 1)


def select_by_score(frame: pd.DataFrame, score: np.ndarray, key: str) -> pd.DataFrame:
    scored = frame.copy()
    scored["_score"] = np.asarray(score, dtype=float)
    rows = []
    for scenario_id, group in scored.groupby("scenario_id", sort=False):
        values = group._score.to_numpy(dtype=float)
        tied = np.flatnonzero(np.isclose(values, values.min(), atol=1e-10, rtol=1e-10))
        rng = np.random.default_rng(stable_seed(SEED, "tie", scenario_id, key))
        rows.append(group.iloc[tied[int(rng.integers(0, len(tied)))]])
    return pd.DataFrame(rows)


def ablation_and_heuristic_comparison(metrics: pd.DataFrame) -> pd.DataFrame:
    bank = pd.read_csv(SOURCE / "queue_350_scene_counterfactuals.csv")
    bank = bank[bank.is_canonical_layout.eq(1)].copy()
    splits = pd.read_csv(SOURCE / "queue_split_assignments.csv")
    weights = pd.read_csv(SOURCE / "queue_weight_replicates.csv")
    weights = weights[np.isclose(weights.training_fraction, 1.0)].set_index("repeat")
    archived = metrics[
        (metrics.test_scope == "same_layout")
        & np.isclose(metrics.training_fraction, 1.0)
    ].pivot(index="repeat", columns="method_key", values="mean_total_trip_time")

    strategies = [
        ("ours_three_term", "Ours: all three terms"),
        ("without_movement", "Ablation: without movement"),
        ("without_occupancy", "Ablation: without occupancy"),
        ("without_context", "Ablation: without context"),
        ("context_only", "Context term only"),
        ("minimax", "Minimax of three terms"),
        ("shortest_queue", "Shortest queue"),
        ("nearest_door", "Nearest elevator door"),
        ("nearest_car", "Nearest car floor"),
    ]
    records = []
    term_columns = [
        "formula_movement_cost",
        "formula_occupancy_cost",
        "formula_context_cost",
    ]
    for repeat in range(10):
        test_ids = splits[(splits.repeat == repeat) & (splits.split == "test")].scenario_id
        test = bank[bank.scenario_id.isin(test_ids)].copy()
        weight = weights.loc[repeat, ["w_movement", "w_occupancy", "w_context"]].to_numpy(dtype=float)
        terms = test[term_columns].to_numpy(dtype=float)
        score_map = {
            "ours_three_term": terms @ weight,
            "without_movement": terms @ np.array([0.0, weight[1], weight[2]]),
            "without_occupancy": terms @ np.array([weight[0], 0.0, weight[2]]),
            "without_context": terms @ np.array([weight[0], weight[1], 0.0]),
            "context_only": terms[:, 2],
            "minimax": terms.max(axis=1),
            "shortest_queue": test.visible_queue_length.to_numpy(dtype=float),
            "nearest_door": terms[:, 0],
            "nearest_car": test.car_floor_distance_norm.to_numpy(dtype=float),
        }
        for key, label in strategies:
            selected = select_by_score(test, score_map[key], key)
            records.append(
                {
                    "repeat": repeat,
                    "method_key": key,
                    "method": label,
                    "mean_total_trip_time": selected.realized_total_trip_time.mean(),
                }
            )
        for key, label in (
            ("random_50", "Random choice (50-seed mean)"),
            ("oracle", "Full-information oracle"),
        ):
            records.append(
                {
                    "repeat": repeat,
                    "method_key": key,
                    "method": label,
                    "mean_total_trip_time": archived.loc[repeat, key],
                }
            )

    repeat_frame = pd.DataFrame(records)
    rows = []
    for (key, method), group in repeat_frame.groupby(["method_key", "method"], sort=False):
        mean, low, high = mean_ci(group.mean_total_trip_time)
        rows.append(
            {
                "method_key": key,
                "method": method,
                "mean_total_trip_time": mean,
                "ci_low": low,
                "ci_high": high,
            }
        )
    summary = pd.DataFrame(rows).sort_values("mean_total_trip_time").reset_index(drop=True)

    colors = {
        "oracle": "#6C757D",
        "ours_three_term": "#0067A5",
        "without_movement": "#5B8FF9",
        "without_occupancy": "#61DDAA",
        "without_context": "#F6BD16",
        "context_only": "#9270CA",
        "minimax": "#65789B",
        "shortest_queue": "#F08BB4",
        "nearest_door": "#78D3F8",
        "nearest_car": "#9661BC",
        "random_50": "#B8B8B8",
    }
    fig, ax = plt.subplots(figsize=(7.16, 4.25))
    y = np.arange(len(summary))[::-1]
    for index, row in summary.iterrows():
        key = str(row.method_key)
        ax.errorbar(
            row.mean_total_trip_time,
            y[index],
            xerr=[
                [row.mean_total_trip_time - row.ci_low],
                [row.ci_high - row.mean_total_trip_time],
            ],
            fmt="o",
            markersize=7 if key == "ours_three_term" else 5.5,
            markeredgecolor="white",
            markeredgewidth=0.75,
            color=colors[key],
            ecolor=colors[key],
            elinewidth=1.8 if key == "ours_three_term" else 1.2,
            capsize=2.8,
            zorder=3,
        )
        ax.annotate(
            f"{row.mean_total_trip_time:.1f}",
            (row.mean_total_trip_time, y[index]),
            xytext=(6, 0),
            textcoords="offset points",
            va="center",
            fontsize=7.4,
            fontweight="bold" if key == "ours_three_term" else "normal",
        )
    ax.set_yticks(y, summary.method)
    ax.tick_params(axis="y", length=0, pad=5)
    ax.set_xlabel("Mean time to target floor (s); lower is better")
    ax.set_title("Observable-strategy analysis", loc="left", pad=9)
    ax.grid(axis="x")
    ax.set_xlim(55, max(112, float(summary.ci_high.max()) + 5))
    fig.subplots_adjust(left=0.37, right=0.985, bottom=0.13, top=0.91)
    save(fig, "lobby_ablation_overview")
    repeat_frame.to_csv(OUTPUT / "fixed_layout_strategy_repeat_metrics.csv", index=False)
    summary.to_csv(OUTPUT / "fixed_layout_strategy_summary.csv", index=False)
    return summary


def main() -> None:
    configure_style()
    summary = pd.read_csv(SOURCE / "queue_scope_summary.csv")
    metrics = pd.read_csv(SOURCE / "queue_repeat_metrics.csv")
    efficiency_summary = pd.read_csv(
        ALL_STRATEGY_SOURCE / "data_efficiency_summary.csv"
    )
    strategy_comparison(summary)
    paired = data_and_paired_comparison(metrics, efficiency_summary)
    ablation_and_heuristic_comparison(metrics)
    paired.to_csv(OUTPUT / "fixed_layout_paired_statistics.csv", index=False)


if __name__ == "__main__":
    main()
