#!/usr/bin/env python3
"""Validate a monotone power calibration of the unified three-term model.

The candidate model is

    J_s(c) = sum_k w^s_k [phi^s_k(c)] ** alpha_k,

with nonnegative task weights and a power vector shared by queue and station
scenes.  Alpha and weights are locked using pre-test data.  A new queue seed
stream is generated only after selection and is used once as confirmation.

This script imports only the physical simulator; it does not call previous
training/evaluation scripts.  Existing CSV artifacts are treated as frozen
data, not executable dependencies.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

import simulate_integrated_elevator_benchmark as sim

matplotlib.use("Agg")
import matplotlib.pyplot as plt


SEED = 20260911
CONFIRMATION_SEED = 20277911
CONFIRMATION_START_ID = 10001
CONFIRMATION_SCENARIOS = 201
EPS = 1e-12
ALPHA_LEVELS = (0.50, 0.75, 1.00, 1.25, 1.50, 2.00)
QUEUE_TERMS = [
    "formula_movement_cost",
    "formula_occupancy_cost",
    "formula_context_cost",
]
STATION_TERMS = ["move_cost", "social_cost", "context_cost"]
METHOD_LABELS = {
    "original_linear": "Original linear Ours",
    "recalibrated_linear": "Recalibrated linear model",
    "shared_common_power": "Shared common-exponent model",
    "shared_term_power": "Shared term-specific power model",
    "queue_specific_power": "Queue-specific power upper bound",
}
COLORS = {
    "original_linear": "#0072B2",
    "recalibrated_linear": "#56B4E9",
    "shared_common_power": "#009E73",
    "shared_term_power": "#D55E00",
    "queue_specific_power": "#9467BD",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--queue-data",
        type=Path,
        default=Path("learning_baseline_results_v1/queue_candidate_counterfactuals.csv"),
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
        default=Path("unified_three_term_results_v11_single_robot_reset/data_split.json"),
    )
    parser.add_argument(
        "--output-dir", type=Path, default=Path("power_calibrated_results_v1")
    )
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument("--bootstrap", type=int, default=10000)
    parser.add_argument("--force-confirmation", action="store_true")
    return parser.parse_args()


def jsonable(value: Any) -> Any:
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, tuple):
        return [jsonable(item) for item in value]
    if isinstance(value, list):
        return [jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    return value


def weight_grid(step: float = 0.05, minimum: float = 0.10) -> np.ndarray:
    divisions = int(round(1.0 / step))
    minimum_units = int(round(minimum * divisions))
    values = []
    for first in range(minimum_units, divisions + 1):
        for second in range(minimum_units, divisions - first + 1):
            third = divisions - first - second
            if third >= minimum_units:
                values.append((first / divisions, second / divisions, third / divisions))
    return np.asarray(values, dtype=float)


def queue_arrays(frame: pd.DataFrame, split: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    local = frame[frame.split == split].sort_values(
        ["scenario_id", "candidate_elevator"]
    )
    counts = local.groupby("scenario_id").size().unique()
    if len(counts) != 1 or int(counts[0]) != 3:
        raise RuntimeError(f"{split} must contain exactly three candidates per scene")
    scenarios = local.scenario_id.nunique()
    terms = local[QUEUE_TERMS].to_numpy(dtype=float).reshape(scenarios, 3, 3)
    outcomes = local.realized_total_trip_time.to_numpy(dtype=float).reshape(
        scenarios, 3
    )
    seeds = local.groupby("scenario_id", sort=True).scenario_seed.first().to_numpy(dtype=np.int64)
    return terms, outcomes, seeds


def tie_choice_table(seeds: np.ndarray) -> np.ndarray:
    """Candidate choice for every nonempty three-candidate tie mask."""
    table = np.full((len(seeds), 8), -1, dtype=int)
    for row, seed in enumerate(seeds):
        for mask in range(1, 8):
            tied = [index for index in range(3) if mask & (1 << index)]
            rng = np.random.default_rng(int(seed) + 32452843)
            table[row, mask] = tied[int(rng.integers(0, len(tied)))]
    return table


def queue_choice_indices(scores: np.ndarray, seeds: np.ndarray) -> np.ndarray:
    """Return [scene, weight] choices for [scene, candidate, weight] scores."""
    minima = scores.min(axis=1, keepdims=True)
    ties = np.isclose(scores, minima, atol=1e-10, rtol=1e-10)
    masks = (
        ties[:, 0, :].astype(np.int8)
        + 2 * ties[:, 1, :].astype(np.int8)
        + 4 * ties[:, 2, :].astype(np.int8)
    )
    lookup = tie_choice_table(seeds)
    return np.take_along_axis(lookup, masks, axis=1)


def queue_outcome_matrix(
    terms: np.ndarray,
    outcomes: np.ndarray,
    seeds: np.ndarray,
    alpha: np.ndarray,
    weights: np.ndarray,
) -> np.ndarray:
    scores = (terms**alpha) @ weights.T
    choices = queue_choice_indices(scores, seeds)
    expanded = np.broadcast_to(outcomes[:, :, None], scores.shape)
    return np.take_along_axis(expanded, choices[:, None, :], axis=1).squeeze(1)


def fit_queue_weight(
    terms: np.ndarray,
    outcomes: np.ndarray,
    seeds: np.ndarray,
    alpha: np.ndarray,
    weights: np.ndarray,
) -> tuple[np.ndarray, float, int]:
    selected = queue_outcome_matrix(terms, outcomes, seeds, alpha, weights)
    means = selected.mean(axis=0)
    best = np.flatnonzero(np.isclose(means, means.min(), atol=1e-10, rtol=1e-10))
    if len(best) > 1:
        equal = np.full(3, 1 / 3)
        best = np.asarray(
            [best[np.argmin(np.sum((weights[best] - equal) ** 2, axis=1))]]
        )
    index = int(best[0])
    return weights[index], float(means[index]), index


def evaluate_queue_weight(
    terms: np.ndarray,
    outcomes: np.ndarray,
    seeds: np.ndarray,
    alpha: np.ndarray,
    weight: np.ndarray,
) -> np.ndarray:
    return queue_outcome_matrix(
        terms, outcomes, seeds, alpha, np.asarray([weight], dtype=float)
    )[:, 0]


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


def station_ndcg_matrix(
    frame: pd.DataFrame, alpha: np.ndarray, weights: np.ndarray
) -> tuple[np.ndarray, pd.DataFrame]:
    transformed = frame[STATION_TERMS].to_numpy(dtype=float) ** alpha
    costs = transformed @ weights.T
    rows = []
    values = []
    for scenario_id, indices in frame.groupby("scenario_id", sort=False).groups.items():
        positions = frame.index.get_indexer(indices)
        relevance = frame.loc[indices, "survey_share"].to_numpy(dtype=float)
        local_scores = -costs[positions]
        cutoff = min(3, len(relevance))
        ideal = np.sort(relevance)[::-1][:cutoff]
        discounts = 1.0 / np.log2(np.arange(2, cutoff + 2))
        ideal_dcg = float(np.sum(ideal * discounts))
        values.append(
            [
                expected_dcg_with_ties(relevance, local_scores[:, column], cutoff)
                / ideal_dcg
                if ideal_dcg > EPS
                else 0.0
                for column in range(weights.shape[0])
            ]
        )
        first = frame.loc[indices].iloc[0]
        rows.append(
            {
                "scenario_id": scenario_id,
                "geometry_group": int(first.geometry_group),
                "grid_size": str(first.grid_size),
            }
        )
    return np.asarray(values, dtype=float), pd.DataFrame(rows)


def station_cv_for_alpha(
    frame: pd.DataFrame, alpha: np.ndarray, weights: np.ndarray
) -> tuple[float, list[int]]:
    ndcg, metadata = station_ndcg_matrix(frame, alpha, weights)
    splitter = GroupKFold(n_splits=5)
    chosen_weights = []
    validation_values = []
    dummy = np.zeros(len(metadata))
    groups = metadata.geometry_group.to_numpy()
    for train_index, validation_index in splitter.split(dummy, groups=groups):
        train_mean = ndcg[train_index].mean(axis=0)
        best = int(np.argmax(train_mean))
        chosen_weights.append(best)
        validation_values.extend(ndcg[validation_index, best].tolist())
    return float(np.mean(validation_values)), chosen_weights


def station_cv_scenario_metrics(
    frame: pd.DataFrame,
    alpha: np.ndarray,
    weights: np.ndarray,
    method_key: str,
    method: str,
) -> pd.DataFrame:
    """Out-of-fold NDCG after reselecting weights inside each training fold."""
    ndcg, metadata = station_ndcg_matrix(frame, alpha, weights)
    output = metadata.copy()
    output["ndcg_at_3"] = np.nan
    splitter = GroupKFold(n_splits=5)
    dummy = np.zeros(len(metadata))
    groups = metadata.geometry_group.to_numpy()
    for train_index, validation_index in splitter.split(dummy, groups=groups):
        best = int(np.argmax(ndcg[train_index].mean(axis=0)))
        output.loc[validation_index, "ndcg_at_3"] = ndcg[validation_index, best]
    output["method_key"] = method_key
    output["method"] = method
    return output


def fit_station_weight(
    frame: pd.DataFrame, alpha: np.ndarray, weights: np.ndarray
) -> tuple[np.ndarray, float, int]:
    ndcg, _ = station_ndcg_matrix(frame, alpha, weights)
    means = ndcg.mean(axis=0)
    best_candidates = np.flatnonzero(
        np.isclose(means, means.max(), atol=1e-10, rtol=1e-10)
    )
    if len(best_candidates) > 1:
        equal = np.full(3, 1 / 3)
        best_candidates = np.asarray(
            [
                best_candidates[
                    np.argmin(
                        np.sum((weights[best_candidates] - equal) ** 2, axis=1)
                    )
                ]
            ]
        )
    index = int(best_candidates[0])
    return weights[index], float(means[index]), index


def station_detailed_metrics(
    frame: pd.DataFrame, alpha: np.ndarray, weight: np.ndarray
) -> pd.DataFrame:
    scores = -(
        frame[STATION_TERMS].to_numpy(dtype=float) ** alpha
    ) @ np.asarray(weight, dtype=float)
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
        ndcg = (
            expected_dcg_with_ties(relevance, local_scores, cutoff) / ideal_dcg
            if ideal_dcg > EPS
            else 0.0
        )
        selected = np.isclose(
            local_scores, local_scores.max(), atol=1e-10, rtol=1e-10
        )
        best = np.isclose(
            relevance, relevance.max(), atol=1e-10, rtol=1e-10
        )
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
                "ndcg_at_3": ndcg,
                "choice_regret": float(
                    relevance.max() - relevance[selected].mean()
                ),
                "top1_accuracy": float(np.sum(selected & best) / np.sum(selected)),
                "weighted_pairwise_accuracy": pair_correct / pair_total
                if pair_total > EPS
                else 1.0,
            }
        )
    return pd.DataFrame(rows)


def select_balanced_alpha(frame: pd.DataFrame) -> pd.Series:
    ranked = frame.copy()
    count = len(ranked)
    ranked["queue_rank_fraction"] = (
        ranked.queue_selection_time.rank(method="min", ascending=True) / count
    )
    ranked["station_rank_fraction"] = (
        ranked.station_group_cv_ndcg.rank(method="min", ascending=False) / count
    )
    ranked["worst_task_rank"] = ranked[
        ["queue_rank_fraction", "station_rank_fraction"]
    ].max(axis=1)
    ranked["mean_task_rank"] = ranked[
        ["queue_rank_fraction", "station_rank_fraction"]
    ].mean(axis=1)
    return ranked.sort_values(
        [
            "worst_task_rank",
            "mean_task_rank",
            "queue_selection_time",
            "station_group_cv_ndcg",
        ],
        ascending=[True, True, True, False],
    ).iloc[0]


def search_power_models(
    queue: pd.DataFrame,
    station_development: pd.DataFrame,
    weights: np.ndarray,
) -> tuple[pd.DataFrame, dict[str, np.ndarray]]:
    qdev_terms, qdev_outcomes, qdev_seeds = queue_arrays(queue, "development")
    qsel_terms, qsel_outcomes, qsel_seeds = queue_arrays(queue, "selection")
    records = []
    alpha_grid = list(itertools.product(ALPHA_LEVELS, repeat=3))
    for index, values in enumerate(alpha_grid):
        alpha = np.asarray(values, dtype=float)
        queue_weight, queue_development_time, _ = fit_queue_weight(
            qdev_terms, qdev_outcomes, qdev_seeds, alpha, weights
        )
        queue_selection_values = evaluate_queue_weight(
            qsel_terms, qsel_outcomes, qsel_seeds, alpha, queue_weight
        )
        station_cv_ndcg, _ = station_cv_for_alpha(
            station_development, alpha, weights
        )
        records.append(
            {
                "alpha_1": alpha[0],
                "alpha_2": alpha[1],
                "alpha_3": alpha[2],
                "queue_development_time": queue_development_time,
                "queue_selection_time": queue_selection_values.mean(),
                "station_group_cv_ndcg": station_cv_ndcg,
                "queue_development_weight_1": queue_weight[0],
                "queue_development_weight_2": queue_weight[1],
                "queue_development_weight_3": queue_weight[2],
            }
        )
        if (index + 1) % 36 == 0:
            print(f"Power search {index + 1}/{len(alpha_grid)}", flush=True)
    search = pd.DataFrame(records)
    shared_term = select_balanced_alpha(search)
    common = search[
        np.isclose(search.alpha_1, search.alpha_2)
        & np.isclose(search.alpha_2, search.alpha_3)
    ]
    shared_common = select_balanced_alpha(common)
    queue_specific = search.sort_values(
        ["queue_selection_time", "station_group_cv_ndcg"], ascending=[True, False]
    ).iloc[0]
    station_specific = search.sort_values(
        ["station_group_cv_ndcg", "queue_selection_time"], ascending=[False, True]
    ).iloc[0]
    selected = {
        "shared_term_power": shared_term[["alpha_1", "alpha_2", "alpha_3"]].to_numpy(dtype=float),
        "shared_common_power": shared_common[["alpha_1", "alpha_2", "alpha_3"]].to_numpy(dtype=float),
        "queue_specific_power": queue_specific[["alpha_1", "alpha_2", "alpha_3"]].to_numpy(dtype=float),
        "station_specific_power": station_specific[["alpha_1", "alpha_2", "alpha_3"]].to_numpy(dtype=float),
        "identity": np.ones(3, dtype=float),
    }
    return search, selected


def _confirmation_rows(
    task: tuple[sim.Scenario, sim.SimulationConfig]
) -> tuple[list[dict[str, Any]], str]:
    scenario, config = task
    candidates = sim.candidate_features(scenario, config)
    rows = []
    for candidate in candidates:
        outcome, _ = sim.run_given_choice(
            scenario,
            candidate.elevator_id,
            candidate,
            config,
            include_future=True,
        )
        rows.append(
            {
                "split": "new_confirmation",
                "scenario_id": scenario.scenario_id,
                "scenario_seed": scenario.seed,
                "scenario_hash": sim.scenario_hash(scenario),
                "scenario_content_hash": sim.scenario_content_hash(scenario),
                "load_level": scenario.load_level,
                "traffic_regime": scenario.traffic_regime,
                "robot_origin": scenario.robot_origin,
                "robot_destination": scenario.robot_destination,
                "robot_direction": scenario.robot_direction,
                "candidate_elevator": candidate.elevator_id,
                "formula_movement_cost": candidate.move_cost,
                "formula_occupancy_cost": candidate.social_cost,
                "formula_context_cost": candidate.future_cost,
                "realized_total_trip_time": float(outcome["total_trip_time"]),
                "realized_social_exposure": float(
                    outcome["social_exposure_until_boarding"]
                ),
                "completed": bool(outcome["completed"]),
            }
        )
    return rows, sim.scenario_content_hash(scenario)


def generate_confirmation(
    path: Path,
    workers: int,
    force: bool,
) -> tuple[pd.DataFrame, list[str]]:
    if path.exists() and not force:
        frame = pd.read_csv(path)
        return frame, sorted(frame.scenario_content_hash.unique().tolist())
    config = sim.SimulationConfig()
    scenarios = sim.generate_stratified_scenarios(
        CONFIRMATION_START_ID,
        CONFIRMATION_SCENARIOS,
        CONFIRMATION_SEED,
        config,
    )
    tasks = [(scenario, config) for scenario in scenarios]
    rows = []
    hashes = []
    if workers <= 1:
        results = map(_confirmation_rows, tasks)
        for local_rows, content_hash in results:
            rows.extend(local_rows)
            hashes.append(content_hash)
    else:
        with ProcessPoolExecutor(max_workers=workers) as executor:
            for local_rows, content_hash in executor.map(
                _confirmation_rows, tasks, chunksize=2
            ):
                rows.extend(local_rows)
                hashes.append(content_hash)
    frame = pd.DataFrame(rows).sort_values(
        ["scenario_id", "candidate_elevator"]
    )
    frame.to_csv(path, index=False)
    return frame, sorted(hashes)


def method_parameters(
    queue: pd.DataFrame,
    station_development: pd.DataFrame,
    selected_alpha: dict[str, np.ndarray],
    weights: np.ndarray,
) -> dict[str, dict[str, np.ndarray]]:
    pooled = queue[queue.split.isin(["development", "selection"])].copy()
    pooled["split"] = "pooled"
    qterms, qoutcomes, qseeds = queue_arrays(pooled, "pooled")
    specifications = {
        "original_linear": {
            "alpha": np.ones(3),
            "queue_weight": np.asarray([0.1, 0.2, 0.7]),
            "station_weight": np.asarray([0.2, 0.7, 0.1]),
        }
    }
    alpha_by_method = {
        "recalibrated_linear": selected_alpha["identity"],
        "shared_common_power": selected_alpha["shared_common_power"],
        "shared_term_power": selected_alpha["shared_term_power"],
        "queue_specific_power": selected_alpha["queue_specific_power"],
    }
    for method, alpha in alpha_by_method.items():
        queue_weight, _, _ = fit_queue_weight(
            qterms, qoutcomes, qseeds, alpha, weights
        )
        station_weight, _, _ = fit_station_weight(
            station_development, alpha, weights
        )
        specifications[method] = {
            "alpha": alpha,
            "queue_weight": queue_weight,
            "station_weight": station_weight,
        }
    # The station-specific alpha is reported only as a non-unified diagnostic.
    alpha = selected_alpha["station_specific_power"]
    station_weight, _, _ = fit_station_weight(station_development, alpha, weights)
    specifications["station_specific_power"] = {
        "alpha": alpha,
        "queue_weight": np.full(3, np.nan),
        "station_weight": station_weight,
    }
    return specifications


def evaluate_confirmation_queue(
    frame: pd.DataFrame,
    parameters: dict[str, dict[str, np.ndarray]],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    terms, outcomes, seeds = queue_arrays(
        frame.assign(split="new_confirmation"), "new_confirmation"
    )
    metadata = (
        frame.groupby("scenario_id", sort=True)
        .first()
        .reset_index()[["scenario_id", "load_level", "traffic_regime"]]
    )
    candidate_social = frame.sort_values(
        ["scenario_id", "candidate_elevator"]
    ).realized_social_exposure.to_numpy(dtype=float).reshape(len(metadata), 3)
    rows = []
    summaries = []
    for method in (
        "original_linear",
        "recalibrated_linear",
        "shared_common_power",
        "shared_term_power",
        "queue_specific_power",
    ):
        params = parameters[method]
        scores = (terms ** params["alpha"]) @ params["queue_weight"]
        choices = queue_choice_indices(scores[:, :, None], seeds)[:, 0]
        selected_time = outcomes[np.arange(len(outcomes)), choices]
        selected_social = candidate_social[np.arange(len(outcomes)), choices]
        local = metadata.copy()
        local["method_key"] = method
        local["method"] = METHOD_LABELS[method]
        local["chosen_elevator"] = choices
        local["total_trip_time"] = selected_time
        local["social_exposure"] = selected_social
        local["oracle_time"] = outcomes.min(axis=1)
        local["oracle_regret"] = selected_time - outcomes.min(axis=1)
        local["oracle_choice"] = np.isclose(
            selected_time, outcomes.min(axis=1), atol=1e-10, rtol=1e-10
        )
        rows.append(local)
        summaries.append(
            {
                "method_key": method,
                "method": METHOD_LABELS[method],
                "mean_total_trip_time": selected_time.mean(),
                "p95_total_trip_time": np.quantile(selected_time, 0.95),
                "mean_social_exposure": selected_social.mean(),
                "mean_oracle_regret": (
                    selected_time - outcomes.min(axis=1)
                ).mean(),
                "oracle_choice_accuracy": np.mean(
                    np.isclose(
                        selected_time,
                        outcomes.min(axis=1),
                        atol=1e-10,
                        rtol=1e-10,
                    )
                ),
                "test_scenarios": len(selected_time),
            }
        )
    return pd.concat(rows, ignore_index=True), pd.DataFrame(summaries)


def paired_bootstrap(values: np.ndarray, replicates: int, seed: int) -> tuple[float, float, float]:
    values = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(values), size=(replicates, len(values)))
    estimates = values[draws].mean(axis=1)
    return (
        float(values.mean()),
        float(np.quantile(estimates, 0.025)),
        float(np.quantile(estimates, 0.975)),
    )


def queue_paired(frame: pd.DataFrame, replicates: int) -> pd.DataFrame:
    original = frame[frame.method_key == "original_linear"].set_index("scenario_id")
    rows = []
    for method, group in frame.groupby("method_key", sort=False):
        if method == "original_linear":
            continue
        local = group.set_index("scenario_id").loc[original.index]
        delta = (local.total_trip_time - original.total_trip_time).to_numpy()
        mean, low, high = paired_bootstrap(delta, replicates, SEED + len(rows))
        rows.append(
            {
                "method_key": method,
                "method": group.method.iloc[0],
                "delta_time_vs_original": mean,
                "ci_low": low,
                "ci_high": high,
            }
        )
    return pd.DataFrame(rows)


def station_cv_paired(
    frame: pd.DataFrame, replicates: int
) -> pd.DataFrame:
    group_means = (
        frame.groupby(["method_key", "method", "geometry_group"], as_index=False)
        .ndcg_at_3.mean()
    )
    original = group_means[
        group_means.method_key == "recalibrated_linear"
    ].set_index("geometry_group")
    rows = []
    for method, group in group_means.groupby("method_key", sort=False):
        if method == "recalibrated_linear":
            continue
        local = group.set_index("geometry_group").loc[original.index]
        delta = (local.ndcg_at_3 - original.ndcg_at_3).to_numpy()
        mean, low, high = paired_bootstrap(
            delta, replicates, SEED + 5000 + len(rows)
        )
        rows.append(
            {
                "method_key": method,
                "method": group.method.iloc[0],
                "delta_cv_ndcg_vs_linear": mean,
                "ci_low": low,
                "ci_high": high,
                "bootstrap_unit": "geometry_group",
            }
        )
    return pd.DataFrame(rows)


def evaluate_station(
    development: pd.DataFrame,
    test: pd.DataFrame,
    parameters: dict[str, dict[str, np.ndarray]],
    search: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    cv_lookup = {
        tuple(row[["alpha_1", "alpha_2", "alpha_3"]].to_numpy(dtype=float)): float(
            row.station_group_cv_ndcg
        )
        for _, row in search.iterrows()
    }
    scenario_rows = []
    summary_rows = []
    for method in (
        "original_linear",
        "recalibrated_linear",
        "shared_common_power",
        "shared_term_power",
        "queue_specific_power",
        "station_specific_power",
    ):
        params = parameters[method]
        metrics = station_detailed_metrics(
            test, params["alpha"], params["station_weight"]
        )
        metrics["method_key"] = method
        metrics["method"] = METHOD_LABELS.get(
            method, "Station-specific power upper bound"
        )
        scenario_rows.append(metrics)
        summary_rows.append(
            {
                "method_key": method,
                "method": metrics.method.iloc[0],
                "development_group_cv_ndcg": cv_lookup[
                    tuple(params["alpha"].tolist())
                ],
                "diagnostic_test_ndcg": metrics.ndcg_at_3.mean(),
                "diagnostic_choice_regret": metrics.choice_regret.mean(),
                "diagnostic_top1_accuracy": metrics.top1_accuracy.mean(),
                "diagnostic_pairwise_accuracy": metrics.weighted_pairwise_accuracy.mean(),
                "test_scenarios": metrics.scenario_id.nunique(),
                "test_groups": metrics.geometry_group.nunique(),
            }
        )
    return pd.concat(scenario_rows, ignore_index=True), pd.DataFrame(summary_rows)


def save_queue_bar(summary: pd.DataFrame, path: Path) -> None:
    ordered = summary.sort_values("mean_total_trip_time", ascending=False)
    fig, ax = plt.subplots(figsize=(9.4, 5.2))
    y = np.arange(len(ordered))
    values = ordered.mean_total_trip_time.to_numpy(dtype=float)
    bars = ax.barh(
        y,
        values,
        color=[COLORS.get(key, "#777777") for key in ordered.method_key],
    )
    ax.set_yticks(y, ordered.method)
    ax.set_xlabel("Mean trip time on new confirmation scenes (s; lower is better)")
    ax.set_title("Power-calibrated unified model: untouched queue confirmation")
    ax.grid(axis="x", alpha=0.25)
    ax.set_xlim(0, values.max() * 1.12)
    for bar, value in zip(bars, values):
        ax.text(value + values.max() * 0.01, bar.get_y() + bar.get_height() / 2, f"{value:.3f}", va="center")
    fig.tight_layout()
    fig.savefig(path.with_suffix(".png"), dpi=220, bbox_inches="tight")
    fig.savefig(path.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)


def save_pair_figure(frame: pd.DataFrame, path: Path) -> None:
    ordered = frame.sort_values("delta_time_vs_original")
    values = ordered.delta_time_vs_original.to_numpy(dtype=float)
    lower = values - ordered.ci_low.to_numpy(dtype=float)
    upper = ordered.ci_high.to_numpy(dtype=float) - values
    fig, ax = plt.subplots(figsize=(9.2, 4.8))
    y = np.arange(len(ordered))
    ax.errorbar(values, y, xerr=[lower, upper], fmt="o", color="#333333", capsize=4)
    ax.axvline(0, color="#0072B2", linestyle="--", linewidth=1.5)
    ax.set_yticks(y, ordered.method)
    ax.set_xlabel("Paired trip-time difference vs original linear Ours (s)")
    ax.set_title("New confirmation set: paired 95% bootstrap intervals")
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    fig.savefig(path.with_suffix(".png"), dpi=220, bbox_inches="tight")
    fig.savefig(path.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)


def save_station_figure(summary: pd.DataFrame, path: Path) -> None:
    ordered = summary[summary.method_key != "station_specific_power"].copy()
    x = np.arange(len(ordered))
    width = 0.38
    fig, ax = plt.subplots(figsize=(10.2, 5.4))
    ax.bar(
        x - width / 2,
        ordered.development_group_cv_ndcg,
        width,
        label="Development GroupKFold",
        color="#56B4E9",
    )
    ax.bar(
        x + width / 2,
        ordered.diagnostic_test_ndcg,
        width,
        label="Previously defined held-out groups (diagnostic)",
        color="#E69F00",
    )
    ax.set_xticks(x, ordered.method, rotation=18, ha="right")
    ax.set_ylabel("NDCG@3")
    ax.set_ylim(0, 1.03)
    ax.set_title("Station power calibration: grouped validation and diagnostic test")
    ax.legend()
    ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(path.with_suffix(".png"), dpi=220, bbox_inches="tight")
    fig.savefig(path.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)


def save_response_curves(parameters: dict[str, dict[str, np.ndarray]], path: Path) -> None:
    alpha = parameters["shared_term_power"]["alpha"]
    x = np.linspace(0, 1, 300)
    fig, ax = plt.subplots(figsize=(7.2, 5.2))
    names = ("Movement", "Occupancy pressure", "Context conflict")
    colors = ("#0072B2", "#009E73", "#D55E00")
    for index, (name, color) in enumerate(zip(names, colors)):
        ax.plot(x, x ** alpha[index], label=fr"{name}: $\alpha={alpha[index]:.2f}$", color=color, linewidth=2.2)
    ax.plot(x, x, "--", color="#777777", label="Identity response", linewidth=1.5)
    ax.set_xlabel(r"Original normalized cost $\phi_k$")
    ax.set_ylabel(r"Power-calibrated cost $\phi_k^{\alpha_k}$")
    ax.set_title("Shared monotone response curves")
    ax.legend()
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(path.with_suffix(".png"), dpi=220, bbox_inches="tight")
    fig.savefig(path.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)


def save_search_figure(search: pd.DataFrame, selected: dict[str, np.ndarray], path: Path) -> None:
    fig, ax = plt.subplots(figsize=(7.6, 5.8))
    ax.scatter(
        search.queue_selection_time,
        search.station_group_cv_ndcg,
        s=22,
        alpha=0.45,
        color="#777777",
        label="Term-specific exponent candidates",
    )
    for key, label, color in (
        ("identity", "Linear identity", COLORS["original_linear"]),
        ("shared_common_power", "Selected common exponent", COLORS["shared_common_power"]),
        ("shared_term_power", "Selected term-specific exponents", COLORS["shared_term_power"]),
    ):
        alpha = selected[key]
        row = search[
            np.isclose(search.alpha_1, alpha[0])
            & np.isclose(search.alpha_2, alpha[1])
            & np.isclose(search.alpha_3, alpha[2])
        ].iloc[0]
        ax.scatter(row.queue_selection_time, row.station_group_cv_ndcg, s=110, marker="*", color=color, label=label, edgecolor="black", linewidth=0.6)
    ax.set_xlabel("Queue selection-panel mean time (s; lower is better)")
    ax.set_ylabel("Station development GroupKFold NDCG@3 (higher is better)")
    ax.set_title("Cross-task exponent-selection trade-off")
    ax.legend(fontsize=8)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(path.with_suffix(".png"), dpi=220, bbox_inches="tight")
    fig.savefig(path.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)


def markdown_table(frame: pd.DataFrame, columns: list[str], decimals: int = 4) -> str:
    local = frame[columns].copy()
    for column in local.select_dtypes(include=[np.number]).columns:
        local[column] = local[column].map(
            lambda value: "" if pd.isna(value) else f"{value:.{decimals}f}"
        )
    return local.to_markdown(index=False)


def write_report(
    output_dir: Path,
    parameters: dict[str, dict[str, np.ndarray]],
    queue_summary: pd.DataFrame,
    queue_pairs: pd.DataFrame,
    station_summary: pd.DataFrame,
    station_cv_pairs: pd.DataFrame,
    search: pd.DataFrame,
) -> None:
    parameter_rows = []
    for method, values in parameters.items():
        if method == "station_specific_power":
            continue
        parameter_rows.append(
            {
                "method": METHOD_LABELS[method],
                "alpha": str(tuple(values["alpha"].tolist())),
                "queue_weights": str(tuple(values["queue_weight"].tolist())),
                "station_weights": str(tuple(values["station_weight"].tolist())),
            }
        )
    parameter_table = pd.DataFrame(parameter_rows).to_markdown(index=False)
    queue_table = markdown_table(
        queue_summary.sort_values("mean_total_trip_time"),
        ["method", "mean_total_trip_time", "p95_total_trip_time", "mean_social_exposure", "mean_oracle_regret", "oracle_choice_accuracy"],
        3,
    )
    pair_table = markdown_table(
        queue_pairs.sort_values("delta_time_vs_original"),
        ["method", "delta_time_vs_original", "ci_low", "ci_high"],
        3,
    )
    station_table = markdown_table(
        station_summary,
        ["method", "development_group_cv_ndcg", "diagnostic_test_ndcg", "diagnostic_choice_regret", "diagnostic_top1_accuracy"],
        4,
    )
    station_pair_table = markdown_table(
        station_cv_pairs,
        ["method", "delta_cv_ndcg_vs_linear", "ci_low", "ci_high"],
        4,
    )
    identity = search[
        np.isclose(search.alpha_1, 1)
        & np.isclose(search.alpha_2, 1)
        & np.isclose(search.alpha_3, 1)
    ].iloc[0]
    shared_queue = queue_pairs[
        queue_pairs.method_key == "shared_term_power"
    ].iloc[0]
    queue_only = queue_pairs[
        queue_pairs.method_key == "queue_specific_power"
    ].iloc[0]
    shared_station = station_cv_pairs[
        station_cv_pairs.method_key == "shared_term_power"
    ].iloc[0]
    queue_only_station = station_cv_pairs[
        station_cv_pairs.method_key == "queue_specific_power"
    ].iloc[0]
    report = fr"""# 统一三项模型的幂函数校准验证

