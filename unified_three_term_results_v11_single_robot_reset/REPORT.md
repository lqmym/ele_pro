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
$(0.100,0.200,0.700)$；站位开发集得到
$(0.200,0.700,0.100)$。两者均要求每项权重至少为 0.10，保证被称为“三项完整模型”的方案确实保留三项。排队只使用开发集平均耗时最小的诊断解为
$(0.000,0.000,1.000)$。该诊断解可能同样满足最小权重约束；它与推荐解的区别在于是否经过独立稳定选择。

## 3. 数据隔离与评价指标

- 排队先用 180 个独立开发场景形成近优权重短名单，再用 180 个不重叠的稳定选择场景按两集合合并均值确定权重；201 个独立场景只作最终消融和基线比较。普通时段占一半，上/下行高峰各占四分之一；低、中负载各占约 40%，高负载约 20%。首机器人方向、三梯兼容组合和初始运动状态保持平衡；每个场景使用唯一随机条件，bootstrap 以单场景聚类。
- 每个排队场景仅投放 1 个机器人；每种策略都从该场景完全相同的初始电梯、队列、载客和未来人流状态重新开始。不同场景独立生成目标楼层，上下行任务数最多相差 1。
- 排队主指标为该机器人释放至目标楼层的总耗时；同时报告 P95、场景完成时间、完成率和候梯阶段社交暴露。单机器人设计下，场景完成时间与该机器人总耗时相同。
- 站位直接使用 `training_dataset_merge_new_1102.csv` 的问卷数据。开发集有 31 个几何组，测试集完整留出 7 个几何组，并覆盖不同网格尺寸。
- 站位主指标为 NDCG@3，同时报告选择遗憾、Top-1 准确率和加权成对准确率。
- 排队权重选择只使用开发集和稳定选择集，站位权重只使用其开发集；最终留出结果不用于回头替换权重。`candidate_accepted` 仅记录是否相对等权发生反转：排队为 **True**，站位为 **True**。
- 随机基线在每个固定测试场景上运行 20 个独立策略种子，先在场景内平均，再以物理场景为单位进行配对 bootstrap；不使用单次随机结果，也不把重复策略种子当作额外独立场景。

### 排队场景分布审计

| 集合 | 场景数 | 唯一种子 | 唯一物理内容 | 初始到达诊断极差均值 | 中位数 |
|---|---:|---:|---:|---:|---:|
| 开发集 | 180 | 180 | 180 | 22.632 s | 25.418 s |
| 稳定选择集 | 180 | 180 | 180 | 23.146 s | 26.971 s |
| 测试集 | 201 | 201 | 201 | 22.883 s | 25.159 s |

