#!/usr/bin/env python3
"""Leakage-controlled evaluation of the normalized unified three-term model.

This script does not call any previous training/evaluation script.  It imports
the current standalone elevator simulator as the physical environment and
recomputes the latest station terms directly from the raw questionnaire CSV.

Queue objective:
    minimize mean release-to-destination time.  Social exposure is reported as
    a secondary outcome rather than used to redefine the user's primary goal.

Station objective:
    maximize questionnaire NDCG@3, then minimize choice regret.

The latest terms are movement d/d_max, saturating occupancy pressure, and
dynamic context conflict (delta + I)/2.  Both reported deployment vectors are
selected without using their held-out test sets.  The held-out evaluation
contains every non-empty subset of the three terms (full factorial ablation).
"""

from __future__ import annotations

import argparse
import ast
import json
import math
from dataclasses import asdict, replace
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt

import simulate_integrated_elevator_benchmark as queue_sim


EPS = 1e-12
EQUAL_WEIGHTS = (1 / 3, 1 / 3, 1 / 3)
MIN_QUEUE_DEPLOYMENT_WEIGHT = 0.10
MIN_STATION_DEPLOYMENT_WEIGHT = 0.10
RANDOM_POLICY_REPLICATES = 20
WEIGHT_COLUMNS = ["weight_move", "weight_occupancy", "weight_context"]
STATION_TERMS = [
    "move_utility",
    "occupancy_utility",
    "context_utility",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Train and test the latest three-term weights in both scenes."
    )
    parser.add_argument(
        "--station-terms",
        type=Path,
        default=Path("station_three_term_results/candidate_terms.csv"),
    )
    parser.add_argument(
        "--station-raw",
        type=Path,
        default=Path("training_dataset_merge_new_1102.csv"),
    )
    parser.add_argument("--queue-development-scenarios", type=int, default=180)
    parser.add_argument("--queue-test-scenarios", type=int, default=201)
    parser.add_argument("--queue-coarse-step", type=float, default=0.10)
    parser.add_argument("--queue-fine-step", type=float, default=0.025)
    parser.add_argument("--station-step", type=float, default=0.025)
    parser.add_argument("--bootstrap", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=20260911)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("two_scene_weight_training_results_v6"),
    )
    return parser.parse_args()


def simplex_weights(step: float) -> list[tuple[float, float, float]]:
    divisions = int(round(1.0 / step))
    if step <= 0 or not np.isclose(divisions * step, 1.0):
        raise ValueError("Weight step must be positive and divide 1 exactly.")
    return [
        (i / divisions, j / divisions, (divisions - i - j) / divisions)
        for i in range(divisions + 1)
        for j in range(divisions - i + 1)
    ]


def weight_key(weights: tuple[float, float, float]) -> tuple[float, float, float]:
    return tuple(round(float(value), 8) for value in weights)


def weight_distance_from_equal(row: pd.Series) -> float:
    values = row[WEIGHT_COLUMNS].to_numpy(dtype=float)
    return float(np.sum((values - 1 / 3) ** 2))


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
    frame: pd.DataFrame, weights: tuple[float, float, float]
) -> pd.DataFrame:
    scores = frame[STATION_TERMS].to_numpy(dtype=float) @ np.asarray(weights)
    scored = frame.copy()
    scored["_score"] = scores
    rows: list[dict[str, object]] = []
    for scenario_id, group in scored.groupby("scenario_id", sort=False):
        relevance = group["survey_share"].to_numpy(dtype=float)
        local_scores = group["_score"].to_numpy(dtype=float)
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
                "geometry_group": int(group["geometry_group"].iloc[0]),
                "grid_size": str(group["grid_size"].iloc[0]),
                "ndcg_at_3": ndcg,
                "choice_regret": float(relevance.max() - selected_popularity),
                "top1_accuracy": top1,
                "weighted_pairwise_accuracy": (
                    pair_correct / pair_total if pair_total > EPS else 1.0
                ),
            }
        )
    return pd.DataFrame(rows)


def load_station_terms(terms_path: Path, raw_path: Path) -> pd.DataFrame:
    """Engineer the current A/B station formula directly from raw survey rows.

    ``terms_path`` remains in the CLI only so old commands do not break; no
    previously engineered result is read or reused.
    """
    del terms_path
    raw = pd.read_csv(raw_path)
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
        raise ValueError(f"Raw station questionnaire file is missing: {missing}")
    frame = raw.copy()
    frame["grid_size"] = (
        frame["rows"].astype(int).astype(str)
        + "x"
        + frame["cols"].astype(int).astype(str)
    )
    frame["_occupied"] = frame["occupied_pos"].map(
        lambda value: tuple(sorted(int(item) for item in ast.literal_eval(str(value))))
    )
    scenario_signatures: dict[object, tuple[object, ...]] = {}
    for scenario_id, group in frame.groupby("scenario_id", sort=False):
        scenario_signatures[scenario_id] = (
            int(group.rows.iloc[0]),
            int(group.cols.iloc[0]),
            tuple(group._occupied.iloc[0]),
            tuple(sorted(group.option_pos.astype(int).tolist())),
        )
    signature_series = frame.scenario_id.map(scenario_signatures)
    frame["geometry_group"] = pd.factorize(signature_series, sort=True)[0]

    popularity_total = frame.groupby("scenario_id")["popularity_score"].transform("sum")
    frame["survey_share"] = np.where(
        popularity_total > EPS,
        frame.popularity_score / popularity_total,
        0.0,
    )

    config = queue_sim.SimulationConfig()
    maximum_path = frame.groupby("scenario_id").path_length_from_door.transform("max")
    frame["move_cost"] = np.where(
        maximum_path > EPS,
        frame.path_length_from_door / maximum_path,
        0.0,
    )
    frame["move_utility"] = 1.0 - frame.move_cost

    has_people = frame._occupied.map(bool)
    distance_m = frame.min_dist_to_occupied * config.cabin_cell_size
    scale_power = (
        config.station_personal_distance ** config.station_distance_exponent
    )
    frame["social_cost"] = np.where(
        has_people,
        scale_power
        / (
            distance_m ** config.station_distance_exponent
            + scale_power
        ),
        0.0,
    )
    frame["occupancy_utility"] = 1.0 - frame.social_cost

    frame["flow_pass_probability"] = [
        queue_sim.flow_block_probability(
            int(option), int(rows), int(cols), set(occupied)
        )
        for option, rows, cols, occupied in zip(
            frame.option_pos, frame.rows, frame.cols, frame._occupied
        )
    ]
    context_parts = [
        queue_sim.station_context_conflict_cost(
            int(option), int(rows), int(cols), config
        )
        for option, rows, cols in zip(frame.option_pos, frame.rows, frame.cols)
    ]
    frame["centrality_mismatch"] = [part[1] for part in context_parts]
    frame["flow_conflict_indicator"] = [part[2] for part in context_parts]
    frame["context_cost"] = [part[0] for part in context_parts]
    frame["context_utility"] = 1.0 - frame.context_cost
    frame = frame.drop(columns="_occupied")
    return frame


def split_station_groups(
    frame: pd.DataFrame, seed: int
) -> tuple[pd.DataFrame, pd.DataFrame, list[int]]:
    rng = np.random.default_rng(seed)
    group_grid = (
        frame.groupby("geometry_group", as_index=False)["grid_size"].first()
    )
    test_groups: list[int] = []
    for _, local in group_grid.groupby("grid_size"):
        candidates = local["geometry_group"].astype(int).to_numpy()
        rng.shuffle(candidates)
        count = max(1, int(round(0.20 * len(candidates))))
        test_groups.extend(candidates[:count].tolist())
    test_mask = frame["geometry_group"].isin(test_groups)
    return frame.loc[~test_mask].copy(), frame.loc[test_mask].copy(), sorted(test_groups)


def train_station_weights(
    development: pd.DataFrame,
    test: pd.DataFrame,
    step: float,
) -> tuple[
    tuple[float, float, float],
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
]:
    search_rows = []
    scenario_parts = []
    candidates = [*simplex_weights(step), EQUAL_WEIGHTS]
    seen: set[tuple[float, float, float]] = set()
    for weights in candidates:
        weights = weight_key(weights)
        if weights in seen:
            continue
        seen.add(weights)
        metrics = station_scenario_metrics(development, weights)
        search_rows.append(
            {
                **dict(zip(WEIGHT_COLUMNS, weights)),
                "development_ndcg_at_3": metrics.ndcg_at_3.mean(),
                "development_choice_regret": metrics.choice_regret.mean(),
                "development_top1_accuracy": metrics.top1_accuracy.mean(),
                "development_weighted_pairwise_accuracy": (
                    metrics.weighted_pairwise_accuracy.mean()
                ),
            }
        )
        metrics[WEIGHT_COLUMNS] = weights
        scenario_parts.append(metrics)
    search = pd.DataFrame(search_rows)
    search["_distance_equal"] = search.apply(weight_distance_from_equal, axis=1)
    feasible = search[
        search[WEIGHT_COLUMNS].min(axis=1)
        >= MIN_STATION_DEPLOYMENT_WEIGHT - EPS
    ]
    selected = feasible.sort_values(
        [
            "development_ndcg_at_3",
            "development_choice_regret",
            "_distance_equal",
        ],
        ascending=[False, True, True],
    ).iloc[0]
    best = tuple(float(selected[column]) for column in WEIGHT_COLUMNS)
    search = search.drop(columns="_distance_equal")

    def without_term(
        weights: tuple[float, float, float], removed_index: int
    ) -> tuple[float, float, float]:
        retained = np.asarray(weights, dtype=float)
        retained[removed_index] = 0.0
        retained /= retained.sum()
        return tuple(float(value) for value in retained)

    test_rows = []
    test_scenarios = []
    for label, weights in [
        ("Ours: learned unified three-term model", best),
        ("Ablation: terms 2+3 (without movement)", without_term(best, 0)),
        (
            "Ablation: terms 1+3 (without occupancy)",
            without_term(best, 1),
        ),
        (
            "Ablation: terms 1+2 (without context)",
            without_term(best, 2),
        ),
        ("Ablation: term 1 only (movement)", (1.0, 0.0, 0.0)),
        ("Ablation: term 2 only (occupancy)", (0.0, 1.0, 0.0)),
        ("Ablation: term 3 only (context)", (0.0, 0.0, 1.0)),
        ("Reference: equal weights", EQUAL_WEIGHTS),
    ]:
        metrics = station_scenario_metrics(test, weights)
        metrics["method"] = label
        test_scenarios.append(metrics)
        test_rows.append(
            {
                "scene": "station",
                "method": label,
                **dict(zip(WEIGHT_COLUMNS, weights)),
                "ndcg_at_3": metrics.ndcg_at_3.mean(),
                "choice_regret": metrics.choice_regret.mean(),
                "top1_accuracy": metrics.top1_accuracy.mean(),
                "weighted_pairwise_accuracy": (
                    metrics.weighted_pairwise_accuracy.mean()
                ),
                "test_scenarios": len(metrics),
                "test_groups": metrics.geometry_group.nunique(),
            }
        )
    return (
        best,
        search,
        pd.DataFrame(test_rows),
        pd.concat(test_scenarios, ignore_index=True),
    )


