#!/usr/bin/env python3
"""Evaluate deployable learning baselines for queue and cabin-position choice.

This is an independent experiment driver.  It reuses only the physical
simulator so that every method sees exactly the same counterfactual scenes; it
does not import or call any previous training/evaluation script.

Queue models are trained offline to predict realized candidate trip time from
one-frame, user-visible observations.  Station models learn questionnaire
preference from map-derived candidate features.  Development/selection/test
splits are fixed before fitting and the held-out test sets are never used for
hyperparameter selection.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import warnings
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from pathlib import Path
from typing import Any

import joblib
import matplotlib
import numpy as np
import pandas as pd
from sklearn.compose import TransformedTargetRegressor
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.exceptions import ConvergenceWarning
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import GroupKFold
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

import simulate_integrated_elevator_benchmark as sim

matplotlib.use("Agg")
import matplotlib.pyplot as plt


SEED = 20260911
EPS = 1e-12
QUEUE_FEATURES = [
    "door_distance_norm",
    "visible_queue_length",
    "car_signed_offset_norm",
    "car_floor_distance_norm",
    "car_direction",
    "robot_direction",
    "direction_alignment",
    "correct_approach_side",
    "robot_trip_distance_norm",
    "formula_movement_cost",
    "formula_occupancy_cost",
    "formula_context_cost",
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
    "move_cost",
    "social_cost",
    "flow_pass_probability",
    "centrality_mismatch",
    "flow_conflict_indicator",
    "context_cost",
]

METHOD_LABELS = {
    "ours": "Ours: unified three-term formula",
    "ridge": "Linear trip-time predictor (Ridge)",
    "random_forest": "Random Forest trip-time predictor",
    "hist_gradient_boosting": "Gradient-boosted tree predictor",
    "mlp": "MLP candidate predictor",
    "pairwise_ltr": "Pairwise linear learning-to-rank",
    "shortest_queue": "Shortest queue",
    "nearest_car_floor": "Nearest car floor",
    "random_20": "Random choice (20-seed mean)",
    "oracle": "Full-information one-step oracle",
}

STATION_METHOD_LABELS = {
    "ours": "Ours: unified three-term formula",
    "ridge": "Linear preference predictor (Ridge)",
    "random_forest": "Random Forest preference predictor",
    "hist_gradient_boosting": "Gradient-boosted preference predictor",
    "mlp": "MLP preference predictor",
    "pairwise_ltr": "Pairwise linear learning-to-rank",
}

COLORS = {
    "ours": "#0072B2",
    "ridge": "#56B4E9",
    "random_forest": "#009E73",
    "hist_gradient_boosting": "#CC79A7",
    "mlp": "#D55E00",
    "pairwise_ltr": "#E69F00",
    "shortest_queue": "#999999",
    "nearest_car_floor": "#8C8C8C",
    "random_20": "#666666",
    "oracle": "#000000",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output-dir", type=Path, default=Path("learning_baseline_results_v1")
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
    parser.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    parser.add_argument("--bootstrap", type=int, default=10000)
    parser.add_argument("--force-counterfactuals", action="store_true")
    return parser.parse_args()


def jsonable(value: Any) -> Any:
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, np.ndarray):
        return value.tolist()
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, tuple):
        return [jsonable(item) for item in value]
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, list):
        return [jsonable(item) for item in value]
    return value


def _queue_candidate_rows(task: tuple[str, sim.Scenario, sim.SimulationConfig]) -> list[dict[str, Any]]:
    split, scenario, config = task
    candidates = sim.candidate_features(scenario, config)
    max_gap = max(
        sim.floor_distance(config.bottom_floor, scenario.robot_origin),
        sim.floor_distance(config.top_floor, scenario.robot_origin),
        1,
    )
    trip_gap = max(1, len(config.floor_levels) - 1)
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
        car_rank_gap = sim.floor_rank(candidate.initial_car_floor) - sim.floor_rank(
            scenario.robot_origin
        )
        approach_product = car_rank_gap * scenario.robot_direction
        direction_alignment = int(
            candidate.initial_car_direction == scenario.robot_direction
        )
        correct_side = int(approach_product <= 0)
        rows.append(
            {
                "split": split,
                "scenario_id": scenario.scenario_id,
                "scenario_seed": scenario.seed,
                "scenario_hash": sim.scenario_hash(scenario),
                "load_level": scenario.load_level,
                "traffic_regime": scenario.traffic_regime,
                "robot_origin": scenario.robot_origin,
                "robot_destination": scenario.robot_destination,
                "robot_direction": scenario.robot_direction,
                "candidate_elevator": candidate.elevator_id,
                "door_distance_norm": candidate.door_distance / maximum_door_distance,
                "visible_queue_length": candidate.queue_length,
                "car_signed_offset_norm": car_rank_gap / max_gap,
                "car_floor_distance_norm": candidate.car_floor_distance / max_gap,
                "car_direction": candidate.initial_car_direction,
                "direction_alignment": direction_alignment,
                "correct_approach_side": correct_side,
                "robot_trip_distance_norm": sim.floor_distance(
                    scenario.robot_origin, scenario.robot_destination
                )
                / trip_gap,
                "formula_movement_cost": candidate.move_cost,
                "formula_occupancy_cost": candidate.social_cost,
                "formula_context_cost": candidate.future_cost,
                "formula_total_cost": candidate.formula_cost,
                "realized_total_trip_time": float(outcome["total_trip_time"]),
                "realized_social_exposure": float(
                    outcome["social_exposure_until_boarding"]
                ),
                "realized_wait_after_join": float(outcome["wait_after_join"]),
                "realized_ride_time": float(outcome["ride_time"]),
                "completed": bool(outcome["completed"]),
            }
        )
    return rows


def generate_queue_counterfactuals(
    output_path: Path,
    split_info: dict[str, Any],
    workers: int,
    force: bool,
) -> pd.DataFrame:
    if output_path.exists() and not force:
        return pd.read_csv(output_path)
    config = sim.SimulationConfig()
    specifications = [
        (
            "development",
            1,
            int(split_info["queue_development_scenario_count"]),
            int(split_info["queue_development_seed_stream"]),
        ),
        (
            "selection",
            int(split_info["queue_development_scenario_count"]) + 1,
            int(split_info["queue_selection_scenario_count"]),
            int(split_info["queue_selection_seed_stream"]),
        ),
        (
            "test",
            int(split_info["queue_development_scenario_count"])
            + int(split_info["queue_selection_scenario_count"])
            + 1,
            int(split_info["queue_test_scenario_count"]),
            int(split_info["queue_test_seed_stream"]),
        ),
    ]
    tasks: list[tuple[str, sim.Scenario, sim.SimulationConfig]] = []
    generated: dict[str, list[sim.Scenario]] = {}
    for split, start, count, seed in specifications:
        scenarios = sim.generate_stratified_scenarios(start, count, seed, config)
        generated[split] = scenarios
        tasks.extend((split, scenario, config) for scenario in scenarios)
    expected_hashes = {
        "development": split_info.get("queue_development_hashes", []),
        "selection": split_info.get("queue_selection_hashes", []),
        "test": split_info.get("queue_test_hashes", []),
    }
    for split, scenarios in generated.items():
        expected = expected_hashes[split]
        if expected:
            actual = [sim.scenario_hash(scenario) for scenario in scenarios]
            if actual != expected:
                raise RuntimeError(f"{split} scenario hashes differ from the locked split")
    rows: list[dict[str, Any]] = []
    if workers <= 1:
        for task in tasks:
            rows.extend(_queue_candidate_rows(task))
    else:
        with ProcessPoolExecutor(max_workers=workers) as executor:
            for result in executor.map(_queue_candidate_rows, tasks, chunksize=2):
                rows.extend(result)
    frame = pd.DataFrame(rows).sort_values(
        ["split", "scenario_id", "candidate_elevator"]
    )
    frame.to_csv(output_path, index=False)
    return frame


def estimator_grid(scene: str) -> dict[str, list[dict[str, Any]]]:
    # Compact grids are deliberate: only 360 queue scenes and 31 independent
    # station geometry groups are available before final testing.
    return {
        "ridge": [{"alpha": value} for value in (0.01, 0.1, 1.0, 10.0, 100.0)],
        "random_forest": [
            {"max_depth": depth, "min_samples_leaf": leaf}
            for depth in (4, 8, None)
            for leaf in (3, 8)
        ],
        "hist_gradient_boosting": [
            {"learning_rate": rate, "max_leaf_nodes": leaves, "l2_regularization": l2}
            for rate in (0.03, 0.08)
            for leaves in (7, 15)
            for l2 in (0.0, 1.0)
        ],
        "mlp": [
            {"hidden_layer_sizes": layers, "alpha": alpha}
            for layers in ((16,), (32, 16))
            for alpha in (0.001, 0.01)
        ],
        "pairwise_ltr": [{"C": value} for value in (0.01, 0.1, 1.0, 10.0)],
    }


def build_estimator(method: str, params: dict[str, Any], seed: int) -> Any:
    if method == "ridge":
        return Pipeline(
            [("scale", StandardScaler()), ("model", Ridge(alpha=params["alpha"]))]
        )
    if method == "random_forest":
        return RandomForestRegressor(
            n_estimators=400,
            max_depth=params["max_depth"],
            min_samples_leaf=params["min_samples_leaf"],
            max_features=0.8,
            random_state=seed,
            n_jobs=-1,
        )
    if method == "hist_gradient_boosting":
        return HistGradientBoostingRegressor(
            learning_rate=params["learning_rate"],
            max_leaf_nodes=params["max_leaf_nodes"],
            l2_regularization=params["l2_regularization"],
            max_iter=300,
            random_state=seed,
        )
    if method == "mlp":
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
    if method == "pairwise_ltr":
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
    raise ValueError(method)


def pairwise_training_data(
    frame: pd.DataFrame,
    features: list[str],
    target: str,
    higher_is_better: bool,
) -> tuple[np.ndarray, np.ndarray]:
    differences: list[np.ndarray] = []
    labels: list[int] = []
    for _, group in frame.groupby("scenario_id", sort=False):
        x = group[features].to_numpy(dtype=float)
        y = group[target].to_numpy(dtype=float)
        for first in range(len(group)):
            for second in range(first + 1, len(group)):
                gap = y[first] - y[second]
                if abs(gap) <= EPS:
                    continue
                first_better = gap > 0 if higher_is_better else gap < 0
                diff = x[first] - x[second]
                differences.extend([diff, -diff])
                labels.extend([int(first_better), int(not first_better)])
    return np.asarray(differences, dtype=float), np.asarray(labels, dtype=int)


def fit_method(
    method: str,
    params: dict[str, Any],
    frame: pd.DataFrame,
    features: list[str],
    target: str,
    higher_is_better: bool,
    seed: int,
) -> Any:
    estimator = build_estimator(method, params, seed)
    if method == "pairwise_ltr":
        x, y = pairwise_training_data(frame, features, target, higher_is_better)
    else:
        x = frame[features].to_numpy(dtype=float)
        y = frame[target].to_numpy(dtype=float)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        estimator.fit(x, y)
    return estimator


def predict_scores(
    model: Any, method: str, frame: pd.DataFrame, features: list[str]
) -> np.ndarray:
    x = frame[features].to_numpy(dtype=float)
    if method == "pairwise_ltr":
        return np.asarray(model.decision_function(x), dtype=float)
    return np.asarray(model.predict(x), dtype=float)


def deterministic_choice(
    group: pd.DataFrame, score_column: str, minimize: bool, seed_offset: int = 0
) -> pd.Series:
    scores = group[score_column].to_numpy(dtype=float)
    optimum = scores.min() if minimize else scores.max()
    tied = np.flatnonzero(np.isclose(scores, optimum, atol=1e-10, rtol=1e-10))
    scenario_seed = int(group["scenario_seed"].iloc[0]) if "scenario_seed" in group else int(
        abs(hash(str(group["scenario_id"].iloc[0]))) % (2**31 - 1)
    )
    rng = np.random.default_rng(scenario_seed + 32452843 + seed_offset)
    return group.iloc[int(tied[int(rng.integers(0, len(tied)))])]


def queue_selected_rows(
    frame: pd.DataFrame, scores: np.ndarray, minimize: bool, method: str
) -> pd.DataFrame:
    scored = frame.copy()
    scored["prediction"] = scores
    selected = [
        deterministic_choice(group, "prediction", minimize)
        for _, group in scored.groupby("scenario_id", sort=False)
    ]
    output = pd.DataFrame(selected).reset_index(drop=True)
    output["method_key"] = method
    output["method"] = METHOD_LABELS[method]
    oracle = frame.groupby("scenario_id")["realized_total_trip_time"].min()
    output["oracle_trip_time"] = output["scenario_id"].map(oracle)
    output["trip_time_regret"] = (
        output["realized_total_trip_time"] - output["oracle_trip_time"]
    )
    output["oracle_choice"] = output["trip_time_regret"] <= 1e-10
    return output


def tune_queue_models(
    queue: pd.DataFrame, output_dir: Path
) -> tuple[dict[str, Any], pd.DataFrame, pd.DataFrame]:
    development = queue[queue.split == "development"].copy()
    selection = queue[queue.split == "selection"].copy()
    combined = queue[queue.split.isin(["development", "selection"])].copy()
    test = queue[queue.split == "test"].copy()
    records: list[dict[str, Any]] = []
    final_models: dict[str, Any] = {}
    test_selected: list[pd.DataFrame] = []
    for method, grid in estimator_grid("queue").items():
        for index, params in enumerate(grid):
            model = fit_method(
                method,
                params,
                development,
                QUEUE_FEATURES,
                "realized_total_trip_time",
                False,
                SEED + index,
            )
            score = predict_scores(model, method, selection, QUEUE_FEATURES)
            chosen = queue_selected_rows(
                selection, score, minimize=(method != "pairwise_ltr"), method=method
            )
            records.append(
                {
                    "method_key": method,
                    "method": METHOD_LABELS[method],
                    "parameters": json.dumps(jsonable(params), sort_keys=True),
                    "selection_mean_trip_time": chosen.realized_total_trip_time.mean(),
                    "selection_mean_regret": chosen.trip_time_regret.mean(),
                    "selection_oracle_choice_accuracy": chosen.oracle_choice.mean(),
                    "candidate_mae": (
                        mean_absolute_error(
                            selection.realized_total_trip_time.to_numpy(), score
                        )
                        if method != "pairwise_ltr"
                        else np.nan
                    ),
                }
            )
        method_rows = pd.DataFrame(records)
        best_row = method_rows[method_rows.method_key == method].sort_values(
            ["selection_mean_trip_time", "selection_mean_regret", "parameters"]
        ).iloc[0]
        best_params = json.loads(best_row.parameters)
        if isinstance(best_params.get("hidden_layer_sizes"), list):
            best_params["hidden_layer_sizes"] = tuple(best_params["hidden_layer_sizes"])
        final = fit_method(
            method,
            best_params,
            combined,
            QUEUE_FEATURES,
            "realized_total_trip_time",
            False,
            SEED + 900,
        )
        final_models[method] = final
        predictions = predict_scores(final, method, test, QUEUE_FEATURES)
        chosen = queue_selected_rows(
            test, predictions, minimize=(method != "pairwise_ltr"), method=method
        )
        chosen["candidate_prediction_mae"] = (
            mean_absolute_error(test.realized_total_trip_time, predictions)
            if method != "pairwise_ltr"
            else np.nan
        )
        test_selected.append(chosen)
        joblib.dump(final, output_dir / "models" / f"queue_{method}.joblib")
    selection_table = pd.DataFrame(records)
    selection_table["selected"] = False
    for method in estimator_grid("queue"):
        local = selection_table[selection_table.method_key == method].sort_values(
            ["selection_mean_trip_time", "selection_mean_regret", "parameters"]
        )
        selection_table.loc[local.index[0], "selected"] = True
    return final_models, selection_table, pd.concat(test_selected, ignore_index=True)


def queue_reference_selections(test: pd.DataFrame) -> pd.DataFrame:
    outputs: list[pd.DataFrame] = []
    for method, column in (
        ("ours", "formula_total_cost"),
        ("shortest_queue", "visible_queue_length"),
        ("nearest_car_floor", "car_floor_distance_norm"),
        ("oracle", "realized_total_trip_time"),
    ):
        outputs.append(
            queue_selected_rows(test, test[column].to_numpy(), True, method)
        )
    random_rows: list[pd.DataFrame] = []
    for replicate in range(20):
        chosen: list[pd.Series] = []
        for _, group in test.groupby("scenario_id", sort=False):
            seed = int(group.scenario_seed.iloc[0]) + 99173 + replicate * 1000003
            rng = np.random.default_rng(seed)
            chosen.append(group.iloc[int(rng.integers(0, len(group)))])
        frame = pd.DataFrame(chosen).reset_index(drop=True)
        frame["random_replicate"] = replicate
        random_rows.append(frame)
    random_all = pd.concat(random_rows, ignore_index=True)
    aggregate_columns = {
        "realized_total_trip_time": "mean",
        "realized_social_exposure": "mean",
        "completed": "mean",
    }
    random_mean = random_all.groupby("scenario_id", as_index=False).agg(aggregate_columns)
    metadata = test.groupby("scenario_id", as_index=False).first()[
        ["scenario_id", "scenario_seed", "split", "load_level", "traffic_regime"]
    ]
    random_mean = metadata.merge(random_mean, on="scenario_id")
    oracle = test.groupby("scenario_id")["realized_total_trip_time"].min()
    random_mean["oracle_trip_time"] = random_mean.scenario_id.map(oracle)
    random_mean["trip_time_regret"] = (
        random_mean.realized_total_trip_time - random_mean.oracle_trip_time
    )
    random_mean["oracle_choice"] = np.nan
    random_mean["method_key"] = "random_20"
    random_mean["method"] = METHOD_LABELS["random_20"]
    outputs.append(random_mean)
    return pd.concat(outputs, ignore_index=True, sort=False)


def summarize_queue(selected: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for key, group in selected.groupby("method_key", sort=False):
        rows.append(
            {
                "scene": "queue",
                "method_key": key,
                "method": group.method.iloc[0],
                "mean_total_trip_time": group.realized_total_trip_time.mean(),
                "p95_total_trip_time": group.realized_total_trip_time.quantile(0.95),
                "mean_social_exposure": group.realized_social_exposure.mean(),
                "completion_rate": group.completed.mean(),
                "mean_oracle_regret": group.trip_time_regret.mean(),
                "oracle_choice_accuracy": group.oracle_choice.mean(),
                "candidate_prediction_mae": group.get(
                    "candidate_prediction_mae", pd.Series(dtype=float)
                ).mean(),
                "test_scenarios": group.scenario_id.nunique(),
            }
        )
    return pd.DataFrame(rows).sort_values("mean_total_trip_time")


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


def queue_paired_comparisons(
    selected: pd.DataFrame, replicates: int
) -> pd.DataFrame:
    ours = selected[selected.method_key == "ours"].set_index("scenario_id")
    rows = []
    for key, group in selected.groupby("method_key", sort=False):
        if key == "ours":
            continue
        local = group.set_index("scenario_id").loc[ours.index]
        delta = (
            local.realized_total_trip_time - ours.realized_total_trip_time
        ).to_numpy()
        mean, low, high = paired_bootstrap(delta, replicates, SEED + len(rows))
        rows.append(
            {
                "method_key": key,
                "method": group.method.iloc[0],
                "delta_trip_time_vs_ours": mean,
                "ci_low": low,
                "ci_high": high,
            }
        )
    return pd.DataFrame(rows).sort_values("delta_trip_time_vs_ours")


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


def station_scenario_metrics(frame: pd.DataFrame, scores: np.ndarray) -> pd.DataFrame:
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
        chosen = np.isclose(local_scores, local_scores.max(), atol=1e-10, rtol=1e-10)
        best = np.isclose(relevance, relevance.max(), atol=1e-10, rtol=1e-10)
        selected_popularity = float(relevance[chosen].mean())
        pair_correct = 0.0
        pair_total = 0.0
        for first in range(len(group)):
            for second in range(first + 1, len(group)):
                relevance_gap = relevance[first] - relevance[second]
                if abs(relevance_gap) <= EPS:
                    continue
                score_gap = local_scores[first] - local_scores[second]
                weight = abs(relevance_gap)
                pair_total += weight
                if abs(score_gap) <= EPS:
                    pair_correct += 0.5 * weight
                elif np.sign(score_gap) == np.sign(relevance_gap):
                    pair_correct += weight
        rows.append(
            {
                "scenario_id": scenario_id,
                "geometry_group": int(group.geometry_group.iloc[0]),
                "grid_size": str(group.grid_size.iloc[0]),
                "ndcg_at_3": ndcg,
                "choice_regret": float(relevance.max() - selected_popularity),
                "top1_accuracy": float(np.sum(chosen & best) / np.sum(chosen)),
                "weighted_pairwise_accuracy": pair_correct / pair_total
                if pair_total > EPS
                else 1.0,
            }
        )
    return pd.DataFrame(rows)


def station_cv_score(
    frame: pd.DataFrame, method: str, params: dict[str, Any]
) -> tuple[float, float]:
    groups = frame.geometry_group.to_numpy()
    splitter = GroupKFold(n_splits=5)
    metrics = []
    for fold, (train_idx, validation_idx) in enumerate(
        splitter.split(frame, groups=groups)
    ):
        train = frame.iloc[train_idx]
        validation = frame.iloc[validation_idx]
        model = fit_method(
            method,
            params,
            train,
            STATION_FEATURES,
            "survey_share",
            True,
            SEED + fold,
        )
        score = predict_scores(model, method, validation, STATION_FEATURES)
        fold_metrics = station_scenario_metrics(validation, score)
        metrics.append(fold_metrics)
    all_metrics = pd.concat(metrics, ignore_index=True)
    return float(all_metrics.ndcg_at_3.mean()), float(all_metrics.choice_regret.mean())


def tune_station_models(
    station: pd.DataFrame,
    development_groups: list[int],
    test_groups: list[int],
    output_dir: Path,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    development = station[station.geometry_group.isin(development_groups)].copy()
    test = station[station.geometry_group.isin(test_groups)].copy()
    records = []
    final_metrics = []
    models = {}
    for method, grid in estimator_grid("station").items():
        for params in grid:
            ndcg, regret = station_cv_score(development, method, params)
            records.append(
                {
                    "method_key": method,
                    "method": STATION_METHOD_LABELS[method],
                    "parameters": json.dumps(jsonable(params), sort_keys=True),
                    "development_group_cv_ndcg_at_3": ndcg,
                    "development_group_cv_choice_regret": regret,
                }
            )
        table = pd.DataFrame(records)
        best = table[table.method_key == method].sort_values(
            [
                "development_group_cv_ndcg_at_3",
                "development_group_cv_choice_regret",
            ],
            ascending=[False, True],
        ).iloc[0]
        params = json.loads(best.parameters)
        if isinstance(params.get("hidden_layer_sizes"), list):
            params["hidden_layer_sizes"] = tuple(params["hidden_layer_sizes"])
        model = fit_method(
            method,
            params,
            development,
            STATION_FEATURES,
            "survey_share",
            True,
            SEED + 1900,
        )
        models[method] = model
        scores = predict_scores(model, method, test, STATION_FEATURES)
        metrics = station_scenario_metrics(test, scores)
        metrics["method_key"] = method
        metrics["method"] = STATION_METHOD_LABELS[method]
        final_metrics.append(metrics)
        joblib.dump(model, output_dir / "models" / f"station_{method}.joblib")
    ours_scores = (
        test[["move_utility", "occupancy_utility", "context_utility"]]
        .to_numpy(dtype=float)
        @ np.asarray([0.2, 0.7, 0.1])
    )
    ours = station_scenario_metrics(test, ours_scores)
    ours["method_key"] = "ours"
    ours["method"] = STATION_METHOD_LABELS["ours"]
    final_metrics.append(ours)
    selection = pd.DataFrame(records)
    selection["selected"] = False
    for method in estimator_grid("station"):
        local = selection[selection.method_key == method].sort_values(
            [
                "development_group_cv_ndcg_at_3",
                "development_group_cv_choice_regret",
            ],
            ascending=[False, True],
        )
        selection.loc[local.index[0], "selected"] = True
    return selection, pd.concat(final_metrics, ignore_index=True), models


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


def station_paired_comparisons(
    metrics: pd.DataFrame, replicates: int
) -> pd.DataFrame:
    group_means = (
        metrics.groupby(["method_key", "method", "geometry_group"], as_index=False)
        .agg(ndcg_at_3=("ndcg_at_3", "mean"))
    )
    ours = group_means[group_means.method_key == "ours"].set_index("geometry_group")
    rows = []
    for key, group in group_means.groupby("method_key", sort=False):
        if key == "ours":
            continue
        local = group.set_index("geometry_group").loc[ours.index]
        delta = (local.ndcg_at_3 - ours.ndcg_at_3).to_numpy()
        mean, low, high = paired_bootstrap(delta, replicates, SEED + 3000 + len(rows))
        rows.append(
            {
                "method_key": key,
                "method": group.method.iloc[0],
                "delta_ndcg_at_3_vs_ours": mean,
                "ci_low": low,
                "ci_high": high,
                "bootstrap_unit": "geometry_group",
            }
        )
    return pd.DataFrame(rows).sort_values("delta_ndcg_at_3_vs_ours", ascending=False)


def save_bar_figure(
    table: pd.DataFrame,
    value: str,
    title: str,
    ylabel: str,
    path: Path,
    ascending: bool,
) -> None:
    ordered = table.sort_values(value, ascending=ascending)
    fig, ax = plt.subplots(figsize=(10.2, 5.8))
    labels = ordered.method.tolist()
    values = ordered[value].to_numpy(dtype=float)
    colors = [COLORS.get(key, "#777777") for key in ordered.method_key]
    bars = ax.barh(np.arange(len(ordered)), values, color=colors)
    ax.set_yticks(np.arange(len(ordered)), labels)
    ax.set_xlabel(ylabel)
    ax.set_title(title)
    ax.grid(axis="x", alpha=0.25)
    span = max(values) - min(values)
    for bar, number in zip(bars, values):
        ax.text(
            number + max(span * 0.015, abs(number) * 0.003),
            bar.get_y() + bar.get_height() / 2,
            f"{number:.3f}",
            va="center",
            fontsize=9,
        )
    fig.tight_layout()
    fig.savefig(path.with_suffix(".png"), dpi=220, bbox_inches="tight")
    fig.savefig(path.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)


def save_interval_figure(table: pd.DataFrame, path: Path) -> None:
    ordered = table.sort_values("delta_trip_time_vs_ours")
    values = ordered.delta_trip_time_vs_ours.to_numpy(dtype=float)
    lower = values - ordered.ci_low.to_numpy(dtype=float)
    upper = ordered.ci_high.to_numpy(dtype=float) - values
    fig, ax = plt.subplots(figsize=(9.8, 5.4))
    y = np.arange(len(ordered))
    ax.errorbar(values, y, xerr=[lower, upper], fmt="o", color="#333333", capsize=4)
    ax.axvline(0, color="#0072B2", linestyle="--", linewidth=1.5)
    ax.set_yticks(y, [METHOD_LABELS.get(key, key) for key in ordered.method_key])
    ax.set_xlabel("Paired trip-time difference vs Ours (s; lower favors baseline)")
    ax.set_title("Queue learning baselines: paired 95% bootstrap intervals")
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    fig.savefig(path.with_suffix(".png"), dpi=220, bbox_inches="tight")
    fig.savefig(path.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)


def save_prediction_figure(
    model: Any, method: str, test: pd.DataFrame, path: Path
) -> None:
    predicted = predict_scores(model, method, test, QUEUE_FEATURES)
    actual = test.realized_total_trip_time.to_numpy(dtype=float)
    fig, ax = plt.subplots(figsize=(6.2, 5.8))
    ax.scatter(actual, predicted, s=16, alpha=0.45, color=COLORS[method])
    low = min(actual.min(), predicted.min())
    high = max(actual.max(), predicted.max())
    ax.plot([low, high], [low, high], "--", color="#333333", linewidth=1)
    ax.set_xlabel("Realized candidate trip time (s)")
    ax.set_ylabel("Predicted candidate trip time (s)")
    ax.set_title(f"Held-out candidate predictions: {METHOD_LABELS[method]}")
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(path.with_suffix(".png"), dpi=220, bbox_inches="tight")
    fig.savefig(path.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)


def save_feature_importance(
    model: Any, test: pd.DataFrame, path: Path
) -> pd.DataFrame:
    result = permutation_importance(
        model,
        test[QUEUE_FEATURES].to_numpy(dtype=float),
        test.realized_total_trip_time.to_numpy(dtype=float),
        scoring="neg_mean_absolute_error",
        n_repeats=30,
        random_state=SEED,
        n_jobs=-1,
    )
    table = pd.DataFrame(
        {
            "feature": QUEUE_FEATURES,
            "importance_mean": result.importances_mean,
            "importance_std": result.importances_std,
        }
    ).sort_values("importance_mean")
    fig, ax = plt.subplots(figsize=(8.6, 6.0))
    ax.barh(
        np.arange(len(table)),
        table.importance_mean,
        xerr=table.importance_std,
        color=COLORS["random_forest"],
        alpha=0.85,
    )
    ax.set_yticks(np.arange(len(table)), table.feature)
    ax.set_xlabel("Increase in candidate MAE after permutation (s)")
    ax.set_title("Random Forest observable-feature importance")
    ax.grid(axis="x", alpha=0.25)
    fig.tight_layout()
    fig.savefig(path.with_suffix(".png"), dpi=220, bbox_inches="tight")
    fig.savefig(path.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)
    return table


def markdown_table(frame: pd.DataFrame, columns: list[str], decimals: int = 3) -> str:
    output = frame[columns].copy()
    for column in output.select_dtypes(include=[np.number]).columns:
        output[column] = output[column].map(
            lambda value: "" if pd.isna(value) else f"{value:.{decimals}f}"
        )
    return output.to_markdown(index=False)


def write_report(
    output_dir: Path,
    queue_summary: pd.DataFrame,
    queue_pairs: pd.DataFrame,
    queue_selection: pd.DataFrame,
    station_summary: pd.DataFrame,
    station_pairs: pd.DataFrame,
    station_selection: pd.DataFrame,
) -> None:
    selected_queue = queue_selection[queue_selection.selected]
    selected_station = station_selection[station_selection.selected]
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
    queue_pair_table = markdown_table(
        queue_pairs,
        ["method", "delta_trip_time_vs_ours", "ci_low", "ci_high"],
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
        decimals=4,
    )
    station_pair_table = markdown_table(
        station_pairs,
        ["method", "delta_ndcg_at_3_vs_ours", "ci_low", "ci_high"],
        decimals=4,
    )
    report = f"""# 相同可观察信息下的学习式基线实验

