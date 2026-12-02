# 统一二项模型：参数搜索、消融与完整仿真报告

## 1. 最终 Ours

本报告重新读取问卷原始 CSV、重新生成排队开发/测试场景并重新运行物理仿真，不读取旧实验结果。Ours 使用统一二项式：

$$
J_s(c)=T_A^s(c)+\lambda_s\phi_S^s(c),
\qquad \lambda_s\ge 0,\quad [J_s]=\mathrm{s}.
$$

第一项为候选接入时间，第二项为当前人际交互成本：

$$
T_A^Q(c)=\widehat\tau_{\mathrm{arr}}(c),
\qquad
\phi_S^Q(c)=\frac{N_Q(c)}{N_Q(c)+C},
$$

$$
T_A^P(c)=d_{\mathrm{path}}(e,c)T_{\mathrm{cell}},
\qquad
\phi_S^P(c)=\frac{d_0}{d_{\mathrm{near}}(c)+d_0}.
$$

排队第一项就是旧模型第三项，未加入门距；站位使用旧模型第一、第二项。未来人流仍在仿真中发生和记录，但不进入 Ours 站位得分。

两个场景的第二项都采用 $\Pi/(1+\Pi)$：排队令 $\Pi=N_Q/C$，站位令 $\Pi=d_0/d_{\mathrm{near}}$。两者都在相对刺激量 $\Pi=1$ 时取 0.5，并具有递减的边际变化；站位距离指数固定为 $\gamma=1$，不再训练曲线形状。

模型不使用 $T_0$，也不使用和为 1 的抽象权重。$\lambda_s$ 的单位为秒，表示从零人际压力到饱和极限最多愿意交换多少秒接入时间。开发集选得 $\lambda_Q=0.000$ s、$\lambda_P=18.500$ s。容量 $C=9$，机器人速度为 0.90 m/s。

## 2. 训练与测试协议

- 排队开发集：120 个代表性随机场景加 60 个边界压力场景，共 180 场、60 个独立匹配组，只用于权重搜索。
- 开发集初始队列覆盖 0–18 人，包含空队、容量边界、超容量队列以及 idle/moving/door 状态；该设计是因素级覆盖，不声称穷举连续时间下的全部状态。
- 排队独立消融集为 201 场；正式主实验另用 102 个固定场景，二者都不参与调参。
- 站位：以完整几何组划分开发集与测试集，防止同一布局候选位置跨集合泄漏。
- 排队参数目标：在预先限定的 $[0,5]$ s 内最小化开发集机器人释放至目标层平均耗时；社交暴露只作次级平局判据。该上限保证第二项最多覆盖 5 s 的到达时间差。
- 站位参数目标：在 $[0,25]$ s 内最大化开发集问卷 NDCG@3，再最小化选择遗憾。
- 不设置“参数必须非零”的约束，允许开发数据把 $\lambda_s$ 选为 0。
- 消融是两个单项模型：只保留可达时间，或只保留人际交互成本。

### 2.1 固定参数的来源分类

| 参数 | 数值 | 来源性质 |
| --- | ---: | --- |
| 电梯容量 $C$ | 9 人 | 3×3 轿厢站位建模约束，包含机器人；部署时应换成实际可用容量 |
| 队列半响应人数 | $C=9.0$ 人 | 来自 $\Pi_Q=N_Q/C$；队列达到容量时成本为 0.5 |
| 站位半响应距离 $d_{50}$ | 1.2 m | 个体空间启发式先验，尚未由候梯问卷验证 |
| 距离指数 $\gamma$ | 1（固定） | 使两场景第二项严格共享 $\Pi/(1+\Pi)$，不是训练参数 |
| $\lambda_Q$ | 0.000 s | 排队开发仿真在 $[0,5]$ s 搜索得到 |
| $\lambda_P$ | 18.500 s | 站位开发问卷在 $[0,25]$ s 搜索得到 |
| 机器人最大速度 | 0.90 m/s | 用户给定的部署运行约束 |
| 轿厢格边长 | 0.8 m | 当前仿真几何假设，部署时由地图读取 |
| 个人空间侵入阈值 | 1.0 m | 只用于次要评价指标，不进入二项决策公式 |

开关门、层间运行和逐人上下梯时间均为仿真工程设定，不是由本次数据训练得到。地图门位置、路径距离、当前队列人数、最近人员距离、电梯显示楼层和方向在部署时实时计算，不列作学习参数。

