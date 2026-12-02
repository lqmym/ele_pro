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
\phi_1^s(c)=\frac{d_s(c)}{d_{s,\max}},qquad
\phi_2^s(c)=\frac{\rho_s(c)}{1+\rho_s(c)},qquad
\phi_3^s(c)=\frac{\delta_s(c)+\eta_sI_s(c)}{1+\eta_s}.
$$

本实验固定 $\eta_Q=\eta_P=1$，所以第三项直接化为

$$
\phi_3^s(c)=\frac{\delta_s(c)+I_s(c)}{2}.
$$

固定为 1 的依据是让连续位置不利程度和二值动态冲突在第三项内部等权，避免再引入一个缺乏现实标定依据的自由惩罚参数。外层 $w_3^s$ 仍由开发数据决定第三项相对另外两项的重要性。

### 排队场景

$$
\phi_1^Q(c)=\frac{d_{\rm door}(c)}{\max_jd_{\rm door}(j)},qquad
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
\phi_1^P(c)=\frac{d_{\rm path}(c)}{\max_jd_{\rm path}(j)},qquad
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

权重不是固定物理常数。排队开发集得到完整模型权重
$(0.200,0.125,0.675)$；站位开发集得到
$(0.200,0.700,0.100)$。两者均要求每项权重至少为 0.10，保证被称为“三项完整模型”的方案确实保留三项。排队不加正权重约束的耗时诊断解为
$(0.200,0.125,0.675)$，它必须与完整模型分开报告。

## 3. 数据隔离与评价指标

- 排队权重只使用 180 个独立开发场景；201 个独立场景只作最终消融和基线比较。普通时段占一半，上/下行高峰各占四分之一；低、中负载各占约 40%，高负载约 20%。首机器人方向、三梯兼容组合和初始运动状态保持平衡；每个场景使用唯一随机条件，bootstrap 以单场景聚类。
- 每个排队场景串行释放 8 个机器人；前一个机器人到达各自目标楼层后才释放下一个，场景内目标楼层互不重复。
- 排队主指标为机器人释放至目标楼层的总耗时；同时报告 P95、系统 makespan、完成率和候梯阶段社交暴露。
- 站位直接使用 `training_dataset_merge_new_1102.csv` 的问卷数据。开发集有 31 个几何组，测试集完整留出 7 个几何组，并覆盖不同网格尺寸。
- 站位主指标为 NDCG@3，同时报告选择遗憾、Top-1 准确率和加权成对准确率。
- 权重选择只发生在开发集。`candidate_accepted` 标记仅描述留出结果是否反转，不用于回头替换权重：排队为 **True**，站位为 **True**。

### 排队场景分布审计

| 集合 | 场景数 | 唯一种子 | 唯一物理内容 | 初始到达诊断极差均值 | 中位数 |
|---|---:|---:|---:|---:|---:|
| 开发集 | 180 | 180 | 180 | 22.623 s | 26.173 s |
| 测试集 | 201 | 201 | 201 | 22.871 s | 26.350 s |

