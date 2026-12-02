#!/usr/bin/env python3
"""Multi-origin-floor benchmark for formula and learning-based selectors.

This experiment driver is intentionally independent of the earlier evaluation
drivers.  It reuses only the physical elevator simulator so every selector is
evaluated on the same counterfactual outcome for each of the three doors.

The robot waiting floor is balanced across floors 1--11.  Floors -1 and 12 are
not used as robot origins because an endpoint cannot contain both approaching
directions under the simulator's one-frame compatibility definition.  They
remain valid elevator/passenger floors and robot destinations.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import warnings
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
import pandas as pd
from sklearn.compose import TransformedTargetRegressor
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

import simulate_integrated_elevator_benchmark as sim

matplotlib.use("Agg")
import matplotlib.pyplot as plt


SEED = 20260916
EPS = 1e-12
ORIGIN_FLOORS = tuple(range(1, 12))
DEVELOPMENT_PER_FLOOR = 32
VALIDATION_PER_FLOOR = 8
TEST_PER_FLOOR = 20
TRAINING_FRACTIONS = (0.10, 0.25, 0.50, 1.00)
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
    *TERM_FEATURES,
]
FAMILIES = ("ridge", "random_forest", "hist_gradient_boosting", "mlp", "pairwise_ltr")
FAMILY_LABELS = {
    "ridge": "Ridge",
    "random_forest": "Random Forest",
    "hist_gradient_boosting": "HistGradientBoosting",
    "mlp": "MLP",
    "pairwise_ltr": "Pairwise linear LTR",
}
SET_LABELS = {
    "terms": "three formula terms only",
    "observable": "full observable features",
}
COLORS = {
    "ours": "#0072B2",
    "terms": "#009E73",
    "observable": "#D55E00",
    "oracle": "#000000",
    "random": "#777777",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output-dir", type=Path, default=Path("multifloor_learning_gap_results_v1")
    )
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument("--bootstrap", type=int, default=10000)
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


def balanced(values: list[Any], count: int, rng: np.random.Generator) -> list[Any]:
    sequence = (values * int(math.ceil(count / len(values))))[:count]
    rng.shuffle(sequence)
    return sequence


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


def generate_multifloor_scenarios(
    split: str,
    start_id: int,
    per_floor: int,
    seed_stream: int,
) -> list[tuple[str, sim.Scenario, sim.SimulationConfig]]:
    """Generate a floor-balanced, independent set with unique scene seeds."""
    output: list[tuple[str, sim.Scenario, sim.SimulationConfig]] = []
    used_seeds: set[int] = set()
    for floor_index, origin in enumerate(ORIGIN_FLOORS):
        rng = np.random.default_rng(seed_stream + floor_index * 104729)
        directions = feasible_directions(origin)
        direction_sequence = balanced(directions, per_floor, rng)
        load_sequence = balanced(["low", "low", "medium", "medium", "high"], per_floor, rng)
        traffic_sequence = balanced(
            ["balanced", "balanced", "up_peak", "down_peak"], per_floor, rng
        )
        compatibility_sequence = balanced(list(range(8)), per_floor, rng)
        moving_sequence = balanced(list(range(1, 8)), per_floor, rng)
        children = np.random.SeedSequence(
            seed_stream + 17 + floor_index * 1000003
        ).spawn(per_floor)
        for local_index in range(per_floor):
            seed = int(
                children[local_index].generate_state(1, dtype=np.uint64)[0]
                % (2**63 - 1)
            )
            while seed in used_seeds:
                seed = (seed + 1) % (2**63 - 1)
            used_seeds.add(seed)
            config = replace(sim.SimulationConfig(), robot_origin_floor=origin)
            design = sim.ScenarioDesign(
                load_level=str(load_sequence[local_index]),
                first_robot_direction=int(direction_sequence[local_index]),
                traffic_regime=str(traffic_sequence[local_index]),
                compatibility_mask=int(compatibility_sequence[local_index]),
                moving_mask=int(moving_sequence[local_index]),
            )
            scenario_id = start_id + floor_index * per_floor + local_index
            scenario = sim.generate_scenario(scenario_id, seed, config, design)
            output.append((split, scenario, config))
    return output


def candidate_rows(
    task: tuple[str, sim.Scenario, sim.SimulationConfig]
) -> list[dict[str, Any]]:
    split, scenario, config = task
    candidates = sim.candidate_features(scenario, config)
    total_rank_gap = max(1, len(config.floor_levels) - 1)
    maximum_door_distance = max(candidate.door_distance for candidate in candidates)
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
        approach_product = signed_offset * scenario.robot_direction
        rows.append(
            {
                "split": split,
                "scenario_id": scenario.scenario_id,
                "scenario_seed": scenario.seed,
                "scenario_hash": sim.scenario_hash(scenario),
                "scenario_content_hash": sim.scenario_content_hash(scenario),
                "origin_floor": scenario.robot_origin,
                "destination_floor": scenario.robot_destination,
                "load_level": scenario.load_level,
                "traffic_regime": scenario.traffic_regime,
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
                "correct_approach_side": int(approach_product <= 0),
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


def build_counterfactuals(path: Path, workers: int, force: bool) -> pd.DataFrame:
    if path.exists() and not force:
        return pd.read_csv(path)
    specifications = [
        ("development", 1, DEVELOPMENT_PER_FLOOR, SEED + 10000),
        (
            "validation",
            1 + len(ORIGIN_FLOORS) * DEVELOPMENT_PER_FLOOR,
            VALIDATION_PER_FLOOR,
            SEED + 20000,
        ),
        (
            "test",
            1
            + len(ORIGIN_FLOORS)
            * (DEVELOPMENT_PER_FLOOR + VALIDATION_PER_FLOOR),
            TEST_PER_FLOOR,
            SEED + 30000,
        ),
    ]
    tasks: list[tuple[str, sim.Scenario, sim.SimulationConfig]] = []
    for split, start, per_floor, stream in specifications:
        tasks.extend(generate_multifloor_scenarios(split, start, per_floor, stream))
    rows: list[dict[str, Any]] = []
    if workers <= 1:
        for task in tasks:
            rows.extend(candidate_rows(task))
    else:
        with ProcessPoolExecutor(max_workers=workers) as executor:
            for local_rows in executor.map(candidate_rows, tasks, chunksize=2):
                rows.extend(local_rows)
    frame = pd.DataFrame(rows).sort_values(
        ["split", "origin_floor", "scenario_id", "candidate_elevator"]
    )
    frame.to_csv(path, index=False)
    return frame


def estimator_grid() -> dict[str, list[dict[str, Any]]]:
    return {
        "ridge": [{"alpha": value} for value in (0.01, 0.1, 1.0, 10.0, 100.0)],
        "random_forest": [
            {"max_depth": depth, "min_samples_leaf": leaf}
            for depth in (5, None)
            for leaf in (3, 8)
        ],
        "hist_gradient_boosting": [
            {"learning_rate": rate, "max_leaf_nodes": leaves, "l2_regularization": 1.0}
            for rate in (0.03, 0.08)
            for leaves in (7, 15)
        ],
        "mlp": [
            {"hidden_layer_sizes": layers, "alpha": alpha}
            for layers in ((16,), (32, 16))
            for alpha in (0.001, 0.01)
        ],
        "pairwise_ltr": [{"C": value} for value in (0.01, 0.1, 1.0, 10.0)],
    }


def build_estimator(family: str, params: dict[str, Any], seed: int) -> Any:
    if family == "ridge":
        return Pipeline(
            [("scale", StandardScaler()), ("model", Ridge(alpha=params["alpha"]))]
        )
    if family == "random_forest":
        return RandomForestRegressor(
            n_estimators=300,
            max_depth=params["max_depth"],
            min_samples_leaf=params["min_samples_leaf"],
            max_features=0.8,
            random_state=seed,
            n_jobs=-1,
        )
    if family == "hist_gradient_boosting":
        return HistGradientBoostingRegressor(
            learning_rate=params["learning_rate"],
            max_leaf_nodes=params["max_leaf_nodes"],
            l2_regularization=params["l2_regularization"],
            max_iter=300,
            random_state=seed,
        )
    if family == "mlp":
        regressor = Pipeline(
            [
                ("scale", StandardScaler()),
                (
                    "model",
                    MLPRegressor(
                        hidden_layer_sizes=params["hidden_layer_sizes"],
                        alpha=params["alpha"],
                        learning_rate_init=0.003,
                        max_iter=2000,
                        early_stopping=True,
                        validation_fraction=0.15,
                        n_iter_no_change=50,
                        random_state=seed,
                    ),
                ),
            ]
        )
        return TransformedTargetRegressor(
            regressor=regressor, transformer=StandardScaler()
        )
    if family == "pairwise_ltr":
        return Pipeline(
            [
                ("scale", StandardScaler()),
                (
                    "model",
                    LogisticRegression(
                        C=params["C"],
                        max_iter=3000,
                        solver="lbfgs",
                        random_state=seed,
                    ),
                ),
            ]
        )
    raise ValueError(family)


def pairwise_data(frame: pd.DataFrame, features: list[str]) -> tuple[np.ndarray, np.ndarray]:
    x_rows: list[np.ndarray] = []
    y_rows: list[int] = []
    for _, group in frame.groupby("scenario_id", sort=False):
        x = group[features].to_numpy(dtype=float)
        y = group.realized_total_trip_time.to_numpy(dtype=float)
        for first in range(len(group)):
            for second in range(first + 1, len(group)):
                if abs(y[first] - y[second]) <= EPS:
                    continue
                first_better = y[first] < y[second]
                difference = x[first] - x[second]
                x_rows.extend([difference, -difference])
                y_rows.extend([int(first_better), int(not first_better)])
    return np.asarray(x_rows, dtype=float), np.asarray(y_rows, dtype=int)


def fit_model(
    family: str,
    params: dict[str, Any],
    frame: pd.DataFrame,
    features: list[str],
    seed: int,
) -> Any:
    model = build_estimator(family, params, seed)
    if family == "pairwise_ltr":
        x, y = pairwise_data(frame, features)
    else:
        x = frame[features].to_numpy(dtype=float)
        y = frame.realized_total_trip_time.to_numpy(dtype=float)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        model.fit(x, y)
    return model


def model_scores(
    model: Any, family: str, frame: pd.DataFrame, features: list[str]
) -> tuple[np.ndarray, bool]:
    x = frame[features].to_numpy(dtype=float)
    if family == "pairwise_ltr":
        return np.asarray(model.decision_function(x), dtype=float), False
    return np.asarray(model.predict(x), dtype=float), True


def selected_rows(
    frame: pd.DataFrame,
    scores: np.ndarray,
    minimize: bool,
    method_key: str,
    label: str,
) -> pd.DataFrame:
    scored = frame.copy()
    scored["_score"] = scores
    indices: list[int] = []
    for _, group in scored.groupby("scenario_id", sort=False):
        values = group._score.to_numpy(dtype=float)
        optimum = values.min() if minimize else values.max()
        tied = np.flatnonzero(np.isclose(values, optimum, atol=1e-10, rtol=1e-10))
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


def choose_with_formula(
    frame: pd.DataFrame, weights: tuple[float, float, float], key: str = "ours"
) -> pd.DataFrame:
    scores = frame[TERM_FEATURES].to_numpy(dtype=float) @ np.asarray(weights)
    return selected_rows(
        frame,
        scores,
        True,
        key,
        f"Ours: three-term formula w={tuple(round(value, 3) for value in weights)}",
    )


def weight_grid(step: float = 0.05, minimum: float = 0.10) -> list[tuple[float, float, float]]:
    units = int(round(1.0 / step))
    minimum_units = int(round(minimum / step))
    output = []
    for first in range(minimum_units, units + 1):
        for second in range(minimum_units, units + 1 - first):
            third = units - first - second
            if third >= minimum_units:
                output.append((first / units, second / units, third / units))
    return output


def train_formula_weights(frame: pd.DataFrame) -> tuple[tuple[float, float, float], pd.DataFrame]:
    rows = []
    for weights in weight_grid():
        chosen = choose_with_formula(frame, weights)
        rows.append(
            {
                "w_movement": weights[0],
                "w_occupancy": weights[1],
                "w_context": weights[2],
                "mean_trip_time": chosen.realized_total_trip_time.mean(),
                "mean_regret": chosen.trip_time_regret.mean(),
                "oracle_choice_accuracy": chosen.oracle_choice.mean(),
            }
        )
    table = pd.DataFrame(rows).sort_values(
        ["mean_trip_time", "mean_regret", "w_movement", "w_occupancy"]
    )
    best = table.iloc[0]
    weights = (
        float(best.w_movement),
        float(best.w_occupancy),
        float(best.w_context),
    )
    return weights, table


def tune_learning_models(
    development: pd.DataFrame,
    validation: pd.DataFrame,
    combined: pd.DataFrame,
    test: pd.DataFrame,
) -> tuple[dict[tuple[str, str], dict[str, Any]], pd.DataFrame, pd.DataFrame]:
    chosen_specs: dict[tuple[str, str], dict[str, Any]] = {}
    tuning_rows: list[dict[str, Any]] = []
    test_outputs: list[pd.DataFrame] = []
    feature_sets = {"terms": TERM_FEATURES, "observable": OBSERVABLE_FEATURES}
    for set_key, features in feature_sets.items():
        for family in FAMILIES:
            local_records = []
            for parameter_index, params in enumerate(estimator_grid()[family]):
                model = fit_model(
                    family,
                    params,
                    development,
                    features,
                    SEED + parameter_index,
                )
                scores, minimize = model_scores(model, family, validation, features)
                key = f"{family}_{set_key}"
                chosen = selected_rows(validation, scores, minimize, key, key)
                record = {
                    "feature_set": set_key,
                    "family": family,
                    "parameters": json.dumps(jsonable(params), sort_keys=True),
                    "validation_mean_trip_time": chosen.realized_total_trip_time.mean(),
                    "validation_mean_regret": chosen.trip_time_regret.mean(),
                    "validation_oracle_choice_accuracy": chosen.oracle_choice.mean(),
                }
                tuning_rows.append(record)
                local_records.append(record)
            best = sorted(
                local_records,
                key=lambda row: (
                    row["validation_mean_trip_time"],
                    row["validation_mean_regret"],
                    row["parameters"],
                ),
            )[0]
            params = json.loads(best["parameters"])
            if isinstance(params.get("hidden_layer_sizes"), list):
                params["hidden_layer_sizes"] = tuple(params["hidden_layer_sizes"])
            chosen_specs[(set_key, family)] = params
            final = fit_model(family, params, combined, features, SEED + 900)
            scores, minimize = model_scores(final, family, test, features)
            method_key = f"{family}_{set_key}"
            label = f"{FAMILY_LABELS[family]} ({SET_LABELS[set_key]})"
            test_outputs.append(
                selected_rows(test, scores, minimize, method_key, label)
            )
    return chosen_specs, pd.DataFrame(tuning_rows), pd.concat(test_outputs, ignore_index=True)


def reference_selections(
    test: pd.DataFrame, formula_weights: tuple[float, float, float]
) -> pd.DataFrame:
    outputs = [choose_with_formula(test, formula_weights)]
    outputs.append(
        selected_rows(
            test,
            test.realized_total_trip_time.to_numpy(dtype=float),
            True,
            "oracle",
            "Full-information one-step oracle",
        )
    )
    random_replicates = []
    for replicate in range(50):
        rows = []
        for scenario_id, group in test.groupby("scenario_id", sort=False):
            rng = np.random.default_rng(
                int(group.scenario_seed.iloc[0]) + 99173 + replicate * 1000003
            )
            row = group.iloc[int(rng.integers(0, len(group)))].copy()
            row["replicate"] = replicate
            rows.append(row)
        random_replicates.append(pd.DataFrame(rows))
    random_all = pd.concat(random_replicates, ignore_index=True)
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
    random_mean = random_all.groupby("scenario_id", as_index=False).agg(
        realized_total_trip_time=("realized_total_trip_time", "mean"),
        realized_wait_after_join=("realized_wait_after_join", "mean"),
        realized_social_exposure=("realized_social_exposure", "mean"),
        completed=("completed", "mean"),
    )
    random_mean = metadata.merge(random_mean, on="scenario_id")
    oracle = test.groupby("scenario_id").realized_total_trip_time.min()
    random_mean["oracle_trip_time"] = random_mean.scenario_id.map(oracle)
    random_mean["trip_time_regret"] = (
        random_mean.realized_total_trip_time - random_mean.oracle_trip_time
    )
    random_mean["oracle_choice"] = np.nan
    random_mean["method_key"] = "random"
    random_mean["method"] = "Random choice (50-seed mean)"
    outputs.append(random_mean)
    return pd.concat(outputs, ignore_index=True, sort=False)


def summarize(selected: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for method_key, group in selected.groupby("method_key", sort=False):
        rows.append(
            {
                "method_key": method_key,
                "method": group.method.iloc[0],
                "mean_total_trip_time": group.realized_total_trip_time.mean(),
                "median_total_trip_time": group.realized_total_trip_time.median(),
                "p95_total_trip_time": group.realized_total_trip_time.quantile(0.95),
                "mean_wait_after_join": group.realized_wait_after_join.mean(),
                "mean_social_exposure": group.realized_social_exposure.mean(),
                "mean_oracle_regret": group.trip_time_regret.mean(),
                "oracle_choice_accuracy": group.oracle_choice.mean(),
                "completion_rate": group.completed.mean(),
                "test_scenarios": group.scenario_id.nunique(),
            }
        )
    return pd.DataFrame(rows).sort_values("mean_total_trip_time")


def bootstrap_comparisons(
    selected: pd.DataFrame, replicates: int
) -> pd.DataFrame:
    ours = selected[selected.method_key == "ours"].set_index("scenario_id")
    rng = np.random.default_rng(SEED + 7000)
    rows = []
    for method_key, group in selected.groupby("method_key", sort=False):
        if method_key == "ours":
            continue
        local = group.set_index("scenario_id").loc[ours.index]
        delta = (
            local.realized_total_trip_time - ours.realized_total_trip_time
        ).to_numpy(dtype=float)
        indices = rng.integers(0, len(delta), size=(replicates, len(delta)))
        estimates = delta[indices].mean(axis=1)
        rows.append(
            {
                "method_key": method_key,
                "method": group.method.iloc[0],
                "delta_seconds_vs_ours": delta.mean(),
                "ci_low": np.quantile(estimates, 0.025),
                "ci_high": np.quantile(estimates, 0.975),
            }
        )
    return pd.DataFrame(rows).sort_values("delta_seconds_vs_ours")


def select_best_family(tuning: pd.DataFrame, feature_set: str) -> str:
    best_per_family = (
        tuning[tuning.feature_set == feature_set]
        .sort_values(
            ["validation_mean_trip_time", "validation_mean_regret", "parameters"]
        )
        .groupby("family", as_index=False)
        .first()
    )
    return str(best_per_family.sort_values("validation_mean_trip_time").iloc[0].family)


def nested_training_subset(
    frame: pd.DataFrame, fraction: float, replicate: int
) -> pd.DataFrame:
    per_floor = int(round((DEVELOPMENT_PER_FLOOR + VALIDATION_PER_FLOOR) * fraction))
    scenario_ids = []
    for origin, group in frame.groupby("origin_floor", sort=True):
        ids = np.asarray(sorted(group.scenario_id.unique()), dtype=int)
        digest = hashlib.sha256(
            f"{SEED}:{origin}:learning-curve:{replicate}".encode()
        ).digest()
        rng = np.random.default_rng(int.from_bytes(digest[:8], "little"))
        rng.shuffle(ids)
        scenario_ids.extend(ids[:per_floor].tolist())
    return frame[frame.scenario_id.isin(scenario_ids)].copy()


def learning_curve(
    combined: pd.DataFrame,
    test: pd.DataFrame,
    specs: dict[tuple[str, str], dict[str, Any]],
    best_terms_family: str,
    best_observable_family: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows = []
    targets = [
        ("terms", best_terms_family),
        ("observable", best_observable_family),
    ]
    feature_sets = {"terms": TERM_FEATURES, "observable": OBSERVABLE_FEATURES}
    for fraction in TRAINING_FRACTIONS:
        # Partial-data points average ten independently stratified subsets.
        # The 100% point has only one distinct subset and exactly reproduces
        # the final fit by using the same estimator seed.
        replicates = range(1) if fraction >= 1.0 - EPS else range(10)
        for replicate in replicates:
            training = nested_training_subset(combined, fraction, replicate)
            weights, _ = train_formula_weights(training)
            chosen = choose_with_formula(test, weights)
            rows.append(
                {
                    "training_fraction": fraction,
                    "training_scenarios": training.scenario_id.nunique(),
                    "replicate": replicate,
                    "method_group": "ours",
                    "family": "formula",
                    "mean_total_trip_time": chosen.realized_total_trip_time.mean(),
                    "mean_oracle_regret": chosen.trip_time_regret.mean(),
                    "weights": json.dumps(weights),
                }
            )
            for set_key, family in targets:
                model = fit_model(
                    family,
                    specs[(set_key, family)],
                    training,
                    feature_sets[set_key],
                    SEED + 900 + replicate,
                )
                scores, minimize = model_scores(
                    model, family, test, feature_sets[set_key]
                )
                chosen = selected_rows(
                    test, scores, minimize, f"{family}_{set_key}", family
                )
                rows.append(
                    {
                        "training_fraction": fraction,
                        "training_scenarios": training.scenario_id.nunique(),
                        "replicate": replicate,
                        "method_group": set_key,
                        "family": family,
                        "mean_total_trip_time": chosen.realized_total_trip_time.mean(),
                        "mean_oracle_regret": chosen.trip_time_regret.mean(),
                        "weights": "",
                    }
                )
    detail = pd.DataFrame(rows)
    summary = (
        detail.groupby(
            ["training_fraction", "training_scenarios", "method_group", "family"],
            as_index=False,
        )
        .agg(
            mean_total_trip_time=("mean_total_trip_time", "mean"),
            std_total_trip_time=("mean_total_trip_time", "std"),
            min_total_trip_time=("mean_total_trip_time", "min"),
            max_total_trip_time=("mean_total_trip_time", "max"),
            mean_oracle_regret=("mean_oracle_regret", "mean"),
            subset_replicates=("replicate", "nunique"),
        )
        .sort_values(["training_fraction", "method_group"])
    )
    summary["std_total_trip_time"] = summary.std_total_trip_time.fillna(0.0)
    return detail, summary


def heldout_floor_generalization(
    combined: pd.DataFrame,
    test: pd.DataFrame,
    specs: dict[tuple[str, str], dict[str, Any]],
    best_terms_family: str,
    best_observable_family: str,
) -> pd.DataFrame:
    held_floors = (2, 6, 10)
    training = combined[~combined.origin_floor.isin(held_floors)].copy()
    evaluation = test[test.origin_floor.isin(held_floors)].copy()
    weights, _ = train_formula_weights(training)
    outputs = [choose_with_formula(evaluation, weights, "ours_heldout_floor")]
    for set_key, family, features in (
        ("terms", best_terms_family, TERM_FEATURES),
        ("observable", best_observable_family, OBSERVABLE_FEATURES),
    ):
        model = fit_model(
            family, specs[(set_key, family)], training, features, SEED + 8000
        )
        scores, minimize = model_scores(model, family, evaluation, features)
        outputs.append(
            selected_rows(
                evaluation,
                scores,
                minimize,
                f"{family}_{set_key}_heldout_floor",
                f"{FAMILY_LABELS[family]} ({SET_LABELS[set_key]})",
            )
        )
    output = pd.concat(outputs, ignore_index=True)
    table = summarize(output)
    table["heldout_floors"] = ",".join(map(str, held_floors))
    table["training_scenarios"] = training.scenario_id.nunique()
    table["test_scenarios"] = evaluation.scenario_id.nunique()
    return table


def save_figure(fig: plt.Figure, base: Path) -> None:
    fig.savefig(base.with_suffix(".png"), dpi=220, bbox_inches="tight")
    fig.savefig(base.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)


def make_figures(
    output_dir: Path,
    summary: pd.DataFrame,
    selected: pd.DataFrame,
    tuning: pd.DataFrame,
    curve: pd.DataFrame,
    best_terms_family: str,
    best_observable_family: str,
) -> pd.DataFrame:
    figures = output_dir / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    core_keys = [
        "oracle",
        "ours",
        f"{best_terms_family}_terms",
        f"{best_observable_family}_observable",
        "random",
    ]
    core = summary[summary.method_key.isin(core_keys)].copy().sort_values(
        "mean_total_trip_time"
    )
    fig, ax = plt.subplots(figsize=(10, 5.5))
    colors = [
        COLORS["oracle"]
        if key == "oracle"
        else COLORS["ours"]
        if key == "ours"
        else COLORS["random"]
        if key == "random"
        else COLORS["terms"]
        if key.endswith("_terms")
        else COLORS["observable"]
        for key in core.method_key
    ]
    bars = ax.barh(core.method, core.mean_total_trip_time, color=colors)
    ax.invert_yaxis()
    ax.set_xlabel("Mean robot total trip time (s)")
    ax.set_title("Variable-origin held-out test (220 independent scenes)")
    for bar, value in zip(bars, core.mean_total_trip_time):
        ax.text(value + 0.25, bar.get_y() + bar.get_height() / 2, f"{value:.2f}", va="center")
    ax.grid(axis="x", alpha=0.25)
    save_figure(fig, figures / "figure_1_main_learning_gap")

    floor_rows = []
    for method_key in core_keys:
        group = selected[selected.method_key == method_key]
        if group.empty:
            continue
        for origin, local in group.groupby("origin_floor"):
            floor_rows.append(
                {
                    "method_key": method_key,
                    "method": local.method.iloc[0],
                    "origin_floor": origin,
                    "mean_total_trip_time": local.realized_total_trip_time.mean(),
                }
            )
    floor_table = pd.DataFrame(floor_rows)
    fig, ax = plt.subplots(figsize=(10, 5.5))
    for method_key, group in floor_table.groupby("method_key", sort=False):
        color = (
            COLORS["oracle"]
            if method_key == "oracle"
            else COLORS["ours"]
            if method_key == "ours"
            else COLORS["random"]
            if method_key == "random"
            else COLORS["terms"]
            if method_key.endswith("_terms")
            else COLORS["observable"]
        )
        ax.plot(
            group.origin_floor,
            group.mean_total_trip_time,
            marker="o",
            linewidth=2,
            label=group.method.iloc[0],
            color=color,
        )
    ax.set_xticks(ORIGIN_FLOORS)
    ax.set_xlabel("Robot waiting floor")
    ax.set_ylabel("Mean robot total trip time (s)")
    ax.set_title("Performance by robot waiting floor")
    ax.grid(alpha=0.25)
    ax.legend(fontsize=8, ncol=2)
    save_figure(fig, figures / "figure_2_per_floor_performance")

    fig, ax = plt.subplots(figsize=(8.8, 5.4))
    group_labels = {
        "ours": "Ours: interpretable formula",
        "terms": f"{FAMILY_LABELS[best_terms_family]} (terms only)",
        "observable": f"{FAMILY_LABELS[best_observable_family]} (full observable)",
    }
    for method_group, group in curve.groupby("method_group", sort=False):
        ax.plot(
            100 * group.training_fraction,
            group.mean_total_trip_time,
            marker="o",
            linewidth=2.3,
            color=COLORS[method_group],
            label=group_labels[method_group],
        )
        ax.fill_between(
            100 * group.training_fraction.to_numpy(dtype=float),
            (
                group.mean_total_trip_time - group.std_total_trip_time
            ).to_numpy(dtype=float),
            (
                group.mean_total_trip_time + group.std_total_trip_time
            ).to_numpy(dtype=float),
            color=COLORS[method_group],
            alpha=0.13,
        )
    ax.set_xticks([10, 25, 50, 100])
    ax.set_xlabel("Fraction of 440-scene training pool (%)")
    ax.set_ylabel("Mean trip time on fixed 220-scene test (s)")
    ax.set_title("Training-data learning curve")
    ax.grid(alpha=0.25)
    ax.legend()
    save_figure(fig, figures / "figure_3_training_data_curve")

    best_tuning = (
        tuning.sort_values("validation_mean_trip_time")
        .groupby(["feature_set", "family"], as_index=False)
        .first()
    )
    fig, ax = plt.subplots(figsize=(10, 5.8))
    positions = np.arange(len(FAMILIES))
    width = 0.36
    for index, set_key in enumerate(("terms", "observable")):
        values = [
            float(
                best_tuning[
                    (best_tuning.feature_set == set_key)
                    & (best_tuning.family == family)
                ].validation_mean_trip_time.iloc[0]
            )
            for family in FAMILIES
        ]
        ax.bar(
            positions + (index - 0.5) * width,
            values,
            width,
            color=COLORS[set_key],
            label=SET_LABELS[set_key],
        )
    ax.set_xticks(positions, [FAMILY_LABELS[key] for key in FAMILIES], rotation=15, ha="right")
    ax.set_ylabel("Validation mean trip time (s)")
    ax.set_title("Model-family selection uses validation data only")
    ax.grid(axis="y", alpha=0.25)
    ax.legend()
    save_figure(fig, figures / "figure_4_validation_model_selection")
    return floor_table


def scenario_audit(frame: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    scenario = frame.groupby(["split", "scenario_id"], as_index=False).first()
    counts = (
        scenario.groupby(["split", "origin_floor"]).size().rename("scenarios").reset_index()
    )
    hash_sets = {
        split: set(group.scenario_content_hash)
        for split, group in scenario.groupby("split")
    }
    audit = {
        "origins": list(ORIGIN_FLOORS),
        "scenarios_by_split": scenario.groupby("split").size().to_dict(),
        "unique_content_hashes_by_split": scenario.groupby("split")
        .scenario_content_hash.nunique()
        .to_dict(),
        "development_validation_overlap": len(
            hash_sets["development"] & hash_sets["validation"]
        ),
        "development_test_overlap": len(hash_sets["development"] & hash_sets["test"]),
        "validation_test_overlap": len(hash_sets["validation"] & hash_sets["test"]),
        "directions_by_split": scenario.groupby(["split", "robot_direction"])
        .size()
        .to_dict(),
    }
    return counts, audit


def markdown_table(frame: pd.DataFrame, columns: list[str], digits: int = 3) -> str:
    local = frame[columns].copy()
    for column in local.columns:
        if pd.api.types.is_float_dtype(local[column]):
            local[column] = local[column].map(lambda value: f"{value:.{digits}f}")
    return local.to_markdown(index=False)


def write_report(
    output_dir: Path,
    weights: tuple[float, float, float],
    summary: pd.DataFrame,
    comparisons: pd.DataFrame,
    curve: pd.DataFrame,
    floor_table: pd.DataFrame,
    heldout: pd.DataFrame,
    audit: dict[str, Any],
    best_terms_family: str,
    best_observable_family: str,
) -> None:
    ours_time = float(summary[summary.method_key == "ours"].mean_total_trip_time.iloc[0])
    terms_key = f"{best_terms_family}_terms"
    observable_key = f"{best_observable_family}_observable"
    terms_time = float(summary[summary.method_key == terms_key].mean_total_trip_time.iloc[0])
    observable_time = float(
        summary[summary.method_key == observable_key].mean_total_trip_time.iloc[0]
    )
    descriptive_terms = summary[
        summary.method_key.str.endswith("_terms", na=False)
    ].sort_values("mean_total_trip_time").iloc[0]
    descriptive_observable = summary[
        summary.method_key.str.endswith("_observable", na=False)
    ].sort_values("mean_total_trip_time").iloc[0]
    descriptive_observable_ci = comparisons[
        comparisons.method_key == descriptive_observable.method_key
    ].iloc[0]
    report = rf"""# 多候梯楼层下公式与学习模型对比报告

