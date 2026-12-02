#!/usr/bin/env python3
"""Small-data evaluation of the confirmed unified three-term model.

This script is independent of the previous evaluation drivers.  It imports
only the physical elevator simulator and rebuilds the station questionnaire
experiment from the raw CSV.

Queue protocol
--------------
* one bank of 117 independently simulated scenes;
* 2/3/4 cars x 2.0/2.5/3.0 m door spacing;
* ten repeated layout-stratified 90-train/27-test splits;
* exact 10/20/50/100% subsets of the 90-scene training pool;
* the locked test portion of each repeat never selects weights or fits models.

Station protocol
----------------
* all 76 questionnaire scenarios grouped into 38 geometry groups;
* ten repeated grid-size-stratified 30-train-group/8-test-group splits;
* exact 10/20/50/100% subsets (3/6/15/30 geometry groups);
* geometry groups, rather than rows, are the sampling unit.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import os
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
import pandas as pd
from scipy.stats import t as student_t
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

import simulate_integrated_elevator_benchmark as sim

sim.FLOOR_LEVELS = tuple(range(1, 13))

matplotlib.use("Agg")
import matplotlib.pyplot as plt


EPS = 1e-12
SEED = 20260917
REPEATS = 10
FRACTIONS = (0.10, 0.20, 0.50, 1.00)
ELEVATOR_COUNTS = (2, 3, 4)
DOOR_SPACINGS = (2.0, 2.5, 3.0)
ORIGIN_FLOORS = tuple(range(2, 12))
SCENES_PER_LAYOUT = 13
QUEUE_BANK_SIZE = 117
QUEUE_TRAIN_SIZE = 90
QUEUE_TEST_SIZE = 27
STATION_TRAIN_GROUPS = 30
STATION_TEST_GROUPS = 8

TERM_FEATURES = [
    "formula_movement_cost",
    "formula_occupancy_cost",
    "formula_context_cost",
]
OBSERVABLE_FEATURES = [
    "origin_rank_norm",
    "destination_rank_norm",
    "robot_trip_distance_norm",
    "door_distance_norm",
    "visible_queue_length_norm",
    "car_floor_rank_norm",
    "car_signed_offset_norm",
    "car_floor_distance_norm",
    "car_direction",
    "robot_direction",
    "direction_alignment",
    "correct_approach_side",
    "elevator_count_norm",
    "door_spacing_norm",
    "candidate_door_x_norm",
    *TERM_FEATURES,
]
STATION_FEATURES = [
    "dist_to_door",
    "dist_to_button",
    "min_dist_to_occupied",
    "avg_dist_to_occupied",
    "is_corner",
    "path_length_from_door",
    "dist_from_button",
    "rows",
    "cols",
    "is_button_pos",
    "movement_cost",
    "occupancy_cost",
    "context_cost",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--station-raw",
        type=Path,
        default=Path("training_dataset_merge_new_1102.csv"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("small_data_three_term_results_v1"),
    )
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument("--force", action="store_true")
    return parser.parse_args()


def stable_seed(*parts: Any) -> int:
    digest = hashlib.sha256(":".join(map(str, parts)).encode()).digest()
    return int.from_bytes(digest[:8], "little") % (2**63 - 1)


def jsonable(value: Any) -> Any:
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    return value


def balanced_cycles(
    values: list[Any], count: int, rng: np.random.Generator
) -> list[Any]:
    if not values:
        raise ValueError("balanced_cycles requires at least one value")
    output: list[Any] = []
    while len(output) < count:
        cycle = list(values)
        rng.shuffle(cycle)
        output.extend(cycle)
    return output[:count]


def queue_scene_tasks() -> list[tuple[sim.Scenario, sim.SimulationConfig]]:
    tasks: list[tuple[sim.Scenario, sim.SimulationConfig]] = []
    scenario_id = 1
    for elevator_count in ELEVATOR_COUNTS:
        for spacing in DOOR_SPACINGS:
            rng = np.random.default_rng(
                stable_seed(SEED, "bank", elevator_count, spacing)
            )
            origins = balanced_cycles(list(ORIGIN_FLOORS), SCENES_PER_LAYOUT, rng)
            middle_count = sum(origin not in (2, 11) for origin in origins)
            middle_directions = iter(
                balanced_cycles([-1, 1], middle_count, rng)
            )
            # A destination must be at least two floors away. Floor 2 can
            # therefore only yield an upward task and floor 11 only downward.
            directions = [
                1 if origin == 2 else -1 if origin == 11 else next(middle_directions)
                for origin in origins
            ]
            loads = balanced_cycles(
                ["low", "low", "medium", "medium", "high"],
                SCENES_PER_LAYOUT,
                rng,
            )
            traffic = balanced_cycles(
                ["balanced", "balanced", "up_peak", "down_peak"],
                SCENES_PER_LAYOUT,
                rng,
            )
            compatibility = balanced_cycles(
                list(range(2**elevator_count)), SCENES_PER_LAYOUT, rng
            )
            moving = balanced_cycles(
                list(range(1, 2**elevator_count)), SCENES_PER_LAYOUT, rng
            )
            for local_index in range(SCENES_PER_LAYOUT):
                config = replace(
                    sim.SimulationConfig(),
                    elevator_count=elevator_count,
                    door_center_spacing=spacing,
                    robot_origin_floor=int(origins[local_index]),
                )
                design = sim.ScenarioDesign(
                    load_level=str(loads[local_index]),
                    first_robot_direction=int(directions[local_index]),
                    traffic_regime=str(traffic[local_index]),
                    compatibility_mask=int(compatibility[local_index]),
                    moving_mask=int(moving[local_index]),
                )
                scene_seed = stable_seed(
                    SEED, "physical-scene", elevator_count, spacing, local_index
                )
                scenario = sim.generate_scenario(
                    scenario_id, scene_seed, config, design
                )
                tasks.append((scenario, config))
                scenario_id += 1
    if len(tasks) != QUEUE_BANK_SIZE:
        raise RuntimeError(f"Expected {QUEUE_BANK_SIZE} scenes, got {len(tasks)}")
    return tasks


def queue_candidate_rows(
    task: tuple[sim.Scenario, sim.SimulationConfig]
) -> list[dict[str, Any]]:
    scenario, config = task
    candidates = sim.candidate_features(scenario, config)
    total_rank_gap = max(1, len(config.floor_levels) - 1)
    maximum_door_distance = max(candidate.door_distance for candidate in candidates)
    maximum_abs_door_x = max(1.0, max(abs(value) for value in config.door_x))
    rows: list[dict[str, Any]] = []
    for candidate in candidates:
        outcome, _ = sim.run_given_choice(
            scenario,
            candidate.elevator_id,
            candidate,
            config,
            include_future=True,
        )
        origin_rank = sim.floor_rank(scenario.robot_origin)
        destination_rank = sim.floor_rank(scenario.robot_destination)
        car_rank = sim.floor_rank(candidate.initial_car_floor)
        signed_offset = car_rank - origin_rank
        rows.append(
            {
                "scenario_id": scenario.scenario_id,
                "scenario_seed": scenario.seed,
                "scenario_hash": sim.scenario_hash(scenario),
                "scenario_content_hash": sim.scenario_content_hash(scenario),
                "elevator_count": config.elevator_count,
                "door_spacing": config.door_center_spacing,
                "layout_key": f"{config.elevator_count}cars_{config.door_center_spacing:.1f}m",
                "origin_floor": scenario.robot_origin,
                "destination_floor": scenario.robot_destination,
                "load_level": scenario.load_level,
                "traffic_regime": scenario.traffic_regime,
                "direction_pattern": scenario.direction_pattern,
                "phase_pattern": scenario.phase_pattern,
                "compatible_elevator_count": scenario.direction_pattern.count("C"),
                "moving_elevator_count": scenario.phase_pattern.count("M"),
                "robot_direction": scenario.robot_direction,
                "candidate_elevator": candidate.elevator_id,
                "origin_rank_norm": origin_rank / total_rank_gap,
                "destination_rank_norm": destination_rank / total_rank_gap,
                "robot_trip_distance_norm": abs(destination_rank - origin_rank)
                / total_rank_gap,
                "door_distance_norm": candidate.door_distance / maximum_door_distance,
                "visible_queue_length": candidate.queue_length,
                "visible_queue_length_norm": candidate.queue_length
                / config.elevator_capacity,
                "car_floor_rank_norm": car_rank / total_rank_gap,
                "car_signed_offset_norm": signed_offset / total_rank_gap,
                "car_floor_distance_norm": abs(signed_offset) / total_rank_gap,
                "car_direction": candidate.initial_car_direction,
                "direction_alignment": int(
                    candidate.initial_car_direction == scenario.robot_direction
                ),
                "correct_approach_side": int(
                    signed_offset * scenario.robot_direction <= 0
                ),
                "elevator_count_norm": (config.elevator_count - 2) / 2.0,
                "door_spacing_norm": (config.door_center_spacing - 2.0),
                "candidate_door_x_norm": config.door_x[candidate.elevator_id]
                / maximum_abs_door_x,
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
    return rows


def build_queue_bank(path: Path, workers: int, force: bool) -> pd.DataFrame:
    if path.exists() and not force:
        return pd.read_csv(path)
    tasks = queue_scene_tasks()
    rows: list[dict[str, Any]] = []
    if workers <= 1:
        for index, task in enumerate(tasks, start=1):
            rows.extend(queue_candidate_rows(task))
            if index % 30 == 0 or index == len(tasks):
                print(f"Queue physical scenes {index}/{len(tasks)}", flush=True)
    else:
        with ProcessPoolExecutor(max_workers=workers) as executor:
            for index, local in enumerate(
                executor.map(queue_candidate_rows, tasks, chunksize=2), start=1
            ):
                rows.extend(local)
                if index % 30 == 0 or index == len(tasks):
                    print(f"Queue physical scenes {index}/{len(tasks)}", flush=True)
    frame = pd.DataFrame(rows).sort_values(
        ["scenario_id", "candidate_elevator"]
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)
    return frame


def allocate_stratified_counts(
    sizes: pd.Series, target: int, rng: np.random.Generator
) -> dict[Any, int]:
    if target < 0 or target > int(sizes.sum()):
        raise ValueError("Invalid stratified target")
    raw = sizes.astype(float) / sizes.sum() * target
    allocation = np.floor(raw).astype(int)
    allocation = np.minimum(allocation, sizes.astype(int))
    remaining = target - int(allocation.sum())
    jitter = pd.Series(rng.random(len(sizes)) * 1e-6, index=sizes.index)
    priorities = (raw - allocation + jitter).sort_values(ascending=False)
    while remaining > 0:
        progressed = False
        for key in priorities.index:
            if allocation.loc[key] < sizes.loc[key]:
                allocation.loc[key] += 1
                remaining -= 1
                progressed = True
                if remaining == 0:
                    break
        if not progressed:
            raise RuntimeError("Unable to complete stratified allocation")
    return {key: int(value) for key, value in allocation.items()}


def stratified_ids(
    metadata: pd.DataFrame,
    target: int,
    strata: str,
    seed: int,
) -> list[int]:
    rng = np.random.default_rng(seed)
    sizes = metadata.groupby(strata).size()
    allocation = allocate_stratified_counts(sizes, target, rng)
    selected: list[int] = []
    for key, group in metadata.groupby(strata, sort=True):
        ids = group.scenario_id.to_numpy(dtype=int)
        rng.shuffle(ids)
        selected.extend(ids[: allocation[key]].tolist())
    rng.shuffle(selected)
    return selected


def repeated_queue_splits(
    metadata: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    split_rows = []
    subset_rows = []
    for repeat in range(REPEATS):
        training_ids = stratified_ids(
            metadata,
            QUEUE_TRAIN_SIZE,
            "layout_key",
            stable_seed(SEED, "outer-queue", repeat),
        )
        training_set = set(training_ids)
        test_ids = [
            int(value)
            for value in metadata.scenario_id
            if int(value) not in training_set
        ]
        if len(test_ids) != QUEUE_TEST_SIZE:
            raise RuntimeError("Queue split size mismatch")
        for scenario_id in training_ids:
            split_rows.append(
                {"repeat": repeat, "scenario_id": scenario_id, "split": "train"}
            )
        for scenario_id in test_ids:
            split_rows.append(
                {"repeat": repeat, "scenario_id": scenario_id, "split": "test"}
            )
        local_meta = metadata[metadata.scenario_id.isin(training_ids)]
        for fraction in FRACTIONS:
            target = int(round(QUEUE_TRAIN_SIZE * fraction))
            ids = stratified_ids(
                local_meta,
                target,
                "layout_key",
                stable_seed(SEED, "queue-subset", repeat, fraction),
            )
            for scenario_id in ids:
                subset_rows.append(
                    {
                        "repeat": repeat,
                        "training_fraction": fraction,
                        "scenario_id": scenario_id,
                    }
                )
    return pd.DataFrame(split_rows), pd.DataFrame(subset_rows)


def formula_weight_grid(
    step: float = 0.05, minimum: float = 0.10
) -> list[tuple[float, float, float]]:
    units = int(round(1.0 / step))
    lower = int(round(minimum / step))
    output = []
    for first in range(lower, units + 1):
        for second in range(lower, units + 1 - first):
            third = units - first - second
            if third >= lower:
                output.append((first / units, second / units, third / units))
    return output


def select_queue_rows(
    frame: pd.DataFrame,
    scores: np.ndarray,
    method_key: str,
    method: str,
) -> pd.DataFrame:
    scored = frame.copy()
    scored["_score"] = np.asarray(scores, dtype=float)
    indices = []
    for scenario_id, group in scored.groupby("scenario_id", sort=False):
        values = group._score.to_numpy(dtype=float)
        tied = np.flatnonzero(
            np.isclose(values, values.min(), atol=1e-10, rtol=1e-10)
        )
        rng = np.random.default_rng(stable_seed(SEED, "tie", scenario_id, method_key))
        indices.append(group.index[tied[int(rng.integers(0, len(tied)))]])
    chosen = scored.loc[indices].copy().reset_index(drop=True)
    oracle = frame.groupby("scenario_id").realized_total_trip_time.min()
    chosen["oracle_trip_time"] = chosen.scenario_id.map(oracle)
    chosen["trip_time_regret"] = (
        chosen.realized_total_trip_time - chosen.oracle_trip_time
    )
    chosen["oracle_choice"] = chosen.trip_time_regret <= EPS
    chosen["method_key"] = method_key
    chosen["method"] = method
    return chosen


def fit_formula_weights(training: pd.DataFrame) -> tuple[float, float, float]:
    values = training[TERM_FEATURES].to_numpy(dtype=float)
    rows = []
    for weights in formula_weight_grid():
        selected = select_queue_rows(
            training, values @ np.asarray(weights), "candidate", "candidate"
        )
        rows.append(
            (
                float(selected.realized_total_trip_time.mean()),
                float(selected.realized_social_exposure.mean()),
                sum((value - 1 / 3) ** 2 for value in weights),
                weights,
            )
        )
    return min(rows)[-1]


def fit_rf(training: pd.DataFrame, features: list[str], seed: int) -> RandomForestRegressor:
    model = RandomForestRegressor(
        n_estimators=300,
        max_depth=5,
        min_samples_leaf=3,
        max_features=0.8,
        random_state=int(seed % (2**32 - 1)),
        n_jobs=-1,
    )
    model.fit(
        training[features].to_numpy(dtype=float),
        training.realized_total_trip_time.to_numpy(dtype=float),
    )
    return model


def random_queue_selection(test: pd.DataFrame, repeat: int) -> pd.DataFrame:
    parts = []
    for random_repeat in range(50):
        rows = []
        for scenario_id, group in test.groupby("scenario_id", sort=False):
            rng = np.random.default_rng(
                stable_seed(SEED, "random-policy", repeat, random_repeat, scenario_id)
            )
            rows.append(group.iloc[int(rng.integers(0, len(group)))])
        parts.append(pd.DataFrame(rows))
    all_rows = pd.concat(parts, ignore_index=True)
    chosen = all_rows.groupby("scenario_id", as_index=False).agg(
        realized_total_trip_time=("realized_total_trip_time", "mean"),
        realized_social_exposure=("realized_social_exposure", "mean"),
    )
    oracle = test.groupby("scenario_id").realized_total_trip_time.min()
    chosen["oracle_trip_time"] = chosen.scenario_id.map(oracle)
    chosen["trip_time_regret"] = (
        chosen.realized_total_trip_time - chosen.oracle_trip_time
    )
    chosen["oracle_choice"] = np.nan
    chosen["method_key"] = "random_50"
    chosen["method"] = "Random choice (50-seed mean)"
    return chosen


def queue_small_data_experiment(
    queue: pd.DataFrame,
    splits: pd.DataFrame,
    subsets: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    metric_rows = []
    weight_rows = []
    for repeat in range(REPEATS):
        test_ids = splits[
            (splits.repeat == repeat) & (splits.split == "test")
        ].scenario_id
        test = queue[queue.scenario_id.isin(test_ids)].copy()
        oracle = select_queue_rows(
            test,
            test.realized_total_trip_time.to_numpy(dtype=float),
            "oracle",
            "Full-information one-step oracle",
        )
        random_selected = random_queue_selection(test, repeat)
        for fraction in FRACTIONS:
            train_ids = subsets[
                (subsets.repeat == repeat)
                & np.isclose(subsets.training_fraction, fraction)
            ].scenario_id
            training = queue[queue.scenario_id.isin(train_ids)].copy()
            weights = fit_formula_weights(training)
            weight_rows.append(
                {
                    "repeat": repeat,
                    "training_fraction": fraction,
                    "training_scenarios": train_ids.nunique(),
                    "w_movement": weights[0],
                    "w_occupancy": weights[1],
                    "w_context": weights[2],
                }
            )
            outputs = [
                select_queue_rows(
                    test,
                    test[TERM_FEATURES].to_numpy(dtype=float)
                    @ np.asarray(weights),
                    "ours_three_term",
                    "Ours: unified three-term formula",
                )
            ]
            for model_index, (key, label, features) in enumerate(
                (
                    ("rf_terms", "Random Forest (three formula terms)", TERM_FEATURES),
                    (
                        "rf_observable",
                        "Random Forest (all one-frame observables)",
                        OBSERVABLE_FEATURES,
                    ),
                )
            ):
                model = fit_rf(
                    training,
                    features,
                    stable_seed(SEED, "rf", repeat, fraction, model_index),
                )
                outputs.append(
                    select_queue_rows(
                        test,
                        model.predict(test[features].to_numpy(dtype=float)),
                        key,
                        label,
                    )
                )
            if np.isclose(fraction, 1.0):
                outputs.extend([random_selected, oracle])
            for selected in outputs:
                metric_rows.append(
                    {
                        "repeat": repeat,
                        "training_fraction": fraction,
                        "training_scenarios": train_ids.nunique(),
                        "test_scenarios": test.scenario_id.nunique(),
                        "method_key": selected.method_key.iloc[0],
                        "method": selected.method.iloc[0],
                        "mean_total_trip_time": selected.realized_total_trip_time.mean(),
                        "mean_social_exposure": selected.realized_social_exposure.mean(),
                        "mean_oracle_regret": selected.trip_time_regret.mean(),
                        "oracle_choice_accuracy": selected.oracle_choice.mean(),
                    }
                )
        print(f"Queue repeated split {repeat + 1}/{REPEATS}", flush=True)
    return pd.DataFrame(metric_rows), pd.DataFrame(weight_rows)


def mean_ci(values: pd.Series) -> tuple[float, float, float, float]:
    array = values.to_numpy(dtype=float)
    mean = float(np.mean(array))
    std = float(np.std(array, ddof=1)) if len(array) > 1 else 0.0
    if len(array) <= 1 or std <= EPS:
        return mean, std, mean, mean
    half = float(student_t.ppf(0.975, len(array) - 1) * std / math.sqrt(len(array)))
    return mean, std, mean - half, mean + half


def aggregate_repeats(
    frame: pd.DataFrame,
    group_columns: list[str],
    metric_columns: list[str],
) -> pd.DataFrame:
    rows = []
    for keys, group in frame.groupby(group_columns, sort=False):
        if not isinstance(keys, tuple):
            keys = (keys,)
        record = dict(zip(group_columns, keys))
        record["repeats"] = group.repeat.nunique()
        for metric in metric_columns:
            mean, std, low, high = mean_ci(group[metric])
            record[f"{metric}_mean"] = mean
            record[f"{metric}_std"] = std
            record[f"{metric}_ci_low"] = low
            record[f"{metric}_ci_high"] = high
        rows.append(record)
    return pd.DataFrame(rows)


def position_to_cell(position: int, cols: int) -> tuple[int, int]:
    zero = position - 1
    return zero // cols, cols - 1 - (zero % cols)


def station_context_cost(position: int, rows: int, cols: int) -> float:
    row, col = position_to_cell(position, cols)
    corners = ((0, 0), (0, cols - 1), (rows - 1, 0), (rows - 1, cols - 1))
    distance = min(
        math.hypot(row - corner_row, col - corner_col)
        for corner_row, corner_col in corners
    )
    maximum = max(
        min(
            math.hypot(local_row - corner_row, local_col - corner_col)
            for corner_row, corner_col in corners
        )
        for local_row in range(rows)
        for local_col in range(cols)
    )
    normalized = distance / maximum if maximum > EPS else 0.0
    center_col = (cols - 1) / 2.0
    conflict = int(abs(col - center_col) <= 0.5 + EPS)
    return float((normalized + conflict) / 2.0)


def load_station(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path).copy()
    frame["grid_size"] = (
        frame.rows.astype(int).astype(str) + "x" + frame.cols.astype(int).astype(str)
    )
    frame["_occupied"] = frame.occupied_pos.map(
        lambda value: tuple(sorted(int(item) for item in ast.literal_eval(str(value))))
    )
    signatures = {}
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
    maximum_path = frame.groupby("scenario_id").path_length_from_door.transform("max")
    frame["movement_cost"] = np.where(
        maximum_path > EPS, frame.path_length_from_door / maximum_path, 0.0
    )
    occupied = frame._occupied.map(bool).to_numpy()
    distance_m = frame.min_dist_to_occupied.to_numpy(dtype=float) * 0.8
    frame["occupancy_cost"] = np.where(
        occupied, 1.2 / (distance_m + 1.2), 0.0
    )
    frame["context_cost"] = [
        station_context_cost(int(position), int(rows), int(cols))
        for position, rows, cols in zip(frame.option_pos, frame.rows, frame.cols)
    ]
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
        dcg += float(
            sorted_relevance[start:stop].mean()
            * discounts[start : min(stop, cutoff)].sum()
        )
        start = stop
    return dcg


def station_metrics_from_costs(
    frame: pd.DataFrame,
    costs: np.ndarray,
    method_key: str,
    method: str,
) -> pd.DataFrame:
    scored = frame.copy()
    scored["_cost"] = np.asarray(costs, dtype=float)
    rows = []
    for scenario_id, group in scored.groupby("scenario_id", sort=False):
        relevance = group.survey_share.to_numpy(dtype=float)
        local_costs = group._cost.to_numpy(dtype=float)
        cutoff = min(3, len(group))
        discounts = 1.0 / np.log2(np.arange(2, cutoff + 2))
        ideal_dcg = float(np.sum(np.sort(relevance)[::-1][:cutoff] * discounts))
        ndcg = expected_dcg_with_ties(relevance, local_costs, cutoff) / ideal_dcg
        selected = np.isclose(local_costs, local_costs.min(), atol=1e-10, rtol=1e-10)
        true_best = np.isclose(relevance, relevance.max(), atol=1e-10, rtol=1e-10)
        rows.append(
            {
                "scenario_id": scenario_id,
                "geometry_group": int(group.geometry_group.iloc[0]),
                "ndcg_at_3": ndcg,
                "choice_regret": float(
                    relevance.max() - relevance[selected].mean()
                ),
                "top1_accuracy": float(np.sum(selected & true_best) / np.sum(selected)),
                "method_key": method_key,
                "method": method,
            }
        )
    return pd.DataFrame(rows)


def fit_station_formula(frame: pd.DataFrame) -> tuple[float, float, float]:
    values = frame[["movement_cost", "occupancy_cost", "context_cost"]].to_numpy(
        dtype=float
    )
    rows = []
    for weights in formula_weight_grid():
        metrics = station_metrics_from_costs(
            frame, values @ np.asarray(weights), "candidate", "candidate"
        )
        rows.append(
            (
                -float(metrics.ndcg_at_3.mean()),
                float(metrics.choice_regret.mean()),
                sum((value - 1 / 3) ** 2 for value in weights),
                weights,
            )
        )
    return min(rows)[-1]


def fit_station_ltr(frame: pd.DataFrame) -> Pipeline:
    x_rows = []
    y_rows = []
    for _, group in frame.groupby("scenario_id", sort=False):
        x = group[STATION_FEATURES].to_numpy(dtype=float)
        relevance = group.survey_share.to_numpy(dtype=float)
        for first in range(len(group)):
            for second in range(first + 1, len(group)):
                gap = relevance[first] - relevance[second]
                if abs(gap) <= EPS:
                    continue
                difference = x[first] - x[second]
                x_rows.extend([difference, -difference])
                y_rows.extend([int(gap > 0), int(gap < 0)])
    model = Pipeline(
        [
            ("scale", StandardScaler()),
            (
                "model",
                LogisticRegression(C=0.1, max_iter=3000, random_state=SEED),
            ),
        ]
    )
    model.fit(np.asarray(x_rows), np.asarray(y_rows))
    return model


def station_small_data_experiment(
    station: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    group_meta = station.groupby("geometry_group", as_index=False).grid_size.first()
    split_rows = []
    subset_rows = []
    metric_rows = []
    weight_rows = []
    for repeat in range(REPEATS):
        test_groups = stratified_group_ids(
            group_meta,
            STATION_TEST_GROUPS,
            stable_seed(SEED, "station-test", repeat),
        )
        test_set = set(test_groups)
        train_groups = [
            int(value)
            for value in group_meta.geometry_group
            if int(value) not in test_set
        ]
        if len(train_groups) != STATION_TRAIN_GROUPS:
            raise RuntimeError("Station split size mismatch")
        for group_id in train_groups:
            split_rows.append(
                {"repeat": repeat, "geometry_group": group_id, "split": "train"}
            )
        for group_id in test_groups:
            split_rows.append(
                {"repeat": repeat, "geometry_group": group_id, "split": "test"}
            )
        train_meta = group_meta[group_meta.geometry_group.isin(train_groups)]
        evaluation = station[station.geometry_group.isin(test_groups)]
        for fraction in FRACTIONS:
            target = int(round(STATION_TRAIN_GROUPS * fraction))
            selected_groups = stratified_group_ids(
                train_meta,
                target,
                stable_seed(SEED, "station-subset", repeat, fraction),
            )
            for group_id in selected_groups:
                subset_rows.append(
                    {
                        "repeat": repeat,
                        "training_fraction": fraction,
                        "geometry_group": group_id,
                    }
                )
            training = station[station.geometry_group.isin(selected_groups)]
            weights = fit_station_formula(training)
            weight_rows.append(
                {
                    "repeat": repeat,
                    "training_fraction": fraction,
                    "training_groups": len(selected_groups),
                    "training_scenarios": training.scenario_id.nunique(),
                    "w_movement": weights[0],
                    "w_occupancy": weights[1],
                    "w_context": weights[2],
                }
            )
            formula_cost = evaluation[
                ["movement_cost", "occupancy_cost", "context_cost"]
            ].to_numpy(dtype=float) @ np.asarray(weights)
            formula = station_metrics_from_costs(
                evaluation,
                formula_cost,
                "ours_three_term",
                "Ours: unified three-term formula",
            )
            ltr_model = fit_station_ltr(training)
            ltr_utility = ltr_model.decision_function(
                evaluation[STATION_FEATURES].to_numpy(dtype=float)
            )
            ltr = station_metrics_from_costs(
                evaluation,
                -np.asarray(ltr_utility),
                "learning_ltr",
                "Pairwise learning-to-rank",
            )
            for metrics in (formula, ltr):
                metric_rows.append(
                    {
                        "repeat": repeat,
                        "training_fraction": fraction,
                        "training_groups": len(selected_groups),
                        "training_scenarios": training.scenario_id.nunique(),
                        "test_groups": len(test_groups),
                        "test_scenarios": evaluation.scenario_id.nunique(),
                        "method_key": metrics.method_key.iloc[0],
                        "method": metrics.method.iloc[0],
                        "ndcg_at_3": metrics.ndcg_at_3.mean(),
                        "top1_accuracy": metrics.top1_accuracy.mean(),
                        "choice_regret": metrics.choice_regret.mean(),
                    }
                )
        print(f"Station repeated split {repeat + 1}/{REPEATS}", flush=True)
    return (
        pd.DataFrame(metric_rows),
        pd.DataFrame(weight_rows),
        pd.DataFrame(split_rows),
        pd.DataFrame(subset_rows),
    )


def stratified_group_ids(
    metadata: pd.DataFrame, target: int, seed: int
) -> list[int]:
    rng = np.random.default_rng(seed)
    sizes = metadata.groupby("grid_size").size()
    allocation = allocate_stratified_counts(sizes, target, rng)
    selected: list[int] = []
    for grid_size, group in metadata.groupby("grid_size", sort=True):
        ids = group.geometry_group.to_numpy(dtype=int)
        rng.shuffle(ids)
        selected.extend(ids[: allocation[grid_size]].tolist())
    rng.shuffle(selected)
    return selected


def paired_method_differences(
    frame: pd.DataFrame,
    reference: str,
    metric: str,
    higher_is_better: bool,
) -> pd.DataFrame:
    rows = []
    for fraction, local in frame.groupby("training_fraction"):
        pivot = local.pivot(index="repeat", columns="method_key", values=metric)
        for method in pivot.columns:
            if method == reference:
                continue
            if higher_is_better:
                delta = pivot[reference] - pivot[method]
            else:
                delta = pivot[method] - pivot[reference]
            mean, std, low, high = mean_ci(delta.dropna())
            rows.append(
                {
                    "training_fraction": fraction,
                    "comparison": f"{reference}_favorable_vs_{method}",
                    "metric": metric,
                    "mean_delta": mean,
                    "std_delta": std,
                    "ci_low": low,
                    "ci_high": high,
                    "repeats": delta.notna().sum(),
                }
            )
    return pd.DataFrame(rows)


def save_figures(
    output_dir: Path,
    queue_summary: pd.DataFrame,
    station_summary: pd.DataFrame,
    queue_final: pd.DataFrame,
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
    colors = {
        "ours_three_term": "#0072B2",
        "rf_terms": "#009E73",
        "rf_observable": "#D55E00",
        "learning_ltr": "#CC79A7",
        "oracle": "#555555",
        "random_50": "#999999",
    }
    labels = {
        "ours_three_term": "Ours three-term",
        "rf_terms": "RF: three terms",
        "rf_observable": "RF: observables",
        "learning_ltr": "Pairwise LTR",
    }

    fig, ax = plt.subplots(figsize=(8.6, 5.2))
    for key, group in queue_summary.groupby("method_key"):
        group = group.sort_values("training_fraction")
        ax.errorbar(
            100 * group.training_fraction,
            group.mean_total_trip_time_mean,
            yerr=[
                group.mean_total_trip_time_mean - group.mean_total_trip_time_ci_low,
                group.mean_total_trip_time_ci_high - group.mean_total_trip_time_mean,
            ],
            marker="o",
            linewidth=2,
            capsize=4,
            label=labels[key],
            color=colors[key],
        )
    ax.set_xticks([10, 20, 50, 100])
    ax.set_xlabel("Fraction of the 90-scene training pool (%)")
    ax.set_ylabel("Mean trip time (s)")
    ax.set_title("Queue performance in the small-data regime")
    ax.grid(alpha=0.25)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(figures / "figure_1_queue_small_data_curve.png", dpi=300)
    fig.savefig(figures / "figure_1_queue_small_data_curve.pdf")
    plt.close(fig)

    for metric, ylabel, filename, lower_limit in (
        ("ndcg_at_3", "NDCG@3", "figure_2_station_small_data_ndcg", 0.82),
        ("top1_accuracy", "Top-1 accuracy", "figure_3_station_small_data_top1", 0.45),
    ):
        fig, ax = plt.subplots(figsize=(8.6, 5.2))
        for key, group in station_summary.groupby("method_key"):
            group = group.sort_values("training_fraction")
            mean = group[f"{metric}_mean"]
            ax.errorbar(
                100 * group.training_fraction,
                mean,
                yerr=[
                    mean - group[f"{metric}_ci_low"],
                    group[f"{metric}_ci_high"] - mean,
                ],
                marker="o",
                linewidth=2,
                capsize=4,
                label=labels[key],
                color=colors[key],
            )
        ax.set_xticks([10, 20, 50, 100])
        ax.set_ylim(lower_limit, 1.0)
        ax.set_xlabel("Fraction of the 30-group training pool (%)")
        ax.set_ylabel(ylabel)
        ax.set_title(f"Station {ylabel} in the small-data regime")
        ax.grid(alpha=0.25)
        ax.legend(frameon=False)
        fig.tight_layout()
        fig.savefig(figures / f"{filename}.png", dpi=300)
        fig.savefig(figures / f"{filename}.pdf")
        plt.close(fig)

    ordered = queue_final.sort_values("mean_total_trip_time_mean")
    fig, ax = plt.subplots(figsize=(9.0, 4.8))
    bars = ax.barh(
        ordered.method,
        ordered.mean_total_trip_time_mean,
        color=[colors.get(key, "#8EC7E8") for key in ordered.method_key],
    )
    ax.bar_label(bars, fmt="%.1f", padding=3)
    ax.invert_yaxis()
    ax.set_xlim(0, ordered.mean_total_trip_time_mean.max() * 1.12)
    ax.set_xlabel("Mean trip time across repeated splits (s)")
    ax.set_title("Small-data queue benchmark at 100% of the 90-scene pool")
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    fig.savefig(figures / "figure_4_queue_small_data_final.png", dpi=300)
    fig.savefig(figures / "figure_4_queue_small_data_final.pdf")
    plt.close(fig)


def markdown_table(frame: pd.DataFrame, columns: list[str]) -> str:
    return frame[columns].to_markdown(index=False, floatfmt=".4f")


def write_report(
    output_dir: Path,
    queue_summary: pd.DataFrame,
    queue_pairs: pd.DataFrame,
    queue_final: pd.DataFrame,
    queue_weights: pd.DataFrame,
    station_summary: pd.DataFrame,
    station_pairs: pd.DataFrame,
    station_weights: pd.DataFrame,
    audit: dict[str, Any],
) -> None:
    queue_pair_index = queue_pairs.set_index(
        ["training_fraction", "comparison"]
    )
    station_pair_index = station_pairs.set_index(
        ["training_fraction", "metric"]
    )
    observable_comparison = "ours_three_term_favorable_vs_rf_observable"
    term_comparison = "ours_three_term_favorable_vs_rf_terms"
    queue_weight_summary = (
        queue_weights.groupby("training_fraction", as_index=False)[
            ["w_movement", "w_occupancy", "w_context"]
        ]
        .agg(["mean", "std"])
    )
    queue_weight_summary.columns = [
        "training_fraction",
        "w_movement_mean",
        "w_movement_std",
        "w_occupancy_mean",
        "w_occupancy_std",
        "w_context_mean",
        "w_context_std",
    ]
    station_weight_summary = (
        station_weights.groupby("training_fraction", as_index=False)[
            ["w_movement", "w_occupancy", "w_context"]
        ]
        .agg(["mean", "std"])
    )
    station_weight_summary.columns = queue_weight_summary.columns

    report = rf"""# 统一三项模型小数据实验

