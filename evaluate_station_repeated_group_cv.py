#!/usr/bin/env python3
"""Repeated geometry-stratified nested CV on the frozen station questionnaire."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
import os
from pathlib import Path
import warnings

# Each outer-fold worker uses one numerical thread; no nested parallelism.
for variable in ["OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"]:
    os.environ[variable] = "1"

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from sklearn.model_selection import StratifiedKFold
from threadpoolctl import threadpool_limits

import evaluate_learning_baselines as learning

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "unified_three_term_results_v11_single_robot_reset/station_engineered_terms.csv"
OUTPUT = ROOT / "station_repeated_group_cv_results_v1"
SEED = 20261021
TERMS = ["move_utility", "occupancy_utility", "context_utility"]
METRICS = ["ndcg_at_3", "top1_accuracy", "choice_regret", "weighted_pairwise_accuracy"]
LABELS = {"ours": "Ours", "equal_weights": "Equal weights", "random_expected": "Random",
          "ridge": "Ridge", "random_forest": "RF", "hist_gradient_boosting": "GBDT",
          "mlp": "MLP", "pairwise_ltr": "LTR", "without_movement": "w/o T1",
          "without_occupancy": "w/o T2", "without_context": "w/o T3",
          "movement_only": "T1 only", "occupancy_only": "T2 only", "context_only": "T3 only"}


def geometry_splits(frame, folds, seed):
    meta = frame[["geometry_group", "grid_size"]].drop_duplicates().sort_values("geometry_group")
    splitter = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)
    for train, test in splitter.split(meta, meta.grid_size):
        yield meta.iloc[train].geometry_group.to_numpy(), meta.iloc[test].geometry_group.to_numpy()


def fit_predict(method, params, train, test, seed):
    model = learning.build_estimator(method, params, seed)
    if method == "random_forest":
        model.set_params(n_jobs=1)
    if method == "pairwise_ltr":
        x, y = learning.pairwise_training_data(train, learning.STATION_FEATURES, "survey_share", True)
    else:
        x = train[learning.STATION_FEATURES].to_numpy(float)
        y = train.survey_share.to_numpy(float)
    with warnings.catch_warnings(), threadpool_limits(limits=1):
        warnings.simplefilter("ignore", ConvergenceWarning)
        model.fit(x, y)
        return learning.predict_scores(model, method, test, learning.STATION_FEATURES)


def formula_weight_search(train):
    # Same 0.025 simplex and minimum 0.10 deployment weight as the old model.
    weights = np.array([(i/40, j/40, (40-i-j)/40)
                        for i in range(4, 33) for j in range(4, 37-i)
                        if 40-i-j >= 4])
    ndcg = np.zeros(len(weights))
    regret = np.zeros(len(weights))
    for _, group in train.groupby("scenario_id", sort=False):
        rel = group.survey_share.to_numpy(float)
        scores = group[TERMS].to_numpy(float) @ weights.T
        cutoff = min(3, len(group))
        ideal = (np.sort(rel)[::-1][:cutoff] / np.log2(np.arange(2, cutoff+2))).sum()
        for i in range(len(weights)):
            ndcg[i] += learning.expected_dcg_with_ties(rel, scores[:, i], cutoff) / ideal
            top = np.isclose(scores[:, i], scores[:, i].max(), atol=1e-10, rtol=1e-10)
            regret[i] += rel.max() - rel[top].mean()
    selected = min(range(len(weights)), key=lambda i: (
        -ndcg[i], regret[i], ((weights[i] - 1/3)**2).sum()))
    return weights[selected]


def outer_fold(task):
    repeat, fold, train_groups, test_groups = task
    path = OUTPUT / "folds" / f"repeat_{repeat:02d}_fold_{fold}.csv"
    settings_path = path.with_suffix(".json")
    if path.exists() and settings_path.exists():
        return f"cached {repeat+1}/{fold+1}"
    frame = pd.read_csv(SOURCE)
    train = frame[frame.geometry_group.isin(train_groups)].copy()
    test = frame[frame.geometry_group.isin(test_groups)].copy()
    assert not set(train_groups) & set(test_groups)
    assert not set(train.scenario_id) & set(test.scenario_id)
    seed = SEED + repeat*1000 + fold*100
    inner_splits = list(geometry_splits(train, 3, seed+1))
    results, settings = [], []
    w = formula_weight_search(train)
    weight_sets = {"ours": w, "equal_weights": np.ones(3)/3,
                   "movement_only": np.array([1,0,0]), "occupancy_only": np.array([0,1,0]),
                   "context_only": np.array([0,0,1])}
    for i, key in enumerate(["without_movement", "without_occupancy", "without_context"]):
        reduced = w.copy()
        reduced[i] = 0
        weight_sets[key] = reduced/reduced.sum()
    def add(key, scores):
        metrics = learning.station_scenario_metrics(test, scores)
        metrics["method_key"] = key
        results.append(metrics)
    for key, weight in weight_sets.items():
        add(key, test[TERMS].to_numpy(float) @ weight)
    # Equal scores yield the exact expectation over uniform random rankings.
    add("random_expected", np.zeros(len(test)))
    settings.append({"method_key": "ours", "weights": w.tolist()})
    for method, grid in learning.estimator_grid("station").items():
        trials = []
        for params in grid:
            inner_results = []
            for inner_fold, (inner_train_groups, val_groups) in enumerate(inner_splits):
                inner_train = train[train.geometry_group.isin(inner_train_groups)]
                val = train[train.geometry_group.isin(val_groups)]
                scores = fit_predict(method, params, inner_train, val, seed+10+inner_fold)
                inner_results.append(learning.station_scenario_metrics(val, scores))
            metrics = pd.concat(inner_results)
            trials.append({"params": params, "inner_ndcg": metrics.ndcg_at_3.mean(),
                           "inner_regret": metrics.choice_regret.mean()})
        best = min(trials, key=lambda row: (-row["inner_ndcg"], row["inner_regret"]))
        scores = fit_predict(method, best["params"], train, test, seed+50)
        add(method, scores)
        settings.append({"method_key": method, "selected": best, "trials": trials})
    metrics = pd.concat(results, ignore_index=True)
    metrics["repeat"], metrics["outer_fold"] = repeat, fold
    metrics.to_csv(path, index=False)
    settings_path.write_text(json.dumps({"repeat": repeat, "outer_fold": fold,
        "train_groups": list(map(int, train_groups)), "test_groups": list(map(int, test_groups)),
        "selection": settings}, indent=2), encoding="utf-8")
    return f"repeat {repeat+1}, fold {fold+1}, weights={w.tolist()}"


def summarize(rows):
    # Average ten OOF predictions within each scene before geometry bootstrap.
    groups = rows.groupby(["method_key", "geometry_group"])[METRICS].mean()
    rng = np.random.default_rng(SEED)
    draws = rng.integers(0, 38, size=(20000, 38))
    repeat_means = rows.groupby(["method_key", "repeat"])[METRICS].mean()
    summaries, pairs = [], []
    for key in LABELS:
        data = groups.loc[key].sort_index()
        ours = groups.loc["ours"].sort_index()
        row = {"method_key": key, "method": LABELS[key]}
        for metric in METRICS:
            values = data[metric].to_numpy()
            low, high = np.quantile(values[draws].mean(axis=1), [.025, .975])
            row.update({metric: values.mean(), metric+"_ci_low": low, metric+"_ci_high": high,
                        metric+"_repeat_std": repeat_means.loc[key][metric].std(ddof=1)})
            delta = ours[metric].to_numpy() - values
            dlo, dhi = np.quantile(delta[draws].mean(axis=1), [.025, .975])
            if key != "ours":
                pairs.append({"method_key": key, "metric": metric, "ours_minus_comparator": delta.mean(),
                              "ci_low": dlo, "ci_high": dhi})
        summaries.append(row)
    return pd.DataFrame(summaries).sort_values("ndcg_at_3", ascending=False), pd.DataFrame(pairs)


def plot(summary):
    plt.rcParams.update({"font.size": 8, "axes.spines.top": False, "axes.spines.right": False})
    for ablation, stem in [(False, "preference_policy_comparison"), (True, "preference_term_ablation")]:
        keys = (["ours", "without_movement", "without_occupancy", "without_context", "movement_only",
                 "occupancy_only", "context_only"] if ablation else
                ["ours", "equal_weights", "random_expected", *learning.estimator_grid("station")])
        local = summary[summary.method_key.isin(keys)]
        fig, axes = plt.subplots(1, 2, figsize=(7.16, 2.8), sharey=True)
        for ax, metric, label in zip(axes, ["ndcg_at_3", "top1_accuracy"], ["NDCG@3", "Top-1 accuracy"]):
            for y, row in enumerate(local.itertuples(index=False)):
                val, low, high = [getattr(row, metric+suffix) for suffix in ["", "_ci_low", "_ci_high"]]
                ax.errorbar(val, y, xerr=[[val-low], [high-val]], fmt="o", capsize=2,
                            color="#729DB9" if row.method_key == "ours" else "#8DAFA5", markersize=4)
                ax.annotate(f"{val:.3f}", (val, y), xytext=(4,4), textcoords="offset points", fontsize=6)
            ax.set_xlabel(label)
            ax.grid(axis="x", alpha=.25)
            ax.margins(x=.12)
        axes[0].set_yticks(range(len(local)), local.method)
        axes[0].invert_yaxis()
        fig.tight_layout()
        for extension in ["png", "pdf"]:
            fig.savefig(OUTPUT/"figures"/f"{stem}.{extension}", dpi=350, bbox_inches="tight")
        plt.close(fig)


def report(summary, pairs, rows, repeats):
    cols = ["method", "ndcg_at_3", "ndcg_at_3_repeat_std", "ndcg_at_3_ci_low", "ndcg_at_3_ci_high",
            "top1_accuracy", "choice_regret", "weighted_pairwise_accuracy"]
    assignments = pd.read_csv(OUTPUT/"outer_assignments.csv")
    counts = assignments.groupby(["repeat", "outer_fold"]).size()
    weight_summary = pd.read_csv(OUTPUT/"weight_replicates.csv").groupby(
        ["w_movement", "w_social", "w_context"]).size().reset_index(name="outer_folds")
    grid_summary = rows[rows.method_key=="ours"].groupby("grid_size").agg(
        independent_layouts=("geometry_group", "nunique"), ndcg_at_3=("ndcg_at_3", "mean"),
        top1_accuracy=("top1_accuracy", "mean"))
    text = f"""# 站位场景重复分组分层五折交叉验证

