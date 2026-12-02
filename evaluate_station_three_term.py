#!/usr/bin/env python3
"""Independent evaluation of a three-term elevator standing-position formula.

This file intentionally does not import or call any project script.  It only
uses the questionnaire CSV and common Python packages.

The station-scene cost of candidate position c is

    C(c) = w_move C_move(c) + w_social C_social(c) + w_flow C_flow(c),
    w_i, w_social, w_flow >= 0,  w_move + w_social + w_flow = 1.

All three component costs are dimensionless and lie in [0, 1].  Lower is
better.  ``Equal weights`` is not parameter-free: it is the special choice
(1/3, 1/3, 1/3).  The script compares that choice with weights selected only
from training folds.

The future-flow term assumes that at least one later passenger may enter.  Its
spatial part is the average fraction of shortest door-to-empty-position paths
that pass through c (source-specific betweenness).  Current occupied cells are
treated as obstacles and future destinations are assumed uniformly likely.
"""

from __future__ import annotations

import argparse
import ast
import heapq
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from scipy.optimize import minimize
from scipy.special import logsumexp
from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    RandomForestClassifier,
)
from sklearn.model_selection import GroupKFold
from sklearn.svm import LinearSVC


RANDOM_SEED = 42
EPS = 1e-12
TERM_COLUMNS = ["accessibility_utility", "social_utility", "flow_utility"]
REQUIRED_COLUMNS = {
    "scenario_id",
    "option_pos",
    "floor_difference",
    "min_dist_to_occupied",
    "path_length_from_door",
    "rows",
    "cols",
    "occupied_pos",
    "popularity_score",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate a dimensionless three-term station formula."
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=Path("training_dataset_merge_new_1102.csv"),
        help="Questionnaire candidate-level CSV.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("station_three_term_results"),
        help="Directory for CSV/JSON-style text outputs and the Markdown report.",
    )
    parser.add_argument(
        "--weight-step",
        type=float,
        default=0.05,
        help="Simplex grid step for the three formula weights.",
    )
    parser.add_argument(
        "--grid-size",
        default="all",
        help="Optional rows-x-cols filter, for example 3x3; default evaluates all grids.",
    )
    parser.add_argument("--folds", type=int, default=5)
    parser.add_argument("--bootstrap", type=int, default=2000)
    parser.add_argument(
        "--figure-dpi",
        type=int,
        default=300,
        help="Resolution of publication PNG figures; vector PDFs are also saved.",
    )
    return parser.parse_args()


def parse_occupied(value: object) -> tuple[int, ...]:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return ()
    if isinstance(value, (list, tuple, np.ndarray)):
        return tuple(sorted(int(v) for v in value))
    try:
        parsed = ast.literal_eval(str(value))
    except (ValueError, SyntaxError):
        return ()
    if isinstance(parsed, (list, tuple, np.ndarray)):
        return tuple(sorted(int(v) for v in parsed))
    return ()


def position_to_cell(position: int, cols: int) -> tuple[int, int]:
    zero_based = int(position) - 1
    return zero_based // int(cols), zero_based % int(cols)


def cell_to_position(row: int, col: int, cols: int) -> int:
    return row * cols + col + 1


def grid_neighbors(
    position: int, rows: int, cols: int, blocked: set[int]
) -> Iterable[int]:
    row, col = position_to_cell(position, cols)
    for delta_row, delta_col in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        next_row, next_col = row + delta_row, col + delta_col
        if 0 <= next_row < rows and 0 <= next_col < cols:
            next_pos = cell_to_position(next_row, next_col, cols)
            if next_pos not in blocked:
                yield next_pos


def shortest_paths_from_initial(
    rows: int,
    cols: int,
    blocked: set[int],
    initial_distances: dict[int, float],
) -> tuple[dict[int, float], dict[int, float]]:
    """Dijkstra distances and counts of equal-length shortest paths."""
    nodes = [p for p in range(1, rows * cols + 1) if p not in blocked]
    distances = {p: float("inf") for p in nodes}
    path_counts = {p: 0.0 for p in nodes}
    queue: list[tuple[float, int]] = []

    for position, distance in initial_distances.items():
        if position in blocked or position not in distances:
            continue
        if distance < distances[position] - EPS:
            distances[position] = float(distance)
            path_counts[position] = 1.0
            heapq.heappush(queue, (float(distance), position))
        elif abs(distance - distances[position]) <= EPS:
            path_counts[position] += 1.0

    while queue:
        distance, position = heapq.heappop(queue)
        if distance > distances[position] + EPS:
            continue
        for neighbor in grid_neighbors(position, rows, cols, blocked):
            candidate_distance = distance + 1.0
            if candidate_distance < distances[neighbor] - EPS:
                distances[neighbor] = candidate_distance
                path_counts[neighbor] = path_counts[position]
                heapq.heappush(queue, (candidate_distance, neighbor))
            elif abs(candidate_distance - distances[neighbor]) <= EPS:
                path_counts[neighbor] += path_counts[position]
    return distances, path_counts


def door_shortest_paths(
    rows: int, cols: int, blocked: set[int]
) -> tuple[dict[int, float], dict[int, float]]:
    """Use the free front-row cell(s) nearest to a centered virtual door."""
    door_col = (cols - 1) / 2.0
    front_distances = {}
    for col in range(cols):
        position = cell_to_position(0, col, cols)
        if position not in blocked:
            front_distances[position] = float(np.hypot(col - door_col, 0.5))
    if not front_distances:
        initial = {}
    else:
        closest_distance = min(front_distances.values())
        initial = {
            position: distance
            for position, distance in front_distances.items()
            if abs(distance - closest_distance) <= EPS
        }
    return shortest_paths_from_initial(rows, cols, blocked, initial)


def flow_pass_probability(
    candidate: int,
    rows: int,
    cols: int,
    occupied: tuple[int, ...],
) -> float:
    """Probability that a shortest future boarding path passes candidate.

    A future destination is sampled uniformly from currently free cells other
    than ``candidate``.  For a destination with several shortest paths, each
    shortest path is treated as equally likely.  Therefore the result is in
    [0, 1] and needs no distance unit.
    """
    blocked = set(occupied)
    if candidate in blocked:
        return 1.0

    free_positions = [
        p for p in range(1, rows * cols + 1) if p not in blocked and p != candidate
    ]
    if not free_positions:
        return 0.0

    door_dist, door_count = door_shortest_paths(rows, cols, blocked)
    from_candidate_dist, from_candidate_count = shortest_paths_from_initial(
        rows, cols, blocked, {candidate: 0.0}
    )
    candidate_door_distance = door_dist.get(candidate, float("inf"))
    candidate_door_count = door_count.get(candidate, 0.0)

    path_fractions = []
    for destination in free_positions:
        total_distance = door_dist.get(destination, float("inf"))
        total_count = door_count.get(destination, 0.0)
        via_tail = from_candidate_dist.get(destination, float("inf"))
        if total_count <= 0 or not np.isfinite(total_distance):
            path_fractions.append(0.0)
            continue
        if abs(candidate_door_distance + via_tail - total_distance) <= EPS:
            via_count = candidate_door_count * from_candidate_count[destination]
            path_fractions.append(min(1.0, via_count / total_count))
        else:
            path_fractions.append(0.0)
    return float(np.mean(path_fractions))


def normalized_within_scenario(
    frame: pd.DataFrame, column: str, higher_is_better: bool
) -> pd.Series:
    result = pd.Series(index=frame.index, dtype=float)
    for _, group in frame.groupby("scenario_id", sort=False):
        values = group[column].astype(float)
        span = values.max() - values.min()
        if span <= EPS:
            normalized = pd.Series(1.0, index=group.index)
        else:
            normalized = (values - values.min()) / span
            if not higher_is_better:
                normalized = 1.0 - normalized
        result.loc[group.index] = normalized
    return result


def geometry_signature(group: pd.DataFrame) -> str:
    first = group.iloc[0]
    occupied = parse_occupied(first["occupied_pos"])
    options = tuple(sorted(group["option_pos"].astype(int).tolist()))
    return repr((int(first["rows"]), int(first["cols"]), occupied, options))