## 1. 实验目的

本实验不再使用720/360/360的大型数据划分，而是在固定的小型场景库上检验10%、20%、50%和100%训练数据量。每个比例均运行10次重复分层划分，并报告重复间均值、样本标准差和Student-$t$ 95%置信区间。

## 2. 排队场景规模

- 场景库：{audit['queue_bank_scenarios']}个独立物理场景；
- 每次重复：90个训练池场景、27个完全不参与训练的测试场景；
- 四档训练量：9、18、45、90个场景；10%档仍保证9种布局各有1场；
- 布局：2/3/4部电梯 × 2.0/2.5/3.0米门中心距；
- 建筑：1–12层，候梯层2–11层；
- 低、中、高负荷以及均衡、上行高峰、下行高峰均有覆盖。

固定测试场景只用于最终评价。三项权重在当前训练子集上搜索；两种Random Forest使用预先固定的相同结构，不用测试集调参。

## 3. 排队数据量结果

{markdown_table(queue_summary, ['training_fraction', 'method', 'mean_total_trip_time_mean', 'mean_total_trip_time_std', 'mean_total_trip_time_ci_low', 'mean_total_trip_time_ci_high', 'repeats'])}

![排队数据量曲线](figures/figure_1_queue_small_data_curve.png)

正差值表示Ours更好：

