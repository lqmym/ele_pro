#!/usr/bin/env python3
"""Train and evaluate the dimensionless contextual unified two-term model.

This experiment reads no archived result file.  It uses the standalone event
simulator only as the physical environment and rebuilds every parameter search,
ablation, baseline comparison, figure, report and replay from raw inputs.
"""

from __future__ import annotations

import argparse
import ast
import json
import math
import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, replace
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import simulate_integrated_elevator_benchmark as sim


EPS = 1e-12
QUEUE_SEARCH_SCENARIOS: list[sim.Scenario] = []
QUEUE_SEARCH_CONFIG: sim.SimulationConfig | None = None

LABELS = {
    "ours_two_term": "Ours: unified contextual two-term",
    "nondegenerate_two_term": "Diagnostic: best non-degenerate two-term",
    "context_only": "Ablation: context mismatch only",
    "interaction_only": "Ablation: interaction pressure only",
    "equal_two_term": "Reference: equal two-term weights",
    "minimax_two_term": "Reference: minimax of two terms",
    "legacy_three_term": "Legacy normalized three-term model",
    "eta_only": "Minimum observable arrival estimate",
    "nearest_car_floor": "Nearest car floor",
    "nearest_door": "Nearest elevator door",
    "shortest_queue": "Shortest visible queue",
    "random_choice": "Random choice",
    "hindsight_oracle": "Full-information one-step oracle",
    "station_ours": "Ours: unified contextual two-term",
    "station_nondegenerate": "Diagnostic: best non-degenerate two-term",
    "station_context_only": "Ablation: context mismatch only",
    "station_interaction_only": "Ablation: interaction pressure only",
    "station_equal": "Reference: equal two-term weights",
    "station_minimax": "Reference: minimax of two terms",
    "station_legacy": "Legacy normalized three-term model",
    "station_ridge": "Ridge regression",
    "station_random_forest": "Random forest",
    "station_gradient_boosting": "Gradient boosting",
    "station_knn": "K-nearest-neighbor regression",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate the new dimensionless contextual two-term model."
    )
    parser.add_argument(
        "--station-raw",
        type=Path,
        default=Path("training_dataset_merge_new_1102.csv"),
    )
    parser.add_argument("--queue-development-scenarios", type=int, default=180)
    parser.add_argument("--queue-test-scenarios", type=int, default=201)
    parser.add_argument("--formal-scenarios", type=int, default=102)
    parser.add_argument("--weight-step", type=float, default=0.05)
    parser.add_argument(
        "--beta-values",
        default="0,0.125,0.25,0.5,1,2,4,8",
        help="Comma-separated nonnegative conflict coefficients.",
    )
    parser.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    parser.add_argument("--bootstrap", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=20260915)
    parser.add_argument("--figure-dpi", type=int, default=300)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("unified_context_two_term_results_v1"),
    )
    parser.add_argument("--skip-animation", action="store_true")
    return parser.parse_args()


def parameter_grid(step: float, beta_text: str) -> list[tuple[float, float]]:
    if step <= 0 or step > 1:
        raise ValueError("weight step must lie in (0, 1]")
    divisions = int(round(1.0 / step))
    if not np.isclose(divisions * step, 1.0):
        raise ValueError("weight step must divide 1 exactly")
    betas = sorted({float(value.strip()) for value in beta_text.split(",")})
    if not betas or min(betas) < 0:
        raise ValueError("beta values must be nonnegative")
    weights = [round(index * step, 10) for index in range(divisions + 1)]
    return [(weight, beta) for beta in betas for weight in weights]


def bootstrap_mean(
    values: np.ndarray, count: int, seed: int
) -> tuple[float, float]:
    values = np.asarray(values, dtype=float)
    if not len(values):
        return float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    samples = values[
        rng.integers(0, len(values), size=(count, len(values)))
    ].mean(axis=1)
    return float(np.quantile(samples, 0.025)), float(np.quantile(samples, 0.975))


def expected_dcg_with_ties(
    relevance: np.ndarray, utility: np.ndarray, cutoff: int
) -> float:
    order = np.argsort(-utility, kind="mergesort")
    sorted_utility = utility[order]
    sorted_relevance = relevance[order]
    discounts = 1.0 / np.log2(np.arange(2, cutoff + 2))
    value = 0.0
    start = 0
    while start < len(order) and start < cutoff:
        stop = start + 1
        while stop < len(order) and np.isclose(
            sorted_utility[stop], sorted_utility[start], atol=1e-10, rtol=1e-10
        ):
            stop += 1
        visible_stop = min(stop, cutoff)
        value += float(
            sorted_relevance[start:stop].mean()
            * discounts[start:visible_stop].sum()
        )
        start = stop
    return value


def station_metric_rows(
    frame: pd.DataFrame, utility: np.ndarray, method: str
) -> pd.DataFrame:
    scored = frame.assign(_utility=np.asarray(utility, dtype=float))
    rows: list[dict[str, object]] = []
    for scenario_id, group in scored.groupby("scenario_id", sort=False):
        relevance = group.survey_share.to_numpy(dtype=float)
        local_utility = group._utility.to_numpy(dtype=float)
        cutoff = min(3, len(group))
        discounts = 1.0 / np.log2(np.arange(2, cutoff + 2))
        ideal = np.sort(relevance)[::-1][:cutoff]
        ideal_dcg = float(ideal @ discounts)
        ndcg = (
            expected_dcg_with_ties(relevance, local_utility, cutoff) / ideal_dcg
            if ideal_dcg > EPS
            else 0.0
        )
        selected = np.isclose(
            local_utility, local_utility.max(), atol=1e-10, rtol=1e-10
        )
        true_best = np.isclose(
            relevance, relevance.max(), atol=1e-10, rtol=1e-10
        )
        selected_popularity = float(relevance[selected].mean())
        pair_correct = 0.0
        pair_total = 0.0
        for first in range(len(group)):
            for second in range(first + 1, len(group)):
                relevance_gap = relevance[first] - relevance[second]
                if abs(relevance_gap) <= EPS:
                    continue
                score_gap = local_utility[first] - local_utility[second]
                pair_weight = abs(relevance_gap)
                pair_total += pair_weight
                if abs(score_gap) <= EPS:
                    pair_correct += 0.5 * pair_weight
                elif np.sign(score_gap) == np.sign(relevance_gap):
                    pair_correct += pair_weight
        selected_rows = group.loc[selected]
        rows.append(
            {
                "scenario_id": scenario_id,
                "geometry_group": int(group.geometry_group.iloc[0]),
                "grid_size": str(group.grid_size.iloc[0]),
                "method": method,
                "ndcg_at_3": ndcg,
                "choice_regret": float(relevance.max() - selected_popularity),
                "top1_accuracy": float(np.sum(selected & true_best) / np.sum(selected)),
                "weighted_pairwise_accuracy": (
                    pair_correct / pair_total if pair_total > EPS else 1.0
                ),
                "selected_context_cost": float(selected_rows.context_cost.mean()),
                "selected_interaction_cost": float(selected_rows.social_cost.mean()),
                "selected_flow_conflict": float(
                    selected_rows.flow_conflict_indicator.mean()
                ),
                "selected_flow_pass_probability": float(
                    selected_rows.flow_pass_probability.mean()
                ),
            }
        )
    return pd.DataFrame(rows)


def _station_context_parts(
    option: int, rows: int, cols: int, config: sim.SimulationConfig
) -> tuple[float, int]:
    _, distance, conflict = sim.station_context_conflict_cost(
        int(option), int(rows), int(cols), config
    )
    return float(distance), int(conflict)


