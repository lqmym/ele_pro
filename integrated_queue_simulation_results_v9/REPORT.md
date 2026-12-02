# 三电梯连续多机器人排队与站位仿真报告（旧版本）

> 本报告保留用于旧三项模型复现。当前 Ours 已改为统一二项模型，最新仿真、权重和消融见[二项模型正式报告](../unified_two_term_results_v1/REPORT.md)。

## 1. 同一个公式如何用于两个场景

排队与站位共用同一个总式和同一个无量纲化方法：

$$
\boxed{
J_s(c)=\sum_{k=1}^3 w_k^s\phi_k^s(c),\qquad
\phi_1^s=\frac{A_1^s}{T_0},\quad
\phi_2^s=\frac{\Pi_s}{1+\Pi_s},\quad
\phi_3^s=\frac{A_3^s}{T_0},\qquad
c_s^*=\arg\min_{c\in C_s}J_s(c)
},
$$

其中 $s\in\{Q,S\}$，$T_0=60.0\,\mathrm{s}$。第一项和第三项是时间比；第二项在两个场景中统一使用“社会压力—饱和感知”函数。三项依次表示移动、当前拥挤和未来事件，且全部无量纲。$T_0$ 是与权重共同固定的尺度约定；若改变它，需要重新标定权重。

## 2. 排队场景展开

$$
\boxed{
\phi_1^Q(c)=\frac{d_{\rm door}(c)/v_r}{T_0}
},
$$

第一项只计算固定观察点到电梯门中心的移动时间，不使用到队尾距离。它会与到达项共同权衡：远处电梯即使到达较早，也可能因移动成本较大而输给较近候选。

$$
\boxed{
\phi_2^Q(c)=
\frac{N_Q(c)/C}{1+N_Q(c)/C}
=\frac{N_Q(c)}{N_Q(c)+C}
},
$$

$N_Q$ 是当前可见总排队人数，$C=9$。它对每一个人数变化都有响应：人数越多成本越高，但导数 $C/(N_Q+C)^2$ 随人数增加而减小。因此从 0 人增加到 1 人的影响大于从 15 人增加到 16 人，符合拥挤感知的边际递减，而不是容量批次阶跃。

$$
\boxed{
\phi_3^Q(c)=\frac{\widehat\tau_{\rm arr}(c)}{T_0}
},
$$

第三项只表示下一次方向兼容到达成本，输入是楼层显示、方向、门/运行状态、当前楼层和机器人目标方向；函数没有排队人数参数。关键修正是：轿厢显示在 6 层但门已关闭并开始运行时，$\widehat\tau_{\rm arr}$ 不再错误地取 0，而取下一次兼容服务先验。第二项与第三项的样本相关系数为 -0.336；相关不等于变量重复。

排队权重为

$$
(w_1^Q,w_2^Q,w_3^Q)=(0.200,0.400,0.400).
$$

## 3. 站位场景展开

站位明确假设机器人乘梯期间仍会有人员进入、离开或经过，并支持任意 $R\times C$ 网格：

$$
\phi_1^S(c)=\frac{d_{\rm path}(e,c)T_{\rm cell}}{T_0},
\qquad
\phi_2^S(c)=\frac{d_0^\gamma}{d_{\rm near,m}(c)^\gamma+d_0^\gamma},
\qquad
\phi_3^S(c)=\frac{P_{\rm block}(c)T_{\rm interfere}}{T_0}.
$$

$d_{\rm near,m}$ 是候选格到最近人员的米制距离。该反 Hill 函数使近距离冒犯迅速增大、远距离影响逐渐衰减；无人时置 0。当前网格边长 0.8 m，半饱和距离 $d_0=1.2$ m，指数 $\gamma=2.0$。$P_{\rm block}$ 是未来乘客在剩余空格均匀选点、在等长最短路径均匀选路时经过候选格的概率。$T_{\rm cell}=1.0\,\mathrm{s}$，$T_{\rm interfere}=2.0\,\mathrm{s}$。站位权重为 (0.700, 0.125, 0.175)。