## 结论

机器人候梯楼层不再固定为 6 楼，而是在 1--11 楼之间严格均衡。独立测试集共 220 个场景，每层 20 个；每个场景只含一个机器人并从相同物理状态分别测试三扇门。

多楼层训练得到的三项公式权重为

$$
\boldsymbol{{w}}_Q=({weights[0]:.3f},\,{weights[1]:.3f},\,{weights[2]:.3f}).
$$

Ours 的平均总耗时为 **{ours_time:.3f} s**。仅使用三个公式项的验证集预选学习模型（{FAMILY_LABELS[best_terms_family]}）为 **{terms_time:.3f} s**，相对 Ours 为 **{terms_time - ours_time:+.3f} s**；使用完整可观察特征的预选学习模型（{FAMILY_LABELS[best_observable_family]}）为 **{observable_time:.3f} s**，相对 Ours 为 **{observable_time - ours_time:+.3f} s**。

作为描述性补充，全部预先声明的学习基线中，测试均值最低的是 **{descriptive_observable.method}：{descriptive_observable.mean_total_trip_time:.3f} s**，比 Ours 少 **{ours_time - descriptive_observable.mean_total_trip_time:.3f} s**，逐场差值的 95% bootstrap 区间为 **[{descriptive_observable_ci.ci_low:.3f}, {descriptive_observable_ci.ci_high:.3f}] s**。这个“测试集最优”不替代验证集预选结果，以免用测试集反向挑模型。仅三项模型的测试集最低值为 **{descriptive_terms.method}：{descriptive_terms.mean_total_trip_time:.3f} s**。