## 1. 实验目的

本实验检验统一三项公式是否只是因为缺少强学习基线而显得有效。所有可部署方法在决策时使用相同的一帧可观察信息；学习模型只在离线训练阶段看到结果标签。

排队输入只含门距、门外可见总排队人数、显示楼层与方向、机器人目标方向，以及由这些量计算的三个公式项。模型**不读取**乘客目的楼层、同方向排队人数、未来乘客、轿厢载重、内部按钮、调度计划或真实未来耗时。站位输入只含地图几何、已占位置、门／按钮位置和三个公式项。

## 2. 数据隔离与训练协议

- 排队：180 个开发场景训练，另 180 个独立场景选超参数，201 个锁定场景只作最终测试；每场三部电梯都离线运行一次，形成反事实耗时标签。
- 站位：31 个几何组用于 5 折 GroupKFold 选超参数，7 个完整留出几何组（14 个场景）只作最终测试。相同几何组不会跨训练与测试。
- Random Forest、梯度提升树、MLP 和 Ridge 直接预测候选结果；成对线性 LTR 学习两个候选谁更优。
- 梯度提升采用 scikit-learn HistGradientBoosting；它承担与 XGBoost 相同的树提升基线角色，但不引入额外软件依赖。
- 全信息 Oracle 仅是不可部署下界，不属于学习模型。

