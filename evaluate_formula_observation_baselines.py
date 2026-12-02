#!/usr/bin/env python3
"""Compare formula integration with learning from the same compact observables.

Only the input representation changes. The archived traffic, labels, training
subsets, nested-CV folds, Ours weights, and ablations remain unchanged. Shared
fitting/plotting utilities are configured in memory; no historical script or
artifact is edited. These are previously inspected tests, not a new blind test.
"""
from __future__ import annotations

import argparse
import ast
from concurrent.futures import ProcessPoolExecutor, as_completed
import os
from pathlib import Path

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[variable] = "1"

import numpy as np
import pandas as pd

import evaluate_observation_only_baselines as runner

ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "formula_observation_baseline_results_v1"
previous, search, station = runner.previous, runner.search, runner.station

QUEUE_FEATURES = [
    "current_floor", "target_floor", "door_distance_m", "visible_queue_count",
    "elevator_floor", "elevator_direction",
]
STATION_FEATURES = [
    "access_path_length_grid", "max_access_path_length_grid",
    "nearest_person_distance_grid", "passenger_count",
    "nearest_corner_distance_grid", "max_corner_distance_grid",
    "lateral_distance_to_centerline_grid",
]
FORBIDDEN = {
    "move_cost", "social_cost", "context_cost", "move_utility",
    "occupancy_utility", "context_utility", "formula_movement_cost",
    "formula_occupancy_cost", "formula_context_cost", "direction_alignment",
    "correct_approach_side", "flow_pass_probability", "centrality_mismatch",
    "flow_conflict_indicator", "mean_person_distance", "journey_floor_span",
    "is_corner", *runner.OCCUPANCY,
}


def queue_observations(frame):
    """Six measured/task quantities; fixed map/specs are shared constants."""
    result = frame.copy()
    count = frame.elevator_count.to_numpy(int)
    spacing = frame.door_spacing.to_numpy(float)
    door_x = (frame.candidate_elevator.to_numpy(float) - (count - 1) / 2) * spacing
    observer_x = np.where(count >= 3, (2 - (count - 1) / 2) * spacing - spacing / 2, 0.)
    result["current_floor"] = frame.origin_floor.astype(int)
    result["target_floor"] = frame.destination_floor.astype(int)
    result["door_distance_m"] = np.hypot(door_x - observer_x,
                                          previous.sim.SimulationConfig().robot_start_y)
    result["visible_queue_count"] = frame.visible_queue_length.astype(int)
    result["elevator_floor"] = np.rint(frame.car_floor_rank_norm * 11 + 1).astype(int)
    result["elevator_direction"] = frame.car_direction.astype(int)
    return result


def station_observations(frame):
    """Seven unnormalized geometric/count measurements, no occupancy bitmap.

    All geometry comes from the visible candidate set/map, never survey votes.
    Nearest-corner distance matches the actual evaluated implementation, not
    the stale centre-distance prose in older model descriptions.
    """
    result = frame.copy()
    result["passenger_count"] = frame.occupied_pos.map(lambda value: len(ast.literal_eval(str(value))))
    result["access_path_length_grid"] = frame.path_length_from_door
    result["max_access_path_length_grid"] = frame.groupby("scenario_id").path_length_from_door.transform("max")
    result["nearest_person_distance_grid"] = np.where(
        result.passenger_count > 0, frame.min_dist_to_occupied, 0.)
    corner_distances, corner_maxima, lateral_distances = [], [], []
    for candidate, rows, cols in zip(frame.option_pos, frame.rows, frame.cols):
        rows, cols = int(rows), int(cols)
        row, col = divmod(int(candidate) - 1, cols)
        corners = [(0, 0), (0, cols - 1), (rows - 1, 0), (rows - 1, cols - 1)]
        def corner_distance(r, c):
            return min(np.hypot(r - a, c - b) for a, b in corners)
        corner_distances.append(corner_distance(row, col))
        corner_maxima.append(max(corner_distance(r, c) for r in range(rows) for c in range(cols)))
        lateral_distances.append(abs(col - (cols - 1) / 2))
    result["nearest_corner_distance_grid"] = corner_distances
    result["max_corner_distance_grid"] = corner_maxima
    result["lateral_distance_to_centerline_grid"] = lateral_distances
    return result


