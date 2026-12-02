# 三电梯连续多机器人排队与站位仿真报告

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

第三项只表示下一次方向兼容到达成本，输入是楼层显示、方向、门/运行状态、当前楼层和机器人目标方向；函数没有排队人数参数。关键修正是：轿厢显示在 6 层但门已关闭并开始运行时，$\widehat\tau_{\rm arr}$ 不再错误地取 0，而取下一次兼容服务先验。第二项与第三项的样本相关系数为 -0.280；相关不等于变量重复。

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

上行车只接纳目标楼层更高的 agent，下行车只接纳目标楼层更低的 agent；普通乘客逐人上下梯，容量不足者等待下一次兼容服务。电梯只响应实际请求，不固定执行全楼往返。自动检查总结果为 **True**；统一分项复算检查为 **True**；容量拒载共 32 次，涉及 5 个场景。

## 5. 对比策略

| 英文策略 | 中文名称 | 所需信息与含义 |
|---|---|---|
| Full-information one-step oracle | 全信息单步最优（不可部署下界） | 复制决策时刻的完整状态，读取未来外部人流，分别仿真三个门并选当前机器人真实耗时最低者 |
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

## 6. 正式结果

共 12 个固定场景、96 个机器人任务、4 个独立低/中/高负载匹配组。最低均值为 Full-information one-step oracle（65.55 s）；Ours 为 76.12 s，95% 区间 [69.97, 83.54] s；全信息单步 Oracle 为 65.55 s；只看可观测到达为 76.87 s。

| 策略 | 平均总耗时/s | mean_total_time_ci_low | mean_total_time_ci_high | P95总耗时/s | 平均排队等待/s | 平均社交暴露/s | 容量拒载任务比例 | 最佳测试结果命中率 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Full-information one-step oracle | 65.551 | 61.504 | 69.598 | 105.900 | 40.985 | 2.172 | 0.000 | 0.438 |
| Ours: unified three-term model | 76.116 | 69.973 | 83.543 | 170.525 | 52.261 | 2.316 | 0.031 | 0.365 |
| Ablation: without movement term | 76.444 | 69.973 | 84.528 | 170.525 | 52.571 | 2.316 | 0.031 | 0.365 |
| Minimax of the three terms | 76.587 | 68.687 | 83.770 | 175.275 | 52.709 | 2.651 | 0.031 | 0.365 |
| Ablation: without current-occupancy term | 76.655 | 69.405 | 84.765 | 170.275 | 52.814 | 2.600 | 0.042 | 0.375 |
| Minimum observable elevator-arrival cost | 76.871 | 71.015 | 82.728 | 170.275 | 52.946 | 2.567 | 0.031 | 0.417 |
| Random choice | 88.895 | 79.504 | 99.233 | 158.150 | 64.561 | 3.482 | 0.031 | 0.125 |
| Shortest queue | 95.910 | 90.765 | 100.628 | 165.775 | 71.142 | 2.042 | 0.031 | 0.104 |
| Ablation: without future-event term | 97.064 | 93.155 | 101.486 | 164.900 | 73.147 | 2.474 | 0.031 | 0.094 |
| Nearest elevator door | 99.895 | 96.239 | 103.348 | 165.775 | 75.931 | 3.180 | 0.042 | 0.073 |
| Nearest car floor | 100.903 | 96.999 | 104.806 | 179.900 | 75.690 | 3.078 | 0.031 | 0.062 |

下表为“对比策略减 Ours”；耗时差为正表示 Ours 更快：

| 策略 | 相对Ours总耗时差/s | 差值CI下限 | 差值CI上限 | mean_delta_wait_time | 相对Ours社交暴露差/s |
| --- | --- | --- | --- | --- | --- |
| Full-information one-step oracle | -10.565 | -20.617 | -4.102 | -11.276 | -0.144 |
| Ablation: without movement term | 0.328 | 0.000 | 0.984 | 0.309 | 0.000 |
| Minimax of the three terms | 0.471 | -2.276 | 3.219 | 0.447 | 0.335 |
| Ablation: without current-occupancy term | 0.539 | -2.276 | 3.812 | 0.553 | 0.284 |
| Minimum observable elevator-arrival cost | 0.755 | -1.174 | 3.025 | 0.684 | 0.251 |
| Random choice | 12.779 | 1.628 | 21.187 | 12.300 | 1.166 |
| Shortest queue | 19.794 | 13.693 | 29.937 | 18.881 | -0.274 |
| Ablation: without future-event term | 20.948 | 11.987 | 31.634 | 20.886 | 0.158 |
| Nearest elevator door | 23.779 | 15.112 | 31.932 | 23.670 | 0.864 |
| Nearest car floor | 24.786 | 20.539 | 31.654 | 23.429 | 0.762 |

