#!/usr/bin/env python3
"""Expanded evaluation of the confirmed unified three-term formula.

The driver is independent of earlier experiment scripts.  It reuses only the
physical simulator and rebuilds station terms from the raw questionnaire.

Queue experiment
----------------
* 2, 3, and 4 elevators;
* 2.0, 2.5, and 3.0 m centre-to-centre door spacing;
* robot origin floors 2--11 in a 1--12 floor building;
* independently generated development, validation, and locked test scenes;
* training-budget and validation-allocation sensitivity;
* three-term formula versus Random Forest baselines using either the same
  three formula terms or all one-frame observable features.

Station experiment
------------------
* leave-one-geometry-group-out evaluation over all questionnaire data;
* training-data fractions;
* leave-one-grid-size-out transfer across 2x2, 2x3, 3x2, and 3x3 cabins.

No final-test result is used to change weights, scenario distributions, model
families, or reported configurations.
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
from typing import Any, Iterable

import matplotlib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

import simulate_integrated_elevator_benchmark as sim

# This experiment follows the final 1--12 floor specification.  The physical
# simulator resolves every floor operation through this shared ordered tuple,
# so setting it here keeps the benchmark isolated from archived -1--12 runs.
sim.FLOOR_LEVELS = tuple(range(1, 13))

matplotlib.use("Agg")
import matplotlib.pyplot as plt


EPS = 1e-12
SEED = 20260916
ELEVATOR_COUNTS = (2, 3, 4)
DOOR_SPACINGS = (2.0, 2.5, 3.0)
ORIGIN_FLOORS = tuple(range(2, 12))
QUEUE_VOLUME_BUDGETS = (
    ("small", 1, 1),
    ("quarter", 2, 1),
    ("half", 4, 2),
    ("full", 8, 4),
)
QUEUE_VALIDATION_ALLOCATIONS = (
    ("small_validation", 10, 2),
    ("standard_validation", 8, 4),
    ("large_validation", 6, 6),
)
STATION_FRACTIONS = (0.25, 0.50, 0.75, 1.00)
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
        default=Path("three_term_scaling_layout_results_v1"),
    )
    parser.add_argument("--development-per-stratum", type=int, default=8)
    parser.add_argument("--validation-per-stratum", type=int, default=4)
    parser.add_argument("--test-per-stratum", type=int, default=4)
    parser.add_argument("--queue-repeats", type=int, default=5)
    parser.add_argument("--station-repeats", type=int, default=5)
    parser.add_argument("--bootstrap", type=int, default=5000)
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument("--force", action="store_true")
    return parser.parse_args()


def jsonable(value: Any) -> Any:
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, tuple):
        return list(value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [jsonable(item) for item in value]
    return value


def stable_seed(*parts: Any) -> int:
    digest = hashlib.sha256(":".join(map(str, parts)).encode()).digest()
    return int.from_bytes(digest[:8], "little") % (2**63 - 1)


def balanced(values: list[Any], count: int, rng: np.random.Generator) -> list[Any]:
    if not values:
        raise ValueError("balanced() requires at least one value")
    sequence: list[Any] = []
    while len(sequence) < count:
        cycle = list(values)
        rng.shuffle(cycle)
        sequence.extend(cycle)
    return sequence[:count]


def feasible_directions(origin: int) -> list[int]:
    return [
        direction
        for direction in (-1, 1)
        if any(
            sim.floor_distance(origin, destination) >= 2
            and sim.floor_direction(origin, destination) == direction
            for destination in sim.FLOOR_LEVELS
        )
    ]


def generate_layout_scenarios(
    split: str,
    per_stratum: int,
    start_id: int,
) -> list[tuple[str, sim.Scenario, sim.SimulationConfig, float, int]]:
    tasks: list[tuple[str, sim.Scenario, sim.SimulationConfig, float, int]] = []
    scenario_id = start_id
    for elevator_count in ELEVATOR_COUNTS:
        for spacing in DOOR_SPACINGS:
            for origin in ORIGIN_FLOORS:
                rng = np.random.default_rng(
                    stable_seed(SEED, split, elevator_count, spacing, origin)
                )
                directions = balanced(feasible_directions(origin), per_stratum, rng)
                loads = balanced(
                    ["low", "low", "medium", "medium", "high"],
                    per_stratum,
                    rng,
                )
                traffic = balanced(
                    ["balanced", "balanced", "up_peak", "down_peak"],
                    per_stratum,
                    rng,
                )
                compatibility = balanced(
                    list(range(2**elevator_count)), per_stratum, rng
                )
                moving = balanced(
                    list(range(1, 2**elevator_count)), per_stratum, rng
                )
                for local_index in range(per_stratum):
                    config = replace(
                        sim.SimulationConfig(),
                        elevator_count=elevator_count,
                        door_center_spacing=spacing,
                        robot_origin_floor=origin,
                    )
                    design = sim.ScenarioDesign(
                        load_level=str(loads[local_index]),
                        first_robot_direction=int(directions[local_index]),
                        traffic_regime=str(traffic[local_index]),
                        compatibility_mask=int(compatibility[local_index]),
                        moving_mask=int(moving[local_index]),
                    )
                    scene_seed = stable_seed(
                        SEED,
                        "scene",
                        split,
                        elevator_count,
                        spacing,
                        origin,
                        local_index,
                    )
                    scenario = sim.generate_scenario(
                        scenario_id, scene_seed, config, design
                    )
                    tasks.append(
                        (split, scenario, config, float(spacing), elevator_count)
                    )
                    scenario_id += 1
    return tasks


def queue_candidate_rows(
    task: tuple[str, sim.Scenario, sim.SimulationConfig, float, int]
) -> list[dict[str, Any]]:
    split, scenario, config, spacing, elevator_count = task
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
                "split": split,
                "scenario_id": scenario.scenario_id,
                "scenario_seed": scenario.seed,
                "scenario_hash": sim.scenario_hash(scenario),
                "scenario_content_hash": sim.scenario_content_hash(scenario),
                "elevator_count": elevator_count,
                "door_spacing": spacing,
                "layout_key": f"{elevator_count}cars_{spacing:.1f}m",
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
                "elevator_count_norm": (elevator_count - 2) / 2.0,
                "door_spacing_norm": (spacing - min(DOOR_SPACINGS))
                / (max(DOOR_SPACINGS) - min(DOOR_SPACINGS)),
                "candidate_door_x_norm": config.door_x[candidate.elevator_id]
                / maximum_abs_door_x,
                "formula_movement_cost": candidate.move_cost,
                "formula_occupancy_cost": candidate.social_cost,
                "formula_context_cost": candidate.future_cost,
                "realized_total_trip_time": float(outcome["total_trip_time"]),
                "realized_wait_after_join": float(outcome["wait_after_join"]),
                "realized_social_exposure": float(
                    outcome["social_exposure_until_boarding"]
                ),
                "completed": bool(outcome["completed"]),
            }
        )
    return rows


def build_queue_counterfactuals(
    path: Path,
    development_per_stratum: int,
    validation_per_stratum: int,
    test_per_stratum: int,
    workers: int,
    force: bool,
) -> pd.DataFrame:
    if path.exists() and not force:
        return pd.read_csv(path)
    strata = len(ELEVATOR_COUNTS) * len(DOOR_SPACINGS) * len(ORIGIN_FLOORS)
    specifications = (
        ("development", development_per_stratum, 1),
        ("validation", validation_per_stratum, 1 + strata * development_per_stratum),
        (
            "test",
            test_per_stratum,
            1 + strata * (development_per_stratum + validation_per_stratum),
        ),
    )
    tasks = []
    for split, count, start in specifications:
        tasks.extend(generate_layout_scenarios(split, count, start))
    rows: list[dict[str, Any]] = []
    if workers <= 1:
        for index, task in enumerate(tasks, start=1):
            rows.extend(queue_candidate_rows(task))
            if index % 100 == 0 or index == len(tasks):
                print(f"Counterfactual scenarios {index}/{len(tasks)}", flush=True)
    else:
        with ProcessPoolExecutor(max_workers=workers) as executor:
            for index, local in enumerate(
                executor.map(queue_candidate_rows, tasks, chunksize=2), start=1
            ):
                rows.extend(local)
                if index % 100 == 0 or index == len(tasks):
                    print(f"Counterfactual scenarios {index}/{len(tasks)}", flush=True)
    frame = pd.DataFrame(rows).sort_values(
        ["split", "elevator_count", "door_spacing", "origin_floor", "scenario_id", "candidate_elevator"]
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)
    return frame


def formula_weight_grid(step: float = 0.05, minimum: float = 0.10) -> list[tuple[float, float, float]]:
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
    indices: list[int] = []
    for _, group in scored.groupby("scenario_id", sort=False):
        values = group._score.to_numpy(dtype=float)
        optimum = values.min()
        tied = np.flatnonzero(np.isclose(values, optimum, atol=1e-10, rtol=1e-10))
        rng = np.random.default_rng(int(group.scenario_seed.iloc[0]) + 32452843)
        indices.append(int(group.index[tied[int(rng.integers(0, len(tied)))]]) )
    chosen = scored.loc[indices].copy().reset_index(drop=True)
    oracle = frame.groupby("scenario_id").realized_total_trip_time.min()
    chosen["oracle_trip_time"] = chosen.scenario_id.map(oracle)
    chosen["trip_time_regret"] = chosen.realized_total_trip_time - chosen.oracle_trip_time
    chosen["oracle_choice"] = chosen.trip_time_regret <= 1e-10
    chosen["method_key"] = method_key
    chosen["method"] = method
    return chosen


def formula_queue_selection(
    frame: pd.DataFrame,
    weights: tuple[float, float, float],
    method_key: str = "ours_three_term",
    method: str = "Ours: trained unified three-term formula",
) -> pd.DataFrame:
    scores = frame[TERM_FEATURES].to_numpy(dtype=float) @ np.asarray(weights)
    return select_queue_rows(frame, scores, method_key, method)


def queue_selection_summary(selected: pd.DataFrame) -> dict[str, float]:
    return {
        "mean_trip_time": float(selected.realized_total_trip_time.mean()),
        "mean_social_exposure": float(selected.realized_social_exposure.mean()),
        "mean_regret": float(selected.trip_time_regret.mean()),
        "oracle_accuracy": float(selected.oracle_choice.mean()),
    }


def train_formula_weights(
    development: pd.DataFrame,
    validation: pd.DataFrame,
) -> tuple[tuple[float, float, float], pd.DataFrame]:
    rows = []
    for weights in formula_weight_grid():
        dev = formula_queue_selection(development, weights)
        val = formula_queue_selection(validation, weights)
        rows.append(
            {
                "w_movement": weights[0],
                "w_occupancy": weights[1],
                "w_context": weights[2],
                "development_mean_trip_time": dev.realized_total_trip_time.mean(),
                "validation_mean_trip_time": val.realized_total_trip_time.mean(),
                "pooled_mean_trip_time": pd.concat([dev, val]).realized_total_trip_time.mean(),
                "validation_social_exposure": val.realized_social_exposure.mean(),
            }
        )
    table = pd.DataFrame(rows)
    # The formula has only three scalar weights and no learned internal model.
    # Fit them on the complete available training pool; the locked test remains
    # untouched. This avoids an arbitrary development shortlist threshold.
    selected = table.sort_values(
        [
            "pooled_mean_trip_time",
            "validation_mean_trip_time",
            "development_mean_trip_time",
            "validation_social_exposure",
            "w_movement",
            "w_occupancy",
        ]
    ).iloc[0]
    table["selected"] = False
    table.loc[selected.name, "selected"] = True
    weights = (
        float(selected.w_movement),
        float(selected.w_occupancy),
        float(selected.w_context),
    )
    return weights, table


RF_GRID = (
    {"max_depth": 5, "min_samples_leaf": 3},
    {"max_depth": 5, "min_samples_leaf": 8},
    {"max_depth": None, "min_samples_leaf": 3},
    {"max_depth": None, "min_samples_leaf": 8},
)


def fit_rf(
    frame: pd.DataFrame,
    features: list[str],
    params: dict[str, Any],
    seed: int,
) -> RandomForestRegressor:
    model = RandomForestRegressor(
        n_estimators=200,
        max_depth=params["max_depth"],
        min_samples_leaf=params["min_samples_leaf"],
        max_features=0.8,
        random_state=seed,
        n_jobs=-1,
    )
    model.fit(
        frame[features].to_numpy(dtype=float),
        frame.realized_total_trip_time.to_numpy(dtype=float),
    )
    return model


def train_rf(
    development: pd.DataFrame,
    validation: pd.DataFrame,
    features: list[str],
    seed: int,
) -> tuple[RandomForestRegressor, dict[str, Any], pd.DataFrame]:
    rows = []
    for index, params in enumerate(RF_GRID):
        model = fit_rf(development, features, params, seed + index)
        scores = model.predict(validation[features].to_numpy(dtype=float))
        chosen = select_queue_rows(validation, scores, "rf", "rf")
        rows.append(
            {
                "parameters": json.dumps(params, sort_keys=True),
                "validation_mean_trip_time": chosen.realized_total_trip_time.mean(),
                "validation_mean_regret": chosen.trip_time_regret.mean(),
            }
        )
    tuning = pd.DataFrame(rows).sort_values(
        ["validation_mean_trip_time", "validation_mean_regret", "parameters"]
    )
    params = json.loads(str(tuning.iloc[0].parameters))
    final = fit_rf(
        pd.concat([development, validation], ignore_index=True),
        features,
        params,
        seed + 100,
    )
    return final, params, tuning


def stratified_partition(
    pool: pd.DataFrame,
    development_per_stratum: int,
    validation_per_stratum: int,
    replicate: int,
    experiment: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    metadata = pool.drop_duplicates("scenario_id")
    development_ids: list[int] = []
    validation_ids: list[int] = []
    for key, group in metadata.groupby(
        ["elevator_count", "door_spacing", "origin_floor"], sort=True
    ):
        ids = group.scenario_id.to_numpy(dtype=int)
        rng = np.random.default_rng(stable_seed(SEED, experiment, replicate, *key))
        rng.shuffle(ids)
        required = development_per_stratum + validation_per_stratum
        if len(ids) < required:
            raise ValueError(f"Stratum {key} contains {len(ids)}, requires {required}")
        development_ids.extend(ids[:development_per_stratum].tolist())
        validation_ids.extend(ids[development_per_stratum:required].tolist())
    return (
        pool[pool.scenario_id.isin(development_ids)].copy(),
        pool[pool.scenario_id.isin(validation_ids)].copy(),
    )


def evaluate_queue_configuration(
    development: pd.DataFrame,
    validation: pd.DataFrame,
    test: pd.DataFrame,
    seed: int,
) -> tuple[dict[str, Any], pd.DataFrame, pd.DataFrame]:
    weights, weight_search = train_formula_weights(development, validation)
    ours = formula_queue_selection(test, weights)
    outputs = [ours]
    model_specs = (
        ("rf_terms", "Random Forest (three formula terms)", TERM_FEATURES),
        ("rf_observable", "Random Forest (all one-frame observables)", OBSERVABLE_FEATURES),
    )
    selected_params: dict[str, Any] = {}
    tuning_parts = []
    for model_index, (key, label, features) in enumerate(model_specs):
        model, params, tuning = train_rf(
            development, validation, features, seed + model_index * 1000
        )
        scores = model.predict(test[features].to_numpy(dtype=float))
        outputs.append(select_queue_rows(test, scores, key, label))
        selected_params[key] = params
        tuning["model_key"] = key
        tuning_parts.append(tuning)
    selected = pd.concat(outputs, ignore_index=True)
    record: dict[str, Any] = {
        "development_scenarios": development.scenario_id.nunique(),
        "validation_scenarios": validation.scenario_id.nunique(),
        "training_scenarios": pd.concat([development, validation]).scenario_id.nunique(),
        "w_movement": weights[0],
        "w_occupancy": weights[1],
        "w_context": weights[2],
        "rf_terms_parameters": json.dumps(selected_params["rf_terms"], sort_keys=True),
        "rf_observable_parameters": json.dumps(selected_params["rf_observable"], sort_keys=True),
    }
    for method_key, group in selected.groupby("method_key"):
        record[f"{method_key}_mean_trip_time"] = float(
            group.realized_total_trip_time.mean()
        )
        record[f"{method_key}_mean_social_exposure"] = float(
            group.realized_social_exposure.mean()
        )
    return record, weight_search, pd.concat(tuning_parts, ignore_index=True)


def queue_scaling_experiments(
    queue: pd.DataFrame,
    repeats: int,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any], pd.DataFrame, pd.DataFrame]:
    training_pool = queue[queue.split.isin(["development", "validation"])].copy()
    test = queue[queue.split == "test"].copy()
    volume_rows = []
    allocation_rows = []
    formal_payload: dict[str, Any] = {}
    formal_search = pd.DataFrame()
    formal_tuning = pd.DataFrame()

    for budget_index, (label, dev_count, val_count) in enumerate(QUEUE_VOLUME_BUDGETS):
        local_repeats = 1 if label == "full" else repeats
        for replicate in range(local_repeats):
            development, validation = stratified_partition(
                training_pool, dev_count, val_count, replicate, f"volume-{label}"
            )
            record, search, tuning = evaluate_queue_configuration(
                development,
                validation,
                test,
                SEED + budget_index * 10000 + replicate * 100,
            )
            record.update(
                {
                    "budget": label,
                    "development_per_stratum": dev_count,
                    "validation_per_stratum": val_count,
                    "replicate": replicate,
                }
            )
            volume_rows.append(record)
            print(
                f"Queue volume {label} replicate {replicate + 1}/{local_repeats}",
                flush=True,
            )
            if label == "full" and replicate == 0:
                formal_payload = record.copy()
                formal_search = search.copy()
                formal_tuning = tuning.copy()

    for allocation_index, (label, dev_count, val_count) in enumerate(
        QUEUE_VALIDATION_ALLOCATIONS
    ):
        for replicate in range(repeats):
            development, validation = stratified_partition(
                training_pool,
                dev_count,
                val_count,
                replicate,
                f"allocation-{label}",
            )
            record, _, _ = evaluate_queue_configuration(
                development,
                validation,
                test,
                SEED + 500000 + allocation_index * 10000 + replicate * 100,
            )
            record.update(
                {
                    "allocation": label,
                    "development_per_stratum": dev_count,
                    "validation_per_stratum": val_count,
                    "validation_fraction": val_count / (dev_count + val_count),
                    "replicate": replicate,
                }
            )
            allocation_rows.append(record)
            print(
                f"Queue allocation {label} replicate {replicate + 1}/{repeats}",
                flush=True,
            )
    return (
        pd.DataFrame(volume_rows),
        pd.DataFrame(allocation_rows),
        formal_payload,
        formal_search,
        formal_tuning,
    )


def queue_final_outputs(
    queue: pd.DataFrame,
    formal: dict[str, Any],
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    pool = queue[queue.split.isin(["development", "validation"])].copy()
    test = queue[queue.split == "test"].copy()
    development, validation = stratified_partition(pool, 8, 4, 0, "volume-full")
    weights = (
        float(formal["w_movement"]),
        float(formal["w_occupancy"]),
        float(formal["w_context"]),
    )
    outputs = [formula_queue_selection(test, weights)]
    # Complete non-empty subset ablation. Retained terms preserve their
    # trained relative weights and are renormalized to sum to one.
    ablations = (
        ((0, 1), "ablation_12", "Ablation: terms 1 + 2"),
        ((0, 2), "ablation_13", "Ablation: terms 1 + 3"),
        ((1, 2), "ablation_23", "Ablation: terms 2 + 3"),
        ((0,), "term_1_only", "Ablation: term 1 only"),
        ((1,), "term_2_only", "Ablation: term 2 only"),
        ((2,), "term_3_only", "Ablation: term 3 only"),
    )
    for retained, key, label in ablations:
        local = np.zeros(3, dtype=float)
        local[list(retained)] = np.asarray(weights, dtype=float)[list(retained)]
        local /= local.sum()
        outputs.append(formula_queue_selection(test, tuple(local), key, label))
    formal_seed = SEED + 3 * 10000
    for model_index, (key, label, features) in enumerate((
        ("rf_terms", "Random Forest (three formula terms)", TERM_FEATURES),
        ("rf_observable", "Random Forest (all one-frame observables)", OBSERVABLE_FEATURES),
    )):
        params = json.loads(str(formal[f"{key}_parameters"]))
        model = fit_rf(
            pd.concat([development, validation], ignore_index=True),
            features,
            params,
            formal_seed + model_index * 1000 + 100,
        )
        outputs.append(
            select_queue_rows(
                test,
                model.predict(test[features].to_numpy(dtype=float)),
                key,
                label,
            )
        )
    outputs.append(
        select_queue_rows(
            test,
            test.realized_total_trip_time.to_numpy(dtype=float),
            "oracle",
            "Full-information one-step oracle",
        )
    )
    random_parts = []
    for replicate in range(50):
        rows = []
        for _, group in test.groupby("scenario_id", sort=False):
            rng = np.random.default_rng(
                int(group.scenario_seed.iloc[0]) + 99173 + replicate * 1000003
            )
            rows.append(group.iloc[int(rng.integers(0, len(group)))])
        random_parts.append(pd.DataFrame(rows))
    random_all = pd.concat(random_parts, ignore_index=True)
    random_mean = random_all.groupby("scenario_id", as_index=False).agg(
        scenario_seed=("scenario_seed", "first"),
        elevator_count=("elevator_count", "first"),
        door_spacing=("door_spacing", "first"),
        layout_key=("layout_key", "first"),
        origin_floor=("origin_floor", "first"),
        realized_total_trip_time=("realized_total_trip_time", "mean"),
        realized_wait_after_join=("realized_wait_after_join", "mean"),
        realized_social_exposure=("realized_social_exposure", "mean"),
        completed=("completed", "mean"),
    )
    oracle = test.groupby("scenario_id").realized_total_trip_time.min()
    random_mean["oracle_trip_time"] = random_mean.scenario_id.map(oracle)
    random_mean["trip_time_regret"] = random_mean.realized_total_trip_time - random_mean.oracle_trip_time
    random_mean["oracle_choice"] = np.nan
    random_mean["method_key"] = "random_50"
    random_mean["method"] = "Random choice (50-seed mean)"
    outputs.append(random_mean)
    selected = pd.concat(outputs, ignore_index=True, sort=False)
    summary = (
        selected.groupby(["method_key", "method"], as_index=False)
        .agg(
            mean_total_trip_time=("realized_total_trip_time", "mean"),
            median_total_trip_time=("realized_total_trip_time", "median"),
            p95_total_trip_time=("realized_total_trip_time", lambda values: values.quantile(0.95)),
            mean_social_exposure=("realized_social_exposure", "mean"),
            mean_oracle_regret=("trip_time_regret", "mean"),
            oracle_choice_accuracy=("oracle_choice", "mean"),
            test_scenarios=("scenario_id", "nunique"),
        )
        .sort_values("mean_total_trip_time")
    )
    layout_methods = {
        "ours_three_term",
        "rf_terms",
        "rf_observable",
        "oracle",
        "random_50",
    }
    layout = (
        selected[selected.method_key.isin(layout_methods)].groupby(
            ["method_key", "method", "elevator_count", "door_spacing"],
            as_index=False,
        )
        .agg(
            mean_total_trip_time=("realized_total_trip_time", "mean"),
            mean_social_exposure=("realized_social_exposure", "mean"),
            scenarios=("scenario_id", "nunique"),
        )
    )
    return selected, summary, layout


def paired_queue_bootstrap(
    selected: pd.DataFrame, replicates: int
) -> pd.DataFrame:
    pivot = selected.pivot_table(
        index="scenario_id",
        columns="method_key",
        values="realized_total_trip_time",
        aggfunc="mean",
    )
    reference = pivot.ours_three_term
    labels = selected.groupby("method_key").method.first().to_dict()
    rng = np.random.default_rng(SEED + 12345)
    rows = []
    for key in pivot.columns:
        if key == "ours_three_term":
            continue
        local = pivot[["ours_three_term", key]].dropna()
        delta = local[key].to_numpy(dtype=float) - local.ours_three_term.to_numpy(dtype=float)
        indices = rng.integers(0, len(delta), size=(replicates, len(delta)))
        estimates = delta[indices].mean(axis=1)
        rows.append(
            {
                "method_key": key,
                "method": labels.get(key, key),
                "delta_seconds_vs_ours": float(delta.mean()),
                "ci_low": float(np.quantile(estimates, 0.025)),
                "ci_high": float(np.quantile(estimates, 0.975)),
            }
        )
    return pd.DataFrame(rows).sort_values("delta_seconds_vs_ours")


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
    frame["geometry_group"] = pd.factorize(frame.scenario_id.map(signatures), sort=True)[0]
    total = frame.groupby("scenario_id").popularity_score.transform("sum")
    frame["survey_share"] = np.where(total > EPS, frame.popularity_score / total, 0.0)
    maximum_path = frame.groupby("scenario_id").path_length_from_door.transform("max")
    frame["movement_cost"] = np.where(
        maximum_path > EPS, frame.path_length_from_door / maximum_path, 0.0
    )
    occupied = frame._occupied.map(bool).to_numpy()
    distance_m = frame.min_dist_to_occupied.to_numpy(dtype=float) * 0.8
    frame["occupancy_cost"] = np.where(occupied, 1.2 / (distance_m + 1.2), 0.0)
    frame["context_cost"] = [
        station_context_cost(int(position), int(rows), int(cols))
        for position, rows, cols in zip(frame.option_pos, frame.rows, frame.cols)
    ]
    return frame.drop(columns="_occupied")


def expected_dcg_with_ties(relevance: np.ndarray, costs: np.ndarray, cutoff: int) -> float:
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
            * discounts[start:min(stop, cutoff)].sum()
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
        ideal = np.sort(relevance)[::-1][:cutoff]
        ideal_dcg = float(np.sum(ideal * discounts))
        ndcg = expected_dcg_with_ties(relevance, local_costs, cutoff) / ideal_dcg
        selected = np.isclose(local_costs, local_costs.min(), atol=1e-10, rtol=1e-10)
        true_best = np.isclose(relevance, relevance.max(), atol=1e-10, rtol=1e-10)
        selected_share = float(relevance[selected].mean())
        pair_correct = 0.0
        pair_total = 0.0
        for first in range(len(group)):
            for second in range(first + 1, len(group)):
                relevance_gap = relevance[first] - relevance[second]
                if abs(relevance_gap) <= EPS:
                    continue
                utility_gap = -local_costs[first] + local_costs[second]
                weight = abs(relevance_gap)
                pair_total += weight
                if abs(utility_gap) <= EPS:
                    pair_correct += 0.5 * weight
                elif np.sign(utility_gap) == np.sign(relevance_gap):
                    pair_correct += weight
        rows.append(
            {
                "scenario_id": scenario_id,
                "geometry_group": int(group.geometry_group.iloc[0]),
                "grid_size": str(group.grid_size.iloc[0]),
                "ndcg_at_3": ndcg,
                "choice_regret": float(relevance.max() - selected_share),
                "top1_accuracy": float(np.sum(selected & true_best) / np.sum(selected)),
                "weighted_pairwise_accuracy": pair_correct / pair_total if pair_total else 1.0,
                "method_key": method_key,
                "method": method,
            }
        )
    return pd.DataFrame(rows)


def train_station_formula(frame: pd.DataFrame) -> tuple[float, float, float]:
    rows = []
    values = frame[["movement_cost", "occupancy_cost", "context_cost"]].to_numpy(dtype=float)
    for weights in formula_weight_grid():
        metrics = station_metrics_from_costs(frame, values @ np.asarray(weights), "candidate", "candidate")
        rows.append(
            (
                -float(metrics.ndcg_at_3.mean()),
                float(metrics.choice_regret.mean()),
                -float(metrics.weighted_pairwise_accuracy.mean()),
                sum((value - 1 / 3) ** 2 for value in weights),
                weights,
            )
        )
    return min(rows)[-1]


def station_formula_metrics(
    frame: pd.DataFrame, weights: tuple[float, float, float]
) -> pd.DataFrame:
    costs = frame[["movement_cost", "occupancy_cost", "context_cost"]].to_numpy(dtype=float) @ np.asarray(weights)
    return station_metrics_from_costs(
        frame, costs, "ours_three_term", "Ours: trained unified three-term formula"
    )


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
            ("model", LogisticRegression(C=0.1, max_iter=3000, random_state=SEED)),
        ]
    )
    model.fit(np.asarray(x_rows), np.asarray(y_rows))
    return model


def station_ltr_metrics(frame: pd.DataFrame, model: Pipeline) -> pd.DataFrame:
    utility = model.decision_function(frame[STATION_FEATURES].to_numpy(dtype=float))
    return station_metrics_from_costs(
        frame,
        -np.asarray(utility),
        "learning_ltr",
        "Pairwise learning-to-rank",
    )


def stratified_station_subset(
    groups: pd.DataFrame,
    fraction: float,
    replicate: int,
    heldout_group: int,
) -> list[int]:
    selected: list[int] = []
    for grid_size, local in groups.groupby("grid_size", sort=True):
        ids = local.geometry_group.to_numpy(dtype=int)
        rng = np.random.default_rng(
            stable_seed(SEED, "station", fraction, replicate, heldout_group, grid_size)
        )
        rng.shuffle(ids)
        count = max(1, int(round(len(ids) * fraction)))
        selected.extend(ids[:count].tolist())
    return selected


def station_scaling_experiment(
    station: pd.DataFrame,
    repeats: int,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    group_meta = station.groupby("geometry_group", as_index=False).grid_size.first()
    rows = []
    for heldout_group in sorted(group_meta.geometry_group.astype(int)):
        training_groups = group_meta[group_meta.geometry_group != heldout_group]
        evaluation = station[station.geometry_group == heldout_group]
        for fraction in STATION_FRACTIONS:
            local_repeats = 1 if fraction >= 1.0 - EPS else repeats
            for replicate in range(local_repeats):
                selected_groups = stratified_station_subset(
                    training_groups, fraction, replicate, heldout_group
                )
                training = station[station.geometry_group.isin(selected_groups)]
                weights = train_station_formula(training)
                formula_metrics = station_formula_metrics(evaluation, weights)
                ltr_metrics = station_ltr_metrics(evaluation, fit_station_ltr(training))
                for metrics in (formula_metrics, ltr_metrics):
                    for record in metrics.to_dict("records"):
                        record.update(
                            {
                                "training_fraction": fraction,
                                "training_groups": len(selected_groups),
                                "replicate": replicate,
                                "heldout_group": heldout_group,
                                "w_movement": weights[0] if record["method_key"] == "ours_three_term" else np.nan,
                                "w_occupancy": weights[1] if record["method_key"] == "ours_three_term" else np.nan,
                                "w_context": weights[2] if record["method_key"] == "ours_three_term" else np.nan,
                            }
                        )
                        rows.append(record)
        print(f"Station held-out geometry {heldout_group + 1}/{len(group_meta)}", flush=True)
    detail = pd.DataFrame(rows)
    group_means = (
        detail.groupby(
            ["training_fraction", "method_key", "method", "geometry_group"],
            as_index=False,
        )
        .agg(
            ndcg_at_3=("ndcg_at_3", "mean"),
            choice_regret=("choice_regret", "mean"),
            top1_accuracy=("top1_accuracy", "mean"),
            weighted_pairwise_accuracy=("weighted_pairwise_accuracy", "mean"),
        )
    )
    summary = (
        group_means.groupby(["training_fraction", "method_key", "method"], as_index=False)
        .agg(
            ndcg_at_3=("ndcg_at_3", "mean"),
            ndcg_std=("ndcg_at_3", "std"),
            choice_regret=("choice_regret", "mean"),
            top1_accuracy=("top1_accuracy", "mean"),
            weighted_pairwise_accuracy=("weighted_pairwise_accuracy", "mean"),
            test_groups=("geometry_group", "nunique"),
        )
    )
    cross_rows = []
    for heldout_grid in sorted(station.grid_size.unique()):
        training = station[station.grid_size != heldout_grid]
        evaluation = station[station.grid_size == heldout_grid]
        weights = train_station_formula(training)
        for metrics in (
            station_formula_metrics(evaluation, weights),
            station_ltr_metrics(evaluation, fit_station_ltr(training)),
        ):
            for record in metrics.to_dict("records"):
                record.update(
                    {
                        "heldout_grid": heldout_grid,
                        "training_groups": training.geometry_group.nunique(),
                        "w_movement": weights[0] if record["method_key"] == "ours_three_term" else np.nan,
                        "w_occupancy": weights[1] if record["method_key"] == "ours_three_term" else np.nan,
                        "w_context": weights[2] if record["method_key"] == "ours_three_term" else np.nan,
                    }
                )
                cross_rows.append(record)
    cross_detail = pd.DataFrame(cross_rows)
    cross_summary = (
        cross_detail.groupby(["heldout_grid", "method_key", "method"], as_index=False)
        .agg(
            ndcg_at_3=("ndcg_at_3", "mean"),
            choice_regret=("choice_regret", "mean"),
            top1_accuracy=("top1_accuracy", "mean"),
            weighted_pairwise_accuracy=("weighted_pairwise_accuracy", "mean"),
            test_scenarios=("scenario_id", "nunique"),
            test_groups=("geometry_group", "nunique"),
            training_groups=("training_groups", "first"),
            w_movement=("w_movement", "first"),
            w_occupancy=("w_occupancy", "first"),
            w_context=("w_context", "first"),
        )
    )
    return detail, summary, cross_summary


def summarize_replicates(frame: pd.DataFrame, group_column: str) -> pd.DataFrame:
    method_columns = [
        "ours_three_term_mean_trip_time",
        "rf_terms_mean_trip_time",
        "rf_observable_mean_trip_time",
    ]
    rows = []
    for group_value, local in frame.groupby(group_column, sort=False):
        for metric in method_columns:
            rows.append(
                {
                    group_column: group_value,
                    "method_key": metric.replace("_mean_trip_time", ""),
                    "mean_total_trip_time": local[metric].mean(),
                    "std_across_training_samples": local[metric].std(ddof=1) if len(local) > 1 else 0.0,
                    "minimum": local[metric].min(),
                    "maximum": local[metric].max(),
                    "training_replicates": len(local),
                    "training_scenarios": local.training_scenarios.mean(),
                    "development_scenarios": local.development_scenarios.mean(),
                    "validation_scenarios": local.validation_scenarios.mean(),
                }
            )
    return pd.DataFrame(rows)


def station_paired_bootstrap(
    detail: pd.DataFrame, replicates: int
) -> pd.DataFrame:
    """Paired cluster bootstrap over the 38 independent geometry groups."""
    full = detail[np.isclose(detail.training_fraction, 1.0)].copy()
    specifications = (
        ("ndcg_at_3", "NDCG@3", 1.0),
        ("top1_accuracy", "Top-1 accuracy", 1.0),
        ("weighted_pairwise_accuracy", "Weighted pairwise accuracy", 1.0),
        ("choice_regret", "Choice regret reduction", -1.0),
    )
    rng = np.random.default_rng(SEED + 773)
    rows = []
    for column, label, sign in specifications:
        pivot = (
            full.groupby(["geometry_group", "method_key"])[column]
            .mean()
            .unstack()
            .dropna()
        )
        delta = sign * (
            pivot.ours_three_term.to_numpy(dtype=float)
            - pivot.learning_ltr.to_numpy(dtype=float)
        )
        indices = rng.integers(0, len(delta), size=(replicates, len(delta)))
        estimates = delta[indices].mean(axis=1)
        rows.append(
            {
                "metric": label,
                "favorable_delta_ours_vs_ltr": float(delta.mean()),
                "ci_low": float(np.quantile(estimates, 0.025)),
                "ci_high": float(np.quantile(estimates, 0.975)),
                "geometry_groups": len(delta),
            }
        )
    return pd.DataFrame(rows)


def save_figures(
    output_dir: Path,
    queue_volume_summary: pd.DataFrame,
    queue_allocation_summary: pd.DataFrame,
    queue_layout: pd.DataFrame,
    queue_summary: pd.DataFrame,
    station_scaling: pd.DataFrame,
    station_cross_grid: pd.DataFrame,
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
    labels = {
        "ours_three_term": "Ours three-term",
        "rf_terms": "RF: three terms",
        "rf_observable": "RF: observables",
        "learning_ltr": "Pairwise LTR",
    }
    colors = {
        "ours_three_term": "#0072B2",
        "rf_terms": "#009E73",
        "rf_observable": "#D55E00",
        "learning_ltr": "#CC79A7",
    }

    fig, ax = plt.subplots(figsize=(8.6, 5.2))
    budget_order = [item[0] for item in QUEUE_VOLUME_BUDGETS]
    for key, group in queue_volume_summary.groupby("method_key"):
        group = group.set_index("budget").loc[budget_order].reset_index()
        ax.errorbar(
            group.training_scenarios,
            group.mean_total_trip_time,
            yerr=group.std_across_training_samples,
            marker="o",
            linewidth=2,
            label=labels[key],
            color=colors[key],
        )
    ax.set_xlabel("Development + validation scenarios")
    ax.set_ylabel("Held-out mean trip time (s)")
    ax.set_title("Queue performance versus training-data budget")
    ax.grid(alpha=0.25)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(figures / "figure_1_queue_data_scaling.png", dpi=300)
    fig.savefig(figures / "figure_1_queue_data_scaling.pdf")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8.6, 5.2))
    allocation_order = [item[0] for item in QUEUE_VALIDATION_ALLOCATIONS]
    for key, group in queue_allocation_summary.groupby("method_key"):
        group = group.set_index("allocation").loc[allocation_order].reset_index()
        x = 100 * group.validation_scenarios / (
            group.development_scenarios + group.validation_scenarios
        )
        ax.errorbar(
            x,
            group.mean_total_trip_time,
            yerr=group.std_across_training_samples,
            marker="o",
            linewidth=2,
            label=labels[key],
            color=colors[key],
        )
    ax.set_xlabel("Validation share of the fixed training pool (%)")
    ax.set_ylabel("Held-out mean trip time (s)")
    ax.set_title("Queue sensitivity to development/validation allocation")
    ax.grid(alpha=0.25)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(figures / "figure_2_queue_validation_allocation.png", dpi=300)
    fig.savefig(figures / "figure_2_queue_validation_allocation.pdf")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(10.0, 5.4))
    local = queue_layout[queue_layout.method_key.isin(["ours_three_term", "rf_observable"])]
    positions = np.arange(len(ELEVATOR_COUNTS) * len(DOOR_SPACINGS))
    tick_labels = [f"{count} cars\n{spacing:.1f} m" for count in ELEVATOR_COUNTS for spacing in DOOR_SPACINGS]
    for offset, key in ((-0.18, "ours_three_term"), (0.18, "rf_observable")):
        group = local[local.method_key == key].sort_values(["elevator_count", "door_spacing"])
        ax.bar(positions + offset, group.mean_total_trip_time, width=0.36, label=labels[key], color=colors[key])
    ax.set_xticks(positions, tick_labels)
    ax.set_ylabel("Mean trip time (s)")
    ax.set_title("Queue performance across elevator count and door spacing")
    ax.grid(axis="y", alpha=0.25)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(figures / "figure_3_queue_layouts.png", dpi=300)
    fig.savefig(figures / "figure_3_queue_layouts.pdf")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9.2, max(5.2, 0.42 * len(queue_summary) + 1.7)))
    ordered = queue_summary.sort_values("mean_total_trip_time")
    bar_colors = [
        {
            "ours_three_term": "#0072B2",
            "rf_terms": "#009E73",
            "rf_observable": "#D55E00",
            "oracle": "#555555",
            "random_50": "#999999",
        }.get(key, "#8EC7E8")
        for key in ordered.method_key
    ]
    bars = ax.barh(ordered.method, ordered.mean_total_trip_time, color=bar_colors)
    ax.bar_label(bars, fmt="%.1f", padding=3, fontsize=9)
    ax.invert_yaxis()
    ax.set_xlabel("Mean trip time (s)")
    ax.set_title("Final locked queue test")
    ax.set_xlim(0, ordered.mean_total_trip_time.max() * 1.10)
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    fig.savefig(figures / "figure_4_queue_final_test.png", dpi=300)
    fig.savefig(figures / "figure_4_queue_final_test.pdf")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8.6, 5.2))
    for key, group in station_scaling.groupby("method_key"):
        ax.plot(
            100 * group.training_fraction,
            group.ndcg_at_3,
            marker="o",
            linewidth=2,
            label=labels[key],
            color=colors[key],
        )
    ax.set_xlabel("Fraction of available outer-training geometry groups (%)")
    ax.set_ylabel("Out-of-group NDCG@3")
    ax.set_title("Station data scaling over all questionnaire groups")
    ax.grid(alpha=0.25)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(figures / "figure_5_station_data_scaling.png", dpi=300)
    fig.savefig(figures / "figure_5_station_data_scaling.pdf")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(9.0, 5.2))
    grids = sorted(station_cross_grid.heldout_grid.unique())
    x = np.arange(len(grids))
    for offset, key in ((-0.18, "ours_three_term"), (0.18, "learning_ltr")):
        group = station_cross_grid[station_cross_grid.method_key == key].set_index("heldout_grid").loc[grids]
        ax.bar(x + offset, group.ndcg_at_3, width=0.36, label=labels[key], color=colors[key])
    ax.set_xticks(x, grids)
    ax.set_ylim(0.0, 1.0)
    ax.set_xlabel("Completely unseen cabin grid size")
    ax.set_ylabel("NDCG@3")
    ax.set_title("Leave-one-grid-size-out station generalization")
    ax.grid(axis="y", alpha=0.25)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(figures / "figure_6_station_cross_grid.png", dpi=300)
    fig.savefig(figures / "figure_6_station_cross_grid.pdf")
    plt.close(fig)


def markdown_table(frame: pd.DataFrame, columns: list[str]) -> str:
    return frame[columns].to_markdown(index=False, floatfmt=".4f")


def count_table(mapping: dict[str, Any], label: str) -> str:
    frame = pd.DataFrame(
        [{label: str(key), "场景数": int(value)} for key, value in mapping.items()]
    )
    return frame.to_markdown(index=False)


def write_report(
    output_dir: Path,
    queue: pd.DataFrame,
    formal: dict[str, Any],
    queue_summary: pd.DataFrame,
    queue_pairs: pd.DataFrame,
    queue_layout: pd.DataFrame,
    queue_volume_summary: pd.DataFrame,
    queue_allocation_summary: pd.DataFrame,
    station_scaling: pd.DataFrame,
    station_cross_grid: pd.DataFrame,
    station_pairs: pd.DataFrame,
    audit: dict[str, Any],
) -> None:
    queue_pair_index = queue_pairs.set_index("method_key")
    station_pair_index = station_pairs.set_index("metric")
    report = rf"""# 统一三项模型：数据量、验证比例与布局泛化实验

