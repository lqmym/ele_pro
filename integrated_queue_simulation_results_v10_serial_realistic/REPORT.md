# 三电梯连续多机器人排队与站位仿真报告

## 1. 同一个公式如何用于两个场景

排队与站位共用同一个总式以及三种相同的无量纲响应结构：

$$
\boxed{
J_s(c)=\sum_{k=1}^3 w_k^s\phi_k^s(c),\qquad
\phi_1^s=\frac{d_s(c)}{d_{s,\max}},\quad
\phi_2^s=\frac{\rho_s(c)}{1+\rho_s(c)},\quad
\phi_3^s=\frac{\delta_s(c)+I_s(c)}{2},\qquad
c_s^*=\arg\min_{c\in C_s}J_s(c)
},
$$

其中 $s\in\{Q,P\}$。三项依次表示移动距离、局部占用压力和动态情境冲突，数值越小越好。第三项中的连续位置不利程度与二值冲突等权；没有使用时间基线 $T_0$，也不把第三项解释成精确 ETA。

## 2. 排队场景展开

$$
\boxed{
\phi_1^Q(c)=\frac{d_{\rm door}(c)}{\max_j d_{\rm door}(j)}
},
$$

第一项只计算固定观察点到电梯门中心的归一化移动距离，不使用到队尾距离。它会与动态情境项共同权衡：远处候选即使楼层与方向较有利，也可能因移动成本较大而输给较近候选。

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
\phi_3^Q(c)=\frac12\left[
\frac{|r(f_c)-r(f_{\rm wait})|}{|\mathcal F|-1}
+I_{\rm dir}(c)
\right]
},
$$

其中 $r(f)$ 是去除不存在的 0 层后的楼层序号。仅当电梯位于机器人目标方向对应的正确一侧且显示方向与机器人目标方向一致时，$I_{\rm dir}=0$；否则为 1。第三项只使用单帧楼层和方向，不读取调度接口、未来停靠、按钮、载重或精确 ETA；排队人数只出现在第二项。第二项与第三项的样本相关系数为 -0.127；相关不等于变量重复。

排队权重为

$$
(w_1^Q,w_2^Q,w_3^Q)=(0.200,0.300,0.500).
$$

## 3. 站位场景展开

站位明确假设机器人乘梯期间仍会有人员进入、离开或经过，并支持任意 $R\times C$ 网格：

$$
\phi_1^P(c)=\frac{d_{\rm path}(c)}{\max_j d_{\rm path}(j)},
\qquad
\phi_2^P(c)=\frac{d_0}{d_{\rm near}(c)+d_0},
\qquad
\phi_3^P(c)=\frac12\left[
\frac{d_{\rm center}^{\max}-d_{\rm center}(c)}{d_{\rm center}^{\max}}
+I_{\rm flow}(c)
\right].
$$

$d_{\rm near}$ 是候选格到最近人员的米制距离；无人时第二项置 0。第三项明确假设后续乘客会由门口经过轿厢中心区域；$I_{\rm flow}=1$ 表示候选格与该人流走廊相交。中心距离和走廊均按实际 $R\times C$ 网格实时计算。当前网格边长 0.8 m、半饱和距离 $d_0=1.2$ m；站位权重为 (0.200, 0.700, 0.100)。

![两场景第二项非线性响应](figures/figure_10_social_saturation.png)

## 4. 仿真机制与固定参数

| 参数 | 数值 |
|---|---:|
| 楼层 | $-1,1,\ldots,12$ |
| 机器人候梯层 | 6 |
| 普通时段每门初始候梯人数 | 0–3（均值约 1.3） |
| 高峰时段每门初始候梯人数 | 1–5（均值约 2.9） |
| 普通/上行高峰/下行高峰占比 | 50% / 25% / 25% |
| 低/中/高初始负载占比 | 40% / 40% / 20% |
| 电梯容量 | 9，包含机器人 |
| 相邻门中心距 | 2.50 m |
| 观察点 | (1.25, -3.00) m |
| 相邻楼层运行 | 3.64 s |
| 开门动作 | 1.90 s |
| 最短开门保持 | 2.00 s，人员未完成则延长 |
| 关门动作 | 2.60 s |
| 普通乘客转移 | 1.50 s/人 |
| 机器人登梯 | 3.00 s |
| 后续机器人释放 | 前一机器人到达目标楼层后 0.0 s |
| 普通时段系统到达率 | 0.0225 人/s |
| 高峰时段系统到达率 | 0.0450 人/s |
| 轿厢网格边长 | 0.80 m |
| 社交半饱和距离 | 1.20 m |
| 距离响应指数 | 1.0 |

