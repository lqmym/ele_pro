# 三电梯连续多机器人排队与站位仿真报告

## 1. 场景和受控实验

仿真实际停靠层为

$$
\mathcal{F}=\{-1,1,2,\ldots,12\},\qquad |\mathcal{F}|=13,
$$

不存在第 0 层，地下 1 层与 1 层相邻。机器人统一从 6 层出发。每个场景释放 8 台机器人，第 $i$ 台的释放时刻为

$$
t_i=(i-1)\Delta t,\qquad \Delta t=45\,\mathrm{s}.
$$

机器人不会在同一时刻成批出现；它们按固定间隔逐个放行。若前一台尚未完成，后续机器人仍按时间表进入连续运行的同一环境，这正是持续客流下的实际负载情形。

实验共使用 10 个固定场景和 80 个固定机器人任务。所有策略面对完全相同的目标楼层、释放时刻、电梯初态以及人类乘客流。每个场景平均生成 199.6 名人类 agent。6 层初始时每个电梯门有 3–5 人；其他楼层也有初始候梯者，并在前 600 秒持续产生上下行乘客。

内部选层、已登记停靠、实时载重与未来到达只供仿真环境运行，不暴露给机器人决策。自动受控检查总结果为 **True**；6 层初始队列范围为 [3, 5]；九宫格自上而下为 [[9, 8, 7], [6, 5, 4], [3, 2, 1]]。

## 2. Ours 的统一三项式

在排队选梯阶段，对候选电梯 $c$ 使用

$$
J_Q(c)=\frac{1}{3}\psi_{\mathrm{move}}^Q(c)
+\frac{1}{3}\psi_{\mathrm{social}}^Q(c)
+\frac{1}{3}\psi_{\mathrm{future}}^Q(c),
$$

其中各项统一转换为 $[0,1]$ 无量纲成本：

$$
\psi_k^s(c)=
\min\left(
\frac{T_k^s(c)}{T_{k,\mathrm{ref}}^s},
1
\right).
$$

移动项衡量机器人到电梯门的步行时间；社交项衡量该路径上的累计近距离暴露；后续任务项衡量到达门后仍需等待的可兼容接载延迟。第三项仅使用厅外可观察信息：

$$
\widehat T_{\mathrm{future}}^Q(c)
=
\max\left(
0,\widehat t_{\mathrm{same-dir}}(c)-T_{\mathrm{move}}^Q(c)
\right)
+
\left\lfloor
\frac{N_Q(c)}{C_{\mathrm{rated}}}
\right\rfloor
\,T_{\mathrm{cycle}}.
$$

这里使用电梯当前楼层和方向、6 层队列人数、机器人目标方向，以及额定容量、楼层范围和名义运行时间，不需要电梯调度接口。三个系数取相同值 $1/3$；若只比较候选项的大小，它与直接求三项之和等价。

## 3. 指标

- 主要指标：机器人从释放到目标层的总耗时；
- 时间细分：步行、入队后等待、乘梯时间，以及 P90/P95 尾部耗时；
- 系统指标：最后一台机器人完成时刻 makespan、吞吐量和 Jain 公平性；
- 机制指标：社交暴露、电梯运行楼层数、站位未来人流风险；
- 相对指标：最佳测试结果命中率与时间遗憾。这里的参照是同一机器人任务在全部已测试策略中的最佳已实现结果，不宣称为全知调度 oracle。

## 4. 结果

| 策略 | 平均总耗时/s | P95总耗时/s | 平均排队等待/s | 平均整段时长/s | 吞吐量/机器人每分钟 | Jain公平性 | 最佳测试结果命中率 | 完成率 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Minimum observable pickup-delay estimate | 89.612 | 206.900 | 62.506 | 385.600 | 1.252 | 0.775 | 0.512 | 1.000 |
| Minimum predicted trip time | 91.775 | 206.900 | 64.969 | 388.800 | 1.243 | 0.779 | 0.463 | 1.000 |
| Minimax of the three terms | 92.775 | 211.175 | 66.976 | 383.900 | 1.253 | 0.783 | 0.425 | 1.000 |
| Ours: three-term formula | 93.662 | 215.025 | 67.967 | 381.850 | 1.262 | 0.778 | 0.412 | 1.000 |
| Ablation: move + pickup delay | 94.356 | 215.025 | 68.489 | 387.400 | 1.242 | 0.777 | 0.400 | 1.000 |
| Shortest queue | 106.838 | 239.325 | 79.553 | 394.900 | 1.220 | 0.826 | 0.225 | 1.000 |
| Nearest car floor | 108.909 | 255.700 | 82.008 | 399.000 | 1.207 | 0.813 | 0.237 | 1.000 |
| Nearest elevator door | 113.394 | 225.250 | 88.224 | 410.400 | 1.178 | 0.814 | 0.300 | 1.000 |
| Random choice | 113.938 | 265.000 | 87.261 | 392.750 | 1.235 | 0.834 | 0.312 | 1.000 |

Ours 的平均单机器人总耗时为 93.66 秒，P95 为 215.02 秒；平均 makespan 为 381.85 秒，平均吞吐量为 1.262 台/分钟，任务完成率为 1.000。