- 开发集负载分布：`{'high': 36, 'low': 72, 'medium': 72}`；稳定选择集：`{'high': 36, 'low': 72, 'medium': 72}`；测试集：`{'high': 40, 'low': 81, 'medium': 80}`。
- 开发集客流分布：`{'balanced': 90, 'down_peak': 45, 'up_peak': 45}`；测试集：`{'balanced': 101, 'down_peak': 50, 'up_peak': 50}`。
- 开发集 6 楼初始队列（每场三门合计）：`{'balanced': {'mean_per_scenario': 3.8666666666666667, 'mean_per_door': 1.288888888888889, 'minimum_total': 1, 'maximum_total': 8}, 'down_peak': {'mean_per_scenario': 8.222222222222221, 'mean_per_door': 2.7407407407407405, 'minimum_total': 5, 'maximum_total': 12}, 'up_peak': {'mean_per_scenario': 8.777777777777779, 'mean_per_door': 2.925925925925926, 'minimum_total': 5, 'maximum_total': 13}}`；测试集：`{'balanced': {'mean_per_scenario': 4.03960396039604, 'mean_per_door': 1.3465346534653466, 'minimum_total': 0, 'maximum_total': 7}, 'down_peak': {'mean_per_scenario': 8.54, 'mean_per_door': 2.8466666666666662, 'minimum_total': 5, 'maximum_total': 12}, 'up_peak': {'mean_per_scenario': 9.12, 'mean_per_door': 3.0399999999999996, 'minimum_total': 6, 'maximum_total': 13}}`。普通时段每门只生成 0–3 人，高峰每门 1–5 人。
- 测试集初始轿厢载客：`{'balanced': {'mean_per_scenario': 7.3861386138613865, 'mean_per_car': 2.4620462046204623, 'maximum_total': 17}, 'down_peak': {'mean_per_scenario': 11.16, 'mean_per_car': 3.72, 'maximum_total': 23}, 'up_peak': {'mean_per_scenario': 13.36, 'mean_per_car': 4.453333333333333, 'maximum_total': 22}}`；持续客流：`{'balanced': {'mean_per_scenario': 53.0, 'configured_rate_per_second': 0.0225}, 'down_peak': {'mean_per_scenario': 107.36, 'configured_rate_per_second': 0.045}, 'up_peak': {'mean_per_scenario': 108.58, 'configured_rate_per_second': 0.045}}`。任一轿厢均不以满载开始，容量不足只能由后续真实停靠和登梯逐步形成。
- 每个场景只有一个目标楼层，场景内目标唯一性检查：开发集为 **True**，测试集为 **True**。
- 开发集首机器人方向：`{'-1': 90, '1': 90}`；测试集：`{'-1': 101, '1': 100}`。
- 三梯兼容组合覆盖全部 8 种 C/X 模式，初始运动组合覆盖 7 种至少一梯移动的 M/I 模式；三个集合的两两物理内容哈希重叠为 `{'development_selection': 0, 'development_test': 0, 'selection_test': 0}`。

## 4. 完整消融设计

三项共有 $2^3-1=7$ 个非空组合。本次同时评估：完整 1+2+3、三个双项组合 2+3、1+3、1+2，以及三个单项 1、2、3。双项消融将完整模型中保留项的权重重新归一化；单项模型权重固定为 1。等权模型不是消融，而是额外参考。

## 5. 排队独立测试

| method | weight_move | weight_occupancy | weight_context | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | mean_makespan | completion_rate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Ours: learned unified three-term model | 0.1000 | 0.2000 | 0.7000 | 82.3677 | 204.6500 | 5.8290 | 82.3677 | 1.0000 |
| Diagnostic: development-only time-minimum weights | 0.0000 | 0.0000 | 1.0000 | 83.1512 | 204.6500 | 6.0305 | 83.1512 | 1.0000 |
| Reference: equal weights | 0.3333 | 0.3333 | 0.3333 | 84.4211 | 204.6500 | 5.9906 | 84.4211 | 1.0000 |
| Ablation: terms 2+3 (without movement) | 0.0000 | 0.2222 | 0.7778 | 82.3055 | 203.4000 | 6.0059 | 82.3055 | 1.0000 |
| Ablation: terms 1+3 (without occupancy) | 0.1250 | 0.0000 | 0.8750 | 83.6114 | 205.6500 | 6.1799 | 83.6114 | 1.0000 |
| Ablation: terms 1+2 (without context) | 0.3333 | 0.6667 | 0.0000 | 102.6338 | 193.1500 | 7.7688 | 102.6338 | 1.0000 |
| Ablation: term 1 only (movement) | 1.0000 | 0.0000 | 0.0000 | 101.1388 | 200.9000 | 9.2388 | 101.1388 | 1.0000 |
| Ablation: term 2 only (occupancy) | 0.0000 | 1.0000 | 0.0000 | 101.4672 | 183.6500 | 7.6286 | 101.4672 | 1.0000 |
| Ablation: term 3 only (context) | 0.0000 | 0.0000 | 1.0000 | 83.1512 | 204.6500 | 6.0305 | 83.1512 | 1.0000 |
| Baseline: minimax of three terms | 0.1000 | 0.2000 | 0.7000 | 88.5965 | 204.6500 | 7.2287 | 88.5965 | 1.0000 |
| Baseline: nearest elevator door | 0.3333 | 0.3333 | 0.3333 | 101.1388 | 200.9000 | 9.2388 | 101.1388 | 1.0000 |
| Baseline: shortest visible queue | 0.3333 | 0.3333 | 0.3333 | 101.4672 | 183.6500 | 7.6286 | 101.4672 | 1.0000 |
| Baseline: nearest car floor | 0.3333 | 0.3333 | 0.3333 | 106.0430 | 200.9000 | 9.9653 | 106.0430 | 1.0000 |
| Baseline: random choice | 0.3333 | 0.3333 | 0.3333 | 104.3308 | 204.9000 | 9.3480 | 104.3308 | 1.0000 |
| Lower bound: full-information one-step oracle | 0.3333 | 0.3333 | 0.3333 | 64.0953 | 138.1500 | 3.8248 | 64.0953 | 1.0000 |

