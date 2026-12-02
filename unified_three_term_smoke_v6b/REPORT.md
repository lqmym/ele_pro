# 归一化统一三项模型实验报告

## 1. 最终模型

本次实验使用已经确认的归一化三项成本模型：

$$
J_s(c)=sum_{k=1}^3 w_k^sphi_k^s(c),qquad
w_k^sgeq0,qquad sum_{k=1}^3w_k^s=1,qquad
c_s^ast=argmin_cJ_s(c).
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
$(0.333,0.333,0.333)$；站位开发集得到
$(0.333,0.333,0.333)$。两者均要求每项权重至少为 0.10，保证被称为“三项完整模型”的方案确实保留三项。排队不加正权重约束的耗时诊断解为
$(0.500,0.000,0.500)$，它必须与完整模型分开报告。

## 3. 数据隔离与评价指标

- 排队权重只使用 3 个开发场景；3 个独立场景只作最终消融和基线比较。低、中、高负载场景按相同外部条件配对，bootstrap 以配对组聚类。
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
| Ours: learned unified three-term model | 0.3333 | 0.3333 | 0.3333 | 102.8792 | 206.0125 | 4.8044 | 694.4833 | 1.0000 |
| Diagnostic: unconstrained time-optimal weights | 0.5000 | 0.0000 | 0.5000 | 101.2229 | 206.0125 | 4.3248 | 681.2333 | 1.0000 |
| Reference: equal weights | 0.3333 | 0.3333 | 0.3333 | 102.8792 | 206.0125 | 4.8044 | 694.4833 | 1.0000 |
| Ablation: terms 2+3 (without movement) | 0.0000 | 0.5000 | 0.5000 | 97.1604 | 181.8000 | 4.4961 | 668.9833 | 1.0000 |
| Ablation: terms 1+3 (without occupancy) | 0.5000 | 0.0000 | 0.5000 | 101.2229 | 206.0125 | 4.3248 | 681.2333 | 1.0000 |
| Ablation: terms 1+2 (without context) | 0.5000 | 0.5000 | 0.0000 | 91.2229 | 177.9125 | 0.7704 | 589.3167 | 1.0000 |
| Ablation: term 1 only (movement) | 1.0000 | 0.0000 | 0.0000 | 97.5458 | 206.0125 | 1.9452 | 663.2333 | 1.0000 |
| Ablation: term 2 only (occupancy) | 0.0000 | 1.0000 | 0.0000 | 79.8687 | 181.8000 | 2.9584 | 537.8167 | 1.0000 |
| Ablation: term 3 only (context) | 0.0000 | 0.0000 | 1.0000 | 106.4104 | 181.8000 | 5.7400 | 738.7333 | 1.0000 |
| Baseline: minimax of three terms | 0.3333 | 0.3333 | 0.3333 | 95.4000 | 206.0125 | 2.6919 | 643.1500 | 1.0000 |
| Baseline: nearest elevator door | 0.3333 | 0.3333 | 0.3333 | 97.5458 | 206.0125 | 1.9452 | 663.2333 | 1.0000 |
| Baseline: shortest visible queue | 0.3333 | 0.3333 | 0.3333 | 79.8687 | 181.8000 | 2.9584 | 537.8167 | 1.0000 |
| Baseline: nearest car floor | 0.3333 | 0.3333 | 0.3333 | 109.5562 | 203.9750 | 5.2639 | 749.5667 | 1.0000 |
| Baseline: random choice | 0.3333 | 0.3333 | 0.3333 | 91.9417 | 177.9500 | 4.3438 | 600.9000 | 1.0000 |
| Lower bound: full-information one-step oracle | 0.3333 | 0.3333 | 0.3333 | 65.0875 | 125.5375 | 0.9288 | 393.1500 | 1.0000 |

配对差值定义为“对比方法减 Ours”；耗时为正表示 Ours 更快：