开发／选择阶段最终锁定的超参数见 `queue_model_selection.csv` 和 `station_model_selection.csv`。被选配置为：

```json
{json.dumps({'queue': {row.method_key: json.loads(row.parameters) for _, row in selected_queue.iterrows()}, 'station': {row.method_key: json.loads(row.parameters) for _, row in selected_station.iterrows()}}, ensure_ascii=False, indent=2)}
```

## 3. 排队场景结果

主指标是机器人释放至抵达目标楼层的总耗时。Oracle regret 是相对于同一场景三候选真实最小耗时的差；Oracle choice accuracy 是实际选中最优门的比例。

{queue_table}

配对差值定义为“基线减 Ours”，小于 0 表示基线更快；置信区间以 201 个独立物理场景为重采样单位：

{queue_pair_table}

![排队平均耗时](figures/figure_1_queue_mean_trip_time.png)

![排队配对区间](figures/figure_2_queue_paired_intervals.png)

![最佳树模型预测](figures/figure_3_queue_prediction_scatter.png)

![可观察特征重要性](figures/figure_4_queue_feature_importance.png)

## 4. 站位场景结果

NDCG@3 衡量整条候选排序与问卷偏好的符合度，Top-1 accuracy 衡量首选位置是否命中问卷最受欢迎位置，choice regret 衡量所选位置损失的问卷选择份额。

