# 排队—站位统一三项模型权重报告（旧版本）

> 本报告保留用于旧三项模型复现。当前推荐的统一二项模型、重新训练权重和消融结果见[二项模型正式报告](../unified_two_term_results_v1/REPORT.md)。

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

其中 $d_{\rm near,m}$ 是最近人员距离换算成米后的数值，$d_0=1.2\,\mathrm{m}$ 是半饱和距离，$\gamma=2.0$ 控制近距离陡峭程度；$P_{\rm block}$ 是假设后续有人流经过时候选格被未来最短路径穿过的概率。当前网格边长为 0.8 m，$T_{\rm cell}=1.0\,\mathrm{s}$，$T_{\rm interfere}=2.0\,\mathrm{s}$。

## 2. 数据划分

- 排队：180 个开发场景搜索权重，201 个独立场景只用于最终检验；低/中/高负载三元组以共同随机条件聚类。
- 站位：直接从 training_dataset_merge_new_1102.csv 重新构造最新站位项；开发集 31 个几何组，测试集 7 个完整留出组。
- 排队主指标是释放至目标层总耗时；站位主指标是问卷 NDCG@3。

## 3. 权重结果

排队开发集在每项权重至少 0.10 的约束下得到 (0.200, 0.400, 0.400)；不加最小权重约束的纯耗时诊断解为 (0.000, 0.475, 0.525)。独立测试“未劣于等权”的验证门槛是否通过：**True**；正式建议为 (0.200, 0.400, 0.400)。

站位开发集候选为 (0.700, 0.125, 0.175)，留出布局通过 NDCG@3 主指标门槛：**True**；正式建议为 (0.700, 0.125, 0.175)。

## 4. 排队独立测试

| method | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | mean_makespan | completion_rate |
| --- | --- | --- | --- | --- | --- |
| Ours: learned unified weights | 78.6777 | 178.9000 | 3.1667 | 496.3851 | 1.0000 |
| Unified formula, unconstrained time weights | 78.6638 | 180.7250 | 3.2221 | 497.6102 | 1.0000 |
| Unified formula, equal weights | 78.9173 | 179.7250 | 3.2113 | 497.5791 | 1.0000 |
| Ablation: without movement term | 78.7419 | 179.9000 | 3.2210 | 497.9311 | 1.0000 |
| Ablation: without current-occupancy term | 79.3821 | 180.7250 | 3.4602 | 500.8204 | 1.0000 |
| Ablation: without future-event term | 97.5256 | 180.7250 | 2.8890 | 648.8303 | 1.0000 |
| Minimum observable elevator-arrival cost | 79.4838 | 181.2250 | 3.5478 | 501.8104 | 1.0000 |

下表以“Ours：学习后的统一权重”为参考；正差值表示对比方法更慢：

| method | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure | delta_mean_social_exposure_ci_low | delta_mean_social_exposure_ci_high |
| --- | --- | --- | --- | --- | --- | --- |
| Ablation: without current-occupancy term | 0.7044 | -0.5473 | 1.9190 | 0.2935 | 0.1645 | 0.4334 |
| Ablation: without future-event term | 18.8479 | 16.7399 | 21.0121 | -0.2777 | -0.5683 | 0.0328 |
| Ablation: without movement term | 0.0642 | -0.7695 | 0.9845 | 0.0543 | -0.0551 | 0.1878 |
| Minimum observable elevator-arrival cost | 0.8061 | -0.6779 | 2.3683 | 0.3812 | 0.2010 | 0.5719 |
| Unified formula, equal weights | 0.2396 | -0.5792 | 1.0134 | 0.0446 | -0.0208 | 0.1160 |
| Unified formula, unconstrained time weights | -0.0138 | -0.9601 | 0.9557 | 0.0555 | -0.0593 | 0.1979 |

三个双项消融分别删除移动、当前拥挤和未来事件项，并按推荐权重重新归一化保留项，因此可用于判断每个分项的边际作用。“最小可观测到达成本”只看第三项。全信息单步 Oracle 因依赖未来人流，仅在正式仿真报告中作为不可部署参照，不参与权重选择。

