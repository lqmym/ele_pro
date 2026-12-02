# 统一二项模型：权重、消融与完整仿真报告

## 1. 最终 Ours

本报告重新读取问卷原始 CSV、重新生成排队开发/测试场景并重新运行物理仿真，不读取旧实验结果。Ours 使用统一二项式：

$$
J_s(c)=w_{A}^s\phi_{A}^s(c)+w_{S}^s\phi_{S}^s(c),
\qquad w_{A}^s+w_{S}^s=1.
$$

第一项为候选接入时间，第二项为当前人际交互成本：

$$
\phi_A^Q(c)=\frac{\widehat\tau_{\mathrm{arr}}(c)}{T_0},
\qquad
\phi_S^Q(c)=\frac{N_Q(c)}{N_Q(c)+N_{50}},
\qquad N_{50}=\frac C2,
$$

$$
\phi_A^P(c)=\frac{d_{\mathrm{path}}(e,c)T_{\mathrm{cell}}}{T_0},
\qquad
\phi_S^P(c)=\frac{d_0^\gamma}{d_{\mathrm{near}}^\gamma(c)+d_0^\gamma}.
$$

排队第一项就是旧模型第三项，未加入门距；站位使用旧模型第一、第二项。未来人流仍在仿真中发生和记录，但不进入 Ours 站位得分。

排队第二项在半容量 $N_{50}=4.5$ 人时取 0.5；相较旧式 $N/(N+C)$，它在常见短队列区间响应更明显。站位指数只在开发问卷上从 [2.0, 3.0, 4.0] 中选择，最终为 $\gamma=2$。

固定尺度为 $T_0=60.0$ s，容量 $C=9$，机器人速度为 0.90 m/s。开发集选得排队权重为 $(0.500,0.500)$，站位权重为 $(0.850,0.150)$。

## 2. 训练与测试协议

- 排队开发集：120 个代表性随机场景加 60 个边界压力场景，共 180 场、60 个独立匹配组，只用于权重搜索。
- 开发集初始队列覆盖 0–18 人，包含空队、容量边界、超容量队列以及 idle/moving/door 状态；该设计是因素级覆盖，不声称穷举连续时间下的全部状态。
- 排队独立消融集为 201 场；正式主实验另用 102 个固定场景，二者都不参与调参。
- 站位：以完整几何组划分开发集与测试集，防止同一布局候选位置跨集合泄漏。
- 排队权重目标：最小化开发集机器人释放至目标层平均耗时；社交暴露只作次级平局判据。
- 站位权重目标：最大化开发集问卷 NDCG@3，再最小化选择遗憾。
- 不再设置“每项权重必须非零”的人为约束，允许数据把某项权重学到 0。
- 消融是两个单项模型：只保留可达时间，或只保留人际交互成本。

### 2.1 固定参数的来源分类

| 参数 | 数值 | 来源性质 |
| --- | ---: | --- |
| 电梯容量 $C$ | 9 人 | 3×3 轿厢站位建模约束，包含机器人；部署时应换成实际可用容量 |
| 队列半响应人数 $N_{50}$ | 4.5 人 | 结构性设计锚点 $C/2$，不是问卷或行业标准 |
| 站位半响应距离 $d_{50}$ | 1.2 m | 个体空间启发式先验，尚未由候梯问卷验证 |
| 距离指数 $\gamma$ | 2 | 只在开发问卷候选 [2.0, 3.0, 4.0] 中选择 |
| 时间参考 $T_0$ | 60.0 s | 无量纲化约定，不是电梯物理常数；改变后必须重训权重 |
| 机器人最大速度 | 0.90 m/s | 用户给定的部署运行约束 |
| 轿厢格边长 | 0.8 m | 当前仿真几何假设，部署时由地图读取 |
| 个人空间侵入阈值 | 1.0 m | 只用于次要评价指标，不进入二项决策公式 |

开关门、层间运行和逐人上下梯时间均为仿真工程设定，不是由本次数据训练得到。地图门位置、路径距离、当前队列人数、最近人员距离、电梯显示楼层和方向在部署时实时计算，不列作学习参数。