## 1. 固定模型

本实验使用已确认的三项成本：

$$
J_s(c)=w_1^s\phi_1^s(c)+w_2^s\phi_2^s(c)+w_3^s\phi_3^s(c),
\qquad \sum_{{k=1}}^3w_k^s=1,\quad w_k^s\geq0.10.
$$

排队三项为：

$$
\phi_1^Q(c)=\frac{{d(p_{{\mathrm{{obs}}}},p_{{\mathrm{{door}}}}(c))}}{{\max_j d(p_{{\mathrm{{obs}}}},p_{{\mathrm{{door}}}}(j))}},
\qquad
\phi_2^Q(c)=\frac{{N_Q(c)}}{{N_Q(c)+C}},
$$

$$
\phi_3^Q(c)=\frac{{\delta_Q(c)+I_Q(c)}}{{2}},
\qquad
\delta_Q(c)=\frac{{\left|r(f_c)-r(f_w)\right|}}{{\max\left(r(f_w)-r(f_{{\min}}),\,r(f_{{\max}})-r(f_w)\right)}}.
$$

其中容量 $C=9$；$I_Q(c)=0$ 表示轿厢位于正确接近侧，且其显示方向为空闲或与机器人目标方向一致，否则为1。排队项只使用厅外一帧可观察信息。