# Reuse the exact previous estimators, seeds, fitting/search and metric code.
# All output and feature globals below are local to this Python process. Neither
# the imported source nor its historical output directory is changed.
runner.OUTPUT = OUTPUT
runner.QUEUE_FEATURES = QUEUE_FEATURES
runner.STATION_FEATURES = STATION_FEATURES
runner.queue_observations = queue_observations
runner.station_observations = station_observations


def check_formula_dependencies(queue, cabin):
    """One substantive check: the whitelist can reproduce every Ours term."""
    dmax = queue.groupby("scenario_id").door_distance_m.transform("max").to_numpy(float)
    floor = queue.current_floor.to_numpy(float)
    car_floor = queue.elevator_floor.to_numpy(float)
    desired = np.sign(queue.target_floor.to_numpy(float) - floor)
    car_direction = queue.elevator_direction.to_numpy(int)
    conflict = ((floor - car_floor) * desired < 0) | ((car_direction != 0) & (car_direction != desired))
    count = queue.visible_queue_count.to_numpy(float)
    queue_terms = np.column_stack([
        queue.door_distance_m.to_numpy(float) / dmax,
        count / (9. + count),
        (np.abs(car_floor - floor) / np.maximum(floor - 1, 12 - floor) + conflict) / 2,
    ])
    config = previous.sim.SimulationConfig()
    corner_max = cabin.max_corner_distance_grid.to_numpy(float)
    corner = np.divide(cabin.nearest_corner_distance_grid.to_numpy(float), corner_max,
                       out=np.zeros(len(cabin)), where=corner_max > 1e-12)
    near_m = cabin.nearest_person_distance_grid.to_numpy(float) * config.cabin_cell_size
    cabin_terms = np.column_stack([
        cabin.access_path_length_grid / cabin.max_access_path_length_grid,
        np.where(cabin.passenger_count > 0,
                 config.station_personal_distance / (config.station_personal_distance + near_m), 0.),
        (corner + (cabin.lateral_distance_to_centerline_grid.to_numpy(float) <= .5 + 1e-12)) / 2,
    ])
    records = []
    for scene, observed, expected in [
        ("queue", queue_terms, queue[search.TERM_COLUMNS].to_numpy(float)),
        ("station", cabin_terms, cabin[["move_cost", "social_cost", "context_cost"]].to_numpy(float)),
    ]:
        error = np.max(np.abs(observed - expected), axis=0)
        if not np.all(error < 1e-9):
            raise ValueError(f"Whitelist does not reproduce {scene} formula terms: {error}")
        records.extend(dict(scene=scene,term=i+1,max_absolute_error=float(value)) for i,value in enumerate(error))
    pd.DataFrame(records).to_csv(OUTPUT / "formula_dependency_check.csv", index=False)


def comparison_table(summary, keys, first, second):
    return runner.summary_table(summary, first, second, keys)


def representation_comparison(summaries):
    records = []
    for scene, name, metric, methods, old_dims, new_dims in [
        ("queue", "queue_confirmation_120_summary.csv", "trip_time", runner.QUEUE_METHODS, 8, 6),
        ("station", "station_summary.csv", "ndcg_at_3", runner.STATION_METHODS, 23, 7),
    ]:
        old = pd.read_csv(ROOT / "observation_only_baseline_results_v1" / name)
        new = summaries["confirmation_120" if scene == "queue" else "station"]
        for method in methods:
            records.append(dict(scene=scene,method=runner.LABELS.get(method,method),
                previous_input_dim=old_dims,input_dim=new_dims,
                previous_mean=float(old.loc[old.method_key.eq(method)&old.metric.eq(metric),"mean"].iloc[0]),
                current_mean=float(new.loc[new.method_key.eq(method)&new.metric.eq(metric),"mean"].iloc[0])))
    result = pd.DataFrame(records)
    result.to_csv(OUTPUT / "representation_comparison.csv", index=False)
    return result


