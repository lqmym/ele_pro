#!/usr/bin/env python3
"""Explore sample efficiency of the post-hoc M3 source; never select on test.

All geometry and counterfactual outcomes are reused read-only. Each repeat has
nested, load/direction-stratified source-only training subsets. The 100% point
reuses the previously fitted models and must reproduce the archived outcomes.
"""
from __future__ import annotations

import os
for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

from concurrent.futures import ProcessPoolExecutor, as_completed
import json
from pathlib import Path
import platform
import subprocess
import time

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import t as student_t
from threadpoolctl import threadpool_limits

import compare_all_training_layout_models as comparison

search = comparison.search
ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "manufacturer_m3_data_efficiency_results_v1"
FRACTIONS = (.10, .20, .50, 1.00)
LEARNED = search.geometry.LEARNED
TRAINABLE = ["ours_three_term", *LEARNED]
SCOPES = ("same_layout", "same_count_unseen_spacing", "different_count")


def nested_subsets(training: pd.DataFrame, repeat: int) -> dict[float, list[int]]:
    metadata = training.drop_duplicates("matched_case").copy()
    metadata["stratum"] = metadata.load_level + "_" + metadata.robot_direction.astype(str)
    rng = np.random.default_rng(search.canonical.stable_seed(search.SEED, "M3-nested", repeat))
    pools = {}
    for key, group in metadata.groupby("stratum", sort=True):
        values = group.matched_case.to_numpy(int)
        rng.shuffle(values)
        pools[key] = values.tolist()
    counts = {key: 0 for key in pools}
    sizes = {key: len(values) for key, values in pools.items()}
    order = []
    # Weighted fair ordering: every requested prefix approximates the original
    # six load/direction proportions; larger subsets contain smaller subsets.
    for step in range(len(metadata)):
        available = [key for key in pools if counts[key] < sizes[key]]
        key = max(available, key=lambda k: ((step + 1) * sizes[k] / len(metadata) - counts[k], k))
        order.append(pools[key][counts[key]])
        counts[key] += 1
    return {fraction: order[:round(120 * fraction)] for fraction in FRACTIONS}


