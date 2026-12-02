# 归一化统一三项模型实验报告

## 1. 最终模型

本次实验使用已经确认的归一化三项成本模型：

$$
J_s(c)=\sum_{k=1}^3 w_k^s\phi_k^s(c),\qquad
w_k^s\geq0,\qquad \sum_{k=1}^3w_k^s=1,\qquad
c_s^\ast=\arg\min_cJ_s(c).
$$

三个分项在两个场景中采用相同结构：

$$
\phi_1^s(c)=\frac{d_s(c)}{d_{s,\max}},\qquad
\phi_2^s(c)=\frac{\rho_s(c)}{1+\rho_s(c)},\qquad
\phi_3^s(c)=\frac{\delta_s(c)+\eta_sI_s(c)}{1+\eta_s}.
$$

本实验固定 $\eta_Q=\eta_P=1$，所以第三项直接化为

$$
\phi_3^s(c)=\frac{\delta_s(c)+I_s(c)}{2}.
$$

固定为 1 的依据是让连续位置不利程度和二值动态冲突在第三项内部等权，避免再引入一个缺乏现实标定依据的自由惩罚参数。外层 $w_3^s$ 仍由开发数据决定第三项相对另外两项的重要性。

### 排队场景

$$
\phi_1^Q(c)=\frac{d_{\rm door}(c)}{\max_j d_{\rm door}(j)},\qquad
\phi_2^Q(c)=\frac{N_Q(c)}{N_Q(c)+C},
$$

$$
\phi_3^Q(c)=\frac12\left[
\frac{|r(f_c)-r(f_{\rm wait})|}{n_{\max}}
+I_{\rm dir}(c)
\right].
$$

$I_{\rm dir}=0$ 仅当电梯位于正确一侧且显示方向等于机器人目标方向，否则为 1。第三项只使用单帧可见的楼层与方向，不读取调度接口、未来停靠、轿厢乘客目的地或三秒速度变化。排队人数只出现在第二项。

### 站位场景

$$
\phi_1^P(c)=\frac{d_{\rm path}(c)}{\max_j d_{\rm path}(j)},\qquad
\phi_2^P(c)=\frac{d_0}{d_{\rm near}(c)+d_0},
$$

$$
\phi_3^P(c)=\frac12\left[
\frac{d_{\rm center}^{\max}-d_{\rm center}(c)}{d_{\rm center}^{\max}}
+I_{\rm flow}(c)
\right].
$$

这里明确假设后续乘客会从门口经过轿厢中心区域。$I_{\rm flow}=1$ 表示候选格与门口—中心人流走廊相交；奇数列网格取中间一列，偶数列网格取中心线两侧两列。中心距离按实际 $R\times C$ 网格计算，因此不限于 3×3。

## 2. 固定参数与训练参数

| 参数 | 数值 | 来源与作用 |
|---|---:|---|
| 电梯容量 $C$ | 9 人 | 九宫格额定容量 |
| 社交半饱和距离 $d_0$ | 1.2 m | 当最近人员距离等于 $d_0$ 时第二项为 0.5 |
| 两场景第三项内部系数 $\eta_s$ | 1 | 连续位置冲突与二值动态冲突等权的中性设定 |
| 电梯门中心距 | 2.5 m | 当前三门走廊几何设定 |
| 机器人速度 | 0.9 m/s | 只进入真实仿真耗时，不进入归一化第一项 |
| 轿厢网格边长 | 0.8 m | 将宫格距离换算成实际距离 |

权重不是固定物理常数。排队经开发集近优筛选和独立稳定选择后得到完整模型权重
$(0.200,0.300,0.500)$；站位开发集得到
$(0.200,0.700,0.100)$。两者均要求每项权重至少为 0.10，保证被称为“三项完整模型”的方案确实保留三项。排队若只看第一组 180 个开发场景，平均耗时最小的诊断解为
$(0.200,0.125,0.675)$。该向量同样满足每项权重至少为 0.10；它与推荐权重不同的原因是未经过独立稳定选择，而不是取消了正权重约束。推荐权重与开发集诊断解在开发集上的平均耗时分别为 55.708 s 和 55.678 s，在独立稳定选择集上分别为 56.501 s 和 56.734 s，两集合等权合并后分别为 56.104 s 和 56.206 s。因此采用前者以降低对单个开发集的过拟合。

