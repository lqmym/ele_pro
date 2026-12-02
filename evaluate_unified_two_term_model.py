#!/usr/bin/env python3
"""Evaluate the requested unified two-term queue/station model.

Queue:
    J_Q = w_A * (delta_floor + rho * direction_conflict)/(1 + rho)
          + (1 - w_A) * visible_queue_pressure

Station:
    J_P = w_A * normalized(door->button->candidate path)
          + (1 - w_A) * nearest-person pressure

The queue experiment uses the frozen multi-origin counterfactual data.  Rho is
selected without opening the test split.  The station experiment uses the
locked geometry-group questionnaire split.
"""

from __future__ import annotations

import argparse
import json
import math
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
RHO_GRID = tuple(
    sorted(
        set(
            [0.0, 0.05, 0.10]
            + [round(value, 2) for value in np.arange(0.20, 2.01, 0.10)]
            + [2.5, 3.0, 4.0, 5.0, 7.5, 10.0]
        )
    )
)
CONSTRAINED_WEIGHTS = np.round(np.arange(0.10, 0.9001, 0.025), 3)
FREE_WEIGHTS = np.round(np.arange(0.0, 1.0001, 0.025), 3)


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
        "--output-dir", type=Path, default=Path("unified_two_term_results_v2_multifloor")
    )
    parser.add_argument("--bootstrap", type=int, default=10000)
    return parser.parse_args()


def add_queue_terms(frame: pd.DataFrame) -> pd.DataFrame:
    output = frame.copy()
    total_intervals = len(sim.FLOOR_LEVELS) - 1
    origin_rank = output.origin_floor.map(sim.floor_rank).to_numpy(dtype=float)
    car_rank = output.car_floor_rank_norm.to_numpy(dtype=float) * total_intervals
    maximum_gap = np.maximum(origin_rank, total_intervals - origin_rank)
    output["normalized_floor_gap"] = np.abs(car_rank - origin_rank) / maximum_gap
    output["direction_conflict"] = (
        (output.correct_approach_side.to_numpy(dtype=int) == 0)
        | (
            (output.car_direction.to_numpy(dtype=int) != 0)
            & (
                output.car_direction.to_numpy(dtype=int)
                != output.robot_direction.to_numpy(dtype=int)
            )
        )
    ).astype(int)
    reconstructed = (
        output.normalized_floor_gap + output.direction_conflict
    ) / 2.0
    if not np.allclose(
        reconstructed, output.formula_context_cost, atol=1e-9, rtol=1e-9
    ):
        raise RuntimeError("Queue access term does not reproduce rho=1 implementation")
    return output


def tie_choices(scores: np.ndarray, seeds: np.ndarray) -> np.ndarray:
    """Apply the benchmark tie rule to [scenario, candidate, parameter]."""
    minima = scores.min(axis=1, keepdims=True)
    tied = np.isclose(scores, minima, atol=1e-10, rtol=1e-10)
    masks = (
        tied[:, 0, :].astype(np.int8)
        + 2 * tied[:, 1, :].astype(np.int8)
        + 4 * tied[:, 2, :].astype(np.int8)
    )
    result = np.zeros_like(masks, dtype=int)
    for scenario_index, seed in enumerate(seeds):
        for mask in np.unique(masks[scenario_index]):
            candidates = [index for index in range(3) if int(mask) & (1 << index)]
            rng = np.random.default_rng(int(seed) + 32452843)
            chosen = candidates[int(rng.integers(0, len(candidates)))]
            result[scenario_index, masks[scenario_index] == mask] = chosen
    return result


def queue_arrays(
    frame: pd.DataFrame, rho: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray, pd.DataFrame]:
    local = frame.sort_values(["scenario_id", "candidate_elevator"]).copy()
    sizes = local.groupby("scenario_id", sort=True).size()
    if not sizes.eq(3).all():
        raise RuntimeError("Every queue scenario must have exactly three candidates")
    count = len(sizes)
    access = (
        local.normalized_floor_gap.to_numpy(dtype=float)
        + rho * local.direction_conflict.to_numpy(dtype=float)
    ) / (1.0 + rho)
    occupancy = local.formula_occupancy_cost.to_numpy(dtype=float)
    terms = np.stack(
        [access.reshape(count, 3), occupancy.reshape(count, 3)], axis=2
    )
    outcomes = local.realized_total_trip_time.to_numpy(dtype=float).reshape(count, 3)
    seeds = (
        local.groupby("scenario_id", sort=True)
        .scenario_seed.first()
        .to_numpy(dtype=np.int64)
    )
    metadata = local.groupby("scenario_id", sort=True).first().reset_index()
    return terms, outcomes, seeds, metadata