## 数据与外层划分

使用现有问卷的全部76个场景、378条候选位置、38个独立空间布局。每个布局的短/长行程版本和全部候选位置始终放在同一折。以布局为单位、以2×2、2×3、3×2、3×3宫格类别分层，重复{repeats}次5折。每折测试{counts.min()}–{counts.max()}个布局，其余训练；每次重复每个布局恰好测试一次。训练、外层测试的布局和场景均无交集。

这使全部38个布局获得留出预测，但不会增加独立布局数量；{repeats}次重复也不是{repeats}批独立问卷。与旧固定7组测试不同，本实验还会将那7组用于某些外层折的训练，因此是新的交叉验证估计，不再保留一个从未参与整个分析的外部测试集。

## 拟合与调参

- Ours每个外层训练折独立搜索三个权重，步长0.025、权重非负且各至少0.10、总和为1；按训练NDCG@3最大、选择遗憾最小、接近等权的顺序决胜。
- Ridge、RF、GBDT、MLP和LTR使用旧实验相同的16个输入特征、相同候选超参数网格。每个外层训练集内部独立执行按布局分组、按宫格分层的3折交叉验证选参数，再用完整外层训练集拟合。内层验证与外层测试完全隔离。
- MLP沿用旧配置，训练内部early-stopping会从当前训练候选行中划出15%；它不接触当前内层验证或外层测试布局。超参数评估与最终性能评估均按完整布局留出。
- 消融删除完整模型中对应权重后归一化，不为消融重新搜索权重。随机基线以相同预测分数计算均匀随机排序的精确期望。
- 每个测试场景计算NDCG@3、Top-1、选择遗憾、按得票差加权的成对准确率。预测并列时按并列顺序的期望计分。