每场 8 个机器人具有互不重复的目标楼层，且后一机器人只在前一机器人到达目标层后释放，因此不会由机器人并发占用同一队列而制造拥堵。上行车只接纳目标楼层更高的 agent，下行车只接纳目标楼层更低的 agent；普通乘客逐人上下梯，容量不足者等待下一次兼容服务。所有轿厢初始均低于额定容量，满载和拒载只能在高峰客流的后续运行中自然形成。电梯只响应实际请求，不固定执行全楼往返。自动检查总结果为 **True**；统一分项复算检查为 **True**；容量拒载共 79 次，涉及 14 个场景。

策略控制检查确认：传感增强策略已删除为 **True**；三个双项消融均存在为 **True**；Oracle 每次都选择三个反事实中的最小值为 **True**。

## 5. 对比策略

| 英文策略 | 中文名称 | 所需信息与含义 |
|---|---|---|
| Full-information one-step oracle | 全信息单步最优（不可部署参照） | 复制决策时刻的完整状态，读取未来外部人流，分别仿真三个门并选当前机器人反事实耗时最低者 |
| Ours: unified three-term model | 本文统一三项模型 | 门距、当前总队列、单帧楼层与方向冲突 |
| Ablation: without movement term | 消融：删除移动项 | 保留当前拥挤和未来到达，剩余权重重新归一化 |
| Ablation: without current-occupancy term | 消融：删除当前拥挤项 | 保留移动和未来到达，剩余权重重新归一化 |
| Ablation: without context-conflict term | 消融：删除动态情境项 | 保留移动和当前拥挤，剩余权重重新归一化 |
| Minimum observable context-conflict cost | 最小可观测情境冲突成本 | 只比较第三项的楼层位置与方向冲突，不看门距和队列 |
| Nearest elevator door | 最近电梯门 | 只比较第一项 |
| Shortest queue | 最短队列 | 只比较当前总人数 |
| Nearest car floor | 轿厢楼层最近 | 只看楼层差，不看方向和门状态 |
| Minimax of the three terms | 三项最大成本最小 | 选择最坏分项最低的候选 |
| Random choice | 随机选择（20个策略种子均值） | 均匀随机基线；不使用单次随机结果 |

删除第 $j$ 项后，双项消融使用

$$
J_{-j}(c)=
\frac{\sum_{k\ne j}w_k\phi_k(c)}
{\sum_{k\ne j}w_k},
$$

所以消融只移除目标信息，不改变剩余两项的相对权重。

## 6. 正式结果

共 102 个相互独立的固定场景和 816 个机器人任务；每个场景都有唯一外部条件，bootstrap 以场景为单位。最低均值为 Full-information one-step oracle（46.55 s）；Ours 为 55.88 s，95% 区间 [54.36, 57.34] s；全信息单步 Oracle 为 46.55 s；只看第三项情境冲突为 56.85 s。

