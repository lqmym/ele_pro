# 排队—站位统一三项模型权重报告

## 1. 最终模型

两个场景使用完全相同的总式和归一化式：

$$
J_s(c)=\sum_{k=1}^3w_k^s\phi_k^s(c),
\qquad
\phi_k^s(c)=\frac{A_k^s(c)}{T_0},
\qquad
c_s^*=\arg\min_cJ_s(c),
$$

其中 $T_0=60.0\,\mathrm{s}$。三个分子 $A_k$ 均为等效时间，因此三项无量纲且量纲统一；$T_0$ 对所有候选和三项相同，不会改变排序。三项依次表示移动时间、当前占用服务时间和未来事件时间。

排队场景展开为

$$
\phi_1^Q(c)=\frac{d_{\rm door}(c)/v_r}{T_0},\qquad
\phi_2^Q(c)=\frac{\lfloor N_Q(c)/C\rfloor T_{\rm repeat}
+(N_Q(c)\bmod C)T_{\rm human}}{T_0},\qquad
\phi_3^Q(c)=\frac{\widehat\tau_{\rm arr}(c)}{T_0}.
$$

三项保持独立：第一项只用观察点到门的距离；第二项只用当前可见总排队人数、容量和服务时间；第三项只用轿厢楼层、方向、门/运动状态与候梯方向。特别地，轿厢显示仍在当前层但已经关门运行时，第三项不能错误地取 0，而取下一次方向兼容到达先验。第三项不读取排队人数。

站位场景展开为

$$
\phi_1^S(c)=\frac{d_{\rm path}(e,c)T_{\rm cell}}{T_0},\qquad
\phi_2^S(c)=\frac{\delta_{\rm near}(c)T_{\rm clear}}{T_0},\qquad
\phi_3^S(c)=\frac{P_{\rm block}(c)T_{\rm interfere}}{T_0},
$$

其中 $\delta_{\rm near}$ 是最近人员安全距离缺口比，$P_{\rm block}$ 是假设后续有人流经过时候选格被未来最短路径穿过的概率。当前时间换算参数为 $T_{\rm cell}=1.0\,\mathrm{s}$、$T_{\rm clear}=2.0\,\mathrm{s}$ 和 $T_{\rm interfere}=2.0\,\mathrm{s}$。

## 2. 数据划分

- 排队：180 个开发场景搜索权重，201 个独立场景只用于最终检验；低/中/高负载三元组以共同随机条件聚类。
- 站位：直接从 training_dataset_merge_new_1102.csv 重新构造最新站位项；开发集 31 个几何组，测试集 7 个完整留出组。
- 排队主指标是释放至目标层总耗时；站位主指标是问卷 NDCG@3。

## 3. 权重结果

排队开发集在每项权重至少 0.10 的约束下得到 (0.525, 0.375, 0.100)；不加最小权重约束的纯耗时诊断解为 (0.525, 0.375, 0.100)。独立测试“未劣于等权”的验证门槛是否通过：**False**；正式建议为 (0.333, 0.333, 0.333)。

站位开发集候选为 (0.125, 0.775, 0.100)，留出布局通过 NDCG@3 主指标门槛：**True**；正式建议为 (0.125, 0.775, 0.100)。

## 4. 排队独立测试

| method | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | mean_makespan | completion_rate |
| --- | --- | --- | --- | --- | --- |
| Ours: learned unified weights | 80.2036 | 182.2250 | 3.2985 | 507.1811 | 1.0000 |
| Unified formula, unconstrained time weights | 80.2036 | 182.2250 | 3.2985 | 507.1811 | 1.0000 |
| Unified formula, equal weights | 79.3428 | 179.2250 | 3.4579 | 500.3154 | 1.0000 |
| Ablation: without current-occupancy term | 79.3641 | 180.9000 | 3.4652 | 501.0866 | 1.0000 |
| Sensor-assisted boarding-time estimate | 78.4937 | 178.9000 | 3.4190 | 493.3328 | 1.0000 |
| Minimum observable elevator-arrival cost | 79.4838 | 181.2250 | 3.5478 | 501.8104 | 1.0000 |

下表以“Ours：学习后的统一权重”为参考；正差值表示对比方法更慢：

| method | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high |
| --- | --- | --- | --- |
| Ablation: without current-occupancy term | -0.8396 | -2.2635 | 0.5078 |
| Minimum observable elevator-arrival cost | -0.7198 | -2.2720 | 0.8040 |
| Sensor-assisted boarding-time estimate | -1.7099 | -3.2556 | -0.0970 |
| Unified formula, equal weights | -0.8609 | -2.2960 | 0.5079 |
| Unified formula, unconstrained time weights | 0.0000 | 0.0000 | 0.0000 |

“传感增强登梯时间估计”额外读取同方向队列人数，并计算走到队尾、错过批次和逐人登梯；它是信息更丰富的强上界对照，不是与 Ours 同可观测条件的部署策略。“最小可观测到达成本”只看第三项。

## 5. 站位独立测试

| method | weight_move | weight_social | weight_future | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Learned station weights | 0.1250 | 0.7750 | 0.1000 | 0.8961 | 0.0998 | 0.6429 | 0.8959 |
| Equal weights | 0.3333 | 0.3333 | 0.3333 | 0.8341 | 0.0905 | 0.5714 | 0.8039 |

| method | delta_ndcg_at_3 | delta_ndcg_at_3_ci_low | delta_ndcg_at_3_ci_high | delta_choice_regret |
| --- | --- | --- | --- | --- |
| Equal weights | -0.0620 | -0.1875 | 0.0368 | -0.0093 |

## 6. 图表

![两场景权重](figures/figure_1_learned_weights.png)

![排队权重搜索](figures/figure_2_queue_weight_search.png)

![独立测试](figures/figure_3_heldout_performance.png)

![站位搜索](figures/figure_4_station_weight_search.png)