def evaluate_repeat(repeat: int) -> int:
    checkpoint = OUTPUT / "outcomes" / f"repeat_{repeat:02d}.csv"
    if checkpoint.exists():
        return repeat
    bank = pd.read_csv(search.OUTPUT / "counterfactual_bank.csv")
    frozen = joblib.load(comparison.OUTPUT / "models" / f"M3_repeat_{repeat:02d}.joblib")
    full_training = bank[(bank.split == "training_pool") & (bank.profile == "M3") &
                         bank.matched_case.isin(frozen["training_matched_cases"])].copy()
    full_training = full_training.sort_values(["scenario_id", "candidate_elevator"])
    assert full_training.scenario_id.nunique() == 120
    test = bank[bank.split == "test"].copy().reset_index(drop=True)
    assert set(full_training.matched_case).isdisjoint(test.matched_case)
    subsets = nested_subsets(full_training, repeat)
    old = pd.read_csv(comparison.OUTPUT / "outcomes" / f"M3_repeat_{repeat:02d}.csv")
    parts, assignments, audit = [], [], []
    for fraction, ids in subsets.items():
        training = full_training[full_training.matched_case.isin(ids)].copy()
        training = training.sort_values(["scenario_id", "candidate_elevator"]).reset_index(drop=True)
        metadata = training.drop_duplicates("matched_case")
        for row in metadata.itertuples(index=False):
            assignments.append(dict(repeat=repeat, fraction=fraction, matched_case=row.matched_case,
                scenario_id=row.scenario_id, load_level=row.load_level, robot_direction=row.robot_direction))
        if fraction == 1.0:
            weights = np.asarray(frozen["weights"])
            models = frozen["models"]
            train_time = frozen["train_time"]
        else:
            weights, train_time = search.train_weights(training)
            models = {key: search.fit_model(key, training,
                      search.canonical.stable_seed(search.SEED, "model", repeat, key)) for key in LEARNED}
        joblib.dump(dict(weights=weights, models=models, training_matched_cases=ids,
                         train_time=train_time), OUTPUT / "models" / f"fraction_{fraction:.2f}_repeat_{repeat:02d}.joblib")
        terms = test[search.TERM_COLUMNS].to_numpy(float)
        scores = dict(ours_three_term=terms @ weights,
            without_movement=terms @ (weights * [0, 1, 1]),
            without_occupancy=terms @ (weights * [1, 0, 1]),
            without_context=terms @ (weights * [1, 1, 0]))
        scores.update({key: search.model_prediction(model, key, test) for key, model in models.items()})
        local = []
        for key, score in scores.items():
            chosen = search.select(test, score, key, key != "pairwise_ltr_observable")
            local.append(search.record("M3", repeat, key, chosen))
        # Six heuristics/random/oracle are independent of fitted weights/data.
        local.append(old[~old.method_key.isin(scores)].copy())
        result = pd.concat(local, ignore_index=True)
        if fraction == 1.0:
            join = ["repeat", "method_key", "scenario_id"]
            check = result.merge(old, on=join, suffixes=("_new", "_old"), validate="one_to_one")
            for metric in ("trip_time", "social_exposure"):
                np.testing.assert_allclose(check[f"{metric}_new"], check[f"{metric}_old"], atol=1e-10, rtol=0)
        result["fraction"] = fraction
        result["training_scenes"] = len(ids)
        assert result.method_key.nunique() == 17
        for scope, rows in comparison.subsets(result, "M3").items():
            if scope in SCOPES:
                part = rows.copy()
                part["scope"] = scope
                parts.append(part)
        audit.append(dict(repeat=repeat, fraction=fraction, training_scenes=len(ids),
            w1=weights[0], w2=weights[1], w3=weights[2], training_time=train_time,
            strata={f"{load}_{direction}": int(count) for (load, direction), count in
                    metadata.groupby(["load_level", "robot_direction"]).size().items()}))
    pd.concat(parts, ignore_index=True).to_csv(checkpoint, index=False)
    pd.DataFrame(assignments).to_csv(OUTPUT / "assignments" / f"repeat_{repeat:02d}.csv", index=False)
    (OUTPUT / "assignments" / f"repeat_{repeat:02d}.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
    return repeat


def summarize():
    outcomes = pd.concat([pd.read_csv(OUTPUT / "outcomes" / f"repeat_{r:02d}.csv")
                          for r in range(10)], ignore_index=True)
    summaries, paired, repeated = [], [], []
    for (scope, fraction), rows in outcomes.groupby(["scope", "fraction"]):
        ours = rows[rows.method_key == "ours_three_term"]
        for key, group in rows.groupby("method_key"):
            for metric in ("trip_time", "social_exposure"):
                means = group.groupby("repeat").apply(
                    lambda part: search.balanced_mean(part, metric), include_groups=False)
                std = means.std(ddof=1)
                half = student_t.ppf(.975, 9) * std / np.sqrt(10)
                mean, low, high = search.bootstrap_interval(group, metric)
                summaries.append(dict(scope=scope, fraction=fraction, training_scenes=round(120*fraction),
                    method_key=key, metric=metric, mean=mean, repeat_std=std,
                    cluster_ci_low=low, cluster_ci_high=high,
                    training_repeat_ci_low=means.mean()-half, training_repeat_ci_high=means.mean()+half,
                    independent_conditions=group.matched_case.nunique(), target_layouts=group.layout_key.nunique()))
                if key != "ours_three_term":
                    delta, low, high = search.bootstrap_interval(group, metric, ours)
                    paired.append(dict(scope=scope, fraction=fraction, method_key=key, metric=metric,
                                       comparator_minus_ours=delta, ci_low=low, ci_high=high))
                for repeat, value in means.items():
                    repeated.append(dict(scope=scope, fraction=fraction, repeat=repeat,
                                         method_key=key, metric=metric, mean=value))
    summary = pd.DataFrame(summaries)
    summary.to_csv(OUTPUT / "summary.csv", index=False)
    pd.DataFrame(paired).to_csv(OUTPUT / "paired_comparisons.csv", index=False)
    pd.DataFrame(repeated).to_csv(OUTPUT / "repeat_metrics.csv", index=False)
    return summary


def benchmark():
    """Resident-model three-candidate scoring only, not perception or planning."""
    bank = pd.read_csv(search.OUTPUT / "counterfactual_bank.csv")
    test = bank[(bank.split == "test") & (bank.profile == "M3") & (bank.elevator_count == 3)]
    test = test.sort_values(["scenario_id", "candidate_elevator"])
    terms = test[search.TERM_COLUMNS].to_numpy(float).reshape(-1, 3, 3)
    observed = test[search.FEATURES].to_numpy(float).reshape(-1, 3, len(search.FEATURES))
    records = []
    with threadpool_limits(limits=1):
        for repeat in range(10):
            fitted = joblib.load(comparison.OUTPUT / "models" / f"M3_repeat_{repeat:02d}.joblib")
            rng = np.random.default_rng(search.SEED + repeat)
            functions = {"ours_three_term": lambda index: int(np.argmin(terms[index] @ fitted["weights"]))}
            for key, model in fitted["models"].items():
                x = terms if key == "rf_terms" else observed
                if key == "pairwise_ltr_observable":
                    functions[key] = lambda index, model=model, x=x: int(np.argmax(model.decision_function(x[index])))
                else:
                    functions[key] = lambda index, model=model, x=x: int(np.argmin(model.predict(x[index])))
            for function in functions.values():
                for _ in range(5):
                    function(0)
            for trial in range(60):
                index = trial % len(terms)
                keys = rng.permutation(list(functions))
                for key in keys:
                    start = time.perf_counter_ns()
                    functions[key](index)
                    elapsed = time.perf_counter_ns() - start
                    records.append(dict(repeat=repeat, trial=trial, method_key=key, microseconds=elapsed/1000))
    raw = pd.DataFrame(records)
    raw.to_csv(OUTPUT / "scoring_latency_raw.csv", index=False)
    summary = raw.groupby("method_key").microseconds.agg(
        median_us="median", p95_us=lambda values: values.quantile(.95), mean_us="mean", samples="count").reset_index()
    summary.to_csv(OUTPUT / "scoring_latency_summary.csv", index=False)
    return summary


def save_environment():
    import sklearn
    cpu = platform.processor()
    try:
        details = subprocess.check_output(["lscpu"], text=True, env={**os.environ, "LC_ALL": "C"})
        for line in details.splitlines():
            if line.startswith("Model name:"):
                cpu = line.split(":", 1)[1].strip()
                break
    except (OSError, subprocess.SubprocessError):
        pass
    environment = dict(cpu=cpu, platform=platform.platform(), python=platform.python_version(),
        numpy=np.__version__, scikit_learn=sklearn.__version__, logical_cpus=os.cpu_count(),
        numeric_threads=1, warmup_decisions_per_model=5, measured_decisions_per_model_version=60,
        fitted_versions=10, candidates_per_decision=3, resident_models=True,
        exclusions=["perception", "feature extraction", "model loading", "planning", "control"])
    (OUTPUT / "runtime_environment.json").write_text(json.dumps(environment, indent=2), encoding="utf-8")


def figures(summary):
    colors = ["#B77772", "#7C9BB5", "#8EAC9B", "#AD9CC0", "#C4AC7F", "#93B4BD", "#B69CA6"]
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                         "pdf.fonttype": 42, "ps.fonttype": 42})
    for scope in ("same_layout", "same_count_unseen_spacing"):
        fig, ax = plt.subplots(figsize=(6.3, 3.3), layout="constrained")
        data = summary[(summary.scope == scope) & (summary.metric == "trip_time")]
        for color, key in zip(colors, TRAINABLE):
            rows = data[data.method_key == key].sort_values("fraction")
            x = rows.fraction.to_numpy(float) * 100
            ax.plot(x, rows["mean"], marker="o", markersize=3, lw=1.0, color=color,
                    label=comparison.LABELS[key].replace("Ours: three terms", "Ours"))
            ax.fill_between(x, rows.training_repeat_ci_low, rows.training_repeat_ci_high,
                            color=color, alpha=.07, linewidth=0)
        ax.set_xticks([10, 20, 50, 100], ["10%", "20%", "50%", "100%"])
        ax.set_xlabel("Training data fraction")
        ax.set_ylabel("Mean task time (s)")
        ax.grid(axis="y", alpha=.16, lw=.5)
        ax.margins(x=.025, y=.08)
        ax.legend(ncol=4, loc="upper center", bbox_to_anchor=(.5, 1.22), frameon=False, fontsize=8)
        for extension in ("pdf", "png"):
            fig.savefig(OUTPUT / "figures" / f"data_efficiency_{scope}.{extension}", dpi=220, bbox_inches="tight")
        plt.close(fig)