| 策略 | 平均总耗时/s | 均值CI下限/s | 均值CI上限/s | P95总耗时/s | 平均排队等待/s | 平均社交暴露/s | 容量拒载任务比例 | 相对全信息参照耗时差/s |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Full-information one-step oracle | 46.547 | 45.733 | 47.376 | 92.588 | 22.175 | 1.129 | 0.004 | 0.000 |
| Ours: unified three-term model | 55.879 | 54.361 | 57.340 | 131.963 | 31.342 | 1.367 | 0.010 | 9.331 |
| Ablation: without current-occupancy term | 55.883 | 54.425 | 57.469 | 127.650 | 31.287 | 1.477 | 0.009 | 9.336 |
| Ablation: without movement term | 56.284 | 54.653 | 57.827 | 132.150 | 31.607 | 1.292 | 0.012 | 9.737 |
| Minimum observable context-conflict cost | 56.854 | 55.305 | 58.509 | 132.275 | 32.249 | 1.444 | 0.012 | 10.307 |
| Shortest queue | 58.186 | 56.831 | 59.634 | 136.463 | 34.224 | 1.367 | 0.007 | 11.638 |
| Minimax of the three terms | 58.516 | 56.983 | 60.228 | 136.650 | 34.305 | 1.664 | 0.011 | 11.969 |
| Random choice（20种子均值） | 59.439 | 58.285 | 60.681 | 139.900 | 35.403 | 1.839 | 0.009 | 12.892 |
| Ablation: without context-conflict term | 59.380 | 57.892 | 60.949 | 140.775 | 36.167 | 1.555 | 0.006 | 12.833 |
| Nearest elevator door | 60.016 | 58.399 | 61.569 | 149.338 | 36.485 | 2.111 | 0.010 | 13.468 |
| Nearest car floor | 62.910 | 60.996 | 64.830 | 143.400 | 38.966 | 1.851 | 0.006 | 16.362 |

下表为“对比策略减 Ours”；耗时差为正表示 Ours 更快：

| 策略 | 相对Ours总耗时差/s | 差值CI下限 | 差值CI上限 | mean_delta_wait_time | 相对Ours社交暴露差/s |
| --- | --- | --- | --- | --- | --- |
| Full-information one-step oracle | -9.331 | -10.528 | -8.184 | -9.167 | -0.238 |
| Ablation: without current-occupancy term | 0.005 | -0.496 | 0.476 | -0.055 | 0.110 |
| Ablation: without movement term | 0.406 | -0.589 | 1.321 | 0.265 | -0.075 |
| Minimum observable context-conflict cost | 0.976 | -0.117 | 2.159 | 0.907 | 0.077 |
| Shortest queue | 2.307 | 0.915 | 3.680 | 2.882 | -0.000 |
| Minimax of the three terms | 2.638 | 1.476 | 3.825 | 2.963 | 0.297 |
| Random choice（20种子均值） | 3.561 | 2.556 | 4.593 | 4.061 | 0.472 |
| Ablation: without context-conflict term | 3.502 | 1.903 | 5.159 | 4.825 | 0.188 |
| Nearest elevator door | 4.137 | 2.675 | 5.573 | 5.143 | 0.744 |
| Nearest car floor | 7.031 | 5.667 | 8.453 | 7.624 | 0.484 |

Oracle 不是部署策略：它知道未来外部乘客并为当前机器人反事实运行三次完整过程；为得到可计算且不受后续机器人策略污染的单步反事实，评估分支暂缓后续机器人到当前机器人离梯，因此它不是八个机器人联合优化的全局最优。三个双项消融都从学习权重 (0.200,0.300,0.500) 出发，删除目标项后重新归一化，不改变剩余两项之间的相对权重。

随机基线对同一批 102 个固定物理场景分别运行 20 个独立、可复现的策略随机种子，共 16,320 个随机机器人任务；统计推断仍先在场景内平均，再以 102 个物理场景为单位进行 bootstrap。随机策略相对 Ours 的每机器人平均耗时增加 3.561 s，但八机器人场景 makespan 增加 28.486 s，95% CI 为 [20.525, 36.278] s。首机器人随机均值为 102.927 s，Ours 为 80.172 s，差 22.755 s。因此主表中的三四秒是八个串行任务归一到单个机器人的平均差，并不表示完整流程只相差三四秒。

删除移动、当前拥挤、动态情境后的平均耗时依次为 56.28、55.88、59.38 s。是否能证明每项必要，必须查看它们相对 Ours 的配对置信区间，而不能只看均值。与只看第三项相比，统一模型还显式控制门距和非线性当前拥挤。

- 删除移动项的耗时差为 0.406 s，95% 区间 [-0.589,1.321]；当前随机场景不能证明第一项显著改善平均耗时。
- 删除当前拥挤项的耗时差为 0.005 s，95% 区间 [-0.496,0.476]；正式 102 场结果未达显著，但独立 201 场权重测试显示删除它会显著增加社交暴露。
- 删除动态情境项的耗时差为 3.502 s，95% 区间 [1.903,5.159]；区间完全大于 0，第三项对排队耗时具有明确必要性。

