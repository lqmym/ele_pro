# 三电梯连续多机器人排队与站位仿真报告

## 1. 同一个公式如何用于两个场景

排队与站位共用同一个总式和同一个无量纲化方法：

$$
\boxed{
J_s(c)=\sum_{k=1}^3 w_k^s\phi_k^s(c),\qquad
\phi_k^s(c)=\frac{A_k^s(c)}{T_0},\qquad
c_s^*=\arg\min_{c\in C_s}J_s(c)
},
$$

其中 $s\in\{Q,S\}$，$T_0=60.0\,\mathrm{s}$。三个分子 $A_1,A_2,A_3$ 都被换算为秒，分别表示“移动到候选位置”“当前占用造成的服务”“到达候选位置后面对的未来事件”。因此不是把两个场景相加，也不是只用字母隐藏两套公式。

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
\frac{\lfloor N_Q(c)/C\rfloor T_{\rm repeat}
+(N_Q(c)\bmod C)T_{\rm human}}{T_0}
},
$$

$N_Q$ 是当前可见总排队人数，$C=9$。未满一批时逐人服务；每超过一整梯容量就增加一个重复服务先验。当前 $T_{\rm repeat}=40.0\,\mathrm{s}$。队列不再在容量处截断，因此 9 人与 18 人不会得到相同分数。

$$
\boxed{
\phi_3^Q(c)=\frac{\widehat\tau_{\rm arr}(c)}{T_0}
},
$$

第三项只表示下一次方向兼容到达成本，输入是楼层显示、方向、门/运行状态、当前楼层和机器人目标方向；函数没有排队人数参数。关键修正是：轿厢显示在 6 层但门已关闭并开始运行时，$\widehat\tau_{\rm arr}$ 不再错误地取 0，而取下一次兼容服务先验。第二项与第三项的样本相关系数为 -0.282；相关不等于变量重复。

排队权重为

$$
(w_1^Q,w_2^Q,w_3^Q)=(0.333,0.333,0.333).
$$

## 3. 站位场景展开

站位明确假设机器人乘梯期间仍会有人员进入、离开或经过，并支持任意 $R\times C$ 网格：

$$
\phi_1^S(c)=\frac{d_{\rm path}(e,c)T_{\rm cell}}{T_0},
\qquad
\phi_2^S(c)=\frac{\delta_{\rm near}(c)T_{\rm clear}}{T_0},
\qquad
\phi_3^S(c)=\frac{P_{\rm block}(c)T_{\rm interfere}}{T_0}.
$$

$\delta_{\rm near}$ 是候选格相对最近人员的安全距离缺口比；$P_{\rm block}$ 是未来乘客在剩余空格均匀选点、在等长最短路径均匀选路时经过候选格的概率。当前 $T_{\rm cell}=1.0\,\mathrm{s}$、$T_{\rm clear}=2.0\,\mathrm{s}$、$T_{\rm interfere}=2.0\,\mathrm{s}$。站位权重为 (0.333, 0.333, 0.333)。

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

上行车只接纳目标楼层更高的 agent，下行车只接纳目标楼层更低的 agent；普通乘客逐人上下梯，容量不足者等待下一次兼容服务。电梯只响应实际请求，不固定执行全楼往返。自动检查总结果为 **True**；统一时间比检查为 **True**；容量拒载共 30 次，涉及 5 个场景。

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

共 12 个固定场景、96 个机器人任务、4 个独立低/中/高负载匹配组。最低均值为 Ours: unified three-term model（74.09 s）；Ours 为 74.09 s，95% 区间 [69.41, 80.08] s；传感增强基线为 74.42 s；只看可观测到达为 76.87 s。

