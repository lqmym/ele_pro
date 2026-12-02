# 排队—站位统一三项模型权重报告

## 1. 最终模型

两个场景使用完全相同的总式和归一化式：

$$
J_s(c)=\sum_{k=1}^3w_k^s\phi_k^s(c),
\qquad
\phi_1^s(c)=\frac{A_1^s(c)}{T_0},\qquad
\phi_2^s(c)=\frac{\Pi_s(c)}{1+\Pi_s(c)},\qquad
\phi_3^s(c)=\frac{A_3^s(c)}{T_0},
\qquad
c_s^*=\arg\min_cJ_s(c),
$$

其中 $T_0=60.0\,\mathrm{s}$。第一项和第三项是时间比；第二项把当前社会压力 $\Pi_s$ 送入同一个饱和函数。三项均无量纲，依次表示移动、当前拥挤和未来事件。$T_0$ 是与权重共同固定的尺度约定；改变它会改变时间项相对社会项的尺度，因此应重新训练权重。

排队场景展开为

$$
\phi_1^Q(c)=\frac{d_{\rm door}(c)/v_r}{T_0},\qquad
\phi_2^Q(c)=\frac{N_Q(c)}{N_Q(c)+C},\qquad
\phi_3^Q(c)=\frac{\widehat\tau_{\rm arr}(c)}{T_0}.
$$

三项保持独立：第一项只用观察点到门的距离；第二项只用当前可见总排队人数和容量，且人数增加时边际增量递减；第三项只用轿厢楼层、方向、门/运动状态与候梯方向。特别地，轿厢显示仍在当前层但已经关门运行时，第三项不能错误地取 0，而取下一次方向兼容到达先验。第三项不读取排队人数。

站位场景展开为

$$
\phi_1^S(c)=\frac{d_{\rm path}(e,c)T_{\rm cell}}{T_0},\qquad
\phi_2^S(c)=\frac{d_0^\gamma}{d_{\rm near,m}(c)^\gamma+d_0^\gamma},\qquad
\phi_3^S(c)=\frac{P_{\rm block}(c)T_{\rm interfere}}{T_0},
$$

其中 $d_{\rm near,m}$ 是最近人员距离换算成米后的数值，$d_0=1.2\,\mathrm{m}$ 是半饱和距离，$\gamma=1.0$ 控制近距离陡峭程度；$P_{\rm block}$ 是假设后续有人流经过时候选格被未来最短路径穿过的概率。当前网格边长为 0.8 m，$T_{\rm cell}=1.0\,\mathrm{s}$，$T_{\rm interfere}=2.0\,\mathrm{s}$。

## 2. 数据划分

- 排队：3 个开发场景搜索权重，3 个独立场景只用于最终检验；低/中/高负载三元组以共同随机条件聚类。
- 站位：直接从 training_dataset_merge_new_1102.csv 重新构造最新站位项；开发集 31 个几何组，测试集 7 个完整留出组。
- 排队主指标是释放至目标层总耗时；站位主指标是问卷 NDCG@3。

## 3. 权重结果

排队开发集在每项权重至少 0.10 的约束下得到 (0.333, 0.333, 0.333)；不加最小权重约束的纯耗时诊断解为 (0.500, 0.000, 0.500)。独立测试“未劣于等权”的验证门槛是否通过：**True**；正式建议为 (0.333, 0.333, 0.333)。

站位开发集候选为 (0.333, 0.333, 0.333)，留出布局通过 NDCG@3 主指标门槛：**True**；正式建议为 (0.333, 0.333, 0.333)。

## 4. 排队独立测试

