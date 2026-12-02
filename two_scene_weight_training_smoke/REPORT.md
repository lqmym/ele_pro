# 两场景三项公式权重训练报告

## 1. 最终建议

统一公式仍为

$$
J_s(c)=w_{m}^s\psi_{\mathrm{move}}^s(c)
+w_{s}^s\psi_{\mathrm{social}}^s(c)
+w_{f}^s\psi_{\mathrm{future}}^s(c),
\qquad
w_{m}^s+w_{s}^s+w_{f}^s=1.
$$

两个场景使用相同公式结构，但任务目标和监督数据不同，因此使用场景条件权重：

| 场景 | 移动权重 | 社交权重 | 后续任务权重 | 训练目标 |
|---|---:|---:|---:|---|
| 排队选梯 | 0.000 | 0.050 | 0.950 | 在社交暴露不高于等权公式的条件下，最小化到达耗时 |
| 轿厢站位 | 0.150 | 0.600 | 0.250 | 最大化问卷 NDCG@3，选择遗憾作为次级目标 |

排队场景不加社交约束时的纯耗时最优开发集权重为
(0.000, 0.050, 0.950)。

## 2. 防止测试泄漏

- 站位数据按独立空间布局分组，短行程和长行程版本不会跨开发集与测试集。开发集包含 31 个布局，测试集包含 7 个布局；每种宫格尺寸均有完全留出的布局。
- 排队权重使用 10 个全新开发场景搜索，另用 10 个不同随机种子的场景做最终测试。
- 测试集不参与权重选择。权重搜索完成后才计算下列表格。
- 排队“最佳”被定义为耗时最小且开发集平均社交暴露不超过等权公式；站位“最佳”被定义为问卷 NDCG@3 最大。

## 3. 排队场景独立测试

| method | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | mean_makespan | completion_rate |
| --- | --- | --- | --- | --- | --- |
| Learned queue weights | 53.4719 | 95.1500 | 1.8589 | 353.4750 | 1.0000 |
| Unconstrained time-optimal weights | 53.4719 | 95.1500 | 1.8589 | 353.4750 | 1.0000 |
| Equal weights | 56.1406 | 112.2000 | 2.1723 | 375.6250 | 1.0000 |
| Minimum predicted trip time | 54.8344 | 104.2000 | 2.2500 | 367.5750 | 1.0000 |
| Minimum observable pickup delay | 53.4719 | 95.1500 | 1.8589 | 353.4750 | 1.0000 |

配对差值均为“对比方法减去推荐权重”，耗时差为正表示推荐权重更快：

| method | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure |
| --- | --- | --- | --- | --- |
| Equal weights | 2.6688 | -1.7495 | 7.3031 | 0.3134 |
| Minimum observable pickup delay | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| Minimum predicted trip time | 1.3625 | -2.0344 | 6.5297 | 0.3911 |
| Unconstrained time-optimal weights | 0.0000 | 0.0000 | 0.0000 | 0.0000 |

## 4. 站位场景独立测试

| method | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy |
| --- | --- | --- | --- | --- |
| Learned station weights | 0.8654 | 0.1242 | 0.5000 | 0.8204 |
| Equal weights | 0.9166 | 0.0631 | 0.7143 | 0.8700 |

配对差值均为“对比方法减去推荐权重”，NDCG 差为负表示推荐权重更高：

| method | delta_ndcg_at_3 | delta_ndcg_at_3_ci_low | delta_ndcg_at_3_ci_high | delta_choice_regret |
| --- | --- | --- | --- | --- |
| Equal weights | 0.0512 | 0.0144 | 0.0971 | -0.0612 |

## 5. 解释

这两个权重向量不是物理常数。排队权重来自当前请求驱动仿真的时间—社交目标；站位权重来自当前问卷偏好。它们可以作为当前版本的部署候选，但新建筑、新人群或新的电梯运行参数仍需要外部验证。

不应把测试集上偶然最优的权重重新写回模型。若测试结果没有稳定优于等权公式，应保留等权公式为主结果，并将训练权重作为探索性结果。

## 6. 图表

![权重](figures/figure_1_learned_weights.png)

![排队权重搜索](figures/figure_2_queue_weight_search.png)

![独立测试](figures/figure_3_heldout_performance.png)

![站位权重搜索](figures/figure_4_station_weight_search.png)