{station_table}

配对 NDCG 差值定义为“学习基线减 Ours”。由于只有 7 个独立测试几何组，区间采用几何组聚类重采样，统计功效有限：

{station_pair_table}

![站位NDCG](figures/figure_5_station_ndcg.png)

![站位Top-1](figures/figure_6_station_top1.png)

## 5. 解释边界

学习模型的优势是能拟合非线性条件组合；其代价是需要反事实仿真或标注数据、可解释性较弱，并且可能学习当前仿真器的机制偏差。统一公式无需离线大数据、计算量小、每项有明确人机交互含义，因而即使某个学习模型在仿真耗时上更好，也不能直接替代真实机器人部署验证。

若学习基线优于公式，应将结论写成“统一公式提供可解释、无需调度接口的轻量策略，但不是当前仿真中的耗时最优预测器”；若公式持平或更好，则可主张其以更低模型复杂度达到相当性能。站位测试仅有 7 个独立几何组，不能据此宣称深度模型的一般优势或劣势。
"""
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "figures").mkdir(exist_ok=True)
    (args.output_dir / "models").mkdir(exist_ok=True)
    split_info = json.loads(args.split_file.read_text(encoding="utf-8"))
    queue_path = args.output_dir / "queue_candidate_counterfactuals.csv"
    queue = generate_queue_counterfactuals(
        queue_path,
        split_info,
        args.workers,
        args.force_counterfactuals,
    )
    print(f"Queue counterfactual table: {len(queue)} rows", flush=True)

    queue_models, queue_selection, queue_learning = tune_queue_models(
        queue, args.output_dir
    )
    test_queue = queue[queue.split == "test"].copy()
    queue_references = queue_reference_selections(test_queue)
    queue_selected = pd.concat([queue_learning, queue_references], ignore_index=True)
    queue_summary = summarize_queue(queue_selected)
    queue_pairs = queue_paired_comparisons(queue_selected, args.bootstrap)
    queue_selection.to_csv(args.output_dir / "queue_model_selection.csv", index=False)
    queue_selected.to_csv(args.output_dir / "queue_test_scenario_metrics.csv", index=False)
    queue_summary.to_csv(args.output_dir / "queue_test_evaluation.csv", index=False)
    queue_pairs.to_csv(args.output_dir / "queue_paired_comparisons.csv", index=False)

    station = pd.read_csv(args.station_data)
    station_selection, station_metrics, station_models = tune_station_models(
        station,
        [int(value) for value in split_info["station_development_geometry_groups"]],
        [int(value) for value in split_info["station_test_geometry_groups"]],
        args.output_dir,
    )
    station_summary = summarize_station(station_metrics)
    station_pairs = station_paired_comparisons(station_metrics, args.bootstrap)
    station_selection.to_csv(args.output_dir / "station_model_selection.csv", index=False)
    station_metrics.to_csv(args.output_dir / "station_test_scenario_metrics.csv", index=False)
    station_summary.to_csv(args.output_dir / "station_test_evaluation.csv", index=False)
    station_pairs.to_csv(args.output_dir / "station_paired_comparisons.csv", index=False)

    figures = args.output_dir / "figures"
    save_bar_figure(
        queue_summary,
        "mean_total_trip_time",
        "Queue selection under identical held-out scenes",
        "Mean robot trip time (s; lower is better)",
        figures / "figure_1_queue_mean_trip_time",
        ascending=False,
    )
    save_interval_figure(queue_pairs, figures / "figure_2_queue_paired_intervals")
    regressor_rows = queue_summary[
        queue_summary.method_key.isin(
            ["ridge", "random_forest", "hist_gradient_boosting", "mlp"]
        )
    ]
    best_regressor = regressor_rows.sort_values("mean_total_trip_time").method_key.iloc[0]
    save_prediction_figure(
        queue_models[best_regressor],
        best_regressor,
        test_queue,
        figures / "figure_3_queue_prediction_scatter",
    )
    importance = save_feature_importance(
        queue_models["random_forest"],
        test_queue,
        figures / "figure_4_queue_feature_importance",
    )
    importance.to_csv(args.output_dir / "queue_rf_permutation_importance.csv", index=False)
    save_bar_figure(
        station_summary,
        "ndcg_at_3",
        "Cabin-position ranking on held-out geometry groups",
        "NDCG@3 (higher is better)",
        figures / "figure_5_station_ndcg",
        ascending=True,
    )
    save_bar_figure(
        station_summary,
        "top1_accuracy",
        "Cabin-position top-choice accuracy",
        "Top-1 accuracy (higher is better)",
        figures / "figure_6_station_top1",
        ascending=True,
    )

    validation = {
        "queue_row_count": len(queue),
        "queue_scene_counts": queue.groupby("split").scenario_id.nunique().to_dict(),
        "queue_candidates_per_scene": sorted(
            queue.groupby(["split", "scenario_id"]).size().unique().tolist()
        ),
        "queue_feature_columns": QUEUE_FEATURES,
        "queue_forbidden_information_excluded": [
            "same_direction_queue_length",
            "future_passengers",
            "onboard_load",
            "registered_stops",
            "dispatch_schedule",
            "realized_future_time_at_inference",
        ],
        "station_feature_columns": STATION_FEATURES,
        "station_development_groups": split_info[
            "station_development_geometry_groups"
        ],
        "station_test_groups": split_info["station_test_geometry_groups"],
        "station_group_overlap": sorted(
            set(split_info["station_development_geometry_groups"])
            & set(split_info["station_test_geometry_groups"])
        ),
        "queue_ours_mean_trip_time": float(
            queue_summary.loc[
                queue_summary.method_key == "ours", "mean_total_trip_time"
            ].iloc[0]
        ),
        "expected_existing_ours_mean_trip_time": 82.36766169154229,
    }
    validation["queue_ours_matches_locked_v11"] = math.isclose(
        validation["queue_ours_mean_trip_time"],
        validation["expected_existing_ours_mean_trip_time"],
        abs_tol=1e-8,
    )
    if not validation["queue_ours_matches_locked_v11"]:
        raise RuntimeError("Recomputed Ours does not match the locked v11 result")
    if validation["station_group_overlap"]:
        raise RuntimeError("Station geometry groups leak across the split")
    (args.output_dir / "validation_checks.json").write_text(
        json.dumps(jsonable(validation), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    model_config = {
        "seed": SEED,
        "simulator_config": asdict(sim.SimulationConfig()),
        "queue_features": QUEUE_FEATURES,
        "station_features": STATION_FEATURES,
        "queue_selected_hyperparameters": {
            row.method_key: json.loads(row.parameters)
            for _, row in queue_selection[queue_selection.selected].iterrows()
        },
        "station_selected_hyperparameters": {
            row.method_key: json.loads(row.parameters)
            for _, row in station_selection[station_selection.selected].iterrows()
        },
    }
    (args.output_dir / "model_config.json").write_text(
        json.dumps(jsonable(model_config), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_report(
        args.output_dir,
        queue_summary,
        queue_pairs,
        queue_selection,
        station_summary,
        station_pairs,
        station_selection,
    )
    print(queue_summary.to_string(index=False), flush=True)
    print(station_summary.to_string(index=False), flush=True)
    print(f"Wrote {args.output_dir / 'REPORT.md'}", flush=True)


if __name__ == "__main__":
    main()
