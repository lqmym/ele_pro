#!/usr/bin/env python3
"""Create paper figures for every station-position comparison strategy.

The script only combines the locked held-out results of the final shared
three-term model.  Formula variants and learning models therefore refer to
the same 14 questionnaire scenes from seven wholly held-out geometry groups.
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parent
FORMULA_DIR = ROOT / "unified_three_term_results_v11_single_robot_reset"
LEARNING_DIR = ROOT / "learning_baseline_results_v1"
OUTPUT = ROOT / "fixed_layout_all_strategy_results_v1"
OVERLEAF_FIGURES = ROOT / "iros_latex_template_2026" / "overleaf_ready" / "figures"
BOOTSTRAP_REPLICATES = 20_000
SEED = 20260918
EPS = 1e-12


FORMULA_KEYS = {
    "Ours: learned unified three-term model": "ours",
    "Ablation: terms 2+3 (without movement)": "without_movement",
    "Ablation: terms 1+3 (without occupancy)": "without_occupancy",
    "Ablation: terms 1+2 (without context)": "without_context",
    "Ablation: term 1 only (movement)": "movement_only",
    "Ablation: term 2 only (occupancy)": "occupancy_only",
    "Ablation: term 3 only (context)": "context_only",
    "Reference: equal weights": "equal_weights",
}

LABELS = {
    "ours": "Ours: three terms",
    "without_movement": "Ablation: terms 2+3",
    "without_occupancy": "Ablation: terms 1+3",
    "without_context": "Ablation: terms 1+2",
    "movement_only": "Term 1 only / movement",
    "occupancy_only": "Term 2 only / social distance",
    "context_only": "Term 3 only / flow context",
    "equal_weights": "Equal-weight formula",
    "pairwise_ltr": "Pairwise linear LTR",
    "hist_gradient_boosting": "Gradient boosting",
    "random_forest": "Random forest",
    "mlp": "MLP",
    "ridge": "Ridge",
    "random_expected": "Random ranking (expected)",
}

CATEGORIES = {
    "ours": "Ours",
    "without_movement": "Ablation",
    "without_occupancy": "Ablation",
    "without_context": "Ablation",
    "movement_only": "Ablation",
    "occupancy_only": "Ablation",
    "context_only": "Ablation",
    "equal_weights": "Formula reference",
    "pairwise_ltr": "Learning baseline",
    "hist_gradient_boosting": "Learning baseline",
    "random_forest": "Learning baseline",
    "mlp": "Learning baseline",
    "ridge": "Learning baseline",
    "random_expected": "Reference",
}

CATEGORY_COLORS = {
    "Ours": "#0067A5",
    "Ablation": "#5B8FF9",
    "Formula reference": "#9270CA",
    "Learning baseline": "#2A9D8F",
    "Reference": "#8A8A8A",
}

SHORT_LABELS = {
    "ours": "Ours",
    "without_movement": "w/o T1",
    "without_occupancy": "w/o T2",
    "without_context": "w/o T3",
    "movement_only": "T1 only",
    "occupancy_only": "T2 only",
    "context_only": "T3 only",
    "equal_weights": "Equal-w",
    "pairwise_ltr": "LTR",
    "hist_gradient_boosting": "GBDT",
    "random_forest": "RF",
    "mlp": "MLP",
    "ridge": "Ridge",
    "random_expected": "Random",
}


def random_expected_metrics(frame: pd.DataFrame, scenario_ids: set[str]) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    local_frame = frame[frame.scenario_id.astype(str).isin(scenario_ids)].copy()
    for scenario_id, group in local_frame.groupby("scenario_id", sort=False):
        relevance = group.survey_share.to_numpy(dtype=float)
        count = len(relevance)
        cutoff = min(3, count)
        discounts = 1.0 / np.log2(np.arange(2, cutoff + 2))
        ideal = np.sort(relevance)[::-1][:cutoff]
        ideal_dcg = float(np.sum(ideal * discounts))
        expected_dcg = float(relevance.mean() * discounts.sum())
        best_count = int(np.isclose(relevance, relevance.max()).sum())
        rows.append(
            {
                "scenario_id": str(scenario_id),
                "geometry_group": int(group.geometry_group.iloc[0]),
                "grid_size": str(group.grid_size.iloc[0]),
                "ndcg_at_3": expected_dcg / ideal_dcg if ideal_dcg > EPS else 0.0,
                "choice_regret": float(relevance.max() - relevance.mean()),
                "top1_accuracy": best_count / count,
                "weighted_pairwise_accuracy": 0.5,
                "method_key": "random_expected",
                "method": LABELS["random_expected"],
            }
        )
    return pd.DataFrame(rows)


def load_metrics() -> pd.DataFrame:
    formula = pd.read_csv(FORMULA_DIR / "station_heldout_scenario_metrics.csv")
    formula["method_key"] = formula.method.map(FORMULA_KEYS)
    if formula.method_key.isna().any():
        raise ValueError("An unrecognized formula strategy was found")
    formula["method"] = formula.method_key.map(LABELS)

    learning = pd.read_csv(LEARNING_DIR / "station_test_scenario_metrics.csv")
    learning = learning[learning.method_key.ne("ours")].copy()
    learning["method"] = learning.method_key.map(LABELS)
    if learning.method.isna().any():
        raise ValueError("An unrecognized learning strategy was found")

    scenario_ids = set(formula.scenario_id.astype(str).unique())
    learning_ids = set(learning.scenario_id.astype(str).unique())
    if learning_ids != scenario_ids:
        raise ValueError("Formula and learning methods use different test scenes")

    engineered = pd.read_csv(FORMULA_DIR / "station_engineered_terms.csv")
    random = random_expected_metrics(engineered, scenario_ids)
    columns = [
        "scenario_id",
        "geometry_group",
        "grid_size",
        "ndcg_at_3",
        "choice_regret",
        "top1_accuracy",
        "weighted_pairwise_accuracy",
        "method_key",
        "method",
    ]
    combined = pd.concat(
        [formula[columns], learning[columns], random[columns]], ignore_index=True
    )
    expected = set(LABELS)
    actual = set(combined.method_key.unique())
    if actual != expected:
        raise ValueError(f"Strategy mismatch: missing={expected-actual}, extra={actual-expected}")
    counts = combined.groupby("method_key").scenario_id.nunique()
    if not (counts == 14).all():
        raise ValueError(f"Every strategy must contain 14 scenes: {counts.to_dict()}")
    groups = combined.groupby("method_key").geometry_group.nunique()
    if not (groups == 7).all():
        raise ValueError(f"Every strategy must contain seven geometry groups: {groups.to_dict()}")
    return combined


def cluster_interval(values: pd.Series, groups: pd.Series, seed: int) -> tuple[float, float, float]:
    frame = pd.DataFrame({"value": values.to_numpy(float), "group": groups.to_numpy()})
    cluster_means = frame.groupby("group").value.mean().to_numpy(float)
    rng = np.random.default_rng(seed)
    indices = rng.integers(
        0, len(cluster_means), size=(BOOTSTRAP_REPLICATES, len(cluster_means))
    )
    draws = cluster_means[indices].mean(axis=1)
    return (
        float(cluster_means.mean()),
        float(np.quantile(draws, 0.025)),
        float(np.quantile(draws, 0.975)),
    )


def summarize(metrics: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows: list[dict[str, object]] = []
    for index, (key, group) in enumerate(metrics.groupby("method_key", sort=False)):
        row: dict[str, object] = {
            "method_key": key,
            "method": LABELS[key],
            "category": CATEGORIES[key],
            "test_scenarios": int(group.scenario_id.nunique()),
            "test_geometry_groups": int(group.geometry_group.nunique()),
        }
        for offset, metric in enumerate(
            ("ndcg_at_3", "top1_accuracy", "choice_regret", "weighted_pairwise_accuracy")
        ):
            mean, low, high = cluster_interval(
                group[metric], group.geometry_group, SEED + index * 17 + offset
            )
            row[metric] = mean
            row[f"{metric}_ci_low"] = low
            row[f"{metric}_ci_high"] = high
        rows.append(row)
    summary = pd.DataFrame(rows).sort_values("ndcg_at_3", ascending=False)

    group_means = (
        metrics.groupby(["method_key", "geometry_group"], as_index=False)
        .agg(ndcg_at_3=("ndcg_at_3", "mean"))
    )
    ours = group_means[group_means.method_key.eq("ours")].set_index("geometry_group")
    paired_rows: list[dict[str, object]] = []
    for index, (key, group) in enumerate(group_means.groupby("method_key", sort=False)):
        if key == "ours":
            continue
        local = group.set_index("geometry_group").loc[ours.index]
        delta = ours.ndcg_at_3 - local.ndcg_at_3
        rng = np.random.default_rng(SEED + 1000 + index)
        values = delta.to_numpy(float)
        indices = rng.integers(0, len(values), size=(BOOTSTRAP_REPLICATES, len(values)))
        draws = values[indices].mean(axis=1)
        paired_rows.append(
            {
                "method_key": key,
                "method": LABELS[key],
                "category": CATEGORIES[key],
                "ours_minus_comparator_ndcg": float(values.mean()),
                "ci_low": float(np.quantile(draws, 0.025)),
                "ci_high": float(np.quantile(draws, 0.975)),
            }
        )
    paired = pd.DataFrame(paired_rows).sort_values("ours_minus_comparator_ndcg")
    return summary, paired


def configure_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 8.0,
            "axes.labelsize": 8.8,
            "axes.titlesize": 9.5,
            "axes.titleweight": "bold",
            "xtick.labelsize": 7.7,
            "ytick.labelsize": 7.4,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "grid.color": "#D9D9D9",
            "grid.linewidth": 0.6,
            "grid.alpha": 0.75,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
        }
    )


def save_figure(fig: plt.Figure, stem: str) -> None:
    for folder in (OUTPUT / "figures", OVERLEAF_FIGURES):
        folder.mkdir(parents=True, exist_ok=True)
        fig.savefig(folder / f"{stem}.png", dpi=400, bbox_inches="tight")
        fig.savefig(folder / f"{stem}.pdf", bbox_inches="tight")
        fig.savefig(folder / f"{stem}.svg", bbox_inches="tight")
    plt.close(fig)


def plot_complete(summary: pd.DataFrame) -> None:
    configure_style()
    ordered = summary.sort_values("ndcg_at_3", ascending=False).reset_index(drop=True)
    x = np.arange(len(ordered))
    fig, ax = plt.subplots(figsize=(7.16, 3.20))
    metric_specs = (
        ("ndcg_at_3", -0.12, "o", "#0067A5", "NDCG@3"),
        ("top1_accuracy", 0.12, "^", "#E76F51", "Top-1"),
    )
    for metric, offset, marker, color, metric_label in metric_specs:
        for index, row in ordered.iterrows():
            value = float(row[metric])
            low = float(row[f"{metric}_ci_low"])
            high = float(row[f"{metric}_ci_high"])
            is_ours = row.method_key == "ours"
            ax.errorbar(
                x[index] + offset,
                value,
                yerr=[[value - low], [high - value]],
                fmt=marker,
                markersize=6.6 if is_ours else 4.5,
                markeredgecolor="#222222" if is_ours else "white",
                markeredgewidth=0.9 if is_ours else 0.5,
                color=color,
                ecolor=color,
                elinewidth=1.55 if is_ours else 0.9,
                capsize=2.0,
                zorder=4 if is_ours else 3,
            )
            label_offset = 4 if metric == "ndcg_at_3" else -8
            ax.annotate(
                f"{value:.3f}",
                (x[index] + offset, value),
                xytext=(0, label_offset),
                textcoords="offset points",
                ha="center",
                va="bottom" if label_offset > 0 else "top",
                fontsize=4.4,
                fontweight="bold" if is_ours else "normal",
                bbox={
                    "boxstyle": "round,pad=0.05",
                    "facecolor": "white",
                    "edgecolor": "none",
                    "alpha": 0.78,
                },
            )
    ax.set_xticks(
        x,
        [SHORT_LABELS[str(key)] for key in ordered.method_key],
        rotation=48,
        ha="right",
        rotation_mode="anchor",
    )
    for tick, key in zip(ax.get_xticklabels(), ordered.method_key):
        if key == "ours":
            tick.set_fontweight("bold")
    ax.tick_params(axis="x", length=0, pad=3, labelsize=6.2)
    ax.set_ylim(0.05, 1.04)
    ax.set_ylabel("Questionnaire agreement")
    ax.set_title("Cabin-position preference agreement", loc="left", pad=20)
    ax.grid(axis="y")
    metric_handles = [
        plt.Line2D(
            [0], [0], marker=marker, linestyle="", color=color,
            label=label, markersize=5.5
        )
        for _, _, marker, color, label in metric_specs
    ]
    ax.legend(
        handles=metric_handles,
        frameon=False,
        ncol=2,
        loc="upper center",
        bbox_to_anchor=(0.5, 1.13),
        fontsize=7.0,
    )
    fig.subplots_adjust(left=0.09, right=0.995, bottom=0.29, top=0.79)
    save_figure(fig, "cabin_preference_agreement")


def plot_cabin_subset_comparisons(summary: pd.DataFrame) -> None:
    """Create separate cabin baseline and nonempty-term ablation figures."""
    configure_style()
    model_keys = {
        "ours",
        "equal_weights",
        "pairwise_ltr",
        "hist_gradient_boosting",
        "random_forest",
        "mlp",
        "ridge",
        "random_expected",
    }
    ablation_keys = {
        "ours",
        "without_movement",
        "without_occupancy",
        "without_context",
        "movement_only",
        "occupancy_only",
        "context_only",
    }
    specifications = (
        (model_keys, "Cabin model comparison", "cabin_model_comparison"),
        (ablation_keys, "Cabin term ablation", "cabin_term_ablation"),
    )
    metric_specs = (
        ("ndcg_at_3", -0.12, "o", "#0067A5", "NDCG@3"),
        ("top1_accuracy", 0.12, "^", "#E76F51", "Top-1"),
    )
    for keys, title, stem in specifications:
        ordered = (
            summary[summary.method_key.isin(keys)]
            .sort_values("ndcg_at_3", ascending=False)
            .reset_index(drop=True)
        )
        if set(ordered.method_key) != keys:
            missing = keys - set(ordered.method_key)
            raise ValueError(f"Missing strategies for {stem}: {sorted(missing)}")
        x = np.arange(len(ordered))
        fig, ax = plt.subplots(figsize=(7.16, 2.75))
        lower_bounds: list[float] = []
        for metric, offset, marker, color, _ in metric_specs:
            for index, row in ordered.iterrows():
                value = float(row[metric])
                low = float(row[f"{metric}_ci_low"])
                high = float(row[f"{metric}_ci_high"])
                lower_bounds.append(low)
                is_ours = row.method_key == "ours"
                ax.errorbar(
                    x[index] + offset,
                    value,
                    yerr=[[value - low], [high - value]],
                    fmt=marker,
                    markersize=6.6 if is_ours else 4.7,
                    markeredgecolor="#222222" if is_ours else "white",
                    markeredgewidth=0.9 if is_ours else 0.5,
                    color=color,
                    ecolor=color,
                    elinewidth=1.55 if is_ours else 0.9,
                    capsize=2.0,
                    zorder=4 if is_ours else 3,
                )
                label_offset = 4 if metric == "ndcg_at_3" else -8
                ax.annotate(
                    f"{value:.3f}",
                    (x[index] + offset, value),
                    xytext=(0, label_offset),
                    textcoords="offset points",
                    ha="center",
                    va="bottom" if label_offset > 0 else "top",
                    fontsize=5.0,
                    fontweight="bold" if is_ours else "normal",
                    bbox={
                        "boxstyle": "round,pad=0.04",
                        "facecolor": "white",
                        "edgecolor": "none",
                        "alpha": 0.80,
                    },
                )
        ax.set_xticks(
            x,
            [SHORT_LABELS[str(key)] for key in ordered.method_key],
            rotation=35,
            ha="right",
            rotation_mode="anchor",
        )
        for tick, key in zip(ax.get_xticklabels(), ordered.method_key):
            if key == "ours":
                tick.set_fontweight("bold")
        ax.tick_params(axis="x", length=0, pad=3, labelsize=7.0)
        ax.set_ylim(max(0.0, min(lower_bounds) - 0.09), 1.04)
        ax.set_ylabel("Questionnaire agreement")
        ax.set_title(title, loc="left", pad=20)
        ax.grid(axis="y")
        handles = [
            plt.Line2D(
                [0], [0], marker=marker, linestyle="", color=color,
                label=label, markersize=5.5
            )
            for _, _, marker, color, label in metric_specs
        ]
        ax.legend(
            handles=handles,
            frameon=False,
            ncol=2,
            loc="upper center",
            bbox_to_anchor=(0.5, 1.14),
            fontsize=7.0,
        )
        ax.margins(x=0.035)
        fig.subplots_adjust(left=0.09, right=0.995, bottom=0.27, top=0.77)
        save_figure(fig, stem)


def plot_paired(paired: pd.DataFrame) -> None:
    configure_style()
    ordered = paired.sort_values("ours_minus_comparator_ndcg").reset_index(drop=True)
    x = np.arange(len(ordered))
    fig, ax = plt.subplots(figsize=(7.16, 2.95))
    for index, row in ordered.iterrows():
        color = CATEGORY_COLORS[str(row.category)]
        ax.errorbar(
            x[index],
            row.ours_minus_comparator_ndcg,
            yerr=[
                [row.ours_minus_comparator_ndcg - row.ci_low],
                [row.ci_high - row.ours_minus_comparator_ndcg],
            ],
            fmt="o",
            markersize=5.2,
            markeredgecolor="white",
            markeredgewidth=0.7,
            color=color,
            ecolor=color,
            elinewidth=1.2,
            capsize=2.5,
        )
        ax.annotate(
            f"{row.ours_minus_comparator_ndcg:+.3f}",
            (x[index], row.ours_minus_comparator_ndcg),
            xytext=(0, 4),
            textcoords="offset points",
            ha="center",
            va="bottom",
            fontsize=5.0,
            bbox={
                "boxstyle": "round,pad=0.05",
                "facecolor": "white",
                "edgecolor": "none",
                "alpha": 0.8,
            },
        )
    ax.axhline(0.0, color="#333333", linestyle="--", linewidth=1.0)
    ax.set_xticks(
        x,
        [SHORT_LABELS[str(key)] for key in ordered.method_key],
        rotation=48,
        ha="right",
        rotation_mode="anchor",
    )
    ax.tick_params(axis="x", length=0, pad=3, labelsize=6.3)
    ax.set_ylabel("Ours $-$ comparator NDCG@3")
    ax.set_title("Cabin-ranking paired effects", loc="left", pad=20)
    ax.grid(axis="y")
    present = set(ordered.category)
    handles = [
        plt.Line2D([0], [0], marker="o", linestyle="", color=color, label=category)
        for category, color in CATEGORY_COLORS.items()
        if category in present
    ]
    ax.legend(
        handles=handles,
        frameon=False,
        ncol=len(handles),
        loc="upper center",
        bbox_to_anchor=(0.5, 1.14),
        fontsize=6.5,
        handletextpad=0.35,
        columnspacing=0.9,
    )
    ax.margins(x=0.025)
    fig.subplots_adjust(left=0.10, right=0.995, bottom=0.31, top=0.76)
    save_figure(fig, "cabin_paired_effects")


def write_report(summary: pd.DataFrame, paired: pd.DataFrame) -> None:
    summary_columns = [
        "method",
        "category",
        "ndcg_at_3",
        "ndcg_at_3_ci_low",
        "ndcg_at_3_ci_high",
        "top1_accuracy",
        "choice_regret",
        "weighted_pairwise_accuracy",
    ]
    paired_columns = [
        "method",
        "ours_minus_comparator_ndcg",
        "ci_low",
        "ci_high",
    ]
    text = f"""# 轿厢站位完整策略比较

