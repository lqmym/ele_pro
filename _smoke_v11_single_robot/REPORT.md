# 归一化统一三项模型实验报告

## 1. 最终模型

本次实验使用已经确认的归一化三项成本模型：

$$
J_s(c)=\sum_{k=1}^3 w_k^s\phi_k^s(c),\qquad
w_k^s\geq0,\qquad \sum_{k=1}^3w_k^s=1,\qquad
c_s^\ast=\arg\min_cJ_s(c).
$$

三个分项在两个场景中采用相同结构：

$$
\phi_1^s(c)=\frac{d_s(c)}{d_{s,\max}},\qquad
\phi_2^s(c)=\frac{\rho_s(c)}{1+\rho_s(c)},\qquad
\phi_3^s(c)=\frac{\delta_s(c)+\eta_sI_s(c)}{1+\eta_s}.
$$

本实验固定 $\eta_Q=\eta_P=1$，所以第三项直接化为

$$
\phi_3^s(c)=\frac{\delta_s(c)+I_s(c)}{2}.
$$

固定为 1 的依据是让连续位置不利程度和二值动态冲突在第三项内部等权，避免再引入一个缺乏现实标定依据的自由惩罚参数。外层 $w_3^s$ 仍由开发数据决定第三项相对另外两项的重要性。

### 排队场景

$$
\phi_1^Q(c)=\frac{d_{\rm door}(c)}{\max_j d_{\rm door}(j)},\qquad
\phi_2^Q(c)=\frac{N_Q(c)}{N_Q(c)+C},
$$

$$
\phi_3^Q(c)=\frac12\left[
\frac{|r(f_c)-r(f_{\rm wait})|}{n_{\max}}
+I_{\rm dir}(c)
\right].
$$

$I_{\rm dir}=0$ 仅当电梯位于正确一侧且显示方向等于机器人目标方向，否则为 1。第三项只使用单帧可见的楼层与方向，不读取调度接口、未来停靠、轿厢乘客目的地或三秒速度变化。排队人数只出现在第二项。

### 站位场景

$$
\phi_1^P(c)=\frac{d_{\rm path}(c)}{\max_j d_{\rm path}(j)},\qquad
\phi_2^P(c)=\frac{d_0}{d_{\rm near}(c)+d_0},
$$

$$
\phi_3^P(c)=\frac12\left[
\frac{d_{\rm center}^{\max}-d_{\rm center}(c)}{d_{\rm center}^{\max}}
+I_{\rm flow}(c)
\right].
$$

这里明确假设后续乘客会从门口经过轿厢中心区域。$I_{\rm flow}=1$ 表示候选格与门口—中心人流走廊相交；奇数列网格取中间一列，偶数列网格取中心线两侧两列。中心距离按实际 $R\times C$ 网格计算，因此不限于 3×3。

## 2. 固定参数与训练参数

| 参数 | 数值 | 来源与作用 |
|---|---:|---|
| 电梯容量 $C$ | 9 人 | 九宫格额定容量 |
| 社交半饱和距离 $d_0$ | 1.2 m | 当最近人员距离等于 $d_0$ 时第二项为 0.5 |
| 两场景第三项内部系数 $\eta_s$ | 1 | 连续位置冲突与二值动态冲突等权的中性设定 |
| 电梯门中心距 | 2.5 m | 当前三门走廊几何设定 |
| 机器人速度 | 0.9 m/s | 只进入真实仿真耗时，不进入归一化第一项 |
| 轿厢网格边长 | 0.8 m | 将宫格距离换算成实际距离 |

权重不是固定物理常数。排队经开发集近优筛选和独立稳定选择得到完整模型权重
$(0.100,0.600,0.300)$；站位开发集得到
$(0.200,0.700,0.100)$。两者均要求每项权重至少为 0.10，保证被称为“三项完整模型”的方案确实保留三项。排队只使用开发集平均耗时最小的诊断解为
$(0.150,0.600,0.250)$。该诊断解可能同样满足最小权重约束；它与推荐解的区别在于是否经过独立稳定选择。

## 3. 数据隔离与评价指标