站位三项为：

$$
\phi_1^P(c)=\frac{{d_{{\mathrm{{path}}}}(e,c)}}{{\max_j d_{{\mathrm{{path}}}}(e,j)}},
\qquad
\phi_2^P(c)=\frac{{d_0}}{{d_{{\mathrm{{near}}}}(c)+d_0}},
$$

$$
\phi_3^P(c)=\frac{{\delta_P(c)+I_P(c)}}{{2}}.
$$

其中 $d_0=1.2\,\mathrm{{m}}$；$\delta_P$ 是到最近角落距离相对该宫格最大值的归一化结果，$I_P=1$ 表示候选格位于假设的人流中心通道，否则为0。

## 2. 防止结果导向调整

- 电梯数量预先固定为2、3、4部，门中心距预先固定为2.0、2.5、3.0米，共9种布局。
- 排队开发、验证和测试场景分别独立生成，最终测试集不参与权重、Random Forest参数或场景分布选择。
- 数据量和验证比例的所有预设档位均完整报告，不根据哪一档更有利于Ours进行删选。
- 站位使用所有38个几何组进行逐组外部验证；每个问卷场景都在其所属组被留出时接受测试。

## 3. 排队数据设计

| 集合 | 场景数 | 唯一内容数 |
|---|---:|---:|
| 开发 | {audit['queue_development_scenarios']} | {audit['queue_development_unique']} |
| 验证 | {audit['queue_validation_scenarios']} | {audit['queue_validation_unique']} |
| 测试 | {audit['queue_test_scenarios']} | {audit['queue_test_unique']} |