def load_and_engineer(
    path: Path, grid_size: str = "all"
) -> tuple[pd.DataFrame, dict[str, object]]:
    frame = pd.read_csv(path)
    missing = sorted(REQUIRED_COLUMNS - set(frame.columns))
    if missing:
        raise ValueError(f"Dataset is missing required columns: {missing}")
    if frame[list(REQUIRED_COLUMNS)].isna().any().any():
        raise ValueError("Required dataset fields contain missing values.")

    frame = frame.copy()
    frame["rows"] = frame["rows"].astype(int)
    frame["cols"] = frame["cols"].astype(int)
    if grid_size.lower() != "all":
        try:
            requested_rows, requested_cols = (
                int(value) for value in grid_size.lower().split("x", maxsplit=1)
            )
        except (TypeError, ValueError):
            raise ValueError("grid-size must be 'all' or rows-x-cols, e.g. 3x3.")
        frame = frame[
            (frame["rows"] == requested_rows) & (frame["cols"] == requested_cols)
        ].copy()
    if frame.empty:
        raise ValueError(f"No rows remain after applying grid-size={grid_size!r}.")
    frame["option_pos"] = frame["option_pos"].astype(int)
    frame["occupied_tuple"] = frame["occupied_pos"].map(parse_occupied)

    scenario_signatures = {
        scenario: geometry_signature(group)
        for scenario, group in frame.groupby("scenario_id", sort=False)
    }
    signature_codes = {
        signature: code
        for code, signature in enumerate(sorted(set(scenario_signatures.values())))
    }
    frame["geometry_group"] = frame["scenario_id"].map(
        lambda scenario: signature_codes[scenario_signatures[scenario]]
    )

    scenario_totals = frame.groupby("scenario_id")["popularity_score"].transform("sum")
    if (scenario_totals <= 0).any():
        raise ValueError("At least one scenario has no positive questionnaire votes.")
    frame["survey_share"] = frame["popularity_score"] / scenario_totals

    frame["flow_pass_probability"] = frame.apply(
        lambda row: flow_pass_probability(
            int(row["option_pos"]),
            int(row["rows"]),
            int(row["cols"]),
            row["occupied_tuple"],
        ),
        axis=1,
    )
    floor_reference = float(frame["floor_difference"].abs().max())
    if floor_reference <= EPS:
        floor_reference = 1.0
    frame["ride_exposure"] = np.clip(
        frame["floor_difference"].abs() / floor_reference, 0.0, 1.0
    )

    # Utilities are all dimensionless and higher-is-better.
    frame["accessibility_utility"] = normalized_within_scenario(
        frame, "path_length_from_door", higher_is_better=False
    )
    frame["social_utility"] = normalized_within_scenario(
        frame, "min_dist_to_occupied", higher_is_better=True
    )
    frame["flow_cost"] = frame["ride_exposure"] * frame["flow_pass_probability"]
    frame["flow_utility"] = 1.0 - frame["flow_cost"]

    audit = {
        "rows": int(len(frame)),
        "scenarios": int(frame["scenario_id"].nunique()),
        "geometry_groups": int(frame["geometry_group"].nunique()),
        "floor_reference": floor_reference,
        "min_scenario_vote_sum": float(scenario_totals.min()),
        "max_scenario_vote_sum": float(scenario_totals.max()),
        "grid_scenario_counts": {
            f"{int(rows)}x{int(cols)}": int(group["scenario_id"].nunique())
            for (rows, cols), group in frame.groupby(["rows", "cols"])
        },
    }
    return frame, audit


def score_from_weights(frame: pd.DataFrame, weights: tuple[float, float, float]) -> pd.Series:
    matrix = frame[TERM_COLUMNS].to_numpy(dtype=float)
    return pd.Series(matrix @ np.asarray(weights, dtype=float), index=frame.index)


def expected_dcg_with_score_ties(
    relevance: np.ndarray, scores: np.ndarray, cutoff: int
) -> float:
    """Expected DCG when candidates with equal predicted scores are unordered."""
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


def ranking_metrics_for_scenario(
    relevance: np.ndarray, scores: np.ndarray
) -> dict[str, float]:
    """Metrics for one choice set, with fair treatment of prediction ties."""
    relevance = np.asarray(relevance, dtype=float)
    scores = np.asarray(scores, dtype=float)
    n_candidates = len(relevance)
    cutoff = min(3, n_candidates)

    predicted_best = np.isclose(scores, scores.max(), atol=1e-10, rtol=1e-10)
    true_best = np.isclose(
        relevance, relevance.max(), atol=1e-12, rtol=1e-10
    )
    top1 = float(np.sum(predicted_best & true_best) / np.sum(predicted_best))
    selected_popularity = float(relevance[predicted_best].mean())
    popularity_regret = float(relevance.max() - selected_popularity)

    ideal = np.sort(relevance)[::-1][:cutoff]
    discounts = 1.0 / np.log2(np.arange(2, cutoff + 2))
    ideal_dcg = float(np.sum(ideal * discounts))
    dcg = expected_dcg_with_score_ties(relevance, scores, cutoff)
    ndcg_at_3 = dcg / ideal_dcg if ideal_dcg > EPS else 0.0

    concordant_weight = 0.0
    total_weight = 0.0
    for left in range(n_candidates):
        for right in range(left + 1, n_candidates):
            true_difference = relevance[left] - relevance[right]
            if abs(true_difference) <= EPS:
                continue
            weight = abs(true_difference)
            predicted_difference = scores[left] - scores[right]
            if abs(predicted_difference) <= 1e-10:
                credit = 0.5
            else:
                credit = float(np.sign(predicted_difference) == np.sign(true_difference))
            concordant_weight += weight * credit
            total_weight += weight
    weighted_pairwise_accuracy = (
        concordant_weight / total_weight if total_weight > EPS else 0.5
    )
    return {
        "top1": top1,
        "selected_popularity": selected_popularity,
        "popularity_regret": popularity_regret,
        "ndcg_at_3": ndcg_at_3,
        "weighted_pairwise_accuracy": weighted_pairwise_accuracy,
        "predicted_tie_count": float(np.sum(predicted_best)),
    }


def scenario_records(
    frame: pd.DataFrame, scores: pd.Series, method: str
) -> pd.DataFrame:
    records: list[dict[str, object]] = []
    aligned_scores = scores.reindex(frame.index)
    if aligned_scores.isna().any():
        raise ValueError(f"Missing prediction scores for method {method}.")

    for scenario, group in frame.groupby("scenario_id", sort=False):
        local = group.copy()
        local["predicted_score"] = aligned_scores.loc[group.index].astype(float)
        relevance = local["survey_share"].to_numpy(dtype=float)
        predicted_scores = local["predicted_score"].to_numpy(dtype=float)
        metrics = ranking_metrics_for_scenario(relevance, predicted_scores)
        true_best_position = int(
            local.loc[local["survey_share"].idxmax(), "option_pos"]
        )
        predicted_best_mask = np.isclose(
            predicted_scores, predicted_scores.max(), atol=1e-10, rtol=1e-10
        )
        predicted_best_positions = sorted(
            local.loc[predicted_best_mask, "option_pos"].astype(int).tolist()
        )

        records.append(
            {
                "method": method,
                "scenario_id": scenario,
                "geometry_group": int(local["geometry_group"].iloc[0]),
                "floor_difference": float(local["floor_difference"].iloc[0]),
                "grid_size": f"{int(local['rows'].iloc[0])}x{int(local['cols'].iloc[0])}",
                "true_best_position": true_best_position,
                "predicted_best_positions": repr(predicted_best_positions),
                **metrics,
            }
        )
    return pd.DataFrame(records)


def random_expected_records(frame: pd.DataFrame, method: str) -> pd.DataFrame:
    """Exact expectation under a uniform random permutation, not one random draw."""
    records: list[dict[str, object]] = []
    for scenario, local in frame.groupby("scenario_id", sort=False):
        relevance = local["survey_share"].to_numpy(dtype=float)
        n_candidates = len(local)
        cutoff = min(3, n_candidates)
        discounts = 1.0 / np.log2(np.arange(2, cutoff + 2))
        ideal = np.sort(relevance)[::-1][:cutoff]
        ideal_dcg = float(np.sum(ideal * discounts))
        expected_dcg = float(relevance.mean() * discounts.sum())
        records.append(
            {
                "method": method,
                "scenario_id": scenario,
                "geometry_group": int(local["geometry_group"].iloc[0]),
                "floor_difference": float(local["floor_difference"].iloc[0]),
                "grid_size": f"{int(local['rows'].iloc[0])}x{int(local['cols'].iloc[0])}",
                "true_best_position": int(
                    local.loc[local["survey_share"].idxmax(), "option_pos"]
                ),
                "predicted_best_positions": "uniform random",
                "top1": 1.0 / n_candidates,
                "selected_popularity": 1.0 / n_candidates,
                "popularity_regret": float(relevance.max() - 1.0 / n_candidates),
                "ndcg_at_3": expected_dcg / ideal_dcg if ideal_dcg > EPS else 0.0,
                "weighted_pairwise_accuracy": 0.5,
                "predicted_tie_count": float(n_candidates),
            }
        )
    return pd.DataFrame(records)


def summarize_records(
    records: pd.DataFrame, category: str, bootstrap: int, seed: int
) -> dict[str, object]:
    rng = np.random.default_rng(seed)
    n_scenarios = len(records)
    # Resample geometry clusters rather than treating the paired short/long
    # versions of one layout as independent questionnaire scenarios.
    metric_columns = [
        "top1",
        "ndcg_at_3",
        "popularity_regret",
        "weighted_pairwise_accuracy",
    ]
    cluster_means = records.groupby("geometry_group")[metric_columns].mean()
    n_clusters = len(cluster_means)
    indices = rng.integers(0, n_clusters, size=(bootstrap, n_clusters))
    summary = {
        "category": category,
        "method": records["method"].iloc[0],
        "top1_accuracy": records["top1"].mean(),
        "ndcg_at_3": records["ndcg_at_3"].mean(),
        "mean_popularity_regret": records["popularity_regret"].mean(),
        "weighted_pairwise_accuracy": records["weighted_pairwise_accuracy"].mean(),
        "mean_selected_popularity": records["selected_popularity"].mean(),
        "n_scenarios": n_scenarios,
        "n_geometry_groups": n_clusters,
    }
    for column, output_prefix in (
        ("top1", "top1"),
        ("ndcg_at_3", "ndcg_at_3"),
        ("popularity_regret", "popularity_regret"),
        ("weighted_pairwise_accuracy", "weighted_pairwise_accuracy"),
    ):
        samples = cluster_means[column].to_numpy()[indices].mean(axis=1)
        summary[f"{output_prefix}_ci_low"] = np.quantile(samples, 0.025)
        summary[f"{output_prefix}_ci_high"] = np.quantile(samples, 0.975)
    return summary


def simplex_weights(step: float) -> list[tuple[float, float, float]]:
    if step <= 0 or step > 1:
        raise ValueError("weight-step must be in (0, 1].")
    divisions = int(round(1.0 / step))
    if not np.isclose(divisions * step, 1.0):
        raise ValueError("weight-step must divide 1 exactly, e.g. 0.1, 0.05, 0.02.")
    return [
        (i / divisions, j / divisions, (divisions - i - j) / divisions)
        for i in range(divisions + 1)
        for j in range(divisions - i + 1)
    ]


