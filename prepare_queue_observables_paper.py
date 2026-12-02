#!/usr/bin/env python3
"""Prepare manuscript assets for the six-input, original-60-scene comparison.

No simulation or model fitting. Cabin sources and assets are never written.
Older figures/archives are retained under their existing names.
"""
from __future__ import annotations

import argparse
from decimal import Decimal, ROUND_HALF_UP
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import time
import zipfile

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import sklearn
from threadpoolctl import threadpool_limits

import evaluate_formula_observation_baselines as experiment

ROOT = Path(__file__).resolve().parent
SOURCE = experiment.OUTPUT
OUTPUT = ROOT / "paper_queue_observables_results_v1"
PAPER = ROOT / "iros_latex_template_2026/overleaf_ready"
LEARNING = ["lambdamart", "rf_observable", "gradient_boosting_observable",
            "mlp_observable", "ridge_observable", "pairwise_ltr_observable"]
POLICIES = ["ours_three_term", *LEARNING, "minimax", "nearest_car", "random_50", "oracle"]
ABLATIONS = ["ours_three_term", "without_movement", "without_occupancy", "without_context",
             "movement_only", "occupancy_only", "context_only"]
LABELS = {"ours_three_term":"Ours", "lambdamart":"LambdaMART", "rf_observable":"RF",
          "gradient_boosting_observable":"GBDT", "mlp_observable":"MLP", "ridge_observable":"Ridge",
          "pairwise_ltr_observable":"Linear LTR", "minimax":"Minimax", "nearest_car":"Nearest car",
          "random_50":"Random", "oracle":"Oracle", "without_movement":"T2 + T3",
          "without_occupancy":"T1 + T3", "without_context":"T1 + T2",
          "movement_only":"T1 only", "occupancy_only":"T2 only", "context_only":"T3 only"}


def display3(value):
    # Remove floating-point summation noise before conventional decimal rounding.
    return str(Decimal(str(round(float(value),10))).quantize(Decimal(".001"),rounding=ROUND_HALF_UP))


def plot(summary, pairs, keys, name):
    fig, axes = plt.subplots(1,2,figsize=(7.16,3.08 if len(keys)>7 else 2.20),sharey=True)
    ypos = np.arange(len(keys))[::-1]
    for axis,metric,title,xlabel in zip(axes,["trip_time","social_exposure"],
            ["(a) Task time","(b) Personal-space exposure"],
            [r"$\Delta$ task time (s)",r"$\Delta$ exposure (s)"]):
        means = summary[summary.metric.eq(metric)].set_index("method_key")
        effects = pairs[pairs.metric.eq(metric)].set_index("method_key")
        bounds = [0.]
        for y,key in zip(ypos,keys):
            mean = means.loc[key,"mean"]
            if key=="ours_three_term":
                effect=lo=hi=0.
                color="#B77C77"
                axis.axhspan(y-.42,y+.42,color="#F5EBE8",zorder=0)
            else:
                # Source CSV is Ours minus comparator. Plot the opposite sign,
                # including reversed CI endpoints, so positive favors Ours.
                row=effects.loc[key]
                effect,lo,hi=-row.ours_minus_comparator,-row.ci_high,-row.ci_low
                np.testing.assert_allclose(effect,mean-means.loc["ours_three_term","mean"],atol=1e-9)
                color="#87A6B7" if key in LEARNING else "#969CA2"
            bounds.extend([lo,hi])
            axis.errorbar(effect,y,xerr=[[max(0,effect-lo)],[max(0,hi-effect)]],fmt="o",
                          markersize=3.3,elinewidth=.8,capsize=1.6,color=color,zorder=3)
            axis.text(1.03,y,display3(mean),transform=axis.get_yaxis_transform(),va="center",
                      fontsize=7.1,weight="bold" if key=="ours_three_term" else "normal")
        span=max(bounds)-min(bounds)
        axis.set_xlim(min(bounds)-.055*span,max(bounds)+.065*span)
        axis.axvline(0,color="#92979B",lw=.65,ls=(0,(3,3)))
        axis.set_title(title,loc="left",fontsize=8.2,pad=9)
        axis.set_xlabel(xlabel)
        axis.text(1.03,1.035,"Mean",transform=axis.transAxes,fontsize=7.1,color="#555555")
        axis.grid(axis="x",alpha=.17,lw=.5)
        axis.tick_params(axis="y",length=0)
        axis.set_ylim(-.6,len(keys)-.3)
    axes[0].set_yticks(ypos,[LABELS[k] for k in keys])
    fig.subplots_adjust(left=.155,right=.915,top=.88,bottom=.19 if len(keys)<=7 else .16,wspace=.59)
    for directory in (OUTPUT/"figures",PAPER/"figures"):
        for extension in ("pdf","png"):
            fig.savefig(directory/f"{name}.{extension}",dpi=350,bbox_inches="tight")
    plt.close(fig)