Oracle 不是部署策略：它知道未来外部乘客并为当前机器人反事实运行三次完整过程；为得到可计算且不受后续机器人策略污染的单步下界，反事实中后续机器人暂缓到当前机器人离梯，因此它不是八个机器人联合优化的全局最优。三个双项消融都从学习权重 (0.200,0.400,0.400) 出发，删除目标项后重新归一化，不改变剩余两项之间的相对权重。

删除移动、当前拥挤、未来事件后的平均耗时依次为 76.44、76.66、97.06 s。是否能证明每项必要，必须查看它们相对 Ours 的配对置信区间，而不能只看均值。与只看可观测到达相比，统一模型还显式控制门距和非线性当前拥挤。

### 6.1 负载分层

| 负载 | 策略 | 平均总耗时/s | P95总耗时/s | 容量拒载任务比例 | 平均本站登梯完成时间/s |
| --- | --- | --- | --- | --- | --- |
| 低 | Full-information one-step oracle | 55.697 | 95.125 | 0.000 | 5.494 |
| 低 | Ours: unified three-term model | 69.658 | 158.650 | 0.000 | 5.337 |
| 低 | Ablation: without movement term | 69.658 | 158.650 | 0.000 | 5.337 |
| 低 | Ablation: without current-occupancy term | 71.220 | 141.575 | 0.000 | 5.431 |
| 低 | Minimum observable elevator-arrival cost | 72.017 | 151.175 | 0.000 | 5.431 |
| 低 | Ablation: without future-event term | 95.517 | 161.850 | 0.000 | 5.087 |
| 中 | Full-information one-step oracle | 71.181 | 109.650 | 0.000 | 5.275 |
| 中 | Minimum observable elevator-arrival cost | 76.369 | 153.550 | 0.031 | 5.275 |
| 中 | Ablation: without current-occupancy term | 76.978 | 153.550 | 0.031 | 5.306 |
| 中 | Ours: unified three-term model | 78.291 | 170.325 | 0.031 | 5.306 |
| 中 | Ablation: without movement term | 78.291 | 170.325 | 0.031 | 5.306 |
| 中 | Ablation: without future-event term | 96.509 | 156.925 | 0.031 | 5.087 |
| 高 | Full-information one-step oracle | 69.775 | 105.750 | 0.000 | 5.337 |
| 高 | Ours: unified three-term model | 80.400 | 171.425 | 0.062 | 5.244 |
| 高 | Ablation: without movement term | 81.384 | 171.425 | 0.062 | 5.306 |
| 高 | Ablation: without current-occupancy term | 81.767 | 184.250 | 0.094 | 5.306 |
| 高 | Minimum observable elevator-arrival cost | 82.228 | 173.350 | 0.062 | 5.431 |
| 高 | Ablation: without future-event term | 99.166 | 168.950 | 0.062 | 5.087 |

![平均耗时](figures/figure_1_total_time_comparison.png)

![耗时分解](figures/figure_2_time_decomposition.png)

![尾部耗时与遗憾](figures/figure_3_tail_and_regret.png)

![配对差值](figures/figure_4_paired_differences.png)

![负载分层](figures/figure_9_load_stratification.png)

## 7. 站位与动画

3×3 编号自上而下为 987 / 654 / 321。站位模块输出位置、三项成本、未来人流阻挡概率和预期干扰；目前不把未经实测的避让秒数加到排队主指标。

![站位诊断](figures/figure_6_station_diagnostics.png)

本次未生成动画。

随机种子为 20260908。逐任务结果、候选特征、负载分层、配对比较和控制检查均保存在本目录。