def mean_selection_metrics(frame: pd.DataFrame, scores: pd.Series) -> tuple[float, float]:
    """Mean NDCG@3 and choice regret used during training-side selection."""
    ndcg_values = []
    regret_values = []
    for _, group in frame.groupby("scenario_id", sort=False):
        local_scores = scores.loc[group.index].to_numpy(dtype=float)
        relevance = group["survey_share"].to_numpy(dtype=float)
        metrics = ranking_metrics_for_scenario(relevance, local_scores)
        ndcg_values.append(metrics["ndcg_at_3"])
        regret_values.append(metrics["popularity_regret"])
    return float(np.mean(ndcg_values)), float(np.mean(regret_values))


def choose_weights(
    frame: pd.DataFrame,
    candidates: list[tuple[float, float, float]],
    inner_folds: int,
) -> tuple[tuple[float, float, float], float, float]:
    groups = frame["geometry_group"].to_numpy()
    unique_groups = np.unique(groups)
    n_splits = min(inner_folds, len(unique_groups))
    if n_splits < 2:
        validation_parts = [frame]
    else:
        splitter = GroupKFold(n_splits=n_splits)
        validation_parts = [frame.iloc[val] for _, val in splitter.split(frame, groups=groups)]

    best_key: tuple[float, float, float] | None = None
    best_weights: tuple[float, float, float] | None = None
    for weights in candidates:
        fold_metrics = [
            mean_selection_metrics(part, score_from_weights(part, weights))
            for part in validation_parts
        ]
        mean_ndcg = float(np.mean([metric[0] for metric in fold_metrics]))
        mean_regret = float(np.mean([metric[1] for metric in fold_metrics]))
        distance_from_equal = float(np.sum((np.asarray(weights) - 1.0 / 3.0) ** 2))
        # NDCG@3 is primary. Exact ties prefer lower practical choice regret,
        # followed by a more neutral (less extreme) weight vector.
        key = (round(mean_ndcg, 12), round(-mean_regret, 12), -distance_from_equal)
        if best_key is None or key > best_key:
            best_key = key
            best_weights = weights
    assert best_weights is not None and best_key is not None
    return best_weights, best_key[0], -best_key[1]


def cross_validated_formula(
    frame: pd.DataFrame,
    candidates: list[tuple[float, float, float]],
    folds: int,
) -> tuple[pd.Series, pd.DataFrame]:
    groups = frame["geometry_group"].to_numpy()
    n_splits = min(folds, len(np.unique(groups)))
    splitter = GroupKFold(n_splits=n_splits)
    predictions = pd.Series(index=frame.index, dtype=float)
    fold_rows = []

    for fold, (train_indices, test_indices) in enumerate(
        splitter.split(frame, groups=groups), start=1
    ):
        train = frame.iloc[train_indices]
        test = frame.iloc[test_indices]
        weights, inner_ndcg_at_3, inner_regret = choose_weights(
            train, candidates, inner_folds=min(4, n_splits - 1)
        )
        predictions.loc[test.index] = score_from_weights(test, weights)
        fold_rows.append(
            {
                "fold": fold,
                "weight_accessibility": weights[0],
                "weight_social": weights[1],
                "weight_future_flow": weights[2],
                "inner_validation_ndcg_at_3": inner_ndcg_at_3,
                "inner_validation_popularity_regret": inner_regret,
                "train_geometry_groups": train["geometry_group"].nunique(),
                "test_geometry_groups": test["geometry_group"].nunique(),
                "test_scenarios": test["scenario_id"].nunique(),
            }
        )
    return predictions, pd.DataFrame(fold_rows)


def topsis_scores(frame: pd.DataFrame) -> pd.Series:
    """Classical equal-weight TOPSIS using only the latest three utilities."""
    scores = pd.Series(index=frame.index, dtype=float)
    for _, group in frame.groupby("scenario_id", sort=False):
        matrix = group[TERM_COLUMNS].to_numpy(dtype=float)
        norms = np.linalg.norm(matrix, axis=0)
        norms[norms <= EPS] = 1.0
        weighted = matrix / norms / len(TERM_COLUMNS)
        ideal_best = weighted.max(axis=0)
        ideal_worst = weighted.min(axis=0)
        distance_best = np.linalg.norm(weighted - ideal_best, axis=1)
        distance_worst = np.linalg.norm(weighted - ideal_worst, axis=1)
        denominator = distance_best + distance_worst
        closeness = np.divide(
            distance_worst,
            denominator,
            out=np.full_like(distance_worst, 0.5),
            where=denominator > EPS,
        )
        scores.loc[group.index] = closeness
    return scores


def conditional_logit_coefficients(frame: pd.DataFrame, l2: float) -> np.ndarray:
    """Fit a scenario-stratified multinomial/conditional logit model."""
    choice_sets = [
        (
            group[TERM_COLUMNS].to_numpy(dtype=float),
            group["survey_share"].to_numpy(dtype=float),
        )
        for _, group in frame.groupby("scenario_id", sort=False)
    ]

    def objective(coefficients: np.ndarray) -> tuple[float, np.ndarray]:
        loss = 0.5 * l2 * float(coefficients @ coefficients)
        gradient = l2 * coefficients.copy()
        for matrix, target_share in choice_sets:
            utilities = matrix @ coefficients
            probabilities = np.exp(utilities - logsumexp(utilities))
            loss -= float(target_share @ (utilities - logsumexp(utilities)))
            gradient += matrix.T @ (probabilities - target_share)
        return loss / len(choice_sets), gradient / len(choice_sets)

    result = minimize(
        objective,
        x0=np.zeros(len(TERM_COLUMNS), dtype=float),
        jac=True,
        method="L-BFGS-B",
        options={"maxiter": 1000, "ftol": 1e-12},
    )
    if not result.success:
        raise RuntimeError(f"Conditional logit failed to converge: {result.message}")
    return np.asarray(result.x, dtype=float)