这里的“完整可观察特征”仍不读取电梯调度接口、轿厢载重、乘客目的方向、未来请求或真实 ETA。它只使用当前楼层、方向、机器人起终点、门距、可见队长和三个公式项。

## 实验设计

- 服务楼层仍为 `-1, 1, ..., 12`；机器人候梯起点采用内部楼层 `1--11`。端层不作为候梯起点，以免引入只能单侧接近的特殊初始化机制。
- 开发集 352 场（每层 32 场），验证集 88 场（每层 8 场），独立测试集 220 场（每层 20 场）。
- 开发集用于拟合候选学习模型，验证集只用于超参数和模型族选择；最终模型在 440 场开发+验证训练池上重训，测试集仅使用一次。
- 三个集合中的物理内容哈希交集均为 0；测试场景内容唯一数为 {audit['unique_content_hashes_by_split']['test']}/220。
- 学习曲线固定同一测试集，使用 440 场训练池的 10%、25%、50%、100%，即 44、110、220、440 场；每个比例在 11 个候梯楼层上等量抽样。10%、25%、50% 各做 10 次独立分层子采样，表中报告均值与子采样标准差；100% 只有一个唯一训练集。
- 学习曲线中的模型族与超参数先由完整开发/验证流程固定，曲线阶段只改变用于最终拟合的场景数；测试集从不参与模型或权重选择。
- “最佳学习模型”按验证集选择，不按测试集倒推。