### 6.1 移动项专项受控实验

另构造 1752 个确定性冲突与负对照案例；其中严格远门早到—近门稍晚冲突 1728 个，物理上近门反而更快的移动反转机会 260 个。完整公式相对删除移动项的全案例平均节省为 0.794 s，95% 区间 [0.574,1.042]；反转机会纠正率为 1.000，第三门实际成为三门 Oracle 最优的比例为 0.027。该区间是受控设计网格的案例 bootstrap，不代表现实发生概率。当前 0.9 m/s、每门 3–5 人的 48 个标称案例中反转机会为 0，平均节省为 -0.505 s。完整边界、失败区间和图表见 [移动项受控实验](controlled_movement_conflicts/REPORT.md)。

### 6.2 正式主实验负载分层

| 负载 | 策略 | 平均总耗时/s | P95总耗时/s | 容量拒载任务比例 | 平均本站登梯完成时间/s |
| --- | --- | --- | --- | --- | --- |
| 低 | Full-information one-step oracle | 45.385 | 84.463 | 0.000 | 5.372 |
| 低 | Ours: unified three-term model | 53.857 | 119.213 | 0.000 | 5.317 |
| 低 | Ablation: without movement term | 53.973 | 114.588 | 0.000 | 5.287 |
| 低 | Ablation: without current-occupancy term | 54.291 | 124.525 | 0.000 | 5.364 |
| 低 | Minimum observable context-conflict cost | 54.736 | 116.400 | 0.000 | 5.360 |
| 低 | Ablation: without context-conflict term | 58.956 | 127.713 | 0.000 | 5.174 |
| 中 | Full-information one-step oracle | 46.170 | 96.188 | 0.003 | 5.489 |
| 中 | Ablation: without current-occupancy term | 55.145 | 120.187 | 0.006 | 5.449 |
| 中 | Ours: unified three-term model | 55.637 | 127.638 | 0.009 | 5.384 |
| 中 | Ablation: without movement term | 56.181 | 132.175 | 0.013 | 5.280 |
| 中 | Minimum observable context-conflict cost | 56.711 | 132.175 | 0.013 | 5.340 |
| 中 | Ablation: without context-conflict term | 58.662 | 145.038 | 0.003 | 5.230 |
| 高 | Full-information one-step oracle | 49.742 | 116.850 | 0.013 | 5.469 |
| 高 | Ours: unified three-term model | 60.608 | 156.625 | 0.031 | 5.255 |
| 高 | Ablation: without current-occupancy term | 60.706 | 156.625 | 0.031 | 5.270 |
| 高 | Ablation: without movement term | 61.344 | 152.112 | 0.037 | 5.258 |
| 高 | Minimum observable context-conflict cost | 61.589 | 166.837 | 0.037 | 5.298 |
| 高 | Ablation: without context-conflict term | 61.709 | 151.325 | 0.025 | 5.212 |

![平均耗时](figures/figure_1_total_time_comparison.png)

![耗时分解](figures/figure_2_time_decomposition.png)

![尾部耗时与遗憾](figures/figure_3_tail_and_regret.png)

![配对差值](figures/figure_4_paired_differences.png)

![负载分层](figures/figure_9_load_stratification.png)

![串行释放与客流负载审计](figures/figure_11_serial_traffic_audit.png)

## 7. 站位与动画

3×3 编号自上而下为 987 / 654 / 321。站位模块输出位置、三项成本、未来人流阻挡概率和预期干扰；目前不把未经实测的避让秒数加到排队主指标。

站位侧完成全部七组合消融，完整配对区间见[稳定调权与完整消融报告](../unified_three_term_results_v10_serial_stable/REPORT.md)。

![站位诊断](figures/figure_6_station_diagnostics.png)

[播放 MP4](replays/scenario_0038_ours_three_term.mp4)，或打开 [浏览器查看页](replays/scenario_0038_ours_three_term.html)。

物理场景种子流起点为 20260908；随机策略另使用 20 个可复现的策略种子，不再报告单次随机抽样。逐任务结果、候选特征、负载分层、配对比较和控制检查均保存在本目录。
