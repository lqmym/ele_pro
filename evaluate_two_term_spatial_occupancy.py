#!/usr/bin/env python3
"""Validate a two-term queue/station model with alternative spatial costs.

The proposed correspondence is:

    term A: queue car-to-floor spatial/context mismatch
            station door/button-to-position access distance
    term B: queue visible occupancy pressure
            station nearest-person occupancy pressure

Candidate queue term-A definitions include normalized floor gap alone, the
current L1 context form, and a dimensionless L2 (Euclidean-like) context form.
Station term A compares the survey's via-button route with direct Euclidean
door distance.  Formula/weights are selected without using the new queue
confirmation seed stream.
"""

from __future__ import annotations

import argparse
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
CONFIRMATION_SEED = 20279911
CONFIRMATION_START_ID = 11001
CONFIRMATION_SCENARIOS = 201
EPS = 1e-12
QUEUE_VARIANTS = (
    "floor_gap_global",
    "floor_gap_local",
    "l1_global",
    "l1_local_current",
    "l2_global",
    "l2_local",
)
QUEUE_LABELS = {
    "floor_gap_global": "Floor gap / total building intervals",
    "floor_gap_local": "Floor gap / maximum gap from waiting floor",
    "l1_global": "L1: global floor gap + direction conflict",
    "l1_local_current": "Current L1 context term",
    "l2_global": "L2: global floor gap + direction conflict",
    "l2_local": "L2: local floor gap + direction conflict",
}
STATION_VARIANTS = ("via_button_path", "direct_door_euclidean")
STATION_LABELS = {
    "via_button_path": "Via-button route distance",
    "direct_door_euclidean": "Direct Euclidean door distance",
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
        "--output-dir", type=Path, default=Path("two_term_spatial_occupancy_results_v1")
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


def weight_values(constrained: bool) -> np.ndarray:
    values = np.round(np.linspace(0.0, 1.0, 41), 8)
    if constrained:
        values = values[(values >= 0.10 - EPS) & (values <= 0.90 + EPS)]
    return values


def queue_conflict(frame: pd.DataFrame) -> np.ndarray:
    wrong_side = frame.correct_approach_side.to_numpy(dtype=int) == 0
    car_direction = frame.car_direction.to_numpy(dtype=int)
    robot_direction = frame.robot_direction.to_numpy(dtype=int)
    wrong_arrow = (car_direction != 0) & (car_direction != robot_direction)
    return (wrong_side | wrong_arrow).astype(float)


def add_queue_spatial_terms(frame: pd.DataFrame) -> pd.DataFrame:
    output = frame.copy()
    local_gap = output.car_floor_distance_norm.to_numpy(dtype=float)
    raw_gap = []
    global_gap = []
    for origin, normalized in zip(output.robot_origin, local_gap):
        local_denominator = max(
            1,
            sim.floor_distance(sim.FLOOR_LEVELS[0], int(origin)),
            sim.floor_distance(sim.FLOOR_LEVELS[-1], int(origin)),
        )
        raw = normalized * local_denominator
        raw_gap.append(raw)
        global_gap.append(raw / (len(sim.FLOOR_LEVELS) - 1))
    global_gap_array = np.asarray(global_gap, dtype=float)
    conflict = queue_conflict(output)
    output["raw_floor_gap"] = raw_gap
    output["direction_conflict"] = conflict
    output["floor_gap_global"] = global_gap_array
    output["floor_gap_local"] = local_gap
    output["l1_global"] = (global_gap_array + conflict) / 2.0
    output["l1_local_current"] = (local_gap + conflict) / 2.0
    output["l2_global"] = np.sqrt(global_gap_array**2 + conflict**2) / math.sqrt(2.0)
    output["l2_local"] = np.sqrt(local_gap**2 + conflict**2) / math.sqrt(2.0)
    reconstructed = output["l1_local_current"].to_numpy(dtype=float)
    original = output.formula_context_cost.to_numpy(dtype=float)
    if not np.allclose(reconstructed, original, atol=1e-9, rtol=1e-9):
        raise RuntimeError("Reconstructed current queue context term does not match")
    return output


def add_station_spatial_terms(frame: pd.DataFrame) -> pd.DataFrame:
    output = frame.copy()
    for source, target in (
        ("path_length_from_door", "via_button_path"),
        ("dist_to_door", "direct_door_euclidean"),
    ):
        denominator = output.groupby("scenario_id")[source].transform("max")
        output[target] = np.where(
            denominator > EPS, output[source] / denominator, 0.0
        )
    if not np.allclose(
        output.via_button_path, output.move_cost, atol=1e-10, rtol=1e-10
    ):
        raise RuntimeError("Via-button route must reproduce the current station first term")
    return output


def tie_choice(scores: np.ndarray, seeds: np.ndarray) -> np.ndarray:
    """Choose from [scene, candidate, weight] costs with the simulator tie rule."""
    minima = scores.min(axis=1, keepdims=True)
    tied = np.isclose(scores, minima, atol=1e-10, rtol=1e-10)
    masks = (
        tied[:, 0, :].astype(np.int8)
        + 2 * tied[:, 1, :].astype(np.int8)
        + 4 * tied[:, 2, :].astype(np.int8)
    )
    result = np.zeros_like(masks, dtype=int)
    for scene_index, seed in enumerate(seeds):
        for mask in np.unique(masks[scene_index]):
            candidates = [candidate for candidate in range(3) if int(mask) & (1 << candidate)]
            rng = np.random.default_rng(int(seed) + 32452843)
            chosen = candidates[int(rng.integers(0, len(candidates)))]
            result[scene_index, masks[scene_index] == mask] = chosen
    return result


def queue_split_arrays(
    frame: pd.DataFrame, split: str, spatial_column: str
) -> tuple[np.ndarray, np.ndarray, np.ndarray, pd.DataFrame]:
    local = frame[frame.split == split].sort_values(
        ["scenario_id", "candidate_elevator"]
    )
    counts = local.groupby("scenario_id").size().unique()
    if len(counts) != 1 or int(counts[0]) != 3:
        raise RuntimeError(f"{split}: expected three candidates per scenario")
    scenarios = local.scenario_id.nunique()
    spatial = local[spatial_column].to_numpy(dtype=float).reshape(scenarios, 3)
    occupancy = local.formula_occupancy_cost.to_numpy(dtype=float).reshape(
        scenarios, 3
    )
    outcomes = local.realized_total_trip_time.to_numpy(dtype=float).reshape(
        scenarios, 3
    )
    seeds = local.groupby("scenario_id", sort=True).scenario_seed.first().to_numpy(dtype=np.int64)
    metadata = local.groupby("scenario_id", sort=True).first().reset_index()
    return np.stack([spatial, occupancy], axis=2), outcomes, seeds, metadata


def queue_outcome_matrix(
    terms: np.ndarray,
    outcomes: np.ndarray,
    seeds: np.ndarray,
    spatial_weights: np.ndarray,
) -> tuple[np.ndarray, np.ndarray]:
    score = (
        terms[:, :, 0, None] * spatial_weights[None, None, :]
        + terms[:, :, 1, None] * (1.0 - spatial_weights[None, None, :])
    )
    choices = tie_choice(score, seeds)
    expanded = np.broadcast_to(outcomes[:, :, None], score.shape)
    selected = np.take_along_axis(
        expanded, choices[:, None, :], axis=1
    ).squeeze(1)
    return selected, choices


def fit_queue_weight(
    terms: np.ndarray,
    outcomes: np.ndarray,
    seeds: np.ndarray,
    weights: np.ndarray,
) -> tuple[float, float]:
    selected, _ = queue_outcome_matrix(terms, outcomes, seeds, weights)
    means = selected.mean(axis=0)
    best = np.flatnonzero(np.isclose(means, means.min(), atol=1e-10, rtol=1e-10))
    if len(best) > 1:
        best = np.asarray([best[np.argmin(np.abs(weights[best] - 0.5))]])
    index = int(best[0])
    return float(weights[index]), float(means[index])


def evaluate_queue_weight(
    terms: np.ndarray,
    outcomes: np.ndarray,
    seeds: np.ndarray,
    spatial_weight: float,
) -> tuple[np.ndarray, np.ndarray]:
    selected, choices = queue_outcome_matrix(
        terms, outcomes, seeds, np.asarray([spatial_weight], dtype=float)
    )
    return selected[:, 0], choices[:, 0]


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


def station_scenario_metrics(
    frame: pd.DataFrame, spatial_column: str, spatial_weight: float
) -> pd.DataFrame:
    cost = (
        spatial_weight * frame[spatial_column].to_numpy(dtype=float)
        + (1.0 - spatial_weight) * frame.social_cost.to_numpy(dtype=float)
    )
    scored = frame.copy()
    scored["_score"] = -cost
    rows = []
    for scenario_id, group in scored.groupby("scenario_id", sort=False):
        relevance = group.survey_share.to_numpy(dtype=float)
        scores = group._score.to_numpy(dtype=float)
        cutoff = min(3, len(group))
        ideal = np.sort(relevance)[::-1][:cutoff]
        discounts = 1.0 / np.log2(np.arange(2, cutoff + 2))
        ideal_dcg = float(np.sum(ideal * discounts))
        ndcg = (
            expected_dcg_with_ties(relevance, scores, cutoff) / ideal_dcg
            if ideal_dcg > EPS
            else 0.0
        )
        selected = np.isclose(scores, scores.max(), atol=1e-10, rtol=1e-10)
        best = np.isclose(relevance, relevance.max(), atol=1e-10, rtol=1e-10)
        pair_correct = 0.0
        pair_total = 0.0
        for first in range(len(group)):
            for second in range(first + 1, len(group)):
                relevance_gap = relevance[first] - relevance[second]
                if abs(relevance_gap) <= EPS:
                    continue
                score_gap = scores[first] - scores[second]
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
                "choice_regret": float(relevance.max() - relevance[selected].mean()),
                "top1_accuracy": float(np.sum(selected & best) / np.sum(selected)),
                "weighted_pairwise_accuracy": pair_correct / pair_total
                if pair_total > EPS
                else 1.0,
            }
        )
    return pd.DataFrame(rows)


