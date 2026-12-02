#!/usr/bin/env python3
"""Evaluate a unified interaction-constrained access policy.

For both queue selection and cabin positioning the policy applies the same
lexicographic rule:

1. minimize the number of violated interaction/context constraints;
2. minimize normalized violation magnitude;
3. minimize normalized access cost.

Therefore, whenever a fully feasible candidate exists, the policy is exactly
"minimize access cost subject to social and context constraints".  The first
two keys only define a deterministic fallback when no feasible candidate exists.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
import pandas as pd

import simulate_integrated_elevator_benchmark as sim

matplotlib.use("Agg")
import matplotlib.pyplot as plt


SEED = 20260916
EPS = 1e-12
SOCIAL_THRESHOLD = 0.5
QUEUE_ANCHORS = tuple(range(2, 10))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--queue-data",
        type=Path,
        default=Path("multifloor_learning_gap_results_v1/queue_counterfactuals.csv"),
    )
    parser.add_argument(
        "--queue-reference",
        type=Path,
        default=Path("multifloor_learning_gap_results_v1/test_selected_rows.csv"),
    )
    parser.add_argument(
        "--station-data",
        type=Path,
        default=Path(
            "unified_three_term_results_v11_single_robot_reset/"
            "station_engineered_terms.csv"
        ),
    )
    parser.add_argument(
        "--split-file",
        type=Path,
        default=Path(
            "unified_three_term_results_v11_single_robot_reset/data_split.json"
        ),
    )
    parser.add_argument(
        "--station-learning-reference",
        type=Path,
        default=Path("learning_baseline_results_v1/station_test_scenario_metrics.csv"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("unified_constrained_results_v1"),
    )
    parser.add_argument("--bootstrap", type=int, default=10000)
    return parser.parse_args()


def seeded_tie_index(group: pd.DataFrame, tied: np.ndarray) -> int:
    seed_column = "scenario_seed" if "scenario_seed" in group.columns else None
    if seed_column:
        seed = int(group[seed_column].iloc[0])
    else:
        seed = int(abs(hash(str(group.scenario_id.iloc[0]))) % (2**31 - 1))
    rng = np.random.default_rng(seed + 32452843)
    return int(tied[int(rng.integers(0, len(tied)))])


def lexicographic_keys(
    access: np.ndarray,
    social: np.ndarray,
    conflict: np.ndarray,
    threshold: float,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    social_violation = social > threshold + EPS
    violation_count = conflict.astype(int) + social_violation.astype(int)
    social_excess = np.maximum(0.0, social - threshold) / max(
        1.0 - threshold, EPS
    )
    violation_magnitude = conflict.astype(float) + social_excess
    feasible = (conflict == 0) & (~social_violation)
    return violation_count, violation_magnitude, access, feasible


def lexicographic_best_indices(
    access: np.ndarray,
    social: np.ndarray,
    conflict: np.ndarray,
    threshold: float,
) -> tuple[np.ndarray, np.ndarray]:
    count, magnitude, access_key, feasible = lexicographic_keys(
        access, social, conflict, threshold
    )
    order = np.lexsort((access_key, magnitude, count))
    best = order[0]
    tied = np.flatnonzero(
        (count == count[best])
        & np.isclose(magnitude, magnitude[best], atol=1e-10, rtol=1e-10)
        & np.isclose(access_key, access_key[best], atol=1e-10, rtol=1e-10)
    )
    return tied, feasible


def add_queue_dimensions(frame: pd.DataFrame, queue_anchor: int) -> pd.DataFrame:
    output = frame.copy()
    intervals = len(sim.FLOOR_LEVELS) - 1
    origin_rank = output.origin_floor.map(sim.floor_rank).to_numpy(dtype=float)
    car_rank = output.car_floor_rank_norm.to_numpy(dtype=float) * intervals
    maximum_gap = np.maximum(origin_rank, intervals - origin_rank)
    output["constraint_access_cost"] = np.abs(car_rank - origin_rank) / maximum_gap
    output["constraint_social_cost"] = output.visible_queue_length / (
        output.visible_queue_length + queue_anchor
    )
    output["constraint_context_conflict"] = (
        (output.correct_approach_side.to_numpy(dtype=int) == 0)
        | (
            (output.car_direction.to_numpy(dtype=int) != 0)
            & (
                output.car_direction.to_numpy(dtype=int)
                != output.robot_direction.to_numpy(dtype=int)
            )
        )
    ).astype(int)
    return output


def select_queue_policy(
    frame: pd.DataFrame,
    queue_anchor: int,
    method_key: str,
    method: str,
    use_social_constraint: bool = True,
    use_context_constraint: bool = True,
) -> pd.DataFrame:
    local = add_queue_dimensions(frame, queue_anchor)
    selected_rows = []
    for _, group in local.groupby("scenario_id", sort=False):
        access = group.constraint_access_cost.to_numpy(dtype=float)
        social = (
            group.constraint_social_cost.to_numpy(dtype=float)
            if use_social_constraint
            else np.zeros(len(group), dtype=float)
        )
        conflict = (
            group.constraint_context_conflict.to_numpy(dtype=int)
            if use_context_constraint
            else np.zeros(len(group), dtype=int)
        )
        tied, feasible = lexicographic_best_indices(
            access, social, conflict, SOCIAL_THRESHOLD
        )
        row = group.iloc[seeded_tie_index(group, tied)].copy()
        row["feasible_candidate_count"] = int(feasible.sum())
        row["fallback_used"] = not bool(feasible.any())
        row["selected_social_violation"] = bool(
            row.constraint_social_cost > SOCIAL_THRESHOLD + EPS
        )
        row["selected_context_violation"] = bool(
            row.constraint_context_conflict > 0
        )
        selected_rows.append(row)
    output = pd.DataFrame(selected_rows).reset_index(drop=True)
    oracle = frame.groupby("scenario_id").realized_total_trip_time.min()
    output["oracle_trip_time"] = output.scenario_id.map(oracle)
    output["trip_time_regret"] = (
        output.realized_total_trip_time - output.oracle_trip_time
    )
    output["oracle_choice"] = output.trip_time_regret <= 1e-10
    output["method_key"] = method_key
    output["method"] = method
    output["queue_anchor"] = queue_anchor
    return output


def normalize_reference(frame: pd.DataFrame) -> pd.DataFrame:
    output = frame.copy()
    output["oracle_choice"] = output.oracle_choice.astype(str).map(
        {"True": 1.0, "False": 0.0, "1.0": 1.0, "0.0": 0.0}
    )
    return output


def queue_summary(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for key, group in frame.groupby("method_key", sort=False):
        rows.append(
            {
                "method_key": key,
                "method": group.method.iloc[0],
                "mean_total_trip_time": group.realized_total_trip_time.mean(),
                "p95_total_trip_time": group.realized_total_trip_time.quantile(0.95),
                "mean_wait_after_join": pd.to_numeric(
                    group.get("realized_wait_after_join"), errors="coerce"
                ).mean(),
                "mean_social_exposure": pd.to_numeric(
                    group.get("realized_social_exposure"), errors="coerce"
                ).mean(),
                "mean_visible_queue": pd.to_numeric(
                    group.get("visible_queue_length"), errors="coerce"
                ).mean(),
                "direction_conflict_rate": pd.to_numeric(
                    group.get("constraint_context_conflict"), errors="coerce"
                ).mean(),
                "social_violation_rate": pd.to_numeric(
                    group.get("selected_social_violation"), errors="coerce"
                ).mean(),
                "fallback_rate": pd.to_numeric(
                    group.get("fallback_used"), errors="coerce"
                ).mean(),
                "mean_oracle_regret": group.trip_time_regret.mean(),
                "oracle_choice_accuracy": pd.to_numeric(
                    group.oracle_choice, errors="coerce"
                ).mean(),
                "test_scenarios": group.scenario_id.nunique(),
            }
        )
    return pd.DataFrame(rows).sort_values("mean_total_trip_time")


def paired_bootstrap(
    first: pd.Series,
    second: pd.Series,
    replicates: int,
    seed: int,
) -> dict[str, float]:
    first, second = first.align(second, join="inner")
    delta = (first - second).to_numpy(dtype=float)
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(delta), size=(replicates, len(delta)))
    means = delta[indices].mean(axis=1)
    return {
        "mean_delta": float(delta.mean()),
        "ci_low": float(np.quantile(means, 0.025)),
        "ci_high": float(np.quantile(means, 0.975)),
    }


def expected_dcg_with_ties(
    relevance: np.ndarray, scores: np.ndarray, cutoff: int
) -> float:
    order = np.argsort(-scores, kind="mergesort")
    sorted_scores = scores[order]
    sorted_relevance = relevance[order]
    discounts = 1.0 / np.log2(np.arange(2, cutoff + 2))
    dcg = 0.0
    start = 0
    while start < len(order) and start < cutoff:
        stop = start + 1
        while stop < len(order) and np.isclose(
            sorted_scores[stop], sorted_scores[start], atol=1e-10, rtol=1e-10
        ):
            stop += 1
        dcg += float(
            sorted_relevance[start:stop].mean()
            * discounts[start : min(stop, cutoff)].sum()
        )
        start = stop
    return dcg


def station_scores_for_constraint(
    group: pd.DataFrame,
    use_social_constraint: bool,
    use_context_constraint: bool,
) -> tuple[np.ndarray, np.ndarray]:
    access = group.move_cost.to_numpy(dtype=float)
    social = (
        group.social_cost.to_numpy(dtype=float)
        if use_social_constraint
        else np.zeros(len(group), dtype=float)
    )
    conflict = (
        group.flow_conflict_indicator.to_numpy(dtype=int)
        if use_context_constraint
        else np.zeros(len(group), dtype=int)
    )
    count, magnitude, access_key, feasible = lexicographic_keys(
        access, social, conflict, SOCIAL_THRESHOLD
    )
    order = np.lexsort((access_key, magnitude, count))
    scores = np.zeros(len(group), dtype=float)
    rank = 0
    previous: tuple[float, float, float] | None = None
    for index in order:
        key = (float(count[index]), float(magnitude[index]), float(access[index]))
        if previous is not None and not (
            key[0] == previous[0]
            and np.isclose(key[1], previous[1], atol=1e-10, rtol=1e-10)
            and np.isclose(key[2], previous[2], atol=1e-10, rtol=1e-10)
        ):
            rank += 1
        scores[index] = -rank
        previous = key
    return scores, feasible


def station_scenario_metrics(
    frame: pd.DataFrame,
    method_key: str,
    method: str,
    score_mode: str,
    use_social_constraint: bool = True,
    use_context_constraint: bool = True,
) -> pd.DataFrame:
    rows = []
    for scenario_id, group in frame.groupby("scenario_id", sort=False):
        if score_mode == "constraint":
            scores, feasible = station_scores_for_constraint(
                group, use_social_constraint, use_context_constraint
            )
        elif score_mode == "three_term":
            scores = (
                group[["move_utility", "occupancy_utility", "context_utility"]]
                .to_numpy(dtype=float)
                @ np.asarray([0.2, 0.7, 0.1])
            )
            feasible = (
                (group.social_cost.to_numpy(dtype=float) <= SOCIAL_THRESHOLD + EPS)
                & (group.flow_conflict_indicator.to_numpy(dtype=int) == 0)
            )
        elif score_mode == "two_term":
            scores = -(
                0.2 * group.move_cost.to_numpy(dtype=float)
                + 0.8 * group.social_cost.to_numpy(dtype=float)
            )
            feasible = (
                (group.social_cost.to_numpy(dtype=float) <= SOCIAL_THRESHOLD + EPS)
                & (group.flow_conflict_indicator.to_numpy(dtype=int) == 0)
            )
        else:
            raise ValueError(score_mode)
        relevance = group.survey_share.to_numpy(dtype=float)
        cutoff = min(3, len(group))
        ideal = np.sort(relevance)[::-1][:cutoff]
        discounts = 1.0 / np.log2(np.arange(2, cutoff + 2))
        ideal_dcg = float(np.sum(ideal * discounts))
        chosen = np.isclose(scores, scores.max(), atol=1e-10, rtol=1e-10)
        best = np.isclose(relevance, relevance.max(), atol=1e-10, rtol=1e-10)
        pair_correct = 0.0
        pair_total = 0.0
        for first in range(len(group)):
            for second in range(first + 1, len(group)):
                relevance_gap = relevance[first] - relevance[second]
                if abs(relevance_gap) <= EPS:
                    continue
                score_gap = scores[first] - scores[second]
                weight = abs(relevance_gap)
                pair_total += weight
                if abs(score_gap) <= EPS:
                    pair_correct += 0.5 * weight
                elif np.sign(score_gap) == np.sign(relevance_gap):
                    pair_correct += weight
        selected_social = group.social_cost.to_numpy(dtype=float)[chosen]
        selected_conflict = group.flow_conflict_indicator.to_numpy(dtype=float)[chosen]
        selected_access = group.move_cost.to_numpy(dtype=float)[chosen]
        rows.append(
            {
                "scenario_id": scenario_id,
                "geometry_group": int(group.geometry_group.iloc[0]),
                "grid_size": str(group.grid_size.iloc[0]),
                "ndcg_at_3": expected_dcg_with_ties(relevance, scores, cutoff)
                / ideal_dcg,
                "choice_regret": float(relevance.max() - relevance[chosen].mean()),
                "top1_accuracy": float(np.sum(chosen & best) / np.sum(chosen)),
                "weighted_pairwise_accuracy": pair_correct / pair_total
                if pair_total > EPS
                else 1.0,
                "selected_access_cost": float(selected_access.mean()),
                "selected_social_cost": float(selected_social.mean()),
                "selected_flow_conflict": float(selected_conflict.mean()),
                "selected_social_violation": float(
                    np.mean(selected_social > SOCIAL_THRESHOLD + EPS)
                ),
                "fallback_used": float(not feasible.any()),
                "method_key": method_key,
                "method": method,
            }
        )
    return pd.DataFrame(rows)


def station_summary(frame: pd.DataFrame) -> pd.DataFrame:
    return (
        frame.groupby(["method_key", "method"], as_index=False)
        .agg(
            ndcg_at_3=("ndcg_at_3", "mean"),
            choice_regret=("choice_regret", "mean"),
            top1_accuracy=("top1_accuracy", "mean"),
            weighted_pairwise_accuracy=("weighted_pairwise_accuracy", "mean"),
            selected_access_cost=("selected_access_cost", "mean"),
            selected_social_cost=("selected_social_cost", "mean"),
            flow_conflict_rate=("selected_flow_conflict", "mean"),
            social_violation_rate=("selected_social_violation", "mean"),
            fallback_rate=("fallback_used", "mean"),
            test_scenarios=("scenario_id", "nunique"),
            test_groups=("geometry_group", "nunique"),
        )
        .sort_values("ndcg_at_3", ascending=False)
    )


def make_figures(
    output_dir: Path,
    queue_result: pd.DataFrame,
    queue_sensitivity: pd.DataFrame,
    station_result: pd.DataFrame,
) -> None:
    figures = output_dir / "figures"
    figures.mkdir(parents=True, exist_ok=True)

    keys = [
        "oracle",
        "learning_observable",
        "current_three_term",
        "constraint_comfort",
        "constraint_capacity",
        "access_only",
        "random",
    ]
    local = queue_result[queue_result.method_key.isin(keys)].copy()
    local["_order"] = local.method_key.map({key: i for i, key in enumerate(keys)})
    local = local.sort_values("_order")
    fig, ax = plt.subplots(figsize=(10.4, 6.2))
    colors = [
        "#0072B2" if key.startswith("constraint") else "#D55E00" if key == "learning_observable" else "#000000" if key == "oracle" else "#888888"
        for key in local.method_key
    ]
    bars = ax.barh(local.method, local.mean_total_trip_time, color=colors)
    ax.invert_yaxis()
    ax.set_xlabel("Mean total trip time (s)")
    ax.set_title("Queue: interaction-constrained access policy")
    ax.grid(axis="x", alpha=0.25)
    for bar, value in zip(bars, local.mean_total_trip_time):
        ax.text(value + 0.2, bar.get_y() + bar.get_height() / 2, f"{value:.2f}", va="center")
    fig.savefig(figures / "figure_1_queue_constrained_comparison.png", dpi=220, bbox_inches="tight")
    fig.savefig(figures / "figure_1_queue_constrained_comparison.pdf", bbox_inches="tight")
    plt.close(fig)

    fig, left = plt.subplots(figsize=(9.0, 5.3))
    right = left.twinx()
    left.plot(
        queue_sensitivity.queue_anchor,
        queue_sensitivity.mean_total_trip_time,
        marker="o",
        color="#0072B2",
        label="Trip time",
    )
    right.plot(
        queue_sensitivity.queue_anchor,
        queue_sensitivity.mean_visible_queue,
        marker="s",
        color="#D55E00",
        label="Selected visible queue",
    )
    left.set_xlabel(r"Queue interaction anchor $N_0$")
    left.set_ylabel("Mean total trip time (s)", color="#0072B2")
    right.set_ylabel("Mean selected queue length", color="#D55E00")
    left.set_xticks(list(QUEUE_ANCHORS))
    left.grid(alpha=0.25)
    left.set_title("Queue threshold sensitivity at fixed social limit 0.5")
    lines = left.lines + right.lines
    left.legend(lines, [line.get_label() for line in lines], loc="best")
    fig.savefig(figures / "figure_2_queue_anchor_sensitivity.png", dpi=220, bbox_inches="tight")
    fig.savefig(figures / "figure_2_queue_anchor_sensitivity.pdf", bbox_inches="tight")
    plt.close(fig)

    local = station_result.sort_values("ndcg_at_3")
    fig, ax = plt.subplots(figsize=(10.3, 6.0))
    colors = [
        "#0072B2" if key == "constraint_full" else "#D55E00" if key == "learning_ltr" else "#888888"
        for key in local.method_key
    ]
    bars = ax.barh(local.method, local.ndcg_at_3, color=colors)
    ax.set_xlabel("NDCG@3 (higher is better)")
    ax.set_title("Station: social- and flow-constrained access")
    ax.set_xlim(0.45, 0.96)
    ax.grid(axis="x", alpha=0.25)
    for bar, value in zip(bars, local.ndcg_at_3):
        ax.text(value + 0.005, bar.get_y() + bar.get_height() / 2, f"{value:.3f}", va="center")
    fig.savefig(figures / "figure_3_station_constrained_comparison.png", dpi=220, bbox_inches="tight")
    fig.savefig(figures / "figure_3_station_constrained_comparison.pdf", bbox_inches="tight")
    plt.close(fig)


def markdown_table(frame: pd.DataFrame, columns: list[str]) -> str:
    local = frame[columns].copy()
    for column in local.columns:
        if pd.api.types.is_float_dtype(local[column]):
            local[column] = local[column].map(lambda value: f"{value:.4f}")
    return local.to_markdown(index=False)


def write_report(
    output_dir: Path,
    queue_result: pd.DataFrame,
    queue_sensitivity: pd.DataFrame,
    queue_comparisons: dict[str, Any],
    station_result: pd.DataFrame,
    station_comparisons: dict[str, Any],
) -> None:
    report = rf"""# 统一交互约束接入模型实验报告

