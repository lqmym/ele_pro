# 新统一二项模型：参数搜索、完整消融与仿真实验报告

## 1. 结论先行

- 排队无约束搜索得到 $w_C^Q=0.000$、$w_H^Q=1.000$。因为 $w_C^Q=0$，它已退化为“只看队列压力”，与最短队列完全相同；此时 $\beta_Q$ 对得分没有任何影响，程序为复现并列解记录为 1，但统计上不可辨识。正式集平均耗时 103.090 s 的排名不能作为新二项式优越性的证据。
- 排队要求 $0<w_C,w_H<1$ 且 $\beta>0$ 时，最佳非退化候选为 $w_C^Q=0.150$、$w_H^Q=0.850$、$\beta_Q=4$，它在结果表中单列，不冒充无约束最优解。
- 站位无约束搜索得到 $w_C^P=0.050$、$w_H^P=0.950$、$\beta_P=0$；独立问卷布局上的 NDCG@3 为 0.830，在公式与机器学习方法中列第 10。$\beta_P=0$ 表明开发问卷没有支持额外人流冲突惩罚。
- 站位最佳非退化候选为 $w_C^P=0.050$、$w_H^P=0.950$、$\beta_P=0.125$。
- 排队完整模型、仅第一项和仅第二项的正式集平均耗时分别为 103.090、107.002、103.090 s。站位对应 NDCG@3 分别为 0.830、0.855、0.764。是否支持“两项都有必要”，以第 5 节配对区间为准，不能只看点估计。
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

开发集穷举 $w_C\in[0,1]$（步长 0.05），冲突系数候选值为 0,0.125,0.25,0.5,1,2,4,8。排队以平均释放至目标层耗时为主目标，再依次以 P95、社交暴露和平衡性破同分；站位以问卷 NDCG@3 为主目标，再依次以选择遗憾和 Top-1 准确率破同分。没有规定权重必须非零，也没有用测试集修改参数。

| 场景 | $w_C$ | $w_H$ | $\beta$ | 开发目标 |
| --- | ---: | ---: | ---: | --- |
| 排队 | 0.000 | 1.000 | 1 | 最小化仿真总耗时 |
| 站位 | 0.050 | 0.950 | 0 | 最大化问卷 NDCG@3 |

非退化诊断参数（不用于替换无约束最优解）：排队 $(0.150,0.850,4)$；站位 $(0.050,0.950,0.125)$。

$\beta_s$ 不是第三个总成本项，而是第一项内部“发生一次二元冲突相当于多少个满量程空间失配”的系数。不过，$w_C$ 与 $\beta$ 都会改变第一项内部信号比例，因此报告同时保留完整搜索面，避免把参数可辨识性问题隐藏起来。

## 4. 数据划分与场景覆盖

- 排队：180 个开发场景、201 个独立留出消融场景、102 个独立正式场景；每场 8 个机器人按至少 5 s 间隔释放。
- 三套场景内容哈希互不重叠：True；每套内部场景内容唯一：True。
- 每个场景机器人方向严格为 4 上、4 下；负载、交通流、首机器人方向、8 种三梯兼容组合和 7 种非全静止运动组合均分层覆盖。
- 站位：问卷原始数据按几何布局组拆分；开发集 31 组，测试集 7 组，同一布局不会跨集合泄漏。
- 覆盖是因素级和受控随机覆盖，不是对连续到达时刻、全部乘客目的层和所有未来呼叫的穷举。

## 5. 独立留出实验

### 5.1 排队二项消融

| method_label | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | capacity_denial_rate | completion_rate |
| --- | --- | --- | --- | --- | --- |
| Ours: unified contextual two-term | 102.569 | 207.475 | 3.859 | 0.029 | 1.000 |
| Ablation: interaction pressure only | 102.569 | 207.475 | 3.859 | 0.029 | 1.000 |
| Diagnostic: best non-degenerate two-term | 105.628 | 223.725 | 4.316 | 0.046 | 1.000 |
| Ablation: context mismatch only | 106.421 | 226.062 | 4.933 | 0.044 | 1.000 |
| Reference: equal two-term weights | 106.430 | 225.900 | 4.649 | 0.044 | 1.000 |
| Legacy normalized three-term model | 106.534 | 220.562 | 4.365 | 0.042 | 1.000 |
| Reference: minimax of two terms | 106.582 | 224.900 | 4.757 | 0.047 | 1.000 |