def queue_scenario_metrics(
    scenarios: list[queue_sim.Scenario],
    weights: tuple[float, float, float],
    strategy: str = "ours_three_term",
    random_policy_replicates: int = 1,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    config = replace(queue_sim.SimulationConfig(), queue_formula_weights=weights)
    replicate_count = (
        random_policy_replicates if strategy == "random_choice" else 1
    )
    if replicate_count < 1:
        raise ValueError("random_policy_replicates must be at least 1")
    scenario_rows = []
    episode_parts = []
    for scenario in scenarios:
        replicate_frames = []
        replicate_runs = []
        for replicate in range(replicate_count):
            episodes, _, run, _ = queue_sim.run_multi_robot_strategy(
                scenario,
                strategy,
                config,
                collect_trace=False,
                random_replicate=replicate,
            )
            frame = pd.DataFrame(episodes)
            frame["method"] = strategy
            frame["load_level"] = scenario.load_level
            frame["traffic_regime"] = scenario.traffic_regime
            frame["direction_pattern"] = scenario.direction_pattern
            frame["phase_pattern"] = scenario.phase_pattern
            frame["matched_group_id"] = scenario.seed
            frame["random_policy_replicate"] = replicate
            replicate_frames.append(frame)
            replicate_runs.append(run)
        scenario_frame = pd.concat(replicate_frames, ignore_index=True)
        episode_parts.append(scenario_frame)
        scenario_rows.append(
            {
                "scenario_id": scenario.scenario_id,
                "matched_group_id": scenario.seed,
                "load_level": scenario.load_level,
                "traffic_regime": scenario.traffic_regime,
                "direction_pattern": scenario.direction_pattern,
                "phase_pattern": scenario.phase_pattern,
                "mean_total_trip_time": scenario_frame.total_trip_time.mean(),
                "mean_social_exposure": (
                    scenario_frame.social_exposure_until_boarding.mean()
                ),
                "p95_total_trip_time": scenario_frame.total_trip_time.quantile(0.95),
                "makespan": float(
                    np.mean([run["makespan"] for run in replicate_runs])
                ),
                "completion_rate": float(
                    np.mean([run["completion_rate"] for run in replicate_runs])
                ),
                "random_policy_replicates": replicate_count,
            }
        )
    return pd.DataFrame(scenario_rows), pd.concat(episode_parts, ignore_index=True)


def queue_scenario_design_audit(
    development: list[queue_sim.Scenario],
    selection: list[queue_sim.Scenario],
    test: list[queue_sim.Scenario],
    config: queue_sim.SimulationConfig,
) -> tuple[pd.DataFrame, dict[str, object]]:
    """Describe every independent scene and verify the requested coverage."""
    rows: list[dict[str, object]] = []
    for split, scenarios in (
        ("development", development),
        ("selection", selection),
        ("test", test),
    ):
        for scenario in scenarios:
            features = queue_sim.candidate_features(scenario, config)
            floor6_queue = [
                passenger
                for passenger in scenario.passengers
                if passenger.initial_status == "waiting"
                and passenger.origin == scenario.robot_origin
            ]
            rows.append(
                {
                    "split": split,
                    "scenario_id": scenario.scenario_id,
                    "seed": scenario.seed,
                    "scenario_hash": queue_sim.scenario_hash(scenario),
                    "content_hash": queue_sim.scenario_content_hash(scenario),
                    "load_level": scenario.load_level,
                    "traffic_regime": scenario.traffic_regime,
                    "first_robot_direction": scenario.robots[0].direction,
                    "up_robot_count": sum(
                        robot.direction == 1 for robot in scenario.robots
                    ),
                    "down_robot_count": sum(
                        robot.direction == -1 for robot in scenario.robots
                    ),
                    "unique_robot_destination_count": len(
                        {robot.destination for robot in scenario.robots}
                    ),
                    "robot_destinations": ",".join(
                        str(robot.destination) for robot in scenario.robots
                    ),
                    "direction_pattern": scenario.direction_pattern,
                    "compatible_elevator_count": scenario.direction_pattern.count("C"),
                    "phase_pattern": scenario.phase_pattern,
                    "moving_elevator_count": scenario.phase_pattern.count("M"),
                    "initial_floor6_queue_total": len(floor6_queue),
                    "initial_floor6_up_share": (
                        sum(passenger.direction == 1 for passenger in floor6_queue)
                        / len(floor6_queue)
                        if floor6_queue
                        else float("nan")
                    ),
                    "initial_onboard_total": sum(
                        passenger.initial_status == "onboard"
                        for passenger in scenario.passengers
                    ),
                    "initial_other_floor_waiting_total": sum(
                        passenger.initial_status == "waiting"
                        and passenger.origin != scenario.robot_origin
                        for passenger in scenario.passengers
                    ),
                    "future_passenger_total": sum(
                        passenger.initial_status == "future"
                        for passenger in scenario.passengers
                    ),
                    "configured_future_arrival_rate": (
                        queue_sim.traffic_arrival_rate(
                            scenario.traffic_regime, config
                        )
                    ),
                    "initial_floor_distance_spread": (
                        max(feature.car_floor_distance for feature in features)
                        - min(feature.car_floor_distance for feature in features)
                    ),
                    "initial_arrival_diagnostic_spread": (
                        max(feature.predicted_compatible_arrival for feature in features)
                        - min(feature.predicted_compatible_arrival for feature in features)
                    ),
                    "initial_queue_spread": (
                        max(feature.queue_length for feature in features)
                        - min(feature.queue_length for feature in features)
                    ),
                    **{
                        f"elevator_{elevator.elevator_id + 1}_floor": elevator.floor
                        for elevator in scenario.elevators
                    },
                    **{
                        f"elevator_{elevator.elevator_id + 1}_direction": elevator.direction
                        for elevator in scenario.elevators
                    },
                    **{
                        f"elevator_{elevator.elevator_id + 1}_phase": elevator.phase
                        for elevator in scenario.elevators
                    },
                    **{
                        f"door_{feature.elevator_id + 1}_queue": feature.queue_length
                        for feature in features
                    },
                }
            )
    frame = pd.DataFrame(rows)
    summary: dict[str, object] = {}
    for split in ("development", "selection", "test"):
        part = frame[frame.split == split]
        summary[split] = {
            "scenario_count": int(len(part)),
            "unique_seed_count": int(part.seed.nunique()),
            "unique_content_hash_count": int(part.content_hash.nunique()),
            "load_counts": part.load_level.value_counts().sort_index().to_dict(),
            "traffic_counts": part.traffic_regime.value_counts().sort_index().to_dict(),
            "floor6_queue_by_traffic": {
                regime: {
                    "mean_per_scenario": float(
                        group.initial_floor6_queue_total.mean()
                    ),
                    "mean_per_door": float(
                        group.initial_floor6_queue_total.mean()
                        / config.elevator_count
                    ),
                    "minimum_total": int(
                        group.initial_floor6_queue_total.min()
                    ),
                    "maximum_total": int(
                        group.initial_floor6_queue_total.max()
                    ),
                }
                for regime, group in part.groupby("traffic_regime")
            },
            "onboard_by_traffic": {
                regime: {
                    "mean_per_scenario": float(group.initial_onboard_total.mean()),
                    "mean_per_car": float(
                        group.initial_onboard_total.mean()
                        / config.elevator_count
                    ),
                    "maximum_total": int(group.initial_onboard_total.max()),
                }
                for regime, group in part.groupby("traffic_regime")
            },
            "future_arrivals_by_traffic": {
                regime: {
                    "mean_per_scenario": float(group.future_passenger_total.mean()),
                    "configured_rate_per_second": float(
                        group.configured_future_arrival_rate.iloc[0]
                    ),
                }
                for regime, group in part.groupby("traffic_regime")
            },
            "all_robot_destinations_unique": bool(
                part.unique_robot_destination_count.eq(
                    config.robots_per_scenario
                ).all()
            ),
            "first_robot_direction_counts": {
                str(key): int(value)
                for key, value in part.first_robot_direction.value_counts()
                .sort_index()
                .items()
            },
            "direction_pattern_counts": part.direction_pattern.value_counts()
            .sort_index()
            .to_dict(),
            "phase_pattern_counts": part.phase_pattern.value_counts()
            .sort_index()
            .to_dict(),
            "mean_initial_arrival_diagnostic_spread": float(
                part.initial_arrival_diagnostic_spread.mean()
            ),
            "median_initial_arrival_diagnostic_spread": float(
                part.initial_arrival_diagnostic_spread.median()
            ),
        }
    summary["development_test_content_hash_overlap"] = int(
        len(
            set(frame.loc[frame.split == "development", "content_hash"])
            & set(frame.loc[frame.split == "test", "content_hash"])
        )
    )
    split_hashes = {
        split: set(frame.loc[frame.split == split, "content_hash"])
        for split in ("development", "selection", "test")
    }
    summary["all_pairwise_content_hash_overlaps"] = {
        f"{left}_{right}": int(len(split_hashes[left] & split_hashes[right]))
        for left, right in (
            ("development", "selection"),
            ("development", "test"),
            ("selection", "test"),
        )
    }
    return frame, summary


def save_queue_design_figure(
    output_dir: Path, audit: pd.DataFrame
) -> None:
    figure, axes = plt.subplots(2, 2, figsize=(11.5, 7.5))
    specifications = [
        ("load_level", list(queue_sim.LOAD_LEVELS), "Initial cabin load"),
        ("traffic_regime", list(queue_sim.TRAFFIC_REGIMES), "Traffic regime"),
        ("compatible_elevator_count", list(range(4)), "Compatible cars"),
        ("moving_elevator_count", [1, 2, 3], "Initially moving cars"),
    ]
    for axis, (column, order, title) in zip(axes.flat, specifications):
        x = np.arange(len(order), dtype=float)
        for offset, split in (
            (-0.24, "development"),
            (0.0, "selection"),
            (0.24, "test"),
        ):
            counts = (
                audit.loc[audit.split == split, column]
                .value_counts(normalize=True)
                .reindex(order, fill_value=0.0)
            )
            axis.bar(x + offset, counts.to_numpy(), width=0.22, label=split)
        axis.set_xticks(x, [str(value) for value in order])
        axis.set_ylim(0.0, 0.65)
        axis.set_ylabel("Scenario proportion")
        axis.set_title(title)
        axis.grid(axis="y", alpha=0.25)
    axes[0, 0].legend(frameon=False)
    figure.suptitle("Independent stratified queue-scenario design")
    figure.tight_layout()
    for suffix in ("png", "pdf"):
        figure.savefig(
            output_dir / f"figures/figure_9_scenario_design_distribution.{suffix}",
            dpi=220,
            bbox_inches="tight",
        )
    plt.close(figure)


def summarize_queue_development(
    scenario_metrics: pd.DataFrame,
    weights: tuple[float, float, float],
) -> dict[str, float]:
    return {
        **dict(zip(WEIGHT_COLUMNS, weights)),
        "development_mean_total_trip_time": (
            scenario_metrics.mean_total_trip_time.mean()
        ),
        "development_mean_social_exposure": (
            scenario_metrics.mean_social_exposure.mean()
        ),
        "development_mean_makespan": scenario_metrics.makespan.mean(),
        "development_completion_rate": scenario_metrics.completion_rate.mean(),
    }


def train_queue_weights(
    development: list[queue_sim.Scenario],
    selection: list[queue_sim.Scenario],
    test: list[queue_sim.Scenario],
    coarse_step: float,
    fine_step: float,
) -> tuple[
    tuple[float, float, float],
    tuple[float, float, float],
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
    pd.DataFrame,
]:
    cache: dict[tuple[float, float, float], pd.DataFrame] = {}

    def evaluate(weights: tuple[float, float, float]) -> dict[str, float]:
        key = weight_key(weights)
        if key not in cache:
            cache[key], _ = queue_scenario_metrics(development, key)
        return summarize_queue_development(cache[key], key)

    equal_summary = evaluate(EQUAL_WEIGHTS)
    coarse = simplex_weights(coarse_step)
    coarse_rows = []
    for index, weights in enumerate(coarse, start=1):
        coarse_rows.append(evaluate(weights))
        if index % 10 == 0 or index == len(coarse):
            print(f"Queue coarse search {index}/{len(coarse)}", flush=True)
    coarse_frame = pd.DataFrame(coarse_rows)
    coarse_best_row = coarse_frame.sort_values(
        ["development_mean_total_trip_time", "development_mean_makespan"]
    ).iloc[0]
    coarse_best = np.array(
        [coarse_best_row[column] for column in WEIGHT_COLUMNS], dtype=float
    )
    fine = [
        weights
        for weights in simplex_weights(fine_step)
        if np.max(np.abs(np.asarray(weights) - coarse_best)) <= coarse_step + EPS
    ]
    fine_rows = []
    for index, weights in enumerate(fine, start=1):
        fine_rows.append(evaluate(weights))
        if index % 20 == 0 or index == len(fine):
            print(f"Queue fine search {index}/{len(fine)}", flush=True)
    search = (
        pd.DataFrame([equal_summary, *coarse_rows, *fine_rows])
        .drop_duplicates(WEIGHT_COLUMNS)
        .reset_index(drop=True)
    )
    search["_distance_equal"] = search.apply(weight_distance_from_equal, axis=1)
    feasible = search[
        (search.development_completion_rate >= 1.0 - EPS)
        & (
            search[WEIGHT_COLUMNS].min(axis=1)
            >= MIN_QUEUE_DEPLOYMENT_WEIGHT - EPS
        )
    ]
    if feasible.empty:
        raise RuntimeError("No complete queue weight meets the positive-weight rule.")
    # Avoid selecting a discontinuous decision rule from one lucky panel.  A
    # near-optimal shortlist is formed on development data, then ranked by the
    # pooled mean over a second, disjoint stability-selection panel.  The final
    # test panel is never touched here.
    development_best = float(feasible.development_mean_total_trip_time.min())
    shortlist = feasible[
        feasible.development_mean_total_trip_time <= development_best + 0.15
    ].copy()
    selection_rows: list[dict[str, float]] = []
    for index, row in enumerate(shortlist.itertuples(index=False), start=1):
        weights = (
            float(row.weight_move),
            float(row.weight_occupancy),
            float(row.weight_context),
        )
        selection_metrics, _ = queue_scenario_metrics(selection, weights)
        selection_summary = summarize_queue_development(
            selection_metrics, weights
        )
        selection_rows.append(
            {
                **dict(zip(WEIGHT_COLUMNS, weights)),
                "selection_mean_total_trip_time": selection_summary[
                    "development_mean_total_trip_time"
                ],
                "selection_mean_makespan": selection_summary[
                    "development_mean_makespan"
                ],
            }
        )
        if index % 5 == 0 or index == len(shortlist):
            print(
                f"Queue stability selection {index}/{len(shortlist)}",
                flush=True,
            )
    selection_frame = pd.DataFrame(selection_rows)
    shortlist = shortlist.merge(selection_frame, on=WEIGHT_COLUMNS, how="left")
    shortlist["pooled_selection_trip_time"] = 0.5 * (
        shortlist.development_mean_total_trip_time
        + shortlist.selection_mean_total_trip_time
    )
    shortlist["pooled_selection_makespan"] = 0.5 * (
        shortlist.development_mean_makespan
        + shortlist.selection_mean_makespan
    )
    recommended_row = shortlist.sort_values(
        [
            "pooled_selection_trip_time",
            "pooled_selection_makespan",
            "_distance_equal",
        ]
    ).iloc[0]
    development_only_candidates = search.sort_values(
        [
            "development_mean_total_trip_time",
            "development_mean_makespan",
            "_distance_equal",
        ]
    )
    development_only_row = development_only_candidates.iloc[0]
    time_best = tuple(
        float(development_only_row[column]) for column in WEIGHT_COLUMNS
    )
    recommended = tuple(
        float(recommended_row[column]) for column in WEIGHT_COLUMNS
    )
    search = search.merge(selection_frame, on=WEIGHT_COLUMNS, how="left")
    search["stability_shortlisted"] = search.selection_mean_total_trip_time.notna()
    search["pooled_selection_trip_time"] = 0.5 * (
        search.development_mean_total_trip_time
        + search.selection_mean_total_trip_time
    )
    search = search.drop(columns="_distance_equal")

    def without_term(
        weights: tuple[float, float, float], removed_index: int
    ) -> tuple[float, float, float]:
        retained = np.asarray(weights, dtype=float)
        retained[removed_index] = 0.0
        retained /= retained.sum()
        return tuple(float(value) for value in retained)

    test_definitions = [
        ("Ours: learned unified three-term model", "ours_three_term", recommended),
        (
            "Diagnostic: development-only time-minimum weights",
            "ours_three_term",
            time_best,
        ),
        ("Reference: equal weights", "ours_three_term", EQUAL_WEIGHTS),
        (
            "Ablation: terms 2+3 (without movement)",
            "ours_three_term",
            without_term(recommended, 0),
        ),
        (
            "Ablation: terms 1+3 (without occupancy)",
            "ours_three_term",
            without_term(recommended, 1),
        ),
        (
            "Ablation: terms 1+2 (without context)",
            "ours_three_term",
            without_term(recommended, 2),
        ),
        ("Ablation: term 1 only (movement)", "ours_three_term", (1.0, 0.0, 0.0)),
        ("Ablation: term 2 only (occupancy)", "ours_three_term", (0.0, 1.0, 0.0)),
        ("Ablation: term 3 only (context)", "ours_three_term", (0.0, 0.0, 1.0)),
        ("Baseline: minimax of three terms", "minimax_three_term", recommended),
        ("Baseline: nearest elevator door", "nearest_door", EQUAL_WEIGHTS),
        ("Baseline: shortest visible queue", "shortest_queue", EQUAL_WEIGHTS),
        ("Baseline: nearest car floor", "nearest_car_floor", EQUAL_WEIGHTS),
        ("Baseline: random choice", "random_choice", EQUAL_WEIGHTS),
        ("Lower bound: full-information one-step oracle", "hindsight_oracle", EQUAL_WEIGHTS),
    ]
    test_rows = []
    test_scenario_parts = []
    test_episode_parts = []
    for label, strategy, weights in test_definitions:
        random_policy_replicates = (
            RANDOM_POLICY_REPLICATES if strategy == "random_choice" else 1
        )
        scenario_metrics, episodes = queue_scenario_metrics(
            test,
            weights,
            strategy=strategy,
            random_policy_replicates=random_policy_replicates,
        )
        scenario_metrics["method"] = label
        episodes["method"] = label
        test_scenario_parts.append(scenario_metrics)
        test_episode_parts.append(episodes)
        test_rows.append(
            {
                "scene": "queue",
                "method": label,
                **dict(zip(WEIGHT_COLUMNS, weights)),
                "mean_total_trip_time": episodes.total_trip_time.mean(),
                "p95_total_trip_time": episodes.total_trip_time.quantile(0.95),
                "mean_social_exposure": (
                    episodes.social_exposure_until_boarding.mean()
                ),
                "mean_makespan": scenario_metrics.makespan.mean(),
                "completion_rate": episodes.completed.mean(),
                "test_scenarios": len(test),
                "test_robot_tasks": len(episodes),
                "random_policy_replicates": random_policy_replicates,
            }
        )
    return (
        recommended,
        time_best,
        search,
        pd.DataFrame(test_rows),
        pd.concat(test_scenario_parts, ignore_index=True),
        pd.concat(test_episode_parts, ignore_index=True),
    )


def paired_bootstrap(
    frame: pd.DataFrame,
    reference: str,
    metrics: list[str],
    bootstrap: int,
    seed: int,
    cluster_column: str = "scenario_id",
) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    clustered = (
        frame.groupby([cluster_column, "method"], as_index=False)[metrics].mean()
    )
    pivoted = {
        metric: clustered.pivot(
            index=cluster_column, columns="method", values=metric
        )
        for metric in metrics
    }
    methods = sorted(clustered.method.unique())
    rows = []
    for method in methods:
        if method == reference:
            continue
        row: dict[str, object] = {
            "reference": reference,
            "method": method,
        }
        for metric in metrics:
            pivot = pivoted[metric].dropna(subset=[reference, method])
            differences = (
                pivot[method].to_numpy(dtype=float)
                - pivot[reference].to_numpy(dtype=float)
            )
            samples = differences[
                rng.integers(0, len(differences), size=(bootstrap, len(differences)))
            ].mean(axis=1)
            row[f"delta_{metric}"] = float(differences.mean())
            row[f"delta_{metric}_ci_low"] = float(np.quantile(samples, 0.025))
            row[f"delta_{metric}_ci_high"] = float(np.quantile(samples, 0.975))
        rows.append(row)
    return pd.DataFrame(rows)


def save_figures(
    output_dir: Path,
    station_weights: tuple[float, float, float],
    queue_weights: tuple[float, float, float],
    queue_search: pd.DataFrame,
    queue_test: pd.DataFrame,
    station_search: pd.DataFrame,
    station_test: pd.DataFrame,
) -> None:
    figure_dir = output_dir / "figures"
    figure_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "figure.dpi": 120,
        }
    )

    labels = ["Movement", "Occupancy pressure", "Context conflict"]
    x = np.arange(3)
    figure, axis = plt.subplots(figsize=(8.2, 5.2))
    axis.bar(
        x - 0.18,
        queue_weights,
        0.36,
        label="Queue",
        color="#0072B2",
    )
    axis.bar(x + 0.18, station_weights, 0.36, label="Station", color="#E69F00")
    axis.set_xticks(x, labels)
    axis.set_ylim(0, 1)
    axis.set_ylabel("Validated deployment weight")
    axis.set_title("Unified-model weights for the two scenes")
    axis.legend(frameon=False)
    axis.grid(axis="y", color="#DDDDDD")
    figure.tight_layout()
    figure.savefig(figure_dir / "figure_1_learned_weights.png", dpi=300)
    figure.savefig(figure_dir / "figure_1_learned_weights.pdf")
    plt.close(figure)

    figure, axis = plt.subplots(figsize=(8.2, 5.4))
    scatter = axis.scatter(
        queue_search.development_mean_total_trip_time,
        queue_search.development_mean_social_exposure,
        c=queue_search.weight_occupancy,
        cmap="viridis",
        alpha=0.75,
    )
    selected = queue_search[
        np.logical_and.reduce(
            [
                np.isclose(queue_search[column], value)
                for column, value in zip(WEIGHT_COLUMNS, queue_weights)
            ]
        )
    ].iloc[0]
    axis.scatter(
        [selected.development_mean_total_trip_time],
        [selected.development_mean_social_exposure],
        marker="*",
        s=240,
        color="#D55E00",
        edgecolor="#222222",
        label="Recommended",
    )
    axis.set_xlabel("Development mean robot trip time (s)")
    axis.set_ylabel("Development mean social exposure (s)")
    axis.set_title("Queue weight search: time and observed social-exposure outcome")
    axis.grid(color="#DDDDDD")
    axis.legend(frameon=False)
    figure.colorbar(scatter, ax=axis, label="Current-crowding weight")
    figure.tight_layout()
    figure.savefig(figure_dir / "figure_2_queue_weight_search.png", dpi=300)
    figure.savefig(figure_dir / "figure_2_queue_weight_search.pdf")
    plt.close(figure)

    figure, axes = plt.subplots(1, 2, figsize=(15.0, 8.2))
    ordered = queue_test.sort_values("mean_total_trip_time")
    axes[0].barh(
        ordered.method,
        ordered.mean_total_trip_time,
        color=[
            "#0072B2"
            if method == "Ours: learned unified three-term model"
            else "#AAAAAA"
            for method in ordered.method
        ],
    )
    axes[0].set_xlabel("Held-out mean trip time (s)")
    axes[0].grid(axis="x", color="#DDDDDD")
    station_ordered = station_test.sort_values("ndcg_at_3")
    axes[1].barh(
        station_ordered.method,
        station_ordered.ndcg_at_3,
        color=[
            "#E69F00" if method == "Ours: learned unified three-term model" else "#AAAAAA"
            for method in station_ordered.method
        ],
    )
    axes[1].set_xlabel("Held-out questionnaire NDCG@3")
    # Bar lengths must start at the true zero; a truncated axis would visually
    # exaggerate the ablation gaps.
    axes[1].set_xlim(0.0, 1.0)
    axes[1].grid(axis="x", color="#DDDDDD")
    figure.suptitle("Held-out performance; test sets were not used for weight selection")
    figure.tight_layout()
    figure.savefig(figure_dir / "figure_3_heldout_performance.png", dpi=300)
    figure.savefig(figure_dir / "figure_3_heldout_performance.pdf")
    plt.close(figure)

    top_station = station_search.sort_values(
        ["development_ndcg_at_3", "development_choice_regret"],
        ascending=[False, True],
    ).head(80)
    figure, axis = plt.subplots(figsize=(8.2, 5.4))
    scatter = axis.scatter(
        top_station.development_choice_regret,
        top_station.development_ndcg_at_3,
        c=top_station.weight_occupancy,
        cmap="plasma",
        alpha=0.8,
    )
    axis.set_xlabel("Development choice regret (lower is better)")
    axis.set_ylabel("Development NDCG@3 (higher is better)")
    axis.set_title("Top station-weight candidates")
    axis.grid(color="#DDDDDD")
    figure.colorbar(scatter, ax=axis, label="Current-crowding weight")
    figure.tight_layout()
    figure.savefig(figure_dir / "figure_4_station_weight_search.png", dpi=300)
    figure.savefig(figure_dir / "figure_4_station_weight_search.pdf")
    plt.close(figure)

    ablation_pattern = r"Ours:|Ablation:"
    queue_ablation = queue_test[
        queue_test.method.str.contains(ablation_pattern, regex=True)
    ].sort_values("mean_total_trip_time")
    station_ablation = station_test[
        station_test.method.str.contains(ablation_pattern, regex=True)
    ].sort_values("ndcg_at_3")
    figure, axes = plt.subplots(1, 2, figsize=(15.0, 7.2))
    axes[0].barh(
        queue_ablation.method,
        queue_ablation.mean_total_trip_time,
        color=["#0072B2" if value.startswith("Ours:") else "#AAAAAA" for value in queue_ablation.method],
    )
    axes[0].set_xlabel("Mean robot trip time (s); lower is better")
    axes[0].set_title("Queue: complete factorial ablation")
    axes[0].grid(axis="x", color="#DDDDDD")
    axes[1].barh(
        station_ablation.method,
        station_ablation.ndcg_at_3,
        color=["#E69F00" if value.startswith("Ours:") else "#AAAAAA" for value in station_ablation.method],
    )
    axes[1].set_xlim(0.0, 1.0)
    axes[1].set_xlabel("Questionnaire NDCG@3; higher is better")
    axes[1].set_title("Station: complete factorial ablation")
    axes[1].grid(axis="x", color="#DDDDDD")
    figure.tight_layout()
    figure.savefig(figure_dir / "figure_5_complete_ablation.png", dpi=300)
    figure.savefig(figure_dir / "figure_5_complete_ablation.pdf")
    plt.close(figure)