def report(summary, latency):
    lines = ["# M3布局的数据量敏感性与决策评分效率", "",
        "## 协议与适用边界", "",
        "本实验是选看过测试结果后追加的探索性实验；不能将M3改称为预先验证选出的训练布局。",
        "训练仅使用三梯、3.0226 m门中心距。每次沿用原120场训练子集，按负载×方向生成嵌套12/24/60/120场子集，对应10%/20%/50%/100%；重复10次。",
        "所有模型使用完全相同的训练场景，固定原超参数和模型随机种子。Ours只在该子集内搜索原正权重网格；不更改公式，不根据测试结果挑选比例、权重或模型。",
        "100%直接使用已存模型和权重，并逐场核对全部17种策略的耗时和社交暴露，与原结果一致，容差1e-10。",
        "同布局测试为60个独立新客流场景；同三梯跨门距为五个其他厂家尺寸，每个尺寸复用这60个客流；二/四梯是原九个共同目标、每梯数60个独立客流。重复训练和几何版本不当作新的独立客流样本。",
        "表中均值先平均训练重复与几何，同一梯数等权；95%区间按客流、按梯数分层的10,000次聚类bootstrap，未在bootstrap内重新训练。另记录训练重复标准差与t区间；两者不混用。",
        "社交暴露是登梯前个人空间侵入强度的时间积分（秒）；不是问卷舒适度，越低越好。", ""]
    with pd.ExcelWriter(OUTPUT / "data_efficiency.xlsx", engine="openpyxl") as writer:
        for scope in SCOPES:
            for metric in ("trip_time", "social_exposure"):
                data = summary[(summary.scope == scope) & (summary.metric == metric)]
                table = data.pivot(index="method_key", columns="fraction", values="mean").reindex(comparison.KEYS)
                table.index = [comparison.LABELS[key] for key in table.index]
                table.columns = [f"{fraction:.0%}" for fraction in table.columns]
                stem = f"{scope}_{metric}"
                table.to_csv(OUTPUT / f"{stem}.csv")
                # Excel limits worksheet names to 31 characters.
                sheet = {"same_layout":"同布局", "same_count_unseen_spacing":"三梯跨门距", "different_count":"跨梯数"}[scope]
                sheet += "耗时" if metric == "trip_time" else "社交暴露"
                table.to_excel(writer, sheet_name=sheet)
                lines += [f"## {comparison.SCOPES[scope]}：{metric}", "", table.to_markdown(floatfmt=".3f"), ""]
        summary.to_excel(writer, sheet_name="完整统计区间", index=False)
        latency.to_excel(writer, sheet_name="评分延迟", index=False)
    lines += ["## 结果解读与论文替换注意事项", "",
        "M3来源为三菱电机美国Diamond-Trac的2015年产品布置资料，4000 lb前开门配置。井道净宽9 ft 7 in，加图示相邻井道间隔4 in，推得相同朝向门中心距119 in=3.0226 m；不是行业统一标准，也不是门净宽。",
        "厂家来源：https://www.mitsubishielevator.com/uploads/files/pdf/elevators/machine-room-less/2015_DT_brochure.pdf （PDF第8页规格、第9页并排布置）。仅借用几何，仿真仍保持九人容量和原服务参数，不能称为该4000 lb产品的完整数字孪生。",
        "同布局下，Ours在100%训练时为71.947 s，LTR为71.082 s；Ours快于其余五种学习模型的均值，但不能据区间跨零宣布统计等效。",
        "新实验10%和20%下Ours分别79.395 s、77.867 s，均慢于两种RF；50%时也没有最快。不能继续沿用旧2.5 m实验中“Ours在10%/20%/50%训练量下均值最低”的叙述。",
        "100%同布局社交暴露：Ours=4.373，RF-Terms=3.484，RF-Obs=4.584，LTR=4.093；它不是所有模型中最低。冻结跨三梯门距同样不是社交暴露最低。",
        "M3在七种源的Ours同布局/同梯数跨门距均值中，任务耗时和社交暴露均最低，这是“不同源的Ours之间”的描述，不等于Ours在所有模型中两个指标都最优。",
        "M3是在已看过测试结果后挑出的候选；原验证选择仍为M2。如要用M3替换论文确认性主实验，应先锁定布局、训练流程和比较对象，再用全新未看过的测试客流验证；现有冻结跨门距结果只支持同梯数尺寸迁移，不支持跨梯数最优。",
        "本次未改写本地论文，也没有删除或覆盖旧实验和旧图。", "",
        "## 决策评分微基准", "",
        "只测量输入特征已计算、模型常驻内存时，对三部电梯评分并argmin/argmax的Python调用；不含感知、特征提取、模型加载、仿真、运动规划或控制。",
        "CPU和软件版本记录在runtime_environment.json，所有计时均为本机观测，不是机器人平台时延。",
        "十个已拟合模型版本，各先预热五次，再每版本六十个三候选决策；每轮随机交错模型执行顺序，数值线程限制为1。报告本机600次观测的中位数和P95，不代表机器人端到端时延。",
        latency.to_markdown(index=False, floatfmt=".3f"), "",
        "Ours三项已计算后，对m个候选的评分和选优是O(3m)，只需3个权重。RF为O(mBD)，本实验B=300、D≤5；Ridge和线性LTR同样是线性复杂度O(mF)，不能宣称所有学习模型都有更高的渐近复杂度。",
        "这是实现及结构层面的证据，不保证任务耗时、社交暴露或机器人整体运行速度更优。", "",
        "## 图", "",
        "图中横轴只显示比例，七条曲线为Ours及全部六种可训练基线；浅色带为十次训练重复均值的t区间，表示固定测试客流上的训练敏感性，不是独立测试客流的聚类区间。",
        "不随训练量变化的启发式和Oracle已在完整表中保留，不重复画成水平曲线。", "",
        "![同布局数据效率](figures/data_efficiency_same_layout.png)", "",
        "![冻结三梯跨门距数据效率](figures/data_efficiency_same_count_unseen_spacing.png)", ""]
    (OUTPUT / "REPORT.md").write_text("\n".join(lines), encoding="utf-8")


def main():
    for folder in ("outcomes", "models", "assignments", "figures"):
        (OUTPUT / folder).mkdir(parents=True, exist_ok=True)
    save_environment()
    with ProcessPoolExecutor(max_workers=4) as executor:
        for future in as_completed([executor.submit(evaluate_repeat, repeat) for repeat in range(10)]):
            print(f"Completed repeat {future.result() + 1}/10", flush=True)
    summary = summarize()
    print("All sample-size evaluations summarized", flush=True)
    latency = benchmark()
    figures(summary)
    report(summary, latency)
    protocol = dict(source="M3", pitch=3.0226, training_car_count=3, repeats=10,
        fractions=FRACTIONS, training_sizes=[12, 24, 60, 120], nested=True,
        strata="load_level x robot_direction", post_hoc_exploratory=True,
        original_validation_selected_source="M2", full_data_reproduces_archive=True,
        scoring_benchmark_excludes="perception, feature extraction, I/O, loading, planning and control",
        platform=platform.platform(), python=platform.python_version(), logical_cpus=os.cpu_count())
    (OUTPUT / "protocol.json").write_text(json.dumps(protocol, indent=2), encoding="utf-8")
    print(f"Saved {OUTPUT}", flush=True)


if __name__ == "__main__":
    main()
