# 新统一二项模型：参数搜索、完整消融与仿真实验报告

## 1. 结论先行

- 排队无约束搜索得到 $w_C^Q=0.000$、$w_H^Q=1.000$、$\beta_Q=1$。因为 $w_C^Q=0$，它已退化为“只看队列压力”，与最短队列完全相同；正式集平均耗时 98.400 s 的排名不能作为新二项式优越性的证据。
- 排队要求 $0<w_C,w_H<1$ 且 $\beta>0$ 时，最佳非退化候选为 $w_C^Q=0.500$、$w_H^Q=0.500$、$\beta_Q=1$，它在结果表中单列，不冒充无约束最优解。
- 站位无约束搜索得到 $w_C^P=0.500$、$w_H^P=0.500$、$\beta_P=1$；独立问卷布局上的 NDCG@3 为 0.862，在公式与机器学习方法中列第 6。$\beta_P=0$ 表明开发问卷没有支持额外人流冲突惩罚。
- 站位最佳非退化候选为 $w_C^P=0.500$、$w_H^P=0.500$、$\beta_P=1$。
- 排队完整模型、仅第一项和仅第二项的正式集平均耗时分别为 98.400、107.567、98.400 s。站位对应 NDCG@3 分别为 0.862、0.859、0.764。是否支持“两项都有必要”，以第 5 节配对区间为准，不能只看点估计。
- 机器人到电梯门、到队尾或到站位格的距离均不进入新 Ours 得分；它们只在物理仿真中决定机器人真实移动耗时。

## 2. 最新统一公式

两个场景都最小化：

$$
\boxed{
J_s(c)=w_C^s\phi_C^s(c)+w_H^s\phi_H^s(c),
\qquad w_C^s+w_H^s=1
}
$$

$$
\boxed{
\phi_C^s(c)=\frac{\bar d_s(c)+\beta_s I_s(c)}{1+\beta_s},
\qquad
\phi_H^s(c)=\frac{\rho_s(c)}{1+\rho_s(c)}
}
$$

所有输入和分项均无量纲，$\phi_C,\phi_H,J\in[0,1]$。

### 2.1 排队选梯

$$
\bar d_Q(c)=
\frac{|r(f_c)-r(f_{\rm wait})|}
{\max\left(|r(f_{\min})-r(f_{\rm wait})|,
|r(f_{\max})-r(f_{\rm wait})|\right)}
$$

其中 $r(f)$ 是实际楼层序号映射，避免把不存在的 0 层算作一层。$I_Q=1$ 表示电梯显示方向相反或位于不利一侧，兼容时为 0；静止轿厢没有方向箭头，因此只判断其所在楼层一侧。

$$
\rho_Q(c)=\frac{N_Q(c)}{C},
\qquad
\phi_H^Q(c)=\frac{N_Q(c)}{N_Q(c)+C}.
$$

### 2.2 轿厢站位

$$
\bar d_P(c)=
\frac{\min_{a\in\mathcal C}\|p_c-a\|}
{\max_j\min_{a\in\mathcal C}\|p_j-a\|},
$$

$\mathcal C$ 为轿厢四个角点。候选位置越接近角落，成本越低；该定义适用于任意 $m\times n$ 网格，不再使用 $1-d_{\rm center}/d_{\max}$。$I_P=1$ 表示候选格处于预设的门—轿厢内部中央人流通道，否则为 0。

$$
\rho_P(c)=\frac{d_0}{d_{\rm near}(c)},
\qquad
\phi_H^P(c)=\frac{d_0}{d_{\rm near}(c)+d_0}.
$$

没有已占用人员时令 $\phi_H^P=0$。

## 3. 参数怎样得到

开发集穷举 $w_C\in[0,1]$（步长 0.5），冲突系数候选值为 0,1。排队以平均释放至目标层耗时为主目标，再依次以 P95、社交暴露和平衡性破同分；站位以问卷 NDCG@3 为主目标，再依次以选择遗憾和 Top-1 准确率破同分。没有规定权重必须非零，也没有用测试集修改参数。

| 场景 | $w_C$ | $w_H$ | $\beta$ | 开发目标 |
| --- | ---: | ---: | ---: | --- |
| 排队 | 0.000 | 1.000 | 1 | 最小化仿真总耗时 |
| 站位 | 0.500 | 0.500 | 1 | 最大化问卷 NDCG@3 |

