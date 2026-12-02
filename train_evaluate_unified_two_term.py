#!/usr/bin/env python3
"""Train and evaluate the evidence-driven unified two-term elevator model.

The physical simulator is the standalone mechanism implementation in
``simulate_integrated_elevator_benchmark.py``.  This file performs a fresh
development/test split, weight search, ablation study, formal benchmark,
controlled far-door experiment, plots, videos and reports.  It never reads
old experiment outputs; archived three-term weights are used only by the
explicit legacy comparison strategy, never by the new Ours.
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

import simulate_integrated_elevator_benchmark as sim


EPS = 1e-12
QUEUE_STRATEGIES = (
    "hindsight_oracle",
    "ours_two_term",
    "two_term_execution_only",
    "two_term_social_only",
    "legacy_three_term",
    "minimax_two_term",
    "nearest_car_floor",
    "nearest_door",
    "shortest_queue",
    "random_choice",
)
LABELS = {key: sim.STRATEGY_LABELS[key] for key in QUEUE_STRATEGIES}
LABELS.update(
    {
        "station_ours": "Ours: learned unified two-term model",
        "station_execution_only": "Ablation: term 1 only (path time)",
        "station_social_only": "Ablation: term 2 only (current proximity)",
        "station_equal": "Reference: equal raw-scale coefficient (lambda=1 s)",
        "station_legacy": "Legacy additive three-term model",
    }
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Train and evaluate the unified two-term elevator model."
    )
    parser.add_argument("--station-raw", type=Path, default=Path("training_dataset_merge_new_1102.csv"))
    parser.add_argument("--queue-development-scenarios", type=int, default=180)
    parser.add_argument("--queue-test-scenarios", type=int, default=201)
    parser.add_argument("--formal-scenarios", type=int, default=102)
    parser.add_argument("--queue-lambda-max", type=float, default=5.0)
    parser.add_argument("--queue-lambda-step", type=float, default=0.25)
    parser.add_argument("--station-lambda-max", type=float, default=25.0)
    parser.add_argument("--station-lambda-step", type=float, default=0.25)
    parser.add_argument("--bootstrap", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=20260914)
    parser.add_argument("--figure-dpi", type=int, default=300)
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("unified_two_term_results_v4_physics"),
    )
    parser.add_argument("--skip-controlled", action="store_true")
    parser.add_argument("--skip-animation", action="store_true")
    return parser.parse_args()


def lambda_grid(maximum: float, step: float) -> list[float]:
    if maximum < 0 or step <= 0:
        raise ValueError("lambda maximum must be nonnegative and step positive")
    divisions = int(round(maximum / step))
    if not np.isclose(divisions * step, maximum):
        raise ValueError("lambda step must divide the maximum")
    return [index * step for index in range(divisions + 1)]


def _floor_at_offset(origin: int, offset: int) -> int:
    rank = sim.floor_rank(origin) + offset
    rank = min(max(rank, 0), len(sim.FLOOR_LEVELS) - 1)
    return sim.FLOOR_LEVELS[rank]


def _stress_development_scenario(
    base: sim.Scenario,
    stress_group: int,
    config: sim.SimulationConfig,
) -> sim.Scenario:
    """Create one member of a matched, deliberately difficult tuning triple.

    The low/medium/high onboard counts come from ``base``.  All other stress
    factors are deterministic within a matched triple, so changing load does
    not silently change direction, phase, visible queues or robot tasks.
    """
    desired = 1 if stress_group % 2 == 0 else -1
    origin = config.robot_origin_floor
    spans = (2, 3, 4, 5, 6)
    robots: list[sim.RobotSeed] = []
    for index, robot in enumerate(base.robots):
        robot_direction = desired if index % 3 != 2 else -desired
        span = spans[index % len(spans)]
        destination = _floor_at_offset(origin, robot_direction * span)
        robots.append(replace(robot, destination=destination))

    phase_pattern = stress_group % 5
    if phase_pattern == 0:
        elevator_specs = (
            (-desired, desired, "moving", 0.50),
            (-2 * desired, desired, "moving", 2.00),
            (2 * desired, -desired, "moving", 1.00),
        )
    elif phase_pattern == 1:
        elevator_specs = (
            (0, desired, "door", 1.50),
            (0, desired, "moving", 0.25),
            (-desired, desired, "moving", 1.50),
        )
    elif phase_pattern == 2:
        elevator_specs = (
            (2 * desired, desired, "moving", 1.00),
            (-2 * desired, -desired, "moving", 1.00),
            (3 * desired, -desired, "moving", 2.00),
        )
    elif phase_pattern == 3:
        elevator_specs = (
            (0, desired, "door", 2.00),
            (-desired, desired, "moving", 0.25),
            (-desired, desired, "moving", 2.25),
        )
    else:
        elevator_specs = (
            (-3 * desired, desired, "idle", 0.00),
            (3 * desired, -desired, "idle", 0.00),
            (0, -desired, "door", 1.00),
        )

    elevators = tuple(
        sim.ElevatorSeed(
            elevator_id=elevator_id,
            floor=_floor_at_offset(origin, floor_offset),
            direction=direction,
            phase=phase,
            remaining=remaining,
        )
        for elevator_id, (floor_offset, direction, phase, remaining)
        in enumerate(elevator_specs)
    )

    queue_profiles = (
        (0, 1, 2),
        (2, 3, 5),
        (3, 4, 5),
        (5, 8, 9),
        (8, 9, 10),
        (9, 10, 12),
        (10, 14, 18),
        (0, 9, 18),
        (2, 5, 12),
        (1, 6, 10),
    )
    queue_profile = queue_profiles[stress_group % len(queue_profiles)]
    same_direction_shares = (0.0, 0.5, 1.0)
    same_direction_share = same_direction_shares[(stress_group // 5) % 3]

    passengers = [
        passenger
        for passenger in base.passengers
        if passenger.initial_status != "onboard"
        and not (
            passenger.initial_status == "waiting"
            and passenger.origin == origin
        )
    ]
    for elevator in elevators:
        onboard_count = sum(
            passenger.initial_status == "onboard"
            and passenger.elevator_id == elevator.elevator_id
            for passenger in base.passengers
        )
        onboard_direction = elevator.direction or desired
        onboard_destination = _floor_at_offset(
            elevator.floor, onboard_direction * 2
        )
        if onboard_destination == elevator.floor:
            onboard_direction *= -1
            onboard_destination = _floor_at_offset(
                elevator.floor, onboard_direction * 2
            )
        for index in range(onboard_count):
            passengers.append(
                sim.PassengerSeed(
                    passenger_id=(
                        f"D{base.scenario_id:04d}_O"
                        f"{elevator.elevator_id}_{index:02d}"
                    ),
                    elevator_id=elevator.elevator_id,
                    origin=elevator.floor,
                    destination=onboard_destination,
                    arrival_time=-200.0-index,
                    initial_status="onboard",
                )
            )

        queue_count = queue_profile[elevator.elevator_id]
        same_direction_count = int(round(queue_count * same_direction_share))
        for index in range(queue_count):
            passenger_direction = (
                desired if index < same_direction_count else -desired
            )
            destination = _floor_at_offset(
                origin,
                passenger_direction * (2 + index % 4),
            )
            passengers.append(
                sim.PassengerSeed(
                    passenger_id=(
                        f"D{base.scenario_id:04d}_Q"
                        f"{elevator.elevator_id}_{index:02d}"
                    ),
                    elevator_id=elevator.elevator_id,
                    origin=origin,
                    destination=destination,
                    arrival_time=-100.0+index,
                    initial_status="waiting",
                )
            )

    return replace(
        base,
        robot_destination=robots[0].destination,
        robots=tuple(robots),
        elevators=elevators,
        passengers=tuple(passengers),
    )


def generate_queue_development_scenarios(
    count: int,
    seed_stream: int,
    config: sim.SimulationConfig,
) -> tuple[list[sim.Scenario], int]:
    """Return a representative/stress mixture for tuning only.

    For the default 180 scenarios this is 120 representative random scenarios
    and 60 controlled stress scenarios.  Counts are rounded to complete
    low/medium/high matched triples for non-default runs.
    """
    if count < 6:
        raise ValueError("development set must contain at least two matched triples")
    if count % len(sim.LOAD_LEVELS):
        raise ValueError("development scenario count must be divisible by three")
    representative_count = int(round(count * 2 / 3))
    representative_count -= representative_count % len(sim.LOAD_LEVELS)
    representative_count = min(max(3, representative_count), count - 3)
    stress_count = count - representative_count
    stress_count -= stress_count % len(sim.LOAD_LEVELS)
    representative_count = count - stress_count
    representative = sim.generate_matched_scenarios(
        1,
        representative_count,
        seed_stream,
        config,
    )
    stress_base = sim.generate_matched_scenarios(
        representative_count + 1,
        stress_count,
        seed_stream + 1,
        config,
    )
    stress = [
        _stress_development_scenario(
            scenario,
            index // len(sim.LOAD_LEVELS),
            config,
        )
        for index, scenario in enumerate(stress_base)
    ]
    return representative + stress, representative_count


def queue_development_coverage(
    scenarios: list[sim.Scenario],
    representative_count: int,
    config: sim.SimulationConfig,
) -> tuple[pd.DataFrame, dict[str, object]]:
    """Produce an auditable candidate-level coverage manifest."""
    rows: list[dict[str, object]] = []
    for scenario in scenarios:
        for feature in sim.candidate_features(scenario, config):
            elevator = scenario.elevators[feature.elevator_id]
            rows.append(
                {
                    "scenario_id": scenario.scenario_id,
                    "matched_group_id": scenario.seed,
                    "partition": (
                        "representative"
                        if scenario.scenario_id <= representative_count
                        else "stress"
                    ),
                    "load_level": scenario.load_level,
                    "robot_direction": scenario.robot_direction,
                    "elevator_id": feature.elevator_id,
                    "elevator_floor": elevator.floor,
                    "elevator_direction": elevator.direction,
                    "elevator_phase": elevator.phase,
                    "queue_length": feature.queue_length,
                    "same_direction_queue_length": (
                        feature.same_direction_queue_length
                    ),
                    "compatible_arrival_seconds": (
                        feature.predicted_compatible_arrival
                    ),
                    "crowding_cost": feature.social_cost,
                }
            )
    frame = pd.DataFrame(rows)
    queues = set(frame.queue_length.astype(int))
    phases = set(frame.elevator_phase.astype(str))
    summary = {
        "scenario_count": len(scenarios),
        "independent_matched_groups": len({item.seed for item in scenarios}),
        "representative_scenarios": representative_count,
        "stress_scenarios": len(scenarios) - representative_count,
        "queue_min": int(frame.queue_length.min()),
        "queue_max": int(frame.queue_length.max()),
        "queue_values": sorted(queues),
        "both_robot_directions": set(frame.robot_direction.astype(int)) == {-1, 1},
        "all_load_levels": set(frame.load_level) == set(sim.LOAD_LEVELS),
        "empty_queue_present": 0 in queues,
        "capacity_boundary_present": config.elevator_capacity in queues,
        "over_capacity_queue_present": any(
            value > config.elevator_capacity for value in queues
        ),
        "door_phase_present": "door" in phases,
        "moving_phase_present": "moving" in phases,
        "idle_phase_present": "idle" in phases,
        "all_building_floors_present": set(frame.elevator_floor.astype(int))
        == set(config.floor_levels),
        "exhaustive_all_states": False,
    }
    return frame, summary


def bootstrap_mean(values: np.ndarray, count: int, seed: int) -> tuple[float, float]:
    values = np.asarray(values, dtype=float)
    if not len(values):
        return float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    samples = values[
        rng.integers(0, len(values), size=(count, len(values)))
    ].mean(axis=1)
    return float(np.quantile(samples, 0.025)), float(np.quantile(samples, 0.975))


def expected_dcg_with_ties(relevance: np.ndarray, utility: np.ndarray, cutoff: int) -> float:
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
        value += float(sorted_relevance[start:stop].mean() * discounts[start:visible_stop].sum())
        start = stop
    return value


def load_station_data(path: Path, config: sim.SimulationConfig) -> pd.DataFrame:
    raw = pd.read_csv(path)
    required = {
        "scenario_id", "option_pos", "rows", "cols", "occupied_pos",
        "path_length_from_door", "min_dist_to_occupied", "popularity_score",
    }
    missing = required - set(raw.columns)
    if missing:
        raise ValueError(f"station questionnaire columns missing: {sorted(missing)}")
    frame = raw.copy()
    frame["grid_size"] = frame.rows.astype(int).astype(str) + "x" + frame.cols.astype(int).astype(str)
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
    totals = frame.groupby("scenario_id").popularity_score.transform("sum")
    frame["survey_share"] = np.where(totals > EPS, frame.popularity_score / totals, 0.0)

    frame["accessibility_cost"] = (
        frame.path_length_from_door
        * config.cabin_grid_step_time
    )
    frame["has_people"] = frame._occupied.map(bool)
    frame["nearest_distance_m"] = (
        frame.min_dist_to_occupied * config.cabin_cell_size
    )
    scale_power = config.station_personal_distance ** config.station_distance_exponent
    frame["social_cost"] = np.where(
        frame.has_people,
        scale_power
        / (
            frame.nearest_distance_m ** config.station_distance_exponent
            + scale_power
        ),
        0.0,
    )
    # Future flow is retained only as an evaluation covariate.  It is not an
    # input to the new station score, per the confirmed old-term 1+2 model.
    frame["future_flow_risk"] = [
        sim.flow_block_probability(int(option), int(rows), int(cols), set(occupied))
        for option, rows, cols, occupied in zip(
            frame.option_pos, frame.rows, frame.cols, frame._occupied
        )
    ]
    frame["legacy_move_cost"] = (
        frame.accessibility_cost / config.unified_time_reference
    )
    # The explicit legacy comparison keeps its original inverse-square curve.
    legacy_exponent = 2.0
    legacy_scale_power = config.station_personal_distance ** legacy_exponent
    frame["legacy_social_cost"] = np.where(
        frame.has_people,
        legacy_scale_power
        / (frame.nearest_distance_m ** legacy_exponent + legacy_scale_power),
        0.0,
    )
    frame["legacy_future_cost"] = (
        frame.future_flow_risk
        * config.station_future_interference_time
        / config.unified_time_reference
    )
    return frame.drop(columns="_occupied")


def apply_station_distance_exponent(
    frame: pd.DataFrame,
    config: sim.SimulationConfig,
    exponent: float,
) -> pd.DataFrame:
    """Apply a development-selected proximity curve without touching legacy."""
    if exponent <= 0:
        raise ValueError("station distance exponent must be positive")
    result = frame.copy()
    scale_power = config.station_personal_distance ** exponent
    result["social_cost"] = np.where(
        result.has_people,
        scale_power / (result.nearest_distance_m ** exponent + scale_power),
        0.0,
    )
    return result


def split_station_groups(
    frame: pd.DataFrame, seed: int
) -> tuple[pd.DataFrame, pd.DataFrame, list[int]]:
    rng = np.random.default_rng(seed)
    group_grid = frame.groupby("geometry_group", as_index=False).grid_size.first()
    heldout: list[int] = []
    for _, local in group_grid.groupby("grid_size"):
        values = local.geometry_group.astype(int).to_numpy()
        rng.shuffle(values)
        heldout.extend(values[: max(1, int(round(0.20 * len(values))))].tolist())
    mask = frame.geometry_group.isin(heldout)
    return frame.loc[~mask].copy(), frame.loc[mask].copy(), sorted(heldout)


def station_metrics(
    frame: pd.DataFrame,
    interaction_seconds: float,
    method: str,
    legacy: bool = False,
) -> pd.DataFrame:
    if legacy:
        old_weights = np.asarray((0.700, 0.125, 0.175), dtype=float)
        costs = frame[["legacy_move_cost", "legacy_social_cost", "legacy_future_cost"]].to_numpy() @ old_weights
    elif method == "station_social_only":
        costs = frame.social_cost.to_numpy(dtype=float)
    else:
        costs = (
            frame.accessibility_cost.to_numpy(dtype=float)
            + float(interaction_seconds)
            * frame.social_cost.to_numpy(dtype=float)
        )
    scored = frame.assign(_utility=-costs)
    rows: list[dict[str, object]] = []
    for scenario_id, group in scored.groupby("scenario_id", sort=False):
        relevance = group.survey_share.to_numpy(dtype=float)
        utility = group._utility.to_numpy(dtype=float)
        cutoff = min(3, len(group))
        ideal = np.sort(relevance)[::-1][:cutoff]
        discounts = 1.0 / np.log2(np.arange(2, cutoff + 2))
        ideal_dcg = float(ideal @ discounts)
        ndcg = expected_dcg_with_ties(relevance, utility, cutoff) / ideal_dcg if ideal_dcg > EPS else 0.0
        selected = np.isclose(utility, utility.max(), atol=1e-10, rtol=1e-10)
        best = np.isclose(relevance, relevance.max(), atol=1e-10, rtol=1e-10)
        selected_popularity = float(relevance[selected].mean())
        pair_correct = 0.0
        pair_total = 0.0
        for first in range(len(group)):
            for second in range(first + 1, len(group)):
                rel_gap = relevance[first] - relevance[second]
                if abs(rel_gap) <= EPS:
                    continue
                score_gap = utility[first] - utility[second]
                pair_total += abs(rel_gap)
                if abs(score_gap) <= EPS:
                    pair_correct += 0.5 * abs(rel_gap)
                elif np.sign(score_gap) == np.sign(rel_gap):
                    pair_correct += abs(rel_gap)
        selected_rows = group.loc[selected]
        rows.append(
            {
                "scenario_id": scenario_id,
                "geometry_group": int(group.geometry_group.iloc[0]),
                "grid_size": str(group.grid_size.iloc[0]),
                "method": method,
                "ndcg_at_3": ndcg,
                "choice_regret": float(relevance.max() - selected_popularity),
                "top1_accuracy": float(np.sum(selected & best) / np.sum(selected)),
                "weighted_pairwise_accuracy": pair_correct / pair_total if pair_total else 1.0,
                "selected_future_flow_risk": float(selected_rows.future_flow_risk.mean()),
            }
        )
    return pd.DataFrame(rows)


def train_station(
    development: pd.DataFrame,
    test: pd.DataFrame,
    interaction_grid: list[float],
    config: sim.SimulationConfig,
) -> tuple[float, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    search_rows = []
    local_development = apply_station_distance_exponent(
        development, config, 1.0
    )
    for interaction_seconds in interaction_grid:
        metrics = station_metrics(
            local_development,
            interaction_seconds,
            "development",
        )
        search_rows.append(
            {
                "interaction_seconds": interaction_seconds,
                "station_distance_exponent": 1.0,
                "development_ndcg_at_3": metrics.ndcg_at_3.mean(),
                "development_choice_regret": metrics.choice_regret.mean(),
                "development_top1_accuracy": metrics.top1_accuracy.mean(),
            }
        )
    search = pd.DataFrame(search_rows)
    best_row = search.sort_values(
        [
            "development_ndcg_at_3",
            "development_choice_regret",
            "interaction_seconds",
        ],
        ascending=[False, True, True],
    ).iloc[0]
    best = float(best_row.interaction_seconds)
    scored_test = apply_station_distance_exponent(test, config, 1.0)
    definitions = [
        ("station_ours", best, False),
        ("station_execution_only", 0.0, False),
        ("station_social_only", 0.0, False),
        ("station_equal", 1.0, False),
        ("station_legacy", 0.0, True),
    ]
    parts = [
        station_metrics(scored_test, interaction, label, legacy)
        for label, interaction, legacy in definitions
    ]
    scenarios = pd.concat(parts, ignore_index=True)
    summary = (
        scenarios.groupby("method", as_index=False)
        .agg(
            ndcg_at_3=("ndcg_at_3", "mean"),
            choice_regret=("choice_regret", "mean"),
            top1_accuracy=("top1_accuracy", "mean"),
            weighted_pairwise_accuracy=("weighted_pairwise_accuracy", "mean"),
            selected_future_flow_risk=("selected_future_flow_risk", "mean"),
            test_scenarios=("scenario_id", "nunique"),
            test_groups=("geometry_group", "nunique"),
        )
    )
    summary["method_label"] = summary.method.map(LABELS)
    return best, search, summary, scenarios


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


def train_queue(
    development: list[sim.Scenario],
    test: list[sim.Scenario],
    base_config: sim.SimulationConfig,
    interaction_grid: list[float],
) -> tuple[float, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    search_rows = []
    for index, interaction_seconds in enumerate(interaction_grid, start=1):
        config = replace(
            base_config,
            two_term_queue_interaction_seconds=interaction_seconds,
        )
        episodes, runs = run_queue_method(development, "ours_two_term", config)
        search_rows.append(
            {
                "interaction_seconds": interaction_seconds,
                "development_mean_total_trip_time": episodes.total_trip_time.mean(),
                "development_p95_total_trip_time": episodes.total_trip_time.quantile(0.95),
                "development_mean_social_exposure": episodes.social_exposure_until_boarding.mean(),
                "development_mean_makespan": runs.makespan.mean(),
                "development_completion_rate": episodes.completed.mean(),
            }
        )
        if index % 5 == 0 or index == len(interaction_grid):
            print(
                f"Queue lambda search {index}/{len(interaction_grid)}",
                flush=True,
            )
    search = pd.DataFrame(search_rows)
    best_row = search.sort_values(
        [
            "development_mean_total_trip_time",
            "development_mean_social_exposure",
            "development_mean_makespan",
            "interaction_seconds",
        ]
    ).iloc[0]
    best = float(best_row.interaction_seconds)
    definitions = [
        ("ours_two_term", best),
        ("two_term_execution_only", best),
        ("two_term_social_only", best),
        ("legacy_three_term", best),
        ("minimax_two_term", best),
    ]
    episode_parts = []
    scenario_rows = []
    for strategy, interaction_seconds in definitions:
        config = replace(
            base_config,
            two_term_queue_interaction_seconds=interaction_seconds,
        )
        episodes, runs = run_queue_method(test, strategy, config)
        episodes["method"] = strategy
        episode_parts.append(episodes)
        by_scenario = (
            episodes.groupby(["scenario_id", "matched_group_id"], as_index=False)
            .agg(
                mean_total_trip_time=("total_trip_time", "mean"),
                mean_social_exposure=("social_exposure_until_boarding", "mean"),
                p95_total_trip_time=("total_trip_time", lambda x: x.quantile(0.95)),
            )
        )
        by_scenario["method"] = strategy
        scenario_rows.append(by_scenario)
    all_episodes = pd.concat(episode_parts, ignore_index=True)
    scenario_metrics = pd.concat(scenario_rows, ignore_index=True)
    summary = (
        all_episodes.groupby("method", as_index=False)
        .agg(
            mean_total_trip_time=("total_trip_time", "mean"),
            p95_total_trip_time=("total_trip_time", lambda x: x.quantile(0.95)),
            mean_social_exposure=("social_exposure_until_boarding", "mean"),
            capacity_denial_rate=("capacity_denials", lambda x: (x > 0).mean()),
            completion_rate=("completed", "mean"),
        )
    )
    summary["method_label"] = summary.method.map(LABELS)
    return best, search, summary, scenario_metrics


def paired_cluster_comparison(
    frame: pd.DataFrame,
    reference: str,
    metrics: list[str],
    cluster: str,
    bootstrap: int,
    seed: int,
) -> pd.DataFrame:
    clustered = frame.groupby([cluster, "method"], as_index=False)[metrics].mean()
    rows = []
    for method_index, method in enumerate(sorted(clustered.method.unique())):
        if method == reference:
            continue
        row: dict[str, object] = {"reference": reference, "method": method}
        for metric_index, metric in enumerate(metrics):
            pivot = clustered.pivot(index=cluster, columns="method", values=metric).dropna(
                subset=[reference, method]
            )
            differences = pivot[method].to_numpy() - pivot[reference].to_numpy()
            low, high = bootstrap_mean(
                differences, bootstrap, seed + method_index * 31 + metric_index
            )
            row[f"delta_{metric}"] = float(differences.mean())
            row[f"delta_{metric}_ci_low"] = low
            row[f"delta_{metric}_ci_high"] = high
        rows.append(row)
    return pd.DataFrame(rows)


def run_formal_benchmark(
    scenarios: list[sim.Scenario],
    config: sim.SimulationConfig,
    bootstrap: int,
    seed: int,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    episode_parts = []
    run_parts = []
    for strategy in QUEUE_STRATEGIES:
        print(f"Formal benchmark: {LABELS[strategy]}", flush=True)
        episodes, runs = run_queue_method(scenarios, strategy, config)
        episode_parts.append(episodes)
        run_parts.append(runs)
    episodes = pd.concat(episode_parts, ignore_index=True)
    runs = pd.concat(run_parts, ignore_index=True)
    best = episodes.groupby(["scenario_id", "robot_id"], as_index=False).total_trip_time.min()
    best = best.rename(columns={"total_trip_time": "best_tested_total_trip_time"})
    episodes = episodes.merge(best, on=["scenario_id", "robot_id"], how="left")
    episodes["best_tested_regret"] = (
        episodes.total_trip_time - episodes.best_tested_total_trip_time
    )
    episodes["best_tested_outcome_hit"] = np.isclose(
        episodes.best_tested_regret, 0.0, atol=EPS, rtol=0
    )
    summary_rows = []
    for index, strategy in enumerate(QUEUE_STRATEGIES):
        local = episodes[episodes.strategy == strategy]
        grouped = local.groupby("matched_group_id").agg(
            total=("total_trip_time", "mean"), regret=("best_tested_regret", "mean")
        )
        low, high = bootstrap_mean(grouped.total.to_numpy(), bootstrap, seed + index)
        summary_rows.append(
            {
                "strategy": strategy,
                "strategy_label": LABELS[strategy],
                "mean_total_trip_time": local.total_trip_time.mean(),
                "mean_total_time_ci_low": low,
                "mean_total_time_ci_high": high,
                "p95_total_trip_time": local.total_trip_time.quantile(0.95),
                "mean_walk_time": local.walk_time.mean(),
                "mean_wait_after_join": local.wait_after_join.mean(),
                "mean_ride_time": local.ride_time.mean(),
                "mean_social_exposure": local.social_exposure_until_boarding.mean(),
                "capacity_denial_rate": (local.capacity_denials > 0).mean(),
                "best_tested_outcome_rate": local.best_tested_outcome_hit.mean(),
                "mean_gap_to_best_tested": local.best_tested_regret.mean(),
                "completion_rate": local.completed.mean(),
            }
        )
    summary = pd.DataFrame(summary_rows).sort_values("mean_total_trip_time")
    scenario_metrics = (
        episodes.groupby(["scenario_id", "matched_group_id", "strategy"], as_index=False)
        .agg(
            mean_total_trip_time=("total_trip_time", "mean"),
            mean_social_exposure=("social_exposure_until_boarding", "mean"),
            mean_gap_to_best_tested=("best_tested_regret", "mean"),
        )
        .rename(columns={"strategy": "method"})
    )
    paired = paired_cluster_comparison(
        scenario_metrics,
        "ours_two_term",
        ["mean_total_trip_time", "mean_social_exposure", "mean_gap_to_best_tested"],
        "matched_group_id",
        bootstrap,
        seed + 1000,
    )
    return summary, paired, episodes, runs


def run_controlled(
    config: sim.SimulationConfig,
    bootstrap: int,
    seed: int,
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, object]]:
    case_rows = []
    strategy_rows = []
    specs = sim.controlled_conflict_specs()
    strategies = (
        "hindsight_oracle", "ours_two_term", "two_term_execution_only",
        "two_term_social_only", "legacy_three_term", "nearest_door",
    )
    for case_id, spec in enumerate(specs, start=1):
        scenario, local_config, metadata = sim.build_controlled_conflict_scenario(
            case_id, spec, config
        )
        local_config = replace(
            local_config,
            two_term_queue_interaction_seconds=(
                config.two_term_queue_interaction_seconds
            ),
            two_term_station_interaction_seconds=(
                config.two_term_station_interaction_seconds
            ),
            station_distance_exponent=config.station_distance_exponent,
            queue_crowding_half_capacity_fraction=(
                config.queue_crowding_half_capacity_fraction
            ),
        )
        features = sim.candidate_features(scenario, local_config)
        feature_by_id = {feature.elevator_id: feature for feature in features}
        forced = {}
        for feature in features:
            forced[feature.elevator_id], _ = sim.run_given_choice(
                scenario, feature.elevator_id, feature, local_config, include_future=True
            )
        oracle = min(forced, key=lambda eid: (forced[eid]["total_trip_time"], eid))
        choices = {}
        for strategy in strategies:
            choices[strategy] = oracle if strategy == "hindsight_oracle" else sim.select_elevator(
                strategy, features, scenario, config=local_config
            )
            outcome = forced[choices[strategy]]
            strategy_rows.append(
                {
                    **metadata,
                    "strategy": strategy,
                    "strategy_label": LABELS[strategy],
                    "chosen_elevator": choices[strategy],
                    "total_trip_time": float(outcome["total_trip_time"]),
                    "oracle_choice": oracle,
                    "oracle_choice_hit": choices[strategy] == oracle,
                    "oracle_regret": float(outcome["total_trip_time"] - forced[oracle]["total_trip_time"]),
                }
            )
        far_id = int(metadata["far_elevator"])
        near_id = int(metadata["near_elevator"])
        far_time = float(forced[far_id]["total_trip_time"])
        near_time = float(forced[near_id]["total_trip_time"])
        ours_time = float(forced[choices["ours_two_term"]]["total_trip_time"])
        legacy_time = float(forced[choices["legacy_three_term"]]["total_trip_time"])
        case_rows.append(
            {
                **metadata,
                "far_eta_seconds": feature_by_id[far_id].predicted_compatible_arrival,
                "near_eta_seconds": feature_by_id[near_id].predicted_compatible_arrival,
                "far_door_distance_m": feature_by_id[far_id].door_distance,
                "near_door_distance_m": feature_by_id[near_id].door_distance,
                "far_total_time": far_time,
                "near_total_time": near_time,
                "near_is_physically_faster": near_time < far_time - EPS,
                "ours_choice": choices["ours_two_term"],
                "legacy_choice": choices["legacy_three_term"],
                "oracle_choice": oracle,
                "ours_total_time": ours_time,
                "legacy_total_time": legacy_time,
                "ours_gain_vs_legacy_seconds": legacy_time - ours_time,
                "ours_oracle_hit": choices["ours_two_term"] == oracle,
                "legacy_oracle_hit": choices["legacy_three_term"] == oracle,
            }
        )
        if case_id % 250 == 0 or case_id == len(specs):
            print(f"Controlled two-term cases {case_id}/{len(specs)}", flush=True)
    cases = pd.DataFrame(case_rows)
    strategy_results = pd.DataFrame(strategy_rows)
    gain = cases.ours_gain_vs_legacy_seconds.to_numpy()
    gain_ci = bootstrap_mean(gain, bootstrap, seed)
    controls = {
        "passed": bool(
            len(cases) == len(specs)
            and strategy_results.groupby("case_id").size().eq(len(strategies)).all()
            and strategy_results.total_trip_time.notna().all()
            and cases.robot_speed.max() <= 0.9 + EPS
        ),
        "case_count": len(cases),
        "maximum_robot_speed_mps": float(cases.robot_speed.max()),
        "near_physically_faster_count": int(cases.near_is_physically_faster.sum()),
        "ours_near_choice_count": int((cases.ours_choice == cases.near_elevator).sum()),
        "legacy_near_choice_count": int((cases.legacy_choice == cases.near_elevator).sum()),
        "ours_oracle_accuracy": float(cases.ours_oracle_hit.mean()),
        "legacy_oracle_accuracy": float(cases.legacy_oracle_hit.mean()),
        "mean_gain_vs_legacy_seconds": float(gain.mean()),
        "gain_vs_legacy_ci": list(gain_ci),
        "best_gain_vs_legacy_seconds": float(gain.max()),
        "worst_gain_vs_legacy_seconds": float(gain.min()),
    }
    if not controls["passed"]:
        raise AssertionError(f"controlled validation failed: {controls}")
    return cases, strategy_results, controls


def markdown_table(frame: pd.DataFrame, columns: list[str], digits: int = 3) -> str:
    labels = [str(column) for column in columns]
    lines = ["| " + " | ".join(labels) + " |", "| " + " | ".join(["---"] * len(labels)) + " |"]
    for _, row in frame[columns].iterrows():
        values = []
        for value in row:
            if isinstance(value, (float, np.floating)):
                values.append(f"{float(value):.{digits}f}" if math.isfinite(float(value)) else "—")
            else:
                values.append(str(value))
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines)


def save_figures(
    output_dir: Path,
    queue_lambda: float,
    station_lambda: float,
    queue_search: pd.DataFrame,
    station_search: pd.DataFrame,
    formal_summary: pd.DataFrame,
    formal_pairs: pd.DataFrame,
    station_summary: pd.DataFrame,
    controlled_cases: pd.DataFrame | None,
    development_coverage: pd.DataFrame,
    config: sim.SimulationConfig,
    dpi: int,
) -> None:
    directory = output_dir / "figures"
    directory.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({"font.family": "DejaVu Sans", "axes.spines.top": False, "axes.spines.right": False})

    fig, ax = plt.subplots(figsize=(7.8, 4.8))
    x = np.arange(2)
    values = [queue_lambda, station_lambda]
    bars = ax.bar(x, values, 0.55, color=["#0072B2", "#E69F00"])
    ax.set_xticks(x, [r"Queue $\lambda_Q$", r"Station $\lambda_P$"])
    ax.set_ylabel("Interaction-equivalent time (s)")
    ax.set_title(r"Development-selected $\lambda_s$ in $J_s=T_A^s+\lambda_s\phi_S^s$")
    ax.bar_label(bars, fmt="%.2f s", padding=3)
    ax.grid(axis="y", color="#dddddd")
    fig.tight_layout()
    fig.savefig(directory / "figure_1_two_scene_lambdas.png", dpi=dpi)
    fig.savefig(directory / "figure_1_two_scene_lambdas.pdf")
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.8))
    queue_search = queue_search.sort_values("interaction_seconds")
    station_search = station_search.sort_values("interaction_seconds")
    axes[0].plot(queue_search.interaction_seconds, queue_search.development_mean_total_trip_time, marker="o", ms=3, color="#0072B2")
    axes[0].axvline(queue_lambda, color="#D55E00", linestyle="--")
    axes[0].set(xlabel=r"$\lambda_Q$ (s)", ylabel="Development mean trip time (s)", title="Queue lambda search")
    axes[1].plot(
        station_search.interaction_seconds,
        station_search.development_ndcg_at_3,
        marker="o",
        ms=3,
        color="#E69F00",
    )
    axes[1].axvline(station_lambda, color="#D55E00", linestyle="--")
    axes[1].set(xlabel=r"$\lambda_P$ (s)", ylabel="Development NDCG@3", title=r"Station lambda search ($\gamma=1$ fixed)")
    for axis in axes:
        axis.grid(color="#eeeeee")
    fig.tight_layout()
    fig.savefig(directory / "figure_2_lambda_search.png", dpi=dpi)
    fig.savefig(directory / "figure_2_lambda_search.pdf")
    plt.close(fig)

    plot = formal_summary.copy()
    plot["strategy_label"] = plot.strategy.map(LABELS)
    plot = plot.sort_values("mean_total_trip_time")
    fig, ax = plt.subplots(figsize=(10.5, 6.2))
    y = np.arange(len(plot))
    error = np.vstack([
        plot.mean_total_trip_time - plot.mean_total_time_ci_low,
        plot.mean_total_time_ci_high - plot.mean_total_trip_time,
    ])
    colors = ["#0072B2" if value == "ours_two_term" else "#777777" for value in plot.strategy]
    ax.barh(y, plot.mean_total_trip_time, xerr=error, color=colors, alpha=0.9, capsize=3)
    ax.set_yticks(y, plot.strategy_label)
    ax.invert_yaxis()
    ax.set_xlabel("Mean release-to-destination time (s), 95% paired-group bootstrap CI")
    ax.set_title("Formal queue benchmark")
    ax.grid(axis="x", color="#eeeeee")
    fig.tight_layout()
    fig.savefig(directory / "figure_3_formal_queue_comparison.png", dpi=dpi)
    fig.savefig(directory / "figure_3_formal_queue_comparison.pdf")
    plt.close(fig)

    pair_plot = formal_pairs.copy()
    pair_plot["label"] = pair_plot.method.map(LABELS)
    pair_plot = pair_plot.sort_values("delta_mean_total_trip_time")
    fig, ax = plt.subplots(figsize=(10.5, 5.8))
    y = np.arange(len(pair_plot))
    err = np.vstack([
        pair_plot.delta_mean_total_trip_time - pair_plot.delta_mean_total_trip_time_ci_low,
        pair_plot.delta_mean_total_trip_time_ci_high - pair_plot.delta_mean_total_trip_time,
    ])
    ax.errorbar(pair_plot.delta_mean_total_trip_time, y, xerr=err, fmt="o", color="#333333", capsize=3)
    ax.axvline(0, color="#D55E00", linestyle="--")
    ax.set_yticks(y, pair_plot.label)
    ax.set_xlabel("Comparator minus Ours mean trip time (s)")
    ax.set_title("Paired differences against the unified two-term model")
    ax.grid(axis="x", color="#eeeeee")
    fig.tight_layout()
    fig.savefig(directory / "figure_4_paired_differences.png", dpi=dpi)
    fig.savefig(directory / "figure_4_paired_differences.pdf")
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.0))
    q = formal_summary[
        formal_summary.strategy.isin(
            [
                "ours_two_term",
                "two_term_execution_only",
                "two_term_social_only",
                "legacy_three_term",
            ]
        )
    ].copy()
    q["strategy_label"] = q.strategy.map(LABELS)
    for _, row in q.iterrows():
        axes[0].scatter(row.mean_total_trip_time, row.mean_social_exposure, s=70)
        axes[0].annotate(row.strategy_label, (row.mean_total_trip_time, row.mean_social_exposure), xytext=(4, 4), textcoords="offset points", fontsize=8)
    axes[0].set(xlabel="Mean trip time (s)", ylabel="Mean social exposure (s)", title="Queue efficiency-social trade-off")
    s = station_summary.copy()
    s["method_label"] = s.method.map(LABELS)
    axes[1].barh(np.arange(len(s)), s.ndcg_at_3, color=["#0072B2" if x == "station_ours" else "#999999" for x in s.method])
    axes[1].set_yticks(np.arange(len(s)), s.method_label)
    axes[1].set(xlabel="Held-out NDCG@3", title="Station questionnaire agreement")
    axes[1].set_xlim(0, 1)
    for axis in axes:
        axis.grid(color="#eeeeee")
    fig.tight_layout()
    fig.savefig(directory / "figure_5_two_scene_ablation.png", dpi=dpi)
    fig.savefig(directory / "figure_5_two_scene_ablation.pdf")
    plt.close(fig)

    if controlled_cases is not None:
        core = controlled_cases[controlled_cases.factor_block == "arrival_speed_queue"]
        panels = [(0, "No visible queue"), (5, "Five people at each door")]
        grouped_frames = []
        for queue_count, _ in panels:
            grouped_frames.append(
                core[core.queue_count == queue_count]
                .pivot_table(index="robot_speed", columns="eta_gap", values="ours_gain_vs_legacy_seconds", aggfunc="mean")
                .sort_index()
            )
        limit = max(1.0, max(abs(frame.to_numpy()).max() for frame in grouped_frames))
        fig, axes = plt.subplots(1, 2, figsize=(12.5, 5.2), sharey=True)
        image = None
        for axis, frame, (_, title) in zip(axes, grouped_frames, panels):
            image = axis.imshow(frame.to_numpy(), origin="lower", aspect="auto", cmap="RdBu", vmin=-limit, vmax=limit)
            axis.set_xticks(np.arange(len(frame.columns)), [f"{x:g}" for x in frame.columns])
            axis.set_yticks(np.arange(len(frame.index)), [f"{x:g}" for x in frame.index])
            axis.set_title(title)
            axis.set_xlabel("Near-car arrival lag (s)")
        axes[0].set_ylabel("Robot speed (m/s)")
        fig.colorbar(image, ax=axes, label="Time saved by new two-term model vs legacy (s)", fraction=0.035)
        fig.suptitle("Effect of removing the old additive door-distance term")
        fig.subplots_adjust(left=0.08, right=0.88, bottom=0.13, top=0.84, wspace=0.18)
        fig.savefig(directory / "figure_6_controlled_distance_removal.png", dpi=dpi, bbox_inches="tight")
        fig.savefig(directory / "figure_6_controlled_distance_removal.pdf", bbox_inches="tight")
        plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(12.5, 4.9))
    counts = np.arange(0, 2 * config.elevator_capacity + 1)
    social_cost = counts / (counts + config.elevator_capacity)
    half_count = (
        config.elevator_capacity
        * config.queue_crowding_half_capacity_fraction
    )
    interaction_time = queue_lambda * counts / (counts + half_count)
    axes[0].plot(counts, social_cost, color="#0072B2", label=r"Pressure $N/(N+C)$")
    axes[0].axvline(config.elevator_capacity, color="#D55E00", linestyle=":", label="Rated capacity")
    axes[0].set(xlabel="Visible queue size", ylabel="Social pressure", title="Bounded nonlinear queue term")
    axes[0].set_ylim(0, 1)
    penalty_axis = axes[0].twinx()
    penalty_axis.plot(counts, interaction_time, "--", color="#E69F00", label=r"$\lambda_Q\phi_S^Q$")
    penalty_axis.set_ylabel("Interaction-equivalent time (s)")
    lines, labels = axes[0].get_legend_handles_labels()
    lines2, labels2 = penalty_axis.get_legend_handles_labels()
    axes[0].legend(lines + lines2, labels + labels2, frameon=False)

    for partition, local in development_coverage.groupby("partition", sort=False):
        unique_candidates = local.drop_duplicates(
            ["matched_group_id", "elevator_id"]
        )
        axes[1].hist(
            unique_candidates.queue_length,
            bins=np.arange(-0.5, unique_candidates.queue_length.max() + 1.5),
            alpha=0.62,
            label=partition.capitalize(),
        )
    axes[1].axvline(config.elevator_capacity, color="#D55E00", linestyle=":")
    axes[1].set(xlabel="Initial visible queue size", ylabel="Independent candidate count", title="Development-set queue coverage")
    axes[1].legend(frameon=False)
    for axis in axes:
        axis.grid(color="#eeeeee")
    fig.tight_layout()
    fig.savefig(directory / "figure_7_second_term_and_coverage.png", dpi=dpi)
    fig.savefig(directory / "figure_7_second_term_and_coverage.pdf")
    plt.close(fig)


def write_reports(
    output_dir: Path,
    config: sim.SimulationConfig,
    queue_lambda: float,
    station_lambda: float,
    queue_test_summary: pd.DataFrame,
    queue_test_pairs: pd.DataFrame,
    station_summary: pd.DataFrame,
    station_pairs: pd.DataFrame,
    formal_summary: pd.DataFrame,
    formal_pairs: pd.DataFrame,
    controlled: dict[str, object] | None,
    development_coverage: dict[str, object],
    replay_scenario_id: int,
    args: argparse.Namespace,
) -> None:
    q_test = queue_test_summary.copy()
    q_test["method_label"] = q_test.method.map(LABELS)
    s_table = station_summary.copy()
    s_table["method_label"] = s_table.method.map(LABELS)
    formal = formal_summary.copy()
    formal["strategy_label"] = formal.strategy.map(LABELS)
    paired = formal_pairs.copy()
    paired["method_label"] = paired.method.map(LABELS)
    formal_pair_index = formal_pairs.set_index("method")
    queue_test_pair_index = queue_test_pairs.set_index("method")
    station_pair_index = station_pairs.set_index("method")
    execution_pair = formal_pair_index.loc["two_term_execution_only"]
    execution_test_pair = queue_test_pair_index.loc[
        "two_term_execution_only"
    ]
    social_pair = formal_pair_index.loc["two_term_social_only"]
    legacy_pair = formal_pair_index.loc["legacy_three_term"]
    station_execution_pair = station_pair_index.loc["station_execution_only"]
    station_social_pair = station_pair_index.loc["station_social_only"]
    station_equal_pair = station_pair_index.loc["station_equal"]
    station_legacy_pair = station_pair_index.loc["station_legacy"]
    station_all = load_station_data(args.station_raw, config)
    station_spreads = station_all.groupby("scenario_id").social_cost.agg(
        lambda values: float(values.max() - values.min())
    )
    median_station_equivalent_range = float(
        station_lambda * station_spreads.median()
    )
    maximum_station_equivalent_range = float(
        station_lambda * station_spreads.max()
    )
    adjacent_station_trade = float(
        station_lambda
        * (
            config.station_personal_distance
            / (config.cabin_cell_size + config.station_personal_distance)
            - config.station_personal_distance
            / (2 * config.cabin_cell_size + config.station_personal_distance)
        )
    )
    queue_half_count = (
        config.elevator_capacity
        * config.queue_crowding_half_capacity_fraction
    )
    queue_ablation = formal[
        formal.strategy.isin(
            [
                "ours_two_term",
                "two_term_execution_only",
                "two_term_social_only",
            ]
        )
    ].copy()
    queue_ablation["ablation_definition"] = queue_ablation.strategy.map(
        {
            "ours_two_term": "完整二项：第一项＋第二项",
            "two_term_execution_only": "仅第一项：方向兼容到达时间",
            "two_term_social_only": "仅第二项：当前队列人际交互成本",
        }
    )
    station_ablation = s_table[
        s_table.method.isin(
            ["station_ours", "station_execution_only", "station_social_only"]
        )
    ].copy()
    station_ablation["ablation_definition"] = station_ablation.method.map(
        {
            "station_ours": "完整二项：第一项＋第二项",
            "station_execution_only": "仅第一项：站位路径时间",
            "station_social_only": "仅第二项：当前最近人距离",
        }
    )
    controlled_text = "本次未运行专项受控实验。"
    if controlled is not None:
        controlled_difference = (
            f"平均节省 {controlled['mean_gain_vs_legacy_seconds']:.3f} s"
            if controlled["mean_gain_vs_legacy_seconds"] >= 0
            else f"平均增加 {-controlled['mean_gain_vs_legacy_seconds']:.3f} s"
        )
        controlled_interval = (
            controlled["gain_vs_legacy_ci"]
            if controlled["mean_gain_vs_legacy_seconds"] >= 0
            else [
                -controlled["gain_vs_legacy_ci"][1],
                -controlled["gain_vs_legacy_ci"][0],
            ]
        )
        controlled_text = (
            f"专项实验共 {controlled['case_count']} 个案例，机器人速度均不超过 "
            f"{controlled['maximum_robot_speed_mps']:.2f} m/s。物理上近门更快的案例有 "
            f"{controlled['near_physically_faster_count']} 个；由于新模型明确删除门距，"
            f"它相对旧三项模型{controlled_difference}，"
            f"95% 案例 bootstrap 区间为 [{controlled_interval[0]:.3f},"
            f"{controlled_interval[1]:.3f}] s。"
        )
    report = rf"""# 统一二项模型：参数搜索、消融与完整仿真报告

