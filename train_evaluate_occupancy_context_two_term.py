#!/usr/bin/env python3
"""Train and evaluate the occupancy--context unified two-term model.

This program is independent of the older training/evaluation drivers.  It does
not import or call them.  Queue weights are trained on frozen, per-door
counterfactual outcomes from the floor-balanced simulator benchmark.  Station
terms are rebuilt directly from the raw questionnaire CSV.

Unified model (costs, lower is better):

    J_s(c) = w_occ^s * phi_occ^s(c) + (1 - w_occ^s) * phi_ctx^s(c)

The held-out queue and station test sets are never used to select weights.
"""

from __future__ import annotations

import argparse
import ast
import json
import math
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt


EPS = 1e-12
SEED = 20260916
STATION_SPLIT_SEED = 20260911
STATION_TEST_GROUPS = (5, 11, 13, 17, 23, 35, 37)
OLD_QUEUE_WEIGHTS = (0.15, 0.10, 0.75)
OLD_STATION_WEIGHTS = (0.20, 0.70, 0.10)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Train the unified occupancy-plus-context two-term model."
    )
    parser.add_argument(
        "--queue-counterfactuals",
        type=Path,
        default=Path("multifloor_learning_gap_results_v1/queue_counterfactuals.csv"),
    )
    parser.add_argument(
        "--queue-learning-selections",
        type=Path,
        default=Path("multifloor_learning_gap_results_v1/test_selected_rows.csv"),
    )
    parser.add_argument(
        "--station-raw",
        type=Path,
        default=Path("training_dataset_merge_new_1102.csv"),
    )
    parser.add_argument(
        "--station-learning-metrics",
        type=Path,
        default=Path("learning_baseline_results_v1/station_test_scenario_metrics.csv"),
    )
    parser.add_argument("--weight-step", type=float, default=0.005)
    parser.add_argument("--bootstrap", type=int, default=10000)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("occupancy_context_two_term_results_v1"),
    )
    return parser.parse_args()


def weight_grid(step: float) -> np.ndarray:
    units = int(round(1.0 / step))
    if step <= 0 or not np.isclose(units * step, 1.0):
        raise ValueError("weight-step must be positive and divide 1 exactly")
    return np.arange(units + 1, dtype=float) / units


def deterministic_selected_rows(
    frame: pd.DataFrame,
    scores: np.ndarray,
    method_key: str,
    label: str,
) -> pd.DataFrame:
    """Choose minimum-cost door with the benchmark's seeded uniform tie-break."""
    scored = frame.copy()
    scored["_score"] = np.asarray(scores, dtype=float)
    indices: list[int] = []
    for _, group in scored.groupby("scenario_id", sort=False):
        values = group._score.to_numpy(dtype=float)
        optimum = values.min()
        tied = np.flatnonzero(
            np.isclose(values, optimum, atol=1e-10, rtol=1e-10)
        )
        rng = np.random.default_rng(int(group.scenario_seed.iloc[0]) + 32452843)
        indices.append(int(group.index[tied[int(rng.integers(0, len(tied)))]]) )
    chosen = scored.loc[indices].copy().reset_index(drop=True)
    oracle = frame.groupby("scenario_id").realized_total_trip_time.min()
    chosen["oracle_trip_time"] = chosen.scenario_id.map(oracle)
    chosen["trip_time_regret"] = (
        chosen.realized_total_trip_time - chosen.oracle_trip_time
    )
    chosen["oracle_choice"] = chosen.trip_time_regret <= 1e-10
    chosen["method_key"] = method_key
    chosen["method"] = label
    return chosen


def queue_two_term_selection(
    frame: pd.DataFrame,
    occupancy_weight: float,
    method_key: str,
    label: str,
) -> pd.DataFrame:
    context_weight = 1.0 - occupancy_weight
    scores = (
        occupancy_weight * frame.formula_occupancy_cost.to_numpy(dtype=float)
        + context_weight * frame.formula_context_cost.to_numpy(dtype=float)
    )
    return deterministic_selected_rows(frame, scores, method_key, label)


def queue_old_three_term(frame: pd.DataFrame) -> pd.DataFrame:
    scores = frame[
        [
            "formula_movement_cost",
            "formula_occupancy_cost",
            "formula_context_cost",
        ]
    ].to_numpy(dtype=float) @ np.asarray(OLD_QUEUE_WEIGHTS)
    return deterministic_selected_rows(
        frame,
        scores,
        "old_three_term",
        "Previous unified three-term formula",
    )