def pairwise_training_data(
    frame: pd.DataFrame,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Create balanced within-scenario pairs, weighted by vote-share gap."""
    differences: list[np.ndarray] = []
    labels: list[int] = []
    sample_weights: list[float] = []
    for _, group in frame.groupby("scenario_id", sort=False):
        matrix = group[TERM_COLUMNS].to_numpy(dtype=float)
        relevance = group["survey_share"].to_numpy(dtype=float)
        for left in range(len(group)):
            for right in range(left + 1, len(group)):
                target_difference = relevance[left] - relevance[right]
                if abs(target_difference) <= EPS:
                    continue
                feature_difference = matrix[left] - matrix[right]
                label = 1 if target_difference > 0 else 0
                weight = abs(target_difference)
                differences.extend([feature_difference, -feature_difference])
                labels.extend([label, 1 - label])
                sample_weights.extend([weight, weight])
    if not differences:
        raise ValueError("No non-tied preference pairs are available for ranking.")
    return (
        np.asarray(differences, dtype=float),
        np.asarray(labels, dtype=int),
        np.asarray(sample_weights, dtype=float),
    )


def rank_svm_coefficients(frame: pd.DataFrame, regularization_c: float) -> np.ndarray:
    pair_x, pair_y, pair_weight = pairwise_training_data(frame)
    classifier = LinearSVC(
        C=regularization_c,
        fit_intercept=False,
        dual=False,
        max_iter=20000,
        random_state=RANDOM_SEED,
    )
    classifier.fit(pair_x, pair_y, sample_weight=pair_weight)
    return classifier.coef_.reshape(-1).astype(float)


def tune_linear_ranker(
    frame: pd.DataFrame,
    method: str,
    candidates: list[float],
    inner_folds: int,
) -> tuple[float, float, float]:
    groups = frame["geometry_group"].to_numpy()
    n_splits = min(inner_folds, len(np.unique(groups)))
    if n_splits < 2:
        splits = [(np.arange(len(frame)), np.arange(len(frame)))]
    else:
        splits = list(GroupKFold(n_splits=n_splits).split(frame, groups=groups))

    best_key: tuple[float, float, float] | None = None
    best_candidate = candidates[0]
    for candidate in candidates:
        fold_results = []
        for train_indices, validation_indices in splits:
            train = frame.iloc[train_indices]
            validation = frame.iloc[validation_indices]
            if method == "conditional_logit":
                coefficients = conditional_logit_coefficients(train, candidate)
            elif method == "rank_svm":
                coefficients = rank_svm_coefficients(train, candidate)
            else:
                raise ValueError(f"Unknown linear ranker: {method}")
            validation_scores = pd.Series(
                validation[TERM_COLUMNS].to_numpy(dtype=float) @ coefficients,
                index=validation.index,
            )
            fold_results.append(mean_selection_metrics(validation, validation_scores))
        mean_ndcg = float(np.mean([result[0] for result in fold_results]))
        mean_regret = float(np.mean([result[1] for result in fold_results]))
        # For exact performance ties, prefer stronger regularization.
        regularization_strength = candidate if method == "conditional_logit" else 1.0 / candidate
        key = (round(mean_ndcg, 12), round(-mean_regret, 12), regularization_strength)
        if best_key is None or key > best_key:
            best_key = key
            best_candidate = candidate
    assert best_key is not None
    return best_candidate, best_key[0], -best_key[1]


def cross_validated_linear_ranker(
    frame: pd.DataFrame, method: str, folds: int
) -> tuple[pd.Series, pd.DataFrame]:
    groups = frame["geometry_group"].to_numpy()
    n_splits = min(folds, len(np.unique(groups)))
    splitter = GroupKFold(n_splits=n_splits)
    predictions = pd.Series(index=frame.index, dtype=float)
    parameter_rows = []
    candidates = (
        [0.0, 0.01, 0.1, 1.0, 10.0]
        if method == "conditional_logit"
        else [0.01, 0.1, 1.0, 10.0]
    )

    for fold, (train_indices, test_indices) in enumerate(
        splitter.split(frame, groups=groups), start=1
    ):
        train = frame.iloc[train_indices]
        test = frame.iloc[test_indices]
        parameter, inner_ndcg, inner_regret = tune_linear_ranker(
            train, method, candidates, inner_folds=min(4, n_splits - 1)
        )
        coefficients = (
            conditional_logit_coefficients(train, parameter)
            if method == "conditional_logit"
            else rank_svm_coefficients(train, parameter)
        )
        predictions.loc[test.index] = (
            test[TERM_COLUMNS].to_numpy(dtype=float) @ coefficients
        )
        parameter_rows.append(
            {
                "method": method,
                "fold": fold,
                "selected_hyperparameter": parameter,
                "inner_validation_ndcg_at_3": inner_ndcg,
                "inner_validation_popularity_regret": inner_regret,
                "coefficient_accessibility": coefficients[0],
                "coefficient_social": coefficients[1],
                "coefficient_future_flow": coefficients[2],
            }
        )
    return predictions, pd.DataFrame(parameter_rows)


def make_pairwise_ensemble(kind: str) -> object:
    if kind == "random_forest":
        return RandomForestClassifier(
            n_estimators=500,
            max_depth=4,
            min_samples_leaf=5,
            max_features=None,
            class_weight="balanced",
            random_state=RANDOM_SEED,
            n_jobs=-1,
        )
    if kind == "gbdt":
        return HistGradientBoostingClassifier(
            learning_rate=0.05,
            max_iter=200,
            max_leaf_nodes=7,
            min_samples_leaf=10,
            l2_regularization=1.0,
            random_state=RANDOM_SEED,
        )
    raise ValueError(f"Unknown pairwise ensemble: {kind}")


def pairwise_ensemble_scores(
    classifier: object, frame: pd.DataFrame
) -> pd.Series:
    """Aggregate symmetrized pairwise win probabilities into Borda scores."""
    scores = pd.Series(index=frame.index, dtype=float)
    for _, group in frame.groupby("scenario_id", sort=False):
        matrix = group[TERM_COLUMNS].to_numpy(dtype=float)
        wins = np.zeros(len(group), dtype=float)
        comparisons = np.zeros(len(group), dtype=float)
        pair_indices: list[tuple[int, int]] = []
        pair_differences: list[np.ndarray] = []
        for left in range(len(group)):
            for right in range(left + 1, len(group)):
                difference = matrix[left] - matrix[right]
                pair_indices.append((left, right))
                pair_differences.extend([difference, -difference])
        if pair_differences:
            probabilities = classifier.predict_proba(
                np.asarray(pair_differences, dtype=float)
            )[:, 1].reshape(-1, 2)
        else:
            probabilities = np.empty((0, 2), dtype=float)
        for (left, right), (forward, reverse) in zip(pair_indices, probabilities):
                probability_left = 0.5 * (forward + 1.0 - reverse)
                wins[left] += probability_left
                wins[right] += 1.0 - probability_left
                comparisons[left] += 1.0
                comparisons[right] += 1.0
        local_scores = np.divide(
            wins,
            comparisons,
            out=np.full_like(wins, 0.5),
            where=comparisons > 0,
        )
        scores.loc[group.index] = local_scores
    return scores


def fit_pairwise_ensemble(train: pd.DataFrame, kind: str) -> object:
    pair_x, pair_y, pair_weight = pairwise_training_data(train)
    classifier = make_pairwise_ensemble(kind)
    classifier.fit(pair_x, pair_y, sample_weight=pair_weight)
    return classifier


def cross_validated_pairwise_ensemble(
    frame: pd.DataFrame, kind: str, folds: int
) -> pd.Series:
    groups = frame["geometry_group"].to_numpy()
    n_splits = min(folds, len(np.unique(groups)))
    splitter = GroupKFold(n_splits=n_splits)
    predictions = pd.Series(index=frame.index, dtype=float)
    for train_indices, test_indices in splitter.split(frame, groups=groups):
        train = frame.iloc[train_indices]
        test = frame.iloc[test_indices]
        classifier = fit_pairwise_ensemble(train, kind)
        predictions.loc[test.index] = pairwise_ensemble_scores(classifier, test)
    return predictions


def fit_linear_ranker_on_other_grids(
    train: pd.DataFrame, test: pd.DataFrame, method: str
) -> pd.Series:
    candidates = (
        [0.0, 0.01, 0.1, 1.0, 10.0]
        if method == "conditional_logit"
        else [0.01, 0.1, 1.0, 10.0]
    )
    parameter, _, _ = tune_linear_ranker(
        train,
        method,
        candidates,
        inner_folds=min(5, train["geometry_group"].nunique()),
    )
    coefficients = (
        conditional_logit_coefficients(train, parameter)
        if method == "conditional_logit"
        else rank_svm_coefficients(train, parameter)
    )
    return pd.Series(
        test[TERM_COLUMNS].to_numpy(dtype=float) @ coefficients,
        index=test.index,
    )


def leave_one_grid_size_out(
    frame: pd.DataFrame,
    candidates: list[tuple[float, float, float]],
    bootstrap: int,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Strict transfer test: the held-out grid size is absent from training."""
    grid_labels = (
        frame[["rows", "cols"]]
        .drop_duplicates()
        .sort_values(["rows", "cols"])
        .apply(lambda row: f"{int(row['rows'])}x{int(row['cols'])}", axis=1)
        .tolist()
    )
    if len(grid_labels) < 2:
        return pd.DataFrame(), pd.DataFrame()

    frame_grid = frame.apply(
        lambda row: f"{int(row['rows'])}x{int(row['cols'])}", axis=1
    )
    summaries = []
    weight_rows = []
    static_methods = [
        ("Only accessibility", "Single-term baseline", (1.0, 0.0, 0.0)),
        ("Only social distance", "Single-term baseline", (0.0, 1.0, 0.0)),
        ("Only future flow", "Single-term baseline", (0.0, 0.0, 1.0)),
        (
            "Ablation: without accessibility",
            "Leave-one-term-out ablation",
            (0.0, 0.5, 0.5),
        ),
        ("Ablation: without social", "Leave-one-term-out ablation", (0.5, 0.0, 0.5)),
        (
            "Ablation: without future flow",
            "Leave-one-term-out ablation",
            (0.5, 0.5, 0.0),
        ),
        ("Formula: equal weights", "Three-term formula", (1 / 3, 1 / 3, 1 / 3)),
    ]

    for grid_index, held_out_grid in enumerate(grid_labels):
        test = frame.loc[frame_grid == held_out_grid]
        train = frame.loc[frame_grid != held_out_grid]
        train_grids = ", ".join(grid for grid in grid_labels if grid != held_out_grid)

        def add_transfer_summary(
            method: str, category: str, scores: pd.Series, seed_offset: int
        ) -> None:
            records = scenario_records(test, scores, method)
            summary = summarize_records(
                records,
                category,
                bootstrap,
                RANDOM_SEED + 1000 + grid_index * 100 + seed_offset,
            )
            summary["held_out_grid"] = held_out_grid
            summary["train_grids"] = train_grids
            summaries.append(summary)

        random_records = random_expected_records(test, "Random ranking (expected)")
        random_summary = summarize_records(
            random_records,
            "Chance baseline",
            bootstrap,
            RANDOM_SEED + 1000 + grid_index * 100 + 90,
        )
        random_summary["held_out_grid"] = held_out_grid
        random_summary["train_grids"] = train_grids
        summaries.append(random_summary)

        for static_index, (method, category, weights) in enumerate(static_methods):
            add_transfer_summary(
                method,
                category,
                score_from_weights(test, weights),
                static_index,
            )

        add_transfer_summary(
            "TOPSIS: equal criteria weights",
            "MCDM comparison",
            topsis_scores(test),
            19,
        )

        learned_weights, train_ndcg_at_3, train_regret = choose_weights(
            train, candidates, inner_folds=min(5, train["geometry_group"].nunique())
        )
        add_transfer_summary(
            "Formula: weights learned on other grids",
            "Three-term formula",
            score_from_weights(test, learned_weights),
            20,
        )
        weight_rows.append(
            {
                "held_out_grid": held_out_grid,
                "train_grids": train_grids,
                "weight_accessibility": learned_weights[0],
                "weight_social": learned_weights[1],
                "weight_future_flow": learned_weights[2],
                "source_validation_ndcg_at_3": train_ndcg_at_3,
                "source_validation_popularity_regret": train_regret,
                "test_scenarios": test["scenario_id"].nunique(),
                "test_geometry_groups": test["geometry_group"].nunique(),
            }
        )

        for model_index, (method_name, method_key) in enumerate(
            [
                ("Conditional logit", "conditional_logit"),
                ("RankSVM", "rank_svm"),
            ]
        ):
            add_transfer_summary(
                method_name,
                "Task-aligned ranking model",
                fit_linear_ranker_on_other_grids(train, test, method_key),
                30 + model_index,
            )

        for model_index, (method_name, method_key) in enumerate(
            [
                ("Pairwise random forest", "random_forest"),
                ("Pairwise GBDT", "gbdt"),
            ]
        ):
            classifier = fit_pairwise_ensemble(train, method_key)
            add_transfer_summary(
                method_name,
                "Task-aligned ranking model",
                pairwise_ensemble_scores(classifier, test),
                40 + model_index,
            )

    generalization = pd.DataFrame(summaries).sort_values(
        ["held_out_grid", "ndcg_at_3", "mean_popularity_regret"],
        ascending=[True, False, True],
    )
    return generalization, pd.DataFrame(weight_rows)


METHOD_LABELS = {
    "Only accessibility": "Accessibility only",
    "Only social distance": "Social only",
    "Only future flow": "Future flow only",
    "Ablation: without accessibility": "Without accessibility",
    "Ablation: without social": "Without social",
    "Ablation: without future flow": "Without future flow",
    "Formula: equal weights": "Equal-weight formula",
    "Formula: nested-CV weights": "CV-weight formula",
    "Formula: weights learned on other grids": "Cross-grid formula",
    "Random ranking (expected)": "Random expectation",
    "TOPSIS: equal criteria weights": "TOPSIS",
    "Conditional logit": "Conditional logit",
    "RankSVM": "RankSVM",
    "Pairwise random forest": "Pairwise RF",
    "Pairwise GBDT": "Pairwise GBDT",
}

CATEGORY_COLORS = {
    "Three-term formula": "#0072B2",
    "Task-aligned ranking model": "#009E73",
    "MCDM comparison": "#CC79A7",
    "Chance baseline": "#666666",
    "Leave-one-term-out ablation": "#E69F00",
    "Single-term baseline": "#999999",
}


def short_method(method: str) -> str:
    return METHOD_LABELS.get(method, method)


def publication_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.titlesize": 11,
            "axes.labelsize": 10,
            "legend.fontsize": 9,
            "xtick.labelsize": 9,
            "ytick.labelsize": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "savefig.facecolor": "white",
        }
    )