配对差值定义为“对比方法减 Ours”，耗时差为正才表示 Ours 更快：

| method_label | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Ablation: context mismatch only | 3.851 | 2.415 | 5.249 | 1.074 | 0.804 | 1.353 |
| Reference: equal two-term weights | 3.861 | 2.572 | 5.320 | 0.790 | 0.543 | 1.048 |
| Ablation: interaction pressure only | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Legacy normalized three-term model | 3.965 | 2.616 | 5.369 | 0.506 | 0.245 | 0.764 |
| Reference: minimax of two terms | 4.012 | 2.499 | 5.519 | 0.898 | 0.619 | 1.182 |
| Diagnostic: best non-degenerate two-term | 3.058 | 1.564 | 4.518 | 0.458 | 0.240 | 0.697 |

### 5.2 站位完整消融与模型比较

NDCG@3 越大越好，选择遗憾越小越好，Top-1 即选中问卷最高票位置的准确率：

| method_label | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy | selected_flow_conflict |
| --- | --- | --- | --- | --- | --- |
| Random forest | 0.986 | 0.000 | 1.000 | 0.988 | 0.286 |
| Legacy normalized three-term model | 0.979 | 0.018 | 0.857 | 0.971 | 0.286 |
| Ridge regression | 0.971 | 0.000 | 1.000 | 0.956 | 0.286 |
| Gradient boosting | 0.963 | 0.000 | 1.000 | 0.952 | 0.286 |
| K-nearest-neighbor regression | 0.945 | 0.037 | 0.929 | 0.915 | 0.286 |
| Reference: equal two-term weights | 0.858 | 0.207 | 0.405 | 0.739 | 0.286 |
| Ablation: context mismatch only | 0.855 | 0.203 | 0.500 | 0.740 | 0.286 |
| Reference: minimax of two terms | 0.850 | 0.207 | 0.405 | 0.733 | 0.286 |
| Diagnostic: best non-degenerate two-term | 0.834 | 0.218 | 0.333 | 0.717 | 0.429 |
| Ours: unified contextual two-term | 0.830 | 0.218 | 0.333 | 0.709 | 0.429 |
| Ablation: interaction pressure only | 0.764 | 0.240 | 0.238 | 0.574 | 0.524 |

站位配对差值为“对比方法减 Ours”；NDCG 差为负表示 Ours 更好：

| method_label | delta_ndcg_at_3 | delta_ndcg_at_3_ci_low | delta_ndcg_at_3_ci_high | delta_choice_regret | delta_choice_regret_ci_low | delta_choice_regret_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Ablation: context mismatch only | 0.025 | -0.002 | 0.062 | -0.015 | -0.047 | 0.014 |
| Reference: equal two-term weights | 0.028 | 0.000 | 0.071 | -0.011 | -0.033 | 0.000 |
| Gradient boosting | 0.134 | 0.073 | 0.201 | -0.218 | -0.310 | -0.123 |
| Ablation: interaction pressure only | -0.066 | -0.126 | -0.018 | 0.022 | 0.000 | 0.065 |
| K-nearest-neighbor regression | 0.115 | 0.057 | 0.193 | -0.181 | -0.238 | -0.111 |
| Legacy normalized three-term model | 0.150 | 0.091 | 0.197 | -0.200 | -0.304 | -0.095 |
| Reference: minimax of two terms | 0.020 | -0.004 | 0.064 | -0.011 | -0.033 | 0.000 |
| Diagnostic: best non-degenerate two-term | 0.004 | 0.000 | 0.013 | 0.000 | 0.000 | 0.000 |
| Random forest | 0.157 | 0.087 | 0.235 | -0.218 | -0.312 | -0.125 |
| Ridge regression | 0.141 | 0.083 | 0.201 | -0.218 | -0.313 | -0.127 |

机器学习模型只作为问卷拟合上限型对照。它们使用开发布局训练，不能提供二项公式的可解释性，也不能替代跨网格的显式几何定义。

## 6. 102 个固定正式排队场景