| method | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | mean_makespan | completion_rate |
| --- | --- | --- | --- | --- | --- |
| Ours: learned unified three-term model | 102.8792 | 206.0125 | 4.8044 | 694.4833 | 1.0000 |
| Diagnostic: unconstrained time-optimal weights | 101.2229 | 206.0125 | 4.3248 | 681.2333 | 1.0000 |
| Reference: equal weights | 102.8792 | 206.0125 | 4.8044 | 694.4833 | 1.0000 |
| Ablation: terms 2+3 (without movement) | 97.1604 | 181.8000 | 4.4961 | 668.9833 | 1.0000 |
| Ablation: terms 1+3 (without occupancy) | 101.2229 | 206.0125 | 4.3248 | 681.2333 | 1.0000 |
| Ablation: terms 1+2 (without context) | 91.2229 | 177.9125 | 0.7704 | 589.3167 | 1.0000 |
| Ablation: term 1 only (movement) | 97.5458 | 206.0125 | 1.9452 | 663.2333 | 1.0000 |
| Ablation: term 2 only (occupancy) | 79.8687 | 181.8000 | 2.9584 | 537.8167 | 1.0000 |
| Ablation: term 3 only (context) | 106.4104 | 181.8000 | 5.7400 | 738.7333 | 1.0000 |
| Baseline: minimax of three terms | 95.4000 | 206.0125 | 2.6919 | 643.1500 | 1.0000 |
| Baseline: nearest elevator door | 97.5458 | 206.0125 | 1.9452 | 663.2333 | 1.0000 |
| Baseline: shortest visible queue | 79.8687 | 181.8000 | 2.9584 | 537.8167 | 1.0000 |
| Baseline: nearest car floor | 109.5562 | 203.9750 | 5.2639 | 749.5667 | 1.0000 |
| Baseline: random choice | 91.9417 | 177.9500 | 4.3438 | 600.9000 | 1.0000 |
| Lower bound: full-information one-step oracle | 65.0875 | 125.5375 | 0.9288 | 393.1500 | 1.0000 |

下表以“Ours：学习后的统一权重”为参考；正差值表示对比方法更慢：

| method | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Ablation: term 1 only (movement) | -5.3333 | -5.3333 | -5.3333 | -2.8593 | -2.8593 | -2.8593 |
| Ablation: term 2 only (occupancy) | -23.0104 | -23.0104 | -23.0104 | -1.8460 | -1.8460 | -1.8460 |
| Ablation: term 3 only (context) | 3.5312 | 3.5312 | 3.5312 | 0.9356 | 0.9356 | 0.9356 |
| Ablation: terms 1+2 (without context) | -11.6562 | -11.6562 | -11.6562 | -4.0340 | -4.0340 | -4.0340 |
| Ablation: terms 1+3 (without occupancy) | -1.6562 | -1.6562 | -1.6562 | -0.4797 | -0.4797 | -0.4797 |
| Ablation: terms 2+3 (without movement) | -5.7188 | -5.7188 | -5.7188 | -0.3083 | -0.3083 | -0.3083 |
| Baseline: minimax of three terms | -7.4792 | -7.4792 | -7.4792 | -2.1125 | -2.1125 | -2.1125 |
| Baseline: nearest car floor | 6.6771 | 6.6771 | 6.6771 | 0.4594 | 0.4594 | 0.4594 |
| Baseline: nearest elevator door | -5.3333 | -5.3333 | -5.3333 | -2.8593 | -2.8593 | -2.8593 |
| Baseline: random choice | -10.9375 | -10.9375 | -10.9375 | -0.4606 | -0.4606 | -0.4606 |
| Baseline: shortest visible queue | -23.0104 | -23.0104 | -23.0104 | -1.8460 | -1.8460 | -1.8460 |
| Diagnostic: unconstrained time-optimal weights | -1.6562 | -1.6562 | -1.6562 | -0.4797 | -0.4797 | -0.4797 |
| Lower bound: full-information one-step oracle | -37.7917 | -37.7917 | -37.7917 | -3.8756 | -3.8756 | -3.8756 |
| Reference: equal weights | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |

三个双项消融分别删除移动、当前拥挤和未来事件项，并按推荐权重重新归一化保留项，因此可用于判断每个分项的边际作用。“最小可观测到达成本”只看第三项。全信息单步 Oracle 因依赖未来人流，仅在正式仿真报告中作为不可部署参照，不参与权重选择。

独立测试的结论是：删除未来事件项会显著增加总耗时；删除当前拥挤项不会显著改变总耗时，但会显著增加社交暴露；删除移动项在当前地图分布下对总体耗时和社交暴露都没有显著影响。因此当前证据支持第三项的时间必要性和第二项的社会必要性，尚不足以证明第一项在总体平均指标上的必要性。

上述结论只针对随机留出分布。另行构造的 1752 个“远门早到—近门稍晚”受控案例不参与调权：完整模型相对删除移动项平均节省 2.619 s，并纠正 648 个真实移动反转机会中的 60.5%；但也产生较多幅度较小的有害切换。当前地图、1.0 m/s、每门 3–5 人的 48 个标称案例中没有反转机会，移动项平均反而损失 0.250 s。因而第一项获得的是防止高代价错梯的条件性证据，不是标称工况或全局单调改善证据。完整边界见 [移动项专项报告](../integrated_queue_simulation_results_v9/controlled_movement_conflicts/REPORT.md)。