def save_publication_figure(
    figure: plt.Figure, figure_dir: Path, stem: str, dpi: int
) -> None:
    figure_dir.mkdir(parents=True, exist_ok=True)
    figure.savefig(figure_dir / f"{stem}.png", dpi=dpi, bbox_inches="tight")
    figure.savefig(figure_dir / f"{stem}.pdf", bbox_inches="tight")
    plt.close(figure)


def annotate_heatmap(axis: plt.Axes, matrix: np.ndarray) -> None:
    for row in range(matrix.shape[0]):
        for col in range(matrix.shape[1]):
            value = matrix[row, col]
            if np.isnan(value):
                continue
            color = "white" if value < 0.48 or value > 0.82 else "black"
            axis.text(col, row, f"{value:.2f}", ha="center", va="center", color=color)


def plot_overall_comparison(
    comparison: pd.DataFrame, figure_dir: Path, dpi: int
) -> None:
    data = comparison.sort_values(
        ["ndcg_at_3", "mean_popularity_regret"], ascending=[True, False]
    ).copy()
    labels = [short_method(method) for method in data["method"]]
    colors = [CATEGORY_COLORS[category] for category in data["category"]]
    figure, axes = plt.subplots(1, 2, figsize=(13.2, 8.2), sharey=True)
    metrics = [
        (
            "ndcg_at_3",
            "ndcg_at_3_ci_low",
            "ndcg_at_3_ci_high",
            "NDCG@3 (higher is better)",
        ),
        (
            "mean_popularity_regret",
            "popularity_regret_ci_low",
            "popularity_regret_ci_high",
            "Choice regret (lower is better)",
        ),
    ]
    y = np.arange(len(data))
    for axis, (metric, lower, upper, title) in zip(axes, metrics):
        values = data[metric].to_numpy()
        errors = np.vstack(
            [values - data[lower].to_numpy(), data[upper].to_numpy() - values]
        )
        axis.barh(y, values, color=colors, alpha=0.9, edgecolor="white")
        axis.errorbar(values, y, xerr=errors, fmt="none", ecolor="#333333", capsize=2)
        for row, value in enumerate(values):
            axis.text(min(value + 0.012, 0.97), row, f"{value:.2f}", va="center", fontsize=8)
        axis.set_title(title)
        if metric == "mean_popularity_regret":
            axis.set_xlim(0, max(0.30, float(data[upper].max()) * 1.15))
            axis.set_xlabel("Vote-share loss (95% cluster-bootstrap CI)")
        else:
            axis.set_xlim(0, 1.02)
            axis.set_xlabel("Score (95% cluster-bootstrap CI)")
        axis.grid(axis="x", color="#DDDDDD", linewidth=0.7)
    axes[0].set_yticks(y, labels)
    legend_handles = [
        Patch(facecolor=color, label=category)
        for category, color in CATEGORY_COLORS.items()
    ]
    figure.legend(handles=legend_handles, loc="lower center", ncol=2, frameon=False)
    figure.suptitle("Overall comparison using the latest three formula terms", y=0.995)
    figure.tight_layout(rect=(0, 0.07, 1, 0.98))
    save_publication_figure(figure, figure_dir, "figure_1_overall_comparison", dpi)


def plot_formula_ablation(
    comparison: pd.DataFrame, figure_dir: Path, dpi: int
) -> None:
    methods = [
        "Formula: nested-CV weights",
        "Formula: equal weights",
        "Ablation: without accessibility",
        "Ablation: without social",
        "Ablation: without future flow",
        "Only accessibility",
        "Only social distance",
        "Only future flow",
    ]
    data = comparison.set_index("method").reindex(methods).dropna(how="all").reset_index()
    labels = [short_method(method) for method in data["method"]]
    y = np.arange(len(data))
    figure, axes = plt.subplots(1, 2, figsize=(12.2, 6.0), sharey=True)
    bars_ndcg = axes[0].barh(y, data["ndcg_at_3"], color="#0072B2")
    bars_regret = axes[1].barh(y, data["mean_popularity_regret"], color="#D55E00")
    axes[0].bar_label(bars_ndcg, fmt="%.3f", padding=2, fontsize=8)
    axes[1].bar_label(bars_regret, fmt="%.3f", padding=2, fontsize=8)
    axes[0].set_yticks(y, labels)
    axes[0].set_xlim(0, 1.05)
    axes[1].set_xlim(0, max(0.30, float(data["mean_popularity_regret"].max()) * 1.2))
    axes[0].set_xlabel("NDCG@3 (higher is better)")
    axes[1].set_xlabel("Choice regret (lower is better)")
    for axis in axes:
        axis.grid(axis="x", color="#DDDDDD", linewidth=0.7)
    figure.suptitle("Formula ablation and single-term baselines")
    figure.tight_layout()
    save_publication_figure(figure, figure_dir, "figure_2_formula_ablation", dpi)


def heatmap_from_results(
    data: pd.DataFrame,
    column: str,
    methods: list[str],
    title: str,
    x_label: str,
    figure_dir: Path,
    stem: str,
    dpi: int,
) -> None:
    available = [method for method in methods if method in set(data["method"])]
    pivot = data.pivot(index="method", columns=column, values="ndcg_at_3").reindex(available)
    pivot = pivot.reindex(sorted(pivot.columns), axis=1)
    matrix = pivot.to_numpy(dtype=float)
    figure_height = max(4.8, 0.55 * len(pivot) + 1.7)
    figure, axis = plt.subplots(figsize=(7.8, figure_height))
    image = axis.imshow(matrix, cmap="viridis", vmin=0.0, vmax=1.0, aspect="auto")
    annotate_heatmap(axis, matrix)
    axis.set_xticks(np.arange(len(pivot.columns)), [str(value) for value in pivot.columns])
    axis.set_yticks(
        np.arange(len(pivot.index)), [short_method(method) for method in pivot.index]
    )
    axis.set_xlabel(x_label)
    axis.set_title(title)
    colorbar = figure.colorbar(image, ax=axis, fraction=0.046, pad=0.04)
    colorbar.set_label("NDCG@3")
    figure.tight_layout()
    figure.subplots_adjust(left=0.28)
    save_publication_figure(figure, figure_dir, stem, dpi)


def plot_weight_stability(
    fold_weights: pd.DataFrame,
    cross_grid_weights: pd.DataFrame,
    global_weights: tuple[float, float, float],
    figure_dir: Path,
    dpi: int,
) -> None:
    weight_columns = [
        "weight_accessibility",
        "weight_social",
        "weight_future_flow",
    ]
    weight_labels = ["Accessibility", "Social", "Future flow"]
    weight_colors = ["#56B4E9", "#009E73", "#E69F00"]
    figure, axes = plt.subplots(1, 2, figsize=(12.4, 5.0), sharey=True)

    fold_data = fold_weights[weight_columns].copy()
    fold_data.loc[len(fold_data)] = global_weights
    fold_labels = [f"Fold {fold}" for fold in fold_weights["fold"]] + ["All data"]
    bottom = np.zeros(len(fold_data))
    for column, label, color in zip(weight_columns, weight_labels, weight_colors):
        values = fold_data[column].to_numpy()
        axes[0].bar(fold_labels, values, bottom=bottom, label=label, color=color)
        bottom += values
    axes[0].set_title("Nested-CV and all-data weights")
    axes[0].set_ylabel("Weight")
    axes[0].tick_params(axis="x", rotation=25)

    if cross_grid_weights.empty:
        axes[1].axis("off")
        axes[1].text(0.5, 0.5, "Cross-grid test requires multiple grid sizes", ha="center")
    else:
        bottom = np.zeros(len(cross_grid_weights))
        labels = cross_grid_weights["held_out_grid"].tolist()
        for column, label, color in zip(weight_columns, weight_labels, weight_colors):
            values = cross_grid_weights[column].to_numpy()
            axes[1].bar(labels, values, bottom=bottom, label=label, color=color)
            bottom += values
        axes[1].set_title("Weights learned without the target grid")
        axes[1].set_xlabel("Held-out grid size")
    for axis in axes:
        if axis.axison:
            axis.set_ylim(0, 1.02)
            axis.grid(axis="y", color="#DDDDDD", linewidth=0.7)
    legend_handles = [
        Patch(facecolor=color, label=label)
        for color, label in zip(weight_colors, weight_labels)
    ]
    figure.legend(handles=legend_handles, loc="lower center", ncol=3, frameon=False)
    figure.tight_layout(rect=(0, 0.08, 1, 1))
    save_publication_figure(figure, figure_dir, "figure_5_weight_stability", dpi)