非退化诊断参数（不用于替换无约束最优解）：排队 $(0.500,0.500,1)$；站位 $(0.500,0.500,1)$。

$\beta_s$ 不是第三个总成本项，而是第一项内部“发生一次二元冲突相当于多少个满量程空间失配”的系数。不过，$w_C$ 与 $\beta$ 都会改变第一项内部信号比例，因此报告同时保留完整搜索面，避免把参数可辨识性问题隐藏起来。

## 4. 数据划分与场景覆盖

- 排队：6 个开发场景、6 个独立留出消融场景、6 个独立正式场景；每场 8 个机器人按至少 5 s 间隔释放。
- 三套场景内容哈希互不重叠：True；每套内部场景内容唯一：True。
- 每个场景机器人方向严格为 4 上、4 下；负载、交通流、首机器人方向、8 种三梯兼容组合和 7 种非全静止运动组合均分层覆盖。
- 站位：问卷原始数据按几何布局组拆分；开发集 31 组，测试集 7 组，同一布局不会跨集合泄漏。
- 覆盖是因素级和受控随机覆盖，不是对连续到达时刻、全部乘客目的层和所有未来呼叫的穷举。

## 5. 独立留出实验

### 5.1 排队二项消融

| method_label | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | capacity_denial_rate | completion_rate |
| --- | --- | --- | --- | --- | --- |
| Ours: unified contextual two-term | 101.718 | 174.900 | 3.114 | 0.000 | 1.000 |
| Ablation: interaction pressure only | 101.718 | 174.900 | 3.114 | 0.000 | 1.000 |
| Legacy normalized three-term model | 103.837 | 193.650 | 3.416 | 0.021 | 1.000 |
| Ablation: context mismatch only | 105.004 | 194.787 | 4.389 | 0.021 | 1.000 |
| Diagnostic: best non-degenerate two-term | 106.233 | 196.700 | 3.871 | 0.021 | 1.000 |
| Reference: equal two-term weights | 106.233 | 196.700 | 3.871 | 0.021 | 1.000 |
| Reference: minimax of two terms | 106.233 | 196.700 | 3.871 | 0.021 | 1.000 |

配对差值定义为“对比方法减 Ours”，耗时差为正才表示 Ours 更快：

| method_label | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Ablation: context mismatch only | 3.286 | 0.925 | 5.737 | 1.275 | -0.704 | 3.282 |
| Reference: equal two-term weights | 4.516 | 1.795 | 8.606 | 0.756 | -1.128 | 2.902 |
| Ablation: interaction pressure only | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Legacy normalized three-term model | 2.120 | -3.041 | 7.515 | 0.302 | -1.626 | 2.076 |
| Reference: minimax of two terms | 4.516 | 0.494 | 7.833 | 0.756 | -0.988 | 3.047 |
| Diagnostic: best non-degenerate two-term | 4.516 | 0.361 | 8.259 | 0.756 | -0.727 | 3.222 |

### 5.2 站位完整消融与模型比较

NDCG@3 越大越好，选择遗憾越小越好，Top-1 即选中问卷最高票位置的准确率：

| method_label | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy | selected_flow_conflict |
| --- | --- | --- | --- | --- | --- |
| Random forest | 0.986 | 0.000 | 1.000 | 0.988 | 0.286 |
| Legacy normalized three-term model | 0.979 | 0.018 | 0.857 | 0.971 | 0.286 |
| Ridge regression | 0.971 | 0.000 | 1.000 | 0.956 | 0.286 |
| Gradient boosting | 0.963 | 0.000 | 1.000 | 0.952 | 0.286 |
| K-nearest-neighbor regression | 0.945 | 0.037 | 0.929 | 0.915 | 0.286 |
| Reference: equal two-term weights | 0.862 | 0.207 | 0.405 | 0.751 | 0.286 |
| Diagnostic: best non-degenerate two-term | 0.862 | 0.207 | 0.405 | 0.751 | 0.286 |
| Ours: unified contextual two-term | 0.862 | 0.207 | 0.405 | 0.751 | 0.286 |
| Ablation: context mismatch only | 0.859 | 0.203 | 0.500 | 0.750 | 0.286 |
| Reference: minimax of two terms | 0.827 | 0.207 | 0.405 | 0.729 | 0.286 |
| Ablation: interaction pressure only | 0.764 | 0.240 | 0.238 | 0.574 | 0.524 |