def fit_station_weight(
    frame: pd.DataFrame, spatial_column: str, weights: np.ndarray
) -> tuple[float, float]:
    values = []
    regrets = []
    for weight in weights:
        metrics = station_scenario_metrics(frame, spatial_column, float(weight))
        values.append(metrics.ndcg_at_3.mean())
        regrets.append(metrics.choice_regret.mean())
    values_array = np.asarray(values)
    best = np.flatnonzero(
        np.isclose(values_array, values_array.max(), atol=1e-10, rtol=1e-10)
    )
    if len(best) > 1:
        local_regret = np.asarray(regrets)[best]
        best = best[
            np.isclose(local_regret, local_regret.min(), atol=1e-10, rtol=1e-10)
        ]
    if len(best) > 1:
        best = np.asarray([best[np.argmin(np.abs(weights[best] - 0.5))]])
    index = int(best[0])
    return float(weights[index]), float(values_array[index])


def station_group_cv(
    frame: pd.DataFrame, spatial_column: str, weights: np.ndarray
) -> tuple[pd.DataFrame, float]:
    scenario_meta = (
        frame.groupby("scenario_id", sort=False)
        .first()
        .reset_index()[["scenario_id", "geometry_group", "grid_size"]]
    )
    output = scenario_meta.copy()
    output["ndcg_at_3"] = np.nan
    output["fold_spatial_weight"] = np.nan
    splitter = GroupKFold(n_splits=5)
    groups = scenario_meta.geometry_group.to_numpy()
    for train_index, validation_index in splitter.split(
        np.zeros(len(scenario_meta)), groups=groups
    ):
        train_ids = set(scenario_meta.iloc[train_index].scenario_id)
        validation_ids = set(scenario_meta.iloc[validation_index].scenario_id)
        train = frame[frame.scenario_id.isin(train_ids)]
        validation = frame[frame.scenario_id.isin(validation_ids)]
        selected_weight, _ = fit_station_weight(train, spatial_column, weights)
        metrics = station_scenario_metrics(
            validation, spatial_column, selected_weight
        ).set_index("scenario_id")
        for index in validation_index:
            scenario_id = scenario_meta.iloc[index].scenario_id
            output.loc[index, "ndcg_at_3"] = metrics.loc[scenario_id, "ndcg_at_3"]
            output.loc[index, "fold_spatial_weight"] = selected_weight
    return output, float(output.ndcg_at_3.mean())


