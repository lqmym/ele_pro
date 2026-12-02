#!/usr/bin/env python3
"""Search the dimensionless direction-conflict strength in the queue formula.

The script consumes the already frozen multi-origin counterfactual dataset.  It
does not rerun or alter the physical simulator.  For each rho, weights are fit
on development scenes; rho is selected on validation scenes; the selected rho
is then frozen, weights are refit on development+validation, and the independent
test split is opened once for the final comparison.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

import matplotlib
import numpy as np
import pandas as pd

import simulate_integrated_elevator_benchmark as sim

matplotlib.use("Agg")
import matplotlib.pyplot as plt


SEED = 20260916
EPS = 1e-12
TERM_COLUMNS = (
    "formula_movement_cost",
    "formula_occupancy_cost",
    "directional_access_cost",
)
RHO_GRID = tuple(
    sorted(
        set(
            [0.0, 0.05, 0.10]
            + [round(value, 2) for value in np.arange(0.20, 2.01, 0.10)]
            + [2.5, 3.0, 4.0, 5.0, 7.5, 10.0]
        )
    )
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--counterfactuals",
        type=Path,
        default=Path("multifloor_learning_gap_results_v1/queue_counterfactuals.csv"),
    )
    parser.add_argument(
        "--reference-selections",
        type=Path,
        default=Path("multifloor_learning_gap_results_v1/test_selected_rows.csv"),
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("direction_penalty_search_results_v1"),
    )
    parser.add_argument("--bootstrap", type=int, default=10000)
    return parser.parse_args()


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


def add_direction_components(frame: pd.DataFrame) -> pd.DataFrame:
    output = frame.copy()
    ranks = {floor: sim.floor_rank(int(floor)) for floor in sim.FLOOR_LEVELS}
    bottom_rank = min(ranks.values())
    top_rank = max(ranks.values())
    origin_rank = output.origin_floor.map(ranks).to_numpy(dtype=float)
    car_rank = output.car_floor_rank_norm.to_numpy(dtype=float) * (
        len(sim.FLOOR_LEVELS) - 1
    )
    maximum_gap = np.maximum(origin_rank - bottom_rank, top_rank - origin_rank)
    output["normalized_floor_gap"] = np.abs(car_rank - origin_rank) / maximum_gap
    output["direction_conflict"] = (
        (output.correct_approach_side.to_numpy(dtype=int) == 0)
        | (
            (output.car_direction.to_numpy(dtype=int) != 0)
            & (
                output.car_direction.to_numpy(dtype=int)
                != output.robot_direction.to_numpy(dtype=int)
            )
        )
    ).astype(int)
    reconstructed = (
        output.normalized_floor_gap + output.direction_conflict
    ) / 2.0
    maximum_error = float(
        np.max(np.abs(reconstructed - output.formula_context_cost))
    )
    if maximum_error > 1e-9:
        raise RuntimeError(
            f"rho=1 reconstruction disagrees with simulator by {maximum_error}"
        )
    return output


def with_rho(frame: pd.DataFrame, rho: float) -> pd.DataFrame:
    output = frame.copy()
    output["directional_access_cost"] = (
        output.normalized_floor_gap + rho * output.direction_conflict
    ) / (1.0 + rho)
    return output


def choose(
    frame: pd.DataFrame,
    weights: tuple[float, float, float],
    method_key: str = "formula",
    method: str = "formula",
) -> pd.DataFrame:
    scored = frame.copy()
    scored["_score"] = scored[list(TERM_COLUMNS)].to_numpy(dtype=float) @ np.asarray(
        weights, dtype=float
    )
    selected = []
    for _, group in scored.groupby("scenario_id", sort=False):
        scores = group._score.to_numpy(dtype=float)
        optimum = scores.min()
        tied = np.flatnonzero(
            np.isclose(scores, optimum, atol=1e-10, rtol=1e-10)
        )
        rng = np.random.default_rng(int(group.scenario_seed.iloc[0]) + 32452843)
        selected.append(group.iloc[int(tied[int(rng.integers(0, len(tied)))])])
    result = pd.DataFrame(selected).reset_index(drop=True)
    oracle = frame.groupby("scenario_id").realized_total_trip_time.min()
    result["oracle_trip_time"] = result.scenario_id.map(oracle)
    result["trip_time_regret"] = (
        result.realized_total_trip_time - result.oracle_trip_time
    )
    result["oracle_choice"] = result.trip_time_regret <= 1e-10
    result["method_key"] = method_key
    result["method"] = method
    return result


def evaluate_weights(
    frame: pd.DataFrame, rho: float, weights: tuple[float, float, float]
) -> dict[str, float]:
    selected = choose(with_rho(frame, rho), weights)
    return {
        "mean_total_trip_time": float(selected.realized_total_trip_time.mean()),
        "mean_regret": float(selected.trip_time_regret.mean()),
        "oracle_choice_accuracy": float(selected.oracle_choice.mean()),
    }


def best_weights(
    frame: pd.DataFrame, rho: float
) -> tuple[tuple[float, float, float], pd.DataFrame]:
    rows = []
    rho_frame = with_rho(frame, rho).sort_values(
        ["scenario_id", "candidate_elevator"]
    )
    group_sizes = rho_frame.groupby("scenario_id", sort=False).size()
    if not group_sizes.eq(3).all():
        raise RuntimeError("Every scenario must contain exactly three candidates")
    scenario_count = len(group_sizes)
    terms = rho_frame[list(TERM_COLUMNS)].to_numpy(dtype=float).reshape(
        scenario_count, 3, len(TERM_COLUMNS)
    )
    outcomes = rho_frame.realized_total_trip_time.to_numpy(dtype=float).reshape(
        scenario_count, 3
    )
    oracle = outcomes.min(axis=1)
    seeds = rho_frame.groupby("scenario_id", sort=False).scenario_seed.first()
    # Reproduce the benchmark's exact seeded tie-breaking for every possible
    # tie count without looping over scenarios for every weight vector.
    tie_pick = {
        count: np.asarray(
            [
                np.random.default_rng(int(seed) + 32452843).integers(0, count)
                for seed in seeds
            ],
            dtype=int,
        )
        for count in (1, 2, 3)
    }
    for weights in weight_grid():
        scores = terms @ np.asarray(weights, dtype=float)
        tied = np.isclose(
            scores, scores.min(axis=1, keepdims=True), atol=1e-10, rtol=1e-10
        )
        tie_counts = tied.sum(axis=1)
        desired = np.zeros(scenario_count, dtype=int)
        for count in (1, 2, 3):
            mask = tie_counts == count
            desired[mask] = tie_pick[count][mask]
        tied_order = np.cumsum(tied, axis=1) - 1
        choices = np.argmax(tied & (tied_order == desired[:, None]), axis=1)
        selected_time = outcomes[np.arange(scenario_count), choices]
        regret = selected_time - oracle
        rows.append(
            {
                "rho": rho,
                "w_movement": weights[0],
                "w_occupancy": weights[1],
                "w_directional_access": weights[2],
                "mean_total_trip_time": selected_time.mean(),
                "mean_regret": regret.mean(),
                "oracle_choice_accuracy": np.mean(regret <= 1e-10),
            }
        )
    table = pd.DataFrame(rows).sort_values(
        [
            "mean_total_trip_time",
            "mean_regret",
            "w_movement",
            "w_occupancy",
        ]
    )
    best = table.iloc[0]
    return (
        (
            float(best.w_movement),
            float(best.w_occupancy),
            float(best.w_directional_access),
        ),
        table,
    )


def search_rho(
    development: pd.DataFrame, validation: pd.DataFrame
) -> tuple[float, tuple[float, float, float], pd.DataFrame, pd.DataFrame]:
    search_rows = []
    all_weight_rows = []
    development_best: dict[float, tuple[float, float, float]] = {}
    for rho in RHO_GRID:
        weights, table = best_weights(development, rho)
        development_best[rho] = weights
        all_weight_rows.append(table)
        dev_metrics = evaluate_weights(development, rho, weights)
        validation_metrics = evaluate_weights(validation, rho, weights)
        search_rows.append(
            {
                "rho": rho,
                "w_movement_development": weights[0],
                "w_occupancy_development": weights[1],
                "w_directional_access_development": weights[2],
                "development_mean_trip_time": dev_metrics["mean_total_trip_time"],
                "validation_mean_trip_time": validation_metrics[
                    "mean_total_trip_time"
                ],
                "validation_mean_regret": validation_metrics["mean_regret"],
                "validation_oracle_choice_accuracy": validation_metrics[
                    "oracle_choice_accuracy"
                ],
            }
        )
    search = pd.DataFrame(search_rows).sort_values(
        ["validation_mean_trip_time", "validation_mean_regret", "rho"]
    )
    selected_rho = float(search.iloc[0].rho)
    return (
        selected_rho,
        development_best[selected_rho],
        search.sort_values("rho"),
        pd.concat(all_weight_rows, ignore_index=True),
    )


def paired_bootstrap(
    first: pd.DataFrame,
    second: pd.DataFrame,
    replicates: int,
    seed: int,
) -> dict[str, float]:
    first_values = first.set_index("scenario_id").realized_total_trip_time
    second_values = second.set_index("scenario_id").loc[
        first_values.index
    ].realized_total_trip_time
    delta = (first_values - second_values).to_numpy(dtype=float)
    rng = np.random.default_rng(seed)
    indices = rng.integers(0, len(delta), size=(replicates, len(delta)))
    estimates = delta[indices].mean(axis=1)
    return {
        "mean_delta_seconds": float(delta.mean()),
        "ci_low": float(np.quantile(estimates, 0.025)),
        "ci_high": float(np.quantile(estimates, 0.975)),
    }


def summarize(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for key, group in frame.groupby("method_key", sort=False):
        oracle_choice = group.oracle_choice.astype(str).map(
            {"True": 1.0, "False": 0.0, "1.0": 1.0, "0.0": 0.0}
        )
        rows.append(
            {
                "method_key": key,
                "method": group.method.iloc[0],
                "mean_total_trip_time": group.realized_total_trip_time.mean(),
                "p95_total_trip_time": group.realized_total_trip_time.quantile(0.95),
                "mean_oracle_regret": group.trip_time_regret.mean(),
                "oracle_choice_accuracy": oracle_choice.mean(),
                "test_scenarios": group.scenario_id.nunique(),
            }
        )
    return pd.DataFrame(rows).sort_values("mean_total_trip_time")


def make_plots(
    output_dir: Path,
    search: pd.DataFrame,
    summary: pd.DataFrame,
    selected_rho: float,
) -> None:
    figures = output_dir / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(9.0, 5.3))
    ax.plot(
        search.rho,
        search.development_mean_trip_time,
        marker="o",
        markersize=4,
        label="Development (weights fitted here)",
        color="#0072B2",
    )
    ax.plot(
        search.rho,
        search.validation_mean_trip_time,
        marker="s",
        markersize=4,
        label="Validation (rho selected here)",
        color="#D55E00",
    )
    ax.axvline(1.0, linestyle="--", color="#777777", label="Current rho=1")
    ax.axvline(
        selected_rho,
        linestyle=":",
        color="#009E73",
        label=f"Selected rho={selected_rho:g}",
    )
    ax.set_xscale("symlog", linthresh=0.1)
    ax.set_xlabel(r"Direction-conflict strength $\rho_D$")
    ax.set_ylabel("Mean total trip time (s)")
    ax.set_title("Direction penalty selected without using the test set")
    ax.grid(alpha=0.25)
    ax.legend()
    fig.savefig(figures / "figure_1_direction_penalty_search.png", dpi=220, bbox_inches="tight")
    fig.savefig(figures / "figure_1_direction_penalty_search.pdf", bbox_inches="tight")
    plt.close(fig)

    desired = [
        "oracle",
        "best_learning_observable",
        "tuned_direction",
        "current_rho_1",
        "no_direction",
        "random",
    ]
    local = summary[summary.method_key.isin(desired)].copy()
    order = {key: index for index, key in enumerate(desired)}
    local["_order"] = local.method_key.map(order)
    local = local.sort_values("_order")
    colors = {
        "oracle": "#000000",
        "best_learning_observable": "#D55E00",
        "tuned_direction": "#0072B2",
        "current_rho_1": "#56B4E9",
        "no_direction": "#CC79A7",
        "random": "#777777",
    }
    fig, ax = plt.subplots(figsize=(10, 6.0))
    bars = ax.barh(
        local.method,
        local.mean_total_trip_time,
        color=[colors[key] for key in local.method_key],
    )
    ax.invert_yaxis()
    ax.set_xlabel("Mean total trip time on independent test (s)")
    ax.set_title("Effect of tuning the direction-conflict strength")
    ax.grid(axis="x", alpha=0.25)
    for bar, value in zip(bars, local.mean_total_trip_time):
        ax.text(value + 0.25, bar.get_y() + bar.get_height() / 2, f"{value:.2f}", va="center")
    fig.savefig(figures / "figure_2_test_comparison.png", dpi=220, bbox_inches="tight")
    fig.savefig(figures / "figure_2_test_comparison.pdf", bbox_inches="tight")
    plt.close(fig)


def markdown_table(frame: pd.DataFrame, columns: list[str]) -> str:
    local = frame[columns].copy()
    for column in local.columns:
        if pd.api.types.is_float_dtype(local[column]):
            local[column] = local[column].map(lambda value: f"{value:.3f}")
    return local.to_markdown(index=False)


def write_report(
    output_dir: Path,
    selected_rho: float,
    selected_weights: tuple[float, float, float],
    current_weights: tuple[float, float, float],
    summary: pd.DataFrame,
    tuned_vs_current: dict[str, float],
    no_direction_vs_current: dict[str, float],
    tuned_vs_learning: dict[str, float],
    search: pd.DataFrame,
) -> None:
    tuned_time = float(
        summary[summary.method_key == "tuned_direction"].mean_total_trip_time.iloc[0]
    )
    current_time = float(
        summary[summary.method_key == "current_rho_1"].mean_total_trip_time.iloc[0]
    )
    learning_time = float(
        summary[
            summary.method_key == "best_learning_observable"
        ].mean_total_trip_time.iloc[0]
    )
    no_direction_time = float(
        summary[summary.method_key == "no_direction"].mean_total_trip_time.iloc[0]
    )
    report = rf"""# 排队方向冲突强度搜索报告

