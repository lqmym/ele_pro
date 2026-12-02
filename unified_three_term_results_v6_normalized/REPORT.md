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
$(0.100,0.650,0.250)$；站位开发集得到
$(0.175,0.725,0.100)$。两者均要求每项权重至少为 0.10，保证被称为“三项完整模型”的方案确实保留三项。排队不加正权重约束的耗时诊断解为
$(0.100,0.650,0.250)$，它必须与完整模型分开报告。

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
| Ours: learned unified three-term model | 0.1000 | 0.6500 | 0.2500 | 104.8350 | 222.0625 | 3.9861 | 692.1687 | 1.0000 |
| Diagnostic: unconstrained time-optimal weights | 0.1000 | 0.6500 | 0.2500 | 104.8350 | 222.0625 | 3.9861 | 692.1687 | 1.0000 |
| Reference: equal weights | 0.3333 | 0.3333 | 0.3333 | 106.7993 | 225.0625 | 4.6261 | 707.8303 | 1.0000 |
| Ablation: terms 2+3 (without movement) | 0.0000 | 0.7222 | 0.2778 | 105.2027 | 219.7250 | 3.7732 | 697.7657 | 1.0000 |
| Ablation: terms 1+3 (without occupancy) | 0.2857 | 0.0000 | 0.7143 | 105.9496 | 225.7250 | 4.6397 | 701.7520 | 1.0000 |
| Ablation: terms 1+2 (without context) | 0.1333 | 0.8667 | 0.0000 | 106.1010 | 208.5625 | 3.5589 | 703.7507 | 1.0000 |
| Ablation: term 1 only (movement) | 1.0000 | 0.0000 | 0.0000 | 110.1464 | 227.7250 | 4.6017 | 736.2420 | 1.0000 |
| Ablation: term 2 only (occupancy) | 0.0000 | 1.0000 | 0.0000 | 104.8970 | 208.8125 | 3.4480 | 699.9883 | 1.0000 |
| Ablation: term 3 only (context) | 0.0000 | 0.0000 | 1.0000 | 105.6170 | 216.6500 | 4.1763 | 699.9945 | 1.0000 |
| Baseline: minimax of three terms | 0.1000 | 0.6500 | 0.2500 | 108.3237 | 224.8125 | 4.4472 | 718.1761 | 1.0000 |
| Baseline: nearest elevator door | 0.3333 | 0.3333 | 0.3333 | 110.1464 | 227.7250 | 4.6017 | 736.2420 | 1.0000 |
| Baseline: shortest visible queue | 0.3333 | 0.3333 | 0.3333 | 104.8970 | 208.8125 | 3.4480 | 699.9883 | 1.0000 |
| Baseline: nearest car floor | 0.3333 | 0.3333 | 0.3333 | 107.9956 | 210.1500 | 4.0738 | 720.6264 | 1.0000 |
| Baseline: random choice | 0.3333 | 0.3333 | 0.3333 | 99.0919 | 213.8750 | 4.3948 | 648.1761 | 1.0000 |
| Lower bound: full-information one-step oracle | 0.3333 | 0.3333 | 0.3333 | 74.1761 | 145.0500 | 3.2810 | 444.9709 | 1.0000 |

配对差值定义为“对比方法减 Ours”；耗时为正表示 Ours 更快：

| method | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Ablation: term 1 only (movement) | 5.3114 | 3.2378 | 7.5529 | 0.6156 | 0.2107 | 1.0498 |
| Ablation: term 2 only (occupancy) | 0.0620 | -2.4633 | 2.4789 | -0.5381 | -0.9110 | -0.1614 |
| Ablation: term 3 only (context) | 0.7820 | -0.8572 | 2.3630 | 0.1902 | -0.1002 | 0.4802 |
| Ablation: terms 1+2 (without context) | 1.2660 | -0.8298 | 3.3418 | -0.4272 | -0.7825 | -0.1051 |
| Ablation: terms 1+3 (without occupancy) | 1.1146 | -0.1602 | 2.4011 | 0.6536 | 0.3794 | 0.9526 |
| Ablation: terms 2+3 (without movement) | 0.3677 | -0.7463 | 1.4691 | -0.2129 | -0.4056 | -0.0383 |
| Baseline: minimax of three terms | 3.4887 | 2.0446 | 5.0344 | 0.4611 | 0.2359 | 0.7389 |
| Baseline: nearest car floor | 3.1606 | 1.2468 | 5.0505 | 0.0877 | -0.3115 | 0.4833 |
| Baseline: nearest elevator door | 5.3114 | 2.9970 | 7.4412 | 0.6156 | 0.2060 | 1.0397 |
| Baseline: random choice | -5.7432 | -7.5215 | -4.0421 | 0.4087 | -0.0078 | 0.8317 |
| Baseline: shortest visible queue | 0.0620 | -2.4347 | 2.5014 | -0.5381 | -0.8904 | -0.1681 |
| Diagnostic: unconstrained time-optimal weights | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| Lower bound: full-information one-step oracle | -30.6589 | -32.7111 | -28.6940 | -0.7051 | -1.0809 | -0.3442 |
| Reference: equal weights | 1.9642 | 0.6200 | 3.2572 | 0.6400 | 0.3888 | 0.9287 |

### 排队消融解释

- Ablation: terms 2+3 (without movement)：对比方法减 Ours 为 0.368 s，95% CI [-0.746, 1.469]；差异不显著。
- Ablation: terms 1+3 (without occupancy)：对比方法减 Ours 为 1.115 s，95% CI [-0.160, 2.401]；差异不显著。
- Ablation: terms 1+2 (without context)：对比方法减 Ours 为 1.266 s，95% CI [-0.830, 3.342]；差异不显著。
- Ablation: term 1 only (movement)：对比方法减 Ours 为 5.311 s，95% CI [3.238, 7.553]；完整模型显著更快。
- Ablation: term 2 only (occupancy)：对比方法减 Ours 为 0.062 s，95% CI [-2.463, 2.479]；差异不显著。
- Ablation: term 3 only (context)：对比方法减 Ours 为 0.782 s，95% CI [-0.857, 2.363]；差异不显著。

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

完整模型是否优于所有单项和双项必须由上面的独立测试与置信区间决定，不能因为公式包含三个项就预设三项都有显著增益。如果某个消融显著更好，应将其报告为当前数据对该项必要性不足，而不能用正权重约束掩盖。排队结果反映当前仿真机制，站位结果反映当前问卷偏好；两者都需要在新建筑和真实机器人部署中做外部验证。

## 8. 图表

![两场景权重](figures/figure_1_learned_weights.png)

![排队权重搜索](figures/figure_2_queue_weight_search.png)

![全部独立测试](figures/figure_3_heldout_performance.png)

![站位权重搜索](figures/figure_4_station_weight_search.png)

![完整消融](figures/figure_5_complete_ablation.png)