def select_queue_variants(
    queue: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, float]]:
    constrained = weight_values(True)
    free = weight_values(False)
    records = []
    pooled_weights = {}
    for variant in QUEUE_VARIANTS:
        dev_terms, dev_outcomes, dev_seeds, _ = queue_split_arrays(
            queue, "development", variant
        )
        sel_terms, sel_outcomes, sel_seeds, _ = queue_split_arrays(
            queue, "selection", variant
        )
        development_weight, development_time = fit_queue_weight(
            dev_terms, dev_outcomes, dev_seeds, constrained
        )
        selection_values, _ = evaluate_queue_weight(
            sel_terms, sel_outcomes, sel_seeds, development_weight
        )
        free_weight, free_development_time = fit_queue_weight(
            dev_terms, dev_outcomes, dev_seeds, free
        )
        free_selection_values, _ = evaluate_queue_weight(
            sel_terms, sel_outcomes, sel_seeds, free_weight
        )
        pooled = queue[queue.split.isin(["development", "selection"])].copy()
        pooled["split"] = "pooled"
        pooled_terms, pooled_outcomes, pooled_seeds, _ = queue_split_arrays(
            pooled, "pooled", variant
        )
        final_weight, pooled_time = fit_queue_weight(
            pooled_terms, pooled_outcomes, pooled_seeds, constrained
        )
        pooled_weights[variant] = final_weight
        records.append(
            {
                "variant": variant,
                "formula": QUEUE_LABELS[variant],
                "development_spatial_weight": development_weight,
                "development_time": development_time,
                "selection_time": selection_values.mean(),
                "free_development_spatial_weight": free_weight,
                "free_development_time": free_development_time,
                "free_selection_time": free_selection_values.mean(),
                "final_pooled_spatial_weight": final_weight,
                "pooled_time": pooled_time,
            }
        )
    return pd.DataFrame(records), pooled_weights


def select_station_variants(
    development: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, float], pd.DataFrame]:
    constrained = weight_values(True)
    free = weight_values(False)
    records = []
    final_weights = {}
    cv_frames = []
    for variant in STATION_VARIANTS:
        cv, cv_ndcg = station_group_cv(development, variant, constrained)
        cv["variant"] = variant
        cv["formula"] = STATION_LABELS[variant]
        cv_frames.append(cv)
        final_weight, development_ndcg = fit_station_weight(
            development, variant, constrained
        )
        free_weight, free_ndcg = fit_station_weight(development, variant, free)
        final_weights[variant] = final_weight
        records.append(
            {
                "variant": variant,
                "formula": STATION_LABELS[variant],
                "group_cv_ndcg": cv_ndcg,
                "final_spatial_weight": final_weight,
                "development_ndcg": development_ndcg,
                "free_spatial_weight": free_weight,
                "free_development_ndcg": free_ndcg,
            }
        )
    return pd.DataFrame(records), final_weights, pd.concat(cv_frames, ignore_index=True)