def queue_grid_outcomes(
    terms: np.ndarray,
    outcomes: np.ndarray,
    seeds: np.ndarray,
    weights: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    scores = (
        terms[:, :, 0, None] * weights[None, None, :]
        + terms[:, :, 1, None] * (1.0 - weights[None, None, :])
    )
    choices = tie_choices(scores, seeds)
    expanded = np.broadcast_to(outcomes[:, :, None], scores.shape)
    selected = np.take_along_axis(expanded, choices[:, None, :], axis=1).squeeze(1)
    return selected, choices


def fit_queue_weight(
    frame: pd.DataFrame, rho: float, weights: np.ndarray
) -> tuple[float, pd.DataFrame]:
    terms, outcomes, seeds, _ = queue_arrays(frame, rho)
    selected, _ = queue_grid_outcomes(terms, outcomes, seeds, weights)
    oracle = outcomes.min(axis=1)
    records = pd.DataFrame(
        {
            "rho": rho,
            "access_weight": weights,
            "occupancy_weight": 1.0 - weights,
            "mean_total_trip_time": selected.mean(axis=0),
            "mean_oracle_regret": (selected - oracle[:, None]).mean(axis=0),
            "oracle_choice_accuracy": np.mean(
                selected - oracle[:, None] <= 1e-10, axis=0
            ),
        }
    )
    ordered = records.sort_values(
        ["mean_total_trip_time", "mean_oracle_regret"]
    )
    best_time = float(ordered.iloc[0].mean_total_trip_time)
    tied = ordered[
        np.isclose(ordered.mean_total_trip_time, best_time, atol=1e-10, rtol=1e-10)
    ].copy()
    tied["distance_from_balanced"] = np.abs(tied.access_weight - 0.5)
    best = tied.sort_values(
        ["mean_oracle_regret", "distance_from_balanced", "access_weight"]
    ).iloc[0]
    return float(best.access_weight), records


def queue_selected_rows(
    frame: pd.DataFrame,
    rho: float,
    weight: float,
    method_key: str,
    method: str,
) -> pd.DataFrame:
    terms, outcomes, seeds, metadata = queue_arrays(frame, rho)
    selected, choices = queue_grid_outcomes(
        terms, outcomes, seeds, np.asarray([weight], dtype=float)
    )
    choices = choices[:, 0]
    selected = selected[:, 0]
    oracle = outcomes.min(axis=1)
    output = metadata.copy()
    output["candidate_elevator"] = choices
    output["realized_total_trip_time"] = selected
    output["oracle_trip_time"] = oracle
    output["trip_time_regret"] = selected - oracle
    output["oracle_choice"] = output.trip_time_regret <= 1e-10
    output["method_key"] = method_key
    output["method"] = method
    return output


def search_queue_rho(
    development: pd.DataFrame, validation: pd.DataFrame
) -> tuple[float, pd.DataFrame, pd.DataFrame]:
    search_rows = []
    weight_rows = []
    for rho in RHO_GRID:
        weight, table = fit_queue_weight(development, rho, CONSTRAINED_WEIGHTS)
        weight_rows.append(table.assign(split="development"))
        selected = queue_selected_rows(
            validation, rho, weight, "validation", "validation"
        )
        search_rows.append(
            {
                "rho": rho,
                "development_access_weight": weight,
                "development_occupancy_weight": 1.0 - weight,
                "development_mean_trip_time": float(
                    table[table.access_weight == weight].mean_total_trip_time.iloc[0]
                ),
                "validation_mean_trip_time": selected.realized_total_trip_time.mean(),
                "validation_mean_regret": selected.trip_time_regret.mean(),
                "validation_oracle_choice_accuracy": selected.oracle_choice.mean(),
            }
        )
    search = pd.DataFrame(search_rows)
    best = search.sort_values(
        ["validation_mean_trip_time", "validation_mean_regret", "rho"]
    ).iloc[0]
    return float(best.rho), search.sort_values("rho"), pd.concat(weight_rows)


def normalize_reference_booleans(frame: pd.DataFrame) -> pd.DataFrame:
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
    aligned_first, aligned_second = first.align(second, join="inner")
    delta = (aligned_first - aligned_second).to_numpy(dtype=float)
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(delta), size=(replicates, len(delta)))
    estimates = delta[indices].mean(axis=1)
    return {
        "mean_delta": float(delta.mean()),
        "ci_low": float(np.quantile(estimates, 0.025)),
        "ci_high": float(np.quantile(estimates, 0.975)),
    }