- 排队先用 20 个独立开发场景形成近优权重短名单，再用 20 个不重叠的稳定选择场景按两集合合并均值确定权重；21 个独立场景只作最终消融和基线比较。普通时段占一半，上/下行高峰各占四分之一；低、中负载各占约 40%，高负载约 20%。首机器人方向、三梯兼容组合和初始运动状态保持平衡；每个场景使用唯一随机条件，bootstrap 以单场景聚类。
- 每个排队场景仅投放 1 个机器人；每种策略都从该场景完全相同的初始电梯、队列、载客和未来人流状态重新开始。不同场景独立生成目标楼层，上下行任务数最多相差 1。
- 排队主指标为该机器人释放至目标楼层的总耗时；同时报告 P95、场景完成时间、完成率和候梯阶段社交暴露。单机器人设计下，场景完成时间与该机器人总耗时相同。
- 站位直接使用 `training_dataset_merge_new_1102.csv` 的问卷数据。开发集有 31 个几何组，测试集完整留出 7 个几何组，并覆盖不同网格尺寸。
- 站位主指标为 NDCG@3，同时报告选择遗憾、Top-1 准确率和加权成对准确率。
- 排队权重选择只使用开发集和稳定选择集，站位权重只使用其开发集；最终留出结果不用于回头替换权重。`candidate_accepted` 仅记录是否相对等权发生反转：排队为 **True**，站位为 **True**。
- 随机基线在每个固定测试场景上运行 20 个独立策略种子，先在场景内平均，再以物理场景为单位进行配对 bootstrap；不使用单次随机结果，也不把重复策略种子当作额外独立场景。

### 排队场景分布审计

| 集合 | 场景数 | 唯一种子 | 唯一物理内容 | 初始到达诊断极差均值 | 中位数 |
|---|---:|---:|---:|---:|---:|
| 开发集 | 20 | 20 | 20 | 20.712 s | 23.805 s |
| 稳定选择集 | 20 | 20 | 20 | 24.636 s | 27.203 s |
| 测试集 | 21 | 21 | 21 | 22.513 s | 25.393 s |

- 开发集负载分布：`{'high': 4, 'low': 8, 'medium': 8}`；稳定选择集：`{'high': 4, 'low': 8, 'medium': 8}`；测试集：`{'high': 4, 'low': 9, 'medium': 8}`。
- 开发集客流分布：`{'balanced': 10, 'down_peak': 5, 'up_peak': 5}`；测试集：`{'balanced': 11, 'down_peak': 5, 'up_peak': 5}`。
- 开发集 6 楼初始队列（每场三门合计）：`{'balanced': {'mean_per_scenario': 3.7, 'mean_per_door': 1.2333333333333334, 'minimum_total': 1, 'maximum_total': 6}, 'down_peak': {'mean_per_scenario': 7.8, 'mean_per_door': 2.6, 'minimum_total': 5, 'maximum_total': 10}, 'up_peak': {'mean_per_scenario': 7.6, 'mean_per_door': 2.533333333333333, 'minimum_total': 5, 'maximum_total': 11}}`；测试集：`{'balanced': {'mean_per_scenario': 4.090909090909091, 'mean_per_door': 1.3636363636363635, 'minimum_total': 2, 'maximum_total': 6}, 'down_peak': {'mean_per_scenario': 8.6, 'mean_per_door': 2.8666666666666667, 'minimum_total': 7, 'maximum_total': 11}, 'up_peak': {'mean_per_scenario': 9.4, 'mean_per_door': 3.1333333333333333, 'minimum_total': 6, 'maximum_total': 11}}`。普通时段每门只生成 0–3 人，高峰每门 1–5 人。
- 测试集初始轿厢载客：`{'balanced': {'mean_per_scenario': 8.0, 'mean_per_car': 2.6666666666666665, 'maximum_total': 14}, 'down_peak': {'mean_per_scenario': 8.8, 'mean_per_car': 2.9333333333333336, 'maximum_total': 22}, 'up_peak': {'mean_per_scenario': 11.4, 'mean_per_car': 3.8000000000000003, 'maximum_total': 16}}`；持续客流：`{'balanced': {'mean_per_scenario': 55.18181818181818, 'configured_rate_per_second': 0.0225}, 'down_peak': {'mean_per_scenario': 110.4, 'configured_rate_per_second': 0.045}, 'up_peak': {'mean_per_scenario': 107.2, 'configured_rate_per_second': 0.045}}`。任一轿厢均不以满载开始，容量不足只能由后续真实停靠和登梯逐步形成。
- 每个场景只有一个目标楼层，场景内目标唯一性检查：开发集为 **True**，测试集为 **True**。
- 开发集首机器人方向：`{'-1': 10, '1': 10}`；测试集：`{'-1': 11, '1': 10}`。
- 三梯兼容组合覆盖全部 8 种 C/X 模式，初始运动组合覆盖 7 种至少一梯移动的 M/I 模式；三个集合的两两物理内容哈希重叠为 `{'development_selection': 0, 'development_test': 0, 'selection_test': 0}`。

