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

模型不使用 $T_0$，也不使用和为 1 的抽象权重。$\lambda_s$ 的单位为秒，表示从零人际压力到饱和极限最多愿意交换多少秒接入时间。开发集选得 $\lambda_Q=4.500$ s、$\lambda_P=18.500$ s。容量 $C=9$，机器人速度为 0.90 m/s。

$\lambda_P$ 不能直接理解为机器人会多走 18.5 s：在当前0.8 m网格中，从紧邻一格到相距两格只对应 3.17 s 等效差；问卷每个场景所有候选位置之间的等效差中位数为 1.58 s，最大值为 4.69 s。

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
| $\lambda_Q$ | 4.500 s | 排队开发仿真在 $[0,5]$ s 搜索得到 |
| $\lambda_P$ | 18.500 s | 站位开发问卷在 $[0,25]$ s 搜索得到 |
| 机器人最大速度 | 0.90 m/s | 用户给定的部署运行约束 |
| 层高 $h$ | 3.3 m | 建筑几何基线；部署时换成实际层高 |
| 电梯额定速度 $v$ | 1.75 m/s | 中低层乘客电梯工程设定 |
| 电梯加速度 $a$ | 1.0 m/s² | 舒适运行工程设定 |
| 普通乘客登梯/下梯 | 1.5/1.0 s/人 | ISO 典型转移时间基础上的保守登梯设定 |
| 登梯启动反应 | 1.0 s/批 | 静止队列开始移动的工程设定 |
| 轿厢格边长 | 0.8 m | 当前仿真几何假设，部署时由地图读取 |
| 个人空间侵入阈值 | 1.0 m | 只用于次要评价指标，不进入二项决策公式 |

开关门、层间运行和逐人上下梯时间均为仿真工程设定，不是由本次数据训练得到。地图门位置、路径距离、当前队列人数、最近人员距离、电梯显示楼层和方向在部署时实时计算，不列作学习参数。