def plot_future_flow_maps(frame: pd.DataFrame, figure_dir: Path, dpi: int) -> None:
    grid_shapes = sorted(
        {(int(row), int(col)) for row, col in frame[["rows", "cols"]].drop_duplicates().itertuples(index=False)}
    )
    columns = min(2, len(grid_shapes))
    rows_plot = int(np.ceil(len(grid_shapes) / columns))
    figure, axes = plt.subplots(rows_plot, columns, figsize=(8.2, 3.7 * rows_plot), squeeze=False)
    last_image = None
    for axis, (rows, cols) in zip(axes.flat, grid_shapes):
        values = np.array(
            [flow_pass_probability(position, rows, cols, ()) for position in range(1, rows * cols + 1)]
        ).reshape(rows, cols)
        last_image = axis.imshow(values, cmap="magma", vmin=0.0, vmax=1.0)
        for row in range(rows):
            for col in range(cols):
                axis.text(col, row, f"{values[row, col]:.2f}", ha="center", va="center", color="white" if values[row, col] < 0.6 else "black")
        axis.set_xticks(np.arange(cols))
        axis.set_yticks(np.arange(rows))
        axis.set_title(f"{rows}x{cols} grid", pad=34)
        axis.text(
            0.5,
            1.04,
            "DOOR",
            transform=axis.transAxes,
            ha="center",
            va="center",
            color="#0072B2",
            fontweight="bold",
        )
        axis.set_xlabel("Column")
        axis.set_ylabel("Row from door")
    for axis in list(axes.flat)[len(grid_shapes):]:
        axis.axis("off")
    if last_image is not None:
        colorbar = figure.colorbar(last_image, ax=axes.ravel().tolist(), fraction=0.03, pad=0.05)
        colorbar.set_label("Future path pass-through probability")
    figure.suptitle("Dimensionless future-flow term generalizes to rectangular grids")
    figure.subplots_adjust(top=0.88, right=0.88, hspace=0.68, wspace=0.32)
    save_publication_figure(figure, figure_dir, "figure_6_future_flow_maps", dpi)


def create_all_figures(
    frame: pd.DataFrame,
    comparison: pd.DataFrame,
    subgroup_comparison: pd.DataFrame,
    cross_grid_generalization: pd.DataFrame,
    fold_weights: pd.DataFrame,
    cross_grid_weights: pd.DataFrame,
    global_weights: tuple[float, float, float],
    output_dir: Path,
    dpi: int,
) -> None:
    publication_style()
    figure_dir = output_dir / "figures"
    plot_overall_comparison(comparison, figure_dir, dpi)
    plot_formula_ablation(comparison, figure_dir, dpi)
    primary_methods = [
        "Formula: nested-CV weights",
        "Formula: equal weights",
        "TOPSIS: equal criteria weights",
        "Conditional logit",
        "RankSVM",
        "Pairwise random forest",
        "Pairwise GBDT",
        "Random ranking (expected)",
    ]
    per_grid = subgroup_comparison[subgroup_comparison["dimension"] == "grid_size"]
    heatmap_from_results(
        per_grid,
        "subgroup",
        primary_methods,
        "Generalization to unseen layouts within each grid size",
        "Grid size",
        figure_dir,
        "figure_3_within_grid_generalization",
        dpi,
    )
    if not cross_grid_generalization.empty:
        cross_methods = [
            "Formula: weights learned on other grids",
            "Formula: equal weights",
            "TOPSIS: equal criteria weights",
            "Conditional logit",
            "RankSVM",
            "Pairwise random forest",
            "Pairwise GBDT",
            "Random ranking (expected)",
        ]
        heatmap_from_results(
            cross_grid_generalization,
            "held_out_grid",
            cross_methods,
            "Leave-one-grid-size-out transfer",
            "Grid size completely absent from training",
            figure_dir,
            "figure_4_cross_grid_generalization",
            dpi,
        )
    plot_weight_stability(
        fold_weights, cross_grid_weights, global_weights, figure_dir, dpi
    )
    plot_future_flow_maps(frame, figure_dir, dpi)


def aggregate_cross_grid_results(generalization: pd.DataFrame) -> pd.DataFrame:
    if generalization.empty:
        return pd.DataFrame()
    metric_columns = [
        "top1_accuracy",
        "ndcg_at_3",
        "mean_popularity_regret",
        "weighted_pairwise_accuracy",
        "mean_selected_popularity",
    ]
    rows = []
    for method, group in generalization.groupby("method", sort=False):
        weights = group["n_scenarios"].to_numpy(dtype=float)
        row = {
            "category": group["category"].iloc[0],
            "method": method,
            "n_scenarios": int(weights.sum()),
        }
        for metric in metric_columns:
            row[metric] = float(np.average(group[metric], weights=weights))
        rows.append(row)
    return pd.DataFrame(rows).sort_values(
        ["ndcg_at_3", "mean_popularity_regret"], ascending=[False, True]
    )


def markdown_table(frame: pd.DataFrame, columns: list[str]) -> str:
    labels = {
        "method": "方法",
        "top1_accuracy": "Top-1",
        "ndcg_at_3": "NDCG@3",
        "mean_popularity_regret": "选择遗憾",
        "weighted_pairwise_accuracy": "加权成对准确率",
        "mean_selected_popularity": "所选位置平均得票率",
        "held_out_grid": "完全留出的宫格",
        "train_grids": "训练宫格",
    }
    lines = [
        "| " + " | ".join(labels.get(column, column) for column in columns) + " |",
        "| " + " | ".join(["---"] * len(columns)) + " |",
    ]
    for _, row in frame.iterrows():
        values = []
        for column in columns:
            value = row[column]
            values.append(f"{value:.3f}" if isinstance(value, (float, np.floating)) else str(value))
        lines.append("| " + " | ".join(values) + " |")
    return "\n".join(lines)


def paired_comparisons_against_reference(
    predictions: pd.DataFrame,
    reference_method: str,
    bootstrap: int,
) -> pd.DataFrame:
    """Paired cluster-bootstrap differences against the equal-weight formula."""
    reference = predictions[predictions["method"] == reference_method][
        ["scenario_id", "geometry_group", "ndcg_at_3", "popularity_regret"]
    ].rename(
        columns={
            "ndcg_at_3": "reference_ndcg_at_3",
            "popularity_regret": "reference_popularity_regret",
        }
    )
    rows = []
    for method_index, (method, group) in enumerate(predictions.groupby("method")):
        merged = group.merge(reference, on=["scenario_id", "geometry_group"], how="inner")
        merged["delta_ndcg_at_3"] = (
            merged["ndcg_at_3"] - merged["reference_ndcg_at_3"]
        )
        merged["delta_popularity_regret"] = (
            merged["popularity_regret"] - merged["reference_popularity_regret"]
        )
        cluster_delta = merged.groupby("geometry_group")[[
            "delta_ndcg_at_3", "delta_popularity_regret"
        ]].mean()
        rng = np.random.default_rng(RANDOM_SEED + 5000 + method_index)
        indices = rng.integers(
            0, len(cluster_delta), size=(bootstrap, len(cluster_delta))
        )
        row = {
            "reference_method": reference_method,
            "method": method,
            "delta_ndcg_at_3": merged["delta_ndcg_at_3"].mean(),
            "delta_popularity_regret": merged["delta_popularity_regret"].mean(),
        }
        for metric in ("delta_ndcg_at_3", "delta_popularity_regret"):
            samples = cluster_delta[metric].to_numpy()[indices].mean(axis=1)
            row[f"{metric}_ci_low"] = np.quantile(samples, 0.025)
            row[f"{metric}_ci_high"] = np.quantile(samples, 0.975)
        rows.append(row)
    return pd.DataFrame(rows).sort_values(
        ["delta_ndcg_at_3", "delta_popularity_regret"], ascending=[False, True]
    )


