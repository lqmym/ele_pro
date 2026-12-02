#!/usr/bin/env python3
"""Compare the independently generated 220- and 350-scene queue studies."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


CORE_METHODS = ["ours_three_term", "rf_terms", "rf_observable"]
METHOD_LABELS = {
    "ours_three_term": "Ours: unified three-term",
    "rf_terms": "RF: three terms",
    "rf_observable": "RF: observables",
    "random_50": "Random (50-seed mean)",
    "oracle": "Full-information oracle",
}
COLORS = {
    "ours_three_term": "#0072B2",
    "rf_terms": "#009E73",
    "rf_observable": "#D55E00",
    "random_50": "#999999",
    "oracle": "#CC79A7",
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--study-220", type=Path, default=Path("queue_canonical_generalization_220_v1")
    )
    parser.add_argument(
        "--study-350", type=Path, default=Path("queue_canonical_generalization_350_v1")
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("queue_canonical_generalization_220_350_comparison"),
    )
    return parser.parse_args()


def load_study(path: Path, study_size: int, training_pool: int) -> tuple[pd.DataFrame, ...]:
    summary = pd.read_csv(path / "queue_scope_summary.csv")
    pairs = pd.read_csv(path / "queue_paired_comparisons.csv")
    weights = pd.read_csv(path / "queue_weight_replicates.csv")
    layouts = pd.read_csv(path / "queue_layout_summary.csv")
    for frame in (summary, pairs, weights, layouts):
        frame.insert(0, "study_scenarios", study_size)
        frame.insert(1, "canonical_training_pool", training_pool)
    summary["absolute_training_scenarios"] = (
        summary.training_fraction * training_pool
    ).round().astype(int)
    pairs["absolute_training_scenarios"] = (
        pairs.training_fraction * training_pool
    ).round().astype(int)
    weights["absolute_training_scenarios"] = (
        weights.training_fraction * training_pool
    ).round().astype(int)
    return summary, pairs, weights, layouts


def save_curves(output_dir: Path, summary: pd.DataFrame) -> None:
    figures = output_dir / "figures"
    figures.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.2), sharey=False)
    for ax, scope, title in zip(
        axes,
        ["same_layout", "unseen_layouts"],
        ["Held-out canonical layout", "Eight unseen layouts"],
    ):
        local = summary[
            summary.test_scope.eq(scope) & summary.method_key.isin(CORE_METHODS)
        ]
        for (study_size, method), group in local.groupby(
            ["study_scenarios", "method_key"]
        ):
            group = group.sort_values("absolute_training_scenarios")
            mean = group.mean_total_trip_time_mean.to_numpy()
            low = group.mean_total_trip_time_ci_low.to_numpy()
            high = group.mean_total_trip_time_ci_high.to_numpy()
            ax.errorbar(
                group.absolute_training_scenarios,
                mean,
                yerr=[mean - low, high - mean],
                marker="o" if study_size == 220 else "s",
                linestyle="-" if study_size == 220 else "--",
                linewidth=1.9,
                capsize=3,
                color=COLORS[method],
                label=f"{METHOD_LABELS[method]} ({study_size})",
            )
        ax.set_xlabel("Absolute training scenarios")
        ax.set_ylabel("Mean trip time (s)")
        ax.set_title(title)
        ax.grid(alpha=0.25)
    handles, labels = axes[1].get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", ncol=3, frameon=False)
    fig.tight_layout(rect=(0, 0.16, 1, 1))
    fig.savefig(figures / "figure_1_training_size_curves.png", dpi=300)
    fig.savefig(figures / "figure_1_training_size_curves.pdf")
    plt.close(fig)

    full = summary[np.isclose(summary.training_fraction, 1.0)].copy()
    fig, axes = plt.subplots(2, 2, figsize=(12.5, 9.0), sharey=False)
    methods = ["ours_three_term", "rf_terms", "rf_observable", "random_50", "oracle"]
    for ax, (study_size, scope) in zip(
        axes.flat,
        [(220, "same_layout"), (220, "unseen_layouts"),
         (350, "same_layout"), (350, "unseen_layouts")],
    ):
        local = full[
            full.study_scenarios.eq(study_size) & full.test_scope.eq(scope)
        ].set_index("method_key").loc[methods]
        x = np.arange(len(methods))
        mean = local.mean_total_trip_time_mean.to_numpy()
        low = local.mean_total_trip_time_ci_low.to_numpy()
        high = local.mean_total_trip_time_ci_high.to_numpy()
        ax.bar(
            x,
            mean,
            color=[COLORS[key] for key in methods],
            yerr=[mean - low, high - mean],
            capsize=3,
        )
        ax.set_xticks(x, ["Ours", "RF terms", "RF obs.", "Random", "Oracle"], rotation=15)
        scope_label = "canonical" if scope == "same_layout" else "unseen"
        ax.set_title(f"{study_size} scenes: {scope_label}")
        ax.set_ylabel("Mean trip time (s)")
        ax.grid(axis="y", alpha=0.25)
    fig.tight_layout()
    fig.savefig(figures / "figure_2_full_training_comparison.png", dpi=300)
    fig.savefig(figures / "figure_2_full_training_comparison.pdf")
    plt.close(fig)


def markdown_table(frame: pd.DataFrame, columns: list[str]) -> str:
    return frame[columns].to_markdown(index=False, floatfmt=".3f")


def paired_sentence(row: pd.Series, baseline: str) -> str:
    delta = float(row.mean_delta_seconds)
    low = float(row.ci_low)
    high = float(row.ci_high)
    if low > 0:
        verdict = "Ours显著更快"
    elif high < 0:
        verdict = "Ours显著更慢"
    else:
        verdict = "差异不显著"
    return (
        f"相对{baseline}的Ours有利差值为{delta:.2f} s，"
        f"95% CI [{low:.2f}, {high:.2f}]，{verdict}"
    )


def write_report(output_dir: Path, summary: pd.DataFrame, pairs: pd.DataFrame) -> None:
    core = summary[summary.method_key.isin(CORE_METHODS)].copy()
    full = summary[np.isclose(summary.training_fraction, 1.0)].copy()
    pair_full = pairs[np.isclose(pairs.training_fraction, 1.0)].copy()
    lines = []
    for study_size in (220, 350):
        for scope in ("same_layout", "unseen_layouts"):
            scope_name = "同布局" if scope == "same_layout" else "未见布局"
            local = pair_full[
                pair_full.study_scenarios.eq(study_size)
                & pair_full.test_scope.eq(scope)
            ].set_index("comparison")
            lines.append(
                f"- {study_size}场、{scope_name}："
                + paired_sentence(local.loc["ours_favorable_vs_rf_terms"], "三项RF")
                + "；"
                + paired_sentence(local.loc["ours_favorable_vs_rf_observable"], "全特征RF")
                + "。"
            )
    interpretations = "\n".join(lines)

    report = f"""# 220场与350场排队泛化实验对比

