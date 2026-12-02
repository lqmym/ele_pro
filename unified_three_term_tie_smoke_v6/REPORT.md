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
$(0.200,0.200,0.600)$；站位开发集得到
$(0.200,0.700,0.100)$。两者均要求每项权重至少为 0.10，保证被称为“三项完整模型”的方案确实保留三项。排队不加正权重约束的耗时诊断解为
$(0.000,1.000,0.000)$，它必须与完整模型分开报告。

## 3. 数据隔离与评价指标

- 排队权重只使用 30 个开发场景；30 个独立场景只作最终消融和基线比较。低、中、高负载场景按相同外部条件配对，bootstrap 以配对组聚类。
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
| Ours: learned unified three-term model | 0.2000 | 0.2000 | 0.6000 | 108.0677 | 219.9250 | 4.5262 | 707.5083 | 1.0000 |
| Diagnostic: unconstrained time-optimal weights | 0.0000 | 1.0000 | 0.0000 | 102.7198 | 212.3750 | 3.5952 | 680.7333 | 1.0000 |
| Reference: equal weights | 0.3333 | 0.3333 | 0.3333 | 109.4271 | 219.9250 | 4.7036 | 717.6583 | 1.0000 |
| Ablation: terms 2+3 (without movement) | 0.0000 | 0.2500 | 0.7500 | 105.8406 | 207.4500 | 4.3205 | 698.8750 | 1.0000 |
| Ablation: terms 1+3 (without occupancy) | 0.2500 | 0.0000 | 0.7500 | 106.7885 | 212.1375 | 4.6514 | 700.1417 | 1.0000 |
| Ablation: terms 1+2 (without context) | 0.5000 | 0.5000 | 0.0000 | 101.8854 | 204.1750 | 3.2867 | 666.0333 | 1.0000 |
| Ablation: term 1 only (movement) | 1.0000 | 0.0000 | 0.0000 | 101.0542 | 205.2625 | 3.9657 | 661.5250 | 1.0000 |
| Ablation: term 2 only (occupancy) | 0.0000 | 1.0000 | 0.0000 | 102.7198 | 212.3750 | 3.5952 | 680.7333 | 1.0000 |
| Ablation: term 3 only (context) | 0.0000 | 0.0000 | 1.0000 | 105.3542 | 208.4500 | 4.8018 | 693.1833 | 1.0000 |
| Baseline: minimax of three terms | 0.2000 | 0.2000 | 0.6000 | 111.0021 | 219.9250 | 4.6074 | 727.3833 | 1.0000 |
| Baseline: nearest elevator door | 0.3333 | 0.3333 | 0.3333 | 101.0542 | 205.2625 | 3.9657 | 661.5250 | 1.0000 |
| Baseline: shortest visible queue | 0.3333 | 0.3333 | 0.3333 | 102.7198 | 212.3750 | 3.5952 | 680.7333 | 1.0000 |
| Baseline: nearest car floor | 0.3333 | 0.3333 | 0.3333 | 108.7906 | 206.2250 | 4.7404 | 722.2417 | 1.0000 |
| Baseline: random choice | 0.3333 | 0.3333 | 0.3333 | 98.2000 | 187.9625 | 3.8623 | 644.3667 | 1.0000 |
| Lower bound: full-information one-step oracle | 0.3333 | 0.3333 | 0.3333 | 71.6135 | 132.1625 | 2.8978 | 422.4417 | 1.0000 |

配对差值定义为“对比方法减 Ours”；耗时为正表示 Ours 更快：