def markdown_table(frame: pd.DataFrame, columns: list[str]) -> str:
    local = frame[columns].copy()
    for column in local.columns:
        if pd.api.types.is_numeric_dtype(local[column]):
            local[column] = local[column].map(lambda value: f"{value:.4f}")
    header = "| " + " | ".join(local.columns) + " |"
    divider = "| " + " | ".join(["---"] * len(local.columns)) + " |"
    rows = [
        "| " + " | ".join(str(value) for value in row) + " |"
        for row in local.itertuples(index=False, name=None)
    ]
    return "\n".join([header, divider, *rows])


def save_paired_ablation_figure(
    output_dir: Path,
    queue_pairs: pd.DataFrame,
    station_pairs: pd.DataFrame,
) -> None:
    """Plot paired 95% intervals for every proper three-term subset."""
    methods = [
        "Ablation: terms 2+3 (without movement)",
        "Ablation: terms 1+3 (without occupancy)",
        "Ablation: terms 1+2 (without context)",
        "Ablation: term 1 only (movement)",
        "Ablation: term 2 only (occupancy)",
        "Ablation: term 3 only (context)",
    ]
    short = ["2+3", "1+3", "1+2", "1 only", "2 only", "3 only"]
    queue = queue_pairs.set_index("method").loc[methods]
    station = station_pairs.set_index("method").loc[methods]
    figure, axes = plt.subplots(1, 2, figsize=(12.5, 5.6))
    y = np.arange(len(methods))
    queue_mean = queue.delta_mean_total_trip_time.to_numpy(dtype=float)
    axes[0].errorbar(
        queue_mean,
        y,
        xerr=np.vstack(
            [
                queue_mean - queue.delta_mean_total_trip_time_ci_low.to_numpy(dtype=float),
                queue.delta_mean_total_trip_time_ci_high.to_numpy(dtype=float) - queue_mean,
            ]
        ),
        fmt="o",
        color="#0072B2",
        capsize=3,
    )
    axes[0].axvline(0.0, color="#333333", linewidth=1)
    axes[0].set_yticks(y, short)
    axes[0].invert_yaxis()
    axes[0].set_xlabel("Ablation minus Ours: mean trip time (s)")
    axes[0].set_title("Queue paired 95% bootstrap intervals")
    axes[0].grid(axis="x", color="#DDDDDD")
    station_mean = station.delta_ndcg_at_3.to_numpy(dtype=float)
    axes[1].errorbar(
        station_mean,
        y,
        xerr=np.vstack(
            [
                station_mean - station.delta_ndcg_at_3_ci_low.to_numpy(dtype=float),
                station.delta_ndcg_at_3_ci_high.to_numpy(dtype=float) - station_mean,
            ]
        ),
        fmt="o",
        color="#E69F00",
        capsize=3,
    )
    axes[1].axvline(0.0, color="#333333", linewidth=1)
    axes[1].set_yticks(y, short)
    axes[1].invert_yaxis()
    axes[1].set_xlabel("Ablation minus Ours: NDCG@3")
    axes[1].set_title("Station paired 95% bootstrap intervals")
    axes[1].grid(axis="x", color="#DDDDDD")
    figure.tight_layout()
    figure_dir = output_dir / "figures"
    figure.savefig(figure_dir / "figure_6_paired_ablation_intervals.png", dpi=300)
    figure.savefig(figure_dir / "figure_6_paired_ablation_intervals.pdf")
    plt.close(figure)