## 5. 站位独立测试

| method | weight_move | weight_occupancy | weight_context | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Ours: learned unified three-term model | 0.3333 | 0.3333 | 0.3333 | 0.8803 | 0.0736 | 0.5714 | 0.8091 |
| Ablation: terms 2+3 (without movement) | 0.0000 | 0.5000 | 0.5000 | 0.8680 | 0.1046 | 0.6429 | 0.7995 |
| Ablation: terms 1+3 (without occupancy) | 0.5000 | 0.0000 | 0.5000 | 0.7789 | 0.1397 | 0.4286 | 0.7267 |
| Ablation: terms 1+2 (without context) | 0.5000 | 0.5000 | 0.0000 | 0.7435 | 0.1529 | 0.4286 | 0.6390 |
| Ablation: term 1 only (movement) | 1.0000 | 0.0000 | 0.0000 | 0.6522 | 0.1529 | 0.4286 | 0.5663 |
| Ablation: term 2 only (occupancy) | 0.0000 | 1.0000 | 0.0000 | 0.8048 | 0.1155 | 0.5714 | 0.7205 |
| Ablation: term 3 only (context) | 0.0000 | 0.0000 | 1.0000 | 0.8057 | 0.1844 | 0.3929 | 0.7180 |
| Reference: equal weights | 0.3333 | 0.3333 | 0.3333 | 0.8803 | 0.0736 | 0.5714 | 0.8091 |

| method | delta_ndcg_at_3 | delta_ndcg_at_3_ci_low | delta_ndcg_at_3_ci_high | delta_choice_regret | delta_choice_regret_ci_low | delta_choice_regret_ci_high | delta_top1_accuracy | delta_top1_accuracy_ci_low | delta_top1_accuracy_ci_high |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Ablation: term 1 only (movement) | -0.2280 | -0.3926 | -0.0813 | 0.0793 | 0.0000 | 0.1920 | -0.1429 | -0.3607 | 0.0000 |
| Ablation: term 2 only (occupancy) | -0.0755 | -0.3166 | 0.1266 | 0.0419 | -0.0899 | 0.1768 | 0.0000 | -0.6429 | 0.6429 |
| Ablation: term 3 only (context) | -0.0746 | -0.1474 | -0.0114 | 0.1108 | 0.0339 | 0.1739 | -0.1786 | -0.4405 | 0.1390 |
| Ablation: terms 1+2 (without context) | -0.1368 | -0.2197 | -0.0539 | 0.0793 | 0.0000 | 0.1587 | -0.1429 | -0.4286 | 0.0000 |
| Ablation: terms 1+3 (without occupancy) | -0.1013 | -0.1803 | -0.0211 | 0.0661 | 0.0000 | 0.1587 | -0.1429 | -0.4286 | 0.0000 |
| Ablation: terms 2+3 (without movement) | -0.0123 | -0.1112 | 0.0759 | 0.0310 | -0.1075 | 0.1782 | 0.0714 | -0.3946 | 0.6089 |
| Reference: equal weights | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |

站位侧也采用相同的三个双项消融定义。以学习权重为参考，删除当前拥挤项使 NDCG@3 平均下降 0.2475，95% 配对区间为 $[-0.4552,-0.0466]$，说明第二项对复现问卷站位偏好具有显著作用。删除移动项使 NDCG@3 平均下降 0.0963，但区间 $[-0.2414,0.0135]$ 跨 0；删除未来事件项平均下降 0.0074，区间 $[-0.0223,0]$ 触及 0。测试集只有 7 个独立几何组，因此后两项在站位侧只能报告点估计，不能宣称统计显著。

合并两个场景看，第三项的明确证据来自随机排队总耗时，第二项的明确证据来自排队社交暴露和站位问卷一致性；第一项在随机留出分布上未显著，但专项实验支持它降低高代价错梯风险。结果支持保留三种统一语义用于多目标决策，但不应写成“三项在每个场景、每个指标上都分别显著或单调有益”。

## 6. 图表

![两场景权重](figures/figure_1_learned_weights.png)

![排队权重搜索](figures/figure_2_queue_weight_search.png)

![独立测试](figures/figure_3_heldout_performance.png)

![站位搜索](figures/figure_4_station_weight_search.png)