每个布局 × 候梯楼层组合在测试集中包含{audit['test_per_stratum']}个独立场景。建筑楼层为1–12层，不含0层或地下层；双向候梯楼层覆盖2–11层，避开只能单向出行的端点层。每个场景对全部候选门运行相同物理状态下的反事实仿真。

测试负载分布：

{count_table(audit['test_load_counts'], '负载')}

测试客流分布：

{count_table(audit['test_traffic_counts'], '客流')}

测试集上下行方向、兼容电梯数量和运动电梯数量均有覆盖；逐项统计见`validation_checks.json`。方向模式在2、3、4部电梯布局中分别覆盖{audit['test_direction_pattern_coverage'].get('2', 0)}、{audit['test_direction_pattern_coverage'].get('3', 0)}、{audit['test_direction_pattern_coverage'].get('4', 0)}种。

## 4. 全数据训练得到的排队权重

在$w_k\geq0.10$、步长0.05的120组合法权重中，直接最小化开发集与验证集合并后的平均到达目标楼层耗时；验证集耗时、社交暴露和固定权重顺序只用于完全并列时的确定性破同分。锁定测试集不参与搜索。

$$
\boxed{{\boldsymbol{{w}}_Q=({formal['w_movement']:.3f},\;{formal['w_occupancy']:.3f},\;{formal['w_context']:.3f})}}.
$$

