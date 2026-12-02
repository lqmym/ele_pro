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

- 排队权重只使用 180 个开发场景；201 个独立场景只作最终消融和基线比较。低、中、高负载场景按相同外部条件配对，bootstrap 以配对组聚类。
- 每个排队场景连续释放 8 个机器人；前一个机器人完成登梯至少 5.0 s 后才释放下一个。
- 排队主指标为机器人释放至目标楼层的总耗时；同时报告 P95、系统 makespan、完成率和候梯阶段社交暴露。
- 站位直接使用 `training_dataset_merge_new_1102.csv` 的问卷数据。开发集有 31 个几何组，测试集完整留出 7 个几何组，并覆盖不同网格尺寸。
- 站位主指标为 NDCG@3，同时报告选择遗憾、Top-1 准确率和加权成对准确率。
- 权重选择只发生在开发集。`candidate_accepted` 标记仅描述留出结果是否反转，不用于回头替换权重：排队为 **True**，站位为 **True**。

## 4. 完整消融设计

三项共有 $2^3-1=7$ 个非空组合。本次同时评估：完整 1+2+3、三个双项组合 2+3、1+3、1+2，以及三个单项 1、2、3。双项消融将完整模型中保留项的权重重新归一化；单项模型权重固定为 1。等权模型不是消融，而是额外参考。

## 5. 排队独立测试

| method | weight_move | weight_occupancy | weight_context | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | mean_makespan | completion_rate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Ours: learned unified three-term model | 0.1000 | 0.7000 | 0.2000 | 104.7221 | 221.0625 | 3.9329 | 691.0915 | 1.0000 |
| Diagnostic: unconstrained time-optimal weights | 0.0000 | 1.0000 | 0.0000 | 100.3314 | 207.7250 | 3.3523 | 660.1114 | 1.0000 |
| Reference: equal weights | 0.3333 | 0.3333 | 0.3333 | 106.8975 | 225.0625 | 4.6608 | 708.9361 | 1.0000 |
| Ablation: terms 2+3 (without movement) | 0.0000 | 0.7778 | 0.2222 | 104.9892 | 219.4000 | 3.8255 | 695.0642 | 1.0000 |
| Ablation: terms 1+3 (without occupancy) | 0.3333 | 0.0000 | 0.6667 | 105.7391 | 224.9000 | 4.6379 | 700.0542 | 1.0000 |
| Ablation: terms 1+2 (without context) | 0.1250 | 0.8750 | 0.0000 | 101.9207 | 207.4000 | 3.3508 | 670.2644 | 1.0000 |
| Ablation: term 1 only (movement) | 1.0000 | 0.0000 | 0.0000 | 102.7985 | 211.3000 | 4.4563 | 676.2321 | 1.0000 |
| Ablation: term 2 only (occupancy) | 0.0000 | 1.0000 | 0.0000 | 100.3314 | 207.7250 | 3.3523 | 660.1114 | 1.0000 |
| Ablation: term 3 only (context) | 0.0000 | 0.0000 | 1.0000 | 106.0751 | 221.8000 | 4.5015 | 702.1090 | 1.0000 |
| Baseline: minimax of three terms | 0.1000 | 0.7000 | 0.2000 | 108.5124 | 223.7250 | 4.4100 | 720.0505 | 1.0000 |
| Baseline: nearest elevator door | 0.3333 | 0.3333 | 0.3333 | 102.7985 | 211.3000 | 4.4563 | 676.2321 | 1.0000 |
| Baseline: shortest visible queue | 0.3333 | 0.3333 | 0.3333 | 100.3314 | 207.7250 | 3.3523 | 660.1114 | 1.0000 |
| Baseline: nearest car floor | 0.3333 | 0.3333 | 0.3333 | 108.9631 | 213.8125 | 4.4149 | 727.6239 | 1.0000 |
| Baseline: random choice | 0.3333 | 0.3333 | 0.3333 | 99.0919 | 213.8750 | 4.3948 | 648.1761 | 1.0000 |
| Lower bound: full-information one-step oracle | 0.3333 | 0.3333 | 0.3333 | 74.1761 | 145.0500 | 3.2810 | 444.9709 | 1.0000 |

配对差值定义为“对比方法减 Ours”；耗时为正表示 Ours 更快：