### 2.2 排队第一项如何估计

排队第一项不是机器人到门的移动时间，而是电梯下一次以机器人目标方向到达候梯层的粗略时间：

$$
T_A^Q(c)=\widehat\tau_{\mathrm{arr}}(c).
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
| Minimax of the two unified terms | 80.396 | 178.225 | 3.709 | 0.062 | 1.000 |
| Ours: unified two-term model | 80.396 | 178.225 | 3.709 | 0.062 | 1.000 |
| Ablation: term 1 only (access time) | 80.396 | 178.225 | 3.709 | 0.062 | 1.000 |
| Ablation: term 2 only (human interaction) | 97.780 | 182.875 | 3.455 | 0.044 | 1.000 |

配对差值定义为“对比方法减 Ours”，耗时差为正表示 Ours 更快：

| method_label | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Legacy additive three-term model | 0.134 | -1.157 | 1.405 | -0.303 | -0.452 | -0.163 |
| Minimax of the two unified terms | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Ablation: term 1 only (access time) | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Ablation: term 2 only (human interaction) | 17.383 | 14.989 | 19.867 | -0.254 | -0.555 | 0.045 |

### 3.2 站位问卷测试

| method_label | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy | selected_future_flow_risk |
| --- | --- | --- | --- | --- | --- |
| Reference: equal raw-scale coefficient (lambda=1 s) | 0.744 | 0.174 | 0.357 | 0.573 | 0.667 |
| Ablation: term 1 only (path time) | 0.744 | 0.174 | 0.357 | 0.564 | 0.667 |
| Legacy additive three-term model | 0.928 | 0.028 | 0.643 | 0.823 | 0.314 |
| Ours: learned unified two-term model | 0.919 | 0.041 | 0.500 | 0.811 | 0.429 |
| Ablation: term 2 only (current proximity) | 0.806 | 0.114 | 0.476 | 0.667 | 0.367 |

配对差值定义为“对比方法减 Ours”；NDCG 差为负表示 Ours 更好：

| method_label | delta_ndcg_at_3 | delta_ndcg_at_3_ci_low | delta_ndcg_at_3_ci_high | delta_choice_regret | delta_choice_regret_ci_low | delta_choice_regret_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Reference: equal raw-scale coefficient (lambda=1 s) | -0.175 | -0.389 | -0.010 | 0.133 | -0.035 | 0.353 |
| Ablation: term 1 only (path time) | -0.175 | -0.389 | -0.001 | 0.133 | -0.035 | 0.335 |
| Legacy additive three-term model | 0.009 | 0.000 | 0.026 | -0.013 | -0.038 | 0.000 |
| Ablation: term 2 only (current proximity) | -0.113 | -0.245 | -0.011 | 0.073 | -0.003 | 0.204 |

### 3.3 二项消融明细

排队侧“仅第二项”不是缺失，而是只按当前队列人际交互成本选梯；由于该成本对人数严格单调，它与“最短队列”会产生相同选择：

| ablation_definition | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | capacity_denial_rate |
| --- | --- | --- | --- | --- |
| 完整二项：第一项＋第二项 | 82.537 | 183.525 | 3.577 | 0.060 |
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
| Ours: unified two-term model | 82.537 | 80.528 | 84.799 | 183.525 | 3.577 | 0.060 |
| Ablation: term 1 only (access time) | 82.537 | 80.465 | 84.743 | 183.525 | 3.577 | 0.060 |
| Minimax of the two unified terms | 82.537 | 80.505 | 84.623 | 183.525 | 3.577 | 0.060 |
| Legacy additive three-term model | 83.120 | 80.691 | 85.642 | 187.650 | 3.295 | 0.056 |
| Random choice | 91.329 | 88.551 | 94.098 | 188.525 | 4.153 | 0.053 |
| Ablation: term 2 only (human interaction) | 99.736 | 96.679 | 102.640 | 186.400 | 3.396 | 0.053 |
| Shortest queue | 99.736 | 96.672 | 102.709 | 186.400 | 3.396 | 0.053 |
| Nearest car floor | 102.045 | 99.415 | 104.629 | 182.400 | 3.929 | 0.040 |
| Nearest elevator door | 103.644 | 100.478 | 106.534 | 193.275 | 3.647 | 0.059 |