def queue_search_table(
    queue: pd.DataFrame, weights: np.ndarray
) -> tuple[pd.DataFrame, float]:
    development = queue[queue.split == "development"].copy()
    validation = queue[queue.split == "validation"].copy()
    rows: list[dict[str, float]] = []
    for occupancy_weight in weights:
        summaries: dict[str, pd.DataFrame] = {}
        for split_name, split_frame in (
            ("development", development),
            ("validation", validation),
        ):
            summaries[split_name] = queue_two_term_selection(
                split_frame,
                float(occupancy_weight),
                "candidate",
                "candidate",
            )
        pooled = pd.concat(list(summaries.values()), ignore_index=True)
        rows.append(
            {
                "occupancy_weight": float(occupancy_weight),
                "context_weight": float(1.0 - occupancy_weight),
                "development_mean_trip_time": float(
                    summaries["development"].realized_total_trip_time.mean()
                ),
                "validation_mean_trip_time": float(
                    summaries["validation"].realized_total_trip_time.mean()
                ),
                "pooled_training_mean_trip_time": float(
                    pooled.realized_total_trip_time.mean()
                ),
                "pooled_training_social_exposure": float(
                    pooled.realized_social_exposure.mean()
                ),
                "pooled_training_oracle_accuracy": float(
                    pooled.oracle_choice.mean()
                ),
            }
        )
    table = pd.DataFrame(rows)
    # Both development and validation are training data.  Pooling the two
    # disjoint panels avoids selecting a discontinuous door rule from a small
    # validation panel.  Test data are not referenced here.
    selected = table.sort_values(
        [
            "pooled_training_mean_trip_time",
            "pooled_training_social_exposure",
            "occupancy_weight",
        ]
    ).iloc[0]
    return table, float(selected.occupancy_weight)


def random_queue_reference(test: pd.DataFrame, replicates: int = 50) -> pd.DataFrame:
    parts: list[pd.DataFrame] = []
    for replicate in range(replicates):
        rows = []
        for _, group in test.groupby("scenario_id", sort=False):
            rng = np.random.default_rng(
                int(group.scenario_seed.iloc[0]) + 99173 + replicate * 1000003
            )
            rows.append(group.iloc[int(rng.integers(0, len(group)))])
        part = pd.DataFrame(rows)
        part["replicate"] = replicate
        parts.append(part)
    all_rows = pd.concat(parts, ignore_index=True)
    metadata = test.groupby("scenario_id", as_index=False).first()[
        [
            "scenario_id",
            "scenario_seed",
            "split",
            "origin_floor",
            "destination_floor",
            "load_level",
            "traffic_regime",
        ]
    ]
    averaged = all_rows.groupby("scenario_id", as_index=False).agg(
        realized_total_trip_time=("realized_total_trip_time", "mean"),
        realized_wait_after_join=("realized_wait_after_join", "mean"),
        realized_social_exposure=("realized_social_exposure", "mean"),
        completed=("completed", "mean"),
    )
    averaged = metadata.merge(averaged, on="scenario_id")
    oracle = test.groupby("scenario_id").realized_total_trip_time.min()
    averaged["oracle_trip_time"] = averaged.scenario_id.map(oracle)
    averaged["trip_time_regret"] = (
        averaged.realized_total_trip_time - averaged.oracle_trip_time
    )
    averaged["oracle_choice"] = np.nan
    averaged["method_key"] = "random_50"
    averaged["method"] = "Random choice (50-seed mean)"
    return averaged


def queue_oracle(test: pd.DataFrame) -> pd.DataFrame:
    return deterministic_selected_rows(
        test,
        test.realized_total_trip_time.to_numpy(dtype=float),
        "oracle",
        "Full-information one-step oracle",
    )


def load_learning_queue_reference(path: Path, test: pd.DataFrame) -> pd.DataFrame:
    learned = pd.read_csv(path)
    learned = learned[learned.method_key == "random_forest_observable"].copy()
    if learned.scenario_id.nunique() != test.scenario_id.nunique():
        raise ValueError("Learning baseline does not use the locked queue test panel")
    learned["method_key"] = "learning_rf_observable"
    learned["method"] = "Random Forest (validation-selected observable baseline)"
    return learned