## 3. 数据隔离与评价指标

- 排队先用 180 个独立开发场景形成近优权重短名单，再用 180 个不重叠的稳定选择场景按两集合合并均值确定权重；201 个独立场景只作最终消融和基线比较。普通时段占一半，上/下行高峰各占四分之一；低、中负载各占约 40%，高负载约 20%。首机器人方向、三梯兼容组合和初始运动状态保持平衡；每个场景使用唯一随机条件，bootstrap 以单场景聚类。
- 每个排队场景串行释放 8 个机器人；前一个机器人到达各自目标楼层后才释放下一个，场景内目标楼层互不重复。
- 排队主指标为机器人释放至目标楼层的总耗时；同时报告 P95、系统 makespan、完成率和候梯阶段社交暴露。
- 站位直接使用 `training_dataset_merge_new_1102.csv` 的问卷数据。开发集有 31 个几何组，测试集完整留出 7 个几何组，并覆盖不同网格尺寸。
- 站位主指标为 NDCG@3，同时报告选择遗憾、Top-1 准确率和加权成对准确率。
- 排队权重选择只使用开发集和稳定选择集，站位权重只使用其开发集；最终留出结果不用于回头替换权重。`candidate_accepted` 仅记录是否相对等权发生反转：排队为 **True**，站位为 **True**。

### 排队场景分布审计

| 集合 | 场景数 | 唯一种子 | 唯一物理内容 | 初始到达诊断极差均值 | 中位数 |
|---|---:|---:|---:|---:|---:|
| 开发集 | 180 | 180 | 180 | 22.623 s | 26.173 s |
| 稳定选择集 | 180 | 180 | 180 | 22.906 s | 26.287 s |
| 测试集 | 201 | 201 | 201 | 23.000 s | 26.712 s |

- 开发集负载分布：`{'high': 36, 'low': 72, 'medium': 72}`；稳定选择集：`{'high': 36, 'low': 72, 'medium': 72}`；测试集：`{'high': 40, 'low': 81, 'medium': 80}`。
- 开发集客流分布：`{'balanced': 90, 'down_peak': 45, 'up_peak': 45}`；测试集：`{'balanced': 101, 'down_peak': 50, 'up_peak': 50}`。
- 开发集 6 楼初始队列（每场三门合计）：`{'balanced': {'mean_per_scenario': 3.7222222222222223, 'mean_per_door': 1.2407407407407407, 'minimum_total': 1, 'maximum_total': 7}, 'down_peak': {'mean_per_scenario': 9.355555555555556, 'mean_per_door': 3.1185185185185187, 'minimum_total': 4, 'maximum_total': 14}, 'up_peak': {'mean_per_scenario': 8.777777777777779, 'mean_per_door': 2.925925925925926, 'minimum_total': 4, 'maximum_total': 13}}`；测试集：`{'balanced': {'mean_per_scenario': 3.495049504950495, 'mean_per_door': 1.165016501650165, 'minimum_total': 1, 'maximum_total': 7}, 'down_peak': {'mean_per_scenario': 8.54, 'mean_per_door': 2.8466666666666662, 'minimum_total': 4, 'maximum_total': 12}, 'up_peak': {'mean_per_scenario': 9.28, 'mean_per_door': 3.0933333333333333, 'minimum_total': 6, 'maximum_total': 14}}`。普通时段每门只生成 0–3 人，高峰每门 1–5 人。
- 测试集初始轿厢载客：`{'balanced': {'mean_per_scenario': 7.425742574257426, 'mean_per_car': 2.4752475247524752, 'maximum_total': 17}, 'down_peak': {'mean_per_scenario': 10.84, 'mean_per_car': 3.6133333333333333, 'maximum_total': 23}, 'up_peak': {'mean_per_scenario': 13.06, 'mean_per_car': 4.3533333333333335, 'maximum_total': 23}}`；持续客流：`{'balanced': {'mean_per_scenario': 53.475247524752476, 'configured_rate_per_second': 0.0225}, 'down_peak': {'mean_per_scenario': 106.48, 'configured_rate_per_second': 0.045}, 'up_peak': {'mean_per_scenario': 107.66, 'configured_rate_per_second': 0.045}}`。任一轿厢均不以满载开始，容量不足只能由后续真实停靠和登梯逐步形成。
- 每个场景的 8 个机器人目标楼层互不重复：开发集为 **True**，测试集为 **True**。
- 开发集首机器人方向：`{'-1': 90, '1': 90}`；测试集：`{'-1': 101, '1': 100}`。
- 三梯兼容组合覆盖全部 8 种 C/X 模式，初始运动组合覆盖 7 种至少一梯移动的 M/I 模式；三个集合的两两物理内容哈希重叠为 `{'development_selection': 0, 'development_test': 0, 'selection_test': 0}`。