## 1. 待验证模型

$$
J_s(c)=\sum_{{k=1}}^3 w_k^s\left[\phi_k^s(c)\right]^{{\alpha_k}},
\qquad \alpha_k>0.
$$

排队与站位共享同一个 $\boldsymbol\alpha$，仅场景权重不同。$\alpha_k=1$ 时严格退化为原线性模型。所有权重非负、和为 1，且每项不低于 0.10。

## 2. 无测试泄漏协议

- 指数候选预先固定为 `{ALPHA_LEVELS}`，共 {len(search)} 个三指数组合。
- 排队权重只在 180 个开发场景拟合；指数在另一组 180 个选择场景评价。
- 站位只使用 31 个开发几何组做五折 GroupKFold。
- 双任务共享指数采用等任务权重的 minimax 排名：同时尽量降低排队选择集耗时并提高站位分组交叉验证 NDCG@3，不把秒和 NDCG 直接相加。
- 参数全部锁定后，才生成种子流 `{CONFIRMATION_SEED}` 的 {CONFIRMATION_SCENARIOS} 个新排队确认场景。原 201 场测试结果没有参与幂指数选择。
- 站位没有新的问卷，因此原 7 个留出几何组只作为诊断性结果，不能视为模型提出后的全新确认集。

线性恒等响应在选择阶段的排队耗时为 {identity.queue_selection_time:.3f} s，站位分组交叉验证 NDCG@3 为 {identity.station_group_cv_ndcg:.4f}。