| method | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Ablation: term 1 only (movement) | -7.0135 | -14.5970 | 0.2169 | -0.5606 | -1.9126 | 0.4522 |
| Ablation: term 2 only (occupancy) | -5.3479 | -10.4735 | -1.7807 | -0.9310 | -2.0535 | 0.0364 |
| Ablation: term 3 only (context) | -2.7135 | -7.3034 | 1.2141 | 0.2755 | -0.6874 | 1.1228 |
| Ablation: terms 1+2 (without context) | -6.1823 | -11.6624 | 0.5412 | -1.2395 | -2.1942 | -0.3643 |
| Ablation: terms 1+3 (without occupancy) | -1.2792 | -3.1506 | 0.0071 | 0.1251 | -0.1761 | 0.4421 |
| Ablation: terms 2+3 (without movement) | -2.2271 | -6.5174 | 1.5643 | -0.2057 | -1.6655 | 1.0042 |
| Baseline: minimax of three terms | 2.9344 | -1.4402 | 6.7261 | 0.0812 | -0.2155 | 0.3497 |
| Baseline: nearest car floor | 0.7229 | -4.0341 | 5.8632 | 0.2141 | -0.9228 | 1.3666 |
| Baseline: nearest elevator door | -7.0135 | -14.5070 | 0.3477 | -0.5606 | -1.9268 | 0.4545 |
| Baseline: random choice | -9.8677 | -15.7654 | -3.6345 | -0.6639 | -1.5091 | 0.0830 |
| Baseline: shortest visible queue | -5.3479 | -9.9990 | -1.4892 | -0.9310 | -2.0197 | -0.0769 |
| Diagnostic: unconstrained time-optimal weights | -5.3479 | -9.9787 | -1.6428 | -0.9310 | -2.0254 | -0.1175 |
| Lower bound: full-information one-step oracle | -36.4542 | -40.5201 | -32.1004 | -1.6285 | -2.7292 | -0.6258 |
| Reference: equal weights | 1.3594 | -0.4951 | 3.5814 | 0.1773 | -0.0727 | 0.4779 |

### 排队消融解释

- Ablation: terms 2+3 (without movement)：对比方法减 Ours 为 -2.227 s，95% CI [-6.517, 1.564]；差异不显著。
- Ablation: terms 1+3 (without occupancy)：对比方法减 Ours 为 -1.279 s，95% CI [-3.151, 0.007]；差异不显著。
- Ablation: terms 1+2 (without context)：对比方法减 Ours 为 -6.182 s，95% CI [-11.662, 0.541]；差异不显著。
- Ablation: term 1 only (movement)：对比方法减 Ours 为 -7.014 s，95% CI [-14.597, 0.217]；差异不显著。
- Ablation: term 2 only (occupancy)：对比方法减 Ours 为 -5.348 s，95% CI [-10.473, -1.781]；该消融显著更快，完整模型在此比较中没有优势。
- Ablation: term 3 only (context)：对比方法减 Ours 为 -2.714 s，95% CI [-7.303, 1.214]；差异不显著。

全信息单步 Oracle 使用仿真未来事件，只作为不可部署的性能下界；它不参与权重训练，也不代表现实中可调用的电梯接口。其余最近门、最短队列、最近轿厢楼层、随机和 minimax 均为可复现基线。

## 6. 站位独立测试

| method | weight_move | weight_occupancy | weight_context | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Ours: learned unified three-term model | 0.2000 | 0.7000 | 0.1000 | 0.8974 | 0.0510 | 0.7857 | 0.9105 |
| Ablation: terms 2+3 (without movement) | 0.0000 | 0.8750 | 0.1250 | 0.8518 | 0.1046 | 0.6429 | 0.7971 |
| Ablation: terms 1+3 (without occupancy) | 0.6667 | 0.0000 | 0.3333 | 0.7565 | 0.1397 | 0.4286 | 0.6812 |
| Ablation: terms 1+2 (without context) | 0.2222 | 0.7778 | 0.0000 | 0.8493 | 0.0946 | 0.6429 | 0.8578 |
| Ablation: term 1 only (movement) | 1.0000 | 0.0000 | 0.0000 | 0.6522 | 0.1529 | 0.4286 | 0.5663 |
| Ablation: term 2 only (occupancy) | 0.0000 | 1.0000 | 0.0000 | 0.8048 | 0.1155 | 0.5714 | 0.7205 |
| Ablation: term 3 only (context) | 0.0000 | 0.0000 | 1.0000 | 0.8057 | 0.1844 | 0.3929 | 0.7180 |
| Reference: equal weights | 0.3333 | 0.3333 | 0.3333 | 0.8803 | 0.0736 | 0.5714 | 0.8091 |

配对差值定义为“对比方法减 Ours”；NDCG@3 为负表示 Ours 更高：