| method_label | mean_total_trip_time | mean_total_time_ci_low | mean_total_time_ci_high | p95_total_trip_time | mean_social_exposure | capacity_denial_rate | mean_gap_to_best_tested |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Full-information one-step oracle | 79.094 | 77.298 | 81.074 | 147.212 | 3.678 | 0.007 | 20.784 |
| Ours: unified contextual two-term | 103.090 | 101.187 | 105.145 | 208.088 | 3.955 | 0.026 | 44.780 |
| Ablation: interaction pressure only | 103.090 | 100.907 | 105.046 | 208.088 | 3.955 | 0.026 | 44.780 |
| Shortest visible queue | 103.090 | 101.002 | 105.101 | 208.088 | 3.955 | 0.026 | 44.780 |
| Random choice | 105.442 | 103.587 | 107.351 | 212.337 | 4.980 | 0.031 | 47.132 |
| Nearest elevator door | 106.003 | 104.223 | 107.846 | 211.900 | 5.198 | 0.028 | 47.693 |
| Diagnostic: best non-degenerate two-term | 106.712 | 104.588 | 108.639 | 224.900 | 3.951 | 0.043 | 48.402 |
| Ablation: context mismatch only | 107.002 | 104.826 | 108.859 | 223.275 | 4.600 | 0.038 | 48.692 |
| Minimum observable arrival estimate | 107.002 | 104.930 | 108.958 | 223.275 | 4.600 | 0.038 | 48.692 |
| Reference: equal two-term weights | 107.488 | 105.471 | 109.384 | 222.588 | 4.422 | 0.036 | 49.178 |
| Legacy normalized three-term model | 107.752 | 105.728 | 109.648 | 221.713 | 4.238 | 0.034 | 49.442 |
| Reference: minimax of two terms | 108.576 | 106.681 | 110.362 | 224.212 | 4.458 | 0.039 | 50.266 |
| Nearest car floor | 111.503 | 109.579 | 113.191 | 213.525 | 5.008 | 0.026 | 53.193 |

| method_label | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Ablation: context mismatch only | 3.912 | 1.871 | 6.118 | 0.644 | 0.310 | 1.010 |
| Reference: equal two-term weights | 4.399 | 2.424 | 6.450 | 0.467 | 0.141 | 0.795 |
| Minimum observable arrival estimate | 3.912 | 2.019 | 6.137 | 0.644 | 0.305 | 0.992 |
| Full-information one-step oracle | -23.995 | -25.883 | -21.988 | -0.277 | -0.568 | -0.018 |
| Ablation: interaction pressure only | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Legacy normalized three-term model | 4.662 | 2.963 | 6.384 | 0.283 | -0.005 | 0.565 |
| Reference: minimax of two terms | 5.486 | 3.677 | 7.421 | 0.503 | 0.194 | 0.822 |
| Nearest car floor | 8.413 | 6.489 | 10.375 | 1.052 | 0.634 | 1.472 |
| Nearest elevator door | 2.914 | 1.075 | 4.853 | 1.243 | 0.835 | 1.667 |
| Diagnostic: best non-degenerate two-term | 3.623 | 1.777 | 5.390 | -0.004 | -0.297 | 0.287 |
| Random choice | 2.353 | 0.194 | 4.613 | 1.025 | 0.638 | 1.436 |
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

- [Ours 场景 2067 动画](replays/scenario_2067_ours_two_term.mp4)
- [Ours 场景 2067 静态快照](replays/scenario_2067_ours_two_term_snapshot.png)
- [旧三项同场景动画](replays/scenario_2067_legacy_three_term.mp4)

## 10. 适用边界

- 第一项不是精确到达时间；排队只使用一帧楼层—方向状态，因此无法知道中途停靠、轿厢载重和调度计划。
- 站位中央人流通道是必须明确写出的先验假设，尚没有问卷直接标注“未来行人实际路径”。
- 在 $2\times2$ 网格中四格都是角落，且两列都属于中央通道，第一项不产生位置区分；此时选择由第二项决定。这是几何定义的自然退化，不应隐藏。
- 问卷测试只有 7 个独立布局组，站位显著性和机器学习排名仍需更多独立问卷复核。