| method | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Ablation: term 1 only (movement) | -1.9237 | -3.9935 | 0.2944 | 0.5234 | 0.1481 | 0.9100 |
| Ablation: term 2 only (occupancy) | -4.3907 | -6.4075 | -2.3048 | -0.5806 | -0.8933 | -0.2623 |
| Ablation: term 3 only (context) | 1.3529 | -0.2696 | 2.9156 | 0.5686 | 0.2515 | 0.8629 |
| Ablation: terms 1+2 (without context) | -2.8015 | -4.5780 | -0.9387 | -0.5821 | -0.9115 | -0.2836 |
| Ablation: terms 1+3 (without occupancy) | 1.0169 | -0.3426 | 2.3449 | 0.7051 | 0.4248 | 1.0088 |
| Ablation: terms 2+3 (without movement) | 0.2671 | -0.8562 | 1.3326 | -0.1074 | -0.2771 | 0.0514 |
| Baseline: minimax of three terms | 3.7903 | 2.3473 | 5.3236 | 0.4771 | 0.2474 | 0.7603 |
| Baseline: nearest car floor | 4.2410 | 2.4865 | 5.8917 | 0.4821 | 0.0339 | 0.9280 |
| Baseline: nearest elevator door | -1.9237 | -4.1533 | 0.0922 | 0.5234 | 0.1455 | 0.9034 |
| Baseline: random choice | -5.6303 | -7.4166 | -3.9008 | 0.4619 | 0.0504 | 0.8909 |
| Baseline: shortest visible queue | -4.3907 | -6.5210 | -2.3188 | -0.5806 | -0.9122 | -0.2389 |
| Diagnostic: unconstrained time-optimal weights | -4.3907 | -6.4224 | -2.3976 | -0.5806 | -0.9166 | -0.2593 |
| Lower bound: full-information one-step oracle | -30.5460 | -32.5694 | -28.5289 | -0.6519 | -1.0292 | -0.2908 |
| Reference: equal weights | 2.1754 | 0.7608 | 3.5614 | 0.7279 | 0.4691 | 1.0229 |

### 排队消融解释

- Ablation: terms 2+3 (without movement)：对比方法减 Ours 为 0.267 s，95% CI [-0.856, 1.333]；差异不显著。
- Ablation: terms 1+3 (without occupancy)：对比方法减 Ours 为 1.017 s，95% CI [-0.343, 2.345]；差异不显著。
- Ablation: terms 1+2 (without context)：对比方法减 Ours 为 -2.801 s，95% CI [-4.578, -0.939]；该消融显著更快，完整模型在此比较中没有优势。
- Ablation: term 1 only (movement)：对比方法减 Ours 为 -1.924 s，95% CI [-3.993, 0.294]；差异不显著。
- Ablation: term 2 only (occupancy)：对比方法减 Ours 为 -4.391 s，95% CI [-6.407, -2.305]；该消融显著更快，完整模型在此比较中没有优势。
- Ablation: term 3 only (context)：对比方法减 Ours 为 1.353 s，95% CI [-0.270, 2.916]；差异不显著。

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

- 排队完整模型为 104.722 s，显著优于等权公式、minimax 和最近轿厢楼层，但显著慢于单独第二项/最短队列和随机策略。删除第三项也显著加快，因此当前单帧“楼层距离＋方向冲突”第三项没有得到排队耗时证据，反而是主要性能损失来源。
- 排队删除第二项后，候梯社交暴露显著上升；因此第二项具有降低当前人员暴露的作用。但完整模型在总耗时上仍不能声称优于最短队列或随机策略。
- 站位完整模型 NDCG@3 为 0.8974、Top-1 准确率为 0.7857。删除第二项使 NDCG@3 显著下降；删除第一项或第三项的区间跨零，尚不能分别证明其边际显著性。
- 因此本实验支持该公式作为跨场景统一、可解释的归一化框架，也支持其站位问卷拟合能力；但不支持“完整三项在排队耗时上优于所有简单策略”的论断。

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

## 9. 可视化回放

- [Ours 场景 57 MP4](replays/scenario_0057_ours_three_term.mp4)
- [Ours 场景 57 静态快照](replays/scenario_0057_ours_three_term_snapshot.png)
- [Ours 场景 57 浏览器查看页](replays/scenario_0057_ours_three_term.html)