| method | delta_ndcg_at_3 | delta_ndcg_at_3_ci_low | delta_ndcg_at_3_ci_high | delta_choice_regret | delta_choice_regret_ci_low | delta_choice_regret_ci_high | delta_top1_accuracy | delta_top1_accuracy_ci_low | delta_top1_accuracy_ci_high |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Ablation: term 1 only (movement) | -0.2452 | -0.4109 | -0.0832 | 0.1019 | -0.0003 | 0.2272 | -0.3571 | -0.6429 | -0.0714 |
| Ablation: term 2 only (occupancy) | -0.0926 | -0.2807 | 0.0523 | 0.0645 | -0.0609 | 0.1898 | -0.2143 | -0.7143 | 0.2857 |
| Ablation: term 3 only (context) | -0.0917 | -0.1401 | -0.0518 | 0.1334 | 0.0544 | 0.2033 | -0.3929 | -0.5952 | -0.1071 |
| Ablation: terms 1+2 (without context) | -0.0481 | -0.1219 | 0.0294 | 0.0437 | 0.0000 | 0.1310 | -0.1429 | -0.4286 | 0.0000 |
| Ablation: terms 1+3 (without occupancy) | -0.1409 | -0.2752 | -0.0075 | 0.0887 | -0.0080 | 0.1956 | -0.3571 | -0.6429 | 0.0000 |
| Ablation: terms 2+3 (without movement) | -0.0456 | -0.1546 | 0.0486 | 0.0536 | -0.0704 | 0.1673 | -0.1429 | -0.5714 | 0.3571 |
| Reference: equal weights | -0.0171 | -0.0824 | 0.0633 | 0.0226 | -0.0354 | 0.0975 | -0.2143 | -0.5000 | 0.0000 |

### 站位消融解释

- Ablation: terms 2+3 (without movement)：对比方法减 Ours 为 -0.0456，95% CI [-0.1546, 0.0486]；差异不显著。
- Ablation: terms 1+3 (without occupancy)：对比方法减 Ours 为 -0.1409，95% CI [-0.2752, -0.0075]；完整模型的 NDCG@3 显著更高。
- Ablation: terms 1+2 (without context)：对比方法减 Ours 为 -0.0481，95% CI [-0.1219, 0.0294]；差异不显著。
- Ablation: term 1 only (movement)：对比方法减 Ours 为 -0.2452，95% CI [-0.4109, -0.0832]；完整模型的 NDCG@3 显著更高。
- Ablation: term 2 only (occupancy)：对比方法减 Ours 为 -0.0926，95% CI [-0.2807, 0.0523]；差异不显著。
- Ablation: term 3 only (context)：对比方法减 Ours 为 -0.0917，95% CI [-0.1401, -0.0518]；完整模型的 NDCG@3 显著更高。

## 7. 结论边界

### 跨宫格尺寸泛化

每次完整留出一种宫格尺寸，只用其余尺寸重新选择权重：

| held_out_grid | method | weight_move | weight_occupancy | weight_context | test_scenarios | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2x2 | Cross-grid learned model | 0.1000 | 0.8000 | 0.1000 | 12.0000 | 0.9841 | 0.0058 | 0.9167 | 0.8936 |
| 2x2 | Equal-weight reference | 0.3333 | 0.3333 | 0.3333 | 12.0000 | 0.9452 | 0.0669 | 0.7500 | 0.7434 |
| 2x3 | Cross-grid learned model | 0.2000 | 0.7000 | 0.1000 | 18.0000 | 0.9255 | 0.0976 | 0.6667 | 0.8664 |
| 2x3 | Equal-weight reference | 0.3333 | 0.3333 | 0.3333 | 18.0000 | 0.8227 | 0.1978 | 0.5556 | 0.7400 |
| 3x2 | Cross-grid learned model | 0.2000 | 0.7000 | 0.1000 | 14.0000 | 0.9042 | 0.0249 | 0.8571 | 0.7978 |
| 3x2 | Equal-weight reference | 0.3333 | 0.3333 | 0.3333 | 14.0000 | 0.8824 | 0.0464 | 0.7143 | 0.7432 |
| 3x3 | Cross-grid learned model | 0.1000 | 0.8000 | 0.1000 | 32.0000 | 0.8863 | 0.0615 | 0.5938 | 0.8602 |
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