## 4. 完整消融设计

三项共有 $2^3-1=7$ 个非空组合。本次同时评估：完整 1+2+3、三个双项组合 2+3、1+3、1+2，以及三个单项 1、2、3。双项消融将完整模型中保留项的权重重新归一化；单项模型权重固定为 1。等权模型不是消融，而是额外参考。

## 5. 排队独立测试

| method | weight_move | weight_occupancy | weight_context | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | mean_makespan | completion_rate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Ours: learned unified three-term model | 0.1000 | 0.6000 | 0.3000 | 62.9595 | 143.6500 | 2.2439 | 62.9595 | 1.0000 |
| Diagnostic: development-only time-minimum weights | 0.1500 | 0.6000 | 0.2500 | 64.9238 | 143.6500 | 2.5179 | 64.9238 | 1.0000 |
| Reference: equal weights | 0.3333 | 0.3333 | 0.3333 | 67.9952 | 143.6500 | 3.1071 | 67.9952 | 1.0000 |
| Ablation: terms 2+3 (without movement) | 0.0000 | 0.6667 | 0.3333 | 62.9595 | 143.6500 | 2.2439 | 62.9595 | 1.0000 |
| Ablation: terms 1+3 (without occupancy) | 0.2500 | 0.0000 | 0.7500 | 62.9595 | 143.6500 | 2.2439 | 62.9595 | 1.0000 |
| Ablation: terms 1+2 (without context) | 0.1429 | 0.8571 | 0.0000 | 87.9595 | 153.1500 | 4.4734 | 87.9595 | 1.0000 |
| Ablation: term 1 only (movement) | 1.0000 | 0.0000 | 0.0000 | 90.5905 | 164.1500 | 5.7255 | 90.5905 | 1.0000 |
| Ablation: term 2 only (occupancy) | 0.0000 | 1.0000 | 0.0000 | 90.9238 | 161.9000 | 5.4976 | 90.9238 | 1.0000 |
| Ablation: term 3 only (context) | 0.0000 | 0.0000 | 1.0000 | 58.5905 | 112.4000 | 1.8411 | 58.5905 | 1.0000 |
| Baseline: minimax of three terms | 0.1000 | 0.6000 | 0.3000 | 67.9952 | 143.6500 | 3.1071 | 67.9952 | 1.0000 |
| Baseline: nearest elevator door | 0.3333 | 0.3333 | 0.3333 | 90.5905 | 164.1500 | 5.7255 | 90.5905 | 1.0000 |
| Baseline: shortest visible queue | 0.3333 | 0.3333 | 0.3333 | 90.9238 | 161.9000 | 5.4976 | 90.9238 | 1.0000 |
| Baseline: nearest car floor | 0.3333 | 0.3333 | 0.3333 | 93.6738 | 158.1500 | 6.3728 | 93.6738 | 1.0000 |
| Baseline: random choice | 0.3333 | 0.3333 | 0.3333 | 96.2583 | 181.9000 | 7.4078 | 96.2583 | 1.0000 |
| Lower bound: full-information one-step oracle | 0.3333 | 0.3333 | 0.3333 | 55.4833 | 112.4000 | 1.7069 | 55.4833 | 1.0000 |

配对差值定义为“对比方法减 Ours”；耗时为正表示 Ours 更快：

| method | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Ablation: term 1 only (movement) | 27.6310 | 10.9690 | 43.3429 | 3.4815 | 1.0591 | 6.7131 |
| Ablation: term 2 only (occupancy) | 27.9643 | 8.6030 | 44.3476 | 3.2537 | 1.3170 | 5.5798 |
| Ablation: term 3 only (context) | -4.3690 | -13.7083 | 0.6012 | -0.4029 | -1.3017 | 0.0621 |
| Ablation: terms 1+2 (without context) | 25.0000 | 8.6357 | 41.9399 | 2.2294 | 0.8768 | 4.1181 |
| Ablation: terms 1+3 (without occupancy) | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| Ablation: terms 2+3 (without movement) | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| Baseline: minimax of three terms | 5.0357 | 0.0000 | 12.5473 | 0.8632 | 0.0740 | 2.1219 |
| Baseline: nearest car floor | 30.7143 | 16.5512 | 51.0958 | 4.1289 | 0.9633 | 7.8959 |
| Baseline: nearest elevator door | 27.6310 | 7.5152 | 42.9580 | 3.4815 | 0.7376 | 5.8918 |
| Baseline: random choice | 33.2988 | 18.1370 | 48.2321 | 5.1639 | 2.9894 | 7.2219 |
| Baseline: shortest visible queue | 27.9643 | 12.3030 | 41.0643 | 3.2537 | 1.0016 | 6.2249 |
| Diagnostic: development-only time-minimum weights | 1.9643 | 0.0000 | 7.7330 | 0.2739 | 0.0000 | 0.8527 |
| Lower bound: full-information one-step oracle | -7.4762 | -17.3381 | -1.0155 | -0.5370 | -1.3062 | 0.0037 |
| Reference: equal weights | 5.0357 | 0.0170 | 13.1616 | 0.8632 | 0.0740 | 2.0115 |

