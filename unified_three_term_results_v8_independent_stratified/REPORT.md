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
$(0.100,0.700,0.200)$；站位开发集得到
$(0.175,0.725,0.100)$。两者均要求每项权重至少为 0.10，保证被称为“三项完整模型”的方案确实保留三项。排队不加正权重约束的耗时诊断解为
$(0.000,1.000,0.000)$，它必须与完整模型分开报告。

## 3. 数据隔离与评价指标

- 排队权重只使用 180 个独立开发场景；201 个独立场景只作最终消融和基线比较。负载、首机器人方向、客流模式、三梯兼容组合和初始运动状态分别平衡；每个场景使用唯一随机条件，bootstrap 以单场景聚类。
- 每个排队场景连续释放 8 个机器人；前一个机器人完成登梯至少 5.0 s 后才释放下一个。
- 排队主指标为机器人释放至目标楼层的总耗时；同时报告 P95、系统 makespan、完成率和候梯阶段社交暴露。
- 站位直接使用 `training_dataset_merge_new_1102.csv` 的问卷数据。开发集有 31 个几何组，测试集完整留出 7 个几何组，并覆盖不同网格尺寸。
- 站位主指标为 NDCG@3，同时报告选择遗憾、Top-1 准确率和加权成对准确率。
- 权重选择只发生在开发集。`candidate_accepted` 标记仅描述留出结果是否反转，不用于回头替换权重：排队为 **True**，站位为 **True**。

### 排队场景分布审计

| 集合 | 场景数 | 唯一种子 | 唯一物理内容 | 初始到达诊断极差均值 | 中位数 |
|---|---:|---:|---:|---:|---:|
| 开发集 | 180 | 180 | 180 | 22.036 s | 25.013 s |
| 测试集 | 201 | 201 | 201 | 23.112 s | 26.045 s |

- 开发集负载分布：`{'high': 60, 'low': 60, 'medium': 60}`；测试集：`{'high': 67, 'low': 67, 'medium': 67}`。
- 开发集客流分布：`{'balanced': 60, 'down_peak': 60, 'up_peak': 60}`；测试集：`{'balanced': 67, 'down_peak': 67, 'up_peak': 67}`。
- 开发集首机器人方向：`{'-1': 90, '1': 90}`；测试集：`{'-1': 101, '1': 100}`。
- 三梯兼容组合覆盖全部 8 种 C/X 模式，初始运动组合覆盖 7 种至少一梯移动的 M/I 模式；开发集与测试集物理内容哈希重叠为 0。
- 测试集 6 楼队列的实际上行比例分别为：上行高峰 80.7%、均衡客流 46.1%、下行高峰 22.2%；不再固定为下行乘客占主导。
- 每个场景的 8 个机器人严格包含 4 个上行任务和 4 个下行任务。兼容电梯数量覆盖 0、1、2、3 部，测试场景数分别为 26、75、75、25。

## 4. 完整消融设计

三项共有 $2^3-1=7$ 个非空组合。本次同时评估：完整 1+2+3、三个双项组合 2+3、1+3、1+2，以及三个单项 1、2、3。双项消融将完整模型中保留项的权重重新归一化；单项模型权重固定为 1。等权模型不是消融，而是额外参考。

## 5. 排队独立测试