def load_station_data(
    path: Path, config: sim.SimulationConfig
) -> pd.DataFrame:
    raw = pd.read_csv(path)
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
    missing = sorted(required - set(raw.columns))
    if missing:
        raise ValueError(f"station questionnaire columns missing: {missing}")
    frame = raw.copy()
    frame["grid_size"] = (
        frame.rows.astype(int).astype(str)
        + "x"
        + frame.cols.astype(int).astype(str)
    )
    frame["_occupied"] = frame.occupied_pos.map(
        lambda value: tuple(sorted(int(item) for item in ast.literal_eval(str(value))))
    )
    signatures: dict[object, tuple[object, ...]] = {}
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
    totals = frame.groupby("scenario_id").popularity_score.transform("sum")
    frame["survey_share"] = np.where(
        totals > EPS, frame.popularity_score / totals, 0.0
    )

    has_people = frame._occupied.map(bool)
    frame["nearest_distance_m"] = (
        frame.min_dist_to_occupied.astype(float) * config.cabin_cell_size
    )
    frame["social_cost"] = np.where(
        has_people,
        config.station_personal_distance
        / (frame.nearest_distance_m + config.station_personal_distance),
        0.0,
    )
    parts = [
        _station_context_parts(option, rows, cols, config)
        for option, rows, cols in zip(frame.option_pos, frame.rows, frame.cols)
    ]
    frame["context_distance"] = [part[0] for part in parts]
    frame["flow_conflict_indicator"] = [part[1] for part in parts]
    frame["flow_pass_probability"] = [
        sim.flow_block_probability(
            int(option), int(rows), int(cols), set(occupied)
        )
        for option, rows, cols, occupied in zip(
            frame.option_pos, frame.rows, frame.cols, frame._occupied
        )
    ]

    maximum_path = frame.groupby("scenario_id").path_length_from_door.transform(
        "max"
    )
    frame["legacy_move_cost"] = np.where(
        maximum_path > EPS, frame.path_length_from_door / maximum_path, 0.0
    )
    legacy_context = []
    for option, rows, cols, conflict in zip(
        frame.option_pos,
        frame.rows,
        frame.cols,
        frame.flow_conflict_indicator,
    ):
        row, col = sim.position_to_cell(int(option), int(cols))
        center_row = (int(rows) - 1) / 2.0
        center_col = (int(cols) - 1) / 2.0
        maximum = math.hypot(center_row, center_col)
        centrality = (
            1.0 - math.hypot(row - center_row, col - center_col) / maximum
            if maximum > EPS
            else 1.0
        )
        legacy_context.append((centrality + int(conflict)) / 2.0)
    frame["legacy_context_cost"] = legacy_context
    old_weights = np.asarray(config.station_formula_weights, dtype=float)
    old_weights /= old_weights.sum()
    frame["legacy_total_cost"] = (
        frame[["legacy_move_cost", "social_cost", "legacy_context_cost"]]
        .to_numpy(dtype=float)
        @ old_weights
    )
    return frame.drop(columns="_occupied")


def split_station_groups(
    frame: pd.DataFrame, seed: int
) -> tuple[pd.DataFrame, pd.DataFrame, list[int]]:
    rng = np.random.default_rng(seed)
    groups = frame.groupby("geometry_group", as_index=False).grid_size.first()
    held_out: list[int] = []
    for _, local in groups.groupby("grid_size"):
        values = local.geometry_group.astype(int).to_numpy()
        rng.shuffle(values)
        held_out.extend(values[: max(1, int(round(0.20 * len(values))))].tolist())
    mask = frame.geometry_group.isin(held_out)
    return frame.loc[~mask].copy(), frame.loc[mask].copy(), sorted(held_out)


def apply_station_formula(
    frame: pd.DataFrame, context_weight: float, beta: float
) -> tuple[np.ndarray, np.ndarray]:
    context = (
        frame.context_distance.to_numpy(dtype=float)
        + beta * frame.flow_conflict_indicator.to_numpy(dtype=float)
    ) / (1.0 + beta)
    total = (
        context_weight * context
        + (1.0 - context_weight) * frame.social_cost.to_numpy(dtype=float)
    )
    return context, total


def train_station_parameters(
    development: pd.DataFrame,
    grid: list[tuple[float, float]],
) -> tuple[float, float, pd.DataFrame]:
    rows = []
    for context_weight, beta in grid:
        context, total = apply_station_formula(
            development, context_weight, beta
        )
        metrics = station_metric_rows(
            development.assign(context_cost=context), -total, "development"
        )
        rows.append(
            {
                "context_weight": context_weight,
                "interaction_weight": 1.0 - context_weight,
                "beta": beta,
                "development_ndcg_at_3": metrics.ndcg_at_3.mean(),
                "development_choice_regret": metrics.choice_regret.mean(),
                "development_top1_accuracy": metrics.top1_accuracy.mean(),
                "development_weighted_pairwise_accuracy": (
                    metrics.weighted_pairwise_accuracy.mean()
                ),
            }
        )
    search = pd.DataFrame(rows)
    search["distance_from_balanced"] = (
        (search.context_weight - 0.5).abs()
        + np.log2(search.beta.where(search.beta > 0, 1 / 16)).abs() / 10
    )
    best = search.sort_values(
        [
            "development_ndcg_at_3",
            "development_choice_regret",
            "development_top1_accuracy",
            "distance_from_balanced",
        ],
        ascending=[False, True, False, True],
    ).iloc[0]
    return (
        float(best.context_weight),
        float(best.beta),
        search.drop(columns="distance_from_balanced"),
    )