## 搜索公式

本实验把排队接入项写成

$$
\phi_A^Q(c;\rho_D)=
\frac{{\Delta f(c)+\rho_D\Delta f_{{\max}} I_Q(c)}}
{{(1+\rho_D)\Delta f_{{\max}}}}
=
\frac{{\delta_Q(c)+\rho_D I_Q(c)}}{{1+\rho_D}}.
$$

其中 $I_Q\in\{{0,1\}}$ 只是冲突指示量，$\rho_D$ 才是方向冲突相对于最大楼层差的强度。当前公式对应 $\rho_D=1$。原实现中的 $\delta_Q=\Delta f/\Delta f_{{\max}}$ 已经使用最大楼层差作为分母，因此本次真正需要搜索的是 $\rho_D$，不是重复修改归一化。

## 无测试泄漏的选择过程

1. 对每个 $\rho_D$，只在352个开发场景上搜索三项权重，且每项权重不小于0.10。
2. 用88个验证场景选择 $\rho_D$。
3. 固定 $\rho_D$ 后，用开发+验证的440场重新搜索三项权重。
4. 最后只在220个独立测试场景上评估一次。

验证集选择得到

$$
\boxed{{\rho_D={selected_rho:g}}},
$$

重新拟合后的三项权重为

$$
\boxed{{\boldsymbol w_Q=({selected_weights[0]:.3f},\,{selected_weights[1]:.3f},\,{selected_weights[2]:.3f})}}.
$$