def queue_choice_agreement(frame: pd.DataFrame) -> pd.DataFrame:
    baseline = frame[frame.method_key == "two_term_tuned"].set_index("scenario_id")
    rows = []
    for key, group in frame.groupby("method_key", sort=False):
        if key == "two_term_tuned":
            continue
        local = group.set_index("scenario_id").loc[baseline.index]
        delta = (
            baseline.realized_total_trip_time - local.realized_total_trip_time
        )
        same = baseline.candidate_elevator == local.candidate_elevator
        rows.append(
            {
                "comparison_method_key": key,
                "comparison_method": group.method.iloc[0],
                "same_choice_rate": same.mean(),
                "different_choice_scenarios": int((~same).sum()),
                "two_term_faster_scenarios": int((delta < 0).sum()),
                "two_term_slower_scenarios": int((delta > 0).sum()),
                "equal_time_scenarios": int((delta == 0).sum()),
                "mean_two_term_minus_comparison_seconds": delta.mean(),
            }
        )
    return pd.DataFrame(rows)


def add_station_terms(frame: pd.DataFrame) -> pd.DataFrame:
    output = frame.copy()
    denominator = output.groupby("scenario_id").path_length_from_door.transform(
        "max"
    )
    output["access_cost"] = np.where(
        denominator > EPS, output.path_length_from_door / denominator, 0.0
    )
    if not np.allclose(output.access_cost, output.move_cost, atol=1e-10, rtol=1e-10):
        raise RuntimeError("Station path normalization does not reproduce move_cost")
    return output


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
        visible_stop = min(stop, cutoff)
        dcg += float(
            sorted_relevance[start:stop].mean()
            * discounts[start:visible_stop].sum()
        )
        start = stop
    return dcg


def station_metrics_from_scores(
    frame: pd.DataFrame, scores: np.ndarray, method_key: str, method: str
) -> pd.DataFrame:
    scored = frame.copy()
    scored["_score"] = scores
    rows = []
    for scenario_id, group in scored.groupby("scenario_id", sort=False):
        relevance = group.survey_share.to_numpy(dtype=float)
        local_scores = group._score.to_numpy(dtype=float)
        cutoff = min(3, len(group))
        ideal = np.sort(relevance)[::-1][:cutoff]
        discounts = 1.0 / np.log2(np.arange(2, cutoff + 2))
        ideal_dcg = float(np.sum(ideal * discounts))
        selected = np.isclose(
            local_scores, local_scores.max(), atol=1e-10, rtol=1e-10
        )
        best = np.isclose(relevance, relevance.max(), atol=1e-10, rtol=1e-10)
        pair_correct = 0.0
        pair_total = 0.0
        for first in range(len(group)):
            for second in range(first + 1, len(group)):
                relevance_gap = relevance[first] - relevance[second]
                if abs(relevance_gap) <= EPS:
                    continue
                score_gap = local_scores[first] - local_scores[second]
                pair_weight = abs(relevance_gap)
                pair_total += pair_weight
                if abs(score_gap) <= EPS:
                    pair_correct += 0.5 * pair_weight
                elif np.sign(score_gap) == np.sign(relevance_gap):
                    pair_correct += pair_weight
        rows.append(
            {
                "scenario_id": scenario_id,
                "geometry_group": int(group.geometry_group.iloc[0]),
                "grid_size": str(group.grid_size.iloc[0]),
                "ndcg_at_3": expected_dcg_with_ties(
                    relevance, local_scores, cutoff
                )
                / ideal_dcg,
                "choice_regret": float(relevance.max() - relevance[selected].mean()),
                "top1_accuracy": float(np.sum(selected & best) / np.sum(selected)),
                "weighted_pairwise_accuracy": pair_correct / pair_total
                if pair_total > EPS
                else 1.0,
                "method_key": method_key,
                "method": method,
            }
        )
    return pd.DataFrame(rows)