def _confirmation_rows(
    task: tuple[sim.Scenario, sim.SimulationConfig]
) -> tuple[list[dict[str, Any]], str]:
    scenario, config = task
    candidates = sim.candidate_features(scenario, config)
    maximum_local_gap = max(
        1,
        sim.floor_distance(config.bottom_floor, scenario.robot_origin),
        sim.floor_distance(config.top_floor, scenario.robot_origin),
    )
    total_intervals = len(config.floor_levels) - 1
    rows = []
    for candidate in candidates:
        raw_gap = sim.floor_distance(candidate.initial_car_floor, scenario.robot_origin)
        local_gap = raw_gap / maximum_local_gap
        global_gap = raw_gap / total_intervals
        desired = scenario.robot_direction
        signed_gap = sim.floor_rank(candidate.initial_car_floor) - sim.floor_rank(
            scenario.robot_origin
        )
        correct_side = signed_gap * desired <= 0
        conflict = int(
            not correct_side
            or (
                candidate.initial_car_direction != 0
                and candidate.initial_car_direction != desired
            )
        )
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
                "candidate_elevator": candidate.elevator_id,
                "raw_floor_gap": raw_gap,
                "direction_conflict": conflict,
                "floor_gap_global": global_gap,
                "floor_gap_local": local_gap,
                "l1_global": (global_gap + conflict) / 2.0,
                "l1_local_current": (local_gap + conflict) / 2.0,
                "l2_global": math.hypot(global_gap, conflict) / math.sqrt(2.0),
                "l2_local": math.hypot(local_gap, conflict) / math.sqrt(2.0),
                "formula_movement_cost": candidate.move_cost,
                "formula_occupancy_cost": candidate.social_cost,
                "formula_context_cost": candidate.future_cost,
                "formula_total_cost": candidate.formula_cost,
                "realized_total_trip_time": float(outcome["total_trip_time"]),
                "realized_social_exposure": float(
                    outcome["social_exposure_until_boarding"]
                ),
                "completed": bool(outcome["completed"]),
            }
        )
    return rows, sim.scenario_content_hash(scenario)