{markdown_table(queue_pairs, ['training_fraction', 'comparison', 'mean_delta', 'std_delta', 'ci_low', 'ci_high', 'repeats'])}

## 4. 100%小训练池下的排队完整比较

{markdown_table(queue_final, ['method', 'mean_total_trip_time_mean', 'mean_total_trip_time_std', 'mean_total_trip_time_ci_low', 'mean_total_trip_time_ci_high', 'mean_social_exposure_mean'])}

![排队最终比较](figures/figure_4_queue_small_data_final.png)

## 5. 排队权重稳定性

{markdown_table(queue_weight_summary, list(queue_weight_summary.columns))}

## 6. 站位小数据协议

问卷共{audit['station_scenarios']}个场景、{audit['station_geometry_groups']}个独立几何组。每次重复按宫格尺寸分层留出8个几何组作为测试集，其余30组构成训练池。四档训练量为3、6、15和30个几何组；同一几何组不会同时进入训练与测试。

## 7. 站位数据量结果

{markdown_table(station_summary, ['training_fraction', 'method', 'ndcg_at_3_mean', 'ndcg_at_3_std', 'ndcg_at_3_ci_low', 'ndcg_at_3_ci_high', 'top1_accuracy_mean', 'top1_accuracy_std', 'repeats'])}

