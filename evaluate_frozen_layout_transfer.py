#!/usr/bin/env python3
"""Freeze target-layout training, then evaluate the eight unseen layouts.

Uses the archived physical counterfactual outcomes, without rerunning or
changing simulation scenes. Reconstructs the original fitted estimators,
checks same-layout reproduction, and saves them for subsequent deployment.
"""
from __future__ import annotations

import json
import warnings
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.exceptions import ConvergenceWarning

import evaluate_fixed_layout_all_strategies as base

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "queue_canonical_generalization_350_v1"
OUTPUT = ROOT / "frozen_layout_transfer_results_v1"
LEARNED = ["rf_terms", "rf_observable", "ridge_observable",
           "gradient_boosting_observable", "mlp_observable", "pairwise_ltr_observable"]
METRICS = ["realized_total_trip_time", "realized_social_exposure"]


def select(test, scores, key, minimize=True):
    return base.select_rows(test, scores, minimize, key)


def run():
    bank = pd.read_csv(SOURCE / "queue_350_scene_counterfactuals.csv")
    splits = pd.read_csv(SOURCE / "queue_split_assignments.csv")
    weights = pd.read_csv(SOURCE / "queue_weight_replicates.csv")
    weights = weights[np.isclose(weights.training_fraction, 1)].set_index("repeat")
    archived = pd.read_csv(ROOT / "fixed_layout_all_strategy_results_v1/repeat_metrics.csv")
    unseen = bank[bank.is_canonical_layout.eq(0)].copy()
    meta = bank.drop_duplicates("scenario_id")
    assert meta.scenario_content_hash.nunique() == 350
    assert unseen.scenario_id.nunique() == 200
    records, checks = [], []
    for repeat in range(10):
        train_ids = splits[(splits.repeat == repeat) & (splits.split == "train")].scenario_id
        test_ids = splits[(splits.repeat == repeat) & (splits.split == "test")].scenario_id
        train = bank[bank.scenario_id.isin(train_ids)].copy()
        same = bank[bank.scenario_id.isin(test_ids)].copy()
        assert len(train_ids) == 120 and len(test_ids) == 30
        assert train.is_canonical_layout.eq(1).all()
        assert not set(train_ids) & set(test_ids)
        assert not set(train_ids) & set(unseen.scenario_id)
        w = weights.loc[repeat, ["w_movement", "w_occupancy", "w_context"]].to_numpy(float)
        fitted = {}
        for key in LEARNED:
            features = base.TERM_FEATURES if key == "rf_terms" else base.OBSERVABLE_FEATURES
            if key.startswith("rf_"):
                seed_key = "rf-terms" if key == "rf_terms" else "rf-observable"
                seed = base.stable_seed(base.SEED, seed_key, repeat, 1.0)
                model = RandomForestRegressor(
                    n_estimators=300, max_depth=5, min_samples_leaf=3,
                    max_features=0.8, random_state=int(seed % (2**32 - 1)), n_jobs=-1)
            else:
                model = base.build_learning_model(
                    key, base.stable_seed(base.SEED, "model", repeat, key))
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", ConvergenceWarning)
                if key == "pairwise_ltr_observable":
                    x, y = base.pairwise_training_data(train)
                else:
                    x = train[features].to_numpy(float)
                    y = train.realized_total_trip_time.to_numpy(float)
                model.fit(x, y)
            fitted[key] = model
        # Persist once; both scopes below use these identical frozen objects.
        joblib.dump({"weights": w, "models": fitted, "train_ids": list(train_ids),
                     "term_features": base.TERM_FEATURES,
                     "observable_features": base.OBSERVABLE_FEATURES},
                    OUTPUT / "models" / f"repeat_{repeat:02d}.joblib")
        for scope, test in [("same_layout", same), ("unseen_layouts", unseen)]:
            terms = test[base.TERM_FEATURES].to_numpy(float)
            scores = {
                "ours_three_term": terms @ w,
                "without_movement": terms @ (w * [0, 1, 1]),
                "without_occupancy": terms @ (w * [1, 0, 1]),
                "without_context": terms @ (w * [1, 1, 0]),
                "movement_only": terms[:, 0], "occupancy_only": terms[:, 1],
                "context_only": terms[:, 2], "minimax": terms.max(axis=1),
                "nearest_car": test.car_floor_distance_norm.to_numpy(float),
                "oracle": test.realized_total_trip_time.to_numpy(float),
            }
            selected = {key: select(test, score, key) for key, score in scores.items()}
            for key, model in fitted.items():
                features = base.TERM_FEATURES if key == "rf_terms" else base.OBSERVABLE_FEATURES
                x = test[features].to_numpy(float)
                score = model.decision_function(x) if key == "pairwise_ltr_observable" else model.predict(x)
                selected[key] = select(test, score, key, key != "pairwise_ltr_observable")
            # Same fifty-seed definition as the original canonical experiment.
            random_parts = []
            for random_repeat in range(50):
                rows = []
                for scenario_id, group in test.groupby("scenario_id", sort=False):
                    rng = np.random.default_rng(base.stable_seed(
                        base.SEED, "random", repeat, scope, random_repeat, scenario_id))
                    rows.append(group.iloc[int(rng.integers(0, len(group)))])
                random_parts.append(pd.DataFrame(rows))
            random_mean = pd.concat(random_parts).groupby("scenario_id", as_index=False)[METRICS].mean()
            selected["random_50"] = random_mean.merge(
                test.drop_duplicates("scenario_id")[["scenario_id", "layout_key"]], on="scenario_id")
            for key, chosen in selected.items():
                if scope == "same_layout":
                    old = archived[(archived.repeat == repeat) & (archived.method_key == key)].iloc[0]
                    error = abs(chosen.realized_total_trip_time.mean() - old.mean_total_trip_time)
                    checks.append({"repeat": repeat, "method_key": key, "absolute_time_error": error})
                    if error > 1e-8:
                        raise RuntimeError(f"Same-layout reproduction failed: {repeat}, {key}, {error}")
                for row in chosen.itertuples(index=False):
                    records.append({"repeat": repeat, "scope": scope, "method_key": key,
                                    "scenario_id": row.scenario_id, "layout_key": row.layout_key,
                                    "trip_time": row.realized_total_trip_time,
                                    "social_exposure": row.realized_social_exposure})
        print(f"Frozen-model evaluation {repeat + 1}/10; same-layout results reproduced", flush=True)
    pd.DataFrame(checks).to_csv(OUTPUT / "reproduction_checks.csv", index=False)
    return pd.DataFrame(records)