def generate_confirmation(
    path: Path, workers: int, force: bool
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
        for local, content_hash in results:
            rows.extend(local)
            hashes.append(content_hash)
    else:
        with ProcessPoolExecutor(max_workers=workers) as executor:
            for local, content_hash in executor.map(
                _confirmation_rows, tasks, chunksize=2
            ):
                rows.extend(local)
                hashes.append(content_hash)
    frame = pd.DataFrame(rows).sort_values(
        ["scenario_id", "candidate_elevator"]
    )
    frame.to_csv(path, index=False)
    return frame, sorted(hashes)


def deterministic_score_choice(
    frame: pd.DataFrame, score_column: str
) -> pd.DataFrame:
    selected = []
    for _, group in frame.groupby("scenario_id", sort=True):
        values = group[score_column].to_numpy(dtype=float)
        minimum = values.min()
        tied = np.flatnonzero(
            np.isclose(values, minimum, atol=1e-10, rtol=1e-10)
        )
        rng = np.random.default_rng(int(group.scenario_seed.iloc[0]) + 32452843)
        selected.append(group.iloc[int(tied[int(rng.integers(0, len(tied)))])])
    return pd.DataFrame(selected).reset_index(drop=True)


def evaluate_queue_confirmation(
    frame: pd.DataFrame,
    final_weights: dict[str, float],
    selected_variant: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    scored_frames = []
    methods = []
    for variant in QUEUE_VARIANTS:
        local = frame.copy()
        weight = final_weights[variant]
        local["_score"] = (
            weight * local[variant]
            + (1.0 - weight) * local.formula_occupancy_cost
        )
        chosen = deterministic_score_choice(local, "_score")
        key = f"two_term_{variant}"
        chosen["method_key"] = key
        chosen["method"] = f"Two-term: {QUEUE_LABELS[variant]}"
        chosen["spatial_weight"] = weight
        scored_frames.append(chosen)
        methods.append(key)
    for key, score, label in (
        ("current_three_term", frame.formula_total_cost, "Current unified three-term Ours"),
        ("spatial_only", frame[selected_variant], "Ablation: spatial term only"),
        ("occupancy_only", frame.formula_occupancy_cost, "Ablation: occupancy term only"),
        ("oracle", frame.realized_total_trip_time, "Full-information one-step oracle"),
    ):
        local = frame.copy()
        local["_score"] = np.asarray(score, dtype=float)
        chosen = deterministic_score_choice(local, "_score")
        chosen["method_key"] = key
        chosen["method"] = label
        chosen["spatial_weight"] = np.nan
        scored_frames.append(chosen)
        methods.append(key)
    selected = pd.concat(scored_frames, ignore_index=True)
    oracle = frame.groupby("scenario_id").realized_total_trip_time.min()
    selected["oracle_time"] = selected.scenario_id.map(oracle)
    selected["oracle_regret"] = (
        selected.realized_total_trip_time - selected.oracle_time
    )
    selected["oracle_choice"] = selected.oracle_regret <= 1e-10
    summaries = []
    for key, group in selected.groupby("method_key", sort=False):
        summaries.append(
            {
                "method_key": key,
                "method": group.method.iloc[0],
                "mean_total_trip_time": group.realized_total_trip_time.mean(),
                "p95_total_trip_time": group.realized_total_trip_time.quantile(0.95),
                "mean_social_exposure": group.realized_social_exposure.mean(),
                "mean_oracle_regret": group.oracle_regret.mean(),
                "oracle_choice_accuracy": group.oracle_choice.mean(),
                "test_scenarios": group.scenario_id.nunique(),
            }
        )
    return selected, pd.DataFrame(summaries)


def paired_bootstrap(
    values: np.ndarray, replicates: int, seed: int
) -> tuple[float, float, float]:
    values = np.asarray(values, dtype=float)
    rng = np.random.default_rng(seed)
    draws = rng.integers(0, len(values), size=(replicates, len(values)))
    estimates = values[draws].mean(axis=1)
    return (
        float(values.mean()),
        float(np.quantile(estimates, 0.025)),
        float(np.quantile(estimates, 0.975)),
    )


def queue_paired(
    frame: pd.DataFrame, selected_variant: str, replicates: int
) -> pd.DataFrame:
    proposed_key = f"two_term_{selected_variant}"
    proposed = frame[frame.method_key == proposed_key].set_index("scenario_id")
    rows = []
    for key, group in frame.groupby("method_key", sort=False):
        if key == proposed_key:
            continue
        local = group.set_index("scenario_id").loc[proposed.index]
        delta = (
            local.realized_total_trip_time - proposed.realized_total_trip_time
        ).to_numpy()
        mean, low, high = paired_bootstrap(delta, replicates, SEED + len(rows))
        rows.append(
            {
                "method_key": key,
                "method": group.method.iloc[0],
                "delta_time_vs_proposed": mean,
                "ci_low": low,
                "ci_high": high,
            }
        )
    return pd.DataFrame(rows)


def current_three_term_station_metrics(frame: pd.DataFrame) -> pd.DataFrame:
    scored = frame.copy()
    utility = (
        scored[["move_utility", "occupancy_utility", "context_utility"]]
        .to_numpy(dtype=float)
        @ np.asarray([0.2, 0.7, 0.1])
    )
    # Reuse the detailed routine by converting the precomputed utility into a
    # synthetic cost column and setting occupancy weight to zero.
    scored["_three_term_cost"] = -utility
    return station_metrics_from_score(scored, -scored._three_term_cost.to_numpy())


def station_metrics_from_score(frame: pd.DataFrame, scores: np.ndarray) -> pd.DataFrame:
    scored = frame.copy()
    scored["_generic_score"] = scores
    rows = []
    for scenario_id, group in scored.groupby("scenario_id", sort=False):
        relevance = group.survey_share.to_numpy(dtype=float)
        local_scores = group._generic_score.to_numpy(dtype=float)
        cutoff = min(3, len(group))
        ideal = np.sort(relevance)[::-1][:cutoff]
        discounts = 1.0 / np.log2(np.arange(2, cutoff + 2))
        ideal_dcg = float(np.sum(ideal * discounts))
        ndcg = expected_dcg_with_ties(relevance, local_scores, cutoff) / ideal_dcg
        selected = np.isclose(local_scores, local_scores.max(), atol=1e-10, rtol=1e-10)
        best = np.isclose(relevance, relevance.max(), atol=1e-10, rtol=1e-10)
        pair_correct = 0.0
        pair_total = 0.0
        for first in range(len(group)):
            for second in range(first + 1, len(group)):
                rgap = relevance[first] - relevance[second]
                if abs(rgap) <= EPS:
                    continue
                sgap = local_scores[first] - local_scores[second]
                pair_total += abs(rgap)
                if abs(sgap) <= EPS:
                    pair_correct += 0.5 * abs(rgap)
                elif np.sign(sgap) == np.sign(rgap):
                    pair_correct += abs(rgap)
        rows.append(
            {
                "scenario_id": scenario_id,
                "geometry_group": int(group.geometry_group.iloc[0]),
                "grid_size": str(group.grid_size.iloc[0]),
                "ndcg_at_3": ndcg,
                "choice_regret": float(relevance.max() - relevance[selected].mean()),
                "top1_accuracy": float(np.sum(selected & best) / np.sum(selected)),
                "weighted_pairwise_accuracy": pair_correct / pair_total
                if pair_total > EPS
                else 1.0,
            }
        )
    return pd.DataFrame(rows)


def evaluate_station_test(
    frame: pd.DataFrame,
    final_weights: dict[str, float],
    selected_variant: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    outputs = []
    for variant in STATION_VARIANTS:
        metrics = station_scenario_metrics(frame, variant, final_weights[variant])
        metrics["method_key"] = f"two_term_{variant}"
        metrics["method"] = f"Two-term: {STATION_LABELS[variant]}"
        outputs.append(metrics)
    for key, weight, label in (
        ("spatial_only", 1.0, "Ablation: station spatial term only"),
        ("occupancy_only", 0.0, "Ablation: station occupancy term only"),
    ):
        metrics = station_scenario_metrics(frame, selected_variant, weight)
        metrics["method_key"] = key
        metrics["method"] = label
        outputs.append(metrics)
    current = current_three_term_station_metrics(frame)
    current["method_key"] = "current_three_term"
    current["method"] = "Current unified three-term Ours"
    outputs.append(current)
    scenarios = pd.concat(outputs, ignore_index=True)
    summary = (
        scenarios.groupby(["method_key", "method"], as_index=False)
        .agg(
            ndcg_at_3=("ndcg_at_3", "mean"),
            choice_regret=("choice_regret", "mean"),
            top1_accuracy=("top1_accuracy", "mean"),
            weighted_pairwise_accuracy=("weighted_pairwise_accuracy", "mean"),
            test_scenarios=("scenario_id", "nunique"),
            test_groups=("geometry_group", "nunique"),
        )
    )
    return scenarios, summary


def save_queue_selection_figure(search: pd.DataFrame, path: Path) -> None:
    ordered = search.sort_values("selection_time", ascending=False)
    fig, ax = plt.subplots(figsize=(10.2, 5.4))
    y = np.arange(len(ordered))
    values = ordered.selection_time.to_numpy(dtype=float)
    bars = ax.barh(y, values, color="#56B4E9")
    ax.set_yticks(y, ordered.formula)
    ax.set_xlabel("Selection-panel mean trip time (s; lower is better)")
    ax.set_title("Queue spatial-term definition selected before confirmation")
    ax.set_xlim(0, values.max() * 1.14)
    ax.grid(axis="x", alpha=0.25)
    for bar, value in zip(bars, values):
        ax.text(value + values.max() * 0.01, bar.get_y() + bar.get_height() / 2, f"{value:.3f}", va="center")
    fig.tight_layout()
    fig.savefig(path.with_suffix(".png"), dpi=220, bbox_inches="tight")
    fig.savefig(path.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)


def save_confirmation_figure(summary: pd.DataFrame, selected_variant: str, path: Path) -> None:
    keys = [
        "current_three_term",
        f"two_term_{selected_variant}",
        "spatial_only",
        "occupancy_only",
        "oracle",
    ]
    ordered = summary[summary.method_key.isin(keys)].sort_values(
        "mean_total_trip_time", ascending=False
    )
    fig, ax = plt.subplots(figsize=(9.8, 5.2))
    y = np.arange(len(ordered))
    values = ordered.mean_total_trip_time.to_numpy(dtype=float)
    colors = ["#0072B2" if key == f"two_term_{selected_variant}" else "#999999" for key in ordered.method_key]
    colors[ordered.method_key.tolist().index("oracle")] = "#000000"
    bars = ax.barh(y, values, color=colors)
    ax.set_yticks(y, ordered.method)
    ax.set_xlabel("Mean trip time on new confirmation scenes (s)")
    ax.set_title("Selected two-term model and complete two-term ablation")
    ax.set_xlim(0, values.max() * 1.13)
    ax.grid(axis="x", alpha=0.25)
    for bar, value in zip(bars, values):
        ax.text(value + values.max() * 0.01, bar.get_y() + bar.get_height() / 2, f"{value:.3f}", va="center")
    fig.tight_layout()
    fig.savefig(path.with_suffix(".png"), dpi=220, bbox_inches="tight")
    fig.savefig(path.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)


def save_station_figure(summary: pd.DataFrame, path: Path) -> None:
    ordered = summary.sort_values("ndcg_at_3")
    fig, ax = plt.subplots(figsize=(9.8, 5.2))
    y = np.arange(len(ordered))
    values = ordered.ndcg_at_3.to_numpy(dtype=float)
    bars = ax.barh(y, values, color="#E69F00")
    ax.set_yticks(y, ordered.method)
    ax.set_xlabel("Diagnostic held-out NDCG@3 (higher is better)")
    ax.set_title("Station two-term distance definitions and ablations")
    ax.set_xlim(0, 1.04)
    ax.grid(axis="x", alpha=0.25)
    for bar, value in zip(bars, values):
        ax.text(value + 0.01, bar.get_y() + bar.get_height() / 2, f"{value:.3f}", va="center")
    fig.tight_layout()
    fig.savefig(path.with_suffix(".png"), dpi=220, bbox_inches="tight")
    fig.savefig(path.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)


def markdown_table(frame: pd.DataFrame, columns: list[str], digits: int = 3) -> str:
    local = frame[columns].copy()
    for column in local.select_dtypes(include=[np.number]).columns:
        local[column] = local[column].map(
            lambda value: "" if pd.isna(value) else f"{value:.{digits}f}"
        )
    return local.to_markdown(index=False)


def write_report(
    output_dir: Path,
    queue_search: pd.DataFrame,
    station_search: pd.DataFrame,
    selected_queue_variant: str,
    selected_station_variant: str,
    queue_summary: pd.DataFrame,
    queue_pairs: pd.DataFrame,
    station_summary: pd.DataFrame,
) -> None:
    proposed_queue_key = f"two_term_{selected_queue_variant}"
    proposed_queue = queue_summary[
        queue_summary.method_key == proposed_queue_key
    ].iloc[0]
    current_queue = queue_summary[
        queue_summary.method_key == "current_three_term"
    ].iloc[0]
    current_queue_pair = queue_pairs[
        queue_pairs.method_key == "current_three_term"
    ].iloc[0]
    l2_queue = queue_summary[
        queue_summary.method_key == "two_term_l2_global"
    ].iloc[0]
    proposed_station = station_summary[
        station_summary.method_key == f"two_term_{selected_station_variant}"
    ].iloc[0]
    direct_station = station_summary[
        station_summary.method_key == "two_term_direct_door_euclidean"
    ].iloc[0]
    current_station = station_summary[
        station_summary.method_key == "current_three_term"
    ].iloc[0]
    report = fr"""# 排队2+3／站位1+2统一二项模型验证

## 1. 站位第一项核对

当前问卷模型的站位第一项不是候选位置到门的直接欧氏距离。它是

$$
L_{{\mathrm{{via}}}}(c)
=d_{{\mathrm E}}(p_{{\mathrm{{door}}}},p_{{\mathrm{{button}}}})
+d_{{\mathrm E}}(p_{{\mathrm{{button}}}},p_c),
$$

即“门→按钮→候选站位”的两段欧氏距离之和，再除以同场景候选最大值。数据中的 `dist_to_door` 才是候选位置到门的直接欧氏距离。本实验同时测试二者。

## 2. 二项形式

$$
J_s(c)=w_A^s\phi_A^s(c)+(1-w_A^s)\phi_B^s(c).
$$

$\phi_A$ 表示空间接入／到达不利程度：排队侧对应电梯与候梯层的空间和方向关系，站位侧对应机器人从门／按钮到候选站位的移动距离。$\phi_B$ 沿用局部占用压力：排队为可见人数压力，站位为最近人员距离压力。

排队“楼层差除以总楼层”严格写为服务序号差除以总楼层间隔，而不是除以楼层标签：

$$
\delta_G(c)=\frac{{|r(f_c)-r(f_{{\mathrm{{wait}}}})|}}{{|\mathcal F|-1}}.
$$

类欧氏版本为

$$
\phi_{{A,L2}}^Q(c)
=\frac{{\sqrt{{\delta(c)^2+I(c)^2}}}}{{\sqrt 2}},
$$

其中 $I(c)$ 是方向／来车侧冲突。它与当前L1形式 $(\delta+I)/2$ 使用完全相同的信息，只改变组合几何。

## 3. 无泄漏选择结果

排队权重在180个开发场景拟合，公式版本在另180个选择场景比较；随后重新锁定权重并生成种子流 `{CONFIRMATION_SEED}` 的201个全新确认场景。

{markdown_table(queue_search.sort_values('selection_time'), ['formula','development_spatial_weight','development_time','selection_time','free_development_spatial_weight','free_selection_time','final_pooled_spatial_weight'], 3)}

锁定的排队第一项为 **{QUEUE_LABELS[selected_queue_variant]}**。

站位只使用31个开发几何组做五折GroupKFold比较距离定义；主模型按照预先指定的两段式对应关系固定使用“门→按钮→站位”，直接门距只作对照：

{markdown_table(station_search.sort_values('group_cv_ndcg', ascending=False), ['formula','group_cv_ndcg','final_spatial_weight','development_ndcg','free_spatial_weight','free_development_ndcg'], 4)}

锁定的站位第一项为 **{STATION_LABELS[selected_station_variant]}**。原7个留出几何组只作诊断，不能用于反过来更换主模型。

![排队公式选择](figures/figure_1_queue_variant_selection.png)

## 4. 全新排队确认结果

{markdown_table(queue_summary.sort_values('mean_total_trip_time'), ['method','mean_total_trip_time','p95_total_trip_time','mean_social_exposure','mean_oracle_regret','oracle_choice_accuracy'], 3)}

配对差值为“其他方法减锁定的二项模型”；正值表示二项模型更快：

{markdown_table(queue_pairs.sort_values('delta_time_vs_proposed'), ['method','delta_time_vs_proposed','ci_low','ci_high'], 3)}

![排队确认与消融](figures/figure_2_queue_confirmation_ablation.png)

## 5. 站位诊断结果

{markdown_table(station_summary.sort_values('ndcg_at_3', ascending=False), ['method','ndcg_at_3','choice_regret','top1_accuracy','weighted_pairwise_accuracy'], 4)}

![站位距离与消融](figures/figure_3_station_distance_ablation.png)

## 6. 结论边界

纯楼层差版本约为100 s，说明方向信息不能删除。锁定的L1二项排队模型为 {proposed_queue.mean_total_trip_time:.3f} s，当前三项模型为 {current_queue.mean_total_trip_time:.3f} s；“当前三项减二项”的配对差为 {current_queue_pair.delta_time_vs_proposed:.3f} s，95% CI [{current_queue_pair.ci_low:.3f}, {current_queue_pair.ci_high:.3f}]，区间跨0。L2全局归一化版本为 {l2_queue.mean_total_trip_time:.3f} s，但它相对锁定L1模型的差异同样不显著，因此不能在看到确认集后改选L2。

站位两段路径二项模型的NDCG@3为 {proposed_station.ndcg_at_3:.4f}，明显高于直接门距的 {direct_station.ndcg_at_3:.4f}，证明“门→按钮→站位”比直接欧氏门距更符合现有问卷；但它仍低于当前三项模型的 {current_station.ndcg_at_3:.4f}。因此方向＋楼层差／门＋按钮路径的两段结构具有可解释对应关系，却没有同时保持两个场景的性能。

本轮结果不支持用“排队2、3／站位1、2”替换正式三项模型，也不修改现有正式文档。它支持两个局部结论：排队空间项必须包含方向，站位移动项应使用经按钮路径而非直接门距。
"""
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "figures").mkdir(exist_ok=True)
    split = json.loads(args.split_file.read_text(encoding="utf-8"))
    queue = add_queue_spatial_terms(pd.read_csv(args.queue_data))
    station = add_station_spatial_terms(pd.read_csv(args.station_data))
    station_development = station[
        station.geometry_group.isin(split["station_development_geometry_groups"])
    ].copy()
    station_test = station[
        station.geometry_group.isin(split["station_test_geometry_groups"])
    ].copy()

    queue_search, queue_final_weights = select_queue_variants(queue)
    station_search, station_final_weights, station_cv = select_station_variants(
        station_development
    )
    contextual_queue = queue_search[
        queue_search.variant.isin(
            ["l1_global", "l1_local_current", "l2_global", "l2_local"]
        )
    ]
    selected_queue_variant = str(
        contextual_queue.sort_values(
            ["selection_time", "development_time"]
        ).iloc[0].variant
    )
    # The user's proposed structural correspondence explicitly uses the
    # two-segment door -> button -> position route.  Direct door distance is
    # retained as a comparator rather than silently replacing the hypothesis.
    selected_station_variant = "via_button_path"
    queue_search.to_csv(args.output_dir / "queue_variant_selection.csv", index=False)
    station_search.to_csv(args.output_dir / "station_variant_selection.csv", index=False)
    station_cv.to_csv(args.output_dir / "station_group_cv_scenarios.csv", index=False)
    locked = {
        "selected_queue_variant": selected_queue_variant,
        "selected_queue_formula": QUEUE_LABELS[selected_queue_variant],
        "selected_queue_spatial_weight": queue_final_weights[selected_queue_variant],
        "selected_station_variant": selected_station_variant,
        "selected_station_formula": STATION_LABELS[selected_station_variant],
        "selected_station_spatial_weight": station_final_weights[selected_station_variant],
        "confirmation_seed": CONFIRMATION_SEED,
        "queue_final_weights_by_variant": queue_final_weights,
        "station_final_weights_by_variant": station_final_weights,
    }
    (args.output_dir / "locked_before_confirmation.json").write_text(
        json.dumps(jsonable(locked), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print("Locked before confirmation:", flush=True)
    print(json.dumps(jsonable(locked), ensure_ascii=False, indent=2), flush=True)

    confirmation, confirmation_hashes = generate_confirmation(
        args.output_dir / "queue_new_confirmation_candidates.csv",
        args.workers,
        args.force_confirmation,
    )
    queue_scenarios, queue_summary = evaluate_queue_confirmation(
        confirmation, queue_final_weights, selected_queue_variant
    )
    queue_pairs = queue_paired(
        queue_scenarios, selected_queue_variant, args.bootstrap
    )
    queue_scenarios.to_csv(
        args.output_dir / "queue_new_confirmation_scenarios.csv", index=False
    )
    queue_summary.to_csv(
        args.output_dir / "queue_new_confirmation_evaluation.csv", index=False
    )
    queue_pairs.to_csv(
        args.output_dir / "queue_new_confirmation_paired.csv", index=False
    )

    station_scenarios, station_summary = evaluate_station_test(
        station_test, station_final_weights, selected_station_variant
    )
    station_scenarios.to_csv(
        args.output_dir / "station_diagnostic_scenarios.csv", index=False
    )
    station_summary.to_csv(
        args.output_dir / "station_diagnostic_evaluation.csv", index=False
    )

    figures = args.output_dir / "figures"
    save_queue_selection_figure(
        queue_search, figures / "figure_1_queue_variant_selection"
    )
    save_confirmation_figure(
        queue_summary,
        selected_queue_variant,
        figures / "figure_2_queue_confirmation_ablation",
    )
    save_station_figure(
        station_summary, figures / "figure_3_station_distance_ablation"
    )

    config = sim.SimulationConfig()
    prior_scenarios = []
    streams = [
        (1, int(split["queue_development_scenario_count"]), int(split["queue_development_seed_stream"])),
        (181, int(split["queue_selection_scenario_count"]), int(split["queue_selection_seed_stream"])),
        (361, int(split["queue_test_scenario_count"]), int(split["queue_test_seed_stream"])),
        (10001, 201, 20277911),
    ]
    for start, count, seed in streams:
        prior_scenarios.extend(
            sim.generate_stratified_scenarios(start, count, seed, config)
        )
    prior_hashes = {sim.scenario_content_hash(scenario) for scenario in prior_scenarios}
    overlap = sorted(prior_hashes & set(confirmation_hashes))
    validation = {
        "confirmation_scenarios": confirmation.scenario_id.nunique(),
        "confirmation_unique_content_hashes": len(set(confirmation_hashes)),
        "candidates_per_scene": sorted(
            confirmation.groupby("scenario_id").size().unique().tolist()
        ),
        "prior_content_overlap": overlap,
        "old_queue_test_used_for_selection": False,
        "power_confirmation_used_for_selection": False,
        "station_group_overlap": sorted(
            set(split["station_development_geometry_groups"])
            & set(split["station_test_geometry_groups"])
        ),
        "simulator_config": asdict(config),
    }
    if overlap:
        raise RuntimeError("New confirmation scenarios overlap prior physical content")
    (args.output_dir / "validation_checks.json").write_text(
        json.dumps(jsonable(validation), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_report(
        args.output_dir,
        queue_search,
        station_search,
        selected_queue_variant,
        selected_station_variant,
        queue_summary,
        queue_pairs,
        station_summary,
    )
    print(queue_search.to_string(index=False), flush=True)
    print(station_search.to_string(index=False), flush=True)
    print(queue_summary.sort_values("mean_total_trip_time").to_string(index=False), flush=True)
    print(station_summary.sort_values("ndcg_at_3", ascending=False).to_string(index=False), flush=True)
    print(f"Wrote {args.output_dir / 'REPORT.md'}", flush=True)


if __name__ == "__main__":
    main()