## 独立测试结果

{markdown_table(summary, ['method', 'mean_total_trip_time', 'p95_total_trip_time', 'mean_oracle_regret', 'oracle_choice_accuracy'])}

正的 `delta_seconds_vs_ours` 表示比 Ours 更慢；负值表示比 Ours 更快。

{markdown_table(comparisons, ['method', 'delta_seconds_vs_ours', 'ci_low', 'ci_high'])}

![主要差距](figures/figure_1_main_learning_gap.png)

## 分楼层结果

图中每个点包含 20 个独立测试场景。它用于检查固定 6 楼是否掩盖了楼层位置效应。

![分楼层表现](figures/figure_2_per_floor_performance.png)

分楼层原始均值见 `performance_by_origin_floor.csv`。

## 数据量曲线

{markdown_table(curve, ['training_fraction', 'training_scenarios', 'method_group', 'family', 'mean_total_trip_time', 'std_total_trip_time', 'mean_oracle_regret', 'subset_replicates'])}

![训练数据量曲线](figures/figure_3_training_data_curve.png)

这条曲线回答两个不同问题：仅三项学习模型若优于 Ours，差距来自非线性组合；完整可观察特征模型进一步优于仅三项模型时，差距还来自三个公式项的信息压缩。

## 未见候梯楼层检查