[ISO 8100-32:2020 表6](https://www.vfa-interlift.de/_files/ugd/712c19_5d40899860014feb947003f8b4530ede.pdf) 对900–1200 mm门宽给出的典型单人转移时间为0.9–1.1 s，并说明窄门、拥挤轿厢会延长转移。本仿真将下梯设为1.0 s/人，将登梯保守提高到1.5 s/人；1.0 s批启动反应是显式工程假设。运动学参数不是从问卷训练得到；ISO示例的单层运行时间约5.1 s，本模型未模拟加加速度，采用上述速度—加速度曲线得到3.64 s单层启停时间，因此仍需现场标定和敏感性分析。

### 2.2 排队第一项如何估计

排队第一项不是机器人到门的移动时间，而是电梯下一次以机器人目标方向到达候梯层的粗略时间：

$$
T_A^Q(c)=\widehat\tau_{\mathrm{arr}}(c).
$$

若电梯正在同方向接近，则用连续行程运动学时间；若方向不一致或已经驶离，则使用局部折返先验：

$$
\widehat\tau_{\mathrm{arr}}(c)
\approx
T_{\mathrm{kin}}(|\Delta f|)
+2T_{\mathrm{kin}}(L_{\mathrm{local}})
+T_{\mathrm{stop}}.
$$

其中 $T_{\mathrm{kin}}(k)$ 根据 $D=kh$、额定速度和加速度计算一次完整的加速—匀速—减速行程。当前连续跨 1、2、4 层分别为 3.64、5.52、9.29 s；中间不停靠楼层不会重复启停。$L_{\mathrm{local}}=4$ 层，$T_{\mathrm{stop}}=6.5$ s。若显示仍在候梯层但轿厢已经开始离开，使用 44.1 s 的重复服务先验。以上仍是无调度接口时的工程估计，不包含队列、容量、门距、乘梯和未知中途停靠。

## 3. 独立测试结果

### 3.1 排队参数独立测试

| method_label | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | capacity_denial_rate | completion_rate |
| --- | --- | --- | --- | --- | --- |
| Legacy additive three-term model | 88.745 | 203.400 | 3.933 | 0.057 | 1.000 |
| Minimax of the two unified terms | 89.596 | 203.887 | 4.432 | 0.059 | 1.000 |
| Ours: unified two-term model | 89.316 | 203.887 | 4.350 | 0.060 | 1.000 |
| Ablation: term 1 only (access time) | 89.587 | 205.900 | 4.356 | 0.060 | 1.000 |
| Ablation: term 2 only (human interaction) | 106.381 | 214.150 | 3.907 | 0.047 | 1.000 |

配对差值定义为“对比方法减 Ours”，耗时差为正表示 Ours 更快：

| method_label | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Legacy additive three-term model | -0.571 | -1.920 | 0.821 | -0.416 | -0.576 | -0.256 |
| Minimax of the two unified terms | 0.280 | -0.140 | 0.723 | 0.083 | 0.015 | 0.172 |
| Ablation: term 1 only (access time) | 0.271 | -0.331 | 0.856 | 0.006 | -0.098 | 0.120 |
| Ablation: term 2 only (human interaction) | 17.065 | 14.530 | 19.696 | -0.443 | -0.766 | -0.117 |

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
| 仅第一项：方向兼容到达时间 | 93.858 | 211.713 | 4.425 | 0.062 |
| 完整二项：第一项＋第二项 | 94.175 | 212.900 | 4.565 | 0.060 |
| 仅第二项：当前队列人际交互成本 | 108.557 | 215.775 | 4.053 | 0.055 |

站位侧“仅第二项”只按照当前最近人距离选择，不使用入口到站位的路径时间：

| ablation_definition | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy |
| --- | --- | --- | --- | --- |
| 仅第一项：站位路径时间 | 0.744 | 0.174 | 0.357 | 0.564 |
| 完整二项：第一项＋第二项 | 0.919 | 0.041 | 0.500 | 0.811 |
| 仅第二项：当前最近人距离 | 0.806 | 0.114 | 0.476 | 0.667 |

## 4. 正式排队仿真

| strategy_label | mean_total_trip_time | mean_total_time_ci_low | mean_total_time_ci_high | p95_total_trip_time | mean_social_exposure | capacity_denial_rate |
| --- | --- | --- | --- | --- | --- | --- |
| Full-information one-step oracle | 77.854 | 75.395 | 80.594 | 157.650 | 3.561 | 0.020 |
| Minimax of the two unified terms | 93.645 | 91.438 | 95.959 | 211.713 | 4.516 | 0.060 |
| Ablation: term 1 only (access time) | 93.858 | 91.592 | 96.247 | 211.713 | 4.425 | 0.062 |
| Ours: unified two-term model | 94.175 | 92.095 | 96.287 | 212.900 | 4.565 | 0.060 |
| Legacy additive three-term model | 94.183 | 91.147 | 97.256 | 219.275 | 4.326 | 0.060 |
| Random choice | 101.280 | 98.899 | 103.612 | 225.962 | 5.142 | 0.053 |
| Ablation: term 2 only (human interaction) | 108.557 | 106.035 | 110.835 | 215.775 | 4.053 | 0.055 |
| Shortest queue | 108.557 | 106.143 | 110.889 | 215.775 | 4.053 | 0.055 |
| Nearest car floor | 110.859 | 108.345 | 113.382 | 221.213 | 4.549 | 0.043 |
| Nearest elevator door | 110.979 | 107.955 | 113.676 | 226.838 | 4.201 | 0.059 |

| method_label | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Full-information one-step oracle | -16.321 | -18.626 | -14.168 | -1.004 | -1.406 | -0.578 |
| Legacy additive three-term model | 0.008 | -1.767 | 1.897 | -0.239 | -0.626 | 0.180 |
| Minimax of the two unified terms | -0.530 | -1.204 | 0.017 | -0.050 | -0.127 | -0.000 |
| Nearest car floor | 16.684 | 14.379 | 19.072 | -0.016 | -0.760 | 0.779 |
| Nearest elevator door | 16.803 | 13.515 | 19.814 | -0.364 | -0.985 | 0.256 |
| Random choice | 7.104 | 4.765 | 9.525 | 0.577 | 0.098 | 1.088 |
| Shortest queue | 14.381 | 11.726 | 16.930 | -0.512 | -1.114 | 0.052 |
| Ablation: term 1 only (access time) | -0.318 | -1.237 | 0.495 | -0.140 | -0.305 | -0.001 |
| Ablation: term 2 only (human interaction) | 14.381 | 11.833 | 16.811 | -0.512 | -1.098 | 0.079 |

全信息单步 Oracle 使用未来外部乘客和三门反事实，只是不可部署下界。Ours、两个单项消融和启发式策略都不读取调度接口。

## 5. 远门早到—近门稍晚专项实验

专项实验共 1752 个案例，机器人速度均不超过 0.90 m/s。物理上近门更快的案例有 552 个；由于新模型明确删除门距，它相对旧三项模型平均增加 1.568 s，95% 案例 bootstrap 区间为 [1.285,1.856] s。

该专项场景是删除门距后的失败边界检查，不用于训练权重。新模型会在竞争队列相等时选择可观测到达更早的电梯，因此不能再声称能够主动避免所有“远门即将关闭”事件；是否值得接受该风险，应结合正式随机分布的平均耗时、P95 和遗憾判断。

## 6. Ours 是否更好

### 6.1 排队场景

相对只保留第二项的人际交互单项，Ours 平均节省 14.381 s，95% 区间 [11.833,16.811]，区间完全大于 0。这证明重编号后的第一项——方向兼容到达时间——是排队效率的必要信息。

相对只保留第一项的可达时间单项，独立消融集上的“对比方法减 Ours”耗时差为 0.271 s，区间 [-0.331,0.856]；正式集差值为 -0.318 s，区间 [-1.237,0.495]。两个区间都跨 0，而且两个数据集的点估计方向相反，因此不能声称第二项稳定缩短耗时。

正式集的社交暴露差为 -0.140 s，区间 [-0.305,-0.001]。负值表示第一项单项反而更低；所以当前“释放至登梯期间的个人空间侵入积分”也不能作为排队第二项的正向证据。$\lambda_Q=4.500$ s 说明开发集确实激活了第二项，但消融结果不支持把它表述为独立测试上的显著增益。

Ours 显著快于随机选择、最短队列、最近轿厢楼层和最近电梯门。相对旧三项模型点估计快 0.008 s，但区间 [-1.767,1.897] 跨 0，不能声称显著优于旧三项。

### 6.2 站位场景

只保留站位路径后，NDCG@3 相对 Ours 下降 0.175，区间 [-0.389,-0.001] 完全小于 0；只保留最近人距离后下降 0.113，区间 [-0.245,-0.011] 也完全小于 0。因此两个站位分项相对各自单项都有显著增益。

相对 $\lambda_P=1$ s 的弱社交基线，Ours 的 NDCG@3 高 0.175，区间 [-0.389,-0.010] 完全小于 0。旧三项的点估计比 Ours 高 0.009，区间 [0.000,0.026] 接触 0；当前结果不能声称二项显著优于旧三项。站位测试只有 7 个独立几何组，参数稳定性仍需要更多问卷场景验证。

### 6.3 可以成立的优势与不能成立的声明

新 Ours 的结构性优势是：用一个秒制可达项和一个无量纲、饱和的人际压力项，在两个场景中保持完全相同的组合规则；它还删除了旧模型中没有总体平均耗时证据的门距项，以及没有站位问卷显著证据的未来人流项。各项实证优势必须以本次重跑后的配对区间为准，不能仅凭点估计宣称全面最优。

不能成立的声明是“Ours 在每个指标上优于所有模型”。它没有显著优于只看到达、Minimax 或旧三项；在专项错梯分布中还会因删除门距而变慢。站位消融支持两个信息源互补，排队消融目前只证明第一项必要，尚未证明第二项必要。因此创新应定位为**跨场景的简约统一表示，以及允许场景特定交换参数的数据化标定**，而不是声称两个分项在每个场景都显著有效。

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

- [Ours 二项模型 MP4](replays/scenario_0098_ours_two_term.mp4)
- [旧三项模型 MP4](replays/scenario_0098_legacy_three_term.mp4)

两段动画使用同一个固定场景和相同乘客事件，只改变机器人决策策略。

## 9. 物理时序

普通乘客按登梯 1.5 s/人、下梯 1.0 s/人逐个转移；每批普通乘客开始登梯另计 1.0 s 反应时间，机器人转移为 3.0 s。先下后上、方向兼容、FIFO、容量 9。开门 1.9 s，最短保持 2.0 s，最后一名被接纳者完成前不关门，关门 2.6 s。满批9人仅登梯为 14.5 s，含开关门的完整停站为 19.0 s。电梯按整段连续运动学计算，只响应实际请求，不固定全楼往返。