- 开发集负载分布：`{'high': 36, 'low': 72, 'medium': 72}`；测试集：`{'high': 40, 'low': 81, 'medium': 80}`。
- 开发集客流分布：`{'balanced': 90, 'down_peak': 45, 'up_peak': 45}`；测试集：`{'balanced': 101, 'down_peak': 50, 'up_peak': 50}`。
- 开发集 6 楼初始队列（每场三门合计）：`{'balanced': {'mean_per_scenario': 3.7222222222222223, 'mean_per_door': 1.2407407407407407, 'minimum_total': 1, 'maximum_total': 7}, 'down_peak': {'mean_per_scenario': 9.355555555555556, 'mean_per_door': 3.1185185185185187, 'minimum_total': 4, 'maximum_total': 14}, 'up_peak': {'mean_per_scenario': 8.777777777777779, 'mean_per_door': 2.925925925925926, 'minimum_total': 4, 'maximum_total': 13}}`；测试集：`{'balanced': {'mean_per_scenario': 4.079207920792079, 'mean_per_door': 1.3597359735973598, 'minimum_total': 0, 'maximum_total': 8}, 'down_peak': {'mean_per_scenario': 8.62, 'mean_per_door': 2.873333333333333, 'minimum_total': 4, 'maximum_total': 13}, 'up_peak': {'mean_per_scenario': 8.8, 'mean_per_door': 2.9333333333333336, 'minimum_total': 5, 'maximum_total': 13}}`。普通时段每门只生成 0–3 人，高峰每门 1–5 人。
- 测试集初始轿厢载客：`{'balanced': {'mean_per_scenario': 7.455445544554456, 'mean_per_car': 2.485148514851485, 'maximum_total': 18}, 'down_peak': {'mean_per_scenario': 11.62, 'mean_per_car': 3.873333333333333, 'maximum_total': 23}, 'up_peak': {'mean_per_scenario': 13.14, 'mean_per_car': 4.38, 'maximum_total': 24}}`；持续客流：`{'balanced': {'mean_per_scenario': 53.95049504950495, 'configured_rate_per_second': 0.0225}, 'down_peak': {'mean_per_scenario': 110.14, 'configured_rate_per_second': 0.045}, 'up_peak': {'mean_per_scenario': 108.74, 'configured_rate_per_second': 0.045}}`。任一轿厢均不以满载开始，容量不足只能由后续真实停靠和登梯逐步形成。
- 每个场景的 8 个机器人目标楼层互不重复：开发集为 **True**，测试集为 **True**。
- 开发集首机器人方向：`{'-1': 90, '1': 90}`；测试集：`{'-1': 101, '1': 100}`。
- 三梯兼容组合覆盖全部 8 种 C/X 模式，初始运动组合覆盖 7 种至少一梯移动的 M/I 模式；开发集与测试集物理内容哈希重叠为 0。

## 4. 完整消融设计

三项共有 $2^3-1=7$ 个非空组合。本次同时评估：完整 1+2+3、三个双项组合 2+3、1+3、1+2，以及三个单项 1、2、3。双项消融将完整模型中保留项的权重重新归一化；单项模型权重固定为 1。等权模型不是消融，而是额外参考。

## 5. 排队独立测试

| method | weight_move | weight_occupancy | weight_context | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | mean_makespan | completion_rate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Ours: learned unified three-term model | 0.2000 | 0.1250 | 0.6750 | 57.4997 | 138.3750 | 1.3655 | 460.6973 | 1.0000 |
| Diagnostic: unconstrained time-optimal weights | 0.2000 | 0.1250 | 0.6750 | 57.4997 | 138.3750 | 1.3655 | 460.6973 | 1.0000 |
| Reference: equal weights | 0.3333 | 0.3333 | 0.3333 | 58.1363 | 138.0625 | 1.3457 | 465.7905 | 1.0000 |
| Ablation: terms 2+3 (without movement) | 0.0000 | 0.1562 | 0.8438 | 56.5362 | 135.4000 | 1.3414 | 452.9896 | 1.0000 |
| Ablation: terms 1+3 (without occupancy) | 0.2286 | 0.0000 | 0.7714 | 57.6453 | 138.3750 | 1.3911 | 461.8627 | 1.0000 |
| Ablation: terms 1+2 (without context) | 0.6154 | 0.3846 | 0.0000 | 59.8072 | 142.4750 | 1.4836 | 479.1575 | 1.0000 |
| Ablation: term 1 only (movement) | 1.0000 | 0.0000 | 0.0000 | 60.0802 | 147.1500 | 1.7799 | 481.3415 | 1.0000 |
| Ablation: term 2 only (occupancy) | 0.0000 | 1.0000 | 0.0000 | 59.5835 | 140.3125 | 1.4047 | 477.3677 | 1.0000 |
| Ablation: term 3 only (context) | 0.0000 | 0.0000 | 1.0000 | 57.0393 | 135.5625 | 1.4032 | 457.0144 | 1.0000 |
| Baseline: minimax of three terms | 0.2000 | 0.1250 | 0.6750 | 58.7857 | 141.4000 | 1.5312 | 470.9858 | 1.0000 |
| Baseline: nearest elevator door | 0.3333 | 0.3333 | 0.3333 | 60.0802 | 147.1500 | 1.7799 | 481.3415 | 1.0000 |
| Baseline: shortest visible queue | 0.3333 | 0.3333 | 0.3333 | 59.5835 | 140.3125 | 1.4047 | 477.3677 | 1.0000 |
| Baseline: nearest car floor | 0.3333 | 0.3333 | 0.3333 | 61.7601 | 146.0625 | 1.6768 | 494.7806 | 1.0000 |
| Baseline: random choice | 0.3333 | 0.3333 | 0.3333 | 59.6554 | 133.5500 | 1.6782 | 477.9435 | 1.0000 |
| Lower bound: full-information one-step oracle | 0.3333 | 0.3333 | 0.3333 | 47.2654 | 95.9750 | 1.1140 | 378.8229 | 1.0000 |