## 5. 排队最终锁定测试

{markdown_table(queue_summary, ['method', 'mean_total_trip_time', 'p95_total_trip_time', 'mean_social_exposure', 'mean_oracle_regret', 'oracle_choice_accuracy'])}

配对差值为“对比方法减Ours”，正数表示Ours更快：

{markdown_table(queue_pairs, ['method', 'delta_seconds_vs_ours', 'ci_low', 'ci_high'])}

![最终测试](figures/figure_4_queue_final_test.png)

## 6. 排队训练数据量曲线

{markdown_table(queue_volume_summary, ['budget', 'method_key', 'training_scenarios', 'development_scenarios', 'validation_scenarios', 'mean_total_trip_time', 'std_across_training_samples'])}

![数据量曲线](figures/figure_1_queue_data_scaling.png)

## 7. 排队验证集比例敏感性

固定每个布局—楼层分层12个训练场景，比较16.7%、33.3%和50.0%验证比例：

{markdown_table(queue_allocation_summary, ['allocation', 'method_key', 'development_scenarios', 'validation_scenarios', 'mean_total_trip_time', 'std_across_training_samples'])}

![验证比例](figures/figure_2_queue_validation_allocation.png)

验证比例实验只能判断稳定性；不能选择其中最有利的一档作为新的正式结果。