当前 $\rho_D=1$ 在相同440场上重新搜索得到的权重为

$$
\boldsymbol w_{{Q,\rho=1}}=({current_weights[0]:.3f},\,{current_weights[1]:.3f},\,{current_weights[2]:.3f}).
$$

## 独立测试结果

{markdown_table(summary, ['method', 'mean_total_trip_time', 'p95_total_trip_time', 'mean_oracle_regret', 'oracle_choice_accuracy'])}

方向强度优化后的公式为 **{tuned_time:.3f} s**，当前 $\rho_D=1$ 公式为 **{current_time:.3f} s**。逐场配对差值“新公式减当前公式”为 **{tuned_vs_current['mean_delta_seconds']:+.3f} s**，95% bootstrap区间为 **[{tuned_vs_current['ci_low']:.3f}, {tuned_vs_current['ci_high']:.3f}] s**。

完全删除方向惩罚（$\rho_D=0$）时为 **{no_direction_time:.3f} s**，相对当前公式增加 **{no_direction_vs_current['mean_delta_seconds']:.3f} s**，95%区间为 **[{no_direction_vs_current['ci_low']:.3f}, {no_direction_vs_current['ci_high']:.3f}] s**。这用于判断方向信息本身是否必要。

验证集预选的完整可观察特征学习模型为 **{learning_time:.3f} s**。新公式减学习模型的配对差值为 **{tuned_vs_learning['mean_delta_seconds']:+.3f} s**，95%区间为 **[{tuned_vs_learning['ci_low']:.3f}, {tuned_vs_learning['ci_high']:.3f}] s**。