配对差值定义为“对比方法减 Ours”；耗时为正表示 Ours 更快：

| method | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Ablation: term 1 only (movement) | 2.5805 | 1.4937 | 3.7017 | 0.4144 | 0.2479 | 0.5807 |
| Ablation: term 2 only (occupancy) | 2.0838 | 1.0160 | 3.1804 | 0.0392 | -0.1208 | 0.1974 |
| Ablation: term 3 only (context) | -0.4604 | -1.1081 | 0.1462 | 0.0376 | -0.0135 | 0.0944 |
| Ablation: terms 1+2 (without context) | 2.3075 | 1.1777 | 3.4128 | 0.1180 | -0.0359 | 0.2656 |
| Ablation: terms 1+3 (without occupancy) | 0.1457 | -0.1412 | 0.4155 | 0.0256 | -0.0269 | 0.0788 |
| Ablation: terms 2+3 (without movement) | -0.9635 | -1.6679 | -0.2837 | -0.0241 | -0.0739 | 0.0217 |
| Baseline: minimax of three terms | 1.2861 | 0.3866 | 2.2092 | 0.1657 | 0.0730 | 0.2572 |
| Baseline: nearest car floor | 4.2604 | 3.2321 | 5.2220 | 0.3112 | 0.1789 | 0.4466 |
| Baseline: nearest elevator door | 2.5805 | 1.4889 | 3.7209 | 0.4144 | 0.2505 | 0.5845 |
| Baseline: random choice | 2.1558 | 1.0786 | 3.4003 | 0.3127 | 0.1646 | 0.4648 |
| Baseline: shortest visible queue | 2.0838 | 1.0105 | 3.2145 | 0.0392 | -0.1107 | 0.1896 |
| Diagnostic: unconstrained time-optimal weights | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| Lower bound: full-information one-step oracle | -10.2343 | -11.2063 | -9.3319 | -0.2516 | -0.3958 | -0.1095 |
| Reference: equal weights | 0.6367 | -0.1039 | 1.3725 | -0.0199 | -0.0943 | 0.0536 |

### 排队消融解释

- Ablation: terms 2+3 (without movement)：对比方法减 Ours 为 -0.963 s，95% CI [-1.668, -0.284]；该消融显著更快，完整模型在此比较中没有优势。
- Ablation: terms 1+3 (without occupancy)：对比方法减 Ours 为 0.146 s，95% CI [-0.141, 0.415]；差异不显著。
- Ablation: terms 1+2 (without context)：对比方法减 Ours 为 2.308 s，95% CI [1.178, 3.413]；完整模型显著更快。
- Ablation: term 1 only (movement)：对比方法减 Ours 为 2.581 s，95% CI [1.494, 3.702]；完整模型显著更快。
- Ablation: term 2 only (occupancy)：对比方法减 Ours 为 2.084 s，95% CI [1.016, 3.180]；完整模型显著更快。
- Ablation: term 3 only (context)：对比方法减 Ours 为 -0.460 s，95% CI [-1.108, 0.146]；差异不显著。

全信息单步 Oracle 使用仿真未来事件，只作为不可部署的性能下界；它不参与权重训练，也不代表现实中可调用的电梯接口。其余最近门、最短队列、最近轿厢楼层、随机和 minimax 均为可复现基线。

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

- 排队完整模型平均总耗时为 57.500 s；无约束纯耗时权重为 57.500 s。是否优于每个消融和基线，以第 5 节配对差值及其 95% CI 为准，不根据旧场景结果预设结论。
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

- [Ours 测试场景 181 MP4](replays/scenario_0181_ours_three_term.mp4)
- [Ours 测试场景 181 静态快照](replays/scenario_0181_ours_three_term_snapshot.png)
- [Ours 测试场景 181 浏览器查看页](replays/scenario_0181_ours_three_term.html)