def summarize_queue(selected: pd.DataFrame) -> pd.DataFrame:
    def numeric_mean(series: pd.Series) -> float:
        def normalize(value: Any) -> Any:
            if isinstance(value, (bool, np.bool_)):
                return float(value)
            if isinstance(value, str) and value.lower() in {"true", "false"}:
                return float(value.lower() == "true")
            return value

        normalized = series.map(normalize)
        return float(pd.to_numeric(normalized, errors="coerce").mean())

    rows: list[dict[str, Any]] = []
    for method_key, group in selected.groupby("method_key", sort=False):
        rows.append(
            {
                "method_key": method_key,
                "method": str(group.method.iloc[0]),
                "mean_total_trip_time": float(group.realized_total_trip_time.mean()),
                "median_total_trip_time": float(
                    group.realized_total_trip_time.median()
                ),
                "p95_total_trip_time": float(
                    group.realized_total_trip_time.quantile(0.95)
                ),
                "mean_wait_after_join": float(group.realized_wait_after_join.mean()),
                "mean_social_exposure": float(
                    group.realized_social_exposure.mean()
                ),
                "mean_oracle_regret": float(group.trip_time_regret.mean()),
                "oracle_choice_accuracy": numeric_mean(group.oracle_choice),
                "completion_rate": numeric_mean(group.completed),
                "test_scenarios": int(group.scenario_id.nunique()),
            }
        )
    return pd.DataFrame(rows).sort_values("mean_total_trip_time")


def position_to_cell(position: int, cols: int) -> tuple[int, int]:
    zero = position - 1
    return zero // cols, cols - 1 - (zero % cols)


def station_context_cost(position: int, rows: int, cols: int) -> float:
    row, col = position_to_cell(position, cols)
    corners = ((0, 0), (0, cols - 1), (rows - 1, 0), (rows - 1, cols - 1))
    corner_distance = min(
        math.hypot(row - local_row, col - local_col)
        for local_row, local_col in corners
    )
    maximum = max(
        min(
            math.hypot(local_row - corner_row, local_col - corner_col)
            for corner_row, corner_col in corners
        )
        for local_row in range(rows)
        for local_col in range(cols)
    )
    normalized = corner_distance / maximum if maximum > EPS else 0.0
    center_col = (cols - 1) / 2.0
    flow_conflict = int(abs(col - center_col) <= 0.5 + EPS)
    return float((normalized + flow_conflict) / 2.0)


def load_station_raw(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path).copy()
    required = {
        "scenario_id",
        "option_pos",
        "rows",
        "cols",
        "occupied_pos",
        "path_length_from_door",
        "min_dist_to_occupied",
        "popularity_score",
    }
    missing = sorted(required - set(frame.columns))
    if missing:
        raise ValueError(f"Station questionnaire is missing columns: {missing}")
    frame["grid_size"] = (
        frame.rows.astype(int).astype(str) + "x" + frame.cols.astype(int).astype(str)
    )
    frame["_occupied"] = frame.occupied_pos.map(
        lambda value: tuple(sorted(int(item) for item in ast.literal_eval(str(value))))
    )
    signatures: dict[Any, tuple[Any, ...]] = {}
    for scenario_id, group in frame.groupby("scenario_id", sort=False):
        signatures[scenario_id] = (
            int(group.rows.iloc[0]),
            int(group.cols.iloc[0]),
            tuple(group._occupied.iloc[0]),
            tuple(sorted(group.option_pos.astype(int).tolist())),
        )
    frame["geometry_group"] = pd.factorize(
        frame.scenario_id.map(signatures), sort=True
    )[0]
    total = frame.groupby("scenario_id").popularity_score.transform("sum")
    frame["survey_share"] = np.where(
        total > EPS, frame.popularity_score / total, 0.0
    )
    has_people = frame._occupied.map(bool)
    distance_m = frame.min_dist_to_occupied.to_numpy(dtype=float) * 0.8
    frame["occupancy_cost"] = np.where(
        has_people.to_numpy(), 1.2 / (distance_m + 1.2), 0.0
    )
    frame["context_cost"] = [
        station_context_cost(int(position), int(rows), int(cols))
        for position, rows, cols in zip(frame.option_pos, frame.rows, frame.cols)
    ]
    maximum_path = frame.groupby("scenario_id").path_length_from_door.transform("max")
    frame["movement_cost"] = np.where(
        maximum_path > EPS, frame.path_length_from_door / maximum_path, 0.0
    )
    return frame.drop(columns="_occupied")


def expected_dcg_with_ties(
    relevance: np.ndarray, costs: np.ndarray, cutoff: int
) -> float:
    order = np.argsort(costs, kind="mergesort")
    sorted_costs = costs[order]
    sorted_relevance = relevance[order]
    discounts = 1.0 / np.log2(np.arange(2, cutoff + 2))
    dcg = 0.0
    start = 0
    while start < len(order) and start < cutoff:
        stop = start + 1
        while stop < len(order) and np.isclose(
            sorted_costs[stop], sorted_costs[start], atol=1e-10, rtol=1e-10
        ):
            stop += 1
        visible_stop = min(stop, cutoff)
        dcg += float(
            sorted_relevance[start:stop].mean()
            * discounts[start:visible_stop].sum()
        )
        start = stop
    return dcg