![两场景第二项非线性响应](figures/figure_10_social_saturation.png)

## 4. 仿真机制与固定参数

| 参数 | 数值 |
|---|---:|
| 楼层 | $-1,1,\ldots,12$ |
| 机器人候梯层 | 6 |
| 每门初始候梯人数 | 3–5 |
| 电梯容量 | 9，包含机器人 |
| 相邻门中心距 | 2.50 m |
| 观察点 | (1.25, -3.00) m |
| 相邻楼层运行 | 2.50 s |
| 开门动作 | 1.90 s |
| 最短开门保持 | 2.00 s，人员未完成则延长 |
| 关门动作 | 2.60 s |
| 普通乘客转移 | 1.00 s/人 |
| 机器人登梯 | 3.00 s |
| 后续机器人释放 | 前一机器人完成登梯后至少 5.0 s |
| 轿厢网格边长 | 0.80 m |
| 社交半饱和距离 | 1.20 m |
| 距离响应指数 | 2.0 |

上行车只接纳目标楼层更高的 agent，下行车只接纳目标楼层更低的 agent；普通乘客逐人上下梯，容量不足者等待下一次兼容服务。电梯只响应实际请求，不固定执行全楼往返。自动检查总结果为 **True**；统一分项复算检查为 **True**；容量拒载共 377 次，涉及 55 个场景。

策略控制检查确认：传感增强策略已删除为 **True**；三个双项消融均存在为 **True**；Oracle 每次都选择三个反事实中的最小值为 **True**。

## 5. 对比策略

| 英文策略 | 中文名称 | 所需信息与含义 |
|---|---|---|
| Full-information one-step oracle | 全信息单步最优（不可部署参照） | 复制决策时刻的完整状态，读取未来外部人流，分别仿真三个门并选当前机器人反事实耗时最低者 |
| Ours: unified three-term model | 本文统一三项模型 | 门距、当前总队列、可观测兼容到达 |
| Ablation: without movement term | 消融：删除移动项 | 保留当前拥挤和未来到达，剩余权重重新归一化 |
| Ablation: without current-occupancy term | 消融：删除当前拥挤项 | 保留移动和未来到达，剩余权重重新归一化 |
| Ablation: without future-event term | 消融：删除未来事件项 | 保留移动和当前拥挤，剩余权重重新归一化 |
| Minimum observable elevator-arrival cost | 最小可观测电梯到达成本 | 只比较第三项，不看门距和队列 |
| Nearest elevator door | 最近电梯门 | 只比较第一项 |
| Shortest queue | 最短队列 | 只比较当前总人数 |
| Nearest car floor | 轿厢楼层最近 | 只看楼层差，不看方向和门状态 |
| Minimax of the three terms | 三项最大成本最小 | 选择最坏分项最低的候选 |
| Random choice | 随机选择 | 随机基线 |

删除第 $j$ 项后，双项消融使用

$$
J_{-j}(c)=
\frac{\sum_{k\ne j}w_k\phi_k(c)}
{\sum_{k\ne j}w_k},
$$

所以消融只移除目标信息，不改变剩余两项的相对权重。

## 6. 正式结果

共 102 个固定场景、816 个机器人任务、34 个独立低/中/高负载匹配组。最低均值为 Full-information one-step oracle（65.58 s）；Ours 为 79.08 s，95% 区间 [76.40, 81.83] s；全信息单步 Oracle 为 65.58 s；只看可观测到达为 79.05 s。

