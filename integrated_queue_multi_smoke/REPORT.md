# 三电梯连续多机器人排队与站位仿真报告

## 1. 场景改造与受控原则

每个固定场景包含三部电梯，实际停靠层为：

$$
F={-1,1,2,ldots,12},qquad |F|=13.
$$

不存在第 0 层，$-1$ 层与 1 层相邻。机器人统一从 6 层出发。每个场景按固定时间表释放 8 台机器人，第 $i$ 台释放时刻为：

$$
t_i=(i-1)	imes 45 mathrm{s}.
$$

因此机器人不是同一时刻出现，但前一台尚未完成时，后一台可以进入同一连续仿真。共生成 10 个场景、80 个固定机器人任务，每种策略均面对相同机器人目标层、相同释放时刻、相同电梯初态和完全相同的人类乘客流。每个场景平均包含 199.6 名人类乘客 agent。

6 层在 $t=0$ 时每个电梯门严格生成 3–5 人；其他楼层也生成初始候梯乘客，并在整个 600 秒时域内持续产生上下行乘客。内部选层、其他楼层请求、实时载重和未来到达只供仿真器推动环境，不提供给机器人策略。

自动检查结果为 **True**。机器人均错时释放，三门初始队列范围为 [3, 5]，九宫格检查结果为 `[[9, 8, 7], [6, 5, 4], [3, 2, 1]]`。

## 2. 三项公式与第三项信息边界

$$
J_Q(c)=rac13psi_{mathrm{move}}^Q(c)
+rac13psi_{mathrm{social}}^Q(c)
+rac13psi_{mathrm{future}}^Q(c),
$$

$$
psi_k^s(c)=minleft(rac{T_k^s(c)}{T_{k,mathrm{ref}}^s},1
ight).
$$

第三项仍是“可兼容接载延迟估计”，仅使用厅外可观察的电梯楼层与方向、6 层队列人数、机器人目标方向，以及额定容量、楼层范围和名义运行时间。它不查询电梯调度接口：

$$
widehat T_{mathrm{future}}^Q(c)
=maxleft(0,widehat t_{mathrm{same-dir}}(c)-T_{mathrm{move}}^Q(c)
ight)
+leftlfloorrac{N_Q(c)}{C_{mathrm{rated}}}
ight
floor T_{mathrm{cycle}}.
$$

三个分项均为 $[0,1]$ 无量纲成本。乘以 $1/3$ 与直接三项相加具有相同的最优选择；本实验不利用结果反向搜索权重。

## 3. 评价指标

- 单机器人释放至目标层耗时：主要指标；
- 等待时间、乘梯时间及 P90/P95：时间分解与尾部指标；
- 整段完工时间（makespan）：最后一台机器人到达目标层的仿真时刻；
- 吞吐量：完成机器人数量除以 makespan；
- Jain 公平性：检查同一场景中是否有个别机器人等待特别久；
- 最佳测试结果命中率和遗憾：与同一机器人在全部被测试策略中的最短已实现耗时比较，不宣称为可部署的全知调度 oracle；
- 任务完成率、社交暴露、电梯运行楼层数和站位人流风险。

## 4. 总体结果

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

Ours 的平均单机器人总耗时为 93.66 秒，P95 为 215.02 秒；平均整段时长为 381.85 秒，吞吐量为 1.262 台/分钟，任务完成率为 1.000。

当前平均单机器人耗时最小的是 **Minimum observable pickup-delay estimate**。它相对 Ours 的平均差为 -4.05 秒，95% 场景级配对 bootstrap CI 为 [-18.82, 8.10]。配对区间包含零，不能确认它与 Ours 存在稳定的平均耗时差异。

下表中的差值均为“对比策略减 Ours”，正值表示对比策略更高：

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

![总体耗时](figures/figure_1_total_time_comparison.png)

*图1　各策略平均单机器人耗时及场景级 bootstrap 95% 区间。*

![时间分解](figures/figure_2_time_decomposition.png)

*图2　机器人步行、入队后等待以及乘梯时间分解。*

![尾部与遗憾](figures/figure_3_tail_and_regret.png)

*图3　单机器人 P95 与相对最佳测试结果的平均遗憾。*

![配对差值](figures/figure_4_paired_differences.png)

*图4　相同人流和相同释放时间表下，各策略相对 Ours 的场景平均耗时差。*

![选梯分布](figures/figure_5_selection_distribution.png)

*图5　全部错时释放机器人在三部电梯之间的选择分布。*

## 5. 站位与九宫格编号

俯视轿厢、门位于下方时，位置编号固定为：

$$
egin{matrix}
9&8&7\
6&5&4\
3&2&1
end{matrix}
$$

站位选择仍在每台机器人登梯时执行。当前只记录移动、社交成本、人流阻挡概率和预期干扰，不人为给总耗时增加未经测量的避让秒数。

![站位诊断](figures/figure_6_station_diagnostics.png)

*图6　不同轿厢占用下的站位选择和未来人流风险。*

## 6. 长时回放视频

![代表性场景](figures/figure_7_representative_scene.png)

*图7　代表性场景的初始 6 楼队列和完整长时间电梯轨迹；浅色竖线为机器人释放时刻。*

本次使用 `--skip-animation`，未生成代表性场景视频。

视频保持原来的三联画风格，同时展示：6 楼三门队列、三部电梯在 13 个停靠层之间的运动、各机器人释放/排队/乘梯/完成状态，以及当前乘梯机器人的九宫格站位。

任意固定场景可单独生成视频，不重跑批量实验：

```bash
python simulate_integrated_elevator_benchmark.py --replay-scenario 42 --visualize-strategy ours_three_term --output-dir integrated_queue_simulation_results_v2
```

![次要指标](figures/figure_8_secondary_tradeoffs.png)

*图8　平均单机器人耗时与社交暴露、整段完工时间的权衡。*

## 7. 固定参数与结果边界

| 参数 | 数值 |
|---|---:|
| 停靠层 | $-1,1,ldots,12$ |
| 停靠层数量 | 13 |
| 机器人出发层 | 6 |
| 每场景机器人数量 | 8 |
| 机器人释放间隔 | 45.0 s |
| 初始每门排队人数 | 3–5 |
| 电梯容量 | 8 |
| 每层运行时间 | 2.50 s |
| 开门停留时间 | 4.00 s |
| 人类未来到达时域 | 600.0 s |
| 系统人类到达率 | 0.220 人/s |
| 最大仿真时间 | 720.0 s |

这是机制仿真，不是真实乘客数据。结论只对当前人流生成规则、电梯调度规则和参数成立。后续仍应对机器人释放间隔、乘客到达率、容量、运行速度和开门时间做单因素敏感性分析。

## 8. 输出文件

- `scenario_manifest.csv`：固定场景和电梯初态；
- `passenger_manifest.csv`：固定人类乘客、楼层、目标层和到达时刻；
- `robot_manifest.csv`：每台机器人固定释放时刻、起点和目标层；
- `candidate_features.csv`：每次机器人释放时三部电梯的可观察特征与三项成本；
- `episode_results.csv`：逐机器人、逐策略结果；
- `strategy_run_results.csv`：逐场景、逐策略的 makespan、吞吐量和系统运动；
- `strategy_summary.csv`：总体指标；
- `paired_comparisons_vs_ours.csv`：场景级配对比较；
- `control_checks.json`：楼层、排队人数、错时释放、编号和受控性检查；
- `figures/`：八张 PNG 和矢量 PDF；
- `replays/`：MP4、HTML 查看页、快照和视频元数据。