def station_scenario_metrics(
    frame: pd.DataFrame,
    costs: np.ndarray,
    method_key: str,
    label: str,
) -> pd.DataFrame:
    scored = frame.copy()
    scored["_cost"] = np.asarray(costs, dtype=float)
    rows: list[dict[str, Any]] = []
    for scenario_id, group in scored.groupby("scenario_id", sort=False):
        relevance = group.survey_share.to_numpy(dtype=float)
        local_costs = group._cost.to_numpy(dtype=float)
        cutoff = min(3, len(group))
        ideal = np.sort(relevance)[::-1][:cutoff]
        discounts = 1.0 / np.log2(np.arange(2, cutoff + 2))
        ideal_dcg = float(np.sum(ideal * discounts))
        ndcg = (
            expected_dcg_with_ties(relevance, local_costs, cutoff) / ideal_dcg
            if ideal_dcg > EPS
            else 0.0
        )
        selected = np.isclose(
            local_costs, local_costs.min(), atol=1e-10, rtol=1e-10
        )
        true_best = np.isclose(
            relevance, relevance.max(), atol=1e-10, rtol=1e-10
        )
        selected_popularity = float(relevance[selected].mean())
        top1 = float(np.sum(selected & true_best) / np.sum(selected))
        pair_correct = 0.0
        pair_total = 0.0
        for first in range(len(group)):
            for second in range(first + 1, len(group)):
                relevance_gap = relevance[first] - relevance[second]
                if abs(relevance_gap) <= EPS:
                    continue
                utility_gap = -local_costs[first] + local_costs[second]
                pair_weight = abs(relevance_gap)
                pair_total += pair_weight
                if abs(utility_gap) <= EPS:
                    pair_correct += 0.5 * pair_weight
                elif np.sign(utility_gap) == np.sign(relevance_gap):
                    pair_correct += pair_weight
        rows.append(
            {
                "scenario_id": scenario_id,
                "geometry_group": int(group.geometry_group.iloc[0]),
                "grid_size": str(group.grid_size.iloc[0]),
                "ndcg_at_3": ndcg,
                "choice_regret": float(relevance.max() - selected_popularity),
                "top1_accuracy": top1,
                "weighted_pairwise_accuracy": (
                    pair_correct / pair_total if pair_total > EPS else 1.0
                ),
                "method_key": method_key,
                "method": label,
            }
        )
    return pd.DataFrame(rows)


def station_two_term_metrics(
    frame: pd.DataFrame,
    occupancy_weight: float,
    method_key: str,
    label: str,
) -> pd.DataFrame:
    costs = (
        occupancy_weight * frame.occupancy_cost.to_numpy(dtype=float)
        + (1.0 - occupancy_weight) * frame.context_cost.to_numpy(dtype=float)
    )
    return station_scenario_metrics(frame, costs, method_key, label)


def station_search_table(
    development: pd.DataFrame, weights: np.ndarray
) -> tuple[pd.DataFrame, float]:
    rows: list[dict[str, float]] = []
    for occupancy_weight in weights:
        metrics = station_two_term_metrics(
            development,
            float(occupancy_weight),
            "candidate",
            "candidate",
        )
        rows.append(
            {
                "occupancy_weight": float(occupancy_weight),
                "context_weight": float(1.0 - occupancy_weight),
                "development_ndcg_at_3": float(metrics.ndcg_at_3.mean()),
                "development_choice_regret": float(metrics.choice_regret.mean()),
                "development_top1_accuracy": float(metrics.top1_accuracy.mean()),
                "development_weighted_pairwise_accuracy": float(
                    metrics.weighted_pairwise_accuracy.mean()
                ),
            }
        )
    table = pd.DataFrame(rows)
    table["distance_from_equal"] = abs(table.occupancy_weight - 0.5)
    selected = table.sort_values(
        [
            "development_ndcg_at_3",
            "development_choice_regret",
            "development_weighted_pairwise_accuracy",
            "distance_from_equal",
        ],
        ascending=[False, True, False, True],
    ).iloc[0]
    return table.drop(columns="distance_from_equal"), float(selected.occupancy_weight)


def station_old_three_term(frame: pd.DataFrame) -> pd.DataFrame:
    costs = frame[
        ["movement_cost", "occupancy_cost", "context_cost"]
    ].to_numpy(dtype=float) @ np.asarray(OLD_STATION_WEIGHTS)
    return station_scenario_metrics(
        frame,
        costs,
        "old_three_term",
        "Previous unified three-term formula",
    )


def load_station_learning_reference(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path)
    if "method_key" in frame.columns:
        frame = frame[frame.method_key == "pairwise_ltr"].copy()
    else:
        frame = frame[
            frame.method.str.contains("learning-to-rank", case=False, regex=False)
        ].copy()
    frame["method_key"] = "learning_ltr"
    frame["method"] = "Pairwise learning-to-rank"
    return frame