## 模型

两个场景使用相同决策规则：

$$
c_s^*=\arg\min_c A_s(c)
\quad\mathrm{{s.t.}}\quad
S_s(c)\leq 0.5,\qquad C_s(c)=0.
$$

当不存在同时满足两个约束的候选时，依次最小化：约束违反数量、归一化违反程度、接入代价。该回退规则在测试前固定。

排队使用

$$
A_Q=\frac{{\Delta f}}{{\Delta f_{{\max}}}},\qquad
S_Q=\frac{{N_c}}{{N_c+N_0}},\qquad
C_Q=I_Q.
$$

站位使用

$$
A_P=\frac{{L_P}}{{\max_jL_P(j)}},\qquad
S_P=\frac{{d_0^\gamma}}{{d_{{\min}}^\gamma+d_0^\gamma}},\qquad
C_P=I_{{\mathrm{{flow}}}}.
$$

## 排队独立测试

容量基线使用 $N_0=9$；舒适性敏感版本使用 $N_0=4$。由于 $S_Q\leq0.5\Leftrightarrow N_c\leq N_0$，两者含义明确。

{markdown_table(queue_result, ['method', 'mean_total_trip_time', 'p95_total_trip_time', 'mean_visible_queue', 'direction_conflict_rate', 'social_violation_rate', 'fallback_rate', 'mean_oracle_regret'])}

