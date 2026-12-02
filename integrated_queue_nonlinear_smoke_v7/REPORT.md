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

其中 $s\in\{Q,S\}$，$T_0=60.0\,\mathrm{s}$。第一项和第三项是时间比；第二项在两个场景中统一使用“社会压力—饱和感知”函数。三项依次表示移动、当前拥挤和未来事件，且全部无量纲。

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

第三项只表示下一次方向兼容到达成本，输入是楼层显示、方向、门/运行状态、当前楼层和机器人目标方向；函数没有排队人数参数。关键修正是：轿厢显示在 6 层但门已关闭并开始运行时，$\widehat\tau_{\rm arr}$ 不再错误地取 0，而取下一次兼容服务先验。第二项与第三项的样本相关系数为 -0.277；相关不等于变量重复。

排队权重为

$$
(w_1^Q,w_2^Q,w_3^Q)=(0.333,0.333,0.333).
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

$d_{\rm near,m}$ 是候选格到最近人员的米制距离。该反 Hill 函数使近距离冒犯迅速增大、远距离影响逐渐衰减；无人时置 0。当前网格边长 0.8 m，半饱和距离 $d_0=1.2$ m，指数 $\gamma=2.0$。$P_{\rm block}$ 是未来乘客在剩余空格均匀选点、在等长最短路径均匀选路时经过候选格的概率。$T_{\rm cell}=1.0\,\mathrm{s}$，$T_{\rm interfere}=2.0\,\mathrm{s}$。站位权重为 (0.125, 0.775, 0.100)。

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

上行车只接纳目标楼层更高的 agent，下行车只接纳目标楼层更低的 agent；普通乘客逐人上下梯，容量不足者等待下一次兼容服务。电梯只响应实际请求，不固定执行全楼往返。自动检查总结果为 **True**；统一时间比检查为 **True**；容量拒载共 29 次，涉及 5 个场景。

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

共 12 个固定场景、96 个机器人任务、4 个独立低/中/高负载匹配组。最低均值为 Sensor-assisted estimated boarding time（74.42 s）；Ours 为 76.70 s，95% 区间 [71.42, 85.36] s；传感增强基线为 74.42 s；只看可观测到达为 76.87 s。

| 策略 | 平均总耗时/s | mean_total_time_ci_low | mean_total_time_ci_high | P95总耗时/s | 平均排队等待/s | 平均社交暴露/s | 容量拒载任务比例 | 最佳测试结果命中率 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Sensor-assisted estimated boarding time | 74.416 | 69.296 | 80.929 | 166.900 | 50.499 | 2.374 | 0.031 | 0.521 |
| Ablation: without current-occupancy term | 75.434 | 68.038 | 83.467 | 170.275 | 51.321 | 2.648 | 0.042 | 0.438 |
| Minimax of the three terms | 76.587 | 70.055 | 83.194 | 175.275 | 52.709 | 2.651 | 0.031 | 0.427 |
| Ours: unified three-term model | 76.697 | 71.416 | 85.355 | 163.400 | 52.786 | 2.261 | 0.031 | 0.427 |
| Minimum observable elevator-arrival cost | 76.871 | 69.874 | 83.804 | 170.275 | 52.946 | 2.567 | 0.031 | 0.490 |
| Random choice | 88.895 | 79.543 | 97.338 | 158.150 | 64.561 | 3.482 | 0.031 | 0.156 |
| Shortest queue | 95.910 | 90.516 | 101.056 | 165.775 | 71.142 | 2.042 | 0.031 | 0.177 |
| Nearest elevator door | 99.895 | 97.146 | 103.261 | 165.775 | 75.931 | 3.180 | 0.042 | 0.115 |
| Nearest car floor | 100.903 | 96.746 | 104.806 | 179.900 | 75.690 | 3.078 | 0.031 | 0.156 |

下表为“对比策略减 Ours”；耗时差为正表示 Ours 更快：

| 策略 | 相对Ours总耗时差/s | 差值CI下限 | 差值CI上限 | mean_delta_wait_time | 相对Ours社交暴露差/s |
| --- | --- | --- | --- | --- | --- |
| Sensor-assisted estimated boarding time | -2.281 | -4.094 | -0.649 | -2.287 | 0.113 |
| Ablation: without current-occupancy term | -1.263 | -2.406 | -0.350 | -1.465 | 0.387 |
| Minimax of the three terms | -0.109 | -2.455 | 3.164 | -0.077 | 0.389 |
| Minimum observable elevator-arrival cost | 0.174 | -2.001 | 3.795 | 0.160 | 0.306 |
| Random choice | 12.198 | 1.779 | 25.820 | 11.775 | 1.221 |
| Shortest queue | 19.214 | 12.823 | 27.148 | 18.356 | -0.219 |
| Nearest elevator door | 23.198 | 12.860 | 31.729 | 23.145 | 0.919 |
| Nearest car floor | 24.206 | 18.595 | 33.632 | 22.904 | 0.817 |

传感增强基线若略快，差异来自它使用了 Ours 在现实部署中未假定可得的同方向队列与队尾信息。与只看可观测到达相比，统一模型还显式控制门距、容量溢出和社交暴露；评价应同时查看耗时差置信区间与社交暴露，而不能只按小数点后的均值排序。

### 6.1 负载分层

| 负载 | 策略 | 平均总耗时/s | P95总耗时/s | 容量拒载任务比例 | 平均本站登梯完成时间/s |
| --- | --- | --- | --- | --- | --- |
| 低 | Sensor-assisted estimated boarding time | 69.939 | 147.125 | 0.000 | 5.369 |
| 低 | Minimum observable elevator-arrival cost | 72.017 | 151.175 | 0.000 | 5.431 |
| 低 | Ours: unified three-term model | 72.025 | 157.075 | 0.000 | 5.369 |
| 低 | Shortest queue | 96.072 | 164.550 | 0.000 | 5.150 |
| 中 | Sensor-assisted estimated boarding time | 71.705 | 149.950 | 0.031 | 5.275 |
| 中 | Minimum observable elevator-arrival cost | 76.369 | 153.550 | 0.031 | 5.275 |
| 中 | Ours: unified three-term model | 77.666 | 158.225 | 0.031 | 5.212 |
| 中 | Shortest queue | 95.681 | 153.525 | 0.031 | 5.181 |
| 高 | Ours: unified three-term model | 80.400 | 171.425 | 0.062 | 5.244 |
| 高 | Sensor-assisted estimated boarding time | 81.603 | 173.350 | 0.062 | 5.369 |
| 高 | Minimum observable elevator-arrival cost | 82.228 | 173.350 | 0.062 | 5.431 |
| 高 | Shortest queue | 95.978 | 168.950 | 0.062 | 5.181 |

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