### 2.2 排队第一项如何估计

排队第一项不是机器人到门的移动时间，而是电梯下一次以机器人目标方向到达候梯层的粗略时间：

$$
\phi_A^Q(c)=\frac{\widehat\tau_{\mathrm{arr}}(c)}{T_0}.
$$

若电梯正在同方向接近，则用显示楼层差乘层间运行时间；若方向不一致或已经驶离，则使用局部折返先验：

$$
\widehat\tau_{\mathrm{arr}}(c)
\approx
(\Delta f+2L_{\mathrm{local}})t_f+T_{\mathrm{stop}}.
$$

当前 $t_f=2.5$ s/层，$L_{\mathrm{local}}=4$ 层由 $(13-1)/3$ 取整得到，$T_{\mathrm{stop}}=6.5$ s 由开门、最短保持、关门三段相加得到。若显示仍在候梯层但轿厢已经开始离开，使用 40.0 s 的重复服务先验。以上都是无调度接口时的工程先验，不是真实 ETA，也不包含队列、容量、门距、乘梯和未知中途停靠。

## 3. 独立测试结果

### 3.1 排队权重测试

| method_label | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | capacity_denial_rate | completion_rate |
| --- | --- | --- | --- | --- | --- |
| Legacy additive three-term model | 80.531 | 177.225 | 3.405 | 0.057 | 1.000 |
| Minimax of the two unified terms | 81.028 | 178.225 | 3.669 | 0.058 | 1.000 |
| Ours: unified two-term model | 81.266 | 178.225 | 3.324 | 0.056 | 1.000 |
| Ablation: term 1 only (access time) | 80.396 | 178.225 | 3.709 | 0.062 | 1.000 |
| Ablation: term 2 only (human interaction) | 97.780 | 182.875 | 3.455 | 0.044 | 1.000 |

配对差值定义为“对比方法减 Ours”，耗时差为正表示 Ours 更快：

| method_label | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Legacy additive three-term model | -0.735 | -1.833 | 0.235 | 0.082 | -0.015 | 0.175 |
| Minimax of the two unified terms | -0.238 | -1.617 | 1.099 | 0.345 | 0.182 | 0.515 |
| Ablation: term 1 only (access time) | -0.870 | -2.090 | 0.440 | 0.385 | 0.242 | 0.529 |
| Ablation: term 2 only (human interaction) | 16.514 | 14.266 | 19.006 | 0.131 | -0.169 | 0.431 |

### 3.2 站位问卷测试

| method_label | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy | selected_future_flow_risk |
| --- | --- | --- | --- | --- | --- |
| Unified two-term model, equal weights | 0.921 | 0.038 | 0.571 | 0.812 | 0.486 |
| Ablation: term 1 only (path time) | 0.744 | 0.174 | 0.357 | 0.564 | 0.667 |
| Legacy additive three-term model | 0.928 | 0.028 | 0.643 | 0.823 | 0.314 |
| Ours: learned unified two-term model | 0.919 | 0.041 | 0.500 | 0.811 | 0.429 |
| Ablation: term 2 only (current proximity) | 0.806 | 0.114 | 0.476 | 0.667 | 0.367 |

配对差值定义为“对比方法减 Ours”；NDCG 差为负表示 Ours 更好：

| method_label | delta_ndcg_at_3 | delta_ndcg_at_3_ci_low | delta_ndcg_at_3_ci_high | delta_choice_regret | delta_choice_regret_ci_low | delta_choice_regret_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Unified two-term model, equal weights | 0.002 | 0.000 | 0.005 | -0.003 | -0.008 | 0.000 |
| Ablation: term 1 only (path time) | -0.175 | -0.389 | -0.001 | 0.133 | -0.035 | 0.335 |
| Legacy additive three-term model | 0.009 | 0.000 | 0.026 | -0.013 | -0.038 | 0.000 |
| Ablation: term 2 only (current proximity) | -0.113 | -0.245 | -0.011 | 0.073 | -0.003 | 0.204 |

### 3.3 二项消融明细