## 1. 实验口径

两套实验都只用3部电梯、门中心距2.5 m的场景训练，并测试相同布局及8种未见的电梯数量—门距布局。两套规模分别为：

| 总物理场景 | 标准布局 | 每次训练池 | 同布局测试 | 未见布局测试 | 每种未见布局 | 训练量 | 重复次数 |
|---:|---:|---:|---:|---:|---:|---|---:|
| 220 | 100 | 80 | 20 | 120 | 15 | 8/16/40/80 | 10 |
| 350 | 150 | 120 | 30 | 200 | 25 | 12/24/60/120 | 10 |

两套场景库是按同一生成规则、同一分层目标**独立生成**的，并非嵌套样本。因此可以检验结论在两种实验规模下是否复现，但不能把两套均值之差直接解释为“新增130场造成的因果改善或退化”。每套实验内部的10%–100%曲线共享固定测试库，才是严格可比的数据量实验。

## 2. 完整训练量结果

{markdown_table(full, ['study_scenarios', 'test_scope', 'method', 'training_scenarios', 'test_scenarios', 'mean_total_trip_time_mean', 'mean_total_trip_time_ci_low', 'mean_total_trip_time_ci_high', 'mean_social_exposure_mean', 'mean_oracle_regret_mean'])}

![完整训练量对比](figures/figure_2_full_training_comparison.png)

## 3. 10%、20%、50%、100%数据量曲线

横轴改用绝对训练场景数，避免“同为100%但80场与120场并不相同”的歧义。

{markdown_table(core, ['study_scenarios', 'test_scope', 'training_fraction', 'absolute_training_scenarios', 'method', 'mean_total_trip_time_mean', 'mean_total_trip_time_std', 'mean_total_trip_time_ci_low', 'mean_total_trip_time_ci_high'])}