配对差值定义为“对比方法减 Ours”；耗时为正表示 Ours 更快：

| method | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Ablation: term 1 only (movement) | 18.7711 | 11.3568 | 26.2861 | 3.4098 | 2.1210 | 4.6576 |
| Ablation: term 2 only (occupancy) | 19.0995 | 11.3582 | 27.0951 | 1.7996 | 0.4288 | 3.2012 |
| Ablation: term 3 only (context) | 0.7836 | -0.5934 | 2.8608 | 0.2015 | -0.2527 | 0.7461 |
| Ablation: terms 1+2 (without context) | 20.2662 | 12.1077 | 28.2882 | 1.9398 | 0.5606 | 3.3377 |
| Ablation: terms 1+3 (without occupancy) | 1.2438 | 0.1070 | 3.3161 | 0.3509 | 0.0000 | 0.8332 |
| Ablation: terms 2+3 (without movement) | -0.0622 | -0.6818 | 0.4764 | 0.1769 | 0.0026 | 0.4708 |
| Baseline: minimax of three terms | 6.2289 | 0.1488 | 12.2559 | 1.3997 | 0.4516 | 2.4483 |
| Baseline: nearest car floor | 23.6754 | 17.4514 | 30.0589 | 4.1363 | 2.8138 | 5.4645 |
| Baseline: nearest elevator door | 18.7711 | 10.4252 | 26.2227 | 3.4098 | 2.1847 | 4.7211 |
| Baseline: random choice | 21.9632 | 16.4843 | 27.1100 | 3.5190 | 2.5955 | 4.4667 |
| Baseline: shortest visible queue | 19.0995 | 10.9586 | 26.9387 | 1.7996 | 0.3887 | 3.1383 |
| Diagnostic: development-only time-minimum weights | 0.7836 | -0.6039 | 2.8918 | 0.2015 | -0.2466 | 0.7085 |
| Lower bound: full-information one-step oracle | -18.2724 | -24.1008 | -12.8879 | -2.0041 | -2.9474 | -1.1113 |
| Reference: equal weights | 2.0535 | -3.2009 | 6.9256 | 0.1616 | -0.7615 | 1.1123 |

### 排队消融解释

- Ablation: terms 2+3 (without movement)：对比方法减 Ours 为 -0.062 s，95% CI [-0.682, 0.476]；差异不显著。
- Ablation: terms 1+3 (without occupancy)：对比方法减 Ours 为 1.244 s，95% CI [0.107, 3.316]；完整模型显著更快。
- Ablation: terms 1+2 (without context)：对比方法减 Ours 为 20.266 s，95% CI [12.108, 28.288]；完整模型显著更快。
- Ablation: term 1 only (movement)：对比方法减 Ours 为 18.771 s，95% CI [11.357, 26.286]；完整模型显著更快。
- Ablation: term 2 only (occupancy)：对比方法减 Ours 为 19.100 s，95% CI [11.358, 27.095]；完整模型显著更快。
- Ablation: term 3 only (context)：对比方法减 Ours 为 0.784 s，95% CI [-0.593, 2.861]；差异不显著。

全信息单步 Oracle 使用仿真未来事件，只作为不可部署的性能下界；它不参与权重训练，也不代表现实中可调用的电梯接口。其余最近门、最短队列、最近轿厢楼层、随机和 minimax 均为可复现基线。

### 随机基线的重复策略种子