站位配对差值为“对比方法减 Ours”；NDCG 差为负表示 Ours 更好：

| method_label | delta_ndcg_at_3 | delta_ndcg_at_3_ci_low | delta_ndcg_at_3_ci_high | delta_choice_regret | delta_choice_regret_ci_low | delta_choice_regret_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Ablation: context mismatch only | -0.003 | -0.030 | 0.028 | -0.004 | -0.022 | 0.014 |
| Reference: equal two-term weights | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Gradient boosting | 0.101 | 0.069 | 0.146 | -0.207 | -0.281 | -0.120 |
| Ablation: interaction pressure only | -0.098 | -0.142 | -0.051 | 0.033 | 0.000 | 0.073 |
| K-nearest-neighbor regression | 0.083 | 0.047 | 0.125 | -0.170 | -0.221 | -0.102 |
| Legacy normalized three-term model | 0.117 | 0.080 | 0.166 | -0.189 | -0.309 | -0.123 |
| Reference: minimax of two terms | -0.035 | -0.067 | -0.008 | 0.000 | 0.000 | 0.000 |
| Diagnostic: best non-degenerate two-term | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Random forest | 0.124 | 0.071 | 0.175 | -0.207 | -0.317 | -0.138 |
| Ridge regression | 0.108 | 0.062 | 0.144 | -0.207 | -0.296 | -0.134 |

机器学习模型只作为问卷拟合上限型对照。它们使用开发布局训练，不能提供二项公式的可解释性，也不能替代跨网格的显式几何定义。

## 6. 102 个固定正式排队场景

| method_label | mean_total_trip_time | mean_total_time_ci_low | mean_total_time_ci_high | p95_total_trip_time | mean_social_exposure | capacity_denial_rate | mean_gap_to_best_tested |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Full-information one-step oracle | 77.989 | 71.260 | 84.621 | 146.687 | 3.697 | 0.000 | 22.474 |
| Ours: unified contextual two-term | 98.400 | 88.636 | 104.733 | 195.887 | 4.139 | 0.042 | 42.885 |
| Ablation: interaction pressure only | 98.400 | 91.392 | 104.569 | 195.887 | 4.139 | 0.042 | 42.885 |
| Shortest visible queue | 98.400 | 90.291 | 104.868 | 195.887 | 4.139 | 0.042 | 42.885 |
| Nearest elevator door | 101.629 | 92.229 | 108.830 | 174.062 | 4.826 | 0.021 | 46.115 |
| Random choice | 103.681 | 91.971 | 113.135 | 211.850 | 5.318 | 0.062 | 48.167 |
| Legacy normalized three-term model | 105.676 | 99.018 | 111.720 | 215.112 | 5.115 | 0.062 | 50.161 |
| Reference: minimax of two terms | 107.400 | 101.212 | 113.695 | 206.975 | 5.850 | 0.062 | 51.885 |
| Diagnostic: best non-degenerate two-term | 107.567 | 100.494 | 113.554 | 215.112 | 5.759 | 0.083 | 52.052 |
| Ablation: context mismatch only | 107.567 | 101.451 | 113.537 | 215.112 | 5.759 | 0.083 | 52.052 |
| Reference: equal two-term weights | 107.567 | 101.909 | 113.435 | 215.112 | 5.759 | 0.083 | 52.052 |
| Minimum observable arrival estimate | 107.567 | 101.526 | 113.410 | 215.112 | 5.759 | 0.083 | 52.052 |
| Nearest car floor | 111.869 | 104.270 | 118.680 | 206.525 | 6.328 | 0.042 | 56.354 |

| method_label | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Ablation: context mismatch only | 9.167 | 2.447 | 16.698 | 1.620 | -0.405 | 3.510 |
| Reference: equal two-term weights | 9.167 | 2.061 | 15.548 | 1.620 | -0.528 | 4.293 |
| Minimum observable arrival estimate | 9.167 | -0.632 | 15.755 | 1.620 | -0.592 | 3.852 |
| Full-information one-step oracle | -20.411 | -26.391 | -15.081 | -0.442 | -0.746 | 0.028 |
| Ablation: interaction pressure only | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Legacy normalized three-term model | 7.276 | 0.062 | 14.074 | 0.976 | -0.455 | 2.695 |
| Reference: minimax of two terms | 9.000 | -1.660 | 16.042 | 1.711 | -0.746 | 3.721 |
| Nearest car floor | 13.469 | 1.777 | 22.075 | 2.189 | -0.710 | 4.134 |
| Nearest elevator door | 3.229 | -5.997 | 11.999 | 0.687 | -0.744 | 2.281 |
| Diagnostic: best non-degenerate two-term | 9.167 | -0.293 | 16.505 | 1.620 | -0.919 | 2.920 |
| Random choice | 5.281 | 0.573 | 14.396 | 1.179 | -0.402 | 2.669 |
| Shortest visible queue | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |

“Minimum observable arrival estimate”使用可见楼层、方向和运动阶段形成的粗略 ETA；它是现实可部署但建模假设更强的对照。“Full-information one-step oracle”枚举三门并读取完整未来仿真，只是不可部署的下界。其他可部署策略均不读取电梯调度接口、乘客目的方向或未来呼叫。

## 7. 消融结果应如何解释

- 若“仅第一项减 Ours”的耗时区间完全大于 0，第二项对排队效率有独立增益；若跨 0，则不能宣称第二项必要；若完全小于 0，则完整模型反而被第二项拖慢。
- 若“仅第二项减 Ours”的区间完全大于 0，第一项有独立增益。站位 NDCG 使用相反判据：对比方法减 Ours 的区间完全小于 0，表示 Ours 显著更好。
- Ours 的创新证据应同时包含统一数学结构、可解释输入、跨网格定义和消融结果，不能仅凭“考虑因素更多”成立。
- 本次无约束搜索在两个场景都主动关闭了冲突信息（排队令 $w_C=0$，站位令 $\beta=0$）。因此当前实验结论是：**这个新二项结构形式统一，但第一项尚未获得数据支持，不能作为已验证的最终创新模型。**

## 8. 固定参数与实时计算量

| 参数 | 当前值 | 说明 |
| --- | ---: | --- |
| 电梯额定容量 $C$ | 9 人 | 仿真容量约束；部署时使用真实额定容量 |
| 站位距离锚点 $d_0$ | 1.2 m | 交互成本为 0.5 的距离先验 |
| 机器人最大速度 | 0.90 m/s | 只用于真实运动，不进入 Ours 评分 |
| 开门/最短保持/关门 | 1.9/2.0/2.6 s | 仿真工程设定 |
| 乘客登梯/下梯 | 1.5/1.0 s/人 | 逐人转移，非瞬时进入 |
| 登梯批启动反应 | 1.0 s | 每批开始移动的工程设定 |
| 机器人登梯登记 | 3.0 s | 有容量且完成后才允许关门 |
| 层高/额定速度/加速度 | 3.3 m / 1.75 m/s / 1.0 m/s² | 仅用于物理运行过程 |

电梯楼层、显示方向、队列人数、候选格坐标、最近人员距离和地图边界均在部署时实时计算，不属于固定参数。

## 9. 图表与可视化

![学习参数](figures/figure_1_learned_parameters.png)

![参数搜索](figures/figure_2_parameter_search.png)

![正式排队比较](figures/figure_3_formal_queue_comparison.png)

![排队配对差值](figures/figure_4_paired_queue_differences.png)

![完整消融](figures/figure_5_complete_ablation.png)

![站位模型比较](figures/figure_6_station_model_comparison.png)

![第一项响应](figures/figure_7_context_term_response.png)

![场景分布](figures/figure_8_scenario_design.png)

- [Ours 场景 2002 动画](replays/scenario_2002_ours_two_term.mp4)
- [Ours 场景 2002 静态快照](replays/scenario_2002_ours_two_term_snapshot.png)
- [旧三项同场景动画](replays/scenario_2002_legacy_three_term.mp4)

## 10. 适用边界

- 第一项不是精确到达时间；排队只使用一帧楼层—方向状态，因此无法知道中途停靠、轿厢载重和调度计划。
- 站位中央人流通道是必须明确写出的先验假设，尚没有问卷直接标注“未来行人实际路径”。
- 在 $2\times2$ 网格中四格都是角落，且两列都属于中央通道，第一项不产生位置区分；此时选择由第二项决定。这是几何定义的自然退化，不应隐藏。
- 问卷测试只有 7 个独立布局组，站位显著性和机器学习排名仍需更多独立问卷复核。