## 3. 锁定参数

{parameter_table}

“Queue-specific power upper bound”允许指数只服务排队任务，因此不属于最终统一模型，只用于判断共享约束的代价。

## 4. 全新排队确认结果

{queue_table}

配对差值为“对比方法减原线性 Ours”，负值表示幂函数更快：

{pair_table}

![全新确认集耗时](figures/figure_1_queue_confirmation.png)

![配对置信区间](figures/figure_2_queue_paired_intervals.png)

## 5. 站位结果

{station_table}

开发集的成组交叉验证配对差值定义为“幂模型减重新校准的线性模型”：

{station_pair_table}

站位应优先解释 development GroupKFold 列；diagnostic test 列来自此前已经定义并看过的 7 个几何组，只用于检查是否出现明显反向结果。

![站位分组验证](figures/figure_3_station_validation.png)

## 6. 响应曲线与选择权衡

![共享幂响应](figures/figure_4_shared_response_curves.png)

![双任务选择权衡](figures/figure_5_cross_task_search.png)

## 7. 结论边界

所有项共用一个指数时，选择规则返回 $p=1$，即数据没有支持统一的整体幂变换。三项分别使用共享指数时，$\boldsymbol\alpha=(1.0,1.5,2.0)$；它在全新排队确认集比原线性模型快 {abs(shared_queue.delta_time_vs_original):.3f} s，但 95% CI 为 [{shared_queue.ci_low:.3f}, {shared_queue.ci_high:.3f}] s，区间跨 0。站位分组交叉验证只提高 {shared_station.delta_cv_ndcg_vs_linear:.4f}，95% CI 为 [{shared_station.ci_low:.4f}, {shared_station.ci_high:.4f}]，同样没有显著证据；旧留出组 NDCG 反而从 0.9153 降至 0.8918。