随机基线在每个固定物理场景上运行 20 个独立策略种子，不使用单次随机结果。其平均耗时为 104.331 s；相对 Ours 的单机器人配对差值为 21.963 s，95% CI 为 [16.484, 27.110] s。由于每场只有一个机器人，场景 makespan 增量与该总耗时差相同：21.963 s，95% CI 为 [16.510, 27.460] s；不再存在把八个串行任务平均后稀释差异的问题。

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
| Ablation: term 1 only (movement) | -0.2630 | -0.4225 | -0.1014 | 0.1019 | -0.0118 | 0.2264 | -0.3571 | -0.7143 | -0.0714 |
| Ablation: term 2 only (occupancy) | -0.1105 | -0.2660 | 0.0398 | 0.0645 | -0.0713 | 0.1905 | -0.2143 | -0.6429 | 0.2857 |
| Ablation: term 3 only (context) | -0.1095 | -0.1528 | -0.0689 | 0.1334 | 0.0571 | 0.2024 | -0.3929 | -0.5952 | -0.1310 |
| Ablation: terms 1+2 (without context) | -0.0659 | -0.1786 | 0.0299 | 0.0437 | 0.0000 | 0.1310 | -0.1429 | -0.4286 | 0.0000 |
| Ablation: terms 1+3 (without occupancy) | -0.1322 | -0.2420 | -0.0419 | 0.0887 | -0.0037 | 0.1956 | -0.3571 | -0.7143 | -0.0714 |
| Ablation: terms 2+3 (without movement) | -0.0397 | -0.1116 | 0.0354 | 0.0536 | -0.0797 | 0.1707 | -0.1429 | -0.5714 | 0.2857 |
| Reference: equal weights | -0.0263 | -0.0855 | 0.0270 | 0.0226 | -0.0354 | 0.1031 | -0.2143 | -0.5000 | 0.0000 |

### 站位消融解释

- Ablation: terms 2+3 (without movement)：对比方法减 Ours 为 -0.0397，95% CI [-0.1116, 0.0354]；差异不显著。
- Ablation: terms 1+3 (without occupancy)：对比方法减 Ours 为 -0.1322，95% CI [-0.2420, -0.0419]；完整模型的 NDCG@3 显著更高。
- Ablation: terms 1+2 (without context)：对比方法减 Ours 为 -0.0659，95% CI [-0.1786, 0.0299]；差异不显著。
- Ablation: term 1 only (movement)：对比方法减 Ours 为 -0.2630，95% CI [-0.4225, -0.1014]；完整模型的 NDCG@3 显著更高。
- Ablation: term 2 only (occupancy)：对比方法减 Ours 为 -0.1105，95% CI [-0.2660, 0.0398]；差异不显著。
- Ablation: term 3 only (context)：对比方法减 Ours 为 -0.1095，95% CI [-0.1528, -0.0689]；完整模型的 NDCG@3 显著更高。

## 7. 结论边界

### 主要结果

- 排队完整模型平均总耗时为 82.368 s；仅按开发集耗时最小选择的诊断权重为 83.151 s。是否优于每个消融和基线，以第 5 节配对差值及其 95% CI 为准，不根据旧场景结果预设结论。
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

- [Ours 单机器人 MP4](../integrated_queue_simulation_results_v11_single_robot_reset/replays/scenario_0032_ours_three_term.mp4)
- [Ours 单机器人静态快照](../integrated_queue_simulation_results_v11_single_robot_reset/replays/scenario_0032_ours_three_term_snapshot.png)
- [Ours 单机器人浏览器查看页](../integrated_queue_simulation_results_v11_single_robot_reset/replays/scenario_0032_ours_three_term.html)

动画使用与主实验相同的单机器人重置场景机制。

## 10. 相同可观察信息下的学习式基线

为排除“只与简单启发式比较”的问题，另行加入五种学习式基线：Ridge 线性预测、Random Forest、梯度提升树、MLP 和成对线性 Learning-to-Rank。学习式基线与 Ours 使用相同的一帧可观察信息；排队侧不读取乘客目的楼层、同方向排队人数、未来乘客、轿厢载重、内部按钮或调度计划。