def station_metrics(
    frame: pd.DataFrame, access_weight: float, method_key: str, method: str
) -> pd.DataFrame:
    cost = (
        access_weight * frame.access_cost.to_numpy(dtype=float)
        + (1.0 - access_weight) * frame.social_cost.to_numpy(dtype=float)
    )
    return station_metrics_from_scores(frame, -cost, method_key, method)


def fit_station_weight(
    frame: pd.DataFrame, weights: np.ndarray
) -> tuple[float, pd.DataFrame]:
    rows = []
    for weight in weights:
        metrics = station_metrics(frame, float(weight), "fit", "fit")
        rows.append(
            {
                "access_weight": weight,
                "social_weight": 1.0 - weight,
                "mean_ndcg_at_3": metrics.ndcg_at_3.mean(),
                "mean_choice_regret": metrics.choice_regret.mean(),
                "mean_top1_accuracy": metrics.top1_accuracy.mean(),
                "mean_weighted_pairwise_accuracy": metrics.weighted_pairwise_accuracy.mean(),
            }
        )
    table = pd.DataFrame(rows)
    ordered = table.sort_values(
        ["mean_ndcg_at_3", "mean_choice_regret"], ascending=[False, True]
    )
    best_ndcg = float(ordered.iloc[0].mean_ndcg_at_3)
    tied = ordered[
        np.isclose(ordered.mean_ndcg_at_3, best_ndcg, atol=1e-10, rtol=1e-10)
    ].copy()
    tied["distance_from_balanced"] = np.abs(tied.access_weight - 0.5)
    best = tied.sort_values(
        ["mean_choice_regret", "distance_from_balanced", "access_weight"]
    ).iloc[0]
    return float(best.access_weight), table


def current_three_term_station(frame: pd.DataFrame) -> pd.DataFrame:
    utility = (
        frame[["move_utility", "occupancy_utility", "context_utility"]]
        .to_numpy(dtype=float)
        @ np.asarray([0.2, 0.7, 0.1])
    )
    return station_metrics_from_scores(
        frame,
        utility,
        "current_three_term",
        "Current unified three-term formula",
    )


def station_summary(frame: pd.DataFrame) -> pd.DataFrame:
    return (
        frame.groupby(["method_key", "method"], as_index=False)
        .agg(
            ndcg_at_3=("ndcg_at_3", "mean"),
            choice_regret=("choice_regret", "mean"),
            top1_accuracy=("top1_accuracy", "mean"),
            weighted_pairwise_accuracy=("weighted_pairwise_accuracy", "mean"),
            test_scenarios=("scenario_id", "nunique"),
            test_groups=("geometry_group", "nunique"),
        )
        .sort_values("ndcg_at_3", ascending=False)
    )