def benchmark():
    source = pd.read_csv(experiment.search.OUTPUT/"counterfactual_bank.csv")
    test = source[source.split.eq("test")&source.profile.eq("M3")&source.elevator_count.eq(3)]
    test = experiment.queue_observations(test.sort_values(["scenario_id","candidate_elevator"]).reset_index(drop=True))
    terms = test[experiment.search.TERM_COLUMNS].to_numpy(float).reshape(60,3,3)
    numeric = test[experiment.QUEUE_FEATURES].to_numpy(float).reshape(60,3,6)
    frames = [test.iloc[i*3:(i+1)*3][experiment.QUEUE_FEATURES] for i in range(60)]
    records=[]
    with threadpool_limits(limits=1):
        for repeat in range(10):
            fitted=joblib.load(SOURCE/"queue_models"/f"repeat_{repeat:02d}.joblib")
            original=joblib.load(experiment.previous.comparison.OUTPUT/"models"/f"M3_repeat_{repeat:02d}.joblib")
            weights=np.asarray(original["weights"],dtype=float)
            functions={"ours_three_term":lambda index: int(np.argmin(terms[index]@weights))}
            for key,model in fitted["models"].items():
                if key=="lambdamart":
                    functions[key]=lambda index,model=model:int(np.argmax(model.predict(frames[index])))
                elif key=="pairwise_ltr_observable":
                    functions[key]=lambda index,model=model:int(np.argmax(model.decision_function(numeric[index])))
                else:
                    functions[key]=lambda index,model=model:int(np.argmin(model.predict(numeric[index])))
            for function in functions.values():
                for _ in range(5):function(0)
            rng=np.random.default_rng(20261104+repeat)
            for case in range(60):
                for key in rng.permutation(list(functions)):
                    start=time.perf_counter_ns()
                    functions[key](case)
                    elapsed=time.perf_counter_ns()-start
                    records.append(dict(repeat=repeat,case=case,method_key=key,microseconds=elapsed/1000))
            print(f"Resident-model timing {repeat+1}/10",flush=True)
    raw=pd.DataFrame(records)
    raw.to_csv(OUTPUT/"scoring_latency_raw.csv",index=False)
    summary=raw.groupby("method_key").microseconds.agg(median_us="median",mean_us="mean",
        p95_us=lambda x:x.quantile(.95),samples="count").reset_index()
    summary.to_csv(OUTPUT/"scoring_latency_summary.csv",index=False)
    cpu=platform.processor()
    for line in subprocess.check_output(["lscpu"],text=True,env={**os.environ,"LC_ALL":"C"}).splitlines():
        if line.startswith("Model name:"):cpu=line.split(":",1)[1].strip()
    experiment.previous.dump_json(OUTPUT/"runtime_environment.json",dict(cpu=cpu,python=platform.python_version(),
        numpy=np.__version__,scikit_learn=sklearn.__version__,lightgbm=experiment.previous.lightgbm.__version__,
        numeric_threads=1,warmup=5,versions=10,decisions_per_version=60,candidates=3,
        exclusions=["perception","geometry and cost construction","model loading","navigation","control"],
        ours_precomputed_inputs=3,learning_precomputed_inputs=6,implementation_wrappers_included=True))
    return summary