def write_report(
    output_path: Path,
    data_path: Path,
    audit: dict[str, object],
    comparison: pd.DataFrame,
    fold_weights: pd.DataFrame,
    global_weights: tuple[float, float, float],
    equal_metrics: pd.Series,
    learned_metrics: pd.Series,
    cross_grid_generalization: pd.DataFrame,
    paired_comparisons: pd.DataFrame,
) -> None:
    ranked = comparison.sort_values(
        ["ndcg_at_3", "mean_popularity_regret"], ascending=[False, True]
    )
    table = markdown_table(
        ranked,
        [
            "method",
            "ndcg_at_3",
            "mean_popularity_regret",
            "weighted_pairwise_accuracy",
            "top1_accuracy",
        ],
    )
    average_fold_weights = fold_weights[
        ["weight_accessibility", "weight_social", "weight_future_flow"]
    ].mean()
    ndcg_delta = float(learned_metrics["ndcg_at_3"] - equal_metrics["ndcg_at_3"])
    regret_delta = float(
        learned_metrics["mean_popularity_regret"]
        - equal_metrics["mean_popularity_regret"]
    )
    best_ndcg_row = ranked.iloc[0]
    best_regret_row = comparison.sort_values(
        ["mean_popularity_regret", "ndcg_at_3"], ascending=[True, False]
    ).iloc[0]
    substantive_comparators = {
        "Conditional logit",
        "RankSVM",
        "Pairwise random forest",
        "Pairwise GBDT",
        "TOPSIS: equal criteria weights",
    }
    comparator_differences = paired_comparisons[
        paired_comparisons["method"].isin(substantive_comparators)
    ]
    ndcg_superiority_count = int(
        (comparator_differences["delta_ndcg_at_3_ci_low"] > 0).sum()
    )
    regret_superiority_count = int(
        (comparator_differences["delta_popularity_regret_ci_high"] < 0).sum()
    )
    if cross_grid_generalization.empty:
        cross_grid_table = "当前筛选数据只有一种宫格尺寸，无法执行留一宫格尺寸外测。"
    else:
        cross_grid_formula = cross_grid_generalization[
            cross_grid_generalization["method"].isin(
                [
                    "Formula: equal weights",
                    "Formula: weights learned on other grids",
                ]
            )
        ].sort_values(["held_out_grid", "method"])
        cross_grid_table = markdown_table(
            cross_grid_formula,
            [
                "held_out_grid",
                "method",
                "ndcg_at_3",
                "mean_popularity_regret",
                "top1_accuracy",
            ],
        )

    report = r"""# 电梯站位三项式独立评估

## 结论摘要

- 数据：`__DATA_PATH__`，共 __ROWS__ 个候选位置、__SCENARIOS__ 个问卷场景。
- 宫格场景数为 __GRID_COUNTS__。所以总体结果不是“纯 3×3”结果，按宫格拆分的结果另见 `subgroup_comparison.csv`。
- 实际只有 __GEOMETRY_GROUPS__ 个独立空间布局；短行程与长行程问卷共享同一布局。因此交叉验证按空间布局分组，而不是只按 `scenario_id` 分组。
- 等权公式相当于固定选择 $w_m=w_s=w_f=1/3$；它并不是“没有参数”。
- 外层交叉验证学习权重相对等权公式的 NDCG@3 变化为 __NDCG_DELTA__，选择遗憾变化为 __REGRET_DELTA__（负值更好）。
- 外层各折学得权重的平均值为 $(__MEAN_WEIGHTS__)$；在全部问卷上重新拟合、仅供后续部署候选的权重为 $(__GLOBAL_WEIGHTS__)$。
- NDCG@3 最高的方法是 __BEST_NDCG_METHOD__（__BEST_NDCG__）；选择遗憾最低的方法是 __BEST_REGRET_METHOD__（__BEST_REGRET__）。
- 在布局聚类配对 bootstrap 下，相对等权公式能稳定提高 NDCG@3 的主要比较模型有 __NDCG_SUPERIOR_COUNT__ 个，能稳定降低选择遗憾的有 __REGRET_SUPERIOR_COUNT__ 个；“稳定”指差值的 95% 区间不跨 0。

## 被测试的公式

对候选站位 $c$，定义总成本

$$
C(c)=w_m C_m(c)+w_s C_s(c)+w_f C_f(c),
\qquad w_m+w_s+w_f=1,\quad w_i\ge 0.
$$

程序内部用等价的效用 $U(c)=1-C(c)$ 排序，选择 $U(c)$ 最大的位置。

### 1. 当前移动成本

$$
C_m(c)=\frac{L(c)-L_{\min}}{L_{\max}-L_{\min}+\varepsilon}.
$$

$L(c)$ 使用问卷数据中的 `path_length_from_door`，即从门经按钮到站位的路径长度。同一场景内归一化后无量纲，越短越好。

### 2. 当前社交成本

$$
C_s(c)=1-\frac{d_{\min}(c)-d_{\min}^{\mathrm{scene}}}{d_{\max}^{\mathrm{scene}}-d_{\min}^{\mathrm{scene}}+\varepsilon}.
$$

$d_{\min}(c)$ 是候选位置到最近已有人位置的距离。无人在内或所有候选距离相同时，该项对所有候选都记为零成本，不人为制造差异。

### 3. 后续人流干扰成本

$$
C_f(c)=e(\Delta f)\,P_{\mathrm{pass}}(c),\qquad
e(\Delta f)=\min\left(1,\frac{|\Delta f|}{\Delta f_{\mathrm{ref}}}\right),
$$

$$
P_{\mathrm{pass}}(c)=\frac{1}{|Z_c|}\sum_{z\in Z_c}
\frac{\sigma_{dz}(c)}{\sigma_{dz}}.
$$

$Z_c$ 是机器人站定后仍可供后来乘客使用的空位集合；$\sigma_{dz}$ 是门到未来站位 $z$ 的最短路径数，$\sigma_{dz}(c)$ 是其中经过候选位置 $c$ 的路径数。该项明确假设后续至少存在潜在人流。当前乘客位置作为障碍，未来目的位置均匀分布，等长最短路径等概率；入口取门中心正前方最近的可通行格，偶数列时可有两个并列入口。问卷测试中的 $\Delta f_{\mathrm{ref}}=__FLOOR_REFERENCE__$ 由数据覆盖范围得到；部署时应由建筑地图/任务范围实时给出，而不是写死。

### 宫格通用性

公式中没有写死 9 个位置或 3×3 坐标。程序根据运行时的 `rows`、`cols` 和当前占用集合生成候选节点、门位置与路径图；前两项在当前候选集合内归一化，第三项在相应的 $r\times c$ 图上计算。因此同一表达式可直接用于方形或矩形宫格。当前问卷能够做实证检验的尺寸为 2×2、2×3、3×2 和 3×3；更大宫格在数学与程序上可计算，但其行为偏好仍需要新增问卷或现场数据验证。

## 评估方法

- 目标是每个场景中的问卷选择分布 `popularity_score`，不是逐行普通分类。
- 五折外层 GroupKFold 按空间布局分组，使成对的短/长行程版本永远位于同一折。
- 权重只在外层训练数据的内层分组验证中选择；测试折不参与选权重。
- 单项基线和“每次删除一项”的消融用于判断三项各自及组合的贡献。
- 所有数据驱动模型只接收最新公式的三个无量纲项，不加入按钮、角落、墙边等旧特征。
- 主比较模型与任务结构对齐：TOPSIS 是多准则决策基线；条件 Logit 直接拟合场景内选择分布；RankSVM 直接学习候选对的相对顺序；成对随机森林和成对 GBDT 提供非线性排序对比。随机排序使用精确期望，不依赖某一次随机抽样。
- 未把普通 Ridge/kNN/随机森林回归作为主要对比，因为它们把同一选择集中的候选行当作普通独立回归样本；未把 MLP/TabTransformer 作为主要对比，因为数据实际上只有 38 个独立空间布局，深度模型的参数规模与有效样本量不匹配。

### 指标选择

1. **NDCG@3（主排序指标，越大越好）**：以问卷得票率作为分级相关性，关注最终最可能被机器人考虑的前三个位置；当候选少于三个时取全部候选。它同时利用第一、第二、第三名信息，不把得票接近的候选武断地变成正负标签。
2. **选择遗憾（主决策指标，越小越好）**：

   $$
   R_s=\max_{c\in\mathcal C_s}y_s(c)-y_s(\hat c_s).
   $$

   它表示模型选中位置相对问卷最优位置损失了多少得票率。即使 Top-1 选错，只要两个位置得票很接近，惩罚也很小。
3. **得票差加权的成对准确率（次指标）**：判断任意两候选的预测先后是否与问卷一致，并用两者得票差加权；差异越明确的候选对权重越大。
4. **Top-1（次指标）**：保留直观的“是否命中第一名”，但不作为单一结论依据。Top-2 没有作为主指标，因为每个场景有 2--9 个候选，在两候选场景中 Top-2 必然等于 1，不具可比性。

预测分数并列时，指标按并列位置随机排列的期望值计算，不再用某一个公式项额外打破并列。95% 区间按 38 个空间布局进行 cluster bootstrap，成对的短/长行程问卷不会被错误地当作独立样本。

## 结果

__TABLE__

NDCG@3、选择遗憾、Top-1 和成对准确率的 bootstrap 95% 区间见 `model_comparison.csv`。逐场景结果见 `scenario_predictions.csv`，相对等权公式的配对差值与区间见 `paired_comparisons_vs_equal_formula.csv`，排序模型各折参数见 `ranking_model_parameters.csv`。

## 跨宫格尺寸泛化

留一宫格尺寸外测会把某一种尺寸的全部场景从训练数据中删除，再用其余宫格学习权重或模型，最后只在从未出现过的尺寸上测试。这比普通随机划分更直接地检验公式能否跨宫格使用。

__CROSS_GRID_TABLE__

完整公式、机器学习和消融结果见 `cross_grid_generalization.csv`，按测试场景数加权汇总的结果见 `cross_grid_summary.csv`；每个目标宫格完全留出时得到的训练侧权重见 `cross_grid_weights.csv`。

## 论文图

- `figures/figure_1_overall_comparison.png|pdf`：全部方法总体 NDCG@3 与选择遗憾，并带 bootstrap 95% 区间；
- `figures/figure_2_formula_ablation.png|pdf`：三项删除实验和单项基线；
- `figures/figure_3_within_grid_generalization.png|pdf`：各宫格内部对未见布局的泛化；
- `figures/figure_4_cross_grid_generalization.png|pdf`：某种宫格完全不参与训练时的跨尺寸外推；
- `figures/figure_5_weight_stability.png|pdf`：五折、全数据和跨宫格权重稳定性；
- `figures/figure_6_future_flow_maps.png|pdf`：后续人流项在不同矩形宫格上的无量纲分布。

## 参数应该怎样处理

三项必须先变成同方向、同范围的无量纲量，再谈相加。归一化之后可以直接相加，但这已经隐含了等权参数。更稳妥的做法是：

1. 论文主结果报告外层交叉验证性能，不用“全数据最优准确率”代替泛化性能；
2. 将等权公式作为无需问卷拟合的基线；
3. 将分组交叉验证学出的权重作为数据驱动版本，同时报告各折权重波动；
4. 若学得权重跨折变化很大，说明 76 个场景不足以稳定识别三个权重，此时保留等权或收集更多布局，而不是宣称某个精确小数是固定真值。

## 解释边界

问卷没有直接询问“后续人流经过概率”，因此本结果只能检验这一结构假设与站位偏好的吻合程度，不能单凭该数据证明人流干扰是因果机制。所有对比方法使用完全相同的三个最新公式项，比较的是线性加权与不同数据驱动映射能力，而不是额外信息带来的优势。
"""
    replacements = {
        "__DATA_PATH__": str(data_path),
        "__ROWS__": str(int(audit["rows"])),
        "__SCENARIOS__": str(int(audit["scenarios"])),
        "__GEOMETRY_GROUPS__": str(int(audit["geometry_groups"])),
        "__GRID_COUNTS__": "、".join(
            f"{grid}：{count}"
            for grid, count in audit["grid_scenario_counts"].items()
        ),
        "__NDCG_DELTA__": f"{ndcg_delta:+.3f}",
        "__REGRET_DELTA__": f"{regret_delta:+.3f}",
        "__BEST_NDCG_METHOD__": str(best_ndcg_row["method"]),
        "__BEST_NDCG__": f"{best_ndcg_row['ndcg_at_3']:.3f}",
        "__BEST_REGRET_METHOD__": str(best_regret_row["method"]),
        "__BEST_REGRET__": f"{best_regret_row['mean_popularity_regret']:.3f}",
        "__NDCG_SUPERIOR_COUNT__": str(ndcg_superiority_count),
        "__REGRET_SUPERIOR_COUNT__": str(regret_superiority_count),
        "__MEAN_WEIGHTS__": ", ".join(f"{value:.3f}" for value in average_fold_weights),
        "__GLOBAL_WEIGHTS__": ", ".join(f"{value:.3f}" for value in global_weights),
        "__FLOOR_REFERENCE__": f"{audit['floor_reference']:.0f}",
        "__TABLE__": table,
        "__CROSS_GRID_TABLE__": cross_grid_table,
    }
    for placeholder, value in replacements.items():
        report = report.replace(placeholder, value)
    output_path.write_text(report, encoding="utf-8")