排队仍使用既定的 180 个开发场景、180 个独立超参数选择场景和 201 个最终测试场景。每个训练场景的三扇门分别运行一次冻结条件下的反事实仿真，真实总耗时只作为离线监督标签；测试集不参与训练或选参。

| 方法 | 平均总耗时 (s) | P95 (s) | 平均 Oracle regret (s) | 最优门命中率 |
|---|---:|---:|---:|---:|
| 全信息单步 Oracle | 64.095 | 138.150 | 0.000 | 1.000 |
| Ridge 耗时预测 | **75.645** | 197.650 | **11.550** | 0.706 |
| Random Forest 耗时预测 | 77.218 | 197.650 | 13.123 | 0.697 |
| 成对线性 LTR | 77.905 | 203.400 | 13.810 | **0.726** |
| 梯度提升树 | 78.544 | 197.650 | 14.449 | 0.687 |
| MLP | 80.046 | 203.400 | 15.950 | 0.657 |
| **Ours：统一三项公式** | 82.368 | 204.650 | 18.272 | 0.677 |
| 最短队列 | 101.467 | 183.650 | 37.372 | 0.333 |
| 随机选择（20 种子均值） | 104.331 | 178.263 | 40.236 | — |

相对 Ours 的配对耗时差值中，Ridge 为 $-6.723$ s，95% CI $[-12.184,-1.652]$；Random Forest 为 $-5.149$ s，95% CI $[-10.264,-0.279]$；成对 LTR 为 $-4.463$ s，95% CI $[-8.096,-0.950]$；梯度提升树为 $-3.823$ s，95% CI $[-7.626,-0.205]$。MLP 的差值为 $-2.322$ s，区间跨 0。由此不能再将 Ours 表述为当前仿真中的最短耗时方法，但它仍显著优于随机、最短队列和最近轿厢楼层等无训练启发式。

站位侧只在 31 个开发几何组内执行五折 GroupKFold，7 个留出几何组不参与选参：

| 方法 | NDCG@3 | choice regret | Top-1 | 加权成对准确率 |
|---|---:|---:|---:|---:|
| 成对线性 LTR | **0.9184** | 0.0562 | **0.7857** | **0.9322** |
| **Ours：统一三项公式** | 0.9153 | **0.0510** | **0.7857** | 0.9151 |
| 梯度提升偏好预测 | 0.8786 | 0.0649 | 0.5714 | 0.8754 |
| Random Forest 偏好预测 | 0.8727 | 0.0884 | 0.5714 | 0.8728 |
| MLP 偏好预测 | 0.7972 | 0.1397 | 0.4286 | 0.7410 |
| Ridge 偏好预测 | 0.7612 | 0.1397 | 0.4286 | 0.7049 |

成对 LTR 相对 Ours 的 NDCG@3 差值仅为 $0.0031$，按 7 个独立几何组聚类重采样的 95% CI 为 $[-0.0598,0.0694]$，差异不显著，且 Ours 的 choice regret 略低。Ridge 虽是排队侧最佳方法，却是站位侧最弱方法；因此没有一个所测学习结构同时在两个任务上稳定胜过统一公式。

这组结果支持的论文表述是：统一公式的优势不是单场景绝对最优耗时，而是用相同的三项语义结构覆盖排队与站位，在不需要反事实训练标签的情况下取得稳定且可解释的决策。学习模型需要为两个任务分别训练，且可能吸收仿真器偏差；公式则适合作为轻量可部署主方法。跨建筑迁移优势尚未被本实验直接证明，仍需真机外部验证。

![学习式基线排队耗时](../learning_baseline_results_v1/figures/figure_1_queue_mean_trip_time.png)

![学习式基线配对区间](../learning_baseline_results_v1/figures/figure_2_queue_paired_intervals.png)

![学习式基线站位NDCG](../learning_baseline_results_v1/figures/figure_5_station_ndcg.png)

完整协议、超参数、逐场景结果和模型文件见[学习式基线实验报告](../learning_baseline_results_v1/REPORT.md)。