额外把 2、6、10 楼从全部 440 场训练池中删除，只在测试集对应的 60 场上评估。这不是主结果，而是检查模型能否插值到训练时未出现的候梯楼层。

{markdown_table(heldout, ['method', 'mean_total_trip_time', 'mean_oracle_regret', 'oracle_choice_accuracy', 'training_scenarios', 'test_scenarios'])}

## 可复核文件

- `queue_counterfactuals.csv`：每个场景三扇门的反事实结果。
- `model_tuning.csv`：开发/验证阶段的全部超参数结果。
- `formula_weight_search.csv`：三项权重网格搜索结果。
- `test_selected_rows.csv`：各方法在测试集逐场选择。
- `test_summary.csv`：总体指标。
- `paired_comparisons_vs_ours.csv`：与 Ours 的配对 bootstrap 区间。
- `training_data_curve.csv`：10%、25%、50%、100% 数据量曲线汇总。
- `training_data_curve_replicates.csv`：各训练比例的逐次子采样结果。
- `heldout_floor_generalization.csv`：未见候梯楼层结果。
- `scenario_distribution.csv` 与 `scenario_audit.json`：场景分布及泄漏检查。
"""
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")


def main() -> None:
    args = parse_args()
    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    counterfactual_path = output_dir / "queue_counterfactuals.csv"
    queue = build_counterfactuals(counterfactual_path, args.workers, args.force)
    development = queue[queue.split == "development"].copy()
    validation = queue[queue.split == "validation"].copy()
    combined = queue[queue.split.isin(["development", "validation"])].copy()
    test = queue[queue.split == "test"].copy()

    formula_weights, weight_table = train_formula_weights(combined)
    specs, tuning, learned_test = tune_learning_models(
        development, validation, combined, test
    )
    references = reference_selections(test, formula_weights)
    selected = pd.concat([references, learned_test], ignore_index=True, sort=False)
    summary = summarize(selected)
    comparisons = bootstrap_comparisons(selected, args.bootstrap)
    best_terms_family = select_best_family(tuning, "terms")
    best_observable_family = select_best_family(tuning, "observable")
    curve_detail, curve = learning_curve(
        combined,
        test,
        specs,
        best_terms_family,
        best_observable_family,
    )
    heldout = heldout_floor_generalization(
        combined,
        test,
        specs,
        best_terms_family,
        best_observable_family,
    )
    distribution, audit = scenario_audit(queue)
    floor_table = make_figures(
        output_dir,
        summary,
        selected,
        tuning,
        curve,
        best_terms_family,
        best_observable_family,
    )

    weight_table.to_csv(output_dir / "formula_weight_search.csv", index=False)
    tuning.to_csv(output_dir / "model_tuning.csv", index=False)
    selected.to_csv(output_dir / "test_selected_rows.csv", index=False)
    summary.to_csv(output_dir / "test_summary.csv", index=False)
    comparisons.to_csv(output_dir / "paired_comparisons_vs_ours.csv", index=False)
    curve.to_csv(output_dir / "training_data_curve.csv", index=False)
    curve_detail.to_csv(
        output_dir / "training_data_curve_replicates.csv", index=False
    )
    heldout.to_csv(output_dir / "heldout_floor_generalization.csv", index=False)
    distribution.to_csv(output_dir / "scenario_distribution.csv", index=False)
    floor_table.to_csv(output_dir / "performance_by_origin_floor.csv", index=False)
    (output_dir / "scenario_audit.json").write_text(
        json.dumps(jsonable(audit), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (output_dir / "selected_configuration.json").write_text(
        json.dumps(
            jsonable(
                {
                    "formula_weights": formula_weights,
                    "best_terms_family": best_terms_family,
                    "best_observable_family": best_observable_family,
                    "learning_model_parameters": {
                        f"{set_key}:{family}": params
                        for (set_key, family), params in specs.items()
                    },
                }
            ),
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    write_report(
        output_dir,
        formula_weights,
        summary,
        comparisons,
        curve,
        floor_table,
        heldout,
        audit,
        best_terms_family,
        best_observable_family,
    )
    print(summary[["method", "mean_total_trip_time", "mean_oracle_regret"]].to_string(index=False))
    print(f"formula weights: {formula_weights}")
    print(f"best terms-only family: {best_terms_family}")
    print(f"best observable family: {best_observable_family}")
    print(f"report: {output_dir / 'REPORT.md'}")


if __name__ == "__main__":
    main()