关键耗时配对结果（约束模型减比较方法，单位秒）：

```json
{json.dumps(queue_comparisons, indent=2, ensure_ascii=False)}
```

锚点敏感性：

{markdown_table(queue_sensitivity, ['queue_anchor', 'mean_total_trip_time', 'mean_visible_queue', 'direction_conflict_rate', 'social_violation_rate', 'fallback_rate'])}

![排队比较](figures/figure_1_queue_constrained_comparison.png)

![排队锚点敏感性](figures/figure_2_queue_anchor_sensitivity.png)

## 站位留出问卷测试

{markdown_table(station_result, ['method', 'ndcg_at_3', 'choice_regret', 'top1_accuracy', 'selected_social_cost', 'flow_conflict_rate', 'social_violation_rate', 'fallback_rate'])}

关键NDCG@3配对结果（完整约束模型减比较方法）：

```json
{json.dumps(station_comparisons, indent=2, ensure_ascii=False)}
```

![站位比较](figures/figure_3_station_constrained_comparison.png)

## 解释

- 约束模型是否值得采用，不能只看总耗时或NDCG，还必须检查它是否确实降低方向、人流和社交边界违规。
- $N_0=9$ 是容量锚点；$N_0=4$ 只是依据当前常态3--5人队列设置的敏感性版本，不应在没有现场调查时宣称为通用舒适阈值。
- 学习模型仍只作为性能参照，不读取调度接口的条件与多楼层实验保持一致。