| 策略 | 平均总耗时/s | mean_total_time_ci_low | mean_total_time_ci_high | P95总耗时/s | 平均排队等待/s | 平均社交暴露/s | 容量拒载任务比例 | 最佳测试结果命中率 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Ours: unified three-term model | 74.087 | 69.405 | 80.077 | 175.275 | 49.920 | 2.597 | 0.031 | 0.458 |
| Sensor-assisted estimated boarding time | 74.416 | 69.296 | 80.929 | 166.900 | 50.499 | 2.374 | 0.031 | 0.521 |
| Ablation: without current-occupancy term | 75.434 | 68.038 | 83.467 | 170.275 | 51.321 | 2.648 | 0.042 | 0.458 |
| Minimax of the three terms | 76.736 | 70.055 | 83.640 | 170.275 | 52.876 | 2.600 | 0.042 | 0.448 |
| Minimum observable elevator-arrival cost | 76.871 | 69.874 | 83.804 | 170.275 | 52.946 | 2.567 | 0.031 | 0.490 |
| Random choice | 88.895 | 79.543 | 97.338 | 158.150 | 64.561 | 3.482 | 0.031 | 0.167 |
| Shortest queue | 95.910 | 90.516 | 101.056 | 165.775 | 71.142 | 2.042 | 0.031 | 0.177 |
| Nearest elevator door | 99.895 | 97.146 | 103.261 | 165.775 | 75.931 | 3.180 | 0.042 | 0.125 |
| Nearest car floor | 100.903 | 96.746 | 104.806 | 179.900 | 75.690 | 3.078 | 0.031 | 0.167 |

下表为“对比策略减 Ours”；耗时差为正表示 Ours 更快：

| 策略 | 相对Ours总耗时差/s | 差值CI下限 | 差值CI上限 | mean_delta_wait_time | 相对Ours社交暴露差/s |
| --- | --- | --- | --- | --- | --- |
| Sensor-assisted estimated boarding time | 0.328 | -0.138 | 0.852 | 0.579 | -0.223 |
| Ablation: without current-occupancy term | 1.346 | 0.000 | 3.400 | 1.402 | 0.050 |
| Minimax of the three terms | 2.648 | 0.000 | 5.632 | 2.956 | 0.003 |
| Minimum observable elevator-arrival cost | 2.784 | 1.276 | 3.991 | 3.026 | -0.030 |
| Random choice | 14.807 | 3.935 | 28.139 | 14.641 | 0.885 |
| Shortest queue | 21.823 | 15.766 | 29.662 | 21.222 | -0.556 |
| Nearest elevator door | 25.807 | 17.824 | 32.604 | 26.011 | 0.583 |
| Nearest car floor | 26.815 | 23.120 | 35.109 | 25.770 | 0.481 |

传感增强基线若略快，差异来自它使用了 Ours 在现实部署中未假定可得的同方向队列与队尾信息。与只看可观测到达相比，统一模型还显式控制门距、容量溢出和社交暴露；评价应同时查看耗时差置信区间与社交暴露，而不能只按小数点后的均值排序。

### 6.1 负载分层

| 负载 | 策略 | 平均总耗时/s | P95总耗时/s | 容量拒载任务比例 | 平均本站登梯完成时间/s |
| --- | --- | --- | --- | --- | --- |
| 低 | Ours: unified three-term model | 67.627 | 146.500 | 0.000 | 5.431 |
| 低 | Sensor-assisted estimated boarding time | 69.939 | 147.125 | 0.000 | 5.369 |
| 低 | Minimum observable elevator-arrival cost | 72.017 | 151.175 | 0.000 | 5.431 |
| 低 | Shortest queue | 96.072 | 164.550 | 0.000 | 5.150 |
| 中 | Sensor-assisted estimated boarding time | 71.705 | 149.950 | 0.031 | 5.275 |
| 中 | Ours: unified three-term model | 74.572 | 170.325 | 0.031 | 5.244 |
| 中 | Minimum observable elevator-arrival cost | 76.369 | 153.550 | 0.031 | 5.275 |
| 中 | Shortest queue | 95.681 | 153.525 | 0.031 | 5.181 |
| 高 | Ours: unified three-term model | 80.064 | 183.575 | 0.062 | 5.369 |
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