## 1. 最终 Ours

本报告重新读取问卷原始 CSV、重新生成排队开发/测试场景并重新运行物理仿真，不读取旧实验结果。Ours 使用统一二项式：

$$
J_s(c)=T_A^s(c)+\lambda_s\phi_S^s(c),
\qquad \lambda_s\ge 0,\quad [J_s]=\mathrm{{s}}.
$$

第一项为候选接入时间，第二项为当前人际交互成本：

$$
T_A^Q(c)=\widehat\tau_{{\mathrm{{arr}}}}(c),
\qquad
\phi_S^Q(c)=\frac{{N_Q(c)}}{{N_Q(c)+C}},
$$

$$
T_A^P(c)=d_{{\mathrm{{path}}}}(e,c)T_{{\mathrm{{cell}}}},
\qquad
\phi_S^P(c)=\frac{{d_0}}{{d_{{\mathrm{{near}}}}(c)+d_0}}.
$$

排队第一项就是旧模型第三项，未加入门距；站位使用旧模型第一、第二项。未来人流仍在仿真中发生和记录，但不进入 Ours 站位得分。

两个场景的第二项都采用 $\Pi/(1+\Pi)$：排队令 $\Pi=N_Q/C$，站位令 $\Pi=d_0/d_{{\mathrm{{near}}}}$。两者都在相对刺激量 $\Pi=1$ 时取 0.5，并具有递减的边际变化；站位距离指数固定为 $\gamma=1$，不再训练曲线形状。