独立测试的结论是：删除未来事件项会显著增加总耗时；删除当前拥挤项不会显著改变总耗时，但会显著增加社交暴露；删除移动项在当前地图分布下对总体耗时和社交暴露都没有显著影响。因此当前证据支持第三项的时间必要性和第二项的社会必要性，尚不足以证明第一项在总体平均指标上的必要性。

上述结论只针对随机留出分布。另行构造的 1752 个“远门早到—近门稍晚”受控案例不参与调权：完整模型相对删除移动项平均节省 2.619 s，并纠正 648 个真实移动反转机会中的 60.5%；但也产生较多幅度较小的有害切换。当前地图、1.0 m/s、每门 3–5 人的 48 个标称案例中没有反转机会，移动项平均反而损失 0.250 s。因而第一项获得的是防止高代价错梯的条件性证据，不是标称工况或全局单调改善证据。完整边界见 [移动项专项报告](../integrated_queue_simulation_results_v9/controlled_movement_conflicts/REPORT.md)。

## 5. 站位独立测试

| method | weight_move | weight_social | weight_future | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Learned station weights | 0.7000 | 0.1250 | 0.1750 | 0.9027 | 0.0603 | 0.7857 | 0.8893 |
| Station ablation: without movement term | 0.0000 | 0.4167 | 0.5833 | 0.8063 | 0.1077 | 0.5714 | 0.7186 |
| Station ablation: without current-occupancy term | 0.8000 | 0.0000 | 0.2000 | 0.6552 | 0.1481 | 0.4286 | 0.5652 |
| Station ablation: without future-event term | 0.8485 | 0.1515 | 0.0000 | 0.8952 | 0.0603 | 0.7857 | 0.8897 |
| Equal weights | 0.3333 | 0.3333 | 0.3333 | 0.8383 | 0.0998 | 0.6429 | 0.8484 |

| method | delta_ndcg_at_3 | delta_ndcg_at_3_ci_low | delta_ndcg_at_3_ci_high | delta_choice_regret | delta_choice_regret_ci_low | delta_choice_regret_ci_high | delta_top1_accuracy | delta_top1_accuracy_ci_low | delta_top1_accuracy_ci_high |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Equal weights | -0.0644 | -0.2101 | 0.0168 | 0.0396 | 0.0000 | 0.1187 | -0.1429 | -0.4286 | 0.0000 |
| Station ablation: without current-occupancy term | -0.2475 | -0.4552 | -0.0466 | 0.0878 | -0.0882 | 0.2553 | -0.3571 | -0.7857 | 0.2143 |
| Station ablation: without future-event term | -0.0074 | -0.0223 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| Station ablation: without movement term | -0.0963 | -0.2414 | 0.0135 | 0.0474 | -0.0311 | 0.1421 | -0.2143 | -0.5000 | 0.0000 |

站位侧也采用相同的三个双项消融定义。以学习权重为参考，删除当前拥挤项使 NDCG@3 平均下降 0.2475，95% 配对区间为 $[-0.4552,-0.0466]$，说明第二项对复现问卷站位偏好具有显著作用。删除移动项使 NDCG@3 平均下降 0.0963，但区间 $[-0.2414,0.0135]$ 跨 0；删除未来事件项平均下降 0.0074，区间 $[-0.0223,0]$ 触及 0。测试集只有 7 个独立几何组，因此后两项在站位侧只能报告点估计，不能宣称统计显著。

合并两个场景看，第三项的明确证据来自随机排队总耗时，第二项的明确证据来自排队社交暴露和站位问卷一致性；第一项在随机留出分布上未显著，但专项实验支持它降低高代价错梯风险。结果支持保留三种统一语义用于多目标决策，但不应写成“三项在每个场景、每个指标上都分别显著或单调有益”。

## 6. 图表

![两场景权重](figures/figure_1_learned_weights.png)

![排队权重搜索](figures/figure_2_queue_weight_search.png)

![独立测试](figures/figure_3_heldout_performance.png)

![站位搜索](figures/figure_4_station_weight_search.png)