def summarize(rows):
    summary, paired = [], []
    for scope in ["same_layout", "unseen_layouts"]:
        local = rows[rows.scope == scope]
        groups = [("all", local)]
        if scope == "unseen_layouts":
            groups += list(local.groupby("layout_key", sort=True))
        for layout, data in groups:
            for key, group in data.groupby("method_key", sort=False):
                for metric in ["trip_time", "social_exposure"]:
                    # Variation across fitted models, conditional on the fixed
                    # test bank. These are not scene-sampling confidence bounds.
                    values = group.groupby("repeat")[metric].mean()
                    mean, std, low, high = base.mean_ci(values)
                    summary.append(dict(scope=scope, layout_key=layout, method_key=key,
                        metric=metric, mean=mean, std=std, ci_low=low, ci_high=high,
                        scenes=group.scenario_id.nunique(), repeats=len(values)))
            if scope == "unseen_layouts":
                for metric in ["trip_time", "social_exposure"]:
                    pivot = data.pivot(index=["repeat", "scenario_id"], columns="method_key", values=metric)
                    ids = sorted(data.scenario_id.unique())
                    # Crossed bootstrap resamples scenes AND fitted-model repeats.
                    # Repeating a scene with ten models does not create ten scenes.
                    rng = np.random.default_rng(base.stable_seed(base.SEED, "bootstrap", layout, metric))
                    scene_draws = rng.integers(0, len(ids), size=(5000, len(ids)))
                    repeat_draws = rng.integers(0, 10, size=(5000, 10))
                    for key in LEARNED + ["random_50"]:
                        delta = (pivot[key] - pivot.ours_three_term).unstack("scenario_id").reindex(columns=ids).to_numpy()
                        boot = delta[repeat_draws[:, :, None], scene_draws[:, None, :]].mean(axis=(1, 2))
                        low, high = np.quantile(boot, [0.025, 0.975])
                        paired.append(dict(layout_key=layout, metric=metric, method_key=key,
                            comparator_minus_ours=float(delta.mean()), ci_low=low, ci_high=high,
                            independent_scenes=len(ids), bootstrap_replicates=5000))
    return pd.DataFrame(summary), pd.DataFrame(paired)