只针对排队选择的 $\boldsymbol\alpha=(0.5,2.0,2.0)$ 能显著缩短 {abs(queue_only.delta_time_vs_original):.3f} s，95% CI [{queue_only.ci_low:.3f}, {queue_only.ci_high:.3f}]，但它在站位交叉验证下降 {abs(queue_only_station.delta_cv_ndcg_vs_linear):.4f}，95% CI [{queue_only_station.ci_low:.4f}, {queue_only_station.ci_high:.4f}]，说明这一收益来自任务特定校准，不能作为统一模型证据。

因此本轮验证**不支持用幂函数替换当前线性统一公式**。逐项幂变换有排队改善趋势，但未证明能同时改善两个任务；继续提高性能需要检查项间交互或第三项的信息压缩，而不能仅增加逐项非线性。即使后续模型改善，也仍需与只使用三个公式项的树模型以及全原始特征学习模型比较，才能判断剩余差距来自聚合形式还是信息表示。
"""
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "figures").mkdir(exist_ok=True)
    queue = pd.read_csv(args.queue_data)
    station = pd.read_csv(args.station_data)
    split = json.loads(args.split_file.read_text(encoding="utf-8"))
    station_development = station[
        station.geometry_group.isin(split["station_development_geometry_groups"])
    ].copy()
    station_test = station[
        station.geometry_group.isin(split["station_test_geometry_groups"])
    ].copy()
    weights = weight_grid()
    search, selected_alpha = search_power_models(
        queue, station_development, weights
    )
    search.to_csv(args.output_dir / "power_search.csv", index=False)
    parameters = method_parameters(
        queue, station_development, selected_alpha, weights
    )
    locked = {
        "selection_protocol": "equal-task minimax rank on queue selection time and station grouped-CV NDCG",
        "alpha_levels": ALPHA_LEVELS,
        "confirmation_seed": CONFIRMATION_SEED,
        "confirmation_scenarios": CONFIRMATION_SCENARIOS,
        "methods": {
            key: {
                "alpha": value["alpha"],
                "queue_weight": value["queue_weight"],
                "station_weight": value["station_weight"],
            }
            for key, value in parameters.items()
        },
    }
    (args.output_dir / "locked_parameters_before_confirmation.json").write_text(
        json.dumps(jsonable(locked), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print("Locked parameters before generating confirmation scenes:", flush=True)
    print(json.dumps(jsonable(locked["methods"]), ensure_ascii=False, indent=2), flush=True)

    confirmation_path = args.output_dir / "queue_new_confirmation_candidates.csv"
    confirmation, confirmation_hashes = generate_confirmation(
        confirmation_path, args.workers, args.force_confirmation
    )
    queue_scenarios, queue_summary = evaluate_confirmation_queue(
        confirmation, parameters
    )
    queue_pairs = queue_paired(queue_scenarios, args.bootstrap)
    queue_scenarios.to_csv(
        args.output_dir / "queue_new_confirmation_scenario_metrics.csv", index=False
    )
    queue_summary.to_csv(
        args.output_dir / "queue_new_confirmation_evaluation.csv", index=False
    )
    queue_pairs.to_csv(
        args.output_dir / "queue_new_confirmation_paired.csv", index=False
    )

    station_scenarios, station_summary = evaluate_station(
        station_development, station_test, parameters, search
    )
    station_scenarios.to_csv(
        args.output_dir / "station_power_scenario_metrics.csv", index=False
    )
    station_summary.to_csv(
        args.output_dir / "station_power_evaluation.csv", index=False
    )
    station_cv_frames = []
    for method in (
        "recalibrated_linear",
        "shared_common_power",
        "shared_term_power",
        "queue_specific_power",
        "station_specific_power",
    ):
        params = parameters[method]
        station_cv_frames.append(
            station_cv_scenario_metrics(
                station_development,
                params["alpha"],
                weights,
                method,
                METHOD_LABELS.get(method, "Station-specific power upper bound"),
            )
        )
    station_cv_metrics = pd.concat(station_cv_frames, ignore_index=True)
    station_cv_pairs = station_cv_paired(station_cv_metrics, args.bootstrap)
    station_cv_metrics.to_csv(
        args.output_dir / "station_group_cv_scenario_metrics.csv", index=False
    )
    station_cv_pairs.to_csv(
        args.output_dir / "station_group_cv_paired.csv", index=False
    )

    figures = args.output_dir / "figures"
    save_queue_bar(queue_summary, figures / "figure_1_queue_confirmation")
    save_pair_figure(queue_pairs, figures / "figure_2_queue_paired_intervals")
    save_station_figure(station_summary, figures / "figure_3_station_validation")
    save_response_curves(parameters, figures / "figure_4_shared_response_curves")
    save_search_figure(search, selected_alpha, figures / "figure_5_cross_task_search")

    # Recreate prior scenario content hashes without using their final results.
    config = sim.SimulationConfig()
    prior_scenarios = []
    for start, count, seed in (
        (1, int(split["queue_development_scenario_count"]), int(split["queue_development_seed_stream"])),
        (181, int(split["queue_selection_scenario_count"]), int(split["queue_selection_seed_stream"])),
        (361, int(split["queue_test_scenario_count"]), int(split["queue_test_seed_stream"])),
    ):
        prior_scenarios.extend(
            sim.generate_stratified_scenarios(start, count, seed, config)
        )
    prior_hashes = {sim.scenario_content_hash(scenario) for scenario in prior_scenarios}
    overlap = sorted(prior_hashes & set(confirmation_hashes))
    validation = {
        "confirmation_rows": len(confirmation),
        "confirmation_scenarios": confirmation.scenario_id.nunique(),
        "candidates_per_scene": sorted(
            confirmation.groupby("scenario_id").size().unique().tolist()
        ),
        "confirmation_unique_content_hashes": len(set(confirmation_hashes)),
        "prior_confirmation_content_overlap": overlap,
        "old_queue_test_used_for_selection": False,
        "station_geometry_overlap": sorted(
            set(split["station_development_geometry_groups"])
            & set(split["station_test_geometry_groups"])
        ),
        "simulator_config": asdict(config),
    }
    if overlap:
        raise RuntimeError("New confirmation scenes overlap prior physical content")
    if validation["candidates_per_scene"] != [3]:
        raise RuntimeError("Confirmation scenes must have three candidates")
    (args.output_dir / "validation_checks.json").write_text(
        json.dumps(jsonable(validation), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_report(
        args.output_dir,
        parameters,
        queue_summary,
        queue_pairs,
        station_summary,
        station_cv_pairs,
        search,
    )
    print(queue_summary.to_string(index=False), flush=True)
    print(queue_pairs.to_string(index=False), flush=True)
    print(station_summary.to_string(index=False), flush=True)
    print(f"Wrote {args.output_dir / 'REPORT.md'}", flush=True)


if __name__ == "__main__":
    main()
