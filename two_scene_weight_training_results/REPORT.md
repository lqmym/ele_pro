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

三个分项统一采用当前候选集合内的区间归一化：

$$
\psi_k^s(c)=
\begin{cases}
\dfrac{T_k^s(c)-T_{k,\min}^s}{T_{k,\max}^s-T_{k,\min}^s},
&T_{k,\max}^s>T_{k,\min}^s,\\
0,&T_{k,\max}^s=T_{k,\min}^s.
\end{cases}
$$

这样三项的有效候选范围均为 $[0,1]$；不能区分候选的常数项自动为零。排队移动项使用固定观察点到电梯门中心的距离，不使用到队尾距离。当前三门中心距为 2.5 m，观察点为 $(1.25,-3.00)$ m。

两个场景使用相同公式结构，但任务目标和监督数据不同，因此使用场景条件权重：

| 场景 | 移动权重 | 社交权重 | 后续任务权重 | 训练目标 |
|---|---:|---:|---:|---|
| 排队选梯 | 0.100 | 0.300 | 0.600 | 最小化机器人释放至目标层的总耗时；社交暴露作为次级结果报告 |
| 轿厢站位 | 0.333 | 0.333 | 0.333 | 最大化问卷 NDCG@3，选择遗憾作为次级目标 |

排队场景允许零权重时的纯耗时最优开发集权重为
(0.100, 0.300, 0.600)。

排队训练候选为
(0.100, 0.300, 0.600)，
独立测试安全门结果为 通过。安全门要求：相对等权公式的总耗时显著降低，即场景级配对差值的 95% 置信区间下界大于零；社交暴露单独报告，不改变主要终点。

站位开发集学得的候选为
(0.275, 0.575, 0.150)，
独立布局测试结果为 未通过。未通过时不继续用测试集调小数，而回退到预先规定的等权公式。

## 2. 防止测试泄漏

- 站位数据按独立空间布局分组，短行程和长行程版本不会跨开发集与测试集。开发集包含 31 个布局，测试集包含 7 个布局；每种宫格尺寸均有完全留出的布局。
- 排队权重使用 60 个全新开发场景搜索，另用 200 个不同随机种子的场景做最终测试。
- 测试集不参与权重选择。权重搜索完成后才计算下列表格。
- 排队训练候选被定义为开发集平均总耗时最小，并要求三个权重均不小于 0.05，以保持完整的三项模型。
- 站位训练候选以问卷 NDCG@3 为主目标、选择遗憾为次目标；若独立测试不优于等权，则最终部署建议回退为等权。

## 3. 排队场景独立测试

| method | mean_total_trip_time | p95_total_trip_time | mean_social_exposure | mean_makespan | completion_rate |
| --- | --- | --- | --- | --- | --- |
| Learned queue weights | 54.0702 | 118.5500 | 2.0221 | 347.0725 | 1.0000 |
| Unconstrained time-optimal weights | 54.0702 | 118.5500 | 2.0221 | 347.0725 | 1.0000 |
| Equal weights | 59.3816 | 118.0250 | 2.0057 | 390.1712 | 1.0000 |
| Minimum predicted trip time | 54.5564 | 120.0000 | 2.1614 | 350.9650 | 1.0000 |
| Minimum observable pickup delay | 54.2708 | 119.5000 | 2.1575 | 348.6662 | 1.0000 |

配对差值均为“对比方法减去训练候选”，耗时差为正表示训练候选更快：

| method | delta_mean_total_trip_time | delta_mean_total_trip_time_ci_low | delta_mean_total_trip_time_ci_high | delta_mean_social_exposure |
| --- | --- | --- | --- | --- |
| Equal weights | 5.3114 | 4.1787 | 6.3424 | -0.0163 |
| Minimum observable pickup delay | 0.2006 | -0.4557 | 0.8776 | 0.1354 |
| Minimum predicted trip time | 0.4863 | -0.1660 | 1.1136 | 0.1393 |
| Unconstrained time-optimal weights | 0.0000 | 0.0000 | 0.0000 | 0.0000 |

## 4. 站位场景独立测试

| method | ndcg_at_3 | choice_regret | top1_accuracy | weighted_pairwise_accuracy |
| --- | --- | --- | --- | --- |
| Learned station weights | 0.8606 | 0.1515 | 0.4286 | 0.8246 |
| Equal weights | 0.9124 | 0.0683 | 0.7143 | 0.8524 |

配对差值均为“对比方法减去训练候选”，NDCG 差为正表示对比方法更高：

| method | delta_ndcg_at_3 | delta_ndcg_at_3_ci_low | delta_ndcg_at_3_ci_high | delta_choice_regret |
| --- | --- | --- | --- | --- |
| Equal weights | 0.0518 | -0.0302 | 0.1351 | -0.0832 |

## 5. 解释

这两个最终权重向量不是物理常数。排队权重来自当前请求驱动仿真的总耗时目标，社交暴露作为次级结果；站位权重来自当前问卷偏好及独立布局安全门。它们可以作为当前版本的部署候选，但新建筑、新人群或新的电梯运行参数仍需要外部验证。

不应把测试集上偶然最优的权重重新写回模型。是否接受候选必须按场景的主要目标判断：排队场景要求总耗时相对等权显著降低；站位场景要求问卷 NDCG 不降低且选择遗憾不增加。未通过相应安全门时才回退等权，并把训练候选作为探索性结果。

## 6. 图表

![权重](figures/figure_1_learned_weights.png)

![排队权重搜索](figures/figure_2_queue_weight_search.png)

![独立测试](figures/figure_3_heldout_performance.png)

![站位权重搜索](figures/figure_4_station_weight_search.png)