![方向强度搜索](figures/figure_1_direction_penalty_search.png)

![独立测试比较](figures/figure_2_test_comparison.png)

## 解释限制

- 将分母改为最大楼层差主要完成量纲归一化；它不会单独改变接入项内三部电梯的排序。
- 能够改变决策的是 $\rho_D$，因为它改变了楼层差和方向冲突之间的相对比例。
- 搜索目标仍是机器人总耗时。如果方向兼容还承担人类可理解性或礼让约束，应将其作为约束或第二评价目标，而不能只凭耗时权重解释。

## 文件

- `rho_search.csv`：逐个方向强度的开发/验证结果。
- `all_development_weight_search.csv`：全部方向强度与权重组合。
- `test_selected_rows.csv`：最终各方法逐场选择。
- `test_summary.csv`：独立测试汇总。
- `paired_comparisons.json`：关键配对bootstrap结果。
"""
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    frame = add_direction_components(pd.read_csv(args.counterfactuals))
    development = frame[frame.split == "development"].copy()
    validation = frame[frame.split == "validation"].copy()
    combined = frame[frame.split.isin(["development", "validation"])].copy()
    test = frame[frame.split == "test"].copy()

    selected_rho, _, rho_search, all_weight_search = search_rho(
        development, validation
    )
    selected_weights, _ = best_weights(combined, selected_rho)
    current_weights, _ = best_weights(combined, 1.0)
    no_direction_weights, _ = best_weights(combined, 0.0)

    tuned = choose(
        with_rho(test, selected_rho),
        selected_weights,
        "tuned_direction",
        rf"Tuned formula ($\rho_D={selected_rho:g}$)",
    )
    current = choose(
        with_rho(test, 1.0),
        current_weights,
        "current_rho_1",
        r"Current formula ($\rho_D=1$)",
    )
    no_direction = choose(
        with_rho(test, 0.0),
        no_direction_weights,
        "no_direction",
        r"Ablation: no direction penalty ($\rho_D=0$)",
    )

    references = pd.read_csv(args.reference_selections)
    reference_keys = {
        "random_forest_observable": "best_learning_observable",
        "random": "random",
        "oracle": "oracle",
    }
    selected_references = references[
        references.method_key.isin(reference_keys)
    ].copy()
    selected_references["method_key"] = selected_references.method_key.map(
        reference_keys
    )
    selected_references.loc[
        selected_references.method_key == "best_learning_observable", "method"
    ] = "Random Forest (full observable; validation-selected)"
    all_selected = pd.concat(
        [tuned, current, no_direction, selected_references],
        ignore_index=True,
        sort=False,
    )
    summary = summarize(all_selected)
    learning = all_selected[
        all_selected.method_key == "best_learning_observable"
    ]
    tuned_vs_current = paired_bootstrap(
        tuned, current, args.bootstrap, SEED + 100
    )
    no_direction_vs_current = paired_bootstrap(
        no_direction, current, args.bootstrap, SEED + 150
    )
    tuned_vs_learning = paired_bootstrap(
        tuned, learning, args.bootstrap, SEED + 200
    )

    rho_search.to_csv(args.output_dir / "rho_search.csv", index=False)
    all_weight_search.to_csv(
        args.output_dir / "all_development_weight_search.csv", index=False
    )
    all_selected.to_csv(args.output_dir / "test_selected_rows.csv", index=False)
    summary.to_csv(args.output_dir / "test_summary.csv", index=False)
    (args.output_dir / "selected_parameters.json").write_text(
        json.dumps(
            {
                "selected_rho": selected_rho,
                "selected_weights": selected_weights,
                "current_rho_1_weights": current_weights,
                "no_direction_weights": no_direction_weights,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    (args.output_dir / "paired_comparisons.json").write_text(
        json.dumps(
            {
                "tuned_minus_current": tuned_vs_current,
                "no_direction_minus_current": no_direction_vs_current,
                "tuned_minus_validation_selected_learning": tuned_vs_learning,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    make_plots(args.output_dir, rho_search, summary, selected_rho)
    write_report(
        args.output_dir,
        selected_rho,
        selected_weights,
        current_weights,
        summary,
        tuned_vs_current,
        no_direction_vs_current,
        tuned_vs_learning,
        rho_search,
    )
    print(rho_search.sort_values("validation_mean_trip_time").head(10).to_string(index=False))
    print(summary.to_string(index=False))
    print(f"report: {args.output_dir / 'REPORT.md'}")


if __name__ == "__main__":
    main()