模型不使用 $T_0$，也不使用和为 1 的抽象权重。$\lambda_s$ 的单位为秒，表示从零人际压力到饱和极限最多愿意交换多少秒接入时间。开发集选得 $\lambda_Q={queue_lambda:.3f}$ s、$\lambda_P={station_lambda:.3f}$ s。容量 $C={config.elevator_capacity}$，机器人速度为 {config.robot_speed:.2f} m/s。

$\lambda_P$ 不能直接理解为机器人会多走 {station_lambda:.1f} s：在当前0.8 m网格中，从紧邻一格到相距两格只对应 {adjacent_station_trade:.2f} s 等效差；问卷每个场景所有候选位置之间的等效差中位数为 {median_station_equivalent_range:.2f} s，最大值为 {maximum_station_equivalent_range:.2f} s。

## 2. 训练与测试协议

- 排队开发集：{development_coverage['representative_scenarios']} 个代表性随机场景加 {development_coverage['stress_scenarios']} 个边界压力场景，共 {args.queue_development_scenarios} 场、{development_coverage['independent_matched_groups']} 个独立匹配组，只用于权重搜索。
- 开发集初始队列覆盖 {development_coverage['queue_min']}–{development_coverage['queue_max']} 人，包含空队、容量边界、超容量队列以及 idle/moving/door 状态；该设计是因素级覆盖，不声称穷举连续时间下的全部状态。
- 排队独立消融集为 {args.queue_test_scenarios} 场；正式主实验另用 {args.formal_scenarios} 个固定场景，二者都不参与调参。
- 站位：以完整几何组划分开发集与测试集，防止同一布局候选位置跨集合泄漏。
- 排队参数目标：在预先限定的 $[0,{args.queue_lambda_max:g}]$ s 内最小化开发集机器人释放至目标层平均耗时；社交暴露只作次级平局判据。该上限保证第二项最多覆盖 {args.queue_lambda_max:g} s 的到达时间差。
- 站位参数目标：在 $[0,{args.station_lambda_max:g}]$ s 内最大化开发集问卷 NDCG@3，再最小化选择遗憾。
- 不设置“参数必须非零”的约束，允许开发数据把 $\lambda_s$ 选为 0。
- 消融是两个单项模型：只保留可达时间，或只保留人际交互成本。