| method | weight_move | weight_occupancy | weight_context | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | mean_makespan | completion_rate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Ours: learned unified three-term model | 0.1000 | 0.7000 | 0.2000 | 107.3924 | 219.6375 | 4.2059 | 709.9560 | 1.0000 |
| Diagnostic: unconstrained time-optimal weights | 0.0000 | 1.0000 | 0.0000 | 101.9911 | 199.9625 | 3.8882 | 667.7619 | 1.0000 |
| Reference: equal weights | 0.3333 | 0.3333 | 0.3333 | 108.2207 | 224.3125 | 4.6167 | 715.7147 | 1.0000 |
| Ablation: terms 2+3 (without movement) | 0.0000 | 0.7778 | 0.2222 | 108.0141 | 220.0625 | 4.2309 | 714.2781 | 1.0000 |
| Ablation: terms 1+3 (without occupancy) | 0.3333 | 0.0000 | 0.6667 | 107.1794 | 225.8000 | 4.7163 | 707.9908 | 1.0000 |
| Ablation: terms 1+2 (without context) | 0.1250 | 0.8750 | 0.0000 | 103.9378 | 203.9750 | 3.8582 | 682.5828 | 1.0000 |
| Ablation: term 1 only (movement) | 1.0000 | 0.0000 | 0.0000 | 104.5213 | 208.6500 | 4.9364 | 686.4721 | 1.0000 |
| Ablation: term 2 only (occupancy) | 0.0000 | 1.0000 | 0.0000 | 101.9911 | 199.9625 | 3.8882 | 667.7619 | 1.0000 |
| Ablation: term 3 only (context) | 0.0000 | 0.0000 | 1.0000 | 107.5514 | 224.9750 | 4.9871 | 711.4286 | 1.0000 |
| Baseline: minimax of three terms | 0.1000 | 0.7000 | 0.2000 | 109.0640 | 215.5500 | 4.6207 | 723.4112 | 1.0000 |
| Baseline: nearest elevator door | 0.3333 | 0.3333 | 0.3333 | 104.5213 | 208.6500 | 4.9364 | 686.4721 | 1.0000 |
| Baseline: shortest visible queue | 0.3333 | 0.3333 | 0.3333 | 101.9911 | 199.9625 | 3.8882 | 667.7619 | 1.0000 |
| Baseline: nearest car floor | 0.3333 | 0.3333 | 0.3333 | 109.8900 | 212.6500 | 5.1852 | 733.4299 | 1.0000 |
| Baseline: random choice | 0.3333 | 0.3333 | 0.3333 | 102.7038 | 210.6375 | 4.9812 | 669.9311 | 1.0000 |
| Lower bound: full-information one-step oracle | 0.3333 | 0.3333 | 0.3333 | 76.5199 | 135.1375 | 3.5357 | 454.0455 | 1.0000 |

配对差值定义为“对比方法减 Ours”；耗时为正表示 Ours 更快：

| method | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Ablation: term 1 only (movement) | -2.8711 | -4.1746 | -1.4911 | 0.7305 | 0.4345 | 0.9877 |
| Ablation: term 2 only (occupancy) | -5.4013 | -6.7774 | -3.9493 | -0.3177 | -0.5634 | -0.0786 |
| Ablation: term 3 only (context) | 0.1590 | -1.0401 | 1.3570 | 0.7812 | 0.5210 | 1.0544 |
| Ablation: terms 1+2 (without context) | -3.4546 | -4.8839 | -2.0588 | -0.3477 | -0.5788 | -0.1359 |
| Ablation: terms 1+3 (without occupancy) | -0.2130 | -1.2088 | 0.7197 | 0.5104 | 0.3132 | 0.7307 |
| Ablation: terms 2+3 (without movement) | 0.6217 | -0.2932 | 1.5325 | 0.0250 | -0.1275 | 0.1759 |
| Baseline: minimax of three terms | 1.6716 | 0.6509 | 2.7571 | 0.4148 | 0.2104 | 0.6235 |
| Baseline: nearest car floor | 2.4977 | 1.0834 | 3.9796 | 0.9793 | 0.6331 | 1.3059 |
| Baseline: nearest elevator door | -2.8711 | -4.2971 | -1.4749 | 0.7305 | 0.4784 | 1.0025 |
| Baseline: random choice | -4.6886 | -6.0060 | -3.2860 | 0.7753 | 0.4846 | 1.0705 |
| Baseline: shortest visible queue | -5.4013 | -6.8492 | -4.0596 | -0.3177 | -0.5735 | -0.0784 |
| Diagnostic: unconstrained time-optimal weights | -5.4013 | -6.8275 | -3.9811 | -0.3177 | -0.5654 | -0.0763 |
| Lower bound: full-information one-step oracle | -30.8725 | -32.3256 | -29.3179 | -0.6702 | -0.9144 | -0.4269 |
| Reference: equal weights | 0.8284 | -0.0519 | 1.7073 | 0.4108 | 0.2426 | 0.5816 |

### 排队消融解释