| 策略 | 平均总耗时/s | 均值CI下限/s | 均值CI上限/s | P95总耗时/s | 平均排队等待/s | 平均社交暴露/s | 容量拒载任务比例 | 相对全信息参照耗时差/s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Full-information one-step oracle | 65.579 | 63.265 | 67.953 | 122.650 | 39.291 | 2.721 | 0.015 | 0.000 |
| Ablation: without movement term | 78.976 | 76.524 | 81.759 | 179.650 | 52.785 | 3.194 | 0.048 | 13.397 |
| Minimum observable elevator-arrival cost | 79.047 | 76.257 | 81.941 | 181.025 | 52.833 | 3.364 | 0.049 | 13.468 |
| Ours: unified three-term model | 79.079 | 76.403 | 81.835 | 177.900 | 52.951 | 3.208 | 0.047 | 13.500 |
| Minimax of the three terms | 79.512 | 76.786 | 82.169 | 176.525 | 53.373 | 3.396 | 0.047 | 13.933 |
| Ablation: without current-occupancy term | 79.758 | 77.090 | 82.574 | 176.400 | 53.644 | 3.375 | 0.050 | 14.179 |
| Random choice | 90.430 | 87.392 | 93.454 | 177.525 | 64.551 | 3.703 | 0.036 | 24.851 |
| Shortest queue | 97.065 | 93.587 | 100.453 | 176.525 | 70.670 | 2.826 | 0.040 | 31.487 |
| Ablation: without future-event term | 98.192 | 94.424 | 101.474 | 177.025 | 72.851 | 3.181 | 0.037 | 32.613 |
| Nearest car floor | 98.562 | 95.456 | 101.777 | 177.025 | 72.521 | 3.187 | 0.034 | 32.983 |
| Nearest elevator door | 102.172 | 99.273 | 105.011 | 195.150 | 76.831 | 4.113 | 0.048 | 36.593 |

下表为“对比策略减 Ours”；耗时差为正表示 Ours 更快：

| 策略 | 相对Ours总耗时差/s | 差值CI下限 | 差值CI上限 | mean_delta_wait_time | 相对Ours社交暴露差/s |
| --- | --- | --- | --- | --- | --- |
| Full-information one-step oracle | -13.500 | -15.922 | -11.222 | -13.660 | -0.488 |
| Ablation: without movement term | -0.102 | -0.980 | 0.795 | -0.166 | -0.015 |
| Minimum observable elevator-arrival cost | -0.031 | -1.947 | 1.804 | -0.118 | 0.155 |
| Minimax of the three terms | 0.433 | -0.863 | 1.680 | 0.422 | 0.188 |
| Ablation: without current-occupancy term | 0.679 | -0.592 | 2.147 | 0.693 | 0.166 |
| Random choice | 11.352 | 8.138 | 14.640 | 11.600 | 0.495 |
| Shortest queue | 17.987 | 13.914 | 21.975 | 17.719 | -0.383 |
| Ablation: without future-event term | 19.113 | 15.449 | 22.705 | 19.900 | -0.027 |
| Nearest car floor | 19.483 | 15.801 | 22.692 | 19.570 | -0.021 |
| Nearest elevator door | 23.094 | 19.892 | 26.329 | 23.880 | 0.905 |

Oracle 不是部署策略：它知道未来外部乘客并为当前机器人反事实运行三次完整过程；为得到可计算且不受后续机器人策略污染的单步反事实，评估分支暂缓后续机器人到当前机器人离梯，因此它不是八个机器人联合优化的全局最优。三个双项消融都从学习权重 (0.200,0.400,0.400) 出发，删除目标项后重新归一化，不改变剩余两项之间的相对权重。

删除移动、当前拥挤、未来事件后的平均耗时依次为 78.98、79.76、98.19 s。是否能证明每项必要，必须查看它们相对 Ours 的配对置信区间，而不能只看均值。与只看可观测到达相比，统一模型还显式控制门距和非线性当前拥挤。

- 删除移动项的耗时差为 -0.102 s，95% 区间 [-0.980,0.795]；当前随机场景不能证明第一项显著改善平均耗时。
- 删除当前拥挤项的耗时差为 0.679 s，95% 区间 [-0.592,2.147]；正式 102 场结果未达显著，但独立 201 场权重测试显示删除它会显著增加社交暴露。
- 删除未来事件项的耗时差为 19.113 s，95% 区间 [15.449,22.705]；区间完全大于 0，第三项对排队耗时具有明确必要性。

### 6.1 移动项专项受控实验