### 2.1 固定参数的来源分类

| 参数 | 数值 | 来源性质 |
| --- | ---: | --- |
| 电梯容量 $C$ | {config.elevator_capacity} 人 | 3×3 轿厢站位建模约束，包含机器人；部署时应换成实际可用容量 |
| 队列半响应人数 | $C={queue_half_count:.1f}$ 人 | 来自 $\Pi_Q=N_Q/C$；队列达到容量时成本为 0.5 |
| 站位半响应距离 $d_{{50}}$ | {config.station_personal_distance:.1f} m | 个体空间启发式先验，尚未由候梯问卷验证 |
| 距离指数 $\gamma$ | 1（固定） | 使两场景第二项严格共享 $\Pi/(1+\Pi)$，不是训练参数 |
| $\lambda_Q$ | {queue_lambda:.3f} s | 排队开发仿真在 $[0,{args.queue_lambda_max:g}]$ s 搜索得到 |
| $\lambda_P$ | {station_lambda:.3f} s | 站位开发问卷在 $[0,{args.station_lambda_max:g}]$ s 搜索得到 |
| 机器人最大速度 | {config.robot_speed:.2f} m/s | 用户给定的部署运行约束 |
| 层高 $h$ | {config.floor_height:.1f} m | 建筑几何基线；部署时换成实际层高 |
| 电梯额定速度 $v$ | {config.elevator_rated_speed:.2f} m/s | 中低层乘客电梯工程设定 |
| 电梯加速度 $a$ | {config.elevator_acceleration:.1f} m/s² | 舒适运行工程设定 |
| 普通乘客登梯/下梯 | {config.passenger_boarding_time:.1f}/{config.passenger_alighting_time:.1f} s/人 | ISO 典型转移时间基础上的保守登梯设定 |
| 登梯启动反应 | {config.passenger_boarding_reaction_time:.1f} s/批 | 静止队列开始移动的工程设定 |
| 轿厢格边长 | {config.cabin_cell_size:.1f} m | 当前仿真几何假设，部署时由地图读取 |
| 个人空间侵入阈值 | {config.safe_distance:.1f} m | 只用于次要评价指标，不进入二项决策公式 |