def make_figures(
    output_dir: Path,
    rho_search: pd.DataFrame,
    selected_rho: float,
    queue_result: pd.DataFrame,
    station_result: pd.DataFrame,
) -> None:
    figures = output_dir / "figures"
    figures.mkdir(parents=True, exist_ok=True)

    fig, ax = plt.subplots(figsize=(9.0, 5.3))
    ax.plot(
        rho_search.rho,
        rho_search.development_mean_trip_time,
        marker="o",
        markersize=4,
        label="Development",
    )
    ax.plot(
        rho_search.rho,
        rho_search.validation_mean_trip_time,
        marker="s",
        markersize=4,
        label="Validation",
    )
    ax.axvline(1.0, color="#777777", linestyle="--", label="rho=1")
    ax.axvline(
        selected_rho,
        color="#009E73",
        linestyle=":",
        label=f"selected rho={selected_rho:g}",
    )
    ax.set_xscale("symlog", linthresh=0.1)
    ax.set_xlabel(r"Direction-conflict strength $\rho_D$")
    ax.set_ylabel("Mean total trip time (s)")
    ax.set_title("Two-term queue model: direction-strength selection")
    ax.grid(alpha=0.25)
    ax.legend()
    fig.savefig(figures / "figure_1_queue_rho_search.png", dpi=220, bbox_inches="tight")
    fig.savefig(figures / "figure_1_queue_rho_search.pdf", bbox_inches="tight")
    plt.close(fig)

    queue_keys = [
        "oracle",
        "learning_observable",
        "two_term_tuned",
        "two_term_rho_1",
        "current_three_term",
        "access_only",
        "occupancy_only",
        "random",
    ]
    local = queue_result[queue_result.method_key.isin(queue_keys)].copy()
    local["_order"] = local.method_key.map(
        {key: index for index, key in enumerate(queue_keys)}
    )
    local = local.sort_values("_order")
    fig, ax = plt.subplots(figsize=(10.5, 6.5))
    colors = [
        "#0072B2" if key == "two_term_tuned" else "#000000" if key == "oracle" else "#D55E00" if key == "learning_observable" else "#888888"
        for key in local.method_key
    ]
    bars = ax.barh(local.method, local.mean_total_trip_time, color=colors)
    ax.invert_yaxis()
    ax.set_xlabel("Mean total trip time (s)")
    ax.set_title("Independent multi-floor queue test")
    ax.grid(axis="x", alpha=0.25)
    for bar, value in zip(bars, local.mean_total_trip_time):
        ax.text(value + 0.2, bar.get_y() + bar.get_height() / 2, f"{value:.2f}", va="center")
    fig.savefig(figures / "figure_2_queue_two_term_ablation.png", dpi=220, bbox_inches="tight")
    fig.savefig(figures / "figure_2_queue_two_term_ablation.pdf", bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10.0, 5.8))
    local = station_result.sort_values("ndcg_at_3")
    colors = [
        "#0072B2" if key == "two_term" else "#D55E00" if key == "learning_ltr" else "#888888"
        for key in local.method_key
    ]
    bars = ax.barh(local.method, local.ndcg_at_3, color=colors)
    ax.set_xlabel("NDCG@3 (higher is better)")
    ax.set_title("Held-out station questionnaire geometries")
    ax.set_xlim(0.55, 0.96)
    ax.grid(axis="x", alpha=0.25)
    for bar, value in zip(bars, local.ndcg_at_3):
        ax.text(value + 0.005, bar.get_y() + bar.get_height() / 2, f"{value:.3f}", va="center")
    fig.savefig(figures / "figure_3_station_two_term_ablation.png", dpi=220, bbox_inches="tight")
    fig.savefig(figures / "figure_3_station_two_term_ablation.pdf", bbox_inches="tight")
    plt.close(fig)


def markdown_table(frame: pd.DataFrame, columns: list[str]) -> str:
    local = frame[columns].copy()
    for column in local.columns:
        if pd.api.types.is_float_dtype(local[column]):
            local[column] = local[column].map(lambda value: f"{value:.4f}")
    return local.to_markdown(index=False)


