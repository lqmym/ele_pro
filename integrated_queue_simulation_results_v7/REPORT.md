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

上行车只接纳目标楼层更高的 agent，下行车只接纳目标楼层更低的 agent；普通乘客逐人上下梯，容量不足者等待下一次兼容服务。电梯只响应实际请求，不固定执行全楼往返。自动检查总结果为 **True**；统一分项复算检查为 **True**；容量拒载共 333 次，涉及 55 个场景。

## 5. 对比策略

| 英文策略 | 中文名称 | 所需信息与含义 |
|---|---|---|
| Ours: unified three-term model | 本文统一三项模型 | 门距、当前总队列、可观测兼容到达 |
| Sensor-assisted estimated boarding time | 传感增强预计登梯时间 | 额外知道同方向前方人数，并估计到队尾、容量批次和逐人登梯；信息条件强于 Ours |
| Minimum observable elevator-arrival cost | 最小可观测电梯到达成本 | 只比较第三项，不看门距和队列 |
| Ablation: without current-occupancy term | 消融：删除当前占用项 | 只保留移动和到达 |
| Nearest elevator door | 最近电梯门 | 只比较第一项 |
| Shortest queue | 最短队列 | 只比较当前总人数 |
| Nearest car floor | 轿厢楼层最近 | 只看楼层差，不看方向和门状态 |
| Minimax of the three terms | 三项最大成本最小 | 选择最坏分项最低的候选 |
| Random choice | 随机选择 | 随机基线 |

## 6. 正式结果

共 102 个固定场景、816 个机器人任务、34 个独立低/中/高负载匹配组。最低均值为 Sensor-assisted estimated boarding time（77.51 s）；Ours 为 79.08 s，95% 区间 [76.36, 81.82] s；传感增强基线为 77.51 s；只看可观测到达为 79.05 s。

| 策略 | 平均总耗时/s | mean_total_time_ci_low | mean_total_time_ci_high | P95总耗时/s | 平均排队等待/s | 平均社交暴露/s | 容量拒载任务比例 | 最佳测试结果命中率 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Sensor-assisted estimated boarding time | 77.510 | 74.904 | 80.229 | 172.900 | 51.572 | 3.100 | 0.047 | 0.388 |
| Minimum observable elevator-arrival cost | 79.047 | 76.112 | 81.816 | 181.025 | 52.833 | 3.364 | 0.049 | 0.384 |
| Ours: unified three-term model | 79.079 | 76.358 | 81.817 | 177.900 | 52.951 | 3.208 | 0.047 | 0.385 |
| Ablation: without current-occupancy term | 79.434 | 76.853 | 82.102 | 176.400 | 53.321 | 3.401 | 0.050 | 0.369 |
| Minimax of the three terms | 79.512 | 77.060 | 82.319 | 176.525 | 53.373 | 3.396 | 0.047 | 0.370 |
| Random choice | 90.430 | 87.213 | 93.300 | 177.525 | 64.551 | 3.703 | 0.036 | 0.199 |
| Shortest queue | 97.065 | 93.379 | 100.660 | 176.525 | 70.670 | 2.826 | 0.040 | 0.138 |
| Nearest car floor | 98.562 | 95.435 | 101.628 | 177.025 | 72.521 | 3.187 | 0.034 | 0.120 |
| Nearest elevator door | 102.172 | 99.283 | 104.900 | 195.150 | 76.831 | 4.113 | 0.048 | 0.092 |

下表为“对比策略减 Ours”；耗时差为正表示 Ours 更快：

| 策略 | 相对Ours总耗时差/s | 差值CI下限 | 差值CI上限 | mean_delta_wait_time | 相对Ours社交暴露差/s |
| --- | --- | --- | --- | --- | --- |
| Sensor-assisted estimated boarding time | -1.569 | -3.503 | 0.347 | -1.379 | -0.108 |
| Minimum observable elevator-arrival cost | -0.031 | -1.849 | 1.899 | -0.118 | 0.155 |
| Ablation: without current-occupancy term | 0.355 | -0.920 | 1.737 | 0.370 | 0.192 |
| Minimax of the three terms | 0.433 | -0.859 | 1.688 | 0.422 | 0.188 |
| Random choice | 11.352 | 8.213 | 14.698 | 11.600 | 0.495 |
| Shortest queue | 17.987 | 13.750 | 22.031 | 17.719 | -0.383 |
| Nearest car floor | 19.483 | 16.027 | 22.896 | 19.570 | -0.021 |
| Nearest elevator door | 23.094 | 19.828 | 26.433 | 23.880 | 0.905 |

传感增强基线若略快，差异来自它使用了 Ours 在现实部署中未假定可得的同方向队列与队尾信息。与只看可观测到达相比，统一模型还显式控制门距和非线性当前拥挤；评价应同时查看耗时差置信区间与社交暴露，而不能只按小数点后的均值排序。

### 6.1 负载分层

| 负载 | 策略 | 平均总耗时/s | P95总耗时/s | 容量拒载任务比例 | 平均本站登梯完成时间/s |
| --- | --- | --- | --- | --- | --- |
| 低 | Sensor-assisted estimated boarding time | 75.031 | 147.125 | 0.007 | 5.429 |
| 低 | Ours: unified three-term model | 75.688 | 160.850 | 0.011 | 5.394 |
| 低 | Minimum observable elevator-arrival cost | 75.809 | 158.200 | 0.011 | 5.440 |
| 低 | Shortest queue | 92.997 | 162.300 | 0.004 | 5.260 |
| 中 | Sensor-assisted estimated boarding time | 75.373 | 166.200 | 0.037 | 5.337 |
| 中 | Minimum observable elevator-arrival cost | 77.436 | 173.750 | 0.040 | 5.322 |
| 中 | Ours: unified three-term model | 78.840 | 176.400 | 0.037 | 5.354 |
| 中 | Shortest queue | 96.925 | 171.025 | 0.026 | 5.242 |
| 高 | Sensor-assisted estimated boarding time | 82.125 | 201.800 | 0.096 | 5.301 |
| 高 | Ours: unified three-term model | 82.708 | 194.975 | 0.092 | 5.300 |
| 高 | Minimum observable elevator-arrival cost | 83.897 | 198.700 | 0.096 | 5.289 |
| 高 | Shortest queue | 101.275 | 200.075 | 0.092 | 5.205 |

![平均耗时](figures/figure_1_total_time_comparison.png)

![耗时分解](figures/figure_2_time_decomposition.png)

![尾部耗时与遗憾](figures/figure_3_tail_and_regret.png)

![配对差值](figures/figure_4_paired_differences.png)

![负载分层](figures/figure_9_load_stratification.png)

## 7. 站位与动画

3×3 编号自上而下为 987 / 654 / 321。站位模块输出位置、三项成本、未来人流阻挡概率和预期干扰；目前不把未经实测的避让秒数加到排队主指标。

![站位诊断](figures/figure_6_station_diagnostics.png)

[播放 MP4](replays/scenario_0057_ours_three_term.mp4)，或打开 [浏览器查看页](replays/scenario_0057_ours_three_term.html)。

随机种子为 20260908。逐任务结果、候选特征、负载分层、配对比较和控制检查均保存在本目录。