- Ablation: terms 2+3 (without movement)：对比方法减 Ours 为 0.622 s，95% CI [-0.293, 1.533]；差异不显著。
- Ablation: terms 1+3 (without occupancy)：对比方法减 Ours 为 -0.213 s，95% CI [-1.209, 0.720]；差异不显著。
- Ablation: terms 1+2 (without context)：对比方法减 Ours 为 -3.455 s，95% CI [-4.884, -2.059]；该消融显著更快，完整模型在此比较中没有优势。
- Ablation: term 1 only (movement)：对比方法减 Ours 为 -2.871 s，95% CI [-4.175, -1.491]；该消融显著更快，完整模型在此比较中没有优势。
- Ablation: term 2 only (occupancy)：对比方法减 Ours 为 -5.401 s，95% CI [-6.777, -3.949]；该消融显著更快，完整模型在此比较中没有优势。
- Ablation: term 3 only (context)：对比方法减 Ours 为 0.159 s，95% CI [-1.040, 1.357]；差异不显著。

全信息单步 Oracle 使用仿真未来事件，只作为不可部署的性能下界；它不参与权重训练，也不代表现实中可调用的电梯接口。其余最近门、最短队列、最近轿厢楼层、随机和 minimax 均为可复现基线。

## 6. 站位独立测试

| method | weight_move | weight_occupancy | weight_context | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Ours: learned unified three-term model | 0.1750 | 0.7250 | 0.1000 | 0.8974 | 0.0510 | 0.7857 | 0.9105 |
| Ablation: terms 2+3 (without movement) | 0.0000 | 0.8788 | 0.1212 | 0.8518 | 0.1046 | 0.6429 | 0.7971 |
| Ablation: terms 1+3 (without occupancy) | 0.6364 | 0.0000 | 0.3636 | 0.8014 | 0.1397 | 0.4286 | 0.7314 |
| Ablation: terms 1+2 (without context) | 0.1944 | 0.8056 | 0.0000 | 0.8543 | 0.0946 | 0.6429 | 0.8663 |
| Ablation: term 1 only (movement) | 1.0000 | 0.0000 | 0.0000 | 0.6522 | 0.1529 | 0.4286 | 0.5663 |
| Ablation: term 2 only (occupancy) | 0.0000 | 1.0000 | 0.0000 | 0.8048 | 0.1155 | 0.5714 | 0.7205 |
| Ablation: term 3 only (context) | 0.0000 | 0.0000 | 1.0000 | 0.8057 | 0.1844 | 0.3929 | 0.7180 |
| Reference: equal weights | 0.3333 | 0.3333 | 0.3333 | 0.8803 | 0.0736 | 0.5714 | 0.8091 |

配对差值定义为“对比方法减 Ours”；NDCG@3 为负表示 Ours 更高：

| method | delta_ndcg_at_3 | delta_ndcg_at_3_ci_low | delta_ndcg_at_3_ci_high | delta_choice_regret | delta_choice_regret_ci_low | delta_choice_regret_ci_high | delta_top1_accuracy | delta_top1_accuracy_ci_low | delta_top1_accuracy_ci_high |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Ablation: term 1 only (movement) | -0.2452 | -0.4103 | -0.0830 | 0.1019 | -0.0118 | 0.2264 | -0.3571 | -0.7143 | -0.0714 |
| Ablation: term 2 only (occupancy) | -0.0926 | -0.2602 | 0.0598 | 0.0645 | -0.0713 | 0.1905 | -0.2143 | -0.6429 | 0.2857 |
| Ablation: term 3 only (context) | -0.0917 | -0.1397 | -0.0461 | 0.1334 | 0.0571 | 0.2024 | -0.3929 | -0.5952 | -0.1310 |
| Ablation: terms 1+2 (without context) | -0.0431 | -0.1241 | 0.0355 | 0.0437 | 0.0000 | 0.1310 | -0.1429 | -0.4286 | 0.0000 |
| Ablation: terms 1+3 (without occupancy) | -0.0961 | -0.1681 | -0.0351 | 0.0887 | -0.0037 | 0.1956 | -0.3571 | -0.7143 | -0.0714 |
| Ablation: terms 2+3 (without movement) | -0.0456 | -0.1494 | 0.0519 | 0.0536 | -0.0797 | 0.1707 | -0.1429 | -0.5714 | 0.2857 |
| Reference: equal weights | -0.0171 | -0.0864 | 0.0573 | 0.0226 | -0.0354 | 0.1031 | -0.2143 | -0.5000 | 0.0000 |