## 4. 完整消融设计

三项共有 $2^3-1=7$ 个非空组合。本次同时评估：完整 1+2+3、三个双项组合 2+3、1+3、1+2，以及三个单项 1、2、3。双项消融将完整模型中保留项的权重重新归一化；单项模型权重固定为 1。等权模型不是消融，而是额外参考。

## 5. 排队独立测试

| method | weight_move | weight_occupancy | weight_context | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | mean_makespan | completion_rate |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Ours: learned unified three-term model | 0.2000 | 0.3000 | 0.5000 | 56.8220 | 135.2125 | 1.2510 | 455.2756 | 1.0000 |
| Diagnostic: development-only time-minimum weights | 0.2000 | 0.1250 | 0.6750 | 56.8359 | 135.6500 | 1.2639 | 455.3876 | 1.0000 |
| Reference: equal weights | 0.3333 | 0.3333 | 0.3333 | 57.1559 | 136.7250 | 1.2676 | 457.9473 | 1.0000 |
| Ablation: terms 2+3 (without movement) | 0.0000 | 0.3750 | 0.6250 | 56.7899 | 136.8750 | 1.2833 | 455.0194 | 1.0000 |
| Ablation: terms 1+3 (without occupancy) | 0.2857 | 0.0000 | 0.7143 | 56.8770 | 135.2125 | 1.3336 | 455.7159 | 1.0000 |
| Ablation: terms 1+2 (without context) | 0.4000 | 0.6000 | 0.0000 | 59.5587 | 141.8125 | 1.4261 | 477.1699 | 1.0000 |
| Ablation: term 1 only (movement) | 1.0000 | 0.0000 | 0.0000 | 59.5707 | 140.1500 | 1.6477 | 477.2657 | 1.0000 |
| Ablation: term 2 only (occupancy) | 0.0000 | 1.0000 | 0.0000 | 59.4588 | 139.7250 | 1.2474 | 476.3701 | 1.0000 |
| Ablation: term 3 only (context) | 0.0000 | 0.0000 | 1.0000 | 56.7983 | 136.8750 | 1.3178 | 455.0866 | 1.0000 |
| Baseline: minimax of three terms | 0.2000 | 0.3000 | 0.5000 | 57.7074 | 139.0500 | 1.4900 | 462.3590 | 1.0000 |
| Baseline: nearest elevator door | 0.3333 | 0.3333 | 0.3333 | 59.5707 | 140.1500 | 1.6477 | 477.2657 | 1.0000 |
| Baseline: shortest visible queue | 0.3333 | 0.3333 | 0.3333 | 59.4588 | 139.7250 | 1.2474 | 476.3701 | 1.0000 |
| Baseline: nearest car floor | 0.3333 | 0.3333 | 0.3333 | 61.1464 | 142.8125 | 1.5884 | 489.8714 | 1.0000 |
| Baseline: random choice（20种子均值） | 0.3333 | 0.3333 | 0.3333 | 59.6288 | 140.4000 | 1.6672 | 477.7301 | 1.0000 |
| Lower bound: full-information one-step oracle | 0.3333 | 0.3333 | 0.3333 | 46.9149 | 96.9000 | 1.0632 | 376.0194 | 1.0000 |

配对差值定义为“对比方法减 Ours”；耗时为正表示 Ours 更快：