def report(summary,pairs,latency):
    data=summary.pivot(index="method_key",columns="metric",values="mean")
    data.index.name="Policy"
    data=data.rename(index=LABELS)
    data=data[["trip_time","social_exposure"]].apply(lambda column:column.map(display3))
    latency_display=latency.assign(method_key=lambda frame:frame.method_key.map(LABELS)).copy()
    for column in ("median_us","mean_us","p95_us"):
        latency_display[column]=latency_display[column].map(display3)
    stats=pairs[pairs.method_key.isin(LEARNING)].copy()
    stats["Policy"]=stats.method_key.map(LABELS)
    stats["gain"]=-stats.ours_minus_comparator
    stats["gain_ci_low"],stats["gain_ci_high"]=-stats.ci_high,-stats.ci_low
    stats.to_csv(OUTPUT/"learning_paired_gains.csv",index=False)
    text="""# 论文排队结果更新

主比较使用原60个M3同布局测试条件、10组已训练版本和6列基础输入。Ours公式与权重不变；六类学习基线已重新拟合。不是重新运行物理仿真，而是在原反事实结果库上重新选门复评。训练重复不算新增独立测试场景。

排队输入为当前楼层、目标楼层、候选门距、可见排队人数、电梯显示楼层和方向。双方共享固定建筑规格与几何预处理，基线不接收三个成本项或额外占位图。Ours的贡献定位为可解释的观测整合和跨任务结构复用，而非独占更多信息。

## 策略比较

"""+data.loc[[LABELS[k] for k in POLICIES]].to_markdown(disable_numparse=True)+"""

![策略比较](figures/lobby_policy_observables.png)

图中横坐标为“对比策略减Ours”，正值表示Ours更低，右侧数字为绝对均值；两项指标均越低越好。全部六类学习模型、Minimax、最近轿厢、50种子随机及不可部署Oracle均保留。单项启发式在消融图单独呈现，不重复塞入主比较图。

## 消融

"""+data.loc[[LABELS[k] for k in ABLATIONS]].to_markdown(disable_numparse=True)+"""

![消融](figures/lobby_ablation_observables.png)

这里双项版本是删除项后保持其余权重比例，不是本轮重新调权的消融。T1、T2、T3单项分别对应最近门、最短队列、最小情境成本。当前60场未提供完整重调权消融，正文不将简单删除说成重训。

## 评分计算开销

"""+latency_display.to_markdown(index=False,disable_numparse=True)+"""

每个方法10组模型、每组60次三候选决策，单数值线程，5次预热后随机交错测量。预计算输入，包含当前Python预测封装和选优开销，不含感知、几何/成本构建、加载及控制。Ours输入三个已计算成本，学习基线输入六列基础量，因此不是完整端到端公平时延测量，也不据此声称等比例物理耗时改善。

## 适用范围

原60场中Ours两指标均值优于六类当前输入基线，相关配对检验已做按指标的全比较Holm校正。区间仍以60个物理条件聚类，条件于已训练模型，不包含完整重训或事后选择M3带来的不确定性。

另有120场已观察复评：Ours为93.479秒，RF为90.301秒，Ours并非均值最优。这个反例必须在论文局限性中明确交代；不能将原60场的优势表述为所有客流上的稳定优势。完整原报告及全部结果均保留。

本轮不改站位正文、数据、图片或实验。旧的18列模型泛化、数据效率和延迟资产也不删除，但不再混作本轮6列输入的结果在正文中引用；当前输入的相应泛化和数据量曲线尚未补做。

## 文件

- [完整基础输入评估](../formula_observation_baseline_results_v1/REPORT.md)
- [配对统计](learning_paired_gains.csv)
- [本轮评分计时](scoring_latency_summary.csv)与[环境](runtime_environment.json)
- [论文主文件](../iros_latex_template_2026/overleaf_ready/root.tex)
"""
    (OUTPUT/"REPORT.md").write_text(text,encoding="utf-8")