def figures(summary):
    base.configure_style()
    colors = {"Ours": "#729DB9", "Ablation": "#9BAED0",
              "Learning baseline": "#84AEA5", "Single-term / heuristic": "#B5A0C3", "Reference": "#AAAAAA"}
    for ablation, stem in [(False, "transfer_policy_comparison"), (True, "transfer_term_ablation")]:
        local = summary[(summary.scope == "unseen_layouts") & (summary.layout_key == "all")]
        if ablation:
            keys = ["ours_three_term", "without_movement", "without_occupancy", "without_context",
                    "movement_only", "occupancy_only", "context_only"]
        else:
            keys = ["ours_three_term", *LEARNED, "movement_only", "occupancy_only", "context_only",
                    "minimax", "nearest_car", "random_50", "oracle"]
        order = local[(local.metric == "trip_time") & local.method_key.isin(keys)].sort_values("mean").method_key.tolist()
        fig, axes = plt.subplots(1, 2, figsize=(7.16, 3.65 if not ablation else 2.65), sharey=True)
        for ax, metric, label in zip(axes, ["trip_time", "social_exposure"], ["Trip time (s)", "Social exposure (s)"]):
            frame = local[local.metric == metric].set_index("method_key")
            for y, key in enumerate(order):
                row = frame.loc[key]
                ax.errorbar(row["mean"], y, xerr=[[row["mean"] - row.ci_low], [row.ci_high - row["mean"]]],
                            fmt="o", color=colors[base.CATEGORIES[key]], markersize=4.6 if key == "ours_three_term" else 3.6,
                            elinewidth=.8, capsize=2)
                ax.annotate(f'{row["mean"]:.2f}', (row["mean"], y), xytext=(4, 3),
                            textcoords="offset points", fontsize=5.6)
            ax.set_xlabel(label)
            ax.grid(axis="x")
            ax.margins(x=.20)
        axes[0].set_yticks(range(len(order)), [base.SHORT_LABELS[key] for key in order])
        axes[0].invert_yaxis()
        fig.subplots_adjust(left=.15, right=.99, bottom=.19, top=.97, wspace=.24)
        for ext in ["pdf", "png"]:
            fig.savefig(OUTPUT / "figures" / f"{stem}.{ext}", dpi=350, bbox_inches="tight")
        plt.close(fig)
    local = summary[(summary.scope == "unseen_layouts") & (summary.layout_key != "all") & (summary.metric == "trip_time")]
    table = local.pivot(index="method_key", columns="layout_key", values="mean").loc[["ours_three_term", *LEARNED]]
    oracle = local[local.method_key == "oracle"].set_index("layout_key")["mean"]
    regret = table.subtract(oracle, axis=1)
    fig, ax = plt.subplots(figsize=(7.16, 2.8))
    im = ax.imshow(regret.to_numpy(), cmap="YlGnBu", aspect="auto", vmin=0)
    ax.set_yticks(range(len(table)), [base.SHORT_LABELS[key] for key in table.index])
    ax.set_xticks(range(len(table.columns)), [key.replace("cars_", " / ").replace("m", " m") for key in table.columns])
    ax.tick_params(axis="x", labelsize=6.5)
    ax.set_xlabel("Elevator count / door spacing")
    for i in range(len(table)):
        for j in range(len(table.columns)):
            value = regret.iloc[i, j]
            ax.text(j, i, f"{value:.1f}", ha="center", va="center", fontsize=6.5,
                    color="white" if value > regret.to_numpy().max() * .6 else "#333333")
    fig.colorbar(im, ax=ax, label="Excess trip time over oracle (s)", pad=.02)
    fig.tight_layout()
    for ext in ["pdf", "png"]:
        fig.savefig(OUTPUT / "figures" / f"transfer_layout_breakdown.{ext}", dpi=350, bbox_inches="tight")
    plt.close(fig)