| method | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Ablation: term 1 only (movement) | 2.7488 | 1.8329 | 3.7584 | 0.3967 | 0.2637 | 0.5335 |
| Ablation: term 2 only (occupancy) | 2.6368 | 1.6211 | 3.6842 | -0.0036 | -0.1586 | 0.1487 |
| Ablation: term 3 only (context) | -0.0236 | -0.5203 | 0.4921 | 0.0668 | -0.0008 | 0.1369 |
| Ablation: terms 1+2 (without context) | 2.7368 | 1.8291 | 3.7294 | 0.1751 | 0.0463 | 0.3082 |
| Ablation: terms 1+3 (without occupancy) | 0.0550 | -0.2070 | 0.3491 | 0.0826 | 0.0256 | 0.1447 |
| Ablation: terms 2+3 (without movement) | -0.0320 | -0.5022 | 0.4697 | 0.0323 | -0.0551 | 0.1144 |
| Baseline: minimax of three terms | 0.8854 | 0.2009 | 1.6501 | 0.2390 | 0.1346 | 0.3413 |
| Baseline: nearest car floor | 4.3245 | 3.3637 | 5.2782 | 0.3373 | 0.2099 | 0.4718 |
| Baseline: nearest elevator door | 2.7488 | 1.7942 | 3.7054 | 0.3967 | 0.2708 | 0.5273 |
| Baseline: random choice（20种子均值） | 2.8068 | 2.0826 | 3.5517 | 0.4162 | 0.3083 | 0.5262 |
| Baseline: shortest visible queue | 2.6368 | 1.5722 | 3.7034 | -0.0036 | -0.1474 | 0.1436 |
| Diagnostic: development-only time-minimum weights | 0.0140 | -0.1457 | 0.2197 | 0.0128 | -0.0028 | 0.0331 |
| Lower bound: full-information one-step oracle | -9.9070 | -10.8221 | -9.0609 | -0.1879 | -0.3154 | -0.0684 |
| Reference: equal weights | 0.3340 | -0.2388 | 1.0002 | 0.0165 | -0.0731 | 0.1058 |

### 排队消融解释

- Ablation: terms 2+3 (without movement)：对比方法减 Ours 为 -0.032 s，95% CI [-0.502, 0.470]；差异不显著。
- Ablation: terms 1+3 (without occupancy)：对比方法减 Ours 为 0.055 s，95% CI [-0.207, 0.349]；差异不显著。
- Ablation: terms 1+2 (without context)：对比方法减 Ours 为 2.737 s，95% CI [1.829, 3.729]；完整模型显著更快。
- Ablation: term 1 only (movement)：对比方法减 Ours 为 2.749 s，95% CI [1.833, 3.758]；完整模型显著更快。
- Ablation: term 2 only (occupancy)：对比方法减 Ours 为 2.637 s，95% CI [1.621, 3.684]；完整模型显著更快。
- Ablation: term 3 only (context)：对比方法减 Ours 为 -0.024 s，95% CI [-0.520, 0.492]；差异不显著。

全信息单步 Oracle 使用仿真未来事件，只作为不可部署的性能下界；它不参与权重训练，也不代表现实中可调用的电梯接口。其余最近门、最短队列、最近轿厢楼层、随机和 minimax 均为可复现基线。

### 随机基线的重复策略种子与差值尺度

随机基线不再采用单次随机结果。对于同一批 201 个固定物理场景，每个场景使用 20 个彼此独立、可复现的策略随机种子；每个机器人释放时以 $1/3$ 概率选择任一电梯。总计模拟 $201\times8\times20=32{,}160$ 个随机机器人任务，但统计推断仍以 201 个物理场景为独立单位，先在场景内对 20 次重复求平均，再进行配对 bootstrap。三部电梯累计被选择 10,645、10,753 和 10,762 次，符合均匀随机设计。

20种子随机均值为 59.629 s，而 Ours 为 56.822 s；差值为 2.807 s，95% CI 为 [2.083, 3.552] s。这个“每机器人约3秒”的差异不能直接理解为整个八机器人过程只节省3秒。由于机器人严格串行释放且没有额外间隔，场景 makespan 等于八个机器人任务耗时之和，因此：

$$
477.730-455.276=22.454\ \mathrm{s},
\qquad
\frac{22.454}{8}=2.807\ \mathrm{s/robot}.
$$

随机策略相对 Ours 的场景 makespan 增量为 22.454 s，95% CI 为 [16.192, 28.265] s，已经处于“一二十秒”的场景级尺度。首个机器人也最能反映相同初始状态下的一次选梯效果：随机20种子均值为 101.678 s，Ours 为 78.829 s，差 22.849 s。后续机器人面对的是前序策略已经改变后的电梯状态，并且八个任务的总体损失在报告中被平均为每机器人值，因而主表只显示约3秒。