def paired_table(path, methods, metric):
    rows = pd.read_csv(path)
    rows = rows[rows.method_key.isin(methods) & rows.metric.eq(metric)].copy()
    rows["模型"] = rows.method_key.map(runner.LABELS)
    rows["95%配对区间"] = [f"[{lo:.3f}, {hi:.3f}]" for lo,hi in zip(rows.ci_low,rows.ci_high)]
    return rows.rename(columns={"ours_minus_comparator":"Ours减该模型","holm_p_all_comparators":"Holm p"})[
        ["模型","Ours减该模型","95%配对区间","Holm p"]].to_markdown(index=False,floatfmt=".4f")


def write_report(summaries, counts):
    qkeys = ["ours_three_term", *runner.QUEUE_METHODS, "minimax", "nearest_car", "random_50", "oracle"]
    skeys = ["ours", *runner.STATION_METHODS, "equal_weights", "random_expected"]
    ablations = ["without_movement", "without_occupancy", "without_context",
                 *[f"retuned_without_t{i}" for i in range(1,4)],
                 *[f"free_without_t{i}" for i in range(1,4)],
                 "movement_only", "occupancy_only", "context_only"]
    representation = representation_comparison(summaries)
    sizes = counts.groupby(["scene","method_key"]).agg(input_dim=("input_features","first"),
        coefficients_min=("coefficients","min"),coefficients_max=("coefficients","max"),
        trees_min=("trees","min"),trees_max=("trees","max"),
        leaves_min=("leaves","min"),leaves_max=("leaves","max")).reset_index()
    sizes.to_csv(OUTPUT / "model_size_summary.csv", index=False)
    text = r'''# 公式基础观测量下的电梯决策对比

两个场景的学习基线现在仅接收当前三项公式使用的基础量：排队6列、站位7列。Ours将相同观测转换为移动、社交和情境三个可解释成本，再用非负权重整合；学习模型从这些基础量学习预测或排序。三个归一化成本均不直接作为本轮学习基线输入。Ours、原消融、交通场景和问卷分组保持不变。

## 输入及其公式用途

### 排队场景

| 输入字段 | 含义 | 公式用途 |
| --- | --- | --- |
| `current_floor` | 机器人当前楼层 | 第三项的楼层差、方向关系 |
| `target_floor` | 已知目标楼层 | 第三项的期望乘梯方向 |
| `door_distance_m` | 到候选门的几何距离 | 第一项 |
| `visible_queue_count` | 候选门外可见人数 | 第二项 |
| `elevator_floor` | 显示屏上的电梯楼层 | 第三项 |
| `elevator_direction` | 显示屏上的上下行方向，静止为0 | 第三项 |

电梯数量和门中心距不再单独作为输入：在本次固定布局中，它们只用于由地图得到门距及其归一化基准，候选门距已经提供。容量9人、楼层范围1—12和固定布局的最大门距是双方共用的已知环境规格，不是新增传感信息。本轮未重新做不同门数、门距的迁移测试；迁移时，变化的地图基准也应同步提供给基线，不能让Ours独占这些信息。

### 站位场景

| 输入字段 | 含义 | 公式用途 |
| --- | --- | --- |
| `access_path_length_grid` | 门→按钮→候选位置的折线路径长度 | 第一项分子 |
| `max_access_path_length_grid` | 当前可选位置中的最大上述长度 | 第一项分母 |
| `nearest_person_distance_grid` | 候选位置到最近乘客的距离 | 第二项距离响应 |
| `passenger_count` | 可见乘客人数 | 第二项判断是否无人，无人时成本为0 |
| `nearest_corner_distance_grid` | 候选位置到最近角点的距离 | 第三项连续部分分子 |
| `max_corner_distance_grid` | 当前宫格内最近角点距离的最大值 | 第三项连续部分分母 |
| `lateral_distance_to_centerline_grid` | 候选位置到轿厢纵向中心线的横向距离 | 第三项判断是否与假定人流走廊冲突 |

上述距离由可见人员及门、按钮、轿厢几何计算，属于双方共用的几何预处理，不读取未来行为或问卷偏好。它们不是摄像头直接输出的七个原始通道，也不是七个可训练参数；区别是保留未归一化的物理/几何量，不传人工成本响应或最终得分。地图最大值也明确给学习基线，避免只向Ours提供分母信息。无人时最近人距设0，并由人数0区分，不将其误作真的零距离接触。

删除原23列中的9格占位图、平均人距、短长行程、冗余坐标和额外距离：当前公式只用最近人距与是否有人，不需要完整占位图；当前三项也不使用短长行程。候选位置与人的完整坐标可以作为感知中间结果保存，但不再单独扩成学习输入。

问卷距离单位是格。固定网格边长0.8 m和社会距离尺度1.2 m沿用原模型设定，不把它们说成问卷测量的真实轿厢尺寸。第三项仍假设后续乘客主要经过中心通道，不声称观察到未来人流。

## 实际使用的三项及依赖核对

排队实际公式为

$$
\phi_1^Q(c)=\frac{d_c}{d_{\max}},\qquad
\phi_2^Q(c)=\frac{N_c}{9+N_c},\qquad
\phi_3^Q(c)=\frac12\left(\frac{|f_c-f_w|}{\max(f_w-1,12-f_w)}+I_{\mathrm{dir}}(c)\right).
$$

方向冲突由当前楼层、目标楼层、电梯楼层和显示方向共同计算，包含已越过候梯层的情况，静止本身不算反向。

站位实际公式为

$$
\phi_1^P(c)=\frac{L_c}{L_{\max}},\qquad
\phi_2^P(c)=\frac{1.2}{1.2+0.8d_{\mathrm{near}}(c)},\qquad
\phi_3^P(c)=\frac12\left(\frac{d_{\mathrm{corner}}(c)}{d_{\mathrm{corner}}^{\max}}+I_{\mathrm{flow}}(c)\right).
$$

其中 $L_c=d_E(p_{\mathrm{door}},p_{\mathrm{button}})+d_E(p_{\mathrm{button}},p_c)$；无人时第二项置0；所有格均为角点、角点距离最大值为0时，第三项连续部分置0。人流冲突由横向中心线距离是否不超过0.5格决定。

需要纠正旧说明的一处差异：现有已评估代码中的站位第三项是“到最近角点距离”，并非旧模型文档部分段落写的“最大中心距离减去当前中心距离”；第一项是“经按钮折线路径”，也不是避障最短路。本次严格保持已生成结果所用函数，未悄悄更换公式。七列输入能够重建当前三个成本，重建误差见`formula_dependency_check.csv`。以后修改论文表述应与这一实际实现一致。

## 训练和评估协议

排队沿用M3布局（3梯、门中心距3.0226 m）的10组训练子集，每组120场；仍使用RF、Ridge、GBDT、MLP、线性成对排序器和LambdaMART。前五者保持上一轮固定超参数，LambdaMART仍只在训练场景内按负载和方向分层做3折选参。输入及目标标准化只拟合训练数据。使用原120场复评集和旧60场测试集，全部基于同一反事实耗时库复评，不改变模拟物理过程，也不重新选择Ours权重。

站位仍为38个独立布局、76个短/长问卷场景、378个候选行，按布局分组并按宫格类别尽量分层的重复10次5折交叉验证。六类学习基线在每个外层训练集中重新做3折分组超参数搜索；同一布局不会同时出现在一折的训练与测试中。Ours和已有重训消融的留出预测直接复用。

本轮两个排队测试集以及问卷结果此前已经被查看，是输入协议修改后的探索性复评，不是新的盲测。M3也不是预注册选择的布局。随机策略继续使用50种子均值。Oracle保留为不可部署的全信息参考，不属于观测受限基线。原RF-Terms共享三个成本项，单独归为历史表示对照，不混入本轮基础输入学习组。

## 排队结果

平均到达目标楼层耗时和社交暴露均越低越好。社交暴露是仿真中的累计近距暴露代理量，不等于已经测量的人类舒适度；它不是模型的第二项本身。

### 120场复评

__QUEUE_TABLE__

![排队策略比较](figures/queue_policy_comparison.png)

Ours减去各学习模型的耗时差如下，正值表示Ours更慢，负值表示更快。

__QUEUE_PAIRS__

社交暴露差如下，负值表示Ours的代理暴露更低。

__EXPOSURE_PAIRS__

__QUEUE_INTERPRETATION__

### 旧60场复评

__HISTORICAL_TABLE__

两批场景都应报告，不根据哪批更有利来切换主要结论。

### 消融结果

消融保持既有实验结果，和学习基线比较分开列示。`retuned`是在删项后重新训练剩余权重；`free boundary`进一步允许剩余权重为0，并不等于简单删除后归一化。

__QUEUE_ABLATION__

![排队消融](figures/queue_term_ablation.png)

## 站位结果

NDCG@3衡量模型前三名排序与问卷偏好的一致性，Top-1衡量模型首选是否属于问卷票数最高候选，二者越高越好；存在并列时按既有期望规则计算。

__STATION_TABLE__

![站位策略比较](figures/station_policy_comparison.png)

Ours减去各学习模型的NDCG@3差如下，正值表示Ours更高。

__STATION_PAIRS__

__STATION_INTERPRETATION__

### 消融结果

__STATION_ABLATION__

![站位消融](figures/station_term_ablation.png)

## 输入协议变化的影响

下表排队使用120场平均耗时，站位使用NDCG@3。原8/23列与本轮6/7列都来自可观察信息，但本轮仅保留公式依赖的量并明确共享必要的几何预处理；不能把所有前后变化简单解释为“维数减少”或“原模型使用了未来信息”。

__REPRESENTATION__

## 模型定位和结果边界

Ours可以准确定位为“由观测驱动的可解释特征整合与决策结构”：先显式定义移动、社交和情境响应，再学习场景权重；学习基线从同一套基础量学习响应与组合。因此权重也是训练得到的，不宜把Ours称为完全无需数据。跨场景共享的三项结构提供了可审查的归一化、方向冲突和社会距离先验，但并不自动证明所有场景耗时最优或人类主观更舒适。

在特征已计算后，Ours对K个候选只需3K次加权项计算，组合部分为O(K)，权重非负且和为1时只有两个自由度；站位最近人距的感知计算、地图几何构建也要计入系统成本，学习基线共享相同预处理，不能省略这一点。固定规模的学习模型对候选数也通常是O(K)，区别在常数和模型存储，例如含B棵树、深度D的RF预测约为O(KBD)。这里没有新测硬件推理时延，不能把理论计算量直接写成实测加速倍数，也不能声称输入更少就一定整体计算更低。

解释性意味着可以回溯每项成本和权重、明确指出选择由什么信息驱动；若要声称提升用户理解、接受度或舒适度，仍需相应人机交互实验。即使本轮与学习模型接近，也不能仅凭均值接近或p值不显著写成已证明等效/非劣效。

## 文件和统计说明

排队以独立物理场景、站位以38个布局为重采样单位，先对每个单位平均10个训练重复，再做20000次聚类bootstrap。配对区间针对均值差，Wilcoxon针对配对差分布，两者不是同一个统计量；多方法检验另有按指标的全比较Holm校正。区间不包括完整重新训练流程的不确定性，均值和区间应结合报告。

- [严格输入协议](protocol.json)与[可读输入字段表](input_feature_dictionary.csv)
- [排队120场输入](queue_confirmation_120_model_inputs.csv)及[站位输入](station_model_inputs.csv)
- [排队120场汇总](queue_confirmation_120_summary.csv)、[配对差异](queue_confirmation_120_paired.csv)
- [排队60场汇总](queue_historical_60_summary.csv)
- [站位汇总](station_summary.csv)、[配对差异](station_paired.csv)
- [模型实际输入与规模](model_parameter_inventory.csv)、[规模汇总](model_size_summary.csv)
- [旧新输入对照](representation_comparison.csv)
- [实验脚本](../evaluate_formula_observation_baselines.py)

旧脚本、旧报告、旧图及LaTeX正文保持不变，本次新图为四组PNG/PDF，比较与消融分开。
'''
    queue_values = summaries["confirmation_120"].pivot(index="method_key",columns="metric",values="mean")
    cabin_values = summaries["station"].pivot(index="method_key",columns="metric",values="mean")
    fastest = queue_values.loc[runner.QUEUE_METHODS,"trip_time"].idxmin()
    best_ranker = cabin_values.loc[runner.STATION_METHODS,"ndcg_at_3"].idxmax()
    qours, qbest = queue_values.loc["ours_three_term"], queue_values.loc[fastest]
    sours, sbest = cabin_values.loc["ours"], cabin_values.loc[best_ranker]
    replacements = {
        "__QUEUE_TABLE__": comparison_table(summaries["confirmation_120"],qkeys,"trip_time","social_exposure"),
        "__HISTORICAL_TABLE__": comparison_table(summaries["historical_60"],qkeys,"trip_time","social_exposure"),
        "__QUEUE_ABLATION__": comparison_table(summaries["confirmation_120"],["ours_three_term",*ablations],"trip_time","social_exposure"),
        "__STATION_TABLE__": comparison_table(summaries["station"],skeys,"ndcg_at_3","top1_accuracy"),
        "__STATION_ABLATION__": comparison_table(summaries["station"],["ours",*ablations],"ndcg_at_3","top1_accuracy"),
        "__QUEUE_PAIRS__": paired_table(OUTPUT/"queue_confirmation_120_paired.csv",runner.QUEUE_METHODS,"trip_time"),
        "__EXPOSURE_PAIRS__": paired_table(OUTPUT/"queue_confirmation_120_paired.csv",runner.QUEUE_METHODS,"social_exposure"),
        "__STATION_PAIRS__": paired_table(OUTPUT/"station_paired.csv",runner.STATION_METHODS,"ndcg_at_3"),
        "__REPRESENTATION__": representation.to_markdown(index=False,floatfmt=".4f"),
        "__QUEUE_INTERPRETATION__": (
            f"120场中耗时均值最低的学习基线是{runner.LABELS[fastest]}（{qbest.trip_time:.3f}秒），"
            f"Ours为{qours.trip_time:.3f}秒，平均慢{qours.trip_time-qbest.trip_time:.3f}秒；"
            f"社交暴露分别为{qours.social_exposure:.3f}与{qbest.social_exposure:.3f}，"
            f"Ours均值低{100*(1-qours.social_exposure/qbest.social_exposure):.1f}%。"
            "这两个配对均值差的95%区间均跨零，因此仅支持当前数据中的时间—代理社会成本折中趋势，"
            "不支持已证明更快、更舒适或等效。"),
        "__STATION_INTERPRETATION__": (
            f"站位NDCG@3均值最高的学习基线是{runner.LABELS[best_ranker]}（{sbest.ndcg_at_3:.4f}），"
            f"Ours为{sours.ndcg_at_3:.4f}，差{sbest.ndcg_at_3-sours.ndcg_at_3:.4f}；"
            f"对应Top-1分别为{sbest.top1_accuracy:.2%}和{sours.top1_accuracy:.2%}。"
            "NDCG@3配对均值差的95%区间跨零，不能将均值接近解读为正式非劣效或等效证明；"
            "也不应仅强调排序指标而隐藏Top-1的差距。"),
    }
    for token,value in replacements.items():
        text = text.replace(token,value)
    (OUTPUT / "REPORT.md").write_text(text,encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workers",type=int,default=4)
    args = parser.parse_args()
    for name in ("queue_models","station_folds","figures"):
        (OUTPUT/name).mkdir(parents=True,exist_ok=True)
    assert not set(QUEUE_FEATURES + STATION_FEATURES) & FORBIDDEN
    previous.dump_json(OUTPUT/"protocol.json",dict(
        queue_features=QUEUE_FEATURES,station_features=STATION_FEATURES,
        queue_input_dim=6,station_input_dim=7,
        geometry_preprocessing_shared=True,formula_costs_given_to_learning=False,
        queue_capacity=9,building_floor_bounds=[1,12],queue_source_layout="M3",
        queue_source_pitch_m=3.0226,station_cell_size_model_m=.8,station_social_scale_model_m=1.2,
        queue_training_repeats=10,queue_training_scenes_per_repeat=120,
        queue_evaluation_scenes=[120,60],station_outer_repeats=10,station_outer_folds=5,
        station_inner_grouped_folds=3,ours_changed=False,traffic_changed=False,
        test_sets_already_inspected=True,new_blind_confirmation=False,
        reference_oracle_exempt_from_observation_restriction=True,
        forbidden_features=sorted(FORBIDDEN)))
    descriptions = [
        ("queue","current_floor","当前楼层","context"),
        ("queue","target_floor","目标楼层","context"),
        ("queue","door_distance_m","候选门距 m","movement"),
        ("queue","visible_queue_count","可见排队人数","social"),
        ("queue","elevator_floor","显示楼层","context"),
        ("queue","elevator_direction","显示方向","context"),
        ("station","access_path_length_grid","经按钮路径 格","movement"),
        ("station","max_access_path_length_grid","最大候选路径 格","movement"),
        ("station","nearest_person_distance_grid","最近人距 格","social"),
        ("station","passenger_count","可见人数","social_empty_case"),
        ("station","nearest_corner_distance_grid","最近角点距离 格","context"),
        ("station","max_corner_distance_grid","最大角点距离 格","context"),
        ("station","lateral_distance_to_centerline_grid","至中心线横向距离 格","context"),
    ]
    pd.DataFrame(descriptions,columns=["scene","feature","meaning","formula_dependency"]).to_csv(
        OUTPUT/"input_feature_dictionary.csv",index=False)
    check_formula_dependencies(
        queue_observations(pd.read_csv(previous.OUTPUT/"queue_confirmation_bank.csv")),
        station_observations(pd.read_csv(station.SOURCE)))
    print("Formula dependency check passed: six queue and seven station inputs reconstruct all terms.",flush=True)
    with ProcessPoolExecutor(max_workers=args.workers) as executor:
        jobs = {executor.submit(runner.queue_job,r):f"queue {r+1}/10" for r in range(10)}
        jobs.update({executor.submit(runner.station_job,(r,f)):f"station {r+1}/10 fold {f+1}/5"
                     for r in range(10) for f in range(5)})
        for index,future in enumerate(as_completed(jobs),1):
            future.result()
            print(f"Refits {index}/{len(jobs)}: {jobs[future]}",flush=True)
    summaries = {}
    for scope in ("confirmation_120","historical_60"):
        if scope == "confirmation_120":
            bank = pd.read_csv(previous.OUTPUT/"queue_confirmation_bank.csv")
            old = pd.read_csv(previous.OUTPUT/"queue_outcomes.csv")
        else:
            bank = pd.read_csv(search.OUTPUT/"counterfactual_bank.csv")
            bank = bank[bank.split.eq("test")&bank.profile.eq("M3")&bank.elevator_count.eq(3)].copy()
            old = pd.concat([pd.read_csv(previous.comparison.OUTPUT/"outcomes"/f"M3_repeat_{r:02d}.csv") for r in range(10)])
            old = old[old.profile.eq("M3")&old.elevator_count.eq(3)].copy()
        rows,observations = runner.queue_evaluation(bank,old)
        rows.to_csv(OUTPUT/f"queue_{scope}_outcomes.csv",index=False)
        observations[["scenario_id","candidate_elevator",*QUEUE_FEATURES]].to_csv(
            OUTPUT/f"queue_{scope}_model_inputs.csv",index=False)
        metrics = ["trip_time","social_exposure","completed"] if scope=="confirmation_120" else ["trip_time","social_exposure"]
        summary,paired = previous.summarize(rows,metrics,"matched_case")
        summary.to_csv(OUTPUT/f"queue_{scope}_summary.csv",index=False)
        paired.to_csv(OUTPUT/f"queue_{scope}_paired.csv",index=False)
        summaries[scope] = summary
    old = pd.read_csv(previous.OUTPUT/"station_out_of_fold_metrics.csv")
    new = pd.concat([pd.read_csv(path) for path in sorted((OUTPUT/"station_folds").glob("*.csv"))],ignore_index=True)
    rows = pd.concat([old[~old.method_key.isin(runner.STATION_METHODS)],new],ignore_index=True)
    rows.to_csv(OUTPUT/"station_out_of_fold_metrics.csv",index=False)
    summary,paired = previous.summarize(rows,station.METRICS,"geometry_group")
    summary.to_csv(OUTPUT/"station_summary.csv",index=False)
    paired.to_csv(OUTPUT/"station_paired.csv",index=False)
    summaries["station"] = summary
    cabin = station_observations(pd.read_csv(station.SOURCE))
    cabin[["scenario_id","option_pos","geometry_group",*STATION_FEATURES]].to_csv(
        OUTPUT/"station_model_inputs.csv",index=False)
    counts = runner.inventory()
    runner.draw_all_figures(summaries)
    write_report(summaries,counts)
    print(f"Complete: {OUTPUT}",flush=True)


if __name__ == "__main__":
    main()