- 问卷共76个站位场景、378个候选位置和38个独立空间布局；
- 当前锁定测试完整留出7个几何组，共14个场景；同一几何的短/长行程版本不跨集合；
- 比较包含完整三项模型、其余六个非空消融组合、等权公式、五个学习基线和随机排序精确期望；
- 置信区间以几何组为聚类单位进行20,000次bootstrap，不把同一布局的两个问卷场景当作独立样本。

## 指标依据

站位问卷给出的是每个候选位置的分级偏好，而不是物理耗时标签。因此NDCG@3作为主指标，评价机器人给出的前三个位置及其顺序与问卷得票排序的一致性；Top-1作为直观辅助指标，只检查首选是否命中最高票位置。选择遗憾进一步度量首选位置相对最高票位置损失的得票份额，避免把票数接近的首选错误视为与明显错误同样严重；加权成对准确率检查整个候选集合的相对排序。

## 全部策略

{summary[summary_columns].to_markdown(index=False, floatfmt='.4f')}

## 相对Ours的配对NDCG差异

正值表示Ours的NDCG@3更高。

{paired[paired_columns].to_markdown(index=False, floatfmt='.4f')}

## 图

![站位全部策略](figures/cabin_preference_agreement.png)

![站位配对差异](figures/cabin_paired_effects.png)
"""
    (OUTPUT / "STATION_REPORT.md").write_text(text, encoding="utf-8")


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    metrics = load_metrics()
    summary, paired = summarize(metrics)
    metrics.to_csv(OUTPUT / "station_scenario_metrics.csv", index=False)
    summary.to_csv(OUTPUT / "station_strategy_summary.csv", index=False)
    paired.to_csv(OUTPUT / "station_paired_differences.csv", index=False)
    (OUTPUT / "station_protocol.json").write_text(
        json.dumps(
            {
                "questionnaire_scenarios": 76,
                "candidate_positions": 378,
                "independent_geometry_groups": 38,
                "development_geometry_groups": 31,
                "held_out_geometry_groups": 7,
                "held_out_scenarios": 14,
                "bootstrap_unit": "geometry_group",
                "bootstrap_replicates": BOOTSTRAP_REPLICATES,
                "strategies": len(LABELS),
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    plot_complete(summary)
    plot_cabin_subset_comparisons(summary)
    plot_paired(paired)
    write_report(summary, paired)


if __name__ == "__main__":
    main()