def summarize_station(metrics: pd.DataFrame) -> pd.DataFrame:
    return (
        metrics.groupby(["method_key", "method"], as_index=False)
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


def paired_bootstrap(
    frame: pd.DataFrame,
    reference_key: str,
    metric: str,
    cluster: str,
    replicates: int,
    seed: int,
) -> pd.DataFrame:
    clustered = frame.groupby([cluster, "method_key"], as_index=False)[metric].mean()
    pivot = clustered.pivot(index=cluster, columns="method_key", values=metric)
    if reference_key not in pivot.columns:
        raise ValueError(f"Missing reference method: {reference_key}")
    rng = np.random.default_rng(seed)
    rows: list[dict[str, Any]] = []
    labels = frame.groupby("method_key").method.first().to_dict()
    for method_key in sorted(pivot.columns):
        if method_key == reference_key:
            continue
        local = pivot[[reference_key, method_key]].dropna()
        delta = (
            local[method_key].to_numpy(dtype=float)
            - local[reference_key].to_numpy(dtype=float)
        )
        indices = rng.integers(0, len(delta), size=(replicates, len(delta)))
        samples = delta[indices].mean(axis=1)
        rows.append(
            {
                "reference_key": reference_key,
                "method_key": method_key,
                "method": labels.get(method_key, method_key),
                f"delta_{metric}": float(delta.mean()),
                "ci_low": float(np.quantile(samples, 0.025)),
                "ci_high": float(np.quantile(samples, 0.975)),
                "clusters": int(len(delta)),
            }
        )
    return pd.DataFrame(rows).sort_values(f"delta_{metric}")


def save_figures(
    output_dir: Path,
    queue_search: pd.DataFrame,
    queue_summary: pd.DataFrame,
    station_search: pd.DataFrame,
    station_summary: pd.DataFrame,
    queue_weight: float,
    station_weight: float,
) -> None:
    figures = output_dir / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )

    fig, ax = plt.subplots(figsize=(8.4, 5.2))
    ax.plot(
        queue_search.occupancy_weight,
        queue_search.development_mean_trip_time,
        label="Development",
        color="#0072B2",
    )
    ax.plot(
        queue_search.occupancy_weight,
        queue_search.validation_mean_trip_time,
        label="Validation",
        color="#E69F00",
    )
    ax.plot(
        queue_search.occupancy_weight,
        queue_search.pooled_training_mean_trip_time,
        label="Pooled training",
        color="#009E73",
        linewidth=2.2,
    )
    ax.axvline(queue_weight, color="#D55E00", linestyle="--", label="Selected")
    ax.set_xlabel("Occupancy-pressure weight")
    ax.set_ylabel("Mean trip time (s)")
    ax.set_title("Queue two-term weight search (test set untouched)")
    ax.grid(alpha=0.25)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(figures / "figure_1_queue_weight_search.png", dpi=300)
    fig.savefig(figures / "figure_1_queue_weight_search.pdf")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9.2, 5.4))
    local = queue_summary.copy().sort_values("mean_total_trip_time")
    ax.barh(local.method, local.mean_total_trip_time, color="#0072B2")
    ax.invert_yaxis()
    ax.set_xlabel("Mean release-to-destination time (s)")
    ax.set_title("Queue held-out comparison (220 floor-balanced scenarios)")
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    fig.savefig(figures / "figure_2_queue_test_comparison.png", dpi=300)
    fig.savefig(figures / "figure_2_queue_test_comparison.pdf")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8.4, 5.2))
    ax.plot(
        station_search.occupancy_weight,
        station_search.development_ndcg_at_3,
        color="#0072B2",
        linewidth=2.0,
    )
    ax.axvline(station_weight, color="#D55E00", linestyle="--", label="Selected")
    ax.set_xlabel("Occupancy-pressure weight")
    ax.set_ylabel("Development NDCG@3")
    ax.set_title("Station two-term weight search (held-out groups untouched)")
    ax.grid(alpha=0.25)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(figures / "figure_3_station_weight_search.png", dpi=300)
    fig.savefig(figures / "figure_3_station_weight_search.pdf")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9.2, 5.2))
    local = station_summary.copy().sort_values("ndcg_at_3")
    ax.barh(local.method, local.ndcg_at_3, color="#E69F00")
    ax.set_xlim(0.6, 1.0)
    ax.set_xlabel("NDCG@3")
    ax.set_title("Station held-out comparison (7 independent geometry groups)")
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    fig.savefig(figures / "figure_4_station_test_comparison.png", dpi=300)
    fig.savefig(figures / "figure_4_station_test_comparison.pdf")
    plt.close(fig)