## 8. 不同电梯数量和间距

{markdown_table(queue_layout, ['method', 'elevator_count', 'door_spacing', 'mean_total_trip_time', 'mean_social_exposure', 'scenarios'])}

![布局分层](figures/figure_3_queue_layouts.png)

## 9. 站位全数据分组交叉验证

对每个几何组，使用其余37组训练，并只在当前留出组评价；数据量曲线中的较小比例从外层训练组按宫格尺寸分层抽取。

全部问卷数据拟合得到的最终部署权重为

$$
\boxed{{\boldsymbol{{w}}_P=({formal['station_w_movement']:.3f},\;{formal['station_w_occupancy']:.3f},\;{formal['station_w_context']:.3f})}}.
$$

该权重只供最终部署；下表各外部验证折均在排除留出组后重新训练，未把测试组标签泄漏给权重搜索。

{markdown_table(station_scaling, ['training_fraction', 'method', 'ndcg_at_3', 'ndcg_std', 'choice_regret', 'top1_accuracy', 'weighted_pairwise_accuracy', 'test_groups'])}

全量训练时，正差值均表示Ours更好；置信区间按38个几何组做配对簇bootstrap：

{markdown_table(station_pairs, ['metric', 'favorable_delta_ours_vs_ltr', 'ci_low', 'ci_high', 'geometry_groups'])}