def station_leave_one_grid_out(
    frame: pd.DataFrame,
    step: float,
) -> pd.DataFrame:
    """Train on other grid sizes and evaluate a completely unseen size."""
    candidates = [
        weight_key(weights)
        for weights in simplex_weights(step)
        if min(weights) >= MIN_STATION_DEPLOYMENT_WEIGHT - EPS
    ]
    rows: list[dict[str, object]] = []
    for held_out in sorted(frame.grid_size.unique()):
        train = frame[frame.grid_size != held_out]
        test = frame[frame.grid_size == held_out]
        ranked: list[tuple[float, float, float, tuple[float, float, float]]] = []
        for weights in candidates:
            metrics = station_scenario_metrics(train, weights)
            ranked.append(
                (
                    -float(metrics.ndcg_at_3.mean()),
                    float(metrics.choice_regret.mean()),
                    float(np.sum((np.asarray(weights) - 1 / 3) ** 2)),
                    weights,
                )
            )
        best = min(ranked)[3]
        for method, weights in [
            ("Cross-grid learned model", best),
            ("Equal-weight reference", EQUAL_WEIGHTS),
        ]:
            metrics = station_scenario_metrics(test, weights)
            rows.append(
                {
                    "held_out_grid": held_out,
                    "method": method,
                    **dict(zip(WEIGHT_COLUMNS, weights)),
                    "test_scenarios": len(metrics),
                    "ndcg_at_3": metrics.ndcg_at_3.mean(),
                    "choice_regret": metrics.choice_regret.mean(),
                    "top1_accuracy": metrics.top1_accuracy.mean(),
                    "weighted_pairwise_accuracy": metrics.weighted_pairwise_accuracy.mean(),
                }
            )
    return pd.DataFrame(rows)


def save_cross_grid_figure(output_dir: Path, cross_grid: pd.DataFrame) -> None:
    figure_dir = output_dir / "figures"
    figure_dir.mkdir(parents=True, exist_ok=True)
    pivot = cross_grid.pivot(index="held_out_grid", columns="method", values="ndcg_at_3")
    figure, axis = plt.subplots(figsize=(8.6, 5.4))
    x = np.arange(len(pivot))
    width = 0.36
    axis.bar(
        x - width / 2,
        pivot["Cross-grid learned model"],
        width,
        label="Learned on other sizes",
        color="#E69F00",
    )
    axis.bar(
        x + width / 2,
        pivot["Equal-weight reference"],
        width,
        label="Equal weights",
        color="#999999",
    )
    axis.set_xticks(x, pivot.index)
    axis.set_ylim(0.0, 1.0)
    axis.set_xlabel("Completely held-out grid size")
    axis.set_ylabel("Questionnaire NDCG@3")
    axis.set_title("Station formula: leave-one-grid-size-out generalization")
    axis.grid(axis="y", color="#DDDDDD")
    axis.legend(frameon=False)
    figure.tight_layout()
    figure.savefig(figure_dir / "figure_7_cross_grid_generalization.png", dpi=300)
    figure.savefig(figure_dir / "figure_7_cross_grid_generalization.pdf")
    plt.close(figure)


def save_queue_load_figure(output_dir: Path, load_summary: pd.DataFrame) -> None:
    methods = [
        "Ours: learned unified three-term model",
        "Ablation: term 2 only (occupancy)",
        "Ablation: term 3 only (context)",
        "Baseline: random choice",
        "Lower bound: full-information one-step oracle",
    ]
    local = load_summary[load_summary.method.isin(methods)].copy()
    levels = ["low", "medium", "high"]
    figure, axis = plt.subplots(figsize=(10.5, 5.8))
    for method in methods:
        values = (
            local[local.method == method]
            .set_index("load_level")
            .reindex(levels)
            .mean_total_trip_time
        )
        axis.plot(levels, values, marker="o", linewidth=2, label=method)
    axis.set_xlabel("Initial cabin load")
    axis.set_ylabel("Mean robot trip time (s)")
    axis.set_title("Queue performance stratified by controlled load")
    axis.grid(color="#DDDDDD")
    axis.legend(frameon=False, fontsize=8)
    figure.tight_layout()
    figure_dir = output_dir / "figures"
    figure.savefig(figure_dir / "figure_8_queue_load_stratification.png", dpi=300)
    figure.savefig(figure_dir / "figure_8_queue_load_stratification.pdf")
    plt.close(figure)


def write_report_legacy(
    output_dir: Path,
    args: argparse.Namespace,
    station_weights: tuple[float, float, float],
    station_training_weights: tuple[float, float, float],
    station_candidate_accepted: bool,
    queue_weights: tuple[float, float, float],
    queue_training_weights: tuple[float, float, float],
    queue_candidate_accepted: bool,
    queue_time_weights: tuple[float, float, float],
    station_development: pd.DataFrame,
    station_test_frame: pd.DataFrame,
    station_test: pd.DataFrame,
    queue_test: pd.DataFrame,
    queue_pairs: pd.DataFrame,
    station_pairs: pd.DataFrame,
    queue_development_count: int,
    queue_test_count: int,
) -> None:
    report_config = queue_sim.SimulationConfig()
    queue_table = markdown_table(
        queue_test,
        [
            "method",
            "mean_total_trip_time",
            "p95_total_trip_time",
            "mean_social_exposure",
            "mean_makespan",
            "completion_rate",
        ],
    )
    station_table = markdown_table(
        station_test,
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
        [
            "method",
            "delta_mean_total_trip_time",
            "delta_mean_total_trip_time_ci_low",
            "delta_mean_total_trip_time_ci_high",
            "delta_mean_social_exposure",
            "delta_mean_social_exposure_ci_low",
            "delta_mean_social_exposure_ci_high",
            "delta_mean_social_exposure",
            "delta_mean_social_exposure_ci_low",
            "delta_mean_social_exposure_ci_high",
        ],
    )
    station_pair_table = markdown_table(
        station_pairs,
        [
            "method",
            "delta_ndcg_at_3",
            "delta_ndcg_at_3_ci_low",
            "delta_ndcg_at_3_ci_high",
            "delta_choice_regret",
            "delta_choice_regret_ci_low",
            "delta_choice_regret_ci_high",
            "delta_top1_accuracy",
            "delta_top1_accuracy_ci_low",
            "delta_top1_accuracy_ci_high",
        ],
    )
    report = f"""# 两场景三项公式权重训练报告

## 1. 最终建议

统一公式仍为

$$
J_s(c)=w_{{m}}^s\\psi_{{\\mathrm{{move}}}}^s(c)
+w_{{s}}^s\\psi_{{\\mathrm{{social}}}}^s(c)
+w_{{f}}^s\\psi_{{\\mathrm{{future}}}}^s(c),
\\qquad
w_{{m}}^s+w_{{s}}^s+w_{{f}}^s=1.
$$

三个分项统一采用当前候选集合内的区间归一化：

$$
\\psi_k^s(c)=
\\begin{{cases}}
\\dfrac{{T_k^s(c)-T_{{k,\\min}}^s}}{{T_{{k,\\max}}^s-T_{{k,\\min}}^s}},
&T_{{k,\\max}}^s>T_{{k,\\min}}^s,\\\\
0,&T_{{k,\\max}}^s=T_{{k,\\min}}^s.
\\end{{cases}}
$$

这样三项的有效候选范围均为 $[0,1]$；不能区分候选的常数项自动为零。排队移动项使用固定观察点到电梯门中心的距离，不使用到队尾距离。当前三门中心距为 {report_config.door_center_spacing:.1f} m，观察点为 $({report_config.robot_observation_x:.2f},{report_config.robot_start_y:.2f})$ m。

仿真不再把上下客视为瞬时事件。普通乘客进入或离开轿厢按 {report_config.passenger_transfer_time:.1f} s/人，机器人登梯按 {report_config.robot_transfer_time:.1f} s；门开启 {report_config.door_open_time:.1f} s、最低开门停留 {report_config.door_dwell_time:.1f} s、关门 {report_config.door_close_time:.1f} s。若人员交换尚未完成，关门时刻自动后移。低、中、高负载场景分别以每梯初始 1–3、4–6、7–9 人生成；每个场景使用独立电梯状态、外部人流和机器人任务，不再复制负载三元组。

开门期间严格按电梯当前服务方向接纳 agent：上行仅接纳目标楼层更高者，下行仅接纳目标楼层更低者，反向者留在原队列等待换向。普通乘客 1 秒/人的基线采用 [CTBUH 电梯交通仿真论文](https://global.ctbuh.org/resources/papers/1938-Siikonen_2014_ElevatorUseDuringConstructionTimeofTallBuildings.pdf) 的示例；开门 1.9 秒和关门 2.6 秒采用 [CTBUH/Sematic 门系统研究](https://global.ctbuh.org/resources/papers/1926-Personeni_2014_DoorTechnologyforHighRiseApplications.pdf) 的住宅/办公参数。最低保持 2 秒和机器人 3 秒是本研究假设，而非标准规定。

两个场景使用相同公式结构，但任务目标和监督数据不同，因此使用场景条件权重：

| 场景 | 移动权重 | 社交权重 | 后续任务权重 | 训练目标 |
|---|---:|---:|---:|---|
| 排队选梯 | {queue_weights[0]:.3f} | {queue_weights[1]:.3f} | {queue_weights[2]:.3f} | 最小化机器人释放至目标层的总耗时；社交暴露作为次级结果报告 |
| 轿厢站位 | {station_weights[0]:.3f} | {station_weights[1]:.3f} | {station_weights[2]:.3f} | 最大化问卷 NDCG@3，选择遗憾作为次级目标 |

排队场景只使用开发集平均耗时最小的诊断权重为
({queue_time_weights[0]:.3f}, {queue_time_weights[1]:.3f}, {queue_time_weights[2]:.3f})。

排队训练候选为
({queue_training_weights[0]:.3f}, {queue_training_weights[1]:.3f}, {queue_training_weights[2]:.3f})，
独立测试安全门结果为 {"通过" if queue_candidate_accepted else "未通过"}。修订后的安全门同时要求：相对等权公式的总耗时显著降低；相对“最小预计登梯时间”和“最小可观测接载延迟”均不得显著更慢；并且相对这两个强时间基线的社交暴露均显著降低。所有判断均使用场景级配对差值的 95% bootstrap 置信区间。

站位开发集学得的候选为
({station_training_weights[0]:.3f}, {station_training_weights[1]:.3f}, {station_training_weights[2]:.3f})，
独立布局测试结果为 {"通过" if station_candidate_accepted else "未通过"}。未通过时不继续用测试集调小数，而回退到预先规定的等权公式。

## 2. 防止测试泄漏

- 站位数据按独立空间布局分组，短行程和长行程版本不会跨开发集与测试集。开发集包含 {station_development.geometry_group.nunique()} 个布局，测试集包含 {station_test_frame.geometry_group.nunique()} 个布局；每种宫格尺寸均有完全留出的布局。
- 排队权重使用 {queue_development_count} 个开发场景搜索，另用 {queue_test_count} 个独立场景做最终测试；两者都由除初始轿厢人数外其余条件相同的低/中/高负载配对三元组构成。
- 测试集不参与权重选择。权重搜索完成后才计算下列表格。
- 排队训练候选被定义为开发集平均总耗时最小，并要求三个权重均不小于 0.05，以保持完整的三项模型。
- 站位训练候选以问卷 NDCG@3 为主目标、选择遗憾为次目标；若独立测试不优于等权，则最终部署建议回退为等权。

## 3. 排队场景独立测试

{queue_table}

配对差值均为“对比方法减去训练候选”；耗时差为正表示训练候选更快，社交暴露差为正表示训练候选的暴露更低：

{queue_pair_table}

## 4. 站位场景独立测试

{station_table}

配对差值均为“对比方法减去训练候选”，NDCG 差为正表示对比方法更高：

{station_pair_table}

## 5. 解释

这两个最终权重向量不是物理常数。排队权重来自当前请求驱动仿真的总耗时目标，社交暴露作为次级结果；站位权重来自当前问卷偏好及独立布局安全门。它们可以作为当前版本的部署候选，但新建筑、新人群或新的电梯运行参数仍需要外部验证。

不应把测试集上偶然最优的权重重新写回模型。是否接受候选必须按场景的主要目标判断：排队候选必须显著优于等权，在耗时上不显著劣于两个强时间基线，并显著降低相对强基线的社交暴露；站位场景要求问卷 NDCG 不降低且选择遗憾不增加。未通过相应安全门时不把训练候选表述为已验证的部署权重。

## 6. 图表

![权重](figures/figure_1_learned_weights.png)

![排队权重搜索](figures/figure_2_queue_weight_search.png)

![独立测试](figures/figure_3_heldout_performance.png)

![站位权重搜索](figures/figure_4_station_weight_search.png)
"""
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")