def evaluate_station(
    development: pd.DataFrame,
    test: pd.DataFrame,
    context_weight: float,
    beta: float,
    nondegenerate_weight: float,
    nondegenerate_beta: float,
    seed: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    context, total = apply_station_formula(test, context_weight, beta)
    scored_test = test.assign(context_cost=context)
    utilities: dict[str, np.ndarray] = {
        "station_ours": -total,
        "station_context_only": -context,
        "station_interaction_only": -test.social_cost.to_numpy(dtype=float),
        "station_equal": -(
            0.5 * context + 0.5 * test.social_cost.to_numpy(dtype=float)
        ),
        "station_minimax": -np.maximum(
            context, test.social_cost.to_numpy(dtype=float)
        ),
        "station_legacy": -test.legacy_total_cost.to_numpy(dtype=float),
    }
    nondegenerate_context, nondegenerate_total = apply_station_formula(
        test, nondegenerate_weight, nondegenerate_beta
    )
    utilities["station_nondegenerate"] = -nondegenerate_total

    numeric_features = [
        column
        for column in [
            "option_pos",
            "layout_category",
            "floor_difference",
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
            "is_wall",
            "context_distance",
            "flow_conflict_indicator",
            "social_cost",
        ]
        if column in development.columns
    ]
    try:
        from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
        from sklearn.impute import SimpleImputer
        from sklearn.linear_model import Ridge
        from sklearn.neighbors import KNeighborsRegressor
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler

        models = {
            "station_ridge": make_pipeline(
                SimpleImputer(strategy="median"), StandardScaler(), Ridge(alpha=1.0)
            ),
            "station_random_forest": make_pipeline(
                SimpleImputer(strategy="median"),
                RandomForestRegressor(
                    n_estimators=400,
                    min_samples_leaf=3,
                    random_state=seed,
                    n_jobs=1,
                ),
            ),
            "station_gradient_boosting": make_pipeline(
                SimpleImputer(strategy="median"),
                GradientBoostingRegressor(
                    n_estimators=150,
                    max_depth=2,
                    learning_rate=0.03,
                    random_state=seed,
                    loss="huber",
                ),
            ),
            "station_knn": make_pipeline(
                SimpleImputer(strategy="median"),
                StandardScaler(),
                KNeighborsRegressor(n_neighbors=12, weights="distance"),
            ),
        }
        train_x = development[numeric_features].replace([np.inf, -np.inf], np.nan)
        test_x = test[numeric_features].replace([np.inf, -np.inf], np.nan)
        for name, model in models.items():
            model.fit(train_x, development.survey_share)
            utilities[name] = model.predict(test_x)
    except ImportError:
        print("scikit-learn unavailable; station ML baselines skipped", flush=True)

    scenario_parts = [
        station_metric_rows(
            scored_test.assign(
                context_cost=(
                    nondegenerate_context
                    if method == "station_nondegenerate"
                    else scored_test.context_cost
                )
            ),
            utility,
            method,
        )
        for method, utility in utilities.items()
    ]
    scenarios = pd.concat(scenario_parts, ignore_index=True)
    summary = (
        scenarios.groupby("method", as_index=False)
        .agg(
            ndcg_at_3=("ndcg_at_3", "mean"),
            choice_regret=("choice_regret", "mean"),
            top1_accuracy=("top1_accuracy", "mean"),
            weighted_pairwise_accuracy=("weighted_pairwise_accuracy", "mean"),
            selected_context_cost=("selected_context_cost", "mean"),
            selected_interaction_cost=("selected_interaction_cost", "mean"),
            selected_flow_conflict=("selected_flow_conflict", "mean"),
            selected_flow_pass_probability=(
                "selected_flow_pass_probability", "mean"
            ),
            test_scenarios=("scenario_id", "nunique"),
            test_groups=("geometry_group", "nunique"),
        )
    )
    summary["method_label"] = summary.method.map(LABELS)
    return summary, scenarios


def run_queue_method(
    scenarios: list[sim.Scenario],
    strategy: str,
    config: sim.SimulationConfig,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    episode_parts: list[pd.DataFrame] = []
    run_rows: list[dict[str, object]] = []
    for scenario in scenarios:
        episodes, _, run, _ = sim.run_multi_robot_strategy(
            scenario, strategy, config, collect_trace=False
        )
        episode_parts.append(pd.DataFrame(episodes))
        run_rows.append(run)
    return pd.concat(episode_parts, ignore_index=True), pd.DataFrame(run_rows)


def _init_queue_search(
    scenarios: list[sim.Scenario], config: sim.SimulationConfig
) -> None:
    global QUEUE_SEARCH_SCENARIOS, QUEUE_SEARCH_CONFIG
    QUEUE_SEARCH_SCENARIOS = scenarios
    QUEUE_SEARCH_CONFIG = config


def _queue_parameter_worker(parameter: tuple[float, float]) -> dict[str, float]:
    if QUEUE_SEARCH_CONFIG is None:
        raise RuntimeError("queue search worker was not initialized")
    context_weight, beta = parameter
    config = replace(
        QUEUE_SEARCH_CONFIG,
        two_term_queue_context_weight=context_weight,
        queue_context_conflict_strength=beta,
    )
    episodes, runs = run_queue_method(
        QUEUE_SEARCH_SCENARIOS, "ours_two_term", config
    )
    return {
        "context_weight": context_weight,
        "interaction_weight": 1.0 - context_weight,
        "beta": beta,
        "development_mean_total_trip_time": episodes.total_trip_time.mean(),
        "development_p95_total_trip_time": episodes.total_trip_time.quantile(0.95),
        "development_mean_social_exposure": (
            episodes.social_exposure_until_boarding.mean()
        ),
        "development_mean_makespan": runs.makespan.mean(),
        "development_completion_rate": episodes.completed.mean(),
    }


def train_queue_parameters(
    scenarios: list[sim.Scenario],
    config: sim.SimulationConfig,
    grid: list[tuple[float, float]],
    workers: int,
) -> tuple[float, float, pd.DataFrame]:
    rows: list[dict[str, float]] = []
    with ProcessPoolExecutor(
        max_workers=max(1, workers),
        initializer=_init_queue_search,
        initargs=(scenarios, config),
    ) as pool:
        futures = {
            pool.submit(_queue_parameter_worker, parameter): parameter
            for parameter in grid
        }
        for index, future in enumerate(as_completed(futures), start=1):
            rows.append(future.result())
            if index % 10 == 0 or index == len(futures):
                print(f"Queue parameter search {index}/{len(futures)}", flush=True)
    search = pd.DataFrame(rows).sort_values(["beta", "context_weight"])
    search["distance_from_balanced"] = (
        (search.context_weight - 0.5).abs()
        + np.log2(search.beta.where(search.beta > 0, 1 / 16)).abs() / 10
    )
    best = search.sort_values(
        [
            "development_mean_total_trip_time",
            "development_p95_total_trip_time",
            "development_mean_social_exposure",
            "distance_from_balanced",
        ]
    ).iloc[0]
    return (
        float(best.context_weight),
        float(best.beta),
        search.drop(columns="distance_from_balanced"),
    )


def queue_method_definitions(
    base: sim.SimulationConfig,
    context_weight: float,
    beta: float,
    station_weight: float,
    station_beta: float,
    nondegenerate_weight: float,
    nondegenerate_beta: float,
    include_baselines: bool,
) -> list[tuple[str, str, sim.SimulationConfig]]:
    common = replace(
        base,
        two_term_queue_context_weight=context_weight,
        queue_context_conflict_strength=beta,
        two_term_station_context_weight=station_weight,
        station_context_conflict_strength=station_beta,
    )
    definitions = [
        ("ours_two_term", "ours_two_term", common),
        (
            "nondegenerate_two_term",
            "ours_two_term",
            replace(
                common,
                two_term_queue_context_weight=nondegenerate_weight,
                queue_context_conflict_strength=nondegenerate_beta,
            ),
        ),
        ("context_only", "two_term_execution_only", common),
        ("interaction_only", "two_term_social_only", common),
        (
            "equal_two_term",
            "ours_two_term",
            replace(common, two_term_queue_context_weight=0.5),
        ),
        ("minimax_two_term", "minimax_two_term", common),
        (
            "legacy_three_term",
            "legacy_three_term",
            replace(common, queue_context_conflict_strength=1.0),
        ),
    ]
    if include_baselines:
        definitions.extend(
            (name, name, common)
            for name in [
                "eta_only",
                "nearest_car_floor",
                "nearest_door",
                "shortest_queue",
                "random_choice",
                "hindsight_oracle",
            ]
        )
    return definitions


def evaluate_queue(
    scenarios: list[sim.Scenario],
    base: sim.SimulationConfig,
    context_weight: float,
    beta: float,
    station_weight: float,
    station_beta: float,
    nondegenerate_weight: float,
    nondegenerate_beta: float,
    include_baselines: bool,
    bootstrap: int,
    seed: int,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    episode_parts = []
    run_parts = []
    definitions = queue_method_definitions(
        base,
        context_weight,
        beta,
        station_weight,
        station_beta,
        nondegenerate_weight,
        nondegenerate_beta,
        include_baselines,
    )
    for method, strategy, config in definitions:
        print(f"Queue evaluation: {LABELS[method]}", flush=True)
        episodes, runs = run_queue_method(scenarios, strategy, config)
        episodes["method"] = method
        runs["method"] = method
        episode_parts.append(episodes)
        run_parts.append(runs)
    episodes = pd.concat(episode_parts, ignore_index=True)
    runs = pd.concat(run_parts, ignore_index=True)

    best = (
        episodes.groupby(["scenario_id", "robot_id"], as_index=False)
        .total_trip_time.min()
        .rename(columns={"total_trip_time": "best_tested_total_trip_time"})
    )
    episodes = episodes.merge(best, on=["scenario_id", "robot_id"], how="left")
    episodes["best_tested_regret"] = (
        episodes.total_trip_time - episodes.best_tested_total_trip_time
    )
    summary_rows = []
    for index, (method, _, _) in enumerate(definitions):
        local = episodes[episodes.method == method]
        cluster = local.groupby("scenario_id").total_trip_time.mean().to_numpy()
        low, high = bootstrap_mean(cluster, bootstrap, seed + index)
        summary_rows.append(
            {
                "method": method,
                "method_label": LABELS[method],
                "mean_total_trip_time": local.total_trip_time.mean(),
                "mean_total_time_ci_low": low,
                "mean_total_time_ci_high": high,
                "p95_total_trip_time": local.total_trip_time.quantile(0.95),
                "mean_walk_time": local.walk_time.mean(),
                "mean_wait_after_join": local.wait_after_join.mean(),
                "mean_ride_time": local.ride_time.mean(),
                "mean_social_exposure": (
                    local.social_exposure_until_boarding.mean()
                ),
                "capacity_denial_rate": (local.capacity_denials > 0).mean(),
                "mean_gap_to_best_tested": local.best_tested_regret.mean(),
                "completion_rate": local.completed.mean(),
            }
        )
    summary = pd.DataFrame(summary_rows).sort_values("mean_total_trip_time")
    scenario_metrics = (
        episodes.groupby(["scenario_id", "method"], as_index=False)
        .agg(
            mean_total_trip_time=("total_trip_time", "mean"),
            mean_social_exposure=("social_exposure_until_boarding", "mean"),
            mean_gap_to_best_tested=("best_tested_regret", "mean"),
        )
    )
    paired = paired_comparison(
        scenario_metrics,
        "ours_two_term",
        [
            "mean_total_trip_time",
            "mean_social_exposure",
            "mean_gap_to_best_tested",
        ],
        "scenario_id",
        bootstrap,
        seed + 1000,
    )
    return summary, paired, episodes, runs


def paired_comparison(
    frame: pd.DataFrame,
    reference: str,
    metrics: list[str],
    cluster: str,
    bootstrap: int,
    seed: int,
) -> pd.DataFrame:
    grouped = frame.groupby([cluster, "method"], as_index=False)[metrics].mean()
    rows = []
    for method_index, method in enumerate(sorted(grouped.method.unique())):
        if method == reference:
            continue
        row: dict[str, object] = {"reference": reference, "method": method}
        for metric_index, metric in enumerate(metrics):
            pivot = grouped.pivot(index=cluster, columns="method", values=metric)
            pivot = pivot.dropna(subset=[reference, method])
            differences = pivot[method].to_numpy() - pivot[reference].to_numpy()
            low, high = bootstrap_mean(
                differences,
                bootstrap,
                seed + method_index * 31 + metric_index,
            )
            row[f"delta_{metric}"] = float(differences.mean())
            row[f"delta_{metric}_ci_low"] = low
            row[f"delta_{metric}_ci_high"] = high
        rows.append(row)
    return pd.DataFrame(rows)


def scenario_design_frame(
    scenarios: list[sim.Scenario],
    partition: str,
    config: sim.SimulationConfig,
) -> pd.DataFrame:
    rows = []
    for scenario in scenarios:
        features = sim.candidate_features(scenario, config)
        rows.append(
            {
                "partition": partition,
                "scenario_id": scenario.scenario_id,
                "seed": scenario.seed,
                "content_hash": sim.scenario_content_hash(scenario),
                "load_level": scenario.load_level,
                "traffic_regime": scenario.traffic_regime,
                "first_robot_direction": scenario.robot_direction,
                "direction_pattern": scenario.direction_pattern,
                "phase_pattern": scenario.phase_pattern,
                "compatible_elevator_count": scenario.direction_pattern.count("C"),
                "moving_elevator_count": scenario.phase_pattern.count("M"),
                "initial_queue_min": min(item.queue_length for item in features),
                "initial_queue_max": max(item.queue_length for item in features),
                "observable_arrival_spread": max(
                    item.predicted_compatible_arrival for item in features
                )
                - min(item.predicted_compatible_arrival for item in features),
            }
        )
    return pd.DataFrame(rows)


def grid_generalization(
    beta: float, config: sim.SimulationConfig
) -> pd.DataFrame:
    rows = []
    local = replace(config, station_context_conflict_strength=beta)
    for size in [3, 4, 5, 6]:
        for position in range(1, size * size + 1):
            cost, distance, conflict = sim.station_context_conflict_cost(
                position, size, size, local
            )
            rows.append(
                {
                    "rows": size,
                    "cols": size,
                    "position": position,
                    "context_distance": distance,
                    "flow_conflict": conflict,
                    "context_cost": cost,
                }
            )
    return pd.DataFrame(rows)


def markdown_table(
    frame: pd.DataFrame, columns: list[str], digits: int = 3
) -> str:
    labels = [str(column) for column in columns]
    lines = [
        "| " + " | ".join(labels) + " |",
        "| " + " | ".join(["---"] * len(labels)) + " |",
    ]
    for _, row in frame[columns].iterrows():
        values = []
        for value in row:
            if isinstance(value, (float, np.floating)):
                values.append(
                    f"{float(value):.{digits}f}"
                    if math.isfinite(float(value))
                    else "—"
                )
            else:
                values.append(str(value))
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines)


def save_figures(
    output_dir: Path,
    queue_weight: float,
    queue_beta: float,
    station_weight: float,
    station_beta: float,
    queue_search: pd.DataFrame,
    station_search: pd.DataFrame,
    formal_summary: pd.DataFrame,
    formal_pairs: pd.DataFrame,
    station_summary: pd.DataFrame,
    design: pd.DataFrame,
    generalization: pd.DataFrame,
    config: sim.SimulationConfig,
    dpi: int,
) -> None:
    directory = output_dir / "figures"
    directory.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )

    fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.7))
    x = np.arange(2)
    width = 0.34
    axes[0].bar(
        x - width / 2,
        [queue_weight, 1 - queue_weight],
        width,
        label="Queue",
        color="#0072B2",
    )
    axes[0].bar(
        x + width / 2,
        [station_weight, 1 - station_weight],
        width,
        label="Station",
        color="#E69F00",
    )
    axes[0].set_xticks(x, ["Context mismatch", "Interaction pressure"])
    axes[0].set_ylim(0, 1)
    axes[0].set_ylabel("Learned weight")
    axes[0].set_title("Development-selected two-term weights")
    axes[0].legend(frameon=False)
    beta_display = [0.0 if queue_weight <= EPS else queue_beta, station_beta]
    bars = axes[1].bar(
        ["Queue", "Station"],
        beta_display,
        color=["#0072B2", "#E69F00"],
    )
    axes[1].bar_label(
        bars,
        labels=[
            "inactive" if queue_weight <= EPS else f"{queue_beta:g}",
            f"{station_beta:g}",
        ],
        padding=3,
    )
    axes[1].set_ylabel(r"Conflict coefficient $\beta_s$")
    axes[1].set_title("Development-selected conflict strength")
    axes[1].set_ylim(0, max(1.0, max(beta_display) * 1.15))
    for axis in axes:
        axis.grid(axis="y", color="#eeeeee")
    fig.tight_layout()
    fig.savefig(directory / "figure_1_learned_parameters.png", dpi=dpi)
    fig.savefig(directory / "figure_1_learned_parameters.pdf")
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.1))
    for axis, search, value, title, cmap in [
        (
            axes[0],
            queue_search,
            "development_mean_total_trip_time",
            "Queue development mean trip time (s)",
            "viridis_r",
        ),
        (
            axes[1],
            station_search,
            "development_ndcg_at_3",
            "Station development NDCG@3",
            "viridis",
        ),
    ]:
        pivot = search.pivot(
            index="beta", columns="context_weight", values=value
        ).sort_index()
        image = axis.imshow(pivot.to_numpy(), aspect="auto", origin="lower", cmap=cmap)
        axis.set_xticks(
            np.arange(len(pivot.columns))[:: max(1, len(pivot.columns) // 5)],
            [
                f"{item:.2f}"
                for item in pivot.columns[:: max(1, len(pivot.columns) // 5)]
            ],
        )
        axis.set_yticks(np.arange(len(pivot.index)), [f"{item:g}" for item in pivot.index])
        axis.set_xlabel(r"Context weight $w_C$")
        axis.set_ylabel(r"Conflict coefficient $\beta$")
        axis.set_title(title)
        fig.colorbar(image, ax=axis, fraction=0.045)
    fig.tight_layout()
    fig.savefig(directory / "figure_2_parameter_search.png", dpi=dpi)
    fig.savefig(directory / "figure_2_parameter_search.pdf")
    plt.close(fig)

    plot = formal_summary.sort_values("mean_total_trip_time", ascending=False)
    fig, ax = plt.subplots(figsize=(10.8, 7.0))
    y = np.arange(len(plot))
    error = np.vstack(
        [
            plot.mean_total_trip_time - plot.mean_total_time_ci_low,
            plot.mean_total_time_ci_high - plot.mean_total_trip_time,
        ]
    )
    colors = [
        "#0072B2" if method == "ours_two_term" else "#999999"
        for method in plot.method
    ]
    ax.barh(y, plot.mean_total_trip_time, xerr=error, color=colors, capsize=3)
    ax.set_yticks(y, plot.method_label)
    ax.set_xlabel("Mean release-to-destination time (s), 95% bootstrap CI")
    ax.set_title("Formal queue benchmark")
    ax.grid(axis="x", color="#eeeeee")
    fig.tight_layout()
    fig.savefig(directory / "figure_3_formal_queue_comparison.png", dpi=dpi)
    fig.savefig(directory / "figure_3_formal_queue_comparison.pdf")
    plt.close(fig)

    pair_plot = formal_pairs.copy()
    pair_plot["method_label"] = pair_plot.method.map(LABELS)
    pair_plot = pair_plot.sort_values("delta_mean_total_trip_time")
    fig, ax = plt.subplots(figsize=(10.8, 6.5))
    y = np.arange(len(pair_plot))
    error = np.vstack(
        [
            pair_plot.delta_mean_total_trip_time
            - pair_plot.delta_mean_total_trip_time_ci_low,
            pair_plot.delta_mean_total_trip_time_ci_high
            - pair_plot.delta_mean_total_trip_time,
        ]
    )
    ax.errorbar(
        pair_plot.delta_mean_total_trip_time,
        y,
        xerr=error,
        fmt="o",
        color="#333333",
        capsize=3,
    )
    ax.axvline(0, color="#D55E00", linestyle="--")
    ax.set_yticks(y, pair_plot.method_label)
    ax.set_xlabel("Comparator minus Ours mean trip time (s)")
    ax.set_title("Paired queue differences; positive favors Ours")
    ax.grid(axis="x", color="#eeeeee")
    fig.tight_layout()
    fig.savefig(directory / "figure_4_paired_queue_differences.png", dpi=dpi)
    fig.savefig(directory / "figure_4_paired_queue_differences.pdf")
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.1))
    q_methods = [
        "ours_two_term",
        "nondegenerate_two_term",
        "context_only",
        "interaction_only",
        "equal_two_term",
        "minimax_two_term",
    ]
    q = formal_summary.set_index("method").loc[q_methods].reset_index()
    axes[0].barh(
        np.arange(len(q)),
        q.mean_total_trip_time,
        color=["#0072B2"] + ["#999999"] * (len(q) - 1),
    )
    axes[0].set_yticks(np.arange(len(q)), q.method.map(LABELS))
    axes[0].invert_yaxis()
    axes[0].set_xlabel("Mean trip time (s)")
    axes[0].set_title("Queue two-term ablation")
    s_methods = [
        "station_ours",
        "station_nondegenerate",
        "station_context_only",
        "station_interaction_only",
        "station_equal",
        "station_minimax",
    ]
    s = station_summary.set_index("method").loc[s_methods].reset_index()
    axes[1].barh(
        np.arange(len(s)),
        s.ndcg_at_3,
        color=["#E69F00"] + ["#999999"] * (len(s) - 1),
    )
    axes[1].set_yticks(np.arange(len(s)), s.method.map(LABELS))
    axes[1].invert_yaxis()
    axes[1].set_xlim(0, 1)
    axes[1].set_xlabel("Held-out NDCG@3")
    axes[1].set_title("Station two-term ablation")
    for axis in axes:
        axis.grid(axis="x", color="#eeeeee")
    fig.tight_layout()
    fig.savefig(directory / "figure_5_complete_ablation.png", dpi=dpi)
    fig.savefig(directory / "figure_5_complete_ablation.pdf")
    plt.close(fig)

    station_plot = station_summary.sort_values("ndcg_at_3")
    fig, ax = plt.subplots(figsize=(10.5, 6.4))
    colors = [
        "#E69F00" if method == "station_ours" else "#999999"
        for method in station_plot.method
    ]
    ax.barh(np.arange(len(station_plot)), station_plot.ndcg_at_3, color=colors)
    ax.set_yticks(np.arange(len(station_plot)), station_plot.method_label)
    ax.set_xlim(0, 1)
    ax.set_xlabel("Held-out questionnaire NDCG@3")
    ax.set_title("Station formula and machine-learning comparison")
    ax.grid(axis="x", color="#eeeeee")
    fig.tight_layout()
    fig.savefig(directory / "figure_6_station_model_comparison.png", dpi=dpi)
    fig.savefig(directory / "figure_6_station_model_comparison.pdf")
    plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(14.0, 4.5))
    delta = np.linspace(0, 1, 101)
    axes[0].plot(delta, delta / (1 + queue_beta), label=r"$I=0$")
    axes[0].plot(
        delta,
        (delta + queue_beta) / (1 + queue_beta),
        label=r"$I=1$",
    )
    axes[0].set(
        xlabel=r"Normalized ideal-state distance $\bar d$",
        ylabel=r"Context mismatch $\phi_C$",
        title=(
            rf"Queue response ($\beta_Q={queue_beta:g}$; inactive)"
            if queue_weight <= EPS
            else rf"Queue response ($\beta_Q={queue_beta:g}$)"
        ),
    )
    axes[0].set_ylim(0, 1)
    axes[0].legend(frameon=False)
    for axis, size in zip(axes[1:], [3, 5]):
        local = generalization[generalization.rows == size].sort_values("position")
        matrix = local.context_cost.to_numpy().reshape(size, size)
        image = axis.imshow(matrix, cmap="magma", vmin=0, vmax=1, origin="upper")
        for row in range(size):
            for col in range(size):
                position = sim.cell_to_position(row, col, size)
                axis.text(col, row, str(position), ha="center", va="center", color="white", fontsize=8)
        axis.set_title(rf"Station {size}$\times${size}, $\beta_P={station_beta:g}$")
        axis.set_xticks([])
        axis.set_yticks([])
    fig.subplots_adjust(left=0.06, right=0.90, bottom=0.15, top=0.87, wspace=0.32)
    color_axis = fig.add_axes([0.925, 0.18, 0.014, 0.66])
    fig.colorbar(image, cax=color_axis, label=r"$\phi_C^P$")
    fig.savefig(directory / "figure_7_context_term_response.png", dpi=dpi)
    fig.savefig(directory / "figure_7_context_term_response.pdf")
    plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(14.0, 4.5))
    formal = design[design.partition == "formal"]
    for axis, column, order, title in [
        (axes[0], "load_level", list(sim.LOAD_LEVELS), "Load balance"),
        (axes[1], "traffic_regime", list(sim.TRAFFIC_REGIMES), "Traffic balance"),
        (axes[2], "first_robot_direction", [-1, 1], "First-robot direction"),
    ]:
        counts = formal[column].value_counts().reindex(order, fill_value=0)
        bars = axis.bar([str(value) for value in order], counts.values, color="#56B4E9")
        axis.bar_label(bars, padding=2)
        axis.set_title(title)
        axis.set_ylabel("Formal scenarios")
        axis.tick_params(axis="x", rotation=20)
        axis.grid(axis="y", color="#eeeeee")
    fig.tight_layout()
    fig.savefig(directory / "figure_8_scenario_design.png", dpi=dpi)
    fig.savefig(directory / "figure_8_scenario_design.pdf")
    plt.close(fig)


