# 统一二项模型：权重、消融与完整仿真报告

## 1. 最终 Ours

本报告重新读取问卷原始 CSV、重新生成排队开发/测试场景并重新运行物理仿真，不读取旧实验结果。Ours 使用统一二项式：

$$
J_s(c)=w_{A}^s\phi_{A}^s(c)+w_{S}^s\phi_{S}^s(c),
\qquad w_{A}^s+w_{S}^s=1.
$$

第一项为候选可达时间，第二项为当前人际交互成本：

$$
\phi_A^Q(c)=\frac{\widehat\tau_{\mathrm{arr}}(c)}{T_0},
\qquad
\phi_S^Q(c)=\frac{N_Q(c)}{N_Q(c)+C},
$$

$$
\phi_A^P(c)=\frac{d_{\mathrm{path}}(e,c)T_{\mathrm{cell}}}{T_0},
\qquad
\phi_S^P(c)=\frac{d_0^\gamma}{d_{\mathrm{near}}^\gamma(c)+d_0^\gamma}.
$$

排队第一项就是旧模型第三项，未加入门距；站位使用旧模型第一、第二项。未来人流仍在仿真中发生和记录，但不进入 Ours 站位得分。

固定尺度为 $T_0=60.0$ s，容量 $C=9$，机器人速度为 0.90 m/s。开发集选得排队权重为 $(0.475,0.525)$，站位权重为 $(0.850,0.150)$。

## 2. 训练与测试协议

- 排队：180 个开发场景只用于权重搜索，201 个独立场景用于消融测试；正式主实验另用 102 个固定场景。
- 站位：以完整几何组划分开发集与测试集，防止同一布局候选位置跨集合泄漏。
- 排队权重目标：最小化开发集机器人释放至目标层平均耗时；社交暴露只作次级平局判据。
- 站位权重目标：最大化开发集问卷 NDCG@3，再最小化选择遗憾。
- 不再设置“每项权重必须非零”的人为约束，允许数据把某项权重学到 0。
- 消融是两个单项模型：只保留可达时间，或只保留人际交互成本。

## 3. 独立测试结果

### 3.1 排队权重测试

| method_label | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | capacity_denial_rate | completion_rate |
| --- | --- | --- | --- | --- | --- |
| Legacy additive three-term model | 80.531 | 177.225 | 3.405 | 0.057 | 1.000 |
| Minimax of the two unified terms | 80.895 | 178.725 | 3.696 | 0.058 | 1.000 |
| Ours: unified two-term model | 80.906 | 178.225 | 3.315 | 0.057 | 1.000 |
| Ablation: execution-cost only | 80.396 | 178.225 | 3.709 | 0.062 | 1.000 |
| Ablation: human-interaction cost only | 97.780 | 182.875 | 3.455 | 0.044 | 1.000 |

配对差值定义为“对比方法减 Ours”，耗时差为正表示 Ours 更快：

| method_label | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Legacy additive three-term model | -0.375 | -1.390 | 0.533 | 0.091 | 0.021 | 0.168 |
| Minimax of the two unified terms | -0.011 | -1.445 | 1.392 | 0.381 | 0.210 | 0.563 |
| Ablation: execution-cost only | -0.510 | -1.614 | 0.637 | 0.394 | 0.255 | 0.540 |
| Ablation: human-interaction cost only | 16.874 | 14.626 | 19.377 | 0.140 | -0.164 | 0.444 |

### 3.2 站位问卷测试

| method_label | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy | selected_future_flow_risk |
| --- | --- | --- | --- | --- | --- |
| Unified two-term model, equal weights | 0.921 | 0.038 | 0.571 | 0.812 | 0.486 |
| Ablation: accessibility-time only | 0.744 | 0.174 | 0.357 | 0.564 | 0.667 |
| Legacy additive three-term model | 0.928 | 0.028 | 0.643 | 0.823 | 0.314 |
| Ours: learned unified two-term model | 0.919 | 0.041 | 0.500 | 0.811 | 0.429 |
| Ablation: current-proximity only | 0.806 | 0.114 | 0.476 | 0.667 | 0.367 |

配对差值定义为“对比方法减 Ours”；NDCG 差为负表示 Ours 更好：

| method_label | delta_ndcg_at_3 | delta_ndcg_at_3_ci_low | delta_ndcg_at_3_ci_high | delta_choice_regret | delta_choice_regret_ci_low | delta_choice_regret_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Unified two-term model, equal weights | 0.002 | 0.000 | 0.005 | -0.003 | -0.008 | 0.000 |
| Ablation: accessibility-time only | -0.175 | -0.389 | -0.001 | 0.133 | -0.035 | 0.335 |
| Legacy additive three-term model | 0.009 | 0.000 | 0.026 | -0.013 | -0.038 | 0.000 |
| Ablation: current-proximity only | -0.113 | -0.245 | -0.011 | 0.073 | -0.003 | 0.204 |

## 4. 正式排队仿真