首机器人按初始方向兼容性分层后，差异更清楚：150个“同时存在兼容梯和不兼容梯”的可判别场景中，随机为 103.359 s，Ours 为 73.788 s，差 29.571 s；25个三梯全部兼容的场景中差异仅 -0.108 s；26个三梯全部不兼容的场景中差异为 6.141 s。这说明总体均值小，并不是所有错误选梯只损失两三秒，而是大量不可区分场景、相同选择以及八任务平均共同稀释了真正冲突场景中的几十秒差异。

## 6. 站位独立测试

| method | weight_move | weight_occupancy | weight_context | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Ours: learned unified three-term model | 0.2000 | 0.7000 | 0.1000 | 0.9153 | 0.0510 | 0.7857 | 0.9151 |
| Ablation: terms 2+3 (without movement) | 0.0000 | 0.8750 | 0.1250 | 0.8756 | 0.1046 | 0.6429 | 0.8084 |
| Ablation: terms 1+3 (without occupancy) | 0.6667 | 0.0000 | 0.3333 | 0.7831 | 0.1397 | 0.4286 | 0.7245 |
| Ablation: terms 1+2 (without context) | 0.2222 | 0.7778 | 0.0000 | 0.8493 | 0.0946 | 0.6429 | 0.8578 |
| Ablation: term 1 only (movement) | 1.0000 | 0.0000 | 0.0000 | 0.6522 | 0.1529 | 0.4286 | 0.5663 |
| Ablation: term 2 only (occupancy) | 0.0000 | 1.0000 | 0.0000 | 0.8048 | 0.1155 | 0.5714 | 0.7205 |
| Ablation: term 3 only (context) | 0.0000 | 0.0000 | 1.0000 | 0.8057 | 0.1844 | 0.3929 | 0.7180 |
| Reference: equal weights | 0.3333 | 0.3333 | 0.3333 | 0.8890 | 0.0736 | 0.5714 | 0.8099 |

配对差值定义为“对比方法减 Ours”；NDCG@3 为负表示 Ours 更高：

| method | delta_ndcg_at_3 | delta_ndcg_at_3_ci_low | delta_ndcg_at_3_ci_high | delta_choice_regret | delta_choice_regret_ci_low | delta_choice_regret_ci_high | delta_top1_accuracy | delta_top1_accuracy_ci_low | delta_top1_accuracy_ci_high |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Ablation: term 1 only (movement) | -0.2630 | -0.4225 | -0.1014 | 0.1019 | -0.0118 | 0.2264 | -0.3571 | -0.7143 | -0.0714 |
| Ablation: term 2 only (occupancy) | -0.1105 | -0.2660 | 0.0398 | 0.0645 | -0.0713 | 0.1905 | -0.2143 | -0.6429 | 0.2857 |
| Ablation: term 3 only (context) | -0.1095 | -0.1528 | -0.0689 | 0.1334 | 0.0571 | 0.2024 | -0.3929 | -0.5952 | -0.1310 |
| Ablation: terms 1+2 (without context) | -0.0659 | -0.1786 | 0.0299 | 0.0437 | 0.0000 | 0.1310 | -0.1429 | -0.4286 | 0.0000 |
| Ablation: terms 1+3 (without occupancy) | -0.1322 | -0.2420 | -0.0419 | 0.0887 | -0.0037 | 0.1956 | -0.3571 | -0.7143 | -0.0714 |
| Ablation: terms 2+3 (without movement) | -0.0397 | -0.1116 | 0.0354 | 0.0536 | -0.0797 | 0.1707 | -0.1429 | -0.5714 | 0.2857 |
| Reference: equal weights | -0.0263 | -0.0855 | 0.0270 | 0.0226 | -0.0354 | 0.1031 | -0.2143 | -0.5000 | 0.0000 |

### 站位消融解释

- Ablation: terms 2+3 (without movement)：对比方法减 Ours 为 -0.0397，95% CI [-0.1116, 0.0354]；差异不显著。
- Ablation: terms 1+3 (without occupancy)：对比方法减 Ours 为 -0.1322，95% CI [-0.2420, -0.0419]；完整模型的 NDCG@3 显著更高。
- Ablation: terms 1+2 (without context)：对比方法减 Ours 为 -0.0659，95% CI [-0.1786, 0.0299]；差异不显著。
- Ablation: term 1 only (movement)：对比方法减 Ours 为 -0.2630，95% CI [-0.4225, -0.1014]；完整模型的 NDCG@3 显著更高。
- Ablation: term 2 only (occupancy)：对比方法减 Ours 为 -0.1105，95% CI [-0.2660, 0.0398]；差异不显著。
- Ablation: term 3 only (context)：对比方法减 Ours 为 -0.1095，95% CI [-0.1528, -0.0689]；完整模型的 NDCG@3 显著更高。