另构造 1752 个确定性冲突与负对照案例；其中严格远门早到—近门稍晚冲突 1728 个，物理上近门反而更快的移动反转机会 648 个。完整公式相对删除移动项的全案例平均节省为 2.619 s，95% 区间 [2.241,3.016]；反转机会纠正率为 0.605，第三门实际成为三门 Oracle 最优的比例为 0.041。该区间是受控设计网格的案例 bootstrap，不代表现实发生概率。当前 1.0 m/s、每门 3–5 人的 48 个标称案例中反转机会为 0，平均节省为 -0.250 s。完整边界、失败区间和图表见 [移动项受控实验](controlled_movement_conflicts/REPORT.md)。

### 6.2 随机主实验负载分层

| 负载 | 策略 | 平均总耗时/s | P95总耗时/s | 容量拒载任务比例 | 平均本站登梯完成时间/s |
| --- | --- | --- | --- | --- | --- |
| 低 | Full-information one-step oracle | 60.178 | 111.250 | 0.000 | 5.546 |
| 低 | Ours: unified three-term model | 75.688 | 160.850 | 0.011 | 5.394 |
| 低 | Minimum observable elevator-arrival cost | 75.809 | 158.200 | 0.011 | 5.440 |
| 低 | Ablation: without current-occupancy term | 76.052 | 155.125 | 0.011 | 5.484 |
| 低 | Ablation: without movement term | 76.146 | 162.300 | 0.011 | 5.395 |
| 低 | Ablation: without future-event term | 95.518 | 161.850 | 0.004 | 5.275 |
| 中 | Full-information one-step oracle | 66.949 | 121.925 | 0.015 | 5.542 |
| 中 | Minimum observable elevator-arrival cost | 77.436 | 173.750 | 0.040 | 5.322 |
| 中 | Ablation: without movement term | 78.245 | 176.400 | 0.037 | 5.354 |
| 中 | Ablation: without current-occupancy term | 78.770 | 174.575 | 0.044 | 5.339 |
| 中 | Ours: unified three-term model | 78.840 | 176.400 | 0.037 | 5.354 |
| 中 | Ablation: without future-event term | 97.510 | 176.850 | 0.029 | 5.212 |
| 高 | Full-information one-step oracle | 69.610 | 141.975 | 0.029 | 5.585 |
| 高 | Ablation: without movement term | 82.538 | 198.025 | 0.096 | 5.292 |
| 高 | Ours: unified three-term model | 82.708 | 194.975 | 0.092 | 5.300 |
| 高 | Minimum observable elevator-arrival cost | 83.897 | 198.700 | 0.096 | 5.289 |
| 高 | Ablation: without current-occupancy term | 84.451 | 195.800 | 0.096 | 5.362 |
| 高 | Ablation: without future-event term | 101.548 | 196.125 | 0.077 | 5.238 |

![平均耗时](figures/figure_1_total_time_comparison.png)

![耗时分解](figures/figure_2_time_decomposition.png)

![尾部耗时与遗憾](figures/figure_3_tail_and_regret.png)

![配对差值](figures/figure_4_paired_differences.png)

![负载分层](figures/figure_9_load_stratification.png)

## 7. 站位与动画

3×3 编号自上而下为 987 / 654 / 321。站位模块输出位置、三项成本、未来人流阻挡概率和预期干扰；目前不把未经实测的避让秒数加到排队主指标。

站位侧同样完成三个双项消融：删除当前拥挤项会使留出问卷 NDCG@3 从 0.903 显著降至 0.655；删除移动项和未来事件项后的 NDCG@3 分别为 0.806 和 0.895，但在当前 7 个独立测试几何组上未达到显著。完整配对区间见 [两场景权重与消融报告](../two_scene_weight_training_results_v6/REPORT.md)。

![站位诊断](figures/figure_6_station_diagnostics.png)

[播放 MP4](replays/scenario_0057_ours_three_term.mp4)，或打开 [浏览器查看页](replays/scenario_0057_ours_three_term.html)。

随机种子为 20260908。逐任务结果、候选特征、负载分层、配对比较和控制检查均保存在本目录。