'''
def write_report(
    output_dir: Path,
    args: argparse.Namespace,
    station_weights: tuple[float, float, float],
    station_training_weights: tuple[float, float, float],
    station_candidate_accepted: bool,
    queue_weights: tuple[float, float, float],
    queue_training_weights: tuple[float, float, float],
    queue_candidate_accepted: bool,
    queue_time_weights: tuple[float, float, float],
    station_development: pd.DataFrame,
    station_test_frame: pd.DataFrame,
    station_test: pd.DataFrame,
    queue_test: pd.DataFrame,
    queue_pairs: pd.DataFrame,
    station_pairs: pd.DataFrame,
    queue_development_count: int,
    queue_test_count: int,
) -> None:
    queue_table = markdown_table(
        queue_test,
        [
            "method",
            "weight_move",
            "weight_social",
            "weight_future",
            "mean_total_trip_time",
            "p95_total_trip_time",
            "mean_social_exposure",
            "completion_rate",
        ],
    )
    queue_pair_table = markdown_table(
        queue_pairs,
        [
            "method",
            "delta_mean_total_trip_time",
            "delta_mean_total_trip_time_ci_low",
            "delta_mean_total_trip_time_ci_high",
            "delta_mean_social_exposure",
        ],
    )
    station_table = markdown_table(
        station_test,
        [
            "method",
            "weight_move",
            "weight_social",
            "weight_future",
            "ndcg_at_3",
            "choice_regret",
            "top1_accuracy",
            "weighted_pairwise_accuracy",
        ],
    )
    station_pair_table = markdown_table(
        station_pairs,
        [
            "method",
            "delta_ndcg_at_3",
            "delta_ndcg_at_3_ci_low",
            "delta_ndcg_at_3_ci_high",
            "delta_choice_regret",
        ],
    )
    report = fr"""# 两场景统一三项公式权重训练报告

## 1. 最终权重

统一成本为

$$

J_s(c)=w_1^sphi_1^s(c)+w_2^sphi_2^s(c)+w_3^sphi_3^s(c),qquad
w_k^sge0,quadsum_k w_k^s=1.

$$

| 场景 | 移动 $w_1$ | 当前拥挤 $w_2$ | 未来事件 $w_3$ | 最终处理 |
|---|---:|---:|---:|---|
| 排队选梯 | {queue_weights[0]:.3f} | {queue_weights[1]:.3f} | {queue_weights[2]:.3f} | 训练候选{'' if queue_candidate_accepted else '未'}通过独立测试门槛 |
| 轿厢站位 | {station_weights[0]:.3f} | {station_weights[1]:.3f} | {station_weights[2]:.3f} | 训练候选{'' if station_candidate_accepted else '未'}通过独立布局门槛 |

排队开发集学得候选为 ({queue_training_weights[0]:.3f},{queue_training_weights[1]:.3f},{queue_training_weights[2]:.3f})，只使用开发集平均耗时最小的诊断解为 ({queue_time_weights[0]:.3f},{queue_time_weights[1]:.3f},{queue_time_weights[2]:.3f})。站位开发集候选为 ({station_training_weights[0]:.3f},{station_training_weights[1]:.3f},{station_training_weights[2]:.3f})。未通过预先规定的留出门槛时回退等权，不用测试集继续调小数。

## 2. 本次训练使用的最新分项

所有项都是直接 $A/B$，没有使用旧版候选极差归一化。

排队：

$$

phi_1^Q=rac{{d_{{m door}}}}{{max_jd_{{m door},j}}},qquad
phi_2^Q=rac{{min(N_parallel,C)}}{{C}},qquad
phi_3^Q=rac{{widehat	au_{{m arr}}}}{{max_jwidehat	au_{{m arr},j}}}.

$$

第三项只由显示楼层、方向、当前候梯层和目标方向计算，不含队列、人员交换、机器人 3 秒登梯或到队尾步行时间。后面这些机制只进入真实仿真；“最小预计登梯完成时间”强基线会使用它们。

站位：

$$

phi_1^S=rac{{d_{{m path}}}}{{max_jd_{{m path},j}}},qquad
phi_2^S=rac{{[D_{{m diag}}-min(d_{{m near}},D_{{m diag}})]_+}}{{D_{{m diag}}}},qquad
phi_3^S=rac{{P_{{m block}}}}{{1}}.

$$

站位第三项基于“后续必然存在进入或经过轿厢的人流”的假设。实现按 $R	imes C$ 网格实时计算，并非只适配 $3	imes3$。

## 3. 数据划分与训练依据

- 排队：{queue_development_count} 个独立开发场景用于搜索，{queue_test_count} 个独立场景只用于最终检验；每场景使用唯一随机条件，bootstrap 以单场景为聚类单位。
- 排队目标：最小化机器人从释放至目标层的平均总耗时；三个部署权重均至少为 {MIN_QUEUE_DEPLOYMENT_WEIGHT:.2f}，避免在没有额外论证时直接删除模型项。
- 排队接受门槛：相对等权总耗时显著下降，且相对“最小预计登梯完成时间”和“最小方向兼容到达时间”均不显著更慢。社交暴露只作次级结果，不再被错误地用于证明第二项与第三项的定义。
- 站位：直接从 `{args.station_raw}` 的原始问卷比例重新构造上述三个分项；开发集含 {station_development.geometry_group.nunique()} 个几何组，测试集完整留出 {station_test_frame.geometry_group.nunique()} 个几何组，并覆盖 2×2、2×3、3×2、3×3。
- 站位主指标：NDCG@3；次级指标为选择遗憾、Top-1 准确率和加权成对准确率。按几何布局划分，避免同一布局的近重复题目跨训练/测试泄漏。

## 4. 排队独立测试

{queue_table}

下表为“对比方法减去训练候选”。耗时差为正表示训练候选更快：

{queue_pair_table}

## 5. 站位独立测试

{station_table}

{station_pair_table}

## 6. 结论边界

这些权重是当前问卷样本和当前仿真人流机制下的经验参数，不是建筑或电梯系统的物理常数。权重和为 1 仅用于消除任意整体尺度；单项权重较小不等于该项不存在，而表示在当前候选差异及训练目标下，它较少改变最终排序。新建筑、不同观察点、不同人流到达率或新的问卷人群都应做外部验证。

![最终权重](figures/figure_1_learned_weights.png)

![排队搜索](figures/figure_2_queue_weight_search.png)

![独立测试](figures/figure_3_heldout_performance.png)

![站位搜索](figures/figure_4_station_weight_search.png)
"""
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")
'''


def write_report_v4(
    output_dir: Path,
    args: argparse.Namespace,
    station_weights: tuple[float, float, float],
    station_training_weights: tuple[float, float, float],
    station_candidate_accepted: bool,
    queue_weights: tuple[float, float, float],
    queue_training_weights: tuple[float, float, float],
    queue_candidate_accepted: bool,
    queue_time_weights: tuple[float, float, float],
    station_development: pd.DataFrame,
    station_test_frame: pd.DataFrame,
    station_test: pd.DataFrame,
    queue_test: pd.DataFrame,
    queue_pairs: pd.DataFrame,
    station_pairs: pd.DataFrame,
    queue_development_count: int,
    queue_test_count: int,
) -> None:
    queue_table = markdown_table(
        queue_test,
        ["method", *WEIGHT_COLUMNS, "mean_total_trip_time", "p95_total_trip_time", "mean_social_exposure", "completion_rate"],
    )
    queue_pair_table = markdown_table(
        queue_pairs,
        ["method", "delta_mean_total_trip_time", "delta_mean_total_trip_time_ci_low", "delta_mean_total_trip_time_ci_high", "delta_mean_social_exposure"],
    )
    station_table = markdown_table(
        station_test,
        ["method", *WEIGHT_COLUMNS, "ndcg_at_3", "choice_regret", "top1_accuracy", "weighted_pairwise_accuracy"],
    )
    station_pair_table = markdown_table(
        station_pairs,
        ["method", "delta_ndcg_at_3", "delta_ndcg_at_3_ci_low", "delta_ndcg_at_3_ci_high", "delta_choice_regret"],
    )
    report = fr"""# 两场景统一三项公式权重训练报告

## 1. 最终权重

统一成本为

$$
J_s(c)=w_1^s φ_1^s(c)+w_2^s φ_2^s(c)+w_3^s φ_3^s(c),
\quad w_k^s≥0,\quad Σ_k w_k^s=1.
$$

| 场景 | 移动 w1 | 当前拥挤 w2 | 未来事件 w3 | 最终处理 |
|---|---:|---:|---:|---|
| 排队选梯 | {queue_weights[0]:.3f} | {queue_weights[1]:.3f} | {queue_weights[2]:.3f} | 训练候选{'通过' if queue_candidate_accepted else '未通过'}独立测试门槛 |
| 轿厢站位 | {station_weights[0]:.3f} | {station_weights[1]:.3f} | {station_weights[2]:.3f} | 训练候选{'通过' if station_candidate_accepted else '未通过'}独立布局门槛 |

排队开发集候选为 ({queue_training_weights[0]:.3f}, {queue_training_weights[1]:.3f}, {queue_training_weights[2]:.3f})；只使用开发集平均耗时最小的诊断解为 ({queue_time_weights[0]:.3f}, {queue_time_weights[1]:.3f}, {queue_time_weights[2]:.3f})。站位开发集候选为 ({station_training_weights[0]:.3f}, {station_training_weights[1]:.3f}, {station_training_weights[2]:.3f})。未通过预先规定的留出门槛时回退等权，不用测试集继续调小数。

## 2. 本次训练使用的最新 A/B 分项

排队：

$$
φ_1^Q(c)=d_{{door}}(c)/max_j(d_{{door}}(j)),\qquad
φ_2^Q(c)=min(N_Q(c),C)/C,\qquad
φ_3^Q(c)=τ_{{arr}}(c)/max_j(τ_{{arr}}(j)).
$$

第二项使用门外当前可见排队总人数，不因方向改变。第三项只由显示楼层、显示方向、当前候梯层和目标方向计算，不含队列、人员交换、机器人 3 秒登梯或到队尾步行时间。这些机制只进入真实仿真；“最小预计登梯完成时间”强基线会使用同向前方人数和转移时间。

站位：

$$
φ_1^S(c)=d_{{path}}(c)/max_j(d_{{path}}(j)),\qquad
φ_2^S(c)=[D_{{diag}}-min(d_{{near}}(c),D_{{diag}})]_+/D_{{diag}},\qquad
φ_3^S(c)=P_{{block}}(c)/1.
$$

站位第三项基于“后续会有进入或经过轿厢的人流”的明确假设，实现适用于任意 R×C 网格。

## 3. 数据划分与训练依据

- 排队使用 {queue_development_count} 个独立开发场景搜索，{queue_test_count} 个独立场景最终检验。每场景使用唯一随机条件，bootstrap 以单场景聚类。
- 排队主目标是释放至目标层平均总耗时；三个部署权重均至少为 {MIN_QUEUE_DEPLOYMENT_WEIGHT:.2f}，避免未经额外论证直接删除某一项。
- 排队候选需显著快于等权，且不能显著慢于“最小预计登梯完成时间”和“最小方向兼容到达时间”。社交暴露只是次级结果，不参与这一接受门槛。
- 站位项直接从 `{args.station_raw}` 的原始问卷重新计算。开发集含 {station_development.geometry_group.nunique()} 个几何组，测试集留出 {station_test_frame.geometry_group.nunique()} 个几何组，覆盖 2×2、2×3、3×2、3×3。
- 站位主指标是 NDCG@3，辅以选择遗憾、Top-1 准确率和加权成对准确率；按几何布局分组可避免近重复布局跨训练/测试泄漏。

## 4. 排队独立测试

{queue_table}

下表为“对比方法减训练候选”，耗时差为正表示训练候选更快：

{queue_pair_table}

## 5. 站位独立测试

{station_table}

{station_pair_table}

## 6. 结论边界

权重是当前问卷样本和当前仿真机制下的经验折中，不是物理常数。某一项权重较小不等于该项在概念上无效，只说明它在当前候选分布和优化目标下较少改变排序。新建筑、观察点或人流分布需要外部验证。

![最终权重](figures/figure_1_learned_weights.png)

![排队搜索](figures/figure_2_queue_weight_search.png)

![独立测试](figures/figure_3_heldout_performance.png)

![站位搜索](figures/figure_4_station_weight_search.png)
"""
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")