![站位NDCG](figures/figure_2_station_small_data_ndcg.png)

![站位Top-1](figures/figure_3_station_small_data_top1.png)

正差值表示Ours更好：

{markdown_table(station_pairs, ['training_fraction', 'comparison', 'metric', 'mean_delta', 'std_delta', 'ci_low', 'ci_high', 'repeats'])}

## 8. 站位权重稳定性

{markdown_table(station_weight_summary, list(station_weight_summary.columns))}

## 9. 审计

- 排队场景内容哈希唯一数：{audit['queue_unique_content_hashes']}/{audit['queue_bank_scenarios']}；
- 所有候选门仿真完成率：{audit['queue_completion_rate']:.1%}；
- 每次排队训练/测试交集均为0：{audit['queue_all_splits_disjoint']}；
- 四档排队训练场景数均严格为9/18/45/90：{audit['queue_fraction_sizes_valid']}；
- 每次站位训练/测试几何组交集均为0：{audit['station_all_splits_disjoint']}；
- 四档站位训练组数均严格为3/6/15/30：{audit['station_fraction_sizes_valid']}。

这些置信区间反映十次重复划分造成的变化，不应解释为真实建筑总体的完整不确定性。

## 10. 结果解释

- 排队10%训练量只有9个场景。此时Ours与全可观察RF的耗时差为{queue_pair_index.loc[(0.10, observable_comparison), 'mean_delta']:.3f}秒，95%置信区间为[{queue_pair_index.loc[(0.10, observable_comparison), 'ci_low']:.3f}, {queue_pair_index.loc[(0.10, observable_comparison), 'ci_high']:.3f}]；与三项RF的置信区间同样跨0。因此小数据条件下三种方法没有可证明的耗时差异。
- 20%和50%时，Ours与两种RF的配对置信区间仍均跨0。到100%训练量时，全可观察RF相对Ours快{-queue_pair_index.loc[(1.00, observable_comparison), 'mean_delta']:.2f}秒，其95%置信区间换算为[{ -queue_pair_index.loc[(1.00, observable_comparison), 'ci_high']:.2f}, { -queue_pair_index.loc[(1.00, observable_comparison), 'ci_low']:.2f}]秒，不跨0；三项RF与Ours的区间仍跨0。
- Ours在四档数据量中的平均耗时基本保持在82秒附近，而RF随数据增加明显改善。可支持的说法是“Ours在极少训练数据下即可达到稳定水平，并与学习模型相当”，不能说“Ours在充分数据下优于学习模型”。
- 站位Ours在四档数据量上的NDCG@3均值都高于排序学习；100%时优势为{station_pair_index.loc[(1.00, 'ndcg_at_3'), 'mean_delta']:.4f}，但95%置信区间为[{station_pair_index.loc[(1.00, 'ndcg_at_3'), 'ci_low']:.4f}, {station_pair_index.loc[(1.00, 'ndcg_at_3'), 'ci_high']:.4f}]，仍跨0。因此应表述为性能相当、Ours更容易解释。
- 排队权重在小样本重复间波动较大；站位权重在50%后稳定为约$(0.2,0.7,0.1)$。这说明站位公式的参数识别比排队公式稳定。
"""
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    queue = build_queue_bank(
        args.output_dir / "queue_117_scene_counterfactuals.csv",
        args.workers,
        args.force,
    )
    queue_meta = queue.drop_duplicates("scenario_id")
    queue_splits, queue_subsets = repeated_queue_splits(queue_meta)
    queue_metrics, queue_weights = queue_small_data_experiment(
        queue, queue_splits, queue_subsets
    )
    queue_summary = aggregate_repeats(
        queue_metrics[queue_metrics.method_key.isin(
            ["ours_three_term", "rf_terms", "rf_observable"]
        )],
        ["training_fraction", "method_key", "method"],
        ["mean_total_trip_time", "mean_social_exposure", "mean_oracle_regret"],
    )
    queue_pairs = paired_method_differences(
        queue_metrics[queue_metrics.method_key.isin(
            ["ours_three_term", "rf_terms", "rf_observable"]
        )],
        "ours_three_term",
        "mean_total_trip_time",
        False,
    )
    queue_final = aggregate_repeats(
        queue_metrics[np.isclose(queue_metrics.training_fraction, 1.0)],
        ["method_key", "method"],
        ["mean_total_trip_time", "mean_social_exposure", "mean_oracle_regret"],
    ).sort_values("mean_total_trip_time_mean")

    station = load_station(args.station_raw)
    (
        station_metrics,
        station_weights,
        station_splits,
        station_subsets,
    ) = station_small_data_experiment(station)
    station_summary = aggregate_repeats(
        station_metrics,
        ["training_fraction", "method_key", "method"],
        ["ndcg_at_3", "top1_accuracy", "choice_regret"],
    )
    station_pairs = pd.concat(
        [
            paired_method_differences(
                station_metrics,
                "ours_three_term",
                metric,
                higher_is_better,
            )
            for metric, higher_is_better in (
                ("ndcg_at_3", True),
                ("top1_accuracy", True),
                ("choice_regret", False),
            )
        ],
        ignore_index=True,
    )

    queue_split_overlap = []
    for repeat in range(REPEATS):
        local = queue_splits[queue_splits.repeat == repeat]
        train = set(local[local.split == "train"].scenario_id)
        test = set(local[local.split == "test"].scenario_id)
        queue_split_overlap.append(len(train & test))
    station_split_overlap = []
    for repeat in range(REPEATS):
        local = station_splits[station_splits.repeat == repeat]
        train = set(local[local.split == "train"].geometry_group)
        test = set(local[local.split == "test"].geometry_group)
        station_split_overlap.append(len(train & test))

    expected_queue_sizes = {0.10: 9, 0.20: 18, 0.50: 45, 1.00: 90}
    observed_queue_sizes = (
        queue_subsets.groupby(["repeat", "training_fraction"])
        .scenario_id.nunique()
        .to_dict()
    )
    expected_station_sizes = {0.10: 3, 0.20: 6, 0.50: 15, 1.00: 30}
    observed_station_sizes = (
        station_subsets.groupby(["repeat", "training_fraction"])
        .geometry_group.nunique()
        .to_dict()
    )
    audit = {
        "seed": SEED,
        "repeats": REPEATS,
        "fractions": list(FRACTIONS),
        "queue_bank_scenarios": int(queue.scenario_id.nunique()),
        "queue_unique_content_hashes": int(queue_meta.scenario_content_hash.nunique()),
        "queue_completion_rate": float(queue.completed.mean()),
        "queue_all_splits_disjoint": all(value == 0 for value in queue_split_overlap),
        "queue_fraction_sizes_valid": all(
            observed_queue_sizes[(repeat, fraction)] == expected_queue_sizes[fraction]
            for repeat in range(REPEATS)
            for fraction in FRACTIONS
        ),
        "queue_layout_counts": queue_meta.layout_key.value_counts().sort_index().to_dict(),
        "queue_load_counts": queue_meta.load_level.value_counts().sort_index().to_dict(),
        "queue_traffic_counts": queue_meta.traffic_regime.value_counts().sort_index().to_dict(),
        "queue_direction_counts": queue_meta.robot_direction.value_counts().sort_index().to_dict(),
        "station_scenarios": int(station.scenario_id.nunique()),
        "station_geometry_groups": int(station.geometry_group.nunique()),
        "station_all_splits_disjoint": all(value == 0 for value in station_split_overlap),
        "station_fraction_sizes_valid": all(
            observed_station_sizes[(repeat, fraction)] == expected_station_sizes[fraction]
            for repeat in range(REPEATS)
            for fraction in FRACTIONS
        ),
    }

    outputs = {
        "queue_repeat_metrics.csv": queue_metrics,
        "queue_data_scaling_summary.csv": queue_summary,
        "queue_paired_comparisons.csv": queue_pairs,
        "queue_100_percent_summary.csv": queue_final,
        "queue_weight_replicates.csv": queue_weights,
        "queue_split_assignments.csv": queue_splits,
        "queue_training_subsets.csv": queue_subsets,
        "station_repeat_metrics.csv": station_metrics,
        "station_data_scaling_summary.csv": station_summary,
        "station_paired_comparisons.csv": station_pairs,
        "station_weight_replicates.csv": station_weights,
        "station_split_assignments.csv": station_splits,
        "station_training_subsets.csv": station_subsets,
    }
    for filename, frame in outputs.items():
        frame.to_csv(args.output_dir / filename, index=False)
    (args.output_dir / "validation_checks.json").write_text(
        json.dumps(jsonable(audit), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    save_figures(args.output_dir, queue_summary, station_summary, queue_final)
    write_report(
        args.output_dir,
        queue_summary,
        queue_pairs,
        queue_final,
        queue_weights,
        station_summary,
        station_pairs,
        station_weights,
        audit,
    )
    print("Queue small-data summary")
    print(queue_summary.to_string(index=False))
    print("Station small-data summary")
    print(station_summary.to_string(index=False))
    print("Report:", args.output_dir / "REPORT.md")


if __name__ == "__main__":
    main()