### 站位消融解释

- Ablation: terms 2+3 (without movement)：对比方法减 Ours 为 -0.0456，95% CI [-0.1494, 0.0519]；差异不显著。
- Ablation: terms 1+3 (without occupancy)：对比方法减 Ours 为 -0.0961，95% CI [-0.1681, -0.0351]；完整模型的 NDCG@3 显著更高。
- Ablation: terms 1+2 (without context)：对比方法减 Ours 为 -0.0431，95% CI [-0.1241, 0.0355]；差异不显著。
- Ablation: term 1 only (movement)：对比方法减 Ours 为 -0.2452，95% CI [-0.4103, -0.0830]；完整模型的 NDCG@3 显著更高。
- Ablation: term 2 only (occupancy)：对比方法减 Ours 为 -0.0926，95% CI [-0.2602, 0.0598]；差异不显著。
- Ablation: term 3 only (context)：对比方法减 Ours 为 -0.0917，95% CI [-0.1397, -0.0461]；完整模型的 NDCG@3 显著更高。

## 7. 结论边界

### 主要结果

- 排队完整模型平均总耗时为 107.392 s；无约束纯耗时权重和单独第二项均为 101.991 s。完整模型慢 5.401 s，95% CI 为 [3.949,6.777] s，说明第一、第三项在当前排队耗时目标下没有提供增量优势。
- 随机策略为 102.704 s，比完整模型快 4.689 s，95% CI 为 [3.286,6.006] s。删除第三项后为 103.938 s，也显著快 3.455 s；因此本轮独立、平衡场景进一步确认第三项是主要耗时损失来源，而不是旧场景重复或方向失衡造成的假象。
- 完整模型显著优于 minimax 和最近轿厢楼层，但与等权模型差异不显著；这些局部优势不足以支持“排队总体最优”的主张。
- 站位完整模型 NDCG@3 为 0.8974、Top-1 准确率为 0.7857。各项必要性以第 6 节的完整消融置信区间为准。
- 场景结构统一性、问卷拟合能力和排队耗时优势是三个不同命题；本报告只陈述新独立测试实际支持的范围。

### 跨宫格尺寸泛化

每次完整留出一种宫格尺寸，只用其余尺寸重新选择权重：

| held_out_grid | method | weight_move | weight_occupancy | weight_context | test_scenarios | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2x2 | Cross-grid learned model | 0.1750 | 0.7250 | 0.1000 | 12.0000 | 0.9841 | 0.0058 | 0.9167 | 0.8936 |
| 2x2 | Equal-weight reference | 0.3333 | 0.3333 | 0.3333 | 12.0000 | 0.9452 | 0.0669 | 0.7500 | 0.7434 |
| 2x3 | Cross-grid learned model | 0.1750 | 0.6250 | 0.2000 | 18.0000 | 0.9314 | 0.0717 | 0.7778 | 0.8954 |
| 2x3 | Equal-weight reference | 0.3333 | 0.3333 | 0.3333 | 18.0000 | 0.8227 | 0.1978 | 0.5556 | 0.7400 |
| 3x2 | Cross-grid learned model | 0.1750 | 0.7250 | 0.1000 | 14.0000 | 0.9042 | 0.0249 | 0.8571 | 0.7978 |
| 3x2 | Equal-weight reference | 0.3333 | 0.3333 | 0.3333 | 14.0000 | 0.8824 | 0.0464 | 0.7143 | 0.7432 |
| 3x3 | Cross-grid learned model | 0.1500 | 0.7500 | 0.1000 | 32.0000 | 0.8875 | 0.0630 | 0.5938 | 0.8746 |
| 3x3 | Equal-weight reference | 0.3333 | 0.3333 | 0.3333 | 32.0000 | 0.8662 | 0.0206 | 0.7500 | 0.8406 |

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