## 总体结果

{summary[cols].to_markdown(index=False, floatfmt='.4f')}

repeat_std是每次完整76场留出评估之间的标准差，反映划分敏感性。95%区间则先在每个布局内平均两个场景和各次重复，再对38个布局做20,000次聚类bootstrap。它是给定已拟合交叉验证预测的布局重采样区间，没有在每次bootstrap内重新拟合整个训练过程，不能解释为完整训练过程的精确总体置信区间。

## 相对Ours的配对NDCG@3差异

正值表示Ours更高；没有进行多重比较校正。

{pairs[pairs.metric=='ndcg_at_3'].to_markdown(index=False, floatfmt='.4f')}

## 结果解释

Ours在本次重复交叉验证中的NDCG@3均值为0.9267、Top-1为79.47%，均为所有比较方法最高；NDCG在10次重复间的标准差为0.0043。与LTR、GBDT、RF和MLP的NDCG配对差异95%区间均跨零，因此支持具有竞争力且均值略高，不支持显著优于全部学习模型。Ours相对Ridge、等权和随机参考的NDCG差异区间未跨零。

三个双项消融的NDCG分别为0.8247（删除T1）、0.8455（删除T2）、0.8826（删除T3）。完整模型相对三者的平均增益为0.1019、0.0812、0.0440，配对区间分别为[0.0673, 0.1373]、[0.0438, 0.1224]、[0.0121, 0.0757]。这为当前问卷分布下三项组合的作用提供了证据，但消融没有重新优化双项权重，不能据此宣称完整模型优于所有可能的双项模型。