![训练数据量曲线](figures/figure_1_training_size_curves.png)

## 4. 与学习模型的配对检验

差值定义为“学习基线耗时减去Ours耗时”，正值对Ours有利。

{markdown_table(pair_full, ['study_scenarios', 'test_scope', 'comparison', 'mean_delta_seconds', 'std_delta_seconds', 'ci_low', 'ci_high', 'repeats'])}

{interpretations}

## 5. 论文主线：固定部署布局

论文主结果聚焦于350场总体实验中的同布局子实验。需要准确表述为：总体实验包含350个物理场景，其中标准3梯、2.5 m门中心距布局共有150场；每次重复使用120场训练、30场独立测试，共进行10次分层重复。不能写成“350个同布局场景”。

### 5.1 与学习模型相当的决策性能

在与实际部署环境一致的3部电梯、2.5 m门中心距布局中，本文提出的统一三项成本模型取得了与学习模型相当的决策性能。Ours的平均到达目标楼层耗时为76.913 s，使用相同三个公式项的随机森林为77.223 s，使用全部单帧可观察特征的随机森林为76.912 s。Ours与全特征随机森林仅相差0.002 s，配对差异的95%置信区间为$[-3.45,3.45]$ s，不存在统计显著差异；与三项随机森林相比，Ours平均快0.31 s，其95%置信区间为$[-2.21,2.83]$ s，同样不存在显著差异。这表明，在目标部署布局内，引入复杂非线性学习模型没有获得稳定的通行效率提升。

### 5.2 人机交互角度的时间—社交成本折中

在通行耗时基本相同的情况下，Ours的平均社交暴露为4.741，低于三项随机森林的5.008和全特征随机森林的4.955，分别降低约5.3%和4.3%。这说明统一成本模型不仅能够维持与学习模型相当的任务效率，还呈现出减少排队接触和社会干扰的趋势。由于目前尚未对社交暴露进行独立的配对显著性检验，该结果应解释为时间—社交成本折中的改善趋势，而非已经证实的显著优势。

### 5.3 创新价值与适用边界

相较于由300棵决策树组成的随机森林，Ours仅包含三个具有明确物理和社会含义的成本项及三个非负权重。每次选梯结果都可以追溯到移动成本、队列成本和电梯状态成本，因而具有更低的计算复杂度、更好的可解释性和更容易验证的单调决策关系。更重要的是，相同的成本结构还可以扩展到轿厢站位选择，而学习基线仅针对排队选梯任务进行拟合。因此，本文的贡献并非宣称在所有未知布局上超越学习模型，而是在固定部署布局中，以显著更简单、可解释且可跨任务复用的结构，达到与复杂学习模型相当的效率。

建议论文主张为：

> **Comparable task efficiency with substantially improved interpretability and cross-task reusability under the target deployment layout.**

不应表述为“Ours显著优于学习模型”。跨布局结果作为补充压力测试如实报告，用于说明固定权重模型的适用边界；220场结果作为样本规模稳健性实验放入补充材料。Oracle仅为使用完整反事实结果的不可部署下界，不能用于宣称Ours接近理论最优。
"""
    (output_dir / "REPORT.md").write_text(report, encoding="utf-8")


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    loaded_220 = load_study(args.study_220, 220, 80)
    loaded_350 = load_study(args.study_350, 350, 120)
    summary = pd.concat([loaded_220[0], loaded_350[0]], ignore_index=True)
    pairs = pd.concat([loaded_220[1], loaded_350[1]], ignore_index=True)
    weights = pd.concat([loaded_220[2], loaded_350[2]], ignore_index=True)
    layouts = pd.concat([loaded_220[3], loaded_350[3]], ignore_index=True)
    summary.to_csv(args.output_dir / "combined_scope_summary.csv", index=False)
    pairs.to_csv(args.output_dir / "combined_paired_comparisons.csv", index=False)
    weights.to_csv(args.output_dir / "combined_weight_replicates.csv", index=False)
    layouts.to_csv(args.output_dir / "combined_layout_summary.csv", index=False)
    save_curves(args.output_dir, summary)
    write_report(args.output_dir, summary, pairs)
    print("Report:", args.output_dir / "REPORT.md")


if __name__ == "__main__":
    main()