| method | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Ablation: term 1 only (movement) | -5.3333 | -5.3333 | -5.3333 | -2.8593 | -2.8593 | -2.8593 |
| Ablation: term 2 only (occupancy) | -23.0104 | -23.0104 | -23.0104 | -1.8460 | -1.8460 | -1.8460 |
| Ablation: term 3 only (context) | 3.5312 | 3.5312 | 3.5312 | 0.9356 | 0.9356 | 0.9356 |
| Ablation: terms 1+2 (without context) | -11.6562 | -11.6562 | -11.6562 | -4.0340 | -4.0340 | -4.0340 |
| Ablation: terms 1+3 (without occupancy) | -1.6562 | -1.6562 | -1.6562 | -0.4797 | -0.4797 | -0.4797 |
| Ablation: terms 2+3 (without movement) | -5.7188 | -5.7188 | -5.7188 | -0.3083 | -0.3083 | -0.3083 |
| Baseline: minimax of three terms | -7.4792 | -7.4792 | -7.4792 | -2.1125 | -2.1125 | -2.1125 |
| Baseline: nearest car floor | 6.6771 | 6.6771 | 6.6771 | 0.4594 | 0.4594 | 0.4594 |
| Baseline: nearest elevator door | -5.3333 | -5.3333 | -5.3333 | -2.8593 | -2.8593 | -2.8593 |
| Baseline: random choice | -10.9375 | -10.9375 | -10.9375 | -0.4606 | -0.4606 | -0.4606 |
| Baseline: shortest visible queue | -23.0104 | -23.0104 | -23.0104 | -1.8460 | -1.8460 | -1.8460 |
| Diagnostic: unconstrained time-optimal weights | -1.6562 | -1.6562 | -1.6562 | -0.4797 | -0.4797 | -0.4797 |
| Lower bound: full-information one-step oracle | -37.7917 | -37.7917 | -37.7917 | -3.8756 | -3.8756 | -3.8756 |
| Reference: equal weights | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |

### 排队消融解释

- Ablation: terms 2+3 (without movement)：对比方法减 Ours 为 -5.719 s，95% CI [-5.719, -5.719]；该消融显著更快，完整模型在此比较中没有优势。
- Ablation: terms 1+3 (without occupancy)：对比方法减 Ours 为 -1.656 s，95% CI [-1.656, -1.656]；该消融显著更快，完整模型在此比较中没有优势。
- Ablation: terms 1+2 (without context)：对比方法减 Ours 为 -11.656 s，95% CI [-11.656, -11.656]；该消融显著更快，完整模型在此比较中没有优势。
- Ablation: term 1 only (movement)：对比方法减 Ours 为 -5.333 s，95% CI [-5.333, -5.333]；该消融显著更快，完整模型在此比较中没有优势。
- Ablation: term 2 only (occupancy)：对比方法减 Ours 为 -23.010 s，95% CI [-23.010, -23.010]；该消融显著更快，完整模型在此比较中没有优势。
- Ablation: term 3 only (context)：对比方法减 Ours 为 3.531 s，95% CI [3.531, 3.531]；完整模型显著更快。

全信息单步 Oracle 使用仿真未来事件，只作为不可部署的性能下界；它不参与权重训练，也不代表现实中可调用的电梯接口。其余最近门、最短队列、最近轿厢楼层、随机和 minimax 均为可复现基线。

## 6. 站位独立测试

| method | weight_move | weight_occupancy | weight_context | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Ours: learned unified three-term model | 0.3333 | 0.3333 | 0.3333 | 0.8803 | 0.0736 | 0.5714 | 0.8091 |
| Ablation: terms 2+3 (without movement) | 0.0000 | 0.5000 | 0.5000 | 0.8680 | 0.1046 | 0.6429 | 0.7995 |
| Ablation: terms 1+3 (without occupancy) | 0.5000 | 0.0000 | 0.5000 | 0.7789 | 0.1397 | 0.4286 | 0.7267 |
| Ablation: terms 1+2 (without context) | 0.5000 | 0.5000 | 0.0000 | 0.7435 | 0.1529 | 0.4286 | 0.6390 |
| Ablation: term 1 only (movement) | 1.0000 | 0.0000 | 0.0000 | 0.6522 | 0.1529 | 0.4286 | 0.5663 |
| Ablation: term 2 only (occupancy) | 0.0000 | 1.0000 | 0.0000 | 0.8048 | 0.1155 | 0.5714 | 0.7205 |
| Ablation: term 3 only (context) | 0.0000 | 0.0000 | 1.0000 | 0.8057 | 0.1844 | 0.3929 | 0.7180 |
| Reference: equal weights | 0.3333 | 0.3333 | 0.3333 | 0.8803 | 0.0736 | 0.5714 | 0.8091 |