| method_label | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Full-information one-step oracle | -14.191 | -16.021 | -12.371 | -0.551 | -0.894 | -0.240 |
| Legacy additive three-term model | 0.583 | -1.547 | 2.772 | -0.282 | -0.530 | -0.007 |
| Minimax of the two unified terms | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Nearest car floor | 19.509 | 16.699 | 22.228 | 0.353 | -0.180 | 0.895 |
| Nearest elevator door | 21.108 | 17.379 | 24.206 | 0.070 | -0.448 | 0.615 |
| Random choice | 8.792 | 5.665 | 12.000 | 0.576 | 0.244 | 0.936 |
| Shortest queue | 17.200 | 13.792 | 20.406 | -0.181 | -0.593 | 0.234 |
| Ablation: term 1 only (access time) | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| Ablation: term 2 only (human interaction) | 17.200 | 13.809 | 20.278 | -0.181 | -0.577 | 0.215 |

全信息单步 Oracle 使用未来外部乘客和三门反事实，只是不可部署下界。Ours、两个单项消融和启发式策略都不读取调度接口。

## 5. 远门早到—近门稍晚专项实验

专项实验共 1752 个案例，机器人速度均不超过 0.90 m/s。物理上近门更快的案例有 672 个；由于新模型明确删除门距，它相对旧三项模型平均增加 2.918 s，95% 案例 bootstrap 区间为 [2.540,3.325] s。

该专项场景是删除门距后的失败边界检查，不用于训练权重。新模型会在竞争队列相等时选择可观测到达更早的电梯，因此不能再声称能够主动避免所有“远门即将关闭”事件；是否值得接受该风险，应结合正式随机分布的平均耗时、P95 和遗憾判断。

## 6. Ours 是否更好

### 6.1 排队场景

相对只保留第二项的人际交互单项，Ours 平均节省 17.200 s，95% 区间 [13.809,20.278]，区间完全大于 0。这证明重编号后的第一项——方向兼容到达时间——是排队效率的必要信息。

相对只保留第一项的可达时间单项，Ours 平均节省 0.000 s，但区间 [0.000,0.000] 跨 0，不能声称第二项显著缩短总耗时。不过对比单项的社交暴露比 Ours 高 0.000 s，区间 [0.000,0.000] 完全大于 0，因此第二项的明确贡献是减少拥挤暴露。

Ours 显著快于随机选择、最短队列、最近轿厢楼层和最近电梯门。相对旧三项模型点估计快 0.583 s，但区间 [-1.547,2.772] 跨 0，不能声称显著优于旧三项。

### 6.2 站位场景

只保留站位路径后，NDCG@3 相对 Ours 下降 0.175，区间 [-0.389,-0.001] 完全小于 0；只保留最近人距离后下降 0.113，区间 [-0.245,-0.011] 也完全小于 0。因此两个站位分项相对各自单项都有显著增益。

但是，等权二项的 NDCG 比学习权重高 -0.175，旧三项比它高 0.009。差值很小，但当前留出结果不支持“学习后的二项模型优于等权或旧三项”。站位测试只有 7 个独立几何组，权重稳定性仍需要更多问卷场景验证。

### 6.3 可以成立的优势与不能成立的声明

新 Ours 的结构性优势是：用一个秒制可达项和一个无量纲、饱和的人际压力项，在两个场景中保持完全相同的组合规则；它还删除了旧模型中没有总体平均耗时证据的门距项，以及没有站位问卷显著证据的未来人流项。各项实证优势必须以本次重跑后的配对区间为准，不能仅凭点估计宣称全面最优。

不能成立的声明是“Ours 在每个指标上优于所有模型”。它没有显著优于只看到达和旧三项；在专项错梯分布中还会因删除门距而变慢。其创新应定位为**跨场景的简约统一表示和经消融支持的互补信息组合**，而不是绝对最快或全局最优。

## 7. 优势判定原则

- 只有配对区间完全大于 0，才能声称 Ours 在相应耗时指标上显著优于对比方法。
- 若单项消融与 Ours 的区间跨 0，则不能声称两个分项对该指标都不可缺少。
- 站位创新证据来自问卷 NDCG，而不是排队耗时。
- 统一性的含义是两个场景共享“接入时间＋人际压力的等效时间”结构，不是两种物理过程完全相同。

![两场景参数](figures/figure_1_two_scene_lambdas.png)

![参数搜索](figures/figure_2_lambda_search.png)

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