平均耗时最低的测试策略是 **Minimum observable pickup-delay estimate**。它相对 Ours 的同场景平均差为 -4.05 秒，95% 场景级配对 bootstrap 区间为 [-18.82, 8.10]。配对区间包含零，当前样本不能确认它与 Ours 存在稳定差异。

下表差值均为“对比策略减 Ours”，正值表示对比策略更高：

| 策略 | 相对Ours总耗时差/s | 差值CI下限 | 差值CI上限 | 相对Ours整段时长差/s | 相对Ours社交暴露差/s |
| --- | --- | --- | --- | --- | --- |
| Minimum observable pickup-delay estimate | -4.050 | -18.816 | 8.100 | 3.750 | 0.152 |
| Minimum predicted trip time | -1.887 | -12.735 | 10.678 | 6.950 | 0.898 |
| Minimax of the three terms | -0.887 | -7.435 | 4.767 | 2.050 | 0.294 |
| Ablation: move + pickup delay | 0.694 | -0.019 | 1.761 | 5.550 | 0.321 |
| Shortest queue | 13.175 | 1.657 | 26.578 | 13.050 | -0.199 |
| Nearest car floor | 15.247 | 6.298 | 23.864 | 17.150 | 2.444 |
| Nearest elevator door | 19.731 | 12.717 | 26.356 | 28.550 | 4.416 |
| Random choice | 20.275 | 3.127 | 50.623 | 10.900 | 3.606 |

![各策略平均耗时](figures/figure_1_total_time_comparison.png)

*图1　平均单机器人耗时与场景级 bootstrap 95% 区间。*

![耗时分解](figures/figure_2_time_decomposition.png)

*图2　步行、入队后等待与乘梯耗时分解。*

![尾部耗时和遗憾](figures/figure_3_tail_and_regret.png)

*图3　P95 总耗时与相对最佳测试结果的平均遗憾。*

![配对差值](figures/figure_4_paired_differences.png)

*图4　固定人流与释放计划下，各策略相对 Ours 的场景级差值。*

![选梯分布](figures/figure_5_selection_distribution.png)

*图5　所有错时释放机器人在三部电梯之间的选择分布。*

## 5. 轿厢站位

俯视轿厢且门位于下方时，九宫格编号固定为

$$
\begin{matrix}
9&8&7\\
6&5&4\\
3&2&1
\end{matrix}.
$$

站位选择在每台机器人登梯时单独执行，并把轿厢内其他机器人也视作已占用位置。当前仿真记录站位移动、社交成本、人流阻挡概率和预期干扰，但不人为把未经测量的避让秒数加入总耗时。

![站位诊断](figures/figure_6_station_diagnostics.png)

*图6　不同轿厢占用条件下的站位选择与未来人流风险。*

## 6. 长时轨迹与视频

![代表性场景](figures/figure_7_representative_scene.png)

*图7　代表性场景的 6 层初始队列与完整电梯轨迹；竖线表示机器人逐个释放的时刻。*

本次跳过动画生成；可用文末命令为任意固定场景单独生成 MP4。

视频沿用三联画风格，同时展示 6 层三门队列、三部电梯在 13 个停靠层间的运动、机器人释放/行走/排队/乘梯/完成状态，以及当前乘梯机器人的九宫格位置。

单独生成任意固定场景视频的命令为：

    python simulate_integrated_elevator_benchmark.py --replay-scenario 42 --visualize-strategy ours_three_term --output-dir integrated_queue_simulation_results_v2

![次要指标](figures/figure_8_secondary_tradeoffs.png)

*图8　耗时、社交暴露与 makespan 的权衡。*

## 7. 固定参数

| 参数 | 数值 |
|---|---:|
| 随机种子 | 20260908 |
| 停靠层 | $-1,1,\ldots,12$ |
| 停靠层数量 | 13 |
| 机器人出发层 | 6 |
| 每场景机器人数量 | 8 |
| 机器人释放间隔 | 45.0 s |
| 6 层每门初始排队人数 | 3–5 |
| 电梯额定容量 | 8 |
| 每层运行时间 | 2.50 s |
| 开门停留时间 | 4.00 s |
| 人类持续到达时域 | 600.0 s |
| 系统人类到达率 | 0.220 人/s |
| 最大仿真时间 | 720.0 s |

这是机制仿真而非真实乘客数据。统计结论只对当前人流生成、电梯运行和参数假设成立，后续应对释放间隔、乘客到达率、容量、运行速度和开门时间做单因素敏感性分析。

## 8. 输出

- scenario_manifest.csv：固定场景与电梯初态；
- passenger_manifest.csv：固定人类乘客流；
- robot_manifest.csv：固定机器人释放时刻与任务；
- candidate_features.csv：每次决策的可观察特征和三项成本；
- episode_results.csv：逐机器人、逐策略结果；
- strategy_run_results.csv：逐场景、逐策略系统结果；
- strategy_summary.csv：总体指标；
- paired_comparisons_vs_ours.csv：场景级配对比较；
- control_checks.json：自动受控检查；
- figures：八组 PNG 和矢量 PDF；
- replays：MP4、HTML 查看页、快照和元数据。