### 排队消融解释

- Ablation: terms 2+3 (without movement)：对比方法减 Ours 为 0.000 s，95% CI [0.000, 0.000]；差异不显著。
- Ablation: terms 1+3 (without occupancy)：对比方法减 Ours 为 0.000 s，95% CI [0.000, 0.000]；差异不显著。
- Ablation: terms 1+2 (without context)：对比方法减 Ours 为 25.000 s，95% CI [8.636, 41.940]；完整模型显著更快。
- Ablation: term 1 only (movement)：对比方法减 Ours 为 27.631 s，95% CI [10.969, 43.343]；完整模型显著更快。
- Ablation: term 2 only (occupancy)：对比方法减 Ours 为 27.964 s，95% CI [8.603, 44.348]；完整模型显著更快。
- Ablation: term 3 only (context)：对比方法减 Ours 为 -4.369 s，95% CI [-13.708, 0.601]；差异不显著。

全信息单步 Oracle 使用仿真未来事件，只作为不可部署的性能下界；它不参与权重训练，也不代表现实中可调用的电梯接口。其余最近门、最短队列、最近轿厢楼层、随机和 minimax 均为可复现基线。

### 随机基线的重复策略种子

随机基线在每个固定物理场景上运行 20 个独立策略种子，不使用单次随机结果。其平均耗时为 96.258 s；相对 Ours 的单机器人配对差值为 33.299 s，95% CI 为 [18.137, 48.232] s。由于每场只有一个机器人，场景 makespan 增量与该总耗时差相同：33.299 s，95% CI 为 [20.399, 46.584] s；不再存在把八个串行任务平均后稀释差异的问题。

## 6. 站位独立测试

| method | weight_move | weight_occupancy | weight_context | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Ours: learned unified three-term model | 0.2000 | 0.7000 | 0.1000 | 0.9153 | 0.0510 | 0.7857 | 0.9151 |
| Ablation: terms 2+3 (without movement) | 0.0000 | 0.8750 | 0.1250 | 0.8756 | 0.1046 | 0.6429 | 0.8084 |
| Ablation: terms 1+3 (without occupancy) | 0.6667 | 0.0000 | 0.3333 | 0.7831 | 0.1397 | 0.4286 | 0.7245 |
| Ablation: terms 1+2 (without context) | 0.2222 | 0.7778 | 0.0000 | 0.8493 | 0.0946 | 0.6429 | 0.8578 |
| Ablation: term 1 only (movement) | 1.0000 | 0.0000 | 0.0000 | 0.6522 | 0.1529 | 0.4286 | 0.5663 |
| Ablation: term 2 only (occupancy) | 0.0000 | 1.0000 | 0.0000 | 0.8048 | 0.1155 | 0.5714 | 0.7205 |
| Ablation: term 3 only (context) | 0.0000 | 0.0000 | 1.0000 | 0.8057 | 0.1844 | 0.3929 | 0.7180 |
| Reference: equal weights | 0.3333 | 0.3333 | 0.3333 | 0.8890 | 0.0736 | 0.5714 | 0.8099 |

配对差值定义为“对比方法减 Ours”；NDCG@3 为负表示 Ours 更高：