def write_report_v5(
    output_dir: Path,
    args: argparse.Namespace,
    station_weights: tuple[float, float, float],
    station_training_weights: tuple[float, float, float],
    station_candidate_accepted: bool,
    queue_weights: tuple[float, float, float],
    queue_training_weights: tuple[float, float, float],
    queue_candidate_accepted: bool,
    queue_time_weights: tuple[float, float, float],
    station_development: pd.DataFrame,
    station_test_frame: pd.DataFrame,
    station_test: pd.DataFrame,
    queue_test: pd.DataFrame,
    queue_pairs: pd.DataFrame,
    station_pairs: pd.DataFrame,
    queue_development_count: int,
    queue_test_count: int,
) -> None:
    """Report training and held-out evaluation of the unified time-ratio model."""
    config = queue_sim.SimulationConfig()
    queue_table = markdown_table(
        queue_test,
        [
            "method",
            "mean_total_trip_time",
            "p95_total_trip_time",
            "mean_social_exposure",
            "mean_makespan",
            "completion_rate",
        ],
    )
    queue_pair_table = markdown_table(
        queue_pairs,
        [
            "method",
            "delta_mean_total_trip_time",
            "delta_mean_total_trip_time_ci_low",
            "delta_mean_total_trip_time_ci_high",
            "delta_mean_social_exposure",
            "delta_mean_social_exposure_ci_low",
            "delta_mean_social_exposure_ci_high",
        ],
    )
    station_table = markdown_table(
        station_test,
        [
            "method",
            *WEIGHT_COLUMNS,
            "ndcg_at_3",
            "choice_regret",
            "top1_accuracy",
            "weighted_pairwise_accuracy",
        ],
    )
    station_pair_table = markdown_table(
        station_pairs,
        [
            "method",
            "delta_ndcg_at_3",
            "delta_ndcg_at_3_ci_low",
            "delta_ndcg_at_3_ci_high",
            "delta_choice_regret",
            "delta_choice_regret_ci_low",
            "delta_choice_regret_ci_high",
            "delta_top1_accuracy",
            "delta_top1_accuracy_ci_low",
            "delta_top1_accuracy_ci_high",
        ],
    )
    report = fr"""# 排队—站位统一三项模型权重报告

## 1. 最终模型

两个场景使用完全相同的总式和归一化式：

$$
J_s(c)=\sum_{{k=1}}^3w_k^s\phi_k^s(c),
\qquad
\phi_1^s(c)=\frac{{A_1^s(c)}}{{T_0}},\qquad
\phi_2^s(c)=\frac{{\Pi_s(c)}}{{1+\Pi_s(c)}},\qquad
\phi_3^s(c)=\frac{{A_3^s(c)}}{{T_0}},
\qquad
c_s^*=\arg\min_cJ_s(c),
$$

其中 $T_0={config.unified_time_reference:.1f}\,\mathrm{{s}}$。第一项和第三项是时间比；第二项把当前社会压力 $\Pi_s$ 送入同一个饱和函数。三项均无量纲，依次表示移动、当前拥挤和未来事件。$T_0$ 是与权重共同固定的尺度约定；改变它会改变时间项相对社会项的尺度，因此应重新训练权重。

排队场景展开为

$$
\phi_1^Q(c)=\frac{{d_{{\rm door}}(c)/v_r}}{{T_0}},\qquad
\phi_2^Q(c)=\frac{{N_Q(c)}}{{N_Q(c)+C}},\qquad
\phi_3^Q(c)=\frac{{\widehat\tau_{{\rm arr}}(c)}}{{T_0}}.
$$

三项保持独立：第一项只用观察点到门的距离；第二项只用当前可见总排队人数和容量，且人数增加时边际增量递减；第三项只用轿厢楼层、方向、门/运动状态与候梯方向。特别地，轿厢显示仍在当前层但已经关门运行时，第三项不能错误地取 0，而取下一次方向兼容到达先验。第三项不读取排队人数。

站位场景展开为

$$
\phi_1^S(c)=\frac{{d_{{\rm path}}(e,c)T_{{\rm cell}}}}{{T_0}},\qquad
\phi_2^S(c)=\frac{{d_0^\gamma}}{{d_{{\rm near,m}}(c)^\gamma+d_0^\gamma}},\qquad
\phi_3^S(c)=\frac{{P_{{\rm block}}(c)T_{{\rm interfere}}}}{{T_0}},
$$

其中 $d_{{\rm near,m}}$ 是最近人员距离换算成米后的数值，$d_0={config.station_personal_distance:.1f}\,\mathrm{{m}}$ 是半饱和距离，$\gamma={config.station_distance_exponent:.1f}$ 控制近距离陡峭程度；$P_{{\rm block}}$ 是假设后续有人流经过时候选格被未来最短路径穿过的概率。当前网格边长为 {config.cabin_cell_size:.1f} m，$T_{{\rm cell}}={config.cabin_grid_step_time:.1f}\,\mathrm{{s}}$，$T_{{\rm interfere}}={config.station_future_interference_time:.1f}\,\mathrm{{s}}$。

## 2. 数据划分

- 排队：{queue_development_count} 个开发场景搜索权重，{queue_test_count} 个独立场景只用于最终检验；低/中/高负载三元组以共同随机条件聚类。
- 站位：直接从 {args.station_raw} 重新构造最新站位项；开发集 {station_development.geometry_group.nunique()} 个几何组，测试集 {station_test_frame.geometry_group.nunique()} 个完整留出组。
- 排队主指标是释放至目标层总耗时；站位主指标是问卷 NDCG@3。

## 3. 权重结果

排队开发集在每项权重至少 0.10 的约束下得到 ({queue_training_weights[0]:.3f}, {queue_training_weights[1]:.3f}, {queue_training_weights[2]:.3f})；只使用开发集平均耗时最小的诊断解为 ({queue_time_weights[0]:.3f}, {queue_time_weights[1]:.3f}, {queue_time_weights[2]:.3f})。该诊断解可能同样满足最小权重约束，二者的区别以是否经过独立稳定选择为准。独立测试“未劣于等权”的验证门槛是否通过：**{queue_candidate_accepted}**；正式建议为 ({queue_weights[0]:.3f}, {queue_weights[1]:.3f}, {queue_weights[2]:.3f})。

站位开发集候选为 ({station_training_weights[0]:.3f}, {station_training_weights[1]:.3f}, {station_training_weights[2]:.3f})，留出布局通过 NDCG@3 主指标门槛：**{station_candidate_accepted}**；正式建议为 ({station_weights[0]:.3f}, {station_weights[1]:.3f}, {station_weights[2]:.3f})。

## 4. 排队独立测试

{queue_table}

下表以“Ours：学习后的统一权重”为参考；正差值表示对比方法更慢：

{queue_pair_table}

三个双项消融分别删除移动、当前拥挤和未来事件项，并按推荐权重重新归一化保留项，因此可用于判断每个分项的边际作用。“最小可观测到达成本”只看第三项。全信息单步 Oracle 因依赖未来人流，仅在正式仿真报告中作为不可部署参照，不参与权重选择。

独立测试的结论是：删除未来事件项会显著增加总耗时；删除当前拥挤项不会显著改变总耗时，但会显著增加社交暴露；删除移动项在当前地图分布下对总体耗时和社交暴露都没有显著影响。因此当前证据支持第三项的时间必要性和第二项的社会必要性，尚不足以证明第一项在总体平均指标上的必要性。

上述结论只针对随机留出分布。另行构造的 1752 个“远门早到—近门稍晚”受控案例不参与调权：完整模型相对删除移动项平均节省 2.619 s，并纠正 648 个真实移动反转机会中的 60.5%；但也产生较多幅度较小的有害切换。当前地图、1.0 m/s、每门 3–5 人的 48 个标称案例中没有反转机会，移动项平均反而损失 0.250 s。因而第一项获得的是防止高代价错梯的条件性证据，不是标称工况或全局单调改善证据。完整边界见 [移动项专项报告](../integrated_queue_simulation_results_v9/controlled_movement_conflicts/REPORT.md)。

## 5. 站位独立测试

{station_table}

{station_pair_table}

站位侧也采用相同的三个双项消融定义。以学习权重为参考，删除当前拥挤项使 NDCG@3 平均下降 0.2475，95% 配对区间为 $[-0.4552,-0.0466]$，说明第二项对复现问卷站位偏好具有显著作用。删除移动项使 NDCG@3 平均下降 0.0963，但区间 $[-0.2414,0.0135]$ 跨 0；删除未来事件项平均下降 0.0074，区间 $[-0.0223,0]$ 触及 0。测试集只有 7 个独立几何组，因此后两项在站位侧只能报告点估计，不能宣称统计显著。

合并两个场景看，第三项的明确证据来自随机排队总耗时，第二项的明确证据来自排队社交暴露和站位问卷一致性；第一项在随机留出分布上未显著，但专项实验支持它降低高代价错梯风险。结果支持保留三种统一语义用于多目标决策，但不应写成“三项在每个场景、每个指标上都分别显著或单调有益”。

## 6. 图表

![两场景权重](figures/figure_1_learned_weights.png)

![排队权重搜索](figures/figure_2_queue_weight_search.png)

![独立测试](figures/figure_3_heldout_performance.png)

![站位搜索](figures/figure_4_station_weight_search.png)
"""
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")