![站位数据量](figures/figure_5_station_data_scaling.png)

## 10. 完全未见宫格尺寸泛化

{markdown_table(station_cross_grid, ['heldout_grid', 'method', 'ndcg_at_3', 'choice_regret', 'top1_accuracy', 'test_scenarios', 'training_groups', 'w_movement', 'w_occupancy', 'w_context'])}

![跨宫格尺寸](figures/figure_6_station_cross_grid.png)

## 11. 结论边界

- 排队Ours比50随机种子均值快{queue_pair_index.loc['random_50', 'delta_seconds_vs_ours']:.2f}秒，95%置信区间为[{queue_pair_index.loc['random_50', 'ci_low']:.2f}, {queue_pair_index.loc['random_50', 'ci_high']:.2f}]秒，因此已排除“比随机还差”的旧结论。
- 但是三项输入RF仍比Ours快{-queue_pair_index.loc['rf_terms', 'delta_seconds_vs_ours']:.2f}秒，全一帧可观察特征RF快{-queue_pair_index.loc['rf_observable', 'delta_seconds_vs_ours']:.2f}秒；两者置信区间均不跨0。数据量曲线也没有显示Ours在小数据档反超。
- 删除排队第二项后的“一项+三项”比完整式快{-queue_pair_index.loc['ablation_13', 'delta_seconds_vs_ours']:.2f}秒，其比较置信区间不跨0；仅第三项与完整式的差异置信区间跨0。因此，本实验不能证明排队三项全部必要，反而提示当前队列压力项及其线性加权方式需要修改。
- 站位全量分组验证中，Ours的NDCG@3比排序学习高{station_pair_index.loc['NDCG@3', 'favorable_delta_ours_vs_ltr']:.4f}，但95%置信区间为[{station_pair_index.loc['NDCG@3', 'ci_low']:.4f}, {station_pair_index.loc['NDCG@3', 'ci_high']:.4f}]，跨0；应表述为“性能相当且更可解释”，不能表述为显著优于学习模型。
- Random Forest只使用机器人在厅外能够获得的一帧信息；全可观察模型额外知道电梯数量与门距，因为这些是部署时可直接测量的静态布局参数。全信息Oracle读取未来真实反事实结果，只作为不可部署下界。
- 因此，当前可支持的创新点是两个场景共享的可解释成本结构及跨宫格迁移，而不是排队耗时达到最优。若论文要求三项均有正贡献，当前旧三项排队模型尚不满足该证据要求。
"""
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    queue_path = args.output_dir / "queue_layout_counterfactuals.csv"
    queue = build_queue_counterfactuals(
        queue_path,
        args.development_per_stratum,
        args.validation_per_stratum,
        args.test_per_stratum,
        args.workers,
        args.force,
    )
    required_per_stratum = args.development_per_stratum + args.validation_per_stratum
    if required_per_stratum < 12:
        raise ValueError("Formal scaling protocol requires at least 12 training scenes per stratum")
    queue_volume, queue_allocation, formal, formula_search, rf_tuning = queue_scaling_experiments(
        queue, args.queue_repeats
    )
    queue_volume_summary = summarize_replicates(queue_volume, "budget")
    queue_allocation_summary = summarize_replicates(queue_allocation, "allocation")
    queue_selected, queue_summary, queue_layout = queue_final_outputs(queue, formal)
    queue_pairs = paired_queue_bootstrap(queue_selected, args.bootstrap)

    station = load_station(args.station_raw)
    station_deployment_weights = train_station_formula(station)
    formal.update(
        {
            "station_w_movement": station_deployment_weights[0],
            "station_w_occupancy": station_deployment_weights[1],
            "station_w_context": station_deployment_weights[2],
        }
    )
    station_detail, station_scaling, station_cross_grid = station_scaling_experiment(
        station, args.station_repeats
    )
    station_pairs = station_paired_bootstrap(station_detail, args.bootstrap)

    split_meta = queue.drop_duplicates(["split", "scenario_id"])
    hashes = {
        split: set(split_meta.loc[split_meta.split == split, "scenario_content_hash"])
        for split in ("development", "validation", "test")
    }
    audit = {
        "seed": SEED,
        "elevator_counts": list(ELEVATOR_COUNTS),
        "door_spacings": list(DOOR_SPACINGS),
        "origin_floors": list(ORIGIN_FLOORS),
        "building_floor_levels": list(sim.FLOOR_LEVELS),
        "test_per_stratum": args.test_per_stratum,
        "queue_development_scenarios": int(
            split_meta.loc[split_meta.split == "development", "scenario_id"].nunique()
        ),
        "queue_validation_scenarios": int(
            split_meta.loc[split_meta.split == "validation", "scenario_id"].nunique()
        ),
        "queue_test_scenarios": int(
            split_meta.loc[split_meta.split == "test", "scenario_id"].nunique()
        ),
        "queue_development_unique": len(hashes["development"]),
        "queue_validation_unique": len(hashes["validation"]),
        "queue_test_unique": len(hashes["test"]),
        "development_validation_overlap": len(hashes["development"] & hashes["validation"]),
        "development_test_overlap": len(hashes["development"] & hashes["test"]),
        "validation_test_overlap": len(hashes["validation"] & hashes["test"]),
        "queue_candidate_count_valid": bool(
            queue.groupby("scenario_id").size().eq(
                split_meta.set_index("scenario_id").elevator_count
            ).all()
        ),
        "test_load_counts": {
            str(key): int(value)
            for key, value in split_meta[split_meta.split == "test"]
            .load_level.value_counts()
            .sort_index()
            .items()
        },
        "test_traffic_counts": {
            str(key): int(value)
            for key, value in split_meta[split_meta.split == "test"]
            .traffic_regime.value_counts()
            .sort_index()
            .items()
        },
        "test_robot_direction_counts": {
            str(key): int(value)
            for key, value in split_meta[split_meta.split == "test"]
            .robot_direction.value_counts()
            .sort_index()
            .items()
        },
        "test_compatible_elevator_count": {
            str(key): int(value)
            for key, value in split_meta[split_meta.split == "test"]
            .compatible_elevator_count.value_counts()
            .sort_index()
            .items()
        },
        "test_moving_elevator_count": {
            str(key): int(value)
            for key, value in split_meta[split_meta.split == "test"]
            .moving_elevator_count.value_counts()
            .sort_index()
            .items()
        },
        "test_direction_pattern_coverage": {
            str(int(key)): int(value)
            for key, value in split_meta[split_meta.split == "test"]
            .groupby("elevator_count")
            .direction_pattern.nunique()
            .items()
        },
        "test_phase_pattern_coverage": {
            str(int(key)): int(value)
            for key, value in split_meta[split_meta.split == "test"]
            .groupby("elevator_count")
            .phase_pattern.nunique()
            .items()
        },
        "station_scenarios": int(station.scenario_id.nunique()),
        "station_geometry_groups": int(station.geometry_group.nunique()),
        "station_grid_sizes": sorted(station.grid_size.unique().tolist()),
    }

    queue_volume.to_csv(args.output_dir / "queue_data_scaling_replicates.csv", index=False)
    queue_volume_summary.to_csv(args.output_dir / "queue_data_scaling_summary.csv", index=False)
    queue_allocation.to_csv(args.output_dir / "queue_validation_allocation_replicates.csv", index=False)
    queue_allocation_summary.to_csv(args.output_dir / "queue_validation_allocation_summary.csv", index=False)
    formula_search.to_csv(args.output_dir / "queue_formula_weight_search.csv", index=False)
    rf_tuning.to_csv(args.output_dir / "queue_rf_tuning.csv", index=False)
    queue_selected.to_csv(args.output_dir / "queue_final_test_scenarios.csv", index=False)
    queue_summary.to_csv(args.output_dir / "queue_final_test_summary.csv", index=False)
    queue_pairs.to_csv(args.output_dir / "queue_final_paired_comparisons.csv", index=False)
    queue_layout.to_csv(args.output_dir / "queue_layout_summary.csv", index=False)
    station_detail.to_csv(args.output_dir / "station_data_scaling_detail.csv", index=False)
    station_scaling.to_csv(args.output_dir / "station_data_scaling_summary.csv", index=False)
    station_cross_grid.to_csv(args.output_dir / "station_cross_grid_summary.csv", index=False)
    station_pairs.to_csv(args.output_dir / "station_paired_comparisons.csv", index=False)
    (args.output_dir / "selected_configuration.json").write_text(
        json.dumps(jsonable(formal), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (args.output_dir / "validation_checks.json").write_text(
        json.dumps(jsonable(audit), ensure_ascii=False, indent=2), encoding="utf-8"
    )

    save_figures(
        args.output_dir,
        queue_volume_summary,
        queue_allocation_summary,
        queue_layout,
        queue_summary,
        station_scaling,
        station_cross_grid,
    )
    write_report(
        args.output_dir,
        queue,
        formal,
        queue_summary,
        queue_pairs,
        queue_layout,
        queue_volume_summary,
        queue_allocation_summary,
        station_scaling,
        station_cross_grid,
        station_pairs,
        audit,
    )
    print("Formal weights:", formal["w_movement"], formal["w_occupancy"], formal["w_context"])
    print(queue_summary.to_string(index=False))
    print(station_scaling.to_string(index=False))
    print("Report:", args.output_dir / "REPORT.md")


if __name__ == "__main__":
    main()
