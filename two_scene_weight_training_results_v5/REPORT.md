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
| Ablation: without current-occupancy term | 79.3641 | 180.9000 | 3.4652 | 501.0866 | 1.0000 |
| Sensor-assisted boarding-time estimate | 78.4937 | 178.9000 | 3.4190 | 493.3328 | 1.0000 |
| Minimum observable elevator-arrival cost | 79.4838 | 181.2250 | 3.5478 | 501.8104 | 1.0000 |

下表以“Ours：学习后的统一权重”为参考；正差值表示对比方法更慢：

| method | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high |
| --- | --- | --- | --- |
| Ablation: without current-occupancy term | 0.6864 | -0.7262 | 2.1802 |
| Minimum observable elevator-arrival cost | 0.8061 | -0.7458 | 2.2629 |
| Sensor-assisted boarding-time estimate | -0.1839 | -1.6777 | 1.4845 |
| Unified formula, equal weights | 0.2396 | -0.5711 | 1.0289 |
| Unified formula, unconstrained time weights | -0.0138 | -0.9408 | 0.9603 |

“传感增强登梯时间估计”额外读取同方向队列人数，并计算走到队尾、错过批次和逐人登梯；它是信息更丰富的强上界对照，不是与 Ours 同可观测条件的部署策略。“最小可观测到达成本”只看第三项。

## 5. 站位独立测试

| method | weight_move | weight_social | weight_future | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Learned station weights | 0.7000 | 0.1250 | 0.1750 | 0.9027 | 0.0603 | 0.7857 | 0.8893 |
| Equal weights | 0.3333 | 0.3333 | 0.3333 | 0.8383 | 0.0998 | 0.6429 | 0.8484 |

| method | delta_ndcg_at_3 | delta_ndcg_at_3_ci_low | delta_ndcg_at_3_ci_high | delta_choice_regret |
| --- | --- | --- | --- | --- |
| Equal weights | -0.0644 | -0.2101 | 0.0168 | 0.0396 |

## 6. 图表

![两场景权重](figures/figure_1_learned_weights.png)

![排队权重搜索](figures/figure_2_queue_weight_search.png)

![独立测试](figures/figure_3_heldout_performance.png)

![站位搜索](figures/figure_4_station_weight_search.png)