def report(summary, paired):
    local = summary[(summary.scope == "unseen_layouts") & (summary.layout_key == "all")]
    table = local.pivot(index="method_key", columns="metric", values="mean").sort_values("trip_time")
    table.index = [base.LABELS[key] for key in table.index]
    per_layout = summary[(summary.scope == "unseen_layouts") & (summary.layout_key != "all") & (summary.metric == "trip_time")]
    per_layout = per_layout.pivot(index="layout_key", columns="method_key", values="mean")[["ours_three_term", *LEARNED]]
    comparison = paired[(paired.layout_key == "all") & (paired.metric == "trip_time")]
    text = f"""# 固定训练布局的冻结模型泛化测试

## 协议

本实验是排队选梯布局泛化，不是轿厢站位问卷的泛化。训练布局为3部电梯、门中心距2.5 m；150个物理场景每次分为120个训练场景和30个同布局测试场景，重复10次。每次使用该次100%训练池得到的权重与六个学习模型，冻结后直接测试其余8种布局，每种25个独立场景，共200个。训练与跨布局测试物理内容哈希无重叠。三项归一化特征按已有地图定义计算，没有使用目标布局标签调参。

此前没有保存这批学习模型的训练文件，本次用原划分、原参数和原随机种子确定性重建；同布局17种策略共170个均值均通过1e-8 s误差核验。重建模型保存于models/，跨布局测试复用同一模型对象，没有目标域再训练。未修改仿真场景或同布局论文结果。

随机策略取50个种子的平均。全知策略读取仿真反事实结果，仅作不可部署参考。消融保持原训练权重，将被移除项设为零，不使用目标布局重新优化。

## 跨布局总体结果

{table.to_markdown(floatfmt='.3f')}

## 相对Ours的耗时差异

正值表示对比方法更慢。区间使用5,000次交叉bootstrap，同时重采样200个独立场景及10个模型重复，保持策略间配对。十个模型在同一场景上的评估不能算成十个独立场景。这些区间描述本实验生成器和训练重复下的不确定性。

{comparison[['method_key','comparator_minus_ours','ci_low','ci_high']].to_markdown(index=False, floatfmt='.3f')}

## 分布局结果（s）

{per_layout.to_markdown(floatfmt='.3f')}

## 结果解释

冻结权重的Ours跨布局平均耗时88.527 s，较随机策略103.812 s缩短15.285 s（约14.7%），但较RF--Obs慢7.094 s，较GBDT慢6.831 s。在本次交叉bootstrap下，这两个学习基线的配对耗时优势区间均未跨零。MLP的区间也刚好未跨零；这里没有进行多重比较校正，不能将多组检验解释为经过校正的普遍优势。

Ours在3梯、2.0 m布局上平均耗时67.704 s，低于全部六个学习基线；但这一局部结果没有形成跨全部布局的整体优势。跨布局消融中，删去第二项为85.559 s、仅第三项为86.560 s，均低于完整三项的88.527 s，因此固定训练布局得到的三项折中关系没有在其他布局中稳定保持。

跨布局社交暴露方面，Ours为5.570，RF--Obs为5.539、GBDT为5.476；与六个学习基线的配对差异区间全部跨零，现阶段不能用该指标补充宣称明显的跨布局人机交互优势。相较随机策略的8.997仍有改善。

结果支持的边界是：同布局可获得与学习模型相近的效率；冻结权重后可以直接运行其他布局，但运行可迁移不等于性能保持。下一步若要定位原因，应先分析各项的跨布局分布和误选场景，而不是用这些测试标签重新训练后继续称为零样本泛化。

同布局与跨布局的原始平均耗时之差同时受场景难度影响，不能单独解释为布局导致的性能下降。可结合每个布局相对其自身全知参考的额外耗时，以及同一目标场景上的模型配对差异判断。每种布局只有25个独立场景，分布局结论仍为有限规模的压力测试。

summary.csv中的95%区间只描述固定测试集上训练重复的变化，某些规则策略的区间可为零；paired_comparisons.csv则包含场景抽样不确定性，不能混用。

## 图

![跨布局策略比较](figures/transfer_policy_comparison.png)

![跨布局完整消融](figures/transfer_term_ablation.png)

![分布局额外耗时](figures/transfer_layout_breakdown.png)
"""
    (OUTPUT / "REPORT.md").write_text(text, encoding="utf-8")


def main():
    (OUTPUT / "models").mkdir(parents=True, exist_ok=True)
    (OUTPUT / "figures").mkdir(exist_ok=True)
    rows = run()
    rows.to_csv(OUTPUT / "selected_outcomes.csv", index=False)
    summary, paired = summarize(rows)
    summary.to_csv(OUTPUT / "summary.csv", index=False)
    paired.to_csv(OUTPUT / "paired_comparisons.csv", index=False)
    figures(summary)
    report(summary, paired)
    (OUTPUT / "protocol.json").write_text(json.dumps({
        "training_layout": [3, 2.5], "training_scenes_per_repeat": 120,
        "same_layout_test_scenes_per_repeat": 30, "repeats": 10,
        "unseen_layouts": 8, "unseen_scenes_per_layout": 25,
        "target_layout_training": False, "same_layout_reproduction_tolerance_s": 1e-8,
        "bootstrap": "crossed scene/model resampling, 5000 draws",
    }, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