def write_report(
    output_dir: Path,
    selected_rho: float,
    queue_weight: float,
    queue_free_weight: float,
    queue_rho1_weight: float,
    queue_summary_table: pd.DataFrame,
    queue_agreement: pd.DataFrame,
    queue_comparisons: dict[str, Any],
    station_weight: float,
    station_free_weight: float,
    station_summary_table: pd.DataFrame,
    station_comparisons: dict[str, Any],
) -> None:
    queue_two_time = float(
        queue_summary_table[
            queue_summary_table.method_key == "two_term_tuned"
        ].mean_total_trip_time.iloc[0]
    )
    queue_access_time = float(
        queue_summary_table[
            queue_summary_table.method_key == "access_only"
        ].mean_total_trip_time.iloc[0]
    )
    station_two_ndcg = float(
        station_summary_table[
            station_summary_table.method_key == "two_term"
        ].ndcg_at_3.iloc[0]
    )
    station_three_ndcg = float(
        station_summary_table[
            station_summary_table.method_key == "current_three_term"
        ].ndcg_at_3.iloc[0]
    )
    report = rf"""# 统一二项模型实验报告

## 最终测试模型

统一总成本为

$$
J_s(c)=w_A^s\phi_A^s(c)+(1-w_A^s)\phi_B^s(c).
$$

排队场景：

$$
\phi_A^Q(c)=\frac{{\delta_Q(c)+\rho_D I_Q(c)}}{{1+\rho_D}},
\qquad
\phi_B^Q(c)=\frac{{N_c}}{{N_c+N_{{\mathrm{{cap}}}}}}.
$$

站位场景：

$$
\phi_A^P(c)=
\frac{{d_{{\mathrm E}}(p_{{\mathrm{{door}}}},p_{{\mathrm{{button}}}})+d_{{\mathrm E}}(p_{{\mathrm{{button}}}},p_c)}}
{{\max_j L_P(j)}},
$$

$$
\phi_B^P(c)=
\frac{{d_{{\mathrm{{personal}}}}^\gamma}}
{{d_{{\min}}(c)^\gamma+d_{{\mathrm{{personal}}}}^\gamma}}.
$$

两边都是“候选接入代价＋当前人际占用压力”，只使用一个场景权重 $w_A^s$。

## 排队场景

方向强度仅用开发/验证数据选择为

$$
\boxed{{\rho_D={selected_rho:g}}}.
$$

开发+验证数据重新拟合得到

$$
\boxed{{w_A^Q={queue_weight:.3f},\qquad 1-w_A^Q={1.0-queue_weight:.3f}}}.
$$

若取消“两项权重均至少0.10”的约束，自由最优为 $w_A^Q={queue_free_weight:.3f}$。固定当前方向强度 $\rho_D=1$ 时，最优接入权重为 $w_A^Q={queue_rho1_weight:.3f}$。

{markdown_table(queue_summary_table, ['method', 'mean_total_trip_time', 'p95_total_trip_time', 'mean_oracle_regret', 'oracle_choice_accuracy'])}

关键配对结果（前者减后者，单位秒）：

```json
{json.dumps(queue_comparisons, indent=2, ensure_ascii=False)}
```

完整二项式为 **{queue_two_time:.3f} s**，仅接入项为 **{queue_access_time:.3f} s**；两者平均只差 **{queue_two_time-queue_access_time:+.3f} s**。逐场选门一致率及胜负次数如下：

{markdown_table(queue_agreement, ['comparison_method', 'same_choice_rate', 'different_choice_scenarios', 'two_term_faster_scenarios', 'two_term_slower_scenarios', 'mean_two_term_minus_comparison_seconds'])}

![排队方向强度搜索](figures/figure_1_queue_rho_search.png)

![排队二项消融](figures/figure_2_queue_two_term_ablation.png)

## 站位场景

开发几何组上得到

$$
\boxed{{w_A^P={station_weight:.3f},\qquad 1-w_A^P={1.0-station_weight:.3f}}}.
$$

取消正权重约束后的最优值为 $w_A^P={station_free_weight:.3f}$。

{markdown_table(station_summary_table, ['method', 'ndcg_at_3', 'choice_regret', 'top1_accuracy', 'weighted_pairwise_accuracy'])}

站位NDCG@3配对结果（前者减后者）：

```json
{json.dumps(station_comparisons, indent=2, ensure_ascii=False)}
```

![站位二项消融](figures/figure_3_station_two_term_ablation.png)

## 结论口径

- 排队主指标是独立场景下机器人到达目标楼层的总耗时，越低越好。
- 站位主指标是问卷偏好排序的NDCG@3，越高越好。
- 完整二项模型必须与两个单项消融分别比较；否则不能证明两项都有必要。
- 学习模型只作为同信息或相近信息条件下的性能参照，不属于统一公式的一部分。
- 排队二项式与仅接入项几乎相同，当前耗时实验不能证明队列项带来增益。
- 站位二项式的NDCG@3为 {station_two_ndcg:.4f}，低于原三项式的 {station_three_ndcg:.4f}；它优于仅路径项，但相对仅社交距离项的提升尚不显著。
- 因此这版二项式可以作为更简洁、跨场景形式更一致的模型，但现有结果不支持宣称其性能优于三项式或学习模型。
"""
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    queue = add_queue_terms(pd.read_csv(args.queue_data))
    development = queue[queue.split == "development"].copy()
    validation = queue[queue.split == "validation"].copy()
    combined = queue[queue.split.isin(["development", "validation"])].copy()
    test = queue[queue.split == "test"].copy()

    selected_rho, rho_search, queue_weight_search = search_queue_rho(
        development, validation
    )
    queue_weight, combined_weight_table = fit_queue_weight(
        combined, selected_rho, CONSTRAINED_WEIGHTS
    )
    queue_free_weight, queue_free_table = fit_queue_weight(
        combined, selected_rho, FREE_WEIGHTS
    )
    queue_rho1_weight, queue_rho1_table = fit_queue_weight(
        combined, 1.0, CONSTRAINED_WEIGHTS
    )

    queue_outputs = [
        queue_selected_rows(
            test,
            selected_rho,
            queue_weight,
            "two_term_tuned",
            rf"Unified two-term ($\rho_D={selected_rho:g}$)",
        ),
        queue_selected_rows(
            test,
            1.0,
            queue_rho1_weight,
            "two_term_rho_1",
            r"Unified two-term ($\rho_D=1$)",
        ),
        queue_selected_rows(
            test,
            selected_rho,
            1.0,
            "access_only",
            "Ablation: access term only",
        ),
        queue_selected_rows(
            test,
            selected_rho,
            0.0,
            "occupancy_only",
            "Ablation: occupancy term only",
        ),
    ]
    references = normalize_reference_booleans(pd.read_csv(args.queue_reference))
    mapping = {
        "ours": ("current_three_term", "Current three-term formula"),
        "random_forest_observable": (
            "learning_observable",
            "Random Forest (full observable; validation-selected)",
        ),
        "oracle": ("oracle", "Full-information one-step oracle"),
        "random": ("random", "Random choice (50-seed mean)"),
    }
    for old_key, (new_key, label) in mapping.items():
        local = references[references.method_key == old_key].copy()
        local["method_key"] = new_key
        local["method"] = label
        queue_outputs.append(local)
    queue_scenarios = pd.concat(queue_outputs, ignore_index=True, sort=False)
    queue_result = queue_summary(queue_scenarios)
    queue_agreement = queue_choice_agreement(queue_scenarios)

    indexed_queue = {
        key: group.set_index("scenario_id").realized_total_trip_time
        for key, group in queue_scenarios.groupby("method_key")
    }
    queue_comparisons = {
        "two_term_minus_three_term": paired_bootstrap(
            indexed_queue["two_term_tuned"],
            indexed_queue["current_three_term"],
            args.bootstrap,
            SEED + 10,
        ),
        "two_term_minus_access_only": paired_bootstrap(
            indexed_queue["two_term_tuned"],
            indexed_queue["access_only"],
            args.bootstrap,
            SEED + 20,
        ),
        "two_term_minus_occupancy_only": paired_bootstrap(
            indexed_queue["two_term_tuned"],
            indexed_queue["occupancy_only"],
            args.bootstrap,
            SEED + 30,
        ),
        "two_term_minus_learning": paired_bootstrap(
            indexed_queue["two_term_tuned"],
            indexed_queue["learning_observable"],
            args.bootstrap,
            SEED + 40,
        ),
    }

    split = json.loads(args.split_file.read_text(encoding="utf-8"))
    station = add_station_terms(pd.read_csv(args.station_data))
    station_development = station[
        station.geometry_group.isin(split["station_development_geometry_groups"])
    ].copy()
    station_test = station[
        station.geometry_group.isin(split["station_test_geometry_groups"])
    ].copy()
    station_weight, station_weight_table = fit_station_weight(
        station_development, CONSTRAINED_WEIGHTS
    )
    station_free_weight, station_free_table = fit_station_weight(
        station_development, FREE_WEIGHTS
    )
    station_outputs = [
        station_metrics(
            station_test,
            station_weight,
            "two_term",
            "Unified two-term formula",
        ),
        station_metrics(
            station_test,
            1.0,
            "access_only",
            "Ablation: access path only",
        ),
        station_metrics(
            station_test,
            0.0,
            "social_only",
            "Ablation: social-distance term only",
        ),
        current_three_term_station(station_test),
    ]
    learning_station = pd.read_csv(args.station_learning_reference)
    learning_station = learning_station[
        learning_station.method_key == "pairwise_ltr"
    ].copy()
    learning_station["method_key"] = "learning_ltr"
    learning_station["method"] = "Pairwise learning-to-rank"
    station_outputs.append(learning_station)
    station_scenarios = pd.concat(station_outputs, ignore_index=True, sort=False)
    station_result = station_summary(station_scenarios)

    indexed_station = {
        key: group.set_index("scenario_id").ndcg_at_3
        for key, group in station_scenarios.groupby("method_key")
    }
    station_comparisons = {
        "two_term_minus_three_term": paired_bootstrap(
            indexed_station["two_term"],
            indexed_station["current_three_term"],
            args.bootstrap,
            SEED + 50,
        ),
        "two_term_minus_access_only": paired_bootstrap(
            indexed_station["two_term"],
            indexed_station["access_only"],
            args.bootstrap,
            SEED + 60,
        ),
        "two_term_minus_social_only": paired_bootstrap(
            indexed_station["two_term"],
            indexed_station["social_only"],
            args.bootstrap,
            SEED + 70,
        ),
        "two_term_minus_learning_ltr": paired_bootstrap(
            indexed_station["two_term"],
            indexed_station["learning_ltr"],
            args.bootstrap,
            SEED + 80,
        ),
    }

    rho_search.to_csv(args.output_dir / "queue_rho_selection.csv", index=False)
    queue_weight_search.to_csv(
        args.output_dir / "queue_development_weight_search.csv", index=False
    )
    pd.concat(
        [
            combined_weight_table.assign(search="constrained_selected_rho"),
            queue_free_table.assign(search="free_selected_rho"),
            queue_rho1_table.assign(search="constrained_rho_1"),
        ],
        ignore_index=True,
    ).to_csv(args.output_dir / "queue_final_weight_search.csv", index=False)
    queue_scenarios.to_csv(args.output_dir / "queue_test_scenarios.csv", index=False)
    queue_result.to_csv(args.output_dir / "queue_test_summary.csv", index=False)
    queue_agreement.to_csv(
        args.output_dir / "queue_choice_agreement.csv", index=False
    )
    station_weight_table.to_csv(
        args.output_dir / "station_development_weight_search.csv", index=False
    )
    station_free_table.to_csv(
        args.output_dir / "station_free_weight_search.csv", index=False
    )
    station_scenarios.to_csv(
        args.output_dir / "station_test_scenarios.csv", index=False
    )
    station_result.to_csv(args.output_dir / "station_test_summary.csv", index=False)
    (args.output_dir / "selected_parameters.json").write_text(
        json.dumps(
            {
                "queue_rho": selected_rho,
                "queue_access_weight": queue_weight,
                "queue_occupancy_weight": 1.0 - queue_weight,
                "queue_free_access_weight": queue_free_weight,
                "queue_rho_1_access_weight": queue_rho1_weight,
                "station_access_weight": station_weight,
                "station_social_weight": 1.0 - station_weight,
                "station_free_access_weight": station_free_weight,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (args.output_dir / "paired_comparisons.json").write_text(
        json.dumps(
            {"queue": queue_comparisons, "station": station_comparisons},
            indent=2,
        ),
        encoding="utf-8",
    )
    make_figures(
        args.output_dir, rho_search, selected_rho, queue_result, station_result
    )
    write_report(
        args.output_dir,
        selected_rho,
        queue_weight,
        queue_free_weight,
        queue_rho1_weight,
        queue_result,
        queue_agreement,
        queue_comparisons,
        station_weight,
        station_free_weight,
        station_result,
        station_comparisons,
    )
    print("QUEUE")
    print(queue_result.to_string(index=False))
    print("\nSTATION")
    print(station_result.to_string(index=False))
    print("\nPARAMETERS")
    print((args.output_dir / "selected_parameters.json").read_text())
    print(f"report: {args.output_dir / 'REPORT.md'}")


if __name__ == "__main__":
    main()