def markdown_table(frame: pd.DataFrame, columns: list[str]) -> str:
    return frame[columns].to_markdown(index=False, floatfmt=".4f")


def write_report(
    output_dir: Path,
    queue_weight: float,
    station_weight: float,
    queue_summary: pd.DataFrame,
    queue_pairs: pd.DataFrame,
    station_summary: pd.DataFrame,
    station_pairs: pd.DataFrame,
    audit: dict[str, Any],
) -> None:
    queue_index = queue_summary.set_index("method_key")
    station_index = station_summary.set_index("method_key")
    queue_pair_index = queue_pairs.set_index("method_key")
    station_pair_index = station_pairs.set_index("method_key")
    queue_new = float(queue_index.loc["new_two_term", "mean_total_trip_time"])
    queue_context = float(queue_index.loc["context_only", "mean_total_trip_time"])
    queue_occupancy = float(queue_index.loc["occupancy_only", "mean_total_trip_time"])
    station_new = float(station_index.loc["new_two_term", "ndcg_at_3"])
    station_context = float(station_index.loc["context_only", "ndcg_at_3"])
    station_occupancy = float(station_index.loc["occupancy_only", "ndcg_at_3"])
    queue_table = markdown_table(
        queue_summary,
        [
            "method",
            "mean_total_trip_time",
            "p95_total_trip_time",
            "mean_social_exposure",
            "mean_oracle_regret",
            "oracle_choice_accuracy",
        ],
    )
    station_table = markdown_table(
        station_summary,
        [
            "method",
            "ndcg_at_3",
            "choice_regret",
            "top1_accuracy",
            "weighted_pairwise_accuracy",
        ],
    )
    queue_pair_table = markdown_table(
        queue_pairs,
        ["method", "delta_realized_total_trip_time", "ci_low", "ci_high"],
    )
    station_pair_table = markdown_table(
        station_pairs,
        ["method", "delta_ndcg_at_3", "ci_low", "ci_high"],
    )
    report = rf"""# 占用压力—情境冲突统一二项模型：独立权重训练报告

## 1. 模型

两个场景统一使用旧三项模型的第2、3项：

$$
J_s(c)=w_{{\mathrm{{occ}}}}^s\,\phi_{{\mathrm{{occ}}}}^s(c)
+\left(1-w_{{\mathrm{{occ}}}}^s\right)\phi_{{\mathrm{{ctx}}}}^s(c),
\qquad s\in\{{Q,P\}}.
$$

排队的占用压力是可见队长饱和函数，情境冲突是归一化楼层差与方向冲突；站位的占用压力是最近人员距离饱和函数，情境冲突是角落距离与固定人流走廊冲突。所有项均为无量纲成本，越小越好。

## 2. 数据隔离

- 排队：{audit['queue_development_scenarios']}个开发场景和{audit['queue_validation_scenarios']}个验证场景共同用于权重选择，{audit['queue_test_scenarios']}个测试场景只用于一次最终评价。候梯楼层均衡覆盖1–11层，每个场景保留三扇门的同一物理状态反事实结果。
- 站位：按几何布局组划分，{audit['station_development_groups']}个开发组用于权重搜索，{audit['station_test_groups']}个锁定组只用于最终评价；同一几何组不会跨集合。
- 权重网格步长为{audit['weight_step']:.3f}。没有强制非零权重；若数据支持单项，最优解允许落在0或1。
- 配对置信区间使用{audit['bootstrap']}次按独立场景／几何组聚类bootstrap。

## 3. 独立训练权重

排队：

$$
\boxed{{w_{{\mathrm{{occ}}}}^Q={queue_weight:.3f},\qquad
w_{{\mathrm{{ctx}}}}^Q={1.0-queue_weight:.3f}}}.
$$

站位：

$$
\boxed{{w_{{\mathrm{{occ}}}}^P={station_weight:.3f},\qquad
w_{{\mathrm{{ctx}}}}^P={1.0-station_weight:.3f}}}.
$$

排队最优点位于占用权重{queue_weight:.3f}；训练平均耗时相差0.01秒以内的权重区间为{audit['queue_flat_min']:.3f}–{audit['queue_flat_max']:.3f}。站位开发集的最高NDCG在占用权重{audit['station_plateau_min']:.3f}–{audit['station_plateau_max']:.3f}内完全相同，因此0.925不是精确可辨识的物理比例；少量情境权重主要起打破占用项并列的作用。

## 4. 排队独立测试

{queue_table}

配对差值定义为“对比方法减新二项模型”；耗时为正表示新二项模型更快：

{queue_pair_table}

![排队权重搜索](figures/figure_1_queue_weight_search.png)

![排队独立测试](figures/figure_2_queue_test_comparison.png)

## 5. 站位独立测试

{station_table}

配对差值定义为“对比方法减新二项模型”；NDCG为负表示新二项模型更高：

{station_pair_table}

![站位权重搜索](figures/figure_3_station_weight_search.png)

![站位独立测试](figures/figure_4_station_test_comparison.png)

## 6. 解释边界

### 6.1 结果判断

- 排队新二项模型为{queue_new:.3f}秒，仅情境项为{queue_context:.3f}秒。仅情境项相对完整模型的差值为{float(queue_pair_index.loc['context_only', 'delta_realized_total_trip_time']):.3f}秒，95% CI [{float(queue_pair_index.loc['context_only', 'ci_low']):.3f}, {float(queue_pair_index.loc['context_only', 'ci_high']):.3f}]，不能证明加入占用压力缩短耗时。
- 排队仅占用项为{queue_occupancy:.3f}秒；完整模型显著快{float(queue_pair_index.loc['occupancy_only', 'delta_realized_total_trip_time']):.3f}秒，说明情境冲突是排队性能的核心信息。
- 站位新二项模型NDCG@3为{station_new:.4f}，仅情境项为{station_context:.4f}；完整模型显著更高，说明占用压力是站位性能的核心信息。
- 站位仅占用项为{station_occupancy:.4f}；其与完整模型的差值置信区间跨0，当前7个测试几何组尚不能证明情境项提供稳定增益。
- 因而两场景虽然可以写成相同二项形式，但两项的实证作用不对称：排队主要依赖情境冲突，站位主要依赖占用压力。现有结果不支持宣称“两项在两个场景都不可缺少”。

### 6.2 方法边界

- “仅占用”和“仅情境”是新二项模型的完整消融；旧三项与学习模型是外部参照。
- 权重选择不使用测试集，因此最终测试结果可能低于训练点估计，不能根据测试结果再次调整权重。
- 站位只有7个独立测试几何组，置信区间比排队宽；不显著不等于两种方法完全等价。
- 全信息Oracle读取每扇门的未来反事实耗时，只是不可部署下界。
"""
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    weights = weight_grid(args.weight_step)

    queue = pd.read_csv(args.queue_counterfactuals)
    expected_splits = {"development", "validation", "test"}
    if set(queue.split.unique()) != expected_splits:
        raise ValueError("Queue counterfactual split labels are not the locked benchmark")
    queue_search, queue_weight = queue_search_table(queue, weights)
    queue_test = queue[queue.split == "test"].copy()
    queue_outputs = [
        queue_two_term_selection(
            queue_test,
            queue_weight,
            "new_two_term",
            "New occupancy + context two-term model",
        ),
        queue_two_term_selection(
            queue_test,
            1.0,
            "occupancy_only",
            "Ablation: occupancy pressure only",
        ),
        queue_two_term_selection(
            queue_test,
            0.0,
            "context_only",
            "Ablation: context conflict only",
        ),
        queue_two_term_selection(
            queue_test,
            0.5,
            "equal_two_term",
            "Reference: equal two-term weights",
        ),
        queue_old_three_term(queue_test),
        load_learning_queue_reference(args.queue_learning_selections, queue_test),
        queue_oracle(queue_test),
        random_queue_reference(queue_test),
    ]
    queue_selected = pd.concat(queue_outputs, ignore_index=True, sort=False)
    queue_summary = summarize_queue(queue_selected)
    queue_pairs = paired_bootstrap(
        queue_selected,
        "new_two_term",
        "realized_total_trip_time",
        "scenario_id",
        args.bootstrap,
        SEED + 1,
    )

    station = load_station_raw(args.station_raw)
    actual_groups = set(station.geometry_group.astype(int).unique())
    if not set(STATION_TEST_GROUPS).issubset(actual_groups):
        raise ValueError("Locked station test groups are absent from raw data")
    station_development = station[
        ~station.geometry_group.isin(STATION_TEST_GROUPS)
    ].copy()
    station_test = station[station.geometry_group.isin(STATION_TEST_GROUPS)].copy()
    station_search, station_weight = station_search_table(
        station_development, weights
    )
    station_outputs = [
        station_two_term_metrics(
            station_test,
            station_weight,
            "new_two_term",
            "New occupancy + context two-term model",
        ),
        station_two_term_metrics(
            station_test,
            1.0,
            "occupancy_only",
            "Ablation: occupancy pressure only",
        ),
        station_two_term_metrics(
            station_test,
            0.0,
            "context_only",
            "Ablation: context conflict only",
        ),
        station_two_term_metrics(
            station_test,
            0.5,
            "equal_two_term",
            "Reference: equal two-term weights",
        ),
        station_old_three_term(station_test),
        load_station_learning_reference(args.station_learning_metrics),
    ]
    station_metrics = pd.concat(station_outputs, ignore_index=True, sort=False)
    station_summary = summarize_station(station_metrics)
    station_pairs = paired_bootstrap(
        station_metrics,
        "new_two_term",
        "ndcg_at_3",
        "geometry_group",
        args.bootstrap,
        STATION_SPLIT_SEED + 2,
    )

    audit = {
        "seed": SEED,
        "weight_step": args.weight_step,
        "bootstrap": args.bootstrap,
        "queue_development_scenarios": int(
            queue.loc[queue.split == "development", "scenario_id"].nunique()
        ),
        "queue_validation_scenarios": int(
            queue.loc[queue.split == "validation", "scenario_id"].nunique()
        ),
        "queue_test_scenarios": int(queue_test.scenario_id.nunique()),
        "queue_test_origin_counts": {
            str(key): int(value)
            for key, value in queue_test.groupby("origin_floor").scenario_id.nunique().items()
        },
        "queue_split_hash_overlap": {
            f"{left}_{right}": int(
                len(
                    set(queue.loc[queue.split == left, "scenario_content_hash"])
                    & set(queue.loc[queue.split == right, "scenario_content_hash"])
                )
            )
            for left, right in (
                ("development", "validation"),
                ("development", "test"),
                ("validation", "test"),
            )
        },
        "station_development_groups": int(
            station_development.geometry_group.nunique()
        ),
        "station_test_groups": int(station_test.geometry_group.nunique()),
        "station_test_group_ids": list(STATION_TEST_GROUPS),
        "station_group_overlap": int(
            len(
                set(station_development.geometry_group)
                & set(station_test.geometry_group)
            )
        ),
    }
    queue_best = float(queue_search.pooled_training_mean_trip_time.min())
    queue_flat = queue_search[
        queue_search.pooled_training_mean_trip_time <= queue_best + 0.01 + EPS
    ]
    station_best = float(station_search.development_ndcg_at_3.max())
    station_plateau = station_search[
        np.isclose(
            station_search.development_ndcg_at_3,
            station_best,
            atol=1e-12,
            rtol=1e-12,
        )
    ]
    audit.update(
        {
            "queue_flat_min": float(queue_flat.occupancy_weight.min()),
            "queue_flat_max": float(queue_flat.occupancy_weight.max()),
            "station_plateau_min": float(station_plateau.occupancy_weight.min()),
            "station_plateau_max": float(station_plateau.occupancy_weight.max()),
        }
    )
    weights_payload = {
        "formula": "J_s = w_occ^s * phi_occ^s + (1-w_occ^s) * phi_ctx^s",
        "queue": {
            "occupancy_weight": queue_weight,
            "context_weight": 1.0 - queue_weight,
        },
        "station": {
            "occupancy_weight": station_weight,
            "context_weight": 1.0 - station_weight,
        },
        "selection_rule": {
            "queue": "minimum pooled development+validation mean trip time; test untouched",
            "station": "maximum development NDCG@3, then regret and pairwise accuracy; held-out groups untouched",
        },
    }

    queue_search.to_csv(args.output_dir / "queue_weight_search.csv", index=False)
    queue_selected.to_csv(args.output_dir / "queue_test_scenario_metrics.csv", index=False)
    queue_summary.to_csv(args.output_dir / "queue_test_summary.csv", index=False)
    queue_pairs.to_csv(args.output_dir / "queue_paired_comparisons.csv", index=False)
    station_search.to_csv(args.output_dir / "station_weight_search.csv", index=False)
    station_metrics.to_csv(args.output_dir / "station_test_scenario_metrics.csv", index=False)
    station_summary.to_csv(args.output_dir / "station_test_summary.csv", index=False)
    station_pairs.to_csv(args.output_dir / "station_paired_comparisons.csv", index=False)
    (args.output_dir / "selected_weights.json").write_text(
        json.dumps(weights_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (args.output_dir / "validation_checks.json").write_text(
        json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    save_figures(
        args.output_dir,
        queue_search,
        queue_summary,
        station_search,
        station_summary,
        queue_weight,
        station_weight,
    )
    write_report(
        args.output_dir,
        queue_weight,
        station_weight,
        queue_summary,
        queue_pairs,
        station_summary,
        station_pairs,
        audit,
    )

    print(f"queue weights: occupancy={queue_weight:.3f}, context={1-queue_weight:.3f}")
    print(f"station weights: occupancy={station_weight:.3f}, context={1-station_weight:.3f}")
    print(queue_summary.to_string(index=False))
    print(station_summary.to_string(index=False))
    print(f"report: {args.output_dir / 'REPORT.md'}")


if __name__ == "__main__":
    main()