排队侧“仅第二项”不是缺失，而是只按当前队列人际交互成本选梯；由于该成本对人数严格单调，它与“最短队列”会产生相同选择：

| ablation_definition | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | capacity_denial_rate |
| --- | --- | --- | --- | --- |
| 完整二项：第一项＋第二项 | 82.184 | 183.525 | 3.137 | 0.054 |
| 仅第一项：方向兼容到达时间 | 82.537 | 183.525 | 3.577 | 0.060 |
| 仅第二项：当前队列人际交互成本 | 99.736 | 186.400 | 3.396 | 0.053 |

站位侧“仅第二项”只按照当前最近人距离选择，不使用入口到站位的路径时间：

| ablation_definition | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy |
| --- | --- | --- | --- | --- |
| 仅第一项：站位路径时间 | 0.744 | 0.174 | 0.357 | 0.564 |
| 完整二项：第一项＋第二项 | 0.919 | 0.041 | 0.500 | 0.811 |
| 仅第二项：当前最近人距离 | 0.806 | 0.114 | 0.476 | 0.667 |

## 4. 正式排队仿真

| strategy_label | mean_total_trip_time | mean_total_time_ci_low | mean_total_time_ci_high | p95_total_trip_time | mean_social_exposure | capacity_denial_rate |
| --- | --- | --- | --- | --- | --- | --- |
| Full-information one-step oracle | 68.345 | 66.156 | 70.646 | 142.025 | 3.026 | 0.018 |
| Ours: unified two-term model | 82.184 | 79.773 | 84.735 | 183.525 | 3.137 | 0.054 |
| Ablation: term 1 only (access time) | 82.537 | 80.465 | 84.743 | 183.525 | 3.577 | 0.060 |
| Minimax of the two unified terms | 82.853 | 80.861 | 85.010 | 185.650 | 3.843 | 0.056 |
| Legacy additive three-term model | 83.120 | 80.691 | 85.642 | 187.650 | 3.295 | 0.056 |
| Random choice | 91.329 | 88.551 | 94.098 | 188.525 | 4.153 | 0.053 |
| Ablation: term 2 only (human interaction) | 99.736 | 96.679 | 102.640 | 186.400 | 3.396 | 0.053 |
| Shortest queue | 99.736 | 96.672 | 102.709 | 186.400 | 3.396 | 0.053 |
| Nearest car floor | 102.045 | 99.415 | 104.629 | 182.400 | 3.929 | 0.040 |
| Nearest elevator door | 103.644 | 100.478 | 106.534 | 193.275 | 3.647 | 0.059 |

| method_label | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Full-information one-step oracle | -13.839 | -15.481 | -12.054 | -0.111 | -0.454 | 0.235 |
| Legacy additive three-term model | 0.935 | -0.602 | 2.655 | 0.158 | -0.018 | 0.369 |
| Minimax of the two unified terms | 0.669 | -1.052 | 2.282 | 0.706 | 0.378 | 1.007 |
| Nearest car floor | 19.861 | 17.199 | 22.348 | 0.793 | 0.240 | 1.348 |
| Nearest elevator door | 21.460 | 18.651 | 24.068 | 0.511 | 0.096 | 0.937 |
| Random choice | 9.144 | 5.953 | 12.605 | 1.016 | 0.568 | 1.458 |
| Shortest queue | 17.552 | 14.591 | 20.395 | 0.260 | -0.086 | 0.609 |
| Ablation: term 1 only (access time) | 0.352 | -1.269 | 2.026 | 0.440 | 0.142 | 0.702 |
| Ablation: term 2 only (human interaction) | 17.552 | 14.647 | 20.164 | 0.260 | -0.089 | 0.612 |

全信息单步 Oracle 使用未来外部乘客和三门反事实，只是不可部署下界。Ours、两个单项消融和启发式策略都不读取调度接口。

## 5. 远门早到—近门稍晚专项实验

专项实验共 1752 个案例，机器人速度均不超过 0.90 m/s。物理上近门更快的案例有 672 个；由于新模型明确删除门距，它相对旧三项模型平均增加 2.918 s，95% 案例 bootstrap 区间为 [2.540,3.325] s。