50个外层训练折中48折选出(0.200, 0.700, 0.100)，2折选出(0.175, 0.700, 0.125)，权重比较稳定。这里每个场景的测试预测都来自未训练该布局的模型，结果没有采用全数据拟合后的训练分数。

旧固定留出的NDCG@3为0.9153、Top-1为78.57%；新结果较高不能解释成算法经过修改而提升，两者的评估布局覆盖范围和训练子集不同。本次主要解决了结果过度依赖单次7布局测试划分的问题，独立布局总数仍为38。

## Ours权重稳定性

{weight_summary.to_markdown(index=False, floatfmt='.3f')}

## Ours按宫格尺寸的留出结果

{grid_summary.to_markdown(floatfmt='.4f')}

## 图

![学习基线比较](figures/preference_policy_comparison.png)

![完整消融](figures/preference_term_ablation.png)

## 适用范围

这是现有四类宫格中的未见布局验证，不是训练时完全未见宫格类别或真实轿厢尺寸的外部泛化测试。未新增问卷、未修改原特征公式；旧固定留出实验和论文暂不覆盖。
"""
    (OUTPUT/"REPORT.md").write_text(text, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=10)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    (OUTPUT/"folds").mkdir(parents=True, exist_ok=True)
    (OUTPUT/"figures").mkdir(exist_ok=True)
    frame = pd.read_csv(SOURCE)
    assert frame.geometry_group.nunique() == 38 and frame.scenario_id.nunique() == 76
    tasks, assignments = [], []
    for repeat in range(args.repeats):
        for fold, (train_groups, test_groups) in enumerate(geometry_splits(frame, 5, SEED+repeat)):
            tasks.append((repeat, fold, train_groups, test_groups))
            for group in test_groups:
                grid = frame[frame.geometry_group==group].grid_size.iloc[0]
                assignments.append({"repeat": repeat, "outer_fold": fold, "geometry_group": int(group), "grid_size": grid})
    pd.DataFrame(assignments).to_csv(OUTPUT/"outer_assignments.csv", index=False)
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        futures = [executor.submit(outer_fold, task) for task in tasks]
        for index, future in enumerate(as_completed(futures), 1):
            print(f"{index}/{len(tasks)} completed: {future.result()}", flush=True)
    rows = pd.concat([pd.read_csv(OUTPUT/"folds"/f"repeat_{r:02d}_fold_{f}.csv") for r,f,_,_ in tasks], ignore_index=True)
    assert rows.groupby(["repeat","method_key"]).scenario_id.nunique().eq(76).all()
    assert rows.groupby(["repeat","method_key","scenario_id"]).size().eq(1).all()
    summary, pairs = summarize(rows)
    rows.to_csv(OUTPUT/"out_of_fold_metrics.csv", index=False)
    summary.to_csv(OUTPUT/"summary.csv", index=False)
    pairs.to_csv(OUTPUT/"paired_differences.csv", index=False)
    rows.groupby(["repeat","method_key"])[METRICS].mean().to_csv(OUTPUT/"repeat_metrics.csv")
    rows.groupby(["method_key","grid_size"])[METRICS].mean().to_csv(OUTPUT/"grid_metrics.csv")
    weight_rows = []
    for repeat, fold, _, _ in tasks:
        settings = json.loads((OUTPUT/"folds"/f"repeat_{repeat:02d}_fold_{fold}.json").read_text())
        w = next(item["weights"] for item in settings["selection"] if item["method_key"] == "ours")
        weight_rows.append({"repeat": repeat, "outer_fold": fold,
                            "w_movement": w[0], "w_social": w[1], "w_context": w[2]})
    pd.DataFrame(weight_rows).to_csv(OUTPUT/"weight_replicates.csv", index=False)
    plot(summary)
    report(summary, pairs, rows, args.repeats)
    (OUTPUT/"protocol.json").write_text(json.dumps({"seed": SEED, "outer_repeats": args.repeats,
        "outer_folds": 5, "inner_folds": 3, "group": "geometry_group", "stratum": "grid_size",
        "geometry_groups": 38, "questionnaire_scenes": 76, "methods": len(LABELS),
        "all_scenes_once_per_repeat_verified": True}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