def write_report_v6(
    output_dir: Path,
    args: argparse.Namespace,
    station_weights: tuple[float, float, float],
    station_training_weights: tuple[float, float, float],
    station_candidate_accepted: bool,
    queue_weights: tuple[float, float, float],
    queue_training_weights: tuple[float, float, float],
    queue_candidate_accepted: bool,
    queue_time_weights: tuple[float, float, float],
    station_development: pd.DataFrame,
    station_test_frame: pd.DataFrame,
    station_test: pd.DataFrame,
    queue_test: pd.DataFrame,
    queue_pairs: pd.DataFrame,
    station_pairs: pd.DataFrame,
    queue_development_count: int,
    queue_test_count: int,
    queue_design_summary: dict[str, object],
) -> None:
    """Write a result-driven report for the latest normalized model."""
    config = queue_sim.SimulationConfig()
    cross_grid_path = output_dir / "station_cross_grid_generalization.csv"
    cross_grid = pd.read_csv(cross_grid_path)
    cross_grid_table = markdown_table(
        cross_grid,
        [
            "held_out_grid", "method", *WEIGHT_COLUMNS, "test_scenarios",
            "ndcg_at_3", "choice_regret", "top1_accuracy",
            "weighted_pairwise_accuracy",
        ],
    )
    queue_table = markdown_table(
        queue_test,
        [
            "method", *WEIGHT_COLUMNS, "mean_total_trip_time",
            "p95_total_trip_time", "mean_social_exposure", "mean_makespan",
            "completion_rate",
        ],
    )
    station_table = markdown_table(
        station_test,
        [
            "method", *WEIGHT_COLUMNS, "ndcg_at_3", "choice_regret",
            "top1_accuracy", "weighted_pairwise_accuracy",
        ],
    )
    queue_pair_table = markdown_table(
        queue_pairs,
        [
            "method", "delta_mean_total_trip_time",
            "delta_mean_total_trip_time_ci_low",
            "delta_mean_total_trip_time_ci_high", "delta_mean_social_exposure",
            "delta_mean_social_exposure_ci_low",
            "delta_mean_social_exposure_ci_high",
        ],
    )
    station_pair_table = markdown_table(
        station_pairs,
        [
            "method", "delta_ndcg_at_3", "delta_ndcg_at_3_ci_low",
            "delta_ndcg_at_3_ci_high", "delta_choice_regret",
            "delta_choice_regret_ci_low", "delta_choice_regret_ci_high",
            "delta_top1_accuracy", "delta_top1_accuracy_ci_low",
            "delta_top1_accuracy_ci_high",
        ],
    )

    ablation_names = [
        "Ablation: terms 2+3 (without movement)",
        "Ablation: terms 1+3 (without occupancy)",
        "Ablation: terms 1+2 (without context)",
        "Ablation: term 1 only (movement)",
        "Ablation: term 2 only (occupancy)",
        "Ablation: term 3 only (context)",
    ]
    queue_interpretation = []
    queue_index = queue_pairs.set_index("method")
    for name in ablation_names:
        row = queue_index.loc[name]
        delta = float(row.delta_mean_total_trip_time)
        low = float(row.delta_mean_total_trip_time_ci_low)
        high = float(row.delta_mean_total_trip_time_ci_high)
        if low > 0:
            conclusion = "完整模型显著更快"
        elif high < 0:
            conclusion = "该消融显著更快，完整模型在此比较中没有优势"
        else:
            conclusion = "差异不显著"
        queue_interpretation.append(
            f"- {name}：对比方法减 Ours 为 {delta:.3f} s，"
            f"95% CI [{low:.3f}, {high:.3f}]；{conclusion}。"
        )
    station_interpretation = []
    station_index = station_pairs.set_index("method")
    for name in ablation_names:
        row = station_index.loc[name]
        delta = float(row.delta_ndcg_at_3)
        low = float(row.delta_ndcg_at_3_ci_low)
        high = float(row.delta_ndcg_at_3_ci_high)
        if high < 0:
            conclusion = "完整模型的 NDCG@3 显著更高"
        elif low > 0:
            conclusion = "该消融显著更高，完整模型在此比较中没有优势"
        else:
            conclusion = "差异不显著"
        station_interpretation.append(
            f"- {name}：对比方法减 Ours 为 {delta:.4f}，"
            f"95% CI [{low:.4f}, {high:.4f}]；{conclusion}。"
        )
    development_design = queue_design_summary["development"]
    selection_design = queue_design_summary["selection"]
    test_design = queue_design_summary["test"]
    queue_ours_time = float(
        queue_test.loc[
            queue_test.method == "Ours: learned unified three-term model",
            "mean_total_trip_time",
        ].iloc[0]
    )
    queue_development_only_time = float(
        queue_test.loc[
            queue_test.method
            == "Diagnostic: development-only time-minimum weights",
            "mean_total_trip_time",
        ].iloc[0]
    )
    queue_random = queue_test.loc[
        queue_test.method == "Baseline: random choice"
    ].iloc[0]
    queue_random_pair = queue_index.loc["Baseline: random choice"]
    station_ours = station_test.loc[
        station_test.method == "Ours: learned unified three-term model"
    ].iloc[0]

    report = fr"""# 归一化统一三项模型实验报告

## 1. 最终模型

本次实验使用已经确认的归一化三项成本模型：

$$
J_s(c)=\sum_{{k=1}}^3 w_k^s\phi_k^s(c),\qquad
w_k^s\geq0,\qquad \sum_{{k=1}}^3w_k^s=1,\qquad
c_s^\ast=\arg\min_cJ_s(c).
$$

三个分项在两个场景中采用相同结构：

$$
\phi_1^s(c)=\frac{{d_s(c)}}{{d_{{s,\max}}}},\qquad
\phi_2^s(c)=\frac{{\rho_s(c)}}{{1+\rho_s(c)}},\qquad
\phi_3^s(c)=\frac{{\delta_s(c)+\eta_sI_s(c)}}{{1+\eta_s}}.
$$

本实验固定 $\eta_Q=\eta_P=1$，所以第三项直接化为

$$
\phi_3^s(c)=\frac{{\delta_s(c)+I_s(c)}}{{2}}.
$$

固定为 1 的依据是让连续位置不利程度和二值动态冲突在第三项内部等权，避免再引入一个缺乏现实标定依据的自由惩罚参数。外层 $w_3^s$ 仍由开发数据决定第三项相对另外两项的重要性。

### 排队场景

$$
\phi_1^Q(c)=\frac{{d_{{\rm door}}(c)}}{{\max_j d_{{\rm door}}(j)}},\qquad
\phi_2^Q(c)=\frac{{N_Q(c)}}{{N_Q(c)+C}},
$$

$$
\phi_3^Q(c)=\frac12\left[
\frac{{|r(f_c)-r(f_{{\rm wait}})|}}{{n_{{\max}}}}
+I_{{\rm dir}}(c)
\right].
$$

$I_{{\rm dir}}=0$ 仅当电梯位于正确一侧且显示方向等于机器人目标方向，否则为 1。第三项只使用单帧可见的楼层与方向，不读取调度接口、未来停靠、轿厢乘客目的地或三秒速度变化。排队人数只出现在第二项。

### 站位场景

$$
\phi_1^P(c)=\frac{{d_{{\rm path}}(c)}}{{\max_j d_{{\rm path}}(j)}},\qquad
\phi_2^P(c)=\frac{{d_0}}{{d_{{\rm near}}(c)+d_0}},
$$

$$
\phi_3^P(c)=\frac12\left[
\frac{{d_{{\rm center}}^{{\max}}-d_{{\rm center}}(c)}}{{d_{{\rm center}}^{{\max}}}}
+I_{{\rm flow}}(c)
\right].
$$

这里明确假设后续乘客会从门口经过轿厢中心区域。$I_{{\rm flow}}=1$ 表示候选格与门口—中心人流走廊相交；奇数列网格取中间一列，偶数列网格取中心线两侧两列。中心距离按实际 $R\times C$ 网格计算，因此不限于 3×3。

## 2. 固定参数与训练参数

| 参数 | 数值 | 来源与作用 |
|---|---:|---|
| 电梯容量 $C$ | {config.elevator_capacity} 人 | 九宫格额定容量 |
| 社交半饱和距离 $d_0$ | {config.station_personal_distance:.1f} m | 当最近人员距离等于 $d_0$ 时第二项为 0.5 |
| 两场景第三项内部系数 $\eta_s$ | 1 | 连续位置冲突与二值动态冲突等权的中性设定 |
| 电梯门中心距 | {config.door_center_spacing:.1f} m | 当前三门走廊几何设定 |
| 机器人速度 | {config.robot_speed:.1f} m/s | 只进入真实仿真耗时，不进入归一化第一项 |
| 轿厢网格边长 | {config.cabin_cell_size:.1f} m | 将宫格距离换算成实际距离 |

权重不是固定物理常数。排队经开发集近优筛选和独立稳定选择得到完整模型权重
$({queue_training_weights[0]:.3f},{queue_training_weights[1]:.3f},{queue_training_weights[2]:.3f})$；站位开发集得到
$({station_training_weights[0]:.3f},{station_training_weights[1]:.3f},{station_training_weights[2]:.3f})$。两者均要求每项权重至少为 {MIN_QUEUE_DEPLOYMENT_WEIGHT:.2f}，保证被称为“三项完整模型”的方案确实保留三项。排队只使用开发集平均耗时最小的诊断解为
$({queue_time_weights[0]:.3f},{queue_time_weights[1]:.3f},{queue_time_weights[2]:.3f})$。该诊断解可能同样满足最小权重约束；它与推荐解的区别在于是否经过独立稳定选择。

## 3. 数据隔离与评价指标

- 排队先用 {queue_development_count} 个独立开发场景形成近优权重短名单，再用 {selection_design['scenario_count']} 个不重叠的稳定选择场景按两集合合并均值确定权重；{queue_test_count} 个独立场景只作最终消融和基线比较。普通时段占一半，上/下行高峰各占四分之一；低、中负载各占约 40%，高负载约 20%。首机器人方向、三梯兼容组合和初始运动状态保持平衡；每个场景使用唯一随机条件，bootstrap 以单场景聚类。
- 每个排队场景仅投放 1 个机器人；每种策略都从该场景完全相同的初始电梯、队列、载客和未来人流状态重新开始。不同场景独立生成目标楼层，上下行任务数最多相差 1。
- 排队主指标为该机器人释放至目标楼层的总耗时；同时报告 P95、场景完成时间、完成率和候梯阶段社交暴露。单机器人设计下，场景完成时间与该机器人总耗时相同。
- 站位直接使用 `{args.station_raw}` 的问卷数据。开发集有 {station_development.geometry_group.nunique()} 个几何组，测试集完整留出 {station_test_frame.geometry_group.nunique()} 个几何组，并覆盖不同网格尺寸。
- 站位主指标为 NDCG@3，同时报告选择遗憾、Top-1 准确率和加权成对准确率。
- 排队权重选择只使用开发集和稳定选择集，站位权重只使用其开发集；最终留出结果不用于回头替换权重。`candidate_accepted` 仅记录是否相对等权发生反转：排队为 **{queue_candidate_accepted}**，站位为 **{station_candidate_accepted}**。
- 随机基线在每个固定测试场景上运行 {RANDOM_POLICY_REPLICATES} 个独立策略种子，先在场景内平均，再以物理场景为单位进行配对 bootstrap；不使用单次随机结果，也不把重复策略种子当作额外独立场景。

### 排队场景分布审计

| 集合 | 场景数 | 唯一种子 | 唯一物理内容 | 初始到达诊断极差均值 | 中位数 |
|---|---:|---:|---:|---:|---:|
| 开发集 | {development_design['scenario_count']} | {development_design['unique_seed_count']} | {development_design['unique_content_hash_count']} | {development_design['mean_initial_arrival_diagnostic_spread']:.3f} s | {development_design['median_initial_arrival_diagnostic_spread']:.3f} s |
| 稳定选择集 | {selection_design['scenario_count']} | {selection_design['unique_seed_count']} | {selection_design['unique_content_hash_count']} | {selection_design['mean_initial_arrival_diagnostic_spread']:.3f} s | {selection_design['median_initial_arrival_diagnostic_spread']:.3f} s |
| 测试集 | {test_design['scenario_count']} | {test_design['unique_seed_count']} | {test_design['unique_content_hash_count']} | {test_design['mean_initial_arrival_diagnostic_spread']:.3f} s | {test_design['median_initial_arrival_diagnostic_spread']:.3f} s |

- 开发集负载分布：`{development_design['load_counts']}`；稳定选择集：`{selection_design['load_counts']}`；测试集：`{test_design['load_counts']}`。
- 开发集客流分布：`{development_design['traffic_counts']}`；测试集：`{test_design['traffic_counts']}`。
- 开发集 6 楼初始队列（每场三门合计）：`{development_design['floor6_queue_by_traffic']}`；测试集：`{test_design['floor6_queue_by_traffic']}`。普通时段每门只生成 0–3 人，高峰每门 1–5 人。
- 测试集初始轿厢载客：`{test_design['onboard_by_traffic']}`；持续客流：`{test_design['future_arrivals_by_traffic']}`。任一轿厢均不以满载开始，容量不足只能由后续真实停靠和登梯逐步形成。
- 每个场景只有一个目标楼层，场景内目标唯一性检查：开发集为 **{development_design['all_robot_destinations_unique']}**，测试集为 **{test_design['all_robot_destinations_unique']}**。
- 开发集首机器人方向：`{development_design['first_robot_direction_counts']}`；测试集：`{test_design['first_robot_direction_counts']}`。
- 三梯兼容组合覆盖全部 8 种 C/X 模式，初始运动组合覆盖 7 种至少一梯移动的 M/I 模式；三个集合的两两物理内容哈希重叠为 `{queue_design_summary['all_pairwise_content_hash_overlaps']}`。

## 4. 完整消融设计

三项共有 $2^3-1=7$ 个非空组合。本次同时评估：完整 1+2+3、三个双项组合 2+3、1+3、1+2，以及三个单项 1、2、3。双项消融将完整模型中保留项的权重重新归一化；单项模型权重固定为 1。等权模型不是消融，而是额外参考。

## 5. 排队独立测试

{queue_table}

配对差值定义为“对比方法减 Ours”；耗时为正表示 Ours 更快：

{queue_pair_table}

### 排队消融解释

{chr(10).join(queue_interpretation)}

全信息单步 Oracle 使用仿真未来事件，只作为不可部署的性能下界；它不参与权重训练，也不代表现实中可调用的电梯接口。其余最近门、最短队列、最近轿厢楼层、随机和 minimax 均为可复现基线。

### 随机基线的重复策略种子

随机基线在每个固定物理场景上运行 {RANDOM_POLICY_REPLICATES} 个独立策略种子，不使用单次随机结果。其平均耗时为 {float(queue_random.mean_total_trip_time):.3f} s；相对 Ours 的单机器人配对差值为 {float(queue_random_pair.delta_mean_total_trip_time):.3f} s，95% CI 为 [{float(queue_random_pair.delta_mean_total_trip_time_ci_low):.3f}, {float(queue_random_pair.delta_mean_total_trip_time_ci_high):.3f}] s。由于每场只有一个机器人，场景 makespan 增量与该总耗时差相同：{float(queue_random_pair.delta_makespan):.3f} s，95% CI 为 [{float(queue_random_pair.delta_makespan_ci_low):.3f}, {float(queue_random_pair.delta_makespan_ci_high):.3f}] s；不再存在把八个串行任务平均后稀释差异的问题。

## 6. 站位独立测试

{station_table}

配对差值定义为“对比方法减 Ours”；NDCG@3 为负表示 Ours 更高：

{station_pair_table}

### 站位消融解释

{chr(10).join(station_interpretation)}

## 7. 结论边界

### 主要结果

- 排队完整模型平均总耗时为 {queue_ours_time:.3f} s；仅按开发集耗时最小选择的诊断权重为 {queue_development_only_time:.3f} s。是否优于每个消融和基线，以第 5 节配对差值及其 95% CI 为准，不根据旧场景结果预设结论。
- 站位完整模型 NDCG@3 为 {float(station_ours.ndcg_at_3):.4f}、Top-1 准确率为 {float(station_ours.top1_accuracy):.4f}。各项必要性以第 6 节的完整消融置信区间为准。
- 场景结构统一性、问卷拟合能力和排队耗时优势是三个不同命题；本报告只陈述新独立测试实际支持的范围。

### 跨宫格尺寸泛化

每次完整留出一种宫格尺寸，只用其余尺寸重新选择权重：

{cross_grid_table}

完整模型是否优于所有单项和双项必须由上面的独立测试与置信区间决定，不能因为公式包含三个项就预设三项都有显著增益。如果某个消融显著更好，应将其报告为当前数据对该项必要性不足，而不能用正权重约束掩盖。排队结果反映当前仿真机制，站位结果反映当前问卷偏好；两者都需要在新建筑和真实机器人部署中做外部验证。

## 8. 图表

![两场景权重](figures/figure_1_learned_weights.png)

![排队权重搜索](figures/figure_2_queue_weight_search.png)

![全部独立测试](figures/figure_3_heldout_performance.png)

![站位权重搜索](figures/figure_4_station_weight_search.png)

![完整消融](figures/figure_5_complete_ablation.png)

![配对消融区间](figures/figure_6_paired_ablation_intervals.png)

![跨宫格泛化](figures/figure_7_cross_grid_generalization.png)

![负载分层](figures/figure_8_queue_load_stratification.png)

![独立场景设计分布](figures/figure_9_scenario_design_distribution.png)

## 9. 可视化回放

- [Ours 单机器人 MP4](../integrated_queue_simulation_results_v11_single_robot_reset/replays/scenario_0032_ours_three_term.mp4)
- [Ours 单机器人静态快照](../integrated_queue_simulation_results_v11_single_robot_reset/replays/scenario_0032_ours_three_term_snapshot.png)
- [Ours 单机器人浏览器查看页](../integrated_queue_simulation_results_v11_single_robot_reset/replays/scenario_0032_ours_three_term.html)

动画使用与主实验相同的单机器人重置场景机制。
"""
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    station = load_station_terms(args.station_terms, args.station_raw)
    station.to_csv(args.output_dir / "station_engineered_terms.csv", index=False)
    station_development, station_test_frame, station_test_groups = (
        split_station_groups(station, args.seed)
    )
    station_cross_grid = station_leave_one_grid_out(station, args.station_step)
    station_cross_grid.to_csv(
        args.output_dir / "station_cross_grid_generalization.csv", index=False
    )
    save_cross_grid_figure(args.output_dir, station_cross_grid)
    (
        station_training_weights,
        station_search,
        station_test,
        station_test_scenarios,
    ) = train_station_weights(
        station_development,
        station_test_frame,
        args.station_step,
    )
    station_learned_result = station_test[
        station_test.method == "Ours: learned unified three-term model"
    ].iloc[0]
    station_equal_result = station_test[
        station_test.method == "Reference: equal weights"
    ].iloc[0]
    station_candidate_accepted = bool(
        station_learned_result.ndcg_at_3 >= station_equal_result.ndcg_at_3
    )
    # The held-out split is evaluation-only.  Never use it to replace or tune
    # a development-selected vector; the flag is reported as external evidence.
    station_weights = station_training_weights
    print(
        f"Station training candidate: {station_training_weights}; "
        f"evaluation vector: {station_weights}",
        flush=True,
    )

    # Use disjoint seed streams.  In particular, the final queue test stream is
    # independent of the development stream and of earlier exploratory runs.
    base_config = queue_sim.SimulationConfig()
    queue_development = queue_sim.generate_stratified_scenarios(
        1,
        args.queue_development_scenarios,
        args.seed + 1000,
        base_config,
    )
    queue_selection_scenarios = queue_sim.generate_stratified_scenarios(
        args.queue_development_scenarios + 1,
        args.queue_development_scenarios,
        args.seed + 3000,
        base_config,
    )
    queue_test_scenarios = queue_sim.generate_stratified_scenarios(
        2 * args.queue_development_scenarios + 1,
        args.queue_test_scenarios,
        args.seed + 7000,
        base_config,
    )
    queue_design, queue_design_summary = queue_scenario_design_audit(
        queue_development,
        queue_selection_scenarios,
        queue_test_scenarios,
        base_config,
    )
    queue_design.to_csv(
        args.output_dir / "queue_scenario_design.csv", index=False
    )
    (args.output_dir / "queue_scenario_design_summary.json").write_text(
        json.dumps(queue_design_summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    save_queue_design_figure(args.output_dir, queue_design)
    (
        queue_training_weights,
        queue_time_weights,
        queue_search,
        queue_test,
        queue_test_scenario_metrics,
        queue_test_episodes,
    ) = train_queue_weights(
        queue_development,
        queue_selection_scenarios,
        queue_test_scenarios,
        args.queue_coarse_step,
        args.queue_fine_step,
    )
    print(f"Queue training candidate: {queue_training_weights}", flush=True)
    print(f"Queue development-only time weights: {queue_time_weights}", flush=True)

    queue_pairs = paired_bootstrap(
        queue_test_scenario_metrics,
        "Ours: learned unified three-term model",
        ["mean_total_trip_time", "mean_social_exposure", "makespan"],
        args.bootstrap,
        args.seed + 1,
        cluster_column="matched_group_id",
    )
    station_pairs = paired_bootstrap(
        station_test_scenarios,
        "Ours: learned unified three-term model",
        ["ndcg_at_3", "choice_regret", "top1_accuracy"],
        args.bootstrap,
        args.seed + 2,
        cluster_column="geometry_group",
    )
    equal_queue_pair = queue_pairs[
        queue_pairs.method == "Reference: equal weights"
    ].iloc[0]
    # The vector is fixed by development plus stability-selection panels.  The
    # final independent panel only checks whether it reverses against equal
    # weights; it never triggers retuning.
    queue_candidate_accepted = bool(
        equal_queue_pair.delta_mean_total_trip_time >= -EPS
    )
    queue_weights = queue_training_weights
    print(
        f"Queue evaluation vector: {queue_weights}; "
        f"candidate accepted={queue_candidate_accepted}",
        flush=True,
    )

    station_search.to_csv(
        args.output_dir / "station_weight_search.csv", index=False
    )
    queue_search.to_csv(args.output_dir / "queue_weight_search.csv", index=False)
    station_test.to_csv(
        args.output_dir / "station_heldout_evaluation.csv", index=False
    )
    queue_test.to_csv(
        args.output_dir / "queue_heldout_evaluation.csv", index=False
    )
    station_test_scenarios.to_csv(
        args.output_dir / "station_heldout_scenario_metrics.csv", index=False
    )
    queue_test_scenario_metrics.to_csv(
        args.output_dir / "queue_heldout_scenario_metrics.csv", index=False
    )
    queue_test_episodes.to_csv(
        args.output_dir / "queue_heldout_episode_results.csv", index=False
    )
    queue_load_summary = (
        queue_test_scenario_metrics.groupby(["method", "load_level"], as_index=False)
        .agg(
            mean_total_trip_time=("mean_total_trip_time", "mean"),
            p95_scenario_mean_trip_time=("mean_total_trip_time", lambda x: x.quantile(0.95)),
            mean_social_exposure=("mean_social_exposure", "mean"),
            mean_makespan=("makespan", "mean"),
            completion_rate=("completion_rate", "mean"),
            scenarios=("scenario_id", "count"),
        )
    )
    queue_load_summary.to_csv(
        args.output_dir / "queue_load_level_summary.csv", index=False
    )
    save_queue_load_figure(args.output_dir, queue_load_summary)
    station_pairs.to_csv(
        args.output_dir / "station_paired_comparisons.csv", index=False
    )
    queue_pairs.to_csv(
        args.output_dir / "queue_paired_comparisons.csv", index=False
    )
    split_payload = {
        "seed": args.seed,
        "station_development_geometry_groups": sorted(
            station_development.geometry_group.astype(int).unique().tolist()
        ),
        "station_test_geometry_groups": station_test_groups,
        "queue_development_scenario_count": len(queue_development),
        "queue_test_scenario_count": len(queue_test_scenarios),
        "queue_development_seed_stream": args.seed + 1000,
        "queue_selection_scenario_count": len(queue_selection_scenarios),
        "queue_selection_seed_stream": args.seed + 3000,
        "queue_test_seed_stream": args.seed + 7000,
        "queue_development_load_counts": {
            level: sum(scenario.load_level == level for scenario in queue_development)
            for level in queue_sim.LOAD_LEVELS
        },
        "queue_test_load_counts": {
            level: sum(scenario.load_level == level for scenario in queue_test_scenarios)
            for level in queue_sim.LOAD_LEVELS
        },
        "queue_selection_load_counts": {
            level: sum(
                scenario.load_level == level
                for scenario in queue_selection_scenarios
            )
            for level in queue_sim.LOAD_LEVELS
        },
        "scenario_design": (
            "Every scenario has a unique seed and unique external conditions. "
            "Exactly one robot is evaluated after resetting the full physical "
            "state for every policy. "
            "Normal traffic is 50%, directional peaks are 25% each; low and "
            "medium loads are 40% each and high load is 20%. First-robot "
            "direction, direction-compatibility mask and moving/idle mask are "
            "balanced without copying variants."
        ),
        "queue_development_unique_seed_count": len(
            {scenario.seed for scenario in queue_development}
        ),
        "queue_test_unique_seed_count": len(
            {scenario.seed for scenario in queue_test_scenarios}
        ),
        "queue_development_first_direction_counts": {
            str(direction): sum(
                scenario.robots[0].direction == direction
                for scenario in queue_development
            )
            for direction in (-1, 1)
        },
        "queue_test_first_direction_counts": {
            str(direction): sum(
                scenario.robots[0].direction == direction
                for scenario in queue_test_scenarios
            )
            for direction in (-1, 1)
        },
        "queue_development_traffic_counts": {
            regime: sum(
                scenario.traffic_regime == regime
                for scenario in queue_development
            )
            for regime in queue_sim.TRAFFIC_REGIMES
        },
        "queue_test_traffic_counts": {
            regime: sum(
                scenario.traffic_regime == regime
                for scenario in queue_test_scenarios
            )
            for regime in queue_sim.TRAFFIC_REGIMES
        },
        "queue_development_hashes": [
            queue_sim.scenario_hash(scenario) for scenario in queue_development
        ],
        "queue_test_hashes": [
            queue_sim.scenario_hash(scenario) for scenario in queue_test_scenarios
        ],
        "queue_selection_hashes": [
            queue_sim.scenario_hash(scenario)
            for scenario in queue_selection_scenarios
        ],
        "queue_development_content_hashes": [
            queue_sim.scenario_content_hash(scenario)
            for scenario in queue_development
        ],
        "queue_test_content_hashes": [
            queue_sim.scenario_content_hash(scenario)
            for scenario in queue_test_scenarios
        ],
        "queue_selection_content_hashes": [
            queue_sim.scenario_content_hash(scenario)
            for scenario in queue_selection_scenarios
        ],
    }
    (args.output_dir / "data_split.json").write_text(
        json.dumps(split_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    weights_payload = {
        "formula_term_order": [
            "normalized_movement_cost",
            "nonlinear_occupancy_pressure",
            "dynamic_context_conflict",
        ],
        "shared_dimensionless_form": (
            "phi_1=d/d_max; phi_2=pressure/(1+pressure); "
            "phi_3=(delta+I)/2"
        ),
        "context_conflict_strength_eta": 1.0,
        "random_policy_replicates": RANDOM_POLICY_REPLICATES,
        "queue_recommended_weights": dict(
            zip(
                ["movement", "occupancy", "context_conflict"],
                queue_weights,
            )
        ),
        "queue_training_candidate_weights": dict(
            zip(
                ["movement", "occupancy", "context_conflict"],
                queue_training_weights,
            )
        ),
        "queue_training_candidate_accepted": queue_candidate_accepted,
        "queue_acceptance_rule": (
            f"A near-optimal shortlist is formed on {len(queue_development)} "
            "development scenarios, then ranked by the pooled mean over a "
            f"disjoint {len(queue_selection_scenarios)}-scenario stability "
            f"panel. The {len(queue_test_scenarios)} held-out scenarios are "
            "report-only."
        ),
        "queue_development_only_time_weights": dict(
            zip(
                ["movement", "occupancy", "context_conflict"],
                queue_time_weights,
            )
        ),
        "station_recommended_weights": dict(
            zip(
                ["movement", "occupancy", "context_conflict"],
                station_weights,
            )
        ),
        "station_training_candidate_weights": dict(
            zip(
                ["movement", "occupancy", "context_conflict"],
                station_training_weights,
            )
        ),
        "station_training_candidate_accepted": station_candidate_accepted,
        "selection_protocol": {
            "queue": (
                "Development near-optimal shortlist plus disjoint stability "
                "selection using pooled mean trip time, with every term weight "
                "at least 0.10; the final test panel is evaluation-only."
            ),
            "station": (
                "Maximum development questionnaire NDCG@3, then minimum "
                "choice regret, with every term at least 0.10; the held-out "
                "split is evaluation-only."
            ),
        },
        "queue_base_config": {
            **asdict(base_config),
            "nominal_stop_time": base_config.nominal_stop_time,
            "full_batch_boarding_time": base_config.full_batch_boarding_time,
            "robot_observation_x": base_config.robot_observation_x,
            "door_centers_x": list(base_config.door_x),
        },
    }
    (args.output_dir / "best_weights.json").write_text(
        json.dumps(weights_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    save_figures(
        args.output_dir,
        station_weights,
        queue_weights,
        queue_search,
        queue_test,
        station_search,
        station_test,
    )
    save_paired_ablation_figure(args.output_dir, queue_pairs, station_pairs)
    write_report_v6(
        args.output_dir,
        args,
        station_weights,
        station_training_weights,
        station_candidate_accepted,
        queue_weights,
        queue_training_weights,
        queue_candidate_accepted,
        queue_time_weights,
        station_development,
        station_test_frame,
        station_test,
        queue_test,
        queue_pairs,
        station_pairs,
        len(queue_development),
        len(queue_test_scenarios),
        queue_design_summary,
    )
    validation = {
        "mechanics_tests_expected": 27,
        "queue_methods": int(queue_test.method.nunique()),
        "station_methods": int(station_test.method.nunique()),
        "queue_episode_rows": int(len(queue_test_episodes)),
        "random_policy_replicates": RANDOM_POLICY_REPLICATES,
        "expected_queue_episode_rows": int(
            len(queue_test_scenarios)
            * base_config.robots_per_scenario
            * (queue_test.method.nunique() - 1 + RANDOM_POLICY_REPLICATES)
        ),
        "queue_completion_rate_all_methods": float(queue_test.completion_rate.min()),
        "queue_weight_sum": float(sum(queue_weights)),
        "station_weight_sum": float(sum(station_weights)),
        "station_move_cost_range": [float(station.move_cost.min()), float(station.move_cost.max())],
        "station_occupancy_cost_range": [float(station.social_cost.min()), float(station.social_cost.max())],
        "station_context_cost_range": [float(station.context_cost.min()), float(station.context_cost.max())],
        "development_test_scenario_hash_overlap": len(
            set(split_payload["queue_development_hashes"])
            & set(split_payload["queue_test_hashes"])
        ),
        "development_test_content_hash_overlap": queue_design_summary[
            "development_test_content_hash_overlap"
        ],
        "all_pairwise_content_hash_overlaps": queue_design_summary[
            "all_pairwise_content_hash_overlaps"
        ],
        "development_unique_content_count": queue_design_summary[
            "development"
        ]["unique_content_hash_count"],
        "test_unique_content_count": queue_design_summary["test"][
            "unique_content_hash_count"
        ],
        "all_queue_scenarios_independent": bool(
            queue_design_summary["development"]["unique_content_hash_count"]
            == len(queue_development)
            and queue_design_summary["selection"]["unique_content_hash_count"]
            == len(queue_selection_scenarios)
            and queue_design_summary["test"]["unique_content_hash_count"]
            == len(queue_test_scenarios)
            and all(
                value == 0
                for value in queue_design_summary[
                    "all_pairwise_content_hash_overlaps"
                ].values()
            )
        ),
        "all_direction_patterns_present_development": bool(
            len(queue_design_summary["development"]["direction_pattern_counts"])
            == 8
        ),
        "all_direction_patterns_present_test": bool(
            len(queue_design_summary["test"]["direction_pattern_counts"])
            == 8
        ),
        "all_nonstatic_phase_patterns_present_development": bool(
            len(queue_design_summary["development"]["phase_pattern_counts"])
            == 7
        ),
        "all_nonstatic_phase_patterns_present_test": bool(
            len(queue_design_summary["test"]["phase_pattern_counts"])
            == 7
        ),
        "full_factorial_ablation_present": all(
            name in set(queue_test.method) and name in set(station_test.method)
            for name in [
                "Ablation: terms 2+3 (without movement)",
                "Ablation: terms 1+3 (without occupancy)",
                "Ablation: terms 1+2 (without context)",
                "Ablation: term 1 only (movement)",
                "Ablation: term 2 only (occupancy)",
                "Ablation: term 3 only (context)",
            ]
        ),
        "status": "pending",
    }
    validation["status"] = (
        "passed"
        if validation["queue_episode_rows"]
        == validation["expected_queue_episode_rows"]
        and validation["queue_completion_rate_all_methods"] >= 1.0 - EPS
        and validation["development_test_scenario_hash_overlap"] == 0
        and validation["development_test_content_hash_overlap"] == 0
        and validation["all_queue_scenarios_independent"]
        and validation["all_direction_patterns_present_development"]
        and validation["all_direction_patterns_present_test"]
        and validation["all_nonstatic_phase_patterns_present_development"]
        and validation["all_nonstatic_phase_patterns_present_test"]
        and validation["full_factorial_ablation_present"]
        else "failed"
    )
    (args.output_dir / "validation_checks.json").write_text(
        json.dumps(validation, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Results written to {args.output_dir.resolve()}", flush=True)


if __name__ == "__main__":
    main()