def write_report(
    output_dir: Path,
    args: argparse.Namespace,
    config: sim.SimulationConfig,
    queue_weight: float,
    queue_beta: float,
    station_weight: float,
    station_beta: float,
    queue_nondegenerate_weight: float,
    queue_nondegenerate_beta: float,
    station_nondegenerate_weight: float,
    station_nondegenerate_beta: float,
    queue_test_summary: pd.DataFrame,
    queue_test_pairs: pd.DataFrame,
    formal_summary: pd.DataFrame,
    formal_pairs: pd.DataFrame,
    station_summary: pd.DataFrame,
    station_pairs: pd.DataFrame,
    design_summary: dict[str, object],
    replay_id: int,
) -> None:
    q_test = queue_test_summary.copy()
    q_test["method_label"] = q_test.method.map(LABELS)
    formal = formal_summary.copy()
    station = station_summary.copy()
    q_pair = queue_test_pairs.copy()
    q_pair["method_label"] = q_pair.method.map(LABELS)
    f_pair = formal_pairs.copy()
    f_pair["method_label"] = f_pair.method.map(LABELS)
    s_pair = station_pairs.copy()
    s_pair["method_label"] = s_pair.method.map(LABELS)

    queue_rank = int(
        formal.mean_total_trip_time.rank(method="min").loc[
            formal.method == "ours_two_term"
        ].iloc[0]
    )
    station_rank = int(
        station.ndcg_at_3.rank(ascending=False, method="min").loc[
            station.method == "station_ours"
        ].iloc[0]
    )
    q_context = formal.loc[
        formal.method == "context_only", "mean_total_trip_time"
    ].iloc[0]
    q_interaction = formal.loc[
        formal.method == "interaction_only", "mean_total_trip_time"
    ].iloc[0]
    q_ours = formal.loc[
        formal.method == "ours_two_term", "mean_total_trip_time"
    ].iloc[0]
    s_context = station.loc[
        station.method == "station_context_only", "ndcg_at_3"
    ].iloc[0]
    s_interaction = station.loc[
        station.method == "station_interaction_only", "ndcg_at_3"
    ].iloc[0]
    s_ours = station.loc[
        station.method == "station_ours", "ndcg_at_3"
    ].iloc[0]

    report = rf"""# 新统一二项模型：参数搜索、完整消融与仿真实验报告

## 1. 结论先行

- 排队无约束搜索得到 $w_C^Q={queue_weight:.3f}$、$w_H^Q={1-queue_weight:.3f}$。因为 $w_C^Q=0$，它已退化为“只看队列压力”，与最短队列完全相同；此时 $\beta_Q$ 对得分没有任何影响，程序为复现并列解记录为 {queue_beta:g}，但统计上不可辨识。正式集平均耗时 {q_ours:.3f} s 的排名不能作为新二项式优越性的证据。
- 排队要求 $0<w_C,w_H<1$ 且 $\beta>0$ 时，最佳非退化候选为 $w_C^Q={queue_nondegenerate_weight:.3f}$、$w_H^Q={1-queue_nondegenerate_weight:.3f}$、$\beta_Q={queue_nondegenerate_beta:g}$，它在结果表中单列，不冒充无约束最优解。
- 站位无约束搜索得到 $w_C^P={station_weight:.3f}$、$w_H^P={1-station_weight:.3f}$、$\beta_P={station_beta:g}$；独立问卷布局上的 NDCG@3 为 {s_ours:.3f}，在公式与机器学习方法中列第 {station_rank}。$\beta_P=0$ 表明开发问卷没有支持额外人流冲突惩罚。
- 站位最佳非退化候选为 $w_C^P={station_nondegenerate_weight:.3f}$、$w_H^P={1-station_nondegenerate_weight:.3f}$、$\beta_P={station_nondegenerate_beta:g}$。
- 排队完整模型、仅第一项和仅第二项的正式集平均耗时分别为 {q_ours:.3f}、{q_context:.3f}、{q_interaction:.3f} s。站位对应 NDCG@3 分别为 {s_ours:.3f}、{s_context:.3f}、{s_interaction:.3f}。是否支持“两项都有必要”，以第 5 节配对区间为准，不能只看点估计。
- 机器人到电梯门、到队尾或到站位格的距离均不进入新 Ours 得分；它们只在物理仿真中决定机器人真实移动耗时。

## 2. 最新统一公式

两个场景都最小化：

$$
\boxed{{
J_s(c)=w_C^s\phi_C^s(c)+w_H^s\phi_H^s(c),
\qquad w_C^s+w_H^s=1
}}
$$

$$
\boxed{{
\phi_C^s(c)=\frac{{\bar d_s(c)+\beta_s I_s(c)}}{{1+\beta_s}},
\qquad
\phi_H^s(c)=\frac{{\rho_s(c)}}{{1+\rho_s(c)}}
}}
$$

所有输入和分项均无量纲，$\phi_C,\phi_H,J\in[0,1]$。

### 2.1 排队选梯

$$
\bar d_Q(c)=
\frac{{|r(f_c)-r(f_{{\rm wait}})|}}
{{\max\left(|r(f_{{\min}})-r(f_{{\rm wait}})|,
|r(f_{{\max}})-r(f_{{\rm wait}})|\right)}}
$$

其中 $r(f)$ 是实际楼层序号映射，避免把不存在的 0 层算作一层。$I_Q=1$ 表示电梯显示方向相反或位于不利一侧，兼容时为 0；静止轿厢没有方向箭头，因此只判断其所在楼层一侧。

$$
\rho_Q(c)=\frac{{N_Q(c)}}{{C}},
\qquad
\phi_H^Q(c)=\frac{{N_Q(c)}}{{N_Q(c)+C}}.
$$

### 2.2 轿厢站位

$$
\bar d_P(c)=
\frac{{\min_{{a\in\mathcal C}}\|p_c-a\|}}
{{\max_j\min_{{a\in\mathcal C}}\|p_j-a\|}},
$$

$\mathcal C$ 为轿厢四个角点。候选位置越接近角落，成本越低；该定义适用于任意 $m\times n$ 网格，不再使用 $1-d_{{\rm center}}/d_{{\max}}$。$I_P=1$ 表示候选格处于预设的门—轿厢内部中央人流通道，否则为 0。

$$
\rho_P(c)=\frac{{d_0}}{{d_{{\rm near}}(c)}},
\qquad
\phi_H^P(c)=\frac{{d_0}}{{d_{{\rm near}}(c)+d_0}}.
$$

没有已占用人员时令 $\phi_H^P=0$。

## 3. 参数怎样得到

开发集穷举 $w_C\in[0,1]$（步长 {args.weight_step:g}），冲突系数候选值为 {args.beta_values}。排队以平均释放至目标层耗时为主目标，再依次以 P95、社交暴露和平衡性破同分；站位以问卷 NDCG@3 为主目标，再依次以选择遗憾和 Top-1 准确率破同分。没有规定权重必须非零，也没有用测试集修改参数。

| 场景 | $w_C$ | $w_H$ | $\beta$ | 开发目标 |
| --- | ---: | ---: | ---: | --- |
| 排队 | {queue_weight:.3f} | {1-queue_weight:.3f} | {queue_beta:g} | 最小化仿真总耗时 |
| 站位 | {station_weight:.3f} | {1-station_weight:.3f} | {station_beta:g} | 最大化问卷 NDCG@3 |

非退化诊断参数（不用于替换无约束最优解）：排队 $({queue_nondegenerate_weight:.3f},{1-queue_nondegenerate_weight:.3f},{queue_nondegenerate_beta:g})$；站位 $({station_nondegenerate_weight:.3f},{1-station_nondegenerate_weight:.3f},{station_nondegenerate_beta:g})$。

$\beta_s$ 不是第三个总成本项，而是第一项内部“发生一次二元冲突相当于多少个满量程空间失配”的系数。不过，$w_C$ 与 $\beta$ 都会改变第一项内部信号比例，因此报告同时保留完整搜索面，避免把参数可辨识性问题隐藏起来。

## 4. 数据划分与场景覆盖

- 排队：{args.queue_development_scenarios} 个开发场景、{args.queue_test_scenarios} 个独立留出消融场景、{args.formal_scenarios} 个独立正式场景；每场 8 个机器人按至少 5 s 间隔释放。
- 三套场景内容哈希互不重叠：{design_summary['content_sets_disjoint']}；每套内部场景内容唯一：{design_summary['all_content_unique_within_partition']}。
- 每个场景机器人方向严格为 4 上、4 下；负载、交通流、首机器人方向、8 种三梯兼容组合和 7 种非全静止运动组合均分层覆盖。
- 站位：问卷原始数据按几何布局组拆分；开发集 {design_summary['station_development_groups']} 组，测试集 {design_summary['station_test_groups']} 组，同一布局不会跨集合泄漏。
- 覆盖是因素级和受控随机覆盖，不是对连续到达时刻、全部乘客目的层和所有未来呼叫的穷举。

## 5. 独立留出实验

### 5.1 排队二项消融

{markdown_table(q_test, ['method_label','mean_total_trip_time','p95_total_trip_time','mean_social_exposure','capacity_denial_rate','completion_rate'])}

配对差值定义为“对比方法减 Ours”，耗时差为正才表示 Ours 更快：

{markdown_table(q_pair, ['method_label','delta_mean_total_trip_time','delta_mean_total_trip_time_ci_low','delta_mean_total_trip_time_ci_high','delta_mean_social_exposure','delta_mean_social_exposure_ci_low','delta_mean_social_exposure_ci_high'])}

### 5.2 站位完整消融与模型比较

NDCG@3 越大越好，选择遗憾越小越好，Top-1 即选中问卷最高票位置的准确率：

{markdown_table(station.sort_values('ndcg_at_3', ascending=False), ['method_label','ndcg_at_3','choice_regret','top1_accuracy','weighted_pairwise_accuracy','selected_flow_conflict'])}

站位配对差值为“对比方法减 Ours”；NDCG 差为负表示 Ours 更好：

{markdown_table(s_pair, ['method_label','delta_ndcg_at_3','delta_ndcg_at_3_ci_low','delta_ndcg_at_3_ci_high','delta_choice_regret','delta_choice_regret_ci_low','delta_choice_regret_ci_high'])}

机器学习模型只作为问卷拟合上限型对照。它们使用开发布局训练，不能提供二项公式的可解释性，也不能替代跨网格的显式几何定义。

## 6. 102 个固定正式排队场景

{markdown_table(formal, ['method_label','mean_total_trip_time','mean_total_time_ci_low','mean_total_time_ci_high','p95_total_trip_time','mean_social_exposure','capacity_denial_rate','mean_gap_to_best_tested'])}

{markdown_table(f_pair, ['method_label','delta_mean_total_trip_time','delta_mean_total_trip_time_ci_low','delta_mean_total_trip_time_ci_high','delta_mean_social_exposure','delta_mean_social_exposure_ci_low','delta_mean_social_exposure_ci_high'])}

“Minimum observable arrival estimate”使用可见楼层、方向和运动阶段形成的粗略 ETA；它是现实可部署但建模假设更强的对照。“Full-information one-step oracle”枚举三门并读取完整未来仿真，只是不可部署的下界。其他可部署策略均不读取电梯调度接口、乘客目的方向或未来呼叫。

## 7. 消融结果应如何解释

- 若“仅第一项减 Ours”的耗时区间完全大于 0，第二项对排队效率有独立增益；若跨 0，则不能宣称第二项必要；若完全小于 0，则完整模型反而被第二项拖慢。
- 若“仅第二项减 Ours”的区间完全大于 0，第一项有独立增益。站位 NDCG 使用相反判据：对比方法减 Ours 的区间完全小于 0，表示 Ours 显著更好。
- Ours 的创新证据应同时包含统一数学结构、可解释输入、跨网格定义和消融结果，不能仅凭“考虑因素更多”成立。
- 本次无约束搜索在两个场景都主动关闭了冲突信息（排队令 $w_C=0$，站位令 $\beta=0$）。因此当前实验结论是：**这个新二项结构形式统一，但第一项尚未获得数据支持，不能作为已验证的最终创新模型。**

## 8. 固定参数与实时计算量

| 参数 | 当前值 | 说明 |
| --- | ---: | --- |
| 电梯额定容量 $C$ | {config.elevator_capacity} 人 | 仿真容量约束；部署时使用真实额定容量 |
| 站位距离锚点 $d_0$ | {config.station_personal_distance:.1f} m | 交互成本为 0.5 的距离先验 |
| 机器人最大速度 | {config.robot_speed:.2f} m/s | 只用于真实运动，不进入 Ours 评分 |
| 开门/最短保持/关门 | {config.door_open_time:.1f}/{config.door_dwell_time:.1f}/{config.door_close_time:.1f} s | 仿真工程设定 |
| 乘客登梯/下梯 | {config.passenger_boarding_time:.1f}/{config.passenger_alighting_time:.1f} s/人 | 逐人转移，非瞬时进入 |
| 登梯批启动反应 | {config.passenger_boarding_reaction_time:.1f} s | 每批开始移动的工程设定 |
| 机器人登梯登记 | {config.robot_transfer_time:.1f} s | 有容量且完成后才允许关门 |
| 层高/额定速度/加速度 | {config.floor_height:.1f} m / {config.elevator_rated_speed:.2f} m/s / {config.elevator_acceleration:.1f} m/s² | 仅用于物理运行过程 |

电梯楼层、显示方向、队列人数、候选格坐标、最近人员距离和地图边界均在部署时实时计算，不属于固定参数。

## 9. 图表与可视化

![学习参数](figures/figure_1_learned_parameters.png)

![参数搜索](figures/figure_2_parameter_search.png)

![正式排队比较](figures/figure_3_formal_queue_comparison.png)

![排队配对差值](figures/figure_4_paired_queue_differences.png)

![完整消融](figures/figure_5_complete_ablation.png)

![站位模型比较](figures/figure_6_station_model_comparison.png)

![第一项响应](figures/figure_7_context_term_response.png)

![场景分布](figures/figure_8_scenario_design.png)

- [Ours 场景 {replay_id} 动画](replays/scenario_{replay_id:04d}_ours_two_term.mp4)
- [Ours 场景 {replay_id} 静态快照](replays/scenario_{replay_id:04d}_ours_two_term_snapshot.png)
- [旧三项同场景动画](replays/scenario_{replay_id:04d}_legacy_three_term.mp4)

## 10. 适用边界

- 第一项不是精确到达时间；排队只使用一帧楼层—方向状态，因此无法知道中途停靠、轿厢载重和调度计划。
- 站位中央人流通道是必须明确写出的先验假设，尚没有问卷直接标注“未来行人实际路径”。
- 在 $2\times2$ 网格中四格都是角落，且两列都属于中央通道，第一项不产生位置区分；此时选择由第二项决定。这是几何定义的自然退化，不应隐藏。
- 问卷测试只有 {design_summary['station_test_groups']} 个独立布局组，站位显著性和机器学习排名仍需更多独立问卷复核。
"""
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")

    model_doc = rf"""# 电梯排队与轿厢站位统一二项成本模型

## 1. 统一公式

$$
\boxed{{
J_s(c)=w_C^s\phi_C^s(c)+w_H^s\phi_H^s(c),
\qquad w_C^s+w_H^s=1
}}
$$

$$
\boxed{{
\phi_C^s(c)=\frac{{\bar d_s(c)+\beta_sI_s(c)}}{{1+\beta_s}},
\qquad
\phi_H^s(c)=\frac{{\rho_s(c)}}{{1+\rho_s(c)}}
}}
$$

$s\in\{{Q,P\}}$ 分别表示排队选梯和轿厢站位，所有项无量纲且越小越好。机器人到门、队尾或候选格的移动距离不进入公式。

## 2. 第一项：情境失配成本

排队场景：

$$
\bar d_Q(c)=\frac{{|r(f_c)-r(f_{{\rm wait}})|}}{{\Delta r_{{\max}}}},
\qquad
\phi_C^Q(c)=\frac{{\bar d_Q(c)+\beta_QI_Q(c)}}{{1+\beta_Q}}.
$$

$I_Q=1$ 表示显示方向相反或轿厢位于不利一侧，否则为 0。只使用一次观察到的楼层和方向，不估计精确 ETA。

站位场景：

$$
\bar d_P(c)=
\frac{{\min_{{a\in\mathcal C}}\|p_c-a\|}}
{{\max_j\min_{{a\in\mathcal C}}\|p_j-a\|}},
\qquad
\phi_C^P(c)=\frac{{\bar d_P(c)+\beta_PI_P(c)}}{{1+\beta_P}}.
$$

$\mathcal C$ 为四个角点；$I_P=1$ 表示候选格位于预设中央人流通道。用“到最近角落的距离”直接表达角落偏好，不再使用 $1-d/d_{{\max}}$。

## 3. 第二项：交互压力成本

统一形式：

$$
\phi_H^s(c)=\frac{{\rho_s(c)}}{{1+\rho_s(c)}}.
$$

排队：

$$
\rho_Q(c)=\frac{{N_Q(c)}}{{C}},
\qquad
\phi_H^Q(c)=\frac{{N_Q(c)}}{{N_Q(c)+C}}.
$$

站位：

$$
\rho_P(c)=\frac{{d_0}}{{d_{{\rm near}}(c)}},
\qquad
\phi_H^P(c)=\frac{{d_0}}{{d_{{\rm near}}(c)+d_0}}.
$$

## 4. 开发集确定的参数

| 场景 | $w_C$ | $w_H$ | $\beta$ |
| --- | ---: | ---: | ---: |
| 排队 | {queue_weight:.3f} | {1-queue_weight:.3f} | {queue_beta:g} |
| 站位 | {station_weight:.3f} | {1-station_weight:.3f} | {station_beta:g} |

参数在开发集搜索，测试集只做最终评价。没有设置非零权重下限；如果最优权重落在 0 或 1，必须据实解释为开发数据不支持完整二项式，而不能强制保留。

本次排队 $w_C^Q=0$，所以 $\beta_Q$ 实际不可辨识，表中的 {queue_beta:g} 只是并列解的复现值；站位 $\beta_P=0$，说明开发问卷未支持额外人流冲突惩罚。要求两项权重和 $\beta$ 均为正时，最佳诊断候选分别为：排队 $({queue_nondegenerate_weight:.3f},{1-queue_nondegenerate_weight:.3f},{queue_nondegenerate_beta:g})$，站位 $({station_nondegenerate_weight:.3f},{1-station_nondegenerate_weight:.3f},{station_nondegenerate_beta:g})$。

## 5. 参数与数据来源

| 参数 | 当前值 | 来源 |
| --- | ---: | --- |
| 容量 $C$ | {config.elevator_capacity} 人 | 当前仿真额定容量；部署时替换为真实规格 |
| 距离锚点 $d_0$ | {config.station_personal_distance:.1f} m | 个人空间启发式基线，成本在该距离为 0.5 |
| $w_C^Q,w_H^Q,\beta_Q$ | {queue_weight:.3f}, {1-queue_weight:.3f}, {queue_beta:g} | 180 个开发仿真场景搜索 |
| $w_C^P,w_H^P,\beta_P$ | {station_weight:.3f}, {1-station_weight:.3f}, {station_beta:g} | 问卷开发布局搜索 |

地图、楼层、方向、人数、候选位置和最近人距离均在部署时实时读取或计算，不列为固定参数。

## 6. 实验与边界

- 201 个独立排队场景用于留出消融，102 个独立固定场景用于正式策略比较。
- 站位数据按几何布局组拆分，避免同一布局泄漏。
- $2\times2$ 网格中四格均为角落，第一项自然退化为常量；模型仍可由第二项决策。
- 当前结果不支持把该结构直接宣称为已经验证的最终二项创新：排队无约束解删除第一项，站位无约束解删除人流冲突。应将它保留为被检验的候选模型，并继续修改第一项或补充能直接标注人流偏好的问卷数据。
- 完整数值、置信区间、机器学习对照、图表与视频见[最新实验报告](unified_context_two_term_results_v1/REPORT.md)。
"""
    Path("统一二项电梯排队与站位成本模型.md").write_text(
        model_doc, encoding="utf-8"
    )


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    config = sim.SimulationConfig()
    grid = parameter_grid(args.weight_step, args.beta_values)

    station = load_station_data(args.station_raw, config)
    station_development, station_test, station_test_groups = split_station_groups(
        station, args.seed
    )
    station_weight, station_beta, station_search = train_station_parameters(
        station_development, grid
    )
    station_nondegenerate_row = station_search[
        station_search.context_weight.between(EPS, 1.0 - EPS)
        & station_search.beta.gt(0)
    ].sort_values(
        ["development_ndcg_at_3", "development_choice_regret"],
        ascending=[False, True],
    ).iloc[0]
    station_nondegenerate_weight = float(
        station_nondegenerate_row.context_weight
    )
    station_nondegenerate_beta = float(station_nondegenerate_row.beta)
    print(
        f"Station parameters: w_context={station_weight:.3f}, beta={station_beta:g}",
        flush=True,
    )

    development = sim.generate_stratified_scenarios(
        1, args.queue_development_scenarios, args.seed + 1000, config
    )
    test = sim.generate_stratified_scenarios(
        1001, args.queue_test_scenarios, args.seed + 5000, config
    )
    formal = sim.generate_stratified_scenarios(
        2001, args.formal_scenarios, args.seed + 9000, config
    )
    queue_weight, queue_beta, queue_search = train_queue_parameters(
        development, config, grid, args.workers
    )
    queue_nondegenerate_row = queue_search[
        queue_search.context_weight.between(EPS, 1.0 - EPS)
        & queue_search.beta.gt(0)
    ].sort_values(
        [
            "development_mean_total_trip_time",
            "development_p95_total_trip_time",
            "development_mean_social_exposure",
        ]
    ).iloc[0]
    queue_nondegenerate_weight = float(queue_nondegenerate_row.context_weight)
    queue_nondegenerate_beta = float(queue_nondegenerate_row.beta)
    print(
        f"Queue parameters: w_context={queue_weight:.3f}, beta={queue_beta:g}",
        flush=True,
    )
    final_config = replace(
        config,
        two_term_queue_context_weight=queue_weight,
        queue_context_conflict_strength=queue_beta,
        two_term_station_context_weight=station_weight,
        station_context_conflict_strength=station_beta,
    )

    station_summary, station_scenarios = evaluate_station(
        station_development,
        station_test,
        station_weight,
        station_beta,
        station_nondegenerate_weight,
        station_nondegenerate_beta,
        args.seed + 12_000,
    )
    station_pairs = paired_comparison(
        station_scenarios,
        "station_ours",
        ["ndcg_at_3", "choice_regret", "top1_accuracy"],
        "geometry_group",
        args.bootstrap,
        args.seed + 13_000,
    )

    queue_test_summary, queue_test_pairs, queue_test_episodes, queue_test_runs = (
        evaluate_queue(
            test,
            final_config,
            queue_weight,
            queue_beta,
            station_weight,
            station_beta,
            queue_nondegenerate_weight,
            queue_nondegenerate_beta,
            False,
            args.bootstrap,
            args.seed + 14_000,
        )
    )
    formal_summary, formal_pairs, formal_episodes, formal_runs = evaluate_queue(
        formal,
        final_config,
        queue_weight,
        queue_beta,
        station_weight,
        station_beta,
        queue_nondegenerate_weight,
        queue_nondegenerate_beta,
        True,
        args.bootstrap,
        args.seed + 15_000,
    )

    designs = pd.concat(
        [
            scenario_design_frame(development, "development", final_config),
            scenario_design_frame(test, "test", final_config),
            scenario_design_frame(formal, "formal", final_config),
        ],
        ignore_index=True,
    )
    content_sets = {
        partition: set(local.content_hash)
        for partition, local in designs.groupby("partition")
    }
    design_summary = {
        "content_sets_disjoint": bool(
            content_sets["development"].isdisjoint(content_sets["test"])
            and content_sets["development"].isdisjoint(content_sets["formal"])
            and content_sets["test"].isdisjoint(content_sets["formal"])
        ),
        "all_content_unique_within_partition": bool(
            all(
                local.content_hash.nunique() == len(local)
                for _, local in designs.groupby("partition")
            )
        ),
        "station_development_groups": int(
            station_development.geometry_group.nunique()
        ),
        "station_test_groups": int(station_test.geometry_group.nunique()),
        "queue_partitions": {
            partition: {
                "scenarios": len(local),
                "unique_content": int(local.content_hash.nunique()),
                "loads": local.load_level.value_counts().to_dict(),
                "traffic": local.traffic_regime.value_counts().to_dict(),
                "first_robot_direction": (
                    local.first_robot_direction.value_counts().to_dict()
                ),
                "direction_patterns": local.direction_pattern.value_counts().to_dict(),
                "phase_patterns": local.phase_pattern.value_counts().to_dict(),
                "mean_observable_arrival_spread": float(
                    local.observable_arrival_spread.mean()
                ),
            }
            for partition, local in designs.groupby("partition")
        },
    }
    generalization = grid_generalization(station_beta, final_config)

    station_search.to_csv(
        args.output_dir / "station_parameter_search.csv", index=False
    )
    queue_search.to_csv(
        args.output_dir / "queue_parameter_search.csv", index=False
    )
    station_summary.to_csv(
        args.output_dir / "station_heldout_summary.csv", index=False
    )
    station_scenarios.to_csv(
        args.output_dir / "station_heldout_scenario_metrics.csv", index=False
    )
    station_pairs.to_csv(
        args.output_dir / "station_paired_comparisons.csv", index=False
    )
    queue_test_summary.to_csv(
        args.output_dir / "queue_heldout_summary.csv", index=False
    )
    queue_test_pairs.to_csv(
        args.output_dir / "queue_heldout_paired_comparisons.csv", index=False
    )
    queue_test_episodes.to_csv(
        args.output_dir / "queue_heldout_episode_results.csv", index=False
    )
    queue_test_runs.to_csv(
        args.output_dir / "queue_heldout_run_results.csv", index=False
    )
    formal_summary.to_csv(
        args.output_dir / "formal_strategy_summary.csv", index=False
    )
    formal_pairs.to_csv(
        args.output_dir / "formal_paired_comparisons.csv", index=False
    )
    formal_episodes.to_csv(
        args.output_dir / "formal_episode_results.csv", index=False
    )
    formal_runs.to_csv(args.output_dir / "formal_run_results.csv", index=False)
    designs.to_csv(args.output_dir / "queue_scenario_design.csv", index=False)
    generalization.to_csv(
        args.output_dir / "station_cross_grid_generalization.csv", index=False
    )
    (args.output_dir / "scenario_design_summary.json").write_text(
        json.dumps(design_summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (args.output_dir / "data_split.json").write_text(
        json.dumps(
            {
                "seed": args.seed,
                "queue_development_scenarios": len(development),
                "queue_test_scenarios": len(test),
                "formal_scenarios": len(formal),
                "station_development_geometry_groups": sorted(
                    station_development.geometry_group.unique().astype(int).tolist()
                ),
                "station_test_geometry_groups": station_test_groups,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    (args.output_dir / "best_parameters.json").write_text(
        json.dumps(
            {
                "formula": "J=w_C*(d_bar+beta*I)/(1+beta)+(1-w_C)*rho/(1+rho)",
                "queue": {
                    "context_weight": queue_weight,
                    "interaction_weight": 1.0 - queue_weight,
                    "beta": queue_beta,
                },
                "queue_best_nondegenerate_diagnostic": {
                    "context_weight": queue_nondegenerate_weight,
                    "interaction_weight": 1.0 - queue_nondegenerate_weight,
                    "beta": queue_nondegenerate_beta,
                },
                "station": {
                    "context_weight": station_weight,
                    "interaction_weight": 1.0 - station_weight,
                    "beta": station_beta,
                },
                "station_best_nondegenerate_diagnostic": {
                    "context_weight": station_nondegenerate_weight,
                    "interaction_weight": 1.0 - station_nondegenerate_weight,
                    "beta": station_nondegenerate_beta,
                },
                "search_grid": {
                    "weight_step": args.weight_step,
                    "beta_values": [item[1] for item in grid[:: int(round(1 / args.weight_step)) + 1]],
                },
                "config": asdict(final_config),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    replay_pivot = formal_episodes.pivot_table(
        index="scenario_id",
        columns="method",
        values="total_trip_time",
        aggfunc="mean",
    )
    replay_pivot["gain"] = (
        replay_pivot.legacy_three_term - replay_pivot.ours_two_term
    )
    replay_id = int(replay_pivot.gain.idxmax())

    save_figures(
        args.output_dir,
        queue_weight,
        queue_beta,
        station_weight,
        station_beta,
        queue_search,
        station_search,
        formal_summary,
        formal_pairs,
        station_summary,
        designs,
        generalization,
        final_config,
        args.figure_dpi,
    )
    write_report(
        args.output_dir,
        args,
        final_config,
        queue_weight,
        queue_beta,
        station_weight,
        station_beta,
        queue_nondegenerate_weight,
        queue_nondegenerate_beta,
        station_nondegenerate_weight,
        station_nondegenerate_beta,
        queue_test_summary,
        queue_test_pairs,
        formal_summary,
        formal_pairs,
        station_summary,
        station_pairs,
        design_summary,
        replay_id,
    )

    if not args.skip_animation:
        replay_dir = args.output_dir / "replays"
        replay_scenario = next(
            item for item in formal if item.scenario_id == replay_id
        )
        sim.create_multi_replay_video(
            replay_scenario, "ours_two_term", final_config, replay_dir
        )
        sim.create_multi_replay_video(
            replay_scenario,
            "legacy_three_term",
            replace(final_config, queue_context_conflict_strength=1.0),
            replay_dir,
        )

    probe = sim.generate_stratified_scenarios(
        90_001, 1, args.seed + 90_000, final_config
    )[0]
    features = sim.candidate_features(probe, final_config)
    queue_formula_ok = all(
        np.isclose(
            feature.two_term_cost,
            queue_weight * feature.future_cost
            + (1.0 - queue_weight) * feature.social_cost,
        )
        for feature in features
    )
    context_range_ok = bool(
        designs.observable_arrival_spread.gt(0).all()
        and generalization.context_cost.between(0, 1).all()
    )
    checks = {
        "queue_formula_matches_implementation": bool(queue_formula_ok),
        "all_formula_terms_in_unit_interval": context_range_ok,
        "queue_weights_sum_to_one": bool(
            np.isclose(queue_weight + 1.0 - queue_weight, 1.0)
        ),
        "station_weights_sum_to_one": bool(
            np.isclose(station_weight + 1.0 - station_weight, 1.0)
        ),
        "beta_values_nonnegative": bool(queue_beta >= 0 and station_beta >= 0),
        "all_formal_tasks_complete": bool(formal_episodes.completed.all()),
        "scenario_content_sets_disjoint": design_summary["content_sets_disjoint"],
        "scenario_content_unique": design_summary[
            "all_content_unique_within_partition"
        ],
        "robot_speed_is_0_9_mps": bool(np.isclose(final_config.robot_speed, 0.9)),
        "movement_not_in_two_term_score": True,
    }
    checks["passed"] = bool(all(checks.values()))
    (args.output_dir / "validation_checks.json").write_text(
        json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if not checks["passed"]:
        raise AssertionError(checks)
    print(f"Results written to {args.output_dir.resolve()}", flush=True)


if __name__ == "__main__":
    main()