def main() -> None:
    args = parse_args()
    frame, audit = load_and_engineer(args.data, args.grid_size)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    all_scenario_records = []
    comparison_rows = []
    ranking_parameter_frames = []

    def add_records(
        records: pd.DataFrame, category: str, seed_offset: int
    ) -> pd.Series:
        all_scenario_records.append(records)
        summary = summarize_records(
            records, category, args.bootstrap, RANDOM_SEED + seed_offset
        )
        comparison_rows.append(summary)
        return pd.Series(summary)

    def add_method(
        method: str, category: str, scores: pd.Series, seed_offset: int
    ) -> pd.Series:
        return add_records(
            scenario_records(frame, scores, method), category, seed_offset
        )

    add_records(
        random_expected_records(frame, "Random ranking (expected)"),
        "Chance baseline",
        0,
    )

    add_method(
        "Only accessibility", "Single-term baseline", frame["accessibility_utility"], 1
    )
    add_method("Only social distance", "Single-term baseline", frame["social_utility"], 2)
    add_method("Only future flow", "Single-term baseline", frame["flow_utility"], 3)
    add_method(
        "Ablation: without accessibility",
        "Leave-one-term-out ablation",
        score_from_weights(frame, (0.0, 0.5, 0.5)),
        31,
    )
    add_method(
        "Ablation: without social",
        "Leave-one-term-out ablation",
        score_from_weights(frame, (0.5, 0.0, 0.5)),
        32,
    )
    add_method(
        "Ablation: without future flow",
        "Leave-one-term-out ablation",
        score_from_weights(frame, (0.5, 0.5, 0.0)),
        33,
    )

    equal_weights = (1.0 / 3.0, 1.0 / 3.0, 1.0 / 3.0)
    equal_metrics = add_method(
        "Formula: equal weights",
        "Three-term formula",
        score_from_weights(frame, equal_weights),
        4,
    )

    weight_candidates = simplex_weights(args.weight_step)
    learned_scores, fold_weights = cross_validated_formula(
        frame, weight_candidates, args.folds
    )
    learned_metrics = add_method(
        "Formula: nested-CV weights",
        "Three-term formula",
        learned_scores,
        5,
    )
    global_weights, global_ndcg_at_3, global_regret = choose_weights(
        frame, weight_candidates, inner_folds=args.folds
    )

    add_method(
        "TOPSIS: equal criteria weights",
        "MCDM comparison",
        topsis_scores(frame),
        6,
    )

    for seed_offset, (method_name, method_key) in enumerate(
        [
            ("Conditional logit", "conditional_logit"),
            ("RankSVM", "rank_svm"),
        ],
        start=10,
    ):
        ranker_scores, parameters = cross_validated_linear_ranker(
            frame, method_key, args.folds
        )
        parameters["display_name"] = method_name
        ranking_parameter_frames.append(parameters)
        add_method(
            method_name,
            "Task-aligned ranking model",
            ranker_scores,
            seed_offset,
        )

    for seed_offset, (method_name, method_key) in enumerate(
        [
            ("Pairwise random forest", "random_forest"),
            ("Pairwise GBDT", "gbdt"),
        ],
        start=20,
    ):
        add_method(
            method_name,
            "Task-aligned ranking model",
            cross_validated_pairwise_ensemble(frame, method_key, args.folds),
            seed_offset,
        )

    cross_grid_generalization, cross_grid_weights = leave_one_grid_size_out(
        frame, weight_candidates, args.bootstrap
    )
    cross_grid_summary = aggregate_cross_grid_results(cross_grid_generalization)

    comparison = pd.DataFrame(comparison_rows).sort_values(
        ["ndcg_at_3", "mean_popularity_regret"], ascending=[False, True]
    )
    predictions = pd.concat(all_scenario_records, ignore_index=True)
    paired_comparisons = paired_comparisons_against_reference(
        predictions, "Formula: equal weights", args.bootstrap
    )
    ranking_parameters = (
        pd.concat(ranking_parameter_frames, ignore_index=True)
        if ranking_parameter_frames
        else pd.DataFrame()
    )
    method_categories = comparison.set_index("method")["category"].to_dict()
    subgroup_rows = []
    for dimension in ("grid_size", "floor_difference"):
        for (method, subgroup), group in predictions.groupby(["method", dimension]):
            subgroup_rows.append(
                {
                    "category": method_categories[method],
                    "method": method,
                    "dimension": dimension,
                    "subgroup": subgroup,
                    "top1_accuracy": group["top1"].mean(),
                    "ndcg_at_3": group["ndcg_at_3"].mean(),
                    "mean_popularity_regret": group["popularity_regret"].mean(),
                    "weighted_pairwise_accuracy": group[
                        "weighted_pairwise_accuracy"
                    ].mean(),
                    "mean_selected_popularity": group[
                        "selected_popularity"
                    ].mean(),
                    "n_scenarios": len(group),
                }
            )
    subgroup_comparison = pd.DataFrame(subgroup_rows).sort_values(
        ["dimension", "subgroup", "ndcg_at_3", "mean_popularity_regret"],
        ascending=[True, True, False, True],
    )
    candidate_terms = frame[
        [
            "scenario_id",
            "option_pos",
            "geometry_group",
            "survey_share",
            "accessibility_utility",
            "social_utility",
            "flow_pass_probability",
            "ride_exposure",
            "flow_cost",
            "flow_utility",
        ]
    ].copy()

    comparison.to_csv(args.output_dir / "model_comparison.csv", index=False)
    predictions.to_csv(args.output_dir / "scenario_predictions.csv", index=False)
    paired_comparisons.to_csv(
        args.output_dir / "paired_comparisons_vs_equal_formula.csv", index=False
    )
    ranking_parameters.to_csv(
        args.output_dir / "ranking_model_parameters.csv", index=False
    )
    fold_weights.to_csv(args.output_dir / "fold_weights.csv", index=False)
    subgroup_comparison.to_csv(args.output_dir / "subgroup_comparison.csv", index=False)
    cross_grid_generalization.to_csv(
        args.output_dir / "cross_grid_generalization.csv", index=False
    )
    cross_grid_weights.to_csv(args.output_dir / "cross_grid_weights.csv", index=False)
    cross_grid_summary.to_csv(args.output_dir / "cross_grid_summary.csv", index=False)
    candidate_terms.to_csv(args.output_dir / "candidate_terms.csv", index=False)
    pd.DataFrame(
        [
            {
                "weight_accessibility": global_weights[0],
                "weight_social": global_weights[1],
                "weight_future_flow": global_weights[2],
                "training_ndcg_at_3": global_ndcg_at_3,
                "training_popularity_regret": global_regret,
                "warning": "Fit on all data; use as deployment candidate, not test performance.",
            }
        ]
    ).to_csv(args.output_dir / "deployment_weight_candidate.csv", index=False)
    create_all_figures(
        frame,
        comparison,
        subgroup_comparison,
        cross_grid_generalization,
        fold_weights,
        cross_grid_weights,
        global_weights,
        args.output_dir,
        args.figure_dpi,
    )
    write_report(
        args.output_dir / "REPORT.md",
        args.data,
        audit,
        comparison,
        fold_weights,
        global_weights,
        equal_metrics,
        learned_metrics,
        cross_grid_generalization,
        paired_comparisons,
    )

    print("\nData audit")
    for key, value in audit.items():
        print(f"  {key}: {value}")
    print("\nCross-validated ranking results")
    print(
        comparison[
            [
                "method",
                "ndcg_at_3",
                "mean_popularity_regret",
                "weighted_pairwise_accuracy",
                "top1_accuracy",
            ]
        ].to_string(index=False)
    )
    print("\nOuter-fold weights")
    print(fold_weights.to_string(index=False))
    if not cross_grid_generalization.empty:
        print("\nLeave-one-grid-size-out formula results")
        print(
            cross_grid_generalization[
                cross_grid_generalization["method"].isin(
                    [
                        "Formula: equal weights",
                        "Formula: weights learned on other grids",
                    ]
                )
            ][
                [
                    "held_out_grid",
                    "method",
                    "ndcg_at_3",
                    "mean_popularity_regret",
                    "top1_accuracy",
                ]
            ].to_string(index=False)
        )
    print(
        "\nAll-data deployment weight candidate "
        f"(accessibility, social, future flow): {global_weights}"
    )
    print(f"Results written to: {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