该专项场景是删除门距后的失败边界检查，不用于训练权重。新模型会在竞争队列相等时选择可观测到达更早的电梯，因此不能再声称能够主动避免所有“远门即将关闭”事件；是否值得接受该风险，应结合正式随机分布的平均耗时、P95 和遗憾判断。

## 6. Ours 是否更好

### 6.1 排队场景

相对只保留第二项的人际交互单项，Ours 平均节省 17.552 s，95% 区间 [14.647,20.164]，区间完全大于 0。这证明重编号后的第一项——方向兼容到达时间——是排队效率的必要信息。

相对只保留第一项的可达时间单项，Ours 平均节省 0.352 s，但区间 [-1.269,2.026] 跨 0，不能声称第二项显著缩短总耗时。不过对比单项的社交暴露比 Ours 高 0.440 s，区间 [0.142,0.702] 完全大于 0，因此第二项的明确贡献是减少拥挤暴露。

Ours 显著快于随机选择、最短队列、最近轿厢楼层和最近电梯门。相对旧三项模型点估计快 0.935 s，但区间 [-0.602,2.655] 跨 0，不能声称显著优于旧三项。

### 6.2 站位场景

只保留站位路径后，NDCG@3 相对 Ours 下降 0.175，区间 [-0.389,-0.001] 完全小于 0；只保留最近人距离后下降 0.113，区间 [-0.245,-0.011] 也完全小于 0。因此两个站位分项相对各自单项都有显著增益。

但是，等权二项的 NDCG 比学习权重高 0.002，旧三项比它高 0.009。差值很小，但当前留出结果不支持“学习后的二项模型优于等权或旧三项”。站位测试只有 7 个独立几何组，权重稳定性仍需要更多问卷场景验证。

### 6.3 可以成立的优势与不能成立的声明

新 Ours 的实证优势是：用两个无量纲、可解释、现实可观测的分项，在排队侧显著优于最短队列、最近门、最近轿厢楼层和随机选择，在站位侧显著优于任一单项；它还删除了旧模型中没有总体平均耗时证据的门距项，以及没有站位问卷显著证据的未来人流项。相对“只看到达项”的耗时差不显著，其第二项证据主要是降低个人空间侵入暴露。

不能成立的声明是“Ours 在每个指标上优于所有模型”。它没有显著优于只看到达和旧三项；在专项错梯分布中还会因删除门距而变慢。其创新应定位为**跨场景的简约统一表示和经消融支持的互补信息组合**，而不是绝对最快或全局最优。

## 7. 优势判定原则

- 只有配对区间完全大于 0，才能声称 Ours 在相应耗时指标上显著优于对比方法。
- 若单项消融与 Ours 的区间跨 0，则不能声称两个分项对该指标都不可缺少。
- 站位创新证据来自问卷 NDCG，而不是排队耗时。
- 统一性的含义是两个场景共享“可达时间—当前人际交互”两个无量纲维度，不是两种物理过程完全相同。

![两场景权重](figures/figure_1_two_scene_weights.png)

![权重搜索](figures/figure_2_weight_search.png)

![正式排队比较](figures/figure_3_formal_queue_comparison.png)

![配对差值](figures/figure_4_paired_differences.png)

![两场景消融](figures/figure_5_two_scene_ablation.png)

![删除门距专项实验](figures/figure_6_controlled_distance_removal.png)

![第二项响应与开发集覆盖](figures/figure_7_second_term_and_coverage.png)

## 8. 可视化回放

- [Ours 二项模型 MP4](replays/scenario_0018_ours_two_term.mp4)
- [旧三项模型 MP4](replays/scenario_0018_legacy_three_term.mp4)

两段动画使用同一个固定场景和相同乘客事件，只改变机器人决策策略。

## 9. 物理时序

普通乘客按 1.0 s/人逐个上下梯，机器人登梯 3.0 s；先下后上、方向兼容、FIFO、容量 9。开门 1.9 s，最短保持 2.0 s，最后一名被接纳者完成前不关门，关门动作 2.6 s。电梯每相邻层运行 2.5 s，只响应实际请求，不固定全楼往返。