| method | delta_ndcg_at_3 | delta_ndcg_at_3_ci_low | delta_ndcg_at_3_ci_high | delta_choice_regret | delta_choice_regret_ci_low | delta_choice_regret_ci_high | delta_top1_accuracy | delta_top1_accuracy_ci_low | delta_top1_accuracy_ci_high |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Ablation: term 1 only (movement) | -0.2630 | -0.4322 | -0.1141 | 0.1019 | -0.0067 | 0.2149 | -0.3571 | -0.6429 | 0.0000 |
| Ablation: term 2 only (occupancy) | -0.1105 | -0.3250 | 0.0363 | 0.0645 | -0.0414 | 0.2033 | -0.2143 | -0.6804 | 0.3232 |
| Ablation: term 3 only (context) | -0.1095 | -0.1514 | -0.0662 | 0.1334 | 0.0687 | 0.2053 | -0.3929 | -0.5777 | -0.1009 |
| Ablation: terms 1+2 (without context) | -0.0659 | -0.1649 | 0.0183 | 0.0437 | 0.0000 | 0.1102 | -0.1429 | -0.4286 | 0.0000 |
| Ablation: terms 1+3 (without occupancy) | -0.1322 | -0.2472 | -0.0355 | 0.0887 | -0.0138 | 0.1944 | -0.3571 | -0.6804 | -0.0714 |
| Ablation: terms 2+3 (without movement) | -0.0397 | -0.1124 | 0.0241 | 0.0536 | -0.0670 | 0.1828 | -0.1429 | -0.5375 | 0.3232 |
| Reference: equal weights | -0.0263 | -0.0733 | 0.0269 | 0.0226 | -0.0298 | 0.1031 | -0.2143 | -0.5000 | 0.0000 |

### 站位消融解释

- Ablation: terms 2+3 (without movement)：对比方法减 Ours 为 -0.0397，95% CI [-0.1124, 0.0241]；差异不显著。
- Ablation: terms 1+3 (without occupancy)：对比方法减 Ours 为 -0.1322，95% CI [-0.2472, -0.0355]；完整模型的 NDCG@3 显著更高。
- Ablation: terms 1+2 (without context)：对比方法减 Ours 为 -0.0659，95% CI [-0.1649, 0.0183]；差异不显著。
- Ablation: term 1 only (movement)：对比方法减 Ours 为 -0.2630，95% CI [-0.4322, -0.1141]；完整模型的 NDCG@3 显著更高。
- Ablation: term 2 only (occupancy)：对比方法减 Ours 为 -0.1105，95% CI [-0.3250, 0.0363]；差异不显著。
- Ablation: term 3 only (context)：对比方法减 Ours 为 -0.1095，95% CI [-0.1514, -0.0662]；完整模型的 NDCG@3 显著更高。

## 7. 结论边界

### 主要结果

- 排队完整模型平均总耗时为 62.960 s；仅按开发集耗时最小选择的诊断权重为 64.924 s。是否优于每个消融和基线，以第 5 节配对差值及其 95% CI 为准，不根据旧场景结果预设结论。
- 站位完整模型 NDCG@3 为 0.9153、Top-1 准确率为 0.7857。各项必要性以第 6 节的完整消融置信区间为准。
- 场景结构统一性、问卷拟合能力和排队耗时优势是三个不同命题；本报告只陈述新独立测试实际支持的范围。

### 跨宫格尺寸泛化

每次完整留出一种宫格尺寸，只用其余尺寸重新选择权重：

| held_out_grid | method | weight_move | weight_occupancy | weight_context | test_scenarios | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2x2 | Cross-grid learned model | 0.2000 | 0.7000 | 0.1000 | 12.0000 | 0.9841 | 0.0058 | 0.9167 | 0.8936 |
| 2x2 | Equal-weight reference | 0.3333 | 0.3333 | 0.3333 | 12.0000 | 0.9452 | 0.0669 | 0.7500 | 0.7434 |
| 2x3 | Cross-grid learned model | 0.2000 | 0.7000 | 0.1000 | 18.0000 | 0.9342 | 0.0717 | 0.7778 | 0.9053 |
| 2x3 | Equal-weight reference | 0.3333 | 0.3333 | 0.3333 | 18.0000 | 0.8227 | 0.1978 | 0.5556 | 0.7400 |
| 3x2 | Cross-grid learned model | 0.2000 | 0.7000 | 0.1000 | 14.0000 | 0.9020 | 0.0249 | 0.8571 | 0.7972 |
| 3x2 | Equal-weight reference | 0.3333 | 0.3333 | 0.3333 | 14.0000 | 0.8884 | 0.0464 | 0.7143 | 0.7466 |
| 3x3 | Cross-grid learned model | 0.1250 | 0.7750 | 0.1000 | 32.0000 | 0.8786 | 0.0650 | 0.5625 | 0.8573 |
| 3x3 | Equal-weight reference | 0.3333 | 0.3333 | 0.3333 | 32.0000 | 0.8664 | 0.0258 | 0.6875 | 0.8320 |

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

同版本正式仿真目录提供 Ours 单机器人 MP4、静态快照和浏览器查看页；动画使用与主实验相同的重置场景机制。