## 结论

- 容量锚点 $N_0=9$ 与“只约束方向后最小化楼层差”逐场完全相同，说明当前测试分布中容量社交约束没有被激活。
- 舒适锚点 $N_0=4$ 只带来很小的队列人数和社交暴露变化，耗时与容量版本基本一致，尚不足以构成独立优势。
- 站位完整约束模型显著优于单独社交约束、单独人流约束和仅接入路径，说明社交距离与人流信息都有作用。
- 但站位完整约束模型仍低于旧三项式，而且两者选择后的社交违规率和人流冲突率相同，因此没有形成“更低违规且相近准确率”的Pareto改进。
- 该实验支持保留方向和人流信息，但不支持用当前硬约束规则替代旧三项式。
"""
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    queue = pd.read_csv(args.queue_data)
    test = queue[queue.split == "test"].copy()
    constraint_capacity = select_queue_policy(
        test,
        9,
        "constraint_capacity",
        "Constrained access (capacity anchor N0=9)",
    )
    constraint_comfort = select_queue_policy(
        test,
        4,
        "constraint_comfort",
        "Constrained access (comfort anchor N0=4)",
    )
    access_only = select_queue_policy(
        test,
        9,
        "access_only",
        "Ablation: access only",
        use_social_constraint=False,
        use_context_constraint=False,
    )
    context_access = select_queue_policy(
        test,
        9,
        "context_access",
        "Ablation: context-constrained access",
        use_social_constraint=False,
        use_context_constraint=True,
    )
    references = normalize_reference(pd.read_csv(args.queue_reference))
    outputs = [constraint_capacity, constraint_comfort, access_only, context_access]
    reference_mapping = {
        "ours": ("current_three_term", "Current three-term formula"),
        "random_forest_observable": (
            "learning_observable",
            "Random Forest (full observable; validation-selected)",
        ),
        "oracle": ("oracle", "Full-information one-step oracle"),
        "random": ("random", "Random choice (50-seed mean)"),
    }
    for old_key, (new_key, label) in reference_mapping.items():
        local = references[references.method_key == old_key].copy()
        if old_key != "random":
            local = add_queue_dimensions(local, 9)
            local["selected_social_violation"] = (
                local.constraint_social_cost > SOCIAL_THRESHOLD + EPS
            )
            local["selected_context_violation"] = (
                local.constraint_context_conflict > 0
            )
        local["method_key"] = new_key
        local["method"] = label
        outputs.append(local)
    queue_scenarios = pd.concat(outputs, ignore_index=True, sort=False)
    queue_result = queue_summary(queue_scenarios)

    sensitivity_rows = []
    for anchor in QUEUE_ANCHORS:
        selected = select_queue_policy(
            test, anchor, f"anchor_{anchor}", f"Queue anchor {anchor}"
        )
        summary = queue_summary(selected).iloc[0].to_dict()
        summary["queue_anchor"] = anchor
        sensitivity_rows.append(summary)
    queue_sensitivity = pd.DataFrame(sensitivity_rows).sort_values("queue_anchor")

    indexed_queue = {
        key: group.set_index("scenario_id").realized_total_trip_time
        for key, group in queue_scenarios.groupby("method_key")
    }
    queue_comparisons = {}
    for primary in ("constraint_capacity", "constraint_comfort"):
        for comparator in (
            "current_three_term",
            "learning_observable",
            "access_only",
            "context_access",
        ):
            queue_comparisons[f"{primary}_minus_{comparator}"] = paired_bootstrap(
                indexed_queue[primary],
                indexed_queue[comparator],
                args.bootstrap,
                SEED + len(queue_comparisons),
            )
    capacity_indexed = constraint_capacity.set_index("scenario_id")
    comfort_indexed = constraint_comfort.set_index("scenario_id")
    queue_comparisons["comfort_minus_capacity_social_exposure"] = paired_bootstrap(
        comfort_indexed.realized_social_exposure,
        capacity_indexed.realized_social_exposure,
        args.bootstrap,
        SEED + 50,
    )
    queue_comparisons["comfort_minus_capacity_visible_queue"] = paired_bootstrap(
        comfort_indexed.visible_queue_length,
        capacity_indexed.visible_queue_length,
        args.bootstrap,
        SEED + 51,
    )

    split = json.loads(args.split_file.read_text(encoding="utf-8"))
    station = pd.read_csv(args.station_data)
    station_test = station[
        station.geometry_group.isin(split["station_test_geometry_groups"])
    ].copy()
    station_outputs = [
        station_scenario_metrics(
            station_test,
            "constraint_full",
            "Unified social+flow constrained access",
            "constraint",
        ),
        station_scenario_metrics(
            station_test,
            "constraint_social_only",
            "Ablation: social-constrained access",
            "constraint",
            use_context_constraint=False,
        ),
        station_scenario_metrics(
            station_test,
            "constraint_flow_only",
            "Ablation: flow-constrained access",
            "constraint",
            use_social_constraint=False,
        ),
        station_scenario_metrics(
            station_test,
            "access_only",
            "Ablation: access only",
            "constraint",
            use_social_constraint=False,
            use_context_constraint=False,
        ),
        station_scenario_metrics(
            station_test,
            "current_three_term",
            "Current unified three-term formula",
            "three_term",
        ),
        station_scenario_metrics(
            station_test,
            "current_two_term",
            "Current weighted two-term formula",
            "two_term",
        ),
    ]
    learning = pd.read_csv(args.station_learning_reference)
    learning = learning[learning.method_key == "pairwise_ltr"].copy()
    learning["method_key"] = "learning_ltr"
    learning["method"] = "Pairwise learning-to-rank"
    for column in (
        "selected_access_cost",
        "selected_social_cost",
        "selected_flow_conflict",
        "selected_social_violation",
        "fallback_used",
    ):
        learning[column] = np.nan
    station_outputs.append(learning)
    station_scenarios = pd.concat(station_outputs, ignore_index=True, sort=False)
    station_result = station_summary(station_scenarios)

    indexed_station = {
        key: group.set_index("scenario_id").ndcg_at_3
        for key, group in station_scenarios.groupby("method_key")
    }
    station_comparisons = {}
    for comparator in (
        "current_three_term",
        "current_two_term",
        "constraint_social_only",
        "constraint_flow_only",
        "access_only",
        "learning_ltr",
    ):
        station_comparisons[f"constraint_full_minus_{comparator}"] = paired_bootstrap(
            indexed_station["constraint_full"],
            indexed_station[comparator],
            args.bootstrap,
            SEED + 100 + len(station_comparisons),
        )

    queue_scenarios.to_csv(args.output_dir / "queue_test_scenarios.csv", index=False)
    queue_result.to_csv(args.output_dir / "queue_test_summary.csv", index=False)
    queue_sensitivity.to_csv(
        args.output_dir / "queue_anchor_sensitivity.csv", index=False
    )
    station_scenarios.to_csv(
        args.output_dir / "station_test_scenarios.csv", index=False
    )
    station_result.to_csv(args.output_dir / "station_test_summary.csv", index=False)
    (args.output_dir / "paired_comparisons.json").write_text(
        json.dumps(
            {"queue": queue_comparisons, "station": station_comparisons},
            indent=2,
        ),
        encoding="utf-8",
    )
    (args.output_dir / "configuration.json").write_text(
        json.dumps(
            {
                "social_threshold": SOCIAL_THRESHOLD,
                "capacity_queue_anchor": 9,
                "comfort_sensitivity_queue_anchor": 4,
                "fallback": [
                    "violation_count",
                    "normalized_violation_magnitude",
                    "access_cost",
                ],
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    make_figures(args.output_dir, queue_result, queue_sensitivity, station_result)
    write_report(
        args.output_dir,
        queue_result,
        queue_sensitivity,
        queue_comparisons,
        station_result,
        station_comparisons,
    )
    print("QUEUE")
    print(queue_result.to_string(index=False))
    print("\nQUEUE SENSITIVITY")
    print(queue_sensitivity.to_string(index=False))
    print("\nSTATION")
    print(station_result.to_string(index=False))
    print(f"report: {args.output_dir / 'REPORT.md'}")


if __name__ == "__main__":
    main()