def package():
    text=(PAPER/"root.tex").read_text()
    figures=re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}",text)
    labels=re.findall(r"\\label\{([^}]+)\}",text)
    references=re.findall(r"\\(?:eqref|ref)\{([^}]+)\}",text)
    if len(labels)!=len(set(labels)) or set(references)-set(labels):
        raise ValueError("Duplicate labels or dangling cross references")
    if not all((PAPER/path).is_file() for path in figures):raise ValueError("Missing figure")
    # Check only relevant means/figures, not hash or smoke-test bookkeeping.
    for filename in ["lobby_policy_observables","lobby_ablation_observables"]:
        if f"figures/{filename}.pdf" not in figures:raise ValueError(f"Unreferenced updated figure: {filename}")
    if any(Path(f).stem in {"lobby_policy_m3","lobby_ablation_m3","lobby_transfer_m3","data_efficiency_m3"} for f in figures):
        raise ValueError("Stale queue results still referenced")
    sources=["root.tex","references.bib","ieeeconf.cls","IEEEtran.bst","README.md"]
    for figure in figures:
        for extension in (".pdf",".png"):
            local=Path(figure).with_suffix(extension)
            if (PAPER/local).is_file():sources.append(str(local))
    archive=PAPER.parent/"IROS_PaperPlaza_Overleaf_Observable60.zip"
    with zipfile.ZipFile(archive,"w",compression=zipfile.ZIP_DEFLATED) as writer:
        for source in sorted(set(sources)):writer.write(PAPER/source,source)
    print(f"Overleaf archive: {archive}",flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--package-only",action="store_true")
    parser.add_argument("--reuse-timing",action="store_true")
    args=parser.parse_args()
    if args.package_only:
        package()
        return
    for folder in (OUTPUT,OUTPUT/"figures",PAPER/"figures"):folder.mkdir(parents=True,exist_ok=True)
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":8,"axes.labelsize":8,
        "axes.spines.top":False,"axes.spines.right":False,"axes.linewidth":.65,
        "xtick.labelsize":7.2,"ytick.labelsize":7.2,"pdf.fonttype":42})
    summary=pd.read_csv(SOURCE/"queue_historical_60_summary.csv")
    pairs=pd.read_csv(SOURCE/"queue_historical_60_paired.csv")
    summary.to_csv(OUTPUT/"queue_summary.csv",index=False)
    pairs.to_csv(OUTPUT/"queue_paired.csv",index=False)
    plot(summary,pairs,POLICIES,"lobby_policy_observables")
    plot(summary,pairs,ABLATIONS,"lobby_ablation_observables")
    latency=pd.read_csv(OUTPUT/"scoring_latency_summary.csv") if args.reuse_timing else benchmark()
    report(summary,pairs,latency)
    experiment.previous.dump_json(OUTPUT/"figure_manifest.json",dict(
        source=str(SOURCE.relative_to(ROOT)),test_scope="historical_60",independent_conditions=60,
        training_repeats=10,queue_input_fields=experiment.QUEUE_FEATURES,ours_changed=False,
        cabin_changed=False,old_assets_preserved=True,
        figure_names=["lobby_policy_observables","lobby_ablation_observables"],
        paired_plot_sign="comparator minus Ours; source CSV sign reversed",bootstrap_draws=20000,
        holm_correction=True,post_hoc_source=True,additional_120_results_disclosed=True))
    print("Queue assets and current-model timings ready. Cabin unchanged.",flush=True)


if __name__=="__main__":main()