配对差值定义为“对比方法减 Ours”；NDCG@3 为负表示 Ours 更高：

| method | delta_ndcg_at_3 | delta_ndcg_at_3_ci_low | delta_ndcg_at_3_ci_high | delta_choice_regret | delta_choice_regret_ci_low | delta_choice_regret_ci_high | delta_top1_accuracy | delta_top1_accuracy_ci_low | delta_top1_accuracy_ci_high |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Ablation: term 1 only (movement) | -0.2280 | -0.3926 | -0.0813 | 0.0793 | 0.0000 | 0.1920 | -0.1429 | -0.3607 | 0.0000 |
| Ablation: term 2 only (occupancy) | -0.0755 | -0.3166 | 0.1266 | 0.0419 | -0.0899 | 0.1768 | 0.0000 | -0.6429 | 0.6429 |
| Ablation: term 3 only (context) | -0.0746 | -0.1474 | -0.0114 | 0.1108 | 0.0339 | 0.1739 | -0.1786 | -0.4405 | 0.1390 |
| Ablation: terms 1+2 (without context) | -0.1368 | -0.2197 | -0.0539 | 0.0793 | 0.0000 | 0.1587 | -0.1429 | -0.4286 | 0.0000 |
| Ablation: terms 1+3 (without occupancy) | -0.1013 | -0.1803 | -0.0211 | 0.0661 | 0.0000 | 0.1587 | -0.1429 | -0.4286 | 0.0000 |
| Ablation: terms 2+3 (without movement) | -0.0123 | -0.1112 | 0.0759 | 0.0310 | -0.1075 | 0.1782 | 0.0714 | -0.3946 | 0.6089 |
| Reference: equal weights | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |

### 站位消融解释

- Ablation: terms 2+3 (without movement)：对比方法减 Ours 为 -0.0123，95% CI [-0.1112, 0.0759]；差异不显著。
- Ablation: terms 1+3 (without occupancy)：对比方法减 Ours 为 -0.1013，95% CI [-0.1803, -0.0211]；完整模型的 NDCG@3 显著更高。
- Ablation: terms 1+2 (without context)：对比方法减 Ours 为 -0.1368，95% CI [-0.2197, -0.0539]；完整模型的 NDCG@3 显著更高。
- Ablation: term 1 only (movement)：对比方法减 Ours 为 -0.2280，95% CI [-0.3926, -0.0813]；完整模型的 NDCG@3 显著更高。
- Ablation: term 2 only (occupancy)：对比方法减 Ours 为 -0.0755，95% CI [-0.3166, 0.1266]；差异不显著。
- Ablation: term 3 only (context)：对比方法减 Ours 为 -0.0746，95% CI [-0.1474, -0.0114]；完整模型的 NDCG@3 显著更高。

## 7. 结论边界

完整模型是否优于所有单项和双项必须由上面的独立测试与置信区间决定，不能因为公式包含三个项就预设三项都有显著增益。如果某个消融显著更好，应将其报告为当前数据对该项必要性不足，而不能用正权重约束掩盖。排队结果反映当前仿真机制，站位结果反映当前问卷偏好；两者都需要在新建筑和真实机器人部署中做外部验证。

## 8. 图表

![两场景权重](figures/figure_1_learned_weights.png)

![排队权重搜索](figures/figure_2_queue_weight_search.png)

![全部独立测试](figures/figure_3_heldout_performance.png)

![站位权重搜索](figures/figure_4_station_weight_search.png)

![完整消融](figures/figure_5_complete_ablation.png)