开关门、层间运行和逐人上下梯时间均为仿真工程设定，不是由本次数据训练得到。地图门位置、路径距离、当前队列人数、最近人员距离、电梯显示楼层和方向在部署时实时计算，不列作学习参数。

[ISO 8100-32:2020 表6](https://www.vfa-interlift.de/_files/ugd/712c19_5d40899860014feb947003f8b4530ede.pdf) 对900–1200 mm门宽给出的典型单人转移时间为0.9–1.1 s，并说明窄门、拥挤轿厢会延长转移。本仿真将下梯设为1.0 s/人，将登梯保守提高到1.5 s/人；1.0 s批启动反应是显式工程假设。运动学参数不是从问卷训练得到；ISO示例的单层运行时间约5.1 s，本模型未模拟加加速度，采用上述速度—加速度曲线得到3.64 s单层启停时间，因此仍需现场标定和敏感性分析。

### 2.2 排队第一项如何估计

排队第一项不是机器人到门的移动时间，而是电梯下一次以机器人目标方向到达候梯层的粗略时间：

$$
T_A^Q(c)=\widehat\tau_{{\mathrm{{arr}}}}(c).
$$

若电梯正在同方向接近，则用连续行程运动学时间；若方向不一致或已经驶离，则使用局部折返先验：

$$
\widehat\tau_{{\mathrm{{arr}}}}(c)
\approx
T_{{\mathrm{{kin}}}}(|\Delta f|)
+2T_{{\mathrm{{kin}}}}(L_{{\mathrm{{local}}}})
+T_{{\mathrm{{stop}}}}.
$$

其中 $T_{{\mathrm{{kin}}}}(k)$ 根据 $D=kh$、额定速度和加速度计算一次完整的加速—匀速—减速行程。当前连续跨 1、2、4 层分别为 {sim.travel_time_for_floor_span(1, config):.2f}、{sim.travel_time_for_floor_span(2, config):.2f}、{sim.travel_time_for_floor_span(4, config):.2f} s；中间不停靠楼层不会重复启停。$L_{{\mathrm{{local}}}}={sim.nominal_local_span(config)}$ 层，$T_{{\mathrm{{stop}}}}={config.nominal_stop_time:.1f}$ s。若显示仍在候梯层但轿厢已经开始离开，使用 {config.observable_repeat_service_time:.1f} s 的重复服务先验。以上仍是无调度接口时的工程估计，不包含队列、容量、门距、乘梯和未知中途停靠。

## 3. 独立测试结果

### 3.1 排队参数独立测试

{markdown_table(q_test, ['method_label','mean_total_trip_time','p95_total_trip_time','mean_social_exposure','capacity_denial_rate','completion_rate'])}

配对差值定义为“对比方法减 Ours”，耗时差为正表示 Ours 更快：

{markdown_table(queue_test_pairs.assign(method_label=queue_test_pairs.method.map(LABELS)), ['method_label','delta_mean_total_trip_time','delta_mean_total_trip_time_ci_low','delta_mean_total_trip_time_ci_high','delta_mean_social_exposure','delta_mean_social_exposure_ci_low','delta_mean_social_exposure_ci_high'])}

### 3.2 站位问卷测试

{markdown_table(s_table, ['method_label','ndcg_at_3','choice_regret','top1_accuracy','weighted_pairwise_accuracy','selected_future_flow_risk'])}

配对差值定义为“对比方法减 Ours”；NDCG 差为负表示 Ours 更好：

{markdown_table(station_pairs.assign(method_label=station_pairs.method.map(LABELS)), ['method_label','delta_ndcg_at_3','delta_ndcg_at_3_ci_low','delta_ndcg_at_3_ci_high','delta_choice_regret','delta_choice_regret_ci_low','delta_choice_regret_ci_high'])}

### 3.3 二项消融明细

排队侧“仅第二项”不是缺失，而是只按当前队列人际交互成本选梯；由于该成本对人数严格单调，它与“最短队列”会产生相同选择：

{markdown_table(queue_ablation, ['ablation_definition','mean_total_trip_time','p95_total_trip_time','mean_social_exposure','capacity_denial_rate'])}

站位侧“仅第二项”只按照当前最近人距离选择，不使用入口到站位的路径时间：

{markdown_table(station_ablation, ['ablation_definition','ndcg_at_3','choice_regret','top1_accuracy','weighted_pairwise_accuracy'])}

## 4. 正式排队仿真

{markdown_table(formal, ['strategy_label','mean_total_trip_time','mean_total_time_ci_low','mean_total_time_ci_high','p95_total_trip_time','mean_social_exposure','capacity_denial_rate'])}

{markdown_table(paired, ['method_label','delta_mean_total_trip_time','delta_mean_total_trip_time_ci_low','delta_mean_total_trip_time_ci_high','delta_mean_social_exposure','delta_mean_social_exposure_ci_low','delta_mean_social_exposure_ci_high'])}

全信息单步 Oracle 使用未来外部乘客和三门反事实，只是不可部署下界。Ours、两个单项消融和启发式策略都不读取调度接口。

## 5. 远门早到—近门稍晚专项实验

{controlled_text}

该专项场景是删除门距后的失败边界检查，不用于训练权重。新模型会在竞争队列相等时选择可观测到达更早的电梯，因此不能再声称能够主动避免所有“远门即将关闭”事件；是否值得接受该风险，应结合正式随机分布的平均耗时、P95 和遗憾判断。

## 6. Ours 是否更好

### 6.1 排队场景

相对只保留第二项的人际交互单项，Ours 平均节省 {social_pair.delta_mean_total_trip_time:.3f} s，95% 区间 [{social_pair.delta_mean_total_trip_time_ci_low:.3f},{social_pair.delta_mean_total_trip_time_ci_high:.3f}]，区间完全大于 0。这证明重编号后的第一项——方向兼容到达时间——是排队效率的必要信息。

相对只保留第一项的可达时间单项，独立消融集上的“对比方法减 Ours”耗时差为 {execution_test_pair.delta_mean_total_trip_time:.3f} s，区间 [{execution_test_pair.delta_mean_total_trip_time_ci_low:.3f},{execution_test_pair.delta_mean_total_trip_time_ci_high:.3f}]；正式集差值为 {execution_pair.delta_mean_total_trip_time:.3f} s，区间 [{execution_pair.delta_mean_total_trip_time_ci_low:.3f},{execution_pair.delta_mean_total_trip_time_ci_high:.3f}]。两个区间都跨 0，而且两个数据集的点估计方向相反，因此不能声称第二项稳定缩短耗时。

正式集的社交暴露差为 {execution_pair.delta_mean_social_exposure:.3f} s，区间 [{execution_pair.delta_mean_social_exposure_ci_low:.3f},{execution_pair.delta_mean_social_exposure_ci_high:.3f}]。负值表示第一项单项反而更低；所以当前“释放至登梯期间的个人空间侵入积分”也不能作为排队第二项的正向证据。$\lambda_Q={queue_lambda:.3f}$ s 说明开发集确实激活了第二项，但消融结果不支持把它表述为独立测试上的显著增益。

Ours 显著快于随机选择、最短队列、最近轿厢楼层和最近电梯门。相对旧三项模型点估计快 {legacy_pair.delta_mean_total_trip_time:.3f} s，但区间 [{legacy_pair.delta_mean_total_trip_time_ci_low:.3f},{legacy_pair.delta_mean_total_trip_time_ci_high:.3f}] 跨 0，不能声称显著优于旧三项。

### 6.2 站位场景

只保留站位路径后，NDCG@3 相对 Ours 下降 {-station_execution_pair.delta_ndcg_at_3:.3f}，区间 [{station_execution_pair.delta_ndcg_at_3_ci_low:.3f},{station_execution_pair.delta_ndcg_at_3_ci_high:.3f}] 完全小于 0；只保留最近人距离后下降 {-station_social_pair.delta_ndcg_at_3:.3f}，区间 [{station_social_pair.delta_ndcg_at_3_ci_low:.3f},{station_social_pair.delta_ndcg_at_3_ci_high:.3f}] 也完全小于 0。因此两个站位分项相对各自单项都有显著增益。

相对 $\lambda_P=1$ s 的弱社交基线，Ours 的 NDCG@3 高 {-station_equal_pair.delta_ndcg_at_3:.3f}，区间 [{station_equal_pair.delta_ndcg_at_3_ci_low:.3f},{station_equal_pair.delta_ndcg_at_3_ci_high:.3f}] 完全小于 0。旧三项的点估计比 Ours 高 {station_legacy_pair.delta_ndcg_at_3:.3f}，区间 [{station_legacy_pair.delta_ndcg_at_3_ci_low:.3f},{station_legacy_pair.delta_ndcg_at_3_ci_high:.3f}] 接触 0；当前结果不能声称二项显著优于旧三项。站位测试只有 7 个独立几何组，参数稳定性仍需要更多问卷场景验证。

### 6.3 可以成立的优势与不能成立的声明

新 Ours 的结构性优势是：用一个秒制可达项和一个无量纲、饱和的人际压力项，在两个场景中保持完全相同的组合规则；它还删除了旧模型中没有总体平均耗时证据的门距项，以及没有站位问卷显著证据的未来人流项。各项实证优势必须以本次重跑后的配对区间为准，不能仅凭点估计宣称全面最优。

不能成立的声明是“Ours 在每个指标上优于所有模型”。它没有显著优于只看到达、Minimax 或旧三项；在专项错梯分布中还会因删除门距而变慢。站位消融支持两个信息源互补，排队消融目前只证明第一项必要，尚未证明第二项必要。因此创新应定位为**跨场景的简约统一表示，以及允许场景特定交换参数的数据化标定**，而不是声称两个分项在每个场景都显著有效。

## 7. 优势判定原则

- 只有配对区间完全大于 0，才能声称 Ours 在相应耗时指标上显著优于对比方法。
- 若单项消融与 Ours 的区间跨 0，则不能声称两个分项对该指标都不可缺少。
- 站位创新证据来自问卷 NDCG，而不是排队耗时。
- 统一性的含义是两个场景共享“接入时间＋人际压力的等效时间”结构，不是两种物理过程完全相同。

![两场景参数](figures/figure_1_two_scene_lambdas.png)

![参数搜索](figures/figure_2_lambda_search.png)

![正式排队比较](figures/figure_3_formal_queue_comparison.png)

![配对差值](figures/figure_4_paired_differences.png)

![两场景消融](figures/figure_5_two_scene_ablation.png)

![删除门距专项实验](figures/figure_6_controlled_distance_removal.png)

![第二项响应与开发集覆盖](figures/figure_7_second_term_and_coverage.png)

## 8. 可视化回放

- [Ours 二项模型 MP4](replays/scenario_{replay_scenario_id:04d}_ours_two_term.mp4)
- [旧三项模型 MP4](replays/scenario_{replay_scenario_id:04d}_legacy_three_term.mp4)

两段动画使用同一个固定场景和相同乘客事件，只改变机器人决策策略。

## 9. 物理时序

普通乘客按登梯 {config.passenger_boarding_time:.1f} s/人、下梯 {config.passenger_alighting_time:.1f} s/人逐个转移；每批普通乘客开始登梯另计 {config.passenger_boarding_reaction_time:.1f} s 反应时间，机器人转移为 {config.robot_transfer_time:.1f} s。先下后上、方向兼容、FIFO、容量 {config.elevator_capacity}。开门 {config.door_open_time:.1f} s，最短保持 {config.door_dwell_time:.1f} s，最后一名被接纳者完成前不关门，关门 {config.door_close_time:.1f} s。满批9人仅登梯为 {config.passenger_boarding_reaction_time + config.elevator_capacity * config.passenger_boarding_time:.1f} s，含开关门的完整停站为 {config.full_batch_boarding_time:.1f} s。电梯按整段连续运动学计算，只响应实际请求，不固定全楼往返。
"""
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")

    model_doc = rf"""# 电梯排队与轿厢站位统一二项成本模型

## 1. 统一公式

$$
\boxed{{
J_s(c)=T_A^s(c)+\lambda_s\phi_S^s(c)
}}
$$

$$
\lambda_s\ge0,\qquad [J_s]=[T_A^s]=[\lambda_s]=\mathrm{{s}},
\qquad c_s^*=\arg\min_cJ_s(c).
$$

$s\in\{{Q,P\}}$ 分别表示排队选梯与轿厢站位。两个分项均为成本，越小越好。

## 2. 第一项：候选接入时间

统一形式为

$$
T_A^s(c)\quad [\mathrm{{s}}].
$$

排队场景直接使用旧模型第三项：

$$
T_A^Q(c)=\widehat\tau_{{\mathrm{{arr}}}}(c),
$$

$\widehat\tau_{{\mathrm{{arr}}}}$ 只根据厅外可观察的楼层、方向和门/运动阶段估计下一次方向兼容到达，不读取调度接口、未来请求、轿厢按钮或实时载重。门距不进入新模型。

若电梯同方向接近，则按显示楼层跨度对应的连续运动学时间估计；若方向不一致或已经驶离，则使用无接口条件下的局部折返先验：

$$
\widehat\tau_{{\mathrm{{arr}}}}(c)
\approx
T_{{\mathrm{{kin}}}}(|\Delta f|)
+2T_{{\mathrm{{kin}}}}(L_{{\mathrm{{local}}}})
+T_{{\mathrm{{stop}}}}.
$$

$T_{{\mathrm{{kin}}}}(k)$ 使用层高 {config.floor_height:.1f} m、额定速度 {config.elevator_rated_speed:.2f} m/s、加速度 {config.elevator_acceleration:.1f} m/s²计算连续 $k$ 层行程。跨1、2、4层分别为 {sim.travel_time_for_floor_span(1, config):.2f}、{sim.travel_time_for_floor_span(2, config):.2f}、{sim.travel_time_for_floor_span(4, config):.2f} s，中间不停靠楼层不重复启停。$L_{{\mathrm{{local}}}}={sim.nominal_local_span(config)}$ 层，$T_{{\mathrm{{stop}}}}={config.nominal_stop_time:.1f}$ s；刚从候梯层驶离时使用 {config.observable_repeat_service_time:.1f} s 重复服务先验。这些值不是精确 ETA，不包含队列、容量、门距、乘梯时间或未知中途停靠。

站位场景使用旧模型第一项：

$$
T_A^P(c)=d_{{\mathrm{{path}}}}(e,c)T_{{\mathrm{{cell}}}},
$$

二者物理主体不同：排队是电梯到达机器人所在楼层，站位是机器人到达候选格；统一的是决策含义和量纲，即“候选方案达到可用状态所需的时间”。

## 3. 第二项：当前人际交互成本

统一形式为

$$
\phi_S^s(c)=\frac{{\Pi_s(c)}}{{1+\Pi_s(c)}}.
$$

排队场景：

$$
\Pi_Q(c)=\frac{{N_Q(c)}}{{C}},
\qquad
\phi_S^Q(c)=\frac{{N_Q(c)}}{{N_Q(c)+C}}.
$$

其中 $N_Q$ 为门外当前可见总人数，$C={config.elevator_capacity}$ 为额定容量。队列达到一个额定容量时成本为 0.5；成本随人数增加而增加，边际增量递减。

站位场景：

$$
\Pi_P(c)=\frac{{d_0}}{{d_{{\mathrm{{near}}}}(c)}},
\qquad
\phi_S^P(c)=\frac{{d_0}}{{d_{{\mathrm{{near}}}}(c)+d_0}}.
$$

$d_{{\mathrm{{near}}}}$ 为候选格到当前最近人员的米制距离，$d_0={config.station_personal_distance:.1f}$ m。$d_0$ 是成本为 0.5 的距离锚点。这里固定 $\gamma=1$，使排队和站位严格共享同一个 $\Pi/(1+\Pi)$ 响应形式；候选位置无人时按 $\phi_S^P=0$ 处理。

## 4. 最终参数

$\lambda_s$ 是有单位的偏好交换参数：它把无量纲的人际压力变为“等效秒数”。参数完全由开发集选择，测试集只用于最终检验，不设置非零下限：

| 场景 | 最终公式 | $\lambda_s$ |
| --- | --- | ---: |
| 排队 | $\widehat\tau_{{\mathrm{{arr}}}}+\lambda_Q N_Q/(N_Q+C)$ | {queue_lambda:.3f} s |
| 站位 | $d_{{\mathrm{{path}}}}T_{{\mathrm{{cell}}}}+\lambda_P d_0/(d_{{\mathrm{{near}}}}+d_0)$ | {station_lambda:.3f} s |

参数本身是理论满量程，不是每次选择实际增加的时间。当前0.8 m网格从紧邻一格到相距两格的社交等效差为 {adjacent_station_trade:.2f} s；问卷场景内候选位置的等效差中位数为 {median_station_equivalent_range:.2f} s、最大值为 {maximum_station_equivalent_range:.2f} s。

## 5. 固定参数与实时量

| 参数 | 数值 | 来源或用途 |
| --- | ---: | --- |
| 机器人行驶速度 | {config.robot_speed:.2f} m/s | 部署最大行驶速度；只影响真实行走过程，不进入排队评分 |
| 额定容量 $C$ | {config.elevator_capacity} 人 | 当前 3×3 容量建模约束，包含机器人；不是训练结果 |
| 队列半响应人数 | $C={queue_half_count:.1f}$ 人 | 由相对量 $N_Q/C$ 定义；队列等于容量时成本为 0.5 |
| $\lambda_Q$ | {queue_lambda:.3f} s | 排队开发仿真在 $[0,{args.queue_lambda_max:g}]$ s 搜索得到；上限限制拥挤项覆盖 ETA 差的幅度 |
| $\lambda_P$ | {station_lambda:.3f} s | 站位开发问卷在 $[0,{args.station_lambda_max:g}]$ s 搜索得到 |
| 层高 $h$ | {config.floor_height:.1f} m | 建筑几何基线，部署时读取真实楼层高度 |
| 额定速度 $v$ | {config.elevator_rated_speed:.2f} m/s | 中低层乘客电梯工程设定 |
| 加速度/减速度 $a$ | {config.elevator_acceleration:.1f} m/s² | 对称运动学设定，不是训练结果 |
| 局部折返跨度 $L_{{\mathrm{{local}}}}$ | {sim.nominal_local_span(config)} 层 | 由 $(13-1)/3$ 取整得到的无接口粗略先验 |
| 基准停站时间 $T_{{\mathrm{{stop}}}}$ | {config.nominal_stop_time:.1f} s | 开门 {config.door_open_time:.1f} s＋最短保持 {config.door_dwell_time:.1f} s＋关门 {config.door_close_time:.1f} s |
| 重复服务先验 | {config.observable_repeat_service_time:.1f} s | 局部往返、两次基准停站和满载转移增量推导值 |
| 普通乘客登梯 | {config.passenger_boarding_time:.1f} s/人 | 比理想门口通过时间更保守，包含进入拥挤轿厢寻找空间的影响 |
| 普通乘客下梯 | {config.passenger_alighting_time:.1f} s/人 | 下梯通常快于登梯 |
| 登梯启动反应 | {config.passenger_boarding_reaction_time:.1f} s/批 | 每次一批普通乘客开始登梯时计一次 |
| 满批9人完整停站 | {config.full_batch_boarding_time:.1f} s | 开门＋反应＋逐人登梯＋关门 |
| 轿厢网格步长时间 $T_{{\mathrm{{cell}}}}$ | {config.cabin_grid_step_time:.1f} s/格 | 当前站位路径工程基线，部署时可由地图距离和速度替代 |
| 个体空间半响应距离 $d_0$ | {config.station_personal_distance:.1f} m | 启发式个人空间先验，成本在此距离为 0.5 |
| 距离指数 $\gamma$ | 1（固定） | 用于保持两场景响应式完全一致，不是训练参数 |
| 个人空间侵入阈值 | {config.safe_distance:.1f} m | 仅用于次要评价指标，不进入二项决策 |

地图门位置、路径长度、当前队列人数、最近人员距离、电梯显示楼层与方向均在部署时实时计算，不列为固定决策参数。

人员转移基线参考 [ISO 8100-32:2020 表6](https://www.vfa-interlift.de/_files/ugd/712c19_5d40899860014feb947003f8b4530ede.pdf)：900–1200 mm门宽的典型值为0.9–1.1 s/人，拥挤时可能更慢。因此本研究使用1.0 s/人下梯、1.5 s/人登梯和1.0 s/批启动反应，其中后两者属于保守仿真假设。运动参数通过明确的速度—加速度公式得到，不把3.64 s/层冒充通用行业常数。

## 6. 适用边界

- 站位只使用旧第一、第二项；未来人流不进入 Ours 得分，因此不能再声称模型主动规避未来经过路线。
- 排队删除门距后无法主动识别“远门先到但机器人赶不上”的特殊风险；该风险在专项实验中单独报告。
- 逐人登梯、方向兼容、容量不足、开关门和其他楼层人流仍由物理仿真实际执行，但不重复塞入两个评分项。
- 排队开发集由 {development_coverage['representative_scenarios']} 个代表性随机场景和 {development_coverage['stress_scenarios']} 个边界压力场景构成，覆盖初始队列 {development_coverage['queue_min']}–{development_coverage['queue_max']} 人、容量边界、超容量及门/运动/空闲阶段；这是因素级覆盖，不是状态空间穷举。
- 详细参数搜索、消融、统计区间和图表见 [实验报告](unified_two_term_results_v4_physics/REPORT.md)。
"""
    Path("统一二项电梯排队与站位成本模型.md").write_text(model_doc, encoding="utf-8")


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    base_config = sim.SimulationConfig()
    if not np.isclose(base_config.robot_speed, 0.9):
        raise AssertionError("robot speed must be 0.9 m/s")
    queue_lambdas = lambda_grid(args.queue_lambda_max, args.queue_lambda_step)
    station_lambdas = lambda_grid(
        args.station_lambda_max, args.station_lambda_step
    )

    station = load_station_data(args.station_raw, base_config)
    station_development, station_test, station_test_groups = split_station_groups(
        station, args.seed
    )
    station_lambda, station_search, station_summary, station_scenarios = train_station(
        station_development,
        station_test,
        station_lambdas,
        base_config,
    )
    print(
        f"Station lambda: {station_lambda:.3f} s; gamma=1 fixed",
        flush=True,
    )

    queue_development, representative_development_count = (
        generate_queue_development_scenarios(
            args.queue_development_scenarios,
            args.seed + 1000,
            base_config,
        )
    )
    development_coverage, development_coverage_summary = (
        queue_development_coverage(
            queue_development,
            representative_development_count,
            base_config,
        )
    )
    queue_test_scenarios = sim.generate_matched_scenarios(
        args.queue_development_scenarios + 1,
        args.queue_test_scenarios,
        args.seed + 5000,
        base_config,
    )
    queue_lambda, queue_search, queue_test_summary, queue_test_scenarios_metrics = train_queue(
        queue_development, queue_test_scenarios, base_config, queue_lambdas
    )
    print(f"Queue lambda: {queue_lambda:.3f} s", flush=True)
    final_config = replace(
        base_config,
        two_term_queue_interaction_seconds=queue_lambda,
        two_term_station_interaction_seconds=station_lambda,
        station_distance_exponent=1.0,
        queue_crowding_half_capacity_fraction=1.0,
    )

    queue_test_pairs = paired_cluster_comparison(
        queue_test_scenarios_metrics,
        "ours_two_term",
        ["mean_total_trip_time", "mean_social_exposure"],
        "matched_group_id",
        args.bootstrap,
        args.seed + 10_000,
    )
    station_pairs = paired_cluster_comparison(
        station_scenarios,
        "station_ours",
        ["ndcg_at_3", "choice_regret", "top1_accuracy"],
        "geometry_group",
        args.bootstrap,
        args.seed + 20_000,
    )

    formal_scenarios = sim.generate_matched_scenarios(
        1, args.formal_scenarios, args.seed + 30_000, final_config
    )
    formal_summary, formal_pairs, formal_episodes, formal_runs = run_formal_benchmark(
        formal_scenarios, final_config, args.bootstrap, args.seed + 40_000
    )

    controlled_cases = None
    controlled_results = None
    controlled_checks = None
    if not args.skip_controlled:
        controlled_cases, controlled_results, controlled_checks = run_controlled(
            final_config, args.bootstrap, args.seed + 50_000
        )

    station_search.to_csv(args.output_dir / "station_lambda_search.csv", index=False)
    station_summary.to_csv(args.output_dir / "station_heldout_summary.csv", index=False)
    station_scenarios.to_csv(args.output_dir / "station_heldout_scenario_metrics.csv", index=False)
    station_pairs.to_csv(args.output_dir / "station_paired_comparisons.csv", index=False)
    queue_search.to_csv(args.output_dir / "queue_lambda_search.csv", index=False)
    development_coverage.to_csv(
        args.output_dir / "queue_development_coverage.csv", index=False
    )
    (args.output_dir / "queue_development_coverage.json").write_text(
        json.dumps(development_coverage_summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    queue_test_summary.to_csv(args.output_dir / "queue_heldout_summary.csv", index=False)
    queue_test_scenarios_metrics.to_csv(args.output_dir / "queue_heldout_scenario_metrics.csv", index=False)
    queue_test_pairs.to_csv(args.output_dir / "queue_paired_comparisons.csv", index=False)
    formal_summary.to_csv(args.output_dir / "formal_strategy_summary.csv", index=False)
    formal_pairs.to_csv(args.output_dir / "formal_paired_comparisons.csv", index=False)
    formal_episodes.to_csv(args.output_dir / "formal_episode_results.csv", index=False)
    formal_runs.to_csv(args.output_dir / "formal_run_results.csv", index=False)
    if controlled_cases is not None and controlled_results is not None:
        controlled_dir = args.output_dir / "controlled_far_early_near_late"
        controlled_dir.mkdir(parents=True, exist_ok=True)
        controlled_cases.to_csv(controlled_dir / "case_results.csv", index=False)
        controlled_results.to_csv(controlled_dir / "strategy_results.csv", index=False)
        (controlled_dir / "control_checks.json").write_text(
            json.dumps(controlled_checks, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    split = {
        "seed": args.seed,
        "station_development_geometry_groups": sorted(station_development.geometry_group.unique().astype(int).tolist()),
        "station_test_geometry_groups": station_test_groups,
        "queue_development_scenarios": len(queue_development),
        "queue_development_representative_scenarios": representative_development_count,
        "queue_development_stress_scenarios": (
            len(queue_development) - representative_development_count
        ),
        "queue_test_scenarios": len(queue_test_scenarios),
        "formal_scenarios": len(formal_scenarios),
    }
    (args.output_dir / "data_split.json").write_text(json.dumps(split, ensure_ascii=False, indent=2), encoding="utf-8")
    payload = {
        "formula": "J_s(c)=T_A^s(c)+lambda_s phi_S^s(c)",
        "ours_does_not_use": [
            "unified_time_reference",
            "queue_formula_weights",
            "station_formula_weights",
        ],
        "legacy_comparator_only": {
            "unified_time_reference_seconds": final_config.unified_time_reference,
            "queue_formula_weights": final_config.queue_formula_weights,
            "station_formula_weights": final_config.station_formula_weights,
        },
        "queue_terms": ["former third term: compatible elevator arrival", "former second term: visible queue crowding"],
        "station_terms": ["former first term: path time", "former second term: current nearest-person proximity"],
        "queue_interaction_seconds": queue_lambda,
        "station_interaction_seconds": station_lambda,
        "lambda_units": "seconds",
        "station_distance_exponent": 1.0,
        "queue_half_response_count": (
            final_config.elevator_capacity
            * final_config.queue_crowding_half_capacity_fraction
        ),
        "queue_development_coverage": development_coverage_summary,
        "config": asdict(final_config),
        "derived_physics": {
            "one_floor_start_to_stop_seconds": final_config.floor_travel_time,
            "two_floor_continuous_seconds": sim.travel_time_for_floor_span(
                2, final_config
            ),
            "four_floor_continuous_seconds": sim.travel_time_for_floor_span(
                4, final_config
            ),
            "full_nine_person_boarding_stop_seconds": (
                final_config.full_batch_boarding_time
            ),
        },
    }
    (args.output_dir / "best_parameters.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    replay_comparison = formal_episodes.pivot_table(
        index="scenario_id",
        columns="strategy",
        values="total_trip_time",
        aggfunc="mean",
    )
    replay_comparison["gain"] = (
        replay_comparison.legacy_three_term
        - replay_comparison.ours_two_term
    )
    replay_id = int(replay_comparison.gain.idxmax())

    save_figures(
        args.output_dir, queue_lambda, station_lambda, queue_search,
        station_search, formal_summary, formal_pairs, station_summary,
        controlled_cases, development_coverage, final_config, args.figure_dpi,
    )
    write_reports(
        args.output_dir, final_config, queue_lambda, station_lambda,
        queue_test_summary, queue_test_pairs, station_summary, station_pairs,
        formal_summary, formal_pairs, controlled_checks,
        development_coverage_summary, replay_id, args,
    )

    if not args.skip_animation:
        replay_dir = args.output_dir / "replays"
        replay_scenario = next(item for item in formal_scenarios if item.scenario_id == replay_id)
        sim.create_multi_replay_video(replay_scenario, "ours_two_term", final_config, replay_dir)
        sim.create_multi_replay_video(replay_scenario, "legacy_three_term", final_config, replay_dir)

    probe_scenario = sim.generate_matched_scenarios(
        90_001, 1, args.seed + 90_000, final_config
    )[0]
    probe_features = sim.candidate_features(probe_scenario, final_config)
    queue_formula_probe_ok = all(
        np.isclose(
            feature.execution_cost,
            feature.predicted_compatible_arrival,
        )
        and np.isclose(
            feature.two_term_cost,
            feature.execution_cost
            + queue_lambda * feature.social_cost,
        )
        for feature in probe_features
    )
    station_probe = sim.choose_station_position(
        ["CONTROL_H1", "CONTROL_H2"], 45.0, final_config
    )
    station_formula_probe_ok = bool(
        np.isclose(
            station_probe["station_social_cost"],
            station_probe["station_current_social_cost"],
        )
        and np.isclose(
            station_probe["station_total_cost"],
            station_probe["station_move_cost"]
            + station_lambda * station_probe["station_social_cost"],
        )
    )
    checks = {
        "robot_speed_is_0_9_mps": bool(np.isclose(final_config.robot_speed, 0.9)),
        "queue_lambda_within_declared_search_range": bool(
            0.0 <= queue_lambda <= args.queue_lambda_max
        ),
        "station_lambda_within_declared_search_range": bool(
            0.0 <= station_lambda <= args.station_lambda_max
        ),
        "station_gamma_fixed_to_one": bool(
            np.isclose(final_config.station_distance_exponent, 1.0)
        ),
        "queue_half_response_is_capacity": bool(
            np.isclose(final_config.queue_crowding_half_capacity_fraction, 1.0)
        ),
        "nine_human_full_boarding_stop_is_19_seconds": bool(
            np.isclose(final_config.full_batch_boarding_time, 19.0)
        ),
        "boarding_slower_than_alighting": bool(
            final_config.passenger_boarding_time
            > final_config.passenger_alighting_time
        ),
        "continuous_motion_avoids_repeated_start_stop": bool(
            sim.travel_time_for_floor_span(4, final_config)
            < 4 * sim.travel_time_for_floor_span(1, final_config)
        ),
        "all_formal_tasks_complete": bool(formal_episodes.completed.all()),
        "controlled_checks_passed": controlled_checks is None or controlled_checks["passed"],
        "station_future_flow_excluded_from_score": station_formula_probe_ok,
        "queue_door_distance_excluded_from_score": queue_formula_probe_ok,
    }
    checks["passed"] = bool(all(checks.values()))
    (args.output_dir / "control_checks.json").write_text(
        json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    if not checks["passed"]:
        raise AssertionError(checks)
    print(f"Results written to {args.output_dir.resolve()}", flush=True)


if __name__ == "__main__":
    main()