| strategy_label | mean_total_trip_time | mean_total_time_ci_low | mean_total_time_ci_high | p95_total_trip_time | mean_social_exposure | capacity_denial_rate |
| --- | --- | --- | --- | --- | --- | --- |
| Full-information one-step oracle | 68.345 | 66.156 | 70.646 | 142.025 | 3.026 | 0.018 |
| Ours: unified two-term model | 81.906 | 79.581 | 84.322 | 185.650 | 3.256 | 0.055 |
| Ablation: execution-cost only | 82.537 | 80.465 | 84.743 | 183.525 | 3.577 | 0.060 |
| Minimax of the two unified terms | 82.850 | 80.803 | 85.061 | 187.525 | 3.881 | 0.058 |
| Legacy additive three-term model | 83.120 | 80.691 | 85.642 | 187.650 | 3.295 | 0.056 |
| Random choice | 91.329 | 88.551 | 94.098 | 188.525 | 4.153 | 0.053 |
| Ablation: human-interaction cost only | 99.736 | 96.679 | 102.640 | 186.400 | 3.396 | 0.053 |
| Shortest queue | 99.736 | 96.672 | 102.709 | 186.400 | 3.396 | 0.053 |
| Nearest car floor | 102.045 | 99.415 | 104.629 | 182.400 | 3.929 | 0.040 |
| Nearest elevator door | 103.644 | 100.478 | 106.534 | 193.275 | 3.647 | 0.059 |

| method_label | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Full-information one-step oracle | -13.561 | -15.072 | -12.002 | -0.230 | -0.590 | 0.131 |
| Legacy additive three-term model | 1.213 | -0.126 | 2.908 | 0.039 | -0.010 | 0.097 |
| Minimax of the two unified terms | 0.944 | -0.353 | 2.160 | 0.625 | 0.393 | 0.879 |
| Nearest car floor | 20.139 | 17.489 | 22.669 | 0.674 | 0.106 | 1.267 |
| Nearest elevator door | 21.738 | 18.706 | 24.417 | 0.392 | -0.044 | 0.846 |
| Random choice | 9.422 | 6.303 | 12.703 | 0.897 | 0.416 | 1.368 |
| Shortest queue | 17.830 | 14.964 | 20.497 | 0.141 | -0.212 | 0.521 |
| Ablation: execution-cost only | 0.630 | -1.048 | 2.382 | 0.321 | 0.022 | 0.575 |
| Ablation: human-interaction cost only | 17.830 | 15.038 | 20.394 | 0.141 | -0.222 | 0.512 |

全信息单步 Oracle 使用未来外部乘客和三门反事实，只是不可部署下界。Ours、两个单项消融和启发式策略都不读取调度接口。

## 5. 远门早到—近门稍晚专项实验

专项实验共 1752 个案例，机器人速度均不超过 0.90 m/s。物理上近门更快的案例有 672 个；由于新模型明确删除门距，它相对旧三项模型平均增加 2.918 s，95% 案例 bootstrap 区间为 [2.540,3.325] s。

该专项场景是删除门距后的失败边界检查，不用于训练权重。新模型会在竞争队列相等时选择可观测到达更早的电梯，因此不能再声称能够主动避免所有“远门即将关闭”事件；是否值得接受该风险，应结合正式随机分布的平均耗时、P95 和遗憾判断。

## 6. Ours 是否更好

### 6.1 排队场景

相对只保留第二项的人际交互单项，Ours 平均节省 17.830 s，95% 区间 [15.038,20.394]，区间完全大于 0。这证明重编号后的第一项——方向兼容到达时间——是排队效率的必要信息。

相对只保留第一项的可达时间单项，Ours 平均节省 0.630 s，但区间 [-1.048,2.382] 跨 0，不能声称第二项显著缩短总耗时。不过对比单项的社交暴露比 Ours 高 0.321 s，区间 [0.022,0.575] 完全大于 0，因此第二项的明确贡献是减少拥挤暴露。

Ours 显著快于随机选择、最短队列、最近轿厢楼层和最近电梯门。相对旧三项模型点估计快 1.213 s，但区间 [-0.126,2.908] 跨 0，不能声称显著优于旧三项。

### 6.2 站位场景

只保留站位路径后，NDCG@3 相对 Ours 下降 0.175，区间 [-0.389,-0.001] 完全小于 0；只保留最近人距离后下降 0.113，区间 [-0.245,-0.011] 也完全小于 0。因此两个站位分项相对各自单项都有显著增益。

但是，等权二项的 NDCG 比学习权重高 0.002，旧三项比它高 0.009。差值很小，但当前留出结果不支持“学习后的二项模型优于等权或旧三项”。站位测试只有 7 个独立几何组，权重稳定性仍需要更多问卷场景验证。

### 6.3 可以成立的优势与不能成立的声明

新 Ours 的实证优势是：用两个无量纲、可解释、现实可观测的分项，显著优于排队单因素启发式策略，并在站位侧显著优于任一单项；它还删除了旧模型中没有总体平均耗时证据的门距项，以及没有站位问卷显著证据的未来人流项。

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

## 8. 可视化回放

- [Ours 二项模型 MP4](replays/scenario_0018_ours_two_term.mp4)
- [旧三项模型 MP4](replays/scenario_0018_legacy_three_term.mp4)

两段动画使用同一个固定场景和相同乘客事件，只改变机器人决策策略。

## 9. 物理时序

普通乘客按 1.0 s/人逐个上下梯，机器人登梯 3.0 s；先下后上、方向兼容、FIFO、容量 9。开门 1.9 s，最短保持 2.0 s，最后一名被接纳者完成前不关门，关门动作 2.6 s。电梯每相邻层运行 2.5 s，只响应实际请求，不固定全楼往返。