## 7. 结论边界

### 主要结果

- 排队完整模型平均总耗时为 56.822 s；仅按开发集耗时最小选择的诊断权重为 56.836 s。是否优于每个消融和基线，以第 5 节配对差值及其 95% CI 为准，不根据旧场景结果预设结论。
- 站位完整模型 NDCG@3 为 0.9153、Top-1 准确率为 0.7857。各项必要性以第 6 节的完整消融置信区间为准。
- 场景结构统一性、问卷拟合能力和排队耗时优势是三个不同命题；本报告只陈述新独立测试实际支持的范围。

### 跨宫格尺寸泛化

每次完整留出一种宫格尺寸，只用其余尺寸重新选择权重：

| held_out_grid | method | weight_move | weight_occupancy | weight_context | test_scenarios | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2x2 | Cross-grid learned model | 0.2000 | 0.7000 | 0.1000 | 12.0000 | 0.9841 | 0.0058 | 0.9167 | 0.8936 |
| 2x2 | Equal-weight reference | 0.3333 | 0.3333 | 0.3333 | 12.0000 | 0.9452 | 0.0669 | 0.7500 | 0.7434 |
| 2x3 | Cross-grid learned model | 0.2000 | 0.7000 | 0.1000 | 18.0000 | 0.9342 | 0.0717 | 0.7778 | 0.9053 |
| 2x3 | Equal-weight reference | 0.3333 | 0.3333 | 0.3333 | 18.0000 | 0.8227 | 0.1978 | 0.5556 | 0.7400 |
| 3x2 | Cross-grid learned model | 0.2000 | 0.7000 | 0.1000 | 14.0000 | 0.9020 | 0.0249 | 0.8571 | 0.7972 |
| 3x2 | Equal-weight reference | 0.3333 | 0.3333 | 0.3333 | 14.0000 | 0.8884 | 0.0464 | 0.7143 | 0.7466 |
| 3x3 | Cross-grid learned model | 0.1250 | 0.7750 | 0.1000 | 32.0000 | 0.8786 | 0.0650 | 0.5625 | 0.8573 |
| 3x3 | Equal-weight reference | 0.3333 | 0.3333 | 0.3333 | 32.0000 | 0.8664 | 0.0258 | 0.6875 | 0.8320 |

完整模型是否优于所有单项和双项必须由上面的独立测试与置信区间决定，不能因为公式包含三个项就预设三项都有显著增益。如果某个消融显著更好，应将其报告为当前数据对该项必要性不足，而不能用正权重约束掩盖。排队结果反映当前仿真机制，站位结果反映当前问卷偏好；两者都需要在新建筑和真实机器人部署中做外部验证。

## 8. 图表

![两场景权重](figures/figure_1_learned_weights.png)

![排队权重搜索](figures/figure_2_queue_weight_search.png)

![全部独立测试](figures/figure_3_heldout_performance.png)

![站位权重搜索](figures/figure_4_station_weight_search.png)

![完整消融](figures/figure_5_complete_ablation.png)

![配对消融区间](figures/figure_6_paired_ablation_intervals.png)

![跨宫格泛化](figures/figure_7_cross_grid_generalization.png)

![负载分层](figures/figure_8_queue_load_stratification.png)

![独立场景设计分布](figures/figure_9_scenario_design_distribution.png)

## 9. 可视化回放

- [Ours 串行八机器人 MP4](../integrated_queue_simulation_results_v10_serial_realistic/replays/scenario_0038_ours_three_term.mp4)
- [Ours 串行八机器人静态快照](../integrated_queue_simulation_results_v10_serial_realistic/replays/scenario_0038_ours_three_term_snapshot.png)
- [Ours 串行八机器人浏览器查看页](../integrated_queue_simulation_results_v10_serial_realistic/replays/scenario_0038_ours_three_term.html)
